"""Consistent JSON response helpers for REST API endpoints."""
from __future__ import annotations

import math
from typing import Any

from rest_framework import status
from rest_framework.response import Response


def success_response(
    data: Any = None,
    *,
    message: str = "OK",
    status_code: int = status.HTTP_200_OK,
) -> Response:
    return Response(
        {
            "success": True,
            "message": message,
            "data": data,
        },
        status=status_code,
    )


def created_response(
    data: Any = None,
    *,
    message: str = "Created",
) -> Response:
    return success_response(
        data,
        message=message,
        status_code=status.HTTP_201_CREATED,
    )


def paginated_response(
    items: list[Any],
    *,
    page: int,
    page_size: int,
    total: int,
    message: str = "OK",
) -> Response:
    total_pages = math.ceil(total / page_size) if page_size > 0 and total > 0 else 0
    return success_response(
        {
            "items": items,
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_previous": page > 1 and total_pages > 0,
            },
        },
        message=message,
        status_code=status.HTTP_200_OK,
    )
