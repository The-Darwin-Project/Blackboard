# Graph Report - Blackboard  (2026-12-03)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 6642 nodes · 16373 edges · 260 communities (115 shown, 145 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1332 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `41f0b734`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- logging
- Brain
- client.ts
- brain.py
- IAMDatabasePool
- queue.py
- PrincipalContext
- typing
- os
- IAMNotFoundError
- src/models.py
- EventDocument
- tool_gates.py
- EventRepository
- credentials.js
- WorkspaceInspector.tsx
- Archivist
- EventSidebar.tsx
- iam.ts
- GitLabPlatform
- gemini_client.py
- dispatch.py
- App.tsx
- colors.ts
- ._process_with_llm
- api/types.ts
- llm/__init__.py
- ReconcileScheduler
- UserContext
- jenkins-mcp.js
- ref_react
- TurnBubble.tsx
- iam_me.py
- Any
- types.py
- Headhunter
- Aligner
- _BrainToolContext
- ToolContext
- WorkspaceCenterStage.tsx
- nightwatcher_tools.py
- cli-executor.js
- get_quota_registry
- KargoObserver
- ._drain_platform_phase_ab
- .get_service
- handlers_integration.py
- storage-recycler.js
- auth.py
- normalize_email
- ArchitectureGraph.tsx
- VcsPlatformPort
- jenkins_observer.py
- SlackChannel
- IAMRepositoryPort
- ws-client.js
- ConversationTurn
- NightwatcherObserver
- ref_lucide_react
- .poll_work_items
- KnowledgeGraphStore
- _run
- BoolOutcome
- useOpsControl
- TokenMeter
- json
- StateWatcher
- CortexGraph.tsx
- spawn_event_namer_task
- useCortexData.ts
- .list_observations
- server.js
- EventDrillDown.tsx
- Any
- formatter.py
- DashboardWSAdapter
- BrainSkillLoader
- llm_error_classifier.py
- ._poll_issues
- cognitive_graph.py
- SlackAccessGate
- JenkinsAdapter
- LiveAPIAdapter
- PulseBatch
- VectorStore
- slack_approvals.py
- ArgoCDObserver
- create_schedule
- NeuronInfoPanel.tsx
- TokenUtilizationPage.tsx
- GitHubPlatform
- JenkinsObserver
- Request
- TopologyRepository
- GitHubAppAuth
- NodeInspector.tsx
- tool_router.py
- AsyncGitHubClient
- reconcile.py
- HeadhunterCircuitBreaker
- claude-guard.js
- ReflexSearcher
- start_headhunter_task
- ArchitectureEvent
- cli-setup.js
- EphemeralProvisioner
- get_report
- catalog-skills.js
- slack.py
- JiraIncidentAdapter
- JarvisPeerPort
- .create_platform_event
- HeadhunterJira
- headhunter_pending_todos
- ObservationRepository
- ShiftsPage.tsx
- ._feedback_reject_reason
- EscalationRepository
- OIDCKeyAdapter
- maintainers.py
- ._poll_pr_feedback
- approval_blocks.py
- event_to_markdown
- JenkinsPlatformPort
- KubernetesSpawnHealthAdapter
- BrainLifecyclePort
- ._discover
- ScheduleCreateRequest
- MultiInstallationManager
- ._connect
- handlers_planning.py
- .poll_review_feedback_all_installations
- ._process_candidates
- ScheduleRepository
- generate_map.py
- ._poll_and_stage
- ._extract_context_flags
- evaluate_gates
- IdleTimeoutManager
- JarvisMemoryPage.tsx
- ._process_message
- handlers_state.py
- .fetch_context
- cortex/types.ts
- usage-tracker.js
- ._authorize_plan_decision
- create_chat_event
- GitLabTokenAuth
- resolve_live_head_sha
- CortexLiveFeed.tsx
- SpawnPollResult
- format_jira_for_llm
- has_unevaluated_close_blocker
- AuthzCachePort
- BrainIntrospectionPort
- .has_reeval_signal
- build_gate_context
- useDeferCountdown.ts
- _is_event_closed_or_missing
- ._evaluate_health
- schema.py
- ConversationMessage
- TimeKeeperObserver
- sweep_dangling_approvals
- CortexRepository
- adf_to_markdown
- ._cleanup_stale_events
- ._detect_repetition_collapse
- QuotaPoolRegistry
- update_schedule
- update_notebook_note
- get_current_shift
- llm_stats
- state.js
- io
- _split_partial_control_token
- build_manifest_table
- OIDCKeyPrewarmMiddleware
- list_failed_stages
- rename_observation
- _md_table_to_text
- .__init__
- DispatchMetrics
- ._wait_for_registration
- handle_recall_pruned_turns
- LLMPort
- submit_feedback
- get_notebook
- _compute_processed_up_to
- LLMStreamTTFBTimeoutError
- delete_notebook_note
- delete_observation
- get_intermediate_tools
- report_tampering
- get_event_flow
- findDuplicateJsonKeys.ts
- gh-wrapper.sh
- huddleSendMessage.sh
- sendResults.sh
- _is_external_input_turn
- _sanitize_override_reason
- _select_dispatch_tier
- process_stream_call_syntax_buffer
- diagnose_rejection
- GateDefinition
- _pred_dispatch_defer
- _pred_hard_strip_defer
- _pred_idle_agent_wait
- _pred_jarvis_wait
- _pred_obs_plateau
- _pred_silent_park
- _tools_wait_loop

## God Nodes (most connected - your core abstractions)
1. `BlackboardState` - 332 edges
2. `Brain` - 170 edges
3. `ConversationTurn` - 157 edges
4. `ToolContext` - 103 edges
5. `EventDocument` - 102 edges
6. `GateContext` - 100 edges
7. `GitHubPlatform` - 99 edges
8. `EventRepository` - 97 edges
9. `Headhunter` - 89 edges
10. `fetchApi()` - 83 edges

## Surprising Connections (you probably didn't know these)
- `DashboardWSAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/dashboard_ws.py → src/state/blackboard.py
- `LiveAPIAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/live_api_adapter.py → src/state/blackboard.py
- `Brain` --uses--> `BlackboardState`  [INFERRED]
  src/agents/brain.py → src/state/blackboard.py
- `handle_record_observation()` --uses--> `BlackboardState`  [INFERRED]
  src/agents/handlers_observations.py → src/state/blackboard.py
- `HeadhunterJira` --uses--> `BlackboardState`  [INFERRED]
  src/agents/headhunter_jira.py → src/state/blackboard.py

## Import Cycles
- None detected.

## Communities (260 total, 145 thin omitted)

### Community 1 - "logging"
Cohesion: 0.02
Nodes (44): Architect, AgentClient, Developer, set_incident_options(), SysAdmin, require_authenticated_if_enabled(), set_oidc_adapter(), get_aligner() (+36 more)

### Community 2 - "Brain"
Cohesion: 0.03
Nodes (9): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _is_participant_turn(), _sanitize_error_text() (+1 more)

### Community 3 - "client.ts"
Cohesion: 0.03
Nodes (104): ApiError, approveEvent(), bulkDeleteObservations(), createChatEvent(), deleteNote(), deleteObservation(), exportObservations(), ExtractionResult (+96 more)

### Community 4 - "brain.py"
Cohesion: 0.03
Nodes (41): _sanitize_lesson_text(), _close_unanswered_fc(), _contents_have_pruned_or_decayed(), _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts() (+33 more)

### Community 5 - "IAMDatabasePool"
Cohesion: 0.05
Nodes (39): IAMDatabaseUnavailableError, IAMInternalError, IAMValidationError, IdpManagedError, ResourceAlreadyBoundError, TeamMembershipClaim, IAMDatabasePool, _init_conn() (+31 more)

### Community 6 - "queue.py"
Cohesion: 0.04
Nodes (52): get_token_meter(), can_override_domain(), can_rename_event(), _normalize_email(), get_archivist(), EventStatus, aligner_pending_items(), apply_lessons() (+44 more)

### Community 7 - "PrincipalContext"
Cohesion: 0.05
Nodes (41): IAMError, PrincipalContext, get_iam_cache(), create_binding(), delete_binding(), list_bindings(), update_binding(), create_assistance_request() (+33 more)

### Community 8 - "typing"
Cohesion: 0.04
Nodes (13): PlatformBreakerStatus, PlatformSnapshot, _safe_int(), create_adapter(), record_token_usage(), Pulse, EventEvidence, FlowCollector (+5 more)

### Community 9 - "os"
Cohesion: 0.04
Nodes (27): _get_static_maintainer_emails(), _parse_priority_aging_sec(), dex_proxy(), list_incidents(), approve_mission(), dismiss_mission(), _infer_phase(), _jira_config() (+19 more)

### Community 10 - "IAMNotFoundError"
Cohesion: 0.06
Nodes (22): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError, IAMNotFoundError (+14 more)

### Community 11 - "src/models.py"
Cohesion: 0.04
Nodes (37): _extract_accepted_domain(), AppNode, ApprovalCommitResult, ChatRequest, ChatResponse, EventInput, EventMetrics, EventType (+29 more)

### Community 12 - "EventDocument"
Cohesion: 0.03
Nodes (21): _init_tool_names(), _strip_tool_names(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+13 more)

### Community 13 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 15 - "credentials.js"
Cohesion: 0.06
Nodes (71): is429Error(), registerMCPsAndHooks(), removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), swapActiveRules(), writeAgyMcpServer(), writeClaudeMcpServer() (+63 more)

### Community 16 - "WorkspaceInspector.tsx"
Cohesion: 0.05
Nodes (64): submitApprovalDecision(), ApprovalOption, CiContext, ConversationTurn, DecisionPayload, EventEvidence, TokenUsageDict, ApprovalDecisionCard() (+56 more)

### Community 18 - "EventSidebar.tsx"
Cohesion: 0.06
Nodes (66): getJiraMissions(), HeadhunterTodo, postJiraAction(), JenkinsPendingItem, JiraMission, ContextMenu(), ContextMenuItem, ContextMenuProps (+58 more)

### Community 19 - "iam.ts"
Cohesion: 0.11
Nodes (62): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+54 more)

### Community 20 - "GitLabPlatform"
Cohesion: 0.06
Nodes (4): GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch()

### Community 21 - "gemini_client.py"
Cohesion: 0.06
Nodes (22): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+14 more)

### Community 22 - "dispatch.py"
Cohesion: 0.05
Nodes (16): AgentConnection, AgentRegistry, agent_websocket_handler(), _heartbeat(), _build_prompt(), _check_security(), consume_wake_task(), _dispatch_timeout_s() (+8 more)

### Community 23 - "App.tsx"
Cohesion: 0.05
Nodes (49): getConfig(), getWSAuthFailureCallback(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AppConfig, AuthConfig, App() (+41 more)

### Community 24 - "colors.ts"
Cohesion: 0.07
Nodes (44): getReport(), getReports(), ReportFull, ReportMeta, DeferCountdownBar(), CompactCardStrip(), EventHistory(), TimeRange (+36 more)

### Community 25 - "._process_with_llm"
Cohesion: 0.04
Nodes (14): _batch_is_terminal_for_flush(), _BatchContext, _ensure_recall_tool_if_needed(), _is_close_phase_fc(), _QuotaShedState, _retry_backoff_delay(), _wait_for_user_admissible(), can_transition_to_close() (+6 more)

### Community 26 - "api/types.ts"
Cohesion: 0.04
Nodes (65): getAgents(), getKargoStages(), AdminSource, Agent, AgentRegistryEntry, AppNode, ApprovalEffect, ApprovalErrorKind (+57 more)

### Community 27 - "llm/__init__.py"
Cohesion: 0.05
Nodes (10): ClaudeAdapter, get_quota_tracker(), reset_quota_registry(), QuotaExhaustedError, QuotaTracker, RequestExceedsBurstError, Reservation, FunctionCall (+2 more)

### Community 28 - "ReconcileScheduler"
Cohesion: 0.04
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 29 - "UserContext"
Cohesion: 0.06
Nodes (25): can_approve_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_valid_bff_token(), require_auth(), resolve_approval_identity() (+17 more)

### Community 30 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 31 - "ref_react"
Cohesion: 0.07
Nodes (50): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), ExtractedCorrection, ExtractedLesson (+42 more)

### Community 32 - "TurnBubble.tsx"
Cohesion: 0.08
Nodes (42): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), submitFeedback(), ApprovalResolution, MessageStatus, ApprovalResolvedSummary() (+34 more)

### Community 33 - "iam_me.py"
Cohesion: 0.07
Nodes (24): is_auth_enabled(), require_obs_admin(), has_stateless_admin(), has_stateless_approver(), _lower_set(), require_authenticated_if_enabled(), resolve_principal(), resolve_principal_from_user() (+16 more)

### Community 34 - "Any"
Cohesion: 0.07
Nodes (23): _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _collect_turn_overlay_part(), _extract_accepted_phase() (+15 more)

### Community 35 - "types.py"
Cohesion: 0.06
Nodes (23): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled(), parse_tpm_limit() (+15 more)

### Community 39 - "ToolContext"
Cohesion: 0.07
Nodes (13): _consecutive_tpm_defers(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_select_agent(), _max_tpm_reserve_defers(), _sticky_work_style(), handle_defer_event() (+5 more)

### Community 40 - "WorkspaceCenterStage.tsx"
Cohesion: 0.08
Nodes (36): updateEventTitle(), AgentStreamCard(), AgentStreamCardProps, MessageCards(), CopyButton(), CopyButtonProps, DEFAULT_POS, DEFAULT_SIZE (+28 more)

### Community 41 - "nightwatcher_tools.py"
Cohesion: 0.08
Nodes (23): PulseContext, ShiftIncident, ShiftInvestigation, extract_full_links(), build_extend_tool(), build_report_tool(), build_summary_tool(), execute_tool() (+15 more)

### Community 42 - "cli-executor.js"
Cohesion: 0.08
Nodes (41): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog(), createLineUsageEmitter() (+33 more)

### Community 43 - "get_quota_registry"
Cohesion: 0.09
Nodes (21): Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, handle_google_web_search(), get_quota_registry(), acquire_raw_genai() (+13 more)

### Community 44 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 45 - "._drain_platform_phase_ab"
Cohesion: 0.08
Nodes (10): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue(), _try_queue_issue() (+2 more)

### Community 46 - ".get_service"
Cohesion: 0.06
Nodes (5): get_event_document(), get_mermaid_diagram(), get_service_details(), get_topology(), list_services()

### Community 47 - "handlers_integration.py"
Cohesion: 0.08
Nodes (21): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+13 more)

### Community 48 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 49 - "auth.py"
Cohesion: 0.07
Nodes (15): can_append_message(), get_kg_store(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), shutdown_iam_lifespan() (+7 more)

### Community 50 - "normalize_email"
Cohesion: 0.08
Nodes (8): collect_extra_lookup_groups(), AuthzCacheSubscriber, RedisAuthzCache, _health_supervisor_loop(), init_iam_lifespan(), normalize_email(), JITIdentityReconciler, _lower_set()

### Community 51 - "ArchitectureGraph.tsx"
Cohesion: 0.07
Nodes (30): HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout(), ArchitectureGraphInner(), buildGraph() (+22 more)

### Community 52 - "VcsPlatformPort"
Cohesion: 0.06
Nodes (3): _get_canonical_or_alias(), VcsWorkItem, VcsPlatformPort

### Community 53 - "jenkins_observer.py"
Cohesion: 0.08
Nodes (14): _annotation_replace(), _strip_pipeline_annotations(), _clamp_confidence(), _env_flag(), _parse_job_metadata(), _prepare_console_tail(), _redact_build_parameters(), _redact_match() (+6 more)

### Community 54 - "SlackChannel"
Cohesion: 0.08
Nodes (3): get_agent_notification_text(), get_turn_attachment_color(), SlackChannel

### Community 56 - "ws-client.js"
Cohesion: 0.09
Nodes (29): buildRegisterPayload(), clearIdleTimer(), {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument }, { executeCLIStreaming, prepareResultsDir, is429Error }, { filterSkillsByRole, filterSkillsByMode, swapActiveRules, restoreAllSkills }, fs, handleCancel() (+21 more)

### Community 57 - "ConversationTurn"
Cohesion: 0.16
Nodes (25): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue() (+17 more)

### Community 58 - "NightwatcherObserver"
Cohesion: 0.09
Nodes (8): ShiftReport, _append_user_turn(), _env_float(), _env_int(), NightwatcherObserver, _finalize_analysis_handover(), build_report_iteration_prompt(), build_summary_prompt()

### Community 59 - "ref_lucide_react"
Cohesion: 0.11
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 61 - "KnowledgeGraphStore"
Cohesion: 0.11
Nodes (6): get_graph_context(), translate_to_lookups(), _acquire(), KnowledgeGraphStore, _sanitize(), _with_timeout()

### Community 64 - "useOpsControl"
Cohesion: 0.12
Nodes (27): Dashboard(), GridTile(), GridTileProps, TileType, InlineMarkdownViewer(), EmptyState(), LayoutMode, StreamGrid() (+19 more)

### Community 65 - "TokenMeter"
Cohesion: 0.08
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 66 - "json"
Cohesion: 0.10
Nodes (9): _format_graph_context(), _parse_props(), _sanitize(), deserialize_principal(), is_break_glass(), publish_invalidation(), serialize_principal(), _encode_cursor() (+1 more)

### Community 67 - "StateWatcher"
Cohesion: 0.08
Nodes (4): PollFn, _QueueEntry, StateWatcher, _Subscription

### Community 68 - "CortexGraph.tsx"
Cohesion: 0.11
Nodes (24): eventColor(), getExecutiveNeurons(), getStructuralEdges(), DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes (+16 more)

### Community 69 - "spawn_event_namer_task"
Cohesion: 0.13
Nodes (8): spawn_event_namer_task(), handle_app_home_opened(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), on_dm_message(), fallback_title()

### Community 70 - "useCortexData.ts"
Cohesion: 0.17
Nodes (27): getCognitiveGraph(), getCortexActivity(), getKGServiceDetail(), getKGServices(), getKGStats(), getKnowledgeById(), getMemory(), getRecentPulses() (+19 more)

### Community 71 - ".list_observations"
Cohesion: 0.07
Nodes (5): get_all_journal(), get_service_journal(), get_event_observations(), get_global_observations(), export_observations()

### Community 72 - "server.js"
Cohesion: 0.08
Nodes (21): hasRegistryCredentials(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), fetchEventDocument(), fs (+13 more)

### Community 73 - "EventDrillDown.tsx"
Cohesion: 0.13
Nodes (22): getEventPulses(), BrainCore(), CortexDevPage(), devQueryClient, CortexLiveFeedProps, EventDrillDown(), EventDrillDownProps, FRICTION_COLORS (+14 more)

### Community 74 - "Any"
Cohesion: 0.12
Nodes (3): VcsContext, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 75 - "formatter.py"
Cohesion: 0.11
Nodes (12): build_access_denied_home_view(), build_home_tab_view(), _context_line(), create_feedback_block(), format_event_summary(), format_plan_block(), format_task_card(), format_tool_result_blocks() (+4 more)

### Community 76 - "DashboardWSAdapter"
Cohesion: 0.13
Nodes (4): DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _strip_expired_roles()

### Community 78 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 80 - "cognitive_graph.py"
Cohesion: 0.11
Nodes (11): get_pulse_tracker(), dismiss_proposals(), DismissRequest, get_all_shadow_interventions(), get_cognitive_graph(), get_cortex_activity(), get_cortex_status(), get_event_shadow_interventions() (+3 more)

### Community 84 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 86 - "slack_approvals.py"
Cohesion: 0.17
Nodes (13): get_user_from_slack(), _md_to_mrkdwn(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error() (+5 more)

### Community 88 - "create_schedule"
Cohesion: 0.08
Nodes (5): create_schedule(), delete_schedule(), get_schedule(), list_schedules(), toggle_schedule()

### Community 89 - "NeuronInfoPanel.tsx"
Cohesion: 0.11
Nodes (23): KGServiceDetail, AGENTS, DOMAINS, HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS, PHASE_TOOL_PRIORITY, PHASES (+15 more)

### Community 90 - "TokenUtilizationPage.tsx"
Cohesion: 0.19
Nodes (18): getFlowHistory(), getLlmTelemetry(), FlowSnapshot, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES, SparkCard(), SparkCardProps (+10 more)

### Community 93 - "Request"
Cohesion: 0.12
Nodes (11): _acquire_hh_poll_lock(), _busy_lock_response(), _get_headhunter_or_503(), headhunter_item_action(), HeadhunterItemActionRequest, _hh_breaker_dep(), _hh_item_dep(), _hh_poll_dep() (+3 more)

### Community 96 - "NodeInspector.tsx"
Cohesion: 0.14
Nodes (19): getEvents(), ArchitectureEvent, ArgoCDOperation, ActivityStream(), ArchitectureGraph(), EVENT_LABELS, EventItem(), EventItemProps (+11 more)

### Community 97 - "tool_router.py"
Cohesion: 0.10
Nodes (5): handle_report_incident(), _resolve_escalation_scope(), IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 98 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 99 - "reconcile.py"
Cohesion: 0.18
Nodes (10): generate_phase_tool_map(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main() (+2 more)

### Community 101 - "claude-guard.js"
Cohesion: 0.15
Nodes (15): classifyInChild(), claudeMergeGuard(), { execFile, spawn }, gitHead(), GUARD_SCRIPT, { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard, path (+7 more)

### Community 104 - "ArchitectureEvent"
Cohesion: 0.13
Nodes (3): ArchitectureEvent, list_events(), MetricsRepository

### Community 105 - "cli-setup.js"
Cohesion: 0.13
Nodes (17): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+9 more)

### Community 107 - "get_report"
Cohesion: 0.11
Nodes (6): get_report(), list_reports(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa()

### Community 108 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 109 - "slack.py"
Cohesion: 0.11
Nodes (6): extract_tables(), _replace(), _md_table_to_block_kit(), table_block_to_code_block(), _PlanDecision, _mask_email()

### Community 110 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 115 - "headhunter_pending_todos"
Cohesion: 0.18
Nodes (12): _extract_snapshot_items(), _github_active_item(), headhunter_pending_todos(), _normalized_row_keys(), headhunter_platform_status(), _match_snapshot_item(), _pending_row_keys(), _read_headhunter_snapshot_safe() (+4 more)

### Community 117 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (16): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+8 more)

### Community 119 - "._feedback_reject_reason"
Cohesion: 0.14
Nodes (6): _bot_login(), _csv_env(), _consider(), _mention_pattern(), _review_ignore_logins(), _review_trusted_associations()

### Community 124 - "maintainers.py"
Cohesion: 0.20
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 125 - "._poll_pr_feedback"
Cohesion: 0.13
Nodes (3): _is_slash_command_only(), _iso(), _parse_ts()

### Community 126 - "approval_blocks.py"
Cohesion: 0.27
Nodes (10): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+2 more)

### Community 127 - "event_to_markdown"
Cohesion: 0.19
Nodes (5): CIAnalysis, _esc(), _esc_join(), event_to_markdown(), get_github_auth()

### Community 128 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 136 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 138 - "._process_candidates"
Cohesion: 0.15
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 140 - "generate_map.py"
Cohesion: 0.19
Nodes (5): _enumerate_gates(), _GateInfo, _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 142 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 143 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 145 - "JarvisMemoryPage.tsx"
Cohesion: 0.27
Nodes (12): dismissProposals(), EnhancementProposal, getHandoffReports(), getProposals(), HandoffReport, FilterMode, formatDate(), formatTime() (+4 more)

### Community 149 - "handlers_state.py"
Cohesion: 0.26
Nodes (5): handle_classify_event(), handle_request_user_approval(), handle_wait_for_user(), ApprovalOption, synthesize_default_options()

### Community 151 - "cortex/types.ts"
Cohesion: 0.21
Nodes (10): EventSource, PulseTimelineProps, CognitiveGraphResponse, CortexHeartbeatMessage, FrictionIndicator, FrictionPattern, MessageClass, NeuronVisual (+2 more)

### Community 152 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 154 - "create_chat_event"
Cohesion: 0.20
Nodes (3): ChatEventRequest, ChatEventResponse, create_chat_event()

### Community 156 - "resolve_live_head_sha"
Cohesion: 0.25
Nodes (5): _effective_gitlab_context(), _effective_kargo_context(), _is_vcs_backed_event(), resolve_live_head_sha(), verify_merge_guard()

### Community 157 - "CortexLiveFeed.tsx"
Cohesion: 0.27
Nodes (9): CortexHeartbeat(), CortexHeartbeatProps, ensureKeyframes(), CortexLiveFeed(), FILTER_PILLS, FilterKey, getStoredFilter(), MESSAGE_STYLES (+1 more)

### Community 161 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 169 - "build_gate_context"
Cohesion: 0.22
Nodes (4): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index()

### Community 170 - "useDeferCountdown.ts"
Cohesion: 0.47
Nodes (7): DeferCountdownState, useDeferCountdown(), computeDeferProgress(), DeferTimeline, formatDeferRemaining(), inferDeferFromConversation(), resolveDeferTimeline()

### Community 180 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 187 - "get_current_shift"
Cohesion: 0.29
Nodes (3): get_current_shift(), get_shift_detail(), list_shifts()

### Community 189 - "state.js"
Cohesion: 0.33
Nodes (4): { AGENT_ROLE }, _blackboardTurns, _inboundMessages, _teammateMessages

### Community 198 - "_split_partial_control_token"
Cohesion: 0.33
Nodes (3): is_partial_control_token(), _split_partial_control_token(), strip_trailing_partial_control_token()

### Community 199 - "build_manifest_table"
Cohesion: 0.33
Nodes (3): build_manifest_table(), build_system_prompt(), extract_event_links()

### Community 209 - "handle_recall_pruned_turns"
Cohesion: 0.50
Nodes (3): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int()

## Knowledge Gaps
- **145 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `logging`, `Brain`, `brain.py`, `._validate_gitlab_ids`, `queue.py`, `typing`, `os`, `src/models.py`, `EventDocument`, `ScheduleRepository`, `._process_with_llm`, `create_chat_event`, `UserContext`, `Any`, `nightwatcher_tools.py`, `_is_event_closed_or_missing`, `get_quota_registry`, `.get_service`, `ConversationMessage`, `sweep_dangling_approvals`, `._update_event_vcs_context`, `jenkins_observer.py`, `ConversationTurn`, `update_notebook_note`, `get_current_shift`, `update_schedule`, `NightwatcherObserver`, `.list_observations`, `rename_observation`, `._restage_pending_signal`, `DashboardWSAdapter`, `._stage_pending_signal`, `.__init__`, `LiveAPIAdapter`, `submit_feedback`, `get_notebook`, `._count_pending`, `._downsample_snapshots`, `create_schedule`, `delete_notebook_note`, `delete_observation`, `tool_router.py`, `report_tampering`, `ArchitectureEvent`, `get_report`, `slack.py`, `HeadhunterJira`, `headhunter_pending_todos`, `approval_blocks.py`?**
  _High betweenness centrality (0.123) - this node is a cross-community bridge._
- **Are the 86 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 86 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.01106433506044905 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `logging`, `BrainLifecyclePort`, `brain.py`, `queue.py`, `typing`, `src/models.py`, `EventDocument`, `._extract_context_flags`, `IdleTimeoutManager`, `dispatch.py`, `._process_with_llm`, `ReconcileScheduler`, `._resolve_llm_params`, `Any`, `.broadcast`, `._cleanup_stale_events`, `._detect_repetition_collapse`, `ConversationTurn`, `._escalation_blocked`, `StateWatcher`, `DashboardWSAdapter`, `BrainSkillLoader`, `.__init__`, `PulseBatch`, `.append_and_broadcast`, `.count_global_wip`, `.set_headhunter_close_signal`, `ReflexSearcher`, `.create_kargo_event`, `._determine_thinking_params_legacy`, `.get_ephemeral_provisioner`, `.get_incident_adapter`, `.get_staleness_guard_metrics`, `.has_jarvis_waiters`, `._is_event_deferred`, `JarvisPeerPort`, `.last_processed_time`, `slack.py`?**
  _High betweenness centrality (0.068) - this node is a cross-community bridge._
- **Are the 20 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `ReflexSearcher`) actually correct?**
  _`Brain` has 20 INFERRED edges - model-reasoned connections that need verification._
- **Should `logging` be split into smaller, more focused modules?**
  _Cohesion score 0.021393927313799747 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `logging`, `Brain`, `BrainLifecyclePort`, `brain.py`, `.resolve_approval_decision`, `queue.py`, `typing`, `handlers_planning.py`, `src/models.py`, `EventDocument`, `EventRepository`, `GitLabPlatform`, `handlers_state.py`, `._process_with_llm`, `._authorize_plan_decision`, `create_chat_event`, `UserContext`, `Any`, `types.py`, `Aligner`, `ToolContext`, `get_quota_registry`, `._tool_send_event_message`, `handlers_integration.py`, `sweep_dangling_approvals`, `._cleanup_stale_events`, `SlackChannel`, `spawn_event_namer_task`, `formatter.py`, `DashboardWSAdapter`, `handle_recall_pruned_turns`, `LiveAPIAdapter`, `_compute_processed_up_to`, `GitHubPlatform`, `.append_and_broadcast`, `tool_router.py`, `.create_kargo_event`, `slack.py`, `_is_external_input_turn`, `._poll_pr_feedback`, `approval_blocks.py`?**
  _High betweenness centrality (0.051) - this node is a cross-community bridge._