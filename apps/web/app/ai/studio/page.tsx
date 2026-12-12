"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import AuthGate from "@/components/AuthGate";
import MetadataEditor from "@/components/studio/MetadataEditor";
import ResearchInspector from "@/components/studio/ResearchInspector";
import ScriptEditor from "@/components/studio/ScriptEditor";
import StoryboardEditor from "@/components/studio/StoryboardEditor";
import VersionHistoryPanel from "@/components/studio/VersionHistoryPanel";
import {
  apiFetch,
  type ContentStrategy,
  type ResearchBundle,
  type ResearchedTopicItem,
  type ScriptDetail,
  type ScriptVersionItem,
  type StudioPlatformRule,
  type VersionCompareResult,
} from "@/lib/api";

type Tab = "script" | "storyboard" | "metadata" | "versions";

function StudioContent() {
  const queryClient = useQueryClient();

  const [selectedReportId, setSelectedReportId] = useState("");
  const [platform, setPlatform] = useState<"youtube_long" | "youtube_shorts" | "instagram_reels">("youtube_long");
  const [contentFormat, setContentFormat] = useState("deep_dive_explainer");
  const [durationSeconds, setDurationSeconds] = useState(480);
  const [targetAudience, setTargetAudience] = useState("Curious learners");
  const [tone, setTone] = useState("Clear and analytical");
  const [language, setLanguage] = useState("English");
  const [objective, setObjective] = useState("Explain the topic accurately with clear takeaways");
  const [ctaPreference, setCtaPreference] = useState("Invite viewers to comment with questions");
  const [instructions, setInstructions] = useState("");

  const [strategy, setStrategy] = useState<ContentStrategy | null>(null);
  const [activeScriptId, setActiveScriptId] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("script");
  const [notice, setNotice] = useState("");
  const [pollCount, setPollCount] = useState(0);
  const [compareResult, setCompareResult] = useState<VersionCompareResult | undefined>(undefined);

  const platformRules = useQuery({
    queryKey: ["studio-platforms"],
    queryFn: () => apiFetch<StudioPlatformRule[]>("/studio/platforms"),
  });

  const researchedTopics = useQuery({
    queryKey: ["studio-researched-topics"],
    queryFn: () => apiFetch<ResearchedTopicItem[]>("/studio/researched-topics"),
  });

  const existingScripts = useQuery({
    queryKey: ["studio-scripts"],
    queryFn: () => apiFetch<ScriptDetail[]>("/studio/scripts"),
  });

  const researchBundle = useQuery({
    queryKey: ["studio-research-bundle", selectedReportId],
    queryFn: () => apiFetch<ResearchBundle>(`/studio/research/${selectedReportId}`),
    enabled: Boolean(selectedReportId),
  });

  const scriptDetail = useQuery({
    queryKey: ["studio-script", activeScriptId],
    queryFn: () => apiFetch<ScriptDetail>(`/studio/scripts/${activeScriptId}`),
    enabled: Boolean(activeScriptId),
    refetchInterval: (query) => {
      const st = String(query.state.data?.status || "");
      if (["queued", "running"].includes(st) && pollCount < 45) {
        setPollCount((c) => c + 1);
        return 2000;
      }
      return false;
    },
  });

  const versionsQuery = useQuery({
    queryKey: ["studio-versions", activeScriptId],
    queryFn: () => apiFetch<ScriptVersionItem[]>(`/studio/scripts/${activeScriptId}/versions`),
    enabled: Boolean(activeScriptId && scriptDetail.data?.status === "ready"),
  });

  const activeRule = (platformRules.data || []).find((r) => r.platform === platform);

  const flash = (msg: string) => {
    setNotice(msg);
  };

  const strategyMutation = useMutation({
    mutationFn: () =>
      apiFetch<ContentStrategy>("/studio/strategies", {
        method: "POST",
        body: JSON.stringify({
          research_report_id: selectedReportId,
          platform,
          content_format: contentFormat,
          target_audience: targetAudience,
          target_duration_seconds: durationSeconds,
          tone,
          language,
          content_objective: objective,
          cta_preference: ctaPreference || null,
          custom_instructions: instructions || null,
        }),
      }),
    onSuccess: (data) => {
      setStrategy(data);
      flash("Strategy generated.");
    },
  });

  const regenStrategyMutation = useMutation({
    mutationFn: () =>
      apiFetch<ContentStrategy>(`/studio/strategies/${strategy?.id}/regenerate`, { method: "POST" }),
    onSuccess: (data) => {
      setStrategy(data);
      flash("Strategy regenerated.");
    },
  });

  const hooksMutation = useMutation({
    mutationFn: () =>
      apiFetch<ContentStrategy>(`/studio/strategies/${strategy?.id}/hooks`, {
        method: "POST",
        body: JSON.stringify({ count: 5 }),
      }),
    onSuccess: (data) => {
      setStrategy(data);
      flash("Hook alternatives generated.");
    },
  });

  const regenHookMutation = useMutation({
    mutationFn: (hookId: string) =>
      apiFetch<ContentStrategy>(`/studio/strategies/${strategy?.id}/hooks/regenerate`, {
        method: "POST",
        body: JSON.stringify({ hook_id: hookId }),
      }),
    onSuccess: (data) => {
      setStrategy(data);
      flash("Hook regenerated.");
    },
  });

  const selectHookMutation = useMutation({
    mutationFn: (hookId: string) =>
      apiFetch<ContentStrategy>(`/studio/strategies/${strategy?.id}/hooks/select`, {
        method: "POST",
        body: JSON.stringify({ hook_id: hookId }),
      }),
    onSuccess: (data) => {
      setStrategy(data);
      flash("Hook selected.");
    },
  });

  const createScriptMutation = useMutation({
    mutationFn: () =>
      apiFetch<ScriptDetail>("/studio/scripts", {
        method: "POST",
        body: JSON.stringify({
          research_report_id: selectedReportId,
          strategy_id: strategy?.id || null,
          platform,
          content_format: contentFormat,
          target_audience: targetAudience,
          target_duration_seconds: durationSeconds,
          tone,
          language,
          content_objective: objective,
          cta_preference: ctaPreference || null,
          custom_instructions: instructions || null,
          chosen_hook_id: strategy?.selected_hook?.hook_id || null,
        }),
      }),
    onSuccess: (data) => {
      setPollCount(0);
      setActiveScriptId(data.id);
      setTab("script");
      queryClient.invalidateQueries({ queryKey: ["studio-scripts"] });
      flash("Script generation started.");
    },
  });

  const retryScriptMutation = useMutation({
    mutationFn: (id: string) => apiFetch<ScriptDetail>(`/studio/scripts/${id}/retry`, { method: "POST" }),
    onSuccess: (data) => {
      setPollCount(0);
      setActiveScriptId(data.id);
      flash("Retrying script generation.");
    },
  });

  const refreshScript = () => {
    queryClient.invalidateQueries({ queryKey: ["studio-script", activeScriptId] });
    queryClient.invalidateQueries({ queryKey: ["studio-versions", activeScriptId] });
  };

  const updateTitleMutation = useMutation({
    mutationFn: (title: string) =>
      apiFetch<ScriptDetail>(`/studio/scripts/${activeScriptId}`, {
        method: "PATCH",
        body: JSON.stringify({ title, expected_revision: scriptDetail.data?.revision }),
      }),
    onSuccess: () => {
      refreshScript();
      flash("Title updated.");
    },
  });

  const reorderMutation = useMutation({
    mutationFn: (orderedIds: string[]) =>
      apiFetch<ScriptDetail>(`/studio/scripts/${activeScriptId}`, {
        method: "PATCH",
        body: JSON.stringify({ section_order: orderedIds, expected_revision: scriptDetail.data?.revision }),
      }),
    onSuccess: () => {
      refreshScript();
      flash("Section order updated.");
    },
  });

  const editSectionMutation = useMutation({
    mutationFn: ({ sectionId, patch }: { sectionId: string; patch: Record<string, unknown> }) =>
      apiFetch<ScriptDetail>(`/studio/scripts/${activeScriptId}/sections/${sectionId}`, {
        method: "PATCH",
        body: JSON.stringify({ ...patch, expected_revision: scriptDetail.data?.revision }),
      }),
    onSuccess: () => {
      refreshScript();
      flash("Section saved.");
    },
  });

  const regenSectionMutation = useMutation({
    mutationFn: ({ sectionId, action, notes }: { sectionId: string; action: string; notes: string }) =>
      apiFetch<ScriptDetail>(`/studio/scripts/${activeScriptId}/sections/${sectionId}/regenerate`, {
        method: "POST",
        body: JSON.stringify({
          action,
          instructions: notes || null,
          expected_revision: scriptDetail.data?.revision,
        }),
      }),
    onSuccess: () => {
      refreshScript();
      flash("Section regenerated without altering other sections.");
    },
  });

  const saveVersionMutation = useMutation({
    mutationFn: (summary: string) =>
      apiFetch(`/studio/scripts/${activeScriptId}/versions`, {
        method: "POST",
        body: JSON.stringify({
          change_summary: summary,
          expected_revision: scriptDetail.data?.revision,
        }),
      }),
    onSuccess: () => {
      refreshScript();
      flash("New version saved.");
    },
  });

  const restoreVersionMutation = useMutation({
    mutationFn: (versionNumber: number) =>
      apiFetch(`/studio/scripts/${activeScriptId}/versions/${versionNumber}/restore`, {
        method: "POST",
      }),
    onSuccess: () => {
      refreshScript();
      flash("Restored older version into a new editable draft.");
    },
  });

  const compareMutation = useMutation({
    mutationFn: ({ fromV, toV }: { fromV: number; toV: number }) =>
      apiFetch<VersionCompareResult>(
        `/studio/scripts/${activeScriptId}/versions/compare?from_version=${fromV}&to_version=${toV}`
      ),
    onSuccess: (res) => setCompareResult(res),
  });

  const genStoryboardMutation = useMutation({
    mutationFn: () =>
      apiFetch(`/studio/scripts/${activeScriptId}/storyboard`, {
        method: "POST",
        body: JSON.stringify({}),
      }),
    onSuccess: () => {
      refreshScript();
      flash("Storyboard generated.");
    },
  });

  const editSceneMutation = useMutation({
    mutationFn: ({ sceneId, patch }: { sceneId: string; patch: Record<string, unknown> }) =>
      apiFetch(`/studio/scripts/${activeScriptId}/storyboard/${sceneId}`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      }),
    onSuccess: () => {
      refreshScript();
      flash("Scene updated.");
    },
  });

  const regenSceneMutation = useMutation({
    mutationFn: ({ sceneId, notes }: { sceneId: string; notes: string }) =>
      apiFetch(`/studio/scripts/${activeScriptId}/storyboard/${sceneId}/regenerate`, {
        method: "POST",
        body: JSON.stringify({ instructions: notes }),
      }),
    onSuccess: () => {
      refreshScript();
      flash("Scene regenerated.");
    },
  });

  const genMetadataMutation = useMutation({
    mutationFn: () =>
      apiFetch(`/studio/scripts/${activeScriptId}/metadata`, {
        method: "POST",
        body: JSON.stringify({}),
      }),
    onSuccess: () => {
      refreshScript();
      flash("Platform metadata generated.");
    },
  });

  const editMetadataMutation = useMutation({
    mutationFn: (patch: Record<string, unknown>) =>
      apiFetch(`/studio/scripts/${activeScriptId}/metadata`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      }),
    onSuccess: () => {
      refreshScript();
      flash("Metadata saved.");
    },
  });

  const anyBusy =
    strategyMutation.isPending ||
    regenStrategyMutation.isPending ||
    hooksMutation.isPending ||
    regenHookMutation.isPending ||
    createScriptMutation.isPending ||
    updateTitleMutation.isPending ||
    editSectionMutation.isPending ||
    regenSectionMutation.isPending ||
    saveVersionMutation.isPending ||
    restoreVersionMutation.isPending ||
    genStoryboardMutation.isPending ||
    editSceneMutation.isPending ||
    regenSceneMutation.isPending ||
    genMetadataMutation.isPending ||
    editMetadataMutation.isPending;

  const activeError =
    strategyMutation.error ||
    regenStrategyMutation.error ||
    hooksMutation.error ||
    createScriptMutation.error ||
    editSectionMutation.error ||
    regenSectionMutation.error ||
    saveVersionMutation.error ||
    genStoryboardMutation.error ||
    genMetadataMutation.error;

  return (
    <main className="mx-auto max-w-6xl px-6 py-10 space-y-8">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Content Studio</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Transform researched topics into grounded strategies, versioned scripts, storyboards, and metadata.
          </p>
        </div>
        {notice && (
          <p role="status" className="rounded border border-emerald-900 bg-emerald-950/30 px-3 py-1.5 text-xs text-emerald-300">
            {notice}
          </p>
        )}
      </header>

      {activeError && (
        <div role="alert" className="rounded border border-red-900 bg-red-950/30 p-3 text-sm text-red-300">
          {activeError.message}
        </div>
      )}

      {/* Step 1 & 2: Research Selection + Configuration */}
      <section className="grid gap-6 md:grid-cols-2">
        <div className="space-y-4 rounded-lg border border-zinc-800 p-5">
          <h2 className="text-sm font-medium uppercase tracking-wide text-zinc-500">
            1. Select researched topic &amp; configure
          </h2>

          <label className="block text-sm">
            Researched topic
            <select
              className="mt-1 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm"
              value={selectedReportId}
              onChange={(e) => {
                setSelectedReportId(e.target.value);
                setStrategy(null);
              }}
            >
              <option value="">Select a researched topic</option>
              {(researchedTopics.data || []).map((item) => (
                <option key={item.research_report_id} value={item.research_report_id}>
                  {item.topic_title} ({item.sources_count} sources, {item.supported_claims_count} supported)
                </option>
              ))}
            </select>
          </label>

          {(researchedTopics.data?.length || 0) === 0 && !researchedTopics.isLoading && (
            <p className="text-xs text-zinc-500">
              No completed research reports yet. Run research in /ai/discovery first.
            </p>
          )}

          <div className="grid gap-3 grid-cols-2">
            <label className="block text-xs">
              Platform
              <select
                className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-2 text-sm"
                value={platform}
                onChange={(e) => {
                  const next = e.target.value as "youtube_long" | "youtube_shorts" | "instagram_reels";
                  setPlatform(next);
                  const rule = (platformRules.data || []).find((r) => r.platform === next);
                  if (rule) {
                    setContentFormat(rule.default_format);
                    setDurationSeconds(rule.duration_presets_seconds[0]);
                  }
                }}
              >
                <option value="youtube_long">YouTube Long-form</option>
                <option value="youtube_shorts">YouTube Shorts</option>
                <option value="instagram_reels">Instagram Reels</option>
              </select>
            </label>

            <label className="block text-xs">
              Format
              <select
                className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-2 text-sm"
                value={contentFormat}
                onChange={(e) => setContentFormat(e.target.value)}
              >
                {(activeRule?.supported_formats || [contentFormat]).map((fmt) => (
                  <option key={fmt} value={fmt}>{fmt}</option>
                ))}
              </select>
            </label>
          </div>

          <div className="space-y-1">
            <span className="text-xs text-zinc-400">Duration presets</span>
            <div className="flex flex-wrap gap-2">
              {(activeRule?.duration_presets_seconds || [30, 60, 300]).map((sec) => (
                <button
                  key={sec}
                  type="button"
                  onClick={() => setDurationSeconds(sec)}
                  className={`rounded border px-2.5 py-1 text-xs ${
                    durationSeconds === sec
                      ? "border-zinc-100 bg-zinc-100 text-zinc-900"
                      : "border-zinc-700 text-zinc-300"
                  }`}
                >
                  {sec >= 60 ? `${Math.round(sec / 60)}m` : `${sec}s`}
                </button>
              ))}
              <input
                type="number"
                aria-label="Custom duration seconds"
                className="w-24 rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs"
                value={durationSeconds}
                onChange={(e) => setDurationSeconds(Number(e.target.value))}
              />
            </div>
          </div>

          <div className="grid gap-3 md:grid-cols-3">
            <label className="block text-xs">
              Audience
              <input
                className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                value={targetAudience}
                onChange={(e) => setTargetAudience(e.target.value)}
              />
            </label>
            <label className="block text-xs">
              Tone
              <input
                className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                value={tone}
                onChange={(e) => setTone(e.target.value)}
              />
            </label>
            <label className="block text-xs">
              Language
              <input
                className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
              />
            </label>
          </div>

          <label className="block text-xs">
            Objective
            <input
              className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
              value={objective}
              onChange={(e) => setObjective(e.target.value)}
            />
          </label>
          <label className="block text-xs">
            CTA preference &amp; custom instructions
            <input
              className="mt-1 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-sm"
              value={ctaPreference}
              onChange={(e) => setCtaPreference(e.target.value)}
            />
            <textarea
              rows={2}
              className="mt-2 w-full rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-xs"
              placeholder="Optional instructions..."
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
            />
          </label>

          <div className="flex flex-wrap gap-2">
            <button
              disabled={!selectedReportId || anyBusy}
              onClick={() => strategyMutation.mutate()}
              className="rounded-md bg-zinc-100 px-3 py-2 text-xs font-medium text-zinc-900 disabled:opacity-40"
            >
              {strategyMutation.isPending ? "Generating strategy..." : "Generate strategy"}
            </button>
            <button
              disabled={!selectedReportId || anyBusy}
              onClick={() => createScriptMutation.mutate()}
              className="rounded-md border border-zinc-600 px-3 py-2 text-xs font-medium text-zinc-100 hover:border-zinc-400 disabled:opacity-40"
            >
              {createScriptMutation.isPending ? "Starting script..." : "Generate full script"}
            </button>
          </div>
        </div>

        <div className="space-y-4">
          {researchBundle.data ? (
            <ResearchInspector bundle={researchBundle.data} />
          ) : (
            <div className="rounded-lg border border-zinc-800 p-5 text-sm text-zinc-500">
              Select a researched topic to inspect its summary, claims, and source references before generating.
            </div>
          )}

          {(existingScripts.data?.length || 0) > 0 && (
            <div className="rounded-lg border border-zinc-800 p-4 space-y-2">
              <h3 className="text-xs font-medium uppercase tracking-wide text-zinc-500">
                Existing scripts
              </h3>
              <div className="space-y-1">
                {existingScripts.data?.slice(0, 8).map((sc) => (
                  <button
                    key={sc.id}
                    onClick={() => {
                      setActiveScriptId(sc.id);
                      setSelectedReportId(sc.research_report_id);
                    }}
                    className={`flex w-full items-center justify-between rounded border px-3 py-2 text-left text-xs ${
                      activeScriptId === sc.id ? "border-zinc-400 bg-zinc-900" : "border-zinc-800"
                    }`}
                  >
                    <span className="truncate font-medium">{sc.title}</span>
                    <span className="ml-2 text-zinc-400">
                      {sc.platform} · v{sc.current_version_number} · {sc.status}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Step 3 & 4: Strategy & Hooks */}
      {strategy && (
        <section className="rounded-lg border border-zinc-800 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-medium uppercase tracking-wide text-zinc-500">
              2. Content strategy &amp; hook selection
            </h2>
            <div className="flex gap-2">
              <button
                disabled={anyBusy}
                onClick={() => regenStrategyMutation.mutate()}
                className="rounded border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200 disabled:opacity-40"
              >
                Regenerate strategy
              </button>
              <button
                disabled={anyBusy}
                onClick={() => hooksMutation.mutate()}
                className="rounded bg-zinc-100 px-3 py-1.5 text-xs font-medium text-zinc-900 disabled:opacity-40"
              >
                {strategy.hooks.length ? "Regenerate hooks" : "Generate hooks"}
              </button>
            </div>
          </div>

          <div className="grid gap-3 md:grid-cols-3 text-xs">
            <div className="rounded border border-zinc-800 p-3">
              <p className="text-zinc-500">Primary angle</p>
              <p className="mt-1 text-zinc-200">{strategy.primary_angle}</p>
            </div>
            <div className="rounded border border-zinc-800 p-3">
              <p className="text-zinc-500">Audience problem</p>
              <p className="mt-1 text-zinc-200">{strategy.audience_problem}</p>
            </div>
            <div className="rounded border border-zinc-800 p-3">
              <p className="text-zinc-500">Core message &amp; differentiation</p>
              <p className="mt-1 text-zinc-200">{strategy.core_message}</p>
              <p className="mt-1 text-zinc-400">{strategy.differentiation}</p>
            </div>
          </div>

          {strategy.hooks.length > 0 && (
            <div className="grid gap-3 md:grid-cols-2">
              {strategy.hooks.map((h) => {
                const isSelected = strategy.selected_hook?.hook_id === h.hook_id;
                return (
                  <div
                    key={h.hook_id}
                    className={`rounded border p-3 text-xs space-y-2 ${
                      isSelected ? "border-emerald-600 bg-emerald-950/20" : "border-zinc-800"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="rounded border border-zinc-700 px-1.5 py-0.5 text-zinc-300">
                        {h.hook_type}
                      </span>
                      <div className="flex gap-2">
                        <button
                          disabled={anyBusy}
                          onClick={() => regenHookMutation.mutate(h.hook_id)}
                          className="text-sky-400 underline"
                        >
                          Regenerate
                        </button>
                        <button
                          disabled={anyBusy}
                          onClick={() => selectHookMutation.mutate(h.hook_id)}
                          className="text-emerald-400 underline"
                        >
                          {isSelected ? "Selected" : "Select"}
                        </button>
                      </div>
                    </div>
                    <p className="text-sm text-zinc-100">{h.hook_text}</p>
                    <p className="text-zinc-400">{h.topic_fit_reason}</p>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      )}

      {/* Step 5-9: Script / Storyboard / Metadata / Versions Workspace */}
      {scriptDetail.data && (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-800 pb-3">
            <div className="flex gap-2">
              {(["script", "storyboard", "metadata", "versions"] as Tab[]).map((t) => (
                <button
                  key={t}
                  onClick={() => setTab(t)}
                  className={`rounded-md px-3 py-1.5 text-xs font-medium capitalize ${
                    tab === t ? "bg-zinc-100 text-zinc-900" : "border border-zinc-800 text-zinc-300"
                  }`}
                >
                  {t}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-3 text-xs text-zinc-400">
              <span>Status: {scriptDetail.data.status}</span>
              {scriptDetail.data.status === "failed" && scriptDetail.data.attempt < 2 && (
                <button
                  onClick={() => retryScriptMutation.mutate(scriptDetail.data.id)}
                  className="rounded border border-zinc-700 px-2.5 py-1 text-zinc-200"
                >
                  Retry failed script
                </button>
              )}
            </div>
          </div>

          {scriptDetail.data.error_code && (
            <p className="text-sm text-red-400">
              {scriptDetail.data.error_code}: {scriptDetail.data.error_message}
            </p>
          )}

          {["queued", "running"].includes(scriptDetail.data.status) && (
            <p className="text-sm text-amber-300">Generating structured script...</p>
          )}

          {scriptDetail.data.status === "ready" && tab === "script" && (
            <ScriptEditor
              script={scriptDetail.data}
              busy={anyBusy}
              onUpdateTitle={(title) => updateTitleMutation.mutate(title)}
              onReorderSections={(ids) => reorderMutation.mutate(ids)}
              onSaveSection={(sectionId, patch) =>
                editSectionMutation.mutate({ sectionId, patch })
              }
              onRegenSection={(sectionId, action, notes) =>
                regenSectionMutation.mutate({ sectionId, action, notes })
              }
              onSaveVersion={(summary) => saveVersionMutation.mutate(summary)}
            />
          )}

          {scriptDetail.data.status === "ready" && tab === "storyboard" && (
            <StoryboardEditor
              scenes={scriptDetail.data.storyboard_scenes || []}
              busy={anyBusy}
              onGenerate={() => genStoryboardMutation.mutate()}
              onSaveScene={(sceneId, patch) =>
                editSceneMutation.mutate({ sceneId, patch })
              }
              onRegenScene={(sceneId, notes) =>
                regenSceneMutation.mutate({ sceneId, notes })
              }
            />
          )}

          {scriptDetail.data.status === "ready" && tab === "metadata" && (
            <MetadataEditor
              platform={scriptDetail.data.platform}
              metadata={scriptDetail.data.metadata}
              busy={anyBusy}
              onGenerate={() => genMetadataMutation.mutate()}
              onSave={(patch) => editMetadataMutation.mutate(patch)}
            />
          )}

          {scriptDetail.data.status === "ready" && tab === "versions" && (
            <VersionHistoryPanel
              versions={versionsQuery.data || []}
              currentVersion={scriptDetail.data.current_version_number}
              compareResult={compareResult}
              busy={anyBusy}
              onRestore={(v) => restoreVersionMutation.mutate(v)}
              onCompare={(fromV, toV) => compareMutation.mutate({ fromV, toV })}
            />
          )}
        </section>
      )}
    </main>
  );
}

export default function Page() {
  return (
    <AuthGate>
      <StudioContent />
    </AuthGate>
  );
}
