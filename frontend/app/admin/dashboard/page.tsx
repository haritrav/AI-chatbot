"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Clock,
  FileText,
  Headset,
  LifeBuoy,
  Loader2,
  Lock,
  MessageSquare,
  ShieldAlert,
  ShieldCheck,
  Unlock,
  Users,
} from "lucide-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { DashboardShell } from "@/components/DashboardShell";
import { ApiError, apiRequest } from "@/services/api";
import type {
  AdminDashboardStats,
  SecurityDashboardSummary,
  SecurityEventItem,
} from "@/types";

export default function AdminDashboardPage() {
  const [stats, setStats] = useState<AdminDashboardStats | null>(null);
  const [securitySummary, setSecuritySummary] = useState<SecurityDashboardSummary | null>(null);
  const [securityEvents, setSecurityEvents] = useState<SecurityEventItem[]>([]);
  const [riskFilter, setRiskFilter] = useState<string>("");
  const [reviewFilter, setReviewFilter] = useState<string>("");
  const [notesByEvent, setNotesByEvent] = useState<Record<string, string>>({});
  const [busyEventId, setBusyEventId] = useState<string | null>(null);
  const [securityFeedback, setSecurityFeedback] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadSecurityData = useCallback(async (risk?: string, review?: string) => {
    const params = new URLSearchParams();
    if (risk) params.set("risk_classification", risk);
    if (review) params.set("review_status", review);
    const qs = params.toString() ? `?${params.toString()}` : "";
    const [sumData, evData] = await Promise.all([
      apiRequest<SecurityDashboardSummary>("/api/admin/security/summary"),
      apiRequest<SecurityEventItem[]>(`/api/admin/security/events${qs}`),
    ]);
    setSecuritySummary(sumData);
    setSecurityEvents(evData);
    setNotesByEvent((prev) => {
      const next = { ...prev };
      for (const ev of evData) {
        if (next[ev.id] === undefined && ev.investigation_notes) {
          next[ev.id] = ev.investigation_notes;
        }
      }
      return next;
    });
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const data = await apiRequest<AdminDashboardStats>("/api/admin/dashboard");
        setStats(data);
        await loadSecurityData(riskFilter, reviewFilter);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load admin dashboard.");
      } finally {
        setLoading(false);
      }
    })();
  }, [loadSecurityData, riskFilter, reviewFilter]);

  async function handleReviewEvent(
    eventId: string,
    reviewStatus: "confirmed" | "false_positive" | "resolved"
  ) {
    setBusyEventId(eventId);
    setSecurityFeedback(null);
    try {
      await apiRequest(`/api/admin/security/events/${eventId}`, {
        method: "PATCH",
        body: JSON.stringify({
          review_status: reviewStatus,
          investigation_notes: notesByEvent[eventId] || null,
        }),
      });
      await loadSecurityData(riskFilter, reviewFilter);
      setSecurityFeedback(`Updated security event status to "${reviewStatus.replace("_", " ")}".`);
    } catch (err) {
      setSecurityFeedback(err instanceof ApiError ? err.message : "Failed to update security event.");
    } finally {
      setBusyEventId(null);
    }
  }

  async function handleRestrictUser(userId: string, eventId: string) {
    setBusyEventId(eventId);
    setSecurityFeedback(null);
    try {
      await apiRequest(`/api/admin/security/users/${userId}/restrict`, {
        method: "POST",
        body: JSON.stringify({
          minutes: 30,
          reason: notesByEvent[eventId] || "Temporary security restriction placed after administrator review.",
        }),
      });
      await loadSecurityData(riskFilter, reviewFilter);
      setSecurityFeedback("Temporary account restriction applied (30 minutes).");
    } catch (err) {
      setSecurityFeedback(err instanceof ApiError ? err.message : "Failed to restrict user.");
    } finally {
      setBusyEventId(null);
    }
  }

  async function handleRestoreUser(userId: string, eventId: string) {
    setBusyEventId(eventId);
    setSecurityFeedback(null);
    try {
      await apiRequest(`/api/admin/security/users/${userId}/restore`, {
        method: "POST",
        body: JSON.stringify({
          reason: notesByEvent[eventId] || "Access restored after administrator security review.",
          resolve_events: true,
        }),
      });
      await loadSecurityData(riskFilter, reviewFilter);
      setSecurityFeedback("User access restored and open incidents resolved.");
    } catch (err) {
      setSecurityFeedback(err instanceof ApiError ? err.message : "Failed to restore user.");
    } finally {
      setBusyEventId(null);
    }
  }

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

            {/* Security Monitoring */}
            {securitySummary && (
              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <ShieldAlert className="h-5 w-5 text-rose-600" />
                    <div>
                      <h2 className="text-lg font-bold text-navy-900">
                        Security Monitoring &amp; Suspicious Activity
                      </h2>
                      <p className="text-xs text-slate-500">
                        Real-time risk scoring, guardrail alerts, rate-limit events, and incident review
                      </p>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      aria-label="Filter by risk classification"
                      value={riskFilter}
                      onChange={(e) => setRiskFilter(e.target.value)}
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
                    >
                      <option value="">All Risk Levels</option>
                      <option value="low">Low Risk</option>
                      <option value="medium">Medium Risk</option>
                      <option value="high">High Risk</option>
                      <option value="critical">Critical</option>
                    </select>
                    <select
                      aria-label="Filter by review status"
                      value={reviewFilter}
                      onChange={(e) => setReviewFilter(e.target.value)}
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
                    >
                      <option value="">All Review States</option>
                      <option value="pending">Awaiting Review</option>
                      <option value="confirmed">Confirmed Incidents</option>
                      <option value="false_positive">False Positives</option>
                      <option value="resolved">Resolved</option>
                    </select>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div className="rounded-xl bg-slate-50 p-3.5">
                    <p className="text-[11px] font-semibold uppercase text-slate-500">Total Suspicious Events</p>
                    <p className="mt-1 text-xl font-bold text-navy-900">
                      {securitySummary.total_suspicious_events}
                    </p>
                  </div>
                  <div className="rounded-xl bg-emerald-50 p-3.5">
                    <p className="text-[11px] font-semibold uppercase text-emerald-700">Low-Risk Events</p>
                    <p className="mt-1 text-xl font-bold text-emerald-800">{securitySummary.low_risk_events}</p>
                  </div>
                  <div className="rounded-xl bg-amber-50 p-3.5">
                    <p className="text-[11px] font-semibold uppercase text-amber-700">Medium-Risk Events</p>
                    <p className="mt-1 text-xl font-bold text-amber-800">{securitySummary.medium_risk_events}</p>
                  </div>
                  <div className="rounded-xl bg-orange-50 p-3.5">
                    <p className="text-[11px] font-semibold uppercase text-orange-700">High-Risk Events</p>
                    <p className="mt-1 text-xl font-bold text-orange-800">{securitySummary.high_risk_events}</p>
                  </div>
                  <div className="rounded-xl bg-rose-50 p-3.5">
                    <p className="text-[11px] font-semibold uppercase text-rose-700">Critical Incidents</p>
                    <p className="mt-1 text-xl font-bold text-rose-800">{securitySummary.critical_incidents}</p>
                  </div>
                  <div className="rounded-xl bg-slate-50 p-3.5">
                    <p className="text-[11px] font-semibold uppercase text-slate-500">Blocked Requests</p>
                    <p className="mt-1 text-xl font-bold text-navy-900">{securitySummary.blocked_requests}</p>
                  </div>
                  <div className="rounded-xl bg-blue-50 p-3.5">
                    <p className="text-[11px] font-semibold uppercase text-blue-700">Rate-Limited Requests</p>
                    <p className="mt-1 text-xl font-bold text-blue-800">
                      {securitySummary.rate_limited_requests}
                    </p>
                  </div>
                  <div className="rounded-xl bg-indigo-50 p-3.5">
                    <p className="text-[11px] font-semibold uppercase text-indigo-700">Events Awaiting Review</p>
                    <p className="mt-1 text-xl font-bold text-indigo-800">
                      {securitySummary.events_awaiting_review}
                    </p>
                  </div>
                </div>

                {securityFeedback && (
                  <div className="rounded-xl border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs font-medium text-blue-800">
                    {securityFeedback}
                  </div>
                )}

                {securityEvents.length === 0 ? (
                  <div className="flex items-center gap-2 rounded-xl border border-slate-100 bg-slate-50 p-4 text-xs text-slate-600">
                    <ShieldCheck className="h-4 w-4 text-emerald-600" />
                    <span>No suspicious activity events match the current filter.</span>
                  </div>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-200 text-slate-500">
                        <tr>
                          <th className="py-2.5 pr-3 font-semibold">Event / Customer</th>
                          <th className="py-2.5 pr-3 font-semibold">Risk</th>
                          <th className="py-2.5 pr-3 font-semibold">Reason &amp; Action</th>
                          <th className="py-2.5 pr-3 font-semibold">Notes</th>
                          <th className="py-2.5 font-semibold text-right">Review Controls</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {securityEvents.slice(0, 20).map((ev) => {
                          const riskBadge =
                            ev.risk_classification === "critical"
                              ? "bg-rose-100 text-rose-800"
                              : ev.risk_classification === "high"
                              ? "bg-orange-100 text-orange-800"
                              : ev.risk_classification === "medium"
                              ? "bg-amber-100 text-amber-800"
                              : "bg-emerald-100 text-emerald-800";
                          const busy = busyEventId === ev.id;
                          return (
                            <tr key={ev.id} className="align-top">
                              <td className="py-3 pr-3">
                                <p className="font-semibold text-navy-900">{ev.event_type}</p>
                                <p className="text-slate-500">
                                  {ev.user_email || ev.session_id || "Anonymous"}
                                </p>
                                <p className="text-[11px] text-slate-400">
                                  {new Date(ev.created_at).toLocaleString()}
                                </p>
                              </td>
                              <td className="py-3 pr-3">
                                <span
                                  className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-semibold uppercase ${riskBadge}`}
                                >
                                  <AlertTriangle className="h-3 w-3" />
                                  {ev.risk_classification} ({ev.risk_score})
                                </span>
                                <p className="mt-1 text-[11px] text-slate-500">
                                  Review: <span className="font-medium">{ev.review_status}</span>
                                </p>
                              </td>
                              <td className="py-3 pr-3 max-w-xs">
                                <p className="text-slate-700">{ev.detection_reason}</p>
                                <p className="mt-1 text-[11px] font-medium text-blue-700">
                                  Action: {ev.action_taken}
                                </p>
                              </td>
                              <td className="py-3 pr-3 min-w-[180px]">
                                <input
                                  type="text"
                                  value={notesByEvent[ev.id] ?? ""}
                                  onChange={(e) =>
                                    setNotesByEvent((prev) => ({ ...prev, [ev.id]: e.target.value }))
                                  }
                                  placeholder="Add investigation note..."
                                  className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700"
                                />
                              </td>
                              <td className="py-3 text-right">
                                <div className="flex flex-wrap justify-end gap-1.5">
                                  <button
                                    type="button"
                                    disabled={busy}
                                    onClick={() => handleReviewEvent(ev.id, "false_positive")}
                                    className="rounded-lg border border-slate-200 px-2 py-1 font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                                  >
                                    False Positive
                                  </button>
                                  <button
                                    type="button"
                                    disabled={busy}
                                    onClick={() => handleReviewEvent(ev.id, "confirmed")}
                                    className="rounded-lg border border-amber-200 bg-amber-50 px-2 py-1 font-semibold text-amber-800 hover:bg-amber-100 disabled:opacity-50"
                                  >
                                    Confirm
                                  </button>
                                  {ev.user_id && (
                                    <>
                                      <button
                                        type="button"
                                        disabled={busy}
                                        onClick={() => handleRestrictUser(ev.user_id!, ev.id)}
                                        className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 px-2 py-1 font-semibold text-rose-700 hover:bg-rose-100 disabled:opacity-50"
                                      >
                                        <Lock className="h-3 w-3" /> Restrict
                                      </button>
                                      <button
                                        type="button"
                                        disabled={busy}
                                        onClick={() => handleRestoreUser(ev.user_id!, ev.id)}
                                        className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2 py-1 font-semibold text-emerald-700 hover:bg-emerald-100 disabled:opacity-50"
                                      >
                                        <Unlock className="h-3 w-3" /> Restore
                                      </button>
                                    </>
                                  )}
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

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
