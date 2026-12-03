from dataclasses import dataclass
from uuid import UUID

import jwt

from .config import Settings
from .models.schemas import UserRole
from .utils.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
)


@dataclass(frozen=True)
class Principal:
    user_id: UUID
    role: UserRole


def get_principal(event: dict, settings: Settings) -> Principal:
    if settings.auth_mode == "mock":
        if settings.environment.lower() not in {"development", "dev", "test", "local"}:
            raise ConfigurationError("Mock authentication is only allowed in development")
        if len(settings.mock_jwt_secret.encode("utf-8")) < 32:
            raise ConfigurationError("MOCK_JWT_SECRET must be at least 32 bytes")
        token = _bearer_token(event)
        try:
            claims = jwt.decode(
                token,
                settings.mock_jwt_secret,
                algorithms=["HS256"],
                options={"require": ["exp", "sub", "role"]},
            )
        except jwt.InvalidTokenError as error:
            raise AuthenticationError("Invalid or expired bearer token") from error
        return _principal_from_claims(claims)

    if settings.auth_mode == "claims":
        claims = _authorizer_claims(event)
        if claims is None:
            raise AuthenticationError("Verified authorizer claims are required")
        return _principal_from_claims(claims)

    raise ConfigurationError(f"Unsupported auth mode: {settings.auth_mode}")


def require_roles(principal: Principal, *roles: UserRole) -> None:
    if principal.role not in roles:
        raise AuthorizationError("You do not have permission to perform this action")


def _bearer_token(event: dict) -> str:
    headers = event.get("headers") or {}
    authorization = next(
        (value for key, value in headers.items() if key.lower() == "authorization"),
        "",
    )
    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise AuthenticationError("A bearer token is required")
    return token.strip()


def _authorizer_claims(event: dict) -> dict | None:
    request_context = event.get("requestContext") or {}
    authorizer = request_context.get("authorizer") or {}
    claims = authorizer.get("claims")
    if claims is None:
        claims = (authorizer.get("jwt") or {}).get("claims")
    return claims if isinstance(claims, dict) else None


def _principal_from_claims(claims: dict) -> Principal:
    subject = claims.get("sub")
    role = claims.get("role") or claims.get("custom:role")
    if not isinstance(subject, str) or not isinstance(role, str):
        raise AuthenticationError("Token is missing required identity claims")
    try:
        user_id = UUID(subject)
        user_role = UserRole(role)
    except ValueError as error:
        raise AuthenticationError("Token contains invalid identity claims") from error
    return Principal(user_id=user_id, role=user_role)
