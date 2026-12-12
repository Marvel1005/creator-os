"use client";

import type { ScriptVersionItem, VersionCompareResult } from "@/lib/api";

type Props = {
  versions: ScriptVersionItem[];
  currentVersion: number;
  compareResult?: VersionCompareResult;
  busy: boolean;
  onRestore: (versionNumber: number) => void;
  onCompare: (fromVersion: number, toVersion: number) => void;
};

export default function VersionHistoryPanel({
  versions,
  currentVersion,
  compareResult,
  busy,
  onRestore,
  onCompare,
}: Props) {
  return (
    <div className="space-y-4">
      {versions.map((v, idx) => {
        const prev = versions[idx + 1];
        return (
          <div key={v.id} className="rounded-lg border border-zinc-800 p-4 text-sm space-y-1">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-medium">
                Version {v.version_number} {v.version_number === currentVersion ? "(current)" : ""}
              </span>
              <span className="text-xs text-zinc-400">
                {v.edit_source}
                {v.restored_from_version ? ` (restored from v${v.restored_from_version})` : ""}
              </span>
            </div>
            <p className="text-xs text-zinc-300">{v.change_summary || "Snapshot"}</p>
            <p className="text-xs text-zinc-500">
              Changed sections: {v.changed_section_ids.length ? v.changed_section_ids.join(", ") : "none"}
            </p>
            <div className="flex gap-3 pt-1">
              {prev && (
                <button
                  disabled={busy}
                  onClick={() => onCompare(prev.version_number, v.version_number)}
                  className="text-xs text-sky-400 underline"
                >
                  Compare with v{prev.version_number}
                </button>
              )}
              <button
                disabled={busy}
                onClick={() => onRestore(v.version_number)}
                className="text-xs text-emerald-400 underline"
              >
                Restore as new version
              </button>
            </div>
          </div>
        );
      })}
      {versions.length === 0 && (
        <p className="text-sm text-zinc-500">No saved versions yet.</p>
      )}
      {compareResult && (
        <div className="rounded-lg border border-zinc-800 p-4 text-xs space-y-2">
          <p className="font-medium text-zinc-200">
            Diff v{compareResult.from_version} → v{compareResult.to_version}
          </p>
          {compareResult.title_changed && (
            <p className="text-amber-300">
              Title: &ldquo;{compareResult.from_title}&rdquo; → &ldquo;{compareResult.to_title}&rdquo;
            </p>
          )}
          {compareResult.section_diffs.map((d, i) => (
            <p key={i} className="text-zinc-300">
              [{d.change}] section {d.section_id}
            </p>
          ))}
          {compareResult.section_diffs.length === 0 && !compareResult.title_changed && (
            <p className="text-zinc-500">No section differences.</p>
          )}
        </div>
      )}
    </div>
  );
}
