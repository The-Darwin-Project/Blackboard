# Graph Report - Blackboard  (2026-12-29)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7806 nodes · 20199 edges · 305 communities (148 shown, 157 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 1783 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `d9146224`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- blackboard.py
- typing
- types.py
- queue.py
- iam/models.py
- client.ts
- BlackboardState
- Brain
- headhunter.py
- brain.py
- Archivist
- nightwatcher.py
- main.py
- AssistanceRequestRecord
- IAMDatabasePool
- EventRepository
- App.tsx
- is_tenancy_enforced
- SlackChannel
- GitLabPlatform
- api/types.ts
- .start_event_loop
- tool_gates.py
- ._run_agent_task
- PrincipalContext
- MemoryIAMStore
- credentials.js
- .generate
- infer_tenant_stamp
- slack.py
- agent_ws_handler.py
- GitHubPlatform
- os
- cli-executor.js
- ._process_with_llm
- EventDocument
- GitHubAppAuth
- DashboardWSAdapter
- hooks/index.ts
- ToolContext
- Headhunter
- IAMRepositoryPort
- ZsetKeysetCursor
- archive_repo_pg.py
- build
- agents/__init__.py
- assert_can_view_item_or_404
- LiveAPIAdapter
- iam.ts
- _BrainToolContext
- KargoObserver
- storage-recycler.js
- ws-client.js
- AgentRegistry
- BrainSkillLoader
- ._drain_platform_phase_ab
- ArchiveTenantFilter
- TokenMeter
- handlers_integration.py
- VcsPlatformPort
- Aligner
- ConversationTurn
- .get_event
- TaskTokenRedisAdapter
- Any
- sanitize_untrusted_line
- lifespan.py
- _run
- KnowledgeGraphStore
- BoolOutcome
- graphMerge.ts
- attachments.py
- cache.py
- iam_schemas.py
- IdleTimeoutManager
- ArchiveDatabasePool
- active_repo_or_503
- useCortexData.ts
- planState.ts
- reports.py
- iam_me.py
- register_iam_action_handlers
- graphSync.ts
- ref_react
- PulseBatch
- ._poll_pr_feedback
- IAMError
- TopologyRepository
- ArgoCDObserver
- ColdLookupResult
- fileAttachments.ts
- dataclasses
- catalog-skills.js
- SlackAccessGate
- llm_error_classifier.py
- .queue_item
- ._operate_gitlab_item
- .replay_stashed_prompt
- EphemeralProvisioner
- start_headhunter_task
- build_upsert_args
- approval_blocks.py
- JenkinsAdapter
- KubernetesSpawnHealthAdapter
- create_schedule
- build_obs_point_pred
- claude-guard.js
- cli-setup.js
- ReflexSearcher
- tool_router.py
- JenkinsObserver
- state.js
- process-group.js
- vcs-mcp.js
- topology_assembler.py
- ws_tenancy.py
- AgentSessionStore
- compress_contents
- SlackIamNotifier
- ._create_system_review_event
- BrainIntrospectionPort
- HeadhunterJira
- HeadhunterCircuitBreaker
- slack_onboarding.py
- iam_onboarding.py
- iam_teams.py
- WorkspaceScopeContext.tsx
- orbitalPhysics.ts
- ._connect
- finalize_raw_genai
- ._feedback_reject_reason
- schema.py
- ObservationRepository
- graph/types.ts
- _reconcile
- http-handler.js
- jenkins-mcp.js
- slack_iam_blocks.py
- ArchitectureEvent
- OpsStateContext.tsx
- observations_reporter.py
- OIDCKeyAdapter
- maintainers.py
- archive_worker_status.py
- PgEventArchiveRepository
- ._normalize_issue
- generate_map.py
- handlers_planning.py
- .poll_review_feedback_all_installations
- ScheduleRepository
- ArchiveQueueConsumer
- ._extract_context_flags
- entity_extractor.py
- CacheControlController
- ScheduleCreateRequest
- FailureLedger
- team-chat-mcp.js
- JenkinsPlatformPort
- event_namer.py
- LedgerReplayBuffer
- fermatLayout.ts
- blackboard-mcp.js
- kubearchive-mcp.js
- ._shed_context_for_quota
- is_defer_event_available
- PollFn
- InMemoryEventArchiveRepository
- GitLabTokenAuth
- communityHulls.ts
- SpawnPollResult
- rebuild_deep_memory
- ArchiveItemProcessor
- parseReport.ts
- oidc_prewarm.py
- K8sNonceSecretAdapter
- _clean_neuron_id
- TeamMembershipClaim
- BrainLifecyclePort
- ArchiveReportWriter
- PgReportArchiveRepository
- handle_notify_user_slack
- TimeKeeperObserver
- list_failed_stages
- adf_to_markdown
- ._detect_repetition_collapse
- extract_jira_context
- .has_reeval_signal
- decay_cutoff_index
- _create_followup
- update_notebook_note
- Backoff
- prefetch_journal_stamps
- useWebGLRecovery.ts
- clipboard.ts
- io
- RegNonceSecretPort
- ._extract_bot_instructions
- _compute_processed_up_to
- JITIdentityReconciler
- SpawnStatus
- rename_observation
- build_followup_turns
- stripAnsi.ts
- lensAnimator.ts
- .get_job_run_state
- DispatchMetrics
- ._wait_for_registration
- handle_recall_pruned_turns
- _resolve_event_agent_conn
- useChat.ts
- starterChips.ts
- translate_to_lookups
- has_unevaluated_close_blocker
- delete_notebook_note
- delete_observation
- persist_hourly_token_usage_to_redis
- get_intermediate_tools
- _PlanDecision
- _flood_service_key
- _outage_service_key
- _service_key
- diagnose_rejection
- GateDefinition
- _pred_dispatch_defer
- _pred_hard_strip_defer
- _pred_idle_agent_wait
- _pred_jarvis_response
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
- `BlackboardState` --uses--> `AppNode`  [INFERRED]
  src/state/blackboard.py → src/models.py
- `BlackboardState` --uses--> `ApprovalCommitResult`  [INFERRED]
  src/state/blackboard.py → src/models.py
- `EventRepository` --uses--> `ApprovalCommitResult`  [INFERRED]
  src/state/ports.py → src/models.py
- `SlackChannel` --uses--> `ApprovalResolution`  [INFERRED]
  src/channels/slack.py → src/models.py
- `BlackboardState` --uses--> `ApprovalResolution`  [INFERRED]
  src/state/blackboard.py → src/models.py

## Import Cycles
- None detected.

## Communities (305 total, 157 thin omitted)

### Community 0 - "blackboard.py"
Cohesion: 0.02
Nodes (74): _sanitize_inline_text(), _defang_call_tags(), resolve_lesson_source_team_id(), _sanitize_lesson_text(), _apply_sibling_signature(), build_function_response(), build_single_function_response(), extract_model_parts() (+66 more)

### Community 1 - "typing"
Cohesion: 0.03
Nodes (34): _load_name_mapping(), get_current_shift(), get_shift_detail(), list_shifts(), sanitize_redis_port(), bulk_read_scope(), claim_batch(), oom_tail() (+26 more)

### Community 2 - "types.py"
Cohesion: 0.02
Nodes (52): estimate_content_tokens(), _walk(), _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout() (+44 more)

### Community 3 - "queue.py"
Cohesion: 0.03
Nodes (81): can_override_domain(), get_archivist(), get_brain(), _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items(), apply_lessons(), approve_event() (+73 more)

### Community 4 - "iam/models.py"
Cohesion: 0.04
Nodes (48): can_append_message(), can_approve_event(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_auth_enabled() (+40 more)

### Community 5 - "client.ts"
Cohesion: 0.03
Nodes (121): ApiError, applyLessons(), approveEvent(), bulkDeleteObservations(), closeEvent(), correctMemory(), createKnowledge(), createLesson() (+113 more)

### Community 7 - "Brain"
Cohesion: 0.02
Nodes (6): Brain, on_huddle(), _is_external_input_turn(), _sanitize_override_reason(), get_registry_and_bridge(), strip_binary_turn_payloads()

### Community 8 - "headhunter.py"
Cohesion: 0.03
Nodes (29): _annotation_replace(), _strip_pipeline_annotations(), PlatformBreakerStatus, PlatformSnapshot, _safe_int(), _clamp_confidence(), _parse_job_metadata(), _prepare_console_tail() (+21 more)

### Community 9 - "brain.py"
Cohesion: 0.04
Nodes (54): _batch_is_terminal_for_flush(), _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx() (+46 more)

### Community 10 - "Archivist"
Cohesion: 0.04
Nodes (4): Archivist, _decode_cursor(), _encode_cursor(), VectorStore

### Community 11 - "nightwatcher.py"
Cohesion: 0.04
Nodes (33): JiraIncidentAdapter, record_token_usage(), PulseContext, ShiftIncident, ShiftInvestigation, ShiftReport, _append_user_turn(), _count_failed_clusters() (+25 more)

### Community 12 - "main.py"
Cohesion: 0.03
Nodes (38): _patch_enum_fields(), set_incident_options(), set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner(), get_architect() (+30 more)

### Community 13 - "AssistanceRequestRecord"
Cohesion: 0.06
Nodes (25): MemoryOnboardingMixin, IAMValidationError, DecisionOutcome, normalize_vcs_username(), OnboardingInput, OnboardingResult, PreferencesInput, validate_display_name() (+17 more)

### Community 14 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (38): IAMDatabaseUnavailableError, IAMNotFoundError, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins() (+30 more)

### Community 16 - "App.tsx"
Cohesion: 0.03
Nodes (31): getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), fetchIamMe(), AuthConfig, App() (+23 more)

### Community 17 - "is_tenancy_enforced"
Cohesion: 0.04
Nodes (25): _BindingSnapshot, get_all_team_slack_channels(), _get_lock(), _load_snapshot(), _match_snap_team(), resolve_automated_stamp(), resolve_bound_team(), resolve_team_by_slack_channel() (+17 more)

### Community 18 - "SlackChannel"
Cohesion: 0.05
Nodes (16): spawn_event_namer_task(), get_user_from_slack(), admit_slack_user(), _safe_stash(), SlackChannel, handle_app_home_opened(), handle_app_mention(), handle_approve() (+8 more)

### Community 19 - "GitLabPlatform"
Cohesion: 0.05
Nodes (7): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int(), get_gitlab_auth()

### Community 20 - "api/types.ts"
Cohesion: 0.03
Nodes (81): DEFAULT_LOGIN_DISCLAIMER, fetchMyPendingRequests(), patchMyPreferences(), submitOnboarding(), AdminSource, Agent, AlignerPendingItem, AppNode (+73 more)

### Community 21 - ".start_event_loop"
Cohesion: 0.03
Nodes (9): get_infra_notify(), set_flow_collector(), FairQueue, ReconcileScheduler, Trigger, StateWatcher, QueueTrigger, ResyncTrigger (+1 more)

### Community 22 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 23 - "._run_agent_task"
Cohesion: 0.04
Nodes (10): on_huddle(), on_progress(), on_progress(), _has_non_user_turns(), _is_automated_nudge(), _is_seed_turn(), _sanitize_error_text(), _select_dispatch_tier() (+2 more)

### Community 24 - "PrincipalContext"
Cohesion: 0.05
Nodes (37): get_blackboard(), get_kg_store(), get_pulse_tracker(), PrincipalContext, list_agents(), scrub_kg_graph_for_tenant(), dismiss_proposals(), DismissRequest (+29 more)

### Community 25 - "MemoryIAMStore"
Cohesion: 0.06
Nodes (13): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError, ResourceAlreadyBoundError (+5 more)

### Community 26 - "credentials.js"
Cohesion: 0.06
Nodes (69): is429Error(), registerMCPsAndHooks(), resolveCommand(), writeAgyMcpServer(), writeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT() (+61 more)

### Community 27 - ".generate"
Cohesion: 0.05
Nodes (20): build_extra_body(), is_unsupported_cache_control_error(), _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _close_or_pad_pending_fc(), _coerce_part() (+12 more)

### Community 28 - "infer_tenant_stamp"
Cohesion: 0.07
Nodes (28): can_cross_event_mutate(), _check_cross_event(), event_session_tenant_kwargs(), _event_source(), _same_private_owner(), _degraded_allowed(), resolve_slack_followup_stamp(), can_slack_user_mutate_event() (+20 more)

### Community 29 - "slack.py"
Cohesion: 0.05
Nodes (29): build_approval_blocks(), format_frozen_approval_blocks(), _safe_text(), build_access_denied_home_view(), build_home_tab_view(), build_onboarding_home_tab_view(), _context_line(), create_feedback_block() (+21 more)

### Community 30 - "agent_ws_handler.py"
Cohesion: 0.06
Nodes (20): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+12 more)

### Community 31 - "GitHubPlatform"
Cohesion: 0.05
Nodes (4): GitHubPlatform, _add_fail(), _poll_one(), _poll_one()

### Community 32 - "os"
Cohesion: 0.05
Nodes (22): _get_static_maintainer_emails(), _env_flag(), resolve_dsn(), get_github_auth(), get_installation_manager(), is_shared_installation_manager(), reset_installation_manager(), normalize_gitlab_host() (+14 more)

### Community 33 - "cli-executor.js"
Cohesion: 0.06
Nodes (54): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+46 more)

### Community 34 - "._process_with_llm"
Cohesion: 0.04
Nodes (13): _BatchContext, _retry_backoff_delay(), derive_llm_priority(), LLMStreamInterChunkTimeoutError, LLMStreamTimeoutError, LLMStreamTotalTimeoutError, LLMStreamTTFBTimeoutError, _turn_field() (+5 more)

### Community 36 - "GitHubAppAuth"
Cohesion: 0.05
Nodes (8): AsyncGitHubClient, _find_pem_file(), GitHubAppAuth, _handle_rate_limit(), MultiInstallationManager, _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 37 - "DashboardWSAdapter"
Cohesion: 0.09
Nodes (9): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _split_bindings(), _strip_expired_roles(), current_cache_gen(), _current_gen() (+1 more)

### Community 38 - "hooks/index.ts"
Cohesion: 0.09
Nodes (45): getActiveEvents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getEventObservations(), getEvents(), getFlowHistory(), getFlowMetrics() (+37 more)

### Community 39 - "ToolContext"
Cohesion: 0.07
Nodes (15): _consecutive_tpm_defers(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_select_agent(), _max_tpm_reserve_defers(), _sticky_work_style(), handle_classify_event() (+7 more)

### Community 40 - "Headhunter"
Cohesion: 0.06
Nodes (4): Headhunter, VcsContext, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 41 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (7): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, TeamRecord, create_join_with_notify(), decide_join_request_use_case(), resolve_assistance_use_case()

### Community 42 - "ZsetKeysetCursor"
Cohesion: 0.06
Nodes (11): ArchiveAlertEvaluator, IntervalGate, memory_ratio(), MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), ZsetKeysetCursor (+3 more)

### Community 43 - "archive_repo_pg.py"
Cohesion: 0.06
Nodes (16): keyset_rows(), OutageSwitch, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key(), sanitize_archive_payload(), sanitize_col() (+8 more)

### Community 44 - "build"
Cohesion: 0.05
Nodes (18): handler(), main(), setup_subreaper(), get_token_meter(), make_token_flusher(), _flush_tokens(), run_loop(), touch_health() (+10 more)

### Community 45 - "agents/__init__.py"
Cohesion: 0.05
Nodes (9): Architect, AgentClient, Developer, _check_security(), __getattr__(), safe_execution(), wrapper(), SecurityError (+1 more)

### Community 46 - "assert_can_view_item_or_404"
Cohesion: 0.06
Nodes (22): prompt_display_name(), is_verified_global_task_token_for_event(), _incident_candidates(), list_incidents(), approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates() (+14 more)

### Community 47 - "LiveAPIAdapter"
Cohesion: 0.06
Nodes (3): _build_skill_refs(), _is_private_event(), LiveAPIAdapter

### Community 48 - "iam.ts"
Cohesion: 0.07
Nodes (48): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+40 more)

### Community 50 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 51 - "storage-recycler.js"
Cohesion: 0.07
Nodes (38): withTaskStorage(), MAX_TASK_WALL_MS, parsePositiveInt(), parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS (+30 more)

### Community 52 - "ws-client.js"
Cohesion: 0.08
Nodes (36): abortPendingWake(), buildRegisterPayload(), clearIdleTimer(), crypto, {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument }, { executeCLIStreaming, prepareResultsDir, is429Error }, { filterSkillsByRole, filterSkillsByMode, swapActiveRules, restoreAllSkills } (+28 more)

### Community 53 - "AgentRegistry"
Cohesion: 0.09
Nodes (5): AgentConnection, AgentRegistry, _build_prompt(), dispatch_to_agent(), send_cancel()

### Community 55 - "._drain_platform_phase_ab"
Cohesion: 0.07
Nodes (10): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue(), _try_queue_issue() (+2 more)

### Community 56 - "ArchiveTenantFilter"
Cohesion: 0.05
Nodes (5): ArchiveTenantFilter, CortexRepository, EscalationRepository, EventArchiveRepository, ReportArchiveRepository

### Community 57 - "TokenMeter"
Cohesion: 0.06
Nodes (6): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), BoundedModelCounter, TokenMeter, TokenUsageDict

### Community 58 - "handlers_integration.py"
Cohesion: 0.09
Nodes (22): _do_retrigger(), _get_jira_reporter(), handle_fetch_jira_issue(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+14 more)

### Community 59 - "VcsPlatformPort"
Cohesion: 0.07
Nodes (3): _get_canonical_or_alias(), VcsWorkItem, VcsPlatformPort

### Community 61 - "ConversationTurn"
Cohesion: 0.15
Nodes (25): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _emit_undelivered_tool_result(), handle_ask_release_ai(), handle_comment_jira_issue() (+17 more)

### Community 62 - ".get_event"
Cohesion: 0.05
Nodes (4): FeedbackRequest, submit_feedback(), _fetch_live_active_events(), list_waiting_approval_events()

### Community 63 - "TaskTokenRedisAdapter"
Cohesion: 0.12
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 65 - "sanitize_untrusted_line"
Cohesion: 0.11
Nodes (19): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+11 more)

### Community 66 - "lifespan.py"
Cohesion: 0.10
Nodes (17): invalidate_binding_cache(), collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop() (+9 more)

### Community 68 - "KnowledgeGraphStore"
Cohesion: 0.13
Nodes (7): _acquire(), _acquire_public_slot(), _close_pool(), KnowledgeGraphStore, _resolve_kg_connect_args(), _sanitize(), _with_timeout()

### Community 70 - "graphMerge.ts"
Cohesion: 0.09
Nodes (23): ActiveEvent, CognitiveTopologyResponse, TopologyCommunity, buildMergedGraphData(), computeActiveEventRadius(), CortexView, EXEC_TYPES, formatCommunityLabel() (+15 more)

### Community 71 - "attachments.py"
Cohesion: 0.14
Nodes (18): _parse_ws_attachments(), TurnAttachment, AttachmentValidationError, _data_url(), enforce_event_attachment_budget(), is_credential_file(), _kind(), sanitize_attachment_filename() (+10 more)

### Community 72 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 73 - "iam_schemas.py"
Cohesion: 0.12
Nodes (16): get_iam_notifier(), create_assistance_request(), create_join_request(), decide_join_request(), resolve_assistance_request(), OnboardingSubmitRequest, AssistanceRequestCreate, AssistanceResolveRequest (+8 more)

### Community 74 - "IdleTimeoutManager"
Cohesion: 0.07
Nodes (4): _parse_positive_int_env(), BroadcastPort, JarvisPeerPort, IdleTimeoutManager

### Community 75 - "ArchiveDatabasePool"
Cohesion: 0.09
Nodes (6): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 76 - "active_repo_or_503"
Cohesion: 0.10
Nodes (10): _resolve_and_submit(), get_iam_cache(), active_repo_or_503(), _check_team_scope(), delete_team_member(), list_team_members(), upsert_team_member(), bust_user_cache() (+2 more)

### Community 77 - "useCortexData.ts"
Cohesion: 0.11
Nodes (27): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getRecentPulses(), EventSource, CognitiveGraphResponse, CortexHeartbeatMessage, CortexShadowMessage (+19 more)

### Community 78 - "planState.ts"
Cohesion: 0.11
Nodes (25): ConversationTurn, DiffFile, DiffHunk, DiffLine, isFileHeaderAt(), parseUnifiedDiff(), DeferCountdownState, useDeferCountdown() (+17 more)

### Community 79 - "reports.py"
Cohesion: 0.10
Nodes (10): extract_requested_scope(), dex_proxy(), get_report(), list_reports(), _report_filters(), _report_predicate(), reports_spa_no_slash(), reports_spa_with_slash() (+2 more)

### Community 80 - "iam_me.py"
Cohesion: 0.12
Nodes (11): resolve_principal(), is_effective_iam_active(), require_iam_enabled(), require_platform_admin(), get_task_token_missing_counts(), get_auth_me(), get_iam_audit(), get_iam_health() (+3 more)

### Community 81 - "register_iam_action_handlers"
Cohesion: 0.12
Nodes (14): extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error(), split_approval_value(), register_approval_handlers() (+6 more)

### Community 82 - "graphSync.ts"
Cohesion: 0.12
Nodes (22): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+14 more)

### Community 83 - "ref_react"
Cohesion: 0.12
Nodes (16): UseWorkspaceShortcutsOptions, ActiveStreamsProvider(), ActiveStreamsContext, ActiveStreamsState, DEFAULT_ACTIVE_STREAMS, useResizablePanel(), UseResizablePanelOptions, UseResizablePanelReturn (+8 more)

### Community 84 - "PulseBatch"
Cohesion: 0.09
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 85 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (3): _get_static_maintainer_emails(), _iso(), _parse_ts()

### Community 86 - "IAMError"
Cohesion: 0.12
Nodes (10): IAMError, IAMInternalError, IdpManagedError, create_binding(), delete_binding(), _invalidate_bindings(), list_bindings(), update_binding() (+2 more)

### Community 89 - "ColdLookupResult"
Cohesion: 0.12
Nodes (7): NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), lookup_event(), ColdLookupResult

### Community 90 - "fileAttachments.ts"
Cohesion: 0.11
Nodes (25): useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT, CRED_EXTS, encoder (+17 more)

### Community 91 - "dataclasses"
Cohesion: 0.10
Nodes (7): _event_label_value(), _secret_name(), _parse_ttl(), resolve_mode(), resolve_policy(), resolve_ttl_bounds(), normalize_location()

### Community 92 - "catalog-skills.js"
Cohesion: 0.09
Nodes (19): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+11 more)

### Community 94 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 97 - ".replay_stashed_prompt"
Cohesion: 0.12
Nodes (6): _refresh_home(), claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt()

### Community 100 - "build_upsert_args"
Cohesion: 0.18
Nodes (12): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+4 more)

### Community 101 - "approval_blocks.py"
Cohesion: 0.19
Nodes (12): build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), sign_writein_metadata(), verify_writein_metadata(), derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token() (+4 more)

### Community 104 - "create_schedule"
Cohesion: 0.10
Nodes (7): _assert_schedule_mutate(), create_schedule(), delete_schedule(), get_schedule(), list_schedules(), toggle_schedule(), update_schedule()

### Community 105 - "build_obs_point_pred"
Cohesion: 0.10
Nodes (10): render_pdf(), build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, export_observations(), generate_observations_report() (+2 more)

### Community 106 - "claude-guard.js"
Cohesion: 0.14
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 107 - "cli-setup.js"
Cohesion: 0.11
Nodes (20): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+12 more)

### Community 109 - "tool_router.py"
Cohesion: 0.10
Nodes (5): handle_report_incident(), _resolve_escalation_scope(), IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 111 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 112 - "process-group.js"
Cohesion: 0.17
Nodes (17): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn() (+9 more)

### Community 113 - "vcs-mcp.js"
Cohesion: 0.10
Nodes (8): gh, GH_PR, gl, GL_MR, HANDLERS, { isPlainObj, hasOwn, redactTokens }, readline, TOOLS

### Community 114 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 115 - "ws_tenancy.py"
Cohesion: 0.16
Nodes (7): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, normalize_resource_key()

### Community 116 - "AgentSessionStore"
Cohesion: 0.16
Nodes (7): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), agent_ws_endpoint(), websocket_endpoint()

### Community 117 - "compress_contents"
Cohesion: 0.13
Nodes (10): compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), format_prune_notice(), _is_event_state_msg(), _is_skill_overlay_part(), _part_char_size() (+2 more)

### Community 119 - "._create_system_review_event"
Cohesion: 0.17
Nodes (7): _find_wait_turn(), _format_event_summary_prefix(), _is_event_closed_or_missing(), _is_jarvis_visible(), _is_numeric_timestamp(), _normalize_status(), _resolve_user_wait_state()

### Community 123 - "slack_onboarding.py"
Cohesion: 0.21
Nodes (9): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), register_onboarding_handlers(), _handle_view() (+1 more)

### Community 124 - "iam_onboarding.py"
Cohesion: 0.16
Nodes (7): list_my_pending_requests(), patch_my_preferences(), post_onboarding(), _require_ready_user(), PreferencesPatchRequest, serialize_record(), _serialize_val()

### Community 125 - "iam_teams.py"
Cohesion: 0.19
Nodes (8): TeamUpdateRequest, create_team(), delete_team(), list_teams(), _sget(), _sync_group_lookup(), update_team(), _validate_team_channel()

### Community 126 - "WorkspaceScopeContext.tsx"
Cohesion: 0.24
Nodes (17): ScheduleItem, setScopeHeaderGetter(), WorkspaceScope, useWSConnection(), useWSReconnect(), DEFAULT_SCOPE_CONTEXT, WorkspaceScopeContext, WorkspaceScopeContextValue (+9 more)

### Community 127 - "orbitalPhysics.ts"
Cohesion: 0.18
Nodes (17): CommunitySeed, computeCommunityMotion(), computeNodeHome(), finiteOr(), getWorldRestPositions(), hashPhase(), isBeltCommunity(), isSimulatedNode() (+9 more)

### Community 129 - "finalize_raw_genai"
Cohesion: 0.19
Nodes (7): handle_google_web_search(), acquire_raw_genai(), extract_genai_usage(), finalize_raw_genai(), _int_field(), record_raw_genai_post_hoc(), rollback_raw_genai()

### Community 130 - "._feedback_reject_reason"
Cohesion: 0.13
Nodes (7): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _mention_pattern(), _review_ignore_logins(), _review_trusted_associations()

### Community 131 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 133 - "graph/types.ts"
Cohesion: 0.21
Nodes (13): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+5 more)

### Community 134 - "_reconcile"
Cohesion: 0.18
Nodes (9): _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main(), _parse_frontmatter() (+1 more)

### Community 135 - "http-handler.js"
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

### Community 136 - "jenkins-mcp.js"
Cohesion: 0.24
Nodes (16): fetchBuildParameters(), handleLine(), handleToolCall(), https, httpsGetJson(), JENKINS_URL, jenkinsGetBuildStatus(), jenkinsGetRecentBuilds() (+8 more)

### Community 139 - "slack_iam_blocks.py"
Cohesion: 0.24
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 141 - "OpsStateContext.tsx"
Cohesion: 0.14
Nodes (14): getAgents(), AgentRegistryEntry, ApprovalErrorKind, EventEvidence, KargoStageStatus, AGENTS, ApprovalErrorState, ContentTile (+6 more)

### Community 142 - "observations_reporter.py"
Cohesion: 0.19
Nodes (8): uses_gemini4_wire_protocol(), _analyze_series(), _assemble_report(), generate_report(), _render_chart_svg(), _render_chart_with_timeout(), _sample_points(), _summarize()

### Community 144 - "maintainers.py"
Cohesion: 0.20
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 145 - "archive_worker_status.py"
Cohesion: 0.22
Nodes (7): collect_redis_health(), build_worker_status_payload(), _is_finite_num(), parse_worker_status(), sanitize_error_name(), publish_worker_status(), WorkerStatusReporter

### Community 146 - "PgEventArchiveRepository"
Cohesion: 0.14
Nodes (3): ArchiveCorruptError, decode_event_doc(), PgEventArchiveRepository

### Community 149 - "generate_map.py"
Cohesion: 0.21
Nodes (6): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 151 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 155 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 156 - "entity_extractor.py"
Cohesion: 0.26
Nodes (7): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, strip_all_xml_tags()

### Community 159 - "FailureLedger"
Cohesion: 0.23
Nodes (3): FailureLedger, is_oom(), is_transient()

### Community 160 - "team-chat-mcp.js"
Cohesion: 0.24
Nodes (9): ALL_TOOLS, getTools(), handleToolCall(), http, httpGet(), httpPost(), readline, rl (+1 more)

### Community 161 - "JenkinsPlatformPort"
Cohesion: 0.17
Nodes (3): BuildDetails, JenkinsPlatformPort, ViewScanResult

### Community 162 - "event_namer.py"
Cohesion: 0.23
Nodes (4): generate_event_title(), get_adapter(), _get_semaphore(), sanitize_title()

### Community 166 - "fermatLayout.ts"
Cohesion: 0.27
Nodes (11): computeFermatLayout(), DUST_BELT_OUTER_R, hashUnitSigned(), layoutNebulae(), layoutOrbit(), MAX_ORBIT_DISCS, ORBIT_EVEN_TIER_R, ORBIT_ODD_TIER_R (+3 more)

### Community 167 - "blackboard-mcp.js"
Cohesion: 0.25
Nodes (8): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS

### Community 168 - "kubearchive-mcp.js"
Cohesion: 0.22
Nodes (7): enc(), handleToolCall(), https, httpsGet(), readline, rl, TOOLS

### Community 171 - "is_defer_event_available"
Cohesion: 0.18
Nodes (6): count_agent_waits_in_dispatch_epoch(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 172 - "PollFn"
Cohesion: 0.22
Nodes (3): PollFn, _QueueEntry, _Subscription

### Community 175 - "communityHulls.ts"
Cohesion: 0.22
Nodes (8): createCachedBucketHullComputer(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), NebulaParticle, nebulaParticleCache, CommunityHull, Point2D

### Community 179 - "ArchiveItemProcessor"
Cohesion: 0.27
Nodes (3): ArchiveItemProcessor, ItemResult, _raw_exceeds_limit()

### Community 180 - "parseReport.ts"
Cohesion: 0.24
Nodes (9): JournalEntry, KNOWN_SECTIONS, ParsedReport, ParsedSection, ParsedTurn, parseJournal(), parseReportMarkdown(), parseTurns() (+1 more)

### Community 183 - "_clean_neuron_id"
Cohesion: 0.33
Nodes (5): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), _parse_props(), _sanitize()

### Community 184 - "TeamMembershipClaim"
Cohesion: 0.28
Nodes (5): TeamMembershipClaim, _clean(), list_users(), _row_to_user(), upsert_jit_user()

### Community 188 - "handle_notify_user_slack"
Cohesion: 0.25
Nodes (4): _alert_wrapper_retrigger(), handle_notify_user_slack(), _resolve_slack_user(), build_event_report_md()

### Community 192 - "list_failed_stages"
Cohesion: 0.25
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 193 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 198 - "decay_cutoff_index"
Cohesion: 0.29
Nodes (3): conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index()

### Community 199 - "_create_followup"
Cohesion: 0.33
Nodes (3): ChatEventRequest, ChatEventResponse, _create_followup()

### Community 203 - "useWebGLRecovery.ts"
Cohesion: 0.38
Nodes (6): probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS, STABLE_RESET_MS, useWebGLRecovery()

### Community 204 - "clipboard.ts"
Cohesion: 0.43
Nodes (6): ANSI_SEQUENCES, CLIPBOARD_UNSAFE_CHARS, copyLogLines(), sanitizeClipboardLog(), sanitizeClipboardText(), stripAnsiSequences()

### Community 207 - "._extract_bot_instructions"
Cohesion: 0.53
Nodes (4): _is_container_terminated(), _is_fence_close(), _match_fence_open(), _prefix_tokens()

### Community 208 - "_compute_processed_up_to"
Cohesion: 0.33
Nodes (3): _compute_processed_up_to(), _is_participant_turn(), _is_steering_turn()

### Community 217 - "build_followup_turns"
Cohesion: 0.47
Nodes (3): _age_str(), build_followup_context(), build_followup_turns()

### Community 218 - "stripAnsi.ts"
Cohesion: 0.40
Nodes (4): annotationReplacer(), PIPELINE_ANNOTATION_RE, REDACTION_TRIGGER_KEYWORDS, stripJenkinsNoise()

### Community 223 - "handle_recall_pruned_turns"
Cohesion: 0.50
Nodes (3): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int()

### Community 229 - "useChat.ts"
Cohesion: 0.60
Nodes (4): createChatEvent(), TurnAttachment, ChatParams, useChat()

## Knowledge Gaps
- **157 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `blackboard.py`, `typing`, `queue.py`, `iam/models.py`, `Brain`, `headhunter.py`, `brain.py`, `nightwatcher.py`, `main.py`, `is_tenancy_enforced`, `PrincipalContext`, `infer_tenant_stamp`, `slack.py`, `agent_ws_handler.py`, `EventDocument`, `DashboardWSAdapter`, `ZsetKeysetCursor`, `build`, `assert_can_view_item_or_404`, `LiveAPIAdapter`, `ConversationTurn`, `.get_event`, `Any`, `attachments.py`, `IdleTimeoutManager`, `reports.py`, `PulseBatch`, `TopologyRepository`, `ColdLookupResult`, `create_schedule`, `build_obs_point_pred`, `tool_router.py`, `HeadhunterJira`, `ArchitectureEvent`, `observations_reporter.py`, `._validate_gitlab_ids`, `ScheduleRepository`, `event_namer.py`, `rebuild_deep_memory`, `ArchiveItemProcessor`, `ArchiveReportWriter`, `update_notebook_note`, `rename_observation`, `._restage_pending_signal`, `._stage_pending_signal`, `._count_pending`, `._downsample_snapshots`, `.is_github_pr_feedback_seen`, `delete_notebook_note`, `delete_observation`, `.cleanup_stale_services`, `._commit_pending_signal`, `._drain_pending`, `.drain_notes`, `._get_app_nodes`, `.get_edge_metadata`, `.add_edge`, `.add_edge_with_metadata`, `.advance_schedule`, `.commit_inflight`, `.count_user_schedules`, `.delete_github_pr_sha`, `.dequeue_event`, `.dismiss_proposals`, `.enqueue_architect_task`, `.get_conversation`, `.get_event_anchor`, `.get_jenkins_last_alerted_build`, `.get_jenkins_last_outage_fingerprint`, `.get_notes`, `.get_or_set_github_review_response_watermark`, `.incr_github_pr_feedback_rounds`, `._infer_protocol_from_type`, `.is_wakeup_note_seen`, `.lease_pending_escalations`, `.mark_feedback_note_sent`, `.mark_wakeup_notes_seen`, `.persist_shift_report`, `.requeue_inflight`, `.requeue_schedule`, `.resolve_ip_to_service`, `.set_escalation_flag`, `.set_github_issue_processed`, `.set_slack_mapping`, `.stage_escalation`, `.update_schedule`, `.update_service_argocd_status`?**
  _High betweenness centrality (0.141) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `blackboard.py` be split into smaller, more focused modules?**
  _Cohesion score 0.020159791898922332 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `blackboard.py`, `typing`, `finalize_raw_genai`, `queue.py`, `iam/models.py`, `BlackboardState`, `Brain`, `headhunter.py`, `brain.py`, `EventRepository`, `is_tenancy_enforced`, `SlackChannel`, `GitLabPlatform`, `._run_agent_task`, `handlers_planning.py`, `infer_tenant_stamp`, `slack.py`, `GitHubPlatform`, `._process_with_llm`, `EventDocument`, `DashboardWSAdapter`, `ToolContext`, `LiveAPIAdapter`, `BrainLifecyclePort`, `handlers_integration.py`, `handle_notify_user_slack`, `Aligner`, `attachments.py`, `_compute_processed_up_to`, `._poll_pr_feedback`, `build_followup_turns`, `handle_recall_pruned_turns`, `approval_blocks.py`, `tool_router.py`?**
  _High betweenness centrality (0.051) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `typing` be split into smaller, more focused modules?**
  _Cohesion score 0.02876847290640394 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `blackboard.py`, `typing`, `BlackboardState`, `headhunter.py`, `brain.py`, `main.py`, `is_tenancy_enforced`, `.start_event_loop`, `._run_agent_task`, `PrincipalContext`, `._extract_context_flags`, `infer_tenant_stamp`, `slack.py`, `._process_with_llm`, `EventDocument`, `DashboardWSAdapter`, `._shed_context_for_quota`, `agents/__init__.py`, `._resolve_llm_params`, `BrainSkillLoader`, `ConversationTurn`, `Any`, `sanitize_untrusted_line`, `._detect_repetition_collapse`, `extract_jira_context`, `attachments.py`, `IdleTimeoutManager`, `._extract_bot_instructions`, `PulseBatch`, `ReflexSearcher`, `AgentSessionStore`, `slack_onboarding.py`?**
  _High betweenness centrality (0.046) - this node is a cross-community bridge._