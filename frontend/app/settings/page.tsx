"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2, Shield, Trash2 } from "lucide-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { DashboardShell } from "@/components/DashboardShell";
import { useAuth } from "@/hooks/useAuth";
import { ApiError, apiRequest } from "@/services/api";

export default function CustomerSettingsPage() {
  const { user, logout, refreshUser, clearAuth } = useAuth();
  const router = useRouter();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pwLoading, setPwLoading] = useState(false);
  const [pwMsg, setPwMsg] = useState<string | null>(null);
  const [pwErr, setPwErr] = useState<string | null>(null);

  const [ticketAlerts, setTicketAlerts] = useState(
    user?.notification_preferences?.email_ticket_updates ?? true
  );
  const [securityAlerts, setSecurityAlerts] = useState(
    user?.notification_preferences?.email_security_alerts ?? true
  );
  const [prefSaving, setPrefSaving] = useState(false);
  const [prefMsg, setPrefMsg] = useState<string | null>(null);
  const [prefErr, setPrefErr] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteErr, setDeleteErr] = useState<string | null>(null);

  useEffect(() => {
    if (user?.notification_preferences) {
      setTicketAlerts(user.notification_preferences.email_ticket_updates ?? true);
      setSecurityAlerts(user.notification_preferences.email_security_alerts ?? true);
    }
  }, [user]);

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    setPwLoading(true);
    setPwMsg(null);
    setPwErr(null);
    try {
      const res = await apiRequest<{ message: string }>("/api/users/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
          confirm_password: confirmPassword,
        }),
      });
      setPwMsg(res.message);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      setPwErr(err instanceof ApiError ? err.message : "Failed to change password.");
    } finally {
      setPwLoading(false);
    }
  }

  async function handleSavePrefs(e: React.FormEvent) {
    e.preventDefault();
    setPrefSaving(true);
    setPrefMsg(null);
    setPrefErr(null);
    try {
      await apiRequest("/api/users/notifications", {
        method: "PATCH",
        body: JSON.stringify({
          email_ticket_updates: ticketAlerts,
          email_security_alerts: securityAlerts,
        }),
      });
      await refreshUser();
      setPrefMsg("Notification preferences updated.");
    } catch (err) {
      setPrefErr(err instanceof ApiError ? err.message : "Failed to update notification preferences.");
    } finally {
      setPrefSaving(false);
    }
  }

  async function handleDeleteAccount() {
    if (
      !window.confirm(
        "Are you sure you want to permanently delete your SupportIQ account and all conversation history?"
      )
    ) {
      return;
    }
    setDeleting(true);
    setDeleteErr(null);
    try {
      await apiRequest("/api/users/me", { method: "DELETE" });
      clearAuth();
      router.push("/");
    } catch (err) {
      setDeleteErr(err instanceof ApiError ? err.message : "Failed to delete account.");
    } finally {
      setDeleting(false);
    }
  }

  return (
    <ProtectedRoute requiredRole="customer">
      <DashboardShell mode="customer" title="Settings" subtitle="Security, password, and notifications">
        <div className="max-w-2xl space-y-6">
          {/* Change Password */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <div className="flex items-center gap-2">
              <Shield className="h-5 w-5 text-navy-800" />
              <h2 className="text-lg font-bold text-navy-900">Change Password</h2>
            </div>

            {pwMsg && (
              <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
                {pwMsg}
              </div>
            )}
            {pwErr && (
              <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
                {pwErr}
              </div>
            )}

            <form onSubmit={handleChangePassword} className="mt-4 space-y-3">
              <input
                type="password"
                required
                placeholder="Current password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
              />
              <input
                type="password"
                required
                minLength={8}
                placeholder="New strong password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
              />
              <input
                type="password"
                required
                minLength={8}
                placeholder="Confirm new password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
              />
              <button
                type="submit"
                disabled={pwLoading}
                className="inline-flex items-center gap-2 rounded-xl bg-navy-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-navy-700 disabled:opacity-60"
              >
                {pwLoading && <Loader2 className="h-4 w-4 animate-spin" />}
                <span>Update Password</span>
              </button>
            </form>
          </div>

          {/* Notification Preferences */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <h2 className="text-lg font-bold text-navy-900">Notification Preferences</h2>
            {prefMsg && (
              <div className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
                {prefMsg}
              </div>
            )}
            {prefErr && (
              <div className="mt-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
                {prefErr}
              </div>
            )}
            <form onSubmit={handleSavePrefs} className="mt-4 space-y-3">
              <label className="flex items-center gap-2.5 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={ticketAlerts}
                  onChange={(e) => setTicketAlerts(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300"
                />
                <span>Email me when a support agent updates my ticket</span>
              </label>
              <label className="flex items-center gap-2.5 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={securityAlerts}
                  onChange={(e) => setSecurityAlerts(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300"
                />
                <span>Email me security and password change alerts</span>
              </label>
              <button
                type="submit"
                disabled={prefSaving}
                className="rounded-xl bg-navy-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-navy-700"
              >
                {prefSaving ? "Saving..." : "Save Preferences"}
              </button>
            </form>
          </div>

          {/* Session & Account Deletion */}
          <div className="rounded-2xl border border-rose-200 bg-white p-6 shadow-xs">
            <h2 className="text-lg font-bold text-rose-800">Account Security &amp; Deletion</h2>
            <p className="mt-1 text-xs text-slate-600">
              Sign out across this session or permanently erase your account and conversation history.
            </p>
            {deleteErr && (
              <div className="mt-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
                {deleteErr}
              </div>
            )}
            <div className="mt-4 flex flex-wrap gap-3">
              <button
                type="button"
                onClick={logout}
                className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
              >
                Logout
              </button>
              <button
                type="button"
                onClick={handleDeleteAccount}
                disabled={deleting}
                className="inline-flex items-center gap-2 rounded-xl bg-rose-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-rose-700"
              >
                <Trash2 className="h-4 w-4" />
                <span>{deleting ? "Deleting..." : "Delete Account & Data"}</span>
              </button>
            </div>
          </div>
        </div>
      </DashboardShell>
    </ProtectedRoute>
  );
}
