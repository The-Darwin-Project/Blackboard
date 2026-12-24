# Graph Report - Blackboard  (2026-12-24)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8231 nodes · 22408 edges · 241 communities (134 shown, 107 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1782 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c70d56c9`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- queue.py
- PrincipalContext
- tenant_http_helpers.py
- archive_models.py
- is_tenancy_enforced
- typing
- blackboard.py
- Brain
- brain.py
- os
- ref_lucide_react
- client.ts
- EventSidebar.tsx
- Archivist
- iam.ts
- EventRepository
- App.tsx
- IAMNotFoundError
- GitLabPlatform
- main.py
- DashboardWSAdapter
- api/types.ts
- credentials.js
- tool_gates.py
- EventDocument
- reconcile.py
- IAMDatabasePool
- EventEvidence
- ref_react
- BrainSkillLoader
- cli-executor.js
- EventHistory.tsx
- jenkins-mcp.js
- lifespan.py
- handlers_integration.py
- ArchitectureGraph.tsx
- GeminiAdapter
- JoinRequestRecord
- ._process_with_llm
- useMemory.ts
- ToolContext
- types.py
- agents/__init__.py
- KnowledgeGraphStore
- graphSync.ts
- ReconcileScheduler
- _BrainToolContext
- Aligner
- Any
- SlackChannel
- Headhunter
- get_quota_registry
- JarvisMemoryPage.tsx
- KargoObserver
- ClaudeAdapter
- ConversationTurn
- storage-recycler.js
- ._drain_platform_phase_ab
- ws-client.js
- CortexGraph.tsx
- VcsPlatformPort
- IAMRepositoryPort
- agent_ws_handler.py
- AgentRegistry
- runTask
- AsyncGitHubClient
- cortex/types.ts
- dispatch_to_agent
- dispatch.py
- _run
- graphMerge.ts
- formatter.py
- observations_mgmt.py
- TokenMeter
- ._handle_legacy_turn
- useTimeKeeper.ts
- graph/types.ts
- BoolOutcome
- AssistanceRequestRecord
- KubernetesSpawnHealthAdapter
- handlers_dispatch.py
- ArchiveDatabasePool
- TaskTokenRedisAdapter
- archive_rebuild_cursor.py
- CortexPage.tsx
- fileAttachments.ts
- .start_event_loop
- ._poll_pr_feedback
- ._authorize_plan_decision
- EphemeralProvisioner
- Any
- ArgoCDObserver
- JenkinsObserver
- QuotaTracker
- FailureLedger
- llm_error_classifier.py
- ._poll_issues
- SlackAccessGate
- approval_blocks.py
- JenkinsAdapter
- nightwatcher.py
- state/__init__.py
- archive_item.py
- ArchiveTenantFilter
- TokenUtilizationPage.tsx
- ._handle_tool_call
- GitHubPlatform
- UserRecord
- nightwatcher_tools.py
- ArchiveQueueConsumer
- GitHubAppAuth
- ReflexSearcher
- .create_platform_event
- NightwatcherObserver
- claude-guard.js
- PulseBatch
- .create_platform_event
- slack_approvals.py
- ZsetKeysetCursor
- ._emit_executive_pulse
- HeadhunterCircuitBreaker
- state.js
- topology_assembler.py
- AgentSessionStore
- start_headhunter_task
- ArchiveAlertEvaluator
- HeadhunterJira
- slack_iam_blocks.py
- SlackIamNotifier
- reports.py
- cortex-pulse-handler.ts
- catalog-skills.js
- JiraIncidentAdapter
- JarvisPeerPort
- _sanitize_analysis_text
- ._process_candidates
- schema.py
- FlowCollector
- ObservationRepository
- ._cleanup_stale_events
- LiveAPIAdapter
- OIDCKeyAdapter
- d8_task_token.py
- JenkinsPlatformPort
- build_onboarding_cta_blocks
- ScheduleCreateRequest
- NeuronInfoPanel.tsx
- handlers_planning.py
- ._github_poll_review_feedback
- ScheduleRepository
- create_schedule
- Protocol
- ._poll_and_stage
- ._connect
- ._extract_context_flags
- evaluate_gates
- IdleTimeoutManager
- RegNonceSecretPort
- .fetch_context
- adf_to_markdown
- IncidentAdapterPort
- process-group.js
- usage-tracker.js
- K8sNonceSecretAdapter
- list_agents
- ._run_analysis_loop
- ._run_clustering_agent
- GitLabTokenAuth
- ._triage_and_build_evidence
- slack_stash.py
- routes/kargo.py
- MemoryRelief
- .has_reeval_signal
- BrainLifecyclePort
- ArchiveReportWriter
- archive_tenant_filter.py
- EventArchiveRepository
- cheap_candidates
- ._detect_repetition_collapse
- update_notebook_note
- PgReportArchiveRepository
- build_gate_context
- TimeKeeperObserver
- OIDCKeyPrewarmMiddleware
- dex_proxy
- _resolve_event_agent_conn
- AuthzCachePort
- _compute_processed_up_to
- get_intermediate_tools
- _is_external_input_turn
- _sanitize_override_reason
- _select_dispatch_tier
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
- None detected.

## Communities (241 total, 107 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (10): _filter_journal_entries_for_caller(), delete_notebook_note(), _defer_timeline_fields(), get_event_report(), _read_headhunter_snapshot_safe(), get_service_details(), get_topology(), list_services() (+2 more)

### Community 1 - "queue.py"
Cohesion: 0.02
Nodes (133): _expired_principal(), _strip_expired_roles(), resolve_lesson_source_team_id(), get_token_meter(), can_append_message(), can_approve_event(), can_override_domain(), can_rename_event() (+125 more)

### Community 2 - "PrincipalContext"
Cohesion: 0.03
Nodes (77): register_iam_action_handlers(), _handle_action(), register_onboarding_handlers(), _handle_open(), _resolve_and_submit(), get_user_stash_nonce(), resolve_principal(), is_effective_iam_active() (+69 more)

### Community 3 - "tenant_http_helpers.py"
Cohesion: 0.02
Nodes (72): require_authenticated_if_enabled(), UserContext, get_blackboard(), get_kg_store(), get_pulse_tracker(), extract_requested_scope(), scrub_kg_graph_for_tenant(), FlowMetricsResponse (+64 more)

### Community 4 - "archive_models.py"
Cohesion: 0.02
Nodes (48): build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json(), sha8_text(), as_dict(), _atts(), dedup_turn_images() (+40 more)

### Community 5 - "is_tenancy_enforced"
Cohesion: 0.03
Nodes (61): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), get_user_from_slack(), build_access_denied_home_view(), build_onboarding_home_tab_view() (+53 more)

### Community 6 - "typing"
Cohesion: 0.03
Nodes (28): _annotation_replace(), _strip_pipeline_annotations(), _secret_name(), loads_dict(), _parse_job_metadata(), create_adapter(), PulseContext, _load_name_mapping() (+20 more)

### Community 7 - "blackboard.py"
Cohesion: 0.02
Nodes (42): AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ArchitectureEvent, ChatRequest, ChatResponse, ConversationMessage (+34 more)

### Community 8 - "Brain"
Cohesion: 0.03
Nodes (13): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _event_token_tenant(), _is_automated_nudge(), _is_participant_turn() (+5 more)

### Community 9 - "brain.py"
Cohesion: 0.03
Nodes (51): _batch_is_terminal_for_flush(), _close_unanswered_fc(), _contents_have_pruned_or_decayed(), _is_close_phase_fc(), _wait_for_user_admissible(), _apply_sibling_signature(), build_function_response(), build_single_function_response() (+43 more)

### Community 10 - "os"
Cohesion: 0.03
Nodes (34): _sanitize_lesson_text(), generate_event_title(), get_adapter(), _get_semaphore(), PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot, _safe_int() (+26 more)

### Community 11 - "ref_lucide_react"
Cohesion: 0.04
Nodes (92): createChatEvent(), updateEventTitle(), ApprovalErrorKind, CiContext, EventEvidence, KargoStageStatus, TokenUsageDict, TurnAttachment (+84 more)

### Community 12 - "client.ts"
Cohesion: 0.04
Nodes (98): ApiError, approveEvent(), bulkDeleteObservations(), deleteNote(), deleteObservation(), exportObservations(), ExtractionResult, fetchApi() (+90 more)

### Community 13 - "EventSidebar.tsx"
Cohesion: 0.05
Nodes (89): getClosedEvents(), getIncidents(), getJiraMissions(), getKargoStages(), HeadhunterTodo, Incident, postJiraAction(), AgentRegistryEntry (+81 more)

### Community 14 - "Archivist"
Cohesion: 0.04
Nodes (4): Archivist, _decode_cursor(), _encode_cursor(), VectorStore

### Community 15 - "iam.ts"
Cohesion: 0.08
Nodes (81): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+73 more)

### Community 17 - "App.tsx"
Cohesion: 0.05
Nodes (63): getConfig(), getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setScopeHeaderGetter(), setTokenGetter(), setWSAuthFailureCallback(), AppConfig (+55 more)

### Community 18 - "IAMNotFoundError"
Cohesion: 0.06
Nodes (15): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError, IAMNotFoundError (+7 more)

### Community 19 - "GitLabPlatform"
Cohesion: 0.05
Nodes (6): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 20 - "main.py"
Cohesion: 0.04
Nodes (32): _patch_enum_fields(), set_incident_options(), set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner(), get_architect() (+24 more)

### Community 21 - "DashboardWSAdapter"
Cohesion: 0.06
Nodes (23): _cache_gen(), DashboardWSAdapter, _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), WSClientSession, get_cached_bindings(), TurnAttachment (+15 more)

### Community 22 - "api/types.ts"
Cohesion: 0.03
Nodes (76): submitApprovalDecision(), AdminSource, Agent, AlignerPendingItem, AppNode, ApprovalEffect, ApprovalOption, AttachmentKind (+68 more)

### Community 23 - "credentials.js"
Cohesion: 0.05
Nodes (72): buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner(), discoverInstallations(), findGoogleServiceAccountPath(), findPrivateKeyPath() (+64 more)

### Community 24 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 26 - "reconcile.py"
Cohesion: 0.04
Nodes (27): handler(), main(), setup_subreaper(), run_loop(), touch_health(), build(), _loop(), main() (+19 more)

### Community 27 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (28): IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins(), create_binding(), delete_binding() (+20 more)

### Community 28 - "EventEvidence"
Cohesion: 0.06
Nodes (29): _is_event_closed_or_missing(), _build_event_state_tail_block(), _safe_bb_call(), _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block() (+21 more)

### Community 29 - "ref_react"
Cohesion: 0.07
Nodes (46): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), submitFeedback(), ApprovalResolution, MessageStatus, ApprovalResolvedSummary() (+38 more)

### Community 30 - "BrainSkillLoader"
Cohesion: 0.04
Nodes (5): _parse_positive_int_env(), BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort, BroadcastPort

### Community 31 - "cli-executor.js"
Cohesion: 0.07
Nodes (54): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+46 more)

### Community 32 - "EventHistory.tsx"
Cohesion: 0.08
Nodes (42): getReport(), getReports(), ActiveEvent, ReportFull, ReportMeta, DeferCountdownBar(), CompactCardStrip(), EventHistory() (+34 more)

### Community 33 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 34 - "lifespan.py"
Cohesion: 0.07
Nodes (19): on_iam_healthy(), _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal() (+11 more)

### Community 35 - "handlers_integration.py"
Cohesion: 0.06
Nodes (27): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_comment_jira_issue(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context() (+19 more)

### Community 36 - "ArchitectureGraph.tsx"
Cohesion: 0.05
Nodes (45): getEvents(), ArchitectureEvent, ArgoCDOperation, HealthStatus, NodeType, ActivityStream(), AppNodeData, applyDagreLayout() (+37 more)

### Community 37 - "GeminiAdapter"
Cohesion: 0.06
Nodes (15): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_part_signature(), GeminiAdapter (+7 more)

### Community 38 - "JoinRequestRecord"
Cohesion: 0.08
Nodes (16): _handle_view(), IAMValidationError, DecisionOutcome, normalize_vcs_username(), OnboardingInput, OnboardingResult, PreferencesInput, validate_display_name() (+8 more)

### Community 39 - "._process_with_llm"
Cohesion: 0.04
Nodes (4): _BatchContext, _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay()

### Community 40 - "useMemory.ts"
Cohesion: 0.07
Nodes (51): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), ExtractedCorrection, ExtractedLesson (+43 more)

### Community 41 - "ToolContext"
Cohesion: 0.06
Nodes (16): _consecutive_tpm_defers(), _emit_undelivered_tool_result(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent(), _max_tpm_reserve_defers() (+8 more)

### Community 42 - "types.py"
Cohesion: 0.06
Nodes (24): _extract_call_syntax(), QuotaExhaustedError, RequestExceedsBurstError, _stale_reservation_ttl_s(), derive_llm_priority(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token() (+16 more)

### Community 43 - "agents/__init__.py"
Cohesion: 0.05
Nodes (9): Architect, AgentClient, Developer, _check_security(), __getattr__(), safe_execution(), wrapper(), SecurityError (+1 more)

### Community 44 - "KnowledgeGraphStore"
Cohesion: 0.08
Nodes (15): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire() (+7 more)

### Community 45 - "graphSync.ts"
Cohesion: 0.09
Nodes (42): KnowledgeNodeAttributes, rebuildMerge(), seedLastPulse(), GraphLoader(), GraphLoaderProps, writeNodePosition(), CortexView, MergedGraphData (+34 more)

### Community 46 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 49 - "Any"
Cohesion: 0.08
Nodes (22): _build_active_overlay(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _collect_turn_overlay_part(), _extract_accepted_domain(), _extract_accepted_phase() (+14 more)

### Community 50 - "SlackChannel"
Cohesion: 0.09
Nodes (4): spawn_event_namer_task(), format_event_summary(), SlackChannel, fallback_title()

### Community 52 - "get_quota_registry"
Cohesion: 0.08
Nodes (21): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, get_quota_registry(), acquire_raw_genai() (+13 more)

### Community 53 - "JarvisMemoryPage.tsx"
Cohesion: 0.08
Nodes (41): dismissProposals(), EnhancementProposal, getCortexActivity(), getFlowMetrics(), getHandoffReports(), getProposals(), HandoffReport, FlowMetrics (+33 more)

### Community 54 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 55 - "ClaudeAdapter"
Cohesion: 0.07
Nodes (9): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMPort, LLMResponse (+1 more)

### Community 56 - "ConversationTurn"
Cohesion: 0.13
Nodes (30): emit_tool_result(), _safe_int(), _coerce_turn_int(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_recall_pruned_turns(), _parse_turn_int(), handle_ask_release_ai() (+22 more)

### Community 57 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 58 - "._drain_platform_phase_ab"
Cohesion: 0.08
Nodes (10): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue(), _try_queue_issue() (+2 more)

### Community 59 - "ws-client.js"
Cohesion: 0.09
Nodes (32): abortPendingWake(), buildRegisterPayload(), clearIdleTimer(), crypto, {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument }, { executeCLIStreaming, prepareResultsDir, is429Error }, { filterSkillsByRole, filterSkillsByMode, swapActiveRules, restoreAllSkills } (+24 more)

### Community 60 - "CortexGraph.tsx"
Cohesion: 0.08
Nodes (25): CognitiveTopologyResponse, CortexGraph(), CortexGraphProps, SIGMA_SETTINGS, SIGMA_STYLE, DragAndEdgeHandler(), DragAndEdgeHandlerProps, MergeGraphInput (+17 more)

### Community 61 - "VcsPlatformPort"
Cohesion: 0.06
Nodes (3): _get_canonical_or_alias(), VcsWorkItem, VcsPlatformPort

### Community 62 - "IAMRepositoryPort"
Cohesion: 0.06
Nodes (3): GroupProviderPort, IAMRepositoryPort, TeamRecord

### Community 63 - "agent_ws_handler.py"
Cohesion: 0.12
Nodes (13): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _heartbeat() (+5 more)

### Community 65 - "runTask"
Cohesion: 0.09
Nodes (36): is429Error(), { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync } (+28 more)

### Community 66 - "AsyncGitHubClient"
Cohesion: 0.09
Nodes (6): AsyncGitHubClient, _handle_rate_limit(), MultiInstallationManager, _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 67 - "cortex/types.ts"
Cohesion: 0.13
Nodes (31): getEventPulses(), EventSource, TopologyEdge, TopologyNode, CortexInspectorRail(), CortexInspectorRailProps, TABS, CortexLiveFeed() (+23 more)

### Community 68 - "dispatch_to_agent"
Cohesion: 0.09
Nodes (9): _handle_wake_register(), _build_prompt(), consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent(), send_cancel(), TaskBridge, TaskTokenClaims (+1 more)

### Community 69 - "dispatch.py"
Cohesion: 0.10
Nodes (16): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled(), parse_tpm_limit() (+8 more)

### Community 71 - "graphMerge.ts"
Cohesion: 0.10
Nodes (32): AGENTS, DOMAINS, eventColor(), getExecutiveNeurons(), getStructuralEdges(), HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS (+24 more)

### Community 72 - "formatter.py"
Cohesion: 0.09
Nodes (16): build_home_tab_view(), _context_line(), create_feedback_block(), _replace(), _format_attachments_summary(), format_plan_block(), format_task_card(), format_tool_result_blocks() (+8 more)

### Community 73 - "observations_mgmt.py"
Cohesion: 0.08
Nodes (12): render_pdf(), build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations() (+4 more)

### Community 74 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 75 - "._handle_legacy_turn"
Cohesion: 0.07
Nodes (4): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), table_block_to_code_block()

### Community 76 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (23): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+15 more)

### Community 77 - "graph/types.ts"
Cohesion: 0.11
Nodes (27): drawNebulaHull(), HullLayerController(), HullLayerControllerProps, traceHullPath(), buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), computeCommunityHulls() (+19 more)

### Community 79 - "AssistanceRequestRecord"
Cohesion: 0.11
Nodes (14): MemoryOnboardingMixin, AssistanceRequestRecord, get_assistance_request(), list_user_requests(), create_assistance_request(), create_join_request(), decide_join_request(), list_assistance_requests() (+6 more)

### Community 80 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.09
Nodes (4): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult

### Community 81 - "handlers_dispatch.py"
Cohesion: 0.10
Nodes (11): CIAnalysis, _esc(), _esc_join(), event_to_markdown(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key() (+3 more)

### Community 82 - "ArchiveDatabasePool"
Cohesion: 0.09
Nodes (6): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 83 - "TaskTokenRedisAdapter"
Cohesion: 0.13
Nodes (7): _decode(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 84 - "archive_rebuild_cursor.py"
Cohesion: 0.13
Nodes (12): clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep(), next_outage_backoff(), parse_cursor() (+4 more)

### Community 85 - "CortexPage.tsx"
Cohesion: 0.12
Nodes (28): TopologyCommunity, InspectorRailTab, CortexPage(), EXEC_TYPES, extractNeuronSearchText(), isEventFocus(), isOffRingCollection(), isValidOffRingId() (+20 more)

### Community 86 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 87 - ".start_event_loop"
Cohesion: 0.08
Nodes (4): get_infra_notify(), set_flow_collector(), _QueueEntry, StateWatcher

### Community 88 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 89 - "._authorize_plan_decision"
Cohesion: 0.10
Nodes (11): admit_slack_user(), _safe_stash(), _PlanDecision, handle_app_mention(), handle_approve(), handle_approve_sha(), handle_create_event_modal(), handle_darwin_command() (+3 more)

### Community 91 - "Any"
Cohesion: 0.12
Nodes (3): VcsContext, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 94 - "QuotaTracker"
Cohesion: 0.09
Nodes (5): get_quota_tracker(), _parse_ceiling_ratio(), QuotaPoolRegistry, _parse_priority_aging_sec(), QuotaTracker

### Community 95 - "FailureLedger"
Cohesion: 0.10
Nodes (4): FailureLedger, is_oom(), is_transient(), LedgerReplayBuffer

### Community 96 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 99 - "approval_blocks.py"
Cohesion: 0.18
Nodes (14): build_approval_blocks(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata(), derive_slack_hmac_key() (+6 more)

### Community 101 - "nightwatcher.py"
Cohesion: 0.11
Nodes (10): record_token_usage(), _count_failed_clusters(), _describe_stream_timeout_failure(), build_report_iteration_prompt(), build_summary_prompt(), extract_full_links(), build_extend_tool(), build_report_tool() (+2 more)

### Community 102 - "state/__init__.py"
Cohesion: 0.12
Nodes (4): sanitize_redis_port(), close_redis(), get_redis(), RedisClient

### Community 103 - "archive_item.py"
Cohesion: 0.15
Nodes (10): stored_copy_matches(), ArchiveItemProcessor, ItemResult, _raw_exceeds_limit(), _accepts_param(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s() (+2 more)

### Community 104 - "ArchiveTenantFilter"
Cohesion: 0.09
Nodes (3): ArchiveTenantFilter, tenant_sql_args(), EscalationRepository

### Community 105 - "TokenUtilizationPage.tsx"
Cohesion: 0.19
Nodes (18): getFlowHistory(), getLlmTelemetry(), FlowSnapshot, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES, SparkCard(), SparkCardProps (+10 more)

### Community 108 - "UserRecord"
Cohesion: 0.18
Nodes (9): TeamMembershipClaim, UserRecord, set_platform_admin(), update_preferences(), _clean(), fetch_principal(), list_users(), _row_to_user() (+1 more)

### Community 109 - "nightwatcher_tools.py"
Cohesion: 0.16
Nodes (13): ShiftIncident, ShiftInvestigation, execute_tool(), _handle_consult_deep_memory(), _handle_declare_clusters(), _handle_dispatch_investigation(), _handle_get_event_report(), _handle_post_shift_summary() (+5 more)

### Community 110 - "ArchiveQueueConsumer"
Cohesion: 0.11
Nodes (4): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer

### Community 111 - "GitHubAppAuth"
Cohesion: 0.11
Nodes (3): _find_pem_file(), get_github_auth(), GitHubAppAuth

### Community 112 - "ReflexSearcher"
Cohesion: 0.09
Nodes (3): _cancel_reflex_searcher(), ReflexSearcher, SentenceChunker

### Community 114 - "NightwatcherObserver"
Cohesion: 0.13
Nodes (3): ShiftReport, _env_int(), NightwatcherObserver

### Community 115 - "claude-guard.js"
Cohesion: 0.14
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 116 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 118 - "slack_approvals.py"
Cohesion: 0.21
Nodes (12): build_writein_modal(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error(), split_approval_value() (+4 more)

### Community 119 - "ZsetKeysetCursor"
Cohesion: 0.13
Nodes (4): ZsetKeysetCursor, _missing(), trim_index(), ArchiveBackfillSweeper

### Community 120 - "._emit_executive_pulse"
Cohesion: 0.11
Nodes (6): _buffer_recall_pulses(), _drain_recall_pulses(), _init_tool_names(), _recall_hits_to_pulses(), _strip_tool_names(), Pulse

### Community 122 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 123 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 124 - "AgentSessionStore"
Cohesion: 0.16
Nodes (7): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), agent_ws_endpoint(), websocket_endpoint()

### Community 126 - "ArchiveAlertEvaluator"
Cohesion: 0.16
Nodes (3): default_redis_health(), ArchiveAlertEvaluator, IntervalGate

### Community 129 - "slack_iam_blocks.py"
Cohesion: 0.23
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 131 - "reports.py"
Cohesion: 0.18
Nodes (8): get_report(), list_reports(), _report_filters(), _report_predicate(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa()

### Community 132 - "cortex-pulse-handler.ts"
Cohesion: 0.16
Nodes (17): DEFAULT_TYPE_BUDGET, KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron(), randomKnowledgeRingPosition(), Pulse (+9 more)

### Community 133 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 134 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 137 - "_sanitize_analysis_text"
Cohesion: 0.12
Nodes (9): _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail(), _strip_newlines(), _validate_analysis() (+1 more)

### Community 138 - "._process_candidates"
Cohesion: 0.12
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 139 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 142 - "._cleanup_stale_events"
Cohesion: 0.12
Nodes (6): _clear_recall_emitted(), _clear_recall_pulses(), _has_non_user_turns(), _is_seed_turn(), _with_recall_cleanup(), wrapper()

### Community 147 - "d8_task_token.py"
Cohesion: 0.15
Nodes (7): _build_principal(), extract_task_token(), get_task_token_missing_counts(), is_verified_global_task_token_for_event(), reset_task_token_missing_counts(), resolve_task_caller(), TaskTokenResolution

### Community 148 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 149 - "build_onboarding_cta_blocks"
Cohesion: 0.25
Nodes (6): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt()

### Community 151 - "NeuronInfoPanel.tsx"
Cohesion: 0.21
Nodes (11): asNumber(), asString(), asStringArray(), Badge(), colorForType(), describeNeuron(), FALLBACK_COLORS, Hdr() (+3 more)

### Community 152 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 159 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 160 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 166 - "adf_to_markdown"
Cohesion: 0.32
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 168 - "process-group.js"
Cohesion: 0.35
Nodes (10): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn() (+2 more)

### Community 169 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 171 - "list_agents"
Cohesion: 0.18
Nodes (5): api_info(), health_check(), list_agents(), skills_version(), spa_fallback()

### Community 172 - "._run_analysis_loop"
Cohesion: 0.20
Nodes (4): _append_user_turn(), _finalize_analysis_handover(), _env_float(), get_phase_tools()

### Community 173 - "._run_clustering_agent"
Cohesion: 0.20
Nodes (4): _sanitize_single_line(), _fallback_platform(), reconcile_cluster_plan(), salvage_cluster_plan()

### Community 176 - "slack_stash.py"
Cohesion: 0.33
Nodes (4): claim_stash(), _decode(), mark_stash_done(), stash_pending_prompt()

### Community 177 - "routes/kargo.py"
Cohesion: 0.24
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 184 - "archive_tenant_filter.py"
Cohesion: 0.36
Nodes (4): build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email()

### Community 188 - "cheap_candidates"
Cohesion: 0.32
Nodes (3): cheap_candidates(), fetch_docs(), _get_many()

### Community 197 - "build_gate_context"
Cohesion: 0.33
Nodes (3): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len()

## Knowledge Gaps
- **107 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `queue.py`, `tenant_http_helpers.py`, `reports.py`, `is_tenancy_enforced`, `typing`, `blackboard.py`, `Brain`, `brain.py`, `os`, `archive_models.py`, `FlowCollector`, `._cleanup_stale_events`, `LiveAPIAdapter`, `main.py`, `DashboardWSAdapter`, `EventDocument`, `reconcile.py`, `create_schedule`, `EventEvidence`, `ScheduleRepository`, `BrainSkillLoader`, `Any`, `MemoryRelief`, `get_quota_registry`, `KargoObserver`, `ArchiveReportWriter`, `ConversationTurn`, `agent_ws_handler.py`, `update_notebook_note`, `observations_mgmt.py`, `nightwatcher.py`, `state/__init__.py`, `archive_item.py`, `nightwatcher_tools.py`, `NightwatcherObserver`, `PulseBatch`, `ZsetKeysetCursor`, `HeadhunterJira`?**
  _High betweenness centrality (0.120) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.00818926296633303 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `queue.py`, `PrincipalContext`, `is_tenancy_enforced`, `JarvisPeerPort`, `blackboard.py`, `brain.py`, `FlowCollector`, `._cleanup_stale_events`, `main.py`, `DashboardWSAdapter`, `EventDocument`, `EventEvidence`, `BrainSkillLoader`, `._extract_context_flags`, `IdleTimeoutManager`, `._process_with_llm`, `agents/__init__.py`, `ReconcileScheduler`, `Any`, `ConversationTurn`, `._detect_repetition_collapse`, `._format_merge_evidence`, `._sweep_waiting_approval_zombies`, `.append_and_broadcast`, `.broadcast`, `.count_global_wip`, `.next_turn_number`, `handlers_dispatch.py`, `._check_chat_staleness`, `._check_jarvis_staleness`, `.clear_cycle_id`, `.start_event_loop`, `._determine_thinking_params_legacy`, `._get_jira_reporter`, `.get_skill_loader`, `.get_staleness_guard_metrics`, `.has_jarvis_waiters`, `._is_event_deferred`, `.last_processed_time`, `ReflexSearcher`, `PulseBatch`, `._emit_executive_pulse`, `AgentSessionStore`?**
  _High betweenness centrality (0.046) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `queue.py` be split into smaller, more focused modules?**
  _Cohesion score 0.018887668079317743 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `queue.py`, `is_tenancy_enforced`, `typing`, `blackboard.py`, `Brain`, `brain.py`, `os`, `._cleanup_stale_events`, `LiveAPIAdapter`, `EventRepository`, `GitLabPlatform`, `DashboardWSAdapter`, `handlers_planning.py`, `EventDocument`, `EventEvidence`, `handlers_integration.py`, `._process_with_llm`, `ToolContext`, `Aligner`, `Any`, `SlackChannel`, `BrainLifecyclePort`, `formatter.py`, `._handle_legacy_turn`, `_compute_processed_up_to`, `.append_and_broadcast`, `handlers_dispatch.py`, `._poll_pr_feedback`, `._authorize_plan_decision`, `_is_external_input_turn`, `approval_blocks.py`, `._handle_tool_call`, `GitHubPlatform`?**
  _High betweenness centrality (0.046) - this node is a cross-community bridge._