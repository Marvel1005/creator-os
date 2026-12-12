export const TOKEN_KEY = "creatoros_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(TOKEN_KEY);
}

export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...((options.headers as Record<string, string>) || {}),
  };
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(`/api/v1${path}`, { ...options, headers });
  if (!response.ok) {
    if (response.status === 401 && typeof window !== "undefined") {
      clearToken();
      window.dispatchEvent(new Event("creatoros:unauthorized"));
    }
    const body = await response.json().catch(() => ({}));
    throw new Error(body?.error?.message || `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export type ProviderCapabilityInfo = {
  structured_output: boolean;
  system_messages: boolean;
  streaming: boolean;
  local: boolean;
  paid: boolean;
};

export type ProviderStatus = {
  name: string;
  configured: boolean;
  enabled: boolean;
  status: "operational" | "disconnected" | "unconfigured" | "disabled" | "configured_unverified";
  capabilities: ProviderCapabilityInfo;
  models: string[];
  detail: string;
};

export type OllamaStatus = {
  connected: boolean;
  models: string[];
  detail: string;
};

export type AgentRunSummary = {
  id: string;
  workspace_id: string;
  niche_id: string | null;
  agent_name: string;
  status: string;
  provider: string;
  model: string;
  error_code: string | null;
  estimated_cost: number;
  duration_ms: number;
  created_at: string | null;
  attempt: number;
};

export type AgentResult = {
  run_id: string;
  agent_name: string;
  status: "queued" | "running" | "succeeded" | "failed";
  output: { ideas: ContentIdea[] } | null;
  task_id: string | null;
  error_code: string | null;
  error_message: string | null;
  provider: string;
  model: string;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  estimated_cost: number | null;
  actual_cost: number | null;
  duration_ms: number | null;
};

export type ContentIdea = {
  title: string;
  hook: string;
  description: string;
  target_audience: string;
  content_angle: string;
  suggested_format: string;
  estimated_duration_seconds: number;
  platform_suggestions: string[];
  originality_considerations: string;
  verification_status: string;
};

export type DiscoveredTopic = {
  id: string;
  workspace_id: string;
  niche_id: string;
  title: string;
  description: string | null;
  content_angle: string | null;
  suggested_format: string | null;
  target_audience: string | null;
  potential_hook: string | null;
  why_relevant: string | null;
  research_status: string;
  topic_status: string;
  opportunity_score: number | null;
  score_factors: Record<string, unknown> | null;
  source_keywords: string[] | null;
  created_at: string | null;
  updated_at: string | null;
};

export type ResearchSource = {
  id: string;
  url: string;
  title: string | null;
  publisher: string | null;
  retrieved_from: string;
  access_status: string | null;
  content_excerpt: string | null;
};

export type ResearchClaim = {
  id: string;
  claim_text: string;
  claim_type: string;
  confidence: string | null;
  verification_note: string | null;
};

export type ResearchReport = {
  id: string;
  workspace_id: string;
  niche_id: string;
  topic_id: string;
  research_question: string | null;
  topic_overview: string | null;
  key_findings: string[] | null;
  knowledge_gaps: string[] | null;
  conflicting_information: string[] | null;
  research_confidence: string | null;
  coverage_limitation: string | null;
  status: "queued" | "running" | "succeeded" | "failed";
  error_code: string | null;
  error_message: string | null;
  attempt: number;
  sources: ResearchSource[];
  claims: ResearchClaim[];
};

export type Workspace = { id: string; name: string; description: string | null };
export type Niche = { id: string; workspace_id: string; name: string; is_active: boolean };
export type UsageSummary = {
  month_spend: number;
  monthly_budget: number;
  allow_paid_providers: boolean;
  runs_today: number;
  free_tier_daily_run_limit: number;
  task_backend: string;
};
