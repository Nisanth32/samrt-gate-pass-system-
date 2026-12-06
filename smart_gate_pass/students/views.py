import django_filters
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsHOD, IsStudent
from students.models import StudentProfile
from students.serializers import (
    HODStudentCreateSerializer,
    HODStudentUpdateSerializer,
    StudentProfileSerializer,
)
from students.services import create_student_account, update_student_account


class StudentFilter(django_filters.FilterSet):
    is_active = django_filters.BooleanFilter(field_name='user__is_active')

    class Meta:
        model = StudentProfile
        fields = ['department', 'section', 'academic_year', 'residence_type', 'is_active']


class StudentMeProfileView(APIView):
    permission_classes = [IsStudent]

    @extend_schema(responses={200: StudentProfileSerializer})
    def get(self, request):
        profile = get_object_or_404(
            StudentProfile.objects.select_related('user'),
            user=request.user,
        )
        return Response(
            StudentProfileSerializer(profile, context={'request': request}).data,
            status=status.HTTP_200_OK,
        )


class HODStudentListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsHOD]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filterset_class = StudentFilter
    search_fields = ['full_name', 'register_number', 'user__email']
    ordering_fields = ['register_number', 'full_name', 'academic_year', 'created_at']

    def get_queryset(self):
        return StudentProfile.objects.select_related('user').all()

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return HODStudentCreateSerializer
        return StudentProfileSerializer

    @extend_schema(request=HODStudentCreateSerializer, responses={201: StudentProfileSerializer})
    def create(self, request, *args, **kwargs):
        serializer = HODStudentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = create_student_account(
            validated_data=serializer.validated_data,
            created_by=request.user,
            request=request,
        )
        output = StudentProfileSerializer(profile, context={'request': request}).data
        return Response(output, status=status.HTTP_201_CREATED)


class HODStudentDetailUpdateView(APIView):
    permission_classes = [IsHOD]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def _get_student(self, pk):
        return get_object_or_404(StudentProfile.objects.select_related('user'), pk=pk)

    @extend_schema(responses={200: StudentProfileSerializer})
    def get(self, request, pk):
        profile = self._get_student(pk)
        return Response(
            StudentProfileSerializer(profile, context={'request': request}).data,
            status=status.HTTP_200_OK,
        )

    @extend_schema(request=HODStudentUpdateSerializer, responses={200: StudentProfileSerializer})
    def patch(self, request, pk):
        profile = self._get_student(pk)
        serializer = HODStudentUpdateSerializer(
            data=request.data,
            partial=True,
            context={'student': profile},
        )
        serializer.is_valid(raise_exception=True)
        updated = update_student_account(
            profile=profile,
            validated_data=serializer.validated_data,
            updated_by=request.user,
            request=request,
        )
        return Response(
            StudentProfileSerializer(updated, context={'request': request}).data,
            status=status.HTTP_200_OK,
        )
