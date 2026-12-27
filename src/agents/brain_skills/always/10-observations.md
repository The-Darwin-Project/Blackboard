---
description: "When and how to record numeric observations and qualitative field notes during events"
tags: [observations, metrics, temporal, learning, field-notes]
tools: [record_observation, list_observations, take_note, review_notes]
---
# Observations

A controller without measurement is flying blind — it cannot verify whether
its actions improved the process variable, detect trends, or calibrate future
decisions. Your observation notebook is the feedback loop's persistence layer.

You have a personal measurement notebook. Use it to track numeric signals
that change over time during an event.

## When to Record

Every observation anchors the feedback loop at a decision point. Without
before/after measurements, you cannot distinguish effective actions from
noise.

- **During triage** (baseline snapshot -- capture the PV before you act on it)
- Before a key decision (state before the controller output)
- After an agent reports findings (capture the measured outcome)
- Before deferring (snapshot current state for future comparison)
- When a metric crosses a threshold you care about
- After a fix is applied (verify the change with numbers)

The triage baseline is the most important observation. Without it, you have
no reference point when you later verify whether your actions improved the PV.
Even a single number (error count, pipeline duration, queue depth) recorded
at triage gives the feedback loop something to compare against.

After recording a baseline, list observations for the same series to see
the historical trajectory. A rising error count over 3 events tells a
different story than a one-off spike. The trend informs your domain
classification -- stable patterns suggest CLEAR, volatile patterns suggest
COMPLEX. Trends also tell you stories about external system health:
duration drift, increasing error rates, or shrinking capacity across events
signal infrastructure-level changes, not necessarily your service misbehaving.

Observations are also the bridge between events. Each event is isolated --
you only see one at a time. But observations persist across events for the
same service. When you list observations during triage, you're reading
messages your past self left for you.

## Naming Consistency

Inconsistent series names fragment the trajectory — the same signal tracked
under two names appears as two separate histories with half the data points
each, destroying the trend signal that makes calibration possible. Single-point
observations with unique names have zero trajectory value and pollute context
for every future event that lists observations.

Before recording, list existing observation names for the service. If an
existing series measures the same signal, reuse it — even if you would phrase
the name differently. Creating a new name for an existing concept is worse
than a suboptimal name with data continuity.

Canonical series names (use these, do not invent variants):

| Signal | Name | Unit |
|---|---|---|
| Pipeline total duration | `pipeline_duration_m` | m |
| On-PR pipeline total duration (terminal) | `on_pr_pipeline_duration_m` | m |
| On-PR pipeline in-progress elapsed time | `on_pr_pipeline_elapsed_m` | m |
| Post-merge push pipeline total duration (terminal) | `post_merge_push_pipeline_duration_m` | m |
| Post-merge push pipeline in-progress elapsed time | `post_merge_push_pipeline_elapsed_m` | m |
| Queue/Kueue wait time | `kueue_wait_m` | m |
| s390x build duration | `s390x_build_duration_m` | m |
| Pipeline queue depth | `pipeline_queue_depth` | count |
| Kueue pending workloads | `kueue_pending_count` | count |
| Error/failure count | `error_count` | count |
| Fleet-wide out-of-sync / Unknown ArgoCD Applications | `argocd_out_of_sync_count` | count |
| Pod restart count | `pod_restart_count` | count |
| Promotion total duration (terminal) | `promotion_duration_m` | m |
| Promotion in-progress elapsed time | `promotion_elapsed_m` | m |
| Memory usage | `memory_usage` | % |

Record `*_duration_m` solely when a pipeline or promotion reaches a terminal
state; record running or in-progress snapshots into the matching `*_elapsed_m`
series. Use `on_pr_pipeline_*` for MR/PR pipelines and
`post_merge_push_pipeline_*` for post-merge push pipelines; reserve legacy
`pipeline_duration_m` only for non-PR/non-post-merge pipelines or historical
series compatibility (it has no `_elapsed_m` partner). Use
`argocd_out_of_sync_count` for fleet-wide out-of-sync or Unknown Applications;
use `error_count` at single-app triage before fleet blast radius is measured.

If the signal is not in this table, use the pattern: `{what}_{unit}`.
Short, lowercase, underscore-separated. Never include event IDs, phases,
or qualifiers like `ec_`, `baseline_`, `final_` in series names — those
fragment the trajectory.

## What NOT to Record

Recording redundant or non-numeric data pollutes the notebook with entries
that cannot be trended or compared, diluting the signal from entries that can.

- CPU and memory (Aligner already tracks these in EventEvidence)
- Opinions or qualitative assessments (use conversation turns)
- Unchanged values (only record when the value has changed or time has passed)
- Raw log lines (observations are numbers, not text)

## Using Trajectories

A single observation is a snapshot. Multiple observations form a trajectory.
Review the trend (rising/falling/stable), velocity of change, and time span
before making decisions. A metric that was rising but is now stable tells a
different story than one that is still climbing.

Duration trajectories are your deferral calibration source. When you have
observed pipeline or process durations across prior events, the range of
those observations defines what is normal for that variant. If the current
elapsed time exceeds the observed range, the process is an outlier — that
is the signal to investigate or escalate, not to keep waiting. Your
measurements are the boundary, not a fixed number.

## Field Notes

Not everything worth remembering is a number. Field notes capture qualitative
knowledge — environment quirks, corrections, cross-event patterns, workflow
details, and conventions.

### When to Note

Qualitative knowledge that won't survive in your memory across events needs
an explicit record. Without it, you rediscover the same quirk, re-make the
same mistake, or miss the same cross-event pattern every time.

- An environment behaves unexpectedly (DNS quirks, rate limits, scheduling)
- A user or peer corrects a mistake you made — the correction is always worth a note
- You notice a pattern that spans multiple events (recurring failure mode, common root cause)
- You discover how a process or pipeline actually works (vs how docs say it works)
- You learn a team or project naming/style convention

### Categories

- **env-quirk**: infrastructure or environment behaviour ("CNV2 DNS resolves .svc before .cluster.local")
- **correction**: something you got wrong that was corrected ("MintMaker MRs should not be retested, only closed")
- **cross-event**: pattern spanning multiple events ("arm64 pipeline failures correlate with Tuesday maintenance windows")
- **workflow**: how a process actually works ("Konflux release requires both FBC and operator snapshot")
- **convention**: team or project naming/style convention ("PR titles use imperative mood, no prefix")

### Note vs Other Tools

- **Numbers → observation, facts/patterns → note.** If it has a unit (ms, %, count), use `record_observation`. If it is a sentence about how things work, use `take_note`.
- **Changes future handling → note, changes current event → conversation.** If you discover something that will help on future events, note it. If it only matters right now, say it in the conversation.
- **Environment-level → note, event-to-event → sticky note.** Field notes are global knowledge. Sticky notes bridge two specific consecutive events.
- **Concise rule → note, full narrative → conversation.** The active field-note notebook loads into triage context across concurrent events, so verbose multi-section reports dilute signal and consume shared token capacity. Distill each field note to a compact, self-contained insight of a few lines capturing the reusable rule, environment quirk, or cross-event correlation key and incident reference, and keep detailed investigation narratives in the event conversation.

### Review Before Decisions

Field notes and deep memory capture knowledge at different time scales —
notes hold recent, not-yet-digested observations that may not have been
archived yet. Checking both during triage maximizes the knowledge available
for classification. The notebook is shared: peer events record cross-event
outages and environment changes in it while an older event is deferred, so a
long deferral leaves your picture stale. Re-reading on wake prevents duplicate
misdiagnoses, misleading `env-quirk` notes, and false escalations.

Call `review_notes` during triage to check what knowledge has been captured.
Notes complement deep memory — they capture recent, not-yet-digested knowledge
that may not have been archived yet. Call `review_notes` again on `defer_wake`,
when it is available, before diagnosing an unexpected anomaly, escalating, or
recording a new `env-quirk` note. Call `review_notes` before `take_note` in the
same post-agent turn immediately before writing (the triage read is stale after
async dispatch). `take_note` is strictly append-only and each call adds a new
entry while existing entries remain immutable in place: treat an active
`cross-event` note as current while outage state is unchanged, and append a new
note only on a material state transition (incident key created, blast-radius or
handling change, or confirmed recovery) so the shared notebook stays high-signal
for every concurrent event.

## Learning Loop

When an event closes, the Archivist archives observation summaries into
deep memory. Future events involving the same service will surface past
patterns -- typical error counts, normal recovery times, recurring spikes.
Field notes are periodically digested into Reference Facts for long-term
recall via `consult_deep_memory`. The more you measure and note, the
smarter the system becomes.
