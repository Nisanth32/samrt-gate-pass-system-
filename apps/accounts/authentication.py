"""DRF authentication class verifying JWT access tokens against MongoDB users."""
from __future__ import annotations

from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from apps.accounts.jwt_service import decode_jwt_token
from apps.accounts.principal import MongoUser
from common.exceptions import AuthenticationFailedError, BadRequestError
from common.utils import parse_object_id
from database.repositories.user_repository import UserRepository


class MongoJWTAuthentication(BaseAuthentication):
    """Stateless Bearer JWT authentication backed by PyMongo `users` lookup."""

    keyword = "Bearer"

    def authenticate(self, request):
        auth_header = request.META.get("HTTP_AUTHORIZATION")
        if not auth_header:
            return None

        parts = auth_header.split()
        if len(parts) != 2 or parts[0].lower() != self.keyword.lower():
            raise AuthenticationFailed("Invalid Authorization header. Expected 'Bearer <token>'.")

        raw_token = parts[1].strip()
        if not raw_token:
            raise AuthenticationFailed("Authorization token must not be empty.")

        try:
            payload = decode_jwt_token(raw_token, expected_type="access")
            user_id = parse_object_id(payload["sub"], field_name="sub")
        except (AuthenticationFailedError, BadRequestError) as exc:
            raise AuthenticationFailed(exc.message) from exc

        user_doc = UserRepository.find_by_id(user_id)
        if not user_doc or not user_doc.get("is_active", False):
            raise AuthenticationFailed("User account is inactive or unavailable.")

        return MongoUser(user_doc), payload

    def authenticate_header(self, request) -> str:
        return self.keyword
