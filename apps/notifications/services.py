"""In-app notification service with optional SMTP email delivery."""
from __future__ import annotations

import logging
import smtplib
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
EMAIL_STATUS_SENT = "SENT"
EMAIL_STATUS_FAILED = "FAILED"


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
            email_status = _attempt_email_delivery(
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
