import React from "react";
import Link from "next/link";
import {
  ArrowRight,
  Bot,
  CheckCircle2,
  Database,
  FileSearch,
  Headset,
  Lock,
  ShieldCheck,
  Sparkles,
  Zap,
} from "lucide-react";
import { PublicNavbar } from "@/components/PublicNavbar";
import { PublicFooter } from "@/components/PublicFooter";

const FEATURES = [
  {
    title: "AI-Powered Customer Support",
    description:
      "Deliver instant, conversational responses 24/7 tailored to your customers' orders, accounts, and questions.",
    icon: Bot,
  },
  {
    title: "RAG-Based Document Retrieval",
    description:
      "Retrieve exact passages from official PDF, DOCX, and TXT company documentation with verifiable source citations.",
    icon: FileSearch,
  },
  {
    title: "Intelligent Guardrails",
    description:
      "Defend against prompt injection, off-topic abuse, and hallucinations with layered input and output validation.",
    icon: ShieldCheck,
  },
  {
    title: "Secure Customer Conversations",
    description:
      "Strict account isolation, Argon2id authentication, and privacy controls ensure zero cross-customer data leakage.",
    icon: Lock,
  },
  {
    title: "Human Agent Escalation",
    description:
      "Automatically detect complex or unverified issues and create summarized support tickets for human specialists.",
    icon: Headset,
  },
  {
    title: "Knowledge Base Management",
    description:
      "Upload, version, search, reprocess, and replace company policy documents from a dedicated administrator console.",
    icon: Database,
  },
];

const WORKFLOW_STEPS = [
  { step: "01", title: "Customer Question", desc: "Customer asks a question in the SupportIQ chat." },
  { step: "02", title: "Input Validation", desc: "Guardrails check length, safety, privacy, and prompt injection." },
  { step: "03", title: "Document Retrieval", desc: "Semantic search pulls top verified chunks from ChromaDB." },
  { step: "04", title: "AI Answer Generation", desc: "LLM synthesizes an accurate reply grounded in retrieved context." },
  { step: "05", title: "Output Validation", desc: "Output guardrails verify grounding, citations, and secret redaction." },
  { step: "06", title: "Final Answer", desc: "Customer receives a clear answer with clickable source citations." },
];

const BENEFITS = [
  {
    title: "Faster Customer Support",
    detail: "Resolve common policy, shipping, and account questions in seconds rather than hours.",
  },
  {
    title: "Reduced Repetitive Workload",
    detail: "Free human support specialists to focus on complex, high-empathy customer cases.",
  },
  {
    title: "Consistent Answers",
    detail: "Every reply aligns strictly with your latest approved knowledge-base documents.",
  },
  {
    title: "Improved Information Accuracy",
    detail: "Source citations and relevance thresholds prevent fabricated policies or guesswork.",
  },
  {
    title: "Secure AI Interactions",
    detail: "Role-based access control, CSRF protection, and layered guardrails built in from day one.",
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-slate-50">
      <PublicNavbar />

      {/* Hero Section */}
      <section className="relative overflow-hidden border-b border-slate-200 bg-white">
        <div className="mx-auto grid max-w-7xl grid-cols-1 items-center gap-12 px-4 py-16 sm:px-6 lg:grid-cols-12 lg:px-8 lg:py-24">
          <div className="lg:col-span-6">
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50/70 px-3.5 py-1 text-xs font-semibold text-navy-800">
              <Sparkles className="h-3.5 w-3.5 text-violet-600" />
              <span>Intelligent Support. Trusted Answers. Human When It Matters.</span>
            </div>
            <h1 className="mt-5 text-4xl font-extrabold tracking-tight text-navy-900 sm:text-5xl lg:leading-[1.12]">
              Smarter Customer Support{" "}
              <span className="bg-gradient-to-r from-blue-600 to-violet-600 bg-clip-text text-transparent">
                Powered by AI
              </span>
            </h1>
            <p className="mt-5 max-w-xl text-base leading-relaxed text-slate-600 sm:text-lg">
              Get accurate, document-based answers instantly. Our intelligent support assistant uses
              trusted company knowledge, advanced AI guardrails and seamless human escalation.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-4">
              <Link
                href="/register"
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-navy-800 to-blue-700 px-6 py-3.5 text-sm font-semibold text-white shadow-md transition hover:opacity-95"
              >
                <span>Get Started</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                href="/features"
                className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-6 py-3.5 text-sm font-semibold text-slate-700 shadow-xs transition hover:bg-slate-50"
              >
                <span>Explore Features</span>
              </Link>
            </div>
            <div className="mt-8 flex flex-wrap items-center gap-6 text-xs font-medium text-slate-500">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" /> Verified Document Citations
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" /> Prompt Injection Defense
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" /> One-Click Human Escalation
              </span>
            </div>
          </div>

          {/* Hero AI Chatbot Illustration */}
          <div className="lg:col-span-6">
            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 shadow-lg sm:p-6">
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
                <div className="flex items-center justify-between border-b border-slate-100 pb-3.5">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-navy-800 to-violet-600 text-white">
                      <Bot className="h-5 w-5" />
                    </div>
                    <div>
                      <p className="text-sm font-bold text-navy-900">SupportIQ Assistant</p>
                      <p className="text-xs text-emerald-600">● Guardrails &amp; RAG Active</p>
                    </div>
                  </div>
                  <span className="rounded-full bg-navy-50 px-2.5 py-1 text-[11px] font-semibold text-navy-800">
                    Verified KB
                  </span>
                </div>

                <div className="mt-4 space-y-3.5">
                  <div className="flex justify-end">
                    <div className="max-w-[82%] rounded-2xl rounded-tr-sm bg-navy-800 px-4 py-2.5 text-xs text-white sm:text-sm">
                      How can I request a refund and how long does it take?
                    </div>
                  </div>

                  <div className="flex justify-start">
                    <div className="max-w-[90%] rounded-2xl rounded-tl-sm border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-700 sm:text-sm">
                      <p className="leading-relaxed">
                        According to our refund policy, eligible customers can submit refund requests
                        through their account within 30 calendar days. Approved refunds are processed
                        within 5 to 7 business days.
                      </p>
                      <div className="mt-3 flex items-center justify-between rounded-lg border border-blue-200 bg-white px-3 py-2 text-xs">
                        <span className="font-semibold text-navy-800">
                          Source: Refund Policy.pdf
                        </span>
                        <span className="font-semibold text-blue-600">View Source</span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Features Section */}
      <section className="mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8">
        <div className="text-center">
          <p className="text-xs font-bold uppercase tracking-widest text-blue-700">Capabilities</p>
          <h2 className="mt-2 text-3xl font-bold tracking-tight text-navy-900 sm:text-4xl">
            Enterprise-Ready AI Customer Support
          </h2>
          <p className="mx-auto mt-3 max-w-2xl text-sm text-slate-600 sm:text-base">
            Every layer is engineered for accuracy, security, and accountability across your customer
            experience.
          </p>
        </div>

        <div className="mt-12 grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((feat) => {
            const Icon = feat.icon;
            return (
              <div
                key={feat.title}
                className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs transition hover:-translate-y-0.5 hover:shadow-md"
              >
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-navy-50 text-navy-800">
                  <Icon className="h-5 w-5" />
                </div>
                <h3 className="mt-4 text-lg font-bold text-navy-900">{feat.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{feat.description}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* How It Works Section */}
      <section id="how-it-works" className="border-y border-slate-200 bg-white py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="text-center">
            <p className="text-xs font-bold uppercase tracking-widest text-violet-600">
              Architecture
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-navy-900 sm:text-4xl">
              How SupportIQ Works
            </h2>
            <p className="mx-auto mt-3 max-w-2xl text-sm text-slate-600 sm:text-base">
              A transparent, guarded pipeline from customer question to cited answer.
            </p>
          </div>

          <div className="mt-12 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-6">
            {WORKFLOW_STEPS.map((item) => (
              <div
                key={item.step}
                className="relative flex flex-col rounded-2xl border border-slate-200 bg-slate-50/70 p-5"
              >
                <span className="inline-flex w-fit rounded-lg bg-navy-800 px-2.5 py-1 text-xs font-bold text-white">
                  {item.step}
                </span>
                <h3 className="mt-3 text-sm font-bold text-navy-900">{item.title}</h3>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Benefits Section */}
      <section className="mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 items-center gap-12 lg:grid-cols-12">
          <div className="lg:col-span-5">
            <p className="text-xs font-bold uppercase tracking-widest text-blue-700">Why SupportIQ</p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-navy-900">
              Built for Speed, Consistency, and Trust
            </h2>
            <p className="mt-4 text-sm leading-relaxed text-slate-600 sm:text-base">
              Deliver self-service resolution at scale without compromising security, brand accuracy,
              or human empathy when edge cases arise.
            </p>
            <Link
              href="/register"
              className="mt-6 inline-flex items-center gap-2 rounded-xl bg-navy-800 px-5 py-3 text-sm font-semibold text-white transition hover:bg-navy-700"
            >
              <Zap className="h-4 w-4" />
              <span>Start Using SupportIQ</span>
            </Link>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:col-span-7">
            {BENEFITS.map((b) => (
              <div
                key={b.title}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs"
              >
                <div className="flex items-center gap-2.5">
                  <CheckCircle2 className="h-5 w-5 shrink-0 text-blue-600" />
                  <h3 className="text-sm font-bold text-navy-900">{b.title}</h3>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-slate-600 sm:text-sm">{b.detail}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <PublicFooter />
    </div>
  );
}
