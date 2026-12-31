"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Loader2, MessageSquareHeart, Star } from "lucide-react";
import { ApiError, apiRequest } from "@/services/api";
import type { ConversationDetail } from "@/types";

const RATING_LABELS: Record<number, string> = {
  1: "Poor",
  2: "Fair",
  3: "Good",
  4: "Very Good",
  5: "Excellent",
};

interface ConversationFeedbackCardProps {
  conversationId: string;
  initialRating?: number | null;
  initialComment?: string | null;
  initialSubmittedAt?: string | null;
  conversationStatus?: string;
  closeOnSubmit?: boolean;
  onSubmitted?: (updated: ConversationDetail) => void;
}

export function ConversationFeedbackCard({
  conversationId,
  initialRating = null,
  initialComment = null,
  initialSubmittedAt = null,
  conversationStatus = "active",
  closeOnSubmit = true,
  onSubmitted,
}: ConversationFeedbackCardProps) {
  const [rating, setRating] = useState<number>(initialRating || 0);
  const [hovered, setHovered] = useState<number>(0);
  const [comment, setComment] = useState<string>(initialComment || "");
  const [editing, setEditing] = useState<boolean>(!initialRating);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedAt, setSavedAt] = useState<string | null>(initialSubmittedAt || null);

  useEffect(() => {
    setRating(initialRating || 0);
    setComment(initialComment || "");
    setSavedAt(initialSubmittedAt || null);
    setEditing(!initialRating);
    setError(null);
  }, [conversationId, initialRating, initialComment, initialSubmittedAt]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (rating < 1 || rating > 5) {
      setError("Please select a star rating from 1 to 5.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const updated = await apiRequest<ConversationDetail>(
        `/api/conversations/${conversationId}/feedback`,
        {
          method: "POST",
          body: JSON.stringify({
            rating,
            feedback_comment: comment.trim() || null,
            close_conversation: closeOnSubmit,
          }),
        }
      );
      setRating(updated.rating || rating);
      setComment(updated.feedback_comment || "");
      setSavedAt(updated.feedback_submitted_at || new Date().toISOString());
      setEditing(false);
      onSubmitted?.(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save your feedback.");
    } finally {
      setSubmitting(false);
    }
  }

  const displayStar = hovered || rating;

  return (
    <div className="flex flex-col rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
      <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
        <div className="flex items-center gap-2">
          <MessageSquareHeart className="h-4 w-4 text-blue-600" />
          <h3 className="text-sm font-bold text-navy-900">Conversation Feedback</h3>
        </div>
        {conversationStatus === "closed" && (
          <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold uppercase text-emerald-700">
            Completed
          </span>
        )}
      </div>

      {!editing && rating > 0 ? (
        <div className="mt-3 space-y-3">
          <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>Thank you for rating this conversation!</span>
          </div>

          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Your Rating
            </p>
            <div className="mt-1 flex items-center gap-1">
              {[1, 2, 3, 4, 5].map((star) => (
                <Star
                  key={star}
                  className={`h-4 w-4 ${
                    star <= rating
                      ? "fill-amber-400 text-amber-400"
                      : "text-slate-300"
                  }`}
                />
              ))}
              <span className="ml-1.5 text-xs font-semibold text-navy-900">
                {rating}/5 • {RATING_LABELS[rating]}
              </span>
            </div>
          </div>

          {comment && (
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                Your Feedback
              </p>
              <p className="mt-1 rounded-xl bg-slate-50 p-3 text-xs text-slate-700 whitespace-pre-wrap">
                {comment}
              </p>
            </div>
          )}

          {savedAt && (
            <p className="text-[11px] text-slate-400">
              Submitted {new Date(savedAt).toLocaleString()}
            </p>
          )}

          <button
            type="button"
            onClick={() => setEditing(true)}
            className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold text-navy-800 hover:bg-slate-50"
          >
            Update Feedback
          </button>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="mt-3 space-y-3.5">
          <p className="text-xs text-slate-600">
            Once your conversation is done, rate how helpful SupportIQ was and share feedback.
          </p>

          <div>
            <label className="block text-xs font-semibold text-slate-700">
              Rate this conversation
            </label>
            <div className="mt-1.5 flex items-center gap-1">
              {[1, 2, 3, 4, 5].map((star) => (
                <button
                  key={star}
                  type="button"
                  aria-label={`Rate ${star} out of 5 stars`}
                  onMouseEnter={() => setHovered(star)}
                  onMouseLeave={() => setHovered(0)}
                  onClick={() => setRating(star)}
                  className="rounded-lg p-1 transition hover:bg-amber-50"
                >
                  <Star
                    className={`h-6 w-6 transition ${
                      star <= displayStar
                        ? "fill-amber-400 text-amber-400"
                        : "text-slate-300"
                    }`}
                  />
                </button>
              ))}
            </div>
            {displayStar > 0 && (
              <p className="mt-1 text-xs font-medium text-amber-700">
                {displayStar} / 5 — {RATING_LABELS[displayStar]}
              </p>
            )}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700">
              Feedback comment <span className="font-normal text-slate-400">(optional)</span>
            </label>
            <textarea
              rows={3}
              maxLength={1500}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder="Was your issue resolved? Tell us what went well or what we can improve..."
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs text-slate-800 focus:border-navy-700 focus:outline-none"
            />
          </div>

          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
              {error}
            </div>
          )}

          <div className="flex flex-col gap-2">
            <button
              type="submit"
              disabled={submitting || rating < 1}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-navy-800 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-navy-700 disabled:opacity-50"
            >
              {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              <span>
                {submitting
                  ? "Saving Feedback..."
                  : closeOnSubmit
                    ? "Submit Feedback & End Chat"
                    : "Submit Feedback"}
              </span>
            </button>
            {savedAt && (
              <button
                type="button"
                onClick={() => setEditing(false)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs font-medium text-slate-600 hover:bg-slate-50"
              >
                Cancel
              </button>
            )}
          </div>
        </form>
      )}
    </div>
  );
}
