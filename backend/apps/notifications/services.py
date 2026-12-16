"""In-app notification service with optional SMTP email delivery."""
from __future__ import annotations

import logging
import smtplib
import threading
import time
from email.message import EmailMessage
from typing import Any

from bson import ObjectId
from django.conf import settings

from common.exceptions import NotFoundError, PermissionDeniedError
from common.utils import serialize_mongo_doc, utc_now
from database.repositories.notification_repository import NotificationRepository
from database.repositories.user_repository import UserRepository

logger = logging.getLogger(__name__)

EMAIL_STATUS_SKIPPED = "SKIPPED_NOT_CONFIGURED"
EMAIL_STATUS_QUEUED = "QUEUED"
EMAIL_STATUS_SENT = "SENT"
EMAIL_STATUS_FAILED = "FAILED"

_alert_sync_lock = threading.Lock()
_last_alert_sync_ts = 0.0


def _is_email_configured() -> bool:
    return bool(
        getattr(settings, "SMTP_EMAIL_ENABLED", False)
        and getattr(settings, "SMTP_EMAIL_HOST", "")
        and getattr(settings, "SMTP_EMAIL_HOST_USER", "")
        and getattr(settings, "SMTP_EMAIL_HOST_PASSWORD", "")
        and getattr(settings, "SMTP_DEFAULT_FROM_EMAIL", "")
    )


def _attempt_email_delivery(*, to_email: str, subject: str, body: str) -> str:
    if not _is_email_configured():
        return EMAIL_STATUS_SKIPPED

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_DEFAULT_FROM_EMAIL
    msg["To"] = to_email
    msg.set_content(body)

    try:
        with smtplib.SMTP(
            settings.SMTP_EMAIL_HOST,
            settings.SMTP_EMAIL_PORT,
            timeout=settings.SMTP_EMAIL_TIMEOUT,
        ) as server:
            if settings.SMTP_EMAIL_USE_TLS:
                server.starttls()
            server.login(settings.SMTP_EMAIL_HOST_USER, settings.SMTP_EMAIL_HOST_PASSWORD)
            server.send_message(msg)
        return EMAIL_STATUS_SENT
    except Exception as exc:
        logger.warning("Email notification delivery failed: %s", exc.__class__.__name__)
        return EMAIL_STATUS_FAILED


def _send_email_async(*, to_email: str, subject: str, body: str) -> None:
    threading.Thread(
        target=_attempt_email_delivery,
        kwargs={"to_email": to_email, "subject": subject, "body": body},
        daemon=True,
    ).start()


def notify_user(
    *,
    recipient_user_id: ObjectId,
    event_type: str,
    title: str,
    message: str,
    related_pass_id: ObjectId | None = None,
    recipient_email: str | None = None,
) -> dict[str, Any]:
    email_status = EMAIL_STATUS_SKIPPED
    if _is_email_configured():
        target_email = recipient_email
        if not target_email:
            user_doc = UserRepository.find_by_id(recipient_user_id)
            target_email = user_doc.get("email") if user_doc else None
        if target_email:
            email_status = EMAIL_STATUS_QUEUED
            _send_email_async(
                to_email=target_email,
                subject=f"[Smart Gate Pass] {title}",
                body=message,
            )

    doc = NotificationRepository.create_notification(
        recipient_user_id=recipient_user_id,
        event_type=event_type,
        title=title,
        message=message,
        related_pass_id=related_pass_id,
        email_status=email_status,
        now=utc_now(),
    )
    return serialize_mongo_doc(doc)  # type: ignore[return-value]


def notify_users(
    *,
    recipient_user_ids: list[ObjectId],
    event_type: str,
    title: str,
    message: str,
    related_pass_id: ObjectId | None = None,
) -> list[dict[str, Any]]:
    seen: set[ObjectId] = set()
    results: list[dict[str, Any]] = []
    for uid in recipient_user_ids:
        if uid in seen:
            continue
        seen.add(uid)
        results.append(
            notify_user(
                recipient_user_id=uid,
                event_type=event_type,
                title=title,
                message=message,
                related_pass_id=related_pass_id,
            )
        )
    return results


def list_user_notifications(
    *,
    user_id: ObjectId,
    is_read: bool | None,
    page: int,
    page_size: int,
) -> tuple[list[dict[str, Any]], int]:
    docs, total = NotificationRepository.list_for_user(
        recipient_user_id=user_id,
        is_read=is_read,
        page=page,
        page_size=page_size,
    )
    return [serialize_mongo_doc(d) for d in docs], total  # type: ignore[misc]


def mark_notification_read(*, notification_id: ObjectId, user_id: ObjectId) -> dict[str, Any]:
    existing = NotificationRepository.find_by_id(notification_id)
    if not existing:
        raise NotFoundError("Notification not found.")
    if existing["recipient_user_id"] != user_id:
        raise PermissionDeniedError("You do not have permission to modify this notification.")
    updated = NotificationRepository.mark_read(notification_id, user_id, utc_now())
    return serialize_mongo_doc(updated)  # type: ignore[return-value]


def mark_all_notifications_read(*, user_id: ObjectId) -> int:
    return NotificationRepository.mark_all_read(user_id, utc_now())


def sync_pending_and_overdue_alerts() -> None:
    """Emit 5-minute pending HOD reminders and overdue return alerts once per pass."""
    global _last_alert_sync_ts
    mono_now = time.monotonic()
    with _alert_sync_lock:
        if mono_now - _last_alert_sync_ts < 15.0:
            return
        _last_alert_sync_ts = mono_now

    from datetime import timedelta
    from database.indexes import COLLECTION_GATE_PASSES, COLLECTION_STAFF
    from database.mongodb import get_collection

    now = utc_now()
    passes_col = get_collection(COLLECTION_GATE_PASSES)
    staff_col = get_collection(COLLECTION_STAFF)

    def _load_hod_routing() -> tuple[dict[str, list[ObjectId]], list[ObjectId]]:
        hod_users = UserRepository.list_active_by_role("HOD")
        all_hod_ids = [u["_id"] for u in hod_users]
        hod_by_dept: dict[str, list[ObjectId]] = {}
        if all_hod_ids:
            for sp in staff_col.find({"user_id": {"$in": all_hod_ids}}, {"user_id": 1, "department": 1}):
                dept = (sp.get("department") or "").strip().upper()
                if dept:
                    hod_by_dept.setdefault(dept, []).append(sp["user_id"])
        return hod_by_dept, all_hod_ids

    # 1. 5-minute unviewed/pending HOD reminder
    five_min_ago = now - timedelta(minutes=5)
    stale_pending = list(
        passes_col.find(
            {
                "status": "PENDING_HOD",
                "created_at": {"$lte": five_min_ago},
                "reminder_5m_sent": {"$ne": True},
            }
        ).limit(20)
    )
    hod_cache: tuple[dict[str, list[ObjectId]], list[ObjectId]] | None = None
    if stale_pending:
        hod_cache = _load_hod_routing()
        hod_by_dept, all_hod_ids = hod_cache
        for p in stale_pending:
            dept = (p.get("department") or "").strip().upper()
            recipients = hod_by_dept.get(dept) or all_hod_ids
            if recipients:
                notify_users(
                    recipient_user_ids=recipients,
                    event_type="PENDING_REMINDER_5M",
                    title="Pending Approval Reminder (5+ min)",
                    message=(
                        f"{p.get('student_name')} ({p.get('student_code') or 'Student'}) "
                        f"is waiting for gate pass approval ({p.get('destination')})."
                    ),
                    related_pass_id=p["_id"],
                )
            passes_col.update_one({"_id": p["_id"]}, {"$set": {"reminder_5m_sent": True}})

    # 2. Overdue return alerts (for TWO_WAY passes in EXITED state past expected_return_time)
    overdue_passes = list(
        passes_col.find(
            {
                "pass_state": "EXITED",
                "pass_mode": {"$ne": "ONE_WAY"},
                "expected_return_time": {"$ne": None, "$lt": now},
                "overdue_alert_sent": {"$ne": True},
            }
        ).limit(20)
    )
    if overdue_passes:
        if hod_cache is None:
            hod_cache = _load_hod_routing()
        hod_by_dept, all_hod_ids = hod_cache
        sec_ids = [u["_id"] for u in UserRepository.list_active_by_role("SECURITY")]
        prin_ids = [u["_id"] for u in UserRepository.list_active_by_role("PRINCIPAL")]

        for p in overdue_passes:
            dept = (p.get("department") or "").strip().upper()
            recipients = (hod_by_dept.get(dept) or all_hod_ids) + sec_ids + prin_ids
            if p.get("student_user_id"):
                recipients.append(p["student_user_id"])
            if recipients:
                notify_users(
                    recipient_user_ids=recipients,
                    event_type="OVERDUE_RETURN_ALERT",
                    title="Overdue Campus Return Alert",
                    message=(
                        f"{p.get('student_name')} ({p.get('student_code') or 'N/A'}) "
                        f"did not return to campus within the expected return time (Pass {p.get('pass_code')})."
                    ),
                    related_pass_id=p["_id"],
                )
            passes_col.update_one({"_id": p["_id"]}, {"$set": {"overdue_alert_sent": True}})
