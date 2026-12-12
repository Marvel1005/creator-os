"use client";

import type { ResearchBundle } from "@/lib/api";

const CONFIDENCE_STYLES: Record<string, string> = {
  high: "border-emerald-800 bg-emerald-950/30 text-emerald-300",
  medium: "border-amber-800 bg-amber-950/30 text-amber-300",
  low: "border-red-800 bg-red-950/30 text-red-300",
};

export default function ResearchInspector({ bundle }: { bundle: ResearchBundle }) {
  const confidence = (bundle.report.research_confidence || "unknown").toLowerCase();
  const confidenceBadge =
    CONFIDENCE_STYLES[confidence] || "border-zinc-700 bg-zinc-900 text-zinc-300";

  return (
    <div className="space-y-4 rounded-lg border border-zinc-800 p-4 text-sm">
      <div className="space-y-2">
        <h3 className="break-words text-base font-medium text-zinc-100">
          {bundle.topic.title}
        </h3>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="rounded border border-zinc-700 bg-zinc-900 px-2 py-0.5 text-zinc-300">
            Research status: {bundle.report.status}
          </span>
          <span className={`rounded border px-2 py-0.5 ${confidenceBadge}`}>
            Confidence: {bundle.report.research_confidence || "unknown"}
          </span>
          <span className="rounded border border-zinc-700 bg-zinc-900 px-2 py-0.5 text-zinc-300">
            Coverage: {bundle.sources.length} sources · {bundle.supported_claims.length} supported claims
          </span>
        </div>
      </div>

      {bundle.report.topic_overview && (
        <p className="text-xs leading-relaxed text-zinc-300">{bundle.report.topic_overview}</p>
      )}

      {bundle.report.coverage_limitation && (
        <div className="rounded border border-amber-900/70 bg-amber-950/20 px-3 py-2 text-xs text-amber-300">
          <span className="font-medium">Coverage note:</span> {bundle.report.coverage_limitation}
        </div>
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
        <div className="space-y-1.5">
          <p className="text-xs font-medium uppercase tracking-wide text-emerald-400">
            Supported claims ({bundle.supported_claims.length})
          </p>
          <ul className="space-y-1.5 text-xs text-zinc-300">
            {bundle.supported_claims.map((c) => (
              <li key={c.id} className="rounded border border-emerald-950 bg-zinc-950/60 p-2">
                <span className="font-mono text-[11px] text-emerald-400">[{c.id.slice(0, 8)}]</span>{" "}
                <span>{c.claim_text}</span>
              </li>
            ))}
            {bundle.supported_claims.length === 0 && (
              <li className="rounded border border-zinc-800 p-2 text-zinc-500">
                No supported claims extracted.
              </li>
            )}
          </ul>
        </div>

        <div className="space-y-1.5">
          <p className="text-xs font-medium uppercase tracking-wide text-amber-400">
            Unsupported / conflicting ({bundle.other_claims.length})
          </p>
          <ul className="space-y-1.5 text-xs text-zinc-300">
            {bundle.other_claims.map((c) => (
              <li key={c.id} className="rounded border border-amber-950 bg-zinc-950/60 p-2">
                <span className="font-mono text-[11px] text-amber-400">[{c.claim_type}]</span>{" "}
                <span>{c.claim_text}</span>
              </li>
            ))}
            {bundle.other_claims.length === 0 && (
              <li className="rounded border border-zinc-800 p-2 text-zinc-500">
                No unsupported or conflicting claims flagged.
              </li>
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
            <li key={s.id} className="break-words">
              <span className="font-mono text-[11px] text-zinc-500">[{s.id.slice(0, 8)}]</span>{" "}
              <span className="text-zinc-200">{s.title || "Untitled source"}</span>{" "}
              <span className="text-zinc-500">—</span>{" "}
              <a
                href={s.url}
                target="_blank"
                rel="noopener noreferrer"
                className="break-all text-sky-400 underline hover:text-sky-300"
              >
                {s.url}
              </a>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
