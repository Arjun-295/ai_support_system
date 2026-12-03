import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.auth import Principal
from src.models.orm import User
from src.models.schemas import (
    TicketAssignment,
    TicketCategory,
    TicketCreate,
    TicketPriority,
    TicketReplyCreate,
    TicketStatus,
    TicketStatusUpdate,
    TicketUpdate,
    UserRole,
)
from src.services.tickets import TicketService
from src.utils.exceptions import ConflictError, NotFoundError


@pytest.fixture
def db_session_factory():
    database_url = os.environ.get("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL repository tests")

    engine = create_engine(database_url, pool_pre_ping=True)
    connection = engine.connect()
    outer_transaction = connection.begin()

    def create_session():
        return Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

    try:
        yield create_session
    finally:
        outer_transaction.rollback()
        connection.close()
        engine.dispose()


def _call_service(session_factory, method, *args, **kwargs):
    with session_factory() as session:
        return getattr(TicketService(session), method)(*args, **kwargs)


def test_postgres_ticket_workflow_is_transactional_and_scoped(db_session_factory):
    customer_id = uuid4()
    other_customer_id = uuid4()
    agent_id = uuid4()
    with db_session_factory() as session, session.begin():
        session.add_all(
            [
                User(
                    user_id=customer_id,
                    email=f"{customer_id}@example.test",
                    name="Customer",
                    role=UserRole.CUSTOMER.value,
                ),
                User(
                    user_id=other_customer_id,
                    email=f"{other_customer_id}@example.test",
                    name="Other customer",
                    role=UserRole.CUSTOMER.value,
                ),
                User(
                    user_id=agent_id,
                    email=f"{agent_id}@example.test",
                    name="Agent",
                    role=UserRole.AGENT.value,
                ),
            ]
        )

    customer = Principal(customer_id, UserRole.CUSTOMER)
    agent = Principal(agent_id, UserRole.AGENT)
    request = TicketCreate(
        subject="Payment issue",
        description="The card was charged but the order failed",
        category=TicketCategory.PAYMENT,
        priority=TicketPriority.HIGH,
    )

    ticket = _call_service(
        db_session_factory, "create_ticket", customer, request, "integration-key-1"
    )
    replay = _call_service(
        db_session_factory, "create_ticket", customer, request, "integration-key-1"
    )
    assert replay.ticket_id == ticket.ticket_id
    assert ticket.ticket_code.startswith("TKT-")

    changed_request = request.model_copy(update={"description": "Different payload"})
    with pytest.raises(ConflictError):
        _call_service(
            db_session_factory,
            "create_ticket",
            customer,
            changed_request,
            "integration-key-1",
        )

    second_ticket = _call_service(
        db_session_factory, "create_ticket", customer, request, "integration-key-2"
    )
    page = _call_service(
        db_session_factory, "list_tickets", customer, limit=1, offset=0
    )
    assert page.total == 2
    assert len(page.items) == 1

    updated = _call_service(
        db_session_factory,
        "update_ticket",
        customer,
        second_ticket.ticket_id,
        TicketUpdate(subject="Updated payment issue"),
    )
    assert updated.subject == "Updated payment issue"

    with pytest.raises(NotFoundError):
        _call_service(
            db_session_factory,
            "get_ticket",
            Principal(other_customer_id, UserRole.CUSTOMER),
            ticket.ticket_id,
        )

    _call_service(
        db_session_factory,
        "assign_ticket",
        agent,
        ticket.ticket_id,
        TicketAssignment(assigned_to=agent_id),
    )
    _call_service(
        db_session_factory,
        "add_reply",
        customer,
        ticket.ticket_id,
        TicketReplyCreate(content="Here is the receipt number."),
    )
    _call_service(
        db_session_factory,
        "add_reply",
        agent,
        ticket.ticket_id,
        TicketReplyCreate(content="Thanks, we are investigating."),
    )
    _call_service(
        db_session_factory,
        "change_status",
        agent,
        ticket.ticket_id,
        TicketStatusUpdate(status=TicketStatus.IN_PROGRESS),
    )
    _call_service(
        db_session_factory,
        "change_status",
        agent,
        ticket.ticket_id,
        TicketStatusUpdate(status=TicketStatus.RESOLVED),
    )
    _call_service(
        db_session_factory,
        "change_status",
        customer,
        ticket.ticket_id,
        TicketStatusUpdate(status=TicketStatus.CLOSED),
    )

    detail = _call_service(
        db_session_factory, "get_ticket", customer, ticket.ticket_id
    )
    assert detail.status == TicketStatus.CLOSED
    assert {message.author_role for message in detail.messages} == {
        UserRole.CUSTOMER,
        UserRole.AGENT,
    }
    assert len(detail.messages) == 2
