import hashlib
import json
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from ..auth import Principal, require_roles
from ..models.orm import Ticket, TicketMessage
from ..models.schemas import (
    TicketAssignment,
    TicketCreate,
    TicketDetail,
    TicketMessageOut,
    TicketOut,
    TicketPage,
    TicketPriority,
    TicketReplyCreate,
    TicketStatus,
    TicketStatusUpdate,
    TicketUpdate,
    UserRole,
)
from ..repositories.postgres import (
    AgentRepository,
    ConversationRepository,
    TicketMessageRepository,
    TicketRepository,
)
from ..utils.exceptions import ConflictError, NotFoundError, ValidationError

MAX_PAGE_SIZE = 100

STATUS_TRANSITIONS: dict[TicketStatus, dict[TicketStatus, set[UserRole]]] = {
    TicketStatus.OPEN: {
        TicketStatus.IN_PROGRESS: {UserRole.AGENT, UserRole.ADMIN},
    },
    TicketStatus.IN_PROGRESS: {
        TicketStatus.RESOLVED: {UserRole.AGENT, UserRole.ADMIN},
    },
    TicketStatus.RESOLVED: {
        TicketStatus.IN_PROGRESS: {UserRole.AGENT, UserRole.ADMIN},
        TicketStatus.CLOSED: {UserRole.CUSTOMER, UserRole.AGENT, UserRole.ADMIN},
    },
    TicketStatus.CLOSED: {},
}


class TicketService:
    def __init__(self, session: Session):
        self.session = session
        self.tickets = TicketRepository(session)
        self.messages = TicketMessageRepository(session)
        self.conversations = ConversationRepository(session)
        self.agents = AgentRepository(session)

    def create_ticket(
        self,
        principal: Principal,
        request: TicketCreate,
        idempotency_key: str,
    ) -> TicketOut:
        require_roles(principal, UserRole.CUSTOMER)
        key = idempotency_key.strip()
        if not key or len(key) > 128:
            raise ValidationError("Idempotency-Key must contain 1 to 128 characters")
        request_hash = _request_hash(request)

        with self.session.begin():
            existing = self.tickets.get_by_idempotency_key(principal.user_id, key)
            if existing is not None:
                _ensure_same_request(existing, request_hash)
                return TicketOut.model_validate(existing)

            if request.conversation_id is not None:
                conversation = self.conversations.get_for_customer(
                    request.conversation_id,
                    principal.user_id,
                )
                if conversation is None:
                    raise NotFoundError("Conversation not found")

            ticket = self.tickets.create_idempotent(
                customer_id=principal.user_id,
                idempotency_key=key,
                request_hash=request_hash,
                values={
                    "subject": request.subject,
                    "description": request.description,
                    "category": request.category.value,
                    "priority": request.priority.value,
                    "conversation_id": request.conversation_id,
                    "status": TicketStatus.OPEN.value,
                },
            )
            return TicketOut.model_validate(ticket)

    def list_tickets(
        self,
        principal: Principal,
        *,
        status: TicketStatus | None = None,
        priority: TicketPriority | None = None,
        assigned_to: UUID | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> TicketPage:
        _validate_pagination(limit, offset)
        if principal.role == UserRole.CUSTOMER:
            if priority is not None or assigned_to is not None:
                raise ValidationError("Customer ticket lists support status filtering only")
            tickets, total = self.tickets.list_for_customer(
                principal.user_id,
                status=status.value if status else None,
                limit=limit,
                offset=offset,
            )
        else:
            tickets, total = self.tickets.list_for_staff(
                status=status.value if status else None,
                priority=priority.value if priority else None,
                assigned_to=assigned_to,
                limit=limit,
                offset=offset,
            )
        return TicketPage(
            items=[TicketOut.model_validate(ticket) for ticket in tickets],
            total=total,
            limit=limit,
            offset=offset,
        )

    def get_ticket(self, principal: Principal, ticket_id: UUID) -> TicketDetail:
        ticket = self._get_visible_ticket(principal, ticket_id)
        if ticket is None:
            raise NotFoundError("Ticket not found")
        return TicketDetail(
            **TicketOut.model_validate(ticket).model_dump(),
            messages=[
                TicketMessageOut.model_validate(message)
                for message in self.messages.list_for_ticket(ticket_id)
            ],
        )

    def update_ticket(
        self,
        principal: Principal,
        ticket_id: UUID,
        request: TicketUpdate,
    ) -> TicketOut:
        with self.session.begin():
            ticket = self._get_visible_ticket(principal, ticket_id)
            if ticket is None:
                raise NotFoundError("Ticket not found")
            if principal.role == UserRole.CUSTOMER and ticket.status != TicketStatus.OPEN.value:
                raise ConflictError("Customers can edit only open tickets")
            if ticket.status == TicketStatus.CLOSED.value:
                raise ConflictError("Closed tickets cannot be edited")

            values = request.model_dump(exclude_unset=True)
            if not any(value is not None for value in values.values()):
                raise ValidationError("At least one non-null field must be provided")
            for name in ("category", "priority"):
                if values.get(name) is not None:
                    values[name] = values[name].value
            for name, value in values.items():
                if value is not None:
                    setattr(ticket, name, value)
            ticket.updated_at = datetime.now(timezone.utc)
            self.session.flush()
            return TicketOut.model_validate(ticket)

    def add_reply(
        self,
        principal: Principal,
        ticket_id: UUID,
        request: TicketReplyCreate,
    ) -> TicketMessageOut:
        with self.session.begin():
            ticket = self._get_visible_ticket(principal, ticket_id)
            if ticket is None:
                raise NotFoundError("Ticket not found")
            if ticket.status == TicketStatus.CLOSED.value:
                raise ConflictError("Closed tickets do not accept replies")
            message = self.messages.add(
                TicketMessage(
                    ticket_id=ticket_id,
                    author_id=principal.user_id,
                    author_role=principal.role.value,
                    content=request.content,
                )
            )
            ticket.updated_at = datetime.now(timezone.utc)
            return TicketMessageOut.model_validate(message)

    def change_status(
        self,
        principal: Principal,
        ticket_id: UUID,
        request: TicketStatusUpdate,
    ) -> TicketOut:
        with self.session.begin():
            ticket = self._get_visible_ticket(principal, ticket_id)
            if ticket is None:
                raise NotFoundError("Ticket not found")

            current = TicketStatus(ticket.status)
            if request.status == current:
                return TicketOut.model_validate(ticket)
            allowed_roles = STATUS_TRANSITIONS[current].get(request.status, set())
            if principal.role not in allowed_roles:
                raise ConflictError(
                    f"Transition from {current.value} to {request.status.value} is not allowed"
                )
            ticket.status = request.status.value
            ticket.updated_at = datetime.now(timezone.utc)
            self.session.flush()
            return TicketOut.model_validate(ticket)

    def assign_ticket(
        self,
        principal: Principal,
        ticket_id: UUID,
        request: TicketAssignment,
    ) -> TicketOut:
        require_roles(principal, UserRole.AGENT, UserRole.ADMIN)
        with self.session.begin():
            ticket = self.tickets.get(ticket_id)
            if ticket is None:
                raise NotFoundError("Ticket not found")
            agent = self.agents.get_active_agent(request.assigned_to)
            if agent is None:
                raise ValidationError("assigned_to must identify an active support agent")
            ticket.assigned_to = agent.user_id
            ticket.updated_at = datetime.now(timezone.utc)
            self.session.flush()
            return TicketOut.model_validate(ticket)

    def _get_visible_ticket(self, principal: Principal, ticket_id: UUID) -> Ticket | None:
        if principal.role == UserRole.CUSTOMER:
            return self.tickets.get_for_customer(ticket_id, principal.user_id)
        return self.tickets.get(ticket_id)


def _validate_pagination(limit: int, offset: int) -> None:
    if limit < 1 or limit > MAX_PAGE_SIZE:
        raise ValidationError(f"limit must be between 1 and {MAX_PAGE_SIZE}")
    if offset < 0:
        raise ValidationError("offset must be non-negative")


def _request_hash(request: TicketCreate) -> str:
    payload = request.model_dump(mode="json", exclude_none=True)
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _ensure_same_request(ticket: Ticket, request_hash: str) -> None:
    if ticket.request_hash != request_hash:
        raise ConflictError("Idempotency-Key was already used with a different request")
