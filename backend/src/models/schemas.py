from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator


class UserCreate(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=150)
    role: str = Field(pattern="^(CUSTOMER|AGENT|ADMIN)$", default="CUSTOMER")


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    user_id: UUID
    email: EmailStr
    name: str
    role: str
    is_active: bool
    created_at: datetime


class TicketCategory(str, Enum):
    PAYMENT = "PAYMENT"
    TECHNICAL = "TECHNICAL"
    OTHER = "OTHER"


class TicketPriority(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    URGENT = "URGENT"


class TicketStatus(str, Enum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class UserRole(str, Enum):
    CUSTOMER = "CUSTOMER"
    AGENT = "AGENT"
    ADMIN = "ADMIN"


class ConversationCreate(BaseModel):
    customer_id: UUID
    title: str | None = Field(default=None, max_length=255)


class MessageCreate(BaseModel):
    conversation_id: UUID
    role: str = Field(pattern="^(USER|ASSISTANT)$")
    content: str = Field(min_length=1)
    sources: list[dict[str, Any]] = Field(default_factory=list)


class TicketCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1, max_length=10000)
    category: TicketCategory
    priority: TicketPriority
    conversation_id: UUID | None = None


class TicketUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, min_length=1, max_length=10000)
    category: TicketCategory | None = None
    priority: TicketPriority | None = None

    @model_validator(mode="after")
    def require_update_fields(self) -> "TicketUpdate":
        if not any(value is not None for value in self.model_dump().values()):
            raise ValueError("At least one non-null field must be provided")
        return self


class TicketStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: TicketStatus


class TicketAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assigned_to: UUID


class TicketReplyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1, max_length=10000)


class TicketMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    message_id: UUID
    ticket_id: UUID
    author_id: UUID
    author_role: UserRole
    content: str
    created_at: datetime


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ticket_id: UUID
    ticket_code: str
    customer_id: UUID
    assigned_to: UUID | None
    conversation_id: UUID | None
    subject: str
    description: str
    category: TicketCategory
    priority: TicketPriority
    status: TicketStatus
    created_at: datetime
    updated_at: datetime


class TicketDetail(TicketOut):
    messages: list[TicketMessageOut] = Field(default_factory=list)


class TicketPage(BaseModel):
    items: list[TicketOut]
    total: int
    limit: int
    offset: int


class DocumentCreate(BaseModel):
    file_name: str = Field(min_length=1, max_length=255)
    s3_key: str = Field(min_length=1, max_length=512)
    file_type: str = Field(pattern="^(PDF|TXT)$")
    uploaded_by: UUID
