"""Custom domain exceptions and unified DRF exception handling."""
from __future__ import annotations

import logging
from typing import Any

from pymongo.errors import PyMongoError
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base application error carrying safe client-facing metadata."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    code: str = "BAD_REQUEST"
    default_message: str = "Request could not be processed."

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: Any = None,
    ) -> None:
        self.message = message or self.default_message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details = details
        super().__init__(self.message)


class BadRequestError(AppError):
    status_code = status.HTTP_400_BAD_REQUEST
    code = "BAD_REQUEST"
    default_message = "Invalid request parameters."


class AuthenticationFailedError(AppError):
    status_code = status.HTTP_401_UNAUTHORIZED
    code = "AUTHENTICATION_FAILED"
    default_message = "Authentication credentials are invalid or expired."


class PermissionDeniedError(AppError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "PERMISSION_DENIED"
    default_message = "You do not have permission to perform this action."


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "NOT_FOUND"
    default_message = "Requested resource was not found."


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = "CONFLICT"
    default_message = "Operation conflicts with current resource state."


class InvalidTransitionError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = "INVALID_STATE_TRANSITION"
    default_message = "Requested state transition is not permitted."


class DatabaseUnavailableError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "DATABASE_UNAVAILABLE"
    default_message = "Database service is temporarily unavailable."


def build_error_payload(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {
        "success": False,
        "error": {
            "code": code,
            "message": message,
            "details": details,
        },
    }


def custom_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """Convert domain, DRF, and unexpected exceptions into a safe uniform envelope."""
    from rest_framework.views import exception_handler as drf_exception_handler

    if isinstance(exc, AppError):
        return Response(
            build_error_payload(exc.code, exc.message, exc.details),
            status=exc.status_code,
        )

    if isinstance(exc, PyMongoError):
        logger.error("MongoDB operation failed: %s", exc.__class__.__name__)
        return Response(
            build_error_payload(
                DatabaseUnavailableError.code,
                DatabaseUnavailableError.default_message,
            ),
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    response = drf_exception_handler(exc, context)
    if response is not None:
        if isinstance(exc, ValidationError):
            return Response(
                build_error_payload(
                    "VALIDATION_ERROR",
                    "Request validation failed.",
                    response.data,
                ),
                status=response.status_code,
            )

        if isinstance(exc, APIException):
            code = getattr(exc, "default_code", "API_ERROR")
            if isinstance(code, str):
                code = code.upper()
            detail = response.data.get("detail") if isinstance(response.data, dict) else response.data
            message = str(detail) if detail else str(exc)
            return Response(
                build_error_payload(code, message, None),
                status=response.status_code,
            )

    logger.exception("Unhandled exception in API view: %s", exc.__class__.__name__)
    return Response(
        build_error_payload(
            "INTERNAL_SERVER_ERROR",
            "An unexpected internal error occurred.",
        ),
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
