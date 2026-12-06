from django.urls import path
from students.views import HODStudentDetailUpdateView, HODStudentListCreateView

app_name = 'students'

urlpatterns = [
    path('', HODStudentListCreateView.as_view(), name='hod-student-list-create'),
    path('<int:pk>/', HODStudentDetailUpdateView.as_view(), name='hod-student-detail'),
]
