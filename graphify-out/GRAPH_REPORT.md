# Graph Report - Blackboard  (2026-12-21)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8218 nodes · 22363 edges · 240 communities (142 shown, 98 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1781 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `fff75bb7`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- main.py
- typing
- PrincipalContext
- queue.py
- Brain
- EventSidebar.tsx
- IAMError
- EventDocument
- brain.py
- client.ts
- TurnBubble.tsx
- IAMDatabasePool
- iam/models.py
- WorkspaceInspector.tsx
- credentials.js
- GitLabPlatform
- EventRepository
- slack.py
- fetchApi
- tool_gates.py
- authz_tenancy.py
- IAMRepositoryPort
- ref_react
- ._process_with_llm
- LiveAPIAdapter
- Archivist
- CortexGraph.tsx
- App.tsx
- nightwatcher_tools.py
- ws-client.js
- jenkins-mcp.js
- cli-executor.js
- ArchitectureGraph.tsx
- api/types.ts
- _run
- GeminiAdapter
- OpsStateContext.tsx
- handlers_integration.py
- TokenUsage
- KnowledgeGraphStore
- types.py
- Headhunter
- src/models.py
- _BrainToolContext
- ClaudeAdapter
- Any
- archive_repo_memory.py
- llm/__init__.py
- KargoObserver
- formatter.py
- DashboardWSAdapter
- AgentRegistry
- ._drain_platform_phase_ab
- state/ports.py
- lifespan.py
- storage-recycler.js
- ToolContext
- SlackChannel
- cortex/types.ts
- KubernetesSpawnHealthAdapter
- agent_ws_handler.py
- ConversationTurn
- VcsPlatformPort
- graphMerge.ts
- slack_iam_blocks.py
- archive_cold_tier.py
- ._process_event_inner
- TokenMeter
- archive_repo_pg.py
- NightwatcherObserver
- observations_mgmt.py
- context_parts.py
- .append_and_broadcast
- useTimeKeeper.ts
- cache.py
- archive_rebuild_cursor.py
- TaskTokenRedisAdapter
- .get_blackboard
- CortexPage.tsx
- fileAttachments.ts
- StreamGrid.tsx
- ._poll_pr_feedback
- slack_approvals.py
- TopologyRepository
- archive_models.py
- BoolOutcome
- Any
- .get_graph_data
- SlackAccessGate
- archive_consumer.py
- ZsetKeysetCursor
- ArchiveDatabasePool
- EphemeralProvisioner
- ._fetch_checks_and_legacy_status
- ArgoCDObserver
- SecurityError
- VectorStore
- JenkinsObserver
- FailureLedger
- llm_error_classifier.py
- cli-setup.js
- _handle_wake_register
- GitHubPlatform
- attachments.py
- TokenUtilizationPage.tsx
- JenkinsAdapter
- BrainSkillLoader
- graphSync.ts
- reconcile.py
- ._poll_issues
- HeadhunterJira
- ReconcileScheduler
- StateWatcher
- .create_platform_event
- QuotaTracker
- ReflexSearcher
- ._publish_home_tab
- archive_sweeper.py
- AsyncGitHubClient
- GitHubAppAuth
- ws_tenancy.py
- HeadhunterCircuitBreaker
- PulseBatch
- cortex-pulse-handler.ts
- claude-guard.js
- state.js
- topology_assembler.py
- FlowCollector
- ArchiveAlertEvaluator
- FairQueue
- archive_item.py
- d8_task_token.py
- graph/types.ts
- catalog-skills.js
- JarvisPeerPort
- ._process_candidates
- ._authorize_plan_decision
- ObservationRepository
- tool_router.py
- ScheduleCreateRequest
- create_schedule
- state/__init__.py
- archive_worker_status.py
- slack_signing.py
- OIDCKeyAdapter
- BrainIntrospectionPort
- maintainers.py
- .poll_review_feedback_all_installations
- MultiInstallationManager
- InsightsPage.tsx
- JenkinsPlatformPort
- ._normalize_issue
- AgentSessionStore
- ._discover
- resolve_live_head_sha
- NeuronInfoPanel.tsx
- ._connect
- ScheduleRepository
- ._poll_and_stage
- ._extract_context_flags
- handlers_state.py
- evaluate_gates
- IdleTimeoutManager
- generate_map.py
- RegNonceSecretPort
- has_unevaluated_close_blocker
- usage-tracker.js
- K8sNonceSecretAdapter
- ._latest_bot_comment
- decay_cutoff_index
- AuthzCachePort
- archive_outage.py
- attachment_limits.py
- GitLabTokenAuth
- compress_contents
- generate_event_title
- ._triage_and_build_evidence
- SchemaGuard
- BrainLifecyclePort
- Trigger
- ArchiveReportWriter
- PgReportArchiveRepository
- .start_event_loop
- ConversationMessage
- TimeKeeperObserver
- MetricsRepository
- adf_to_markdown
- subreaper.py
- FilterRule
- .stop_event_loop
- followup_context.py
- useWebGLRecovery.ts
- OIDCKeyPrewarmMiddleware
- dex_proxy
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

## Communities (240 total, 98 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (13): _filter_journal_entries_for_caller(), ArchitectureEvent, delete_notebook_note(), NotePatchRequest, update_notebook_note(), get_current_shift(), get_shift_detail(), list_shifts() (+5 more)

### Community 1 - "main.py"
Cohesion: 0.02
Nodes (96): Aligner, Architect, AgentClient, Developer, start_headhunter_task(), __getattr__(), set_incident_options(), SysAdmin (+88 more)

### Community 2 - "typing"
Cohesion: 0.02
Nodes (57): _annotation_replace(), _strip_pipeline_annotations(), _secret_name(), loads_dict(), _sanitize_lesson_text(), _get_static_maintainer_emails(), PlatformBreakerStatus, PlatformQueueItem (+49 more)

### Community 3 - "PrincipalContext"
Cohesion: 0.02
Nodes (87): require_authenticated_if_enabled(), get_blackboard(), get_kg_store(), get_pulse_tracker(), can_view_tenant_item(), infer_tenant_stamp(), matches_active_scope_filter(), extract_requested_scope() (+79 more)

### Community 4 - "queue.py"
Cohesion: 0.02
Nodes (102): _expired_principal(), _strip_expired_roles(), resolve_lesson_source_team_id(), get_token_meter(), can_approve_event(), can_override_domain(), can_rename_event(), _normalize_email() (+94 more)

### Community 5 - "Brain"
Cohesion: 0.03
Nodes (9): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), DispatchMeta, event_session_tenant_kwargs(), get_registry_and_bridge() (+1 more)

### Community 6 - "EventSidebar.tsx"
Cohesion: 0.03
Nodes (135): getActiveEvents(), getAlignerPending(), getClosedEvents(), getCognitiveTopology(), getCortexActivity(), getEventDocument(), getEventObservations(), getFlowMetrics() (+127 more)

### Community 7 - "IAMError"
Cohesion: 0.04
Nodes (55): require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), invalidate_binding_cache(), IAMError, IAMInternalError, get_iam_cache(), get_iam_notifier() (+47 more)

### Community 8 - "EventDocument"
Cohesion: 0.03
Nodes (30): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+22 more)

### Community 9 - "brain.py"
Cohesion: 0.04
Nodes (52): _batch_is_terminal_for_flush(), _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx() (+44 more)

### Community 10 - "client.ts"
Cohesion: 0.04
Nodes (90): ApiError, applyLessons(), approveEvent(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson() (+82 more)

### Community 11 - "TurnBubble.tsx"
Cohesion: 0.05
Nodes (75): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), getReport(), getReports(), submitFeedback(), MessageStatus (+67 more)

### Community 12 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (49): IAMNotFoundError, TeamMembershipClaim, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins() (+41 more)

### Community 13 - "iam/models.py"
Cohesion: 0.05
Nodes (17): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError, IdpManagedError (+9 more)

### Community 14 - "WorkspaceInspector.tsx"
Cohesion: 0.04
Nodes (75): ActiveEvent, CiContext, ConversationTurn, EventEvidence, TokenUsageDict, AgentStreamCard(), AgentStreamCardProps, MessageCards() (+67 more)

### Community 15 - "credentials.js"
Cohesion: 0.05
Nodes (78): removeAgyMcpServer(), removeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner() (+70 more)

### Community 16 - "GitLabPlatform"
Cohesion: 0.05
Nodes (6): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 18 - "slack.py"
Cohesion: 0.05
Nodes (29): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), admit_slack_user(), _safe_stash() (+21 more)

### Community 19 - "fetchApi"
Cohesion: 0.11
Nodes (68): fetchApi(), bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding() (+60 more)

### Community 20 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 21 - "authz_tenancy.py"
Cohesion: 0.06
Nodes (31): _degraded_allowed(), resolve_slack_followup_stamp(), can_slack_user_mutate_event(), resolve_slack_intake_stamp(), resolve_slack_target_channel(), resolve_chat_stamp(), resolve_followup_stamp(), _can_access() (+23 more)

### Community 22 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (14): register_iam_action_handlers(), _handle_action(), MemoryOnboardingMixin, DecisionOutcome, IAMRepositoryPort, IamNotifierPort, AssistanceRequestRecord, JoinRequestRecord (+6 more)

### Community 23 - "ref_react"
Cohesion: 0.07
Nodes (52): getConfig(), setOnUnauthorized(), setWSAuthFailureCallback(), updateEventTitle(), DEFAULT_LOGIN_DISCLAIMER, fetchMyPendingRequests(), patchMyPreferences(), submitOnboarding() (+44 more)

### Community 24 - "._process_with_llm"
Cohesion: 0.03
Nodes (11): _BatchContext, _ensure_recall_tool_if_needed(), _QuotaShedState, RepetitionCollapse, _retry_backoff_delay(), _sanitize_error_text(), build_global_core_si(), canonical_wire_tools() (+3 more)

### Community 25 - "LiveAPIAdapter"
Cohesion: 0.04
Nodes (5): _build_skill_refs(), _is_event_closed_or_missing(), _is_private_event(), LiveAPIAdapter, strip_stabilization_wake_prefix()

### Community 27 - "CortexGraph.tsx"
Cohesion: 0.06
Nodes (47): CortexGraph(), SIGMA_SETTINGS, SIGMA_STYLE, DragAndEdgeHandler(), DragAndEdgeHandlerProps, GraphLoader(), GraphLoaderProps, writeNodePosition() (+39 more)

### Community 28 - "App.tsx"
Cohesion: 0.06
Nodes (49): dismissProposals(), EnhancementProposal, getCurrentShift(), getHandoffReports(), getProposals(), getShiftDetail(), getShiftsList(), getWSAuthFailureCallback() (+41 more)

### Community 29 - "nightwatcher_tools.py"
Cohesion: 0.06
Nodes (28): JiraIncidentAdapter, ShiftIncident, _env_float(), _env_int(), build_manifest_table(), build_report_iteration_prompt(), build_summary_prompt(), build_system_prompt() (+20 more)

### Community 30 - "ws-client.js"
Cohesion: 0.06
Nodes (51): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+43 more)

### Community 31 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 32 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 33 - "ArchitectureGraph.tsx"
Cohesion: 0.05
Nodes (45): getEvents(), ArchitectureEvent, ArgoCDOperation, HealthStatus, NodeType, ActivityStream(), AppNodeData, applyDagreLayout() (+37 more)

### Community 34 - "api/types.ts"
Cohesion: 0.04
Nodes (51): submitApprovalDecision(), AdminSource, Agent, AppNode, ApprovalEffect, ApprovalOption, ApprovalResolution, AttachmentKind (+43 more)

### Community 35 - "_run"
Cohesion: 0.08
Nodes (6): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 36 - "GeminiAdapter"
Cohesion: 0.07
Nodes (13): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _coerce_part(), _decode_sig_bytes(), _extract_part_signature(), GeminiAdapter, _is_empty_sig_carrier() (+5 more)

### Community 37 - "OpsStateContext.tsx"
Cohesion: 0.08
Nodes (42): createChatEvent(), getAgents(), notifyOnboardingRequired(), AgentRegistryEntry, ApprovalErrorKind, KargoStageStatus, TurnAttachment, AgentRegistryPanel() (+34 more)

### Community 38 - "handlers_integration.py"
Cohesion: 0.07
Nodes (26): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue(), handle_refresh_github_context(), handle_refresh_gitlab_context() (+18 more)

### Community 39 - "TokenUsage"
Cohesion: 0.07
Nodes (22): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, acquire_raw_genai(), extract_genai_usage() (+14 more)

### Community 40 - "KnowledgeGraphStore"
Cohesion: 0.08
Nodes (14): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire() (+6 more)

### Community 41 - "types.py"
Cohesion: 0.06
Nodes (23): _clone_part_with_text(), _extract_call_syntax(), _parse_drain_timeout(), _stale_reservation_ttl_s(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), LLMStreamInterChunkTimeoutError (+15 more)

### Community 43 - "src/models.py"
Cohesion: 0.06
Nodes (21): ApprovalCommitResult, ChatRequest, ChatResponse, EventMetrics, EventType, FlowMetricsResponse, GraphEdge, HealthResponse (+13 more)

### Community 45 - "ClaudeAdapter"
Cohesion: 0.07
Nodes (8): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMPort, LLMResponse

### Community 46 - "Any"
Cohesion: 0.08
Nodes (7): spawn_event_namer_task(), get_user_from_slack(), handle_create_event_modal(), handle_darwin_command(), resolve_slack_principal(), _degraded(), fallback_title()

### Community 47 - "archive_repo_memory.py"
Cohesion: 0.08
Nodes (12): keyset_rows(), OutageSwitch, InMemoryEventArchiveRepository, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key(), sanitize_archive_payload() (+4 more)

### Community 48 - "llm/__init__.py"
Cohesion: 0.08
Nodes (19): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), get_quota_tracker(), get_quota_registry() (+11 more)

### Community 49 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 50 - "formatter.py"
Cohesion: 0.07
Nodes (20): build_access_denied_home_view(), build_event_report_md(), build_home_tab_view(), _context_line(), create_feedback_block(), _replace(), _format_attachments_summary(), format_event_summary() (+12 more)

### Community 51 - "DashboardWSAdapter"
Cohesion: 0.13
Nodes (4): _cache_gen(), DashboardWSAdapter, _is_jwt_expired(), prompt_display_name()

### Community 52 - "AgentRegistry"
Cohesion: 0.10
Nodes (5): AgentConnection, AgentRegistry, _build_prompt(), dispatch_to_agent(), send_cancel()

### Community 53 - "._drain_platform_phase_ab"
Cohesion: 0.07
Nodes (9): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue(), _try_queue_issue() (+1 more)

### Community 54 - "state/ports.py"
Cohesion: 0.05
Nodes (5): ArchiveTenantFilter, CortexRepository, EscalationRepository, EventArchiveRepository, ReportArchiveRepository

### Community 55 - "lifespan.py"
Cohesion: 0.08
Nodes (16): collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop(), init_iam_lifespan() (+8 more)

### Community 56 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 57 - "ToolContext"
Cohesion: 0.08
Nodes (10): _consecutive_tpm_defers(), handle_select_agent(), _max_tpm_reserve_defers(), handle_classify_event(), handle_close_event(), handle_defer_event(), handle_hold_watch(), handle_wait_for_agent() (+2 more)

### Community 58 - "SlackChannel"
Cohesion: 0.07
Nodes (4): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel

### Community 59 - "cortex/types.ts"
Cohesion: 0.11
Nodes (34): getEventPulses(), EventSource, TopologyEdge, TopologyNode, CortexInspectorRail(), CortexInspectorRailProps, TABS, CortexLiveFeed() (+26 more)

### Community 60 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.07
Nodes (5): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 61 - "agent_ws_handler.py"
Cohesion: 0.11
Nodes (14): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _heartbeat() (+6 more)

### Community 62 - "ConversationTurn"
Cohesion: 0.09
Nodes (20): emit_tool_result(), _safe_int(), _emit(), _format_bounded_journal(), handle_consult_deep_memory(), handle_google_web_search(), handle_lookup_journal(), handle_lookup_service() (+12 more)

### Community 63 - "VcsPlatformPort"
Cohesion: 0.06
Nodes (3): _get_canonical_or_alias(), VcsWorkItem, VcsPlatformPort

### Community 64 - "graphMerge.ts"
Cohesion: 0.09
Nodes (36): CognitiveTopologyResponse, AGENTS, DOMAINS, eventColor(), getExecutiveNeurons(), getStructuralEdges(), HEMISPHERE_X, NEURON_DESCRIPTIONS (+28 more)

### Community 65 - "slack_iam_blocks.py"
Cohesion: 0.12
Nodes (9): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note() (+1 more)

### Community 66 - "archive_cold_tier.py"
Cohesion: 0.10
Nodes (9): NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), lookup_event(), journal_event_ids(), prefetch_journal_stamps() (+1 more)

### Community 67 - "._process_event_inner"
Cohesion: 0.06
Nodes (7): _compute_processed_up_to(), _has_non_user_turns(), _is_automated_nudge(), _is_participant_turn(), _is_seed_turn(), _is_steering_turn(), extract_jira_context()

### Community 68 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 69 - "archive_repo_pg.py"
Cohesion: 0.08
Nodes (7): ArchiveCorruptError, build_upsert_args(), decode_event_doc(), PgEventArchiveRepository, sanitize_col(), ensure_schema(), tenant_sql_args()

### Community 70 - "NightwatcherObserver"
Cohesion: 0.09
Nodes (6): ShiftReport, _append_user_turn(), NightwatcherObserver, _finalize_analysis_handover(), _fallback_platform(), salvage_cluster_plan()

### Community 71 - "observations_mgmt.py"
Cohesion: 0.08
Nodes (12): get_report_client(), render_pdf(), build_obs_point_pred(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations() (+4 more)

### Community 72 - "context_parts.py"
Cohesion: 0.10
Nodes (15): _apply_sibling_signature(), build_function_response(), build_single_function_response(), estimate_msg_tokens(), estimate_tokens(), extract_model_parts(), format_evidence_decay_reference(), _get_part_sig() (+7 more)

### Community 73 - ".append_and_broadcast"
Cohesion: 0.12
Nodes (16): _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), _resolve_escalation_scope(), _resolve_event_agent_conn() (+8 more)

### Community 74 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (23): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+15 more)

### Community 75 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 76 - "archive_rebuild_cursor.py"
Cohesion: 0.12
Nodes (12): clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep(), next_outage_backoff(), parse_cursor() (+4 more)

### Community 77 - "TaskTokenRedisAdapter"
Cohesion: 0.13
Nodes (7): _decode(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 78 - ".get_blackboard"
Cohesion: 0.12
Nodes (17): _coerce_turn_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), handle_list_observations() (+9 more)

### Community 79 - "CortexPage.tsx"
Cohesion: 0.13
Nodes (28): getKnowledgeById(), getMemory(), TopologyCommunity, InspectorRailTab, CortexPage(), EXEC_TYPES, extractNeuronSearchText(), fetchOffRingNeuron() (+20 more)

### Community 80 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 81 - "StreamGrid.tsx"
Cohesion: 0.13
Nodes (25): Dashboard(), GridTile(), GridTileProps, TileType, InlineMarkdownViewer(), EmptyState(), LayoutMode, StreamGrid() (+17 more)

### Community 82 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 83 - "slack_approvals.py"
Cohesion: 0.16
Nodes (18): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+10 more)

### Community 84 - "TopologyRepository"
Cohesion: 0.07
Nodes (4): GraphResponse, Snapshot, TopologySnapshot, TopologyRepository

### Community 85 - "archive_models.py"
Cohesion: 0.16
Nodes (14): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+6 more)

### Community 87 - "Any"
Cohesion: 0.12
Nodes (3): VcsContext, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 88 - ".get_graph_data"
Cohesion: 0.08
Nodes (5): AppNode, GraphNode, TicketNode, calculate_health_from_argocd(), infer_node_type()

### Community 90 - "archive_consumer.py"
Cohesion: 0.10
Nodes (5): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, cold_tier_ready()

### Community 91 - "ZsetKeysetCursor"
Cohesion: 0.10
Nodes (6): memory_ratio(), MemoryRelief, relief_attempts(), ZsetKeysetCursor, _missing(), trim_index()

### Community 92 - "ArchiveDatabasePool"
Cohesion: 0.11
Nodes (6): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 96 - "SecurityError"
Cohesion: 0.08
Nodes (4): _check_security(), safe_execution(), wrapper(), SecurityError

### Community 97 - "VectorStore"
Cohesion: 0.10
Nodes (3): _decode_cursor(), _encode_cursor(), VectorStore

### Community 99 - "FailureLedger"
Cohesion: 0.10
Nodes (4): FailureLedger, is_oom(), is_transient(), LedgerReplayBuffer

### Community 100 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 101 - "cli-setup.js"
Cohesion: 0.12
Nodes (24): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+16 more)

### Community 102 - "_handle_wake_register"
Cohesion: 0.11
Nodes (4): _handle_wake_register(), consume_wake_task(), _dispatch_timeout_s(), TaskBridge

### Community 104 - "attachments.py"
Cohesion: 0.15
Nodes (12): _parse_ws_attachments(), TurnAttachment, AttachmentValidationError, is_credential_file(), sanitize_declared_mime(), synthesize_attachment_seed_text(), validate_image_attachment(), _validate_one() (+4 more)

### Community 105 - "TokenUtilizationPage.tsx"
Cohesion: 0.18
Nodes (19): getFlowHistory(), getLlmTelemetry(), FlowSnapshot, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES, SparkCard(), SparkCardProps (+11 more)

### Community 108 - "graphSync.ts"
Cohesion: 0.14
Nodes (21): rebuildMerge(), seedLastPulse(), buildHullsFromGraph(), computeCappedCommunityHulls(), createCachedBucketHullComputer(), HullBucket, KNOWLEDGE_RING_TYPES, syncGraphInPlace() (+13 more)

### Community 109 - "reconcile.py"
Cohesion: 0.15
Nodes (11): sanitize_redis_port(), generate_phase_tool_map(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers() (+3 more)

### Community 112 - "ReconcileScheduler"
Cohesion: 0.11
Nodes (4): ReconcileScheduler, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 113 - "StateWatcher"
Cohesion: 0.11
Nodes (3): _QueueEntry, StateWatcher, _Subscription

### Community 115 - "QuotaTracker"
Cohesion: 0.11
Nodes (4): _parse_priority_aging_sec(), QuotaExhaustedError, QuotaTracker, RequestExceedsBurstError

### Community 117 - "._publish_home_tab"
Cohesion: 0.11
Nodes (7): build_onboarding_home_tab_view(), handle_app_home_opened(), handle_app_mention(), on_dm_message(), _refresh_home(), filter_slack_events_for_user(), get_all_team_slack_channels()

### Community 118 - "archive_sweeper.py"
Cohesion: 0.15
Nodes (6): warm_copy_confirmed(), cheap_candidates(), fetch_docs(), _get_many(), safe_doc_version(), ArchiveBackfillSweeper

### Community 119 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 121 - "ws_tenancy.py"
Cohesion: 0.14
Nodes (6): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession

### Community 123 - "PulseBatch"
Cohesion: 0.12
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 124 - "cortex-pulse-handler.ts"
Cohesion: 0.15
Nodes (19): DEFAULT_TYPE_BUDGET, KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron(), randomKnowledgeRingPosition() (+11 more)

### Community 125 - "claude-guard.js"
Cohesion: 0.15
Nodes (16): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+8 more)

### Community 126 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 127 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 128 - "FlowCollector"
Cohesion: 0.14
Nodes (4): FlowSnapshot, _aggregate_wip_by_team(), FlowCollector, _norm_wip_team()

### Community 129 - "ArchiveAlertEvaluator"
Cohesion: 0.16
Nodes (3): default_redis_health(), ArchiveAlertEvaluator, IntervalGate

### Community 131 - "archive_item.py"
Cohesion: 0.18
Nodes (8): ArchiveItemProcessor, ItemResult, _raw_exceeds_limit(), _accepts_param(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1()

### Community 132 - "d8_task_token.py"
Cohesion: 0.15
Nodes (7): _build_principal(), extract_task_token(), is_verified_global_task_token_for_event(), reset_task_token_missing_counts(), resolve_task_caller(), TaskTokenResolution, TaskTokenClaims

### Community 133 - "graph/types.ts"
Cohesion: 0.19
Nodes (14): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+6 more)

### Community 134 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 138 - "._process_candidates"
Cohesion: 0.12
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 139 - "._authorize_plan_decision"
Cohesion: 0.18
Nodes (7): _process_decision(), _PlanDecision, handle_approve(), handle_approve_sha(), handle_reject(), ApprovalResolution, DecisionRequest

### Community 142 - "tool_router.py"
Cohesion: 0.13
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 144 - "create_schedule"
Cohesion: 0.12
Nodes (4): create_schedule(), list_schedules(), _load_brain_context(), refine_instructions()

### Community 146 - "archive_worker_status.py"
Cohesion: 0.21
Nodes (6): build_worker_status_payload(), _is_finite_num(), parse_worker_status(), sanitize_error_name(), publish_worker_status(), WorkerStatusReporter

### Community 147 - "slack_signing.py"
Cohesion: 0.26
Nodes (7): derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token(), verify_card_token(), verify_onboarding_token(), _verify_token()

### Community 150 - "maintainers.py"
Cohesion: 0.20
Nodes (7): _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 153 - "InsightsPage.tsx"
Cohesion: 0.24
Nodes (13): bulkDeleteObservations(), deleteObservation(), exportObservations(), generateObservationsReport(), renameObservation(), ObservationSeries, InsightsPage(), ObservationCard() (+5 more)

### Community 154 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 156 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 161 - "resolve_live_head_sha"
Cohesion: 0.20
Nodes (7): _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha(), is_stale_verification_gitlab_mirror(), _is_vcs_backed_event(), resolve_live_head_sha(), verify_merge_guard()

### Community 162 - "NeuronInfoPanel.tsx"
Cohesion: 0.21
Nodes (11): asNumber(), asString(), asStringArray(), Badge(), colorForType(), describeNeuron(), FALLBACK_COLORS, Hdr() (+3 more)

### Community 167 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 168 - "handlers_state.py"
Cohesion: 0.23
Nodes (6): handle_request_user_approval(), handle_respond_to_jarvis(), handle_wait_for_user(), ApprovalOption, synthesize_default_options(), strip_xml_fences()

### Community 169 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 171 - "generate_map.py"
Cohesion: 0.21
Nodes (5): _enumerate_gates(), _GateInfo, _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 173 - "has_unevaluated_close_blocker"
Cohesion: 0.20
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 174 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 177 - "decay_cutoff_index"
Cohesion: 0.20
Nodes (4): conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 179 - "archive_outage.py"
Cohesion: 0.24
Nodes (4): is_archive_unavailable(), is_missing_schema(), is_saturated(), missing_schema_sqlstate()

### Community 180 - "attachment_limits.py"
Cohesion: 0.40
Nodes (7): _data_url(), enforce_event_attachment_budget(), _kind(), sanitize_attachment_filename(), _size(), strip_bidi_and_control(), _text_content()

### Community 184 - "compress_contents"
Cohesion: 0.27
Nodes (5): compress_contents(), _compress_single_msg_parts(), format_prune_notice(), _is_skill_overlay_part(), prune_notice_count()

### Community 185 - "generate_event_title"
Cohesion: 0.22
Nodes (3): generate_event_title(), get_adapter(), _get_semaphore()

### Community 200 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 201 - "subreaper.py"
Cohesion: 0.38
Nodes (3): handler(), main(), setup_subreaper()

### Community 205 - "followup_context.py"
Cohesion: 0.48
Nodes (3): _age_str(), build_followup_context(), build_followup_turns()

### Community 206 - "useWebGLRecovery.ts"
Cohesion: 0.38
Nodes (6): probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS, STABLE_RESET_MS, useWebGLRecovery()

## Knowledge Gaps
- **98 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `FlowCollector`, `main.py`, `typing`, `PrincipalContext`, `queue.py`, `Brain`, `archive_item.py`, `EventDocument`, `brain.py`, `._authorize_plan_decision`, `tool_router.py`, `ScheduleCreateRequest`, `create_schedule`, `state/__init__.py`, `slack.py`, `authz_tenancy.py`, `LiveAPIAdapter`, `nightwatcher_tools.py`, `._validate_gitlab_ids`, `ScheduleRepository`, `TokenUsage`, `src/models.py`, `DashboardWSAdapter`, `generate_event_title`, `agent_ws_handler.py`, `ConversationTurn`, `ArchiveReportWriter`, `archive_cold_tier.py`, `ConversationMessage`, `NightwatcherObserver`, `observations_mgmt.py`, `._update_event_vcs_context`, `.get_blackboard`, `TopologyRepository`, `archive_models.py`, `.get_graph_data`, `ZsetKeysetCursor`, `attachments.py`, `BrainSkillLoader`, `HeadhunterJira`, `archive_sweeper.py`, `ws_tenancy.py`?**
  _High betweenness centrality (0.144) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.007966297967495907 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `FlowCollector`, `BlackboardState`, `main.py`, `PrincipalContext`, `queue.py`, `JarvisPeerPort`, `EventDocument`, `brain.py`, `slack.py`, `authz_tenancy.py`, `BrainIntrospectionPort`, `maintainers.py`, `._process_with_llm`, `AgentSessionStore`, `._extract_context_flags`, `IdleTimeoutManager`, `src/models.py`, `DashboardWSAdapter`, `._resolve_llm_params`, `ConversationTurn`, `._process_event_inner`, `.start_event_loop`, `.stop_event_loop`, `._escalation_blocked`, `._sweep_waiting_approval_zombies`, `.set_headhunter_close_signal`, `attachments.py`, `BrainSkillLoader`, `ReconcileScheduler`, `StateWatcher`, `ReflexSearcher`, `ws_tenancy.py`, `PulseBatch`?**
  _High betweenness centrality (0.054) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `main.py` be split into smaller, more focused modules?**
  _Cohesion score 0.015087322882831992 - nodes in this community are weakly interconnected._
- **Why does `EventDocument` connect `EventDocument` to `BlackboardState`, `typing`, `PrincipalContext`, `queue.py`, `Brain`, `archive_item.py`, `brain.py`, `tool_router.py`, `ScheduleCreateRequest`, `EventRepository`, `tool_gates.py`, `maintainers.py`, `._process_with_llm`, `Archivist`, `._extract_context_flags`, `handlers_state.py`, `src/models.py`, `archive_repo_memory.py`, `formatter.py`, `state/ports.py`, `ToolContext`, `VcsPlatformPort`, `archive_cold_tier.py`, `._process_event_inner`, `archive_repo_pg.py`, `._update_event_vcs_context`, `.append_and_broadcast`, `archive_models.py`, `.get_graph_data`, `archive_sweeper.py`?**
  _High betweenness centrality (0.037) - this node is a cross-community bridge._