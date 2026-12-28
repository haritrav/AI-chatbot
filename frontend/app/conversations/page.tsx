"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Loader2, MessageSquare, Search, Trash2 } from "lucide-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { DashboardShell } from "@/components/DashboardShell";
import { ApiError, apiRequest } from "@/services/api";
import type { ConversationSummary } from "@/types";

export default function CustomerConversationsPage() {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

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
            <div className="space-y-3">
              {filtered.map((conv) => (
                <div
                  key={conv.id}
                  className="flex items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs"
                >
                  <Link href={`/conversations/${conv.id}`} className="min-w-0 flex-1">
                    <div className="flex items-center gap-2.5">
                      <h3 className="truncate text-sm font-bold text-navy-900">{conv.title}</h3>
                      <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-semibold capitalize text-slate-700">
                        {conv.status}
                      </span>
                    </div>
                    {conv.last_message_preview && (
                      <p className="mt-1 truncate text-xs text-slate-600">
                        {conv.last_message_preview}
                      </p>
                    )}
                    <p className="mt-1.5 text-[11px] text-slate-400">
                      {conv.message_count} messages • Updated{" "}
                      {new Date(conv.updated_at).toLocaleString()}
                    </p>
                  </Link>
                  <div className="flex items-center gap-2">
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
                </div>
              ))}
            </div>
          )}
        </div>
      </DashboardShell>
    </ProtectedRoute>
  );
}
