"""Notification API views."""
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Notification
from .serializers import NotificationSerializer


@extend_schema(tags=["Notifications"])
class NotificationListView(generics.ListAPIView):
    """List notifications belonging to the authenticated user."""

    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Notification.objects.none()
        qs = Notification.objects.filter(recipient=self.request.user)
        is_read = self.request.query_params.get("is_read")
        if is_read is not None:
            if is_read.lower() in {"true", "1"}:
                qs = qs.filter(is_read=True)
            elif is_read.lower() in {"false", "0"}:
                qs = qs.filter(is_read=False)
        return qs


@extend_schema(tags=["Notifications"], request=None, responses={200: NotificationSerializer})
class MarkNotificationReadView(APIView):
    """Mark a single owned notification as read."""

    permission_classes = [IsAuthenticated]

    def patch(self, request, pk: int):
        notification = generics.get_object_or_404(
            Notification,
            pk=pk,
            recipient=request.user,
        )
        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=["is_read"])
        return Response(NotificationSerializer(notification).data, status=status.HTTP_200_OK)


@extend_schema(tags=["Notifications"], request=None, responses={200: dict})
class MarkAllNotificationsReadView(APIView):
    """Mark all unread notifications of the authenticated user as read."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        updated_count = Notification.objects.filter(
            recipient=request.user,
            is_read=False,
        ).update(is_read=True)
        return Response(
            {"detail": "All notifications marked as read.", "updated_count": updated_count},
            status=status.HTTP_200_OK,
        )
