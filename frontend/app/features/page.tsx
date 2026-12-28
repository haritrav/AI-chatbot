import React from "react";
import Link from "next/link";
import { Bot, Database, FileSearch, Headset, Lock, ShieldCheck } from "lucide-react";
import { PublicNavbar } from "@/components/PublicNavbar";
import { PublicFooter } from "@/components/PublicFooter";

const FEATURE_DETAILS = [
  {
    icon: Bot,
    title: "AI-Powered Customer Support",
    summary: "Context-aware conversational support grounded strictly in approved documentation.",
    bullets: [
      "Understands multi-turn follow-up questions with conversation memory",
      "Provides quick suggested topics for orders, refunds, and account help",
      "Delivers structured, readable explanations in seconds",
    ],
  },
  {
    icon: FileSearch,
    title: "RAG-Based Document Retrieval",
    summary: "Semantic search powered by ChromaDB vector indexing and relevance thresholding.",
    bullets: [
      "Parses PDF, DOCX, and TXT files with page and section metadata",
      "Filters out low-relevance chunks to prevent hallucinated answers",
      "Displays clickable source citations with document previews",
    ],
  },
  {
    icon: ShieldCheck,
    title: "Intelligent Guardrails",
    summary: "Layered input and output security controls protect brand integrity.",
    bullets: [
      "Detects direct, encoded, and indirect prompt injection attempts",
      "Redirects off-topic queries politely back to customer support",
      "Verifies citations and redacts sensitive tokens before display",
    ],
  },
  {
    icon: Lock,
    title: "Secure Customer Conversations",
    summary: "Enterprise authentication and strict data isolation across every customer account.",
    bullets: [
      "Argon2id password hashing and single-use email verification links",
      "HttpOnly SameSite cookies with rotating refresh sessions and CSRF protection",
      "Customer-scoped queries prevent cross-account data access",
    ],
  },
  {
    icon: Headset,
    title: "Human Agent Escalation",
    summary: "Seamless handoff whenever automated knowledge is insufficient or a customer asks.",
    bullets: [
      "Generates concise conversation summaries for incoming tickets",
      "Assigns unique ticket numbers with priority and status tracking",
      "Notifies administrators and keeps customers updated",
    ],
  },
  {
    icon: Database,
    title: "Knowledge Base Management",
    summary: "Full administrative lifecycle control over company support articles.",
    bullets: [
      "Drag-and-drop upload with format, size, and duplicate hash validation",
      "Reprocess or replace documents while automatically purging stale vectors",
      "Live indexing status, chunk counts, and audit trails",
    ],
  },
];

export default function FeaturesPage() {
  return (
    <div className="min-h-screen bg-slate-50">
      <PublicNavbar />
      <main className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="max-w-3xl">
          <p className="text-xs font-bold uppercase tracking-widest text-blue-700">Platform Features</p>
          <h1 className="mt-2 text-3xl font-extrabold text-navy-900 sm:text-4xl">
            Everything Required for Trustworthy AI Customer Support
          </h1>
          <p className="mt-4 text-base text-slate-600">
            SupportIQ combines Retrieval-Augmented Generation, strict security guardrails, and
            human support ticketing into one cohesive SaaS platform.
          </p>
        </div>

        <div className="mt-12 grid grid-cols-1 gap-6 md:grid-cols-2">
          {FEATURE_DETAILS.map((item) => {
            const Icon = item.icon;
            return (
              <div key={item.title} className="rounded-2xl border border-slate-200 bg-white p-7 shadow-xs">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-navy-50 text-navy-800">
                  <Icon className="h-5 w-5" />
                </div>
                <h2 className="mt-4 text-xl font-bold text-navy-900">{item.title}</h2>
                <p className="mt-2 text-sm text-slate-600">{item.summary}</p>
                <ul className="mt-4 space-y-2 text-sm text-slate-700">
                  {item.bullets.map((b) => (
                    <li key={b} className="flex items-start gap-2">
                      <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-blue-600" />
                      <span>{b}</span>
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}
        </div>

        <div className="mt-14 rounded-2xl bg-navy-900 p-8 text-white sm:flex sm:items-center sm:justify-between">
          <div>
            <h3 className="text-xl font-bold">Ready to experience SupportIQ?</h3>
            <p className="mt-1 text-sm text-slate-300">
              Create your verified account and start asking questions backed by real documentation.
            </p>
          </div>
          <Link
            href="/register"
            className="mt-4 inline-block rounded-xl bg-white px-5 py-3 text-sm font-semibold text-navy-900 sm:mt-0"
          >
            Get Started
          </Link>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
