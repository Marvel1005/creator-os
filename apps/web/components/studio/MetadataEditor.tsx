"use client";

import { useEffect, useState } from "react";
import type { ContentMetadataItem } from "@/lib/api";

type Props = {
  platform: string;
  metadata: ContentMetadataItem | null | undefined;
  busy: boolean;
  onGenerate: () => void;
  onSave: (patch: Partial<ContentMetadataItem>) => void;
};

export default function MetadataEditor({
  platform,
  metadata,
  busy,
  onGenerate,
  onSave,
}: Props) {
  const [titles, setTitles] = useState("");
  const [description, setDescription] = useState("");
  const [captions, setCaptions] = useState("");
  const [hashtags, setHashtags] = useState("");
  const [keywords, setKeywords] = useState("");
  const [ctaText, setCtaText] = useState("");
  const [pinnedComment, setPinnedComment] = useState("");

  useEffect(() => {
    if (!metadata) return;
    setTitles((metadata.title_options || []).join("\n"));
    setDescription(metadata.description || "");
    setCaptions((metadata.captions || []).join("\n"));
    setHashtags((metadata.hashtags || []).join(" "));
    setKeywords((metadata.keywords || []).join(", "));
    setCtaText(metadata.cta_text || "");
    setPinnedComment(metadata.pinned_comment || "");
  }, [metadata]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <span className="text-xs text-zinc-400">Platform metadata: {platform}</span>
        <button
          disabled={busy}
          onClick={onGenerate}
          className="rounded-md bg-zinc-100 px-3 py-1.5 text-xs font-medium text-zinc-900 disabled:opacity-40"
        >
          {busy ? "Generating..." : metadata ? "Regenerate metadata" : "Generate metadata"}
        </button>
      </div>

      {metadata && (
        <div className="space-y-3 rounded-lg border border-zinc-800 p-4">
          <label className="block text-xs">
            Title options (one per line)
            <textarea
              rows={3}
              className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
              value={titles}
              onChange={(e) => setTitles(e.target.value)}
            />
          </label>
          <label className="block text-xs">
            Description
            <textarea
              rows={4}
              className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </label>
          <label className="block text-xs">
            Captions (one per line)
            <textarea
              rows={2}
              className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-xs"
              value={captions}
              onChange={(e) => setCaptions(e.target.value)}
            />
          </label>
          <div className="grid gap-3 md:grid-cols-2">
            <label className="block text-xs">
              Hashtags
              <input
                className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-xs"
                value={hashtags}
                onChange={(e) => setHashtags(e.target.value)}
              />
            </label>
            <label className="block text-xs">
              Keywords (comma-separated)
              <input
                className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-xs"
                value={keywords}
                onChange={(e) => setKeywords(e.target.value)}
              />
            </label>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            <label className="block text-xs">
              CTA
              <input
                className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-xs"
                value={ctaText}
                onChange={(e) => setCtaText(e.target.value)}
              />
            </label>
            <label className="block text-xs">
              Pinned comment suggestion
              <input
                className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-xs"
                value={pinnedComment}
                onChange={(e) => setPinnedComment(e.target.value)}
              />
            </label>
          </div>
          {(metadata.chapters?.length || 0) > 0 && (
            <div className="text-xs text-zinc-400">
              <p className="font-medium text-zinc-300">Derived chapters</p>
              {metadata.chapters.map((ch, idx) => (
                <p key={idx}>{ch.timestamp} — {ch.title}</p>
              ))}
            </div>
          )}
          <div className="flex justify-end">
            <button
              disabled={busy}
              onClick={() =>
                onSave({
                  title_options: titles.split("\n").map((s) => s.trim()).filter(Boolean),
                  description,
                  captions: captions.split("\n").map((s) => s.trim()).filter(Boolean),
                  hashtags: hashtags.split(/\s+/).map((s) => s.trim()).filter(Boolean),
                  keywords: keywords.split(",").map((s) => s.trim()).filter(Boolean),
                  cta_text: ctaText,
                  pinned_comment: pinnedComment,
                })
              }
              className="rounded border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200 hover:border-zinc-500"
            >
              Save metadata edits
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
