# Graph Report - Blackboard  (2026-12-27)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8244 nodes · 22404 edges · 228 communities (133 shown, 95 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1789 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `39828be5`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- typing
- Brain
- dependencies.py
- queue.py
- ConversationTurn
- re
- client.ts
- GitHubPlatform
- IAMError
- IAMDatabasePool
- TurnBubble.tsx
- brain.py
- IAMRepositoryPort
- CortexPage.tsx
- api/types.ts
- BaseModel
- IAMNotFoundError
- credentials.js
- EventDocument
- iam.ts
- WorkspaceInspector.tsx
- EventRepository
- auth.py
- GitLabPlatform
- tool_gates.py
- EventSidebar.tsx
- Any
- ._process_with_llm
- Headhunter
- gemini_client.py
- is_tenancy_enforced
- main.py
- PrincipalContext
- FailureLedger
- agent_ws_handler.py
- ref_react
- App.tsx
- .get_graph_data
- AgentRegistry
- ref_lucide_react
- cli-executor.js
- ws-client.js
- jenkins-mcp.js
- dashboard_ws.py
- BrainSkillLoader
- Aligner
- Archivist
- BoolOutcome
- agents/__init__.py
- ArchitectureGraph.tsx
- iam/models.py
- TokenMeter
- DashboardWSAdapter
- ZsetKeysetCursor
- JarvisMemoryPage.tsx
- ReconcileScheduler
- llm/__init__.py
- handlers_integration.py
- get_quota_registry
- _BrainToolContext
- runtime.py
- KargoObserver
- formatter.py
- KnowledgeGraphStore
- reconcile.py
- EphemeralProvisioner
- binding_resolver.py
- nightwatcher.py
- .start_event_loop
- SlackChannel
- storage-recycler.js
- handlers_lookup.py
- VcsPlatformPort
- slack_approvals.py
- NightwatcherObserver
- ._drain_platform_phase_ab
- slack_iam_blocks.py
- infer_tenant_stamp
- build
- ArchiveUnavailableError
- _run
- src/models.py
- iam_me.py
- graphMerge.ts
- TaskTokenRedisAdapter
- ._get
- useTimeKeeper.ts
- cache.py
- CortexGraph.tsx
- KubernetesSpawnHealthAdapter
- ColdLookupStatus
- archive_repo_memory.py
- fileAttachments.ts
- QuotaTracker
- ArgoCDObserver
- observations_mgmt.py
- TokenUsage
- types.py
- llm_error_classifier.py
- LiveAPIAdapter
- ArchiveTenantFilter
- slack.py
- jenkins.py
- archive_models.py
- SlackAccessGate
- graphSync.ts
- ws_tenancy.py
- JenkinsAdapter
- EventArchiveRepository
- claude-guard.js
- cli-setup.js
- PulseBatch
- ReflexSearcher
- AsyncGitHubClient
- GitHubAppAuth
- .list_observations
- ColdReadTier
- state.js
- topology_assembler.py
- ._handle_tool_call
- record_token_usage
- start_headhunter_task
- HeadhunterCircuitBreaker
- orbitalPhysics.ts
- catalog-skills.js
- JarvisPeerPort
- build_onboarding_cta_blocks
- schema.py
- ColdLookupResult
- ObservationRepository
- ShiftsPage.tsx
- slack_signing.py
- JenkinsPlatformPort
- JiraIncidentAdapter
- OIDCKeyAdapter
- VectorStore
- compress_contents
- MultiInstallationManager
- HullLayerController.tsx
- K8sNonceSecretAdapter
- AgentSessionStore
- JenkinsObserver
- EscalationRepository
- RedisClient
- HeadhunterJira
- _report_filters
- .scroll
- ._extract_context_flags
- ._poll_and_stage
- IdleTimeoutManager
- usage-tracker.js
- ._process_message
- ._process_candidates
- WebGLContextGuard.tsx
- ._connect
- is_defer_event_available
- InMemoryEventArchiveRepository
- GitLabTokenAuth
- fermatLayout.ts
- adf_to_markdown
- ._triage_and_build_evidence
- has_unevaluated_close_blocker
- .has_reeval_signal
- BrainLifecyclePort
- llm_stats
- ArchiveReportWriter
- ._create_system_review_event
- ConversationMessage
- list_failed_stages
- ._detect_repetition_collapse
- QuotaExhaustedError
- decay_cutoff_index
- update_notebook_note
- prefetch_journal_stamps
- useWebGLRecovery.ts
- _compute_processed_up_to
- TimeKeeperObserver
- OIDCKeyPrewarmMiddleware
- list_incidents
- sweep_dangling_approvals
- dex_proxy
- dismiss_proposals
- submit_feedback
- _NoAliasSafeLoader
- archive_tenant_sql.py
- turn_decay.py
- get_intermediate_tools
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
- `_filter_journal_entries_for_caller()` --uses--> `BlackboardState`  [INFERRED]
  src/agents/handlers_lookup.py → src/state/blackboard.py
- `handle_list_observations()` --uses--> `BlackboardState`  [INFERRED]
  src/agents/handlers_observations.py → src/state/blackboard.py

## Import Cycles
- None detected.

## Communities (228 total, 95 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (6): set_blackboard(), delete_notebook_note(), get_report(), get_shift_detail(), list_shifts(), BlackboardState

### Community 1 - "typing"
Cohesion: 0.03
Nodes (32): _env_flag(), _parse_job_metadata(), create_adapter(), _parse_priority_aging_sec(), _stale_reservation_ttl_s(), _load_name_mapping(), _aggregate_wip_by_team(), collect_redis_health() (+24 more)

### Community 2 - "Brain"
Cohesion: 0.02
Nodes (11): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _sanitize_error_text(), DispatchMeta (+3 more)

### Community 3 - "dependencies.py"
Cohesion: 0.03
Nodes (59): require_authenticated_if_enabled(), get_aligner(), get_architect(), get_argocd_observer(), get_blackboard(), get_developer(), get_kargo_observer(), get_kg_store() (+51 more)

### Community 4 - "queue.py"
Cohesion: 0.03
Nodes (86): resolve_lesson_source_team_id(), get_token_meter(), get_archivist(), get_brain(), EventStatus, _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items() (+78 more)

### Community 5 - "ConversationTurn"
Cohesion: 0.04
Nodes (62): emit_tool_result(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_recall_pruned_turns(), _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn() (+54 more)

### Community 6 - "re"
Cohesion: 0.03
Nodes (56): _sanitize_lesson_text(), _apply_sibling_signature(), build_function_response(), build_single_function_response(), extract_model_parts(), format_evidence_decay_reference(), _get_part_sig(), _is_empty_carrier_dict() (+48 more)

### Community 7 - "client.ts"
Cohesion: 0.04
Nodes (118): ApiError, approveEvent(), bulkDeleteObservations(), deleteObservation(), exportObservations(), ExtractionResult, fetchApi(), generateObservationsReport() (+110 more)

### Community 8 - "GitHubPlatform"
Cohesion: 0.02
Nodes (11): _bot_login(), GitHubPlatform, _consider(), _add_fail(), _poll_one(), _one(), _poll_one(), _is_slash_command_only() (+3 more)

### Community 9 - "IAMError"
Cohesion: 0.05
Nodes (46): invalidate_binding_cache(), IAMError, get_iam_cache(), create_binding(), delete_binding(), _invalidate_bindings(), list_bindings(), update_binding() (+38 more)

### Community 10 - "IAMDatabasePool"
Cohesion: 0.05
Nodes (49): DuplicatePendingRequestError, TeamMembershipClaim, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins() (+41 more)

### Community 11 - "TurnBubble.tsx"
Cohesion: 0.05
Nodes (76): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), getReport(), getReports(), submitFeedback(), MessageStatus (+68 more)

### Community 12 - "brain.py"
Cohesion: 0.04
Nodes (50): _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _cancel_reflex_searcher() (+42 more)

### Community 13 - "IAMRepositoryPort"
Cohesion: 0.04
Nodes (16): MemoryOnboardingMixin, DecisionOutcome, OnboardingResult, AuthzCachePort, GroupProviderPort, IAMRepositoryPort, IamNotifierPort, IAMOnboardingPort (+8 more)

### Community 14 - "CortexPage.tsx"
Cohesion: 0.05
Nodes (88): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getEventPulses(), getKnowledgeById(), getMemory(), getRecentPulses(), ActiveEvent (+80 more)

### Community 15 - "api/types.ts"
Cohesion: 0.03
Nodes (85): getLlmTelemetry(), getTokenRollup(), submitApprovalDecision(), fetchMyPendingRequests(), patchMyPreferences(), submitOnboarding(), AdminSource, Agent (+77 more)

### Community 16 - "BaseModel"
Cohesion: 0.03
Nodes (22): ApprovalCommitResult, ArchitectureEvent, ChatRequest, ChatResponse, EventInput, EventMetrics, FlowMetricsResponse, GraphEdge (+14 more)

### Community 17 - "IAMNotFoundError"
Cohesion: 0.06
Nodes (17): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, IAMNotFoundError, IdpManagedError (+9 more)

### Community 18 - "credentials.js"
Cohesion: 0.05
Nodes (81): removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), writeAgyMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto (+73 more)

### Community 19 - "EventDocument"
Cohesion: 0.03
Nodes (18): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+10 more)

### Community 20 - "iam.ts"
Cohesion: 0.10
Nodes (74): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+66 more)

### Community 21 - "WorkspaceInspector.tsx"
Cohesion: 0.05
Nodes (64): AppConfig, CiContext, ConversationTurn, TokenUsageDict, ActivityStream(), CiContextCard(), CiContextCardProps, ConsoleTailBlock() (+56 more)

### Community 23 - "auth.py"
Cohesion: 0.06
Nodes (36): can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_auth_enabled() (+28 more)

### Community 24 - "GitLabPlatform"
Cohesion: 0.05
Nodes (6): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 25 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 26 - "EventSidebar.tsx"
Cohesion: 0.06
Nodes (65): HeadhunterTodo, AgentRegistryEntry, AgentRegistryPanel(), formatConnectedSince(), DeferCountdownBar(), STATUS_COLORS, TICKET_COLORS, TicketNodeComponent() (+57 more)

### Community 27 - "Any"
Cohesion: 0.03
Nodes (15): _filter_journal_entries_for_caller(), get_flow_collector(), FlowSnapshot, default_redis_health(), FlowCollector, get_flow_history(), get_flow_metrics(), get_flow_redis() (+7 more)

### Community 28 - "._process_with_llm"
Cohesion: 0.03
Nodes (15): _batch_is_terminal_for_flush(), _BatchContext, _ensure_recall_tool_if_needed(), _is_close_phase_fc(), _QuotaShedState, _retry_backoff_delay(), _wait_for_user_admissible(), can_transition_to_close() (+7 more)

### Community 29 - "Headhunter"
Cohesion: 0.05
Nodes (5): Headhunter, _process_issue(), HeadhunterOperationError, VcsContext, _validate_plan_yaml()

### Community 30 - "gemini_client.py"
Cohesion: 0.06
Nodes (24): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+16 more)

### Community 31 - "is_tenancy_enforced"
Cohesion: 0.06
Nodes (18): spawn_event_namer_task(), format_event_summary(), admit_slack_user(), _safe_stash(), handle_app_home_opened(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command() (+10 more)

### Community 32 - "main.py"
Cohesion: 0.04
Nodes (25): set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_archive_pool(), set_agents(), set_archive_pool(), set_archivist() (+17 more)

### Community 33 - "PrincipalContext"
Cohesion: 0.04
Nodes (24): UserContext, _is_external_d8_request(), _renew_if_valid_path(), resolve_d8_optional_caller(), _build_principal(), extract_task_token(), get_task_token_missing_counts(), reset_task_token_missing_counts() (+16 more)

### Community 34 - "FailureLedger"
Cohesion: 0.04
Nodes (14): Backoff, ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient(), ArchiveItemProcessor, ItemResult, _raw_exceeds_limit() (+6 more)

### Community 35 - "agent_ws_handler.py"
Cohesion: 0.07
Nodes (20): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+12 more)

### Community 36 - "ref_react"
Cohesion: 0.06
Nodes (58): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), deleteNote(), ExtractedCorrection (+50 more)

### Community 37 - "App.tsx"
Cohesion: 0.06
Nodes (49): getConfig(), getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setScopeHeaderGetter(), setTokenGetter(), setWSAuthFailureCallback(), updateEventTitle() (+41 more)

### Community 38 - ".get_graph_data"
Cohesion: 0.04
Nodes (10): AppNode, GraphNode, TicketNode, get_event_document(), report_tampering(), get_service_details(), get_topology(), list_services() (+2 more)

### Community 39 - "AgentRegistry"
Cohesion: 0.06
Nodes (8): AgentConnection, AgentRegistry, _build_prompt(), consume_wake_task(), dispatch_to_agent(), send_cancel(), TaskBridge, set_registry_and_bridge()

### Community 40 - "ref_lucide_react"
Cohesion: 0.07
Nodes (44): createChatEvent(), TurnAttachment, AgentStreamCard(), AgentStreamCardProps, MessageCards(), AttachmentTray(), AttachmentTrayProps, formatBytes() (+36 more)

### Community 41 - "cli-executor.js"
Cohesion: 0.07
Nodes (52): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+44 more)

### Community 42 - "ws-client.js"
Cohesion: 0.06
Nodes (50): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+42 more)

### Community 43 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 44 - "dashboard_ws.py"
Cohesion: 0.09
Nodes (26): _parse_ws_attachments(), can_append_message(), prompt_display_name(), resolve_chat_stamp(), resolve_followup_stamp(), TurnAttachment, ChatEventRequest, ChatEventResponse (+18 more)

### Community 45 - "BrainSkillLoader"
Cohesion: 0.04
Nodes (4): BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort, BroadcastPort

### Community 49 - "agents/__init__.py"
Cohesion: 0.05
Nodes (9): Architect, AgentClient, Developer, _check_security(), __getattr__(), safe_execution(), wrapper(), SecurityError (+1 more)

### Community 50 - "ArchitectureGraph.tsx"
Cohesion: 0.06
Nodes (42): ArchitectureEvent, GraphResponse, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout() (+34 more)

### Community 51 - "iam/models.py"
Cohesion: 0.09
Nodes (18): parse_onboarding_view_state(), register_iam_action_handlers(), register_onboarding_handlers(), _handle_view(), _resolve_and_submit(), IAMDatabaseUnavailableError, IAMForbiddenError, IAMValidationError (+10 more)

### Community 52 - "TokenMeter"
Cohesion: 0.05
Nodes (10): BoundedTeamCounter, normalize_location(), normalize_model_id(), normalize_team_id(), _zero_bucket(), BoundedModelCounter, record_and_log_token_usage(), _sanitize_log_field() (+2 more)

### Community 53 - "DashboardWSAdapter"
Cohesion: 0.09
Nodes (10): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _split_bindings(), _strip_expired_roles(), resolve_approval_identity(), execute_approval_decision() (+2 more)

### Community 54 - "ZsetKeysetCursor"
Cohesion: 0.06
Nodes (10): ArchiveAlertEvaluator, IntervalGate, MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), ZsetKeysetCursor, _missing() (+2 more)

### Community 55 - "JarvisMemoryPage.tsx"
Cohesion: 0.07
Nodes (44): dismissProposals(), EnhancementProposal, getFlowMetrics(), getHandoffReports(), getProposals(), HandoffReport, FlowMetrics, Dashboard() (+36 more)

### Community 56 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 57 - "llm/__init__.py"
Cohesion: 0.07
Nodes (9): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMPort, LLMResponse (+1 more)

### Community 58 - "handlers_integration.py"
Cohesion: 0.07
Nodes (24): handle_refresh_github_context(), _emit(), _is_darwin_reentrant_caller(), _is_positive_int(), jenkins_retrigger_cooldown_key(), _parse_poll_interval(), _resolve_maintainer_enum(), _resolve_slack_user() (+16 more)

### Community 59 - "get_quota_registry"
Cohesion: 0.08
Nodes (21): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, get_quota_registry(), acquire_raw_genai() (+13 more)

### Community 61 - "runtime.py"
Cohesion: 0.08
Nodes (21): collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop(), init_iam_lifespan() (+13 more)

### Community 62 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 63 - "formatter.py"
Cohesion: 0.07
Nodes (24): build_approval_blocks(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), build_access_denied_home_view(), build_event_report_md() (+16 more)

### Community 64 - "KnowledgeGraphStore"
Cohesion: 0.09
Nodes (13): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire() (+5 more)

### Community 65 - "reconcile.py"
Cohesion: 0.07
Nodes (19): handler(), main(), setup_subreaper(), sanitize_redis_port(), _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry() (+11 more)

### Community 66 - "EphemeralProvisioner"
Cohesion: 0.06
Nodes (5): RegNonceSecretPort, DispatchMetrics, EphemeralProvisioner, SpawnFailed, SpawnHealthPort

### Community 67 - "binding_resolver.py"
Cohesion: 0.08
Nodes (18): _degraded_allowed(), resolve_slack_followup_stamp(), resolve_slack_intake_stamp(), canonical_workspace_id(), _priv(), resolve_interactive_scope(), TenantStamp, _BindingSnapshot (+10 more)

### Community 68 - "nightwatcher.py"
Cohesion: 0.09
Nodes (22): ShiftIncident, ShiftInvestigation, build_extend_tool(), build_report_tool(), build_summary_tool(), _env_float(), execute_tool(), _fallback_platform() (+14 more)

### Community 69 - ".start_event_loop"
Cohesion: 0.06
Nodes (6): get_quota_tracker(), get_infra_notify(), set_flow_collector(), _QueueEntry, StateWatcher, _Subscription

### Community 70 - "SlackChannel"
Cohesion: 0.07
Nodes (5): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel, resolve_slack_target_channel()

### Community 71 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 72 - "handlers_lookup.py"
Cohesion: 0.07
Nodes (18): generate_event_title(), get_adapter(), _get_semaphore(), _safe_int(), _format_bounded_journal(), handle_consult_deep_memory(), handle_lookup_journal(), _safe_seconds() (+10 more)

### Community 73 - "VcsPlatformPort"
Cohesion: 0.07
Nodes (3): _get_canonical_or_alias(), VcsWorkItem, VcsPlatformPort

### Community 74 - "slack_approvals.py"
Cohesion: 0.11
Nodes (20): get_user_from_slack(), build_writein_modal(), verify_writein_metadata(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context() (+12 more)

### Community 75 - "NightwatcherObserver"
Cohesion: 0.08
Nodes (8): ShiftReport, _append_user_turn(), _count_failed_clusters(), _describe_stream_timeout_failure(), _env_int(), NightwatcherObserver, _finalize_analysis_handover(), _sanitize_single_line()

### Community 76 - "._drain_platform_phase_ab"
Cohesion: 0.07
Nodes (9): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _try_queue_issue(), _on_gl_phase_b_settled() (+1 more)

### Community 77 - "slack_iam_blocks.py"
Cohesion: 0.11
Nodes (9): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note() (+1 more)

### Community 78 - "infer_tenant_stamp"
Cohesion: 0.09
Nodes (16): _can_access(), can_mutate_tenant_item(), can_view_tenant_item(), _f(), _has_role(), infer_tenant_stamp(), _is_priv_owner(), is_private_casual_general() (+8 more)

### Community 79 - "build"
Cohesion: 0.08
Nodes (11): make_token_flusher(), _flush_tokens(), run_loop(), touch_health(), build(), _loop(), main(), _parse_interval() (+3 more)

### Community 80 - "ArchiveUnavailableError"
Cohesion: 0.08
Nodes (8): ArchiveBreaker, in_bulk_read(), is_soft_failure(), stored_copy_matches(), ArchiveUnavailableError, ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 81 - "_run"
Cohesion: 0.13
Nodes (3): IAMInternalError, PostgresIAMRepository, _run()

### Community 82 - "src/models.py"
Cohesion: 0.08
Nodes (13): CIAnalysis, EventType, HealthStatus, MessageStatus, NodeType, resolve_event_domain(), StagedEscalation, _esc() (+5 more)

### Community 83 - "iam_me.py"
Cohesion: 0.09
Nodes (12): resolve_principal(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), get_auth_me(), get_iam_health() (+4 more)

### Community 84 - "graphMerge.ts"
Cohesion: 0.11
Nodes (30): buildMergedGraphData(), computeActiveEventRadius(), EXEC_TYPES, formatCommunityLabel(), getNeuronColor(), getNeuronSize(), MergedEdge, MergedNode (+22 more)

### Community 85 - "TaskTokenRedisAdapter"
Cohesion: 0.12
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 87 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 88 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 89 - "CortexGraph.tsx"
Cohesion: 0.13
Nodes (19): CortexGraph(), SIGMA_SETTINGS, SIGMA_STYLE, DragAndEdgeHandler(), DragAndEdgeHandlerProps, GraphLoader(), GraphLoaderProps, writeNodePosition() (+11 more)

### Community 90 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.08
Nodes (4): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnPollResult, SpawnStatus

### Community 91 - "ColdLookupStatus"
Cohesion: 0.12
Nodes (13): clear_deep(), reschedule_or_dead(), safe_cold_get(), ColdLookupStatus, ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep(), next_outage_backoff() (+5 more)

### Community 92 - "archive_repo_memory.py"
Cohesion: 0.11
Nodes (9): keyset_rows(), OutageSwitch, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key(), sanitize_archive_payload(), sanitize_col() (+1 more)

### Community 93 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 94 - "QuotaTracker"
Cohesion: 0.09
Nodes (6): is_enmaas_enabled(), _parse_ceiling_ratio(), parse_tpm_limit(), QuotaPoolRegistry, reset_quota_registry(), QuotaTracker

### Community 96 - "observations_mgmt.py"
Cohesion: 0.10
Nodes (10): get_report_client(), render_pdf(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report(), rename_observation() (+2 more)

### Community 97 - "TokenUsage"
Cohesion: 0.13
Nodes (13): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), get_default_role_cli_map(), TokenUsage (+5 more)

### Community 98 - "types.py"
Cohesion: 0.10
Nodes (13): _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), is_positive_finite_timeout(), parse_timeout_env(), _patch_enum_fields(), process_stream_call_syntax_buffer(), resolve_stream_timeouts() (+5 more)

### Community 99 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 101 - "ArchiveTenantFilter"
Cohesion: 0.11
Nodes (7): PgReportArchiveRepository, ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email(), tenant_sql_args()

### Community 102 - "slack.py"
Cohesion: 0.11
Nodes (8): table_block_to_code_block(), _PlanDecision, claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt(), _mask_email()

### Community 103 - "jenkins.py"
Cohesion: 0.09
Nodes (12): _annotation_replace(), JobResult, _strip_pipeline_annotations(), _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text() (+4 more)

### Community 104 - "archive_models.py"
Cohesion: 0.20
Nodes (12): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+4 more)

### Community 106 - "graphSync.ts"
Cohesion: 0.14
Nodes (20): DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron() (+12 more)

### Community 107 - "ws_tenancy.py"
Cohesion: 0.13
Nodes (7): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, normalize_resource_key()

### Community 109 - "EventArchiveRepository"
Cohesion: 0.09
Nodes (3): CortexRepository, EventArchiveRepository, ReportArchiveRepository

### Community 110 - "claude-guard.js"
Cohesion: 0.14
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 111 - "cli-setup.js"
Cohesion: 0.13
Nodes (20): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+12 more)

### Community 112 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 114 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 116 - ".list_observations"
Cohesion: 0.10
Nodes (3): get_event_observations(), get_global_observations(), is_valid_event_id()

### Community 117 - "ColdReadTier"
Cohesion: 0.15
Nodes (4): NegativeMissCache, cold_lookup(), ColdReadTier, _found()

### Community 118 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 119 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 124 - "orbitalPhysics.ts"
Cohesion: 0.19
Nodes (18): PhysicsController(), seedWorldFromGraph(), CommunitySeed, computeCommunityMotion(), computeNodeHome(), finiteOr(), getWorldRestPositions(), hashPhase() (+10 more)

### Community 125 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 127 - "build_onboarding_cta_blocks"
Cohesion: 0.18
Nodes (6): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 128 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 129 - "ColdLookupResult"
Cohesion: 0.15
Nodes (4): ArchiveCorruptError, ColdLookupResult, decode_event_doc(), PgEventArchiveRepository

### Community 131 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (15): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+7 more)

### Community 132 - "slack_signing.py"
Cohesion: 0.24
Nodes (8): _handle_open(), derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token(), verify_card_token(), verify_onboarding_token(), _verify_token()

### Community 133 - "JenkinsPlatformPort"
Cohesion: 0.12
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 137 - "compress_contents"
Cohesion: 0.16
Nodes (8): compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), format_prune_notice(), _is_event_state_msg(), _part_char_size(), prune_notice_count()

### Community 139 - "HullLayerController.tsx"
Cohesion: 0.21
Nodes (14): createCachedBucketHullComputer(), drawNebulaHull(), HullLayerController(), HullLayerControllerProps, traceHullPath(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid() (+6 more)

### Community 140 - "K8sNonceSecretAdapter"
Cohesion: 0.21
Nodes (3): _event_label_value(), K8sNonceSecretAdapter, _secret_name()

### Community 141 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 147 - "_report_filters"
Cohesion: 0.19
Nodes (6): list_reports(), _report_filters(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa()

### Community 149 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 153 - "usage-tracker.js"
Cohesion: 0.26
Nodes (10): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+2 more)

### Community 157 - "WebGLContextGuard.tsx"
Cohesion: 0.18
Nodes (6): WebGLContextGuard(), WebGLContextGuardProps, WebGLErrorBoundary, WebGLErrorBoundaryProps, WebGLFallbackCard(), WebGLFallbackCardProps

### Community 161 - "is_defer_event_available"
Cohesion: 0.18
Nodes (6): count_agent_waits_in_dispatch_epoch(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 164 - "fermatLayout.ts"
Cohesion: 0.27
Nodes (10): DUST_BELT_OUTER_R, hashUnitSigned(), layoutNebulae(), layoutOrbit(), MAX_ORBIT_DISCS, ORBIT_EVEN_TIER_R, ORBIT_ODD_TIER_R, placeDustBelt() (+2 more)

### Community 165 - "adf_to_markdown"
Cohesion: 0.40
Nodes (8): _adf_to_text(), adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 168 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 171 - "llm_stats"
Cohesion: 0.25
Nodes (3): llm_stats(), receive_telemetry(), token_rollup()

### Community 178 - "list_failed_stages"
Cohesion: 0.25
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 182 - "decay_cutoff_index"
Cohesion: 0.29
Nodes (3): conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index()

### Community 185 - "useWebGLRecovery.ts"
Cohesion: 0.38
Nodes (6): probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS, STABLE_RESET_MS, useWebGLRecovery()

### Community 186 - "_compute_processed_up_to"
Cohesion: 0.33
Nodes (3): _compute_processed_up_to(), _is_participant_turn(), _is_steering_turn()

## Knowledge Gaps
- **95 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `typing`, `Brain`, `dependencies.py`, `queue.py`, `ConversationTurn`, `re`, `ColdLookupResult`, `brain.py`, `BaseModel`, `HeadhunterJira`, `_report_filters`, `EventDocument`, `auth.py`, `Any`, `is_tenancy_enforced`, `main.py`, `PrincipalContext`, `FailureLedger`, `agent_ws_handler.py`, `.get_graph_data`, `dashboard_ws.py`, `BrainSkillLoader`, `ArchiveReportWriter`, `ConversationMessage`, `DashboardWSAdapter`, `ZsetKeysetCursor`, `update_notebook_note`, `get_quota_registry`, `KargoObserver`, `binding_resolver.py`, `nightwatcher.py`, `sweep_dangling_approvals`, `handlers_lookup.py`, `submit_feedback`, `slack_approvals.py`, `NightwatcherObserver`, `infer_tenant_stamp`, `build`, `src/models.py`, `ColdLookupStatus`, `observations_mgmt.py`, `LiveAPIAdapter`, `slack.py`, `ws_tenancy.py`, `PulseBatch`, `.list_observations`, `ColdReadTier`?**
  _High betweenness centrality (0.128) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.00910643141718839 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `typing`, `dependencies.py`, `queue.py`, `ConversationTurn`, `brain.py`, `AgentSessionStore`, `EventDocument`, `._extract_context_flags`, `IdleTimeoutManager`, `Any`, `._process_with_llm`, `is_tenancy_enforced`, `main.py`, `PrincipalContext`, `._resolve_llm_params`, `dashboard_ws.py`, `BrainSkillLoader`, `agents/__init__.py`, `._detect_repetition_collapse`, `iam/models.py`, `DashboardWSAdapter`, `ReconcileScheduler`, `binding_resolver.py`, `.start_event_loop`, `.count_global_wip`, `src/models.py`, `slack.py`, `ws_tenancy.py`, `PulseBatch`, `ReflexSearcher`, `JarvisPeerPort`?**
  _High betweenness centrality (0.062) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `typing` be split into smaller, more focused modules?**
  _Cohesion score 0.02801511188607963 - nodes in this community are weakly interconnected._
- **Why does `GitHubPlatform` connect `GitHubPlatform` to `queue.py`, `ConversationTurn`, `.extract_github_state_key`, `re`, `.parse_pr_url`, `BoolOutcome`, `AsyncGitHubClient`, `start_headhunter_task`, `HeadhunterCircuitBreaker`, `Headhunter`, `is_tenancy_enforced`?**
  _High betweenness centrality (0.046) - this node is a cross-community bridge._