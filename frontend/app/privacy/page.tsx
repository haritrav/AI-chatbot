import React from "react";
import { PublicNavbar } from "@/components/PublicNavbar";
import { PublicFooter } from "@/components/PublicFooter";

export default function PrivacyPolicyPage() {
  return (
    <div className="min-h-screen bg-slate-50">
      <PublicNavbar />
      <main className="mx-auto max-w-4xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-xs">
          <h1 className="text-3xl font-bold text-navy-900">Privacy Policy</h1>
          <p className="mt-4 text-sm leading-relaxed text-slate-600">
            SupportIQ protects customer privacy through strict per-account conversation isolation,
            Argon2id credential hashing, encrypted transport, and role-based access control.
          </p>
          <h2 className="mt-6 text-lg font-bold text-navy-900">Data We Store</h2>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">
            We store account registration details (name, email, optional phone), support
            conversations, and support tickets you create. Customers can permanently delete their
            account and personal data from Settings at any time.
          </p>
          <h2 className="mt-6 text-lg font-bold text-navy-900">AI Guardrails &amp; Isolation</h2>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">
            Customer queries are never used to expose another customer&apos;s conversations or
            personal data. Output guardrails actively redact unexpected sensitive tokens.
          </p>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
