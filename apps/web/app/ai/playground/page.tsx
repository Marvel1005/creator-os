"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import AuthGate from "@/components/AuthGate";
import {
  apiFetch,
  type AgentResult,
  type ContentIdea,
  type Niche,
  type ProviderStatus,
  type Workspace,
} from "@/lib/api";

function PlaygroundContent() {
  const workspaces = useQuery({
    queryKey: ["workspaces"],
    queryFn: () => apiFetch<Workspace[]>("/workspaces"),
  });
  const [workspaceId, setWorkspaceId] = useState("");
  const niches = useQuery({
    queryKey: ["niches", workspaceId],
    queryFn: () => apiFetch<Niche[]>(`/workspaces/${workspaceId}/niches`),
    enabled: Boolean(workspaceId),
  });
  const [nicheId, setNicheId] = useState("");
  const providers = useQuery({
    queryKey: ["providers"],
    queryFn: () => apiFetch<ProviderStatus[]>("/ai/providers"),
  });
  const [providerName, setProviderName] = useState("");
  const [model, setModel] = useState("");
  const [topic, setTopic] = useState("");
  const [audience, setAudience] = useState("");
  const [language, setLanguage] = useState("English");
  const [tone, setTone] = useState("Practical");
  const [count, setCount] = useState(3);

  const [activeResult, setActiveResult] = useState<AgentResult | null>(null);

  const mutation = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      apiFetch<AgentResult>("/agents/ideas/generate", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (data) => setActiveResult(data),
  });
  const retryMutation = useMutation({
    mutationFn: (runId: string) =>
      apiFetch<AgentResult>(`/agents/runs/${runId}/retry`, { method: "POST" }),
    onSuccess: (data) => setActiveResult(data),
  });
  const runDetail = useQuery({
    queryKey: ["agent-run", activeResult?.run_id],
    queryFn: () => apiFetch<Record<string, any>>(`/agents/runs/${activeResult?.run_id}`),
    enabled: Boolean(activeResult?.run_id),
    refetchInterval: (query) =>
      ["queued", "running"].includes(String(query.state.data?.status || activeResult?.status))
        ? 2000
        : false,
  });

  const result = activeResult;
  const detailData = runDetail.data;
  const displayStatus = String(detailData?.status || result?.status || "idle");
  const attemptCount = Number(detailData?.attempt ?? 1);
  const displayIdeas =
    (detailData?.output_payload as { ideas?: ContentIdea[] } | undefined)?.ideas ||
    result?.output?.ideas ||
    [];
  const displayTokens = {
    input: detailData?.input_tokens ?? result?.input_tokens ?? null,
    output: detailData?.output_tokens ?? result?.output_tokens ?? null,
  };

  const availableProviders = (providers.data || []).filter(
    (p) => p.status === "operational" || p.status === "configured_unverified"
  );
  const selectedProvider = availableProviders.find((p) => p.name === providerName);
  const canSubmit =
    Boolean(workspaceId && nicheId && providerName && model && topic.trim().length >= 2) &&
    !mutation.isPending;

  function submit() {
    mutation.mutate({
      workspace_id: workspaceId,
      niche_id: nicheId,
      topic,
      target_audience: audience || "General audience",
      language,
      tone,
      number_of_ideas: count,
      provider: providerName,
      model,
    });
  }

  return (
    <main className="mx-auto max-w-5xl px-6 py-12">
      <h1 className="text-2xl font-semibold">AI playground</h1>
      <p className="mt-2 text-sm text-zinc-400">
        Generate structured creative ideas. No trend or research claims are made here.
      </p>

      <div className="mt-10 grid gap-6 md:grid-cols-2">
        <section className="space-y-4 rounded-lg border border-zinc-800 p-5">
          <h2 className="text-sm font-medium uppercase tracking-wide text-zinc-500">Configuration</h2>
          <label className="block text-sm">
            Provider
            <select
              className="mt-1 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2"
              value={providerName}
              onChange={(e) => {
                setProviderName(e.target.value);
                const next = availableProviders.find((p) => p.name === e.target.value);
                setModel(next?.models[0] || "");
              }}
            >
              <option value="">Select a provider</option>
              {availableProviders.map((p) => (
                <option key={p.name} value={p.name}>{p.name} ({p.status})</option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            Model
            <input
              className="mt-1 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2"
              value={model}
              onChange={(e) => setModel(e.target.value)}
              placeholder={selectedProvider?.models[0] || "model name"}
            />
          </label>
          <label className="block text-sm">
            Workspace
            <select
              className="mt-1 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2"
              value={workspaceId}
              onChange={(e) => { setWorkspaceId(e.target.value); setNicheId(""); }}
            >
              <option value="">Select a workspace</option>
              {(workspaces.data || []).map((w) => (
                <option key={w.id} value={w.id}>{w.name}</option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            Niche
            <select
              className="mt-1 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2"
              value={nicheId}
              onChange={(e) => setNicheId(e.target.value)}
              disabled={!workspaceId}
            >
              <option value="">Select a niche</option>
              {(niches.data || []).map((n) => (
                <option key={n.id} value={n.id}>{n.name}</option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            Topic
            <input
              className="mt-1 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="e.g. How volcanic islands form"
            />
          </label>
          <label className="block text-sm">
            Target audience
            <input
              className="mt-1 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2"
              value={audience}
              onChange={(e) => setAudience(e.target.value)}
              placeholder="e.g. Students"
            />
          </label>
          <div className="grid grid-cols-3 gap-3">
            <label className="block text-sm">
              Language
              <input
                className="mt-1 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2"
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
              />
            </label>
            <label className="block text-sm">
              Tone
              <input
                className="mt-1 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2"
                value={tone}
                onChange={(e) => setTone(e.target.value)}
              />
            </label>
            <label className="block text-sm">
              Ideas
              <input
                type="number"
                min={1}
                max={10}
                className="mt-1 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2"
                value={count}
                onChange={(e) => setCount(Number(e.target.value))}
              />
            </label>
          </div>
          <button
            className="w-full rounded-md bg-zinc-100 px-3 py-2 text-sm font-medium text-zinc-900 disabled:opacity-40"
            onClick={submit}
            disabled={!canSubmit}
          >
            {mutation.isPending ? "Generating..." : "Generate ideas"}
          </button>
          {mutation.isError && <p className="text-sm text-red-400">{mutation.error.message}</p>}
          {providers.isLoading && <p className="text-sm text-zinc-500">Loading providers...</p>}
          {availableProviders.length === 0 && !providers.isLoading && (
            <p className="text-sm text-amber-400">
              No usable provider available. Configure Ollama or explicitly enable a paid provider.
            </p>
          )}
        </section>

        <section className="space-y-4">
          <div className="rounded-lg border border-zinc-800 p-5">
            <h2 className="text-sm font-medium uppercase tracking-wide text-zinc-500">Execution</h2>
            {result ? (
              <div className="mt-3 space-y-1 text-sm">
                <p>Status: <span className={displayStatus === "succeeded" ? "text-emerald-400" : displayStatus === "failed" ? "text-red-400" : "text-amber-400"}>{displayStatus}</span></p>
                <p>Run: <code className="text-xs text-zinc-400">{result.run_id}</code></p>
                <p>Task: <code className="text-xs text-zinc-400">{result.task_id || detailData?.celery_task_id || "not assigned"}</code></p>
                <p>Provider: {result.provider} / {result.model}</p>
                <p>Tokens: {displayTokens.input ?? "?"} in / {displayTokens.output ?? "?"} out</p>
                <p>Cost: ${Number(detailData?.estimated_cost ?? result.estimated_cost ?? 0).toFixed(6)} estimated</p>
                <p>Duration: {Number(detailData?.duration_ms ?? result.duration_ms ?? 0)} ms</p>
                {(detailData?.error_code || result.error_code) && (
                  <p className="text-red-400">{String(detailData?.error_code || result.error_code)}: {String(detailData?.error_message || result.error_message)}</p>
                )}
                {displayStatus === "failed" && attemptCount < 2 && (
                  <button
                    className="mt-2 rounded-md border border-zinc-700 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:border-zinc-500 disabled:opacity-40"
                    onClick={() => retryMutation.mutate(result.run_id)}
                    disabled={retryMutation.isPending}
                  >
                    {retryMutation.isPending ? "Retrying..." : "Retry failed run"}
                  </button>
                )}
                {retryMutation.isError && (
                  <p className="text-xs text-red-400">{retryMutation.error.message}</p>
                )}
              </div>
            ) : (
              <p className="mt-3 text-sm text-zinc-500">No execution yet.</p>
            )}
          </div>
          {runDetail.data && (
            <div className="rounded-lg border border-zinc-800 p-5 text-xs text-zinc-500">
              Persisted run: status {displayStatus}, attempt {String(detailData?.attempt ?? 1)}
            </div>
          )}
          <div className="space-y-3">
            {(displayIdeas || []).map((idea, index) => (
              <article key={index} className="rounded-lg border border-zinc-800 p-5">
                <h3 className="font-medium">{idea.title}</h3>
                <p className="mt-2 text-sm text-zinc-400">Hook: {idea.hook}</p>
                <p className="mt-2 text-sm">{idea.description}</p>
                <p className="mt-3 text-xs text-zinc-500">
                  Format: {idea.suggested_format} · Duration: {idea.estimated_duration_seconds}s ·
                  Platforms: {idea.platform_suggestions.join(", ")} · {idea.verification_status}
                </p>
              </article>
            ))}
          </div>
        </section>
      </div>
    </main>
  );
}

export default function Page() {
  return (
    <AuthGate>
      <PlaygroundContent />
    </AuthGate>
  );
}
