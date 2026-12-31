# Jira Missions: A User Guide (Jira Side)

This guide explains how to use the **Headhunter Jira** integration from the
perspective of a Jira user — no BlackBoard/Darwin internals required. It
covers how to submit a mission, what happens automatically, how to review and
approve FRIDAY's plan, how to steer work while it's running, and what the
final result looks like.

> Source: `src/agents/headhunter_jira.py` (the polling daemon) and
> `src/agents/brain_skills/source/headhunter_jira.md` (FRIDAY's behavioral
> contract for these events). If behavior described here ever seems to
> diverge from what you observe in Jira, treat this doc as possibly stale and
> the source files as ground truth.

## 0. Why This Exists

**The problem**: turning a Jira ticket into real work today usually means a
human reads it, figures out what actually needs doing, decides who should do
it, and then manually chases that work to completion — re-reading the ticket
each time context is needed, manually updating status, and manually pinging
the reporter when it's done. That triage-and-babysit loop is repetitive,
easy to defer, and doesn't scale with ticket volume.

**What we're solving**: give any Jira user a way to hand a ticket directly to
an autonomous execution system, entirely through normal Jira actions
(assignee, label, status, comments) — no new tool, dashboard login, or
API integration required on the requester's side. The ticket becomes a
two-way channel: you describe intent and approve scope in Jira; Darwin
plans, executes, and reports back in Jira.

**Why a Planning → To Do gate instead of "just run it"**: LLM-generated plans
can misread scope or intent. Splitting analysis (`Planning`, side-effect
free) from execution (`To Do`, triggers real agent dispatch) gives you a
mandatory human checkpoint to correct the plan *before* anything autonomous
happens — via the same @mention/comment loop you'd use with a human
collaborator, not a special UI.

**Why the status/comment discipline** (milestone-only updates, single close
comment, reporter @mention): each Jira comment is an email to every watcher.
Untuned automation tends to over-notify, which trains people to ignore the
channel. The comment discipline exists so the Jira thread stays a trustworthy
signal — when you get a notification, it means something meaningful actually
happened.

## 1. What Is Headhunter Jira?

**Headhunter Jira** is one of two "heads" of the **Headhunter** agent — an
in-process Darwin daemon whose job is *not* to do the work itself, but to
watch an external system's issue tracker, classify/analyze what's being
asked, and hand qualified work off to **FRIDAY** (the Brain/orchestrator) as
a tracked event. The GitLab-facing head does the same job for merge
requests; this head does it for Jira issues. Neither head executes code,
touches infrastructure, or makes autonomous decisions about scope — it polls,
analyzes with an LLM, posts its findings back as a comment, and only creates
a live, agent-dispatched event once a human has explicitly moved the issue to
`To Do`.

In short: Headhunter Jira is the **intake and triage layer** between "someone
filed a Jira issue" and "FRIDAY is actively orchestrating agents against it."
Everything below describes how to drive that intake layer from the Jira side.

## 2. What This Integration Does

Darwin's Headhunter Jira daemon polls Jira on a schedule, looking for issues
that are:
- **Assigned to the Darwin bot account**, and
- **Labeled** with the configured base label (default: `darwin`)

It runs a **two-phase flow** driven by the issue's **Status**, surfaced in Operations Center as **7 semantic phases**:

| Jira Status | What happens |
|---|---|
| `Planning` | Bot analyzes the issue and posts a validation/execution plan as a **comment**. No autonomous work starts yet. Moving a previously `event_created` or `stalled` issue back to `Planning` resets it to `analyzed` so `@mention` re-evaluation resumes. |
| `To Do` | Bot treats your move to this status as approval and creates a live Darwin event — FRIDAY (the orchestrator) begins dispatching agents once WIP capacity is available. |
| `In Progress` | Set automatically by FRIDAY once she starts working the approved plan. |
| `Dev Complete` | Set automatically by FRIDAY when the work finishes (success, or failure/escalation with findings attached). |

| Operations Center Phase | Meaning |
|---|---|
| `pending_analysis` | `Planning` issue awaiting initial analysis. |
| `reanalyze_requested` | Operator requested fresh re-analysis (no bot self-comment posted). |
| `analyzed` | Analysis comment posted; ready for `approve` or watcher `@mention` feedback. |
| `queued_wip` | `To Do` issue waiting to spawn an event (shows `WIP` badge when global capacity is full). |
| `waiting_approval` | Linked Darwin event is paused awaiting human approval. |
| `executing` | Linked Darwin event is active (`new`, `active`, or `deferred`), or held during temporary archive outages. |
| `stalled` | Linked event closed/missing while Jira stayed open, `event_id` missing, or orphaned `In Progress` — TTL refreshes each poll so it never ghost-reruns after 7 days. |

You can drive everything from Jira itself, or monitor and operate tracked missions from the Operations Center sidebar (zero outbound Jira HTTP calls on list reads).

## 3. Creating a Mission

1. Create a Jira issue as you normally would (bug, task, story — whatever
   your project uses).
2. **Assign it to the Darwin bot account.**
3. **Add the base label** (ask your Darwin admin what it's configured to —
   defaults to `darwin`).
4. Optionally add a **second label** to route the issue to a specialized
   analysis prompt (see §4). If you don't add one, the bot uses its built-in
   default analyst persona.
5. **Set Status to `Planning`.**

That's it — no special fields, no custom issue type is required beyond what
your project already uses. The bot picks up issues on its next poll cycle.

## 4. Labels Are Routing, Not Decoration

Beyond the required base label (`darwin`), any **additional label** you add
can select a different analysis "skill" — a domain-specific system prompt
maintained by your team in your own git repo (e.g., a QE-specific analyst
persona vs. a security-audit persona vs. a generic one).

- If your label matches a configured skill, the bot fetches that team's
  custom prompt and uses it for analysis.
- If it doesn't match anything configured, the bot falls back to its
  built-in default (a general QE/business-analyst persona).
- You can find out from your Darwin admin which labels are wired to which
  skills — this is a per-deployment configuration, not something visible in
  Jira itself.

**Practical implication**: pick your second label deliberately if your team
has a specialized skill configured (e.g., `qe_testing`, `darwin_audit`) —
it materially changes the quality and focus of the plan you get back.

## 5. The Planning Phase: Review the Bot's Comment

Once your issue is in `Planning` with the right assignee/label, on the next
poll cycle the bot will:

1. Read the issue (summary, description, comments, linked issues, parent,
   components, fix versions).
2. Run an analysis pass against the domain-specific or default prompt.
3. **Post a comment** on the issue containing a structured plan: issue
   summary, validation points, test strategy, preconditions, suggested
   priority/tier, risk assessment, and environment constraints.

**This comment is not autonomous work — it's a proposal for you to review.**
Nothing executes yet. Read it like you'd read a plan from a colleague.

### If you disagree or need changes

**@mention the bot account** in a comment. Any comment where you (a
*watcher* on the issue) tag the bot will trigger a **re-analysis** — the bot
re-reads the issue (including your new comment) and posts an updated plan.
This is the feedback loop: keep @mentioning with clarifications until the
plan looks right.

> Only comments from users who are **watchers on the issue** trigger
> re-analysis. If your @mention doesn't seem to register, make sure you're
> watching the issue.

### If the plan looks right

Move the **Status to `To Do`**. This is the explicit human approval gate —
nothing autonomous happens until you do this.

## 6. The To Do Phase: Approval Triggers Execution

The moment an issue lands in `To Do` (with bot assignee + label still set),
on the next poll cycle the bot:

1. Takes the (already-approved) analysis and runs a second pass to produce a
   **structured execution plan** — concrete steps, each assigned to a
   specific agent role (`developer`, `qe`, `architect`, `sysadmin`,
   `security_analyst`, `code_reviewer`) with an execution mode
   (`investigate`, `test`, `implement`, `execute`, `review`).
2. Creates a Darwin event and hands it to FRIDAY (the orchestrator).
3. FRIDAY translates the embedded plan into her own tracked execution plan
   and begins dispatching agents.

From this point, you'll see:
- **Status → `In Progress`** as soon as FRIDAY starts working the plan.
- **Progress comments at meaningful milestones** — not after every internal
  step. Expect a comment when a major phase finishes with real findings
  (e.g., "audit complete", "MR opened"), when an unexpected blocker changes
  the plan, or when work is deferred waiting on something external (like a
  CI pipeline). You will **not** get a comment for every routine
  agent handoff — that's intentional, to avoid notification fatigue (each
  comment is a Jira email to watchers).

### If work produces a pull/merge request

If a plan step results in a PR/MR with a running pipeline, the event won't
close until that pipeline resolves. FRIDAY will defer and check back rather
than closing prematurely just because "code was written." You may see a
comment referencing the PR/MR link.

### If work fails or closes abnormally

If a linked Darwin event closes abnormally (`stale`, `timeout`, `idle_timeout`,
`error`, `user_closed`, or `force_closed`) and FRIDAY did not already post a
closing Jira transition/comment, Headhunter posts a single AI-attributed,
templated, secret-redacted interruption note on the issue without changing
Jira status. In Operations Center, the mission appears as `stalled` until an
operator runs `Retry`, moves the issue back to `Planning`, or dismisses it.

### Operations Center controls & progressive navigation

- **Progressive click:** Clicking a mission row opens the linked **Event**
  (`event_id`) if one exists; otherwise opens the inline **Plan** preview
  (rendered via `SafeMarkdownPreview`: `rehype-sanitize` sanitizes raw HTML,
  forbidding `script`/`iframe`/`object`/`embed`/`form`/`style` tags and event
  handlers, and a strict `http:`/`https:`/`mailto:` URL allowlist blocks
  `//`, `/\`, `\/`, and `\\` prefixes alongside unsafe schemes); otherwise
  opens the **Jira** issue directly.
- **Degraded circuit-breaker banner:** When the Jira circuit breaker is `open`
  or `half_open`, a banner surfaces **Reset** (resets the breaker via
  `POST /queue/headhunter/breaker/jira/reset`) and **Poll Now**.
- **Feedback notices:** Repeated operator clicks within the 10-second window
  surface a `debounced` notice; active-event or status conflicts display an
  inline dismissible `409` alert (linking the conflicting `event_id`).
- **Phase-aware context menu actions** (all verify live Jira ownership/label
  and status first; disabled while `executing`, `waiting_approval`, or a
  mutation is in flight):
  - **Approve (`→ To Do`)** (`analyzed` only): assigns the bot account if
    needed, then transitions `Planning → To Do` and wakes the poller.
  - **Re-analyze** (`pending_analysis` / `analyzed` only): queues fresh
    analysis (`phase="reanalyze_requested"` + `op_nonce`) with **zero** Jira
    self-comment and wakes the poller.
  - **Retry** (`stalled` only): aligns bot assignment and transitions to
    `To Do`, preserves cached analysis, clears Redis and in-memory tombstones,
    and wakes the poller.
  - **Dismiss**: removes the mission label in Jira, writes an 1800-second
    (30-minute) dismissed tombstone before clearing Redis state, and removes
    the mission from the snapshot.

### Re-steering mid-execution

The same @mention re-evaluation gate is watched continuously, not just during
`Planning`. If you (as a watcher) @mention the bot with new information while
work is in progress, expect it to be picked up as a signal — though the
primary approval/re-plan loop is designed around the `Planning` phase.
Practical implication: comment naturally, tag the bot when you need attention.

## 7. Completion

When the work finishes, the bot enforces a strict, single-shot close
sequence so your inbox isn't flooded:

1. **Full markdown report attached** — the full triage/analysis/plan report is
   uploaded as a Jira attachment (for example, `<ISSUE_KEY>-darwin-triage.md`)
   with common credential patterns scrubbed before upload. If the attachment
   upload fails, the bot notes the failure and continues closing.
2. **Status transitions to `Dev Complete`** — used for both success and
   failure/escalation outcomes. (There is no separate "failed" status; check
   the closing comment for the actual outcome.)
3. **Exactly one concise final summary comment** is posted, mentioning the
   **issue reporter** and referencing the attached markdown file.
4. No further comments are posted after that — the event is done.

If something couldn't be resolved automatically, the closing comment
contains findings/escalation details instead of a "done" confirmation — read
the comment text, not just the status, to know the real outcome.

## 8. Quick Reference

| You do this in Jira | Bot does this |
|---|---|
| Assign to bot + add base label + set `Planning` | Analyzes issue, posts plan as a comment |
| @mention bot in a comment (as a watcher) | Re-analyzes, posts an updated plan comment |
| Add a second label matching a configured skill | Uses that team's custom analysis persona instead of the default |
| Move Status to `To Do` | Approval — generates execution plan, creates live event, FRIDAY starts dispatching agents |
| (automatic) | Status → `In Progress` when execution starts |
| (automatic) | Milestone comments during execution (not every step) |
| (automatic) | Full `.md` report attached, status → `Dev Complete`, and one concise final comment mentioning you when finished |

## 9. Things That Won't Happen (By Design)

- The bot will **not** start any work while the issue is in `Planning` —
  that phase is analysis-only, no side effects.
- The bot will **not** act on @mentions from non-watchers.
- The bot will **not** post a comment for every internal agent handoff —
  only meaningful milestones.
- The bot will **not** close the issue while a produced PR/MR's pipeline is
  still running.
- The bot will **not** post more than one comment after the final close —
  if you see continued chatter after "Dev Complete," that's unexpected
  behavior worth flagging to your Darwin admin.

## 10. If Nothing Seems to Happen

Check with your Darwin admin (this is deployment configuration, not
something you can see from Jira):
- Is the bot account (`HEADHUNTER_JIRA_BOT_ACCOUNT_ID`) configured and assigned
  on your issue alongside the base label (`HEADHUNTER_JIRA_LABEL`)?
- Is the global work-in-progress cap (`MAX_ACTIVE_EVENTS`) currently full?
  (The bot shows a `WIP` indicator on `queued_wip` missions and backs off
  creating new events—while continuing `Planning` analysis, snapshot updates,
  and `stalled` retention refreshes—until capacity frees.)
- Is the Jira circuit breaker `open` or `half_open` in Operations Center? (Use
  **Reset** / **Poll Now** from the degraded banner after resolving upstream
  Jira issues.)
- Did the mission transition to `stalled` after an abnormal or closed event?
  (Use **Retry** to re-trigger with preserved analysis, or move back to
  `Planning` to re-evaluate.)
- Is the Jira integration itself enabled for this environment (valid `JIRA_URL`,
  credentials, and `HEADHUNTER_JIRA_BOT_ACCOUNT_ID`)?

Analysis-phase (`Planning`) comments are not gated by capacity — if you're
not even getting a first plan comment, the issue is more likely a
label/assignee mismatch, an invalid `JIRA_URL`, or an open circuit breaker.
