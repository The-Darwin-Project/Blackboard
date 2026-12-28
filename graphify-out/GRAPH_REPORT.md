# Graph Report - Blackboard  (2026-12-28)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7746 nodes · 20104 edges · 251 communities (145 shown, 106 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 1783 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `4c6190db`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- Brain
- queue.py
- tenant_http_helpers.py
- typing
- time
- PrincipalContext
- client.ts
- IAMError
- blackboard.py
- iam/models.py
- slack.py
- Archivist
- is_tenancy_enforced
- brain.py
- EventRepository
- credentials.js
- Headhunter
- api/types.ts
- DashboardWSAdapter
- AssistanceRequestRecord
- archive_models.py
- GitLabPlatform
- tool_gates.py
- EventDocument
- SlackChannel
- IAMNotFoundError
- os
- ._process_with_llm
- GeminiAdapter
- main.py
- hooks/index.ts
- cli-executor.js
- ws-client.js
- jenkins-mcp.js
- App.tsx
- types.py
- slack_iam_blocks.py
- TokenMeter
- formatter.py
- iam.ts
- handlers_integration.py
- _BrainToolContext
- dispatch.py
- sanitize_untrusted_line
- reports.py
- KargoObserver
- AgentRegistry
- normalize_email
- BrainSkillLoader
- ClaudeAdapter
- IAMRepositoryPort
- context_parts.py
- observations_mgmt.py
- ZsetKeysetCursor
- runtime.py
- storage-recycler.js
- archive_repo_memory.py
- ConversationTurn
- OpsStateContext.tsx
- agent_ws_handler.py
- Aligner
- build
- handlers_lookup.py
- GitHubPlatform
- VcsPlatformPort
- _run
- handlers_dispatch.py
- live_api_adapter.py
- ArchiveTenantFilter
- graphMerge.ts
- slack_onboarding.py
- agents/__init__.py
- _handle_wake_register
- LiveAPIAdapter
- ToolContext
- KubernetesSpawnHealthAdapter
- ArchiveDatabasePool
- lifespan
- TaskTokenRedisAdapter
- VcsContext
- useCortexData.ts
- planState.ts
- ._poll_pr_feedback
- EphemeralProvisioner
- BoolOutcome
- graphSync.ts
- .poll_work_items
- cache_control.py
- KnowledgeGraphStore
- ArgoCDObserver
- fileAttachments.ts
- .start_event_loop
- JenkinsObserver
- .create_platform_event
- llm_error_classifier.py
- ._register_handlers
- BrainLifecyclePort
- QuotaTracker
- jira.py
- nightwatcher_tools.py
- ._poll_issues
- TopologyRepository
- build_upsert_args
- JenkinsAdapter
- NightwatcherObserver
- ReconcileScheduler
- EventArchiveRepository
- claude-guard.js
- cli-setup.js
- ReflexSearcher
- slack_approvals.py
- AsyncGitHubClient
- GitHubAppAuth
- PulseBatch
- state.js
- topology_assembler.py
- AgentSessionStore
- handlers_state.py
- start_headhunter_task
- HeadhunterCircuitBreaker
- FairQueue
- reconcile.py
- HeadhunterJira
- nightwatcher.py
- orbitalPhysics.ts
- catalog-skills.js
- JiraIncidentAdapter
- IAMForbiddenError
- schema.py
- ObservationRepository
- graph/types.ts
- JenkinsPlatformPort
- graph_recall.py
- observations_reporter.py
- OIDCKeyAdapter
- maintainers.py
- ArchiveAlertEvaluator
- MultiInstallationManager
- ._process_candidates
- ._authorize_plan_decision
- generate_map.py
- ._connect
- handlers_planning.py
- IncidentAdapterPort
- ScheduleRepository
- FilterRule
- ._extract_context_flags
- entity_extractor.py
- evaluate_gates
- build_onboarding_cta_blocks
- ._run_report_cart
- IdleTimeoutManager
- HourlyTokenRetryBuffer
- usage-tracker.js
- RegNonceSecretPort
- adf_to_markdown
- has_unevaluated_close_blocker
- bootstrap.py
- FlowCollector
- fermatLayout.ts
- K8sNonceSecretAdapter
- ._shed_context_for_quota
- llm_stats
- resolve_slack_principal
- ._run_analysis_loop
- GitLabTokenAuth
- useTopology.ts
- communityHulls.ts
- SecurityError
- routes/kargo.py
- PgEventArchiveRepository
- parseReport.ts
- .has_reeval_signal
- BrainIntrospectionPort
- Trigger
- ArchiveReportWriter
- knowledge_graph.py
- ._poll_resource
- subreaper.py
- ._detect_repetition_collapse
- _NoAliasSafeLoader
- update_notebook_note
- PgReportArchiveRepository
- jira_context.py
- useWebGLRecovery.ts
- clipboard.ts
- io
- _compute_processed_up_to
- build_gate_context
- TimeKeeperObserver
- OIDCKeyPrewarmMiddleware
- stripAnsi.ts
- dex_proxy
- lensAnimator.ts
- archive_schema.py
- useChat.ts
- starterChips.ts
- _has_non_user_turns
- _patch_enum_fields
- archive_tenant_sql.py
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

## Communities (251 total, 106 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (6): delete_notebook_note(), get_shift_detail(), list_shifts(), get_topology(), BlackboardState, calculate_health_from_argocd()

### Community 1 - "Brain"
Cohesion: 0.02
Nodes (10): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _sanitize_error_text(), DispatchMeta (+2 more)

### Community 2 - "queue.py"
Cohesion: 0.02
Nodes (90): resolve_lesson_source_team_id(), can_approve_event(), can_override_domain(), can_rename_event(), _normalize_email(), get_archivist(), get_brain(), _acquire_hh_poll_lock() (+82 more)

### Community 3 - "tenant_http_helpers.py"
Cohesion: 0.03
Nodes (56): require_authenticated_if_enabled(), get_blackboard(), get_kg_store(), get_pulse_tracker(), is_verified_global_task_token_for_event(), task_token_allows_private_event(), scrub_kg_graph_for_tenant(), dismiss_proposals() (+48 more)

### Community 4 - "typing"
Cohesion: 0.03
Nodes (25): sanitize_redis_port(), Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, stored_copy_matches(), FailureLedger, is_oom() (+17 more)

### Community 5 - "time"
Cohesion: 0.03
Nodes (33): _annotation_replace(), _strip_pipeline_annotations(), _secret_name(), loads_dict(), _clamp_confidence(), _parse_job_metadata(), _prepare_console_tail(), _redact_build_parameters() (+25 more)

### Community 6 - "PrincipalContext"
Cohesion: 0.04
Nodes (53): _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_auth_enabled(), is_valid_bff_token(), require_auth(), require_obs_admin() (+45 more)

### Community 7 - "client.ts"
Cohesion: 0.03
Nodes (119): applyLessons(), approveEvent(), bulkDeleteObservations(), closeEvent(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge() (+111 more)

### Community 8 - "IAMError"
Cohesion: 0.04
Nodes (49): require_iam_enabled(), IAMError, IAMInternalError, IdpManagedError, get_iam_cache(), get_iam_notifier(), create_binding(), delete_binding() (+41 more)

### Community 9 - "blackboard.py"
Cohesion: 0.03
Nodes (44): resolve_approval_identity(), AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ArchitectureEvent, ChatRequest, ChatResponse (+36 more)

### Community 10 - "iam/models.py"
Cohesion: 0.05
Nodes (53): on_iam_healthy(), _health_supervisor_loop(), init_iam_lifespan(), DuplicatePendingRequestError, IAMDatabaseUnavailableError, TeamMembershipClaim, IAMDatabasePool, _init_conn() (+45 more)

### Community 11 - "slack.py"
Cohesion: 0.04
Nodes (41): generate_event_title(), get_adapter(), _get_semaphore(), spawn_event_namer_task(), can_append_message(), prompt_display_name(), resolve_chat_stamp(), EventEvidence (+33 more)

### Community 12 - "Archivist"
Cohesion: 0.03
Nodes (5): Archivist, _sanitize_lesson_text(), _decode_cursor(), _encode_cursor(), VectorStore

### Community 13 - "is_tenancy_enforced"
Cohesion: 0.04
Nodes (40): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), _filter_journal_entries_for_caller(), _degraded_allowed(), resolve_slack_followup_stamp() (+32 more)

### Community 14 - "brain.py"
Cohesion: 0.04
Nodes (48): _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _cancel_reflex_searcher() (+40 more)

### Community 16 - "credentials.js"
Cohesion: 0.05
Nodes (81): removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), writeAgyMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto (+73 more)

### Community 17 - "Headhunter"
Cohesion: 0.05
Nodes (12): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+4 more)

### Community 18 - "api/types.ts"
Cohesion: 0.03
Nodes (83): DEFAULT_LOGIN_DISCLAIMER, fetchMyPendingRequests(), patchMyPreferences(), submitOnboarding(), AdminSource, Agent, AlignerPendingItem, AppNode (+75 more)

### Community 19 - "DashboardWSAdapter"
Cohesion: 0.05
Nodes (12): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), _strip_expired_roles(), WSClientSession (+4 more)

### Community 20 - "AssistanceRequestRecord"
Cohesion: 0.06
Nodes (19): MemoryOnboardingMixin, IAMValidationError, DecisionOutcome, normalize_vcs_username(), OnboardingInput, OnboardingResult, PreferencesInput, validate_display_name() (+11 more)

### Community 21 - "archive_models.py"
Cohesion: 0.05
Nodes (25): bulk_read_scope(), NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), clear_deep(), reschedule_or_dead() (+17 more)

### Community 22 - "GitLabPlatform"
Cohesion: 0.05
Nodes (5): GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 23 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 24 - "EventDocument"
Cohesion: 0.04
Nodes (4): EventDocument, ScheduleCreateRequest, _serialize_evidence(), sweep_dangling_approvals()

### Community 25 - "SlackChannel"
Cohesion: 0.05
Nodes (3): get_agent_notification_text(), get_turn_attachment_color(), SlackChannel

### Community 26 - "IAMNotFoundError"
Cohesion: 0.07
Nodes (11): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, IAMNotFoundError, ResourceAlreadyBoundError, IamAuditRecord (+3 more)

### Community 27 - "os"
Cohesion: 0.05
Nodes (17): PlatformBreakerStatus, PlatformQueueItem, _safe_int(), _env_flag(), get_current_shift(), resolve_dsn(), get_installation_manager(), is_shared_installation_manager() (+9 more)

### Community 28 - "._process_with_llm"
Cohesion: 0.04
Nodes (13): _batch_is_terminal_for_flush(), _BatchContext, _is_close_phase_fc(), _retry_backoff_delay(), _wait_for_user_admissible(), can_transition_to_close(), build_global_core_si(), canonical_wire_tools() (+5 more)

### Community 29 - "GeminiAdapter"
Cohesion: 0.06
Nodes (18): build_extra_body(), is_unsupported_cache_control_error(), _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes() (+10 more)

### Community 30 - "main.py"
Cohesion: 0.04
Nodes (30): set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner(), get_architect(), get_archive_pool(), get_argocd_observer() (+22 more)

### Community 31 - "hooks/index.ts"
Cohesion: 0.09
Nodes (49): createSchedule(), getEventObservations(), getEvents(), getFlowHistory(), getFlowMetrics(), getGlobalObservations(), getGraphData(), getIncidents() (+41 more)

### Community 32 - "cli-executor.js"
Cohesion: 0.07
Nodes (52): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+44 more)

### Community 33 - "ws-client.js"
Cohesion: 0.06
Nodes (50): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+42 more)

### Community 34 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 35 - "App.tsx"
Cohesion: 0.06
Nodes (34): getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AuthConfig, App(), AuthCallbackHandler() (+26 more)

### Community 36 - "types.py"
Cohesion: 0.07
Nodes (23): _parse_priority_aging_sec(), QuotaExhaustedError, RequestExceedsBurstError, _stale_reservation_ttl_s(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), is_positive_finite_timeout() (+15 more)

### Community 37 - "slack_iam_blocks.py"
Cohesion: 0.07
Nodes (11): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note() (+3 more)

### Community 38 - "TokenMeter"
Cohesion: 0.05
Nodes (9): BoundedTeamCounter, normalize_model_id(), normalize_team_id(), _zero_bucket(), BoundedModelCounter, record_and_log_token_usage(), _sanitize_log_field(), TokenMeter (+1 more)

### Community 39 - "formatter.py"
Cohesion: 0.06
Nodes (26): build_approval_blocks(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), build_access_denied_home_view(), build_home_tab_view() (+18 more)

### Community 40 - "iam.ts"
Cohesion: 0.06
Nodes (49): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+41 more)

### Community 41 - "handlers_integration.py"
Cohesion: 0.07
Nodes (24): _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller(), _is_positive_int() (+16 more)

### Community 43 - "dispatch.py"
Cohesion: 0.08
Nodes (21): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), get_quota_registry(), is_enmaas_enabled() (+13 more)

### Community 44 - "sanitize_untrusted_line"
Cohesion: 0.08
Nodes (22): _clean_lines(), format_event_state_tail(), _add_fail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block() (+14 more)

### Community 45 - "reports.py"
Cohesion: 0.06
Nodes (10): extract_requested_scope(), get_report(), list_reports(), _report_filters(), _report_predicate(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports() (+2 more)

### Community 46 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 47 - "AgentRegistry"
Cohesion: 0.09
Nodes (5): AgentConnection, AgentRegistry, _build_prompt(), dispatch_to_agent(), send_cancel()

### Community 48 - "normalize_email"
Cohesion: 0.08
Nodes (12): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache (+4 more)

### Community 50 - "ClaudeAdapter"
Cohesion: 0.07
Nodes (9): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMPort, LLMResponse (+1 more)

### Community 51 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (4): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, TeamRecord

### Community 52 - "context_parts.py"
Cohesion: 0.08
Nodes (20): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), extract_model_parts() (+12 more)

### Community 53 - "observations_mgmt.py"
Cohesion: 0.06
Nodes (13): get_report_client(), render_pdf(), build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation() (+5 more)

### Community 54 - "ZsetKeysetCursor"
Cohesion: 0.07
Nodes (10): memory_ratio(), MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), safe_doc_version(), ZsetKeysetCursor, _missing() (+2 more)

### Community 55 - "runtime.py"
Cohesion: 0.09
Nodes (20): is_effective_iam_active(), invalidate_binding_cache(), shutdown_iam_lifespan(), _stop_step(), get_iam_pool(), get_iam_reconnect_task(), get_ocp_group_gate(), get_task_token_port() (+12 more)

### Community 56 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 57 - "archive_repo_memory.py"
Cohesion: 0.09
Nodes (10): keyset_rows(), OutageSwitch, InMemoryEventArchiveRepository, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key(), sanitize_archive_payload() (+2 more)

### Community 58 - "ConversationTurn"
Cohesion: 0.14
Nodes (27): emit_tool_result(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _emit_undelivered_tool_result(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue() (+19 more)

### Community 59 - "OpsStateContext.tsx"
Cohesion: 0.09
Nodes (32): getActiveEvents(), getAgents(), AgentRegistryEntry, ApprovalErrorKind, EventEvidence, KargoStageStatus, ActiveStreamsProvider(), ActiveStreamsContext (+24 more)

### Community 60 - "agent_ws_handler.py"
Cohesion: 0.12
Nodes (13): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _heartbeat() (+5 more)

### Community 62 - "build"
Cohesion: 0.08
Nodes (13): get_token_meter(), make_token_flusher(), _flush_tokens(), run_loop(), touch_health(), build(), _loop(), main() (+5 more)

### Community 63 - "handlers_lookup.py"
Cohesion: 0.09
Nodes (15): _safe_int(), _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), _format_bounded_journal(), handle_lookup_journal(), _safe_seconds() (+7 more)

### Community 65 - "VcsPlatformPort"
Cohesion: 0.07
Nodes (3): PlatformSnapshot, VcsWorkItem, VcsPlatformPort

### Community 67 - "handlers_dispatch.py"
Cohesion: 0.09
Nodes (12): _consecutive_tpm_defers(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_select_agent(), _max_tpm_reserve_defers(), _resolve_escalation_scope() (+4 more)

### Community 68 - "live_api_adapter.py"
Cohesion: 0.09
Nodes (10): _build_skill_refs(), _find_wait_turn(), _format_event_summary_prefix(), _is_event_closed_or_missing(), _is_jarvis_visible(), _is_numeric_timestamp(), _normalize_status(), _resolve_user_wait_state() (+2 more)

### Community 69 - "ArchiveTenantFilter"
Cohesion: 0.08
Nodes (7): ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email(), tenant_sql_args(), EscalationRepository

### Community 70 - "graphMerge.ts"
Cohesion: 0.09
Nodes (23): ActiveEvent, CognitiveTopologyResponse, TopologyCommunity, buildMergedGraphData(), computeActiveEventRadius(), CortexView, EXEC_TYPES, formatCommunityLabel() (+15 more)

### Community 71 - "slack_onboarding.py"
Cohesion: 0.12
Nodes (16): parse_onboarding_view_state(), _handle_action(), register_onboarding_handlers(), _handle_open(), _handle_view(), _resolve_and_submit(), derive_slack_hmac_key(), sign_card_token() (+8 more)

### Community 72 - "agents/__init__.py"
Cohesion: 0.09
Nodes (5): Architect, AgentClient, Developer, __getattr__(), SysAdmin

### Community 73 - "_handle_wake_register"
Cohesion: 0.08
Nodes (8): _handle_wake_register(), consume_wake_task(), _dispatch_timeout_s(), TaskBridge, event_session_tenant_kwargs(), set_registry_and_bridge(), TaskTokenClaims, get_task_token_mode()

### Community 75 - "ToolContext"
Cohesion: 0.10
Nodes (7): handle_report_incident(), _alert_wrapper_retrigger(), handle_classify_event(), handle_defer_event(), handle_hold_watch(), handle_wait_for_jarvis(), ToolContext

### Community 76 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.09
Nodes (4): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult

### Community 77 - "ArchiveDatabasePool"
Cohesion: 0.09
Nodes (6): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 78 - "lifespan"
Cohesion: 0.07
Nodes (3): lifespan(), close_redis(), close_installation_manager()

### Community 79 - "TaskTokenRedisAdapter"
Cohesion: 0.13
Nodes (7): _decode(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 80 - "VcsContext"
Cohesion: 0.10
Nodes (3): _get_canonical_or_alias(), VcsContext, _validate_plan_yaml()

### Community 81 - "useCortexData.ts"
Cohesion: 0.11
Nodes (27): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getRecentPulses(), EventSource, CognitiveGraphResponse, CortexHeartbeatMessage, CortexShadowMessage (+19 more)

### Community 82 - "planState.ts"
Cohesion: 0.11
Nodes (25): ConversationTurn, DiffFile, DiffHunk, DiffLine, isFileHeaderAt(), parseUnifiedDiff(), DeferCountdownState, useDeferCountdown() (+17 more)

### Community 83 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 86 - "graphSync.ts"
Cohesion: 0.12
Nodes (22): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+14 more)

### Community 88 - "cache_control.py"
Cohesion: 0.14
Nodes (8): CacheControlController, get_cache_control_controller(), _LatchEntry, _parse_ttl(), resolve_mode(), resolve_policy(), resolve_ttl_bounds(), normalize_location()

### Community 89 - "KnowledgeGraphStore"
Cohesion: 0.17
Nodes (4): _acquire(), _acquire_public_slot(), KnowledgeGraphStore, _with_timeout()

### Community 91 - "fileAttachments.ts"
Cohesion: 0.11
Nodes (25): useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT, CRED_EXTS, encoder (+17 more)

### Community 92 - ".start_event_loop"
Cohesion: 0.09
Nodes (3): get_infra_notify(), set_flow_collector(), StateWatcher

### Community 95 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 96 - "._register_handlers"
Cohesion: 0.12
Nodes (11): admit_slack_user(), _safe_stash(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), on_dm_message(), claim_stash() (+3 more)

### Community 97 - "BrainLifecyclePort"
Cohesion: 0.08
Nodes (3): BrainLifecyclePort, BroadcastPort, JarvisPeerPort

### Community 98 - "QuotaTracker"
Cohesion: 0.10
Nodes (4): get_quota_tracker(), _parse_ceiling_ratio(), QuotaPoolRegistry, QuotaTracker

### Community 99 - "jira.py"
Cohesion: 0.16
Nodes (9): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+1 more)

### Community 100 - "nightwatcher_tools.py"
Cohesion: 0.15
Nodes (13): PulseContext, ShiftIncident, ShiftInvestigation, execute_tool(), _handle_consult_deep_memory(), _handle_dispatch_investigation(), _handle_extend_incident(), _handle_get_event_report() (+5 more)

### Community 103 - "build_upsert_args"
Cohesion: 0.18
Nodes (12): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+4 more)

### Community 105 - "NightwatcherObserver"
Cohesion: 0.13
Nodes (3): ShiftReport, _env_int(), NightwatcherObserver

### Community 106 - "ReconcileScheduler"
Cohesion: 0.11
Nodes (4): ReconcileScheduler, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 107 - "EventArchiveRepository"
Cohesion: 0.09
Nodes (3): CortexRepository, EventArchiveRepository, ReportArchiveRepository

### Community 108 - "claude-guard.js"
Cohesion: 0.14
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 109 - "cli-setup.js"
Cohesion: 0.13
Nodes (20): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+12 more)

### Community 111 - "slack_approvals.py"
Cohesion: 0.20
Nodes (12): build_writein_modal(), verify_writein_metadata(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error() (+4 more)

### Community 112 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 114 - "PulseBatch"
Cohesion: 0.12
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 115 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 116 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 117 - "AgentSessionStore"
Cohesion: 0.16
Nodes (7): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), agent_ws_endpoint(), websocket_endpoint()

### Community 118 - "handlers_state.py"
Cohesion: 0.16
Nodes (9): handle_request_user_approval(), handle_wait_for_user(), _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha(), is_stale_verification_gitlab_mirror(), _is_vcs_backed_event(), resolve_live_head_sha() (+1 more)

### Community 122 - "reconcile.py"
Cohesion: 0.20
Nodes (9): _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main(), _parse_frontmatter() (+1 more)

### Community 126 - "nightwatcher.py"
Cohesion: 0.14
Nodes (6): _sanitize_single_line(), _fallback_platform(), _handle_declare_clusters(), reconcile_cluster_plan(), salvage_cluster_plan(), validate_cluster_plan()

### Community 127 - "orbitalPhysics.ts"
Cohesion: 0.18
Nodes (17): CommunitySeed, computeCommunityMotion(), computeNodeHome(), finiteOr(), getWorldRestPositions(), hashPhase(), isBeltCommunity(), isSimulatedNode() (+9 more)

### Community 128 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 129 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 131 - "IAMForbiddenError"
Cohesion: 0.18
Nodes (6): register_iam_action_handlers(), AdminGuardrailError, IAMForbiddenError, validate_admin_demotion(), decide_join_request_use_case(), resolve_assistance_use_case()

### Community 132 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 134 - "graph/types.ts"
Cohesion: 0.21
Nodes (13): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+5 more)

### Community 135 - "JenkinsPlatformPort"
Cohesion: 0.12
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 137 - "graph_recall.py"
Cohesion: 0.18
Nodes (7): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups()

### Community 138 - "observations_reporter.py"
Cohesion: 0.19
Nodes (8): rollback_raw_genai(), _analyze_series(), _assemble_report(), generate_report(), _render_chart_svg(), _render_chart_with_timeout(), _sample_points(), _summarize()

### Community 141 - "maintainers.py"
Cohesion: 0.20
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 144 - "._process_candidates"
Cohesion: 0.13
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 145 - "._authorize_plan_decision"
Cohesion: 0.21
Nodes (5): _process_decision(), _PlanDecision, handle_approve(), handle_approve_sha(), handle_reject()

### Community 146 - "generate_map.py"
Cohesion: 0.21
Nodes (6): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 148 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 149 - "IncidentAdapterPort"
Cohesion: 0.14
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 152 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 153 - "entity_extractor.py"
Cohesion: 0.26
Nodes (7): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, strip_all_xml_tags()

### Community 155 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 156 - "build_onboarding_cta_blocks"
Cohesion: 0.29
Nodes (5): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 157 - "._run_report_cart"
Cohesion: 0.15
Nodes (5): _count_failed_clusters(), _describe_stream_timeout_failure(), build_extend_tool(), build_report_tool(), build_summary_tool()

### Community 159 - "HourlyTokenRetryBuffer"
Cohesion: 0.17
Nodes (4): HourlyTokenRetryBuffer, _is_valid_token_delta(), persist_hourly_token_usage_to_redis(), _sanitize_hourly_field_part()

### Community 160 - "usage-tracker.js"
Cohesion: 0.26
Nodes (10): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+2 more)

### Community 163 - "adf_to_markdown"
Cohesion: 0.32
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 164 - "has_unevaluated_close_blocker"
Cohesion: 0.20
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 165 - "bootstrap.py"
Cohesion: 0.26
Nodes (5): collect_extra_lookup_groups(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap()

### Community 167 - "fermatLayout.ts"
Cohesion: 0.27
Nodes (11): computeFermatLayout(), DUST_BELT_OUTER_R, hashUnitSigned(), layoutNebulae(), layoutOrbit(), MAX_ORBIT_DISCS, ORBIT_EVEN_TIER_R, ORBIT_ODD_TIER_R (+3 more)

### Community 171 - "llm_stats"
Cohesion: 0.22
Nodes (4): get_cache_control_controller(), llm_stats(), receive_telemetry(), token_rollup()

### Community 172 - "resolve_slack_principal"
Cohesion: 0.22
Nodes (6): get_user_from_slack(), build_onboarding_home_tab_view(), handle_app_home_opened(), _refresh_home(), resolve_slack_principal(), _degraded()

### Community 173 - "._run_analysis_loop"
Cohesion: 0.20
Nodes (4): _append_user_turn(), _finalize_analysis_handover(), _env_float(), get_phase_tools()

### Community 175 - "useTopology.ts"
Cohesion: 0.22
Nodes (7): ApiError, getService(), getTopology(), Service, TopologyResponse, useService(), useTopology()

### Community 176 - "communityHulls.ts"
Cohesion: 0.22
Nodes (8): createCachedBucketHullComputer(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), NebulaParticle, nebulaParticleCache, CommunityHull, Point2D

### Community 177 - "SecurityError"
Cohesion: 0.24
Nodes (4): _check_security(), safe_execution(), wrapper(), SecurityError

### Community 179 - "routes/kargo.py"
Cohesion: 0.24
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 181 - "parseReport.ts"
Cohesion: 0.24
Nodes (9): JournalEntry, KNOWN_SECTIONS, ParsedReport, ParsedSection, ParsedTurn, parseJournal(), parseReportMarkdown(), parseTurns() (+1 more)

### Community 190 - "knowledge_graph.py"
Cohesion: 0.25
Nodes (3): _close_pool(), _resolve_kg_connect_args(), _sanitize()

### Community 192 - "subreaper.py"
Cohesion: 0.38
Nodes (3): handler(), main(), setup_subreaper()

### Community 199 - "useWebGLRecovery.ts"
Cohesion: 0.38
Nodes (6): probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS, STABLE_RESET_MS, useWebGLRecovery()

### Community 200 - "clipboard.ts"
Cohesion: 0.43
Nodes (6): ANSI_SEQUENCES, CLIPBOARD_UNSAFE_CHARS, copyLogLines(), sanitizeClipboardLog(), sanitizeClipboardText(), stripAnsiSequences()

### Community 203 - "_compute_processed_up_to"
Cohesion: 0.33
Nodes (3): _compute_processed_up_to(), _is_participant_turn(), _is_steering_turn()

### Community 209 - "build_gate_context"
Cohesion: 0.33
Nodes (3): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len()

### Community 212 - "stripAnsi.ts"
Cohesion: 0.40
Nodes (4): annotationReplacer(), PIPELINE_ANNOTATION_RE, REDACTION_TRIGGER_KEYWORDS, stripJenkinsNoise()

### Community 216 - "useChat.ts"
Cohesion: 0.60
Nodes (4): createChatEvent(), TurnAttachment, ChatParams, useChat()

## Knowledge Gaps
- **106 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `Brain`, `queue.py`, `tenant_http_helpers.py`, `typing`, `time`, `PrincipalContext`, `blackboard.py`, `observations_reporter.py`, `slack.py`, `is_tenancy_enforced`, `brain.py`, `DashboardWSAdapter`, `archive_models.py`, `ScheduleRepository`, `EventDocument`, `os`, `main.py`, `sanitize_untrusted_line`, `reports.py`, `KargoObserver`, `BrainSkillLoader`, `observations_mgmt.py`, `ZsetKeysetCursor`, `ConversationTurn`, `ArchiveReportWriter`, `agent_ws_handler.py`, `build`, `handlers_lookup.py`, `live_api_adapter.py`, `update_notebook_note`, `LiveAPIAdapter`, `lifespan`, `jira.py`, `nightwatcher_tools.py`, `NightwatcherObserver`, `HeadhunterJira`, `nightwatcher.py`?**
  _High betweenness centrality (0.134) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.007983649485852973 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `IAMForbiddenError`, `PrincipalContext`, `blackboard.py`, `slack.py`, `is_tenancy_enforced`, `brain.py`, `DashboardWSAdapter`, `._extract_context_flags`, `EventDocument`, `._process_with_llm`, `IdleTimeoutManager`, `main.py`, `FlowCollector`, `._shed_context_for_quota`, `sanitize_untrusted_line`, `AgentRegistry`, `BrainSkillLoader`, `._resolve_llm_params`, `ConversationTurn`, `._detect_repetition_collapse`, `agents/__init__.py`, `._escalation_blocked`, `lifespan`, `._sweep_waiting_approval_zombies`, `.start_event_loop`, `.append_and_broadcast`, `.next_turn_number`, `BrainLifecyclePort`, `._get_jira_reporter`, `ReconcileScheduler`, `ReflexSearcher`, `PulseBatch`, `AgentSessionStore`?**
  _High betweenness centrality (0.062) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `Brain` be split into smaller, more focused modules?**
  _Cohesion score 0.022534680810997427 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `Brain`, `queue.py`, `time`, `blackboard.py`, `slack.py`, `is_tenancy_enforced`, `brain.py`, `EventRepository`, `._authorize_plan_decision`, `DashboardWSAdapter`, `handlers_planning.py`, `GitLabPlatform`, `EventDocument`, `SlackChannel`, `os`, `._process_with_llm`, `formatter.py`, `handlers_integration.py`, `context_parts.py`, `Aligner`, `handlers_lookup.py`, `GitHubPlatform`, `handlers_dispatch.py`, `live_api_adapter.py`, `LiveAPIAdapter`, `_compute_processed_up_to`, `ToolContext`, `._poll_pr_feedback`, `_has_non_user_turns`, `.append_and_broadcast`, `BrainLifecyclePort`, `handlers_state.py`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._