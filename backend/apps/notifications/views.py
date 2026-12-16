"""REST API views for user notifications."""
from __future__ import annotations

import threading

from rest_framework.views import APIView

from apps.accounts.permissions import IsActiveAuthenticated
from apps.notifications import services
from common.exceptions import BadRequestError
from common.responses import paginated_response, success_response
from common.utils import parse_object_id, parse_pagination_params


class NotificationListView(APIView):
    permission_classes = [IsActiveAuthenticated]

    def get(self, request):
        page, page_size = parse_pagination_params(request.query_params)
        raw_is_read = request.query_params.get("is_read")
        is_read: bool | None = None
        if raw_is_read is not None and raw_is_read.strip() != "":
            lowered = raw_is_read.strip().lower()
            if lowered in {"true", "1"}:
                is_read = True
            elif lowered in {"false", "0"}:
                is_read = False
            else:
                raise BadRequestError("Query parameter 'is_read' must be 'true' or 'false'.")

        threading.Thread(
            target=services.sync_pending_and_overdue_alerts,
            daemon=True,
        ).start()

        items, total = services.list_user_notifications(
            user_id=request.user.id,
            is_read=is_read,
            page=page,
            page_size=page_size,
        )
        return paginated_response(
            items,
            page=page,
            page_size=page_size,
            total=total,
            message="Notifications fetched.",
        )


class NotificationMarkReadView(APIView):
    permission_classes = [IsActiveAuthenticated]

    def post(self, request, notification_id: str):
        oid = parse_object_id(notification_id, field_name="notification_id")
        updated = services.mark_notification_read(
            notification_id=oid,
            user_id=request.user.id,
        )
        return success_response(updated, message="Notification marked as read.")


class NotificationMarkAllReadView(APIView):
    permission_classes = [IsActiveAuthenticated]

    def post(self, request):
        count = services.mark_all_notifications_read(user_id=request.user.id)
        return success_response({"marked_count": count}, message="All notifications marked as read.")
