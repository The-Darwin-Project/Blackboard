# Graph Report - Blackboard  (2026-12-31)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8492 nodes · 22140 edges · 257 communities (155 shown, 102 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 1899 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `a2c46d02`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- PrincipalContext
- Brain
- queue.py
- re
- typing
- IAMError
- state/ports.py
- src/models.py
- types.py
- is_tenancy_enforced
- GitHubPlatform
- auth.py
- iam/models.py
- Headhunter
- client.ts
- GitLabPlatform
- brain.py
- IAMNotFoundError
- main.py
- EventRepository
- Archivist
- jira.py
- nightwatcher.py
- blackboard.py
- UserRecord
- api/types.ts
- EventEvidence
- tool_gates.py
- credentials.js
- TokenMeter
- ._process_with_llm
- WorkspaceScopeContext.tsx
- LiveAPIAdapter
- cli-executor.js
- DashboardWSAdapter
- _run
- App.tsx
- useQueue.ts
- iam.ts
- agent_ws_handler.py
- AgentRegistry
- _BrainToolContext
- context_parts.py
- ws-client.js
- ArgoCDInstanceConfig
- KargoObserver
- observations_reporter.py
- IAMRepositoryPort
- BrainSkillLoader
- ArgoCDRestClient
- storage-recycler.js
- .generate
- attachments.py
- ArgoCDObserver
- vcs_approval.py
- VcsPlatformPort
- KnowledgeGraphStore
- ToolContext
- ._poll_pr_feedback
- Aligner
- SlackChannel
- useCortexData.ts
- lifespan.py
- live_api_adapter.py
- .append_and_broadcast
- AgentClient
- ClaudeAdapter
- cache.py
- archive_rebuild_cursor.py
- TaskTokenRedisAdapter
- ArchiveDatabasePool
- ._persist_platform_snapshot
- TopologyRepository
- planState.ts
- http-handler.js
- ArchiveTenantFilter
- graphMerge.ts
- EphemeralProvisioner
- HeadhunterJira
- resolve_slack_principal
- argocd_instances.py
- SlackAccessGate
- fileAttachments.ts
- KubernetesSpawnHealthAdapter
- ConversationTurn
- K8sArgoCDSecretResolver
- llm_error_classifier.py
- build
- graphSync.ts
- PulseBatch
- ArgoCDObserverManager
- observations_mgmt.py
- ref_react
- JenkinsObserver
- JiraIncidentAdapter
- JarvisPeerPort
- d8_task_token.py
- AsyncGitHubClient
- claude-guard.js
- JenkinsAdapter
- ReflexSearcher
- handlers_state.py
- HeadhunterCircuitBreaker
- GitHubAppAuth
- cli-setup.js
- _resolve_phase
- handle_message_agent
- ._authorize_plan_decision
- format_event_summary
- vcs-mcp.js
- StateWatcher
- topology_assembler.py
- FairQueue
- ActiveStreamsContext.tsx
- catalog-skills.js
- orbitalPhysics.ts
- AgentSessionStore
- maintainers.py
- Any
- jarvis_ack.py
- ReconcileScheduler
- ObservationRepository
- graph/types.ts
- _reconcile
- jenkins-mcp.js
- scheduling/__init__.py
- JenkinsPlatformPort
- tool_router.py
- useArgoCDInstances.ts
- PinnedDnsNetworkBackend
- adf_to_markdown
- RegNonceSecretPort
- ._tool_send_event_message
- OIDCKeyAdapter
- format_jira_for_llm
- ._convert_structured
- Any
- ZsetKeysetCursor
- subreaper.py
- ._poll_and_stage
- ._handle_legacy_turn
- slack_iam_blocks.py
- admit_slack_user
- ._ingest_mention
- get_redis
- ScheduleCreateRequest
- create_schedule
- generate_map.py
- normalize_server_url
- .start_event_loop
- FlowCollector
- handlers_planning.py
- ._process_candidates
- ScheduleRepository
- ArchiveQueueConsumer
- archive_worker_status.py
- Protocol
- MultiInstallationManager
- ._extract_context_flags
- spawn_event_namer_task
- _as_dict
- CacheControlController
- build_gate_context
- evaluate_gates
- get_flow_redis
- IdleTimeoutManager
- FailureLedger
- fermatLayout.ts
- ._cleanup_stale_events
- ._dispatch_feedback
- LedgerReplayBuffer
- blackboard-mcp.js
- kubearchive-mcp.js
- team-chat-mcp.js
- usage-tracker.js
- K8sNonceSecretAdapter
- PgEventArchiveRepository
- GitLabTokenAuth
- communityHulls.ts
- safeMarkdownPlugins.ts
- SecurityError
- state.js
- journal-mcp.js
- approval_binding_blocks.py
- ArchiveAlertEvaluator
- ArchiveItemProcessor
- parseReport.ts
- SchemaGuard
- process-group.js
- _clean_neuron_id
- _emit_tool_result
- BrainLifecyclePort
- Trigger
- ArchiveReportWriter
- EventArchiveRepository
- handle_notify_user_slack
- IntervalGate
- MemoryRelief
- cheap_candidates
- safeMarkdownSchema.ts
- update_notebook_note
- Backoff
- PgReportArchiveRepository
- useWebGLRecovery.ts
- clipboard.ts
- io
- ._extract_bot_instructions
- TimeKeeperObserver
- OIDCKeyPrewarmMiddleware
- ArchiveBackfillSweeper
- stripAnsi.ts
- dex_proxy
- lensAnimator.ts
- handle_recall_pruned_turns
- starterChips.ts
- delete_notebook_note
- safeOpen.ts
- _WSFrameFilter
- estimate_content_tokens
- is_unsupported_cache_control_error
- get_intermediate_tools
- _parse_drain_timeout
- _patch_enum_fields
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
- `_find_wait_turn()` --uses--> `EventDocument`  [INFERRED]
  src/adapters/live_api_adapter.py → src/models.py
- `_resolve_user_wait_state()` --uses--> `EventDocument`  [INFERRED]
  src/adapters/live_api_adapter.py → src/models.py
- `Archivist` --uses--> `EventDocument`  [INFERRED]
  src/agents/archivist.py → src/models.py
- `_batch_is_terminal_for_flush()` --uses--> `EventDocument`  [INFERRED]
  src/agents/brain.py → src/models.py
- `Brain` --uses--> `EventDocument`  [INFERRED]
  src/agents/brain.py → src/models.py

## Import Cycles
- 3-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/models.py -> src/auth.py`
- 3-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/runtime.py -> src/auth.py`
- 4-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/authz_tenancy.py -> src/iam/models.py -> src/auth.py`

## Communities (257 total, 102 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (9): _filter_journal_entries_for_caller(), EventDocument, PendingApproval, get_service_details(), get_topology(), list_services(), BlackboardState, _match() (+1 more)

### Community 1 - "PrincipalContext"
Cohesion: 0.03
Nodes (69): get_cache_control_controller(), require_authenticated_if_enabled(), get_blackboard(), get_kg_store(), get_pulse_tracker(), extract_requested_scope(), require_tenant_read(), PrincipalContext (+61 more)

### Community 2 - "Brain"
Cohesion: 0.02
Nodes (12): Brain, on_huddle(), on_progress(), _persist_session(), on_huddle(), on_progress(), _is_automated_nudge(), _is_participant_turn() (+4 more)

### Community 3 - "queue.py"
Cohesion: 0.02
Nodes (91): resolve_lesson_source_team_id(), get_token_meter(), can_override_domain(), get_archivist(), EventStatus, get_event_document(), report_tampering(), _busy_lock_response() (+83 more)

### Community 4 - "re"
Cohesion: 0.02
Nodes (57): _annotation_replace(), _strip_pipeline_annotations(), _closed_statuses(), _closed_statuses_with_flag(), _maybe_await(), _sanitize_lesson_text(), _sanitize_recalled(), _extract_raw_attachment_markdown() (+49 more)

### Community 5 - "typing"
Cohesion: 0.03
Nodes (26): _secret_name(), loads_dict(), __getattr__(), _encode_cursor(), FlowMetricsResponse, FlowSnapshot, _decode_b64url_json_dict(), is_jwt_token() (+18 more)

### Community 6 - "IAMError"
Cohesion: 0.03
Nodes (64): is_effective_iam_active(), require_iam_enabled(), require_platform_admin(), collect_extra_lookup_groups(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap() (+56 more)

### Community 7 - "state/ports.py"
Cohesion: 0.03
Nodes (44): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+36 more)

### Community 8 - "src/models.py"
Cohesion: 0.02
Nodes (65): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _safe_text(), sign_writein_metadata(), verify_writein_metadata(), build_access_denied_home_view(), build_event_report_md() (+57 more)

### Community 9 - "types.py"
Cohesion: 0.03
Nodes (51): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), _safe_seconds(), get_quota_tracker() (+43 more)

### Community 10 - "is_tenancy_enforced"
Cohesion: 0.03
Nodes (49): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), _degraded_allowed(), resolve_slack_followup_stamp(), can_slack_user_mutate_event() (+41 more)

### Community 11 - "GitHubPlatform"
Cohesion: 0.02
Nodes (6): _get_static_maintainer_emails(), GitHubPlatform, _add_fail(), _poll_one(), _poll_one(), BoolOutcome

### Community 12 - "auth.py"
Cohesion: 0.04
Nodes (56): approval_denial_detail(), can_append_message(), can_approve_event(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket() (+48 more)

### Community 13 - "iam/models.py"
Cohesion: 0.04
Nodes (39): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), post_slack_ephemeral_error(), register_iam_action_handlers() (+31 more)

### Community 14 - "Headhunter"
Cohesion: 0.03
Nodes (15): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+7 more)

### Community 15 - "client.ts"
Cohesion: 0.03
Nodes (104): ApiError, applyLessons(), approveEvent(), closeEvent(), correctMemory(), createKnowledge(), createLesson(), createSchedule() (+96 more)

### Community 16 - "GitLabPlatform"
Cohesion: 0.04
Nodes (7): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 17 - "brain.py"
Cohesion: 0.04
Nodes (53): _batch_is_terminal_for_flush(), _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx() (+45 more)

### Community 18 - "IAMNotFoundError"
Cohesion: 0.06
Nodes (49): IAMNotFoundError, TeamMembershipClaim, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins() (+41 more)

### Community 19 - "main.py"
Cohesion: 0.03
Nodes (46): Architect, should_start_headhunter(), set_incident_options(), SysAdmin, TaskBridge, set_oidc_adapter(), archive_read_enabled(), archivist_worker_external() (+38 more)

### Community 21 - "Archivist"
Cohesion: 0.04
Nodes (4): Archivist, _defang_call_tags(), _decode_cursor(), VectorStore

### Community 22 - "jira.py"
Cohesion: 0.05
Nodes (34): SlackIamNotifier, _acquire_hh_poll_lock(), _actor_label(), approve_mission(), _assign_and_transition_todo(), _build_live_event_map(), _fetch_one(), _check_active_event_conflict() (+26 more)

### Community 23 - "nightwatcher.py"
Cohesion: 0.04
Nodes (32): record_token_usage(), PulseContext, ShiftIncident, ShiftInvestigation, ShiftReport, _append_user_turn(), _count_failed_clusters(), _describe_stream_timeout_failure() (+24 more)

### Community 24 - "blackboard.py"
Cohesion: 0.04
Nodes (21): ArchitectureEvent, EventType, HealthStatus, MessageStatus, NodeType, claim_batch(), oom_tail(), _accepts_param() (+13 more)

### Community 25 - "UserRecord"
Cohesion: 0.06
Nodes (16): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError, IdpManagedError (+8 more)

### Community 26 - "api/types.ts"
Cohesion: 0.03
Nodes (82): DEFAULT_LOGIN_DISCLAIMER, fetchMyPendingRequests(), patchMyPreferences(), submitOnboarding(), AdminSource, Agent, AppNode, ApprovalBinding (+74 more)

### Community 27 - "EventEvidence"
Cohesion: 0.05
Nodes (30): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+22 more)

### Community 28 - "tool_gates.py"
Cohesion: 0.05
Nodes (76): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+68 more)

### Community 29 - "credentials.js"
Cohesion: 0.07
Nodes (67): removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), writeAgyMcpServer(), writeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT() (+59 more)

### Community 30 - "TokenMeter"
Cohesion: 0.04
Nodes (14): _parse_ttl(), resolve_mode(), resolve_policy(), resolve_ttl_bounds(), BoundedTeamCounter, normalize_location(), normalize_model_id(), normalize_team_id() (+6 more)

### Community 31 - "._process_with_llm"
Cohesion: 0.03
Nodes (12): _BatchContext, _ensure_recall_tool_if_needed(), _is_close_phase_fc(), _QuotaShedState, RepetitionCollapse, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools() (+4 more)

### Community 32 - "WorkspaceScopeContext.tsx"
Cohesion: 0.06
Nodes (53): bulkDeleteObservations(), deleteObservation(), getEventObservations(), getEvents(), getFlowHistory(), getFlowMetrics(), getGlobalObservations(), getGraphData() (+45 more)

### Community 34 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 35 - "DashboardWSAdapter"
Cohesion: 0.09
Nodes (9): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), _strip_expired_roles(), WSClientSession (+1 more)

### Community 36 - "_run"
Cohesion: 0.07
Nodes (8): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3(), apply_schema_v4(), _quote_ident()

### Community 37 - "App.tsx"
Cohesion: 0.06
Nodes (27): getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), fetchIamMe(), AuthConfig, WSMessage (+19 more)

### Community 38 - "useQueue.ts"
Cohesion: 0.06
Nodes (50): dispatchOpsError(), generateObservationsReport(), getActiveEvents(), getAgents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getHeadhunterPending() (+42 more)

### Community 39 - "iam.ts"
Cohesion: 0.06
Nodes (51): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+43 more)

### Community 40 - "agent_ws_handler.py"
Cohesion: 0.08
Nodes (17): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+9 more)

### Community 41 - "AgentRegistry"
Cohesion: 0.08
Nodes (6): AgentConnection, AgentRegistry, _build_prompt(), consume_wake_task(), dispatch_to_agent(), send_cancel()

### Community 43 - "context_parts.py"
Cohesion: 0.07
Nodes (23): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), extract_model_parts() (+15 more)

### Community 44 - "ws-client.js"
Cohesion: 0.07
Nodes (39): is429Error(), abortPendingWake(), buildRegisterPayload(), clearIdleTimer(), computeBackstopMs(), crypto, {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument } (+31 more)

### Community 45 - "ArgoCDInstanceConfig"
Cohesion: 0.09
Nodes (10): _seed_on_iam_recovery(), ArgoCDInstanceConfig, ArgoCDInstancePatch, ArgoCDInstanceStorePort, _build_default_seed_config(), _is_unhealthy_db_error(), MemoryArgoCDInstanceStore, PostgresArgoCDInstanceStore (+2 more)

### Community 46 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 47 - "observations_reporter.py"
Cohesion: 0.08
Nodes (23): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, handle_google_web_search(), _sanitize_jira_block() (+15 more)

### Community 48 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (4): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, TeamRecord

### Community 50 - "ArgoCDRestClient"
Cohesion: 0.09
Nodes (12): ArgoCDAuthError, ArgoCDClientError, ArgoCDErrorReason, ArgoCDResourceVersionExpiredError, ArgoCDRestClient, _run(), ArgoCDStreamLimitError, _canonical_endpoint() (+4 more)

### Community 51 - "storage-recycler.js"
Cohesion: 0.08
Nodes (36): withTaskStorage(), MAX_TASK_WALL_MS, parsePositiveInt(), parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS (+28 more)

### Community 52 - ".generate"
Cohesion: 0.10
Nodes (11): get_cache_control_controller(), build_extra_body(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _extract_call_syntax(), _extract_part_signature(), GeminiAdapter (+3 more)

### Community 53 - "attachments.py"
Cohesion: 0.09
Nodes (22): TurnAttachment, ChatEventRequest, ChatEventResponse, _create_followup(), AttachmentValidationError, _data_url(), is_credential_file(), _kind() (+14 more)

### Community 54 - "ArgoCDObserver"
Cohesion: 0.07
Nodes (5): ArgoCDObserver, _extract_app_source(), _parse_namespace_filter(), _safe_error_reason(), _sanitize_remote_str()

### Community 55 - "vcs_approval.py"
Cohesion: 0.09
Nodes (21): get_installation_manager(), get_gitlab_auth(), normalize_gitlab_host(), ApprovalDriftResult, check_approval_sha_drift(), _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha() (+13 more)

### Community 56 - "VcsPlatformPort"
Cohesion: 0.07
Nodes (3): _get_canonical_or_alias(), VcsWorkItem, VcsPlatformPort

### Community 57 - "KnowledgeGraphStore"
Cohesion: 0.11
Nodes (9): get_graph_context(), translate_to_lookups(), _acquire(), _acquire_public_slot(), _close_pool(), KnowledgeGraphStore, _resolve_kg_connect_args(), _sanitize() (+1 more)

### Community 58 - "ToolContext"
Cohesion: 0.09
Nodes (10): _consecutive_tpm_defers(), handle_report_incident(), handle_select_agent(), _max_tpm_reserve_defers(), handle_search_open_incidents(), handle_defer_event(), handle_hold_watch(), handle_respond_to_jarvis() (+2 more)

### Community 59 - "._poll_pr_feedback"
Cohesion: 0.06
Nodes (10): _bot_login(), _csv_env(), _consider(), _one(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts() (+2 more)

### Community 62 - "useCortexData.ts"
Cohesion: 0.09
Nodes (32): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getRecentPulses(), ActiveEvent, CognitiveTopologyResponse, EventSource, MergeGraphInput (+24 more)

### Community 63 - "lifespan.py"
Cohesion: 0.10
Nodes (14): invalidate_binding_cache(), on_iam_healthy(), _health_supervisor_loop(), init_iam_lifespan(), shutdown_iam_lifespan(), _stop_step(), JITIdentityReconciler, _lower_set() (+6 more)

### Community 64 - "live_api_adapter.py"
Cohesion: 0.10
Nodes (9): _find_wait_turn(), _format_event_summary_prefix(), _is_event_closed_or_missing(), _is_jarvis_visible(), _is_numeric_timestamp(), _normalize_status(), _resolve_user_wait_state(), _sanitize_inline_text() (+1 more)

### Community 65 - ".append_and_broadcast"
Cohesion: 0.13
Nodes (19): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_greenwave(), handle_retrigger_jenkins_build(), handle_consult_deep_memory() (+11 more)

### Community 67 - "ClaudeAdapter"
Cohesion: 0.10
Nodes (3): ClaudeAdapter, FunctionCall, LLMChunk

### Community 68 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 69 - "archive_rebuild_cursor.py"
Cohesion: 0.12
Nodes (13): bulk_read_scope(), clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep(), next_outage_backoff() (+5 more)

### Community 70 - "TaskTokenRedisAdapter"
Cohesion: 0.12
Nodes (7): _decode(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 72 - "ArchiveDatabasePool"
Cohesion: 0.09
Nodes (6): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 73 - "._persist_platform_snapshot"
Cohesion: 0.08
Nodes (4): JiraPlatformSnapshot, PlatformBreakerStatus, redact_error_text(), on_headhunter_done()

### Community 75 - "planState.ts"
Cohesion: 0.11
Nodes (25): ConversationTurn, DiffFile, DiffHunk, DiffLine, isFileHeaderAt(), parseUnifiedDiff(), DeferCountdownState, useDeferCountdown() (+17 more)

### Community 76 - "http-handler.js"
Cohesion: 0.08
Nodes (23): getRemoteClustersMeta(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, fs, path, stageEventDocument(), state, { AGENT_CLI, AGENT_MODEL, DEFAULT_WORK_DIR, PORT, BRAIN_HTTP_URL, EVENT_ID }, { claudeMergeGuard } (+15 more)

### Community 77 - "ArchiveTenantFilter"
Cohesion: 0.08
Nodes (6): ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), _norm_email(), tenant_sql_args(), EscalationRepository

### Community 78 - "graphMerge.ts"
Cohesion: 0.09
Nodes (19): TopologyCommunity, buildMergedGraphData(), computeActiveEventRadius(), CortexView, EXEC_TYPES, formatCommunityLabel(), getNeuronColor(), getNeuronSize() (+11 more)

### Community 82 - "resolve_slack_principal"
Cohesion: 0.11
Nodes (8): get_user_from_slack(), handle_app_home_opened(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), _refresh_home(), resolve_slack_principal(), _degraded()

### Community 83 - "argocd_instances.py"
Cohesion: 0.13
Nodes (13): ArgoCDInstanceRuntimeStatus, ArgoCDInstanceCreateRequest, ArgoCDInstanceUpdateRequest, create_argocd_instance(), delete_argocd_instance(), list_argocd_instances(), _normalize_server_url(), _require_store() (+5 more)

### Community 85 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (26): EMPTY, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT, CRED_EXTS (+18 more)

### Community 86 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.10
Nodes (3): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnPollResult

### Community 87 - "ConversationTurn"
Cohesion: 0.13
Nodes (15): handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_positive_int(), _parse_poll_interval(), _reject_context_conflict(), _valid_gh_segment() (+7 more)

### Community 88 - "K8sArgoCDSecretResolver"
Cohesion: 0.11
Nodes (7): ArgoCDCredentials, ArgoCDSecretError, ArgoCDSecretErrorReason, ArgoCDSecretResolverPort, _decode_b64_utf8(), K8sArgoCDSecretResolver, _reject_control_chars()

### Community 89 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 90 - "build"
Cohesion: 0.12
Nodes (11): make_token_flusher(), _flush_tokens(), run_loop(), touch_health(), build(), _loop(), main(), _parse_interval() (+3 more)

### Community 91 - "graphSync.ts"
Cohesion: 0.13
Nodes (20): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+12 more)

### Community 92 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 93 - "ArgoCDObserverManager"
Cohesion: 0.13
Nodes (3): ArgoCDObserverManager, _config_signature(), _ManagedEntry

### Community 95 - "observations_mgmt.py"
Cohesion: 0.11
Nodes (9): render_pdf(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report(), rename_observation(), RenameRequest (+1 more)

### Community 96 - "ref_react"
Cohesion: 0.11
Nodes (14): createChatEvent(), TurnAttachment, useWorkspaceShortcuts(), UseWorkspaceShortcutsOptions, ChatParams, useChat(), useDismissOnOutsideOrEscape(), handleKeyDown() (+6 more)

### Community 98 - "JiraIncidentAdapter"
Cohesion: 0.11
Nodes (4): _escape_jql_string(), JiraIncidentAdapter, _lru_get(), _lru_set()

### Community 100 - "d8_task_token.py"
Cohesion: 0.12
Nodes (12): _is_external_d8_request(), _renew_if_valid_path(), resolve_d8_optional_caller(), _build_principal(), extract_task_token(), get_task_token_missing_counts(), is_verified_global_task_token_for_event(), record_task_token_missing() (+4 more)

### Community 101 - "AsyncGitHubClient"
Cohesion: 0.16
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 102 - "claude-guard.js"
Cohesion: 0.13
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 105 - "handlers_state.py"
Cohesion: 0.13
Nodes (10): _resolve_escalation_scope(), handle_classify_event(), handle_close_event(), handle_request_user_approval(), handle_wait_for_user(), _maybe_refresh_incident_suppression(), _reject_approval_request(), find_unreturned_routed_agents() (+2 more)

### Community 108 - "cli-setup.js"
Cohesion: 0.13
Nodes (19): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+11 more)

### Community 110 - "handle_message_agent"
Cohesion: 0.13
Nodes (8): _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), _resolve_event_agent_conn(), _sticky_work_style(), handle_wait_for_agent()

### Community 111 - "._authorize_plan_decision"
Cohesion: 0.15
Nodes (8): _escape_mrkdwn(), format_frozen_approval_blocks(), _process_decision(), _PlanDecision, handle_approve(), handle_approve_sha(), handle_reject(), DecisionRequest

### Community 112 - "format_event_summary"
Cohesion: 0.12
Nodes (8): _context_line(), format_event_summary(), format_plan_block(), format_task_card(), format_tool_result_blocks(), format_turn(), _section(), _truncate()

### Community 113 - "vcs-mcp.js"
Cohesion: 0.10
Nodes (8): gh, GH_PR, gl, GL_MR, HANDLERS, { isPlainObj, hasOwn, redactTokens }, readline, TOOLS

### Community 114 - "StateWatcher"
Cohesion: 0.13
Nodes (3): _QueueEntry, StateWatcher, _Subscription

### Community 115 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 117 - "ActiveStreamsContext.tsx"
Cohesion: 0.19
Nodes (14): ActiveStreamsProvider(), ActiveStreamsContext, ActiveStreamsState, DEFAULT_ACTIVE_STREAMS, useWSReconnect(), useQueueInvalidation(), ActiveStream, applyProgress() (+6 more)

### Community 118 - "catalog-skills.js"
Cohesion: 0.15
Nodes (14): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+6 more)

### Community 119 - "orbitalPhysics.ts"
Cohesion: 0.18
Nodes (17): CommunitySeed, computeCommunityMotion(), computeNodeHome(), finiteOr(), getWorldRestPositions(), hashPhase(), isBeltCommunity(), isSimulatedNode() (+9 more)

### Community 120 - "AgentSessionStore"
Cohesion: 0.14
Nodes (6): AgentSession, AgentSessionStore, _norm_opt(), _norm_scope(), agent_ws_endpoint(), websocket_endpoint()

### Community 121 - "maintainers.py"
Cohesion: 0.17
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 123 - "jarvis_ack.py"
Cohesion: 0.14
Nodes (8): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake(), is_turn_jarvis_ack_or_wake(), is_turn_stabilization_wake(), _turn_field()

### Community 124 - "ReconcileScheduler"
Cohesion: 0.14
Nodes (3): ReconcileScheduler, QueueTrigger, StalenessGuard

### Community 126 - "graph/types.ts"
Cohesion: 0.21
Nodes (13): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+5 more)

### Community 127 - "_reconcile"
Cohesion: 0.18
Nodes (9): _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main(), _parse_frontmatter() (+1 more)

### Community 128 - "jenkins-mcp.js"
Cohesion: 0.24
Nodes (16): fetchBuildParameters(), handleLine(), handleToolCall(), https, httpsGetJson(), JENKINS_URL, jenkinsGetBuildStatus(), jenkinsGetRecentBuilds() (+8 more)

### Community 129 - "scheduling/__init__.py"
Cohesion: 0.16
Nodes (6): GitHubPrRef, GitHubRunRef, GitLabMrRef, GitLabPipelineRef, KargoStageRef, PollFn

### Community 130 - "JenkinsPlatformPort"
Cohesion: 0.12
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 131 - "tool_router.py"
Cohesion: 0.13
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 132 - "useArgoCDInstances.ts"
Cohesion: 0.21
Nodes (15): createArgoCDInstance(), deleteArgoCDInstance(), fetchArgoCDInstances(), testArgoCDInstance(), updateArgoCDInstance(), ArgoCDInstance, ArgoCDInstanceCreateInput, ArgoCDInstanceUpdateInput (+7 more)

### Community 134 - "adf_to_markdown"
Cohesion: 0.21
Nodes (8): _adf_to_text(), adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 135 - "RegNonceSecretPort"
Cohesion: 0.12
Nodes (3): RegNonceSecretPort, DispatchMetrics, SpawnHealthPort

### Community 139 - "._convert_structured"
Cohesion: 0.14
Nodes (7): _append_user_turn(), _close_or_pad_pending_fc(), _coerce_part(), _decode_sig_bytes(), _is_function_response_part(), _strip_user_thought_signature(), _validated_parts()

### Community 141 - "ZsetKeysetCursor"
Cohesion: 0.17
Nodes (3): ZsetKeysetCursor, _missing(), trim_index()

### Community 142 - "subreaper.py"
Cohesion: 0.18
Nodes (6): handler(), main(), setup_subreaper(), install(), _make_hook(), restore()

### Community 144 - "._handle_legacy_turn"
Cohesion: 0.17
Nodes (5): extract_tables(), _replace(), get_agent_notification_text(), get_turn_attachment_color(), _md_table_to_block_kit()

### Community 145 - "slack_iam_blocks.py"
Cohesion: 0.30
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 146 - "admit_slack_user"
Cohesion: 0.18
Nodes (7): admit_slack_user(), _safe_stash(), on_dm_message(), claim_stash(), _decode(), mark_stash_done(), stash_pending_prompt()

### Community 147 - "._ingest_mention"
Cohesion: 0.16
Nodes (3): handle_app_mention(), resolve_slack_intake_stamp(), fallback_title()

### Community 148 - "get_redis"
Cohesion: 0.13
Nodes (5): api_info(), health_check(), skills_version(), spa_fallback(), get_redis()

### Community 151 - "generate_map.py"
Cohesion: 0.21
Nodes (6): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 152 - "normalize_server_url"
Cohesion: 0.15
Nodes (3): is_blocked_ip(), is_cluster_svc_host(), normalize_server_url()

### Community 155 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 159 - "archive_worker_status.py"
Cohesion: 0.26
Nodes (6): build_worker_status_payload(), _is_finite_num(), parse_worker_status(), sanitize_error_name(), publish_worker_status(), WorkerStatusReporter

### Community 162 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 163 - "spawn_event_namer_task"
Cohesion: 0.18
Nodes (4): generate_event_title(), get_adapter(), _get_semaphore(), spawn_event_namer_task()

### Community 164 - "_as_dict"
Cohesion: 0.17
Nodes (3): _as_dict(), _walk_adf_mentions(), _walk()

### Community 166 - "build_gate_context"
Cohesion: 0.17
Nodes (5): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 167 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 168 - "get_flow_redis"
Cohesion: 0.15
Nodes (5): default_redis_health(), get_event_flow(), delta(), get_flow_history(), get_flow_redis()

### Community 170 - "FailureLedger"
Cohesion: 0.23
Nodes (3): FailureLedger, is_oom(), is_transient()

### Community 171 - "fermatLayout.ts"
Cohesion: 0.24
Nodes (12): computeFermatLayout(), DUST_BELT_INNER_R, DUST_BELT_OUTER_R, hashUnitSigned(), layoutNebulae(), layoutOrbit(), MAX_ORBIT_DISCS, ORBIT_EVEN_TIER_R (+4 more)

### Community 178 - "blackboard-mcp.js"
Cohesion: 0.25
Nodes (8): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS

### Community 179 - "kubearchive-mcp.js"
Cohesion: 0.22
Nodes (7): enc(), handleToolCall(), https, httpsGet(), readline, rl, TOOLS

### Community 180 - "team-chat-mcp.js"
Cohesion: 0.27
Nodes (9): ALL_TOOLS, getTools(), handleToolCall(), http, httpGet(), httpPost(), readline, rl (+1 more)

### Community 181 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 185 - "communityHulls.ts"
Cohesion: 0.22
Nodes (8): createCachedBucketHullComputer(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), NebulaParticle, nebulaParticleCache, CommunityHull, Point2D

### Community 186 - "safeMarkdownPlugins.ts"
Cohesion: 0.29
Nodes (10): BUILTIN_GLOBAL_NAMES, capHighlightMetaPlugin(), capMetaString(), dedupClobberPrefixPlugin(), HastNode, HEADING_TAGS, isRangeSpanTooLarge(), isUnsafeSlug() (+2 more)

### Community 187 - "SecurityError"
Cohesion: 0.24
Nodes (4): _check_security(), safe_execution(), wrapper(), SecurityError

### Community 188 - "state.js"
Cohesion: 0.22
Nodes (8): redactDiagnosticText(), { AGENT_ROLE }, _blackboardTurns, _inboundMessages, { redactDiagnosticText }, sanitizePoisonReason(), _taskTokens, _teammateMessages

### Community 189 - "journal-mcp.js"
Cohesion: 0.22
Nodes (6): handleToolCall(), http, httpGet(), readline, rl, TOOLS

### Community 191 - "approval_binding_blocks.py"
Cohesion: 0.42
Nodes (6): _bound_context(), build_binding_context_blocks(), build_frozen_binding_context_blocks(), _esc(), _safe_url(), _target_link()

### Community 193 - "ArchiveItemProcessor"
Cohesion: 0.27
Nodes (3): ArchiveItemProcessor, ItemResult, _raw_exceeds_limit()

### Community 194 - "parseReport.ts"
Cohesion: 0.24
Nodes (9): JournalEntry, KNOWN_SECTIONS, ParsedReport, ParsedSection, ParsedTurn, parseJournal(), parseReportMarkdown(), parseTurns() (+1 more)

### Community 196 - "process-group.js"
Cohesion: 0.44
Nodes (8): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn()

### Community 197 - "_clean_neuron_id"
Cohesion: 0.33
Nodes (5): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), _parse_props(), _sanitize()

### Community 198 - "_emit_tool_result"
Cohesion: 0.22
Nodes (5): _check_jira_event_binding(), _emit_tool_result(), handle_attach_jira_file(), _prepare_jira_attachment(), _sanitize_attachment_filename()

### Community 205 - "handle_notify_user_slack"
Cohesion: 0.25
Nodes (4): _alert_wrapper_retrigger(), _do_retrigger(), handle_notify_user_slack(), _resolve_slack_user()

### Community 208 - "cheap_candidates"
Cohesion: 0.32
Nodes (3): cheap_candidates(), fetch_docs(), _get_many()

### Community 210 - "safeMarkdownSchema.ts"
Cohesion: 0.29
Nodes (4): ALERT_ICON_PATHS, FORBIDDEN_TAGS, SAFE_SCHEMES, SANITIZE_SCHEMA

### Community 215 - "useWebGLRecovery.ts"
Cohesion: 0.38
Nodes (6): probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS, STABLE_RESET_MS, useWebGLRecovery()

### Community 216 - "clipboard.ts"
Cohesion: 0.43
Nodes (6): ANSI_SEQUENCES, CLIPBOARD_UNSAFE_CHARS, copyLogLines(), sanitizeClipboardLog(), sanitizeClipboardText(), stripAnsiSequences()

### Community 218 - "._extract_bot_instructions"
Cohesion: 0.53
Nodes (4): _is_container_terminated(), _is_fence_close(), _match_fence_open(), _prefix_tokens()

### Community 223 - "stripAnsi.ts"
Cohesion: 0.40
Nodes (4): annotationReplacer(), PIPELINE_ANNOTATION_RE, REDACTION_TRIGGER_KEYWORDS, stripJenkinsNoise()

### Community 226 - "handle_recall_pruned_turns"
Cohesion: 0.50
Nodes (3): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int()

### Community 234 - "safeOpen.ts"
Cohesion: 0.83
Nodes (3): parseHttpUrl(), safeHttpUrl(), safeOpen()

## Knowledge Gaps
- **102 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `PrincipalContext`, `Brain`, `tool_router.py`, `re`, `typing`, `queue.py`, `state/ports.py`, `src/models.py`, `is_tenancy_enforced`, `auth.py`, `brain.py`, `main.py`, `jira.py`, `nightwatcher.py`, `blackboard.py`, `create_schedule`, `EventEvidence`, `ScheduleRepository`, `LiveAPIAdapter`, `DashboardWSAdapter`, `spawn_event_namer_task`, `agent_ws_handler.py`, `KargoObserver`, `observations_reporter.py`, `BrainSkillLoader`, `attachments.py`, `live_api_adapter.py`, `.append_and_broadcast`, `ArchiveItemProcessor`, `ArchiveReportWriter`, `MemoryRelief`, `HeadhunterJira`, `.poll_and_process`, `update_notebook_note`, `ConversationTurn`, `build`, `PulseBatch`, `ArchiveBackfillSweeper`, `observations_mgmt.py`, `._downsample_snapshots`, `delete_notebook_note`?**
  _High betweenness centrality (0.132) - this node is a cross-community bridge._
- **Are the 107 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 107 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.007167919799498747 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `PrincipalContext`, `queue.py`, `typing`, `src/models.py`, `is_tenancy_enforced`, `auth.py`, `iam/models.py`, `brain.py`, `main.py`, `jira.py`, `blackboard.py`, `.start_event_loop`, `FlowCollector`, `EventEvidence`, `._process_with_llm`, `._extract_context_flags`, `DashboardWSAdapter`, `IdleTimeoutManager`, `._cleanup_stale_events`, `BrainSkillLoader`, `attachments.py`, `._resolve_llm_params`, `ConversationTurn`, `._extract_bot_instructions`, `PulseBatch`, `JarvisPeerPort`, `._sweep_waiting_approval_zombies`, `ReflexSearcher`, `.set_headhunter_close_signal`, `_resolve_phase`, `StateWatcher`, `AgentSessionStore`, `maintainers.py`, `ReconcileScheduler`?**
  _High betweenness centrality (0.073) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `PrincipalContext` be split into smaller, more focused modules?**
  _Cohesion score 0.026286164584036924 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `Brain`, `tool_router.py`, `re`, `typing`, `queue.py`, `state/ports.py`, `._tool_send_event_message`, `src/models.py`, `is_tenancy_enforced`, `GitHubPlatform`, `auth.py`, `GitLabPlatform`, `brain.py`, `._handle_legacy_turn`, `._ingest_mention`, `EventRepository`, `blackboard.py`, `handlers_planning.py`, `._process_with_llm`, `LiveAPIAdapter`, `DashboardWSAdapter`, `context_parts.py`, `._cleanup_stale_events`, `observations_reporter.py`, `attachments.py`, `ToolContext`, `._poll_pr_feedback`, `Aligner`, `SlackChannel`, `live_api_adapter.py`, `.append_and_broadcast`, `_emit_tool_result`, `BrainLifecyclePort`, `handle_notify_user_slack`, `resolve_slack_principal`, `handle_recall_pruned_turns`, `handlers_state.py`, `handle_message_agent`, `._authorize_plan_decision`?**
  _High betweenness centrality (0.045) - this node is a cross-community bridge._