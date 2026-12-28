"use client";

import React, { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { DashboardShell } from "@/components/DashboardShell";
import { apiRequest } from "@/services/api";
import type { AdminAnalytics } from "@/types";

export default function AdminAnalyticsPage() {
  const [data, setData] = useState<AdminAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const res = await apiRequest<AdminAnalytics>("/api/admin/analytics");
        setData(res);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load AI analytics.");
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const maxDaily = data
    ? Math.max(1, ...data.daily_conversations.map((d) => d.count))
    : 1;

  return (
    <ProtectedRoute requiredRole="admin">
      <DashboardShell
        mode="admin"
        title="AI Performance Analytics"
        subtitle="Measured directly from database conversations, guardrails, and handoffs"
      >
        {loading ? (
          <div className="flex justify-center py-16">
            <Loader2 className="h-7 w-7 animate-spin text-navy-800" />
          </div>
        ) : error ? (
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
            {error}
          </div>
        ) : data ? (
          <div className="space-y-6">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
                <p className="text-xs font-semibold uppercase text-slate-500">
                  Successful Answer Rate
                </p>
                <p className="mt-2 text-3xl font-bold text-emerald-700">
                  {data.successful_answer_rate}%
                </p>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
                <p className="text-xs font-semibold uppercase text-slate-500">Handoff Rate</p>
                <p className="mt-2 text-3xl font-bold text-blue-700">{data.handoff_rate}%</p>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
                <p className="text-xs font-semibold uppercase text-slate-500">Refusal Rate</p>
                <p className="mt-2 text-3xl font-bold text-amber-700">{data.refusal_rate}%</p>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
                <p className="text-xs font-semibold uppercase text-slate-500">
                  Avg Response Latency
                </p>
                <p className="mt-2 text-3xl font-bold text-navy-900">
                  {data.avg_response_latency_ms} ms
                </p>
              </div>
            </div>

            {/* Daily Conversations Bar Chart */}
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
              <h2 className="text-base font-bold text-navy-900">
                Daily Conversations (Last 14 Days)
              </h2>
              <div className="mt-6 flex h-48 items-end gap-2 border-b border-slate-200 pb-2">
                {data.daily_conversations.map((d) => {
                  const pct = Math.round((d.count / maxDaily) * 100);
                  return (
                    <div key={d.date} className="flex flex-1 flex-col items-center gap-1.5">
                      <span className="text-[10px] font-semibold text-slate-600">{d.count}</span>
                      <div className="flex w-full flex-1 items-end">
                        <div
                          className="w-full rounded-t-md bg-gradient-to-t from-navy-800 to-blue-600 transition-all"
                          style={{ height: `${Math.max(4, pct)}%` }}
                          title={`${d.date}: ${d.count}`}
                        />
                      </div>
                      <span className="text-[10px] text-slate-400">{d.date.slice(5)}</span>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
                <h2 className="text-base font-bold text-navy-900">Frequently Asked Questions</h2>
                {data.frequently_asked_questions.length === 0 ? (
                  <p className="mt-3 text-sm text-slate-500">No questions recorded yet.</p>
                ) : (
                  <ul className="mt-4 divide-y divide-slate-100 text-xs">
                    {data.frequently_asked_questions.map((item, idx) => (
                      <li key={idx} className="flex items-center justify-between gap-3 py-2.5">
                        <span className="truncate text-slate-700">{item.question}</span>
                        <span className="rounded-full bg-navy-50 px-2.5 py-0.5 font-semibold text-navy-800">
                          {item.count}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
                <h2 className="text-base font-bold text-navy-900">
                  Escalated &amp; Unanswered Categories
                </h2>
                {data.unanswered_question_categories.length === 0 ? (
                  <p className="mt-3 text-sm text-slate-500">No ticket categories recorded yet.</p>
                ) : (
                  <ul className="mt-4 space-y-3 text-xs">
                    {data.unanswered_question_categories.map((cat) => (
                      <li key={cat.category} className="flex items-center justify-between">
                        <span className="font-medium capitalize text-slate-700">
                          {cat.category}
                        </span>
                        <span className="rounded-full bg-amber-50 px-2.5 py-0.5 font-semibold text-amber-800">
                          {cat.count} tickets
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </div>
        ) : null}
      </DashboardShell>
    </ProtectedRoute>
  );
}
