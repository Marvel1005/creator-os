"use client";

import { useEffect, useState } from "react";
import type { ScriptDetail, ScriptSection } from "@/lib/api";

type Props = {
  script: ScriptDetail;
  busy: boolean;
  onUpdateTitle: (title: string) => void;
  onSaveSection: (sectionId: string, patch: Partial<ScriptSection>) => void;
  onRegenSection: (sectionId: string, action: string, instructions: string) => void;
  onReorderSections: (orderedIds: string[]) => void;
  onSaveVersion: (summary: string) => void;
};

const ACTIONS = [
  { value: "regenerate", label: "Regenerate section" },
  { value: "change_tone", label: "Rewrite with script tone" },
  { value: "shorten", label: "Shorten section" },
  { value: "expand", label: "Expand section" },
  { value: "improve_transition", label: "Improve transition" },
  { value: "rewrite_cta", label: "Rewrite CTA" },
];

export default function ScriptEditor({
  script,
  busy,
  onUpdateTitle,
  onSaveSection,
  onRegenSection,
  onReorderSections,
  onSaveVersion,
}: Props) {
  const [titleDraft, setTitleDraft] = useState(script.title);
  const [versionNote, setVersionNote] = useState("");
  const [drafts, setDrafts] = useState<Record<string, ScriptSection>>({});
  const [regenAction, setRegenAction] = useState<Record<string, string>>({});
  const [regenNote, setRegenNote] = useState<Record<string, string>>({});

  useEffect(() => {
    setTitleDraft(script.title);
    setDrafts({});
  }, [script.id, script.revision, script.title]);

  const getDraft = (sec: ScriptSection) => drafts[sec.section_id] || sec;
  const setField = (sec: ScriptSection, key: keyof ScriptSection, value: unknown) => {
    const current = getDraft(sec);
    setDrafts((prev) => ({ ...prev, [sec.section_id]: { ...current, [key]: value } }));
  };

  const moveSection = (index: number, delta: number) => {
    const nextIdx = index + delta;
    if (nextIdx < 0 || nextIdx >= script.sections.length) return;
    const ids = script.sections.map((s) => s.section_id);
    const [moved] = ids.splice(index, 1);
    ids.splice(nextIdx, 0, moved);
    onReorderSections(ids);
  };

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-zinc-800 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-zinc-400">
          <span>
            v{script.current_version_number} · rev {script.revision} · source: {script.latest_edit_source}
          </span>
          <span>
            {script.quality_metadata?.estimated_word_count ?? 0} words ·{" "}
            {script.quality_metadata?.estimated_speaking_duration_seconds ?? 0}s est. speaking ·{" "}
            ${Number(script.estimated_cost || 0).toFixed(6)}
          </span>
        </div>

        <div className="flex gap-2">
          <input
            aria-label="Script title"
            className="flex-1 rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm font-medium"
            value={titleDraft}
            onChange={(e) => setTitleDraft(e.target.value)}
          />
          <button
            disabled={busy || !titleDraft.trim()}
            onClick={() => onUpdateTitle(titleDraft)}
            className="rounded-md border border-zinc-700 px-3 py-2 text-xs font-medium hover:border-zinc-500 disabled:opacity-40"
          >
            Save title
          </button>
        </div>

        {script.source_warnings.length > 0 && (
          <div className="rounded border border-amber-900/70 bg-amber-950/20 p-3 text-xs text-amber-300 space-y-1">
            <p className="font-medium">Research coverage warnings</p>
            {script.source_warnings.map((w, i) => (
              <p key={i}>• {w}</p>
            ))}
          </div>
        )}

        {(script.quality_metadata?.unsupported_claim_warnings?.length || 0) > 0 && (
          <div className="rounded border border-red-900/70 bg-red-950/20 p-3 text-xs text-red-300 space-y-1">
            <p className="font-medium">Unsupported / review warnings</p>
            {script.quality_metadata?.unsupported_claim_warnings?.map((w, i) => (
              <p key={i}>• {w}</p>
            ))}
          </div>
        )}

        <div className="flex flex-wrap gap-2 pt-1">
          <input
            aria-label="Version note"
            className="flex-1 rounded-md border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs"
            placeholder="Version snapshot note (e.g. tightened hook)"
            value={versionNote}
            onChange={(e) => setVersionNote(e.target.value)}
          />
          <button
            disabled={busy}
            onClick={() => {
              onSaveVersion(versionNote || "Manual snapshot");
              setVersionNote("");
            }}
            className="rounded-md bg-zinc-100 px-3 py-1.5 text-xs font-medium text-zinc-900 disabled:opacity-40"
          >
            Save new version
          </button>
        </div>
      </div>

      {script.sections.map((sec, index) => {
        const d = getDraft(sec);
        return (
          <article key={sec.section_id} className="rounded-lg border border-zinc-800 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="rounded border border-zinc-700 px-2 py-0.5 text-xs text-zinc-300">
                  {sec.section_type}
                </span>
                <span className="text-xs text-zinc-500">
                  {sec.section_id} · {sec.edit_source || "ai"}
                </span>
                {sec.needs_review && (
                  <span className="rounded border border-amber-800 px-2 py-0.5 text-xs text-amber-300">
                    needs review
                  </span>
                )}
              </div>
              <div className="flex gap-2">
                <button
                  disabled={busy || index === 0}
                  onClick={() => moveSection(index, -1)}
                  className="text-xs text-zinc-400 underline disabled:opacity-30"
                >
                  Up
                </button>
                <button
                  disabled={busy || index === script.sections.length - 1}
                  onClick={() => moveSection(index, 1)}
                  className="text-xs text-zinc-400 underline disabled:opacity-30"
                >
                  Down
                </button>
              </div>
            </div>

            <div className="grid gap-3 md:grid-cols-4">
              <label className="block text-xs md:col-span-3">
                Heading
                <input
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                  value={d.heading}
                  onChange={(e) => setField(sec, "heading", e.target.value)}
                />
              </label>
              <label className="block text-xs">
                Duration (s)
                <input
                  type="number"
                  min={3}
                  max={1800}
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                  value={d.estimated_duration_seconds}
                  onChange={(e) => setField(sec, "estimated_duration_seconds", Number(e.target.value))}
                />
              </label>
            </div>

            <label className="block text-xs">
              Narration
              <textarea
                rows={4}
                className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                value={d.narration_text}
                onChange={(e) => setField(sec, "narration_text", e.target.value)}
              />
            </label>

            <div className="grid gap-3 md:grid-cols-2">
              <label className="block text-xs">
                Visual direction
                <input
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-xs"
                  value={d.visual_direction}
                  onChange={(e) => setField(sec, "visual_direction", e.target.value)}
                />
              </label>
              <label className="block text-xs">
                On-screen text
                <input
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-xs"
                  value={d.on_screen_text || ""}
                  onChange={(e) => setField(sec, "on_screen_text", e.target.value)}
                />
              </label>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-zinc-500">
              <span>
                Claims: {sec.claim_ids.length ? sec.claim_ids.map((c) => c.slice(0, 8)).join(", ") : "none"} ·
                Sources: {sec.source_ids.length ? sec.source_ids.map((s) => s.slice(0, 8)).join(", ") : "none"}
              </span>
              <button
                disabled={busy}
                onClick={() =>
                  onSaveSection(sec.section_id, {
                    heading: d.heading,
                    narration_text: d.narration_text,
                    estimated_duration_seconds: d.estimated_duration_seconds,
                    visual_direction: d.visual_direction,
                    on_screen_text: d.on_screen_text,
                  })
                }
                className="rounded border border-zinc-700 px-2.5 py-1 text-xs text-zinc-200 hover:border-zinc-500 disabled:opacity-40"
              >
                Save section edits
              </button>
            </div>

            {(sec.review_reasons?.length || 0) > 0 && (
              <p className="text-xs text-amber-400">
                Review note: {sec.review_reasons?.join(" ")}
              </p>
            )}

            <div className="flex flex-wrap items-center gap-2 border-t border-zinc-800 pt-2">
              <select
                aria-label={`Regenerate action for ${sec.section_id}`}
                className="rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs"
                value={regenAction[sec.section_id] || "regenerate"}
                onChange={(e) =>
                  setRegenAction((prev) => ({ ...prev, [sec.section_id]: e.target.value }))
                }
              >
                {ACTIONS.map((a) => (
                  <option key={a.value} value={a.value}>{a.label}</option>
                ))}
              </select>
              <input
                className="flex-1 rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs"
                placeholder="Optional instruction (e.g. make punchier)"
                value={regenNote[sec.section_id] || ""}
                onChange={(e) =>
                  setRegenNote((prev) => ({ ...prev, [sec.section_id]: e.target.value }))
                }
              />
              <button
                disabled={busy}
                onClick={() =>
                  onRegenSection(
                    sec.section_id,
                    regenAction[sec.section_id] || "regenerate",
                    regenNote[sec.section_id] || ""
                  )
                }
                className="rounded border border-sky-800 px-2.5 py-1 text-xs text-sky-300 hover:border-sky-600 disabled:opacity-40"
              >
                Apply AI action
              </button>
            </div>
          </article>
        );
      })}
    </div>
  );
}
