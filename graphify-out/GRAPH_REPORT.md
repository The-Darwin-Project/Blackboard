# Graph Report - Blackboard  (2026-12-06)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 6913 nodes · 17626 edges · 209 communities (114 shown, 95 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1457 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `4ff62bc4`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- Brain
- queue.py
- client.ts
- PrincipalContext
- typing
- ConversationTurn
- WorkspaceInspector.tsx
- iam_schemas.py
- os
- EventSidebar.tsx
- Archivist
- iam.ts
- EventDocument
- IAMNotFoundError
- fetchApi
- src/models.py
- brain.py
- tool_gates.py
- EventRepository
- credentials.js
- GitLabPlatform
- headhunter.py
- Headhunter
- ReconcileScheduler
- IAMRepositoryPort
- nightwatcher_tools.py
- dispatch.py
- gemini_client.py
- jenkins-mcp.js
- BrainSkillLoader
- ref_react
- App.tsx
- main.py
- reconcile.py
- handlers_integration.py
- VcsPlatformPort
- Any
- topology.py
- slack_iam_actions.py
- hooks/index.ts
- OpsStateContext.tsx
- DashboardWSAdapter
- llm/__init__.py
- KargoObserver
- _BrainToolContext
- cli-executor.js
- UserRecord
- ephemeral_provisioner.py
- handlers_dispatch.py
- KnowledgeGraphStore
- re
- get_blackboard
- storage-recycler.js
- ArchitectureGraph.tsx
- EventHistory.tsx
- quota_tracker.py
- SlackChannel
- routes/__init__.py
- formatter.py
- AgentClient
- context_parts.py
- get_quota_registry
- AsyncGitHubClient
- ws-client.js
- Aligner
- _run
- create_schedule
- slack.py
- cache.py
- archivist.py
- .poll_work_items
- TokenMeter
- CortexGraph.tsx
- BoolOutcome
- types.py
- useCortexData.ts
- server.js
- EventDrillDown.tsx
- lifespan
- LiveAPIAdapter
- TokenUsage
- ._poll_pr_feedback
- llm_error_classifier.py
- approval_blocks.py
- GitHubPlatform
- ._poll_issues
- JenkinsObserver
- ArgoCDObserver
- SlackAccessGate
- NodeInspector.tsx
- observations_mgmt.py
- StateWatcher
- state/__init__.py
- EphemeralProvisioner
- start_headhunter_task
- NightwatcherObserver
- TopologyRepository
- JenkinsAdapter
- build_onboarding_cta_blocks
- SlackIamNotifier
- TokenUtilizationPage.tsx
- claude-guard.js
- ReflexSearcher
- ._poll_and_process
- HeadhunterCircuitBreaker
- cli-setup.js
- catalog-skills.js
- JiraIncidentAdapter
- JarvisPeerPort
- ObservationRepository
- ShiftsPage.tsx
- event_namer.py
- JenkinsPlatformPort
- HeadhunterJira
- slack_iam_blocks.py
- observations.py
- EscalationRepository
- OIDCKeyAdapter
- .create_review_feedback_event
- ._fetch_checks_and_legacy_status
- ScheduleCreateRequest
- shifts.py
- cortex/types.ts
- prefix_builder.py
- .poll_review_feedback_all_installations
- ._process_candidates
- ScheduleRepository
- ._poll_and_stage
- FilterRule
- evaluate_gates
- IncidentAdapterPort
- IdleTimeoutManager
- NeuronInfoPanel.tsx
- ._process_message
- has_unevaluated_close_blocker
- CortexLiveFeed.tsx
- usage-tracker.js
- _resolve_domain
- ._extract_context_flags
- ._latest_bot_comment
- create_chat_event
- journal.py
- GitLabTokenAuth
- cortex-constants.ts
- ._tool_send_event_message
- ._post_agent_recall
- knowledge_graph_api.py
- oidc_prewarm.py
- _get_canonical_or_alias
- BrainLifecyclePort
- useDeferCountdown.ts
- _is_event_closed_or_missing
- TimeKeeperObserver
- CortexRepository
- adf_to_markdown
- ._cleanup_stale_events
- ._detect_repetition_collapse
- extract_jira_context
- ensure_iam_schema
- update_notebook_note
- state.js
- io
- .request_stabilization_watch
- build_gate_context
- JITIdentityReconciler
- dex_proxy
- _BatchContext
- ._quota_backoff_delay
- get_intermediate_tools
- findDuplicateJsonKeys.ts
- gh-wrapper.sh
- huddleSendMessage.sh
- sendResults.sh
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
10. `fetchApi()` - 88 edges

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

## Communities (209 total, 95 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (4): report_tampering(), delete_notebook_note(), get_notebook(), BlackboardState

### Community 1 - "Brain"
Cohesion: 0.02
Nodes (9): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _is_participant_turn(), _sanitize_error_text() (+1 more)

### Community 2 - "queue.py"
Cohesion: 0.02
Nodes (82): get_token_meter(), can_approve_event(), can_override_domain(), can_rename_event(), _normalize_email(), resolve_approval_identity(), get_archivist(), get_brain() (+74 more)

### Community 3 - "client.ts"
Cohesion: 0.02
Nodes (127): ApiError, bulkDeleteObservations(), deleteNote(), deleteObservation(), dismissProposals(), EnhancementProposal, exportObservations(), ExtractedCorrection (+119 more)

### Community 4 - "PrincipalContext"
Cohesion: 0.04
Nodes (50): _expired_principal(), _strip_expired_roles(), can_append_message(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_auth_enabled() (+42 more)

### Community 5 - "typing"
Cohesion: 0.05
Nodes (51): IAMDatabaseUnavailableError, IAMInternalError, IdpManagedError, normalize_email(), TeamMembershipClaim, IAMDatabasePool, _init_conn(), GroupSyncSnapshot (+43 more)

### Community 6 - "ConversationTurn"
Cohesion: 0.05
Nodes (52): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident() (+44 more)

### Community 7 - "WorkspaceInspector.tsx"
Cohesion: 0.04
Nodes (87): enforceCasualDomain(), updateEventTitle(), ConversationTurn, EventEvidence, TokenUsageDict, AgentStreamCard(), AgentStreamCardProps, MessageCards() (+79 more)

### Community 8 - "iam_schemas.py"
Cohesion: 0.04
Nodes (50): _resolve_and_submit(), require_iam_enabled(), collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap() (+42 more)

### Community 9 - "os"
Cohesion: 0.04
Nodes (27): handle_ask_release_ai(), _csv_env(), _review_ignore_logins(), _review_trusted_associations(), _get_static_maintainer_emails(), _safe_int(), _load_name_mapping(), get_installation_manager() (+19 more)

### Community 10 - "EventSidebar.tsx"
Cohesion: 0.05
Nodes (91): closeEvent(), dispatchOpsError(), getActiveEvents(), getAlignerPending(), getEventDocument(), getHeadhunterPending(), getHeadhunterStatus(), getJenkinsPending() (+83 more)

### Community 11 - "Archivist"
Cohesion: 0.04
Nodes (4): Archivist, _decode_cursor(), _encode_cursor(), VectorStore

### Community 12 - "iam.ts"
Cohesion: 0.08
Nodes (84): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+76 more)

### Community 13 - "EventDocument"
Cohesion: 0.03
Nodes (24): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+16 more)

### Community 14 - "IAMNotFoundError"
Cohesion: 0.05
Nodes (16): MemoryOnboardingMixin, InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError (+8 more)

### Community 15 - "fetchApi"
Cohesion: 0.05
Nodes (76): applyLessons(), approveEvent(), correctMemory(), createKnowledge(), createLesson(), createSchedule(), deleteKnowledge(), deleteLesson() (+68 more)

### Community 16 - "src/models.py"
Cohesion: 0.04
Nodes (36): AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ChatRequest, ChatResponse, CIAnalysis, ConversationMessage (+28 more)

### Community 17 - "brain.py"
Cohesion: 0.04
Nodes (39): _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _close_unanswered_fc(), _collect_turn_overlay_part() (+31 more)

### Community 18 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 20 - "credentials.js"
Cohesion: 0.06
Nodes (71): is429Error(), registerMCPsAndHooks(), removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), swapActiveRules(), writeAgyMcpServer(), writeClaudeMcpServer() (+63 more)

### Community 21 - "GitLabPlatform"
Cohesion: 0.05
Nodes (4): GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch()

### Community 22 - "headhunter.py"
Cohesion: 0.05
Nodes (24): _annotation_replace(), _strip_pipeline_annotations(), PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot, _clamp_confidence(), _env_flag(), _parse_job_metadata() (+16 more)

### Community 23 - "Headhunter"
Cohesion: 0.06
Nodes (10): Headhunter, _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _iref(), _process_issue(), _try_queue_issue(), VcsContext (+2 more)

### Community 24 - "ReconcileScheduler"
Cohesion: 0.04
Nodes (7): FlowCollector, FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 25 - "IAMRepositoryPort"
Cohesion: 0.04
Nodes (9): DecisionOutcome, AuthzCachePort, GroupProviderPort, IAMRepositoryPort, IamNotifierPort, AssistanceRequestRecord, JoinRequestRecord, PostgresOnboardingMixin (+1 more)

### Community 26 - "nightwatcher_tools.py"
Cohesion: 0.06
Nodes (30): record_token_usage(), ShiftIncident, ShiftInvestigation, _append_user_turn(), _finalize_analysis_handover(), build_manifest_table(), build_report_iteration_prompt(), build_summary_prompt() (+22 more)

### Community 27 - "dispatch.py"
Cohesion: 0.05
Nodes (14): AgentConnection, AgentRegistry, agent_websocket_handler(), _heartbeat(), _build_prompt(), _check_security(), consume_wake_task(), _dispatch_timeout_s() (+6 more)

### Community 28 - "gemini_client.py"
Cohesion: 0.06
Nodes (20): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+12 more)

### Community 29 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 30 - "BrainSkillLoader"
Cohesion: 0.04
Nodes (4): BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort, BroadcastPort

### Community 31 - "ref_react"
Cohesion: 0.07
Nodes (42): submitFeedback(), ApprovalResolution, CiContext, ApprovalResolvedSummary(), Props, CiContextCardProps, ConsoleTailBlock(), FailedJobRow() (+34 more)

### Community 32 - "App.tsx"
Cohesion: 0.06
Nodes (40): getConfig(), getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AppConfig, AuthConfig (+32 more)

### Community 33 - "main.py"
Cohesion: 0.04
Nodes (27): set_oidc_adapter(), get_aligner(), get_architect(), get_argocd_observer(), get_developer(), get_kargo_observer(), get_report_client(), get_sysadmin() (+19 more)

### Community 34 - "reconcile.py"
Cohesion: 0.06
Nodes (17): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay(), _build_redis_client(), _fetch_commit_sha() (+9 more)

### Community 35 - "handlers_integration.py"
Cohesion: 0.06
Nodes (27): _get_jira_reporter(), handle_refresh_github_context(), _emit(), _is_darwin_reentrant_caller(), _is_positive_int(), jenkins_retrigger_cooldown_key(), _parse_poll_interval(), _resolve_maintainer_enum() (+19 more)

### Community 36 - "VcsPlatformPort"
Cohesion: 0.05
Nodes (3): HeadhunterOperationError, VcsWorkItem, VcsPlatformPort

### Community 37 - "Any"
Cohesion: 0.08
Nodes (13): get_user_from_slack(), _process_decision(), handle_app_home_opened(), handle_app_mention(), handle_approve(), handle_approve_sha(), handle_create_event_modal(), handle_darwin_command() (+5 more)

### Community 38 - "topology.py"
Cohesion: 0.05
Nodes (6): get_graph_data(), get_mermaid_diagram(), get_service_details(), get_topology(), list_services(), calculate_health_from_argocd()

### Community 39 - "slack_iam_actions.py"
Cohesion: 0.07
Nodes (23): extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error(), split_approval_value(), register_approval_handlers() (+15 more)

### Community 40 - "hooks/index.ts"
Cohesion: 0.08
Nodes (36): createChatEvent(), getEvents(), ActivityStream(), ApprovalWriteInBox(), Props, ChatInput(), ChatInputProps, Draft (+28 more)

### Community 41 - "OpsStateContext.tsx"
Cohesion: 0.07
Nodes (44): getAgents(), getKargoStages(), notifyOnboardingRequired(), ApprovalErrorKind, KargoStageStatus, AgentRegistryPanel(), formatConnectedSince(), Dashboard() (+36 more)

### Community 42 - "DashboardWSAdapter"
Cohesion: 0.07
Nodes (12): DashboardWSAdapter, _is_jwt_expired(), prompt_display_name(), approve_mission(), dismiss_mission(), _infer_phase(), _jira_config(), list_missions() (+4 more)

### Community 43 - "llm/__init__.py"
Cohesion: 0.07
Nodes (8): ClaudeAdapter, create_adapter(), get_quota_tracker(), Reservation, FunctionCall, LLMChunk, LLMPort, LLMResponse

### Community 44 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 46 - "cli-executor.js"
Cohesion: 0.08
Nodes (41): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog(), createLineUsageEmitter() (+33 more)

### Community 47 - "UserRecord"
Cohesion: 0.11
Nodes (15): parse_onboarding_view_state(), register_onboarding_handlers(), _handle_view(), IAMForbiddenError, IAMValidationError, normalize_vcs_username(), OnboardingInput, OnboardingResult (+7 more)

### Community 48 - "ephemeral_provisioner.py"
Cohesion: 0.06
Nodes (6): KubernetesSpawnHealthAdapter, _PodHealthState, DispatchMetrics, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 49 - "handlers_dispatch.py"
Cohesion: 0.06
Nodes (11): _consecutive_tpm_defers(), get_registry_and_bridge(), _max_tpm_reserve_defers(), _resolve_escalation_scope(), ArchitectureEvent, get_event_document(), list_events(), MetricsRepository (+3 more)

### Community 50 - "KnowledgeGraphStore"
Cohesion: 0.09
Nodes (9): _format_graph_context(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire(), KnowledgeGraphStore, _sanitize() (+1 more)

### Community 51 - "re"
Cohesion: 0.08
Nodes (13): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), _format_bounded_journal(), _safe_seconds(), rollback_raw_genai(), safe_score() (+5 more)

### Community 52 - "get_blackboard"
Cohesion: 0.07
Nodes (16): get_blackboard(), get_pulse_tracker(), dismiss_proposals(), DismissRequest, get_all_shadow_interventions(), get_cognitive_graph(), get_cortex_activity(), get_cortex_status() (+8 more)

### Community 53 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 54 - "ArchitectureGraph.tsx"
Cohesion: 0.07
Nodes (31): HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout(), ArchitectureGraph(), ArchitectureGraphInner() (+23 more)

### Community 55 - "EventHistory.tsx"
Cohesion: 0.10
Nodes (32): getReport(), getReports(), ReportFull, ReportMeta, SubjectType, CompactCardStrip(), EventHistory(), TimeRange (+24 more)

### Community 56 - "quota_tracker.py"
Cohesion: 0.07
Nodes (10): is_enmaas_enabled(), _parse_ceiling_ratio(), parse_tpm_limit(), QuotaPoolRegistry, reset_quota_registry(), _parse_priority_aging_sec(), QuotaExhaustedError, QuotaTracker (+2 more)

### Community 57 - "SlackChannel"
Cohesion: 0.07
Nodes (4): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel

### Community 58 - "routes/__init__.py"
Cohesion: 0.06
Nodes (9): list_incidents(), get_report(), list_reports(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa(), llm_stats() (+1 more)

### Community 59 - "formatter.py"
Cohesion: 0.08
Nodes (17): build_access_denied_home_view(), build_home_tab_view(), _context_line(), create_feedback_block(), _replace(), format_event_summary(), format_plan_block(), format_task_card() (+9 more)

### Community 60 - "AgentClient"
Cohesion: 0.07
Nodes (4): Architect, AgentClient, Developer, SysAdmin

### Community 61 - "context_parts.py"
Cohesion: 0.09
Nodes (17): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), extract_model_parts() (+9 more)

### Community 62 - "get_quota_registry"
Cohesion: 0.10
Nodes (18): Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, get_quota_registry(), acquire_raw_genai(), extract_genai_usage() (+10 more)

### Community 63 - "AsyncGitHubClient"
Cohesion: 0.09
Nodes (6): AsyncGitHubClient, _handle_rate_limit(), MultiInstallationManager, _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 64 - "ws-client.js"
Cohesion: 0.09
Nodes (29): buildRegisterPayload(), clearIdleTimer(), {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument }, { executeCLIStreaming, prepareResultsDir, is429Error }, { filterSkillsByRole, filterSkillsByMode, swapActiveRules, restoreAllSkills }, fs, handleCancel() (+21 more)

### Community 67 - "create_schedule"
Cohesion: 0.06
Nodes (8): create_schedule(), delete_schedule(), get_schedule(), list_schedules(), _load_brain_context(), refine_instructions(), toggle_schedule(), update_schedule()

### Community 68 - "slack.py"
Cohesion: 0.08
Nodes (11): table_block_to_code_block(), admit_slack_user(), _safe_stash(), _handle_open(), _PlanDecision, claim_stash(), _decode(), get_user_stash_nonce() (+3 more)

### Community 69 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 70 - "archivist.py"
Cohesion: 0.07
Nodes (7): _sanitize_lesson_text(), Pulse, PulseBatch, PulseContext, PulsePort, PulseObserver, PulseTracker

### Community 72 - "TokenMeter"
Cohesion: 0.08
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 73 - "CortexGraph.tsx"
Cohesion: 0.11
Nodes (24): eventColor(), getExecutiveNeurons(), getStructuralEdges(), DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes (+16 more)

### Community 75 - "types.py"
Cohesion: 0.09
Nodes (15): derive_llm_priority(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), LLMStreamInterChunkTimeoutError, LLMStreamTimeoutError, LLMStreamTotalTimeoutError, LLMStreamTTFBTimeoutError (+7 more)

### Community 76 - "useCortexData.ts"
Cohesion: 0.16
Nodes (28): getCognitiveGraph(), getCortexActivity(), getEventReport(), getKGServiceDetail(), getKGServices(), getKGStats(), getKnowledgeById(), getMemory() (+20 more)

### Community 77 - "server.js"
Cohesion: 0.08
Nodes (21): hasRegistryCredentials(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), fetchEventDocument(), fs (+13 more)

### Community 78 - "EventDrillDown.tsx"
Cohesion: 0.13
Nodes (22): getEventPulses(), BrainCore(), CortexDevPage(), devQueryClient, CortexLiveFeedProps, EventDrillDown(), EventDrillDownProps, FRICTION_COLORS (+14 more)

### Community 79 - "lifespan"
Cohesion: 0.07
Nodes (3): _patch_enum_fields(), set_incident_options(), lifespan()

### Community 81 - "TokenUsage"
Cohesion: 0.13
Nodes (13): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), get_default_role_cli_map(), TokenUsage (+5 more)

### Community 82 - "._poll_pr_feedback"
Cohesion: 0.09
Nodes (6): _bot_login(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts()

### Community 83 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 84 - "approval_blocks.py"
Cohesion: 0.18
Nodes (15): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+7 more)

### Community 90 - "NodeInspector.tsx"
Cohesion: 0.13
Nodes (22): getClosedEvents(), ArchitectureEvent, ArgoCDOperation, EVENT_LABELS, EventItem(), EventItemProps, healthTone(), lastOperationSummary() (+14 more)

### Community 91 - "observations_mgmt.py"
Cohesion: 0.12
Nodes (9): render_pdf(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report(), rename_observation(), RenameRequest (+1 more)

### Community 92 - "StateWatcher"
Cohesion: 0.11
Nodes (3): _QueueEntry, StateWatcher, _Subscription

### Community 93 - "state/__init__.py"
Cohesion: 0.12
Nodes (4): sanitize_redis_port(), close_redis(), get_redis(), RedisClient

### Community 96 - "NightwatcherObserver"
Cohesion: 0.13
Nodes (4): ShiftReport, _env_float(), _env_int(), NightwatcherObserver

### Community 99 - "build_onboarding_cta_blocks"
Cohesion: 0.15
Nodes (6): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 101 - "TokenUtilizationPage.tsx"
Cohesion: 0.20
Nodes (16): getFlowHistory(), getLlmTelemetry(), FlowSnapshot, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES, SparkCard(), SparkCardProps (+8 more)

### Community 102 - "claude-guard.js"
Cohesion: 0.15
Nodes (15): classifyInChild(), claudeMergeGuard(), { execFile, spawn }, gitHead(), GUARD_SCRIPT, { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard, path (+7 more)

### Community 104 - "._poll_and_process"
Cohesion: 0.13
Nodes (4): _maybe_refresh_snapshot(), _on_gh_phase_b_settled(), _on_gl_phase_b_settled(), redact_error_text()

### Community 106 - "cli-setup.js"
Cohesion: 0.13
Nodes (17): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+9 more)

### Community 108 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 109 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 113 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (16): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+8 more)

### Community 114 - "event_namer.py"
Cohesion: 0.16
Nodes (5): generate_event_title(), get_adapter(), _get_semaphore(), spawn_event_namer_task(), sanitize_title()

### Community 115 - "JenkinsPlatformPort"
Cohesion: 0.12
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 118 - "slack_iam_blocks.py"
Cohesion: 0.27
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 125 - "shifts.py"
Cohesion: 0.15
Nodes (3): get_current_shift(), get_shift_detail(), list_shifts()

### Community 126 - "cortex/types.ts"
Cohesion: 0.19
Nodes (13): EventSource, KGServiceEntity, CortexGraphProps, GraphLoaderProps, PulseTimelineProps, CognitiveGraphResponse, CortexHeartbeatMessage, FrictionIndicator (+5 more)

### Community 127 - "prefix_builder.py"
Cohesion: 0.23
Nodes (5): build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json(), sha8_text()

### Community 129 - "._process_candidates"
Cohesion: 0.15
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 133 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 134 - "IncidentAdapterPort"
Cohesion: 0.15
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 136 - "NeuronInfoPanel.tsx"
Cohesion: 0.24
Nodes (12): KGServiceDetail, asNumber(), asString(), asStringArray(), Badge(), describeNeuron(), Hdr(), NeuronInfoPanel() (+4 more)

### Community 143 - "has_unevaluated_close_blocker"
Cohesion: 0.20
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 144 - "CortexLiveFeed.tsx"
Cohesion: 0.24
Nodes (10): CortexHeartbeat(), CortexHeartbeatProps, ensureKeyframes(), CortexLiveFeed(), FILTER_PILLS, FilterKey, getStoredFilter(), MESSAGE_STYLES (+2 more)

### Community 145 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 147 - "_resolve_domain"
Cohesion: 0.20
Nodes (5): _batch_is_terminal_for_flush(), _is_close_phase_fc(), can_transition_to_close(), _resolve_domain(), resolve_event_domain()

### Community 148 - "._extract_context_flags"
Cohesion: 0.18
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 150 - "create_chat_event"
Cohesion: 0.20
Nodes (3): ChatEventRequest, ChatEventResponse, create_chat_event()

### Community 153 - "cortex-constants.ts"
Cohesion: 0.18
Nodes (10): AGENTS, DOMAINS, HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS, PHASE_TOOL_PRIORITY, PHASES, StructuralEdge (+2 more)

### Community 158 - "knowledge_graph_api.py"
Cohesion: 0.31
Nodes (4): get_kg_store(), get_service_detail(), get_stats(), list_services()

### Community 163 - "useDeferCountdown.ts"
Cohesion: 0.47
Nodes (7): DeferCountdownState, useDeferCountdown(), computeDeferProgress(), DeferTimeline, formatDeferRemaining(), inferDeferFromConversation(), resolveDeferTimeline()

### Community 167 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 172 - "ensure_iam_schema"
Cohesion: 0.29
Nodes (3): _ddl(), ensure_iam_schema(), apply_schema_v2()

### Community 174 - "state.js"
Cohesion: 0.33
Nodes (4): { AGENT_ROLE }, _blackboardTurns, _inboundMessages, _teammateMessages

### Community 181 - "build_gate_context"
Cohesion: 0.33
Nodes (3): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len()

## Knowledge Gaps
- **95 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `Brain`, `queue.py`, `ScheduleRepository`, `PrincipalContext`, `ConversationTurn`, `os`, `EventDocument`, `src/models.py`, `brain.py`, `headhunter.py`, `create_chat_event`, `journal.py`, `nightwatcher_tools.py`, `dispatch.py`, `BrainSkillLoader`, `main.py`, `_is_event_closed_or_missing`, `topology.py`, `DashboardWSAdapter`, `KargoObserver`, `update_notebook_note`, `handlers_dispatch.py`, `re`, `get_blackboard`, `routes/__init__.py`, `get_quota_registry`, `create_schedule`, `slack.py`, `lifespan`, `LiveAPIAdapter`, `observations_mgmt.py`, `state/__init__.py`, `NightwatcherObserver`, `event_namer.py`, `HeadhunterJira`, `observations.py`, `shifts.py`?**
  _High betweenness centrality (0.121) - this node is a cross-community bridge._
- **Are the 86 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 86 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.009141961603761264 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `Brain`, `queue.py`, `PrincipalContext`, `os`, `EventDocument`, `src/models.py`, `brain.py`, `EventRepository`, `GitLabPlatform`, `create_chat_event`, `._tool_send_event_message`, `BrainLifecyclePort`, `handlers_integration.py`, `Any`, `._cleanup_stale_events`, `DashboardWSAdapter`, `handlers_dispatch.py`, `re`, `SlackChannel`, `formatter.py`, `context_parts.py`, `Aligner`, `slack.py`, `LiveAPIAdapter`, `._poll_pr_feedback`, `approval_blocks.py`, `GitHubPlatform`?**
  _High betweenness centrality (0.058) - this node is a cross-community bridge._
- **Are the 20 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `ReflexSearcher`) actually correct?**
  _`Brain` has 20 INFERRED edges - model-reasoned connections that need verification._
- **Should `Brain` be split into smaller, more focused modules?**
  _Cohesion score 0.01835820895522388 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `PrincipalContext`, `ConversationTurn`, `IdleTimeoutManager`, `EventDocument`, `src/models.py`, `brain.py`, `._extract_context_flags`, `ReconcileScheduler`, `._resolve_llm_params`, `._post_agent_recall`, `dispatch.py`, `BrainSkillLoader`, `main.py`, `._cleanup_stale_events`, `._detect_repetition_collapse`, `DashboardWSAdapter`, `extract_jira_context`, `._quota_backoff_delay`, `slack.py`, `archivist.py`, `lifespan`, `StateWatcher`, `ReflexSearcher`, `JarvisPeerPort`, `prefix_builder.py`?**
  _High betweenness centrality (0.053) - this node is a cross-community bridge._