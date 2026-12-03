from uuid import UUID

import secrets

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..models.orm import Conversation, Document, Message, Ticket, TicketMessage, User
from ..utils.exceptions import ConflictError
from .base import BaseRepository


class UserRepository(BaseRepository[User]):
    def __init__(self, session: Session):
        super().__init__(session, User)

    def get_by_email(self, email: str) -> User | None:
        return self.session.scalar(select(User).where(User.email == email))


class ConversationRepository(BaseRepository[Conversation]):
    def __init__(self, session: Session):
        super().__init__(session, Conversation)

    def list_for_customer(self, customer_id: UUID, limit: int = 50) -> list[Conversation]:
        statement = (
            select(Conversation)
            .where(Conversation.customer_id == customer_id)
            .order_by(Conversation.updated_at.desc())
            .limit(limit)
        )
        return list(self.session.scalars(statement))

    def get_for_customer(self, conversation_id: UUID, customer_id: UUID) -> Conversation | None:
        statement = select(Conversation).where(
            Conversation.conversation_id == conversation_id,
            Conversation.customer_id == customer_id,
        )
        return self.session.scalar(statement)


class MessageRepository(BaseRepository[Message]):
    def __init__(self, session: Session):
        super().__init__(session, Message)

    def list_for_conversation(self, conversation_id: UUID) -> list[Message]:
        statement = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
        )
        return list(self.session.scalars(statement))


class TicketRepository(BaseRepository[Ticket]):
    def __init__(self, session: Session):
        super().__init__(session, Ticket)

    def get_for_customer(self, ticket_id: UUID, customer_id: UUID) -> Ticket | None:
        statement = select(Ticket).where(
            Ticket.ticket_id == ticket_id,
            Ticket.customer_id == customer_id,
        )
        return self.session.scalar(statement)

    def get_by_idempotency_key(self, customer_id: UUID, key: str) -> Ticket | None:
        statement = select(Ticket).where(
            Ticket.customer_id == customer_id,
            Ticket.idempotency_key == key,
        )
        return self.session.scalar(statement)

    def create_idempotent(
        self,
        *,
        customer_id: UUID,
        idempotency_key: str,
        request_hash: str,
        values: dict,
    ) -> Ticket:
        for _ in range(5):
            ticket_code = f"TKT-{secrets.token_hex(5).upper()}"
            statement = (
                insert(Ticket)
                .values(
                    **values,
                    customer_id=customer_id,
                    ticket_code=ticket_code,
                    idempotency_key=idempotency_key,
                    request_hash=request_hash,
                )
                .on_conflict_do_nothing()
                .returning(Ticket)
            )
            created = self.session.scalars(statement).first()
            if created is not None:
                return created

            existing = self.get_by_idempotency_key(customer_id, idempotency_key)
            if existing is not None:
                if existing.request_hash != request_hash:
                    raise ConflictError(
                        "Idempotency-Key was already used with a different request"
                    )
                return existing

        raise ConflictError("Could not allocate a unique ticket code")

    def list_for_customer(
        self,
        customer_id: UUID,
        *,
        status: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Ticket], int]:
        filters = [Ticket.customer_id == customer_id]
        if status is not None:
            filters.append(Ticket.status == status)
        total = self.session.scalar(
            select(func.count()).select_from(Ticket).where(*filters)
        ) or 0
        statement = (
            select(Ticket)
            .where(*filters)
            .order_by(Ticket.created_at.desc(), Ticket.ticket_id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.session.scalars(statement)), total

    def list_for_staff(
        self,
        *,
        status: str | None,
        priority: str | None,
        assigned_to: UUID | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Ticket], int]:
        filters = []
        if status is not None:
            filters.append(Ticket.status == status)
        if priority is not None:
            filters.append(Ticket.priority == priority)
        if assigned_to is not None:
            filters.append(Ticket.assigned_to == assigned_to)
        total = self.session.scalar(
            select(func.count()).select_from(Ticket).where(*filters)
        ) or 0
        statement = (
            select(Ticket)
            .where(*filters)
            .order_by(Ticket.created_at.desc(), Ticket.ticket_id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.session.scalars(statement)), total


class TicketMessageRepository(BaseRepository[TicketMessage]):
    def __init__(self, session: Session):
        super().__init__(session, TicketMessage)

    def list_for_ticket(self, ticket_id: UUID) -> list[TicketMessage]:
        statement = (
            select(TicketMessage)
            .where(TicketMessage.ticket_id == ticket_id)
            .order_by(TicketMessage.created_at.asc(), TicketMessage.message_id.asc())
        )
        return list(self.session.scalars(statement))


class AgentRepository(BaseRepository[User]):
    def __init__(self, session: Session):
        super().__init__(session, User)

    def get_active_agent(self, user_id: UUID) -> User | None:
        statement = select(User).where(
            User.user_id == user_id,
            User.role == "AGENT",
            User.is_active.is_(True),
        )
        return self.session.scalar(statement)


class DocumentRepository(BaseRepository[Document]):
    def __init__(self, session: Session):
        super().__init__(session, Document)

    def get_by_s3_key(self, s3_key: str) -> Document | None:
        return self.session.scalar(select(Document).where(Document.s3_key == s3_key))
