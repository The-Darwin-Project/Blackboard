// BlackBoard/ui/src/api/types.ts
// @ai-rules:
// 1. [Constraint]: All interfaces use snake_case to match Python API exactly -- no camelCase transformation.
// 2. [Pattern]: GraphResponse is the /topology/graph contract: nodes + edges + tickets. No plans field.
// 3. [Pattern]: TicketNode.resolved_service is nullable -- populated by future probe heuristic (currently always null from backend).
// 4. [Pattern]: getAgentFromEventType() maps EventType to agent name for UI coloring. Keep in sync with Python EventType enum.
/**
 * TypeScript interfaces matching Python models.
 * Using snake_case to match API exactly (no transformation).
 */

// =============================================================================
// Enums
// =============================================================================

export type EventStatus =
  | 'new'
  | 'active'
  | 'waiting_approval'
  | 'deferred'
  | 'resolved'
  | 'closed';

export type EventType =
  | 'telemetry_received'
  | 'service_discovered'
  // Drift detection
  | 'deployment_detected'
  // Anomaly events (from Aligner)
  | 'high_cpu_detected'
  | 'high_memory_detected'
  | 'high_error_rate_detected'
  | 'anomaly_resolved'
  | 'aligner_observation'
  // Architect autonomous
  | 'architect_analyzing'
  // SysAdmin execution
  | 'sysadmin_executing'
  // Brain lifecycle
  | 'brain_event_created'
  | 'brain_agent_routed'
  | 'brain_event_closed'
  | 'brain_event_deferred';

// =============================================================================
// Service & Topology
// =============================================================================

export interface Metrics {
  cpu: number;
  memory: number;
  error_rate: number;
}

export interface Dependency {
  target: string;
  type: string;
  env_var: string | null;
}

export interface ArgoCDOperation {
  type: 'current' | 'history';
  phase?: string;
  startedAt?: string;
  finishedAt?: string;
  revision?: string;
  deployedAt?: string;
}

export interface Service {
  name: string;
  version: string;
  metrics: Metrics;
  dependencies: string[];
  last_seen: number;
  namespace?: string | null;
  health_status?: string | null;
  sync_status?: string | null;
  argocd_app?: string | null;
  argocd_instance?: string | null;
  last_operations?: ArgoCDOperation[] | null;
  source_repo_url?: string | null;
  gitops_repo?: string | null;
  gitops_repo_url?: string | null;
  gitops_config_path?: string | null;
  replicas_ready?: number | null;
  replicas_desired?: number | null;
  escalation_flag?: string | null;
}

export interface TopologySnapshot {
  services: string[];
  edges: Record<string, string[]>;
}

export interface TopologyResponse {
  services: Record<string, Service>;
  edges: Record<string, string[]>;
}

// =============================================================================
// Graph Visualization (Cytoscape.js)
// =============================================================================

export type NodeType = 'service' | 'database' | 'cache' | 'external';
export type HealthStatus = 'healthy' | 'warning' | 'critical' | 'unknown';

export interface GraphNode {
  id: string;
  type: NodeType;
  label: string;
  metadata: {
    version: string;
    health: HealthStatus;
    health_status?: string | null;
    sync_status?: string | null;
    namespace?: string | null;
    argocd_app?: string | null;
    argocd_instance?: string | null;
    last_seen: number;
    source_repo_url?: string | null;
    gitops_repo?: string;
    gitops_repo_url?: string;
    gitops_config_path?: string;
    replicas_ready?: number;
    replicas_desired?: number;
    escalation_flag?: string;
    escalation_scope?: string;
    icon?: string;
  };
}

export interface GraphEdge {
  source: string;
  target: string;
  protocol: string;
  type: string;  // 'hard' or 'async'
}

export interface TicketNode {
  event_id: string;
  status: EventStatus;
  source: string;
  reason: string;
  turn_count: number;
  elapsed_seconds: number;
  current_agent: string | null;
  defer_count: number;
  defer_until?: number | null;
  defer_started_at?: number | null;
  has_work_plan: boolean;
  resolved_service: string | null;
  workspace_scope?: WorkspaceScope | null;
  team_id?: string | null;
  workspace_id?: string | null;
  created_by_email?: string | null;
}

export interface AppNode {
  name: string;
  health: string;
  sync_status: string;
  namespace: string;
  argocd_app: string;
  argocd_instance?: string | null;
  last_seen?: number | null;
}

export interface GraphResponse {
  nodes: GraphNode[];
  edges: GraphEdge[];
  tickets: TicketNode[];
  apps?: AppNode[];
}

// =============================================================================
// Message Status (read receipt protocol)
// =============================================================================

export type MessageStatus = 'sent' | 'delivered' | 'evaluated' | 'processed';

// =============================================================================
// Event Evidence (structured ticket data)
// =============================================================================

export interface EventMetrics {
  cpu: number;
  memory: number;
  error_rate: number;
  replicas: string;
}

export interface CiContext {
  cnv_version?: string;
  jenkins_url?: string;
  failed_jobs?: Array<{
    job_name?: string;
    build_number?: number;
    result?: string;
    parameters?: Record<string, string>;
    console_tail?: string;
    jenkins_link?: string;
  }>;
  missing_jobs?: Array<{
    job_name?: string;
    last_build_number?: number;
    last_result?: string;
  }>;
  llm_triage?: Array<{
    job_name?: string;
    classification?: string;
    confidence?: number;
    recommended_action?: string;
  }>;
  /** Narrative failure analysis (backend: models.CIAnalysis), rendered server-side
   * into the markdown event report -- no dedicated UI consumer yet, tracked here so
   * the backend schema doesn't drift untracked from frontend typings. */
  analysis?: {
    summary?: string;
    probable_cause?: string;
    suggested_next_step?: string;
    signals?: string[];
    confidence?: number;
  };
  [key: string]: unknown;
}

export interface JiraContext {
  issue_key?: string | null;
  project_key?: string | null;
  issue_url?: string | null;
  summary?: string | null;
  status?: string | null;
  priority?: string | null;
  components?: string[] | null;
  labels?: string[] | null;
  mission_label?: string | null;
  target_service?: string | null;
  target_repo?: string | null;
  [key: string]: unknown;
}

export interface EventEvidence {
  display_text: string;
  source_type: string;
  triggered_by?: string | null;
  domain: 'disorder' | 'clear' | 'complicated' | 'complex' | 'chaotic' | 'casual';
  brain_domain?: string;
  brain_severity?: 'info' | 'warning' | 'critical';
  domain_confidence?: 'assessed' | 'default';
  severity: 'info' | 'warning' | 'critical';
  metrics?: EventMetrics;
  kargo_context?: Record<string, string>;
  argocd_app?: string | null;
  ci_context?: CiContext;
  project?: string | null;
  gitlab_context?: { project?: string | null; project_path?: string | null };
  github_context?: { repo?: string | null };
  github_issue_context?: {
    owner?: string;
    repo?: string;
    issue_number?: number;
    title?: string;
    author?: string;
    html_url?: string;
    created_at?: string;
    [key: string]: unknown;
  };
  jira_context?: JiraContext | null;
}

/** List-level event summary returned by /queue/active and /queue/closed/list. */
export type SubjectType = 'service' | 'kargo_stage' | 'system' | 'jira' | 'ci_gating' | 'github_issue';
export type TitleSource = 'fallback' | 'llm' | 'user';

export interface ActiveEvent {
  id: string;
  title?: string | null;
  title_source?: TitleSource | null;
  source: string;
  service: string;
  subject_type?: SubjectType;
  status: EventStatus;
  reason: string;
  evidence: EventEvidence;
  turns: number;
  created: string;
  unread_notes?: number;
  /** Unix seconds when FRIDAY's defer timer fires (from Redis). */
  defer_until?: number;
  /** Unix seconds of the last brain.defer turn (conversation). */
  defer_started_at?: number;
  /** True when a StateWatcher subscription is actively polling for this event. */
  subscription_active?: boolean;
  token_total?: number;
  workspace_scope?: WorkspaceScope | null;
  team_id?: string | null;
  workspace_id?: string | null;
  created_by_email?: string | null;
  current_agent?: string | null;
  approval_requested_sha?: string | null;
  pending_approval?: PendingApproval | null;
  approved_mr_id?: string | null;
  approved_mr_sha?: string | null;
  approved_category?: ApprovalCategory | null;
}

// =============================================================================
// Event Queue (Brain conversation documents)
// =============================================================================

export interface EventInput {
  reason: string;
  evidence: EventEvidence;
  timeDate: string;
}

export type AttachmentKind = 'image' | 'pdf' | 'text';

export interface TurnAttachment {
  name: string;
  mime_type: string;
  kind: AttachmentKind;
  size_bytes: number;
  data_url?: string | null;
  text_content?: string | null;
}

// TODO(dex): Add currentUser to WebSocket context for authenticated sessions
export interface ConversationTurn {
  turn: number;
  actor: string;
  action: string;
  thoughts?: string;
  result?: string;
  plan?: string;
  selectedAgents?: string[];
  taskForAgent?: Record<string, unknown>;
  requestingAgent?: string;
  executed?: boolean;
  evidence?: string;
  waitingFor?: string;
  pendingApproval?: boolean;
  image?: string;
  attachments?: TurnAttachment[] | null;
  status?: MessageStatus;
  source?: string;
  user_name?: string;
  timestamp: number;
  approval_id?: string;
  approval_options?: ApprovalOption[];
  approval_resolution?: ApprovalResolution;
  approval_binding?: ApprovalBinding | null;
  approved_mr_id?: string | null;
  approved_mr_sha?: string | null;
  jarvis_intent?: 'stabilization_clear' | 'concern' | null;
}

export type EventSource = 'aligner' | 'chat' | 'slack' | 'headhunter' | 'timekeeper' | 'jarvis';

export interface TokenUsageDict {
  input_tokens: number;
  output_tokens: number;
  thinking_tokens: number;
  cached_tokens: number;
  tool_use_tokens: number;
  total_tokens: number;
  calls: number;
}

export type ApprovalErrorKind = 'sha_drift' | 'sha_unresolvable' | 'closed' | 'stale_approval' | 'not_waiting' | 'invalid_option' | 'invalid_image' | 'image_too_large' | 'ambiguous_options' | 'auth_rejected' | 'iam_unavailable' | 'onboarding_required' | 'payload_too_large' | 'invalid_payload' | 'error';

export type ApprovalEffect = 'approve' | 'steer' | 'reject';

export type ApprovalCategory = 'git_merge' | 'operational' | 'general';

export type ApprovalBindingStatus = 'bound' | 'unbound_merge_risk' | 'target_unreachable' | 'not_applicable';

export interface ApprovalBindingVcs {
  platform?: string | null;
  repo?: string | null;
  mr_id?: string | null;
  target_url?: string | null;
  sha?: string | null;
}

export interface ApprovalBinding {
  category: ApprovalCategory;
  binding_status: ApprovalBindingStatus;
  vcs?: ApprovalBindingVcs | null;
}

export interface OpsErrorState {
  eventId?: string;
  kind: ApprovalErrorKind;
  message: string;
  liveSha?: string;
  approvalRequestedSha?: string;
  optionId?: string;
  approvalId?: string;
}

export interface ApprovalOption {
  id: string;
  label: string;
  description?: string;
  effect: ApprovalEffect;
}

export interface PendingApproval {
  approval_id: string;
  options: ApprovalOption[];
  summary?: string;
  requested_sha?: string | null;
  category?: ApprovalCategory | null;
  target_url?: string | null;
  target_platform?: string | null;
  target_repo?: string | null;
  target_mr_id?: string | null;
}

export interface ApprovalResolution {
  approval_id?: string;
  outcome: 'option' | 'write_in' | 'error' | 'closed' | 'superseded' | 'expired';
  option_id?: string;
  option_label?: string;
  effect?: ApprovalEffect;
  write_in_text?: string;
  resolved_at?: number;
  resolved_by?: string;
  approved_mr_id?: string | null;
  approved_mr_sha?: string | null;
  target_url?: string | null;
  target_repo?: string | null;
  category?: ApprovalCategory | null;
}

export interface DecisionPayload {
  approval_id?: string;
  option_id: string;
  write_in_text?: string;
  image?: string;
  expected_sha?: string;
}

export interface EventDocument {
  id: string;
  title?: string | null;
  title_source?: TitleSource | null;
  source: EventSource;
  status: EventStatus;
  brain_phase?: string;
  service: string;
  subject_type?: SubjectType;
  event: EventInput;
  conversation: ConversationTurn[];
  sticky_notes?: Array<{ timestamp: string; content: string; read: boolean }>;
  unread_notes?: number;
  token_usage?: TokenUsageDict;
  workspace_scope?: WorkspaceScope | null;
  created_by_email?: string | null;
  team_id?: string | null;
  workspace_id?: string | null;
  approval_requested_sha?: string | null;
  pending_approval?: PendingApproval | null;
  approved_mr_id?: string | null;
  approved_mr_sha?: string | null;
  approved_category?: ApprovalCategory | null;
  closed_at?: number | null;
  doc_version?: number | null;
  followup_from?: string | null;
  binary_pruned_at?: string | null;
}

export interface LlmTelemetryPoolStats {
  tokens_used_60s?: number;
  tpm_limit?: number;
  sustained_limit?: number;
  reserve_tokens?: number;
  tokens_remaining?: number;
  utilization_pct?: number;
  total_requests?: number;
  total_tokens?: number;
  throttle_events?: number;
  active_reservations?: number;
  high_priority_waiters?: number;
}

export interface LlmTelemetryBucket {
  input_tokens?: number;
  output_tokens?: number;
  thinking_tokens?: number;
  cached_tokens?: number;
  tool_use_tokens?: number;
  total_tokens?: number;
  calls?: number;
}

export interface LlmTelemetryBreakdown {
  global?: LlmTelemetryPoolStats;
  pools?: Record<string, LlmTelemetryPoolStats>;
  callers?: Record<string, LlmTelemetryBucket>;
  teams?: Record<string, LlmTelemetryBucket>;
  cache_control?: CacheControlTelemetry;
}

export interface HourlyTokenRollupRow {
  caller: string;
  model: string;
  provider: string;
  input_tokens: number;
  cached_tokens: number;
  output_tokens: number;
  thinking_tokens: number;
  total_tokens: number;
  calls: number;
  cache_hit_pct: number;
  breakeven_applicable: boolean;
  below_breakeven: boolean | null;
}

export type CacheControlLatchState = 'closed' | 'open' | 'half_open' | 'probing';

export interface CacheControlLatchEntry {
  state: CacheControlLatchState;
  latched_until?: number | null;
  last_error_ts?: number | null;
  retry_count: number;
}

export interface CacheControlTelemetry {
  scope: 'process';
  policy: string;
  mode: string;
  entries: Record<string, CacheControlLatchEntry>;
}

export interface HourlyTokenRollupResponse {
  hours: number;
  breakeven_hit_pct: number;
  rows: HourlyTokenRollupRow[];
  cache_control?: CacheControlTelemetry;
}

// =============================================================================
// Architecture Events
// =============================================================================

export interface ArchitectureEvent {
  type: EventType;
  timestamp: number;
  details: Record<string, unknown>;
  narrative?: string;  // Human-readable explanation of the event
}

// =============================================================================
// Chat (event-based)
// =============================================================================

export interface ChatEventRequest {
  message: string;
  service?: string;
  event_id?: string;
  image?: string;
  attachments?: TurnAttachment[];
}

export interface ChatEventResponse {
  event_id: string;
  status: string;
  followup_from?: string | null;
}

// =============================================================================
// Health
// =============================================================================

export interface HealthResponse {
  status: string;
}

// =============================================================================
// Flow Observability
// =============================================================================

export interface FlowMetrics {
  queue_depth: number;
  active_events: number;
  busy_agents: number;
  idle_agents: number;
  active_subscriptions: number;
  avg_event_age_sec: number;
  deferred_events: number;
  waiting_approval_events: number;
  headhunter_pending: number;
  headhunter_gitlab_pending?: number;
  headhunter_github_pending?: number;
  headhunter_jira_pending?: number;
  headhunter_gitlab_breaker?: 'closed' | 'open' | 'half_open' | string;
  headhunter_github_breaker?: 'closed' | 'open' | 'half_open' | string;
  headhunter_jira_breaker?: 'closed' | 'open' | 'half_open' | string;
  aligner_pending: number;
  jenkins_pending: number;
  jenkins_breaker_open: boolean;
  jenkins_view_unhealthy: boolean;
  wip_used: number;
  wip_cap: number;
  wip_utilization_pct: number;
  wip_available: number;
  wip_by_team?: Record<string, number>;
  avg_reconcile_ms: number;
  token_total_60s: number;
  token_calls_60s: number;
  token_input_60s?: number;
  token_cached_60s?: number;
  cache_hit_rate_pct?: number;
  brain_cache_hit_rate_pct?: number;
  snapshot_timestamp: number | null;
  agents_by_role: Record<string, { busy: number; idle: number }>;
  staleness_guards: Array<Record<string, unknown>>;
  active_user_sessions?: number;
  peak_pool_utilization_pct?: number;
  gemini_tpm_used?: number;
  gemini_tpm_limit?: number;
  claude_tpm_used?: number;
  claude_tpm_limit?: number;
  enmaas_tpm_used?: number;
  enmaas_tpm_limit?: number;
}

export interface FlowSnapshot {
  timestamp: number;
  queue_depth: number;
  active_events: number;
  deferred_events: number;
  waiting_approval_events: number;
  headhunter_pending: number;
  headhunter_gitlab_pending?: number;
  headhunter_github_pending?: number;
  headhunter_gitlab_breaker?: 'closed' | 'open' | 'half_open' | string;
  headhunter_github_breaker?: 'closed' | 'open' | 'half_open' | string;
  aligner_pending: number;
  jenkins_pending: number;
  jenkins_breaker_open: boolean;
  jenkins_view_unhealthy: boolean;
  wip_used: number;
  wip_cap: number;
  wip_utilization_pct: number;
  wip_available: number;
  busy_agents: number;
  idle_agents: number;
  active_subscriptions: number;
  avg_event_age_sec: number;
  avg_reconcile_ms: number;
  reconcile_count_delta: number;
  error_count_delta: number;
  dispatch_total?: number;
  dispatch_success_rate_pct?: number;
  dispatch_infra_fails?: number;
  dispatch_circuit_breaks?: number;
  avg_spawn_latency_sec?: number;
  token_input_delta: number;
  token_output_delta: number;
  token_thinking_delta: number;
  token_cached_delta: number;
  token_tool_use_delta: number;
  token_total_delta: number;
  token_calls_delta: number;
  token_total_cumulative: number;
  brain_token_input_delta?: number;
  brain_token_cached_delta?: number;
  tpm_used?: number;
  tpm_limit?: number;
  tpm_utilization_pct?: number;
  quota_throttle_delta?: number;
  tampering_strikes?: number;
  quota_shed_tier1_total?: number;
  quota_shed_tier2_total?: number;
  atdd_cycle_sec?: number | null;
  active_user_sessions?: number;
  peak_pool_utilization_pct?: number;
  gemini_tpm_used?: number;
  gemini_tpm_limit?: number;
  claude_tpm_used?: number;
  claude_tpm_limit?: number;
  enmaas_tpm_used?: number;
  enmaas_tpm_limit?: number;
  claude_token_total_delta?: number;
  sidecar_token_total_delta?: number;
  wip_by_team?: Record<string, number>;
}

export interface AlignerPendingItem {
  key: string;
  target: string;
  anomaly_type: string;
  display_text: string;
  severity: string;
  domain: string;
  argocd_app: string;
  namespace: string;
  subject_type: string;
  first_seen: number;
}

export interface JenkinsPendingItem {
  key: string;
  target: string;
  version: string;
  category: string;
  job_name: string;
  result: string;
  build_number: number | null;
  url: string;
  first_seen: number;
}

// =============================================================================
// Public Configuration (AI Transparency & Compliance)
// =============================================================================

export interface AuthConfig {
  enabled: boolean;
  issuerUrl?: string;
  clientId?: string;
  loginDisclaimer?: string;
}

export interface AuthUser {
  sub: string;
  name: string;
  email: string;
  groups?: string[];
}

export interface AppConfig {
  contactEmail: string;
  feedbackFormUrl: string;
  appVersion: string;
  auth?: AuthConfig;
  trustedProxyEnabled?: boolean;
  loginDisclaimer?: string;
  iam?: { enabled: boolean; enforceOnboarding: boolean };
  nightwatcher?: { enabled: boolean };
}

// =============================================================================
// IAM & Admin Console
// =============================================================================

export type TeamRole = 'viewer' | 'member' | 'maintainer' | 'team_admin';
export type WorkspaceView = 'workspace' | 'ops';
export type WorkspaceScope = 'private' | 'team' | 'global';
export type MembershipSource = 'idp' | 'manual' | 'join_request' | 'bootstrap';
export type AdminSource = 'manual' | 'idp' | 'bootstrap';
export type ResolutionMode = 'l1' | 'db' | 'degraded' | 'stateless';
export type ResourceType =
  | 'service'
  | 'gitlab_repo'
  | 'github_repo'
  | 'kargo_project'
  | 'argocd_app'
  | 'argocd_instance'
  | 'ci_job'
  | 'jira_project';

export type ArgoCDRuntimeState = 'connected' | 'degraded' | 'starting' | 'stopped';

export interface ArgoCDInstanceRuntime {
  status: ArgoCDRuntimeState | string;
  last_sync_ts: number | null;
  app_count: number;
  service_count: number;
  last_error: string | null;
}

export interface ArgoCDInstance {
  slug: string;
  display_name: string;
  server_url: string;
  secret_name: string;
  insecure_tls: boolean;
  access_mode: 'readonly' | 'readwrite';
  enabled: boolean;
  alerting_enabled: boolean;
  app_namespace_filter: string;
  created_at?: string | null;
  updated_at?: string | null;
  runtime: ArgoCDInstanceRuntime;
}

export interface ArgoCDInstanceCreateInput {
  slug: string;
  display_name?: string;
  server_url?: string;
  secret_name: string;
  insecure_tls?: boolean;
  access_mode?: 'readonly' | 'readwrite';
  enabled?: boolean;
  alerting_enabled?: boolean;
  app_namespace_filter?: string;
}

export interface ArgoCDInstanceUpdateInput {
  display_name?: string;
  server_url?: string;
  secret_name?: string;
  insecure_tls?: boolean;
  access_mode?: 'readonly' | 'readwrite';
  enabled?: boolean;
  alerting_enabled?: boolean;
  app_namespace_filter?: string;
}

export interface ArgoCDTestResult {
  ok: boolean;
  latency_ms: number;
  server_version: string | null;
  app_count: number;
  auth_mode: string | null;
  error: string | null;
}

export interface TeamMembershipClaim {
  team_slug: string;
  role: TeamRole;
  source: MembershipSource;
}

export interface IamMeResponse {
  user_id?: string;
  email: string | null;
  display_name?: string | null;
  full_name?: string | null;
  iam_enabled: boolean;
  resolution: ResolutionMode;
  iam_degraded: boolean;
  break_glass_eligible: boolean;
  is_platform_admin: boolean;
  is_platform_admin_source?: AdminSource | null;
  enforce_onboarding: boolean;
  contact_email?: string;
  onboarding_completed_at?: string | null;
  ai_governance_ack_at?: string | null;
  github_username?: string | null;
  gitlab_username?: string | null;
  default_view?: WorkspaceView;
  default_scope?: WorkspaceScope;
  team_memberships: TeamMembershipClaim[];
  managed_team_slugs: string[];
}

export interface IamTeam {
  slug: string;
  name: string;
  description: string;
  idp_groups: string[];
  slack_channel_id?: string | null;
  created_at?: string | null;
}

export interface IamTeamMember {
  team_slug: string;
  user_email: string;
  role: TeamRole;
  source: MembershipSource;
  granted_by?: string | null;
  created_at?: string | null;
}

export interface IamJoinRequest {
  id: string;
  team_slug: string;
  requester_email: string;
  requested_role: TeamRole;
  message: string;
  status: string;
  decided_by?: string | null;
  decided_at?: string | null;
  created_at?: string | null;
}

export interface IamAssistanceRequest {
  id: string;
  requester_email: string;
  message: string;
  status: string;
  resolved_by?: string | null;
  assigned_team_slug?: string | null;
  resolved_at?: string | null;
  created_at?: string | null;
}

export interface IamInboxResponse {
  join_requests: IamJoinRequest[];
  assistance_requests: IamAssistanceRequest[];
}

export interface IamInboxCountResponse {
  count: number;
}

export interface IamResourceBinding {
  id: string;
  team_slug: string;
  resource_type: ResourceType;
  resource_key: string;
  created_by?: string | null;
  created_at?: string | null;
}

export interface IamUser {
  email: string;
  display_name: string;
  full_name: string;
  is_platform_admin: boolean;
  is_platform_admin_source?: AdminSource | null;
  onboarding_completed_at?: string | null;
  ai_governance_ack_at?: string | null;
  github_username?: string | null;
  gitlab_username?: string | null;
  default_view?: WorkspaceView;
  default_scope?: WorkspaceScope;
  team_memberships: TeamMembershipClaim[];
  last_seen_at?: string | null;
  created_at?: string | null;
}

export interface OnboardingSubmitPayload {
  display_name: string;
  github_username?: string | null;
  gitlab_username?: string | null;
  default_view: WorkspaceView;
  default_scope: WorkspaceScope;
  join_team_slugs: string[];
  request_assistance: boolean;
  assistance_message: string;
  ai_governance_ack: boolean;
}

export interface OnboardingSubmitResponse {
  user: IamUser;
  created_join_requests: IamJoinRequest[];
  created_assistance_request: IamAssistanceRequest | null;
}

export interface PreferencesPatchPayload {
  display_name?: string;
  github_username?: string;
  gitlab_username?: string;
  default_view?: WorkspaceView;
  default_scope?: WorkspaceScope;
}

export interface PreferencesPatchResponse {
  user: IamUser;
}

export interface MyPendingRequestsResponse {
  join_requests: IamJoinRequest[];
  assistance_requests: IamAssistanceRequest[];
}

export interface IamHealthResponse {
  healthy: boolean;
  iam_enabled?: boolean;
  degraded?: boolean;
  pool?: { healthy: boolean; connected?: boolean; size?: number; last_error?: string | null };
  redis?: { healthy: boolean };
  ocp_group_gate?: Record<string, unknown>;
}

export interface IamAuditEntry {
  id?: number | string | null;
  actor_email: string;
  action: string;
  target_type: string;
  target_id: string;
  detail?: Record<string, unknown>;
  created_at?: string | null;
}

// =============================================================================
// Shifts (Nightwatcher)
// =============================================================================

export interface ShiftReportSummary {
  shift_date: string;
  window: 'morning' | 'evening';
  status: 'completed' | 'running' | 'empty' | 'failed' | 'quota_exhausted';
  escalation_count: number;
  incident_count: number;
  noise_reduction_pct: number;
  failed_cluster_count: number;
}

export interface StagedEscalationDTO {
  event_id: string;
  service: string;
  source: string;
  platform: string;
  priority: string;
  summary: string | null; // backend StagedEscalation.summary is `str | None`
  description: string;
  staged_at: number;
}

export interface ShiftIncidentDTO {
  platform: string;
  summary: string;
  description: string;
  priority: string;
  status: string;
  affected_events: string[];
  jira_issue_key: string;
  jira_url: string;
  extended: boolean;
  smartsheet_row_id?: string;
  smartsheet_url?: string;
}

export interface ShiftInvestigationDTO {
  task: string;
  service: string;
  agent_result: string;
  duration_seconds: number;
  cluster_id: string;
}

export interface ShiftReportFull {
  shift_date: string;
  window: 'morning' | 'evening';
  window_start: string;
  window_end: string;
  status: 'completed' | 'running' | 'empty' | 'failed' | 'quota_exhausted';
  manifest: StagedEscalationDTO[];
  incidents: ShiftIncidentDTO[];
  investigations: ShiftInvestigationDTO[];
  summary_text: string;
  metrics: Record<string, number>;
  started_at: number | null;
  completed_at: number | null;
}

export interface ShiftCurrentStatus {
  pending_count: number;
  next_sweep_utc: string;
  enabled: boolean;
}

// =============================================================================
// Reports (persisted event snapshots)
// =============================================================================

export interface ScheduledEvent {
  id: string;
  name: string;
  schedule_type: 'one_shot' | 'recurring';
  cron: string | null;
  fire_at: number;
  repo_url: string | null;
  mr_url: string | null;
  service: string | null;
  instructions: string;
  approval_mode: 'autonomous' | 'notify_and_wait';
  on_failure: 'notify' | 'close_event' | 'retry_once' | 'escalate_human';
  notify_emails: string[];
  domain: 'clear' | 'complicated';
  severity: 'info' | 'warning';
  created_by: string;
  enabled: boolean;
  last_fired: number | null;
  workspace_scope?: WorkspaceScope | null;
  team_id?: string | null;
  workspace_id?: string | null;
  created_by_email?: string | null;
}

export interface ReportMeta {
  event_id: string;
  title?: string | null;
  service: string;
  source: string;
  subject_type?: SubjectType;
  domain: 'disorder' | 'clear' | 'complicated' | 'complex' | 'chaotic' | 'casual';
  severity: 'info' | 'warning' | 'critical';
  turns: number;
  reason: string;
  /** Evidence display_text from the original event. Absent on legacy reports persisted before this field was added. */
  display_text?: string;
  closed_at: string;
  indexed_at?: number;
  triggered_by?: string | null;
  workspace_scope?: WorkspaceScope | null;
  team_id?: string | null;
  workspace_id?: string | null;
  created_by_email?: string | null;
}

export interface ReportSearchResponse {
  items: ReportMeta[];
  next_cursor: string | null;
  has_more: boolean;
}

export interface ReportFull extends ReportMeta {
  markdown: string;
}

// =============================================================================
// Kargo Stage Status (failed promotion and verification snapshots from KargoObserver)
// =============================================================================

export interface KargoStageStatus {
  project: string;
  stage: string;
  promotion: string;
  phase: string;
  message: string;
  failed_step: string;
  service: string;
  mr_url: string;
  started_at?: string;
  finished_at?: string;
  freight?: string;
  failure_type?: 'promotion' | 'verification';
  verification_id?: string;
  analysis_run?: string;
}

// =============================================================================
// Jira Missions (Headhunter tracked issues)
// =============================================================================

export type JiraMissionPhase =
  | 'pending_analysis'
  | 'reanalyze_requested'
  | 'analyzed'
  | 'queued_wip'
  | 'waiting_approval'
  | 'executing'
  | 'stalled';

export interface JiraMission {
  key: string;
  project_key: string;
  summary: string;
  status: string;
  priority: string;
  labels: string[];
  mission_label: string;
  phase: JiraMissionPhase;
  event_id: string | null;
  event_status: string | null;
  close_reason: string | null;
  wip_blocked: boolean;
  issue_url: string;
  analysis: string | null;
  updated_at: string | null;
}

// =============================================================================
// Observations (FRIDAY numeric series per event)
// =============================================================================

export interface ObservationPoint {
  timestamp: string;
  epoch: number;
  value: number;
  unit: string;
  phase: string;
  event_id: string;
  service: string;
}

export interface ObservationSeries {
  name: string;
  count: number;
  min: number;
  max: number;
  latest_value: number;
  unit: string;
  first_at: string;
  last_at: string;
  span_minutes: number;
  trend: 'rising' | 'falling' | 'stable';
  points: ObservationPoint[];
}

export interface ObservationsResponse {
  event_id: string;
  event_opened: string;
  event_age_minutes: number;
  observations: ObservationSeries[];
  /** Server-authoritative regex (as a string) for valid observation series names. */
  name_pattern: string;
  /** Server-authoritative cap on series selectable for a single report. */
  max_report_series: number;
}

// =============================================================================
// Observation Management
// =============================================================================

export interface ReportResponse {
  markdown: string;
  filename: string;
  series_count: number;
  generated_at: string;
}

export interface RenameRequest {
  new_name: string;
}

export interface BulkDeleteRequest {
  names: string[];
}

// =============================================================================
// Agent Registry (connected sidecars)
// =============================================================================

export interface AgentRegistryEntry {
  agent_id: string;
  role: string;
  busy: boolean;
  current_event_id: string | null;
  current_task_id: string | null;
  connected_at: number;
  cli: string;
  model: string;
  ephemeral?: boolean;
  bound_event_id?: string | null;
  current_role?: string | null;
}

// =============================================================================
// Agent Mapping Helper
// =============================================================================

export type Agent = 'aligner' | 'architect' | 'sysadmin' | 'developer' | 'qe' | 'security_analyst' | 'code_reviewer' | 'explorer' | 'brain';

// =============================================================================
// Field Notes Notebook
// =============================================================================

export interface FieldNote {
  note_id: string;
  content: string;
  category: 'env-quirk' | 'correction' | 'cross-event' | 'workflow' | 'convention';
  event_id: string;
  timestamp: string;
}

export interface NotebookResponse {
  notes: FieldNote[];
  count: number;
}

// =============================================================================
// Knowledge Facts (darwin_knowledge)
// =============================================================================

export type KnowledgeScope = 'convention' | 'ownership' | 'historical' | 'relationship';

export interface KnowledgeFact {
  knowledge_id: string;
  topic: string;
  fact: string;
  scope: KnowledgeScope;
  source: string;
  confidence: number;
  valid_until: number | null;
  created_at: number;
  updated_at: number;
}

export interface KnowledgePoint {
  id: string;
  payload: KnowledgeFact;
}

/** Cursor-scroll envelope for GET /queue/admin/knowledge. Mirrors ReportSearchResponse. */
export interface KnowledgeScrollResponse {
  items: KnowledgePoint[];
  next_cursor: string | null;
  has_more: boolean;
}

// =============================================================================
// Cognitive Topology (Bridged PG KG + Qdrant Recall Graph)
// =============================================================================

export interface TopologyNode {
  id: string;
  type: string;
  label: string;
  properties: Record<string, unknown>;
  heat: number;
  degree: number;
  community: string;
  community_id: string;
  qdrant_alias?: string;
  store_origin?: string;
}

export interface TopologyEdge {
  id: string;
  source: string;
  target: string;
  rel_type: string;
  weight: number;
  evidence: string;
  source_event_id: string;
  store_origin: string;
}

export interface TopologyCommunity {
  id: string;
  label: string;
  node_count: number;
  services: string[];
  is_global: boolean;
}

export interface TopologyStats {
  node_count: number;
  edge_count: number;
  community_count: number;
  kg_degraded: boolean;
  cache_hit: boolean;
}

export interface CognitiveTopologyResponse {
  nodes: TopologyNode[];
  edges: TopologyEdge[];
  communities: TopologyCommunity[];
  stats: TopologyStats;
  kg_degraded: boolean;
  days: number;
  generated_at: number;
}

export interface WSMessage {
  type: string;
  event_id?: string;
  [key: string]: unknown;
}

export function getAgentFromEventType(eventType: EventType): Agent {
  switch (eventType) {
    // Aligner events (observation)
    case 'telemetry_received':
    case 'service_discovered':
    case 'deployment_detected':
    case 'high_cpu_detected':
    case 'high_memory_detected':
    case 'high_error_rate_detected':
    case 'anomaly_resolved':
    case 'aligner_observation':
      return 'aligner';
    // Architect events (strategy)
    case 'architect_analyzing':
      return 'architect';
    // SysAdmin events (execution)
    case 'sysadmin_executing':
      return 'sysadmin';
    // Brain lifecycle events
    case 'brain_event_created':
    case 'brain_agent_routed':
    case 'brain_event_closed':
    case 'brain_event_deferred':
      return 'brain';
    default:
      return 'architect';
  }
}
