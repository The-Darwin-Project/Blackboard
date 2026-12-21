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

    subgraph archive [Closed-Event Archive Tier]
        ArchivistWorker["darwin-archivist - Archive Worker Deployment"]
        PG["PostgreSQL 16 - darwin_events + knowledge_graph + darwin_iam"]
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
    Redis -->|"archive queue (BLMOVE)"| ArchivistWorker
    ArchivistWorker -->|"closed_events + closed_reports"| PG
    ArchivistWorker -->|"deep memory vectors"| Qdrant
    Brain -.->|"cold read (read-only)"| PG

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

## Closed-Event Archival Tier (Warm Redis → Cold PostgreSQL)

Closed events leave Redis for a permanent PostgreSQL archive so Redis can run under a bounded `maxmemory` with `noeviction`. The tier is gated by two Helm flags, both default `false`: `archivistWorker.enabled` (Brain env `ARCHIVIST_WORKER_EXTERNAL`) and `archive.readEnabled` (`ARCHIVE_READ_ENABLED`). With both off, Brain behaves as before. For rollout, rollback, and runbooks, see [deployment.md](deployment.md#closed-event-archive-darwin-archivist).

**Naming:** `darwin_events` refers to two different stores. The **PostgreSQL database** `darwin_events` (`archive.database`) holds `closed_events` and `closed_reports`. The **Qdrant collection** `darwin_events` holds deep-memory vectors. They share only the name.

### Components

| Component | Location | Role |
| --- | --- | --- |
| `darwin-archivist` | `helm/templates/archivist-deployment.yaml`, `src/archivist_worker.py` | Singleton `Recreate` Deployment (`replicas: 1`, never scale out) running `python src/archivist_worker.py` on the Brain image, with label `app: darwin-archivist` so it never joins the Brain Service. It has no HTTP port; liveness is the mtime of `/tmp/.archivist_healthy` (`archivistWorker.livenessMaxAgeSeconds`, default 300s). |
| Archive queue consumer | `src/state/archive_consumer.py`, `archive_lua.py`, `archive_errors.py` | Drains `darwin:archive:queue`, upserts to PostgreSQL, then sets the Redis TTL. |
| Sweeper and relief | `src/state/archive_sweeper.py`, `archive_relief.py` | Backfills legacy keys that have no TTL. Also handles pressure relief, binary pruning, and deep-memory retries. |
| Deep-memory rebuild | `src/state/archive_rebuild.py`, `src/state/archive_rebuild_cursor.py`, `src/archivist_loops.py` | Independent loop (`touch_liveness=False`) streaming rebuilds from PostgreSQL without tripping liveness probes. |
| Repository and pool | `src/state/archive_pool.py`, `archive_repo*.py`, `archive_reports_pg.py` | asyncpg pool. The worker connects read-write. Brain connects read-only with a circuit breaker. |
| Schema | Pre-created by `kg-postgres` init hooks (`20-`, `25-`, owned by `darwin`); verify-first in `archive_schema.py` & `knowledge_graph.py` | Both worker and KG store verify `to_regclass` OIDs + conjunctive-`AND` single-privilege checks before running DDL. DML-only roles skip DDL; owner falls back to advisory-locked DDL on fresh DBs. |

### Write Path (Brain → Redis → Worker → PostgreSQL)

1. `_write_event_in_pipe` writes the event with a plain `SET`, which clears any TTL, and increments `doc_version`. When an event becomes `CLOSED` and the worker is external, one Lua script atomically does `ZADD NX darwin:archive:pending` and `LPUSH darwin:archive:queue`. Repeated closes coalesce into one entry.
2. The worker `BLMOVE`s each id into `darwin:archive:inflight`. The claim script `ZREM`s it from `pending` *before* the `GET`, so a re-close that lands mid-flight re-enqueues the id.
3. The worker computes `sha1` over the raw `GET` bytes. It then sanitizes the payload (strips NUL characters and lone surrogates) and upserts `closed_events` (strict `doc_version` ordering) and `closed_reports`. The report writer checks three sources in order: if PostgreSQL already has the report, it is done; otherwise it copies the legacy Redis report verbatim; otherwise it regenerates the report.
4. Deep-memory indexing runs next (`Archivist.archive_event` returns `bool`). A `False` result schedules `darwin:archive:deep_retry` after 300s and never blocks the TTL step.
5. A compare-and-set (CAS) Lua script then acts on the 4 keys (event, report, source list, attempts). If the sha1 still matches, it sets `EXPIRE` to 7 days on the event and its report. If the event changed, the script only removes the id from the list, and the newer write re-enqueues it.

All archive scripts carry `#!lua flags=allow-oom`. Brain's `LUA_COALESCE_ARCHIVE` also carries `#!lua flags=allow-oom`, so both Brain and worker require Redis ≥ 7.0. At startup the worker checks for Redis ≥ 7.0 and runs a self-test `EVAL`. Failure handling:
- Transient errors (Redis `ConnectionError`/`TimeoutError`, PostgreSQL outage) and OOM errors do not consume attempts.
- Any other error counts as one attempt. After 5 attempts the id is quarantined to `darwin:archive:dead` (ZSET).
- On OOM, the worker processes the list tail in place (`LINDEX -1`). Failures that cannot be written to Redis are held in bounded in-memory buffers until Redis recovers.

### Sweeper, Relief, and Rebuild

Every `ARCHIVE_SWEEP_INTERVAL_S` (default 300s), the sweeper does one bounded pass:
- **Backfill:** keyset-scans `darwin:event:closed` for closed events with no TTL that are neither pending nor dead. If PostgreSQL already has the same `doc_version` and the report, it sets the TTL directly. Otherwise it enqueues the id, up to 500 per tick.
- **Index trim:** removes index entries older than 7 days that are verified in PostgreSQL.
- **Binary prune:** strips binaries older than 90 days with `FOR UPDATE SKIP LOCKED` and stamps `binary_pruned_at`. The UI shows this stamp.
- **Relief:** when `used_memory/maxmemory ≥ 0.80`, it unlinks keys down to 0.70, oldest closed first, in batches of 200. It unlinks only an event and report that already have a TTL and are not pending, which means they are already in PostgreSQL. If nothing qualifies, it logs an ERROR "escalate: pressure is from non-closed keys". Relief is a no-op while `maxmemory` is unset.

`POST /queue/admin/rebuild-deep-memory` (platform admin) does not run the rebuild in Brain when the worker is external. It sets `darwin:archive:rebuild` and returns `{"status":"queued","delegated_to":"darwin-archivist"}`. The worker runs a decoupled rebuild loop (`ARCHIVE_REBUILD_INTERVAL_S` default 30s, persisted `darwin:archive:rebuild_cursor`, `touch_liveness=False`, `30s -> 300s` exponential backoff, cooperative `SIGTERM` pause) streaming `closed_events` with 2–4 paced streams (`ARCHIVE_REBUILD_STREAMS`, `ARCHIVE_REBUILD_PACE_S`). Brain's startup backfill is likewise delegated to the worker.

### Read Path (Hot → Cold)

- `get_event_lookup` reads Redis first, falls back to PostgreSQL on a miss, and returns one of 3 states (`ColdLookupStatus`): `FOUND`, `ABSENT`, or `UNAVAILABLE`. Only definite `ABSENT` misses are cached (4,096 ids for 30s); timeouts, `42P01`, `3D000`, `42501`, `28000`, and `28P01` return `UNAVAILABLE` and are never cached. `get_event` (signature unchanged) calls `get_event_lookup` and collapses `UNAVAILABLE` (and `ABSENT`) to `None`, while follow-up creators call `get_event_lookup` (`archive_cold_tier.lookup_event`) and refuse on `UNAVAILABLE`. `get_event_hot` (Redis only) is used by `/queue/closed/list` (`routes/queue.py:1010`) and cold-tier maintenance (`archive_cold_tier`), while Brain, WS, and journal read paths call `get_event` (and `get_tenant_stamps` for batch tenant stamps).
- Brain pool settings: `max_size=3`, acquire timeout 1.0s, command timeout 2.0s, `statement_timeout=2000`, `default_transaction_read_only=on`. Note `plan_cache_mode=force_custom_plan` is used (requires PostgreSQL >= 12 and a compatible pooler). A breaker moves `closed → open` (15s) `→ half_open` and allows a single probe while half-open.
- `GET /queue/closed/list` merges the PostgreSQL `summary_json` projection with recent closes from Redis. If PostgreSQL fails, it falls back to a 24h Redis scan. `GET /reports/{event_id}` falls back to `closed_reports`.
- `GET /health/archive` needs no auth and does no I/O. It returns cached pool state (`read_enabled`, `worker_external`, `breaker_state` (`closed`/`open`/`half_open`/`disabled`), sanitized class-only `last_error`), `collected_at` (last successful `FlowCollector` Redis health poll timestamp or `null`), cached `worker` status, and `gauges` (`archive_queue`, `archive_inflight`, `archive_pending`, `archive_dead`, `archive_deep_retry`).
- `POST /queue/{id}/plan-step` returns `409` on a closed event.

### Follow-Ups on Archived Events

`src/iam/authz_chat_scope.py` sets the tenant stamp:
- `resolve_chat_stamp`: a new chat or WS event requested as `global` becomes `private`.
- `resolve_followup_stamp`: the caller must be able to mutate the parent's tenant (`can_mutate_tenant_item`). A non-admin following up on a `global` parent gets `403`. Follow-ups on `private` and `team` parents keep the parent's workspace. Follow-ups on `global` or legacy unowned parents become `private:{caller}`.

`src/utils/followup_context.py` is the single context builder for REST, WS, and Slack. `sanitize_untrusted_block` strips XML fences, redacts PII, defangs `[!call:`, and caps each block at 500 and the total at 4000 characters. The result is seeded as an `actor=brain`/`action=context` turn before the user turn.

### Retention

| Data | Store | Retention |
| --- | --- | --- |
| Closed event and report | Redis | Best-effort warm cache, 7d TTL after a verified archive. Relief may evict it earlier. |
| Closed event, `summary_json`, report Markdown | PostgreSQL `darwin_events` | Permanent |
| Embedded binaries (images) | PostgreSQL `document_json` | Pruned after 90d (`binary_pruned_at`) |
| `darwin:events` index | Redis | 30d / 10k entries |

**Report availability gap:** while the worker is external, Brain does not persist the report at close. The worker writes it on its first pass, so `GET /reports/{id}` can return `404` briefly after a close.

### Observability

`FlowCollector.collect_redis_health` reads `INFO` (memory, stats, clients, persistence), the 5 archive key cardinalities (`archive_queue`, `archive_inflight`, `archive_pending`, `archive_dead`, `archive_deep_retry`), and cached worker status (`darwin:archive:worker_status`) into `self.redis_health` (keeping the `FlowSnapshot` UI schema separate). These include `memory_ratio` (`-1` when unbounded), `mem_fragmentation_ratio`, `blocked_clients`, `rejected_connections`, and `rdb_last_bgsave_status`. A WARNING is logged at ratio ≥ 0.8. `GET /health/archive` exposes the cached `worker` status and 5 `gauges` over HTTP with zero live I/O, and `GET /flow/redis` (gated by `require_tenant_read`, registered before `/flow/{event_id}`) exposes the full 15-key cached `FlowCollector.redis_health` payload with zero live I/O (defaulting via `default_redis_health()` when uninitialized).

The worker's LLM calls use a separate per-process quota tracker (`archivistWorker.tpmLimit` → `LLM_TPM_LIMIT`). That usage is **not** included in Brain's `GET /telemetry/llm`.

### PostgreSQL Database & Role Isolation (`VMER-3022`)

When `archive.roles.enabled: true` (Stage 2 cutover), PostgreSQL 16 isolates databases and privileges across four roles instead of sharing the `darwin` owner account:

| Role | Consumer | Database | Allowed Privileges | Denied |
| --- | --- | --- | --- | --- |
| `darwin` (owner) | Brain (`darwin_iam`, `knowledge_graph`), init hooks | All 3 DBs | Full owner DDL/DML | Never injected into `darwin-archivist` |
| `darwin_archive_rw` | `darwin-archivist` | `darwin_events` | `CONNECT`, `USAGE` on `public`, `SELECT, INSERT, UPDATE` on `closed_events`, `SELECT, INSERT` on `closed_reports` | Zero `DELETE`, `TRUNCATE`, DDL, report `UPDATE`; no access to `darwin_iam` or `knowledge_graph` |
| `darwin_archive_ro` | Brain cold reads | `darwin_events` | `CONNECT`, `USAGE` on `public`, `SELECT`-only on `closed_events` and `closed_reports` | Any write, DDL, or `ensure_schema()`; no access to `darwin_iam` or `knowledge_graph` |
| `darwin_kg_rw` | `darwin-archivist` KG writes | `knowledge_graph` | `CONNECT`, `USAGE` on `public`, `SELECT, INSERT, UPDATE` on `kg_entities` & `kg_relationships`, `USAGE, SELECT` on both `*_id_seq` sequences | Zero `DELETE`, DDL; no access to `darwin_iam` or `darwin_events` |

- **Companion SCLOrg init hooks (`helm/files/`):** Executed lexically on every `kg-postgres` boot under `bash -eu` with zero `exit` (non-fatal so `darwin_iam` stays up): `10-ensure-databases.sh` (untouched; creates DBs) → `20-ensure-archive-schema.sh` (pre-creates `closed_events` incl. `raw_sha1`, `closed_reports`, 8 indexes owned by `darwin`) → `25-ensure-kg-schema.sh` (pre-creates `kg_entities`, `kg_relationships`, 5 indexes, column migrations owned by `darwin`) → `30-ensure-least-priv-roles.sh` → `35-ensure-least-priv-grants.sh`.
- **Revoke-before-create `PUBLIC` lockdown:** PostgreSQL grants `PUBLIC` database `CONNECT` by default. `30-ensure-least-priv-roles.sh` atomically runs `REVOKE ALL ON DATABASE ... FROM PUBLIC` across all 5 DBs (`darwin_iam`, `knowledge_graph`, `darwin_events`, `postgres`, `template1`, using quoted `<<'EOF'` + `unnest` and `pg_database` guards) plus `REVOKE ALL ON SCHEMA public FROM PUBLIC` inside `darwin_iam` **before** creating any `LOGIN` role. Any failure sets `_DARWIN_ROLES_ABORTED=1` and skips role creation and `35-` grants non-fatally. `35-ensure-least-priv-grants.sh` independently validates identifiers/DB distinctness, requires `bool_or(has_database_privilege('public', datname, 'CONNECT')) == 'f'` across all 5 DBs, wraps every `psql` block in `BEGIN; ... COMMIT;` (skipping a DB's role grants if its `PUBLIC` reset fails), guards per-relation grants/revokes with `to_regclass(...) IS NOT NULL`, and sets `darwin_events` default privileges for `darwin_archive_rw` to `SELECT, INSERT` only (explicit `UPDATE` is granted solely on `closed_events`).
- **Role hardening & secret hygiene:** Roles are created/altered with `NOINHERIT`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOREPLICATION`, `NOBYPASSRLS`, and `SCRAM-SHA-256`, followed by revoking all pre-existing `pg_auth_members` memberships. Role passwords are never passed via `kg-postgres` pod env vars; projected Secret sources are mounted read-only at `/var/run/secrets/darwin-pg-roles` with `optional: true` and `defaultMode: 0444` (safe **only** while `kg-postgres` remains single-container — never mount on future sidecars; supports both `uid=26` and arbitrary OpenShift UIDs without `fsGroup`). `30-` reads files verbatim (rejecting empty, whitespace-only, or CR/LF/NUL-containing files with `[WARN]`) and passes passwords via PG15+ `\getenv` with `SET log_statement = 'none'`, `SET log_min_error_statement = 'panic'`, `SET log_min_duration_statement = -1`, `SET log_min_duration_sample = -1`, `SET log_transaction_sample_rate = 0`, and suppressed raw `psql` stderr. Per-role failures are isolated so one bad role file never blocks remaining roles.
- **Archivist KG env contract:** With `archive.roles.enabled: true`, `darwin-archivist` receives discrete `KG_POSTGRES_{HOST,PORT,DB,USER,PASSWORD}` only (`KG_POSTGRES_URL` omitted; Helm rejects `knowledgeGraph.url`), preventing `darwin` owner DSN leakage.
- **Verify-first schema bootstrap (OID + conjunctive `AND`):** `src/state/archive_schema.py` (`ensure_schema`) and `src/memory/knowledge_graph.py` (`KnowledgeGraphStore._ensure_initialized`) probe `to_regclass('public.<obj>')` OID overloads wrapped in `COALESCE(..., FALSE)`, `has_schema_privilege(current_user, 'public', 'USAGE')`, and **separate `AND`-joined single-privilege** `has_table_privilege` / `has_sequence_privilege` calls (comma-separated lists evaluate as `OR` in PG16, and text names raise `42P01` when absent). When `tables_ok and privs_ok`, zero DDL runs; when `tables_ok and not privs_ok`, `InsufficientPrivilegeError` (`42501`) is raised (`KnowledgeGraphStore` closes its pool cleanly before failing open); when `not tables_ok`, advisory-locked DDL runs as fallback.
- **Privilege/auth outage & wedge behavior:** `src/state/archive_outage.py` classifies `42501` (insufficient privilege), `28000` (invalid authorization), and `28P01` (invalid password) in **both** `_OUTAGE_SQLSTATES` and `_MISSING_SCHEMA_SQLSTATES` (walking wrapped `__cause__`/`__context__` chains up to depth 8). These errors never consume retry attempts or quarantine events to `darwin:archive:dead`; instead they wedge `SchemaGuard` (halting `cold_tier_ready()` half-open claim churn and failing worker liveness) and self-heal on the next 30s `maybe_ensure()` once credentials/grants align.

### Security Boundary

- **NetworkPolicies:** `networkpolicy-redis.yaml` (6379) and `networkpolicy-postgres.yaml` (5432) admit `darwin.selectorLabels` (Brain) plus `darwin.archivistSelectorLabels`. `networkpolicy-qdrant.yaml` (`darwin.qdrantSelectorLabels`, `qdrant.{port,grpcPort}`) admits only Brain and archivist pods.
- **Qdrant has no authentication.** Its only trust boundary is the in-cluster network, enforced by that NetworkPolicy.
- **Redis lockdown:** `--rename-command FLUSHALL/FLUSHDB/DEBUG ""`.
- **SEC-SHARED-DB-SECRET (PostgreSQL waiver resolved by `VMER-3022`; Redis Secret remains shared):** With `archive.roles.enabled: true`, PostgreSQL uses separate Secrets and least-privilege roles (see above); **the Redis Secret remains shared** between Brain and the worker. Compensating controls:
  - the NetworkPolicies above
  - Redis command lockdown
  - read-only Brain PostgreSQL sessions
  - `darwin.tenancyEnv`, which withholds `TRUSTED_PROXY_SECRET` from the worker (`automountServiceAccountToken: false`)
  - AST guards for read-only SQL and imports
- **Report Markdown rendering:** archived reports are stored verbatim (only NUL and surrogate scrubbing) and rendered through the same UI Markdown component as hot reports (`@uiw/react-markdown-preview`). Archiving adds no new rendering path and does not change XSS posture.

### Known Gaps

- The Slack App Home closed-event list does not read from the cold archive. Only the dashboard and REST surfaces do.
- The sweeper's `(score` keyset cursor can defer equal-score entries by one tick.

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
