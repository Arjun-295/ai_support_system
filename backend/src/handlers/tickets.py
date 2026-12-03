import base64
import binascii
import json
from functools import lru_cache
from uuid import UUID

from pydantic import BaseModel, ValidationError as PydanticValidationError

from ..auth import get_principal, require_roles
from ..config import Settings, get_settings
from ..integrations.postgres import create_engine_and_session
from ..models.schemas import (
    TicketAssignment,
    TicketCreate,
    TicketPriority,
    TicketReplyCreate,
    TicketStatus,
    TicketStatusUpdate,
    TicketUpdate,
    UserRole,
)
from ..services.tickets import TicketService
from ..utils.exceptions import AppError, NotFoundError, ValidationError
from ..utils.responses import error_response, success_response


@lru_cache
def _session_factory(database_url: str):
    _, factory = create_engine_and_session(database_url)
    return factory


def handler(event: dict, context: object) -> dict:
    settings = get_settings()
    try:
        principal = get_principal(event, settings)
        factory = _session_factory(settings.resolved_database_url())
        with factory() as session:
            data, status_code = _dispatch(
                event,
                principal,
                TicketService(session),
            )
        return _lambda_response(success_response(data, status_code=status_code))
    except AppError as error:
        return _lambda_response(error_response(error))
    except PydanticValidationError as error:
        validation_error = ValidationError(
            "Request validation failed",
            details=error.errors(),
        )
        return _lambda_response(error_response(validation_error))


def _dispatch(event: dict, principal, service: TicketService) -> tuple[object, int]:
    method = (
        event.get("httpMethod")
        or (event.get("requestContext", {}).get("http") or {}).get("method")
        or ""
    ).upper()
    path = event.get("path", "").rstrip("/")
    parts = path.strip("/").split("/")
    query = event.get("queryStringParameters") or {}

    if path == "/api/v1/tickets":
        if method == "POST":
            key = _header(event, "Idempotency-Key")
            return service.create_ticket(
                principal,
                TicketCreate.model_validate(_body(event)),
                key,
            ), 201
        if method == "GET":
            return service.list_tickets(
                principal,
                status=_enum_query(TicketStatus, query.get("status"), "status"),
                priority=_enum_query(TicketPriority, query.get("priority"), "priority"),
                assigned_to=_uuid_query(query.get("assigned_to"), "assigned_to"),
                limit=_int_query(query.get("limit"), "limit", default=20),
                offset=_int_query(query.get("offset"), "offset", default=0),
            ), 200

    if path == "/api/v1/admin/tickets" and method == "GET":
        require_roles(principal, UserRole.AGENT, UserRole.ADMIN)
        return service.list_tickets(
            principal,
            status=_enum_query(TicketStatus, query.get("status"), "status"),
            priority=_enum_query(TicketPriority, query.get("priority"), "priority"),
            assigned_to=_uuid_query(query.get("assigned_to"), "assigned_to"),
            limit=_int_query(query.get("limit"), "limit", default=20),
            offset=_int_query(query.get("offset"), "offset", default=0),
        ), 200

    if len(parts) >= 4 and parts[:3] == ["api", "v1", "tickets"]:
        ticket_id = _parse_uuid(parts[3], "ticket_id")
        if len(parts) == 4:
            if method == "GET":
                return service.get_ticket(principal, ticket_id), 200
            if method == "PATCH":
                return service.update_ticket(
                    principal,
                    ticket_id,
                    TicketUpdate.model_validate(_body(event)),
                ), 200
        if len(parts) == 5 and parts[4] == "status" and method == "PATCH":
            return service.change_status(
                principal,
                ticket_id,
                TicketStatusUpdate.model_validate(_body(event)),
            ), 200
        if len(parts) == 5 and parts[4] == "messages" and method == "POST":
            return service.add_reply(
                principal,
                ticket_id,
                TicketReplyCreate.model_validate(_body(event)),
            ), 201

    if (
        len(parts) == 6
        and parts[:3] == ["api", "v1", "admin"]
        and parts[3] == "tickets"
        and parts[5] == "assign"
        and method == "PATCH"
    ):
        require_roles(principal, UserRole.AGENT, UserRole.ADMIN)
        return service.assign_ticket(
            principal,
            _parse_uuid(parts[4], "ticket_id"),
            TicketAssignment.model_validate(_body(event)),
        ), 200

    raise NotFoundError("Route not found")


def _body(event: dict) -> dict:
    raw_body = event.get("body")
    if raw_body is None or raw_body == "":
        return {}
    if event.get("isBase64Encoded"):
        try:
            raw_body = base64.b64decode(raw_body, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError) as error:
            raise ValidationError("Request body is not valid base64-encoded UTF-8") from error
    try:
        body = json.loads(raw_body)
    except (json.JSONDecodeError, TypeError) as error:
        raise ValidationError("Request body must be valid JSON") from error
    if not isinstance(body, dict):
        raise ValidationError("Request body must be a JSON object")
    return body


def _header(event: dict, name: str) -> str:
    headers = event.get("headers") or {}
    return next(
        (str(value) for key, value in headers.items() if key.lower() == name.lower()),
        "",
    )


def _enum_query(enum_type, value: str | None, name: str):
    if value is None:
        return None
    try:
        return enum_type(value)
    except ValueError as error:
        allowed = ", ".join(member.value for member in enum_type)
        raise ValidationError(f"{name} must be one of: {allowed}") from error


def _int_query(value: str | None, name: str, *, default: int) -> int:
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as error:
        raise ValidationError(f"{name} must be an integer") from error


def _uuid_query(value: str | None, name: str) -> UUID | None:
    if value is None:
        return None
    return _parse_uuid(value, name)


def _parse_uuid(value: str, name: str) -> UUID:
    try:
        return UUID(value)
    except ValueError as error:
        raise ValidationError(f"{name} must be a UUID") from error


def _lambda_response(response: dict) -> dict:
    response["body"] = json.dumps(_jsonable(response["body"]), default=str)
    response["headers"] = {"content-type": "application/json"}
    return response


def _jsonable(value):
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value
