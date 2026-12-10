"""DRF views for student gate pass applications."""
from __future__ import annotations

from rest_framework.views import APIView

from apps.accounts.permissions import IsActiveAuthenticated, IsStudent
from apps.gatepass import services
from apps.gatepass.serializers import GatePassCancelSerializer, GatePassCreateSerializer
from common.responses import created_response, paginated_response, success_response
from common.utils import parse_pagination_params


class GatePassListCreateView(APIView):
    permission_classes = [IsStudent]

    def get(self, request):
        page, page_size = parse_pagination_params(request.query_params)
        items, total = services.list_student_gate_passes(
            request.user,
            query_params=request.query_params,
            page=page,
            page_size=page_size,
        )
        return paginated_response(
            items,
            page=page,
            page_size=page_size,
            total=total,
            message="Gate pass applications fetched.",
        )

    def post(self, request):
        serializer = GatePassCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        created = services.create_gate_pass_application(
            request.user,
            serializer.validated_data,
            request=request,
        )
        return created_response(created, message="Gate pass application submitted.")


class GatePassDetailView(APIView):
    permission_classes = [IsActiveAuthenticated]

    def get(self, request, pass_id: str):
        data = services.get_gate_pass_detail(request.user, pass_id)
        return success_response(data, message="Gate pass application fetched.")


class GatePassCancelView(APIView):
    permission_classes = [IsStudent]

    def post(self, request, pass_id: str):
        serializer = GatePassCancelSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        updated = services.cancel_student_gate_pass(
            request.user,
            pass_id,
            reason=serializer.validated_data.get("reason", ""),
            request=request,
        )
        return success_response(updated, message="Gate pass application cancelled.")
