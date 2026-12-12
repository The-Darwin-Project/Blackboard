# Graph Report - Blackboard  (2026-12-12)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7264 nodes · 19508 edges · 215 communities (122 shown, 93 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1567 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `8fc2eb02`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- typing
- Brain
- PrincipalContext
- queue.py
- main.py
- iam/models.py
- IAMError
- EventDocument
- GitHubPlatform
- GitLabPlatform
- client.ts
- IAMDatabasePool
- useQueue.ts
- iam.ts
- brain.py
- Headhunter
- ConversationTurn
- EventRepository
- DashboardWSAdapter
- tool_gates.py
- src/models.py
- credentials.js
- gemini_client.py
- headhunter.py
- App.tsx
- ref_react
- WorkspaceInspector.tsx
- EventSidebar.tsx
- infer_tenant_stamp
- EventEvidence
- ._process_with_llm
- colors.ts
- slack_onboarding.py
- BrainSkillLoader
- AssistanceRequestRecord
- jenkins-mcp.js
- TurnBubble.tsx
- lifespan
- ReconcileScheduler
- _run
- ObservationRepository
- llm/__init__.py
- Archivist
- handlers_integration.py
- formatter.py
- OpsStateContext.tsx
- _BrainToolContext
- nightwatcher_tools.py
- cli-executor.js
- record_token_usage
- KargoObserver
- KnowledgeGraphStore
- headhunter_github.py
- storage-recycler.js
- types.py
- useCortexData.ts
- ws-client.js
- ArchitectureGraph.tsx
- dispatch.py
- ChatInput.tsx
- TokenMeter
- AgentRegistry
- slack_iam_blocks.py
- useTimeKeeper.ts
- cache.py
- NightwatcherObserver
- slack.py
- CortexGraph.tsx
- EventDrillDown.tsx
- LiveAPIAdapter
- fileAttachments.ts
- KubernetesSpawnHealthAdapter
- EphemeralProvisioner
- QuotaTracker
- TopologyRepository
- server.js
- PulseBatch
- VectorStore
- vcs_approval.py
- observations_mgmt.py
- _resolve_phase
- llm_error_classifier.py
- ._handle_legacy_turn
- JenkinsAdapter
- JenkinsObserver
- ArgoCDObserver
- SlackAccessGate
- reconcile.py
- approval_blocks.py
- TokenUtilizationPage.tsx
- ._poll_issues
- OperationTimeline.tsx
- StateWatcher
- handlers_lookup.py
- AsyncGitHubClient
- slack_approvals.py
- GitHubAppAuth
- WorkspaceTaskItem.tsx
- claude-guard.js
- ReflexSearcher
- start_headhunter_task
- cli-setup.js
- HeadhunterCircuitBreaker
- catalog-skills.js
- agent_websocket_handler
- JiraIncidentAdapter
- JarvisPeerPort
- .poll_and_process
- FloatingWindow.tsx
- OIDCKeyAdapter
- maintainers.py
- compress_contents
- _sanitize_analysis_text
- ._register_handlers
- MultiInstallationManager
- InsightsPage.tsx
- cortex/types.ts
- generate_map.py
- JenkinsPlatformPort
- Aligner
- .start_event_loop
- ScheduleCreateRequest
- gitlab_token.py
- slack_stash.py
- ._connect
- HeadhunterJira
- ._process_candidates
- ScheduleRepository
- create_schedule
- ._poll_and_stage
- ._tool_send_event_message
- FilterRule
- .scroll
- ._extract_context_flags
- handlers_planning.py
- evaluate_gates
- build_onboarding_cta_blocks
- IdleTimeoutManager
- NeuronInfoPanel.tsx
- nightwatcher_prompt.py
- spawn_health.py
- usage-tracker.js
- RedisClient
- cortex-constants.ts
- SecurityError
- generate_event_title
- has_unevaluated_close_blocker
- knowledge_graph_api.py
- CortexDevPage.tsx
- resolve_ca_bundle
- .has_reeval_signal
- _get_canonical_or_alias
- BrainLifecyclePort
- ._create_system_review_event
- ._triage_and_build_evidence
- iam/reconciler.py
- get_service_journal
- adf_to_markdown
- ._cleanup_stale_events
- ._detect_repetition_collapse
- extract_jira_context
- update_notebook_note
- state.js
- build_gate_context
- OIDCKeyPrewarmMiddleware
- dex_proxy
- refine_instructions
- get_intermediate_tools
- findDuplicateJsonKeys.ts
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
1. `BlackboardState` - 351 edges
2. `Brain` - 174 edges
3. `ConversationTurn` - 157 edges
4. `PrincipalContext` - 147 edges
5. `EventDocument` - 110 edges
6. `ToolContext` - 103 edges
7. `GitHubPlatform` - 102 edges
8. `GateContext` - 100 edges
9. `EventRepository` - 98 edges
10. `Headhunter` - 89 edges

## Surprising Connections (you probably didn't know these)
- `get_graph_data()` --uses--> `GraphResponse`  [INFERRED]
  src/routes/topology.py → src/models.py
- `TopologyRepository` --uses--> `GraphResponse`  [INFERRED]
  src/state/ports.py → src/models.py
- `DashboardWSAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/dashboard_ws.py → src/state/blackboard.py
- `LiveAPIAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/live_api_adapter.py → src/state/blackboard.py
- `Brain` --uses--> `BlackboardState`  [INFERRED]
  src/agents/brain.py → src/state/blackboard.py

## Import Cycles
- None detected.

## Communities (215 total, 93 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (15): _filter_journal_entries_for_caller(), EventInput, GraphNode, GraphResponse, TicketNode, delete_notebook_note(), get_shift_detail(), list_shifts() (+7 more)

### Community 1 - "typing"
Cohesion: 0.02
Nodes (54): _annotation_replace(), _strip_pipeline_annotations(), _sanitize_lesson_text(), _get_static_maintainer_emails(), _clamp_confidence(), _env_flag(), _parse_job_metadata(), _strip_newlines() (+46 more)

### Community 2 - "Brain"
Cohesion: 0.02
Nodes (10): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _sanitize_error_text(), get_registry_and_bridge() (+2 more)

### Community 3 - "PrincipalContext"
Cohesion: 0.03
Nodes (60): require_authenticated_if_enabled(), get_blackboard(), get_pulse_tracker(), extract_requested_scope(), _is_external_d8_request(), require_tenant_read(), PrincipalContext, list_agents() (+52 more)

### Community 4 - "queue.py"
Cohesion: 0.03
Nodes (86): get_archivist(), get_brain(), get_event_document(), report_tampering(), _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items(), apply_lessons() (+78 more)

### Community 5 - "main.py"
Cohesion: 0.03
Nodes (69): _expired_principal(), _strip_expired_roles(), can_append_message(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header() (+61 more)

### Community 6 - "iam/models.py"
Cohesion: 0.03
Nodes (24): on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), InMemoryIAMRepository, MemoryIAMStore, now_utc() (+16 more)

### Community 7 - "IAMError"
Cohesion: 0.04
Nodes (54): require_iam_enabled(), invalidate_binding_cache(), collect_extra_lookup_groups(), IAMError, IAMInternalError, get_iam_cache(), get_iam_notifier(), create_binding() (+46 more)

### Community 8 - "EventDocument"
Cohesion: 0.03
Nodes (40): _close_unanswered_fc(), _apply_sibling_signature(), build_function_response(), build_single_function_response(), extract_model_parts(), format_evidence_decay_reference(), _get_part_sig(), _is_empty_carrier_dict() (+32 more)

### Community 9 - "GitHubPlatform"
Cohesion: 0.03
Nodes (3): GitHubPlatform, _one(), BoolOutcome

### Community 10 - "GitLabPlatform"
Cohesion: 0.04
Nodes (6): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 11 - "client.ts"
Cohesion: 0.03
Nodes (97): ApiError, deleteNote(), ExtractedCorrection, ExtractedLesson, ExtractionResult, getCurrentShift(), getNotebook(), getService() (+89 more)

### Community 12 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (46): _health_supervisor_loop(), IAMNotFoundError, IAMDatabasePool, _init_conn(), validate_membership_change(), append_audit_log(), count_pending_inbox(), list_audit_log() (+38 more)

### Community 13 - "useQueue.ts"
Cohesion: 0.05
Nodes (81): getActiveEvents(), getAlignerPending(), getEventDocument(), getEventObservations(), getEvents(), getFlowMetrics(), getGlobalObservations(), getGraphData() (+73 more)

### Community 14 - "iam.ts"
Cohesion: 0.08
Nodes (80): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+72 more)

### Community 15 - "brain.py"
Cohesion: 0.04
Nodes (43): _batch_is_terminal_for_flush(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _collect_turn_overlay_part() (+35 more)

### Community 16 - "Headhunter"
Cohesion: 0.04
Nodes (13): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+5 more)

### Community 17 - "ConversationTurn"
Cohesion: 0.07
Nodes (40): emit_tool_result(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent() (+32 more)

### Community 19 - "DashboardWSAdapter"
Cohesion: 0.06
Nodes (24): _cache_gen(), DashboardWSAdapter, _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), WSClientSession, get_cached_bindings(), TurnAttachment (+16 more)

### Community 20 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 21 - "src/models.py"
Cohesion: 0.05
Nodes (32): handle_request_user_approval(), resolve_approval_identity(), AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ChatRequest, ChatResponse (+24 more)

### Community 22 - "credentials.js"
Cohesion: 0.06
Nodes (71): is429Error(), registerMCPsAndHooks(), removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), swapActiveRules(), writeAgyMcpServer(), writeClaudeMcpServer() (+63 more)

### Community 23 - "gemini_client.py"
Cohesion: 0.06
Nodes (24): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+16 more)

### Community 24 - "headhunter.py"
Cohesion: 0.04
Nodes (7): HeadhunterOperationError, PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot, VcsWorkItem, VcsPlatformPort, _validate_plan_yaml()

### Community 25 - "App.tsx"
Cohesion: 0.05
Nodes (50): getConfig(), getWSAuthFailureCallback(), Incident, setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AppConfig (+42 more)

### Community 26 - "ref_react"
Cohesion: 0.07
Nodes (59): applyLessons(), approveEvent(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), extractLessons() (+51 more)

### Community 27 - "WorkspaceInspector.tsx"
Cohesion: 0.06
Nodes (56): submitApprovalDecision(), ApprovalOption, CiContext, ConversationTurn, DecisionPayload, EventEvidence, TokenUsageDict, ApprovalDecisionCard() (+48 more)

### Community 28 - "EventSidebar.tsx"
Cohesion: 0.07
Nodes (59): getClosedEvents(), HeadhunterTodo, CiContextCard(), ConsoleTailBlock(), FailedJobRow(), CollapsibleSection(), CollapsibleSectionProps, ContextMenuItem (+51 more)

### Community 29 - "infer_tenant_stamp"
Cohesion: 0.06
Nodes (21): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), _same_private_owner(), _can_access(), can_mutate_tenant_item() (+13 more)

### Community 30 - "EventEvidence"
Cohesion: 0.07
Nodes (9): spawn_event_namer_task(), SlackChannel, handle_approve(), handle_approve_sha(), handle_reject(), resolve_slack_intake_stamp(), EventEvidence, DecisionRequest (+1 more)

### Community 31 - "._process_with_llm"
Cohesion: 0.04
Nodes (9): _BatchContext, _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json() (+1 more)

### Community 32 - "colors.ts"
Cohesion: 0.07
Nodes (39): getReport(), getReports(), ReportFull, ReportMeta, SubjectType, CompactCardStrip(), EventHistory(), TimeRange (+31 more)

### Community 33 - "slack_onboarding.py"
Cohesion: 0.08
Nodes (22): parse_onboarding_view_state(), register_onboarding_handlers(), _handle_open(), _handle_view(), _resolve_and_submit(), verify_onboarding_token(), classify_onboarding(), DuplicatePendingRequestError (+14 more)

### Community 34 - "BrainSkillLoader"
Cohesion: 0.04
Nodes (4): BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort, BroadcastPort

### Community 35 - "AssistanceRequestRecord"
Cohesion: 0.07
Nodes (14): register_iam_action_handlers(), _handle_action(), MemoryOnboardingMixin, AdminGuardrailError, DecisionOutcome, IamNotifierPort, AssistanceRequestRecord, JoinRequestRecord (+6 more)

### Community 36 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 37 - "TurnBubble.tsx"
Cohesion: 0.08
Nodes (44): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), submitFeedback(), ApprovalResolution, ApprovalResolvedSummary(), Props (+36 more)

### Community 38 - "lifespan"
Cohesion: 0.04
Nodes (18): Architect, AgentClient, Developer, set_incident_options(), SysAdmin, set_agents(), set_archivist(), set_argocd_observer() (+10 more)

### Community 39 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 40 - "_run"
Cohesion: 0.08
Nodes (6): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 41 - "ObservationRepository"
Cohesion: 0.04
Nodes (4): CortexRepository, EscalationRepository, MetricsRepository, ObservationRepository

### Community 42 - "llm/__init__.py"
Cohesion: 0.06
Nodes (10): estimate_content_tokens(), _walk(), ClaudeAdapter, create_adapter(), get_quota_tracker(), Reservation, FunctionCall, LLMChunk (+2 more)

### Community 44 - "handlers_integration.py"
Cohesion: 0.07
Nodes (24): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+16 more)

### Community 45 - "formatter.py"
Cohesion: 0.06
Nodes (22): build_access_denied_home_view(), build_event_report_md(), build_home_tab_view(), _context_line(), create_feedback_block(), extract_tables(), _replace(), _format_attachments_summary() (+14 more)

### Community 46 - "OpsStateContext.tsx"
Cohesion: 0.08
Nodes (43): getAgents(), notifyOnboardingRequired(), AgentRegistryEntry, ApprovalErrorKind, KargoStageStatus, AgentRegistryPanel(), formatConnectedSince(), Dashboard() (+35 more)

### Community 48 - "nightwatcher_tools.py"
Cohesion: 0.08
Nodes (23): PulseContext, ShiftIncident, ShiftInvestigation, extract_full_links(), build_extend_tool(), build_report_tool(), build_summary_tool(), execute_tool() (+15 more)

### Community 49 - "cli-executor.js"
Cohesion: 0.08
Nodes (41): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog(), createLineUsageEmitter() (+33 more)

### Community 50 - "record_token_usage"
Cohesion: 0.08
Nodes (21): Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, record_token_usage(), get_quota_registry(), acquire_raw_genai() (+13 more)

### Community 51 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 52 - "KnowledgeGraphStore"
Cohesion: 0.09
Nodes (9): _format_graph_context(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire(), KnowledgeGraphStore, _sanitize() (+1 more)

### Community 53 - "headhunter_github.py"
Cohesion: 0.06
Nodes (12): _bot_login(), _csv_env(), _get_static_maintainer_emails(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts() (+4 more)

### Community 54 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 55 - "types.py"
Cohesion: 0.06
Nodes (17): _consecutive_tpm_defers(), get_registry_and_bridge(), _max_tpm_reserve_defers(), _resolve_escalation_scope(), _stale_reservation_ttl_s(), derive_llm_priority(), _get_timeout_env_warned(), _get_timeout_order_warned() (+9 more)

### Community 56 - "useCortexData.ts"
Cohesion: 0.11
Nodes (36): dismissProposals(), EnhancementProposal, getCognitiveGraph(), getCortexActivity(), getHandoffReports(), getKGServiceDetail(), getKGServices(), getKnowledgeById() (+28 more)

### Community 57 - "ws-client.js"
Cohesion: 0.09
Nodes (29): buildRegisterPayload(), clearIdleTimer(), {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument }, { executeCLIStreaming, prepareResultsDir, is429Error }, { filterSkillsByRole, filterSkillsByMode, swapActiveRules, restoreAllSkills }, fs, handleCancel() (+21 more)

### Community 58 - "ArchitectureGraph.tsx"
Cohesion: 0.09
Nodes (27): HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout(), ArchitectureGraph(), ArchitectureGraphInner() (+19 more)

### Community 59 - "dispatch.py"
Cohesion: 0.10
Nodes (16): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled(), parse_tpm_limit() (+8 more)

### Community 60 - "ChatInput.tsx"
Cohesion: 0.12
Nodes (27): createChatEvent(), TurnAttachment, AttachmentTray(), AttachmentTrayProps, formatBytes(), ChatInput(), ChatInputProps, Draft (+19 more)

### Community 61 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 62 - "AgentRegistry"
Cohesion: 0.09
Nodes (7): AgentConnection, AgentRegistry, _build_prompt(), consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent(), send_cancel()

### Community 63 - "slack_iam_blocks.py"
Cohesion: 0.13
Nodes (9): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note() (+1 more)

### Community 64 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 65 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 66 - "NightwatcherObserver"
Cohesion: 0.10
Nodes (6): ShiftReport, _append_user_turn(), _env_float(), _env_int(), NightwatcherObserver, _finalize_analysis_handover()

### Community 67 - "slack.py"
Cohesion: 0.08
Nodes (11): get_user_from_slack(), build_onboarding_home_tab_view(), _PlanDecision, handle_app_home_opened(), _refresh_home(), can_slack_user_mutate_event(), filter_slack_events_for_user(), resolve_slack_principal() (+3 more)

### Community 68 - "CortexGraph.tsx"
Cohesion: 0.11
Nodes (24): eventColor(), getExecutiveNeurons(), getStructuralEdges(), DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes (+16 more)

### Community 69 - "EventDrillDown.tsx"
Cohesion: 0.11
Nodes (24): getEventPulses(), BrainCore(), CortexDevPage(), CortexHeartbeat(), CortexHeartbeatProps, ensureKeyframes(), CortexLiveFeed(), CortexLiveFeedProps (+16 more)

### Community 71 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 72 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.09
Nodes (3): KubernetesSpawnHealthAdapter, SpawnHealthPort, SpawnPollResult

### Community 73 - "EphemeralProvisioner"
Cohesion: 0.09
Nodes (3): DispatchMetrics, EphemeralProvisioner, SpawnFailed

### Community 74 - "QuotaTracker"
Cohesion: 0.09
Nodes (6): _parse_ceiling_ratio(), QuotaPoolRegistry, _parse_priority_aging_sec(), QuotaExhaustedError, QuotaTracker, RequestExceedsBurstError

### Community 75 - "TopologyRepository"
Cohesion: 0.08
Nodes (4): Service, Snapshot, TopologySnapshot, TopologyRepository

### Community 76 - "server.js"
Cohesion: 0.08
Nodes (21): hasRegistryCredentials(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), fetchEventDocument(), fs (+13 more)

### Community 77 - "PulseBatch"
Cohesion: 0.09
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 79 - "vcs_approval.py"
Cohesion: 0.12
Nodes (13): get_gitlab_auth(), normalize_gitlab_host(), ApprovalDriftResult, check_approval_sha_drift(), _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha(), is_stale_verification_gitlab_mirror() (+5 more)

### Community 80 - "observations_mgmt.py"
Cohesion: 0.10
Nodes (10): get_report_client(), render_pdf(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report(), rename_observation() (+2 more)

### Community 81 - "_resolve_phase"
Cohesion: 0.09
Nodes (12): _is_close_phase_fc(), _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), can_transition_to_close(), can_cross_event_mutate(), _check_cross_event() (+4 more)

### Community 82 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 88 - "reconcile.py"
Cohesion: 0.15
Nodes (10): sanitize_redis_port(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main() (+2 more)

### Community 89 - "approval_blocks.py"
Cohesion: 0.19
Nodes (14): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+6 more)

### Community 90 - "TokenUtilizationPage.tsx"
Cohesion: 0.19
Nodes (18): getFlowHistory(), getLlmTelemetry(), FlowSnapshot, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES, SparkCard(), SparkCardProps (+10 more)

### Community 91 - "._poll_issues"
Cohesion: 0.09
Nodes (3): _poll_one(), _poll_one(), get_installation_manager()

### Community 92 - "OperationTimeline.tsx"
Cohesion: 0.13
Nodes (21): ArchitectureEvent, ArgoCDOperation, EVENT_LABELS, EventItem(), EventItemProps, healthTone(), lastOperationSummary(), NodeInspector() (+13 more)

### Community 93 - "StateWatcher"
Cohesion: 0.11
Nodes (3): _QueueEntry, StateWatcher, _Subscription

### Community 94 - "handlers_lookup.py"
Cohesion: 0.10
Nodes (5): _safe_int(), _safe_seconds(), IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 95 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 96 - "slack_approvals.py"
Cohesion: 0.22
Nodes (11): extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error(), split_approval_value(), _process_decision() (+3 more)

### Community 98 - "WorkspaceTaskItem.tsx"
Cohesion: 0.18
Nodes (16): ActiveEvent, DeferCountdownBar(), STATUS_COLORS, TICKET_COLORS, TicketNodeComponent(), TicketNodeData, relativeAge(), WorkspaceTaskItem() (+8 more)

### Community 99 - "claude-guard.js"
Cohesion: 0.15
Nodes (15): classifyInChild(), claudeMergeGuard(), { execFile, spawn }, gitHead(), GUARD_SCRIPT, { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard, path (+7 more)

### Community 102 - "cli-setup.js"
Cohesion: 0.13
Nodes (17): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+9 more)

### Community 104 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 105 - "agent_websocket_handler"
Cohesion: 0.12
Nodes (4): agent_websocket_handler(), _heartbeat(), agent_ws_endpoint(), websocket_endpoint()

### Community 106 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 110 - "FloatingWindow.tsx"
Cohesion: 0.20
Nodes (14): AgentStreamCard(), AgentStreamCardProps, MessageCards(), DEFAULT_POS, DEFAULT_SIZE, EMPTY_MESSAGES, FloatingWindow(), FloatingWindowProps (+6 more)

### Community 112 - "maintainers.py"
Cohesion: 0.20
Nodes (7): _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 113 - "compress_contents"
Cohesion: 0.16
Nodes (8): compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), format_prune_notice(), _is_event_state_msg(), _part_char_size(), prune_notice_count()

### Community 114 - "_sanitize_analysis_text"
Cohesion: 0.13
Nodes (6): _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail(), _validate_analysis()

### Community 115 - "._register_handlers"
Cohesion: 0.19
Nodes (7): admit_slack_user(), _safe_stash(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), on_dm_message()

### Community 117 - "InsightsPage.tsx"
Cohesion: 0.24
Nodes (13): bulkDeleteObservations(), deleteObservation(), exportObservations(), generateObservationsReport(), renameObservation(), ObservationSeries, InsightsPage(), ObservationCard() (+5 more)

### Community 118 - "cortex/types.ts"
Cohesion: 0.17
Nodes (14): EventSource, KGServiceEntity, CortexGraphProps, GraphLoaderProps, PulseTimelineProps, CognitiveGraphResponse, CortexHeartbeatMessage, FrictionIndicator (+6 more)

### Community 119 - "generate_map.py"
Cohesion: 0.19
Nodes (6): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 120 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 123 - ".start_event_loop"
Cohesion: 0.13
Nodes (3): get_token_meter(), llm_stats(), receive_telemetry()

### Community 126 - "slack_stash.py"
Cohesion: 0.23
Nodes (5): claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt()

### Community 129 - "._process_candidates"
Cohesion: 0.15
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 136 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 137 - "handlers_planning.py"
Cohesion: 0.24
Nodes (6): _auto_complete_step(), _canonical_role(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 138 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 139 - "build_onboarding_cta_blocks"
Cohesion: 0.29
Nodes (5): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 141 - "NeuronInfoPanel.tsx"
Cohesion: 0.24
Nodes (12): KGServiceDetail, asNumber(), asString(), asStringArray(), Badge(), describeNeuron(), Hdr(), NeuronInfoPanel() (+4 more)

### Community 145 - "nightwatcher_prompt.py"
Cohesion: 0.20
Nodes (5): build_manifest_table(), build_report_iteration_prompt(), build_summary_prompt(), build_system_prompt(), extract_event_links()

### Community 147 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 149 - "cortex-constants.ts"
Cohesion: 0.18
Nodes (10): AGENTS, DOMAINS, HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS, PHASE_TOOL_PRIORITY, PHASES, StructuralEdge (+2 more)

### Community 150 - "SecurityError"
Cohesion: 0.24
Nodes (4): _check_security(), safe_execution(), wrapper(), SecurityError

### Community 151 - "generate_event_title"
Cohesion: 0.22
Nodes (3): generate_event_title(), get_adapter(), _get_semaphore()

### Community 154 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 155 - "knowledge_graph_api.py"
Cohesion: 0.31
Nodes (4): get_kg_store(), get_service_detail(), get_stats(), list_services()

### Community 156 - "CortexDevPage.tsx"
Cohesion: 0.36
Nodes (8): devQueryClient, MOCK_CORTEX_STATUS, MOCK_EVENT_ID, MOCK_NEURONS, MOCK_PULSE_BATCHES, MOCK_SHADOW, MOCK_THINKING, MOCK_WHISPERS

### Community 166 - "get_service_journal"
Cohesion: 0.32
Nodes (3): _filter_journal_entries(), get_all_journal(), get_service_journal()

### Community 167 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 174 - "state.js"
Cohesion: 0.33
Nodes (4): { AGENT_ROLE }, _blackboardTurns, _inboundMessages, _teammateMessages

### Community 182 - "build_gate_context"
Cohesion: 0.33
Nodes (3): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len()

## Knowledge Gaps
- **93 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `HeadhunterJira`, `typing`, `Brain`, `PrincipalContext`, `queue.py`, `main.py`, `create_schedule`, `ScheduleRepository`, `EventDocument`, `brain.py`, `ConversationTurn`, `EventRepository`, `DashboardWSAdapter`, `src/models.py`, `generate_event_title`, `headhunter.py`, `infer_tenant_stamp`, `EventEvidence`, `BrainSkillLoader`, `lifespan`, `get_service_journal`, `ObservationRepository`, `update_notebook_note`, `nightwatcher_tools.py`, `record_token_usage`, `KargoObserver`, `headhunter_github.py`, `NightwatcherObserver`, `slack.py`, `LiveAPIAdapter`, `TopologyRepository`, `observations_mgmt.py`, `_resolve_phase`, `handlers_lookup.py`?**
  _High betweenness centrality (0.113) - this node is a cross-community bridge._
- **Are the 95 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 95 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.007247982275676531 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `typing`, `PrincipalContext`, `main.py`, `EventDocument`, `._extract_context_flags`, `IdleTimeoutManager`, `brain.py`, `ConversationTurn`, `DashboardWSAdapter`, `src/models.py`, `._resolve_llm_params`, `infer_tenant_stamp`, `EventEvidence`, `._process_with_llm`, `slack_onboarding.py`, `BrainSkillLoader`, `lifespan`, `ReconcileScheduler`, `._cleanup_stale_events`, `._detect_repetition_collapse`, `extract_jira_context`, `._sweep_waiting_approval_zombies`, `.set_headhunter_close_signal`, `slack.py`, `PulseBatch`, `StateWatcher`, `ReflexSearcher`, `JarvisPeerPort`, `maintainers.py`, `.start_event_loop`?**
  _High betweenness centrality (0.063) - this node is a cross-community bridge._
- **Are the 24 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `ReflexSearcher`) actually correct?**
  _`Brain` has 24 INFERRED edges - model-reasoned connections that need verification._
- **Should `typing` be split into smaller, more focused modules?**
  _Cohesion score 0.02045506780050563 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `typing`, `Brain`, `queue.py`, `main.py`, `._tool_send_event_message`, `EventDocument`, `handlers_planning.py`, `GitHubPlatform`, `GitLabPlatform`, `brain.py`, `EventRepository`, `DashboardWSAdapter`, `src/models.py`, `infer_tenant_stamp`, `EventEvidence`, `._process_with_llm`, `BrainLifecyclePort`, `._cleanup_stale_events`, `handlers_integration.py`, `formatter.py`, `._notify_active_events`, `headhunter_github.py`, `types.py`, `slack.py`, `LiveAPIAdapter`, `_resolve_phase`, `._handle_legacy_turn`, `approval_blocks.py`, `handlers_lookup.py`, `Aligner`?**
  _High betweenness centrality (0.057) - this node is a cross-community bridge._