# Darwin Brain API Contract for Release Console BFF

**Status:** Implemented in commit `7ca8efe` on `main`
**Date:** 2026-04-30
**Spec:** [Darwin-Spec-Change-Release-Console-Integration.md](Darwin-Spec-Change-Release-Console-Integration.md)

---

## 1. Connection

**Darwin Brain endpoint (in-cluster):**

```
ws://darwin-blackboard-brain.darwin.svc.cluster.local:8000/ws
http://darwin-blackboard-brain.darwin.svc.cluster.local:8000
```

---

## 2. WebSocket Authentication

The BFF authenticates via trusted-proxy headers on the WebSocket upgrade request.

**Required headers:**

| Header | Value | Purpose |
|--------|-------|---------|
| `X-Forwarded-Email` | User's email (e.g., `thason@redhat.com`) | Stable user identity |
| `X-BFF-Token` | Shared secret matching `TRUSTED_PROXY_SECRET` env var | BFF identity verification |

**Behavior:**

- Valid headers: connection accepted, `UserContext(source="release-console", email=forwarded_email)`
- Invalid/missing token: connection closed with code `4001`
- Missing email: connection closed with code `4001`

**Env vars on Darwin side:**

| Var | Default | Purpose |
|-----|---------|---------|
| `TRUSTED_PROXY_ENABLED` | `"false"` | Must be `"true"` to enable |
| `TRUSTED_PROXY_SECRET` | `""` | Shared secret (inject via K8s Secret) |

**Env vars on Console-Server BFF side:**

| Var | Purpose |
|-----|---------|
| `DARWIN_BRAIN_WS_URL` | `ws://darwin-blackboard-brain.darwin.svc.cluster.local:8000` |
| `DARWIN_BRAIN_REST_URL` | `http://darwin-blackboard-brain.darwin.svc.cluster.local:8000` |
| `TRUSTED_PROXY_SECRET` | Same value as Darwin side |

---

## 3. WebSocket Messages: Client -> Darwin

### `chat` -- Create new event

```json
{
  "type": "chat",
  "message": "Scale inventory-api to 3 replicas",
  "service": "general"
}
```

- `service` is optional, defaults to `"general"`
- `image` field (base64 data URI, max 1MB) is optional
- Creates an event with `created_by_email` set to the authenticated user's email

### `user_message` -- Add message to existing event

```json
{
  "type": "user_message",
  "event_id": "evt-abc12345",
  "message": "Actually, scale to 5 instead"
}
```

- `image` field (base64 data URI, max 1MB) is optional

### `approve` -- Approve a pending plan

```json
{
  "type": "approve",
  "event_id": "evt-abc12345"
}
```

Note: does NOT call `transition_event_status`. Brain picks up the approval via conversation polling.

### `emergency_stop` -- Kill all active agents

```json
{
  "type": "emergency_stop"
}
```

---

## 4. WebSocket Messages: Darwin -> Client (Broadcast)

Darwin broadcasts to ALL connected WebSocket clients. The BFF must filter by `event_id` to show only the current user's events.

| Type | Key Fields | Notes |
|------|-----------|-------|
| `event_created` | `event_id, service, reason` | Sent only to the creating socket (response to `chat`) |
| `brain_thinking` | `event_id, accumulated, is_thought` | Live streaming. `is_thought=true` = internal reasoning |
| `brain_thinking_done` | `event_id` | Finalize streaming block |
| `turn` | `event_id, turn: ConversationTurn` | Persisted conversation turn (any actor; includes `approval_binding`, `approved_mr_id`, `approved_mr_sha`, `approval_resolution` when applicable) |
| `event_status_changed` | `event_id, status, approval_binding?` | Status transition (e.g., `active` -> `waiting_approval` with canonical `approval_binding`) |
| `event_closed` | `event_id, ...` | Terminal state reached |
| `progress` | `agent_id, event_id, message` | Live agent CLI output lines |
| `message_status` | `event_id, turn, status` | Delivery receipt (`sent` -> `delivered` -> `evaluated`) |

### BFF Filtering Strategy

The BFF maintains a local set of `event_id`s belonging to the current user:
1. On `event_created` response: add `event_id` to set
2. On reconnect: call `GET /queue/active`, filter by `created_by_email == user.email`
3. For all broadcast messages: relay to browser only if `event_id` is in the user's set — **always relay `type === "error"` frames even when `event_id === ""`** (e.g., `onboarding_required` or `iam_unavailable` on `chat` / `create_kargo_event`)
4. Drop all broadcasts for unknown `event_id`s (aligner, headhunter, other users)

---

## 5. REST Endpoints

When `IAM_ENABLED=true` and auth is enabled, tenant-scoped REST endpoints (including `GET /queue/active`, `GET /queue/{event_id}`, and `GET /queue/closed/list`) authenticate via `X-Forwarded-Email` + `X-BFF-Token` (`401` on invalid or missing proxy credentials) and support workspace filtering via `X-Darwin-Scope` / `X-Darwin-Team` headers (`?scope=` / `?team_id=` query equivalents).

### `GET /queue/active` -- List active events

**BFF Health Probe (`200 []`) vs Scoped Response:**
- When `TRUSTED_PROXY_ENABLED=true`, an `X-BFF-Token`-only reachability probe (valid `X-BFF-Token` with empty `X-Forwarded-Email`) returns `200 []` without requiring `X-Forwarded-Email`, even during PG16 degradation (`D7` liveness).
- Missing/invalid proxy credentials (`X-BFF-Token` or `X-Forwarded-Email` when not a valid probe) return `401 Unauthorized` when `IAM_ENABLED=true` and auth is enabled.
- User-forwarded `X-Darwin-Scope` (`private` | `team` | `global`) and `X-Darwin-Team` (`<team-slug>`) filter active events by caller visibility (`can_view_tenant_item`) and requested scope, strictly exempt from `403 onboarding_required` (`T-8`).

**Response:** Array of event metadata objects

```json
[
  {
    "id": "evt-abc12345",
    "source": "chat",
    "service": "general",
    "subject_type": "service",
    "status": "active",
    "reason": "Scale inventory-api to 3 replicas",
    "evidence": { "display_text": "...", "source_type": "chat", ... },
    "turns": 5,
    "created": "2026-04-30T12:00:00+00:00",
    "created_by_email": "thason@redhat.com"
  }
]
```

**BFF filters:** `source === "chat" && created_by_email === user.email`

Notes:
- `created_by_email` is `null` for automated events (aligner, headhunter, timekeeper)
- `created_by_email` is `null` for legacy events created before this feature

### `GET /queue/{event_id}` -- Full event document

**Response:** Full `EventDocument` (Pydantic model, includes `conversation` array, `created_by_email`, `approved_category`, `approval_requested_sha`, `approved_mr_id`, `approved_mr_sha`, and `pending_approval`).

### `GET /queue/{event_id}/approval` -- Sidecar approval verification

**Response:** `{ "approved", "approved_by", "approved_mr_id", "approved_mr_sha", "approval_requested_sha", "approval_category", "sha_drifted", "event_id", "status" }`.

### `POST /queue/{event_id}/approve` -- Approve plan

**Response:** `{ "status": "approved", "event_id": "...", "approved_by": "...", "approved_mr_id": "...", "approved_mr_sha": "..." }`

Transitions event from `waiting_approval` to `active`. Clears Brain wait state.

Note: the WS `approve` message does the same thing but does NOT call `transition_event_status`. The REST endpoint does. For Release Console, prefer the REST endpoint for approve/reject since it provides atomic status transition.

### `POST /queue/{event_id}/reject` -- Reject plan

**Request body:**

```json
{
  "reason": "The plan scales too aggressively",
  "image": null
}
```

`image` is optional base64 data URI (max 1MB).

**Response:** `{ "status": "rejected", "event_id": "..." }`

### `GET /queue/closed/list` -- List closed events

**Response:** Same shape as `/queue/active` but for recently closed events (last 24h). Includes `created_by_email`.

---

## 6. Event Lifecycle States

```
new -> active -> waiting_approval -> active -> resolved -> closed
                      |                          |
                      +--- (reject) --> active ---+
```

| Status | Meaning |
|--------|---------|
| `new` | Queued, awaiting Brain triage |
| `active` | Brain is processing (agents may be dispatched) |
| `waiting_approval` | Plan generated, awaiting user approve/reject |
| `deferred` | Brain deferred processing (will retry) |
| `resolved` | Work complete, Brain closing |
| `closed` | Terminal state |

---

## 7. ConversationTurn Schema

Each turn in `event.conversation` has this shape:

```json
{
  "turn": 1,
  "actor": "brain",
  "action": "triage",
  "thoughts": "Analyzing the request...",
  "result": null,
  "plan": null,
  "selectedAgents": ["architect"],
  "image": null,
  "status": "evaluated",
  "source": "dashboard",
  "user_name": "Tal H.",
  "timestamp": 1714470000.0
}
```

Key `actor` values: `brain`, `architect`, `sysadmin`, `developer`, `qe`, `aligner`, `headhunter`, `user`

Key `action` values: `triage`, `investigate`, `plan`, `execute`, `approve`, `reject`, `close`, `route`, `message`, `error`

---

## 8. Rollout Notes

1. `TRUSTED_PROXY_ENABLED` and `TRUSTED_PROXY_SECRET` must be set in Darwin's Helm values before the BFF can connect. The secret MUST be injected via K8s Secret (`secretKeyRef`), not ConfigMap.

2. Pre-existing active `source="chat"` events will have `created_by_email=null`. The BFF filter will hide these. In practice, chat events are short-lived and the active queue will cycle before the BFF goes live.

3. The Darwin Dashboard (ops UI) is unaffected. It shows all events from all sources and does not use `created_by_email` filtering.

## Multi-Option Approvals (VMER-2501)
- `POST /queue/{event_id}/decision`: Submit a decision (`DecisionRequest`: `approval_id`, `option_id`, `message`, `write_in_text`, `image`, `reject_reason`, `expected_sha`). Returns `{"code": "ok", "approved_mr_id", "approved_mr_sha", "approval_binding"}` on success.
- WebSocket `approval_decision` accepts the same `DecisionRequest` fields (`event_id`, `approval_id`, `option_id`, `message`, `write_in_text`, `image`, `reject_reason`, `expected_sha`) and broadcasts `turn_updated` for swept `pendingApproval` turns.
- Legacy `/approve` and `/reject` shims (HTTP and WebSocket) route through `execute_approval_decision` when `pending_approval` is present.
- **Target & SHA Binding Schemas:**
  - `PendingApproval` (on `EventDocument` and `/queue/{active,waiting_approval}` summary rows alongside `approval_requested_sha`, `approved_mr_id`, `approved_mr_sha`): `approval_id`, `summary`, `options`, `requested_sha`, `category` (`"git_merge" | "operational" | "general"`), `target_url`, `target_platform`, `target_repo`, `target_mr_id`.
  - `ApprovalResolution` (on resolved request `ConversationTurn.approval_resolution`): `approval_id`, `outcome`, `option_id`, `option_label`, `effect`, `write_in_text`, `resolved_by`, `resolved_at`, `approved_mr_id`, `approved_mr_sha`, `target_url`, `target_repo`, `category`.
  - `EventDocument.approved_category`: `"git_merge" | "operational" | "general"` (surfaced as `approval_category` on `GET /queue/{event_id}/approval`). Approvals are strictly single-category scoped (`git_merge` vs `operational`): a `git_merge` approval does not authorize `operational` mutations (and vice versa), so workflows that merge and then perform cluster/promotion mutations must request a separate `category="operational"` approval after the merge (`approval_category=null` remains valid only for legacy pre-deploy records).
  - `approval_binding` (`{category, vcs: {platform, repo, mr_id, target_url, sha} | null, binding_status: "bound" | "unbound_merge_risk" | "target_unreachable" | "not_applicable"}`) on `ConversationTurn`s, `POST /queue/{event_id}/decision` responses, and WS `event_status_changed`.
- **409 Drift & Staleness Responses:** `POST /queue/{event_id}/decision` and `POST /queue/{event_id}/approve` return HTTP `409` with `{"code": "sha_drift" | "sha_unresolvable" | "stale_approval" | "closed" | "not_waiting" | "ambiguous_options", "detail": ...}`; `sha_drift` and `sha_unresolvable` include `"approval_requested_sha"` and `"live_sha"` (re-submitting with `"expected_sha": "<live_sha>"` confirms drift). WebSocket `approval_decision` returns `{"type": "error", "kind": "sha_drift" | "sha_unresolvable" | "stale_approval" | ..., "event_id", "message", "approval_requested_sha"?, "live_sha"?, "option_id"?, "approval_id"?}`.
- Event status transitions and approvals are atomic via Redis WATCH/MULTI/EXEC.

## IAM & P0 Control-Plane Gates (VMER-2506 PR 1)
- **WebSocket handshake & errors**: Invalid/anonymous BFF or JWT handshakes close strictly with code `4001` (`1013` is reserved for uninitialized server adapters). Live action errors emit `{"type": "error", "kind": "auth_rejected" | "iam_unavailable", ...}` without dropping the socket.
- **Admin `emergency_stop` & `create_kargo_event`**: `emergency_stop` requires `OBS_ADMIN_GROUPS` (checked statelessly first for PG outage break-glass) or IAM `is_platform_admin`. `create_kargo_event` requires authenticated identity when auth is enabled.
- **Raw `created_by_email` case**: `UserContext.email` preserves the caller's exact `X-Forwarded-Email` / JWT `email` casing so BFF `created_by_email === email` filters remain compatible while IAM storage keys normalize case internally.
- **Identity & Control-Plane REST**: `GET /api/iam/me` (alias `GET /auth/me`) exposes resolved `PrincipalContext` + `iam_enabled`. `POST /queue/{event_id}/close` requires owner, `is_platform_admin`, or stateless `OBS_ADMIN_GROUPS`/`APPROVER_GROUPS` when IAM is disabled or degraded (`iam_degraded=true`, `503 iam_unavailable` when IAM DB is unreachable and no stateless grant applies). `GET /queue/active` stays untouched in PR 1 (multi-tenant scoping deferred to PR 3).

## Dual-Surface Onboarding & Enforcement (VMER-2506 PR 2)
- **`GET /auth/me` (`/api/iam/me`) enrichment**: Includes `enforce_onboarding` (effective `is_onboarding_enforced() = is_iam_enabled() and auth.is_auth_enabled() and is_enforce_onboarding()`) plus 6 user profile fields: `onboarding_completed_at`, `ai_governance_ack_at`, `github_username`, `gitlab_username`, `default_view` (`"workspace"` | `"ops"`), and `default_scope` (`"private"` | `"team"` | `"global"`, clamped to `"private"` when `default_scope == "global"` and `!is_platform_admin`).
- **Surface labels**: REST requests authenticated via `X-Forwarded-Email` + `X-BFF-Token` resolve with `source="trusted_proxy"`, whereas WebSocket `/ws` upgrades via the same headers resolve with `source="release-console"`.
- **REST `403 onboarding_required`**: When `is_onboarding_enforced()` is `True`, un-onboarded users (missing `onboarding_completed_at` or `ai_governance_ack_at`) receive HTTP `403` with `{"detail": "onboarding_required"}` on gated endpoints (including `POST /chat/` and `POST /queue/{event_id}/{approve,reject,decision,close}` after `404` checks). `PATCH /api/iam/me/preferences` enforces dual-timestamp onboarding (`403 onboarding_required`) unconditionally even when `IAM_ENFORCE_ONBOARDING=false`.
- **WebSocket `onboarding_required` & `_unonboarded_clients`**: Un-onboarded sockets may still connect, are tracked in `_unonboarded_clients` (suppressing cluster broadcasts with zero I/O in the broadcast loop), receive `{"type": "error", "kind": "onboarding_required", ...}` on work frames (`chat`, `user_message`, `approve`, `approval_decision`, `create_kargo_event`) without dropping the socket, and promote automatically on the next inbound work frame (or `/ws` reconnect) once `POST /api/iam/onboarding` completes (`emergency_stop` remains exempt).
- **BFF Exemptions**: `GET /queue/active`, `GET /auth/me`, `GET /api/iam/me`, `GET /api/iam/teams`, `GET /api/iam/me/requests`, and `POST /api/iam/onboarding` are strictly exempt from `onboarding_required`.
- **Pre-Flip Release Console BFF Verification**: Before enabling `IAM_ENFORCE_ONBOARDING=true` in production, verify the Release Console BFF: (1) forwards `X-Forwarded-Email` + `X-BFF-Token` on `GET /auth/me` / `POST /api/iam/onboarding` / `PATCH /api/iam/me/preferences` with exact schema keys (`SafeBaseModel` `extra="forbid"` returns `422` on unknown keys), (2) relays WS `type === "error"` frames (even with `event_id === ""`) and handles HTTP `403 {"detail": "onboarding_required"}` + WS `kind="onboarding_required"` by directing the user to complete onboarding rather than retrying in a tight loop, and (3) keeps `GET /queue/active` polling functional for active session sync.

## Workspace-Scope Isolation (VMER-2506 PR 3)
- **Pre-Deploy BFF Checklist (`IAM_ENABLED=true` default)**: GitOps overlays **MUST** set `networkPolicy.brain.allowedNamespaces` (e.g. the BFF namespace, or the release namespace if co-located) **before** ArgoCD sync (enforced by Helm render `fail` when `trustedProxy.existingSecret` is set), and roll out Brain **before** `gemini-sidecar` (`/queue/active/sidecar`). The Release Console BFF **MUST** forward `X-Forwarded-Email` + `X-BFF-Token` on all newly gated Ops GET endpoints (`/queue/{event_id}*`, `/events/{id}/*`, `/reports/*`, `/api/pulses`, `/api/cortex/*`, `/api/journal/*`, `/jira/missions`, `/telemetry/llm`, `/flow*`, `/queue/headhunter/*`, `/topology/*`) prior to deploying PR 3 (missing headers return `401` once auth is enabled; `GET /queue/active` stays probe-exempt for `X-BFF-Token` with empty `X-Forwarded-Email`).
- **Active Queue Probe & User Scope Forwarding (`T-8`)**: `GET /queue/active` returns `200 []` for valid `X-BFF-Token`-only BFF reachability probes (empty `X-Forwarded-Email`), `401` on missing/invalid proxy credentials when `IAM_ENABLED=true` + auth is enabled, and workspace-filtered active events when the BFF forwards `X-Forwarded-Email` + `X-BFF-Token` with optional `X-Darwin-Scope` / `X-Darwin-Team` (`?scope=` / `?team_id=`), exempt from `403 onboarding_required`.
- **WebSocket `set_scope` & Tenant Filtering**: BFF sockets may send `{"type": "set_scope", "scope": "private"|"team"|"global", "team_id": "<slug>|null"}` to scope broadcast delivery alongside `can_view_tenant_item` enforcement; `G-2` keeps `global` read-only for non-admins (`403` on mutations) and `G-5` enforces `404` before `403` on single-item routes.
- **Internal-Only `D8` Perimeter**: `D8` sidecar paths (`/queue/active/sidecar`, `/events/{id}/{document,tamper}`, `/queue/{id}/{turns,plan-step,approval}`, `/api/journal/*`, `/topology/{service/*,mermaid}`) authenticate sidecars via `X-Darwin-Task-Token` (`DARWIN_TASK_TOKEN_MODE`: `off` | `audit` | `enforce`), reject external/missing-client headerless or external `X-Darwin-Task-Token` requests (`401`), return uniform `404` on unauthorized, cross-event, or unscheduled `private` D8 and tenant item routes, and are guarded by `networkPolicy.brain` + non-`passthrough` Route TLS termination (with edge Route/Ingress stripping inbound `X-Darwin-Task-Token`).
