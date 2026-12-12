"use client";

import type { ResearchBundle } from "@/lib/api";

export default function ResearchInspector({ bundle }: { bundle: ResearchBundle }) {
  return (
    <div className="space-y-3 rounded-lg border border-zinc-800 p-4 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-medium text-zinc-100">{bundle.topic.title}</h3>
        <span className="rounded border border-zinc-700 px-2 py-0.5 text-xs text-zinc-300">
          Confidence: {bundle.report.research_confidence || "unknown"} · Status: {bundle.report.status}
        </span>
      </div>
      {bundle.report.topic_overview && (
        <p className="text-xs text-zinc-300">{bundle.report.topic_overview}</p>
      )}
      {bundle.report.coverage_limitation && (
        <p className="text-xs text-amber-400">{bundle.report.coverage_limitation}</p>
      )}
      {bundle.report.key_findings.length > 0 && (
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-zinc-500">Key findings</p>
          <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-zinc-300">
            {bundle.report.key_findings.map((finding, idx) => (
              <li key={idx}>{finding}</li>
            ))}
          </ul>
        </div>
      )}
      <div className="grid gap-3 md:grid-cols-2">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-emerald-400">
            Supported claims ({bundle.supported_claims.length})
          </p>
          <ul className="mt-1 space-y-1 text-xs text-zinc-300">
            {bundle.supported_claims.map((c) => (
              <li key={c.id} className="rounded border border-zinc-800 p-2">
                <span className="text-zinc-500">[{c.id.slice(0, 8)}]</span> {c.claim_text}
              </li>
            ))}
            {bundle.supported_claims.length === 0 && (
              <li className="text-zinc-500">No supported claims extracted.</li>
            )}
          </ul>
        </div>
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-amber-400">
            Unsupported / conflicting ({bundle.other_claims.length})
          </p>
          <ul className="mt-1 space-y-1 text-xs text-zinc-300">
            {bundle.other_claims.map((c) => (
              <li key={c.id} className="rounded border border-zinc-800 p-2">
                <span className="text-amber-400">[{c.claim_type}]</span> {c.claim_text}
              </li>
            ))}
            {bundle.other_claims.length === 0 && (
              <li className="text-zinc-500">None flagged.</li>
            )}
          </ul>
        </div>
      </div>
      <div>
        <p className="text-xs font-medium uppercase tracking-wide text-zinc-500">
          Sources ({bundle.sources.length})
        </p>
        <ul className="mt-1 space-y-1 text-xs text-zinc-400">
          {bundle.sources.map((s) => (
            <li key={s.id} className="truncate">
              [{s.id.slice(0, 8)}] {s.title || "Untitled"} — {s.url}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
