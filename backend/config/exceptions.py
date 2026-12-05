"""Consistent API exception handler."""
from rest_framework.views import exception_handler


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return response

    data = response.data
    if isinstance(data, dict):
        if "detail" in data:
            payload = {
                "detail": str(data["detail"]),
                "errors": data if len(data) > 1 else None,
            }
        else:
            payload = {
                "detail": "Validation failed.",
                "errors": data,
            }
    elif isinstance(data, list):
        payload = {
            "detail": str(data[0]) if data else "Request failed.",
            "errors": data,
        }
    else:
        payload = {"detail": str(data), "errors": None}

    response.data = payload
    return response
