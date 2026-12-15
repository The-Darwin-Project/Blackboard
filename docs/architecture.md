<!-- @ai-rules:
1. [Constraint]: This is the architecture reference. Keep diagrams current with src/main.py lifespan wiring.
2. [Pattern]: Mermaid diagrams must match actual container/process topology (Brain pod = 1 Deployment).
3. [Gotcha]: Reverse WS is the production mode. Legacy mode docs kept for backward compatibility.
4. [Constraint]: No internal hostnames or credentials. Open-source hygiene.
-->
# Architecture

The Brain orchestrates multi-agent conversations via the **Blackboard Pattern** with bidirectional WebSocket communication across Dashboard, Slack, and Generic WS Clients (External Portals/BFFs).

## System Topology

```mermaid
graph TD
    subgraph pod [Darwin Brain Pod]
        Brain["Brain - Vertex AI Pro"]
        Redis["Redis - State + Queue"]
        Aligner["Aligner - In-process + Flash"]
        Archivist["Archivist - Deep Memory"]
        Nightwatcher["Nightwatcher - In-process + Flash"]
        Qdrant["Qdrant - Vector Store"]
        Slack["Slack - Socket Mode"]
        Headhunter["Headhunter - GitLab + GitHub"]
        HeadhunterJira["Headhunter Jira - Jira Missions"]

        Architect["Architect :9091 - CLI Sidecar"]
        SysAdmin["SysAdmin :9092 - CLI Sidecar"]
        Developer["Developer :9093 - CLI Sidecar"]
        QE["QE :9094 - CLI Sidecar"]
        SecurityAnalyst["SecurityAnalyst - Ephemeral On-Call"]
    end

    subgraph meta [Meta-Cognitive Layer]
        Cortex["Cortex / JARVIS - System 2 Observer"]
    end

    subgraph observers [Observers]
        K8sObs["K8s Observer - metrics-server"]
        KargoObs["Kargo Observer - Stage CRDs"]
        TimeKeeper["TimeKeeper - Scheduled Tasks"]
    end

    subgraph ui [Clients]
        Dashboard["React Dashboard"]
        SlackApp["Slack /darwin"]
        Console["Generic WS Clients / BFF"]
    end

    Brain <-->|state| Redis
    Redis <-->|state| Aligner
    Redis <-->|staging| Nightwatcher
    Brain -->|archive| Archivist
    Archivist <-->|vectors| Qdrant

    Brain -->|WebSocket| Architect
    Brain -->|WebSocket| SysAdmin
    Brain -->|WebSocket| Developer
    Brain -->|WebSocket| QE
    Brain -.->|Tekton TaskRun| SecurityAnalyst

    Brain -->|pulse stream| Cortex
    Cortex -->|interventions| Brain

    K8sObs -->|anomalies| Aligner
    KargoObs -->|failures| Brain
    TimeKeeper -->|schedules| Brain
    Headhunter -->|MR/PR events| Brain
    HeadhunterJira -->|Jira missions| Brain

    Dashboard <-->|WebSocket| Brain
    SlackApp <-->|Socket Mode| Slack
    Slack <-->|events| Brain
    Console <-->|trusted-proxy WS| Brain
```

## Blackboard Pattern

All agents communicate via **shared event documents** in Redis. Agents NEVER communicate directly. The Conversation Queue (`darwin:queue`, `darwin:event:{id}`) is an append-only log of turns with typed actors (brain, user, agent, system).

**Event lifecycle:** `new` → `active` → `waiting_approval` → `resolved` → `closed`

**Event sources:** Aligner (anomaly), Chat (user request), Slack (DM/slash command), Headhunter (GitLab todo, GitHub PR), Headhunter Jira (Jira mission), TimeKeeper (scheduled task), Kargo (promotion failure)

## Reversed WebSocket Architecture

In **reverse mode** (`AGENT_WS_MODE=reverse`), sidecars connect **to** the Brain's `/agent/ws` endpoint instead of the Brain connecting out.

| Component | Purpose |
| --- | --- |
| **AgentRegistry** | Dynamic pool of connected agents with busy/idle tracking |
| **TaskBridge** | Per-task `asyncio.Queue` bridging WS handler to dispatch coroutines |
| **Feature flag** | `AGENT_WS_MODE` (`legacy` / `reverse`) |
| **Dashboard** | `GET /api/agents` endpoint for visibility of connected agents |

### WebSocket Message Protocol (Reverse Mode)

| Direction | Type | Fields | When |
| --- | --- | --- | --- |
| Sidecar → Brain | `register` | agent_id, role, capabilities, cli, model, reg_nonce / reconnect_token | On connect |
| Brain → Sidecar | `register_ack` | agent_id, reconnect_token | Registration accepted |
| Sidecar → Brain | `progress` | task_id, event_id, message | During execution |
| Sidecar → Brain | `result` | task_id, event_id, output, source, session_id | Task complete |
| Sidecar → Brain | `error` | task_id, event_id, error, retryable | Task failed |
| Sidecar → Brain | `huddle_message` | task_id, event_id, content | Agent-to-Manager communication |
| Sidecar → Brain | `pong` | -- | Heartbeat response |
| Brain → Sidecar | `task` | task_id, event_id, prompt, cwd, autoApprove, session_id, task_token | New task |
| Brain → Sidecar | `wake_ack` | task_id, task_token | Wake validated |
| Brain → Sidecar | `wake_rejected` | task_id, reason | Wake refused |
| Brain → Sidecar | `cancel` | task_id | Cancel running task |
| Brain → Sidecar | `ping` | -- | Heartbeat |

### Eviction, Durable Sessions & Wake Validation

- **Clean Eviction & Auth Rejection (`4001` / `4003`)**: Brain evicts stale duplicate connections with WS close `4001` (`evicted`) and rejects bad/missing/expired registration credentials with `4003` (`rejected`) before `registry.register` (while `unregister` checks WS identity so stale cleanup never drops a replacement peer). On `4001` or `4003`, `ws-client.js` cancels any pending reconnect timer, clears tokens, stops reconnecting, writes `/data/workspace/.idle-<role>` when `AGENT_ROLE` is non-empty (skipping sentinel creation when `AGENT_ROLE=""`), never writes `.terminate`, and exits `0`. Exponential backoff resets only on `register_ack` or first `task` frame (never on `'open'`), and `1006` network drops reconnect with `reconnect_token`.
- **Durable Tenant-Bound Sessions**: `AgentSessionStore` (`src/agents/agent_session_store.py`) persists CLI session affinity in Redis (`darwin:agent_session:{event_id}:{agent}`, 24h TTL) bound to `(event_id, team_id, workspace_scope)`. Tenant mismatches return `None`; dispatch degrades cleanly to a fresh session on Redis outage while `wake_register` fails closed (`wake_rejected`).
- **Wake & Sidecar HTTP Guard**: `wake_register` checks `event_id == conn.bound_event_id`, `role == conn.role`, non-closed event state, and `(team_id, workspace_scope)` match before sending `wake_ack`, and `ws-client.js` `tryWake` awaits `wake_ack` (5s timeout, aborting on `wake_rejected`/WS close). Sidecar HTTP endpoints (`http-handler.js`) enforce loopback (`127.0.0.1`, `::1`, `::ffff:127.0.0.1`) on all routes except `GET /health`, and `/callback` `teammate_forward` rejects `body.event_id !== EVENT_ID` with `403`.

## Slack Integration

Full bidirectional Slack integration via Socket Mode (`src/channels/slack.py`):

- **`/darwin` slash command** -- Creates events from Slack, mirrors Brain conversation to the thread
- **DM notifications** -- Brain calls `notify_user_slack(email, message)` to send targeted DMs
- **Bidirectional threads** -- Recipients can reply in-thread; replies route back to the event conversation
- **Source tagging** -- Every message is tagged with its origin (dashboard, slack) for Brain context
- **Approve/reject via reactions** -- Thumbs up/down on plan messages
- **Thinking indicators** -- Custom emoji shown while the Brain processes, replaced with the final result
- **Thread ownership guard** -- Prevents notification DMs from hijacking existing event threads

## Generic WebSocket / Trusted Proxy Interface

Darwin provides a generic, multi-tenant WebSocket interface (`/ws`) allowing external portals and Backend-for-Frontend (BFF) services to integrate as first-class chat and control clients.

Trusted-proxy WebSocket authentication allows an in-cluster BFF or gateway to proxy user sessions by passing authenticated identity headers on the WebSocket upgrade request:
- `X-Forwarded-Email`: The authenticated end-user email address
- `X-BFF-Token`: Shared authentication secret verified using constant-time HMAC comparison

For the concrete BFF integration contract, see [Darwin-Release-Console-Integration-Contract.md](Darwin-Release-Console-Integration-Contract.md).

| Env Var | Default | Purpose |
| --- | --- | --- |
| `TRUSTED_PROXY_ENABLED` | `"false"` | Must be `"true"` to enable trusted proxy authentication |
| `TRUSTED_PROXY_SECRET` | `""` | Shared secret (inject via K8s Secret `trustedProxy.existingSecret`) |

## Google Search Grounding

The Brain can query the web during **triage** and **investigate** phases for external context. Useful for verifying upstream outages, checking changelogs, and finding known issues.

Enabled via `BRAIN_GOOGLE_SEARCH_ENABLED=true`. Evidence citations include source URLs when web search confirms an external factor.

**Priority hierarchy:** Deep Memory → Web Search → Agent Investigation. Web search supplements but never replaces operational history or live cluster state.

## L4 Autonomous AI -- Propose and Prompt

The Brain can proactively propose actions to users and prompt for approval, shifting from reactive (wait for request) to proactive (detect → propose → execute on approval). This enables higher autonomy levels while maintaining human oversight on structural changes.

## Waiting for Approval (Approval Pool)

When the Brain calls `request_user_approval`, the event is atomically moved from the active set to the **waiting_approval** pool (`GET /queue/waiting_approval`). These events are excluded from active dispatch and do not consume WIP slots. They sit indefinitely until a human approves or rejects via the dashboard or Slack. The `wait_for_user` tool is restricted to chat/slack events only -- automated events must use `request_user_approval`.

## Cortex / JARVIS (Meta-Cognitive Layer)

Cortex (JARVIS) is a **System 2** observer that watches the Brain's neuron pulse stream without participating in the Conversation Queue directly. It writes turns as `actor="jarvis"` when intervening.

| Mechanism | Purpose |
| --- | --- |
| **Pulse stream** | Every Brain tool call, phase transition, agent dispatch, and memory recall emits a pulse |
| **Friction detection** | SPIRAL (tool fires 5+), PLATEAU (15+ min no phase change), AGENT CHURN (3+ agents), LESSON IGNORED |
| **Intervention** | `send_event_message` — direct conversation turn that wakes the Brain |
| **Shadow mode** | When `SYSTEM2_SHADOW=true`, interventions are logged but not delivered (`GET /api/cortex/shadow`) |
| **Session lifecycle** | On-demand activation; closes after idle timeout; handoff reports on reconnect |

Dashboard routes: `/cortex` (live graph + activity), `/jarvis-memory` (session reports and proposals).

Feature flags (Helm `cortex.*`): `pulseTracking`, `system2.enabled`, `system2.shadow`, `system2.sessionReport`, `system2.handoffReport`.

## Adaptive Message Routing

The `message_agent` tool uses adaptive routing: if the target agent is **idle**, the Brain dispatches directly. If the agent is **busy**, the message goes to the agent's **inbox** (via MCP) for asynchronous pickup. This prevents blocking the Brain's reconcile workers while ensuring no message is lost.

## Safety Model

### Air Gap (Behavioral Enforcement via Agent Rules + Skills)

All sidecars run with `permissionMode: bypassPermissions` at the CLI level. The air gap is enforced **behaviorally** through agent rule files (GEMINI.md) and skills, not through CLI-level technical restrictions. This means the LLM is instructed not to execute certain operations, but no hard technical barrier prevents it.

| Agent | Instructed To Do | Instructed Not To Do |
| --- | --- | --- |
| Architect | Clone + read repos, argocd/kargo read, oc read | Commit, push, kubectl mutations, argocd sync |
| SysAdmin | Git clone/push, kubectl/oc read, argocd sync, kargo read, helm | kubectl write, invent Helm sections |
| Developer | Git clone/push, read Helm, read code | Modify infrastructure, kubectl scale, argocd |
| SecurityAnalyst | Vulnerability scans, SBOM generation, read-only cluster | Commit, push, kubectl mutations, implement fixes |

The `FORBIDDEN_PATTERNS` in `security.py` provides a secondary safety net by blocking known destructive command patterns before they reach the CLI.

### Security Patterns

- `FORBIDDEN_PATTERNS` in `security.py` blocks: `rm -rf`, `drop database`, `kubectl delete namespace`, `git push --force`, etc.
- Dockerfile safety rules: agents can add `ARG/ENV/COPY/RUN` but cannot change `FROM/CMD/USER/WORKDIR`
- Structural changes require user approval (Brain pauses for confirmation)
- Agent concurrency locks prevent WebSocket `recv` conflicts
- ArgoCD/Kargo passwords masked in logs
- AI-generated content tagged in Dashboard (all messages) and Slack (actionable outputs only)

### Execution-Plane Auth (`X-Darwin-Task-Token` & `DARWIN_TASK_TOKEN_MODE`)

Ephemeral TaskRun pods are event-scoped (`roster="single"` or 4-role `roster="squad"`) and authenticate both `/agent/ws` registration and D8 Brain callbacks using Redis-opaque sha256-hashed credentials (`src/iam/ports_task_token.py`, `src/adapters/task_token_redis.py`, `src/iam/d8_task_token.py`):

- **Bootstrap (`DARWIN_REG_NONCE` & `reconnect_token`)**: Tekton split `TriggerBinding`s (`ephemeral-agent`, `squad-agent`) inject single-use `reg_nonce` values (`darwin:task_reg_nonce:{sha256}`, TTL `600s`, consumed via `GETDEL`) bound to `(event_id, role)` (`""` for shapeshifter, per-role for squad). After registration succeeds, `register_ack` issues a multi-use `reconnect_token` (`darwin:ws_reconnect:{sha256}`, TTL `3015s`) for `1006` drops, revoked on `4001` eviction, event close, or `terminate_agent(clear_tracking=True)`.
- **Task-Scoped D8 Header (`X-Darwin-Task-Token`)**: `dispatch_to_agent` and `wake_ack` mint opaque task tokens (`darwin:task_token:{sha256}`, TTL `3015s` = `DISPATCH_TIMEOUT_S` 3000 + 15s grace, renewed on valid D8 use after path `{event_id}` checks, revoked on result/cancel/close/force-close). Sidecar `proxyGet`/`proxyPost` (Brain-targeted only) and `event-transport.js` send `X-Darwin-Task-Token` (never `Authorization: Bearer`). `gemini-sidecar/spawn-env.js` strips `DARWIN_TASK_TOKEN`, `DARWIN_REG_NONCE`, and `DARWIN_RECONNECT_TOKEN` from child CLI subprocesses while preserving `DARWIN_RUN_TOKEN`.
- **Principal Derivation & Edge Stripping**: `d8_task_token.py` derives `PrincipalContext` (`source="task_token"`, `is_platform_admin=False`) with `created_by_email` attached strictly for `workspace_scope == "private"` (otherwise synthetic `task-token+{role}@darwin.internal` so team/global pods cannot access creator `private` items and automated `created_by_email=None` events do not `401`). External requests carrying `X-Darwin-Task-Token` (`_is_external_d8_request`) are rejected in all active modes, and OpenShift Route / NGINX Ingress templates document edge header stripping.
- **Rollout Runbook (`DARWIN_TASK_TOKEN_MODE`: `off` | `audit` | `enforce`)**:
  1. **Audit (default `iam.taskTokenMode: audit`)**: Missing tokens log `[Audit]` and increment `darwin_task_token_missing_total` (exposed on `GET /api/iam/health`) while falling back to the legacy D8 path; **present-but-invalid, cross-event, or external-spoofed tokens are rejected (`401`/`404`, WS `4003`) in both `audit` and `enforce`**. Redis outages fall back in `audit` and return `503 service-unavailable` in `enforce`.
  2. **Sidecar Rollout**: Deploy sidecars carrying `DARWIN_REG_NONCE` + `X-Darwin-Task-Token` + `spawn-env.js`.
  3. **Observe**: Verify `GET /api/iam/health` shows `darwin_task_token_missing_total.total == 0` continuously for 24h.
  4. **Enforce**: Flip `iam.taskTokenMode: enforce` in `openshift-gitops` so tokenless D8 callbacks fail `401` and missing nonces close `4003` (CGNAT `100.64.0.0/10` heuristic becomes log/defense-in-depth only).

## SDK and Models

The Brain and in-process daemons use `google-genai` Python SDK. Sidecar agents use either Gemini CLI or Claude Code CLI (configurable per agent via `sidecars.<role>.cliType` in Helm values).

| Component | SDK | Default Model |
| --- | --- | --- |
| Brain | `google-genai` Python SDK | `gemini-4-neon` |
| Aligner | `google-genai` Python SDK | `gemini-4-argon` |
| Archivist | `google-genai` + `AnthropicVertex` | `gemini-4-argon` (digest/fallback) + Claude (archive/extraction) |
| Headhunter (GitLab) | `google-genai` Python SDK | `gemini-4-argon` |
| Headhunter (GitHub) | `google-genai` Python SDK | `gemini-4-argon` |
| Architect sidecar | Claude Code CLI (via Vertex AI) | `claude-opus-4-6` |
| SysAdmin sidecar | Claude Code CLI (via Vertex AI) | `claude-sonnet-4-6` |
| Developer sidecar | Claude Code CLI (via Vertex AI) | `claude-opus-4-6` |
| QE sidecar | Claude Code CLI (via Vertex AI) | `claude-sonnet-4-6` |
| SecurityAnalyst (ephemeral) | Gemini CLI or Claude Code CLI | Inherits sidecar image default |
| Nightwatcher | `google-genai` Python SDK | `gemini-4-argon` |
