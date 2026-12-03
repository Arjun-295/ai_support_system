from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
import json
from uuid import uuid4

import jwt
import pytest
from pydantic import ValidationError as PydanticValidationError

from src.auth import Principal, get_principal, require_roles
from src.config import Settings
from src.handlers.tickets import _dispatch, _lambda_response
from src.models.orm import Ticket
from src.models.schemas import (
    TicketCategory,
    TicketCreate,
    TicketPriority,
    TicketOut,
    TicketStatus,
    TicketStatusUpdate,
    TicketUpdate,
    UserRole,
)
from src.services import tickets as ticket_service_module
from src.services.tickets import TicketService
from src.utils.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    ConfigurationError,
    NotFoundError,
)
from src.utils.responses import success_response


def _ticket(customer_id, *, status="OPEN", ticket_id=None):
    now = datetime.now(timezone.utc)
    return Ticket(
        ticket_id=ticket_id or uuid4(),
        ticket_code="TKT-ABCDE12345",
        customer_id=customer_id,
        assigned_to=None,
        conversation_id=None,
        subject="Payment issue",
        description="A payment did not go through",
        category="PAYMENT",
        priority="HIGH",
        status=status,
        idempotency_key=None,
        request_hash=None,
        created_at=now,
        updated_at=now,
    )


class _FakeSession:
    def begin(self):
        return nullcontext()

    def flush(self):
        pass


class _FakeTicketRepository:
    records = {}

    def __init__(self, session):
        self.records = type(self).records

    def get_by_idempotency_key(self, customer_id, key):
        return self.records.get((customer_id, key))

    def create_idempotent(self, *, customer_id, idempotency_key, request_hash, values):
        ticket = Ticket(
            ticket_id=uuid4(),
            ticket_code="TKT-ABCDE12345",
            customer_id=customer_id,
            assigned_to=None,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            **values,
        )
        self.records[(customer_id, idempotency_key)] = ticket
        return ticket

    def get_for_customer(self, ticket_id, customer_id):
        return next(
            (
                ticket
                for ticket in self.records.values()
                if ticket.ticket_id == ticket_id and ticket.customer_id == customer_id
            ),
            None,
        )

    def get(self, ticket_id):
        return next(
            (ticket for ticket in self.records.values() if ticket.ticket_id == ticket_id),
            None,
        )


class _FakeMessageRepository:
    def __init__(self, session):
        pass

    def list_for_ticket(self, ticket_id):
        return []


class _FakeConversationRepository:
    def __init__(self, session):
        pass

    def get_for_customer(self, conversation_id, customer_id):
        return object()


class _FakeAgentRepository:
    def __init__(self, session):
        pass


@pytest.fixture
def fake_repositories(monkeypatch):
    _FakeTicketRepository.records = {}
    monkeypatch.setattr(ticket_service_module, "TicketRepository", _FakeTicketRepository)
    monkeypatch.setattr(ticket_service_module, "TicketMessageRepository", _FakeMessageRepository)
    monkeypatch.setattr(ticket_service_module, "ConversationRepository", _FakeConversationRepository)
    monkeypatch.setattr(ticket_service_module, "AgentRepository", _FakeAgentRepository)


def test_mock_auth_requires_signed_unexpired_token():
    settings = Settings(
        _env_file=None,
        environment="development",
        auth_mode="mock",
        mock_jwt_secret="test-secret-with-at-least-32-bytes",
    )
    user_id = uuid4()
    token = jwt.encode(
        {
            "sub": str(user_id),
            "role": "CUSTOMER",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        },
        settings.mock_jwt_secret,
        algorithm="HS256",
    )

    principal = get_principal(
        {"headers": {"Authorization": f"Bearer {token}"}},
        settings,
    )

    assert principal == Principal(user_id=user_id, role=UserRole.CUSTOMER)
    with pytest.raises(AuthenticationError):
        get_principal({"headers": {"Authorization": "Bearer invalid"}}, settings)


def test_mock_auth_is_rejected_outside_development():
    settings = Settings(
        _env_file=None,
        environment="production",
        auth_mode="mock",
        mock_jwt_secret="test-secret-with-at-least-32-bytes",
    )
    with pytest.raises(ConfigurationError, match="only allowed in development"):
        get_principal({}, settings)


def test_mock_auth_rejects_short_signing_secret():
    settings = Settings(
        _env_file=None,
        environment="development",
        auth_mode="mock",
        mock_jwt_secret="too-short",
    )
    with pytest.raises(ConfigurationError, match="at least 32 bytes"):
        get_principal({}, settings)


def test_claims_auth_uses_api_gateway_authorizer_claims():
    user_id = uuid4()
    settings = Settings(_env_file=None, auth_mode="claims")

    principal = get_principal(
        {
            "requestContext": {
                "authorizer": {
                    "jwt": {
                        "claims": {"sub": str(user_id), "custom:role": "AGENT"}
                    }
                }
            }
        },
        settings,
    )

    assert principal == Principal(user_id=user_id, role=UserRole.AGENT)


def test_require_roles_rejects_customer_for_staff_action():
    with pytest.raises(AuthorizationError):
        require_roles(
            Principal(uuid4(), UserRole.CUSTOMER),
            UserRole.AGENT,
            UserRole.ADMIN,
        )


def test_ticket_create_rejects_client_supplied_customer_id():
    with pytest.raises(PydanticValidationError):
        TicketCreate.model_validate(
            {
                "customer_id": str(uuid4()),
                "subject": "Payment issue",
                "description": "A payment did not go through",
                "category": "PAYMENT",
                "priority": "HIGH",
            }
        )


def test_ticket_update_requires_a_non_null_field():
    with pytest.raises(PydanticValidationError):
        TicketUpdate()
    with pytest.raises(PydanticValidationError):
        TicketUpdate(subject=None)


def test_ticket_post_route_requires_and_forwards_idempotency_key():
    customer_id = uuid4()
    principal = Principal(customer_id, UserRole.CUSTOMER)

    class ServiceStub:
        def create_ticket(self, route_principal, request, idempotency_key):
            assert route_principal == principal
            assert request.subject == "Payment issue"
            assert idempotency_key == "retry-1"
            return {"ticket_id": "created"}

    result, status_code = _dispatch(
        {
            "httpMethod": "POST",
            "path": "/api/v1/tickets",
            "headers": {"idempotency-key": "retry-1"},
            "body": (
                '{"subject":"Payment issue","description":"Payment failed",'
                '"category":"PAYMENT","priority":"HIGH"}'
            ),
        },
        principal,
        ServiceStub(),
    )

    assert status_code == 201
    assert result == {"ticket_id": "created"}


def test_lambda_response_serializes_models_inside_envelope():
    ticket = _ticket(uuid4())

    response = _lambda_response(success_response(TicketOut.model_validate(ticket)))
    decoded = json.loads(response["body"])

    assert decoded["data"]["ticket_code"] == ticket.ticket_code
    assert response["headers"]["content-type"] == "application/json"


def test_ticket_create_idempotency_replays_and_conflicts(fake_repositories):
    customer_id = uuid4()
    principal = Principal(customer_id, UserRole.CUSTOMER)
    service = TicketService(_FakeSession())
    request = TicketCreate(
        subject="Payment issue",
        description="A payment did not go through",
        category=TicketCategory.PAYMENT,
        priority=TicketPriority.HIGH,
    )

    created = service.create_ticket(principal, request, "request-123")
    replay = service.create_ticket(principal, request, "request-123")
    assert created.ticket_id == replay.ticket_id

    changed_request = request.model_copy(update={"description": "Different request"})
    with pytest.raises(ConflictError, match="different request"):
        service.create_ticket(principal, changed_request, "request-123")


def test_customer_cannot_retrieve_another_customers_ticket(fake_repositories):
    owner = uuid4()
    outsider = uuid4()
    ticket = _ticket(owner)
    _FakeTicketRepository.records[(owner, "seed")] = ticket
    service = TicketService(_FakeSession())

    with pytest.raises(NotFoundError):
        service.get_ticket(Principal(outsider, UserRole.CUSTOMER), ticket.ticket_id)


def test_customer_cannot_transition_open_ticket_to_closed(fake_repositories):
    customer_id = uuid4()
    ticket = _ticket(customer_id)
    _FakeTicketRepository.records[(customer_id, "seed")] = ticket
    service = TicketService(_FakeSession())

    with pytest.raises(ConflictError):
        service.change_status(
            Principal(customer_id, UserRole.CUSTOMER),
            ticket.ticket_id,
            TicketStatusUpdate(status=TicketStatus.CLOSED),
        )
    assert ticket.status == "OPEN"


def test_agent_can_transition_open_ticket_to_in_progress(fake_repositories):
    customer_id = uuid4()
    ticket = _ticket(customer_id)
    _FakeTicketRepository.records[(customer_id, "seed")] = ticket
    service = TicketService(_FakeSession())

    updated = service.change_status(
        Principal(uuid4(), UserRole.AGENT),
        ticket.ticket_id,
        TicketStatusUpdate(status=TicketStatus.IN_PROGRESS),
    )

    assert updated.status == TicketStatus.IN_PROGRESS
