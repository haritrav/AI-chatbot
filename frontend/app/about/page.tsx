import React from "react";
import { ShieldCheck, Users, Workflow } from "lucide-react";
import { PublicNavbar } from "@/components/PublicNavbar";
import { PublicFooter } from "@/components/PublicFooter";

export default function AboutPage() {
  return (
    <div className="min-h-screen bg-slate-50">
      <PublicNavbar />
      <main className="mx-auto max-w-5xl px-4 py-16 sm:px-6 lg:px-8">
        <p className="text-xs font-bold uppercase tracking-widest text-blue-700">About SupportIQ</p>
        <h1 className="mt-2 text-3xl font-extrabold text-navy-900 sm:text-4xl">
          Intelligent Support. Trusted Answers. Human When It Matters.
        </h1>
        <p className="mt-5 text-base leading-relaxed text-slate-600">
          SupportIQ was engineered to solve the biggest challenge in modern AI customer service:
          delivering fast automated answers without sacrificing accuracy, customer privacy, or
          human accountability.
        </p>

        <div className="mt-12 grid grid-cols-1 gap-6 md:grid-cols-3">
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <Workflow className="h-6 w-6 text-blue-700" />
            <h2 className="mt-4 text-lg font-bold text-navy-900">Grounded in Truth</h2>
            <p className="mt-2 text-sm text-slate-600">
              Every AI answer is retrieved from your official company knowledge base and paired with
              transparent source citations.
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <ShieldCheck className="h-6 w-6 text-violet-600" />
            <h2 className="mt-4 text-lg font-bold text-navy-900">Security-First Design</h2>
            <p className="mt-2 text-sm text-slate-600">
              Layered guardrails, Argon2id credentials, and strict tenant data isolation keep every
              customer interaction safe.
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <Users className="h-6 w-6 text-emerald-600" />
            <h2 className="mt-4 text-lg font-bold text-navy-900">Human Partnership</h2>
            <p className="mt-2 text-sm text-slate-600">
              When questions require account-specific investigation or personal care, SupportIQ
              creates structured tickets for human agents.
            </p>
          </div>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
