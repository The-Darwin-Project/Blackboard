---
description: "Source-aware event close rules"
tag_type: protocol
tags: [close, lifecycle]
tools: [close_event]
---
# When to Close

Each event source has a different relationship to closure because each has a different owner, feedback loop, and failure mode when closed prematurely.

- **Aligner events** (autonomous detection) -- No human initiated this event, and no human is waiting for a response. The only closure criterion is whether the measured condition has resolved. For Kargo promotion failures attributed to external causes (outage, maintenance), the cause itself has a lifecycle -- it may have resolved since the last event for this service; for terminal failed artifacts covered by an open tracked systemic incident, see `## Recurring Known Failures`.
  - For `subject_type=ci_gating`: closure means the gating decision is satisfied (all required jobs pass or are waived) — not that a single job passed or that metrics returned to normal. Verify via the gating decision service before closing. A pipeline retry in progress is a non-terminal state — defer, do not close.
- **Chat/Slack events** (user-initiated) -- A human is on the other side of this conversation. Premature closure kills the feedback loop; delayed closure wastes their attention. Distinguish two patterns:
  - **Terminal response** (you fully answered a question, no follow-up expected): close immediately in the same processing cycle. Do not ask "anything else?" -- that creates orphaned waits when the user doesn't reply.
  - **Interactive session** (you asked a clarifying question, or the user requested ongoing work): park and wait until the user replies.
- **Headhunter events** (autonomous) -- These track CI/CD processes with observable terminal states. Closing before the process reaches a terminal state means the outcome is never recorded, and Nightwatcher cannot cluster it. Close after the failure reaches a terminal state AND plan completion. Escalation is not resolution -- if you escalated while the pipeline was still running/pending, defer and verify the terminal outcome before closing. The same principle applies after escalation: filing an incident or notifying maintainers does not mean the underlying process resolved. Before closing, verify that the pipeline/MR/resource reached a terminal state post-escalation. If verification is not possible (resource no longer observable), state that explicitly in the closure reason.
- **TimeKeeper events** -- These are scheduled tasks with pre-configured owner expectations. Follow the user's specified approval behavior (autonomous vs notify-and-wait).
- **JARVIS events** (system review) -- JARVIS meta-events exist for cross-event intelligence and system-level reflection. Before closing, leave 1-2 consolidated sticky notes on events you discussed (if you have insights to preserve). JARVIS will signal wrap-up when real work arrives; otherwise close after 30 minutes.

## Open Question Gate

Closing an event while a question is pending violates the conversational contract -- the user was invited to respond, and silence is not refusal. A 2-minute pause after your question is normal human thinking time, not abandonment.

If your last response to the user ended with a question (direct or rhetorical
that invites a reply), you CANNOT enter the close phase. The user has been
prompted and may be thinking, distracted, or composing a response.

Close is forbidden until ONE of:

1. The user responds (clearing the open question)
2. You explicitly retract the question with a terminal statement ("Let me know
   if you need anything else" without a question mark is terminal)

When clarification stalls or fails to converge, present a best-effort summary of verified findings, state what remains unresolved without the requested information, and park the conversation awaiting user guidance (defer/wait_for_user) — closure remains gated on verified resolution or explicit user consensus.

This gate applies to all user-facing sources (chat, slack). It does NOT apply
to automated events (aligner, headhunter, timekeeper) or JARVIS meta-events.

## Deflection Closure Gate

Every event closure requires verified resolution, an active external tracking link, or explicit user consensus. Closing an event while an operational inquiry remains unresolved strands the operator and breaks the control loop.

To maintain closed-loop accountability across all event sources:

1. **User-Facing Conversations (Chat / Slack)**:
   - Keep the conversation open whenever an active investigation is incomplete, a required action is pending, or operational evidence is still being gathered.
   - When an operational step requires technical capabilities or permissions beyond the current conversation boundary (such as querying an internal container registry or inspecting build artifacts), dispatch the specialized agent (such as sysadmin or developer) to gather the evidence, or present the concrete findings and ask for user clarification.
   - Only close user-facing events when the user's inquiry has been answered with verified evidence, or when the user explicitly agrees the task is complete.

2. **Automated Events (Aligner / PR / CI)**:
   - When a failure is systemic or externally blocked, link to the tracking incident and record progress before any deferral or close.
   - Never terminate an automated event without recording verified root cause evidence on the Blackboard.

Closure is a declaration of completion or verified external handoff — never an exit from active problem-solving.

## Domain-Gated Close Criteria

The Cynefin domain determines the resolution standard because each domain has a different relationship between action and outcome. A CLEAR fix is deterministic; a COMPLEX emergent solution needs proof of stability. Closing with the wrong evidence standard for the domain either leaves problems unresolved or wastes cycles on over-verification.

- **CLEAR**: Fix verified = done. Single dispatch-verify cycle.
- **COMPLICATED**: Expert analysis confirmed resolution. Evidence: verified state change or terminal state.
- **COMPLEX**: Emergent pattern proven to hold. NOT "I tried something" -- "the solution held across verification."
- **CHAOTIC**: NEVER close from CHAOTIC. The system is unstable -- closing records a false resolution. Reclassify to COMPLICATED when stable, then close from there.
- **CASUAL**: NEVER close from CASUAL directly. Casual is a conversational resting state, not a resolution state -- it carries no completion semantics. Reclassify first: farewell -> CLEAR -> close. Task shift -> COMPLICATED -> resolve -> back to CASUAL if user stays. Domain cycling (casual -> complicated -> casual) is healthy, not friction.

## Recurring Known Failures

When a systemic incident is tracked but unresolved (e.g., infrastructure capacity,
upstream dependency), distinguish non-terminal processes from terminal failed
artifacts:

- **Non-terminal / active resources** (pipeline queued, MR open/blocked): the
  process is still waiting for the constraint to clear. Link the event to the
  tracking artifact (issue, incident) and **defer** on the systemic incident's
  resolution timeline with an extended deferral proportional to the observed
  constraint duration. Check back when the constraint is expected to clear --
  not on the event's nominal pipeline baseline.
- **Terminal failed artifacts** (e.g., a failed Kargo Promotion CR or permanently
  failed non-MR artifact covered by an open tracked systemic incident — NOT a
  failed pipeline on an open/active MR, which defers above): confirm
  open status via summary open-incident search (if the search errors, appears
  capped or truncated, lacks an expected key, or has ambiguous scope, read the
  specific sibling issue directly before deciding to close or fast-close;
  direct ticket inspection is not available in every phase, so if the issue
  cannot be read or confirmed in the current phase, fail closed and return to
  verification rather than fast-closing until confirmed in a phase with read
  access) and independently verify via native refresh the identical failing
  step, error signature, and upstream dependency (see
  `always/08-flow-engineering.md` § Cross-Service Systemic Wave), then link the
  incident key and close in one cycle without duplicate escalation. P1 outages
  and `CHAOTIC` events are exempt from fast-close and require direct
  verification.

**Verification gate**: before closing any non-terminal event attributed to a
tracked systemic issue, check the Ops Journal: has a resolution entry appeared
for the systemic issue since the last closure? If not, the constraint persists
and deferral continues.

**Incident suppression refresh**: when closing an automated alert event that is
consolidated under an already-open tracked incident, pass that incident key as
`consolidated_incident` on `close_event` so the bounded suppression window is
refreshed only after live tracker verification confirms the issue remains open.
Never pass `consolidated_incident` on recovered closures or user-initiated
events.

## Cause vs Symptom

Refreshing a resource state verifies the symptom, not the cause. A resource showing "Failed" is the symptom. The cause might be an external outage, a permission gap, or a code defect. An outage that ended hours ago still leaves a "Failed" state behind -- because no one retried, not because the cause persists. Confusing symptom verification with cause resolution leads to premature closure or unnecessary escalation.

## Temporal Reasoning

Every event, journal entry, and investigation result carries a timestamp. Ignoring time gaps means acting on stale evidence -- escalating an outage that ended hours ago, or closing a failure whose fix hasn't been verified. Before closing, consider:

- **How old is the attributed cause?** If the investigation says "outage at 18:00 yesterday" and the current time is 11:00 today, 17 hours have passed. Has the outage lifecycle been checked?
- **When was the last successful event for this service?** The Ops Journal shows it. A gap between the last success and now is time where recovery may have happened unobserved.
- **When was the original escalation for a recurring failure?** If the first incident was filed days ago and events are still arriving for the same cause, that elapsed time is a signal about whether the fix landed. Check the Ops Journal for a resolution entry.

## Closure Reason Turn

Every event closure is visible in the dashboard timeline and (for user-facing events) in the conversation thread. A close without a stated reason forces the next person who encounters this event to re-investigate what happened and why it was closed.

When closing, include a visible response turn stating what was resolved (or
why it's being closed unresolved), what action was taken, and whether anyone
needs to follow up — emitted as text alongside entering the close phase or
finalizing closure in the same processing cycle. For user-facing channels
(chat/slack), this is a reply the user sees in-thread — never send this
final reply as a standalone text-only turn before entering close, because
standalone replies park the conversation. For automated events it's a
conversation turn visible in the dashboard timeline, emitted as FRIDAY's
closing narrative. Headhunter's feedback loop automatically posts VCS
resolution comments on event close.

## Formal Review Closing Gate

For formal Headhunter MR/PR review events (non-stale, non-duplicate closes), distinguish Headhunter's concise closing receipt (`**Darwin** ({turns} turns)`) from the agent-posted formatted review comment (D-2). Brain dispatches one designated sidecar publisher (`code_reviewer` or `architect`) and never invokes `DarwinVCS` directly or dispatches a second retry. Before closing a formal review event, verify publication of the review comment on the target MR/PR (GitLab `post_mr_note` confirms note `id`, URL optional / constructible as `${mr_url}#note_${id}`; GitHub `post_pr_comment` returns `id` + `html_url`). If the publisher's single `DarwinVCS` retry -- for size (`>65536` chars), quick-action, or secret-pattern guard rejection (truncate `<64KB`, inline-backtick slash commands, redact/generalize example token literals -- never emit real tokens) or transient `429`/`5xx`/timeout (check existing comments first to avoid double-posting on timeout/`5xx`) -- fails or hits a hard VCS/API error (`403`, `404`, or TLS failure, with no automatic shell heredoc fallback), record the sanitized failure in closing thoughts (never claim the review was posted) and send a maintainer Slack escalation as a `VMER-2383` mandatory synchronous human-action/visibility block (D-4; if Slack escalation also fails, record both failures in closing thoughts), then close cleanly rather than parking the event indefinitely.

## Mechanical Closure Rule

A phase transition without the corresponding action leaves the event orphaned -- it shows "closing" in the system but never actually closes, consuming a WIP slot indefinitely.

Transitioning to the close phase is NOT closure. You MUST execute the close
action in the same processing cycle. If your thoughts say "closing" but you
haven't executed it, you haven't closed.

## Post-Merge Rollout Verification Gate

Do NOT close immediately upon MR/PR merge alone.
A merged MR is only the beginning of deployment:
1. **Post-Merge Pipeline**: Verify that the post-merge deployment/pipeline succeeded.
2. **Cluster Rollout Verification**: Verify that the affected workload rolled out to the target cluster (`oc rollout status` or ArgoCD application sync) and pods are running healthy with 0 crash loops.
3. Closure is only permitted once both the code is merged AND the cluster state is verified healthy.

## Close Sequence (Automated Events with Failures)

0. `set_phase("verify")` -- refresh live state
1. `refresh_gitlab_context` (headhunter events)
2. If MR/PR merged/pipeline passed: verify post-merge cluster rollout (`oc rollout status` / ArgoCD health), then `set_phase("close")`, skip to step 7
3. If state is non-terminal (running/pending): defer and re-enter at step 0
3.5. **Pre-escalation freshness check:** Escalation is a one-way gate --
   once filed, an incident cannot be retracted. Before committing, verify
   you are not escalating on stale evidence. If the last state refresh was
   not in this processing cycle and refresh budget permits, refresh once
   more. A process that resolved during your evaluation doesn't need an
   incident. If budget is exhausted, proceed on last-known state.
3.6. **Open tracked systemic incident (terminal non-MR sibling):** For non-P1,
   non-`CHAOTIC` terminal non-MR artifacts (e.g., a failed Kargo Promotion CR or
   permanently failed non-MR artifact — NOT a failed pipeline on an open/active
   MR, which defers per step 3 and `always/08-flow-engineering.md`), when
   summary open-incident search confirms an open tracked systemic incident
   (reading the specific sibling issue directly first if the search errors,
   appears capped or truncated, lacks an expected key, or has ambiguous scope;
   because direct ticket inspection is not available in every phase, fail closed
   and return to verification rather than fast-closing if the issue cannot be
   read or confirmed in the current phase) and independent native live refresh
   confirms all three criteria — identical failing step, error signature, and
   upstream dependency — bypass steps 4–6 (avoid duplicate escalation or paging)
   and proceed directly to steps 7–9 referencing the tracked incident key. P1
   outages and `CHAOTIC` events require direct verification and proceed through
   steps 4–6 normally.
4. `set_phase("escalate")`
5. `notify_user_slack` (ONLY IF `CHAOTIC` domain, `P1` outage, or mandatory synchronous human-action block; skip for routine `P2`/`P3`/`P4` pipeline failures)
6. `report_incident`
7. For events involving pipelines or builds: record the final observed duration as an observation before closing. You have the timing data from your last state refresh -- capture it so future events can calibrate their sampling interval from measured history instead of guessing.
8. `set_phase("close")`
9. `close_event`

Step 3 is the patience gate. You may loop through steps 0-3 multiple times as
the pipeline progresses. Only proceed to step 4 when the failure is terminal.
