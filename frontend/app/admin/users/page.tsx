"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Loader2, Search } from "lucide-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { DashboardShell } from "@/components/DashboardShell";
import { useAuth } from "@/hooks/useAuth";
import { ApiError, apiRequest } from "@/services/api";
import type { User, UserRole } from "@/types";

export default function AdminUsersPage() {
  const { user: currentAdmin } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadUsers = useCallback(async (q?: string) => {
    setLoading(true);
    setError(null);
    try {
      const qs = q ? `?q=${encodeURIComponent(q)}` : "";
      const data = await apiRequest<User[]>(`/api/admin/users${qs}`);
      setUsers(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load users.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  async function toggleActive(target: User) {
    try {
      await apiRequest(`/api/admin/users/${target.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !target.is_active }),
      });
      await loadUsers(query);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update account status.");
    }
  }

  async function updateRole(target: User, role: UserRole) {
    try {
      await apiRequest(`/api/admin/users/${target.id}`, {
        method: "PATCH",
        body: JSON.stringify({ role }),
      });
      await loadUsers(query);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update user role.");
    }
  }

  async function restoreAccess(target: User) {
    try {
      await apiRequest(`/api/admin/security/users/${target.id}/restore`, {
        method: "POST",
        body: JSON.stringify({
          reason: "Access restored from Admin User Management.",
          resolve_events: true,
        }),
      });
      await loadUsers(query);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to restore user access.");
    }
  }

  return (
    <ProtectedRoute requiredRole="admin">
      <DashboardShell
        mode="admin"
        title="User Management"
        subtitle="Search registered accounts, manage roles, and control access"
      >
        <div className="space-y-5">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              loadUsers(query);
            }}
            className="flex flex-wrap gap-2"
          >
            <div className="relative flex-1 min-w-[240px] max-w-md">
              <Search className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search by name or email..."
                className="w-full rounded-xl border border-slate-300 bg-white py-2.5 pl-10 pr-4 text-sm"
              />
            </div>
            <button
              type="submit"
              className="rounded-xl bg-navy-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-navy-700"
            >
              Search
            </button>
          </form>

          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
              {error}
            </div>
          )}

          <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
            {loading ? (
              <div className="flex justify-center py-12">
                <Loader2 className="h-7 w-7 animate-spin text-navy-800" />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-5 py-3.5 font-semibold">User</th>
                      <th className="px-5 py-3.5 font-semibold">Verified</th>
                      <th className="px-5 py-3.5 font-semibold">Role</th>
                      <th className="px-5 py-3.5 font-semibold">Status</th>
                      <th className="px-5 py-3.5 font-semibold text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {users.map((u) => {
                      const isSelf = u.id === currentAdmin?.id;
                      async function restoreAccess(target: User) {
    try {
      await apiRequest(`/api/admin/security/users/${target.id}/restore`, {
        method: "POST",
        body: JSON.stringify({
          reason: "Access restored from Admin User Management.",
          resolve_events: true,
        }),
      });
      await loadUsers(query);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to restore user access.");
    }
  }

  return (
                        <tr key={u.id}>
                          <td className="px-5 py-3.5">
                            <p className="font-semibold text-navy-900">{u.full_name}</p>
                            <p className="text-xs text-slate-500">{u.email}</p>
                          </td>
                          <td className="px-5 py-3.5 text-xs">
                            <span
                              className={`rounded-full px-2.5 py-1 font-semibold ${
                                u.is_verified
                                  ? "bg-emerald-50 text-emerald-700"
                                  : "bg-amber-50 text-amber-700"
                              }`}
                            >
                              {u.is_verified ? "Verified" : "Pending"}
                            </span>
                          </td>
                          <td className="px-5 py-3.5">
                            <select
                              disabled={isSelf}
                              value={u.role}
                              onChange={(e) => updateRole(u, e.target.value as UserRole)}
                              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium disabled:opacity-60"
                            >
                              <option value="customer">customer</option>
                              <option value="admin">admin</option>
                            </select>
                          </td>
                          <td className="px-5 py-3.5 text-xs">
                            <span
                              className={`rounded-full px-2.5 py-1 font-semibold ${
                                !u.is_active
                                  ? "bg-rose-50 text-rose-700"
                                  : u.restricted_until && new Date(u.restricted_until) > new Date()
                                  ? "bg-amber-50 text-amber-800"
                                  : "bg-blue-50 text-blue-800"
                              }`}
                            >
                              {!u.is_active
                                ? "Disabled"
                                : u.restricted_until && new Date(u.restricted_until) > new Date()
                                ? "Restricted"
                                : "Active"}
                            </span>
                          </td>
                          <td className="px-5 py-3.5 text-right space-x-2">
                            {u.restricted_until && new Date(u.restricted_until) > new Date() && (
                              <button
                                type="button"
                                onClick={() => restoreAccess(u)}
                                className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-700 hover:bg-emerald-100"
                              >
                                Restore Access
                              </button>
                            )}
                            <button
                              type="button"
                              disabled={isSelf}
                              onClick={() => toggleActive(u)}
                              className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                            >
                              {u.is_active ? "Disable" : "Reactivate"}
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </DashboardShell>
    </ProtectedRoute>
  );
}
