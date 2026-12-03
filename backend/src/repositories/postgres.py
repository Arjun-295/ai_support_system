from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.orm import Conversation, Document, Message, Ticket, User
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

    def list_for_customer(self, customer_id: UUID, limit: int = 50, offset: int = 0) -> list[Ticket]:
        statement = (
            select(Ticket)
            .where(Ticket.customer_id == customer_id)
            .order_by(Ticket.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.session.scalars(statement))


class DocumentRepository(BaseRepository[Document]):
    def __init__(self, session: Session):
        super().__init__(session, Document)

    def get_by_s3_key(self, s3_key: str) -> Document | None:
        return self.session.scalar(select(Document).where(Document.s3_key == s3_key))
