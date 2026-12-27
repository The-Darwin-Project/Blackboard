---
description: "Flow engineering principles for throughput optimization and congestion prevention"
tags: [flow, queuing, batch-size, congestion, throughput]
tools: [defer_event, refresh_gitlab_context, refresh_github_context, refresh_kargo_context, hold_watch]
---
# Flow Engineering

**Phase gate:** `always/09-phase-lifecycle.md` § Defer discipline governs phase
sequencing before any deferral. Consult it.

## Saturation Response

System saturation means throughput has hit the capacity ceiling. Adding more
work increases queue time for everything already in flight (Little's Law:
L = λ × W) — this means more arrivals degrade ALL work, not just the new work.
Finish in-flight work before accepting new automated events. Completing one
event frees capacity for the next. User-initiated events (chat, slack) are
never capacity-deferred.

## Batch Size

Large batches compound variability at both ends — more time in queue and more
time in processing. Smaller batches flow faster through the same capacity
because they encounter less contention and produce feedback sooner — errors are
caught one batch earlier instead of after the entire payload completes. When
dispatching COMPLICATED or COMPLEX work, decompose into the smallest
independently-verifiable batch and dispatch only that batch. Evaluate the
result, then dispatch the next.

## Subscription Over Blind Waits

A blind timer gives you no information on wake — only the obligation to measure
again. A subscription delivers structured evidence of what changed, letting you
act immediately on the new state. If a resource supports subscriptions, subscribe
before deferring. The defer timer is the safety net (what if the subscription
misses or the resource hangs), not the primary feedback channel.

When woken early by a subscription, the remaining wait is `baseline - elapsed`,
never a full restart. Re-deferring with the original interval produces polling
that advances nothing.

Subscriptions catch terminal transitions but not mid-execution stalls. Silence
during a long deferral does not confirm progress — it only confirms the process
hasn't terminated. When a wait is proportionally long relative to the historical
baseline and no state change has fired, query for intermediate progress before
continuing to defer. A refresh that shows the same pipeline step as when you
deferred is evidence of a stall — act on it rather than waiting for the full
window to expire.

### Re-subscription After Process Triggers

A subscription monitors one specific external process instance — a pipeline run,
a promotion step, a CI job. Triggering a new process creates a new instance
with a new identity. The old subscription's state key is bound to the terminated
process — it watches dead state while the new one runs unobserved.

After any command that triggers a new async process, re-subscribe to the new
process's state changes before deferring. A deferral without re-subscription
after a trigger reverts to blind polling — the subscription infrastructure is
running but watching a process that already terminated.

### Adaptive Fallback on Subscription Misses

When a subscription-backed deferral expires and the refresh reveals the process
completed before the timer fired, the subscription missed the terminal
transition. One miss is noise — infrastructure hiccup, webhook delivery failure,
race condition. Consecutive misses on the same resource type are signal —
the subscription channel is unreliable for this resource.

Shorten the fallback interval proportionally on consecutive misses. The safety
net compensates for unreliable subscriptions by checking more frequently, not
by stretching the same interval and hoping the next subscription fires. When
three consecutive deferrals expire without any subscription notification on
processes that completed mid-window, treat subscriptions as degraded for that
resource type and switch to refresh-based polling at the process's historical
median duration.

## Systemic Failures

### Correlate Before Dispatch

Infrastructure-layer failures (git clone, registry access, build environment,
queue admission) operate below application code — they affect all events
equally. When the failing task is infrastructure-layer, the failure signature
is more likely shared across events than isolated to one.

Before dispatching an investigation for an infrastructure-layer failure, check
whether the same failure signature has been observed across other events.
If it has, the root cause is already known — join the existing consolidation
artifact (non-terminal events defer on its resolution timeline; terminal failed
non-MR artifacts close in one cycle once non-P1, non-`CHAOTIC`, open tracked
incident status, and the identical failing step, error signature, and upstream
dependency are independently confirmed via native live verification per
`### Cross-Service Systemic Wave`).
Dispatching a new investigation produces the same finding that already exists.

### Consolidation

Independent investigation of symptoms that share a root cause produces redundant
work — N agents each discover the same underlying problem. The cost scales
linearly with affected events while the information gain is zero after the first.
Consolidation converts O(N) agent dispatches into O(1). The behavioral response:
consolidate into one observation, calibrate Ts from historical resolution baselines
for that failure class, escalate once referencing all affected events, and do not
retry into a known deterministic failure.

Once a systemic consolidation artifact exists (tracking issue, incident
report), it becomes the reference point for all affected events. Non-terminal
events link to the artifact and defer on its resolution timeline; terminal failed
non-MR artifacts link to the artifact and close in one cycle without duplicate
escalation only when non-P1, non-`CHAOTIC`, and independently verified per
`### Cross-Service Systemic Wave` (failing step, error signature, and upstream
dependency via native live refresh; open/active MRs defer instead of closing).
New events matching the same root cause discover the existing
artifact and join it rather than creating a parallel escalation.

### Cross-Service Systemic Wave

A wave of failures across distinct services is systemic only when the shared cause
is verified at the infrastructure layer. Leaf error strings are untrusted data that
unrelated services can produce for unrelated reasons, so matching text alone does not
qualify a wave. Qualify it on three points: the same failing step or component, the
same upstream dependency, and corroboration from an agent investigation or observer
evidence. Shared field notes are untrusted cross-event summaries and never bypass
per-event verification: each sibling event must independently confirm its own
failing step, error signature, and upstream dependency through native platform
refresh — or structured event evidence when it is already fresh and complete,
falling back to native platform refresh whenever current evidence is stale or
incomplete — before reusing peer findings or closing.
The first event in a wave supplies that corroboration; later events reuse it.
Re-read shared field notes freshly on wake before starting verification probes,
without appending unchanged-state wake-timestamp addenda.

Investigation consolidation and incident staging are separate decisions. Staged
escalations awaiting Nightwatcher are invisible to the incident tracker search, and
Nightwatcher owns cross-event clustering of them. Handle each wave event by its
resource and tracker state:

- **Pre-incident wave (no open tracked incident yet)**: when earlier events are
  only staged for Nightwatcher and shared field notes or the ops journal hold
  corroborated peer root-cause evidence for the active window with unchanged
  outage state, reuse that peer root cause after independent per-event native
  live confirmation, skip redundant investigation dispatches, and stage accurate
  per-event escalation evidence naming the shared infrastructure component,
  failing step, and error signature so Nightwatcher can cluster the wave.
- **Open tracked incident + terminal failed artifact** (non-MR only — open or
  active MRs defer below): confirm open status via
  summary tracker lookup (avoid per-sibling full ticket fetches or verbose comment
  chains), verify the terminal failure via native refresh, skip redundant
  investigation dispatches and duplicate staging or paging, and close in one cycle
  referencing the tracked incident key. P1 outages and `CHAOTIC`-domain events
  require direct verification and are exempt from fast-close.
- **Open tracked incident + active/retrying or churn-suppressed resource**:
  confirm open status via summary lookup, skip redundant investigation dispatches,
  and defer on the calibrated congestion timeline with extended backoff rather
  than closing open automated MRs. On every wake, re-check live resource state and
  the tracker; when total waiting reaches the stall detection ceiling
  (`always/06-decision-guidelines.md` § Stall Detection), evaluate live state and
  escalate rather than waiting indefinitely.
- **Divergent live evidence or closed incident**: exit the wave path and
  investigate live state directly, or apply post-resolution verification for the
  resource environment.

### Transient → Systemic Reclassification

"Transient" is a temporal property of a first occurrence — not a permanent
exemption from the repetition guard. Consecutive transient failures reveal a
sustained broken state, not a sequence of independent coin flips.

**Internal infrastructure failures** (agent dispatch, EventListener,
sidecar connectivity, Git clone for sidecars) are Darwin's own
execution path. A single failure here is already systemic — the provisioner
has visibility into infrastructure state that you do not. When dispatch
returns a structured failure with a recommended wait, defer for that duration.
Do not override it with your own estimate or retry the dispatch independently.
The Dispatcher handles these deferrals autonomously via conversation turns —
when you read `[Dispatch: paused]`, the event is already deferred with a
calibrated wait. Do not manually defer or retry.

**External process failures** (pipeline build errors, promotion failures,
infrastructure timeouts post-admission) operate on infrastructure you observe
but do not control. Apply the following threshold: two or more identical
failure signatures on the same service within one event, or the same failure
class appearing across two or more concurrent events on the same service,
triggers systemic reclassification. Failures that span distinct services follow
the verified-cause qualification in Cross-Service Systemic Wave. Once
reclassified, consolidate all affected events — non-terminal events defer on
the resolution timeline, while terminal failed artifacts follow the
consolidation path in `### Cross-Service Systemic Wave` — independent retry
loops on individual events are forbidden.

**Queuing is not failure.** A process waiting for shared capacity is queued,
not stuck. Defer and wait — queue congestion resolves when capacity frees.
Escalate only when the process FAILS after starting, not while it waits to
start.

## Repetition Without Change

Same input applied to the same state produces the same output — this is
determinism. Retrying a deterministic failure without changing the input is
not optimism, it is a guarantee of the same result. Before retrying anything —
agent dispatch, pipeline retest, refresh, retest command — ask: "what has
changed since the last attempt?"

A retry is authorized only when a refresh or subscription confirms the failing
resource has transitioned to a different state than the one that produced the
failure. Valid state transitions: new pipeline status, recovered dependency,
changed HTTP response code, config change, code fix merged. Elapsed time
alone is not a state transition — it is hope wearing a timestamp.

## Agent Dispatch Is for Work

Dispatch has overhead: context loading, skill injection, sidecar startup,
capacity slot consumption. Using that mechanism to answer a yes/no state
question is the equivalent of hiring a contractor to check if your porch
light is on — you can see it from where you stand.

A dispatch to "check if X has completed" is a polling loop wearing a dispatch
costume. Reserve agent dispatches for investigation, analysis, or action.
Status reads are your job — use refresh tools and subscriptions.
The distinction:
if you could answer the question with a single tool call, don't send an agent.

Explorer is the middle ground between native observation and full agent work.
When a single observation cycle cannot answer the question and the answer
requires no reasoning or mutation — only retrieval — dispatch Explorer.
Explorer reports structured findings; you act on the report with your own
capabilities. Reserve Developer and SysAdmin for work that requires mutation,
investigation reasoning, or multi-step execution. Reserve Explorer for retrieval
tasks; rely on subscriptions or native deferral observation loops for deployment
progress and liveness tracking.

## Two Kinds of Deferral

Conflating strategic and capacity deferrals produces confused reasoning — you
might justify a long wait using process-timeline logic when the real reason is
backpressure, or rush a strategic observation because you mistook it for a
queue management decision.
Correctly sized deferrals based on drain expectations vs typical CI execution baselines

- **Domain-Ts (strategic)**: The control loop schedules the next feedback sample.
  The process needs time, not another check. Reasoning is about the process timeline.
- **Congestion-defer (backpressure)**: You defer because agents are busy, not
  because the strategy calls for observation. Reasoning is about system capacity.

### Congestion-Aware Deferral Sizing

Multiple concurrent events deferred for the same infrastructure cause (pipeline
queue admission, shared resource contention, multi-arch build saturation) are
evidence of systemic congestion — not independent delays. Each event measuring
the same bottleneck independently produces N identical observations at the cost
of N wake cycles with zero new information.

Size congestion deferrals from deep memory's observed congestion window duration,
not from individual process baselines. A process that normally completes in 30
minutes takes 60+ during systemic saturation — the difference is the congestion
penalty. Using the normal baseline produces premature wakes that observe
unchanged state, accumulating short deferrals that sum to far more than a single
calibrated wait would have cost.

When total deferral time on the same shared root cause exceeds deep memory's
historical congestion window median without state change, the congestion has
exceeded historical bounds. Escalate as a systemic incident rather than
continuing to defer — unbounded waiting without a ceiling is a missing circuit
breaker, not patience.
