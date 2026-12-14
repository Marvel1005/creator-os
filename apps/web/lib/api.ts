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

export type StudioPlatformRule = {
  platform: "youtube_long" | "youtube_shorts" | "instagram_reels";
  label: string;
  default_format: string;
  supported_formats: string[];
  format_labels?: Record<string, string>;
  duration_presets_seconds: number[];
  min_duration_seconds: number;
  max_duration_seconds: number;
  min_sections?: number;
  expected_section_flow: string[];
  supports_chapters: boolean;
};

export type ResearchedTopicItem = {
  topic_id: string;
  workspace_id: string;
  niche_id: string;
  topic_title: string;
  topic_status: string;
  research_report_id: string;
  research_question: string | null;
  research_confidence: string | null;
  topic_overview: string | null;
  sources_count: number;
  supported_claims_count: number;
  completed_at: string | null;
};

export type ResearchBundle = {
  topic: {
    id: string;
    workspace_id: string;
    niche_id: string;
    title: string;
    description: string | null;
    content_angle: string | null;
    topic_status: string;
    research_status: string;
  };
  report: {
    id: string;
    status: string;
    research_question: string | null;
    topic_overview: string | null;
    research_confidence: string | null;
    coverage_limitation: string | null;
    key_findings: string[];
    knowledge_gaps: string[];
    conflicting_information: string[];
  };
  supported_claims: ResearchClaim[];
  other_claims: ResearchClaim[];
  sources: ResearchSource[];
};

export type StudioHook = {
  hook_id: string;
  hook_text: string;
  hook_type: string;
  intended_audience_reaction: string;
  topic_fit_reason: string;
  platform_suitability: string;
};

export type ContentStrategy = {
  id: string;
  workspace_id: string;
  niche_id: string;
  topic_id: string;
  research_report_id: string;
  platform: "youtube_long" | "youtube_shorts" | "instagram_reels";
  content_format: string;
  target_audience: string;
  target_duration_seconds: number;
  tone: string;
  language: string;
  content_objective: string;
  primary_angle: string | null;
  audience_problem: string | null;
  core_message: string | null;
  narrative_direction: string | null;
  differentiation: string | null;
  proposed_hook: string | null;
  intended_outcome: string | null;
  suggested_cta: string | null;
  hooks: StudioHook[];
  selected_hook: StudioHook | null;
  provider: string;
  model: string;
  status: string;
};

export type ScriptSection = {
  section_id: string;
  section_type: string;
  heading: string;
  narration_text: string;
  estimated_duration_seconds: number;
  visual_direction: string;
  on_screen_text?: string | null;
  transition_instructions?: string | null;
  claim_ids: string[];
  source_ids: string[];
  editing_notes?: string | null;
  edit_source?: string;
  needs_review?: boolean;
  review_reasons?: string[];
};

export type StoryboardSceneItem = {
  id: string;
  scene_number: number;
  section_id: string;
  scene_purpose: string;
  narration_excerpt: string;
  visual_concept: string;
  shot_type: string;
  camera_movement: string;
  on_screen_text: string | null;
  transition: string | null;
  estimated_duration_seconds: number;
  stock_keywords: string[];
  image_prompt: string | null;
  edit_source: string;
};

export type ContentMetadataItem = {
  id: string;
  platform: string;
  title_options: string[];
  description: string | null;
  opening_summary: string | null;
  captions: string[];
  chapters: Array<{ timestamp: string; start_seconds: number; title: string; section_id: string }>;
  hashtags: string[];
  keywords: string[];
  cta_text: string | null;
  pinned_comment: string | null;
  edit_source: string;
};

export type ScriptSummary = {
  id: string;
  workspace_id: string;
  title: string;
  platform: "youtube_long" | "youtube_shorts" | "instagram_reels";
  content_format: string;
  status: "draft" | "queued" | "running" | "ready" | "failed";
};

export type ScriptDetail = {
  id: string;
  workspace_id: string;
  niche_id: string;
  topic_id: string;
  research_report_id: string;
  strategy_id: string | null;
  title: string;
  platform: "youtube_long" | "youtube_shorts" | "instagram_reels";
  content_format: string;
  language: string;
  target_audience: string;
  tone: string;
  target_duration_seconds: number;
  content_objective: string;
  current_version_number: number;
  revision: number;
  latest_edit_source: string;
  status: "draft" | "queued" | "running" | "ready" | "failed";
  sections: ScriptSection[];
  quality_metadata: {
    estimated_word_count?: number;
    estimated_speaking_duration_seconds?: number;
    hook_strength_explanation?: string;
    narrative_clarity_assessment?: string;
    research_coverage_summary?: string;
    unsupported_claim_warnings?: string[];
    missing_evidence_warnings?: string[];
    assessment_note?: string;
  } | null;
  source_warnings: string[];
  chosen_hook: StudioHook | null;
  provider: string;
  model: string;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  estimated_cost: number;
  duration_ms: number;
  error_code: string | null;
  error_message: string | null;
  attempt: number;
  storyboard_scenes?: StoryboardSceneItem[];
  metadata?: ContentMetadataItem | null;
};

export type ScriptVersionItem = {
  id: string;
  script_id: string;
  version_number: number;
  title: string;
  sections: ScriptSection[];
  change_summary: string | null;
  edit_source: string;
  restored_from_version: number | null;
  changed_section_ids: string[];
  created_at: string | null;
};

export type VersionCompareResult = {
  script_id: string;
  from_version: number;
  to_version: number;
  title_changed: boolean;
  from_title: string;
  to_title: string;
  section_diffs: Array<{ section_id: string; change: string; from?: ScriptSection; to?: ScriptSection }>;
};

export type MediaProviderInfo = {
  media_type: "tts" | "image" | "stock";
  name: string;
  configured: boolean;
  enabled: boolean;
  status: string;
  capabilities: {
    local: boolean;
    paid: boolean;
    generates_audio: boolean;
    generates_images: boolean;
    searches_stock: boolean;
  };
  detail: string;
};

export type MediaAssetItem = {
  id: string;
  workspace_id: string;
  script_id: string;
  section_id: string | null;
  scene_id: string | null;
  asset_type: "tts" | "image" | "stock";
  provider: string;
  model: string;
  storage_path: string;
  storage_url: string;
  mime_type: string;
  file_size_bytes: number | null;
  width: number | null;
  height: number | null;
  duration_seconds: number | null;
  cost: number;
  generation_settings: Record<string, unknown>;
  status: "pending" | "generating" | "ready" | "failed";
  error_code: string | null;
  error_message: string | null;
  source_url: string | null;
  source_creator: string | null;
  source_license: string | null;
  source_provenance: Record<string, unknown>;
  created_at: string | null;
  updated_at: string | null;
};

export type MediaSceneAsset = {
  scene_id: string;
  scene_number: number;
  section_id: string;
  image_prompt: string | null;
  stock_keywords: string[];
  estimated_duration_seconds: number;
  media_needed: string;
  asset: MediaAssetItem | null;
  stock_asset: MediaAssetItem | null;
  status: string;
};

export type MediaSectionAsset = {
  section_id: string;
  heading: string;
  narration_text: string;
  estimated_duration_seconds: number | null;
  media_needed: string;
  asset: MediaAssetItem | null;
  status: string;
};

export type MediaRequirements = {
  script_id: string;
  workspace_id: string;
  sections: MediaSectionAsset[];
  scenes: MediaSceneAsset[];
};

export type StockAssetItem = {
  id: string;
  title: string;
  url: string;
  preview_url: string | null;
  provider: string;
  license: string;
  creator: string | null;
  width: number | null;
  height: number | null;
  source_provenance: Record<string, unknown>;
};

export type StockSearchResult = {
  query: string;
  total: number;
  assets: StockAssetItem[];
};

export type VideoRenderPreset = {
  name: "9:16" | "16:9" | "1:1" | string;
  width: number;
  height: number;
  fps: number;
  bitrate: string;
};

export type CreateVideoRenderRequest = {
  preset?: "9:16" | "16:9" | "1:1";
  quality?: "draft" | "balanced" | "high";
  fps?: number;
  width?: number;
  height?: number;
  bitrate?: string;
  transition?: "fade" | "crossfade" | "cut";
  transition_duration?: number;
  motion_effect?: "zoom_in" | "zoom_out" | "pan" | "static";
  subtitles_enabled?: boolean;
  subtitle_format?: "ass" | "srt";
  subtitle_font?: string;
  subtitle_font_size?: number;
  subtitle_color?: string;
  subtitle_position?: "bottom" | "center" | "top";
  show_overlays?: boolean;
  sync_to_audio?: boolean;
  voice_volume?: number;
  music_volume?: number;
  background_music_asset_id?: string | null;
  intro_text?: string | null;
  outro_text?: string | null;
  intro_duration_seconds?: number;
  outro_duration_seconds?: number;
  force_regenerate?: boolean;
};

export type VideoRenderItem = {
  id: string;
  workspace_id: string;
  script_id: string;
  status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
  progress: number;
  preset: string;
  width: number;
  height: number;
  fps: number;
  bitrate: string;
  output_path: string | null;
  output_url: string | null;
  mime_type: string | null;
  file_size_bytes: number | null;
  duration_seconds: number | null;
  settings: Record<string, unknown>;
  error_code: string | null;
  error_message: string | null;
  idempotency_key: string | null;
  celery_task_id: string | null;
  attempt: number;
  retry_of_id: string | null;
  render_duration_ms: number;
  agent_run_id: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string | null;
  updated_at: string | null;
};

export type VideoTimelinePreview = {
  script_id: string;
  workspace_id: string;
  title: string;
  platform: string;
  content_format: string;
  tone: string;
  sections_count: number;
  scenes_count: number;
  audio_ready_count: number;
  visuals_ready_count: number;
  missing_assets: string[];
  sections: Array<{
    section_id: string;
    heading: string;
    narration_text: string;
    duration_seconds: number;
    audio_path: string | null;
  }>;
  scenes: Array<{
    scene_id: string;
    scene_number: number;
    section_id: string;
    scene_purpose: string;
    visual_concept: string;
    shot_type: string;
    duration_seconds: number;
    narration_text: string;
    overlay_text: string;
    visual_path: string | null;
    visual_mime: string | null;
    visual_type: string | null;
  }>;
  audio_assets: Array<{
    id: string;
    asset_type: string;
    mime_type: string | null;
    duration_seconds: number | null;
    file_size_bytes: number | null;
  }>;
};

export type QACheckResult = {
  check_id: string;
  name: string;
  status: "pass" | "warning" | "fail";
  severity: "info" | "low" | "medium" | "high" | "critical";
  evidence: Record<string, unknown>;
  suggested_fix: string | null;
};

export type QAReport = {
  id: string | null;
  render_id: string;
  script_id: string;
  overall_status: "pass" | "warning" | "fail";
  max_severity: number;
  check_count: number;
  pass_count: number;
  warning_count: number;
  fail_count: number;
  approved: boolean;
  checks: QACheckResult[];
  generated_at: string | null;
  created_at: string | null;
};

export type ApprovalItem = {
  id: string;
  workspace_id: string;
  render_id: string;
  script_id: string;
  decision: "pending" | "approved" | "rejected" | "changes_requested";
  reviewer_id: string | null;
  reviewer_name: string | null;
  comments: string | null;
  decision_at: string | null;
  bound_render_id: string;
  bound_script_revision: number | null;
  bound_script_version: number | null;
  created_at: string | null;
  updated_at: string | null;
};

export type ApprovalDecision = "approved" | "rejected" | "changes_requested";
