<!-- @ai-rules:
1. [Constraint]: Every route in src/routes/*.py must be listed here. Check routes/__init__.py for the full set.
2. [Pattern]: Group endpoints by router file. Include request/response examples for POST endpoints.
3. [Gotcha]: /reports/ serves the SPA (not JSON). /reports/list and /reports/search return JSON.
4. [Constraint]: No internal hostnames or credentials. Open-source hygiene.
-->
# API Reference

All endpoints are served by the FastAPI Brain server on port 8000.

## Health and Info

```text
GET /health              # {"status": "brain_online"}
GET /health/archive      # Unauthenticated (EXEMPT_ROUTES) zero-I/O cached archive PG pool state, collected_at, cached worker status, and 5 archive gauges
GET /info                # API information and available endpoints
GET /api/agents          # Connected agents (AgentRegistry visibility)
```

* `GET /health/archive`: Unauthenticated (`EXEMPT_ROUTES`), zero-I/O diagnostic endpoint returning cached archive PG pool state (`read_enabled`, `worker_external`, `breaker_state`, sanitized class-only `last_error`), `collected_at` (last successful `FlowCollector` Redis health poll timestamp or `null`), cached `worker` status (from `FlowCollector.redis_health` polling `darwin:archive:worker_status`), and `gauges` (`archive_queue`, `archive_inflight`, `archive_pending`, `archive_dead`, `archive_deep_retry`).

## WebSocket

```text
WS /ws                   # Dashboard/BFF bidirectional WebSocket
                         # Receives: turn, progress, event_created, event_closed,
                         #           attachment, phase_updated
                         # Sends: chat, approve, reject, user_message

WS /agent/ws             # Agent WebSocket (reverse mode): sidecars connect here
                         # See architecture.md for the full message protocol
```

## Chat

```json
POST /chat/
{"message": "Scale darwin-store to 3 replicas", "service": "darwin-store"}

// Response:
{"event_id": "evt-abc123", "status": "created"}
// Brain processes asynchronously -- track via WebSocket or GET /queue/{event_id}
```

## Conversation Queue

```text
GET  /queue/active                    # List active events with metadata (includes pending_approval, approval_requested_sha, approved_mr_id, approved_mr_sha)
GET  /queue/active/sidecar            # Internal D8 sidecar active-events list (unauthenticated headerless callback; RBAC if auth headers supplied)
GET  /queue/waiting_approval           # Events parked for human approval (all sources; includes pending_approval, approval_requested_sha, approved_mr_id, approved_mr_sha)
GET  /queue/{event_id}                # Full event document with conversation (includes approved_category, pending_approval)
GET  /queue/{event_id}/approval       # Sidecar approval stamp ({approved, approved_by, approved_mr_id, approved_mr_sha, approval_requested_sha, approval_category, sha_drifted, event_id, status})
GET  /queue/{event_id}/turns          # Paginated conversation turns (optional ?role=, ?since=)
GET   /queue/{event_id}/report        # Generated markdown report for an event
PATCH /queue/{event_id}/title         # Rename chat/slack event (creator, stateless approvers/admins, or IAM platform admins)
POST  /queue/{event_id}/approve       # Approve a pending plan (optional {"expected_sha": "..."}; 409 sha_drift/sha_unresolvable/stale_approval)
POST /queue/{event_id}/decision       # Submit structured multi-option decision or write-in (409 sha_drift/sha_unresolvable/stale_approval)
POST /queue/{event_id}/reject         # Reject a pending plan with reason
POST /queue/{event_id}/close          # User-initiated force close
POST /queue/{event_id}/plan-step      # Agent plan step status update
GET  /queue/closed/list               # Recently closed events
GET  /queue/headhunter/pending        # Pure-Redis pending/active/waiting_approval Headhunter items (list[dict])
GET  /queue/headhunter/status         # Per-platform enabled, counts, last_poll_at, redacted errors, circuit breakers
POST /queue/headhunter/poll           # Operator-gated global 10s-debounced poll wake-up (5s lock -> 409 if busy)
POST /queue/headhunter/breaker/{platform}/reset  # Operator-gated per-platform breaker reset (gitlab|github; 5s lock -> 409)
POST /queue/headhunter/items/{action} # Operator-gated item action (promote -> 202, dismiss/requeue -> 200; 5s lock -> 409)
```

* `PATCH /queue/{event_id}/title` permits renaming `chat` and `slack` events by the event creator, IAM platform admins (`is_platform_admin=true`), or stateless approvers/admins (`APPROVER_GROUPS` / `OBS_ADMIN_GROUPS`) when IAM is disabled or degraded (`iam_degraded=true`). `PATCH`/`DELETE /api/notebook/{id}` and `POST /api/cortex/proposals/dismiss` require `is_platform_admin` (`OBS_ADMIN_GROUPS` break-glass on PG16 outage).
* **Workspace Scope Filtering (`X-Darwin-Scope` / `X-Darwin-Team`):** When `IAM_ENABLED=true` and auth is enabled, tenant-scoped list/read routes accept `X-Darwin-Scope` (`private` | `team` | `global`) and `X-Darwin-Team` (`<team-slug>`) headers (or `?scope=` / `?team_id=` query equivalents). Non-admins selecting `global` view **`Global Fleet (Read-Only)`** (`global`-scoped items only; mutations on `global` items fail `403 Forbidden`), whereas `is_platform_admin` callers view **`Global (All)`** across all workspaces and may mutate any scope (**G-2**).
* **Single-Item Error Ordering (`G-5`) & `GET /queue/active`:** Single-item reads and mutations (`/queue/{event_id}*`, `/events/{id}/*`, `/reports/{event_id}`, `/api/journal/{service_name}`) return `404 Not Found` when the target item is missing **before** evaluating `403 Forbidden`, preserving standard REST `404`-vs-`403` semantics. `GET /queue/active` stays exempt from `403 onboarding_required`: valid Release Console `X-BFF-Token`-only reachability probes (with empty `X-Forwarded-Email`) return `200 []`, while authenticated callers receive active events filtered by `can_view_tenant_item` and active scope selection; sidecar MCP tools use `GET /queue/active/sidecar` (`D8`).

### Headhunter Queue & Operator Controls

* `GET /queue/headhunter/pending` reads exclusively from Redis (`darwin:headhunter:snapshot:{platform}` plus active/`waiting_approval` Blackboard Headhunter events) with zero live VCS HTTP calls per UI poll, preserving `list[dict]` rows with additive `check_status`, `pipeline_status`, `queue_position`, and `status` fields.
* `GET /queue/headhunter/status` returns `{platforms: {gitlab: {...}, github: {...}}}` with per-platform `enabled`, `pending_count`, `queued_count`, `last_poll_at`, PII-redacted `partial_error` (`<= 200` chars), and `breaker: {state, consecutive_failures, next_retry_at, last_error}`.
* Operator endpoints (`POST /queue/headhunter/poll`, `POST /queue/headhunter/breaker/{platform}/reset`, `POST /queue/headhunter/items/{promote,dismiss,requeue}`) require RBAC authorization (`is_platform_admin` or bound team `maintainer` under active IAM; `OBS_ADMIN_GROUPS` ∪ `APPROVER_GROUPS` when IAM is disabled; `OBS_ADMIN_GROUPS`-only break-glass when IAM is degraded `iam_degraded=true` — `APPROVER_GROUPS` receives `503 iam_unavailable`; fail-closed `401`/`403`) and acquire `hh._poll_lock` with a 5s timeout (all three return `409 Conflict` with `Retry-After: 5` if busy; `/items/{action}` also returns `409` on concurrent Redis `WatchError`).
* **Debounce & Error Semantics:** `/poll` uses a **global** 10s debounce; `/breaker/{platform}/reset` uses a **per-platform** 10s cooldown; `/items/{action}` uses a **per-`(action, platform, item_number)`** 10s cooldown. Common errors: `404` (item missing from active snapshot on `/items/{action}`), `409` (`_poll_lock` busy with `Retry-After: 5` on `/poll`, `/breaker/{platform}/reset`, and `/items/{action}`, or concurrent queue mutation on `/items/{action}`), `422` (invalid `platform`/`action` or request payload), `502` (upstream VCS/gateway error), `503` (Brain/Headhunter/Blackboard unavailable).

```json
POST /queue/headhunter/poll
// Response (202 Accepted; 409 Conflict Retry-After: 5 if poll lock busy):
{"triggered": true, "debounced": false}
// Debounced within 10s global window (202 Accepted):
{"triggered": false, "debounced": true}

POST /queue/headhunter/breaker/gitlab/reset
// Response (200 OK; 409 Conflict Retry-After: 5 if poll lock busy):
{"reset": true, "debounced": false, "platform": "gitlab", "state": "closed"}
// Debounced within 10s per-platform cooldown (202 Accepted):
{"reset": false, "debounced": true, "platform": "gitlab"}
```

* `POST /queue/headhunter/items/{action}` validates the target item against the active Headhunter queue/pending snapshot before acting (`extra="forbid"`):

```json
// GitLab payload:
POST /queue/headhunter/items/promote
{"platform": "gitlab", "project_id": 42, "item_number": 17, "is_issue": false}

// GitHub payload:
POST /queue/headhunter/items/requeue
{"platform": "github", "owner": "org", "repo": "repo", "item_number": 77, "is_issue": false}

// Response (202 Accepted for promote; 200 OK for dismiss -> "dismissed" / requeue -> "requeued"; 409 Conflict Retry-After: 5 if poll lock busy):
{"status": "accepted", "action": "promote", "platform": "gitlab", "item_number": 17}

// Debounced within 10s per-(action, platform, item_number) cooldown (202 for promote; 200 for dismiss/requeue):
{"ok": false, "debounced": true, "action": "promote", "platform": "gitlab"}
```

### Admin Endpoints

Memory/lesson/knowledge list endpoints use cursor-based scroll pagination (see [Knowledge Admin](#knowledge-admin) for the shared envelope shape). Mutating `/queue/admin/*` routes require Platform Admin (`OBS_ADMIN_GROUPS` or IAM `is_platform_admin`); `GET /queue/admin/*` routes require authentication when auth is enabled.

### IAM & Identity Endpoints (`src/routes/iam_*.py`)

All `27` IAM & identity routes use `SafeBaseModel` (`ConfigDict(extra="forbid")` -> `422 Unprocessable Entity` on unknown JSON keys). `github_username` and `gitlab_username` are **self-asserted profile metadata** (never used for authorization or RBAC). `default_scope` applies when workspace scoping is active (`'global'` is reserved for `is_platform_admin`).

```text
GET    /auth/me                                   # BFF/UI alias for GET /api/iam/me (exempt)
GET    /api/iam/me                                # Resolved PrincipalContext + profile + enforce_onboarding (exempt)
GET    /api/iam/me/requests                       # Caller's pending join & assistance requests (exempt; 401/503)
POST   /api/iam/onboarding                        # Complete onboarding + optional team/assistance requests (exempt; 401/503)
PATCH  /api/iam/me/preferences                    # Update profile preferences (always requires onboarding + ack -> 403 onboarding_required)
GET    /api/iam/health                            # PG pool, L1 cache & OCP group sync diagnostics (admin / break-glass; exempt)
GET    /api/iam/audit                             # Recent IAM audit log entries (Platform Admin)
GET    /api/iam/inbox                             # Pending join & assistance requests (Admin)
GET    /api/iam/inbox/count                       # Pending inbox badge count (0 when IAM disabled; exempt)
POST   /api/iam/join-requests                     # Submit team join request (409 on pending duplicate or >=10 cap)
POST   /api/iam/join-requests/{id}/decision       # Approve/reject join request (Admin; 400 on already_decided or invalid role)
POST   /api/iam/assistance-request                # Submit onboarding assistance request (409 on pending duplicate)
POST   /api/iam/assistance-requests/{id}/resolve  # Resolve assistance request (Platform Admin; 400 on already_decided or role=team_admin)
GET    /api/iam/teams                             # List teams (idp_groups redacted unless platform_admin or team_admin of that team; exempt)
POST   /api/iam/teams                             # Create team (Platform Admin; optional slack_channel_id, 409 on duplicate)
PATCH  /api/iam/teams/{slug}                      # Update team description/slack_channel_id (team_admin of {slug}) or name/idp_groups (Platform Admin)
DELETE /api/iam/teams/{slug}                      # Delete team (Platform Admin)
GET    /api/iam/teams/{slug}/members              # List team memberships (Admin)
PUT    /api/iam/teams/{slug}/members/{email}      # Upsert member role (409 idp_managed on viewer for IdP rows)
DELETE /api/iam/teams/{slug}/members/{email}      # Remove manual membership (409 idp_managed on IdP rows)
GET    /api/iam/bindings                          # List team resource bindings
POST   /api/iam/bindings                          # Create unique resource binding (Platform Admin; 409 on collision)
PATCH  /api/iam/bindings/{id}                     # Reassign binding team (Platform Admin)
DELETE /api/iam/bindings/{id}                     # Delete binding (Platform Admin)
GET    /api/iam/users                             # List IAM users (Platform Admin)
PATCH  /api/iam/users/{email}/platform-admin      # Toggle manual platform-admin grant (Platform Admin)
POST   /api/iam/users/{email}/bust-cache          # Invalidate user L1 authz cache (Platform Admin)
```

```json
POST /api/iam/onboarding
{
  "display_name": "Ada Lovelace",
  "github_username": "@Ada-GH",
  "gitlab_username": "@_ada.gl_1",
  "default_view": "workspace",
  "default_scope": "private",
  "join_team_slugs": ["cnv-qe"],
  "request_assistance": false,
  "assistance_message": "",
  "ai_governance_ack": true
}

// Response (200 OK):
{
  "user": { "email": "ada@redhat.com", "display_name": "Ada Lovelace", "default_view": "workspace", "default_scope": "private" },
  "created_join_requests": [{ "id": "jr-1", "team_slug": "cnv-qe", "requested_role": "member", "status": "pending" }],
  "created_assistance_request": null
}

PATCH /api/iam/me/preferences
{
  "display_name": "Ada L.",
  "github_username": "",
  "default_view": "ops"
}

// Response (200 OK; "" clears VCS handles to null whereas omitted/null leaves them unchanged; 403 {"detail": "onboarding_required"} if not onboarded & acked):
{
  "user": { "email": "ada@redhat.com", "display_name": "Ada L.", "github_username": null, "default_view": "ops" }
}
```

* **Onboarding Enforcement & Error Semantics (`IAM_ENFORCE_ONBOARDING=true`)**:
  * `EXEMPT_ROUTES`: probes/config/proxy/SPA (`/health`, `/health/archive`, `/info`, `/config`, `/skills/version`, `/dex/*`, `WS /ws`, `GET /{path:path}`), `12` M2M sidecar/automated routes (incl. `GET /queue/active`, `/events/{id}/document`, `/queue/{id}/turns`, `/queue/{id}/approval`, `POST /queue/{id}/plan-step`, `WS /agent/ws`), `7` IAM wizard/admin-probe routes (`/auth/me`, `/api/iam/me`, `/api/iam/teams`, `/api/iam/me/requests`, `POST /api/iam/onboarding`, `/api/iam/inbox/count`, `/api/iam/health`), and PR 3-deferred Ops GETs.
  * `ALWAYS_ONBOARDED_ROUTES`: `PATCH /api/iam/me/preferences` requires both `onboarding_completed_at` and `ai_governance_ack_at` (`403 onboarding_required`) even when `IAM_ENFORCE_ONBOARDING=false`.
  * `GATED_ROUTES`: all user/admin mutations (`POST /chat/`, `POST /feedback` which returns `401` for anonymous callers when auth is enabled, `POST /jira/missions/{key}/*`, `POST /api/observations/manage/report`, `/api/timekeeper*`, `/api/notebook/*`, `/queue/{id}/{title,approve,reject,decision,close,enforce-casual}`, `/queue/admin/*`, `/queue/headhunter/*`, and authenticated `/shifts/*`, `/api/knowledge-graph/*`, `GET /queue/admin/*`) return `403 {"detail": "onboarding_required"}` until onboarded (or `503 iam_unavailable` when PG16 is down without stateless break-glass).
  * REST `POST /api/iam/join-requests/{id}/decision` and `POST /api/iam/assistance-requests/{id}/resolve` restrict roles to `JOIN_ROLES` (`viewer` | `member` | `maintainer`, rejecting `team_admin` with `400`) and return `400 Bad Request` on `already_decided`.
  * **Team Slack Channel Binding (`PATCH /api/iam/teams/{slug}` & `POST /api/iam/teams`)**: `team_admin` callers of `{slug}` may update `description` and `slack_channel_id` (changing `name` or `idp_groups` remains `platform_admin`-only -> `403`). Setting `slack_channel_id` validates `^C[A-Z0-9]{4,31}$`, rejects the default `#darwin-infra` (`SLACK_INFRA_CHANNEL`) with `400`, runs a `2.0s`-bounded Slack `conversations_info` `is_member` check (`400` if not a member, `503` if the Slack client is unavailable or times out for non-platform-admins), and enforces `409 Conflict` uniqueness (`uq_teams_slack_channel_id`).

```text
POST /queue/admin/rebuild-deep-memory # Re-index deep memory from closed events
GET  /queue/admin/memories            # Scroll archived event memories
     ?limit=50&cursor=&service=&q=    # cursor from prior page's next_cursor; q is post-fetch substring match on symptom/service (current page only)
POST /queue/admin/correct-memory      # Correct a memory entry
GET  /queue/admin/lessons             # Scroll lessons learned
     ?limit=50&cursor=&channel=&q=    # channel/q are post-fetch filters (current page only, no Qdrant index)
POST /queue/admin/lessons             # Create a lesson
GET  /queue/admin/lessons/{id}        # Get a single lesson by ID
PATCH /queue/admin/lessons/{id}/demote  # Demote a lesson (reduce priority)
PATCH /queue/admin/lessons/{id}/verify  # Mark a lesson as verified
DELETE /queue/admin/lessons/{id}      # Delete a lesson
POST /queue/admin/lessons/extract     # LLM-powered lesson extraction
POST /queue/admin/lessons/apply       # Apply a lesson to an event
GET  /queue/admin/memories/{event_id} # Single memory entry by event ID
```

## Event History (Reports)

Persisted event reports with 90-day TTL. The Reports UI is a React SPA served at `/reports`.

```text
GET  /reports/list                    # All persisted report metadata (paginated)
     ?limit=50&offset=0               # offset is ignored when cursor is provided
     ?cursor={score}:{event_id}       # Keyset pagination cursor (400 if malformed)
     ?service=darwin-store
     -> {"items": [...], "next_cursor": "{score}:{event_id}|null", "has_more": bool}

GET  /reports/search                  # Compound cursor pagination with facet filters
     ?cursor={score}:{event_id}       # Keyset pagination cursor (400 if malformed)
     ?limit=50
     ?start_time=1714000000           # Unix epoch (ZSET indexed_at)
     ?end_time=1714100000
     ?service=darwin-store
     ?source=aligner
     ?domain=complicated
     ?severity=warning
     ?q=OOMKilled                     # Substring search on event_id, service, reason
     -> {"items": [...], "next_cursor": "{score}:{event_id}|null", "has_more": bool}

GET  /reports/{event_id}              # Full markdown report content
```

## TimeKeeper (Scheduled Tasks)

All mutating endpoints require Dex authentication.

```text
POST   /api/timekeeper                # Create schedule (auth required)
GET    /api/timekeeper                # List all schedules
GET    /api/timekeeper/{id}           # Get one schedule
PUT    /api/timekeeper/{id}           # Update schedule (owner only)
DELETE /api/timekeeper/{id}           # Delete schedule (owner only)
PATCH  /api/timekeeper/{id}/toggle    # Enable/disable (owner only)
POST   /api/timekeeper/refine         # LLM instruction refinement (auth required)
```

## Shifts (Nightwatcher)

```text
GET /shifts/list                      # All shift reports (paginated)
GET /shifts/{date}/{window}           # Single shift report (date=YYYY-MM-DD, window=morning|evening)
GET /shifts/current                   # Current or most recent shift report
```

## Feedback

```json
POST /feedback
{"event_id": "evt-abc123", "turn_number": 5, "rating": "positive", "comment": "Accurate fix"}
```

Ratings stored in Qdrant for quality tracking.

## Incidents

```text
GET /incidents/list                   # Jira incidents (via JiraIncidentAdapter)
```

## Topology and Metrics

```text
GET /topology/                        # JSON topology
GET /topology/services                # Service list with metadata
GET /topology/service/{service_name}  # Single service detail
GET /topology/graph                   # Cytoscape.js graph data
GET /topology/mermaid                 # Mermaid diagram
GET /metrics/{service}                # Current metrics
GET /metrics/{service}/history        # Historical metrics for a service
GET /metrics/chart                    # Time-series chart data
```

## Jira Missions (Headhunter Jira)

Exposes Jira issues tracked by Headhunter (`source="headhunter"`, `subject_type="jira"`) for the Operations Center UI. Returns `[]` when the Jira snapshot is absent or malformed.

```text
GET  /jira/missions                   # Pure-Redis read (0 Jira HTTP calls)
POST /jira/missions/{key}/approve     # Assign bot (if needed) + transition Planning -> To Do
POST /jira/missions/{key}/reanalyze   # Zero-comment Redis reanalyze_requested + op_nonce + wake
POST /jira/missions/{key}/dismiss     # Remove label in Jira, clear state, 1800s tombstone, evict snapshot
POST /jira/missions/{key}/retry       # Align bot assignee + To Do, preserve analysis, clear tombstones, wake
```

### `GET /jira/missions`

Zero outbound Jira HTTP calls. Reads `darwin:headhunter:snapshot:jira`, applies tenant filtering (`filter_bound_records_for_request`) **before** batch-reading `darwin:headhunter:jira:{key}` states or joining live/cold events (`asyncio.Semaphore(16)`). `stalled` Redis states short-circuit with zero cold-archive calls; `UNAVAILABLE` archive lookups hold `executing` (`event_status: null`).

Each item returns:

- `key`, `project_key`, `summary`, `status`, `priority`, `labels`, `mission_label`, `issue_url`, `analysis`, `updated_at`
- `phase`: one of 7 semantic phases — `pending_analysis`, `reanalyze_requested`, `analyzed`, `queued_wip`, `waiting_approval`, `executing`, `stalled`
- `event_id`, `event_status`, `close_reason`, `wip_blocked`

### `POST /jira/missions/{key}/{approve,reanalyze,dismiss,retry}`

Shared auth/guards (`src/routes/headhunter_operator_helpers.py` + `src/routes/jira.py`):

- **Auth & onboarding:** When onboarding is enforced (`IAM_ENFORCE_ONBOARDING=true`), `assert_onboarded` runs before RBAC or key validation (`400`). Degraded IAM break-glass is restricted strictly to `OBS_ADMIN_GROUPS` (`APPROVER_GROUPS` receive `503 iam_unavailable` during `iam_degraded`). IAM `maintainer` role is checked via `check_bound_item_mutate_or_403` when IAM is active; stateless `APPROVER_GROUPS`/`OBS_ADMIN_GROUPS` apply when IAM is disabled.
- **Live ownership & status gate:** Every mutation fetches live `GET /rest/api/3/issue/{key}?fields=labels,status,assignee` (with `validate_jira_base_url()`, `resolve_ca_bundle()`, `follow_redirects=False`). Missing `HEADHUNTER_JIRA_LABEL` returns `404`. `approve` and `reanalyze` require live `Planning` status (`reanalyze` also checks bot assignee); `retry` requires live `To Do`, `In Progress`, or `phase == "stalled"`.
- **Conflict, lock & debounce responses:**
  - `202 Accepted` (`{"status": "debounced", "key": key, "debounced": true}`): bounded per-`(action, key)` 10s debounce (TTL-pruned, LRU max 1024 entries).
  - `409 Conflict` with `Retry-After: 5`: `_poll_lock` busy beyond 5s.
  - `409 Conflict` flat JSON: `{"detail": "active_event_in_progress", "event_id": "..."}`, `{"detail": "invalid_mission_status", "current_status": "...", "expected": "..."}`, `{"detail": "mission_dismissed"}` (pre-HTTP CAS miss caused by an active dismissed tombstone on `approve`/`reanalyze`/`dismiss`), or `{"detail": "mission_state_changed"}` (plus `invalid_mission_assignee` on `reanalyze`).
  - `502 Bad Gateway`: redacted generic `"Upstream Jira request failed"` on Jira `401`/`403`/`5xx`/transport errors (upstream body is never echoed).
  - `503 Service Unavailable`: Jira mission polling disabled (`HEADHUNTER_JIRA_ENABLED=false`), missing Jira config/bot account ID, or unavailable Blackboard state.
- **Action semantics:** `approve` and `retry` execute `PUT /assignee` (handling `204 No Content`) **before** transitioning to `To Do` (requiring `HEADHUNTER_JIRA_BOT_ACCOUNT_ID`, else `503`). `reanalyze` posts **zero** Jira self-comments (stamps `phase="reanalyze_requested"` + `op_nonce` preserving prior `analysis`/`last_comment_id` and wakes the poller). `dismiss` removes the mission label, clears Redis state, sets an 1800s (30 min) tombstone, and evicts from the Headhunter snapshot. `retry` aligns assignee + `To Do`, keeps cached `analysis`/`last_comment_id` (clearing `event_id`/`close_reason`/`stalled_at`/retry counters), clears both Redis and in-memory tombstones, and wakes the poller.

### Headhunter Status, Breaker Reset & Flow Fields

```text
GET  /queue/headhunter/status                      # Includes platforms.jira {enabled, pending_count, queued_count, last_poll_at, partial_error, breaker}
POST /queue/headhunter/breaker/jira/reset          # Reset Jira circuit breaker to closed (10s debounced) and wake poll
GET  /flow                                         # Includes headhunter_jira_pending and headhunter_jira_breaker
```

## Cortex / Cognitive Graph

Read-only endpoints for the Cortex UI and JARVIS memory views. Return HTTP 503 when PulseTracker or Archivist is unavailable.

```text
GET /api/cognitive-graph              # Qdrant neurons (lessons + memories) with Redis heat counters
GET /api/cognitive-graph/topology     # Unified Cortex topology (KG + Qdrant neurons + heat); ?days=30 (1..365), ?include_events=true; auth-checked (require_authenticated_if_enabled) & tenant-scrubbed
GET /api/pulses                       # Pulse log history (?event_id=, ?since=, ?limit=)
GET /api/cortex/status                # Live adapter status (UI hydration on mount)
GET /api/cortex/activity              # Recent Cortex activity stream
GET /api/cortex/shadow                # Shadow-mode intervention log (when SYSTEM2_SHADOW=true)
GET /api/cortex/shadow/{event_id}     # Shadow interventions for a single event
GET /api/cortex/handoff-reports       # Session handoff reports from Redis
GET /api/cortex/proposals             # Cortex proposals awaiting Brain action
POST /api/cortex/proposals/dismiss    # Dismiss proposals by timestamps {timestamps: [...]}
```

## Flow Observability

```text
GET /flow                             # Queue depth, active events, automated WIP (excludes chat, slack, jarvis), wip_by_team, agent utilization, token totals, per-pool TPM metrics (vertex_gemini, vertex_claude, enmaas, peak_pool_utilization_pct)
GET /flow/history                     # FlowSnapshot time-series (60s intervals, Redis sorted set; includes automated WIP and per-pool TPM metrics)
GET /flow/redis                       # Cached zero-I/O Redis and archive health telemetry from FlowCollector (require_tenant_read)
GET /flow/{event_id}                  # Value stream breakdown (queue_wait, routing, execution, total_lead_time)
```

## Configuration

```text
GET /config                           # Public UI config (auth settings, nightwatcher status, contact info)
```

## Events

```text
GET /events/                          # Architecture event timeline
GET /events/{id}/document             # Full event document (used by ephemeral agents)
```

## Journal

```text
GET /api/journal                      # Read-only ops journal (all services)
GET /api/journal/{service_name}       # Ops journal filtered by service
```

## Kargo

```text
GET /api/kargo/stages                 # Kargo stage status (from KargoObserver)
```

## Field Notes Notebook

CRUD for FRIDAY's qualitative knowledge capture. Mutations require Dex auth.

```text
GET    /api/notebook                  # All field notes sorted by timestamp
PATCH  /api/notebook/{note_id}        # Update note content/category (auth required)
DELETE /api/notebook/{note_id}        # Delete a field note (auth required)
```

## Observations

FRIDAY's numeric observation series (trajectory data for deferral decisions).

```text
GET /api/observations                 # Global observation series (?name=, ?service=)
GET /api/queue/{event_id}/observations  # Observation series for a specific event
```

## Knowledge Admin

Static infrastructure facts (conventions, ownership, relationships). Admin CRUD only -- no auto-extract.

```text
POST   /queue/admin/knowledge         # Create a knowledge fact
GET    /queue/admin/knowledge         # Scroll knowledge facts
       ?limit=50&cursor=&scope=&service=&q=  # scope/service are indexed Qdrant filters; q is a post-fetch substring match (current page only)
GET    /queue/admin/knowledge/{id}    # Get a single knowledge fact
PATCH  /queue/admin/knowledge/{id}    # Update a knowledge fact (topic/scope immutable)
DELETE /queue/admin/knowledge/{id}    # Delete a knowledge fact
```

**Scroll envelope** (shared shape for `/admin/{memories,lessons,knowledge}`):

```json
{"items": [...], "next_cursor": "opaque-string-or-null", "has_more": true}
```

`limit` defaults to 50, `le=200`. `cursor` is opaque -- pass the prior page's `next_cursor` verbatim; omit for the first page. `has_more: false` means the underlying Qdrant scroll is exhausted; post-fetch filters (`q`, `channel`) can return a sparse or empty page while `has_more` is still `true` if matches exist on a later page -- there is no `total` count.

## Knowledge Graph

Read-only endpoints backing the Memory page's Graph tab. Mounted when `is_auth_enabled()` and enforced with `require_authenticated_if_enabled`; return empty results (`[]` / `null` / empty `entities`+`relationships`) when the graph store or IAM is unavailable/degraded rather than erroring.

```text
GET /api/knowledge-graph/services         # All entities with relationship counts
GET /api/knowledge-graph/services/{id}    # Single entity + its relationships
GET /api/knowledge-graph/stats            # Entity/relationship counts by type, last_updated
GET /api/knowledge-graph/graph            # Full KG subgraph (?days=30 [1..365], ?include_events=true, ?entity_type=^[A-Za-z_][A-Za-z0-9_]*$); tenant-scrubbed for non-privileged callers -> {entities, relationships, days, kg_degraded} (kg_degraded omitted when KG store is unconfigured)
```

## Diagnostics

```text
GET /skills/version                   # Skill reconciler sync metadata (version SHA, file count, last sync)
```

## Telemetry

```text
GET /telemetry/llm                    # Multi-pool LLM quota stats (vertex_gemini, vertex_claude, enmaas, enmaas_active, peak_pool_utilization_pct) + bounded callers/teams attribution (256-entry LRU with "_other" overflow)
```

The legacy `POST /telemetry/` push endpoint returns HTTP 410 (deprecated). Use `darwin.io` annotations for passive discovery instead.

## Dex Proxy

```text
GET /dex/*                            # Proxies to internal Dex OIDC provider
```

Only active when `DEX_ENABLED=true`.

## Multi-Option Approvals (VMER-2501)
- `POST /queue/{event_id}/decision`: Submit a decision (`DecisionRequest`: `approval_id`, `option_id`, `message`, `write_in_text`, `image`, `reject_reason`, `expected_sha`). Returns `200` with `{"code": "ok", "approved_mr_id", "approved_mr_sha", "approval_binding"}` on success.
- WebSocket `approval_decision` accepts the same `DecisionRequest` fields (`event_id`, `approval_id`, `option_id`, `message`, `write_in_text`, `image`, `reject_reason`, `expected_sha`) and broadcasts `turn_updated` for swept `pendingApproval` turns.
- Legacy `/approve` and `/reject` shims (HTTP and WebSocket) route through `execute_approval_decision` when `pending_approval` is present; `POST /queue/{event_id}/approve` returns `{status, event_id, approved_by, approved_mr_id, approved_mr_sha}`.
- **Approval Target & SHA Binding (`PendingApproval`, `ApprovalResolution`, `EventDocument`, `approval_binding`):**
  - `PendingApproval`: `approval_id`, `summary`, `options`, `requested_sha`, `category` (`"git_merge" | "operational" | "general"`), `target_url`, `target_platform`, `target_repo`, `target_mr_id`.
  - `ApprovalResolution`: `approval_id`, `outcome`, `option_id`, `option_label`, `effect`, `write_in_text`, `resolved_by`, `resolved_at`, `approved_mr_id`, `approved_mr_sha`, `target_url`, `target_repo`, `category`.
  - `EventDocument.approved_category`: records `"git_merge" | "operational" | "general"` at approval resolution time and is exposed as `approval_category` on `GET /queue/{event_id}/approval` (cleared when approval is superseded/rejected).
  - `approval_binding` (`{category, vcs: {platform, repo, mr_id, target_url, sha} | null, binding_status: "bound" | "unbound_merge_risk" | "target_unreachable" | "not_applicable"}`) is attached to approval request/resolution `ConversationTurn`s, `POST /queue/{event_id}/decision` responses, and WS `event_status_changed` (`waiting_approval`) / `turn` frames.
- **409 Drift & Staleness Error Payloads:** `POST /queue/{event_id}/decision` and `POST /queue/{event_id}/approve` return HTTP `409` with `{"code": "sha_drift" | "sha_unresolvable" | "stale_approval" | "closed" | "not_waiting" | "ambiguous_options", "detail": ...}`; `sha_drift` and `sha_unresolvable` include `"approval_requested_sha"` and `"live_sha"`. WebSocket `approval_decision` emits `{"type": "error", "kind": "sha_drift" | "sha_unresolvable" | "stale_approval" | ..., "event_id", "message", "approval_requested_sha"?, "live_sha"?, "option_id"?, "approval_id"?}`.
- Event status transitions and approvals are atomic via Redis WATCH/MULTI/EXEC.
