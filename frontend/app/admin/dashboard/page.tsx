"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  BarChart3,
  CheckCircle2,
  Clock,
  FileText,
  Headset,
  LifeBuoy,
  Loader2,
  MessageSquare,
  Users,
} from "lucide-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { DashboardShell } from "@/components/DashboardShell";
import { apiRequest } from "@/services/api";
import type { AdminDashboardStats } from "@/types";

export default function AdminDashboardPage() {
  const [stats, setStats] = useState<AdminDashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const data = await apiRequest<AdminDashboardStats>("/api/admin/dashboard");
        setStats(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load admin dashboard.");
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const cards = stats
    ? [
        {
          label: "Registered Users",
          value: `${stats.total_users} (${stats.total_customers} customers)`,
          icon: Users,
        },
        { label: "Total Conversations", value: stats.total_conversations, icon: MessageSquare },
        {
          label: "Uploaded Documents",
          value: `${stats.indexed_documents} / ${stats.total_documents} indexed`,
          icon: FileText,
        },
        { label: "Total Support Tickets", value: stats.total_tickets, icon: LifeBuoy },
        { label: "Open Tickets", value: stats.open_tickets, icon: Activity },
        { label: "Resolved Tickets", value: stats.resolved_tickets, icon: CheckCircle2 },
        { label: "Human Handoffs", value: stats.handoff_count, icon: Headset },
        { label: "Avg AI Latency", value: `${stats.avg_response_time_ms} ms`, icon: Clock },
      ]
    : [];

  return (
    <ProtectedRoute requiredRole="admin">
      <DashboardShell
        mode="admin"
        title="Admin Overview"
        subtitle="Real-time operational metrics from PostgreSQL"
      >
        {loading ? (
          <div className="flex justify-center py-16">
            <Loader2 className="h-7 w-7 animate-spin text-navy-800" />
          </div>
        ) : error ? (
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
            {error}
          </div>
        ) : stats ? (
          <div className="space-y-6">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {cards.map((c) => {
                const Icon = c.icon;
                return (
                  <div
                    key={c.label}
                    className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                        {c.label}
                      </span>
                      <Icon className="h-4 w-4 text-blue-600" />
                    </div>
                    <p className="mt-3 text-2xl font-bold text-navy-900">{c.value}</p>
                  </div>
                );
              })}
            </div>

            {/* AI Performance Analytics Summary */}
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <BarChart3 className="h-5 w-5 text-blue-600" />
                  <h2 className="text-lg font-bold text-navy-900">AI Performance Analytics</h2>
                </div>
                <Link
                  href="/admin/analytics"
                  className="text-xs font-semibold text-blue-700 hover:underline"
                >
                  Open Detailed Analytics
                </Link>
              </div>
              <div className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
                <div className="rounded-xl bg-slate-50 p-4">
                  <p className="text-xs font-semibold text-slate-500">Total AI Responses</p>
                  <p className="mt-1 text-2xl font-bold text-navy-900">{stats.total_ai_responses}</p>
                </div>
                <div className="rounded-xl bg-emerald-50 p-4">
                  <p className="text-xs font-semibold text-emerald-700">Successful Answer Rate</p>
                  <p className="mt-1 text-2xl font-bold text-emerald-800">
                    {stats.successful_answer_rate}%
                  </p>
                </div>
                <div className="rounded-xl bg-blue-50 p-4">
                  <p className="text-xs font-semibold text-blue-700">Handoff Rate</p>
                  <p className="mt-1 text-2xl font-bold text-blue-800">{stats.handoff_rate}%</p>
                </div>
                <div className="rounded-xl bg-amber-50 p-4">
                  <p className="text-xs font-semibold text-amber-700">Guardrail Refusal Rate</p>
                  <p className="mt-1 text-2xl font-bold text-amber-800">{stats.refusal_rate}%</p>
                </div>
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
              <h2 className="text-lg font-bold text-navy-900">Recent Audit Log</h2>
              {stats.recent_audit_logs.length === 0 ? (
                <p className="mt-3 text-sm text-slate-500">No audit events recorded yet.</p>
              ) : (
                <div className="mt-4 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-slate-500">
                      <tr>
                        <th className="py-2.5 pr-4 font-semibold">Action</th>
                        <th className="py-2.5 pr-4 font-semibold">Target</th>
                        <th className="py-2.5 pr-4 font-semibold">Details</th>
                        <th className="py-2.5 font-semibold">Timestamp</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {stats.recent_audit_logs.map((log) => (
                        <tr key={log.id}>
                          <td className="py-2.5 pr-4 font-semibold text-navy-900">{log.action}</td>
                          <td className="py-2.5 pr-4 text-slate-600">{log.target_type}</td>
                          <td className="py-2.5 pr-4 text-slate-500">
                            {JSON.stringify(log.details)}
                          </td>
                          <td className="py-2.5 text-slate-400">
                            {new Date(log.created_at).toLocaleString()}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        ) : null}
      </DashboardShell>
    </ProtectedRoute>
  );
}
