# Graph Report - Blackboard  (2026-12-17)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8016 nodes · 21778 edges · 226 communities (136 shown, 90 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1760 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `3693b6fb`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- queue.py
- IAMError
- EventSidebar.tsx
- client.ts
- Brain
- useCortexData.ts
- tenant_http_helpers.py
- dashboard_ws.py
- blackboard.py
- PrincipalContext
- GitLabPlatform
- iam.ts
- .start_event_loop
- IAMDatabasePool
- Archivist
- brain.py
- Headhunter
- main.py
- credentials.js
- App.tsx
- os
- EventRepository
- tool_gates.py
- BrainSkillLoader
- typing
- SlackChannel
- gemini_client.py
- DashboardWSAdapter
- HeadhunterJira
- IAMRepositoryPort
- AssistanceRequestRecord
- ref_react
- json
- ._process_with_llm
- ws-client.js
- AgentRegistry
- EventHistory.tsx
- jenkins-mcp.js
- cli-executor.js
- TopologyRepository
- agents/__init__.py
- iam/models.py
- slack.py
- Aligner
- runtime.py
- sidebarMenus.tsx
- fetchApi
- StreamGrid.tsx
- headhunter.py
- slack_onboarding.py
- fileAttachments.ts
- agent_ws_handler.py
- sanitize_untrusted_line
- KnowledgeGraphStore
- formatter.py
- TaskTokenRedisAdapter
- _BrainToolContext
- llm/__init__.py
- KargoObserver
- reconcile.py
- dataclasses
- observations_mgmt.py
- VcsPlatformPort
- routes/timekeeper.py
- handlers_integration.py
- storage-recycler.js
- ArchitectureGraph.tsx
- ZsetKeysetCursor
- types.py
- EphemeralProvisioner
- dispatch.py
- handlers_lookup.py
- JenkinsObserver
- record_token_usage
- _filter_journal_entries_for_caller
- handlers_dispatch.py
- GitHubPlatform
- TokenMeter
- _run
- archive_repo_pg.py
- useTimeKeeper.ts
- ConversationTurn
- cache.py
- jenkins_observer.py
- ._process_event_inner
- ToolContext
- EscalationRepository
- ConversationTurn
- ._poll_pr_feedback
- nightwatcher_tools.py
- OperationTimeline.tsx
- QuotaTracker
- execute_approval_decision
- ArchiveUnavailableError
- ._register_handlers
- ArgoCDObserver
- archive_models.py
- BoolOutcome
- SlackAccessGate
- llm_error_classifier.py
- cli-setup.js
- LiveAPIAdapter
- ._poll_issues
- JenkinsAdapter
- start_headhunter_task
- list_missions
- NightwatcherObserver
- ._connect
- .create_platform_event
- EventArchiveRepository
- PulseBatch
- slack_approvals.py
- claude-guard.js
- state.js
- ._handle_tool_call
- AgentSessionStore
- ReflexSearcher
- HeadhunterCircuitBreaker
- flow_collector.py
- topology_assembler.py
- handlers_cross_event.py
- is_tenancy_enforced
- slack_iam_blocks.py
- GitHubAppAuth
- catalog-skills.js
- JiraIncidentAdapter
- utils/__init__.py
- ._authorize_plan_decision
- SlackIamNotifier
- schema.py
- archive_tenant_filter.py
- InMemoryEventArchiveRepository
- ObservationRepository
- ShiftsPage.tsx
- slack_signing.py
- OIDCKeyAdapter
- compress_contents
- ArchiveAlertEvaluator
- ArchiveRebuilder
- JenkinsPlatformPort
- ._poll_and_stage
- ._fetch_checks_and_legacy_status
- ScheduleCreateRequest
- RedisClient
- MultiInstallationManager
- handlers_planning.py
- ScheduleRepository
- _report_filters
- AsyncGitHubClient
- ._extract_context_flags
- build_gate_context
- evaluate_gates
- knowledge_graph_api.py
- IdleTimeoutManager
- _paginate_github_get
- ._triage_and_build_evidence
- build_onboarding_cta_blocks
- nightwatcher_prompt.py
- PgEventArchiveRepository
- archive_reports_pg.py
- usage-tracker.js
- entity_extractor.py
- GitLabTokenAuth
- copy
- ._post_agent_recall
- ._clear_recovered_group_flags
- has_unevaluated_close_blocker
- ._run_report_cart
- get_flow_metrics
- HeadhunterItemActionRequest
- SchemaGuard
- oidc_prewarm.py
- _get_canonical_or_alias
- ArchiveReportWriter
- ._create_system_review_event
- handlers_verification.py
- TimeKeeperObserver
- incidents.py
- adf_to_markdown
- ._detect_repetition_collapse
- ._run_analysis_loop
- update_notebook_note
- llm_stats
- archive_pool_config.py
- subreaper.py
- .drain_once
- event_markdown.py
- dex_proxy
- submit_feedback
- delete_notebook_note
- get_intermediate_tools
- gh-wrapper.sh
- huddleSendMessage.sh
- sendResults.sh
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
1. `BlackboardState` - 392 edges
2. `Brain` - 182 edges
3. `ConversationTurn` - 164 edges
4. `PrincipalContext` - 153 edges
5. `EventDocument` - 137 edges
6. `ToolContext` - 104 edges
7. `EventRepository` - 102 edges
8. `GitHubPlatform` - 102 edges
9. `GateContext` - 100 edges
10. `Headhunter` - 89 edges

## Surprising Connections (you probably didn't know these)
- `Archivist` --uses--> `EventDocument`  [INFERRED]
  src/agents/archivist.py → src/models.py
- `_batch_is_terminal_for_flush()` --uses--> `EventDocument`  [INFERRED]
  src/agents/brain.py → src/models.py
- `Brain` --uses--> `EventDocument`  [INFERRED]
  src/agents/brain.py → src/models.py
- `_build_active_overlay()` --uses--> `EventDocument`  [INFERRED]
  src/agents/brain.py → src/models.py
- `_build_event_state_tail_block()` --uses--> `EventDocument`  [INFERRED]
  src/agents/brain.py → src/models.py

## Import Cycles
- None detected.

## Communities (226 total, 90 thin omitted)

### Community 1 - "queue.py"
Cohesion: 0.03
Nodes (83): resolve_lesson_source_team_id(), get_token_meter(), get_archivist(), EventStatus, _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items(), apply_lessons() (+75 more)

### Community 2 - "IAMError"
Cohesion: 0.04
Nodes (60): register_iam_action_handlers(), _handle_action(), _resolve_and_submit(), require_iam_enabled(), invalidate_binding_cache(), IAMError, IAMInternalError, get_iam_cache() (+52 more)

### Community 3 - "EventSidebar.tsx"
Cohesion: 0.04
Nodes (118): createChatEvent(), getActiveEvents(), getAlignerPending(), getEventDocument(), getHeadhunterPending(), getJenkinsPending(), getWaitingApprovalEvents(), updateEventTitle() (+110 more)

### Community 4 - "client.ts"
Cohesion: 0.03
Nodes (129): approveEvent(), bulkDeleteObservations(), deleteNote(), deleteObservation(), exportObservations(), ExtractedCorrection, ExtractedLesson, ExtractionResult (+121 more)

### Community 5 - "Brain"
Cohesion: 0.03
Nodes (9): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), DispatchMeta, get_registry_and_bridge(), get_task_token_port() (+1 more)

### Community 6 - "useCortexData.ts"
Cohesion: 0.03
Nodes (121): getCognitiveGraph(), getCortexActivity(), getEventPulses(), getKGServiceDetail(), getKGServices(), getKGStats(), getKnowledgeById(), getMemory() (+113 more)

### Community 7 - "tenant_http_helpers.py"
Cohesion: 0.04
Nodes (46): require_authenticated_if_enabled(), get_blackboard(), get_pulse_tracker(), matches_active_scope_filter(), extract_requested_scope(), resolve_automated_stamp(), is_verified_global_task_token_for_event(), task_token_allows_private_event() (+38 more)

### Community 8 - "dashboard_ws.py"
Cohesion: 0.04
Nodes (48): _parse_ws_attachments(), _apply_sibling_signature(), build_function_response(), build_single_function_response(), extract_model_parts(), format_evidence_decay_reference(), _get_part_sig(), _is_empty_carrier_dict() (+40 more)

### Community 9 - "blackboard.py"
Cohesion: 0.03
Nodes (37): AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ArchitectureEvent, ChatRequest, ChatResponse, ConversationMessage (+29 more)

### Community 10 - "PrincipalContext"
Cohesion: 0.05
Nodes (49): can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_auth_enabled() (+41 more)

### Community 11 - "GitLabPlatform"
Cohesion: 0.04
Nodes (7): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 12 - "iam.ts"
Cohesion: 0.07
Nodes (89): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+81 more)

### Community 13 - ".start_event_loop"
Cohesion: 0.03
Nodes (12): get_infra_notify(), set_flow_collector(), FlowCollector, FairQueue, ReconcileScheduler, Trigger, _QueueEntry, StateWatcher (+4 more)

### Community 14 - "IAMDatabasePool"
Cohesion: 0.05
Nodes (44): AdminGuardrailError, IAMDatabaseUnavailableError, IAMNotFoundError, ResourceAlreadyBoundError, IAMDatabasePool, _init_conn(), validate_membership_change(), append_audit_log() (+36 more)

### Community 15 - "Archivist"
Cohesion: 0.04
Nodes (3): Archivist, Pulse, VectorStore

### Community 16 - "brain.py"
Cohesion: 0.04
Nodes (40): _batch_is_terminal_for_flush(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _close_unanswered_fc() (+32 more)

### Community 17 - "Headhunter"
Cohesion: 0.05
Nodes (12): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+4 more)

### Community 18 - "main.py"
Cohesion: 0.03
Nodes (36): _patch_enum_fields(), set_incident_options(), set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner(), get_architect() (+28 more)

### Community 19 - "credentials.js"
Cohesion: 0.05
Nodes (78): removeAgyMcpServer(), removeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner() (+70 more)

### Community 20 - "App.tsx"
Cohesion: 0.04
Nodes (68): dismissProposals(), EnhancementProposal, getConfig(), getHandoffReports(), getProposals(), getWSAuthFailureCallback(), HandoffReport, setOnOnboardingRequired() (+60 more)

### Community 21 - "os"
Cohesion: 0.05
Nodes (26): _safe_int(), build(), _loop(), main(), touch_health(), _load_name_mapping(), redis_selftest(), get_installation_manager() (+18 more)

### Community 23 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 24 - "BrainSkillLoader"
Cohesion: 0.03
Nodes (6): BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort, BrainLifecyclePort, BroadcastPort, JarvisPeerPort

### Community 25 - "typing"
Cohesion: 0.05
Nodes (10): get_current_shift(), get_shift_detail(), list_shifts(), bulk_read_scope(), reschedule_or_dead(), cold_tier_ready(), is_archive_unavailable(), is_missing_schema() (+2 more)

### Community 26 - "SlackChannel"
Cohesion: 0.05
Nodes (5): format_event_summary(), get_agent_notification_text(), get_turn_attachment_color(), table_block_to_code_block(), SlackChannel

### Community 27 - "gemini_client.py"
Cohesion: 0.05
Nodes (25): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+17 more)

### Community 28 - "DashboardWSAdapter"
Cohesion: 0.06
Nodes (16): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _split_bindings(), _strip_expired_roles(), BoundedEventStampCache, extract_event_id_from_frame() (+8 more)

### Community 30 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (11): DecisionOutcome, AuthzCachePort, GroupProviderPort, IAMRepositoryPort, IamNotifierPort, JoinRequestRecord, TeamRecord, create_assistance_with_notify() (+3 more)

### Community 31 - "AssistanceRequestRecord"
Cohesion: 0.06
Nodes (10): MemoryOnboardingMixin, InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, DuplicatePendingRequestError, AssistanceRequestRecord (+2 more)

### Community 32 - "ref_react"
Cohesion: 0.07
Nodes (50): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getAgents(), getEventReport(), submitFeedback(), ApprovalResolution, AgentRegistryPanel() (+42 more)

### Community 33 - "json"
Cohesion: 0.05
Nodes (16): _decode_cursor(), _encode_cursor(), Backoff, ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient(), ArchiveItemProcessor (+8 more)

### Community 34 - "._process_with_llm"
Cohesion: 0.04
Nodes (8): _BatchContext, _is_close_phase_fc(), _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json(), sha8_text()

### Community 35 - "ws-client.js"
Cohesion: 0.06
Nodes (51): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+43 more)

### Community 36 - "AgentRegistry"
Cohesion: 0.07
Nodes (7): AgentConnection, AgentRegistry, _build_prompt(), consume_wake_task(), dispatch_to_agent(), send_cancel(), TaskBridge

### Community 37 - "EventHistory.tsx"
Cohesion: 0.07
Nodes (39): getReport(), getReports(), ReportFull, ReportMeta, SubjectType, CompactCardStrip(), EventHistory(), TimeRange (+31 more)

### Community 38 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 39 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 40 - "TopologyRepository"
Cohesion: 0.04
Nodes (3): Service, get_topology(), TopologyRepository

### Community 41 - "agents/__init__.py"
Cohesion: 0.05
Nodes (9): Architect, AgentClient, Developer, _check_security(), __getattr__(), safe_execution(), wrapper(), SecurityError (+1 more)

### Community 42 - "iam/models.py"
Cohesion: 0.07
Nodes (19): collect_extra_lookup_groups(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), IdpManagedError, normalize_email(), TeamMembershipClaim (+11 more)

### Community 43 - "slack.py"
Cohesion: 0.08
Nodes (20): _sanitize_lesson_text(), _degraded_allowed(), resolve_slack_followup_stamp(), resolve_slack_intake_stamp(), resolve_slack_target_channel(), resolve_followup_stamp(), _can_access(), can_mutate_tenant_item() (+12 more)

### Community 45 - "runtime.py"
Cohesion: 0.06
Nodes (24): _BindingSnapshot, get_all_team_slack_channels(), _get_lock(), _load_snapshot(), _match_snap_team(), resolve_bound_team(), resolve_team_by_slack_channel(), resolve_team_slack_channel() (+16 more)

### Community 46 - "sidebarMenus.tsx"
Cohesion: 0.07
Nodes (50): getHeadhunterStatus(), headhunterItemAction(), HeadhunterTodo, Incident, resetHeadhunterBreaker(), triggerHeadhunterPoll(), CiContext, JenkinsPendingItem (+42 more)

### Community 47 - "fetchApi"
Cohesion: 0.08
Nodes (49): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), extractLessons(), fetchApi() (+41 more)

### Community 48 - "StreamGrid.tsx"
Cohesion: 0.07
Nodes (45): getFlowMetrics(), FlowMetrics, AgentStreamCard(), AgentStreamCardProps, MessageCards(), Dashboard(), FlowHealthWidget(), queueColor() (+37 more)

### Community 49 - "headhunter.py"
Cohesion: 0.05
Nodes (13): _walk_adf_mentions(), _walk(), PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot, VcsWorkItem, _NoAliasSafeLoader, _validate_plan_yaml() (+5 more)

### Community 50 - "slack_onboarding.py"
Cohesion: 0.08
Nodes (16): parse_onboarding_view_state(), register_onboarding_handlers(), _handle_open(), _handle_view(), classify_onboarding(), IAMValidationError, normalize_vcs_username(), OnboardingInput (+8 more)

### Community 51 - "fileAttachments.ts"
Cohesion: 0.06
Nodes (43): ApiError, submitApprovalDecision(), ApprovalOption, DecisionPayload, TurnAttachment, ApprovalDecisionCard(), ErrState, Props (+35 more)

### Community 52 - "agent_ws_handler.py"
Cohesion: 0.09
Nodes (17): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+9 more)

### Community 53 - "sanitize_untrusted_line"
Cohesion: 0.07
Nodes (23): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+15 more)

### Community 54 - "KnowledgeGraphStore"
Cohesion: 0.08
Nodes (11): _format_graph_context(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire(), _acquire_public_slot(), KnowledgeGraphStore (+3 more)

### Community 55 - "formatter.py"
Cohesion: 0.07
Nodes (25): build_approval_blocks(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), build_access_denied_home_view(), build_event_report_md() (+17 more)

### Community 56 - "TaskTokenRedisAdapter"
Cohesion: 0.08
Nodes (11): _event_label_value(), K8sNonceSecretAdapter, _secret_name(), _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl() (+3 more)

### Community 58 - "llm/__init__.py"
Cohesion: 0.07
Nodes (8): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMPort, LLMResponse

### Community 59 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 60 - "reconcile.py"
Cohesion: 0.07
Nodes (16): sanitize_redis_port(), _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay(), _build_redis_client() (+8 more)

### Community 61 - "dataclasses"
Cohesion: 0.07
Nodes (5): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 62 - "observations_mgmt.py"
Cohesion: 0.06
Nodes (13): get_report_client(), render_pdf(), build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation() (+5 more)

### Community 64 - "routes/timekeeper.py"
Cohesion: 0.06
Nodes (12): UserContext, dismiss_proposals(), DismissRequest, _assert_schedule_mutate(), create_schedule(), delete_schedule(), get_schedule(), list_schedules() (+4 more)

### Community 65 - "handlers_integration.py"
Cohesion: 0.08
Nodes (21): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+13 more)

### Community 66 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 67 - "ArchitectureGraph.tsx"
Cohesion: 0.07
Nodes (30): HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout(), ArchitectureGraphInner(), buildGraph() (+22 more)

### Community 68 - "ZsetKeysetCursor"
Cohesion: 0.07
Nodes (9): memory_ratio(), MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), ZsetKeysetCursor, _missing(), trim_index() (+1 more)

### Community 69 - "types.py"
Cohesion: 0.07
Nodes (14): _parse_priority_aging_sec(), _stale_reservation_ttl_s(), derive_llm_priority(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), parse_timeout_env(), process_stream_call_syntax_buffer() (+6 more)

### Community 70 - "EphemeralProvisioner"
Cohesion: 0.07
Nodes (4): RegNonceSecretPort, DispatchMetrics, EphemeralProvisioner, SpawnFailed

### Community 71 - "dispatch.py"
Cohesion: 0.10
Nodes (16): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled(), parse_tpm_limit() (+8 more)

### Community 72 - "handlers_lookup.py"
Cohesion: 0.08
Nodes (12): _safe_int(), _sanitize_recalled(), _format_bounded_journal(), handle_consult_deep_memory(), handle_lookup_journal(), _safe_seconds(), handle_request_user_approval(), IdleTimeoutPort (+4 more)

### Community 74 - "record_token_usage"
Cohesion: 0.11
Nodes (16): handle_google_web_search(), record_token_usage(), get_quota_registry(), acquire_raw_genai(), extract_genai_usage(), finalize_raw_genai(), _int_field(), record_raw_genai_post_hoc() (+8 more)

### Community 76 - "handlers_dispatch.py"
Cohesion: 0.09
Nodes (12): _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent() (+4 more)

### Community 78 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 80 - "archive_repo_pg.py"
Cohesion: 0.11
Nodes (11): canonical_digest(), stored_copy_matches(), _as_dict(), build_summary_json(), dedup_turn_images(), _evidence(), _first_image_index(), has_binary_payloads() (+3 more)

### Community 81 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 82 - "ConversationTurn"
Cohesion: 0.10
Nodes (28): ConversationTurn, BORDER_COLOR, PlanProgressProps, STATUS_ICON, DiffFile, DiffHunk, DiffLine, isFileHeaderAt() (+20 more)

### Community 83 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 84 - "jenkins_observer.py"
Cohesion: 0.09
Nodes (13): _annotation_replace(), _strip_pipeline_annotations(), _clamp_confidence(), _env_flag(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text() (+5 more)

### Community 85 - "._process_event_inner"
Cohesion: 0.07
Nodes (7): _compute_processed_up_to(), _has_non_user_turns(), _is_automated_nudge(), _is_participant_turn(), _is_seed_turn(), _is_steering_turn(), _sanitize_error_text()

### Community 86 - "ToolContext"
Cohesion: 0.10
Nodes (7): handle_classify_event(), handle_defer_event(), handle_hold_watch(), handle_respond_to_jarvis(), handle_wait_for_agent(), handle_wait_for_jarvis(), ToolContext

### Community 87 - "EscalationRepository"
Cohesion: 0.08
Nodes (4): PgReportArchiveRepository, ArchiveTenantFilter, tenant_sql_args(), EscalationRepository

### Community 88 - "ConversationTurn"
Cohesion: 0.19
Nodes (22): emit_tool_result(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue(), handle_greenwave() (+14 more)

### Community 89 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 90 - "nightwatcher_tools.py"
Cohesion: 0.14
Nodes (15): PulseContext, ShiftIncident, ShiftInvestigation, execute_tool(), _handle_consult_deep_memory(), _handle_declare_clusters(), _handle_dispatch_investigation(), _handle_extend_incident() (+7 more)

### Community 91 - "OperationTimeline.tsx"
Cohesion: 0.11
Nodes (25): getClosedEvents(), getEvents(), ArchitectureEvent, ArgoCDOperation, ArchitectureGraph(), EVENT_LABELS, EventItem(), EventItemProps (+17 more)

### Community 92 - "QuotaTracker"
Cohesion: 0.09
Nodes (6): get_quota_tracker(), _parse_ceiling_ratio(), QuotaPoolRegistry, QuotaExhaustedError, QuotaTracker, RequestExceedsBurstError

### Community 93 - "execute_approval_decision"
Cohesion: 0.09
Nodes (11): resolve_approval_identity(), get_brain(), execute_approval_decision(), ApprovalDecisionOutcome, resolve_selected_option(), _kargo_candidates(), KargoStageSnapshot, list_failed_stages() (+3 more)

### Community 94 - "ArchiveUnavailableError"
Cohesion: 0.11
Nodes (5): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveUnavailableError, ArchiveDatabasePool

### Community 95 - "._register_handlers"
Cohesion: 0.12
Nodes (12): admit_slack_user(), _safe_stash(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), on_dm_message(), claim_stash() (+4 more)

### Community 97 - "archive_models.py"
Cohesion: 0.13
Nodes (10): cold_lookup(), _found(), is_valid_event_id(), journal_event_ids(), lookup_event(), prefetch_journal_stamps(), _uses_tri_state(), ColdLookupResult (+2 more)

### Community 100 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 101 - "cli-setup.js"
Cohesion: 0.12
Nodes (24): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+16 more)

### Community 106 - "list_missions"
Cohesion: 0.13
Nodes (10): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+2 more)

### Community 107 - "NightwatcherObserver"
Cohesion: 0.13
Nodes (4): ShiftReport, _env_float(), _env_int(), NightwatcherObserver

### Community 110 - "EventArchiveRepository"
Cohesion: 0.09
Nodes (3): CortexRepository, EventArchiveRepository, ReportArchiveRepository

### Community 111 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 112 - "slack_approvals.py"
Cohesion: 0.20
Nodes (12): build_writein_modal(), verify_writein_metadata(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error() (+4 more)

### Community 113 - "claude-guard.js"
Cohesion: 0.15
Nodes (16): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+8 more)

### Community 114 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 116 - "AgentSessionStore"
Cohesion: 0.16
Nodes (7): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), agent_ws_endpoint(), websocket_endpoint()

### Community 119 - "flow_collector.py"
Cohesion: 0.15
Nodes (8): _aggregate_wip_by_team(), collect_redis_health(), _norm_wip_team(), _is_finite_num(), parse_worker_status(), publish_worker_status(), sanitize_error_name(), WorkerStatusReporter

### Community 120 - "topology_assembler.py"
Cohesion: 0.27
Nodes (12): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons(), _ingest_memories() (+4 more)

### Community 121 - "handlers_cross_event.py"
Cohesion: 0.18
Nodes (9): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), can_cross_event_mutate(), _check_cross_event(), event_session_tenant_kwargs(), _event_source(), is_cross_event_visible() (+1 more)

### Community 122 - "is_tenancy_enforced"
Cohesion: 0.16
Nodes (8): get_user_from_slack(), handle_app_home_opened(), _refresh_home(), can_slack_user_mutate_event(), filter_slack_events_for_user(), resolve_slack_principal(), _degraded(), is_tenancy_enforced()

### Community 123 - "slack_iam_blocks.py"
Cohesion: 0.23
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 124 - "GitHubAppAuth"
Cohesion: 0.13
Nodes (3): _find_pem_file(), get_github_auth(), GitHubAppAuth

### Community 125 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 126 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 127 - "utils/__init__.py"
Cohesion: 0.18
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 129 - "._authorize_plan_decision"
Cohesion: 0.18
Nodes (6): _process_decision(), _PlanDecision, handle_approve(), handle_approve_sha(), handle_reject(), DecisionRequest

### Community 131 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 132 - "archive_tenant_filter.py"
Cohesion: 0.17
Nodes (6): keyset_rows(), _score(), build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email()

### Community 133 - "InMemoryEventArchiveRepository"
Cohesion: 0.16
Nodes (4): OutageSwitch, InMemoryEventArchiveRepository, InMemoryReportArchiveRepository, report_key()

### Community 135 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (16): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+8 more)

### Community 137 - "slack_signing.py"
Cohesion: 0.26
Nodes (7): derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token(), verify_card_token(), verify_onboarding_token(), _verify_token()

### Community 139 - "compress_contents"
Cohesion: 0.16
Nodes (8): compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), format_prune_notice(), _is_event_state_msg(), _part_char_size(), prune_notice_count()

### Community 141 - "ArchiveRebuilder"
Cohesion: 0.17
Nodes (5): clear_deep(), safe_cold_get(), ArchiveRebuilder, _one(), rebuild_streams()

### Community 142 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 148 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 150 - "_report_filters"
Cohesion: 0.19
Nodes (6): list_reports(), _report_filters(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa()

### Community 152 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 153 - "build_gate_context"
Cohesion: 0.17
Nodes (5): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 154 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 155 - "knowledge_graph_api.py"
Cohesion: 0.27
Nodes (7): get_kg_store(), scrub_kg_graph_for_tenant(), _load(), get_knowledge_graph(), get_service_detail(), get_stats(), list_services()

### Community 158 - "_paginate_github_get"
Cohesion: 0.20
Nodes (4): is_shared_installation_manager(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 160 - "build_onboarding_cta_blocks"
Cohesion: 0.32
Nodes (6): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 161 - "nightwatcher_prompt.py"
Cohesion: 0.20
Nodes (5): build_manifest_table(), build_report_iteration_prompt(), build_system_prompt(), extract_event_links(), extract_full_links()

### Community 163 - "archive_reports_pg.py"
Cohesion: 0.18
Nodes (3): _indexed_at(), ensure_schema(), tenant_predicate_sql()

### Community 165 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 166 - "entity_extractor.py"
Cohesion: 0.31
Nodes (6): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship

### Community 169 - "copy"
Cohesion: 0.24
Nodes (3): _fallback_platform(), reconcile_cluster_plan(), salvage_cluster_plan()

### Community 173 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 174 - "._run_report_cart"
Cohesion: 0.20
Nodes (4): build_summary_prompt(), build_extend_tool(), build_report_tool(), build_summary_tool()

### Community 175 - "get_flow_metrics"
Cohesion: 0.20
Nodes (5): get_event_flow(), delta(), get_flow_history(), get_flow_metrics(), count_interactive_sessions()

### Community 184 - "handlers_verification.py"
Cohesion: 0.32
Nodes (3): can_transition_to_close(), handle_set_phase(), resolve_event_domain()

### Community 187 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 190 - "._run_analysis_loop"
Cohesion: 0.33
Nodes (3): _append_user_turn(), _finalize_analysis_handover(), get_phase_tools()

### Community 193 - "archive_pool_config.py"
Cohesion: 0.38
Nodes (3): conn_kwargs(), init_conn(), resolve_dsn()

### Community 194 - "subreaper.py"
Cohesion: 0.47
Nodes (3): handler(), main(), setup_subreaper()

## Knowledge Gaps
- **90 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `queue.py`, `Brain`, `tenant_http_helpers.py`, `dashboard_ws.py`, `blackboard.py`, `PrincipalContext`, `ArchiveRebuilder`, `brain.py`, `main.py`, `os`, `_report_filters`, `ScheduleRepository`, `BrainSkillLoader`, `typing`, `DashboardWSAdapter`, `HeadhunterJira`, `json`, `TopologyRepository`, `slack.py`, `headhunter.py`, `agent_ws_handler.py`, `ArchiveReportWriter`, `KargoObserver`, `reconcile.py`, `observations_mgmt.py`, `update_notebook_note`, `routes/timekeeper.py`, `ZsetKeysetCursor`, `types.py`, `.drain_once`, `._restage_pending_signal`, `handlers_lookup.py`, `record_token_usage`, `_filter_journal_entries_for_caller`, `submit_feedback`, `delete_notebook_note`, `jenkins_observer.py`, `ConversationTurn`, `nightwatcher_tools.py`, `execute_approval_decision`, `archive_models.py`, `LiveAPIAdapter`, `list_missions`, `NightwatcherObserver`, `PulseBatch`, `flow_collector.py`?**
  _High betweenness centrality (0.115) - this node is a cross-community bridge._
- **Are the 111 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 111 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.01019515579283926 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `queue.py`, `dashboard_ws.py`, `blackboard.py`, `PrincipalContext`, `.start_event_loop`, `Archivist`, `brain.py`, `main.py`, `._extract_context_flags`, `BrainSkillLoader`, `DashboardWSAdapter`, `IdleTimeoutManager`, `._process_with_llm`, `AgentRegistry`, `agents/__init__.py`, `._post_agent_recall`, `slack.py`, `.get_system_stability_snapshot`, `headhunter.py`, `sanitize_untrusted_line`, `._detect_repetition_collapse`, `._escalation_blocked`, `_filter_journal_entries_for_caller`, `._process_event_inner`, `ConversationTurn`, `PulseBatch`, `AgentSessionStore`, `ReflexSearcher`?**
  _High betweenness centrality (0.049) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `queue.py` be split into smaller, more focused modules?**
  _Cohesion score 0.025918257802315773 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `._authorize_plan_decision`, `queue.py`, `Brain`, `dashboard_ws.py`, `blackboard.py`, `PrincipalContext`, `GitLabPlatform`, `brain.py`, `handlers_planning.py`, `os`, `EventRepository`, `BrainSkillLoader`, `SlackChannel`, `DashboardWSAdapter`, `._process_with_llm`, `slack.py`, `Aligner`, `formatter.py`, `handlers_verification.py`, `handlers_integration.py`, `types.py`, `handlers_lookup.py`, `record_token_usage`, `handlers_dispatch.py`, `GitHubPlatform`, `._process_event_inner`, `ToolContext`, `._poll_pr_feedback`, `execute_approval_decision`, `LiveAPIAdapter`, `._handle_tool_call`, `handlers_cross_event.py`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._