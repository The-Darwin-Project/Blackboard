# Graph Report - Blackboard  (2026-12-31)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8159 nodes · 21254 edges · 246 communities (151 shown, 95 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 1821 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `5409bc1f`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- PrincipalContext
- queue.py
- IAMError
- typing
- ConversationTurn
- auth.py
- archive_models.py
- client.ts
- GitHubPlatform
- Headhunter
- GitLabPlatform
- handlers_integration.py
- llm/__init__.py
- os
- AssistanceRequestRecord
- iam/models.py
- EventRepository
- BaseModel
- Archivist
- ._run_agent_task
- api/types.ts
- src/models.py
- brain.py
- live_api_adapter.py
- Brain
- IAMNotFoundError
- jira.py
- useQueue.ts
- archive_item.py
- tool_gates.py
- SlackChannel
- main.py
- App.tsx
- credentials.js
- dependencies.py
- blackboard.py
- archive_errors.py
- iam.ts
- formatter.py
- cli-executor.js
- runtime.py
- KnowledgeGraphStore
- context_parts.py
- _run
- ReconcileScheduler
- _BrainToolContext
- ws-client.js
- ._process_with_llm
- KargoObserver
- AgentRegistry
- agent_ws_handler.py
- headhunter_models.py
- EventDocument
- BrainSkillLoader
- dashboard_ws.py
- DashboardWSAdapter
- IAMRepositoryPort
- FlowCollector
- storage-recycler.js
- LiveAPIAdapter
- VcsPlatformPort
- TaskTokenRedisAdapter
- infer_tenant_stamp
- approval_decision.py
- .start_event_loop
- gemini_client.py
- useCortexData.ts
- ClaudeAdapter
- archive_breaker.py
- .generate
- slack_iam_blocks.py
- ColdLookupStatus
- WorkspaceScopeContext.tsx
- build
- cache.py
- Aligner
- TopologyRepository
- create_schedule
- NightwatcherObserver
- ._close_and_broadcast
- QuotaTracker
- planState.ts
- http-handler.js
- slack.py
- jenkins_observer.py
- ._poll_pr_feedback
- HeadhunterJira
- lifespan.py
- EphemeralProvisioner
- graphMerge.ts
- fileAttachments.ts
- nightwatcher_tools.py
- ArgoCDObserver
- llm_error_classifier.py
- graphSync.ts
- PulseBatch
- SlackAccessGate
- is_valid_jira_key
- JenkinsAdapter
- KubernetesSpawnHealthAdapter
- JenkinsObserver
- slack_approvals.py
- JiraIncidentAdapter
- ._poll_issues
- GitHubAppAuth
- claude-guard.js
- ws_tenancy.py
- ReflexSearcher
- binding_resolver.py
- HeadhunterCircuitBreaker
- cli-setup.js
- ._create_system_review_event
- .scroll
- ._build_contents
- IdleTimeoutManager
- vcs-mcp.js
- topology_assembler.py
- ._github_poll_review_feedback
- attachments.py
- ActiveStreamsContext.tsx
- graph/types.ts
- orbitalPhysics.ts
- reconcile.py
- catalog-skills.js
- JarvisPeerPort
- maintainers.py
- record_token_usage
- _as_dict
- Any
- ObservationRepository
- jenkins-mcp.js
- TaskBridge
- nightwatcher.py
- resolve_slack_principal
- build_obs_point_pred
- EscalationRepository
- slack_signing.py
- OIDCKeyAdapter
- generate_map.py
- JenkinsPlatformPort
- ._poll_and_stage
- BrainIntrospectionPort
- build_onboarding_cta_blocks
- ._register_handlers
- AsyncGitHubClient
- resolve_live_head_sha
- scheduling/__init__.py
- AgentSessionStore
- adf_to_markdown
- ._process_candidates
- ScheduleRepository
- _report_filters
- RedisClient
- MultiInstallationManager
- ._extract_context_flags
- CacheControlController
- tenant_tail.py
- evaluate_gates
- ._drain_once
- RegNonceSecretPort
- ._connect
- knowledge_graph_api.py
- bootstrap.py
- blackboard-mcp.js
- kubearchive-mcp.js
- team-chat-mcp.js
- usage-tracker.js
- K8sNonceSecretAdapter
- build_gate_context
- src/ports.py
- GitLabTokenAuth
- fermatLayout.ts
- state.js
- journal-mcp.js
- brain_signal_hooks.py
- format_jira_for_llm
- ._triage_and_build_evidence
- communityHulls.ts
- parseReport.ts
- process-group.js
- list_shifts
- ArchiveReportWriter
- MetricsRepository
- _handle_rate_limit
- overlayStack.ts
- SecurityError
- ._format_merge_evidence
- LLMResponse
- ConversationMessage
- TimeKeeperObserver
- list_failed_stages
- ._detect_repetition_collapse
- ._run_analysis_loop
- reconcile_cluster_plan
- update_notebook_note
- CortexRepository
- Protocol
- useWebGLRecovery.ts
- clipboard.ts
- OIDCKeyPrewarmMiddleware
- stripAnsi.ts
- subreaper.py
- lensAnimator.ts
- ._mentions_bot
- dismiss_proposals
- submit_feedback
- starterChips.ts
- ._dispatch_jira_feedback
- get_current_shift
- safeOpen.ts
- estimate_content_tokens
- get_intermediate_tools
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
1. `BlackboardState` - 399 edges
2. `Brain` - 188 edges
3. `ConversationTurn` - 164 edges
4. `PrincipalContext` - 156 edges
5. `EventDocument` - 146 edges
6. `EventRepository` - 116 edges
7. `ToolContext` - 110 edges
8. `GitHubPlatform` - 103 edges
9. `Headhunter` - 99 edges
10. `GateContext` - 97 edges

## Surprising Connections (you probably didn't know these)
- `EventRepository` --uses--> `ApprovalCommitResult`  [INFERRED]
  src/state/ports.py → src/models.py
- `DashboardWSAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/dashboard_ws.py → src/state/blackboard.py
- `LiveAPIAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/live_api_adapter.py → src/state/blackboard.py
- `Brain` --uses--> `BlackboardState`  [INFERRED]
  src/agents/brain.py → src/state/blackboard.py
- `_filter_journal_entries_for_caller()` --uses--> `BlackboardState`  [INFERRED]
  src/agents/handlers_lookup.py → src/state/blackboard.py

## Import Cycles
- 3-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/models.py -> src/auth.py`
- 3-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/runtime.py -> src/auth.py`
- 4-file cycle: `src/auth.py -> src/iam/binding_resolver.py -> src/iam/authz_tenancy.py -> src/iam/models.py -> src/auth.py`

## Communities (246 total, 95 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (6): ApprovalCommitResult, EventInput, delete_notebook_note(), rename_observation(), BlackboardState, _match()

### Community 1 - "PrincipalContext"
Cohesion: 0.03
Nodes (68): get_cache_control_controller(), get_blackboard(), get_pulse_tracker(), matches_active_scope_filter(), extract_requested_scope(), _is_external_d8_request(), _renew_if_valid_path(), require_tenant_read() (+60 more)

### Community 2 - "queue.py"
Cohesion: 0.03
Nodes (80): resolve_lesson_source_team_id(), get_token_meter(), get_archivist(), _busy_lock_response(), _aligner_candidates(), aligner_pending_items(), apply_lessons(), ApproveRequest (+72 more)

### Community 3 - "IAMError"
Cohesion: 0.04
Nodes (52): require_iam_enabled(), invalidate_binding_cache(), IAMError, IdpManagedError, get_iam_cache(), create_binding(), delete_binding(), _invalidate_bindings() (+44 more)

### Community 4 - "typing"
Cohesion: 0.03
Nodes (27): SpawnHealthPort, parse_tpm_limit(), _stale_reservation_ttl_s(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), is_positive_finite_timeout(), parse_timeout_env() (+19 more)

### Community 5 - "ConversationTurn"
Cohesion: 0.05
Nodes (57): emit_tool_result(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_recall_pruned_turns(), _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn() (+49 more)

### Community 6 - "auth.py"
Cohesion: 0.04
Nodes (58): approval_denial_detail(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket() (+50 more)

### Community 7 - "archive_models.py"
Cohesion: 0.03
Nodes (36): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+28 more)

### Community 8 - "client.ts"
Cohesion: 0.03
Nodes (111): applyLessons(), approveEvent(), bulkDeleteObservations(), closeEvent(), correctMemory(), createChatEvent(), createKnowledge(), createLesson() (+103 more)

### Community 9 - "GitHubPlatform"
Cohesion: 0.03
Nodes (4): _get_static_maintainer_emails(), GitHubPlatform, _add_fail(), BoolOutcome

### Community 10 - "Headhunter"
Cohesion: 0.03
Nodes (14): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+6 more)

### Community 11 - "GitLabPlatform"
Cohesion: 0.04
Nodes (6): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 12 - "handlers_integration.py"
Cohesion: 0.04
Nodes (53): _clean_lines(), format_event_state_tail(), _sanitize_recalled(), _check_jira_event_binding(), _emit_tool_result(), _extract_raw_attachment_markdown(), _extract_raw_attachment_markdown_with_meta(), _get_jira_reporter() (+45 more)

### Community 13 - "llm/__init__.py"
Cohesion: 0.03
Nodes (31): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), _parse_ttl(), resolve_mode() (+23 more)

### Community 14 - "os"
Cohesion: 0.04
Nodes (30): _closed_statuses(), _closed_statuses_with_flag(), _secret_name(), _sanitize_lesson_text(), _get_static_maintainer_emails(), is_jira_configured(), _parse_plan_targets(), _validate_target_repo() (+22 more)

### Community 15 - "AssistanceRequestRecord"
Cohesion: 0.06
Nodes (26): MemoryOnboardingMixin, IAMValidationError, TeamMembershipClaim, DecisionOutcome, normalize_vcs_username(), OnboardingInput, OnboardingResult, PreferencesInput (+18 more)

### Community 16 - "iam/models.py"
Cohesion: 0.06
Nodes (44): IAMInternalError, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins(), set_platform_admin() (+36 more)

### Community 18 - "BaseModel"
Cohesion: 0.03
Nodes (17): AppNode, ArchitectureEvent, FlowSnapshot, GraphEdge, GraphNode, GraphResponse, JenkinsPendingItem, PendingAnomaly (+9 more)

### Community 19 - "Archivist"
Cohesion: 0.04
Nodes (4): Archivist, _defang_call_tags(), Pulse, VectorStore

### Community 20 - "._run_agent_task"
Cohesion: 0.05
Nodes (13): on_huddle(), on_progress(), _persist_session(), on_huddle(), on_progress(), _event_token_tenant(), _is_automated_nudge(), _sanitize_error_text() (+5 more)

### Community 21 - "api/types.ts"
Cohesion: 0.03
Nodes (82): DEFAULT_LOGIN_DISCLAIMER, fetchMyPendingRequests(), patchMyPreferences(), submitOnboarding(), AdminSource, Agent, AppNode, ApprovalBinding (+74 more)

### Community 22 - "src/models.py"
Cohesion: 0.04
Nodes (30): _coerce_turn_int(), _parse_turn_int(), handle_classify_event(), handle_defer_event(), handle_request_user_approval(), _reject_approval_request(), can_transition_to_close(), has_unevaluated_close_blocker() (+22 more)

### Community 23 - "brain.py"
Cohesion: 0.05
Nodes (43): _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _clear_recall_emitted() (+35 more)

### Community 24 - "live_api_adapter.py"
Cohesion: 0.04
Nodes (36): _sanitize_inline_text(), _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, _safe_int() (+28 more)

### Community 26 - "IAMNotFoundError"
Cohesion: 0.06
Nodes (14): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError, IAMNotFoundError (+6 more)

### Community 27 - "jira.py"
Cohesion: 0.06
Nodes (35): can_view_tenant_item(), _acquire_hh_poll_lock(), _actor_label(), approve_mission(), _assign_and_transition_todo(), _build_live_event_map(), _fetch_one(), _check_active_event_conflict() (+27 more)

### Community 28 - "useQueue.ts"
Cohesion: 0.05
Nodes (70): dispatchOpsError(), generateObservationsReport(), getActiveEvents(), getAgents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getEventObservations() (+62 more)

### Community 29 - "archive_item.py"
Cohesion: 0.05
Nodes (20): ArchiveItemProcessor, ItemResult, _raw_exceeds_limit(), _accepts_param(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1() (+12 more)

### Community 30 - "tool_gates.py"
Cohesion: 0.05
Nodes (76): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+68 more)

### Community 32 - "main.py"
Cohesion: 0.03
Nodes (26): should_start_headhunter(), _patch_enum_fields(), set_incident_options(), set_oidc_adapter(), set_agents(), set_archivist(), set_argocd_observer(), set_blackboard() (+18 more)

### Community 33 - "App.tsx"
Cohesion: 0.04
Nodes (17): setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AuthConfig, App(), AuthCallbackHandler(), AuthGate() (+9 more)

### Community 34 - "credentials.js"
Cohesion: 0.07
Nodes (67): removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), writeAgyMcpServer(), writeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT() (+59 more)

### Community 35 - "dependencies.py"
Cohesion: 0.04
Nodes (21): Architect, AgentClient, Developer, __getattr__(), SysAdmin, archive_read_enabled(), archivist_worker_external(), _env_flag() (+13 more)

### Community 36 - "blackboard.py"
Cohesion: 0.04
Nodes (16): sanitize_redis_port(), NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), lookup_event(), journal_event_ids() (+8 more)

### Community 37 - "archive_errors.py"
Cohesion: 0.04
Nodes (13): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient(), LedgerReplayBuffer (+5 more)

### Community 38 - "iam.ts"
Cohesion: 0.05
Nodes (59): ApiError, getService(), getTopology(), bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest() (+51 more)

### Community 39 - "formatter.py"
Cohesion: 0.05
Nodes (34): _bound_context(), build_binding_context_blocks(), build_frozen_binding_context_blocks(), _esc(), _safe_url(), _target_link(), build_approval_blocks(), _escape_mrkdwn() (+26 more)

### Community 40 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 41 - "runtime.py"
Cohesion: 0.07
Nodes (24): parse_onboarding_view_state(), register_iam_action_handlers(), _handle_action(), register_onboarding_handlers(), _handle_view(), _resolve_and_submit(), resolve_principal(), classify_onboarding() (+16 more)

### Community 42 - "KnowledgeGraphStore"
Cohesion: 0.07
Nodes (17): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _sanitize_jira_block() (+9 more)

### Community 43 - "context_parts.py"
Cohesion: 0.06
Nodes (24): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), extract_model_parts() (+16 more)

### Community 44 - "_run"
Cohesion: 0.08
Nodes (6): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 45 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 47 - "ws-client.js"
Cohesion: 0.07
Nodes (39): is429Error(), abortPendingWake(), buildRegisterPayload(), clearIdleTimer(), computeBackstopMs(), crypto, {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument } (+31 more)

### Community 48 - "._process_with_llm"
Cohesion: 0.05
Nodes (10): _batch_is_terminal_for_flush(), _BatchContext, _is_close_phase_fc(), _retry_backoff_delay(), _wait_for_user_admissible(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes() (+2 more)

### Community 49 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 50 - "AgentRegistry"
Cohesion: 0.09
Nodes (5): AgentConnection, AgentRegistry, _build_prompt(), dispatch_to_agent(), send_cancel()

### Community 51 - "agent_ws_handler.py"
Cohesion: 0.09
Nodes (16): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+8 more)

### Community 52 - "headhunter_models.py"
Cohesion: 0.05
Nodes (8): HeadhunterOperationError, JiraMissionSnapshotItem, JiraPlatformSnapshot, PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot, redact_error_text(), on_headhunter_done()

### Community 55 - "dashboard_ws.py"
Cohesion: 0.09
Nodes (17): _expired_principal(), _parse_ws_attachments(), _strip_expired_roles(), spawn_event_namer_task(), can_append_message(), prompt_display_name(), resolve_chat_stamp(), EventEvidence (+9 more)

### Community 56 - "DashboardWSAdapter"
Cohesion: 0.12
Nodes (3): DashboardWSAdapter, _is_jwt_expired(), _split_bindings()

### Community 57 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (4): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, TeamRecord

### Community 58 - "FlowCollector"
Cohesion: 0.07
Nodes (8): default_redis_health(), FlowCollector, ArchiveAlertEvaluator, IntervalGate, HourlyTokenRetryBuffer, _is_valid_token_delta(), persist_hourly_token_usage_to_redis(), _sanitize_hourly_field_part()

### Community 59 - "storage-recycler.js"
Cohesion: 0.08
Nodes (36): withTaskStorage(), MAX_TASK_WALL_MS, parsePositiveInt(), parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS (+28 more)

### Community 60 - "LiveAPIAdapter"
Cohesion: 0.07
Nodes (3): _build_skill_refs(), _is_private_event(), LiveAPIAdapter

### Community 61 - "VcsPlatformPort"
Cohesion: 0.06
Nodes (3): _get_canonical_or_alias(), VcsWorkItem, VcsPlatformPort

### Community 62 - "TaskTokenRedisAdapter"
Cohesion: 0.10
Nodes (9): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter (+1 more)

### Community 63 - "infer_tenant_stamp"
Cohesion: 0.13
Nodes (17): _degraded_allowed(), resolve_slack_followup_stamp(), resolve_followup_stamp(), _can_access(), can_mutate_tenant_item(), canonical_workspace_id(), _f(), _has_role() (+9 more)

### Community 64 - "approval_decision.py"
Cohesion: 0.09
Nodes (17): resolve_approval_identity(), _process_decision(), handle_approve(), handle_approve_sha(), handle_reject(), ApprovalResolution, execute_approval_decision(), ApprovalDecisionOutcome (+9 more)

### Community 65 - ".start_event_loop"
Cohesion: 0.06
Nodes (5): get_infra_notify(), set_flow_collector(), _QueueEntry, StateWatcher, _Subscription

### Community 66 - "gemini_client.py"
Cohesion: 0.09
Nodes (16): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _close_or_pad_pending_fc(), _coerce_part(), _decode_sig_bytes(), _extract_part_signature() (+8 more)

### Community 67 - "useCortexData.ts"
Cohesion: 0.09
Nodes (33): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getRecentPulses(), ActiveEvent, CognitiveTopologyResponse, EventSource, MergeGraphInput (+25 more)

### Community 68 - "ClaudeAdapter"
Cohesion: 0.09
Nodes (4): ClaudeAdapter, FunctionCall, LLMChunk, delta()

### Community 69 - "archive_breaker.py"
Cohesion: 0.09
Nodes (7): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, conn_kwargs(), init_conn(), resolve_dsn()

### Community 70 - ".generate"
Cohesion: 0.10
Nodes (7): get_cache_control_controller(), build_extra_body(), is_unsupported_cache_control_error(), _extract_call_syntax(), GeminiAdapter, LLMStreamInterChunkTimeoutError, LLMStreamTTFBTimeoutError

### Community 71 - "slack_iam_blocks.py"
Cohesion: 0.12
Nodes (9): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note() (+1 more)

### Community 72 - "ColdLookupStatus"
Cohesion: 0.12
Nodes (14): bulk_read_scope(), clear_deep(), reschedule_or_dead(), safe_cold_get(), ColdLookupStatus, ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep() (+6 more)

### Community 73 - "WorkspaceScopeContext.tsx"
Cohesion: 0.11
Nodes (31): getWSAuthFailureCallback(), ReportSearchParams, ScheduleItem, searchReports(), setScopeHeaderGetter(), ReportSearchResponse, WorkspaceScope, WSMessage (+23 more)

### Community 74 - "build"
Cohesion: 0.09
Nodes (12): make_token_flusher(), _flush_tokens(), run_loop(), touch_health(), build(), _loop(), main(), _parse_interval() (+4 more)

### Community 75 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 77 - "TopologyRepository"
Cohesion: 0.06
Nodes (3): Snapshot, TopologySnapshot, TopologyRepository

### Community 78 - "create_schedule"
Cohesion: 0.07
Nodes (7): ScheduleCreateRequest, create_schedule(), delete_schedule(), get_schedule(), list_schedules(), toggle_schedule(), update_schedule()

### Community 79 - "NightwatcherObserver"
Cohesion: 0.11
Nodes (4): ShiftReport, _count_failed_clusters(), NightwatcherObserver, _sanitize_single_line()

### Community 80 - "._close_and_broadcast"
Cohesion: 0.08
Nodes (4): _clear_recall_pulses(), _count_trailing_brain_turns(), _with_recall_cleanup(), wrapper()

### Community 81 - "QuotaTracker"
Cohesion: 0.09
Nodes (7): _parse_ceiling_ratio(), QuotaPoolRegistry, _parse_priority_aging_sec(), QuotaExhaustedError, QuotaTracker, RequestExceedsBurstError, Reservation

### Community 82 - "planState.ts"
Cohesion: 0.11
Nodes (25): ConversationTurn, DiffFile, DiffHunk, DiffLine, isFileHeaderAt(), parseUnifiedDiff(), DeferCountdownState, useDeferCountdown() (+17 more)

### Community 83 - "http-handler.js"
Cohesion: 0.08
Nodes (23): getRemoteClustersMeta(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, fs, path, stageEventDocument(), state, { AGENT_CLI, AGENT_MODEL, DEFAULT_WORK_DIR, PORT, BRAIN_HTTP_URL, EVENT_ID }, { claudeMergeGuard } (+15 more)

### Community 84 - "slack.py"
Cohesion: 0.09
Nodes (11): get_agent_notification_text(), get_turn_attachment_color(), table_block_to_code_block(), _handle_open(), _PlanDecision, claim_stash(), _decode(), get_user_stash_nonce() (+3 more)

### Community 85 - "jenkins_observer.py"
Cohesion: 0.10
Nodes (13): _annotation_replace(), _strip_pipeline_annotations(), _clamp_confidence(), _env_flag(), _parse_job_metadata(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text() (+5 more)

### Community 86 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 88 - "lifespan.py"
Cohesion: 0.10
Nodes (11): collect_extra_lookup_groups(), _health_supervisor_loop(), init_iam_lifespan(), shutdown_iam_lifespan(), _stop_step(), JITIdentityReconciler, _lower_set(), get_iam_reconnect_task() (+3 more)

### Community 91 - "graphMerge.ts"
Cohesion: 0.10
Nodes (18): TopologyCommunity, buildMergedGraphData(), computeActiveEventRadius(), CortexView, EXEC_TYPES, formatCommunityLabel(), getNeuronColor(), getNeuronSize() (+10 more)

### Community 92 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (26): EMPTY, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT, CRED_EXTS (+18 more)

### Community 93 - "nightwatcher_tools.py"
Cohesion: 0.13
Nodes (15): PulseContext, ShiftIncident, ShiftInvestigation, execute_tool(), _handle_consult_deep_memory(), _handle_declare_clusters(), _handle_dispatch_investigation(), _handle_extend_incident() (+7 more)

### Community 96 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 97 - "graphSync.ts"
Cohesion: 0.13
Nodes (20): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+12 more)

### Community 98 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 100 - "is_valid_jira_key"
Cohesion: 0.11
Nodes (6): _incident_suppression_binding_key(), _incident_suppression_key(), _incident_suppression_ttl_s(), _resolve_suppression_ttl(), _valid_suppression_target(), is_valid_jira_key()

### Community 104 - "slack_approvals.py"
Cohesion: 0.18
Nodes (14): build_writein_modal(), _derive_writein_hmac_key(), sign_writein_metadata(), verify_writein_metadata(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields() (+6 more)

### Community 105 - "JiraIncidentAdapter"
Cohesion: 0.11
Nodes (5): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter, _lru_get(), _lru_set()

### Community 107 - "GitHubAppAuth"
Cohesion: 0.11
Nodes (3): _find_pem_file(), get_github_auth(), GitHubAppAuth

### Community 108 - "claude-guard.js"
Cohesion: 0.13
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 109 - "ws_tenancy.py"
Cohesion: 0.13
Nodes (7): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, normalize_resource_key()

### Community 110 - "ReflexSearcher"
Cohesion: 0.09
Nodes (3): _cancel_reflex_searcher(), ReflexSearcher, SentenceChunker

### Community 111 - "binding_resolver.py"
Cohesion: 0.16
Nodes (12): _cache_gen(), _BindingSnapshot, current_cache_gen(), _current_gen(), get_all_team_slack_channels(), _get_lock(), _load_snapshot(), _match_snap_team() (+4 more)

### Community 113 - "cli-setup.js"
Cohesion: 0.13
Nodes (19): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+11 more)

### Community 114 - "._create_system_review_event"
Cohesion: 0.15
Nodes (7): _find_wait_turn(), _format_event_summary_prefix(), _is_event_closed_or_missing(), _is_jarvis_visible(), _is_numeric_timestamp(), _normalize_status(), _resolve_user_wait_state()

### Community 116 - "._build_contents"
Cohesion: 0.10
Nodes (3): _close_unanswered_fc(), _ensure_recall_tool_if_needed(), _QuotaShedState

### Community 118 - "vcs-mcp.js"
Cohesion: 0.10
Nodes (8): gh, GH_PR, gl, GL_MR, HANDLERS, { isPlainObj, hasOwn, redactTokens }, readline, TOOLS

### Community 119 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 121 - "attachments.py"
Cohesion: 0.23
Nodes (12): AttachmentValidationError, _data_url(), enforce_event_attachment_budget(), is_credential_file(), _kind(), sanitize_attachment_filename(), sanitize_declared_mime(), _size() (+4 more)

### Community 122 - "ActiveStreamsContext.tsx"
Cohesion: 0.19
Nodes (14): ActiveStreamsProvider(), ActiveStreamsContext, ActiveStreamsState, DEFAULT_ACTIVE_STREAMS, useWSReconnect(), useQueueInvalidation(), ActiveStream, applyProgress() (+6 more)

### Community 123 - "graph/types.ts"
Cohesion: 0.18
Nodes (15): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+7 more)

### Community 124 - "orbitalPhysics.ts"
Cohesion: 0.16
Nodes (18): MAX_ORBIT_DISCS, CommunitySeed, computeCommunityMotion(), computeNodeHome(), finiteOr(), getWorldRestPositions(), hashPhase(), isBeltCommunity() (+10 more)

### Community 125 - "reconcile.py"
Cohesion: 0.20
Nodes (9): _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main(), _parse_frontmatter() (+1 more)

### Community 126 - "catalog-skills.js"
Cohesion: 0.15
Nodes (14): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+6 more)

### Community 128 - "maintainers.py"
Cohesion: 0.17
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 129 - "record_token_usage"
Cohesion: 0.15
Nodes (6): generate_event_title(), get_adapter(), _get_semaphore(), create_adapter(), record_token_usage(), sanitize_title()

### Community 133 - "jenkins-mcp.js"
Cohesion: 0.24
Nodes (16): fetchBuildParameters(), handleLine(), handleToolCall(), https, httpsGetJson(), JENKINS_URL, jenkinsGetBuildStatus(), jenkinsGetRecentBuilds() (+8 more)

### Community 135 - "nightwatcher.py"
Cohesion: 0.12
Nodes (6): _describe_stream_timeout_failure(), _env_int(), build_extend_tool(), build_report_tool(), build_summary_tool(), _env_float()

### Community 136 - "resolve_slack_principal"
Cohesion: 0.15
Nodes (8): get_user_from_slack(), handle_app_home_opened(), _refresh_home(), can_slack_user_mutate_event(), filter_slack_events_for_user(), resolve_slack_principal(), _degraded(), resolve_slack_target_channel()

### Community 137 - "build_obs_point_pred"
Cohesion: 0.13
Nodes (3): build_obs_point_pred(), get_event_observations(), get_global_observations()

### Community 139 - "slack_signing.py"
Cohesion: 0.26
Nodes (7): derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token(), verify_card_token(), verify_onboarding_token(), _verify_token()

### Community 142 - "generate_map.py"
Cohesion: 0.19
Nodes (6): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 143 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 146 - "build_onboarding_cta_blocks"
Cohesion: 0.24
Nodes (6): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 147 - "._register_handlers"
Cohesion: 0.21
Nodes (7): admit_slack_user(), _safe_stash(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), on_dm_message()

### Community 149 - "resolve_live_head_sha"
Cohesion: 0.20
Nodes (7): _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha(), is_stale_verification_gitlab_mirror(), _is_vcs_backed_event(), resolve_live_head_sha(), verify_merge_guard()

### Community 150 - "scheduling/__init__.py"
Cohesion: 0.21
Nodes (6): GitHubPrRef, GitHubRunRef, GitLabMrRef, GitLabPipelineRef, KargoStageRef, PollFn

### Community 151 - "AgentSessionStore"
Cohesion: 0.23
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 152 - "adf_to_markdown"
Cohesion: 0.25
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 155 - "_report_filters"
Cohesion: 0.19
Nodes (6): list_reports(), _report_filters(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa()

### Community 158 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 160 - "tenant_tail.py"
Cohesion: 0.26
Nodes (7): can_cross_event_mutate(), _check_cross_event(), _clean_part(), _event_source(), format_tenant_overlay(), is_cross_event_visible(), _same_private_owner()

### Community 161 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 165 - "knowledge_graph_api.py"
Cohesion: 0.29
Nodes (6): get_kg_store(), scrub_kg_graph_for_tenant(), get_knowledge_graph(), get_service_detail(), get_stats(), list_services()

### Community 166 - "bootstrap.py"
Cohesion: 0.27
Nodes (5): on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap()

### Community 167 - "blackboard-mcp.js"
Cohesion: 0.25
Nodes (8): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS

### Community 168 - "kubearchive-mcp.js"
Cohesion: 0.22
Nodes (7): enc(), handleToolCall(), https, httpsGet(), readline, rl, TOOLS

### Community 169 - "team-chat-mcp.js"
Cohesion: 0.27
Nodes (9): ALL_TOOLS, getTools(), handleToolCall(), http, httpGet(), httpPost(), readline, rl (+1 more)

### Community 170 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 172 - "build_gate_context"
Cohesion: 0.18
Nodes (5): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 175 - "fermatLayout.ts"
Cohesion: 0.33
Nodes (10): precomputeHullBuckets(), compareCommunityIds(), computeFermatLayout(), hashUnitSigned(), layoutNebulae(), layoutOrbit(), ORBIT_EVEN_TIER_R, ORBIT_ODD_TIER_R (+2 more)

### Community 176 - "state.js"
Cohesion: 0.22
Nodes (8): redactDiagnosticText(), { AGENT_ROLE }, _blackboardTurns, _inboundMessages, { redactDiagnosticText }, sanitizePoisonReason(), _taskTokens, _teammateMessages

### Community 177 - "journal-mcp.js"
Cohesion: 0.22
Nodes (6): handleToolCall(), http, httpGet(), readline, rl, TOOLS

### Community 178 - "brain_signal_hooks.py"
Cohesion: 0.27
Nodes (3): install(), _make_hook(), restore()

### Community 184 - "communityHulls.ts"
Cohesion: 0.24
Nodes (7): createCachedBucketHullComputer(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), NebulaParticle, nebulaParticleCache, CommunityHull

### Community 185 - "parseReport.ts"
Cohesion: 0.24
Nodes (9): JournalEntry, KNOWN_SECTIONS, ParsedReport, ParsedSection, ParsedTurn, parseJournal(), parseReportMarkdown(), parseTurns() (+1 more)

### Community 186 - "process-group.js"
Cohesion: 0.44
Nodes (8): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn()

### Community 192 - "_handle_rate_limit"
Cohesion: 0.28
Nodes (3): _handle_rate_limit(), parse_github_next_link(), _safe_parse_int()

### Community 193 - "overlayStack.ts"
Cohesion: 0.31
Nodes (5): handleKeyDown(), OverlayEntry, pushOverlayEscape(), stack, useDismissOnOutsideOrEscape()

### Community 194 - "SecurityError"
Cohesion: 0.25
Nodes (4): _check_security(), safe_execution(), wrapper(), SecurityError

### Community 195 - "._format_merge_evidence"
Cohesion: 0.36
Nodes (4): _is_container_terminated(), _is_fence_close(), _match_fence_open(), _prefix_tokens()

### Community 199 - "list_failed_stages"
Cohesion: 0.25
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 202 - "._run_analysis_loop"
Cohesion: 0.33
Nodes (3): _append_user_turn(), _finalize_analysis_handover(), get_phase_tools()

### Community 203 - "reconcile_cluster_plan"
Cohesion: 0.29
Nodes (3): _fallback_platform(), reconcile_cluster_plan(), salvage_cluster_plan()

### Community 207 - "useWebGLRecovery.ts"
Cohesion: 0.38
Nodes (6): probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS, STABLE_RESET_MS, useWebGLRecovery()

### Community 208 - "clipboard.ts"
Cohesion: 0.43
Nodes (6): ANSI_SEQUENCES, CLIPBOARD_UNSAFE_CHARS, copyLogLines(), sanitizeClipboardLog(), sanitizeClipboardText(), stripAnsiSequences()

### Community 211 - "stripAnsi.ts"
Cohesion: 0.40
Nodes (4): annotationReplacer(), PIPELINE_ANNOTATION_RE, REDACTION_TRIGGER_KEYWORDS, stripJenkinsNoise()

### Community 212 - "subreaper.py"
Cohesion: 0.60
Nodes (3): handler(), main(), setup_subreaper()

### Community 223 - "safeOpen.ts"
Cohesion: 0.83
Nodes (3): parseHttpUrl(), safeHttpUrl(), safeOpen()

## Knowledge Gaps
- **95 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `record_token_usage`, `PrincipalContext`, `queue.py`, `typing`, `ConversationTurn`, `auth.py`, `nightwatcher.py`, `build_obs_point_pred`, `os`, `BaseModel`, `src/models.py`, `brain.py`, `live_api_adapter.py`, `Brain`, `ScheduleRepository`, `jira.py`, `_report_filters`, `archive_item.py`, `main.py`, `dependencies.py`, `blackboard.py`, `archive_errors.py`, `KargoObserver`, `agent_ws_handler.py`, `EventDocument`, `BrainSkillLoader`, `dashboard_ws.py`, `DashboardWSAdapter`, `FlowCollector`, `LiveAPIAdapter`, `list_shifts`, `ArchiveReportWriter`, `infer_tenant_stamp`, `approval_decision.py`, `ConversationMessage`, `ColdLookupStatus`, `build`, `update_notebook_note`, `TopologyRepository`, `create_schedule`, `NightwatcherObserver`, `slack.py`, `jenkins_observer.py`, `HeadhunterJira`, `submit_feedback`, `nightwatcher_tools.py`, `get_current_shift`, `PulseBatch`, `is_valid_jira_key`, `ws_tenancy.py`, `attachments.py`?**
  _High betweenness centrality (0.130) - this node is a cross-community bridge._
- **Are the 107 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 107 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.008409596834034134 - nodes in this community are weakly interconnected._
- **Why does `Headhunter` connect `Headhunter` to `typing`, `GitHubPlatform`, `.extract_gitlab_state_key`, `GitLabPlatform`, `os`, `HeadhunterCircuitBreaker`, `.parse_mr_url`, `headhunter_models.py`, `.extract_github_state_key`, `.parse_pr_url`, `._github_poll_review_feedback`, `HeadhunterJira`, `._group_by_mr`, `._dispatch_jira_feedback`, `VcsPlatformPort`?**
  _High betweenness centrality (0.066) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `PrincipalContext` be split into smaller, more focused modules?**
  _Cohesion score 0.029964570948177505 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `maintainers.py`, `PrincipalContext`, `BlackboardState`, `ConversationTurn`, `BrainIntrospectionPort`, `Archivist`, `._run_agent_task`, `src/models.py`, `brain.py`, `AgentSessionStore`, `._extract_context_flags`, `main.py`, `dependencies.py`, `KnowledgeGraphStore`, `ReconcileScheduler`, `._process_with_llm`, `EventDocument`, `BrainSkillLoader`, `dashboard_ws.py`, `DashboardWSAdapter`, `FlowCollector`, `infer_tenant_stamp`, `.start_event_loop`, `._format_merge_evidence`, `._detect_repetition_collapse`, `._close_and_broadcast`, `slack.py`, `PulseBatch`, `ws_tenancy.py`, `ReflexSearcher`, `._build_contents`, `IdleTimeoutManager`, `attachments.py`, `JarvisPeerPort`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._