"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { AlertCircle, CheckCircle2, Loader2, Mail } from "lucide-react";
import { PublicNavbar } from "@/components/PublicNavbar";
import { ApiError, apiRequest } from "@/services/api";

function VerifyEmailContent() {
  const searchParams = useSearchParams();
  const token = searchParams.get("token");

  const [status, setStatus] = useState<"loading" | "success" | "error">(
    token ? "loading" : "error"
  );
  const [message, setMessage] = useState<string>(
    token ? "Verifying your email address..." : "Missing verification token."
  );

  const [resendEmail, setResendEmail] = useState("");
  const [resendStatus, setResendStatus] = useState<string | null>(null);
  const [resending, setResending] = useState(false);

  useEffect(() => {
    if (!token) return;
    let active = true;
    (async () => {
      try {
        const res = await apiRequest<{ message: string }>("/api/auth/verify-email", {
          method: "POST",
          skipAuthRefresh: true,
          body: JSON.stringify({ token }),
        });
        if (active) {
          setStatus("success");
          setMessage(res.message);
        }
      } catch (err) {
        if (active) {
          setStatus("error");
          setMessage(
            err instanceof ApiError ? err.message : "Email verification failed or expired."
          );
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [token]);

  async function handleResend(e: React.FormEvent) {
    e.preventDefault();
    setResending(true);
    setResendStatus(null);
    try {
      const res = await apiRequest<{ message: string }>("/api/auth/resend-verification", {
        method: "POST",
        skipAuthRefresh: true,
        body: JSON.stringify({ email: resendEmail.trim() }),
      });
      setResendStatus(res.message);
    } catch (err) {
      setResendStatus(err instanceof ApiError ? err.message : "Failed to resend email.");
    } finally {
      setResending(false);
    }
  }

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm text-center">
      {status === "loading" && (
        <>
          <Loader2 className="mx-auto h-10 w-10 animate-spin text-navy-800" />
          <h1 className="mt-4 text-xl font-bold text-navy-900">Verifying Your Account</h1>
          <p className="mt-2 text-sm text-slate-600">{message}</p>
        </>
      )}

      {status === "success" && (
        <>
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-600">
            <CheckCircle2 className="h-8 w-8" />
          </div>
          <h1 className="mt-4 text-2xl font-bold text-navy-900">Email Verified Successfully</h1>
          <p className="mt-2 text-sm text-slate-600">{message}</p>
          <Link
            href="/login"
            className="mt-6 inline-block w-full rounded-xl bg-navy-800 px-5 py-3 text-sm font-semibold text-white transition hover:bg-navy-700"
          >
            Proceed to Login
          </Link>
        </>
      )}

      {status === "error" && (
        <>
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-rose-50 text-rose-600">
            <AlertCircle className="h-8 w-8" />
          </div>
          <h1 className="mt-4 text-2xl font-bold text-navy-900">Verification Issue</h1>
          <p className="mt-2 text-sm text-rose-700">{message}</p>

          <form onSubmit={handleResend} className="mt-6 space-y-3 border-t border-slate-100 pt-6 text-left">
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500">
              Request a New Verification Link
            </label>
            <div className="flex gap-2">
              <input
                type="email"
                required
                value={resendEmail}
                onChange={(e) => setResendEmail(e.target.value)}
                placeholder="Enter your registered email"
                className="flex-1 rounded-xl border border-slate-300 px-3.5 py-2 text-sm focus:border-navy-700 focus:outline-none"
              />
              <button
                type="submit"
                disabled={resending}
                className="inline-flex items-center gap-1.5 rounded-xl bg-navy-800 px-4 py-2 text-sm font-semibold text-white hover:bg-navy-700 disabled:opacity-60"
              >
                <Mail className="h-4 w-4" />
                <span>{resending ? "Sending..." : "Resend"}</span>
              </button>
            </div>
            {resendStatus && <p className="text-xs text-slate-600">{resendStatus}</p>}
          </form>

          <Link
            href="/login"
            className="mt-5 inline-block text-sm font-semibold text-blue-700 hover:underline"
          >
            Back to Login
          </Link>
        </>
      )}
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <div className="min-h-screen bg-slate-50">
      <PublicNavbar />
      <main className="mx-auto max-w-md px-4 py-16">
        <Suspense
          fallback={
            <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm">
              <Loader2 className="mx-auto h-8 w-8 animate-spin text-navy-800" />
            </div>
          }
        >
          <VerifyEmailContent />
        </Suspense>
      </main>
    </div>
  );
}
