<!-- @ai-rules:
1. [Constraint]: Env var table must stay in sync with src/main.py, brain.py, aligner.py, and helm/values.yaml.
2. [Pattern]: Group env vars by component (Brain, Aligner, Agents, Observers, Auth, Slack, Nightwatcher).
3. [Gotcha]: AGENT_WS_MODE=reverse is the production mode. Legacy mode is deprecated but still supported.
4. [Constraint]: No internal hostnames, project IDs, or credentials. Open-source hygiene.
-->
# Deployment Guide

## Local Development

### Prerequisites

- Python 3.12+
- Node.js 22+
- Docker (for Redis and Qdrant)
- GCP project with Vertex AI API enabled

### Quick Start

```bash
# Start Redis + Qdrant
docker compose up -d

# Install Python dependencies
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

# Set required environment variables
export REDIS_HOST=localhost
export GCP_PROJECT=your-project-id
export GCP_LOCATION=us-central1

# Run the Brain server
uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload
```

### UI Development (separate terminal)

```bash
cd ui
npm ci
npm run dev    # Vite dev server on port 5174
```

See [CONTRIBUTING.md](../CONTRIBUTING.md) for full development setup including sidecar builds and testing.

## Helm Deployment (OpenShift / Kubernetes)

### From OCI Registry

```bash
helm install darwin-brain oci://ghcr.io/the-darwin-project/charts/darwin-brain \
  --version 1.0.0 \
  --set gcp.project=your-project-id \
  --set gcp.existingSecret=gcp-sa-key
```

### From Source

```bash
git clone https://github.com/The-Darwin-Project/Blackboard.git
cd Blackboard
helm install darwin-brain ./helm \
  --set gcp.project=your-project-id \
  --set gcp.existingSecret=gcp-sa-key

# Verify -- Brain + Redis + Qdrant + 4 sidecars
kubectl get pods -l app=darwin-brain
```

See [helm/README.md](../helm/README.md) for full chart documentation, optional integrations, and networking options.

## Environment Variables

### Brain (Core)

| Variable | Description | Default |
| --- | --- | --- |
| `REDIS_HOST` | Redis hostname | `localhost` |
| `REDIS_PASSWORD` | Redis password | (empty) |
| `GCP_PROJECT` | GCP project ID | (required) |
| `GCP_LOCATION` | Vertex AI location | `global` |
| `LLM_MODEL_BRAIN` | Brain model | `gemini-4-neon` (rollback: `gemini-4-carbon`; reverts Brain's model selection only -- the `google-genai>=3.6.1` SDK bump is shared by every `GeminiAdapter` caller and is only reverted by rolling back the image tag) |
| `LLM_MODEL_ARCHIVIST` | Archivist model | `gemini-4-argon` |
| `LLM_TPM_LIMIT` | Vertex AI Gemini pool tokens-per-minute quota limit | `3500000` |
| `LLM_TPM_LIMIT_CLAUDE` | Vertex AI Claude pool tokens-per-minute quota limit (in-process Claude + `claude` sidecars) | `2000000` |
| `LLM_TPM_LIMIT_ENMAAS` | EnMaaS pool tokens-per-minute quota limit (dormant until `ENMAAS_ENABLED=true`) | `2000000` |
| `ENMAAS_ENABLED` | Enable EnMaaS TPM pool in global denominator and default `claude` sidecar routing | `false` |
| `LLM_TPM_NORMAL_CEILING_RATIO` | Sustained TPM fraction reserved for `PRIORITY_NORMAL` callers (remainder reserved for `PRIORITY_HIGH` bursts) | `0.85` |
| `LLM_TPM_PRIORITY_AGING_SEC` | Aging threshold (seconds) before `PRIORITY_NORMAL` callers yield to queued `PRIORITY_HIGH` waiters | `15.0` |
| `SIDECAR_MAX_FRAME_TOKENS` | Per-WS-frame token clamp ceiling for sidecar usage reporting | `500000` |
| `SIDECAR_MAX_TASK_TOKENS` | Cumulative per-task token metering cap for sidecar dispatches | `1500000` |
| `SIDECAR_TPM_MAX_DEFERS` | Max consecutive TPM-reserve deferrals per event before failing open to avoid starvation | `5` |
| `BRAIN_PROGRESSIVE_SKILLS` | Enable progressive skills | `true` |
| `BRAIN_GOOGLE_SEARCH_ENABLED` | Enable web search grounding | `false` |
| `BRAIN_CONTENT_BUDGET_TOKENS` | Sliding-window prompt budget in estimated tokens before pruning older conversation turns (clamped to `[2000, 1000000]`) | `60000` |
| `BRAIN_TAIL_BUDGET_TOKENS` | Target recent conversation tail budget in estimated tokens retained after pruning (clamped to `[2000, BRAIN_CONTENT_BUDGET_TOKENS]`) | `40000` |
| `LLM_STREAM_TTFB_TIMEOUT_SEC` | Phase 1 (pre-substantive TTFB) timeout for Brain LLM streaming (`generate_stream`), guarded by `not substantive_seen` so bare `LLMChunk()` wire heartbeats reset the wait without shrinking the deep-reasoning window. On Gemini 4 unary `generate()`, when unset or set to the default `600`, Phase 1 uses `LLM_STREAM_TOTAL_TIMEOUT_SEC` (`1200s`) to preserve the 5-attempt SDK retry window; any non-default value clamps Phase 1 to `min(ttfb_timeout, total_timeout)`. Finite value in `(0, 3600]` | `600` |
| `LLM_STREAM_INTER_CHUNK_TIMEOUT_SEC` | Phase 2 sliding activity timeout between consecutive stream frames (reset on thought/text/FC chunks and bare `LLMChunk()` SSE wire heartbeats). Finite value in `(0, 3600]` | `60` |
| `LLM_STREAM_TOTAL_TIMEOUT_SEC` | Non-retryable outer runaway sanity ceiling (`20m`) for the complete stream. Finite value in `(0, 3600]` | `1200` |
| `LLM_STREAM_SDK_RETRY_ATTEMPTS` | Gemini SDK per-call streaming retry attempts before Brain handles stream failure. Integer `1..10` | `1` |
| `LLM_STREAM_CHUNK_TIMEOUT_SEC` | Legacy per-chunk timeout for Brain LLM streaming (seeds TTFB and inter-chunk defaults when set). Finite value in `(0, 3600]`; invalid values log a warning and fall back to the default | `180` |
| `LLM_HTTP_TIMEOUT_SEC` | Gemini SDK `HttpOptions.timeout` (the SDK takes milliseconds; this var is seconds). On the async aiohttp stream path it is `ClientTimeout(total=…)`, a wall-clock cap on the **whole** streamed request (also sent as the `X-Server-Timeout` header); on the httpx2 fallback it is a per-phase timeout. Applies to every `GeminiAdapter` caller (`Archivist` `120s` and `event_namer` `10s` enforce shorter caller timeouts; `Headhunter` and `Aligner` use 5-attempt SDK retry + fallback), and `QuotaTracker` aligns stale-reservation eviction dynamically to `max(1800s, LLM_HTTP_TIMEOUT_SEC + 120s)`. Finite value in `(0, 3600]`; invalid values warn and fall back | `1500` |
| `LLM_STREAM_DRAIN_TIMEOUT_SEC` | Stream drain timeout for trailing metadata after a function call. Finite value in `(0, 300]` | `15.0` |
| `LLM_STREAM_RUNAWAY_MAX_CHARS` | Ceiling on accumulated stream text **or** thoughts before the stream is aborted as runaway. Integer in `(2000, 10000000]`. When unset the ceiling is `max(32000, max_output_tokens × 4)` | (scaled) |
| `QDRANT_URL` | Qdrant vector store | `http://localhost:6333` |
| `DEBUG` | Enable debug logging | `false` |

**Stream timeout ordering invariant:** `LLM_STREAM_DRAIN_TIMEOUT_SEC` (15s) `<<` min(LLM_STREAM_TTFB_TIMEOUT_SEC (600s), LLM_STREAM_INTER_CHUNK_TIMEOUT_SEC (60s)) and `LLM_STREAM_TOTAL_TIMEOUT_SEC` (1200s) `<` `LLM_HTTP_TIMEOUT_SEC` (1500s). If the HTTP timeout fires first, the SDK error bypasses Brain's chunk-timeout retry handling; a misordered configuration logs a warning once at adapter start-up.

**Repetition guard:** Brain aborts a stream (closing it) when accumulated text or thoughts end in a contiguous repeated token/phrase (formatting-only tokens such as whitespace, `---` rules and table separators are ignored) or exceed the runaway ceiling. If no tool call was produced, an explicit error turn is recorded; looping thoughts are truncated rather than replayed into later prompts.

### Agent WebSocket

| Variable | Description | Default |
| --- | --- | --- |
| `AGENT_WS_MODE` | `legacy` (Brain→sidecar) or `reverse` (sidecar→Brain) | `legacy` |
| `ARCHITECT_SIDECAR_URL` | Architect WebSocket (legacy mode) | `http://localhost:9091` |
| `SYSADMIN_SIDECAR_URL` | SysAdmin WebSocket (legacy mode) | `http://localhost:9092` |
| `DEVELOPER_SIDECAR_URL` | Developer WebSocket (legacy mode) | `http://localhost:9093` |
| `QE_SIDECAR_URL` | QE WebSocket (legacy mode) | `http://localhost:9094` |

### Aligner

| Variable | Description | Default |
| --- | --- | --- |
| `LLM_MODEL_ALIGNER` | Aligner model | `gemini-4-argon` |
| `ALIGNER_CPU_THRESHOLD` | CPU warning threshold | (see code) |
| `ALIGNER_MEMORY_THRESHOLD` | Memory warning threshold | (see code) |
| `ALIGNER_ERROR_RATE_THRESHOLD` | Error rate threshold | (see code) |

### Observers

| Variable | Description | Default |
| --- | --- | --- |
| `K8S_OBSERVER_ENABLED` | Enable K8s metrics observer | `true` |
| `K8S_OBSERVER_INTERVAL` | Observer poll interval (seconds) | (see code) |
| `KARGO_OBSERVER_ENABLED` | Enable Kargo promotion watcher | `false` |
| `TIMEKEEPER_ENABLED` | Enable TimeKeeper (requires DEX) | `false` |
| `TIMEKEEPER_POLL_INTERVAL` | TimeKeeper poll interval (seconds) | `30` |
| `TIMEKEEPER_MAX_PER_USER` | Max schedules per user | `10` |
| `TIMEKEEPER_MAX_TOTAL` | Max schedules system-wide | `50` |
| `LLM_MODEL_TIMEKEEPER` | TimeKeeper refiner model | `gemini-4-hydrogen` |

### Headhunter (GitLab)

| Variable | Description | Default |
| --- | --- | --- |
| `HEADHUNTER_ENABLED` | Enable GitLab MR lifecycle agent | `false` |
| `HEADHUNTER_POLL_INTERVAL` | Poll interval in seconds (shared by GitLab and GitHub) | `300` |
| `GITLAB_HOST` | GitLab instance hostname | (required if enabled) |
| `GITLAB_BOT_USERNAME` | Bot username matched in GitLab `@mention` scanning | `darwin-bot` |
| `GITLAB_SSL_VERIFY` | Optional path to custom CA bundle file (setting `false`/`0`/`no`/`off` fails Helm render and runtime startup) | (empty) |
| `HEADHUNTER_ALLOWED_AUTHORS` | Comma-separated additional GitLab usernames allowed for `@mention` instructions | (empty) |
| `HEADHUNTER_DESCRIPTION_CAP` | Max characters for MR/PR descriptions before truncation | `100000` |
| `HEADHUNTER_GITLAB_QUEUE_MAX_ENTRIES` | Max entries retained in Redis FIFO `darwin:gitlab:queue` | `500` |
| `HEADHUNTER_GITLAB_SHA_MAX_ENTRIES` | Max tracked MRs in `darwin:gitlab:mr_sha` sweep | `500` |
| `DARWIN_CORTEX_URL` | Shared Darwin UI base URL for MR/PR tracking links (`headhunter.cortexUrl`, fallback `headhunter.github.cortexUrl`) | (empty) |
| `LLM_MODEL_HEADHUNTER` | Headhunter model | `gemini-4-argon` |

### Headhunter (GitHub)

| Variable | Description | Default |
| --- | --- | --- |
| `HEADHUNTER_GITHUB_ENABLED` | Enable GitHub PR/Issue polling | `false` |
| `HEADHUNTER_GITHUB_REPOS` | Comma-separated `owner/repo` list (empty = auto-discover from installation) | (empty) |
| `HEADHUNTER_GITHUB_TRIGGER_REASONS` | Phase D review-response action allowlist: `review_feedback`, `mention` (migrated default; `review_requested` removed) | `review_feedback,mention` |
| `HEADHUNTER_GITHUB_REVIEW_RESPONSE_ENABLED` | Respond to PR reviews / `@darwin-project-ai` mentions from trusted humans | `false` |
| `HEADHUNTER_GITHUB_REVIEW_TRUSTED_ASSOCIATIONS` | `author_association` values allowed to instruct Darwin | `OWNER,MEMBER,COLLABORATOR` |
| `HEADHUNTER_GITHUB_REVIEW_IGNORE_LOGINS` | CI/robot logins that never trigger (even if COLLABORATOR) | `openshift-ci-robot,openshift-merge-robot` |
| `HEADHUNTER_GITHUB_REVIEW_DEBOUNCE_SEC` | Quiet period before a feedback batch becomes an event | `120` |
| `HEADHUNTER_GITHUB_REVIEW_MAX_ROUNDS` | Auto-response rounds per PR before asking for human direction | `5` |
| `HEADHUNTER_GITHUB_LABEL` | Label-based trigger on PRs | `darwin-review` |
| `GITHUB_APP_ID` | GitHub App ID (via K8s Secret) | (required if enabled) |
| `GITHUB_INSTALLATION_ID` | GitHub App Installation ID (via K8s Secret) | (required if enabled) |
| `GITHUB_APP_SLUG` | GitHub App slug for bot detection | `darwin-project-ai` |
| `HEADHUNTER_MAINTAINERS` | Comma-separated maintainer emails for notifications | (empty) |

**Notes:** if you override `headhunter.github.triggerReasons`, it must include `review_feedback,mention` whenever `headhunter.github.reviewResponse.enabled=true`, otherwise the corresponding triggers stay off (label-based `darwin-review` PR polling is always active when GitHub polling is enabled). The same trust filter (`TRUSTED_ASSOCIATIONS`, bot/`IGNORE_LOGINS` exclusion) is applied to the PR `recent_comments` that `fetch_context` passes to triage, for every PR event, not only review-response events. Reviews and inline comments are fetched unfiltered each cycle (a submitted pending review can carry an older id), with at-least-once delivery deduped by per-item Redis keys (7d TTL); items older than 6 days are never considered. Each candidate author is additionally verified via `GET /repos/{owner}/{repo}/collaborators/{login}/permission` (must be `write`/`maintain`/`admin`; results cached in-memory for 10 min, so the API cost is at most one call per distinct author per repo per 10 min on top of the ≤3 list GETs per PR per cycle). Only a definitive answer decides: HTTP 200 with a non-write permission, or HTTP 404 (not a collaborator), drops the item (marked seen). Any other outcome (401/403 incl. GitHub rate limits or a missing App permission, 429, 5xx, timeouts, connection errors) leaves the feedback unseen and it is retried next cycle -- grant the GitHub App `Metadata: read` + repository permission read access so the lookup can succeed. Helm: `headhunter.github.reviewResponse.*` keys that are unset/`null` are not rendered at all (the Python defaults, including the CI-robot `IGNORE_LOGINS`, apply); numeric `0` is rendered as `"0"` and an explicit `""` is respected.

Helm block: `headhunter.github.enabled`, `headhunter.github.repos`, `headhunter.github.triggerReasons` (migrated default `review_feedback,mention`; `review_requested` removed), `headhunter.github.appSlug`, `headhunter.github.reviewResponse.{enabled,trustedAssociations,ignoreLogins,debounceSec,maxRounds}`. GitHub App credentials via `github.existingSecret` (`secret-github.yaml` fails fast at Helm render time when `headhunter.github.enabled=true` and `github.existingSecret` is empty/whitespace; no placeholder secret is created).

### Headhunter Jira (Jira Missions)

| Variable | Description | Default |
| --- | --- | --- |
| `JIRA_URL` | Jira Cloud base URL | (required if enabled) |
| `JIRA_EMAIL` | Jira API user email | (required if enabled) |
| `JIRA_API_TOKEN` | Jira API token | (required if enabled) |
| `HEADHUNTER_JIRA_LABEL` | Label filter for tracked issues | `darwin` |
| `HEADHUNTER_JIRA_BOT_ACCOUNT_ID` | Bot account ID for mention detection | (optional) |
| `HEADHUNTER_JIRA_SKILL_<LABEL>` | Label → git raw URL for custom system prompts | (optional) |

Helm block: `jira.enabled`, `jira.existingSecret`, `jira.maxActive`, `jira.model`, `jira.skills`.

### On Ice and Idle Timeout

| Variable | Description | Default |
| --- | --- | --- |
| `IDLE_TIMEOUT_WARNING_SEC` | Inactivity warning before auto-close (chat/slack) | `600` |
| `IDLE_TIMEOUT_CLOSE_SEC` | Auto-close after warning if no response | `300` |

Helm blocks: `idleTimeout.warningSec`, `idleTimeout.closeSec`.

### Lesson Enrichment

| Variable | Description | Default |
| --- | --- | --- |
| `LESSON_ENRICHMENT_ENABLED` | Inject RECALL block from darwin_lessons into Brain prompt | `false` |

Helm block: `lessonEnrichment.enabled`.

### Cortex (System 2)

| Variable | Description | Default |
| --- | --- | --- |
| `PULSE_TRACKING_ENABLED` | Emit pulse events on tool calls, phase changes, memory recall | `true` |
| `SYSTEM2_ENABLED` | Start Cortex observer (Gemini Live API session) | `true` |
| `SYSTEM2_SHADOW` | Log interventions without delivering to Brain | `false` |
| `SYSTEM2_SESSION_REPORT` | Generate session report on idle disconnect | `true` |
| `SYSTEM2_HANDOFF_REPORT` | Capture session notes on reconnect (go_away) | `true` |
| `SYSTEM2_MODEL` | Override Cortex Live model (empty = code default) | (empty) |

Helm block: `cortex.pulseTracking`, `cortex.system2.*`.

### Nightwatcher

| Variable | Description | Default |
| --- | --- | --- |
| `NIGHTWATCHER_ENABLED` | Enable shift consolidation | `false` |
| `NIGHTWATCHER_SWEEP_CRON` | Cron schedule for sweeps | `0 6,18 * * *` |
| `NIGHTWATCHER_MIN_PENDING` | Min pending escalations to trigger | `1` |
| `NIGHTWATCHER_DISPATCH_CAP` | Max ephemeral investigations per sweep | `3` |
| `NIGHTWATCHER_BATCH_SIZE` | Max escalations leased per batch (bounds the LLM prompt). Non-numeric/empty falls back to `25`; a numeric value `<1` is clamped to `1` (not `25`). `NIGHTWATCHER_MIN_PENDING` is clamped to it | `25` |
| `NIGHTWATCHER_MAX_BATCHES` | Max batches drained per sweep (`BATCH_SIZE` x `MAX_BATCHES` per sweep) | `10` |
| `NIGHTWATCHER_BATCH_COOLDOWN_SECONDS` | Pause between batches within a sweep | `30` |
| `NIGHTWATCHER_BATCH_TIMEOUT_SECONDS` | Per-batch circuit breaker timeout (seconds); clamped to [60, 3300] to settle and restage before inflight TTL (3600s) | `1800` |
| `LLM_MODEL_NIGHTWATCHER` | Nightwatcher model | `gemini-4-argon` |
| `LLM_TEMPERATURE_NIGHTWATCHER` | Nightwatcher LLM temperature | `0.3` |
| `LLM_THINKING_NIGHTWATCHER` | Nightwatcher LLM thinking level (`minimal`, `low`, `medium`, `high`; Gemini `ThinkingLevel`, ignored by the Claude adapter) | `medium` (code default and Helm) |
| `LLM_MAX_TOKENS_NIGHTWATCHER` | Nightwatcher LLM max output tokens per cart step (thinking tokens count against it) | code default `8192`; Helm (`gcp.llm.nightwatcher.maxOutputTokens`) sets `16000` |
| `LLM_MAX_TOKENS_NIGHTWATCHER_ANALYSIS` | Max output tokens per analysis-loop turn (review/investigate) | `16384` (code default; not set by Helm) |

#### Nightwatcher backlog runbook

The sweep drains the pending queue itself: up to `NIGHTWATCHER_BATCH_SIZE` x `NIGHTWATCHER_MAX_BATCHES` escalations per cron fire. To discard stale entries (default: older than 7 days) before or during a large backlog, use `scripts/drain_nightwatcher_backlog.py`. It is an **age-off** tool only and does not process the live backlog.

```bash
# 1. Read-only report (default; --dry-run is implied without --execute)
REDIS_HOST=<redis-host> REDIS_PORT=6379 REDIS_PASSWORD=... python scripts/drain_nightwatcher_backlog.py --age-off-days 7
# 2. Remove stale items. Critical items are kept unless --include-critical.
#    Every removed member is first appended (0600) to a JSONL backup, so deletion is reversible.
python scripts/drain_nightwatcher_backlog.py --execute --age-off-days 7 --batch-size 25 --backup-file ./pruned.jsonl
```

The script logs the Redis target (`REDIS_URL`, or `REDIS_HOST`/`REDIS_PORT`) before doing anything. Reads are bounded (`ZRANGEBYSCORE ... LIMIT`), so it is safe to run against a live queue.

If a Shift shows `quota_exhausted`, the batch was restaged and retried next sweep. If it shows `failed` with an "exceeds the TPM burst limit" log/Slack alert, lower `NIGHTWATCHER_BATCH_SIZE`.

### Authentication & IAM (PostgreSQL 16 `darwin_iam` & Onboarding)

| Variable | Description | Default |
| --- | --- | --- |
| `DEX_ENABLED` | Enable Dex OIDC auth | `false` |
| `DEX_LOGIN_DISCLAIMER` | Top-level AI governance disclaimer shown on Login, Web Wizard, and Preferences modal (`dex.loginDisclaimer`) | (empty) |
| `TRUSTED_PROXY_ENABLED` | Enable trusted-proxy auth (BFF) | `false` |
| `TRUSTED_PROXY_SECRET` | Shared secret for BFF | (empty) |
| `IAM_ENABLED` | Enable PG16 `darwin_iam` authorization & onboarding (`iam.enabled`) | `false` (`true` in Helm) |
| `IAM_ENFORCE_ONBOARDING` | Gate new work & mutations on completed onboarding + governance ack (`iam.enforceOnboarding`) | `false` |
| `DARWIN_TASK_TOKEN_MODE` | D8 execution-plane `X-Darwin-Task-Token` verification mode: `off` \| `audit` \| `enforce` (`iam.taskTokenMode`; unknown values fall back to `audit`) | `audit` |
| `IAM_PG_HOST` / `IAM_PG_PORT` / `IAM_PG_DB` | PostgreSQL 16 `darwin_iam` connection settings | `localhost` / `5432` / `darwin_iam` |
| `IAM_PG_USER` / `IAM_PG_PASSWORD` | PostgreSQL 16 `darwin_iam` credentials | `darwin` / (from Secret) |
| `IAM_OCP_GROUP_SYNC_ENABLED` | Sync OpenShift Group memberships into IAM (`iam.ocpGroupSync.enabled`) | `false` (`true` in Helm) |
| `IAM_BOOTSTRAP_TEAMS` / `IAM_BOOTSTRAP_ADMINS` | Comma/JSON bootstrap teams and initial platform-admin emails (`iam.bootstrapTeams`, `iam.bootstrapAdmins`) | (empty) |
| `OIDC_REQUIRE_EMAIL_VERIFIED` | Require `email_verified=true` on JWTs (`iam.requireVerifiedEmail`: `false` only for single-connector OpenShift OAuth) | `true` |
| `OIDC_TREAT_MISSING_GROUPS_AS_EMPTY` | Treat absent/null `groups` claim as `[]` (`iam.treatMissingGroupsAsEmpty`) | `false` |
| `DARWIN_ONBOARDING_HMAC_SECRET` | Dedicated HMAC secret for Slack onboarding & admin card tokens (`iam.onboardingHmacSecretName` / `iam.onboardingHmacSecretKey`) | (fallback chain) |
| `DARWIN_ALLOW_EPHEMERAL_SLACK_HMAC` | Dev/test-only fallback to cached ephemeral HMAC secret when no Slack/onboarding secret is configured | `false` |

#### Onboarding, Slack & Outage Operational Notes

* **HMAC Secret & `onboardingHmacSecretName` Prerequisite**: Setting `iam.onboardingHmacSecretName` injects `DARWIN_ONBOARDING_HMAC_SECRET` via `secretKeyRef` (key `iam.onboardingHmacSecretKey`, default `onboarding-hmac-secret`) — with `strategy: Recreate`, deploying with `iam.onboardingHmacSecretName` set before the Secret exists causes `CreateContainerConfigError`, so create the K8s Secret **before** deploying. Setting or rotating `onboardingHmacSecretName` (or `SLACK_BOT_TOKEN` when unset) invalidates outstanding 24h onboarding CTA tokens and 30d IAM card tokens (`Signature mismatch`) and requires a manual pod restart (external Secrets are not tracked in `checksum/config`). When unset, Slack onboarding/card signing deterministically checks `DARWIN_ONBOARDING_HMAC_SECRET -> SLACK_SIGNING_SECRET -> SLACK_BOT_TOKEN -> SLACK_APP_TOKEN` and fails closed in production (`RuntimeError`) unless `DARWIN_ALLOW_EPHEMERAL_SLACK_HMAC=true` is set for local dev.
* **Slack Scope & Email Identity Limitation**: Under `IAM_ENFORCE_ONBOARDING=true`, the Slack bot token **must** have `users:read.email` so `admit_slack_user` can resolve the caller's email (`:lock:` notice if missing). If a user's Slack workspace profile email differs from their IdP email, two separate `users` rows are created in `darwin_iam` and require separate onboarding.
* **Slack Approval Authority (`PrincipalContext` vs `UserContext`)**: When `IAM_ENFORCE_ONBOARDING=true`, Slack plan approvals (`_authorize_plan_decision`) evaluate `PrincipalContext` (including DB `is_platform_admin` and team/resource authority) while keeping static `SlackAccessGate` maintainer break-glass during PG16 outages; when `IAM_ENFORCE_ONBOARDING=false`, off-mode `UserContext` semantics remain unchanged.
* **Single-Pod Socket Mode Topology**: `SlackIamNotifier` background DM fan-out and interactive `chat.update` sibling card freezing rely on the single-replica `SlackChannel` Socket Mode topology (`replicas: 1`).
* **Safe Deploy Landing & Trusted-Proxy Behavior**: `/` only auto-redirects to `/workspace` when `default_view === 'workspace'` AND `(onboarding_completed_at || enforce_onboarding)` holds (preventing surprise redirects while `IAM_ENFORCE_ONBOARDING=false`). In `TrustedProxy`-only deployments (`DEX_ENABLED=false`), missing BFF identity headers surface a non-blocking unauthenticated retry notice rather than silently mounting `/ws` as anonymous.
* **PostgreSQL 16 Outage Policy (Fail-Closed Intake vs Break-Glass)**: During a PG16 outage (`iam_degraded=true`) when `IAM_ENFORCE_ONBOARDING=true`, **new event intake and conversation appends** (`POST /chat/`, WebSocket `chat`, `user_message`, `create_kargo_event`, and Slack `admit_slack_user`) intentionally **fail closed** (`503 iam_unavailable` / WS `kind="iam_unavailable"` / `:warning:` Slack notice) for **all** callers including `OBS_ADMIN_GROUPS` and `APPROVER_GROUPS`. Degraded `require_tenant_read` reads fail closed (`503 iam_unavailable` unless `OBS_ADMIN_GROUPS` break-glass applies), while `D7` shared intelligence routes (`/api/notebook`, `/api/observations`, `/api/cognitive-graph`, `/api/cortex/activity`) return `200` with tenant-scoped records stripped, and active-event operational/triage endpoints retain stateless break-glass across two distinct group scopes: `OBS_ADMIN_GROUPS`-only (`/queue/admin/*`, `require_obs_admin`, `/observations/manage/report`, `/feedback`, `/api/iam/users/{email}/bust-cache`, WS `emergency_stop`) and `OBS_ADMIN_GROUPS` + `APPROVER_GROUPS` (`/queue/{id}/{title,approve,reject,decision,close}`, Headhunter operator endpoints, WS `approve`/`approval_decision`), plus static `SlackAccessGate` maintainers on Slack `_authorize_plan_decision`.
* **Idle-Window Helm Rollout & Rollback (`G-6` & `F-25`)**: `helm/values.yaml` sets `iam.enabled: true` and `iam.enforceOnboarding: false`; under default `IAM=on, auth=off`, `is_tenancy_enforced()` is `False` (no tenant isolation until `dex` or `trustedProxy` auth is active). Once auth is active (`is_tenancy_enforced()=True`), callers resolve `PrincipalContext` even with `IAM_ENFORCE_ONBOARDING=false` and PG16/Redis gates tenant reads (`503 iam_unavailable` when down unless `OBS_ADMIN_GROUPS` break-glass applies). Roll out Brain **before** `gemini-sidecar` (`/queue/active/sidecar`), and roll out `iam.enforceOnboarding: true` during an idle event window so `schema_v2` / additive one-way `schema_v3` (`teams.slack_channel_id` + `uq_teams_slack_channel_id`) settle cleanly. Runtime flag rollback (`iam.enforceOnboarding: false`) needs only a Deployment restart (`strategy: Recreate`).
* **Team Slack Channel Fallback (`G-1`) & Legacy Schedules (`G-3`)**: Automated `team` events post to `teams.slack_channel_id` and fall back to `#darwin-infra` (`SLACK_INFRA_CHANNEL`) when unset (`private` events never post to shared channels; `global` events use `#darwin-infra`). Pre-existing TimeKeeper schedules lacking `workspace_scope` default to `global` under `G-3` inference — re-create them under a team/private scope or have a `platform_admin` modify/delete them.
* **Execution-Plane Auth (`X-Darwin-Task-Token`) & `D8` Edge Perimeter (`VMER-2507`)**: Ephemeral TaskRun sidecar callbacks authenticate to Brain's `D8` dual-mode endpoints with task-scoped `X-Darwin-Task-Token` headers (bootstrapped via single-use `DARWIN_REG_NONCE` and `reconnect_token` on `WS /agent/ws`), governed by `DARWIN_TASK_TOKEN_MODE` (`off` | `audit` | `enforce`, default `audit`). In `audit` (and `off`), legacy headerless internal sidecar requests (including CGNAT `100.64.0.0/10` pod IPs, logged with `[Audit]` and tracked via `darwin_task_token_missing_total` on `GET /api/iam/health`) remain permitted while sidecars roll out; once `enforce` is active, tokenless `D8` callbacks fail with `401` (and missing WS nonces close `4003`). In all active modes (`audit` and `enforce`), Brain rejects external or missing-client headerless requests (`X-Forwarded-*`/`Forwarded`/non-private/missing `client.host`) and any external request carrying `X-Darwin-Task-Token` with `401`, returns a uniform `404` on unauthorized, cross-event, or unscheduled `private` event access on `D8` and tenant item routes (without an active `agent_registry` binding for headerless `private` callbacks), and enforces authenticated RBAC whenever `Authorization`, `X-BFF-Token`, or `X-Forwarded-Email` is supplied (see [architecture.md](architecture.md) for the `audit -> enforce` rollout runbook). `networkPolicy.brain` (`helm/templates/networkpolicy-brain.yaml`) restricts Brain ingress to Brain/ephemeral-agent/Dex pods, enabled Route/Ingress controllers, and `allowedNamespaces`, failing closed at Helm render if `trustedProxy.existingSecret` lacks `allowedNamespaces` (list the release namespace if BFF is co-located) or `ingress.enabled=true` lacks `ingressNamespaceLabels`; `helm/templates/route.yaml` rejects `route.tls.termination=passthrough` when IAM/Dex/TrustedProxy is enabled. Keep internal paths network-isolated from external ingress (`/queue/active/sidecar`, `/events/{id}/{document,tamper}`, `/queue/{id}/{turns,plan-step,approval}`, `/api/journal/*`, `/topology/{service/*,mermaid}`, `WS /agent/ws`), and ensure `openshift-gitops` Route manifests strip inbound `X-Darwin-Task-Token` (`spec.httpHeaders.actions.request` `Delete` `X-Darwin-Task-Token`) and NGINX Ingress strips it (`nginx.ingress.kubernetes.io/configuration-snippet: 'proxy_set_header X-Darwin-Task-Token "";'`).

### Slack

| Variable | Description | Default |
| --- | --- | --- |
| `SLACK_BOT_TOKEN` | Slack bot OAuth token | (optional) |
| `SLACK_APP_TOKEN` | Slack app-level token (Socket Mode) | (optional) |

### Jira Incidents (Nightwatcher)

| Variable | Description | Default |
| --- | --- | --- |
| `JIRA_INCIDENT_PROJECT_KEY` | Jira project key for incidents | (required if Jira incidents enabled) |
| `JIRA_INCIDENT_SEVERITY_FIELD` | Jira custom field ID for severity | (empty) |
| `JIRA_INCIDENT_PLATFORMS` | Comma-separated platform labels | (empty) |
| `JIRA_INCIDENT_PRIORITIES` | Comma-separated priority names | (empty) |
| `JIRA_INCIDENT_STATUSES` | Comma-separated valid statuses | `New,Closed` |
| `JIRA_INCIDENT_LABEL_FILTER` | Label filter for listing incidents | (empty) |

Uses the same `JIRA_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` credentials as Headhunter Jira. Helm block: `jira.incident.enabled` (nested under `jira.enabled`).

### Ephemeral Agents

| Variable | Description | Default |
| --- | --- | --- |
| `TEKTON_EVENTLISTENER_URL` | Tekton EventListener URL for spawning | (required if enabled) |
| `EPHEMERAL_SPAWN_DEADLINE_SEC` | Absolute ceiling for spawn wait | `300` |
| `EPHEMERAL_POLL_INTERVAL_SEC` | Seconds between K8s pod status polls | `10` |
| `EPHEMERAL_STALL_TIMEOUT_SEC` | No-progress threshold before prune | `60` |
| `EPHEMERAL_INFRA_DEFER_SEC` | Seconds to defer when Tekton infra is unavailable | `120` |

Helm block: `ephemeralAgents.spawnDeadlineSec`, `ephemeralAgents.pollIntervalSec`, `ephemeralAgents.stallTimeoutSec`, `ephemeralAgents.infraDeferSec`.

### Trusted Proxy (Generic WebSocket / BFF)

| Variable | Description | Default |
| --- | --- | --- |
| `TRUSTED_PROXY_ENABLED` | Enable trusted-proxy WebSocket auth | `false` |
| `TRUSTED_PROXY_SECRET` | Shared secret for `X-BFF-Token` HMAC validation | (empty) |

Helm block: `trustedProxy.existingSecret` (expects only the `secret` key; `TRUSTED_PROXY_ENABLED` is hardcoded `"true"` whenever `existingSecret` is set, not read from a secret key). See [Darwin-Release-Console-Integration-Contract.md](Darwin-Release-Console-Integration-Contract.md) and [architecture.md](architecture.md).

## Passive Service Discovery

Darwin discovers services via Kubernetes annotations on Deployments:

```yaml
metadata:
  annotations:
    darwin.io/monitored: "true"
    darwin.io/gitops-repo: "https://github.com/org/repo.git"
    darwin.io/helm-path: "helm/values.yaml"
    darwin.io/service-name: "my-service"
    darwin.io/icon: "server"
```

The K8s Observer polls metrics-server for CPU/memory on annotated pods. Dependencies are inferred from Service endpoints and environment variables. Custom graph node icons are set via `darwin.io/icon`.

## CI/CD

GitHub Actions workflows handle the build pipeline:

| Workflow | Trigger | Output |
| --- | --- | --- |
| `build-push.yaml` | Push to `main` (src/, ui/, Dockerfile) | Brain image → GHCR (SHA tag + latest) |
| `build-gemini-sidecar.yaml` | Push to `main` (gemini-sidecar/) | Sidecar image → GHCR (SHA tag + latest) |
| `ci.yaml` | All pushes/PRs | pytest + UI build + helm lint |
| `helm-chart.yaml` | Push to `main` (helm/) | Helm chart → OCI registry (semver) |
| `ai-review.yaml` | PRs targeting `main`/`master` | AI code review comments + artifact (advisory, non-blocking) |

After image builds, the workflow auto-commits the new SHA tag to `helm/values.yaml` (with `[skip ci]`), which ArgoCD detects and syncs.

## External Service Credentials & Secrets

Darwin sidecars and Brain components consume credentials via standard Kubernetes Secrets mounted under `/secrets/<service>`. Below is the complete reference table for production configuration. This table additionally covers Trusted Proxy and Jira (Brain-only, not sidecar-mounted); it omits the Internal Blackboard MCPs (TeamChat, DarwinBlackboard, DarwinJournal), which are zero-credential localhost daemons documented in [README.md](README.md)'s integrations list rather than Kubernetes Secrets:

| Integration | Helm Value | Secret Type / Key(s) | Mount Path | Target Containers |
| :--- | :--- | :--- | :--- | :--- |
| **GitHub App** | `github.existingSecret` | `app-id`, optional `installation-id`, `*.pem` | `/secrets/github` | Brain, Sidecars, Ephemeral |
| **GitLab PAT** | `gitlab.existingSecret` | `token`, `host` | `/secrets/gitlab` | Brain, Sidecars, Ephemeral |
| **ArgoCD** | `argocd.existingSecret` | `server`, `auth-token` | `/secrets/argocd` | Architect, SysAdmin, Ephemeral |
| **Kargo** | `kargo.existingSecret` | `server`, `auth-token` | `/secrets/kargo` | Architect, SysAdmin, Ephemeral |
| **Remote K8s Clusters** | `remoteClusters.<name>.existingSecret` | `kubeconfig` | `/secrets/remote-clusters/<name>` | Sidecars, Ephemeral |
| **Jenkins** | `jenkinsObserver.jenkins.existingSecret` | `username`, `api-token` (URL via `JENKINS_URL` env var) | `/secrets/jenkins` | SysAdmin, Developer, Ephemeral |
| **Container Registry** | `registry.existingSecret` | `kubernetes.io/dockerconfigjson` | `/secrets/registry` | Brain, Sidecars, Ephemeral |
| **Trusted Proxy (BFF)** | `trustedProxy.existingSecret` | `secret` | Env (`TRUSTED_PROXY_*`) | Brain |
| **Jira (Headhunter)** | `jira.existingSecret` | `email`, `api-token`, `bot-account-id` | Env (`JIRA_*`) | Brain |

For detailed information on authentication flows, MCP registrations, and the sidecar credential lifecycle, see [External Service Access & MCP Architecture](README.md).

