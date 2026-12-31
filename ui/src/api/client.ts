// BlackBoard/ui/src/api/client.ts
// @ai-rules:
// 1. [Pattern]: All API calls go through fetchApi() wrapper -- consistent error handling via ApiError.
// 2. [Constraint]: closeEvent uses REST POST, not WebSocket -- ensures delivery even during WS reconnect.
// 3. [Pattern]: getEventReport fetches server-side markdown -- ConversationFeed falls back to client-side eventToMarkdown on failure.
// 4. [Pattern]: Module-level callback setters (setTokenGetter, setOnUnauthorized, setWSAuthFailureCallback)
//    are the auth callback home. Both AuthContext and WebSocketContext import FROM here -- no circular deps.
// 5. [Design]: 401 interceptor fires _onUnauthorized before throwing ApiError. The callback (wired from
//    AuthContext) gates on user.expired to avoid false logout during silent-renew race. REST routes currently
//    don't enforce per-route JWT -- 401 only comes from upstream proxies (OpenShift Route, Nginx).
// 6. [Pattern]: scrollKnowledge/scrollLessons/scrollMemories replace the old bare-array
//    getKnowledge/getLessons/getMemories -- the REST endpoints now return a cursor envelope
//    {items, next_cursor, has_more} (mirrors ReportSearchResponse/searchReports). Consume via
//    useInfiniteQuery hooks in useMemory.ts, never re-add a bare-array wrapper around these.
/**
 * Typed API client for Darwin Brain backend.
 */
import type {
  DecisionPayload,
  ActiveEvent,
  AgentRegistryEntry,
  AppConfig,
  ArchitectureEvent,
  ChatEventRequest,
  ChatEventResponse,
  EventDocument,
  FlowMetrics,
  FlowSnapshot,
  GraphResponse,
  HourlyTokenRollupResponse,
  KargoStageStatus,
  LlmTelemetryBreakdown,
  ObservationsResponse,
  ReportFull,
  ReportMeta,
  ReportSearchResponse,
  Service,
  TopologyResponse,
  TurnAttachment,
  WorkspaceScope,
} from './types';

// Base URL is proxied by Vite in development
const BASE_URL = '';

let _getToken: (() => string | null) | null = null;
let _getScopeHeaders: (() => Record<string, string>) | null = null;
let _onUnauthorized: (() => void) | null = null;
let _wsAuthFailureCallback: (() => void) | null = null;
let _onOnboardingRequired: (() => void) | null = null;

/** Set the token getter for authenticated API calls. Synced by AuthProvider and AuthGate. */
export function setTokenGetter(getter: () => string | null) {
  _getToken = getter;
}

/** Set the workspace scope header getter. Synced by WorkspaceScopeProvider. */
export function setScopeHeaderGetter(getter: (() => Record<string, string>) | null) {
  _getScopeHeaders = getter;
}

/** Set the 401 handler. Called by AuthProvider -- triggers logout on expired token. */
export function setOnUnauthorized(cb: (() => void) | null) {
  _onUnauthorized = cb;
}

/** Set the WS auth failure handler. Called by AuthProvider -- triggers logout on 4001 close. */
export function setWSAuthFailureCallback(cb: (() => void) | null) {
  _wsAuthFailureCallback = cb;
}

/** Get the WS auth failure handler. Called by WebSocketContext on close code 4001. */
export function getWSAuthFailureCallback() {
  return _wsAuthFailureCallback;
}

/** Register handler invoked when an API or WS frame reports onboarding_required. */
export function setOnOnboardingRequired(cb: (() => void) | null) {
  _onOnboardingRequired = cb;
}

/** Notify registered listener that the caller must complete onboarding. */
export function notifyOnboardingRequired() {
  _onOnboardingRequired?.();
}

function parseRetryAfter(header: string | null): number | undefined {
  if (!header) return undefined;
  const trimmed = header.trim();
  if (!trimmed) return undefined;
  if (/^\d+$/.test(trimmed)) {
    const secs = Number(trimmed);
    return Number.isFinite(secs) ? secs : undefined;
  }
  const dateMs = Date.parse(trimmed);
  if (!Number.isNaN(dateMs)) {
    return Math.max(0, Math.ceil((dateMs - Date.now()) / 1000));
  }
  return undefined;
}

/**
 * Custom API error with detailed context.
 */
export class ApiError extends Error {
  readonly status: number;
  readonly statusText: string;
  readonly endpoint: string;
  readonly detail?: string;
  readonly body?: Record<string, unknown>;
  readonly retryAfter?: number;

  constructor(
    status: number,
    statusText: string,
    endpoint: string,
    detail?: string,
    body?: Record<string, unknown>,
    retryAfter?: number
  ) {
    super(`API Error [${status}] ${endpoint}: ${detail || statusText}`);
    this.name = 'ApiError';
    this.status = status;
    this.statusText = statusText;
    this.endpoint = endpoint;
    this.detail = detail;
    this.body = body;
    this.retryAfter = retryAfter;
  }

  get isNotFound(): boolean {
    return this.status === 404;
  }

  get isServerError(): boolean {
    return this.status >= 500;
  }
}

/**
 * Generic fetch wrapper with error handling.
 */
export async function fetchApi<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const { headers: optHeaders, ...restOptions } = options;
  const authHeaders: Record<string, string> = {};
  const token = _getToken?.();
  if (token) {
    authHeaders['Authorization'] = `Bearer ${token}`;
  }
  const scopeHeaders = _getScopeHeaders?.() ?? {};
  const response = await fetch(`${BASE_URL}${endpoint}`, {
    ...restOptions,
    headers: {
      'Content-Type': 'application/json',
      ...authHeaders,
      ...scopeHeaders,
      ...optHeaders,
    },
  });

  if (!response.ok) {
    // Try to extract error detail and structured body from response
    let detail: string | undefined;
    let body: Record<string, unknown> | undefined;
    try {
      const errorBody = await response.json();
      if (errorBody && typeof errorBody === 'object' && !Array.isArray(errorBody)) {
        body = errorBody as Record<string, unknown>;
        const rawDetail = errorBody.detail ?? errorBody.message ?? errorBody.error;
        detail = typeof rawDetail === 'string' && rawDetail.trim() ? rawDetail : undefined;
      }
    } catch {
      // Response body is not JSON or empty
    }
    if (response.status === 401 && _onUnauthorized) {
      _onUnauthorized();
    }
    if (response.status === 403 && detail === 'onboarding_required') {
      notifyOnboardingRequired();
    }
    const retryAfter = parseRetryAfter(response.headers?.get?.('Retry-After') ?? null);
    throw new ApiError(response.status, response.statusText, endpoint, detail, body, retryAfter);
  }

  return response.json();
}

// =============================================================================
// Topology API
// =============================================================================

export async function getTopology(): Promise<TopologyResponse> {
  return fetchApi<TopologyResponse>('/topology/');
}

export async function getService(name: string): Promise<Service> {
  return fetchApi<Service>(`/topology/service/${encodeURIComponent(name)}`);
}

export async function getGraphData(): Promise<GraphResponse> {
  return fetchApi<GraphResponse>('/topology/graph');
}

// =============================================================================
// Queue API (event documents)
// =============================================================================

export async function getActiveEvents(): Promise<ActiveEvent[]> {
  return fetchApi<ActiveEvent[]>('/queue/active');
}

export async function getWaitingApprovalEvents(): Promise<ActiveEvent[]> {
  return fetchApi<ActiveEvent[]>('/queue/waiting_approval');
}

export async function getEventDocument(eventId: string): Promise<EventDocument> {
  return fetchApi<EventDocument>(`/queue/${encodeURIComponent(eventId)}`);
}

export async function approveEvent(eventId: string, expectedSha?: string): Promise<unknown> {
  return fetchApi<unknown>(`/queue/${encodeURIComponent(eventId)}/approve`, {
    method: 'POST',
    ...(expectedSha ? { body: JSON.stringify({ expected_sha: expectedSha }) } : {}),
  });
}

export async function rejectEvent(eventId: string, reason: string, image?: string): Promise<unknown> {
  return fetchApi<unknown>(`/queue/${encodeURIComponent(eventId)}/reject`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ reason, ...(image ? { image } : {}) }),
  });
}

export async function closeEvent(eventId: string, reason?: string): Promise<unknown> {
  return fetchApi<unknown>(`/queue/${encodeURIComponent(eventId)}/close`, {
    method: 'POST',
    body: JSON.stringify({ reason: reason || 'User force-closed the event.' }),
  });
}

export async function updateEventTitle(
  eventId: string,
  title: string
): Promise<{ id: string; title: string; title_source: string }> {
  return fetchApi<{ id: string; title: string; title_source: string }>(
    `/queue/${encodeURIComponent(eventId)}/title`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title }),
    }
  );
}

export async function enforceCasualDomain(eventId: string, reason?: string): Promise<unknown> {
  return fetchApi<unknown>(`/queue/${encodeURIComponent(eventId)}/enforce-casual`, {
    method: 'POST',
    body: JSON.stringify({ reason: reason || 'User enforced casual domain.' }),
  });
}

export async function getClosedEvents(limit?: number): Promise<ActiveEvent[]> {
  const params = limit ? `?limit=${limit}` : '';
  return fetchApi<ActiveEvent[]>(`/queue/closed/list${params}`);
}

export async function getEventReport(
  eventId: string
): Promise<{ markdown: string; event_id: string }> {
  return fetchApi<{ markdown: string; event_id: string }>(
    `/queue/${encodeURIComponent(eventId)}/report`
  );
}

// =============================================================================
// Events API
// =============================================================================

export async function getEvents(
  limit = 100,
  startTime?: number,
  endTime?: number,
  service?: string
): Promise<ArchitectureEvent[]> {
  const params = new URLSearchParams();
  params.append('limit', limit.toString());
  if (startTime !== undefined) params.append('start_time', startTime.toString());
  if (endTime !== undefined) params.append('end_time', endTime.toString());
  if (service !== undefined) params.append('service', service);
  
  return fetchApi<ArchitectureEvent[]>(`/events/?${params.toString()}`);
}

// =============================================================================
// Chat API (event-based)
// =============================================================================

export async function createChatEvent(
  message: string,
  service?: string,
  eventId?: string,
  options?: { image?: string; attachments?: TurnAttachment[] }
): Promise<ChatEventResponse> {
  const request: ChatEventRequest = {
    message,
    service,
    event_id: eventId,
    ...(options?.image ? { image: options.image } : {}),
    ...(options?.attachments?.length ? { attachments: options.attachments } : {}),
  };
  const curScope = _getScopeHeaders?.() ?? {};
  return fetchApi<ChatEventResponse>('/chat/', {
    method: 'POST',
    ...(curScope['X-Darwin-Scope'] === 'global' ? { headers: { 'X-Darwin-Scope': 'private' } } : {}),
    body: JSON.stringify(request),
  });
}

// =============================================================================
// Reports API (persisted event snapshots)
// =============================================================================

export async function getReports(
  limit = 50,
  offset = 0,
  service?: string,
): Promise<ReportMeta[]> {
  const params = new URLSearchParams();
  params.append('limit', limit.toString());
  params.append('offset', offset.toString());
  if (service) params.append('service', service);
  const res = await fetchApi<ReportSearchResponse>(`/reports/list?${params.toString()}`);
  return res.items;
}

export async function getReport(eventId: string): Promise<ReportFull> {
  return fetchApi<ReportFull>(`/reports/${encodeURIComponent(eventId)}`);
}

export interface ReportSearchParams {
  cursor?: string;
  limit?: number;
  start_time?: number;
  end_time?: number;
  service?: string;
  source?: string;
  domain?: string;
  severity?: string;
  q?: string;
}

export async function searchReports(params: ReportSearchParams = {}): Promise<import('./types').ReportSearchResponse> {
  const qs = new URLSearchParams();
  if (params.limit) qs.append('limit', params.limit.toString());
  if (params.cursor) qs.append('cursor', params.cursor);
  if (params.start_time !== undefined) qs.append('start_time', params.start_time.toString());
  if (params.end_time !== undefined) qs.append('end_time', params.end_time.toString());
  if (params.service) qs.append('service', params.service);
  if (params.source) qs.append('source', params.source);
  if (params.domain) qs.append('domain', params.domain);
  if (params.severity) qs.append('severity', params.severity);
  if (params.q) qs.append('q', params.q);
  return fetchApi(`/reports/search?${qs.toString()}`);
}

// =============================================================================
// Incidents API (Jira)
// =============================================================================

export interface Incident {
  date: string;
  platform: string;
  summary: string;
  description: string;
  status: string;
  priority: string;
  severity: string;
  labels: string[];
  components: string[];
  issue_key: string;
  issue_url: string;
  [key: string]: unknown;
}

export async function getIncidents(): Promise<Incident[]> {
  return fetchApi<Incident[]>('/incidents/list');
}

// =============================================================================
// Agent Registry API (connected sidecars)
// =============================================================================

export async function getAgents(): Promise<AgentRegistryEntry[]> {
  return fetchApi<AgentRegistryEntry[]>('/api/agents');
}

// =============================================================================
// Flow Observability API
// =============================================================================

export async function getFlowMetrics(): Promise<FlowMetrics> {
  return fetchApi<FlowMetrics>('/flow');
}

export async function getFlowHistory(rangeSeconds = 3600): Promise<FlowSnapshot[]> {
  return fetchApi<FlowSnapshot[]>(`/flow/history?range_seconds=${rangeSeconds}`);
}

export async function getLlmTelemetry(): Promise<LlmTelemetryBreakdown> {
  return fetchApi<LlmTelemetryBreakdown>('/telemetry/llm');
}

export async function getTokenRollup(hours = 168): Promise<HourlyTokenRollupResponse> {
  return fetchApi<HourlyTokenRollupResponse>(`/telemetry/tokens?hours=${hours}`);
}

// =============================================================================
// Kargo Stages API (polling fallback for WS-only kargo_stages_update)
// =============================================================================

export async function getKargoStages(): Promise<KargoStageStatus[]> {
  return fetchApi<KargoStageStatus[]>('/api/kargo/stages');
}

// =============================================================================
// Headhunter Queue API
// =============================================================================

export interface HeadhunterTodo {
  todo_id?: number | null;
  action: string;
  priority: number;
  mr_iid?: number;
  mr_title?: string;
  project_path: string;
  project_id?: number | string | null;
  author: string;
  pipeline_status?: string;
  check_status?: string;
  status?: string;
  created_at: string;
  target_url: string;
  // Cross-platform extensions (optional for backward compat)
  platform?: 'gitlab' | 'github';
  pr_number?: number;
  pr_title?: string;
  issue_number?: number;
  issue_title?: string;
  queue_position?: number | null;
}

export interface HeadhunterBreakerStatus {
  state: 'closed' | 'open' | 'half_open' | string;
  consecutive_failures: number;
  next_retry_at: number | null;
  last_error: string | null;
}

export interface HeadhunterPlatformStatus {
  enabled: boolean;
  pending_count: number;
  queued_count: number;
  last_poll_at: number | null;
  partial_error: string | null;
  breaker: HeadhunterBreakerStatus;
}

export interface HeadhunterStatusResponse {
  platforms: {
    gitlab: HeadhunterPlatformStatus;
    github: HeadhunterPlatformStatus;
    jira?: HeadhunterPlatformStatus;
    [key: string]: HeadhunterPlatformStatus | undefined;
  };
}

export interface HeadhunterItemActionPayload {
  platform: 'gitlab' | 'github';
  project_path?: string;
  project_id?: number | string;
  owner?: string;
  repo?: string;
  item_number: number;
  is_issue?: boolean;
}

export interface HeadhunterPollResponse {
  triggered: boolean;
  debounced: boolean;
}

export interface HeadhunterBreakerResetResponse {
  reset: boolean;
  debounced: boolean;
  platform: string;
  state?: string;
}

export interface HeadhunterItemActionResponse {
  status?: string;
  ok?: boolean;
  debounced?: boolean;
  action?: string;
  platform?: string;
  item_number?: number;
}

export async function getHeadhunterPending(): Promise<HeadhunterTodo[]> {
  return fetchApi<HeadhunterTodo[]>('/queue/headhunter/pending');
}

export async function getHeadhunterStatus(): Promise<HeadhunterStatusResponse> {
  return fetchApi<HeadhunterStatusResponse>('/queue/headhunter/status');
}

export async function triggerHeadhunterPoll(): Promise<HeadhunterPollResponse> {
  return fetchApi<HeadhunterPollResponse>('/queue/headhunter/poll', { method: 'POST' });
}

export async function resetHeadhunterBreaker(
  platform: 'gitlab' | 'github' | 'jira',
): Promise<HeadhunterBreakerResetResponse> {
  return fetchApi<HeadhunterBreakerResetResponse>(
    `/queue/headhunter/breaker/${encodeURIComponent(platform)}/reset`,
    { method: 'POST' },
  );
}

export async function headhunterItemAction(
  action: 'promote' | 'dismiss' | 'requeue',
  payload: HeadhunterItemActionPayload,
): Promise<HeadhunterItemActionResponse> {
  const { project_path, ...rest } = payload;
  const bodyPayload: Omit<HeadhunterItemActionPayload, 'project_path'> = { ...rest };
  if (bodyPayload.platform === 'github' && (!bodyPayload.owner || !bodyPayload.repo) && project_path) {
    const parts = project_path.split('/');
    if (parts.length === 2 && parts[0] && parts[1]) {
      bodyPayload.owner = bodyPayload.owner || parts[0];
      bodyPayload.repo = bodyPayload.repo || parts[1];
    }
  } else if (bodyPayload.platform === 'gitlab' && rest.project_id == null && project_path) {
    bodyPayload.project_id = rest.project_id ?? project_path;
  }
  return fetchApi<HeadhunterItemActionResponse>(
    `/queue/headhunter/items/${encodeURIComponent(action)}`,
    {
      method: 'POST',
      body: JSON.stringify(bodyPayload),
    },
  );
}

import type { AlignerPendingItem, JenkinsPendingItem } from './types';

export async function getAlignerPending(): Promise<AlignerPendingItem[]> {
  return fetchApi<AlignerPendingItem[]>('/queue/aligner/pending');
}

export async function getJenkinsPending(): Promise<JenkinsPendingItem[]> {
  return fetchApi<JenkinsPendingItem[]>('/queue/jenkins/pending');
}

// =============================================================================
// Jira Missions API
// =============================================================================

import type { JiraMission } from './types';

export interface JiraActionResponse {
  status: string;
  key: string;
  debounced?: boolean;
}

export async function getJiraMissions(): Promise<JiraMission[]> {
  return fetchApi<JiraMission[]>('/jira/missions');
}

export async function postJiraAction(
  key: string,
  action: 'approve' | 'reanalyze' | 'dismiss' | 'retry',
): Promise<JiraActionResponse> {
  return fetchApi<JiraActionResponse>(`/jira/missions/${encodeURIComponent(key)}/${action}`, { method: 'POST' });
}

// =============================================================================
// Configuration API (AI Transparency & Compliance)
// =============================================================================

export async function getConfig(): Promise<AppConfig> {
  return fetchApi<AppConfig>('/config');
}

// =============================================================================
// Feedback API (AI Transparency & Compliance)
// =============================================================================

export async function submitFeedback(
  eventId: string,
  turnNumber: number,
  rating: 'positive' | 'negative',
  comment?: string,
): Promise<{ status: string }> {
  return fetchApi<{ status: string }>('/feedback', {
    method: 'POST',
    body: JSON.stringify({
      event_id: eventId,
      turn_number: turnNumber,
      rating,
      comment: comment || '',
    }),
  });
}

// =============================================================================
// TimeKeeper API (scheduled tasks)
// =============================================================================

export interface ScheduleItem {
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

export interface ScheduleCreatePayload {
  name: string;
  schedule_type: 'one_shot' | 'recurring';
  cron?: string | null;
  fire_at?: number | null;
  repo_url?: string | null;
  mr_url?: string | null;
  service?: string | null;
  instructions: string;
  approval_mode?: 'autonomous' | 'notify_and_wait';
  on_failure?: 'notify' | 'close_event' | 'retry_once' | 'escalate_human';
  notify_emails?: string[];
}

export async function getSchedules(): Promise<ScheduleItem[]> {
  return fetchApi<ScheduleItem[]>('/api/timekeeper');
}

export async function getSchedule(id: string): Promise<ScheduleItem> {
  return fetchApi<ScheduleItem>(`/api/timekeeper/${id}`);
}

export async function createSchedule(payload: ScheduleCreatePayload): Promise<{ id: string; status: string }> {
  return fetchApi('/api/timekeeper', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateSchedule(id: string, payload: ScheduleCreatePayload): Promise<{ id: string; status: string }> {
  return fetchApi(`/api/timekeeper/${id}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export async function deleteSchedule(id: string): Promise<{ id: string; status: string }> {
  return fetchApi(`/api/timekeeper/${id}`, { method: 'DELETE' });
}

export async function toggleSchedule(id: string): Promise<{ id: string; enabled: boolean }> {
  return fetchApi(`/api/timekeeper/${id}/toggle`, { method: 'PATCH' });
}

export async function refineInstructions(payload: {
  raw_intent: string;
  repo_url?: string | null;
  mr_url?: string | null;
  service?: string | null;
}): Promise<{ refined: string; reasoning: string }> {
  return fetchApi('/api/timekeeper/refine', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

// =============================================================================
// Memory API (Deep Memory admin)
// =============================================================================

export interface MemoryPoint {
  id: string;
  payload: Record<string, unknown>;
}

export interface Lesson {
  id: string;
  payload: {
    lesson_id: string;
    title: string;
    pattern: string;
    anti_pattern: string;
    keywords: string[];
    event_references: string[];
    channel?: 'external' | 'experience';
    verification_count?: number;
    created_at: number;
  };
}

/** Cursor-scroll envelope for GET /queue/admin/memories. Mirrors ReportSearchResponse. */
export interface MemoryScrollResponse {
  items: MemoryPoint[];
  next_cursor: string | null;
  has_more: boolean;
}

/** Cursor-scroll envelope for GET /queue/admin/lessons. Mirrors ReportSearchResponse. */
export interface LessonScrollResponse {
  items: Lesson[];
  next_cursor: string | null;
  has_more: boolean;
}

export interface MemoryScrollParams {
  limit?: number;
  cursor?: string;
  service?: string;
  q?: string;
}

export async function scrollMemories(params: MemoryScrollParams = {}): Promise<MemoryScrollResponse> {
  const qs = new URLSearchParams();
  qs.append('limit', String(params.limit ?? 50));
  if (params.cursor) qs.append('cursor', params.cursor);
  if (params.service) qs.append('service', params.service);
  if (params.q) qs.append('q', params.q);
  return fetchApi<MemoryScrollResponse>(`/queue/admin/memories?${qs.toString()}`);
}

export async function getMemory(eventId: string): Promise<MemoryPoint> {
  return fetchApi<MemoryPoint>(`/queue/admin/memories/${encodeURIComponent(eventId)}`);
}

export async function correctMemory(payload: {
  event_id: string;
  corrected_root_cause: string;
  corrected_fix_action: string;
  correction_note?: string;
}): Promise<{ status: string; event_id: string }> {
  return fetchApi('/queue/admin/correct-memory', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export interface LessonScrollParams {
  limit?: number;
  cursor?: string;
  channel?: 'external' | 'experience';
  q?: string;
}

export async function scrollLessons(params: LessonScrollParams = {}): Promise<LessonScrollResponse> {
  const qs = new URLSearchParams();
  qs.append('limit', String(params.limit ?? 50));
  if (params.cursor) qs.append('cursor', params.cursor);
  if (params.channel) qs.append('channel', params.channel);
  if (params.q) qs.append('q', params.q);
  return fetchApi<LessonScrollResponse>(`/queue/admin/lessons?${qs.toString()}`);
}

export async function getLessonById(lessonId: string): Promise<Lesson> {
  return fetchApi<Lesson>(`/queue/admin/lessons/${encodeURIComponent(lessonId)}`);
}

export async function createLesson(payload: {
  title: string;
  pattern: string;
  anti_pattern?: string;
  keywords?: string[];
  event_references?: string[];
}): Promise<{ status: string; lesson_id: string }> {
  return fetchApi('/queue/admin/lessons', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function deleteLesson(lessonId: string): Promise<{ status: string }> {
  return fetchApi(`/queue/admin/lessons/${encodeURIComponent(lessonId)}`, {
    method: 'DELETE',
  });
}

export interface ExtractedLesson {
  title: string;
  pattern: string;
  anti_pattern?: string;
  keywords?: string[];
  event_references?: string[];
}

export interface ExtractedCorrection {
  event_id: string;
  current_root_cause?: string;
  corrected_root_cause: string;
  corrected_fix_action: string;
  correction_note?: string;
}

export interface ExtractionResult {
  lessons: ExtractedLesson[];
  corrections: ExtractedCorrection[];
}

export async function extractLessons(payload: {
  document: string;
  event_ids?: string[];
  context_notes?: string;
}): Promise<ExtractionResult> {
  return fetchApi<ExtractionResult>('/queue/admin/lessons/extract', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function applyLessons(payload: {
  lessons: ExtractedLesson[];
  corrections: ExtractedCorrection[];
}): Promise<{ stored_lessons: number; applied_corrections: number }> {
  return fetchApi('/queue/admin/lessons/apply', {
    method: 'POST',
    body: JSON.stringify({
      lessons: payload.lessons.map(l => ({
        title: l.title,
        pattern: l.pattern,
        anti_pattern: l.anti_pattern || '',
        keywords: l.keywords || [],
        event_references: l.event_references || [],
      })),
      corrections: payload.corrections.map(c => ({
        event_id: c.event_id,
        corrected_root_cause: c.corrected_root_cause,
        corrected_fix_action: c.corrected_fix_action,
        correction_note: c.correction_note || '',
      })),
    }),
  });
}

// =============================================================================
// Shifts (Nightwatcher)
// =============================================================================

import type { ShiftReportSummary, ShiftReportFull, ShiftCurrentStatus } from './types';

export async function getShiftsList(week: string): Promise<ShiftReportSummary[]> {
  return fetchApi<ShiftReportSummary[]>(`/shifts/list?week=${week}`);
}

export async function getShiftDetail(date: string, window: string): Promise<ShiftReportFull> {
  return fetchApi<ShiftReportFull>(`/shifts/${date}/${window}`);
}

export async function getCurrentShift(): Promise<ShiftCurrentStatus> {
  return fetchApi<ShiftCurrentStatus>('/shifts/current');
}

// -- Cortex (Cognitive Recall Graph) -----------------------------------------

import type { CognitiveGraphResponse, PulseBatch } from '../components/cortex/types';
import type { CognitiveTopologyResponse } from './types';

export async function getCognitiveGraph(): Promise<CognitiveGraphResponse> {
  return fetchApi<CognitiveGraphResponse>('/api/cognitive-graph');
}

export async function getCognitiveTopology(params?: { days?: number; includeEvents?: boolean; signal?: AbortSignal }): Promise<CognitiveTopologyResponse> {
  const qs = new URLSearchParams();
  if (params?.days !== undefined) qs.set('days', String(params.days));
  if (params?.includeEvents !== undefined) qs.set('include_events', String(params.includeEvents));
  const qsStr = qs.toString();
  return fetchApi<CognitiveTopologyResponse>(
    qsStr ? `/api/cognitive-graph/topology?${qsStr}` : '/api/cognitive-graph/topology',
    params?.signal ? { signal: params.signal } : {}
  );
}

export async function getRecentPulses(sinceSeconds: number): Promise<PulseBatch[]> {
  const since = (Date.now() / 1000 - sinceSeconds).toFixed(0);
  const resp = await fetchApi<{ batches: PulseBatch[]; count: number }>(`/api/pulses?since=${since}`);
  return resp.batches;
}

export async function getEventPulses(eventId: string): Promise<PulseBatch[]> {
  const resp = await fetchApi<{ batches: PulseBatch[]; count: number }>(`/api/pulses?event_id=${encodeURIComponent(eventId)}`);
  return resp.batches;
}

export async function getCortexActivity(eventId?: string): Promise<PulseBatch[]> {
  const params = eventId ? `?event_id=${encodeURIComponent(eventId)}` : '';
  const resp = await fetchApi<{ batches: PulseBatch[]; count: number }>(`/api/cortex/activity${params}`);
  return resp.batches;
}

// =============================================================================
// Observations API (FRIDAY numeric series -- global + per-event)
// =============================================================================

export async function getGlobalObservations(filters?: {
  name?: string;
  service?: string;
}): Promise<ObservationsResponse> {
  const params = new URLSearchParams();
  if (filters?.name) params.set('name', filters.name);
  if (filters?.service) params.set('service', filters.service);
  const qs = params.toString();
  return fetchApi<ObservationsResponse>(`/api/observations${qs ? `?${qs}` : ''}`);
}

export async function getEventObservations(eventId: string): Promise<ObservationsResponse> {
  return fetchApi<ObservationsResponse>(`/api/queue/${encodeURIComponent(eventId)}/observations`);
}

export async function deleteObservation(name: string) {
  return fetchApi<{ deleted: string }>(`/api/observations/manage/${encodeURIComponent(name)}`, { method: 'DELETE' });
}

export async function renameObservation(name: string, newName: string) {
  return fetchApi<{ renamed: string; new_name: string }>(`/api/observations/manage/${encodeURIComponent(name)}`, {
    method: 'PATCH',
    body: JSON.stringify({ new_name: newName }),
  });
}

export async function bulkDeleteObservations(names: string[]) {
  return fetchApi<{ deleted: number }>('/api/observations/manage/bulk-delete', {
    method: 'POST',
    body: JSON.stringify({ names }),
  });
}

export async function generateObservationsReport(seriesNames: string[], context = ''): Promise<Blob> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(_getScopeHeaders?.() ?? {}),
  };
  const token = _getToken?.();
  if (token) headers['Authorization'] = `Bearer ${token}`;
  const resp = await fetch('/api/observations/manage/report', {
    method: 'POST',
    headers,
    body: JSON.stringify({ series_names: seriesNames, context }),
  });
  if (!resp.ok) {
    if (resp.status === 403) {
      try {
        const errBody = await resp.json();
        if (errBody && typeof errBody === 'object' && !Array.isArray(errBody) && errBody.detail === 'onboarding_required') {
          notifyOnboardingRequired();
        }
      } catch {
        // Response body is not JSON or empty
      }
    }
    throw new Error(`Report generation failed: ${resp.status}`);
  }
  return resp.blob();
}

export async function exportObservations(format: 'csv' | 'json', names?: string[]) {
  const params = new URLSearchParams({ format });
  if (names?.length) params.set('names', names.join(','));
  return fetchApi<{ content: string | object; filename: string; format: string }>(
    `/api/observations/manage/export?${params}`,
  );
}

// =============================================================================
// JARVIS Memory API (handoff reports + proposals)
// =============================================================================

export interface HandoffReport {
  timestamp: number;
  report: string;
  events_tracked: string | null;
}

export interface EnhancementProposal {
  timestamp: number;
  event_id: string;
  title: string;
  description: string;
  severity: 'nice_to_have' | 'would_improve' | 'blocking';
  status: 'pending' | 'dismissed';
}

export async function getHandoffReports(): Promise<HandoffReport[]> {
  const resp = await fetchApi<{ reports: HandoffReport[]; count: number }>('/api/cortex/handoff-reports');
  return resp.reports;
}

export async function getProposals(): Promise<EnhancementProposal[]> {
  const resp = await fetchApi<{ proposals: EnhancementProposal[]; count: number }>('/api/cortex/proposals');
  return resp.proposals;
}

export async function dismissProposals(timestamps: number[]): Promise<void> {
  await fetchApi<{ dismissed: number }>('/api/cortex/proposals/dismiss', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ timestamps }),
  });
}

// =============================================================================
// Knowledge Facts API (darwin_knowledge)
// =============================================================================

import type { KnowledgePoint, KnowledgeScrollResponse } from './types';

export interface KnowledgeScrollParams {
  limit?: number;
  cursor?: string;
  scope?: import('./types').KnowledgeScope;
  service?: string;
  q?: string;
}

export async function scrollKnowledge(params: KnowledgeScrollParams = {}): Promise<KnowledgeScrollResponse> {
  const qs = new URLSearchParams();
  qs.append('limit', String(params.limit ?? 50));
  if (params.cursor) qs.append('cursor', params.cursor);
  if (params.scope) qs.append('scope', params.scope);
  if (params.service) qs.append('service', params.service);
  if (params.q) qs.append('q', params.q);
  return fetchApi<KnowledgeScrollResponse>(`/queue/admin/knowledge?${qs.toString()}`);
}

export async function getKnowledgeById(knowledgeId: string): Promise<KnowledgePoint> {
  return fetchApi<KnowledgePoint>(`/queue/admin/knowledge/${encodeURIComponent(knowledgeId)}`);
}

export async function createKnowledge(payload: {
  topic: string;
  fact: string;
  scope: import('./types').KnowledgeScope;
  source: string;
  confidence?: number;
  valid_until?: number | null;
}): Promise<{ status: string; knowledge_id: string }> {
  return fetchApi('/queue/admin/knowledge', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateKnowledge(
  knowledgeId: string,
  payload: { fact?: string; source?: string; confidence?: number; valid_until?: number | null },
): Promise<{ status: string; knowledge_id: string }> {
  return fetchApi(`/queue/admin/knowledge/${encodeURIComponent(knowledgeId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export async function deleteKnowledge(knowledgeId: string): Promise<{ status: string }> {
  return fetchApi(`/queue/admin/knowledge/${encodeURIComponent(knowledgeId)}`, {
    method: 'DELETE',
  });
}

// =============================================================================
// Field Notes Notebook API
// =============================================================================

import type { NotebookResponse } from './types';

export async function getNotebook(): Promise<NotebookResponse> {
  return fetchApi<NotebookResponse>('/api/notebook');
}

export async function updateNote(
  noteId: string,
  body: { content?: string; category?: string },
): Promise<void> {
  await fetchApi<{ status: string }>(`/api/notebook/${encodeURIComponent(noteId)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

export async function deleteNote(noteId: string): Promise<void> {
  await fetchApi<{ status: string }>(`/api/notebook/${encodeURIComponent(noteId)}`, {
    method: 'DELETE',
  });
}

import { nonEmptyStr } from '../utils/eventFormat';
export { nonEmptyStr };

export function dispatchOpsError(err: unknown, eventId?: string): void {
  if (typeof window === 'undefined') return;
  if (err instanceof ApiError && err.status === 403 && err.detail === 'onboarding_required') {
    notifyOnboardingRequired();
    return;
  }
  const status = err instanceof ApiError ? err.status : undefined;
  const body = err instanceof ApiError ? err.body : undefined;
  const code = nonEmptyStr(body?.code);
  let kind: import('./types').ApprovalErrorKind;
  if (status === 503) {
    kind = 'iam_unavailable';
  } else if (status === 409) {
    kind = code === 'sha_drift' || code === 'sha_unresolvable' ? code : 'closed';
  } else {
    kind = 'auth_rejected';
  }
  const liveSha = nonEmptyStr(body?.live_sha);
  const approvalRequestedSha = nonEmptyStr(body?.approval_requested_sha);
  const optionId = nonEmptyStr(body?.option_id);
  const approvalId = nonEmptyStr(body?.approval_id);
  const message = err instanceof ApiError
    ? (err.detail || nonEmptyStr(body?.detail) || err.message)
    : (err instanceof Error ? err.message : 'Operation failed');
  window.dispatchEvent(new CustomEvent('darwin:opsError', {
    detail: {
      eventId,
      kind,
      message,
      ...(liveSha ? { liveSha } : {}),
      ...(approvalRequestedSha ? { approvalRequestedSha } : {}),
      ...(optionId ? { optionId } : {}),
      ...(approvalId ? { approvalId } : {}),
    },
  }));
}

export async function submitApprovalDecision(eventId: string, payload: DecisionPayload): Promise<unknown> {
  return fetchApi<unknown>(`/queue/${encodeURIComponent(eventId)}/decision`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}
