# Graph Report - Blackboard  (2026-12-20)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8080 nodes · 21969 edges · 238 communities (134 shown, 104 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1750 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `1a797f41`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- queue.py
- ConversationTurn
- is_tenancy_enforced
- asyncio
- client.ts
- PrincipalContext
- ref_lucide_react
- GitHubPlatform
- GitLabPlatform
- ref_react
- Headhunter
- brain.py
- types.py
- IAMDatabasePool
- iam.ts
- typing
- src/models.py
- EventSidebar.tsx
- Brain
- main.py
- auth.py
- credentials.js
- dashboard_ws.py
- App.tsx
- IAMNotFoundError
- EventRepository
- llm/__init__.py
- AssistanceRequestRecord
- tool_gates.py
- EventEvidence
- ._run_agent_task
- routes/timekeeper.py
- EventDocument
- Archivist
- ReconcileScheduler
- useMemory.ts
- ws-client.js
- jenkins-mcp.js
- cli-executor.js
- agents/__init__.py
- vcs_approval.py
- context_parts.py
- ephemeral_provisioner.py
- Aligner
- ArchitectureGraph.tsx
- agent_ws_handler.py
- nightwatcher_tools.py
- api/types.ts
- get_quota_registry
- TaskTokenRedisAdapter
- _BrainToolContext
- OpsStateContext.tsx
- archivist_wiring.py
- Any
- SlackChannel
- AgentRegistry
- CortexPage.tsx
- IAMRepositoryPort
- storage-recycler.js
- .start_event_loop
- formatter.py
- VcsPlatformPort
- graphMerge.ts
- TokenMeter
- cortex/types.ts
- ._poll_pr_feedback
- HeadhunterJira
- _run
- useTimeKeeper.ts
- archive_relief.py
- BoolOutcome
- KnowledgeGraphStore
- dispatch.py
- archive_models.py
- graphSync.ts
- archive_repo_memory.py
- fileAttachments.ts
- ._close_and_broadcast
- archive_consumer.py
- HeadhunterCircuitBreaker
- NightwatcherObserver
- EphemeralProvisioner
- SlackAccessGate
- observations_mgmt.py
- datetime
- JenkinsObserver
- VectorStore
- llm_error_classifier.py
- build
- cli-setup.js
- approval_blocks.py
- CortexGraph.tsx
- PulseBatch
- BrainSkillLoader
- AsyncGitHubClient
- JenkinsAdapter
- SlackIamNotifier
- slack_onboarding.py
- ArgoCDObserver
- NeuronInfoPanel.tsx
- jira_incident.py
- EventArchiveRepository
- GitHubAppAuth
- reconcile.py
- ReflexSearcher
- handlers_cross_event.py
- iam_teams.py
- active_repo_or_503
- KargoObserver
- archive_reports_pg.py
- TaskBridge
- IAMError
- observers/kargo.py
- iam_schemas.py
- archive_sweeper.py
- claude-guard.js
- state.js
- jenkins.py
- AgentSessionStore
- FlowCollector
- topology_assembler.py
- ArchiveAlertEvaluator
- archive_cold_tier.py
- FailureLedger
- archive_item.py
- catalog-skills.js
- GraphLoader.tsx
- LiveAPIAdapter
- schema.py
- ArchiveTenantFilter
- ObservationRepository
- ShiftsPage.tsx
- src/ports.py
- graph_recall.py
- slack_iam_blocks.py
- raise_iam_http
- OIDCKeyAdapter
- hashlib
- generate_map.py
- ._discover
- ._process_candidates
- .replay_stashed_prompt
- upsert_team_member
- ScheduleCreateRequest
- EscalationRepository
- MultiInstallationManager
- ._handle_tool_call
- ._connect
- IncidentAdapterPort
- ScheduleRepository
- PgEventArchiveRepository
- handlers_planning.py
- evaluate_gates
- IdleTimeoutManager
- JarvisMemoryPage.tsx
- ._process_message
- adf_to_markdown
- nightwatcher_prompt.py
- usage-tracker.js
- build_gate_context
- RedisClient
- GitLabTokenAuth
- JarvisPeerPort
- has_unevaluated_close_blocker
- BrainIntrospectionPort
- HeadhunterItemActionRequest
- .has_reeval_signal
- init_iam_lifespan
- ArchiveReportWriter
- ._create_system_review_event
- TimeKeeperObserver
- list_failed_stages
- ._detect_repetition_collapse
- can_transition_to_close
- patch_platform_admin
- llm_stats
- followup_context.py
- _compute_processed_up_to
- _env_flag
- OIDCKeyPrewarmMiddleware
- .__init__
- _NoAliasSafeLoader
- _WSFrameFilter
- get_intermediate_tools
- _load_name_mapping
- _extract_app_source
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
- `list_events()` --uses--> `ArchitectureEvent`  [INFERRED]
  src/routes/events.py → src/models.py
- `MetricsRepository` --uses--> `ArchitectureEvent`  [INFERRED]
  src/state/ports.py → src/models.py
- `get_graph_data()` --uses--> `GraphResponse`  [INFERRED]
  src/routes/topology.py → src/models.py
- `TopologyRepository` --uses--> `GraphResponse`  [INFERRED]
  src/state/ports.py → src/models.py
- `DashboardWSAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/dashboard_ws.py → src/state/blackboard.py

## Import Cycles
- None detected.

## Communities (238 total, 104 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (23): AppNode, ArchitectureEvent, GraphNode, GraphResponse, TicketNode, delete_notebook_note(), NotePatchRequest, update_notebook_note() (+15 more)

### Community 1 - "queue.py"
Cohesion: 0.02
Nodes (152): resolve_lesson_source_team_id(), get_token_meter(), require_authenticated_if_enabled(), get_archivist(), get_blackboard(), get_brain(), get_kg_store(), get_pulse_tracker() (+144 more)

### Community 2 - "ConversationTurn"
Cohesion: 0.04
Nodes (65): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge() (+57 more)

### Community 3 - "is_tenancy_enforced"
Cohesion: 0.03
Nodes (58): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, get_user_from_slack(), build_access_denied_home_view() (+50 more)

### Community 4 - "asyncio"
Cohesion: 0.03
Nodes (38): _sanitize_lesson_text(), generate_event_title(), get_adapter(), _get_semaphore(), _csv_env(), _review_ignore_logins(), _review_trusted_associations(), PlatformBreakerStatus (+30 more)

### Community 5 - "client.ts"
Cohesion: 0.04
Nodes (123): ApiError, approveEvent(), bulkDeleteObservations(), deleteObservation(), exportObservations(), ExtractionResult, fetchApi(), generateObservationsReport() (+115 more)

### Community 6 - "PrincipalContext"
Cohesion: 0.04
Nodes (50): get_user_from_request(), is_auth_enabled(), require_auth(), require_obs_admin(), has_stateless_admin(), _lower_set(), require_authenticated_if_enabled(), require_onboarded_mutation() (+42 more)

### Community 7 - "ref_lucide_react"
Cohesion: 0.04
Nodes (91): createChatEvent(), CiContext, ConversationTurn, TokenUsageDict, TurnAttachment, AgentStreamCard(), AgentStreamCardProps, MessageCards() (+83 more)

### Community 8 - "GitHubPlatform"
Cohesion: 0.03
Nodes (6): _get_static_maintainer_emails(), GitHubPlatform, _add_fail(), _poll_one(), _poll_one(), PlatformQueueItem

### Community 9 - "GitLabPlatform"
Cohesion: 0.04
Nodes (7): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 10 - "ref_react"
Cohesion: 0.04
Nodes (80): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), getReport(), getReports(), submitApprovalDecision(), submitFeedback() (+72 more)

### Community 11 - "Headhunter"
Cohesion: 0.04
Nodes (14): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+6 more)

### Community 12 - "brain.py"
Cohesion: 0.03
Nodes (45): _batch_is_terminal_for_flush(), _BatchContext, _build_active_overlay(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _cancel_reflex_searcher() (+37 more)

### Community 13 - "types.py"
Cohesion: 0.04
Nodes (36): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+28 more)

### Community 14 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (49): IAMDatabaseUnavailableError, TeamMembershipClaim, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins() (+41 more)

### Community 15 - "iam.ts"
Cohesion: 0.08
Nodes (85): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+77 more)

### Community 16 - "typing"
Cohesion: 0.04
Nodes (20): AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache, GraphEdge (+12 more)

### Community 17 - "src/models.py"
Cohesion: 0.03
Nodes (28): handle_request_user_approval(), ApprovalOption, ChatRequest, ChatResponse, EventInput, EventMetrics, EventType, HealthResponse (+20 more)

### Community 18 - "EventSidebar.tsx"
Cohesion: 0.05
Nodes (75): HeadhunterTodo, Incident, ActiveEvent, AgentRegistryEntry, JenkinsPendingItem, JiraMission, DeferCountdownBar(), STATUS_COLORS (+67 more)

### Community 19 - "Brain"
Cohesion: 0.03
Nodes (3): Brain, _is_external_input_turn(), _sanitize_override_reason()

### Community 20 - "main.py"
Cohesion: 0.03
Nodes (35): set_incident_options(), set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner(), get_architect(), get_archive_pool() (+27 more)

### Community 21 - "auth.py"
Cohesion: 0.04
Nodes (37): can_append_message(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_websocket(), is_valid_bff_token() (+29 more)

### Community 22 - "credentials.js"
Cohesion: 0.05
Nodes (78): removeAgyMcpServer(), removeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner() (+70 more)

### Community 23 - "dashboard_ws.py"
Cohesion: 0.07
Nodes (26): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), _strip_expired_roles(), prompt_display_name() (+18 more)

### Community 24 - "App.tsx"
Cohesion: 0.05
Nodes (58): getConfig(), getFlowHistory(), getLlmTelemetry(), getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback() (+50 more)

### Community 25 - "IAMNotFoundError"
Cohesion: 0.06
Nodes (14): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, IAMNotFoundError, ResourceAlreadyBoundError (+6 more)

### Community 27 - "llm/__init__.py"
Cohesion: 0.04
Nodes (17): estimate_content_tokens(), _walk(), ClaudeAdapter, get_quota_tracker(), is_enmaas_enabled(), _parse_ceiling_ratio(), QuotaPoolRegistry, reset_quota_registry() (+9 more)

### Community 28 - "AssistanceRequestRecord"
Cohesion: 0.06
Nodes (19): _resolve_and_submit(), MemoryOnboardingMixin, DuplicatePendingRequestError, DecisionOutcome, OnboardingInput, OnboardingResult, PreferencesInput, submit_user_onboarding() (+11 more)

### Community 29 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 30 - "EventEvidence"
Cohesion: 0.05
Nodes (30): _buffer_recall_pulses(), _build_event_state_tail_block(), _init_tool_names(), _safe_bb_call(), _strip_tool_names(), _clean_lines(), format_event_state_tail(), _build_closed_block() (+22 more)

### Community 31 - "._run_agent_task"
Cohesion: 0.05
Nodes (10): on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _sanitize_error_text(), _select_dispatch_tier(), DispatchMeta (+2 more)

### Community 32 - "routes/timekeeper.py"
Cohesion: 0.05
Nodes (21): UserContext, dismiss_proposals(), DismissRequest, approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config() (+13 more)

### Community 33 - "EventDocument"
Cohesion: 0.04
Nodes (4): _consecutive_tpm_defers(), _resolve_escalation_scope(), EventDocument, sweep_dangling_approvals()

### Community 35 - "ReconcileScheduler"
Cohesion: 0.04
Nodes (12): FairQueue, ReconcileScheduler, Trigger, GitHubPrRef, GitHubRunRef, GitLabMrRef, GitLabPipelineRef, KargoStageRef (+4 more)

### Community 36 - "useMemory.ts"
Cohesion: 0.06
Nodes (58): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), deleteNote(), ExtractedCorrection (+50 more)

### Community 37 - "ws-client.js"
Cohesion: 0.06
Nodes (51): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+43 more)

### Community 38 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 39 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 40 - "agents/__init__.py"
Cohesion: 0.05
Nodes (9): Architect, AgentClient, Developer, _check_security(), __getattr__(), safe_execution(), wrapper(), SecurityError (+1 more)

### Community 41 - "vcs_approval.py"
Cohesion: 0.06
Nodes (19): _get_jira_reporter(), dex_proxy(), get_installation_manager(), reset_installation_manager(), get_gitlab_auth(), resolve_ca_bundle(), _usable_ca_file(), ApprovalDriftResult (+11 more)

### Community 42 - "context_parts.py"
Cohesion: 0.06
Nodes (24): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), contents_have_pruned_or_decayed(), estimate_msg_tokens(), estimate_tokens() (+16 more)

### Community 43 - "ephemeral_provisioner.py"
Cohesion: 0.05
Nodes (7): RegNonceSecretPort, KubernetesSpawnHealthAdapter, _PodHealthState, DispatchMetrics, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 45 - "ArchitectureGraph.tsx"
Cohesion: 0.06
Nodes (42): ArchitectureEvent, ArgoCDOperation, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout() (+34 more)

### Community 46 - "agent_ws_handler.py"
Cohesion: 0.09
Nodes (17): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+9 more)

### Community 47 - "nightwatcher_tools.py"
Cohesion: 0.08
Nodes (24): PulseContext, ShiftIncident, ShiftInvestigation, build_summary_prompt(), extract_full_links(), build_extend_tool(), build_report_tool(), build_summary_tool() (+16 more)

### Community 48 - "api/types.ts"
Cohesion: 0.04
Nodes (49): AdminSource, Agent, AppNode, ApprovalEffect, ApprovalResolution, AttachmentKind, AuthUser, BulkDeleteRequest (+41 more)

### Community 49 - "get_quota_registry"
Cohesion: 0.07
Nodes (22): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, get_quota_registry(), acquire_raw_genai() (+14 more)

### Community 50 - "TaskTokenRedisAdapter"
Cohesion: 0.08
Nodes (11): _event_label_value(), K8sNonceSecretAdapter, _secret_name(), _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl() (+3 more)

### Community 52 - "OpsStateContext.tsx"
Cohesion: 0.08
Nodes (42): getAgents(), ApprovalErrorKind, EventEvidence, KargoStageStatus, AgentRegistryPanel(), formatConnectedSince(), Dashboard(), GridTile() (+34 more)

### Community 53 - "archivist_wiring.py"
Cohesion: 0.07
Nodes (11): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveUnavailableError, is_archive_unavailable(), is_missing_schema(), is_saturated(), ArchiveDatabasePool (+3 more)

### Community 54 - "Any"
Cohesion: 0.08
Nodes (10): spawn_event_namer_task(), admit_slack_user(), _safe_stash(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), handle_reject() (+2 more)

### Community 55 - "SlackChannel"
Cohesion: 0.06
Nodes (4): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel

### Community 56 - "AgentRegistry"
Cohesion: 0.10
Nodes (5): AgentConnection, AgentRegistry, _build_prompt(), dispatch_to_agent(), send_cancel()

### Community 57 - "CortexPage.tsx"
Cohesion: 0.09
Nodes (41): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getKnowledgeById(), getMemory(), getRecentPulses(), TopologyCommunity, getExecutiveNeurons() (+33 more)

### Community 58 - "IAMRepositoryPort"
Cohesion: 0.06
Nodes (4): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, TeamRecord

### Community 59 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 60 - ".start_event_loop"
Cohesion: 0.06
Nodes (5): get_infra_notify(), set_flow_collector(), _QueueEntry, StateWatcher, _Subscription

### Community 61 - "formatter.py"
Cohesion: 0.07
Nodes (18): build_home_tab_view(), _context_line(), create_feedback_block(), _replace(), _format_attachments_summary(), format_event_summary(), format_plan_block(), format_task_card() (+10 more)

### Community 62 - "VcsPlatformPort"
Cohesion: 0.07
Nodes (3): _get_canonical_or_alias(), VcsWorkItem, VcsPlatformPort

### Community 63 - "graphMerge.ts"
Cohesion: 0.10
Nodes (32): CognitiveTopologyResponse, getStructuralEdges(), CortexGraphProps, buildMergedGraphData(), EXEC_TYPES, formatCommunityLabel(), getNeuronSize(), MergedEdge (+24 more)

### Community 64 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 65 - "cortex/types.ts"
Cohesion: 0.12
Nodes (31): getEventPulses(), EventSource, TopologyEdge, TopologyNode, CortexInspectorRail(), CortexInspectorRailProps, TABS, CortexLiveFeed() (+23 more)

### Community 66 - "._poll_pr_feedback"
Cohesion: 0.06
Nodes (7): _bot_login(), _consider(), _one(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts()

### Community 69 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 70 - "archive_relief.py"
Cohesion: 0.09
Nodes (6): memory_ratio(), MemoryRelief, relief_attempts(), ZsetKeysetCursor, _missing(), trim_index()

### Community 72 - "KnowledgeGraphStore"
Cohesion: 0.14
Nodes (5): _acquire(), _acquire_public_slot(), KnowledgeGraphStore, _sanitize(), _with_timeout()

### Community 73 - "dispatch.py"
Cohesion: 0.12
Nodes (14): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), parse_tpm_limit(), get_default_role_cli_map() (+6 more)

### Community 74 - "archive_models.py"
Cohesion: 0.12
Nodes (11): canonical_digest(), stored_copy_matches(), _as_dict(), build_summary_json(), dedup_turn_images(), _evidence(), _first_image_index(), has_binary_payloads() (+3 more)

### Community 75 - "graphSync.ts"
Cohesion: 0.12
Nodes (25): eventColor(), DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel() (+17 more)

### Community 76 - "archive_repo_memory.py"
Cohesion: 0.11
Nodes (6): keyset_rows(), OutageSwitch, InMemoryEventArchiveRepository, InMemoryReportArchiveRepository, _score(), report_key()

### Community 77 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 78 - "._close_and_broadcast"
Cohesion: 0.08
Nodes (3): _event_token_tenant(), _has_non_user_turns(), _is_seed_turn()

### Community 79 - "archive_consumer.py"
Cohesion: 0.10
Nodes (5): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, cold_tier_ready()

### Community 80 - "HeadhunterCircuitBreaker"
Cohesion: 0.08
Nodes (4): HeadhunterCircuitBreaker, on_headhunter_done(), _raise_if_systemic_failure(), start_headhunter_task()

### Community 81 - "NightwatcherObserver"
Cohesion: 0.11
Nodes (6): ShiftReport, _append_user_turn(), _env_float(), _env_int(), NightwatcherObserver, _finalize_analysis_handover()

### Community 84 - "observations_mgmt.py"
Cohesion: 0.10
Nodes (10): get_report_client(), render_pdf(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report(), rename_observation() (+2 more)

### Community 85 - "datetime"
Cohesion: 0.11
Nodes (11): _resolve_maintainer_enum(), _esc(), _esc_join(), get_github_auth(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key() (+3 more)

### Community 87 - "VectorStore"
Cohesion: 0.10
Nodes (3): _decode_cursor(), _encode_cursor(), VectorStore

### Community 88 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 89 - "build"
Cohesion: 0.11
Nodes (9): handler(), main(), setup_subreaper(), build(), _loop(), main(), touch_health(), SchemaGuard (+1 more)

### Community 90 - "cli-setup.js"
Cohesion: 0.12
Nodes (24): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+16 more)

### Community 91 - "approval_blocks.py"
Cohesion: 0.18
Nodes (15): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+7 more)

### Community 92 - "CortexGraph.tsx"
Cohesion: 0.10
Nodes (13): SIGMA_SETTINGS, SIGMA_STYLE, DragAndEdgeHandler(), DragAndEdgeHandlerProps, navBtnStyle, NavigationControls(), NavigationControlsProps, WebGLContextGuard() (+5 more)

### Community 93 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 95 - "AsyncGitHubClient"
Cohesion: 0.14
Nodes (6): AsyncGitHubClient, _handle_rate_limit(), is_shared_installation_manager(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 98 - "slack_onboarding.py"
Cohesion: 0.17
Nodes (11): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), register_onboarding_handlers(), _handle_view() (+3 more)

### Community 100 - "NeuronInfoPanel.tsx"
Cohesion: 0.12
Nodes (21): AGENTS, DOMAINS, HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS, PHASE_TOOL_PRIORITY, PHASES, StructuralEdge (+13 more)

### Community 101 - "jira_incident.py"
Cohesion: 0.12
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 102 - "EventArchiveRepository"
Cohesion: 0.09
Nodes (3): CortexRepository, EventArchiveRepository, ReportArchiveRepository

### Community 104 - "reconcile.py"
Cohesion: 0.17
Nodes (10): sanitize_redis_port(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main() (+2 more)

### Community 106 - "handlers_cross_event.py"
Cohesion: 0.14
Nodes (11): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), can_cross_event_mutate(), _check_cross_event(), _clean_part(), event_session_tenant_kwargs() (+3 more)

### Community 107 - "iam_teams.py"
Cohesion: 0.16
Nodes (8): invalidate_binding_cache(), collect_extra_lookup_groups(), create_team(), delete_team(), _sget(), _sync_group_lookup(), update_team(), _validate_team_channel()

### Community 108 - "active_repo_or_503"
Cohesion: 0.16
Nodes (10): get_iam_notifier(), create_assistance_request(), create_join_request(), decide_join_request(), list_inbox(), resolve_assistance_request(), get_iam_audit(), active_repo_or_503() (+2 more)

### Community 110 - "archive_reports_pg.py"
Cohesion: 0.10
Nodes (5): _indexed_at(), PgReportArchiveRepository, sanitize_text(), ensure_schema(), tenant_predicate_sql()

### Community 112 - "IAMError"
Cohesion: 0.11
Nodes (8): IAMError, IAMInternalError, IdpManagedError, create_binding(), delete_binding(), _invalidate_bindings(), list_bindings(), update_binding()

### Community 113 - "observers/kargo.py"
Cohesion: 0.18
Nodes (7): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s()

### Community 114 - "iam_schemas.py"
Cohesion: 0.15
Nodes (12): OnboardingSubmitRequest, AssistanceRequestCreate, AssistanceResolveRequest, BindingCreateRequest, BindingUpdateRequest, JoinDecisionRequest, JoinRequestCreate, MembershipUpsertRequest (+4 more)

### Community 115 - "archive_sweeper.py"
Cohesion: 0.15
Nodes (6): warm_copy_confirmed(), cheap_candidates(), fetch_docs(), _get_many(), safe_doc_version(), ArchiveBackfillSweeper

### Community 116 - "claude-guard.js"
Cohesion: 0.15
Nodes (16): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+8 more)

### Community 117 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 118 - "jenkins.py"
Cohesion: 0.12
Nodes (6): _annotation_replace(), BuildDetails, JenkinsPlatformPort, JobRunState, _strip_pipeline_annotations(), ViewScanResult

### Community 119 - "AgentSessionStore"
Cohesion: 0.16
Nodes (7): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), agent_ws_endpoint(), websocket_endpoint()

### Community 120 - "FlowCollector"
Cohesion: 0.14
Nodes (4): FlowSnapshot, _aggregate_wip_by_team(), FlowCollector, _norm_wip_team()

### Community 121 - "topology_assembler.py"
Cohesion: 0.27
Nodes (12): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons(), _ingest_memories() (+4 more)

### Community 123 - "archive_cold_tier.py"
Cohesion: 0.17
Nodes (7): cold_lookup(), _found(), is_valid_event_id(), journal_event_ids(), prefetch_journal_stamps(), _uses_tri_state(), ColdLookupResult

### Community 124 - "FailureLedger"
Cohesion: 0.14
Nodes (3): FailureLedger, is_oom(), is_transient()

### Community 125 - "archive_item.py"
Cohesion: 0.19
Nodes (7): ArchiveItemProcessor, ItemResult, _accepts_raw_sha1(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1()

### Community 126 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 127 - "GraphLoader.tsx"
Cohesion: 0.20
Nodes (12): GraphLoader(), GraphLoaderProps, CortexView, MergedGraphData, buildHullsFromGraph(), HullLayerController(), HullLayerControllerProps, createLensAnimator() (+4 more)

### Community 129 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 130 - "ArchiveTenantFilter"
Cohesion: 0.18
Nodes (6): ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email(), tenant_sql_args()

### Community 132 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (15): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+7 more)

### Community 134 - "graph_recall.py"
Cohesion: 0.18
Nodes (7): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups()

### Community 135 - "slack_iam_blocks.py"
Cohesion: 0.27
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 136 - "raise_iam_http"
Cohesion: 0.18
Nodes (6): list_my_pending_requests(), patch_my_preferences(), post_onboarding(), _require_ready_user(), PreferencesPatchRequest, raise_iam_http()

### Community 138 - "hashlib"
Cohesion: 0.22
Nodes (5): build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json(), sha8_text()

### Community 139 - "generate_map.py"
Cohesion: 0.19
Nodes (6): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 141 - "._process_candidates"
Cohesion: 0.13
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 142 - ".replay_stashed_prompt"
Cohesion: 0.22
Nodes (6): _handle_open(), claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt()

### Community 143 - "upsert_team_member"
Cohesion: 0.14
Nodes (5): get_inbox_count(), _check_team_scope(), list_team_members(), upsert_team_member(), list_teams()

### Community 149 - "IncidentAdapterPort"
Cohesion: 0.14
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 152 - "handlers_planning.py"
Cohesion: 0.24
Nodes (6): _auto_complete_step(), _canonical_role(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 153 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 155 - "JarvisMemoryPage.tsx"
Cohesion: 0.27
Nodes (12): dismissProposals(), EnhancementProposal, getHandoffReports(), getProposals(), HandoffReport, FilterMode, formatDate(), formatTime() (+4 more)

### Community 160 - "adf_to_markdown"
Cohesion: 0.32
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 161 - "nightwatcher_prompt.py"
Cohesion: 0.20
Nodes (5): build_manifest_table(), build_report_iteration_prompt(), build_system_prompt(), extract_event_links(), normalize_gitlab_host()

### Community 162 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 163 - "build_gate_context"
Cohesion: 0.18
Nodes (5): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 169 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 176 - "init_iam_lifespan"
Cohesion: 0.28
Nodes (3): on_iam_healthy(), _health_supervisor_loop(), init_iam_lifespan()

### Community 182 - "list_failed_stages"
Cohesion: 0.25
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 185 - "can_transition_to_close"
Cohesion: 0.29
Nodes (3): _is_close_phase_fc(), can_transition_to_close(), resolve_event_domain()

### Community 190 - "followup_context.py"
Cohesion: 0.48
Nodes (3): _age_str(), build_followup_context(), build_followup_turns()

### Community 191 - "_compute_processed_up_to"
Cohesion: 0.33
Nodes (3): _compute_processed_up_to(), _is_participant_turn(), _is_steering_turn()

## Knowledge Gaps
- **104 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `LiveAPIAdapter`, `queue.py`, `ConversationTurn`, `is_tenancy_enforced`, `asyncio`, `brain.py`, `typing`, `src/models.py`, `._handle_tool_call`, `Brain`, `main.py`, `auth.py`, `dashboard_ws.py`, `ScheduleRepository`, `EventRepository`, `EventEvidence`, `routes/timekeeper.py`, `EventDocument`, `vcs_approval.py`, `agent_ws_handler.py`, `nightwatcher_tools.py`, `get_quota_registry`, `ArchiveReportWriter`, `archivist_wiring.py`, `HeadhunterJira`, `.__init__`, `archive_relief.py`, `archive_consumer.py`, `NightwatcherObserver`, `observations_mgmt.py`, `build`, `observers/kargo.py`, `archive_sweeper.py`, `FlowCollector`, `archive_cold_tier.py`, `FailureLedger`, `archive_item.py`?**
  _High betweenness centrality (0.144) - this node is a cross-community bridge._
- **Are the 111 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 111 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.007527195027195027 - nodes in this community are weakly interconnected._
- **Why does `PrincipalContext` connect `PrincipalContext` to `BlackboardState`, `queue.py`, `is_tenancy_enforced`, `raise_iam_http`, `brain.py`, `upsert_team_member`, `typing`, `Brain`, `main.py`, `auth.py`, `dashboard_ws.py`, `AssistanceRequestRecord`, `routes/timekeeper.py`, `list_failed_stages`, `IAMRepositoryPort`, `patch_platform_admin`, `llm_stats`, `iam_teams.py`, `active_repo_or_503`, `IAMError`?**
  _High betweenness centrality (0.048) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `queue.py` be split into smaller, more focused modules?**
  _Cohesion score 0.015991471215351813 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `queue.py`, `ConversationTurn`, `is_tenancy_enforced`, `src/ports.py`, `PrincipalContext`, `hashlib`, `brain.py`, `src/models.py`, `main.py`, `dashboard_ws.py`, `IdleTimeoutManager`, `EventEvidence`, `._run_agent_task`, `EventDocument`, `ReconcileScheduler`, `._resolve_llm_params`, `JarvisPeerPort`, `agents/__init__.py`, `._detect_repetition_collapse`, `._is_rate_limit`, `.start_event_loop`, `.__init__`, `._shed_context_for_quota`, `._count_global_wip`, `._enrich_graph_from_agent`, `._extract_jira_context`, `._close_and_broadcast`, `.append_and_broadcast`, `.broadcast`, `._github_pr_differs`, `.next_turn_number`, `.set_headhunter_close_signal`, `._consume_jenkins_retrigger_signal`, `._get_adapter`, `.process_event`, `PulseBatch`, `BrainSkillLoader`, `SlackIamNotifier`, `ReflexSearcher`, `AgentSessionStore`, `FlowCollector`?**
  _High betweenness centrality (0.036) - this node is a cross-community bridge._