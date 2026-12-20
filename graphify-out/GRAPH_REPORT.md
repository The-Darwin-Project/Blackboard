# Graph Report - Blackboard  (2026-12-20)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8073 nodes · 21870 edges · 211 communities (128 shown, 83 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1762 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `81bf7e8c`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- Brain
- queue.py
- tenant_http_helpers.py
- client.ts
- re
- GitHubPlatform
- colors.ts
- brain.py
- IAMError
- GitLabPlatform
- auth.py
- SlackChannel
- Archivist
- AssistanceRequestRecord
- EventSidebar.tsx
- archive_models.py
- ref_react
- slack.py
- iam/models.py
- formatter.py
- Headhunter
- App.tsx
- credentials.js
- IAMDatabasePool
- PrincipalContext
- archive_item.py
- tool_gates.py
- EventRepository
- iam.ts
- dashboard_ws.py
- ConversationTurn
- routes/timekeeper.py
- typing
- gemini_client.py
- WorkspaceInspector.tsx
- agent_ws_handler.py
- EventDocument
- main.py
- api/types.ts
- ._process_with_llm
- ToolContext
- nightwatcher_tools.py
- VcsPlatformPort
- ws-client.js
- jenkins-mcp.js
- cli-executor.js
- agents/__init__.py
- BrainSkillLoader
- DashboardWSAdapter
- ephemeral_provisioner.py
- EventEvidence
- _run
- os
- KargoObserver
- handlers_integration.py
- _BrainToolContext
- ClaudeAdapter
- asyncio
- github_app.py
- BoolOutcome
- flow_collector.py
- Aligner
- AgentRegistry
- is_tenancy_enforced
- ColdLookupStatus
- src/models.py
- IAMRepositoryPort
- HeadhunterCircuitBreaker
- storage-recycler.js
- lifespan.py
- JenkinsObserver
- ZsetKeysetCursor
- slack_iam_blocks.py
- EventChatPanel.tsx
- reconcile.py
- TaskTokenRedisAdapter
- ArchitectureGraph.tsx
- CortexGraph.tsx
- EventDrillDown.tsx
- TokenMeter
- ref_lucide_react
- graph/types.ts
- record_token_usage
- useTimeKeeper.ts
- observations_mgmt.py
- ArchiveDatabasePool
- KnowledgeGraphStore
- fileAttachments.ts
- types.py
- dispatch.py
- state/ports.py
- TopologyRepository
- LiveAPIAdapter
- EphemeralProvisioner
- ArgoCDObserver
- llm_error_classifier.py
- build
- cli-setup.js
- PulseBatch
- HeadhunterJira
- SlackAccessGate
- .start_event_loop
- JenkinsAdapter
- OperationTimeline.tsx
- TokenUtilizationPage.tsx
- attachments.py
- jira_incident.py
- ._handle_tool_call
- jenkins_observer.py
- GitHubAppAuth
- ReflexSearcher
- reports.py
- claude-guard.js
- state.js
- jenkins.py
- FairQueue
- topology_assembler.py
- BaseModel
- catalog-skills.js
- json
- JarvisPeerPort
- FlowCollector
- ReconcileScheduler
- ObservationRepository
- ShiftsPage.tsx
- ScheduleCreateRequest
- EscalationRepository
- RedisClient
- OIDCKeyAdapter
- compress_contents
- maintainers.py
- K8sNonceSecretAdapter
- AgentSessionStore
- ._process_candidates
- NodeDiamondProgram.ts
- ScheduleRepository
- ArchiveAlertEvaluator
- Protocol
- ._connect
- FilterRule
- ._extract_context_flags
- build_gate_context
- evaluate_gates
- IncidentAdapterPort
- get_current_shift
- IdleTimeoutManager
- JarvisMemoryPage.tsx
- NeuronInfoPanel.tsx
- format_jira_for_llm
- adf_to_markdown
- has_unevaluated_close_blocker
- usage-tracker.js
- GitLabTokenAuth
- cortex-constants.ts
- ._triage_and_build_evidence
- get
- oidc_prewarm.py
- resolve_lesson_source_team_id
- .has_reeval_signal
- _get_canonical_or_alias
- Trigger
- ._poll_resource
- ArchiveReportWriter
- io
- ._create_system_review_event
- ConversationMessage
- update_notebook_note
- llm_stats
- followup_context.py
- _env_flag
- TimeKeeperObserver
- dex_proxy
- agent_ws_endpoint
- .stop_event_loop
- _patch_enum_fields
- ResyncTrigger
- get_intermediate_tools
- colorDim.ts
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
1. `BlackboardState` - 392 edges
2. `Brain` - 182 edges
3. `ConversationTurn` - 164 edges
4. `PrincipalContext` - 153 edges
5. `EventDocument` - 137 edges
6. `ToolContext` - 104 edges
7. `EventRepository` - 102 edges
8. `GitHubPlatform` - 102 edges
9. `GateContext` - 100 edges
10. `fetchApi()` - 90 edges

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

## Communities (211 total, 83 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (13): _filter_journal_entries_for_caller(), AppNode, GraphNode, Service, TicketNode, delete_notebook_note(), get_event_report(), get_service_details() (+5 more)

### Community 1 - "Brain"
Cohesion: 0.02
Nodes (12): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _event_token_tenant(), _is_automated_nudge(), _is_participant_turn() (+4 more)

### Community 2 - "queue.py"
Cohesion: 0.03
Nodes (86): get_token_meter(), get_archivist(), task_token_allows_private_event(), EventStatus, _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items(), apply_lessons() (+78 more)

### Community 3 - "tenant_http_helpers.py"
Cohesion: 0.03
Nodes (55): require_authenticated_if_enabled(), get_blackboard(), get_kg_store(), get_pulse_tracker(), list_agents(), scrub_kg_graph_for_tenant(), FlowMetricsResponse, dismiss_proposals() (+47 more)

### Community 4 - "client.ts"
Cohesion: 0.03
Nodes (125): ApiError, bulkDeleteObservations(), createChatEvent(), deleteObservation(), exportObservations(), ExtractionResult, generateObservationsReport(), getAgents() (+117 more)

### Community 5 - "re"
Cohesion: 0.03
Nodes (45): _sanitize_lesson_text(), _apply_sibling_signature(), build_function_response(), build_single_function_response(), extract_model_parts(), format_evidence_decay_reference(), _get_part_sig(), _is_empty_carrier_dict() (+37 more)

### Community 6 - "GitHubPlatform"
Cohesion: 0.02
Nodes (7): _bot_login(), GitHubPlatform, _add_fail(), _poll_one(), _one(), _poll_one(), _is_slash_command_only()

### Community 7 - "colors.ts"
Cohesion: 0.04
Nodes (84): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), getReport(), getReports(), submitFeedback(), MessageStatus (+76 more)

### Community 8 - "brain.py"
Cohesion: 0.03
Nodes (55): _batch_is_terminal_for_flush(), _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx() (+47 more)

### Community 9 - "IAMError"
Cohesion: 0.04
Nodes (47): require_iam_enabled(), IAMError, IAMInternalError, get_iam_cache(), create_binding(), delete_binding(), _invalidate_bindings(), list_bindings() (+39 more)

### Community 10 - "GitLabPlatform"
Cohesion: 0.04
Nodes (7): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 11 - "auth.py"
Cohesion: 0.05
Nodes (47): can_append_message(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket() (+39 more)

### Community 12 - "SlackChannel"
Cohesion: 0.04
Nodes (16): spawn_event_namer_task(), extract_tables(), format_event_summary(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel, handle_app_home_opened(), handle_app_mention() (+8 more)

### Community 13 - "Archivist"
Cohesion: 0.04
Nodes (4): Archivist, _decode_cursor(), _encode_cursor(), VectorStore

### Community 14 - "AssistanceRequestRecord"
Cohesion: 0.05
Nodes (33): MemoryOnboardingMixin, IAMValidationError, DecisionOutcome, normalize_vcs_username(), OnboardingInput, OnboardingResult, PreferencesInput, validate_display_name() (+25 more)

### Community 15 - "EventSidebar.tsx"
Cohesion: 0.05
Nodes (88): getActiveEvents(), getAlignerPending(), getEventDocument(), getHeadhunterPending(), getHeadhunterStatus(), getJenkinsPending(), getWaitingApprovalEvents(), headhunterItemAction() (+80 more)

### Community 16 - "archive_models.py"
Cohesion: 0.04
Nodes (28): canonical_digest(), keyset_rows(), OutageSwitch, ArchiveUnavailableError, _as_dict(), build_summary_json(), dedup_turn_images(), _evidence() (+20 more)

### Community 17 - "ref_react"
Cohesion: 0.05
Nodes (86): applyLessons(), approveEvent(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), deleteNote() (+78 more)

### Community 18 - "slack.py"
Cohesion: 0.05
Nodes (39): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), register_iam_action_handlers() (+31 more)

### Community 19 - "iam/models.py"
Cohesion: 0.06
Nodes (18): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError, IAMNotFoundError (+10 more)

### Community 20 - "formatter.py"
Cohesion: 0.04
Nodes (45): get_user_from_slack(), build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata() (+37 more)

### Community 21 - "Headhunter"
Cohesion: 0.04
Nodes (14): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+6 more)

### Community 22 - "App.tsx"
Cohesion: 0.05
Nodes (62): getConfig(), getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), DEFAULT_LOGIN_DISCLAIMER, fetchMyPendingRequests() (+54 more)

### Community 23 - "credentials.js"
Cohesion: 0.05
Nodes (78): removeAgyMcpServer(), removeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner() (+70 more)

### Community 24 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (34): IAMDatabasePool, _init_conn(), TeamRecord, append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins(), set_platform_admin() (+26 more)

### Community 25 - "PrincipalContext"
Cohesion: 0.05
Nodes (27): is_effective_iam_active(), _is_external_d8_request(), _renew_if_valid_path(), resolve_d8_optional_caller(), _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass() (+19 more)

### Community 26 - "archive_item.py"
Cohesion: 0.04
Nodes (20): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, stored_copy_matches(), FailureLedger, is_oom(), is_transient() (+12 more)

### Community 27 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 29 - "iam.ts"
Cohesion: 0.11
Nodes (66): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+58 more)

### Community 30 - "dashboard_ws.py"
Cohesion: 0.06
Nodes (29): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, _check_cross_event(), event_session_tenant_kwargs() (+21 more)

### Community 31 - "ConversationTurn"
Cohesion: 0.07
Nodes (41): emit_tool_result(), _safe_int(), _coerce_turn_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_recall_pruned_turns(), _parse_turn_int() (+33 more)

### Community 32 - "routes/timekeeper.py"
Cohesion: 0.05
Nodes (23): UserContext, RefineRequest, RefineResponse, approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config() (+15 more)

### Community 33 - "typing"
Cohesion: 0.06
Nodes (10): bulk_read_scope(), clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, _one(), rebuild_streams(), IntervalGate (+2 more)

### Community 34 - "gemini_client.py"
Cohesion: 0.06
Nodes (22): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+14 more)

### Community 35 - "WorkspaceInspector.tsx"
Cohesion: 0.05
Nodes (61): CiContext, ConversationTurn, AgentStreamCard(), AgentStreamCardProps, MessageCards(), CiContextCard(), CiContextCardProps, ConsoleTailBlock() (+53 more)

### Community 36 - "agent_ws_handler.py"
Cohesion: 0.06
Nodes (19): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+11 more)

### Community 38 - "main.py"
Cohesion: 0.04
Nodes (30): set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner(), get_architect(), get_archive_pool(), get_argocd_observer() (+22 more)

### Community 39 - "api/types.ts"
Cohesion: 0.03
Nodes (65): submitApprovalDecision(), AdminSource, Agent, AppNode, ApprovalEffect, ApprovalOption, ApprovalResolution, AttachmentKind (+57 more)

### Community 40 - "._process_with_llm"
Cohesion: 0.03
Nodes (10): _BatchContext, _ensure_recall_tool_if_needed(), _QuotaShedState, RepetitionCollapse, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes() (+2 more)

### Community 41 - "ToolContext"
Cohesion: 0.06
Nodes (15): _consecutive_tpm_defers(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_select_agent(), _max_tpm_reserve_defers(), _resolve_escalation_scope(), _resolve_event_agent_conn() (+7 more)

### Community 42 - "nightwatcher_tools.py"
Cohesion: 0.06
Nodes (29): PulseContext, ShiftIncident, ShiftInvestigation, StagedEscalation, build_manifest_table(), build_report_iteration_prompt(), build_summary_prompt(), build_system_prompt() (+21 more)

### Community 43 - "VcsPlatformPort"
Cohesion: 0.05
Nodes (4): HeadhunterOperationError, PlatformSnapshot, VcsWorkItem, VcsPlatformPort

### Community 44 - "ws-client.js"
Cohesion: 0.06
Nodes (51): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+43 more)

### Community 45 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 46 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 47 - "agents/__init__.py"
Cohesion: 0.05
Nodes (9): Architect, AgentClient, Developer, _check_security(), __getattr__(), safe_execution(), wrapper(), SecurityError (+1 more)

### Community 48 - "BrainSkillLoader"
Cohesion: 0.04
Nodes (4): BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort, BroadcastPort

### Community 49 - "DashboardWSAdapter"
Cohesion: 0.09
Nodes (7): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _split_bindings(), _strip_expired_roles(), prompt_display_name()

### Community 50 - "ephemeral_provisioner.py"
Cohesion: 0.05
Nodes (7): RegNonceSecretPort, KubernetesSpawnHealthAdapter, _PodHealthState, DispatchMetrics, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 51 - "EventEvidence"
Cohesion: 0.07
Nodes (25): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+17 more)

### Community 52 - "_run"
Cohesion: 0.08
Nodes (6): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 53 - "os"
Cohesion: 0.07
Nodes (21): _get_jira_reporter(), handle_comment_jira_issue(), handle_fetch_jira_issue(), handle_greenwave(), handle_transition_jira_issue(), get_installation_manager(), get_gitlab_auth(), normalize_gitlab_host() (+13 more)

### Community 54 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 55 - "handlers_integration.py"
Cohesion: 0.07
Nodes (23): _alert_wrapper_retrigger(), _do_retrigger(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller(), _is_positive_int() (+15 more)

### Community 57 - "ClaudeAdapter"
Cohesion: 0.06
Nodes (9): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMPort, LLMResponse (+1 more)

### Community 58 - "asyncio"
Cohesion: 0.08
Nodes (20): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, get_quota_registry(), acquire_raw_genai() (+12 more)

### Community 59 - "github_app.py"
Cohesion: 0.07
Nodes (8): AsyncGitHubClient, _handle_rate_limit(), is_shared_installation_manager(), MultiInstallationManager, _paginate_github_get(), parse_github_next_link(), reset_installation_manager(), _safe_parse_int()

### Community 61 - "flow_collector.py"
Cohesion: 0.07
Nodes (13): get_quota_tracker(), is_enmaas_enabled(), _parse_ceiling_ratio(), parse_tpm_limit(), QuotaPoolRegistry, reset_quota_registry(), _parse_priority_aging_sec(), QuotaExhaustedError (+5 more)

### Community 63 - "AgentRegistry"
Cohesion: 0.09
Nodes (5): AgentConnection, AgentRegistry, _build_prompt(), dispatch_to_agent(), send_cancel()

### Community 64 - "is_tenancy_enforced"
Cohesion: 0.08
Nodes (18): on_dm_message(), _BindingSnapshot, current_cache_gen(), _current_gen(), get_all_team_slack_channels(), get_cached_bindings(), _get_lock(), _load_snapshot() (+10 more)

### Community 65 - "ColdLookupStatus"
Cohesion: 0.07
Nodes (12): cold_lookup(), _found(), is_valid_event_id(), journal_event_ids(), lookup_event(), prefetch_journal_stamps(), _uses_tri_state(), ArchiveCorruptError (+4 more)

### Community 66 - "src/models.py"
Cohesion: 0.08
Nodes (14): handle_request_user_approval(), handle_wait_for_user(), resolve_approval_identity(), ApprovalCommitResult, ApprovalOption, ApprovalResolution, PendingApproval, BrainLifecyclePort (+6 more)

### Community 67 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (4): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, UserRecord

### Community 68 - "HeadhunterCircuitBreaker"
Cohesion: 0.05
Nodes (5): HeadhunterCircuitBreaker, PlatformBreakerStatus, on_headhunter_done(), _raise_if_systemic_failure(), start_headhunter_task()

### Community 69 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 70 - "lifespan.py"
Cohesion: 0.08
Nodes (18): invalidate_binding_cache(), collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop() (+10 more)

### Community 72 - "ZsetKeysetCursor"
Cohesion: 0.07
Nodes (9): MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), safe_doc_version(), ZsetKeysetCursor, _missing(), trim_index() (+1 more)

### Community 73 - "slack_iam_blocks.py"
Cohesion: 0.11
Nodes (9): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note() (+1 more)

### Community 74 - "EventChatPanel.tsx"
Cohesion: 0.09
Nodes (28): TokenUsageDict, Dashboard(), EventChatPanelProps, TOKEN_SEGMENTS, GridTile(), GridTileProps, TileType, InlineMarkdownViewer() (+20 more)

### Community 75 - "reconcile.py"
Cohesion: 0.09
Nodes (16): sanitize_redis_port(), _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay(), _build_redis_client() (+8 more)

### Community 76 - "TaskTokenRedisAdapter"
Cohesion: 0.11
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 77 - "ArchitectureGraph.tsx"
Cohesion: 0.09
Nodes (27): HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout(), ArchitectureGraph(), ArchitectureGraphInner() (+19 more)

### Community 78 - "CortexGraph.tsx"
Cohesion: 0.10
Nodes (31): KGServiceEntity, eventColor(), getExecutiveNeurons(), getStructuralEdges(), DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES (+23 more)

### Community 79 - "EventDrillDown.tsx"
Cohesion: 0.10
Nodes (29): getEventPulses(), EventSource, BrainCore(), CortexHeartbeat(), CortexHeartbeatProps, ensureKeyframes(), CortexLiveFeed(), CortexLiveFeedProps (+21 more)

### Community 80 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 81 - "ref_lucide_react"
Cohesion: 0.13
Nodes (24): TurnAttachment, AttachmentTray(), AttachmentTrayProps, formatBytes(), ChatInput(), ChatInputProps, Draft, LastSubmission (+16 more)

### Community 82 - "graph/types.ts"
Cohesion: 0.10
Nodes (24): HullLayerControllerProps, buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), DEFAULT_BASE_CURVATURE (+16 more)

### Community 83 - "record_token_usage"
Cohesion: 0.10
Nodes (7): record_token_usage(), ShiftReport, _append_user_turn(), _env_float(), _env_int(), NightwatcherObserver, _finalize_analysis_handover()

### Community 84 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 85 - "observations_mgmt.py"
Cohesion: 0.08
Nodes (9): render_pdf(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report(), rename_observation(), RenameRequest (+1 more)

### Community 86 - "ArchiveDatabasePool"
Cohesion: 0.09
Nodes (7): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, conn_kwargs(), init_conn(), resolve_dsn()

### Community 87 - "KnowledgeGraphStore"
Cohesion: 0.14
Nodes (5): _acquire(), _acquire_public_slot(), KnowledgeGraphStore, _sanitize(), _with_timeout()

### Community 88 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 89 - "types.py"
Cohesion: 0.09
Nodes (13): derive_llm_priority(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), LLMStreamTimeoutError, LLMStreamTotalTimeoutError, parse_timeout_env(), process_stream_call_syntax_buffer() (+5 more)

### Community 90 - "dispatch.py"
Cohesion: 0.13
Nodes (13): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), get_default_role_cli_map(), TokenUsage (+5 more)

### Community 91 - "state/ports.py"
Cohesion: 0.09
Nodes (7): ArchitectureEvent, EventType, HealthStatus, MessageStatus, NodeType, infer_node_type(), MetricsRepository

### Community 92 - "TopologyRepository"
Cohesion: 0.07
Nodes (4): GraphResponse, Snapshot, TopologySnapshot, TopologyRepository

### Community 96 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 97 - "build"
Cohesion: 0.11
Nodes (9): handler(), main(), setup_subreaper(), build(), _loop(), main(), touch_health(), SchemaGuard (+1 more)

### Community 98 - "cli-setup.js"
Cohesion: 0.12
Nodes (24): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+16 more)

### Community 99 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 104 - "OperationTimeline.tsx"
Cohesion: 0.13
Nodes (22): getClosedEvents(), ArchitectureEvent, ArgoCDOperation, EVENT_LABELS, EventItem(), EventItemProps, healthTone(), lastOperationSummary() (+14 more)

### Community 105 - "TokenUtilizationPage.tsx"
Cohesion: 0.19
Nodes (18): getFlowHistory(), getLlmTelemetry(), FlowSnapshot, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES, SparkCard(), SparkCardProps (+10 more)

### Community 106 - "attachments.py"
Cohesion: 0.20
Nodes (15): _parse_ws_attachments(), TurnAttachment, AttachmentValidationError, _data_url(), enforce_event_attachment_budget(), is_credential_file(), _kind(), sanitize_attachment_filename() (+7 more)

### Community 107 - "jira_incident.py"
Cohesion: 0.12
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 108 - "._handle_tool_call"
Cohesion: 0.11
Nodes (3): _build_skill_refs(), _is_private_event(), strip_stabilization_wake_prefix()

### Community 109 - "jenkins_observer.py"
Cohesion: 0.13
Nodes (9): _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail(), _strip_newlines(), _validate_analysis() (+1 more)

### Community 110 - "GitHubAppAuth"
Cohesion: 0.12
Nodes (3): _find_pem_file(), get_github_auth(), GitHubAppAuth

### Community 112 - "reports.py"
Cohesion: 0.16
Nodes (9): extract_requested_scope(), get_report(), list_reports(), _report_filters(), _report_predicate(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports() (+1 more)

### Community 113 - "claude-guard.js"
Cohesion: 0.15
Nodes (16): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+8 more)

### Community 114 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 115 - "jenkins.py"
Cohesion: 0.12
Nodes (6): _annotation_replace(), BuildDetails, JenkinsPlatformPort, JobRunState, _strip_pipeline_annotations(), ViewScanResult

### Community 117 - "topology_assembler.py"
Cohesion: 0.27
Nodes (12): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons(), _ingest_memories() (+4 more)

### Community 118 - "BaseModel"
Cohesion: 0.11
Nodes (9): ChatRequest, ChatResponse, EventMetrics, GraphEdge, JenkinsPendingItem, Metrics, PendingAnomaly, ReportMeta (+1 more)

### Community 119 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 120 - "json"
Cohesion: 0.17
Nodes (7): _load_name_mapping(), collect_redis_health(), _is_finite_num(), parse_worker_status(), publish_worker_status(), sanitize_error_name(), WorkerStatusReporter

### Community 123 - "ReconcileScheduler"
Cohesion: 0.14
Nodes (3): ReconcileScheduler, QueueTrigger, StalenessGuard

### Community 125 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (16): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+8 more)

### Community 129 - "RedisClient"
Cohesion: 0.15
Nodes (3): close_redis(), get_redis(), RedisClient

### Community 131 - "compress_contents"
Cohesion: 0.16
Nodes (8): compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), format_prune_notice(), _is_event_state_msg(), _part_char_size(), prune_notice_count()

### Community 132 - "maintainers.py"
Cohesion: 0.20
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 133 - "K8sNonceSecretAdapter"
Cohesion: 0.21
Nodes (3): _event_label_value(), K8sNonceSecretAdapter, _secret_name()

### Community 134 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 135 - "._process_candidates"
Cohesion: 0.13
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 136 - "NodeDiamondProgram.ts"
Cohesion: 0.15
Nodes (6): DEFAULT_LENS_DURATION_MS, GL_FLOAT, GL_TRIANGLES, GL_UNSIGNED_BYTE, NodeDiamondProgram, UNIFORMS

### Community 142 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 143 - "build_gate_context"
Cohesion: 0.17
Nodes (5): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 144 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 145 - "IncidentAdapterPort"
Cohesion: 0.15
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 146 - "get_current_shift"
Cohesion: 0.15
Nodes (3): get_current_shift(), get_shift_detail(), list_shifts()

### Community 148 - "JarvisMemoryPage.tsx"
Cohesion: 0.27
Nodes (12): dismissProposals(), EnhancementProposal, getHandoffReports(), getProposals(), HandoffReport, FilterMode, formatDate(), formatTime() (+4 more)

### Community 149 - "NeuronInfoPanel.tsx"
Cohesion: 0.24
Nodes (12): KGServiceDetail, asNumber(), asString(), asStringArray(), Badge(), describeNeuron(), Hdr(), NeuronInfoPanel() (+4 more)

### Community 153 - "adf_to_markdown"
Cohesion: 0.32
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 154 - "has_unevaluated_close_blocker"
Cohesion: 0.20
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 155 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 158 - "cortex-constants.ts"
Cohesion: 0.18
Nodes (10): AGENTS, DOMAINS, HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS, PHASE_TOOL_PRIORITY, PHASES, StructuralEdge (+2 more)

### Community 160 - "get"
Cohesion: 0.20
Nodes (5): api_info(), health_check(), skills_version(), spa_fallback(), HealthResponse

### Community 176 - "followup_context.py"
Cohesion: 0.48
Nodes (3): _age_str(), build_followup_context(), build_followup_turns()

## Knowledge Gaps
- **83 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `Brain`, `queue.py`, `tenant_http_helpers.py`, `re`, `brain.py`, `ScheduleRepository`, `auth.py`, `slack.py`, `get_current_shift`, `archive_item.py`, `dashboard_ws.py`, `ConversationTurn`, `routes/timekeeper.py`, `typing`, `agent_ws_handler.py`, `EventDocument`, `main.py`, `ArchiveReportWriter`, `nightwatcher_tools.py`, `ConversationMessage`, `update_notebook_note`, `BrainSkillLoader`, `DashboardWSAdapter`, `EventEvidence`, `KargoObserver`, `asyncio`, `flow_collector.py`, `is_tenancy_enforced`, `ColdLookupStatus`, `src/models.py`, `ZsetKeysetCursor`, `record_token_usage`, `observations_mgmt.py`, `state/ports.py`, `TopologyRepository`, `LiveAPIAdapter`, `build`, `PulseBatch`, `HeadhunterJira`, `attachments.py`, `jenkins_observer.py`, `reports.py`, `BaseModel`, `FlowCollector`, `ScheduleCreateRequest`?**
  _High betweenness centrality (0.131) - this node is a cross-community bridge._
- **Are the 111 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 111 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.008689281862395962 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `queue.py`, `re`, `AgentSessionStore`, `brain.py`, `._extract_context_flags`, `slack.py`, `IdleTimeoutManager`, `PrincipalContext`, `dashboard_ws.py`, `ConversationTurn`, `EventDocument`, `main.py`, `._process_with_llm`, `agents/__init__.py`, `BrainSkillLoader`, `DashboardWSAdapter`, `EventEvidence`, `.stop_event_loop`, `ResyncTrigger`, `.count_global_wip`, `.set_headhunter_close_signal`, `is_tenancy_enforced`, `state/ports.py`, `PulseBatch`, `.start_event_loop`, `attachments.py`, `ReflexSearcher`, `JarvisPeerPort`, `FlowCollector`, `ReconcileScheduler`?**
  _High betweenness centrality (0.074) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `Brain` be split into smaller, more focused modules?**
  _Cohesion score 0.021731123388581953 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `Brain`, `queue.py`, `re`, `GitHubPlatform`, `brain.py`, `GitLabPlatform`, `auth.py`, `SlackChannel`, `slack.py`, `formatter.py`, `EventRepository`, `dashboard_ws.py`, `typing`, `EventDocument`, `._process_with_llm`, `ToolContext`, `followup_context.py`, `DashboardWSAdapter`, `os`, `handlers_integration.py`, `Aligner`, `is_tenancy_enforced`, `src/models.py`, `state/ports.py`, `LiveAPIAdapter`, `._handle_tool_call`, `BaseModel`?**
  _High betweenness centrality (0.041) - this node is a cross-community bridge._