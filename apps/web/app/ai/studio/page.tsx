"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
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
  type OllamaStatus,
  type ProviderStatus,
  type ResearchBundle,
  type ResearchedTopicItem,
  type ScriptDetail,
  type ScriptVersionItem,
  type StudioPlatformRule,
  type VersionCompareResult,
} from "@/lib/api";

type Tab = "script" | "storyboard" | "metadata" | "versions";

type StudioErrorState = {
  title: string;
  message: string;
  retry?: () => void;
};

const FORMAT_LABELS: Record<string, string> = {
  deep_dive_explainer: "Deep-dive explainer",
  tutorial: "Step-by-step tutorial",
  case_study: "Case study",
  commentary: "Analytical commentary",
  vertical_short: "Vertical short",
  quick_fact: "Quick fact",
  mini_breakdown: "Mini breakdown",
  reel_story: "Reel story",
  carousel_narration: "Carousel narration",
  quick_breakdown: "Quick breakdown",
};

const PLATFORM_LABELS: Record<string, string> = {
  youtube_long: "YouTube Long-form",
  youtube_shorts: "YouTube Shorts",
  instagram_reels: "Instagram Reels",
};

const HOOK_TYPE_LABELS: Record<string, string> = {
  curiosity: "Curiosity",
  contrarian: "Contrarian",
  problem_focused: "Problem-focused",
  story_driven: "Story-driven",
  surprising_fact: "Surprising fact",
  question: "Question",
  direct_benefit: "Direct benefit",
};

function formatDurationLabel(seconds: number): string {
  if (seconds >= 120 && seconds % 60 === 0) {
    return `${seconds / 60}m`;
  }
  return `${seconds}s`;
}

function friendlyFormat(fmt: string, labels?: Record<string, string>): string {
  if (labels && labels[fmt]) return labels[fmt];
  if (FORMAT_LABELS[fmt]) return FORMAT_LABELS[fmt];
  return fmt.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

function StudioContent() {
  const queryClient = useQueryClient();

  const [selectedReportId, setSelectedReportId] = useState("");
  const [platform, setPlatform] = useState<"youtube_long" | "youtube_shorts" | "instagram_reels">("youtube_shorts");
  const [contentFormat, setContentFormat] = useState("vertical_short");
  const [durationSeconds, setDurationSeconds] = useState(45);
  const [customDurationOpen, setCustomDurationOpen] = useState(false);
  const [hookCount, setHookCount] = useState(3);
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
  const [errorState, setErrorState] = useState<StudioErrorState | null>(null);
  const [pollCount, setPollCount] = useState(0);
  const [compareResult, setCompareResult] = useState<VersionCompareResult | undefined>(undefined);

  const ollamaStatus = useQuery({
    queryKey: ["studio-ollama-status"],
    queryFn: () => apiFetch<OllamaStatus>("/ai/ollama/status"),
    retry: 1,
  });

  const providersQuery = useQuery({
    queryKey: ["studio-providers"],
    queryFn: () => apiFetch<ProviderStatus[]>("/ai/providers"),
    retry: 1,
  });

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
  const presetDurations = activeRule?.duration_presets_seconds || (
    platform === "youtube_long"
      ? [300, 480, 720, 1200]
      : platform === "instagram_reels"
      ? [30, 45, 60, 90]
      : [30, 45, 60]
  );
  const isCustomDuration = customDurationOpen || !presetDurations.includes(durationSeconds);
  const selectedTopic = (researchedTopics.data || []).find(
    (item) => item.research_report_id === selectedReportId
  );

  const beginAction = () => {
    setErrorState(null);
    setNotice("");
  };

  const failAction = (title: string, err: unknown, retry?: () => void) => {
    setNotice("");
    const msg = err instanceof Error ? err.message : "Request failed";
    setErrorState({ title, message: msg, retry });
  };

  const flashSuccess = (msg: string) => {
    setErrorState(null);
    setNotice(msg);
  };

  const refreshScript = () => {
    queryClient.invalidateQueries({ queryKey: ["studio-script", activeScriptId] });
    queryClient.invalidateQueries({ queryKey: ["studio-versions", activeScriptId] });
    queryClient.invalidateQueries({ queryKey: ["studio-scripts"] });
  };

  const strategyMutation = useMutation({
    onMutate: beginAction,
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
      flashSuccess("Content strategy generated.");
    },
    onError: (err) => failAction("Strategy generation failed", err, () => strategyMutation.mutate()),
  });

  const regenStrategyMutation = useMutation({
    onMutate: beginAction,
    mutationFn: () =>
      apiFetch<ContentStrategy>(`/studio/strategies/${strategy?.id}/regenerate`, { method: "POST" }),
    onSuccess: (data) => {
      setStrategy(data);
      flashSuccess("Strategy regenerated.");
    },
    onError: (err) => failAction("Strategy regeneration failed", err, () => regenStrategyMutation.mutate()),
  });

  const hooksMutation = useMutation({
    onMutate: beginAction,
    mutationFn: () =>
      apiFetch<ContentStrategy>(`/studio/strategies/${strategy?.id}/hooks`, {
        method: "POST",
        body: JSON.stringify({ count: hookCount }),
      }),
    onSuccess: (data) => {
      setStrategy(data);
      flashSuccess(`${data.hooks.length} hook alternatives generated.`);
    },
    onError: (err) => failAction("Hook generation failed", err, () => hooksMutation.mutate()),
  });

  const regenHookMutation = useMutation({
    onMutate: beginAction,
    mutationFn: (hookId: string) =>
      apiFetch<ContentStrategy>(`/studio/strategies/${strategy?.id}/hooks/regenerate`, {
        method: "POST",
        body: JSON.stringify({ hook_id: hookId }),
      }),
    onSuccess: (data) => {
      setStrategy(data);
      flashSuccess("Hook regenerated.");
    },
    onError: (err) => failAction("Hook regeneration failed", err),
  });

  const selectHookMutation = useMutation({
    onMutate: beginAction,
    mutationFn: (hookId: string) =>
      apiFetch<ContentStrategy>(`/studio/strategies/${strategy?.id}/hooks/select`, {
        method: "POST",
        body: JSON.stringify({ hook_id: hookId }),
      }),
    onSuccess: (data) => {
      setStrategy(data);
      flashSuccess("Hook selected for script generation.");
    },
    onError: (err) => failAction("Hook selection failed", err),
  });

  const createScriptMutation = useMutation({
    onMutate: beginAction,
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
      if (data.status === "failed") {
        setErrorState({
          title: "Script generation failed",
          message: data.error_message || data.error_code || "Script generation did not succeed.",
          retry: data.attempt < 2 ? () => retryScriptMutation.mutate(data.id) : () => createScriptMutation.mutate(),
        });
        setNotice("");
      } else if (data.status === "ready") {
        flashSuccess("Grounded script ready.");
      } else {
        flashSuccess("Script generation queued.");
      }
    },
    onError: (err) => failAction("Script generation failed", err, () => createScriptMutation.mutate()),
  });

  const retryScriptMutation = useMutation({
    onMutate: beginAction,
    mutationFn: (id: string) => apiFetch<ScriptDetail>(`/studio/scripts/${id}/retry`, { method: "POST" }),
    onSuccess: (data) => {
      setPollCount(0);
      setActiveScriptId(data.id);
      if (data.status === "failed") {
        setErrorState({
          title: "Script retry failed",
          message: data.error_message || data.error_code || "Retry failed.",
        });
      } else {
        flashSuccess("Retrying script generation.");
      }
    },
    onError: (err) => failAction("Script retry failed", err),
  });

  const updateTitleMutation = useMutation({
    onMutate: beginAction,
    mutationFn: (title: string) =>
      apiFetch<ScriptDetail>(`/studio/scripts/${activeScriptId}`, {
        method: "PATCH",
        body: JSON.stringify({ title, expected_revision: scriptDetail.data?.revision }),
      }),
    onSuccess: () => {
      refreshScript();
      flashSuccess("Title updated.");
    },
    onError: (err) => failAction("Title update failed", err),
  });

  const reorderMutation = useMutation({
    onMutate: beginAction,
    mutationFn: (orderedIds: string[]) =>
      apiFetch<ScriptDetail>(`/studio/scripts/${activeScriptId}`, {
        method: "PATCH",
        body: JSON.stringify({ section_order: orderedIds, expected_revision: scriptDetail.data?.revision }),
      }),
    onSuccess: () => {
      refreshScript();
      flashSuccess("Section order updated.");
    },
    onError: (err) => failAction("Section reorder failed", err),
  });

  const editSectionMutation = useMutation({
    onMutate: beginAction,
    mutationFn: ({ sectionId, patch }: { sectionId: string; patch: Record<string, unknown> }) =>
      apiFetch<ScriptDetail>(`/studio/scripts/${activeScriptId}/sections/${sectionId}`, {
        method: "PATCH",
        body: JSON.stringify({ ...patch, expected_revision: scriptDetail.data?.revision }),
      }),
    onSuccess: () => {
      refreshScript();
      flashSuccess("Section edits saved.");
    },
    onError: (err) => failAction("Section save failed", err),
  });

  const regenSectionMutation = useMutation({
    onMutate: beginAction,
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
      flashSuccess("Selected section regenerated without altering other sections.");
    },
    onError: (err) => failAction("Section regeneration failed", err),
  });

  const saveVersionMutation = useMutation({
    onMutate: beginAction,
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
      flashSuccess("New version saved.");
    },
    onError: (err) => failAction("Saving version failed", err),
  });

  const restoreVersionMutation = useMutation({
    onMutate: beginAction,
    mutationFn: (versionNumber: number) =>
      apiFetch(`/studio/scripts/${activeScriptId}/versions/${versionNumber}/restore`, {
        method: "POST",
      }),
    onSuccess: () => {
      refreshScript();
      flashSuccess("Restored older version into a new editable draft.");
    },
    onError: (err) => failAction("Version restore failed", err),
  });

  const compareMutation = useMutation({
    onMutate: beginAction,
    mutationFn: ({ fromV, toV }: { fromV: number; toV: number }) =>
      apiFetch<VersionCompareResult>(
        `/studio/scripts/${activeScriptId}/versions/compare?from_version=${fromV}&to_version=${toV}`
      ),
    onSuccess: (res) => setCompareResult(res),
    onError: (err) => failAction("Version compare failed", err),
  });

  const genStoryboardMutation = useMutation({
    onMutate: beginAction,
    mutationFn: () =>
      apiFetch(`/studio/scripts/${activeScriptId}/storyboard`, {
        method: "POST",
        body: JSON.stringify({}),
      }),
    onSuccess: () => {
      refreshScript();
      flashSuccess("Storyboard generated.");
    },
    onError: (err) => failAction("Storyboard generation failed", err, () => genStoryboardMutation.mutate()),
  });

  const editSceneMutation = useMutation({
    onMutate: beginAction,
    mutationFn: ({ sceneId, patch }: { sceneId: string; patch: Record<string, unknown> }) =>
      apiFetch(`/studio/scripts/${activeScriptId}/storyboard/${sceneId}`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      }),
    onSuccess: () => {
      refreshScript();
      flashSuccess("Scene updated.");
    },
    onError: (err) => failAction("Scene update failed", err),
  });

  const regenSceneMutation = useMutation({
    onMutate: beginAction,
    mutationFn: ({ sceneId, notes }: { sceneId: string; notes: string }) =>
      apiFetch(`/studio/scripts/${activeScriptId}/storyboard/${sceneId}/regenerate`, {
        method: "POST",
        body: JSON.stringify({ instructions: notes }),
      }),
    onSuccess: () => {
      refreshScript();
      flashSuccess("Scene regenerated.");
    },
    onError: (err) => failAction("Scene regeneration failed", err),
  });

  const genMetadataMutation = useMutation({
    onMutate: beginAction,
    mutationFn: () =>
      apiFetch(`/studio/scripts/${activeScriptId}/metadata`, {
        method: "POST",
        body: JSON.stringify({}),
      }),
    onSuccess: () => {
      refreshScript();
      flashSuccess("Platform metadata generated.");
    },
    onError: (err) => failAction("Metadata generation failed", err, () => genMetadataMutation.mutate()),
  });

  const editMetadataMutation = useMutation({
    onMutate: beginAction,
    mutationFn: (patch: Record<string, unknown>) =>
      apiFetch(`/studio/scripts/${activeScriptId}/metadata`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      }),
    onSuccess: () => {
      refreshScript();
      flashSuccess("Metadata saved.");
    },
    onError: (err) => failAction("Metadata update failed", err),
  });

  const anyBusy =
    strategyMutation.isPending ||
    regenStrategyMutation.isPending ||
    hooksMutation.isPending ||
    regenHookMutation.isPending ||
    selectHookMutation.isPending ||
    createScriptMutation.isPending ||
    retryScriptMutation.isPending ||
    updateTitleMutation.isPending ||
    reorderMutation.isPending ||
    editSectionMutation.isPending ||
    regenSectionMutation.isPending ||
    saveVersionMutation.isPending ||
    restoreVersionMutation.isPending ||
    genStoryboardMutation.isPending ||
    editSceneMutation.isPending ||
    regenSceneMutation.isPending ||
    genMetadataMutation.isPending ||
    editMetadataMutation.isPending;

  const operationalCloud = (providersQuery.data || []).filter(
    (p) => p.name !== "mock" && p.name !== "ollama" && p.enabled && p.configured
  );

  const scriptReady = scriptDetail.data?.status === "ready";

  return (
    <main className="mx-auto max-w-6xl space-y-8 px-6 py-10">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Content Studio</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Transform researched topics into grounded strategies, versioned scripts, storyboards, and metadata.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-2 rounded border border-zinc-800 bg-zinc-950 px-3 py-1.5 text-xs">
            <span
              className={`inline-block h-2 w-2 rounded-full ${
                ollamaStatus.data?.connected
                  ? "bg-emerald-400"
                  : ollamaStatus.isLoading
                  ? "bg-amber-400"
                  : "bg-red-400"
              }`}
            />
            <span className="text-zinc-300">
              {ollamaStatus.isLoading
                ? "Checking local Ollama..."
                : ollamaStatus.data?.connected
                ? `Ollama ready (${ollamaStatus.data.models[0] || "model loaded"})`
                : operationalCloud.length > 0
                ? `Ollama offline · ${operationalCloud[0].name} configured`
                : "Ollama disconnected"}
            </span>
            <button
              type="button"
              onClick={() => {
                ollamaStatus.refetch();
                providersQuery.refetch();
              }}
              className="text-zinc-400 underline hover:text-zinc-200"
            >
              Recheck
            </button>
            <Link href="/ai/settings" className="text-sky-400 underline hover:text-sky-300">
              AI settings
            </Link>
          </div>
          {notice && !errorState && (
            <p
              role="status"
              className="rounded border border-emerald-900 bg-emerald-950/30 px-3 py-1.5 text-xs text-emerald-300"
            >
              {notice}
            </p>
          )}
        </div>
      </header>

      {errorState && (
        <div
          role="alert"
          className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-red-900 bg-red-950/30 p-4 text-sm text-red-200"
        >
          <div className="space-y-1">
            <p className="font-medium text-red-100">{errorState.title}</p>
            <p className="text-xs text-red-300">{errorState.message}</p>
            {errorState.message.toLowerCase().includes("ollama") && (
              <p className="text-xs text-zinc-300">
                Verify Ollama is running locally or inspect active providers in{" "}
                <Link href="/ai/settings" className="text-sky-300 underline">
                  /ai/settings
                </Link>
                .
              </p>
            )}
          </div>
          <div className="flex items-center gap-2">
            {errorState.retry && (
              <button
                type="button"
                disabled={anyBusy}
                onClick={errorState.retry}
                className="rounded border border-red-700 bg-red-900/40 px-3 py-1.5 text-xs font-medium text-red-100 hover:bg-red-900/70 disabled:opacity-40"
              >
                Retry
              </button>
            )}
            <button
              type="button"
              onClick={() => setErrorState(null)}
              className="rounded border border-zinc-700 px-2.5 py-1.5 text-xs text-zinc-300 hover:border-zinc-500"
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {/* Step 1: Research Selection + Configuration (Two-Column Layout) */}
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
                setErrorState(null);
              }}
            >
              <option value="">Select a researched topic</option>
              {(researchedTopics.data || []).map((item) => (
                <option key={item.research_report_id} value={item.research_report_id}>
                  {item.topic_title} ({item.sources_count} sources · {item.supported_claims_count} claims)
                </option>
              ))}
            </select>
          </label>

          {selectedTopic && (
            <div className="rounded border border-zinc-800 bg-zinc-950/60 px-3 py-2 text-xs text-zinc-300">
              <p className="break-words font-medium text-zinc-100">{selectedTopic.topic_title}</p>
              <p className="mt-1 text-zinc-400">
                Topic status: {selectedTopic.topic_status} · Confidence:{" "}
                {selectedTopic.research_confidence || "unknown"} · Sources: {selectedTopic.sources_count} ·
                Supported claims: {selectedTopic.supported_claims_count}
              </p>
            </div>
          )}

          {(researchedTopics.data?.length || 0) === 0 && !researchedTopics.isLoading && (
            <p className="text-xs text-zinc-500">
              No completed research reports yet. Run research in{" "}
              <Link href="/ai/discovery" className="text-sky-400 underline">
                /ai/discovery
              </Link>{" "}
              first.
            </p>
          )}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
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
                    setCustomDurationOpen(false);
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
                  <option key={fmt} value={fmt}>
                    {friendlyFormat(fmt, activeRule?.format_labels)}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="text-zinc-400">Target duration</span>
              <span className="text-zinc-500">Selected: {formatDurationLabel(durationSeconds)}</span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {presetDurations.map((sec) => {
                const selected = !isCustomDuration && durationSeconds === sec;
                return (
                  <button
                    key={sec}
                    type="button"
                    onClick={() => {
                      setCustomDurationOpen(false);
                      setDurationSeconds(sec);
                    }}
                    className={`rounded border px-2.5 py-1 text-xs ${
                      selected
                        ? "border-zinc-100 bg-zinc-100 font-medium text-zinc-900"
                        : "border-zinc-700 text-zinc-300 hover:border-zinc-500"
                    }`}
                  >
                    {formatDurationLabel(sec)}
                  </button>
                );
              })}
              <button
                type="button"
                onClick={() => setCustomDurationOpen(true)}
                className={`rounded border px-2.5 py-1 text-xs ${
                  isCustomDuration
                    ? "border-zinc-100 bg-zinc-100 font-medium text-zinc-900"
                    : "border-zinc-700 text-zinc-300 hover:border-zinc-500"
                }`}
              >
                Custom
              </button>
            </div>
            {isCustomDuration && (
              <label className="flex items-center gap-2 text-xs text-zinc-400">
                Custom duration (seconds):
                <input
                  type="number"
                  min={activeRule?.min_duration_seconds ?? 15}
                  max={activeRule?.max_duration_seconds ?? 3600}
                  aria-label="Custom duration seconds"
                  className="w-24 rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs text-zinc-100"
                  value={durationSeconds}
                  onChange={(e) => setDurationSeconds(Number(e.target.value) || 30)}
                />
              </label>
            )}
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

          <div className="flex flex-wrap items-center gap-2 pt-1">
            <button
              type="button"
              disabled={!selectedReportId || anyBusy}
              onClick={() => strategyMutation.mutate()}
              className="rounded-md bg-zinc-100 px-3 py-2 text-xs font-medium text-zinc-900 disabled:opacity-40"
            >
              {strategyMutation.isPending ? "Generating strategy..." : "Generate content strategy"}
            </button>
            <button
              type="button"
              disabled={!selectedReportId || anyBusy}
              onClick={() => createScriptMutation.mutate()}
              className="rounded-md border border-zinc-600 px-3 py-2 text-xs font-medium text-zinc-100 hover:border-zinc-400 disabled:opacity-40"
            >
              {createScriptMutation.isPending
                ? "Generating script..."
                : strategy
                ? "Generate grounded script"
                : "Quick-generate script"}
            </button>
          </div>
        </div>

        <div className="space-y-4">
          {researchBundle.data ? (
            <ResearchInspector bundle={researchBundle.data} />
          ) : (
            <div className="rounded-lg border border-zinc-800 p-5 text-sm text-zinc-500">
              Select a researched topic to inspect its summary, confidence, supported and unsupported claims, and
              source references before generating.
            </div>
          )}

          {(existingScripts.data?.length || 0) > 0 && (
            <div className="space-y-2 rounded-lg border border-zinc-800 p-4">
              <h3 className="text-xs font-medium uppercase tracking-wide text-zinc-500">
                Existing scripts ({existingScripts.data?.length})
              </h3>
              <div className="space-y-1.5">
                {existingScripts.data?.slice(0, 8).map((sc) => (
                  <button
                    key={sc.id}
                    type="button"
                    onClick={() => {
                      setErrorState(null);
                      setActiveScriptId(sc.id);
                      setSelectedReportId(sc.research_report_id);
                    }}
                    className={`flex w-full flex-wrap items-center justify-between gap-2 rounded border px-3 py-2 text-left text-xs ${
                      activeScriptId === sc.id
                        ? "border-zinc-400 bg-zinc-900"
                        : "border-zinc-800 hover:border-zinc-700"
                    }`}
                  >
                    <span className="break-words font-medium text-zinc-200">{sc.title}</span>
                    <span className="text-zinc-400">
                      {PLATFORM_LABELS[sc.platform] || sc.platform} · v{sc.current_version_number} · {sc.status}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Step 2: Explicit Strategy & Hook Selection */}
      {strategy && (
        <section className="space-y-4 rounded-lg border border-zinc-800 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-medium uppercase tracking-wide text-zinc-500">
                2. Content strategy &amp; hook selection
              </h2>
              <p className="mt-0.5 text-xs text-zinc-400">
                Review the generated strategy, generate hook alternatives, select one hook, then generate the grounded script.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={anyBusy}
                onClick={() => regenStrategyMutation.mutate()}
                className="rounded border border-zinc-700 px-3 py-1.5 text-xs text-zinc-200 hover:border-zinc-500 disabled:opacity-40"
              >
                Regenerate strategy
              </button>
              <label className="flex items-center gap-1.5 text-xs text-zinc-400">
                Hooks:
                <select
                  aria-label="Number of hooks"
                  className="rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs text-zinc-100"
                  value={hookCount}
                  onChange={(e) => setHookCount(Number(e.target.value))}
                >
                  <option value={3}>3</option>
                  <option value={5}>5</option>
                </select>
              </label>
              <button
                type="button"
                disabled={anyBusy}
                onClick={() => hooksMutation.mutate()}
                className="rounded bg-zinc-100 px-3 py-1.5 text-xs font-medium text-zinc-900 disabled:opacity-40"
              >
                {hooksMutation.isPending
                  ? "Generating hooks..."
                  : strategy.hooks.length
                  ? "Regenerate hooks"
                  : `Generate ${hookCount} hooks`}
              </button>
            </div>
          </div>

          <div className="grid gap-3 text-xs md:grid-cols-3">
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
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-medium text-zinc-300">
                  Hook alternatives ({strategy.hooks.length})
                </span>
                {strategy.selected_hook && (
                  <span className="rounded border border-emerald-800 bg-emerald-950/30 px-2.5 py-1 text-emerald-300">
                    Selected hook: {strategy.selected_hook.hook_id}
                  </span>
                )}
              </div>
              <div className="grid gap-3 md:grid-cols-2">
                {strategy.hooks.map((h) => {
                  const isSelected = strategy.selected_hook?.hook_id === h.hook_id;
                  return (
                    <div
                      key={h.hook_id}
                      className={`space-y-2 rounded border p-3 text-xs ${
                        isSelected ? "border-emerald-600 bg-emerald-950/20" : "border-zinc-800"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="rounded border border-zinc-700 px-1.5 py-0.5 text-zinc-300">
                          {HOOK_TYPE_LABELS[h.hook_type] || h.hook_type}
                        </span>
                        <div className="flex gap-3">
                          <button
                            type="button"
                            disabled={anyBusy}
                            onClick={() => regenHookMutation.mutate(h.hook_id)}
                            className="text-sky-400 underline disabled:opacity-40"
                          >
                            Regenerate
                          </button>
                          <button
                            type="button"
                            disabled={anyBusy}
                            onClick={() => selectHookMutation.mutate(h.hook_id)}
                            className="font-medium text-emerald-400 underline disabled:opacity-40"
                          >
                            {isSelected ? "Selected" : "Select hook"}
                          </button>
                        </div>
                      </div>
                      <p className="text-sm text-zinc-100">{h.hook_text}</p>
                      <p className="text-zinc-400">{h.topic_fit_reason}</p>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-zinc-800 pt-3">
            <p className="text-xs text-zinc-400">
              {strategy.selected_hook
                ? `Ready to generate ${PLATFORM_LABELS[platform] || platform} (${formatDurationLabel(durationSeconds)}) script using selected hook.`
                : strategy.proposed_hook
                ? "You can generate hooks above or proceed using the strategy's proposed hook."
                : "Proceed to generate your grounded multi-section script."}
            </p>
            <button
              type="button"
              disabled={!selectedReportId || anyBusy}
              onClick={() => createScriptMutation.mutate()}
              className="rounded-md bg-emerald-500 px-4 py-2 text-xs font-medium text-zinc-950 hover:bg-emerald-400 disabled:opacity-40"
            >
              {createScriptMutation.isPending ? "Generating script..." : "Generate grounded script"}
            </button>
          </div>
        </section>
      )}

      {/* Step 3+: Progressive Script / Storyboard / Metadata / Versions Workspace */}
      {scriptDetail.data && (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-800 pb-3">
            <div className="flex flex-wrap gap-2">
              {(["script", "storyboard", "metadata", "versions"] as Tab[]).map((t) => {
                const locked = t !== "script" && !scriptReady;
                return (
                  <button
                    key={t}
                    type="button"
                    disabled={locked}
                    onClick={() => setTab(t)}
                    className={`rounded-md px-3 py-1.5 text-xs font-medium capitalize disabled:opacity-35 ${
                      tab === t ? "bg-zinc-100 text-zinc-900" : "border border-zinc-800 text-zinc-300"
                    }`}
                  >
                    {t}
                  </button>
                );
              })}
            </div>
            <div className="flex items-center gap-3 text-xs text-zinc-400">
              <span>
                Status:{" "}
                <strong
                  className={
                    scriptDetail.data.status === "ready"
                      ? "text-emerald-400"
                      : scriptDetail.data.status === "failed"
                      ? "text-red-400"
                      : "text-amber-300"
                  }
                >
                  {scriptDetail.data.status}
                </strong>
              </span>
              {scriptDetail.data.status === "failed" && scriptDetail.data.attempt < 2 && (
                <button
                  type="button"
                  disabled={anyBusy}
                  onClick={() => retryScriptMutation.mutate(scriptDetail.data.id)}
                  className="rounded border border-zinc-700 px-2.5 py-1 text-zinc-200 hover:border-zinc-500"
                >
                  Retry failed script
                </button>
              )}
            </div>
          </div>

          {scriptDetail.data.error_code && (
            <div className="rounded border border-red-900 bg-red-950/30 p-3 text-xs text-red-300">
              {scriptDetail.data.error_code}: {scriptDetail.data.error_message}
            </div>
          )}

          {["queued", "running"].includes(scriptDetail.data.status) && (
            <p className="text-sm text-amber-300">
              Generating multi-section research-grounded script...
            </p>
          )}

          {scriptReady && tab === "script" && (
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

          {scriptReady && tab === "storyboard" && (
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

          {scriptReady && tab === "metadata" && (
            <MetadataEditor
              platform={PLATFORM_LABELS[scriptDetail.data.platform] || scriptDetail.data.platform}
              metadata={scriptDetail.data.metadata}
              busy={anyBusy}
              onGenerate={() => genMetadataMutation.mutate()}
              onSave={(patch) => editMetadataMutation.mutate(patch)}
            />
          )}

          {scriptReady && tab === "versions" && (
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
