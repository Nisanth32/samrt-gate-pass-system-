from django.urls import path
from notifications.views import (
    NotificationListView,
    NotificationMarkReadView,
    NotificationReadAllView,
)

app_name = 'notifications'

urlpatterns = [
    path('', NotificationListView.as_view(), name='list'),
    path('<int:pk>/read/', NotificationMarkReadView.as_view(), name='mark-read'),
    path('read-all/', NotificationReadAllView.as_view(), name='read-all'),
]
