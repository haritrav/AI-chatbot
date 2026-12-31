"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Loader2, MessageSquare, Search, Star, X } from "lucide-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { DashboardShell } from "@/components/DashboardShell";
import { ApiError, apiRequest } from "@/services/api";
import type { AdminConversationItem, ConversationDetail } from "@/types";

export default function AdminConversationsPage() {
  const [items, setItems] = useState<AdminConversationItem[]>([]);
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<ConversationDetail | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (q.trim()) params.set("q", q.trim());
      if (statusFilter) params.set("status_filter", statusFilter);
      if (dateFrom) params.set("date_from", dateFrom);
      const suffix = params.toString() ? `?${params.toString()}` : "";
      const data = await apiRequest<AdminConversationItem[]>(`/api/admin/conversations${suffix}`);
      setItems(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load conversations.");
    } finally {
      setLoading(false);
    }
  }, [q, statusFilter, dateFrom]);

  useEffect(() => {
    load();
  }, [load]);

  async function inspectConversation(id: string) {
    try {
      const detail = await apiRequest<ConversationDetail>(`/api/admin/conversations/${id}`);
      setSelected(detail);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to inspect conversation.");
    }
  }

  return (
    <ProtectedRoute requiredRole="admin">
      <DashboardShell
        mode="admin"
        title="Conversation Monitoring"
        subtitle="Audit customer AI conversations, guardrails, and escalated chats"
      >
        <div className="space-y-5">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              load();
            }}
            className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs"
          >
            <div className="relative flex-1 min-w-[200px]">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="text"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Search customer, title, or message..."
                className="w-full rounded-xl border border-slate-300 py-2 pl-9 pr-3 text-sm"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="">All Statuses</option>
              <option value="active">Active</option>
              <option value="escalated">Escalated</option>
              <option value="closed">Closed</option>
            </select>
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              className="rounded-xl bg-navy-800 px-4 py-2 text-sm font-semibold text-white hover:bg-navy-700"
            >
              Apply
            </button>
          </form>

          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
              {error}
            </div>
          )}

          {loading ? (
            <div className="flex justify-center py-12">
              <Loader2 className="h-7 w-7 animate-spin text-navy-800" />
            </div>
          ) : items.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
              <MessageSquare className="mx-auto h-8 w-8 text-slate-400" />
              <p className="mt-2 text-sm text-slate-500">No conversations match the filter.</p>
            </div>
          ) : (
            <div className="space-y-3">
              {items.map((item) => (
                <div
                  key={item.id}
                  onClick={() => inspectConversation(item.id)}
                  className="cursor-pointer rounded-2xl border border-slate-200 bg-white p-5 shadow-xs transition hover:border-blue-300"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-bold text-navy-900">{item.title}</h3>
                      <p className="text-xs text-slate-500">
                        {item.customer_name} ({item.customer_email}) • {item.message_count} messages
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      {item.rating && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-800">
                          <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
                          {item.rating}/5
                        </span>
                      )}
                      <span
                        className={`rounded-full px-2.5 py-1 text-xs font-semibold capitalize ${
                          item.status === "escalated"
                            ? "bg-amber-50 text-amber-800"
                            : "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {item.status}
                      </span>
                    </div>
                  </div>
                  {item.last_message_preview && (
                    <p className="mt-2 truncate text-xs text-slate-600">
                      {item.last_message_preview}
                    </p>
                  )}
                  {item.feedback_comment && (
                    <p className="mt-1.5 text-xs italic text-slate-500">
                      Feedback: &ldquo;{item.feedback_comment}&rdquo;
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        {selected && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4">
            <div className="max-h-[85vh] w-full max-w-2xl overflow-hidden rounded-2xl bg-white shadow-xl">
              <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
                <h3 className="text-base font-bold text-navy-900">{selected.title}</h3>
                <button
                  type="button"
                  onClick={() => setSelected(null)}
                  className="rounded-lg p-1 text-slate-500 hover:bg-slate-100"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
              <div className="max-h-[68vh] space-y-3 overflow-y-auto p-6">
                {selected.rating && (
                  <div className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-950">
                    <p className="font-semibold">
                      Customer Rating: {selected.rating} / 5
                    </p>
                    {selected.feedback_comment && (
                      <p className="mt-1 italic">&ldquo;{selected.feedback_comment}&rdquo;</p>
                    )}
                  </div>
                )}
                {selected.messages.map((m) => (
                  <div
                    key={m.id}
                    className={`rounded-xl border p-3.5 text-xs ${
                      m.sender === "user"
                        ? "border-navy-200 bg-navy-50/50"
                        : "border-slate-200 bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between font-semibold text-navy-900">
                      <span className="uppercase">{m.sender}</span>
                      <span className="text-[11px] text-slate-500">
                        {m.guardrail_status} {m.latency_ms ? `• ${m.latency_ms}ms` : ""}
                      </span>
                    </div>
                    <p className="mt-1.5 whitespace-pre-wrap text-slate-700">{m.content}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </DashboardShell>
    </ProtectedRoute>
  );
}
