# Graph Report - Blackboard  (2026-12-30)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7891 nodes · 20459 edges · 243 communities (147 shown, 96 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 1791 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `7816e477`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- iam/models.py
- blackboard.py
- typing
- tenant_http_helpers.py
- brain.py
- queue.py
- main.py
- client.ts
- GitLabPlatform
- IAMDatabasePool
- GitHubPlatform
- Brain
- ._run_agent_task
- is_tenancy_enforced
- Headhunter
- EventRepository
- normalize_email
- gemini_client.py
- api/types.ts
- tool_gates.py
- archive_cold_tier.py
- credentials.js
- App.tsx
- useQueue.ts
- Archivist
- ToolContext
- PrincipalContext
- headhunter.py
- cli-executor.js
- ConversationTurn
- .start_event_loop
- Any
- ._process_with_llm
- EventDocument
- ZsetKeysetCursor
- iam.ts
- AssistanceRequestRecord
- slack.py
- _BrainToolContext
- BoolOutcome
- handlers_integration.py
- dispatch.py
- Any
- ws-client.js
- nightwatcher.py
- KargoObserver
- llm/__init__.py
- IAMRepositoryPort
- BrainSkillLoader
- storage-recycler.js
- sanitize_untrusted_line
- SlackChannel
- ClaudeAdapter
- EphemeralProvisioner
- agent_ws_handler.py
- Any
- TokenMeter
- KubernetesSpawnHealthAdapter
- record_token_usage
- NightwatcherObserver
- Aligner
- KnowledgeGraphStore
- slack_onboarding.py
- WorkspaceScopeContext.tsx
- AgentRegistry
- TaskTokenRedisAdapter
- observations_mgmt.py
- LiveAPIAdapter
- _run
- useCortexData.ts
- AgentClient
- ._cleanup_stale_events
- archive_repo_memory.py
- GitHubAppAuth
- adf_to_markdown
- observations_reporter.py
- ._poll_pr_feedback
- OpsStateContext.tsx
- archive_models.py
- ArchiveDatabasePool
- planState.ts
- StateWatcher
- event_to_markdown
- graphMerge.ts
- VectorStore
- SlackAccessGate
- catalog-skills.js
- ArgoCDObserver
- fileAttachments.ts
- BrainLifecyclePort
- HeadhunterCircuitBreaker
- cache_control.py
- create_schedule
- llm_error_classifier.py
- graphSync.ts
- TopologyRepository
- JenkinsAdapter
- JenkinsObserver
- types.py
- list_missions
- ._get_graph_recall
- ArchiveTenantFilter
- cli-setup.js
- ._create_system_review_event
- ReflexSearcher
- EventArchiveRepository
- AsyncGitHubClient
- reconcile.py
- claude-guard.js
- .websocket_handler
- PulseBatch
- IdleTimeoutManager
- ActiveStreamsContext.tsx
- http-handler.js
- vcs-mcp.js
- topology_assembler.py
- approval_blocks.py
- slack_approvals.py
- ._authorize_plan_decision
- SlackIamNotifier
- ._publish_home_tab
- AgentSessionStore
- PlatformBreakerStatus
- orbitalPhysics.ts
- schema.py
- ObservationRepository
- graph/types.ts
- jenkins-mcp.js
- slack_iam_blocks.py
- ArchitectureEvent
- subreaper.py
- slack_signing.py
- OIDCKeyAdapter
- has_unevaluated_close_blocker
- archive_outage.py
- JenkinsPlatformPort
- create_adapter
- EscalationRepository
- generate_map.py
- DashboardWSAdapter
- ._connect
- ._process_candidates
- IncidentAdapterPort
- ScheduleRepository
- ArchiveQueueConsumer
- RedisClient
- .__call__
- ._poll_and_stage
- _build_event_state_tail_block
- ._extract_context_flags
- evaluate_gates
- can_approve_event
- slack_stash.py
- ScheduleCreateRequest
- FailureLedger
- fermatLayout.ts
- blackboard-mcp.js
- ._drain_once
- _batch_is_terminal_for_flush
- LedgerReplayBuffer
- InMemoryEventArchiveRepository
- kubearchive-mcp.js
- team-chat-mcp.js
- HeadhunterJira
- BrainIntrospectionPort
- GitLabTokenAuth
- communityHulls.ts
- state.js
- journal-mcp.js
- usage-tracker.js
- generate_event_title
- ._triage_and_build_evidence
- bootstrap.py
- routes/kargo.py
- ArchiveItemProcessor
- PgEventArchiveRepository
- parseReport.ts
- process-group.js
- oidc_prewarm.py
- K8sNonceSecretAdapter
- .has_reeval_signal
- _get_canonical_or_alias
- ArchiveReportWriter
- ._resolve_live_user
- TimeKeeperObserver
- ._detect_repetition_collapse
- update_notebook_note
- Backoff
- useWebGLRecovery.ts
- clipboard.ts
- ._extract_bot_instructions
- stripAnsi.ts
- dex_proxy
- record_and_log_token_usage
- lensAnimator.ts
- _serialize_summary_row
- useChat.ts
- starterChips.ts
- rename_observation
- archive_tenant_sql.py
- safeOpen.ts
- safe_execution
- find_unreturned_routed_agents
- get_intermediate_tools
- ensure_schema
- _find_pem_file
- WSClientSession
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
7. `ToolContext` - 105 edges
8. `GitHubPlatform` - 102 edges
9. `GateContext` - 97 edges
10. `is_tenancy_enforced()` - 94 edges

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

## Communities (243 total, 96 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (9): _filter_journal_entries_for_caller(), delete_notebook_note(), _build_active_row(), _defer_timeline_fields(), BlackboardState, _match(), _is_valid_token_delta(), persist_hourly_token_usage_to_redis() (+1 more)

### Community 1 - "iam/models.py"
Cohesion: 0.03
Nodes (88): register_iam_action_handlers(), _handle_action(), _resolve_and_submit(), resolve_principal(), classify_onboarding(), is_effective_iam_active(), require_any_admin(), require_iam_enabled() (+80 more)

### Community 2 - "blackboard.py"
Cohesion: 0.02
Nodes (87): _get_static_maintainer_emails(), _safe_int(), resolve_approval_identity(), AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ChatRequest (+79 more)

### Community 3 - "typing"
Cohesion: 0.03
Nodes (36): normalize_model_id(), run_loop(), touch_health(), build(), _loop(), main(), _parse_interval(), touch_health() (+28 more)

### Community 4 - "tenant_http_helpers.py"
Cohesion: 0.02
Nodes (69): require_authenticated_if_enabled(), get_blackboard(), get_kg_store(), get_pulse_tracker(), extract_requested_scope(), is_verified_global_task_token_for_event(), task_token_allows_private_event(), scrub_kg_graph_for_tenant() (+61 more)

### Community 5 - "brain.py"
Cohesion: 0.02
Nodes (65): _annotation_replace(), _strip_pipeline_annotations(), _event_label_value(), _secret_name(), resolve_lesson_source_team_id(), _sanitize_lesson_text(), _close_unanswered_fc(), _contents_have_pruned_or_decayed() (+57 more)

### Community 6 - "queue.py"
Cohesion: 0.02
Nodes (86): approval_denial_detail(), can_override_domain(), warm_approval_target_binding(), get_archivist(), get_brain(), has_stateless_approver(), _acquire_hh_poll_lock(), _aligner_candidates() (+78 more)

### Community 7 - "main.py"
Cohesion: 0.03
Nodes (74): Architect, Developer, set_incident_options(), can_append_message(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request() (+66 more)

### Community 8 - "client.ts"
Cohesion: 0.03
Nodes (100): ApiError, applyLessons(), approveEvent(), closeEvent(), correctMemory(), createKnowledge(), createLesson(), createSchedule() (+92 more)

### Community 9 - "GitLabPlatform"
Cohesion: 0.04
Nodes (7): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int(), PlatformQueueItem

### Community 10 - "IAMDatabasePool"
Cohesion: 0.05
Nodes (50): DuplicatePendingRequestError, IAMNotFoundError, TeamMembershipClaim, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log() (+42 more)

### Community 11 - "GitHubPlatform"
Cohesion: 0.03
Nodes (5): GitHubPlatform, _add_fail(), _poll_one(), _one(), _poll_one()

### Community 13 - "._run_agent_task"
Cohesion: 0.04
Nodes (18): on_huddle(), on_progress(), _persist_session(), on_huddle(), on_progress(), _compute_processed_up_to(), _event_token_tenant(), _is_automated_nudge() (+10 more)

### Community 14 - "is_tenancy_enforced"
Cohesion: 0.05
Nodes (39): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), _degraded_allowed(), resolve_slack_followup_stamp(), can_slack_user_mutate_event() (+31 more)

### Community 15 - "Headhunter"
Cohesion: 0.04
Nodes (6): Headhunter, HeadhunterOperationError, PlatformSnapshot, redact_error_text(), VcsWorkItem, VcsPlatformPort

### Community 17 - "normalize_email"
Cohesion: 0.05
Nodes (15): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, IdpManagedError, normalize_email() (+7 more)

### Community 18 - "gemini_client.py"
Cohesion: 0.05
Nodes (27): build_extra_body(), is_unsupported_cache_control_error(), _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _close_or_pad_pending_fc(), _coerce_part() (+19 more)

### Community 19 - "api/types.ts"
Cohesion: 0.03
Nodes (78): DEFAULT_LOGIN_DISCLAIMER, fetchMyPendingRequests(), patchMyPreferences(), submitOnboarding(), AdminSource, Agent, AppNode, ApprovalBinding (+70 more)

### Community 20 - "tool_gates.py"
Cohesion: 0.05
Nodes (76): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+68 more)

### Community 21 - "archive_cold_tier.py"
Cohesion: 0.05
Nodes (24): bulk_read_scope(), NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), lookup_event(), clear_deep() (+16 more)

### Community 22 - "credentials.js"
Cohesion: 0.07
Nodes (65): resolveCommand(), writeAgyMcpServer(), writeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens() (+57 more)

### Community 23 - "App.tsx"
Cohesion: 0.03
Nodes (17): setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AuthConfig, App(), AuthCallbackHandler(), CortexDevPage (+9 more)

### Community 24 - "useQueue.ts"
Cohesion: 0.06
Nodes (61): bulkDeleteObservations(), deleteObservation(), getActiveEvents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getEventObservations(), getEvents() (+53 more)

### Community 26 - "ToolContext"
Cohesion: 0.06
Nodes (21): _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent() (+13 more)

### Community 27 - "PrincipalContext"
Cohesion: 0.06
Nodes (17): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache (+9 more)

### Community 28 - "headhunter.py"
Cohesion: 0.05
Nodes (11): FlowSnapshot, default_redis_health(), FlowCollector, get_flow_history(), get_flow_metrics(), get_flow_redis(), HourlyTokenRetryBuffer, ActiveEventMeta (+3 more)

### Community 29 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 30 - "ConversationTurn"
Cohesion: 0.08
Nodes (38): emit_tool_result(), _safe_int(), _coerce_turn_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_recall_pruned_turns(), _parse_turn_int() (+30 more)

### Community 31 - ".start_event_loop"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 32 - "Any"
Cohesion: 0.06
Nodes (12): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue(), _try_queue_issue() (+4 more)

### Community 33 - "._process_with_llm"
Cohesion: 0.04
Nodes (10): _BatchContext, _drain_recall_pulses(), _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes() (+2 more)

### Community 35 - "ZsetKeysetCursor"
Cohesion: 0.06
Nodes (11): ArchiveAlertEvaluator, IntervalGate, memory_ratio(), MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), ZsetKeysetCursor (+3 more)

### Community 36 - "iam.ts"
Cohesion: 0.06
Nodes (52): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+44 more)

### Community 37 - "AssistanceRequestRecord"
Cohesion: 0.07
Nodes (10): MemoryOnboardingMixin, DecisionOutcome, OnboardingInput, OnboardingResult, IamNotifierPort, IAMOnboardingPort, AssistanceRequestRecord, JoinRequestRecord (+2 more)

### Community 38 - "slack.py"
Cohesion: 0.06
Nodes (22): build_access_denied_home_view(), build_home_tab_view(), build_onboarding_home_tab_view(), _context_line(), create_feedback_block(), _format_attachments_summary(), format_plan_block(), format_task_card() (+14 more)

### Community 41 - "handlers_integration.py"
Cohesion: 0.07
Nodes (24): _alert_wrapper_retrigger(), _do_retrigger(), handle_notify_user_slack(), handle_refresh_github_context(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), handle_retrigger_jenkins_build(), _is_darwin_reentrant_caller() (+16 more)

### Community 42 - "dispatch.py"
Cohesion: 0.07
Nodes (11): _handle_wake_register(), _build_prompt(), _check_security(), consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent(), send_cancel(), __getattr__() (+3 more)

### Community 43 - "Any"
Cohesion: 0.08
Nodes (22): _build_active_overlay(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _collect_turn_overlay_part(), _extract_accepted_domain(), _extract_accepted_phase() (+14 more)

### Community 44 - "ws-client.js"
Cohesion: 0.07
Nodes (39): is429Error(), abortPendingWake(), buildRegisterPayload(), clearIdleTimer(), computeBackstopMs(), crypto, {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument } (+31 more)

### Community 45 - "nightwatcher.py"
Cohesion: 0.08
Nodes (23): PulseContext, ShiftIncident, ShiftInvestigation, build_extend_tool(), build_report_tool(), build_summary_tool(), _env_float(), execute_tool() (+15 more)

### Community 46 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 47 - "llm/__init__.py"
Cohesion: 0.07
Nodes (12): get_cache_control_controller(), get_cache_control_controller(), is_enmaas_enabled(), _parse_ceiling_ratio(), parse_tpm_limit(), QuotaPoolRegistry, reset_quota_registry(), _parse_priority_aging_sec() (+4 more)

### Community 48 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (5): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, TeamRecord, UserRecord

### Community 50 - "storage-recycler.js"
Cohesion: 0.07
Nodes (38): withTaskStorage(), MAX_TASK_WALL_MS, parsePositiveInt(), parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS (+30 more)

### Community 51 - "sanitize_untrusted_line"
Cohesion: 0.09
Nodes (22): _is_close_phase_fc(), _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block() (+14 more)

### Community 52 - "SlackChannel"
Cohesion: 0.07
Nodes (4): extract_tables(), _replace(), _md_table_to_block_kit(), SlackChannel

### Community 53 - "ClaudeAdapter"
Cohesion: 0.07
Nodes (9): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMResponse, get_event_flow() (+1 more)

### Community 54 - "EphemeralProvisioner"
Cohesion: 0.07
Nodes (5): RegNonceSecretPort, DispatchMetrics, EphemeralProvisioner, SpawnFailed, get_task_token_mode()

### Community 55 - "agent_ws_handler.py"
Cohesion: 0.10
Nodes (13): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _heartbeat() (+5 more)

### Community 56 - "Any"
Cohesion: 0.10
Nodes (6): spawn_event_namer_task(), get_user_from_slack(), format_event_summary(), resolve_slack_principal(), _degraded(), fallback_title()

### Community 57 - "TokenMeter"
Cohesion: 0.06
Nodes (6): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), BoundedModelCounter, TokenMeter, TokenUsageDict

### Community 58 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.07
Nodes (5): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 59 - "record_token_usage"
Cohesion: 0.09
Nodes (19): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), record_token_usage(), get_quota_registry() (+11 more)

### Community 60 - "NightwatcherObserver"
Cohesion: 0.08
Nodes (8): ShiftReport, _append_user_turn(), _count_failed_clusters(), _describe_stream_timeout_failure(), _env_int(), NightwatcherObserver, _finalize_analysis_handover(), _sanitize_single_line()

### Community 62 - "KnowledgeGraphStore"
Cohesion: 0.11
Nodes (9): get_graph_context(), translate_to_lookups(), _acquire(), _acquire_public_slot(), _close_pool(), KnowledgeGraphStore, _resolve_kg_connect_args(), _sanitize() (+1 more)

### Community 63 - "slack_onboarding.py"
Cohesion: 0.11
Nodes (15): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), register_onboarding_handlers(), _handle_view() (+7 more)

### Community 64 - "WorkspaceScopeContext.tsx"
Cohesion: 0.10
Nodes (30): getWSAuthFailureCallback(), ScheduleItem, setScopeHeaderGetter(), WorkspaceScope, AuthGate(), UseWorkspaceShortcutsOptions, useAuth(), MessageHandler (+22 more)

### Community 65 - "AgentRegistry"
Cohesion: 0.10
Nodes (3): AgentConnection, AgentRegistry, set_registry_and_bridge()

### Community 66 - "TaskTokenRedisAdapter"
Cohesion: 0.12
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 67 - "observations_mgmt.py"
Cohesion: 0.08
Nodes (12): get_report_client(), render_pdf(), build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation() (+4 more)

### Community 68 - "LiveAPIAdapter"
Cohesion: 0.08
Nodes (3): _build_skill_refs(), _is_private_event(), LiveAPIAdapter

### Community 70 - "useCortexData.ts"
Cohesion: 0.09
Nodes (32): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getRecentPulses(), ActiveEvent, CognitiveTopologyResponse, EventSource, MergeGraphInput (+24 more)

### Community 72 - "._cleanup_stale_events"
Cohesion: 0.06
Nodes (13): _clear_recall_emitted(), _clear_recall_pulses(), _count_trailing_brain_turns(), _find_unanswered_user_park(), _has_non_user_turns(), _is_seed_turn(), _parse_positive_int_env(), _resume_config() (+5 more)

### Community 73 - "archive_repo_memory.py"
Cohesion: 0.11
Nodes (10): keyset_rows(), OutageSwitch, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key(), sanitize_archive_payload(), sanitize_col() (+2 more)

### Community 75 - "adf_to_markdown"
Cohesion: 0.10
Nodes (11): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter, format_jira_for_llm(), adf_to_markdown(), _apply_marks(), _children(), _render() (+3 more)

### Community 76 - "observations_reporter.py"
Cohesion: 0.11
Nodes (17): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, acquire_raw_genai(), rollback_raw_genai() (+9 more)

### Community 77 - "._poll_pr_feedback"
Cohesion: 0.07
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 78 - "OpsStateContext.tsx"
Cohesion: 0.09
Nodes (26): dispatchOpsError(), generateObservationsReport(), getAgents(), getKargoStages(), notifyOnboardingRequired(), AgentRegistryEntry, ApprovalErrorKind, KargoStageStatus (+18 more)

### Community 79 - "archive_models.py"
Cohesion: 0.14
Nodes (14): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+6 more)

### Community 80 - "ArchiveDatabasePool"
Cohesion: 0.09
Nodes (6): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 81 - "planState.ts"
Cohesion: 0.11
Nodes (25): ConversationTurn, DiffFile, DiffHunk, DiffLine, isFileHeaderAt(), parseUnifiedDiff(), DeferCountdownState, useDeferCountdown() (+17 more)

### Community 82 - "StateWatcher"
Cohesion: 0.08
Nodes (3): _QueueEntry, StateWatcher, _Subscription

### Community 83 - "event_to_markdown"
Cohesion: 0.10
Nodes (12): CIAnalysis, _esc(), _esc_join(), event_to_markdown(), get_github_auth(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed() (+4 more)

### Community 84 - "graphMerge.ts"
Cohesion: 0.09
Nodes (19): TopologyCommunity, buildMergedGraphData(), computeActiveEventRadius(), CortexView, EXEC_TYPES, formatCommunityLabel(), getNeuronColor(), getNeuronSize() (+11 more)

### Community 85 - "VectorStore"
Cohesion: 0.08
Nodes (3): _decode_cursor(), _encode_cursor(), VectorStore

### Community 87 - "catalog-skills.js"
Cohesion: 0.10
Nodes (19): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+11 more)

### Community 89 - "fileAttachments.ts"
Cohesion: 0.11
Nodes (25): useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT, CRED_EXTS, encoder (+17 more)

### Community 90 - "BrainLifecyclePort"
Cohesion: 0.07
Nodes (3): BrainLifecyclePort, BroadcastPort, JarvisPeerPort

### Community 91 - "HeadhunterCircuitBreaker"
Cohesion: 0.09
Nodes (4): HeadhunterCircuitBreaker, on_headhunter_done(), _raise_if_systemic_failure(), start_headhunter_task()

### Community 92 - "cache_control.py"
Cohesion: 0.15
Nodes (7): CacheControlController, _LatchEntry, _parse_ttl(), resolve_mode(), resolve_policy(), resolve_ttl_bounds(), normalize_location()

### Community 93 - "create_schedule"
Cohesion: 0.08
Nodes (5): create_schedule(), get_schedule(), list_schedules(), toggle_schedule(), update_schedule()

### Community 94 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 95 - "graphSync.ts"
Cohesion: 0.13
Nodes (20): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+12 more)

### Community 99 - "types.py"
Cohesion: 0.10
Nodes (12): _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), is_positive_finite_timeout(), parse_timeout_env(), _patch_enum_fields(), process_stream_call_syntax_buffer(), resolve_stream_timeouts() (+4 more)

### Community 100 - "list_missions"
Cohesion: 0.13
Nodes (10): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+2 more)

### Community 101 - "._get_graph_recall"
Cohesion: 0.11
Nodes (10): _buffer_recall_pulses(), _init_tool_names(), _recall_hits_to_pulses(), _safe_bb_call(), _strip_tool_names(), _clean_neuron_id(), _format_graph_context(), _append_entity_lines() (+2 more)

### Community 102 - "ArchiveTenantFilter"
Cohesion: 0.12
Nodes (6): PgReportArchiveRepository, ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), _norm_email(), tenant_sql_args()

### Community 103 - "cli-setup.js"
Cohesion: 0.11
Nodes (21): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+13 more)

### Community 104 - "._create_system_review_event"
Cohesion: 0.14
Nodes (8): _find_wait_turn(), _format_event_summary_prefix(), _is_event_closed_or_missing(), _is_jarvis_visible(), _is_numeric_timestamp(), _normalize_status(), _resolve_user_wait_state(), _sanitize_inline_text()

### Community 105 - "ReflexSearcher"
Cohesion: 0.09
Nodes (3): _cancel_reflex_searcher(), ReflexSearcher, SentenceChunker

### Community 106 - "EventArchiveRepository"
Cohesion: 0.09
Nodes (3): CortexRepository, EventArchiveRepository, ReportArchiveRepository

### Community 107 - "AsyncGitHubClient"
Cohesion: 0.16
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 108 - "reconcile.py"
Cohesion: 0.17
Nodes (10): sanitize_redis_port(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main() (+2 more)

### Community 109 - "claude-guard.js"
Cohesion: 0.14
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 111 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 113 - "ActiveStreamsContext.tsx"
Cohesion: 0.19
Nodes (15): ActiveStreamsProvider(), ActiveStreamsContext, ActiveStreamsState, DEFAULT_ACTIVE_STREAMS, useWSReconnect(), useActiveEvents(), useQueueInvalidation(), ActiveStream (+7 more)

### Community 114 - "http-handler.js"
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

### Community 115 - "vcs-mcp.js"
Cohesion: 0.10
Nodes (8): gh, GH_PR, gl, GL_MR, HANDLERS, { isPlainObj, hasOwn, redactTokens }, readline, TOOLS

### Community 116 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 117 - "approval_blocks.py"
Cohesion: 0.23
Nodes (14): _bound_context(), build_binding_context_blocks(), build_frozen_binding_context_blocks(), _esc(), _safe_url(), _target_link(), build_approval_blocks(), build_writein_modal() (+6 more)

### Community 118 - "slack_approvals.py"
Cohesion: 0.22
Nodes (10): extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error(), split_approval_value(), register_approval_handlers() (+2 more)

### Community 119 - "._authorize_plan_decision"
Cohesion: 0.16
Nodes (6): _process_decision(), _PlanDecision, handle_approve(), handle_approve_sha(), handle_reject(), DecisionRequest

### Community 121 - "._publish_home_tab"
Cohesion: 0.15
Nodes (9): admit_slack_user(), _safe_stash(), handle_app_home_opened(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), on_dm_message() (+1 more)

### Community 122 - "AgentSessionStore"
Cohesion: 0.15
Nodes (7): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), agent_ws_endpoint(), websocket_endpoint()

### Community 124 - "orbitalPhysics.ts"
Cohesion: 0.18
Nodes (17): CommunitySeed, computeCommunityMotion(), computeNodeHome(), finiteOr(), getWorldRestPositions(), hashPhase(), isBeltCommunity(), isSimulatedNode() (+9 more)

### Community 125 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 127 - "graph/types.ts"
Cohesion: 0.21
Nodes (13): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+5 more)

### Community 128 - "jenkins-mcp.js"
Cohesion: 0.24
Nodes (16): fetchBuildParameters(), handleLine(), handleToolCall(), https, httpsGetJson(), JENKINS_URL, jenkinsGetBuildStatus(), jenkinsGetRecentBuilds() (+8 more)

### Community 130 - "slack_iam_blocks.py"
Cohesion: 0.24
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 132 - "subreaper.py"
Cohesion: 0.17
Nodes (6): handler(), main(), setup_subreaper(), install(), _make_hook(), restore()

### Community 133 - "slack_signing.py"
Cohesion: 0.26
Nodes (7): derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token(), verify_card_token(), verify_onboarding_token(), _verify_token()

### Community 136 - "has_unevaluated_close_blocker"
Cohesion: 0.13
Nodes (8): can_transition_to_close(), has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_stabilization_wake(), is_turn_jarvis_ack_or_wake(), is_turn_stabilization_wake(), _turn_field()

### Community 137 - "archive_outage.py"
Cohesion: 0.16
Nodes (5): cold_tier_ready(), is_archive_unavailable(), is_missing_schema(), is_saturated(), missing_schema_sqlstate()

### Community 138 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 139 - "create_adapter"
Cohesion: 0.13
Nodes (5): create_adapter(), get_quota_tracker(), LLMPort, _load_brain_context(), refine_instructions()

### Community 141 - "generate_map.py"
Cohesion: 0.21
Nodes (6): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 144 - "._process_candidates"
Cohesion: 0.15
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 145 - "IncidentAdapterPort"
Cohesion: 0.14
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 151 - "_build_event_state_tail_block"
Cohesion: 0.15
Nodes (3): _build_event_state_tail_block(), _clean_part(), format_tenant_overlay()

### Community 152 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 153 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 154 - "can_approve_event"
Cohesion: 0.19
Nodes (6): can_approve_event(), _interactive_git_merge_target(), _normalize_vcs_repo(), _repo_from_vcs_url(), get_cached_bindings(), extract_evidence_vcs()

### Community 155 - "slack_stash.py"
Cohesion: 0.26
Nodes (6): _handle_open(), claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt()

### Community 157 - "FailureLedger"
Cohesion: 0.23
Nodes (3): FailureLedger, is_oom(), is_transient()

### Community 158 - "fermatLayout.ts"
Cohesion: 0.24
Nodes (12): computeFermatLayout(), DUST_BELT_INNER_R, DUST_BELT_OUTER_R, hashUnitSigned(), layoutNebulae(), layoutOrbit(), MAX_ORBIT_DISCS, ORBIT_EVEN_TIER_R (+4 more)

### Community 159 - "blackboard-mcp.js"
Cohesion: 0.23
Nodes (8): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS

### Community 162 - "_batch_is_terminal_for_flush"
Cohesion: 0.17
Nodes (6): _batch_is_terminal_for_flush(), _wait_for_user_admissible(), build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index()

### Community 165 - "kubearchive-mcp.js"
Cohesion: 0.22
Nodes (7): enc(), handleToolCall(), https, httpsGet(), readline, rl, TOOLS

### Community 166 - "team-chat-mcp.js"
Cohesion: 0.27
Nodes (9): ALL_TOOLS, getTools(), handleToolCall(), http, httpGet(), httpPost(), readline, rl (+1 more)

### Community 170 - "communityHulls.ts"
Cohesion: 0.22
Nodes (8): createCachedBucketHullComputer(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), NebulaParticle, nebulaParticleCache, CommunityHull, Point2D

### Community 171 - "state.js"
Cohesion: 0.22
Nodes (8): redactDiagnosticText(), { AGENT_ROLE }, _blackboardTurns, _inboundMessages, { redactDiagnosticText }, sanitizePoisonReason(), _taskTokens, _teammateMessages

### Community 172 - "journal-mcp.js"
Cohesion: 0.22
Nodes (6): handleToolCall(), http, httpGet(), readline, rl, TOOLS

### Community 173 - "usage-tracker.js"
Cohesion: 0.31
Nodes (8): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), normalizeUsage(), USAGE_FIELDS

### Community 175 - "generate_event_title"
Cohesion: 0.22
Nodes (3): generate_event_title(), get_adapter(), _get_semaphore()

### Community 177 - "bootstrap.py"
Cohesion: 0.31
Nodes (4): parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap()

### Community 178 - "routes/kargo.py"
Cohesion: 0.24
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 179 - "ArchiveItemProcessor"
Cohesion: 0.27
Nodes (3): ArchiveItemProcessor, ItemResult, _raw_exceeds_limit()

### Community 181 - "parseReport.ts"
Cohesion: 0.24
Nodes (9): JournalEntry, KNOWN_SECTIONS, ParsedReport, ParsedSection, ParsedTurn, parseJournal(), parseReportMarkdown(), parseTurns() (+1 more)

### Community 182 - "process-group.js"
Cohesion: 0.44
Nodes (8): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn()

### Community 190 - "._resolve_live_user"
Cohesion: 0.32
Nodes (3): _expired_principal(), _is_jwt_expired(), _strip_expired_roles()

### Community 200 - "useWebGLRecovery.ts"
Cohesion: 0.38
Nodes (6): probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS, STABLE_RESET_MS, useWebGLRecovery()

### Community 201 - "clipboard.ts"
Cohesion: 0.43
Nodes (6): ANSI_SEQUENCES, CLIPBOARD_UNSAFE_CHARS, copyLogLines(), sanitizeClipboardLog(), sanitizeClipboardText(), stripAnsiSequences()

### Community 202 - "._extract_bot_instructions"
Cohesion: 0.53
Nodes (4): _is_container_terminated(), _is_fence_close(), _match_fence_open(), _prefix_tokens()

### Community 209 - "stripAnsi.ts"
Cohesion: 0.40
Nodes (4): annotationReplacer(), PIPELINE_ANNOTATION_RE, REDACTION_TRIGGER_KEYWORDS, stripJenkinsNoise()

### Community 215 - "_serialize_summary_row"
Cohesion: 0.40
Nodes (3): _has_active_subscription(), _serialize_evidence(), _serialize_summary_row()

### Community 216 - "useChat.ts"
Cohesion: 0.60
Nodes (4): createChatEvent(), TurnAttachment, ChatParams, useChat()

### Community 221 - "safeOpen.ts"
Cohesion: 0.83
Nodes (3): parseHttpUrl(), safeHttpUrl(), safeOpen()

## Knowledge Gaps
- **96 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `blackboard.py`, `typing`, `tenant_http_helpers.py`, `brain.py`, `queue.py`, `main.py`, `ArchitectureEvent`, `Brain`, `DashboardWSAdapter`, `is_tenancy_enforced`, `ScheduleRepository`, `archive_cold_tier.py`, `headhunter.py`, `ConversationTurn`, `EventDocument`, `ZsetKeysetCursor`, `slack.py`, `HeadhunterJira`, `Any`, `nightwatcher.py`, `KargoObserver`, `generate_event_title`, `BrainSkillLoader`, `ArchiveItemProcessor`, `agent_ws_handler.py`, `NightwatcherObserver`, `ArchiveReportWriter`, `observations_mgmt.py`, `LiveAPIAdapter`, `update_notebook_note`, `observations_reporter.py`, `rename_observation`, `create_schedule`, `TopologyRepository`, `list_missions`, `PulseBatch`?**
  _High betweenness centrality (0.136) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.008232981076431556 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `blackboard.py`, `typing`, `brain.py`, `queue.py`, `main.py`, `GitLabPlatform`, `GitHubPlatform`, `Brain`, `._run_agent_task`, `DashboardWSAdapter`, `is_tenancy_enforced`, `EventRepository`, `ToolContext`, `._process_with_llm`, `EventDocument`, `slack.py`, `handlers_integration.py`, `Any`, `SlackChannel`, `Any`, `Aligner`, `LiveAPIAdapter`, `._cleanup_stale_events`, `._poll_pr_feedback`, `BrainLifecyclePort`, `.websocket_handler`, `approval_blocks.py`, `._authorize_plan_decision`?**
  _High betweenness centrality (0.050) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `iam/models.py` be split into smaller, more focused modules?**
  _Cohesion score 0.02629863073244947 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `iam/models.py`, `blackboard.py`, `brain.py`, `main.py`, `._run_agent_task`, `DashboardWSAdapter`, `is_tenancy_enforced`, `_build_event_state_tail_block`, `._extract_context_flags`, `PrincipalContext`, `headhunter.py`, `ConversationTurn`, `.start_event_loop`, `._process_with_llm`, `EventDocument`, `slack.py`, `dispatch.py`, `Any`, `._resolve_llm_params`, `BrainSkillLoader`, `sanitize_untrusted_line`, `._detect_repetition_collapse`, `._cleanup_stale_events`, `._extract_bot_instructions`, `StateWatcher`, `BrainLifecyclePort`, `._get_graph_recall`, `ReflexSearcher`, `PulseBatch`, `IdleTimeoutManager`, `AgentSessionStore`?**
  _High betweenness centrality (0.047) - this node is a cross-community bridge._