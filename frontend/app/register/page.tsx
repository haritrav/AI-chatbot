"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Eye,
  EyeOff,
  Loader2,
  MailCheck,
  RefreshCw,
} from "lucide-react";
import { PublicNavbar } from "@/components/PublicNavbar";
import { useAuth } from "@/hooks/useAuth";
import { ApiError, apiRequest } from "@/services/api";

interface PasswordChecks {
  length: boolean;
  upper: boolean;
  lower: boolean;
  digit: boolean;
  special: boolean;
}

function evaluatePassword(pw: string): PasswordChecks {
  return {
    length: pw.length >= 8,
    upper: /[A-Z]/.test(pw),
    lower: /[a-z]/.test(pw),
    digit: /[0-9]/.test(pw),
    special: /[!@#$%^&*(),.?":{}|<>_\-+=\[\]\\/'`~;]/.test(pw),
  };
}

export default function RegisterPage() {
  const { user, loading: authLoading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!authLoading && user) {
      router.replace(user.role === "admin" ? "/admin/dashboard" : "/dashboard");
    }
  }, [authLoading, user, router]);

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [acceptTerms, setAcceptTerms] = useState(false);

  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Verification-pending state
  const [pendingVerification, setPendingVerification] = useState<{
    maskedEmail: string;
    rawEmail: string;
    expiresMinutes: number;
  } | null>(null);
  const [resendCooldown, setResendCooldown] = useState(0);
  const [resending, setResending] = useState(false);
  const [resendMessage, setResendMessage] = useState<string | null>(null);

  useEffect(() => {
    if (resendCooldown <= 0) return;
    const timer = setInterval(() => setResendCooldown((c) => Math.max(0, c - 1)), 1000);
    return () => clearInterval(timer);
  }, [resendCooldown]);

  const checks = useMemo(() => evaluatePassword(password), [password]);
  const passedCount = Object.values(checks).filter(Boolean).length;
  const emailValid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim());
  const passwordsMatch = password.length > 0 && password === confirmPassword;

  const strengthLabel =
    passedCount <= 2 ? "Weak" : passedCount <= 4 ? "Moderate" : "Strong";
  const strengthColor =
    passedCount <= 2
      ? "bg-rose-500"
      : passedCount <= 4
        ? "bg-amber-500"
        : "bg-emerald-500";

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);

    if (fullName.trim().length < 2) {
      setError("Please enter your full name (at least 2 characters).");
      return;
    }
    if (!emailValid) {
      setError("Please enter a valid email address.");
      return;
    }
    if (passedCount < 5) {
      setError("Please satisfy all password requirements.");
      return;
    }
    if (!passwordsMatch) {
      setError("Passwords do not match.");
      return;
    }
    if (!acceptTerms) {
      setError("You must accept the Terms and Conditions to create an account.");
      return;
    }

    setLoading(true);
    try {
      const res = await apiRequest<{
        message: string;
        masked_email: string;
        verification_expires_minutes: number;
      }>("/api/auth/register", {
        method: "POST",
        skipAuthRefresh: true,
        body: JSON.stringify({
          full_name: fullName.trim(),
          email: email.trim(),
          phone: phone.trim() || null,
          password,
          confirm_password: confirmPassword,
          accept_terms: acceptTerms,
        }),
      });
      setPendingVerification({
        maskedEmail: res.masked_email,
        rawEmail: email.trim(),
        expiresMinutes: res.verification_expires_minutes,
      });
      setResendCooldown(60);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Registration failed. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  async function handleResend() {
    if (!pendingVerification || resendCooldown > 0) return;
    setResending(true);
    setResendMessage(null);
    try {
      const res = await apiRequest<{ message: string }>("/api/auth/resend-verification", {
        method: "POST",
        skipAuthRefresh: true,
        body: JSON.stringify({ email: pendingVerification.rawEmail }),
      });
      setResendMessage(res.message);
      setResendCooldown(60);
    } catch (err) {
      setResendMessage(err instanceof ApiError ? err.message : "Could not resend email.");
    } finally {
      setResending(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <PublicNavbar />
      <main className="mx-auto flex max-w-lg flex-col justify-center px-4 py-12 sm:px-6">
        {pendingVerification ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-blue-50 text-navy-800">
              <MailCheck className="h-7 w-7" />
            </div>
            <h1 className="mt-5 text-center text-2xl font-bold text-navy-900">
              Verify Your Email Address
            </h1>
            <p className="mt-3 text-center text-sm leading-relaxed text-slate-600">
              We have sent a verification link to your registered email address. Please verify your
              email to activate your SupportIQ account.
            </p>
            <div className="mt-5 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-center text-sm font-semibold text-navy-900">
              {pendingVerification.maskedEmail}
            </div>
            <p className="mt-2 text-center text-xs text-slate-500">
              Verification link expires in {pendingVerification.expiresMinutes} minutes.
            </p>

            {resendMessage && (
              <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800">
                {resendMessage}
              </div>
            )}

            <div className="mt-6 space-y-3">
              <button
                type="button"
                onClick={handleResend}
                disabled={resendCooldown > 0 || resending}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-navy-800 px-4 py-3 text-sm font-semibold text-white transition hover:bg-navy-700 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {resending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <RefreshCw className="h-4 w-4" />
                )}
                <span>
                  {resendCooldown > 0
                    ? `Resend Verification Email (${resendCooldown}s)`
                    : "Resend Verification Email"}
                </span>
              </button>

              <button
                type="button"
                onClick={() => setPendingVerification(null)}
                className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
              >
                Use a different email address
              </button>

              <Link
                href="/login"
                className="flex w-full items-center justify-center gap-1.5 pt-2 text-sm font-semibold text-blue-700 hover:underline"
              >
                <ArrowLeft className="h-4 w-4" />
                <span>Back to Login</span>
              </Link>
            </div>
          </div>
        ) : (
          <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
            <h1 className="text-2xl font-bold text-navy-900">Create Your SupportIQ Account</h1>
            <p className="mt-1.5 text-sm text-slate-600">
              Sign up to access document-grounded AI support and ticket tracking.
            </p>

            {error && (
              <div className="mt-5 flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              <div>
                <label className="block text-sm font-medium text-slate-700">Full Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Alex Johnson"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-navy-700 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700">Email Address</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="alex@company.com"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-navy-700 focus:outline-none"
                />
                {email.length > 0 && !emailValid && (
                  <p className="mt-1 text-xs text-rose-600">Enter a valid email address.</p>
                )}
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700">
                  Phone Number <span className="text-slate-400">(optional)</span>
                </label>
                <input
                  type="tel"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="+1 (555) 010-2000"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-navy-700 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700">Password</label>
                <div className="relative mt-1">
                  <input
                    type={showPassword ? "text" : "password"}
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 pr-10 text-sm focus:border-navy-700 focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-3 top-2.5 text-slate-400 hover:text-slate-600"
                    aria-label="Toggle password visibility"
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>

                {password.length > 0 && (
                  <div className="mt-2.5 space-y-2 rounded-xl bg-slate-50 p-3">
                    <div className="flex items-center justify-between text-xs font-medium">
                      <span className="text-slate-600">Password Strength</span>
                      <span className="text-navy-900">{strengthLabel}</span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                      <div
                        className={`h-full transition-all ${strengthColor}`}
                        style={{ width: `${(passedCount / 5) * 100}%` }}
                      />
                    </div>
                    <ul className="grid grid-cols-1 gap-1 text-[11px] sm:grid-cols-2">
                      {[
                        [checks.length, "At least 8 characters"],
                        [checks.upper, "One uppercase letter"],
                        [checks.lower, "One lowercase letter"],
                        [checks.digit, "One number"],
                        [checks.special, "One special character"],
                      ].map(([ok, label]) => (
                        <li
                          key={label as string}
                          className={`flex items-center gap-1.5 ${
                            ok ? "text-emerald-700" : "text-slate-500"
                          }`}
                        >
                          <CheckCircle2 className="h-3 w-3 shrink-0" />
                          <span>{label as string}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700">Confirm Password</label>
                <div className="relative mt-1">
                  <input
                    type={showConfirm ? "text" : "password"}
                    required
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 pr-10 text-sm focus:border-navy-700 focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => setShowConfirm(!showConfirm)}
                    className="absolute right-3 top-2.5 text-slate-400 hover:text-slate-600"
                    aria-label="Toggle confirm password visibility"
                  >
                    {showConfirm ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
                {confirmPassword.length > 0 && !passwordsMatch && (
                  <p className="mt-1 text-xs text-rose-600">Passwords do not match.</p>
                )}
              </div>

              <label className="flex items-start gap-2.5 pt-1 text-xs text-slate-600">
                <input
                  type="checkbox"
                  checked={acceptTerms}
                  onChange={(e) => setAcceptTerms(e.target.checked)}
                  className="mt-0.5 h-4 w-4 rounded border-slate-300 text-navy-800"
                />
                <span>
                  I accept the{" "}
                  <Link href="/terms" className="font-semibold text-blue-700 hover:underline">
                    Terms and Conditions
                  </Link>{" "}
                  and{" "}
                  <Link href="/privacy" className="font-semibold text-blue-700 hover:underline">
                    Privacy Policy
                  </Link>
                  .
                </span>
              </label>

              <button
                type="submit"
                disabled={loading}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-navy-800 to-blue-700 px-4 py-3 text-sm font-semibold text-white shadow-sm transition hover:opacity-95 disabled:opacity-60"
              >
                {loading && <Loader2 className="h-4 w-4 animate-spin" />}
                <span>{loading ? "Creating Account..." : "Create Account"}</span>
              </button>
            </form>

            <p className="mt-6 text-center text-sm text-slate-600">
              Already have an account?{" "}
              <Link href="/login" className="font-semibold text-blue-700 hover:underline">
                Log in
              </Link>
            </p>
          </div>
        )}
      </main>
    </div>
  );
}
