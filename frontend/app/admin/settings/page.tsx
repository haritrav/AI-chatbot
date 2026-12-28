"use client";

import React, { useState } from "react";
import { Loader2, Shield } from "lucide-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { DashboardShell } from "@/components/DashboardShell";
import { useAuth } from "@/hooks/useAuth";
import { ApiError, apiRequest } from "@/services/api";

export default function AdminSettingsPage() {
  const { user, logout } = useAuth();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function handlePassword(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setMsg(null);
    setErr(null);
    try {
      const res = await apiRequest<{ message: string }>("/api/users/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
          confirm_password: confirmPassword,
        }),
      });
      setMsg(res.message);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (error) {
      setErr(error instanceof ApiError ? error.message : "Failed to update password.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <ProtectedRoute requiredRole="admin">
      <DashboardShell
        mode="admin"
        title="Admin Settings"
        subtitle="Administrator security and session controls"
      >
        <div className="max-w-2xl space-y-6">
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <h2 className="text-base font-bold text-navy-900">Administrator Account</h2>
            <p className="mt-2 text-sm text-slate-700">
              {user?.full_name} ({user?.email})
            </p>
            <p className="mt-1 text-xs text-slate-500">Role: {user?.role}</p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <div className="flex items-center gap-2">
              <Shield className="h-5 w-5 text-navy-800" />
              <h2 className="text-base font-bold text-navy-900">Update Password</h2>
            </div>
            {msg && (
              <div className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
                {msg}
              </div>
            )}
            {err && (
              <div className="mt-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-700">
                {err}
              </div>
            )}
            <form onSubmit={handlePassword} className="mt-4 space-y-3">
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
              <div className="flex items-center justify-between pt-2">
                <button
                  type="submit"
                  disabled={loading}
                  className="inline-flex items-center gap-2 rounded-xl bg-navy-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-navy-700"
                >
                  {loading && <Loader2 className="h-4 w-4 animate-spin" />}
                  <span>Save Password</span>
                </button>
                <button
                  type="button"
                  onClick={logout}
                  className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
                >
                  Logout
                </button>
              </div>
            </form>
          </div>
        </div>
      </DashboardShell>
    </ProtectedRoute>
  );
}
