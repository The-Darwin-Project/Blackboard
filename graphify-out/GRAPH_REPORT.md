# Graph Report - Blackboard  (2026-12-30)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7899 nodes · 20479 edges · 237 communities (140 shown, 97 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 1792 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `5c678487`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- Brain
- PrincipalContext
- queue.py
- SlackChannel
- brain.py
- tool_gates.py
- is_tenancy_enforced
- client.ts
- archive_models.py
- IAMDatabasePool
- Archivist
- IAMRepositoryPort
- os
- typing
- tenant_http_helpers.py
- Headhunter
- normalize_email
- EventRepository
- gemini_client.py
- api/types.ts
- blackboard.py
- dashboard_ws.py
- iam/models.py
- GitLabPlatform
- App.tsx
- archive_item.py
- credentials.js
- iam.ts
- main.py
- cognitive_graph.py
- archive_sweeper.py
- archive_cold_tier.py
- TaskTokenRedisAdapter
- useQueue.ts
- context_parts.py
- ArchiveUnavailableError
- cli-executor.js
- GitHubAppAuth
- DashboardWSAdapter
- EventDocument
- slack_approvals.py
- .start_event_loop
- KnowledgeGraphStore
- Any
- _BrainToolContext
- ws-client.js
- KargoObserver
- logging
- get_quota_registry
- sanitize_untrusted_line
- storage-recycler.js
- AgentRegistry
- ArchiveTenantFilter
- handlers_integration.py
- ClaudeAdapter
- ToolContext
- observations_mgmt.py
- agent_ws_handler.py
- quota_tracker.py
- TokenMeter
- reports.py
- AgentClient
- ConversationTurn
- GitHubPlatform
- ._get
- _run
- FlowCollector
- .get_graph_data
- LiveAPIAdapter
- handlers_lookup.py
- Aligner
- reconcile.py
- lifespan
- cache.py
- live_api_adapter.py
- graphMerge.ts
- time
- authz_tenant_deps.py
- ephemeral_provisioner.py
- VcsPlatformPort
- llm/__init__.py
- lifespan.py
- BoolOutcome
- useCortexData.ts
- planState.ts
- knowledge_graph_api.py
- state/__init__.py
- FairQueue
- SlackAccessGate
- catalog-skills.js
- graphSync.ts
- start_headhunter_task
- VcsContext
- nightwatcher_tools.py
- fileAttachments.ts
- _handle_wake_register
- PulseBatch
- TokenUsage
- ._poll_pr_feedback
- JenkinsObserver
- ArgoCDObserver
- llm_error_classifier.py
- EphemeralProvisioner
- ._poll_issues
- TopologyRepository
- resolve_d8_caller
- jira.py
- JenkinsAdapter
- KubernetesSpawnHealthAdapter
- approval_decision.py
- dispatch.py
- handlers_dispatch.py
- cli-setup.js
- BrainSkillLoader
- .create_platform_event
- types.py
- NightwatcherObserver
- OpsStateContext.tsx
- claude-guard.js
- ReflexSearcher
- HeadhunterCircuitBreaker
- http-handler.js
- vcs-mcp.js
- StateWatcher
- topology_assembler.py
- utils/__init__.py
- ActiveStreamsContext.tsx
- slack_iam_blocks.py
- orbitalPhysics.ts
- JiraIncidentAdapter
- OIDCKeyAdapter
- get_task_token_port
- JarvisPeerPort
- ._process_candidates
- nightwatcher.py
- SlackIamNotifier
- ObservationRepository
- graph/types.ts
- jenkins-mcp.js
- ref_react
- ScheduleRepository
- subreaper.py
- JenkinsPlatformPort
- BrainLifecyclePort
- ._discover
- handlers_state.py
- ._fetch_checks_and_legacy_status
- ScheduleCreateRequest
- handlers_planning.py
- HeadhunterJira
- schema.py
- ._poll_and_stage
- ._extract_context_flags
- IdleTimeoutManager
- blackboard-mcp.js
- ._connect
- fermatLayout.ts
- kubearchive-mcp.js
- team-chat-mcp.js
- IncidentAdapterPort
- ._run_analysis_loop
- ._run_clustering_agent
- GitLabTokenAuth
- communityHulls.ts
- state.js
- journal-mcp.js
- usage-tracker.js
- format_jira_for_llm
- ._triage_and_build_evidence
- create_adapter
- parseReport.ts
- process-group.js
- sha8_json
- .has_reeval_signal
- BrainIntrospectionPort
- llm_stats
- ArchiveReportWriter
- PgReportArchiveRepository
- MetricsRepository
- ArchitectureEvent
- ConversationMessage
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
- list_schedules
- stripAnsi.ts
- lensAnimator.ts
- _BatchContext
- extract_jira_context
- refine_instructions
- starterChips.ts
- delete_notebook_note
- safeOpen.ts
- _PlanDecision

## God Nodes (most connected - your core abstractions)
1. `BlackboardState` - 384 edges
2. `Brain` - 188 edges
3. `ConversationTurn` - 166 edges
4. `PrincipalContext` - 155 edges
5. `EventDocument` - 146 edges
6. `EventRepository` - 109 edges
7. `ToolContext` - 105 edges
8. `GitHubPlatform` - 103 edges
9. `GateContext` - 97 edges
10. `is_tenancy_enforced()` - 94 edges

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
- 3-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/models.py -> src/auth.py`
- 3-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/runtime.py -> src/auth.py`
- 4-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/authz_tenancy.py -> src/iam/models.py -> src/auth.py`

## Communities (237 total, 97 thin omitted)

### Community 1 - "Brain"
Cohesion: 0.02
Nodes (12): Brain, on_huddle(), on_progress(), _persist_session(), on_huddle(), on_progress(), _is_automated_nudge(), _sanitize_error_text() (+4 more)

### Community 2 - "PrincipalContext"
Cohesion: 0.03
Nodes (67): resolve_principal(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), invalidate_binding_cache(), get_task_token_missing_counts() (+59 more)

### Community 3 - "queue.py"
Cohesion: 0.03
Nodes (88): resolve_lesson_source_team_id(), _get_header(), get_user_from_request(), is_auth_enabled(), is_valid_bff_token(), require_auth(), require_obs_admin(), warn_if_non_iam_approver_groups_empty() (+80 more)

### Community 4 - "SlackChannel"
Cohesion: 0.03
Nodes (41): get_user_from_slack(), build_access_denied_home_view(), build_home_tab_view(), build_onboarding_home_tab_view(), _context_line(), create_feedback_block(), extract_tables(), _replace() (+33 more)

### Community 5 - "brain.py"
Cohesion: 0.03
Nodes (59): _batch_is_terminal_for_flush(), _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx() (+51 more)

### Community 6 - "tool_gates.py"
Cohesion: 0.03
Nodes (102): build_gate_context(), conversation_has_decayed_turns(), count_agent_waits_in_dispatch_epoch(), _decay_payload_len(), diagnose_rejection(), evaluate_gates(), GateContext, GateDefinition (+94 more)

### Community 7 - "is_tenancy_enforced"
Cohesion: 0.04
Nodes (44): BoundedEventStampCache, _filter_argocd_health(), _filter_kargo_stages(), can_approve_event(), can_override_domain(), can_rename_event(), _interactive_git_merge_target(), _normalize_email() (+36 more)

### Community 8 - "client.ts"
Cohesion: 0.03
Nodes (104): applyLessons(), approveEvent(), closeEvent(), correctMemory(), createKnowledge(), createLesson(), createSchedule(), deleteKnowledge() (+96 more)

### Community 9 - "archive_models.py"
Cohesion: 0.04
Nodes (33): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+25 more)

### Community 10 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (49): IAMNotFoundError, TeamMembershipClaim, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins() (+41 more)

### Community 11 - "Archivist"
Cohesion: 0.04
Nodes (5): Archivist, _defang_call_tags(), _decode_cursor(), _encode_cursor(), VectorStore

### Community 12 - "IAMRepositoryPort"
Cohesion: 0.04
Nodes (14): MemoryOnboardingMixin, DecisionOutcome, AuthzCachePort, GroupProviderPort, IAMRepositoryPort, IamNotifierPort, IAMOnboardingPort, AssistanceRequestRecord (+6 more)

### Community 13 - "os"
Cohesion: 0.04
Nodes (35): _csv_env(), _review_ignore_logins(), _review_trusted_associations(), _get_static_maintainer_emails(), build_feedback_comment(), _redact_bearer(), _safe_int(), _sanitize_vcs_text() (+27 more)

### Community 14 - "typing"
Cohesion: 0.04
Nodes (24): _annotation_replace(), _strip_pipeline_annotations(), _sanitize_lesson_text(), PlatformBreakerStatus, PlatformSnapshot, _clamp_confidence(), _prepare_console_tail(), _redact_match() (+16 more)

### Community 15 - "tenant_http_helpers.py"
Cohesion: 0.05
Nodes (30): can_view_tenant_item(), list_events(), FeedbackRequest, submit_feedback(), _incident_candidates(), list_incidents(), _kargo_candidates(), KargoStageSnapshot (+22 more)

### Community 16 - "Headhunter"
Cohesion: 0.04
Nodes (12): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+4 more)

### Community 17 - "normalize_email"
Cohesion: 0.05
Nodes (17): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, IdpManagedError, normalize_email() (+9 more)

### Community 19 - "gemini_client.py"
Cohesion: 0.05
Nodes (27): build_extra_body(), is_unsupported_cache_control_error(), _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _close_or_pad_pending_fc(), _coerce_part() (+19 more)

### Community 20 - "api/types.ts"
Cohesion: 0.03
Nodes (80): DEFAULT_LOGIN_DISCLAIMER, fetchMyPendingRequests(), patchMyPreferences(), submitOnboarding(), AdminSource, Agent, AlignerPendingItem, AppNode (+72 more)

### Community 21 - "blackboard.py"
Cohesion: 0.05
Nodes (32): AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ChatRequest, ChatResponse, EventInput, EventMetrics (+24 more)

### Community 22 - "dashboard_ws.py"
Cohesion: 0.06
Nodes (34): _parse_ws_attachments(), generate_event_title(), get_adapter(), _get_semaphore(), spawn_event_namer_task(), can_append_message(), resolve_chat_stamp(), TurnAttachment (+26 more)

### Community 23 - "iam/models.py"
Cohesion: 0.06
Nodes (28): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), register_iam_action_handlers(), _handle_action() (+20 more)

### Community 24 - "GitLabPlatform"
Cohesion: 0.05
Nodes (5): _get_allowed_mention_authors(), GitLabPlatform, _parse_ts_epoch(), _valid_positive_int(), PlatformQueueItem

### Community 25 - "App.tsx"
Cohesion: 0.05
Nodes (46): getConfig(), getWSAuthFailureCallback(), ScheduleItem, setOnOnboardingRequired(), setOnUnauthorized(), setScopeHeaderGetter(), setTokenGetter(), setWSAuthFailureCallback() (+38 more)

### Community 26 - "archive_item.py"
Cohesion: 0.05
Nodes (11): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient(), ArchiveItemProcessor (+3 more)

### Community 27 - "credentials.js"
Cohesion: 0.07
Nodes (65): resolveCommand(), writeAgyMcpServer(), writeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens() (+57 more)

### Community 28 - "iam.ts"
Cohesion: 0.05
Nodes (62): ApiError, getService(), getTopology(), bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest() (+54 more)

### Community 29 - "main.py"
Cohesion: 0.04
Nodes (34): archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner(), get_architect(), get_archive_pool(), get_argocd_observer(), get_developer() (+26 more)

### Community 30 - "cognitive_graph.py"
Cohesion: 0.05
Nodes (35): get_archivist(), get_blackboard(), get_pulse_tracker(), dismiss_proposals(), DismissRequest, _filter_cortex_records(), _filter_pulse_batches(), get_all_shadow_interventions() (+27 more)

### Community 31 - "archive_sweeper.py"
Cohesion: 0.05
Nodes (18): stored_copy_matches(), _accepts_param(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1(), warm_copy_confirmed(), memory_ratio() (+10 more)

### Community 32 - "archive_cold_tier.py"
Cohesion: 0.06
Nodes (21): bulk_read_scope(), NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), clear_deep(), reschedule_or_dead() (+13 more)

### Community 33 - "TaskTokenRedisAdapter"
Cohesion: 0.06
Nodes (18): _event_label_value(), K8sNonceSecretAdapter, _secret_name(), _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl() (+10 more)

### Community 34 - "useQueue.ts"
Cohesion: 0.07
Nodes (54): bulkDeleteObservations(), deleteObservation(), getActiveEvents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getEventObservations(), getEvents() (+46 more)

### Community 35 - "context_parts.py"
Cohesion: 0.05
Nodes (28): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), extract_model_parts() (+20 more)

### Community 36 - "ArchiveUnavailableError"
Cohesion: 0.05
Nodes (14): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveUnavailableError, cold_tier_ready(), is_archive_unavailable(), is_missing_schema(), is_saturated() (+6 more)

### Community 37 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 38 - "GitHubAppAuth"
Cohesion: 0.05
Nodes (9): AsyncGitHubClient, _find_pem_file(), get_github_auth(), GitHubAppAuth, _handle_rate_limit(), MultiInstallationManager, _paginate_github_get(), parse_github_next_link() (+1 more)

### Community 39 - "DashboardWSAdapter"
Cohesion: 0.09
Nodes (12): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _split_bindings(), _strip_expired_roles(), extract_event_id_from_frame(), filter_ws_frame_for_client() (+4 more)

### Community 41 - "slack_approvals.py"
Cohesion: 0.08
Nodes (31): _bound_context(), build_binding_context_blocks(), build_frozen_binding_context_blocks(), _esc(), _safe_url(), _target_link(), build_approval_blocks(), build_writein_modal() (+23 more)

### Community 42 - ".start_event_loop"
Cohesion: 0.04
Nodes (10): _has_non_user_turns(), _is_seed_turn(), get_token_meter(), find_unreturned_routed_agents(), make_token_flusher(), _flush_tokens(), set_flow_collector(), QueueTrigger (+2 more)

### Community 43 - "KnowledgeGraphStore"
Cohesion: 0.08
Nodes (14): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire() (+6 more)

### Community 44 - "Any"
Cohesion: 0.05
Nodes (6): _filter_journal_entries_for_caller(), get_event_report(), _match(), _is_valid_token_delta(), persist_hourly_token_usage_to_redis(), _sanitize_hourly_field_part()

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

### Community 48 - "logging"
Cohesion: 0.07
Nodes (9): run_loop(), touch_health(), build(), _loop(), main(), touch_health(), ReconcileScheduler, redis_selftest() (+1 more)

### Community 49 - "get_quota_registry"
Cohesion: 0.09
Nodes (22): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, get_quota_registry(), acquire_raw_genai() (+14 more)

### Community 50 - "sanitize_untrusted_line"
Cohesion: 0.08
Nodes (22): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+14 more)

### Community 51 - "storage-recycler.js"
Cohesion: 0.07
Nodes (38): withTaskStorage(), MAX_TASK_WALL_MS, parsePositiveInt(), parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS (+30 more)

### Community 52 - "AgentRegistry"
Cohesion: 0.10
Nodes (4): AgentConnection, AgentRegistry, dispatch_to_agent(), send_cancel()

### Community 53 - "ArchiveTenantFilter"
Cohesion: 0.05
Nodes (5): ArchiveTenantFilter, CortexRepository, EscalationRepository, EventArchiveRepository, ReportArchiveRepository

### Community 54 - "handlers_integration.py"
Cohesion: 0.08
Nodes (21): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+13 more)

### Community 55 - "ClaudeAdapter"
Cohesion: 0.08
Nodes (7): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMResponse

### Community 56 - "ToolContext"
Cohesion: 0.08
Nodes (9): get_registry_and_bridge(), handle_message_agent(), handle_select_agent(), _sticky_work_style(), handle_defer_event(), handle_hold_watch(), handle_wait_for_agent(), handle_wait_for_jarvis() (+1 more)

### Community 57 - "observations_mgmt.py"
Cohesion: 0.07
Nodes (12): render_pdf(), build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations() (+4 more)

### Community 58 - "agent_ws_handler.py"
Cohesion: 0.11
Nodes (13): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _heartbeat() (+5 more)

### Community 59 - "quota_tracker.py"
Cohesion: 0.07
Nodes (10): is_enmaas_enabled(), _parse_ceiling_ratio(), parse_tpm_limit(), QuotaPoolRegistry, reset_quota_registry(), _parse_priority_aging_sec(), QuotaExhaustedError, QuotaTracker (+2 more)

### Community 60 - "TokenMeter"
Cohesion: 0.06
Nodes (6): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), BoundedModelCounter, TokenMeter, TokenUsageDict

### Community 61 - "reports.py"
Cohesion: 0.08
Nodes (17): matches_active_scope_filter(), extract_requested_scope(), is_verified_global_task_token_for_event(), task_token_allows_private_event(), get_report(), list_reports(), _report_filters(), _report_predicate() (+9 more)

### Community 62 - "AgentClient"
Cohesion: 0.07
Nodes (4): Architect, AgentClient, Developer, SysAdmin

### Community 63 - "ConversationTurn"
Cohesion: 0.15
Nodes (27): emit_tool_result(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _emit_undelivered_tool_result(), handle_reply_to_agent(), handle_report_incident(), handle_ask_release_ai() (+19 more)

### Community 66 - "_run"
Cohesion: 0.12
Nodes (4): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema()

### Community 67 - "FlowCollector"
Cohesion: 0.07
Nodes (8): default_redis_health(), FlowCollector, get_event_flow(), delta(), get_flow_history(), get_flow_redis(), ArchiveAlertEvaluator, IntervalGate

### Community 70 - "handlers_lookup.py"
Cohesion: 0.09
Nodes (16): _safe_int(), _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), _format_bounded_journal(), handle_consult_deep_memory(), handle_lookup_journal() (+8 more)

### Community 72 - "reconcile.py"
Cohesion: 0.10
Nodes (15): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay(), _build_redis_client(), _fetch_commit_sha() (+7 more)

### Community 73 - "lifespan"
Cohesion: 0.06
Nodes (5): _patch_enum_fields(), set_incident_options(), set_argocd_observer(), lifespan(), close_installation_manager()

### Community 74 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 75 - "live_api_adapter.py"
Cohesion: 0.09
Nodes (10): _build_skill_refs(), _find_wait_turn(), _format_event_summary_prefix(), _is_event_closed_or_missing(), _is_jarvis_visible(), _is_numeric_timestamp(), _normalize_status(), _resolve_user_wait_state() (+2 more)

### Community 76 - "graphMerge.ts"
Cohesion: 0.09
Nodes (23): ActiveEvent, CognitiveTopologyResponse, TopologyCommunity, buildMergedGraphData(), computeActiveEventRadius(), CortexView, EXEC_TYPES, formatCommunityLabel() (+15 more)

### Community 77 - "time"
Cohesion: 0.10
Nodes (9): _parse_job_metadata(), _load_name_mapping(), collect_redis_health(), build_worker_status_payload(), _is_finite_num(), parse_worker_status(), sanitize_error_name(), publish_worker_status() (+1 more)

### Community 78 - "authz_tenant_deps.py"
Cohesion: 0.09
Nodes (14): _claims_to_user(), get_user_from_websocket(), UserContext, _validate_jwt(), _validate_raw_email(), _is_external_d8_request(), _renew_if_valid_path(), resolve_d8_optional_caller() (+6 more)

### Community 79 - "ephemeral_provisioner.py"
Cohesion: 0.08
Nodes (7): RegNonceSecretPort, DispatchMetrics, SpawnFailed, SpawnHealthPort, get_task_token_mode(), SpawnPollResult, SpawnStatus

### Community 81 - "llm/__init__.py"
Cohesion: 0.12
Nodes (9): CacheControlController, get_cache_control_controller(), _LatchEntry, _parse_ttl(), resolve_mode(), resolve_policy(), resolve_ttl_bounds(), get_cache_control_controller() (+1 more)

### Community 82 - "lifespan.py"
Cohesion: 0.10
Nodes (12): collect_extra_lookup_groups(), on_iam_healthy(), _health_supervisor_loop(), init_iam_lifespan(), shutdown_iam_lifespan(), _stop_step(), JITIdentityReconciler, _lower_set() (+4 more)

### Community 84 - "useCortexData.ts"
Cohesion: 0.11
Nodes (27): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getRecentPulses(), EventSource, CognitiveGraphResponse, CortexHeartbeatMessage, CortexShadowMessage (+19 more)

### Community 85 - "planState.ts"
Cohesion: 0.11
Nodes (25): ConversationTurn, DiffFile, DiffHunk, DiffLine, isFileHeaderAt(), parseUnifiedDiff(), DeferCountdownState, useDeferCountdown() (+17 more)

### Community 86 - "knowledge_graph_api.py"
Cohesion: 0.09
Nodes (11): require_authenticated_if_enabled(), get_kg_store(), scrub_kg_graph_for_tenant(), _load(), get_knowledge_graph(), get_service_detail(), get_stats(), list_services() (+3 more)

### Community 87 - "state/__init__.py"
Cohesion: 0.10
Nodes (3): sanitize_redis_port(), get_redis(), RedisClient

### Community 90 - "catalog-skills.js"
Cohesion: 0.10
Nodes (19): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+11 more)

### Community 91 - "graphSync.ts"
Cohesion: 0.12
Nodes (22): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+14 more)

### Community 92 - "start_headhunter_task"
Cohesion: 0.08
Nodes (4): redact_error_text(), on_headhunter_done(), start_headhunter_task(), _redact_hh_error()

### Community 93 - "VcsContext"
Cohesion: 0.11
Nodes (3): _get_canonical_or_alias(), VcsContext, _validate_plan_yaml()

### Community 94 - "nightwatcher_tools.py"
Cohesion: 0.13
Nodes (15): PulseContext, ShiftIncident, ShiftInvestigation, execute_tool(), _handle_consult_deep_memory(), _handle_declare_clusters(), _handle_dispatch_investigation(), _handle_extend_incident() (+7 more)

### Community 95 - "fileAttachments.ts"
Cohesion: 0.11
Nodes (25): useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT, CRED_EXTS, encoder (+17 more)

### Community 96 - "_handle_wake_register"
Cohesion: 0.11
Nodes (5): _handle_wake_register(), consume_wake_task(), _dispatch_timeout_s(), TaskBridge, TaskTokenClaims

### Community 97 - "PulseBatch"
Cohesion: 0.09
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 98 - "TokenUsage"
Cohesion: 0.13
Nodes (13): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), get_default_role_cli_map(), TokenUsage (+5 more)

### Community 99 - "._poll_pr_feedback"
Cohesion: 0.09
Nodes (6): _bot_login(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts()

### Community 102 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 106 - "resolve_d8_caller"
Cohesion: 0.10
Nodes (7): get_event_document(), report_tampering(), _filter_journal_entries(), get_all_journal(), get_service_journal(), list_active_events_sidecar(), resolve_d8_caller()

### Community 107 - "jira.py"
Cohesion: 0.14
Nodes (10): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+2 more)

### Community 111 - "approval_decision.py"
Cohesion: 0.13
Nodes (11): approval_denial_detail(), resolve_approval_identity(), execute_approval_decision(), ApprovalDecisionOutcome, build_approval_resolution_and_turn(), resolve_selected_option(), should_check_vcs_drift(), sanitize_user_input_text() (+3 more)

### Community 112 - "dispatch.py"
Cohesion: 0.12
Nodes (6): _build_prompt(), _check_security(), __getattr__(), safe_execution(), wrapper(), SecurityError

### Community 113 - "handlers_dispatch.py"
Cohesion: 0.11
Nodes (9): _consecutive_tpm_defers(), _get_event_role_conn(), _max_tpm_reserve_defers(), _resolve_escalation_scope(), _resolve_event_agent_conn(), derive_llm_priority(), _esc(), _esc_join() (+1 more)

### Community 114 - "cli-setup.js"
Cohesion: 0.11
Nodes (21): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+13 more)

### Community 117 - "types.py"
Cohesion: 0.11
Nodes (11): _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), LLMStreamTimeoutError, LLMStreamTTFBTimeoutError, parse_timeout_env(), process_stream_call_syntax_buffer(), resolve_stream_timeouts() (+3 more)

### Community 118 - "NightwatcherObserver"
Cohesion: 0.13
Nodes (3): ShiftReport, _env_int(), NightwatcherObserver

### Community 119 - "OpsStateContext.tsx"
Cohesion: 0.10
Nodes (18): getAgents(), AgentRegistryEntry, ApprovalErrorKind, EventEvidence, KargoStageStatus, OpsErrorState, SubjectType, AGENTS (+10 more)

### Community 120 - "claude-guard.js"
Cohesion: 0.14
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 123 - "http-handler.js"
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

### Community 124 - "vcs-mcp.js"
Cohesion: 0.10
Nodes (8): gh, GH_PR, gl, GL_MR, HANDLERS, { isPlainObj, hasOwn, redactTokens }, readline, TOOLS

### Community 125 - "StateWatcher"
Cohesion: 0.13
Nodes (4): PollFn, _QueueEntry, StateWatcher, _Subscription

### Community 126 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 127 - "utils/__init__.py"
Cohesion: 0.16
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 128 - "ActiveStreamsContext.tsx"
Cohesion: 0.19
Nodes (14): ActiveStreamsProvider(), ActiveStreamsContext, ActiveStreamsState, DEFAULT_ACTIVE_STREAMS, useWSReconnect(), useQueueInvalidation(), ActiveStream, applyProgress() (+6 more)

### Community 129 - "slack_iam_blocks.py"
Cohesion: 0.23
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 130 - "orbitalPhysics.ts"
Cohesion: 0.18
Nodes (17): CommunitySeed, computeCommunityMotion(), computeNodeHome(), finiteOr(), getWorldRestPositions(), hashPhase(), isBeltCommunity(), isSimulatedNode() (+9 more)

### Community 131 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 133 - "get_task_token_port"
Cohesion: 0.19
Nodes (7): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), get_task_token_port(), agent_ws_endpoint()

### Community 136 - "._process_candidates"
Cohesion: 0.12
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 137 - "nightwatcher.py"
Cohesion: 0.14
Nodes (6): record_token_usage(), _count_failed_clusters(), _describe_stream_timeout_failure(), build_extend_tool(), build_report_tool(), build_summary_tool()

### Community 140 - "graph/types.ts"
Cohesion: 0.21
Nodes (13): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+5 more)

### Community 141 - "jenkins-mcp.js"
Cohesion: 0.24
Nodes (16): fetchBuildParameters(), handleLine(), handleToolCall(), https, httpsGetJson(), JENKINS_URL, jenkinsGetBuildStatus(), jenkinsGetRecentBuilds() (+8 more)

### Community 143 - "ref_react"
Cohesion: 0.14
Nodes (5): createChatEvent(), TurnAttachment, UseWorkspaceShortcutsOptions, ChatParams, useChat()

### Community 145 - "subreaper.py"
Cohesion: 0.18
Nodes (6): handler(), main(), setup_subreaper(), install(), _make_hook(), restore()

### Community 146 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 149 - "handlers_state.py"
Cohesion: 0.18
Nodes (6): handle_classify_event(), handle_request_user_approval(), handle_wait_for_user(), _reject_approval_request(), IdleTimeoutPort, strip_xml_fences()

### Community 153 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 157 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 160 - "blackboard-mcp.js"
Cohesion: 0.23
Nodes (8): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS

### Community 164 - "fermatLayout.ts"
Cohesion: 0.27
Nodes (11): computeFermatLayout(), DUST_BELT_OUTER_R, hashUnitSigned(), layoutNebulae(), layoutOrbit(), MAX_ORBIT_DISCS, ORBIT_EVEN_TIER_R, ORBIT_ODD_TIER_R (+3 more)

### Community 165 - "kubearchive-mcp.js"
Cohesion: 0.22
Nodes (7): enc(), handleToolCall(), https, httpsGet(), readline, rl, TOOLS

### Community 166 - "team-chat-mcp.js"
Cohesion: 0.27
Nodes (9): ALL_TOOLS, getTools(), handleToolCall(), http, httpGet(), httpPost(), readline, rl (+1 more)

### Community 169 - "._run_analysis_loop"
Cohesion: 0.20
Nodes (4): _append_user_turn(), _finalize_analysis_handover(), _env_float(), get_phase_tools()

### Community 170 - "._run_clustering_agent"
Cohesion: 0.20
Nodes (4): _sanitize_single_line(), _fallback_platform(), reconcile_cluster_plan(), salvage_cluster_plan()

### Community 172 - "communityHulls.ts"
Cohesion: 0.22
Nodes (8): createCachedBucketHullComputer(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), NebulaParticle, nebulaParticleCache, CommunityHull, Point2D

### Community 173 - "state.js"
Cohesion: 0.22
Nodes (8): redactDiagnosticText(), { AGENT_ROLE }, _blackboardTurns, _inboundMessages, { redactDiagnosticText }, sanitizePoisonReason(), _taskTokens, _teammateMessages

### Community 174 - "journal-mcp.js"
Cohesion: 0.22
Nodes (6): handleToolCall(), http, httpGet(), readline, rl, TOOLS

### Community 175 - "usage-tracker.js"
Cohesion: 0.31
Nodes (8): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), normalizeUsage(), USAGE_FIELDS

### Community 180 - "create_adapter"
Cohesion: 0.20
Nodes (3): create_adapter(), get_quota_tracker(), LLMPort

### Community 181 - "parseReport.ts"
Cohesion: 0.24
Nodes (9): JournalEntry, KNOWN_SECTIONS, ParsedReport, ParsedSection, ParsedTurn, parseJournal(), parseReportMarkdown(), parseTurns() (+1 more)

### Community 182 - "process-group.js"
Cohesion: 0.44
Nodes (8): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn()

### Community 183 - "sha8_json"
Cohesion: 0.31
Nodes (4): build_global_core_si(), compute_prefix_hashes(), sha8_json(), sha8_text()

### Community 186 - "llm_stats"
Cohesion: 0.25
Nodes (3): llm_stats(), receive_telemetry(), token_rollup()

### Community 194 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 199 - "useWebGLRecovery.ts"
Cohesion: 0.38
Nodes (6): probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS, STABLE_RESET_MS, useWebGLRecovery()

### Community 200 - "clipboard.ts"
Cohesion: 0.43
Nodes (6): ANSI_SEQUENCES, CLIPBOARD_UNSAFE_CHARS, copyLogLines(), sanitizeClipboardLog(), sanitizeClipboardText(), stripAnsiSequences()

### Community 202 - "._extract_bot_instructions"
Cohesion: 0.53
Nodes (4): _is_container_terminated(), _is_fence_close(), _match_fence_open(), _prefix_tokens()

### Community 203 - "_compute_processed_up_to"
Cohesion: 0.33
Nodes (3): _compute_processed_up_to(), _is_participant_turn(), _is_steering_turn()

### Community 212 - "stripAnsi.ts"
Cohesion: 0.40
Nodes (4): annotationReplacer(), PIPELINE_ANNOTATION_RE, REDACTION_TRIGGER_KEYWORDS, stripJenkinsNoise()

### Community 226 - "safeOpen.ts"
Cohesion: 0.83
Nodes (3): parseHttpUrl(), safeHttpUrl(), safeOpen()

## Knowledge Gaps
- **97 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `Brain`, `queue.py`, `SlackChannel`, `brain.py`, `is_tenancy_enforced`, `nightwatcher.py`, `archive_models.py`, `os`, `typing`, `tenant_http_helpers.py`, `ScheduleRepository`, `blackboard.py`, `dashboard_ws.py`, `archive_item.py`, `HeadhunterJira`, `main.py`, `cognitive_graph.py`, `archive_sweeper.py`, `archive_cold_tier.py`, `DashboardWSAdapter`, `EventDocument`, `.start_event_loop`, `Any`, `KargoObserver`, `logging`, `get_quota_registry`, `observations_mgmt.py`, `agent_ws_handler.py`, `ArchiveReportWriter`, `reports.py`, `ConversationTurn`, `ArchitectureEvent`, `ConversationMessage`, `._update_event_vcs_context`, `.get_graph_data`, `LiveAPIAdapter`, `handlers_lookup.py`, `update_notebook_note`, `lifespan`, `live_api_adapter.py`, `time`, `list_schedules`, `._restage_pending_signal`, `._stage_pending_signal`, `knowledge_graph_api.py`, `state/__init__.py`, `._count_pending`, `._downsample_snapshots`, `nightwatcher_tools.py`, `delete_notebook_note`, `TopologyRepository`, `resolve_d8_caller`, `jira.py`, `BrainSkillLoader`, `NightwatcherObserver`?**
  _High betweenness centrality (0.143) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.010223333772103023 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `Brain`, `queue.py`, `SlackChannel`, `brain.py`, `is_tenancy_enforced`, `os`, `typing`, `EventRepository`, `BrainLifecyclePort`, `handlers_state.py`, `dashboard_ws.py`, `blackboard.py`, `GitLabPlatform`, `handlers_planning.py`, `context_parts.py`, `DashboardWSAdapter`, `EventDocument`, `slack_approvals.py`, `.start_event_loop`, `handlers_integration.py`, `ToolContext`, `GitHubPlatform`, `LiveAPIAdapter`, `handlers_lookup.py`, `Aligner`, `live_api_adapter.py`, `_compute_processed_up_to`, `._poll_pr_feedback`, `approval_decision.py`, `handlers_dispatch.py`?**
  _High betweenness centrality (0.067) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `Brain` be split into smaller, more focused modules?**
  _Cohesion score 0.021679733903540034 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `PrincipalContext`, `queue.py`, `SlackChannel`, `get_task_token_port`, `brain.py`, `is_tenancy_enforced`, `JarvisPeerPort`, `BrainLifecyclePort`, `blackboard.py`, `dashboard_ws.py`, `._extract_context_flags`, `main.py`, `IdleTimeoutManager`, `DashboardWSAdapter`, `EventDocument`, `.start_event_loop`, `KnowledgeGraphStore`, `Any`, `._resolve_llm_params`, `sanitize_untrusted_line`, `sha8_json`, `ConversationTurn`, `._detect_repetition_collapse`, `._is_rate_limit`, `FlowCollector`, `lifespan`, `._extract_bot_instructions`, `state/__init__.py`, `._enrich_graph_from_agent`, `._has_active_agent_task`, `PulseBatch`, `.get_active_subscription_count`, `.has_subscription`, `._resolve_runaway_max_chars`, `dispatch.py`, `BrainSkillLoader`, `ReflexSearcher`, `utils/__init__.py`?**
  _High betweenness centrality (0.060) - this node is a cross-community bridge._