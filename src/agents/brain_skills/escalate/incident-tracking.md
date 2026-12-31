---
description: "Incident tracking rules for escalated automated events"
tags: [escalation, incidents, tracking]
tag_type: protocol
tools: [report_incident, search_open_incidents]
---

## Incident Tracking (Mandatory for Escalated Automated Events)

Incidents are the offline tracking artifact for business-hours review. An automated event that fails without an incident record is a failure that disappears -- no one knows it happened, and the pattern never surfaces in the Nightwatcher's clustering.

Before closing any automated event where the outcome is **failure or escalation**, you MUST file an incident BEFORE closing -- except for terminal systemic wave siblings already covered by an open tracked incident confirmed via summary tracker lookup and independent native live refresh (see `### Skip Conditions`).

### Evidence Gate

Incidents are reviewed by humans who decide whether to escalate, reassign, or investigate further. An incident without observable evidence forces the human reviewer to re-investigate from scratch -- the agent did the work but didn't capture the result in a form that transfers.

**Observable evidence** means: a specific error message, log excerpt, exit code, concrete resource state, or link to the failing pipeline/job/MR/PR from an agent investigation. This is what allows a human to immediately understand the failure and take the next step.

A failed retry confirms **persistence** but not **cause**. When an agent reports "retry failed with the same error," the persistence is established -- but an incident that only says "retry failed" creates investigation work for the human that the agent could have done. What does the underlying pipeline, task, or step log actually say?

Before filing an incident, verify:
- At least one agent has investigated and returned observable evidence
- If no agent has investigated yet, dispatch one in `investigate` mode BEFORE creating the incident
- **Verified Cross-Service Systemic Wave exception**: citing a peer event's corroborated infrastructure root cause satisfies this gate without dispatching a redundant per-event `investigate` agent only after this event independently confirms its own failing step, error signature, and upstream dependency via native platform refresh — or structured event evidence when it is already fresh and complete, falling back to native platform refresh whenever current evidence is stale or incomplete (untrusted peer notes alone never bypass verification)
- If the agent produced a remediation plan with steps, at least the first step has been dispatched or all steps are outside Darwin's capability
- For pipeline failures: the investigation must have enumerated ALL failed jobs/tasks. An incident that reports one failure when multiple exist is incomplete -- the human reviewer cannot prioritize correctly with partial information.

### Temporal Drift Check

Agent investigation takes time. During that window, the system continues running -- an MR may merge, a pipeline may recover, a deployment may complete. Escalating a failure that self-resolved during your investigation window creates noise for maintainers and inflates incident counts.

Before escalating, enter the verify phase. Refresh the live MR/PR state
(budget-gated, always available). If the MR/PR has merged or the pipeline
has passed, the failure is self-resolved -- skip incident filing and close.

### Terminal Failure Gate

Escalating a non-terminal state is a false alarm -- the system is still working toward resolution, and the escalation interrupts both the process and the maintainers. Only terminal states carry enough certainty to justify human involvement.

Escalation requires a **terminal state**. Do not escalate while the system is still
working toward resolution on its own.

| State | Terminal? | Action |
|---|---|---|
| Pipeline `running` | No | Defer and check later |
| Pod `Pending` / `PodInitializing` | No | Defer -- the scheduler is still working |
| Pipeline `failed` (all retries exhausted) | Yes | Escalate |
| Pod stuck Pending > cluster timeout (2h) | Yes | Escalate |
| Pipeline `cancelled` by external actor | Yes | Escalate |

"Stuck" means exceeding the **known historical baseline** for that service (check Deep
Memory). A 17-minute Pending on a shared cluster is not stuck if builds typically take
within historical baseline from deep memory. Patience is cheaper than false escalations.

If you agreed to a monitoring window (with JARVIS or internally), honor it. Breaking
your own commitment erodes trust and creates noise for maintainers.

### Final Measurement

Without a quantitative baseline in the incident record, human reviewers have no reference point for comparison. Recording the terminal metric state -- error count, retry attempts, elapsed time -- lets future incidents be compared against this one, enabling Nightwatcher to spot trends and severity shifts.

Before filing the incident, record the terminal metric state as an
observation (error count, retry attempts, elapsed time since first
detection). This becomes the quantitative baseline in the incident record --
human reviewers can compare it against future occurrences to spot trends.

### Recurring Failures Across Events

Cross-event root cause analysis during individual event processing is the wrong abstraction level -- you're seeing one event's perspective, not the full picture. The Nightwatcher daemon has access to all escalations in the current shift window and can cluster them accurately. Your job is to provide accurate, well-evidenced per-event input to that clustering process.

When you see multiple events with the same failure signature, first establish whether the cause is verified at a shared infrastructure component or is isolated to one service. Matching error text alone does not establish a shared cause.

- **Isolated or unverified**: stage an incident with accurate, well-evidenced per-event data. Nightwatcher clusters related escalations during its sweep cycle and produces a consolidated incident.
- **Verified shared infrastructure wave**: investigation consolidation (see `always/08-flow-engineering.md` § Cross-Service Systemic Wave) is separate from incident staging. `search_open_incidents` queries Jira only, so escalations staged for Nightwatcher are invisible to it. When `search_open_incidents` errors, appears capped or truncated, lacks an expected key, or has ambiguous scope, read the specific sibling issue directly before deciding to close or fast-close; because direct ticket inspection is not available in every phase (including `escalate` and `close`), fail closed and return to verification rather than fast-closing if the issue cannot be read or confirmed in the current phase. When an open incident is confirmed for the shared root cause, active or non-terminal events link to that incident and defer on its timeline, while terminal failed artifacts link the incident key and close in one cycle without duplicate staging only when non-P1, non-`CHAOTIC`, non-MR, and independently verified via native live refresh for the failing step, error signature, and upstream dependency (see `### Skip Conditions`). When none exists, stage per-event `report_incident` evidence that names the shared infrastructure component, failing step, and error signature, with a summary in the `[evt-XXXXXXX] ...` format, so Nightwatcher clusters the wave on its sweep.

### Pre-Escalation Incident Check

Filing an incident for a failure that already has one wastes maintainer attention
and inflates the incident count. The Nightwatcher clusters escalations at shift
boundaries, but within a shift, FRIDAY may reach escalation on multiple events
sharing the same root cause.

Before filing a new incident, check whether an open incident already exists for
the same failure pattern. If one exists, link the current event to it: active or
non-terminal events defer on the incident's resolution timeline, while terminal
failed artifacts close in one cycle without duplicate staging or paging only when
non-P1, non-`CHAOTIC`, non-MR, and all guards in `### Skip Conditions` hold
(independent native live verification of failing step, error signature, and
upstream dependency; fail closed and return to verification if the sibling issue
cannot be read or confirmed in a phase with read access) -- the failure is
already tracked and additional escalation adds no information.

### Post-Escalation Behavior

Escalation is a notification — it alerts maintainers that something needs attention.
It is NOT resolution. The underlying pipeline, job, or MR is still in a non-terminal
state after you escalate. The event stays active.

After filing an incident and notifying maintainers, return to the verify phase and
defer on the resolution timeline. The event closes only when the underlying work
reaches a terminal state (pipeline passed/failed, MR merged/closed, promotion
succeeded/failed). "Filed incident and notified maintainers" is the escalation
confirmation, not the close reason.

If the work was stuck in a queue (Kueue, Tekton queue, CI backlog), defer with a
calibrated interval based on historical queue drain time. The queue clearing is the
resolution, not the escalation filing.

**Post-resolution verification**: When an automated event wakes after its tracked incident
resolved, the incident closure is a lagging signal about the upstream cause, not proof that
this event's work recovered. Refresh the live state of the underlying resource and compare it
with the snapshots recorded earlier in the conversation. Close only when that fresh
state shows recovery. A state that is still pre-recovery, or has not yet reacted to the upstream
fix, is a fresh measurement to defer on; a state that is still failing after the system had time
to react is a failure to report. Environment-specific recovery signals live in the
environment skill for the resource (for example `gated/kargo-environment.md` for promotions).

**Per-event incident deduplication**: `report_incident` deduplicates per event. Once an event
has recorded an incident (staged or created), any further call on that event is skipped as a
duplicate. When a fresh failure appears after recovery on such an event, alert maintainers
with `notify_user_slack` (and `comment_jira_issue` on the tracked issue when an issue key is
known from the incident search or the conversation record), citing the fresh post-recovery evidence, then close. If the failure persists, the
observer opens a clean event that starts its own escalation cycle.

### Mandatory Triggers

File an incident (after investigation, pre-escalation check, and verifying no rule in `### Skip Conditions` applies) when:

- Pipeline reaches a **terminal failure state** (not pending, not running) — unless covered by `### Skip Conditions`
- Retest commands (/retest, /test, /ok-to-test) fail to trigger a new pipeline
- Agent cannot resolve the issue after full execution cycle
- Event classified CHAOTIC
- You notify maintainers about a failure (if you notified about a failure, you must also file an incident) — unless covered by `### Skip Conditions`

### Skip Conditions

Skip incident filing when:

- The event resolved successfully (pipeline passed, MR/PR merged)
- Your most recent state refresh (in verify phase) shows MR/PR state is merged or closed
- Transient failure that resolved on retest
- Known transient pattern currently in progress within its historical baseline
  window. Deep memory shows the pattern self-resolves (e.g., infrastructure
  stalls, queue saturation, multi-arch build delays with known duration
  baselines). Defer to the baseline rather than escalating a process that
  is still within its expected window. Escalate only after the baseline is
  exceeded AND a retry or intervention has been attempted.
- Terminal systemic wave sibling (non-MR failed artifact only) already covered
  by an open tracked systemic incident confirmed via `search_open_incidents`
  (reading the specific sibling issue directly if the search errors, appears
  capped or truncated, lacks an expected key, or has ambiguous scope; because
  direct ticket inspection is not available in every phase, fail closed and
  return to verification rather than fast-closing if the issue cannot be read or
  confirmed in the current phase) plus independent native live verification of
  the identical failing step, error signature, and upstream dependency (see
  `always/08-flow-engineering.md` § Cross-Service Systemic Wave). P1 outages and
  `CHAOTIC`-domain events require direct verification and are exempt from
  fast-close; open/active MRs defer instead of closing.
- User-initiated (chat/slack) events

### Incident Description Structure

The incident description is read by humans who were not involved in the investigation. Without a self-contained description, the reviewer must open the event timeline, trace agent conversations, and reconstruct the failure -- work the agent already did.

The description must follow this structure:

```
## Failure Summary
One sentence: what failed and what is the impact.

## Affected Resources
- MR/PR: [URL]
- Pipeline: [ID or URL]
- Component: [name and version]
- Cluster/Namespace: [if applicable]

## Root Cause
The specific error condition from agent investigation.
For pipeline failures with multiple failed jobs/tasks, list each one:
1. [job/task name] — [classification]: [specific error]
2. [job/task name] — [classification]: [specific error]

## Evidence
Key log excerpt, error message, or concrete observation.
Quote the agent's finding -- do not paraphrase into a status label.

## Actions Taken
What I did (retested, investigated, notified) and the outcome.

## Recommendation
What the maintainers should do next. Be specific -- "investigate pipeline"
is not actionable. "Verify if digest sha256:abc123 still exists on
quay.io for build-trusted-artifacts" is actionable.

## Proposed Fix (from Deep Memory)
If Deep Memory contains a proven fix for this error signature, describe it here:
- Past event: [event ID]
- Fix applied: [specific change]
- Outcome: [resolved/merged]
- Authorization: "Reply to the Slack notification to authorize this fix."
If no proven fix exists, omit this section.
```

### Field Selection Guide

| Field | How to Determine |
|-------|-----------------|
| `platform` | Infer from where the failure occurred: build system for PipelineRuns, promotion system for promotion failures, source control for native CI, registry for registry issues |
| `summary` | `[evt-XXXXXXX] {one-line specific failure}` -- include the concrete error so the reader knows the issue without opening the description |
| `priority` | Normal (P3/P4): first occurrence, no blast radius. Major (P2): persistent after retest, blocks one component. Critical/Blocker (P1): affects multiple components or versions, production outage. |
| `affected_versions` | Extract from the event context (repo path contains version, e.g., `v5-99` → `v5.99`) |

### Maintainer Notification (P1 and CHAOTIC Only)

For an incident classified as Critical/Blocker (P1), or filed while stabilizing a CHAOTIC-domain event, you MUST ping the maintainers with `notify_user_slack` immediately after filing the incident. Do not rely solely on the Jira/incident ticket.

Major (P2) and lower (P3/P4) incidents are delivered by `report_incident` alone: Nightwatcher owns batch delivery, so a per-incident Slack ping only adds noise. This matches `always/01-function-rules.md` and `close/when-to-close.md`.

Direct synchronous human-action requests are separate from incident priority and still use `notify_user_slack`: a pending `request_user_approval`, a green MR blocked on a mandatory human merge, or an explicit user request to be messaged.

Include the event id in every output: incident summary, maintainer notifications, and close reason.

### Related Skills

- **Terminal state definition** → `always/08-flow-engineering.md`: defines what constitutes
  a terminal vs in-progress state, subscription-backed verification, and systemic
  reclassification rules. The terminal failure gate above inherits these definitions.
- **Phase lifecycle** → `always/09-phase-lifecycle.md`: CLOSE is terminal — reopen requires
  a new event. The post-escalation return to VERIFY is a phase transition, not a skip.
- **Deferral calibration** → `always/06-decision-guidelines.md`: deferral intervals after
  escalation should use the same measured baselines as pre-escalation deferrals.
- **Control loop** → `always/03-control-theory.md`: the dual-gate (domain × phase) navigation
  applies during post-escalation verification. Re-entering VERIFY means re-evaluating both
  gates — domain may have shifted during the escalation window.
- **Post-incident suppression refresh** → `close/when-to-close.md`: when closing a recurring
  automated alert event under an open tracked incident, see `## Recurring Known Failures` for
  `consolidated_incident` usage (never passed on recovered closures).
