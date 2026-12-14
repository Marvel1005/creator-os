"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import AuthGate from "@/components/AuthGate";
import {
  apiFetch,
  ApprovalItem,
  ApprovalDecision,
  QAReport,
  ScriptSummary,
  VideoRenderItem,
} from "@/lib/api";

function formatDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString();
}

function formatBytes(bytes: number | null): string {
  if (!bytes || bytes <= 0) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function DecisionBadge({ decision }: { decision: ApprovalItem["decision"] }) {
  const style: Record<string, string> = {
    pending: "bg-amber-950 text-amber-300 border border-amber-900",
    approved: "bg-emerald-950 text-emerald-300 border border-emerald-900",
    rejected: "bg-red-950 text-red-300 border border-red-900",
    changes_requested:
      "bg-orange-950 text-orange-300 border border-orange-900",
  };
  return (
    <span
      className={`rounded px-2 py-0.5 font-medium capitalize text-xs border ${style[decision]}`}
    >
      {decision.replace("_", " ")}
    </span>
  );
}

function ApprovalCard({
  item,
  onDecide,
  qaReport,
  loading,
}: {
  item: ApprovalItem;
  onDecide: (decision: ApprovalDecision, comments: string) => void;
  qaReport: QAReport | null;
  loading: boolean;
}) {
  const [comments, setComments] = useState("");
  const [deciding, setDeciding] = useState(false);

  const handleDecide = async (decision: ApprovalDecision) => {
    if (decision === "changes_requested" && !comments.trim()) {
      alert("Please add comments when requesting changes.");
      return;
    }
    setDeciding(true);
    try {
      await apiFetch(
        `/api/v1/video/approvals/${item.id}/decide?decision=${decision}&comments=${encodeURIComponent(
          comments
        )}`,
        { method: "POST" }
      );
      onDecide(decision, comments);
    } catch (err) {
      alert((err as Error).message);
    } finally {
      setDeciding(false);
    }
  };

  const overall = qaReport?.overall_status ?? "—";
  const failCount = qaReport?.fail_count ?? 0;
  const warningCount = qaReport?.warning_count ?? 0;
  const blocked = overall === "fail";

  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <DecisionBadge decision={item.decision} />
          <span className="font-semibold text-zinc-100 truncate max-w-[14rem]">
            {item.bound_render_id.slice(0, 8)}
          </span>
          <span className="text-zinc-400">
            {item.bound_script_version ? `v${item.bound_script_version}` : "—"}
          </span>
        </div>
        <div className="flex items-center gap-2">
          {blocked && (
            <span className="text-xs text-red-400">
              QA FAIL — approval blocked
            </span>
          )}
          {warningCount > 0 && overall === "warning" && (
            <span className="text-xs text-amber-400">
              {warningCount} warning(s)
            </span>
          )}
        </div>
      </div>

      <div className="mt-2 text-xs text-zinc-400">
        Created {formatDate(item.created_at)} · Render {item.bound_render_id.slice(
          0,
          8
        )}
      </div>

      {qaReport && (
        <div className="mt-2 p-2 rounded border border-zinc-800/50 bg-zinc-900/50 text-xs">
          <div className="flex items-center justify-between mb-1">
            <span className="font-medium">QA Report</span>
            <span
              className={`rounded px-1.5 py-0.5 text-[10px] ${
                overall === "pass"
                  ? "bg-emerald-900 text-emerald-300 border border-emerald-900"
                  : overall === "warning"
                  ? "bg-amber-900 text-amber-300 border border-amber-900"
                  : "bg-red-900 text-red-300 border border-red-900"
              }`}
            >
              {overall.toUpperCase()}
            </span>
          </div>
          <div className="text-zinc-400 text-[11px]">
            {qaReport.pass_count} passed ·
            {qaReport.warning_count} warnings ·
            {qaReport.fail_count} failed
          </div>
        </div>
      )}

      <div className="mt-2 space-y-2">
        <label className="text-[11px] text-zinc-500 block mb-1">
          Reviewer comments
        </label>
        <textarea
          value={comments}
          onChange={(e) => setComments(e.target.value)}
          placeholder="Add comments for the reviewer decision…"
          className="w-full rounded border border-zinc-700 bg-zinc-900 px-2 py-1.5 text-xs text-zinc-100 focus:border-zinc-500"
          rows={2}
        />
      </div>

      <div className="mt-2 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => handleDecide("approved")}
          disabled={
            deciding || blocked || item.decision !== "pending"
          }
          className={`px-3 py-1.5 text-sm font-medium rounded border ${
            deciding || blocked || item.decision !== "pending"
              ? "opacity-50 cursor-not-allowed"
              : "bg-zinc-100 text-zinc-900 hover:bg-zinc-200"
          }`}
        >
          {deciding ? "Approving…" : "Approve"}
        </button>
        <button
          type="button"
          onClick={() => handleDecide("rejected")}
          disabled={deciding || item.decision !== "pending"}
          className={`px-3 py-1.5 text-sm font-medium rounded border ${
            deciding || item.decision !== "pending"
              ? "opacity-50 cursor-not-allowed"
              : "bg-zinc-100 text-zinc-900 hover:bg-zinc-200"
          }`}
        >
          {deciding ? "Rejecting…" : "Reject"}
        </button>
        <button
          type="button"
          onClick={() => handleDecide("changes_requested")}
          disabled={deciding || item.decision !== "pending"}
          className={`px-3 py-1.5 text-sm font-medium rounded border ${
            deciding || item.decision !== "pending"
              ? "opacity-50 cursor-not-allowed"
              : "bg-zinc-100 text-zinc-900 hover:bg-zinc-200"
          }`}
        >
          Request Changes
        </button>
        {blocked && (
          <span className="text-xs text-red-400">
            QA FAIL — resolve failures first
          </span>
        )}
      </div>

      {item.comments && (
        <div className="mt-2 p-2 rounded border border-zinc-800/50 bg-zinc-900/50 text-xs">
          <span className="text-zinc-500">Comments:</span>{" "}
          <span className="text-zinc-300">{item.comments}</span>
        </div>
      )}

      <div className="mt-1 text-[11px] text-zinc-500">
        Reviewer: {item.reviewer_name ?? "—"} · Decided:{" "}
        {formatDate(item.decision_at)}
      </div>
    </div>
  );
}

export default function ApprovalCentrePage() {
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [qaReports, setQaReports] = useState<Record<string, QAReport>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [filter, setFilter] = useState<
    "all" | "pending" | "approved" | "rejected" | "changes_requested"
  >("all");
  const [decidingId, setDecidingId] = useState<string | null>(null);

  const fetchApprovals = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = filter === "all" ? "" : `?decision=${filter}`;
      const data = await apiFetch<ApprovalItem[]>(`/api/v1/video/approvals${params}`);
      setApprovals(data);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    fetchApprovals();
  }, [fetchApprovals]);

  const loadQa = async (renderId: string) => {
    try {
      const report = await apiFetch<QAReport>(
        `/api/v1/video/renders/${renderId}/qa`
      );
      setQaReports((prev) => ({ ...prev, [renderId]: report }));
    } catch {
      // QA report may not exist yet; skip silently.
    }
  };

  const handleDecide = async (
    approvalId: string,
    decision: ApprovalDecision,
    comments: string
  ) => {
    setDecidingId(approvalId);
    setError(null);
    try {
      await apiFetch(
        `/api/v1/video/approvals/${approvalId}/decide?decision=${decision}&comments=${encodeURIComponent(
          comments
        )}`,
        { method: "POST" }
      );
      setNotice(`Approval ${decision}.`);
      await fetchApprovals();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setDecidingId(null);
    }
  };

  const filtered = approvals.filter(
    (a) => filter === "all" || a.decision === filter
  );

  const pendingCount = approvals.filter((a) => a.decision === "pending").length;

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-6 py-10">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Approval Centre</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Human-in-the-loop review of rendered videos. Approve, reject, or
            request changes before publishing.
          </p>
        </div>
        <nav className="flex flex-wrap items-center gap-2 text-xs">
          <Link href="/" className="rounded border border-zinc-700 px-3 py-1.5 text-zinc-200 hover:border-zinc-500">
            Home
          </Link>
          <Link
            href="/ai/video"
            className="rounded border border-zinc-700 px-3 py-1.5 text-zinc-200 hover:border-zinc-500"
          >
            Video Studio
          </Link>
        </nav>
      </header>

      {error && (
        <div role="alert" className="rounded-lg border border-red-900 bg-red-950/30 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}
      {notice && (
        <div role="status" className="rounded-lg border border-emerald-900 bg-emerald-950/30 px-4 py-3 text-sm text-emerald-300">
          {notice}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6">
        {/* Summary cards */}
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
          <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
            <div className="text-xs text-zinc-500">Total Approvals</div>
            <div className="text-xl font-semibold text-zinc-100">
              {approvals.length}
            </div>
          </div>
          <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
            <div className="text-xs text-zinc-500">Pending Review</div>
            <div className="text-xl font-semibold text-amber-400">
              {pendingCount}
            </div>
          </div>
          <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
            <div className="text-xs text-zinc-500">Approved</div>
            <div className="text-xl font-semibold text-emerald-400">
              {approvals.filter((a) => a.decision === "approved").length}
            </div>
          </div>
          <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
            <div className="text-xs text-zinc-500">Rejected / Changes</div>
            <div className="text-xl font-semibold text-red-400">
              {approvals.filter(
                (a) =>
                  a.decision === "rejected" ||
                  a.decision === "changes_requested"
              ).length}
            </div>
          </div>
        </div>

        {/* Filters */}
        <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-zinc-400">Filter by decision:</span>
            {["all", "pending", "approved", "rejected", "changes_requested"].map(
              (f) => (
                <button
                  key={f}
                  onClick={() => setFilter(f as ApprovalItem["decision"])}
                  className={`rounded px-2 py-1 text-xs border ${
                    filter === f
                      ? "bg-zinc-800 text-zinc-100 border-zinc-500"
                      : "bg-zinc-900 text-zinc-500 border-zinc-700 hover:border-zinc-500"
                  }`}
                >
                  {f.replace("_", " ")}
                </button>
              )
            )}
          </div>
        </div>

        {/* Approval cards */}
        {loading ? (
          <p className="text-xs text-zinc-400">Loading approvals…</p>
        ) : filtered.length === 0 ? (
          <p className="text-xs text-zinc-400">
            No approvals{filter !== "all" ? ` with decision "${filter}"` : ""}.
          </p>
        ) : (
          <div className="space-y-3">
            {filtered.map((item) => {
              const report = qaReports[item.render_id];
              return (
                <ApprovalCard
                  key={item.id}
                  item={item}
                  qaReport={report ?? null}
                  loading={decidingId === item.id}
                  onDecide={(decision, comments) =>
                    handleDecide(item.id, decision, comments)}
                />
              );
            })}
          </div>
        )}
      </div>
    </main>
  );
}
