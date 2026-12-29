"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  FileText,
  Loader2,
  RefreshCw,
  Search,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { DashboardShell } from "@/components/DashboardShell";
import { ApiError, apiRequest, uploadWithProgress } from "@/services/api";
import type { KnowledgeDocument } from "@/types";

const ALLOWED_EXTS = [".pdf", ".txt", ".docx", ".csv", ".json"];
const MAX_SIZE_BYTES = 10 * 1024 * 1024;

export default function AdminDocumentsPage() {
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);

  // Upload state
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [docTitle, setDocTitle] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [dragActive, setDragActive] = useState(false);
  const [banner, setBanner] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Preview modal
  const [previewDoc, setPreviewDoc] = useState<KnowledgeDocument | null>(null);
  const [seedingSamples, setSeedingSamples] = useState(false);
  const [busyDocId, setBusyDocId] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const replaceInputRef = useRef<HTMLInputElement>(null);
  const [replaceTargetId, setReplaceTargetId] = useState<string | null>(null);

  const loadDocuments = useCallback(async (q?: string, fileType?: string, statusVal?: string) => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (q?.trim()) params.set("q", q.trim());
      if (fileType) params.set("file_type", fileType);
      if (statusVal) params.set("status_filter", statusVal);
      const qs = params.toString() ? `?${params.toString()}` : "";
      const data = await apiRequest<KnowledgeDocument[]>(`/api/documents${qs}`);
      setDocuments(data);
    } catch (err) {
      setBanner({
        type: "error",
        text: err instanceof ApiError ? err.message : "Failed to load documents.",
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDocuments(search, typeFilter, statusFilter);
  }, [loadDocuments, typeFilter, statusFilter]);

  function validateAndStageFile(file: File | undefined) {
    if (!file) return;
    const lower = file.name.toLowerCase();
    if (!ALLOWED_EXTS.some((ext) => lower.endsWith(ext))) {
      setBanner({
        type: "error",
        text: "Unsupported file format. Please select a PDF, TXT, DOCX, CSV, or JSON file.",
      });
      return;
    }
    if (file.size > MAX_SIZE_BYTES) {
      setBanner({ type: "error", text: "File exceeds maximum 10 MB size limit." });
      return;
    }
    setBanner(null);
    setSelectedFile(file);
    if (!docTitle) {
      setDocTitle(file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " "));
    }
  }

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedFile || uploading) return;
    setUploading(true);
    setUploadProgress(5);
    setBanner(null);

    const form = new FormData();
    form.append("file", selectedFile);
    if (docTitle.trim()) form.append("title", docTitle.trim());
    if (sourceUrl.trim()) form.append("source_url", sourceUrl.trim());

    try {
      const uploaded = await uploadWithProgress<KnowledgeDocument>("/api/documents/upload", form, {
        method: "POST",
        onProgress: (pct) => setUploadProgress(pct),
      });
      if (uploaded.processing_status === "indexed") {
        setBanner({
          type: "success",
          text: `Uploaded and indexed '${uploaded.title}' (${uploaded.chunk_count} chunks in ChromaDB).`,
        });
      } else {
        setBanner({
          type: "error",
          text: `Document '${uploaded.title}' uploaded with status '${uploaded.processing_status}': ${uploaded.error_message || "Indexing did not complete."}`,
        });
      }
      setSelectedFile(null);
      setDocTitle("");
      setSourceUrl("");
      if (fileInputRef.current) fileInputRef.current.value = "";
      await loadDocuments(search, typeFilter, statusFilter);
    } catch (err) {
      setBanner({
        type: "error",
        text: err instanceof ApiError ? err.message : "Document upload failed.",
      });
    } finally {
      setUploading(false);
      setTimeout(() => setUploadProgress(0), 600);
    }
  }

  async function handleSeedSamples() {
    setSeedingSamples(true);
    setBanner(null);
    try {
      const seeded = await apiRequest<KnowledgeDocument[]>("/api/documents/seed-samples", {
        method: "POST",
      });
      const failedCount = seeded.filter((d) => d.processing_status !== "indexed").length;
      if (failedCount === 0) {
        setBanner({
          type: "success",
          text: `Loaded and indexed ${seeded.length} official sample policy documents.`,
        });
      } else {
        const firstErr = seeded.find((d) => d.error_message)?.error_message || "Check LLM/embedding API configuration.";
        setBanner({
          type: "error",
          text: `Loaded ${seeded.length} sample documents, but ${failedCount} failed indexing: ${firstErr}`,
        });
      }
      await loadDocuments(search, typeFilter, statusFilter);
    } catch (err) {
      setBanner({
        type: "error",
        text: err instanceof ApiError ? err.message : "Failed to load sample documents.",
      });
    } finally {
      setSeedingSamples(false);
    }
  }

  async function handleReprocess(id: string) {
    if (busyDocId) return;
    setBusyDocId(id);
    setBanner(null);
    try {
      const updated = await apiRequest<KnowledgeDocument>(`/api/documents/${id}/reprocess`, {
        method: "POST",
      });
      if (updated.processing_status === "indexed") {
        setBanner({
          type: "success",
          text: `Reprocessed '${updated.title}' (v${updated.version}, ${updated.chunk_count} chunks).`,
        });
      } else {
        setBanner({
          type: "error",
          text: `Reprocessing '${updated.title}' failed: ${updated.error_message || "Indexing did not complete."}`,
        });
      }
      await loadDocuments(search, typeFilter, statusFilter);
    } catch (err) {
      setBanner({
        type: "error",
        text: err instanceof ApiError ? err.message : "Failed to reprocess document.",
      });
      await loadDocuments(search, typeFilter, statusFilter);
    } finally {
      setBusyDocId(null);
    }
  }

  async function handleDelete(id: string) {
    if (busyDocId) return;
    if (!window.confirm("Delete this document and all its vector embeddings?")) return;
    setBusyDocId(id);
    setBanner(null);
    try {
      await apiRequest(`/api/documents/${id}`, { method: "DELETE" });
      setBanner({ type: "success", text: "Document deleted from database and ChromaDB." });
      await loadDocuments(search, typeFilter, statusFilter);
    } catch (err) {
      setBanner({
        type: "error",
        text: err instanceof ApiError ? err.message : "Failed to delete document.",
      });
      await loadDocuments(search, typeFilter, statusFilter);
    } finally {
      setBusyDocId(null);
    }
  }

  async function handleReplaceFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !replaceTargetId) return;
    const form = new FormData();
    form.append("file", file);
    setUploadProgress(5);
    try {
      const updated = await uploadWithProgress<KnowledgeDocument>(
        `/api/documents/${replaceTargetId}/replace`,
        form,
        {
          method: "PUT",
          onProgress: (pct) => setUploadProgress(pct),
        }
      );
      if (updated.processing_status === "indexed") {
        setBanner({
          type: "success",
          text: `Replaced '${updated.title}' with v${updated.version} (${updated.chunk_count} chunks indexed).`,
        });
      } else {
        setBanner({
          type: "error",
          text: `Replaced '${updated.title}', but indexing status is '${updated.processing_status}': ${updated.error_message || "Indexing failed."}`,
        });
      }
      await loadDocuments(search);
    } catch (err) {
      setBanner({
        type: "error",
        text: err instanceof ApiError ? err.message : "Failed to replace document.",
      });
    } finally {
      setReplaceTargetId(null);
      e.target.value = "";
      setTimeout(() => setUploadProgress(0), 600);
    }
  }

  async function handleView(id: string) {
    try {
      const detail = await apiRequest<KnowledgeDocument>(`/api/documents/${id}`);
      setPreviewDoc(detail);
    } catch (err) {
      setBanner({
        type: "error",
        text: err instanceof ApiError ? err.message : "Unable to load document preview.",
      });
    }
  }

  const totalCount = documents.length;
  const indexedCount = documents.filter((d) => d.processing_status === "indexed").length;
  const processingCount = documents.filter((d) => d.processing_status === "processing").length;
  const failedCount = documents.filter((d) => d.processing_status === "failed").length;

  return (
    <ProtectedRoute requiredRole="admin">
      <DashboardShell
        mode="admin"
        title="Knowledge Base & Document Upload"
        subtitle="Upload, index, replace, and manage company support documents in ChromaDB"
      >
        <div className="space-y-6">
          {/* Status Cards */}
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs font-semibold uppercase text-slate-500">Total Documents</p>
              <p className="mt-2 text-2xl font-bold text-navy-900">{totalCount}</p>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs font-semibold uppercase text-emerald-700">Indexed</p>
              <p className="mt-2 text-2xl font-bold text-emerald-700">{indexedCount}</p>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs font-semibold uppercase text-amber-700">Processing</p>
              <p className="mt-2 text-2xl font-bold text-amber-700">{processingCount}</p>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs font-semibold uppercase text-rose-700">Failed</p>
              <p className="mt-2 text-2xl font-bold text-rose-700">{failedCount}</p>
            </div>
          </div>

          {banner && (
            <div
              className={`flex items-center gap-2 rounded-xl border px-4 py-3 text-sm ${
                banner.type === "success"
                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                  : "border-rose-200 bg-rose-50 text-rose-700"
              }`}
            >
              {banner.type === "success" ? (
                <CheckCircle2 className="h-4 w-4 shrink-0" />
              ) : (
                <AlertCircle className="h-4 w-4 shrink-0" />
              )}
              <span>{banner.text}</span>
            </div>
          )}

          {/* Upload Card */}
          <form
            onSubmit={handleUpload}
            className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-navy-900">Upload Knowledge Document</h2>
                <p className="mt-1 text-xs text-slate-500">
                  Supported formats: PDF, TXT, DOCX, CSV, JSON (max 10 MB). Duplicate content is automatically blocked.
                </p>
              </div>
              <button
                type="button"
                onClick={handleSeedSamples}
                disabled={seedingSamples}
                className="inline-flex items-center gap-2 rounded-xl border border-blue-200 bg-blue-50 px-3.5 py-2 text-xs font-semibold text-navy-800 hover:bg-blue-100 disabled:opacity-60"
              >
                {seedingSamples && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                <span>{seedingSamples ? "Seeding..." : "Load Sample Policies"}</span>
              </button>
            </div>

            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragActive(false);
                validateAndStageFile(e.dataTransfer.files?.[0]);
              }}
              onClick={() => fileInputRef.current?.click()}
              className={`mt-4 flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-8 text-center transition ${
                dragActive
                  ? "border-blue-600 bg-blue-50/50"
                  : "border-slate-300 bg-slate-50 hover:border-navy-700"
              }`}
            >
              <UploadCloud className="h-9 w-9 text-navy-700" />
              <p className="mt-3 text-sm font-semibold text-navy-900">
                {selectedFile
                  ? `Selected: ${selectedFile.name} (${(selectedFile.size / 1024).toFixed(1)} KB)`
                  : "Drag & drop a document here, or click to browse"}
              </p>
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.txt,.docx,.csv,.json"
                onChange={(e) => validateAndStageFile(e.target.files?.[0])}
                className="hidden"
              />
            </div>

            <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-slate-700">Document Title</label>
                <input
                  type="text"
                  value={docTitle}
                  onChange={(e) => setDocTitle(e.target.value)}
                  placeholder="e.g. Refund Policy 2026"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  Source URL (optional)
                </label>
                <input
                  type="url"
                  value={sourceUrl}
                  onChange={(e) => setSourceUrl(e.target.value)}
                  placeholder="https://help.company.com/refunds"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
                />
              </div>
            </div>

            {uploadProgress > 0 && (
              <div className="mt-4 space-y-1">
                <div className="flex justify-between text-[11px] font-medium text-slate-600">
                  <span>
                    {uploadProgress < 90
                      ? "Uploading file to backend..."
                      : uploadProgress < 100
                        ? "Extracting text & indexing chunks in ChromaDB..."
                        : "Indexing confirmed"}
                  </span>
                  <span>{uploadProgress}%</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
                  <div
                    className="h-full bg-blue-600 transition-all"
                    style={{ width: `${uploadProgress}%` }}
                  />
                </div>
              </div>
            )}

            <div className="mt-4 flex justify-end">
              <button
                type="submit"
                disabled={!selectedFile || uploading}
                className="inline-flex items-center gap-2 rounded-xl bg-navy-800 px-5 py-2.5 text-sm font-semibold text-white hover:bg-navy-700 disabled:opacity-50"
              >
                {uploading && <Loader2 className="h-4 w-4 animate-spin" />}
                <span>{uploading ? "Processing & Indexing..." : "Upload Dataset"}</span>
              </button>
            </div>
          </form>

          {/* Search & List */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-base font-bold text-navy-900">Uploaded Documents</h2>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  loadDocuments(search, typeFilter, statusFilter);
                }}
                className="flex flex-wrap gap-2"
              >
                <div className="relative">
                  <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                  <input
                    type="text"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search documents..."
                    className="rounded-xl border border-slate-300 py-2 pl-9 pr-3 text-xs"
                  />
                </div>
                <select
                  aria-label="Filter by file type"
                  value={typeFilter}
                  onChange={(e) => setTypeFilter(e.target.value)}
                  className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs text-slate-700"
                >
                  <option value="">All types</option>
                  <option value="pdf">PDF</option>
                  <option value="docx">DOCX</option>
                  <option value="txt">TXT</option>
                  <option value="csv">CSV</option>
                  <option value="json">JSON</option>
                </select>
                <select
                  aria-label="Filter by status"
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs text-slate-700"
                >
                  <option value="">All statuses</option>
                  <option value="indexed">Indexed</option>
                  <option value="processing">Processing</option>
                  <option value="failed">Failed</option>
                </select>
                <button
                  type="submit"
                  className="rounded-xl border border-slate-300 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  Filter
                </button>
              </form>
            </div>

            <input
              ref={replaceInputRef}
              type="file"
              accept=".pdf,.txt,.docx,.csv,.json"
              onChange={handleReplaceFileChange}
              className="hidden"
            />

            {loading ? (
              <div className="flex justify-center py-10">
                <Loader2 className="h-6 w-6 animate-spin text-navy-800" />
              </div>
            ) : documents.length === 0 ? (
              <p className="py-8 text-center text-sm text-slate-500">
                No documents match the current filter.
              </p>
            ) : (
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 text-slate-500">
                    <tr>
                      <th className="py-3 pr-4 font-semibold">Document Name</th>
                      <th className="py-3 pr-4 font-semibold">File Type</th>
                      <th className="py-3 pr-4 font-semibold">File Size</th>
                      <th className="py-3 pr-4 font-semibold">Uploaded At</th>
                      <th className="py-3 pr-4 font-semibold">Total Chunks</th>
                      <th className="py-3 pr-4 font-semibold">Status</th>
                      <th className="py-3 text-right font-semibold">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {documents.map((d) => (
                      <tr key={d.id}>
                        <td className="py-3 pr-4">
                          <div className="flex items-center gap-2">
                            <FileText className="h-4 w-4 text-blue-600" />
                            <div>
                              <p className="font-semibold text-navy-900">
                                {d.title} <span className="text-slate-400">v{d.version}</span>
                              </p>
                              <p className="text-[11px] text-slate-500">{d.filename}</p>
                            </div>
                          </div>
                        </td>
                        <td className="py-3 pr-4 font-semibold uppercase text-slate-700">
                          {d.file_type}
                        </td>
                        <td className="py-3 pr-4 text-slate-600">
                          {(d.file_size / 1024).toFixed(1)} KB
                        </td>
                        <td className="py-3 pr-4 text-slate-500">
                          {new Date(d.created_at).toLocaleString()}
                        </td>
                        <td className="py-3 pr-4 font-medium text-slate-700">{d.chunk_count}</td>
                        <td className="py-3 pr-4">
                          <span
                            className={`rounded-full px-2.5 py-0.5 font-semibold capitalize ${
                              d.processing_status === "indexed"
                                ? "bg-emerald-50 text-emerald-700"
                                : d.processing_status === "failed"
                                  ? "bg-rose-50 text-rose-700"
                                  : "bg-amber-50 text-amber-700"
                            }`}
                          >
                            {d.processing_status}
                          </span>
                          {d.error_message && (
                            <p className="mt-1 max-w-xs text-[11px] text-rose-600">{d.error_message}</p>
                          )}
                        </td>
                        <td className="py-3 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => handleView(d.id)}
                              disabled={busyDocId === d.id}
                              className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50 disabled:opacity-50"
                              title="View"
                            >
                              <Eye className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              disabled={busyDocId === d.id}
                              onClick={() => {
                                setReplaceTargetId(d.id);
                                replaceInputRef.current?.click();
                              }}
                              className="rounded-lg border border-slate-200 px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                            >
                              Replace
                            </button>
                            <button
                              type="button"
                              disabled={busyDocId === d.id}
                              onClick={() => handleReprocess(d.id)}
                              className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50 disabled:opacity-50"
                              title="Reprocess"
                            >
                              <RefreshCw className={`h-3.5 w-3.5 ${busyDocId === d.id ? "animate-spin" : ""}`} />
                            </button>
                            <button
                              type="button"
                              disabled={busyDocId === d.id}
                              onClick={() => handleDelete(d.id)}
                              className="rounded-lg border border-rose-200 p-1.5 text-rose-600 hover:bg-rose-50 disabled:opacity-50"
                              title="Delete"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        {previewDoc && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-4">
            <div className="max-h-[85vh] w-full max-w-2xl overflow-hidden rounded-2xl bg-white shadow-xl">
              <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
                <h3 className="text-lg font-bold text-navy-900">{previewDoc.title}</h3>
                <button
                  type="button"
                  onClick={() => setPreviewDoc(null)}
                  className="rounded-lg p-1 text-slate-500 hover:bg-slate-100"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
              <div className="max-h-[65vh] space-y-4 overflow-y-auto p-6">
                <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs sm:grid-cols-3">
                  <div>
                    <span className="font-semibold text-slate-500">Filename:</span>{" "}
                    <span className="text-slate-800">{previewDoc.filename}</span>
                  </div>
                  <div>
                    <span className="font-semibold text-slate-500">File Type:</span>{" "}
                    <span className="uppercase text-slate-800">{previewDoc.file_type}</span>
                  </div>
                  <div>
                    <span className="font-semibold text-slate-500">File Size:</span>{" "}
                    <span className="text-slate-800">{(previewDoc.file_size / 1024).toFixed(1)} KB</span>
                  </div>
                  <div>
                    <span className="font-semibold text-slate-500">Status:</span>{" "}
                    <span className="capitalize text-slate-800">{previewDoc.processing_status}</span>
                  </div>
                  <div>
                    <span className="font-semibold text-slate-500">Total Chunks:</span>{" "}
                    <span className="text-slate-800">{previewDoc.chunk_count}</span>
                  </div>
                  <div>
                    <span className="font-semibold text-slate-500">Version:</span>{" "}
                    <span className="text-slate-800">v{previewDoc.version}</span>
                  </div>
                </div>
                {previewDoc.error_message && (
                  <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                    {previewDoc.error_message}
                  </p>
                )}
                <pre className="whitespace-pre-wrap font-sans text-sm text-slate-700">
                  {previewDoc.preview_text || "No extracted text preview available."}
                </pre>
              </div>
            </div>
          </div>
        )}
      </DashboardShell>
    </ProtectedRoute>
  );
}
