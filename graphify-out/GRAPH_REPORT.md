# Graph Report - Blackboard  (2026-12-31)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8464 nodes · 22102 edges · 245 communities (160 shown, 85 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 1899 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `548053cc`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- is_tenancy_enforced
- PrincipalContext
- queue.py
- GitHubPlatform
- ConversationTurn
- Headhunter
- Brain
- iam/models.py
- argocd_instances.py
- client.ts
- GitLabPlatform
- os
- auth.py
- IAMDatabasePool
- Archivist
- .start_event_loop
- blackboard.py
- EventRepository
- nightwatcher.py
- IAMRepositoryPort
- ._run_agent_task
- App.tsx
- brain.py
- api/types.ts
- gemini_client.py
- tool_gates.py
- main.py
- SlackChannel
- credentials.js
- typing
- sanitize_untrusted_line
- EventDocument
- ClaudeAdapter
- cli-executor.js
- iam.ts
- ._process_with_llm
- infer_tenant_stamp
- GitHubAppAuth
- archive_item.py
- time
- flow_collector.py
- dataclasses
- DashboardWSAdapter
- KnowledgeGraphStore
- headhunter.py
- jira.py
- binding_resolver.py
- TokenMeter
- useQueue.ts
- TaskTokenRedisAdapter
- chat.py
- get_quota_registry
- ArchiveUnavailableError
- headhunter_github.py
- AgentRegistry
- archive_repo_memory.py
- _BrainToolContext
- archive_models.py
- ws-client.js
- Any
- KargoObserver
- BrainSkillLoader
- JenkinsObserver
- AgentClient
- storage-recycler.js
- slack.py
- lifecycle_observers.py
- _run
- ZsetKeysetCursor
- LiveAPIAdapter
- ArchiveTenantFilter
- handlers_state.py
- EphemeralProvisioner
- HeadhunterJira
- slack_iam_blocks.py
- ScheduleRepository
- context_parts.py
- ArgoCDObserver
- reconcile.py
- observations_mgmt.py
- archive_cold_tier.py
- OpsStateContext.tsx
- graphMerge.ts
- observations_reporter.py
- cache.py
- TopologyRepository
- live_api_adapter.py
- ws_tenancy.py
- routes/timekeeper.py
- archive_rebuild_cursor.py
- useCortexData.ts
- planState.ts
- argocd_secrets.py
- collections_abc
- http-handler.js
- Aligner
- ArgoCDRestClient
- types.py
- fileAttachments.ts
- graphSync.ts
- formatter.py
- llm_error_classifier.py
- approval_blocks.py
- JiraIncidentAdapter
- PulseBatch
- JenkinsAdapter
- SlackAccessGate
- ReflexSearcher
- claude-guard.js
- json
- jenkins_observer.py
- dispatch.py
- cli-setup.js
- format_event_summary
- math
- build
- vcs-mcp.js
- topology_assembler.py
- jenkins.py
- handlers_cross_event.py
- utils/__init__.py
- slack_approvals.py
- schema.py
- .transition_escalation_to_suppression
- ActiveStreamsContext.tsx
- catalog-skills.js
- argocd_client.py
- _as_dict
- ._authorize_plan_decision
- orbitalPhysics.ts
- compress_contents
- jarvis_ack.py
- d8_task_token.py
- ObservationRepository
- graph/types.ts
- jenkins-mcp.js
- archive_raw_sha1.py
- ._cleanup_stale_events
- HeadhunterCircuitBreaker
- llm/__init__.py
- ._register_handlers
- useArgoCDInstances.ts
- WorkspaceScopeContext.tsx
- OIDCKeyAdapter
- JarvisPeerPort
- build_onboarding_cta_blocks
- argocd.py
- Any
- AgentSessionStore
- IncidentAdapterPort
- RedisClient
- useTimeKeeper.ts
- adf_to_markdown
- _report_filters
- ._extract_context_flags
- ._process_candidates
- evaluate_gates
- get_current_shift
- IdleTimeoutManager
- TaskBridge
- ._connect
- ._dispatch_feedback
- fermatLayout.ts
- blackboard-mcp.js
- kubearchive-mcp.js
- team-chat-mcp.js
- usage-tracker.js
- AuthzCachePort
- list_agents
- BrainIntrospectionPort
- GitLabTokenAuth
- communityHulls.ts
- state.js
- journal-mcp.js
- brain_signal_hooks.py
- ._triage_and_build_evidence
- approval_binding_blocks.py
- parseReport.ts
- process-group.js
- oidc_prewarm.py
- .has_reeval_signal
- _get_canonical_or_alias
- build_gate_context
- BrainLifecyclePort
- overlayStack.ts
- io
- ._format_merge_evidence
- list_failed_stages
- ._detect_repetition_collapse
- QuotaExhaustedError
- update_notebook_note
- followup_context.py
- useWebGLRecovery.ts
- clipboard.ts
- _env_flag
- stripAnsi.ts
- dex_proxy
- lensAnimator.ts
- starterChips.ts
- jenkins_retrigger_cooldown_key
- delete_notebook_note
- safeOpen.ts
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
1. `BlackboardState` - 404 edges
2. `Brain` - 188 edges
3. `ConversationTurn` - 164 edges
4. `PrincipalContext` - 162 edges
5. `EventDocument` - 146 edges
6. `EventRepository` - 116 edges
7. `ToolContext` - 110 edges
8. `GitHubPlatform` - 103 edges
9. `Headhunter` - 99 edges
10. `GateContext` - 97 edges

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
- 3-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/models.py -> src/auth.py`
- 3-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/runtime.py -> src/auth.py`
- 4-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/authz_tenancy.py -> src/iam/models.py -> src/auth.py`

## Communities (245 total, 85 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (5): _filter_journal_entries_for_caller(), _defer_timeline_fields(), get_topology(), BlackboardState, calculate_health_from_argocd()

### Community 1 - "is_tenancy_enforced"
Cohesion: 0.03
Nodes (68): require_authenticated_if_enabled(), get_blackboard(), get_kg_store(), get_pulse_tracker(), can_view_tenant_item(), matches_active_scope_filter(), extract_requested_scope(), require_tenant_read() (+60 more)

### Community 2 - "PrincipalContext"
Cohesion: 0.03
Nodes (66): resolve_principal(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), get_task_token_missing_counts(), IAMError (+58 more)

### Community 3 - "queue.py"
Cohesion: 0.03
Nodes (87): resolve_lesson_source_team_id(), get_token_meter(), get_archivist(), get_brain(), _acquire_hh_poll_lock(), _busy_lock_response(), check_and_record_debounce(), _deny() (+79 more)

### Community 4 - "GitHubPlatform"
Cohesion: 0.02
Nodes (7): GitHubPlatform, _add_fail(), _poll_one(), _one(), _poll_one(), BoolOutcome, resolve_event_domain()

### Community 5 - "ConversationTurn"
Cohesion: 0.04
Nodes (63): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn() (+55 more)

### Community 6 - "Headhunter"
Cohesion: 0.03
Nodes (15): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+7 more)

### Community 8 - "iam/models.py"
Cohesion: 0.04
Nodes (27): parse_onboarding_view_state(), register_onboarding_handlers(), _handle_view(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), MemoryOnboardingMixin (+19 more)

### Community 9 - "argocd_instances.py"
Cohesion: 0.04
Nodes (29): _seed_on_iam_recovery(), ArgoCDObserverManager, _config_signature(), _ManagedEntry, ArgoCDInstanceConfig, ArgoCDInstancePatch, ArgoCDInstanceRuntimeStatus, is_cluster_svc_host() (+21 more)

### Community 10 - "client.ts"
Cohesion: 0.03
Nodes (107): ApiError, applyLessons(), approveEvent(), bulkDeleteObservations(), closeEvent(), correctMemory(), createKnowledge(), createLesson() (+99 more)

### Community 11 - "GitLabPlatform"
Cohesion: 0.04
Nodes (9): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int(), PlatformQueueItem (+1 more)

### Community 12 - "os"
Cohesion: 0.04
Nodes (46): _closed_statuses(), _closed_statuses_with_flag(), _check_jira_event_binding(), _emit_tool_result(), _extract_raw_attachment_markdown(), _extract_raw_attachment_markdown_with_meta(), _get_jira_reporter(), handle_ask_release_ai() (+38 more)

### Community 13 - "auth.py"
Cohesion: 0.05
Nodes (51): approval_denial_detail(), can_append_message(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request() (+43 more)

### Community 14 - "IAMDatabasePool"
Cohesion: 0.05
Nodes (52): IAMDatabaseUnavailableError, TeamMembershipClaim, IAMDatabasePool, _init_conn(), TeamRecord, UserRecord, validate_membership_change(), append_audit_log() (+44 more)

### Community 15 - "Archivist"
Cohesion: 0.04
Nodes (5): Archivist, _defang_call_tags(), _decode_cursor(), _encode_cursor(), VectorStore

### Community 16 - ".start_event_loop"
Cohesion: 0.03
Nodes (17): get_infra_notify(), set_flow_collector(), FairQueue, ReconcileScheduler, Trigger, GitHubPrRef, GitHubRunRef, GitLabMrRef (+9 more)

### Community 17 - "blackboard.py"
Cohesion: 0.04
Nodes (37): AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ArchitectureEvent, ChatRequest, ChatResponse, EventInput (+29 more)

### Community 19 - "nightwatcher.py"
Cohesion: 0.04
Nodes (33): _sanitize_lesson_text(), record_token_usage(), PulseContext, ShiftIncident, ShiftInvestigation, ShiftReport, _append_user_turn(), _count_failed_clusters() (+25 more)

### Community 20 - "IAMRepositoryPort"
Cohesion: 0.04
Nodes (18): register_iam_action_handlers(), _handle_action(), _resolve_and_submit(), classify_onboarding(), OnboardingInput, OnboardingResult, PreferencesInput, submit_user_onboarding() (+10 more)

### Community 21 - "._run_agent_task"
Cohesion: 0.05
Nodes (17): on_huddle(), on_progress(), _persist_session(), on_huddle(), on_progress(), _compute_processed_up_to(), _event_token_tenant(), _is_automated_nudge() (+9 more)

### Community 22 - "App.tsx"
Cohesion: 0.03
Nodes (26): getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AuthConfig, WSMessage, App() (+18 more)

### Community 23 - "brain.py"
Cohesion: 0.05
Nodes (46): _batch_is_terminal_for_flush(), _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx() (+38 more)

### Community 24 - "api/types.ts"
Cohesion: 0.03
Nodes (79): DEFAULT_LOGIN_DISCLAIMER, fetchMyPendingRequests(), patchMyPreferences(), submitOnboarding(), AdminSource, Agent, AlignerPendingItem, AppNode (+71 more)

### Community 25 - "gemini_client.py"
Cohesion: 0.05
Nodes (26): is_unsupported_cache_control_error(), _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _close_or_pad_pending_fc(), _coerce_part(), _decode_sig_bytes() (+18 more)

### Community 26 - "tool_gates.py"
Cohesion: 0.05
Nodes (76): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+68 more)

### Community 27 - "main.py"
Cohesion: 0.04
Nodes (34): should_start_headhunter(), _patch_enum_fields(), set_incident_options(), set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner() (+26 more)

### Community 28 - "SlackChannel"
Cohesion: 0.06
Nodes (3): spawn_event_namer_task(), SlackChannel, EventEvidence

### Community 29 - "credentials.js"
Cohesion: 0.07
Nodes (67): removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), writeAgyMcpServer(), writeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT() (+59 more)

### Community 30 - "typing"
Cohesion: 0.05
Nodes (10): claim_batch(), oom_tail(), warm_copy_confirmed(), memory_ratio(), cheap_candidates(), fetch_docs(), _get_many(), safe_doc_version() (+2 more)

### Community 31 - "sanitize_untrusted_line"
Cohesion: 0.05
Nodes (31): _is_close_phase_fc(), generate_event_title(), get_adapter(), _get_semaphore(), _clean_lines(), format_event_state_tail(), _format_bounded_journal(), _parse_plan_targets() (+23 more)

### Community 33 - "ClaudeAdapter"
Cohesion: 0.05
Nodes (10): estimate_content_tokens(), _walk(), ClaudeAdapter, _parse_priority_aging_sec(), QuotaTracker, Reservation, _stale_reservation_ttl_s(), FunctionCall (+2 more)

### Community 34 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 35 - "iam.ts"
Cohesion: 0.06
Nodes (57): createChatEvent(), bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding() (+49 more)

### Community 36 - "._process_with_llm"
Cohesion: 0.04
Nodes (9): _BatchContext, _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json() (+1 more)

### Community 37 - "infer_tenant_stamp"
Cohesion: 0.08
Nodes (22): _degraded_allowed(), resolve_slack_followup_stamp(), filter_slack_events_for_user(), resolve_slack_intake_stamp(), resolve_slack_target_channel(), resolve_chat_stamp(), resolve_followup_stamp(), _can_access() (+14 more)

### Community 38 - "GitHubAppAuth"
Cohesion: 0.05
Nodes (8): AsyncGitHubClient, _find_pem_file(), GitHubAppAuth, _handle_rate_limit(), MultiInstallationManager, _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 39 - "archive_item.py"
Cohesion: 0.05
Nodes (10): Backoff, ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient(), ArchiveItemProcessor, ItemResult, _raw_exceeds_limit() (+2 more)

### Community 40 - "time"
Cohesion: 0.08
Nodes (18): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+10 more)

### Community 41 - "flow_collector.py"
Cohesion: 0.06
Nodes (14): FlowSnapshot, _aggregate_wip_by_team(), default_redis_health(), FlowCollector, _norm_wip_team(), get_event_flow(), delta(), get_flow_history() (+6 more)

### Community 42 - "dataclasses"
Cohesion: 0.05
Nodes (6): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnFailed, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 43 - "DashboardWSAdapter"
Cohesion: 0.09
Nodes (7): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _split_bindings(), _strip_expired_roles(), get_cached_bindings()

### Community 44 - "KnowledgeGraphStore"
Cohesion: 0.08
Nodes (14): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire() (+6 more)

### Community 45 - "headhunter.py"
Cohesion: 0.05
Nodes (10): HeadhunterOperationError, JiraMissionSnapshotItem, JiraPlatformSnapshot, PlatformBreakerStatus, PlatformSnapshot, redact_error_text(), _NoAliasSafeLoader, on_headhunter_done() (+2 more)

### Community 46 - "jira.py"
Cohesion: 0.10
Nodes (30): _actor_label(), approve_mission(), _assign_and_transition_todo(), _build_live_event_map(), _fetch_one(), _check_active_event_conflict(), _coerce_updated_at(), _conflict_event_response() (+22 more)

### Community 47 - "binding_resolver.py"
Cohesion: 0.06
Nodes (24): _BindingSnapshot, current_cache_gen(), _current_gen(), _get_lock(), invalidate_binding_cache(), _load_snapshot(), _match_snap_team(), resolve_bound_team() (+16 more)

### Community 48 - "TokenMeter"
Cohesion: 0.05
Nodes (9): BoundedTeamCounter, normalize_model_id(), normalize_team_id(), _zero_bucket(), BoundedModelCounter, record_and_log_token_usage(), _sanitize_log_field(), TokenMeter (+1 more)

### Community 49 - "useQueue.ts"
Cohesion: 0.08
Nodes (46): getActiveEvents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getEventObservations(), getEvents(), getFlowHistory(), getFlowMetrics() (+38 more)

### Community 50 - "TaskTokenRedisAdapter"
Cohesion: 0.08
Nodes (11): _event_label_value(), K8sNonceSecretAdapter, _secret_name(), _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl() (+3 more)

### Community 51 - "chat.py"
Cohesion: 0.09
Nodes (25): _parse_ws_attachments(), prompt_display_name(), TurnAttachment, ChatEventRequest, ChatEventResponse, create_chat_event(), _create_followup(), lookup_event() (+17 more)

### Community 52 - "get_quota_registry"
Cohesion: 0.07
Nodes (22): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), get_quota_registry(), is_enmaas_enabled() (+14 more)

### Community 53 - "ArchiveUnavailableError"
Cohesion: 0.07
Nodes (14): ArchiveBreaker, bulk_read_scope(), in_bulk_read(), is_soft_failure(), ArchiveUnavailableError, cold_tier_ready(), is_archive_unavailable(), is_missing_schema() (+6 more)

### Community 54 - "headhunter_github.py"
Cohesion: 0.05
Nodes (15): _bot_login(), _csv_env(), _get_static_maintainer_emails(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts() (+7 more)

### Community 55 - "AgentRegistry"
Cohesion: 0.08
Nodes (6): AgentConnection, AgentRegistry, consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent(), send_cancel()

### Community 56 - "archive_repo_memory.py"
Cohesion: 0.07
Nodes (12): keyset_rows(), OutageSwitch, InMemoryEventArchiveRepository, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key(), sanitize_archive_payload() (+4 more)

### Community 58 - "archive_models.py"
Cohesion: 0.08
Nodes (16): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+8 more)

### Community 59 - "ws-client.js"
Cohesion: 0.07
Nodes (39): is429Error(), abortPendingWake(), buildRegisterPayload(), clearIdleTimer(), computeBackstopMs(), crypto, {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument } (+31 more)

### Community 60 - "Any"
Cohesion: 0.05
Nodes (5): _match(), HourlyTokenRetryBuffer, _is_valid_token_delta(), persist_hourly_token_usage_to_redis(), _sanitize_hourly_field_part()

### Community 61 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 63 - "JenkinsObserver"
Cohesion: 0.07
Nodes (3): JobResult, JenkinsObserver, _service_key()

### Community 64 - "AgentClient"
Cohesion: 0.06
Nodes (4): Architect, AgentClient, Developer, SysAdmin

### Community 65 - "storage-recycler.js"
Cohesion: 0.08
Nodes (36): withTaskStorage(), MAX_TASK_WALL_MS, parsePositiveInt(), parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS (+28 more)

### Community 66 - "slack.py"
Cohesion: 0.07
Nodes (18): get_user_from_slack(), build_access_denied_home_view(), build_onboarding_home_tab_view(), extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), table_block_to_code_block(), _handle_open() (+10 more)

### Community 67 - "lifecycle_observers.py"
Cohesion: 0.07
Nodes (12): set_argocd_manager(), set_argocd_observer(), set_argocd_store(), set_kargo_observer(), register_on_iam_healthy_callback(), start_argocd_manager(), start_jenkins_observer(), start_kargo_observer() (+4 more)

### Community 68 - "_run"
Cohesion: 0.12
Nodes (4): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema()

### Community 69 - "ZsetKeysetCursor"
Cohesion: 0.08
Nodes (6): ArchiveAlertEvaluator, IntervalGate, MemoryRelief, ZsetKeysetCursor, _missing(), trim_index()

### Community 71 - "ArchiveTenantFilter"
Cohesion: 0.07
Nodes (7): PgReportArchiveRepository, ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), _norm_email(), tenant_sql_args(), EscalationRepository

### Community 72 - "handlers_state.py"
Cohesion: 0.09
Nodes (19): _resolve_escalation_scope(), handle_request_user_approval(), _maybe_refresh_incident_suppression(), _reject_approval_request(), _validate_target_repo(), _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha() (+11 more)

### Community 73 - "EphemeralProvisioner"
Cohesion: 0.08
Nodes (3): RegNonceSecretPort, DispatchMetrics, EphemeralProvisioner

### Community 75 - "slack_iam_blocks.py"
Cohesion: 0.12
Nodes (9): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note() (+1 more)

### Community 76 - "ScheduleRepository"
Cohesion: 0.06
Nodes (5): ScheduledEvent, CortexRepository, EventArchiveRepository, ReportArchiveRepository, ScheduleRepository

### Community 77 - "context_parts.py"
Cohesion: 0.09
Nodes (14): _apply_sibling_signature(), build_function_response(), build_single_function_response(), extract_model_parts(), format_evidence_decay_reference(), _get_part_sig(), _is_empty_carrier_dict(), normalize_response_parts() (+6 more)

### Community 79 - "reconcile.py"
Cohesion: 0.10
Nodes (16): sanitize_redis_port(), _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay(), _build_redis_client() (+8 more)

### Community 80 - "observations_mgmt.py"
Cohesion: 0.07
Nodes (10): get_report_client(), render_pdf(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report(), rename_observation() (+2 more)

### Community 81 - "archive_cold_tier.py"
Cohesion: 0.10
Nodes (7): NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), journal_event_ids(), prefetch_journal_stamps()

### Community 82 - "OpsStateContext.tsx"
Cohesion: 0.09
Nodes (28): dispatchOpsError(), generateObservationsReport(), getAgents(), getKargoStages(), notifyOnboardingRequired(), AgentRegistryEntry, ApprovalErrorKind, EventEvidence (+20 more)

### Community 83 - "graphMerge.ts"
Cohesion: 0.09
Nodes (23): ActiveEvent, CognitiveTopologyResponse, TopologyCommunity, buildMergedGraphData(), computeActiveEventRadius(), CortexView, EXEC_TYPES, formatCommunityLabel() (+15 more)

### Community 84 - "observations_reporter.py"
Cohesion: 0.11
Nodes (16): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, acquire_raw_genai(), rollback_raw_genai() (+8 more)

### Community 85 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 87 - "live_api_adapter.py"
Cohesion: 0.11
Nodes (10): _build_skill_refs(), _find_wait_turn(), _format_event_summary_prefix(), _is_event_closed_or_missing(), _is_jarvis_visible(), _is_numeric_timestamp(), _normalize_status(), _resolve_user_wait_state() (+2 more)

### Community 88 - "ws_tenancy.py"
Cohesion: 0.11
Nodes (11): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, extract_instance_slug(), match_argocd_health_team() (+3 more)

### Community 89 - "routes/timekeeper.py"
Cohesion: 0.10
Nodes (10): ScheduleCreateRequest, _assert_schedule_mutate(), create_schedule(), delete_schedule(), get_schedule(), list_schedules(), _load_brain_context(), refine_instructions() (+2 more)

### Community 90 - "archive_rebuild_cursor.py"
Cohesion: 0.13
Nodes (12): clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep(), next_outage_backoff(), parse_cursor() (+4 more)

### Community 91 - "useCortexData.ts"
Cohesion: 0.11
Nodes (27): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getRecentPulses(), EventSource, CognitiveGraphResponse, CortexHeartbeatMessage, CortexShadowMessage (+19 more)

### Community 92 - "planState.ts"
Cohesion: 0.11
Nodes (25): ConversationTurn, DiffFile, DiffHunk, DiffLine, isFileHeaderAt(), parseUnifiedDiff(), DeferCountdownState, useDeferCountdown() (+17 more)

### Community 93 - "argocd_secrets.py"
Cohesion: 0.11
Nodes (7): ArgoCDCredentials, ArgoCDSecretError, ArgoCDSecretErrorReason, ArgoCDSecretResolverPort, _decode_b64_utf8(), K8sArgoCDSecretResolver, _reject_control_chars()

### Community 94 - "collections_abc"
Cohesion: 0.13
Nodes (8): CacheControlController, _LatchEntry, build_extra_body(), _parse_ttl(), resolve_mode(), resolve_policy(), resolve_ttl_bounds(), normalize_location()

### Community 95 - "http-handler.js"
Cohesion: 0.08
Nodes (23): getRemoteClustersMeta(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, fs, path, stageEventDocument(), state, { AGENT_CLI, AGENT_MODEL, DEFAULT_WORK_DIR, PORT, BRAIN_HTTP_URL, EVENT_ID }, { claudeMergeGuard } (+15 more)

### Community 97 - "ArgoCDRestClient"
Cohesion: 0.14
Nodes (8): ArgoCDAuthError, ArgoCDClientError, ArgoCDResourceVersionExpiredError, ArgoCDRestClient, _run(), ArgoCDStreamLimitError, _check_status_guards(), _parse_stream_line()

### Community 98 - "types.py"
Cohesion: 0.09
Nodes (14): handler(), main(), setup_subreaper(), derive_llm_priority(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), parse_timeout_env() (+6 more)

### Community 100 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (26): EMPTY, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT, CRED_EXTS (+18 more)

### Community 101 - "graphSync.ts"
Cohesion: 0.12
Nodes (22): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+14 more)

### Community 102 - "formatter.py"
Cohesion: 0.10
Nodes (13): build_event_report_md(), build_home_tab_view(), create_feedback_block(), _escape_slack_mrkdwn(), _extract_event_jira_fields(), _replace(), _format_attachments_summary(), _format_jira_ref() (+5 more)

### Community 104 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 105 - "approval_blocks.py"
Cohesion: 0.18
Nodes (15): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+7 more)

### Community 106 - "JiraIncidentAdapter"
Cohesion: 0.10
Nodes (5): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter, _lru_get(), _lru_set()

### Community 107 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 111 - "claude-guard.js"
Cohesion: 0.13
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 112 - "json"
Cohesion: 0.15
Nodes (7): collect_redis_health(), build_worker_status_payload(), _is_finite_num(), parse_worker_status(), sanitize_error_name(), publish_worker_status(), WorkerStatusReporter

### Community 113 - "jenkins_observer.py"
Cohesion: 0.13
Nodes (9): _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail(), _strip_newlines(), _validate_analysis() (+1 more)

### Community 114 - "dispatch.py"
Cohesion: 0.12
Nodes (7): _build_prompt(), _check_security(), __getattr__(), is_positive_finite_timeout(), safe_execution(), wrapper(), SecurityError

### Community 115 - "cli-setup.js"
Cohesion: 0.13
Nodes (19): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+11 more)

### Community 116 - "format_event_summary"
Cohesion: 0.12
Nodes (9): _context_line(), format_event_summary(), format_plan_block(), format_task_card(), format_tool_result_blocks(), format_turn(), _md_to_mrkdwn(), _section() (+1 more)

### Community 117 - "math"
Cohesion: 0.17
Nodes (9): make_token_flusher(), _flush_tokens(), run_loop(), touch_health(), _loop(), main(), _parse_interval(), touch_health() (+1 more)

### Community 118 - "build"
Cohesion: 0.13
Nodes (3): build(), ArchiveReportWriter, SchemaGuard

### Community 119 - "vcs-mcp.js"
Cohesion: 0.10
Nodes (8): gh, GH_PR, gl, GL_MR, HANDLERS, { isPlainObj, hasOwn, redactTokens }, readline, TOOLS

### Community 120 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 121 - "jenkins.py"
Cohesion: 0.12
Nodes (6): _annotation_replace(), BuildDetails, JenkinsPlatformPort, JobRunState, _strip_pipeline_annotations(), ViewScanResult

### Community 122 - "handlers_cross_event.py"
Cohesion: 0.16
Nodes (10): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), can_cross_event_mutate(), _check_cross_event(), _clean_part(), _event_source() (+2 more)

### Community 123 - "utils/__init__.py"
Cohesion: 0.16
Nodes (9): _resolve_maintainer_enum(), get_github_auth(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails() (+1 more)

### Community 124 - "slack_approvals.py"
Cohesion: 0.22
Nodes (10): extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error(), split_approval_value(), register_approval_handlers() (+2 more)

### Community 125 - "schema.py"
Cohesion: 0.12
Nodes (4): apply_schema_v2(), apply_schema_v3(), apply_schema_v4(), _quote_ident()

### Community 126 - ".transition_escalation_to_suppression"
Cohesion: 0.14
Nodes (4): _incident_suppression_binding_key(), _incident_suppression_key(), _resolve_suppression_ttl(), _valid_suppression_target()

### Community 127 - "ActiveStreamsContext.tsx"
Cohesion: 0.19
Nodes (14): ActiveStreamsProvider(), ActiveStreamsContext, ActiveStreamsState, DEFAULT_ACTIVE_STREAMS, useWSReconnect(), useQueueInvalidation(), ActiveStream, applyProgress() (+6 more)

### Community 128 - "catalog-skills.js"
Cohesion: 0.15
Nodes (14): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+6 more)

### Community 129 - "argocd_client.py"
Cohesion: 0.13
Nodes (6): ArgoCDErrorReason, _canonical_endpoint(), _decode_b64url_json_dict(), is_jwt_token(), _resolve_and_pin_url(), is_blocked_ip()

### Community 131 - "._authorize_plan_decision"
Cohesion: 0.16
Nodes (6): _process_decision(), _PlanDecision, handle_approve(), handle_approve_sha(), handle_reject(), _mask_email()

### Community 132 - "orbitalPhysics.ts"
Cohesion: 0.18
Nodes (17): CommunitySeed, computeCommunityMotion(), computeNodeHome(), finiteOr(), getWorldRestPositions(), hashPhase(), isBeltCommunity(), isSimulatedNode() (+9 more)

### Community 133 - "compress_contents"
Cohesion: 0.14
Nodes (9): compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), format_prune_notice(), _is_event_state_msg(), _part_char_size(), prune_notice_count() (+1 more)

### Community 134 - "jarvis_ack.py"
Cohesion: 0.14
Nodes (8): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake(), is_turn_jarvis_ack_or_wake(), is_turn_stabilization_wake(), _turn_field()

### Community 135 - "d8_task_token.py"
Cohesion: 0.16
Nodes (9): _is_external_d8_request(), _renew_if_valid_path(), resolve_d8_optional_caller(), _build_principal(), extract_task_token(), record_task_token_missing(), reset_task_token_missing_counts(), resolve_task_caller() (+1 more)

### Community 137 - "graph/types.ts"
Cohesion: 0.21
Nodes (13): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+5 more)

### Community 138 - "jenkins-mcp.js"
Cohesion: 0.24
Nodes (16): fetchBuildParameters(), handleLine(), handleToolCall(), https, httpsGetJson(), JENKINS_URL, jenkinsGetBuildStatus(), jenkinsGetRecentBuilds() (+8 more)

### Community 139 - "archive_raw_sha1.py"
Cohesion: 0.20
Nodes (6): canonical_digest(), stored_copy_matches(), _accepts_param(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1()

### Community 140 - "._cleanup_stale_events"
Cohesion: 0.12
Nodes (3): _has_non_user_turns(), _is_seed_turn(), find_unreturned_routed_agents()

### Community 142 - "llm/__init__.py"
Cohesion: 0.14
Nodes (6): get_cache_control_controller(), create_adapter(), get_cache_control_controller(), get_quota_tracker(), reset_quota_registry(), LLMPort

### Community 143 - "._register_handlers"
Cohesion: 0.18
Nodes (8): admit_slack_user(), _safe_stash(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), on_dm_message(), get_all_team_slack_channels()

### Community 144 - "useArgoCDInstances.ts"
Cohesion: 0.21
Nodes (15): createArgoCDInstance(), deleteArgoCDInstance(), fetchArgoCDInstances(), testArgoCDInstance(), updateArgoCDInstance(), ArgoCDInstance, ArgoCDInstanceCreateInput, ArgoCDInstanceUpdateInput (+7 more)

### Community 145 - "WorkspaceScopeContext.tsx"
Cohesion: 0.27
Nodes (15): ScheduleItem, setScopeHeaderGetter(), WorkspaceScope, DEFAULT_SCOPE_CONTEXT, WorkspaceScopeContext, WorkspaceScopeContextValue, WorkspaceScopeProvider(), buildScopeSelection() (+7 more)

### Community 148 - "build_onboarding_cta_blocks"
Cohesion: 0.22
Nodes (5): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 149 - "argocd.py"
Cohesion: 0.15
Nodes (7): _extract_app_source(), _load_name_mapping(), build_app_key(), build_service_key(), validate_argocd_segment(), _parse_namespace_filter(), _sanitize_remote_str()

### Community 151 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 152 - "IncidentAdapterPort"
Cohesion: 0.13
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 155 - "useTimeKeeper.ts"
Cohesion: 0.19
Nodes (14): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, toggleSchedule(), updateSchedule(), QUERY_KEY (+6 more)

### Community 157 - "adf_to_markdown"
Cohesion: 0.25
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 158 - "_report_filters"
Cohesion: 0.19
Nodes (6): list_reports(), _report_filters(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa()

### Community 159 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 161 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 163 - "get_current_shift"
Cohesion: 0.15
Nodes (3): get_current_shift(), get_shift_detail(), list_shifts()

### Community 169 - "fermatLayout.ts"
Cohesion: 0.27
Nodes (11): computeFermatLayout(), DUST_BELT_OUTER_R, hashUnitSigned(), layoutNebulae(), layoutOrbit(), MAX_ORBIT_DISCS, ORBIT_EVEN_TIER_R, ORBIT_ODD_TIER_R (+3 more)

### Community 170 - "blackboard-mcp.js"
Cohesion: 0.25
Nodes (8): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS

### Community 171 - "kubearchive-mcp.js"
Cohesion: 0.22
Nodes (7): enc(), handleToolCall(), https, httpsGet(), readline, rl, TOOLS

### Community 172 - "team-chat-mcp.js"
Cohesion: 0.27
Nodes (9): ALL_TOOLS, getTools(), handleToolCall(), http, httpGet(), httpPost(), readline, rl (+1 more)

### Community 173 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 175 - "list_agents"
Cohesion: 0.18
Nodes (5): api_info(), health_check(), list_agents(), skills_version(), spa_fallback()

### Community 178 - "communityHulls.ts"
Cohesion: 0.22
Nodes (8): createCachedBucketHullComputer(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), NebulaParticle, nebulaParticleCache, CommunityHull, Point2D

### Community 179 - "state.js"
Cohesion: 0.22
Nodes (8): redactDiagnosticText(), { AGENT_ROLE }, _blackboardTurns, _inboundMessages, { redactDiagnosticText }, sanitizePoisonReason(), _taskTokens, _teammateMessages

### Community 180 - "journal-mcp.js"
Cohesion: 0.22
Nodes (6): handleToolCall(), http, httpGet(), readline, rl, TOOLS

### Community 181 - "brain_signal_hooks.py"
Cohesion: 0.27
Nodes (3): install(), _make_hook(), restore()

### Community 186 - "approval_binding_blocks.py"
Cohesion: 0.42
Nodes (6): _bound_context(), build_binding_context_blocks(), build_frozen_binding_context_blocks(), _esc(), _safe_url(), _target_link()

### Community 187 - "parseReport.ts"
Cohesion: 0.24
Nodes (9): JournalEntry, KNOWN_SECTIONS, ParsedReport, ParsedSection, ParsedTurn, parseJournal(), parseReportMarkdown(), parseTurns() (+1 more)

### Community 188 - "process-group.js"
Cohesion: 0.44
Nodes (8): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn()

### Community 194 - "build_gate_context"
Cohesion: 0.22
Nodes (4): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index()

### Community 196 - "overlayStack.ts"
Cohesion: 0.31
Nodes (5): handleKeyDown(), OverlayEntry, pushOverlayEscape(), stack, useDismissOnOutsideOrEscape()

### Community 198 - "._format_merge_evidence"
Cohesion: 0.36
Nodes (4): _is_container_terminated(), _is_fence_close(), _match_fence_open(), _prefix_tokens()

### Community 199 - "list_failed_stages"
Cohesion: 0.25
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 204 - "followup_context.py"
Cohesion: 0.48
Nodes (3): _age_str(), build_followup_context(), build_followup_turns()

### Community 205 - "useWebGLRecovery.ts"
Cohesion: 0.38
Nodes (6): probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS, STABLE_RESET_MS, useWebGLRecovery()

### Community 206 - "clipboard.ts"
Cohesion: 0.43
Nodes (6): ANSI_SEQUENCES, CLIPBOARD_UNSAFE_CHARS, copyLogLines(), sanitizeClipboardLog(), sanitizeClipboardText(), stripAnsiSequences()

### Community 211 - "stripAnsi.ts"
Cohesion: 0.40
Nodes (4): annotationReplacer(), PIPELINE_ANNOTATION_RE, REDACTION_TRIGGER_KEYWORDS, stripJenkinsNoise()

### Community 228 - "safeOpen.ts"
Cohesion: 0.83
Nodes (3): parseHttpUrl(), safeHttpUrl(), safeOpen()

## Knowledge Gaps
- **85 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `is_tenancy_enforced`, `queue.py`, `ConversationTurn`, `Brain`, `argocd_instances.py`, `GitLabPlatform`, `os`, `auth.py`, `blackboard.py`, `EventRepository`, `nightwatcher.py`, `argocd.py`, `brain.py`, `._validate_gitlab_ids`, `main.py`, `SlackChannel`, `typing`, `sanitize_untrusted_line`, `_report_filters`, `EventDocument`, `get_current_shift`, `infer_tenant_stamp`, `archive_item.py`, `time`, `flow_collector.py`, `DashboardWSAdapter`, `headhunter.py`, `jira.py`, `chat.py`, `headhunter_github.py`, `archive_models.py`, `Any`, `KargoObserver`, `BrainSkillLoader`, `slack.py`, `ZsetKeysetCursor`, `LiveAPIAdapter`, `HeadhunterJira`, `update_notebook_note`, `ScheduleRepository`, `observations_mgmt.py`, `archive_cold_tier.py`, `._restage_pending_signal`, `._stage_pending_signal`, `observations_reporter.py`, `TopologyRepository`, `live_api_adapter.py`, `._count_pending`, `routes/timekeeper.py`, `.is_github_pr_feedback_seen`, `delete_notebook_note`, `.cleanup_stale_services`, `._commit_pending_signal`, `._drain_pending`, `.drain_notes`, `.poll_and_process`, `.get_edge_metadata`, `PulseBatch`, `jenkins_observer.py`, `build`, `.transition_escalation_to_suppression`?**
  _High betweenness centrality (0.138) - this node is a cross-community bridge._
- **Are the 107 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 107 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.00973569755771161 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `PrincipalContext`, `ConversationTurn`, `._cleanup_stale_events`, `auth.py`, `.start_event_loop`, `blackboard.py`, `JarvisPeerPort`, `._run_agent_task`, `brain.py`, `AgentSessionStore`, `main.py`, `SlackChannel`, `._extract_context_flags`, `EventDocument`, `._process_with_llm`, `infer_tenant_stamp`, `IdleTimeoutManager`, `flow_collector.py`, `DashboardWSAdapter`, `KnowledgeGraphStore`, `chat.py`, `._resolve_llm_params`, `Any`, `BrainSkillLoader`, `slack.py`, `._format_merge_evidence`, `._detect_repetition_collapse`, `jenkins_retrigger_cooldown_key`, `PulseBatch`, `ReflexSearcher`, `dispatch.py`?**
  _High betweenness centrality (0.053) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `is_tenancy_enforced` be split into smaller, more focused modules?**
  _Cohesion score 0.02712336396546923 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `._authorize_plan_decision`, `GitHubPlatform`, `queue.py`, `Brain`, `GitLabPlatform`, `._cleanup_stale_events`, `auth.py`, `os`, `blackboard.py`, `EventRepository`, `._run_agent_task`, `brain.py`, `SlackChannel`, `typing`, `EventDocument`, `._process_with_llm`, `infer_tenant_stamp`, `DashboardWSAdapter`, `chat.py`, `headhunter_github.py`, `slack.py`, `BrainLifecyclePort`, `LiveAPIAdapter`, `handlers_state.py`, `followup_context.py`, `context_parts.py`, `live_api_adapter.py`, `Aligner`, `formatter.py`, `approval_blocks.py`, `handlers_cross_event.py`?**
  _High betweenness centrality (0.048) - this node is a cross-community bridge._