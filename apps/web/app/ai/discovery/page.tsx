"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import AuthGate from "@/components/AuthGate";
import {
  apiFetch,
  type DiscoveredTopic,
  type Niche,
  type ResearchReport,
  type Workspace,
} from "@/lib/api";

function DiscoveryContent() {
  const queryClient = useQueryClient();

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
  const [keywords, setKeywords] = useState("");
  const [targetAudience, setTargetAudience] = useState("");
  const [language, setLanguage] = useState("English");
  const [tone, setTone] = useState("Informative");
  const [numTopics, setNumTopics] = useState(5);
  const [activeReportId, setActiveReportId] = useState<string | null>(null);

  const savedTopics = useQuery({
    queryKey: ["topics", nicheId],
    queryFn: () =>
      apiFetch<DiscoveredTopic[]>(
        `/discovery/topics${nicheId ? `?niche_id=${encodeURIComponent(nicheId)}` : ""}`
      ),
    enabled: Boolean(workspaceId),
  });

  const discoverMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ topics: DiscoveredTopic[] }>("/discovery/topics", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: workspaceId,
          niche_id: nicheId,
          keywords: keywords
            .split(",")
            .map((k) => k.trim())
            .filter(Boolean),
          target_audience: targetAudience || "General audience",
          language,
          tone,
          number_of_topics: numTopics,
        }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["topics"] });
    },
  });

  const updateStatus = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiFetch<DiscoveredTopic>(
        `/discovery/topics/${id}/status?topic_status=${encodeURIComponent(status)}`,
        {
          method: "PATCH",
          body: JSON.stringify({ topic_status: status }),
        }
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["topics"] });
    },
  });

  const startResearch = useMutation({
    mutationFn: (topic: DiscoveredTopic) =>
      apiFetch<ResearchReport>("/discovery/research", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: topic.workspace_id,
          niche_id: topic.niche_id,
          topic_id: topic.id,
          research_question: topic.title,
          max_sources: 5,
        }),
      }),
    onSuccess: (report) => {
      setActiveReportId(report.id);
      queryClient.invalidateQueries({ queryKey: ["topics"] });
    },
  });

  const retryResearch = useMutation({
    mutationFn: (reportId: string) =>
      apiFetch<ResearchReport>(`/discovery/research/${reportId}/retry`, {
        method: "POST",
      }),
    onSuccess: (report) => {
      setActiveReportId(report.id);
    },
  });

  const reportDetail = useQuery({
    queryKey: ["research-report", activeReportId],
    queryFn: () => apiFetch<ResearchReport>(`/discovery/research/${activeReportId}`),
    enabled: Boolean(activeReportId),
    refetchInterval: (query) =>
      ["queued", "running"].includes(String(query.state.data?.status || ""))
        ? 2000
        : false,
  });

  const statusBadge = (status: string) => {
    const config: Record<string, string> = {
      approved: "text-emerald-400 border-emerald-900",
      rejected: "text-red-400 border-red-900",
      researched: "text-sky-400 border-sky-900",
    };
    return config[status] || "text-zinc-400 border-zinc-700";
  };

  const displayedTopics = savedTopics.data || discoverMutation.data?.topics || [];
  const activeReport = reportDetail.data || startResearch.data;

  return (
    <main className="mx-auto max-w-5xl px-6 py-12">
      <h1 className="text-2xl font-semibold">Discovery &amp; Research</h1>
      <p className="mt-2 text-sm text-zinc-400">
        Discover niche opportunities, approve candidates, and run source-backed research.
      </p>

      <div className="mt-10 grid gap-6 md:grid-cols-2">
        <section className="space-y-4 rounded-lg border border-zinc-800 p-5">
          <h2 className="text-sm font-medium uppercase tracking-wide text-zinc-500">
            Discover topics
          </h2>
          <label className="block text-sm">
            Workspace
            <select
              className="mt-1 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2"
              value={workspaceId}
              onChange={(e) => {
                setWorkspaceId(e.target.value);
                setNicheId("");
              }}
            >
              <option value="">Select a workspace</option>
              {(workspaces.data || []).map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
                </option>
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
                <option key={n.id} value={n.id}>
                  {n.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            Keywords (comma-separated)
            <input
              className="mt-1 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2"
              value={keywords}
              onChange={(e) => setKeywords(e.target.value)}
              placeholder="e.g. AI tools, automation, productivity"
            />
          </label>
          <div className="grid grid-cols-3 gap-3">
            <label className="block text-sm">
              Target audience
              <input
                className="mt-1 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2"
                value={targetAudience}
                onChange={(e) => setTargetAudience(e.target.value)}
                placeholder="Creators"
              />
            </label>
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
          </div>
          <label className="block text-sm">
            Number of topics
            <input
              type="number"
              min={1}
              max={20}
              className="mt-1 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2"
              value={numTopics}
              onChange={(e) => setNumTopics(Number(e.target.value))}
            />
          </label>
          <button
            className="w-full rounded-md bg-zinc-100 px-3 py-2 text-sm font-medium text-zinc-900 disabled:opacity-40"
            onClick={() => discoverMutation.mutate()}
            disabled={!workspaceId || !nicheId || discoverMutation.isPending}
          >
            {discoverMutation.isPending ? "Discovering..." : "Discover topics"}
          </button>
          {discoverMutation.isError && (
            <p className="text-sm text-red-400">{discoverMutation.error.message}</p>
          )}
        </section>

        <section className="space-y-4">
          <div className="space-y-3 rounded-lg border border-zinc-800 p-5">
            <h2 className="text-sm font-medium uppercase tracking-wide text-zinc-500">
              Discovered opportunities
            </h2>
            {displayedTopics.map((topic) => (
              <article
                key={topic.id}
                className="rounded-lg border border-zinc-800 p-4"
              >
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-medium">{topic.title}</h3>
                  <span
                    className={`rounded border px-2 py-0.5 text-xs ${statusBadge(
                      topic.topic_status
                    )}`}
                  >
                    {topic.topic_status}
                  </span>
                </div>
                <p className="mt-2 text-sm text-zinc-400">{topic.description}</p>
                <p className="mt-3 text-xs text-zinc-500">
                  Angle: {topic.content_angle || "—"} · Format:{" "}
                  {topic.suggested_format || "—"} · Score:{" "}
                  {topic.opportunity_score?.toFixed(0) ?? "n/a"} · Research:{" "}
                  {topic.research_status}
                </p>
                <div className="mt-3 flex flex-wrap gap-3">
                  <button
                    onClick={() =>
                      updateStatus.mutate({ id: topic.id, status: "approved" })
                    }
                    className="text-xs text-emerald-400 underline"
                  >
                    Approve
                  </button>
                  <button
                    onClick={() =>
                      updateStatus.mutate({ id: topic.id, status: "rejected" })
                    }
                    className="text-xs text-red-400 underline"
                  >
                    Reject
                  </button>
                  <button
                    onClick={() =>
                      updateStatus.mutate({ id: topic.id, status: "saved" })
                    }
                    className="text-xs text-zinc-400 underline"
                  >
                    Save
                  </button>
                  <button
                    onClick={() => startResearch.mutate(topic)}
                    disabled={startResearch.isPending}
                    className="text-xs text-sky-400 underline disabled:opacity-40"
                  >
                    Run research
                  </button>
                </div>
              </article>
            ))}
            {displayedTopics.length === 0 && (
              <p className="text-sm text-zinc-500">
                No topics discovered yet. Select a workspace and niche, then click Discover topics.
              </p>
            )}
          </div>

          {activeReport && (
            <div className="space-y-3 rounded-lg border border-zinc-800 p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-medium uppercase tracking-wide text-zinc-500">
                  Research report
                </h2>
                <span className="text-xs text-zinc-400">{activeReport.status}</span>
              </div>
              <p className="text-sm font-medium">{activeReport.research_question}</p>
              {activeReport.topic_overview && (
                <p className="text-sm text-zinc-300">{activeReport.topic_overview}</p>
              )}
              {activeReport.coverage_limitation && (
                <p className="text-xs text-amber-400">{activeReport.coverage_limitation}</p>
              )}
              {activeReport.error_code && (
                <p className="text-xs text-red-400">
                  {activeReport.error_code}: {activeReport.error_message}
                </p>
              )}
              {activeReport.status === "failed" && activeReport.attempt < 2 && (
                <button
                  onClick={() => retryResearch.mutate(activeReport.id)}
                  className="rounded border border-zinc-700 px-3 py-1 text-xs text-zinc-200"
                >
                  Retry research
                </button>
              )}
              {(activeReport.sources?.length || 0) > 0 && (
                <div className="text-xs text-zinc-400">
                  Sources ({activeReport.sources.length}):{" "}
                  {activeReport.sources.map((s) => s.title || s.url).join(", ")}
                </div>
              )}
              {(activeReport.claims?.length || 0) > 0 && (
                <ul className="space-y-1 text-xs text-zinc-300">
                  {activeReport.claims.map((c) => (
                    <li key={c.id}>
                      [{c.claim_type}] {c.claim_text}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </section>
      </div>
    </main>
  );
}

export default function Page() {
  return (
    <AuthGate>
      <DiscoveryContent />
    </AuthGate>
  );
}
