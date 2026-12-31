"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ArrowLeft,
  Bot,
  ExternalLink,
  FileText,
  Loader2,
  MessageSquare,
  ShieldAlert,
  User as UserIcon,
  X,
} from "lucide-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { DashboardShell } from "@/components/DashboardShell";
import { ConversationFeedbackCard } from "@/components/ConversationFeedbackCard";
import { ApiError, apiRequest, downloadAuthenticatedFile } from "@/services/api";
import type { Citation, ConversationDetail, KnowledgeDocument } from "@/types";

export default function ConversationDetailPage() {
  const params = useParams<{ id: string }>();
  const conversationId = params?.id;

  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sourceModalDoc, setSourceModalDoc] = useState<KnowledgeDocument | null>(null);
  const [loadingSource, setLoadingSource] = useState(false);

  useEffect(() => {
    if (!conversationId) return;
    let active = true;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await apiRequest<ConversationDetail>(`/api/conversations/${conversationId}`);
        if (active) setDetail(res);
      } catch (err) {
        if (active) {
          setError(err instanceof ApiError ? err.message : "Failed to load conversation.");
        }
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [conversationId]);

  async function handleViewSource(citation: Citation) {
    setLoadingSource(true);
    setError(null);
    try {
      const doc = await apiRequest<KnowledgeDocument>(`/api/documents/${citation.document_id}`);
      setSourceModalDoc(doc);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to load source document.");
    } finally {
      setLoadingSource(false);
    }
  }

  return (
    <ProtectedRoute requiredRole="customer">
      <DashboardShell
        mode="customer"
        title={detail?.title || "Conversation Details"}
        subtitle="Full persisted conversation transcript and verified source citations"
      >
        <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Link
              href="/conversations"
              className="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-600 hover:text-navy-900"
            >
              <ArrowLeft className="h-4 w-4" />
              <span>Back to My Conversations</span>
            </Link>
            {detail && (
              <Link
                href={`/chat?id=${detail.id}`}
                className="inline-flex items-center gap-2 rounded-xl bg-navy-800 px-4 py-2 text-sm font-semibold text-white hover:bg-navy-700"
              >
                <MessageSquare className="h-4 w-4" />
                <span>Continue in AI Chat</span>
              </Link>
            )}
          </div>

          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
              {error}
            </div>
          )}

          {loading ? (
            <div className="flex justify-center py-16">
              <Loader2 className="h-7 w-7 animate-spin text-navy-800" />
            </div>
          ) : detail ? (
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
              <div className="mb-5 flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-4">
                <div>
                  <h2 className="text-lg font-bold text-navy-900">{detail.title}</h2>
                  <p className="text-xs text-slate-500">
                    Started {new Date(detail.created_at).toLocaleString()} • Last updated{" "}
                    {new Date(detail.updated_at).toLocaleString()}
                  </p>
                </div>
                <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold capitalize text-slate-700">
                  {detail.status}
                </span>
              </div>

              <div className="space-y-4">
                {detail.messages.map((msg) => {
                  const isUser = msg.sender === "user";
                  const isBlocked =
                    msg.guardrail_status === "blocked_input" ||
                    msg.guardrail_status === "blocked_output" ||
                    msg.guardrail_status === "off_topic";
                  return (
                    <div
                      key={msg.id}
                      className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}
                    >
                      {!isUser && (
                        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-navy-800 text-white">
                          <Bot className="h-4 w-4" />
                        </div>
                      )}
                      <div
                        className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                          isUser
                            ? "rounded-tr-sm bg-navy-800 text-white"
                            : isBlocked
                              ? "rounded-tl-sm border border-amber-200 bg-amber-50 text-amber-950"
                              : "rounded-tl-sm border border-slate-200 bg-slate-50 text-slate-800"
                        }`}
                      >
                        {isBlocked && (
                          <div className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-amber-800">
                            <ShieldAlert className="h-3.5 w-3.5" />
                            <span>Guardrail Notice</span>
                          </div>
                        )}
                        <p className="whitespace-pre-wrap">{msg.content}</p>
                        {!isUser && msg.citations && msg.citations.length > 0 && (
                          <div className="mt-3 space-y-2 border-t border-slate-200/80 pt-3">
                            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                              Source Citations
                            </p>
                            {msg.citations.map((cit, idx) => (
                              <div
                                key={`${cit.document_id}-${idx}`}
                                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-blue-200 bg-white px-3 py-2 text-xs"
                              >
                                <div className="flex items-center gap-2">
                                  <FileText className="h-4 w-4 text-blue-600" />
                                  <div>
                                    <p className="font-semibold text-navy-900">{cit.title}</p>
                                    <p className="text-[11px] text-slate-500">
                                      {cit.section_heading ? `${cit.section_heading} ` : ""}
                                      {cit.page_number ? `• Page ${cit.page_number}` : ""}
                                    </p>
                                  </div>
                                </div>
                                <button
                                  type="button"
                                  onClick={() => handleViewSource(cit)}
                                  className="rounded-lg bg-navy-50 px-2.5 py-1 text-xs font-semibold text-navy-800 hover:bg-navy-100"
                                >
                                  View Source
                                </button>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                      {isUser && (
                        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-slate-200 text-slate-700">
                          <UserIcon className="h-4 w-4" />
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          ) : null}

          {detail && (
            <ConversationFeedbackCard
              conversationId={detail.id}
              initialRating={detail.rating}
              initialComment={detail.feedback_comment}
              initialSubmittedAt={detail.feedback_submitted_at}
              conversationStatus={detail.status}
              closeOnSubmit={true}
              onSubmitted={(updated) => setDetail(updated)}
            />
          )}
        </div>

        {(sourceModalDoc || loadingSource) && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4">
            <div className="max-h-[85vh] w-full max-w-2xl overflow-hidden rounded-2xl bg-white shadow-xl">
              <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
                <div>
                  <h3 className="text-lg font-bold text-navy-900">
                    {sourceModalDoc?.title || "Loading Source..."}
                  </h3>
                  {sourceModalDoc && (
                    <p className="text-xs text-slate-500">
                      {sourceModalDoc.filename} • v{sourceModalDoc.version}
                    </p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => setSourceModalDoc(null)}
                  className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
              <div className="max-h-[60vh] overflow-y-auto p-6">
                {loadingSource ? (
                  <div className="flex justify-center py-8">
                    <Loader2 className="h-6 w-6 animate-spin text-navy-800" />
                  </div>
                ) : (
                  <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-700">
                    {sourceModalDoc?.preview_text || "No preview text available."}
                  </pre>
                )}
              </div>
              {sourceModalDoc && (
                <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-6 py-3.5">
                  {sourceModalDoc.source_url ? (
                    <a
                      href={sourceModalDoc.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 text-xs font-semibold text-blue-700 hover:underline"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                      <span>Open Official Article</span>
                    </a>
                  ) : (
                    <span />
                  )}
                  <button
                    type="button"
                    onClick={() =>
                      downloadAuthenticatedFile(
                        `/api/documents/${sourceModalDoc.id}/download`,
                        sourceModalDoc.filename
                      ).catch((err) =>
                        setError(err instanceof ApiError ? err.message : "Download failed.")
                      )
                    }
                    className="rounded-lg bg-navy-800 px-3.5 py-2 text-xs font-semibold text-white hover:bg-navy-700"
                  >
                    Download Original File
                  </button>
                </div>
              )}
            </div>
          </div>
        )}
      </DashboardShell>
    </ProtectedRoute>
  );
}
