export type ItemType = "news" | "paper" | "repo";
export type ExtractionStatus = "pending" | "full_text" | "snippet_only" | "failed";
export type EnrichmentStatus = "pending" | "enriched" | "cached" | "fallback" | "failed";
export type InterviewTrack = "applied_ml" | "system_design" | "research" | "industry";
export type PrepLevel = "understand" | "explain" | "apply";
export type QuestionDifficulty = "Core" | "Deep Dive" | "Staff/Design";

export interface ItemSourceOut {
  id?: number | null;
  source_slug: string;
  source_name: string;
  url: string;
  title: string;
  relationship: "primary" | "related_coverage" | "discussion" | "code_repo";
  discovered_at: string;
}

export interface InterviewQuestionOut {
  id: number;
  item_id: number;
  item_title: string;
  item_type: ItemType;
  item_url: string;
  digest_date: string;
  interview_score: number;
  enrichment_mode: string;
  track: InterviewTrack | string;
  level: PrepLevel;
  difficulty: QuestionDifficulty;
  question_type: string;
  question: string;
  answer_framework: string[];
  follow_up: string;
  topics: string[];
  score_source: string;
  next_review_at: string | null;
  ease_factor: number;
  interval_days: number;
  repetitions: number;
  last_practiced_at: string | null;
  is_due: boolean;
}

export interface ItemOut {
  id: number;
  external_id: string;
  canonical_url: string;
  content_hash: string;
  duplicate_group_id: string;
  item_type: ItemType;
  title: string;
  url: string;
  source_slug: string;
  source_name: string;
  authors: string;
  published_at: string;
  fetched_at: string;
  digest_date: string;
  raw_snippet: string;
  raw_content: string;
  extraction_status: ExtractionStatus;
  enrichment_status: EnrichmentStatus;
  content_quality_score: number;
  summary_short: string;
  summary_detailed: Record<string, unknown>;
  topics: string[];
  metadata: Record<string, unknown>;
  importance_score: number;
  interview_score: number;
  score_source: string;
  rubric: Record<string, number>;
  interview_tracks: string[];
  enrichment_mode: string;
  last_enriched_at: string | null;
  is_bookmarked: boolean;
  is_read: boolean;
  why_interviewers_care: string;
  key_concepts: string[];
  system_design_angle: string;
  related_sources: ItemSourceOut[];
  questions?: InterviewQuestionOut[];
}

export interface DigestCounts {
  total: number;
  news: number;
  papers: number;
  repos: number;
  interview: number;
  bookmarked: number;
}

export interface DigestResponse {
  digest_date: string;
  counts: DigestCounts;
  items: ItemOut[];
}

export interface DigestRunOut {
  id: number;
  digest_date: string;
  trigger_type: string;
  started_at: string;
  finished_at: string | null;
  status: string;
  lock_owner: string | null;
  items_fetched: number;
  items_clustered: number;
  items_enriched: number;
  errors: string[];
}

export interface EnrichmentRunOut {
  id: number;
  digest_run_id: number;
  provider: string;
  model: string;
  started_at: string;
  finished_at: string | null;
  requests_total: number;
  requests_succeeded: number;
  requests_failed: number;
  rate_limit_errors: number;
  invalid_json_errors: number;
  fallback_count: number;
  cache_hits: number;
  avg_latency_ms: number;
}

export interface ProviderHealthOut {
  total_runs: number;
  requests_total: number;
  requests_succeeded: number;
  requests_failed: number;
  success_rate: number;
  rate_limit_errors: number;
  invalid_json_errors: number;
  fallback_count: number;
  cache_hits: number;
  avg_latency_ms: number;
  latest_enrichment_run: EnrichmentRunOut | null;
}

export interface HealthResponse {
  status: string;
  db_path: string;
  timezone: string;
  active_provider: string;
  active_model: string;
  latest_run: DigestRunOut | null;
  enrichment_health: ProviderHealthOut | null;
}

export interface SourceOut {
  id: number;
  slug: string;
  name: string;
  source_type: string;
  url: string;
  category: string;
  enabled: boolean;
  last_fetched_at: string | null;
  last_success_at: string | null;
  consecutive_failures: number;
  last_error: string | null;
}

export interface ArchiveDateOut {
  digest_date: string;
  total: number;
  news: number;
  papers: number;
  repos: number;
  interview: number;
}

export interface InterviewRadarItemOut {
  item: ItemOut;
  questions: InterviewQuestionOut[];
}

export interface InterviewRadarResponse {
  digest_date: string | null;
  total: number;
  items: InterviewRadarItemOut[];
}

export interface DailyChallengeResponse {
  digest_date: string;
  due_included: number;
  new_included: number;
  questions: InterviewQuestionOut[];
}

export interface PracticeSessionOut {
  session_id: number;
  question_id: number;
  confidence_rating: number;
  practiced_at: string;
  notes: string;
  question: InterviewQuestionOut;
}

export interface TrackStatsOut {
  track: string;
  label: string;
  total_questions: number;
  practiced_questions: number;
  due_questions: number;
  avg_confidence: number | null;
}

export interface LevelStatsOut {
  level: string;
  total_questions: number;
  practiced_questions: number;
}

export interface WeakTopicOut {
  topic: string;
  total_questions: number;
  practiced_questions: number;
  due_questions: number;
  avg_confidence: number | null;
  weakness_reason: string;
}

export interface InterviewAnalyticsOut {
  total_questions: number;
  practiced_questions: number;
  due_questions: number;
  total_sessions: number;
  avg_confidence: number | null;
  streak_days: number;
  tracks: TrackStatsOut[];
  levels: LevelStatsOut[];
  weak_topics: WeakTopicOut[];
}

export interface UserPreferencesPayload {
  theme: "system" | "light" | "dark";
  reader_theme: "paper" | "sepia" | "eink" | "dark";
  reader_font: "serif" | "sans";
  reader_font_size: "sm" | "md" | "lg" | "xl";
  tracked_topics: string[];
}

export interface ReadingProgressPayload {
  edition_key: string;
  item_id: number | null;
  chapter_index: number;
  scroll_pct: number;
  updated_at?: string | null;
}

export type ActiveTab = "news" | "papers" | "interview" | "reader" | "saved";
