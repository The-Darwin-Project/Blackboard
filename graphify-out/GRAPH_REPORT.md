# Graph Report - Blackboard  (2026-12-27)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8286 nodes · 22505 edges · 220 communities (133 shown, 87 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1790 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c1470b0e`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- typing
- Brain
- PrincipalContext
- client.ts
- brain.py
- dashboard_ws.py
- GitLabPlatform
- GitHubPlatform
- ref_react
- os
- WorkspaceInspector.tsx
- Archivist
- EventSidebar.tsx
- cognitive_graph.py
- queue.py
- Headhunter
- gemini_client.py
- nightwatcher.py
- .start_event_loop
- EventRepository
- credentials.js
- iam.ts
- SlackChannel
- IAMDatabasePool
- tool_gates.py
- EventDocument
- App.tsx
- MemoryIAMStore
- JenkinsObserver
- asyncio
- DashboardWSAdapter
- api/types.ts
- context_parts.py
- slack.py
- AgentRegistry
- UserRecord
- cli-executor.js
- ws-client.js
- archive_item.py
- jenkins-mcp.js
- AssistanceRequestRecord
- ArchitectureGraph.tsx
- EventEvidence
- ArchiveUnavailableError
- TokenMeter
- dispatch.py
- agent_ws_handler.py
- VcsPlatformPort
- KnowledgeGraphStore
- archive_sweeper.py
- ClaudeAdapter
- src/models.py
- graphMerge.ts
- TaskTokenRedisAdapter
- headhunter_github.py
- state/ports.py
- approval_decision.py
- reconcile.py
- _BrainToolContext
- types.py
- BrainSkillLoader
- IAMRepositoryPort
- archive_models.py
- ArchiveTenantFilter
- JenkinsAdapter
- src/ports.py
- ephemeral_provisioner.py
- EventDrillDown.tsx
- LiveAPIAdapter
- storage-recycler.js
- CortexGraph.tsx
- EphemeralProvisioner
- ToolContext
- slack_iam_blocks.py
- OpsStateContext.tsx
- CortexPage.tsx
- build
- GraphLoader.tsx
- vcs_approval.py
- fileAttachments.ts
- _run
- routes/timekeeper.py
- handlers_integration.py
- handlers_dispatch.py
- blackboard.py
- get_quota_registry
- cache.py
- ConversationTurn
- ._publish_home_tab
- useTimeKeeper.ts
- graphSync.ts
- live_api_adapter.py
- Any
- jira.py
- lifespan.py
- observations_mgmt.py
- time
- archive_cold_tier.py
- archive_rebuild_cursor.py
- ConversationTurn
- json
- cache_control.py
- llm_error_classifier.py
- re
- SlackAccessGate
- TokenUtilizationPage.tsx
- start_headhunter_task
- .get_graph_data
- ArgoCDObserver
- EventArchiveRepository
- claude-guard.js
- cli-setup.js
- ReflexSearcher
- KargoObserver
- AsyncGitHubClient
- jira_incident.py
- observers/kargo.py
- state.js
- topology_assembler.py
- HeadhunterCircuitBreaker
- GitHubAppAuth
- catalog-skills.js
- utils/__init__.py
- schema.py
- ArchiveAlertEvaluator
- ObservationRepository
- FloatingWindow.tsx
- slack_signing.py
- ._connect
- OIDCKeyAdapter
- MultiInstallationManager
- NeuronInfoPanel.tsx
- github_app.py
- AgentSessionStore
- Aligner
- register_onboarding_handlers
- EscalationRepository
- hashlib
- handlers_planning.py
- HeadhunterJira
- ScheduleRepository
- InMemoryEventArchiveRepository
- gitlab_token.py
- FilterRule
- ._extract_context_flags
- entity_extractor.py
- evaluate_gates
- get_current_shift
- IdleTimeoutManager
- usage-tracker.js
- has_unevaluated_close_blocker
- copy
- ._latest_bot_comment
- decay_cutoff_index
- IncidentAdapterPort
- PgEventArchiveRepository
- routes/kargo.py
- Backoff
- handlers_cross_event.py
- _get_canonical_or_alias
- FlowSnapshot
- ArchiveReportWriter
- ._create_system_review_event
- TimeKeeperObserver
- adf_to_markdown
- ._detect_repetition_collapse
- followup_context.py
- io
- _compute_processed_up_to
- OIDCKeyPrewarmMiddleware
- dex_proxy
- archive_tenant_sql.py
- get_intermediate_tools
- _load_name_mapping
- _extract_app_source
- extract_jira_context
- diagnose_rejection
- GateDefinition
- _pred_dispatch_defer
- _pred_hard_strip_defer
- _pred_idle_agent_wait
- _pred_jarvis_wait
- _pred_obs_plateau
- _pred_silent_park
- _tools_wait_loop
- ApprovalDriftResult

## God Nodes (most connected - your core abstractions)
1. `BlackboardState` - 384 edges
2. `Brain` - 182 edges
3. `ConversationTurn` - 164 edges
4. `PrincipalContext` - 155 edges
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

## Communities (220 total, 87 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (45): _filter_journal_entries_for_caller(), is_verified_global_task_token_for_event(), task_token_allows_private_event(), get_event_document(), list_events(), report_tampering(), FeedbackRequest, submit_feedback() (+37 more)

### Community 1 - "typing"
Cohesion: 0.03
Nodes (59): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), get_token_meter(), can_cross_event_mutate(), _check_cross_event() (+51 more)

### Community 2 - "Brain"
Cohesion: 0.02
Nodes (12): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _has_non_user_turns(), _is_automated_nudge(), _sanitize_error_text() (+4 more)

### Community 3 - "PrincipalContext"
Cohesion: 0.04
Nodes (68): _resolve_and_submit(), resolve_principal(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), get_task_token_missing_counts() (+60 more)

### Community 4 - "client.ts"
Cohesion: 0.03
Nodes (140): ApiError, applyLessons(), approveEvent(), bulkDeleteObservations(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge() (+132 more)

### Community 5 - "brain.py"
Cohesion: 0.03
Nodes (58): _batch_is_terminal_for_flush(), _BatchContext, _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get() (+50 more)

### Community 6 - "dashboard_ws.py"
Cohesion: 0.04
Nodes (56): _expired_principal(), _strip_expired_roles(), can_append_message(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header() (+48 more)

### Community 7 - "GitLabPlatform"
Cohesion: 0.03
Nodes (11): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int(), PlatformBreakerStatus (+3 more)

### Community 8 - "GitHubPlatform"
Cohesion: 0.03
Nodes (5): GitHubPlatform, _add_fail(), _poll_one(), _poll_one(), BoolOutcome

### Community 9 - "ref_react"
Cohesion: 0.04
Nodes (88): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), getReport(), getReports(), submitFeedback(), ReportFull (+80 more)

### Community 10 - "os"
Cohesion: 0.03
Nodes (45): Architect, AgentClient, Developer, set_incident_options(), SysAdmin, set_oidc_adapter(), archive_read_enabled(), archivist_worker_external() (+37 more)

### Community 11 - "WorkspaceInspector.tsx"
Cohesion: 0.04
Nodes (85): createChatEvent(), getConfig(), getEventDocument(), getEvents(), updateEventTitle(), AgentRegistryEntry, CiContext, EventEvidence (+77 more)

### Community 12 - "Archivist"
Cohesion: 0.04
Nodes (5): Archivist, Pulse, _decode_cursor(), _encode_cursor(), VectorStore

### Community 13 - "EventSidebar.tsx"
Cohesion: 0.05
Nodes (91): getActiveEvents(), getAlignerPending(), getClosedEvents(), getHeadhunterPending(), getHeadhunterStatus(), getIncidents(), getJenkinsPending(), getJiraMissions() (+83 more)

### Community 14 - "cognitive_graph.py"
Cohesion: 0.04
Nodes (45): get_blackboard(), get_kg_store(), get_pulse_tracker(), extract_requested_scope(), scrub_kg_graph_for_tenant(), dismiss_proposals(), DismissRequest, _filter_cortex_records() (+37 more)

### Community 15 - "queue.py"
Cohesion: 0.03
Nodes (55): resolve_lesson_source_team_id(), get_archivist(), _aligner_candidates(), apply_lessons(), ApproveRequest, _closed_rows(), CloseRequest, correct_memory() (+47 more)

### Community 16 - "Headhunter"
Cohesion: 0.04
Nodes (14): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+6 more)

### Community 17 - "gemini_client.py"
Cohesion: 0.04
Nodes (32): get_cache_control_controller(), build_extra_body(), is_unsupported_cache_control_error(), _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part() (+24 more)

### Community 18 - "nightwatcher.py"
Cohesion: 0.04
Nodes (33): QuotaExhaustedError, RequestExceedsBurstError, PulseContext, ShiftIncident, ShiftInvestigation, ShiftReport, _append_user_turn(), _count_failed_clusters() (+25 more)

### Community 19 - ".start_event_loop"
Cohesion: 0.03
Nodes (11): get_infra_notify(), set_flow_collector(), FairQueue, ReconcileScheduler, Trigger, _QueueEntry, StateWatcher, _Subscription (+3 more)

### Community 21 - "credentials.js"
Cohesion: 0.05
Nodes (81): removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), writeAgyMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto (+73 more)

### Community 22 - "iam.ts"
Cohesion: 0.10
Nodes (74): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+66 more)

### Community 23 - "SlackChannel"
Cohesion: 0.05
Nodes (9): spawn_event_namer_task(), get_user_from_slack(), extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel, resolve_slack_principal(), _degraded() (+1 more)

### Community 24 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (37): IAMDatabaseUnavailableError, IAMNotFoundError, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins() (+29 more)

### Community 25 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 27 - "App.tsx"
Cohesion: 0.05
Nodes (55): getFlowMetrics(), getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AuthConfig, FlowMetrics (+47 more)

### Community 28 - "MemoryIAMStore"
Cohesion: 0.06
Nodes (12): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, DuplicatePendingRequestError, IdpManagedError, ResourceAlreadyBoundError (+4 more)

### Community 29 - "JenkinsObserver"
Cohesion: 0.04
Nodes (8): JobResult, _env_flag(), _flood_service_key(), JenkinsObserver, _outage_service_key(), _parse_job_metadata(), _redact_build_parameters(), _service_key()

### Community 30 - "asyncio"
Cohesion: 0.04
Nodes (19): _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail(), _strip_newlines(), _validate_analysis() (+11 more)

### Community 31 - "DashboardWSAdapter"
Cohesion: 0.07
Nodes (14): _cache_gen(), DashboardWSAdapter, _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), WSClientSession, prompt_display_name(), get_cached_bindings() (+6 more)

### Community 32 - "api/types.ts"
Cohesion: 0.04
Nodes (64): fetchMyPendingRequests(), patchMyPreferences(), submitOnboarding(), ActiveEvent, AdminSource, Agent, AppNode, ApprovalEffect (+56 more)

### Community 33 - "context_parts.py"
Cohesion: 0.06
Nodes (29): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), extract_model_parts() (+21 more)

### Community 34 - "slack.py"
Cohesion: 0.05
Nodes (29): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+21 more)

### Community 35 - "AgentRegistry"
Cohesion: 0.06
Nodes (7): AgentConnection, AgentRegistry, _build_prompt(), consume_wake_task(), dispatch_to_agent(), send_cancel(), TaskBridge

### Community 36 - "UserRecord"
Cohesion: 0.09
Nodes (19): IAMValidationError, TeamMembershipClaim, normalize_vcs_username(), OnboardingInput, OnboardingResult, PreferencesInput, validate_display_name(), submit_user_onboarding() (+11 more)

### Community 37 - "cli-executor.js"
Cohesion: 0.07
Nodes (52): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+44 more)

### Community 38 - "ws-client.js"
Cohesion: 0.06
Nodes (50): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+42 more)

### Community 39 - "archive_item.py"
Cohesion: 0.06
Nodes (11): claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient(), ArchiveItemProcessor, ItemResult (+3 more)

### Community 40 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 41 - "AssistanceRequestRecord"
Cohesion: 0.07
Nodes (16): MemoryOnboardingMixin, AdminGuardrailError, DecisionOutcome, IamNotifierPort, AssistanceRequestRecord, JoinRequestRecord, get_join_request(), PostgresOnboardingMixin (+8 more)

### Community 42 - "ArchitectureGraph.tsx"
Cohesion: 0.06
Nodes (45): getGraphData(), ArchitectureEvent, ArgoCDOperation, GraphResponse, HealthStatus, NodeType, AppNodeData, applyDagreLayout() (+37 more)

### Community 43 - "EventEvidence"
Cohesion: 0.07
Nodes (27): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+19 more)

### Community 44 - "ArchiveUnavailableError"
Cohesion: 0.06
Nodes (14): ArchiveBreaker, bulk_read_scope(), in_bulk_read(), is_soft_failure(), ArchiveUnavailableError, cold_tier_ready(), is_archive_unavailable(), is_missing_schema() (+6 more)

### Community 45 - "TokenMeter"
Cohesion: 0.05
Nodes (9): BoundedTeamCounter, normalize_model_id(), normalize_team_id(), _zero_bucket(), BoundedModelCounter, record_and_log_token_usage(), _sanitize_log_field(), TokenMeter (+1 more)

### Community 46 - "dispatch.py"
Cohesion: 0.06
Nodes (19): _sanitize_lesson_text(), _check_security(), _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout() (+11 more)

### Community 47 - "agent_ws_handler.py"
Cohesion: 0.08
Nodes (17): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+9 more)

### Community 48 - "VcsPlatformPort"
Cohesion: 0.05
Nodes (3): HeadhunterOperationError, VcsWorkItem, VcsPlatformPort

### Community 49 - "KnowledgeGraphStore"
Cohesion: 0.08
Nodes (14): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire() (+6 more)

### Community 50 - "archive_sweeper.py"
Cohesion: 0.07
Nodes (11): memory_ratio(), MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), safe_doc_version(), relief_attempts(), ZsetKeysetCursor (+3 more)

### Community 51 - "ClaudeAdapter"
Cohesion: 0.06
Nodes (8): estimate_content_tokens(), _walk(), ClaudeAdapter, QuotaTracker, Reservation, LLMResponse, TokenUsage, delta()

### Community 52 - "src/models.py"
Cohesion: 0.06
Nodes (23): AppNode, ApprovalOption, ChatRequest, ChatResponse, EventInput, EventMetrics, FlowMetricsResponse, GraphEdge (+15 more)

### Community 53 - "graphMerge.ts"
Cohesion: 0.07
Nodes (39): buildMergedGraphData(), computeActiveEventRadius(), EXEC_TYPES, formatCommunityLabel(), getNeuronColor(), getNeuronSize(), MergedEdge, MergedNode (+31 more)

### Community 54 - "TaskTokenRedisAdapter"
Cohesion: 0.08
Nodes (11): _event_label_value(), K8sNonceSecretAdapter, _secret_name(), _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl() (+3 more)

### Community 55 - "headhunter_github.py"
Cohesion: 0.05
Nodes (12): _bot_login(), _csv_env(), _get_static_maintainer_emails(), _consider(), _one(), _is_slash_command_only(), _iso(), _mention_pattern() (+4 more)

### Community 56 - "state/ports.py"
Cohesion: 0.05
Nodes (8): ArchitectureEvent, EventType, GraphResponse, Service, Snapshot, TopologySnapshot, MetricsRepository, TopologyRepository

### Community 57 - "approval_decision.py"
Cohesion: 0.09
Nodes (22): resolve_approval_identity(), _md_to_mrkdwn(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error() (+14 more)

### Community 58 - "reconcile.py"
Cohesion: 0.07
Nodes (19): handler(), main(), setup_subreaper(), sanitize_redis_port(), _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry() (+11 more)

### Community 60 - "types.py"
Cohesion: 0.06
Nodes (17): is_enmaas_enabled(), _parse_ceiling_ratio(), parse_tpm_limit(), QuotaPoolRegistry, reset_quota_registry(), _parse_priority_aging_sec(), _stale_reservation_ttl_s(), _get_timeout_env_warned() (+9 more)

### Community 62 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (5): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, IamAuditRecord, TeamRecord

### Community 63 - "archive_models.py"
Cohesion: 0.08
Nodes (13): canonical_digest(), stored_copy_matches(), OutageSwitch, ArchiveCorruptError, build_summary_json(), ColdLookupResult, ColdLookupStatus, _evidence() (+5 more)

### Community 64 - "ArchiveTenantFilter"
Cohesion: 0.07
Nodes (12): InMemoryReportArchiveRepository, _score(), _indexed_at(), PgReportArchiveRepository, report_key(), ensure_schema(), ArchiveTenantFilter, build_tenant_filter() (+4 more)

### Community 65 - "JenkinsAdapter"
Cohesion: 0.06
Nodes (7): _annotation_replace(), BuildDetails, JenkinsAdapter, JenkinsPlatformPort, JobRunState, _strip_pipeline_annotations(), ViewScanResult

### Community 66 - "src/ports.py"
Cohesion: 0.05
Nodes (4): BrainIntrospectionPort, BrainLifecyclePort, BroadcastPort, JarvisPeerPort

### Community 67 - "ephemeral_provisioner.py"
Cohesion: 0.07
Nodes (5): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 68 - "EventDrillDown.tsx"
Cohesion: 0.10
Nodes (36): getEventPulses(), EventSource, TopologyEdge, TopologyNode, CortexInspectorRail(), CortexInspectorRailProps, InspectorRailTab, TABS (+28 more)

### Community 70 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 71 - "CortexGraph.tsx"
Cohesion: 0.08
Nodes (23): CortexGraph(), SIGMA_SETTINGS, SIGMA_STYLE, DragAndEdgeHandler(), DragAndEdgeHandlerProps, probeWebGLAvailability(), navBtnStyle, NavigationControls() (+15 more)

### Community 72 - "EphemeralProvisioner"
Cohesion: 0.07
Nodes (4): RegNonceSecretPort, DispatchMetrics, EphemeralProvisioner, SpawnFailed

### Community 73 - "ToolContext"
Cohesion: 0.09
Nodes (11): handle_classify_event(), handle_close_event(), handle_defer_event(), handle_hold_watch(), handle_request_user_approval(), handle_respond_to_jarvis(), handle_wait_for_agent(), handle_wait_for_jarvis() (+3 more)

### Community 74 - "slack_iam_blocks.py"
Cohesion: 0.11
Nodes (10): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note() (+2 more)

### Community 75 - "OpsStateContext.tsx"
Cohesion: 0.10
Nodes (35): getAgents(), getKargoStages(), notifyOnboardingRequired(), setScopeHeaderGetter(), ApprovalErrorKind, KargoStageStatus, WorkspaceScope, AgentRegistryPanel() (+27 more)

### Community 76 - "CortexPage.tsx"
Cohesion: 0.11
Nodes (37): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getKnowledgeById(), getMemory(), getRecentPulses(), TopologyCommunity, CortexPage() (+29 more)

### Community 77 - "build"
Cohesion: 0.08
Nodes (12): make_token_flusher(), _flush_tokens(), run_loop(), touch_health(), build(), _loop(), main(), _parse_interval() (+4 more)

### Community 78 - "GraphLoader.tsx"
Cohesion: 0.11
Nodes (31): GraphLoader(), GraphLoaderProps, writeNodePosition(), CortexView, MergedGraphData, buildHullsFromGraph(), createCachedBucketHullComputer(), precomputeHullBuckets() (+23 more)

### Community 79 - "vcs_approval.py"
Cohesion: 0.09
Nodes (16): get_installation_manager(), get_gitlab_auth(), normalize_gitlab_host(), resolve_ca_bundle(), _usable_ca_file(), _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha() (+8 more)

### Community 80 - "fileAttachments.ts"
Cohesion: 0.08
Nodes (33): submitApprovalDecision(), ApprovalOption, DecisionPayload, ApprovalDecisionCard(), ErrState, Props, ApprovalWriteInBox(), Props (+25 more)

### Community 82 - "routes/timekeeper.py"
Cohesion: 0.08
Nodes (8): ScheduleCreateRequest, _assert_schedule_mutate(), create_schedule(), delete_schedule(), get_schedule(), list_schedules(), toggle_schedule(), update_schedule()

### Community 83 - "handlers_integration.py"
Cohesion: 0.11
Nodes (19): handle_post_sticky_note(), _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue(), handle_greenwave() (+11 more)

### Community 84 - "handlers_dispatch.py"
Cohesion: 0.10
Nodes (12): _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent() (+4 more)

### Community 85 - "blackboard.py"
Cohesion: 0.10
Nodes (14): ApprovalCommitResult, EventStatus, HealthStatus, MessageStatus, NodeType, AttachmentValidationError, _data_url(), enforce_event_attachment_budget() (+6 more)

### Community 86 - "get_quota_registry"
Cohesion: 0.11
Nodes (15): handle_google_web_search(), get_quota_registry(), acquire_raw_genai(), extract_genai_usage(), finalize_raw_genai(), _int_field(), record_raw_genai_post_hoc(), rollback_raw_genai() (+7 more)

### Community 87 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 88 - "ConversationTurn"
Cohesion: 0.12
Nodes (18): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_read_sticky_notes(), _emit(), _format_bounded_journal(), handle_consult_deep_memory(), handle_lookup_journal() (+10 more)

### Community 89 - "._publish_home_tab"
Cohesion: 0.10
Nodes (15): admit_slack_user(), _safe_stash(), handle_app_home_opened(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), on_dm_message() (+7 more)

### Community 90 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (23): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+15 more)

### Community 91 - "graphSync.ts"
Cohesion: 0.11
Nodes (28): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+20 more)

### Community 92 - "live_api_adapter.py"
Cohesion: 0.08
Nodes (6): _build_skill_refs(), PulseBatch, PulsePort, PulseObserver, PulseTracker, strip_stabilization_wake_prefix()

### Community 93 - "Any"
Cohesion: 0.08
Nodes (4): _match(), _is_valid_token_delta(), persist_hourly_token_usage_to_redis(), _sanitize_hourly_field_part()

### Community 94 - "jira.py"
Cohesion: 0.12
Nodes (11): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+3 more)

### Community 95 - "lifespan.py"
Cohesion: 0.10
Nodes (14): invalidate_binding_cache(), collect_extra_lookup_groups(), on_iam_healthy(), run_iam_bootstrap(), _health_supervisor_loop(), init_iam_lifespan(), shutdown_iam_lifespan(), _stop_step() (+6 more)

### Community 96 - "observations_mgmt.py"
Cohesion: 0.09
Nodes (11): get_report_client(), render_pdf(), build_obs_point_pred(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report() (+3 more)

### Community 97 - "time"
Cohesion: 0.12
Nodes (15): handle_refresh_github_context(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_positive_int(), _parse_poll_interval(), _valid_gh_segment(), handle_set_phase(), handle_wait_for_verification() (+7 more)

### Community 98 - "archive_cold_tier.py"
Cohesion: 0.11
Nodes (7): NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), journal_event_ids(), prefetch_journal_stamps()

### Community 99 - "archive_rebuild_cursor.py"
Cohesion: 0.13
Nodes (12): clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep(), next_outage_backoff(), parse_cursor() (+4 more)

### Community 100 - "ConversationTurn"
Cohesion: 0.14
Nodes (24): ConversationTurn, BORDER_COLOR, PlanProgress(), PlanProgressProps, STATUS_ICON, DeferCountdownState, useDeferCountdown(), EMPTY_CONVERSATION (+16 more)

### Community 101 - "json"
Cohesion: 0.13
Nodes (11): _accepts_param(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1(), warm_copy_confirmed(), build_worker_status_payload(), _is_finite_num(), parse_worker_status() (+3 more)

### Community 102 - "cache_control.py"
Cohesion: 0.15
Nodes (7): CacheControlController, _LatchEntry, _parse_ttl(), resolve_mode(), resolve_policy(), resolve_ttl_bounds(), normalize_location()

### Community 103 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 104 - "re"
Cohesion: 0.10
Nodes (7): generate_event_title(), get_adapter(), _get_semaphore(), create_adapter(), get_quota_tracker(), LLMPort, sanitize_title()

### Community 106 - "TokenUtilizationPage.tsx"
Cohesion: 0.18
Nodes (19): getFlowHistory(), getLlmTelemetry(), getTokenRollup(), FlowSnapshot, HourlyTokenRollupResponse, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES (+11 more)

### Community 108 - ".get_graph_data"
Cohesion: 0.09
Nodes (3): TicketNode, calculate_health_from_argocd(), infer_node_type()

### Community 110 - "EventArchiveRepository"
Cohesion: 0.09
Nodes (3): CortexRepository, EventArchiveRepository, ReportArchiveRepository

### Community 111 - "claude-guard.js"
Cohesion: 0.14
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 112 - "cli-setup.js"
Cohesion: 0.13
Nodes (20): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+12 more)

### Community 115 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 116 - "jira_incident.py"
Cohesion: 0.13
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 117 - "observers/kargo.py"
Cohesion: 0.18
Nodes (7): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s()

### Community 118 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 119 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 122 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 123 - "utils/__init__.py"
Cohesion: 0.18
Nodes (7): _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 124 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 127 - "FloatingWindow.tsx"
Cohesion: 0.19
Nodes (15): AgentStreamCard(), AgentStreamCardProps, MessageCards(), DEFAULT_POS, DEFAULT_SIZE, EMPTY_MESSAGES, FloatingWindow(), FloatingWindowProps (+7 more)

### Community 128 - "slack_signing.py"
Cohesion: 0.24
Nodes (8): _handle_open(), derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token(), verify_card_token(), verify_onboarding_token(), _verify_token()

### Community 133 - "NeuronInfoPanel.tsx"
Cohesion: 0.19
Nodes (11): asNumber(), asString(), asStringArray(), Badge(), colorForType(), describeNeuron(), FALLBACK_COLORS, Hdr() (+3 more)

### Community 134 - "github_app.py"
Cohesion: 0.13
Nodes (4): _find_pem_file(), get_github_auth(), is_shared_installation_manager(), reset_installation_manager()

### Community 135 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 138 - "register_onboarding_handlers"
Cohesion: 0.27
Nodes (8): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), register_onboarding_handlers(), _handle_view()

### Community 140 - "hashlib"
Cohesion: 0.23
Nodes (5): build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json(), sha8_text()

### Community 142 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 148 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 149 - "entity_extractor.py"
Cohesion: 0.26
Nodes (7): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, strip_all_xml_tags()

### Community 150 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 151 - "get_current_shift"
Cohesion: 0.15
Nodes (3): get_current_shift(), get_shift_detail(), list_shifts()

### Community 153 - "usage-tracker.js"
Cohesion: 0.26
Nodes (10): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+2 more)

### Community 155 - "has_unevaluated_close_blocker"
Cohesion: 0.20
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 156 - "copy"
Cohesion: 0.53
Nodes (8): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads()

### Community 159 - "decay_cutoff_index"
Cohesion: 0.20
Nodes (4): conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 165 - "routes/kargo.py"
Cohesion: 0.24
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 167 - "handlers_cross_event.py"
Cohesion: 0.33
Nodes (4): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled()

### Community 176 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 182 - "followup_context.py"
Cohesion: 0.48
Nodes (3): _age_str(), build_followup_context(), build_followup_turns()

### Community 186 - "_compute_processed_up_to"
Cohesion: 0.33
Nodes (3): _compute_processed_up_to(), _is_participant_turn(), _is_steering_turn()

## Knowledge Gaps
- **87 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `typing`, `Brain`, `brain.py`, `dashboard_ws.py`, `GitLabPlatform`, `os`, `cognitive_graph.py`, `HeadhunterJira`, `queue.py`, `ScheduleRepository`, `nightwatcher.py`, `EventRepository`, `get_current_shift`, `EventDocument`, `asyncio`, `DashboardWSAdapter`, `slack.py`, `archive_item.py`, `FlowSnapshot`, `ArchiveReportWriter`, `EventEvidence`, `agent_ws_handler.py`, `archive_sweeper.py`, `src/models.py`, `headhunter_github.py`, `state/ports.py`, `approval_decision.py`, `BrainSkillLoader`, `archive_models.py`, `LiveAPIAdapter`, `build`, `routes/timekeeper.py`, `blackboard.py`, `get_quota_registry`, `ConversationTurn`, `live_api_adapter.py`, `Any`, `jira.py`, `observations_mgmt.py`, `archive_cold_tier.py`, `re`, `.get_graph_data`, `observers/kargo.py`?**
  _High betweenness centrality (0.103) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.0077872340425531915 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `typing`, `Brain`, `brain.py`, `dashboard_ws.py`, `GitLabPlatform`, `Aligner`, `GitHubPlatform`, `handlers_planning.py`, `queue.py`, `EventRepository`, `SlackChannel`, `EventDocument`, `asyncio`, `DashboardWSAdapter`, `context_parts.py`, `slack.py`, `handlers_cross_event.py`, `src/models.py`, `followup_context.py`, `headhunter_github.py`, `state/ports.py`, `._notify_active_events`, `_compute_processed_up_to`, `approval_decision.py`, `src/ports.py`, `LiveAPIAdapter`, `ToolContext`, `handlers_integration.py`, `handlers_dispatch.py`, `blackboard.py`, `get_quota_registry`, `live_api_adapter.py`, `time`?**
  _High betweenness centrality (0.046) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `typing` be split into smaller, more focused modules?**
  _Cohesion score 0.026680466908170893 - nodes in this community are weakly interconnected._
- **Why does `GitHubPlatform` connect `GitHubPlatform` to `.parse_pr_url`, `.load_review_response_instruction`, `github_app.py`, `GitLabPlatform`, `start_headhunter_task`, `EventEvidence`, `vcs_approval.py`, `Headhunter`, `AsyncGitHubClient`, `.extract_github_run_state_key`, `blackboard.py`, `headhunter_github.py`, `HeadhunterCircuitBreaker`, `ConversationTurn`?**
  _High betweenness centrality (0.041) - this node is a cross-community bridge._