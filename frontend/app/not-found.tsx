import React from "react";
import Link from "next/link";
import { PublicNavbar } from "@/components/PublicNavbar";
import { PublicFooter } from "@/components/PublicFooter";

export default function NotFoundPage() {
  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <PublicNavbar />
      <main className="mx-auto flex max-w-lg flex-1 flex-col items-center justify-center px-4 py-20 text-center">
        <span className="rounded-full bg-navy-50 px-3 py-1 text-xs font-bold text-navy-800">
          404
        </span>
        <h1 className="mt-4 text-3xl font-bold text-navy-900">Page Not Found</h1>
        <p className="mt-2 text-sm text-slate-600">
          The page you are looking for does not exist or has been moved.
        </p>
        <Link
          href="/"
          className="mt-6 rounded-xl bg-navy-800 px-5 py-2.5 text-sm font-semibold text-white hover:bg-navy-700"
        >
          Back to Home
        </Link>
      </main>
      <PublicFooter />
    </div>
  );
}
