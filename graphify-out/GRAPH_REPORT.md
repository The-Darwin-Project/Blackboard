# Graph Report - Blackboard  (2026-12-17)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8027 nodes · 21826 edges · 234 communities (133 shown, 101 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1762 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `341f6caf`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- typing
- PrincipalContext
- useCortexData.ts
- GitHubPlatform
- Brain
- queue.py
- tenant_http_helpers.py
- GitLabPlatform
- EventSidebar.tsx
- client.ts
- main.py
- EventEvidence
- Headhunter
- Archivist
- iam.ts
- src/models.py
- fetchApi
- brain.py
- credentials.js
- slack_approvals.py
- EventChatPanel.tsx
- EventRepository
- tool_gates.py
- AssistanceRequestRecord
- App.tsx
- infer_tenant_stamp
- ._process_with_llm
- .get_event
- headhunter.py
- IAMDatabasePool
- dashboard_ws.py
- get_service_journal
- records.py
- WorkspaceInspector.tsx
- handlers_integration.py
- ToolContext
- ConversationTurn
- ws-client.js
- ref_lucide_react
- ref_react
- jenkins-mcp.js
- cli-executor.js
- context_parts.py
- DashboardWSAdapter
- GeminiAdapter
- Aligner
- BrainSkillLoader
- useOpsControl
- types.py
- agents/__init__.py
- ReconcileScheduler
- live_api_adapter.py
- is_tenancy_enforced
- KnowledgeGraphStore
- agent_ws_handler.py
- _BrainToolContext
- auth.py
- KargoObserver
- sanitize_untrusted_line
- is_tenant_iam_active
- _run
- ClaudeAdapter
- handlers_state.py
- create_schedule
- archive_models.py
- ArchitectureGraph.tsx
- storage-recycler.js
- AgentRegistry
- hooks/index.ts
- lifespan.py
- _filter_journal_entries_for_caller
- formatter.py
- build_obs_point_pred
- dispatch.py
- cache.py
- ._process_event_inner
- repo_teams.py
- build
- src/ports.py
- headhunter_github.py
- TokenMeter
- ArchiveUnavailableError
- topology_assembler.py
- IAMRepositoryPort
- TaskTokenRedisAdapter
- StateWatcher
- headhunter_pending_todos
- ArgoCDObserver
- FlowCollector
- llm_error_classifier.py
- cli-setup.js
- SlackAccessGate
- ZsetKeysetCursor
- TokenUtilizationPage.tsx
- JenkinsAdapter
- JenkinsObserver
- GitHubAppAuth
- QuotaTracker
- IAMNotFoundError
- nightwatcher_tools.py
- InMemoryEventArchiveRepository
- ArchiveTenantFilter
- OpsStateContext.tsx
- ._handle_tool_call
- LiveAPIAdapter
- PulseBatch
- ReflexSearcher
- _sanitize_analysis_text
- NightwatcherObserver
- archive_item.py
- AsyncGitHubClient
- EphemeralProvisioner
- reconcile.py
- claude-guard.js
- state.js
- AgentSessionStore
- HeadhunterCircuitBreaker
- list_missions
- ColdLookupResult
- archive_reports_pg.py
- TaskBridge
- FailureLedger
- archive_consumer.py
- catalog-skills.js
- d8_task_token.py
- ColdLookupStatus
- ObservationRepository
- ArchiveAlertEvaluator
- JiraIncidentAdapter
- OIDCKeyAdapter
- maintainers.py
- nightwatcher.py
- EscalationRepository
- MultiInstallationManager
- InsightsPage.tsx
- JenkinsPlatformPort
- ._poll_and_stage
- KubernetesSpawnHealthAdapter
- generate_map.py
- HeadhunterJira
- get_user_from_websocket
- binding_resolver.py
- ScheduleRepository
- PgEventArchiveRepository
- ArchiveBackfillSweeper
- ._extract_context_flags
- build_gate_context
- evaluate_gates
- IdleTimeoutManager
- RegNonceSecretPort
- ._process_message
- ._connect
- has_unevaluated_close_blocker
- ._run_report_cart
- nightwatcher_prompt.py
- ArchiveQueueConsumer
- usage-tracker.js
- .start_event_loop
- GitLabTokenAuth
- adf_to_markdown
- ._clear_recovered_group_flags
- K8sNonceSecretAdapter
- SpawnPollResult
- .has_reeval_signal
- _get_canonical_or_alias
- Backoff
- ArchiveReportWriter
- ._evaluate_health
- ._triage_and_build_evidence
- create_adapter
- onboarding_blocks.py
- TimeKeeperObserver
- subreaper.py
- ._detect_repetition_collapse
- ._run_analysis_loop
- update_notebook_note
- io
- .request_stabilization_watch
- OIDCKeyPrewarmMiddleware
- ._wait_for_registration
- submit_feedback
- build_operational_briefing
- delete_notebook_note
- _WSFrameFilter
- get_intermediate_tools
- gh-wrapper.sh
- huddleSendMessage.sh
- sendResults.sh
- _patch_enum_fields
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
10. `is_tenancy_enforced()` - 90 edges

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

## Communities (234 total, 101 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (3): EventDocument, sweep_dangling_approvals(), BlackboardState

### Community 1 - "typing"
Cohesion: 0.03
Nodes (33): _annotation_replace(), _strip_pipeline_annotations(), _event_label_value(), _secret_name(), loads_dict(), _sanitize_lesson_text(), _env_flag(), _parse_job_metadata() (+25 more)

### Community 2 - "PrincipalContext"
Cohesion: 0.03
Nodes (73): register_iam_action_handlers(), _handle_action(), _resolve_and_submit(), resolve_principal(), is_effective_iam_active(), require_iam_enabled(), require_platform_admin(), IAMDatabaseUnavailableError (+65 more)

### Community 3 - "useCortexData.ts"
Cohesion: 0.03
Nodes (134): dismissProposals(), EnhancementProposal, getCognitiveGraph(), getCortexActivity(), getEventPulses(), getHandoffReports(), getKGServiceDetail(), getKGServices() (+126 more)

### Community 4 - "GitHubPlatform"
Cohesion: 0.02
Nodes (7): GitHubPlatform, _add_fail(), _poll_one(), _one(), _poll_one(), BoolOutcome, resolve_event_domain()

### Community 5 - "Brain"
Cohesion: 0.03
Nodes (9): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), DispatchMeta, event_session_tenant_kwargs(), get_registry_and_bridge() (+1 more)

### Community 6 - "queue.py"
Cohesion: 0.03
Nodes (70): resolve_lesson_source_team_id(), get_token_meter(), can_approve_event(), can_override_domain(), can_rename_event(), _normalize_email(), resolve_approval_identity(), UserContext (+62 more)

### Community 7 - "tenant_http_helpers.py"
Cohesion: 0.03
Nodes (46): require_authenticated_if_enabled(), get_blackboard(), get_pulse_tracker(), extract_requested_scope(), _is_external_d8_request(), _renew_if_valid_path(), require_tenant_read(), resolve_d8_optional_caller() (+38 more)

### Community 8 - "GitLabPlatform"
Cohesion: 0.04
Nodes (7): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 9 - "EventSidebar.tsx"
Cohesion: 0.04
Nodes (106): getActiveEvents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getEventObservations(), getGlobalObservations(), getHeadhunterPending(), getHeadhunterStatus() (+98 more)

### Community 10 - "client.ts"
Cohesion: 0.03
Nodes (104): ApiError, deleteNote(), ExtractionResult, getCurrentShift(), getNotebook(), getShiftDetail(), getShiftsList(), HeadhunterBreakerResetResponse (+96 more)

### Community 11 - "main.py"
Cohesion: 0.03
Nodes (42): Architect, set_incident_options(), SysAdmin, set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner() (+34 more)

### Community 12 - "EventEvidence"
Cohesion: 0.04
Nodes (17): extract_tables(), format_event_summary(), get_agent_notification_text(), get_turn_attachment_color(), build_onboarding_cta_blocks(), _process_decision(), admit_slack_user(), SlackChannel (+9 more)

### Community 13 - "Headhunter"
Cohesion: 0.04
Nodes (11): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+3 more)

### Community 14 - "Archivist"
Cohesion: 0.04
Nodes (4): Archivist, _decode_cursor(), _encode_cursor(), VectorStore

### Community 15 - "iam.ts"
Cohesion: 0.08
Nodes (81): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+73 more)

### Community 16 - "src/models.py"
Cohesion: 0.03
Nodes (29): AppNode, ApprovalCommitResult, ApprovalResolution, ChatRequest, ChatResponse, EventInput, EventMetrics, EventType (+21 more)

### Community 17 - "fetchApi"
Cohesion: 0.05
Nodes (77): applyLessons(), approveEvent(), correctMemory(), createKnowledge(), createLesson(), createSchedule(), deleteKnowledge(), deleteLesson() (+69 more)

### Community 18 - "brain.py"
Cohesion: 0.04
Nodes (44): _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _cancel_reflex_searcher() (+36 more)

### Community 19 - "credentials.js"
Cohesion: 0.05
Nodes (78): removeAgyMcpServer(), removeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner() (+70 more)

### Community 20 - "slack_approvals.py"
Cohesion: 0.05
Nodes (34): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+26 more)

### Community 21 - "EventChatPanel.tsx"
Cohesion: 0.06
Nodes (55): getReport(), getReports(), ReportFull, ReportMeta, DeferCountdownBar(), CompactCardStrip(), EventHistory(), TimeRange (+47 more)

### Community 23 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 24 - "AssistanceRequestRecord"
Cohesion: 0.06
Nodes (19): parse_onboarding_view_state(), register_onboarding_handlers(), _handle_view(), MemoryOnboardingMixin, DuplicatePendingRequestError, IAMValidationError, normalize_vcs_username(), OnboardingInput (+11 more)

### Community 25 - "App.tsx"
Cohesion: 0.06
Nodes (56): getConfig(), getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setScopeHeaderGetter(), setTokenGetter(), setWSAuthFailureCallback(), AppConfig (+48 more)

### Community 26 - "infer_tenant_stamp"
Cohesion: 0.07
Nodes (30): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), _check_cross_event(), _event_source(), _same_private_owner() (+22 more)

### Community 27 - "._process_with_llm"
Cohesion: 0.03
Nodes (16): _batch_is_terminal_for_flush(), _BatchContext, _contents_have_pruned_or_decayed(), _ensure_recall_tool_if_needed(), _is_close_phase_fc(), _QuotaShedState, _retry_backoff_delay(), _sanitize_error_text() (+8 more)

### Community 28 - ".get_event"
Cohesion: 0.05
Nodes (31): get_user_from_request(), get_brain(), has_stateless_approver(), _acquire_hh_poll_lock(), approve_event(), _archive_external(), _busy_lock_response(), close_event_by_user() (+23 more)

### Community 29 - "headhunter.py"
Cohesion: 0.04
Nodes (11): HeadhunterOperationError, PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot, redact_error_text(), VcsWorkItem, _NoAliasSafeLoader, on_headhunter_done() (+3 more)

### Community 30 - "IAMDatabasePool"
Cohesion: 0.07
Nodes (34): TeamMembershipClaim, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins(), set_platform_admin() (+26 more)

### Community 31 - "dashboard_ws.py"
Cohesion: 0.06
Nodes (31): _expired_principal(), _parse_ws_attachments(), _strip_expired_roles(), generate_event_title(), get_adapter(), _get_semaphore(), spawn_event_namer_task(), can_append_message() (+23 more)

### Community 32 - "get_service_journal"
Cohesion: 0.04
Nodes (11): task_token_allows_private_event(), TicketNode, _filter_journal_entries(), get_all_journal(), get_service_journal(), get_mermaid_diagram(), get_service_details(), get_topology() (+3 more)

### Community 33 - "records.py"
Cohesion: 0.06
Nodes (11): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, ResourceAlreadyBoundError, GroupSyncSnapshot, IamAuditRecord (+3 more)

### Community 34 - "WorkspaceInspector.tsx"
Cohesion: 0.06
Nodes (56): CiContext, ConversationTurn, TokenUsageDict, Props, CiContextCard(), CiContextCardProps, ConsoleTailBlock(), FailedJobRow() (+48 more)

### Community 35 - "handlers_integration.py"
Cohesion: 0.06
Nodes (35): emit_tool_result(), _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue(), handle_greenwave() (+27 more)

### Community 36 - "ToolContext"
Cohesion: 0.06
Nodes (19): _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent() (+11 more)

### Community 37 - "ConversationTurn"
Cohesion: 0.06
Nodes (30): _safe_int(), _coerce_turn_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled() (+22 more)

### Community 38 - "ws-client.js"
Cohesion: 0.06
Nodes (51): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+43 more)

### Community 39 - "ref_lucide_react"
Cohesion: 0.07
Nodes (49): createChatEvent(), TurnAttachment, AttachmentTray(), AttachmentTrayProps, formatBytes(), ChatInput(), ChatInputProps, Draft (+41 more)

### Community 40 - "ref_react"
Cohesion: 0.08
Nodes (45): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), submitFeedback(), ApprovalResolution, ApprovalResolvedSummary(), Props (+37 more)

### Community 41 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 42 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 43 - "context_parts.py"
Cohesion: 0.06
Nodes (26): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), contents_have_pruned_or_decayed(), estimate_msg_tokens(), estimate_tokens() (+18 more)

### Community 44 - "DashboardWSAdapter"
Cohesion: 0.08
Nodes (9): _cache_gen(), DashboardWSAdapter, _is_jwt_expired(), _split_bindings(), WSClientSession, prompt_display_name(), current_cache_gen(), _current_gen() (+1 more)

### Community 45 - "GeminiAdapter"
Cohesion: 0.06
Nodes (16): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+8 more)

### Community 47 - "BrainSkillLoader"
Cohesion: 0.05
Nodes (3): BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort

### Community 48 - "useOpsControl"
Cohesion: 0.07
Nodes (45): getFlowMetrics(), FlowMetrics, AgentStreamCard(), AgentStreamCardProps, MessageCards(), Dashboard(), GridTile(), GridTileProps (+37 more)

### Community 49 - "types.py"
Cohesion: 0.07
Nodes (23): _parse_priority_aging_sec(), QuotaExhaustedError, RequestExceedsBurstError, _stale_reservation_ttl_s(), derive_llm_priority(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token() (+15 more)

### Community 50 - "agents/__init__.py"
Cohesion: 0.05
Nodes (7): AgentClient, Developer, _check_security(), __getattr__(), safe_execution(), wrapper(), SecurityError

### Community 51 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 52 - "live_api_adapter.py"
Cohesion: 0.07
Nodes (22): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, record_token_usage(), get_quota_registry() (+14 more)

### Community 53 - "is_tenancy_enforced"
Cohesion: 0.06
Nodes (21): get_user_from_slack(), build_onboarding_home_tab_view(), _safe_stash(), _handle_open(), _PlanDecision, handle_app_home_opened(), _refresh_home(), claim_stash() (+13 more)

### Community 54 - "KnowledgeGraphStore"
Cohesion: 0.08
Nodes (13): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire() (+5 more)

### Community 55 - "agent_ws_handler.py"
Cohesion: 0.09
Nodes (15): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+7 more)

### Community 57 - "auth.py"
Cohesion: 0.10
Nodes (18): is_auth_enabled(), require_auth(), require_obs_admin(), has_stateless_admin(), _lower_set(), require_authenticated_if_enabled(), require_onboarded_mutation(), resolve_principal_from_user() (+10 more)

### Community 58 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 59 - "sanitize_untrusted_line"
Cohesion: 0.08
Nodes (22): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+14 more)

### Community 60 - "is_tenant_iam_active"
Cohesion: 0.07
Nodes (16): ArchitectureEvent, get_cognitive_graph(), get_event_document(), list_events(), report_tampering(), get_notebook(), assert_can_mutate_item_or_403(), assert_d8_item_access() (+8 more)

### Community 61 - "_run"
Cohesion: 0.09
Nodes (6): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 62 - "ClaudeAdapter"
Cohesion: 0.07
Nodes (8): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMResponse, delta()

### Community 63 - "handlers_state.py"
Cohesion: 0.07
Nodes (15): handle_classify_event(), handle_request_user_approval(), handle_wait_for_user(), IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort, ApprovalOption, synthesize_default_options() (+7 more)

### Community 64 - "create_schedule"
Cohesion: 0.06
Nodes (6): ScheduleCreateRequest, create_schedule(), delete_schedule(), list_schedules(), toggle_schedule(), update_schedule()

### Community 65 - "archive_models.py"
Cohesion: 0.10
Nodes (13): canonical_digest(), stored_copy_matches(), keyset_rows(), _as_dict(), build_summary_json(), dedup_turn_images(), _evidence(), _first_image_index() (+5 more)

### Community 66 - "ArchitectureGraph.tsx"
Cohesion: 0.08
Nodes (31): getGraphData(), GraphResponse, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout() (+23 more)

### Community 67 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 68 - "AgentRegistry"
Cohesion: 0.10
Nodes (5): AgentConnection, AgentRegistry, _build_prompt(), dispatch_to_agent(), send_cancel()

### Community 69 - "hooks/index.ts"
Cohesion: 0.09
Nodes (33): getEvents(), getService(), getTopology(), ArchitectureEvent, ArgoCDOperation, Service, TopologyResponse, ActivityStream() (+25 more)

### Community 70 - "lifespan.py"
Cohesion: 0.09
Nodes (17): invalidate_binding_cache(), collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop() (+9 more)

### Community 71 - "_filter_journal_entries_for_caller"
Cohesion: 0.07
Nodes (3): _filter_journal_entries_for_caller(), get_report(), _match()

### Community 72 - "formatter.py"
Cohesion: 0.08
Nodes (18): build_access_denied_home_view(), build_home_tab_view(), _context_line(), create_feedback_block(), _replace(), _format_attachments_summary(), format_plan_block(), format_task_card() (+10 more)

### Community 73 - "build_obs_point_pred"
Cohesion: 0.06
Nodes (11): build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report() (+3 more)

### Community 74 - "dispatch.py"
Cohesion: 0.10
Nodes (16): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled(), parse_tpm_limit() (+8 more)

### Community 75 - "cache.py"
Cohesion: 0.11
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 76 - "._process_event_inner"
Cohesion: 0.06
Nodes (6): _compute_processed_up_to(), _has_non_user_turns(), _is_automated_nudge(), _is_participant_turn(), _is_seed_turn(), _is_steering_turn()

### Community 77 - "repo_teams.py"
Cohesion: 0.09
Nodes (12): AuthzCachePort, GroupProviderPort, TeamRecord, ensure_team(), get_team(), list_teams(), create_team(), _eff_src() (+4 more)

### Community 78 - "build"
Cohesion: 0.08
Nodes (10): build(), _loop(), main(), touch_health(), clear_deep(), safe_cold_get(), ArchiveRebuilder, _one() (+2 more)

### Community 79 - "src/ports.py"
Cohesion: 0.06
Nodes (3): BrainLifecyclePort, BroadcastPort, JarvisPeerPort

### Community 80 - "headhunter_github.py"
Cohesion: 0.08
Nodes (12): _bot_login(), _csv_env(), _get_static_maintainer_emails(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts() (+4 more)

### Community 81 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 82 - "ArchiveUnavailableError"
Cohesion: 0.09
Nodes (7): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveUnavailableError, ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 83 - "topology_assembler.py"
Cohesion: 0.14
Nodes (19): get_kg_store(), _bridge_co_occurrence(), build_topology(), _cluster_communities(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+11 more)

### Community 85 - "TaskTokenRedisAdapter"
Cohesion: 0.13
Nodes (7): _decode(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 86 - "StateWatcher"
Cohesion: 0.09
Nodes (4): PollFn, _QueueEntry, StateWatcher, _Subscription

### Community 87 - "headhunter_pending_todos"
Cohesion: 0.10
Nodes (15): _extract_snapshot_items(), _github_active_item(), headhunter_pending_todos(), _normalized_row_keys(), headhunter_platform_status(), HeadhunterItemActionRequest, _hh_row_candidates(), _match_snapshot_item() (+7 more)

### Community 89 - "FlowCollector"
Cohesion: 0.10
Nodes (10): FlowSnapshot, _aggregate_wip_by_team(), collect_redis_health(), FlowCollector, _norm_wip_team(), _is_finite_num(), parse_worker_status(), publish_worker_status() (+2 more)

### Community 90 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 91 - "cli-setup.js"
Cohesion: 0.12
Nodes (24): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+16 more)

### Community 93 - "ZsetKeysetCursor"
Cohesion: 0.11
Nodes (5): memory_ratio(), MemoryRelief, ZsetKeysetCursor, _missing(), trim_index()

### Community 94 - "TokenUtilizationPage.tsx"
Cohesion: 0.18
Nodes (19): getFlowHistory(), getLlmTelemetry(), FlowSnapshot, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES, SparkCard(), SparkCardProps (+11 more)

### Community 97 - "GitHubAppAuth"
Cohesion: 0.11
Nodes (3): _find_pem_file(), get_github_auth(), GitHubAppAuth

### Community 98 - "QuotaTracker"
Cohesion: 0.11
Nodes (3): _parse_ceiling_ratio(), QuotaPoolRegistry, QuotaTracker

### Community 99 - "IAMNotFoundError"
Cohesion: 0.17
Nodes (8): AdminGuardrailError, IAMNotFoundError, validate_membership_change(), create_join_request(), decide_join_request(), list_join_requests(), resolve_assistance_request(), _to_join()

### Community 100 - "nightwatcher_tools.py"
Cohesion: 0.16
Nodes (12): PulseContext, ShiftIncident, ShiftInvestigation, execute_tool(), _handle_consult_deep_memory(), _handle_dispatch_investigation(), _handle_get_event_report(), _handle_post_shift_summary() (+4 more)

### Community 101 - "InMemoryEventArchiveRepository"
Cohesion: 0.13
Nodes (5): OutageSwitch, InMemoryEventArchiveRepository, InMemoryReportArchiveRepository, _score(), report_key()

### Community 102 - "ArchiveTenantFilter"
Cohesion: 0.13
Nodes (7): ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email(), tenant_sql_args(), ReportArchiveRepository

### Community 103 - "OpsStateContext.tsx"
Cohesion: 0.14
Nodes (20): getAgents(), getKargoStages(), notifyOnboardingRequired(), ApprovalErrorKind, EventEvidence, KargoStageStatus, AgentRegistryPanel(), formatConnectedSince() (+12 more)

### Community 106 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 108 - "_sanitize_analysis_text"
Cohesion: 0.10
Nodes (9): _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail(), _strip_newlines(), _validate_analysis() (+1 more)

### Community 109 - "NightwatcherObserver"
Cohesion: 0.14
Nodes (3): ShiftReport, _env_float(), NightwatcherObserver

### Community 110 - "archive_item.py"
Cohesion: 0.16
Nodes (8): ArchiveItemProcessor, ItemResult, _accepts_raw_sha1(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1(), warm_copy_confirmed()

### Community 111 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 113 - "reconcile.py"
Cohesion: 0.19
Nodes (9): _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main(), _parse_frontmatter() (+1 more)

### Community 114 - "claude-guard.js"
Cohesion: 0.15
Nodes (16): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+8 more)

### Community 115 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 116 - "AgentSessionStore"
Cohesion: 0.16
Nodes (7): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), agent_ws_endpoint(), websocket_endpoint()

### Community 118 - "list_missions"
Cohesion: 0.15
Nodes (8): approve_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission(), _validate_jira_key()

### Community 119 - "ColdLookupResult"
Cohesion: 0.11
Nodes (3): ColdLookupResult, CortexRepository, EventArchiveRepository

### Community 120 - "archive_reports_pg.py"
Cohesion: 0.11
Nodes (4): _indexed_at(), PgReportArchiveRepository, ensure_schema(), tenant_predicate_sql()

### Community 122 - "FailureLedger"
Cohesion: 0.14
Nodes (3): FailureLedger, is_oom(), is_transient()

### Community 123 - "archive_consumer.py"
Cohesion: 0.15
Nodes (6): claim_batch(), oom_tail(), cold_tier_ready(), is_archive_unavailable(), is_missing_schema(), is_saturated()

### Community 124 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 125 - "d8_task_token.py"
Cohesion: 0.16
Nodes (7): _build_principal(), extract_task_token(), is_verified_global_task_token_for_event(), reset_task_token_missing_counts(), resolve_task_caller(), TaskTokenResolution, TaskTokenClaims

### Community 126 - "ColdLookupStatus"
Cohesion: 0.20
Nodes (8): cold_lookup(), _found(), is_valid_event_id(), journal_event_ids(), lookup_event(), prefetch_journal_stamps(), _uses_tri_state(), ColdLookupStatus

### Community 131 - "maintainers.py"
Cohesion: 0.20
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 132 - "nightwatcher.py"
Cohesion: 0.17
Nodes (6): _env_int(), _fallback_platform(), _handle_declare_clusters(), reconcile_cluster_plan(), salvage_cluster_plan(), validate_cluster_plan()

### Community 135 - "InsightsPage.tsx"
Cohesion: 0.24
Nodes (13): bulkDeleteObservations(), deleteObservation(), exportObservations(), generateObservationsReport(), renameObservation(), ObservationSeries, InsightsPage(), ObservationCard() (+5 more)

### Community 136 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 141 - "generate_map.py"
Cohesion: 0.21
Nodes (6): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 143 - "get_user_from_websocket"
Cohesion: 0.16
Nodes (7): _claims_to_user(), _get_header(), get_user_from_websocket(), is_valid_bff_token(), _validate_jwt(), _validate_raw_email(), is_bff_service_probe()

### Community 144 - "binding_resolver.py"
Cohesion: 0.27
Nodes (7): _BindingSnapshot, _get_lock(), _load_snapshot(), _match_snap_team(), normalize_resource_key(), resolve_automated_stamp(), resolve_bound_team()

### Community 147 - "ArchiveBackfillSweeper"
Cohesion: 0.18
Nodes (4): cheap_candidates(), fetch_docs(), _get_many(), ArchiveBackfillSweeper

### Community 148 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 149 - "build_gate_context"
Cohesion: 0.17
Nodes (5): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 150 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 158 - "has_unevaluated_close_blocker"
Cohesion: 0.20
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 159 - "._run_report_cart"
Cohesion: 0.18
Nodes (5): extract_full_links(), build_extend_tool(), build_report_tool(), build_summary_tool(), _handle_extend_incident()

### Community 160 - "nightwatcher_prompt.py"
Cohesion: 0.20
Nodes (5): build_manifest_table(), build_report_iteration_prompt(), build_summary_prompt(), build_system_prompt(), extract_event_links()

### Community 162 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 165 - "adf_to_markdown"
Cohesion: 0.40
Nodes (8): _adf_to_text(), adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 181 - "create_adapter"
Cohesion: 0.25
Nodes (3): create_adapter(), get_quota_tracker(), LLMPort

### Community 182 - "onboarding_blocks.py"
Cohesion: 0.54
Nodes (4): build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 185 - "subreaper.py"
Cohesion: 0.38
Nodes (3): handler(), main(), setup_subreaper()

### Community 188 - "._run_analysis_loop"
Cohesion: 0.33
Nodes (3): _append_user_turn(), _finalize_analysis_handover(), get_phase_tools()

## Knowledge Gaps
- **101 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `typing`, `nightwatcher.py`, `Brain`, `queue.py`, `tenant_http_helpers.py`, `main.py`, `EventEvidence`, `._validate_gitlab_ids`, `HeadhunterJira`, `src/models.py`, `ScheduleRepository`, `brain.py`, `ArchiveBackfillSweeper`, `EventRepository`, `infer_tenant_stamp`, `.get_event`, `headhunter.py`, `dashboard_ws.py`, `get_service_journal`, `ArchiveQueueConsumer`, `ConversationTurn`, `DashboardWSAdapter`, `ArchiveReportWriter`, `BrainSkillLoader`, `live_api_adapter.py`, `is_tenancy_enforced`, `agent_ws_handler.py`, `auth.py`, `KargoObserver`, `sanitize_untrusted_line`, `is_tenant_iam_active`, `update_notebook_note`, `handlers_state.py`, `create_schedule`, `_filter_journal_entries_for_caller`, `._restage_pending_signal`, `build_obs_point_pred`, `._stage_pending_signal`, `submit_feedback`, `._count_pending`, `._downsample_snapshots`, `build`, `headhunter_github.py`, `delete_notebook_note`, `.drain_notes`, `headhunter_pending_todos`, `FlowCollector`, `ZsetKeysetCursor`, `nightwatcher_tools.py`, `LiveAPIAdapter`, `PulseBatch`, `NightwatcherObserver`, `archive_item.py`, `list_missions`, `ColdLookupResult`, `FailureLedger`, `archive_consumer.py`, `ColdLookupStatus`?**
  _High betweenness centrality (0.112) - this node is a cross-community bridge._
- **Are the 111 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 111 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.0108499095840868 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `typing`, `GitHubPlatform`, `Brain`, `queue.py`, `GitLabPlatform`, `EventEvidence`, `src/models.py`, `brain.py`, `slack_approvals.py`, `EventRepository`, `infer_tenant_stamp`, `._process_with_llm`, `.get_event`, `dashboard_ws.py`, `handlers_integration.py`, `ToolContext`, `context_parts.py`, `DashboardWSAdapter`, `Aligner`, `live_api_adapter.py`, `is_tenancy_enforced`, `handlers_state.py`, `formatter.py`, `._process_event_inner`, `src/ports.py`, `headhunter_github.py`, `._handle_tool_call`, `LiveAPIAdapter`?**
  _High betweenness centrality (0.046) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `typing` be split into smaller, more focused modules?**
  _Cohesion score 0.02625486429239939 - nodes in this community are weakly interconnected._
- **Why does `GitHubPlatform` connect `GitHubPlatform` to `ConversationTurn`, `queue.py`, `.parse_pr_url`, `EventEvidence`, `Headhunter`, `AsyncGitHubClient`, `headhunter_github.py`, `HeadhunterCircuitBreaker`, `.poll_github_run_status`, `sanitize_untrusted_line`, `headhunter.py`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._