# Graph Report - Blackboard  (2026-12-31)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7970 nodes · 20689 edges · 291 communities (154 shown, 137 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 1797 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `5c61db85`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- tenant_http_helpers.py
- queue.py
- Brain
- brain.py
- os
- BlackboardState
- GitHubPlatform
- auth.py
- PrincipalContext
- typing
- main.py
- GitLabPlatform
- Headhunter
- client.ts
- Archivist
- IAMDatabasePool
- live_api_adapter.py
- SlackChannel
- EventDocument
- nightwatcher.py
- EventRepository
- blackboard.py
- api/types.ts
- tool_gates.py
- TopologyRepository
- credentials.js
- handlers_integration.py
- App.tsx
- useQueue.ts
- iam/models.py
- normalize_email
- infer_tenant_stamp
- ._process_with_llm
- AssistanceRequestRecord
- cli-executor.js
- ToolContext
- GitHubAppAuth
- iam.ts
- slack.py
- dashboard_ws.py
- _run
- math
- DashboardWSAdapter
- ReconcileScheduler
- Any
- _BrainToolContext
- ws-client.js
- KargoObserver
- AgentRegistry
- d8_task_token.py
- reconcile.py
- jira_incident.py
- .generate
- lifespan.py
- storage-recycler.js
- handlers_state.py
- .start_event_loop
- Any
- TokenMeter
- agent_ws_handler.py
- KnowledgeGraphStore
- ConversationTurn
- WorkspaceScopeContext.tsx
- BoolOutcome
- formatter.py
- TaskTokenRedisAdapter
- KubernetesSpawnHealthAdapter
- jira.py
- archive_repo_memory.py
- archive_repo_pg.py
- Any
- approval_decision.py
- IAMRepositoryPort
- useCortexData.ts
- is_tenancy_enforced
- LiveAPIAdapter
- _filter_journal_entries_for_caller
- ClaudeAdapter
- OpsStateContext.tsx
- ArchiveDatabasePool
- _handle_wake_register
- Aligner
- planState.ts
- http-handler.js
- ._create_system_review_event
- graphMerge.ts
- EphemeralProvisioner
- HeadhunterCircuitBreaker
- flow.py
- token_meter.py
- archive_models.py
- ._cleanup_stale_events
- ArgoCDObserver
- fileAttachments.ts
- BrainSkillLoader
- llm_error_classifier.py
- graphSync.ts
- tool_router.py
- SlackAccessGate
- ArchiveAlertEvaluator
- ColdLookupResult
- JenkinsAdapter
- JenkinsObserver
- FailureLedger
- PgEventArchiveRepository
- compress_contents
- ArchiveQueueConsumer
- generate_observations_report
- claude-guard.js
- ReflexSearcher
- EventArchiveRepository
- PulseBatch
- ZsetKeysetCursor
- .transition_escalation_to_suppression
- cli-setup.js
- PlatformSnapshot
- slack_approvals.py
- filter_bound_records_for_request
- ActiveStreamsContext.tsx
- vcs-mcp.js
- topology_assembler.py
- SlackIamNotifier
- create_schedule
- catalog-skills.js
- HeadhunterJira
- approval_blocks.py
- slack_iam_blocks.py
- orbitalPhysics.ts
- AgentSessionStore
- JarvisPeerPort
- ObservationRepository
- graph/types.ts
- jenkins-mcp.js
- UserRecord
- ArchitectureEvent
- EscalationRepository
- OIDCKeyAdapter
- maintainers.py
- ._convert_structured
- archive_outage.py
- subreaper.py
- JenkinsPlatformPort
- ._poll_and_stage
- BrainLifecyclePort
- ._discover
- ScheduleCreateRequest
- RedisClient
- slack_signing.py
- ._connect
- handlers_planning.py
- ._process_candidates
- ScheduleRepository
- archive_raw_sha1.py
- ._extract_context_flags
- CacheControlController
- evaluate_gates
- IdleTimeoutManager
- fermatLayout.ts
- hashlib
- ._drain_once
- RegNonceSecretPort
- event_namer.py
- blackboard-mcp.js
- kubearchive-mcp.js
- team-chat-mcp.js
- usage-tracker.js
- K8sNonceSecretAdapter
- tenant_tail.py
- GitLabTokenAuth
- communityHulls.ts
- SecurityError
- state.js
- journal-mcp.js
- _defang_adf_sentinels
- ._triage_and_build_evidence
- parseReport.ts
- process-group.js
- oidc_prewarm.py
- _clean_neuron_id
- .has_reeval_signal
- build_gate_context
- ArchiveReportWriter
- onboarding_blocks.py
- ConversationMessage
- TimeKeeperObserver
- cheap_candidates
- adf_to_markdown
- update_notebook_note
- Backoff
- useWebGLRecovery.ts
- clipboard.ts
- ._extract_bot_instructions
- _compute_processed_up_to
- stripAnsi.ts
- dex_proxy
- lensAnimator.ts
- _resolve_event_agent_conn
- useChat.ts
- starterChips.ts
- delete_notebook_note
- safeOpen.ts
- estimate_content_tokens
- is_unsupported_cache_control_error
- get_intermediate_tools
- get_event_flow
- _parse_drain_timeout
- diagnose_rejection
- GateDefinition
- _pred_dispatch_defer
- _pred_hard_strip_defer
- _pred_idle_agent_wait
- _pred_jarvis_response
- _pred_jarvis_wait
- _pred_obs_plateau
- _pred_silent_park
- _pred_unevaluated_close
- _tools_wait_loop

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
- `DashboardWSAdapter` --uses--> `EventStatus`  [INFERRED]
  src/adapters/dashboard_ws.py → src/models.py
- `LiveAPIAdapter` --uses--> `EventStatus`  [INFERRED]
  src/adapters/live_api_adapter.py → src/models.py
- `Brain` --uses--> `EventStatus`  [INFERRED]
  src/agents/brain.py → src/models.py
- `handle_post_sticky_note()` --uses--> `EventStatus`  [INFERRED]
  src/agents/handlers_cross_event.py → src/models.py
- `handle_classify_event()` --uses--> `EventStatus`  [INFERRED]
  src/agents/handlers_state.py → src/models.py

## Import Cycles
- 3-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/models.py -> src/auth.py`
- 3-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/runtime.py -> src/auth.py`
- 4-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/authz_tenancy.py -> src/iam/models.py -> src/auth.py`

## Communities (291 total, 137 thin omitted)

### Community 0 - "tenant_http_helpers.py"
Cohesion: 0.03
Nodes (65): get_cache_control_controller(), require_authenticated_if_enabled(), get_blackboard(), get_kg_store(), get_pulse_tracker(), matches_active_scope_filter(), extract_requested_scope(), is_verified_global_task_token_for_event() (+57 more)

### Community 1 - "queue.py"
Cohesion: 0.03
Nodes (84): resolve_lesson_source_team_id(), get_token_meter(), get_archivist(), get_brain(), EventStatus, _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items() (+76 more)

### Community 2 - "Brain"
Cohesion: 0.03
Nodes (15): Brain, on_huddle(), on_progress(), _persist_session(), on_huddle(), on_progress(), _event_token_tenant(), _is_automated_nudge() (+7 more)

### Community 3 - "brain.py"
Cohesion: 0.03
Nodes (42): _maybe_await(), __getattr__(), create_adapter(), get_quota_tracker(), is_enmaas_enabled(), _parse_ceiling_ratio(), parse_tpm_limit(), QuotaPoolRegistry (+34 more)

### Community 4 - "os"
Cohesion: 0.03
Nodes (47): _annotation_replace(), _strip_pipeline_annotations(), _sanitize_lesson_text(), _apply_sibling_signature(), build_function_response(), build_single_function_response(), extract_model_parts(), format_evidence_decay_reference() (+39 more)

### Community 6 - "GitHubPlatform"
Cohesion: 0.02
Nodes (15): _bot_login(), _csv_env(), _get_static_maintainer_emails(), GitHubPlatform, _consider(), _add_fail(), _poll_one(), _one() (+7 more)

### Community 7 - "auth.py"
Cohesion: 0.04
Nodes (59): approval_denial_detail(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket() (+51 more)

### Community 8 - "PrincipalContext"
Cohesion: 0.04
Nodes (52): require_iam_enabled(), require_platform_admin(), IAMError, IAMInternalError, PrincipalContext, get_iam_cache(), get_iam_notifier(), create_binding() (+44 more)

### Community 9 - "typing"
Cohesion: 0.04
Nodes (26): _secret_name(), _parse_job_metadata(), _load_name_mapping(), get_current_shift(), get_shift_detail(), list_shifts(), bulk_read_scope(), claim_batch() (+18 more)

### Community 10 - "main.py"
Cohesion: 0.02
Nodes (41): Architect, AgentClient, Developer, _patch_enum_fields(), set_incident_options(), SysAdmin, set_oidc_adapter(), archive_read_enabled() (+33 more)

### Community 11 - "GitLabPlatform"
Cohesion: 0.04
Nodes (7): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int(), PlatformQueueItem

### Community 12 - "Headhunter"
Cohesion: 0.03
Nodes (14): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+6 more)

### Community 13 - "client.ts"
Cohesion: 0.03
Nodes (100): ApiError, applyLessons(), approveEvent(), closeEvent(), correctMemory(), createKnowledge(), createLesson(), createSchedule() (+92 more)

### Community 14 - "Archivist"
Cohesion: 0.04
Nodes (6): Archivist, _defang_call_tags(), Pulse, _decode_cursor(), _encode_cursor(), VectorStore

### Community 15 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (45): AdminGuardrailError, IAMDatabaseUnavailableError, IAMNotFoundError, IAMDatabasePool, _init_conn(), validate_membership_change(), append_audit_log(), count_pending_inbox() (+37 more)

### Community 16 - "live_api_adapter.py"
Cohesion: 0.04
Nodes (44): _sanitize_inline_text(), _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), _canonicalize_fix_id() (+36 more)

### Community 17 - "SlackChannel"
Cohesion: 0.04
Nodes (9): spawn_event_namer_task(), extract_tables(), format_event_summary(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel, resolve_slack_principal(), EventEvidence (+1 more)

### Community 18 - "EventDocument"
Cohesion: 0.04
Nodes (30): _buffer_recall_pulses(), _build_event_state_tail_block(), _init_tool_names(), _is_close_phase_fc(), _recall_hits_to_pulses(), _safe_bb_call(), _strip_tool_names(), _clean_lines() (+22 more)

### Community 19 - "nightwatcher.py"
Cohesion: 0.05
Nodes (31): PulseContext, ShiftIncident, ShiftInvestigation, ShiftReport, _append_user_turn(), _count_failed_clusters(), _describe_stream_timeout_failure(), _env_int() (+23 more)

### Community 21 - "blackboard.py"
Cohesion: 0.04
Nodes (36): AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ChatRequest, ChatResponse, CIAnalysis, EventInput (+28 more)

### Community 22 - "api/types.ts"
Cohesion: 0.03
Nodes (78): DEFAULT_LOGIN_DISCLAIMER, fetchMyPendingRequests(), patchMyPreferences(), submitOnboarding(), AdminSource, Agent, AppNode, ApprovalBinding (+70 more)

### Community 23 - "tool_gates.py"
Cohesion: 0.05
Nodes (76): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+68 more)

### Community 24 - "TopologyRepository"
Cohesion: 0.03
Nodes (5): Service, get_topology(), list_services(), calculate_health_from_argocd(), TopologyRepository

### Community 25 - "credentials.js"
Cohesion: 0.07
Nodes (67): removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), writeAgyMcpServer(), writeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT() (+59 more)

### Community 26 - "handlers_integration.py"
Cohesion: 0.05
Nodes (38): _alert_wrapper_retrigger(), _check_jira_event_binding(), _do_retrigger(), _emit_tool_result(), _extract_raw_attachment_markdown(), _extract_raw_attachment_markdown_with_meta(), _get_jira_reporter(), handle_attach_jira_file() (+30 more)

### Community 27 - "App.tsx"
Cohesion: 0.03
Nodes (17): setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AuthConfig, App(), AuthCallbackHandler(), CortexDevPage (+9 more)

### Community 28 - "useQueue.ts"
Cohesion: 0.06
Nodes (61): bulkDeleteObservations(), deleteObservation(), getActiveEvents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getEventObservations(), getEvents() (+53 more)

### Community 29 - "iam/models.py"
Cohesion: 0.06
Nodes (22): parse_onboarding_view_state(), register_onboarding_handlers(), _handle_view(), _resolve_and_submit(), DuplicatePendingRequestError, IAMValidationError, IdpManagedError, normalize_vcs_username() (+14 more)

### Community 30 - "normalize_email"
Cohesion: 0.06
Nodes (11): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, normalize_email(), ResourceAlreadyBoundError, IamAuditRecord (+3 more)

### Community 31 - "infer_tenant_stamp"
Cohesion: 0.07
Nodes (27): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, _degraded_allowed(), resolve_slack_followup_stamp() (+19 more)

### Community 32 - "._process_with_llm"
Cohesion: 0.03
Nodes (8): _batch_is_terminal_for_flush(), _BatchContext, _drain_recall_pulses(), _ensure_recall_tool_if_needed(), _QuotaShedState, RepetitionCollapse, _retry_backoff_delay(), _wait_for_user_admissible()

### Community 33 - "AssistanceRequestRecord"
Cohesion: 0.06
Nodes (14): register_iam_action_handlers(), _handle_action(), classify_onboarding(), MemoryOnboardingMixin, DecisionOutcome, IamNotifierPort, IAMOnboardingPort, AssistanceRequestRecord (+6 more)

### Community 34 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 35 - "ToolContext"
Cohesion: 0.06
Nodes (18): _consecutive_tpm_defers(), _emit_undelivered_tool_result(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent(), _max_tpm_reserve_defers() (+10 more)

### Community 36 - "GitHubAppAuth"
Cohesion: 0.05
Nodes (8): AsyncGitHubClient, _find_pem_file(), GitHubAppAuth, _handle_rate_limit(), MultiInstallationManager, _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 37 - "iam.ts"
Cohesion: 0.06
Nodes (52): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+44 more)

### Community 38 - "slack.py"
Cohesion: 0.06
Nodes (22): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), admit_slack_user(), _safe_stash(), _handle_open(), _PlanDecision, sign_onboarding_token(), handle_app_home_opened() (+14 more)

### Community 39 - "dashboard_ws.py"
Cohesion: 0.08
Nodes (26): _expired_principal(), _parse_ws_attachments(), _strip_expired_roles(), can_append_message(), resolve_chat_stamp(), TurnAttachment, ChatEventRequest, ChatEventResponse (+18 more)

### Community 40 - "_run"
Cohesion: 0.08
Nodes (6): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 41 - "math"
Cohesion: 0.06
Nodes (20): _safe_seconds(), _parse_priority_aging_sec(), make_token_flusher(), _flush_tokens(), run_loop(), touch_health(), build(), _loop() (+12 more)

### Community 42 - "DashboardWSAdapter"
Cohesion: 0.10
Nodes (4): DashboardWSAdapter, _is_jwt_expired(), _split_bindings(), prompt_display_name()

### Community 43 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 44 - "Any"
Cohesion: 0.08
Nodes (24): _build_active_overlay(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _close_unanswered_fc(), _collect_turn_overlay_part(), _extract_accepted_domain() (+16 more)

### Community 46 - "ws-client.js"
Cohesion: 0.07
Nodes (39): is429Error(), abortPendingWake(), buildRegisterPayload(), clearIdleTimer(), computeBackstopMs(), crypto, {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument } (+31 more)

### Community 47 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 48 - "AgentRegistry"
Cohesion: 0.09
Nodes (5): AgentConnection, AgentRegistry, _build_prompt(), dispatch_to_agent(), send_cancel()

### Community 49 - "d8_task_token.py"
Cohesion: 0.08
Nodes (13): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache (+5 more)

### Community 50 - "reconcile.py"
Cohesion: 0.07
Nodes (16): sanitize_redis_port(), _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay(), _build_redis_client() (+8 more)

### Community 51 - "jira_incident.py"
Cohesion: 0.07
Nodes (11): _adf_to_text(), _closed_statuses(), _closed_statuses_with_flag(), _escape_jql_string(), JiraIncidentAdapter, _lru_get(), _lru_set(), extract_jira_context() (+3 more)

### Community 52 - ".generate"
Cohesion: 0.09
Nodes (10): get_cache_control_controller(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _extract_call_syntax(), _extract_part_signature(), GeminiAdapter, _is_empty_sig_carrier() (+2 more)

### Community 53 - "lifespan.py"
Cohesion: 0.08
Nodes (17): invalidate_binding_cache(), collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop() (+9 more)

### Community 54 - "storage-recycler.js"
Cohesion: 0.08
Nodes (36): withTaskStorage(), MAX_TASK_WALL_MS, parsePositiveInt(), parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS (+28 more)

### Community 55 - "handlers_state.py"
Cohesion: 0.08
Nodes (19): handle_request_user_approval(), _reject_approval_request(), find_unreturned_routed_agents(), PendingApproval, normalize_gitlab_host(), _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha() (+11 more)

### Community 56 - ".start_event_loop"
Cohesion: 0.06
Nodes (5): get_infra_notify(), set_flow_collector(), _QueueEntry, StateWatcher, _Subscription

### Community 57 - "Any"
Cohesion: 0.08
Nodes (5): _get_canonical_or_alias(), VcsContext, VcsWorkItem, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 58 - "TokenMeter"
Cohesion: 0.06
Nodes (6): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), BoundedModelCounter, TokenMeter, TokenUsageDict

### Community 59 - "agent_ws_handler.py"
Cohesion: 0.10
Nodes (14): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _heartbeat() (+6 more)

### Community 60 - "KnowledgeGraphStore"
Cohesion: 0.11
Nodes (9): get_graph_context(), translate_to_lookups(), _acquire(), _acquire_public_slot(), _close_pool(), KnowledgeGraphStore, _resolve_kg_connect_args(), _sanitize() (+1 more)

### Community 61 - "ConversationTurn"
Cohesion: 0.14
Nodes (27): emit_tool_result(), _safe_int(), _coerce_turn_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_recall_pruned_turns(), _parse_turn_int() (+19 more)

### Community 62 - "WorkspaceScopeContext.tsx"
Cohesion: 0.10
Nodes (30): getWSAuthFailureCallback(), ScheduleItem, setScopeHeaderGetter(), WorkspaceScope, AuthGate(), UseWorkspaceShortcutsOptions, useAuth(), MessageHandler (+22 more)

### Community 64 - "formatter.py"
Cohesion: 0.08
Nodes (18): build_access_denied_home_view(), build_home_tab_view(), _context_line(), create_feedback_block(), _replace(), _format_attachments_summary(), format_plan_block(), format_task_card() (+10 more)

### Community 65 - "TaskTokenRedisAdapter"
Cohesion: 0.12
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 66 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.07
Nodes (5): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 67 - "jira.py"
Cohesion: 0.10
Nodes (15): get_user_from_slack(), UserContext, _degraded(), dismiss_proposals(), DismissRequest, approve_mission(), dismiss_mission(), _infer_phase() (+7 more)

### Community 68 - "archive_repo_memory.py"
Cohesion: 0.10
Nodes (9): keyset_rows(), OutageSwitch, InMemoryEventArchiveRepository, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key(), sanitize_archive_payload() (+1 more)

### Community 69 - "archive_repo_pg.py"
Cohesion: 0.08
Nodes (9): PgReportArchiveRepository, ensure_schema(), ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email(), tenant_sql_args() (+1 more)

### Community 70 - "Any"
Cohesion: 0.07
Nodes (4): _match(), _is_valid_token_delta(), persist_hourly_token_usage_to_redis(), _sanitize_hourly_field_part()

### Community 71 - "approval_decision.py"
Cohesion: 0.10
Nodes (14): resolve_approval_identity(), _process_decision(), handle_approve(), handle_approve_sha(), handle_reject(), execute_approval_decision(), ApprovalDecisionOutcome, build_approval_resolution_and_turn() (+6 more)

### Community 72 - "IAMRepositoryPort"
Cohesion: 0.07
Nodes (4): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, TeamRecord

### Community 73 - "useCortexData.ts"
Cohesion: 0.09
Nodes (32): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getRecentPulses(), ActiveEvent, CognitiveTopologyResponse, EventSource, MergeGraphInput (+24 more)

### Community 74 - "is_tenancy_enforced"
Cohesion: 0.10
Nodes (15): _cache_gen(), on_dm_message(), resolve_slack_target_channel(), _BindingSnapshot, current_cache_gen(), _current_gen(), get_all_team_slack_channels(), _get_lock() (+7 more)

### Community 75 - "LiveAPIAdapter"
Cohesion: 0.09
Nodes (3): _build_skill_refs(), _is_private_event(), LiveAPIAdapter

### Community 77 - "_filter_journal_entries_for_caller"
Cohesion: 0.07
Nodes (3): _filter_journal_entries_for_caller(), build_obs_point_pred(), get_global_observations()

### Community 78 - "ClaudeAdapter"
Cohesion: 0.10
Nodes (3): ClaudeAdapter, FunctionCall, LLMChunk

### Community 79 - "OpsStateContext.tsx"
Cohesion: 0.09
Nodes (26): dispatchOpsError(), generateObservationsReport(), getAgents(), getKargoStages(), notifyOnboardingRequired(), AgentRegistryEntry, ApprovalErrorKind, KargoStageStatus (+18 more)

### Community 80 - "ArchiveDatabasePool"
Cohesion: 0.09
Nodes (6): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 81 - "_handle_wake_register"
Cohesion: 0.09
Nodes (7): _handle_wake_register(), consume_wake_task(), _dispatch_timeout_s(), TaskBridge, event_session_tenant_kwargs(), set_registry_and_bridge(), TaskTokenClaims

### Community 83 - "planState.ts"
Cohesion: 0.11
Nodes (25): ConversationTurn, DiffFile, DiffHunk, DiffLine, isFileHeaderAt(), parseUnifiedDiff(), DeferCountdownState, useDeferCountdown() (+17 more)

### Community 84 - "http-handler.js"
Cohesion: 0.08
Nodes (23): getRemoteClustersMeta(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, fs, path, stageEventDocument(), state, { AGENT_CLI, AGENT_MODEL, DEFAULT_WORK_DIR, PORT, BRAIN_HTTP_URL, EVENT_ID }, { claudeMergeGuard } (+15 more)

### Community 85 - "._create_system_review_event"
Cohesion: 0.10
Nodes (8): _find_wait_turn(), _format_event_summary_prefix(), _is_event_closed_or_missing(), _is_jarvis_visible(), _is_numeric_timestamp(), _normalize_status(), _resolve_user_wait_state(), BrainIntrospectionPort

### Community 86 - "graphMerge.ts"
Cohesion: 0.09
Nodes (19): TopologyCommunity, buildMergedGraphData(), computeActiveEventRadius(), CortexView, EXEC_TYPES, formatCommunityLabel(), getNeuronColor(), getNeuronSize() (+11 more)

### Community 88 - "HeadhunterCircuitBreaker"
Cohesion: 0.08
Nodes (4): HeadhunterCircuitBreaker, on_headhunter_done(), _raise_if_systemic_failure(), start_headhunter_task()

### Community 89 - "flow.py"
Cohesion: 0.10
Nodes (7): FlowSnapshot, default_redis_health(), FlowCollector, get_flow_history(), get_flow_metrics(), get_flow_redis(), count_interactive_sessions()

### Community 90 - "token_meter.py"
Cohesion: 0.11
Nodes (9): build_extra_body(), _parse_ttl(), resolve_mode(), resolve_policy(), resolve_ttl_bounds(), normalize_location(), normalize_model_id(), record_and_log_token_usage() (+1 more)

### Community 91 - "archive_models.py"
Cohesion: 0.17
Nodes (14): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+6 more)

### Community 92 - "._cleanup_stale_events"
Cohesion: 0.07
Nodes (10): _clear_recall_emitted(), _clear_recall_pulses(), _count_trailing_brain_turns(), _find_unanswered_user_park(), _has_non_user_turns(), _is_seed_turn(), _parse_positive_int_env(), _resume_config() (+2 more)

### Community 94 - "fileAttachments.ts"
Cohesion: 0.11
Nodes (25): useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT, CRED_EXTS, encoder (+17 more)

### Community 96 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 97 - "graphSync.ts"
Cohesion: 0.13
Nodes (20): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+12 more)

### Community 98 - "tool_router.py"
Cohesion: 0.09
Nodes (6): can_transition_to_close(), has_unevaluated_close_blocker(), IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort, resolve_event_domain()

### Community 100 - "ArchiveAlertEvaluator"
Cohesion: 0.12
Nodes (4): ArchiveAlertEvaluator, IntervalGate, memory_ratio(), MemoryRelief

### Community 101 - "ColdLookupResult"
Cohesion: 0.13
Nodes (6): NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), ColdLookupResult

### Community 104 - "FailureLedger"
Cohesion: 0.11
Nodes (4): FailureLedger, is_oom(), is_transient(), LedgerReplayBuffer

### Community 105 - "PgEventArchiveRepository"
Cohesion: 0.10
Nodes (5): ArchiveCorruptError, build_upsert_args(), decode_event_doc(), PgEventArchiveRepository, sanitize_col()

### Community 106 - "compress_contents"
Cohesion: 0.10
Nodes (12): _contents_have_pruned_or_decayed(), compress_contents(), _compress_single_msg_parts(), contents_have_pruned_or_decayed(), estimate_msg_tokens(), estimate_tokens(), format_prune_notice(), _is_event_state_msg() (+4 more)

### Community 107 - "ArchiveQueueConsumer"
Cohesion: 0.11
Nodes (4): ArchiveQueueConsumer, ArchiveItemProcessor, ItemResult, _raw_exceeds_limit()

### Community 108 - "generate_observations_report"
Cohesion: 0.09
Nodes (9): render_pdf(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report(), rename_observation(), RenameRequest (+1 more)

### Community 109 - "claude-guard.js"
Cohesion: 0.13
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 110 - "ReflexSearcher"
Cohesion: 0.09
Nodes (3): _cancel_reflex_searcher(), ReflexSearcher, SentenceChunker

### Community 111 - "EventArchiveRepository"
Cohesion: 0.09
Nodes (3): CortexRepository, EventArchiveRepository, ReportArchiveRepository

### Community 112 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 113 - "ZsetKeysetCursor"
Cohesion: 0.13
Nodes (4): ZsetKeysetCursor, _missing(), trim_index(), ArchiveBackfillSweeper

### Community 114 - ".transition_escalation_to_suppression"
Cohesion: 0.13
Nodes (5): _incident_suppression_binding_key(), _incident_suppression_key(), _incident_suppression_ttl_s(), _resolve_suppression_ttl(), _valid_suppression_target()

### Community 115 - "cli-setup.js"
Cohesion: 0.13
Nodes (19): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+11 more)

### Community 117 - "slack_approvals.py"
Cohesion: 0.21
Nodes (11): build_writein_modal(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error(), split_approval_value() (+3 more)

### Community 118 - "filter_bound_records_for_request"
Cohesion: 0.12
Nodes (6): _incident_candidates(), list_incidents(), _kargo_candidates(), KargoStageSnapshot, list_failed_stages(), filter_bound_records_for_request()

### Community 119 - "ActiveStreamsContext.tsx"
Cohesion: 0.19
Nodes (15): ActiveStreamsProvider(), ActiveStreamsContext, ActiveStreamsState, DEFAULT_ACTIVE_STREAMS, useWSReconnect(), useActiveEvents(), useQueueInvalidation(), ActiveStream (+7 more)

### Community 120 - "vcs-mcp.js"
Cohesion: 0.10
Nodes (8): gh, GH_PR, gl, GL_MR, HANDLERS, { isPlainObj, hasOwn, redactTokens }, readline, TOOLS

### Community 121 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 123 - "create_schedule"
Cohesion: 0.11
Nodes (5): create_schedule(), get_schedule(), list_schedules(), toggle_schedule(), update_schedule()

### Community 124 - "catalog-skills.js"
Cohesion: 0.15
Nodes (14): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+6 more)

### Community 126 - "approval_blocks.py"
Cohesion: 0.24
Nodes (13): _bound_context(), build_binding_context_blocks(), build_frozen_binding_context_blocks(), _esc(), _safe_url(), _target_link(), build_approval_blocks(), _derive_writein_hmac_key() (+5 more)

### Community 127 - "slack_iam_blocks.py"
Cohesion: 0.23
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 128 - "orbitalPhysics.ts"
Cohesion: 0.18
Nodes (17): CommunitySeed, computeCommunityMotion(), computeNodeHome(), finiteOr(), getWorldRestPositions(), hashPhase(), isBeltCommunity(), isSimulatedNode() (+9 more)

### Community 129 - "AgentSessionStore"
Cohesion: 0.14
Nodes (6): AgentSession, AgentSessionStore, _norm_opt(), _norm_scope(), agent_ws_endpoint(), websocket_endpoint()

### Community 133 - "graph/types.ts"
Cohesion: 0.21
Nodes (13): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+5 more)

### Community 134 - "jenkins-mcp.js"
Cohesion: 0.24
Nodes (16): fetchBuildParameters(), handleLine(), handleToolCall(), https, httpsGetJson(), JENKINS_URL, jenkinsGetBuildStatus(), jenkinsGetRecentBuilds() (+8 more)

### Community 135 - "UserRecord"
Cohesion: 0.17
Nodes (7): TeamMembershipClaim, UserRecord, update_preferences(), _clean(), list_users(), _row_to_user(), upsert_jit_user()

### Community 140 - "maintainers.py"
Cohesion: 0.20
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 141 - "._convert_structured"
Cohesion: 0.14
Nodes (7): _append_user_turn(), _close_or_pad_pending_fc(), _coerce_part(), _decode_sig_bytes(), _is_function_response_part(), _strip_user_thought_signature(), _validated_parts()

### Community 142 - "archive_outage.py"
Cohesion: 0.16
Nodes (5): cold_tier_ready(), is_archive_unavailable(), is_missing_schema(), is_saturated(), missing_schema_sqlstate()

### Community 143 - "subreaper.py"
Cohesion: 0.18
Nodes (6): handler(), main(), setup_subreaper(), install(), _make_hook(), restore()

### Community 144 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 151 - "slack_signing.py"
Cohesion: 0.29
Nodes (6): derive_slack_hmac_key(), sign_card_token(), _sign_token(), verify_card_token(), verify_onboarding_token(), _verify_token()

### Community 153 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 157 - "archive_raw_sha1.py"
Cohesion: 0.22
Nodes (6): _accepts_param(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1(), warm_copy_confirmed()

### Community 158 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 160 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 162 - "fermatLayout.ts"
Cohesion: 0.24
Nodes (12): computeFermatLayout(), DUST_BELT_INNER_R, DUST_BELT_OUTER_R, hashUnitSigned(), layoutNebulae(), layoutOrbit(), MAX_ORBIT_DISCS, ORBIT_EVEN_TIER_R (+4 more)

### Community 163 - "hashlib"
Cohesion: 0.27
Nodes (5): build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json(), sha8_text()

### Community 167 - "event_namer.py"
Cohesion: 0.23
Nodes (4): generate_event_title(), get_adapter(), _get_semaphore(), sanitize_title()

### Community 168 - "blackboard-mcp.js"
Cohesion: 0.25
Nodes (8): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS

### Community 169 - "kubearchive-mcp.js"
Cohesion: 0.22
Nodes (7): enc(), handleToolCall(), https, httpsGet(), readline, rl, TOOLS

### Community 170 - "team-chat-mcp.js"
Cohesion: 0.27
Nodes (9): ALL_TOOLS, getTools(), handleToolCall(), http, httpGet(), httpPost(), readline, rl (+1 more)

### Community 171 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 173 - "tenant_tail.py"
Cohesion: 0.29
Nodes (6): can_cross_event_mutate(), _check_cross_event(), _clean_part(), _event_source(), format_tenant_overlay(), _same_private_owner()

### Community 175 - "communityHulls.ts"
Cohesion: 0.22
Nodes (8): createCachedBucketHullComputer(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), NebulaParticle, nebulaParticleCache, CommunityHull, Point2D

### Community 176 - "SecurityError"
Cohesion: 0.24
Nodes (4): _check_security(), safe_execution(), wrapper(), SecurityError

### Community 177 - "state.js"
Cohesion: 0.22
Nodes (8): redactDiagnosticText(), { AGENT_ROLE }, _blackboardTurns, _inboundMessages, { redactDiagnosticText }, sanitizePoisonReason(), _taskTokens, _teammateMessages

### Community 178 - "journal-mcp.js"
Cohesion: 0.22
Nodes (6): handleToolCall(), http, httpGet(), readline, rl, TOOLS

### Community 182 - "parseReport.ts"
Cohesion: 0.24
Nodes (9): JournalEntry, KNOWN_SECTIONS, ParsedReport, ParsedSection, ParsedTurn, parseJournal(), parseReportMarkdown(), parseTurns() (+1 more)

### Community 183 - "process-group.js"
Cohesion: 0.44
Nodes (8): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn()

### Community 185 - "_clean_neuron_id"
Cohesion: 0.33
Nodes (5): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), _parse_props(), _sanitize()

### Community 187 - "build_gate_context"
Cohesion: 0.22
Nodes (4): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index()

### Community 191 - "onboarding_blocks.py"
Cohesion: 0.54
Nodes (4): build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 194 - "cheap_candidates"
Cohesion: 0.32
Nodes (3): cheap_candidates(), fetch_docs(), _get_many()

### Community 196 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 200 - "useWebGLRecovery.ts"
Cohesion: 0.38
Nodes (6): probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS, STABLE_RESET_MS, useWebGLRecovery()

### Community 201 - "clipboard.ts"
Cohesion: 0.43
Nodes (6): ANSI_SEQUENCES, CLIPBOARD_UNSAFE_CHARS, copyLogLines(), sanitizeClipboardLog(), sanitizeClipboardText(), stripAnsiSequences()

### Community 203 - "._extract_bot_instructions"
Cohesion: 0.53
Nodes (4): _is_container_terminated(), _is_fence_close(), _match_fence_open(), _prefix_tokens()

### Community 204 - "_compute_processed_up_to"
Cohesion: 0.33
Nodes (3): _compute_processed_up_to(), _is_participant_turn(), _is_steering_turn()

### Community 211 - "stripAnsi.ts"
Cohesion: 0.40
Nodes (4): annotationReplacer(), PIPELINE_ANNOTATION_RE, REDACTION_TRIGGER_KEYWORDS, stripJenkinsNoise()

### Community 219 - "useChat.ts"
Cohesion: 0.60
Nodes (4): createChatEvent(), TurnAttachment, ChatParams, useChat()

### Community 229 - "safeOpen.ts"
Cohesion: 0.83
Nodes (3): parseHttpUrl(), safeHttpUrl(), safeOpen()

## Knowledge Gaps
- **137 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `tenant_http_helpers.py`, `queue.py`, `Brain`, `brain.py`, `os`, `auth.py`, `typing`, `main.py`, `live_api_adapter.py`, `SlackChannel`, `EventDocument`, `nightwatcher.py`, `blackboard.py`, `TopologyRepository`, `infer_tenant_stamp`, `slack.py`, `dashboard_ws.py`, `math`, `DashboardWSAdapter`, `KargoObserver`, `handlers_state.py`, `agent_ws_handler.py`, `ConversationTurn`, `jira.py`, `Any`, `is_tenancy_enforced`, `LiveAPIAdapter`, `._write_event_in_pipe`, `_filter_journal_entries_for_caller`, `flow.py`, `archive_models.py`, `BrainSkillLoader`, `tool_router.py`, `ArchiveAlertEvaluator`, `ColdLookupResult`, `ArchiveQueueConsumer`, `generate_observations_report`, `PulseBatch`, `ZsetKeysetCursor`, `.transition_escalation_to_suppression`, `create_schedule`, `HeadhunterJira`, `ArchitectureEvent`, `._validate_gitlab_ids`, `ScheduleRepository`, `event_namer.py`, `ArchiveReportWriter`, `ConversationMessage`, `._update_event_vcs_context`, `update_notebook_note`, `._restage_pending_signal`, `._stage_pending_signal`, `._count_pending`, `._downsample_snapshots`, `.is_github_pr_feedback_seen`, `delete_notebook_note`, `.cleanup_stale_services`, `._commit_pending_signal`, `._drain_pending`, `.drain_notes`, `.get_edge_metadata`, `.add_edge`, `.commit_inflight`, `.count_user_schedules`, `.create_conversation`, `.get_closed_event_ids`, `.get_github_pr_feedback_cursor`, `.get_github_pr_feedback_rounds`, `.get_or_set_github_review_response_watermark`, `.get_proposals`, `.has_staged_escalation`, `.increment_digest_retries`, `.is_feedback_note_sent`, `.is_wakeup_note_seen`, `.list_shift_reports`, `.mark_feedback_sent`, `.mark_github_pr_feedback_cap_notified`, `.persist_flow_snapshot`, `.persist_shift_report`, `.refresh_inflight_ttl`, `.register_service_ips`, `.requeue_schedule`, `.set_escalation_flag`, `.set_event_anchor_nx`, `.set_jenkins_last_outage_fingerprint`, `.update_service_argocd_status`, `.update_service_discovery`?**
  _High betweenness centrality (0.123) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `tenant_http_helpers.py` be split into smaller, more focused modules?**
  _Cohesion score 0.02944657152801949 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `AgentSessionStore`, `JarvisPeerPort`, `brain.py`, `queue.py`, `BlackboardState`, `PrincipalContext`, `main.py`, `Archivist`, `SlackChannel`, `EventDocument`, `BrainLifecyclePort`, `blackboard.py`, `._extract_context_flags`, `infer_tenant_stamp`, `._process_with_llm`, `IdleTimeoutManager`, `slack.py`, `dashboard_ws.py`, `DashboardWSAdapter`, `ReconcileScheduler`, `Any`, `.start_event_loop`, `ConversationTurn`, `Any`, `is_tenancy_enforced`, `._escalation_blocked`, `._extract_bot_instructions`, `flow.py`, `._cleanup_stale_events`, `BrainSkillLoader`, `.count_global_wip`, `.set_headhunter_close_signal`, `._check_chat_staleness`, `._check_jarvis_staleness`, `ReflexSearcher`, `.get_incident_adapter`, `.get_skill_loader`, `.get_staleness_guard_metrics`, `.has_jarvis_waiters`, `._is_event_deferred`, `.is_waiting_for_user`, `.set_ephemeral_provisioner`, `PulseBatch`?**
  _High betweenness centrality (0.060) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `queue.py` be split into smaller, more focused modules?**
  _Cohesion score 0.02735587130491589 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `queue.py`, `Brain`, `brain.py`, `os`, `BlackboardState`, `GitHubPlatform`, `auth.py`, `GitLabPlatform`, `live_api_adapter.py`, `SlackChannel`, `BrainLifecyclePort`, `EventDocument`, `EventRepository`, `blackboard.py`, `handlers_planning.py`, `handlers_integration.py`, `._process_with_llm`, `ToolContext`, `slack.py`, `dashboard_ws.py`, `DashboardWSAdapter`, `Any`, `reconcile.py`, `handlers_state.py`, `Any`, `formatter.py`, `approval_decision.py`, `is_tenancy_enforced`, `LiveAPIAdapter`, `_compute_processed_up_to`, `._write_event_in_pipe`, `Aligner`, `._cleanup_stale_events`, `tool_router.py`, `approval_blocks.py`?**
  _High betweenness centrality (0.051) - this node is a cross-community bridge._