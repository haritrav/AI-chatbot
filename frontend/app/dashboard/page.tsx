"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Bot,
  FileText,
  Headset,
  History,
  LifeBuoy,
  Loader2,
  MessageSquare,
} from "lucide-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { DashboardShell } from "@/components/DashboardShell";
import { apiRequest } from "@/services/api";
import type { CustomerOverview } from "@/types";

export default function CustomerDashboardPage() {
  const [overview, setOverview] = useState<CustomerOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const data = await apiRequest<CustomerOverview>("/api/dashboard");
        setOverview(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load dashboard.");
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  return (
    <ProtectedRoute requiredRole="customer">
      <DashboardShell
        mode="customer"
        title="Customer Dashboard"
        subtitle="Manage your AI support conversations and tickets"
      >
        {loading ? (
          <div className="flex items-center justify-center py-16">
            <Loader2 className="h-7 w-7 animate-spin text-navy-800" />
          </div>
        ) : error ? (
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
            {error}
          </div>
        ) : overview ? (
          <div className="space-y-6">
            {/* Welcome banner */}
            <div className="rounded-2xl bg-gradient-to-r from-navy-900 via-navy-800 to-blue-800 p-6 text-white shadow-md sm:p-8">
              <h2 className="text-2xl font-bold">Welcome back, {overview.customer_name}</h2>
              <p className="mt-2 max-w-2xl text-sm text-slate-200">
                Get instant, verified answers from official company documentation or connect with
                our human support specialists whenever you need personal assistance.
              </p>
              <div className="mt-6 flex flex-wrap gap-3">
                <Link
                  href="/chat"
                  className="inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-sm font-semibold text-navy-900 transition hover:bg-slate-100"
                >
                  <Bot className="h-4 w-4" />
                  <span>Start New Conversation</span>
                </Link>
                <Link
                  href="/conversations"
                  className="inline-flex items-center gap-2 rounded-xl border border-white/25 bg-white/10 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-white/20"
                >
                  <History className="h-4 w-4" />
                  <span>View Previous Conversations</span>
                </Link>
                <Link
                  href="/tickets"
                  className="inline-flex items-center gap-2 rounded-xl border border-white/25 bg-white/10 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-white/20"
                >
                  <Headset className="h-4 w-4" />
                  <span>Contact Human Support</span>
                </Link>
              </div>
            </div>

            {/* Metric Cards */}
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-3">
              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-slate-500">Total Conversations</span>
                  <MessageSquare className="h-5 w-5 text-blue-600" />
                </div>
                <p className="mt-3 text-3xl font-bold text-navy-900">
                  {overview.total_conversations}
                </p>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-slate-500">Active Support Tickets</span>
                  <LifeBuoy className="h-5 w-5 text-violet-600" />
                </div>
                <p className="mt-3 text-3xl font-bold text-navy-900">{overview.active_tickets}</p>
              </div>

              <Link
                href="/chat"
                className="group flex flex-col justify-between rounded-2xl border border-blue-200 bg-blue-50/60 p-6 shadow-xs transition hover:bg-blue-50"
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-navy-800">AI Support Assistant</span>
                  <Bot className="h-5 w-5 text-navy-800" />
                </div>
                <div className="mt-3 flex items-center gap-1.5 text-sm font-semibold text-blue-700">
                  <span>Launch Chat</span>
                  <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
                </div>
              </Link>
            </div>

            {/* Recent Conversations & Recent Support Activity */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
                <div className="flex items-center justify-between">
                  <h3 className="text-base font-bold text-navy-900">Recent Conversations</h3>
                  <Link
                    href="/conversations"
                    className="text-xs font-semibold text-blue-700 hover:underline"
                  >
                    View All
                  </Link>
                </div>
                {overview.recent_conversations.length === 0 ? (
                  <p className="mt-4 text-sm text-slate-500">No conversations started yet.</p>
                ) : (
                  <div className="mt-4 space-y-2.5">
                    {overview.recent_conversations.map((conv) => (
                      <Link
                        key={conv.id}
                        href={`/conversations/${conv.id}`}
                        className="block rounded-xl border border-slate-200 p-3.5 transition hover:border-blue-300 hover:bg-slate-50"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <p className="truncate text-sm font-semibold text-navy-900">
                            {conv.title}
                          </p>
                          <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold capitalize text-slate-700">
                            {conv.status}
                          </span>
                        </div>
                        {conv.last_message_preview && (
                          <p className="mt-1 truncate text-xs text-slate-600">
                            {conv.last_message_preview}
                          </p>
                        )}
                        <p className="mt-1 text-[11px] text-slate-400">
                          {conv.message_count} messages •{" "}
                          {new Date(conv.updated_at).toLocaleString()}
                        </p>
                      </Link>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
                <div className="flex items-center justify-between">
                  <h3 className="text-base font-bold text-navy-900">Recent Support Activity</h3>
                  <Link
                    href="/tickets"
                    className="text-xs font-semibold text-blue-700 hover:underline"
                  >
                    Manage Tickets
                  </Link>
                </div>
                {overview.recent_support_activity.length === 0 ? (
                  <p className="mt-4 text-sm text-slate-500">
                    No human support tickets submitted yet.
                  </p>
                ) : (
                  <div className="mt-4 space-y-2.5">
                    {overview.recent_support_activity.map((ticket) => (
                      <Link
                        key={ticket.id}
                        href="/tickets"
                        className="block rounded-xl border border-slate-200 p-3.5 transition hover:border-blue-300 hover:bg-slate-50"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-bold text-navy-800">
                            {ticket.ticket_number}
                          </span>
                          <span className="rounded-full bg-blue-50 px-2 py-0.5 text-[11px] font-semibold capitalize text-blue-800">
                            {ticket.status.replaceAll("_", " ")}
                          </span>
                        </div>
                        <p className="mt-1 truncate text-sm font-semibold text-slate-800">
                          {ticket.issue}
                        </p>
                        {ticket.latest_note && (
                          <p className="mt-1 truncate text-xs text-slate-600">
                            Latest update: {ticket.latest_note}
                          </p>
                        )}
                        <p className="mt-1 text-[11px] text-slate-400">
                          Priority: {ticket.priority} • Updated{" "}
                          {new Date(ticket.updated_at).toLocaleString()}
                        </p>
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {/* Recently Answered Questions */}
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
              <div className="flex items-center justify-between">
                <h3 className="text-lg font-bold text-navy-900">Recently Answered Questions</h3>
                <Link
                  href="/conversations"
                  className="text-xs font-semibold text-blue-700 hover:underline"
                >
                  View All
                </Link>
              </div>

              {overview.recently_answered_questions.length === 0 ? (
                <div className="mt-6 rounded-xl border border-dashed border-slate-200 bg-slate-50 p-8 text-center">
                  <p className="text-sm text-slate-600">
                    You have not started any support conversations yet.
                  </p>
                  <Link
                    href="/chat"
                    className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-blue-700 hover:underline"
                  >
                    <span>Ask your first question</span>
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                </div>
              ) : (
                <div className="mt-4 space-y-3">
                  {overview.recently_answered_questions.map((item) => (
                    <Link
                      key={item.conversation_id}
                      href={`/chat?id=${item.conversation_id}`}
                      className="block rounded-xl border border-slate-200 p-4 transition hover:border-blue-300 hover:bg-slate-50/70"
                    >
                      <p className="text-sm font-semibold text-navy-900">{item.question}</p>
                      <p className="mt-1 text-xs leading-relaxed text-slate-600">
                        {item.answer_preview}...
                      </p>
                      {item.citations && item.citations.length > 0 && (
                        <div className="mt-2 flex flex-wrap gap-2">
                          {item.citations.map((cit, idx) => (
                            <span
                              key={idx}
                              className="inline-flex items-center gap-1 rounded-md bg-navy-50 px-2 py-0.5 text-[11px] font-medium text-navy-800"
                            >
                              <FileText className="h-3 w-3" />
                              {cit.title}
                            </span>
                          ))}
                        </div>
                      )}
                    </Link>
                  ))}
                </div>
              )}
            </div>
          </div>
        ) : null}
      </DashboardShell>
    </ProtectedRoute>
  );
}
