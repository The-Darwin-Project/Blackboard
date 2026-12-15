# Graph Report - Blackboard  (2026-12-15)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7494 nodes · 20295 edges · 213 communities (114 shown, 99 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1661 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `bf24196e`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- client.ts
- queue.py
- tenant_http_helpers.py
- colors.ts
- ConversationTurn
- brain.py
- PrincipalContext
- iam/models.py
- src/models.py
- logging
- EventDocument
- WorkspaceInspector.tsx
- iam.ts
- slack.py
- auth.py
- IAMDatabasePool
- credentials.js
- api/types.ts
- Brain
- os
- App.tsx
- GitLabPlatform
- Headhunter
- tool_gates.py
- Archivist
- ._run_agent_task
- EventRepository
- dashboard_ws.py
- JenkinsObserver
- main.py
- runtime.py
- typing
- ref_react
- ._process_with_llm
- cli-executor.js
- ws-client.js
- jenkins-mcp.js
- UserRecord
- EventSidebar.tsx
- types.py
- GeminiAdapter
- Aligner
- IAMRepositoryPort
- ReconcileScheduler
- reconcile.py
- DashboardWSAdapter
- KargoObserver
- _BrainToolContext
- useOpsControl
- get_quota_registry
- slack_onboarding.py
- AgentRegistry
- dispatch.py
- JenkinsAdapter
- KnowledgeGraphStore
- agent_ws_handler.py
- formatter.py
- storage-recycler.js
- ArchitectureGraph.tsx
- Any
- SlackChannel
- KubernetesSpawnHealthAdapter
- observations_mgmt.py
- VcsPlatformPort
- ClaudeAdapter
- routes/timekeeper.py
- TokenMeter
- _run
- lifespan
- normalize_email
- useTimeKeeper.ts
- _valid_positive_int
- CortexGraph.tsx
- jira.py
- fileAttachments.ts
- ._close_and_broadcast
- ._poll_pr_feedback
- EventDrillDown.tsx
- .start_event_loop
- Any
- reports.py
- SlackAccessGate
- EphemeralProvisioner
- NightwatcherObserver
- .replay_stashed_prompt
- BoolOutcome
- nightwatcher_tools.py
- llm_error_classifier.py
- nightwatcher.py
- StateWatcher
- GitHubPlatform
- QuotaTracker
- approval_blocks.py
- BrainSkillLoader
- resolve_slack_principal
- ArgoCDObserver
- vcs_approval.py
- useCortexData.ts
- ._handle_tool_call
- ._poll_issues
- ScheduleRepository
- TopologyRepository
- .create_platform_event
- ._fetch_checks_and_legacy_status
- start_headhunter_task
- claude-guard.js
- cli-setup.js
- PulseBatch
- AsyncGitHubClient
- math
- _handle_wake_register
- .scroll
- slack_approvals.py
- SlackIamNotifier
- NodeInspector.tsx
- state.js
- ReflexSearcher
- GitHubAppAuth
- catalog-skills.js
- JarvisPeerPort
- _sanitize_analysis_text
- ObservationRepository
- ShiftsPage.tsx
- slack_iam_blocks.py
- EscalationRepository
- JiraIncidentAdapter
- LiveAPIAdapter
- OIDCKeyAdapter
- BrainIntrospectionPort
- cortex/types.ts
- K8sNonceSecretAdapter
- AgentSessionStore
- ._discover
- ScheduleCreateRequest
- MultiInstallationManager
- gitlab_token.py
- handlers_dispatch.py
- github_app.py
- .poll_review_feedback_all_installations
- HeadhunterJira
- ._connect
- evaluate_gates
- IncidentAdapterPort
- IdleTimeoutManager
- NeuronInfoPanel.tsx
- usage-tracker.js
- RegNonceSecretPort
- nightwatcher_prompt.py
- RedisClient
- cortex-constants.ts
- oidc_prewarm.py
- adf_to_markdown
- has_unevaluated_close_blocker
- knowledge_graph_api.py
- CortexDevPage.tsx
- resolve_ca_bundle
- .has_reeval_signal
- _get_canonical_or_alias
- BrainLifecyclePort
- ConversationMessage
- CortexRepository
- ._detect_repetition_collapse
- handlers_verification.py
- update_notebook_note
- build_gate_context
- dex_proxy
- QuotaExhaustedError
- agent_ws_endpoint
- _resolve_github_head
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
1. `BlackboardState` - 354 edges
2. `Brain` - 181 edges
3. `ConversationTurn` - 160 edges
4. `PrincipalContext` - 152 edges
5. `EventDocument` - 110 edges
6. `ToolContext` - 104 edges
7. `GitHubPlatform` - 102 edges
8. `GateContext` - 100 edges
9. `EventRepository` - 98 edges
10. `Headhunter` - 89 edges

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
- None detected.

## Communities (213 total, 99 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (5): TicketNode, delete_notebook_note(), get_topology(), BlackboardState, calculate_health_from_argocd()

### Community 1 - "client.ts"
Cohesion: 0.03
Nodes (146): ApiError, approveEvent(), bulkDeleteObservations(), deleteObservation(), exportObservations(), ExtractedCorrection, ExtractedLesson, ExtractionResult (+138 more)

### Community 2 - "queue.py"
Cohesion: 0.03
Nodes (84): resolve_lesson_source_team_id(), get_token_meter(), can_override_domain(), get_archivist(), EventStatus, _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items() (+76 more)

### Community 3 - "tenant_http_helpers.py"
Cohesion: 0.03
Nodes (54): get_blackboard(), get_pulse_tracker(), is_verified_global_task_token_for_event(), task_token_allows_private_event(), list_agents(), FlowMetricsResponse, dismiss_proposals(), DismissRequest (+46 more)

### Community 4 - "colors.ts"
Cohesion: 0.03
Nodes (98): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getAgents(), getEventReport(), getReport(), getReports(), submitApprovalDecision() (+90 more)

### Community 5 - "ConversationTurn"
Cohesion: 0.05
Nodes (58): emit_tool_result(), _safe_int(), _coerce_turn_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_recall_pruned_turns(), _parse_turn_int() (+50 more)

### Community 6 - "brain.py"
Cohesion: 0.03
Nodes (63): _batch_is_terminal_for_flush(), _build_active_overlay(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _close_unanswered_fc(), _collect_turn_overlay_part() (+55 more)

### Community 7 - "PrincipalContext"
Cohesion: 0.04
Nodes (48): require_iam_enabled(), require_platform_admin(), IAMError, IAMInternalError, PrincipalContext, get_iam_cache(), create_binding(), delete_binding() (+40 more)

### Community 8 - "iam/models.py"
Cohesion: 0.05
Nodes (19): MemoryOnboardingMixin, InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError (+11 more)

### Community 9 - "src/models.py"
Cohesion: 0.03
Nodes (35): AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ArchitectureEvent, ChatRequest, ChatResponse, EventInput (+27 more)

### Community 10 - "logging"
Cohesion: 0.04
Nodes (20): _sanitize_lesson_text(), generate_event_title(), get_adapter(), _get_semaphore(), HeadhunterCircuitBreaker, PlatformBreakerStatus, PlatformSnapshot, _safe_int() (+12 more)

### Community 11 - "EventDocument"
Cohesion: 0.04
Nodes (36): _is_event_closed_or_missing(), _build_event_state_tail_block(), _init_tool_names(), _is_close_phase_fc(), _strip_tool_names(), _clean_lines(), format_event_state_tail(), _build_closed_block() (+28 more)

### Community 12 - "WorkspaceInspector.tsx"
Cohesion: 0.04
Nodes (81): createChatEvent(), updateEventTitle(), CiContext, ConversationTurn, TokenUsageDict, ChatInput(), ChatInputProps, CiContextCard() (+73 more)

### Community 13 - "iam.ts"
Cohesion: 0.08
Nodes (85): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+77 more)

### Community 14 - "slack.py"
Cohesion: 0.05
Nodes (38): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), _check_cross_event(), _event_source(), _same_private_owner() (+30 more)

### Community 15 - "auth.py"
Cohesion: 0.06
Nodes (40): can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_auth_enabled(), is_valid_bff_token(), require_auth() (+32 more)

### Community 16 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (41): IAMNotFoundError, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins(), set_platform_admin() (+33 more)

### Community 17 - "credentials.js"
Cohesion: 0.05
Nodes (81): removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), writeAgyMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto (+73 more)

### Community 18 - "api/types.ts"
Cohesion: 0.04
Nodes (76): getFlowHistory(), getLlmTelemetry(), AdminSource, Agent, AppNode, ApprovalEffect, AttachmentKind, AuthUser (+68 more)

### Community 20 - "os"
Cohesion: 0.04
Nodes (30): _get_jira_reporter(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue(), _is_darwin_reentrant_caller(), _is_positive_int(), jenkins_retrigger_cooldown_key(), _parse_poll_interval() (+22 more)

### Community 21 - "App.tsx"
Cohesion: 0.04
Nodes (62): dismissProposals(), EnhancementProposal, getConfig(), getHandoffReports(), getProposals(), getWSAuthFailureCallback(), HandoffReport, Incident (+54 more)

### Community 22 - "GitLabPlatform"
Cohesion: 0.05
Nodes (5): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch()

### Community 23 - "Headhunter"
Cohesion: 0.04
Nodes (8): Headhunter, _on_gh_phase_b_settled(), _iref(), _try_queue_issue(), _on_gl_phase_b_settled(), HeadhunterOperationError, redact_error_text(), _raise_if_systemic_failure()

### Community 24 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 26 - "._run_agent_task"
Cohesion: 0.05
Nodes (14): on_huddle(), on_progress(), on_huddle(), on_progress(), _event_token_tenant(), _is_automated_nudge(), _is_participant_turn(), _sanitize_error_text() (+6 more)

### Community 28 - "dashboard_ws.py"
Cohesion: 0.06
Nodes (34): _parse_ws_attachments(), can_append_message(), can_approve_event(), _normalize_email(), prompt_display_name(), resolve_approval_identity(), get_brain(), TurnAttachment (+26 more)

### Community 29 - "JenkinsObserver"
Cohesion: 0.04
Nodes (8): JobResult, _env_flag(), _flood_service_key(), JenkinsObserver, _outage_service_key(), _parse_job_metadata(), _redact_build_parameters(), _service_key()

### Community 30 - "main.py"
Cohesion: 0.04
Nodes (27): Architect, AgentClient, Developer, SysAdmin, TaskBridge, get_aligner(), get_architect(), get_argocd_observer() (+19 more)

### Community 31 - "runtime.py"
Cohesion: 0.05
Nodes (32): invalidate_binding_cache(), collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), get_task_token_missing_counts() (+24 more)

### Community 32 - "typing"
Cohesion: 0.06
Nodes (17): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter (+9 more)

### Community 33 - "ref_react"
Cohesion: 0.07
Nodes (54): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), deleteNote(), extractLessons() (+46 more)

### Community 34 - "._process_with_llm"
Cohesion: 0.04
Nodes (10): _BatchContext, _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json() (+2 more)

### Community 35 - "cli-executor.js"
Cohesion: 0.07
Nodes (52): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+44 more)

### Community 36 - "ws-client.js"
Cohesion: 0.06
Nodes (50): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+42 more)

### Community 37 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 38 - "UserRecord"
Cohesion: 0.09
Nodes (20): _handle_view(), IAMValidationError, TeamMembershipClaim, normalize_vcs_username(), OnboardingInput, OnboardingResult, PreferencesInput, validate_display_name() (+12 more)

### Community 39 - "EventSidebar.tsx"
Cohesion: 0.08
Nodes (53): HeadhunterTodo, AgentRegistryEntry, JenkinsPendingItem, JiraMission, ContextMenu(), ContextMenuItem, ContextMenuProps, AgentGroups (+45 more)

### Community 40 - "types.py"
Cohesion: 0.06
Nodes (23): _extract_call_syntax(), reset_quota_registry(), _stale_reservation_ttl_s(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), LLMPort, LLMResponse (+15 more)

### Community 41 - "GeminiAdapter"
Cohesion: 0.07
Nodes (15): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_part_signature(), GeminiAdapter (+7 more)

### Community 43 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (5): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, TeamRecord, create_assistance_with_notify()

### Community 44 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 45 - "reconcile.py"
Cohesion: 0.07
Nodes (19): handler(), main(), setup_subreaper(), sanitize_redis_port(), _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry() (+11 more)

### Community 46 - "DashboardWSAdapter"
Cohesion: 0.11
Nodes (8): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _split_bindings(), _strip_expired_roles(), WSClientSession, get_cached_bindings()

### Community 47 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 49 - "useOpsControl"
Cohesion: 0.08
Nodes (40): AgentStreamCard(), AgentStreamCardProps, MessageCards(), Dashboard(), GridTile(), GridTileProps, TileType, InlineMarkdownViewer() (+32 more)

### Community 50 - "get_quota_registry"
Cohesion: 0.08
Nodes (20): Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, get_quota_registry(), acquire_raw_genai(), extract_genai_usage() (+12 more)

### Community 51 - "slack_onboarding.py"
Cohesion: 0.09
Nodes (20): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), register_iam_action_handlers(), _handle_action() (+12 more)

### Community 52 - "AgentRegistry"
Cohesion: 0.09
Nodes (5): AgentConnection, AgentRegistry, _build_prompt(), dispatch_to_agent(), send_cancel()

### Community 53 - "dispatch.py"
Cohesion: 0.08
Nodes (19): _check_security(), _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled() (+11 more)

### Community 54 - "JenkinsAdapter"
Cohesion: 0.06
Nodes (7): _annotation_replace(), BuildDetails, JenkinsAdapter, JenkinsPlatformPort, JobRunState, _strip_pipeline_annotations(), ViewScanResult

### Community 55 - "KnowledgeGraphStore"
Cohesion: 0.09
Nodes (9): _format_graph_context(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire(), KnowledgeGraphStore, _sanitize() (+1 more)

### Community 56 - "agent_ws_handler.py"
Cohesion: 0.10
Nodes (14): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _heartbeat() (+6 more)

### Community 57 - "formatter.py"
Cohesion: 0.07
Nodes (19): build_access_denied_home_view(), build_home_tab_view(), _context_line(), create_feedback_block(), _replace(), _format_attachments_summary(), format_event_summary(), format_plan_block() (+11 more)

### Community 58 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 59 - "ArchitectureGraph.tsx"
Cohesion: 0.07
Nodes (31): HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout(), ArchitectureGraph(), ArchitectureGraphInner() (+23 more)

### Community 60 - "Any"
Cohesion: 0.10
Nodes (7): spawn_event_namer_task(), _process_decision(), _PlanDecision, handle_approve(), handle_approve_sha(), handle_reject(), fallback_title()

### Community 61 - "SlackChannel"
Cohesion: 0.07
Nodes (4): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel

### Community 62 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.07
Nodes (5): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 63 - "observations_mgmt.py"
Cohesion: 0.06
Nodes (11): render_pdf(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report() (+3 more)

### Community 64 - "VcsPlatformPort"
Cohesion: 0.07
Nodes (6): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), VcsWorkItem, VcsPlatformPort

### Community 65 - "ClaudeAdapter"
Cohesion: 0.08
Nodes (6): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk

### Community 66 - "routes/timekeeper.py"
Cohesion: 0.07
Nodes (9): _assert_schedule_mutate(), create_schedule(), delete_schedule(), get_schedule(), list_schedules(), _load_brain_context(), refine_instructions(), toggle_schedule() (+1 more)

### Community 67 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 69 - "lifespan"
Cohesion: 0.06
Nodes (6): _patch_enum_fields(), set_incident_options(), set_oidc_adapter(), lifespan(), close_redis(), close_installation_manager()

### Community 70 - "normalize_email"
Cohesion: 0.12
Nodes (9): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache (+1 more)

### Community 71 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 73 - "CortexGraph.tsx"
Cohesion: 0.11
Nodes (24): eventColor(), getExecutiveNeurons(), getStructuralEdges(), DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes (+16 more)

### Community 74 - "jira.py"
Cohesion: 0.13
Nodes (11): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+3 more)

### Community 75 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 77 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 78 - "EventDrillDown.tsx"
Cohesion: 0.12
Nodes (23): getEventPulses(), BrainCore(), CortexDevPage(), CortexHeartbeat(), CortexHeartbeatProps, ensureKeyframes(), CortexLiveFeed(), CortexLiveFeedProps (+15 more)

### Community 80 - "Any"
Cohesion: 0.12
Nodes (4): _process_issue(), VcsContext, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 81 - "reports.py"
Cohesion: 0.10
Nodes (9): extract_requested_scope(), get_report(), list_reports(), _report_predicate(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa() (+1 more)

### Community 84 - "NightwatcherObserver"
Cohesion: 0.12
Nodes (4): ShiftReport, _append_user_turn(), NightwatcherObserver, _finalize_analysis_handover()

### Community 85 - ".replay_stashed_prompt"
Cohesion: 0.11
Nodes (7): _safe_stash(), _refresh_home(), claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt()

### Community 87 - "nightwatcher_tools.py"
Cohesion: 0.14
Nodes (14): PulseContext, ShiftIncident, ShiftInvestigation, extract_full_links(), execute_tool(), _handle_consult_deep_memory(), _handle_dispatch_investigation(), _handle_extend_incident() (+6 more)

### Community 88 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 89 - "nightwatcher.py"
Cohesion: 0.10
Nodes (11): _env_float(), _env_int(), build_extend_tool(), build_report_tool(), build_summary_tool(), _fallback_platform(), get_phase_tools(), _handle_declare_clusters() (+3 more)

### Community 90 - "StateWatcher"
Cohesion: 0.10
Nodes (3): _QueueEntry, StateWatcher, _Subscription

### Community 92 - "QuotaTracker"
Cohesion: 0.10
Nodes (5): get_quota_tracker(), _parse_ceiling_ratio(), QuotaPoolRegistry, _parse_priority_aging_sec(), QuotaTracker

### Community 93 - "approval_blocks.py"
Cohesion: 0.18
Nodes (14): build_approval_blocks(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata(), derive_slack_hmac_key() (+6 more)

### Community 95 - "resolve_slack_principal"
Cohesion: 0.12
Nodes (11): get_user_from_slack(), build_onboarding_home_tab_view(), admit_slack_user(), handle_app_home_opened(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event() (+3 more)

### Community 97 - "vcs_approval.py"
Cohesion: 0.14
Nodes (12): get_gitlab_auth(), normalize_gitlab_host(), ApprovalDriftResult, check_approval_sha_drift(), _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha(), is_stale_verification_gitlab_mirror() (+4 more)

### Community 98 - "useCortexData.ts"
Cohesion: 0.20
Nodes (23): getCognitiveGraph(), getCortexActivity(), getKGServiceDetail(), getKGServices(), getKnowledgeById(), getLessonById(), getMemory(), CortexPage() (+15 more)

### Community 101 - "ScheduleRepository"
Cohesion: 0.11
Nodes (3): ScheduledEvent, TimeKeeperObserver, ScheduleRepository

### Community 106 - "claude-guard.js"
Cohesion: 0.15
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 107 - "cli-setup.js"
Cohesion: 0.13
Nodes (20): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+12 more)

### Community 108 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 109 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 110 - "math"
Cohesion: 0.11
Nodes (8): _safe_seconds(), _auto_complete_step(), _canonical_role(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id(), safe_score(), strip_stabilization_wake_prefix()

### Community 111 - "_handle_wake_register"
Cohesion: 0.12
Nodes (4): _handle_wake_register(), consume_wake_task(), _dispatch_timeout_s(), get_task_token_mode()

### Community 113 - "slack_approvals.py"
Cohesion: 0.21
Nodes (11): build_writein_modal(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error(), split_approval_value() (+3 more)

### Community 115 - "NodeInspector.tsx"
Cohesion: 0.16
Nodes (17): getEvents(), ArchitectureEvent, ActivityStream(), EVENT_LABELS, EventItem(), EventItemProps, healthTone(), lastOperationSummary() (+9 more)

### Community 116 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 119 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 122 - "_sanitize_analysis_text"
Cohesion: 0.12
Nodes (9): _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail(), _strip_newlines(), _validate_analysis() (+1 more)

### Community 124 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (16): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+8 more)

### Community 126 - "slack_iam_blocks.py"
Cohesion: 0.27
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 132 - "cortex/types.ts"
Cohesion: 0.17
Nodes (14): EventSource, KGServiceEntity, CortexGraphProps, GraphLoaderProps, PulseTimelineProps, CognitiveGraphResponse, CortexHeartbeatMessage, FrictionIndicator (+6 more)

### Community 133 - "K8sNonceSecretAdapter"
Cohesion: 0.21
Nodes (3): _event_label_value(), K8sNonceSecretAdapter, _secret_name()

### Community 134 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 140 - "handlers_dispatch.py"
Cohesion: 0.16
Nodes (5): _consecutive_tpm_defers(), _get_event_role_conn(), _max_tpm_reserve_defers(), _resolve_escalation_scope(), _resolve_event_agent_conn()

### Community 141 - "github_app.py"
Cohesion: 0.14
Nodes (4): _find_pem_file(), get_github_auth(), is_shared_installation_manager(), reset_installation_manager()

### Community 145 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 146 - "IncidentAdapterPort"
Cohesion: 0.15
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 148 - "NeuronInfoPanel.tsx"
Cohesion: 0.24
Nodes (12): KGServiceDetail, asNumber(), asString(), asStringArray(), Badge(), describeNeuron(), Hdr(), NeuronInfoPanel() (+4 more)

### Community 149 - "usage-tracker.js"
Cohesion: 0.26
Nodes (10): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+2 more)

### Community 153 - "nightwatcher_prompt.py"
Cohesion: 0.20
Nodes (5): build_manifest_table(), build_report_iteration_prompt(), build_summary_prompt(), build_system_prompt(), extract_event_links()

### Community 155 - "cortex-constants.ts"
Cohesion: 0.18
Nodes (10): AGENTS, DOMAINS, HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS, PHASE_TOOL_PRIORITY, PHASES, StructuralEdge (+2 more)

### Community 157 - "adf_to_markdown"
Cohesion: 0.40
Nodes (8): _adf_to_text(), adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 159 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 160 - "knowledge_graph_api.py"
Cohesion: 0.31
Nodes (4): get_kg_store(), get_service_detail(), get_stats(), list_services()

### Community 161 - "CortexDevPage.tsx"
Cohesion: 0.36
Nodes (8): devQueryClient, MOCK_CORTEX_STATUS, MOCK_EVENT_ID, MOCK_NEURONS, MOCK_PULSE_BATCHES, MOCK_SHADOW, MOCK_THINKING, MOCK_WHISPERS

### Community 187 - "build_gate_context"
Cohesion: 0.33
Nodes (3): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len()

## Knowledge Gaps
- **99 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `LiveAPIAdapter`, `queue.py`, `tenant_http_helpers.py`, `ConversationTurn`, `brain.py`, `src/models.py`, `logging`, `EventDocument`, `slack.py`, `HeadhunterJira`, `auth.py`, `Brain`, `os`, `dashboard_ws.py`, `main.py`, `ConversationMessage`, `DashboardWSAdapter`, `KargoObserver`, `update_notebook_note`, `get_quota_registry`, `agent_ws_handler.py`, `observations_mgmt.py`, `routes/timekeeper.py`, `lifespan`, `jira.py`, `.start_event_loop`, `reports.py`, `NightwatcherObserver`, `nightwatcher_tools.py`, `nightwatcher.py`, `BrainSkillLoader`, `ScheduleRepository`, `PulseBatch`?**
  _High betweenness centrality (0.093) - this node is a cross-community bridge._
- **Are the 97 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 97 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.007467026885049061 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `queue.py`, `BrainIntrospectionPort`, `ConversationTurn`, `AgentSessionStore`, `brain.py`, `PrincipalContext`, `src/models.py`, `logging`, `EventDocument`, `slack.py`, `IdleTimeoutManager`, `os`, `._run_agent_task`, `dashboard_ws.py`, `._resolve_llm_params`, `main.py`, `._process_with_llm`, `ReconcileScheduler`, `DashboardWSAdapter`, `._detect_repetition_collapse`, `slack_onboarding.py`, `._escalation_blocked`, `lifespan`, `._close_and_broadcast`, `.start_event_loop`, `StateWatcher`, `BrainSkillLoader`, `PulseBatch`, `ReflexSearcher`, `JarvisPeerPort`?**
  _High betweenness centrality (0.055) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `client.ts` be split into smaller, more focused modules?**
  _Cohesion score 0.030908458057779326 - nodes in this community are weakly interconnected._
- **Why does `PrincipalContext` connect `PrincipalContext` to `queue.py`, `tenant_http_helpers.py`, `brain.py`, `iam/models.py`, `slack.py`, `auth.py`, `Brain`, `dashboard_ws.py`, `main.py`, `runtime.py`, `typing`, `UserRecord`, `IAMRepositoryPort`, `DashboardWSAdapter`, `slack_onboarding.py`, `observations_mgmt.py`, `routes/timekeeper.py`, `normalize_email`, `reports.py`, `resolve_slack_principal`?**
  _High betweenness centrality (0.041) - this node is a cross-community bridge._