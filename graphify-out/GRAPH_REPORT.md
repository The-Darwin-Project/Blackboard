# Graph Report - Blackboard  (2026-12-20)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8093 nodes · 22003 edges · 234 communities (131 shown, 103 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1750 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `2653558b`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- brain.py
- types.py
- tenant_http_helpers.py
- PrincipalContext
- queue.py
- client.ts
- WorkspaceInspector.tsx
- dashboard_ws.py
- IAMDatabasePool
- resolve_principal_from_user
- Archivist
- iam.ts
- main.py
- os
- nightwatcher_tools.py
- App.tsx
- Brain
- asyncio
- useWorkspaceScope
- ._run_agent_task
- credentials.js
- prompt_sanitize.py
- api/types.ts
- EventRepository
- EventSidebar.tsx
- tool_gates.py
- slack_onboarding.py
- AssistanceRequestRecord
- IAMNotFoundError
- GitLabPlatform
- BrainSkillLoader
- GitHubPlatform
- EventDocument
- ws-client.js
- TurnBubble.tsx
- EventEvidence
- iam_teams.py
- jenkins-mcp.js
- cli-executor.js
- Any
- routes/timekeeper.py
- GitHubAppAuth
- ArchitectureGraph.tsx
- Headhunter
- ._process_with_llm
- ZsetKeysetCursor
- CortexPage.tsx
- dispatch.py
- cognitive_graph.py
- AgentRegistry
- BoolOutcome
- KnowledgeGraphStore
- VcsPlatformPort
- ReconcileScheduler
- formatter.py
- StreamGrid.tsx
- _BrainToolContext
- ._get
- ._drain_platform_phase_ab
- KargoObserver
- agent_ws_handler.py
- DashboardWSAdapter
- archive_models.py
- handlers_integration.py
- reconcile.py
- binding_resolver.py
- storage-recycler.js
- archive_repo_memory.py
- graphMerge.ts
- ToolContext
- cortex/types.ts
- IAMRepositoryPort
- archive_item.py
- EscalationRepository
- AgentClient
- .start_event_loop
- ConversationTurn
- ClaudeAdapter
- TaskTokenRedisAdapter
- LiveAPIAdapter
- jenkins_observer.py
- _run
- useTimeKeeper.ts
- ArchiveDatabasePool
- sanitize_untrusted_line
- cache.py
- observations_mgmt.py
- CortexGraph.tsx
- TokenMeter
- fileAttachments.ts
- ._poll_pr_feedback
- json
- KubernetesSpawnHealthAdapter
- EphemeralProvisioner
- ._register_handlers
- ArgoCDObserver
- archive_consumer.py
- graphSync.ts
- JenkinsObserver
- TopologyRepository
- llm_error_classifier.py
- cli-setup.js
- SlackAccessGate
- archive_cold_tier.py
- NeuronInfoPanel.tsx
- PulseBatch
- TaskTokenPort
- start_headhunter_task
- JenkinsAdapter
- ReflexSearcher
- is_tenancy_enforced
- ._get_client_for_repo
- IdleTimeoutManager
- ._authorize_plan_decision
- claude-guard.js
- state.js
- topology_assembler.py
- slack.py
- handle_report_incident
- build_onboarding_cta_blocks
- SlackIamNotifier
- HeadhunterCircuitBreaker
- slack_iam_blocks.py
- catalog-skills.js
- ._process_message
- ._emit_executive_pulse
- JarvisPeerPort
- handle_message_agent
- schema.py
- ObservationRepository
- ShiftsPage.tsx
- JenkinsPlatformPort
- JiraIncidentAdapter
- RegNonceSecretPort
- OIDCKeyAdapter
- maintainers.py
- NightwatcherObserver
- dataclasses
- archivist_worker.py
- Aligner
- ._cleanup_stale_events
- RedisClient
- ._connect
- handlers_planning.py
- .poll_review_feedback_all_installations
- HeadhunterJira
- ._process_candidates
- ScheduleRepository
- _report_filters
- GraphLoader.tsx
- ._poll_and_stage
- FilterRule
- evaluate_gates
- ArchitectureEvent
- HullLayerController.tsx
- format_jira_for_llm
- clear_deep
- usage-tracker.js
- ._latest_bot_comment
- tenant_tail.py
- FlowCollector
- attachment_limits.py
- GitLabTokenAuth
- adf_to_markdown
- has_unevaluated_close_blocker
- SchemaGuard
- K8sNonceSecretAdapter
- _get_canonical_or_alias
- BrainLifecyclePort
- ArchiveReportWriter
- ._create_system_review_event
- ._triage_and_build_evidence
- ConversationMessage
- TimeKeeperObserver
- list_failed_stages
- ._detect_repetition_collapse
- update_notebook_note
- llm_stats
- PgReportArchiveRepository
- CortexRepository
- _compute_processed_up_to
- build
- OIDCKeyPrewarmMiddleware
- list_incidents
- decay_cutoff_index
- dex_proxy
- handle_recall_pruned_turns
- archive_schema.py
- conversation_has_decayed_turns
- delete_notebook_note
- archive_tenant_sql.py
- get_intermediate_tools
- websocket_endpoint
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

## Communities (234 total, 103 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (9): _filter_journal_entries_for_caller(), GraphNode, GraphResponse, TicketNode, get_topology(), list_services(), BlackboardState, _match() (+1 more)

### Community 1 - "brain.py"
Cohesion: 0.03
Nodes (35): _extract_accepted_phase(), _is_close_phase_fc(), can_transition_to_close(), AppNode, ApprovalCommitResult, ApprovalOption, EventInput, EventType (+27 more)

### Community 2 - "types.py"
Cohesion: 0.03
Nodes (51): estimate_content_tokens(), _walk(), _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes() (+43 more)

### Community 3 - "tenant_http_helpers.py"
Cohesion: 0.03
Nodes (56): require_authenticated_if_enabled(), can_view_tenant_item(), matches_active_scope_filter(), extract_requested_scope(), _is_external_d8_request(), _renew_if_valid_path(), require_tenant_read(), resolve_d8_optional_caller() (+48 more)

### Community 4 - "PrincipalContext"
Cohesion: 0.04
Nodes (53): resolve_principal(), is_effective_iam_active(), require_iam_enabled(), require_platform_admin(), AdminGuardrailError, IAMError, IAMInternalError, IdpManagedError (+45 more)

### Community 5 - "queue.py"
Cohesion: 0.03
Nodes (71): resolve_lesson_source_team_id(), get_token_meter(), get_archivist(), _aligner_candidates(), aligner_pending_items(), apply_lessons(), ApproveRequest, _archive_external() (+63 more)

### Community 6 - "client.ts"
Cohesion: 0.03
Nodes (109): ApiError, applyLessons(), approveEvent(), bulkDeleteObservations(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge() (+101 more)

### Community 7 - "WorkspaceInspector.tsx"
Cohesion: 0.04
Nodes (94): getReport(), getReports(), updateEventTitle(), ActiveEvent, ConversationTurn, EventEvidence, ReportFull, ReportMeta (+86 more)

### Community 8 - "dashboard_ws.py"
Cohesion: 0.04
Nodes (45): _parse_ws_attachments(), can_append_message(), prompt_display_name(), require_obs_admin(), _degraded_allowed(), resolve_slack_followup_stamp(), resolve_chat_stamp(), resolve_followup_stamp() (+37 more)

### Community 9 - "IAMDatabasePool"
Cohesion: 0.05
Nodes (50): DuplicatePendingRequestError, TeamMembershipClaim, IAMDatabasePool, _init_conn(), validate_membership_change(), append_audit_log(), count_pending_inbox(), list_audit_log() (+42 more)

### Community 10 - "resolve_principal_from_user"
Cohesion: 0.03
Nodes (45): can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_auth_enabled() (+37 more)

### Community 11 - "Archivist"
Cohesion: 0.04
Nodes (4): Archivist, _decode_cursor(), _encode_cursor(), VectorStore

### Community 12 - "iam.ts"
Cohesion: 0.08
Nodes (85): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+77 more)

### Community 13 - "main.py"
Cohesion: 0.03
Nodes (40): _patch_enum_fields(), set_incident_options(), TaskBridge, set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner() (+32 more)

### Community 14 - "os"
Cohesion: 0.04
Nodes (28): _event_label_value(), _secret_name(), _get_static_maintainer_emails(), PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot, _safe_int(), resolve_dsn() (+20 more)

### Community 15 - "nightwatcher_tools.py"
Cohesion: 0.04
Nodes (42): PulseContext, ChatRequest, ChatResponse, EventMetrics, JenkinsPendingItem, Metrics, PendingAnomaly, ReportMeta (+34 more)

### Community 16 - "App.tsx"
Cohesion: 0.04
Nodes (69): getConfig(), getWSAuthFailureCallback(), Incident, notifyOnboardingRequired(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback() (+61 more)

### Community 18 - "asyncio"
Cohesion: 0.04
Nodes (33): _sanitize_lesson_text(), _recall_hits_to_pulses(), _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship (+25 more)

### Community 19 - "useWorkspaceScope"
Cohesion: 0.05
Nodes (73): getActiveEvents(), getClosedEvents(), getEventDocument(), getEventObservations(), getEvents(), getFlowMetrics(), getGlobalObservations(), getGraphData() (+65 more)

### Community 20 - "._run_agent_task"
Cohesion: 0.04
Nodes (15): on_huddle(), on_progress(), on_huddle(), on_progress(), _event_token_tenant(), _is_automated_nudge(), _is_external_input_turn(), _sanitize_error_text() (+7 more)

### Community 21 - "credentials.js"
Cohesion: 0.05
Nodes (78): removeAgyMcpServer(), removeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner() (+70 more)

### Community 22 - "prompt_sanitize.py"
Cohesion: 0.04
Nodes (37): _close_unanswered_fc(), _contents_have_pruned_or_decayed(), _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), contents_have_pruned_or_decayed() (+29 more)

### Community 23 - "api/types.ts"
Cohesion: 0.04
Nodes (73): createChatEvent(), getFlowHistory(), getLlmTelemetry(), AdminSource, Agent, AppNode, ApprovalEffect, AttachmentKind (+65 more)

### Community 25 - "EventSidebar.tsx"
Cohesion: 0.05
Nodes (68): getAlignerPending(), getHeadhunterPending(), getHeadhunterStatus(), getJenkinsPending(), getWaitingApprovalEvents(), headhunterItemAction(), HeadhunterItemActionPayload, HeadhunterTodo (+60 more)

### Community 26 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 27 - "slack_onboarding.py"
Cohesion: 0.06
Nodes (37): build_writein_modal(), _derive_writein_hmac_key(), sign_writein_metadata(), verify_writein_metadata(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields() (+29 more)

### Community 28 - "AssistanceRequestRecord"
Cohesion: 0.06
Nodes (14): MemoryOnboardingMixin, DecisionOutcome, OnboardingInput, OnboardingResult, PreferencesInput, IamNotifierPort, IAMOnboardingPort, AssistanceRequestRecord (+6 more)

### Community 29 - "IAMNotFoundError"
Cohesion: 0.06
Nodes (11): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, IAMNotFoundError, ResourceAlreadyBoundError, IamAuditRecord (+3 more)

### Community 30 - "GitLabPlatform"
Cohesion: 0.05
Nodes (4): _get_allowed_mention_authors(), GitLabPlatform, _parse_ts_epoch(), _valid_positive_int()

### Community 31 - "BrainSkillLoader"
Cohesion: 0.04
Nodes (5): _parse_positive_int_env(), BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort, BroadcastPort

### Community 32 - "GitHubPlatform"
Cohesion: 0.05
Nodes (3): GitHubPlatform, _add_fail(), _poll_one()

### Community 34 - "ws-client.js"
Cohesion: 0.06
Nodes (51): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+43 more)

### Community 35 - "TurnBubble.tsx"
Cohesion: 0.07
Nodes (45): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), submitFeedback(), ApprovalResolution, MessageStatus, ApprovalResolvedSummary() (+37 more)

### Community 36 - "EventEvidence"
Cohesion: 0.07
Nodes (6): spawn_event_namer_task(), SlackChannel, resolve_slack_intake_stamp(), EventEvidence, _create_followup(), fallback_title()

### Community 37 - "iam_teams.py"
Cohesion: 0.06
Nodes (26): invalidate_binding_cache(), collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop() (+18 more)

### Community 38 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 39 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 40 - "Any"
Cohesion: 0.06
Nodes (24): _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _collect_turn_overlay_part(), _extract_accepted_domain() (+16 more)

### Community 41 - "routes/timekeeper.py"
Cohesion: 0.05
Nodes (13): UserContext, RefineRequest, RefineResponse, ScheduleCreateRequest, _assert_schedule_mutate(), create_schedule(), delete_schedule(), get_schedule() (+5 more)

### Community 42 - "GitHubAppAuth"
Cohesion: 0.05
Nodes (8): AsyncGitHubClient, _find_pem_file(), GitHubAppAuth, _handle_rate_limit(), MultiInstallationManager, _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 43 - "ArchitectureGraph.tsx"
Cohesion: 0.05
Nodes (46): ArchitectureEvent, ArgoCDOperation, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout() (+38 more)

### Community 44 - "Headhunter"
Cohesion: 0.06
Nodes (4): Headhunter, VcsContext, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 45 - "._process_with_llm"
Cohesion: 0.04
Nodes (10): _batch_is_terminal_for_flush(), _BatchContext, compute_dispatch_backpressure(), ContextFlags, _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), _safe_int_env() (+2 more)

### Community 46 - "ZsetKeysetCursor"
Cohesion: 0.06
Nodes (11): ArchiveAlertEvaluator, IntervalGate, MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), safe_doc_version(), ZsetKeysetCursor (+3 more)

### Community 47 - "CortexPage.tsx"
Cohesion: 0.08
Nodes (51): dismissProposals(), EnhancementProposal, getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getHandoffReports(), getKnowledgeById(), getMemory() (+43 more)

### Community 48 - "dispatch.py"
Cohesion: 0.06
Nodes (19): _check_security(), _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), __getattr__() (+11 more)

### Community 49 - "cognitive_graph.py"
Cohesion: 0.07
Nodes (25): get_blackboard(), get_kg_store(), get_pulse_tracker(), scrub_kg_graph_for_tenant(), dismiss_proposals(), DismissRequest, _filter_cortex_records(), _filter_pulse_batches() (+17 more)

### Community 50 - "AgentRegistry"
Cohesion: 0.08
Nodes (7): AgentConnection, AgentRegistry, _build_prompt(), consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent(), send_cancel()

### Community 52 - "KnowledgeGraphStore"
Cohesion: 0.08
Nodes (13): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire() (+5 more)

### Community 53 - "VcsPlatformPort"
Cohesion: 0.06
Nodes (3): HeadhunterOperationError, VcsWorkItem, VcsPlatformPort

### Community 54 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 55 - "formatter.py"
Cohesion: 0.06
Nodes (22): build_access_denied_home_view(), build_event_report_md(), build_home_tab_view(), _context_line(), create_feedback_block(), extract_tables(), _replace(), _format_attachments_summary() (+14 more)

### Community 56 - "StreamGrid.tsx"
Cohesion: 0.08
Nodes (40): AgentStreamCard(), AgentStreamCardProps, MessageCards(), Dashboard(), GridTile(), GridTileProps, TileType, InlineMarkdownViewer() (+32 more)

### Community 59 - "._drain_platform_phase_ab"
Cohesion: 0.07
Nodes (10): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue(), _try_queue_issue() (+2 more)

### Community 60 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 61 - "agent_ws_handler.py"
Cohesion: 0.10
Nodes (18): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler() (+10 more)

### Community 62 - "DashboardWSAdapter"
Cohesion: 0.12
Nodes (5): DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _split_bindings(), _strip_expired_roles()

### Community 63 - "archive_models.py"
Cohesion: 0.08
Nodes (12): canonical_digest(), stored_copy_matches(), ArchiveCorruptError, _as_dict(), build_summary_json(), dedup_turn_images(), _evidence(), _first_image_index() (+4 more)

### Community 64 - "handlers_integration.py"
Cohesion: 0.08
Nodes (21): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+13 more)

### Community 65 - "reconcile.py"
Cohesion: 0.08
Nodes (16): sanitize_redis_port(), _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay(), _build_redis_client() (+8 more)

### Community 66 - "binding_resolver.py"
Cohesion: 0.08
Nodes (20): _cache_gen(), BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, _BindingSnapshot (+12 more)

### Community 67 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 68 - "archive_repo_memory.py"
Cohesion: 0.09
Nodes (10): keyset_rows(), OutageSwitch, ArchiveUnavailableError, InMemoryEventArchiveRepository, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key() (+2 more)

### Community 69 - "graphMerge.ts"
Cohesion: 0.10
Nodes (35): getExecutiveNeurons(), getStructuralEdges(), buildMergedGraphData(), EXEC_TYPES, formatCommunityLabel(), getNeuronSize(), MergedEdge, MergedNode (+27 more)

### Community 70 - "ToolContext"
Cohesion: 0.08
Nodes (10): _consecutive_tpm_defers(), handle_select_agent(), _max_tpm_reserve_defers(), handle_classify_event(), handle_defer_event(), handle_hold_watch(), handle_request_user_approval(), handle_wait_for_jarvis() (+2 more)

### Community 71 - "cortex/types.ts"
Cohesion: 0.11
Nodes (33): getEventPulses(), EventSource, TopologyEdge, TopologyNode, CortexInspectorRail(), CortexInspectorRailProps, TABS, CortexLiveFeed() (+25 more)

### Community 72 - "IAMRepositoryPort"
Cohesion: 0.06
Nodes (4): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, TeamRecord

### Community 73 - "archive_item.py"
Cohesion: 0.09
Nodes (11): FailureLedger, is_oom(), is_transient(), ArchiveItemProcessor, ItemResult, _accepts_raw_sha1(), raw_sha1(), stale_copy_matches() (+3 more)

### Community 74 - "EscalationRepository"
Cohesion: 0.07
Nodes (8): ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email(), tenant_sql_args(), EscalationRepository, ReportArchiveRepository

### Community 75 - "AgentClient"
Cohesion: 0.07
Nodes (4): Architect, AgentClient, Developer, SysAdmin

### Community 76 - ".start_event_loop"
Cohesion: 0.07
Nodes (5): get_infra_notify(), set_flow_collector(), _QueueEntry, StateWatcher, _Subscription

### Community 77 - "ConversationTurn"
Cohesion: 0.15
Nodes (27): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _emit_undelivered_tool_result(), handle_ask_release_ai(), handle_comment_jira_issue() (+19 more)

### Community 78 - "ClaudeAdapter"
Cohesion: 0.08
Nodes (5): ClaudeAdapter, LLMChunk, get_event_flow(), delta(), get_flow_history()

### Community 79 - "TaskTokenRedisAdapter"
Cohesion: 0.12
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 81 - "jenkins_observer.py"
Cohesion: 0.08
Nodes (13): _annotation_replace(), _strip_pipeline_annotations(), _clamp_confidence(), _env_flag(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text() (+5 more)

### Community 83 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 84 - "ArchiveDatabasePool"
Cohesion: 0.08
Nodes (7): ArchiveBreaker, in_bulk_read(), is_soft_failure(), is_saturated(), ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 85 - "sanitize_untrusted_line"
Cohesion: 0.12
Nodes (20): _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block(), build_operational_briefing(), _build_related_block() (+12 more)

### Community 86 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 87 - "observations_mgmt.py"
Cohesion: 0.09
Nodes (11): render_pdf(), build_obs_point_pred(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report() (+3 more)

### Community 88 - "CortexGraph.tsx"
Cohesion: 0.10
Nodes (19): CognitiveTopologyResponse, CortexGraph(), CortexGraphProps, SIGMA_SETTINGS, SIGMA_STYLE, DragAndEdgeHandler(), DragAndEdgeHandlerProps, MergeGraphInput (+11 more)

### Community 89 - "TokenMeter"
Cohesion: 0.08
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 90 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 91 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 92 - "json"
Cohesion: 0.11
Nodes (12): _parse_job_metadata(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json(), sha8_text(), _load_name_mapping(), _is_finite_num() (+4 more)

### Community 93 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.10
Nodes (3): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnPollResult

### Community 95 - "._register_handlers"
Cohesion: 0.12
Nodes (12): admit_slack_user(), _safe_stash(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), on_dm_message(), claim_stash() (+4 more)

### Community 97 - "archive_consumer.py"
Cohesion: 0.10
Nodes (5): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, cold_tier_ready()

### Community 98 - "graphSync.ts"
Cohesion: 0.15
Nodes (22): eventColor(), DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel() (+14 more)

### Community 100 - "TopologyRepository"
Cohesion: 0.08
Nodes (3): Snapshot, TopologySnapshot, TopologyRepository

### Community 101 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 102 - "cli-setup.js"
Cohesion: 0.12
Nodes (24): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+16 more)

### Community 104 - "archive_cold_tier.py"
Cohesion: 0.12
Nodes (9): cold_lookup(), _found(), is_valid_event_id(), journal_event_ids(), lookup_event(), prefetch_journal_stamps(), _uses_tri_state(), ColdLookupResult (+1 more)

### Community 105 - "NeuronInfoPanel.tsx"
Cohesion: 0.10
Nodes (21): AGENTS, DOMAINS, HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS, PHASE_TOOL_PRIORITY, PHASES, StructuralEdge (+13 more)

### Community 106 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 107 - "TaskTokenPort"
Cohesion: 0.10
Nodes (4): _restore_reg_nonce_quietly(), _validate_register_credentials(), TaskTokenClaims, TaskTokenPort

### Community 110 - "ReflexSearcher"
Cohesion: 0.09
Nodes (3): _cancel_reflex_searcher(), ReflexSearcher, SentenceChunker

### Community 111 - "is_tenancy_enforced"
Cohesion: 0.13
Nodes (9): get_user_from_slack(), handle_app_home_opened(), _refresh_home(), can_slack_user_mutate_event(), filter_slack_events_for_user(), resolve_slack_principal(), _degraded(), resolve_slack_target_channel() (+1 more)

### Community 114 - "._authorize_plan_decision"
Cohesion: 0.18
Nodes (10): build_approval_blocks(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), _process_decision(), handle_approve(), handle_approve_sha(), handle_reject() (+2 more)

### Community 115 - "claude-guard.js"
Cohesion: 0.15
Nodes (16): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+8 more)

### Community 116 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 117 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 118 - "slack.py"
Cohesion: 0.13
Nodes (6): table_block_to_code_block(), _PlanDecision, _mask_email(), _age_str(), build_followup_context(), build_followup_turns()

### Community 119 - "handle_report_incident"
Cohesion: 0.11
Nodes (6): handle_report_incident(), _resolve_escalation_scope(), handle_search_open_incidents(), handle_respond_to_jarvis(), IncidentAdapterPort, StateWatcherPort

### Community 120 - "build_onboarding_cta_blocks"
Cohesion: 0.16
Nodes (7): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt()

### Community 123 - "slack_iam_blocks.py"
Cohesion: 0.23
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 124 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 126 - "._emit_executive_pulse"
Cohesion: 0.12
Nodes (4): _buffer_recall_pulses(), _drain_recall_pulses(), _init_tool_names(), _strip_tool_names()

### Community 128 - "handle_message_agent"
Cohesion: 0.16
Nodes (7): _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), _resolve_event_agent_conn(), _sticky_work_style(), handle_wait_for_agent()

### Community 129 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 131 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (15): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+7 more)

### Community 132 - "JenkinsPlatformPort"
Cohesion: 0.12
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 134 - "RegNonceSecretPort"
Cohesion: 0.12
Nodes (3): RegNonceSecretPort, DispatchMetrics, SpawnHealthPort

### Community 136 - "maintainers.py"
Cohesion: 0.20
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 139 - "archivist_worker.py"
Cohesion: 0.20
Nodes (7): handler(), main(), setup_subreaper(), _loop(), main(), touch_health(), redis_selftest()

### Community 141 - "._cleanup_stale_events"
Cohesion: 0.13
Nodes (6): _clear_recall_emitted(), _clear_recall_pulses(), _has_non_user_turns(), _is_seed_turn(), _with_recall_cleanup(), wrapper()

### Community 147 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 150 - "._process_candidates"
Cohesion: 0.15
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 152 - "_report_filters"
Cohesion: 0.19
Nodes (6): list_reports(), _report_filters(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa()

### Community 153 - "GraphLoader.tsx"
Cohesion: 0.27
Nodes (8): GraphLoader(), GraphLoaderProps, CortexView, MergedGraphData, createLensAnimator(), DEFAULT_LENS_DURATION_MS, dimHexColor(), STAGE_BG_HEX

### Community 156 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 158 - "HullLayerController.tsx"
Cohesion: 0.27
Nodes (11): drawNebulaHull(), HullLayerController(), HullLayerControllerProps, traceHullPath(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), generateNebulaParticles() (+3 more)

### Community 162 - "clear_deep"
Cohesion: 0.20
Nodes (4): clear_deep(), safe_cold_get(), _one(), rebuild_streams()

### Community 163 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 165 - "tenant_tail.py"
Cohesion: 0.29
Nodes (6): can_cross_event_mutate(), _check_cross_event(), _clean_part(), _event_source(), format_tenant_overlay(), _same_private_owner()

### Community 167 - "attachment_limits.py"
Cohesion: 0.36
Nodes (7): _data_url(), _kind(), sanitize_attachment_filename(), sanitize_declared_mime(), _size(), strip_bidi_and_control(), _text_content()

### Community 169 - "adf_to_markdown"
Cohesion: 0.40
Nodes (8): _adf_to_text(), adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 172 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 185 - "list_failed_stages"
Cohesion: 0.25
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 196 - "_compute_processed_up_to"
Cohesion: 0.33
Nodes (3): _compute_processed_up_to(), _is_participant_turn(), _is_steering_turn()

### Community 205 - "handle_recall_pruned_turns"
Cohesion: 0.50
Nodes (3): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int()

## Knowledge Gaps
- **103 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `brain.py`, `tenant_http_helpers.py`, `queue.py`, `dashboard_ws.py`, `resolve_principal_from_user`, `main.py`, `os`, `nightwatcher_tools.py`, `._validate_gitlab_ids`, `Brain`, `asyncio`, `HeadhunterJira`, `prompt_sanitize.py`, `ScheduleRepository`, `_report_filters`, `ArchitectureEvent`, `BrainSkillLoader`, `EventDocument`, `clear_deep`, `EventEvidence`, `Any`, `routes/timekeeper.py`, `ZsetKeysetCursor`, `cognitive_graph.py`, `ArchiveReportWriter`, `ConversationMessage`, `agent_ws_handler.py`, `DashboardWSAdapter`, `update_notebook_note`, `reconcile.py`, `build`, `archive_item.py`, `ConversationTurn`, `._downsample_snapshots`, `LiveAPIAdapter`, `jenkins_observer.py`, `delete_notebook_note`, `sanitize_untrusted_line`, `.get_events_for_service`, `observations_mgmt.py`, `archive_consumer.py`, `TopologyRepository`, `archive_cold_tier.py`, `._authorize_plan_decision`, `slack.py`?**
  _High betweenness centrality (0.130) - this node is a cross-community bridge._
- **Are the 111 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 111 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.008800686453543377 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `brain.py`, `PrincipalContext`, `dashboard_ws.py`, `resolve_principal_from_user`, `._cleanup_stale_events`, `main.py`, `asyncio`, `._run_agent_task`, `BrainSkillLoader`, `EventDocument`, `EventEvidence`, `FlowCollector`, `Any`, `._resolve_llm_params`, `._process_with_llm`, `dispatch.py`, `ReconcileScheduler`, `._detect_repetition_collapse`, `agent_ws_handler.py`, `DashboardWSAdapter`, `.start_event_loop`, `ConversationTurn`, `PulseBatch`, `ReflexSearcher`, `IdleTimeoutManager`, `slack.py`, `._emit_executive_pulse`, `JarvisPeerPort`?**
  _High betweenness centrality (0.057) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `brain.py` be split into smaller, more focused modules?**
  _Cohesion score 0.02843124075816642 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `handle_message_agent`, `brain.py`, `BlackboardState`, `queue.py`, `dashboard_ws.py`, `resolve_principal_from_user`, `Aligner`, `._cleanup_stale_events`, `os`, `nightwatcher_tools.py`, `Brain`, `asyncio`, `handlers_planning.py`, `._run_agent_task`, `prompt_sanitize.py`, `EventRepository`, `slack_onboarding.py`, `GitLabPlatform`, `BrainSkillLoader`, `GitHubPlatform`, `EventDocument`, `EventEvidence`, `Any`, `._process_with_llm`, `BrainLifecyclePort`, `._cleanup_progress_bubble`, `formatter.py`, `DashboardWSAdapter`, `handlers_integration.py`, `._notify_active_events`, `_compute_processed_up_to`, `ToolContext`, `handle_recall_pruned_turns`, `LiveAPIAdapter`, `._poll_pr_feedback`, `.resolve_approval_decision`, `is_tenancy_enforced`, `._authorize_plan_decision`, `slack.py`, `handle_report_incident`?**
  _High betweenness centrality (0.049) - this node is a cross-community bridge._