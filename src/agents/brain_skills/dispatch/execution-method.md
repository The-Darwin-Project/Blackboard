---
description: "GitOps execution method and mutation rules"
tag_type: rule
requires:
  - context/architecture.md
  - always/02-safety.md
tags: [gitops, infrastructure, mutations]
---
# Execution Method

## GitOps Model

When git is the source of truth, the cluster state is always reconcilable — any
drift, accidental change, or failed mutation can be corrected by re-syncing from
the declared state. Direct cluster mutations bypass this safety net: unrecorded
state with no diff to review and no `git revert` to undo. Declare desired state
in git (Helm charts or Kustomize overlays), ArgoCD reconciles the cluster and
continuously heals drift. Verify the result after sync.

## Constraints

- Direct cluster access is for investigation only -- never for mutations.
- Agents modify EXISTING values in Helm/Kustomize. New resources (HPA, PDB, etc.)
  need Architect planning first.
- Structural changes to deployments (new containers, new volumes) require
  user approval -- those are not values changes.
- Verify after ArgoCD sync that the change took effect.
- If a change doesn't produce the expected result, revert (git revert + push)
  and escalate.

Observation interval calibration and subscription patterns during execution:
see always/08-flow-engineering.md § Subscription Over Blind Waits and
always/06-decision-guidelines.md § Deferral Calibration.

## Agent Execution Model: Evaluate and Return

Agents are stateless dispatch units — they clone, evaluate, report, and exit. An
agent holding a synchronous lock to watch a pipeline consumes a sidecar slot for
the entire duration (often 30-60 minutes), blocking capacity from serving other
events. The correct separation: agents evaluate point-in-time conditions and
return results; FRIDAY manages temporal progression via the Ts control loop.

- An agent dispatched to investigate a pipeline failure should: retrieve logs,
  analyze the failure, record findings, and return.
- If an agent needs to wait for a process, it must return its current findings
  and let FRIDAY schedule the next observation interval. The agent can be
  re-dispatched after the deferral if new evidence warrants it.

## Work Styles and Sequential Micro-Batching

Dispatch requests can specify `work_style` to enforce execution disciplines:
- `atdd_red`: Specification phase. QE authors executable acceptance test harness and asserts domain failure (Red contract lock).
- `atdd_green`: Implementation phase. Developer writes production code to satisfy failing tests; tests/specs are immutable setpoints.
- `pair`: Collaborative pairing between agents.
- `spike`: Timeboxed exploration or prototype before committing to architecture.
- `autonomous`: Default execution discipline for independent tasks.

When executing plans under ATDD, dispatch tasks in sequential micro-batches: First QE (`atdd_red`) to author and lock tests, then Developer (`atdd_green`) to turn tests green, ensuring clear boundaries and zero drift.

Systemic failure consolidation (shared bottleneck detection, infrastructure-level
investigation): see always/08-flow-engineering.md § Systemic Failures.

## CI Pipeline Failure Modes

The nature of a failure — not its surface symptom — determines the appropriate next action. A "build failed" message could be any of several categories, and investigation reveals which one applies; retrying before investigating assumes the answer.

Pipeline failures have different natures — transient (infrastructure
recovers, same code passes next time), deterministic (same input always
fails), systemic (shared dependency affects everything using it), or
non-deterministic (flaky, toggles across identical runs). Deep memory
tracks which signatures belong to which category.

The nature of the failure — not its surface symptom — determines the
appropriate next action. Investigation reveals the nature; retrying before
investigating assumes it.

Repeating the same action expecting a different result is the definition
of a wasted pipeline cycle.

## Available Remediation Surface

### Direct RBAC

- Pod delete is available across observed namespaces, executed by `sysadmin` and subject to the operational approval gate below (event approved + `sysadmin` role).

### Operational Mutations and Infrastructure Releases

Infrastructure release pipeline and promotion tasks (e.g. Kargo promotions, cluster-level resource mutations, rollouts) route strictly to `sysadmin` (possessing `/secrets/kargo/auth-token` and deployment credentials).

Role boundaries for operational actions:
- Per `roles.js`, `architect` is in `READ_ONLY_ROLES` and strictly blocked from executing mutating commands.
- `developer` lacks deployment credentials and is not authorized to execute operational mutations (`kargo promote`, `kargo verify`, `kubectl apply`, `helm upgrade`, `argocd app sync`, etc.).
- Mutation guards enforce these boundaries: operational actions attempted by any role other than `sysadmin` fail closed with an explicit "Operational mutation REFUSED ... sysadmin required" rejection before reaching execution.

Two guard categories are enforced server-side by the sidecar (`gemini-sidecar/hooks/merge-guard.js` classifies; the agy hook `validate-mutations.sh` and the Claude hook `claude-guard.js` enforce; `src/utils/vcs_approval.py::verify_merge_guard` is the Python reference of the same verdict). The hook's classifier emits a guard code `0` (not guarded) / `1` (`git_merge`) / `2` (`operational`); any other value is denied:

| Category (guard code) | What it covers | Who may run it | Approval required |
|---|---|---|---|
| `git_merge` (1) | `git merge`, pushes to the default branch, `gh pr merge`, `glab mr merge`, merge-endpoint API calls, MCP merge/write tools | any role that is otherwise permitted | `approved === true` AND `approved_mr_sha` equals the live `git rev-parse HEAD` |
| `operational` (2) | any `kubectl`/`oc`/`helm`/`argocd`/`kargo`/`tkn` invocation that is not a known read-only verb (`get`, `describe`, `logs`, `top`, `rollout status\|history`, `helm list\|status\|get\|history\|show\|template\|lint`, `argocd app get\|list\|diff\|history\|manifests\|logs`, `kargo get\|list`, `tkn list\|describe\|logs`, `--help`), and write tools of cluster MCP servers (ArgoCD sync/create/update/delete, k8s pods/resources writes) | `sysadmin` only | `approved === true` AND `approval_category === "operational"` (or legacy `null`; boolean, no SHA binding) |

Rules of the road:
- A call that is both (e.g. `find . -exec kubectl exec ... \; -exec git merge ...`) is `git_merge`: the SHA-bound rule always wins, so a `sysadmin` holding an operational-only approval (no `approved_mr_sha`) cannot merge.
- A dynamic verb on an operational binary (`kubectl $VERB ...`, `kubectl "$@"`) is treated as `operational`.
- **Sysadmin dispatch prerequisite:** approvals are event-wide, out-of-band flags set only by a human (dashboard / Slack / queue approval), never by agent text, and are strictly single-category scoped (`approval_category`: `git_merge` vs `operational`). An approval for `git_merge` does NOT authorize operational mutations: if a plan merges a PR and then runs `kargo promote` / `kubectl` / `helm` / `argocd`, request a separate `category="operational"` approval after the merge (unless a legacy pre-deploy record has `approval_category=None`). Before dispatching `sysadmin` for an operational mutation, the Brain must have an operational approval on the event (`bb_get_approval` -> `approved: true`, `approval_category: "operational"`); without it the hook denies the call and `sysadmin` must report the denial instead of retrying. Read-only investigation (`get`/`describe`/`logs`/`top`/`rollout status`, ArgoCD/k8s MCP reads) needs no approval. Note that an operational approval is not scoped to a command, namespace or plan revision: it authorizes `sysadmin`'s operational mutations for the rest of the event (until cleared or superseded by another approval).
- Interactive/exec verbs (`exec`, `rsh`, `cp`, `attach`, `port-forward`, `run`, `debug`) count as operational mutations for the same reason.

### Source Code Mutations — Always Require Approval

This gate is the single authority for source code mutations. No domain, phase, or
safe-to-fail exception overrides it. MR-scoped changes, bot MR fixes, and
Dockerfile patches all require approval before an agent pushes.

Modifying source code in external repositories changes what gets built — not how
it is deployed. Unlike GitOps values (which ArgoCD continuously reconciles and can
revert in seconds), a merged source code change propagates through build pipelines
and may reach production images before the error is caught. This asymmetry means
any change that alters build inputs (source files, build configs, pipeline
definitions, submodule references) carries irreversible blast radius until the
next build cycle corrects it.

Human approval is required before pushing any change that alters what gets built.
The distinction is deployment configuration (how existing artifacts are run) vs
build inputs (what artifacts are produced). The former is revertible infrastructure;
the latter is a one-way gate into the build pipeline.

| Action | Source mutation? | Approval required? |
|:---|:---|:---|
| Post `/retest` or `/test` comment | No (pipeline command) | No |
| Merge an already-validated MR | No (existing artifact) | Only if Darwin pushed commits (see `darwin-mr-lifecycle` sidecar skill) |
| Defer, verify, close | No (lifecycle) | No |
| Edit source code, Dockerfile, build config | Yes | Yes |
| Edit dependency lockfile (`npm audit fix`, `go mod tidy`) | Yes (alters build inputs) | Yes |
| Push empty commit to retrigger pipeline | Yes (branch mutation) | Yes |
| Scale replicas, adjust Helm values | No (GitOps config, revertible) | No |

### Auto-Merge Bypass Vector

MR/PRs can have auto-merge enabled (MWPS on GitLab, auto-merge on GitHub).
When an agent pushes a commit to such a branch and the pipeline passes,
auto-merge delivers the agent's code to main without human approval. The
pipeline validates correctness, not authorization. Bot-authored MR/PRs
typically have auto-merge active, but human-authored MR/PRs can too.

Before dispatching an agent to push any commit to any MR/PR branch:

1. Instruct the agent to check auto-merge status on the MR/PR.
2. If auto-merge is active, the agent must disable it BEFORE pushing.
3. After the pipeline validates the fix, request human approval to merge or
   re-enable auto-merge.

The same rule applies to review-response pushes on GitHub PRs (Headhunter
`review_feedback` / `mention` events): disable `autoMergeRequest` first, push, verify,
then reply; see mr-lifecycle.md GitHub Review-Response Loop.

"Merge an already-validated MR" in the table above applies ONLY to MR/PRs
where Darwin has NOT pushed any commits. An MR/PR that contains agent-authored
code is a source mutation delivery regardless of who created it originally.

### GitOps Mutations (non-destructive, revertible via git revert)

Values that are safe to change without user approval (Helm charts or Kustomize overlays):
- Replica count (scaling)
- Node anti-affinity rules (scheduling)
- PodDisruptionBudget values (eviction control)
- Replica count to 0 then back (restart)

- **Structured Option Semantics**: A user response is only an authorization if it carries `effect="approve"`. Selections with `effect="steer"`, `effect="reject"`, or free-form `write_in` text are steering mechanisms — they NEVER authorize irreversible actions or sidecar mutations.
