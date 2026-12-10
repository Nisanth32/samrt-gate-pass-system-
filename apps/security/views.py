"""DRF views for security pass verification, exit/return, and gate event logs."""
from __future__ import annotations

from rest_framework.views import APIView

from apps.accounts.permissions import IsSecurity, IsStaff
from apps.security import services
from apps.security.serializers import SecurityPassLookupSerializer
from common.responses import paginated_response, success_response
from common.utils import parse_pagination_params


class SecurityVerifyView(APIView):
    permission_classes = [IsSecurity]

    def post(self, request):
        serializer = SecurityPassLookupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.verify_gate_pass(
            request.user,
            serializer.validated_data,
            request=request,
        )
        return success_response(result, message="Gate pass verified successfully.")


class SecurityExitView(APIView):
    permission_classes = [IsSecurity]

    def post(self, request):
        serializer = SecurityPassLookupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.record_gate_exit(
            request.user,
            serializer.validated_data,
            request=request,
        )
        return success_response(result, message="Student exit recorded successfully.")


class SecurityReturnView(APIView):
    permission_classes = [IsSecurity]

    def post(self, request):
        serializer = SecurityPassLookupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.record_gate_return(
            request.user,
            serializer.validated_data,
            request=request,
        )
        return success_response(result, message="Student return recorded successfully.")


class SecurityEventsListView(APIView):
    permission_classes = [IsStaff]

    def get(self, request):
        page, page_size = parse_pagination_params(request.query_params)
        items, total = services.list_security_events(
            query_params=request.query_params,
            page=page,
            page_size=page_size,
        )
        return paginated_response(
            items,
            page=page,
            page_size=page_size,
            total=total,
            message="Security events fetched.",
        )
