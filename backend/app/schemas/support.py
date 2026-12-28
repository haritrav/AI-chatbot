"""Pydantic schemas for chat, conversations, documents, tickets, and admin."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class CitationOut(BaseModel):
    document_id: str
    title: str
    section_heading: str | None = None
    page_number: int | None = None
    source_url: str | None = None
    score: float
    excerpt: str | None = None


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: UUID | None = None


class MessageOut(BaseModel):
    id: UUID
    conversation_id: UUID
    sender: Literal["user", "assistant", "system"]
    content: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    guardrail_status: str
    latency_ms: int | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatResponse(BaseModel):
    conversation_id: UUID
    conversation_title: str
    user_message: MessageOut
    assistant_message: MessageOut
    citations: list[CitationOut] = Field(default_factory=list)
    guardrail_status: str
    needs_escalation: bool = False
    ticket_number: str | None = None


class ConversationOut(BaseModel):
    id: UUID
    user_id: UUID
    title: str
    status: str
    created_at: datetime
    updated_at: datetime
    last_message_preview: str | None = None
    message_count: int = 0

    model_config = {"from_attributes": True}


class ConversationDetailOut(BaseModel):
    id: UUID
    user_id: UUID
    title: str
    status: str
    created_at: datetime
    updated_at: datetime
    messages: list[MessageOut]


class DocumentOut(BaseModel):
    id: UUID
    title: str
    filename: str
    file_type: str
    file_size: int
    source_url: str | None
    processing_status: str
    error_message: str | None
    chunk_count: int
    version: int
    uploaded_by: UUID | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DocumentDetailOut(DocumentOut):
    preview_text: str | None = None


class TicketCreateRequest(BaseModel):
    conversation_id: UUID | None = None
    category: str = Field(default="general", min_length=2, max_length=60)
    issue: str = Field(min_length=5, max_length=500)
    summary: str | None = Field(default=None, max_length=2000)
    priority: Literal["low", "medium", "high", "urgent"] = "medium"


class TicketUpdateRequest(BaseModel):
    status: Literal["open", "in_progress", "waiting_for_customer", "resolved", "closed"] | None = None
    priority: Literal["low", "medium", "high", "urgent"] | None = None
    assigned_agent: UUID | None = None
    note: str | None = Field(default=None, max_length=2000)
    is_internal: bool = False


class TicketNoteOut(BaseModel):
    id: UUID
    ticket_id: UUID
    author_id: UUID | None
    author_name: str | None = None
    content: str
    is_internal: bool
    created_at: datetime


class TicketOut(BaseModel):
    id: UUID
    ticket_number: str
    user_id: UUID
    customer_name: str | None = None
    customer_email: str | None = None
    conversation_id: UUID | None
    category: str
    issue: str
    summary: str
    priority: str
    status: str
    assigned_agent: UUID | None
    assigned_agent_name: str | None = None
    created_at: datetime
    updated_at: datetime
    notes: list[TicketNoteOut] = Field(default_factory=list)


class AdminUserUpdateRequest(BaseModel):
    is_active: bool | None = None
    role: Literal["customer", "admin"] | None = None


class ContactRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    subject: str = Field(min_length=3, max_length=200)
    message: str = Field(min_length=10, max_length=3000)
