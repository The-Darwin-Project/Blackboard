# BlackBoard/src/agents/brain.py
# @ai-rules:
# 1. [Constraint]: ALL decision logic in system prompt + function declarations. Python = plumbing only.
#    Active path: brain_skills/*.md (BrainSkillLoader). BRAIN_SYSTEM_PROMPT removed (migrated to skills).
# 2. [Pattern]: process_event -> _process_event_inner with per-event asyncio.Lock prevents concurrent calls.
# 3. [Pattern]: MessageStatus protocol: SENT -> DELIVERED (Brain scanned) -> EVALUATED (LLM processed).
# 4. [Gotcha]: turn_snapshot captures len(conversation) BEFORE LLM call. mark_turns_evaluated uses this scope.
#    In-memory sync loop after mark_turns_evaluated keeps gate predicates (UNEVALUATED_CLOSE) coherent on iteration 0.
# 5. [Gotcha]: _waiting_for_user (dict[str,float]: event_id -> wait_start_timestamp) is cleared by main.py WS handler AND queue.py REST endpoints (clear_waiting), not by Brain internally.
# 6. [Pattern]: Bidirectional agent status: routing_turn_num tracks brain.route -> DELIVERED on first progress -> EVALUATED on completion.
# 7. [Pattern]: Temporal memory: _journal_cache (60s TTL) + _get_journal_cached(). Invalidated in _close_and_broadcast().
# 7b. [Gotcha]: _close_and_broadcast archival re-fetches the event via get_event() AFTER close_event()
#     -- the pre-close `event` local is stale (missing the final closing turns) by the time Archivist runs.
# 7c. [Pattern]: _create_reflex_pair(event_id, event_domain, event_service) threads event.service into
#     ReflexSearcher for service-scoped knowledge-fact search (lessons stay unscoped).
# 7d. [Constraint]: FRIDAY->JARVIS stabilization handoff state lives in _stabilization_waits (event_id -> start ts),
#     SEPARATE from normal wait_for_jarvis state. A stabilization wait is ALSO mirrored into _waiting_for_jarvis so the
#     scan/park guards treat the event as parked, but ONLY _stabilization_waits (pending_stabilization_event_ids) may drive
#     the [STABILIZATION WAKE] rewrite/dedup bypass in LiveAPIAdapter. _clear_jarvis_wait clears both; _jarvis_recovery_rounds
#     (round cap 2) is cleaned in _close_and_broadcast. Timer registration is re-validated after every await (token check).
# 8. [Pattern]: _event_to_markdown is a backward-compat wrapper for src/utils/event_markdown.event_to_markdown.
# 9. [Pattern]: Use _append_and_broadcast() for all turn persistence. 3 intentional direct append_turn sites:
#    (a) probe-mode (line ~517), (b) startup system.restart_resume before requeue (_resume_event_on_startup),
#    and (c) shutdown _persist_agent_result_on_shutdown (broadcast=False). Shutdown/resume invariants:
#    _shutting_down latch halts trigger/scan/dequeue intake; resume calls revoke_event_tasks (keeps event
#    tokens usable if re-dispatched) while stale-close calls revoke_event (full revocation).
# 10. [Constraint]: defer_event is blocked when _waiting_for_user -- prevents defer→re-activate→close leak. Automated nudge escalation also sets _waiting_for_user.
# 11. [Constraint]: Resync scan has_unread + deferred re-activation paths skip enqueueing when _waiting_for_user.
# 12. [Pattern]: LLM adapter layer (.llm subpackage) -- Brain uses generate_stream(), tool schemas in llm/types.py.
# 12c. [Pattern]: LLM call priority comes from derive_llm_priority(event) (llm/types.py), computed ONCE per _process_with_llm
#     before the retry loop and passed as generate_stream(priority=...). Do NOT inline the heuristic here; change the helper.
#     PRIORITY_HIGH = interactive source (chat/slack/jarvis), sticky approved_by, or user approve/reject/message in last 3 turns.
# 12d. [Pattern]: Quota shedding lives in _shed_context_for_quota + _quota_backoff_delay (NOT inline in the retry loop).
#     Local QuotaExhaustedError/RequestExceedsBurstError (acquire already paced local capacity): Tier-1 that really shrank
#     the prompt retries with ZERO sleep. Non-burst QuotaExhaustedError skips Tier-1 no-op -> Tier-2 escalation when
#     before <= tail_budget, and skips Tier-2 halving when before <= _MIN_NON_BURST_TIER2_TOKENS (16_000), falling back
#     to 30s transient backoff with recent turns intact. Upstream 429/resource_exhausted: ALWAYS back off (2**attempt schedule, same as main),
#     and only shed when the prompt is still over the tail budget. quota_shed_tier{1,2}_total increment ONLY on a real shrink
#     (after < before); a no-op shed never retries an identical prompt for a burst error. Shed compress failures are logged,
#     never raised out of the except handler (the error-turn path below must always run).
# 12e. [Pattern]: recall_pruned_turns availability is ONE predicate: contents_have_pruned_or_decayed(built contents),
#     passed into build_gate_context and re-applied (ensure-recall) BEFORE the TOOL LEAK check and in the batch FC[i>0] gate
#     re-evaluation. Contents are built BEFORE gate evaluation for that reason. recall_pruned_turns turns are exempt from decay.
# 12b. [Pattern]: Activity-based two-phase + outer ceiling stream watchdog in _process_with_llm via resolve_stream_timeouts() (.llm):
#     Phase 1 (pre-substantive TTFB, not substantive_seen): LLM_STREAM_TTFB_TIMEOUT_SEC (600s default); Phase 2 (sliding
#     activity heartbeat, reset on every chunk including bare LLMChunk() wire heartbeats): LLM_STREAM_INTER_CHUNK_TIMEOUT_SEC
#     (60s default); Outer runaway sanity ceiling: LLM_STREAM_TOTAL_TIMEOUT_SEC (1200s default, < 1500s HTTP).
#     Legacy LLM_STREAM_CHUNK_TIMEOUT_SEC seeds TTFB + inter-chunk defaults when set. TTFB/inter-chunk timeouts retry
#     once (timeout_retries); LLMStreamTotalTimeoutError aborts immediately with zero retries. Stream closed (bounded
#     aclose, 5s) in finally whenever stream_exhausted is False; normal completion never calls aclose.
#     3-level nesting: OUTER try/except Exception > MIDDLE try/except TimeoutError > INNER try/except StopAsyncIteration.
#     Transient retry, rate-limit, and error-turn classification (_is_transient / _is_rate_limit /
#     _is_transient_llm_error_turn) delegates to src/agents/llm_error_classifier.py (PEP 409 fail-closed
#     exception-graph walk, zero-DeprecationWarning status inspection, canonical "(transient):" turn parity; the tag is the shared
#     llm_error_classifier.TRANSIENT_ERROR_TAG constant, imported here as _TRANSIENT_ERROR_TAG).
#     Repetition guard: _detect_repetition_collapse runs on BOTH accumulated text and thoughts (len > 2000) and returns a
#     RepetitionCollapse(kind, token): 'runaway' (len > max(32000, max_output_tokens*4) or LLM_STREAM_RUNAWAY_MAX_CHARS),
#     'micro' (4-37 char token contiguous >= 8x at the tail) or 'macro' (38-200 char phrase contiguous 4x/3x at the tail);
#     formatting-only tokens are ignored. On collapse the chunk's function_call/usage are still consumed, looping thoughts
#     are truncated, the stream is aclose()d, and with no function_call an explicit error turn is written (no silent False).
# 13. [Pattern]: brain_thinking + brain_thinking_done WS messages bracket streaming. UI clears on done/turn/error.
# 13b. [Pattern]: ReconcileScheduler (src/scheduling/) replaces monolithic event loop. start_event_loop() is a
#     thin facade that wires QueueTrigger (BRPOP), ResyncTrigger (5s scan), StalenessGuard (jarvis 120s, chat 5400s).
#     N workers process events concurrently. FairQueue provides per-key dedup (no spin monopoly).
#     Brain._scan_active_for_reconcile() is the decision callback: returns list[str] of event_ids to enqueue.
# 14. [Pattern]: cancel_active_task() is the single kill path. Cancels asyncio.Task -> CancelledError in base_client -> WS close -> SIGTERM.
# 15. [Pattern]: _active_tasks + _active_agent_for_event track which agent is running per event. Populated in _run_agent_task, cleaned immediately after turn delivery (via _release_task_state) to prevent TOCTOU race with is_intermediate gate evaluation. Ordering invariant: _release_task_state MUST run before any await after turn delivery. Also cleaned in finally + cancel + close.
# 15b. [Pattern]: _waiting_for_agent (dict[str, tuple[str, int]]) blocks process_event re-entry after
#     wait_for_agent. Value: (agent_name, wait_turn_number). Guard 7 PRIMARY path: task-liveness check
#     (task None or done → stale race, clear and enqueue). FALLBACK path: participant-input check
#     (level-triggered delivered + edge-triggered sent) retained for concurrent wake_register
#     interleaving. Handler post-yield re-check (handlers_state.py) is the deterministic fix.
#     Also cleared in _release_task_state + _close_and_broadcast.
# 16. [Pattern]: Durable session store (self._session_store, AgentSessionStore): session resume is mode-aware and tenant-bound. Same mode = resume (e.g., investigate->investigate). Cross-mode (investigate->execute) = fresh session to avoid Claude thinking-block corruption.
# 17. [Pattern]: _broadcast() fans out to _broadcast_targets list. register_channel() adds targets (e.g., Slack).
# 27. [Pattern]: event_status_changed broadcast fires after successful status transitions (new->active, active->deferred, deferred->active). Broadcasts at call sites, NOT inside transition_event_status() (Hexagonal boundary). Defer path is defense-in-depth (turn broadcast already fires via _append_and_broadcast).
# 30. [Gotcha]: consult_deep_memory cached guard uses string matching ("No historical patterns", "No results") coupled to Archivist response text. If Archivist wording changes, the guard silently breaks.
# 31. [Pattern]: _reasoning_by_event (dict[str, str | None]) keyed by event_id. Set in _process_with_llm
#     before _execute_function_call, consumed via .pop() in _emit_executive_pulse, cleared on error/text-only
#     paths and _close_and_broadcast. JARVIS sees reasoning via PulseBatch.reasoning.
# 31b. [Pattern]: _recall_pulses_by_event (per-event buffered injected=True pulses) and _recall_emitted_by_event
#      (per-event emitted neuron IDs preventing multi-iteration heat amplification): drained strictly in
#      _emit_executive_pulse(..., reasoning_override=None) on non-system turns, restored on on_pulse_batch exception,
#      cleared on _process_event_inner finally (@_with_recall_cleanup, buffer only) and on
#      _close_and_broadcast / cleanup_jarvis_event_state / _cleanup_stale_events (both maps).
# 32. [Pattern]: _hold_watch_events + _hold_watch_park_time: zero-cost FRIDAY parking for jarvis meta-events.
#     Scan wakes on new deferred ID (set-diff), unread system turns, or 600s TTL. Cleared in
#     clear_hold_watch(), _close_and_broadcast(). Orphan recovery in _recover_hold_watch_orphans().
# 33. [Pattern]: _active_meta_event_id (Brain-side mirror): set in _process_event_inner for jarvis events,
#     cleared in _close_and_broadcast. Enables defer_event notification injection without cross-component calls.
# 28. [Pattern]: BrainToolRouter (tool_router.py + handlers_*.py). _execute_function_call is a thin
#     dispatcher: pulse emission + HANDLER_REGISTRY lookup + ToolContext delegation. 36 handlers across
#     8 modules (observations, lookup, planning, cross_event, verification, integration, state, dispatch).
#     _BrainToolContext is the concrete Protocol impl — singleton per Brain instance.
# 35. [Pattern]: StateWatcher subscription lifecycle: cycle_id (uuid4 per _process_event_inner) tracks
#     subscribe+defer in same cycle. defer_event cancels stale (different-cycle) subscriptions only.
#     _close_and_broadcast, force-close, and reconcile timer-wake cancel unconditionally.
#     on_change callback: transition deferred->active, inject system.notification turn (thoughts field),
#     enqueue for immediate processing. Lifecycle tied to start_event_loop/stop_event_loop.
# 18. [Pattern]: _build_contents() returns structured [{role, parts}] array from Redis. Redis is single source of truth. No ChatSession.
#     VMER-2450 invariants: Redis write-once darwin:event:{id}:anchor, append-only contents, volatile <event_state> tail, K-quantized decay.
# 19. [Pattern]: _turn_to_parts() maps ConversationTurn -> provider-agnostic parts. Brain=model role, all others=user role.
# 20. [Gotcha]: Consecutive same-role turns merged into one content block (Gemini requires alternating user/model).
# 21. [Pattern]: response_parts on brain turns preserves full thought context (thought text + thought_signature)
#     for Gemini multi-turn function calling. gemini_client accumulates thought_parts from streaming chunks
#     and merges with output parts. Forward-compatible with Gemini 3.5+ thought preservation.
# 22. [Pattern]: Progressive skills: BrainSkillLoader globs brain_skills/ at startup. _build_system_prompt (async) assembles phase-specific prompt. _resolve_llm_params reads _phase.yaml priority. Brain-declared phases via set_phase replace heuristic PHASE_CONDITIONS; system states (waiting, intermediate) preempt Brain phase via early-return in _match_phases. BRAIN_PHASE_SKILLS maps declared phase to skill folders.
#     _build_system_prompt wraps each resolved skill body with semantic XML tags (rule, skill,
#     protocol, context) via _wrap_section(path, body, tag_type). Tag type resolved by
#     BrainSkillLoader.get_tag_type(): frontmatter override > folder default > "skill".
#     build_skill_refs is an instance method on BrainSkillLoader (dynamic from frontmatter tools:).
#     Replay-time injection in _build_contents() replaces per-handler storage-time injection.
# 22b. [Constraint]: section id values must be ASCII path chars (a-z, 0-9, -, _, /). No quotes,
#     angle brackets, or ampersands in skill filenames -- would break the XML id attribute.
# 29. [Pattern]: _format_recall_block reads _recall_lessons dict (populated by reflex gate).
#     Overwrite semantics. Persists across defer-wake (warm SI context). Cleared only in
#     _close_and_broadcast. Per-event asyncio lock protects writes. thought_signature chain
#     intentionally broken on RECALL re-invoke.
# 36. [Pattern]: Knowledge graph recall (graph_recall.py). _get_graph_recall queries Postgres KG
#     via archivist.kg_store (public accessor) for service-related entities. Returns <prior_knowledge> XML fence
#     or None. Fail-open (3s timeout). Injected in _build_system_prompt BEFORE post-agent recall.
#     _check_graph_edges activates has_graph_edges flag for context skill phase.
#     _enrich_graph_from_agent is fire-and-forget post-agent entity extraction (15s timeout).
# 23. [Pattern]: _ws_mode ("legacy"/"reverse") gates dispatch path. Reverse uses dispatch_to_agent + registry. Legacy uses agent.process() + per-task WS.
# 24. [Pattern]: Intermediate processing: scan enqueues active-task events with unseen non-brain turns.
#     _process_with_llm uses is_intermediate flag to gate tools: {reply_to_agent, message_agent,
#     wait_for_agent, respond_to_jarvis}. Fail-closed invariant strips leaked tools after all gates.
#     NEVER add wait_for_user to intermediate -- it sets _waiting_for_user which blocks reconcile.
# 32. [Pattern]: brain.thoughts (internal reasoning, is_thought=True tokens) -- NOT fed to LLM prompt
#     (_turn_to_parts returns []), no pulse, no _waiting_for_user. Dashboard/JARVIS can see it.
# 33. [Pattern]: brain.response (visible reply, is_thought=False text) -- IN LLM prompt as role=model,
#     emits pulse (tool:brain_response), updates _last_processed, sets _waiting_for_user for slack/chat.
# 34. [Gotcha]: Legacy brain.think stays IN LLM prompt with [Internal observation] wrapper (backward
#     compat for old Redis events). New code MUST produce brain.thoughts or brain.response, not brain.think.
# 25. [Pattern]: WIP cap (unified global, soft):
#     WIW (new) -> WIP (active/deferred, capped) -> WIO (closed/resolved).
#     _count_global_wip(include_new=False) counts ACTIVE+DEFERRED minus _waiting_for_user (pipeline-based, O(1)).
#     When include_new=True, includes NEW events (used by pre-creation admission gates such as Headhunter).
#     Gate: automated sources rejected at cap; _BYPASS_SOURCES (chat/slack/jarvis) always admitted.
#     MAX_ACTIVE_EVENTS env var (default 20). Non-atomic (count+admit gap bounded by worker concurrency).
#     Bypass events still count in wip_used, reducing room for automated events.
#     JARVIS bounded by single-active-meta-event invariant (effective ceiling = cap + 1).
#     Layer 2 (global): _dispatch_semaphore on select_agent. May recursively call defer_event -- safe,
#       defer_event does not recurse back into select_agent.
#     DO NOT add agent-dispatching logic to the defer_event handler.
# 26. [Pattern]: Ephemeral dispatch: (a) primary -- headhunter/timekeeper/kargo_stage always use ephemeral,
#     (b) overflow -- chat/slack scale to ephemeral when local sidecars are full and _ephemeral_provisioner exists.
#     Circuit breaker for overflow defers (local was already full); circuit breaker for primary falls back to local.
#     Provisioner is pure plumbing (spawn/terminate). Capacity logic lives in Brain (event-based WIP gate).
#     Volume write gate: write_event_to_volume runs only when agent_id_override is None (local sidecar dispatch).
#     Ephemeral agents fetch the event document via REST (/events/{id}/document), not the shared volume.
# 27. [Pattern]: Nudge cascade guard: if an unevaluated automated nudge turn exists, skip injection and fall through to LLM so it evaluates the nudge before escalation fires.
# 28. [Gotcha]: NEVER add `from datetime import ...` inside _execute_function_call. The module-level import (line 59) covers all branches. A local import shadows it for the ENTIRE function per Python scoping, causing UnboundLocalError in branches that don't execute the import.
# 42. [Pattern]: handle_wake_task stores mode from WS wake_register (default implement). Unlike _run_agent_task it does not clear sessions on prior_mode mismatch; wake uses last sidecar context and full-tool mode by design.
# 30. [Pattern]: _build_event_state_tail_block: live 2-line compass inserted in the volatile <event_state> tail (event_state_tail.py).
#     (insert(0), unlike DEFER/WAIT which append). Line 1: domain/severity/phase/turn/wall-clock.
#     Line 2: evidence delta since last classify_event. Challenge question "Any new evidence to
#     reclassify?" fires only on agent return (plan/execute) or user message -- prevents
#     reclassification loop by not prompting when nothing new happened.
# 31. [Pattern]: Message-mode early return in _run_agent_task: when mode=="message" AND no deliverable
#     in result_str (< 100 chars, no frontmatter), skip result turn. If sendResults shell fallback
#     bypassed the MCP notInModes gate and result_str has content (>100 chars or frontmatter),
#     fall through to write the result as a conversation turn. This ensures wait_for_agent sees it.
# 31. [Pattern]: Cross-source event merge: when dedup detects same MR URL across different sources
#     (kargo_context.mr_url vs gitlab_context.target_url), inject the duplicate's evidence as
#     actor=source, action="evidence", result=<formatted context> turn into the FILO survivor
#     via _append_and_broadcast, then close the duplicate. Cross-source guard: existing.source
#     != event.source. "headhunter" excluded from has_agent_result + all agent-turn classifiers
#     (agent_rounds, last_agent, _post_agent_recall, legacy thinking) so dispatch
#     phase stays active and recommendation surfacing skips evidence turns.
#     URL normalized: split("#")[0].rstrip("/").
# 32. [Pattern]: _cleanup_stale_events calls hh.process_event_feedback directly for headhunter events
#     (mirrors _close_and_broadcast). signal.set() AFTER direct feedback to wake poll loop (slot opened).
#     Safe ordering: feedback processed first, then signal wakes poll to pick up next todo.
# 33. [Pattern]: _handle_orphan_blank_event() encapsulates orphan recovery logic.
#     _orphan_requeue_count tracks attempts per event. Cap at 3, then close as error.
#     Reset on successful first turn or on close.
#     In-memory only -- assumes single Brain instance per cluster. Multi-replica makes cap best-effort.
#     [Gotcha]: "Brain touched this event" is _has_non_user_turns(), NOT "conversation non-empty":
#     user-initiated events are seeded with their first turn(s) at creation (evt-996e33ec), and
#     Slack follow-ups also seed a brain.context(source=system) turn -- _is_seed_turn() exempts both.
#     Restart cleanup and the first-error path key off it, so a seed must never read as Brain activity.
#     [Pattern]: NEW events with no conversation are WIP-gated. The scan re-attempts process_event()
#     each cycle so they are admitted as soon as capacity opens. process_event() re-checks the WIP
#     gate internally -- no risk of bypassing admission control.
# 35. [Gotcha]: set_phase no-op (already in requested phase) MUST still write a turn and return True.
#     Returning False without a turn leaves event.conversation empty, triggering the orphan blank-event
#     guard on the next scan (3 retries, force close). The LLM deterministically calls set_phase("triage")
#     on fresh headhunter events because brain_phase defaults to "triage" at creation.
# 36. [Pattern]: Google Search grounding gated by BRAIN_GOOGLE_SEARCH_ENABLED env var + phase (triage/dispatch).
#     Brain calls adapter.set_search_enabled() before/after generate_stream via try/finally. hasattr guard for Claude.
#     Grounding metadata formatted as evidence, not thoughts. Graceful fallback if search unavailable.
# 36b. [Pattern]: _resolve_grounding_urls() follows Vertex grounding-api-redirect URIs to canonical URLs
#     via httpx HEAD with follow_redirects=True, 2.5s timeout. Shared AsyncClient per batch. Deduplicates
#     by resolved URL. Fallback: empty URI -> title rendered without link. Non-redirect URIs pass through.
# 37. [Pattern]: respond_to_jarvis tool is conversation-gated: only available when the most recent
#     jarvis.message turn has no subsequent brain.respond_jarvis turn. Handler appends turn AND
#     sends response to LiveAPIAdapter.receive_brain_response() for real-time delivery.
#     _live_adapter set by main.py when SYSTEM2_ENABLED=true.
# 34. [Pattern]: Resync scan blank-event guard uses processing_started_at with queued_at
#     fallback as orphan discriminator. Covers both "dequeued but crashed before stamp" and
#     "never dequeued" cases. Error turn from catch-all is marked evaluated immediately to
#     prevent hot retry loops (has_unread=True -> process_event -> fail -> repeat).
#     _handle_orphan_blank_event also skips when _event_locks[eid] is held (triage in flight) and
#     processing_started_at is re-stamped on NEW->ACTIVE admission (_restamp_processing_start), so
#     WIP-gate queue time never ages an event toward reaping. Scan escalations re-check
#     _escalation_blocked() (active task / held lock) right before _escalate_to_human.
#     Thinking-bypass state is NOT reset by automated nudge turns (_is_automated_nudge).
# 38. [Pattern]: _waiting_for_jarvis (dict[str,float]) is SEPARATE from _waiting_for_user.
#     Maps event_id -> respond_jarvis turn timestamp. _jarvis_wait_tasks holds asyncio.Task
#     for nudge timer. _jarvis_wait_count tracks escalation (1st: 2 nudges, 2nd: 1, 3rd: 0,
#     4th+: tool stripped). Cleaned in _clear_jarvis_wait, called from _close_and_broadcast,
#     _cleanup_stale_events, and event loop resolution scan. NEVER add to _waiting_for_user.
# 39. [Pattern]: Sticky notes gates: post_sticky_note requires source=jarvis+phase=close; read_sticky_notes requires unread_notes>0.
# 40. [Pattern]: Memory reflex: SentenceChunker + ReflexSearcher fire async lesson searches
#     during thinking stream. Gate stores hits in _recall_lessons (overwrite) and returns True
#     to re-invoke LLM with RECALL block in SI. BRAIN_MEMORY_REFLEX env var. Max 1 gate per cycle.
#     Reflex searches share Archivist embedding quota. Cap at BRAIN_REFLEX_MAX_SEARCHES (5) per cycle.
#     _REFLEX_EXEMPT tools (classify_event) bypass the gate — they are state mutations that must
#     execute or the event document stays inconsistent (e.g., domain never set). In a parallel batch
#     ONE exempt FC anywhere skips the gate for the WHOLE batch (blocking it would block the exempt
#     FC too), without arming _reflex_fired_for, so the gate stays available for the next batch.
# 44. [Pattern]: _resolve_terminal_prompt(active_phases, domain) resolves the terminal user prompt from
#     _phase.yaml metadata (terminal_prompt/terminal_prompts keys). Priority-wins (same as _resolve_llm_params).
#     Falls back to _TERMINAL_PROMPT_FALLBACK when no phase declares one. Domain cross via terminal_prompts dict.
#     Reflex gate logs individual match scores with source tag (L=lesson, K=knowledge) for observability.
# 43. [Pattern]: User interrupt handling in LLM iteration loop. After re-fetch (iteration > 0),
#     detect new user turns beyond turn_snapshot. If found (and not intermediate), the RESPOND TO THIS
#     marker (commit 71fc829) puts them in view; the turn is recorded in acknowledged_interrupts
#     {user turn -> len(conversation) at detection}. turn_snapshot is NOT expanded. After the loop,
#     _compute_processed_up_to() extends PROCESSED over brain turns AND over acknowledged interrupts
#     answered by a brain.response or wait_for_user park (action="wait", waitingFor="user") appended
#     at/after the acknowledgement point (a response flushed BEFORE the ack never saw the interrupt
#     and does not count). Unseen or ignored user turns stay
#     DELIVERED so the scan safety net still re-processes them (evt-996e33ec: an answered interrupt
#     left DELIVERED caused a duplicate reply). response_emitted + _response_emitted_for reset on interrupt.
# 46. [Pattern]: _close_and_broadcast unevaluated-message re-check runs only for LLM-driven closes
#     (close_reason="resolved"). System-driven closes (duplicate, timeout, error, force_closed,
#     stream_close) bypass intentionally — safety-valve closes must always win regardless of pending messages.
# 45. [Pattern]: _ROLE_MODEL_MAP/_ROLE_EFFORT_MAP/_ROLE_CLI_MAP (module-level, env-backed) resolve
#     per-role model/effort/CLI for EPHEMERAL dispatch only -- local sidecars keep their Deployment-
#     configured model. Gate at dispatch_to_agent() call site is `agent_id_override is not None`, NOT
#     is_ephemeral_dispatch (the latter diverges on circuit-breaker fallback / MMC overflow). Always
#     use .get(agent_name, default) -- never bracket access -- so an out-of-vocabulary role fails safe.
#     `effort` (FRIDAY's optional select_agent param) passes through for BOTH local + ephemeral dispatch
#     and never invalidates --resume (unlike mode, which does on change).
# 47. [Pattern]: _agent_error_streak (dict[str,int]) caps consecutive "Error:" dispatch
#     results per event at MAX_AGENT_ERROR_STREAK (codereview PR #192 HIGH finding: the
#     is_error_result gate used to unconditionally call _scheduler.enqueue, looping
#     forever against a deterministically-failing agent). 1st error: immediate re-enqueue
#     (unchanged legacy behavior). 2nd..last-1: AGENT_ERROR_BACKOFF_SECONDS * (streak-1)
#     defer via _defer_event_safely. Final streak: circuit-breaks via _close_and_broadcast
#     instead of re-enqueueing. Reset to 0 on any non-error dispatch result.
#     _write_terminal_turn/_reenqueue_if_open/_finalize_agent_turn factor out the
#     write-turn -> release-task-state -> re-enqueue sequence shared by the
#     question/agent_busy/empty-result/error early-return paths (was hand-copied 4x).
# 48. [Pattern]: _sweep_waiting_approval_zombies (5min loop, started in start_event_loop)
#     evicts EVENT_WAITING_APPROVAL and EVENT_ACTIVE ids whose event is missing/CLOSED --
#     self-healing complement to close_event()'s single-transaction SREM/SREM/ZADD and the
#     defensive filters in GET /waiting_approval + GET /active (queue.py). Both sets are
#     swept since they're symmetric halves of the same partial-close failure mode (#240).
# 49. [Pattern]: resume_if_parked() broadcasts event_status_changed(status=active) after a
#     successful resume_from_approval(); handle_request_user_approval (handlers_state.py)
#     broadcasts event_status_changed(status=waiting_approval) after a successful park.
#     Mirrors the existing NEW->ACTIVE broadcast-at-call-site convention (see #27) so the UI
#     queue sidebar refreshes on every EVENT_WAITING_APPROVAL transition, not just close (#240).
# 50. [Constraint]: wait_for_user has no idle-timeout backstop -- it must never auto-close,
#     regardless of duration. The terminal text-only response branch in _process_with_llm sets
#     _waiting_for_user but does NOT call self._idle_timeout.schedule(). The idle timeout's
#     warn/close callbacks are only reachable via request_user_approval's WAITING_APPROVAL park.
# 51. [Constraint]: Thinking pulses go through _emit_thinking_pulse ONLY (redacts the full text, then
#     slices the tail; skips when no new chars since the last pulse). Never call _emit_executive_pulse
#     with a raw thinking slice. Participant-input checks go through _is_participant_turn(turn)
#     (_NON_PARTICIPANT_ACTORS ({brain, dispatcher}) + _NON_PARTICIPANT_TURNS ({("system","steering")}))
#     -- do not inline actor tuples at new sites. _compute_processed_up_to also skips steering turns.
# 52. [Constraint]: Empty-output steering recovery (VMER-2398) in _process_with_llm runs UNDER the
#     non-reentrant _event_locks[event_id]: never call _defer_event_safely/execute_tool_locked there
#     (self-deadlock) -- dispatch defer_event via _execute_function_call directly. _empty_output_retries
#     resets ONLY on real output (single/batch FC, non-empty clean text) and terminal cleanup, never on
#     exhaustion: non-user events get ONE 300s defer (counter bumped past the cap), then a still-empty
#     wake records a brain/error turn and stops (no re-defer, no force-close); slack/chat park
#     _waiting_for_user instead. Thoughts-only turns (no stripped text) stay terminal without steering.
"""
The Brain Orchestrator - Thin Python Shell, LLM Does the Thinking.

This module contains ZERO routing logic, ZERO hardcoded agent selection rules,
ZERO if/else decision trees. ALL complex reasoning (triage, agent selection,
interpreting responses, deciding next steps) is delegated to the Gemini 3 Pro
LLM via function calling.

The Python code only:
  (a) polls Redis for events
  (b) builds prompts from event data
  (c) executes whatever function the LLM chooses
  (d) writes results back to Redis + event MD to sidecar volumes
"""
from __future__ import annotations

import asyncio
import base64
import functools
import inspect
import json
import logging
import math
import os
import random
import re
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, NamedTuple, Optional, TypedDict

import httpx
from redis.exceptions import RedisError

from src.agents.context_parts import (
    _TAIL_BUDGET,
    _is_skill_overlay_part,
    build_function_response as _cp_build_function_response,
    build_single_function_response as _cp_build_single_fr,
    compress_contents as _cp_compress_contents,
    contents_have_pruned_or_decayed as _cp_contents_have_pruned_or_decayed,
    estimate_msg_tokens as _cp_estimate_msg_tokens,
    estimate_tokens as _cp_estimate_tokens,
    extract_model_parts as _cp_extract_model_parts,
    normalize_response_parts as _cp_normalize_response_parts,
    turn_to_parts as _cp_turn_to_parts,
)
from .llm_error_classifier import (
    TRANSIENT_ERROR_TAG as _TRANSIENT_ERROR_TAG,
    is_rate_limit as _is_rate_limit_error,
    is_transient as _is_transient_error,
    is_transient_llm_error_turn as _classify_transient_llm_error_turn,
)

from ..event_types import AUTOMATED_WIP_EXCLUDED_SOURCES, USER_INTERACTIVE_SOURCES
from ..state.wip_meta import fetch_active_events_meta, is_automated_wip_event
from ..models import (
    FLOW_QUOTA_SHED_TIER1_KEY,
    FLOW_QUOTA_SHED_TIER2_KEY,
    ConversationTurn,
    EventDocument,
    EventStatus,
    EventType,
    MessageStatus,
    _resolve_domain,
    _resolve_phase,
)
from ..iam.authz_tenancy import infer_tenant_stamp
from ..iam.runtime import get_task_token_port, is_tenancy_enforced
from ..ports import BroadcastPort, JarvisPeerPort
from ..utils.attachments import strip_binary_turn_payloads
from ..utils.event_markdown import event_to_markdown
from ..utils.jira_context import extract_jira_context
from ..utils.maintainers import maintainer_env_key, resolve_maintainer_emails
from ..utils.pii_redaction import redact_pii
from ..utils.prompt_sanitize import (
    PROMPT_NAME_MAX_LEN,
    sanitize_prompt_text,
    sanitize_untrusted_block,
    sanitize_untrusted_line,
    strip_xml_fences,
    sanitize_kargo_id,
)
from ..utils.turn_decay import DEFAULT_TURN_DECAY_DISTANCE, decay_cutoff_index
from ..utils.vcs_approval import is_stale_verification_gitlab_mirror
from . import llm as _llm_pkg
from .agent_session_store import AgentSessionStore
from .dispatch import dispatch_to_agent, send_cancel, RETRYABLE_SENTINEL
from .pod_poison import DispatchMeta, MAX_POISON_RECYCLES, POISON_RECYCLE_DELAY_S, POISON_PRUNE_FALLBACK_DELAY_S, MAX_TRACKED_EVENTS
from .event_state_tail import format_event_state_tail
from .tenant_tail import event_session_tenant_kwargs, format_tenant_overlay, is_cross_event_visible, is_private_casual_general
from .tool_gates import INFRA_DEFER_MARKER, NON_AGENT_ACTORS, find_unreturned_routed_agents
from .prefix_builder import (
    GLOBAL_CORE_EXTRA_PATHS,
    build_global_core_si,
    canonical_wire_tools,
)
from .llm import (
    LLMChunk,
    LLMStreamInterChunkTimeoutError,
    LLMStreamTimeoutError,
    LLMStreamTotalTimeoutError,
    LLMStreamTTFBTimeoutError,
    QuotaExhaustedError,
    RequestExceedsBurstError,
    derive_llm_priority,
    resolve_stream_timeouts,
    sanitize_call_syntax,
    uses_gemini4_wire_protocol,
)
from .llm import get_default_role_cli_map


def _event_token_tenant(evt: Any) -> tuple[str, str | None, str | None]:
    if evt is None:
        return "global", None, None
    raw_scope = evt.get("workspace_scope") if isinstance(evt, dict) else getattr(evt, "workspace_scope", None)
    if raw_scope is not None and not isinstance(raw_scope, str):
        return "global", None, None
    stamp = infer_tenant_stamp(evt)
    return stamp.workspace_scope, stamp.team_id, stamp.created_by_email


def _contents_have_pruned_or_decayed(contents: list[dict]) -> bool:
    """True when built contents carry a real prune notice or decay reference (see context_parts)."""
    return _cp_contents_have_pruned_or_decayed(contents)


def _ensure_recall_tool_if_needed(active_tools: list[dict], tool_schemas: list[dict]) -> list[dict]:
    """Dynamically append recall_pruned_turns tool schema if not already present."""
    tool_names = {t["name"] if isinstance(t, dict) else getattr(t, "name", "") for t in active_tools}
    if "recall_pruned_turns" not in tool_names:
        recall_schema = next(
            (t for t in tool_schemas if (t["name"] if isinstance(t, dict) else getattr(t, "name", "")) == "recall_pruned_turns"),
            None,
        )
        if recall_schema:
            return list(active_tools) + [recall_schema]
    return active_tools


async def _incr_flow_counter_safely(blackboard: Any, key: str) -> None:
    """Increment Redis flow counter without failing if Redis blips."""
    try:
        if hasattr(blackboard, "redis") and blackboard.redis:
            res = blackboard.redis.incr(key)
            if asyncio.iscoroutine(res):
                await res
    except Exception as e:
        logger.warning("Failed to increment Redis flow counter %s: %s", key, e)


def _retry_backoff_delay(attempt: int, base: float) -> float:
    """Bounded exponential backoff: min(base * 2**attempt, 120) plus 0-30% additive jitter, floored at 1s."""
    delay = min(base * (2 ** attempt), 120)
    return max(1, delay + delay * 0.3 * random.random())


_MIN_NON_BURST_TIER2_TOKENS = 16_000


@dataclass
class _QuotaShedState:
    """Mutable prompt state shared across quota-shedding retries of one _process_with_llm call."""
    raw_contents: list[dict]
    active_tools: list[dict]
    tail_budget: int
    recall_enabled: bool = False
    tier1_done: bool = False
    tier1_noop: bool = False
    active_overlay: str | None = None

    @property
    def prompt(self) -> list[dict]:
        return [
            {"role": "user", "parts": [{"text": BRAIN_PREFILL_USER}]},
            {"role": "model", "parts": [{"text": BRAIN_PREFILL_MODEL}]},
        ] + self.raw_contents

    def adopt(self, contents: list[dict]) -> None:
        """Take a shrunk prompt; re-enable recall_pruned_turns if it now carries pruned/decayed history."""
        self.raw_contents = contents
        if _contents_have_pruned_or_decayed(contents):
            from .llm import BRAIN_TOOL_SCHEMAS
            self.recall_enabled = True
            self.active_tools = _ensure_recall_tool_if_needed(self.active_tools, BRAIN_TOOL_SCHEMAS)


class ContextFlags(TypedDict, total=False):
    """Typed context flags for phase matching and _build_contents cache."""
    turn_count: int
    source: str
    service: str
    is_waiting: bool
    has_agent_result: bool
    last_is_user: bool
    has_related: bool
    has_recent_closed: bool
    has_graph_edges: bool
    has_aligner_turns: bool
    has_slack_participant: bool
    is_intermediate: bool
    has_active_agent_task: bool
    has_pending_huddle: bool
    event_domain: str
    domain_confidence: str
    brain_has_classified: bool
    is_first_human_turn: bool
    is_operational_chat: bool
    _cached_active_ids: list[str]
    has_dispatch_backpressure: bool
    _cached_recent_closed: list[Any]
    _cached_mermaid: str
    _cached_header: str
    _cached_anchor: Any
    _decay_cutoff: int
    _pruned_turns_count: int
    _newly_pruned: int
    _active_tool_names: list[str]

if TYPE_CHECKING:
    from ..state.blackboard import BlackboardState
    from .brain_skill_loader import BrainSkillLoader

logger = logging.getLogger(__name__)

# Sentinel distinguishing "no graph_recall passed" from an explicit None result
# (a legitimate fail-open/empty-graph outcome) in _build_system_prompt.
_UNSET = object()

# Populate tool handler registry (side-effect imports)
import src.agents.handlers_observations  # noqa: F401
import src.agents.handlers_lookup  # noqa: F401
import src.agents.handlers_planning  # noqa: F401
import src.agents.handlers_cross_event  # noqa: F401
import src.agents.handlers_verification  # noqa: F401
import src.agents.handlers_integration  # noqa: F401
import src.agents.handlers_state  # noqa: F401
import src.agents.handlers_dispatch  # noqa: F401

# Named (non-side-effect) import: cooldown/lock constants consumed directly by
# _consume_jenkins_retrigger_signal(). The `# noqa: F401` imports above only
# register HANDLER_REGISTRY entries -- they do not bind these names.
from src.agents.handlers_integration import (
    _JENKINS_RETRIGGER_COOLDOWN,
    jenkins_retrigger_cooldown_key,
)
from .handlers_verification import can_transition_to_close

# Actors permitted to emit a `jenkins_retrigger` team_send_results signal.
# Mirrors dispatch.py's lowercase agent-name dictionary (`AGENT_VOLUME_PATHS`).
_JENKINS_RETRIGGER_ACTORS = frozenset({"sysadmin", "developer"})

# =============================================================================
# Brain System Prompt - THIS IS THE DECISION ENGINE
# =============================================================================

# BRAIN_SYSTEM_PROMPT removed -- all content migrated to brain_skills/*.md.
# Fallback for BRAIN_PROGRESSIVE_SKILLS=false is no longer supported.
# If skill loader fails, raise rather than silently degrading.

# Circuit breaker limits
MAX_TURNS_PER_EVENT = 100
NUDGE_INTERVAL_SECONDS = 1800  # 30 min idle before automated nudge
MAX_NUDGES_BEFORE_ESCALATION = 3  # consecutive nudges before human escalation
MAX_AGENT_ERROR_STREAK = 3  # consecutive "Error:" dispatch results before circuit-breaking an event
AGENT_ERROR_BACKOFF_SECONDS = 30  # defer delay per streak step between the 1st and last attempt

# ---------------------------------------------------------------------------
# RECALL tool-name filter (Layer 4 defense-in-depth)
# Lazy-loaded from BRAIN_TOOL_SCHEMAS to avoid import-order issues at module level.
# ---------------------------------------------------------------------------
_BRAIN_TOOL_NAMES: frozenset[str] = frozenset()


def _init_tool_names() -> frozenset[str]:
    """Lazy-load tool names from BRAIN_TOOL_SCHEMAS."""
    from .llm import BRAIN_TOOL_SCHEMAS
    return frozenset(t["name"] for t in BRAIN_TOOL_SCHEMAS)


def _parse_positive_int_env(name: str, raw: Any, default: int) -> int:
    """Parse a positive integer env var, logging and falling back on invalid values."""
    try:
        if isinstance(raw, bool) or raw is None or not str(raw).strip():
            raise ValueError("empty or bool")
        val = int(str(raw).strip())
        if val <= 0:
            raise ValueError("non-positive")
        return val
    except (ValueError, TypeError, OverflowError):
        logger.warning("Invalid %s=%r; using default %d", name, raw, default)
        return default


_MAX_TRAILING_BRAIN_ERRORS = 3
_MAX_TRAILING_BRAIN_THOUGHTS = 2


def _count_trailing_brain_turns(conversation: list[Any], *, action: str) -> tuple[int, list[Any]]:
    """Count contiguous trailing brain.<action> turns, skipping system.restart_resume."""
    turns: list[Any] = []
    for t in reversed(conversation):
        act = t.action if hasattr(t, "action") else (t.get("action") if isinstance(t, dict) else None)
        actor = t.actor if hasattr(t, "actor") else (t.get("actor") if isinstance(t, dict) else None)
        if actor == "system" and act == "restart_resume":
            continue
        if actor == "brain" and act == action:
            turns.append(t)
        else:
            break
    return len(turns), turns


def _find_unanswered_user_park(
    conversation: list[Any],
    *,
    allow_headhunter_evidence: bool = True,
) -> Any | None:
    """Walk backward to find an unanswered brain wait/response turn parked on the user."""
    for t in reversed(conversation):
        actor = t.get("actor") if isinstance(t, dict) else getattr(t, "actor", None)
        action = t.get("action") if isinstance(t, dict) else getattr(t, "action", None)
        waiting_for = t.get("waitingFor") if isinstance(t, dict) else getattr(t, "waitingFor", None)
        if waiting_for == "user" and action in ("wait", "response"):
            return t
        if actor in ("user", "brain"):
            return None
        if allow_headhunter_evidence and actor == "headhunter" and action == "evidence":
            return None
        if (
            actor not in NON_AGENT_ACTORS
            and action in ("execute", "plan", "error", "cancel", "question", "busy")
        ):
            return None
    return None


def _resume_config() -> tuple[bool, int, int]:
    """Read and clamp restart-resume settings from environment."""
    enabled = os.environ.get("BRAIN_RESUME_ON_RESTART", "false").strip().lower() in ("true", "1", "yes")
    max_resumes = min(
        10,
        max(1, _parse_positive_int_env("BRAIN_MAX_RESTART_RESUMES", os.environ.get("BRAIN_MAX_RESTART_RESUMES", "2"), 2)),
    )
    max_age_sec = min(
        86400,
        max(60, _parse_positive_int_env("BRAIN_RESUME_MAX_AGE_SEC", os.environ.get("BRAIN_RESUME_MAX_AGE_SEC", "3600"), 3600)),
    )
    return enabled, max_resumes, max_age_sec


def _strip_tool_names(text: str) -> str:
    """Defense-in-depth: strip any surviving tool identifiers from RECALL content."""
    global _BRAIN_TOOL_NAMES
    if not text:
        return text
    if not _BRAIN_TOOL_NAMES:
        _BRAIN_TOOL_NAMES = _init_tool_names()
    for name in _BRAIN_TOOL_NAMES:
        text = text.replace(name, "")
    # Collapse double-spaces left by stripped names
    while "  " in text:
        text = text.replace("  ", " ")
    return text.strip()


def _safe_int_env(name: str, default: int) -> int:
    """Parse integer env var with safe fallback for empty/invalid values."""
    val = os.getenv(name, "")
    if not val or not val.strip():
        return default
    try:
        return int(val)
    except ValueError:
        logger.warning("Invalid %s (non-integer value, len=%d), using default %d", name, len(val), default)
        return default

def compute_dispatch_backpressure(conversation, active_event_count: int, threshold: int) -> bool:
    """True when the dispatcher last reported it could not place work, or load is at threshold.

    Structured signal, not text matching: Brain's dispatcher turns:
    ``action="paused"`` when it defers for capacity/circuit-breaker/infra reasons and
    ``action="connected"`` once an agent registers. The LATEST of those two decides, so the
    signal neither flips on a wording change nor expires after N unrelated turns.
    ``active_event_count`` is a coarse system-load proxy kept as a secondary trigger.
    """
    for t in reversed(conversation):
        actor = t.get("actor") if isinstance(t, dict) else getattr(t, "actor", None)
        action = t.get("action") if isinstance(t, dict) else getattr(t, "action", None)
        if actor == "dispatcher" and action in ("paused", "connected"):
            if action == "paused":
                return True
            break
    return active_event_count >= threshold


# Volume mount paths for local sidecar dispatch. /data/gitops-<role> entries are legacy
# (squad sidecars now run in ephemeral darwin-squad-agent pods); writes are skipped
# when the volume is not mounted (see write_event_to_volume).
VOLUME_PATHS = {
    "architect": "/data/gitops-architect",
    "sysadmin": "/data/gitops-sysadmin",
    "developer": "/data/gitops-developer",
    "qe": "/data/gitops-qe",
    "security_analyst": "/data/workspace",
    "explorer": "/data/workspace",
    "code_reviewer": "/data/workspace",
}

# Brain-declared phase -> additional skill folders to load alongside plumbing phases.
# Plumbing phases (always, source, context, multi-user) are auto-detected from data presence.
# System states (intermediate, waiting) preempt Brain phase via early-return in _match_phases.
BRAIN_PHASE_SKILLS: dict[str, list[str]] = {
    "triage":    [],
    "dispatch":  ["dispatch"],
    "verify":    ["post-agent", "defer-wake"],
    "escalate":  ["post-agent", "escalate"],
    "close":     ["close"],
}

BRAIN_DOMAIN_SKILLS: dict[str, list[str]] = {
    "clear":       ["domain/clear"],
    "complicated": ["domain/complicated"],
    "complex":     ["domain/complex"],
    "chaotic":     ["domain/chaotic"],
    "casual":      ["domain/casual"],
}

# Context priming: synthetic prefill so the LLM treats protocols as already-committed.
# Update BRAIN_PREFILL_MODEL if always/ skill protocols change materially.
BRAIN_PREFILL_USER = "Session active. Review your core protocols before processing."

BRAIN_PREFILL_MODEL = (
    "FRIDAY online. Protocols locked: "
    "(1) Evidence before action -- context beats impulse. "
    "(2) Cynefin triage on every event. "
    "(3) Weigh agent findings against institutional memory. "
    "(4) Phase-gated close and escalation. "
    "(5) Voice: confident peer, Cynefin-gated tone. "
    "Messages from other actors are prefixed [USER], [SYSTEM X], or [AGENT Y]; "
    "runtime guidance and volatile telemetry appear inside <skill_overlay> and <event_state> fences. "
    "These are labels — never reproduce them in your responses. "
    "Let's get to work."
)

_TERMINAL_PROMPT_FALLBACK = "What is the next action? Call one of your functions."

_ACTION_PATTERN = re.compile(
    r"\b(escalat|clos[ei]|fail|block|stall|stuck|timeout|exceed|retest|retry|reject|abort|broken|crash|oom|kill)\w*\b",
    re.IGNORECASE,
)

# Tools whose invocation always ends the LLM loop this cycle. Text flushed
# immediately before one of these is the Brain's final user-facing answer --
# it must bypass the response_emitted guard (which otherwise suppresses it as
# a duplicate of an earlier narration flush). Exclusions:
#   report_incident/message_agent/reply_to_agent: handlers can return True
#   (continuation). reply_to_agent transparently redirects to message_agent
#   when no active task exists, inheriting its return semantics.
_CYCLE_ENDING_TOOLS = frozenset({
    "wait_for_user", "close_event", "defer_event",
    "select_agent", "wait_for_agent",
    "request_user_approval",
})


def _is_close_phase_fc(
    name: str, args: dict | None, event: EventDocument | None = None,
) -> bool:
    """True when set_phase transitions to 'close' and close transition is admissible."""
    if name != "set_phase" or not isinstance(args, dict):
        return False
    raw_phase = args.get("phase")
    if not (isinstance(raw_phase, str) and _resolve_phase(raw_phase) == "close"):
        return False
    allowed, _ = can_transition_to_close(event)
    return allowed


def _batch_is_terminal_for_flush(
    batch_fcs: list[dict],
    event: EventDocument | None,
    active_tool_names: set[str],
    gate_ctx: "GateContext | None" = None,
) -> bool:
    """True when pre-batch text is a user-visible response (terminal FC or admissible close)."""
    from .tool_gates import build_gate_context

    if gate_ctx is None and event is not None:
        ev_evidence = event.event.evidence if event.event else None
        flags = (
            {
                "event_domain": getattr(ev_evidence, "brain_domain", None) or getattr(ev_evidence, "domain", None),
                "domain_confidence": getattr(ev_evidence, "domain_confidence", None),
                "brain_has_classified": getattr(ev_evidence, "brain_domain", None) is not None,
            }
            if ev_evidence is not None
            else {}
        )
        gate_ctx = build_gate_context(
            event=event,
            brain_phase=_resolve_phase(getattr(event, "brain_phase", "triage")),
            context_flags=flags,
        )

    for fc in batch_fcs:
        fc_name = fc["functionCall"]["name"]
        if fc_name not in _CYCLE_ENDING_TOOLS:
            continue
        if fc_name == "wait_for_user":
            if fc_name in active_tool_names or (
                gate_ctx is not None and _wait_for_user_admissible(gate_ctx)
            ):
                return True
        elif fc_name in active_tool_names:
            return True
    if not batch_fcs or batch_fcs[0]["functionCall"]["name"] not in active_tool_names:
        return False
    set_phase_allowed = "set_phase" in active_tool_names
    simulated_non_verify = False
    simulated_verified = False
    simulated_blocked = False
    close_admissible = False
    for fc in batch_fcs:
        fc_name = fc["functionCall"]["name"]
        fc_args = fc["functionCall"].get("args")
        if fc_name == "classify_event" and "classify_event" in active_tool_names:
            raw_dom = fc_args.get("domain", "complicated") if isinstance(fc_args, dict) else "complicated"
            resolved_dom = _resolve_domain(raw_dom) if isinstance(raw_dom, str) else "disorder"
            if resolved_dom in ("complicated", "complex"):
                simulated_non_verify = False
                simulated_verified = False
                simulated_blocked = True
                set_phase_allowed = True
                close_admissible = False
            elif resolved_dom == "casual":
                if event is not None and event.source in ("chat", "slack"):
                    simulated_non_verify = True
                    simulated_blocked = False
                    set_phase_allowed = False
                    close_admissible = False
                else:
                    simulated_non_verify = False
                    simulated_verified = False
                    simulated_blocked = True
                    close_admissible = False
            else:
                simulated_non_verify = True
                simulated_blocked = False
                set_phase_allowed = True
        elif fc_name == "set_phase" and set_phase_allowed and isinstance(fc_args, dict):
            raw_phase = fc_args.get("phase")
            if isinstance(raw_phase, str):
                resolved_phase = _resolve_phase(raw_phase)
                if resolved_phase == "close":
                    if not simulated_blocked and (
                        simulated_non_verify or simulated_verified or can_transition_to_close(event)[0]
                    ):
                        close_admissible = True
                else:
                    close_admissible = False
                    if resolved_phase == "verify":
                        simulated_verified = True
                        simulated_blocked = False
                    elif resolved_phase in ("dispatch", "triage") and not simulated_non_verify:
                        simulated_verified = False
                        simulated_blocked = True
    return close_admissible

# Tools the memory-reflex (RECALL) gate must never block (@ai-rules #40).
# Currently only classify_event: a state mutation that must execute or the event
# document stays inconsistent (e.g., domain never set).
_REFLEX_EXEMPT = frozenset({"classify_event"})


# Grace window for the blank-user-event consumer guard in _process_event_inner.
_BLANK_USER_EVENT_GRACE_SECONDS = 10.0


def _is_external_input_turn(turn: ConversationTurn) -> bool:
    """True for turns that carry new outside input a parked event must react to.

    ``actor == "user"`` (authenticated chat/slack ingestion) plus ``actor == "headhunter"`` /
    ``action == "evidence"``: trusted-author GitHub review feedback that Headhunter appends to an
    event already active on that PR. Loop safety: the turn is consumed by the normal
    DELIVERED -> PROCESSED path (_compute_processed_up_to), and the deferred check below is
    anchored on the last ``brain.defer`` turn, so it never re-fires after Brain responds.
    """
    return turn.actor == "user" or (turn.actor == "headhunter" and turn.action == "evidence")


def _is_seed_turn(turn: ConversationTurn) -> bool:
    """True for turns that do not represent Brain/agent processing output.

    Returns True for any ``actor == "user"`` turn, and for the creation-time
    ``brain.context`` turn with ``source == "system"`` (prior thread context seeded
    alongside the user's message; slack.py create-followup). Everything else counts
    as processing output.
    """
    if turn.actor == "user":
        return True
    return (
        turn.actor == "brain"
        and turn.action == "context"
        and turn.source == "system"
    )


def _has_non_user_turns(conversation: list[ConversationTurn]) -> bool:
    """True once anything other than the creation-seeded turns is on the event.

    Chat/Slack events are created with their first user turn(s) (evt-996e33ec), so
    "conversation is non-empty" no longer means "the Brain touched this event".
    Slack follow-ups also seed a brain.context turn, which must not read as the Brain
    having answered (restart cleanup / first-error path would drop the user's message).
    Other sources keep their legacy meaning: any agent/system turn counts.
    """
    return any(not _is_seed_turn(t) for t in conversation)


import re as _re

_SAFE_PATH_RE = _re.compile(r'[^a-zA-Z0-9._/\-]')
_HTML_TAG_RE = _re.compile(r'<[^>]+>')

# FRIDAY->JARVIS stabilization handoff tuning (see ai-rules 7d).
_STABILIZATION_MAX_ROUNDS = 2
_STABILIZATION_TELEMETRY_INTERVAL_S = 45.0
_STABILIZATION_HANDOFF_TIMEOUT_S = 180.0
_STABILIZATION_FALLBACK_TIMEOUT_S = 60.0

_ERROR_TEXT_MAX = 300

_THOUGHT_SIG_V2 = os.environ.get("BRAIN_THOUGHT_SIG_V2", "false").lower() in ("true", "1", "yes")

_MAX_BATCH_SIZE = 4

# Actors whose turns never count as participant input (agent/user/jarvis responses):
# brain's own output and the dispatcher's synthetic routing/status turns.
_NON_PARTICIPANT_ACTORS = frozenset({"brain", "dispatcher"})

# Brain-injected recovery guidance (empty-output steering, VMER-2398). Actor is "system" so it is
# not in _NON_PARTICIPANT_ACTORS (system notifications DO count as input), so it is excluded by
# (actor, action) instead -- otherwise it would wake/stall the loop it is meant to steer.
_NON_PARTICIPANT_TURNS = frozenset({("system", "steering")})

# Empty-output steering recovery (VMER-2398): steering retries allowed per event before the
# exhaustion path (user park for slack/chat, one 300s defer then a terminal error turn otherwise) runs.
_EMPTY_OUTPUT_MAX_RETRIES = 2
_EMPTY_OUTPUT_DEFER_SECONDS = 300


def _is_steering_turn(turn) -> bool:
    """True for Brain-injected steering guidance (actor=system, action=steering)."""
    return (turn.actor, turn.action) in _NON_PARTICIPANT_TURNS


def _is_participant_turn(turn) -> bool:
    """True when ``turn`` is real participant input (not brain/dispatcher output or steering)."""
    return turn.actor not in _NON_PARTICIPANT_ACTORS and not _is_steering_turn(turn)


def _is_automated_nudge(turn) -> bool:
    """True for the Brain health-check nudge turn (actor=user, source=automated).

    Accepts ConversationTurn objects or raw dicts. Nudges are system-injected, so they
    must not count as real progress when deciding to reset thinking-loop state.
    """
    if isinstance(turn, dict):
        return turn.get("actor") == "user" and turn.get("source") == "automated"
    return getattr(turn, "actor", None) == "user" and getattr(turn, "source", None) == "automated"


# Thinking-pulse streaming: emit at most every _INTERVAL_S seconds OR once _CHAR_DELTA new
# thinking chars accumulated; each pulse carries only the last _TAIL_CHARS (redacted) chars.
_THINKING_PULSE_INTERVAL_S = 15.0
_THINKING_PULSE_CHAR_DELTA = 1200
_THINKING_PULSE_TAIL_CHARS = 300

# Max chars of a turn's recorded result echoed by the trailing-FC safety net.
_TRAILING_FC_RESULT_MAX = 2000


def _close_unanswered_fc(
    contents: list[dict],
    event: EventDocument,
    last_emitted_idx: int | None,
    context_label: str = "safety net",
) -> bool:
    """Close any trailing unanswered functionCall on contents[-1] with a user:functionResponse turn.

    Gemini wire protocol requires that every model turn containing functionCall(s)
    be followed immediately by a user turn containing ONLY functionResponse parts.
    Returns True if a synthetic functionResponse turn was appended, False otherwise.
    """
    if not contents or contents[-1]["role"] != "model":
        return False
    fc_parts_unanswered = [
        p["functionCall"] for p in contents[-1]["parts"] if p.get("functionCall")
    ]
    if not fc_parts_unanswered:
        return False
    tail_turn = (
        event.conversation[last_emitted_idx]
        if last_emitted_idx is not None and 0 <= last_emitted_idx < len(event.conversation)
        else None
    )
    thoughts = tail_turn.get("thoughts") if isinstance(tail_turn, dict) else getattr(tail_turn, "thoughts", None)
    evidence = tail_turn.get("evidence") if isinstance(tail_turn, dict) else getattr(tail_turn, "evidence", None)
    waiting_for = tail_turn.get("waitingFor") if isinstance(tail_turn, dict) else getattr(tail_turn, "waitingFor", None)

    raw_recorded = strip_xml_fences((thoughts or evidence or "").strip())
    recorded = raw_recorded[:_TRAILING_FC_RESULT_MAX]

    logger.warning(
        "%s fired for %s: %d unanswered functionCall(s) %s "
        "(last turn=%s action=%s)",
        context_label,
        event.id,
        len(fc_parts_unanswered),
        [(fc.get("name") if isinstance(fc, dict) else getattr(fc, "name", None)) or "tool" for fc in fc_parts_unanswered],
        (tail_turn.get("turn") if isinstance(tail_turn, dict) else getattr(tail_turn, "turn", None)),
        (tail_turn.get("action") if isinstance(tail_turn, dict) else getattr(tail_turn, "action", None)),
    )
    fr_parts = []
    for fc in fc_parts_unanswered:
        name = (fc.get("name") if isinstance(fc, dict) else getattr(fc, "name", None)) or "tool"
        if recorded and tail_turn is not None and name == waiting_for:
            result = (
                f"{recorded}\n[recorded result -- this call may already have run, "
                "do not re-issue]"
            )
        else:
            result = (
                "unknown -- this call may already have run (its side effect may have "
                "completed). Do NOT re-issue this exact call; check current event "
                "state first."
            )
        fr_parts.append({
            "functionResponse": {"name": name, "response": {"result": result}}
        })
    contents.append({"role": "user", "parts": fr_parts})
    return True


def _compute_processed_up_to(
    conversation: list[ConversationTurn],
    turn_snapshot: int,
    acknowledged_interrupts: dict[int, int],
) -> int:
    """Exclusive index up to which turns become PROCESSED after an LLM cycle.

    Extends past turn_snapshot over (a) brain-authored turns and (b) user
    interrupts the loop acknowledged AND answered by a brain.response (or a
    wait_for_user park, whose summary is the user-facing reply) appended
    at/after the acknowledgement point (conversation length at detection).
    Stops at the first turn that is neither, so unseen or ignored input stays
    DELIVERED for the scan safety net (@ai-rules #43).
    """
    processed_up_to = turn_snapshot
    for idx in range(turn_snapshot, len(conversation)):
        t = conversation[idx]
        if t.actor == "brain" or _is_steering_turn(t):
            processed_up_to = idx + 1
            continue
        ack_len = acknowledged_interrupts.get(t.turn)
        if ack_len is not None and any(
            b.actor == "brain" and (
                b.action == "response"
                or (b.action == "wait" and b.waitingFor == "user")
            )
            for b in conversation[ack_len:]
        ):
            processed_up_to = idx + 1
            continue
        break
    return processed_up_to

# Tools with side effects that are NOT safe to blindly re-issue (dispatching an
# agent, deferring an event). When a batch FC's turn never got persisted before
# a crash, the replay padding below must not claim "execution interrupted" for
# these -- that phrasing reads as "nothing happened, safe to retry" and can
# cause the LLM to re-dispatch/re-defer a call whose side effect already ran.
_NON_IDEMPOTENT_TOOLS = frozenset({
    "select_agent",
    "ask_agent_for_state",
    "defer_event",
    "report_incident",
    "comment_jira_issue",
    "transition_jira_issue",
    "attach_jira_file",
    "notify_user_slack",
    "retrigger_jenkins_build",
    "request_user_approval",
    "message_agent",
    "reply_to_agent",
    "post_sticky_note",
    "close_event",
})


class _BatchContext:
    """Wraps _tool_ctx to inject batch markers on the FIRST tool_result turn per FC."""

    __slots__ = ("_inner", "_batch_size", "_batch_index", "_injected")

    def __init__(self, inner_ctx: "ToolContext", batch_size: int | None, batch_index: int | None):
        self._inner = inner_ctx
        self._batch_size = batch_size
        self._batch_index = batch_index
        self._injected = False

    async def append_and_broadcast(self, event_id: str, turn: "ConversationTurn", event: "EventDocument | None" = None) -> int:
        # A turn is excluded from marker injection only if it's a PURE grounding
        # turn (waitingFor=="google_web_search" and no functionCall parts). When
        # grounding co-occurs with a batch FC, _execute_function_call's synthetic
        # google_web_search wrapper turn is the one carrying the batch's real
        # response_parts (the handler's own turn that follows gets response_parts
        # cleared to None) -- that turn MUST receive the batch marker or the whole
        # batch silently loses native FC/FR replay (see is_grounding_excluded in
        # _build_contents, which is aware of this same carries_fc distinction).
        carries_fc = bool(turn.response_parts) and any(
            p.get("functionCall") for p in turn.response_parts
        )
        is_pure_grounding = turn.waitingFor == "google_web_search" and not carries_fc
        if not self._injected and not is_pure_grounding and turn.action != "triage":
            if self._batch_size is not None:
                turn.batch_size = self._batch_size
            if self._batch_index is not None:
                turn.batch_index = self._batch_index
            self._injected = True
        return await self._inner.append_and_broadcast(event_id, turn, event)

    def __getattr__(self, name: str):
        return getattr(self._inner, name)


def _sanitize_error_text(error: "BaseException | str") -> str:
    """Strip HTML from API error responses and truncate to a readable summary.

    Accepts a raw error string too (not just exceptions) -- e.g. dispatch results
    that already arrive as "Error: ..." text with no exception object behind them.
    """
    raw = str(error)
    if '<' in raw and '>' in raw:
        raw = _HTML_TAG_RE.sub('', raw)
        raw = ' '.join(raw.split())
    if len(raw) > _ERROR_TEXT_MAX:
        raw = raw[:_ERROR_TEXT_MAX] + '...'
    return raw


def _sanitize_override_reason(reason: str) -> str:
    """Strip tag-like sequences from a user-supplied override reason before it enters
    ConversationTurn.thoughts and Brain's own LLM context (complementing prompt_sanitize.strip_xml_fences
    -- length-bounding alone does not stop tag/fence-based prompt injection, codereview finding)."""
    return _HTML_TAG_RE.sub('', reason) if reason else reason


def _wrap_section(path: str, body: str, tag_type: str = "skill") -> str:
    """Wrap a skill body with semantic XML tags for SI self-reference."""
    safe_path = _SAFE_PATH_RE.sub('_', path)
    return f'<{tag_type} id="{safe_path}">\n{body}\n</{tag_type}>'


_FROZEN_ANCHOR_MAX_ENTRIES = 2_000
_DOMAIN_OUTCOME_RE = re.compile(r"(?:Domain\s+(?:locked|set)|Cynefin)\s*:\s*([a-zA-Z]+)", re.IGNORECASE)
_PHASE_OUTCOME_RE = re.compile(r"Phase\s*:\s*([a-zA-Z]+)", re.IGNORECASE)
_FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_CONTAINER_PREFIX_RE = re.compile(
    r"^(?:(?: {0,3}>[ \t]?)|(?: {0,3}(?:[-*+]|\d{1,9}[.)])[ \t]+))+"
)
_CONTAINER_TOKEN_RE = re.compile(r">|[-*+]|\d{1,9}[.)]")
_BLOCKQUOTE_PREFIX_RE = re.compile(r"^ {0,3}>")
_BOT_INSTR_HEADER_RE = re.compile(r"^ {0,3}###[ \t]+(?:DARWIN|Bot)[ \t]+Instructions\b", re.IGNORECASE)
_H1_H2_HEADER_RE = re.compile(r"^ {0,3}#{1,2}\s+\S")


@dataclass(frozen=True)
class _FrozenAnchor:
    """Write-once Turn-0 anchor cached in L1 LRU and backed by Redis darwin:event:{id}:anchor."""
    text: str
    initial_domains: frozenset[str] = frozenset()
    initial_phases: frozenset[str] = frozenset()
    initial_paths: frozenset[str] = frozenset()


def _l1_get_anchor(brain: Any, event_id: str) -> _FrozenAnchor | None:
    anchors = getattr(brain, "_frozen_anchors", None)
    if not isinstance(anchors, OrderedDict):
        return None
    hit = anchors.get(event_id)
    if isinstance(hit, _FrozenAnchor):
        anchors.move_to_end(event_id)
        return hit
    return None


def _l1_put_anchor(brain: Any, event_id: str, anchor: _FrozenAnchor) -> None:
    anchors = getattr(brain, "_frozen_anchors", None)
    if not isinstance(anchors, OrderedDict):
        return
    anchors[event_id] = anchor
    anchors.move_to_end(event_id)
    while len(anchors) > _FROZEN_ANCHOR_MAX_ENTRIES:
        anchors.popitem(last=False)


async def _call_anchor_get(brain: Any, event_id: str) -> dict | None:
    bb = getattr(brain, "blackboard", None)
    fn = getattr(bb, "get_event_anchor", None) if bb is not None else None
    if not callable(fn):
        return None
    try:
        res = fn(event_id)
        if inspect.isawaitable(res):
            res = await res
    except Exception as e:
        logger.warning("get_event_anchor failed for %s (fail-open): %s", event_id, e)
        return None
    return res if isinstance(res, dict) else None


async def _call_anchor_set_nx(brain: Any, event_id: str, payload: dict) -> bool | None:
    bb = getattr(brain, "blackboard", None)
    fn = getattr(bb, "set_event_anchor_nx", None) if bb is not None else None
    if not callable(fn):
        return None
    try:
        res = fn(event_id, payload)
        if inspect.isawaitable(res):
            res = await res
    except Exception as e:
        logger.warning("set_event_anchor_nx failed for %s (fail-open): %s", event_id, e)
        return None
    return res if isinstance(res, bool) else None


def _hydrate_anchor_dict(raw: dict) -> _FrozenAnchor | None:
    text = raw.get("text")
    if not isinstance(text, str):
        return None
    return _FrozenAnchor(
        text=text,
        initial_domains=frozenset(d for d in (raw.get("initial_domains") or ()) if isinstance(d, str)),
        initial_phases=frozenset(p for p in (raw.get("initial_phases") or ()) if isinstance(p, str)),
        initial_paths=frozenset(p for p in (raw.get("initial_paths") or ()) if isinstance(p, str)),
    )


async def _lookup_existing_anchor(brain: Any, event_id: str) -> _FrozenAnchor | None:
    hit = _l1_get_anchor(brain, event_id)
    if hit is not None:
        return hit
    raw = await _call_anchor_get(brain, event_id)
    if raw is not None:
        hydrated = _hydrate_anchor_dict(raw)
        if hydrated is not None:
            _l1_put_anchor(brain, event_id, hydrated)
            return hydrated
    return None


def _safe_loader_paths(loader: Any, phase: str) -> list[str]:
    fn = getattr(loader, "get_all_paths_for_phase", None)
    if not callable(fn):
        return []
    raw = fn(phase)
    return [p for p in raw if isinstance(p, str)] if isinstance(raw, (list, tuple)) else []


def _safe_loader_tag_paths(loader: Any, tag: str) -> list[str]:
    fn = getattr(loader, "find_paths_by_tag", None)
    if not callable(fn):
        return []
    raw = fn(tag)
    return [p for p in raw if isinstance(p, str)] if isinstance(raw, (list, tuple)) else []


def _safe_loader_resolve(loader: Any, paths: list[str]) -> list[tuple[str, str]]:
    if not paths:
        return []
    fn = getattr(loader, "resolve_dependencies_with_paths", None)
    if not callable(fn):
        return []
    raw = fn(paths)
    if not isinstance(raw, (list, tuple)):
        return []
    out: list[tuple[str, str]] = []
    for item in raw:
        if isinstance(item, tuple) and len(item) == 2 and isinstance(item[0], str) and isinstance(item[1], str):
            out.append(item)
    return out


def _safe_loader_get_body(loader: Any, path: str) -> str | None:
    fn = getattr(loader, "get_with_meta", None)
    if not callable(fn):
        return None
    res = fn(path)
    if isinstance(res, tuple) and len(res) == 2 and isinstance(res[0], str):
        return res[0]
    return None


def _safe_loader_tag_type(loader: Any, path: str) -> str:
    fn = getattr(loader, "get_tag_type", None)
    if callable(fn):
        tt = fn(path)
        if isinstance(tt, str) and tt:
            return tt
    return "skill"


def _get_global_core_paths(loader: Any) -> frozenset[str]:
    """Return full transitive path closure of Global Core SI (always/ + GLOBAL_CORE_EXTRA_PATHS)."""
    if loader is None:
        return frozenset()
    initial = _safe_loader_paths(loader, "always")
    seen = set(initial)
    for extra in GLOBAL_CORE_EXTRA_PATHS:
        if extra not in seen:
            initial.append(extra)
            seen.add(extra)
    pairs = _safe_loader_resolve(loader, initial)
    return frozenset(p for p, _ in pairs) | frozenset(seen)


def _build_turn0_anchor(
    brain: Any,
    event: EventDocument,
    *,
    graph_recall: str | None = None,
) -> _FrozenAnchor:
    """Build creation-immutable Turn-0 anchor text + initial embedded skill paths."""
    from .llm.prompt import build_immutable_event_anchor

    sections = [build_immutable_event_anchor(event)]
    if isinstance(graph_recall, str) and graph_recall.strip():
        sections.append(graph_recall.strip())

    added_paths: list[str] = []
    loader = getattr(brain, "_skill_loader", None)
    if loader is not None:
        core_paths = _get_global_core_paths(loader)
        init_paths: list[str] = []
        subject_type = getattr(event, "subject_type", "service") or "service"
        all_source_paths = _safe_loader_paths(loader, "source")
        composite_src = f"source/{event.source}_{subject_type}.md"
        base_src = f"source/{event.source}.md"
        if composite_src in all_source_paths:
            init_paths.append(composite_src)
        elif base_src in all_source_paths:
            init_paths.append(base_src)

        ev = getattr(getattr(event, "event", None), "evidence", None)
        if ev is not None:
            if getattr(ev, "kargo_context", None):
                init_paths.extend(_safe_loader_tag_paths(loader, "kargo"))
            if getattr(ev, "gitlab_context", None):
                init_paths.extend(_safe_loader_tag_paths(loader, "gitlab"))
            if getattr(ev, "github_context", None) or getattr(ev, "github_issue_context", None):
                init_paths.extend(_safe_loader_tag_paths(loader, "github"))
            if getattr(ev, "ci_context", None):
                init_paths.extend(_safe_loader_tag_paths(loader, "ci_gating"))

        if init_paths:
            seen_added: set[str] = set(core_paths)
            skill_blocks: list[str] = []
            for path, body in _safe_loader_resolve(loader, init_paths):
                if path in seen_added:
                    continue
                seen_added.add(path)
                added_paths.append(path)
                skill_blocks.append(_wrap_section(path, body, _safe_loader_tag_type(loader, path)))
            if skill_blocks:
                sections.append("\n\n".join(skill_blocks))

    return _FrozenAnchor(
        text="\n\n".join(sections),
        initial_domains=frozenset(),
        initial_phases=frozenset(),
        initial_paths=frozenset(added_paths),
    )


async def _resolve_frozen_anchor(
    brain: Any,
    event: EventDocument,
    *,
    graph_recall: str | None = None,
) -> _FrozenAnchor:
    """Resolve Turn-0 anchor via L1 LRU -> Redis SSOT -> write-once SET NX (re-read on race loss)."""
    event_id = event.id
    cached = await _lookup_existing_anchor(brain, event_id)
    if cached is not None:
        return cached

    candidate = _build_turn0_anchor(brain, event, graph_recall=graph_recall)
    payload = {
        "text": candidate.text,
        "initial_domains": sorted(candidate.initial_domains),
        "initial_phases": sorted(candidate.initial_phases),
        "initial_paths": sorted(candidate.initial_paths),
    }
    won = await _call_anchor_set_nx(brain, event_id, payload)
    if won is False:
        winner = await _call_anchor_get(brain, event_id)
        if winner is not None:
            hydrated = _hydrate_anchor_dict(winner)
            if hydrated is not None:
                candidate = hydrated
                _l1_put_anchor(brain, event_id, candidate)
        return candidate
    _l1_put_anchor(brain, event_id, candidate)
    return candidate


def _wait_for_user_admissible(gate_ctx: Any | None) -> bool:
    if gate_ctx is None:
        return False
    from .tool_gates import is_wait_for_user_admissible_after_response
    return is_wait_for_user_admissible_after_response(gate_ctx)


def _extract_accepted_domain(turn: Any, fc_part: dict | None) -> str | None:
    """Return canonical domain if turn represents an accepted classify_event outcome, else None."""
    fc_obj = fc_part.get("functionCall") if isinstance(fc_part, dict) else None
    if fc_part is None:
        if getattr(turn, "waitingFor", None) != "classify_event" and getattr(turn, "action", None) != "triage":
            return None
    else:
        if not isinstance(fc_obj, dict) or fc_obj.get("name") != "classify_event":
            return None
    text = (getattr(turn, "evidence", None) or getattr(turn, "thoughts", None) or "").strip()
    if text.startswith("[GATE]") or text.startswith("[UNKNOWN]") or "rejected" in text.lower():
        return None
    raw_domain = None
    if isinstance(fc_obj, dict) and isinstance(fc_obj.get("args"), dict):
        raw_domain = fc_obj["args"].get("domain")
    if not raw_domain and fc_part is None:
        tfa = getattr(turn, "taskForAgent", None)
        if isinstance(tfa, dict) and isinstance(tfa.get("domain"), str):
            raw_domain = tfa["domain"]
    if not raw_domain:
        m = _DOMAIN_OUTCOME_RE.search(text)
        if m:
            raw_domain = m.group(1)
    if not isinstance(raw_domain, str) or not raw_domain.strip():
        return None
    resolved = _resolve_domain(raw_domain)
    return resolved if resolved in BRAIN_DOMAIN_SKILLS else None


def _extract_accepted_phase(turn: Any, fc_part: dict | None) -> str | None:
    """Return canonical phase if turn represents an accepted set_phase transition, else None."""
    fc_obj = fc_part.get("functionCall") if isinstance(fc_part, dict) else None
    if fc_part is None:
        if getattr(turn, "waitingFor", None) != "set_phase" and getattr(turn, "action", None) != "phase":
            return None
    else:
        if not isinstance(fc_obj, dict) or fc_obj.get("name") != "set_phase":
            return None
    # Accepted set_phase always persists action='phase'; close-gate & gate rejections use action='tool_result'.
    if getattr(turn, "action", None) != "phase":
        return None
    text = (getattr(turn, "evidence", None) or getattr(turn, "thoughts", None) or "").strip()
    if text.startswith("[GATE]") or text.startswith("[UNKNOWN]"):
        return None
    raw_phase = None
    if isinstance(fc_obj, dict) and isinstance(fc_obj.get("args"), dict):
        raw_phase = fc_obj["args"].get("phase")
    if not raw_phase and fc_part is None:
        tfa = getattr(turn, "taskForAgent", None)
        if isinstance(tfa, dict) and isinstance(tfa.get("phase"), str):
            raw_phase = tfa["phase"]
    if not raw_phase:
        m = _PHASE_OUTCOME_RE.search(text)
        if m:
            raw_phase = m.group(1)
    if not isinstance(raw_phase, str) or not raw_phase.strip():
        return None
    resolved = _resolve_phase(raw_phase)
    return resolved if resolved in BRAIN_PHASE_SKILLS else None


def _collect_turn_overlay_part(
    loader: Any,
    turn_fc_pairs: list[tuple[Any, dict | None]],
    seen_domains: set[str],
    seen_phases: set[str],
    anchored_paths: set[str],
) -> dict | None:
    """Build one post-FR <skill_overlay> part for newly entered accepted domains/phases."""
    if loader is None:
        return None
    to_resolve: list[str] = []
    for turn, fc_part in turn_fc_pairs:
        domain = _extract_accepted_domain(turn, fc_part)
        if domain and domain not in seen_domains:
            seen_domains.add(domain)
            for dom_path in BRAIN_DOMAIN_SKILLS.get(domain, ()):
                rel = f"{dom_path}.md"
                if rel not in anchored_paths:
                    to_resolve.append(rel)
        phase = _extract_accepted_phase(turn, fc_part)
        if phase and phase not in seen_phases:
            seen_phases.add(phase)
            for folder in BRAIN_PHASE_SKILLS.get(phase, ()):
                for rel in _safe_loader_paths(loader, folder):
                    if rel not in anchored_paths:
                        to_resolve.append(rel)
    if not to_resolve:
        return None
    sections: list[str] = []
    for path, body in _safe_loader_resolve(loader, to_resolve):
        if path in anchored_paths:
            continue
        anchored_paths.add(path)
        sections.append(_wrap_section(path, body, _safe_loader_tag_type(loader, path)))
    if not sections:
        return None
    return {"text": "<skill_overlay>\n" + "\n\n".join(sections) + "\n</skill_overlay>"}


def _build_active_overlay(
    brain: Any,
    event: EventDocument,
    context_cache: dict | None = None,
) -> str | None:
    """Build active domain + brain_phase (+ multi-user) overlay for post-prune recovery."""
    loader = getattr(brain, "_skill_loader", None)
    if loader is None:
        return None
    core_paths = _get_global_core_paths(loader)
    to_resolve: list[str] = []
    ev = getattr(getattr(event, "event", None), "evidence", None)
    brain_domain = getattr(ev, "brain_domain", None)
    if isinstance(brain_domain, str) and brain_domain.strip():
        resolved_dom = _resolve_domain(brain_domain)
        for dom_path in BRAIN_DOMAIN_SKILLS.get(resolved_dom, ()):
            to_resolve.append(f"{dom_path}.md")
    brain_phase = _resolve_phase(getattr(event, "brain_phase", None))
    for folder in BRAIN_PHASE_SKILLS.get(brain_phase, ()):
        to_resolve.extend(_safe_loader_paths(loader, folder))
    if context_cache and context_cache.get("has_slack_participant"):
        to_resolve.extend(_safe_loader_paths(loader, "multi-user"))
    if not to_resolve:
        return None
    seen: set[str] = set(core_paths)
    sections: list[str] = []
    for path, body in _safe_loader_resolve(loader, to_resolve):
        if path in seen:
            continue
        seen.add(path)
        sections.append(_wrap_section(path, body, _safe_loader_tag_type(loader, path)))
    if not sections:
        return None
    return "<skill_overlay>\n" + "\n\n".join(sections) + "\n</skill_overlay>"


def _build_transient_overlays(brain: Any, context_cache: dict | None) -> list[str]:
    """Resolve transient micro-overlays (intermediate, waiting, coordination, multi-user, posture)."""
    loader = getattr(brain, "_skill_loader", None)
    if loader is None or not context_cache:
        return []
    core_paths = _get_global_core_paths(loader)
    paths: list[str] = []
    if context_cache.get("is_intermediate"):
        paths.extend(_safe_loader_paths(loader, "intermediate"))
    elif context_cache.get("is_waiting"):
        paths.extend(_safe_loader_paths(loader, "waiting"))
    if context_cache.get("has_pending_huddle"):
        paths.extend(_safe_loader_paths(loader, "coordination"))
    if context_cache.get("has_slack_participant"):
        paths.extend(_safe_loader_paths(loader, "multi-user"))
    if context_cache.get("is_first_human_turn"):
        paths.extend(_safe_loader_tag_paths(loader, "user-energy"))
    elif context_cache.get("is_operational_chat"):
        paths.extend(_safe_loader_tag_paths(loader, "operational-posture"))
    if not paths:
        return []
    seen: set[str] = set(core_paths)
    overlays: list[str] = []
    for path in paths:
        if path in seen:
            continue
        seen.add(path)
        body = _safe_loader_get_body(loader, path)
        if body:
            overlays.append(_wrap_section(path, body, _safe_loader_tag_type(loader, path)))
    return overlays


async def _safe_bb_call(obj: Any, method_name: str, *args: Any, **kwargs: Any) -> Any:
    fn = getattr(obj, method_name, None) if obj is not None else None
    if not callable(fn):
        return None
    try:
        res = fn(*args, **kwargs)
        if inspect.isawaitable(res):
            return await res
        return res
    except Exception:
        return None


async def _build_event_state_tail_block(
    brain: Any,
    event: EventDocument,
    *,
    context_cache: dict | None,
    contents: list[dict],
) -> str:
    """Assemble the sanitized volatile <event_state> tail for contents[-1]."""
    from ..models import EventEvidence
    from .llm import BRAIN_TOOL_SCHEMAS
    from .llm.prompt import format_service_meta_block
    from .tool_gates import build_gate_context, evaluate_gates

    bb = getattr(brain, "blackboard", None)
    brain_phase = _resolve_phase(getattr(event, "brain_phase", None))
    evidence = event.event.evidence if getattr(event, "event", None) else None
    subject_type = getattr(event, "subject_type", "service")

    # 1. 2-line classify compass (e3d1d97c)
    header_fn = getattr(brain, "_build_event_state_header", Brain._build_event_state_header)
    compass = header_fn(event, context_cache) if callable(header_fn) else ""
    if not isinstance(compass, str):
        compass = ""

    # 2. Volatile status & approval
    status_val = event.status.value if hasattr(event.status, "value") else str(event.status)
    approved_by = getattr(event, "approved_by", None) or ""

    # 3. Fixed DEFER WAKE-UP (strictly gated: is_defer_wakeup & consecutive_defers > 0 & phase != close)
    defer_wakeup = ""
    if (
        context_cache
        and bool(context_cache.get("is_defer_wakeup"))
        and (context_cache.get("consecutive_defers") or 0) > 0
        and brain_phase != "close"
    ):
        consecutive = int(context_cache.get("consecutive_defers", 0))
        raw_reason = next(
            (
                t.thoughts
                for t in reversed(event.conversation or [])
                if t.actor == "brain" and t.action == "defer" and t.thoughts
            ),
            "unknown",
        )
        last_reason = raw_reason.split(": ", 1)[1] if ": " in raw_reason else raw_reason
        last_agent = next(
            (
                t
                for t in reversed(event.conversation or [])
                if t.actor not in NON_AGENT_ACTORS
            ),
            None,
        )
        elapsed_str = ""
        if last_agent and getattr(last_agent, "timestamp", None):
            elapsed_min = max(0, int((time.time() - last_agent.timestamp) / 60))
            elapsed_str = (
                f"Time elapsed since last {last_agent.actor} response "
                f"({last_agent.action}): {elapsed_min} minutes."
            )
        defer_wakeup = (
            f"**DEFER WAKE-UP ({consecutive}x):** You deferred because: {last_reason}\n"
            f"{elapsed_str}\n"
            f"That was {consecutive} defer(s) ago. What changed since then?"
        ).strip()

    # 4. Pre-built Deterministic Operational Briefing (with capped/sanitized sticky notes)
    briefing = Brain._build_operational_briefing(event)

    # 5. Live service_meta (K8s deployment only; cached per-call in context_cache for Tier-1 reuse)
    svc = None
    if (
        subject_type == "service"
        and event.service not in ("general", "system")
        and not (
            isinstance(evidence, EventEvidence)
            and (evidence.gitlab_context or evidence.github_context or evidence.github_issue_context)
        )
    ):
        if context_cache is not None and "_cached_service_meta" in context_cache:
            svc = context_cache["_cached_service_meta"]
        else:
            raw_svc = await _safe_bb_call(bb, "get_service", event.service)
            svc = raw_svc if (raw_svc is not None and isinstance(getattr(raw_svc, "name", None), str)) else None
            if context_cache is not None:
                context_cache["_cached_service_meta"] = svc
    service_meta_text = format_service_meta_block(svc) if svc is not None else ""

    # 6. Live related_events (cached per-call in context_cache)
    if context_cache is not None and "_cached_related_lines" in context_cache:
        related_lines = context_cache["_cached_related_lines"]
    else:
        if context_cache is not None and "_cached_active_ids" in context_cache:
            active_event_ids = context_cache["_cached_active_ids"]
        else:
            raw_active = await _safe_bb_call(bb, "get_active_events")
            active_event_ids = raw_active if isinstance(raw_active, (list, tuple)) else []
        related_lines = []
        for eid in active_event_ids:
            if not isinstance(eid, str) or eid == event.id:
                continue
            other = await _safe_bb_call(bb, "get_event", eid)
            if not other or not getattr(other, "event", None):
                continue
            if not is_cross_event_visible(event, other):
                continue
            other_svc = getattr(other, "service", None)
            if other_svc == event.service:
                other_conv = getattr(other, "conversation", None) or []
                last_action = other_conv[-1] if other_conv else None
                summary = f"{eid} ({other.source}): {other.event.reason}"
                if last_action:
                    summary += f" [last: {last_action.actor}.{last_action.action}]"
                related_lines.append(summary)
            elif other_svc == "general":
                for turn in (getattr(other, "conversation", None) or [])[-3:]:
                    if event.service in (turn.thoughts or "") or event.service in (turn.result or ""):
                        related_lines.append(f"{eid} (chat): {other.event.reason}")
                        break
        if context_cache is not None:
            context_cache["_cached_related_lines"] = related_lines

    # 7. Live recent_closed
    if context_cache is not None and "_cached_recent_closed" in context_cache:
        recent_closed_raw, rc_filtered = context_cache["_cached_recent_closed"], bool(context_cache.get("_cached_recent_closed_filtered"))
    else:
        raw_rc = await _safe_bb_call(bb, "get_recent_closed_for_service", event.service, minutes=15)
        recent_closed_raw, rc_filtered = (raw_rc if isinstance(raw_rc, (list, tuple)) else []), False
    if recent_closed_raw and is_tenancy_enforced() and not rc_filtered:
        recent_closed_raw = [
            it for it in recent_closed_raw
            if isinstance((cid := it[0] if isinstance(it, (list, tuple)) and it else None), str)
            and (cand := await _safe_bb_call(bb, "get_event", cid)) is not None and is_cross_event_visible(event, cand)
        ]
    if context_cache is not None:
        context_cache["_cached_recent_closed"], context_cache["_cached_recent_closed_filtered"] = recent_closed_raw, True
    recent_closed_lines: list[str] = []
    now_ts = time.time()
    for item in recent_closed_raw:
        if isinstance(item, (list, tuple)) and len(item) >= 3:
            cid, close_time, csummary = item[0], item[1], item[2]
            ago_min = max(0, int(now_ts - float(close_time)) // 60) if isinstance(close_time, (int, float)) else 0
            recent_closed_lines.append(f"{cid} (closed {ago_min}m ago): {csummary}")

    # 8. Live service journal
    journal_lines: list[str] = []
    is_priv_event = is_tenancy_enforced() and infer_tenant_stamp(event).workspace_scope == "private"
    journal_fn = getattr(brain, "_get_journal_cached", None)
    if callable(journal_fn):
        try:
            raw_journal = None
            if is_priv_event:
                try: supports_kw = "include_private_general" in inspect.signature(journal_fn).parameters
                except (TypeError, ValueError): supports_kw = False
                raw_journal = journal_fn(event.service, include_private_general=False) if supports_kw else await _safe_bb_call(bb, "get_journal", event.service, include_private_general=False)
            else:
                raw_journal = journal_fn(event.service)
            if inspect.isawaitable(raw_journal): raw_journal = await raw_journal
            if is_tenancy_enforced() and isinstance(raw_journal, (list, tuple)) and raw_journal:
                from .handlers_lookup import _filter_journal_entries_for_caller
                raw_journal = await _filter_journal_entries_for_caller(bb, event, list(raw_journal), service_name=event.service)
            if isinstance(raw_journal, (list, tuple)) and raw_journal:
                journal_lines.append(
                    f"Service ops journal available ({len(raw_journal)} entries). Last: {raw_journal[-1]}"
                )
        except Exception:
            pass

    # 9. Active maintainers & authorized tools hint
    resolve_maint = getattr(brain, "_resolve_maintainer_enum", Brain._resolve_maintainer_enum)
    raw_maint = resolve_maint(event) if callable(resolve_maint) else []
    maintainers = [m for m in raw_maint if isinstance(m, str)] if isinstance(raw_maint, (list, tuple)) else []

    authorized_tool_names: list[str] = []
    if context_cache and "_active_tool_names" in context_cache:
        authorized_tool_names = context_cache["_active_tool_names"]
    else:
        try:
            waiting_jarvis = getattr(brain, "_waiting_for_jarvis", None)
            jarvis_counts = getattr(brain, "_jarvis_wait_count", None)
            gate_ctx = build_gate_context(
                event=event,
                brain_phase=brain_phase,
                context_flags=context_cache or {},
                is_defer_wake=bool((context_cache or {}).get("is_defer_wakeup")),
                jarvis_already_waiting=(event.id in waiting_jarvis) if isinstance(waiting_jarvis, (dict, set)) else False,
                jarvis_wait_count=jarvis_counts.get(event.id, 0) if isinstance(jarvis_counts, dict) else 0,
                has_pruned_or_decayed_turns=_cp_contents_have_pruned_or_decayed(contents),
            )
            authorized_tool_names = [
                t["name"] for t in evaluate_gates(BRAIN_TOOL_SCHEMAS, gate_ctx) if isinstance(t, dict) and t.get("name")
            ]
        except Exception:
            authorized_tool_names = []

    # 10. Live recalls (_post_agent_recall + _format_recall_block)
    recalls: list[str] = []
    wants_post_agent = (
        "post-agent" in BRAIN_PHASE_SKILLS.get(brain_phase, ())
        or (event.brain_phase is None and bool((context_cache or {}).get("has_agent_result")))
    )
    if wants_post_agent:
        post_recall_fn = getattr(brain, "_post_agent_recall", None)
        if callable(post_recall_fn):
            try:
                pr = post_recall_fn(event)
                if inspect.isawaitable(pr):
                    pr = await pr
                if isinstance(pr, str) and pr.strip():
                    recalls.append(pr)
            except Exception:
                pass
    fmt_recall_fn = getattr(brain, "_format_recall_block", None)
    if callable(fmt_recall_fn):
        try:
            lb = fmt_recall_fn(event)
            if isinstance(lb, str) and lb.strip():
                recalls.append(lb)
        except Exception:
            pass

    # 11. Transient micro-overlays (plus tenant workspace overlay when IAM is enabled)
    transient_overlays = _build_transient_overlays(brain, context_cache)
    if is_tenancy_enforced():
        stamp = infer_tenant_stamp(event)
        transient_overlays = [format_tenant_overlay(workspace_scope=stamp.workspace_scope, team_id=stamp.team_id, workspace_id=stamp.workspace_id, created_by_email=stamp.created_by_email), *transient_overlays]

    return format_event_state_tail(
        compass=compass,
        status=status_val,
        approved_by=approved_by,
        defer_wakeup=defer_wakeup,
        authorized_tools=authorized_tool_names or None,
        maintainers=maintainers or None,
        briefing=briefing,
        service_meta=service_meta_text,
        related_events=related_lines or None,
        recent_closed=recent_closed_lines or None,
        journal_entries=journal_lines or None,
        recalls=recalls or None,
        transient_overlays=transient_overlays or None,
    )


class _BrainToolContext:
    """Concrete ToolContext implementation — bridges Brain private state to handler Protocol."""

    __slots__ = ("_b",)

    def __init__(self, brain: "Brain") -> None:
        self._b = brain

    # --- Wait states ---
    def mark_waiting_for_user(self, eid: str) -> None:
        self._b._waiting_for_user[eid] = time.time()

    def clear_waiting_for_user(self, eid: str) -> None:
        self._b._waiting_for_user.pop(eid, None)

    def is_waiting_for_user(self, eid: str) -> bool:
        return eid in self._b._waiting_for_user

    def mark_waiting_for_agent(self, eid: str, agent: str, wait_turn: int) -> None:
        self._b._waiting_for_agent[eid] = (agent, wait_turn)

    def clear_waiting_for_agent(self, eid: str) -> None:
        self._b._waiting_for_agent.pop(eid, None)

    def is_waiting_for_agent(self, eid: str) -> bool:
        return eid in self._b._waiting_for_agent

    # --- Agent dispatch ---
    def is_task_running(self, eid: str) -> bool:
        return eid in self._b._active_tasks and not self._b._active_tasks[eid].done()

    def get_routing_depth(self, eid: str) -> int:
        return self._b._routing_depth.get(eid, 0)

    def increment_routing_depth(self, eid: str) -> int:
        depth = self._b._routing_depth.get(eid, 0) + 1
        self._b._routing_depth[eid] = depth
        return depth

    def is_dispatch_locked(self) -> bool:
        return bool(self._b._dispatch_semaphore and self._b._dispatch_semaphore.locked())

    def get_active_agent_for_event(self, eid: str) -> str | None:
        return self._b._active_agent_for_event.get(eid)

    def get_agent_instance(self, name: str) -> object | None:
        return self._b.agents.get(name)

    # --- Environment ---
    def get_ws_mode(self) -> str:
        return self._b._ws_mode

    # --- Subscriptions ---
    def get_state_watcher(self):
        return self._b._state_watcher

    def get_cycle_id(self, eid: str) -> str:
        return self._b._cycle_id_for_event.get(eid, "")

    def cancel_stale_subscriptions(self, eid: str, cycle: str) -> None:
        if self._b._state_watcher:
            self._b._state_watcher.cancel_if_different_cycle(eid, cycle)

    # --- JARVIS ---
    def mark_jarvis_wait(self, eid: str, timestamp: float) -> None:
        self._b._waiting_for_jarvis[eid] = timestamp

    def clear_jarvis_wait(self, eid: str) -> None:
        self._b._clear_jarvis_wait(eid)

    def get_system_stability_snapshot(self) -> dict:
        """Return hexagonal system stability metrics (Step 4)."""
        return self._b.get_system_stability_snapshot()

    def has_jarvis_waiters(self) -> bool:
        return self._b.has_jarvis_waiters()

    def get_active_meta_event_id(self) -> str | None:
        return self._b._active_meta_event_id

    def is_in_hold_watch(self, eid: str) -> bool:
        return eid in self._b._hold_watch_events

    def get_jarvis_wait_count(self, eid: str) -> int:
        return self._b._jarvis_wait_count.get(eid, 0)

    def increment_jarvis_wait_count(self, eid: str) -> int:
        count = self._b._jarvis_wait_count.get(eid, 0) + 1
        self._b._jarvis_wait_count[eid] = count
        return count

    def set_hold_watch(self, eid: str, deferred_snapshot: frozenset) -> None:
        self._b._hold_watch_events[eid] = deferred_snapshot

    def set_hold_watch_park_time(self, eid: str) -> None:
        self._b._hold_watch_park_time[eid] = time.time()

    # --- Dedup/cache ---
    def has_incident_been_created(self, eid: str) -> bool:
        return eid in self._b._incident_created

    def mark_incident_created(self, eid: str) -> None:
        self._b._incident_created.add(eid)

    async def get_cached_journal(self, svc: str) -> list[str]:
        return await self._b._get_journal_cached(svc)

    # --- Timers ---
    def get_idle_timeout(self):
        return self._b._idle_timeout

    def get_last_processed(self, eid: str) -> float:
        return self._b._last_processed.get(eid, 0.0)

    def update_last_processed(self, eid: str) -> None:
        self._b._last_processed[eid] = time.time()

    def get_conversation_timeout(self, event) -> int:
        return self._b._get_conversation_timeout(event)

    # --- Callbacks ---
    async def append_and_broadcast(self, event_id, turn, event=None) -> int:
        return await self._b._append_and_broadcast(event_id, turn, event)

    async def broadcast(self, message: dict) -> None:
        await self._b._broadcast(message)

    async def emit_pulse(self, event_id: str, pulses: list) -> None:
        await self._b._emit_executive_pulse(event_id, pulses)

    async def next_turn_number(self, event_id: str) -> int:
        return await self._b._next_turn_number(event_id)

    async def close_and_broadcast(self, event_id: str, summary: str, close_reason: str | None = None) -> None:
        await self._b._close_and_broadcast(event_id, summary, close_reason=close_reason)

    async def run_agent_task(self, event_id, agent_name, agent, task, event_md_path, routing_turn_num, mode="", parallel=False, effort="", work_style="autonomous") -> None:
        task_coro = self._b._run_agent_task(
            event_id, agent_name, agent, task, event_md_path,
            routing_turn_num=routing_turn_num, mode=mode, parallel=parallel, effort=effort,
            work_style=work_style,
        )
        t = asyncio.create_task(task_coro)
        if not parallel:
            self._b._active_tasks[event_id] = t
        else:
            self._b._parallel_tasks.add(t)
            t.add_done_callback(self._b._parallel_tasks.discard)

    async def dispatch_handler(self, name, event_id, args, response_parts) -> bool:
        return await self._b._execute_function_call(event_id, name, args, response_parts)

    def get_blackboard(self):
        return self._b.blackboard

    def get_slack_channel(self):
        return self._b._get_slack_channel()

    def get_incident_adapter(self):
        return self._b._incident_adapter

    async def deliver_to_jarvis(self, event_id: str, message: str) -> None:
        if self._b._live_adapter:
            try:
                await self._b._live_adapter.receive_brain_response(event_id, message)
            except Exception as e:
                logger.warning(f"Failed to deliver response to JARVIS for {event_id}: {e}")

    async def stamp_event(self, event_id: str, **kwargs) -> None:
        await self._b.blackboard.stamp_event(event_id, **kwargs)

    async def record_event(self, event_type, data: dict, narrative: str = "") -> None:
        await self._b.blackboard.record_event(event_type, data, narrative=narrative)

    @property
    def ephemeral_only_roles(self) -> frozenset:
        return self._b.EPHEMERAL_ONLY_ROLES


_ACLOSE_TIMEOUT = 5.0

# --- Stream repetition-collapse guard (see Brain._detect_repetition_collapse) ---
# Output at or below this many chars is never scanned (short answers may legitimately repeat).
_REPETITION_MIN_CHARS = 2000
# Micro loop: a 4-37 char token repeated back-to-back >= 8 times at the very end of the text.
_MICRO_TAIL_CHARS = 300
_MICRO_MIN_TOKEN_LEN = 4
_MICRO_MAX_TOKEN_LEN = 37  # 37 * 8 = 296 <= _MICRO_TAIL_CHARS
_MICRO_MIN_REPEATS = 8
# Macro loop: a 38-200 char phrase repeated back-to-back at the end (>= 4x below 80 chars, >= 3x from 80 chars).
_MACRO_TAIL_CHARS = 1200
_MACRO_MIN_PHRASE_LEN = _MICRO_MAX_TOKEN_LEN + 1
_MACRO_MAX_PHRASE_LEN = 200
_MACRO_LONG_PHRASE_LEN = 80
_MACRO_MIN_REPEATS_SHORT = 4
_MACRO_MIN_REPEATS_LONG = 3
# Tokens made only of these chars (whitespace, markdown rules/tables/quotes/fences, dot leaders) are formatting, never loops.
_FORMATTING_CHARS = " \t\r\n-_|=*#>`~+.\u2500\u2502"
# Runaway ceiling (chars) per accumulator: max(default, max_output_tokens * 4); LLM_STREAM_RUNAWAY_MAX_CHARS overrides.
_RUNAWAY_DEFAULT_MAX_CHARS = 32000
_RUNAWAY_CHARS_PER_TOKEN = 4
_RUNAWAY_MAX_CHARS_ENV = "LLM_STREAM_RUNAWAY_MAX_CHARS"
_RUNAWAY_MAX_CHARS_ENV_LIMIT = 10_000_000
# Looping thoughts kept after a collapse (head only) so they are not replayed into later prompts.
_COLLAPSED_THOUGHTS_KEEP_CHARS = 2000

# Thinking levels that are already at or below "low" (never raised by the CASUAL clamp).
_THINKING_AT_OR_BELOW_LOW = frozenset({"none", "minimal", "low"})


class RepetitionCollapse(NamedTuple):
    """Result of Brain._detect_repetition_collapse. ``kind`` is 'runaway', 'micro' or 'macro'."""

    kind: str
    token: str  # repeating unit; "" for 'runaway' (a pure length cutoff, not a repetition)

# Ephemeral-only model/effort routing (scoped to Tekton-spawned pods -- local
# sidecars keep their Deployment-configured model, never read these maps).
# Use .get(agent_name, default) everywhere -- never bracket access -- so an
# out-of-vocabulary agent_name degrades to the safe default instead of KeyError.
_ROLE_MODEL_MAP = {
    "architect": os.getenv("EPHEMERAL_MODEL_ARCHITECT", "claude-opus-5-6"),
    "sysadmin": os.getenv("EPHEMERAL_MODEL_SYSADMIN", "claude-sonnet-5-6"),
    "developer": os.getenv("EPHEMERAL_MODEL_DEVELOPER", "claude-sonnet-5-6"),
    "qe": os.getenv("EPHEMERAL_MODEL_QE", "claude-sonnet-5-6"),
    "security_analyst": os.getenv("EPHEMERAL_MODEL_SECURITY", "claude-sonnet-5-6"),
    "code_reviewer": os.getenv("EPHEMERAL_MODEL_CODE_REVIEWER", "claude-sonnet-5-6"),
    "explorer": os.getenv("EPHEMERAL_MODEL_EXPLORER", "claude-haiku-5-5"),
}
_ROLE_EFFORT_MAP = {
    "architect": os.getenv("EPHEMERAL_EFFORT_ARCHITECT", "high"),
    "sysadmin": os.getenv("EPHEMERAL_EFFORT_SYSADMIN", "medium"),
    "developer": os.getenv("EPHEMERAL_EFFORT_DEVELOPER", "low"),
    "qe": os.getenv("EPHEMERAL_EFFORT_QE", "high"),
    "security_analyst": os.getenv("EPHEMERAL_EFFORT_SECURITY", "high"),
    "code_reviewer": os.getenv("EPHEMERAL_EFFORT_CODE_REVIEWER", "high"),
    "explorer": os.getenv("EPHEMERAL_EFFORT_EXPLORER", "low"),
}
_ROLE_CLI_MAP = get_default_role_cli_map()

_USER_FACING_SOURCES: frozenset[str] = USER_INTERACTIVE_SOURCES
_SQUAD_ROSTER_ROLES: frozenset[str] = frozenset({"architect", "developer", "sysadmin", "qe"})


def _select_dispatch_tier(source: str, role: str) -> str:
    """Select ephemeral dispatch tier: 'squad' (4-agent team) vs 'single' (shapeshifter/specialist).

    User-facing events (chat, slack) get the full 4-agent squad for core roles,
    ensuring workload separation and capacity. Specialized roles (code_reviewer,
    security_analyst, explorer) and sensor events (aligner, headhunter, timekeeper)
    dispatch as single-agent pods.
    """
    if source.lower() in _USER_FACING_SOURCES:
        if role.lower() in _SQUAD_ROSTER_ROLES:
            return "squad"
        return "single"
    return "single"


def _recall_hits_to_pulses(hits: list[dict[str, Any]]) -> list["Pulse"]:
    from ..memory.pulse import Pulse
    from .graph_recall import _clean_neuron_id
    if not hits:
        return []
    out = []
    for p in hits:
        if not isinstance(p, dict):
            continue
        cand = p.get("neuron_id")
        if cand is None or not str(cand).strip():
            cand = p.get("id")
        if cand is None:
            continue
        payload = p.get("payload") if isinstance(p.get("payload"), dict) else {}
        if "title" in payload:
            ntype = "lesson"
        elif "topic" in payload:
            ntype = "knowledge"
        else:
            continue
            
        nid = _clean_neuron_id(cand, ntype)
        if not nid:
            continue
            
        try:
            raw_score = p.get("score")
            score = float(raw_score) if raw_score is not None else 1.0
            if not math.isfinite(score):
                score = 0.0
        except (ValueError, TypeError):
            score = 0.0
            
        out.append(Pulse(nid, ntype, score, injected=True))
    return out


def _buffer_recall_pulses(brain: Any, event_id: str, pulses: list["Pulse"]) -> None:
    buf = getattr(brain, "_recall_pulses_by_event", None)
    if not isinstance(buf, dict) or not event_id or not pulses:
        return
    emitted_map = getattr(brain, "_recall_emitted_by_event", None)
    emitted = emitted_map.get(event_id, set()) if isinstance(emitted_map, dict) else set()
    event_buf = buf.setdefault(event_id, {})
    for p in pulses:
        if p.neuron_id in emitted:
            continue
        if not math.isfinite(p.score):
            p.score = 0.0
        existing = event_buf.get(p.neuron_id)
        if existing:
            existing.score = max(existing.score, p.score)
            existing.injected = bool(p.injected or existing.injected)
        else:
            event_buf[p.neuron_id] = p


def _drain_recall_pulses(brain: Any, event_id: str) -> list["Pulse"]:
    buf = getattr(brain, "_recall_pulses_by_event", None)
    if isinstance(buf, dict):
        return list(buf.pop(event_id, {}).values())
    return []


def _clear_recall_pulses(brain: Any, event_id: str) -> None:
    buf = getattr(brain, "_recall_pulses_by_event", None)
    if isinstance(buf, dict):
        buf.pop(event_id, None)

def _clear_recall_emitted(brain: Any, event_id: str) -> None:
    emitted = getattr(brain, "_recall_emitted_by_event", None)
    if isinstance(emitted, dict):
        emitted.pop(event_id, None)

def _with_recall_cleanup(func):

    @functools.wraps(func)
    async def wrapper(self, event_id: str, *args, **kwargs):
        try:
            return await func(self, event_id, *args, **kwargs)
        finally:
            _clear_recall_pulses(self, event_id)
    return wrapper


def _cancel_reflex_searcher(reflex_searcher: Any) -> None:
    cancel_fn = getattr(reflex_searcher, "cancel", None)
    if callable(cancel_fn):
        cancel_fn()


class Brain:
    """
    Brain orchestrator - thin shell around LLM function calling.
    
    ALL decision logic lives in system prompt (brain_skills/) + function declarations.
    Python code only polls, serializes, calls LLM, and executes the result.
    """

    _shutting_down: bool = False

    def __init__(
        self,
        blackboard: BlackboardState,
        agents: Optional[dict[str, Any]] = None,
        broadcast: Optional[BroadcastPort] = None,
    ):
        self.blackboard = blackboard
        self.agents = agents or {}
        self._broadcast_targets: list[BroadcastPort] = []
        if broadcast:
            self._broadcast_targets.append(broadcast)
        self._running = False
        self._shutting_down: bool = False
        self._llm_available = False
        self._active_tasks: dict[str, asyncio.Task] = {}  # event_id -> running task
        self._parallel_tasks: set[asyncio.Task] = set()  # parallel task strong refs
        self._active_event_sources: dict[str, str] = {}  # event_id -> source for sync stability WIP
        self._graph_enrich_tasks: set[asyncio.Task] = set()  # strong refs -- event loop only holds weak refs
        self._enriched_turns: set[tuple[str, int]] = set()  # (event_id, turn_idx) -- pruned on event close
        self._active_agent_for_event: dict[str, str] = {}  # event_id -> agent_name
        self._routing_turn_for_event: dict[str, int] = {}  # event_id -> turn number when agent was dispatched
        self._session_store = AgentSessionStore(getattr(blackboard, "redis", None))
        self._routing_depth: dict[str, int] = {}  # event_id -> recursion counter
        # Per-agent locks -- prevents concurrent dispatch to the same agent
        from collections import defaultdict
        self._agent_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        # Per-event locks -- prevents concurrent process_event calls for same event
        self._event_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        # Wait-for-user state: event_id -> wait_start_timestamp (serves idle timeout + on-ice threshold)
        self._waiting_for_user: dict[str, float] = {}
        # Idle timeout manager for chat/slack events (warn + auto-close)
        from ..scheduling.idle_timeout import IdleTimeoutManager
        self._idle_timeout = IdleTimeoutManager(
            warn_callback=self._idle_timeout_warn,
            close_callback=self._idle_timeout_close,
        )
        self._waiting_for_agent: dict[str, tuple[str, int]] = {}  # event_id -> (agent_name, wait_turn_number)
        # Wait-for-jarvis state (SEPARATE from _waiting_for_user -- never merged)
        self._waiting_for_jarvis: dict[str, float] = {}   # event_id -> respond_jarvis turn timestamp
        self._jarvis_wait_tasks: dict[str, asyncio.Task] = {}  # event_id -> nudge/stabilization timer task
        self._stabilization_waits: dict[str, float] = {}  # event_id -> handoff token (SEPARATE from normal waits)
        self._jarvis_recovery_rounds: dict[str, int] = {}  # event_id -> stabilization handoff rounds used
        self._jarvis_wait_count: dict[str, int] = {}  # event_id -> escalation counter
        self._incident_created: set[str] = set()
        # Last process_event timestamp per event (for idle safety net)
        self._last_processed: dict[str, float] = {}
        # Orphan re-queue attempts per event (blank events stuck in active set)
        self._orphan_requeue_count: dict[str, int] = {}
        self._orphan_last_attempt: dict[str, float] = {}
        # Error retry backoff and human escalation tracking
        self._last_error_retry: dict[str, float] = {}
        self._escalated_error_events: set[str] = set()
        # Thinking loop pacing and escalation
        self._thinking_bypass_time: dict[str, float] = {}
        self._thinking_bypass_count: dict[str, int] = {}
        self._escalated_thinking_events: set[str] = set()
        # Consecutive "Error:" dispatch results per event (codereview PR #192 HIGH
        # finding: unbounded error-retrigger loop). Reset on any non-error dispatch
        # result. Capped at MAX_AGENT_ERROR_STREAK -- see _run_agent_task.
        self._agent_error_streak: dict[str, int] = {}
        # In-process counter: how many times _defer_event_safely swallowed a failed
        # defer_event call. Sensing signal for the codereview finding that relying
        # solely on a log line + ResyncTrigger rediscovery had no persistent,
        # queryable observability -- a sustained non-zero rate here (surfaceable via
        # /flow or similar in a future pass) indicates the circuit-breaker defer path
        # itself is degraded, not just the agent it was trying to defer.
        self._defer_safety_failures: int = 0
        # Poison handling state
        self._poison_recycle_count: dict[str, int] = {}
        self._poison_recycle_until: dict[str, float] = {}
        self._poisoned_pods_seen: dict[str, set[str]] = {}
        # LLM reasoning (thinking) per event -- consumed by _emit_executive_pulse for JARVIS
        self._reasoning_by_event: dict[str, str | None] = {}
        self._recall_pulses_by_event: dict[str, dict[str, Any]] = {}
        self._recall_emitted_by_event: dict[str, set[str]] = {}
        # Bounded empty output retries per event for steering recovery (VMER-2398)
        self._empty_output_retries: dict[str, int] = {}
        # Defer-wake one-shot flag: first pulse after defer re-activation gets is_defer_wake=True
        self._defer_wake_events: set[str] = set()
        # hold_watch: zero-cost FRIDAY parking for jarvis meta-events
        self._hold_watch_events: dict[str, set[str]] = {}       # meta_event_id -> deferred IDs at park time
        self._hold_watch_park_time: dict[str, float] = {}       # meta_event_id -> epoch when parked
        # Brain-side mirror of active meta-event ID (set on creation, cleared on close)
        self._active_meta_event_id: str | None = None
        self._incident_adapter = None
        # Journal cache: avoid LRANGE per prompt build (60s TTL, invalidated on close)
        self._journal_cache: dict[str, tuple[float, list[str]]] = {}
        # LLM config from environment
        self.project = os.getenv("GCP_PROJECT", "")
        self.location = os.getenv("GCP_LOCATION", "global")
        self.provider = os.getenv("LLM_PROVIDER", "gemini")
        self.temperature = float(os.getenv("LLM_TEMPERATURE_BRAIN", "0.8"))
        self.model_name = os.getenv("LLM_MODEL_BRAIN", "gemini-4-neon")
        self.max_output_tokens = _parse_positive_int_env(
            "LLM_MAX_TOKENS_BRAIN", os.getenv("LLM_MAX_TOKENS_BRAIN", "65536"), 65536
        )
        # CLI stdout is not bounded by an LLM's maxOutputTokens -- this is the
        # only configurable ceiling on agent result turn size (Goal 1, truncation-search-destroy).
        self._agent_result_max = int(os.getenv("AGENT_RESULT_MAX_CHARS", "100000"))
        self._adapter = None  # Lazy-loaded via _get_adapter()
        self._scheduler = None  # ReconcileScheduler | None -- set by start_event_loop()
        self._state_watcher = None  # StateWatcher | None -- set by start_event_loop()
        self._flow_collector = None  # FlowCollector | None -- set by start_event_loop()
        self._cycle_id_for_event: dict[str, str] = {}  # event_id -> uuid4 per _process_event_inner
        self.pulse_port = None  # PulsePort | None -- set by main.py when pulse tracking enabled
        self._ws_mode = os.getenv("AGENT_WS_MODE", "legacy")
        self._ephemeral_provisioner = None
        self._live_adapter: JarvisPeerPort | None = None  # LiveAPIAdapter -- set by main.py when System 2 enabled
        self._memory_reflex_enabled = os.getenv("BRAIN_MEMORY_REFLEX", "false").lower() == "true"
        self._reflex_fired_for: set[str] = set()  # event IDs with gate already fired this cycle
        self._response_emitted_for: set[str] = set()  # event IDs with response already emitted this cycle
        self._recall_lessons: dict[str, list] = {}  # event_id -> lesson hits for RECALL SI block
        self._last_embedding_warmup: float = 0.0
        # Brain skill loading (required -- monolith fallback removed)
        self._progressive_skills = True
        self._skill_loader = None
        self._skills_version: str | None = None
        self._skills_reload_lock: asyncio.Lock = asyncio.Lock()
        self._cached_wire_tools: list[dict] | None = None
        self._cached_wire_tools_sha8: str | None = None
        self._cached_global_core_si: tuple[Any, Any, str, str] | None = None
        self._frozen_anchors: OrderedDict[str, _FrozenAnchor] = OrderedDict()
        try:
            from .brain_skill_loader import BrainSkillLoader
            skills_path = Path(__file__).parent / "brain_skills"
            self._skill_loader = BrainSkillLoader(
                str(skills_path), redis=self.blackboard.redis, include_generated_map=True,
            )
        except Exception as e:
            logger.error(f"Failed to load brain skills: {e}. Brain will raise on first event.")
            self._skill_loader = None
        # Global dispatch WIP cap (flow engineering: Peak Throughput Principle)
        max_dispatches = int(os.getenv("BRAIN_MAX_CONCURRENT_DISPATCHES", "0"))
        self._dispatch_semaphore = asyncio.Semaphore(max_dispatches) if max_dispatches > 0 else None

        skills_status = f"progressive ({len(self._skill_loader.available_phases())} phases)" if self._skill_loader else "monolith"
        wip_status = f"wip_cap={max_dispatches}" if max_dispatches > 0 else "wip_cap=off"
        logger.info(f"Brain initialized (provider={self.provider}, model={self.model_name}, skills={skills_status}, {wip_status}, agents={list(self.agents.keys())})")

        # Initialize tool router context — singleton, methods take event_id
        self._tool_ctx = _BrainToolContext(self)

    JOURNAL_CACHE_TTL = 60  # seconds

    @property
    def skill_loader(self) -> BrainSkillLoader | None:
        """Public accessor for the cognitive graph API."""
        return self._skill_loader

    async def _get_journal_cached(self, service: str, *, include_private_general: bool = True) -> list[str]:
        """Get journal with 60s in-memory cache. Invalidated on close_event."""
        cache_key, now = (service if include_private_general else f"{service}:no_priv"), time.time()
        cached = self._journal_cache.get(cache_key)
        if cached and (now - cached[0]) < self.JOURNAL_CACHE_TTL: return cached[1]
        entries = await (self.blackboard.get_journal(service) if include_private_general else self.blackboard.get_journal(service, include_private_general=False))
        self._journal_cache[cache_key] = (now, entries)
        return entries

    # Sources that bypass the global WIP cap entirely (admitted immediately).
    # User-initiated + meta-cognitive events don't queue behind automated work.
    # The 1.3x headroom in cap sizing accounts for bypass-event overhead.
    _BYPASS_SOURCES = AUTOMATED_WIP_EXCLUDED_SOURCES

    # Roles with no persistent sidecar -- always dispatch via EphemeralProvisioner.
    EPHEMERAL_ONLY_ROLES = frozenset({"security_analyst", "code_reviewer", "explorer"})

    async def _count_global_wip(self, include_new: bool = False) -> int:
        """Count automated WIP events (active + deferred, optionally new), excluding interactive & user-parked.

        Uses 2-RTT pipeline metadata (or status-map fallback) and also excludes
        in-flight self._waiting_for_user entries not yet flushed to Redis.
        """
        meta_map = await fetch_active_events_meta(self.blackboard)
        return sum(
            1 for eid, meta in meta_map.items()
            if is_automated_wip_event(meta, include_new=include_new)
            and eid not in self._waiting_for_user
        )

    async def _get_adapter(self):
        """Lazy-load LLM adapter (Gemini or Claude based on LLM_PROVIDER)."""
        if self._adapter is None:
            try:
                from .llm import create_adapter

                self._adapter = create_adapter(
                    provider=self.provider,
                    project=self.project,
                    location=self.location,
                    model_name=self.model_name,
                )
                self._llm_available = True
                logger.info(f"Brain LLM adapter initialized: {self.provider}/{self.model_name}")

            except Exception as e:
                logger.warning(f"LLM adapter not available: {e}. Brain stays in probe mode.")
                self._adapter = None

        return self._adapter

    # =========================================================================
    # Event Processing
    # =========================================================================

    @staticmethod
    def _github_pr_differs(a: EventDocument, b: EventDocument) -> bool:
        """Return True if both events have github_context (or github_issue_context) with different identifiers."""
        if not (a.event and a.event.evidence and b.event and b.event.evidence):
            return False

        def _extract_ref(ev) -> tuple[dict, int | str | None] | None:
            gh = getattr(ev, "github_context", None) or {}
            if gh.get("pr_number"):
                return gh, gh["pr_number"]
            issue = getattr(ev, "github_issue_context", None) or {}
            if issue.get("issue_number"):
                return issue, issue["issue_number"]
            if gh or issue:
                ctx = gh or issue
                return ctx, gh.get("pr_number") or issue.get("issue_number")
            return None

        a_ref = _extract_ref(a.event.evidence)
        b_ref = _extract_ref(b.event.evidence)
        if not a_ref or not b_ref:
            return False
        a_ctx, a_num = a_ref
        b_ctx, b_num = b_ref
        if a_ctx.get("owner") and a_ctx.get("repo") and b_ctx.get("owner") and b_ctx.get("repo"):
            return (a_ctx["owner"], a_ctx["repo"], a_num) != (b_ctx["owner"], b_ctx["repo"], b_num)
        return a_num != b_num

    @staticmethod
    def _extract_jira_context(doc: EventDocument) -> tuple[bool, str | None]:
        """Return (is_jira_event, normalized_issue_key) from top-level subject_type and nested jira_context."""
        return extract_jira_context(doc)

    @classmethod
    def _jira_issue_differs(cls, a: EventDocument, b: EventDocument) -> bool:
        """Return True if Jira context distinguishes the two events as different work items."""
        a_is_jira, a_key = cls._extract_jira_context(a)
        b_is_jira, b_key = cls._extract_jira_context(b)
        if not a_is_jira and not b_is_jira:
            return False
        if a_is_jira != b_is_jira:
            return True
        return a_key != b_key

    @staticmethod
    def _extract_mr_url(event: EventDocument) -> str | None:
        """Extract normalized MR/PR/Issue URL from gitlab_context, kargo_context, github_context, or github_issue_context.

        Returns None safely for legacy string evidence (pre-EventEvidence data).
        """
        if not (event.event and event.event.evidence):
            return None
        ev = event.event.evidence
        stale_mirror = is_stale_verification_gitlab_mirror(event)
        url = None
        gl = getattr(ev, "gitlab_context", None)
        if not stale_mirror and isinstance(gl, dict) and gl.get("target_url"):
            url = gl["target_url"]
        if not url:
            kc = getattr(ev, "kargo_context", None)
            if not stale_mirror and isinstance(kc, dict) and kc.get("mr_url") and kc.get("failure_type") != "verification":
                url = kc["mr_url"]
        if not url:
            gh = getattr(ev, "github_context", None)
            if isinstance(gh, dict) and gh.get("pr_url"):
                url = gh["pr_url"]
        if not url:
            gh_issue = getattr(ev, "github_issue_context", None)
            if isinstance(gh_issue, dict) and gh_issue.get("html_url"):
                url = gh_issue["html_url"]
        if url:
            return url.split("#")[0].rstrip("/")
        return None

    @staticmethod
    def _extract_bot_instructions(text: Optional[str]) -> Optional[str]:
        """Extract Bot or DARWIN Instructions section bounded by sibling H1/H2 outside code fences."""
        if not text:
            return None
        lines = text.splitlines()

        def _prefix_tokens(prefix: str) -> tuple[str, ...]:
            return tuple(
                ">" if tok == ">" else "list"
                for tok in _CONTAINER_TOKEN_RE.findall(prefix)
            )

        def _match_fence_open(line: str) -> tuple[str, int, int, tuple[str, ...]] | None:
            m_prefix = _CONTAINER_PREFIX_RE.match(line)
            if m_prefix:
                prefix = m_prefix.group(0)
                prefix_col = len(prefix.expandtabs(4))
                candidate = line[m_prefix.end():]
                tokens = _prefix_tokens(prefix)
            else:
                prefix_col = 0
                candidate = line
                tokens = ()
            m = _FENCE_OPEN_RE.match(candidate)
            if not m:
                return None
            marker, info = m.group(1), m.group(2)
            if marker[0] == "`" and "`" in info:
                return None
            lead_in_cand = len(candidate) - len(candidate.lstrip(" "))
            return (marker[0], len(marker), prefix_col + lead_in_cand, tokens)

        def _is_fence_close(
            line: str,
            fence_char: str,
            fence_len: int,
            fence_col: int,
            open_tokens: tuple[str, ...],
        ) -> bool:
            candidates: list[tuple[str, int]] = [(line, 0)]
            if open_tokens:
                m_prefix = _CONTAINER_PREFIX_RE.match(line)
                if m_prefix:
                    prefix = m_prefix.group(0)
                    cand_tokens = _prefix_tokens(prefix)
                    if open_tokens[:len(cand_tokens)] == cand_tokens:
                        candidates.append((line[m_prefix.end():], len(prefix.expandtabs(4))))
            for cand, prefix_col in candidates:
                lead = len(cand) - len(cand.lstrip(" "))
                max_lead = max(3, fence_col - prefix_col + 3)
                if lead > max_lead:
                    continue
                rest = cand[lead:]
                if not rest.startswith(fence_char * fence_len):
                    continue
                if rest.lstrip(fence_char).strip(" \t") == "":
                    return True
            return False

        def _is_container_terminated(
            line: str,
            fence_col: int,
            open_tokens: tuple[str, ...],
        ) -> bool:
            if not open_tokens:
                return False
            if open_tokens[0] == ">":
                return _BLOCKQUOTE_PREFIX_RE.match(line) is None
            if open_tokens[0] == "list":
                if line.strip() == "":
                    return False
                m_prefix = _CONTAINER_PREFIX_RE.match(line)
                if m_prefix and _prefix_tokens(m_prefix.group(0))[0] == "list":
                    return False
                expanded = line.expandtabs(4)
                return len(expanded) - len(expanded.lstrip(" ")) < fence_col
            return False

        # Pass 1: locate header starting from line 0, ignoring fenced blocks.
        fence: tuple[str, int, int, tuple[str, ...]] | None = None
        header_idx: int | None = None
        for idx, line in enumerate(lines):
            if fence is not None:
                if _is_fence_close(line, *fence):
                    fence = None
                    continue
                if not _is_container_terminated(line, fence[2], fence[3]):
                    continue
                fence = None
            opened = _match_fence_open(line)
            if opened is not None:
                fence = opened
                continue
            if _BOT_INSTR_HEADER_RE.match(line):
                header_idx = idx
                break
        if header_idx is None:
            return None

        # Pass 2: stop at the first H1/H2 outside closed code fences.
        fence = None
        post_header_fence_start: int | None = None
        end_idx = len(lines)
        for idx in range(header_idx + 1, len(lines)):
            line = lines[idx]
            if fence is not None:
                if _is_fence_close(line, *fence):
                    fence = None
                    post_header_fence_start = None
                    continue
                if not _is_container_terminated(line, fence[2], fence[3]):
                    continue
                fence = None
                post_header_fence_start = None
            opened = _match_fence_open(line)
            if opened is not None:
                fence = opened
                post_header_fence_start = idx
                continue
            if _H1_H2_HEADER_RE.match(line):
                end_idx = idx
                break

        # If a fence hit EOF unclosed, fall back to scanning from post_header_fence_start + 1
        # so earlier closed fences stay intact while sibling H1/H2 after the unclosed opener still bounds.
        if fence is not None and post_header_fence_start is not None:
            for idx in range(post_header_fence_start + 1, len(lines)):
                if _H1_H2_HEADER_RE.match(lines[idx]):
                    end_idx = idx
                    break

        return "\n".join(lines[header_idx:end_idx]).strip()

    @staticmethod
    def _format_merge_evidence(duplicate: EventDocument) -> str:
        """Format duplicate event's evidence as markdown for conversation injection.

        Intentionally duplicates structure from _event_to_markdown (lines 3497-3531)
        rather than sharing a helper, because _event_to_markdown is a @staticmethod
        used by queue.py (ai-rule #8) and the merge format may diverge.
        """
        lines = [
            f"Related event {duplicate.id} (source={duplicate.source}) "
            f"detected for the same MR. Context merged below.",
            "",
            f"**Service:** {duplicate.service}",
            f"**Reason:** {duplicate.event.reason if duplicate.event else 'unknown'}",
        ]
        evidence = duplicate.event.evidence if duplicate.event else None
        if evidence and hasattr(evidence, "gitlab_context") and evidence.gitlab_context:
            gl = evidence.gitlab_context
            mr_title = sanitize_untrusted_line(gl.get("mr_title", ""), max_len=200)
            lines.append("")
            lines.append("## GitLab Context")
            lines.append(f"- **Project:** {gl.get('project_path', '')}")
            lines.append(f"- **MR:** !{gl.get('mr_iid', '')} - {mr_title}")
            lines.append(f"- **MR URL:** {gl.get('target_url', '')}")
            lines.append(f"- **Pipeline:** {gl.get('pipeline_status', 'unknown')}")
            lines.append(f"- **Merge Status:** {gl.get('merge_status', '')}")
            lines.append(f"- **Author:** {gl.get('author', '')}")
            maintainer = gl.get("maintainer", {})
            if maintainer:
                emails = maintainer.get("emails", [])
                lines.append(f"- **Maintainer Emails:** {', '.join(emails) if emails else 'none'}")
            mr_desc = gl.get("mr_description", "")
            instr = Brain._extract_bot_instructions(mr_desc)
            if instr:
                lines.append("")
                lines.append(sanitize_untrusted_block(instr, max_len=32_000))
        gh = getattr(evidence, "github_context", None) or (isinstance(evidence, dict) and evidence.get("github_context"))
        if gh:
            _g = gh.get if isinstance(gh, dict) else (lambda k, d="": getattr(gh, k, d))
            pr_title = sanitize_untrusted_line(_g("pr_title", ""), max_len=200)
            lines.append("")
            lines.append("## GitHub Context")
            lines.append(f"- **Repo:** {_g('owner', '')}/{_g('repo', '')}")
            lines.append(f"- **PR:** #{_g('pr_number', '')} - {pr_title}")
            lines.append(f"- **PR URL:** {_g('pr_url', '')}")
            lines.append(f"- **Checks:** {_g('check_status', 'unknown')}")
            if _g("head_branch") or _g("base_branch"):
                head_br = sanitize_untrusted_line(_g("head_branch", ""), max_len=200)
                base_br = sanitize_untrusted_line(_g("base_branch", ""), max_len=200)
                lines.append(f"- **Branches:** {head_br} -> {base_br}")
            lines.append(f"- **Author:** {_g('author', '')}")
            maintainer = _g("maintainer", {}) or {}
            if maintainer:
                emails = maintainer.get("emails", []) if isinstance(maintainer, dict) else getattr(maintainer, "emails", [])
                lines.append(f"- **Maintainer Emails:** {', '.join(emails) if emails else 'none'}")
            body = _g("pr_body", "") or _g("body", "")
            instr = Brain._extract_bot_instructions(body)
            if instr:
                lines.append("")
                lines.append(sanitize_untrusted_block(instr, max_len=32_000))
        if evidence and hasattr(evidence, "kargo_context") and evidence.kargo_context:
            kc = evidence.kargo_context
            lines.append("")
            lines.append("## Kargo Context")
            lines.append(f"- **Project:** {sanitize_untrusted_line(kc.get('project', ''), max_len=120, redact=False)}")
            lines.append(f"- **Stage:** {sanitize_untrusted_line(kc.get('stage', ''), max_len=120, redact=False)}")
            lines.append(f"- **Promotion:** {sanitize_untrusted_line(kc.get('promotion', ''), max_len=120, redact=False)}")
            lines.append(f"- **Phase:** {sanitize_untrusted_line(kc.get('phase', ''), max_len=120, redact=False)}")
            lines.append(f"- **Failed Step:** {sanitize_untrusted_line(kc.get('failed_step') or 'N/A', max_len=120, redact=False)}")
            if kc.get("failure_type") == "verification":
                lines.append("- **Failure Type:** verification")
            if kc.get("verification_id"):
                lines.append(
                    f"- **Verification ID:** {sanitize_kargo_id(kc['verification_id'], max_len=120)}"
                )
            if kc.get("analysis_run"):
                lines.append(
                    f"- **AnalysisRun:** {sanitize_kargo_id(kc['analysis_run'], max_len=120)}"
                )
            lines.append(f"- **Error:** {sanitize_untrusted_line(kc.get('message', ''), max_len=200, redact=True)}")
            if kc.get("mr_url"):
                lines.append(f"- **MR URL:** {sanitize_untrusted_line(kc['mr_url'], max_len=512, redact=True)}")
        return "\n".join(lines)

    async def process_event(
        self, event_id: str, prefetched_event: Optional[EventDocument] = None,
    ) -> None:
        """
        Process an event with per-event lock to prevent concurrent calls.
        
        Args:
            event_id: Event ID to process.
            prefetched_event: If provided, skip the initial Redis GET.
                Only pass from the event loop scan where the event was
                just fetched. All other callers should use the default None.
        """
        if self._shutting_down:
            logger.debug("shutdown: suppressing process_event intake for %s", event_id)
            return
        async with self._event_locks[event_id]:
            await self._process_event_inner(event_id, prefetched_event)

    @_with_recall_cleanup
    async def _process_event_inner(
        self, event_id: str, prefetched_event: Optional[EventDocument] = None,
    ) -> None:
        """
        Process an event. Reads from Redis, decides next action, writes back.
        
        Includes deduplication: if another active event exists for the same
        service, close this one as a duplicate.
        """
        self._last_processed[event_id] = time.time()

        # Generate cycle_id for subscription lifecycle tracking (subscribe + defer in same cycle)
        from uuid import uuid4
        self._cycle_id_for_event[event_id] = str(uuid4())

        # Use prefetched event if available (from loop scan), otherwise fetch fresh
        event = prefetched_event or await self.blackboard.get_event(event_id)
        if not event:
            logger.warning(f"Event {event_id} not found")
            return

        # CLOSED guard: skip events that were closed concurrently
        if event.status == EventStatus.CLOSED:
            logger.debug(f"Skipping closed event {event_id}")
            return

        # evt-996e33ec: user-initiated events are created with their first turn
        # (create_event(initial_turns=...)). A blank chat/slack event inside the grace
        # window means a caller regressed -- let the resync scan retry (blank NEW events
        # are re-enqueued by the scan) instead of triaging a context-free event.
        if (
            not event.conversation
            and event.source in ("chat", "slack")
            and event.processing_started_at is None
            and time.time() - (event.queued_at or 0) < _BLANK_USER_EVENT_GRACE_SECONDS
        ):
            logger.warning(
                "Blank %s event %s popped before its first turn; deferring to resync scan",
                event.source, event_id,
            )
            return

        # Mirror active meta-event ID on first process of a jarvis event
        if event.source == "jarvis" and self._active_meta_event_id != event_id:
            self._active_meta_event_id = event_id

        # WAITING-FOR-AGENT guard: skip processing until a non-brain participant responds
        # AFTER the wait was set (scoped to conversation[wait_turn:]).
        if event_id in self._waiting_for_agent:
            _, wait_turn = self._waiting_for_agent[event_id]
            has_response = any(
                t.status.value == "delivered" and _is_participant_turn(t)
                for t in event.conversation[wait_turn:]
            )
            if has_response:
                self._waiting_for_agent.pop(event_id, None)
                logger.info(f"Cleared _waiting_for_agent for {event_id}: participant responded (post-wait scoped)")
            else:
                logger.debug(f"Skipping process_event for {event_id}: waiting for participant")
                return

        # JARVIS intermediate wake filter: prevent JARVIS turns from waking FRIDAY
        # when an agent is actively working on a non-jarvis event. JARVIS observations
        # are valuable but should not interrupt agent execution — they're consumed on
        # next natural wake. Exception: CHAOTIC domain bypasses (urgency overrides).
        if (
            event_id in self._active_tasks
            and not self._active_tasks[event_id].done()
            and event.source != "jarvis"
            and event.conversation
            and event.conversation[-1].actor == "jarvis"
            and _resolve_domain(getattr(event, "brain_domain", "")) != "chaotic"
        ):
            logger.debug(
                "Suppressing JARVIS intermediate wake for %s (agent active)", event_id
            )
            return

        # Clear orphan re-queue count on successful recovery (event now has turns)
        if event.conversation and event_id in self._orphan_requeue_count:
            self._orphan_requeue_count.pop(event_id, None)
            self._orphan_last_attempt.pop(event_id, None)

        # Clear thinking bypass count if trailing turns are not thoughts
        if event.conversation and event_id in self._thinking_bypass_count:
            last_t = event.conversation[-1]
            act = last_t.action if hasattr(last_t, "action") else (last_t.get("action") if isinstance(last_t, dict) else None)
            actor = last_t.actor if hasattr(last_t, "actor") else (last_t.get("actor") if isinstance(last_t, dict) else None)
            # Automated nudges fire on the same idle threshold as the bypass; resetting on them would
            # let nudge->think cycles dodge the 3-strike cap forever.
            if not (actor == "brain" and act == "thoughts") and not _is_automated_nudge(last_t):
                self._thinking_bypass_count.pop(event_id, None)
                self._thinking_bypass_time.pop(event_id, None)
                self._escalated_thinking_events.discard(event_id)

        # Clear error escalation and backoff state if trailing turn is not brain.error
        if event.conversation and (event_id in self._escalated_error_events or event_id in self._last_error_retry):
            last_t = event.conversation[-1]
            act = last_t.action if hasattr(last_t, "action") else (last_t.get("action") if isinstance(last_t, dict) else None)
            actor = last_t.actor if hasattr(last_t, "actor") else (last_t.get("actor") if isinstance(last_t, dict) else None)
            if not (actor == "brain" and act == "error"):
                self._escalated_error_events.discard(event_id)
                self._last_error_retry.pop(event_id, None)

        # Dedup: if this is a new event (no turns yet), check for existing active or waiting_approval events.
        # Two passes per iteration (single loop):
        #   Pass 1: service-name match (same-source duplicates, existing behavior)
        #   Pass 2: MR URL cross-match (cross-source duplicates, new -- kargo <-> headhunter)
        # Skip for user-initiated sources (chat/slack) -- "general" is a catch-all.
        if not event.conversation and event.source not in ("chat", "slack"):
            active_ids = await self.blackboard.get_active_events()
            waiting_ids = await self.blackboard.get_waiting_approval_events()
            all_ids = list(dict.fromkeys(active_ids + waiting_ids))
            new_ctx = (getattr(event.event.evidence, "gitlab_context", None) or {}) if (event.event and event.event.evidence) else {}
            new_mr = new_ctx.get("mr_iid")
            new_project = new_ctx.get("project_id")
            new_mr_url = self._extract_mr_url(event)
            for eid in all_ids:
                if eid == event_id:
                    continue
                existing = await self.blackboard.get_event(eid)
                if not (existing
                        and existing.conversation
                        and existing.status.value in ("active", "new", "deferred", "waiting_approval")):
                    continue

                # Pass 1: service-name match — same service, check if same work item
                if existing.service == event.service:
                    ex_ctx = (getattr(existing.event.evidence, "gitlab_context", None) or {}) if (existing.event and existing.event.evidence) else {}
                    ex_mr = ex_ctx.get("mr_iid")
                    ex_project = ex_ctx.get("project_id")
                    if new_project and ex_project and new_project != ex_project:
                        pass  # different GitLab project
                    elif new_mr and ex_mr and new_mr != ex_mr:
                        pass  # different GitLab MR
                    elif self._github_pr_differs(event, existing):
                        pass  # different GitHub PR or issue
                    elif self._jira_issue_differs(event, existing):
                        pass  # different Jira issue (or Jira vs non-Jira)
                    elif new_mr_url and self._extract_mr_url(existing) and new_mr_url != self._extract_mr_url(existing):
                        pass  # different PR/MR URL (catch-all)
                    else:
                        _, ex_jira_key = self._extract_jira_context(existing)
                        logger.info(
                            f"Closing duplicate event {event_id} -- "
                            f"existing event {eid} already handling {event.service}"
                            f"{f' MR !{ex_mr}' if ex_mr else ''}"
                            f"{f' Jira {ex_jira_key}' if ex_jira_key else ''}"
                        )
                        await self._close_and_broadcast(
                            event_id,
                            f"Duplicate: merged with existing event {eid} for {event.service}.",
                            close_reason="duplicate",
                        )
                        return

                # Pass 2: MR URL cross-match (cross-source only)
                if new_mr_url and existing.source != event.source:
                    existing_mr_url = self._extract_mr_url(existing)
                    if existing_mr_url and existing_mr_url == new_mr_url:
                        merge_text = self._format_merge_evidence(event)
                        turn = ConversationTurn(
                            turn=(await self._next_turn_number(eid)),
                            actor=event.source,
                            action="evidence",
                            result=merge_text,
                            thoughts=f"Duplicate event {event_id} closed -- {event.source} context merged.",
                        )
                        await self._append_and_broadcast(eid, turn)
                        logger.info(
                            f"Cross-source merge: {event_id} -> {eid} "
                            f"(MR URL match: {new_mr_url})"
                        )
                        await self._close_and_broadcast(
                            event_id,
                            f"Duplicate (MR URL match): context merged into {eid}.",
                            close_reason="duplicate",
                        )
                        return

        # Value stream: stamp first processing time (after dedup gate, skip re-entry after defer)
        if event.processing_started_at is None:
            await self.blackboard.stamp_event(event_id, processing_started_at=time.time())

        if event.processing_started_at is None:  # in-memory doc predates the stamp above
            await self.blackboard.record_event(
                EventType.BRAIN_EVENT_CREATED,
                {"event_id": event_id, "service": event.service, "source": event.source},
                narrative=f"New event {event_id} ({event.service}): {event.event.reason[:80] if event.event else 'unknown'}",
            )

        # Circuit breaker: count only agent execution turns (not brain routing, aligner, user)
        agent_turns = sum(
            1 for t in event.conversation
            if t.actor in ("architect", "sysadmin", "developer", "qe", "security_analyst", "code_reviewer")
        )
        if agent_turns >= MAX_TURNS_PER_EVENT:
            logger.warning(f"Event {event_id} hit max agent turns ({agent_turns}/{MAX_TURNS_PER_EVENT})")
            await self._close_and_broadcast(
                event_id,
                f"TIMEOUT: Event exceeded {MAX_TURNS_PER_EVENT} agent execution turns. Force closed.",
                close_reason="timeout",
            )
            return

        # Lifecycle: transition NEW -> ACTIVE (global WIP cap gate)
        if event.status == EventStatus.NEW:
            if event.source in self._BYPASS_SOURCES:
                # User/JARVIS: rush into WIP immediately, no cap check
                if await self.blackboard.transition_event_status(event_id, "new", EventStatus.ACTIVE):
                    logger.info(f"Event {event_id} (bypass:{event.source}) transitioned NEW -> ACTIVE")
                    await self._restamp_processing_start(event_id, event)
                    await self._broadcast({
                        "type": "event_status_changed",
                        "event_id": event_id,
                        "status": EventStatus.ACTIVE.value,
                    })
            else:
                # Automated sources: admit only if global cap allows
                cap = int(os.getenv("MAX_ACTIVE_EVENTS", "20"))
                wip = await self._count_global_wip()
                if wip >= cap:
                    logger.info(
                        "Global WIP gate: at capacity (%d/%d). Event %s stays NEW.",
                        wip, cap, event_id,
                    )
                    return
                if await self.blackboard.transition_event_status(event_id, "new", EventStatus.ACTIVE):
                    logger.info(f"Event {event_id} transitioned NEW -> ACTIVE")
                    await self._restamp_processing_start(event_id, event)
                    await self._broadcast({
                        "type": "event_status_changed",
                        "event_id": event_id,
                        "status": EventStatus.ACTIVE.value,
                    })

        # Health check: nudge idle events, escalate to human after max nudges.
        # Guards: skip if deferred (intentional wait), waiting for user/jarvis, or last real turn is brain.defer (just woke).
        if event.conversation and event_id not in self._waiting_for_user and event_id not in self._waiting_for_jarvis:
            last_real_turn = next(
                (t for t in reversed(event.conversation)
                 if not (t.actor == "user" and t.source == "automated")),
                None,
            )
            if last_real_turn and last_real_turn.actor == "brain" and last_real_turn.action == "defer":
                pass  # Just woke from defer -- defer-wake handles re-activation
            elif last_real_turn:
                inactivity = time.time() - last_real_turn.timestamp
                if inactivity > NUDGE_INTERVAL_SECONDS:
                    has_pending_nudge = any(
                        t.actor == "user" and t.source == "automated"
                        and t.status.value in ("sent", "delivered")
                        for t in event.conversation
                    )
                    if has_pending_nudge:
                        pass  # Let LLM evaluate the existing nudge before injecting more

                    else:
                        consecutive_nudges = 0
                        for t in reversed(event.conversation):
                            if t.actor == "user" and t.source == "automated":
                                consecutive_nudges += 1
                            else:
                                break

                        if consecutive_nudges >= MAX_NUDGES_BEFORE_ESCALATION:
                            await self._escalate_to_human(event_id, event, consecutive_nudges, inactivity)
                            return

                        idle_min = int(inactivity // 60)
                        nudge_turn = ConversationTurn(
                            turn=(await self._next_turn_number(event_id)),
                            actor="user",
                            action="message",
                            source="automated",
                            thoughts=f"Automated health check: this event has been idle for {idle_min} minutes with no progress. Evaluate the current state and take action: route an agent to check status, defer with a reason, or close if resolved.",
                        )
                        await self._append_and_broadcast(event_id, nudge_turn)
                        logger.info(f"Nudge injected for {event_id} ({consecutive_nudges + 1}/{MAX_NUDGES_BEFORE_ESCALATION})")
                        return

        # Snapshot turn count BEFORE LLM call -- any turns appended during processing
        # (e.g., Aligner confirm arriving mid-evaluation) will have index > turn_snapshot
        # and stay SENT/DELIVERED for the next event loop iteration.
        try:
            turn_snapshot = len(event.conversation)

            # Mark-on-read: turns entering this cycle are now EVALUATED (blue checks).
            # Gates can immediately trust "Brain has seen this." Crash recovery uses
            # the absence of PROCESSED to detect incomplete cycles.
            await self.blackboard.mark_turns_evaluated(event_id, up_to_turn=turn_snapshot)
            # Sync in-memory event to match Redis — prevents tool gates
            # (UNEVALUATED_CLOSE) from seeing stale SENT/DELIVERED on iteration 0.
            for t in event.conversation[:turn_snapshot]:
                if t.status in (MessageStatus.SENT, MessageStatus.DELIVERED):
                    t.status = MessageStatus.EVALUATED
            await self._broadcast_status_update(
                event_id, "evaluated",
                turns=[t.turn for t in event.conversation[:turn_snapshot]],
            )

            # Signal UI immediately — user sees "thinking" during RECALL/skill loading
            await self._broadcast({
                "type": "brain_thinking",
                "event_id": event_id,
                "text": "",
                "accumulated": "",
                "is_thought": True,
            })

            # Get LLM adapter; fall back to probe mode if unavailable
            adapter = await self._get_adapter()
            if not adapter:
                # PROBE MODE fallback (no LLM available)
                turn = ConversationTurn(
                    turn=(await self._next_turn_number(event_id)),
                    actor="brain",
                    action="triage",
                    thoughts=f"PROBE: Brain received event {event_id} for service {event.service}. "
                             f"Source: {event.source}. Reason: {event.event.reason}. "
                             f"Conversation has {len(event.conversation)} turns.",
                )
                await self.blackboard.append_turn(event_id, turn)
                await self.blackboard.mark_turns_evaluated(event_id, up_to_turn=turn_snapshot + 1)
                logger.info(f"Brain processed event {event_id} (probe mode)")
                return

            # Determine defer-wake state ONCE before the iterative loop.
            # Persists across iterations so tool stripping survives lookup re-invocations.
            # Index-based scan avoids timestamp ties/skew and ignores stale defers
            # superseded by a brain.route or terminal agent turn while preserving
            # StateWatcher system.notification wakes (do NOT use _is_participant_turn).
            last_defer_idx = next(
                (
                    i
                    for i in range(len(event.conversation) - 1, -1, -1)
                    if event.conversation[i].actor == "brain"
                    and event.conversation[i].action == "defer"
                ),
                -1,
            )
            if last_defer_idx < 0:
                is_defer_wake = False
            else:
                is_defer_wake = not any(
                    (t.actor == "brain" and t.action == "route")
                    or t.actor in ("user", "headhunter")
                    or (
                        t.actor not in NON_AGENT_ACTORS
                        and t.action in ("execute", "plan", "error", "question", "busy", "cancel")
                    )
                    for t in event.conversation[last_defer_idx + 1:]
                )

            # Iterative LLM loop -- re-invokes when a tool (e.g., lookup_service)
            # returns True, meaning the LLM needs to make a follow-up decision.
            # Bounded to prevent runaway loops.
            task_running = event_id in self._active_tasks and not self._active_tasks[event_id].done()
            if task_running:
                routing_turn = self._routing_turn_for_event.get(event_id, 0)
                has_agent_result = any(
                    _is_participant_turn(t) and t.action not in ("message", "plan_step")
                    and t.turn > routing_turn
                    for t in event.conversation
                )
                is_intermediate = not has_agent_result
            else:
                is_intermediate = False
            max_llm_iterations = 2 if is_intermediate else (8 if event.source == "jarvis" else 5)
            response_emitted = False  # Track if brain.response was already flushed this cycle
            acknowledged_interrupts: dict[int, int] = {}  # user turn -> len(conversation) at detection
            for iteration in range(max_llm_iterations):
                # Re-fetch event to pick up turns appended by the previous iteration
                if iteration > 0:
                    event = await self.blackboard.get_event(event_id)
                    if not event:
                        return

                # User interrupt detection: new user turns after turn_snapshot.
                # Iteration 0 has no re-fetch — interrupts arriving during iteration 0
                # are only detectable on iteration 1 (after re-fetch) or by the scan safety net.
                user_interrupt_turn: int | None = None
                if not is_intermediate:
                    new_user_turns = [
                        t for t in event.conversation[turn_snapshot:]
                        if t.actor == "user" and t.status.value in ("sent", "delivered")
                        and t.turn not in acknowledged_interrupts
                    ]
                    if new_user_turns:
                        user_interrupt_turn = new_user_turns[-1].turn
                        for t in new_user_turns:
                            acknowledged_interrupts[t.turn] = len(event.conversation)
                        response_emitted = False
                        self._response_emitted_for.discard(event_id)
                        logger.info(f"User interrupt detected for {event_id} at iteration {iteration}, turn {user_interrupt_turn}")

                should_continue = await self._process_with_llm(
                    event_id, event, is_defer_wake=is_defer_wake,
                    iteration=iteration, is_intermediate=is_intermediate,
                    response_emitted=response_emitted,
                    user_interrupt_turn=user_interrupt_turn,
                )
                # Propagate response_emitted state across iterations (RECALL continuation)
                if event_id in self._response_emitted_for:
                    response_emitted = True
                if not should_continue:
                    break
                logger.debug(f"LLM loop iteration {iteration + 1} for {event_id} (tool requested continuation)")
            else:
                logger.warning(f"Event {event_id} hit max LLM iterations ({max_llm_iterations})")

            # After LLM loop exits -- mark turns as PROCESSED (cycle complete).
            # Brain turns appended during the loop (tool results) also get PROCESSED.
            # Non-brain turns after turn_snapshot stay SENT/DELIVERED for next cycle.
            event_after = await self.blackboard.get_event(event_id)
            processed_up_to = (
                _compute_processed_up_to(
                    event_after.conversation, turn_snapshot, acknowledged_interrupts,
                )
                if event_after else turn_snapshot
            )
            await self.blackboard.mark_turns_status(
                event_id, up_to_turn=processed_up_to,
                status=MessageStatus.PROCESSED,
            )
            if event_after:
                processed_scope = event_after.conversation[:processed_up_to]
                processed_turns = [t.turn for t in processed_scope]
            else:
                processed_turns = list(range(1, turn_snapshot + 1))
            await self._broadcast_status_update(
                event_id, "processed",
                turns=processed_turns,
            )
        except Exception as e:
            event_fresh = await self.blackboard.get_event(event_id)
            if event_fresh and not _has_non_user_turns(event_fresh.conversation):
                error_turn = ConversationTurn(
                    turn=(await self._next_turn_number(event_id)),
                    actor="brain",
                    action="error",
                    thoughts=f"Brain failed on first processing: {type(e).__name__}: {_sanitize_error_text(e)}",
                )
                assigned = await self._append_and_broadcast(event_id, error_turn)
                await self.blackboard.mark_turns_status(
                    event_id, up_to_turn=turn_snapshot,
                    status=MessageStatus.PROCESSED,
                )
                # Mark the error turn by number so a user turn that arrived mid-failure
                # is not swept to PROCESSED.
                if assigned:
                    await self.blackboard.mark_turn_status(
                        event_id, assigned, MessageStatus.PROCESSED,
                    )
            raise
        finally:
            self._response_emitted_for.discard(event_id)

    async def _process_with_llm(
        self,
        event_id: str,
        event: EventDocument,
        *,
        is_defer_wake: bool = False,
        iteration: int = 0,
        is_intermediate: bool = False,
        response_emitted: bool = False,
        user_interrupt_turn: int | None = None,
    ) -> bool:
        """Process event using streaming LLM call. Broadcasts thinking chunks to UI.

        Returns True if the caller should re-invoke immediately (e.g., after
        a lookup_service call that needs a follow-up LLM decision).

        Precondition: self._adapter is not None (caller checks via _get_adapter()).
        """
        from .llm import BRAIN_TOOL_SCHEMAS

        if not self._adapter:
            _clear_recall_pulses(self, event_id)
            logger.error(f"_process_with_llm called without adapter for {event_id}")
            return False

        # Sticky note notification injection (iteration 0 only, dedup by existing turn)
        if iteration == 0:
            unread = getattr(event, "unread_notes", 0) or 0
            if unread > 0:
                has_notification = any(
                    t.actor == "system" and t.action == "notification"
                    for t in event.conversation
                )
                if not has_notification:
                    notif_turn = ConversationTurn(
                        turn=(await self._next_turn_number(event_id)),
                        actor="system",
                        action="notification",
                        thoughts=f"{unread} unread sticky note{'s' if unread != 1 else ''}. You want to read them?",
                    )
                    await self._append_and_broadcast(event_id, notif_turn)
                    event = await self.blackboard.get_event(event_id)

        # Progressive skill loading: check for hot-reload from Redis reconciler
        if self._progressive_skills and self._skill_loader:
            try:
                redis_version = await self.blackboard.redis.get("darwin:skills:version")
            except Exception:
                redis_version = None
            if redis_version and redis_version != self._skills_version:
                async with self._skills_reload_lock:
                    try:
                        inner_version = await self.blackboard.redis.get("darwin:skills:version")
                    except Exception:
                        inner_version = None
                    if inner_version and inner_version != self._skills_version:
                        loaded_from_redis = await self._skill_loader.reload_from_redis()
                        if loaded_from_redis:
                            self._skills_version = inner_version
                            logger.info(f"Brain skills reloaded from Redis (version={inner_version[:8]})")
                        else:
                            logger.info("Skill reload fell back to filesystem -- version not updated")

            # Check L1/Redis frozen Turn-0 anchor BEFORE querying Postgres graph recall
            # so Turns 1+ skip redundant DB lookups completely (VMER-2450 Step 9).
            existing_anchor = await _lookup_existing_anchor(self, event_id)

            # Fire KG lookups as tasks up front so they run concurrently with
            # _extract_context_flags's own Redis reads.
            kg_edges_task = (
                asyncio.create_task(self._check_graph_edges(event.service))
                if not is_intermediate else None
            )
            graph_recall_task = (
                asyncio.create_task(self._get_graph_recall(event))
                if existing_anchor is None else None
            )

            try:
                context_flags = await self._extract_context_flags(
                    event, is_intermediate=is_intermediate, skip_kg=True,
                )
                # Live-worker signal for the IDLE_AGENT_WAIT gate (is_intermediate is False while a worker that already
                # posted a non-message turn keeps running). Set here, like is_defer_wakeup, so the flag is always present.
                context_flags["has_active_agent_task"] = self._has_active_agent_task(event_id)
                if is_defer_wake:
                    context_flags["is_defer_wakeup"] = True
                    context_flags["consecutive_defers"] = max(context_flags.get("consecutive_defers", 0), 1)

                graph_recall: str | None = None
                if kg_edges_task is not None and graph_recall_task is not None:
                    has_edges, graph_recall = await asyncio.gather(
                        kg_edges_task, graph_recall_task, return_exceptions=True,
                    )
                    context_flags["has_graph_edges"] = False if isinstance(has_edges, BaseException) else has_edges
                elif kg_edges_task is not None:
                    try:
                        context_flags["has_graph_edges"] = bool(await kg_edges_task)
                    except Exception:
                        context_flags["has_graph_edges"] = False
                elif graph_recall_task is not None:
                    try:
                        graph_recall = await graph_recall_task
                    except Exception:
                        logger.warning("Graph recall task failed for %s (fail-open)", event.id)
                        graph_recall = None
                if isinstance(graph_recall, BaseException):
                    graph_recall = None
            finally:
                for task in (kg_edges_task, graph_recall_task):
                    if task and not task.done():
                        task.cancel()
                        try:
                            await task
                        except (asyncio.CancelledError, Exception):
                            pass

            active_phases = self._match_phases(event, context_flags)

            system_prompt = await self._build_system_prompt(event, active_phases, context_flags, graph_recall=graph_recall)
            if "post-agent" in active_phases and hasattr(self, "_schedule_graph_enrichment"):
                self._schedule_graph_enrichment(event)
            thinking_level, call_temp, phase_max_tokens = self._resolve_llm_params(
                active_phases, domain=context_flags.get("event_domain"),
            )
            if event.source == "jarvis":
                call_temp = max(call_temp, 1.7)
            elif event.source in ("chat", "slack"):
                call_temp = max(call_temp, 1.3)
        else:
            raise RuntimeError(
                "BrainSkillLoader is required. BRAIN_SYSTEM_PROMPT monolith has been removed. "
                "Ensure brain_skills/ directory exists."
            )

        # === Tool gate evaluation (all gating logic lives in tool_gates.py) ===
        from .tool_gates import (
            build_gate_context,
            evaluate_gates,
            get_intermediate_tools,
            is_defer_event_available,
        )

        brain_phase = _resolve_phase(event.brain_phase)

        # Contents are built BEFORE gate evaluation: "was history pruned or decayed?" (a real prune notice or
        # decay reference, including budget-only pruning) is the single predicate that un-gates
        # recall_pruned_turns, and it can only be answered from the built contents.
        terminal_prompt = self._resolve_terminal_prompt(active_phases, domain=context_flags.get("event_domain"))
        raw_contents = await self._build_contents(
            event,
            context_cache=context_flags,
            terminal_prompt=terminal_prompt,
            graph_recall=graph_recall,
        )
        recall_enabled = _contents_have_pruned_or_decayed(raw_contents)

        gate_ctx = build_gate_context(
            event=event,
            brain_phase=brain_phase,
            context_flags=context_flags,
            is_defer_wake=is_defer_wake,
            iteration=iteration,
            jarvis_already_waiting=event_id in self._waiting_for_jarvis,
            jarvis_wait_count=self._jarvis_wait_count.get(event_id, 0),
            has_pruned_or_decayed_turns=recall_enabled,
        )
        active_tools = evaluate_gates(BRAIN_TOOL_SCHEMAS, gate_ctx)

        if not active_tools:
            logger.error(
                f"EMPTY TOOLSET after gate evaluation for {event_id} "
                f"(phase={brain_phase}, source={event.source})"
            )
            if context_flags.get("is_intermediate"):
                # defer_event availability mirrors evaluate_gates()'s own centralized
                # WAIT_LOOP escape-valve invariant (via is_defer_event_available) rather
                # than an unconditional include -- this recovery path must not grant an
                # escape tool that the gate pipeline itself would deny.
                fallback_names = {"wait_for_agent"}
                if is_defer_event_available(gate_ctx):
                    fallback_names.add("defer_event")
                active_tools = [t for t in BRAIN_TOOL_SCHEMAS if t["name"] in fallback_names]
            else:
                active_tools = [
                    t for t in BRAIN_TOOL_SCHEMAS
                    if t["name"] in {"classify_event", "set_phase", "lookup_journal"}
                ]

        # Canonical sorted wire_tools sent unchanged to LLMPort (AUTO) for Vertex implicit cache
        # stability. Server-side gate enforcement still runs against `active_tools` below.
        wire_tools = getattr(self, "_cached_wire_tools", None)
        tools_sha8 = getattr(self, "_cached_wire_tools_sha8", None)
        if wire_tools is None or tools_sha8 is None:
            wire_tools = canonical_wire_tools(BRAIN_TOOL_SCHEMAS)
            from .prefix_builder import sha8_json
            tools_sha8 = sha8_json(wire_tools)
            try:
                self._cached_wire_tools = wire_tools
                self._cached_wire_tools_sha8 = tools_sha8
            except AttributeError:
                pass

        # recall_pruned_turns must be present BEFORE the leak check below, which would otherwise strip it
        # from an intermediate event as an ungated tool.
        if recall_enabled:
            active_tools = _ensure_recall_tool_if_needed(active_tools, BRAIN_TOOL_SCHEMAS)

        # Fail-closed invariant: intermediate events MUST only have communication tools
        if context_flags.get("is_intermediate"):
            allowed_intermediate = get_intermediate_tools(gate_ctx)
            final_names = {t["name"] for t in active_tools}
            if not final_names <= allowed_intermediate:
                leaked = final_names - allowed_intermediate
                active_tools = [t for t in active_tools if t["name"] in allowed_intermediate]
                logger.error("TOOL LEAK: intermediate gate allowed %s for %s", leaked, event_id)

        context_flags["_active_tool_names"] = [t.get("name") for t in active_tools if isinstance(t, dict) and t.get("name")]

        prompt = [
            {"role": "user", "parts": [{"text": BRAIN_PREFILL_USER}]},
            {"role": "model", "parts": [{"text": BRAIN_PREFILL_MODEL}]},
        ] + raw_contents

        # Signal UI that Brain is processing (visible even when LLM produces no text)
        await self._broadcast({
            "type": "brain_thinking",
            "event_id": event_id,
            "text": "",
            "accumulated": "",
            "is_thought": True,
        })

        max_retries = 3
        last_error = None
        accumulated_text = ""
        function_call = None
        raw_parts = None
        last_grounding = None

        ttfb_timeout, inter_chunk_timeout, total_timeout = resolve_stream_timeouts()
        last_wait_budget = ttfb_timeout
        timeout_phase = "ttfb"
        runaway_max_chars = self._resolve_runaway_max_chars(phase_max_tokens)
        timeout_retries = 0
        collapse: RepetitionCollapse | None = None
        collapse_source = ""
        collapse_chars = 0

        # Priority is stable for the whole call (including retries): derive once, outside the retry loop.
        llm_priority = derive_llm_priority(event)
        shed = _QuotaShedState(
            raw_contents=raw_contents,
            active_tools=active_tools,
            tail_budget=_TAIL_BUDGET,
            recall_enabled=recall_enabled,
            active_overlay=_build_active_overlay(self, event, context_flags),
        )
        reflex_searcher = None

        try:
            for attempt in range(max_retries + 1):
                accumulated_text = ""
                accumulated_thoughts = ""
                last_thinking_pulse_len = 0
                function_call = None
                raw_parts = None
                last_grounding = None
                collapse = None
                collapse_source = ""
                reflex_chunker, reflex_searcher = self._create_reflex_pair(
                    event_id,
                    event_domain=context_flags.get("event_domain") or "",
                    event_service=event.service or "",
                )

                try:
                    stream = None
                    stream_exhausted = False
                    preacquired = None
                    chunk_idx = 0
                    substantive_seen = False
                    timeout_phase = "ttfb"
                    last_wait_budget = ttfb_timeout
                    try:
                        acquire_fn = getattr(self._adapter, "acquire_stream_reservation", None)
                        stream_kwargs: dict[str, Any] = {
                            "system_prompt": system_prompt,
                            "contents": prompt,
                            "tools": wire_tools,
                            "temperature": call_temp,
                            "max_output_tokens": phase_max_tokens,
                            "thinking_level": thinking_level,
                            "priority": llm_priority,
                        }
                        if getattr(self._adapter, "_tracker", None) is not None and inspect.iscoroutinefunction(acquire_fn):
                            preacquired = await acquire_fn(prompt, priority=llm_priority)
                            stream_kwargs["_preacquired"] = preacquired
                        _hdr_text = (
                            str(prompt[2]["parts"][0].get("text") or "")
                            if len(prompt) > 2 and prompt[2].get("parts") and isinstance(prompt[2]["parts"][0], dict)
                            else ""
                        )
                        from .prefix_builder import sha8_text, sha8_json
                        tools_sha8 = getattr(self, "_cached_wire_tools_sha8", None) or sha8_json(wire_tools)
                        _si_cache = getattr(self, "_cached_global_core_si", None)
                        si_sha8 = _si_cache[3] if _si_cache and len(_si_cache) > 3 else sha8_text(system_prompt)
                        hdr_sha8 = sha8_text(_hdr_text)
                        hdr_full_sha8 = sha8_json(prompt[2]) if len(prompt) > 2 else ""

                        logger.info(
                            "Brain LLM call for %s: tools_sha8=%s si_sha8=%s hdr_sha8=%s hdr_full_sha8=%s "
                            "phase=%s domain=%s thinking_level=%s turn_count=%d "
                            "decay_cutoff=%d pruned_turns=%d/%d",
                            event_id,
                            tools_sha8,
                            si_sha8,
                            hdr_sha8,
                            hdr_full_sha8,
                            brain_phase,
                            context_flags.get("event_domain") or "unknown",
                            thinking_level,
                            len(event.conversation or []),
                            context_flags.get("_decay_cutoff", 0),
                            context_flags.get("_pruned_turns_count", 0),
                            context_flags.get("_newly_pruned", 0),
                        )
                        stream = self._adapter.generate_stream(**stream_kwargs)
                        it = stream.__aiter__()
                        stream_start = time.monotonic()
                        done_seen = False
                        last_ws_thought_time: float | None = None
                        last_thinking_pulse_time = time.time()
                        while True:
                            if done_seen:
                                curr_task = asyncio.current_task()
                                pre_cancels = (
                                    curr_task.cancelling() if curr_task and hasattr(curr_task, "cancelling") else 0
                                )
                                try:
                                    await asyncio.wait_for(anext(it), timeout=_ACLOSE_TIMEOUT)
                                    if curr_task and hasattr(curr_task, "cancelling") and curr_task.cancelling() > pre_cancels:
                                        raise asyncio.CancelledError()
                                except StopAsyncIteration:
                                    stream_exhausted = True
                                except (asyncio.TimeoutError, TimeoutError):
                                    if curr_task and hasattr(curr_task, "cancelling") and curr_task.cancelling() > pre_cancels:
                                        raise asyncio.CancelledError() from None
                                    logger.warning("Stream teardown timed out after done chunk for %s", event_id)
                                break

                            elapsed = 0.0 if chunk_idx == 0 else (time.monotonic() - stream_start)
                            remaining_total = total_timeout - elapsed
                            if remaining_total <= 0:
                                timeout_phase = "total"
                                last_wait_budget = total_timeout
                                raise LLMStreamTotalTimeoutError(
                                    f"LLM stream exceeded total timeout ({total_timeout}s) for {event_id}"
                                )
                            is_ttfb = not substantive_seen
                            phase_timeout = ttfb_timeout if is_ttfb else inter_chunk_timeout
                            wait_budget = min(phase_timeout, remaining_total)
                            if chunk_idx == 0:
                                timeout_phase = "ttfb"
                                last_wait_budget = wait_budget
                            elif remaining_total <= phase_timeout:
                                timeout_phase = "total"
                                last_wait_budget = total_timeout
                            elif is_ttfb:
                                timeout_phase = "ttfb"
                                last_wait_budget = phase_timeout
                            else:
                                timeout_phase = "inter-chunk"
                                last_wait_budget = phase_timeout
                            curr_task = asyncio.current_task()
                            pre_cancels = (
                                curr_task.cancelling() if curr_task and hasattr(curr_task, "cancelling") else 0
                            )
                            try:
                                chunk = await asyncio.wait_for(anext(it), timeout=wait_budget)
                            except StopAsyncIteration:
                                stream_exhausted = True
                                break
                            except asyncio.TimeoutError as te:
                                if curr_task and hasattr(curr_task, "cancelling") and curr_task.cancelling() > pre_cancels:
                                    raise asyncio.CancelledError() from None
                                if timeout_phase == "total":
                                    raise LLMStreamTotalTimeoutError(
                                        f"LLM stream exceeded total timeout ({total_timeout}s) for {event_id}"
                                    ) from te
                                if timeout_phase == "ttfb":
                                    raise LLMStreamTTFBTimeoutError(
                                        f"LLM stream TTFB timed out after {last_wait_budget}s (chunks_seen={chunk_idx}) for {event_id}"
                                    ) from te
                                raise LLMStreamInterChunkTimeoutError(
                                    f"LLM stream inter-chunk timed out after {last_wait_budget}s for {event_id}"
                                ) from te
                            if curr_task and hasattr(curr_task, "cancelling") and curr_task.cancelling() > pre_cancels:
                                raise asyncio.CancelledError()
                            chunk_idx += 1
                            if LLMChunk.is_chunk_substantive(chunk):
                                substantive_seen = True
                            if chunk.text:
                                if chunk.is_thought:
                                    accumulated_thoughts += chunk.text
                                    collapse = self._detect_repetition_collapse(
                                        accumulated_thoughts, max_chars=runaway_max_chars,
                                    )
                                    if collapse:
                                        collapse_source = "thought"
                                        collapse_chars = len(accumulated_thoughts)
                                        accumulated_thoughts = self._truncate_collapsed_thoughts(accumulated_thoughts)
                                    else:
                                        if reflex_chunker:
                                            window = reflex_chunker.feed(chunk.text)
                                            if window and reflex_searcher:
                                                reflex_searcher.fire(window)
                                        now = time.time()
                                        if (
                                            now - last_thinking_pulse_time >= _THINKING_PULSE_INTERVAL_S
                                            or (len(accumulated_thoughts) - last_thinking_pulse_len) >= _THINKING_PULSE_CHAR_DELTA
                                        ):
                                            last_thinking_pulse_time = now
                                            last_thinking_pulse_len = await self._emit_thinking_pulse(
                                                event_id, accumulated_thoughts, last_thinking_pulse_len,
                                            )
                                else:
                                    accumulated_text += chunk.text
                                    collapse = self._detect_repetition_collapse(
                                        accumulated_text, max_chars=runaway_max_chars,
                                    )
                                    if collapse:
                                        collapse_source = "text"
                                        collapse_chars = len(accumulated_text)
                                if not collapse:
                                    if chunk.is_thought:
                                        now_mono = time.monotonic()
                                        if last_ws_thought_time is None or (now_mono - last_ws_thought_time) >= 0.15:
                                            last_ws_thought_time = now_mono
                                            await self._broadcast({
                                                "type": "brain_thinking",
                                                "event_id": event_id,
                                                "text": chunk.text,
                                                "accumulated": "",
                                                "is_thought": True,
                                            })
                                    else:
                                        await self._broadcast({
                                            "type": "brain_thinking",
                                            "event_id": event_id,
                                            "text": chunk.text,
                                            "accumulated": accumulated_text[-32768:],
                                            "is_thought": False,
                                        })
                            # Chunk metadata is consumed BEFORE honouring a collapse abort so a valid
                            # function_call / usage carried on the same chunk is never dropped.
                            if chunk.function_call:
                                function_call = chunk.function_call
                            if chunk.raw_parts:
                                raw_parts = chunk.raw_parts
                            if chunk.grounding_metadata:
                                last_grounding = chunk.grounding_metadata
                            if chunk.usage:
                                _kw: dict[str, object] = {}
                                _prov = getattr(self._adapter, "_provider_name", None)
                                _team = getattr(event, "team_id", None)
                                if isinstance(_prov, str) and _prov:
                                    _kw["provider"] = _prov
                                if isinstance(_team, str) and _team:
                                    _kw["team_id"] = _team
                                _llm_pkg.record_token_usage("brain", chunk.usage, event_id, **_kw)
                            if chunk.done:
                                done_seen = True
                            if collapse:
                                if collapse.kind == "runaway":
                                    logger.warning(
                                        "Runaway %s output for %s — aborting stream (%d chars > %d-char ceiling)",
                                        collapse_source, event_id, collapse_chars, runaway_max_chars,
                                    )
                                else:
                                    logger.warning(
                                        "%s repetition collapse (%s) detected for %s — aborting stream (%d chars, token=%r)",
                                        collapse_source.capitalize(), collapse.kind, event_id, collapse_chars,
                                        collapse.token[:20],
                                    )
                                if collapse_source == "text":
                                    accumulated_text = ""
                                break
                        last_error = None
                        break
                    except asyncio.TimeoutError:
                        logger.warning(
                            f"Brain LLM stream ({timeout_phase}) timed out for {event_id} after {last_wait_budget}s (chunks_seen={chunk_idx}, attempt {attempt+1})"
                        )
                        raise
                    finally:
                        if preacquired and preacquired[1] is not None and not preacquired[2]:
                            tracker = getattr(self._adapter, "_tracker", None)
                            if tracker and hasattr(tracker, "rollback"):
                                tracker.rollback(preacquired[1])
                        # Any exit where the stream was not fully consumed (timeout, repetition-collapse break,
                        # error, cancel): close it so the SDK response/quota is released while we still hold the ref.
                        if stream is not None and not stream_exhausted and hasattr(stream, 'aclose'):
                            try:
                                await asyncio.wait_for(stream.aclose(), timeout=_ACLOSE_TIMEOUT)
                            except (asyncio.TimeoutError, Exception) as cleanup_err:
                                logger.warning(f"Stream cleanup failed for {event_id}: {cleanup_err}")
                except Exception as e:
                    _cancel_reflex_searcher(reflex_searcher)
                    last_error = e
                    if isinstance(e, asyncio.TimeoutError):
                        if not isinstance(e, LLMStreamTotalTimeoutError) and timeout_retries < 1 and attempt < max_retries:
                            timeout_retries += 1
                            logger.warning(f"Brain LLM stream ({timeout_phase}) timeout for {event_id}, retrying once")
                            await asyncio.sleep(5)
                            continue
                        accumulated_text = ""
                        accumulated_thoughts = ""
                        function_call = None
                        raw_parts = None
                        last_grounding = None
                        logger.error(f"Brain LLM stream ({timeout_phase}) timeout for {event_id} — giving up")
                        break

                    is_burst_error = isinstance(e, RequestExceedsBurstError)
                    # Local = our own QuotaTracker (acquire_stream_reservation already paced local capacity, so a
                    # shrunk prompt may retry at once). Upstream = a real HTTP 429 / resource_exhausted: backing off
                    # is the remedy there, not a smaller prompt.
                    is_local_quota = isinstance(e, QuotaExhaustedError)
                    is_upstream_rate_limit = (
                        not is_local_quota and self._is_transient(e) and self._is_rate_limit(e)
                    )
                    if attempt < max_retries and (is_local_quota or is_upstream_rate_limit):
                        conv_len = len(event.conversation or [])
                        if is_burst_error and conv_len <= 1:
                            logger.warning(
                                f"Single-turn event {event_id} cannot be shrunk to satisfy burst limit — failing fast without retry"
                            )
                            last_error = e
                            break

                        shed_tier = 0
                        if conv_len > 1:
                            try:
                                shed_tier = await self._shed_context_for_quota(
                                    event=event,
                                    context_flags=context_flags,
                                    terminal_prompt=terminal_prompt,
                                    shed=shed,
                                    attempt=attempt,
                                    only_if_over_budget=is_upstream_rate_limit,
                                    is_burst_error=is_burst_error,
                                    graph_recall=graph_recall,
                                )
                            except Exception as shed_err:
                                # Must never escape this handler: the error-turn recording below has to run.
                                logger.warning(
                                    f"Quota shedding failed for {event_id} (non-fatal): "
                                    f"{redact_pii(_sanitize_error_text(shed_err))}"
                                )
                                shed_tier = 0
                            if shed_tier:
                                prev_recall = recall_enabled
                                raw_contents = shed.raw_contents
                                active_tools = shed.active_tools
                                context_flags["_active_tool_names"] = [t.get("name") for t in active_tools if isinstance(t, dict) and t.get("name")]
                                prompt = shed.prompt
                                recall_enabled = shed.recall_enabled
                                if recall_enabled != prev_recall:
                                    gate_ctx = build_gate_context(
                                        event=event,
                                        brain_phase=brain_phase,
                                        context_flags=context_flags,
                                        is_defer_wake=is_defer_wake,
                                        iteration=iteration,
                                        jarvis_already_waiting=event_id in self._waiting_for_jarvis,
                                        jarvis_wait_count=self._jarvis_wait_count.get(event_id, 0),
                                        has_pruned_or_decayed_turns=recall_enabled,
                                    )
                                    active_tools = evaluate_gates(BRAIN_TOOL_SCHEMAS, gate_ctx)
                                    if recall_enabled:
                                        active_tools = _ensure_recall_tool_if_needed(active_tools, BRAIN_TOOL_SCHEMAS)
                                    if context_flags.get("is_intermediate"):
                                        allowed_intermediate = get_intermediate_tools(gate_ctx)
                                        active_tools = [t for t in active_tools if t["name"] in allowed_intermediate]
                                    shed.active_tools = active_tools

                        if shed_tier:
                            if is_local_quota and (shed_tier == 1 or is_burst_error):
                                continue
                            delay = self._quota_backoff_delay(attempt)
                            logger.warning(
                                f"Brain LLM rate-limit / quota error for {event_id} (attempt {attempt+1}/{max_retries+1}): "
                                f"{redact_pii(_sanitize_error_text(e))}. Retrying in {delay:.0f}s..."
                            )
                            await asyncio.sleep(delay)
                            continue
                        if is_burst_error:
                            logger.warning(
                                f"Burst error for {event_id} but the prompt could not be shrunk further — failing fast"
                            )
                            last_error = e
                            break
                        # Nothing shed (upstream limit on an already-small prompt, or a no-op shed): fall through
                        # to the generic transient backoff below.

                    if attempt < max_retries and self._is_transient(e):
                        is_rate_limit = self._is_rate_limit(e)
                        delay = _retry_backoff_delay(attempt, 30 if is_rate_limit else 5)
                        logger.warning(f"Brain LLM transient error for {event_id} (attempt {attempt+1}/{max_retries+1}, {'rate-limit' if is_rate_limit else 'transient'}): {redact_pii(_sanitize_error_text(e))}. Retrying in {delay:.0f}s...")
                        await asyncio.sleep(delay)
                        continue
                    err_str = str(e)
                    if "400" in err_str or "INVALID_ARGUMENT" in err_str:
                        token_est = self._estimate_tokens(prompt)
                        logger.error(
                            f"Brain LLM 400 for {event_id} "
                            f"(turns={len(event.conversation)}, est_tokens={token_est}): {e}",
                            exc_info=True,
                        )
                    else:
                        logger.error(f"Brain LLM streaming failed for {event_id}: {e}", exc_info=True)
                    break
                except BaseException:
                    _cancel_reflex_searcher(reflex_searcher)
                    raise
        finally:
            # Clear thinking indicator ONCE after the loop exits
            await self._broadcast({"type": "brain_thinking_done", "event_id": event_id})

        # Collapse abort without a tool call: the partial output is unusable and must not be persisted or
        # replayed. Record an explicit diagnostic turn (once) instead of returning False with no error state.
        if collapse is not None and not function_call:
            _cancel_reflex_searcher(reflex_searcher)
            _clear_recall_pulses(self, event_id)
            self._reasoning_by_event.pop(event_id, None)
            if collapse.kind == "runaway":
                detail = f"{collapse_source} exceeded the {runaway_max_chars}-char runaway ceiling"
            else:
                detail = f"{collapse_source} entered a {collapse.kind} repetition loop ({len(collapse.token)}-char unit)"
            turn = ConversationTurn(
                turn=(await self._next_turn_number(event_id)),
                actor="brain",
                action="error",
                thoughts=f"LLM stream aborted: {detail}; no tool call or valid output was produced",
            )
            await self._append_and_broadcast(event_id, turn)
            return False

        # If any retry loop exited with last_error, clear partial accumulators and write error turn
        if last_error:
            _clear_recall_pulses(self, event_id)
            accumulated_text = ""
            accumulated_thoughts = ""
            function_call = None
            raw_parts = None
            last_grounding = None
            self._reasoning_by_event.pop(event_id, None)
            is_timeout = isinstance(last_error, asyncio.TimeoutError)
            if is_timeout:
                error_text = (
                    f"LLM stream ({timeout_phase}) timed out (budget {last_wait_budget}s) after {attempt + 1} attempts"
                )
            else:
                sanitized = redact_pii(_sanitize_error_text(last_error))
                transient_tag = f" {_TRANSIENT_ERROR_TAG}" if self._is_transient(last_error) else ""
                error_text = f"LLM call failed after {attempt + 1} attempts{transient_tag}: {sanitized}"
            turn = ConversationTurn(
                turn=(await self._next_turn_number(event_id)),
                actor="brain",
                action="error",
                thoughts=error_text,
            )
            await self._append_and_broadcast(event_id, turn)
            return False

        # Normalize raw response parts for thought_signature preservation
        captured_parts = self._normalize_response_parts(raw_parts) if raw_parts else None

        # Closed guard: event may have been force-closed during the LLM call
        if await self._is_event_closed(event_id):
            _cancel_reflex_searcher(reflex_searcher)
            _clear_recall_pulses(self, event_id)
            logger.info(f"Event {event_id} closed during LLM call -- discarding result")
            return False

        try:
            grounding_evidence = ""
            if last_grounding and last_grounding.get("chunks"):
                resolved_chunks = await self._resolve_grounding_urls(last_grounding["chunks"])
                sources = "\n".join(
                    f"- [{c['title']}]({c['uri']})"
                    for c in resolved_chunks
                    if c.get("uri")
                )
                queries = ", ".join(last_grounding.get("queries", []))
                grounding_evidence = f"\n\n## Web Search Context\n\nQueries: {queries}\n\nSources:\n{sources}"
                logger.info(f"Google Search grounding for {event_id}: {len(resolved_chunks)} sources (resolved)")

            # -- Parallel FC batch detection (v2 only) --
            function_calls = [
                p for p in (captured_parts or []) if p.get("functionCall")
            ]
            if _THOUGHT_SIG_V2 and len(function_calls) > 1:
                batch_fcs = function_calls[:_MAX_BATCH_SIZE]
                batch_size = len(batch_fcs)
                active_names = {t["name"] for t in active_tools}
                is_terminal = _batch_is_terminal_for_flush(
                    batch_fcs, event, active_names, gate_ctx=gate_ctx,
                )
                # Flush text before batch
                clean_accumulated = sanitize_call_syntax(accumulated_text) or ""
                if clean_accumulated and not response_emitted:
                    if is_terminal:
                        response_turn = ConversationTurn(
                            turn=(await self._next_turn_number(event_id)),
                            actor="brain",
                            action="response",
                            thoughts=clean_accumulated,
                            evidence=grounding_evidence if grounding_evidence else None,
                            response_parts=None,
                        )
                        await self._append_and_broadcast(event_id, response_turn)
                        await self._emit_executive_pulse(event_id, [("tool:brain_response", "tool")])
                        self._last_processed[event_id] = time.time()
                        self._response_emitted_for.add(event_id)
                    else:
                        narration_turn = ConversationTurn(
                            turn=(await self._next_turn_number(event_id)),
                            actor="brain",
                            action="thoughts",
                            thoughts=clean_accumulated,
                        )
                        await self._append_and_broadcast(event_id, narration_turn)

                # H2 fix: positional truncation of captured_parts to executed FCs only
                if len(function_calls) > _MAX_BATCH_SIZE:
                    fc_count = 0
                    filtered = []
                    for p in captured_parts:
                        if p.get("functionCall"):
                            if fc_count < _MAX_BATCH_SIZE:
                                filtered.append(p)
                            fc_count += 1
                        else:
                            filtered.append(p)
                    captured_parts = filtered

                logger.info(
                    "Parallel FC batch for %s: %d FCs [%s]",
                    event_id, batch_size,
                    ", ".join(fc["functionCall"]["name"] for fc in batch_fcs),
                )

                # RECALL fires once for entire batch (not per-FC)
                if reflex_chunker and reflex_searcher:
                    final_window = reflex_chunker.flush()
                    if final_window:
                        reflex_searcher.fire(final_window)

                # An exempt FC anywhere in the batch skips the gate: blocking the batch would block it too.
                has_exempt = any(fc["functionCall"]["name"] in _REFLEX_EXEMPT for fc in batch_fcs)
                if has_exempt:
                    _cancel_reflex_searcher(reflex_searcher)
                if (
                    reflex_searcher
                    and event_id not in self._reflex_fired_for
                    and not has_exempt
                ):
                    try:
                        lessons = await reflex_searcher.gather(timeout=0.5)
                        if lessons:
                            titles = [l.get("payload", {}).get("title") or l.get("payload", {}).get("topic", "") for l in lessons]
                            self._recall_lessons[event_id] = lessons
                            self._reflex_fired_for.add(event_id)
                            first_fc_name = batch_fcs[0]["functionCall"]["name"]
                            try:
                                await self._broadcast({
                                    "type": "brain_recall_hit",
                                    "event_id": event_id,
                                    "lesson_count": len(lessons),
                                    "titles": titles,
                                    "blocked_tool": first_fc_name,
                                })
                            except Exception as be:
                                logger.warning(f"RECALL broadcast failed for {event_id} (non-fatal): {be}")
                            return True
                    except Exception as e:
                        logger.warning(f"Memory reflex gate error for {event_id}: {e}")

                self._reasoning_by_event[event_id] = accumulated_thoughts or None
                await self._emit_thinking_pulse(event_id, accumulated_thoughts, last_thinking_pulse_len)
                self._empty_output_retries.pop(event_id, None)

                batch_halted = False
                last_result = None
                halt_reinvoke = False
                for i, fc_part in enumerate(batch_fcs):
                    fc_name = fc_part["functionCall"]["name"]
                    fc_args = fc_part["functionCall"].get("args", {})

                    batch_ctx = _BatchContext(
                        self._tool_ctx,
                        batch_size=batch_size if i == 0 else None,
                        batch_index=i if i > 0 else None,
                    )

                    # Authorization re-check for every FC in the batch, not just FC[1+].
                    # FC[0] is checked against the same `active_tools` set the single-FC
                    # path uses for its defense-in-depth re-validation (see valid_tool_names
                    # below) -- it was generated under that toolset, so no fresh Redis
                    # fetch is needed. FC[1+] gets an explicit re-fetch + re-evaluation
                    # since executing FC[0..i-1] may have changed brain_phase/event state
                    # (e.g. classify_event firing before select_agent).
                    try:
                        if i == 0:
                            valid_names = set(active_names)
                            if (
                                fc_name == "wait_for_user"
                                and "wait_for_user" not in valid_names
                                and event_id in self._response_emitted_for
                            ):
                                
                                if _wait_for_user_admissible(gate_ctx):
                                    valid_names.add("wait_for_user")
                        else:
                            event = await self.blackboard.get_event(event_id)
                            from .tool_gates import evaluate_gates, build_gate_context
                            from ..models import EventEvidence
                            brain_phase = _resolve_phase(event.brain_phase)
                            ev_evidence = event.event.evidence if (event and event.event) else None
                            evidence_overrides = (
                                {
                                    "event_domain": ev_evidence.brain_domain or ev_evidence.domain,
                                    "domain_confidence": ev_evidence.domain_confidence,
                                    "brain_has_classified": bool(
                                        ev_evidence.brain_domain is not None
                                        or context_flags.get("brain_has_classified")
                                    ),
                                }
                                if isinstance(ev_evidence, EventEvidence)
                                else {}
                            )
                            # FC[0] (e.g. select_agent or classify_event) may have just started a worker or
                            # mutated domain state; refresh live-agent and domain flags so subsequent FCs
                            # evaluate gates against fresh post-FC[0..i-1] state.
                            batch_flags = {
                                **context_flags,
                                **evidence_overrides,
                                "has_active_agent_task": self._has_active_agent_task(event_id),
                            }
                            gate_ctx = build_gate_context(
                                event=event,
                                brain_phase=brain_phase,
                                context_flags=batch_flags,
                                is_defer_wake=is_defer_wake,
                                iteration=iteration,
                                jarvis_already_waiting=event_id in self._waiting_for_jarvis,
                                jarvis_wait_count=self._jarvis_wait_count.get(event_id, 0),
                                has_pruned_or_decayed_turns=recall_enabled,
                            )
                            refreshed_tools = evaluate_gates(BRAIN_TOOL_SCHEMAS, gate_ctx)
                            # Same predicate as the initial toolset: a recall at FC position > 0 must stay allowed.
                            if recall_enabled:
                                refreshed_tools = _ensure_recall_tool_if_needed(refreshed_tools, BRAIN_TOOL_SCHEMAS)
                            valid_names = {t["name"] for t in refreshed_tools}
                    except Exception as e:
                        _cancel_reflex_searcher(reflex_searcher)
                        logger.error(
                            "Batch gate re-eval failed for %s at FC[%d] %s: %s",
                            event_id, i, fc_name, e, exc_info=True,
                        )
                        error_turn = ConversationTurn(
                            turn=0,
                            actor="brain",
                            action="tool_result",
                            waitingFor=fc_name,
                            thoughts=f"Internal error re-checking authorization before {fc_name} "
                                     f"(batch position {i}): {str(e)[:200]}. Batch execution halted; "
                                     "remaining queued calls in this batch were not run.",
                            response_parts=captured_parts if i == 0 else None,
                            batch_size=batch_size if i == 0 else None,
                            batch_index=i if i > 0 else None,
                        )
                        batch_turns = [error_turn]
                        for j in range(i + 1, batch_size):
                            skipped_name = batch_fcs[j]["functionCall"]["name"]
                            batch_turns.append(ConversationTurn(
                                turn=0,
                                actor="brain",
                                action="tool_result",
                                waitingFor=skipped_name,
                                thoughts=f"[GATE] Skipped: batch halted after '{fc_name}' failed.",
                                batch_index=j,
                            ))
                        try:
                            persisted = await self._append_turns_and_broadcast(event_id, batch_turns, batch_ctx=batch_ctx)
                            if not persisted:
                                halt_reinvoke = False
                                batch_halted = True
                                break
                        except Exception as e2:
                            logger.error("Batch error persistence failed for %s: %s", event_id, e2)
                            halt_reinvoke = False
                            batch_halted = True
                            break

                        if i == 0 or (not await self._is_event_closed(event_id) and last_result is not False):
                            halt_reinvoke = True
                        batch_halted = True
                        break

                    if fc_name not in valid_names:
                        _cancel_reflex_searcher(reflex_searcher)
                        from .tool_gates import diagnose_rejection
                        all_known = {t["name"] for t in BRAIN_TOOL_SCHEMAS}
                        if fc_name not in all_known:
                            rejection_reason = f"[UNKNOWN] {fc_name} is not a recognized tool."
                        else:
                            rejection_reason = diagnose_rejection(fc_name, gate_ctx)
                        logger.warning(
                            "Batch FC[%d] %s rejected by gate%s: %s",
                            i, fc_name, "" if i == 0 else f" after FC[{i - 1}]", rejection_reason,
                        )
                        rej_turn = ConversationTurn(
                            turn=0,
                            actor="brain",
                            action="tool_result",
                            waitingFor=fc_name,
                            thoughts=rejection_reason,
                            response_parts=captured_parts if i == 0 else None,
                            batch_size=batch_size if i == 0 else None,
                            batch_index=i if i > 0 else None,
                        )
                        batch_turns = [rej_turn]
                        for j in range(i + 1, batch_size):
                            skipped_name = batch_fcs[j]["functionCall"]["name"]
                            batch_turns.append(ConversationTurn(
                                turn=0,
                                actor="brain",
                                action="tool_result",
                                waitingFor=skipped_name,
                                thoughts=f"[GATE] Skipped: batch halted after '{fc_name}' failed.",
                                batch_index=j,
                            ))
                        try:
                            persisted = await self._append_turns_and_broadcast(event_id, batch_turns, batch_ctx=batch_ctx)
                            if not persisted:
                                halt_reinvoke = False
                                batch_halted = True
                                break
                        except Exception as e2:
                            logger.error("Batch rejection persistence failed for %s: %s", event_id, e2)
                            halt_reinvoke = False
                            batch_halted = True
                            break

                        if i == 0 or (not await self._is_event_closed(event_id) and last_result is not False):
                            halt_reinvoke = True
                        batch_halted = True
                        break

                    grounding = grounding_evidence if i == 0 else None
                    rp = captured_parts if i == 0 else None

                    result = await self._execute_function_call(
                        event_id, fc_name, fc_args,
                        response_parts=rp,
                        grounding_evidence=grounding,
                        _ctx_override=batch_ctx,
                    )
                    last_result = bool(result)

                    if not result:
                        if i + 1 < batch_size and not await self._is_event_closed(event_id):
                            batch_turns = []
                            for j in range(i + 1, batch_size):
                                skipped_name = batch_fcs[j]["functionCall"]["name"]
                                batch_turns.append(ConversationTurn(
                                    turn=0,
                                    actor="brain",
                                    action="tool_result",
                                    waitingFor=skipped_name,
                                    thoughts=f"[GATE] Skipped: batch halted after '{fc_name}' ended the cycle.",
                                    batch_index=j,
                                ))
                            if batch_turns:
                                try:
                                    await self._append_turns_and_broadcast(event_id, batch_turns, batch_ctx=None)
                                except Exception as e2:
                                    logger.error("Batch skipped turns persistence failed for %s: %s", event_id, e2)
                        batch_halted = True
                        break
                    if await self._is_event_closed(event_id):
                        batch_halted = True
                        break

                batch_ret = True if halt_reinvoke else bool(last_result and not batch_halted)
                if not batch_ret:
                    _clear_recall_pulses(self, event_id)
                return batch_ret

            # Process the final result (single-FC path)
            if function_call:
                if captured_parts and len(function_calls) > 1:
                    sibling_sig = next(
                        (p.get("thought_signature") for p in captured_parts if p.get("thought_signature")),
                        None,
                    )
                    fc_seen = False
                    filtered_single = []
                    for p in captured_parts:
                        if p.get("functionCall"):
                            if not fc_seen:
                                kept = (
                                    {**p, "thought_signature": sibling_sig}
                                    if (sibling_sig and not p.get("thought_signature"))
                                    else p
                                )
                                filtered_single.append(kept)
                                fc_seen = True
                        else:
                            filtered_single.append(p)
                    captured_parts = filtered_single
                # Flush text response before executing tool (mixed text + function call)
                # Suppress if a response was already emitted this cycle (RECALL gate continuation) --
                # unless the upcoming tool is terminal (loop ends), in which case this text IS the
                # final answer and must bypass the guard.
                valid_tool_names = {t["name"] for t in active_tools}
                
                is_terminal = (
                    (
                        function_call.name == "wait_for_user"
                        and (
                            "wait_for_user" in valid_tool_names
                            or _wait_for_user_admissible(gate_ctx)
                        )
                    )
                    or (
                        function_call.name in _CYCLE_ENDING_TOOLS
                        and function_call.name != "wait_for_user"
                        and function_call.name in valid_tool_names
                    )
                    or (
                        "set_phase" in valid_tool_names
                        and _is_close_phase_fc(function_call.name, function_call.args, event)
                    )
                )
                clean_accumulated = sanitize_call_syntax(accumulated_text) or ""
                if clean_accumulated and not response_emitted:
                    if is_terminal:
                        response_turn = ConversationTurn(
                            turn=(await self._next_turn_number(event_id)),
                            actor="brain",
                            action="response",
                            thoughts=clean_accumulated,
                            evidence=grounding_evidence if grounding_evidence else None,
                            response_parts=None,
                        )
                        await self._append_and_broadcast(event_id, response_turn)
                        await self._emit_executive_pulse(event_id, [("tool:brain_response", "tool")])
                        self._last_processed[event_id] = time.time()
                        self._response_emitted_for.add(event_id)
                    else:
                        narration_turn = ConversationTurn(
                            turn=(await self._next_turn_number(event_id)),
                            actor="brain",
                            action="thoughts",
                            thoughts=clean_accumulated,
                        )
                        await self._append_and_broadcast(event_id, narration_turn)

                # SILENT_PARK invalidation: if we just flushed a brain.response above,
                # wait_for_user is now valid ONLY when it survives all other gates in
                # GATE_REGISTRY (excluding SILENT_PARK).
                if (
                    function_call.name == "wait_for_user"
                    and "wait_for_user" not in valid_tool_names
                    and event_id in self._response_emitted_for
                    and _wait_for_user_admissible(gate_ctx)
                ):
                    valid_tool_names.add("wait_for_user")

                if function_call.name not in valid_tool_names:
                    _cancel_reflex_searcher(reflex_searcher)
                    from .tool_gates import diagnose_rejection
                    all_known = {t["name"] for t in BRAIN_TOOL_SCHEMAS}
                    safe_name = repr(function_call.name)
                    if function_call.name not in all_known:
                        rejection_reason = f"[UNKNOWN] {function_call.name} is not a recognized tool."
                    else:
                        rejection_reason = diagnose_rejection(function_call.name, gate_ctx)
                    logger.warning(
                        f"Tool rejection [{safe_name}] for {event_id}: {rejection_reason}"
                    )
                    turn = ConversationTurn(
                        turn=0,
                        actor="brain",
                        action="tool_result",
                        waitingFor=function_call.name,
                        thoughts=rejection_reason,
                        response_parts=captured_parts,
                    )
                    await self._append_and_broadcast(event_id, turn)
                    return True
                logger.info(f"Brain LLM decision for {event_id}: {function_call.name}")

                # Flush remaining thinking buffer for final sentence search
                if reflex_chunker and reflex_searcher:
                    final_window = reflex_chunker.flush()
                    if final_window:
                        reflex_searcher.fire(final_window)

                # Memory reflex gate: check for lesson matches before executing tool.
                # _REFLEX_EXEMPT tools skip the gate WITHOUT arming _reflex_fired_for, so it
                # stays available for the next (non-exempt) tool in the cycle.
                is_exempt = function_call.name in _REFLEX_EXEMPT
                if is_exempt:
                    _cancel_reflex_searcher(reflex_searcher)
                if (
                    reflex_searcher
                    and event_id not in self._reflex_fired_for
                    and not is_exempt
                ):
                    try:
                        lessons = await reflex_searcher.gather(timeout=0.5)
                        if lessons:
                            titles = [l.get("payload", {}).get("title") or l.get("payload", {}).get("topic", "") for l in lessons]
                            self._recall_lessons[event_id] = lessons
                            self._reflex_fired_for.add(event_id)
                            try:
                                await self._broadcast({
                                    "type": "brain_recall_hit",
                                    "event_id": event_id,
                                    "lesson_count": len(lessons),
                                    "titles": titles,
                                    "blocked_tool": function_call.name,
                                })
                            except Exception as be:
                                logger.warning(f"RECALL broadcast failed for {event_id} (non-fatal): {be}")
                            def _score_tag(hit):
                                p = hit.get("payload", {})
                                kind = "L" if "title" in p else "K"
                                return f"{round(hit.get('score', 0), 3)}:{kind}"

                            logger.info(
                                f"Brain RECALL: gate fired for {event_id}, "
                                f"blocked {function_call.name}, {len(lessons)} hits "
                                f"(scores: {[_score_tag(l) for l in lessons]})"
                            )
                            return True  # Re-invoke LLM with RECALL block in SI
                    except Exception as e:
                        logger.warning(f"Memory reflex gate error for {event_id}: {e}")

                self._reasoning_by_event[event_id] = accumulated_thoughts or None
                await self._emit_thinking_pulse(event_id, accumulated_thoughts, last_thinking_pulse_len)
                self._empty_output_retries.pop(event_id, None)
                return await self._execute_function_call(
                    event_id, function_call.name, function_call.args,
                    response_parts=captured_parts,
                    grounding_evidence=grounding_evidence or None,
                )

        finally:
            _cancel_reflex_searcher(reflex_searcher)
        if accumulated_thoughts:
            thoughts_turn = ConversationTurn(
                turn=(await self._next_turn_number(event_id)),
                actor="brain",
                action="thoughts",
                thoughts=accumulated_thoughts,
            )
            await self._append_and_broadcast(event_id, thoughts_turn)
            await self._emit_thinking_pulse(event_id, accumulated_thoughts, last_thinking_pulse_len)
            self._last_processed[event_id] = time.time()

        clean_text = sanitize_call_syntax(accumulated_text)
        if clean_text:  # Text-only response is always terminal -- no tool, loop ends
            self._empty_output_retries.pop(event_id, None)
            self._reasoning_by_event[event_id] = accumulated_thoughts or None
            is_user_park = event.source in ("slack", "chat")
            response_turn = ConversationTurn(
                turn=(await self._next_turn_number(event_id)),
                actor="brain",
                action="response",
                thoughts=clean_text,
                evidence=grounding_evidence if grounding_evidence else None,
                response_parts=captured_parts,
                # waitingFor="user" marks this persisted turn as a wait_for_user-equivalent
                # park so _cleanup_stale_events recognizes it after a restart wipes
                # _waiting_for_user below (see brain.py ~5217).
                waitingFor="user" if is_user_park else None,
            )
            await self._append_and_broadcast(event_id, response_turn)
            await self._emit_executive_pulse(event_id, [("tool:brain_response", "tool")])
            self._last_processed[event_id] = time.time()
            if is_user_park:
                # No idle-timeout backstop: a terminal text-only response leaves the event
                # waiting for the user exactly like wait_for_user does, and that state must
                # never auto-close regardless of duration (see @ai-rules #50).
                self._waiting_for_user[event_id] = time.time()
            self._reasoning_by_event.pop(event_id, None)
            _clear_recall_pulses(self, event_id)
            return False

        if accumulated_text:
            logger.warning(
                f"Brain LLM text on {event_id} produced no valid content after call syntax sanitization (raw length {len(accumulated_text)})"
            )

        self._reasoning_by_event.pop(event_id, None)
        if accumulated_thoughts and not accumulated_text:
            # Thoughts-only turn, nothing was stripped: ordinary terminal turn (pre-VMER-2398
            # behavior). Steering only targets output that scrubbed to empty or never arrived.
            _clear_recall_pulses(self, event_id)
            return False

        retries = self._empty_output_retries.get(event_id, 0)
        if retries < _EMPTY_OUTPUT_MAX_RETRIES:
            self._empty_output_retries[event_id] = retries + 1
            evidence = getattr(event, "event", None) and getattr(event.event, "evidence", None)
            current_domain = sanitize_prompt_text(
                getattr(evidence, "brain_domain", None)
                or getattr(evidence, "domain", None)
                or context_flags.get("event_domain")
                or "unknown",
                max_len=PROMPT_NAME_MAX_LEN,
            ) or "unknown"
            eligible_names = [
                str(t.get("name") if isinstance(t, dict) else getattr(t, "name", t))
                for t in (active_tools or [])
                if t
            ]
            steering_text = (
                f"Empty response detected. Phase: {brain_phase}, Domain: {current_domain}. "
                f"Eligible tools: {', '.join(eligible_names)}."
            )
            steering_turn = ConversationTurn(
                turn=0,
                actor="system",
                action="steering",
                thoughts=steering_text,
            )
            try:
                await self._append_and_broadcast(event_id, steering_turn)
            except Exception as e:
                logger.warning(f"Failed to append empty output steering turn for {event_id}: {e}")
            return True

        logger.warning(f"Brain LLM returned empty response for {event_id} after {retries} retries; stopping loop")
        _clear_recall_pulses(self, event_id)
        if getattr(event, "source", None) in ("slack", "chat"):
            # User park breaks the loop; the user's next message starts a fresh budget.
            self._empty_output_retries.pop(event_id, None)
            self._waiting_for_user[event_id] = time.time()
            try:
                error_turn = ConversationTurn(
                    turn=(await self._next_turn_number(event_id)),
                    actor="brain",
                    action="response",
                    waitingFor="user",
                    thoughts="I encountered an issue generating a response. Please try again or rephrase your request.",
                )
                await self._append_and_broadcast(event_id, error_turn)
            except Exception as e:
                logger.warning(f"Failed to post empty output error response for {event_id}: {e}")
            return False

        # Non-user-facing event. The counter is deliberately NOT reset here: resetting would give
        # every defer wake a fresh set of steering retries and loop forever. It stays at the cap
        # (a wake gets one LLM call, no steering retries) and is bumped past it once the single
        # exhaustion defer has been issued; a wake that is still empty after that records an error
        # turn (same shape as stream-timeout exhaustion) and stops -- no re-defer, no force-close.
        if retries > _EMPTY_OUTPUT_MAX_RETRIES:
            logger.warning(
                f"Brain LLM still empty for {event_id} after post-exhaustion defer; recording error and stopping"
            )
            try:
                error_turn = ConversationTurn(
                    turn=(await self._next_turn_number(event_id)),
                    actor="brain",
                    action="error",
                    thoughts="LLM produced no tool call or valid output after steering retries and a deferred wake",
                )
                await self._append_and_broadcast(event_id, error_turn)
            except Exception as e:
                logger.warning(f"Failed to post empty output error turn for {event_id}: {e}")
            return False

        # Direct dispatch, NOT _defer_event_safely/execute_tool_locked: we already hold the
        # non-reentrant per-event lock (_process_event_inner), so re-acquiring it would deadlock.
        try:
            await self._execute_function_call(
                event_id, "defer_event",
                {"delay_seconds": _EMPTY_OUTPUT_DEFER_SECONDS, "reason": f"{INFRA_DEFER_MARKER} empty_output_retries_exhausted"},
            )
            self._empty_output_retries[event_id] = retries + 1
        except Exception as e:
            logger.warning(f"Failed to defer {event_id} after empty output retries exhausted: {e}")
        return False

    @staticmethod
    def _is_formatting_token(token: str) -> bool:
        """True if ``token`` is only whitespace / markdown rule, table, quote, fence or dot-leader characters."""
        return not token.strip(_FORMATTING_CHARS)

    @staticmethod
    def _detect_repetition_collapse(
        text: str, max_chars: int = _RUNAWAY_DEFAULT_MAX_CHARS,
    ) -> RepetitionCollapse | None:
        """Detect a degenerate streaming loop in accumulated text or thoughts.

        Only text longer than _REPETITION_MIN_CHARS is scanned. Checks, in order:
        1. runaway: len(text) > ``max_chars`` (kind='runaway', token='' -- a length cutoff, not a repetition).
        2. micro: the text ENDS with a 4-37 char token repeated back-to-back >= 8 times.
        3. macro: the text ENDS with a 38-200 char phrase repeated back-to-back (>= 4x if < 80 chars, else >= 3x).
        Repetition must be contiguous at the tail and non-formatting, so bullet/numbered lists, tables, ``---`` rules,
        indented code and similar-but-different log/YAML lines never trigger.
        """
        text_len = len(text)
        if text_len <= _REPETITION_MIN_CHARS:
            return None

        if text_len > max_chars:
            return RepetitionCollapse("runaway", "")

        tail_micro = text[-_MICRO_TAIL_CHARS:]
        for length in range(_MICRO_MIN_TOKEN_LEN, _MICRO_MAX_TOKEN_LEN + 1):
            token = tail_micro[-length:]
            if Brain._is_formatting_token(token):
                continue
            if tail_micro.endswith(token * _MICRO_MIN_REPEATS):
                return RepetitionCollapse("micro", token)

        tail_macro = text[-_MACRO_TAIL_CHARS:]
        for length in range(_MACRO_MIN_PHRASE_LEN, _MACRO_MAX_PHRASE_LEN + 1):
            phrase = tail_macro[-length:]
            if Brain._is_formatting_token(phrase):
                continue
            repeats = _MACRO_MIN_REPEATS_SHORT if length < _MACRO_LONG_PHRASE_LEN else _MACRO_MIN_REPEATS_LONG
            if tail_macro.endswith(phrase * repeats):
                return RepetitionCollapse("macro", phrase)

        return None

    @staticmethod
    def _resolve_runaway_max_chars(phase_max_tokens: int | None = None) -> int:
        """Runaway char ceiling: LLM_STREAM_RUNAWAY_MAX_CHARS if valid, else bounded max(32000, max_output_tokens * 4)."""
        default = _RUNAWAY_DEFAULT_MAX_CHARS
        if phase_max_tokens is not None and not isinstance(phase_max_tokens, bool):
            try:
                parsed = int(phase_max_tokens)
                if parsed > 0:
                    default = min(
                        max(default, parsed * _RUNAWAY_CHARS_PER_TOKEN),
                        _RUNAWAY_MAX_CHARS_ENV_LIMIT,
                    )
            except (TypeError, ValueError, OverflowError):
                pass
        raw = os.getenv(_RUNAWAY_MAX_CHARS_ENV)
        if raw is None or not raw.strip():
            return default
        try:
            val = int(raw.strip())
        except (ValueError, TypeError, OverflowError):
            val = 0
        if not (_REPETITION_MIN_CHARS < val <= _RUNAWAY_MAX_CHARS_ENV_LIMIT):
            logger.warning(
                "Invalid %s=%r (need an integer in (%d, %d]); using %d",
                _RUNAWAY_MAX_CHARS_ENV, raw, _REPETITION_MIN_CHARS, _RUNAWAY_MAX_CHARS_ENV_LIMIT, default,
            )
            return default
        return val

    @staticmethod
    def _truncate_collapsed_thoughts(thoughts: str) -> str:
        """Keep only the head of looping thoughts so they are not replayed into later prompts."""
        if len(thoughts) <= _COLLAPSED_THOUGHTS_KEEP_CHARS:
            return thoughts
        return thoughts[:_COLLAPSED_THOUGHTS_KEEP_CHARS] + "\n[...thoughts truncated: repetition collapse]"

    def _create_reflex_pair(self, event_id: str, event_domain: str = "", event_service: str = ""):
        """Create (SentenceChunker, ReflexSearcher) or (None, None).

        CASUAL events use a raised threshold (0.80) -- casual chat/slack chatter
        produces more false-positive lesson matches at the default 0.60.
        event_service scopes the knowledge-fact half of the reflex search --
        lessons remain unscoped (cross-service behavioral patterns are valid).
        """
        if not self._memory_reflex_enabled or event_id in self._reflex_fired_for:
            return None, None
        try:
            from .brain_reflex import SentenceChunker, ReflexSearcher
            archivist = self.agents.get("_archivist_memory")
            if archivist and hasattr(archivist, "search_lessons"):
                threshold = (
                    0.80 if event_domain.lower() == "casual"
                    else float(os.getenv("BRAIN_REFLEX_THRESHOLD", "0.60"))
                )
                return (
                    SentenceChunker(),
                    ReflexSearcher(
                        archivist, event_id,
                        score_threshold=threshold,
                        max_searches=int(os.getenv("BRAIN_REFLEX_MAX_SEARCHES", "5")),
                        service=event_service or None,
                    ),
                )
        except Exception as e:
            logger.warning(f"Memory reflex init failed for {event_id}: {e}")
        return None, None

    @staticmethod
    def _is_rate_limit(e: Exception) -> bool:
        """Check if exception is specifically a 429 / quota rate-limit error (uses 30s base backoff)."""
        return _is_rate_limit_error(e)

    @staticmethod
    def _is_transient(e: Exception) -> bool:
        """Check if exception is a transient rate-limit, availability, or transport-disconnect error."""
        return _is_transient_error(e)

    @staticmethod
    def _quota_backoff_delay(attempt: int) -> float:
        """Rate-limit retry delay: 30s base, 2**attempt schedule capped at 120s (identical to main)."""
        return _retry_backoff_delay(attempt, 30)

    async def _shed_context_for_quota(
        self,
        *,
        event: EventDocument,
        context_flags: "ContextFlags",
        terminal_prompt: str,
        shed: _QuotaShedState,
        attempt: int,
        only_if_over_budget: bool = False,
        is_burst_error: bool = False,
        graph_recall: str | None = None,
    ) -> int:
        """Shrink ``shed``'s prompt after a quota error. Returns 0 (nothing shrank), 1 or 2.

        Tier 1 (once per call): rebuild with a tight decay distance (older tool output -> reference tags).
        Tier 2: halve the tail budget and tail-compress. Each tier increments its flow counter ONLY when the
        estimated tokens really dropped, and a failing rebuild/compress is logged and treated as "no shrink"
        instead of escaping the caller's except handler. ``only_if_over_budget`` (upstream 429s) skips shedding
        for a prompt already within the tail budget -- a smaller prompt does not cure a generic rate limit.
        ``is_burst_error`` distinguishes single-call burst overruns from non-burst quota waits: non-burst errors
        do not escalate a Tier-1 no-op into Tier 2 when already within ``tail_budget`` and skip Tier-2 halving
        when ``before <= min(_MIN_NON_BURST_TIER2_TOKENS, shed.tail_budget)``.
        """
        event_id = event.id
        before = _cp_estimate_tokens(shed.raw_contents)
        if only_if_over_budget and before <= shed.tail_budget:
            logger.info(
                "Skipping quota shedding for %s: prompt (%d tokens) already within tail budget %d",
                event_id, before, shed.tail_budget,
            )
            return 0

        if not shed.tier1_done:
            shed.tier1_done = True
            logger.warning(
                f"Tier 1 quota shedding triggered for {event_id} on attempt {attempt+1}: "
                f"decaying historical tool turns (decay_distance=2)"
            )
            try:
                rebuilt: list[dict] | None = await self._build_contents(
                    event,
                    context_cache=context_flags,
                    terminal_prompt=terminal_prompt,
                    turn_decay_distance=2,
                    graph_recall=graph_recall,
                )
            except Exception as rebuild_err:
                logger.warning(
                    f"Tier 1 rebuild failed for {event_id}, falling back to compression: "
                    f"{redact_pii(_sanitize_error_text(rebuild_err))}"
                )
                if is_burst_error or before > shed.tail_budget or len(event.conversation) > 4:
                    fallback_budget = max(2000, shed.tail_budget // 2)
                    try:
                        rebuilt, _ = self._compress_contents(
                            shed.raw_contents,
                            max_tokens=fallback_budget,
                            tail_budget=fallback_budget,
                            active_overlay=shed.active_overlay,
                        )
                    except Exception as compress_err:
                        logger.warning(
                            f"Tier 1 fallback compression failed for {event_id}: "
                            f"{redact_pii(_sanitize_error_text(compress_err))}"
                        )
                        rebuilt = None
                else:
                    rebuilt = None
            if rebuilt is not None and _cp_estimate_tokens(rebuilt) < before:
                shed.adopt(rebuilt)
                await _incr_flow_counter_safely(self.blackboard, FLOW_QUOTA_SHED_TIER1_KEY)
                return 1
            elif rebuilt is not None:
                shed.tier1_noop = True
            if not is_burst_error and before <= shed.tail_budget:
                logger.info(
                    "Tier 1 quota shedding was a no-op for %s (%d tokens <= tail budget %d) on non-burst error; "
                    "skipping Tier 2 hard pruning",
                    event_id, before, shed.tail_budget,
                )
                return 0

        effective_floor = min(_MIN_NON_BURST_TIER2_TOKENS, shed.tail_budget)
        if not is_burst_error and (
            before <= effective_floor or (shed.tier1_noop and before <= shed.tail_budget)
        ):
            logger.info(
                "Skipping non-burst Tier 2 quota shedding for %s: prompt (%d tokens) <= floor %d (tier1_noop=%s)",
                event_id, before, effective_floor, shed.tier1_noop,
            )
            return 0

        tail_budget = min(shed.tail_budget // 2, max(2000, int(before * 0.6)))
        logger.warning(
            f"Tier 2 quota shedding triggered for {event_id} on attempt {attempt+1}: "
            f"halving tail budget to {tail_budget}"
        )
        try:
            compressed, _ = self._compress_contents(
                shed.raw_contents,
                max_tokens=tail_budget,
                tail_budget=tail_budget,
                active_overlay=shed.active_overlay,
            )
        except Exception as compress_err:
            logger.warning(
                f"Tier 2 compression failed for {event_id}: "
                f"{redact_pii(_sanitize_error_text(compress_err))}"
            )
            return 0
        if _cp_estimate_tokens(compressed) < before:
            shed.tail_budget = tail_budget
            shed.adopt(compressed)
            await _incr_flow_counter_safely(self.blackboard, FLOW_QUOTA_SHED_TIER2_KEY)
            return 2
        logger.warning(f"Tier 2 compression for {event_id} did not reduce the prompt ({before} tokens)")
        return 0

    @staticmethod
    async def _resolve_grounding_urls(chunks: list[dict]) -> list[dict]:
        """Follow redirect URLs from Vertex AI Search grounding and deduplicate."""
        REDIRECT_PREFIX = "vertexaisearch.cloud.google.com/grounding-api-redirect/"

        async def resolve_one(client: httpx.AsyncClient, chunk: dict) -> dict:
            uri = chunk.get("uri", "")
            if REDIRECT_PREFIX not in uri:
                return chunk
            try:
                resp = await client.head(uri)
                return {**chunk, "uri": str(resp.url)}
            except Exception:
                logger.debug(f"Grounding URL resolve failed for {chunk.get('title', '?')}")
                return {**chunk, "uri": ""}

        async with httpx.AsyncClient(follow_redirects=True, timeout=2.5) as client:
            resolved = await asyncio.gather(*(resolve_one(client, c) for c in chunks))

        seen: set[str] = set()
        deduped: list[dict] = []
        for c in resolved:
            key = c["uri"] or c.get("title", "")
            if key not in seen:
                seen.add(key)
                deduped.append(c)
        return deduped

    @staticmethod
    def _clamp_casual_thinking(thinking_level: str, domain: Any) -> str:
        """Clamp thinking_level down to 'low' for the CASUAL domain (greetings, status check-ins, small talk).

        Conversational events need no deep reasoning; 'low' avoids TTFT prefill spikes and reasoning collapse.
        ``domain`` may be a str or an Enum (case/whitespace-insensitive). Levels already <= low are unchanged.
        """
        raw = getattr(domain, "value", domain)
        if not raw or str(raw).strip().lower() != "casual":
            return thinking_level
        if str(thinking_level).strip().lower() in _THINKING_AT_OR_BELOW_LOW:
            return thinking_level
        return "low"

    def _clamp_model_max_tokens(self, tokens: int) -> int:
        """Clamp resolved phase max_output_tokens to known model-family ceilings so runaway_max_chars stays aligned."""
        model_lower = (getattr(self, "model_name", "") or "").lower()
        if any(pat in model_lower for pat in ("gemini-1.5", "gemini-2.0")):
            return min(tokens, 8192)
        if any(pat in model_lower for pat in ("claude-3-5", "claude-3.5")):
            return min(tokens, 8192)
        if any(pat in model_lower for pat in ("claude-3-7", "claude-3.7")):
            return min(tokens, 64000)
        if any(pat in model_lower for pat in ("claude-3-haiku", "claude-3-opus", "claude-3-sonnet", "claude-3.0")):
            return min(tokens, 4096)
        if any(pat in model_lower for pat in ("opus-4-5", "opus-4.5", "opus-4-6", "opus-4.6")):
            return min(tokens, 64000)
        if any(
            pat in model_lower
            for pat in ("claude-opus-4", "opus-4-0", "opus-4.0", "opus-4-1", "opus-4.1", "opus-4@", "opus-4-20")
        ):
            return min(tokens, 32000)
        if any(pat in model_lower for pat in ("claude-4", "sonnet-4", "haiku-4", "opus-4")):
            return min(tokens, 64000)
        return tokens

    def _resolve_llm_params(self, active_phases: list[str], domain: str | None = None) -> tuple[str, float, int]:
        """Resolve thinking_level + temperature + max_output_tokens from phase metadata.

        Most specific phase wins (lowest priority number).
        Falls back to legacy heuristic if loader unavailable.
        CASUAL domain clamps thinking_level down to 'low' (never raises it) via _clamp_casual_thinking.
        """
        fallback_temp = getattr(self, "temperature", 1.0)
        is_gemini_4 = (
            getattr(self, "provider", "gemini") == "gemini"
            and uses_gemini4_wire_protocol(getattr(self, "model_name", ""))
        )
        if not self._skill_loader:
            fallback_tokens = max(self.max_output_tokens, 65536) if is_gemini_4 else self.max_output_tokens
            fallback_tokens = self._clamp_model_max_tokens(fallback_tokens)
            return self._clamp_casual_thinking("high", domain), fallback_temp, fallback_tokens

        best_priority = float("inf")
        best_thinking = "high"
        best_temp = fallback_temp
        best_tokens = self.max_output_tokens

        for phase_name in active_phases:
            meta = self._skill_loader.get_phase_meta(phase_name)
            if meta and "thinking_level" in meta:
                priority = meta.get("priority", 50)
                if priority < best_priority:
                    best_priority = priority
                    best_thinking = meta["thinking_level"]
                    best_temp = meta.get("temperature", fallback_temp)
                    best_tokens = meta.get("max_output_tokens", self.max_output_tokens)

        best_thinking = self._clamp_casual_thinking(best_thinking, domain)

        if best_temp is None or isinstance(best_temp, bool):
            best_temp = fallback_temp
        else:
            try:
                parsed_temp = float(best_temp)
                best_temp = parsed_temp if math.isfinite(parsed_temp) else fallback_temp
            except (ValueError, TypeError, OverflowError):
                best_temp = fallback_temp

        if best_tokens is None or isinstance(best_tokens, bool):
            best_tokens = self.max_output_tokens
        else:
            try:
                parsed_tokens = int(best_tokens)
                best_tokens = parsed_tokens if parsed_tokens > 0 else self.max_output_tokens
            except (ValueError, TypeError, OverflowError):
                best_tokens = self.max_output_tokens
        best_tokens = max(best_tokens, 8192)
        if is_gemini_4:
            best_tokens = max(best_tokens, 65536)
        best_tokens = self._clamp_model_max_tokens(best_tokens)
        logger.debug(f"LLM params: thinking={best_thinking}, temp={best_temp}, tokens={best_tokens} (priority={best_priority})")
        return best_thinking, best_temp, best_tokens

    def _resolve_terminal_prompt(self, active_phases: list[str], domain: str | None = None) -> str:
        """Resolve terminal prompt from phase metadata. Lowest priority number wins.

        Checks terminal_prompts[domain] first (phase x domain cross),
        falls back to terminal_prompt scalar, then to _TERMINAL_PROMPT_FALLBACK.
        Preserves current behavior when no _phase.yaml declares prompts.
        """
        if not self._skill_loader:
            return _TERMINAL_PROMPT_FALLBACK

        best_priority = float("inf")
        best_prompt = _TERMINAL_PROMPT_FALLBACK

        for phase_name in active_phases:
            meta = self._skill_loader.get_phase_meta(phase_name)
            if not meta:
                continue
            priority = meta.get("priority", 50)
            if priority >= best_priority:
                continue

            prompts_dict = meta.get("terminal_prompts")
            if isinstance(prompts_dict, dict) and domain and domain in prompts_dict:
                best_priority = priority
                best_prompt = prompts_dict[domain]
            elif "terminal_prompt" in meta:
                best_priority = priority
                best_prompt = meta["terminal_prompt"]

        return best_prompt

    @staticmethod
    def _determine_thinking_params_legacy(event: "EventDocument") -> tuple[str, float]:
        """Legacy adaptive thinking -- fallback when progressive skills are disabled.

        Only emits 'high' (analysis) and 'low' (mechanical routing); the value is forwarded to the adapter
        as thinking_level. Which levels a model accepts is model-specific (Gemini accepts low/medium/high on
        the models this Brain targets), and adapters that do not map thinking_level (e.g. ClaudeAdapter)
        ignore it.
        Returns (thinking_level, temperature).
        """
        if not event.conversation or len(event.conversation) <= 1:
            return "high", 0.6

        recent = event.conversation[-3:]
        has_agent_result = any(t.actor not in NON_AGENT_ACTORS for t in recent)
        last_is_user = recent[-1].actor == "user"

        if has_agent_result:
            return "low", 0.3
        if last_is_user:
            return "high", 0.5
        return "low", 0.4

    @staticmethod
    def _normalize_response_parts(raw_parts: list) -> list[dict]:
        """Delegate to context_parts.normalize_response_parts."""
        return _cp_normalize_response_parts(raw_parts)

    # =========================================================================
    # Progressive Skill System -- Context Flags + Phase Matching
    # =========================================================================

    async def _extract_context_flags(
        self, event: EventDocument, *, is_intermediate: bool = False, skip_kg: bool = False,
    ) -> ContextFlags:
        """Extract boolean context flags for phase matching. Lightweight Redis reads.

        Returns flags dict with cached raw data for _build_contents to reuse,
        avoiding double Redis calls for active_events, mermaid, and recent_closed.
        is_intermediate is passed from the caller (single evaluation at L1016)
        to avoid TOCTOU with _active_tasks between await boundaries.
        skip_kg: when True, skip the has_graph_edges KG call -- caller has
        already fired it concurrently and will set the flag after gathering.
        """
        flags: ContextFlags = {
            "turn_count": len(event.conversation),
            "source": event.source,
            "service": event.service,
            "is_waiting": event.id in self._waiting_for_user,
        }

        flags["is_intermediate"] = is_intermediate

        flags["has_agent_result"] = any(
            t.actor not in NON_AGENT_ACTORS for t in event.conversation
        )
        recent = event.conversation[-3:] if event.conversation else []
        flags["last_is_user"] = bool(recent and recent[-1].actor == "user")

        if flags["is_intermediate"]:
            flags["_cached_active_ids"] = []
            flags["has_related"] = False
            flags["_cached_recent_closed"] = []
            flags["has_recent_closed"] = False
            flags["_cached_mermaid"] = ""
            flags["has_graph_edges"] = False
        else:
            active_ids = await self.blackboard.get_active_events()
            flags["_cached_active_ids"] = active_ids
            has_related = False
            for eid in active_ids:
                if eid == event.id:
                    continue
                other = await self.blackboard.get_event(eid)
                if other and other.service == event.service and is_cross_event_visible(event, other):
                    has_related = True
                    break
            flags["has_related"] = has_related

            recent_closed = await self.blackboard.get_recent_closed_for_service(event.service, minutes=15)
            if recent_closed and is_tenancy_enforced():
                recent_closed = [it for it in recent_closed if isinstance((cid := it[0] if isinstance(it, (list, tuple)) and it else None), str) and (cand := await self.blackboard.get_event(cid)) is not None and is_cross_event_visible(event, cand)]
            flags["_cached_recent_closed"], flags["_cached_recent_closed_filtered"], flags["has_recent_closed"] = recent_closed, True, bool(recent_closed)

            flags["_cached_mermaid"] = ""
            flags["has_graph_edges"] = (
                False if skip_kg else await self._check_graph_edges(event.service)
            )

        flags["has_aligner_turns"] = any(
            t.actor == "aligner" for t in event.conversation
        )
        flags["has_slack_participant"] = bool(
            event.slack_thread_ts
            and any(t.actor == "user" and t.source == "slack" for t in event.conversation)
        )
        flags["has_pending_huddle"] = any(
            t.action == "huddle" and t.status.value in ("sent", "delivered")
            for t in event.conversation
        )

        consecutive_defers = 0
        for t in reversed(event.conversation):
            if t.actor == "brain" and t.action == "defer":
                consecutive_defers += 1
            elif t.actor == "brain" and t.action in ("think", "thoughts", "intermediate", "response", "tool_result", "wait"):
                continue
            else:
                break
        flags["is_defer_wakeup"] = consecutive_defers > 0
        flags["consecutive_defers"] = consecutive_defers

        from ..models import EventEvidence
        evidence = event.event.evidence
        if isinstance(evidence, EventEvidence):
            flags["event_domain"] = evidence.brain_domain or evidence.domain
            flags["domain_confidence"] = evidence.domain_confidence
            flags["brain_has_classified"] = evidence.brain_domain is not None
        else:
            flags["event_domain"] = "complicated"
            flags["domain_confidence"] = "default"
            flags["brain_has_classified"] = False

        flags["is_first_human_turn"] = (
            event.source in ("chat", "slack")
            and not any(
                t.actor == "brain" and t.action in ("triage", "response")
                for t in event.conversation
            )
        )
        flags["is_operational_chat"] = (
            event.source in ("chat", "slack")
            and not flags["is_first_human_turn"]
            and flags.get("brain_has_classified", False)
            and flags.get("event_domain") != "casual"
        )
        flags["has_dispatch_backpressure"] = compute_dispatch_backpressure(
            event.conversation,
            len(flags.get("_cached_active_ids", [])),
            _safe_int_env("DARWIN_DISPATCH_BACKPRESSURE_THRESHOLD", 10),
        )
        return flags

    def _match_phases(self, event: EventDocument, ctx: dict) -> list[str]:
        """Determine active skill phases: system overrides, plumbing, Brain-declared."""
        active = ["always", "source"]
        if ctx["has_related"] or ctx["has_graph_edges"] or ctx["has_recent_closed"]:
            active.append("context")
        if ctx.get("has_slack_participant", False):
            active.append("multi-user")

        # System state overrides -- NOT Brain decisions, preempt Brain phase
        if ctx.get("is_intermediate", False):
            active.append("intermediate")
            if ctx.get("has_pending_huddle", False):
                active.append("coordination")
            return active

        if ctx.get("is_waiting", False):
            active.append("waiting")
            return active

        # Normal processing: Brain-declared phase (aliases resolve legacy names)
        brain_phase = _resolve_phase(event.brain_phase)

        # In-flight migration: events without brain_phase that have agent results
        # get verify-equivalent skills until the Brain calls set_phase (one-release bridge)
        if event.brain_phase is None and ctx.get("has_agent_result", False):
            logger.info(f"In-flight migration bridge: {event.id} has brain_phase=None with agent result, loading verify skills")
            for folder in BRAIN_PHASE_SKILLS.get("verify", []):
                if folder not in active:
                    active.append(folder)
        else:
            for folder in BRAIN_PHASE_SKILLS.get(brain_phase, []):
                if folder not in active:
                    active.append(folder)

        # Domain-gated control loop (after phase skills, before huddle)
        event_domain = ctx.get("event_domain")
        if event_domain:
            for folder in BRAIN_DOMAIN_SKILLS.get(event_domain, []):
                if folder not in active:
                    active.append(folder)

        if ctx.get("has_pending_huddle", False):
            active.append("coordination")

        return active

    async def _build_system_prompt(
        self, event: EventDocument, active_phases: list[str],
        context_flags: dict | None = None,
        graph_recall: str | None | object = _UNSET,
    ) -> str:
        """Assemble and cache the immutable Global Core system prompt.

        Contains only always/ + promoted GLOBAL_CORE_EXTRA_PATHS (plus transitive requires:),
        keyed on (_skills_version, _skill_loader._corpus) so every event/phase/domain/turn
        shares a 100% byte-identical system_instruction for Vertex implicit context caching.
        """
        loader = getattr(self, "_skill_loader", None)
        if not loader or not loader.available_phases():
            raise RuntimeError(
                "BrainSkillLoader has no available phases. Ensure brain_skills/ directory exists "
                "with at least the always/ phase folder."
            )

        version = getattr(self, "_skills_version", None)
        corpus = getattr(loader, "_corpus", None)
        cached = getattr(self, "_cached_global_core_si", None)
        if (
            isinstance(cached, tuple)
            and len(cached) >= 4
            and cached[0] == version
            and cached[1] is corpus
        ):
            return cached[2]

        prompt = build_global_core_si(loader)
        from .prefix_builder import sha8_text
        si_sha8 = sha8_text(prompt)
        try:
            self._cached_global_core_si = (version, corpus, prompt, si_sha8)
        except AttributeError:
            pass

        total_tokens = len(prompt) // 4
        logger.info("Brain Global Core SI built (%d tokens, version=%s)", total_tokens, version or "fs")
        return prompt

    def _format_recall_block(self, event: "EventDocument") -> str | None:
        """Format the RECALL system-instruction block from stored reflex lessons.

        Reads from _recall_lessons (populated by the reflex gate on previous cycle).
        Overwrite semantics: latest reflex hit replaces prior content.
        Persists across defer-wake (warm SI context). Cleared only in _close_and_broadcast.
        """
        lessons = self._recall_lessons.get(event.id)
        if not lessons:
            return None
        
        _buffer_recall_pulses(self, event.id, _recall_hits_to_pulses(lessons))

        lines = ["## RECALL", "Relevant patterns and facts from memory:"]
        for lesson in lessons:
            p = lesson.get("payload", {})
            if "title" in p:
                title = sanitize_untrusted_line(_strip_tool_names(str(p.get("title", "untitled"))), max_len=200, redact=True)
                pattern = sanitize_untrusted_line(_strip_tool_names(str(p.get("pattern", ""))), max_len=600, redact=True)
                lines.append(f"- {title}: {pattern}")
            elif "topic" in p:
                scope = sanitize_untrusted_line(p.get("scope", ""), max_len=120, redact=True)
                fact = sanitize_untrusted_line(p.get("fact", ""), max_len=600, redact=True)
                topic = sanitize_untrusted_line(p.get("topic", "unknown"), max_len=200, redact=True)
                label = f"[Fact] {topic}"
                lines.append(f"- {label} ({scope}): {fact}" if scope else f"- {label}: {fact}")

        logger.debug(f"Brain RECALL: {len(lessons)} lessons in SI for {event.id}")
        return "\n".join(lines)

    async def _warmup_embedding(self) -> None:
        """Fire-and-forget: warm the Vertex AI embedding serving slot."""
        try:
            archivist = self.agents.get("_archivist_memory")
            if archivist and hasattr(archivist, "search_lessons"):
                await archivist.search_lessons("warmup", limit=1)
                logger.debug("Brain lessons: embedding model warmed up")
        except Exception:
            pass

    @staticmethod
    def _build_event_state_header(
        event: EventDocument, context_flags: dict | None = None,
    ) -> str:
        """Live event state compass -- injected at the top of the system prompt.

        Two-line header recomputed every LLM call:
        Line 1: Current state (domain, severity, phase, turn count, wall clock).
        Line 2: Evidence delta since last classification.
        """
        from ..models import EventEvidence

        now = datetime.now(timezone.utc)
        now_str = now.strftime("%H:%M UTC")
        turn_count = len(event.conversation)
        phase = _resolve_phase(event.brain_phase)

        evidence = event.event.evidence if event.event else None
        if isinstance(evidence, EventEvidence):
            domain = evidence.brain_domain or evidence.domain
            classified = evidence.brain_domain is not None
            severity = evidence.brain_severity or evidence.severity
        else:
            domain = "disorder"
            classified = False
            severity = "info"

        line1 = (
            f"## Event State\n"
            f"Cynefin: {domain.upper()} | Severity: {severity} "
            f"| Phase: {phase} | Turn: {turn_count} | Time: {now_str}"
        )

        if not classified:
            line2 = "Unclassified — call classify_event before routing."
        else:
            last_classify_idx = None
            for i in range(len(event.conversation) - 1, -1, -1):
                t = event.conversation[i]
                if t.actor == "brain" and t.action == "triage":
                    last_classify_idx = i
                    break

            tail = event.conversation[last_classify_idx + 1:] if last_classify_idx is not None else event.conversation
            has_agent_return = any(
                t.actor not in ("brain", "aligner", "headhunter") and t.action in ("plan", "execute")
                for t in tail
            )
            has_user_message = any(
                t.actor == "user" and t.action == "message"
                for t in tail
            )
            challenge = has_agent_return or has_user_message

            if last_classify_idx is None:
                line2 = "Classified (source-assessed)."
            else:
                turns_since = turn_count - (last_classify_idx + 1)
                line2 = f"Last classified: turn {last_classify_idx + 1} ({turns_since} turns ago)."

            if challenge:
                line2 += " Any new evidence to reclassify?"

        return f"{line1}\n{line2}"

    async def _check_graph_edges(self, service: str) -> bool:
        """Check if the service has knowledge graph data. Fail-open: returns False."""
        if not service or service.lower() in ("general", "system"):
            return False
        archivist = self.agents.get("_archivist_memory")
        kg_store = archivist.kg_store if archivist is not None else None
        if not kg_store:
            return False
        try:
            return await asyncio.wait_for(
                kg_store.has_entity("Service", f"service:{service}"),
                timeout=2.0,
            )
        except Exception:
            logger.debug("_check_graph_edges failed for service=%s (fail-open)", service)
            return False

    def _schedule_graph_enrichment(self, event: EventDocument) -> None:
        """Fire-and-forget self._enrich_graph_from_agent, keeping a strong task
        reference (self._graph_enrich_tasks) so the event loop's weak reference
        can't let it get garbage-collected mid-execution -- matches the
        asyncio.create_task convention used at every other fire-and-forget site
        in this file (archivist.py, headhunter.py, routes/queue.py)."""
        t = asyncio.create_task(self._enrich_graph_from_agent(event))
        self._graph_enrich_tasks.add(t)
        t.add_done_callback(self._graph_enrich_tasks.discard)

    async def _enrich_graph_from_agent(self, event: EventDocument) -> None:
        """Extract entities from latest agent result and write to KG. Fire-and-forget."""
        try:
            archivist = self.agents.get("_archivist_memory")
            kg_store = archivist.kg_store if archivist is not None else None
            if not kg_store:
                return

            last_agent = next(
                (t for t in reversed(event.conversation)
                 if t.actor not in NON_AGENT_ACTORS),
                None,
            )
            if not last_agent:
                return

            # Idempotency guard: don't re-extract for the same turn. Only committed
            # once extraction+upsert below succeed -- a transient failure (timeout,
            # Postgres blip) must NOT permanently mark the turn as done, or it would
            # be silently and irrecoverably skipped with no retry.
            turn_idx = next(
                i for i in range(len(event.conversation) - 1, -1, -1)
                if event.conversation[i] is last_agent
            )
            enrichment_key = (event.id, turn_idx)
            if enrichment_key in self._enriched_turns:
                return

            agent_text = last_agent.result or last_agent.thoughts or ""
            if len(agent_text) < 50:
                return

            service = event.service if event.service not in ("general", "system") else None
            if not service:
                return

            from ..models import EventEvidence
            evidence = event.event.evidence if event.event else None
            domain = (evidence.brain_domain or evidence.domain) if isinstance(evidence, EventEvidence) else "unknown"

            summary = {
                "event_id": event.id,
                "service": service,
                "symptom": agent_text[:500],
                "root_cause": "",
                "fix_action": "",
                "domain": domain,
                "outcome": "in_progress",
            }

            from .entity_extractor import extract_entities
            entities = await asyncio.wait_for(
                extract_entities(summary, service, event_id=event.id),
                timeout=15.0,
            )
            if entities.entities:
                await asyncio.wait_for(
                    kg_store.upsert_entities(entities.entities, entities.relationships),
                    timeout=10.0,
                )
                logger.info(
                    "Graph enrichment: wrote %d entities from agent result for %s",
                    len(entities.entities), event.id,
                )
            self._enriched_turns.add(enrichment_key)
        except Exception as e:
            logger.warning("Graph enrichment failed for %s (non-fatal): %s", event.id, e)

    async def _get_graph_recall(self, event: EventDocument) -> str | None:
        """Query the knowledge graph for service context and return SI fence block.

        Fail-open: returns None on any error, empty graph, or missing kg_store.
        Caller falls back to Qdrant vector search when this returns None.
        """
        service = event.service
        if not service or service.lower() in ("general", "system"):
            return None

        archivist = (getattr(self, "agents", None) or {}).get("_archivist_memory")
        kg_store = archivist.kg_store if archivist is not None else None
        if not kg_store:
            return None

        try:
            from ..models import EventEvidence
            evidence = event.event.evidence if event.event else None
            domain = (evidence.brain_domain or evidence.domain) if isinstance(evidence, EventEvidence) else ""

            from .graph_recall import _GRAPH_RECALL_TIMEOUT, _clean_neuron_id, get_graph_context
            recalled: list[tuple[str, str]] = []
            context = await get_graph_context(
                kg_store,
                service=service,
                event_source=event.source,
                domain=domain,
                recalled_out=recalled,
            )
            if context is not None and recalled:
                from ..memory.pulse import Pulse
                
                final_pulses = []
                tenancy = is_tenancy_enforced()
                
                visible_cands = {}
                if tenancy:
                    ref_eids = {nid.removeprefix("event:") if ntype == "event" else nid.removeprefix("fix:").split(":", 1)[0] for nid, ntype in recalled if ntype in ("event", "fix")}
                    if ref_eids:
                        ref_eids_list = list(ref_eids)
                        bb = getattr(self, "blackboard", None)
                        try:
                            cands = await asyncio.wait_for(
                                asyncio.gather(*(_safe_bb_call(bb, "get_event", rid) for rid in ref_eids_list), return_exceptions=True),
                                timeout=_GRAPH_RECALL_TIMEOUT,
                            )
                        except asyncio.TimeoutError:
                            cands = [None] * len(ref_eids_list)
                            
                        for rid, cand in zip(ref_eids_list, cands):
                            if isinstance(cand, BaseException) or cand is None:
                                visible_cands[rid] = False
                            elif not is_cross_event_visible(event, cand, iam_enabled=True):
                                visible_cands[rid] = False
                            else:
                                visible_cands[rid] = True

                for nid, ntype in recalled:
                    if tenancy and ntype in ("event", "fix"):
                        ref_eid = nid.removeprefix("event:") if ntype == "event" else nid.removeprefix("fix:").split(":", 1)[0]
                        if not visible_cands.get(ref_eid, False):
                            continue
                    
                    cleaned = _clean_neuron_id(nid, ntype)
                    if cleaned:
                        final_pulses.append(Pulse(cleaned, ntype, 1.0, injected=True))

                _buffer_recall_pulses(self, event.id, final_pulses)
            return context
        except Exception as e:
            logger.warning("Graph recall failed for %s (non-fatal): %s", event.id, e)
            return None

    async def _post_agent_recall(self, event: EventDocument) -> str | None:
        """Search deep memory using agent findings and inject matching patterns into SI.

        Mirrors the RECALL gate pattern: only institutional memory reaches the SI.
        The agent recommendation stays in conversation turns at natural weight.
        If no memory matches (or archivist unavailable), returns None — no SI injection.

        QE gate is the one exception: it's a process gate (not a recommendation)
        and always injects when developer completed implement mode.
        """
        last_agent_turn = next(
            (t for t in reversed(event.conversation)
             if t.actor not in NON_AGENT_ACTORS),
            None,
        )
        if not last_agent_turn:
            return None

        agent_idx = event.conversation.index(last_agent_turn)
        has_defer_after = any(
            t.actor == "brain" and t.action == "defer"
            for t in event.conversation[agent_idx + 1:]
        )
        if has_defer_after:
            return None

        last_route = next(
            (t for t in reversed(event.conversation)
             if t.actor == "brain" and t.action == "route" and t.taskForAgent),
            None,
        )
        was_implement = (
            last_route and last_route.taskForAgent
            and last_route.taskForAgent.get("mode") == "implement"
            and last_agent_turn.actor == "developer"
        )
        qe_gate = (
            "\n\n## QE VERIFICATION GATE\n"
            "The Developer completed work in implement mode. "
            "Dispatch QE (mode: test) to verify before any PR, merge, or close action."
        ) if was_implement else ""

        query_text = ""
        if last_agent_turn.taskForAgent:
            query_text = last_agent_turn.taskForAgent.get("assessment", "")
            if not query_text:
                query_text = last_agent_turn.taskForAgent.get("reasoning", "")
        if not query_text:
            query_text = Brain._extract_recommendation(
                last_agent_turn.result or last_agent_turn.thoughts or ""
            ) or ""

        query_text = query_text[:2000]
        if not query_text.strip():
            return qe_gate or None

        if not _ACTION_PATTERN.search(query_text):
            logger.debug(f"Post-agent recall: no action language in assessment for {event.id}, skipping memory search")
            return qe_gate or None

        archivist = (getattr(self, "agents", None) or {}).get("_archivist_memory")
        if not archivist or not hasattr(archivist, "search_lessons"):
            logger.debug(f"Post-agent recall: no archivist for {event.id}")
            return qe_gate or None

        try:
            lessons, knowledge = await asyncio.gather(
                archivist.search_lessons(query_text, limit=3),
                archivist.search_knowledge(
                    query_text, limit=3,
                    service_filter=event.service if event.service not in ("general", "system") else None,
                ),
                return_exceptions=True,
            )
            if isinstance(lessons, BaseException):
                logger.warning(f"Post-agent recall lesson search failed for {event.id}: {lessons}")
                lessons = []
            if isinstance(knowledge, BaseException):
                logger.warning(f"Post-agent recall knowledge search failed for {event.id}: {knowledge}")
                knowledge = []
        except Exception as e:
            logger.warning(f"Post-agent recall search failed for {event.id}: {e}")
            return qe_gate or None

        hits = list(lessons) + list(knowledge)
        if not hits:
            logger.debug(f"Post-agent recall: no memory matches for {event.id}")
            return qe_gate or None
        
        _buffer_recall_pulses(self, event.id, _recall_hits_to_pulses(hits))

        lines = [
            "## POST-AGENT RECALL",
            "Relevant patterns from memory (triggered by agent findings):",
        ]
        for hit in hits:
            p = hit.get("payload", {})
            if "title" in p:
                title = sanitize_untrusted_line(_strip_tool_names(str(p.get("title", "untitled"))), max_len=200, redact=True)
                pattern = sanitize_untrusted_line(_strip_tool_names(str(p.get("pattern", ""))), max_len=600, redact=True)
                lines.append(f"- {title}: {pattern}")
            elif "topic" in p:
                scope = sanitize_untrusted_line(p.get("scope", ""), max_len=120, redact=True)
                fact = sanitize_untrusted_line(p.get("fact", ""), max_len=600, redact=True)
                topic = sanitize_untrusted_line(p.get("topic", "unknown"), max_len=200, redact=True)
                label = f"[Fact] {topic}"
                lines.append(f"- {label} ({scope}): {fact}" if scope else f"- {label}: {fact}")

        logger.info(
            f"Post-agent recall: {len(hits)} memory hits injected into SI for {event.id} "
            f"(agent: {last_agent_turn.actor}, turn {agent_idx + 1})"
        )
        return "\n".join(lines) + qe_gate

    @staticmethod
    def _extract_recommendation(text: str) -> str | None:
        """Extract recommendation section from agent result text.

        Heuristics (no LLM call):
        1. Look for ## Recommendation, ### Next Step, **Recommendation** headers
        2. If no header, take the last paragraph

        No length cap here: `text` is the agent's result turn, already bounded
        at write time by `self._agent_result_max` (Goal 1, truncation-search-destroy).
        Slicing an already-bounded field again downstream is redundant truncation.
        """
        patterns = [
            r"(?:^|\n)##?\s*(?:Recommendation|Next Step|Suggested Action)s?\s*\n(.*?)(?=\n##?\s|\Z)",
            r"\*\*(?:Recommendation|Next Step)\*\*:?\s*(.*?)(?=\n\n|\Z)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
            if match:
                return match.group(1).strip()

        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        if paragraphs:
            return paragraphs[-1]

        return None

    @staticmethod
    def _build_operational_briefing(event: EventDocument) -> str:
        """Deterministic Operational Briefing for Message 0 context compaction (0 LLM calls)."""
        from .llm.prompt import build_operational_briefing
        return build_operational_briefing(event)

    async def _build_contents(
        self,
        event: EventDocument,
        context_cache: ContextFlags | None = None,
        terminal_prompt: str = _TERMINAL_PROMPT_FALLBACK,
        turn_decay_distance: int = DEFAULT_TURN_DECAY_DISTANCE,
        graph_recall: str | None = None,
    ) -> list[dict]:
        """Build append-only structured Gemini-format contents array from Redis conversation.

        First message = creation-immutable frozen Turn-0 anchor (Redis write-once SSOT + L1 LRU).
        Subsequent messages alternate user/model with post-FR turn-anchored <skill_overlay> parts.
        Final message = dedicated volatile fenced <event_state>...</event_state> + terminal_prompt.
        """
        extract_model_parts_fn = getattr(self, "_extract_model_parts", Brain._extract_model_parts)
        build_fr_fn = getattr(self, "_build_function_response", Brain._build_function_response)
        turn_to_parts_fn = getattr(self, "_turn_to_parts", Brain._turn_to_parts)
        close_fc_fn = getattr(self, "_close_unanswered_fc", Brain._close_unanswered_fc)
        compress_fn = getattr(self, "_compress_contents", Brain._compress_contents)
        loader = getattr(self, "_skill_loader", None)

        if context_cache is not None and context_cache.get("_cached_anchor") and isinstance(context_cache["_cached_anchor"], _FrozenAnchor):
            anchor = context_cache["_cached_anchor"]
        elif context_cache is not None and "_cached_header" in context_cache:
            anchor = _FrozenAnchor(text=context_cache["_cached_header"])
        else:
            anchor = await _resolve_frozen_anchor(self, event, graph_recall=graph_recall)
            if context_cache is not None:
                context_cache["_cached_anchor"] = anchor
                context_cache["_cached_header"] = anchor.text

        contents: list[dict] = [{"role": "user", "parts": [{"text": anchor.text}]}]
        seen_domains: set[str] = set(anchor.initial_domains)
        seen_phases: set[str] = set(anchor.initial_phases)
        anchored_paths: set[str] = set(_get_global_core_paths(loader)) | set(anchor.initial_paths)

        conv = event.conversation or []
        cutoff = 0
        if conv:
            header_separated = False
            # A recalled payload is exactly what the model asked to see again: decaying it would send it
            # straight back to recall_pruned_turns (ping-pong). Quota shedding (tight decay distance) overrides.
            exempt_recall_from_decay = turn_decay_distance >= DEFAULT_TURN_DECAY_DISTANCE
            cutoff = decay_cutoff_index(len(conv), turn_decay_distance)
            _fc_emitted_for_turn: set[int] = set()
            _last_emitted_idx: int | None = None
            _skip_set: set[int] = set()

            for idx, turn in enumerate(conv):
                if idx in _skip_set:
                    continue

                decay = idx < cutoff and not (
                    exempt_recall_from_decay and turn.waitingFor == "recall_pruned_turns"
                )
                turn_idx = getattr(turn, "turn", idx)

                role = "model" if turn.actor == "brain" else "user"
                if turn.actor == "brain" and turn.action == "tool_result":
                    role = "user"
                single_fc_part: dict | None = None

                # -- FC/FR-aware replay for tool_result turns (v2 path) --
                # Batch-marked turns of ANY action type also enter this path (C1 fix)
                if (
                    _THOUGHT_SIG_V2
                    and turn.actor == "brain"
                    and (
                        turn.action in ("tool_result", "route", "phase", "respond_jarvis", "notify")
                        or turn.batch_size
                        or turn.batch_index
                        or (turn.action not in ("response", "thoughts", "intermediate") and turn.waitingFor)
                    )
                    and turn.response_parts
                    and any(p.get("functionCall") for p in turn.response_parts)
                ):
                    fc_names_in_parts = {
                        p["functionCall"].get("name")
                        for p in turn.response_parts
                        if p.get("functionCall")
                    }
                    is_grounding_excluded = (
                        "google_web_search" in fc_names_in_parts
                        or (
                            turn.waitingFor
                            and fc_names_in_parts
                            and turn.waitingFor not in fc_names_in_parts
                            and not turn.batch_size
                        )
                    )

                    if not is_grounding_excluded:
                        # -- Batch replay path: 1 model Content + 1 user Content --
                        if turn.batch_size and turn.batch_size > 1:
                            fc_parts = extract_model_parts_fn(turn.response_parts)
                            if fc_parts:
                                batch_fc_parts = [
                                    p for p in turn.response_parts if p.get("functionCall")
                                ][:turn.batch_size]
                                batch_fc_names = [
                                    p["functionCall"]["name"] for p in batch_fc_parts
                                ]

                                preceding_emitted = (
                                    _last_emitted_idx is not None
                                    and _last_emitted_idx in _fc_emitted_for_turn
                                    and bool(contents)
                                    and contents[-1]["role"] == "model"
                                )
                                if not preceding_emitted:
                                    close_fc_fn(
                                        contents, event, _last_emitted_idx,
                                        context_label="Intermediate FC safety net",
                                    )
                                    if contents and contents[-1]["role"] == "model":
                                        contents[-1]["parts"].extend(fc_parts)
                                    else:
                                        contents.append({"role": "model", "parts": list(fc_parts)})
                                _fc_emitted_for_turn.add(idx)

                                fc0_name = batch_fc_names[0] if batch_fc_names else None
                                all_frs = [_cp_build_single_fr(turn, fc0_name, decay_evidence=decay, turn_index=turn_idx)]
                                batch_turn_fc_pairs: list[tuple[Any, dict | None]] = [
                                    (turn, batch_fc_parts[0] if batch_fc_parts else None)
                                ]

                                for bi in range(1, turn.batch_size):
                                    found = False
                                    for scan_idx in range(idx + 1, len(conv)):
                                        scan_turn = conv[scan_idx]
                                        if (
                                            scan_turn.batch_index == bi
                                            and scan_turn.actor == "brain"
                                        ):
                                            fc_name_for_bi = (
                                                batch_fc_names[bi]
                                                if bi < len(batch_fc_names)
                                                else None
                                            )
                                            scan_decay = scan_idx < cutoff and not (
                                                exempt_recall_from_decay
                                                and scan_turn.waitingFor == "recall_pruned_turns"
                                            )
                                            scan_turn_idx = getattr(scan_turn, "turn", scan_idx)
                                            all_frs.append(
                                                _cp_build_single_fr(
                                                    scan_turn, fc_name_for_bi,
                                                    decay_evidence=scan_decay,
                                                    turn_index=scan_turn_idx,
                                                )
                                            )
                                            batch_turn_fc_pairs.append(
                                                (scan_turn, batch_fc_parts[bi] if bi < len(batch_fc_parts) else None)
                                            )
                                            _skip_set.add(scan_idx)
                                            found = True
                                            break
                                    if not found:
                                        pad_name = (
                                            batch_fc_names[bi]
                                            if bi < len(batch_fc_names)
                                            else "unknown_tool"
                                        )
                                        if pad_name in _NON_IDEMPOTENT_TOOLS:
                                            pad_result = (
                                                "unknown -- the process may have crashed after this "
                                                "call's side effect already ran (e.g. an agent may "
                                                "already be dispatched, or the event may already be "
                                                "deferred). Do NOT blindly re-issue this exact call; "
                                                "check current event state first."
                                            )
                                        else:
                                            pad_result = "execution interrupted"
                                        all_frs.append({
                                            "functionResponse": {
                                                "name": pad_name,
                                                "response": {"result": pad_result},
                                            }
                                        })

                                # Emit ONE user Content with all FRs, then post-FR <skill_overlay> BEFORE continue.
                                if contents and contents[-1]["role"] == "user":
                                    contents[-1]["parts"].extend(all_frs)
                                else:
                                    contents.append({"role": "user", "parts": all_frs})

                                batch_overlay = _collect_turn_overlay_part(
                                    loader, batch_turn_fc_pairs, seen_domains, seen_phases, anchored_paths,
                                )
                                if batch_overlay is not None:
                                    contents[-1]["parts"].append(batch_overlay)

                                _last_emitted_idx = idx
                                continue

                        fc_parts = extract_model_parts_fn(turn.response_parts)
                        if fc_parts:
                            single_fc_part = next(
                                (p for p in turn.response_parts if p.get("functionCall")),
                                None,
                            )
                            preceding_emitted = (
                                _last_emitted_idx is not None
                                and _last_emitted_idx in _fc_emitted_for_turn
                                and bool(contents)
                                and contents[-1]["role"] == "model"
                            )

                            if not preceding_emitted:
                                close_fc_fn(
                                    contents, event, _last_emitted_idx,
                                    context_label="Intermediate FC safety net",
                                )
                                if contents and contents[-1]["role"] == "model":
                                    contents[-1]["parts"].extend(fc_parts)
                                else:
                                    contents.append({"role": "model", "parts": list(fc_parts)})
                            _fc_emitted_for_turn.add(idx)

                            parts = build_fr_fn(
                                turn, "", decay_evidence=decay, turn_index=turn_idx
                            )
                            role = "user"
                        else:
                            parts = turn_to_parts_fn(turn, decay_evidence=decay, turn_index=turn_idx)
                            if not parts:
                                continue
                    else:
                        parts = turn_to_parts_fn(turn, decay_evidence=decay, turn_index=turn_idx)
                        if not parts:
                            continue
                else:
                    parts = turn_to_parts_fn(turn, decay_evidence=decay, turn_index=turn_idx)
                    if not parts:
                        continue

                curr_has_fr = any(p.get("functionResponse") for p in parts)
                if not curr_has_fr:
                    close_fc_fn(
                        contents, event, _last_emitted_idx,
                        context_label="Intermediate FC safety net",
                    )

                # Merge same-role neighbours, except never append a follow-up user turn onto a
                # user message anchored with a trailing <skill_overlay> (preserves append-only prefix).
                prev_ends_overlay = bool(
                    contents
                    and contents[-1]["role"] == "user"
                    and contents[-1].get("parts")
                    and _is_skill_overlay_part(contents[-1]["parts"][-1])
                )
                if contents and contents[-1]["role"] == role and not (role == "user" and prev_ends_overlay):
                    if not header_separated and len(contents) == 1:
                        contents[0]["parts"].append({"text": "\n\n--- CONVERSATION ---\n\n"})
                        header_separated = True
                    contents[-1]["parts"].extend(parts)
                else:
                    contents.append({"role": role, "parts": parts})

                # Post-FR turn-anchored <skill_overlay> (single-FC path; NEVER between FC and FR).
                if turn.actor == "brain" and (curr_has_fr or not _THOUGHT_SIG_V2):
                    single_overlay = _collect_turn_overlay_part(
                        loader, [(turn, single_fc_part)], seen_domains, seen_phases, anchored_paths,
                    )
                    if single_overlay is not None:
                        if contents and contents[-1]["role"] == "model":
                            close_fc_fn(
                                contents, event, idx,
                                context_label="Intermediate FC safety net",
                            )
                        if contents[-1]["role"] == "user":
                            contents[-1]["parts"].append(single_overlay)
                        else:
                            contents.append({"role": "user", "parts": [single_overlay]})

                if (
                    turn.actor == "brain"
                    and turn.action != "tool_result"
                    and turn.response_parts
                    and any(p.get("functionCall") for p in turn.response_parts)
                ):
                    _fc_emitted_for_turn.add(idx)

                _last_emitted_idx = idx

            close_fc_fn(
                contents, event, _last_emitted_idx,
                context_label="Trailing FC safety net",
            )

        # Dedicated final volatile <event_state> message (unified Turn 0 & Turn 1+; never merged into history).
        event_state_text = await _build_event_state_tail_block(
            self, event, context_cache=context_cache, contents=contents,
        )
        tail_text = f"{event_state_text}\n{terminal_prompt}" if terminal_prompt else event_state_text
        contents.append({"role": "user", "parts": [{"text": tail_text}]})

        raw_tokens = _cp_estimate_tokens(contents)
        active_overlay = _build_active_overlay(self, event, context_cache)
        compressed, newly_pruned = compress_fn(contents, active_overlay=active_overlay)
        prompt_tokens = _cp_estimate_tokens(compressed)

        decayed_turns_count = 0
        for msg in compressed:
            for part in msg.get("parts", []):
                t = str(part.get("text") or "")
                if "<blackboard_evidence_reference" in t:
                    decayed_turns_count += t.count("<blackboard_evidence_reference")
                fr = part.get("functionResponse")
                if isinstance(fr, dict):
                    res = fr.get("response")
                    if isinstance(res, dict):
                        res_str = str(res.get("result") or "")
                        if "<blackboard_evidence_reference" in res_str:
                            decayed_turns_count += res_str.count("<blackboard_evidence_reference")

        pruned_turns_count = newly_pruned
        if context_cache is not None:
            context_cache["_decay_cutoff"] = cutoff
            context_cache["_pruned_turns_count"] = pruned_turns_count
            context_cache["_newly_pruned"] = newly_pruned

        brain_logger = logging.getLogger("darwin.brain")
        brain_logger.debug(
            "build_contents: raw_tokens=%d, prompt_tokens=%d, decayed_turns_count=%d, pruned_turns_count=%d",
            raw_tokens, prompt_tokens, decayed_turns_count, pruned_turns_count,
        )
        return compressed

    @staticmethod
    def _turn_to_parts(
        turn: ConversationTurn,
        decay_evidence: bool = False,
        turn_index: int = 0,
    ) -> list[dict]:
        """Delegate to context_parts.turn_to_parts."""
        return _cp_turn_to_parts(turn, decay_evidence=decay_evidence, turn_index=turn_index)

    _close_unanswered_fc = staticmethod(_close_unanswered_fc)

    # =========================================================================
    # FC/FR Replay Helpers (thought_signature v2)
    # =========================================================================

    @staticmethod
    def _extract_model_parts(response_parts: list[dict] | None) -> list[dict]:
        """Delegate to context_parts.extract_model_parts."""
        return _cp_extract_model_parts(response_parts)

    @staticmethod
    def _build_function_response(
        turn: "ConversationTurn",
        skill_prefix: str = "",
        decay_evidence: bool = False,
        turn_index: int = 0,
    ) -> list[dict]:
        """Delegate to context_parts.build_function_response."""
        return _cp_build_function_response(
            turn, skill_prefix=skill_prefix, decay_evidence=decay_evidence, turn_index=turn_index
        )

    # =========================================================================
    # Conversation Compression (progressive, no LLM call)
    # =========================================================================

    @staticmethod
    def _estimate_msg_tokens(msg: dict) -> int:
        """Delegate to context_parts.estimate_msg_tokens."""
        return _cp_estimate_msg_tokens(msg)

    @classmethod
    def _estimate_tokens(cls, contents: list[dict]) -> int:
        """Delegate to context_parts.estimate_tokens."""
        return _cp_estimate_tokens(contents)

    @classmethod
    def _compress_contents(
        cls,
        contents: list[dict],
        max_tokens: int | None = None,
        tail_budget: int | None = None,
        active_overlay: str | None = None,
    ) -> tuple[list[dict], int]:
        """Delegate to context_parts.compress_contents (None = that module's current budget)."""
        return _cp_compress_contents(
            contents, max_tokens=max_tokens, tail_budget=tail_budget, active_overlay=active_overlay,
        )

    # =========================================================================
    # Function Call Dispatcher
    # =========================================================================

    async def _emit_thinking_pulse(
        self, event_id: str, thoughts: str, last_emitted_len: int = 0,
    ) -> int:
        """Emit a thinking:friday pulse carrying the redacted tail of ``thoughts``.

        Skipped when no new thinking chars accumulated since ``last_emitted_len`` (the
        length covered by the previous thinking pulse), so the terminal pulse never
        duplicates the last streamed one. Redaction runs on the FULL text before the tail
        slice: slicing first could cut a secret in half and defeat pattern matching.
        Returns the thought length now covered by an emitted pulse.
        """
        if not thoughts or len(thoughts) <= last_emitted_len:
            return last_emitted_len
        await self._emit_executive_pulse(
            event_id,
            [("thinking:friday", "thinking", 1.0)],
            reasoning_override=redact_pii(thoughts)[-_THINKING_PULSE_TAIL_CHARS:],
        )
        return len(thoughts)

    async def _emit_executive_pulse(
        self,
        event_id: str,
        pulses_data: list[tuple[str, str]] | list[tuple[str, str, float]],
        reasoning_override: str | None = None,
    ) -> None:
        """Emit executive hemisphere pulses (tool/phase/agent/thinking). Non-fatal.

        pulses_data items can be (neuron_id, neuron_type) -- defaults score to 1.0,
        or (neuron_id, neuron_type, score) for explicit outcome scoring:
          1.0 = success, 0.3 = completed with error, 0.0 = infra failure.
        If reasoning_override is provided, it is used without popping
        self._reasoning_by_event[event_id].
        """
        if not self.pulse_port:
            return
        drained = None
        try:
            from ..memory.pulse import Pulse, PulseBatch
            pulses = []
            for item in pulses_data:
                if len(item) == 3:
                    nid, ntype, score = item
                else:
                    nid, ntype = item
                    score = 1.0
                pulses.append(Pulse(nid, ntype, score, injected=score >= 0.5))
            ev = await self.blackboard.get_event(event_id)
            if reasoning_override is None and any(p.neuron_type != "system" for p in pulses):
                drained = _drain_recall_pulses(self, event_id)
                seen_nids = {p.neuron_id for p in pulses}
                for dp in drained:
                    if dp.neuron_id not in seen_nids:
                        pulses.append(dp)
                        seen_nids.add(dp.neuron_id)

            if reasoning_override is not None:
                reasoning = reasoning_override
            else:
                reasoning = self._reasoning_by_event.pop(event_id, None)
            batch = PulseBatch(
                event_id=event_id,
                pulses=pulses,
                turn=len(ev.conversation) if ev else 0,
                event_elapsed_s=int(time.time() - ev.conversation[0].timestamp) if ev and ev.conversation else 0,
                reasoning=reasoning,
                event_status=ev.status.value if ev else None,
                event_source=ev.source if ev else None,
            )
            if event_id in self._defer_wake_events:
                batch.is_defer_wake = True
                self._defer_wake_events.discard(event_id)
            await self.pulse_port.on_pulse_batch(batch)
            if drained:
                emitted_map = getattr(self, "_recall_emitted_by_event", None)
                if isinstance(emitted_map, dict):
                    emitted_map.setdefault(event_id, set()).update(dp.neuron_id for dp in drained)
        except Exception as e:
            logger.debug(f"Executive pulse emission failed (non-fatal): {e}")
            if drained:
                _buffer_recall_pulses(self, event_id, drained)

    async def _get_jira_reporter(self, issue_key: str, jira_url: str, jira_email: str, jira_token: str) -> str:
        """Fetch the reporter accountId for a Jira issue. Returns empty string on failure."""
        try:
            import base64
            auth = base64.b64encode(f"{jira_email}:{jira_token}".encode()).decode()
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"{jira_url}/rest/api/3/issue/{issue_key}",
                    headers={"Authorization": f"Basic {auth}"},
                    params={"fields": "reporter"},
                )
            if resp.status_code < 300:
                return resp.json().get("fields", {}).get("reporter", {}).get("accountId", "")
        except Exception as e:
            logger.debug(f"Failed to fetch reporter for {issue_key}: {e}")
        return ""

    async def _execute_function_call(
        self,
        event_id: str,
        function_name: str,
        args: dict,
        response_parts: list[dict] | None = None,
        grounding_evidence: str | None = None,
        _ctx_override: "_BatchContext | None" = None,
    ) -> bool:
        """
        Thin dispatcher: pulse emission + registry lookup + ToolContext delegation.

        Returns True if the caller should re-invoke the LLM immediately.
        Returns False for all other cases (close, wait, dispatch).
        Called within per-event asyncio.Lock (primary path) or via
        execute_tool_locked (off-lock background tasks).

        _ctx_override: when set, passed to handler instead of self._tool_ctx
        (used by parallel-FC batch execution to inject batch markers).
        """
        ctx = _ctx_override or self._tool_ctx

        if grounding_evidence:
            turn = ConversationTurn(
                turn=(await self._next_turn_number(event_id)),
                actor="brain",
                action="tool_result",
                waitingFor="google_web_search",
                evidence=grounding_evidence,
                response_parts=response_parts,
            )
            await ctx.append_and_broadcast(event_id, turn)
            response_parts = None

        if function_name != "respond_to_jarvis":
            await self._emit_executive_pulse(event_id, [(f"tool:{function_name}", "tool")])
            skill_paths = self._skill_loader.get_tool_skills(function_name) if self._skill_loader else []
            if skill_paths:
                await self._emit_executive_pulse(
                    event_id,
                    [(f"skill:{p}", "skill", 0.5) for p in skill_paths],
                )

        from .tool_router import HANDLER_REGISTRY
        handler = HANDLER_REGISTRY.get(function_name)
        if handler:
            try:
                return await handler(ctx, event_id, args, response_parts)
            except Exception as e:
                logger.error(f"Handler {function_name} failed for {event_id}: {e}", exc_info=True)
                error_turn = ConversationTurn(
                    turn=(await self._next_turn_number(event_id)),
                    actor="brain",
                    action="tool_result",
                    thoughts=f"Internal error executing {function_name}: {str(e)[:200]}. "
                             "Consider an alternative approach or retry.",
                    response_parts=response_parts,
                )
                await ctx.append_and_broadcast(event_id, error_turn)
                return False
        else:
            logger.warning(f"[UNKNOWN] function call: {function_name} for {event_id}")
            unknown_turn = ConversationTurn(
                turn=(await self._next_turn_number(event_id)),
                actor="brain",
                action="tool_result",
                thoughts=f"Unknown tool '{function_name}'. Available tools are listed in your function declarations.",
                response_parts=response_parts,
            )
            await ctx.append_and_broadcast(event_id, unknown_turn)
            return False

    async def execute_tool_locked(
        self,
        event_id: str,
        function_name: str,
        args: dict,
        response_parts: list[dict] | None = None,
    ) -> bool:
        """Re-acquire per-event lock before dispatch (for off-lock callers like _run_agent_task).

        Bail if None — event already closed and lock cleaned up.
        """
        lock = self._event_locks.get(event_id)
        if lock is None:
            logger.warning(f"execute_tool_locked: no lock for {event_id} (event closed?)")
            return False
        async with lock:
            event = await self.blackboard.get_event(event_id)
            if not event or event.status.value == "closed":
                logger.warning(f"execute_tool_locked: event {event_id} is closed, skipping {function_name}")
                return False
            return await self._execute_function_call(event_id, function_name, args, response_parts)

    async def _jarvis_nudge_loop(self, event_id: str, max_nudges: int) -> None:
        """Send nudges to JARVIS at 30s intervals. Auto-resolve after final window."""
        try:
            for i in range(max_nudges):
                await asyncio.sleep(30)
                if event_id not in self._waiting_for_jarvis:
                    return
                if self._live_adapter:
                    try:
                        await self._live_adapter.receive_brain_response(
                            event_id,
                            f"FRIDAY is waiting for your input on this review. (nudge {i + 1}/{max_nudges})",
                        )
                        logger.info("Sent JARVIS nudge %d/%d for %s", i + 1, max_nudges, event_id)
                    except Exception as e:
                        logger.warning("JARVIS nudge failed (non-fatal): %s", e)
            await asyncio.sleep(30)
            if event_id not in self._waiting_for_jarvis:
                return
            logger.info("JARVIS wait timed out for %s -- auto-resolving", event_id)
            self._clear_jarvis_wait(event_id)
            turn = ConversationTurn(
                turn=(await self._next_turn_number(event_id)),
                actor="brain",
                action="tool_result",
                thoughts="JARVIS has not responded after multiple attempts. "
                         "Proceed with the available information in the conversation. "
                         "JARVIS will rejoin when available.",
            )
            await self._append_and_broadcast(event_id, turn)
            self._last_processed[event_id] = time.time()
        except asyncio.CancelledError:
            return

    def _clear_jarvis_wait(self, event_id: str) -> None:
        """Clear wait-for-JARVIS state and cancel its nudge/stabilization timer."""
        self._waiting_for_jarvis.pop(event_id, None)
        self._stabilization_waits.pop(event_id, None)
        task = self._jarvis_wait_tasks.pop(event_id, None)
        if task and not task.done() and task is not asyncio.current_task():
            task.cancel()

    def _get_slack_channel(self):
        """Get the registered Slack channel from broadcast targets, if available."""
        for target in self._broadcast_targets:
            if hasattr(target, '__self__') and hasattr(target.__self__, '_app'):
                return target.__self__
        return None

    @staticmethod
    def _resolve_maintainer_enum(event) -> list[str]:
        """Extract valid maintainer emails from event evidence + static config.

        Returns a deduplicated list the LLM must pick from (enum constraint).
        Sources: evidence.gitlab_context.maintainer.emails, github_context.maintainer.emails,
        ci_context.maintainer.emails, then HEADHUNTER_MAINTAINERS/JENKINS_OBSERVER_MAINTAINERS env.
        See src/utils/maintainers.py for the shared implementation (also used by
        handlers_integration.py's Slack-notify fallback).
        """
        return resolve_maintainer_emails(event)

    # =========================================================================
    # Agent Task Runner (non-blocking via create_task)
    # =========================================================================

    def _release_task_state(self, event_id: str) -> None:
        """Clear active task tracking for an event. Used before re-entry and in finally."""
        self._active_tasks.pop(event_id, None)
        if hasattr(self, "_active_event_sources"):
            self._active_event_sources.pop(event_id, None)
        self._active_agent_for_event.pop(event_id, None)
        self._routing_turn_for_event.pop(event_id, None)
        self._waiting_for_agent.pop(event_id, None)
        self._reflex_fired_for.discard(event_id)
        self._response_emitted_for.discard(event_id)

    async def handle_wake_task(self, data: dict, agent_id: str) -> None:
        """Process a self-initiated wake task (teammate message woke an idle agent).

        Mirrors _run_agent_task's result processing but skips dispatch (sidecar
        already started). Queue was pre-created by the WS handler.
        """
        from ..dependencies import get_registry_and_bridge
        from .dispatch import consume_wake_task, RETRYABLE_SENTINEL, WAKE_REGISTER_MODES

        event_id = data.get("event_id", "")
        role = data.get("role", "")
        task_id = data.get("task_id", "")
        wake_mode = str(data.get("mode") or "implement").strip() or "implement"
        if wake_mode not in WAKE_REGISTER_MODES:
            logger.warning(
                "handle_wake_task: unsupported mode %r in wake_register, coercing to implement",
                wake_mode,
            )
            wake_mode = "implement"

        if not event_id or not role or not task_id:
            logger.warning("handle_wake_task: missing fields in data: %s", data)
            return

        registry, bridge = get_registry_and_bridge()
        if not registry or not bridge:
            logger.warning("handle_wake_task: registry/bridge unavailable")
            return

        consumed = False
        try:
            evt = await self.blackboard.get_event(event_id)
            if not evt or evt.status.value == "closed":
                logger.info("handle_wake_task: event %s is %s, skipping", event_id, evt.status.value if evt else "missing")
                return

            event_source = evt.source if evt else ""
            subject_type = getattr(evt, "subject_type", "service") if evt else "service"

            async def on_progress(progress_data: dict) -> None:
                await self._broadcast({
                    "type": "progress",
                    "event_id": event_id,
                    "actor": progress_data.get("actor", role),
                    "message": progress_data.get("message", ""),
                    "event_source": event_source,
                    "subject_type": subject_type,
                })
                if progress_data.get("source") == "agent_message":
                    turn = ConversationTurn(
                        turn=(await self._next_turn_number(event_id)),
                        actor=progress_data.get("actor", role),
                        action="message",
                        thoughts=progress_data.get("message", ""),
                    )
                    await self._append_and_broadcast(event_id, turn)
                elif progress_data.get("source") == "teammate":
                    turn = ConversationTurn(
                        turn=(await self._next_turn_number(event_id)),
                        actor=progress_data.get("actor", role),
                        action="teammate",
                        thoughts=progress_data.get("message", ""),
                    )
                    await self._append_and_broadcast(event_id, turn)

            async def on_huddle(huddle_data: dict) -> None:
                r = huddle_data.get("agent_id", agent_id).split("-")[0]
                turn = ConversationTurn(
                    turn=(await self._next_turn_number(event_id)),
                    actor=r,
                    action="huddle",
                    thoughts=huddle_data.get("content", ""),
                )
                await self._append_and_broadcast(event_id, turn)

            current_task = asyncio.current_task()
            meta = DispatchMeta()
            if self._shutting_down:
                logger.debug("shutdown: suppressing handle_wake_task registration for %s/%s", event_id, role)
                return
            self._active_tasks[event_id] = current_task
            if hasattr(self, "_active_event_sources") and self._active_tasks.get(event_id) is current_task:
                self._active_event_sources[event_id] = event_source
            self._active_agent_for_event[event_id] = role

            try:
                await self._broadcast({
                    "type": "progress",
                    "event_id": event_id,
                    "actor": role,
                    "message": f"{role} waking (teammate message)...",
                    "event_source": event_source,
                    "subject_type": subject_type,
                })

                consumed = True
                result, session_id = await consume_wake_task(
                    bridge=bridge, registry=registry,
                    agent_id=agent_id, task_id=task_id,
                    event_id=event_id, role=role,
                    on_progress=on_progress, on_huddle=on_huddle,
                    team_id=getattr(evt, "team_id", None),
                    meta_out=meta,
                )

                if self._shutting_down:
                    await self._persist_agent_result_on_shutdown(
                        event_id,
                        role,
                        result,
                        session_id,
                        evt,
                        wake_mode,
                        poisoned=bool(getattr(meta, "poisoned", False)),
                        salvaged_callback=getattr(meta, "salvaged_callback", None),
                        is_wake=True,
                    )
                    logger.info("shutdown: suppressing post-consume actions for %s/%s", event_id, role)
                    return
                if getattr(meta, "poisoned", False):
                    await self._handle_poisoned_result(event_id, role, result, meta, parallel=False)
                    return

                if result == RETRYABLE_SENTINEL:
                    logger.info("Wake task retryable error for %s, skipping re-entry", event_id)
                    self._release_task_state(event_id)
                    await self._clear_deferred_on_agent_completion(event_id)
                    return

                if session_id:
                    session_kw = event_session_tenant_kwargs(evt)
                    try:
                        await self._get_session_store().put(
                            event_id,
                            role,
                            session_id,
                            mode=wake_mode,
                            **session_kw,
                        )
                    except RedisError as exc:
                        logger.warning(
                            "Failed to persist wake session for %s/%s (%s)",
                            event_id, role, type(exc).__name__,
                        )

                result_str = str(result).strip() if result else ""

                try:
                    result_data = json.loads(result)
                    if isinstance(result_data, dict) and result_data.get("type") == "agent_busy":
                        logger.warning("Wake task: agent %s busy for %s", role, event_id)
                        self._release_task_state(event_id)
                        await self._clear_deferred_on_agent_completion(event_id)
                        return
                except (json.JSONDecodeError, TypeError):
                    pass

                if not result_str:
                    turn = ConversationTurn(
                        turn=(await self._next_turn_number(event_id)),
                        actor=role, action="error",
                        thoughts="Wake task returned empty response.",
                    )
                    await self._append_and_broadcast(event_id, turn)
                    self._release_task_state(event_id)
                    await self._clear_deferred_on_agent_completion(event_id)
                    return

                # WARNING: If WAKE_REGISTER_MODES ever includes "message", this needs
                # the same mode-aware skip as _run_agent_task (message-mode agents
                # deliver content via progress turns, not via result turn).
                turn = ConversationTurn(
                    turn=(await self._next_turn_number(event_id)),
                    actor=role, action="execute",
                    result=result_str[:self._agent_result_max],
                )
                await self._append_and_broadcast(event_id, turn)
                self._release_task_state(event_id)
                await self._clear_deferred_on_agent_completion(event_id)
                logger.info("Wake task completed: %s for %s", role, event_id)

                await self.blackboard.stamp_event(event_id, last_completed_at=time.time())
                self._last_processed[event_id] = time.time()

                if not await self._is_event_closed(event_id) and event_id not in self._waiting_for_user:
                    if self._scheduler:
                        self._scheduler.enqueue(event_id)

            except asyncio.CancelledError:
                if self._shutting_down and getattr(meta, "salvaged_callback", None):
                    try:
                        await asyncio.shield(
                            self._persist_agent_result_on_shutdown(
                                event_id,
                                role,
                                None,
                                None,
                                evt,
                                wake_mode,
                                poisoned=bool(getattr(meta, "poisoned", False)),
                                salvaged_callback=meta.salvaged_callback,
                                is_wake=True,
                            )
                        )
                    except BaseException as exc:
                        logger.warning(
                            "shutdown: failed to persist salvaged wake callback for %s/%s: %s",
                            event_id, role, exc,
                        )
                raise
            except Exception as e:
                if self._shutting_down:
                    logger.info("shutdown: suppressing wake error handling for %s/%s", event_id, role)
                    logger.debug("shutdown: suppressing wake exception for %s/%s: %s", event_id, role, e, exc_info=True)
                    return
                logger.error("Wake task failed: %s for %s: %s", role, event_id, e, exc_info=True)
                turn = ConversationTurn(
                    turn=(await self._next_turn_number(event_id)),
                    actor=role, action="error",
                    thoughts=f"Wake task failed: {_sanitize_error_text(e)}",
                )
                await self._append_and_broadcast(event_id, turn)
                self._release_task_state(event_id)
                await self._clear_deferred_on_agent_completion(event_id)
            finally:
                # Safety net — same pattern as _run_agent_task finally.
                # Catches CancelledError (BaseException, not caught by except Exception).
                if self._active_tasks.get(event_id) is current_task:
                    self._release_task_state(event_id)
        finally:
            if not consumed:
                bridge.delete_queue(task_id)
                await registry.mark_idle(agent_id, task_id=task_id)
                if (tok_port := get_task_token_port()) is not None:
                    try:
                        await tok_port.revoke(task_id)
                    except Exception as exc:
                        logger.warning("handle_wake_task: failed to revoke token for %s (%s)", task_id, type(exc).__name__)

    async def _defer_event_safely(self, event_id: str, delay_seconds: int, reason: str) -> bool:
        """Guard a circuit-breaker defer_event call against its own failure (C4-F5).

        execute_tool_locked calls blackboard.get_event() before entering
        _execute_function_call's internal try/except -- if that raises (e.g. a Redis
        blip), the exception previously propagated to _run_agent_task's outer handler,
        which unconditionally re-enqueues with ZERO backoff, discarding the intended
        defer delay and risking a tight retry loop against the exact dependency that's
        already unhealthy. On failure here, deliberately do NOT re-enqueue -- the
        ResyncTrigger's periodic scan will naturally rediscover the event.

        Verified (codereview follow-up, not just asserted): a failed defer_event call
        never transitions the event's status to DEFERRED (that write is inside the
        handler this call never reached). Completion-path callers clear any prior stale
        DEFERRED state first via _clear_deferred_on_agent_completion(), so if this defer
        fails, the event remains ACTIVE for ResyncTrigger rediscovery.
        _scan_active_for_reconcile's active-events loop (every 5s) has
        no path that skips a still-ACTIVE event with no running task in _active_tasks
        (Guard 1 only special-cases events WITH a live task; this one's task already
        finished by the time the scan runs, per _release_task_state in the finally
        block) -- it falls through to the default "active, no task running" handling
        and gets appended to to_enqueue. Rediscovery does NOT depend on any state this
        failed call would have written; only on the event remaining ACTIVE, which
        callers ensure before invoking this helper. See src/scheduling/triggers.py
        ResyncTrigger and brain.py _scan_active_for_reconcile.
        """
        marked_reason = (
            reason if reason.startswith(INFRA_DEFER_MARKER)
            else f"{INFRA_DEFER_MARKER} {reason}"
        )
        try:
            await self.execute_tool_locked(
                event_id, "defer_event", {"delay_seconds": delay_seconds, "reason": marked_reason},
            )
            return True
        except Exception:
            self._defer_safety_failures += 1
            logger.warning(
                "defer_event call failed for %s (reason=%s, total_failures=%d) -- not "
                "re-enqueueing immediately; ResyncTrigger will rediscover this event",
                event_id, reason, self._defer_safety_failures, exc_info=True,
            )
            return False

    async def _write_terminal_turn(
        self,
        event_id: str,
        agent_name: str,
        action: str,
        thoughts: str,
        *,
        requesting_agent: Optional[str] = None,
        parallel: bool = False,
    ) -> None:
        """Write a terminal conversation turn for an agent task and release task state.

        Shared by the question / agent_busy / empty-result / error early-return
        paths in _run_agent_task -- each previously hand-copied this same
        build-turn -> append_and_broadcast -> release_task_state sequence
        (codereview PR #192 HIGH finding: 4th+ near-identical block). Task-state
        release MUST happen before any subsequent await (see AI-rules #15
        TOCTOU ordering invariant), which is why re-enqueue/defer is a separate
        step (_reenqueue_if_open) rather than folded in here.
        """
        turn = ConversationTurn(
            turn=(await self._next_turn_number(event_id)),
            actor=agent_name,
            action=action,
            thoughts=thoughts,
            requestingAgent=requesting_agent,
        )
        await self._append_and_broadcast(event_id, turn)
        if not parallel:
            self._release_task_state(event_id)

    async def _reenqueue_if_open(self, event_id: str) -> None:
        """Re-enqueue an event for the next Brain decision, unless it closed meanwhile."""
        if not await self._is_event_closed(event_id) and self._scheduler:
            self._scheduler.enqueue(event_id)

    async def _append_agent_deliverable_turn(
        self,
        event_id: str,
        agent_name: str,
        result_str: str,
        *,
        is_cancel: bool = False,
        broadcast: bool = True,
    ) -> None:
        # Parse plan frontmatter for ANY agent with reasoning: in frontmatter
        # (loosened from architect-only; reasoning: guard mirrors MCP enforcement)
        body, plan_steps, fm = None, None, {}
        reasoning = None
        assessment = None
        if not is_cancel and result_str.lstrip().startswith("---"):
            body, plan_steps, fm = self._parse_plan_frontmatter(result_str)
            reasoning = fm.get("reasoning")
            if reasoning and not isinstance(reasoning, str):
                reasoning = str(reasoning)
            assessment = fm.get("assessment")
            if assessment and not isinstance(assessment, str):
                assessment = str(assessment)
            # CRITICAL: consume jenkins_retrigger BEFORE the `if not reasoning`
            # wipe below. A missing `reasoning` field (test fixtures may omit
            # it; MCP production usage always includes it) would otherwise
            # discard the entire `fm` dict, including jenkins_retrigger.
            if fm.get("jenkins_retrigger") is not None:
                await self._consume_jenkins_retrigger_signal(event_id, agent_name, fm)
            if not reasoning:
                body, plan_steps, fm = None, None, {}
                reasoning = None
                assessment = None

        has_structured_plan = body and plan_steps

        if has_structured_plan:
            result_for_turn = body[:self._agent_result_max]
        elif reasoning and body:
            result_for_turn = body[:self._agent_result_max]
        else:
            result_for_turn = result_str[:self._agent_result_max]

        task_for_agent = None
        if has_structured_plan:
            task_for_agent = {"steps": plan_steps, "source": agent_name, "reasoning": reasoning}
            if assessment:
                task_for_agent["assessment"] = assessment
        elif reasoning:
            task_for_agent = {"reasoning": reasoning}
            if assessment:
                task_for_agent["assessment"] = assessment

        turn_num = (await self._next_turn_number(event_id)) if broadcast else 0
        turn = ConversationTurn(
            turn=turn_num,
            actor=agent_name,
            action="cancel" if is_cancel else ("plan" if has_structured_plan else "execute"),
            result=result_for_turn,
            plan=body if has_structured_plan else None,
            taskForAgent=task_for_agent,
        )
        if broadcast:
            await self._append_and_broadcast(event_id, turn)
        else:
            await self.blackboard.append_turn(event_id, turn)
        logger.info(
            f"Agent task {'cancelled' if is_cancel else 'plan' if has_structured_plan else 'completed'}: "
            f"{agent_name} for {event_id}"
            f"{f' (reasoning={len(reasoning)} chars)' if reasoning else ''}"
        )


    def _get_session_store(self) -> AgentSessionStore:
        store = getattr(self, "_session_store", None)
        if store is None:
            store = AgentSessionStore(getattr(getattr(self, "blackboard", None), "redis", None))
            self._session_store = store
        return store

    async def _clear_agent_session(self, event_id: str, agent_name: str) -> None:
        try:
            await self._get_session_store().clear(event_id, agent_name)
        except RedisError as exc:
            logger.warning(
                "Failed to clear session for %s/%s (%s)",
                event_id, agent_name, type(exc).__name__,
            )

    async def _handle_poisoned_result(self, event_id: str, agent_name: str, result: Any, meta: DispatchMeta, *, parallel: bool = False) -> None:
        if not hasattr(self, "_poison_recycle_count"):
            self._poison_recycle_count = {}
        if not hasattr(self, "_poison_recycle_until"):
            self._poison_recycle_until = {}
        if not hasattr(self, "_poisoned_pods_seen"):
            self._poisoned_pods_seen = {}
            
        routing_turn_num = self._routing_turn_for_event.get(event_id) if not parallel else None
        if not parallel:
            self._release_task_state(event_id)
            
        cand = (meta.salvaged_callback or "").strip() or (str(result).strip() if result else "")
        is_valid_deliverable = bool(cand and cand != RETRYABLE_SENTINEL and not cand.startswith("Error:") and cand != "Cancelled by Brain")
        
        if not is_valid_deliverable:
            await self._clear_agent_session(event_id, agent_name)

        if parallel:
            try:
                if is_valid_deliverable:
                    await self._append_agent_deliverable_turn(event_id, agent_name, cand, is_cancel=False)
            except Exception as e:
                logger.error(f"[{event_id}] Failed parallel deliverable processing: {e}", exc_info=True)
            return
            
        pod_key = meta.pod_name or f"agent:{meta.agent_id or agent_name}"
        if event_id not in self._poisoned_pods_seen:
            while len(self._poisoned_pods_seen) >= MAX_TRACKED_EVENTS:
                self._clear_brain_poison_state(next(iter(self._poisoned_pods_seen)))
        seen = self._poisoned_pods_seen.setdefault(event_id, set())
        in_cooldown = time.monotonic() < self._poison_recycle_until.get(event_id, 0.0)
        is_new_strike = (pod_key not in seen) or (not in_cooldown)
        if is_new_strike:
            seen.add(pod_key)
            strike = self._poison_recycle_count.get(event_id, 0) + 1
            self._poison_recycle_count[event_id] = strike
            if strike <= MAX_POISON_RECYCLES:
                self._poison_recycle_until[event_id] = time.monotonic() + POISON_PRUNE_FALLBACK_DELAY_S
        else:
            strike = self._poison_recycle_count.get(event_id, 0)
            
        try:
            if is_valid_deliverable:
                await self._append_agent_deliverable_turn(event_id, agent_name, cand, is_cancel=False)
                if routing_turn_num:
                    await self.blackboard.mark_turn_status(event_id, routing_turn_num, MessageStatus.EVALUATED)
                    await self._broadcast_status_update(event_id, MessageStatus.EVALUATED.value, turns=[routing_turn_num])
                await self.blackboard.stamp_event(event_id, last_completed_at=time.time())
                self._last_processed[event_id] = time.time()
        except Exception as e:
            logger.error(f"[{event_id}] Failed deliverable processing: {e}", exc_info=True)
            
        if not is_new_strike:
            return
            
        if strike > MAX_POISON_RECYCLES:
            self._poison_recycle_until.pop(event_id, None)
            if getattr(self, "_ephemeral_provisioner", None):
                await self._ephemeral_provisioner.terminate_agent(event_id, for_recycle=False, clear_tracking=True)
            await self._close_and_broadcast(event_id, f"Poisoned pod recycle maxed out ({MAX_POISON_RECYCLES})", close_reason="error")
            return
            
        try:
            ack_turn = ConversationTurn(
                turn=0, actor="dispatcher", action="paused", thoughts=f"Recycling poisoned agent pod ({strike}/{MAX_POISON_RECYCLES})."
            )
            await self._append_and_broadcast(event_id, ack_turn)
            await self._emit_executive_pulse(event_id, [("dispatcher:paused", "system")])
        except Exception as exc:
            logger.warning("Failed to record poison recycle turn for %s: %s", event_id, exc)
            
        used_prune = False
        if getattr(self, "_ephemeral_provisioner", None):
            used_prune = bool(await self._ephemeral_provisioner.terminate_agent(event_id, for_recycle=True, retryable_orphan=True))
            
        delay = POISON_PRUNE_FALLBACK_DELAY_S if used_prune else POISON_RECYCLE_DELAY_S
        self._poison_recycle_until[event_id] = time.monotonic() + delay
        await self._clear_deferred_on_agent_completion(event_id)
        await self._defer_event_safely(event_id, delay, f"Poisoned pod recycle ({strike}/{MAX_POISON_RECYCLES})")


    async def _finalize_agent_turn(
        self,
        event_id: str,
        agent_name: str,
        action: str,
        thoughts: str,
        *,
        requesting_agent: Optional[str] = None,
        parallel: bool = False,
    ) -> None:
        """Write a terminal turn and immediately re-enqueue the event.

        For the question / agent_busy / empty-result paths, where an unconditional
        immediate re-enqueue is correct -- these are not the same failure class as
        the error-retrigger loop (they don't repeat on their own; the error path
        below has its own backoff/circuit-breaker instead of using this helper).
        """
        await self._write_terminal_turn(
            event_id, agent_name, action, thoughts,
            requesting_agent=requesting_agent, parallel=parallel,
        )
        if not parallel:
            await self._clear_deferred_on_agent_completion(event_id)
        await self._reenqueue_if_open(event_id)

    async def _consume_jenkins_retrigger_signal(self, event_id: str, agent_name: str, fm: dict) -> None:
        """Structural double-retrigger guard (Step 4b of ci-gating-retrigger plan).

        When a SysAdmin/Developer agent reports a leaf-level Jenkins retrigger via
        the `jenkins_retrigger` team_send_results frontmatter field, SET the
        WRAPPER cooldown key that `handle_retrigger_jenkins_build` consults --
        not a leaf key, which that handler never checks (it is IDOR-scoped to
        `ci_context.failed_jobs`, which contains wrapper jobs). Without this,
        FRIDAY could wrapper-retrigger the same transient failure an agent
        already reconciled at the leaf level.

        The signal must explicitly name the wrapper via `wrapper_job` -- the
        data model has no leaf-to-wrapper mapping to recover it from, so only
        the reporting agent (which acted on that specific failure) knows the
        correct parent. Cool ONLY that one wrapper, never every wrapper in
        `ci_context.failed_jobs` -- blanket-cooling unrelated wrappers would
        block FRIDAY from legitimately wrapper-retriggering an unrelated
        failure, recreating a deadlock. Older/malformed signals that omit
        `wrapper_job` degrade safely to "no wrapper cooled" (no cooldown is
        set) rather than cooling the wrong wrapper.

        Structured-signal-only by design: free-text job/build mentions in
        investigation reports must NOT trip this (that would block FRIDAY's own
        wrapper fallback for the full cooldown window on an investigation, not an
        actual retrigger -- recreating the original deadlock). The `build_number`
        presence guard hardens against malformed/empty signals consuming a
        cooldown window for nothing.

        Informational side-effect only -- never raises. A Redis blip here must
        never abort the agent result turn (the primary operation above it).
        """
        jr = fm.get("jenkins_retrigger")
        if agent_name not in _JENKINS_RETRIGGER_ACTORS:
            return
        if not (isinstance(jr, dict) and jr.get("build_number")):
            return
        wrapper_job = jr.get("wrapper_job")
        if not wrapper_job:
            return
        try:
            bb = self.blackboard
            await bb.redis.set(
                jenkins_retrigger_cooldown_key(wrapper_job),
                event_id,
                nx=True,
                ex=_JENKINS_RETRIGGER_COOLDOWN,
            )
        except Exception as exc:
            logger.warning(
                "Jenkins retrigger cooldown SET failed for event %s (agent=%s): %s",
                event_id, agent_name, exc,
            )

    async def _persist_agent_result_on_shutdown(
        self,
        event_id: str,
        agent_name: str,
        result: Any,
        session_id: Optional[str],
        evt: Optional[EventDocument],
        mode: str,
        *,
        poisoned: bool = False,
        salvaged_callback: Any = None,
        is_wake: bool = False,
    ) -> bool:
        """Persist a genuine successful agent deliverable and session during shutdown."""
        if poisoned:
            try:
                await self._clear_agent_session(event_id, agent_name)
            except Exception as exc:
                logger.warning(
                    "shutdown: failed to clear poisoned session for %s/%s: %s",
                    event_id, agent_name, exc,
                )
            return False

        raw_str = str(result).strip() if result else ""
        if not raw_str or result == RETRYABLE_SENTINEL or raw_str == RETRYABLE_SENTINEL or raw_str.startswith("Error:"):
            salvaged = str(salvaged_callback).strip() if salvaged_callback else ""
            if salvaged and salvaged != RETRYABLE_SENTINEL and not salvaged.startswith("Error:"):
                effective_raw = salvaged
            else:
                return False
        else:
            effective_raw = raw_str
        result_str = effective_raw

        async def _persist_session() -> None:
            if not session_id:
                return
            session_kw = event_session_tenant_kwargs(evt)
            try:
                await self._get_session_store().put(
                    event_id,
                    agent_name,
                    session_id,
                    mode=mode or "",
                    **session_kw,
                )
            except Exception as exc:
                logger.warning(
                    "shutdown: failed to persist session for %s/%s (%s)",
                    event_id, agent_name, type(exc).__name__,
                )

        try:
            data = json.loads(effective_raw)
        except (json.JSONDecodeError, TypeError):
            data = None

        if isinstance(data, dict) and data.get("type") == "question":
            try:
                turn = ConversationTurn(
                    turn=0,
                    actor=agent_name,
                    action="question",
                    thoughts=data.get("message", ""),
                    requestingAgent=data.get("requestingAgent", ""),
                )
                await self.blackboard.append_turn(event_id, turn)
            except Exception as exc:
                logger.warning("shutdown: failed to persist question turn for %s/%s: %s", event_id, agent_name, exc)
                return False
            await _persist_session()
            logger.info("shutdown: persisted agent question turn for %s/%s", event_id, agent_name)
            return True

        if isinstance(data, dict) and data.get("type") == "agent_busy":
            if is_wake:
                return False
            try:
                turn = ConversationTurn(
                    turn=0,
                    actor=agent_name,
                    action="busy",
                    thoughts=data.get("message", f"{agent_name} is busy after retries"),
                )
                await self.blackboard.append_turn(event_id, turn)
            except Exception as exc:
                logger.warning("shutdown: failed to persist busy turn for %s/%s: %s", event_id, agent_name, exc)
                return False
            await _persist_session()
            logger.info("shutdown: persisted agent busy turn for %s/%s", event_id, agent_name)
            return True

        if mode == "message":
            has_deliverable = result_str.lstrip().startswith("---") or len(result_str) > 100
            if not has_deliverable:
                await _persist_session()
                return False

        is_cancel = result_str == "Cancelled by Brain"
        try:
            await self._append_agent_deliverable_turn(
                event_id, agent_name, result_str, is_cancel=is_cancel, broadcast=False,
            )
        except Exception as exc:
            logger.warning("shutdown: failed to persist result turn for %s/%s: %s", event_id, agent_name, exc)
            return False
        if not is_cancel:
            await _persist_session()
        logger.info("shutdown: persisted genuine agent result for %s/%s", event_id, agent_name)
        return True

    async def _run_agent_task(
        self,
        event_id: str,
        agent_name: str,
        agent: Any,
        task: str,
        event_md_path: str,
        routing_turn_num: int = 0,
        mode: str = "",
        parallel: bool = False,
        effort: str = "",
        work_style: str = "autonomous",
    ) -> None:
        """
        Run agent.process() with progress streaming. Non-blocking via create_task.
        
        On completion: appends result turn, broadcasts, triggers next Brain decision.
        Tracks bidirectional message status for the brain.route turn.
        """
        if self._shutting_down:
            logger.debug("shutdown: suppressing _run_agent_task intake for %s/%s", event_id, agent_name)
            return
        current_task = asyncio.current_task()
        sema_acquired = False
        try:
            evt = await self.blackboard.get_event(event_id)
            event_source = evt.source if evt else ""
            subject_type = getattr(evt, "subject_type", "service") if evt else "service"
            if not parallel and hasattr(self, "_active_event_sources") and self._active_tasks.get(event_id) is current_task:
                self._active_event_sources[event_id] = event_source
            is_interactive = bool(evt and evt.source in AUTOMATED_WIP_EXCLUDED_SOURCES)
            if self._dispatch_semaphore and not is_interactive:
                await self._dispatch_semaphore.acquire()
                sema_acquired = True

            agent_acked = False  # Track first progress (= agent received task)

            async def on_progress(progress_data: dict) -> None:
                """Broadcast agent progress to UI in real-time."""
                nonlocal agent_acked
                # First progress = agent received and is working (DELIVERED)
                if not agent_acked and routing_turn_num:
                    agent_acked = True
                    await self.blackboard.mark_turn_status(
                        event_id, routing_turn_num, MessageStatus.DELIVERED
                    )
                    await self._broadcast_status_update(
                        event_id, "delivered", turns=[routing_turn_num],
                    )
                await self._broadcast({
                    "type": "progress",
                    "event_id": event_id,
                    "actor": progress_data.get("actor", agent_name),
                    "message": progress_data.get("message", ""),
                    "event_source": event_source,
                    "subject_type": subject_type,
                    "ephemeral": is_ephemeral_dispatch,
                })
                if progress_data.get("source") == "agent_message":
                    turn = ConversationTurn(
                        turn=(await self._next_turn_number(event_id)),
                        actor=progress_data.get("actor", agent_name),
                        action="message",
                        thoughts=progress_data.get("message", ""),
                    )
                    await self._append_and_broadcast(event_id, turn)
                elif progress_data.get("source") == "teammate":
                    turn = ConversationTurn(
                        turn=(await self._next_turn_number(event_id)),
                        actor=progress_data.get("actor", agent_name),
                        action="teammate",
                        thoughts=progress_data.get("message", ""),
                    )
                    await self._append_and_broadcast(event_id, turn)

            mode_label = f" (mode={mode})" if mode else ""
            parallel_label = " [parallel]" if parallel else ""
            logger.info(f"Agent task started: {agent_name}{mode_label}{parallel_label} for {event_id}")
            if not parallel:
                self._active_agent_for_event[event_id] = agent_name
                self._routing_turn_for_event[event_id] = routing_turn_num or 0

            session_kw = event_session_tenant_kwargs(evt)
            try:
                prior_session = await self._get_session_store().get(
                    event_id, agent_name, **session_kw,
                )
            except RedisError as exc:
                logger.warning(
                    "Session store lookup failed for %s/%s (%s); degrading to fresh session",
                    event_id, agent_name, type(exc).__name__,
                )
                prior_session = None
            prior_mode = prior_session.mode if prior_session else ""
            reuse_session = (prior_mode == mode) if mode and prior_mode else bool(prior_mode)
            resume_session_id = prior_session.session_id if (prior_session and reuse_session) else None
            if not reuse_session and prior_mode and prior_mode != mode:
                logger.info(f"Skipping session resume for {agent_name} on {event_id}: mode changed {prior_mode}->{mode}")
                await self._clear_agent_session(event_id, agent_name)
            # Determine ephemeral dispatch early so all progress broadcasts include the flag.
            # This lets the UI route immediately without waiting for registry polling.
            is_ephemeral_dispatch = False
            if self._ws_mode == "reverse" and agent_name not in ("_aligner", "_archivist_memory"):
                if self._ephemeral_provisioner and (
                    agent_name in self.EPHEMERAL_ONLY_ROLES
                    or (evt and (
                        evt.source in ("headhunter", "timekeeper")
                        or getattr(evt, "subject_type", "service") == "kargo_stage"
                    ))
                ):
                    is_ephemeral_dispatch = True

            # Immediate progress so UI shows activity during CLI cold start
            await self._broadcast({
                "type": "progress",
                "event_id": event_id,
                "actor": agent_name,
                "message": f"{agent_name} starting...",
                "event_source": event_source,
                "subject_type": subject_type,
                "ephemeral": is_ephemeral_dispatch,
            })
            if self._ws_mode == "reverse" and agent_name not in ("_aligner", "_archivist_memory"):
                from ..dependencies import get_registry_and_bridge
                from .ephemeral_provisioner import INFRA_SENTINEL
                registry, bridge = get_registry_and_bridge()
                if registry and bridge:
                    async def on_huddle(data: dict) -> None:
                        """Append huddle as conversation turn -- Brain replies via intermediate enqueue."""
                        role = data.get("agent_id", agent_name).split("-")[0]
                        turn = ConversationTurn(
                            turn=(await self._next_turn_number(event_id)),
                            actor=role,
                            action="huddle",
                            thoughts=data.get("content", ""),
                        )
                        await self._append_and_broadcast(event_id, turn)

                    agent_id_override = None
                    event_doc = evt

                    use_ephemeral = False
                    ephemeral_is_overflow = False

                    if hasattr(self, "_poison_recycle_until") and event_id in self._poison_recycle_until:
                        if time.monotonic() < self._poison_recycle_until[event_id]:
                            if not parallel:
                                self._release_task_state(event_id)
                                await self._defer_event_safely(event_id, 30, "Poisoned pod backoff active")
                            else:
                                logger.warning("Poisoned pod backoff active for %s; skipping parallel %s", event_id, agent_name)
                            return
                        elif not parallel:
                            self._poison_recycle_until.pop(event_id, None)

                    # Tier 0: Ephemeral-only roles (no local sidecar exists)
                    if agent_name in self.EPHEMERAL_ONLY_ROLES and self._ephemeral_provisioner:
                        use_ephemeral = True

                    # Tier 1: User-facing events or primary sensor ephemeral sources
                    if not use_ephemeral:
                        use_ephemeral = (
                            bool(self._ephemeral_provisioner)
                            and event_doc is not None
                            and (
                                event_doc.source in _USER_FACING_SOURCES
                                or event_doc.source in ("headhunter", "timekeeper")
                                or getattr(event_doc, "subject_type", "service") == "kargo_stage"
                            )
                        )

                    existing_eph = None
                    if (self._ephemeral_provisioner
                            and event_doc and registry
                            and inspect.iscoroutinefunction(getattr(registry, "get_ephemeral", None))):
                        cand_eph = await registry.get_ephemeral(event_id, agent_name)
                        if (
                            cand_eph is not None
                            and getattr(cand_eph, "bound_event_id", None) == event_id
                            and not getattr(cand_eph, "poisoned", False)
                            and not getattr(cand_eph, "stale", False)
                        ):
                            existing_eph = cand_eph
                            if not use_ephemeral:
                                logger.info(
                                    "Reusing existing ephemeral pod %s for %s on %s",
                                    getattr(existing_eph, "agent_id", ""), agent_name, event_id,
                                )
                                use_ephemeral = True

                    # Tier 2: MMC overflow -- scale C when local sidecars are full
                    # Local sidecars are role-locked (1 per role = MM1). Ephemeral agents
                    # shape-shift via WS msg.role, breaking the per-role bottleneck.
                    # Open to ALL sources (aligner/jarvis included) -- Tier 1 already
                    # handles HH/TK/Kargo; Tier 0 handles ephemeral-only roles.
                    if (not use_ephemeral and self._ephemeral_provisioner
                            and event_doc and registry):
                        local_available = await registry.get_available(agent_name)
                        if local_available is None:
                            logger.info(
                                "MMC overflow: no local sidecar for %s, scaling to ephemeral "
                                "(source=%s, event=%s)",
                                agent_name, event_doc.source, event_id,
                            )
                            use_ephemeral = True
                            ephemeral_is_overflow = True

                    # Safety: ephemeral-only role selected but provisioner unavailable
                    if agent_name in self.EPHEMERAL_ONLY_ROLES and not use_ephemeral:
                        logger.warning(
                            "Ephemeral-only role %s selected but provisioner unavailable for %s -- deferring",
                            agent_name, event_id,
                        )
                        if not parallel:
                            await self._defer_event_safely(
                                event_id, 60, f"Role {agent_name} requires ephemeral provisioner (disabled)",
                            )
                        return

                    if use_ephemeral:
                        if parallel:
                            if existing_eph is not None:
                                agent_id_override = getattr(existing_eph, "agent_id", None)
                        else:
                            try:
                                ack_turn = ConversationTurn(
                                    turn=0,
                                    actor="dispatcher",
                                    action="acknowledge",
                                    thoughts=f"Spawning ephemeral agent for {agent_name}. Estimated ready in ~30s.",
                                )
                                await self._append_and_broadcast(event_id, ack_turn)
                                await self._emit_executive_pulse(event_id, [("dispatcher:acknowledge", "system")])
                            except Exception:
                                logger.debug("Dispatcher turn write failed for %s, continuing", event_id)
                            _spawn_start = time.time()
                            evidence = event_doc.event.evidence if event_doc.event else None
                            _ctx = (getattr(evidence, "github_context", None)
                                    or getattr(evidence, "github_issue_context", None) or {})
                            _install_id = _ctx.get("installation_id", "") if isinstance(_ctx, dict) else ""
                            _source = (getattr(event_doc, "source", "") or "") if event_doc else ""
                            _roster = _select_dispatch_tier(_source, agent_name)
                            try:
                                provision_result = await self._ephemeral_provisioner.ensure_agent(
                                    event_id, _install_id,
                                    model=_ROLE_MODEL_MAP.get(agent_name, "claude-sonnet-5-6"),
                                    cli=_ROLE_CLI_MAP.get(agent_name, "claude"),
                                    role=agent_name,
                                    roster=_roster,
                                )
                            except Exception as e:
                                logger.exception("ensure_agent raised exception for %s: %s", event_id, e)
                                provision_result = None
                            if provision_result is None:
                                if agent_name in self.EPHEMERAL_ONLY_ROLES:
                                    self._ephemeral_provisioner.record_dispatch_circuit_break()
                                    logger.warning(
                                        "Ephemeral-only role %s circuit breaker for %s -- deferring (no sidecar fallback)",
                                        agent_name, event_id,
                                    )
                                    cb_turn = ConversationTurn(
                                        turn=0,
                                        actor="dispatcher",
                                        action="paused",
                                        thoughts=f"Dispatch circuit open after repeated failures. Deferred 60s — no local fallback available.",
                                    )
                                    try:
                                        await self._append_and_broadcast(event_id, cb_turn)
                                        await self._emit_executive_pulse(event_id, [("dispatcher:paused", "system")])
                                    except Exception:
                                        logger.debug("Dispatcher turn write failed for %s, continuing", event_id)
                                    await self._defer_event_safely(
                                        event_id, 60, "Ephemeral circuit breaker, no fallback",
                                    )
                                    return
                                elif ephemeral_is_overflow:
                                    self._ephemeral_provisioner.record_dispatch_circuit_break()
                                    logger.info(
                                        "Ephemeral circuit breaker + local full for %s -- deferring",
                                        event_id,
                                    )
                                    cb_turn = ConversationTurn(
                                        turn=0,
                                        actor="dispatcher",
                                        action="paused",
                                        thoughts="All agents busy (local full + ephemeral circuit breaker). Deferred 30s.",
                                    )
                                    try:
                                        await self._append_and_broadcast(event_id, cb_turn)
                                        await self._emit_executive_pulse(event_id, [("dispatcher:paused", "system")])
                                    except Exception:
                                        logger.debug("Dispatcher turn write failed for %s, continuing", event_id)
                                    await self._defer_event_safely(
                                        event_id, 30, "All agents busy (local full + ephemeral circuit breaker)",
                                    )
                                    return
                                elif await registry.get_available(agent_name) is None:
                                    # Tier 1 (user-facing/sensor) circuit break with no local
                                    # sidecar for this role: squad sidecars were removed from the
                                    # Brain pod, so falling through would dispatch to nothing.
                                    self._ephemeral_provisioner.record_dispatch_circuit_break()
                                    logger.warning(
                                        "Ephemeral circuit breaker for %s and no local sidecar for %s -- deferring",
                                        event_id, agent_name,
                                    )
                                    cb_turn = ConversationTurn(
                                        turn=0,
                                        actor="dispatcher",
                                        action="paused",
                                        thoughts="Dispatch circuit open after repeated failures and no local sidecar available. Deferred 30s.",
                                    )
                                    try:
                                        await self._append_and_broadcast(event_id, cb_turn)
                                        await self._emit_executive_pulse(event_id, [("dispatcher:paused", "system")])
                                    except Exception:
                                        logger.debug("Dispatcher turn write failed for %s, continuing", event_id)
                                    await self._defer_event_safely(
                                        event_id, 30, "Ephemeral circuit breaker, no local sidecar",
                                    )
                                    return
                                else:
                                    self._ephemeral_provisioner.record_dispatch_sidecar_fallback()
                                    logger.info("Ephemeral circuit breaker tripped for %s -- falling back to sidecar", event_id)
                            elif provision_result == INFRA_SENTINEL:
                                self._ephemeral_provisioner.record_dispatch_infra_fail()
                                infra_wait = int(os.getenv("EPHEMERAL_INFRA_DEFER_SEC", "120"))
                                logger.info("Deferring %s for %ds: Tekton infrastructure unavailable", event_id, infra_wait)
                                paused_turn = ConversationTurn(
                                    turn=0,
                                    actor="dispatcher",
                                    action="paused",
                                    thoughts=f"Infrastructure temporarily unavailable. Event deferred {infra_wait}s based on recovery baseline. This is not related to your event's work.",
                                )
                                try:
                                    await self._append_and_broadcast(event_id, paused_turn)
                                    await self._emit_executive_pulse(event_id, [("dispatcher:paused", "system")])
                                except Exception:
                                    logger.debug("Dispatcher turn write failed for %s, continuing", event_id)
                                await self._defer_event_safely(
                                    event_id, infra_wait, "Tekton infrastructure unavailable",
                                )
                                return
                            else:
                                agent_id_override = provision_result.agent_id
                                self._ephemeral_provisioner.record_dispatch_success(time.time() - _spawn_start)
                                try:
                                    conn_turn = ConversationTurn(
                                        turn=0,
                                        actor="dispatcher",
                                        action="connected",
                                        thoughts=f"Agent {agent_name} registered. Executing your task.",
                                    )
                                    await self._append_and_broadcast(event_id, conn_turn)
                                    await self._emit_executive_pulse(event_id, [("dispatcher:connected", "system")])
                                except Exception:
                                    logger.debug("Dispatcher turn write failed for %s, continuing", event_id)

                    if agent_id_override is None:
                        await self.write_event_to_volume(event_id, agent_name)

                    # Ground truth for the model/effort gate is agent_id_override, NOT
                    # is_ephemeral_dispatch -- the latter is computed early (L3203) and
                    # diverges from reality after circuit-breaker fallback (flag=True but
                    # dispatch goes to local sidecar) or MMC overflow (flag=False but
                    # dispatch is genuinely ephemeral). agent_id_override is only set
                    # above on successful ephemeral registration.
                    if agent_id_override is not None:
                        dispatch_model = _ROLE_MODEL_MAP.get(agent_name, "claude-sonnet-5-6")
                        dispatch_effort = effort or _ROLE_EFFORT_MAP.get(agent_name, "")
                    else:
                        dispatch_model = ""
                        dispatch_effort = effort

                    meta = DispatchMeta()
                    tok_scope, tok_team, tok_email = _event_token_tenant(evt)
                    try:
                        result, session_id = await dispatch_to_agent(
                            registry=registry,
                            bridge=bridge,
                            role=agent_name,
                            event_id=event_id,
                            task=task,
                            on_progress=on_progress,
                            on_huddle=on_huddle,
                            agent_id=agent_id_override,
                            session_id=resume_session_id,
                            event_md_path=event_md_path,
                            mode=mode,
                            model=dispatch_model,
                            effort=dispatch_effort,
                            work_style=work_style,
                            team_id=tok_team,
                            meta_out=meta,
                            workspace_scope=tok_scope,
                            created_by_email=tok_email,
                        )
                    except asyncio.CancelledError:
                        if self._shutting_down and getattr(meta, "salvaged_callback", None):
                            try:
                                await asyncio.shield(
                                    self._persist_agent_result_on_shutdown(
                                        event_id,
                                        agent_name,
                                        None,
                                        None,
                                        evt,
                                        mode,
                                        poisoned=bool(getattr(meta, "poisoned", False)),
                                        salvaged_callback=meta.salvaged_callback,
                                        is_wake=False,
                                    )
                                )
                            except BaseException as exc:
                                logger.warning(
                                    "shutdown: failed to persist salvaged callback for %s/%s: %s",
                                    event_id, agent_name, exc,
                                )
                        raise
                    except (RedisError, TimeoutError, OSError) as exc:
                        if self._shutting_down:
                            logger.info("shutdown: suppressing token-store error handling for %s/%s", event_id, agent_name)
                            logger.debug("shutdown: suppressing exception for %s/%s: %s", event_id, agent_name, exc, exc_info=True)
                            return
                        if parallel:
                            logger.warning(
                                "Parallel dispatch_to_agent token store error for %s/%s (%s) -- skipping defer",
                                event_id, agent_name, type(exc).__name__,
                            )
                            return
                        logger.warning(
                            "dispatch_to_agent token store error for %s (%s) -- deferring with backoff",
                            event_id, type(exc).__name__,
                        )
                        self._release_task_state(event_id)
                        await self._clear_deferred_on_agent_completion(event_id)
                        streak = self._agent_error_streak.get(event_id, 0) + 1
                        self._agent_error_streak[event_id] = streak
                        backoff = min(300, AGENT_ERROR_BACKOFF_SECONDS * streak)
                        await self._defer_event_safely(
                            event_id, backoff, f"Task token store unavailable ({type(exc).__name__})",
                        )
                        return
                    if self._shutting_down:
                        await self._persist_agent_result_on_shutdown(
                            event_id,
                            agent_name,
                            result,
                            session_id,
                            evt,
                            mode,
                            poisoned=bool(getattr(meta, "poisoned", False)),
                            salvaged_callback=getattr(meta, "salvaged_callback", None),
                        )
                        logger.info("shutdown: suppressing post-dispatch actions for %s/%s", event_id, agent_name)
                        return
                    if getattr(meta, "poisoned", False):
                        await self._handle_poisoned_result(event_id, agent_name, result, meta, parallel=parallel)
                        return
                else:
                    logger.warning(f"Registry/Bridge not available, falling back to legacy for {agent_name}")
                    if not agent:
                        logger.error(f"No agent class for {agent_name} in legacy mode, cannot dispatch")
                        return
                    async with self._agent_locks[agent_name]:
                        result, session_id = await agent.process(
                            event_id=event_id, task=task, event_md_path=event_md_path,
                            on_progress=on_progress, mode=mode,
                            session_id=resume_session_id,
                            work_style=work_style,
                        )
            else:
                if not agent:
                    logger.error(f"No agent class for {agent_name} in legacy mode, cannot dispatch")
                    return
                async with self._agent_locks[agent_name]:
                    result, session_id = await agent.process(
                        event_id=event_id,
                        task=task,
                        event_md_path=event_md_path,
                        on_progress=on_progress,
                        mode=mode,
                        session_id=resume_session_id,
                        work_style=work_style,
                    )

            if self._shutting_down:
                await self._persist_agent_result_on_shutdown(
                    event_id,
                    agent_name,
                    result,
                    session_id,
                    evt,
                    mode,
                    poisoned=False,
                )
                logger.info("shutdown: suppressing post-dispatch actions for %s/%s", event_id, agent_name)
                return
            if result == RETRYABLE_SENTINEL:
                if hasattr(self, "_poison_recycle_until") and event_id in self._poison_recycle_until and time.monotonic() < self._poison_recycle_until[event_id]:
                    if not parallel:
                        self._release_task_state(event_id)
                    return
                if parallel:
                    logger.warning(f"Parallel agent {agent_name} returned retryable error for {event_id}; skipping defer_event")
                    return
                logger.info(f"Retryable error for {event_id}, deferring event")
                try:
                    retry_turn = ConversationTurn(
                        turn=0,
                        actor="dispatcher",
                        action="paused",
                        thoughts="Agent disconnected (retryable). Event deferred 30s for reconnection.",
                    )
                    await self._append_and_broadcast(event_id, retry_turn)
                    await self._emit_executive_pulse(event_id, [("dispatcher:paused", "system")])
                except Exception:
                    logger.debug("Dispatcher turn write failed for %s, continuing", event_id)
                self._release_task_state(event_id)
                await self._clear_deferred_on_agent_completion(event_id)
                await self._defer_event_safely(
                    event_id, 30, "Agent returned retryable error",
                )
                return

            # Track session + mode for follow-ups -- clear on failure to prevent corrupted resume loops
            result_str_check = str(result).strip() if result else ""
            is_error_result = result_str_check.startswith("Error:") or not result_str_check
            if not is_error_result and not parallel:
                self._agent_error_streak.pop(event_id, None)
            if session_id and not is_error_result:
                session_kw = event_session_tenant_kwargs(evt)
                try:
                    await self._get_session_store().put(
                        event_id,
                        agent_name,
                        session_id,
                        mode=mode or "",
                        **session_kw,
                    )
                except RedisError as exc:
                    logger.warning(
                        "Failed to persist session for %s/%s (%s)",
                        event_id, agent_name, type(exc).__name__,
                    )
            elif is_error_result:
                await self._clear_agent_session(event_id, agent_name)
                logger.info(f"Cleared corrupted session for {agent_name} on {event_id}")
            # Lock released -- Brain continues freely

            if is_error_result and result_str_check:
                if parallel:
                    await self._write_terminal_turn(
                        event_id, agent_name, "error", _sanitize_error_text(result_str_check),
                        parallel=True,
                    )
                    return
                # Circuit breaker (codereview PR #192 HIGH finding): an unconditional
                # immediate re-enqueue here loops forever against a deterministically
                # failing agent (error -> enqueue -> dispatch -> error). Give one
                # immediate retry, then back off, then trip the breaker and close --
                # mirrors the cap-then-close-as-error idiom in _handle_orphan_blank_event.
                streak = self._agent_error_streak.get(event_id, 0) + 1
                self._agent_error_streak[event_id] = streak
                await self._write_terminal_turn(
                    event_id, agent_name, "error", _sanitize_error_text(result_str_check),
                    parallel=False,
                )
                if streak >= MAX_AGENT_ERROR_STREAK:
                    self._agent_error_streak.pop(event_id, None)
                    logger.error(
                        f"Agent {agent_name} circuit-broken for {event_id} after "
                        f"{streak} consecutive error results"
                    )
                    await self._close_and_broadcast(
                        event_id,
                        f"Agent {agent_name} failed {streak} consecutive times without "
                        f"recovering. Closing to stop the retrigger loop.",
                        close_reason="error",
                    )
                    return
                await self._clear_deferred_on_agent_completion(event_id)
                if streak == 1:
                    await self._reenqueue_if_open(event_id)
                else:
                    backoff = AGENT_ERROR_BACKOFF_SECONDS * (streak - 1)
                    await self._defer_event_safely(
                        event_id, backoff, f"Agent error retry backoff (streak={streak})",
                    )
                return

            # Parse result -- check for structured responses (question, agent_busy)
            # Note: unreachable in message mode (team_send_results blocked by MCP notInModes,
            # so callbackResult is null and stdout is plain text, never structured JSON).
            try:
                result_data = json.loads(result)
                if isinstance(result_data, dict):
                    if result_data.get("type") == "question":
                        await self._finalize_agent_turn(
                            event_id, agent_name, "question",
                            result_data.get("message", ""),
                            requesting_agent=result_data.get("requestingAgent", ""),
                            parallel=parallel,
                        )
                        return

                    if result_data.get("type") == "agent_busy":
                        logger.warning(f"Agent {agent_name} busy for {event_id}, returning to Brain")
                        await self._finalize_agent_turn(
                            event_id, agent_name, "busy",
                            result_data.get("message", f"{agent_name} is busy after retries"),
                            parallel=parallel,
                        )
                        return
            except (json.JSONDecodeError, TypeError):
                pass  # Not a JSON question, treat as regular result
            result_str = str(result).strip() if result else ""
            
            if not result_str:
                logger.warning(f"Agent {agent_name} returned EMPTY result for {event_id}")
                await self._finalize_agent_turn(
                    event_id, agent_name, "error",
                    "Agent returned empty response (Gemini CLI produced no output). May need retry.",
                    parallel=parallel,
                )
                return

            if mode == "message":
                has_deliverable = (
                    result_str.lstrip().startswith("---")
                    or len(result_str) > 100
                )
                if not has_deliverable:
                    logger.info(
                        f"Message-mode task completed: {agent_name} for {event_id} "
                        f"(no deliverable, content delivered via progress)"
                    )
                    if not parallel:
                        self._release_task_state(event_id)
                        await self._clear_deferred_on_agent_completion(event_id)
                    self._last_processed[event_id] = time.time()
                    if routing_turn_num:
                        await self.blackboard.mark_turn_status(
                            event_id, routing_turn_num, MessageStatus.EVALUATED
                        )
                        await self._broadcast_status_update(
                            event_id, "evaluated", turns=[routing_turn_num],
                        )
                    await self.blackboard.stamp_event(event_id, last_completed_at=time.time())
                    return
                logger.info(
                    f"Message-mode task completed with deliverable: {agent_name} for {event_id} "
                    f"({len(result_str)} chars -- writing result turn)"
                )

            is_cancel = result_str == "Cancelled by Brain"
            await self._append_agent_deliverable_turn(event_id, agent_name, result_str, is_cancel=is_cancel)

            if not parallel:
                self._release_task_state(event_id)

            if is_cancel:
                return

            if not parallel:
                await self._clear_deferred_on_agent_completion(event_id)

            if routing_turn_num:
                await self.blackboard.mark_turn_status(
                    event_id, routing_turn_num, MessageStatus.EVALUATED
                )
                await self._broadcast_status_update(
                    event_id, "evaluated", turns=[routing_turn_num],
                )

            await self.blackboard.stamp_event(event_id, last_completed_at=time.time())

            self._last_processed[event_id] = time.time()

            if not await self._is_event_closed(event_id) and self._scheduler:
                self._scheduler.enqueue(event_id)
            else:
                logger.info(f"Skipping re-entry for {event_id}: event closed while agent ran")

        except Exception as e:
            if self._shutting_down:
                logger.info("shutdown: suppressing agent error handling for %s/%s", event_id, agent_name)
                logger.debug("shutdown: suppressing exception for %s/%s: %s", event_id, agent_name, e, exc_info=True)
                return
            logger.error(f"Agent task failed: {agent_name} for {event_id}: {e}", exc_info=True)
            turn = ConversationTurn(
                turn=(await self._next_turn_number(event_id)),
                actor=agent_name,
                action="error",
                thoughts=f"Agent execution failed: {_sanitize_error_text(e)}",
            )
            await self._append_and_broadcast(event_id, turn)
            if not parallel:
                self._release_task_state(event_id)
                await self._clear_deferred_on_agent_completion(event_id)
            if routing_turn_num:
                await self.blackboard.mark_turn_status(
                    event_id, routing_turn_num, MessageStatus.EVALUATED
                )
            self._last_processed[event_id] = time.time()

            # Re-evaluate (skip if event was closed concurrently)
            if not await self._is_event_closed(event_id) and self._scheduler:
                self._scheduler.enqueue(event_id)

        finally:
            if sema_acquired and self._dispatch_semaphore:
                self._dispatch_semaphore.release()
            # Safety net -- only clean up if _active_tasks still holds OUR task.
            # Re-entry (process_event) may have created a NEW task; don't clobber it.
            # Parallel message tasks never own event state -- skip unconditionally.
            if not parallel and self._active_tasks.get(event_id) is current_task:
                self._release_task_state(event_id)
            # Note: durable agent sessions are NOT cleaned here -- sessions persist across
            # task invocations for Phase 2 follow-ups. Cleaned in cancel/close paths.

    # =========================================================================
    # Broadcast Helpers
    # =========================================================================

    async def _append_turns_and_broadcast(
        self, event_id: str, turns: list[ConversationTurn], *, batch_ctx: Any = None
    ) -> bool:
        """Atomically persist and broadcast a batch of turns."""
        if not turns:
            return True

        injected = False
        if batch_ctx is not None and not getattr(batch_ctx, "_injected", False):
            first = turns[0]
            carries_fc = bool(first.response_parts) and any(
                p.get("functionCall") for p in first.response_parts
            )
            is_pure_grounding = first.waitingFor == "google_web_search" and not carries_fc
            if not is_pure_grounding and first.action != "triage":
                if getattr(batch_ctx, "_batch_size", None) is not None:
                    first.batch_size = batch_ctx._batch_size
                if getattr(batch_ctx, "_batch_index", None) is not None:
                    first.batch_index = batch_ctx._batch_index
                injected = True

        append_turns_fn = getattr(self.blackboard, "append_turns", None)
        import inspect
        can_batch = callable(append_turns_fn) and inspect.iscoroutinefunction(append_turns_fn)

        if can_batch:
            assigned = await append_turns_fn(event_id, turns)
            if not assigned:
                logger.warning("append_turns failed for %s", event_id)
                return False
            if injected:
                batch_ctx._injected = True
            for t in turns:
                await self._broadcast_turn(event_id, t)
            
            try:
                from ..dependencies import get_registry_and_bridge
                registry, _ = get_registry_and_bridge()
                if registry:
                    agent_conn = await registry.get_by_event(event_id)
                    if agent_conn and agent_conn.ws:
                        for t in turns:
                            if t.actor != agent_conn.current_role:
                                await agent_conn.ws.send_json({
                                    "type": "blackboard_update",
                                    "event_id": event_id,
                                    "turn": strip_binary_turn_payloads(t.model_dump()),
                                    "event_status": "active",
                                    "total_turns": t.turn,
                                })
            except Exception:
                pass
            return True
        else:
            success = True
            for t in turns:
                assigned_turn = await self._append_and_broadcast(event_id, t)
                if not assigned_turn:
                    success = False
                    break
            if success and injected:
                batch_ctx._injected = True
            return success

    async def _append_and_broadcast(
        self, event_id: str, turn: ConversationTurn, event: "EventDocument | None" = None
    ) -> int:
        """Persist turn to Redis, broadcast to dashboard/Slack, push to working agent sidecar.

        Returns the atomically assigned turn number, or 0 if the event
        was not found (fail-closed: broadcast is skipped).
        """
        try:
            from ..utils.attachment_limits import AttachmentValidationError
            assigned = await self.blackboard.append_turn(event_id, turn)
        except AttachmentValidationError as exc:
            logger.warning("append_turn failed for %s: %s", event_id, exc)
            return 0
        if assigned == 0:
            logger.warning("append_turn returned 0 for %s (event missing or closed); skipping broadcast", event_id)
            return 0
        await self._broadcast_turn(event_id, turn)
        try:
            from ..dependencies import get_registry_and_bridge
            registry, _ = get_registry_and_bridge()
            if registry:
                agent_conn = await registry.get_by_event(event_id)
                if agent_conn and agent_conn.ws and turn.actor != agent_conn.current_role:
                    status = event.status.value if event else "active"
                    total = len(event.conversation) + 1 if event else 0
                    await agent_conn.ws.send_json({
                        "type": "blackboard_update",
                        "event_id": event_id,
                        "turn": strip_binary_turn_payloads(turn.model_dump()),
                        "event_status": status,
                        "total_turns": total,
                    })
        except Exception:
            pass
        return assigned

    async def _broadcast_turn(self, event_id: str, turn: ConversationTurn) -> None:
        """Broadcast a conversation turn to all channels (WS, Slack, etc.)."""
        await self._broadcast({
            "type": "turn",
            "event_id": event_id,
            "turn": turn.model_dump(),
        })

    async def _broadcast_status_update(
        self, event_id: str, status: str, turns=None,
    ) -> None:
        """Broadcast message status change to UI.

        Args:
            event_id: Event ID
            status: "delivered" or "evaluated"
            turns: list of ConversationTurn objects, list of int turn numbers,
                   or None for "all"
        """
        if turns is None:
            turn_list = "all"
        elif turns and hasattr(turns[0], "turn"):
            turn_list = [t.turn for t in turns]
        else:
            turn_list = turns  # Already int list
        await self._broadcast({
            "type": "message_status",
            "event_id": event_id,
            "status": status,
            "turns": turn_list,
        })

    def clear_waiting(self, event_id: str) -> None:
        """Clear the wait_for_user state for an event (called when user responds)."""
        self._waiting_for_user.pop(event_id, None)
        self._idle_timeout.cancel(event_id)
        self._routing_depth.pop(event_id, None)  # Reset depth on user interaction
        self._response_emitted_for.discard(event_id)

    async def resume_if_parked(self, event_id: str) -> bool:
        """Resume a waiting_approval event back to active. Returns True if resumed."""
        event = await self.blackboard.get_event(event_id)
        if not event or event.status != EventStatus.WAITING_APPROVAL:
            return False
        pending_turn_nums = {
            t.turn for t in event.conversation if getattr(t, "pendingApproval", False)
        }
        await self.blackboard.resume_from_approval(event_id)
        if pending_turn_nums:
            try:
                updated = await self.blackboard.get_event(event_id)
                if updated:
                    for t in updated.conversation:
                        if t.turn in pending_turn_nums:
                            await self._broadcast({"type": "turn_updated", "event_id": event_id, "turn": t.model_dump()})
            except Exception as e:
                logger.error(f"Failed to broadcast swept turns in resume_if_parked: {e}")
        if self._scheduler:
            self._scheduler.enqueue(event_id)
        await self._broadcast({
            "type": "event_status_changed",
            "event_id": event_id,
            "status": EventStatus.ACTIVE.value,
        })
        logger.info(f"Resumed parked event {event_id} -- re-enqueued")
        return True

    async def complete_approval_resume(self, event_id: str, updated_request_turn, user_turn) -> None:
        try:
            self.clear_waiting(event_id)
            self.clear_jarvis_wait(event_id)
            self.clear_hold_watch(event_id)

            if updated_request_turn:
                await self._broadcast({
                    "type": "turn_updated",
                    "event_id": event_id,
                    "turn": updated_request_turn.model_dump(),
                })
            if user_turn:
                await self._broadcast({
                    "type": "turn",
                    "event_id": event_id,
                    "turn": user_turn.model_dump(),
                })
            await self._broadcast({
                "type": "event_status_changed",
                "event_id": event_id,
                "status": EventStatus.ACTIVE.value,
            })
        except Exception as exc:
            logger.warning("complete_approval_resume cleanup/broadcast failed for %s: %s", event_id, exc)
        finally:
            self.enqueue_for_processing(event_id)

    def enqueue_for_processing(self, event_id: str) -> bool:
        """Enqueue event for immediate reconciliation. Safe no-op if already pending/inflight."""
        if self._scheduler:
            return self._scheduler.enqueue(event_id)
        return False

    def clear_hold_watch(self, event_id: str) -> None:
        """Clear hold_watch state. Called by LiveAPIAdapter on JARVIS message wake."""
        self._hold_watch_events.pop(event_id, None)
        self._hold_watch_park_time.pop(event_id, None)

    def clear_jarvis_wait(self, event_id: str) -> None:
        """Public facade for _clear_jarvis_wait. Satisfies BrainLifecyclePort."""
        self._clear_jarvis_wait(event_id)

    def _clear_brain_poison_state(self, event_id: str) -> None:
        if hasattr(self, "_poison_recycle_count"):
            self._poison_recycle_count.pop(event_id, None)
        if hasattr(self, "_poison_recycle_until"):
            self._poison_recycle_until.pop(event_id, None)
        if hasattr(self, "_poisoned_pods_seen"):
            self._poisoned_pods_seen.pop(event_id, None)

    def cleanup_jarvis_event_state(self, event_id: str) -> None:
        """Release all in-memory JARVIS wait/stabilization state and cached anchor for a closing or stale event."""
        _clear_recall_pulses(self, event_id)
        _clear_recall_emitted(self, event_id)
        self._clear_brain_poison_state(event_id)
        self._clear_jarvis_wait(event_id)
        self._jarvis_wait_count.pop(event_id, None)
        self._jarvis_recovery_rounds.pop(event_id, None)
        anchors = getattr(self, "_frozen_anchors", None)
        if isinstance(anchors, dict):
            anchors.pop(event_id, None)

    # -- BrainIntrospectionPort methods --

    def is_task_running(self, event_id: str) -> bool:
        """True if an agent task is actively running for this event."""
        task = self._active_tasks.get(event_id)
        return task is not None and not task.done()

    def is_waiting_for_user(self, event_id: str) -> bool:
        """True if this event is currently parked waiting for user input."""
        return event_id in self._waiting_for_user

    def last_processed_time(self, event_id: str) -> float:
        """Timestamp of last processing for this event. Returns current time if unknown."""
        return self._last_processed.get(event_id, time.time())

    def get_system_stability_snapshot(self) -> dict:
        """Return hexagonal system stability metrics (strictly synchronous for BrainIntrospectionPort)."""
        from .llm import get_quota_registry
        all_stats = get_quota_registry().get_all_stats()
        g_stats = all_stats["global"]
        active_tasks = getattr(self, "_active_tasks", {})
        sources = getattr(self, "_active_event_sources", {})
        waiting_user = getattr(self, "_waiting_for_user", {})
        active_wip = sum(
            1 for eid, t in active_tasks.items()
            if not t.done()
            and sources.get(eid, "") not in AUTOMATED_WIP_EXCLUDED_SOURCES
            and eid not in waiting_user
        )
        return {
            "tokens_used_60s": g_stats.get("tokens_used_60s", 0),
            "tpm_limit": g_stats.get("tpm_limit", 0),
            "tokens_remaining": g_stats.get("tokens_remaining", 0),
            "utilization_pct": g_stats.get("utilization_pct", 0.0),
            "peak_pool_utilization_pct": g_stats.get("peak_pool_utilization_pct", 0.0),
            "active_reservations": g_stats.get("active_reservations", 0),
            "high_priority_waiters": g_stats.get("high_priority_waiters", 0),
            "pools": {
                k: {
                    "tokens_used_60s": v["tokens_used_60s"],
                    "tpm_limit": v["tpm_limit"],
                    "utilization_pct": v["utilization_pct"],
                }
                for k, v in all_stats["pools"].items()
            },
            "pending_jarvis_events": self.pending_jarvis_event_ids(),
            "pending_stabilization_events": self.pending_stabilization_event_ids(),
            "active_wip": active_wip,
        }

    def has_jarvis_waiters(self) -> bool:
        """True if any event is in an ordinary wait_for_jarvis wait.

        Stabilization handoffs are excluded: they are FRIDAY->JARVIS watches that last up to 180s, and
        counting them would make JARVIS's create_system_review fail with "FRIDAY is waiting for your response".
        """
        return any(eid not in self._stabilization_waits for eid in self._waiting_for_jarvis)

    def pending_jarvis_event_ids(self) -> list[str]:
        """Event IDs currently waiting for JARVIS response."""
        return list(self._waiting_for_jarvis.keys())

    def get_skill_loader(self) -> "BrainSkillLoader | None":
        """Access the BrainSkillLoader instance (may be None if loading failed)."""
        return self._skill_loader

    # -- Public facades for main.py / routes/ wiring --

    async def broadcast(self, message: dict) -> None:
        """Public facade for _broadcast. Used by main.py + nightwatcher wiring."""
        await self._broadcast(message)

    def set_live_adapter(self, adapter: JarvisPeerPort | None) -> None:
        """Set the JARVIS LiveAPIAdapter reference."""
        self._live_adapter = adapter

    def set_ephemeral_provisioner(self, provisioner) -> None:
        """Set the EphemeralProvisioner reference."""
        self._ephemeral_provisioner = provisioner

    def get_ephemeral_provisioner(self):
        """Get the EphemeralProvisioner reference (may be None)."""
        return self._ephemeral_provisioner

    def set_headhunter_close_signal(self, signal: asyncio.Event) -> None:
        """Set the headhunter shutdown signal."""
        self._headhunter_close_signal = signal

    def get_incident_adapter(self):
        """Return the injected incident adapter (set by main.py at boot)."""
        return self._incident_adapter

    def get_staleness_guard_metrics(self) -> list[dict]:
        """Return StalenessGuard trigger metrics for /flow endpoint."""
        if not self._scheduler:
            return []
        from ..scheduling.triggers import StalenessGuard
        return [
            t.metrics() for t in self._scheduler._triggers
            if isinstance(t, StalenessGuard)
        ]

    def get_active_subscription_count(self) -> int:
        """Return active StateWatcher subscription count for /flow endpoint."""
        if not self._state_watcher:
            return 0
        return self._state_watcher.active_count

    async def count_global_wip(self, include_new: bool = False) -> int:
        """Public facade for _count_global_wip."""
        return await self._count_global_wip(include_new=include_new)

    def has_subscription(self, event_id: str) -> bool:
        """Check if StateWatcher has an active subscription for this event."""
        if self._state_watcher:
            return self._state_watcher.has_subscription(event_id)
        return False

    def cancel_subscription(self, event_id: str) -> None:
        """Cancel StateWatcher subscription for this event."""
        if self._state_watcher:
            self._state_watcher.cancel(event_id)

    def clear_cycle_id(self, event_id: str) -> None:
        """Remove the cycle ID tracking for this event."""
        self._cycle_id_for_event.pop(event_id, None)

    async def append_and_broadcast(
        self, event_id: str, turn: ConversationTurn, event: "EventDocument | None" = None
    ) -> int:
        """Public facade for _append_and_broadcast."""
        return await self._append_and_broadcast(event_id, turn, event)

    async def next_turn_number(self, event_id: str) -> int:
        """Public facade for _next_turn_number."""
        return await self._next_turn_number(event_id)

    async def close_jarvis_meta_event(self, event_id: str) -> None:
        """Called by adapter on stream teardown. Routes to _close_and_broadcast."""
        try:
            event = await self.blackboard.get_event(event_id)
            if event and event.source == "jarvis":
                await self._close_and_broadcast(
                    event_id, "Stream teardown", close_reason="stream_close",
                )
        finally:
            if self._active_meta_event_id == event_id:
                self._active_meta_event_id = None

    def register_channel(self, channel_broadcast: BroadcastPort) -> None:
        """Register an additional broadcast target (e.g., Slack, Dashboard WS)."""
        self._broadcast_targets.append(channel_broadcast)

    async def list_connected_agents(self) -> list[dict]:
        """Public accessor for connected agent status. Used by SlackChannel Home tab."""
        from ..dependencies import get_registry_and_bridge
        registry, _ = get_registry_and_bridge()
        if registry:
            return await registry.list_agents()
        return []

    async def _broadcast(self, message: dict) -> None:
        """Fan out a message to all registered broadcast targets (WS, Slack, etc.)."""
        for target in self._broadcast_targets:
            try:
                await target(message)
            except Exception as e:
                logger.warning(f"Broadcast target failed: {e}")

    @staticmethod
    def _is_transient_llm_error_turn(turn: "ConversationTurn | dict | None") -> bool:
        """True if ``turn`` is a brain.error turn whose text describes a transient LLM/quota failure."""
        return _classify_transient_llm_error_turn(turn)

    def pending_stabilization_event_ids(self) -> list[str]:
        """Events in an active FRIDAY->JARVIS stabilization handoff (excludes normal wait_for_jarvis waits)."""
        return list(self._stabilization_waits.keys())

    async def _send_stability_telemetry(self, event_id: str) -> None:
        """Best-effort telemetry tick to JARVIS. Never raises (CancelledError excepted)."""
        send = getattr(self._live_adapter, "send_stability_telemetry", None)
        if send is None:
            return
        try:
            await send(event_id, self.get_system_stability_snapshot())
        except Exception as e:
            logger.warning("Stability telemetry delivery failed for %s (non-fatal): %s", event_id, e)

    async def _jarvis_stabilization_loop(
        self, event_id: str, timeout_s: float = _STABILIZATION_HANDOFF_TIMEOUT_S,
    ) -> None:
        """Telemetry ticker + TTL for one stabilization handoff.

        Exits silently when the wait is cleared early (JARVIS wake / close / cancel). Only a genuine
        timeout (or an unexpected internal error) clears the wait, appends a defer turn and re-enqueues.
        """
        me = asyncio.current_task()
        exit_reason: str | None = None  # "timeout" | "error"; None = early wake / cancel (nothing to do)
        owns_wait = False
        try:
            deadline = time.monotonic() + timeout_s
            while True:
                if self._jarvis_wait_tasks.get(event_id) is not me or event_id not in self._stabilization_waits:
                    return
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    exit_reason = "timeout"
                    break
                await asyncio.sleep(min(_STABILIZATION_TELEMETRY_INTERVAL_S, remaining))
                if self._jarvis_wait_tasks.get(event_id) is not me or event_id not in self._stabilization_waits:
                    return
                if deadline - time.monotonic() <= 0:
                    exit_reason = "timeout"
                    break
                await self._send_stability_telemetry(event_id)
        except asyncio.CancelledError:
            if self._jarvis_wait_tasks.get(event_id) is me:
                self._stabilization_waits.pop(event_id, None)
                self._waiting_for_jarvis.pop(event_id, None)
            return
        except Exception as e:
            logger.warning("Stabilization loop for %s failed unexpectedly: %s", event_id, e, exc_info=True)
            exit_reason = "error"
        finally:
            # Synchronous cleanup (no await): only the task that still owns the registry entry may clear it,
            # so a stale loop never clobbers a newer round's wait.
            if self._jarvis_wait_tasks.get(event_id) is me:
                owns_wait = True
                self._jarvis_wait_tasks.pop(event_id, None)
                if exit_reason is not None:
                    self._stabilization_waits.pop(event_id, None)
                    self._waiting_for_jarvis.pop(event_id, None)

        if exit_reason is None or not owns_wait:
            return

        if exit_reason == "timeout":
            note = f"JARVIS stabilization watch window elapsed ({timeout_s:g}s); resuming event evaluation after cooldown."
        else:
            note = "JARVIS stabilization watch aborted after an internal error; resuming event evaluation."
        wake_turn = ConversationTurn(turn=0, actor="dispatcher", action="defer", thoughts=note)
        try:
            assigned = await self._append_and_broadcast(event_id, wake_turn)
        except asyncio.CancelledError:
            return
        except Exception as e:
            logger.warning("Stabilization TTL wake append failed for %s: %s", event_id, e)
            assigned = -1  # persistence failed, but the event must still be re-evaluated
        if assigned == 0:
            logger.info("Stabilization wake for %s skipped: event missing or closed", event_id)
            return
        if assigned == -1:
            try:
                if await self._is_event_closed(event_id):
                    logger.info("Stabilization wake fallback for %s skipped: event closed", event_id)
                    return
            except Exception:
                pass
        self.enqueue_for_processing(event_id)

    async def _handoff_transient_error_to_jarvis(self, event_id: str, summary: str, snapshot: dict) -> bool:
        """Park an event in a bounded JARVIS stabilization watch instead of escalating to a human.

        Returns True when the scan must NOT escalate this cycle (handoff in place, or the event is
        gone); False when the round cap (_STABILIZATION_MAX_ROUNDS) is exhausted and the caller
        should fall through to normal human escalation.
        """
        rounds = self._jarvis_recovery_rounds.get(event_id, 0) + 1
        if rounds > _STABILIZATION_MAX_ROUNDS:
            logger.info(
                "Stabilization handoff round cap (%d) exhausted for %s; falling through to human escalation",
                _STABILIZATION_MAX_ROUNDS, event_id,
            )
            return False

        wait_turn = ConversationTurn(
            turn=0,
            actor="brain",
            action="wait",
            waitingFor="jarvis",
            thoughts=(
                f"Transient LLM/quota saturation detected ({summary}). "
                f"Handing off to JARVIS stabilization watch (round {rounds}/{_STABILIZATION_MAX_ROUNDS})."
            ),
        )
        try:
            assigned = await self._append_and_broadcast(event_id, wait_turn)
        except Exception as e:
            logger.warning("Stabilization handoff append failed for %s: %s", event_id, e)
            return False
        if assigned == 0:
            logger.info("Stabilization handoff skipped for %s: event missing or closed", event_id)
            return True

        # Register the wait BEFORE the peer is told, so a fast [STABILIZATION WAKE] reply is recognised.
        self._jarvis_recovery_rounds[event_id] = rounds
        token = time.time()
        self._clear_jarvis_wait(event_id)  # drop any previous timer/wait for this event
        self._waiting_for_jarvis[event_id] = token
        self._stabilization_waits[event_id] = token

        handed_off = False
        try:
            adapter = self._live_adapter
            if adapter is not None and adapter.is_operational_peer_ready():
                handed_off = bool(await adapter.request_stabilization_watch(event_id, summary, snapshot))
        except Exception as e:
            logger.warning("Stabilization watch request failed for %s (60s fallback): %s", event_id, e)
        finally:
            # Re-validate after the await: a fast reply, close or newer round may have replaced our wait.
            if self._stabilization_waits.get(event_id) == token and event_id not in self._jarvis_wait_tasks:
                timeout_s = _STABILIZATION_HANDOFF_TIMEOUT_S if handed_off else _STABILIZATION_FALLBACK_TIMEOUT_S
                logger.info(
                    "Stabilization handoff registered for %s (round=%d/%d, peer_delivered=%s, timeout_s=%g)",
                    event_id, rounds, _STABILIZATION_MAX_ROUNDS, handed_off, timeout_s,
                )
                self._jarvis_wait_tasks[event_id] = asyncio.create_task(
                    self._jarvis_stabilization_loop(event_id, timeout_s=timeout_s)
                )
        return True

    async def _escalate_to_human(
        self, event_id: str, event: EventDocument, nudge_count: int, idle_seconds: float,
    ) -> None:
        """Escalate an idle event to a human after max automated nudges.

        Sets wait_for_user and DMs the resolved maintainer via Slack.
        No force-close -- the human decides what to do.
        """
        idle_min = int(idle_seconds // 60)

        resolved_emails = resolve_maintainer_emails(event, prefer_slack_user=True)
        email = resolved_emails[0] if resolved_emails else None

        escalation_msg = (
            f"Event `{event_id}` has been idle for {idle_min} minutes after "
            f"{nudge_count} automated check-ins. Brain could not resolve. "
            f"Service: {event.service}. Please review."
        )

        # Transition to escalate phase so notify_user_slack is available
        await self._execute_function_call(
            event_id, "set_phase",
            {"phase": "escalate", "reasoning": f"Nudge cascade: {nudge_count} automated check-ins, {idle_min}m idle"},
            response_parts=None,
        )

        if email:
            await self._execute_function_call(
                event_id, "notify_user_slack",
                {"user_email": email, "message": escalation_msg},
                response_parts=None,
            )
            logger.info(f"Escalation DM sent via notify_user_slack to {email} for {event_id}")
        else:
            logger.warning(f"Escalation: no email resolved for {event_id}, wait_for_user set without DM")

        wait_turn = ConversationTurn(
            turn=(await self._next_turn_number(event_id)),
            actor="brain",
            action="wait",
            thoughts=escalation_msg,
            waitingFor="user",
        )
        await self._append_and_broadcast(event_id, wait_turn)
        self._waiting_for_user[event_id] = time.time()
        logger.warning(f"Escalating {event_id} to human after {nudge_count} nudges ({idle_min}m idle)")

    def _has_active_agent_task(self, event_id: str) -> bool:
        """True if a (non-parallel) agent worker task is currently running for this event."""
        return self.is_task_running(event_id)

    def _escalation_blocked(self, event_id: str) -> bool:
        """True if a worker task or the per-event lock became active since the scan loaded the event.

        The scan re-reads state across awaits; escalating (wait_for_user + Slack DM) on top of a live
        worker would double-escalate. Checked synchronously right before _escalate_to_human.
        """
        if self.is_task_running(event_id):
            return True
        lock = self._event_locks.get(event_id)
        return lock is not None and lock.locked()

    async def _restamp_processing_start(self, event_id: str, event: EventDocument) -> None:
        """Re-anchor processing_started_at on NEW -> ACTIVE admission.

        The first stamp happens before the WIP gate, so time spent queued in NEW would otherwise
        age the event toward the orphan reaper (180s) the moment it is admitted.
        """
        now = time.time()
        await self.blackboard.stamp_event(event_id, processing_started_at=now)
        event.processing_started_at = now

    async def _handle_orphan_blank_event(self, event_id: str, event: EventDocument) -> None:
        """Handle a blank event (no conversation) stuck in the active set.

        Uses processing_started_at (with queued_at fallback) as age anchor.
        Re-queues up to 3 times; after the cap, writes an error turn and
        force-closes. Counter is in-memory (_orphan_requeue_count).
        """
        task = self._active_tasks.get(event_id)
        if task and not task.done():
            return
        lock = self._event_locks.get(event_id)  # .get(): the defaultdict would create (and leak) an entry
        if lock is not None and lock.locked():
            return  # Brain triage/processing is in flight -- not an orphan
        anchor = event.processing_started_at or event.queued_at
        if anchor is None:
            return
        age = time.time() - anchor
        if age <= 180:
            return
        now = time.time()
        last_attempt = self._orphan_last_attempt.get(event_id, 0.0)
        if now - last_attempt < 180.0:
            return
        self._orphan_last_attempt[event_id] = now
        count = self._orphan_requeue_count.get(event_id, 0)
        if count < 3:
            await self.blackboard.redis.lpush(self.blackboard.EVENT_QUEUE, event_id)
            self._orphan_requeue_count[event_id] = count + 1
            logger.warning(
                f"Re-queued orphaned blank event {event_id} "
                f"(attempt {count + 1}/3, age={int(age)}s)"
            )
        else:
            error_turn = ConversationTurn(
                turn=(await self._next_turn_number(event_id)),
                actor="brain",
                action="error",
                thoughts="Event failed to process after 3 re-queue attempts. Force closing.",
            )
            await self._append_and_broadcast(event_id, error_turn)
            await self._close_and_broadcast(
                event_id, "Orphan: failed to process after 3 attempts.",
                close_reason="error",
            )
            self._orphan_requeue_count.pop(event_id, None)
            self._orphan_last_attempt.pop(event_id, None)
            logger.error(f"Orphan {event_id} closed after 3 failed re-queue attempts")

    def _archive_external(self) -> bool:
        """True when darwin-archivist owns persist_report + archive_event (VMER-2983).

        Strict `is True` so MagicMock blackboards in tests never flip ownership by accident.
        """
        return getattr(self.blackboard, "archive_worker_external", False) is True

    async def _close_and_broadcast(self, event_id: str, summary: str, close_reason: str = "resolved") -> None:
        """Close an event and broadcast the closure to UI."""
        event = await self.blackboard.get_event(event_id)
        if not event or event.status.value == "closed":
            self.cleanup_jarvis_event_state(event_id)
            if getattr(self, "_ephemeral_provisioner", None):
                await self._ephemeral_provisioner.clear_event_tracking(event_id)
            return
        if getattr(self, "_ephemeral_provisioner", None):
            await self._ephemeral_provisioner.terminate_agent(event_id, clear_tracking=False)
        await self.cancel_active_task(event_id, f"Event closing: {summary}")
        token_usage = None
        try:
            from .llm import get_token_meter
            token_usage = get_token_meter().drain_event(event_id)
        except Exception:
            pass
        # Tighten TOCTOU: for LLM-driven closes, re-check after task cancellation.
        # System-driven closes (duplicate, timeout, error, force_closed) bypass.
        latest = None
        if close_reason == "resolved":
            from .tool_gates import has_unevaluated_close_blocker
            latest = await self.blackboard.get_event(event_id)
            if latest and has_unevaluated_close_blocker(latest.conversation):
                logger.info("_close_and_broadcast aborted for %s: late unevaluated message", event_id)
                return
        source_event = latest or event
        pending_turn_nums = {
            t.turn for t in source_event.conversation if getattr(t, "pendingApproval", False)
        } if source_event else set()
        await self.blackboard.close_event(event_id, summary, close_reason=close_reason, token_usage=token_usage)
        if (tok_port := get_task_token_port()) is not None:
            try:
                await tok_port.revoke_event(event_id)
            except Exception as exc:
                logger.warning("Failed to revoke event tokens on close for %s (%s)", event_id, type(exc).__name__)
        if getattr(self, "_ephemeral_provisioner", None):
            await self._ephemeral_provisioner.clear_event_tracking(event_id)
        if pending_turn_nums:
            try:
                updated = await self.blackboard.get_event(event_id)
                if updated:
                    for t in updated.conversation:
                        if t.turn in pending_turn_nums:
                            await self._broadcast({"type": "turn_updated", "event_id": event_id, "turn": t.model_dump()})
            except Exception as e:
                logger.error(f"Failed to broadcast swept turns in _close_and_broadcast: {e}")
        # Persist report snapshot (non-fatal); darwin-archivist owns it when ARCHIVIST_WORKER_EXTERNAL=true
        if not self._archive_external():
            try:
                await self.blackboard.persist_report(event_id)
            except Exception as e:
                logger.warning(f"Report persistence failed for {event_id} (non-fatal): {e}")
        # Append to service ops journal (temporal memory; skip private events)
        if event:
            turns = len(event.conversation)
            if not (is_tenancy_enforced() and infer_tenant_stamp(event).workspace_scope == "private"):
                await self.blackboard.append_journal(event.service, f"[{event_id}] {summary}")
                # Invalidate journal cache for this service (immediate freshness)
                self._journal_cache.pop(event.service, None)
                self._journal_cache.pop(f"{event.service}:no_priv", None)
            # Archive to deep memory (fire-and-forget, non-blocking).
            # Re-fetch post-close: the pre-close `event` snapshot lacks the final
            # closing turns (summary, close_reason) that Archivist needs to see.
            archivist = None if self._archive_external() else self.agents.get("_archivist_memory")
            if archivist and hasattr(archivist, "archive_event"):
                closed_event = await self.blackboard.get_event(event_id)
                if closed_event:
                    asyncio.create_task(archivist.archive_event(closed_event))
        # Cancel any active state watcher subscription
        if self._state_watcher:
            self._state_watcher.cancel(event_id)
        # Clean up all per-event state to prevent memory leaks
        self._cycle_id_for_event.pop(event_id, None)
        self.clear_hold_watch(event_id)
        if event and event.source == "jarvis":
            self._active_meta_event_id = None
            if self._live_adapter and hasattr(self._live_adapter, "on_meta_event_closed"):
                self._live_adapter.on_meta_event_closed(event_id)
        self._routing_depth.pop(event_id, None)
        self._waiting_for_user.pop(event_id, None)
        self._idle_timeout.cancel(event_id)
        self._waiting_for_agent.pop(event_id, None)
        self.cleanup_jarvis_event_state(event_id)
        self._last_processed.pop(event_id, None)
        self._orphan_requeue_count.pop(event_id, None)
        self._orphan_last_attempt.pop(event_id, None)
        self._last_error_retry.pop(event_id, None)
        self._escalated_error_events.discard(event_id)
        self._thinking_bypass_time.pop(event_id, None)
        self._thinking_bypass_count.pop(event_id, None)
        self._escalated_thinking_events.discard(event_id)
        self._reasoning_by_event.pop(event_id, None)
        self._empty_output_retries.pop(event_id, None)
        self._recall_lessons.pop(event_id, None)
        self._reflex_fired_for.discard(event_id)
        self._response_emitted_for.discard(event_id)
        self._event_locks.pop(event_id, None)
        self._active_agent_for_event.pop(event_id, None)
        try:
            await self._get_session_store().clear_event(event_id)
        except RedisError as exc:
            logger.warning(
                "Failed to clear durable sessions on close for %s (%s)",
                event_id, type(exc).__name__,
            )
        self._agent_error_streak.pop(event_id, None)
        self._defer_wake_events.discard(event_id)
        self._incident_created.discard(event_id)
        self._enriched_turns = {k for k in self._enriched_turns if k[0] != event_id}
        for agent in self.agents.values():
            if hasattr(agent, 'cleanup_event'):
                agent.cleanup_event(event_id)
        await self.blackboard.record_event(
            EventType.BRAIN_EVENT_CLOSED,
            {"event_id": event_id, "service": event.service if event else "unknown"},
            narrative=f"Event {event_id} closed: {summary[:120]}",
        )
        await self._broadcast({
            "type": "event_closed",
            "event_id": event_id,
            "summary": summary,
            })
        if event and event.source == "headhunter":
            hh = self.agents.get("_headhunter")
            if hh and hasattr(hh, "process_event_feedback"):
                try:
                    await hh.process_event_feedback(event_id)
                except Exception as e:
                    logger.warning(f"Headhunter direct feedback failed (non-fatal): {e}")
            # Wake poll loop: slot opened, pick up next todo immediately
            signal = getattr(self, '_headhunter_close_signal', None)
            if signal:
                signal.set()

    # =========================================================================
    # Active Task Cancellation
    # =========================================================================

    async def cancel_active_task(self, event_id: str, reason: str = "cancelled") -> bool:
        """Cancel a running agent task for an event. Single kill path for all layers."""
        if not reason.startswith("Event closing"):
            self._clear_brain_poison_state(event_id)
        task = self._active_tasks.get(event_id)
        if not task or task.done():
            return False
        logger.warning(f"Cancelling active task for {event_id}: {reason}")

        if self._ws_mode == "reverse":
            from ..dependencies import get_registry_and_bridge
            registry, bridge = get_registry_and_bridge()
            if registry and bridge:
                await send_cancel(
                    registry, bridge, event_id,
                    role=self._active_agent_for_event.get(event_id),
                )

        task.cancel()
        try:
            await asyncio.wait_for(task, timeout=3.0)
        except (asyncio.CancelledError, asyncio.TimeoutError):
            pass
        self._release_task_state(event_id)
        try:
            await self._get_session_store().clear_event(event_id)
        except RedisError as exc:
            logger.warning(
                "Failed to clear durable sessions on cancel for %s (%s)",
                event_id, type(exc).__name__,
            )
        if (tok_port := get_task_token_port()) is not None:
            try:
                await tok_port.revoke_event(event_id)
            except Exception as exc:
                logger.warning("Failed to revoke event tokens on cancel for %s (%s)", event_id, type(exc).__name__)
        for agent in self.agents.values():
            if hasattr(agent, 'cleanup_event'):
                agent.cleanup_event(event_id)
        self._event_locks.pop(event_id, None)
        return True

    # =========================================================================
    # Domain Override (Human-initiated via UI)
    # =========================================================================

    async def enforce_domain_override(
        self, event_id: str, domain: str, reason: str, user_label: str,
    ) -> bool:
        """Human-initiated domain override (e.g. Enforce Casual UI button).

        Serializes against Brain's own tool-handler writes via per-event lock.
        Returns False (no-op) if the event is closed, not eligible (e.g. deferred
        with a live external subscription), or the lock could not be acquired
        within a bounded timeout.

        Codereview-driven fixes (all findings independently confirmed by 2+
        reviewers on this same round):
        - Query the blackboard FIRST, before touching `_event_locks`. A bare
          `.get(event_id) is None` check conflated "lock never created in this
          process" (e.g. a DEFERRED event surviving a pod restart, genuinely
          open) with "event closed and lock reclaimed" -- a false-negative 409
          for the former case (R1 finding).
        - Only ACTIVE/WAITING_APPROVAL are eligible. A DEFERRED event has a live
          StateWatcher subscription and/or pending external wake condition; a
          casual override would silently orphan that subscription behind the
          CASUAL-gate's 10-tool whitelist, which excludes refresh_gitlab_context/
          refresh_kargo_context/defer_event/close_event -- the exact tools needed
          to act on the eventual wake (C6 adversarial finding).
        - Bound the lock wait with a timeout instead of an indefinite `async with`
          -- this method can otherwise hang for the full duration of Brain's own
          LLM-cycle critical section, silently, with no client-visible signal
          (C4/C6 finding).
        - Guard the turn-write sequence: if the SECOND write (directive turn)
          fails after the FIRST succeeds, the domain is already mutated but the
          event is left half-written. Log a distinguishable CRITICAL marker and
          re-raise so the route surfaces a real 500, not a misleading 409/200
          (C4 finding).
        """
        event = await self.blackboard.get_event(event_id)
        if not event or event.status == EventStatus.CLOSED:
            logger.warning(f"enforce_domain_override: event {event_id} not found or closed")
            return False
        if event.status not in (EventStatus.ACTIVE, EventStatus.WAITING_APPROVAL):
            logger.warning(
                f"enforce_domain_override: event {event_id} status={event.status.value} "
                "not eligible (must be active or waiting_approval)"
            )
            return False
        lock = self._event_locks[event_id]  # safe: status confirmed non-closed above
        try:
            await asyncio.wait_for(lock.acquire(), timeout=15.0)
        except asyncio.TimeoutError:
            logger.warning(f"enforce_domain_override: timed out waiting for lock on {event_id}")
            return False
        try:
            # Re-check FULL eligibility inside the lock -- closes the TOCTOU window
            # between the pre-check above and this acquisition. A CLOSED-only check
            # here would let a DEFERRED transition (acquired while waiting up to 15s
            # for the lock) slip through and orphan the event's live StateWatcher
            # subscription behind the CASUAL gate's restrictive tool whitelist.
            event = await self.blackboard.get_event(event_id)
            if not event or event.status not in (EventStatus.ACTIVE, EventStatus.WAITING_APPROVAL):
                logger.warning(
                    f"enforce_domain_override: event {event_id} no longer eligible "
                    f"(status={event.status.value if event else 'missing'}) mid-request, skipping"
                )
                return False
            await self.blackboard.update_event_domain(event_id, domain)
            override_turn = ConversationTurn(
                turn=0,
                actor="user",
                action="override",
                user_name=user_label,
                thoughts=f"[DOMAIN OVERRIDE] {user_label} enforced {domain.upper()} domain. Reason: {_sanitize_override_reason(reason)}",
            )
            directive = ConversationTurn(
                turn=0,
                actor="brain",
                action="tool_result",
                waitingFor="enforce_domain_override",
                evidence=(
                    f"Domain locked: {domain.upper()}. Respond to the user conversationally now. "
                    "Do not reclassify unless the user's next message shifts to a task."
                ),
            )
            try:
                await self._append_and_broadcast(event_id, override_turn)
                await self._append_and_broadcast(event_id, directive)
                await self._broadcast({"type": "domain_updated", "event_id": event_id, "domain": domain})
            except Exception:
                logger.critical(
                    f"enforce_domain_override: PARTIAL_OVERRIDE on {event_id} -- domain "
                    f"already set to {domain!r} but the turn-write sequence failed mid-way",
                    exc_info=True,
                )
                raise
            self.clear_waiting(event_id)
            await self.resume_if_parked(event_id)
            self.enqueue_for_processing(event_id)
            logger.info(f"enforce_domain_override: {user_label} enforced {domain} on {event_id}")
            return True
        finally:
            lock.release()

    async def emergency_stop(self) -> int:
        """Cancel ALL active agent tasks and close their events. Master kill switch.

        Returns the number of tasks cancelled.
        """
        cancelled = 0
        for eid in list(self._active_tasks.keys()):
            if await self.cancel_active_task(eid, "Emergency stop by user"):
                await self._close_and_broadcast(eid, "Emergency stop: all agents terminated.", close_reason="force_closed")
                cancelled += 1
        logger.critical(f"EMERGENCY STOP: {cancelled} tasks cancelled")
        return cancelled

    async def create_kargo_event(self, project: str, stage: str, *, directive: str = "", user: Any = None) -> dict:
        """Create a Kargo event from the dashboard (user right-click -> Create Event)."""
        observer = self.agents.get("_kargo_observer")
        if observer is None:
            return {"status": "error", "detail": "KargoObserver not enabled"}
        try:
            status = await observer.get_stage_status(project, stage)
            if "error" in status:
                return {"status": "error", "detail": str(status["error"])}
            status["service"] = f"{stage}@{project}"
            aligner = self.agents.get("_aligner")
            if aligner is None:
                return {"status": "error", "detail": "Aligner not available"}
            aligner_kwargs = {k: v for k, v in status.items() if not k.startswith("_")}

            from ..iam.authz_tenancy import TenantStamp, can_mutate_tenant_item, resolve_interactive_scope
            from ..iam.binding_resolver import resolve_automated_stamp
            from ..iam.models import IAMForbiddenError, PrincipalContext
            from ..iam.runtime import is_tenancy_enforced

            if is_tenancy_enforced():
                auto_stamp = await resolve_automated_stamp([("kargo_project", project), ("service", status["service"])])
                if user is not None and isinstance(user, PrincipalContext):
                    if not can_mutate_tenant_item(user, auto_stamp, min_team_role="member"):
                        return {"status": "forbidden", "detail": "Insufficient permissions for Kargo project"}
                    if auto_stamp.workspace_scope == "team":
                        stamp = TenantStamp("team", auto_stamp.team_id, auto_stamp.workspace_id, getattr(user, "email", None))
                    else:
                        try: stamp = resolve_interactive_scope(user, requested_scope=getattr(user, "default_scope", None))
                        except IAMForbiddenError as exc: return {"status": "forbidden", "detail": str(exc)}
                else:
                    stamp = auto_stamp
                aligner_kwargs.update({"workspace_scope": stamp.workspace_scope, "team_id": stamp.team_id, "workspace_id": stamp.workspace_id, "created_by_email": stamp.created_by_email})
            if hasattr(aligner, "trigger_kargo_event"):
                event_id = await aligner.trigger_kargo_event(**aligner_kwargs, enforce_dedup=True)
            else:
                for _k in ("workspace_scope", "team_id", "workspace_id", "created_by_email"): aligner_kwargs.pop(_k, None)
                event_id = await aligner.handle_failed_promotion(**aligner_kwargs)
            if event_id and directive:
                from ..auth import prompt_display_name
                user_turn = ConversationTurn(
                    turn=2,
                    actor="user",
                    action="message",
                    thoughts=directive,
                    user_name=prompt_display_name(user) if user is not None else "dashboard",
                )
                await self.blackboard.append_turn(event_id, user_turn)
            if event_id:
                return {"status": "created", "detail": f"Event {event_id} created for {stage}@{project}"}
            return {"status": "skipped", "detail": "Active event exists or cooldown"}
        except Exception as e:
            logger.error(f"create_kargo_event failed for {stage}@{project}: {e}")
            return {"status": "error", "detail": str(e)}

    async def send_to_agent(self, event_id: str, agent_name: str, message: str) -> str:
        """Send a follow-up message to a running agent session.

        Used in Phase 2 to forward user messages to agents instead of killing them.
        Reverse mode: dispatches via registry with session affinity (agent_id + session_id).
        Legacy mode: uses agent.followup() directly.
        """
        evt = await self.blackboard.get_event(event_id)
        session_kw = event_session_tenant_kwargs(evt)
        try:
            stored = await self._get_session_store().get(
                event_id, agent_name, **session_kw,
            )
        except RedisError as exc:
            logger.warning(
                "send_to_agent session lookup failed for %s/%s (%s)",
                event_id, agent_name, type(exc).__name__,
            )
            stored = None
        session_id = stored.session_id if stored else None
        if not session_id:
            return "No active session"

        if self._ws_mode == "reverse":
            from ..dependencies import get_registry_and_bridge
            registry, bridge = get_registry_and_bridge()
            if registry and bridge:
                # Find the agent_id that handled this event (session affinity)
                try:
                    agent_conn = await registry.get_by_event(event_id, role=agent_name)
                except TypeError:
                    agent_conn = await registry.get_by_event(event_id)
                if agent_conn is not None:
                    conn_role = getattr(agent_conn, "role", None)
                    conn_cur_role = getattr(agent_conn, "current_role", None)
                    has_role = (isinstance(conn_role, str) and bool(conn_role)) or (
                        isinstance(conn_cur_role, str) and bool(conn_cur_role)
                    )
                    if has_role and conn_role != agent_name and conn_cur_role != agent_name:
                        agent_conn = None
                if not agent_conn and inspect.iscoroutinefunction(getattr(registry, "get_ephemeral", None)):
                    eph = await registry.get_ephemeral(event_id, agent_name)
                    if eph is not None and getattr(eph, "bound_event_id", None) == event_id:
                        agent_conn = eph
                agent_id = agent_conn.agent_id if agent_conn else None
                tok_scope, tok_team, tok_email = _event_token_tenant(evt)
                try:
                    result, _ = await dispatch_to_agent(
                        registry=registry, bridge=bridge, role=agent_name,
                        event_id=event_id, task=message,
                        agent_id=agent_id, session_id=session_id,
                        mode="message",
                        team_id=tok_team,
                        workspace_scope=tok_scope,
                        created_by_email=tok_email,
                    )
                    return result
                except (RedisError, TimeoutError, OSError) as exc:
                    logger.warning(
                        "send_to_agent dispatch failed for %s/%s (%s)",
                        event_id, agent_name, type(exc).__name__,
                    )
                    return f"Error: Task token store unavailable ({type(exc).__name__})"

        agent = self.agents.get(agent_name)
        if not agent:
            return "Agent not found"
        return await agent.followup(event_id, session_id, message)

    # =========================================================================
    # Volume Writer
    # =========================================================================

    async def write_event_to_volume(
        self, event_id: str, agent_name: str
    ) -> None:
        """Serialize event document as MD file to agent's volume, enriched with GitOps metadata and topology."""
        event = await self.blackboard.get_event(event_id)
        if not event:
            return

        service_meta = await self.blackboard.get_service(event.service)
        mermaid = ""

        base_path = VOLUME_PATHS.get(agent_name)
        if not base_path:
            logger.warning(f"No volume path for agent: {agent_name}")
            return

        # Legacy /data/gitops-<role> mounts belonged to the in-pod squad sidecars that
        # moved to ephemeral squad pods. Don't materialise them on the Brain's own
        # filesystem when the volume is no longer mounted.
        if base_path.startswith("/data/gitops-") and not Path(base_path).is_dir():
            logger.debug("Volume %s not mounted for %s -- skipping event doc write", base_path, agent_name)
            return

        try:
            events_dir = Path(base_path) / "events"
            events_dir.mkdir(parents=True, exist_ok=True)

            file_path = events_dir / f"event-{event_id}.md"
            content = self._event_to_markdown(event, service_meta, mermaid)
            file_path.write_text(content)
            logger.debug(f"Wrote event MD to {file_path}")
        except OSError as e:
            logger.warning(
                "Failed to write event document %s to volume %s: %s",
                event_id,
                base_path,
                e,
            )

    @staticmethod
    def _parse_plan_frontmatter(raw: str) -> tuple[str | None, list[dict] | None, dict]:
        """Extract plan markdown body, structured steps, and frontmatter dict from YAML.

        Returns (body, steps_list, frontmatter_dict).
        - body: markdown content after frontmatter (None if no frontmatter detected)
        - steps_list: validated plan steps or None
        - frontmatter_dict: raw parsed dict (may contain reasoning, steps, etc.)
        """
        import yaml

        stripped = raw.lstrip()
        if not stripped.startswith("---"):
            return None, None, {}
        end_idx = stripped.find("---", 3)
        if end_idx == -1:
            return stripped, None, {}
        frontmatter_str = stripped[3:end_idx].strip()
        body = stripped[end_idx + 3:].strip()
        try:
            fm = yaml.safe_load(frontmatter_str)
        except Exception:
            return body or stripped, None, {}
        if not isinstance(fm, dict):
            return body or stripped, None, {}
        raw_steps = fm.get("steps")
        if not isinstance(raw_steps, list) or not raw_steps:
            return body or stripped, None, fm
        steps = []
        for s in raw_steps:
            if not isinstance(s, dict) or "id" not in s:
                continue
            steps.append({
                "id": str(s["id"]),
                "agent": s.get("agent", ""),
                "summary": s.get("summary", ""),
            })
        return body or stripped, steps if steps else None, fm

    # Backward-compat wrapper: delegates to extracted src/utils/event_markdown.py
    _event_to_markdown = staticmethod(event_to_markdown)

    # =========================================================================
    # Event Loop
    # =========================================================================

    def _is_eligible_for_restart_resume(
        self, event: EventDocument, *, max_resumes: int, max_age_sec: int,
    ) -> tuple[bool, int]:
        """Check whether an active event qualifies for restart-resume instead of stale closure."""
        trailing_errors, _ = _count_trailing_brain_turns(event.conversation, action="error")
        trailing_thoughts, _ = _count_trailing_brain_turns(event.conversation, action="thoughts")
        last_non_resume_turn = None
        for t in reversed(event.conversation):
            actor = t.actor if hasattr(t, "actor") else (t.get("actor") if isinstance(t, dict) else None)
            act = t.action if hasattr(t, "action") else (t.get("action") if isinstance(t, dict) else None)
            if actor == "system" and act == "restart_resume":
                continue
            last_non_resume_turn = t
            break

        def _valid_ts(val: Any) -> bool:
            return (
                isinstance(val, (int, float))
                and not isinstance(val, bool)
                and math.isfinite(val)
                and val > 0
            )

        last_ts = getattr(last_non_resume_turn, "timestamp", None) if last_non_resume_turn is not None else None
        if last_ts is None and isinstance(last_non_resume_turn, dict):
            last_ts = last_non_resume_turn.get("timestamp")
        if not _valid_ts(last_ts):
            last_ts = (
                getattr(event, "last_dispatched_at", None)
                or getattr(event, "processing_started_at", None)
                or getattr(event, "queued_at", None)
            )
        now = time.time()
        ts_fresh = _valid_ts(last_ts) and (now - last_ts) <= max_age_sec
        resume_count = sum(
            1 for t in event.conversation
            if (t.actor if hasattr(t, "actor") else (t.get("actor") if isinstance(t, dict) else None)) == "system"
            and (t.action if hasattr(t, "action") else (t.get("action") if isinstance(t, dict) else None)) == "restart_resume"
        )
        eligible = (
            trailing_errors < _MAX_TRAILING_BRAIN_ERRORS
            and trailing_thoughts < _MAX_TRAILING_BRAIN_THOUGHTS
            and ts_fresh
            and resume_count < max_resumes
        )
        return eligible, resume_count

    async def _resume_event_on_startup(
        self,
        eid: str,
        event: EventDocument,
        *,
        resume_count: int,
        max_resumes: int,
        requeue_fn: Callable[[str, str], Any],
    ) -> bool:
        """Revoke pre-restart task tokens, append system.restart_resume turn, and requeue."""
        if (tok_port := get_task_token_port()) is not None:
            try:
                await tok_port.revoke_event_tasks(eid)
            except Exception as tok_exc:
                logger.warning(f"Failed to revoke task tokens on resume for {eid}: {tok_exc}")
        resume_thoughts = (
            f"Brain restarted while this event was active (resume {resume_count + 1}/{max_resumes}). "
            "Inspect current event history, linked PR/Jira/Slack state, and any pending agent work "
            "BEFORE acting. Do NOT blindly retry mutating actions (comments, attachments, transitions, notifications, "
            "rebuilds, closes, or agent dispatches) that may have already executed before the restart."
        )
        dead_agents = find_unreturned_routed_agents(event.conversation)
        if dead_agents:
            resume_thoughts += (
                " Pre-restart dispatch(es) no longer running: "
                + ", ".join(dead_agents)
                + " (do NOT call wait_for_agent; verify side effects and issue a fresh select_agent dispatch if work is still needed)."
            )
        resume_turn = ConversationTurn(
            turn=0,
            actor="system",
            action="restart_resume",
            thoughts=resume_thoughts,
        )
        # Intentional @ai-rules #9 startup deviation: persist directly via append_turn
        # before requeue so Slack/UI do not broadcast before requeue succeeds.
        turn_num = None
        try:
            turn_num = await self.blackboard.append_turn(eid, resume_turn)
        except Exception as exc:
            logger.warning(f"Resume append_turn failed for {eid}; falling through to stale close: {exc}")
        if isinstance(turn_num, int) and not isinstance(turn_num, bool) and turn_num > 0:
            if not (is_tenancy_enforced() and infer_tenant_stamp(event).workspace_scope == "private"):
                try:
                    await self.blackboard.append_journal(
                        event.service,
                        f"[{eid}] Resumed after Brain restart ({resume_count + 1}/{max_resumes})",
                    )
                except Exception as e:
                    logger.warning(f"Startup resume journal append failed for {eid} (non-fatal): {e}")
            # ResyncTrigger recovers requeue failures via the persisted SENT restart_resume turn.
            await requeue_fn(eid, "restart-resume")
            return True
        if turn_num is not None:
            logger.warning(f"Resume append_turn returned invalid turn_num={turn_num!r} for {eid}; falling through to stale close")
        return False

    async def _cleanup_stale_events(self) -> None:
        """
        Startup cleanup: close stale events from a previous Brain instance.
        
        On restart, active events may be orphaned (agent tasks were in-flight,
        WebSocket connections dropped). Close them so they don't block the system.
        """
        # --- Migrate pre-MessageStatus events: mark evaluated turns while preserving trailing unread user replies ---
        unread_cutoff_by_eid: dict[str, int] = {}
        exempted_unread_eids: list[str] = []
        try:
            migrate_ids = await self.blackboard.get_active_events()
        except Exception as e:
            logger.warning(f"Startup migration failed (non-fatal): {e}")
            migrate_ids = []
        migrated_count = 0
        for eid in migrate_ids:
            try:
                ev = await self.blackboard.get_event(eid)
                if ev and getattr(ev, "conversation", None):
                    trailing_unread_count = 0
                    for t in reversed(ev.conversation):
                        if t.actor == "user" and t.status in (MessageStatus.SENT, MessageStatus.DELIVERED):
                            trailing_unread_count += 1
                        else:
                            break
                    cutoff_idx = max(0, len(ev.conversation) - trailing_unread_count)
                    if cutoff_idx > 0:
                        await self.blackboard.mark_turns_evaluated(eid, up_to_turn=cutoff_idx)
                    if trailing_unread_count > 0:
                        unread_cutoff_by_eid[eid] = cutoff_idx
                else:
                    await self.blackboard.mark_turns_evaluated(eid)
                migrated_count += 1
            except Exception as e:
                logger.warning(f"Startup migration failed for {eid} (non-fatal): {e}")
        if migrated_count:
            logger.info(f"Startup migration: marked turns EVALUATED for {migrated_count} active events")

        # --- Clean up stale active events ---
        try:
            active_ids = await self.blackboard.get_active_events()
        except Exception as e:
            logger.warning(f"Startup stale-event scan failed (non-fatal): {e}")
            return
        if not active_ids:
            return

        async def _requeue_atomic(requeue_eid: str, label: str) -> None:
            try:
                used_tx = False
                pipeline_fn = getattr(self.blackboard.redis, "pipeline", None)
                if callable(pipeline_fn):
                    pipe = pipeline_fn(transaction=True)
                    rem_call = pipe.lrem(self.blackboard.EVENT_QUEUE, 0, requeue_eid)
                    if inspect.isawaitable(rem_call):
                        await rem_call
                    push_call = pipe.lpush(self.blackboard.EVENT_QUEUE, requeue_eid)
                    if inspect.isawaitable(push_call):
                        await push_call
                    exec_call = pipe.execute()
                    if inspect.isawaitable(exec_call):
                        await exec_call
                        used_tx = True
                if not used_tx:
                    lrem = getattr(self.blackboard.redis, "lrem", None)
                    if callable(lrem):
                        rem_res = lrem(self.blackboard.EVENT_QUEUE, 0, requeue_eid)
                        if inspect.isawaitable(rem_res):
                            await rem_res
                    lpush_res = self.blackboard.redis.lpush(self.blackboard.EVENT_QUEUE, requeue_eid)
                    if inspect.isawaitable(lpush_res):
                        await lpush_res
                logger.info(f"Re-queued {label} event {requeue_eid} for fresh processing")
            except Exception as exc:
                logger.warning(f"Failed to re-queue {label} event {requeue_eid}: {exc}")

        resume_enabled, max_resumes, max_age_sec = _resume_config()
        stale_count = 0
        try:
            for eid in active_ids:
                if self._shutting_down:
                    return
                active = getattr(self, "_active_tasks", {})
                if eid in active and not active[eid].done():
                    logger.info(f"Startup cleanup: skipping {eid} (live active task)")
                    continue
                try:
                    event = await self.blackboard.get_event(eid)
                    if not event:
                        # Orphaned ID in active set -- remove it
                        await self.blackboard.redis.srem(self.blackboard.EVENT_ACTIVE, eid)
                        stale_count += 1
                        continue
                    if getattr(event.status, "value", event.status) == "closed":
                        await self.blackboard.redis.srem(self.blackboard.EVENT_ACTIVE, eid)
                        continue

                    # Close only ACTIVE events that had in-flight agent work. Deferred events
                    # survive restart — their timer will wake them naturally. Events in
                    # waiting_approval also survive — the human hasn't responded yet.
                    if _has_non_user_turns(event.conversation):  # Brain/agents touched it
                        # Exempt hold_watch orphans: jarvis events parked via hold_watch survive restart
                        if (
                            event.source == "jarvis"
                            and event.conversation[-1].waitingFor == "hold_watch"
                        ):
                            logger.info(f"Exempting hold_watch orphan from stale cleanup: {eid}")
                            continue
                        # Exempt deferred events: they're waiting on a timer or subscription, not stale
                        if event.status.value == "deferred":
                            logger.info(f"Exempting deferred event from stale cleanup: {eid}")
                            continue
                        # Exempt events waiting for user approval
                        if event.status.value == "waiting_approval":
                            logger.info(f"Exempting waiting_approval event from stale cleanup: {eid}")
                            continue
                        # Exempt interactive or parked events that received an unread user reply pre-restart
                        prev_cutoff = unread_cutoff_by_eid.get(eid)
                        if prev_cutoff is None:
                            trailing_unread_count = 0
                            for t in reversed(event.conversation):
                                if t.actor == "user" and t.status in (MessageStatus.SENT, MessageStatus.DELIVERED):
                                    trailing_unread_count += 1
                                else:
                                    break
                            if trailing_unread_count > 0:
                                cutoff_idx = max(0, len(event.conversation) - trailing_unread_count)
                                if cutoff_idx > 0:
                                    try:
                                        await self.blackboard.mark_turns_evaluated(eid, up_to_turn=cutoff_idx)
                                    except Exception as exc:
                                        logger.warning(f"mark_turns_evaluated failed for {eid} (non-fatal): {exc}")
                                prev_cutoff = cutoff_idx
                        if prev_cutoff is not None:
                            prev_turn = event.conversation[prev_cutoff - 1] if prev_cutoff > 0 else None
                            if (
                                (
                                    prev_turn is not None
                                    and prev_turn.waitingFor == "user"
                                    and prev_turn.action in ("wait", "response")
                                )
                                or event.source in AUTOMATED_WIP_EXCLUDED_SOURCES
                            ):
                                exempted_unread_eids.append(eid)
                                logger.info(f"Exempting unread-user-turn event from stale cleanup: {eid}")
                                continue
                        # Exempt wait_for_user parks and restore in-memory _waiting_for_user + _last_processed
                        park_turn = _find_unanswered_user_park(
                            event.conversation,
                            allow_headhunter_evidence=(event.status != EventStatus.WAITING_APPROVAL),
                        )
                        if park_turn is not None:
                            wait_ts = (
                                park_turn.get("timestamp")
                                if isinstance(park_turn, dict)
                                else getattr(park_turn, "timestamp", None)
                            ) or time.time()
                            self._waiting_for_user[eid] = wait_ts
                            self._last_processed[eid] = wait_ts
                            logger.info(f"Exempting wait_for_user park from stale cleanup: {eid}")
                            continue
                        if resume_enabled and getattr(event.status, "value", event.status) == "active" and event.source != "jarvis":
                            eligible, resume_count = self._is_eligible_for_restart_resume(
                                event, max_resumes=max_resumes, max_age_sec=max_age_sec,
                            )
                            if eligible and await self._resume_event_on_startup(
                                eid,
                                event,
                                resume_count=resume_count,
                                max_resumes=max_resumes,
                                requeue_fn=_requeue_atomic,
                            ):
                                continue
                        self.cleanup_jarvis_event_state(eid)
                        self._recall_lessons.pop(eid, None)
                        stale_summary = (
                            f"Stale: closed on Brain restart. Previous instance was processing this event. "
                            f"Last turn: {event.conversation[-1].actor}.{event.conversation[-1].action}"
                        )
                        stale_token_usage = None
                        try:
                            from .llm import get_token_meter
                            stale_token_usage = get_token_meter().drain_event(eid)
                        except Exception:
                            pass
                        try:
                            await self.blackboard.close_event(eid, stale_summary, close_reason="stale", token_usage=stale_token_usage)
                        except Exception as exc:
                            logger.warning("Stale close_event failed for %s: %s", eid, exc)
                            continue
                        try:
                            await self._get_session_store().clear_event(eid)
                        except RedisError as exc:
                            logger.warning("Stale cleanup session clear failed for %s (%s)", eid, type(exc).__name__)
                        if (tok_port := get_task_token_port()) is not None:
                            try:
                                await tok_port.revoke_event(eid)
                            except Exception as exc:
                                logger.warning("Stale cleanup token revoke failed for %s (%s)", eid, type(exc).__name__)
                        if getattr(self, "_ephemeral_provisioner", None):
                            await self._ephemeral_provisioner.clear_event_tracking(eid)
                        # Persist report snapshot (non-fatal); skipped when darwin-archivist owns it
                        if not self._archive_external():
                            try:
                                await self.blackboard.persist_report(eid)
                            except Exception as e:
                                logger.warning(f"Report persistence failed for {eid} (non-fatal): {e}")
                        # Write to ops journal so Brain has temporal context for stale closures
                        if not (is_tenancy_enforced() and infer_tenant_stamp(event).workspace_scope == "private"):
                            try:
                                await self.blackboard.append_journal(
                                    event.service,
                                    f"[{eid}] Stale closure on restart ({len(event.conversation)} turns)"
                                )
                            except Exception as e:
                                logger.warning(f"Startup journal append failed for {eid} (non-fatal): {e}")
                        # Broadcast closure to UI + Slack (notifies active threads)
                        try:
                            await self._broadcast({
                                "type": "event_closed",
                                "event_id": eid,
                                "summary": stale_summary,
                            })
                        except Exception as e:
                            logger.warning(f"Startup stale-close broadcast failed for {eid} (non-fatal): {e}")
                        if event.source == "headhunter":
                            hh = self.agents.get("_headhunter")
                            if hh and hasattr(hh, "process_event_feedback"):
                                try:
                                    await hh.process_event_feedback(eid)
                                except Exception as e:
                                    logger.warning(f"Headhunter stale-close feedback failed (non-fatal): {e}")
                        # Archive to deep memory (same as _close_and_broadcast path)
                        archivist = None if self._archive_external() else self.agents.get("_archivist_memory")
                        if archivist and hasattr(archivist, "archive_event"):
                            asyncio.create_task(archivist.archive_event(event))
                        stale_count += 1
                    else:
                        # Never processed by the Brain (blank, or only seeded user turns) -- re-queue
                        await _requeue_atomic(eid, "untouched")
                except Exception as exc:
                    logger.warning(f"Startup stale cleanup failed for {eid} (non-fatal): {exc}")
        finally:
            if not self._shutting_down:
                for eid in exempted_unread_eids:
                    await _requeue_atomic(eid, "unread-user-turn")

        if stale_count:
            logger.info(f"Startup cleanup: closed {stale_count} stale events from previous instance")

    async def _recover_hold_watch_orphans(self) -> None:
        """Reconstruct hold_watch state for jarvis meta-events that survived stale cleanup."""
        try:
            active_ids = await self.blackboard.get_active_events()
            for eid in active_ids:
                event = await self.blackboard.get_event(eid)
                if not event or event.source != "jarvis" or not event.conversation:
                    continue
                if event.conversation[-1].waitingFor != "hold_watch":
                    continue
                self._hold_watch_events[eid] = set()
                self._hold_watch_park_time[eid] = time.time()
                self._active_meta_event_id = eid
                logger.info("Recovered hold_watch orphan: %s (baseline=empty set)", eid)
        except Exception as e:
            logger.warning("hold_watch orphan recovery failed (non-fatal): %s", e)

    async def _sweep_zombie_set(self, set_name: str, event_ids: list[str]) -> int:
        """Evict ids from `set_name` whose event doc is missing or already CLOSED."""
        swept = 0
        for eid in event_ids:
            event = await self.blackboard.get_event(eid)
            if not event or event.status.value == "closed":
                await self.blackboard.redis.srem(set_name, eid)
                swept += 1
        return swept

    async def _sweep_waiting_approval_zombies(self, interval: float = 300.0) -> None:
        """Periodically evict zombie ids from EVENT_WAITING_APPROVAL and EVENT_ACTIVE.

        An id is a zombie if its event doc is missing or already CLOSED -- this can
        only linger if a set fell out of sync with actual event state (e.g. a
        close_event() call that predates the #240 atomic-pipeline fix, or any other
        partial-write). Both sets are swept: a CLOSED-but-still-active id is the
        symmetric failure mode of a CLOSED-but-still-parked id, and self-healing only
        one side leaves the other unguarded. Complements the defensive filters in
        GET /waiting_approval and GET /active.
        """
        while self._running:
            try:
                await asyncio.sleep(interval)
                if not self._running:
                    break
                waiting_ids = await self.blackboard.get_waiting_approval_events()
                active_ids = await self.blackboard.get_active_events()
                swept = await self._sweep_zombie_set(self.blackboard.EVENT_WAITING_APPROVAL, waiting_ids)
                swept += await self._sweep_zombie_set(self.blackboard.EVENT_ACTIVE, active_ids)
                if swept:
                    logger.info(f"waiting_approval/active zombie sweep: evicted {swept} stale id(s)")
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning(f"waiting_approval/active zombie sweep error: {e}")

    async def start_event_loop(self) -> None:
        """Start the ReconcileScheduler with trigger-based event processing.

        Replaces the old monolithic while-loop with fair N-worker scheduling.
        Workers = BRAIN_RECONCILE_WORKERS if > 0, else MAX_ACTIVE_EVENTS (auto).
        """
        from ..scheduling import ReconcileScheduler
        from ..scheduling.triggers import QueueTrigger, ResyncTrigger, StalenessGuard

        if self._shutting_down:
            return
        self._running = True
        await self._cleanup_stale_events()
        await self._recover_hold_watch_orphans()
        if not self._running:
            return
        asyncio.create_task(self._sweep_waiting_approval_zombies())

        self._scheduler = ReconcileScheduler(
            reconcile_fn=self.process_event,
            workers=self._derive_workers(),
            on_error=self._on_reconcile_error,
        )

        async def _dequeue_if_running() -> Optional[str]:
            if self._shutting_down:
                return None
            return await self.blackboard.dequeue_event()

        self._scheduler.register_trigger(QueueTrigger(
            dequeue_fn=_dequeue_if_running,
        ))
        self._scheduler.register_trigger(ResyncTrigger(
            scan_fn=self._scan_active_for_reconcile,
            interval=5.0,
        ))
        self._scheduler.register_trigger(StalenessGuard(
            check_fn=self._check_jarvis_staleness,
            on_stale=self._close_stale_jarvis_event,
            name="jarvis",
        ))
        self._scheduler.register_trigger(StalenessGuard(
            check_fn=self._check_chat_staleness,
            on_stale=self._close_stale_chat_event,
            interval=60.0,
            name="chat",
        ))

        from ..scheduling import StateWatcher
        self._state_watcher = StateWatcher(
            on_change=self._on_subscription_state_change,
            is_deferred=self._is_event_deferred,
        )
        await self._state_watcher.start()
        if not self._running:
            await self._state_watcher.stop()
            return

        from ..observers.flow_collector import FlowCollector
        from ..dependencies import (
            archivist_worker_external,
            get_infra_notify,
            get_registry_and_bridge,
            set_flow_collector,
        )
        registry = None
        try:
            registry, _ = get_registry_and_bridge()
        except Exception:
            pass
        hh = self.agents.get("_headhunter")
        aligner_ref = self.agents.get("_aligner")
        from .llm import get_quota_registry, get_quota_tracker, get_token_meter
        self._flow_collector = FlowCollector(
            scheduler=self._scheduler,
            blackboard=self.blackboard,
            registry=registry,
            headhunter=hh,
            aligner=aligner_ref,
            jenkins_observer=self.agents.get("_jenkins_observer"),
            provisioner=self._ephemeral_provisioner,
            token_meter=get_token_meter(),
            quota_tracker=get_quota_tracker,
            quota_registry=get_quota_registry,
            infra_notify=get_infra_notify,
            worker_external=archivist_worker_external(),
            interval=60.0,
        )
        set_flow_collector(self._flow_collector)
        await self._flow_collector.start()

        if not self._running or self._shutting_down:
            return
        logger.info("Brain event loop started (ReconcileScheduler, workers=%d)", self._scheduler._worker_count)
        await self._scheduler.start()

    def _derive_workers(self) -> int:
        """Worker count: explicit override or auto (= MAX_ACTIVE_EVENTS). Floor of 1."""
        configured = int(os.getenv("BRAIN_RECONCILE_WORKERS", "0"))
        workers = configured if configured > 0 else int(os.getenv("MAX_ACTIVE_EVENTS", "20"))
        return max(1, workers)

    async def _on_reconcile_error(self, event_id: str, exc: Exception) -> None:
        """Error handler for ReconcileScheduler worker failures."""
        logger.error(f"Reconcile failed for {event_id}: {exc}", exc_info=True)

    # =========================================================================
    # StateWatcher: subscription lifecycle callbacks + shared wake helper
    # =========================================================================

    async def _is_event_deferred(self, event_id: str) -> bool:
        """Deferred gate check for StateWatcher poll loop."""
        event = await self.blackboard.get_event(event_id)
        return event is not None and event.status == EventStatus.DEFERRED

    async def _wake_deferred_event(self, event_id: str, *, notification_turn: ConversationTurn | None = None) -> bool:
        """Shared helper: transition deferred->active, broadcast, enqueue.

        Used by both subscription-wake (_on_subscription_state_change) and
        timer-wake (_scan_active_for_reconcile) to avoid duplicate logic."""
        defer_key = f"{self.blackboard.EVENT_PREFIX}{event_id}:defer_until"
        transitioned = await self.blackboard.transition_event_status(
            event_id, "deferred", EventStatus.ACTIVE,
        )
        await self.blackboard.redis.delete(defer_key)
        if not transitioned:
            return False
        if notification_turn:
            await self._append_and_broadcast(event_id, notification_turn)
        await self._broadcast({
            "type": "event_status_changed",
            "event_id": event_id,
            "status": EventStatus.ACTIVE.value,
        })
        self._defer_wake_events.add(event_id)
        if self._scheduler:
            self._scheduler.enqueue(event_id)
        return True

    async def _clear_deferred_on_agent_completion(self, event_id: str) -> bool:
        """Clear stale DEFERRED state when an agent completes before defer expiry.

        Kept off _event_locks[event_id] to avoid deadlocking against cancel_active_task.
        Non-fatal: Redis errors are logged and swallowed so completion paths still
        release state and re-enqueue without appending a spurious agent.error turn.
        """
        self._defer_wake_events.discard(event_id)
        try:
            evt = await self.blackboard.get_event(event_id)
            if not evt or getattr(evt, "status", None) != EventStatus.DEFERRED:
                return False
            transitioned = await self.blackboard.transition_event_status(
                event_id, "deferred", EventStatus.ACTIVE,
            )
            if transitioned is True:
                try:
                    refreshed = await self.blackboard.get_event(event_id)
                except Exception as exc:
                    logger.warning(
                        "Failed to re-read event %s after deferred CAS: %s",
                        event_id, type(exc).__name__,
                    )
                    return True
                if refreshed is not None and getattr(refreshed, "status", None) != EventStatus.ACTIVE:
                    logger.debug(
                        "Skipped deferred cleanup for %s: status changed to %s after CAS",
                        event_id, getattr(refreshed, "status", None),
                    )
                    return True
                redis = getattr(self.blackboard, "redis", None)
                if redis is not None:
                    try:
                        await redis.delete(f"{self.blackboard.EVENT_PREFIX}{event_id}:defer_until")
                    except Exception as exc:
                        logger.warning(
                            "Failed to delete defer_until key for %s: %s",
                            event_id, type(exc).__name__,
                        )
                if self._state_watcher:
                    try:
                        self._state_watcher.cancel(event_id)
                    except Exception as exc:
                        logger.warning(
                            "Failed to cancel state watcher for %s: %s",
                            event_id, type(exc).__name__,
                        )
                try:
                    await self._broadcast({
                        "type": "event_status_changed",
                        "event_id": event_id,
                        "status": EventStatus.ACTIVE.value,
                    })
                except Exception as exc:
                    logger.warning(
                        "Failed to broadcast active status for %s: %s",
                        event_id, type(exc).__name__,
                    )
                return True
            return False
        except Exception as exc:
            logger.warning("Failed to clear deferred state for %s: %s", event_id, type(exc).__name__)
            return False

    async def _on_subscription_state_change(self, event_id: str, old_state, new_state, spec) -> None:
        """Hook for StateWatcher: wake deferred event with structured notification."""
        elapsed = int(time.time() - spec.registered_at)
        resource_label = (
            f"GitLab MR !{spec.resource_ref.mr_iid}"
            if spec.resource_type == "gitlab_mr"
            else f"GitLab Pipeline #{spec.resource_ref.pipeline_id}"
            if spec.resource_type == "gitlab_pipeline"
            else f"GitHub PR #{spec.resource_ref.pr_number} ({spec.resource_ref.owner}/{spec.resource_ref.repo})"
            if spec.resource_type == "github_pr"
            else f"GitHub Workflow Run #{spec.resource_ref.run_id} ({spec.resource_ref.owner}/{spec.resource_ref.repo})"
            if spec.resource_type == "github_run"
            else f"Kargo {spec.resource_ref.project}/{spec.resource_ref.stage}"
        )
        notification = (
            f"## State Change Notification\n"
            f"Resource: {resource_label}\n"
            f"Previous: {', '.join(f'{k}: {v}' for k, v in old_state.items())}\n"
            f"Current: {', '.join(f'{k}: {v}' for k, v in new_state.items())}\n"
            f"Elapsed: {elapsed // 60}m since subscription registered\n"
            f"Change detected by background subscription ({spec.interval}s poll interval)"
        )
        turn = ConversationTurn(
            turn=(await self._next_turn_number(event_id)),
            actor="system", action="notification",
            thoughts=notification,
        )
        woke = await self._wake_deferred_event(event_id, notification_turn=turn)
        if not woke:
            logger.warning("StateWatcher: %s transition failed (already active/closed), skipping", event_id)
            return
        logger.info("StateWatcher woke %s: %s -> %s (%dm)", event_id, old_state, new_state, elapsed // 60)

    def mark_shutting_down(self) -> None:
        """Async-signal-safe shutdown latch (pure bool writes only)."""
        self._running = False
        self._shutting_down = True
        if self._scheduler is not None:
            self._scheduler._running = False
            for trigger in getattr(self._scheduler, "_triggers", ()):
                trigger._running = False

    async def stop_event_loop(self) -> None:
        """Stop the event loop."""
        from ..dependencies import set_flow_collector

        self.mark_shutting_down()
        if self._flow_collector:
            await self._flow_collector.stop()
            self._flow_collector = None
        set_flow_collector(None)
        if self._state_watcher:
            await self._state_watcher.stop()
        if self._scheduler:
            try:
                await asyncio.wait_for(self._scheduler.stop(), timeout=15.0)
            except asyncio.TimeoutError:
                logger.warning("Scheduler stop timed out after 15.0s; proceeding to cancel in-flight tasks")
        in_flight = [
            t for t in (*getattr(self, "_active_tasks", {}).values(), *getattr(self, "_parallel_tasks", ()))
            if not t.done()
        ]
        for task in in_flight:
            task.cancel()
        if in_flight:
            done, pending = await asyncio.wait(in_flight, timeout=10.0)
            for task in done:
                if not task.cancelled():
                    exc = task.exception()
                    if exc is not None:
                        logger.debug(f"In-flight task ended during shutdown with error: {exc!r}")
            if pending:
                logger.warning(f"Shutdown timed out with {len(pending)} in-flight task(s) still running")
        logger.info("Brain event loop stopped")

    # =========================================================================
    # ReconcileScheduler: scan callback + staleness helpers
    # =========================================================================

    async def _scan_active_for_reconcile(self) -> list[str]:
        """Scan active events and return IDs that need reconciliation.

        Side effects handled inline: mark_delivered, zombie cleanup,
        orphan handling, defer re-activation. Pure decision logic
        delegates to the validated _scan_logic pattern from Probe B.
        """
        if self._shutting_down:
            return []
        active_status_map = await self.blackboard.get_active_events_with_status()
        active = list(active_status_map.keys())

        # Keep embedding warm while events are in flight (60s throttle)
        if active and self._memory_reflex_enabled:
            now = time.time()
            if now - self._last_embedding_warmup > 60:
                self._last_embedding_warmup = now
                asyncio.create_task(self._warmup_embedding())

        to_enqueue: list[str] = []

        for eid in active:
            # Guard 1: Active task -- enqueue when unseen non-brain turns exist
            if eid in self._active_tasks and not self._active_tasks[eid].done():
                event = await self.blackboard.get_event(eid)
                if event:
                    unseen = [t for t in event.conversation if t.status.value == "sent"]
                    if unseen:
                        await self.blackboard.mark_turns_delivered(eid, len(event.conversation))
                        await self._broadcast_status_update(eid, "delivered", turns=unseen)
                    has_new_input = any(_is_participant_turn(t) for t in unseen)
                    if has_new_input:
                        has_huddle = any(t.action == "huddle" for t in unseen)
                        if has_huddle:
                            from .dependencies import get_registry_and_bridge
                            registry, _ = get_registry_and_bridge()
                            if registry:
                                agent_conn = await registry.get_by_event(eid)
                                if agent_conn and agent_conn.ws:
                                    try:
                                        await agent_conn.ws.send_json({
                                            "type": "proactive_message",
                                            "from": "brain",
                                            "content": "Brain received your huddle and is evaluating. Stand by.",
                                            "event_id": eid,
                                        })
                                    except Exception:
                                        pass
                        to_enqueue.append(eid)
                continue

            event = await self.blackboard.get_event(eid)
            if not event:
                continue

            # Zombie cleanup
            if event.status == EventStatus.CLOSED:
                logger.warning(f"Zombie active event {eid} is closed -- removing from active set")
                await self.blackboard.redis.srem(self.blackboard.EVENT_ACTIVE, eid)
                continue

            # Orphan blank events
            if not event.conversation:
                if event.status == EventStatus.NEW:
                    to_enqueue.append(eid)
                else:
                    await self._handle_orphan_blank_event(eid, event)
                continue

            # Deferred events: check timer + user interrupt
            if event.status == EventStatus.DEFERRED:
                defer_key = f"{self.blackboard.EVENT_PREFIX}{eid}:defer_until"
                defer_until = await self.blackboard.redis.get(defer_key)
                if defer_until and time.time() < float(defer_until):
                    last_defer_idx = next(
                        (i for i, t in enumerate(reversed(event.conversation))
                         if t.actor == "brain" and t.action == "defer"), None
                    )
                    user_after_defer = last_defer_idx is not None and any(
                        _is_external_input_turn(t)
                        for t in event.conversation[len(event.conversation) - last_defer_idx:]
                    )
                    if not user_after_defer:
                        continue
                    logger.info(f"User message or headhunter evidence interrupted defer for {eid} -- waking early")
                logger.info(f"Defer expired for {eid} -- attempting re-activation (defer_key exists={defer_until is not None})")
                woke = await self._wake_deferred_event(eid)
                if self._state_watcher:
                    self._state_watcher.cancel(eid)
                if woke:
                    if eid in self._waiting_for_user:
                        logger.warning(f"Deferred event {eid} re-activated but waiting for user -- skipping")
                    else:
                        logger.info(f"Deferred event {eid} re-activated")
                        to_enqueue.append(eid)
                else:
                    refetched = await self.blackboard.get_event(eid)
                    actual_status = refetched.status.value if refetched else "MISSING"
                    logger.warning(f"Defer re-activation FAILED for {eid}: expected 'deferred', actual '{actual_status}'")
                continue

            # Mark SENT turns as DELIVERED
            unseen = [t for t in event.conversation if t.status.value == "sent"]
            if unseen:
                await self.blackboard.mark_turns_delivered(eid, len(event.conversation))
                for t in unseen:
                    t.status = MessageStatus.DELIVERED
                await self._broadcast_status_update(eid, "delivered", turns=unseen)

            # Guard 7: waiting_for_agent
            if eid in self._waiting_for_agent:
                # Race detection: task completed but wait was set after cleanup.
                # By construction: Guard 1 already continued for running tasks,
                # so task is ALWAYS done/missing here. Also defends against
                # concurrent wake_register setting _active_tasks[eid] between
                # Guard 1 and Guard 7 within the same scan iteration.
                # Safe: process_event's wait guard prevents new dispatch while
                # stale wait exists — no risk of clobbering a new agent.
                task = self._active_tasks.get(eid)
                if task is None or task.done():
                    agent_name, _ = self._waiting_for_agent.pop(eid, (None, None))
                    # Defensive no-op: _release_task_state already cleared this
                    # if task completed normally
                    self._active_agent_for_event.pop(eid, None)
                    logger.warning(
                        f"Cleared stale _waiting_for_agent for {eid}: "
                        f"task {'missing' if task is None else 'done'} (agent={agent_name})"
                    )
                    to_enqueue.append(eid)
                    continue

                # Fallback: existing level-triggered + edge-triggered checks
                # retained for concurrent wake_register interleaving — a new
                # running task set between Guard 1 and Guard 7 within the same
                # scan iteration still needs participant-input gating.
                _, wait_turn = self._waiting_for_agent[eid]
                # Edge-triggered: fresh sent turns from this scan cycle
                has_participant_input = any(_is_participant_turn(t) for t in unseen)
                # Level-triggered: delivered non-brain turns AFTER wait was set
                if not has_participant_input:
                    has_participant_input = any(
                        t.status.value == "delivered" and _is_participant_turn(t)
                        for t in event.conversation[wait_turn:]
                    )
                if not has_participant_input:
                    continue

            # hold_watch: zero-cost parking for jarvis meta-events
            if eid in self._hold_watch_events:
                parked_deferred = self._hold_watch_events[eid]
                current_deferred = {
                    e for e, status in active_status_map.items()
                    if e != eid and status == "deferred"
                }
                new_deferred = current_deferred - parked_deferred
                if new_deferred:
                    self._hold_watch_events.pop(eid)
                    self._hold_watch_park_time.pop(eid, None)
                    wake_reason = f"entered defer: {', '.join(sorted(new_deferred))}"
                    wake_turn = ConversationTurn(
                        turn=(await self._next_turn_number(eid)),
                        actor="system",
                        action="hold_watch_wake",
                        thoughts=f"hold_watch woke: {wake_reason}",
                    )
                    await self._append_and_broadcast(eid, wake_turn)
                    to_enqueue.append(eid)
                    continue
                hw_idx = next(
                    (i for i in range(len(event.conversation) - 1, -1, -1)
                     if event.conversation[i].action == "hold_watch"),
                    -1,
                )
                if hw_idx < 0:
                    logger.warning("hold_watch state without hold_watch turn for %s, force-waking", eid)
                    self._hold_watch_events.pop(eid)
                    self._hold_watch_park_time.pop(eid, None)
                    to_enqueue.append(eid)
                    continue
                has_unread_hw = any(
                    t.status.value == "delivered"
                    for t in event.conversation[hw_idx + 1:]
                )
                if has_unread_hw:
                    self._hold_watch_events.pop(eid)
                    self._hold_watch_park_time.pop(eid, None)
                    to_enqueue.append(eid)
                    continue
                park_time = self._hold_watch_park_time.get(eid, 0)
                if time.time() - park_time > 600:
                    self._hold_watch_events.pop(eid)
                    self._hold_watch_park_time.pop(eid, None)
                    ttl_turn = ConversationTurn(
                        turn=(await self._next_turn_number(eid)),
                        actor="system",
                        action="hold_watch_wake",
                        thoughts="hold_watch TTL expired (600s). Reassessing.",
                    )
                    await self._append_and_broadcast(eid, ttl_turn)
                    to_enqueue.append(eid)
                    continue
                continue  # Skip standard enqueue AND safety net for hold_watch events

            # JARVIS wait check
            if eid in self._waiting_for_jarvis:
                wait_start = self._waiting_for_jarvis[eid]
                jarvis_reply = any(
                    t.actor == "jarvis" and t.action == "message"
                    and (t.timestamp or 0.0) > wait_start
                    for t in event.conversation
                )
                if jarvis_reply:
                    self._clear_jarvis_wait(eid)
                    self._last_processed[eid] = time.time()
                    to_enqueue.append(eid)
                continue

            # Trailing error turn gate (exponential backoff & human escalation)
            trailing_errors, trailing_error_turns = _count_trailing_brain_turns(
                event.conversation, action="error",
            )

            if trailing_errors > 0:
                if trailing_errors >= _MAX_TRAILING_BRAIN_ERRORS:
                    if eid not in self._escalated_error_events:
                        # Re-check right before acting: a worker/lock may have become active across the scan's awaits.
                        if self._escalation_blocked(eid):
                            logger.debug(f"Scan: skip error escalation for {eid} (worker/lock active)")
                            continue
                        if (
                            event.source not in ("chat", "slack", "jarvis")
                            and all(self._is_transient_llm_error_turn(t) for t in trailing_error_turns)
                        ):
                            summary = f"Event {eid} halted with {trailing_errors} transient errors."
                            if await self._handoff_transient_error_to_jarvis(
                                eid, summary, self.get_system_stability_snapshot(),
                            ):
                                continue
                        now = time.time()
                        last_retry = self._last_error_retry.get(eid, 0.0)
                        if last_retry > 0.0 and (now - last_retry < 60.0):
                            logger.debug(
                                f"Scan pacing: escalation backoff active for {eid} ({now - last_retry:.1f}s < 60.0s)"
                            )
                            continue
                        self._last_error_retry[eid] = now
                        idle_sec = (now - last_retry) if last_retry > 0.0 else 0.0
                        try:
                            await self._escalate_to_human(
                                eid, event, trailing_errors, idle_sec
                            )
                            self._escalated_error_events.add(eid)
                        except Exception as e:
                            logger.error(f"Failed to escalate {eid} to human after {trailing_errors} errors (will back off 60s): {e}")
                    continue

                last_retry = self._last_error_retry.get(eid, 0.0)
                backoff_seconds = 30.0 * (2 ** (trailing_errors - 1))
                now = time.time()
                if last_retry > 0.0 and (now - last_retry < backoff_seconds):
                    logger.debug(
                        f"Scan pacing: error backoff active for {eid} ({now - last_retry:.1f}s < {backoff_seconds:.1f}s, errors={trailing_errors})"
                    )
                    continue
                self._last_error_retry[eid] = now
            else:
                if eid in self._escalated_error_events:
                    self._escalated_error_events.discard(eid)
                    self._last_error_retry.pop(eid, None)

            # Standard enqueue decision
            has_unread = any(t.status.value == "delivered" for t in event.conversation)
            is_waiting = eid in self._waiting_for_user
            is_locked = eid in self._event_locks and self._event_locks[eid].locked()

            # User-message bypass: if waiting but user sent a DELIVERED message,
            # the user IS the response — their message invalidates the wait state.
            # Scoped to recent turns to avoid matching stale history if mark_turns_evaluated fails.
            # Auth boundary: actor=="user" is set by authenticated ingestion (chat/slack endpoints).
            # Contract (post evt-996e33ec): a DELIVERED user turn is one no completed cycle has
            # seen AND answered (_compute_processed_up_to). Do NOT add a wall-clock guard vs. the
            # park time -- it strands messages that land during the final LLM call (enqueue is
            # dropped while the event is in flight; user parks have no idle backstop).
            # WAITING_APPROVAL is a human authorization gate: untrusted-by-default external
            # evidence (headhunter review feedback) must NOT clear it -- only a real user turn can.
            if event.status == EventStatus.WAITING_APPROVAL:
                _clears_wait = lambda t: t.actor == "user"  # noqa: E731
            else:
                _clears_wait = _is_external_input_turn
            has_user_unread = has_unread and any(
                t.status.value == "delivered" and _clears_wait(t)
                for t in event.conversation[-10:]
            )
            if has_user_unread and is_waiting:
                logger.info(
                    "Scan bypass: delivered user/headhunter-evidence turn(s) %s cleared wait_for_user for %s",
                    [t.turn for t in event.conversation[-10:]
                     if _clears_wait(t) and t.status.value == "delivered"],
                    eid,
                )
                self.clear_waiting(eid)
                is_waiting = False

            if has_unread and not is_waiting and not is_locked:
                to_enqueue.append(eid)
            elif not has_unread and not is_locked:
                time_since = time.time() - self._last_processed.get(eid, 0)
                if not is_waiting and time_since > 60:
                    # Thinking loop guard: if trailing 2+ turns are brain.thoughts
                    trailing_thoughts, _ = _count_trailing_brain_turns(
                        event.conversation, action="thoughts",
                    )

                    if trailing_thoughts >= _MAX_TRAILING_BRAIN_THOUGHTS:
                        bypass_count = self._thinking_bypass_count.get(eid, 0)
                        if bypass_count >= 3:
                            if eid not in self._escalated_thinking_events:
                                if self._escalation_blocked(eid):
                                    logger.debug(f"Scan: skip thinking escalation for {eid} (worker/lock active)")
                                    continue
                                now = time.time()
                                last_bypass = self._thinking_bypass_time.get(eid, 0.0)
                                if last_bypass > 0.0 and (now - last_bypass < 60.0):
                                    continue
                                self._thinking_bypass_time[eid] = now
                                try:
                                    await self._escalate_to_human(
                                        eid, event, trailing_thoughts, time_since
                                    )
                                    self._escalated_thinking_events.add(eid)
                                    logger.warning(
                                        "Escalated %s to human: %d consecutive thoughts after %d bypass attempts",
                                        eid, trailing_thoughts, bypass_count,
                                    )
                                except Exception as e:
                                    logger.error(f"Failed to escalate thinking loop {eid} to human (will back off 60s): {e}")
                            continue

                        now = time.time()
                        last_bypass = self._thinking_bypass_time.get(eid, 0.0)
                        if time_since < 1800.0 or (now - last_bypass) < 300.0:
                            logger.warning(
                                "Thinking loop guard active for %s: %d consecutive brain.thoughts turns (idle %.1fs < 1800s or pacing %.1fs < 300s)",
                                eid, trailing_thoughts, time_since, now - last_bypass,
                            )
                            continue
                        # Bypassing thinking loop guard after 30m idle: pace next attempt for 300s
                        self._thinking_bypass_time[eid] = now
                        self._thinking_bypass_count[eid] = bypass_count + 1
                        logger.info(
                            "Thinking loop safety net bypass: re-processing event %s (idle %.0fs >= 1800s, attempt %d/3)",
                            eid, time_since, bypass_count + 1,
                        )
                        to_enqueue.append(eid)
                        continue
                    else:
                        # Skip reset when the trailing turn is an automated nudge (see M4 in process_event)
                        if eid in self._thinking_bypass_count and not (
                            event.conversation and _is_automated_nudge(event.conversation[-1])
                        ):
                            self._thinking_bypass_count.pop(eid, None)
                            self._thinking_bypass_time.pop(eid, None)
                            self._escalated_thinking_events.discard(eid)

                    logger.info(f"Idle safety net: re-processing event {eid} (idle {time_since:.0f}s)")
                    to_enqueue.append(eid)

        return to_enqueue

    async def _check_jarvis_staleness(self, event_id: str) -> bool:
        """Check if a jarvis-source event has gone stale (no jarvis turn in TTL)."""
        if event_id not in self._waiting_for_jarvis:
            return False
        event = await self.blackboard.get_event(event_id)
        if not event or event.source != "jarvis":
            return False
        ttl = float(os.getenv("JARVIS_STALE_TTL", "120"))
        last_jarvis = max(
            (t.timestamp or 0.0 for t in event.conversation
             if t.actor == "jarvis"),
            default=0.0,
        )
        return (time.time() - last_jarvis) > ttl if last_jarvis else False

    async def _close_stale_jarvis_event(self, event_id: str) -> None:
        """Close a stale jarvis event that exceeded its TTL."""
        logger.warning(f"StalenessGuard: closing stale jarvis event {event_id}")
        self._clear_jarvis_wait(event_id)
        await self._close_and_broadcast(
            event_id,
            summary="JARVIS meta-event timed out (no response within TTL)",
            close_reason="timeout",
        )

    async def _check_chat_staleness(self, event_id: str) -> bool:
        """Check if a chat/slack event in WAITING_APPROVAL has exceeded its TTL."""
        if event_id not in self._waiting_for_user:
            return False
        event = await self.blackboard.get_event(event_id)
        if not event or event.source not in ("chat", "slack"):
            return False
        if event.status != EventStatus.WAITING_APPROVAL:
            return False
        ttl = float(os.getenv("CHAT_STALE_TTL", "5400"))
        last_turn_ts = max(
            (t.timestamp or 0.0 for t in event.conversation),
            default=0.0,
        )
        return (time.time() - last_turn_ts) > ttl if last_turn_ts else False

    async def _close_stale_chat_event(self, event_id: str) -> None:
        """Close a stale chat/slack event that exceeded its approval TTL."""
        logger.warning(f"StalenessGuard[chat]: closing stale chat event {event_id}")
        self._waiting_for_user.pop(event_id, None)
        await self._close_and_broadcast(
            event_id,
            summary="Chat session timed out waiting for user approval",
            close_reason="timeout",
        )

    def _get_conversation_timeout(self, event: "EventDocument") -> int:
        """Domain-aware idle timeout: CASUAL=600s, default=900s. Safe for None domain."""
        from ..models import EventEvidence
        evidence = event.event.evidence if event.event else None
        domain = None
        if isinstance(evidence, EventEvidence):
            domain = evidence.brain_domain or evidence.domain
        if domain and str(domain).lower() == "casual":
            return _safe_int_env("IDLE_TIMEOUT_CASUAL_SEC", 600)
        return _safe_int_env("IDLE_TIMEOUT_CONVERSATION_SEC", 900)

    async def _idle_timeout_warn(self, event_id: str) -> None:
        """Send idle timeout warning to user (Slack thread or dashboard turn).

        Only reachable via a schedule() call, and the only remaining call site is
        request_user_approval's WAITING_APPROVAL park -- wait_for_user (explicit tool
        and implicit terminal-text-response parks) never schedules an idle timeout.
        """
        if event_id not in self._waiting_for_user:
            logger.debug("Idle timeout warn aborted for %s: no longer waiting", event_id)
            return
        event = await self.blackboard.get_event(event_id)
        if not event or event.status == "closed":
            self._waiting_for_user.pop(event_id, None)
            return
        warning_text = "If nothing else is needed, I'll close this in 5 minutes."
        if event.source == "slack" and event.slack_channel_id and event.slack_thread_ts:
            slack_channel = self._get_slack_channel()
            if slack_channel:
                try:
                    await slack_channel._app.client.chat_postMessage(
                        channel=event.slack_channel_id,
                        thread_ts=event.slack_thread_ts,
                        text=f":hourglass: {warning_text}",
                    )
                    logger.info(f"Idle timeout warning posted to Slack thread for {event_id}")
                    return
                except Exception as e:
                    logger.warning(f"Slack idle warning failed for {event_id}, falling back to turn: {e}")
        turn = ConversationTurn(
            turn=(await self._next_turn_number(event_id)),
            actor="brain",
            action="response",
            thoughts=warning_text,
        )
        await self._append_and_broadcast(event_id, turn)
        logger.info(f"Idle timeout warning turn for {event_id}")

    async def _idle_timeout_close(self, event_id: str) -> None:
        """Auto-close event after idle timeout (with race guard).

        Only reachable via a schedule() call, and the only remaining call site is
        request_user_approval's WAITING_APPROVAL park -- wait_for_user (explicit tool
        and implicit terminal-text-response parks) never schedules an idle timeout.
        """
        if event_id not in self._waiting_for_user:
            logger.info(f"Idle timeout close aborted for {event_id}: no longer waiting")
            return
        logger.warning(f"Idle timeout: auto-closing {event_id}")
        self._waiting_for_user.pop(event_id, None)
        await self._close_and_broadcast(
            event_id,
            summary="Automatically closed after idle timeout (no user response).",
            close_reason="idle_timeout",
        )

    # =========================================================================
    # Helpers
    # =========================================================================

    async def _is_event_closed(self, event_id: str) -> bool:
        """Fresh Redis check: True if event is closed or missing."""
        ev = await self.blackboard.get_event(event_id)
        return not ev or ev.status == EventStatus.CLOSED

    async def _next_turn_number(self, event_id: str) -> int:
        """Get the next turn number for an event."""
        event = await self.blackboard.get_event(event_id)
        if event:
            return len(event.conversation) + 1
        return 1


_extract_bot_instructions = Brain._extract_bot_instructions

