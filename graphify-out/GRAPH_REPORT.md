# Graph Report - Blackboard  (2026-12-13)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7263 nodes · 19507 edges · 209 communities (124 shown, 85 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1567 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `4350a277`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- main.py
- Brain
- PrincipalContext
- IAMError
- queue.py
- Headhunter
- client.ts
- is_tenancy_enforced
- GitHubPlatform
- GitLabPlatform
- typing
- ref_react
- ConversationTurn
- iam.ts
- IAMDatabasePool
- TurnBubble.tsx
- EventRepository
- src/models.py
- WorkspaceInspector.tsx
- DashboardWSAdapter
- tool_gates.py
- credentials.js
- brain.py
- EventChatPanel.tsx
- gemini_client.py
- IAMNotFoundError
- iam/models.py
- api/types.ts
- ObservationRepository
- ._process_with_llm
- BrainSkillLoader
- jenkins-mcp.js
- ArchitectureGraph.tsx
- EventDocument
- ref_lucide_react
- EventSidebar.tsx
- resolve_slack_principal
- ReconcileScheduler
- time
- llm/__init__.py
- formatter.py
- _BrainToolContext
- cli-executor.js
- record_token_usage
- KargoObserver
- ._ensure_initialized
- observations_mgmt.py
- context_parts.py
- sanitize_untrusted_line
- KnowledgeGraphStore
- runtime.py
- IAMRepositoryPort
- nightwatcher_tools.py
- storage-recycler.js
- ._process_event_inner
- types.py
- ._poll_issues
- SlackChannel
- ChatInput.tsx
- TokenMeter
- ws-client.js
- re
- dispatch.py
- JenkinsObserver
- _run
- slack_iam_actions.py
- AgentRegistry
- Archivist
- useTimeKeeper.ts
- BoolOutcome
- ._fetch_checks_and_legacy_status
- reconcile.py
- live_api_adapter.py
- fileAttachments.ts
- CortexGraph.tsx
- KubernetesSpawnHealthAdapter
- EphemeralProvisioner
- QuotaTracker
- slack.py
- server.js
- VcsPlatformPort
- create_schedule
- JarvisMemoryPage.tsx
- StateWatcher
- EventDrillDown.tsx
- LiveAPIAdapter
- NightwatcherObserver
- vcs_approval.py
- useCortexData.ts
- llm_error_classifier.py
- PulseBatch
- JenkinsAdapter
- AssistanceRequestRecord
- SlackAccessGate
- Any
- ArgoCDObserver
- TopologyRepository
- ._handle_tool_call
- ReflexSearcher
- HeadhunterJira
- slack_approvals.py
- TokenUtilizationPage.tsx
- create_adapter
- claude-guard.js
- jenkins.py
- _sanitize_analysis_text
- build_onboarding_cta_blocks
- slack_iam_blocks.py
- cli-setup.js
- github_app.py
- GitHubAppAuth
- catalog-skills.js
- json
- agent_websocket_handler
- JiraIncidentAdapter
- utils/__init__.py
- schema.py
- ShiftsPage.tsx
- .start_event_loop
- RedisAuthzCache
- AsyncGitHubClient
- ._connect
- OIDCKeyAdapter
- SlackIamNotifier
- MultiInstallationManager
- ._poll_and_stage
- Aligner
- tool_router.py
- gitlab_token.py
- cortex/types.ts
- slack_signing.py
- _resolve_phase
- .client
- _reconcile
- FilterRule
- .scroll
- ._extract_context_flags
- evaluate_gates
- IdleTimeoutManager
- NeuronInfoPanel.tsx
- EventEvidence
- has_unevaluated_close_blocker
- nightwatcher_prompt.py
- CortexLiveFeed.tsx
- spawn_health.py
- usage-tracker.js
- ._latest_bot_comment
- cortex-constants.ts
- SecurityError
- ._post_agent_recall
- JarvisPeerPort
- format_jira_for_llm
- ._clear_recovered_group_flags
- ._triage_and_build_evidence
- knowledge_graph_api.py
- _get_canonical_or_alias
- ._create_system_review_event
- resolve_ca_bundle
- TimeKeeperObserver
- adf_to_markdown
- ._detect_repetition_collapse
- ._run_analysis_loop
- state.js
- build_gate_context
- OIDCKeyPrewarmMiddleware
- dex_proxy
- get_intermediate_tools
- _load_name_mapping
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
- `list_events()` --uses--> `ArchitectureEvent`  [INFERRED]
  src/routes/events.py → src/models.py
- `MetricsRepository` --uses--> `ArchitectureEvent`  [INFERRED]
  src/state/ports.py → src/models.py
- `get_graph_data()` --uses--> `GraphResponse`  [INFERRED]
  src/routes/topology.py → src/models.py
- `TopologyRepository` --uses--> `GraphResponse`  [INFERRED]
  src/state/ports.py → src/models.py
- `build_event_header()` --uses--> `Service`  [INFERRED]
  src/agents/llm/prompt.py → src/models.py

## Import Cycles
- None detected.

## Communities (209 total, 85 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (19): ArchitectureEvent, EventInput, GraphNode, GraphResponse, Service, TicketNode, delete_notebook_note(), NotePatchRequest (+11 more)

### Community 1 - "main.py"
Cohesion: 0.02
Nodes (81): _expired_principal(), _strip_expired_roles(), Architect, AgentClient, Developer, set_incident_options(), SysAdmin, TaskBridge (+73 more)

### Community 2 - "Brain"
Cohesion: 0.02
Nodes (8): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), get_registry_and_bridge(), Pulse, strip_binary_turn_payloads()

### Community 3 - "PrincipalContext"
Cohesion: 0.03
Nodes (53): require_authenticated_if_enabled(), get_blackboard(), get_pulse_tracker(), extract_requested_scope(), _is_external_d8_request(), require_tenant_read(), PrincipalContext, list_agents() (+45 more)

### Community 4 - "IAMError"
Cohesion: 0.03
Nodes (59): require_iam_enabled(), invalidate_binding_cache(), collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap() (+51 more)

### Community 5 - "queue.py"
Cohesion: 0.03
Nodes (78): get_archivist(), _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items(), apply_lessons(), ApproveRequest, _build_active_row(), _busy_lock_response() (+70 more)

### Community 6 - "Headhunter"
Cohesion: 0.03
Nodes (15): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+7 more)

### Community 7 - "client.ts"
Cohesion: 0.04
Nodes (110): ApiError, approveEvent(), bulkDeleteObservations(), correctMemory(), createLesson(), deleteLesson(), deleteObservation(), exportObservations() (+102 more)

### Community 8 - "is_tenancy_enforced"
Cohesion: 0.04
Nodes (41): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), _filter_journal_entries_for_caller(), can_slack_user_mutate_event(), filter_slack_events_for_user() (+33 more)

### Community 9 - "GitHubPlatform"
Cohesion: 0.03
Nodes (22): _bot_login(), _csv_env(), _get_static_maintainer_emails(), GitHubPlatform, _consider(), _one(), _is_slash_command_only(), _iso() (+14 more)

### Community 10 - "GitLabPlatform"
Cohesion: 0.04
Nodes (6): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _valid_positive_int()

### Community 11 - "typing"
Cohesion: 0.04
Nodes (19): _env_flag(), FlowSnapshot, _aggregate_wip_by_team(), FlowCollector, _norm_wip_team(), approve_mission(), dismiss_mission(), _infer_phase() (+11 more)

### Community 12 - "ref_react"
Cohesion: 0.05
Nodes (76): getConfig(), getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setScopeHeaderGetter(), setTokenGetter(), setWSAuthFailureCallback(), AppConfig (+68 more)

### Community 13 - "ConversationTurn"
Cohesion: 0.06
Nodes (41): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident() (+33 more)

### Community 14 - "iam.ts"
Cohesion: 0.08
Nodes (80): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+72 more)

### Community 15 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (43): _health_supervisor_loop(), IAMDatabaseUnavailableError, IAMDatabasePool, _init_conn(), JoinRequestRecord, append_audit_log(), count_pending_inbox(), list_audit_log() (+35 more)

### Community 16 - "TurnBubble.tsx"
Cohesion: 0.04
Nodes (72): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), getFlowMetrics(), submitApprovalDecision(), submitFeedback(), ApprovalOption (+64 more)

### Community 18 - "src/models.py"
Cohesion: 0.04
Nodes (34): resolve_approval_identity(), AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ChatRequest, ChatResponse, CIAnalysis (+26 more)

### Community 19 - "WorkspaceInspector.tsx"
Cohesion: 0.05
Nodes (70): updateEventTitle(), CiContext, ConversationTurn, TokenUsageDict, ActivityStream(), AgentStreamCard(), AgentStreamCardProps, MessageCards() (+62 more)

### Community 20 - "DashboardWSAdapter"
Cohesion: 0.06
Nodes (24): _cache_gen(), DashboardWSAdapter, _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), WSClientSession, get_cached_bindings(), TurnAttachment (+16 more)

### Community 21 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 22 - "credentials.js"
Cohesion: 0.06
Nodes (71): is429Error(), registerMCPsAndHooks(), removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), swapActiveRules(), writeAgyMcpServer(), writeClaudeMcpServer() (+63 more)

### Community 23 - "brain.py"
Cohesion: 0.05
Nodes (36): _batch_is_terminal_for_flush(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _close_unanswered_fc() (+28 more)

### Community 24 - "EventChatPanel.tsx"
Cohesion: 0.06
Nodes (49): getReport(), getReports(), ReportFull, ReportMeta, SubjectType, DeferCountdownBar(), CompactCardStrip(), EventHistory() (+41 more)

### Community 25 - "gemini_client.py"
Cohesion: 0.06
Nodes (24): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+16 more)

### Community 26 - "IAMNotFoundError"
Cohesion: 0.06
Nodes (12): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, IAMNotFoundError, ResourceAlreadyBoundError, IamAuditRecord (+4 more)

### Community 27 - "iam/models.py"
Cohesion: 0.07
Nodes (24): parse_onboarding_view_state(), register_onboarding_handlers(), _handle_open(), _handle_view(), verify_onboarding_token(), DuplicatePendingRequestError, IAMValidationError, TeamMembershipClaim (+16 more)

### Community 28 - "api/types.ts"
Cohesion: 0.03
Nodes (70): getAgents(), AdminSource, Agent, AgentRegistryEntry, AlignerPendingItem, AppNode, ApprovalEffect, ApprovalErrorKind (+62 more)

### Community 29 - "ObservationRepository"
Cohesion: 0.03
Nodes (6): ScheduledEvent, CortexRepository, EscalationRepository, MetricsRepository, ObservationRepository, ScheduleRepository

### Community 30 - "._process_with_llm"
Cohesion: 0.04
Nodes (10): _BatchContext, _contents_have_pruned_or_decayed(), _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes() (+2 more)

### Community 31 - "BrainSkillLoader"
Cohesion: 0.04
Nodes (4): BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort, BroadcastPort

### Community 32 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 33 - "ArchitectureGraph.tsx"
Cohesion: 0.05
Nodes (47): ArchitectureEvent, ArgoCDOperation, GraphResponse, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout() (+39 more)

### Community 35 - "ref_lucide_react"
Cohesion: 0.07
Nodes (49): applyLessons(), createKnowledge(), deleteKnowledge(), deleteNote(), ExtractedCorrection, ExtractedLesson, getNotebook(), scrollKnowledge() (+41 more)

### Community 36 - "EventSidebar.tsx"
Cohesion: 0.09
Nodes (51): HeadhunterTodo, ContextMenu(), ContextMenuItem, ContextMenuProps, agentSublabel(), EventSidebar(), groupCountColor(), HAS_QUEUE_INVALIDATION (+43 more)

### Community 37 - "resolve_slack_principal"
Cohesion: 0.07
Nodes (15): spawn_event_namer_task(), get_user_from_slack(), build_onboarding_home_tab_view(), admit_slack_user(), _safe_stash(), handle_app_home_opened(), handle_app_mention(), handle_create_event_modal() (+7 more)

### Community 38 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 39 - "time"
Cohesion: 0.07
Nodes (23): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+15 more)

### Community 40 - "llm/__init__.py"
Cohesion: 0.07
Nodes (9): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMPort, LLMResponse (+1 more)

### Community 41 - "formatter.py"
Cohesion: 0.07
Nodes (25): build_approval_blocks(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), build_access_denied_home_view(), build_event_report_md() (+17 more)

### Community 43 - "cli-executor.js"
Cohesion: 0.08
Nodes (41): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog(), createLineUsageEmitter() (+33 more)

### Community 44 - "record_token_usage"
Cohesion: 0.08
Nodes (21): Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, record_token_usage(), get_quota_registry(), acquire_raw_genai() (+13 more)

### Community 45 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 47 - "observations_mgmt.py"
Cohesion: 0.06
Nodes (13): get_report_client(), render_pdf(), build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation() (+5 more)

### Community 48 - "context_parts.py"
Cohesion: 0.08
Nodes (20): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), contents_have_pruned_or_decayed(), estimate_msg_tokens(), estimate_tokens() (+12 more)

### Community 49 - "sanitize_untrusted_line"
Cohesion: 0.08
Nodes (19): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+11 more)

### Community 50 - "KnowledgeGraphStore"
Cohesion: 0.09
Nodes (9): _format_graph_context(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire(), KnowledgeGraphStore, _sanitize() (+1 more)

### Community 51 - "runtime.py"
Cohesion: 0.08
Nodes (18): is_effective_iam_active(), init_iam_lifespan(), shutdown_iam_lifespan(), _stop_step(), JITIdentityReconciler, _lower_set(), get_iam_pool(), get_iam_reconnect_task() (+10 more)

### Community 52 - "IAMRepositoryPort"
Cohesion: 0.06
Nodes (4): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, TeamRecord

### Community 53 - "nightwatcher_tools.py"
Cohesion: 0.09
Nodes (21): PulseContext, ShiftIncident, extract_full_links(), build_extend_tool(), build_report_tool(), build_summary_tool(), execute_tool(), _fallback_platform() (+13 more)

### Community 54 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 55 - "._process_event_inner"
Cohesion: 0.05
Nodes (8): _compute_processed_up_to(), _has_non_user_turns(), _is_automated_nudge(), _is_participant_turn(), _is_seed_turn(), _is_steering_turn(), _sanitize_error_text(), extract_jira_context()

### Community 56 - "types.py"
Cohesion: 0.06
Nodes (17): _consecutive_tpm_defers(), get_registry_and_bridge(), _max_tpm_reserve_defers(), _resolve_escalation_scope(), _stale_reservation_ttl_s(), derive_llm_priority(), _get_timeout_env_warned(), _get_timeout_order_warned() (+9 more)

### Community 57 - "._poll_issues"
Cohesion: 0.06
Nodes (3): _poll_one(), _poll_one(), get_installation_manager()

### Community 58 - "SlackChannel"
Cohesion: 0.08
Nodes (4): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel

### Community 59 - "ChatInput.tsx"
Cohesion: 0.10
Nodes (27): createChatEvent(), TurnAttachment, AttachmentTray(), AttachmentTrayProps, formatBytes(), ChatInput(), ChatInputProps, Draft (+19 more)

### Community 60 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 61 - "ws-client.js"
Cohesion: 0.09
Nodes (29): buildRegisterPayload(), clearIdleTimer(), {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument }, { executeCLIStreaming, prepareResultsDir, is429Error }, { filterSkillsByRole, filterSkillsByMode, swapActiveRules, restoreAllSkills }, fs, handleCancel() (+21 more)

### Community 62 - "re"
Cohesion: 0.10
Nodes (15): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), _format_bounded_journal(), can_cross_event_mutate(), _check_cross_event(), _event_source() (+7 more)

### Community 63 - "dispatch.py"
Cohesion: 0.10
Nodes (16): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled(), parse_tpm_limit() (+8 more)

### Community 66 - "slack_iam_actions.py"
Cohesion: 0.11
Nodes (13): register_iam_action_handlers(), _handle_action(), _resolve_and_submit(), classify_onboarding(), AdminGuardrailError, IAMForbiddenError, DecisionOutcome, IamNotifierPort (+5 more)

### Community 67 - "AgentRegistry"
Cohesion: 0.09
Nodes (7): AgentConnection, AgentRegistry, _build_prompt(), consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent(), send_cancel()

### Community 69 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 72 - "reconcile.py"
Cohesion: 0.10
Nodes (9): sanitize_redis_port(), _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay(), _build_redis_client() (+1 more)

### Community 73 - "live_api_adapter.py"
Cohesion: 0.09
Nodes (9): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id(), BrainLifecyclePort (+1 more)

### Community 74 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 75 - "CortexGraph.tsx"
Cohesion: 0.12
Nodes (23): eventColor(), getStructuralEdges(), DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor() (+15 more)

### Community 76 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.09
Nodes (3): KubernetesSpawnHealthAdapter, SpawnHealthPort, SpawnPollResult

### Community 77 - "EphemeralProvisioner"
Cohesion: 0.09
Nodes (3): DispatchMetrics, EphemeralProvisioner, SpawnFailed

### Community 78 - "QuotaTracker"
Cohesion: 0.09
Nodes (6): _parse_ceiling_ratio(), QuotaPoolRegistry, _parse_priority_aging_sec(), QuotaExhaustedError, QuotaTracker, RequestExceedsBurstError

### Community 79 - "slack.py"
Cohesion: 0.10
Nodes (8): table_block_to_code_block(), _PlanDecision, claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt(), _mask_email()

### Community 80 - "server.js"
Cohesion: 0.08
Nodes (21): hasRegistryCredentials(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), fetchEventDocument(), fs (+13 more)

### Community 82 - "create_schedule"
Cohesion: 0.08
Nodes (6): _assert_schedule_mutate(), create_schedule(), delete_schedule(), list_schedules(), toggle_schedule(), update_schedule()

### Community 83 - "JarvisMemoryPage.tsx"
Cohesion: 0.14
Nodes (25): dismissProposals(), EnhancementProposal, getHandoffReports(), getProposals(), HandoffReport, FilterMode, formatDate(), formatTime() (+17 more)

### Community 84 - "StateWatcher"
Cohesion: 0.09
Nodes (3): _QueueEntry, StateWatcher, _Subscription

### Community 85 - "EventDrillDown.tsx"
Cohesion: 0.13
Nodes (22): getEventPulses(), BrainCore(), CortexDevPage(), devQueryClient, CortexLiveFeedProps, EventDrillDown(), EventDrillDownProps, FRICTION_COLORS (+14 more)

### Community 87 - "NightwatcherObserver"
Cohesion: 0.12
Nodes (4): ShiftReport, _env_float(), _env_int(), NightwatcherObserver

### Community 88 - "vcs_approval.py"
Cohesion: 0.12
Nodes (13): get_gitlab_auth(), normalize_gitlab_host(), ApprovalDriftResult, check_approval_sha_drift(), _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha(), is_stale_verification_gitlab_mirror() (+5 more)

### Community 89 - "useCortexData.ts"
Cohesion: 0.17
Nodes (24): getCortexActivity(), getKnowledgeById(), getLessonById(), getMemory(), getRecentPulses(), getExecutiveNeurons(), CortexPage(), fetchOffRingNeuron() (+16 more)

### Community 90 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 91 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 93 - "AssistanceRequestRecord"
Cohesion: 0.11
Nodes (4): MemoryOnboardingMixin, AssistanceRequestRecord, PostgresOnboardingMixin, create_assistance_with_notify()

### Community 95 - "Any"
Cohesion: 0.14
Nodes (5): _process_decision(), handle_approve(), handle_approve_sha(), handle_reject(), DecisionRequest

### Community 98 - "._handle_tool_call"
Cohesion: 0.11
Nodes (3): _build_skill_refs(), _is_private_event(), strip_stabilization_wake_prefix()

### Community 101 - "slack_approvals.py"
Cohesion: 0.20
Nodes (12): build_writein_modal(), verify_writein_metadata(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error() (+4 more)

### Community 102 - "TokenUtilizationPage.tsx"
Cohesion: 0.20
Nodes (16): getLlmTelemetry(), FlowSnapshot, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES, SparkCard(), SparkCardProps, TokenUsageMini() (+8 more)

### Community 103 - "create_adapter"
Cohesion: 0.12
Nodes (7): generate_event_title(), get_adapter(), _get_semaphore(), create_adapter(), _load_brain_context(), refine_instructions(), sanitize_title()

### Community 104 - "claude-guard.js"
Cohesion: 0.15
Nodes (15): classifyInChild(), claudeMergeGuard(), { execFile, spawn }, gitHead(), GUARD_SCRIPT, { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard, path (+7 more)

### Community 105 - "jenkins.py"
Cohesion: 0.12
Nodes (6): _annotation_replace(), BuildDetails, JenkinsPlatformPort, JobRunState, _strip_pipeline_annotations(), ViewScanResult

### Community 106 - "_sanitize_analysis_text"
Cohesion: 0.12
Nodes (9): _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail(), _strip_newlines(), _validate_analysis() (+1 more)

### Community 107 - "build_onboarding_cta_blocks"
Cohesion: 0.17
Nodes (5): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 108 - "slack_iam_blocks.py"
Cohesion: 0.22
Nodes (9): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note() (+1 more)

### Community 109 - "cli-setup.js"
Cohesion: 0.13
Nodes (17): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+9 more)

### Community 110 - "github_app.py"
Cohesion: 0.12
Nodes (6): _find_pem_file(), get_github_auth(), is_shared_installation_manager(), parse_github_next_link(), reset_installation_manager(), _safe_parse_int()

### Community 113 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 114 - "json"
Cohesion: 0.27
Nodes (6): _needs_idp_upgrade(), deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal()

### Community 115 - "agent_websocket_handler"
Cohesion: 0.12
Nodes (4): agent_websocket_handler(), _heartbeat(), agent_ws_endpoint(), websocket_endpoint()

### Community 116 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 117 - "utils/__init__.py"
Cohesion: 0.18
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 118 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 119 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (16): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+8 more)

### Community 121 - ".start_event_loop"
Cohesion: 0.12
Nodes (4): get_quota_tracker(), get_token_meter(), llm_stats(), receive_telemetry()

### Community 123 - "AsyncGitHubClient"
Cohesion: 0.24
Nodes (3): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get()

### Community 131 - "tool_router.py"
Cohesion: 0.15
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 133 - "cortex/types.ts"
Cohesion: 0.19
Nodes (13): EventSource, KGServiceEntity, CortexGraphProps, GraphLoaderProps, PulseTimelineProps, CognitiveGraphResponse, CortexHeartbeatMessage, FrictionIndicator (+5 more)

### Community 134 - "slack_signing.py"
Cohesion: 0.29
Nodes (6): derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token(), verify_card_token(), _verify_token()

### Community 135 - "_resolve_phase"
Cohesion: 0.19
Nodes (6): _is_close_phase_fc(), can_transition_to_close(), handle_set_phase(), build_operational_briefing(), resolve_event_domain(), _resolve_phase()

### Community 136 - ".client"
Cohesion: 0.18
Nodes (3): _refresh_home(), get_redis(), RedisClient

### Community 137 - "_reconcile"
Cohesion: 0.24
Nodes (7): _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), _parse_frontmatter(), _reconcile()

### Community 140 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 141 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 143 - "NeuronInfoPanel.tsx"
Cohesion: 0.24
Nodes (12): KGServiceDetail, asNumber(), asString(), asStringArray(), Badge(), describeNeuron(), Hdr(), NeuronInfoPanel() (+4 more)

### Community 144 - "EventEvidence"
Cohesion: 0.18
Nodes (3): EventEvidence, _esc(), _esc_join()

### Community 146 - "has_unevaluated_close_blocker"
Cohesion: 0.20
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 147 - "nightwatcher_prompt.py"
Cohesion: 0.20
Nodes (5): build_manifest_table(), build_report_iteration_prompt(), build_summary_prompt(), build_system_prompt(), extract_event_links()

### Community 148 - "CortexLiveFeed.tsx"
Cohesion: 0.24
Nodes (10): CortexHeartbeat(), CortexHeartbeatProps, ensureKeyframes(), CortexLiveFeed(), FILTER_PILLS, FilterKey, getStoredFilter(), MESSAGE_STYLES (+2 more)

### Community 150 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 152 - "cortex-constants.ts"
Cohesion: 0.18
Nodes (10): AGENTS, DOMAINS, HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS, PHASE_TOOL_PRIORITY, PHASES, StructuralEdge (+2 more)

### Community 153 - "SecurityError"
Cohesion: 0.24
Nodes (4): _check_security(), safe_execution(), wrapper(), SecurityError

### Community 161 - "knowledge_graph_api.py"
Cohesion: 0.31
Nodes (4): get_kg_store(), get_service_detail(), get_stats(), list_services()

### Community 169 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 173 - "._run_analysis_loop"
Cohesion: 0.33
Nodes (3): _append_user_turn(), _finalize_analysis_handover(), get_phase_tools()

### Community 174 - "state.js"
Cohesion: 0.33
Nodes (4): { AGENT_ROLE }, _blackboardTurns, _inboundMessages, _teammateMessages

### Community 182 - "build_gate_context"
Cohesion: 0.33
Nodes (3): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len()

## Knowledge Gaps
- **85 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `main.py`, `Brain`, `tool_router.py`, `PrincipalContext`, `queue.py`, `is_tenancy_enforced`, `GitHubPlatform`, `typing`, `ConversationTurn`, `EventEvidence`, `EventRepository`, `src/models.py`, `DashboardWSAdapter`, `brain.py`, `ObservationRepository`, `BrainSkillLoader`, `EventDocument`, `record_token_usage`, `KargoObserver`, `observations_mgmt.py`, `nightwatcher_tools.py`, `live_api_adapter.py`, `slack.py`, `create_schedule`, `LiveAPIAdapter`, `NightwatcherObserver`, `PulseBatch`, `HeadhunterJira`, `create_adapter`?**
  _High betweenness centrality (0.115) - this node is a cross-community bridge._
- **Are the 95 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 95 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.007634140164260646 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `main.py`, `PrincipalContext`, `is_tenancy_enforced`, `typing`, `._extract_context_flags`, `ConversationTurn`, `IdleTimeoutManager`, `EventEvidence`, `src/models.py`, `DashboardWSAdapter`, `brain.py`, `._resolve_llm_params`, `._post_agent_recall`, `JarvisPeerPort`, `._process_with_llm`, `BrainSkillLoader`, `EventDocument`, `ReconcileScheduler`, `._detect_repetition_collapse`, `sanitize_untrusted_line`, `._process_event_inner`, `._sweep_waiting_approval_zombies`, `.set_headhunter_close_signal`, `slack_iam_actions.py`, `slack.py`, `StateWatcher`, `PulseBatch`, `ReflexSearcher`, `.start_event_loop`?**
  _High betweenness centrality (0.078) - this node is a cross-community bridge._
- **Are the 24 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `ReflexSearcher`) actually correct?**
  _`Brain` has 24 INFERRED edges - model-reasoned connections that need verification._
- **Should `main.py` be split into smaller, more focused modules?**
  _Cohesion score 0.020732208967503087 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `main.py`, `Aligner`, `Brain`, `tool_router.py`, `queue.py`, `_resolve_phase`, `is_tenancy_enforced`, `GitHubPlatform`, `GitLabPlatform`, `typing`, `EventEvidence`, `EventRepository`, `src/models.py`, `DashboardWSAdapter`, `brain.py`, `._process_with_llm`, `EventDocument`, `resolve_slack_principal`, `time`, `formatter.py`, `context_parts.py`, `._notify_active_events`, `._process_event_inner`, `types.py`, `SlackChannel`, `re`, `live_api_adapter.py`, `slack.py`, `LiveAPIAdapter`, `Any`, `._handle_tool_call`?**
  _High betweenness centrality (0.049) - this node is a cross-community bridge._