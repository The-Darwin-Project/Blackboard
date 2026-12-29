# Graph Report - Blackboard  (2026-12-29)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7844 nodes · 20289 edges · 255 communities (154 shown, 101 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 1786 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `520d7276`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- typing
- queue.py
- runtime.py
- Brain
- PrincipalContext
- EventDocument
- SlackChannel
- client.ts
- Archivist
- brain.py
- api/types.ts
- IAMDatabasePool
- main.py
- EventRepository
- GitLabPlatform
- TopologyRepository
- tool_gates.py
- gemini_client.py
- App.tsx
- GitHubPlatform
- credentials.js
- ._process_with_llm
- formatter.py
- is_tenancy_enforced
- KargoObserver
- normalize_email
- WorkspaceScopeContext.tsx
- cli-executor.js
- create_schedule
- AssistanceRequestRecord
- Headhunter
- context_parts.py
- IAMRepositoryPort
- vcs_approval.py
- ZsetKeysetCursor
- DashboardWSAdapter
- Any
- llm/__init__.py
- AgentRegistry
- _run
- ReconcileScheduler
- agents/__init__.py
- reconcile.py
- agent_ws_handler.py
- VcsPlatformPort
- EventEvidence
- TaskTokenPort
- _BrainToolContext
- ws-client.js
- BoolOutcome
- ._drain_platform_phase_ab
- archive_repo_memory.py
- BrainSkillLoader
- hooks/index.ts
- get_quota_registry
- handlers_integration.py
- ToolContext
- storage-recycler.js
- token_meter.py
- .start_event_loop
- slack_onboarding.py
- ConversationTurn
- nightwatcher.py
- Aligner
- headhunter_github.py
- quota_tracker.py
- dashboard_ws.py
- lifespan.py
- WebSocketContext.tsx
- TaskTokenRedisAdapter
- TenantStamp
- AsyncGitHubClient
- approval_decision.py
- NightwatcherObserver
- useCortexData.ts
- LiveAPIAdapter
- IAMValidationError
- KubernetesSpawnHealthAdapter
- adf_to_markdown
- JenkinsObserver
- handlers_dispatch.py
- ._process_event_inner
- is_tenant_iam_active
- KnowledgeGraphStore
- ArchiveDatabasePool
- archive_cold_tier.py
- ArchiveTenantFilter
- planState.ts
- http-handler.js
- cognitive_graph.py
- graphMerge.ts
- EphemeralProvisioner
- _valid_positive_int
- cache.py
- ArgoCDObserver
- SlackAccessGate
- fileAttachments.ts
- archive_models.py
- llm_error_classifier.py
- graphSync.ts
- ArchiveRebuilder
- useQueue.ts
- JenkinsAdapter
- headhunter_models.py
- types.py
- TokenMeter
- JarvisPeerPort
- ._poll_issues
- start_headhunter_task
- claude-guard.js
- ._create_system_review_event
- OpsStateContext.tsx
- topology_assembler.py
- PulseBatch
- ReflexSearcher
- GitHubAppAuth
- cli-setup.js
- reports.py
- vcs-mcp.js
- catalog-skills.js
- AgentSessionStore
- ._process_candidates
- FailureLedger
- orbitalPhysics.ts
- utils/__init__.py
- _sanitize_analysis_text
- SlackIamNotifier
- ObservationRepository
- graph/types.ts
- jenkins-mcp.js
- get_token_meter
- infer_tenant_stamp
- slack_iam_blocks.py
- EventArchiveRepository
- RegNonceSecretPort
- OIDCKeyAdapter
- handle_report_incident
- UserRecord
- PgEventArchiveRepository
- EscalationRepository
- JenkinsPlatformPort
- handlers_lookup.py
- ._connect
- compress_contents
- handlers_planning.py
- .poll_review_feedback_all_installations
- archive_item.py
- RedisClient
- jarvis_ack.py
- ._extract_context_flags
- CacheControlController
- build_gate_context
- evaluate_gates
- IdleTimeoutManager
- fermatLayout.ts
- ._cleanup_stale_events
- generate_event_title
- build_onboarding_cta_blocks
- blackboard-mcp.js
- kubearchive-mcp.js
- team-chat-mcp.js
- usage-tracker.js
- redact_pii
- HeadhunterJira
- reanalyze_mission
- HourlyTokenRetryBuffer
- BrainIntrospectionPort
- list_events
- GitLabTokenAuth
- communityHulls.ts
- state.js
- journal-mcp.js
- archive_consumer.py
- ArchiveQueueConsumer
- is_oom
- parseReport.ts
- SchemaGuard
- process-group.js
- oidc_prewarm.py
- K8sNonceSecretAdapter
- _clean_neuron_id
- .has_reeval_signal
- _get_canonical_or_alias
- get_kg_store
- BrainLifecyclePort
- Backoff
- ArchiveReportWriter
- ._triage_and_build_evidence
- has_unevaluated_close_blocker
- ConversationMessage
- TimeKeeperObserver
- list_failed_stages
- HeadhunterItemActionRequest
- ._detect_repetition_collapse
- ._run_analysis_loop
- update_notebook_note
- prefetch_journal_stamps
- is_archive_unavailable
- followup_context.py
- useWebGLRecovery.ts
- clipboard.ts
- io
- ._extract_bot_instructions
- list_incidents
- list_missions
- stripAnsi.ts
- dex_proxy
- lensAnimator.ts
- salvage_cluster_plan
- submit_feedback
- export_observations
- starterChips.ts
- translate_to_lookups
- get_global_observations
- archive_tenant_sql.py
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
- `_filter_journal_entries_for_caller()` --uses--> `BlackboardState`  [INFERRED]
  src/agents/handlers_lookup.py → src/state/blackboard.py
- `handle_list_observations()` --uses--> `BlackboardState`  [INFERRED]
  src/agents/handlers_observations.py → src/state/blackboard.py

## Import Cycles
- None detected.

## Communities (255 total, 101 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (5): delete_notebook_note(), delete_observation(), rename_observation(), _read_headhunter_snapshot_safe(), BlackboardState

### Community 1 - "typing"
Cohesion: 0.02
Nodes (46): _annotation_replace(), _strip_pipeline_annotations(), _event_label_value(), _secret_name(), _heartbeat(), _sanitize_lesson_text(), _clamp_confidence(), _env_flag() (+38 more)

### Community 2 - "queue.py"
Cohesion: 0.02
Nodes (111): resolve_lesson_source_team_id(), can_override_domain(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_auth_enabled(), is_valid_bff_token() (+103 more)

### Community 3 - "runtime.py"
Cohesion: 0.03
Nodes (71): register_iam_action_handlers(), _handle_action(), _resolve_and_submit(), resolve_principal(), is_onboarding_enforced(), is_effective_iam_active(), require_any_admin(), require_iam_enabled() (+63 more)

### Community 4 - "Brain"
Cohesion: 0.03
Nodes (9): Brain, on_huddle(), on_progress(), _persist_session(), on_huddle(), on_progress(), DispatchMeta, get_registry_and_bridge() (+1 more)

### Community 5 - "PrincipalContext"
Cohesion: 0.03
Nodes (45): get_user_from_slack(), require_authenticated_if_enabled(), _degraded(), has_stateless_admin(), _lower_set(), require_authenticated_if_enabled(), require_onboarded_mutation(), assert_onboarded() (+37 more)

### Community 6 - "EventDocument"
Cohesion: 0.02
Nodes (29): AppNode, ApprovalCommitResult, ApprovalResolution, ArchitectureEvent, ChatRequest, ChatResponse, EventDocument, EventInput (+21 more)

### Community 7 - "SlackChannel"
Cohesion: 0.04
Nodes (15): spawn_event_namer_task(), extract_tables(), format_event_summary(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel, handle_app_mention(), handle_approve() (+7 more)

### Community 8 - "client.ts"
Cohesion: 0.03
Nodes (98): ApiError, applyLessons(), approveEvent(), closeEvent(), correctMemory(), createKnowledge(), createLesson(), createSchedule() (+90 more)

### Community 9 - "Archivist"
Cohesion: 0.04
Nodes (5): Archivist, _defang_call_tags(), _decode_cursor(), _encode_cursor(), VectorStore

### Community 10 - "brain.py"
Cohesion: 0.04
Nodes (49): _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _cancel_reflex_searcher() (+41 more)

### Community 11 - "api/types.ts"
Cohesion: 0.03
Nodes (97): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+89 more)

### Community 12 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (42): IAMNotFoundError, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins(), set_platform_admin() (+34 more)

### Community 13 - "main.py"
Cohesion: 0.03
Nodes (37): _patch_enum_fields(), set_incident_options(), set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner(), get_architect() (+29 more)

### Community 15 - "GitLabPlatform"
Cohesion: 0.05
Nodes (6): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch()

### Community 16 - "TopologyRepository"
Cohesion: 0.03
Nodes (10): Service, _defer_timeline_fields(), get_graph_data(), get_mermaid_diagram(), get_service_details(), get_topology(), list_services(), calculate_health_from_argocd() (+2 more)

### Community 17 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 18 - "gemini_client.py"
Cohesion: 0.05
Nodes (26): get_cache_control_controller(), build_extra_body(), _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _close_or_pad_pending_fc(), _coerce_part() (+18 more)

### Community 19 - "App.tsx"
Cohesion: 0.03
Nodes (21): getConfig(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AppConfig, AuthConfig, App() (+13 more)

### Community 20 - "GitHubPlatform"
Cohesion: 0.04
Nodes (3): GitHubPlatform, _add_fail(), PlatformQueueItem

### Community 21 - "credentials.js"
Cohesion: 0.07
Nodes (67): removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), writeAgyMcpServer(), writeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT() (+59 more)

### Community 22 - "._process_with_llm"
Cohesion: 0.03
Nodes (15): _batch_is_terminal_for_flush(), _BatchContext, _ensure_recall_tool_if_needed(), _is_close_phase_fc(), _QuotaShedState, _retry_backoff_delay(), _sanitize_error_text(), _wait_for_user_admissible() (+7 more)

### Community 23 - "formatter.py"
Cohesion: 0.06
Nodes (38): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+30 more)

### Community 24 - "is_tenancy_enforced"
Cohesion: 0.06
Nodes (26): build_onboarding_home_tab_view(), _degraded_allowed(), resolve_slack_followup_stamp(), handle_app_home_opened(), _refresh_home(), can_slack_user_mutate_event(), filter_slack_events_for_user(), resolve_slack_principal() (+18 more)

### Community 25 - "KargoObserver"
Cohesion: 0.05
Nodes (11): FlowSnapshot, FlowCollector, build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight() (+3 more)

### Community 26 - "normalize_email"
Cohesion: 0.07
Nodes (13): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), AdminGuardrailError, DuplicatePendingRequestError, IdpManagedError, normalize_email() (+5 more)

### Community 27 - "WorkspaceScopeContext.tsx"
Cohesion: 0.07
Nodes (52): bulkDeleteObservations(), deleteObservation(), getEventObservations(), getEvents(), getFlowHistory(), getFlowMetrics(), getGlobalObservations(), getGraphData() (+44 more)

### Community 28 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 29 - "create_schedule"
Cohesion: 0.04
Nodes (10): ScheduleCreateRequest, ScheduledEvent, _assert_schedule_mutate(), create_schedule(), delete_schedule(), get_schedule(), list_schedules(), toggle_schedule() (+2 more)

### Community 30 - "AssistanceRequestRecord"
Cohesion: 0.06
Nodes (11): MemoryOnboardingMixin, DecisionOutcome, IamNotifierPort, AssistanceRequestRecord, GroupSyncSnapshot, JoinRequestRecord, PostgresOnboardingMixin, create_assistance_with_notify() (+3 more)

### Community 31 - "Headhunter"
Cohesion: 0.06
Nodes (4): Headhunter, VcsContext, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 32 - "context_parts.py"
Cohesion: 0.06
Nodes (24): _apply_sibling_signature(), build_function_response(), build_single_function_response(), extract_model_parts(), format_evidence_decay_reference(), _get_part_sig(), _is_empty_carrier_dict(), _is_event_state_msg() (+16 more)

### Community 33 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (6): MemoryTeamsMixin, AuthzCachePort, GroupProviderPort, IAMRepositoryPort, TeamMemberRecord, TeamRecord

### Community 34 - "vcs_approval.py"
Cohesion: 0.06
Nodes (20): _get_jira_reporter(), get_github_auth(), get_installation_manager(), reset_installation_manager(), get_gitlab_auth(), normalize_gitlab_host(), resolve_ca_bundle(), _usable_ca_file() (+12 more)

### Community 35 - "ZsetKeysetCursor"
Cohesion: 0.06
Nodes (11): ArchiveAlertEvaluator, IntervalGate, memory_ratio(), MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), ZsetKeysetCursor (+3 more)

### Community 36 - "DashboardWSAdapter"
Cohesion: 0.09
Nodes (6): _cache_gen(), DashboardWSAdapter, _is_jwt_expired(), _split_bindings(), prompt_display_name(), get_cached_bindings()

### Community 37 - "Any"
Cohesion: 0.05
Nodes (7): _filter_journal_entries(), get_all_journal(), get_service_journal(), _match(), _is_valid_token_delta(), persist_hourly_token_usage_to_redis(), _sanitize_hourly_field_part()

### Community 38 - "llm/__init__.py"
Cohesion: 0.06
Nodes (10): estimate_content_tokens(), _walk(), ClaudeAdapter, create_adapter(), get_quota_tracker(), Reservation, FunctionCall, LLMChunk (+2 more)

### Community 39 - "AgentRegistry"
Cohesion: 0.08
Nodes (6): AgentConnection, AgentRegistry, _build_prompt(), consume_wake_task(), dispatch_to_agent(), send_cancel()

### Community 40 - "_run"
Cohesion: 0.08
Nodes (6): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 41 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 42 - "agents/__init__.py"
Cohesion: 0.05
Nodes (9): Architect, AgentClient, Developer, _check_security(), __getattr__(), safe_execution(), wrapper(), SecurityError (+1 more)

### Community 43 - "reconcile.py"
Cohesion: 0.06
Nodes (22): handler(), main(), setup_subreaper(), install(), _make_hook(), restore(), sanitize_redis_port(), _enumerate_gates() (+14 more)

### Community 44 - "agent_ws_handler.py"
Cohesion: 0.07
Nodes (18): _get_reg_lock(), _commit_with_task_cap(), _consume(), _dispatch_timeout_s(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout() (+10 more)

### Community 45 - "VcsPlatformPort"
Cohesion: 0.06
Nodes (3): HeadhunterOperationError, VcsWorkItem, VcsPlatformPort

### Community 46 - "EventEvidence"
Cohesion: 0.08
Nodes (23): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+15 more)

### Community 47 - "TaskTokenPort"
Cohesion: 0.08
Nodes (13): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _handle_wake_register(), _is_conn_or_pod_poisoned() (+5 more)

### Community 49 - "ws-client.js"
Cohesion: 0.07
Nodes (39): is429Error(), abortPendingWake(), buildRegisterPayload(), clearIdleTimer(), computeBackstopMs(), crypto, {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument } (+31 more)

### Community 51 - "._drain_platform_phase_ab"
Cohesion: 0.07
Nodes (11): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue(), _try_queue_issue() (+3 more)

### Community 52 - "archive_repo_memory.py"
Cohesion: 0.08
Nodes (11): keyset_rows(), OutageSwitch, InMemoryEventArchiveRepository, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key(), sanitize_archive_payload() (+3 more)

### Community 54 - "hooks/index.ts"
Cohesion: 0.08
Nodes (40): createChatEvent(), fetchIamAudit(), fetchIamBindings(), fetchIamHealth(), fetchIamInbox(), fetchIamMe(), fetchIamTeams(), fetchIamUsers() (+32 more)

### Community 55 - "get_quota_registry"
Cohesion: 0.08
Nodes (22): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, get_quota_registry(), acquire_raw_genai() (+14 more)

### Community 56 - "handlers_integration.py"
Cohesion: 0.08
Nodes (21): _alert_wrapper_retrigger(), _do_retrigger(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller(), _is_positive_int() (+13 more)

### Community 57 - "ToolContext"
Cohesion: 0.08
Nodes (13): handle_classify_event(), handle_defer_event(), handle_hold_watch(), handle_request_user_approval(), handle_respond_to_jarvis(), handle_wait_for_agent(), handle_wait_for_jarvis(), handle_wait_for_user() (+5 more)

### Community 58 - "storage-recycler.js"
Cohesion: 0.08
Nodes (36): withTaskStorage(), MAX_TASK_WALL_MS, parsePositiveInt(), parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS (+28 more)

### Community 59 - "token_meter.py"
Cohesion: 0.06
Nodes (13): is_unsupported_cache_control_error(), _parse_ttl(), resolve_mode(), resolve_policy(), resolve_ttl_bounds(), BoundedTeamCounter, normalize_location(), normalize_model_id() (+5 more)

### Community 60 - ".start_event_loop"
Cohesion: 0.06
Nodes (5): get_infra_notify(), set_flow_collector(), _QueueEntry, StateWatcher, _Subscription

### Community 61 - "slack_onboarding.py"
Cohesion: 0.10
Nodes (17): admit_slack_user(), _safe_stash(), register_onboarding_handlers(), _handle_open(), derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token() (+9 more)

### Community 62 - "ConversationTurn"
Cohesion: 0.14
Nodes (26): emit_tool_result(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue(), handle_greenwave() (+18 more)

### Community 63 - "nightwatcher.py"
Cohesion: 0.10
Nodes (20): PulseContext, ShiftIncident, ShiftInvestigation, build_extend_tool(), build_report_tool(), build_summary_tool(), _env_float(), execute_tool() (+12 more)

### Community 65 - "headhunter_github.py"
Cohesion: 0.07
Nodes (11): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+3 more)

### Community 66 - "quota_tracker.py"
Cohesion: 0.07
Nodes (9): is_enmaas_enabled(), _parse_ceiling_ratio(), QuotaPoolRegistry, reset_quota_registry(), _parse_priority_aging_sec(), QuotaExhaustedError, QuotaTracker, RequestExceedsBurstError (+1 more)

### Community 67 - "dashboard_ws.py"
Cohesion: 0.11
Nodes (15): _expired_principal(), _parse_ws_attachments(), _strip_expired_roles(), can_append_message(), resolve_chat_stamp(), resolve_followup_stamp(), TurnAttachment, ChatEventRequest (+7 more)

### Community 68 - "lifespan.py"
Cohesion: 0.09
Nodes (17): invalidate_binding_cache(), collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop() (+9 more)

### Community 69 - "WebSocketContext.tsx"
Cohesion: 0.09
Nodes (25): getWSAuthFailureCallback(), UseWorkspaceShortcutsOptions, ActiveStreamsProvider(), ActiveStreamsContext, ActiveStreamsState, DEFAULT_ACTIVE_STREAMS, MessageHandler, ReconnectHandler (+17 more)

### Community 70 - "TaskTokenRedisAdapter"
Cohesion: 0.12
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 71 - "TenantStamp"
Cohesion: 0.10
Nodes (16): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, _can_access(), can_mutate_tenant_item() (+8 more)

### Community 72 - "AsyncGitHubClient"
Cohesion: 0.09
Nodes (6): AsyncGitHubClient, _handle_rate_limit(), MultiInstallationManager, _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 73 - "approval_decision.py"
Cohesion: 0.11
Nodes (18): can_approve_event(), can_rename_event(), _normalize_email(), resolve_approval_identity(), execute_approval_decision(), ApprovalDecisionOutcome, DecisionRequest, resolve_selected_option() (+10 more)

### Community 74 - "NightwatcherObserver"
Cohesion: 0.09
Nodes (6): ShiftReport, _count_failed_clusters(), _describe_stream_timeout_failure(), _env_int(), NightwatcherObserver, _sanitize_single_line()

### Community 75 - "useCortexData.ts"
Cohesion: 0.09
Nodes (32): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getRecentPulses(), ActiveEvent, CognitiveTopologyResponse, EventSource, MergeGraphInput (+24 more)

### Community 76 - "LiveAPIAdapter"
Cohesion: 0.09
Nodes (3): _build_skill_refs(), _is_private_event(), LiveAPIAdapter

### Community 77 - "IAMValidationError"
Cohesion: 0.14
Nodes (11): _handle_view(), IAMValidationError, normalize_vcs_username(), OnboardingInput, OnboardingResult, PreferencesInput, validate_display_name(), submit_user_onboarding() (+3 more)

### Community 78 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.08
Nodes (4): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnPollResult, SpawnStatus

### Community 79 - "adf_to_markdown"
Cohesion: 0.10
Nodes (10): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter, adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list() (+2 more)

### Community 81 - "handlers_dispatch.py"
Cohesion: 0.10
Nodes (11): _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_select_agent(), _max_tpm_reserve_defers() (+3 more)

### Community 82 - "._process_event_inner"
Cohesion: 0.07
Nodes (5): _compute_processed_up_to(), _is_automated_nudge(), _is_participant_turn(), _is_steering_turn(), extract_jira_context()

### Community 83 - "is_tenant_iam_active"
Cohesion: 0.12
Nodes (14): list_agents(), get_cognitive_graph_topology(), get_notebook(), build_obs_point_pred(), assert_can_mutate_item_or_403(), assert_can_view_item_or_403(), authorized_team_slugs(), check_bound_item_mutate_or_403() (+6 more)

### Community 84 - "KnowledgeGraphStore"
Cohesion: 0.15
Nodes (6): _acquire(), _acquire_public_slot(), _close_pool(), KnowledgeGraphStore, _sanitize(), _with_timeout()

### Community 85 - "ArchiveDatabasePool"
Cohesion: 0.09
Nodes (6): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 86 - "archive_cold_tier.py"
Cohesion: 0.12
Nodes (9): bulk_read_scope(), NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), lookup_event(), ColdLookupResult (+1 more)

### Community 87 - "ArchiveTenantFilter"
Cohesion: 0.09
Nodes (8): PgReportArchiveRepository, ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email(), tenant_sql_args(), ReportArchiveRepository

### Community 88 - "planState.ts"
Cohesion: 0.11
Nodes (25): ConversationTurn, DiffFile, DiffHunk, DiffLine, isFileHeaderAt(), parseUnifiedDiff(), DeferCountdownState, useDeferCountdown() (+17 more)

### Community 89 - "http-handler.js"
Cohesion: 0.08
Nodes (23): getRemoteClustersMeta(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, fs, path, stageEventDocument(), state, { AGENT_CLI, AGENT_MODEL, DEFAULT_WORK_DIR, PORT, BRAIN_HTTP_URL, EVENT_ID }, { claudeMergeGuard } (+15 more)

### Community 90 - "cognitive_graph.py"
Cohesion: 0.14
Nodes (14): get_blackboard(), get_pulse_tracker(), dismiss_proposals(), DismissRequest, _filter_cortex_records(), _filter_pulse_batches(), get_all_shadow_interventions(), get_cognitive_graph() (+6 more)

### Community 91 - "graphMerge.ts"
Cohesion: 0.09
Nodes (19): TopologyCommunity, buildMergedGraphData(), computeActiveEventRadius(), CortexView, EXEC_TYPES, formatCommunityLabel(), getNeuronColor(), getNeuronSize() (+11 more)

### Community 94 - "cache.py"
Cohesion: 0.13
Nodes (7): AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 97 - "fileAttachments.ts"
Cohesion: 0.11
Nodes (25): useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT, CRED_EXTS, encoder (+17 more)

### Community 98 - "archive_models.py"
Cohesion: 0.16
Nodes (13): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+5 more)

### Community 99 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 100 - "graphSync.ts"
Cohesion: 0.13
Nodes (20): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+12 more)

### Community 101 - "ArchiveRebuilder"
Cohesion: 0.12
Nodes (11): clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep(), next_outage_backoff(), parse_cursor() (+3 more)

### Community 102 - "useQueue.ts"
Cohesion: 0.11
Nodes (25): getActiveEvents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getHeadhunterPending(), getHeadhunterStatus(), getJenkinsPending(), getWaitingApprovalEvents() (+17 more)

### Community 104 - "headhunter_models.py"
Cohesion: 0.10
Nodes (3): HeadhunterCircuitBreaker, PlatformBreakerStatus, PlatformSnapshot

### Community 105 - "types.py"
Cohesion: 0.11
Nodes (12): _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), LLMStreamInterChunkTimeoutError, LLMStreamTimeoutError, parse_timeout_env(), process_stream_call_syntax_buffer(), resolve_stream_timeouts() (+4 more)

### Community 110 - "claude-guard.js"
Cohesion: 0.13
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 111 - "._create_system_review_event"
Cohesion: 0.14
Nodes (8): _find_wait_turn(), _format_event_summary_prefix(), _is_event_closed_or_missing(), _is_jarvis_visible(), _is_numeric_timestamp(), _normalize_status(), _resolve_user_wait_state(), _sanitize_inline_text()

### Community 112 - "OpsStateContext.tsx"
Cohesion: 0.13
Nodes (19): getAgents(), getKargoStages(), AgentRegistryEntry, ApprovalErrorKind, EventEvidence, KargoStageStatus, AGENTS, ApprovalErrorState (+11 more)

### Community 113 - "topology_assembler.py"
Cohesion: 0.23
Nodes (15): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+7 more)

### Community 114 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 117 - "cli-setup.js"
Cohesion: 0.13
Nodes (19): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+11 more)

### Community 118 - "reports.py"
Cohesion: 0.16
Nodes (9): extract_requested_scope(), get_report(), list_reports(), _report_filters(), _report_predicate(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports() (+1 more)

### Community 119 - "vcs-mcp.js"
Cohesion: 0.10
Nodes (8): gh, GH_PR, gl, GL_MR, HANDLERS, { isPlainObj, hasOwn, redactTokens }, readline, TOOLS

### Community 120 - "catalog-skills.js"
Cohesion: 0.15
Nodes (14): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+6 more)

### Community 121 - "AgentSessionStore"
Cohesion: 0.15
Nodes (7): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), agent_ws_endpoint(), websocket_endpoint()

### Community 122 - "._process_candidates"
Cohesion: 0.11
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 124 - "orbitalPhysics.ts"
Cohesion: 0.18
Nodes (17): CommunitySeed, computeCommunityMotion(), computeNodeHome(), finiteOr(), getWorldRestPositions(), hashPhase(), isBeltCommunity(), isSimulatedNode() (+9 more)

### Community 125 - "utils/__init__.py"
Cohesion: 0.18
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 126 - "_sanitize_analysis_text"
Cohesion: 0.12
Nodes (7): _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail(), _strip_newlines(), _validate_triage_entry()

### Community 129 - "graph/types.ts"
Cohesion: 0.21
Nodes (13): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+5 more)

### Community 130 - "jenkins-mcp.js"
Cohesion: 0.24
Nodes (16): fetchBuildParameters(), handleLine(), handleToolCall(), https, httpsGetJson(), JENKINS_URL, jenkinsGetBuildStatus(), jenkinsGetRecentBuilds() (+8 more)

### Community 132 - "get_token_meter"
Cohesion: 0.14
Nodes (7): get_cache_control_controller(), get_token_meter(), make_token_flusher(), _flush_tokens(), llm_stats(), receive_telemetry(), token_rollup()

### Community 133 - "infer_tenant_stamp"
Cohesion: 0.18
Nodes (8): can_cross_event_mutate(), _check_cross_event(), _clean_part(), event_session_tenant_kwargs(), _event_source(), format_tenant_overlay(), _same_private_owner(), infer_tenant_stamp()

### Community 134 - "slack_iam_blocks.py"
Cohesion: 0.24
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 136 - "RegNonceSecretPort"
Cohesion: 0.12
Nodes (3): RegNonceSecretPort, DispatchMetrics, SpawnHealthPort

### Community 138 - "handle_report_incident"
Cohesion: 0.12
Nodes (4): handle_report_incident(), _resolve_escalation_scope(), IncidentAdapterPort, StateWatcherPort

### Community 139 - "UserRecord"
Cohesion: 0.23
Nodes (7): TeamMembershipClaim, UserRecord, _clean(), fetch_principal(), list_users(), _row_to_user(), upsert_jit_user()

### Community 140 - "PgEventArchiveRepository"
Cohesion: 0.14
Nodes (3): ArchiveCorruptError, decode_event_doc(), PgEventArchiveRepository

### Community 142 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 143 - "handlers_lookup.py"
Cohesion: 0.17
Nodes (4): _safe_int(), _filter_journal_entries_for_caller(), handle_lookup_journal(), _safe_seconds()

### Community 146 - "compress_contents"
Cohesion: 0.19
Nodes (7): compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), format_prune_notice(), _part_char_size(), prune_notice_count()

### Community 147 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 149 - "archive_item.py"
Cohesion: 0.23
Nodes (7): ArchiveItemProcessor, ItemResult, _raw_exceeds_limit(), _accepts_param(), raw_sha1(), stale_copy_matches(), upsert_with_raw_sha1()

### Community 151 - "jarvis_ack.py"
Cohesion: 0.16
Nodes (6): is_jarvis_acknowledgment(), is_stabilization_wake(), is_turn_stabilization_wake(), safe_score(), strip_stabilization_wake_prefix(), _turn_field()

### Community 152 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 154 - "build_gate_context"
Cohesion: 0.17
Nodes (5): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 155 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 157 - "fermatLayout.ts"
Cohesion: 0.24
Nodes (12): computeFermatLayout(), DUST_BELT_INNER_R, DUST_BELT_OUTER_R, hashUnitSigned(), layoutNebulae(), layoutOrbit(), MAX_ORBIT_DISCS, ORBIT_EVEN_TIER_R (+4 more)

### Community 160 - "generate_event_title"
Cohesion: 0.18
Nodes (4): generate_event_title(), get_adapter(), _get_semaphore(), sanitize_title()

### Community 161 - "build_onboarding_cta_blocks"
Cohesion: 0.33
Nodes (6): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt()

### Community 163 - "blackboard-mcp.js"
Cohesion: 0.25
Nodes (8): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS

### Community 164 - "kubearchive-mcp.js"
Cohesion: 0.22
Nodes (7): enc(), handleToolCall(), https, httpsGet(), readline, rl, TOOLS

### Community 165 - "team-chat-mcp.js"
Cohesion: 0.27
Nodes (9): ALL_TOOLS, getTools(), handleToolCall(), http, httpGet(), httpPost(), readline, rl (+1 more)

### Community 166 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 167 - "redact_pii"
Cohesion: 0.27
Nodes (5): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), redact_pii()

### Community 170 - "reanalyze_mission"
Cohesion: 0.27
Nodes (4): approve_mission(), _jira_candidates(), reanalyze_mission(), retry_mission()

### Community 171 - "HourlyTokenRetryBuffer"
Cohesion: 0.18
Nodes (3): default_redis_health(), get_flow_redis(), HourlyTokenRetryBuffer

### Community 175 - "communityHulls.ts"
Cohesion: 0.22
Nodes (8): createCachedBucketHullComputer(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), NebulaParticle, nebulaParticleCache, CommunityHull, Point2D

### Community 176 - "state.js"
Cohesion: 0.22
Nodes (8): redactDiagnosticText(), { AGENT_ROLE }, _blackboardTurns, _inboundMessages, { redactDiagnosticText }, sanitizePoisonReason(), _taskTokens, _teammateMessages

### Community 177 - "journal-mcp.js"
Cohesion: 0.22
Nodes (6): handleToolCall(), http, httpGet(), readline, rl, TOOLS

### Community 180 - "archive_consumer.py"
Cohesion: 0.31
Nodes (3): claim_batch(), oom_tail(), cold_tier_ready()

### Community 183 - "parseReport.ts"
Cohesion: 0.24
Nodes (9): JournalEntry, KNOWN_SECTIONS, ParsedReport, ParsedSection, ParsedTurn, parseJournal(), parseReportMarkdown(), parseTurns() (+1 more)

### Community 185 - "process-group.js"
Cohesion: 0.44
Nodes (8): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn()

### Community 188 - "_clean_neuron_id"
Cohesion: 0.33
Nodes (5): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), _parse_props(), _sanitize()

### Community 191 - "get_kg_store"
Cohesion: 0.31
Nodes (5): get_kg_store(), get_knowledge_graph(), get_service_detail(), get_stats(), list_services()

### Community 199 - "has_unevaluated_close_blocker"
Cohesion: 0.25
Nodes (4): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_turn_jarvis_ack_or_wake()

### Community 202 - "list_failed_stages"
Cohesion: 0.25
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 206 - "._run_analysis_loop"
Cohesion: 0.33
Nodes (3): _append_user_turn(), _finalize_analysis_handover(), get_phase_tools()

### Community 209 - "is_archive_unavailable"
Cohesion: 0.33
Nodes (3): is_archive_unavailable(), is_missing_schema(), missing_schema_sqlstate()

### Community 210 - "followup_context.py"
Cohesion: 0.48
Nodes (3): _age_str(), build_followup_context(), build_followup_turns()

### Community 211 - "useWebGLRecovery.ts"
Cohesion: 0.38
Nodes (6): probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS, STABLE_RESET_MS, useWebGLRecovery()

### Community 212 - "clipboard.ts"
Cohesion: 0.43
Nodes (6): ANSI_SEQUENCES, CLIPBOARD_UNSAFE_CHARS, copyLogLines(), sanitizeClipboardLog(), sanitizeClipboardText(), stripAnsiSequences()

### Community 215 - "._extract_bot_instructions"
Cohesion: 0.53
Nodes (4): _is_container_terminated(), _is_fence_close(), _match_fence_open(), _prefix_tokens()

### Community 224 - "stripAnsi.ts"
Cohesion: 0.40
Nodes (4): annotationReplacer(), PIPELINE_ANNOTATION_RE, REDACTION_TRIGGER_KEYWORDS, stripJenkinsNoise()

## Knowledge Gaps
- **101 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `typing`, `queue.py`, `Brain`, `PrincipalContext`, `EventDocument`, `infer_tenant_stamp`, `brain.py`, `main.py`, `handlers_lookup.py`, `TopologyRepository`, `archive_item.py`, `is_tenancy_enforced`, `KargoObserver`, `create_schedule`, `generate_event_title`, `vcs_approval.py`, `ZsetKeysetCursor`, `DashboardWSAdapter`, `Any`, `.list_observations`, `HeadhunterJira`, `reanalyze_mission`, `agent_ws_handler.py`, `list_events`, `EventEvidence`, `BrainSkillLoader`, `get_quota_registry`, `ConversationTurn`, `nightwatcher.py`, `headhunter_github.py`, `ArchiveReportWriter`, `dashboard_ws.py`, `TenantStamp`, `ConversationMessage`, `approval_decision.py`, `NightwatcherObserver`, `LiveAPIAdapter`, `update_notebook_note`, `is_tenant_iam_active`, `archive_cold_tier.py`, `cognitive_graph.py`, `submit_feedback`, `export_observations`, `get_global_observations`, `PulseBatch`, `reports.py`?**
  _High betweenness centrality (0.164) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.009449093444909344 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `queue.py`, `PrincipalContext`, `EventDocument`, `brain.py`, `main.py`, `._process_with_llm`, `._extract_context_flags`, `is_tenancy_enforced`, `KargoObserver`, `IdleTimeoutManager`, `._cleanup_stale_events`, `DashboardWSAdapter`, `Any`, `AgentRegistry`, `ReconcileScheduler`, `agents/__init__.py`, `EventEvidence`, `._resolve_llm_params`, `BrainSkillLoader`, `.start_event_loop`, `ConversationTurn`, `dashboard_ws.py`, `TenantStamp`, `approval_decision.py`, `._detect_repetition_collapse`, `._process_event_inner`, `._escalation_blocked`, `._extract_bot_instructions`, `JarvisPeerPort`, `PulseBatch`, `ReflexSearcher`, `AgentSessionStore`?**
  _High betweenness centrality (0.067) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `typing` be split into smaller, more focused modules?**
  _Cohesion score 0.02299220482013874 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `typing`, `queue.py`, `Brain`, `EventDocument`, `SlackChannel`, `brain.py`, `handle_report_incident`, `EventRepository`, `handlers_lookup.py`, `GitLabPlatform`, `handlers_planning.py`, `GitHubPlatform`, `._process_with_llm`, `formatter.py`, `is_tenancy_enforced`, `._cleanup_stale_events`, `context_parts.py`, `vcs_approval.py`, `DashboardWSAdapter`, `redact_pii`, `handlers_integration.py`, `ToolContext`, `Aligner`, `headhunter_github.py`, `BrainLifecyclePort`, `dashboard_ws.py`, `TenantStamp`, `approval_decision.py`, `LiveAPIAdapter`, `handlers_dispatch.py`, `._process_event_inner`, `followup_context.py`?**
  _High betweenness centrality (0.052) - this node is a cross-community bridge._