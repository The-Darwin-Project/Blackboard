# Graph Report - Blackboard  (2026-12-15)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7493 nodes · 20289 edges · 236 communities (120 shown, 116 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1661 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `071defe8`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- auth.py
- PrincipalContext
- queue.py
- dashboard_ws.py
- typing
- ConversationTurn
- WorkspaceInspector.tsx
- Brain
- main.py
- src/models.py
- client.ts
- iam.ts
- Archivist
- IAMRepositoryPort
- EventEvidence
- api/types.ts
- Headhunter
- records.py
- brain.py
- credentials.js
- tool_gates.py
- is_tenancy_enforced
- EventRepository
- IAMNotFoundError
- EventDocument
- EventHistory.tsx
- IAMDatabasePool
- ref_react
- GitLabPlatform
- EventSidebar.tsx
- useCortexData.ts
- Any
- ReconcileScheduler
- GitHubAppAuth
- infer_tenant_stamp
- cli-executor.js
- ws-client.js
- jenkins-mcp.js
- ._process_with_llm
- App.tsx
- GeminiAdapter
- AgentRegistry
- BrainSkillLoader
- hooks/index.ts
- agent_ws_handler.py
- types.py
- Aligner
- Any
- DashboardWSAdapter
- _BrainToolContext
- KargoObserver
- formatter.py
- SlackChannel
- observations_mgmt.py
- record_token_usage
- ClaudeAdapter
- storage-recycler.js
- ArchitectureGraph.tsx
- EphemeralProvisioner
- ChatInput.tsx
- StreamGrid.tsx
- _run
- vcs_approval.py
- slack_onboarding.py
- TokenMeter
- ._process_candidates
- useTimeKeeper.ts
- handlers_integration.py
- dispatch.py
- GitHubPlatform
- event_to_markdown
- cache.py
- KubernetesSpawnHealthAdapter
- .poll_work_items
- VcsPlatformPort
- StateWatcher
- CortexGraph.tsx
- TaskTokenRedisAdapter
- fileAttachments.ts
- ._poll_pr_feedback
- IdleTimeoutManager
- BoolOutcome
- VcsContext
- KnowledgeGraphStore
- SecurityError
- JenkinsObserver
- llm_error_classifier.py
- slack.py
- ._poll_issues
- binding_resolver.py
- NightwatcherObserver
- SlackAccessGate
- reconcile.py
- LiveAPIAdapter
- ArgoCDObserver
- PulseBatch
- JarvisPeerPort
- start_headhunter_task
- QuotaTracker
- nightwatcher_tools.py
- TopologyRepository
- .create_platform_event
- slack_approvals.py
- claude-guard.js
- cli-setup.js
- JenkinsAdapter
- reanalyze_mission
- state.js
- ._handle_tool_call
- ReflexSearcher
- HeadhunterCircuitBreaker
- K8sNonceSecretAdapter
- AgentSessionStore
- catalog-skills.js
- EventDrillDown.tsx
- build_onboarding_cta_blocks
- SlackIamNotifier
- schema.py
- state/__init__.py
- nightwatcher.py
- ObservationRepository
- ShiftsPage.tsx
- slack_iam_blocks.py
- MetricsRepository
- EscalationRepository
- JiraIncidentAdapter
- OIDCKeyAdapter
- create_adapter
- graph_recall.py
- cortex/types.ts
- generate_map.py
- JenkinsPlatformPort
- ._connect
- HeadhunterJira
- ScheduleRepository
- evaluate_gates
- _report_predicate
- JarvisMemoryPage.tsx
- NeuronInfoPanel.tsx
- usage-tracker.js
- ._process_message
- .fetch_context
- CortexLiveFeed.tsx
- AuthzCachePort
- GitLabTokenAuth
- cortex-constants.ts
- CortexDevPage.tsx
- ._run_clustering_agent
- adf_to_markdown
- has_unevaluated_close_blocker
- oidc_prewarm.py
- .has_reeval_signal
- build_gate_context
- BrainLifecyclePort
- generate_event_title
- ConversationMessage
- FlowCollector
- TimeKeeperObserver
- list_failed_stages
- subreaper.py
- ._run_analysis_loop
- update_notebook_note
- llm_stats
- io
- JITIdentityReconciler
- dex_proxy
- .get_job_run_state
- submit_feedback
- get_intermediate_tools
- findDuplicateJsonKeys.ts
- gh-wrapper.sh
- huddleSendMessage.sh
- sendResults.sh
- _select_dispatch_tier
- _patch_enum_fields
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

## Communities (236 total, 116 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (9): ArchitectureEvent, delete_notebook_note(), get_shift_detail(), list_shifts(), get_topology(), list_services(), BlackboardState, _match() (+1 more)

### Community 1 - "auth.py"
Cohesion: 0.02
Nodes (78): can_override_domain(), can_rename_event(), _claims_to_user(), get_user_from_websocket(), is_valid_bff_token(), _normalize_email(), require_authenticated_if_enabled(), UserContext (+70 more)

### Community 2 - "PrincipalContext"
Cohesion: 0.03
Nodes (67): _resolve_and_submit(), resolve_principal(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), invalidate_binding_cache() (+59 more)

### Community 3 - "queue.py"
Cohesion: 0.03
Nodes (79): resolve_lesson_source_team_id(), get_archivist(), _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items(), apply_lessons(), ApproveRequest, _build_active_row() (+71 more)

### Community 4 - "dashboard_ws.py"
Cohesion: 0.04
Nodes (59): _parse_ws_attachments(), spawn_event_namer_task(), can_append_message(), can_approve_event(), _get_header(), get_user_from_request(), is_auth_enabled(), prompt_display_name() (+51 more)

### Community 5 - "typing"
Cohesion: 0.03
Nodes (18): _annotation_replace(), _strip_pipeline_annotations(), _secret_name(), loads_dict(), _sanitize_lesson_text(), handle_ask_release_ai(), _env_flag(), _parse_job_metadata() (+10 more)

### Community 6 - "ConversationTurn"
Cohesion: 0.04
Nodes (55): emit_tool_result(), handle_post_sticky_note(), handle_recall_pruned_turns(), _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent() (+47 more)

### Community 7 - "WorkspaceInspector.tsx"
Cohesion: 0.04
Nodes (94): updateEventTitle(), ActiveEvent, CiContext, ConversationTurn, EventEvidence, TokenUsageDict, AgentStreamCard(), AgentStreamCardProps (+86 more)

### Community 8 - "Brain"
Cohesion: 0.04
Nodes (12): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _event_token_tenant(), _is_automated_nudge(), _is_participant_turn() (+4 more)

### Community 9 - "main.py"
Cohesion: 0.03
Nodes (31): Architect, AgentClient, Developer, set_incident_options(), SysAdmin, set_oidc_adapter(), get_aligner(), get_architect() (+23 more)

### Community 10 - "src/models.py"
Cohesion: 0.03
Nodes (38): AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ChatRequest, ChatResponse, EventInput, EventMetrics (+30 more)

### Community 11 - "client.ts"
Cohesion: 0.04
Nodes (92): bulkDeleteObservations(), deleteObservation(), exportObservations(), ExtractedCorrection, ExtractedLesson, ExtractionResult, generateObservationsReport(), getActiveEvents() (+84 more)

### Community 12 - "iam.ts"
Cohesion: 0.07
Nodes (88): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+80 more)

### Community 13 - "Archivist"
Cohesion: 0.04
Nodes (4): Archivist, _decode_cursor(), _encode_cursor(), VectorStore

### Community 14 - "IAMRepositoryPort"
Cohesion: 0.04
Nodes (17): MemoryOnboardingMixin, DecisionOutcome, OnboardingInput, OnboardingResult, PreferencesInput, submit_user_onboarding(), update_user_preferences(), IAMRepositoryPort (+9 more)

### Community 15 - "EventEvidence"
Cohesion: 0.04
Nodes (35): _is_event_closed_or_missing(), format_evidence_decay_reference(), turn_to_parts(), _clean_lines(), format_event_state_tail(), _get_static_maintainer_emails(), PlatformBreakerStatus, PlatformQueueItem (+27 more)

### Community 16 - "api/types.ts"
Cohesion: 0.03
Nodes (82): ApiError, getFlowHistory(), getLlmTelemetry(), submitApprovalDecision(), AdminSource, Agent, AlignerPendingItem, AppNode (+74 more)

### Community 17 - "Headhunter"
Cohesion: 0.04
Nodes (13): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+5 more)

### Community 18 - "records.py"
Cohesion: 0.05
Nodes (15): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, IdpManagedError, ResourceAlreadyBoundError (+7 more)

### Community 19 - "brain.py"
Cohesion: 0.03
Nodes (41): _batch_is_terminal_for_flush(), _close_unanswered_fc(), compute_dispatch_backpressure(), _compute_processed_up_to(), _contents_have_pruned_or_decayed(), _has_non_user_turns(), _init_tool_names(), _is_close_phase_fc() (+33 more)

### Community 20 - "credentials.js"
Cohesion: 0.05
Nodes (81): removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), writeAgyMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto (+73 more)

### Community 21 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 22 - "is_tenancy_enforced"
Cohesion: 0.04
Nodes (31): _build_event_state_tail_block(), _safe_int(), _coerce_turn_int(), handle_inspect_event(), handle_read_sticky_notes(), _parse_turn_int(), _sanitize_recalled(), _filter_journal_entries_for_caller() (+23 more)

### Community 24 - "IAMNotFoundError"
Cohesion: 0.07
Nodes (31): DuplicatePendingRequestError, IAMNotFoundError, IAMValidationError, TeamMembershipClaim, normalize_vcs_username(), validate_display_name(), append_audit_log(), set_platform_admin() (+23 more)

### Community 26 - "EventHistory.tsx"
Cohesion: 0.05
Nodes (50): getReport(), getReports(), ReportFull, ReportMeta, SubjectType, CompactCardStrip(), EventHistory(), TimeRange (+42 more)

### Community 27 - "IAMDatabasePool"
Cohesion: 0.05
Nodes (35): collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop(), init_iam_lifespan() (+27 more)

### Community 28 - "ref_react"
Cohesion: 0.06
Nodes (61): applyLessons(), approveEvent(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), deleteNote() (+53 more)

### Community 29 - "GitLabPlatform"
Cohesion: 0.06
Nodes (4): GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch()

### Community 30 - "EventSidebar.tsx"
Cohesion: 0.07
Nodes (60): closeEvent(), dispatchOpsError(), HeadhunterTodo, AgentRegistryEntry, ContextMenu(), ContextMenuItem, ContextMenuProps, AgentGroups (+52 more)

### Community 31 - "useCortexData.ts"
Cohesion: 0.08
Nodes (51): enforceCasualDomain(), getCognitiveGraph(), getCortexActivity(), getEventReport(), getKGServiceDetail(), getKGServices(), getKGStats(), getKnowledgeById() (+43 more)

### Community 32 - "Any"
Cohesion: 0.07
Nodes (16): get_user_from_slack(), admit_slack_user(), handle_app_home_opened(), handle_app_mention(), handle_approve(), handle_approve_sha(), handle_create_event_modal(), handle_darwin_command() (+8 more)

### Community 33 - "ReconcileScheduler"
Cohesion: 0.04
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 34 - "GitHubAppAuth"
Cohesion: 0.05
Nodes (9): AsyncGitHubClient, _find_pem_file(), GitHubAppAuth, _handle_rate_limit(), is_shared_installation_manager(), MultiInstallationManager, _paginate_github_get(), parse_github_next_link() (+1 more)

### Community 35 - "infer_tenant_stamp"
Cohesion: 0.08
Nodes (24): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, can_slack_user_mutate_event(), resolve_slack_intake_stamp() (+16 more)

### Community 36 - "cli-executor.js"
Cohesion: 0.07
Nodes (52): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+44 more)

### Community 37 - "ws-client.js"
Cohesion: 0.06
Nodes (50): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+42 more)

### Community 38 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 39 - "._process_with_llm"
Cohesion: 0.04
Nodes (6): _BatchContext, ContextFlags, _ensure_recall_tool_if_needed(), _QuotaShedState, RepetitionCollapse, _retry_backoff_delay()

### Community 40 - "App.tsx"
Cohesion: 0.07
Nodes (45): getConfig(), getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setScopeHeaderGetter(), setTokenGetter(), setWSAuthFailureCallback(), AuthConfig (+37 more)

### Community 41 - "GeminiAdapter"
Cohesion: 0.06
Nodes (16): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_part_signature(), GeminiAdapter (+8 more)

### Community 42 - "AgentRegistry"
Cohesion: 0.07
Nodes (7): AgentConnection, AgentRegistry, _build_prompt(), consume_wake_task(), dispatch_to_agent(), send_cancel(), TaskBridge

### Community 43 - "BrainSkillLoader"
Cohesion: 0.04
Nodes (4): _parse_positive_int_env(), BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort

### Community 44 - "hooks/index.ts"
Cohesion: 0.07
Nodes (43): getClosedEvents(), getEvents(), getService(), getTopology(), AppConfig, ArchitectureEvent, ArgoCDOperation, Service (+35 more)

### Community 45 - "agent_ws_handler.py"
Cohesion: 0.08
Nodes (17): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+9 more)

### Community 46 - "types.py"
Cohesion: 0.07
Nodes (22): _extract_call_syntax(), reset_quota_registry(), QuotaExhaustedError, RequestExceedsBurstError, _stale_reservation_ttl_s(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token() (+14 more)

### Community 48 - "Any"
Cohesion: 0.08
Nodes (22): _build_active_overlay(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _collect_turn_overlay_part(), _extract_accepted_domain(), _extract_accepted_phase() (+14 more)

### Community 49 - "DashboardWSAdapter"
Cohesion: 0.11
Nodes (7): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _split_bindings(), _strip_expired_roles(), DecisionRequest

### Community 51 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 52 - "formatter.py"
Cohesion: 0.07
Nodes (23): build_approval_blocks(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), build_access_denied_home_view(), build_home_tab_view() (+15 more)

### Community 53 - "SlackChannel"
Cohesion: 0.06
Nodes (4): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel

### Community 54 - "observations_mgmt.py"
Cohesion: 0.06
Nodes (12): render_pdf(), build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations() (+4 more)

### Community 55 - "record_token_usage"
Cohesion: 0.09
Nodes (20): Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, record_token_usage(), get_quota_registry(), acquire_raw_genai() (+12 more)

### Community 56 - "ClaudeAdapter"
Cohesion: 0.07
Nodes (8): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMResponse, delta()

### Community 57 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 58 - "ArchitectureGraph.tsx"
Cohesion: 0.07
Nodes (30): HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout(), ArchitectureGraphInner(), buildGraph() (+22 more)

### Community 59 - "EphemeralProvisioner"
Cohesion: 0.07
Nodes (4): RegNonceSecretPort, DispatchMetrics, EphemeralProvisioner, SpawnFailed

### Community 60 - "ChatInput.tsx"
Cohesion: 0.10
Nodes (26): createChatEvent(), TurnAttachment, AttachmentTray(), AttachmentTrayProps, formatBytes(), ChatInputProps, Draft, LastSubmission (+18 more)

### Community 61 - "StreamGrid.tsx"
Cohesion: 0.10
Nodes (31): getFlowMetrics(), FlowMetrics, Dashboard(), FlowHealthWidget(), queueColor(), wipColor(), GridTile(), GridTileProps (+23 more)

### Community 62 - "_run"
Cohesion: 0.13
Nodes (3): IAMInternalError, PostgresIAMRepository, _run()

### Community 63 - "vcs_approval.py"
Cohesion: 0.09
Nodes (17): get_installation_manager(), get_gitlab_auth(), normalize_gitlab_host(), resolve_ca_bundle(), _usable_ca_file(), ApprovalDriftResult, check_approval_sha_drift(), _effective_gitlab_context() (+9 more)

### Community 64 - "slack_onboarding.py"
Cohesion: 0.11
Nodes (15): parse_onboarding_view_state(), register_iam_action_handlers(), register_onboarding_handlers(), _handle_open(), _handle_view(), derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token() (+7 more)

### Community 65 - "TokenMeter"
Cohesion: 0.07
Nodes (6): get_token_meter(), BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 66 - "._process_candidates"
Cohesion: 0.06
Nodes (13): _clamp_confidence(), _flood_service_key(), _outage_service_key(), _prepare_console_tail(), _redact_build_parameters(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text() (+5 more)

### Community 67 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 68 - "handlers_integration.py"
Cohesion: 0.09
Nodes (18): _get_jira_reporter(), handle_refresh_github_context(), _emit(), _is_darwin_reentrant_caller(), _is_positive_int(), jenkins_retrigger_cooldown_key(), _parse_poll_interval(), _resolve_slack_user() (+10 more)

### Community 69 - "dispatch.py"
Cohesion: 0.11
Nodes (15): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled(), parse_tpm_limit() (+7 more)

### Community 71 - "event_to_markdown"
Cohesion: 0.09
Nodes (13): _resolve_maintainer_enum(), CIAnalysis, _esc(), _esc_join(), event_to_markdown(), get_github_auth(), _dedupe(), _extract_evidence_maintainer_emails() (+5 more)

### Community 72 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 73 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.09
Nodes (4): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult

### Community 76 - "StateWatcher"
Cohesion: 0.08
Nodes (4): PollFn, _QueueEntry, StateWatcher, _Subscription

### Community 77 - "CortexGraph.tsx"
Cohesion: 0.11
Nodes (24): eventColor(), getExecutiveNeurons(), getStructuralEdges(), DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes (+16 more)

### Community 78 - "TaskTokenRedisAdapter"
Cohesion: 0.13
Nodes (7): _decode(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 79 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 80 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 83 - "VcsContext"
Cohesion: 0.11
Nodes (3): _get_canonical_or_alias(), VcsContext, _validate_plan_yaml()

### Community 84 - "KnowledgeGraphStore"
Cohesion: 0.15
Nodes (4): _acquire(), KnowledgeGraphStore, _sanitize(), _with_timeout()

### Community 85 - "SecurityError"
Cohesion: 0.08
Nodes (4): _check_security(), safe_execution(), wrapper(), SecurityError

### Community 87 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 88 - "slack.py"
Cohesion: 0.11
Nodes (9): table_block_to_code_block(), _safe_stash(), _PlanDecision, claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt() (+1 more)

### Community 90 - "binding_resolver.py"
Cohesion: 0.14
Nodes (14): _BindingSnapshot, current_cache_gen(), _current_gen(), get_all_team_slack_channels(), get_cached_bindings(), _get_lock(), _load_snapshot(), _match_snap_team() (+6 more)

### Community 91 - "NightwatcherObserver"
Cohesion: 0.11
Nodes (5): ShiftReport, _env_float(), _env_int(), NightwatcherObserver, build_system_prompt()

### Community 93 - "reconcile.py"
Cohesion: 0.15
Nodes (10): sanitize_redis_port(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main() (+2 more)

### Community 96 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 99 - "QuotaTracker"
Cohesion: 0.11
Nodes (4): _parse_ceiling_ratio(), QuotaPoolRegistry, _parse_priority_aging_sec(), QuotaTracker

### Community 100 - "nightwatcher_tools.py"
Cohesion: 0.16
Nodes (13): ShiftIncident, ShiftInvestigation, execute_tool(), _handle_consult_deep_memory(), _handle_declare_clusters(), _handle_dispatch_investigation(), _handle_get_event_report(), _handle_post_shift_summary() (+5 more)

### Community 103 - "slack_approvals.py"
Cohesion: 0.21
Nodes (13): build_writein_modal(), verify_writein_metadata(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error() (+5 more)

### Community 104 - "claude-guard.js"
Cohesion: 0.15
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 105 - "cli-setup.js"
Cohesion: 0.13
Nodes (20): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+12 more)

### Community 107 - "reanalyze_mission"
Cohesion: 0.15
Nodes (9): approve_mission(), dismiss_mission(), _jira_candidates(), _jira_config(), reanalyze_mission(), retry_mission(), _validate_jira_key(), extract_jira_context() (+1 more)

### Community 108 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 112 - "K8sNonceSecretAdapter"
Cohesion: 0.14
Nodes (6): _event_label_value(), K8sNonceSecretAdapter, get_kg_store(), get_service_detail(), get_stats(), list_services()

### Community 113 - "AgentSessionStore"
Cohesion: 0.15
Nodes (7): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), agent_ws_endpoint(), websocket_endpoint()

### Community 114 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 115 - "EventDrillDown.tsx"
Cohesion: 0.18
Nodes (13): getEventPulses(), BrainCore(), CortexLiveFeedProps, EventDrillDown(), EventDrillDownProps, FRICTION_COLORS, WHISPER_COLORS, PulseTimeline() (+5 more)

### Community 118 - "build_onboarding_cta_blocks"
Cohesion: 0.18
Nodes (6): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 120 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 121 - "state/__init__.py"
Cohesion: 0.14
Nodes (3): skills_version(), get_redis(), RedisClient

### Community 122 - "nightwatcher.py"
Cohesion: 0.16
Nodes (7): build_report_iteration_prompt(), build_summary_prompt(), extract_full_links(), build_extend_tool(), build_report_tool(), build_summary_tool(), _handle_extend_incident()

### Community 124 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (16): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+8 more)

### Community 126 - "slack_iam_blocks.py"
Cohesion: 0.27
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 131 - "create_adapter"
Cohesion: 0.13
Nodes (6): get_adapter(), create_adapter(), get_quota_tracker(), LLMPort, _load_brain_context(), refine_instructions()

### Community 132 - "graph_recall.py"
Cohesion: 0.19
Nodes (5): _format_graph_context(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups()

### Community 134 - "cortex/types.ts"
Cohesion: 0.19
Nodes (13): EventSource, KGServiceEntity, CortexGraphProps, GraphLoaderProps, PulseTimelineProps, CognitiveGraphResponse, CortexHeartbeatMessage, FrictionIndicator (+5 more)

### Community 135 - "generate_map.py"
Cohesion: 0.21
Nodes (6): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 136 - "JenkinsPlatformPort"
Cohesion: 0.14
Nodes (3): BuildDetails, JenkinsPlatformPort, ViewScanResult

### Community 140 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 141 - "_report_predicate"
Cohesion: 0.21
Nodes (6): list_reports(), _report_predicate(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa()

### Community 142 - "JarvisMemoryPage.tsx"
Cohesion: 0.27
Nodes (12): dismissProposals(), EnhancementProposal, getHandoffReports(), getProposals(), HandoffReport, FilterMode, formatDate(), formatTime() (+4 more)

### Community 143 - "NeuronInfoPanel.tsx"
Cohesion: 0.24
Nodes (12): KGServiceDetail, asNumber(), asString(), asStringArray(), Badge(), describeNeuron(), Hdr(), NeuronInfoPanel() (+4 more)

### Community 144 - "usage-tracker.js"
Cohesion: 0.26
Nodes (10): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+2 more)

### Community 148 - "CortexLiveFeed.tsx"
Cohesion: 0.24
Nodes (10): CortexHeartbeat(), CortexHeartbeatProps, ensureKeyframes(), CortexLiveFeed(), FILTER_PILLS, FilterKey, getStoredFilter(), MESSAGE_STYLES (+2 more)

### Community 151 - "cortex-constants.ts"
Cohesion: 0.18
Nodes (10): AGENTS, DOMAINS, HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS, PHASE_TOOL_PRIORITY, PHASES, StructuralEdge (+2 more)

### Community 152 - "CortexDevPage.tsx"
Cohesion: 0.31
Nodes (9): CortexDevPage(), devQueryClient, MOCK_CORTEX_STATUS, MOCK_EVENT_ID, MOCK_NEURONS, MOCK_PULSE_BATCHES, MOCK_SHADOW, MOCK_THINKING (+1 more)

### Community 153 - "._run_clustering_agent"
Cohesion: 0.24
Nodes (3): _fallback_platform(), reconcile_cluster_plan(), salvage_cluster_plan()

### Community 154 - "adf_to_markdown"
Cohesion: 0.40
Nodes (8): _adf_to_text(), adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 156 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 161 - "build_gate_context"
Cohesion: 0.22
Nodes (4): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index()

### Community 170 - "list_failed_stages"
Cohesion: 0.25
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 171 - "subreaper.py"
Cohesion: 0.38
Nodes (3): handler(), main(), setup_subreaper()

### Community 173 - "._run_analysis_loop"
Cohesion: 0.33
Nodes (3): _append_user_turn(), _finalize_analysis_handover(), get_phase_tools()

## Knowledge Gaps
- **116 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `auth.py`, `queue.py`, `dashboard_ws.py`, `typing`, `ConversationTurn`, `Brain`, `main.py`, `HeadhunterJira`, `src/models.py`, `ScheduleRepository`, `_report_predicate`, `EventEvidence`, `brain.py`, `is_tenancy_enforced`, `EventDocument`, `infer_tenant_stamp`, `generate_event_title`, `ConversationMessage`, `BrainSkillLoader`, `agent_ws_handler.py`, `update_notebook_note`, `Any`, `DashboardWSAdapter`, `KargoObserver`, `observations_mgmt.py`, `record_token_usage`, `submit_feedback`, `slack.py`, `NightwatcherObserver`, `LiveAPIAdapter`, `PulseBatch`, `nightwatcher_tools.py`, `reanalyze_mission`, `state/__init__.py`, `nightwatcher.py`?**
  _High betweenness centrality (0.132) - this node is a cross-community bridge._
- **Are the 97 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 97 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.007534670403669057 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `queue.py`, `dashboard_ws.py`, `typing`, `Brain`, `src/models.py`, `EventEvidence`, `brain.py`, `is_tenancy_enforced`, `EventRepository`, `EventDocument`, `GitLabPlatform`, `Any`, `BrainLifecyclePort`, `infer_tenant_stamp`, `._process_with_llm`, `Aligner`, `Any`, `DashboardWSAdapter`, `formatter.py`, `SlackChannel`, `.append_and_broadcast`, `handlers_integration.py`, `GitHubPlatform`, `._poll_pr_feedback`, `IdleTimeoutManager`, `slack.py`, `LiveAPIAdapter`, `._handle_tool_call`?**
  _High betweenness centrality (0.055) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `auth.py` be split into smaller, more focused modules?**
  _Cohesion score 0.021264476931839756 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `PrincipalContext`, `dashboard_ws.py`, `typing`, `ConversationTurn`, `main.py`, `src/models.py`, `EventEvidence`, `brain.py`, `EventDocument`, `._resolve_llm_params`, `ReconcileScheduler`, `infer_tenant_stamp`, `._process_with_llm`, `FlowCollector`, `BrainSkillLoader`, `Any`, `DashboardWSAdapter`, `._escalation_blocked`, `.get_incident_adapter`, `.append_and_broadcast`, `.broadcast`, `.count_global_wip`, `.next_turn_number`, `slack_onboarding.py`, `event_to_markdown`, `._check_chat_staleness`, `StateWatcher`, `._check_jarvis_staleness`, `.clear_cycle_id`, `._determine_thinking_params_legacy`, `._get_conversation_timeout`, `IdleTimeoutManager`, `._get_journal_cached`, `.get_staleness_guard_metrics`, `.has_jarvis_waiters`, `._is_event_deferred`, `.last_processed_time`, `slack.py`, `PulseBatch`, `JarvisPeerPort`, `ReflexSearcher`, `AgentSessionStore`?**
  _High betweenness centrality (0.048) - this node is a cross-community bridge._