# Graph Report - Blackboard  (2026-12-21)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8213 nodes · 22344 edges · 238 communities (141 shown, 97 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1781 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `41e9c94f`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- tenant_http_helpers.py
- queue.py
- PrincipalContext
- iam/models.py
- client.ts
- ConversationTurn
- ref_react
- EventHistory.tsx
- dashboard_ws.py
- IAMDatabasePool
- Archivist
- is_tenancy_enforced
- api/types.ts
- iam.ts
- main.py
- GitLabPlatform
- blackboard.py
- EventRepository
- credentials.js
- EventSidebar.tsx
- EventEvidence
- runtime.py
- tool_gates.py
- brain.py
- Headhunter
- logging
- gemini_client.py
- JenkinsObserver
- Brain
- ._run_agent_task
- EventDocument
- WorkspaceInspector.tsx
- DashboardWSAdapter
- os
- useWorkspaceScope
- time
- ArchitectureGraph.tsx
- ws-client.js
- slack.py
- jenkins-mcp.js
- cli-executor.js
- ReconcileScheduler
- IAMRepositoryPort
- slack_onboarding.py
- headhunter_pending_todos
- AgentRegistry
- _BrainToolContext
- ._process_with_llm
- KargoObserver
- agents/__init__.py
- ClaudeAdapter
- dispatch.py
- cortex/types.ts
- observations_reporter.py
- formatter.py
- storage-recycler.js
- agent_ws_handler.py
- VcsPlatformPort
- create_schedule
- graphMerge.ts
- CortexGraph.tsx
- archive_item.py
- typing
- TaskTokenRedisAdapter
- Aligner
- .start_event_loop
- math
- redact_pii
- TokenMeter
- _run
- CortexPage.tsx
- useTimeKeeper.ts
- KubernetesSpawnHealthAdapter
- create_adapter
- handlers_cross_event.py
- graph/types.ts
- archive_sweeper.py
- graphSync.ts
- event_to_markdown
- jira.py
- ArgoCDObserver
- archive_relief.py
- ChatInput.tsx
- json
- BoolOutcome
- Any
- FlowCollector
- .search_reports
- archive_consumer.py
- archive_rebuild_cursor.py
- archive_repo_memory.py
- archive_repo_pg.py
- fileAttachments.ts
- KnowledgeGraphStore
- EscalationRepository
- ArchiveDatabasePool
- PulseBatch
- GitHubPlatform
- ._authorize_plan_decision
- nightwatcher_tools.py
- ArchiveTenantFilter
- archive_models.py
- build
- ._close_and_broadcast
- ._poll_pr_feedback
- llm_error_classifier.py
- cli-setup.js
- ._poll_issues
- SlackAccessGate
- observations_mgmt.py
- JenkinsAdapter
- LiveAPIAdapter
- BrainSkillLoader
- EphemeralProvisioner
- binding_resolver.py
- orbitalPhysics.ts
- _handle_wake_register
- ephemeral_provisioner.py
- start_headhunter_task
- NightwatcherObserver
- TopologyRepository
- jira_incident.py
- TokenUtilizationPage.tsx
- ._handle_tool_call
- .enforce_domain_override
- AsyncGitHubClient
- GitHubAppAuth
- state/__init__.py
- live_api_adapter.py
- types.py
- SlackIamNotifier
- reconcile.py
- claude-guard.js
- state.js
- topology_assembler.py
- ._write_event_in_pipe
- HeadhunterCircuitBreaker
- .create_review_feedback_event
- slack_iam_blocks.py
- catalog-skills.js
- archivist_worker.py
- JarvisPeerPort
- ArchiveAlertEvaluator
- ObservationRepository
- ShiftsPage.tsx
- OIDCKeyAdapter
- BrainIntrospectionPort
- compress_contents
- nightwatcher_prompt.py
- MultiInstallationManager
- K8sNonceSecretAdapter
- AgentSessionStore
- ._discover
- ._fetch_checks_and_legacy_status
- NeuronInfoPanel.tsx
- generate_map.py
- ._connect
- .poll_review_feedback_all_installations
- HeadhunterJira
- IncidentAdapterPort
- ScheduleRepository
- base_client.py
- nightwatcher.py
- handlers_planning.py
- evaluate_gates
- IdleTimeoutManager
- JenkinsPlatformPort
- ._process_message
- has_unevaluated_close_blocker
- InMemoryEventArchiveRepository
- usage-tracker.js
- SentenceChunker
- ReflexSearcher
- ._latest_bot_comment
- prefix_builder.py
- GitLabTokenAuth
- fermatLayout.ts
- ._extract_context_flags
- oidc_prewarm.py
- ._get_graph_recall
- _get_canonical_or_alias
- ._run_clustering_agent
- ArchiveReportWriter
- TimeKeeperObserver
- list_failed_stages
- adf_to_markdown
- subreaper.py
- ._detect_repetition_collapse
- ._run_analysis_loop
- llm_stats
- PgReportArchiveRepository
- followup_context.py
- build_gate_context
- .resolve
- JITIdentityReconciler
- get_task_token_port
- delete_knowledge
- _patch_enum_fields
- archive_tenant_sql.py
- _WSFrameFilter
- get_intermediate_tools
- _parse_ts_epoch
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
- `build_event_header()` --uses--> `Service`  [INFERRED]
  src/agents/llm/prompt.py → src/models.py
- `_build_subject_block()` --uses--> `Service`  [INFERRED]
  src/agents/llm/prompt.py → src/models.py
- `format_service_meta_block()` --uses--> `Service`  [INFERRED]
  src/agents/llm/prompt.py → src/models.py
- `TopologyRepository` --uses--> `Service`  [INFERRED]
  src/state/ports.py → src/models.py
- `DashboardWSAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/dashboard_ws.py → src/state/blackboard.py

## Import Cycles
- None detected.

## Communities (238 total, 97 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (12): Service, delete_notebook_note(), NotePatchRequest, update_notebook_note(), get_event_observations(), get_global_observations(), _defer_timeline_fields(), get_current_shift() (+4 more)

### Community 1 - "tenant_http_helpers.py"
Cohesion: 0.03
Nodes (73): get_archivist(), get_blackboard(), get_kg_store(), get_pulse_tracker(), matches_active_scope_filter(), extract_requested_scope(), _is_external_d8_request(), _renew_if_valid_path() (+65 more)

### Community 2 - "queue.py"
Cohesion: 0.03
Nodes (91): get_token_meter(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_slack() (+83 more)

### Community 3 - "PrincipalContext"
Cohesion: 0.04
Nodes (61): resolve_principal(), is_effective_iam_active(), require_iam_enabled(), require_platform_admin(), invalidate_binding_cache(), IAMError, IAMInternalError, IdpManagedError (+53 more)

### Community 4 - "iam/models.py"
Cohesion: 0.04
Nodes (31): MemoryOnboardingMixin, InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, DuplicatePendingRequestError, IAMNotFoundError (+23 more)

### Community 5 - "client.ts"
Cohesion: 0.03
Nodes (109): ApiError, applyLessons(), approveEvent(), bulkDeleteObservations(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge() (+101 more)

### Community 6 - "ConversationTurn"
Cohesion: 0.05
Nodes (50): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn() (+42 more)

### Community 7 - "ref_react"
Cohesion: 0.04
Nodes (88): dismissProposals(), EnhancementProposal, getConfig(), getHandoffReports(), getProposals(), getWSAuthFailureCallback(), HandoffReport, notifyOnboardingRequired() (+80 more)

### Community 8 - "EventHistory.tsx"
Cohesion: 0.04
Nodes (79): getReport(), getReports(), ReportFull, ReportMeta, SubjectType, AgentStreamCard(), AgentStreamCardProps, MessageCards() (+71 more)

### Community 9 - "dashboard_ws.py"
Cohesion: 0.04
Nodes (42): _parse_ws_attachments(), can_append_message(), prompt_display_name(), resolve_approval_identity(), resolve_chat_stamp(), resolve_followup_stamp(), TurnAttachment, execute_approval_decision() (+34 more)

### Community 10 - "IAMDatabasePool"
Cohesion: 0.05
Nodes (48): AdminGuardrailError, ResourceAlreadyBoundError, IAMDatabasePool, _init_conn(), TeamRecord, validate_membership_change(), append_audit_log(), count_pending_inbox() (+40 more)

### Community 11 - "Archivist"
Cohesion: 0.04
Nodes (5): Archivist, _sanitize_lesson_text(), _decode_cursor(), _encode_cursor(), VectorStore

### Community 12 - "is_tenancy_enforced"
Cohesion: 0.04
Nodes (14): extract_tables(), format_event_summary(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel, handle_app_home_opened(), handle_app_mention(), handle_create_event_modal() (+6 more)

### Community 13 - "api/types.ts"
Cohesion: 0.03
Nodes (89): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), submitApprovalDecision(), submitFeedback(), AdminSource, Agent (+81 more)

### Community 14 - "iam.ts"
Cohesion: 0.09
Nodes (81): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+73 more)

### Community 15 - "main.py"
Cohesion: 0.03
Nodes (37): set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner(), get_architect(), get_archive_pool(), get_argocd_observer() (+29 more)

### Community 16 - "GitLabPlatform"
Cohesion: 0.05
Nodes (5): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _valid_positive_int()

### Community 17 - "blackboard.py"
Cohesion: 0.04
Nodes (33): handle_request_user_approval(), AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ArchitectureEvent, ChatRequest, ChatResponse (+25 more)

### Community 19 - "credentials.js"
Cohesion: 0.05
Nodes (78): removeAgyMcpServer(), removeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner() (+70 more)

### Community 20 - "EventSidebar.tsx"
Cohesion: 0.05
Nodes (76): getActiveEvents(), getAlignerPending(), getEventDocument(), getHeadhunterPending(), getHeadhunterStatus(), getJenkinsPending(), getWaitingApprovalEvents(), headhunterItemAction() (+68 more)

### Community 21 - "EventEvidence"
Cohesion: 0.05
Nodes (36): _apply_sibling_signature(), build_function_response(), build_single_function_response(), extract_model_parts(), format_evidence_decay_reference(), _get_part_sig(), _is_empty_carrier_dict(), normalize_response_parts() (+28 more)

### Community 22 - "runtime.py"
Cohesion: 0.05
Nodes (37): extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error(), split_approval_value(), register_approval_handlers() (+29 more)

### Community 23 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 24 - "brain.py"
Cohesion: 0.05
Nodes (42): _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _cancel_reflex_searcher(), _clear_recall_emitted() (+34 more)

### Community 25 - "Headhunter"
Cohesion: 0.05
Nodes (7): Headhunter, _on_gh_phase_b_settled(), _iref(), _try_queue_issue(), _on_gl_phase_b_settled(), HeadhunterOperationError, redact_error_text()

### Community 26 - "logging"
Cohesion: 0.05
Nodes (22): _annotation_replace(), _strip_pipeline_annotations(), ViewScanResult, PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot, _clamp_confidence(), _prepare_console_tail() (+14 more)

### Community 27 - "gemini_client.py"
Cohesion: 0.06
Nodes (24): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+16 more)

### Community 28 - "JenkinsObserver"
Cohesion: 0.04
Nodes (8): JobResult, _env_flag(), _flood_service_key(), JenkinsObserver, _outage_service_key(), _parse_job_metadata(), _redact_build_parameters(), _service_key()

### Community 30 - "._run_agent_task"
Cohesion: 0.05
Nodes (15): on_huddle(), on_progress(), on_huddle(), on_progress(), _compute_processed_up_to(), _event_token_tenant(), _is_automated_nudge(), _is_external_input_turn() (+7 more)

### Community 32 - "WorkspaceInspector.tsx"
Cohesion: 0.05
Nodes (54): Incident, CiContext, EventEvidence, TokenUsageDict, ChatInput(), CiContextCard(), CiContextCardProps, ConsoleTailBlock() (+46 more)

### Community 33 - "DashboardWSAdapter"
Cohesion: 0.07
Nodes (13): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _split_bindings(), _strip_expired_roles(), BoundedEventStampCache, extract_event_id_from_frame() (+5 more)

### Community 34 - "os"
Cohesion: 0.06
Nodes (24): _csv_env(), _review_ignore_logins(), _review_trusted_associations(), _get_static_maintainer_emails(), _safe_int(), dex_proxy(), get_installation_manager(), is_shared_installation_manager() (+16 more)

### Community 35 - "useWorkspaceScope"
Cohesion: 0.08
Nodes (49): getEventObservations(), getEvents(), getFlowMetrics(), getGlobalObservations(), getGraphData(), getIncidents(), getJiraMissions(), getKargoStages() (+41 more)

### Community 36 - "time"
Cohesion: 0.06
Nodes (23): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+15 more)

### Community 37 - "ArchitectureGraph.tsx"
Cohesion: 0.05
Nodes (50): getClosedEvents(), ArchitectureEvent, ArgoCDOperation, GraphResponse, HealthStatus, NodeType, AppNodeData, applyDagreLayout() (+42 more)

### Community 38 - "ws-client.js"
Cohesion: 0.06
Nodes (51): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+43 more)

### Community 39 - "slack.py"
Cohesion: 0.08
Nodes (20): resolve_lesson_source_team_id(), _degraded_allowed(), resolve_slack_followup_stamp(), can_slack_user_mutate_event(), filter_slack_events_for_user(), resolve_slack_intake_stamp(), _can_access(), can_mutate_tenant_item() (+12 more)

### Community 40 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 41 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 42 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 43 - "IAMRepositoryPort"
Cohesion: 0.04
Nodes (5): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, ResourceBindingRecord, create_assistance_with_notify()

### Community 44 - "slack_onboarding.py"
Cohesion: 0.08
Nodes (24): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), admit_slack_user(), _safe_stash() (+16 more)

### Community 45 - "headhunter_pending_todos"
Cohesion: 0.05
Nodes (27): _aligner_candidates(), aligner_pending_items(), _closed_rows(), _extract_snapshot_items(), get_event_document(), get_knowledge(), get_lesson(), get_memory() (+19 more)

### Community 46 - "AgentRegistry"
Cohesion: 0.09
Nodes (7): AgentConnection, AgentRegistry, _build_prompt(), consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent(), send_cancel()

### Community 48 - "._process_with_llm"
Cohesion: 0.05
Nodes (7): _BatchContext, _clear_recall_pulses(), _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), _with_recall_cleanup(), wrapper()

### Community 49 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 50 - "agents/__init__.py"
Cohesion: 0.06
Nodes (5): Architect, AgentClient, Developer, __getattr__(), SysAdmin

### Community 51 - "ClaudeAdapter"
Cohesion: 0.07
Nodes (8): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMPort, LLMResponse

### Community 52 - "dispatch.py"
Cohesion: 0.09
Nodes (19): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), record_token_usage(), get_quota_registry() (+11 more)

### Community 53 - "cortex/types.ts"
Cohesion: 0.10
Nodes (36): getEventPulses(), EventSource, TopologyEdge, TopologyNode, CortexInspectorRail(), CortexInspectorRailProps, InspectorRailTab, TABS (+28 more)

### Community 54 - "observations_reporter.py"
Cohesion: 0.08
Nodes (19): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, acquire_raw_genai(), extract_genai_usage() (+11 more)

### Community 55 - "formatter.py"
Cohesion: 0.07
Nodes (20): build_access_denied_home_view(), build_event_report_md(), build_home_tab_view(), build_onboarding_home_tab_view(), _context_line(), create_feedback_block(), _replace(), _format_attachments_summary() (+12 more)

### Community 56 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 57 - "agent_ws_handler.py"
Cohesion: 0.11
Nodes (14): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _heartbeat() (+6 more)

### Community 58 - "VcsPlatformPort"
Cohesion: 0.07
Nodes (6): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), VcsWorkItem, VcsPlatformPort

### Community 59 - "create_schedule"
Cohesion: 0.05
Nodes (11): RefineRequest, RefineResponse, _assert_schedule_mutate(), create_schedule(), delete_schedule(), get_schedule(), list_schedules(), _load_brain_context() (+3 more)

### Community 60 - "graphMerge.ts"
Cohesion: 0.09
Nodes (37): ActiveEvent, CognitiveTopologyResponse, AGENTS, DOMAINS, eventColor(), getExecutiveNeurons(), getStructuralEdges(), HEMISPHERE_X (+29 more)

### Community 61 - "CortexGraph.tsx"
Cohesion: 0.08
Nodes (23): CortexGraph(), SIGMA_SETTINGS, SIGMA_STYLE, DragAndEdgeHandler(), DragAndEdgeHandlerProps, probeWebGLAvailability(), navBtnStyle, NavigationControls() (+15 more)

### Community 62 - "archive_item.py"
Cohesion: 0.09
Nodes (7): FailureLedger, is_oom(), is_transient(), ArchiveItemProcessor, ItemResult, _raw_exceeds_limit(), LedgerReplayBuffer

### Community 63 - "typing"
Cohesion: 0.08
Nodes (9): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3(), is_archive_unavailable(), is_missing_schema(), is_saturated(), conn_kwargs() (+1 more)

### Community 64 - "TaskTokenRedisAdapter"
Cohesion: 0.11
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 66 - ".start_event_loop"
Cohesion: 0.07
Nodes (4): set_flow_collector(), _QueueEntry, StateWatcher, _Subscription

### Community 67 - "math"
Cohesion: 0.08
Nodes (7): _parse_ceiling_ratio(), QuotaPoolRegistry, _parse_priority_aging_sec(), QuotaExhaustedError, QuotaTracker, RequestExceedsBurstError, _stale_reservation_ttl_s()

### Community 68 - "redact_pii"
Cohesion: 0.08
Nodes (14): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _sanitize_recalled() (+6 more)

### Community 69 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 71 - "CortexPage.tsx"
Cohesion: 0.12
Nodes (33): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getKnowledgeById(), getMemory(), TopologyCommunity, CortexPage(), EXEC_TYPES (+25 more)

### Community 72 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 73 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.08
Nodes (4): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnPollResult, SpawnStatus

### Community 74 - "create_adapter"
Cohesion: 0.07
Nodes (8): FilterRule, generate_event_title(), get_adapter(), _get_semaphore(), spawn_event_namer_task(), create_adapter(), get_quota_tracker(), sanitize_title()

### Community 75 - "handlers_cross_event.py"
Cohesion: 0.08
Nodes (14): _batch_is_terminal_for_flush(), _is_close_phase_fc(), _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), handle_classify_event(), can_transition_to_close(), can_cross_event_mutate() (+6 more)

### Community 76 - "graph/types.ts"
Cohesion: 0.11
Nodes (27): drawNebulaHull(), HullLayerController(), HullLayerControllerProps, traceHullPath(), buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), computeCommunityHulls() (+19 more)

### Community 77 - "archive_sweeper.py"
Cohesion: 0.10
Nodes (11): _accepts_param(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1(), warm_copy_confirmed(), cheap_candidates(), fetch_docs() (+3 more)

### Community 78 - "graphSync.ts"
Cohesion: 0.12
Nodes (24): DEFAULT_TYPE_BUDGET, KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron(), randomKnowledgeRingPosition() (+16 more)

### Community 79 - "event_to_markdown"
Cohesion: 0.09
Nodes (13): _resolve_maintainer_enum(), CIAnalysis, _esc(), _esc_join(), event_to_markdown(), get_github_auth(), _dedupe(), _extract_evidence_maintainer_emails() (+5 more)

### Community 80 - "jira.py"
Cohesion: 0.12
Nodes (11): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+3 more)

### Community 81 - "ArgoCDObserver"
Cohesion: 0.09
Nodes (3): ArgoCDObserver, _extract_app_source(), _load_name_mapping()

### Community 82 - "archive_relief.py"
Cohesion: 0.10
Nodes (6): memory_ratio(), MemoryRelief, relief_attempts(), ZsetKeysetCursor, _missing(), trim_index()

### Community 83 - "ChatInput.tsx"
Cohesion: 0.13
Nodes (23): createChatEvent(), TurnAttachment, AttachmentTray(), AttachmentTrayProps, formatBytes(), ChatInputProps, Draft, LastSubmission (+15 more)

### Community 84 - "json"
Cohesion: 0.12
Nodes (7): AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 86 - "Any"
Cohesion: 0.11
Nodes (4): _process_issue(), VcsContext, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 87 - "FlowCollector"
Cohesion: 0.08
Nodes (7): FlowSnapshot, default_redis_health(), FlowCollector, get_event_flow(), delta(), get_flow_history(), get_flow_redis()

### Community 88 - ".search_reports"
Cohesion: 0.08
Nodes (8): list_reports(), _report_filters(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa(), bulk_read_scope(), _match()

### Community 89 - "archive_consumer.py"
Cohesion: 0.09
Nodes (5): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, cold_tier_ready()

### Community 90 - "archive_rebuild_cursor.py"
Cohesion: 0.13
Nodes (12): clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep(), next_outage_backoff(), parse_cursor() (+4 more)

### Community 91 - "archive_repo_memory.py"
Cohesion: 0.10
Nodes (8): keyset_rows(), OutageSwitch, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key(), sanitize_archive_payload(), ensure_schema()

### Community 92 - "archive_repo_pg.py"
Cohesion: 0.10
Nodes (7): ArchiveCorruptError, ColdLookupResult, build_upsert_args(), decode_event_doc(), PgEventArchiveRepository, sanitize_col(), sanitize_text()

### Community 93 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 94 - "KnowledgeGraphStore"
Cohesion: 0.16
Nodes (4): _acquire(), _acquire_public_slot(), KnowledgeGraphStore, _with_timeout()

### Community 95 - "EscalationRepository"
Cohesion: 0.07
Nodes (3): CortexRepository, EscalationRepository, ReportArchiveRepository

### Community 96 - "ArchiveDatabasePool"
Cohesion: 0.11
Nodes (5): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, resolve_dsn()

### Community 97 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 99 - "._authorize_plan_decision"
Cohesion: 0.13
Nodes (14): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+6 more)

### Community 100 - "nightwatcher_tools.py"
Cohesion: 0.13
Nodes (15): PulseContext, ShiftIncident, ShiftInvestigation, execute_tool(), _handle_consult_deep_memory(), _handle_declare_clusters(), _handle_dispatch_investigation(), _handle_extend_incident() (+7 more)

### Community 101 - "ArchiveTenantFilter"
Cohesion: 0.10
Nodes (7): ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email(), tenant_sql_args(), EventArchiveRepository

### Community 102 - "archive_models.py"
Cohesion: 0.17
Nodes (13): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+5 more)

### Community 103 - "build"
Cohesion: 0.11
Nodes (8): build(), SchemaGuard, build_worker_status_payload(), _is_finite_num(), parse_worker_status(), sanitize_error_name(), publish_worker_status(), WorkerStatusReporter

### Community 105 - "._poll_pr_feedback"
Cohesion: 0.09
Nodes (6): _bot_login(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts()

### Community 106 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 107 - "cli-setup.js"
Cohesion: 0.12
Nodes (24): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+16 more)

### Community 110 - "observations_mgmt.py"
Cohesion: 0.11
Nodes (9): render_pdf(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report(), rename_observation(), RenameRequest (+1 more)

### Community 115 - "binding_resolver.py"
Cohesion: 0.14
Nodes (13): _BindingSnapshot, current_cache_gen(), _current_gen(), get_all_team_slack_channels(), get_cached_bindings(), _get_lock(), _load_snapshot(), _match_snap_team() (+5 more)

### Community 116 - "orbitalPhysics.ts"
Cohesion: 0.16
Nodes (23): GraphLoaderProps, CortexView, MergedGraphData, WorkingSetRefs, PhysicsControllerProps, PulseEffectsOverlayProps, CommunitySeed, computeCommunityMotion() (+15 more)

### Community 117 - "_handle_wake_register"
Cohesion: 0.11
Nodes (3): _handle_wake_register(), TaskBridge, TaskTokenClaims

### Community 118 - "ephemeral_provisioner.py"
Cohesion: 0.09
Nodes (5): RegNonceSecretPort, DispatchMetrics, SpawnFailed, SpawnHealthPort, get_task_token_mode()

### Community 120 - "NightwatcherObserver"
Cohesion: 0.14
Nodes (3): ShiftReport, _env_float(), NightwatcherObserver

### Community 122 - "jira_incident.py"
Cohesion: 0.12
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 123 - "TokenUtilizationPage.tsx"
Cohesion: 0.20
Nodes (17): getFlowHistory(), getLlmTelemetry(), FlowSnapshot, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES, SparkCard(), SparkCardProps (+9 more)

### Community 126 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 130 - "types.py"
Cohesion: 0.13
Nodes (10): _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), parse_timeout_env(), process_stream_call_syntax_buffer(), resolve_stream_timeouts(), _split_partial_control_token(), strip_trailing_partial_control_token() (+2 more)

### Community 132 - "reconcile.py"
Cohesion: 0.19
Nodes (9): _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main(), _parse_frontmatter() (+1 more)

### Community 133 - "claude-guard.js"
Cohesion: 0.15
Nodes (16): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+8 more)

### Community 134 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 135 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 139 - "slack_iam_blocks.py"
Cohesion: 0.23
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 140 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 141 - "archivist_worker.py"
Cohesion: 0.17
Nodes (7): run_loop(), touch_health(), _loop(), main(), _parse_interval(), touch_health(), redis_selftest()

### Community 147 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (15): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+7 more)

### Community 151 - "compress_contents"
Cohesion: 0.16
Nodes (8): compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), format_prune_notice(), _is_event_state_msg(), _part_char_size(), prune_notice_count()

### Community 152 - "nightwatcher_prompt.py"
Cohesion: 0.15
Nodes (7): build_manifest_table(), build_report_iteration_prompt(), build_summary_prompt(), build_system_prompt(), extract_event_links(), extract_full_links(), normalize_gitlab_host()

### Community 154 - "K8sNonceSecretAdapter"
Cohesion: 0.21
Nodes (3): _event_label_value(), K8sNonceSecretAdapter, _secret_name()

### Community 155 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 159 - "NeuronInfoPanel.tsx"
Cohesion: 0.21
Nodes (11): asNumber(), asString(), asStringArray(), Badge(), colorForType(), describeNeuron(), FALLBACK_COLORS, Hdr() (+3 more)

### Community 160 - "generate_map.py"
Cohesion: 0.21
Nodes (6): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 164 - "IncidentAdapterPort"
Cohesion: 0.14
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 166 - "base_client.py"
Cohesion: 0.19
Nodes (4): _check_security(), safe_execution(), wrapper(), SecurityError

### Community 167 - "nightwatcher.py"
Cohesion: 0.15
Nodes (4): _env_int(), build_extend_tool(), build_report_tool(), build_summary_tool()

### Community 168 - "handlers_planning.py"
Cohesion: 0.24
Nodes (6): _auto_complete_step(), _canonical_role(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 169 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 171 - "JenkinsPlatformPort"
Cohesion: 0.17
Nodes (3): BuildDetails, JenkinsPlatformPort, JobRunState

### Community 174 - "has_unevaluated_close_blocker"
Cohesion: 0.20
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 176 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 180 - "prefix_builder.py"
Cohesion: 0.29
Nodes (5): build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json(), sha8_text()

### Community 182 - "fermatLayout.ts"
Cohesion: 0.27
Nodes (10): DUST_BELT_INNER_R, DUST_BELT_OUTER_R, hashUnitSigned(), layoutNebulae(), layoutOrbit(), MAX_ORBIT_DISCS, ORBIT_EVEN_TIER_R, ORBIT_ODD_TIER_R (+2 more)

### Community 190 - "._run_clustering_agent"
Cohesion: 0.25
Nodes (3): _fallback_platform(), reconcile_cluster_plan(), salvage_cluster_plan()

### Community 196 - "list_failed_stages"
Cohesion: 0.25
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 197 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 198 - "subreaper.py"
Cohesion: 0.38
Nodes (3): handler(), main(), setup_subreaper()

### Community 201 - "._run_analysis_loop"
Cohesion: 0.33
Nodes (3): _append_user_turn(), _finalize_analysis_handover(), get_phase_tools()

### Community 204 - "followup_context.py"
Cohesion: 0.48
Nodes (3): _age_str(), build_followup_context(), build_followup_turns()

### Community 209 - "build_gate_context"
Cohesion: 0.33
Nodes (3): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len()

### Community 212 - "get_task_token_port"
Cohesion: 0.33
Nodes (3): get_task_token_port(), agent_ws_endpoint(), websocket_endpoint()

## Knowledge Gaps
- **97 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `state/__init__.py`, `live_api_adapter.py`, `tenant_http_helpers.py`, `queue.py`, `ConversationTurn`, `._write_event_in_pipe`, `dashboard_ws.py`, `main.py`, `blackboard.py`, `EventEvidence`, `brain.py`, `logging`, `Brain`, `EventDocument`, `DashboardWSAdapter`, `os`, `HeadhunterJira`, `ScheduleRepository`, `slack.py`, `nightwatcher.py`, `headhunter_pending_todos`, `KargoObserver`, `observations_reporter.py`, `agent_ws_handler.py`, `create_schedule`, `archive_item.py`, `ArchiveReportWriter`, `create_adapter`, `handlers_cross_event.py`, `archive_sweeper.py`, `jira.py`, `archive_relief.py`, `FlowCollector`, `.search_reports`, `archive_repo_pg.py`, `PulseBatch`, `nightwatcher_tools.py`, `build`, `observations_mgmt.py`, `LiveAPIAdapter`, `BrainSkillLoader`, `NightwatcherObserver`?**
  _High betweenness centrality (0.131) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.007825295723384895 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `PrincipalContext`, `ConversationTurn`, `dashboard_ws.py`, `JarvisPeerPort`, `main.py`, `blackboard.py`, `EventEvidence`, `BrainIntrospectionPort`, `brain.py`, `AgentSessionStore`, `._run_agent_task`, `EventDocument`, `DashboardWSAdapter`, `slack.py`, `IdleTimeoutManager`, `ReconcileScheduler`, `._process_with_llm`, `SentenceChunker`, `ReflexSearcher`, `agents/__init__.py`, `._extract_context_flags`, `._resolve_llm_params`, `._get_graph_recall`, `.start_event_loop`, `._detect_repetition_collapse`, `event_to_markdown`, `FlowCollector`, `.set_headhunter_close_signal`, `PulseBatch`, `._close_and_broadcast`, `BrainSkillLoader`, `.enforce_domain_override`?**
  _High betweenness centrality (0.053) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `tenant_http_helpers.py` be split into smaller, more focused modules?**
  _Cohesion score 0.025124378109452738 - nodes in this community are weakly interconnected._
- **Why does `EventEvidence` connect `EventEvidence` to `BlackboardState`, `live_api_adapter.py`, `queue.py`, `dashboard_ws.py`, `.create_review_feedback_event`, `Archivist`, `is_tenancy_enforced`, `GitLabPlatform`, `.create_platform_event`, `blackboard.py`, `EventRepository`, `brain.py`, `logging`, `JenkinsObserver`, `Brain`, `EventDocument`, `DashboardWSAdapter`, `os`, `HeadhunterJira`, `time`, `slack.py`, `Aligner`, `TimeKeeperObserver`, `event_to_markdown`, `BoolOutcome`, `GitHubPlatform`, `LiveAPIAdapter`?**
  _High betweenness centrality (0.041) - this node is a cross-community bridge._