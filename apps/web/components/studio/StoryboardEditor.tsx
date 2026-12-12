"use client";

import { useState } from "react";
import type { StoryboardSceneItem } from "@/lib/api";

type Props = {
  scenes: StoryboardSceneItem[];
  busy: boolean;
  onGenerate: () => void;
  onSaveScene: (sceneId: string, patch: Partial<StoryboardSceneItem>) => void;
  onRegenScene: (sceneId: string, instructions: string) => void;
};

export default function StoryboardEditor({
  scenes,
  busy,
  onGenerate,
  onSaveScene,
  onRegenScene,
}: Props) {
  const [drafts, setDrafts] = useState<Record<string, StoryboardSceneItem>>({});
  const getDraft = (sc: StoryboardSceneItem) => drafts[sc.id] || sc;
  const setField = (sc: StoryboardSceneItem, key: keyof StoryboardSceneItem, val: unknown) => {
    const cur = getDraft(sc);
    setDrafts((prev) => ({ ...prev, [sc.id]: { ...cur, [key]: val } }));
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-xs text-zinc-400">
          Text-only visual storyboard instructions linked to script sections (no media calls in Phase 4).
        </p>
        <button
          disabled={busy}
          onClick={onGenerate}
          className="rounded-md bg-zinc-100 px-3 py-1.5 text-xs font-medium text-zinc-900 disabled:opacity-40"
        >
          {busy ? "Generating..." : scenes.length ? "Regenerate storyboard" : "Generate storyboard"}
        </button>
      </div>

      {scenes.map((sc) => {
        const d = getDraft(sc);
        return (
          <article key={sc.id} className="rounded-lg border border-zinc-800 p-4 space-y-2">
            <div className="flex items-center justify-between text-xs text-zinc-400">
              <span>
                Scene {sc.scene_number} · Section: {sc.section_id} · {sc.estimated_duration_seconds}s
              </span>
              <span>{sc.edit_source}</span>
            </div>
            <div className="grid gap-2 md:grid-cols-2">
              <label className="block text-xs">
                Visual concept
                <textarea
                  rows={2}
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs"
                  value={d.visual_concept}
                  onChange={(e) => setField(sc, "visual_concept", e.target.value)}
                />
              </label>
              <label className="block text-xs">
                Narration excerpt
                <textarea
                  rows={2}
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs"
                  value={d.narration_excerpt}
                  onChange={(e) => setField(sc, "narration_excerpt", e.target.value)}
                />
              </label>
            </div>
            <div className="grid gap-2 md:grid-cols-3">
              <label className="block text-xs">
                Shot type
                <input
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs"
                  value={d.shot_type}
                  onChange={(e) => setField(sc, "shot_type", e.target.value)}
                />
              </label>
              <label className="block text-xs">
                Camera movement
                <input
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs"
                  value={d.camera_movement}
                  onChange={(e) => setField(sc, "camera_movement", e.target.value)}
                />
              </label>
              <label className="block text-xs">
                On-screen text
                <input
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs"
                  value={d.on_screen_text || ""}
                  onChange={(e) => setField(sc, "on_screen_text", e.target.value)}
                />
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                disabled={busy}
                onClick={() => onRegenScene(sc.id, "Refresh visual framing")}
                className="rounded border border-sky-800 px-2.5 py-1 text-xs text-sky-300 disabled:opacity-40"
              >
                Regenerate scene
              </button>
              <button
                disabled={busy}
                onClick={() =>
                  onSaveScene(sc.id, {
                    visual_concept: d.visual_concept,
                    narration_excerpt: d.narration_excerpt,
                    shot_type: d.shot_type,
                    camera_movement: d.camera_movement,
                    on_screen_text: d.on_screen_text,
                  })
                }
                className="rounded border border-zinc-700 px-2.5 py-1 text-xs text-zinc-200 disabled:opacity-40"
              >
                Save scene
              </button>
            </div>
          </article>
        );
      })}
      {scenes.length === 0 && (
        <p className="text-sm text-zinc-500">No storyboard scenes yet.</p>
      )}
    </div>
  );
}
