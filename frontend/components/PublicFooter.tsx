import React from "react";
import Link from "next/link";
import { BrandLogo } from "./BrandLogo";

export function PublicFooter() {
  return (
    <footer className="border-t border-slate-200 bg-white">
      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 gap-8 md:grid-cols-4">
          <div className="col-span-1 md:col-span-2">
            <BrandLogo />
            <p className="mt-3 max-w-md text-sm leading-relaxed text-slate-600">
              Intelligent Support. Trusted Answers. Human When It Matters. Built with
              verified knowledge retrieval, layered AI guardrails, and seamless agent escalation.
            </p>
          </div>
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Platform
            </h3>
            <ul className="mt-3 space-y-2.5 text-sm text-slate-600">
              <li>
                <Link href="/about" className="hover:text-navy-800">
                  About SupportIQ
                </Link>
              </li>
              <li>
                <Link href="/features" className="hover:text-navy-800">
                  Features
                </Link>
              </li>
              <li>
                <Link href="/contact" className="hover:text-navy-800">
                  Contact
                </Link>
              </li>
            </ul>
          </div>
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Account &amp; Legal
            </h3>
            <ul className="mt-3 space-y-2.5 text-sm text-slate-600">
              <li>
                <Link href="/login" className="hover:text-navy-800">
                  Login
                </Link>
              </li>
              <li>
                <Link href="/register" className="hover:text-navy-800">
                  Register
                </Link>
              </li>
              <li>
                <Link href="/privacy" className="hover:text-navy-800">
                  Privacy Policy
                </Link>
              </li>
              <li>
                <Link href="/terms" className="hover:text-navy-800">
                  Terms and Conditions
                </Link>
              </li>
            </ul>
          </div>
        </div>
        <div className="mt-10 border-t border-slate-100 pt-6 text-xs text-slate-500">
          &copy; {new Date().getFullYear()} SupportIQ. All rights reserved.
        </div>
      </div>
    </footer>
  );
}
