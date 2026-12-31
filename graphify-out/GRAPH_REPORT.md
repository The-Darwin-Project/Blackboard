# Graph Report - Blackboard  (2026-12-31)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8000 nodes · 20719 edges · 231 communities (156 shown, 75 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 1798 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `504789d0`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- PrincipalContext
- typing
- auth.py
- Brain
- blackboard.py
- queue.py
- ConversationTurn
- GitHubPlatform
- iam/models.py
- GitLabPlatform
- is_tenancy_enforced
- client.ts
- IAMDatabasePool
- tool_gates.py
- brain.py
- Headhunter
- handlers_integration.py
- AssistanceRequestRecord
- EventRepository
- main.py
- normalize_email
- gemini_client.py
- App.tsx
- Archivist
- api/types.ts
- EventDocument
- credentials.js
- DashboardWSAdapter
- EventEvidence
- .start_event_loop
- iam_teams.py
- WorkspaceScopeContext.tsx
- nightwatcher.py
- ._process_with_llm
- cli-executor.js
- Any
- Any
- agents/__init__.py
- iam.ts
- KnowledgeGraphStore
- _run
- handlers_lookup.py
- agent_ws_handler.py
- _BrainToolContext
- SlackChannel
- ws-client.js
- ClaudeAdapter
- build
- KargoObserver
- record_token_usage
- ._poll_pr_feedback
- storage-recycler.js
- token_meter.py
- EphemeralProvisioner
- formatter.py
- ArchiveTenantFilter
- llm/__init__.py
- Any
- IAMRepositoryPort
- ZsetKeysetCursor
- context_parts.py
- archive_rebuild_cursor.py
- is_valid_jira_key
- TaskTokenRedisAdapter
- LiveAPIAdapter
- approval_blocks.py
- AgentRegistry
- NightwatcherObserver
- cache.py
- archive_repo_memory.py
- archive_repo_pg.py
- graphMerge.ts
- dispatch.py
- BrainLifecyclePort
- OpsStateContext.tsx
- observations_mgmt.py
- KubernetesSpawnHealthAdapter
- ArchiveDatabasePool
- Aligner
- useCortexData.ts
- planState.ts
- attachments.py
- http-handler.js
- chat.py
- fileAttachments.ts
- graphSync.ts
- jira.py
- RedisClient
- ArgoCDObserver
- TokenUsage
- llm_error_classifier.py
- StateWatcher
- ref_react
- HeadhunterCircuitBreaker
- useQueue.ts
- archive_sweeper.py
- slack.py
- JenkinsAdapter
- VectorStore
- PlatformBreakerStatus
- HeadhunterJira
- TokenMeter
- SlackAccessGate
- claude-guard.js
- BrainSkillLoader
- reconcile.py
- PulseBatch
- ReflexSearcher
- SlackIamNotifier
- archive_reports_pg.py
- AsyncGitHubClient
- GitHubAppAuth
- cli-setup.js
- _sanitize_analysis_text
- ._poll_and_stage
- ._create_system_review_event
- JenkinsObserver
- types.py
- slack_approvals.py
- ColdReadTier
- vcs-mcp.js
- topology_assembler.py
- ._publish_home_tab
- archivist_worker.py
- catalog-skills.js
- JiraIncidentAdapter
- create_adapter
- slack_iam_blocks.py
- create_schedule
- orbitalPhysics.ts
- archive_models.py
- archive_item.py
- ObservationRepository
- graph/types.ts
- jenkins-mcp.js
- AgentSessionStore
- ._cleanup_stale_events
- ._authorize_plan_decision
- subreaper.py
- OIDCKeyAdapter
- MultiInstallationManager
- JenkinsPlatformPort
- ._discover
- build_onboarding_cta_blocks
- ScheduleCreateRequest
- resolve_live_head_sha
- generate_map.py
- ._connect
- _defang_adf_sentinels
- jarvis_ack.py
- archive_pool.py
- ._extract_context_flags
- CacheControlController
- build_gate_context
- evaluate_gates
- IdleTimeoutManager
- archive_cold_tier.py
- ._process_candidates
- archive_tenant_filter.py
- fermatLayout.ts
- blackboard-mcp.js
- kubearchive-mcp.js
- team-chat-mcp.js
- usage-tracker.js
- format_evidence_decay_reference
- K8sNonceSecretAdapter
- ._latest_bot_comment
- tenant_tail.py
- BrainIntrospectionPort
- GitLabTokenAuth
- communityHulls.ts
- state.js
- journal-mcp.js
- ._triage_and_build_evidence
- ._clear_recovered_group_flags
- archive_worker_status.py
- parseReport.ts
- SchemaGuard
- process-group.js
- handlers_verification.py
- _get_canonical_or_alias
- ArchiveReportWriter
- overlayStack.ts
- adf_to_markdown
- ._detect_repetition_collapse
- update_notebook_note
- useWebGLRecovery.ts
- clipboard.ts
- io
- ._extract_bot_instructions
- _compute_processed_up_to
- TimeKeeperObserver
- OIDCKeyPrewarmMiddleware
- stripAnsi.ts
- dex_proxy
- lensAnimator.ts
- toggle_schedule
- useChat.ts
- starterChips.ts
- _patch_enum_fields
- WorkerStatusReporter
- safeOpen.ts

## God Nodes (most connected - your core abstractions)
1. `BlackboardState` - 389 edges
2. `Brain` - 188 edges
3. `ConversationTurn` - 164 edges
4. `PrincipalContext` - 155 edges
5. `EventDocument` - 146 edges
6. `ToolContext` - 110 edges
7. `EventRepository` - 109 edges
8. `GitHubPlatform` - 103 edges
9. `GateContext` - 97 edges
10. `is_tenancy_enforced()` - 94 edges

## Surprising Connections (you probably didn't know these)
- `FlowCollector` --uses--> `FlowSnapshot`  [INFERRED]
  src/observers/flow_collector.py → src/models.py
- `get_flow_history()` --uses--> `FlowSnapshot`  [INFERRED]
  src/routes/flow.py → src/models.py
- `DashboardWSAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/dashboard_ws.py → src/state/blackboard.py
- `LiveAPIAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/live_api_adapter.py → src/state/blackboard.py
- `Brain` --uses--> `BlackboardState`  [INFERRED]
  src/agents/brain.py → src/state/blackboard.py

## Import Cycles
- 3-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/models.py -> src/auth.py`
- 3-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/runtime.py -> src/auth.py`
- 4-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/authz_tenancy.py -> src/iam/models.py -> src/auth.py`

## Communities (231 total, 75 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (12): _filter_journal_entries_for_caller(), FlowSnapshot, get_event_document(), delete_notebook_note(), _fetch_live_active_events(), get_event_report(), get_shift_detail(), list_shifts() (+4 more)

### Community 1 - "PrincipalContext"
Cohesion: 0.02
Nodes (79): get_token_meter(), require_authenticated_if_enabled(), get_blackboard(), get_kg_store(), get_pulse_tracker(), extract_requested_scope(), is_verified_global_task_token_for_event(), PrincipalContext (+71 more)

### Community 2 - "typing"
Cohesion: 0.03
Nodes (32): _closed_statuses(), _closed_statuses_with_flag(), _secret_name(), _sanitize_lesson_text(), build_feedback_comment(), _redact_bearer(), _safe_int(), _sanitize_vcs_text() (+24 more)

### Community 3 - "auth.py"
Cohesion: 0.03
Nodes (68): approval_denial_detail(), can_append_message(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request() (+60 more)

### Community 4 - "Brain"
Cohesion: 0.03
Nodes (11): Brain, on_huddle(), on_progress(), _persist_session(), on_huddle(), on_progress(), _is_automated_nudge(), _sanitize_error_text() (+3 more)

### Community 5 - "blackboard.py"
Cohesion: 0.02
Nodes (40): AppNode, ApprovalCommitResult, ApprovalOption, ArchitectureEvent, ChatRequest, ChatResponse, ConversationMessage, EventInput (+32 more)

### Community 6 - "queue.py"
Cohesion: 0.03
Nodes (74): resolve_lesson_source_team_id(), get_archivist(), _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items(), apply_lessons(), ApproveRequest, _archive_external() (+66 more)

### Community 7 - "ConversationTurn"
Cohesion: 0.04
Nodes (58): emit_tool_result(), _coerce_turn_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled() (+50 more)

### Community 8 - "GitHubPlatform"
Cohesion: 0.02
Nodes (6): _get_static_maintainer_emails(), GitHubPlatform, _add_fail(), _poll_one(), _poll_one(), BoolOutcome

### Community 9 - "iam/models.py"
Cohesion: 0.04
Nodes (52): register_iam_action_handlers(), _handle_action(), _resolve_and_submit(), require_iam_enabled(), AdminGuardrailError, IAMDatabaseUnavailableError, IAMError, IAMForbiddenError (+44 more)

### Community 10 - "GitLabPlatform"
Cohesion: 0.04
Nodes (7): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 11 - "is_tenancy_enforced"
Cohesion: 0.04
Nodes (43): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, _degraded_allowed(), resolve_slack_followup_stamp() (+35 more)

### Community 12 - "client.ts"
Cohesion: 0.03
Nodes (98): ApiError, applyLessons(), approveEvent(), closeEvent(), correctMemory(), createKnowledge(), createLesson(), createSchedule() (+90 more)

### Community 13 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (51): DuplicatePendingRequestError, IAMNotFoundError, TeamMembershipClaim, IAMDatabasePool, _init_conn(), TeamRecord, append_audit_log(), count_pending_inbox() (+43 more)

### Community 14 - "tool_gates.py"
Cohesion: 0.04
Nodes (88): diagnose_rejection(), GateContext, GateDefinition, get_intermediate_tools(), _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic() (+80 more)

### Community 15 - "brain.py"
Cohesion: 0.04
Nodes (47): _batch_is_terminal_for_flush(), _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx() (+39 more)

### Community 16 - "Headhunter"
Cohesion: 0.03
Nodes (6): Headhunter, HeadhunterOperationError, PlatformSnapshot, redact_error_text(), VcsWorkItem, VcsPlatformPort

### Community 17 - "handlers_integration.py"
Cohesion: 0.04
Nodes (44): _sanitize_inline_text(), _defang_call_tags(), _check_jira_event_binding(), _extract_raw_attachment_markdown(), _extract_raw_attachment_markdown_with_meta(), _get_jira_reporter(), handle_attach_jira_file(), handle_comment_jira_issue() (+36 more)

### Community 18 - "AssistanceRequestRecord"
Cohesion: 0.06
Nodes (22): parse_onboarding_view_state(), register_onboarding_handlers(), _handle_open(), _handle_view(), classify_onboarding(), MemoryOnboardingMixin, IAMValidationError, normalize_vcs_username() (+14 more)

### Community 20 - "main.py"
Cohesion: 0.03
Nodes (31): set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner(), get_architect(), get_archive_pool(), get_argocd_observer() (+23 more)

### Community 21 - "normalize_email"
Cohesion: 0.05
Nodes (14): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, normalize_email(), ResourceAlreadyBoundError, GroupSyncSnapshot (+6 more)

### Community 22 - "gemini_client.py"
Cohesion: 0.05
Nodes (27): build_extra_body(), _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _close_or_pad_pending_fc(), _coerce_part(), _decode_sig_bytes() (+19 more)

### Community 23 - "App.tsx"
Cohesion: 0.03
Nodes (28): getConfig(), getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AppConfig, AuthConfig (+20 more)

### Community 25 - "api/types.ts"
Cohesion: 0.03
Nodes (77): DEFAULT_LOGIN_DISCLAIMER, fetchMyPendingRequests(), patchMyPreferences(), submitOnboarding(), AdminSource, Agent, AlignerPendingItem, AppNode (+69 more)

### Community 27 - "credentials.js"
Cohesion: 0.07
Nodes (67): removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), writeAgyMcpServer(), writeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT() (+59 more)

### Community 28 - "DashboardWSAdapter"
Cohesion: 0.07
Nodes (17): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), _strip_expired_roles(), resolve_approval_identity() (+9 more)

### Community 29 - "EventEvidence"
Cohesion: 0.06
Nodes (27): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+19 more)

### Community 30 - ".start_event_loop"
Cohesion: 0.04
Nodes (8): get_infra_notify(), set_flow_collector(), FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 31 - "iam_teams.py"
Cohesion: 0.06
Nodes (27): invalidate_binding_cache(), collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop() (+19 more)

### Community 32 - "WorkspaceScopeContext.tsx"
Cohesion: 0.07
Nodes (52): bulkDeleteObservations(), deleteObservation(), getEventObservations(), getEvents(), getFlowHistory(), getFlowMetrics(), getGlobalObservations(), getGraphData() (+44 more)

### Community 33 - "nightwatcher.py"
Cohesion: 0.06
Nodes (25): ShiftIncident, ShiftInvestigation, _count_failed_clusters(), _describe_stream_timeout_failure(), _sanitize_single_line(), build_extend_tool(), build_report_tool(), build_summary_tool() (+17 more)

### Community 34 - "._process_with_llm"
Cohesion: 0.04
Nodes (11): _BatchContext, _contents_have_pruned_or_decayed(), _ensure_recall_tool_if_needed(), _is_close_phase_fc(), _QuotaShedState, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools() (+3 more)

### Community 35 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 36 - "Any"
Cohesion: 0.06
Nodes (12): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue(), _try_queue_issue() (+4 more)

### Community 37 - "Any"
Cohesion: 0.05
Nodes (9): default_redis_health(), FlowCollector, ArchiveAlertEvaluator, IntervalGate, _match(), HourlyTokenRetryBuffer, _is_valid_token_delta(), persist_hourly_token_usage_to_redis() (+1 more)

### Community 38 - "agents/__init__.py"
Cohesion: 0.05
Nodes (8): Architect, AgentClient, Developer, __getattr__(), safe_execution(), wrapper(), SecurityError, SysAdmin

### Community 39 - "iam.ts"
Cohesion: 0.06
Nodes (53): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+45 more)

### Community 40 - "KnowledgeGraphStore"
Cohesion: 0.08
Nodes (15): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire() (+7 more)

### Community 41 - "_run"
Cohesion: 0.08
Nodes (6): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 42 - "handlers_lookup.py"
Cohesion: 0.06
Nodes (18): _safe_int(), _format_bounded_journal(), handle_consult_deep_memory(), handle_lookup_journal(), _safe_seconds(), _auto_complete_step(), _canonical_role(), handle_get_plan_progress() (+10 more)

### Community 43 - "agent_ws_handler.py"
Cohesion: 0.09
Nodes (15): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+7 more)

### Community 45 - "SlackChannel"
Cohesion: 0.07
Nodes (5): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel, resolve_slack_target_channel()

### Community 46 - "ws-client.js"
Cohesion: 0.07
Nodes (39): is429Error(), abortPendingWake(), buildRegisterPayload(), clearIdleTimer(), computeBackstopMs(), crypto, {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument } (+31 more)

### Community 47 - "ClaudeAdapter"
Cohesion: 0.07
Nodes (9): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMPort, LLMResponse (+1 more)

### Community 48 - "build"
Cohesion: 0.06
Nodes (8): build(), Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, ArchiveItemProcessor, LedgerReplayBuffer

### Community 49 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 50 - "record_token_usage"
Cohesion: 0.09
Nodes (22): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, record_token_usage(), get_quota_registry() (+14 more)

### Community 51 - "._poll_pr_feedback"
Cohesion: 0.05
Nodes (10): _bot_login(), _csv_env(), _consider(), _one(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts() (+2 more)

### Community 52 - "storage-recycler.js"
Cohesion: 0.08
Nodes (36): withTaskStorage(), MAX_TASK_WALL_MS, parsePositiveInt(), parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS (+28 more)

### Community 53 - "token_meter.py"
Cohesion: 0.06
Nodes (13): is_unsupported_cache_control_error(), _parse_ttl(), resolve_mode(), resolve_policy(), resolve_ttl_bounds(), BoundedTeamCounter, normalize_location(), normalize_model_id() (+5 more)

### Community 54 - "EphemeralProvisioner"
Cohesion: 0.07
Nodes (5): RegNonceSecretPort, DispatchMetrics, EphemeralProvisioner, SpawnFailed, get_task_token_mode()

### Community 55 - "formatter.py"
Cohesion: 0.07
Nodes (19): build_access_denied_home_view(), build_event_report_md(), build_home_tab_view(), _context_line(), create_feedback_block(), _replace(), _format_attachments_summary(), format_event_summary() (+11 more)

### Community 56 - "ArchiveTenantFilter"
Cohesion: 0.05
Nodes (5): ArchiveTenantFilter, CortexRepository, EscalationRepository, EventArchiveRepository, ReportArchiveRepository

### Community 57 - "llm/__init__.py"
Cohesion: 0.07
Nodes (11): get_cache_control_controller(), get_cache_control_controller(), get_quota_tracker(), is_enmaas_enabled(), _parse_ceiling_ratio(), parse_tpm_limit(), QuotaPoolRegistry, reset_quota_registry() (+3 more)

### Community 58 - "Any"
Cohesion: 0.10
Nodes (5): get_user_from_slack(), can_slack_user_mutate_event(), resolve_slack_principal(), _degraded(), fallback_title()

### Community 59 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (3): AuthzCachePort, GroupProviderPort, IAMRepositoryPort

### Community 60 - "ZsetKeysetCursor"
Cohesion: 0.07
Nodes (9): memory_ratio(), MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), ZsetKeysetCursor, _missing(), trim_index() (+1 more)

### Community 61 - "context_parts.py"
Cohesion: 0.09
Nodes (18): _apply_sibling_signature(), compress_contents(), _compress_single_msg_parts(), contents_have_pruned_or_decayed(), estimate_msg_tokens(), estimate_tokens(), extract_model_parts(), format_prune_notice() (+10 more)

### Community 62 - "archive_rebuild_cursor.py"
Cohesion: 0.10
Nodes (12): clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep(), next_outage_backoff(), parse_cursor() (+4 more)

### Community 63 - "is_valid_jira_key"
Cohesion: 0.08
Nodes (11): _lru_get(), _lru_set(), _incident_suppression_binding_key(), _incident_suppression_key(), _incident_suppression_ttl_s(), _resolve_suppression_ttl(), _valid_suppression_target(), extract_jira_context() (+3 more)

### Community 64 - "TaskTokenRedisAdapter"
Cohesion: 0.12
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 65 - "LiveAPIAdapter"
Cohesion: 0.08
Nodes (4): _build_skill_refs(), _is_private_event(), LiveAPIAdapter, strip_stabilization_wake_prefix()

### Community 66 - "approval_blocks.py"
Cohesion: 0.13
Nodes (20): _bound_context(), build_binding_context_blocks(), build_frozen_binding_context_blocks(), _esc(), _safe_url(), _target_link(), build_approval_blocks(), _derive_writein_hmac_key() (+12 more)

### Community 67 - "AgentRegistry"
Cohesion: 0.11
Nodes (3): AgentConnection, AgentRegistry, send_cancel()

### Community 68 - "NightwatcherObserver"
Cohesion: 0.09
Nodes (7): QuotaExhaustedError, RequestExceedsBurstError, ShiftReport, _append_user_turn(), _env_int(), NightwatcherObserver, _finalize_analysis_handover()

### Community 69 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 70 - "archive_repo_memory.py"
Cohesion: 0.11
Nodes (7): keyset_rows(), OutageSwitch, InMemoryEventArchiveRepository, InMemoryReportArchiveRepository, _score(), report_key(), sanitize_archive_payload()

### Community 71 - "archive_repo_pg.py"
Cohesion: 0.09
Nodes (7): ArchiveCorruptError, ColdLookupResult, build_upsert_args(), decode_event_doc(), PgEventArchiveRepository, sanitize_col(), sanitize_text()

### Community 72 - "graphMerge.ts"
Cohesion: 0.09
Nodes (23): ActiveEvent, CognitiveTopologyResponse, TopologyCommunity, buildMergedGraphData(), computeActiveEventRadius(), CortexView, EXEC_TYPES, formatCommunityLabel() (+15 more)

### Community 73 - "dispatch.py"
Cohesion: 0.10
Nodes (7): _build_prompt(), _check_security(), consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent(), DispatchMeta, TaskBridge

### Community 74 - "BrainLifecyclePort"
Cohesion: 0.06
Nodes (3): BrainLifecyclePort, BroadcastPort, JarvisPeerPort

### Community 75 - "OpsStateContext.tsx"
Cohesion: 0.09
Nodes (27): dispatchOpsError(), generateObservationsReport(), getAgents(), getKargoStages(), notifyOnboardingRequired(), AgentRegistryEntry, ApprovalErrorKind, EventEvidence (+19 more)

### Community 76 - "observations_mgmt.py"
Cohesion: 0.09
Nodes (11): render_pdf(), build_obs_point_pred(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report() (+3 more)

### Community 77 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.09
Nodes (4): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult

### Community 78 - "ArchiveDatabasePool"
Cohesion: 0.09
Nodes (6): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 80 - "useCortexData.ts"
Cohesion: 0.11
Nodes (27): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getRecentPulses(), EventSource, CognitiveGraphResponse, CortexHeartbeatMessage, CortexShadowMessage (+19 more)

### Community 81 - "planState.ts"
Cohesion: 0.11
Nodes (25): ConversationTurn, DiffFile, DiffHunk, DiffLine, isFileHeaderAt(), parseUnifiedDiff(), DeferCountdownState, useDeferCountdown() (+17 more)

### Community 82 - "attachments.py"
Cohesion: 0.14
Nodes (17): turn_to_parts(), TurnAttachment, AttachmentValidationError, _data_url(), enforce_event_attachment_budget(), is_credential_file(), _kind(), sanitize_attachment_filename() (+9 more)

### Community 83 - "http-handler.js"
Cohesion: 0.08
Nodes (23): getRemoteClustersMeta(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, fs, path, stageEventDocument(), state, { AGENT_CLI, AGENT_MODEL, DEFAULT_WORK_DIR, PORT, BRAIN_HTTP_URL, EVENT_ID }, { claudeMergeGuard } (+15 more)

### Community 84 - "chat.py"
Cohesion: 0.11
Nodes (12): prompt_display_name(), get_brain(), resolve_chat_stamp(), ChatEventRequest, ChatEventResponse, create_chat_event(), _create_followup(), _lookup_or_503() (+4 more)

### Community 85 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (26): EMPTY, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT, CRED_EXTS (+18 more)

### Community 86 - "graphSync.ts"
Cohesion: 0.12
Nodes (22): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+14 more)

### Community 87 - "jira.py"
Cohesion: 0.14
Nodes (10): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+2 more)

### Community 88 - "RedisClient"
Cohesion: 0.08
Nodes (8): api_info(), health_check(), list_agents(), skills_version(), spa_fallback(), close_redis(), get_redis(), RedisClient

### Community 90 - "TokenUsage"
Cohesion: 0.13
Nodes (13): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), get_default_role_cli_map(), TokenUsage (+5 more)

### Community 92 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 93 - "StateWatcher"
Cohesion: 0.10
Nodes (4): PollFn, _QueueEntry, StateWatcher, _Subscription

### Community 94 - "ref_react"
Cohesion: 0.14
Nodes (15): UseWorkspaceShortcutsOptions, ActiveStreamsProvider(), ActiveStreamsContext, ActiveStreamsState, DEFAULT_ACTIVE_STREAMS, useWSReconnect(), useQueueInvalidation(), ActiveStream (+7 more)

### Community 95 - "HeadhunterCircuitBreaker"
Cohesion: 0.10
Nodes (4): HeadhunterCircuitBreaker, on_headhunter_done(), _raise_if_systemic_failure(), start_headhunter_task()

### Community 96 - "useQueue.ts"
Cohesion: 0.11
Nodes (25): getActiveEvents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getHeadhunterPending(), getHeadhunterStatus(), getJenkinsPending(), getWaitingApprovalEvents() (+17 more)

### Community 97 - "archive_sweeper.py"
Cohesion: 0.14
Nodes (9): canonical_digest(), stored_copy_matches(), ArchiveUnavailableError, _accepts_param(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1(), warm_copy_confirmed() (+1 more)

### Community 98 - "slack.py"
Cohesion: 0.11
Nodes (8): table_block_to_code_block(), _PlanDecision, claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt(), _mask_email()

### Community 100 - "VectorStore"
Cohesion: 0.10
Nodes (3): _decode_cursor(), _encode_cursor(), VectorStore

### Community 105 - "claude-guard.js"
Cohesion: 0.13
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 107 - "reconcile.py"
Cohesion: 0.17
Nodes (10): sanitize_redis_port(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main() (+2 more)

### Community 108 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 111 - "archive_reports_pg.py"
Cohesion: 0.10
Nodes (4): _indexed_at(), PgReportArchiveRepository, ensure_schema(), tenant_predicate_sql()

### Community 112 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 114 - "cli-setup.js"
Cohesion: 0.13
Nodes (19): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+11 more)

### Community 115 - "_sanitize_analysis_text"
Cohesion: 0.11
Nodes (11): _annotation_replace(), _strip_pipeline_annotations(), _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail() (+3 more)

### Community 117 - "._create_system_review_event"
Cohesion: 0.15
Nodes (7): _find_wait_turn(), _format_event_summary_prefix(), _is_event_closed_or_missing(), _is_jarvis_visible(), _is_numeric_timestamp(), _normalize_status(), _resolve_user_wait_state()

### Community 119 - "types.py"
Cohesion: 0.13
Nodes (10): _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), parse_timeout_env(), process_stream_call_syntax_buffer(), resolve_stream_timeouts(), _split_partial_control_token(), strip_trailing_partial_control_token() (+2 more)

### Community 120 - "slack_approvals.py"
Cohesion: 0.21
Nodes (11): build_writein_modal(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error(), split_approval_value() (+3 more)

### Community 121 - "ColdReadTier"
Cohesion: 0.15
Nodes (4): NegativeMissCache, cold_lookup(), ColdReadTier, _found()

### Community 122 - "vcs-mcp.js"
Cohesion: 0.10
Nodes (8): gh, GH_PR, gl, GL_MR, HANDLERS, { isPlainObj, hasOwn, redactTokens }, readline, TOOLS

### Community 123 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 125 - "._publish_home_tab"
Cohesion: 0.15
Nodes (8): admit_slack_user(), _safe_stash(), handle_app_home_opened(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), filter_slack_events_for_user()

### Community 126 - "archivist_worker.py"
Cohesion: 0.18
Nodes (9): make_token_flusher(), _flush_tokens(), run_loop(), touch_health(), _loop(), main(), _parse_interval(), touch_health() (+1 more)

### Community 127 - "catalog-skills.js"
Cohesion: 0.15
Nodes (14): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+6 more)

### Community 128 - "JiraIncidentAdapter"
Cohesion: 0.14
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 129 - "create_adapter"
Cohesion: 0.15
Nodes (6): generate_event_title(), get_adapter(), _get_semaphore(), spawn_event_namer_task(), create_adapter(), sanitize_title()

### Community 130 - "slack_iam_blocks.py"
Cohesion: 0.23
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 131 - "create_schedule"
Cohesion: 0.11
Nodes (4): create_schedule(), list_schedules(), _load_brain_context(), refine_instructions()

### Community 132 - "orbitalPhysics.ts"
Cohesion: 0.18
Nodes (17): CommunitySeed, computeCommunityMotion(), computeNodeHome(), finiteOr(), getWorldRestPositions(), hashPhase(), isBeltCommunity(), isSimulatedNode() (+9 more)

### Community 133 - "archive_models.py"
Cohesion: 0.28
Nodes (10): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+2 more)

### Community 134 - "archive_item.py"
Cohesion: 0.18
Nodes (5): is_oom(), is_transient(), ItemResult, _raw_exceeds_limit(), raw_sha1()

### Community 136 - "graph/types.ts"
Cohesion: 0.21
Nodes (13): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+5 more)

### Community 137 - "jenkins-mcp.js"
Cohesion: 0.24
Nodes (16): fetchBuildParameters(), handleLine(), handleToolCall(), https, httpsGetJson(), JENKINS_URL, jenkinsGetBuildStatus(), jenkinsGetRecentBuilds() (+8 more)

### Community 138 - "AgentSessionStore"
Cohesion: 0.21
Nodes (6): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), agent_ws_endpoint()

### Community 139 - "._cleanup_stale_events"
Cohesion: 0.12
Nodes (3): _has_non_user_turns(), _is_seed_turn(), find_unreturned_routed_agents()

### Community 140 - "._authorize_plan_decision"
Cohesion: 0.21
Nodes (6): _process_decision(), handle_approve(), handle_approve_sha(), handle_reject(), ApprovalResolution, is_already_resolved_non_waiting()

### Community 141 - "subreaper.py"
Cohesion: 0.17
Nodes (6): handler(), main(), setup_subreaper(), install(), _make_hook(), restore()

### Community 144 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 146 - "build_onboarding_cta_blocks"
Cohesion: 0.24
Nodes (6): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 148 - "resolve_live_head_sha"
Cohesion: 0.20
Nodes (7): _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha(), is_stale_verification_gitlab_mirror(), _is_vcs_backed_event(), resolve_live_head_sha(), verify_merge_guard()

### Community 149 - "generate_map.py"
Cohesion: 0.21
Nodes (6): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 153 - "jarvis_ack.py"
Cohesion: 0.20
Nodes (6): _pred_jarvis_response(), is_jarvis_acknowledgment(), is_stabilization_wake(), is_turn_jarvis_ack_or_wake(), is_turn_stabilization_wake(), _turn_field()

### Community 154 - "archive_pool.py"
Cohesion: 0.21
Nodes (5): cold_tier_ready(), is_archive_unavailable(), is_missing_schema(), is_saturated(), missing_schema_sqlstate()

### Community 155 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 157 - "build_gate_context"
Cohesion: 0.17
Nodes (5): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 158 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 160 - "archive_cold_tier.py"
Cohesion: 0.21
Nodes (4): bulk_read_scope(), is_valid_event_id(), journal_event_ids(), prefetch_journal_stamps()

### Community 164 - "archive_tenant_filter.py"
Cohesion: 0.26
Nodes (5): build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email(), tenant_sql_args()

### Community 165 - "fermatLayout.ts"
Cohesion: 0.27
Nodes (11): computeFermatLayout(), DUST_BELT_OUTER_R, hashUnitSigned(), layoutNebulae(), layoutOrbit(), MAX_ORBIT_DISCS, ORBIT_EVEN_TIER_R, ORBIT_ODD_TIER_R (+3 more)

### Community 166 - "blackboard-mcp.js"
Cohesion: 0.25
Nodes (8): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS

### Community 167 - "kubearchive-mcp.js"
Cohesion: 0.22
Nodes (7): enc(), handleToolCall(), https, httpsGet(), readline, rl, TOOLS

### Community 168 - "team-chat-mcp.js"
Cohesion: 0.27
Nodes (9): ALL_TOOLS, getTools(), handleToolCall(), http, httpGet(), httpPost(), readline, rl (+1 more)

### Community 169 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 170 - "format_evidence_decay_reference"
Cohesion: 0.18
Nodes (5): build_function_response(), build_single_function_response(), format_evidence_decay_reference(), _esc(), _esc_join()

### Community 173 - "tenant_tail.py"
Cohesion: 0.29
Nodes (6): can_cross_event_mutate(), _check_cross_event(), _clean_part(), _event_source(), format_tenant_overlay(), _same_private_owner()

### Community 176 - "communityHulls.ts"
Cohesion: 0.22
Nodes (8): createCachedBucketHullComputer(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), NebulaParticle, nebulaParticleCache, CommunityHull, Point2D

### Community 177 - "state.js"
Cohesion: 0.22
Nodes (8): redactDiagnosticText(), { AGENT_ROLE }, _blackboardTurns, _inboundMessages, { redactDiagnosticText }, sanitizePoisonReason(), _taskTokens, _teammateMessages

### Community 178 - "journal-mcp.js"
Cohesion: 0.22
Nodes (6): handleToolCall(), http, httpGet(), readline, rl, TOOLS

### Community 184 - "archive_worker_status.py"
Cohesion: 0.42
Nodes (5): build_worker_status_payload(), _is_finite_num(), parse_worker_status(), sanitize_error_name(), publish_worker_status()

### Community 185 - "parseReport.ts"
Cohesion: 0.24
Nodes (9): JournalEntry, KNOWN_SECTIONS, ParsedReport, ParsedSection, ParsedTurn, parseJournal(), parseReportMarkdown(), parseTurns() (+1 more)

### Community 187 - "process-group.js"
Cohesion: 0.44
Nodes (8): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn()

### Community 188 - "handlers_verification.py"
Cohesion: 0.28
Nodes (3): can_transition_to_close(), has_unevaluated_close_blocker(), resolve_event_domain()

### Community 191 - "overlayStack.ts"
Cohesion: 0.31
Nodes (5): handleKeyDown(), OverlayEntry, pushOverlayEscape(), stack, useDismissOnOutsideOrEscape()

### Community 193 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 197 - "useWebGLRecovery.ts"
Cohesion: 0.38
Nodes (6): probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS, STABLE_RESET_MS, useWebGLRecovery()

### Community 198 - "clipboard.ts"
Cohesion: 0.43
Nodes (6): ANSI_SEQUENCES, CLIPBOARD_UNSAFE_CHARS, copyLogLines(), sanitizeClipboardLog(), sanitizeClipboardText(), stripAnsiSequences()

### Community 201 - "._extract_bot_instructions"
Cohesion: 0.53
Nodes (4): _is_container_terminated(), _is_fence_close(), _match_fence_open(), _prefix_tokens()

### Community 202 - "_compute_processed_up_to"
Cohesion: 0.33
Nodes (3): _compute_processed_up_to(), _is_participant_turn(), _is_steering_turn()

### Community 206 - "stripAnsi.ts"
Cohesion: 0.40
Nodes (4): annotationReplacer(), PIPELINE_ANNOTATION_RE, REDACTION_TRIGGER_KEYWORDS, stripJenkinsNoise()

### Community 211 - "useChat.ts"
Cohesion: 0.60
Nodes (4): createChatEvent(), TurnAttachment, ChatParams, useChat()

### Community 217 - "safeOpen.ts"
Cohesion: 0.83
Nodes (3): parseHttpUrl(), safeHttpUrl(), safeOpen()

## Knowledge Gaps
- **75 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `create_adapter`, `typing`, `PrincipalContext`, `Brain`, `auth.py`, `queue.py`, `ConversationTurn`, `create_schedule`, `archive_item.py`, `blackboard.py`, `is_tenancy_enforced`, `._authorize_plan_decision`, `brain.py`, `main.py`, `EventDocument`, `DashboardWSAdapter`, `EventEvidence`, `archive_cold_tier.py`, `nightwatcher.py`, `Any`, `handlers_lookup.py`, `agent_ws_handler.py`, `build`, `KargoObserver`, `record_token_usage`, `ZsetKeysetCursor`, `archive_rebuild_cursor.py`, `ArchiveReportWriter`, `is_valid_jira_key`, `LiveAPIAdapter`, `update_notebook_note`, `NightwatcherObserver`, `archive_repo_pg.py`, `observations_mgmt.py`, `toggle_schedule`, `attachments.py`, `chat.py`, `jira.py`, `archive_sweeper.py`, `slack.py`, `HeadhunterJira`, `BrainSkillLoader`, `PulseBatch`, `ColdReadTier`?**
  _High betweenness centrality (0.137) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.007909914858555342 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `PrincipalContext`, `blackboard.py`, `ConversationTurn`, `iam/models.py`, `AgentSessionStore`, `is_tenancy_enforced`, `._cleanup_stale_events`, `brain.py`, `main.py`, `EventDocument`, `._extract_context_flags`, `DashboardWSAdapter`, `EventEvidence`, `.start_event_loop`, `IdleTimeoutManager`, `._process_with_llm`, `Any`, `agents/__init__.py`, `._resolve_llm_params`, `._detect_repetition_collapse`, `._escalation_blocked`, `._extract_bot_instructions`, `BrainLifecyclePort`, `dispatch.py`, `attachments.py`, `._check_chat_staleness`, `._check_jarvis_staleness`, `.clear_cycle_id`, `._determine_thinking_params_legacy`, `StateWatcher`, `.get_incident_adapter`, `._get_jira_reporter`, `.is_waiting_for_user`, `slack.py`, `BrainSkillLoader`, `PulseBatch`, `ReflexSearcher`?**
  _High betweenness centrality (0.082) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `PrincipalContext` be split into smaller, more focused modules?**
  _Cohesion score 0.02355072463768116 - nodes in this community are weakly interconnected._
- **Why does `EventEvidence` connect `EventEvidence` to `BlackboardState`, `typing`, `Brain`, `blackboard.py`, `queue.py`, `GitHubPlatform`, `GitLabPlatform`, `is_tenancy_enforced`, `brain.py`, `ScheduleCreateRequest`, `EventRepository`, `Archivist`, `DashboardWSAdapter`, `SlackChannel`, `._triage_and_build_evidence`, `Any`, `LiveAPIAdapter`, `TimeKeeperObserver`, `Aligner`, `chat.py`, `slack.py`, `HeadhunterJira`, `._create_system_review_event`, `JenkinsObserver`?**
  _High betweenness centrality (0.055) - this node is a cross-community bridge._