import logging
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def custom_exception_handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        detail = exc.message_dict if hasattr(exc, 'message_dict') else exc.messages
        return Response(
            {
                'success': False,
                'error': 'validation_error',
                'detail': detail,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    response = exception_handler(exc, context)
    if response is not None:
        return Response(
            {
                'success': False,
                'error': response.status_text.lower().replace(' ', '_'),
                'detail': response.data,
            },
            status=response.status_code,
            headers=dict(response.headers),
        )

    logger.exception('Unhandled exception in API view: %s', exc)
    return Response(
        {
            'success': False,
            'error': 'internal_server_error',
            'detail': 'An unexpected server error occurred.',
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
