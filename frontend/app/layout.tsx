import type { Metadata } from "next";
import "./globals.css";
import { AuthProvider } from "@/hooks/useAuth";

export const metadata: Metadata = {
  title: "SupportIQ — Intelligent Support. Trusted Answers. Human When It Matters.",
  description:
    "AI-powered customer support platform with RAG-based knowledge retrieval, layered safety guardrails, and seamless human agent escalation.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50 font-sans text-slate-900 antialiased">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
