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
export GCP_LOCATION=global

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
# When archivistWorker.enabled=true -- one darwin-archivist pod (separate label)
kubectl get pods -l app=darwin-archivist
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
| `POD_NAMESPACE` | Release namespace from `metadata.namespace` (unconditional; used by ephemeral agents and ArgoCD Secret resolution) | `darwin` |
| `ARGOCD_OBSERVER_ENABLED` | Enable pure REST/Stream ArgoCD observer supervisor | `false` (`true` in Helm) |
| `ARGOCD_SERVER` | Seed server URL for the primary `openshift-gitops` instance (when `argocd.enabled=true`) | (empty) |
| `ARGOCD_INSECURE` | Seed TLS skip-verify flag for the primary `openshift-gitops` instance | `true` |
| `ARGOCD_DEFAULT_SECRET_NAME` | Seed Secret name for the primary `openshift-gitops` instance (`argocd.existingSecret` or `<release>-argocd`) | (empty) |
| `KARGO_OBSERVER_ENABLED` | Enable Kargo promotion watcher | `false` |
| `TIMEKEEPER_ENABLED` | Enable TimeKeeper (requires DEX) | `false` |
| `TIMEKEEPER_POLL_INTERVAL` | TimeKeeper poll interval (seconds) | `30` |
| `TIMEKEEPER_MAX_PER_USER` | Max schedules per user | `10` |
| `TIMEKEEPER_MAX_TOTAL` | Max schedules system-wide | `50` |
| `LLM_MODEL_TIMEKEEPER` | TimeKeeper refiner model | `gemini-helium` |

#### Multi-Instance ArgoCD Secret Contract & Least-Privilege RBAC

> **Upgrading ArgoCD Observer (Chart Default Behavior):** `argocdObserver.enabled` remains `true` by default, but K8s CRD watch has been replaced by REST/Stream discovery. Upgrades running with `argocdObserver.enabled: true` and `argocd.enabled: false` no longer discover ArgoCD applications automatically via CRD watch. Choose one of two upgrade paths:
>
> 1. Enable primary auto-seed by setting `argocd.enabled: true` with `argocd.existingSecret` and `argocd.server`.
> 2. Register ArgoCD instances via the Admin UI (`Admin -> ArgoCD`) or `POST /api/admin/argocd-instances`.

Additional ArgoCD instances registered via the Admin API/UI reference Kubernetes Secrets in `POD_NAMESPACE` (never plaintext tokens in PostgreSQL). Each Secret must carry the label `darwin.io/secret-type: argocd` and contain:

| Key | Required | Description |
| :--- | :--- | :--- |
| `auth-token` | Yes | Static JWT Bearer token (`argocd account generate-token`) or account password |
| `server` | Yes | Canonical ArgoCD server URL or `host:port`. The Secret binds credentials to its own `server` endpoint; canonical `(scheme, host, port)` is pinned to this value (blocks host mismatch and `https -> http` downgrade), and an empty or missing `server` fails closed |
| `username` | Optional | Login username for password-based `/api/v1/session` auth (defaults to `admin`) |
| `token-type` | Optional | Explicit auth mode (`bearer` or `password`) |

Example Secret for a secondary ArgoCD instance:

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: my-team-argocd-creds
  namespace: darwin
  labels:
    darwin.io/secret-type: argocd
type: Opaque
stringData:
  server: https://argocd.example.com
  auth-token: "<jwt-or-password>"
  token-type: bearer   # optional: bearer | password
  username: admin      # optional: used only for password login
```

- **Primary-only exemption:** `ARGOCD_DEFAULT_SECRET_NAME` is auto-exempt from the `darwin.io/secret-type: argocd` label requirement **strictly** when `slug == "openshift-gitops"`. The chart's generated `<release>-argocd` placeholder Secret includes the label.
- **TLS verification default:** Newly registered instances default to `insecure_tls: false` (TLS verified; insecure mode is opt-in in the Admin UI/API). Helm's `argocd.insecure` (`ARGOCD_INSECURE`) defaults to `true` only for the seeded primary `openshift-gitops` instance.
- **Least-privilege RBAC (`argocd-secret-reader`):** When `observer.enabled=false` and `argocdObserver.enabled=true` or `argocd.enabled=true`, the Helm chart creates the `<release>-brain` `ServiceAccount`, binds it to the Brain pod, and renders a namespace-scoped `Role` and `RoleBinding` ending in `argocd-secret-reader` granting only `secrets: ["get"]` in the release namespace. Cluster-wide `cluster-reader` (`pods: delete`) is not rendered unless `observer.enabled=true`. When `observer.enabled=true`, `metrics-reader` and `cluster-reader` remain active and the standalone `argocd-secret-reader` resources are skipped.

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
| `JIRA_URL` | Jira Cloud base URL (validated by `validate_jira_base_url()`; invalid URL disables Jira head) | (required if enabled) |
| `JIRA_ALLOWED_HOSTS` | Optional comma-separated allowed Jira hostnames for `validate_jira_base_url()` (when set, must include the `JIRA_URL` host, otherwise the Jira head is disabled; with Helm `--set`, escape commas as `\,` or supply a YAML list/string via `-f values.yaml`) | (empty) |
| `HEADHUNTER_JIRA_ENABLED` | Enable autonomous Jira mission polling; set `false` when `jira.enabled=true` is used solely for incident tracking (also returns `503` on Jira mission mutation routes) | `true` |
| `JIRA_EMAIL` | Jira API user email | (required if enabled) |
| `JIRA_API_TOKEN` | Jira API token | (required if enabled) |
| `HEADHUNTER_JIRA_LABEL` | Label filter for tracked issues | `darwin` |
| `HEADHUNTER_JIRA_BOT_ACCOUNT_ID` | Bot account ID for strict JQL assignee eligibility, mention detection, and `approve`/`retry` assignee alignment (`HeadhunterJira.enabled()` returns `False` if unset) | (required if enabled) |
| `HEADHUNTER_JIRA_SKILL_<LABEL>` | Label → git raw URL for custom system prompts (HTTPS, `GITLAB_HOST`-pinned, 5m cache) | (optional) |

**Startup & TLS notes:**

- **Jira-only startup:** `should_start_headhunter()` returns `(should_start, gitlab_enabled, active_platforms)`. Headhunter starts whenever at least one of GitLab, GitHub, or Jira is validly configured (e.g., Jira alone without GitLab/GitHub logs `"Headhunter started (Jira)"`).
- **Upgrade note:** Clusters enabling `jira.enabled=true` solely for incident tracking should set `jira.headhunterEnabled: false` (`HEADHUNTER_JIRA_ENABLED=false`) because Jira mission polling starts independently of `HEADHUNTER_ENABLED`.
- **Global WIP cap:** `To Do` event creation uses `MAX_ACTIVE_EVENTS` (`app.maxActiveEvents`, default `20`); `Planning` analysis, snapshot updates, and `stalled` TTL refreshes continue when WIP is full. There is no `jira.maxActive` setting.
- **TLS verification:** Headhunter, Jira Missions, and integration Jira HTTP paths (`src/agents/headhunter_jira.py`, `src/routes/jira.py`, `src/agents/handlers_integration.py`) verify TLS via `resolve_ca_bundle()` with `follow_redirects=False`; `verify=False` is forbidden and raises `ValueError` if `GITLAB_SSL_VERIFY` disables verification. Custom `GITLAB_SSL_VERIFY` CA bundles must include public CA roots for Jira Cloud.
- **Rollback Note:** **Do NOT delete `darwin:headhunter:jira:*` keys before downgrading** (deleting them drops `event_created` holds and dismissal tombstones, causing duplicate comments/events on downgrade). Before rolling back, move any `stalled` Jira issues out of `To Do` or remove the mission label so pre-upgrade code does not re-spawn duplicate autonomous execution events.

Helm block: `jira.enabled`, `jira.existingSecret` (keys: `email`, `api-token`, `bot-account-id`), `jira.url`, `jira.allowedHosts`, `jira.headhunterEnabled`, `jira.label`, `jira.model`, `jira.skills`.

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
| `NIGHTWATCHER_STREAM_TTFB_TIMEOUT_SECONDS` | Per-call first-chunk (TTFB) timeout override for Nightwatcher Gemini 4 calls (seconds); clamped to [30, 600]. Narrows global `LLM_STREAM_TTFB_TIMEOUT_SEC` (600s) so 2 retries fit inside the 1800s batch without shrinking Brain's timeout | `300` |
| `NIGHTWATCHER_INVESTIGATION_TIMEOUT_SECONDS` | Per-investigation combined `ensure_agent` + `dispatch_to_agent` budget cap (seconds); clamped to [90, 1800] and capped below remaining batch budget minus 30s cleanup headroom (90s pre-spawn / 60s post-spawn gates) | `300` |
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
* **PostgreSQL 16 Outage Policy (Fail-Closed Intake vs Break-Glass)**: During a PG16 outage (`iam_degraded=true`) when `IAM_ENFORCE_ONBOARDING=true`, **new event intake and conversation appends** (`POST /chat/`, WebSocket `chat`, `user_message`, `create_kargo_event`, and Slack `admit_slack_user`) intentionally **fail closed** (`503 iam_unavailable` / WS `kind="iam_unavailable"` / `:warning:` Slack notice) for **all** callers including `OBS_ADMIN_GROUPS` and `APPROVER_GROUPS`. Degraded `require_tenant_read` reads fail closed (`503 iam_unavailable` unless `OBS_ADMIN_GROUPS` break-glass applies), while `D7` shared intelligence routes (`/api/notebook`, `/api/observations`, `/api/cognitive-graph`, `/api/cortex/activity`) return `200` with tenant-scoped records stripped, and active-event operational/triage endpoints retain stateless break-glass across two distinct group scopes: `OBS_ADMIN_GROUPS`-only (`/queue/admin/*`, `require_obs_admin`, `/observations/manage/report`, `/feedback`, `/api/iam/users/{email}/bust-cache`, WS `emergency_stop`, and Headhunter operator endpoints — `APPROVER_GROUPS` receives `503 iam_unavailable` when IAM is degraded) and `OBS_ADMIN_GROUPS` + `APPROVER_GROUPS` (`/queue/{id}/{title,approve,reject,decision,close}`, WS `approve`/`approval_decision`), plus static `SlackAccessGate` maintainers on Slack `_authorize_plan_decision`.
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

## Closed-Event Archive (darwin-archivist)

The `darwin-archivist` worker moves closed events from Redis into the PostgreSQL database `darwin_events`, which lives on the existing `kg-postgres` instance. Redis then becomes a 7-day warm cache, and PostgreSQL keeps every closed event permanently. Architecture is covered in [architecture.md](architecture.md#closed-event-archival-tier-warm-redis--cold-postgresql). Note that the PostgreSQL **database** `darwin_events` is unrelated to the Qdrant **collection** of the same name, which holds deep-memory vectors.

### Helm Values

| Value | Default | Purpose |
| --- | --- | --- |
| `archivistWorker.enabled` | `false` | Renders `helm/templates/archivist-deployment.yaml` (`<release>-archivist`, `replicas: 1`, `Recreate`) and sets Brain `ARCHIVIST_WORKER_EXTERNAL=true`. Rendering fails unless `postgres.enabled`, `knowledgeGraph.enabled`, or `postgres.host` is set. |
| `archivistWorker.tpmLimit` | `""` | Worker-only `LLM_TPM_LIMIT`. When empty, the code default applies. |
| `archivistWorker.livenessMaxAgeSeconds` | `300` | The liveness exec probe fails when `/tmp/.archivist_healthy` is older than this. |
| `archivistWorker.sweeperLivenessMaxAgeSeconds` | `720` | The liveness exec probe fails when `/tmp/.archivist_sweeper_healthy` is older than this (or `/tmp/.archivist_boot` is older than this while `/tmp/.archivist_sweeper_healthy` is still absent on initial sweep). |
| `archivistWorker.resources` | req `256Mi`/`100m`, lim `1Gi`/`1` | Worker container resources |
| `archive.database` | `darwin_events` | Archive PostgreSQL database (`ARCHIVE_PG_DB`). The `kg-postgres` start script creates it if missing. |
| `archive.readEnabled` | `false` | Brain `ARCHIVE_READ_ENABLED`: cold read fallback for events, reports, and the closed list |
| `archive.roles.enabled` | `false` | Enables least-privilege PG16 roles (`darwin_archive_rw`, `darwin_archive_ro`, `darwin_kg_rw`), per-role Secrets, optional `0444` file mounts on `kg-postgres`, and discrete `KG_POSTGRES_*` env on `darwin-archivist`. Rejects `knowledgeGraph.url` when `true`. |
| `archive.roles.createSecrets` | `false` | Opt-in dev/test generation of the 3 role Secrets (in-chart PG only; fails closed when `postgres.host` is set). Keep `false` in production with ExternalSecrets. |
| `archive.roles.rw.{user,existingSecret,password}` | `darwin_archive_rw` / `""` / `""` | Worker `darwin_events` minimal-DML role (`SELECT, INSERT, UPDATE` on `closed_events`; `SELECT, INSERT` on `closed_reports`; zero `DELETE`). `existingSecret` (key `password`) required when `enabled=true, createSecrets=false`. |
| `archive.roles.ro.{user,existingSecret,password}` | `darwin_archive_ro` / `""` / `""` | Brain cold-read `SELECT`-only role on `darwin_events`. `existingSecret` (key `password`) required when `enabled=true, createSecrets=false`. |
| `archive.roles.kgRw.{user,existingSecret,password}` | `darwin_kg_rw` / `""` / `""` | Worker `knowledge_graph` DML+sequence role (`SELECT, INSERT, UPDATE` + `USAGE, SELECT`). Required when `enabled=true, createSecrets=false, knowledgeGraph.enabled=true`; plaintext `password` is rejected whenever `createSecrets=false` or `existingSecret` is set (even if KG is disabled). |
| `redis.maxmemory` | `""` | When empty, Redis runs unbounded. When set (for example `"4608mb"`), Helm renders `--maxmemory <v> --maxmemory-policy noeviction`. Keep it at or below about 55–60% of the memory limit to leave fork headroom. |
| `redis.persistence.enabled` | `true` | AOF (`everysec`) plus hourly RDB, migrated once from `dump.rdb` by `files/redis-aof-migrate.sh`. |
| `redis.persistence.size` / `redis.resources` | `20Gi` / req `8Gi`/`100m`, lim `8Gi`/`6` | Memory-guaranteed `8Gi`/`8Gi` reservation (`requests.memory == limits.memory`, `Burstable` QoS due to bursty CPU limits) sized for archive headroom. The PVC is grow-only (`Prune=false`). |
| `knowledgeGraph.resources` | req `4Gi`/`250m`, lim `4Gi`/`"2"` CPU | Memory-guaranteed `4Gi`/`4Gi` reservation (`requests.memory == limits.memory`, `Burstable` QoS due to `250m` CPU request / `"2"` CPU limit) sized for the archive database load |

### Environment Variables

| Variable | Set on | Description | Default |
| --- | --- | --- | --- |
| `ARCHIVIST_WORKER_EXTERNAL` | Brain, worker | When `true`, Brain skips persisting reports, deep-memory archiving, and startup backfill; the worker owns them, and rebuilds are delegated to it. | `false` |
| `ARCHIVE_READ_ENABLED` | Brain, worker | Enables the read-only cold-read pool and breaker | `false` |
| `ARCHIVE_PG_HOST` / `ARCHIVE_PG_PORT` / `ARCHIVE_PG_DB` | Brain, worker | Archive PostgreSQL connection (Helm: `<release>-kg-postgres`) | `localhost` / `5432` / `darwin_events` |
| `ARCHIVE_PG_USER` / `ARCHIVE_PG_PASSWORD` | Brain, worker | Credentials (Stage 1 default: `darwin` from `darwin.postgresSecretName`, key `password`. Stage 2 `archive.roles.enabled=true`: Brain gets `darwin_archive_ro` via `archive.roles.ro.existingSecret`; worker gets `darwin_archive_rw` via `archive.roles.rw.existingSecret`, key `password`) | `darwin` / (empty) |
| `ARCHIVE_PG_URL` | Brain, worker | DSN that overrides `ARCHIVE_PG_*` | (unset) |
| `ARCHIVE_SWEEP_INTERVAL_S` | worker | Sweeper tick | `300` |
| `ARCHIVE_REBUILD_INTERVAL_S` | worker | Decoupled rebuild loop poll interval (min `1.0`) | `30.0` |
| `ARCHIVE_REBUILD_STREAMS` / `ARCHIVE_REBUILD_PACE_S` | worker | Concurrency of the deep-memory rebuild (clamped to 2–4) and pacing between batches | `2` / `0.5` |
| `ARCHIVIST_HEALTH_FILE` | worker | Consumer loop heartbeat (`/tmp/.archivist_healthy`); sweeper writes `/tmp/.archivist_sweeper_healthy` and startup touches `/tmp/.archivist_boot` for initial-sweep grace | `/tmp/.archivist_healthy` |
| `ARCHIVIST_SKIP_REDIS_SELFTEST` | worker | Skips the startup check (Redis >= 7.0 plus `allow-oom` `EVAL`). Use only for tests or local dev. | `false` |

The worker also receives `REDIS_*`, `QDRANT_URL`, GCP credentials, and `darwin.tenancyEnv` (`IAM_*`, `DARWIN_TASK_TOKEN_MODE`, `DEX_ENABLED`, and the `TRUSTED_PROXY_ENABLED` flag only). For Knowledge Graph writes (`knowledgeGraph.enabled=true`), Stage 1 (`archive.roles.enabled=false`) emits legacy `KG_POSTGRES_PASSWORD`/`KG_POSTGRES_URL` (`darwin`); Stage 2 (`archive.roles.enabled=true`) omits `KG_POSTGRES_URL` and emits discrete `KG_POSTGRES_HOST`, `KG_POSTGRES_PORT`, `KG_POSTGRES_DB`, `KG_POSTGRES_USER` (`darwin_kg_rw`), and `KG_POSTGRES_PASSWORD` (from `archive.roles.kgRw.existingSecret`), so `darwin-archivist` holds **zero** `darwin` owner credentials (Helm fails closed if `knowledgeGraph.url` is set while `archive.roles.enabled=true`). It does **not** receive `TRUSTED_PROXY_SECRET`, and it runs with `automountServiceAccountToken: false`.

Note: The worker requires Redis ≥ 7.0 (`allow-oom` on both Brain and worker) and PostgreSQL ≥ 12 (`plan_cache_mode=force_custom_plan`). Deep-memory rebuild state is persisted in the Redis key `darwin:archive:rebuild_cursor`.

### Rollout (Values-First, Zero-Delta GitOps)

Chart defaults are fully gated, so upgrading the chart alone changes no behavior. Steps 0–4b flip values in the `openshift-gitops` values file and nothing else; no new Secrets are needed for Stage 1 defaults (`docker-compose.yml` is unchanged). Stage 2 least-privilege PG16 role isolation (`VMER-3022`) adds three role Secrets and flips `archive.roles.enabled: true` across the two independent ArgoCD Apps below.

> **Stage 1 merge quiet-window caveat (`VMER-3022`):** Updating `helm/templates/postgres-init-configmap.yaml` (which embeds companion `20-`, `25-`, `30-`, `35-` init scripts alongside untouched `10-ensure-databases.sh`) mutates `checksum/init-config` on `kg-postgres` and triggers a ~15–45s `Recreate` restart on ArgoCD auto-sync. Verify `GET /queue/active` before merging.

0. **Pre-apply checks.**
   - Run `oc get pvc,sc -n darwin` and confirm the Redis and `kg-postgres` PVC StorageClasses (`ocs-storagecluster-ceph-rbd`, `ocs-storagecluster-cephfs`) report `allowVolumeExpansion: true`. Without it, the `20Gi` resize cannot apply.
   - Pick a quiet window of about 45s or more with no long-running events mid-dispatch (check `GET /queue/active`). The chart upgrade restarts `kg-postgres` (`Recreate`, new limits, and the `checksum/init-config` annotation) and Redis (`Recreate`, new args), and both are briefly unavailable.
   - Redis saves on `SIGTERM`. With AOF on, at most about 1s of writes can be lost.
   - The first start migrates RDB to AOF; see the AOF runbook below.
1. **Step 1: chart upgrade with defaults.** All archive flags stay off. The upgrade adds the NetworkPolicies, Redis command lockdown, PVC and limit resizes, the `darwin_events` database, and Brain `ARCHIVE_PG_*` env.
2. **Step 4a: drain.**
   - Set `archivistWorker.enabled: true` and `archive.readEnabled: true`, and leave `redis.maxmemory: ""`. Enable both flags together: the worker creates the schema, and until it does, Brain cold reads return `UNAVAILABLE`.
   - The sweeper enqueues legacy closed keys with no TTL (500 per tick) and the worker sets 7-day TTLs.
   - Watch `darwin:archive:queue`/`pending` trend toward 0, and watch `used_memory` in `INFO memory`.
3. **Step 4b: cap.** Once `used_memory` is at or below 70% of the target cap (about 3.2 GiB for `4608mb`), set `redis.maxmemory: "4608mb"`. Redis restarts with `noeviction`, and archive relief starts working at the 80% threshold.

**Stage 2a/2b Least-Privilege PG16 Cutover (`VMER-3022`, dual-App order):** `darwin-secrets` and `darwin-blackboard` are independent automated ArgoCD Applications (`sync-wave` does not order across Apps), so never merge both in one commit:

1. **Populate Vault** with distinct passwords (key `password`) for the three roles (`archive-rw`, `archive-ro`, `kg-rw`). **No trailing newline, CR, LF, or NUL bytes** are allowed: `30-ensure-least-priv-roles.sh` reads each mounted file verbatim (matching K8s `secretKeyRef`) and rejects empty, whitespace-only, or CR/LF/NUL-containing files with `[WARN]` (skipping that role without overwriting its existing hash).
2. **Pre-flight table ownership check (before Stage 2b):** Confirm existing tables in `darwin_events` and `knowledge_graph` are owned by `darwin` so `20-`/`25-` schema init and `35-` default privileges apply cleanly:
   ```sql
   SELECT tablename, tableowner FROM pg_tables WHERE schemaname='public' AND tableowner <> 'darwin';
   ```
3. **Stage 2a (`darwin-secrets` MR — merge first):** Add `ExternalSecret` resources for `darwin-blackboard-archive-rw`, `darwin-blackboard-archive-ro`, and `darwin-blackboard-kg-rw`.
4. **Verify Secret sync before Stage 2b:** Confirm 3/3 `SecretSynced` / `Ready`:
   ```bash
   oc -n darwin get externalsecret,secret darwin-blackboard-archive-rw darwin-blackboard-archive-ro darwin-blackboard-kg-rw
   ```
   If any Secret arrived **after** `kg-postgres` booted, run `oc rollout restart deploy/<release>-kg-postgres -n darwin` (projected optional Secret mounts are not hot-reloaded by the init scripts, and missing files log `[WARN]`).
5. **Stage 2b (`darwin-blackboard/values.yaml` MR — merge second):** Under `archive:`, set `roles.enabled: true`, `roles.createSecrets: false`, `roles.rw.existingSecret: "darwin-blackboard-archive-rw"`, `roles.ro.existingSecret: "darwin-blackboard-archive-ro"`, and `roles.kgRw.existingSecret: "darwin-blackboard-kg-rw"`. Any transient `28P01` during concurrent `Recreate` sync self-heals on the next 30s `maybe_ensure()` once `kg-postgres` finishes `30-`/`35-`.

**Password rotation restart order:** `ESO refreshInterval: 1h` does **not** hot-reload PostgreSQL roles or pod environment variables. Restart `kg-postgres` **immediately** after Vault rotation and ExternalSecret sync to minimize the window where an unplanned Brain/archivist pod restart reads the new Secret and hits `28P01` against the old PG hash. Wait for `Ready`, **then** restart Brain and archivist:

```bash
oc rollout restart deploy/<release>-kg-postgres -n darwin
oc rollout status deploy/<release>-kg-postgres -n darwin
oc rollout restart deploy/<release>-brain deploy/<release>-archivist -n darwin
```

**External PostgreSQL operator checklist (`postgres.host` set):** In-chart `20-`/`25-`/`30-`/`35-` init hooks do not run against external PG. Operators must manually: (1) create `darwin_events`, `knowledge_graph`, and `darwin_iam` owned by `darwin`; (2) pre-create archive/KG tables owned by `darwin` (or let `darwin` run initial DDL); (3) run `REVOKE ALL ON DATABASE ... FROM PUBLIC` on all 5 DBs (`darwin_iam`, `knowledge_graph`, `darwin_events`, `postgres`, `template1`) and `REVOKE ALL ON SCHEMA public FROM PUBLIC` inside `darwin_iam`, `darwin_events`, and `knowledge_graph`; (4) create `darwin_archive_rw`, `darwin_archive_ro`, and `darwin_kg_rw` with `LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS` and `SCRAM-SHA-256` passwords matching Vault (no trailing newlines) and revoke any inherited `pg_auth_members`; (5) apply minimal DML grants (`SELECT, INSERT, UPDATE` on `closed_events`, `SELECT, INSERT` on `closed_reports` and `darwin_events` default privileges, `SELECT`-only for `ro`, `SELECT, INSERT, UPDATE` + `USAGE, SELECT` on KG tables/sequences for `kg_rw`); and (6) rotate role passwords manually before restarting Brain/archivist.

**Stage 2 → Stage 1 rollback:** Revert `archive.roles.enabled: false` in `values.yaml` (restoring `darwin` owner credentials on Brain and archivist), then disable login on the unused least-privilege roles once pods roll out:

```sql
ALTER ROLE darwin_archive_rw NOLOGIN;
ALTER ROLE darwin_archive_ro NOLOGIN;
ALTER ROLE darwin_kg_rw NOLOGIN;
```

**Rollback after enable:** reset **both** `archivistWorker.enabled: false` **and** `redis.maxmemory: ""`. Keep `archive.readEnabled: true` so events that were already archived and have expired from Redis stay readable. If you only disable the worker, Redis keeps the cap but nothing archives or relieves memory, and it eventually OOMs.

```bash
# Redis memory / archive backlog (password comes from the pod env)
oc exec deploy/<release>-redis -n darwin -- sh -c 'redis-cli -a "$REDIS_PASSWORD" --no-auth-warning INFO memory | grep -E "used_memory:|maxmemory:"'
oc exec deploy/<release>-redis -n darwin -- sh -c 'R="redis-cli -a $REDIS_PASSWORD --no-auth-warning"; for k in queue inflight; do echo "$k $($R LLEN darwin:archive:$k)"; done; for k in pending dead deep_retry; do echo "$k $($R ZCARD darwin:archive:$k)"; done'
# Archive read health (no auth, zero I/O)
curl -s http://<brain-host>/health/archive
```

### Runbooks

- **Redis AOF migration (one-time).** Turning on AOF over an existing `dump.rdb` would start Redis empty. When there is no AOF manifest, the entrypoint atomically backs up `dump.rdb` via `dump.rdb.pre-aof.tmp` to `dump.rdb.pre-aof`, starts a temporary server with `--save "" --bind 127.0.0.1 --appendonly no` (skipping a final RDB save on `SHUTDOWN` and keeping PodIP closed to clients during migration), loads `dump.rdb` (bounded by `AOF_PING_TIMEOUT_S`, default `300s`), switches AOF on, waits for the rewrite (failing fast on `aof_last_bgrewrite_status:err`), verifies strict numeric `DBSIZE` parity accounting for keys expired during migration via `INFO stats` `expired_keys` delta (`post + max(0, exp_after - exp_before) >= pre`), executes bounded `SHUTDOWN`, writes `.aof_migrated_ok` only after a clean exit, and runs `unset REDISCLI_AUTH` before `exec redis-server`. A `720s` `startupProbe` (`periodSeconds: 10`, `failureThreshold: 72`) guards multi-GB RDB loads and migration before `livenessProbe` runs.
  - Before: record `DBSIZE`, confirm free disk is at least 2× `dump.rdb`, and test in staging.
  - After: `DBSIZE` matches, `appendonlydir/` has a manifest (`has_manifest`), and `.aof_migrated_ok` is written. `dump.rdb.pre-aof` is kept across Boot #1 (and across any failed/aborted migration) and deleted on Boot #2+ only when both `has_manifest` and `.aof_migrated_ok` are present.
  - Rollback: scale to 0, restore `dump.rdb.pre-aof` over `dump.rdb`, delete `appendonlydir/`, and deploy the previous chart.
- **Memory pressure (≥80%).** Relief runs on each sweeper tick. It atomically unlinks the oldest closed event and report pairs that already have a TTL and are not pending, until memory is at or below 70%. An ERROR log `escalate: pressure is from non-closed keys` means nothing archived is left to free: the pressure comes from active state. Investigate the key growth, or temporarily raise or clear `redis.maxmemory`. Brain logs a FlowCollector WARNING at a ratio of 0.8 or higher. `GET /health/archive` exposes the 5 archive gauges (`archive_queue`, `archive_inflight`, `archive_pending`, `archive_dead`, `archive_deep_retry`); `GET /flow/redis` (gated by `require_tenant_read`) returns the full 15-key cached `FlowCollector.redis_health` payload with zero live I/O.
- **OOM.** Archive scripts run with `allow-oom`. The worker keeps processing the list tail, and OOM or transient errors do not consume retry attempts.
- **Dead letters.** After 5 non-transient failures an id moves to `darwin:archive:dead` (ZSET, scored by time). To retry it, fix the cause, then run `ZREM darwin:archive:dead <id>` and `HDEL darwin:archive:attempts <id>`. The next sweeper tick re-enqueues the event if it still has no TTL.
- **Cold reads failing.** Check `GET /health/archive` (`read_enabled`, `worker_external`, `breaker_state`, sanitized `last_error`, `collected_at`, cached `worker` status, and `gauges`). `breaker_state: open` with `last_error` set means PostgreSQL is unreachable or the schema is missing (the worker has not run). SQLSTATEs `42501`, `28000`, and `28P01` also wedge `SchemaGuard` (and are treated as transient outages — never quarantined to `darwin:archive:dead`) until credentials/grants align. Brain then serves Redis only, and the closed list falls back to a 24h Redis scan.
- **Reports right after close.** While the worker is external, `GET /reports/{id}` can return `404` until the worker's first pass writes the report. This is expected and transient.
- **Worker restarts.** Dual-heartbeat liveness requires `/tmp/.archivist_healthy` within `livenessMaxAgeSeconds` (300s) and either `/tmp/.archivist_sweeper_healthy` within `sweeperLivenessMaxAgeSeconds` (720s) or (while `/tmp/.archivist_sweeper_healthy` is absent during initial sweep) `/tmp/.archivist_boot` within `sweeperLivenessMaxAgeSeconds` (720s). In-flight ids are recovered from `darwin:archive:inflight` at startup. Never scale the worker above 1 replica.

### Monitoring and Quotas

- **Qdrant:** the `/healthz` probes are unaffected. Alert on collection `status` other than `green` (`GET /collections/<name>`) and on Qdrant pod RSS or PVC disk above 80%. Do not use `optimizer_status` or `/sys_metrics`.
- **LLM quota:** the worker is a separate process with its own quota tracker (`archivistWorker.tpmLimit`). Its token usage, including rebuilds and report regeneration, does **not** appear in Brain's `GET /telemetry/llm`. Size the shared Vertex quota for both processes.

### Security Notes

- `networkpolicy-redis.yaml` and `networkpolicy-postgres.yaml` admit Brain and `darwin.archivistSelectorLabels` pods. `networkpolicy-qdrant.yaml` admits Brain and archivist pods only, on `qdrant.port` and `qdrant.grpcPort`. Qdrant is unauthenticated, so this policy is its only boundary.
- Redis disables `FLUSHALL`, `FLUSHDB`, and `DEBUG` (`--rename-command <cmd> ""`). Use `UNLINK`/`DEL` on specific keys instead.
- **SEC-SHARED-DB-SECRET (PostgreSQL waiver resolved by `VMER-3022`; Redis Secret remains shared):** With `archive.roles.enabled: true` (Stage 2 cutover), PostgreSQL credentials are split across `darwin` (owner, Brain `darwin_iam`/`knowledge_graph`), `darwin_archive_ro` (Brain cold reads), `darwin_archive_rw` (worker `darwin_events` minimal DML), and `darwin_kg_rw` (worker `knowledge_graph` DML+SEQ), leaving `darwin-archivist` with zero `darwin` owner credentials. **The Redis Secret remains shared** between Brain and the worker (Stage 1 default `archive.roles.enabled: false` also retains the legacy shared `kg-postgres` Secret until Stage 2 cutover). Compensating controls:
  - the NetworkPolicies above
  - Redis command lockdown
  - Brain PostgreSQL sessions with `default_transaction_read_only=on` and `statement_timeout=2000`
  - `TRUSTED_PROXY_SECRET` withheld from the worker
  - AST read-only and import guards in tests
- Archived report Markdown is stored verbatim and rendered by the same UI component as live reports, so there is no new rendering surface.

### Manual Qdrant Reindex (`scripts/reindex_qdrant.py`)

Because `networkpolicy-qdrant.yaml` admits only Brain and archivist pods, a workstation or ad-hoc pod cannot reach Qdrant directly. Run the script through one of these two paths. It defaults to dry-run; pass `--execute` to write.

```bash
# Option A -- inside the Brain pod (scripts/ is not baked into the image)
BRAIN_POD=$(oc get pod -n darwin -l app=darwin-brain -o name | head -1)
oc cp scripts/reindex_qdrant.py darwin/${BRAIN_POD#pod/}:/tmp/reindex_qdrant.py -c brain
oc exec -n darwin "$BRAIN_POD" -c brain -- python /tmp/reindex_qdrant.py            # dry-run
oc exec -n darwin "$BRAIN_POD" -c brain -- python /tmp/reindex_qdrant.py --execute

# Option B -- port-forward (tunnels via the API server/kubelet; GCP credentials needed for embeddings)
oc port-forward -n darwin svc/<release>-qdrant 6333:6333 &
QDRANT_URL=http://localhost:6333 GCP_PROJECT=<project> ./venv/bin/python scripts/reindex_qdrant.py --collection <name>
```

### Local Development

`docker compose up -d` creates `darwin_events` only on a **fresh** Postgres volume, because the init script runs once. For an existing volume, create it yourself:

```bash
docker compose exec postgres psql -U darwin -d postgres -c 'CREATE DATABASE darwin_events OWNER darwin'

# Worker (separate terminal); creates the schema on first start
export REDIS_HOST=localhost ARCHIVE_PG_HOST=localhost ARCHIVE_PG_PASSWORD=<compose-password>
ARCHIVIST_WORKER_EXTERNAL=true ARCHIVE_READ_ENABLED=true ./venv/bin/python src/archivist_worker.py

# Brain with the same flags + ARCHIVE_PG_* env
ARCHIVIST_WORKER_EXTERNAL=true ARCHIVE_READ_ENABLED=true uvicorn src.main:app --port 8000 --reload
```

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
| **ArgoCD** | `argocd.existingSecret` | Label `darwin.io/secret-type: argocd`; required `auth-token`, `server`; optional `username`, `token-type` | `/secrets/argocd` (single primary mount) & K8s API `get` (Brain multi-instance) | Brain, Architect, SysAdmin, Ephemeral |
| **Kargo** | `kargo.existingSecret` | `server`, `auth-token` | `/secrets/kargo` | Architect, SysAdmin, Ephemeral |
| **Remote K8s Clusters** | `remoteClusters.<name>.existingSecret` | `kubeconfig` | `/secrets/remote-clusters/<name>` | Sidecars, Ephemeral |
| **Jenkins** | `jenkinsObserver.jenkins.existingSecret` | `username`, `api-token` (URL via `JENKINS_URL` env var) | `/secrets/jenkins` | SysAdmin, Developer, Ephemeral |
| **Container Registry** | `registry.existingSecret` | `kubernetes.io/dockerconfigjson` | `/secrets/registry` | Brain, Sidecars, Ephemeral |
| **Trusted Proxy (BFF)** | `trustedProxy.existingSecret` | `secret` | Env (`TRUSTED_PROXY_*`) | Brain |
| **Jira (Headhunter)** | `jira.existingSecret` | `email`, `api-token`, `bot-account-id` | Env (`JIRA_*`) | Brain |

For detailed information on authentication flows, MCP registrations, and the sidecar credential lifecycle, see [External Service Access & MCP Architecture](README.md).

