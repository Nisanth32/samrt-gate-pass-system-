"""REST API views for HOD and Principal approval workflows."""
from __future__ import annotations

from rest_framework.views import APIView

from apps.accounts.permissions import IsHOD, IsPrincipal
from apps.approvals import services
from apps.approvals.serializers import ApproveDecisionSerializer, RejectDecisionSerializer
from apps.gatepass.constants import STATUS_PENDING_HOD, STATUS_PENDING_PRINCIPAL
from common.responses import paginated_response, success_response
from common.utils import parse_pagination_params


class HodPendingListView(APIView):
    permission_classes = [IsHOD]

    def get(self, request):
        page, page_size = parse_pagination_params(request.query_params)
        items, total = services.list_review_queue(
            default_status=STATUS_PENDING_HOD,
            query_params=request.query_params,
            page=page,
            page_size=page_size,
        )
        return paginated_response(
            items,
            page=page,
            page_size=page_size,
            total=total,
            message="HOD review queue fetched.",
        )


class HodReviewDetailView(APIView):
    permission_classes = [IsHOD]

    def get(self, request, pass_id: str):
        data = services.get_review_detail(pass_id)
        return success_response(data, message="Gate pass review detail fetched.")


class HodApproveView(APIView):
    permission_classes = [IsHOD]

    def post(self, request, pass_id: str):
        serializer = ApproveDecisionSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        updated = services.hod_approve(
            request.user,
            pass_id,
            comment=serializer.validated_data.get("comment", ""),
            request=request,
        )
        return success_response(updated, message="Gate pass approved by HOD and forwarded to Principal.")


class HodRejectView(APIView):
    permission_classes = [IsHOD]

    def post(self, request, pass_id: str):
        serializer = RejectDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = services.hod_reject(
            request.user,
            pass_id,
            reason=serializer.validated_data["reason"],
            request=request,
        )
        return success_response(updated, message="Gate pass rejected by HOD.")


class PrincipalPendingListView(APIView):
    permission_classes = [IsPrincipal]

    def get(self, request):
        page, page_size = parse_pagination_params(request.query_params)
        items, total = services.list_review_queue(
            default_status=STATUS_PENDING_PRINCIPAL,
            query_params=request.query_params,
            page=page,
            page_size=page_size,
        )
        return paginated_response(
            items,
            page=page,
            page_size=page_size,
            total=total,
            message="Principal review queue fetched.",
        )


class PrincipalReviewDetailView(APIView):
    permission_classes = [IsPrincipal]

    def get(self, request, pass_id: str):
        data = services.get_review_detail(pass_id)
        return success_response(data, message="Gate pass review detail fetched.")


class PrincipalApproveView(APIView):
    permission_classes = [IsPrincipal]

    def post(self, request, pass_id: str):
        serializer = ApproveDecisionSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        updated = services.principal_approve(
            request.user,
            pass_id,
            comment=serializer.validated_data.get("comment", ""),
            request=request,
        )
        return success_response(updated, message="Gate pass approved by Principal and pass activated.")


class PrincipalRejectView(APIView):
    permission_classes = [IsPrincipal]

    def post(self, request, pass_id: str):
        serializer = RejectDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = services.principal_reject(
            request.user,
            pass_id,
            reason=serializer.validated_data["reason"],
            request=request,
        )
        return success_response(updated, message="Gate pass rejected by Principal.")
