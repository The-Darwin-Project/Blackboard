# Graph Report - Blackboard  (2026-12-28)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7802 nodes · 20190 edges · 251 communities (143 shown, 108 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 1783 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `50a9eff2`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- queue.py
- Brain
- typing
- client.ts
- IAMError
- infer_tenant_stamp
- brain.py
- GitHubPlatform
- AgentRegistry
- is_tenancy_enforced
- ConversationTurn
- IAMDatabasePool
- auth.py
- App.tsx
- Headhunter
- EventRepository
- state/ports.py
- api/types.ts
- dependencies.py
- tool_gates.py
- credentials.js
- EventDocument
- formatter.py
- IAMNotFoundError
- archive_models.py
- main.py
- archive_item.py
- dispatch.py
- ._process_with_llm
- cli-executor.js
- Archivist
- iam/models.py
- TokenMeter
- AssistanceRequestRecord
- reports.py
- hooks/index.ts
- .generate
- vcs_approval.py
- VcsPlatformPort
- _run
- ReconcileScheduler
- nightwatcher.py
- PrincipalContext
- archive_pool.py
- KnowledgeGraphStore
- handlers_integration.py
- types.py
- iam.ts
- DashboardWSAdapter
- _BrainToolContext
- runtime.py
- archive_cold_tier.py
- handlers_dispatch.py
- KargoObserver
- archive_sweeper.py
- record_token_usage
- archive_repo_pg.py
- dashboard_ws.py
- math
- storage-recycler.js
- ws-client.js
- .start_event_loop
- LiveAPIAdapter
- BrainSkillLoader
- ClaudeAdapter
- src/models.py
- register_iam_action_handlers
- EphemeralProvisioner
- IAMRepositoryPort
- context_parts.py
- Aligner
- TaskTokenRedisAdapter
- NightwatcherObserver
- handlers_lookup.py
- observations_mgmt.py
- routes/timekeeper.py
- graphMerge.ts
- sanitize_untrusted_line
- attachments.py
- ._fetch_checks_and_legacy_status
- archive_rebuild_cursor.py
- useCortexData.ts
- planState.ts
- TokenUsage
- ._poll_pr_feedback
- normalize_email
- TopologyRepository
- dataclasses
- quota_tracker.py
- graphSync.ts
- ref_react
- ._get
- FlowCollector
- ArgoCDObserver
- fileAttachments.ts
- catalog-skills.js
- JenkinsObserver
- llm_error_classifier.py
- jenkins.py
- PulseBatch
- GitLabPlatform
- SlackAccessGate
- JenkinsAdapter
- KubernetesSpawnHealthAdapter
- list_missions
- binding_resolver.py
- GitHubAppAuth
- reconcile.py
- ._create_system_review_event
- start_headhunter_task
- claude-guard.js
- cli-setup.js
- VectorStore
- ReflexSearcher
- IdleTimeoutManager
- AsyncGitHubClient
- approval_decision.py
- .scroll
- state.js
- process-group.js
- vcs-mcp.js
- topology_assembler.py
- HeadhunterCircuitBreaker
- build_onboarding_cta_blocks
- SlackIamNotifier
- d8_task_token.py
- HeadhunterJira
- slack_iam_actions.py
- WorkspaceScopeContext.tsx
- orbitalPhysics.ts
- JiraIncidentAdapter
- ws_tenancy.py
- JarvisPeerPort
- compress_contents
- jarvis_ack.py
- graph/types.ts
- http-handler.js
- jenkins-mcp.js
- OpsStateContext.tsx
- OIDCKeyAdapter
- .enforce_domain_override
- ArchiveAlertEvaluator
- MultiInstallationManager
- AgentSessionStore
- spawn_event_namer_task
- ._process_candidates
- ScheduleCreateRequest
- RedisClient
- K8sNonceSecretAdapter
- ._github_poll_review_feedback
- .poll_work_items
- _valid_positive_int
- ArchitectureEvent
- CacheControlController
- build_gate_context
- evaluate_gates
- team-chat-mcp.js
- generate_map.py
- JenkinsPlatformPort
- ._connect
- adf_to_markdown
- fermatLayout.ts
- blackboard-mcp.js
- kubearchive-mcp.js
- src/ports.py
- BrainIntrospectionPort
- GitLabTokenAuth
- communityHulls.ts
- ._triage_and_build_evidence
- parseReport.ts
- ._cleanup_stale_events
- .has_reeval_signal
- _get_canonical_or_alias
- ArchiveReportWriter
- ._format_merge_evidence
- ConversationMessage
- TimeKeeperObserver
- subreaper.py
- ._detect_repetition_collapse
- extract_jira_context
- QuotaExhaustedError
- update_notebook_note
- create_schedule
- followup_context.py
- useWebGLRecovery.ts
- clipboard.ts
- io
- _get_static_maintainer_emails
- _append_user_turn
- LLMPort
- stripAnsi.ts
- dex_proxy
- record_and_log_token_usage
- lensAnimator.ts
- list_shifts
- useChat.ts
- starterChips.ts
- _safe_int_env
- _compute_processed_up_to
- _patch_enum_fields
- delete_notebook_note
- get_intermediate_tools
- _PlanDecision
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
- `build_event_header()` --uses--> `Service`  [INFERRED]
  src/agents/llm/prompt.py → src/models.py
- `_build_subject_block()` --uses--> `Service`  [INFERRED]
  src/agents/llm/prompt.py → src/models.py
- `format_service_meta_block()` --uses--> `Service`  [INFERRED]
  src/agents/llm/prompt.py → src/models.py
- `TopologyRepository` --uses--> `Service`  [INFERRED]
  src/state/ports.py → src/models.py
- `DashboardWSAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/dashboard_ws.py → src/state/blackboard.py

## Import Cycles
- None detected.

## Communities (251 total, 108 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (11): AppNode, EventInput, GraphEdge, GraphNode, Service, TicketNode, get_event_report(), get_topology() (+3 more)

### Community 1 - "queue.py"
Cohesion: 0.02
Nodes (85): resolve_lesson_source_team_id(), get_token_meter(), can_override_domain(), get_archivist(), JenkinsPendingItem, PendingAnomaly, _acquire_hh_poll_lock(), _aligner_candidates() (+77 more)

### Community 2 - "Brain"
Cohesion: 0.03
Nodes (11): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _is_participant_turn(), _sanitize_error_text() (+3 more)

### Community 3 - "typing"
Cohesion: 0.04
Nodes (19): _sanitize_lesson_text(), PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot, _safe_int(), _env_flag(), _parse_job_metadata(), create_adapter() (+11 more)

### Community 4 - "client.ts"
Cohesion: 0.03
Nodes (121): ApiError, applyLessons(), approveEvent(), bulkDeleteObservations(), closeEvent(), correctMemory(), createKnowledge(), createLesson() (+113 more)

### Community 5 - "IAMError"
Cohesion: 0.04
Nodes (52): _resolve_and_submit(), require_iam_enabled(), require_platform_admin(), IAMError, IAMInternalError, get_iam_cache(), get_iam_notifier(), create_binding() (+44 more)

### Community 6 - "infer_tenant_stamp"
Cohesion: 0.04
Nodes (42): require_authenticated_if_enabled(), _can_access(), can_view_tenant_item(), _f(), _has_role(), infer_tenant_stamp(), _is_priv_owner(), is_private_casual_general() (+34 more)

### Community 7 - "brain.py"
Cohesion: 0.03
Nodes (55): _batch_is_terminal_for_flush(), _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx() (+47 more)

### Community 8 - "GitHubPlatform"
Cohesion: 0.03
Nodes (5): _get_static_maintainer_emails(), GitHubPlatform, _poll_one(), _poll_one(), BoolOutcome

### Community 9 - "AgentRegistry"
Cohesion: 0.04
Nodes (24): AgentConnection, AgentRegistry, _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal() (+16 more)

### Community 10 - "is_tenancy_enforced"
Cohesion: 0.04
Nodes (22): get_user_from_slack(), extract_tables(), format_event_summary(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel, handle_app_home_opened(), handle_app_mention() (+14 more)

### Community 11 - "ConversationTurn"
Cohesion: 0.06
Nodes (47): emit_tool_result(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _emit_undelivered_tool_result(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent() (+39 more)

### Community 12 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (42): AdminGuardrailError, IAMDatabaseUnavailableError, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins() (+34 more)

### Community 13 - "auth.py"
Cohesion: 0.06
Nodes (40): can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_auth_enabled(), is_valid_bff_token(), _normalize_email() (+32 more)

### Community 14 - "App.tsx"
Cohesion: 0.03
Nodes (31): getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), fetchIamMe(), AuthConfig, App() (+23 more)

### Community 15 - "Headhunter"
Cohesion: 0.05
Nodes (14): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+6 more)

### Community 17 - "state/ports.py"
Cohesion: 0.03
Nodes (8): ScheduledEvent, CortexRepository, EscalationRepository, EventArchiveRepository, MetricsRepository, ObservationRepository, ReportArchiveRepository, ScheduleRepository

### Community 18 - "api/types.ts"
Cohesion: 0.03
Nodes (81): DEFAULT_LOGIN_DISCLAIMER, fetchMyPendingRequests(), patchMyPreferences(), submitOnboarding(), AdminSource, Agent, AlignerPendingItem, AppNode (+73 more)

### Community 19 - "dependencies.py"
Cohesion: 0.04
Nodes (37): get_aligner(), get_architect(), get_argocd_observer(), get_blackboard(), get_brain(), get_developer(), get_kargo_observer(), get_kg_store() (+29 more)

### Community 20 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 21 - "credentials.js"
Cohesion: 0.06
Nodes (69): is429Error(), registerMCPsAndHooks(), resolveCommand(), writeAgyMcpServer(), writeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT() (+61 more)

### Community 22 - "EventDocument"
Cohesion: 0.04
Nodes (11): ApprovalCommitResult, EventDocument, sweep_dangling_approvals(), ItemResult, _raw_exceeds_limit(), _accepts_param(), raw_sha1(), stale_copy_matches() (+3 more)

### Community 23 - "formatter.py"
Cohesion: 0.05
Nodes (40): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+32 more)

### Community 24 - "IAMNotFoundError"
Cohesion: 0.07
Nodes (11): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, IAMNotFoundError, ResourceAlreadyBoundError, IamAuditRecord (+3 more)

### Community 25 - "archive_models.py"
Cohesion: 0.06
Nodes (24): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+16 more)

### Community 26 - "main.py"
Cohesion: 0.04
Nodes (31): set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_archive_pool(), get_flow_collector(), set_agents(), set_archive_pool() (+23 more)

### Community 27 - "archive_item.py"
Cohesion: 0.05
Nodes (9): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient(), ArchiveItemProcessor (+1 more)

### Community 28 - "dispatch.py"
Cohesion: 0.04
Nodes (11): Architect, AgentClient, Developer, _build_prompt(), _check_security(), __getattr__(), is_positive_finite_timeout(), safe_execution() (+3 more)

### Community 29 - "._process_with_llm"
Cohesion: 0.04
Nodes (9): _BatchContext, _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json() (+1 more)

### Community 30 - "cli-executor.js"
Cohesion: 0.06
Nodes (54): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+46 more)

### Community 32 - "iam/models.py"
Cohesion: 0.09
Nodes (23): parse_onboarding_view_state(), register_onboarding_handlers(), _handle_view(), DuplicatePendingRequestError, IAMForbiddenError, IAMValidationError, TeamMembershipClaim, normalize_vcs_username() (+15 more)

### Community 33 - "TokenMeter"
Cohesion: 0.05
Nodes (12): _parse_ttl(), resolve_mode(), resolve_policy(), resolve_ttl_bounds(), BoundedTeamCounter, normalize_location(), normalize_model_id(), normalize_team_id() (+4 more)

### Community 34 - "AssistanceRequestRecord"
Cohesion: 0.06
Nodes (11): MemoryOnboardingMixin, DecisionOutcome, IamNotifierPort, IAMOnboardingPort, AssistanceRequestRecord, GroupSyncSnapshot, JoinRequestRecord, create_assistance_with_notify() (+3 more)

### Community 35 - "reports.py"
Cohesion: 0.05
Nodes (13): extract_requested_scope(), get_report(), list_reports(), _report_filters(), _report_predicate(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports() (+5 more)

### Community 36 - "hooks/index.ts"
Cohesion: 0.09
Nodes (45): getActiveEvents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getEventObservations(), getEvents(), getFlowHistory(), getFlowMetrics() (+37 more)

### Community 37 - ".generate"
Cohesion: 0.07
Nodes (14): build_extra_body(), is_unsupported_cache_control_error(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax() (+6 more)

### Community 38 - "vcs_approval.py"
Cohesion: 0.06
Nodes (18): _extract_bearer_or_ws_token(), OIDCKeyPrewarmMiddleware, get_installation_manager(), is_shared_installation_manager(), reset_installation_manager(), get_gitlab_auth(), normalize_gitlab_host(), resolve_ca_bundle() (+10 more)

### Community 39 - "VcsPlatformPort"
Cohesion: 0.05
Nodes (3): HeadhunterOperationError, VcsWorkItem, VcsPlatformPort

### Community 40 - "_run"
Cohesion: 0.08
Nodes (6): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 41 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 42 - "nightwatcher.py"
Cohesion: 0.07
Nodes (24): PulseContext, ShiftIncident, ShiftInvestigation, _sanitize_single_line(), build_extend_tool(), build_report_tool(), build_summary_tool(), _env_float() (+16 more)

### Community 43 - "PrincipalContext"
Cohesion: 0.08
Nodes (12): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache (+4 more)

### Community 44 - "archive_pool.py"
Cohesion: 0.06
Nodes (13): ArchiveBreaker, in_bulk_read(), is_soft_failure(), cold_tier_ready(), is_archive_unavailable(), is_missing_schema(), is_saturated(), missing_schema_sqlstate() (+5 more)

### Community 45 - "KnowledgeGraphStore"
Cohesion: 0.08
Nodes (14): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire() (+6 more)

### Community 46 - "handlers_integration.py"
Cohesion: 0.07
Nodes (25): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+17 more)

### Community 47 - "types.py"
Cohesion: 0.07
Nodes (23): get_cache_control_controller(), _parse_drain_timeout(), get_cache_control_controller(), reset_quota_registry(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), LLMResponse (+15 more)

### Community 48 - "iam.ts"
Cohesion: 0.07
Nodes (48): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+40 more)

### Community 49 - "DashboardWSAdapter"
Cohesion: 0.11
Nodes (3): DashboardWSAdapter, _is_jwt_expired(), _split_bindings()

### Community 51 - "runtime.py"
Cohesion: 0.08
Nodes (23): is_effective_iam_active(), invalidate_binding_cache(), collect_extra_lookup_groups(), on_iam_healthy(), get_task_token_missing_counts(), _health_supervisor_loop(), init_iam_lifespan(), shutdown_iam_lifespan() (+15 more)

### Community 52 - "archive_cold_tier.py"
Cohesion: 0.08
Nodes (13): bulk_read_scope(), NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), lookup_event(), journal_event_ids() (+5 more)

### Community 53 - "handlers_dispatch.py"
Cohesion: 0.06
Nodes (19): _consecutive_tpm_defers(), _get_event_role_conn(), _max_tpm_reserve_defers(), _resolve_escalation_scope(), _resolve_event_agent_conn(), _resolve_maintainer_enum(), derive_llm_priority(), CIAnalysis (+11 more)

### Community 54 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 55 - "archive_sweeper.py"
Cohesion: 0.07
Nodes (11): memory_ratio(), MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), safe_doc_version(), relief_attempts(), ZsetKeysetCursor (+3 more)

### Community 56 - "record_token_usage"
Cohesion: 0.09
Nodes (22): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, record_token_usage(), get_quota_registry() (+14 more)

### Community 57 - "archive_repo_pg.py"
Cohesion: 0.06
Nodes (10): PgEventArchiveRepository, PgReportArchiveRepository, ensure_schema(), ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email() (+2 more)

### Community 58 - "dashboard_ws.py"
Cohesion: 0.09
Nodes (15): _expired_principal(), _strip_expired_roles(), can_append_message(), prompt_display_name(), resolve_chat_stamp(), resolve_followup_stamp(), can_mutate_tenant_item(), EventEvidence (+7 more)

### Community 59 - "math"
Cohesion: 0.07
Nodes (17): make_token_flusher(), _flush_tokens(), run_loop(), touch_health(), build(), _loop(), main(), _parse_interval() (+9 more)

### Community 60 - "storage-recycler.js"
Cohesion: 0.07
Nodes (38): withTaskStorage(), MAX_TASK_WALL_MS, parsePositiveInt(), parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS (+30 more)

### Community 61 - "ws-client.js"
Cohesion: 0.08
Nodes (36): abortPendingWake(), buildRegisterPayload(), clearIdleTimer(), crypto, {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument }, { executeCLIStreaming, prepareResultsDir, is429Error }, { filterSkillsByRole, filterSkillsByMode, swapActiveRules, restoreAllSkills } (+28 more)

### Community 62 - ".start_event_loop"
Cohesion: 0.05
Nodes (6): get_infra_notify(), set_flow_collector(), PollFn, _QueueEntry, StateWatcher, _Subscription

### Community 63 - "LiveAPIAdapter"
Cohesion: 0.07
Nodes (4): _build_skill_refs(), _is_private_event(), LiveAPIAdapter, strip_stabilization_wake_prefix()

### Community 65 - "ClaudeAdapter"
Cohesion: 0.07
Nodes (6): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk

### Community 66 - "src/models.py"
Cohesion: 0.07
Nodes (17): handle_classify_event(), handle_request_user_approval(), IdleTimeoutPort, ApprovalOption, ChatRequest, ChatResponse, EventMetrics, EventStatus (+9 more)

### Community 67 - "register_iam_action_handlers"
Cohesion: 0.08
Nodes (18): register_iam_action_handlers(), admit_slack_user(), _safe_stash(), _handle_open(), derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token() (+10 more)

### Community 68 - "EphemeralProvisioner"
Cohesion: 0.07
Nodes (4): RegNonceSecretPort, DispatchMetrics, EphemeralProvisioner, SpawnFailed

### Community 69 - "IAMRepositoryPort"
Cohesion: 0.06
Nodes (4): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, TeamRecord

### Community 70 - "context_parts.py"
Cohesion: 0.09
Nodes (18): _apply_sibling_signature(), build_function_response(), build_single_function_response(), extract_model_parts(), format_evidence_decay_reference(), _get_part_sig(), _is_empty_carrier_dict(), normalize_response_parts() (+10 more)

### Community 72 - "TaskTokenRedisAdapter"
Cohesion: 0.12
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 73 - "NightwatcherObserver"
Cohesion: 0.09
Nodes (7): ShiftReport, _append_user_turn(), _count_failed_clusters(), _describe_stream_timeout_failure(), _env_int(), NightwatcherObserver, _finalize_analysis_handover()

### Community 74 - "handlers_lookup.py"
Cohesion: 0.07
Nodes (11): _safe_int(), _filter_journal_entries_for_caller(), _safe_seconds(), can_cross_event_mutate(), _check_cross_event(), _event_source(), is_cross_event_visible(), _same_private_owner() (+3 more)

### Community 75 - "observations_mgmt.py"
Cohesion: 0.08
Nodes (12): render_pdf(), build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations() (+4 more)

### Community 76 - "routes/timekeeper.py"
Cohesion: 0.08
Nodes (10): RefineRequest, RefineResponse, _assert_schedule_mutate(), delete_schedule(), get_schedule(), list_schedules(), _load_brain_context(), refine_instructions() (+2 more)

### Community 77 - "graphMerge.ts"
Cohesion: 0.09
Nodes (23): ActiveEvent, CognitiveTopologyResponse, TopologyCommunity, buildMergedGraphData(), computeActiveEventRadius(), CortexView, EXEC_TYPES, formatCommunityLabel() (+15 more)

### Community 78 - "sanitize_untrusted_line"
Cohesion: 0.11
Nodes (16): _clean_lines(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block(), _build_related_block() (+8 more)

### Community 79 - "attachments.py"
Cohesion: 0.13
Nodes (18): _parse_ws_attachments(), TurnAttachment, AttachmentValidationError, _data_url(), enforce_event_attachment_budget(), is_credential_file(), _kind(), sanitize_attachment_filename() (+10 more)

### Community 81 - "archive_rebuild_cursor.py"
Cohesion: 0.13
Nodes (12): clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep(), next_outage_backoff(), parse_cursor() (+4 more)

### Community 82 - "useCortexData.ts"
Cohesion: 0.11
Nodes (27): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getRecentPulses(), EventSource, CognitiveGraphResponse, CortexHeartbeatMessage, CortexShadowMessage (+19 more)

### Community 83 - "planState.ts"
Cohesion: 0.11
Nodes (25): ConversationTurn, DiffFile, DiffHunk, DiffLine, isFileHeaderAt(), parseUnifiedDiff(), DeferCountdownState, useDeferCountdown() (+17 more)

### Community 84 - "TokenUsage"
Cohesion: 0.11
Nodes (14): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled(), get_default_role_cli_map() (+6 more)

### Community 85 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 86 - "normalize_email"
Cohesion: 0.10
Nodes (10): _degraded_allowed(), resolve_slack_followup_stamp(), canonical_workspace_id(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), IdpManagedError (+2 more)

### Community 87 - "TopologyRepository"
Cohesion: 0.07
Nodes (4): GraphResponse, Snapshot, TopologySnapshot, TopologyRepository

### Community 88 - "dataclasses"
Cohesion: 0.10
Nodes (3): SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 89 - "quota_tracker.py"
Cohesion: 0.10
Nodes (7): get_quota_tracker(), _parse_ceiling_ratio(), parse_tpm_limit(), QuotaPoolRegistry, _parse_priority_aging_sec(), QuotaTracker, _stale_reservation_ttl_s()

### Community 90 - "graphSync.ts"
Cohesion: 0.12
Nodes (22): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+14 more)

### Community 91 - "ref_react"
Cohesion: 0.12
Nodes (16): UseWorkspaceShortcutsOptions, ActiveStreamsProvider(), ActiveStreamsContext, ActiveStreamsState, DEFAULT_ACTIVE_STREAMS, useResizablePanel(), UseResizablePanelOptions, UseResizablePanelReturn (+8 more)

### Community 93 - "FlowCollector"
Cohesion: 0.09
Nodes (9): FlowSnapshot, _aggregate_wip_by_team(), default_redis_health(), FlowCollector, _norm_wip_team(), get_event_flow(), delta(), get_flow_history() (+1 more)

### Community 95 - "fileAttachments.ts"
Cohesion: 0.11
Nodes (25): useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT, CRED_EXTS, encoder (+17 more)

### Community 96 - "catalog-skills.js"
Cohesion: 0.09
Nodes (19): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+11 more)

### Community 98 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 99 - "jenkins.py"
Cohesion: 0.09
Nodes (12): _annotation_replace(), _strip_pipeline_annotations(), ViewScanResult, _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text() (+4 more)

### Community 100 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 105 - "list_missions"
Cohesion: 0.13
Nodes (10): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+2 more)

### Community 106 - "binding_resolver.py"
Cohesion: 0.14
Nodes (13): _cache_gen(), _BindingSnapshot, current_cache_gen(), _current_gen(), get_all_team_slack_channels(), get_cached_bindings(), _get_lock(), _load_snapshot() (+5 more)

### Community 107 - "GitHubAppAuth"
Cohesion: 0.11
Nodes (3): _find_pem_file(), get_github_auth(), GitHubAppAuth

### Community 108 - "reconcile.py"
Cohesion: 0.16
Nodes (11): sanitize_redis_port(), generate_phase_tool_map(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers() (+3 more)

### Community 109 - "._create_system_review_event"
Cohesion: 0.14
Nodes (8): _find_wait_turn(), _format_event_summary_prefix(), _is_event_closed_or_missing(), _is_jarvis_visible(), _is_numeric_timestamp(), _normalize_status(), _resolve_user_wait_state(), _sanitize_inline_text()

### Community 111 - "claude-guard.js"
Cohesion: 0.14
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 112 - "cli-setup.js"
Cohesion: 0.11
Nodes (20): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+12 more)

### Community 115 - "IdleTimeoutManager"
Cohesion: 0.10
Nodes (3): _parse_positive_int_env(), BroadcastPort, IdleTimeoutManager

### Community 116 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 117 - "approval_decision.py"
Cohesion: 0.16
Nodes (8): can_approve_event(), resolve_approval_identity(), execute_approval_decision(), ApprovalDecisionOutcome, DecisionRequest, resolve_selected_option(), ApprovalDriftResult, check_approval_sha_drift()

### Community 119 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 120 - "process-group.js"
Cohesion: 0.17
Nodes (17): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn() (+9 more)

### Community 121 - "vcs-mcp.js"
Cohesion: 0.10
Nodes (8): gh, GH_PR, gl, GL_MR, HANDLERS, { isPlainObj, hasOwn, redactTokens }, readline, TOOLS

### Community 122 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 124 - "build_onboarding_cta_blocks"
Cohesion: 0.17
Nodes (5): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 126 - "d8_task_token.py"
Cohesion: 0.15
Nodes (9): _is_external_d8_request(), _renew_if_valid_path(), resolve_d8_optional_caller(), _build_principal(), extract_task_token(), record_task_token_missing(), reset_task_token_missing_counts(), resolve_task_caller() (+1 more)

### Community 129 - "slack_iam_actions.py"
Cohesion: 0.22
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 130 - "WorkspaceScopeContext.tsx"
Cohesion: 0.24
Nodes (17): ScheduleItem, setScopeHeaderGetter(), WorkspaceScope, useWSConnection(), useWSReconnect(), DEFAULT_SCOPE_CONTEXT, WorkspaceScopeContext, WorkspaceScopeContextValue (+9 more)

### Community 131 - "orbitalPhysics.ts"
Cohesion: 0.18
Nodes (17): CommunitySeed, computeCommunityMotion(), computeNodeHome(), finiteOr(), getWorldRestPositions(), hashPhase(), isBeltCommunity(), isSimulatedNode() (+9 more)

### Community 132 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 133 - "ws_tenancy.py"
Cohesion: 0.18
Nodes (6): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession

### Community 135 - "compress_contents"
Cohesion: 0.14
Nodes (9): compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), format_prune_notice(), _is_event_state_msg(), _is_skill_overlay_part(), _part_char_size() (+1 more)

### Community 136 - "jarvis_ack.py"
Cohesion: 0.14
Nodes (8): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake(), is_turn_jarvis_ack_or_wake(), is_turn_stabilization_wake(), _turn_field()

### Community 137 - "graph/types.ts"
Cohesion: 0.21
Nodes (13): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+5 more)

### Community 138 - "http-handler.js"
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

### Community 139 - "jenkins-mcp.js"
Cohesion: 0.24
Nodes (16): fetchBuildParameters(), handleLine(), handleToolCall(), https, httpsGetJson(), JENKINS_URL, jenkinsGetBuildStatus(), jenkinsGetRecentBuilds() (+8 more)

### Community 141 - "OpsStateContext.tsx"
Cohesion: 0.14
Nodes (14): getAgents(), AgentRegistryEntry, ApprovalErrorKind, EventEvidence, KargoStageStatus, AGENTS, ApprovalErrorState, ContentTile (+6 more)

### Community 147 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 148 - "spawn_event_namer_task"
Cohesion: 0.15
Nodes (5): generate_event_title(), get_adapter(), _get_semaphore(), spawn_event_namer_task(), sanitize_title()

### Community 149 - "._process_candidates"
Cohesion: 0.13
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 153 - "K8sNonceSecretAdapter"
Cohesion: 0.22
Nodes (3): _event_label_value(), K8sNonceSecretAdapter, _secret_name()

### Community 158 - "ArchitectureEvent"
Cohesion: 0.19
Nodes (3): ArchitectureEvent, get_event_document(), list_events()

### Community 160 - "build_gate_context"
Cohesion: 0.17
Nodes (5): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 161 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 162 - "team-chat-mcp.js"
Cohesion: 0.24
Nodes (9): ALL_TOOLS, getTools(), handleToolCall(), http, httpGet(), httpPost(), readline, rl (+1 more)

### Community 163 - "generate_map.py"
Cohesion: 0.21
Nodes (5): _enumerate_gates(), _GateInfo, _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 164 - "JenkinsPlatformPort"
Cohesion: 0.17
Nodes (3): BuildDetails, JenkinsPlatformPort, JobRunState

### Community 166 - "adf_to_markdown"
Cohesion: 0.32
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 168 - "fermatLayout.ts"
Cohesion: 0.27
Nodes (11): computeFermatLayout(), DUST_BELT_OUTER_R, hashUnitSigned(), layoutNebulae(), layoutOrbit(), MAX_ORBIT_DISCS, ORBIT_EVEN_TIER_R, ORBIT_ODD_TIER_R (+3 more)

### Community 169 - "blackboard-mcp.js"
Cohesion: 0.25
Nodes (8): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS

### Community 170 - "kubearchive-mcp.js"
Cohesion: 0.22
Nodes (7): enc(), handleToolCall(), https, httpsGet(), readline, rl, TOOLS

### Community 174 - "communityHulls.ts"
Cohesion: 0.22
Nodes (8): createCachedBucketHullComputer(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), NebulaParticle, nebulaParticleCache, CommunityHull, Point2D

### Community 179 - "parseReport.ts"
Cohesion: 0.24
Nodes (9): JournalEntry, KNOWN_SECTIONS, ParsedReport, ParsedSection, ParsedTurn, parseJournal(), parseReportMarkdown(), parseTurns() (+1 more)

### Community 185 - "._format_merge_evidence"
Cohesion: 0.36
Nodes (4): _is_container_terminated(), _is_fence_close(), _match_fence_open(), _prefix_tokens()

### Community 191 - "subreaper.py"
Cohesion: 0.38
Nodes (3): handler(), main(), setup_subreaper()

### Community 198 - "followup_context.py"
Cohesion: 0.48
Nodes (3): _age_str(), build_followup_context(), build_followup_turns()

### Community 199 - "useWebGLRecovery.ts"
Cohesion: 0.38
Nodes (6): probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS, STABLE_RESET_MS, useWebGLRecovery()

### Community 200 - "clipboard.ts"
Cohesion: 0.43
Nodes (6): ANSI_SEQUENCES, CLIPBOARD_UNSAFE_CHARS, copyLogLines(), sanitizeClipboardLog(), sanitizeClipboardText(), stripAnsiSequences()

### Community 208 - "_append_user_turn"
Cohesion: 0.33
Nodes (3): _append_user_turn(), _is_function_response_part(), _validated_parts()

### Community 212 - "stripAnsi.ts"
Cohesion: 0.40
Nodes (4): annotationReplacer(), PIPELINE_ANNOTATION_RE, REDACTION_TRIGGER_KEYWORDS, stripJenkinsNoise()

### Community 220 - "useChat.ts"
Cohesion: 0.60
Nodes (4): createChatEvent(), TurnAttachment, ChatParams, useChat()

## Knowledge Gaps
- **108 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `queue.py`, `Brain`, `typing`, `infer_tenant_stamp`, `brain.py`, `AgentRegistry`, `ConversationTurn`, `auth.py`, `state/ports.py`, `dependencies.py`, `spawn_event_namer_task`, `EventDocument`, `formatter.py`, `._validate_gitlab_ids`, `main.py`, `archive_item.py`, `ArchitectureEvent`, `reports.py`, `nightwatcher.py`, `DashboardWSAdapter`, `archive_cold_tier.py`, `handlers_dispatch.py`, `KargoObserver`, `archive_sweeper.py`, `record_token_usage`, `ArchiveReportWriter`, `dashboard_ws.py`, `math`, `ConversationMessage`, `._update_event_vcs_context`, `LiveAPIAdapter`, `src/models.py`, `update_notebook_note`, `create_schedule`, `NightwatcherObserver`, `handlers_lookup.py`, `observations_mgmt.py`, `routes/timekeeper.py`, `attachments.py`, `._restage_pending_signal`, `._stage_pending_signal`, `TopologyRepository`, `list_shifts`, `._count_pending`, `._downsample_snapshots`, `FlowCollector`, `delete_notebook_note`, `PulseBatch`, `list_missions`, `IdleTimeoutManager`, `HeadhunterJira`?**
  _High betweenness centrality (0.153) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.009472669695718023 - nodes in this community are weakly interconnected._
- **Why does `PrincipalContext` connect `PrincipalContext` to `BlackboardState`, `queue.py`, `Brain`, `typing`, `IAMError`, `infer_tenant_stamp`, `brain.py`, `is_tenancy_enforced`, `auth.py`, `dependencies.py`, `main.py`, `ArchitectureEvent`, `iam/models.py`, `AssistanceRequestRecord`, `reports.py`, `DashboardWSAdapter`, `runtime.py`, `dashboard_ws.py`, `IAMRepositoryPort`, `create_schedule`, `observations_mgmt.py`, `routes/timekeeper.py`, `normalize_email`, `FlowCollector`, `approval_decision.py`, `d8_task_token.py`?**
  _High betweenness centrality (0.052) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `queue.py` be split into smaller, more focused modules?**
  _Cohesion score 0.023668639053254437 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `typing`, `JarvisPeerPort`, `brain.py`, `infer_tenant_stamp`, `ConversationTurn`, `.enforce_domain_override`, `AgentSessionStore`, `dependencies.py`, `EventDocument`, `main.py`, `dispatch.py`, `._process_with_llm`, `iam/models.py`, `reports.py`, `ReconcileScheduler`, `PrincipalContext`, `DashboardWSAdapter`, `._resolve_llm_params`, `._cleanup_stale_events`, `._format_merge_evidence`, `dashboard_ws.py`, `.start_event_loop`, `._detect_repetition_collapse`, `extract_jira_context`, `BrainSkillLoader`, `src/models.py`, `._escalation_blocked`, `handlers_lookup.py`, `attachments.py`, `.next_turn_number`, `FlowCollector`, `_safe_int_env`, `.set_headhunter_close_signal`, `PulseBatch`, `.get_ephemeral_provisioner`, `ReflexSearcher`, `IdleTimeoutManager`?**
  _High betweenness centrality (0.051) - this node is a cross-community bridge._