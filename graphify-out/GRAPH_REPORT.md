# Graph Report - Blackboard  (2026-12-01)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 6633 nodes · 16355 edges · 247 communities (132 shown, 115 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1328 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c7e678ee`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- client.ts
- main.py
- queue.py
- typing
- headhunter.py
- src/models.py
- brain.py
- Brain
- EventChatPanel.tsx
- iam.ts
- time
- Headhunter
- LiveAPIAdapter
- tool_gates.py
- EventRepository
- ._run_agent_task
- WorkspaceInspector.tsx
- GitLabPlatform
- App.tsx
- IAMNotFoundError
- EventSidebar.tsx
- os
- http-handler.js
- Archivist
- jenkins-mcp.js
- .get_graph_data
- iam/models.py
- ReconcileScheduler
- ref_react
- ref_lucide_react
- ToolContext
- UserContext
- OpsStateContext.tsx
- ._process_with_llm
- slack.py
- _BrainToolContext
- IAMRepositoryPort
- cli-executor.js
- handlers_integration.py
- KargoObserver
- storage-recycler.js
- json
- ws-client.js
- active_repo_or_503
- PrincipalContext
- IAMDatabasePool
- ArchitectureGraph.tsx
- context_parts.py
- VcsPlatformPort
- .poll_work_items
- BrainSkillLoader
- EventDocument
- StreamGrid.tsx
- Aligner
- SlackChannel
- PulseBatch
- Any
- TimeKeeperPage.tsx
- ConversationTurn
- ClaudeAdapter
- repo_requests.py
- _run
- gemini_client.py
- ._close_and_broadcast
- TokenMeter
- create_schedule
- VectorStore
- BoolOutcome
- authz_privilege.py
- lifespan.py
- NodeInspector.tsx
- useCortexData.ts
- CortexGraph.tsx
- Any
- SlackAccessGate
- _resolve_phase
- ._poll_pr_feedback
- GitHubPlatform
- GeminiAdapter
- EventEvidence
- KnowledgeGraphStore
- iam_schemas.py
- headhunter_pending_todos
- llm_error_classifier.py
- DashboardWSAdapter
- spawn_event_namer_task
- ._poll_issues
- cognitive_graph.py
- TopologyRepository
- .list_observations
- StateWatcher
- JenkinsAdapter
- QuotaTracker
- DecisionRequest
- ArgoCDObserver
- GitHubAppAuth
- TokenUtilizationPage.tsx
- start_headhunter_task
- JenkinsObserver
- IAMError
- nightwatcher_tools.py
- sanitize_untrusted_line
- handlers_state.py
- claude-guard.js
- NightwatcherObserver
- cli-setup.js
- live_api_adapter.py
- ._feedback_reject_reason
- observations_mgmt.py
- server.js
- ReflexSearcher
- BrainLifecyclePort
- utils/__init__.py
- nightwatcher.py
- ._build_contents
- EphemeralProvisioner
- HeadhunterJira
- get_report
- observations_reporter.py
- JiraIncidentAdapter
- JarvisPeerPort
- ObservationRepository
- ShiftsPage.tsx
- _reconcile
- catalog-skills.js
- HeadhunterCircuitBreaker
- tool_router.py
- Request
- EscalationRepository
- OIDCKeyAdapter
- cortex/types.ts
- CortexDevPage.tsx
- JenkinsPlatformPort
- KubernetesSpawnHealthAdapter
- ._fetch_checks_and_legacy_status
- upsert_team_member
- AsyncGitHubClient
- MultiInstallationManager
- handlers_planning.py
- .poll_review_feedback_all_installations
- ._process_candidates
- ScheduleCreateRequest
- ScheduleRepository
- serialize_record
- ._poll_and_stage
- FilterRule
- ._extract_context_flags
- evaluate_gates
- create_chat_event
- IdleTimeoutManager
- JarvisMemoryPage.tsx
- NeuronInfoPanel.tsx
- EventDrillDown.tsx
- sanitize_call_syntax
- CiContextCard.tsx
- CortexLiveFeed.tsx
- usage-tracker.js
- GitLabTokenAuth
- cortex-constants.ts
- ._run_clustering_agent
- io
- entity_extractor.py
- ._triage_and_build_evidence
- finalize_raw_genai
- has_unevaluated_close_blocker
- knowledge_graph_api.py
- BrainIntrospectionPort
- SpawnPollResult
- _get_canonical_or_alias
- build_gate_context
- useDeferCountdown.ts
- ._evaluate_health
- handlers_verification.py
- schema.py
- ConversationMessage
- TimeKeeperObserver
- CortexRepository
- adf_to_markdown
- _resolve_domain
- .has_reeval_signal
- ._run_analysis_loop
- update_notebook_note
- llm_stats
- _paginate_github_get
- state.js
- .request_stabilization_watch
- DispatchMetrics
- JITIdentityReconciler
- SpawnStatus
- OIDCKeyPrewarmMiddleware
- list_failed_stages
- rename_observation
- PollFn
- ._wait_for_registration
- handle_recall_pruned_turns
- LLMPort
- extract_tables
- submit_feedback
- get_notebook
- _compute_processed_up_to
- get_intermediate_tools
- get_event_flow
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
1. `BlackboardState` - 332 edges
2. `Brain` - 170 edges
3. `ConversationTurn` - 157 edges
4. `ToolContext` - 103 edges
5. `EventDocument` - 102 edges
6. `GateContext` - 100 edges
7. `GitHubPlatform` - 99 edges
8. `EventRepository` - 97 edges
9. `Headhunter` - 89 edges
10. `fetchApi()` - 83 edges

## Surprising Connections (you probably didn't know these)
- `DashboardWSAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/dashboard_ws.py → src/state/blackboard.py
- `LiveAPIAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/live_api_adapter.py → src/state/blackboard.py
- `Brain` --uses--> `BlackboardState`  [INFERRED]
  src/agents/brain.py → src/state/blackboard.py
- `handle_record_observation()` --uses--> `BlackboardState`  [INFERRED]
  src/agents/handlers_observations.py → src/state/blackboard.py
- `HeadhunterJira` --uses--> `BlackboardState`  [INFERRED]
  src/agents/headhunter_jira.py → src/state/blackboard.py

## Import Cycles
- None detected.

## Communities (247 total, 115 thin omitted)

### Community 1 - "client.ts"
Cohesion: 0.03
Nodes (132): ApiError, approveEvent(), bulkDeleteObservations(), deleteNote(), deleteObservation(), exportObservations(), ExtractedCorrection, ExtractedLesson (+124 more)

### Community 2 - "main.py"
Cohesion: 0.02
Nodes (42): Architect, AgentClient, Developer, _check_security(), _patch_enum_fields(), set_incident_options(), safe_execution(), wrapper() (+34 more)

### Community 3 - "queue.py"
Cohesion: 0.03
Nodes (63): get_token_meter(), can_approve_event(), can_override_domain(), can_rename_event(), _normalize_email(), get_archivist(), get_brain(), has_stateless_approver() (+55 more)

### Community 4 - "typing"
Cohesion: 0.03
Nodes (29): _expired_principal(), _is_jwt_expired(), _strip_expired_roles(), turn_to_parts(), _sanitize_recalled(), _format_bounded_journal(), can_append_message(), get_user_from_slack() (+21 more)

### Community 5 - "headhunter.py"
Cohesion: 0.03
Nodes (30): _annotation_replace(), _strip_pipeline_annotations(), generate_event_title(), get_adapter(), _get_semaphore(), PlatformQueueItem, PlatformSnapshot, _clamp_confidence() (+22 more)

### Community 6 - "src/models.py"
Cohesion: 0.04
Nodes (38): AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ArchitectureEvent, ChatRequest, ChatResponse, CIAnalysis (+30 more)

### Community 7 - "brain.py"
Cohesion: 0.04
Nodes (38): _close_unanswered_fc(), _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), _safe_seconds() (+30 more)

### Community 9 - "EventChatPanel.tsx"
Cohesion: 0.06
Nodes (55): getReport(), getReports(), ActiveEvent, ReportFull, ReportMeta, SubjectType, TokenUsageDict, DeferCountdownBar() (+47 more)

### Community 10 - "iam.ts"
Cohesion: 0.09
Nodes (73): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+65 more)

### Community 11 - "time"
Cohesion: 0.04
Nodes (12): AgentConnection, AgentRegistry, agent_websocket_handler(), _heartbeat(), _build_prompt(), consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent() (+4 more)

### Community 12 - "Headhunter"
Cohesion: 0.04
Nodes (8): Headhunter, _on_gh_phase_b_settled(), _iref(), _try_queue_issue(), _on_gl_phase_b_settled(), HeadhunterOperationError, redact_error_text(), _raise_if_systemic_failure()

### Community 14 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 16 - "._run_agent_task"
Cohesion: 0.05
Nodes (11): on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _is_external_input_turn(), _is_participant_turn(), _sanitize_error_text() (+3 more)

### Community 17 - "WorkspaceInspector.tsx"
Cohesion: 0.06
Nodes (60): updateEventTitle(), AgentRegistryEntry, ConversationTurn, AgentStreamCard(), AgentStreamCardProps, MessageCards(), AgentGroups, BORDER_COLOR (+52 more)

### Community 18 - "GitLabPlatform"
Cohesion: 0.06
Nodes (4): GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch()

### Community 19 - "App.tsx"
Cohesion: 0.06
Nodes (49): getConfig(), getWSAuthFailureCallback(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AuthConfig, App(), AuthCallbackHandler() (+41 more)

### Community 20 - "IAMNotFoundError"
Cohesion: 0.08
Nodes (12): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError, IAMNotFoundError (+4 more)

### Community 21 - "EventSidebar.tsx"
Cohesion: 0.07
Nodes (60): getJiraMissions(), HeadhunterTodo, postJiraAction(), ContextMenu(), ContextMenuItem, ContextMenuProps, agentSublabel(), EventSidebar() (+52 more)

### Community 22 - "os"
Cohesion: 0.05
Nodes (18): _get_static_maintainer_emails(), _safe_int(), build_manifest_table(), build_system_prompt(), extract_event_links(), dex_proxy(), list_incidents(), get_installation_manager() (+10 more)

### Community 23 - "http-handler.js"
Cohesion: 0.08
Nodes (60): resolveCommand(), writeAgyMcpServer(), writeClaudeMcpServer(), buildArgoCDMcpConfig(), createAppJWT(), discoverAndGenerateTokens(), _discoverAndGenerateTokensInner(), discoverInstallations() (+52 more)

### Community 25 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 26 - ".get_graph_data"
Cohesion: 0.04
Nodes (8): get_event_document(), list_events(), get_graph_data(), get_mermaid_diagram(), get_service_details(), get_topology(), list_services(), calculate_health_from_argocd()

### Community 27 - "iam/models.py"
Cohesion: 0.07
Nodes (15): IAMDatabaseUnavailableError, IAMValidationError, IdpManagedError, normalize_email(), TeamMembershipClaim, GroupSyncSnapshot, UserRecord, validate_admin_demotion() (+7 more)

### Community 28 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 29 - "ref_react"
Cohesion: 0.08
Nodes (41): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), submitFeedback(), ApprovalResolution, ApprovalResolvedSummary(), Props (+33 more)

### Community 30 - "ref_lucide_react"
Cohesion: 0.08
Nodes (46): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), extractLessons(), scrollKnowledge() (+38 more)

### Community 31 - "ToolContext"
Cohesion: 0.07
Nodes (15): _consecutive_tpm_defers(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent(), _max_tpm_reserve_defers(), _resolve_escalation_scope() (+7 more)

### Community 32 - "UserContext"
Cohesion: 0.06
Nodes (21): _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_valid_bff_token(), require_auth(), require_obs_admin(), UserContext (+13 more)

### Community 33 - "OpsStateContext.tsx"
Cohesion: 0.07
Nodes (41): createChatEvent(), getAgents(), getKargoStages(), ApprovalErrorKind, EventEvidence, KargoStageStatus, AgentRegistryPanel(), formatConnectedSince() (+33 more)

### Community 34 - "._process_with_llm"
Cohesion: 0.05
Nodes (8): _BatchContext, RepetitionCollapse, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json(), sha8_text()

### Community 35 - "slack.py"
Cohesion: 0.07
Nodes (24): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), build_access_denied_home_view() (+16 more)

### Community 37 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (5): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, IamAuditRecord, TeamRecord

### Community 38 - "cli-executor.js"
Cohesion: 0.08
Nodes (40): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog(), createLineUsageEmitter() (+32 more)

### Community 39 - "handlers_integration.py"
Cohesion: 0.07
Nodes (23): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+15 more)

### Community 40 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 41 - "storage-recycler.js"
Cohesion: 0.07
Nodes (38): withTaskStorage(), MAX_TASK_WALL_MS, parsePositiveInt(), parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS (+30 more)

### Community 42 - "json"
Cohesion: 0.07
Nodes (13): _format_graph_context(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _parse_job_metadata(), _load_name_mapping(), _enumerate_gates() (+5 more)

### Community 43 - "ws-client.js"
Cohesion: 0.08
Nodes (33): { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, fs, path, buildRegisterPayload(), clearIdleTimer(), computeBackstopMs(), {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument } (+25 more)

### Community 44 - "active_repo_or_503"
Cohesion: 0.09
Nodes (16): get_iam_cache(), get_iam_pool(), get_iam_repo(), get_ocp_group_gate(), _IamRuntime, is_enforce_onboarding(), get_auth_me(), get_iam_audit() (+8 more)

### Community 45 - "PrincipalContext"
Cohesion: 0.10
Nodes (7): AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), serialize_principal(), RedisAuthzCache, PrincipalContext

### Community 46 - "IAMDatabasePool"
Cohesion: 0.08
Nodes (16): IAMDatabasePool, _init_conn(), count_pending_inbox(), list_audit_log(), create_binding(), list_bindings(), _to_binding(), update_binding() (+8 more)

### Community 47 - "ArchitectureGraph.tsx"
Cohesion: 0.07
Nodes (30): HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout(), ArchitectureGraphInner(), buildGraph() (+22 more)

### Community 48 - "context_parts.py"
Cohesion: 0.08
Nodes (19): _contents_have_pruned_or_decayed(), _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), contents_have_pruned_or_decayed(), estimate_msg_tokens() (+11 more)

### Community 49 - "VcsPlatformPort"
Cohesion: 0.07
Nodes (6): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), VcsWorkItem, VcsPlatformPort

### Community 53 - "StreamGrid.tsx"
Cohesion: 0.10
Nodes (31): getFlowMetrics(), FlowMetrics, Dashboard(), FlowHealthWidget(), queueColor(), wipColor(), GridTile(), GridTileProps (+23 more)

### Community 56 - "PulseBatch"
Cohesion: 0.07
Nodes (6): Pulse, PulseBatch, PulseContext, PulsePort, PulseObserver, PulseTracker

### Community 57 - "Any"
Cohesion: 0.12
Nodes (22): _build_active_overlay(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _collect_turn_overlay_part(), _extract_accepted_phase(), _FrozenAnchor (+14 more)

### Community 58 - "TimeKeeperPage.tsx"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 59 - "ConversationTurn"
Cohesion: 0.17
Nodes (24): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue() (+16 more)

### Community 60 - "ClaudeAdapter"
Cohesion: 0.10
Nodes (4): ClaudeAdapter, FunctionCall, LLMChunk, LLMResponse

### Community 61 - "repo_requests.py"
Cohesion: 0.11
Nodes (17): AssistanceRequestRecord, validate_membership_change(), append_audit_log(), delete_binding(), create_assistance_request(), create_join_request(), decide_join_request(), list_assistance_requests() (+9 more)

### Community 63 - "gemini_client.py"
Cohesion: 0.12
Nodes (14): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_part_signature(), _is_empty_sig_carrier() (+6 more)

### Community 65 - "TokenMeter"
Cohesion: 0.08
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 66 - "create_schedule"
Cohesion: 0.06
Nodes (6): create_schedule(), delete_schedule(), get_schedule(), list_schedules(), toggle_schedule(), update_schedule()

### Community 67 - "VectorStore"
Cohesion: 0.08
Nodes (3): _decode_cursor(), _encode_cursor(), VectorStore

### Community 69 - "authz_privilege.py"
Cohesion: 0.13
Nodes (12): is_auth_enabled(), has_stateless_admin(), _lower_set(), require_authenticated_if_enabled(), resolve_principal(), resolve_principal_from_user(), is_effective_iam_active(), require_any_admin() (+4 more)

### Community 70 - "lifespan.py"
Cohesion: 0.11
Nodes (14): collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop(), init_iam_lifespan() (+6 more)

### Community 71 - "NodeInspector.tsx"
Cohesion: 0.11
Nodes (26): getClosedEvents(), getEvents(), ArchitectureEvent, ArgoCDOperation, ActivityStream(), ArchitectureGraph(), EVENT_LABELS, EventItem() (+18 more)

### Community 72 - "useCortexData.ts"
Cohesion: 0.16
Nodes (28): getCognitiveGraph(), getCortexActivity(), getKGServiceDetail(), getKGServices(), getKGStats(), getKnowledgeById(), getLessonById(), getMemory() (+20 more)

### Community 73 - "CortexGraph.tsx"
Cohesion: 0.12
Nodes (23): eventColor(), getExecutiveNeurons(), getStructuralEdges(), DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes (+15 more)

### Community 74 - "Any"
Cohesion: 0.12
Nodes (4): _process_issue(), VcsContext, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 76 - "_resolve_phase"
Cohesion: 0.08
Nodes (5): _build_event_state_tail_block(), _init_tool_names(), _is_close_phase_fc(), _strip_tool_names(), _resolve_phase()

### Community 77 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (3): _get_static_maintainer_emails(), _iso(), _parse_ts()

### Community 80 - "EventEvidence"
Cohesion: 0.13
Nodes (16): _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block(), build_operational_briefing(), _build_related_block() (+8 more)

### Community 81 - "KnowledgeGraphStore"
Cohesion: 0.15
Nodes (4): _acquire(), KnowledgeGraphStore, _sanitize(), _with_timeout()

### Community 82 - "iam_schemas.py"
Cohesion: 0.13
Nodes (15): create_assistance_request(), create_join_request(), decide_join_request(), resolve_assistance_request(), AssistanceRequestCreate, AssistanceResolveRequest, BindingCreateRequest, BindingUpdateRequest (+7 more)

### Community 83 - "headhunter_pending_todos"
Cohesion: 0.10
Nodes (14): _extract_snapshot_items(), _github_active_item(), headhunter_pending_todos(), _normalized_row_keys(), headhunter_platform_status(), HeadhunterItemActionRequest, _match_snapshot_item(), _pending_row_keys() (+6 more)

### Community 84 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 86 - "spawn_event_namer_task"
Cohesion: 0.15
Nodes (8): spawn_event_namer_task(), handle_app_home_opened(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), on_dm_message(), fallback_title()

### Community 88 - "cognitive_graph.py"
Cohesion: 0.11
Nodes (11): get_pulse_tracker(), dismiss_proposals(), DismissRequest, get_all_shadow_interventions(), get_cognitive_graph(), get_cortex_activity(), get_cortex_status(), get_event_shadow_interventions() (+3 more)

### Community 90 - ".list_observations"
Cohesion: 0.08
Nodes (4): get_all_journal(), get_service_journal(), get_event_observations(), get_global_observations()

### Community 91 - "StateWatcher"
Cohesion: 0.10
Nodes (3): _QueueEntry, StateWatcher, _Subscription

### Community 93 - "QuotaTracker"
Cohesion: 0.11
Nodes (4): _parse_ceiling_ratio(), QuotaPoolRegistry, QuotaTracker, Reservation

### Community 94 - "DecisionRequest"
Cohesion: 0.11
Nodes (5): _PlanDecision, handle_approve(), handle_approve_sha(), handle_reject(), DecisionRequest

### Community 96 - "GitHubAppAuth"
Cohesion: 0.11
Nodes (3): _find_pem_file(), get_github_auth(), GitHubAppAuth

### Community 97 - "TokenUtilizationPage.tsx"
Cohesion: 0.19
Nodes (18): getFlowHistory(), getLlmTelemetry(), FlowSnapshot, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES, SparkCard(), SparkCardProps (+10 more)

### Community 100 - "IAMError"
Cohesion: 0.15
Nodes (9): IAMError, IAMInternalError, delete_binding(), raise_iam_http(), create_team(), delete_team(), list_teams(), _sync_group_lookup() (+1 more)

### Community 101 - "nightwatcher_tools.py"
Cohesion: 0.16
Nodes (13): ShiftIncident, ShiftInvestigation, execute_tool(), _handle_consult_deep_memory(), _handle_declare_clusters(), _handle_dispatch_investigation(), _handle_get_event_report(), _handle_post_shift_summary() (+5 more)

### Community 102 - "sanitize_untrusted_line"
Cohesion: 0.13
Nodes (6): _clean_lines(), format_event_state_tail(), _finalize_untrusted(), sanitize_kargo_id(), sanitize_untrusted_block(), sanitize_untrusted_line()

### Community 103 - "handlers_state.py"
Cohesion: 0.13
Nodes (10): handle_classify_event(), handle_request_user_approval(), handle_wait_for_user(), _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha(), is_stale_verification_gitlab_mirror(), _is_vcs_backed_event() (+2 more)

### Community 104 - "claude-guard.js"
Cohesion: 0.14
Nodes (17): classifyInChild(), claudeMergeGuard(), { execFile, spawn }, gitHead(), GUARD_SCRIPT, { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard, path (+9 more)

### Community 105 - "NightwatcherObserver"
Cohesion: 0.14
Nodes (3): ShiftReport, _env_float(), NightwatcherObserver

### Community 106 - "cli-setup.js"
Cohesion: 0.13
Nodes (19): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+11 more)

### Community 107 - "live_api_adapter.py"
Cohesion: 0.10
Nodes (4): _build_skill_refs(), _is_event_closed_or_missing(), safe_score(), strip_stabilization_wake_prefix()

### Community 108 - "._feedback_reject_reason"
Cohesion: 0.11
Nodes (7): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _mention_pattern(), _review_ignore_logins(), _review_trusted_associations()

### Community 109 - "observations_mgmt.py"
Cohesion: 0.14
Nodes (9): get_report_client(), render_pdf(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report(), RenameRequest (+1 more)

### Community 110 - "server.js"
Cohesion: 0.11
Nodes (15): hasRegistryCredentials(), stageEventDocument(), fetchEventDocument(), fs, { handleRequest }, {
  hasGitHubCredentials, hasGitLabCredentials, hasRegistryCredentials, setupArgoCDMCP,
  setupCLILogins, setupRegistryCredentials, setupRemoteK8sMCPs, GITLAB_HOST, CLI_LOGIN_INTERVAL_MS,
  hasJenkinsCredentials, setupJenkinsMCP, hasGoogleServiceAccount, setupGoogleAuthForAgy,
}, http, { initializeCLISettings } (+7 more)

### Community 112 - "BrainLifecyclePort"
Cohesion: 0.10
Nodes (3): _parse_positive_int_env(), BrainLifecyclePort, BroadcastPort

### Community 113 - "utils/__init__.py"
Cohesion: 0.16
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 114 - "nightwatcher.py"
Cohesion: 0.14
Nodes (8): _env_int(), build_report_iteration_prompt(), build_summary_prompt(), extract_full_links(), build_extend_tool(), build_report_tool(), build_summary_tool(), _handle_extend_incident()

### Community 119 - "get_report"
Cohesion: 0.11
Nodes (6): get_report(), list_reports(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa()

### Community 120 - "observations_reporter.py"
Cohesion: 0.18
Nodes (8): handle_google_web_search(), acquire_raw_genai(), rollback_raw_genai(), _analyze_series(), _assemble_report(), generate_report(), _sample_points(), _summarize()

### Community 121 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 125 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (16): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+8 more)

### Community 126 - "_reconcile"
Cohesion: 0.18
Nodes (9): _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main(), _parse_frontmatter() (+1 more)

### Community 127 - "catalog-skills.js"
Cohesion: 0.16
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 130 - "tool_router.py"
Cohesion: 0.13
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 131 - "Request"
Cohesion: 0.21
Nodes (11): _acquire_hh_poll_lock(), _busy_lock_response(), _get_headhunter_or_503(), headhunter_item_action(), _hh_breaker_dep(), _hh_item_dep(), _hh_poll_dep(), _require_headhunter_operator() (+3 more)

### Community 134 - "cortex/types.ts"
Cohesion: 0.17
Nodes (14): EventSource, KGServiceEntity, CortexGraphProps, GraphLoaderProps, PulseTimelineProps, CognitiveGraphResponse, CortexHeartbeatMessage, FrictionIndicator (+6 more)

### Community 135 - "CortexDevPage.tsx"
Cohesion: 0.23
Nodes (14): devQueryClient, CortexLiveFeedProps, EventDrillDownProps, MOCK_CORTEX_STATUS, MOCK_EVENT_ID, MOCK_NEURONS, MOCK_PULSE_BATCHES, MOCK_SHADOW (+6 more)

### Community 136 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 139 - "upsert_team_member"
Cohesion: 0.14
Nodes (5): list_inbox(), get_inbox_count(), _check_team_scope(), list_team_members(), upsert_team_member()

### Community 143 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 145 - "._process_candidates"
Cohesion: 0.15
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 148 - "serialize_record"
Cohesion: 0.18
Nodes (5): create_binding(), list_bindings(), update_binding(), serialize_record(), _serialize_val()

### Community 151 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 152 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 153 - "create_chat_event"
Cohesion: 0.17
Nodes (3): ChatEventRequest, ChatEventResponse, create_chat_event()

### Community 155 - "JarvisMemoryPage.tsx"
Cohesion: 0.27
Nodes (12): dismissProposals(), EnhancementProposal, getHandoffReports(), getProposals(), HandoffReport, FilterMode, formatDate(), formatTime() (+4 more)

### Community 156 - "NeuronInfoPanel.tsx"
Cohesion: 0.24
Nodes (12): KGServiceDetail, asNumber(), asString(), asStringArray(), Badge(), describeNeuron(), Hdr(), NeuronInfoPanel() (+4 more)

### Community 157 - "EventDrillDown.tsx"
Cohesion: 0.24
Nodes (8): getEventPulses(), BrainCore(), CortexDevPage(), EventDrillDown(), FRICTION_COLORS, WHISPER_COLORS, PulseTimeline(), useFrictionIndicators()

### Community 158 - "sanitize_call_syntax"
Cohesion: 0.18
Nodes (6): _extract_call_syntax(), process_stream_call_syntax_buffer(), sanitize_call_syntax(), scan_call_syntax(), split_stream_call_syntax(), strip_control_tokens()

### Community 159 - "CiContextCard.tsx"
Cohesion: 0.29
Nodes (10): CiContext, CiContextCard(), CiContextCardProps, ConsoleTailBlock(), FailedJobRow(), annotationReplacer(), PIPELINE_ANNOTATION_RE, REDACTION_TRIGGER_KEYWORDS (+2 more)

### Community 160 - "CortexLiveFeed.tsx"
Cohesion: 0.24
Nodes (10): CortexHeartbeat(), CortexHeartbeatProps, ensureKeyframes(), CortexLiveFeed(), FILTER_PILLS, FilterKey, getStoredFilter(), MESSAGE_STYLES (+2 more)

### Community 161 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 163 - "cortex-constants.ts"
Cohesion: 0.18
Nodes (10): AGENTS, DOMAINS, HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS, PHASE_TOOL_PRIORITY, PHASES, StructuralEdge (+2 more)

### Community 164 - "._run_clustering_agent"
Cohesion: 0.24
Nodes (3): _fallback_platform(), reconcile_cluster_plan(), salvage_cluster_plan()

### Community 165 - "io"
Cohesion: 0.24
Nodes (3): _render_chart_svg(), _render_chart_with_timeout(), download_skill_md()

### Community 167 - "entity_extractor.py"
Cohesion: 0.33
Nodes (5): Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship

### Community 170 - "finalize_raw_genai"
Cohesion: 0.33
Nodes (4): extract_genai_usage(), finalize_raw_genai(), _int_field(), record_raw_genai_post_hoc()

### Community 171 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 172 - "knowledge_graph_api.py"
Cohesion: 0.31
Nodes (4): get_kg_store(), get_service_detail(), get_stats(), list_services()

### Community 177 - "build_gate_context"
Cohesion: 0.22
Nodes (4): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index()

### Community 178 - "useDeferCountdown.ts"
Cohesion: 0.47
Nodes (7): DeferCountdownState, useDeferCountdown(), computeDeferProgress(), DeferTimeline, formatDeferRemaining(), inferDeferFromConversation(), resolveDeferTimeline()

### Community 181 - "handlers_verification.py"
Cohesion: 0.32
Nodes (3): can_transition_to_close(), handle_set_phase(), resolve_event_domain()

### Community 188 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 189 - "_resolve_domain"
Cohesion: 0.29
Nodes (4): _batch_is_terminal_for_flush(), _extract_accepted_domain(), _wait_for_user_admissible(), _resolve_domain()

### Community 192 - "._run_analysis_loop"
Cohesion: 0.33
Nodes (3): _append_user_turn(), _finalize_analysis_handover(), get_phase_tools()

### Community 195 - "_paginate_github_get"
Cohesion: 0.33
Nodes (3): _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 196 - "state.js"
Cohesion: 0.33
Nodes (4): { AGENT_ROLE }, _blackboardTurns, _inboundMessages, _teammateMessages

### Community 213 - "handle_recall_pruned_turns"
Cohesion: 0.50
Nodes (3): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int()

### Community 215 - "extract_tables"
Cohesion: 0.40
Nodes (3): extract_tables(), _replace(), _md_table_to_block_kit()

## Knowledge Gaps
- **115 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `tool_router.py`, `main.py`, `typing`, `headhunter.py`, `queue.py`, `brain.py`, `Brain`, `src/models.py`, `time`, `._validate_gitlab_ids`, `LiveAPIAdapter`, `._run_agent_task`, `ScheduleRepository`, `os`, `create_chat_event`, `.get_graph_data`, `UserContext`, `slack.py`, `EventDocument`, `ConversationMessage`, `Any`, `._update_event_vcs_context`, `ConversationTurn`, `update_notebook_note`, `create_schedule`, `_resolve_phase`, `rename_observation`, `EventEvidence`, `._restage_pending_signal`, `headhunter_pending_todos`, `._stage_pending_signal`, `DashboardWSAdapter`, `submit_feedback`, `get_notebook`, `.list_observations`, `TopologyRepository`, `._count_pending`, `._downsample_snapshots`, `.cleanup_stale_services`, `.drain_notes`, `nightwatcher_tools.py`, `NightwatcherObserver`, `live_api_adapter.py`, `observations_mgmt.py`, `BrainLifecyclePort`, `nightwatcher.py`, `.get_event_anchor`, `HeadhunterJira`, `get_report`, `observations_reporter.py`?**
  _High betweenness centrality (0.143) - this node is a cross-community bridge._
- **Are the 86 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 86 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.011016579406631763 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `main.py`, `queue.py`, `typing`, `headhunter.py`, `src/models.py`, `brain.py`, `._run_agent_task`, `._extract_context_flags`, `IdleTimeoutManager`, `ReconcileScheduler`, `._process_with_llm`, `slack.py`, `._resolve_llm_params`, `BrainSkillLoader`, `EventDocument`, `PulseBatch`, `ConversationTurn`, `._close_and_broadcast`, `_resolve_phase`, `EventEvidence`, `DashboardWSAdapter`, `StateWatcher`, `.next_turn_number`, `sanitize_untrusted_line`, `ReflexSearcher`, `BrainLifecyclePort`, `utils/__init__.py`, `._build_contents`, `JarvisPeerPort`?**
  _High betweenness centrality (0.083) - this node is a cross-community bridge._
- **Are the 20 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `ReflexSearcher`) actually correct?**
  _`Brain` has 20 INFERRED edges - model-reasoned connections that need verification._
- **Should `client.ts` be split into smaller, more focused modules?**
  _Cohesion score 0.025967235970721505 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `tool_router.py`, `queue.py`, `typing`, `headhunter.py`, `src/models.py`, `brain.py`, `Brain`, `LiveAPIAdapter`, `handlers_planning.py`, `._run_agent_task`, `EventRepository`, `GitLabPlatform`, `os`, `create_chat_event`, `ToolContext`, `._process_with_llm`, `slack.py`, `handlers_integration.py`, `context_parts.py`, `EventDocument`, `handlers_verification.py`, `Aligner`, `SlackChannel`, `._close_and_broadcast`, `._poll_pr_feedback`, `GitHubPlatform`, `DashboardWSAdapter`, `handle_recall_pruned_turns`, `spawn_event_namer_task`, `_compute_processed_up_to`, `DecisionRequest`, `handlers_state.py`, `live_api_adapter.py`, `BrainLifecyclePort`, `._build_contents`, `observations_reporter.py`?**
  _High betweenness centrality (0.060) - this node is a cross-community bridge._