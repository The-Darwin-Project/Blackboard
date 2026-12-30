# Graph Report - Blackboard  (2026-12-30)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7930 nodes · 20575 edges · 285 communities (145 shown, 140 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 1795 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `d0abfcc0`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- dependencies.py
- PrincipalContext
- typing
- queue.py
- brain.py
- ConversationTurn
- BlackboardState
- auth.py
- main.py
- client.ts
- Brain
- blackboard.py
- infer_tenant_stamp
- SlackChannel
- gemini_client.py
- EventRepository
- api/types.ts
- llm/__init__.py
- IAMNotFoundError
- tool_gates.py
- Headhunter
- ._run_agent_task
- GitLabPlatform
- archive_item.py
- credentials.js
- handlers_integration.py
- App.tsx
- IAMDatabasePool
- useQueue.ts
- AgentRegistry
- EventDocument
- cli-executor.js
- Archivist
- ._process_with_llm
- formatter.py
- AssistanceRequestRecord
- iam.ts
- live_api_adapter.py
- ReconcileScheduler
- slack.py
- nightwatcher.py
- ArchiveTenantFilter
- archive_repo_memory.py
- archive_models.py
- _BrainToolContext
- slack_onboarding.py
- archive_relief.py
- ws-client.js
- Service
- Any
- storage-recycler.js
- .start_event_loop
- archive_repo_pg.py
- Any
- TaskTokenRedisAdapter
- Any
- lifespan.py
- math
- ._get
- IAMRepositoryPort
- handlers_state.py
- WorkspaceScopeContext.tsx
- AgentClient
- VcsPlatformPort
- slack_approvals.py
- build_obs_point_pred
- Aligner
- KnowledgeGraphStore
- slack_iam_blocks.py
- dispatch.py
- archive_sweeper.py
- LiveAPIAdapter
- NightwatcherObserver
- useCortexData.ts
- _run
- archive_cold_tier.py
- cache.py
- ColdLookupStatus
- IdleTimeoutManager
- utils/__init__.py
- OpsStateContext.tsx
- BoolOutcome
- planState.ts
- knowledge_graph.py
- jira.py
- repo_teams.py
- graphMerge.ts
- DashboardWSAdapter
- catalog-skills.js
- attachments.py
- fileAttachments.ts
- VectorStore
- BrainSkillLoader
- llm_error_classifier.py
- reconcile.py
- graphSync.ts
- GitHubPlatform
- ._poll_issues
- FlowCollector
- JenkinsAdapter
- JenkinsObserver
- types.py
- TokenMeter
- ArgoCDObserver
- SlackAccessGate
- ._cleanup_stale_events
- EphemeralProvisioner
- start_headhunter_task
- TopologyRepository
- cli-setup.js
- ._create_system_review_event
- ReflexSearcher
- claude-guard.js
- PulseBatch
- record_token_usage
- JarvisPeerPort
- AsyncGitHubClient
- GitHubAppAuth
- handlers_cross_event.py
- _sanitize_analysis_text
- HeadhunterJira
- ActiveStreamsContext.tsx
- http-handler.js
- vcs-mcp.js
- topology_assembler.py
- HeadhunterCircuitBreaker
- .__call__
- observers/kargo.py
- orbitalPhysics.ts
- agents/__init__.py
- JiraIncidentAdapter
- ws_tenancy.py
- ._feedback_reject_reason
- .create_platform_event
- schema.py
- ObservationRepository
- graph/types.ts
- jenkins-mcp.js
- slack_signing.py
- KargoObserver
- approval_decision.py
- token_meter.py
- OIDCKeyAdapter
- ._poll_pr_feedback
- MultiInstallationManager
- subreaper.py
- archive_schema_guard.py
- JenkinsPlatformPort
- KubernetesSpawnHealthAdapter
- BrainLifecyclePort
- ._discover
- ._fetch_checks_and_legacy_status
- ._poll_and_stage
- ScheduleCreateRequest
- copy
- ._connect
- .poll_review_feedback_all_installations
- ._process_candidates
- jarvis_ack.py
- ScheduleRepository
- generate_map.py
- agent_session_store.py
- ._extract_context_flags
- CacheControlController
- evaluate_gates
- IncidentAdapterPort
- fermatLayout.ts
- blackboard-mcp.js
- ._drain_once
- cache_control_predicate.py
- token_attribution.py
- kubearchive-mcp.js
- team-chat-mcp.js
- BrainIntrospectionPort
- RedisClient
- GitLabTokenAuth
- communityHulls.ts
- state.js
- journal-mcp.js
- usage-tracker.js
- SpawnPollResult
- _defang_adf_sentinels
- ._triage_and_build_evidence
- _build_active_row
- parseReport.ts
- process-group.js
- K8sNonceSecretAdapter
- .has_reeval_signal
- build_gate_context
- list_shifts
- ArchiveReportWriter
- followup_creation.py
- ._evaluate_health
- ._format_merge_evidence
- generate_event_title
- onboarding_blocks.py
- TimeKeeperObserver
- adf_to_markdown
- ._detect_repetition_collapse
- update_notebook_note
- useWebGLRecovery.ts
- clipboard.ts
- RegNonceSecretPort
- LLMPort
- list_schedules
- stripAnsi.ts
- dex_proxy
- lensAnimator.ts
- DispatchMetrics
- ._wait_for_registration
- ._put_bounded
- refine_instructions
- useChat.ts
- starterChips.ts
- delete_notebook_note
- safeOpen.ts
- estimate_content_tokens
- get_intermediate_tools
- _extract_app_source
- diagnose_rejection
- GateDefinition
- _pred_dispatch_defer
- _pred_hard_strip_defer
- _pred_idle_agent_wait
- _pred_jarvis_wait
- _pred_obs_plateau
- _pred_silent_park
- _pred_unevaluated_close
- _tools_wait_loop

## God Nodes (most connected - your core abstractions)
1. `BlackboardState` - 384 edges
2. `Brain` - 188 edges
3. `ConversationTurn` - 164 edges
4. `PrincipalContext` - 155 edges
5. `EventDocument` - 146 edges
6. `EventRepository` - 109 edges
7. `ToolContext` - 109 edges
8. `GitHubPlatform` - 103 edges
9. `GateContext` - 97 edges
10. `is_tenancy_enforced()` - 94 edges

## Surprising Connections (you probably didn't know these)
- `MemoryTeamsMixin` --uses--> `IAMError`  [INFERRED]
  src/iam/memory_teams_repo.py → src/iam/models.py
- `DashboardWSAdapter` --uses--> `PrincipalContext`  [INFERRED]
  src/adapters/dashboard_ws.py → src/iam/models.py
- `Brain` --uses--> `PrincipalContext`  [INFERRED]
  src/agents/brain.py → src/iam/models.py
- `can_approve_event()` --uses--> `PrincipalContext`  [INFERRED]
  src/auth.py → src/iam/models.py
- `can_slack_user_mutate_event()` --uses--> `PrincipalContext`  [INFERRED]
  src/channels/slack_tenancy.py → src/iam/models.py

## Import Cycles
- 3-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/models.py -> src/auth.py`
- 3-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/runtime.py -> src/auth.py`
- 4-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/authz_tenancy.py -> src/iam/models.py -> src/auth.py`

## Communities (285 total, 140 thin omitted)

### Community 0 - "dependencies.py"
Cohesion: 0.02
Nodes (77): require_authenticated_if_enabled(), get_aligner(), get_architect(), get_argocd_observer(), get_blackboard(), get_developer(), get_kargo_observer(), get_kg_store() (+69 more)

### Community 1 - "PrincipalContext"
Cohesion: 0.03
Nodes (74): register_iam_action_handlers(), _handle_action(), _resolve_and_submit(), resolve_principal(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin() (+66 more)

### Community 2 - "typing"
Cohesion: 0.03
Nodes (38): JobResult, _event_label_value(), _secret_name(), _sanitize_lesson_text(), _get_static_maintainer_emails(), PlatformBreakerStatus, PlatformSnapshot, build_feedback_comment() (+30 more)

### Community 3 - "queue.py"
Cohesion: 0.03
Nodes (88): resolve_lesson_source_team_id(), get_token_meter(), warm_approval_target_binding(), get_archivist(), get_brain(), get_event_observations(), _acquire_hh_poll_lock(), _aligner_candidates() (+80 more)

### Community 4 - "brain.py"
Cohesion: 0.03
Nodes (65): _batch_is_terminal_for_flush(), _build_event_state_tail_block(), _close_unanswered_fc(), _compute_processed_up_to(), _contents_have_pruned_or_decayed(), _is_close_phase_fc(), _is_external_input_turn(), _is_participant_turn() (+57 more)

### Community 5 - "ConversationTurn"
Cohesion: 0.04
Nodes (61): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn() (+53 more)

### Community 7 - "auth.py"
Cohesion: 0.04
Nodes (59): _expired_principal(), _strip_expired_roles(), approval_denial_detail(), can_append_message(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user() (+51 more)

### Community 8 - "main.py"
Cohesion: 0.03
Nodes (47): AgentSessionStore, _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_reg_lock(), _heartbeat() (+39 more)

### Community 9 - "client.ts"
Cohesion: 0.03
Nodes (100): ApiError, applyLessons(), approveEvent(), closeEvent(), correctMemory(), createKnowledge(), createLesson(), createSchedule() (+92 more)

### Community 11 - "blackboard.py"
Cohesion: 0.04
Nodes (36): AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ArchitectureEvent, ChatRequest, ChatResponse, EventInput (+28 more)

### Community 12 - "infer_tenant_stamp"
Cohesion: 0.05
Nodes (38): _degraded_allowed(), resolve_slack_followup_stamp(), can_slack_user_mutate_event(), filter_slack_events_for_user(), resolve_slack_intake_stamp(), resolve_chat_stamp(), resolve_followup_stamp(), _can_access() (+30 more)

### Community 13 - "SlackChannel"
Cohesion: 0.05
Nodes (6): spawn_event_namer_task(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel, resolve_slack_target_channel(), fallback_title()

### Community 14 - "gemini_client.py"
Cohesion: 0.05
Nodes (28): get_cache_control_controller(), build_extra_body(), is_unsupported_cache_control_error(), _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _close_or_pad_pending_fc() (+20 more)

### Community 16 - "api/types.ts"
Cohesion: 0.03
Nodes (78): DEFAULT_LOGIN_DISCLAIMER, fetchMyPendingRequests(), patchMyPreferences(), submitOnboarding(), AdminSource, Agent, AppNode, ApprovalBinding (+70 more)

### Community 17 - "llm/__init__.py"
Cohesion: 0.04
Nodes (14): ClaudeAdapter, get_cache_control_controller(), _parse_ceiling_ratio(), QuotaPoolRegistry, reset_quota_registry(), _parse_priority_aging_sec(), QuotaExhaustedError, QuotaTracker (+6 more)

### Community 18 - "IAMNotFoundError"
Cohesion: 0.06
Nodes (13): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, IAMNotFoundError, ResourceAlreadyBoundError (+5 more)

### Community 19 - "tool_gates.py"
Cohesion: 0.05
Nodes (76): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+68 more)

### Community 20 - "Headhunter"
Cohesion: 0.05
Nodes (7): Headhunter, _on_gh_phase_b_settled(), _iref(), _try_queue_issue(), _on_gl_phase_b_settled(), HeadhunterOperationError, redact_error_text()

### Community 21 - "._run_agent_task"
Cohesion: 0.06
Nodes (13): on_huddle(), on_progress(), _persist_session(), on_huddle(), on_progress(), _event_token_tenant(), _is_automated_nudge(), _sanitize_error_text() (+5 more)

### Community 22 - "GitLabPlatform"
Cohesion: 0.05
Nodes (5): _get_allowed_mention_authors(), GitLabPlatform, _parse_ts_epoch(), _valid_positive_int(), PlatformQueueItem

### Community 23 - "archive_item.py"
Cohesion: 0.05
Nodes (11): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient(), ArchiveItemProcessor (+3 more)

### Community 24 - "credentials.js"
Cohesion: 0.07
Nodes (65): resolveCommand(), writeAgyMcpServer(), writeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens() (+57 more)

### Community 25 - "handlers_integration.py"
Cohesion: 0.05
Nodes (37): _check_jira_event_binding(), _extract_raw_attachment_markdown(), _extract_raw_attachment_markdown_with_meta(), _get_jira_reporter(), handle_attach_jira_file(), handle_comment_jira_issue(), handle_fetch_jira_issue(), handle_refresh_github_context() (+29 more)

### Community 26 - "App.tsx"
Cohesion: 0.03
Nodes (17): setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AuthConfig, App(), AuthCallbackHandler(), CortexDevPage (+9 more)

### Community 27 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (24): IAMDatabaseUnavailableError, TeamMembershipClaim, IAMDatabasePool, _init_conn(), GroupSyncSnapshot, UserRecord, validate_admin_demotion(), count_pending_inbox() (+16 more)

### Community 28 - "useQueue.ts"
Cohesion: 0.06
Nodes (61): bulkDeleteObservations(), deleteObservation(), getActiveEvents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getEventObservations(), getEvents() (+53 more)

### Community 29 - "AgentRegistry"
Cohesion: 0.06
Nodes (10): AgentConnection, AgentRegistry, _get_by_id_internal(), _handle_wake_register(), _build_prompt(), consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent() (+2 more)

### Community 31 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 33 - "._process_with_llm"
Cohesion: 0.04
Nodes (10): _BatchContext, _drain_recall_pulses(), _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes() (+2 more)

### Community 34 - "formatter.py"
Cohesion: 0.06
Nodes (31): _bound_context(), build_binding_context_blocks(), build_frozen_binding_context_blocks(), _esc(), _safe_url(), _target_link(), build_approval_blocks(), build_writein_modal() (+23 more)

### Community 35 - "AssistanceRequestRecord"
Cohesion: 0.07
Nodes (21): MemoryOnboardingMixin, DecisionOutcome, IamNotifierPort, AssistanceRequestRecord, JoinRequestRecord, get_assistance_request(), get_join_request(), list_platform_admin_emails() (+13 more)

### Community 36 - "iam.ts"
Cohesion: 0.06
Nodes (52): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+44 more)

### Community 37 - "live_api_adapter.py"
Cohesion: 0.07
Nodes (23): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, handle_google_web_search(), get_quota_tracker() (+15 more)

### Community 38 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 39 - "slack.py"
Cohesion: 0.06
Nodes (22): build_onboarding_home_tab_view(), table_block_to_code_block(), build_onboarding_cta_blocks(), admit_slack_user(), _safe_stash(), _PlanDecision, handle_app_home_opened(), handle_app_mention() (+14 more)

### Community 40 - "nightwatcher.py"
Cohesion: 0.07
Nodes (24): PulseContext, ShiftIncident, ShiftInvestigation, _describe_stream_timeout_failure(), build_extend_tool(), build_report_tool(), build_summary_tool(), _env_float() (+16 more)

### Community 41 - "ArchiveTenantFilter"
Cohesion: 0.04
Nodes (6): PgReportArchiveRepository, ArchiveTenantFilter, CortexRepository, EscalationRepository, EventArchiveRepository, ReportArchiveRepository

### Community 42 - "archive_repo_memory.py"
Cohesion: 0.08
Nodes (13): keyset_rows(), OutageSwitch, InMemoryEventArchiveRepository, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key(), sanitize_archive_payload() (+5 more)

### Community 43 - "archive_models.py"
Cohesion: 0.07
Nodes (11): ArchiveBreaker, bulk_read_scope(), in_bulk_read(), is_soft_failure(), ArchiveUnavailableError, cold_tier_ready(), is_archive_unavailable(), is_saturated() (+3 more)

### Community 45 - "slack_onboarding.py"
Cohesion: 0.10
Nodes (14): parse_onboarding_view_state(), register_onboarding_handlers(), _handle_view(), DuplicatePendingRequestError, IAMValidationError, normalize_vcs_username(), OnboardingInput, OnboardingResult (+6 more)

### Community 46 - "archive_relief.py"
Cohesion: 0.07
Nodes (8): ArchiveAlertEvaluator, IntervalGate, memory_ratio(), MemoryRelief, relief_attempts(), ZsetKeysetCursor, _missing(), trim_index()

### Community 47 - "ws-client.js"
Cohesion: 0.07
Nodes (39): is429Error(), abortPendingWake(), buildRegisterPayload(), clearIdleTimer(), computeBackstopMs(), crypto, {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument } (+31 more)

### Community 48 - "Service"
Cohesion: 0.06
Nodes (3): Service, get_topology(), calculate_health_from_argocd()

### Community 49 - "Any"
Cohesion: 0.09
Nodes (22): _build_active_overlay(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _collect_turn_overlay_part(), _extract_accepted_domain(), _extract_accepted_phase() (+14 more)

### Community 50 - "storage-recycler.js"
Cohesion: 0.07
Nodes (38): withTaskStorage(), MAX_TASK_WALL_MS, parsePositiveInt(), parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS (+30 more)

### Community 51 - ".start_event_loop"
Cohesion: 0.06
Nodes (6): get_infra_notify(), set_flow_collector(), PollFn, _QueueEntry, StateWatcher, _Subscription

### Community 52 - "archive_repo_pg.py"
Cohesion: 0.06
Nodes (10): ArchiveCorruptError, build_summary_json(), _evidence(), build_upsert_args(), decode_event_doc(), PgEventArchiveRepository, sanitize_col(), ensure_schema() (+2 more)

### Community 53 - "Any"
Cohesion: 0.06
Nodes (4): _match(), _is_valid_token_delta(), persist_hourly_token_usage_to_redis(), _sanitize_hourly_field_part()

### Community 54 - "TaskTokenRedisAdapter"
Cohesion: 0.10
Nodes (9): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter (+1 more)

### Community 55 - "Any"
Cohesion: 0.08
Nodes (8): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _process_issue(), VcsContext, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 56 - "lifespan.py"
Cohesion: 0.09
Nodes (17): invalidate_binding_cache(), collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop() (+9 more)

### Community 57 - "math"
Cohesion: 0.08
Nodes (18): _safe_seconds(), make_token_flusher(), _flush_tokens(), run_loop(), touch_health(), build(), _loop(), main() (+10 more)

### Community 59 - "IAMRepositoryPort"
Cohesion: 0.06
Nodes (3): AuthzCachePort, GroupProviderPort, IAMRepositoryPort

### Community 60 - "handlers_state.py"
Cohesion: 0.08
Nodes (16): find_unreturned_routed_agents(), normalize_gitlab_host(), _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha(), is_stale_verification_gitlab_mirror(), _is_vcs_backed_event(), resolve_live_head_sha() (+8 more)

### Community 61 - "WorkspaceScopeContext.tsx"
Cohesion: 0.10
Nodes (30): getWSAuthFailureCallback(), ScheduleItem, setScopeHeaderGetter(), WorkspaceScope, AuthGate(), UseWorkspaceShortcutsOptions, useAuth(), MessageHandler (+22 more)

### Community 62 - "AgentClient"
Cohesion: 0.07
Nodes (4): Architect, AgentClient, Developer, SysAdmin

### Community 63 - "VcsPlatformPort"
Cohesion: 0.07
Nodes (3): _get_canonical_or_alias(), VcsWorkItem, VcsPlatformPort

### Community 64 - "slack_approvals.py"
Cohesion: 0.11
Nodes (17): get_user_from_slack(), _md_to_mrkdwn(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error() (+9 more)

### Community 65 - "build_obs_point_pred"
Cohesion: 0.06
Nodes (11): render_pdf(), build_obs_point_pred(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report() (+3 more)

### Community 67 - "KnowledgeGraphStore"
Cohesion: 0.11
Nodes (8): get_graph_context(), translate_to_lookups(), _acquire(), _acquire_public_slot(), _close_pool(), KnowledgeGraphStore, _resolve_kg_connect_args(), _with_timeout()

### Community 68 - "slack_iam_blocks.py"
Cohesion: 0.12
Nodes (10): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note() (+2 more)

### Community 69 - "dispatch.py"
Cohesion: 0.10
Nodes (15): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled(), parse_tpm_limit() (+7 more)

### Community 70 - "archive_sweeper.py"
Cohesion: 0.10
Nodes (12): stored_copy_matches(), _accepts_param(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1(), warm_copy_confirmed(), cheap_candidates() (+4 more)

### Community 71 - "LiveAPIAdapter"
Cohesion: 0.08
Nodes (4): _build_skill_refs(), _is_private_event(), LiveAPIAdapter, strip_stabilization_wake_prefix()

### Community 72 - "NightwatcherObserver"
Cohesion: 0.09
Nodes (7): ShiftReport, _append_user_turn(), _count_failed_clusters(), _env_int(), NightwatcherObserver, _finalize_analysis_handover(), _sanitize_single_line()

### Community 73 - "useCortexData.ts"
Cohesion: 0.09
Nodes (32): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getRecentPulses(), ActiveEvent, CognitiveTopologyResponse, EventSource, MergeGraphInput (+24 more)

### Community 75 - "archive_cold_tier.py"
Cohesion: 0.10
Nodes (8): NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), journal_event_ids(), prefetch_journal_stamps(), ColdLookupResult

### Community 76 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 77 - "ColdLookupStatus"
Cohesion: 0.13
Nodes (13): clear_deep(), reschedule_or_dead(), safe_cold_get(), ColdLookupStatus, ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep(), next_outage_backoff() (+5 more)

### Community 79 - "utils/__init__.py"
Cohesion: 0.09
Nodes (13): _resolve_maintainer_enum(), CIAnalysis, _esc(), _esc_join(), event_to_markdown(), get_github_auth(), _dedupe(), _extract_evidence_maintainer_emails() (+5 more)

### Community 80 - "OpsStateContext.tsx"
Cohesion: 0.09
Nodes (26): dispatchOpsError(), generateObservationsReport(), getAgents(), getKargoStages(), notifyOnboardingRequired(), AgentRegistryEntry, ApprovalErrorKind, KargoStageStatus (+18 more)

### Community 82 - "planState.ts"
Cohesion: 0.11
Nodes (25): ConversationTurn, DiffFile, DiffHunk, DiffLine, isFileHeaderAt(), parseUnifiedDiff(), DeferCountdownState, useDeferCountdown() (+17 more)

### Community 83 - "knowledge_graph.py"
Cohesion: 0.10
Nodes (12): _buffer_recall_pulses(), _init_tool_names(), _recall_hits_to_pulses(), _safe_bb_call(), _strip_tool_names(), _clean_neuron_id(), _format_graph_context(), _append_entity_lines() (+4 more)

### Community 84 - "jira.py"
Cohesion: 0.13
Nodes (11): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+3 more)

### Community 85 - "repo_teams.py"
Cohesion: 0.13
Nodes (14): TeamRecord, append_audit_log(), ensure_team(), get_team(), list_teams(), reconcile_idp_memberships(), create_team(), delete_team() (+6 more)

### Community 86 - "graphMerge.ts"
Cohesion: 0.09
Nodes (19): TopologyCommunity, buildMergedGraphData(), computeActiveEventRadius(), CortexView, EXEC_TYPES, formatCommunityLabel(), getNeuronColor(), getNeuronSize() (+11 more)

### Community 87 - "DashboardWSAdapter"
Cohesion: 0.18
Nodes (3): DashboardWSAdapter, _split_bindings(), prompt_display_name()

### Community 88 - "catalog-skills.js"
Cohesion: 0.10
Nodes (19): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+11 more)

### Community 89 - "attachments.py"
Cohesion: 0.16
Nodes (17): _parse_ws_attachments(), TurnAttachment, AttachmentValidationError, _data_url(), enforce_event_attachment_budget(), is_credential_file(), _kind(), sanitize_attachment_filename() (+9 more)

### Community 90 - "fileAttachments.ts"
Cohesion: 0.11
Nodes (25): useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT, CRED_EXTS, encoder (+17 more)

### Community 91 - "VectorStore"
Cohesion: 0.10
Nodes (3): _decode_cursor(), _encode_cursor(), VectorStore

### Community 93 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 94 - "reconcile.py"
Cohesion: 0.14
Nodes (11): sanitize_redis_port(), generate_phase_tool_map(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers() (+3 more)

### Community 95 - "graphSync.ts"
Cohesion: 0.13
Nodes (20): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+12 more)

### Community 98 - "FlowCollector"
Cohesion: 0.10
Nodes (4): FlowSnapshot, default_redis_health(), FlowCollector, HourlyTokenRetryBuffer

### Community 101 - "types.py"
Cohesion: 0.10
Nodes (12): _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), is_positive_finite_timeout(), parse_timeout_env(), _patch_enum_fields(), process_stream_call_syntax_buffer(), resolve_stream_timeouts() (+4 more)

### Community 105 - "._cleanup_stale_events"
Cohesion: 0.08
Nodes (9): _clear_recall_emitted(), _clear_recall_pulses(), _count_trailing_brain_turns(), _find_unanswered_user_park(), _has_non_user_turns(), _parse_positive_int_env(), _resume_config(), _with_recall_cleanup() (+1 more)

### Community 109 - "cli-setup.js"
Cohesion: 0.11
Nodes (21): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+13 more)

### Community 110 - "._create_system_review_event"
Cohesion: 0.14
Nodes (8): _find_wait_turn(), _format_event_summary_prefix(), _is_event_closed_or_missing(), _is_jarvis_visible(), _is_numeric_timestamp(), _normalize_status(), _resolve_user_wait_state(), _sanitize_inline_text()

### Community 111 - "ReflexSearcher"
Cohesion: 0.09
Nodes (3): _cancel_reflex_searcher(), ReflexSearcher, SentenceChunker

### Community 112 - "claude-guard.js"
Cohesion: 0.14
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 113 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 116 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 118 - "handlers_cross_event.py"
Cohesion: 0.15
Nodes (10): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), can_cross_event_mutate(), _check_cross_event(), _clean_part(), _event_source() (+2 more)

### Community 119 - "_sanitize_analysis_text"
Cohesion: 0.11
Nodes (11): _annotation_replace(), _strip_pipeline_annotations(), _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail() (+3 more)

### Community 121 - "ActiveStreamsContext.tsx"
Cohesion: 0.19
Nodes (15): ActiveStreamsProvider(), ActiveStreamsContext, ActiveStreamsState, DEFAULT_ACTIVE_STREAMS, useWSReconnect(), useActiveEvents(), useQueueInvalidation(), ActiveStream (+7 more)

### Community 122 - "http-handler.js"
Cohesion: 0.13
Nodes (17): { AGENT_CLI, AGENT_MODEL, DEFAULT_WORK_DIR, PORT, BRAIN_HTTP_URL, EVENT_ID }, { claudeMergeGuard }, { executeCLI }, fs, {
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
}, http, isBrainTarget(), isLoopbackAddress() (+9 more)

### Community 123 - "vcs-mcp.js"
Cohesion: 0.10
Nodes (8): gh, GH_PR, gl, GL_MR, HANDLERS, { isPlainObj, hasOwn, redactTokens }, readline, TOOLS

### Community 124 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 127 - "observers/kargo.py"
Cohesion: 0.19
Nodes (7): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s()

### Community 128 - "orbitalPhysics.ts"
Cohesion: 0.18
Nodes (17): CommunitySeed, computeCommunityMotion(), computeNodeHome(), finiteOr(), getWorldRestPositions(), hashPhase(), isBeltCommunity(), isSimulatedNode() (+9 more)

### Community 129 - "agents/__init__.py"
Cohesion: 0.13
Nodes (5): _check_security(), __getattr__(), safe_execution(), wrapper(), SecurityError

### Community 130 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 131 - "ws_tenancy.py"
Cohesion: 0.18
Nodes (6): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession

### Community 132 - "._feedback_reject_reason"
Cohesion: 0.13
Nodes (7): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _mention_pattern(), _review_ignore_logins(), _review_trusted_associations()

### Community 135 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 137 - "graph/types.ts"
Cohesion: 0.21
Nodes (13): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+5 more)

### Community 138 - "jenkins-mcp.js"
Cohesion: 0.24
Nodes (16): fetchBuildParameters(), handleLine(), handleToolCall(), https, httpsGetJson(), JENKINS_URL, jenkinsGetBuildStatus(), jenkinsGetRecentBuilds() (+8 more)

### Community 139 - "slack_signing.py"
Cohesion: 0.24
Nodes (8): _handle_open(), derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token(), verify_card_token(), verify_onboarding_token(), _verify_token()

### Community 142 - "approval_decision.py"
Cohesion: 0.20
Nodes (7): execute_approval_decision(), ApprovalDecisionOutcome, build_approval_resolution_and_turn(), resolve_selected_option(), should_check_vcs_drift(), ApprovalDriftResult, check_approval_sha_drift()

### Community 143 - "token_meter.py"
Cohesion: 0.16
Nodes (4): normalize_model_id(), BoundedModelCounter, record_and_log_token_usage(), _sanitize_log_field()

### Community 148 - "subreaper.py"
Cohesion: 0.18
Nodes (6): handler(), main(), setup_subreaper(), install(), _make_hook(), restore()

### Community 149 - "archive_schema_guard.py"
Cohesion: 0.16
Nodes (3): is_missing_schema(), missing_schema_sqlstate(), SchemaGuard

### Community 150 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 158 - "copy"
Cohesion: 0.37
Nodes (9): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+1 more)

### Community 163 - "jarvis_ack.py"
Cohesion: 0.20
Nodes (6): _pred_jarvis_response(), is_jarvis_acknowledgment(), is_stabilization_wake(), is_turn_jarvis_ack_or_wake(), is_turn_stabilization_wake(), _turn_field()

### Community 165 - "generate_map.py"
Cohesion: 0.19
Nodes (5): _enumerate_gates(), _GateInfo, _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 166 - "agent_session_store.py"
Cohesion: 0.23
Nodes (4): AgentSession, _maybe_await(), _norm_opt(), _norm_scope()

### Community 167 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 169 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 170 - "IncidentAdapterPort"
Cohesion: 0.15
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 171 - "fermatLayout.ts"
Cohesion: 0.24
Nodes (12): computeFermatLayout(), DUST_BELT_INNER_R, DUST_BELT_OUTER_R, hashUnitSigned(), layoutNebulae(), layoutOrbit(), MAX_ORBIT_DISCS, ORBIT_EVEN_TIER_R (+4 more)

### Community 172 - "blackboard-mcp.js"
Cohesion: 0.23
Nodes (8): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS

### Community 175 - "cache_control_predicate.py"
Cohesion: 0.21
Nodes (5): _parse_ttl(), resolve_mode(), resolve_policy(), resolve_ttl_bounds(), normalize_location()

### Community 176 - "token_attribution.py"
Cohesion: 0.21
Nodes (3): BoundedTeamCounter, normalize_team_id(), _zero_bucket()

### Community 177 - "kubearchive-mcp.js"
Cohesion: 0.22
Nodes (7): enc(), handleToolCall(), https, httpsGet(), readline, rl, TOOLS

### Community 178 - "team-chat-mcp.js"
Cohesion: 0.27
Nodes (9): ALL_TOOLS, getTools(), handleToolCall(), http, httpGet(), httpPost(), readline, rl (+1 more)

### Community 183 - "communityHulls.ts"
Cohesion: 0.22
Nodes (8): createCachedBucketHullComputer(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), NebulaParticle, nebulaParticleCache, CommunityHull, Point2D

### Community 184 - "state.js"
Cohesion: 0.22
Nodes (8): redactDiagnosticText(), { AGENT_ROLE }, _blackboardTurns, _inboundMessages, { redactDiagnosticText }, sanitizePoisonReason(), _taskTokens, _teammateMessages

### Community 185 - "journal-mcp.js"
Cohesion: 0.22
Nodes (6): handleToolCall(), http, httpGet(), readline, rl, TOOLS

### Community 186 - "usage-tracker.js"
Cohesion: 0.31
Nodes (8): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), normalizeUsage(), USAGE_FIELDS

### Community 191 - "_build_active_row"
Cohesion: 0.20
Nodes (5): _build_active_row(), _defer_timeline_fields(), _has_active_subscription(), _serialize_evidence(), _serialize_summary_row()

### Community 192 - "parseReport.ts"
Cohesion: 0.24
Nodes (9): JournalEntry, KNOWN_SECTIONS, ParsedReport, ParsedSection, ParsedTurn, parseJournal(), parseReportMarkdown(), parseTurns() (+1 more)

### Community 193 - "process-group.js"
Cohesion: 0.44
Nodes (8): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn()

### Community 197 - "build_gate_context"
Cohesion: 0.22
Nodes (4): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index()

### Community 200 - "followup_creation.py"
Cohesion: 0.36
Nodes (3): _age_str(), build_followup_context(), build_followup_turns()

### Community 203 - "._format_merge_evidence"
Cohesion: 0.36
Nodes (4): _is_container_terminated(), _is_fence_close(), _match_fence_open(), _prefix_tokens()

### Community 204 - "generate_event_title"
Cohesion: 0.29
Nodes (3): generate_event_title(), get_adapter(), _get_semaphore()

### Community 206 - "onboarding_blocks.py"
Cohesion: 0.54
Nodes (4): build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 209 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 214 - "useWebGLRecovery.ts"
Cohesion: 0.38
Nodes (6): probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS, STABLE_RESET_MS, useWebGLRecovery()

### Community 215 - "clipboard.ts"
Cohesion: 0.43
Nodes (6): ANSI_SEQUENCES, CLIPBOARD_UNSAFE_CHARS, copyLogLines(), sanitizeClipboardLog(), sanitizeClipboardText(), stripAnsiSequences()

### Community 225 - "stripAnsi.ts"
Cohesion: 0.40
Nodes (4): annotationReplacer(), PIPELINE_ANNOTATION_RE, REDACTION_TRIGGER_KEYWORDS, stripJenkinsNoise()

### Community 234 - "useChat.ts"
Cohesion: 0.60
Nodes (4): createChatEvent(), TurnAttachment, ChatParams, useChat()

### Community 242 - "safeOpen.ts"
Cohesion: 0.83
Nodes (3): parseHttpUrl(), safeHttpUrl(), safeOpen()

## Knowledge Gaps
- **140 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `dependencies.py`, `typing`, `queue.py`, `brain.py`, `ConversationTurn`, `auth.py`, `main.py`, `.clear_github_pr_feedback_cap_notified`, `Brain`, `blackboard.py`, `infer_tenant_stamp`, `.count_user_schedules`, `.get_all_gitlab_mr_shas`, `EventRepository`, `.get_handoff_reports`, `.get_or_set_github_review_response_watermark`, `.get_proposals`, `.get_shadow_interventions`, `.get_waiting_approval_events`, `.get_wakeup_sha`, `.mark_feedback_note_sent`, `archive_item.py`, `.mark_github_pr_feedback_cap_notified`, `.persist_flow_snapshot`, `.request_deep_memory_rebuild`, `.requeue_inflight`, `.set_jenkins_last_alerted_build`, `._validate_gitlab_ids`, `EventDocument`, `.stage_escalation`, `.toggle_schedule`, `.update_service_argocd_status`, `.update_service_discovery`, `ScheduleRepository`, `live_api_adapter.py`, `slack.py`, `nightwatcher.py`, `archive_relief.py`, `Service`, `Any`, `math`, `_build_active_row`, `build_obs_point_pred`, `list_shifts`, `LiveAPIAdapter`, `ArchiveReportWriter`, `archive_sweeper.py`, `NightwatcherObserver`, `archive_cold_tier.py`, `ColdLookupStatus`, `._update_event_vcs_context`, `jira.py`, `update_notebook_note`, `DashboardWSAdapter`, `attachments.py`, `BrainSkillLoader`, `list_schedules`, `._restage_pending_signal`, `._stage_pending_signal`, `FlowCollector`, `._count_pending`, `.is_github_pr_feedback_seen`, `delete_notebook_note`, `.cleanup_stale_services`, `._commit_pending_signal`, `.drain_notes`, `PulseBatch`, `.get_edge_metadata`, `HeadhunterJira`, `observers/kargo.py`?**
  _High betweenness centrality (0.091) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `dependencies.py` be split into smaller, more focused modules?**
  _Cohesion score 0.021303924173974666 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `dependencies.py`, `PrincipalContext`, `typing`, `agents/__init__.py`, `brain.py`, `ConversationTurn`, `BlackboardState`, `auth.py`, `main.py`, `blackboard.py`, `infer_tenant_stamp`, `._run_agent_task`, `BrainLifecyclePort`, `EventDocument`, `._process_with_llm`, `ReconcileScheduler`, `._extract_context_flags`, `slack.py`, `Any`, `.start_event_loop`, `Any`, `._resolve_llm_params`, `._format_merge_evidence`, `IdleTimeoutManager`, `utils/__init__.py`, `._detect_repetition_collapse`, `knowledge_graph.py`, `DashboardWSAdapter`, `attachments.py`, `BrainSkillLoader`, `FlowCollector`, `._cleanup_stale_events`, `ReflexSearcher`, `PulseBatch`, `JarvisPeerPort`?**
  _High betweenness centrality (0.055) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `PrincipalContext` be split into smaller, more focused modules?**
  _Cohesion score 0.03174083769633508 - nodes in this community are weakly interconnected._
- **Why does `EventDocument` connect `EventDocument` to `typing`, `queue.py`, `brain.py`, `ConversationTurn`, `BlackboardState`, `Brain`, `blackboard.py`, `EventRepository`, `tool_gates.py`, `._run_agent_task`, `archive_item.py`, `ScheduleCreateRequest`, `copy`, `Archivist`, `._process_with_llm`, `formatter.py`, `live_api_adapter.py`, `._extract_context_flags`, `ArchiveTenantFilter`, `archive_repo_memory.py`, `Service`, `Any`, `archive_repo_pg.py`, `VcsPlatformPort`, `_build_active_row`, `archive_sweeper.py`, `._format_merge_evidence`, `archive_cold_tier.py`, `utils/__init__.py`, `._update_event_vcs_context`, `knowledge_graph.py`, `._cleanup_stale_events`, `._create_system_review_event`, `record_token_usage`?**
  _High betweenness centrality (0.043) - this node is a cross-community bridge._