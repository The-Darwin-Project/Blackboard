# Graph Report - Blackboard  (2026-12-27)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8272 nodes · 22421 edges · 258 communities (142 shown, 116 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1796 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `675818da`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- tenant_http_helpers.py
- Brain
- PrincipalContext
- queue.py
- is_tenancy_enforced
- ref_react
- client.ts
- iam/models.py
- fetchApi
- EventEvidence
- auth.py
- brain.py
- IAMNotFoundError
- SlackChannel
- iam.ts
- typing
- TurnBubble.tsx
- os
- credentials.js
- EventRepository
- GitLabPlatform
- logging
- tool_gates.py
- src/models.py
- slack.py
- Headhunter
- EventSidebar.tsx
- ._process_with_llm
- TokenMeter
- EventDocument
- App.tsx
- main.py
- cli-executor.js
- ws-client.js
- IAMRepositoryPort
- jenkins-mcp.js
- GeminiAdapter
- types.py
- useMemory.ts
- DashboardWSAdapter
- json
- ReconcileScheduler
- agent_ws_handler.py
- graphMerge.ts
- Any
- UserRecord
- ZsetKeysetCursor
- ArchitectureGraph.tsx
- reconcile.py
- _BrainToolContext
- nightwatcher.py
- KargoObserver
- StreamGrid.tsx
- ._ensure_initialized
- BrainSkillLoader
- agents/__init__.py
- AgentRegistry
- ClaudeAdapter
- .get_graph_data
- dataclasses
- ephemeral_provisioner.py
- handlers_integration.py
- AsyncGitHubClient
- storage-recycler.js
- get_quota_registry
- EphemeralProvisioner
- Archivist
- VcsPlatformPort
- iam_teams.py
- NightwatcherObserver
- re
- KnowledgeGraphStore
- ConversationTurn
- archive_cold_tier.py
- CortexPage.tsx
- cortex/types.ts
- handlers_dispatch.py
- GraphLoader.tsx
- CortexGraph.tsx
- lifespan
- jenkins_observer.py
- .start_event_loop
- Aligner
- archive_models.py
- ToolContext
- _run
- useTimeKeeper.ts
- cache.py
- LiveAPIAdapter
- ArchiveTenantFilter
- QuotaTracker
- archive_repo_memory.py
- BoolOutcome
- start_headhunter_task
- formatter.py
- ._create_system_review_event
- jira.py
- ArchiveUnavailableError
- SlackAccessGate
- ArgoCDObserver
- JenkinsObserver
- ._poll_pr_feedback
- Any
- create_schedule
- llm_error_classifier.py
- GitHubPlatform
- ._poll_issues
- TopologyRepository
- TokenUsage
- fileAttachments.ts
- approval_blocks.py
- entity_extractor.py
- graphSync.ts
- d8_task_token.py
- JenkinsAdapter
- IdleTimeoutManager
- slack_approvals.py
- attachments.py
- EventArchiveRepository
- GitHubAppAuth
- claude-guard.js
- cli-setup.js
- PulseBatch
- ReflexSearcher
- BrainLifecyclePort
- ColdReadTier
- state.js
- archive_raw_sha1.py
- topology_assembler.py
- SlackIamNotifier
- TaskBridge
- .create_review_feedback_event
- HeadhunterJira
- slack_iam_blocks.py
- catalog-skills.js
- schema.py
- .list_observations
- ObservationRepository
- ShiftsPage.tsx
- dispatch.py
- JenkinsPlatformPort
- HeadhunterCircuitBreaker
- tool_router.py
- ArchitectureEvent
- NeuronInfoPanel.tsx
- JiraIncidentAdapter
- OIDCKeyAdapter
- compress_contents
- maintainers.py
- .queue_item
- AgentSessionStore
- ._fetch_checks_and_legacy_status
- ._process_candidates
- ScheduleCreateRequest
- RedisClient
- HullLayerController.tsx
- ._connect
- handlers_cross_event.py
- handlers_planning.py
- .poll_review_feedback_all_installations
- ScheduleRepository
- FilterRule
- .scroll
- CacheControlController
- evaluate_gates
- copy
- usage-tracker.js
- event_namer.py
- InMemoryEventArchiveRepository
- GitLabTokenAuth
- adf_to_markdown
- has_unevaluated_close_blocker
- .has_reeval_signal
- _get_canonical_or_alias
- build_gate_context
- list_shifts
- llm_stats
- ArchiveReportWriter
- useDeferCountdown.ts
- _md_table_to_text
- TimeKeeperObserver
- ._detect_repetition_collapse
- update_notebook_note
- archive_pool_config.py
- PgReportArchiveRepository
- get_registry_and_bridge
- _compute_processed_up_to
- _append_user_turn
- get_task_token_port
- OIDCKeyPrewarmMiddleware
- rename_observation
- PollFn
- starterChips.ts
- dex_proxy
- archive_schema.py
- ._extract_context_flags
- _safe_int_env
- _has_non_user_turns
- _patch_enum_fields
- delete_notebook_note
- delete_observation
- archive_tenant_sql.py
- get_intermediate_tools
- extract_jira_context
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
1. `BlackboardState` - 384 edges
2. `Brain` - 184 edges
3. `ConversationTurn` - 164 edges
4. `PrincipalContext` - 155 edges
5. `EventDocument` - 143 edges
6. `EventRepository` - 109 edges
7. `ToolContext` - 104 edges
8. `GitHubPlatform` - 102 edges
9. `GateContext` - 100 edges
10. `is_tenancy_enforced()` - 91 edges

## Surprising Connections (you probably didn't know these)
- `DashboardWSAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/dashboard_ws.py → src/state/blackboard.py
- `LiveAPIAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/live_api_adapter.py → src/state/blackboard.py
- `Brain` --uses--> `BlackboardState`  [INFERRED]
  src/agents/brain.py → src/state/blackboard.py
- `_filter_journal_entries_for_caller()` --uses--> `BlackboardState`  [INFERRED]
  src/agents/handlers_lookup.py → src/state/blackboard.py
- `handle_list_observations()` --uses--> `BlackboardState`  [INFERRED]
  src/agents/handlers_observations.py → src/state/blackboard.py

## Import Cycles
- None detected.

## Communities (258 total, 116 thin omitted)

### Community 1 - "tenant_http_helpers.py"
Cohesion: 0.03
Nodes (70): require_authenticated_if_enabled(), get_blackboard(), get_kg_store(), get_pulse_tracker(), extract_requested_scope(), require_tenant_read(), scrub_kg_graph_for_tenant(), render_pdf() (+62 more)

### Community 2 - "Brain"
Cohesion: 0.03
Nodes (8): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _sanitize_error_text(), DispatchMeta

### Community 3 - "PrincipalContext"
Cohesion: 0.04
Nodes (56): resolve_principal(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), get_task_token_missing_counts(), IAMError (+48 more)

### Community 4 - "queue.py"
Cohesion: 0.03
Nodes (78): resolve_lesson_source_team_id(), get_archivist(), _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items(), apply_lessons(), ApproveRequest, _archive_external() (+70 more)

### Community 5 - "is_tenancy_enforced"
Cohesion: 0.04
Nodes (52): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, _same_private_owner(), _degraded_allowed() (+44 more)

### Community 6 - "ref_react"
Cohesion: 0.04
Nodes (95): closeEvent(), createChatEvent(), dispatchOpsError(), enforceCasualDomain(), getConfig(), getEventReport(), updateEventTitle(), AgentRegistryEntry (+87 more)

### Community 7 - "client.ts"
Cohesion: 0.02
Nodes (114): ApiError, deleteNote(), ExtractionResult, getFlowHistory(), getLlmTelemetry(), getNotebook(), getService(), getTokenRollup() (+106 more)

### Community 8 - "iam/models.py"
Cohesion: 0.04
Nodes (49): on_iam_healthy(), _health_supervisor_loop(), init_iam_lifespan(), normalize_email(), IAMDatabasePool, _init_conn(), JITIdentityReconciler, _lower_set() (+41 more)

### Community 9 - "fetchApi"
Cohesion: 0.04
Nodes (103): approveEvent(), bulkDeleteObservations(), deleteObservation(), exportObservations(), fetchApi(), generateObservationsReport(), getActiveEvents(), getAgents() (+95 more)

### Community 10 - "EventEvidence"
Cohesion: 0.04
Nodes (46): _apply_sibling_signature(), build_function_response(), build_single_function_response(), extract_model_parts(), format_evidence_decay_reference(), _get_part_sig(), _is_empty_carrier_dict(), normalize_response_parts() (+38 more)

### Community 11 - "auth.py"
Cohesion: 0.05
Nodes (49): can_append_message(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket() (+41 more)

### Community 12 - "brain.py"
Cohesion: 0.03
Nodes (54): _batch_is_terminal_for_flush(), _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx() (+46 more)

### Community 13 - "IAMNotFoundError"
Cohesion: 0.05
Nodes (23): MemoryOnboardingMixin, InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError (+15 more)

### Community 14 - "SlackChannel"
Cohesion: 0.04
Nodes (19): spawn_event_namer_task(), get_user_from_slack(), extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel, handle_app_home_opened(), handle_app_mention() (+11 more)

### Community 15 - "iam.ts"
Cohesion: 0.08
Nodes (86): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+78 more)

### Community 16 - "typing"
Cohesion: 0.04
Nodes (17): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient(), ArchiveItemProcessor (+9 more)

### Community 17 - "TurnBubble.tsx"
Cohesion: 0.05
Nodes (66): getReport(), getReports(), submitFeedback(), ApprovalResolution, MessageStatus, ReportFull, ReportMeta, ApprovalResolvedSummary() (+58 more)

### Community 18 - "os"
Cohesion: 0.04
Nodes (29): _csv_env(), _review_ignore_logins(), _review_trusted_associations(), _get_static_maintainer_emails(), PlatformBreakerStatus, PlatformSnapshot, _safe_int(), create_adapter() (+21 more)

### Community 19 - "credentials.js"
Cohesion: 0.05
Nodes (81): removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), writeAgyMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto (+73 more)

### Community 21 - "GitLabPlatform"
Cohesion: 0.05
Nodes (6): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 22 - "logging"
Cohesion: 0.04
Nodes (18): get_token_meter(), make_token_flusher(), _flush_tokens(), run_loop(), touch_health(), build(), _loop(), main() (+10 more)

### Community 23 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 24 - "src/models.py"
Cohesion: 0.04
Nodes (33): AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ChatRequest, ChatResponse, EventInput, EventMetrics (+25 more)

### Community 25 - "slack.py"
Cohesion: 0.05
Nodes (30): build_onboarding_home_tab_view(), table_block_to_code_block(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt() (+22 more)

### Community 26 - "Headhunter"
Cohesion: 0.05
Nodes (7): Headhunter, _on_gh_phase_b_settled(), _iref(), _process_issue(), _try_queue_issue(), _on_gl_phase_b_settled(), HeadhunterOperationError

### Community 27 - "EventSidebar.tsx"
Cohesion: 0.07
Nodes (55): HeadhunterTodo, DeferCountdownBar(), STATUS_COLORS, TICKET_COLORS, TicketNodeComponent(), TicketNodeData, ContextMenu(), ContextMenuItem (+47 more)

### Community 28 - "._process_with_llm"
Cohesion: 0.03
Nodes (9): _BatchContext, _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json() (+1 more)

### Community 29 - "TokenMeter"
Cohesion: 0.04
Nodes (14): _parse_ttl(), resolve_mode(), resolve_policy(), resolve_ttl_bounds(), BoundedTeamCounter, normalize_location(), normalize_model_id(), normalize_team_id() (+6 more)

### Community 31 - "App.tsx"
Cohesion: 0.05
Nodes (46): dismissProposals(), EnhancementProposal, getHandoffReports(), getIncidents(), getProposals(), getWSAuthFailureCallback(), HandoffReport, setOnOnboardingRequired() (+38 more)

### Community 32 - "main.py"
Cohesion: 0.04
Nodes (29): set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner(), get_architect(), get_archive_pool(), get_argocd_observer() (+21 more)

### Community 33 - "cli-executor.js"
Cohesion: 0.07
Nodes (52): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+44 more)

### Community 34 - "ws-client.js"
Cohesion: 0.06
Nodes (50): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+42 more)

### Community 35 - "IAMRepositoryPort"
Cohesion: 0.04
Nodes (7): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, IamNotifierPort, TeamRecord, create_assistance_with_notify(), create_join_with_notify()

### Community 36 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 37 - "GeminiAdapter"
Cohesion: 0.06
Nodes (15): build_extra_body(), is_unsupported_cache_control_error(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax() (+7 more)

### Community 38 - "types.py"
Cohesion: 0.06
Nodes (26): get_cache_control_controller(), get_cache_control_controller(), QuotaExhaustedError, RequestExceedsBurstError, _stale_reservation_ttl_s(), derive_llm_priority(), get_default_role_cli_map(), _get_timeout_env_warned() (+18 more)

### Community 39 - "useMemory.ts"
Cohesion: 0.07
Nodes (52): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), ExtractedCorrection, ExtractedLesson (+44 more)

### Community 40 - "DashboardWSAdapter"
Cohesion: 0.09
Nodes (11): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), _strip_expired_roles(), prompt_display_name() (+3 more)

### Community 41 - "json"
Cohesion: 0.06
Nodes (17): FlowSnapshot, _load_name_mapping(), _aggregate_wip_by_team(), collect_redis_health(), default_redis_health(), FlowCollector, _norm_wip_team(), build_worker_status_payload() (+9 more)

### Community 42 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 43 - "agent_ws_handler.py"
Cohesion: 0.08
Nodes (18): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+10 more)

### Community 44 - "graphMerge.ts"
Cohesion: 0.08
Nodes (41): buildMergedGraphData(), computeActiveEventRadius(), EXEC_TYPES, formatCommunityLabel(), getNeuronColor(), getNeuronSize(), MergedEdge, MergedNode (+33 more)

### Community 45 - "Any"
Cohesion: 0.05
Nodes (5): _filter_journal_entries_for_caller(), _match(), _is_valid_token_delta(), persist_hourly_token_usage_to_redis(), _sanitize_hourly_field_part()

### Community 46 - "UserRecord"
Cohesion: 0.10
Nodes (16): IAMValidationError, TeamMembershipClaim, normalize_vcs_username(), OnboardingInput, OnboardingResult, PreferencesInput, validate_display_name(), submit_user_onboarding() (+8 more)

### Community 47 - "ZsetKeysetCursor"
Cohesion: 0.06
Nodes (8): ArchiveAlertEvaluator, IntervalGate, memory_ratio(), MemoryRelief, ZsetKeysetCursor, _missing(), trim_index(), ArchiveBackfillSweeper

### Community 48 - "ArchitectureGraph.tsx"
Cohesion: 0.06
Nodes (40): ArchitectureEvent, ArgoCDOperation, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout() (+32 more)

### Community 49 - "reconcile.py"
Cohesion: 0.07
Nodes (19): handler(), main(), setup_subreaper(), sanitize_redis_port(), _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry() (+11 more)

### Community 51 - "nightwatcher.py"
Cohesion: 0.08
Nodes (23): PulseContext, ShiftIncident, ShiftInvestigation, build_extend_tool(), build_report_tool(), build_summary_tool(), _env_float(), execute_tool() (+15 more)

### Community 52 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 53 - "StreamGrid.tsx"
Cohesion: 0.08
Nodes (38): getFlowMetrics(), FlowMetrics, AgentStreamCard(), AgentStreamCardProps, MessageCards(), Dashboard(), FlowHealthWidget(), queueColor() (+30 more)

### Community 56 - "agents/__init__.py"
Cohesion: 0.06
Nodes (5): Architect, AgentClient, Developer, __getattr__(), SysAdmin

### Community 57 - "AgentRegistry"
Cohesion: 0.10
Nodes (5): AgentConnection, AgentRegistry, _build_prompt(), dispatch_to_agent(), send_cancel()

### Community 58 - "ClaudeAdapter"
Cohesion: 0.07
Nodes (8): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMPort, LLMResponse

### Community 59 - ".get_graph_data"
Cohesion: 0.06
Nodes (3): get_topology(), calculate_health_from_argocd(), infer_node_type()

### Community 60 - "dataclasses"
Cohesion: 0.09
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 61 - "ephemeral_provisioner.py"
Cohesion: 0.07
Nodes (5): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 62 - "handlers_integration.py"
Cohesion: 0.08
Nodes (21): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+13 more)

### Community 63 - "AsyncGitHubClient"
Cohesion: 0.08
Nodes (7): AsyncGitHubClient, _handle_rate_limit(), is_shared_installation_manager(), MultiInstallationManager, _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 64 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 65 - "get_quota_registry"
Cohesion: 0.09
Nodes (17): handle_google_web_search(), get_quota_tracker(), get_quota_registry(), acquire_raw_genai(), extract_genai_usage(), finalize_raw_genai(), _int_field(), record_raw_genai_post_hoc() (+9 more)

### Community 66 - "EphemeralProvisioner"
Cohesion: 0.07
Nodes (4): RegNonceSecretPort, DispatchMetrics, EphemeralProvisioner, SpawnFailed

### Community 68 - "VcsPlatformPort"
Cohesion: 0.07
Nodes (6): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), VcsWorkItem, VcsPlatformPort

### Community 69 - "iam_teams.py"
Cohesion: 0.08
Nodes (18): invalidate_binding_cache(), collect_extra_lookup_groups(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), shutdown_iam_lifespan(), _stop_step() (+10 more)

### Community 70 - "NightwatcherObserver"
Cohesion: 0.08
Nodes (8): ShiftReport, _append_user_turn(), _count_failed_clusters(), _describe_stream_timeout_failure(), _env_int(), NightwatcherObserver, _finalize_analysis_handover(), _sanitize_single_line()

### Community 71 - "re"
Cohesion: 0.08
Nodes (9): _event_label_value(), K8sNonceSecretAdapter, _secret_name(), _sanitize_inline_text(), _sanitize_lesson_text(), _safe_seconds(), _parse_interval(), safe_score() (+1 more)

### Community 72 - "KnowledgeGraphStore"
Cohesion: 0.11
Nodes (9): get_graph_context(), translate_to_lookups(), _acquire(), _acquire_public_slot(), _close_pool(), KnowledgeGraphStore, _resolve_kg_connect_args(), _sanitize() (+1 more)

### Community 73 - "ConversationTurn"
Cohesion: 0.15
Nodes (27): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue() (+19 more)

### Community 74 - "archive_cold_tier.py"
Cohesion: 0.10
Nodes (15): is_valid_event_id(), clear_deep(), reschedule_or_dead(), safe_cold_get(), journal_event_ids(), prefetch_journal_stamps(), ArchiveRebuilder, checkpoint_cursor() (+7 more)

### Community 75 - "CortexPage.tsx"
Cohesion: 0.11
Nodes (36): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getKnowledgeById(), getMemory(), getRecentPulses(), TopologyCommunity, CortexPage() (+28 more)

### Community 76 - "cortex/types.ts"
Cohesion: 0.12
Nodes (33): getEventPulses(), EventSource, TopologyEdge, TopologyNode, CortexInspectorRail(), CortexInspectorRailProps, InspectorRailTab, TABS (+25 more)

### Community 77 - "handlers_dispatch.py"
Cohesion: 0.09
Nodes (13): _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent() (+5 more)

### Community 78 - "GraphLoader.tsx"
Cohesion: 0.12
Nodes (30): CortexGraph(), GraphLoader(), GraphLoaderProps, writeNodePosition(), CortexView, MergedGraphData, WorkingSetRefs, createLensAnimator() (+22 more)

### Community 79 - "CortexGraph.tsx"
Cohesion: 0.07
Nodes (22): ActiveEvent, CognitiveTopologyResponse, CortexGraphProps, SIGMA_SETTINGS, SIGMA_STYLE, DragAndEdgeHandler(), DragAndEdgeHandlerProps, MergeGraphInput (+14 more)

### Community 80 - "lifespan"
Cohesion: 0.05
Nodes (6): set_archive_pool(), set_kg_store(), set_pulse_tracker(), lifespan(), close_redis(), close_installation_manager()

### Community 81 - "jenkins_observer.py"
Cohesion: 0.08
Nodes (14): _annotation_replace(), _strip_pipeline_annotations(), _clamp_confidence(), _env_flag(), _parse_job_metadata(), _prepare_console_tail(), _redact_build_parameters(), _redact_match() (+6 more)

### Community 82 - ".start_event_loop"
Cohesion: 0.07
Nodes (5): get_infra_notify(), set_flow_collector(), _QueueEntry, StateWatcher, _Subscription

### Community 84 - "archive_models.py"
Cohesion: 0.09
Nodes (8): ArchiveCorruptError, build_summary_json(), ColdLookupResult, ColdLookupStatus, _evidence(), build_upsert_args(), decode_event_doc(), PgEventArchiveRepository

### Community 85 - "ToolContext"
Cohesion: 0.10
Nodes (8): handle_classify_event(), handle_defer_event(), handle_hold_watch(), handle_request_user_approval(), handle_respond_to_jarvis(), handle_wait_for_agent(), handle_wait_for_jarvis(), ToolContext

### Community 87 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 88 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 89 - "LiveAPIAdapter"
Cohesion: 0.09
Nodes (3): _build_skill_refs(), _is_private_event(), LiveAPIAdapter

### Community 90 - "ArchiveTenantFilter"
Cohesion: 0.08
Nodes (7): ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email(), tenant_sql_args(), EscalationRepository

### Community 91 - "QuotaTracker"
Cohesion: 0.08
Nodes (7): is_enmaas_enabled(), _parse_ceiling_ratio(), parse_tpm_limit(), QuotaPoolRegistry, reset_quota_registry(), _parse_priority_aging_sec(), QuotaTracker

### Community 92 - "archive_repo_memory.py"
Cohesion: 0.11
Nodes (9): keyset_rows(), OutageSwitch, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key(), sanitize_archive_payload(), sanitize_col() (+1 more)

### Community 94 - "start_headhunter_task"
Cohesion: 0.07
Nodes (4): redact_error_text(), on_headhunter_done(), _raise_if_systemic_failure(), start_headhunter_task()

### Community 95 - "formatter.py"
Cohesion: 0.10
Nodes (14): build_access_denied_home_view(), build_event_report_md(), build_home_tab_view(), _context_line(), create_feedback_block(), _format_attachments_summary(), format_event_summary(), format_plan_block() (+6 more)

### Community 96 - "._create_system_review_event"
Cohesion: 0.10
Nodes (8): _find_wait_turn(), _format_event_summary_prefix(), _is_event_closed_or_missing(), _is_jarvis_visible(), _is_numeric_timestamp(), _normalize_status(), _resolve_user_wait_state(), BrainIntrospectionPort

### Community 97 - "jira.py"
Cohesion: 0.13
Nodes (11): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+3 more)

### Community 98 - "ArchiveUnavailableError"
Cohesion: 0.11
Nodes (5): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveUnavailableError, ArchiveDatabasePool

### Community 102 - "._poll_pr_feedback"
Cohesion: 0.09
Nodes (6): _bot_login(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts()

### Community 103 - "Any"
Cohesion: 0.13
Nodes (3): VcsContext, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 104 - "create_schedule"
Cohesion: 0.09
Nodes (9): _assert_schedule_mutate(), create_schedule(), delete_schedule(), get_schedule(), list_schedules(), _load_brain_context(), refine_instructions(), toggle_schedule() (+1 more)

### Community 105 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 109 - "TokenUsage"
Cohesion: 0.14
Nodes (12): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), TokenUsage, is_sidecar_pool_saturated() (+4 more)

### Community 110 - "fileAttachments.ts"
Cohesion: 0.12
Nodes (23): useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT, CRED_EXTS, encoder (+15 more)

### Community 111 - "approval_blocks.py"
Cohesion: 0.19
Nodes (14): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+6 more)

### Community 112 - "entity_extractor.py"
Cohesion: 0.14
Nodes (12): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, _clean_neuron_id(), _format_graph_context() (+4 more)

### Community 113 - "graphSync.ts"
Cohesion: 0.14
Nodes (20): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+12 more)

### Community 114 - "d8_task_token.py"
Cohesion: 0.11
Nodes (10): _is_external_d8_request(), _renew_if_valid_path(), resolve_d8_optional_caller(), _build_principal(), extract_task_token(), is_verified_global_task_token_for_event(), record_task_token_missing(), reset_task_token_missing_counts() (+2 more)

### Community 117 - "slack_approvals.py"
Cohesion: 0.19
Nodes (12): _md_to_mrkdwn(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error(), split_approval_value() (+4 more)

### Community 118 - "attachments.py"
Cohesion: 0.21
Nodes (14): TurnAttachment, AttachmentValidationError, _data_url(), enforce_event_attachment_budget(), is_credential_file(), _kind(), sanitize_attachment_filename(), sanitize_declared_mime() (+6 more)

### Community 119 - "EventArchiveRepository"
Cohesion: 0.09
Nodes (3): CortexRepository, EventArchiveRepository, ReportArchiveRepository

### Community 120 - "GitHubAppAuth"
Cohesion: 0.12
Nodes (3): _find_pem_file(), get_github_auth(), GitHubAppAuth

### Community 121 - "claude-guard.js"
Cohesion: 0.14
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 122 - "cli-setup.js"
Cohesion: 0.13
Nodes (20): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+12 more)

### Community 123 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 125 - "BrainLifecyclePort"
Cohesion: 0.10
Nodes (3): BrainLifecyclePort, BroadcastPort, JarvisPeerPort

### Community 126 - "ColdReadTier"
Cohesion: 0.15
Nodes (4): NegativeMissCache, cold_lookup(), ColdReadTier, _found()

### Community 127 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 128 - "archive_raw_sha1.py"
Cohesion: 0.17
Nodes (8): canonical_digest(), stored_copy_matches(), _accepts_param(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1(), warm_copy_confirmed()

### Community 129 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 132 - "TaskBridge"
Cohesion: 0.13
Nodes (3): consume_wake_task(), TaskBridge, set_registry_and_bridge()

### Community 135 - "slack_iam_blocks.py"
Cohesion: 0.23
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 136 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 138 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 141 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (15): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+7 more)

### Community 142 - "dispatch.py"
Cohesion: 0.15
Nodes (4): _check_security(), safe_execution(), wrapper(), SecurityError

### Community 143 - "JenkinsPlatformPort"
Cohesion: 0.12
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 147 - "tool_router.py"
Cohesion: 0.13
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 149 - "NeuronInfoPanel.tsx"
Cohesion: 0.18
Nodes (11): asNumber(), asString(), asStringArray(), Badge(), colorForType(), describeNeuron(), FALLBACK_COLORS, Hdr() (+3 more)

### Community 153 - "compress_contents"
Cohesion: 0.16
Nodes (8): compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), format_prune_notice(), _is_event_state_msg(), _part_char_size(), prune_notice_count()

### Community 154 - "maintainers.py"
Cohesion: 0.20
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 156 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 158 - "._process_candidates"
Cohesion: 0.13
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 162 - "HullLayerController.tsx"
Cohesion: 0.22
Nodes (13): createCachedBucketHullComputer(), drawNebulaHull(), HullLayerController(), HullLayerControllerProps, traceHullPath(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid() (+5 more)

### Community 164 - "handlers_cross_event.py"
Cohesion: 0.21
Nodes (7): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), can_cross_event_mutate(), _check_cross_event(), _event_source()

### Community 165 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 171 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 172 - "copy"
Cohesion: 0.47
Nodes (8): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads()

### Community 173 - "usage-tracker.js"
Cohesion: 0.26
Nodes (10): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+2 more)

### Community 175 - "event_namer.py"
Cohesion: 0.23
Nodes (4): generate_event_title(), get_adapter(), _get_semaphore(), sanitize_title()

### Community 178 - "adf_to_markdown"
Cohesion: 0.40
Nodes (8): _adf_to_text(), adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 181 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 184 - "build_gate_context"
Cohesion: 0.22
Nodes (4): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index()

### Community 186 - "llm_stats"
Cohesion: 0.25
Nodes (3): llm_stats(), receive_telemetry(), token_rollup()

### Community 188 - "useDeferCountdown.ts"
Cohesion: 0.47
Nodes (7): DeferCountdownState, useDeferCountdown(), computeDeferProgress(), DeferTimeline, formatDeferRemaining(), inferDeferFromConversation(), resolveDeferTimeline()

### Community 189 - "_md_table_to_text"
Cohesion: 0.25
Nodes (4): _replace(), _md_table_to_block_kit(), _md_table_to_text(), _parse_md_table()

### Community 197 - "archive_pool_config.py"
Cohesion: 0.38
Nodes (3): conn_kwargs(), init_conn(), resolve_dsn()

### Community 202 - "_compute_processed_up_to"
Cohesion: 0.33
Nodes (3): _compute_processed_up_to(), _is_participant_turn(), _is_steering_turn()

### Community 209 - "_append_user_turn"
Cohesion: 0.33
Nodes (3): _append_user_turn(), _is_function_response_part(), _validated_parts()

### Community 210 - "get_task_token_port"
Cohesion: 0.33
Nodes (3): get_task_token_port(), agent_ws_endpoint(), websocket_endpoint()

### Community 216 - "starterChips.ts"
Cohesion: 0.40
Nodes (3): STARTER_CHIPS, StarterChip, WorkspaceStarterChipsProps

## Knowledge Gaps
- **116 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `tenant_http_helpers.py`, `Brain`, `queue.py`, `is_tenancy_enforced`, `HeadhunterJira`, `EventEvidence`, `auth.py`, `brain.py`, `.list_observations`, `typing`, `os`, `tool_router.py`, `ArchitectureEvent`, `EventRepository`, `logging`, `src/models.py`, `slack.py`, `EventDocument`, `main.py`, `._validate_gitlab_ids`, `ScheduleRepository`, `DashboardWSAdapter`, `json`, `agent_ws_handler.py`, `Any`, `event_namer.py`, `ZsetKeysetCursor`, `nightwatcher.py`, `KargoObserver`, `BrainSkillLoader`, `list_shifts`, `.get_graph_data`, `ArchiveReportWriter`, `get_quota_registry`, `update_notebook_note`, `NightwatcherObserver`, `re`, `ConversationTurn`, `handlers_dispatch.py`, `lifespan`, `jenkins_observer.py`, `rename_observation`, `archive_models.py`, `._restage_pending_signal`, `._stage_pending_signal`, `LiveAPIAdapter`, `._count_pending`, `._downsample_snapshots`, `jira.py`, `delete_notebook_note`, `delete_observation`, `.drain_notes`, `.get_edge_metadata`, `create_schedule`, `TopologyRepository`, `attachments.py`, `PulseBatch`, `ColdReadTier`?**
  _High betweenness centrality (0.114) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.010497512437810946 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `PrincipalContext`, `is_tenancy_enforced`, `EventEvidence`, `auth.py`, `brain.py`, `src/models.py`, `slack.py`, `._process_with_llm`, `AgentSessionStore`, `EventDocument`, `main.py`, `DashboardWSAdapter`, `json`, `ReconcileScheduler`, `Any`, `._resolve_llm_params`, `BrainSkillLoader`, `agents/__init__.py`, `.get_system_stability_snapshot`, `._detect_repetition_collapse`, `get_registry_and_bridge`, `ConversationTurn`, `handlers_dispatch.py`, `lifespan`, `.start_event_loop`, `._extract_context_flags`, `_safe_int_env`, `.get_incident_adapter`, `.broadcast`, `.count_global_wip`, `._github_pr_differs`, `.has_jarvis_waiters`, `IdleTimeoutManager`, `attachments.py`, `PulseBatch`, `ReflexSearcher`, `BrainLifecyclePort`?**
  _High betweenness centrality (0.049) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `tenant_http_helpers.py` be split into smaller, more focused modules?**
  _Cohesion score 0.026055296393218796 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `Brain`, `queue.py`, `is_tenancy_enforced`, `EventEvidence`, `auth.py`, `brain.py`, `SlackChannel`, `typing`, `os`, `tool_router.py`, `EventRepository`, `GitLabPlatform`, `src/models.py`, `slack.py`, `._process_with_llm`, `EventDocument`, `handlers_cross_event.py`, `handlers_planning.py`, `DashboardWSAdapter`, `handlers_integration.py`, `get_quota_registry`, `re`, `_compute_processed_up_to`, `handlers_dispatch.py`, `Aligner`, `ToolContext`, `LiveAPIAdapter`, `formatter.py`, `_has_non_user_turns`, `._poll_pr_feedback`, `GitHubPlatform`, `approval_blocks.py`, `IdleTimeoutManager`, `BrainLifecyclePort`?**
  _High betweenness centrality (0.046) - this node is a cross-community bridge._