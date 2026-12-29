# Graph Report - Blackboard  (2026-12-29)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7843 nodes · 20286 edges · 234 communities (142 shown, 92 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 1786 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `07c57846`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- queue.py
- Brain
- typing
- infer_tenant_stamp
- iam/models.py
- Headhunter
- GitLabPlatform
- brain.py
- GitHubPlatform
- IAMDatabasePool
- client.ts
- archive_models.py
- PrincipalContext
- AssistanceRequestRecord
- api/types.ts
- nightwatcher.py
- EventRepository
- main.py
- Archivist
- tool_gates.py
- ConversationTurn
- App.tsx
- credentials.js
- IAMNotFoundError
- archive_item.py
- chat.py
- archive_cold_tier.py
- archive_sweeper.py
- TokenMeter
- cli-executor.js
- WorkspaceScopeContext.tsx
- ._process_with_llm
- src/models.py
- FlowCollector
- DashboardWSAdapter
- .generate
- headhunter_pending_todos
- _run
- KnowledgeGraphStore
- ReconcileScheduler
- EventEvidence
- runtime.py
- context_parts.py
- headhunter_gitlab.py
- types.py
- formatter.py
- _BrainToolContext
- get_quota_registry
- ArchiveUnavailableError
- BrainSkillLoader
- headhunter_github.py
- HeadhunterCircuitBreaker
- SlackChannel
- KargoObserver
- hooks/index.ts
- storage-recycler.js
- ws-client.js
- handlers_integration.py
- IAMRepositoryPort
- agent_ws_handler.py
- ClaudeAdapter
- .start_event_loop
- state/ports.py
- reconcile.py
- Aligner
- AgentClient
- routes/timekeeper.py
- WebSocketContext.tsx
- TaskTokenRedisAdapter
- sanitize_untrusted_line
- useCortexData.ts
- AgentRegistry
- observations_mgmt.py
- is_tenancy_enforced
- ._process_event_inner
- LiveAPIAdapter
- dispatch.py
- KubernetesSpawnHealthAdapter
- planState.ts
- build
- TokenUsage
- jira.py
- graphMerge.ts
- EphemeralProvisioner
- handlers_dispatch.py
- event_to_markdown
- ArgoCDObserver
- fileAttachments.ts
- catalog-skills.js
- ._handle_tool_call
- llm_error_classifier.py
- graphSync.ts
- QuotaTracker
- SlackAccessGate
- useQueue.ts
- JenkinsAdapter
- redact_pii
- JenkinsObserver
- RedisClient
- vcs_approval.py
- PulseBatch
- TopologyRepository
- jira_incident.py
- math
- _handle_wake_register
- _resolve_phase
- ArchiveTenantFilter
- GitHubAppAuth
- OpsStateContext.tsx
- claude-guard.js
- cli-setup.js
- ReflexSearcher
- slack_approvals.py
- AsyncGitHubClient
- _sanitize_analysis_text
- ._create_system_review_event
- handlers_lookup.py
- ._authorize_plan_decision
- ._publish_home_tab
- state.js
- process-group.js
- vcs-mcp.js
- topology_assembler.py
- slack.py
- .scroll
- slack_iam_blocks.py
- orbitalPhysics.ts
- build_onboarding_cta_blocks
- SlackIamNotifier
- ObservationRepository
- graph/types.ts
- slack_signing.py
- http-handler.js
- jenkins-mcp.js
- .poll_and_process
- OIDCKeyAdapter
- JarvisPeerPort
- MultiInstallationManager
- subreaper.py
- JenkinsPlatformPort
- AgentSessionStore
- has_unevaluated_close_blocker
- ScheduleCreateRequest
- EscalationRepository
- generate_event_title
- HeadhunterJira
- ._extract_context_flags
- handlers_planning.py
- CacheControlController
- build_gate_context
- evaluate_gates
- IdleTimeoutManager
- fermatLayout.ts
- team-chat-mcp.js
- RegNonceSecretPort
- ._cleanup_stale_events
- ._drain_once
- blackboard-mcp.js
- kubearchive-mcp.js
- src/ports.py
- BrainIntrospectionPort
- GitLabTokenAuth
- communityHulls.ts
- sanitize_kargo_id
- ._process_candidates
- ._triage_and_build_evidence
- parseReport.ts
- oidc_prewarm.py
- K8sNonceSecretAdapter
- resolve_ca_bundle
- .has_reeval_signal
- _get_canonical_or_alias
- list_shifts
- ArchiveReportWriter
- ConversationMessage
- TimeKeeperObserver
- adf_to_markdown
- update_notebook_note
- update_knowledge
- PgReportArchiveRepository
- CortexRepository
- followup_context.py
- useWebGLRecovery.ts
- clipboard.ts
- io
- _append_user_turn
- LLMPort
- TaskTokenClaims
- sweep_dangling_approvals
- stripAnsi.ts
- dex_proxy
- lensAnimator.ts
- delete_knowledge
- _resolve_github_head
- starterChips.ts
- event_session_tenant_kwargs
- _patch_enum_fields
- _get_semaphore
- get_intermediate_tools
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
2. `Brain` - 188 edges
3. `ConversationTurn` - 166 edges
4. `PrincipalContext` - 155 edges
5. `EventDocument` - 146 edges
6. `EventRepository` - 109 edges
7. `ToolContext` - 104 edges
8. `GitHubPlatform` - 102 edges
9. `GateContext` - 100 edges
10. `is_tenancy_enforced()` - 92 edges

## Surprising Connections (you probably didn't know these)
- `DashboardWSAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/dashboard_ws.py → src/state/blackboard.py
- `LiveAPIAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/live_api_adapter.py → src/state/blackboard.py
- `Brain` --uses--> `BlackboardState`  [INFERRED]
  src/agents/brain.py → src/state/blackboard.py
- `handle_list_observations()` --uses--> `BlackboardState`  [INFERRED]
  src/agents/handlers_observations.py → src/state/blackboard.py
- `handle_record_observation()` --uses--> `BlackboardState`  [INFERRED]
  src/agents/handlers_observations.py → src/state/blackboard.py

## Import Cycles
- None detected.

## Communities (234 total, 92 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (7): _filter_journal_entries_for_caller(), delete_notebook_note(), get_event_report(), get_topology(), BlackboardState, _match(), calculate_health_from_argocd()

### Community 1 - "queue.py"
Cohesion: 0.03
Nodes (108): resolve_lesson_source_team_id(), can_append_message(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request() (+100 more)

### Community 2 - "Brain"
Cohesion: 0.02
Nodes (8): Brain, on_huddle(), on_progress(), _persist_session(), on_huddle(), on_progress(), DispatchMeta, get_registry_and_bridge()

### Community 3 - "typing"
Cohesion: 0.03
Nodes (19): JobResult, _event_label_value(), _secret_name(), _sanitize_lesson_text(), get_adapter(), _env_flag(), _parse_job_metadata(), create_adapter() (+11 more)

### Community 4 - "infer_tenant_stamp"
Cohesion: 0.03
Nodes (56): get_archivist(), get_blackboard(), get_kg_store(), get_pulse_tracker(), can_view_tenant_item(), infer_tenant_stamp(), is_verified_global_task_token_for_event(), task_token_allows_private_event() (+48 more)

### Community 5 - "iam/models.py"
Cohesion: 0.04
Nodes (59): is_effective_iam_active(), require_iam_enabled(), require_platform_admin(), invalidate_binding_cache(), IAMError, IAMInternalError, IdpManagedError, get_iam_cache() (+51 more)

### Community 6 - "Headhunter"
Cohesion: 0.03
Nodes (16): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+8 more)

### Community 7 - "GitLabPlatform"
Cohesion: 0.04
Nodes (6): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _valid_positive_int(), get_gitlab_auth()

### Community 8 - "brain.py"
Cohesion: 0.03
Nodes (48): _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _cancel_reflex_searcher() (+40 more)

### Community 9 - "GitHubPlatform"
Cohesion: 0.03
Nodes (4): GitHubPlatform, _add_fail(), _one(), BoolOutcome

### Community 10 - "IAMDatabasePool"
Cohesion: 0.05
Nodes (52): normalize_email(), TeamMembershipClaim, IAMDatabasePool, _init_conn(), GroupSyncSnapshot, UserRecord, validate_admin_demotion(), append_audit_log() (+44 more)

### Community 11 - "client.ts"
Cohesion: 0.03
Nodes (98): ApiError, applyLessons(), approveEvent(), closeEvent(), correctMemory(), createKnowledge(), createLesson(), createSchedule() (+90 more)

### Community 12 - "archive_models.py"
Cohesion: 0.04
Nodes (32): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+24 more)

### Community 13 - "PrincipalContext"
Cohesion: 0.04
Nodes (36): extract_requested_scope(), _is_external_d8_request(), _renew_if_valid_path(), require_tenant_read(), resolve_d8_optional_caller(), _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal() (+28 more)

### Community 14 - "AssistanceRequestRecord"
Cohesion: 0.05
Nodes (29): parse_onboarding_view_state(), register_iam_action_handlers(), _handle_action(), register_onboarding_handlers(), _handle_view(), _resolve_and_submit(), MemoryOnboardingMixin, AdminGuardrailError (+21 more)

### Community 15 - "api/types.ts"
Cohesion: 0.03
Nodes (97): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+89 more)

### Community 16 - "nightwatcher.py"
Cohesion: 0.04
Nodes (33): QuotaExhaustedError, RequestExceedsBurstError, PulseContext, ShiftIncident, ShiftInvestigation, ShiftReport, _append_user_turn(), _count_failed_clusters() (+25 more)

### Community 18 - "main.py"
Cohesion: 0.03
Nodes (32): set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner(), get_architect(), get_archive_pool(), get_argocd_observer() (+24 more)

### Community 19 - "Archivist"
Cohesion: 0.05
Nodes (3): Archivist, _defang_call_tags(), VectorStore

### Community 20 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 21 - "ConversationTurn"
Cohesion: 0.08
Nodes (38): emit_tool_result(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _emit_undelivered_tool_result(), handle_reply_to_agent(), handle_report_incident(), handle_ask_release_ai() (+30 more)

### Community 22 - "App.tsx"
Cohesion: 0.03
Nodes (21): getConfig(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AppConfig, AuthConfig, App() (+13 more)

### Community 23 - "credentials.js"
Cohesion: 0.06
Nodes (69): is429Error(), registerMCPsAndHooks(), resolveCommand(), writeAgyMcpServer(), writeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT() (+61 more)

### Community 24 - "IAMNotFoundError"
Cohesion: 0.07
Nodes (12): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, DuplicatePendingRequestError, IAMNotFoundError, ResourceAlreadyBoundError (+4 more)

### Community 25 - "archive_item.py"
Cohesion: 0.05
Nodes (12): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient(), ArchiveItemProcessor (+4 more)

### Community 26 - "chat.py"
Cohesion: 0.06
Nodes (27): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), _degraded_allowed(), resolve_slack_followup_stamp(), resolve_chat_stamp() (+19 more)

### Community 27 - "archive_cold_tier.py"
Cohesion: 0.06
Nodes (21): bulk_read_scope(), NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), clear_deep(), reschedule_or_dead() (+13 more)

### Community 28 - "archive_sweeper.py"
Cohesion: 0.05
Nodes (18): canonical_digest(), stored_copy_matches(), _accepts_param(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1(), warm_copy_confirmed(), memory_ratio() (+10 more)

### Community 29 - "TokenMeter"
Cohesion: 0.04
Nodes (14): _parse_ttl(), resolve_mode(), resolve_policy(), resolve_ttl_bounds(), BoundedTeamCounter, normalize_location(), normalize_model_id(), normalize_team_id() (+6 more)

### Community 30 - "cli-executor.js"
Cohesion: 0.06
Nodes (54): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+46 more)

### Community 31 - "WorkspaceScopeContext.tsx"
Cohesion: 0.07
Nodes (52): bulkDeleteObservations(), deleteObservation(), getEventObservations(), getEvents(), getFlowHistory(), getFlowMetrics(), getGlobalObservations(), getGraphData() (+44 more)

### Community 32 - "._process_with_llm"
Cohesion: 0.04
Nodes (10): _BatchContext, _ensure_recall_tool_if_needed(), _QuotaShedState, RepetitionCollapse, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes() (+2 more)

### Community 33 - "src/models.py"
Cohesion: 0.05
Nodes (27): handle_request_user_approval(), find_unreturned_routed_agents(), AppNode, ApprovalCommitResult, ApprovalOption, ChatRequest, ChatResponse, EventInput (+19 more)

### Community 34 - "FlowCollector"
Cohesion: 0.05
Nodes (15): FlowSnapshot, _aggregate_wip_by_team(), default_redis_health(), FlowCollector, _norm_wip_team(), get_event_flow(), delta(), get_flow_history() (+7 more)

### Community 35 - "DashboardWSAdapter"
Cohesion: 0.09
Nodes (10): DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), _strip_expired_roles(), WSClientSession, prompt_display_name() (+2 more)

### Community 36 - ".generate"
Cohesion: 0.07
Nodes (14): build_extra_body(), is_unsupported_cache_control_error(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax() (+6 more)

### Community 37 - "headhunter_pending_todos"
Cohesion: 0.05
Nodes (31): get_token_meter(), _aligner_candidates(), aligner_pending_items(), _closed_rows(), _extract_snapshot_items(), get_event_document(), get_knowledge(), get_lesson() (+23 more)

### Community 38 - "_run"
Cohesion: 0.08
Nodes (6): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 39 - "KnowledgeGraphStore"
Cohesion: 0.08
Nodes (14): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire() (+6 more)

### Community 40 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 41 - "EventEvidence"
Cohesion: 0.08
Nodes (8): spawn_event_namer_task(), get_user_from_slack(), can_slack_user_mutate_event(), resolve_slack_intake_stamp(), resolve_slack_principal(), _degraded(), EventEvidence, fallback_title()

### Community 42 - "runtime.py"
Cohesion: 0.07
Nodes (20): collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop(), init_iam_lifespan() (+12 more)

### Community 43 - "context_parts.py"
Cohesion: 0.07
Nodes (23): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), extract_model_parts() (+15 more)

### Community 44 - "headhunter_gitlab.py"
Cohesion: 0.05
Nodes (8): _get_static_maintainer_emails(), _parse_ts_epoch(), PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot, redact_error_text(), on_headhunter_done(), start_headhunter_task()

### Community 45 - "types.py"
Cohesion: 0.07
Nodes (23): get_cache_control_controller(), _close_or_pad_pending_fc(), _parse_drain_timeout(), get_cache_control_controller(), reset_quota_registry(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token() (+15 more)

### Community 46 - "formatter.py"
Cohesion: 0.07
Nodes (24): build_approval_blocks(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), build_access_denied_home_view(), build_home_tab_view() (+16 more)

### Community 48 - "get_quota_registry"
Cohesion: 0.09
Nodes (22): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, get_quota_registry(), acquire_raw_genai() (+14 more)

### Community 49 - "ArchiveUnavailableError"
Cohesion: 0.07
Nodes (13): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveUnavailableError, cold_tier_ready(), is_archive_unavailable(), is_missing_schema(), is_saturated() (+5 more)

### Community 51 - "headhunter_github.py"
Cohesion: 0.06
Nodes (12): _bot_login(), _csv_env(), _get_static_maintainer_emails(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts() (+4 more)

### Community 52 - "HeadhunterCircuitBreaker"
Cohesion: 0.05
Nodes (4): _poll_one(), _poll_one(), HeadhunterCircuitBreaker, _raise_if_systemic_failure()

### Community 53 - "SlackChannel"
Cohesion: 0.07
Nodes (4): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel

### Community 54 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 55 - "hooks/index.ts"
Cohesion: 0.08
Nodes (40): createChatEvent(), fetchIamAudit(), fetchIamBindings(), fetchIamHealth(), fetchIamInbox(), fetchIamMe(), fetchIamTeams(), fetchIamUsers() (+32 more)

### Community 56 - "storage-recycler.js"
Cohesion: 0.07
Nodes (38): withTaskStorage(), MAX_TASK_WALL_MS, parsePositiveInt(), parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS (+30 more)

### Community 57 - "ws-client.js"
Cohesion: 0.08
Nodes (36): abortPendingWake(), buildRegisterPayload(), clearIdleTimer(), crypto, {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument }, { executeCLIStreaming, prepareResultsDir, is429Error }, { filterSkillsByRole, filterSkillsByMode, swapActiveRules, restoreAllSkills } (+28 more)

### Community 58 - "handlers_integration.py"
Cohesion: 0.08
Nodes (22): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+14 more)

### Community 59 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (4): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, TeamRecord

### Community 60 - "agent_ws_handler.py"
Cohesion: 0.10
Nodes (13): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _heartbeat() (+5 more)

### Community 61 - "ClaudeAdapter"
Cohesion: 0.08
Nodes (7): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMResponse

### Community 62 - ".start_event_loop"
Cohesion: 0.06
Nodes (5): get_infra_notify(), set_flow_collector(), _QueueEntry, StateWatcher, _Subscription

### Community 63 - "state/ports.py"
Cohesion: 0.07
Nodes (9): ArchitectureEvent, EventType, HealthStatus, MessageStatus, NodeType, ScheduledEvent, infer_node_type(), MetricsRepository (+1 more)

### Community 64 - "reconcile.py"
Cohesion: 0.08
Nodes (16): sanitize_redis_port(), _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay(), _build_redis_client() (+8 more)

### Community 66 - "AgentClient"
Cohesion: 0.07
Nodes (4): Architect, AgentClient, Developer, SysAdmin

### Community 67 - "routes/timekeeper.py"
Cohesion: 0.07
Nodes (9): _assert_schedule_mutate(), create_schedule(), delete_schedule(), get_schedule(), list_schedules(), _load_brain_context(), refine_instructions(), toggle_schedule() (+1 more)

### Community 68 - "WebSocketContext.tsx"
Cohesion: 0.09
Nodes (25): getWSAuthFailureCallback(), UseWorkspaceShortcutsOptions, ActiveStreamsProvider(), ActiveStreamsContext, ActiveStreamsState, DEFAULT_ACTIVE_STREAMS, MessageHandler, ReconnectHandler (+17 more)

### Community 69 - "TaskTokenRedisAdapter"
Cohesion: 0.12
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 70 - "sanitize_untrusted_line"
Cohesion: 0.11
Nodes (20): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+12 more)

### Community 71 - "useCortexData.ts"
Cohesion: 0.09
Nodes (32): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getRecentPulses(), ActiveEvent, CognitiveTopologyResponse, EventSource, MergeGraphInput (+24 more)

### Community 73 - "observations_mgmt.py"
Cohesion: 0.08
Nodes (12): render_pdf(), build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations() (+4 more)

### Community 74 - "is_tenancy_enforced"
Cohesion: 0.11
Nodes (17): _cache_gen(), on_dm_message(), resolve_slack_target_channel(), canonical_workspace_id(), _BindingSnapshot, current_cache_gen(), _current_gen(), get_all_team_slack_channels() (+9 more)

### Community 75 - "._process_event_inner"
Cohesion: 0.06
Nodes (6): _compute_processed_up_to(), _is_automated_nudge(), _is_participant_turn(), _is_steering_turn(), _sanitize_error_text(), extract_jira_context()

### Community 77 - "dispatch.py"
Cohesion: 0.09
Nodes (12): _build_prompt(), _check_security(), dispatch_to_agent(), send_cancel(), __getattr__(), is_positive_finite_timeout(), safe_execution(), wrapper() (+4 more)

### Community 78 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.09
Nodes (4): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult

### Community 79 - "planState.ts"
Cohesion: 0.11
Nodes (25): ConversationTurn, DiffFile, DiffHunk, DiffLine, isFileHeaderAt(), parseUnifiedDiff(), DeferCountdownState, useDeferCountdown() (+17 more)

### Community 80 - "build"
Cohesion: 0.10
Nodes (10): make_token_flusher(), _flush_tokens(), run_loop(), touch_health(), build(), _loop(), main(), touch_health() (+2 more)

### Community 81 - "TokenUsage"
Cohesion: 0.11
Nodes (14): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled(), get_default_role_cli_map() (+6 more)

### Community 82 - "jira.py"
Cohesion: 0.13
Nodes (11): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+3 more)

### Community 83 - "graphMerge.ts"
Cohesion: 0.09
Nodes (19): TopologyCommunity, buildMergedGraphData(), computeActiveEventRadius(), CortexView, EXEC_TYPES, formatCommunityLabel(), getNeuronColor(), getNeuronSize() (+11 more)

### Community 85 - "handlers_dispatch.py"
Cohesion: 0.10
Nodes (10): _consecutive_tpm_defers(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_select_agent(), _max_tpm_reserve_defers(), _resolve_escalation_scope(), _resolve_event_agent_conn() (+2 more)

### Community 86 - "event_to_markdown"
Cohesion: 0.11
Nodes (12): _resolve_maintainer_enum(), CIAnalysis, _esc(), _esc_join(), event_to_markdown(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed() (+4 more)

### Community 88 - "fileAttachments.ts"
Cohesion: 0.11
Nodes (25): useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT, CRED_EXTS, encoder (+17 more)

### Community 89 - "catalog-skills.js"
Cohesion: 0.09
Nodes (19): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+11 more)

### Community 90 - "._handle_tool_call"
Cohesion: 0.09
Nodes (4): _build_skill_refs(), _is_private_event(), is_jarvis_acknowledgment(), strip_stabilization_wake_prefix()

### Community 91 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 92 - "graphSync.ts"
Cohesion: 0.13
Nodes (20): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+12 more)

### Community 93 - "QuotaTracker"
Cohesion: 0.10
Nodes (5): get_quota_tracker(), _parse_ceiling_ratio(), parse_tpm_limit(), QuotaPoolRegistry, QuotaTracker

### Community 95 - "useQueue.ts"
Cohesion: 0.11
Nodes (25): getActiveEvents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getHeadhunterPending(), getHeadhunterStatus(), getJenkinsPending(), getWaitingApprovalEvents() (+17 more)

### Community 97 - "redact_pii"
Cohesion: 0.12
Nodes (12): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), can_cross_event_mutate(), _check_cross_event(), _clean_part(), _event_source() (+4 more)

### Community 99 - "RedisClient"
Cohesion: 0.10
Nodes (6): api_info(), health_check(), skills_version(), spa_fallback(), get_redis(), RedisClient

### Community 100 - "vcs_approval.py"
Cohesion: 0.14
Nodes (12): normalize_gitlab_host(), ApprovalDriftResult, _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha(), _gitlab_ctx_matches_mr_url(), is_stale_verification_gitlab_mirror(), _is_vcs_backed_event() (+4 more)

### Community 101 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 103 - "jira_incident.py"
Cohesion: 0.12
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 104 - "math"
Cohesion: 0.14
Nodes (9): _parse_priority_aging_sec(), _parse_interval(), collect_redis_health(), build_worker_status_payload(), _is_finite_num(), parse_worker_status(), sanitize_error_name(), publish_worker_status() (+1 more)

### Community 105 - "_handle_wake_register"
Cohesion: 0.13
Nodes (4): _handle_wake_register(), consume_wake_task(), _dispatch_timeout_s(), TaskBridge

### Community 106 - "_resolve_phase"
Cohesion: 0.09
Nodes (5): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort, resolve_event_domain(), _resolve_phase()

### Community 107 - "ArchiveTenantFilter"
Cohesion: 0.10
Nodes (3): ArchiveTenantFilter, EventArchiveRepository, ReportArchiveRepository

### Community 108 - "GitHubAppAuth"
Cohesion: 0.12
Nodes (3): _find_pem_file(), get_github_auth(), GitHubAppAuth

### Community 109 - "OpsStateContext.tsx"
Cohesion: 0.13
Nodes (19): getAgents(), getKargoStages(), AgentRegistryEntry, ApprovalErrorKind, EventEvidence, KargoStageStatus, AGENTS, ApprovalErrorState (+11 more)

### Community 110 - "claude-guard.js"
Cohesion: 0.14
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 111 - "cli-setup.js"
Cohesion: 0.11
Nodes (20): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+12 more)

### Community 113 - "slack_approvals.py"
Cohesion: 0.20
Nodes (12): build_writein_modal(), verify_writein_metadata(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error() (+4 more)

### Community 114 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 115 - "_sanitize_analysis_text"
Cohesion: 0.11
Nodes (11): _annotation_replace(), _strip_pipeline_annotations(), _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail() (+3 more)

### Community 116 - "._create_system_review_event"
Cohesion: 0.16
Nodes (8): _find_wait_turn(), _format_event_summary_prefix(), _is_event_closed_or_missing(), _is_jarvis_visible(), _is_numeric_timestamp(), _normalize_status(), _resolve_user_wait_state(), _sanitize_inline_text()

### Community 117 - "handlers_lookup.py"
Cohesion: 0.12
Nodes (8): _safe_int(), _format_bounded_journal(), _safe_seconds(), is_stabilization_wake(), is_turn_stabilization_wake(), safe_score(), _turn_field(), sanitize_prompt_text()

### Community 118 - "._authorize_plan_decision"
Cohesion: 0.15
Nodes (7): _process_decision(), _PlanDecision, handle_approve(), handle_approve_sha(), handle_reject(), ApprovalResolution, _mask_email()

### Community 119 - "._publish_home_tab"
Cohesion: 0.14
Nodes (9): admit_slack_user(), _safe_stash(), handle_app_home_opened(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), _refresh_home() (+1 more)

### Community 120 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 121 - "process-group.js"
Cohesion: 0.17
Nodes (17): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn() (+9 more)

### Community 122 - "vcs-mcp.js"
Cohesion: 0.10
Nodes (8): gh, GH_PR, gl, GL_MR, HANDLERS, { isPlainObj, hasOwn, redactTokens }, readline, TOOLS

### Community 123 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 124 - "slack.py"
Cohesion: 0.15
Nodes (7): table_block_to_code_block(), _handle_open(), claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt()

### Community 126 - "slack_iam_blocks.py"
Cohesion: 0.23
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 127 - "orbitalPhysics.ts"
Cohesion: 0.18
Nodes (17): CommunitySeed, computeCommunityMotion(), computeNodeHome(), finiteOr(), getWorldRestPositions(), hashPhase(), isBeltCommunity(), isSimulatedNode() (+9 more)

### Community 128 - "build_onboarding_cta_blocks"
Cohesion: 0.18
Nodes (6): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 131 - "graph/types.ts"
Cohesion: 0.21
Nodes (13): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+5 more)

### Community 132 - "slack_signing.py"
Cohesion: 0.25
Nodes (7): derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token(), verify_card_token(), verify_onboarding_token(), _verify_token()

### Community 133 - "http-handler.js"
Cohesion: 0.15
Nodes (14): { AGENT_CLI, AGENT_MODEL, DEFAULT_WORK_DIR, PORT, BRAIN_HTTP_URL, EVENT_ID }, { claudeMergeGuard }, { executeCLI }, fs, {
  hasGitHubCredentials,
  discoverAndGenerateTokens,
  setupGitCredentials,
  setupGitHubTooling,
  hasGitLabCredentials,
  readGitLabToken,
  setupGitLabCredentials,
  setupGitLabTooling,
  setupArgoCDMCP,
  setupCLILogins,
  setupRegistryCredentials,
  setupRemoteK8sMCPs,
  getRemoteClustersMeta,
  GITLAB_HOST,
}, http, isBrainTarget(), { isReadOnlyRoleName } (+6 more)

### Community 134 - "jenkins-mcp.js"
Cohesion: 0.24
Nodes (16): fetchBuildParameters(), handleLine(), handleToolCall(), https, httpsGetJson(), JENKINS_URL, jenkinsGetBuildStatus(), jenkinsGetRecentBuilds() (+8 more)

### Community 140 - "subreaper.py"
Cohesion: 0.18
Nodes (6): handler(), main(), setup_subreaper(), install(), _make_hook(), restore()

### Community 141 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 142 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 143 - "has_unevaluated_close_blocker"
Cohesion: 0.13
Nodes (8): _batch_is_terminal_for_flush(), _is_close_phase_fc(), _wait_for_user_admissible(), can_transition_to_close(), has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_turn_jarvis_ack_or_wake()

### Community 146 - "generate_event_title"
Cohesion: 0.15
Nodes (3): generate_event_title(), HeadhunterItemActionRequest, sanitize_title()

### Community 148 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 149 - "handlers_planning.py"
Cohesion: 0.24
Nodes (6): _auto_complete_step(), _canonical_role(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 152 - "build_gate_context"
Cohesion: 0.17
Nodes (5): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 153 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 155 - "fermatLayout.ts"
Cohesion: 0.24
Nodes (12): computeFermatLayout(), DUST_BELT_INNER_R, DUST_BELT_OUTER_R, hashUnitSigned(), layoutNebulae(), layoutOrbit(), MAX_ORBIT_DISCS, ORBIT_EVEN_TIER_R (+4 more)

### Community 156 - "team-chat-mcp.js"
Cohesion: 0.24
Nodes (9): ALL_TOOLS, getTools(), handleToolCall(), http, httpGet(), httpPost(), readline, rl (+1 more)

### Community 160 - "blackboard-mcp.js"
Cohesion: 0.25
Nodes (8): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS

### Community 161 - "kubearchive-mcp.js"
Cohesion: 0.22
Nodes (7): enc(), handleToolCall(), https, httpsGet(), readline, rl, TOOLS

### Community 165 - "communityHulls.ts"
Cohesion: 0.22
Nodes (8): createCachedBucketHullComputer(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), NebulaParticle, nebulaParticleCache, CommunityHull, Point2D

### Community 167 - "sanitize_kargo_id"
Cohesion: 0.27
Nodes (5): _is_container_terminated(), _is_fence_close(), _match_fence_open(), _prefix_tokens(), sanitize_kargo_id()

### Community 171 - "parseReport.ts"
Cohesion: 0.24
Nodes (9): JournalEntry, KNOWN_SECTIONS, ParsedReport, ParsedSection, ParsedTurn, parseJournal(), parseReportMarkdown(), parseTurns() (+1 more)

### Community 184 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 187 - "update_knowledge"
Cohesion: 0.29
Nodes (3): demote_lesson(), update_knowledge(), verify_lesson()

### Community 190 - "followup_context.py"
Cohesion: 0.48
Nodes (3): _age_str(), build_followup_context(), build_followup_turns()

### Community 191 - "useWebGLRecovery.ts"
Cohesion: 0.38
Nodes (6): probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS, STABLE_RESET_MS, useWebGLRecovery()

### Community 192 - "clipboard.ts"
Cohesion: 0.43
Nodes (6): ANSI_SEQUENCES, CLIPBOARD_UNSAFE_CHARS, copyLogLines(), sanitizeClipboardLog(), sanitizeClipboardText(), stripAnsiSequences()

### Community 200 - "_append_user_turn"
Cohesion: 0.33
Nodes (3): _append_user_turn(), _is_function_response_part(), _validated_parts()

### Community 204 - "stripAnsi.ts"
Cohesion: 0.40
Nodes (4): annotationReplacer(), PIPELINE_ANNOTATION_RE, REDACTION_TRIGGER_KEYWORDS, stripJenkinsNoise()

## Knowledge Gaps
- **92 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `queue.py`, `Brain`, `typing`, `infer_tenant_stamp`, `brain.py`, `archive_models.py`, `PrincipalContext`, `nightwatcher.py`, `main.py`, `HeadhunterJira`, `generate_event_title`, `ConversationTurn`, `archive_item.py`, `chat.py`, `archive_cold_tier.py`, `archive_sweeper.py`, `src/models.py`, `FlowCollector`, `DashboardWSAdapter`, `headhunter_pending_todos`, `EventEvidence`, `headhunter_gitlab.py`, `get_quota_registry`, `BrainSkillLoader`, `headhunter_github.py`, `list_shifts`, `ArchiveReportWriter`, `ConversationMessage`, `update_notebook_note`, `agent_ws_handler.py`, `state/ports.py`, `reconcile.py`, `routes/timekeeper.py`, `observations_mgmt.py`, `sweep_dangling_approvals`, `LiveAPIAdapter`, `build`, `jira.py`, `PulseBatch`, `TopologyRepository`, `_resolve_phase`, `handlers_lookup.py`, `._authorize_plan_decision`, `slack.py`?**
  _High betweenness centrality (0.163) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.0074191446511076885 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `queue.py`, `brain.py`, `JarvisPeerPort`, `PrincipalContext`, `AgentSessionStore`, `AssistanceRequestRecord`, `main.py`, `._extract_context_flags`, `ConversationTurn`, `chat.py`, `IdleTimeoutManager`, `._cleanup_stale_events`, `._process_with_llm`, `FlowCollector`, `DashboardWSAdapter`, `._resolve_llm_params`, `sanitize_kargo_id`, `ReconcileScheduler`, `EventEvidence`, `BrainSkillLoader`, `.start_event_loop`, `state/ports.py`, `._process_event_inner`, `dispatch.py`, `event_session_tenant_kwargs`, `PulseBatch`, `ReflexSearcher`, `slack.py`?**
  _High betweenness centrality (0.062) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `queue.py` be split into smaller, more focused modules?**
  _Cohesion score 0.025736820257368204 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `queue.py`, `Brain`, `typing`, `GitLabPlatform`, `brain.py`, `GitHubPlatform`, `EventRepository`, `handlers_planning.py`, `chat.py`, `._cleanup_stale_events`, `._process_with_llm`, `src/models.py`, `src/ports.py`, `DashboardWSAdapter`, `EventEvidence`, `context_parts.py`, `headhunter_gitlab.py`, `formatter.py`, `headhunter_github.py`, `SlackChannel`, `handlers_integration.py`, `followup_context.py`, `state/ports.py`, `Aligner`, `._process_event_inner`, `LiveAPIAdapter`, `sweep_dangling_approvals`, `handlers_dispatch.py`, `._handle_tool_call`, `redact_pii`, `_resolve_phase`, `handlers_lookup.py`, `._authorize_plan_decision`, `slack.py`?**
  _High betweenness centrality (0.054) - this node is a cross-community bridge._