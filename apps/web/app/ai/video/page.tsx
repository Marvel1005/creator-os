"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import AuthGate from "@/components/AuthGate";
import {
  apiFetch,
  CreateVideoRenderRequest,
  getToken,
  QAReport,
  ScriptSummary,
  VideoRenderItem,
  VideoRenderPreset,
  VideoTimelinePreview,
} from "@/lib/api";

function formatBytes(bytes: number | null): string {
  if (!bytes || bytes <= 0) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function VideoStudioContent() {
  const [scripts, setScripts] = useState<ScriptSummary[]>([]);
  const [presets, setPresets] = useState<VideoRenderPreset[]>([]);
  const [selectedScriptId, setSelectedScriptId] = useState<string>("");
  const [timeline, setTimeline] = useState<VideoTimelinePreview | null>(null);
  const [renders, setRenders] = useState<VideoRenderItem[]>([]);

  const [loadingScripts, setLoadingScripts] = useState(true);
  const [loadingTimeline, setLoadingTimeline] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [actionBusyId, setActionBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Render configuration state
  const [preset, setPreset] = useState<"9:16" | "16:9" | "1:1">("9:16");
  const [quality, setQuality] = useState<"draft" | "balanced" | "high">("balanced");
  const [fpsOverride, setFpsOverride] = useState<string>("");
  const [bitrateOverride, setBitrateOverride] = useState<string>("");
  const [motionEffect, setMotionEffect] = useState<"zoom_in" | "zoom_out" | "pan" | "static">("zoom_in");
  const [transition, setTransition] = useState<"fade" | "crossfade" | "cut">("fade");
  const [transitionDuration, setTransitionDuration] = useState<number>(0.5);
  const [subtitlesEnabled, setSubtitlesEnabled] = useState(true);
  const [subtitleFormat, setSubtitleFormat] = useState<"ass" | "srt">("ass");
  const [subtitleFont, setSubtitleFont] = useState("DejaVu Sans");
  const [subtitleFontSize, setSubtitleFontSize] = useState(28);
  const [subtitleColor, setSubtitleColor] = useState("#FFFFFF");
  const [subtitlePosition, setSubtitlePosition] = useState<"bottom" | "center" | "top">("bottom");
  const [showOverlays, setShowOverlays] = useState(true);
  const [syncToAudio, setSyncToAudio] = useState(true);
  const [voiceVolume, setVoiceVolume] = useState(1.0);
  const [musicVolume, setMusicVolume] = useState(0.2);
  const [backgroundMusicAssetId, setBackgroundMusicAssetId] = useState<string>("");
  const [introText, setIntroText] = useState("");
  const [outroText, setOutroText] = useState("");
  const [forceRegenerate, setForceRegenerate] = useState(false);

  // Authenticated video preview blob URL
  const [previewRenderId, setPreviewRenderId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const pollAttemptsRef = useRef(0);
  const [qaReport, setQaReport] = useState<QAReport | null>(null);
  const [loadingQa, setLoadingQa] = useState(false);
  const [qaBusyRender, setQaBusyRender] = useState<string | null>(null);

  const revokePreview = useCallback(() => {
    setPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
  }, []);

  useEffect(() => {
    return () => {
      revokePreview();
    };
  }, [revokePreview]);

  const loadInitial = useCallback(async () => {
    setLoadingScripts(true);
    setError(null);
    try {
      const [scriptList, presetList] = await Promise.all([
        apiFetch<ScriptSummary[]>("/studio/scripts"),
        apiFetch<VideoRenderPreset[]>("/video/presets"),
      ]);
      setScripts(scriptList);
      setPresets(presetList);

      const urlScriptId =
        typeof window !== "undefined"
          ? new URLSearchParams(window.location.search).get("scriptId")
          : null;
      if (urlScriptId && scriptList.some((s) => s.id === urlScriptId)) {
        setSelectedScriptId(urlScriptId);
      } else if (scriptList.length > 0) {
        const readyOne = scriptList.find((s) => s.status === "ready") || scriptList[0];
        setSelectedScriptId((prev) => prev || readyOne.id);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoadingScripts(false);
    }
  }, []);

  useEffect(() => {
    loadInitial();
  }, [loadInitial]);

  const loadScriptVideoData = useCallback(async (scriptId: string, silent = false) => {
    if (!scriptId) return;
    if (!silent) setLoadingTimeline(true);
    try {
      const [tl, renderList] = await Promise.all([
        apiFetch<VideoTimelinePreview>(`/video/scripts/${scriptId}/timeline`),
        apiFetch<VideoRenderItem[]>(`/video/scripts/${scriptId}/renders`),
      ]);
      setTimeline(tl);
      setRenders(renderList);
      // Fetch QA for the latest succeeded render, if any.
      const latest = renderList.find((r) => r.status === "succeeded");
      if (latest) {
        await fetchQaReport(latest.id);
      } else {
        setQaReport(null);
      }
    } catch (err) {
      if (!silent) setError((err as Error).message);
    } finally {
      if (!silent) setLoadingTimeline(false);
    }
  }, []);

  useEffect(() => {
    revokePreview();
    setPreviewRenderId(null);
    if (selectedScriptId) {
      loadScriptVideoData(selectedScriptId);
    } else {
      setTimeline(null);
      setRenders([]);
    }
  }, [selectedScriptId, loadScriptVideoData, revokePreview]);

  const hasActiveRender = useMemo(
    () => renders.some((r) => r.status === "queued" || r.status === "running"),
    [renders]
  );

  const latestSucceededRender = useMemo(
    () => renders.find((r) => r.status === "succeeded"),
    [renders]
  );

  // Bounded polling while a render job is active
  useEffect(() => {
    if (!hasActiveRender || !selectedScriptId) {
      pollAttemptsRef.current = 0;
      return;
    }
    const timer = setInterval(() => {
      pollAttemptsRef.current += 1;
      if (pollAttemptsRef.current > 120) {
        clearInterval(timer);
        return;
      }
      loadScriptVideoData(selectedScriptId, true);
    }, 2500);
    return () => clearInterval(timer);
  }, [hasActiveRender, selectedScriptId, loadScriptVideoData]);

  async function startRender() {
    if (!selectedScriptId) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const payload: CreateVideoRenderRequest = {
        preset,
        quality,
        motion_effect: motionEffect,
        transition,
        transition_duration: transitionDuration,
        subtitles_enabled: subtitlesEnabled,
        subtitle_format: subtitleFormat,
        subtitle_font: subtitleFont,
        subtitle_font_size: subtitleFontSize,
        subtitle_color: subtitleColor,
        subtitle_position: subtitlePosition,
        show_overlays: showOverlays,
        sync_to_audio: syncToAudio,
        voice_volume: voiceVolume,
        music_volume: musicVolume,
        background_music_asset_id: backgroundMusicAssetId || null,
        intro_text: introText.trim() || null,
        outro_text: outroText.trim() || null,
        force_regenerate: forceRegenerate,
      };
      if (fpsOverride.trim()) payload.fps = Number(fpsOverride);
      if (bitrateOverride.trim()) payload.bitrate = bitrateOverride.trim();

      const job = await apiFetch<VideoRenderItem>(
        `/video/scripts/${selectedScriptId}/render?background=true`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        }
      );
      setNotice(`Render job queued (${job.preset}, ${job.width}x${job.height}).`);
      await loadScriptVideoData(selectedScriptId, true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSubmitting(false);
    }
  }

  async function previewVideo(renderId: string) {
    setLoadingPreview(true);
    setError(null);
    revokePreview();
    setPreviewRenderId(renderId);
    try {
      const token = getToken();
      const resp = await fetch(`/api/v1/video/renders/${renderId}/file`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!resp.ok) {
        throw new Error(`Failed to load video stream (${resp.status})`);
      }
      const blob = await resp.blob();
      setPreviewUrl(URL.createObjectURL(blob));
    } catch (err) {
      setError((err as Error).message);
      setPreviewRenderId(null);
    } finally {
      setLoadingPreview(false);
    }
  }

  async function downloadVideo(render: VideoRenderItem) {
    setActionBusyId(render.id);
    setError(null);
    try {
      const token = getToken();
      const resp = await fetch(`/api/v1/video/renders/${render.id}/file?download=true`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!resp.ok) {
        throw new Error(`Download failed (${resp.status})`);
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `creatoros_${render.preset.replace(":", "x")}_${render.id.slice(0, 8)}.mp4`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setActionBusyId(null);
    }
  }

  async function cancelRender(renderId: string) {
    setActionBusyId(renderId);
    setError(null);
    try {
      await apiFetch(`/video/renders/${renderId}/cancel`, { method: "POST" });
      setNotice("Render cancelled.");
      await loadScriptVideoData(selectedScriptId, true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setActionBusyId(null);
    }
  }

  async function retryRender(renderId: string) {
    setActionBusyId(renderId);
    setError(null);
    try {
      const retried = await apiFetch<VideoRenderItem>(
        `/video/renders/${renderId}/retry?background=true`,
        { method: "POST" }
      );
      setNotice(`Retry queued (attempt ${retried.attempt}).`);
      await loadScriptVideoData(selectedScriptId, true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setActionBusyId(null);
    }
  }

  async function deleteRender(renderId: string) {
    if (!window.confirm("Delete this rendered video and its MP4 file?")) return;
    setActionBusyId(renderId);
    setError(null);
    try {
      await apiFetch(`/video/renders/${renderId}`, { method: "DELETE" });
      if (previewRenderId === renderId) {
        revokePreview();
        setPreviewRenderId(null);
      }
      setNotice("Render deleted.");
      await loadScriptVideoData(selectedScriptId, true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setActionBusyId(null);
    }
  }

  // --- QA ---

  async function fetchQaReport(renderId: string) {
    setLoadingQa(true);
    setError(null);
    try {
      const report = await apiFetch<QAReport>(
        `/api/v1/video/renders/${renderId}/qa`
      );
      setQaReport(report);
    } catch (err) {
      setQaReport(null);
    } finally {
      setLoadingQa(false);
    }
  }

  async function runQa(renderId: string) {
    setQaBusyRender(renderId);
    setError(null);
    try {
      const report = await apiFetch<QAReport>(
        `/api/v1/video/renders/${renderId}/qa`,
        { method: "POST" }
      );
      setQaReport(report);
      setNotice("QA report generated.");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setQaBusyRender(null);
    }
  }

  async function recheckQa(renderId: string) {
    setQaBusyRender(renderId);
    setError(null);
    try {
      const report = await apiFetch<QAReport>(
        `/api/v1/video/renders/${renderId}/qa/recheck`,
        { method: "POST" }
      );
      setQaReport(report);
      setNotice("QA report refreshed.");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setQaBusyRender(null);
    }
  }

  const activePresetMeta = presets.find((p) => p.name === preset);

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-6 py-10">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Video Production Studio</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Assemble scripts, storyboards, voiceovers, visuals, and subtitles into local MP4 exports.
          </p>
        </div>
        <nav className="flex flex-wrap items-center gap-2 text-xs">
          <Link href="/" className="rounded border border-zinc-700 px-3 py-1.5 text-zinc-200 hover:border-zinc-500">
            Home
          </Link>
          <Link
            href={selectedScriptId ? `/ai/studio` : "/ai/studio"}
            className="rounded border border-zinc-700 px-3 py-1.5 text-zinc-200 hover:border-zinc-500"
          >
            Content Studio
          </Link>
          <Link
            href={selectedScriptId ? `/ai/media?scriptId=${selectedScriptId}` : "/ai/media"}
            className="rounded border border-zinc-700 px-3 py-1.5 text-zinc-200 hover:border-zinc-500"
          >
            Media Studio
          </Link>
          <Link
            href="/ai/approval"
            className="rounded border border-zinc-700 px-3 py-1.5 text-zinc-200 hover:border-zinc-500"
          >
            Approval Centre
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

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left column: Script & Asset Readiness */}
        <section className="space-y-4 lg:col-span-4">
          <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4 space-y-3">
            <h2 className="text-sm font-semibold text-zinc-200">1. Select Script</h2>
            {loadingScripts ? (
              <p className="text-xs text-zinc-400">Loading scripts...</p>
            ) : scripts.length === 0 ? (
              <p className="text-xs text-zinc-400">
                No scripts available yet. Create one in{" "}
                <Link href="/ai/studio" className="text-sky-400 underline">
                  Content Studio
                </Link>
                .
              </p>
            ) : (
              <select
                aria-label="Select script to render"
                className="w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-2 text-sm text-zinc-100"
                value={selectedScriptId}
                onChange={(e) => setSelectedScriptId(e.target.value)}
              >
                {scripts.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.title} ({s.platform})
                  </option>
                ))}
              </select>
            )}
          </div>

          {loadingTimeline ? (
            <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4 text-xs text-zinc-400">
              Loading timeline &amp; local assets...
            </div>
          ) : timeline ? (
            <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-zinc-200">2. Timeline Readiness</h2>
                <Link
                  href={`/ai/media?scriptId=${timeline.script_id}`}
                  className="text-xs text-sky-400 underline hover:text-sky-300"
                >
                  Edit media assets
                </Link>
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="rounded border border-zinc-800 p-2">
                  <div className="text-zinc-400">Voiceovers</div>
                  <div className="mt-0.5 text-sm font-semibold text-zinc-100">
                    {timeline.audio_ready_count} / {timeline.sections_count}
                  </div>
                </div>
                <div className="rounded border border-zinc-800 p-2">
                  <div className="text-zinc-400">Scene visuals</div>
                  <div className="mt-0.5 text-sm font-semibold text-zinc-100">
                    {timeline.visuals_ready_count} / {timeline.scenes_count}
                  </div>
                </div>
              </div>

              {timeline.missing_assets.length > 0 && (
                <div className="rounded border border-amber-900/70 bg-amber-950/20 p-2.5 text-xs text-amber-300 space-y-1">
                  <p className="font-medium">
                    Missing assets use fallback title cards / silent padding:
                  </p>
                  <ul className="list-disc pl-4 space-y-0.5">
                    {timeline.missing_assets.slice(0, 5).map((warn, i) => (
                      <li key={i}>{warn}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="max-h-72 overflow-y-auto space-y-2 pr-1">
                {timeline.scenes.map((sc) => (
                  <div key={sc.scene_id} className="rounded border border-zinc-800/80 p-2 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-zinc-200">
                        Scene {sc.scene_number} · {sc.duration_seconds}s
                      </span>
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] ${
                          sc.visual_path
                            ? "bg-emerald-950 text-emerald-300 border border-emerald-900"
                            : "bg-zinc-900 text-zinc-400 border border-zinc-700"
                        }`}
                      >
                        {sc.visual_path ? sc.visual_type || "ready" : "slate fallback"}
                      </span>
                    </div>
                    <p className="text-zinc-400 line-clamp-2">{sc.scene_purpose}</p>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </section>

        {/* Right column: Export Config + Preview & Render Versions */}
        <section className="space-y-6 lg:col-span-8">
          <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-zinc-200">3. Export &amp; Render Settings</h2>
              {activePresetMeta && (
                <span className="text-xs text-zinc-400">
                  Default: {activePresetMeta.width}×{activePresetMeta.height} @ {activePresetMeta.fps}fps ({activePresetMeta.bitrate})
                </span>
              )}
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <label className="block text-xs text-zinc-300">
                Aspect Ratio Preset
                <select
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                  value={preset}
                  onChange={(e) => setPreset(e.target.value as "9:16" | "16:9" | "1:1")}
                >
                  <option value="9:16">9:16 Vertical (Shorts / Reels)</option>
                  <option value="16:9">16:9 Landscape (YouTube)</option>
                  <option value="1:1">1:1 Square (Social Feed)</option>
                </select>
              </label>

              <label className="block text-xs text-zinc-300">
                Quality Preset
                <select
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                  value={quality}
                  onChange={(e) => setQuality(e.target.value as "draft" | "balanced" | "high")}
                >
                  <option value="draft">Draft (fast encode)</option>
                  <option value="balanced">Balanced (recommended)</option>
                  <option value="high">High Quality (slower)</option>
                </select>
              </label>

              <label className="block text-xs text-zinc-300">
                Motion Effect
                <select
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                  value={motionEffect}
                  onChange={(e) =>
                    setMotionEffect(e.target.value as "zoom_in" | "zoom_out" | "pan" | "static")
                  }
                >
                  <option value="zoom_in">Slow Zoom In</option>
                  <option value="zoom_out">Slow Zoom Out</option>
                  <option value="pan">Horizontal Pan</option>
                  <option value="static">Static Crop</option>
                </select>
              </label>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
              <label className="block text-xs text-zinc-300">
                Transition
                <select
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                  value={transition}
                  onChange={(e) => setTransition(e.target.value as "fade" | "crossfade" | "cut")}
                >
                  <option value="fade">Fade In/Out</option>
                  <option value="crossfade">Crossfade (xfade)</option>
                  <option value="cut">Hard Cut</option>
                </select>
              </label>

              <label className="block text-xs text-zinc-300">
                Transition (s)
                <input
                  type="number"
                  min={0.2}
                  max={2.0}
                  step={0.1}
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                  value={transitionDuration}
                  onChange={(e) => setTransitionDuration(Number(e.target.value) || 0.5)}
                />
              </label>

              <label className="block text-xs text-zinc-300">
                FPS Override
                <input
                  type="number"
                  min={15}
                  max={60}
                  placeholder={String(activePresetMeta?.fps ?? 25)}
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                  value={fpsOverride}
                  onChange={(e) => setFpsOverride(e.target.value)}
                />
              </label>

              <label className="block text-xs text-zinc-300">
                Bitrate Override
                <input
                  type="text"
                  placeholder={activePresetMeta?.bitrate ?? "2500k"}
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                  value={bitrateOverride}
                  onChange={(e) => setBitrateOverride(e.target.value)}
                />
              </label>
            </div>

            <div className="grid grid-cols-1 gap-3 border-t border-zinc-800/80 pt-3 sm:grid-cols-4">
              <label className="block text-xs text-zinc-300">
                Subtitles
                <select
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                  value={subtitlesEnabled ? subtitleFormat : "off"}
                  onChange={(e) => {
                    if (e.target.value === "off") {
                      setSubtitlesEnabled(false);
                    } else {
                      setSubtitlesEnabled(true);
                      setSubtitleFormat(e.target.value as "ass" | "srt");
                    }
                  }}
                >
                  <option value="ass">Burned ASS (styled)</option>
                  <option value="srt">SRT Captions</option>
                  <option value="off">Subtitles Off</option>
                </select>
              </label>

              <label className="block text-xs text-zinc-300">
                Subtitle Font
                <select
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                  value={subtitleFont}
                  onChange={(e) => setSubtitleFont(e.target.value)}
                >
                  <option value="DejaVu Sans">DejaVu Sans</option>
                  <option value="Liberation Sans">Liberation Sans</option>
                  <option value="Arial">Arial</option>
                </select>
              </label>

              <label className="block text-xs text-zinc-300">
                Position &amp; Size
                <div className="mt-1 flex gap-1.5">
                  <select
                    className="w-full rounded border border-zinc-700 bg-zinc-900 px-2 py-1.5 text-sm"
                    value={subtitlePosition}
                    onChange={(e) => setSubtitlePosition(e.target.value as "bottom" | "center" | "top")}
                  >
                    <option value="bottom">Bottom</option>
                    <option value="center">Center</option>
                    <option value="top">Top</option>
                  </select>
                  <input
                    type="number"
                    min={12}
                    max={72}
                    aria-label="Subtitle font size"
                    className="w-16 rounded border border-zinc-700 bg-zinc-900 px-2 py-1.5 text-sm"
                    value={subtitleFontSize}
                    onChange={(e) => setSubtitleFontSize(Number(e.target.value) || 28)}
                  />
                </div>
              </label>

              <label className="block text-xs text-zinc-300">
                Subtitle Color
                <input
                  type="color"
                  className="mt-1 h-9 w-full rounded border border-zinc-700 bg-zinc-900 p-1"
                  value={subtitleColor}
                  onChange={(e) => setSubtitleColor(e.target.value)}
                />
              </label>
            </div>

            <div className="grid grid-cols-1 gap-3 border-t border-zinc-800/80 pt-3 sm:grid-cols-3">
              <label className="block text-xs text-zinc-300">
                Background Music (workspace audio)
                <select
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                  value={backgroundMusicAssetId}
                  onChange={(e) => setBackgroundMusicAssetId(e.target.value)}
                >
                  <option value="">None (voiceover only)</option>
                  {(timeline?.audio_assets || []).map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.asset_type.toUpperCase()} · {a.duration_seconds ?? "?"}s ({a.id.slice(0, 6)})
                    </option>
                  ))}
                </select>
              </label>

              <label className="block text-xs text-zinc-300">
                Voice Volume ({voiceVolume.toFixed(1)}x)
                <input
                  type="range"
                  min={0}
                  max={2}
                  step={0.1}
                  className="mt-2 w-full"
                  value={voiceVolume}
                  onChange={(e) => setVoiceVolume(Number(e.target.value))}
                />
              </label>

              <label className="block text-xs text-zinc-300">
                Music Volume ({Math.round(musicVolume * 100)}%)
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  className="mt-2 w-full"
                  value={musicVolume}
                  onChange={(e) => setMusicVolume(Number(e.target.value))}
                />
              </label>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="block text-xs text-zinc-300">
                Intro Title Card (optional)
                <input
                  type="text"
                  maxLength={160}
                  placeholder="Leave blank for no intro card"
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                  value={introText}
                  onChange={(e) => setIntroText(e.target.value)}
                />
              </label>
              <label className="block text-xs text-zinc-300">
                Outro Card Text (optional)
                <input
                  type="text"
                  maxLength={160}
                  placeholder="e.g., Follow for part 2"
                  className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                  value={outroText}
                  onChange={(e) => setOutroText(e.target.value)}
                />
              </label>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-4 border-t border-zinc-800/80 pt-3">
              <div className="flex flex-wrap items-center gap-4 text-xs text-zinc-300">
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={showOverlays}
                    onChange={(e) => setShowOverlays(e.target.checked)}
                  />
                  Scene text overlays
                </label>
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={syncToAudio}
                    onChange={(e) => setSyncToAudio(e.target.checked)}
                  />
                  Sync scenes to voiceover length
                </label>
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={forceRegenerate}
                    onChange={(e) => setForceRegenerate(e.target.checked)}
                  />
                  Force new render version
                </label>
              </div>

              <button
                type="button"
                disabled={!selectedScriptId || submitting}
                onClick={startRender}
                className="rounded-md bg-zinc-100 px-4 py-2 text-sm font-medium text-zinc-900 hover:bg-zinc-200 disabled:opacity-50"
              >
                {submitting ? "Queueing render..." : "Render Video"}
              </button>
            </div>
          </div>

          {/* Inline Video Player */}
          {(loadingPreview || previewUrl) && (
            <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-zinc-200">
                  Video Preview ({previewRenderId?.slice(0, 8)})
                </h3>
                <button
                  type="button"
                  onClick={() => {
                    revokePreview();
                    setPreviewRenderId(null);
                  }}
                  className="text-xs text-zinc-400 underline hover:text-zinc-200"
                >
                  Close preview
                </button>
              </div>
              {loadingPreview ? (
                <p className="text-xs text-zinc-400">Buffering MP4 stream...</p>
              ) : previewUrl ? (
                <video controls className="max-h-[520px] w-full rounded bg-black" src={previewUrl} />
              ) : null}
            </div>
          )}

          {/* Render Versions */}
          <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-zinc-200">4. Render History &amp; Downloads</h2>
              {selectedScriptId && (
                <button
                  type="button"
                  onClick={() => loadScriptVideoData(selectedScriptId, true)}
                  className="text-xs text-zinc-400 underline hover:text-zinc-200"
                >
                  Refresh
                </button>
              )}
            </div>

            {renders.length === 0 ? (
              <p className="text-xs text-zinc-400">
                No renders created for this script yet. Configure export settings above and click Render Video.
              </p>
            ) : (
              <div className="space-y-3">
                {renders.map((r) => {
                  const busy = actionBusyId === r.id;
                  const active = r.status === "queued" || r.status === "running";
                  return (
                    <div
                      key={r.id}
                      className="rounded-lg border border-zinc-800 p-3.5 space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2 text-xs">
                          <span
                            className={`rounded px-2 py-0.5 font-medium capitalize ${
                              r.status === "succeeded"
                                ? "bg-emerald-950 text-emerald-300 border border-emerald-900"
                                : r.status === "failed"
                                ? "bg-red-950 text-red-300 border border-red-900"
                                : r.status === "cancelled"
                                ? "bg-zinc-900 text-zinc-400 border border-zinc-700"
                                : "bg-amber-950 text-amber-300 border border-amber-900"
                            }`}
                          >
                            {r.status}
                          </span>
                          <span className="font-semibold text-zinc-100">{r.preset}</span>
                          <span className="text-zinc-400">
                            {r.width}×{r.height} · {r.fps}fps · {r.bitrate}
                          </span>
                          {r.attempt > 1 && (
                            <span className="text-zinc-400">· Attempt {r.attempt}</span>
                          )}
                        </div>

                        <div className="flex flex-wrap items-center gap-2 text-xs">
                          {active && (
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => cancelRender(r.id)}
                              className="rounded border border-amber-800 px-2.5 py-1 text-amber-300 hover:bg-amber-950/40"
                            >
                              Cancel
                            </button>
                          )}
                          {(r.status === "failed" || r.status === "cancelled") && (
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => retryRender(r.id)}
                              className="rounded border border-zinc-700 px-2.5 py-1 text-zinc-200 hover:border-zinc-500"
                            >
                              Retry
                            </button>
                          )}
                          {r.status === "succeeded" && (
                            <>
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => previewVideo(r.id)}
                                className="rounded bg-zinc-100 px-2.5 py-1 font-medium text-zinc-900 hover:bg-zinc-200"
                              >
                                Preview
                              </button>
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => downloadVideo(r)}
                                className="rounded border border-zinc-700 px-2.5 py-1 text-zinc-200 hover:border-zinc-500"
                              >
                                Download MP4
                              </button>
                            </>
                          )}
                          <button
                            type="button"
                            disabled={busy || active}
                            onClick={() => deleteRender(r.id)}
                            className="rounded border border-red-900/60 px-2.5 py-1 text-red-400 hover:bg-red-950/40 disabled:opacity-40"
                          >
                            Delete
                          </button>
                        </div>
                      </div>

                      {active && (
                        <div className="space-y-1">
                          <div className="h-1.5 w-full overflow-hidden rounded bg-zinc-800">
                            <div
                              className="h-full bg-emerald-400 transition-all"
                              style={{ width: `${Math.max(5, r.progress)}%` }}
                            />
                          </div>
                          <div className="text-[11px] text-zinc-400">Progress: {r.progress}%</div>
                        </div>
                      )}

                      {r.status === "succeeded" && (
                        <div className="text-xs text-zinc-400">
                          Duration: {r.duration_seconds ?? 0}s · Size: {formatBytes(r.file_size_bytes)} · Encode time:{" "}
                          {(r.render_duration_ms / 1000).toFixed(1)}s
                        </div>
                      )}

                      {r.error_message && (
                        <div className="rounded border border-red-900/60 bg-red-950/20 px-2.5 py-1.5 text-xs text-red-300">
                          {r.error_code ? `${r.error_code}: ` : ""}
                          {r.error_message}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            {/* QA Report */}
            <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-zinc-200">
                  5. Quality & Rights Assurance
                </h2>
                {selectedScriptId && latestSucceededRender && (
                  <button
                    type="button"
                    disabled={qaBusyRender === latestSucceededRender.id || loadingQa}
                    onClick={() => runQa(latestSucceededRender.id)}
                    className="text-xs text-sky-400 underline hover:text-sky-300 disabled:opacity-50"
                  >
                    {qaBusyRender === latestSucceededRender.id
                      ? "Analyzing…"
                      : loadingQa
                      ? "Analyzing…"
                      : "Run QA check"}
                  </button>
                )}
              </div>
              {!selectedScriptId || !latestSucceededRender ? (
                <p className="text-xs text-zinc-400">
                  Render a video first, then run a QA check to verify quality,
                  rights and compliance before publishing.
                </p>
              ) : qaReport ? (
                <div className="space-y-2">
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded px-2 py-0.5 font-medium capitalize text-xs ${
                        qaReport.overall_status === "pass"
                          ? "bg-emerald-950 text-emerald-300 border border-emerald-900"
                          : qaReport.overall_status === "warning"
                          ? "bg-amber-950 text-amber-300 border border-amber-900"
                          : "bg-red-950 text-red-300 border border-red-900"
                      }`}
                    >
                      Overall: {qaReport.overall_status}
                    </span>
                    <span className="text-xs text-zinc-500">
                      {qaReport.pass_count} passed · {qaReport.warning_count} warnings · {qaReport.fail_count} failed
                    </span>
                    {qaReport.approved ? (
                      <span className="text-xs text-emerald-400">
                        ✅ Approved for publishing
                      </span>
                    ) : (
                      <span className="text-xs text-red-400">
                        ❌ Not approved — resolve failures first
                      </span>
                    )}
                  </div>
                  {qaReport.checks.map((c) => (
                    <div
                      key={c.check_id}
                      className={`rounded border p-2.5 text-xs ${
                        c.status === "fail"
                          ? "border-red-900/60 bg-red-950/20"
                          : c.status === "warning"
                          ? "border-amber-900/60 bg-amber-950/20"
                          : "border-emerald-900/60 bg-emerald-950/20"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-zinc-200">
                          {c.name}
                        </span>
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] ${
                            c.status === "fail"
                              ? "bg-red-900 text-red-300"
                              : c.status === "warning"
                              ? "bg-amber-900 text-amber-300"
                              : "bg-emerald-900 text-emerald-300"
                          }`}
                        >
                          {c.status}
                        </span>
                      </div>
                      <div className="text-zinc-400 text-[11px] mt-0.5">
                        {c.suggested_fix || "No action required."}
                      </div>
                    </div>
                  ))}
                  <button
                    type="button"
                    disabled={qaBusyRender === latestSucceededRender.id}
                    onClick={() => recheckQa(latestSucceededRender.id)}
                    className="text-xs text-sky-400 underline hover:text-sky-300 disabled:opacity-50"
                  >
                    Recheck after corrections
                  </button>
                </div>
              ) : (
                <p className="text-xs text-zinc-400">
                  No QA report yet. Render a video and run a QA check.
                </p>
              )}
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}

export default function VideoStudioPage() {
  return (
    <AuthGate>
      <VideoStudioContent />
    </AuthGate>
  );
}
