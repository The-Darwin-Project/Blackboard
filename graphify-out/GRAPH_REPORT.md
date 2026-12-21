# Graph Report - Blackboard  (2026-12-21)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8218 nodes · 22362 edges · 228 communities (144 shown, 84 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1781 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `99b17670`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- typing
- is_tenancy_enforced
- PrincipalContext
- queue.py
- Brain
- main.py
- IAMError
- brain.py
- client.ts
- ref_react
- IAMDatabasePool
- iam/models.py
- iam.ts
- TurnBubble.tsx
- GitLabPlatform
- EventRepository
- slack.py
- EventSidebar.tsx
- credentials.js
- App.tsx
- tool_gates.py
- EventDocument
- useWorkspaceScope
- authz_tenancy.py
- IAMRepositoryPort
- GitHubPlatform
- LiveAPIAdapter
- Archivist
- ref_lucide_react
- api/types.ts
- cli-executor.js
- .start_event_loop
- ArchitectureGraph.tsx
- Headhunter
- jenkins-mcp.js
- BrainSkillLoader
- EventEvidence
- ReconcileScheduler
- _run
- Aligner
- GeminiAdapter
- TokenUsage
- KnowledgeGraphStore
- types.py
- nightwatcher_tools.py
- _BrainToolContext
- src/models.py
- ClaudeAdapter
- Any
- llm/__init__.py
- ToolContext
- KargoObserver
- ArchiveTenantFilter
- useCortexData.ts
- archive_models.py
- handlers_integration.py
- formatter.py
- DashboardWSAdapter
- AgentRegistry
- Any
- lifespan.py
- storage-recycler.js
- SlackChannel
- KubernetesSpawnHealthAdapter
- ws-client.js
- agent_ws_handler.py
- handlers_dispatch.py
- GraphLoader.tsx
- ConversationTurn
- archive_sweeper.py
- runTask
- ._poll_pr_feedback
- CortexPage.tsx
- VcsPlatformPort
- TokenMeter
- archive_rebuild_cursor.py
- graphMerge.ts
- CortexGraph.tsx
- NightwatcherObserver
- context_parts.py
- archive_cold_tier.py
- graphSync.ts
- BoolOutcome
- cache.py
- ChatInput.tsx
- archive_repo_pg.py
- TaskTokenRedisAdapter
- VectorStore
- .get_graph_data
- fileAttachments.ts
- StreamGrid.tsx
- slack_approvals.py
- state/ports.py
- TopologyRepository
- ArchiveAlertEvaluator
- SlackAccessGate
- archive_consumer.py
- ArchiveDatabasePool
- EphemeralProvisioner
- ArgoCDObserver
- JenkinsObserver
- jira.py
- FailureLedger
- llm_error_classifier.py
- _handle_wake_register
- attachments.py
- build
- JenkinsAdapter
- PulseBatch
- reconcile.py
- handlers_lookup.py
- HeadhunterJira
- QuotaTracker
- claude-guard.js
- ReflexSearcher
- ._github_poll_and_process
- ._publish_home_tab
- archive_item.py
- AsyncGitHubClient
- GitHubAppAuth
- ws_tenancy.py
- .fetch_context
- HeadhunterCircuitBreaker
- state.js
- topology_assembler.py
- handlers_cross_event.py
- graph/types.ts
- math
- slack_iam_blocks.py
- catalog-skills.js
- JarvisPeerPort
- .create_review_feedback_event
- ._process_candidates
- ._authorize_plan_decision
- SlackIamNotifier
- ArchiveUnavailableError
- ObservationRepository
- ShiftsPage.tsx
- archive_worker_status.py
- slack_signing.py
- OIDCKeyAdapter
- maintainers.py
- MultiInstallationManager
- JenkinsPlatformPort
- ._normalize_issue
- AgentSessionStore
- ScheduleCreateRequest
- HullLayerController.tsx
- NeuronInfoPanel.tsx
- ._connect
- ScheduleRepository
- ._poll_and_stage
- ._extract_context_flags
- evaluate_gates
- IdleTimeoutManager
- hashlib
- generate_map.py
- RegNonceSecretPort
- has_unevaluated_close_blocker
- process-group.js
- usage-tracker.js
- K8sNonceSecretAdapter
- ._cleanup_stale_events
- ._latest_bot_comment
- decay_cutoff_index
- AuthzCachePort
- archive_outage.py
- attachment_limits.py
- GitLabTokenAuth
- generate_event_title
- ._triage_and_build_evidence
- BrainLifecyclePort
- ArchiveReportWriter
- EventArchiveRepository
- compress_contents
- ConversationMessage
- TimeKeeperObserver
- adf_to_markdown
- event_to_markdown
- subreaper.py
- ._detect_repetition_collapse
- followup_context.py
- _compute_processed_up_to
- OIDCKeyPrewarmMiddleware
- dex_proxy
- _BatchContext
- ._current_binding_maps
- archive_tenant_sql.py
- _WSFrameFilter
- get_intermediate_tools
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
- `list_events()` --uses--> `ArchitectureEvent`  [INFERRED]
  src/routes/events.py → src/models.py
- `MetricsRepository` --uses--> `ArchitectureEvent`  [INFERRED]
  src/state/ports.py → src/models.py
- `DashboardWSAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/dashboard_ws.py → src/state/blackboard.py
- `LiveAPIAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/live_api_adapter.py → src/state/blackboard.py
- `Brain` --uses--> `BlackboardState`  [INFERRED]
  src/agents/brain.py → src/state/blackboard.py

## Import Cycles
- None detected.

## Communities (228 total, 84 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (21): _filter_journal_entries_for_caller(), get_report_client(), ArchitectureEvent, render_pdf(), delete_notebook_note(), NotePatchRequest, update_notebook_note(), build_obs_point_pred() (+13 more)

### Community 1 - "typing"
Cohesion: 0.02
Nodes (58): _annotation_replace(), _strip_pipeline_annotations(), _secret_name(), loads_dict(), _sanitize_lesson_text(), _get_static_maintainer_emails(), PlatformBreakerStatus, PlatformQueueItem (+50 more)

### Community 2 - "is_tenancy_enforced"
Cohesion: 0.02
Nodes (80): require_authenticated_if_enabled(), get_blackboard(), get_kg_store(), get_pulse_tracker(), can_view_tenant_item(), infer_tenant_stamp(), matches_active_scope_filter(), extract_requested_scope() (+72 more)

### Community 3 - "PrincipalContext"
Cohesion: 0.03
Nodes (72): _expired_principal(), _strip_expired_roles(), can_append_message(), can_approve_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket() (+64 more)

### Community 4 - "queue.py"
Cohesion: 0.02
Nodes (95): resolve_lesson_source_team_id(), redact_error_text(), get_token_meter(), can_override_domain(), can_rename_event(), get_archivist(), get_brain(), has_stateless_approver() (+87 more)

### Community 5 - "Brain"
Cohesion: 0.02
Nodes (11): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _sanitize_error_text(), DispatchMeta (+3 more)

### Community 6 - "main.py"
Cohesion: 0.02
Nodes (50): Architect, AgentClient, Developer, _check_security(), on_headhunter_done(), start_headhunter_task(), __getattr__(), set_incident_options() (+42 more)

### Community 7 - "IAMError"
Cohesion: 0.04
Nodes (55): require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), invalidate_binding_cache(), IAMError, IAMInternalError, get_iam_cache(), get_iam_notifier() (+47 more)

### Community 8 - "brain.py"
Cohesion: 0.03
Nodes (55): _batch_is_terminal_for_flush(), _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx() (+47 more)

### Community 9 - "client.ts"
Cohesion: 0.04
Nodes (97): ApiError, approveEvent(), bulkDeleteObservations(), createSchedule(), deleteObservation(), deleteSchedule(), exportObservations(), ExtractionResult (+89 more)

### Community 10 - "ref_react"
Cohesion: 0.04
Nodes (84): updateEventTitle(), AppConfig, CiContext, ConversationTurn, EventEvidence, TokenUsageDict, AgentStreamCard(), AgentStreamCardProps (+76 more)

### Community 11 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (49): IAMNotFoundError, TeamMembershipClaim, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins() (+41 more)

### Community 12 - "iam/models.py"
Cohesion: 0.05
Nodes (17): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError, IdpManagedError (+9 more)

### Community 13 - "iam.ts"
Cohesion: 0.08
Nodes (85): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+77 more)

### Community 14 - "TurnBubble.tsx"
Cohesion: 0.05
Nodes (69): enforceCasualDomain(), getReport(), getReports(), submitFeedback(), ReportFull, ReportMeta, ApprovalResolvedSummary(), ConversationFeed() (+61 more)

### Community 15 - "GitLabPlatform"
Cohesion: 0.05
Nodes (6): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 17 - "slack.py"
Cohesion: 0.05
Nodes (29): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), admit_slack_user(), _safe_stash() (+21 more)

### Community 18 - "EventSidebar.tsx"
Cohesion: 0.06
Nodes (68): closeEvent(), dispatchOpsError(), HeadhunterTodo, ActiveEvent, AgentRegistryEntry, DeferCountdownBar(), STATUS_COLORS, TICKET_COLORS (+60 more)

### Community 19 - "credentials.js"
Cohesion: 0.05
Nodes (72): buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner(), discoverInstallations(), findGoogleServiceAccountPath(), findPrivateKeyPath() (+64 more)

### Community 20 - "App.tsx"
Cohesion: 0.05
Nodes (61): dismissProposals(), EnhancementProposal, getConfig(), getFlowHistory(), getHandoffReports(), getLlmTelemetry(), getProposals(), getWSAuthFailureCallback() (+53 more)

### Community 21 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 22 - "EventDocument"
Cohesion: 0.03
Nodes (3): EventDocument, sweep_dangling_approvals(), extract_jira_context()

### Community 23 - "useWorkspaceScope"
Cohesion: 0.06
Nodes (64): getAgents(), getEvents(), getFlowMetrics(), getGraphData(), getIncidents(), getJiraMissions(), getKargoStages(), getRecentPulses() (+56 more)

### Community 24 - "authz_tenancy.py"
Cohesion: 0.06
Nodes (31): _degraded_allowed(), resolve_slack_followup_stamp(), can_slack_user_mutate_event(), resolve_slack_intake_stamp(), resolve_slack_target_channel(), resolve_chat_stamp(), resolve_followup_stamp(), _can_access() (+23 more)

### Community 25 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (14): register_iam_action_handlers(), _handle_action(), MemoryOnboardingMixin, DecisionOutcome, IAMRepositoryPort, IamNotifierPort, AssistanceRequestRecord, JoinRequestRecord (+6 more)

### Community 26 - "GitHubPlatform"
Cohesion: 0.04
Nodes (3): GitHubPlatform, _poll_one(), _poll_one()

### Community 27 - "LiveAPIAdapter"
Cohesion: 0.04
Nodes (5): _build_skill_refs(), _is_event_closed_or_missing(), _is_private_event(), LiveAPIAdapter, strip_stabilization_wake_prefix()

### Community 29 - "ref_lucide_react"
Cohesion: 0.06
Nodes (56): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), deleteNote(), ExtractedCorrection (+48 more)

### Community 30 - "api/types.ts"
Cohesion: 0.04
Nodes (58): submitApprovalDecision(), AdminSource, Agent, AppNode, ApprovalEffect, ApprovalOption, ApprovalResolution, AttachmentKind (+50 more)

### Community 31 - "cli-executor.js"
Cohesion: 0.07
Nodes (54): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+46 more)

### Community 32 - ".start_event_loop"
Cohesion: 0.04
Nodes (9): get_infra_notify(), set_flow_collector(), FlowSnapshot, _aggregate_wip_by_team(), FlowCollector, _norm_wip_team(), _QueueEntry, StateWatcher (+1 more)

### Community 33 - "ArchitectureGraph.tsx"
Cohesion: 0.05
Nodes (49): getClosedEvents(), ArchitectureEvent, ArgoCDOperation, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout() (+41 more)

### Community 34 - "Headhunter"
Cohesion: 0.05
Nodes (3): Headhunter, _maybe_refresh_snapshot(), HeadhunterOperationError

### Community 35 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 36 - "BrainSkillLoader"
Cohesion: 0.04
Nodes (4): BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort, BroadcastPort

### Community 37 - "EventEvidence"
Cohesion: 0.07
Nodes (25): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+17 more)

### Community 38 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 39 - "_run"
Cohesion: 0.08
Nodes (6): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 41 - "GeminiAdapter"
Cohesion: 0.07
Nodes (13): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _coerce_part(), _decode_sig_bytes(), _extract_part_signature(), GeminiAdapter, _is_empty_sig_carrier() (+5 more)

### Community 42 - "TokenUsage"
Cohesion: 0.07
Nodes (22): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, acquire_raw_genai(), extract_genai_usage() (+14 more)

### Community 43 - "KnowledgeGraphStore"
Cohesion: 0.08
Nodes (14): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire() (+6 more)

### Community 44 - "types.py"
Cohesion: 0.06
Nodes (23): _clone_part_with_text(), _extract_call_syntax(), _parse_drain_timeout(), _stale_reservation_ttl_s(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), LLMStreamInterChunkTimeoutError (+15 more)

### Community 45 - "nightwatcher_tools.py"
Cohesion: 0.07
Nodes (24): JiraIncidentAdapter, ShiftIncident, _env_float(), _env_int(), build_report_iteration_prompt(), build_summary_prompt(), extract_full_links(), build_extend_tool() (+16 more)

### Community 47 - "src/models.py"
Cohesion: 0.06
Nodes (21): ChatRequest, ChatResponse, EventInput, EventMetrics, FlowMetricsResponse, GraphEdge, GraphNode, HealthResponse (+13 more)

### Community 48 - "ClaudeAdapter"
Cohesion: 0.07
Nodes (8): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMPort, LLMResponse

### Community 49 - "Any"
Cohesion: 0.08
Nodes (7): spawn_event_namer_task(), get_user_from_slack(), handle_create_event_modal(), handle_darwin_command(), resolve_slack_principal(), _degraded(), fallback_title()

### Community 50 - "llm/__init__.py"
Cohesion: 0.08
Nodes (19): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), get_quota_tracker(), get_quota_registry() (+11 more)

### Community 51 - "ToolContext"
Cohesion: 0.08
Nodes (13): _alert_wrapper_retrigger(), handle_classify_event(), handle_defer_event(), handle_hold_watch(), handle_request_user_approval(), handle_wait_for_agent(), handle_wait_for_jarvis(), handle_wait_for_user() (+5 more)

### Community 52 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 53 - "ArchiveTenantFilter"
Cohesion: 0.06
Nodes (9): _indexed_at(), PgReportArchiveRepository, ensure_schema(), ArchiveTenantFilter, _is_break_glass(), matches_tenant_filter(), _norm_email(), tenant_sql_args() (+1 more)

### Community 54 - "useCortexData.ts"
Cohesion: 0.11
Nodes (38): getEventPulses(), CognitiveTopologyResponse, EventSource, TopologyEdge, TopologyNode, CortexGraphProps, CortexInspectorRail(), CortexInspectorRailProps (+30 more)

### Community 55 - "archive_models.py"
Cohesion: 0.10
Nodes (15): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+7 more)

### Community 56 - "handlers_integration.py"
Cohesion: 0.08
Nodes (22): _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller(), _is_positive_int() (+14 more)

### Community 57 - "formatter.py"
Cohesion: 0.07
Nodes (20): build_access_denied_home_view(), build_event_report_md(), build_home_tab_view(), _context_line(), create_feedback_block(), _replace(), _format_attachments_summary(), format_event_summary() (+12 more)

### Community 58 - "DashboardWSAdapter"
Cohesion: 0.13
Nodes (4): _cache_gen(), DashboardWSAdapter, _is_jwt_expired(), prompt_display_name()

### Community 59 - "AgentRegistry"
Cohesion: 0.10
Nodes (5): AgentConnection, AgentRegistry, _build_prompt(), dispatch_to_agent(), send_cancel()

### Community 60 - "Any"
Cohesion: 0.08
Nodes (7): _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _process_issue(), VcsContext, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 61 - "lifespan.py"
Cohesion: 0.08
Nodes (16): collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop(), init_iam_lifespan() (+8 more)

### Community 62 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 63 - "SlackChannel"
Cohesion: 0.07
Nodes (4): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel

### Community 64 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.07
Nodes (5): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 65 - "ws-client.js"
Cohesion: 0.09
Nodes (32): abortPendingWake(), buildRegisterPayload(), clearIdleTimer(), crypto, {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument }, { executeCLIStreaming, prepareResultsDir, is429Error }, { filterSkillsByRole, filterSkillsByMode, swapActiveRules, restoreAllSkills } (+24 more)

### Community 66 - "agent_ws_handler.py"
Cohesion: 0.11
Nodes (14): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _heartbeat() (+6 more)

### Community 67 - "handlers_dispatch.py"
Cohesion: 0.08
Nodes (14): _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent() (+6 more)

### Community 68 - "GraphLoader.tsx"
Cohesion: 0.12
Nodes (33): KnowledgeNodeAttributes, CortexGraph(), GraphLoader(), GraphLoaderProps, writeNodePosition(), CortexView, MergedGraphData, WorkingSetRefs (+25 more)

### Community 69 - "ConversationTurn"
Cohesion: 0.15
Nodes (26): emit_tool_result(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue(), handle_greenwave() (+18 more)

### Community 70 - "archive_sweeper.py"
Cohesion: 0.09
Nodes (9): cheap_candidates(), fetch_docs(), _get_many(), safe_doc_version(), relief_attempts(), ZsetKeysetCursor, _missing(), trim_index() (+1 more)

### Community 71 - "runTask"
Cohesion: 0.09
Nodes (36): is429Error(), { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync } (+28 more)

### Community 72 - "._poll_pr_feedback"
Cohesion: 0.06
Nodes (10): _bot_login(), _csv_env(), _consider(), _one(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts() (+2 more)

### Community 73 - "CortexPage.tsx"
Cohesion: 0.10
Nodes (35): getCortexActivity(), getEventReport(), getKnowledgeById(), getLessonById(), getMemory(), TopologyCommunity, InspectorRailTab, CortexPage() (+27 more)

### Community 74 - "VcsPlatformPort"
Cohesion: 0.07
Nodes (3): _get_canonical_or_alias(), VcsWorkItem, VcsPlatformPort

### Community 75 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 76 - "archive_rebuild_cursor.py"
Cohesion: 0.11
Nodes (13): is_valid_event_id(), clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep(), next_outage_backoff() (+5 more)

### Community 77 - "graphMerge.ts"
Cohesion: 0.10
Nodes (32): AGENTS, DOMAINS, eventColor(), getExecutiveNeurons(), getStructuralEdges(), HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS (+24 more)

### Community 78 - "CortexGraph.tsx"
Cohesion: 0.08
Nodes (19): SIGMA_SETTINGS, SIGMA_STYLE, DragAndEdgeHandler(), DragAndEdgeHandlerProps, probeWebGLAvailability(), navBtnStyle, NavigationControls(), NavigationControlsProps (+11 more)

### Community 79 - "NightwatcherObserver"
Cohesion: 0.09
Nodes (6): ShiftReport, _append_user_turn(), NightwatcherObserver, _finalize_analysis_handover(), _fallback_platform(), salvage_cluster_plan()

### Community 80 - "context_parts.py"
Cohesion: 0.10
Nodes (15): _apply_sibling_signature(), build_function_response(), build_single_function_response(), estimate_msg_tokens(), estimate_tokens(), extract_model_parts(), format_evidence_decay_reference(), _get_part_sig() (+7 more)

### Community 81 - "archive_cold_tier.py"
Cohesion: 0.10
Nodes (8): NegativeMissCache, cold_lookup(), ColdReadTier, _found(), lookup_event(), journal_event_ids(), prefetch_journal_stamps(), ColdLookupStatus

### Community 82 - "graphSync.ts"
Cohesion: 0.11
Nodes (27): DEFAULT_TYPE_BUDGET, KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron(), randomKnowledgeRingPosition(), rebuildMerge() (+19 more)

### Community 84 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 85 - "ChatInput.tsx"
Cohesion: 0.13
Nodes (24): createChatEvent(), TurnAttachment, AttachmentTray(), AttachmentTrayProps, formatBytes(), ChatInput(), ChatInputProps, Draft (+16 more)

### Community 86 - "archive_repo_pg.py"
Cohesion: 0.09
Nodes (6): ArchiveCorruptError, ColdLookupResult, build_upsert_args(), decode_event_doc(), PgEventArchiveRepository, sanitize_col()

### Community 87 - "TaskTokenRedisAdapter"
Cohesion: 0.13
Nodes (7): _decode(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 88 - "VectorStore"
Cohesion: 0.08
Nodes (3): _decode_cursor(), _encode_cursor(), VectorStore

### Community 89 - ".get_graph_data"
Cohesion: 0.07
Nodes (4): AppNode, TicketNode, calculate_health_from_argocd(), infer_node_type()

### Community 90 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 91 - "StreamGrid.tsx"
Cohesion: 0.13
Nodes (25): Dashboard(), GridTile(), GridTileProps, TileType, InlineMarkdownViewer(), EmptyState(), LayoutMode, StreamGrid() (+17 more)

### Community 92 - "slack_approvals.py"
Cohesion: 0.16
Nodes (18): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+10 more)

### Community 93 - "state/ports.py"
Cohesion: 0.08
Nodes (5): ApprovalCommitResult, EventType, CortexRepository, MetricsRepository, ReportArchiveRepository

### Community 94 - "TopologyRepository"
Cohesion: 0.07
Nodes (4): GraphResponse, Snapshot, TopologySnapshot, TopologyRepository

### Community 95 - "ArchiveAlertEvaluator"
Cohesion: 0.10
Nodes (5): default_redis_health(), ArchiveAlertEvaluator, IntervalGate, memory_ratio(), MemoryRelief

### Community 97 - "archive_consumer.py"
Cohesion: 0.10
Nodes (5): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, cold_tier_ready()

### Community 98 - "ArchiveDatabasePool"
Cohesion: 0.11
Nodes (6): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 102 - "jira.py"
Cohesion: 0.15
Nodes (10): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+2 more)

### Community 103 - "FailureLedger"
Cohesion: 0.10
Nodes (4): FailureLedger, is_oom(), is_transient(), LedgerReplayBuffer

### Community 104 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 105 - "_handle_wake_register"
Cohesion: 0.11
Nodes (4): _handle_wake_register(), consume_wake_task(), _dispatch_timeout_s(), TaskBridge

### Community 106 - "attachments.py"
Cohesion: 0.15
Nodes (12): _parse_ws_attachments(), TurnAttachment, AttachmentValidationError, is_credential_file(), sanitize_declared_mime(), synthesize_attachment_seed_text(), validate_image_attachment(), _validate_one() (+4 more)

### Community 107 - "build"
Cohesion: 0.11
Nodes (9): run_loop(), touch_health(), build(), _loop(), main(), _parse_interval(), touch_health(), SchemaGuard (+1 more)

### Community 109 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 110 - "reconcile.py"
Cohesion: 0.15
Nodes (11): sanitize_redis_port(), generate_phase_tool_map(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers() (+3 more)

### Community 111 - "handlers_lookup.py"
Cohesion: 0.10
Nodes (6): _safe_int(), _format_bounded_journal(), handle_lookup_journal(), IncidentAdapterPort, StateWatcherPort, PulseContext

### Community 113 - "QuotaTracker"
Cohesion: 0.11
Nodes (4): _parse_priority_aging_sec(), QuotaExhaustedError, QuotaTracker, RequestExceedsBurstError

### Community 114 - "claude-guard.js"
Cohesion: 0.14
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 116 - "._github_poll_and_process"
Cohesion: 0.13
Nodes (4): _on_gh_phase_b_settled(), _iref(), _try_queue_issue(), _on_gl_phase_b_settled()

### Community 117 - "._publish_home_tab"
Cohesion: 0.11
Nodes (7): build_onboarding_home_tab_view(), handle_app_home_opened(), handle_app_mention(), on_dm_message(), _refresh_home(), filter_slack_events_for_user(), get_all_team_slack_channels()

### Community 118 - "archive_item.py"
Cohesion: 0.16
Nodes (9): ArchiveItemProcessor, ItemResult, _raw_exceeds_limit(), _accepts_param(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1() (+1 more)

### Community 119 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 121 - "ws_tenancy.py"
Cohesion: 0.14
Nodes (6): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession

### Community 124 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 125 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 126 - "handlers_cross_event.py"
Cohesion: 0.16
Nodes (10): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), can_cross_event_mutate(), _check_cross_event(), _clean_part(), _event_source() (+2 more)

### Community 127 - "graph/types.ts"
Cohesion: 0.18
Nodes (15): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+7 more)

### Community 128 - "math"
Cohesion: 0.16
Nodes (9): _safe_seconds(), _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id() (+1 more)

### Community 129 - "slack_iam_blocks.py"
Cohesion: 0.23
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 130 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 135 - "._process_candidates"
Cohesion: 0.12
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 136 - "._authorize_plan_decision"
Cohesion: 0.18
Nodes (7): _process_decision(), _PlanDecision, handle_approve(), handle_approve_sha(), handle_reject(), ApprovalResolution, DecisionRequest

### Community 138 - "ArchiveUnavailableError"
Cohesion: 0.16
Nodes (6): canonical_digest(), stored_copy_matches(), ArchiveUnavailableError, report_key(), sanitize_archive_payload(), sanitize_text()

### Community 140 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (15): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+7 more)

### Community 141 - "archive_worker_status.py"
Cohesion: 0.21
Nodes (6): build_worker_status_payload(), _is_finite_num(), parse_worker_status(), sanitize_error_name(), publish_worker_status(), WorkerStatusReporter

### Community 142 - "slack_signing.py"
Cohesion: 0.26
Nodes (7): derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token(), verify_card_token(), verify_onboarding_token(), _verify_token()

### Community 144 - "maintainers.py"
Cohesion: 0.20
Nodes (7): _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 147 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 149 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 154 - "HullLayerController.tsx"
Cohesion: 0.22
Nodes (13): createCachedBucketHullComputer(), drawNebulaHull(), HullLayerController(), HullLayerControllerProps, traceHullPath(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid() (+5 more)

### Community 155 - "NeuronInfoPanel.tsx"
Cohesion: 0.21
Nodes (11): asNumber(), asString(), asStringArray(), Badge(), colorForType(), describeNeuron(), FALLBACK_COLORS, Hdr() (+3 more)

### Community 160 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 161 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 163 - "hashlib"
Cohesion: 0.27
Nodes (4): build_global_core_si(), compute_prefix_hashes(), sha8_json(), sha8_text()

### Community 164 - "generate_map.py"
Cohesion: 0.21
Nodes (5): _enumerate_gates(), _GateInfo, _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 166 - "has_unevaluated_close_blocker"
Cohesion: 0.20
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 167 - "process-group.js"
Cohesion: 0.35
Nodes (10): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn() (+2 more)

### Community 168 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 172 - "decay_cutoff_index"
Cohesion: 0.20
Nodes (4): conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 174 - "archive_outage.py"
Cohesion: 0.24
Nodes (4): is_archive_unavailable(), is_missing_schema(), is_saturated(), missing_schema_sqlstate()

### Community 175 - "attachment_limits.py"
Cohesion: 0.40
Nodes (7): _data_url(), enforce_event_attachment_budget(), _kind(), sanitize_attachment_filename(), _size(), strip_bidi_and_control(), _text_content()

### Community 179 - "generate_event_title"
Cohesion: 0.22
Nodes (3): generate_event_title(), get_adapter(), _get_semaphore()

### Community 186 - "compress_contents"
Cohesion: 0.32
Nodes (4): compress_contents(), _compress_single_msg_parts(), format_prune_notice(), prune_notice_count()

### Community 189 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 190 - "event_to_markdown"
Cohesion: 0.36
Nodes (3): _esc(), _esc_join(), event_to_markdown()

### Community 191 - "subreaper.py"
Cohesion: 0.38
Nodes (3): handler(), main(), setup_subreaper()

### Community 195 - "followup_context.py"
Cohesion: 0.48
Nodes (3): _age_str(), build_followup_context(), build_followup_turns()

### Community 197 - "_compute_processed_up_to"
Cohesion: 0.33
Nodes (3): _compute_processed_up_to(), _is_participant_turn(), _is_steering_turn()

## Knowledge Gaps
- **84 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `typing`, `is_tenancy_enforced`, `PrincipalContext`, `queue.py`, `Brain`, `main.py`, `brain.py`, `._authorize_plan_decision`, `slack.py`, `EventDocument`, `authz_tenancy.py`, `._validate_gitlab_ids`, `LiveAPIAdapter`, `ScheduleRepository`, `.start_event_loop`, `BrainSkillLoader`, `EventEvidence`, `TokenUsage`, `._cleanup_stale_events`, `nightwatcher_tools.py`, `src/models.py`, `generate_event_title`, `ArchiveReportWriter`, `DashboardWSAdapter`, `ConversationMessage`, `agent_ws_handler.py`, `ConversationTurn`, `archive_sweeper.py`, `archive_rebuild_cursor.py`, `NightwatcherObserver`, `archive_cold_tier.py`, `archive_repo_pg.py`, `.get_graph_data`, `state/ports.py`, `TopologyRepository`, `ArchiveAlertEvaluator`, `jira.py`, `attachments.py`, `build`, `handlers_lookup.py`, `HeadhunterJira`, `archive_item.py`, `ws_tenancy.py`?**
  _High betweenness centrality (0.122) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.007954822611208045 - nodes in this community are weakly interconnected._
- **Why does `EventDocument` connect `EventDocument` to `BlackboardState`, `typing`, `queue.py`, `Brain`, `brain.py`, `ArchiveUnavailableError`, `EventRepository`, `maintainers.py`, `tool_gates.py`, `ScheduleCreateRequest`, `Archivist`, `._extract_context_flags`, `hashlib`, `EventEvidence`, `src/models.py`, `ToolContext`, `archive_models.py`, `formatter.py`, `EventArchiveRepository`, `event_to_markdown`, `handlers_dispatch.py`, `VcsPlatformPort`, `archive_cold_tier.py`, `archive_repo_pg.py`, `.get_graph_data`, `state/ports.py`, `handlers_lookup.py`, `archive_item.py`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `typing` be split into smaller, more focused modules?**
  _Cohesion score 0.019589754721076623 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `PrincipalContext`, `JarvisPeerPort`, `queue.py`, `main.py`, `brain.py`, `maintainers.py`, `slack.py`, `AgentSessionStore`, `EventDocument`, `authz_tenancy.py`, `.start_event_loop`, `._extract_context_flags`, `IdleTimeoutManager`, `hashlib`, `BrainSkillLoader`, `EventEvidence`, `ReconcileScheduler`, `._cleanup_stale_events`, `src/models.py`, `._resolve_llm_params`, `DashboardWSAdapter`, `._detect_repetition_collapse`, `._is_rate_limit`, `ConversationTurn`, `._has_active_agent_task`, `._resolve_grounding_urls`, `.set_headhunter_close_signal`, `state/ports.py`, `attachments.py`, `PulseBatch`, `ReflexSearcher`, `ws_tenancy.py`?**
  _High betweenness centrality (0.042) - this node is a cross-community bridge._