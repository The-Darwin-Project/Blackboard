<!-- @ai-rules:
1. [Constraint]: Chart-specific install docs. Do not duplicate architecture details from root README.md.
2. [Pattern]: Required Values table must stay in sync with values.yaml defaults.
3. [Pattern]: Optional Integrations table must list every .enabled flag in values.yaml.
4. [Constraint]: No internal hostnames, project IDs, or credentials in examples.
-->
# Darwin Brain Helm Chart

Helm chart for deploying the Darwin Blackboard (Brain) on Kubernetes or OpenShift.

## Installation

### From OCI Registry (GHCR)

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
```

## Required Values

| Value | Description |
| :--- | :--- |
| `gcp.project` | GCP project ID for Vertex AI |
| `gcp.existingSecret` | Pre-created K8s Secret containing GCP service account JSON |

## Optional Integrations

Each integration is disabled by default and enabled via a flag + secret reference.

| Integration | Enable Flag | Secret |
| :--- | :--- | :--- |
| GitLab | `gitlab.enabled: true` | `gitlab.existingSecret` |
| ArgoCD | `argocd.enabled: true` | `argocd.existingSecret` |
| Kargo | `kargo.enabled: true` | `kargo.existingSecret` |
| Slack | `slack.enabled: true` | `slack.existingSecret` |
| GitHub App | -- | `github.existingSecret` |
| Dex OIDC | `dex.enabled: true` | Requires cert-manager |
| TimeKeeper | `timekeeper.enabled: true` | Requires `dex.enabled: true` |
| Ephemeral Agents | `ephemeralAgents.enabled: true` | Requires Tekton Triggers CRDs |
| Nightwatcher | `nightwatcher.enabled: true` | -- |
| Headhunter | `headhunter.enabled: true` | Requires `gitlab.enabled: true` |
| Headhunter Jira (Jira Missions) | `jira.enabled: true` | `jira.existingSecret` (email, api-token, bot-account-id) |
| Smartsheet Incidents | `smartsheet.incident.enabled: true` | `smartsheet.incident.existingSecret` |
| KargoObserver | `kargoObserver.enabled: true` | Requires `kargo.enabled: true` |
| Google Search | `googleSearch.enabled: true` | Sets `BRAIN_GOOGLE_SEARCH_ENABLED` |
| Cortex / JARVIS | `cortex.system2.enabled: true` | Pulse tracking via `cortex.pulseTracking`; shadow via `cortex.system2.shadow` |
| Registry Pull (runtime) | `registry.enabled: true` | `registry.existingSecret` (dockerconfigjson for agent CLIs) |
| Remote Clusters (MCP) | `remoteClusters.<name>.enabled: true` | Per-cluster kubeconfig Secret |
| Trusted Proxy (Generic WS / BFF) | Set `trustedProxy.existingSecret` | `trustedProxy.existingSecret` (key `secret` -- see [deployment.md](../docs/deployment.md)) |
| ArgoCD Observer | `argocdObserver.enabled: true` | Uses `metrics-reader` when `observer.enabled: true`, else least-privilege `argocd-secret-reader` (`secrets: get`) |
| Jenkins Observer & MCP | `jenkinsObserver.enabled: true` | `jenkinsObserver.jenkins.existingSecret` (keys `username`, `api-token`; URL via `JENKINS_URL` env var) |
| Closed-Event Archivist Worker | `archivistWorker.enabled: true` | Uses `postgres` / `archive.roles` credentials (requires PG backend) |
| Archive Cold Reads | `archive.readEnabled: true` | Uses `archive.roles.ro.existingSecret` when `archive.roles.enabled: true`, else shared PG Secret |
| Archive Least-Privilege PG16 Roles | `archive.roles.enabled: true` | `archive.roles.{rw,ro,kgRw}.existingSecret` (key `password`; or opt-in `createSecrets: true` in dev) |

## Networking

### OpenShift

An OpenShift Route is created by default (`route.enabled: true`).

### Vanilla Kubernetes

Disable the Route and enable Ingress:

```bash
helm install darwin-brain ./helm \
  --set route.enabled=false \
  --set ingress.enabled=true \
  --set ingress.hosts[0].host=darwin.your-domain.com
```

Default Ingress annotations include WebSocket timeout overrides (3600s) for `/ws` and `/agent/ws`. Adjust for non-NGINX controllers.

## Agent Sidecars

Four agent sidecars are included (Architect, SysAdmin, Developer, QE). Each supports `claude` or `agy` CLI:

```bash
--set sidecars.architect.cliType=claude
--set sidecars.architect.modelName=claude-opus-5-6
```

Every CLI selector is validated at render time (`darwin.validateSidecars` in `templates/_helpers.tpl`):
`sidecars.<role>.cliType` (enabled sidecars), `ephemeralAgents.cli` (when ephemeral agents are enabled) and every
`ephemeralAgents.roleCli.<role>` entry must be `claude` or `agy`. Anything else (e.g. a stale `gemini` override, removed
in VMER-2030) fails `helm template`/`helm install` instead of crash-looping at startup. Empty values fall back to the
default (`claude` for sidecars).

## Observers

Background observers can be enabled independently:

| Observer | Purpose | Enable Flag |
| :--- | :--- | :--- |
| ArgoCD | Application health/sync discovery -- sole health source | `argocdObserver.enabled: true` |
| Kargo | Promotion failure/recovery detection | `kargoObserver.enabled: true` |
| TimeKeeper | Scheduled task execution | `timekeeper.enabled: true` |
| Nightwatcher | Shift consolidation (cron-based) | `nightwatcher.enabled: true` |
| Headhunter Jira | Jira mission polling | `jira.enabled: true` |

### Multi-Instance ArgoCD Secrets & RBAC

When `argocd.enabled: true`, the chart injects `ARGOCD_SERVER`, `ARGOCD_INSECURE`, and `ARGOCD_DEFAULT_SECRET_NAME` (defaulting to `<release>-argocd` when `argocd.existingSecret` is empty) plus unconditional `POD_NAMESPACE` into Brain so the primary `openshift-gitops` instance is seeded automatically.

> **Upgrading ArgoCD Observer (Chart Default Behavior):** `argocdObserver.enabled` remains `true` by default, but K8s CRD watch has been replaced by REST/Stream discovery. Upgrades running with `argocdObserver.enabled: true` and `argocd.enabled: false` no longer discover ArgoCD applications automatically via CRD watch. Choose one of two upgrade paths:
>
> 1. Enable primary auto-seed by setting `argocd.enabled: true` with `argocd.existingSecret` and `argocd.server`.
> 2. Register ArgoCD instances via the Admin UI (`Admin -> ArgoCD`) or `POST /api/admin/argocd-instances`.

Every ArgoCD Secret referenced in the release namespace (`POD_NAMESPACE`) must carry the label `darwin.io/secret-type: argocd` and provide:

- `auth-token` (required): JWT Bearer token or account password.
- `server` (required): ArgoCD API host/URL. The Secret binds credentials to its own `server` endpoint; canonical `(scheme, host, port)` is pinned to this value to prevent host mismatches or `https -> http` downgrades, and an empty or missing `server` fails closed.
- `username` (optional): Account username for password login (defaults to `admin`).
- `token-type` (optional): `bearer` or `password`.

Only the Helm-seeded `ARGOCD_DEFAULT_SECRET_NAME` is auto-exempt from the label check, and strictly for the primary `openshift-gitops` instance slug. All other instances must reference a labeled Secret (the chart's generated `<release>-argocd` placeholder includes the label).

Newly registered ArgoCD instances default to `insecure_tls: false` (TLS verified; insecure mode is opt-in via Admin UI/API), while Helm `argocd.insecure` (`ARGOCD_INSECURE`) defaults to `true` only for the seeded primary `openshift-gitops` instance.

When `argocdObserver.enabled` or `argocd.enabled` is `true` and `observer.enabled: false`, the chart creates the release `ServiceAccount` (`<release>-brain`) and renders a dedicated namespace `Role` and `RoleBinding` named `<release>-argocd-secret-reader` granting only `secrets: ["get"]` in the release namespace (without rendering cluster-wide `cluster-reader` / `pods: delete`). When `observer.enabled: true`, `metrics-reader` and `cluster-reader` are retained and the standalone `argocd-secret-reader` resources are omitted. See [deployment.md](../docs/deployment.md#multi-instance-argocd-secret-contract--least-privilege-rbac) for the Secret manifest example.

## Behavioral Tuning

These blocks control event lifecycle behavior (no external service required):

| Block | Purpose | Key Values |
| :--- | :--- | :--- |
| `idleTimeout` | Auto-close stale chat/slack approval threads | `warningSec`, `closeSec` |
| `brain.reconcileWorkers` | ReconcileScheduler worker pool | `0` = auto-derive from source caps |
| `brain.contentBudgetTokens` | Sliding-window prompt token budget before pruning (env `BRAIN_CONTENT_BUDGET_TOKENS`, clamped to `[2000, 1000000]`) | `60000` |
| `brain.tailBudgetTokens` | Retained recent conversation tail budget in tokens (env `BRAIN_TAIL_BUDGET_TOKENS`, clamped to `[2000, brain.contentBudgetTokens]`) | `40000` |
| `brain.streamTtfbTimeoutSec` | Stream pre-substantive TTFB timeout in seconds | `600` |
| `brain.streamInterChunkTimeoutSec` | Stream sliding activity/heartbeat timeout in seconds | `60` |
| `brain.streamTotalTimeoutSec` | Stream outer runaway timeout cap in seconds | `1200` |
| `brain.httpTimeoutSec` | Gemini SDK HTTP / X-Server-Timeout cap in seconds | `1500` |
| `brain.streamSdkRetryAttempts` | Stream SDK retry attempts before Brain handling | `1` |
| `app.maxConcurrentDispatches` | Global WIP cap for local sidecar dispatches | `0` = disabled |
| `app.agentWsMode` | Sidecar WebSocket direction | `reverse` (production) or `legacy` |

## Closed-Event Archive & Least-Privilege Roles

| Value | Default | Description |
| :--- | :--- | :--- |
| `archivistWorker.enabled` | `false` | Deploys singleton `darwin-archivist` worker (`Recreate`) and sets Brain `ARCHIVIST_WORKER_EXTERNAL=true`. |
| `archive.readEnabled` | `false` | Enables Brain cold-read fallback against `darwin_events` (`ARCHIVE_READ_ENABLED`). |
| `archive.roles.enabled` | `false` | Switches archive and worker KG access from shared owner credentials to least-privilege PG16 roles. Rejects `knowledgeGraph.url` when `true`. |
| `archive.roles.createSecrets` | `false` | Opt-in dev/test Secret generation for in-chart PG only (fails closed if `postgres.host` is set). |
| `archive.roles.rw` | `user: darwin_archive_rw`, `existingSecret: ""`, `password: ""` | Worker `darwin_events` minimal-DML role (`SELECT, INSERT, UPDATE` on `closed_events`; `SELECT, INSERT` on `closed_reports` and default table privileges; no `DELETE`). |
| `archive.roles.ro` | `user: darwin_archive_ro`, `existingSecret: ""`, `password: ""` | Brain `darwin_events` `SELECT`-only role. |
| `archive.roles.kgRw` | `user: darwin_kg_rw`, `existingSecret: ""`, `password: ""` | Worker `knowledge_graph` DML+sequence role (discrete `KG_POSTGRES_*` env; required when `knowledgeGraph.enabled: true`). |

When `archive.roles.enabled: true` and `createSecrets: false`, supply three distinct pre-created Secrets (key `password`, **no trailing newline/CR/LF/NUL**) via `existingSecret` (e.g., `<archive-rw-secret>`, `<archive-ro-secret>`, `<kg-rw-secret>`). Plaintext `password` fields are rejected when `createSecrets: false` or `existingSecret` is set. See [deployment.md](../docs/deployment.md#closed-event-archive-darwin-archivist) for the rollout, external-PG checklist, rotation, and rollback runbooks.

## Full Values Reference

See [values.yaml](values.yaml) for all available configuration options with inline documentation.

## Upgrading

```bash
helm upgrade darwin-brain oci://ghcr.io/the-darwin-project/charts/darwin-brain \
  --version 1.1.0 \
  --reuse-values
```
