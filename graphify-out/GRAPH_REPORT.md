# Graph Report - Blackboard  (2026-12-06)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 6641 nodes · 16372 edges · 241 communities (109 shown, 132 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1332 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `d8286c26`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- client.ts
- Brain
- main.py
- brain.py
- queue.py
- typing
- time
- colors.ts
- ref_lucide_react
- types.py
- IAMDatabasePool
- EventEvidence
- PrincipalContext
- EventDocument
- IAMNotFoundError
- tool_gates.py
- EventRepository
- credentials.js
- EventSidebar.tsx
- iam.ts
- GitLabPlatform
- gemini_client.py
- ReconcileScheduler
- llm/__init__.py
- ArchitectureGraph.tsx
- App.tsx
- os
- jenkins-mcp.js
- ._process_with_llm
- WorkspaceInspector.tsx
- iam_me.py
- ref_react
- BaseModel
- approval_decision.py
- Headhunter
- Any
- Aligner
- json
- _BrainToolContext
- UserContext
- cli-executor.js
- get_quota_registry
- KargoObserver
- .get_service
- handlers_integration.py
- ConversationTurn
- ._drain_platform_phase_ab
- storage-recycler.js
- ToolContext
- normalize_email
- WorkspaceTaskItem.tsx
- VcsPlatformPort
- SlackChannel
- IAMRepositoryPort
- ws-client.js
- .poll_work_items
- TimeKeeperPage.tsx
- KnowledgeGraphStore
- _run
- useCortexData.ts
- LiveAPIAdapter
- BoolOutcome
- TokenMeter
- formatter.py
- CortexGraph.tsx
- ._poll_pr_feedback
- StreamGrid.tsx
- .list_observations
- server.js
- IdleTimeoutManager
- Any
- StateWatcher
- BrainSkillLoader
- headhunter_pending_todos
- llm_error_classifier.py
- spawn_event_namer_task
- GitHubPlatform
- ._poll_issues
- cognitive_graph.py
- SlackAccessGate
- JenkinsAdapter
- PulseBatch
- ArgoCDObserver
- create_schedule
- EventDrillDown.tsx
- TokenUtilizationPage.tsx
- handle_select_agent
- JenkinsObserver
- TopologyRepository
- GitHubAppAuth
- .poll_and_process
- _process_decision
- AsyncGitHubClient
- reconcile.py
- ._feedback_reject_reason
- HeadhunterCircuitBreaker
- claude-guard.js
- ReflexSearcher
- start_headhunter_task
- HeadhunterJira
- slack_approvals.py
- ArchitectureEvent
- cli-setup.js
- CortexDevPage.tsx
- EphemeralProvisioner
- get_report
- catalog-skills.js
- JarvisPeerPort
- ObservationRepository
- ShiftsPage.tsx
- EscalationRepository
- OIDCKeyAdapter
- VectorStore
- maintainers.py
- tool_router.py
- JenkinsPlatformPort
- ._normalize_issue
- KubernetesSpawnHealthAdapter
- BrainLifecyclePort
- ._discover
- ScheduleCreateRequest
- MultiInstallationManager
- ._tool_send_event_message
- ._connect
- handlers_planning.py
- .poll_review_feedback_all_installations
- ._process_candidates
- ScheduleRepository
- generate_map.py
- slack.py
- ._poll_and_stage
- Archivist
- _resolve_phase
- ._extract_context_flags
- evaluate_gates
- resolve_live_head_sha
- NeuronInfoPanel.tsx
- .fetch_context
- usage-tracker.js
- approval_blocks.py
- .scroll
- create_chat_event
- GitLabTokenAuth
- cortex-constants.ts
- SpawnPollResult
- has_unevaluated_close_blocker
- knowledge_graph_api.py
- AuthzCachePort
- BrainIntrospectionPort
- PulseBatch
- build_gate_context
- generate_event_title
- ._evaluate_health
- schema.py
- ConversationMessage
- TimeKeeperObserver
- CortexRepository
- adf_to_markdown
- ._cleanup_stale_events
- ._detect_repetition_collapse
- .has_reeval_signal
- QuotaPoolRegistry
- update_schedule
- get_current_shift
- llm_stats
- state.js
- io
- _split_partial_control_token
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
- delete_observation
- get_intermediate_tools
- report_tampering
- get_event_flow
- findDuplicateJsonKeys.ts
- gh-wrapper.sh
- huddleSendMessage.sh
- sendResults.sh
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

## Communities (241 total, 132 thin omitted)

### Community 1 - "client.ts"
Cohesion: 0.02
Nodes (130): ApiError, approveEvent(), bulkDeleteObservations(), deleteNote(), deleteObservation(), exportObservations(), ExtractedCorrection, ExtractedLesson (+122 more)

### Community 2 - "Brain"
Cohesion: 0.03
Nodes (11): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _is_external_input_turn(), _is_participant_turn() (+3 more)

### Community 3 - "main.py"
Cohesion: 0.02
Nodes (38): Architect, AgentClient, Developer, set_incident_options(), SysAdmin, set_oidc_adapter(), get_aligner(), get_architect() (+30 more)

### Community 4 - "brain.py"
Cohesion: 0.03
Nodes (45): _close_unanswered_fc(), _contents_have_pruned_or_decayed(), _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), contents_have_pruned_or_decayed() (+37 more)

### Community 5 - "queue.py"
Cohesion: 0.03
Nodes (65): get_token_meter(), can_override_domain(), can_rename_event(), get_user_from_request(), _normalize_email(), require_auth(), get_archivist(), get_brain() (+57 more)

### Community 6 - "typing"
Cohesion: 0.03
Nodes (23): can_append_message(), prompt_display_name(), require_authenticated_if_enabled(), get_blackboard(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list() (+15 more)

### Community 7 - "time"
Cohesion: 0.03
Nodes (38): JiraIncidentAdapter, agent_websocket_handler(), _heartbeat(), _sanitize_lesson_text(), PulseContext, ShiftIncident, ShiftInvestigation, ShiftReport (+30 more)

### Community 8 - "colors.ts"
Cohesion: 0.04
Nodes (78): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), getReport(), getReports(), submitFeedback(), ReportFull (+70 more)

### Community 9 - "ref_lucide_react"
Cohesion: 0.04
Nodes (83): createChatEvent(), getActiveEvents(), getEventDocument(), getKargoStages(), getWaitingApprovalEvents(), updateEventTitle(), AppConfig, ApprovalErrorKind (+75 more)

### Community 10 - "types.py"
Cohesion: 0.03
Nodes (35): AgentConnection, AgentRegistry, _build_prompt(), _check_security(), _commit_with_task_cap(), consume_wake_task(), _consume(), _dispatch_timeout_s() (+27 more)

### Community 11 - "IAMDatabasePool"
Cohesion: 0.05
Nodes (39): IAMDatabaseUnavailableError, IAMInternalError, IAMValidationError, IdpManagedError, ResourceAlreadyBoundError, TeamMembershipClaim, IAMDatabasePool, _init_conn() (+31 more)

### Community 12 - "EventEvidence"
Cohesion: 0.03
Nodes (30): PlatformBreakerStatus, PlatformSnapshot, _safe_int(), _clamp_confidence(), _parse_job_metadata(), _prepare_console_tail(), _redact_build_parameters(), _redact_match() (+22 more)

### Community 13 - "PrincipalContext"
Cohesion: 0.05
Nodes (41): IAMError, PrincipalContext, get_iam_cache(), create_binding(), delete_binding(), list_bindings(), update_binding(), create_assistance_request() (+33 more)

### Community 14 - "EventDocument"
Cohesion: 0.03
Nodes (22): _build_event_state_tail_block(), _init_tool_names(), _strip_tool_names(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block() (+14 more)

### Community 15 - "IAMNotFoundError"
Cohesion: 0.06
Nodes (22): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError, IAMNotFoundError (+14 more)

### Community 16 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 18 - "credentials.js"
Cohesion: 0.06
Nodes (71): is429Error(), registerMCPsAndHooks(), removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), swapActiveRules(), writeAgyMcpServer(), writeClaudeMcpServer() (+63 more)

### Community 19 - "EventSidebar.tsx"
Cohesion: 0.06
Nodes (70): getAlignerPending(), getHeadhunterPending(), getHeadhunterStatus(), getJenkinsPending(), getJiraMissions(), headhunterItemAction(), HeadhunterItemActionPayload, HeadhunterTodo (+62 more)

### Community 20 - "iam.ts"
Cohesion: 0.11
Nodes (62): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+54 more)

### Community 21 - "GitLabPlatform"
Cohesion: 0.06
Nodes (4): GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch()

### Community 22 - "gemini_client.py"
Cohesion: 0.06
Nodes (22): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+14 more)

### Community 23 - "ReconcileScheduler"
Cohesion: 0.04
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 24 - "llm/__init__.py"
Cohesion: 0.05
Nodes (10): ClaudeAdapter, get_quota_tracker(), reset_quota_registry(), QuotaExhaustedError, QuotaTracker, RequestExceedsBurstError, Reservation, FunctionCall (+2 more)

### Community 25 - "ArchitectureGraph.tsx"
Cohesion: 0.05
Nodes (49): getClosedEvents(), ArchitectureEvent, ArgoCDOperation, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout() (+41 more)

### Community 26 - "App.tsx"
Cohesion: 0.06
Nodes (48): dismissProposals(), EnhancementProposal, getConfig(), getHandoffReports(), getProposals(), getWSAuthFailureCallback(), HandoffReport, setOnUnauthorized() (+40 more)

### Community 27 - "os"
Cohesion: 0.05
Nodes (20): _annotation_replace(), _strip_pipeline_annotations(), _get_static_maintainer_emails(), _env_flag(), is_ocp_group_sync_enabled(), dex_proxy(), list_incidents(), get_github_auth() (+12 more)

### Community 28 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 29 - "._process_with_llm"
Cohesion: 0.04
Nodes (10): _BatchContext, _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), _wait_for_user_admissible(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes() (+2 more)

### Community 30 - "WorkspaceInspector.tsx"
Cohesion: 0.07
Nodes (48): getEvents(), CiContext, ConversationTurn, TokenUsageDict, ActivityStream(), CiContextCard(), CiContextCardProps, ConsoleTailBlock() (+40 more)

### Community 31 - "iam_me.py"
Cohesion: 0.07
Nodes (24): is_auth_enabled(), require_obs_admin(), has_stateless_admin(), has_stateless_approver(), _lower_set(), require_authenticated_if_enabled(), resolve_principal(), resolve_principal_from_user() (+16 more)

### Community 32 - "ref_react"
Cohesion: 0.08
Nodes (48): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), extractLessons(), getLessonById() (+40 more)

### Community 33 - "BaseModel"
Cohesion: 0.04
Nodes (25): AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ChatRequest, ChatResponse, EventInput, EventMetrics (+17 more)

### Community 34 - "approval_decision.py"
Cohesion: 0.07
Nodes (15): DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _strip_expired_roles(), can_approve_event(), resolve_approval_identity(), execute_approval_decision(), ApprovalDecisionOutcome (+7 more)

### Community 36 - "Any"
Cohesion: 0.07
Nodes (23): _build_active_overlay(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _collect_turn_overlay_part(), _extract_accepted_domain(), _extract_accepted_phase() (+15 more)

### Community 38 - "json"
Cohesion: 0.06
Nodes (11): _format_graph_context(), _parse_props(), _sanitize(), deserialize_principal(), is_break_glass(), publish_invalidation(), serialize_principal(), Pulse (+3 more)

### Community 40 - "UserContext"
Cohesion: 0.05
Nodes (19): _claims_to_user(), _get_header(), get_user_from_websocket(), is_valid_bff_token(), UserContext, _validate_jwt(), _validate_raw_email(), approve_mission() (+11 more)

### Community 41 - "cli-executor.js"
Cohesion: 0.08
Nodes (41): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog(), createLineUsageEmitter() (+33 more)

### Community 42 - "get_quota_registry"
Cohesion: 0.09
Nodes (21): Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, handle_google_web_search(), get_quota_registry(), acquire_raw_genai() (+13 more)

### Community 43 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 44 - ".get_service"
Cohesion: 0.05
Nodes (6): get_event_document(), _defer_timeline_fields(), get_mermaid_diagram(), get_service_details(), get_topology(), list_services()

### Community 45 - "handlers_integration.py"
Cohesion: 0.08
Nodes (22): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_notify_user_slack(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context() (+14 more)

### Community 46 - "ConversationTurn"
Cohesion: 0.12
Nodes (25): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue() (+17 more)

### Community 47 - "._drain_platform_phase_ab"
Cohesion: 0.08
Nodes (10): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue(), _try_queue_issue() (+2 more)

### Community 48 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 49 - "ToolContext"
Cohesion: 0.09
Nodes (11): handle_report_incident(), _resolve_escalation_scope(), handle_classify_event(), handle_defer_event(), handle_hold_watch(), handle_request_user_approval(), handle_wait_for_agent(), handle_wait_for_jarvis() (+3 more)

### Community 50 - "normalize_email"
Cohesion: 0.08
Nodes (8): collect_extra_lookup_groups(), AuthzCacheSubscriber, RedisAuthzCache, _health_supervisor_loop(), init_iam_lifespan(), normalize_email(), JITIdentityReconciler, _lower_set()

### Community 51 - "WorkspaceTaskItem.tsx"
Cohesion: 0.09
Nodes (32): AgentStreamCard(), AgentStreamCardProps, MessageCards(), DeferCountdownBar(), STATUS_COLORS, TICKET_COLORS, TicketNodeComponent(), TicketNodeData (+24 more)

### Community 52 - "VcsPlatformPort"
Cohesion: 0.06
Nodes (3): _get_canonical_or_alias(), VcsWorkItem, VcsPlatformPort

### Community 53 - "SlackChannel"
Cohesion: 0.08
Nodes (4): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel

### Community 55 - "ws-client.js"
Cohesion: 0.09
Nodes (29): buildRegisterPayload(), clearIdleTimer(), {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument }, { executeCLIStreaming, prepareResultsDir, is429Error }, { filterSkillsByRole, filterSkillsByMode, swapActiveRules, restoreAllSkills }, fs, handleCancel() (+21 more)

### Community 57 - "TimeKeeperPage.tsx"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 58 - "KnowledgeGraphStore"
Cohesion: 0.11
Nodes (6): get_graph_context(), translate_to_lookups(), _acquire(), KnowledgeGraphStore, _sanitize(), _with_timeout()

### Community 60 - "useCortexData.ts"
Cohesion: 0.14
Nodes (31): getCognitiveGraph(), getCortexActivity(), getKGServiceDetail(), getKGServices(), getKGStats(), getKnowledgeById(), getMemory(), getRecentPulses() (+23 more)

### Community 63 - "TokenMeter"
Cohesion: 0.08
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 64 - "formatter.py"
Cohesion: 0.10
Nodes (15): build_access_denied_home_view(), build_home_tab_view(), _context_line(), create_feedback_block(), _replace(), format_event_summary(), format_plan_block(), format_task_card() (+7 more)

### Community 65 - "CortexGraph.tsx"
Cohesion: 0.12
Nodes (23): eventColor(), getStructuralEdges(), DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor() (+15 more)

### Community 66 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (3): _get_static_maintainer_emails(), _iso(), _parse_ts()

### Community 67 - "StreamGrid.tsx"
Cohesion: 0.14
Nodes (24): Dashboard(), GridTile(), GridTileProps, TileType, InlineMarkdownViewer(), EmptyState(), LayoutMode, StreamGrid() (+16 more)

### Community 68 - ".list_observations"
Cohesion: 0.07
Nodes (5): get_all_journal(), get_service_journal(), get_event_observations(), get_global_observations(), export_observations()

### Community 69 - "server.js"
Cohesion: 0.08
Nodes (21): hasRegistryCredentials(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), fetchEventDocument(), fs (+13 more)

### Community 71 - "Any"
Cohesion: 0.12
Nodes (3): VcsContext, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 72 - "StateWatcher"
Cohesion: 0.09
Nodes (3): _QueueEntry, StateWatcher, _Subscription

### Community 74 - "headhunter_pending_todos"
Cohesion: 0.10
Nodes (14): _extract_snapshot_items(), _github_active_item(), headhunter_pending_todos(), _normalized_row_keys(), headhunter_platform_status(), HeadhunterItemActionRequest, _match_snapshot_item(), _pending_row_keys() (+6 more)

### Community 75 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 76 - "spawn_event_namer_task"
Cohesion: 0.15
Nodes (8): spawn_event_namer_task(), handle_app_home_opened(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), on_dm_message(), fallback_title()

### Community 79 - "cognitive_graph.py"
Cohesion: 0.11
Nodes (11): get_pulse_tracker(), dismiss_proposals(), DismissRequest, get_all_shadow_interventions(), get_cognitive_graph(), get_cortex_activity(), get_cortex_status(), get_event_shadow_interventions() (+3 more)

### Community 82 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 84 - "create_schedule"
Cohesion: 0.08
Nodes (5): create_schedule(), delete_schedule(), get_schedule(), list_schedules(), toggle_schedule()

### Community 85 - "EventDrillDown.tsx"
Cohesion: 0.16
Nodes (21): CortexHeartbeat(), CortexHeartbeatProps, ensureKeyframes(), CortexLiveFeed(), CortexLiveFeedProps, FILTER_PILLS, FilterKey, getStoredFilter() (+13 more)

### Community 86 - "TokenUtilizationPage.tsx"
Cohesion: 0.19
Nodes (18): getFlowHistory(), getLlmTelemetry(), FlowSnapshot, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES, SparkCard(), SparkCardProps (+10 more)

### Community 87 - "handle_select_agent"
Cohesion: 0.11
Nodes (8): _consecutive_tpm_defers(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_select_agent(), _max_tpm_reserve_defers(), _sticky_work_style(), handle_respond_to_jarvis()

### Community 92 - "_process_decision"
Cohesion: 0.15
Nodes (5): get_user_from_slack(), _process_decision(), handle_approve(), handle_approve_sha(), handle_reject()

### Community 93 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 94 - "reconcile.py"
Cohesion: 0.18
Nodes (10): generate_phase_tool_map(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main() (+2 more)

### Community 95 - "._feedback_reject_reason"
Cohesion: 0.11
Nodes (7): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _mention_pattern(), _review_ignore_logins(), _review_trusted_associations()

### Community 97 - "claude-guard.js"
Cohesion: 0.15
Nodes (15): classifyInChild(), claudeMergeGuard(), { execFile, spawn }, gitHead(), GUARD_SCRIPT, { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard, path (+7 more)

### Community 101 - "slack_approvals.py"
Cohesion: 0.22
Nodes (10): extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error(), split_approval_value(), register_approval_handlers() (+2 more)

### Community 102 - "ArchitectureEvent"
Cohesion: 0.13
Nodes (3): ArchitectureEvent, list_events(), MetricsRepository

### Community 103 - "cli-setup.js"
Cohesion: 0.13
Nodes (17): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+9 more)

### Community 104 - "CortexDevPage.tsx"
Cohesion: 0.15
Nodes (14): getEventPulses(), BrainCore(), CortexDevPage(), devQueryClient, EventDrillDown(), MOCK_CORTEX_STATUS, MOCK_EVENT_ID, MOCK_NEURONS (+6 more)

### Community 106 - "get_report"
Cohesion: 0.11
Nodes (6): get_report(), list_reports(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa()

### Community 107 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 111 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (16): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+8 more)

### Community 118 - "maintainers.py"
Cohesion: 0.20
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 119 - "tool_router.py"
Cohesion: 0.14
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 120 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 132 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 134 - "._process_candidates"
Cohesion: 0.15
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 136 - "generate_map.py"
Cohesion: 0.19
Nodes (5): _enumerate_gates(), _GateInfo, _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 137 - "slack.py"
Cohesion: 0.15
Nodes (3): table_block_to_code_block(), _PlanDecision, _mask_email()

### Community 140 - "_resolve_phase"
Cohesion: 0.17
Nodes (5): _batch_is_terminal_for_flush(), _is_close_phase_fc(), can_transition_to_close(), resolve_event_domain(), _resolve_phase()

### Community 141 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 142 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 143 - "resolve_live_head_sha"
Cohesion: 0.23
Nodes (6): _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha(), _is_vcs_backed_event(), resolve_live_head_sha(), verify_merge_guard()

### Community 144 - "NeuronInfoPanel.tsx"
Cohesion: 0.24
Nodes (12): KGServiceDetail, asNumber(), asString(), asStringArray(), Badge(), describeNeuron(), Hdr(), NeuronInfoPanel() (+4 more)

### Community 148 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 149 - "approval_blocks.py"
Cohesion: 0.40
Nodes (8): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata()

### Community 151 - "create_chat_event"
Cohesion: 0.20
Nodes (3): ChatEventRequest, ChatEventResponse, create_chat_event()

### Community 153 - "cortex-constants.ts"
Cohesion: 0.18
Nodes (10): AGENTS, DOMAINS, HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS, PHASE_TOOL_PRIORITY, PHASES, StructuralEdge (+2 more)

### Community 157 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 158 - "knowledge_graph_api.py"
Cohesion: 0.31
Nodes (4): get_kg_store(), get_service_detail(), get_stats(), list_services()

### Community 161 - "PulseBatch"
Cohesion: 0.27
Nodes (9): ActiveEvent, EventSource, KGServiceEntity, CortexGraphProps, GraphLoaderProps, PulseTimelineProps, PulseBatch, WorkspaceTaskItemProps (+1 more)

### Community 165 - "build_gate_context"
Cohesion: 0.22
Nodes (4): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index()

### Community 166 - "generate_event_title"
Cohesion: 0.29
Nodes (3): generate_event_title(), get_adapter(), _get_semaphore()

### Community 173 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 180 - "get_current_shift"
Cohesion: 0.29
Nodes (3): get_current_shift(), get_shift_detail(), list_shifts()

### Community 182 - "state.js"
Cohesion: 0.33
Nodes (4): { AGENT_ROLE }, _blackboardTurns, _inboundMessages, _teammateMessages

### Community 190 - "_split_partial_control_token"
Cohesion: 0.33
Nodes (3): is_partial_control_token(), _split_partial_control_token(), strip_trailing_partial_control_token()

### Community 200 - "handle_recall_pruned_turns"
Cohesion: 0.50
Nodes (3): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int()

## Knowledge Gaps
- **132 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `Brain`, `main.py`, `brain.py`, `queue.py`, `typing`, `time`, `ScheduleRepository`, `slack.py`, `EventEvidence`, `_resolve_phase`, `EventDocument`, `create_chat_event`, `BaseModel`, `approval_decision.py`, `Any`, `UserContext`, `ConversationMessage`, `get_quota_registry`, `._update_event_vcs_context`, `.get_service`, `ConversationTurn`, `update_schedule`, `get_current_shift`, `LiveAPIAdapter`, `rename_observation`, `._restage_pending_signal`, `._stage_pending_signal`, `.list_observations`, `.__init__`, `submit_feedback`, `get_notebook`, `headhunter_pending_todos`, `._count_pending`, `._downsample_snapshots`, `delete_observation`, `create_schedule`, `report_tampering`, `HeadhunterJira`, `ArchitectureEvent`, `get_report`, `tool_router.py`, `._validate_gitlab_ids`?**
  _High betweenness centrality (0.119) - this node is a cross-community bridge._
- **Are the 86 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 86 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.010597014925373134 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `main.py`, `brain.py`, `queue.py`, `typing`, `slack.py`, `types.py`, `EventEvidence`, `._extract_context_flags`, `EventDocument`, `ReconcileScheduler`, `._resolve_llm_params`, `._process_with_llm`, `approval_decision.py`, `Any`, `json`, `._cleanup_stale_events`, `ConversationTurn`, `._detect_repetition_collapse`, `._escalation_blocked`, `.__init__`, `IdleTimeoutManager`, `StateWatcher`, `BrainSkillLoader`, `PulseBatch`, `._github_pr_differs`, `.set_headhunter_close_signal`, `.get_incident_adapter`, `.get_skill_loader`, `ReflexSearcher`, `JarvisPeerPort`, `BrainLifecyclePort`?**
  _High betweenness centrality (0.059) - this node is a cross-community bridge._
- **Are the 20 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `ReflexSearcher`) actually correct?**
  _`Brain` has 20 INFERRED edges - model-reasoned connections that need verification._
- **Should `client.ts` be split into smaller, more focused modules?**
  _Cohesion score 0.023563811489508084 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `._tool_send_event_message`, `Brain`, `brain.py`, `handlers_planning.py`, `typing`, `queue.py`, `slack.py`, `EventEvidence`, `EventDocument`, `EventRepository`, `GitLabPlatform`, `approval_blocks.py`, `create_chat_event`, `._process_with_llm`, `BaseModel`, `approval_decision.py`, `Any`, `Aligner`, `get_quota_registry`, `handlers_integration.py`, `._cleanup_stale_events`, `ToolContext`, `SlackChannel`, `LiveAPIAdapter`, `formatter.py`, `._poll_pr_feedback`, `IdleTimeoutManager`, `handle_recall_pruned_turns`, `spawn_event_namer_task`, `GitHubPlatform`, `_compute_processed_up_to`, `handle_select_agent`, `_process_decision`, `tool_router.py`, `BrainLifecyclePort`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._