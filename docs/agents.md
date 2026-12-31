<!-- @ai-rules:
1. [Constraint]: Agent capabilities table must match sidecar rules/ files and brain_skills/always/00-identity.md.
2. [Pattern]: Headhunter section must stay in sync with .cursor/rules/07-headhunter.mdc.
3. [Gotcha]: QE has no separate Python file — it's a first-class sidecar agent dispatched by Brain, with rules in qe.md.
4. [Constraint]: No internal hostnames or credentials. Open-source hygiene.
-->
# Agent System

Darwin uses 9 specialized agents plus the Brain orchestrator, communicating via the Blackboard Pattern. Each agent has a distinct role, technology, and set of capabilities.

## Agent Roster

| Agent | Role | Technology | Capabilities |
| --- | --- | --- | --- |
| **Brain** | Orchestrator | Vertex AI Pro (Gemini) | Cynefin classification, progressive skill loading, agent routing, feedback loop verification, Google Search grounding |
| **Aligner** | Truth Maintenance | In-process Python + Flash | Telemetry processing, LLM signal analysis, anomaly-triggered event creation |
| **Archivist** | Deep Memory | In-process Python + Flash | Event summarization, vector embedding (text-embedding-005), similarity search, lessons extraction |
| **Architect** | Strategy | CLI sidecar (claude/agy) | Code review, structured plans with frontmatter YAML, risk assessment. NEVER executes. |
| **SysAdmin** | Execution | CLI sidecar (claude/agy) | GitOps changes, kubectl/oc investigation, ArgoCD/Kargo management |
| **Developer** | Implementation | CLI sidecar (claude/agy) | Source code changes, feature implementation, execute actions (merge, comment, retest) |
| **QE** | Verification | CLI sidecar (claude/agy) | Test writing, test execution, verification of Developer changes |
| **Security Analyst** | Security Review | CLI sidecar (claude/agy) | Vulnerability scanning, CVE remediation assessment, security-focused code review |
| **Headhunter** | MR/PR Lifecycle | In-process Python + Flash Lite | Multi-platform VCS polling (GitLab todos + GitHub PRs), LLM-based triage and plan generation |
| **Headhunter Jira** | Jira Missions | In-process Python + Claude | Jira issue polling, BA analysis comments, approved missions → Brain events |
| **Nightwatcher** | Shift Consolidation | In-process Python + Flash | Phase-gated escalation review, batch clustering, Jira incidents, Slack shift summaries |

## Agent Dispatch

In reverse-WS mode (`AGENT_WS_MODE=reverse`), sidecars connect to the Brain and register their role. Brain dispatches tasks via four modes:

| Mode | Agents | Purpose |
| --- | --- | --- |
| `investigate` | SysAdmin, Developer | Read-only cluster/repo investigation |
| `execute` | SysAdmin | GitOps mutations (scaling, config changes) |
| `implement` | Developer + QE | Code implementation with independent QE verification |
| `test` | QE | Test-only execution |

Developer and QE are **separate first-class agents** dispatched independently. Brain decides routing based on the task mode. In `implement` mode, Brain may batch Developer steps and dispatch QE for independent verification after implementation completes.

> **Note:** In legacy dispatch mode, `developer.py` can fire Dev + QE concurrently via `asyncio.gather()` with a Flash Manager review. In reverse-WS mode (`AGENT_WS_MODE=reverse`), sidecars register by role and Brain dispatches via the AgentRegistry — there is no in-process Python QE class.

### Ephemeral Agents

On-demand Tekton TaskRun agents handle Headhunter and TimeKeeper events. The `SpawnHealthPort` Protocol (`src/adapters/spawn_health.py`) provides health-aware provisioning:

- **Pod Status Polling:** K8s pod phase checked every 10s (configurable) instead of blind timeout.
- **Terminal State Detection:** ImagePullBackOff, CrashLoopBackOff, OOMKilled trigger immediate cancel+retry.
- **Sidecar Health Probe:** HTTP health endpoint checks detect crash-after-startup scenarios.
- **Circuit Breaker:** Falls back to in-pod sidecars after 2 infrastructure failures.

The same EventListener handles prune triggers for stuck TaskRuns.

## Deep Memory (Archivist)

The Archivist archives closed events into a Qdrant vector store for institutional memory:

1. On event closure, summarizes the event via Flash LLM (symptom, root cause, fix, keywords)
2. Embeds the summary using `text-embedding-005` (768 dimensions)
3. Stores in Qdrant collection `darwin_events` with service/domain metadata
4. Brain calls `consult_deep_memory()` before routing -- if a past event scores > 0.6 similarity, it skips investigation and acts on the prior fix

### Memory Tab and Lessons

The Dashboard Memory tab provides five views:
- **Memories** -- Browse the vector store entries from deep memory
- **Lessons** -- Extracted lessons learned from past events with an LLM-powered Extract wizard (multi-select event picker, Claude-powered extraction)
- **Facts** -- Reference knowledge facts (conventions, ownership, relationships) with admin CRUD
- **Field Notes** -- FRIDAY's qualitative knowledge capture (env quirks, corrections, conventions) with inline edit/dismiss
- **Extract** -- LLM-powered lesson extraction wizard

The `VectorStore` class (`src/memory/vector_store.py`) is a lightweight async Qdrant REST wrapper (no SDK dependency).

## Structured Plan Tracking

The Architect produces plans with a frontmatter YAML header for machine-readable step tracking:

```yaml
---
plan: Replace Native Confirm with Bootstrap Modal
service: darwin-store
repository: https://github.com/The-Darwin-Project/Store.git
domain: CLEAR
risk: low
steps:
  - id: 1
    agent: developer
    mode: implement
    summary: "Add modal HTML and JS function"
    status: pending
---
```

The Brain reads the `steps:` array, batches same-agent steps, and dispatches with the correct mode. When `mode: implement` is used, the full team activates (Developer + QE).

## Headhunter (Agent 5)

The Headhunter is a multi-platform VCS automation agent that polls both GitLab and GitHub for incoming work. The platform boundary is defined by the `VcsPlatformPort` Protocol (`src/agents/headhunter_port.py`), with separate adapters for each platform.

### GitLab Platform (`headhunter_gitlab.py`)

Polls GitLab `/todos` for the Darwin bot account and classifies incoming MRs:

- **LLM Analysis:** All MRs pass through Flash Lite with the system instruction loaded from `headhunter_skills/gitlab-mr-triage.md`. The SI defines YAML frontmatter output format, domain classification (CLEAR/COMPLICATED/COMPLEX), agent assignment, risk assessment, and downstream Brain awareness.
- **Emergency Fallback:** When LLM is unavailable, `_emergency_plan()` produces a COMPLICATED/developer plan.
- Creates events with `source=headhunter` and GitLab context (MR URL, pipeline status, description).

### GitHub Platform (`headhunter_github.py`)

Polls GitHub PRs via GitHub App authentication with two discovery modes:

- **Installation Discovery (default):** Discovers all repositories accessible to the GitHub App installation. No explicit repo list needed.
- **Explicit Repo List:** Configurable via `HEADHUNTER_GITHUB_REPOS` for targeted polling.
- **Trigger Modes:** Review-requested notifications (default) or label-based (`darwin-review` label).
- **LLM Analysis:** PRs pass through Flash Lite with `headhunter_skills/github-pr-triage.md`.
- Creates events with `source=headhunter` and GitHub context (PR URL, check status, description).

Brain routes all Headhunter events identically regardless of platform origin.

## Headhunter Jira (Jira Missions)

Jira polling head coordinated inside `Headhunter` via `Headhunter._run_platform_head("jira", ...)` with its own `HeadhunterCircuitBreaker("jira")` and pure-Redis snapshot (`darwin:headhunter:snapshot:jira`, persisted as `JiraPlatformSnapshot` / `JiraMissionSnapshotItem`). Polls Jira Cloud v3 (`/rest/api/3/search/jql`) for issues strictly assigned to `HEADHUNTER_JIRA_BOT_ACCOUNT_ID` and labeled with `HEADHUNTER_JIRA_LABEL` (default `darwin`), using `escape_jql_string()` on JQL literals and cursor pagination (`nextPageToken` / `isLast`, capped at `_MAX_JQL_PAGES = 10`).

**Two-phase flow & tri-state reconciler:**

1. **Planning** issues → capped comment-tail hydration (`_hydrate_comment_tail`, `_MAX_COMMENT_HYDRATIONS_PER_CYCLE = 25` when `comment.total > len(comments)`, reversing `orderBy=-created&maxResults=50`) → Claude BA analysis → Jira comment with structured validation plan (OSS-generic fallback prompt if no skill URL matches). Issues in `event_created` or `stalled` moved back to `Planning` auto-reset to `analyzed` anchored to the bot comment.
2. **To Do** issues (human-approved) → WIP-gated (`check_flow_gate()`) Claude plan generation → Brain event with `source="headhunter"` and `subject_type="jira"`, `service=proj.lower()`, deterministic `title="{KEY}: {summary}"` (`<=100` chars, `title_source="fallback"`), nullable `JiraContext` (`TypedDict` with `extra="allow"`), and isolated `ESCALATION_SCOPE_MAP["jira"] = "jira"`.
3. **In Progress / To Do reconciliation:** Always runs (even when WIP is saturated) using a self-healing active-event dict and cold-tier `lookup_event()`. Open events stay `executing`/`waiting_approval`; archive `UNAVAILABLE` or raised exceptions hold state without false stalling; missing `event_id`, `ABSENT`, orphaned `In Progress`, or closed events (after bounded 1-shot `duplicate` recovery) transition durably to `phase="stalled"` with 7-day TTL refreshed on every poll. Uniform CAS (`_commit_issue_state` delegating to `cas_set_jira_mission_state`, using Redis `WATCH`/`MULTI` CAS with a check-then-set fallback for minimal stubs, checking `op_nonce` and dismissed tombstones) runs before `post_comment()` and `create_jira_event()`.

**Close feedback:** On abnormal closes (`ABNORMAL_CLOSE_REASONS`: `stale`, `timeout`, `idle_timeout`, `error`, `user_closed`, `force_closed`) with zero anchored Brain Jira close activity (`_has_brain_jira_close_activity`), `Headhunter._dispatch_jira_feedback()` posts a single Tier-1 AI-attributed, templated, secret-redacted interruption note via `post_interruption_feedback()` without transitioning Jira status. User closes (`POST /queue/{id}/close`) trigger feedback asynchronously via `_headhunter_close_signal.set()`.

**State:** Redis keys `darwin:headhunter:jira:{issue_key}` and 1800s (30 min) dismissed tombstones `darwin:headhunter:jira:dismissed:{issue_key}` (7-day mission TTL) accessed via the `BlackboardState` facade. Snapshot read path serves Operations Center with zero Jira HTTP calls; `Headhunter` exposes public Jira facade methods (`record_dismissed`, `clear_dismissed`, `patch_jira_mission_in_snapshot`, `dismiss_jira_mission_in_snapshot`, `trigger_poll`).

**Security & sanitization:** `validate_jira_base_url()`, `is_valid_jira_key()`, `resolve_ca_bundle()` (zero `verify=False`, `follow_redirects=False`), full untrusted-field sanitization in `format_jira_for_llm()` with explicit `max_len` caps, and `redact_secrets_only()` + sentinel defanging inside `post_comment()`.

**Skill selection:** Labels beyond the base `darwin` label map to custom system prompts via `HEADHUNTER_JIRA_SKILL_<LABEL>=<git raw url>` (5-minute cache, `GITLAB_HOST`-pinned HTTPS).

**Operations Center API:** Pure-Redis `GET /jira/missions` plus hardened `approve`/`reanalyze`/`dismiss`/`retry` actions via shared `src/routes/headhunter_operator_helpers.py` (`assert_onboarded` runs when onboarding is enforced, before RBAC/`400`; `OBS_ADMIN_GROUPS`-only degraded IAM break-glass). See [api-reference.md](api-reference.md).

**Brain skill:** `src/agents/brain_skills/source/headhunter_jira.md` loaded for Jira-sourced events (`source="headhunter"`, `subject_type="jira"`).

## Nightwatcher (Agent 6)

End-of-shift agent that batch-processes Brain escalations:

1. **Review phase:** Clusters pending escalations by root cause via Flash LLM
2. **Investigate phase:** Dispatches ephemeral agents for on-call investigations (up to `NIGHTWATCHER_DISPATCH_CAP`)
3. **Report phase:** Writes deduplicated Jira incidents and Slack shift summaries

Incidents are created via the `JiraIncidentAdapter` (`src/adapters/jira_incident.py`), which implements the `IncidentAdapterPort`. Cross-sweep extension links related escalations to existing open incidents via `extends_issue_key`. Platform stored as Jira labels; severity via custom field.

Two sweeps per day (configurable via `NIGHTWATCHER_SWEEP_CRON`, default 06:00/18:00 UTC). Lease pattern (pending → inflight → commit/requeue) for crash safety. Orphan re-injection ensures no event is silently dropped.

## Sidecar CLI Toolkit

All sidecar agents share the same base image with these CLIs pre-installed:

| CLI | Purpose | Auth |
| --- | --- | --- |
| `git` | GitOps clone, modify, commit, push | GitHub App token + GitLab PAT |
| `kubectl` | K8s investigation (get, describe, logs) | Pod ServiceAccount |
| `oc` | OpenShift CLI (superset of kubectl) | Pod ServiceAccount |
| `argocd` | ArgoCD app status, sync, diff | Admin password (Architect + SysAdmin) |
| `kargo` | Kargo projects, stages, promotions | Admin password (Architect + SysAdmin) |
| `tkn` | Tekton pipelines, runs, logs | Pod ServiceAccount |
| `helm` | Chart validation (template, lint) | N/A |
| `kustomize` | Kustomize overlay rendering, validation, and editing | N/A |
| `gh` | GitHub CLI (PRs, issues, releases) | GitHub App token |
| `glab` | GitLab CLI (MRs, pipelines, API) | GitLab PAT |
| `jq`/`yq` | JSON/YAML processing | N/A |

### MCP Servers

Sidecars expose several MCP (Model Context Protocol) servers for structured tool access:

| MCP Server | Purpose |
| --- | --- |
| **Blackboard MCP** | Read event documents, queue state, topology from the Brain |
| **Journal MCP** | Read the ops journal (temporal event history) |
| **KubeArchive MCP** | Access archived pipeline data from KubeArchive |
| **Team Chat MCP** | Agent-to-agent messaging (inbox, teammate notes) |
| **Kubernetes MCP** | Read-only K8s API access (including remote clusters) |
| **ArgoCD MCP** | ArgoCD application status and management |
| **Playwright MCP** | Browser automation for UI testing (QE) |

### Sidecar Skills (31)

Each sidecar has 31 agent skills loaded automatically based on task context. Skills are Markdown files under `gemini-sidecar/skills/` with role and mode filtering:

| Category | Skills |
| --- | --- |
| **Communication** | `darwin-comms`, `darwin-team-huddle`, `darwin-mr-conversation` |
| **GitOps** | `darwin-gitops`, `darwin-rollback`, `darwin-branch-naming`, `darwin-gitlab-ops` |
| **Investigation** | `darwin-investigate`, `darwin-pipeline-debug`, `darwin-repo-context` |
| **Planning** | `darwin-plan-template`, `darwin-code-review`, `darwin-hexagonal` |
| **MR Lifecycle** | `darwin-mr-lifecycle`, `darwin-mr-triage`, `darwin-pipelines-as-code` |
| **Implementation** | `darwin-pair-programming`, `darwin-test-strategy`, `darwin-pr-template`, `darwin-ux-patterns`, `darwin-microservice-patterns` |
| **Safety** | `darwin-dockerfile-safety` |
| **Mode Tools** | `darwin-tools-execute`, `darwin-tools-investigate`, `darwin-tools-implement`, `darwin-tools-test` |
