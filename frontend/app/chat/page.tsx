"use client";

import React, { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  ExternalLink,
  FileText,
  Headset,
  Loader2,
  Plus,
  Send,
  ShieldAlert,
  Trash2,
  User as UserIcon,
  X,
} from "lucide-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { DashboardShell } from "@/components/DashboardShell";
import { ConversationFeedbackCard } from "@/components/ConversationFeedbackCard";
import { ApiError, apiRequest, downloadAuthenticatedFile } from "@/services/api";
import type {
  ChatMessage,
  ChatResponse,
  Citation,
  ConversationDetail,
  ConversationSummary,
  KnowledgeDocument,
  SupportTicket,
} from "@/types";

const SUGGESTED_QUESTIONS = [
  "How can I request a refund?",
  "How can I track my order?",
  "How do I reset my password?",
  "What is the return policy?",
];

function ChatWorkspace() {
  const searchParams = useSearchParams();
  const initialConvId = searchParams.get("id");

  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(initialConvId);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [needsEscalation, setNeedsEscalation] = useState(false);
  const [activeConvDetail, setActiveConvDetail] = useState<ConversationDetail | null>(null);

  // Source citation modal
  const [sourceModalDoc, setSourceModalDoc] = useState<KnowledgeDocument | null>(null);
  const [loadingSource, setLoadingSource] = useState(false);

  // Escalation ticket modal
  const [escalateOpen, setEscalateOpen] = useState(false);
  const [ticketCategory, setTicketCategory] = useState("general");
  const [ticketIssue, setTicketIssue] = useState("");
  const [ticketPriority, setTicketPriority] = useState<"low" | "medium" | "high" | "urgent">(
    "medium"
  );
  const [creatingTicket, setCreatingTicket] = useState(false);
  const [createdTicketNumber, setCreatedTicketNumber] = useState<string | null>(null);

  const bottomRef = useRef<HTMLDivElement>(null);

  const loadConversations = useCallback(async () => {
    try {
      const list = await apiRequest<ConversationSummary[]>("/api/conversations");
      setConversations(list);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load conversation history.");
    } finally {
      setLoadingHistory(false);
    }
  }, []);

  const loadConversationDetail = useCallback(async (convId: string) => {
    try {
      const detail = await apiRequest<ConversationDetail>(`/api/conversations/${convId}`);
      setActiveConvId(detail.id);
      setActiveConvDetail(detail);
      setMessages(detail.messages);
      setNeedsEscalation(
        detail.messages.some((m) => m.guardrail_status === "escalated")
      );
      setCreatedTicketNumber(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load conversation.");
    }
  }, []);

  useEffect(() => {
    loadConversations();
  }, [loadConversations]);

  useEffect(() => {
    if (initialConvId) {
      loadConversationDetail(initialConvId);
    }
  }, [initialConvId, loadConversationDetail]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  function startNewChat() {
    setActiveConvId(null);
    setActiveConvDetail(null);
    setMessages([]);
    setNeedsEscalation(false);
    setCreatedTicketNumber(null);
    setError(null);
  }

  async function handleSend(textOverride?: string) {
    const query = (textOverride ?? input).trim();
    if (!query || sending) return;

    setError(null);
    if (!textOverride) setInput("");
    setSending(true);

    const optimisticUser: ChatMessage = {
      id: `temp-${Date.now()}`,
      conversation_id: activeConvId || "pending",
      sender: "user",
      content: query,
      citations: [],
      guardrail_status: "passed",
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUser]);

    try {
      const res = await apiRequest<ChatResponse>("/api/chat", {
        method: "POST",
        timeoutMs: 60000,
        body: JSON.stringify({
          message: query,
          conversation_id: activeConvId,
        }),
      });
      setActiveConvId(res.conversation_id);
      setActiveConvDetail((prev) =>
        prev && prev.id === res.conversation_id
          ? prev
          : {
              id: res.conversation_id,
              user_id: res.user_message.conversation_id,
              title: res.conversation_title,
              status: res.needs_escalation ? "escalated" : "active",
              rating: null,
              feedback_comment: null,
              feedback_submitted_at: null,
              created_at: res.user_message.created_at,
              updated_at: res.assistant_message.created_at,
              messages: [res.user_message, res.assistant_message],
            }
      );
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== optimisticUser.id),
        res.user_message,
        res.assistant_message,
      ]);
      setNeedsEscalation(res.needs_escalation);
      await loadConversations();
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== optimisticUser.id));
      setError(err instanceof ApiError ? err.message : "Failed to send message.");
    } finally {
      setSending(false);
    }
  }

  async function handleDeleteConversation(convId: string) {
    try {
      await apiRequest(`/api/conversations/${convId}`, { method: "DELETE" });
      if (activeConvId === convId) startNewChat();
      await loadConversations();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to delete conversation.");
    }
  }

  async function handleViewSource(citation: Citation) {
    setLoadingSource(true);
    try {
      const doc = await apiRequest<KnowledgeDocument>(`/api/documents/${citation.document_id}`);
      setSourceModalDoc(doc);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to open source document.");
    } finally {
      setLoadingSource(false);
    }
  }

  async function handleCreateTicket(e: React.FormEvent) {
    e.preventDefault();
    setCreatingTicket(true);
    setError(null);
    try {
      const ticket = await apiRequest<SupportTicket>("/api/tickets", {
        method: "POST",
        body: JSON.stringify({
          conversation_id: activeConvId,
          category: ticketCategory,
          issue: ticketIssue.trim(),
          priority: ticketPriority,
        }),
      });
      setCreatedTicketNumber(ticket.ticket_number);
      setEscalateOpen(false);
      setTicketIssue("");
      await loadConversations();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create support ticket.");
    } finally {
      setCreatingTicket(false);
    }
  }

  return (
    <div className="grid h-[calc(100vh-8.5rem)] min-h-[540px] grid-cols-1 gap-4 lg:grid-cols-12">
      {/* Conversation Sidebar */}
      <aside className="flex flex-col rounded-2xl border border-slate-200 bg-white p-3 shadow-xs lg:col-span-3">
        <button
          type="button"
          onClick={startNewChat}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-navy-800 px-3.5 py-2.5 text-sm font-semibold text-white transition hover:bg-navy-700"
        >
          <Plus className="h-4 w-4" />
          <span>New Chat</span>
        </button>

        <div className="mt-3 flex-1 space-y-1.5 overflow-y-auto pr-1">
          {loadingHistory ? (
            <div className="flex justify-center py-6">
              <Loader2 className="h-5 w-5 animate-spin text-slate-400" />
            </div>
          ) : conversations.length === 0 ? (
            <p className="px-2 py-4 text-center text-xs text-slate-500">
              No previous conversations yet.
            </p>
          ) : (
            conversations.map((conv) => (
              <div
                key={conv.id}
                className={`group flex items-center justify-between rounded-xl px-3 py-2.5 text-xs transition ${
                  activeConvId === conv.id
                    ? "bg-navy-50 font-semibold text-navy-900"
                    : "text-slate-700 hover:bg-slate-100"
                }`}
              >
                <button
                  type="button"
                  onClick={() => loadConversationDetail(conv.id)}
                  className="min-w-0 flex-1 text-left"
                >
                  <p className="truncate">{conv.title}</p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    {conv.message_count} messages • {conv.status}
                  </p>
                </button>
                <button
                  type="button"
                  onClick={() => handleDeleteConversation(conv.id)}
                  className="ml-2 rounded p-1 text-slate-400 opacity-0 transition hover:bg-rose-50 hover:text-rose-600 group-hover:opacity-100"
                  title="Clear conversation"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      </aside>

      {/* Chat Area */}
      <section
        className={`flex min-h-0 flex-col rounded-2xl border border-slate-200 bg-white shadow-xs ${
          activeConvId && messages.length > 0 ? "lg:col-span-6" : "lg:col-span-9"
        }`}
      >
        {/* Chat Header */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-navy-800 to-violet-600 text-white">
              <Bot className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-navy-900">SupportIQ AI Assistant</h2>
              <p className="text-xs text-slate-500">
                Grounded in company knowledge base with layered safety guardrails
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {activeConvId && (
              <button
                type="button"
                onClick={() => handleDeleteConversation(activeConvId)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
              >
                <Trash2 className="h-3.5 w-3.5" />
                <span>Clear</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setTicketIssue(
                  [...messages].reverse().find((m) => m.sender === "user")?.content.slice(0, 140) || ""
                );
                setEscalateOpen(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-blue-200 bg-blue-50 px-3 py-1.5 text-xs font-semibold text-navy-800 hover:bg-blue-100"
            >
              <Headset className="h-3.5 w-3.5" />
              <span>Human Support</span>
            </button>
          </div>
        </div>

        {/* Messages */}
        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {messages.length === 0 ? (
            <div className="mx-auto max-w-2xl py-6">
              <div className="rounded-2xl border border-slate-200 bg-slate-50 p-6">
                <p className="text-sm font-semibold text-navy-900">
                  Hello! I&apos;m SupportIQ, your AI customer support assistant.
                </p>
                <p className="mt-3 text-sm text-slate-600">I can help you with:</p>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-700">
                  <li>Orders and deliveries.</li>
                  <li>Refunds and returns.</li>
                  <li>Account-related questions.</li>
                  <li>Company policies.</li>
                  <li>General customer support.</li>
                </ul>
              </div>

              <div className="mt-6">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Suggested Questions
                </p>
                <div className="mt-2.5 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  {SUGGESTED_QUESTIONS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => handleSend(q)}
                      className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-left text-sm font-medium text-navy-900 shadow-xs transition hover:border-blue-400 hover:bg-blue-50/40"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            messages.map((msg) => {
              const isUser = msg.sender === "user";
              const isBlocked =
                msg.guardrail_status === "blocked_input" ||
                msg.guardrail_status === "blocked_output" ||
                msg.guardrail_status === "off_topic";
              return (
                <div
                  key={msg.id}
                  className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}
                >
                  {!isUser && (
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-navy-800 text-white">
                      <Bot className="h-4 w-4" />
                    </div>
                  )}

                  <div
                    className={`max-w-[82%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                      isUser
                        ? "rounded-tr-sm bg-navy-800 text-white"
                        : isBlocked
                          ? "rounded-tl-sm border border-amber-200 bg-amber-50 text-amber-950"
                          : "rounded-tl-sm border border-slate-200 bg-slate-50 text-slate-800"
                    }`}
                  >
                    {isBlocked && (
                      <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-amber-800">
                        <ShieldAlert className="h-3.5 w-3.5" />
                        <span>Guardrail Notice</span>
                      </div>
                    )}

                    <p className="whitespace-pre-wrap">{msg.content}</p>

                    {!isUser && msg.citations && msg.citations.length > 0 && (
                      <div className="mt-3 space-y-2 border-t border-slate-200/80 pt-3">
                        <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                          Source Citations
                        </p>
                        <div className="space-y-2">
                          {msg.citations.map((cit, idx) => (
                            <div
                              key={`${cit.document_id}-${idx}`}
                              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-blue-200 bg-white px-3 py-2 text-xs"
                            >
                              <div className="flex items-center gap-2">
                                <FileText className="h-4 w-4 text-blue-600" />
                                <div>
                                  <p className="font-semibold text-navy-900">{cit.title}</p>
                                  <p className="text-[11px] text-slate-500">
                                    {cit.section_heading ? `${cit.section_heading} ` : ""}
                                    {cit.page_number ? `• Page ${cit.page_number} ` : ""}
                                    {typeof cit.score === "number"
                                      ? `• Relevance ${Math.round(cit.score * 100)}%`
                                      : ""}
                                  </p>
                                  {cit.excerpt && (
                                    <p className="mt-1 line-clamp-2 text-[11px] italic text-slate-600">
                                      &ldquo;{cit.excerpt}&rdquo;
                                    </p>
                                  )}
                                </div>
                              </div>
                              <button
                                type="button"
                                onClick={() => handleViewSource(cit)}
                                className="rounded-lg bg-navy-50 px-2.5 py-1 text-xs font-semibold text-navy-800 hover:bg-navy-100"
                              >
                                View Source
                              </button>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>

                  {isUser && (
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-slate-200 text-slate-700">
                      <UserIcon className="h-4 w-4" />
                    </div>
                  )}
                </div>
              );
            })
          )}

          {sending && (
            <div className="flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-navy-800 text-white">
                <Bot className="h-4 w-4" />
              </div>
              <div className="flex items-center gap-2 rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
                <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
                <span>Searching knowledge base &amp; verifying answer...</span>
              </div>
            </div>
          )}

          {needsEscalation && !createdTicketNumber && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-xs text-navy-900">
              <div className="flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 text-blue-700" />
                <span>Need a human support agent to review your case?</span>
              </div>
              <button
                type="button"
                onClick={() => {
                  setTicketIssue(
                    [...messages].reverse().find((m) => m.sender === "user")?.content.slice(0, 140) ||
                      "Customer requested human assistance"
                  );
                  setEscalateOpen(true);
                }}
                className="rounded-lg bg-navy-800 px-3 py-1.5 font-semibold text-white hover:bg-navy-700"
              >
                Escalate to Human Support
              </button>
            </div>
          )}

          {createdTicketNumber && (
            <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>
                Support ticket <strong>{createdTicketNumber}</strong> has been created and assigned
                to our support queue.
              </span>
            </div>
          )}

          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
              {error}
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        {/* Message Input */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSend();
          }}
          className="border-t border-slate-200 p-4"
        >
          <div className="flex items-center gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask a question about orders, refunds, policies, or your account..."
              maxLength={4000}
              className="flex-1 rounded-xl border border-slate-300 px-4 py-3 text-sm focus:border-navy-700 focus:outline-none"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="inline-flex items-center gap-2 rounded-xl bg-navy-800 px-5 py-3 text-sm font-semibold text-white transition hover:bg-navy-700 disabled:opacity-50"
            >
              {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
              <span className="hidden sm:inline">Send</span>
            </button>
          </div>
        </form>
      </section>

      {/* Feedback Column */}
      {activeConvId && messages.length > 0 && (
        <aside className="flex flex-col gap-3 lg:col-span-3">
          <ConversationFeedbackCard
            conversationId={activeConvId}
            initialRating={activeConvDetail?.rating}
            initialComment={activeConvDetail?.feedback_comment}
            initialSubmittedAt={activeConvDetail?.feedback_submitted_at}
            conversationStatus={activeConvDetail?.status}
            closeOnSubmit={true}
            onSubmitted={(updated) => {
              setActiveConvDetail(updated);
              loadConversations();
            }}
          />
        </aside>
      )}

      {/* Source Modal */}
      {(sourceModalDoc || loadingSource) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4">
          <div className="max-h-[85vh] w-full max-w-2xl overflow-hidden rounded-2xl bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
              <div>
                <h3 className="text-lg font-bold text-navy-900">
                  {sourceModalDoc?.title || "Loading Source..."}
                </h3>
                {sourceModalDoc && (
                  <p className="text-xs text-slate-500">
                    {sourceModalDoc.filename} • v{sourceModalDoc.version}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => setSourceModalDoc(null)}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="max-h-[60vh] overflow-y-auto p-6">
              {loadingSource ? (
                <div className="flex justify-center py-8">
                  <Loader2 className="h-6 w-6 animate-spin text-navy-800" />
                </div>
              ) : (
                <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-700">
                  {sourceModalDoc?.preview_text || "No preview text available."}
                </pre>
              )}
            </div>
            {sourceModalDoc && (
              <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-6 py-3.5">
                {sourceModalDoc.source_url ? (
                  <a
                    href={sourceModalDoc.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-700 hover:underline"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                    <span>Open Official Article</span>
                  </a>
                ) : (
                  <span />
                )}
                <button
                  type="button"
                  onClick={() =>
                    downloadAuthenticatedFile(
                      `/api/documents/${sourceModalDoc.id}/download`,
                      sourceModalDoc.filename
                    ).catch((err) =>
                      setError(err instanceof ApiError ? err.message : "Download failed.")
                    )
                  }
                  className="rounded-lg bg-navy-800 px-3.5 py-2 text-xs font-semibold text-white hover:bg-navy-700"
                >
                  Download Original File
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Human Escalation Modal */}
      {escalateOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold text-navy-900">Escalate to Human Support</h3>
              <button
                type="button"
                onClick={() => setEscalateOpen(false)}
                className="rounded-lg p-1 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <p className="mt-1 text-xs text-slate-600">
              We will attach a summary of your current conversation to this support ticket.
            </p>
            <form onSubmit={handleCreateTicket} className="mt-4 space-y-4">
              <div>
                <label className="block text-sm font-medium text-slate-700">Category</label>
                <select
                  value={ticketCategory}
                  onChange={(e) => setTicketCategory(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="general">General Support</option>
                  <option value="orders">Orders &amp; Delivery</option>
                  <option value="refunds">Refunds &amp; Returns</option>
                  <option value="billing">Billing</option>
                  <option value="account">Account &amp; Security</option>
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700">Priority</label>
                <select
                  value={ticketPriority}
                  onChange={(e) =>
                    setTicketPriority(e.target.value as "low" | "medium" | "high" | "urgent")
                  }
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="urgent">Urgent</option>
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700">Issue Summary</label>
                <textarea
                  required
                  minLength={5}
                  rows={3}
                  value={ticketIssue}
                  onChange={(e) => setTicketIssue(e.target.value)}
                  placeholder="Briefly describe what you need help with..."
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <button
                type="submit"
                disabled={creatingTicket}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-navy-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-navy-700 disabled:opacity-60"
              >
                {creatingTicket && <Loader2 className="h-4 w-4 animate-spin" />}
                <span>{creatingTicket ? "Submitting Ticket..." : "Create Support Ticket"}</span>
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

export default function ChatPage() {
  return (
    <ProtectedRoute requiredRole="customer">
      <DashboardShell mode="customer" title="AI Assistant" subtitle="Ask SupportIQ anything">
        <Suspense
          fallback={
            <div className="flex justify-center py-16">
              <Loader2 className="h-7 w-7 animate-spin text-navy-800" />
            </div>
          }
        >
          <ChatWorkspace />
        </Suspense>
      </DashboardShell>
    </ProtectedRoute>
  );
}
