from django.urls import path
from qrpasses.views import StudentQRPassImageView, StudentQRPassListView

app_name = 'qrpasses'

urlpatterns = [
    path('', StudentQRPassListView.as_view(), name='student-qr-list'),
    path('<int:pk>/image/', StudentQRPassImageView.as_view(), name='student-qr-image'),
]
