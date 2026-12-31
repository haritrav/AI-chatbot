"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Loader2, MessageSquare, Search, Star, Trash2, X } from "lucide-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { DashboardShell } from "@/components/DashboardShell";
import { ConversationFeedbackCard } from "@/components/ConversationFeedbackCard";
import { ApiError, apiRequest } from "@/services/api";
import type { ConversationDetail, ConversationSummary } from "@/types";

export default function CustomerConversationsPage() {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedbackTarget, setFeedbackTarget] = useState<ConversationSummary | null>(null);

  async function load() {
    setLoading(true);
    try {
      const data = await apiRequest<ConversationSummary[]>("/api/conversations");
      setConversations(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load conversations.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function handleDelete(id: string) {
    try {
      await apiRequest(`/api/conversations/${id}`, { method: "DELETE" });
      setConversations((prev) => prev.filter((c) => c.id !== id));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to delete conversation.");
    }
  }

  const filtered = conversations.filter((c) =>
    `${c.title} ${c.last_message_preview || ""}`.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <ProtectedRoute requiredRole="customer">
      <DashboardShell
        mode="customer"
        title="My Conversations"
        subtitle="Review or resume your past AI support sessions"
      >
        <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="relative w-full max-w-sm">
              <Search className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search conversations..."
                className="w-full rounded-xl border border-slate-300 bg-white py-2.5 pl-10 pr-4 text-sm focus:border-navy-700 focus:outline-none"
              />
            </div>
            <Link
              href="/chat"
              className="rounded-xl bg-navy-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-navy-700"
            >
              Start New Chat
            </Link>
          </div>

          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
              {error}
            </div>
          )}

          {loading ? (
            <div className="flex justify-center py-12">
              <Loader2 className="h-7 w-7 animate-spin text-navy-800" />
            </div>
          ) : filtered.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
              <MessageSquare className="mx-auto h-8 w-8 text-slate-400" />
              <p className="mt-3 text-sm text-slate-600">No conversations found.</p>
            </div>
          ) : (
            <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-5 py-3.5 font-semibold">Conversation</th>
                      <th className="px-5 py-3.5 font-semibold">Status</th>
                      <th className="px-5 py-3.5 font-semibold">Feedback</th>
                      <th className="px-5 py-3.5 font-semibold text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filtered.map((conv) => (
                      <tr key={conv.id} className="align-top">
                        <td className="px-5 py-4 max-w-md">
                          <Link href={`/conversations/${conv.id}`} className="block">
                            <p className="truncate font-bold text-navy-900 hover:underline">
                              {conv.title}
                            </p>
                            {conv.last_message_preview && (
                              <p className="mt-1 truncate text-xs text-slate-600">
                                {conv.last_message_preview}
                              </p>
                            )}
                            <p className="mt-1 text-[11px] text-slate-400">
                              {conv.message_count} messages • Updated{" "}
                              {new Date(conv.updated_at).toLocaleString()}
                            </p>
                          </Link>
                        </td>
                        <td className="px-5 py-4">
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold capitalize ${
                              conv.status === "closed"
                                ? "bg-emerald-50 text-emerald-700"
                                : conv.status === "escalated"
                                  ? "bg-amber-50 text-amber-800"
                                  : "bg-slate-100 text-slate-700"
                            }`}
                          >
                            {conv.status}
                          </span>
                        </td>
                        <td className="px-5 py-4 max-w-xs">
                          {conv.rating ? (
                            <div className="space-y-1">
                              <div className="flex items-center gap-0.5">
                                {[1, 2, 3, 4, 5].map((star) => (
                                  <Star
                                    key={star}
                                    className={`h-3.5 w-3.5 ${
                                      star <= (conv.rating || 0)
                                        ? "fill-amber-400 text-amber-400"
                                        : "text-slate-300"
                                    }`}
                                  />
                                ))}
                                <span className="ml-1 text-xs font-semibold text-navy-900">
                                  {conv.rating}/5
                                </span>
                              </div>
                              {conv.feedback_comment && (
                                <p className="line-clamp-2 text-xs text-slate-600">
                                  &ldquo;{conv.feedback_comment}&rdquo;
                                </p>
                              )}
                              <button
                                type="button"
                                onClick={() => setFeedbackTarget(conv)}
                                className="text-[11px] font-semibold text-blue-700 hover:underline"
                              >
                                Edit Feedback
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              onClick={() => setFeedbackTarget(conv)}
                              className="inline-flex items-center gap-1.5 rounded-lg border border-blue-200 bg-blue-50 px-2.5 py-1.5 text-xs font-semibold text-navy-800 hover:bg-blue-100"
                            >
                              <Star className="h-3.5 w-3.5 text-amber-500" />
                              <span>Rate &amp; Feedback</span>
                            </button>
                          )}
                        </td>
                        <td className="px-5 py-4 text-right">
                          <div className="inline-flex items-center gap-2">
                            <Link
                              href={`/chat?id=${conv.id}`}
                              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-navy-800 hover:bg-slate-50"
                            >
                              Open Chat
                            </Link>
                            <button
                              type="button"
                              onClick={() => handleDelete(conv.id)}
                              className="rounded-lg p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                              title="Delete conversation"
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {feedbackTarget && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4">
              <div className="w-full max-w-md space-y-3 rounded-2xl bg-white p-5 shadow-xl">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold text-navy-900 truncate pr-2">
                    {feedbackTarget.title}
                  </h3>
                  <button
                    type="button"
                    onClick={() => setFeedbackTarget(null)}
                    className="rounded-lg p-1 text-slate-500 hover:bg-slate-100"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
                <ConversationFeedbackCard
                  conversationId={feedbackTarget.id}
                  initialRating={feedbackTarget.rating}
                  initialComment={feedbackTarget.feedback_comment}
                  initialSubmittedAt={feedbackTarget.feedback_submitted_at}
                  conversationStatus={feedbackTarget.status}
                  closeOnSubmit={true}
                  onSubmitted={(updated: ConversationDetail) => {
                    setConversations((prev) =>
                      prev.map((c) =>
                        c.id === updated.id
                          ? {
                              ...c,
                              status: updated.status,
                              rating: updated.rating,
                              feedback_comment: updated.feedback_comment,
                              feedback_submitted_at: updated.feedback_submitted_at,
                            }
                          : c
                      )
                    );
                    setFeedbackTarget(null);
                  }}
                />
              </div>
            </div>
          )}
        </div>
      </DashboardShell>
    </ProtectedRoute>
  );
}
