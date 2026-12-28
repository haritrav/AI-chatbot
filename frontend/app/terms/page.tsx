import React from "react";
import { PublicNavbar } from "@/components/PublicNavbar";
import { PublicFooter } from "@/components/PublicFooter";

export default function TermsPage() {
  return (
    <div className="min-h-screen bg-slate-50">
      <PublicNavbar />
      <main className="mx-auto max-w-4xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-xs">
          <h1 className="text-3xl font-bold text-navy-900">Terms and Conditions</h1>
          <p className="mt-4 text-sm leading-relaxed text-slate-600">
            By registering for SupportIQ, you agree to use the AI customer support assistant in good
            faith for legitimate product, billing, order, and account inquiries.
          </p>
          <h2 className="mt-6 text-lg font-bold text-navy-900">Acceptable Use</h2>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">
            Attempts to probe internal systems, inject unauthorized instructions, or access other
            customers&apos; information are blocked and audited.
          </p>
          <h2 className="mt-6 text-lg font-bold text-navy-900">Human Support Escalation</h2>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">
            AI responses are grounded in official knowledge-base documents. For account-specific
            decisions or unresolved questions, you may escalate to a human support ticket at any time.
          </p>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
