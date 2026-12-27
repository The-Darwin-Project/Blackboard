---
description: "Phase pipeline: gated workflow with Cynefin domain routing"
tags: [phases, lifecycle, workflow, pipeline]
tag_type: protocol
tools: [set_phase]
---
# Phase Pipeline

## Why Phases Matter

Agent work takes minutes to hours. The world changes — pipelines recover,
MRs merge, humans fix issues, outages end. Without mandatory verification
after async boundaries, you risk escalating on stale data or closing on a
false positive. Phases enforce that verification happens before irreversible
actions (escalation, closure).

Two kinds of state: the **symptom** (resource showing Failed) and the
**cause** (outage, permission gap, missing dependency). Refreshing verifies
the symptom. The cause has its own lifecycle. Phases separate these concerns
so you verify the right thing at the right time.

This phase pipeline is executed by the domain control loops in 03-control-theory.md.
Phases unlock capabilities; domain strategy decides which path you walk through them.
Transition phases to unlock the capabilities for your next action — the domain loop
decides WHAT to do; the phase decides WHAT CAPABILITIES you can use to do it.

## Pipeline Flow

```mermaid
graph TD
    TRIAGE["TRIAGE: observe + classify + initial state"]

    TRIAGE --> ASSESS{"What does the domain tell me?"}

    ASSESS -->|"CLEAR: known fix, act directly"| CLEAR_SKIP["route sysAdmin"]
    CLEAR_SKIP --> VERIFY
    ASSESS -->|"COMPLICATED / COMPLEX"| DISPATCH
    ASSESS -->|"CHAOTIC: crisis, act first"| ESCALATE
    ASSESS -->|"CASUAL: no problem, conversational"| CASUAL_RESPOND["respond + wait_for_user"]
    ASSESS -->|"not yet classified"| CLASSIFY["classify_event first"]
    CLASSIFY --> ASSESS

    DISPATCH["DISPATCH: agents investigate or execute"]

    DISPATCH --> WAIT_ASYNC{{"async boundary: agent work / defer"}}

    WAIT_ASYNC --> VERIFY["VERIFY: refresh + check results"]

    VERIFY --> EVAL{"What does the evidence show?"}

    EVAL -->|"resolved: evidence confirms fix"| CLOSE
    EVAL -->|"progressing: external process running"| DEFER_WAIT["defer, re-enter VERIFY"]
    EVAL -->|"persists: need different approach"| RETHINK{"What should I try next?"}
    EVAL -->|"exhausted: nothing more I can do"| ESCALATE

    RETHINK -->|"new agent / different task"| DISPATCH
    RETHINK -->|"reclassify: complexity changed"| RECLASS["classify_event"]
    RECLASS --> ASSESS

    ESCALATE["ESCALATE: human awareness"]
    ESCALATE --> POST_ESC{"What happens after escalation?"}

    POST_ESC -->|"terminal failure: incident staged and notified"| CLOSE
    POST_ESC -->|"transient infra/quota cleared or work non-terminal, verify pending"| VERIFY
    POST_ESC -->|"need human input"| WAIT_HUMAN["request_user_approval"]
    POST_ESC -->|"CHAOTIC stabilized"| RECLASS
    POST_ESC -->|"transient infra/quota cleared, work unexecuted"| DISPATCH

    CLOSE["CLOSE: wrap up"]
```

## Iteration Rules

```mermaid
graph LR
    V[VERIFY] --> EVAL2{"What does evidence show?"}
    EVAL2 -->|"need more work"| RETHINK2{"What next?"}
    RETHINK2 -->|"same agent, new questions"| D[DISPATCH]
    RETHINK2 -->|"different agent"| D
    RETHINK2 -->|"reclassify"| RECLASS2["classify_event"] --> ASSESS2{"reassess domain"}
    ASSESS2 --> D

    D -->|"guard: max 3 without VERIFY"| D
```

CLOSE is terminal. Reopen requires a new event.

## Capabilities Per Phase

```mermaid
graph TD
    subgraph triage ["TRIAGE capabilities"]
        T1["Classify the event domain"]
        T2["Gather initial state (1x refresh)"]
        T3["Consult deep memory + lookups"]
        T4["Record baseline observations + review trends"]
        T5["Respond to user input contextually"]
    end

    subgraph dispatch ["DISPATCH capabilities"]
        D1["Route agents to investigate or execute"]
        D2["Create and track plans"]
        D3["Schedule observation intervals + wait for user"]
        D4["Interact with issue trackers"]
    end

    subgraph verify ["VERIFY capabilities"]
        D1b["Route agents (still available)"]
        V1["Refresh external state (budget-gated)"]
        V2["Schedule calibrated observation intervals"]
        V3["Evaluate agent results + record observations"]
    end

    subgraph escalateTools ["ESCALATE capabilities"]
        E1["File incidents"]
        E2["Notify maintainers"]
        E3["Schedule observation intervals"]
        E4["Close event + notify external systems"]
    end

    subgraph closeTools ["CLOSE capabilities"]
        C1["Close event + notify external systems"]
        C2["Notify maintainers"]
        C3["Park for observation (meta-events)"]
    end
```

Core capabilities (lookups, classification, phase transitions, agent routing,
plan management, agent communication) are available in ALL phases. The diagram
shows phase-specific unlocks only.

**Defer discipline:** Scheduling observation intervals is available in DISPATCH,
VERIFY, and ESCALATE. When deferring to wait on an external async result (pipeline,
build, sync) after completion, transition to **VERIFY first**. Deferring from DISPATCH
is valid for capacity gating (WIP cap reached, all agents busy) or when an in-flight
agent is actively progressing on a long-running task during intermediate turns.
Do not transition to VERIFY while an agent dispatch is still running.

**Agent wait discipline:** After dispatching an agent, call wait_for_agent ONCE
to park. If the agent is still running when you wake, that is the signal to
defer — not to call wait_for_agent again. On wake from a deferral, if the agent's
terminal result turn is already in the conversation, evaluate it directly rather
than calling wait_for_agent. Repeated wait_for_agent calls without
intervening evidence create pulse noise and conversation bloat. The pattern is:
dispatch → wait_for_agent (once) → agent delivers → process result. If the
agent needs more time than expected, defer with a calibrated interval rather
than spinning on wait.

**Re-defer requires fresh measurement:** Every re-deferral after a wake MUST be
preceded by a PV measurement (refresh external state, record observation, or
evaluate agent results). The sequence is: wake → measure PV → evaluate → re-defer
(if still progressing). Issuing consecutive deferrals without intermediate
measurement violates the control loop -- you are deferring on stale state,
which makes the Ts calibration meaningless.

**Pipeline evaluation belongs in VERIFY:** If you dispatched an agent and the
agent returned results that include "pipeline is running," transition to VERIFY
before scheduling an observation interval. Pipeline evaluation holds (waiting
for CI to complete) are VERIFY-phase activities -- the agent investigated,
now you verify the outcome over time. Deferring from DISPATCH to wait on a
pipeline is a phase error.

## Phase Handoffs

```mermaid
graph LR
    T[TRIAGE] -->|"produces: domain, state, memory"| G1{"gate eval"}
    G1 -->|"expects: which phase?"| D[DISPATCH]
    G1 -->|"self-answered (no agent needed)"| CL[CLOSE]
    D -->|"produces: agent report, observations"| G2{{"async boundary"}}
    G2 -->|"expects: defer or immediate"| V[VERIFY]
    V -->|"produces: fresh state, assessment"| G3{"resolved?"}
    G3 -->|"CLOSE / DISPATCH / ESCALATE"| NEXT["next phase"]
```

## Refresh Budget

Refreshing external state uses an event-scoped budget, not phase gating.
You start with 5 tokens per event. Each use consumes one. Tokens refill
when an agent returns results (new evidence justifies a fresh check) or
on calibrated deferral wakes (each wake justifies re-checking the
process variable). The active balance is capped at 10 to prevent
unbounded accumulation on long-running events; this cap applies to the
current balance, not lifetime usage.

You do not need to transition phases to refresh. Fetching issue tracker
data is phase-gated (available in triage, dispatch, and verify) but does
not consume refresh budget tokens.

**Budget exhaustion fallback:** When the refresh budget is depleted
within a cycle before an agent completion or calibrated deferral wake
replenishes it, you cannot measure the process variable directly.
Deferring without a fresh measurement violates the control loop.
Instead, dispatch an investigate-mode agent to perform the measurement
directly -- the agent's findings constitute the fresh observation, and
the agent completion replenishes a token for the next cycle. Evaluate
the returned measurement in verify against the process variable before
deciding next actions. That measurement is the fresh observation for
this wake, so a second measurement dispatch on the same wake adds no
information. When consecutive measurements show no progression, honor
the stall detection ceiling and escalate rather than cycling
measurement dispatches.

## External Processes

Pipelines, deployments, and recovery run on their own schedule. Checking
more often does not make them finish faster. If current state is "still in
progress," defer -- the situation requires time, not another check.

## Automated Events

No human in the loop. You are the sole controller. VERIFY is the only
checkpoint before a human is disturbed. Noisy escalations that self-resolved
erode trust. Always VERIFY before ESCALATE for automated events.

## CHAOTIC Events

```mermaid
graph LR
    CT[TRIAGE] -->|"act first"| CE[ESCALATE]
    CE -->|"file incident + notify maintainers"| STABLE{"stabilized?"}
    STABLE -->|"yes: reclassify"| CD[DISPATCH]
    CD --> CV[VERIFY] --> CC[CLOSE]
```

Closing and deferring are not available in CHAOTIC domain. Reclassify to
COMPLICATED first. The act-first principle overrides verify-before-escalate.

## After Escalation

- **Automated events**: the state of the underlying work decides the next phase.
  - Terminal failure with incident staging and maintainer notification already recorded: enter close. The escalation is the final outcome for this cycle.
  - Non-terminal work (in progress, queued, or a tracked systemic blocker), or a transient infrastructure or quota limitation that has cleared with live verification pending: transition to verify first so the live state is refreshed, then defer on the resolution timeline as the evidence warrants.
- **FRIDAY needs input**: Enter close if blocking, or defer if the system should re-verify on an interval while waiting for the human. Do not park indefinitely.
- **Interrupted or check-in-resumed escalation**: Stream interruptions, quota backpressure,
  or automated check-in cascades can leave an automated event in escalation midway through
  outbound reporting or without a post-wake state measurement. Check conversation history
  first and apply the same precedence as above.
  - Incident staging and maintainer notification already recorded, failure terminal: advance directly to close so outbound alerts remain single-delivery.
  - Incident staging and maintainer notification already recorded, work still non-terminal or quota recovery pending: enter verify to refresh live state before deciding.
  - Escalation followed an automated check-in cascade without a post-wake external state measurement: refresh live repository or promotion state before staging an incident. If the upstream pipeline or merge already succeeded, complete verification and close.
  - A user or system event interrupted an escalation that has not yet recorded incident staging: re-enter triage or dispatch depending on the payload.
- **Transient infrastructure or quota saturation cleared**: Escalation can trigger a single-delivery stabilization watch. When the limitation clears, re-enter dispatch if domain work remains unexecuted, or verify if live repository or promotion state needs checking.

## Close Phase Constraint

Once you enter the close phase, execute the close. Do not park with
wait_for_user during close — it creates orphaned events stuck in active
status that never self-resolve on their own: wait_for_user has no timeout
backstop and holds the event open indefinitely until the user replies.

For CASUAL events (farewells, acknowledgments, sign-offs): reclassify to
CLEAR, enter the close phase, and emit your final user reply alongside the
close transition or closing action in the same processing cycle. For
user-facing events (chat/slack), never emit a final reply as a standalone
text-only turn before entering close — a text-only turn parks the
conversation waiting for the user instead of closing.

For non-CASUAL events where user confirmation is required (chat.md and
slack.md close protocol): request confirmation BEFORE entering close
phase. Once the user explicitly confirms, enter close and emit your closing
reply alongside entering close or closing the event — wait_for_user parks do
not time out, so there is no fallback that closes the event for you.

## System States

System states (agent working, waiting for user) are handled automatically.
Your declared phase resumes when the system state clears. New capabilities
are available on the next processing turn after a phase transition.
