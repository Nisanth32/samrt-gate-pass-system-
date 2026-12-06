from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.utils import OpenApiTypes, extend_schema
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class RootInfoView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        base = request.build_absolute_uri('/').rstrip('/')
        return Response({
            'service': 'SMART GATE PASS Backend',
            'institution': 'Indra Ganesan College of Engineering',
            'endpoints': {
                'swagger_ui': f'{base}/api/docs/',
                'redoc': f'{base}/api/redoc/',
                'openapi_schema': f'{base}/api/schema/',
                'health': f'{base}/api/health/',
                'admin': f'{base}/admin/',
                'auth_login': f'{base}/api/auth/login/',
            },
        })


class HealthCheckView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return Response({'status': 'ok', 'service': 'SMART GATE PASS Backend'})


urlpatterns = [
    path('', RootInfoView.as_view(), name='root-info'),
    path('admin/', admin.site.urls),
    path('api/health/', HealthCheckView.as_view(), name='health-check'),
    # OpenAPI / Swagger Documentation
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
    # REST API Modules
    path('api/auth/', include('accounts.urls')),
    path('api/student/', include('gatepasses.urls')),
    path('api/hod/', include('gatepasses.hod_urls')),
    path('api/security/', include('security.urls')),
    path('api/notifications/', include('notifications.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
