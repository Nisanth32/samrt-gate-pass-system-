"""Read-only REST API views for audit logs (restricted to HOD and Principal)."""
from __future__ import annotations

from typing import Any

from rest_framework.views import APIView

from apps.accounts.permissions import IsHODOrPrincipal
from common.responses import paginated_response
from common.utils import parse_object_id, parse_pagination_params, serialize_mongo_doc
from database.repositories.audit_repository import AuditRepository


class AuditLogListView(APIView):
    """Read-only audit history. Students and Security cannot access; no write/delete endpoints."""

    permission_classes = [IsHODOrPrincipal]

    def get(self, request):
        page, page_size = parse_pagination_params(request.query_params)
        filters: dict[str, Any] = {}

        action = (request.query_params.get("action") or "").strip().upper()
        if action:
            filters["action"] = action

        actor_raw = (request.query_params.get("actor_user_id") or "").strip()
        if actor_raw:
            filters["actor_user_id"] = parse_object_id(actor_raw, field_name="actor_user_id")

        target_type = (request.query_params.get("target_type") or "").strip()
        if target_type:
            filters["target_type"] = target_type

        target_id = (request.query_params.get("target_id") or "").strip()
        if target_id:
            filters["target_id"] = target_id

        docs, total = AuditRepository.list_logs(
            filters=filters,
            page=page,
            page_size=page_size,
        )
        items = [serialize_mongo_doc(d) for d in docs]
        return paginated_response(
            items,
            page=page,
            page_size=page_size,
            total=total,
            message="Audit logs fetched.",
        )
