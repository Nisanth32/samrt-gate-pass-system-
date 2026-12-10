"""Root URL configuration for Smart Gate Pass System backend."""
from django.urls import include, path

from common.views import ApiRootView, HealthCheckView

urlpatterns = [
    path("", ApiRootView.as_view(), name="api-root"),
    path("api/v1/", ApiRootView.as_view(), name="api-v1-root"),
    path("api/v1/health/", HealthCheckView.as_view(), name="health-check"),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/students/", include("apps.students.urls")),
    path("api/v1/staff/", include("apps.staff.urls")),
    path("api/v1/gate-passes/", include("apps.gatepass.urls")),
    path("api/v1/passes/", include("apps.gatepass.urls_passes")),
    path("api/v1/approvals/", include("apps.approvals.urls")),
    path("api/v1/security/", include("apps.security.urls")),
    path("api/v1/notifications/", include("apps.notifications.urls")),
    path("api/v1/audit/", include("apps.audit.urls")),
]
