# Graph Report - Blackboard  (2026-12-20)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8123 nodes · 22067 edges · 259 communities (136 shown, 123 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1778 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `52293f34`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- iam/models.py
- BlackboardState
- typing
- auth.py
- queue.py
- EventSidebar.tsx
- ConversationTurn
- dashboard_ws.py
- is_tenancy_enforced
- client.ts
- brain.py
- Archivist
- App.tsx
- GitHubPlatform
- Brain
- credentials.js
- EventRepository
- Headhunter
- slack.py
- gemini_client.py
- main.py
- prompt_sanitize.py
- agent_ws_handler.py
- ref_react
- tool_gates.py
- EventStatus
- iam.ts
- dependencies.py
- api/types.ts
- is_iam_enabled
- WorkspaceInspector.tsx
- ._run_agent_task
- ws-client.js
- archive_cold_tier.py
- jenkins-mcp.js
- cli-executor.js
- EventHistory.tsx
- src/models.py
- handlers_integration.py
- ref_lucide_react
- ._process_with_llm
- DashboardWSAdapter
- Aligner
- VcsPlatformPort
- ReconcileScheduler
- formatter.py
- TaskTokenRedisAdapter
- archive_item.py
- ArchiveTenantFilter
- _BrainToolContext
- BoolOutcome
- archive_repo_memory.py
- _run
- get_quota_registry
- UserContext
- iam_schemas.py
- storage-recycler.js
- get_service_journal
- sanitize_untrusted_line
- llm/__init__.py
- EventChatPanel.tsx
- KubernetesSpawnHealthAdapter
- get_iam_cache
- CortexGraph.tsx
- EphemeralProvisioner
- AgentRegistry
- nightwatcher_tools.py
- ref_tanstack_react_query
- ArchiveDatabasePool
- StreamGrid.tsx
- ArchitectureGraph.tsx
- PrincipalContext
- dispatch.py
- lifespan.py
- CortexPage.tsx
- ScheduleRepository
- types.py
- graphMerge.ts
- KnowledgeGraphStore
- .get_service
- ._poll_pr_feedback
- IAMError
- OperationTimeline.tsx
- quota_tracker.py
- SlackAccessGate
- ClaudeAdapter
- ._get
- NightwatcherObserver
- active_repo_or_503
- BrainSkillLoader
- vcs_approval.py
- llm_error_classifier.py
- cli-setup.js
- LiveAPIAdapter
- GitLabPlatform
- observers/kargo.py
- JenkinsAdapter
- JenkinsObserver
- ArgoCDObserver
- fileAttachments.ts
- .start_event_loop
- TopologyRepository
- .enforce_domain_override
- GitHubAppAuth
- ._handle_tool_call
- PulseBatch
- ReflexSearcher
- _sanitize_analysis_text
- KargoObserver
- list_missions
- AsyncGitHubClient
- archive_raw_sha1.py
- SlackIamNotifier
- claude-guard.js
- state.js
- topology_assembler.py
- HeadhunterCircuitBreaker
- ArchitectureEvent
- build_upsert_args
- start_headhunter_task
- HeadhunterJira
- iam_bindings.py
- list_schedules
- catalog-skills.js
- JarvisPeerPort
- RedisClient
- ObservationRepository
- ShiftsPage.tsx
- _reconcile
- graph_recall.py
- slack_iam_blocks.py
- JiraIncidentAdapter
- OIDCKeyAdapter
- create_adapter
- build
- upsert_team_member
- ArchiveAlertEvaluator
- PgEventArchiveRepository
- ZsetKeysetCursor
- MultiInstallationManager
- graph/types.ts
- JenkinsPlatformPort
- ._poll_and_stage
- AgentSessionStore
- BrainLifecyclePort
- ._discover
- LedgerReplayBuffer
- attachment_limits.py
- gitlab_token.py
- NeuronInfoPanel.tsx
- resolve_ca_bundle
- .poll_work_items
- _valid_positive_int
- nightwatcher_prompt.py
- _report_filters
- generate_map.py
- handlers_planning.py
- tenant_tail.py
- build_gate_context
- evaluate_gates
- IncidentAdapterPort
- IdleTimeoutManager
- cortex-pulse-handler.ts
- ._process_message
- ._emit_executive_pulse
- FlowCollector
- archive_sweep_fetch.py
- usage-tracker.js
- ._connect
- AuthzCachePort
- adf_to_markdown
- ._cleanup_stale_events
- ._extract_context_flags
- ._clear_recovered_group_flags
- approval_ops.py
- BrainIntrospectionPort
- MemoryRelief
- SchemaGuard
- .has_reeval_signal
- _get_canonical_or_alias
- record_token_usage
- MessageStatus
- list_shifts
- ArchiveReportWriter
- ._create_system_review_event
- ._triage_and_build_evidence
- ConversationMessage
- list_failed_stages
- ._detect_repetition_collapse
- can_append_message
- get_flow_redis
- update_notebook_note
- llm_stats
- PgReportArchiveRepository
- CortexRepository
- subreaper.py
- io
- _get_static_maintainer_emails
- JITIdentityReconciler
- OIDCKeyPrewarmMiddleware
- rename_observation
- ArchiveBackfillSweeper
- event_markdown.py
- starterChips.ts
- dex_proxy
- _resolve_event_agent_conn
- QuotaExhaustedError
- salvage_cluster_plan
- submit_feedback
- is_stabilization_wake
- archive_tenant_sql.py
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
1. `BlackboardState` - 382 edges
2. `Brain` - 182 edges
3. `ConversationTurn` - 164 edges
4. `PrincipalContext` - 154 edges
5. `EventDocument` - 140 edges
6. `EventRepository` - 109 edges
7. `ToolContext` - 104 edges
8. `GitHubPlatform` - 102 edges
9. `GateContext` - 100 edges
10. `is_tenancy_enforced()` - 90 edges

## Surprising Connections (you probably didn't know these)
- `MemoryOnboardingMixin` --uses--> `IAMValidationError`  [INFERRED]
  src/iam/memory_onboarding_repo.py → src/iam/models.py
- `MemoryOnboardingMixin` --uses--> `OnboardingInput`  [INFERRED]
  src/iam/memory_onboarding_repo.py → src/iam/onboarding_models.py
- `MemoryTeamsMixin` --uses--> `IAMError`  [INFERRED]
  src/iam/memory_teams_repo.py → src/iam/models.py
- `register_iam_action_handlers()` --uses--> `AdminGuardrailError`  [INFERRED]
  src/channels/slack_iam_actions.py → src/iam/models.py
- `decide_join_request()` --uses--> `AdminGuardrailError`  [INFERRED]
  src/routes/iam_inbox.py → src/iam/models.py

## Import Cycles
- None detected.

## Communities (259 total, 123 thin omitted)

### Community 0 - "iam/models.py"
Cohesion: 0.02
Nodes (74): MemoryOnboardingMixin, InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError (+66 more)

### Community 1 - "BlackboardState"
Cohesion: 0.01
Nodes (4): EventDocument, delete_notebook_note(), delete_observation(), BlackboardState

### Community 2 - "typing"
Cohesion: 0.02
Nodes (40): _annotation_replace(), _strip_pipeline_annotations(), _sanitize_lesson_text(), PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot, _safe_int(), _env_flag() (+32 more)

### Community 3 - "auth.py"
Cohesion: 0.03
Nodes (64): require_authenticated_if_enabled(), get_blackboard(), get_kg_store(), get_pulse_tracker(), extract_requested_scope(), resolve_automated_stamp(), extract_task_token(), get_task_token_missing_counts() (+56 more)

### Community 4 - "queue.py"
Cohesion: 0.03
Nodes (76): resolve_lesson_source_team_id(), get_token_meter(), get_archivist(), _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items(), apply_lessons(), ApproveRequest (+68 more)

### Community 5 - "EventSidebar.tsx"
Cohesion: 0.04
Nodes (116): getActiveEvents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getGraphData(), getHeadhunterPending(), getHeadhunterStatus(), getIncidents() (+108 more)

### Community 6 - "ConversationTurn"
Cohesion: 0.05
Nodes (57): emit_tool_result(), _safe_int(), _coerce_turn_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_recall_pruned_turns(), _parse_turn_int() (+49 more)

### Community 7 - "dashboard_ws.py"
Cohesion: 0.04
Nodes (49): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), _degraded_allowed(), resolve_slack_followup_stamp(), can_slack_user_mutate_event() (+41 more)

### Community 8 - "is_tenancy_enforced"
Cohesion: 0.04
Nodes (20): spawn_event_namer_task(), extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), _PlanDecision, SlackChannel, handle_app_home_opened(), handle_app_mention() (+12 more)

### Community 9 - "client.ts"
Cohesion: 0.04
Nodes (89): ApiError, approveEvent(), bulkDeleteObservations(), createSchedule(), deleteNote(), deleteObservation(), deleteSchedule(), exportObservations() (+81 more)

### Community 10 - "brain.py"
Cohesion: 0.04
Nodes (53): _batch_is_terminal_for_flush(), _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx() (+45 more)

### Community 11 - "Archivist"
Cohesion: 0.04
Nodes (4): Archivist, _decode_cursor(), _encode_cursor(), VectorStore

### Community 12 - "App.tsx"
Cohesion: 0.04
Nodes (79): dismissProposals(), EnhancementProposal, getConfig(), getHandoffReports(), getProposals(), getWSAuthFailureCallback(), HandoffReport, setOnOnboardingRequired() (+71 more)

### Community 13 - "GitHubPlatform"
Cohesion: 0.03
Nodes (5): GitHubPlatform, _add_fail(), _poll_one(), _one(), _poll_one()

### Community 15 - "credentials.js"
Cohesion: 0.05
Nodes (78): removeAgyMcpServer(), removeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner() (+70 more)

### Community 17 - "Headhunter"
Cohesion: 0.05
Nodes (14): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+6 more)

### Community 18 - "slack.py"
Cohesion: 0.05
Nodes (32): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), admit_slack_user() (+24 more)

### Community 19 - "gemini_client.py"
Cohesion: 0.05
Nodes (25): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+17 more)

### Community 20 - "main.py"
Cohesion: 0.03
Nodes (33): set_incident_options(), set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_archive_pool(), get_flow_collector(), set_agents() (+25 more)

### Community 21 - "prompt_sanitize.py"
Cohesion: 0.04
Nodes (34): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), extract_model_parts() (+26 more)

### Community 22 - "agent_ws_handler.py"
Cohesion: 0.05
Nodes (25): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+17 more)

### Community 23 - "ref_react"
Cohesion: 0.05
Nodes (58): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), submitApprovalDecision(), submitFeedback(), ApprovalOption, DecisionPayload (+50 more)

### Community 24 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 25 - "EventStatus"
Cohesion: 0.04
Nodes (23): get_brain(), has_stateless_approver(), EventStatus, get_event_document(), report_tampering(), get_event_observations(), get_global_observations(), approve_event() (+15 more)

### Community 26 - "iam.ts"
Cohesion: 0.11
Nodes (67): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+59 more)

### Community 27 - "dependencies.py"
Cohesion: 0.04
Nodes (16): Architect, AgentClient, Developer, _check_security(), __getattr__(), safe_execution(), wrapper(), SecurityError (+8 more)

### Community 28 - "api/types.ts"
Cohesion: 0.04
Nodes (66): getFlowHistory(), getLlmTelemetry(), AdminSource, Agent, AppNode, ApprovalEffect, ApprovalResolution, AttachmentKind (+58 more)

### Community 29 - "is_iam_enabled"
Cohesion: 0.06
Nodes (33): _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_auth_enabled(), is_valid_bff_token(), require_auth(), require_obs_admin() (+25 more)

### Community 30 - "WorkspaceInspector.tsx"
Cohesion: 0.06
Nodes (60): updateEventTitle(), ConversationTurn, AgentStreamCard(), AgentStreamCardProps, MessageCards(), BORDER_COLOR, PlanProgress(), PlanProgressProps (+52 more)

### Community 31 - "._run_agent_task"
Cohesion: 0.06
Nodes (11): on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _is_participant_turn(), _sanitize_error_text(), _select_dispatch_tier() (+3 more)

### Community 32 - "ws-client.js"
Cohesion: 0.06
Nodes (51): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+43 more)

### Community 33 - "archive_cold_tier.py"
Cohesion: 0.06
Nodes (21): NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), lookup_event(), clear_deep(), reschedule_or_dead() (+13 more)

### Community 34 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 35 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 36 - "EventHistory.tsx"
Cohesion: 0.08
Nodes (40): getReport(), getReports(), ReportFull, ReportMeta, SubjectType, DeferCountdownBar(), CompactCardStrip(), EventHistory() (+32 more)

### Community 37 - "src/models.py"
Cohesion: 0.05
Nodes (26): AppNode, ApprovalCommitResult, ChatRequest, ChatResponse, EventInput, EventMetrics, FlowMetricsResponse, FlowSnapshot (+18 more)

### Community 38 - "handlers_integration.py"
Cohesion: 0.05
Nodes (27): _get_jira_reporter(), handle_refresh_github_context(), _emit(), _is_darwin_reentrant_caller(), _is_positive_int(), jenkins_retrigger_cooldown_key(), _parse_poll_interval(), _resolve_maintainer_enum() (+19 more)

### Community 39 - "ref_lucide_react"
Cohesion: 0.07
Nodes (50): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), extractLessons(), getLessonById() (+42 more)

### Community 40 - "._process_with_llm"
Cohesion: 0.04
Nodes (9): _BatchContext, _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json() (+1 more)

### Community 41 - "DashboardWSAdapter"
Cohesion: 0.09
Nodes (10): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), _strip_expired_roles(), WSClientSession (+2 more)

### Community 43 - "VcsPlatformPort"
Cohesion: 0.05
Nodes (3): HeadhunterOperationError, VcsWorkItem, VcsPlatformPort

### Community 44 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 45 - "formatter.py"
Cohesion: 0.07
Nodes (27): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+19 more)

### Community 46 - "TaskTokenRedisAdapter"
Cohesion: 0.08
Nodes (11): _event_label_value(), K8sNonceSecretAdapter, _secret_name(), _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl() (+3 more)

### Community 47 - "archive_item.py"
Cohesion: 0.07
Nodes (12): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient(), ArchiveItemProcessor (+4 more)

### Community 48 - "ArchiveTenantFilter"
Cohesion: 0.05
Nodes (9): ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email(), tenant_sql_args(), EscalationRepository, EventArchiveRepository (+1 more)

### Community 51 - "archive_repo_memory.py"
Cohesion: 0.08
Nodes (11): keyset_rows(), OutageSwitch, InMemoryEventArchiveRepository, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key(), sanitize_archive_payload() (+3 more)

### Community 52 - "_run"
Cohesion: 0.09
Nodes (6): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 53 - "get_quota_registry"
Cohesion: 0.09
Nodes (21): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, get_quota_registry(), acquire_raw_genai() (+13 more)

### Community 54 - "UserContext"
Cohesion: 0.10
Nodes (22): can_approve_event(), get_user_from_slack(), resolve_approval_identity(), UserContext, extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields() (+14 more)

### Community 55 - "iam_schemas.py"
Cohesion: 0.09
Nodes (20): create_assistance_with_notify(), create_join_with_notify(), decide_join_request_use_case(), resolve_assistance_use_case(), get_iam_notifier(), create_assistance_request(), create_join_request(), decide_join_request() (+12 more)

### Community 56 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 57 - "get_service_journal"
Cohesion: 0.07
Nodes (4): get_all_journal(), get_service_journal(), get_report(), _match()

### Community 58 - "sanitize_untrusted_line"
Cohesion: 0.09
Nodes (19): _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block(), build_operational_briefing(), _build_related_block() (+11 more)

### Community 59 - "llm/__init__.py"
Cohesion: 0.06
Nodes (7): get_quota_tracker(), reset_quota_registry(), BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 60 - "EventChatPanel.tsx"
Cohesion: 0.10
Nodes (28): createChatEvent(), AppConfig, TokenUsageDict, TurnAttachment, AttachmentTray(), AttachmentTrayProps, formatBytes(), ChatInput() (+20 more)

### Community 61 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.07
Nodes (5): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 62 - "get_iam_cache"
Cohesion: 0.10
Nodes (16): resolve_principal(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), get_iam_cache(), get_iam_pool() (+8 more)

### Community 63 - "CortexGraph.tsx"
Cohesion: 0.10
Nodes (25): ActiveEvent, CognitiveTopologyResponse, rebuildMerge(), seedLastPulse(), CortexGraph(), CortexGraphProps, SIGMA_SETTINGS, SIGMA_STYLE (+17 more)

### Community 64 - "EphemeralProvisioner"
Cohesion: 0.07
Nodes (4): RegNonceSecretPort, DispatchMetrics, EphemeralProvisioner, SpawnFailed

### Community 65 - "AgentRegistry"
Cohesion: 0.11
Nodes (4): AgentConnection, AgentRegistry, dispatch_to_agent(), send_cancel()

### Community 66 - "nightwatcher_tools.py"
Cohesion: 0.10
Nodes (20): PulseContext, ShiftIncident, ShiftInvestigation, extract_full_links(), build_extend_tool(), build_report_tool(), build_summary_tool(), execute_tool() (+12 more)

### Community 67 - "ref_tanstack_react_query"
Cohesion: 0.11
Nodes (32): getEventPulses(), EventSource, TopologyEdge, TopologyNode, CortexInspectorRail(), CortexInspectorRailProps, InspectorRailTab, TABS (+24 more)

### Community 68 - "ArchiveDatabasePool"
Cohesion: 0.07
Nodes (8): ArchiveBreaker, in_bulk_read(), is_soft_failure(), is_saturated(), ArchiveDatabasePool, conn_kwargs(), init_conn(), WorkerStatusReporter

### Community 69 - "StreamGrid.tsx"
Cohesion: 0.11
Nodes (30): getFlowMetrics(), FlowMetrics, Dashboard(), FlowHealthWidget(), queueColor(), wipColor(), GridTile(), GridTileProps (+22 more)

### Community 70 - "ArchitectureGraph.tsx"
Cohesion: 0.08
Nodes (27): GraphResponse, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout(), ArchitectureGraphInner() (+19 more)

### Community 71 - "PrincipalContext"
Cohesion: 0.13
Nodes (9): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache (+1 more)

### Community 72 - "dispatch.py"
Cohesion: 0.11
Nodes (16): _build_prompt(), _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled() (+8 more)

### Community 73 - "lifespan.py"
Cohesion: 0.09
Nodes (14): collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop(), init_iam_lifespan() (+6 more)

### Community 74 - "CortexPage.tsx"
Cohesion: 0.12
Nodes (33): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getKnowledgeById(), getMemory(), TopologyCommunity, CortexPage(), EXEC_TYPES (+25 more)

### Community 75 - "ScheduleRepository"
Cohesion: 0.08
Nodes (4): ScheduleCreateRequest, ScheduledEvent, update_schedule(), ScheduleRepository

### Community 76 - "types.py"
Cohesion: 0.07
Nodes (15): _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), LLMPort, LLMStreamInterChunkTimeoutError, LLMStreamTimeoutError, LLMStreamTTFBTimeoutError, parse_timeout_env() (+7 more)

### Community 77 - "graphMerge.ts"
Cohesion: 0.11
Nodes (31): AGENTS, DOMAINS, eventColor(), getExecutiveNeurons(), getStructuralEdges(), HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS (+23 more)

### Community 78 - "KnowledgeGraphStore"
Cohesion: 0.14
Nodes (5): _acquire(), _acquire_public_slot(), KnowledgeGraphStore, _sanitize(), _with_timeout()

### Community 80 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 81 - "IAMError"
Cohesion: 0.12
Nodes (11): IAMError, IAMInternalError, IdpManagedError, raise_iam_http(), create_team(), delete_team(), list_teams(), _sget() (+3 more)

### Community 82 - "OperationTimeline.tsx"
Cohesion: 0.11
Nodes (25): getEvents(), ArchitectureEvent, ArgoCDOperation, ActivityStream(), ArchitectureGraph(), EVENT_LABELS, EventItem(), EventItemProps (+17 more)

### Community 83 - "quota_tracker.py"
Cohesion: 0.09
Nodes (5): _parse_ceiling_ratio(), QuotaPoolRegistry, _parse_priority_aging_sec(), QuotaTracker, _stale_reservation_ttl_s()

### Community 85 - "ClaudeAdapter"
Cohesion: 0.11
Nodes (3): estimate_content_tokens(), _walk(), ClaudeAdapter

### Community 87 - "NightwatcherObserver"
Cohesion: 0.12
Nodes (4): ShiftReport, _env_float(), _env_int(), NightwatcherObserver

### Community 88 - "active_repo_or_503"
Cohesion: 0.12
Nodes (10): list_my_pending_requests(), patch_my_preferences(), post_onboarding(), _require_ready_user(), OnboardingSubmitRequest, active_repo_or_503(), serialize_record(), _serialize_val() (+2 more)

### Community 90 - "vcs_approval.py"
Cohesion: 0.13
Nodes (13): get_gitlab_auth(), normalize_gitlab_host(), ApprovalDriftResult, _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha(), _gitlab_ctx_matches_mr_url(), is_stale_verification_gitlab_mirror() (+5 more)

### Community 91 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 92 - "cli-setup.js"
Cohesion: 0.12
Nodes (24): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+16 more)

### Community 95 - "observers/kargo.py"
Cohesion: 0.14
Nodes (7): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s()

### Community 99 - "fileAttachments.ts"
Cohesion: 0.12
Nodes (23): useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT, CRED_EXTS, encoder (+15 more)

### Community 100 - ".start_event_loop"
Cohesion: 0.12
Nodes (5): get_infra_notify(), set_flow_collector(), _QueueEntry, StateWatcher, _Subscription

### Community 103 - "GitHubAppAuth"
Cohesion: 0.12
Nodes (3): _find_pem_file(), get_github_auth(), GitHubAppAuth

### Community 105 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 107 - "_sanitize_analysis_text"
Cohesion: 0.10
Nodes (9): _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail(), _strip_newlines(), _validate_analysis() (+1 more)

### Community 109 - "list_missions"
Cohesion: 0.14
Nodes (9): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+1 more)

### Community 110 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 111 - "archive_raw_sha1.py"
Cohesion: 0.16
Nodes (8): canonical_digest(), stored_copy_matches(), ArchiveUnavailableError, _accepts_param(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1(), warm_copy_confirmed()

### Community 113 - "claude-guard.js"
Cohesion: 0.15
Nodes (16): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+8 more)

### Community 114 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 115 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 117 - "ArchitectureEvent"
Cohesion: 0.13
Nodes (3): ArchitectureEvent, list_events(), MetricsRepository

### Community 118 - "build_upsert_args"
Cohesion: 0.23
Nodes (11): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+3 more)

### Community 121 - "iam_bindings.py"
Cohesion: 0.15
Nodes (7): invalidate_binding_cache(), create_binding(), delete_binding(), _invalidate_bindings(), list_bindings(), update_binding(), BindingUpdateRequest

### Community 122 - "list_schedules"
Cohesion: 0.11
Nodes (4): delete_schedule(), get_schedule(), list_schedules(), toggle_schedule()

### Community 123 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 125 - "RedisClient"
Cohesion: 0.15
Nodes (3): sanitize_redis_port(), get_redis(), RedisClient

### Community 127 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (15): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+7 more)

### Community 128 - "_reconcile"
Cohesion: 0.18
Nodes (9): _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main(), _parse_frontmatter() (+1 more)

### Community 129 - "graph_recall.py"
Cohesion: 0.18
Nodes (7): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups()

### Community 132 - "slack_iam_blocks.py"
Cohesion: 0.24
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 135 - "create_adapter"
Cohesion: 0.17
Nodes (5): generate_event_title(), get_adapter(), _get_semaphore(), create_adapter(), sanitize_title()

### Community 137 - "build"
Cohesion: 0.18
Nodes (8): run_loop(), touch_health(), build(), _loop(), main(), _parse_interval(), touch_health(), redis_selftest()

### Community 138 - "upsert_team_member"
Cohesion: 0.13
Nodes (5): list_inbox(), _check_team_scope(), delete_team_member(), list_team_members(), upsert_team_member()

### Community 140 - "PgEventArchiveRepository"
Cohesion: 0.14
Nodes (3): ArchiveCorruptError, decode_event_doc(), PgEventArchiveRepository

### Community 141 - "ZsetKeysetCursor"
Cohesion: 0.17
Nodes (3): ZsetKeysetCursor, _missing(), trim_index()

### Community 143 - "graph/types.ts"
Cohesion: 0.20
Nodes (12): bfsCollect(), tarjanSCC(), CommunityHull, CurvedEdgeAssignment, CurvedEdgeDirection, DagLayoutOptions, DagLayoutResult, FermatLayoutMode (+4 more)

### Community 144 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 146 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 151 - "attachment_limits.py"
Cohesion: 0.29
Nodes (9): AttachmentValidationError, _data_url(), enforce_event_attachment_budget(), _kind(), sanitize_attachment_filename(), sanitize_declared_mime(), _size(), strip_bidi_and_control() (+1 more)

### Community 153 - "NeuronInfoPanel.tsx"
Cohesion: 0.21
Nodes (11): asNumber(), asString(), asStringArray(), Badge(), colorForType(), describeNeuron(), FALLBACK_COLORS, Hdr() (+3 more)

### Community 154 - "resolve_ca_bundle"
Cohesion: 0.16
Nodes (4): get_installation_manager(), resolve_ca_bundle(), _usable_ca_file(), _resolve_github_head()

### Community 157 - "nightwatcher_prompt.py"
Cohesion: 0.16
Nodes (6): StagedEscalation, build_manifest_table(), build_report_iteration_prompt(), build_summary_prompt(), build_system_prompt(), extract_event_links()

### Community 158 - "_report_filters"
Cohesion: 0.19
Nodes (6): list_reports(), _report_filters(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa()

### Community 159 - "generate_map.py"
Cohesion: 0.19
Nodes (5): _enumerate_gates(), _GateInfo, _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 160 - "handlers_planning.py"
Cohesion: 0.24
Nodes (6): _auto_complete_step(), _canonical_role(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 161 - "tenant_tail.py"
Cohesion: 0.24
Nodes (7): can_cross_event_mutate(), _check_cross_event(), _clean_part(), event_session_tenant_kwargs(), _event_source(), format_tenant_overlay(), _same_private_owner()

### Community 162 - "build_gate_context"
Cohesion: 0.17
Nodes (5): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 163 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 164 - "IncidentAdapterPort"
Cohesion: 0.15
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 166 - "cortex-pulse-handler.ts"
Cohesion: 0.19
Nodes (9): DEFAULT_TYPE_BUDGET, KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron(), randomKnowledgeRingPosition() (+1 more)

### Community 171 - "archive_sweep_fetch.py"
Cohesion: 0.24
Nodes (4): cheap_candidates(), fetch_docs(), _get_many(), safe_doc_version()

### Community 172 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 175 - "adf_to_markdown"
Cohesion: 0.40
Nodes (8): _adf_to_text(), adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 181 - "approval_ops.py"
Cohesion: 0.22
Nodes (3): ApprovalOption, sweep_dangling_approvals(), synthesize_default_options()

### Community 189 - "record_token_usage"
Cohesion: 0.25
Nodes (4): record_token_usage(), _append_user_turn(), _finalize_analysis_handover(), get_phase_tools()

### Community 190 - "MessageStatus"
Cohesion: 0.28
Nodes (3): HealthStatus, MessageStatus, NodeType

### Community 200 - "list_failed_stages"
Cohesion: 0.25
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 204 - "can_append_message"
Cohesion: 0.29
Nodes (4): can_append_message(), can_override_domain(), can_rename_event(), _normalize_email()

### Community 210 - "subreaper.py"
Cohesion: 0.47
Nodes (3): handler(), main(), setup_subreaper()

### Community 225 - "starterChips.ts"
Cohesion: 0.40
Nodes (3): STARTER_CHIPS, StarterChip, WorkspaceStarterChipsProps

## Knowledge Gaps
- **123 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `typing`, `auth.py`, `queue.py`, `ConversationTurn`, `dashboard_ws.py`, `create_adapter`, `build`, `brain.py`, `Brain`, `slack.py`, `main.py`, `prompt_sanitize.py`, `agent_ws_handler.py`, `._validate_gitlab_ids`, `attachment_limits.py`, `EventStatus`, `dependencies.py`, `is_iam_enabled`, `_report_filters`, `nightwatcher_prompt.py`, `archive_cold_tier.py`, `src/models.py`, `DashboardWSAdapter`, `archive_item.py`, `get_quota_registry`, `UserContext`, `MemoryRelief`, `approval_ops.py`, `get_service_journal`, `sanitize_untrusted_line`, `MessageStatus`, `list_shifts`, `ArchiveReportWriter`, `nightwatcher_tools.py`, `ConversationMessage`, `ScheduleRepository`, `update_notebook_note`, `.get_service`, `NightwatcherObserver`, `BrainSkillLoader`, `LiveAPIAdapter`, `rename_observation`, `observers/kargo.py`, `ArchiveBackfillSweeper`, `._restage_pending_signal`, `submit_feedback`, `._downsample_snapshots`, `PulseBatch`, `list_missions`, `ArchitectureEvent`, `HeadhunterJira`, `list_schedules`?**
  _High betweenness centrality (0.157) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `iam/models.py` be split into smaller, more focused modules?**
  _Cohesion score 0.02403950510093336 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `typing`, `ConversationTurn`, `dashboard_ws.py`, `brain.py`, `AgentSessionStore`, `BrainLifecyclePort`, `slack.py`, `main.py`, `attachment_limits.py`, `EventStatus`, `dependencies.py`, `._run_agent_task`, `IdleTimeoutManager`, `handlers_integration.py`, `._process_with_llm`, `DashboardWSAdapter`, `._emit_executive_pulse`, `FlowCollector`, `ReconcileScheduler`, `._cleanup_stale_events`, `._extract_context_flags`, `._resolve_llm_params`, `get_service_journal`, `sanitize_untrusted_line`, `MessageStatus`, `PrincipalContext`, `._detect_repetition_collapse`, `._escalation_blocked`, `BrainSkillLoader`, `.start_event_loop`, `.enforce_domain_override`, `._format_merge_evidence`, `._extract_jira_context`, `ReflexSearcher`, `PulseBatch`, `.broadcast`, `._github_pr_differs`, `JarvisPeerPort`?**
  _High betweenness centrality (0.069) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.00943009430094301 - nodes in this community are weakly interconnected._
- **Why does `GitLabPlatform` connect `GitLabPlatform` to `typing`, `.create_platform_event`, `.resolve_project_id`, `ConversationTurn`, `.queue_item`, `.extract_gitlab_state_key`, `Headhunter`, `BoolOutcome`, `_get_static_maintainer_emails`, `._get`, `start_headhunter_task`, `._enc_project_id`, `.poll_work_items`, `_valid_positive_int`?**
  _High betweenness centrality (0.041) - this node is a cross-community bridge._