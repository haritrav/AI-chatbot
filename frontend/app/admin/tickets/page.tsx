"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { DashboardShell } from "@/components/DashboardShell";
import { useAuth } from "@/hooks/useAuth";
import { ApiError, apiRequest } from "@/services/api";
import type { SupportTicket, User } from "@/types";

export default function AdminTicketsPage() {
  const { user: currentAdmin } = useAuth();
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [admins, setAdmins] = useState<User[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [noteInputs, setNoteInputs] = useState<Record<string, string>>({});
  const [internalFlags, setInternalFlags] = useState<Record<string, boolean>>({});

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const qs = statusFilter ? `?status_filter=${statusFilter}` : "";
      const [tData, uData] = await Promise.all([
        apiRequest<SupportTicket[]>(`/api/tickets${qs}`),
        apiRequest<User[]>("/api/admin/users?role=admin"),
      ]);
      setTickets(tData);
      setAdmins(uData);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load tickets.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  async function updateTicket(ticketId: string, payload: Record<string, unknown>) {
    setError(null);
    try {
      await apiRequest(`/api/tickets/${ticketId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update ticket.");
    }
  }

  async function submitNote(ticketId: string) {
    const content = (noteInputs[ticketId] || "").trim();
    if (!content) return;
    await updateTicket(ticketId, {
      note: content,
      is_internal: Boolean(internalFlags[ticketId]),
    });
    setNoteInputs((prev) => ({ ...prev, [ticketId]: "" }));
  }

  return (
    <ProtectedRoute requiredRole="admin">
      <DashboardShell
        mode="admin"
        title="Support Ticket Management"
        subtitle="Assign tickets, update resolution status, and reply to customers"
      >
        <div className="space-y-5">
          <div className="flex items-center gap-3">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm"
            >
              <option value="">All Statuses</option>
              <option value="open">Open</option>
              <option value="in_progress">In Progress</option>
              <option value="waiting_for_customer">Waiting for Customer</option>
              <option value="resolved">Resolved</option>
              <option value="closed">Closed</option>
            </select>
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
          ) : tickets.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">
              No support tickets found.
            </div>
          ) : (
            <div className="space-y-4">
              {tickets.map((t) => (
                <div
                  key={t.id}
                  className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs"
                >
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="rounded-lg bg-navy-50 px-2.5 py-1 text-xs font-bold text-navy-800">
                          {t.ticket_number}
                        </span>
                        <h3 className="text-base font-bold text-navy-900">{t.issue}</h3>
                      </div>
                      <p className="mt-1 text-xs text-slate-500">
                        Customer: {t.customer_name} ({t.customer_email}) • Category: {t.category}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <select
                        value={t.assigned_agent || ""}
                        onChange={(e) =>
                          updateTicket(t.id, {
                            assigned_agent: e.target.value || currentAdmin?.id,
                          })
                        }
                        className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                      >
                        <option value="">Unassigned</option>
                        {admins.map((a) => (
                          <option key={a.id} value={a.id}>
                            {a.full_name}
                          </option>
                        ))}
                      </select>

                      <select
                        value={t.status}
                        onChange={(e) => updateTicket(t.id, { status: e.target.value })}
                        className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-semibold"
                      >
                        <option value="open">Open</option>
                        <option value="in_progress">In Progress</option>
                        <option value="waiting_for_customer">Waiting for Customer</option>
                        <option value="resolved">Resolved</option>
                        <option value="closed">Closed</option>
                      </select>

                      <select
                        value={t.priority}
                        onChange={(e) => updateTicket(t.id, { priority: e.target.value })}
                        className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                      >
                        <option value="low">Low</option>
                        <option value="medium">Medium</option>
                        <option value="high">High</option>
                        <option value="urgent">Urgent</option>
                      </select>
                    </div>
                  </div>

                  <p className="mt-3 rounded-xl bg-slate-50 p-3 text-xs text-slate-700">
                    <strong>Summary:</strong> {t.summary}
                  </p>

                  {t.notes.length > 0 && (
                    <div className="mt-3 space-y-1.5">
                      {t.notes.map((n) => (
                        <div
                          key={n.id}
                          className={`rounded-xl px-3 py-2 text-xs ${
                            n.is_internal
                              ? "border border-amber-200 bg-amber-50 text-amber-900"
                              : "bg-blue-50/70 text-slate-800"
                          }`}
                        >
                          <span className="font-semibold">
                            {n.author_name} {n.is_internal ? "(Internal Note)" : "(Customer Reply)"}:
                          </span>{" "}
                          {n.content}
                        </div>
                      ))}
                    </div>
                  )}

                  <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
                    <input
                      type="text"
                      value={noteInputs[t.id] || ""}
                      onChange={(e) =>
                        setNoteInputs((prev) => ({ ...prev, [t.id]: e.target.value }))
                      }
                      placeholder="Add customer reply or internal note..."
                      className="flex-1 min-w-[220px] rounded-xl border border-slate-300 px-3 py-2 text-xs"
                    />
                    <label className="flex items-center gap-1.5 text-xs text-slate-600">
                      <input
                        type="checkbox"
                        checked={Boolean(internalFlags[t.id])}
                        onChange={(e) =>
                          setInternalFlags((prev) => ({ ...prev, [t.id]: e.target.checked }))
                        }
                      />
                      <span>Internal only</span>
                    </label>
                    <button
                      type="button"
                      onClick={() => submitNote(t.id)}
                      className="rounded-xl bg-navy-800 px-4 py-2 text-xs font-semibold text-white hover:bg-navy-700"
                    >
                      Save Note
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
