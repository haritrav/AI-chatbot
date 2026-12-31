export type UserRole = "customer" | "admin";

export interface User {
  id: string;
  full_name: string;
  email: string;
  phone: string | null;
  role: UserRole;
  is_verified: boolean;
  is_active: boolean;
  restricted_until?: string | null;
  restriction_reason?: string | null;
  notification_preferences: {
    email_ticket_updates?: boolean;
    email_security_alerts?: boolean;
  };
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  csrf_token: string;
  user: User;
}

export interface Citation {
  document_id: string;
  title: string;
  section_heading?: string | null;
  page_number?: number | null;
  source_url?: string | null;
  score: number;
  excerpt?: string | null;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  sender: "user" | "assistant" | "system";
  content: string;
  citations: Citation[];
  guardrail_status: string;
  latency_ms?: number | null;
  created_at: string;
}

export interface ChatResponse {
  conversation_id: string;
  conversation_title: string;
  user_message: ChatMessage;
  assistant_message: ChatMessage;
  citations: Citation[];
  guardrail_status: string;
  needs_escalation: boolean;
  ticket_number?: string | null;
}

export interface ConversationSummary {
  id: string;
  user_id: string;
  title: string;
  status: string;
  rating?: number | null;
  feedback_comment?: string | null;
  feedback_submitted_at?: string | null;
  created_at: string;
  updated_at: string;
  last_message_preview?: string | null;
  message_count: number;
}

export interface ConversationDetail {
  id: string;
  user_id: string;
  title: string;
  status: string;
  rating?: number | null;
  feedback_comment?: string | null;
  feedback_submitted_at?: string | null;
  created_at: string;
  updated_at: string;
  messages: ChatMessage[];
}

export interface KnowledgeDocument {
  id: string;
  title: string;
  filename: string;
  file_type: string;
  file_size: number;
  source_url?: string | null;
  processing_status: "pending" | "processing" | "indexed" | "failed";
  error_message?: string | null;
  chunk_count: number;
  version: number;
  uploaded_by?: string | null;
  created_at: string;
  updated_at: string;
  preview_text?: string | null;
}

export interface TicketNote {
  id: string;
  ticket_id: string;
  author_id?: string | null;
  author_name?: string | null;
  content: string;
  is_internal: boolean;
  created_at: string;
}

export interface SupportTicket {
  id: string;
  ticket_number: string;
  user_id: string;
  customer_name?: string | null;
  customer_email?: string | null;
  conversation_id?: string | null;
  category: string;
  issue: string;
  summary: string;
  priority: "low" | "medium" | "high" | "urgent";
  status: "open" | "in_progress" | "waiting_for_customer" | "resolved" | "closed";
  assigned_agent?: string | null;
  assigned_agent_name?: string | null;
  created_at: string;
  updated_at: string;
  notes: TicketNote[];
}

export interface RecentSupportActivity {
  id: string;
  ticket_number: string;
  issue: string;
  category: string;
  priority: "low" | "medium" | "high" | "urgent" | string;
  status: "open" | "in_progress" | "waiting_for_customer" | "resolved" | "closed" | string;
  updated_at: string;
  latest_note?: string | null;
}

export interface CustomerOverview {
  customer_name: string;
  total_conversations: number;
  active_tickets: number;
  recent_conversations: ConversationSummary[];
  recent_support_activity: RecentSupportActivity[];
  recently_answered_questions: Array<{
    conversation_id: string;
    question: string;
    answer_preview: string;
    citations: Citation[];
    created_at: string;
  }>;
}

export interface AdminDashboardStats {
  total_users: number;
  total_customers: number;
  total_conversations: number;
  total_documents: number;
  indexed_documents: number;
  total_tickets: number;
  open_tickets: number;
  resolved_tickets: number;
  handoff_count: number;
  avg_response_time_ms: number;
  total_ai_responses: number;
  successful_answer_rate: number;
  handoff_rate: number;
  refusal_rate: number;
  recent_audit_logs: Array<{
    id: string;
    action: string;
    target_type: string;
    target_id?: string | null;
    details: Record<string, unknown>;
    created_at: string;
  }>;
  security_summary?: SecurityDashboardSummary | null;
}

export interface SecurityDashboardSummary {
  total_suspicious_events: number;
  low_risk_events: number;
  medium_risk_events: number;
  high_risk_events: number;
  critical_incidents: number;
  blocked_requests: number;
  rate_limited_requests: number;
  events_awaiting_review: number;
  restricted_users_count: number;
}

export interface SecurityEventItem {
  id: string;
  user_id?: string | null;
  user_email?: string | null;
  user_name?: string | null;
  session_id?: string | null;
  ip_address?: string | null;
  event_type: string;
  activity_classification: "safe" | "suspicious" | "malicious" | string;
  risk_points: number;
  risk_score: number;
  risk_classification: "low" | "medium" | "high" | "critical" | string;
  detection_reason: string;
  action_taken: string;
  review_status: "pending" | "confirmed" | "false_positive" | "resolved" | string;
  investigation_notes?: string | null;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface AdminAnalytics {
  total_ai_responses: number;
  successful_answer_rate: number;
  handoff_rate: number;
  refusal_rate: number;
  avg_response_latency_ms: number;
  daily_conversations: Array<{ date: string; count: number }>;
  frequently_asked_questions: Array<{ question: string; count: number }>;
  unanswered_question_categories: Array<{ category: string; count: number }>;
  guardrail_breakdown: {
    passed: number;
    escalated: number;
    blocked_or_off_topic: number;
  };
}

export interface AdminConversationItem {
  id: string;
  title: string;
  status: string;
  rating?: number | null;
  feedback_comment?: string | null;
  feedback_submitted_at?: string | null;
  customer_name: string;
  customer_email: string;
  message_count: number;
  last_message_preview: string;
  created_at: string;
  updated_at: string;
}
