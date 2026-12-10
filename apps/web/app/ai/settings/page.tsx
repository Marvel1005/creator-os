"use client";

import { useQuery } from "@tanstack/react-query";
import AuthGate from "@/components/AuthGate";
import {
  apiFetch,
  type AgentRunSummary,
  type OllamaStatus,
  type ProviderStatus,
  type UsageSummary,
} from "@/lib/api";

const badge: Record<string, string> = {
  operational: "text-emerald-400 border-emerald-900",
  configured_unverified: "text-amber-400 border-amber-900",
  disabled: "text-zinc-400 border-zinc-700",
  unconfigured: "text-zinc-500 border-zinc-800",
  disconnected: "text-red-400 border-red-900",
};

function SettingsContent() {
  const providers = useQuery({
    queryKey: ["providers"],
    queryFn: () => apiFetch<ProviderStatus[]>("/ai/providers"),
  });
  const ollama = useQuery({
    queryKey: ["ollama-status"],
    queryFn: () => apiFetch<OllamaStatus>("/ai/ollama/status"),
  });
  const runs = useQuery({
    queryKey: ["runs"],
    queryFn: () => apiFetch<AgentRunSummary[]>("/agents/runs?limit=100"),
  });
  const usage = useQuery({
    queryKey: ["usage-summary"],
    queryFn: () => apiFetch<UsageSummary>("/ai/usage/summary"),
  });

  const recent = runs.data || [];
  const monthSpend = usage.data?.month_spend ?? recent.reduce((sum, run) => sum + Number(run.estimated_cost || 0), 0);

  return (
    <main className="mx-auto max-w-5xl px-6 py-12">
      <h1 className="text-2xl font-semibold">AI settings</h1>
      <p className="mt-2 text-sm text-zinc-400">Provider configuration and AI usage from real backend data.</p>

      <section className="mt-10">
        <h2 className="text-sm font-medium uppercase tracking-wide text-zinc-500">Providers</h2>
        <div className="mt-4 grid gap-3 md:grid-cols-3">
          {(providers.data || []).map((provider) => (
            <div key={provider.name} className="rounded-lg border border-zinc-800 p-4">
              <div className="flex items-center justify-between">
                <span className="font-medium capitalize">{provider.name}</span>
                <span className={`rounded border px-2 py-0.5 text-xs ${badge[provider.status] || badge.disabled}`}>
                  {provider.status.replace(/_/g, " ")}
                </span>
              </div>
              <p className="mt-3 text-xs text-zinc-500">{provider.detail || "No detail"}</p>
              <p className="mt-2 text-xs text-zinc-500">
                Structured output: {provider.capabilities.structured_output ? "yes" : "no"} ·
                Paid: {provider.capabilities.paid ? "yes" : "no"}
              </p>
              <p className="mt-1 truncate text-xs text-zinc-600">
                Models: {provider.models.length ? provider.models.join(", ") : "none reported"}
              </p>
            </div>
          ))}
          {providers.isLoading && <p className="text-sm text-zinc-500">Loading providers...</p>}
          {providers.isError && <p className="text-sm text-red-400">{providers.error.message}</p>}
        </div>
      </section>

      <section className="mt-10 grid gap-4 md:grid-cols-2">
        <div className="rounded-lg border border-zinc-800 p-4">
          <h2 className="text-sm font-medium uppercase tracking-wide text-zinc-500">Ollama</h2>
          <p className="mt-3 text-sm">
            {ollama.data ? (ollama.data.connected ? "Connected" : "Disconnected") : "Checking..."}
          </p>
          <p className="mt-1 text-xs text-zinc-500">
            {ollama.data?.detail || "No detail"} · models: {ollama.data?.models.length ?? 0}
          </p>
        </div>
        <div className="rounded-lg border border-zinc-800 p-4">
          <h2 className="text-sm font-medium uppercase tracking-wide text-zinc-500">
            Monthly spend &amp; daily free quota
          </h2>
          <p className="mt-3 text-2xl font-semibold">${Number(monthSpend).toFixed(6)}</p>
          <p className="mt-1 text-xs text-zinc-500">
            Budget: ${Number(usage.data?.monthly_budget ?? 0).toFixed(2)} · Today: {usage.data?.runs_today ?? 0}
            {usage.data?.free_tier_daily_run_limit ? ` / ${usage.data.free_tier_daily_run_limit} runs` : " runs"} ·
            Queue: {usage.data?.task_backend || "local"}
          </p>
        </div>
      </section>

      <section className="mt-10">
        <h2 className="text-sm font-medium uppercase tracking-wide text-zinc-500">Recent agent executions</h2>
        <div className="mt-4 overflow-x-auto rounded-lg border border-zinc-800">
          <table className="w-full text-left text-sm">
            <thead className="bg-zinc-900 text-xs uppercase text-zinc-500">
              <tr>
                <th className="px-3 py-2">Agent</th>
                <th className="px-3 py-2">Provider</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Cost</th>
                <th className="px-3 py-2">Created</th>
              </tr>
            </thead>
            <tbody>
              {recent.map((run) => (
                <tr key={run.id} className="border-t border-zinc-800">
                  <td className="px-3 py-2">{run.agent_name}</td>
                  <td className="px-3 py-2">{run.provider} / {run.model}</td>
                  <td className="px-3 py-2">{run.status}</td>
                  <td className="px-3 py-2">${Number(run.estimated_cost || 0).toFixed(6)}</td>
                  <td className="px-3 py-2 text-xs text-zinc-500">
                    {run.created_at ? new Date(run.created_at).toLocaleString() : "—"}
                  </td>
                </tr>
              ))}
              {recent.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-3 py-6 text-center text-zinc-500">No agent runs yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}

export default function Page() {
  return (
    <AuthGate>
      <SettingsContent />
    </AuthGate>
  );
}
