"use client";

/**
 * CreatorOS — Media Studio (Phase 5).
 *
 * Voiceovers, AI images and stock media for a selected Phase 4 script /
 * storyboard. Mirrors the Content Studio layout and error-handling patterns.
 * No video assembly or rendering (that is Phase 6).
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, type MediaAssetItem, type MediaProviderInfo, type MediaRequirements, type ScriptDetail, type StockAssetItem } from "@/lib/api";

type ScriptOption = { id: string; title: string };

export default function MediaStudioPage() {
  const [providers, setProviders] = useState<MediaProviderInfo[]>([]);
  const [scripts, setScripts] = useState<ScriptOption[]>([]);
  const [selectedScriptId, setSelectedScriptId] = useState<string | null>(null);
  const [requirements, setRequirements] = useState<MediaRequirements | null>(null);
  const [stockResults, setStockResults] = useState<StockAssetItem[]>([]);
  const [stockQuery, setStockQuery] = useState("");
  const [loading, setLoading] = useState<Record<string, boolean>>({});
  const [error, setError] = useState<string | null>(null);
  const [flash, setFlash] = useState<{ kind: "success" | "error"; message: string } | null>(null);

  const flashRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const setFlashMsg = (kind: "success" | "error", message: string) => {
    setFlash({ kind, message });
    if (flashRef.current) clearTimeout(flashRef.current);
    flashRef.current = setTimeout(() => setFlash(null), 5000);
  };

  const busy = (key: string) => !!loading[key];

  const loadProviders = useCallback(async () => {
    try {
      const data = await apiFetch<MediaProviderInfo[]>("/media/providers");
      setProviders(data);
    } catch (err) {
      setError(`Failed to load providers: ${(err as Error).message}`);
    }
  }, []);

  const loadScripts = useCallback(async () => {
    try {
      const data = await apiFetch<ScriptDetail[]>("/studio/scripts?limit=50");
      setScripts(
        data
          .filter((s) => s.status === "ready")
          .map((s) => ({ id: s.id, title: s.title }))
      );
    } catch (err) {
      setError(`Failed to load scripts: ${(err as Error).message}`);
    }
  }, []);

  const loadRequirements = useCallback(async (scriptId: string) => {
    setLoading({ ...loading, [scriptId]: true });
    setError(null);
    try {
      const data = await apiFetch<MediaRequirements>(
        `/media/scripts/${scriptId}/assets`
      );
      setRequirements(data);
    } catch (err) {
      setError(`Failed to load media assets: ${(err as Error).message}`);
    } finally {
      setLoading({ ...loading, [scriptId]: false });
    }
  }, [loading]);

  const searchStock = useCallback(
    async (scriptId: string, query: string) => {
      if (!query.trim()) {
        setStockResults([]);
        return;
      }
      setLoading({ ...loading, stock: true });
      try {
        const data = await apiFetch<{
          query: string;
          total: number;
          assets: StockAssetItem[];
        }>(
          `/media/scripts/${scriptId}/stock/search?query=${encodeURIComponent(
            query
          )}&per_page=8`
        );
        setStockResults(data.assets);
      } catch (err) {
        setError(`Stock search failed: ${(err as Error).message}`);
      } finally {
        setLoading({ ...loading, stock: false });
      }
    },
    [loading]
  );

  const generateVoiceover = useCallback(
    async (scriptId: string, sectionId: string) => {
      setLoading({ ...loading, [`tts-${sectionId}`]: true });
      setError(null);
      try {
        await apiFetch(
          `/media/scripts/${scriptId}/voiceover`,
          { method: "POST", body: JSON.stringify({ section_id: sectionId }) }
        );
        setFlashMsg("success", "Voiceover generated.");
        await loadRequirements(scriptId);
      } catch (err) {
        setError(`Voiceover failed: ${(err as Error).message}`);
      } finally {
        setLoading({ ...loading, [`tts-${sectionId}`]: false });
      }
    },
    [loading, loadRequirements]
  );

  const generateImage = useCallback(
    async (scriptId: string, sceneId: string) => {
      setLoading({ ...loading, [`img-${sceneId}`]: true });
      setError(null);
      try {
        await apiFetch(
          `/media/scripts/${scriptId}/scenes/${sceneId}/image`,
          { method: "POST", body: JSON.stringify({ scene_id: sceneId }) }
        );
        setFlashMsg("success", "Image generated.");
        await loadRequirements(scriptId);
      } catch (err) {
        setError(`Image generation failed: ${(err as Error).message}`);
      } finally {
        setLoading({ ...loading, [`img-${sceneId}`]: false });
      }
    },
    [loading, loadRequirements]
  );

  const downloadStock = useCallback(
    async (scriptId: string, sceneId: string | null, asset: StockAssetItem) => {
      setLoading({ ...loading, stock: true });
      setError(null);
      try {
        await apiFetch(
          `/media/scripts/${scriptId}/stock/download`,
          {
            method: "POST",
            body: JSON.stringify({
              scene_id: sceneId,
              asset,
              authorized: true,
            }),
          }
        );
        setFlashMsg("success", "Stock asset downloaded.");
        setStockResults([]);
        await loadRequirements(scriptId);
      } catch (err) {
        setError(`Stock download failed: ${(err as Error).message}`);
      } finally {
        setLoading({ ...loading, stock: false });
      }
    },
    [loading, loadRequirements]
  );

  const regenerateAsset = useCallback(
    async (assetId: string, scriptId: string) => {
      setLoading({ ...loading, [`regen-${assetId}`]: true });
      setError(null);
      try {
        await apiFetch(`/media/assets/${assetId}/regenerate`, {
          method: "POST",
          body: JSON.stringify({}),
        });
        setFlashMsg("success", "Asset regenerated.");
        await loadRequirements(scriptId);
      } catch (err) {
        setError(`Regeneration failed: ${(err as Error).message}`);
      } finally {
        setLoading({ ...loading, [`regen-${assetId}`]: false });
      }
    },
    [loading, loadRequirements]
  );

  const deleteAsset = useCallback(
    async (assetId: string, scriptId: string) => {
      if (!window.confirm("Delete this asset? This cannot be undone.")) return;
      setLoading({ ...loading, [`del-${assetId}`]: true });
      setError(null);
      try {
        await apiFetch(`/media/assets/${assetId}`, { method: "DELETE" });
        setFlashMsg("success", "Asset deleted.");
        await loadRequirements(scriptId);
      } catch (err) {
        setError(`Delete failed: ${(err as Error).message}`);
      } finally {
        setLoading({ ...loading, [`del-${assetId}`]: false });
      }
    },
    [loading, loadRequirements]
  );

  useEffect(() => {
    loadProviders();
    loadScripts();
  }, [loadProviders, loadScripts]);

  const script = scripts.find((s) => s.id === selectedScriptId);
  const sections = requirements?.sections ?? [];
  const scenes = requirements?.scenes ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Media Studio</h1>
        <p className="text-sm text-muted-foreground">
          Generate voiceovers, AI images and stock media for a script&apos;s
          sections and storyboard scenes. Video assembly is Phase 6.
        </p>
      </div>

      {flash && (
        <div
          className={`rounded-md border px-4 py-3 text-sm ${
            flash.kind === "success"
              ? "border-green-200 bg-green-50 text-green-800"
              : "border-red-200 bg-red-50 text-red-800"
          }`}
        >
          {flash.message}
        </div>
      )}
      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Sidebar: providers + script selection */}
        <div className="lg:col-span-3 space-y-4">
          <section className="border rounded-lg p-4">
            <h2 className="text-sm font-semibold mb-3">Providers</h2>
            {providers.length === 0 ? (
              <p className="text-xs text-muted-foreground">Loading…</p>
            ) : (
              <ul className="space-y-2">
                {providers.map((p) => (
                  <li key={`${p.media_type}-${p.name}`} className="text-xs flex justify-between">
                    <span>
                      {p.media_type} · {p.name}
                    </span>
                    <span className={`font-medium ${p.status === "operational" ? "text-green-600" : "text-amber-600"}`}>
                      {p.status}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <p className="text-xs text-muted-foreground mt-2">
              Paid providers are never used without explicit budget approval.
            </p>
          </section>

          <section className="border rounded-lg p-4">
            <h2 className="text-sm font-semibold mb-3">Select script</h2>
            <select
              className="w-full border rounded px-2 py-2 text-sm"
              value={selectedScriptId ?? ""}
              onChange={(e) => setSelectedScriptId(e.target.value || null)}
            >
              <option value="">Choose a ready script…</option>
              {scripts.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.title}
                </option>
              ))}
            </select>
            {scripts.length === 0 && (
              <p className="text-xs text-muted-foreground mt-2">
                No ready scripts. Generate one in Content Studio first.
              </p>
            )}
          </section>
        </div>

        {/* Main: media requirements */}
        <div className="lg:col-span-9">
          {!selectedScriptId ? (
            <p className="text-muted-foreground">Select a script to view its media assets.</p>
          ) : requirements === null ? (
            <p className="text-muted-foreground">Loading media assets…</p>
          ) : (
            <>
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-lg font-semibold">
                  Media for &ldquo;{script?.title}&rdquo;
                </h2>
                <button
                  onClick={() => loadRequirements(selectedScriptId!)}
                  disabled={busy(selectedScriptId!)}
                  className="px-3 py-1 text-sm border rounded disabled:opacity-50"
                >
                  Refresh
                </button>
              </div>

              <section className="border rounded-lg p-4 mb-6">
                <h3 className="text-sm font-semibold mb-3">Voiceovers (narration per section)</h3>
                {sections.length === 0 ? (
                  <p className="text-xs text-muted-foreground">No sections.</p>
                ) : (
                  <div className="space-y-3">
                    {sections.map((sec) => {
                      const asset = sec.asset;
                      const ready = asset?.status === "ready";
                      return (
                        <div
                          key={sec.section_id}
                          className="border rounded-lg p-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
                        >
                          <div>
                            <div className="font-medium">{sec.heading}</div>
                            <div className="text-xs text-muted-foreground truncate max-w-xs sm:max-w-none">
                              {sec.narration_text}
                            </div>
                          </div>
                          <div className="flex items-center gap-2 w-full sm:w-auto">
                            <span className="text-xs font-medium">
                              {ready
                                ? "Ready"
                                : busy(`tts-${sec.section_id}`)
                                ? "Generating…"
                                : "Pending"}
                            </span>
                            {ready && asset && asset.mime_type?.startsWith("audio") && (
                              <audio controls className="h-10" src={asset.storage_url} />
                            )}
                            {!ready && !busy(`tts-${sec.section_id}`) && (
                              <button
                                onClick={() => generateVoiceover(selectedScriptId!, sec.section_id)}
                                disabled={busy(`tts-${sec.section_id}`)}
                                className="px-3 py-1.5 text-sm border rounded disabled:opacity-50 hover:bg-accent"
                              >
                                Generate voiceover
                              </button>
                            )}
                            {ready && asset && (
                              <button
                                onClick={() => regenerateAsset(asset.id, selectedScriptId!)}
                                className="px-3 py-1.5 text-sm border rounded hover:bg-accent"
                              >
                                Regenerate
                              </button>
                            )}
                            {ready && asset && (
                              <button
                                onClick={() => deleteAsset(asset.id, selectedScriptId!)}
                                className="px-3 py-1.5 text-sm border rounded text-red-600 hover:bg-red-50"
                              >
                                Delete
                              </button>
                            )}
                          </div>
                          {asset?.error_message && (
                            <div className="text-xs text-red-600">{asset.error_message}</div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>

              <section className="border rounded-lg p-4 mb-6">
                <h3 className="text-sm font-semibold mb-3">Scene visuals (image / stock per storyboard scene)</h3>
                {scenes.length === 0 ? (
                  <p className="text-xs text-muted-foreground">No storyboard scenes. Generate a storyboard in Content Studio first.</p>
                ) : (
                  <div className="space-y-4">
                    {scenes.map((scene) => {
                      const asset = scene.asset ?? scene.stock_asset;
                      const ready = asset?.status === "ready";
                      return (
                        <div
                          key={scene.scene_id}
                          className="border rounded-lg p-4 flex flex-col sm:flex-row gap-4"
                        >
                          <div className="flex-1">
                            <div className="font-medium">Scene {scene.scene_number}</div>
                            <div className="text-xs text-muted-foreground">
                              {scene.image_prompt || scene.stock_keywords.join(", ")}
                            </div>
                          </div>
                          <div className="flex items-center gap-2 w-full sm:w-auto">
                            {ready && asset && asset.mime_type?.startsWith("image") && (
                              <img
                                src={asset.storage_url}
                                alt={scene.image_prompt ?? "stock"}
                                className="w-32 h-20 object-cover rounded border"
                              />
                            )}
                            <span className="text-xs font-medium">
                              {ready
                                ? "Ready"
                                : busy(`img-${scene.scene_id}`)
                                ? "Generating…"
                                : "Pending"}
                            </span>
                            {!ready && !busy(`img-${scene.scene_id}`) && (
                              <button
                                onClick={() => generateImage(selectedScriptId!, scene.scene_id)}
                                disabled={busy(`img-${scene.scene_id}`)}
                                className="px-3 py-1.5 text-sm border rounded disabled:opacity-50 hover:bg-accent"
                              >
                                Generate image
                              </button>
                            )}
                            {ready && asset && (
                              <>
                                <button
                                  onClick={() => regenerateAsset(asset.id, selectedScriptId!)}
                                  className="px-3 py-1.5 text-sm border rounded hover:bg-accent"
                                >
                                  Regenerate
                                </button>
                                <button
                                  onClick={() => deleteAsset(asset.id, selectedScriptId!)}
                                  className="px-3 py-1.5 text-sm border rounded text-red-600 hover:bg-red-50"
                                >
                                  Delete
                                </button>
                              </>
                            )}
                          </div>
                          {asset?.error_message && (
                            <div className="text-xs text-red-600">{asset.error_message}</div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>

              <section className="border rounded-lg p-4">
                <h3 className="text-sm font-semibold mb-3">Stock media</h3>
                <div className="flex gap-2 mb-3">
                  <input
                    value={stockQuery}
                    onChange={(e) => setStockQuery(e.target.value)}
                    placeholder="Search stock (e.g. passkeys, cybersecurity)"
                    className="flex-1 border rounded px-2 py-2 text-sm"
                  />
                  <button
                    onClick={() =>
                      searchStock(selectedScriptId!, stockQuery)
                    }
                    disabled={busy("stock") || !selectedScriptId}
                    className="px-3 py-2 text-sm border rounded disabled:opacity-50"
                  >
                    Search
                  </button>
                </div>
                {busy("stock") && <p className="text-xs text-muted-foreground">Searching…</p>}
                {stockResults.length === 0 && stockQuery && (
                  <p className="text-xs text-muted-foreground">No stock assets found.</p>
                )}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {stockResults.map((a) => (
                    <div
                      key={a.id}
                      className="border rounded p-3 flex flex-col gap-2"
                    >
                      {a.preview_url && (
                        <img src={a.preview_url} alt={a.title} className="w-full h-24 object-cover rounded border" />
                      )}
                      <div className="text-sm font-medium">{a.title}</div>
                      <div className="text-xs text-muted-foreground">
                        {a.license} · {a.creator ?? "unknown creator"}
                      </div>
                      <button
                        onClick={() =>
                          downloadStock(
                            selectedScriptId!,
                            scenes[0]?.scene_id ?? null,
                            a
                          )
                        }
                        disabled={busy("stock") || !selectedScriptId}
                        className="px-3 py-1.5 text-sm border rounded disabled:opacity-50 hover:bg-accent text-xs"
                      >
                        Select &amp; download
                      </button>
                    </div>
                  ))}
                </div>
                <p className="text-xs text-muted-foreground mt-2">
                  Downloads require explicit authorization; license and creator are
                  recorded as provenance. Unknown licences are never treated as
                  commercial-use permission.
                </p>
              </section>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
