"use client";

import React, { useEffect, useState } from "react";
import { LifeBuoy, Loader2, Plus, X } from "lucide-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { DashboardShell } from "@/components/DashboardShell";
import { ApiError, apiRequest } from "@/services/api";
import type { SupportTicket } from "@/types";

export default function CustomerTicketsPage() {
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [createOpen, setCreateOpen] = useState(false);

  const [category, setCategory] = useState("general");
  const [issue, setIssue] = useState("");
  const [summary, setSummary] = useState("");
  const [priority, setPriority] = useState<"low" | "medium" | "high" | "urgent">("medium");
  const [submitting, setSubmitting] = useState(false);

  async function loadTickets() {
    setLoading(true);
    try {
      const data = await apiRequest<SupportTicket[]>("/api/tickets");
      setTickets(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load tickets.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadTickets();
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await apiRequest<SupportTicket>("/api/tickets", {
        method: "POST",
        body: JSON.stringify({
          category,
          issue: issue.trim(),
          summary: summary.trim() || undefined,
          priority,
        }),
      });
      setCreateOpen(false);
      setIssue("");
      setSummary("");
      await loadTickets();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create support ticket.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <ProtectedRoute requiredRole="customer">
      <DashboardShell
        mode="customer"
        title="Support Tickets"
        subtitle="Track human support escalations and agent responses"
      >
        <div className="space-y-5">
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => setCreateOpen(true)}
              className="inline-flex items-center gap-2 rounded-xl bg-navy-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-navy-700"
            >
              <Plus className="h-4 w-4" />
              <span>New Support Ticket</span>
            </button>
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
            <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
              <LifeBuoy className="mx-auto h-8 w-8 text-slate-400" />
              <p className="mt-3 text-sm text-slate-600">No support tickets yet.</p>
            </div>
          ) : (
            <div className="space-y-4">
              {tickets.map((t) => (
                <div
                  key={t.id}
                  className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span className="rounded-lg bg-navy-50 px-2.5 py-1 text-xs font-bold text-navy-800">
                        {t.ticket_number}
                      </span>
                      <h3 className="text-sm font-bold text-navy-900">{t.issue}</h3>
                    </div>
                    <div className="flex items-center gap-2 text-xs">
                      <span className="rounded-full bg-slate-100 px-2.5 py-1 font-semibold capitalize text-slate-700">
                        {t.priority}
                      </span>
                      <span className="rounded-full bg-blue-50 px-2.5 py-1 font-semibold capitalize text-blue-800">
                        {t.status.replaceAll("_", " ")}
                      </span>
                    </div>
                  </div>

                  <p className="mt-2 text-xs leading-relaxed text-slate-600">{t.summary}</p>
                  <p className="mt-2 text-[11px] text-slate-400">
                    Category: {t.category} • Created {new Date(t.created_at).toLocaleString()}
                    {t.assigned_agent_name ? ` • Agent: ${t.assigned_agent_name}` : ""}
                  </p>

                  {t.notes.length > 0 && (
                    <div className="mt-4 space-y-2 border-t border-slate-100 pt-3">
                      <p className="text-xs font-semibold text-slate-700">Agent Updates</p>
                      {t.notes.map((n) => (
                        <div key={n.id} className="rounded-xl bg-slate-50 px-3.5 py-2.5 text-xs">
                          <span className="font-semibold text-navy-900">{n.author_name}: </span>
                          <span className="text-slate-700">{n.content}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {createOpen && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4">
              <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
                <div className="flex items-center justify-between">
                  <h3 className="text-lg font-bold text-navy-900">Contact Human Support</h3>
                  <button
                    type="button"
                    onClick={() => setCreateOpen(false)}
                    className="rounded-lg p-1 text-slate-500 hover:bg-slate-100"
                  >
                    <X className="h-5 w-5" />
                  </button>
                </div>
                <form onSubmit={handleCreate} className="mt-4 space-y-4">
                  <div>
                    <label className="block text-sm font-medium text-slate-700">Category</label>
                    <select
                      value={category}
                      onChange={(e) => setCategory(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    >
                      <option value="general">General</option>
                      <option value="orders">Orders &amp; Shipping</option>
                      <option value="refunds">Refunds</option>
                      <option value="billing">Billing</option>
                      <option value="account">Account</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-slate-700">Priority</label>
                    <select
                      value={priority}
                      onChange={(e) =>
                        setPriority(e.target.value as "low" | "medium" | "high" | "urgent")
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
                    <label className="block text-sm font-medium text-slate-700">Issue Title</label>
                    <input
                      type="text"
                      required
                      minLength={5}
                      value={issue}
                      onChange={(e) => setIssue(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-slate-700">Details</label>
                    <textarea
                      rows={3}
                      value={summary}
                      onChange={(e) => setSummary(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={submitting}
                    className="flex w-full items-center justify-center gap-2 rounded-xl bg-navy-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-navy-700 disabled:opacity-60"
                  >
                    {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
                    <span>Submit Ticket</span>
                  </button>
                </form>
              </div>
            </div>
          )}
        </div>
      </DashboardShell>
    </ProtectedRoute>
  );
}
