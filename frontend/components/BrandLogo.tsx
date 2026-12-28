import React from "react";
import Link from "next/link";

export function BrandLogo({
  href = "/",
  size = "md",
}: {
  href?: string;
  size?: "sm" | "md" | "lg";
}) {
  const iconDim = size === "sm" ? "h-8 w-8" : size === "lg" ? "h-11 w-11" : "h-9 w-9";
  const textClass = size === "sm" ? "text-lg" : size === "lg" ? "text-2xl" : "text-xl";

  return (
    <Link href={href} className="inline-flex items-center gap-2.5 group">
      <div
        className={`${iconDim} flex items-center justify-center rounded-xl bg-gradient-to-br from-navy-800 via-blue-700 to-violet-600 shadow-sm ring-1 ring-navy-900/10`}
      >
        <svg
          viewBox="0 0 32 32"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          className="h-5 w-5 text-white"
          aria-hidden="true"
        >
          {/* Chat bubble */}
          <path
            d="M6 7.5C6 6.12 7.12 5 8.5 5H23.5C24.88 5 26 6.12 26 7.5V19.5C26 20.88 24.88 22 23.5 22H13L7.5 26.5V22H8.5C7.12 22 6 20.88 6 19.5V7.5Z"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinejoin="round"
          />
          {/* AI spark node */}
          <path
            d="M16 9.5L17.3 12.2L20 13.5L17.3 14.8L16 17.5L14.7 14.8L12 13.5L14.7 12.2L16 9.5Z"
            fill="currentColor"
          />
        </svg>
      </div>
      <div className="flex flex-col leading-none">
        <span className={`${textClass} font-bold tracking-tight text-navy-900`}>
          Support<span className="bg-gradient-to-r from-blue-600 to-violet-600 bg-clip-text text-transparent">IQ</span>
        </span>
      </div>
    </Link>
  );
}
