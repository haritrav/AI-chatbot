"""Pydantic schemas for chat, conversations, documents, tickets, and admin."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator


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

    @field_validator("message")
    @classmethod
    def validate_non_empty_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty.")
        return cleaned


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
    rating: int | None = None
    feedback_comment: str | None = None
    feedback_submitted_at: datetime | None = None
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
    rating: int | None = None
    feedback_comment: str | None = None
    feedback_submitted_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    messages: list[MessageOut]


class ConversationFeedbackRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    feedback_comment: str | None = Field(default=None, max_length=1500)
    close_conversation: bool = True

    @field_validator("feedback_comment")
    @classmethod
    def clean_feedback_comment(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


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


class DocumentStatusOut(BaseModel):
    id: UUID
    title: str
    filename: str
    file_type: str
    file_size: int
    processing_status: str
    error_message: str | None
    chunk_count: int
    version: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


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


class RecentQuestionOut(BaseModel):
    conversation_id: str
    question: str
    answer_preview: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    created_at: str


class RecentSupportActivityOut(BaseModel):
    id: str
    ticket_number: str
    issue: str
    category: str
    priority: str
    status: str
    updated_at: str
    latest_note: str | None = None


class CustomerDashboardOut(BaseModel):
    customer_name: str
    total_conversations: int
    active_tickets: int
    recent_conversations: list[ConversationOut] = Field(default_factory=list)
    recent_support_activity: list[RecentSupportActivityOut] = Field(default_factory=list)
    recently_answered_questions: list[RecentQuestionOut] = Field(default_factory=list)


class AuditLogOut(BaseModel):
    id: str
    action: str
    target_type: str
    target_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class AdminDashboardOut(BaseModel):
    total_users: int
    total_customers: int
    total_conversations: int
    total_documents: int
    indexed_documents: int
    total_tickets: int
    open_tickets: int
    resolved_tickets: int
    handoff_count: int
    avg_response_time_ms: float
    total_ai_responses: int
    successful_answer_rate: float
    handoff_rate: float
    refusal_rate: float
    recent_audit_logs: list[AuditLogOut] = Field(default_factory=list)
    security_summary: "SecurityDashboardSummaryOut | None" = None


class SecurityDashboardSummaryOut(BaseModel):
    total_suspicious_events: int
    low_risk_events: int
    medium_risk_events: int
    high_risk_events: int
    critical_incidents: int
    blocked_requests: int
    rate_limited_requests: int
    events_awaiting_review: int
    restricted_users_count: int = 0


class SecurityEventOut(BaseModel):
    id: UUID
    user_id: UUID | None = None
    user_email: str | None = None
    user_name: str | None = None
    session_id: str | None = None
    ip_address: str | None = None
    event_type: str
    activity_classification: str
    risk_points: int
    risk_score: int
    risk_classification: str
    detection_reason: str
    action_taken: str
    review_status: str
    investigation_notes: str | None = None
    reviewed_by: UUID | None = None
    reviewed_at: datetime | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class SecurityEventReviewRequest(BaseModel):
    review_status: Literal["pending", "confirmed", "false_positive", "resolved"]
    investigation_notes: str | None = Field(default=None, max_length=1000)


class SecurityUserRestrictRequest(BaseModel):
    minutes: int = Field(default=30, ge=1, le=10080)
    reason: str = Field(min_length=5, max_length=240)


class SecurityUserRestoreRequest(BaseModel):
    reason: str = Field(
        default="Access restored after administrator security review.",
        min_length=3,
        max_length=240,
    )
    resolve_events: bool = True


class DailyConversationCountOut(BaseModel):
    date: str
    count: int


class FrequentlyAskedOut(BaseModel):
    question: str
    count: int


class CategoryCountOut(BaseModel):
    category: str
    count: int


class GuardrailBreakdownOut(BaseModel):
    passed: int
    escalated: int
    blocked_or_off_topic: int


class AdminAnalyticsOut(BaseModel):
    total_ai_responses: int
    successful_answer_rate: float
    handoff_rate: float
    refusal_rate: float
    avg_response_latency_ms: float
    daily_conversations: list[DailyConversationCountOut]
    frequently_asked_questions: list[FrequentlyAskedOut]
    unanswered_question_categories: list[CategoryCountOut]
    guardrail_breakdown: GuardrailBreakdownOut
