export type MetricResult = {
  score: number | null;
  threshold?: number;
  success: boolean;
  reason: string;
  judge: string | null;
  latency_ms?: number;
  error?: string;
};

export type RagCheck = { success: boolean; relevancy: MetricResult; faithfulness: MetricResult };

export type GoldenCase = {
  id: string;
  category: string;
  input: string;
  retrieval_context: string[];
  expected_output: string;
  actual_output: string;
  expected_verdict: "pass" | "fail";
  notes?: string;
};

export type RagCase = {
  id: string;
  query: string;
  context: string[];
  actual_output: string;
  expected_verdict: "pass" | "fail";
};

export type SuiteResult<R> = {
  suite: "insurance" | "rag";
  total: number;
  passed: number;
  failed: number;
  errors: number;
  matched_expected: number;
  all_matched: boolean;
  duration_ms: number;
  results: R[];
};

export type InsuranceSuiteRow = MetricResult & {
  id: string;
  category?: string;
  input: string;
  expected_verdict: "pass" | "fail";
  matches_expected: boolean;
};

export type RagSuiteRow = RagCheck & {
  id: string;
  query: string;
  expected_verdict: "pass" | "fail";
  matches_expected: boolean;
  error?: string;
};

export type KbDocument = {
  id: string;
  filename: string;
  ext: string;
  size_bytes: number;
  n_chunks: number;
  n_tokens: number;
  created_at: number;
};

export type KbStats = {
  documents: number;
  chunks: number;
  tokens: number;
  embedder: string;
  embedder_id: string;
  dense_ready: boolean;
  by_type: Record<string, number>;
};

export type SearchHit = {
  chunk_id: string;
  doc_id: string;
  filename: string;
  ext: string;
  chunk_index: number;
  text: string;
  score: number;
  dense: number;
  bm25: number;
  n?: number;
};

export type SearchResponse = { results: SearchHit[]; degraded: boolean; mode: string; took_ms: number };

export type AskResponse = {
  answer: string;
  sources: SearchHit[];
  context: string[];
  provider: string | null;
  latency_ms?: number;
  degraded: boolean;
};

export type Agent = {
  id: string;
  name: string;
  icon: string;
  category: string;
  description: string;
  placeholder: string;
  use_kb: boolean;
};

export type AgentRun = {
  agent: string;
  output: string;
  provider: string;
  latency_ms: number;
  sources: SearchHit[];
  grounded: boolean;
};

export type ActivityEvent = {
  id: string;
  ts: number;
  type: string;
  summary: string;
  success?: boolean;
  [key: string]: unknown;
};

export type Provider = { key: string; label: string; model: string; configured: boolean; cooling_down_s: number };

export type PlatformConfig = {
  providers: Provider[];
  embeddings: { label: string; id: string; dim: number };
  vector_db: string;
  chunking: { size_tokens: number; overlap_tokens: number; strategy: string };
  hybrid_alpha: number;
  thresholds: { insurance: number; relevancy: number; faithfulness: number };
  default_insurance_steps: string[];
  supported_extensions: string[];
  max_upload_mb: number;
  rate_limit: {
    client_remaining: number;
    client_limit_per_hour: number;
    global_remaining: number;
    global_limit_per_day: number;
  };
  auth_enabled: boolean;
};

export type Dashboard = {
  kb: KbStats;
  activity: {
    evaluations: number;
    evaluations_passed: number;
    pass_rate: number | null;
    suite_runs: number;
    asks: number;
    agent_runs: number;
    ingested_files: number;
  };
  recent: ActivityEvent[];
  providers: string[];
};
