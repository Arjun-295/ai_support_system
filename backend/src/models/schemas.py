from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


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


class ConversationCreate(BaseModel):
    customer_id: UUID
    title: str | None = Field(default=None, max_length=255)


class MessageCreate(BaseModel):
    conversation_id: UUID
    role: str = Field(pattern="^(USER|ASSISTANT)$")
    content: str = Field(min_length=1)
    sources: list[dict[str, Any]] = Field(default_factory=list)


class TicketCreate(BaseModel):
    customer_id: UUID
    subject: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1)
    category: str = Field(pattern="^(PAYMENT|TECHNICAL|OTHER)$")
    priority: str = Field(pattern="^(LOW|MEDIUM|HIGH|URGENT)$")
    conversation_id: UUID | None = None


class DocumentCreate(BaseModel):
    file_name: str = Field(min_length=1, max_length=255)
    s3_key: str = Field(min_length=1, max_length=512)
    file_type: str = Field(pattern="^(PDF|TXT)$")
    uploaded_by: UUID
