# Graph Report - Blackboard  (2026-12-24)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8222 nodes · 22376 edges · 220 communities (130 shown, 90 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1781 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `210ec815`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- types.py
- brain.py
- PrincipalContext
- client.ts
- Brain
- queue.py
- Headhunter
- dependencies.py
- GitHubPlatform
- main.py
- ref_lucide_react
- blackboard.py
- archive_models.py
- ref_react
- GitLabPlatform
- App.tsx
- iam/models.py
- EventEvidence
- Archivist
- EventDocument
- iam.ts
- logging
- nightwatcher.py
- EventRepository
- EventSidebar.tsx
- dashboard_ws.py
- IAMNotFoundError
- IAMRepositoryPort
- credentials.js
- tool_gates.py
- os
- time
- api/types.ts
- tenant_http_helpers.py
- asyncio
- ToolContext
- BrainSkillLoader
- cli-executor.js
- state/__init__.py
- ArchitectureGraph.tsx
- jenkins-mcp.js
- GitHubAppAuth
- DashboardWSAdapter
- dispatch.py
- slack.py
- useMemory.ts
- lifespan
- ._process_with_llm
- archive_cold_tier.py
- ReconcileScheduler
- ZsetKeysetCursor
- routes/timekeeper.py
- repo_onboarding.py
- Any
- _BrainToolContext
- handlers_integration.py
- CortexGraph.tsx
- KargoObserver
- EscalationRepository
- agent_ws_handler.py
- KnowledgeGraphStore
- slack_iam_actions.py
- storage-recycler.js
- .start_event_loop
- lifespan.py
- OpsStateContext.tsx
- ws-client.js
- reconcile.py
- AgentRegistry
- ConversationTurn
- cortex/types.ts
- runTask
- graphMerge.ts
- LiveAPIAdapter
- ._poll_pr_feedback
- jenkins_observer.py
- _run
- AgentClient
- useTimeKeeper.ts
- is_tenancy_enforced
- Aligner
- archive_item.py
- KubernetesSpawnHealthAdapter
- TokenMeter
- _handle_wake_register
- graphSync.ts
- TaskTokenRedisAdapter
- flow_collector.py
- fileAttachments.ts
- ._poll_issues
- reports.py
- IdleTimeoutManager
- SlackAccessGate
- EphemeralProvisioner
- sanitize_untrusted_line
- execute_approval_decision
- ArgoCDObserver
- JenkinsObserver
- orbitalPhysics.ts
- llm_error_classifier.py
- ArchiveDatabasePool
- TopologyRepository
- JenkinsAdapter
- tool_router.py
- jira_incident.py
- ReflexSearcher
- claude-guard.js
- RedisAuthzCache
- FailureLedger
- PulseBatch
- state.js
- topology_assembler.py
- attachments.py
- start_headhunter_task
- HeadhunterCircuitBreaker
- archive_consumer.py
- graph/types.ts
- catalog-skills.js
- JarvisPeerPort
- maintainers.py
- ._process_candidates
- schema.py
- ShiftsPage.tsx
- slack_iam_blocks.py
- OIDCKeyAdapter
- HullLayerController.tsx
- JenkinsPlatformPort
- ._emit_executive_pulse
- ScheduleCreateRequest
- NeuronInfoPanel.tsx
- ._connect
- AgentSessionStore
- handlers_planning.py
- ._github_poll_review_feedback
- HeadhunterJira
- ._poll_and_stage
- FilterRule
- ._extract_context_flags
- evaluate_gates
- slack_stash.py
- RegNonceSecretPort
- process-group.js
- usage-tracker.js
- ._latest_bot_comment
- prefix_builder.py
- tenant_tail.py
- d8_task_token.py
- AuthzCachePort
- archive_outage.py
- GitLabTokenAuth
- ._triage_and_build_evidence
- has_unevaluated_close_blocker
- Backoff
- _get_canonical_or_alias
- BrainLifecyclePort
- ArchiveReportWriter
- TimeKeeperObserver
- adf_to_markdown
- update_notebook_note
- followup_context.py
- .request_stabilization_watch
- _compute_processed_up_to
- build_gate_context
- OIDCKeyPrewarmMiddleware
- rename_observation
- handle_recall_pruned_turns
- can_transition_to_close
- .__init__
- _has_non_user_turns
- _NoAliasSafeLoader
- delete_notebook_note
- delete_observation
- get_shift_detail
- get_intermediate_tools
- _build_skill_refs
- _is_external_input_turn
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

## Communities (220 total, 90 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (6): _filter_journal_entries_for_caller(), get_event_report(), get_topology(), BlackboardState, _match(), calculate_health_from_argocd()

### Community 1 - "types.py"
Cohesion: 0.02
Nodes (53): estimate_content_tokens(), _walk(), ClaudeAdapter, _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part() (+45 more)

### Community 2 - "brain.py"
Cohesion: 0.02
Nodes (58): _close_unanswered_fc(), _contents_have_pruned_or_decayed(), _recall_hits_to_pulses(), _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts() (+50 more)

### Community 3 - "PrincipalContext"
Cohesion: 0.04
Nodes (65): _resolve_and_submit(), is_effective_iam_active(), require_iam_enabled(), invalidate_binding_cache(), get_task_token_missing_counts(), IAMError, PrincipalContext, create_join_with_notify() (+57 more)

### Community 4 - "client.ts"
Cohesion: 0.03
Nodes (135): ApiError, approveEvent(), bulkDeleteObservations(), deleteNote(), deleteObservation(), exportObservations(), ExtractionResult, fetchApi() (+127 more)

### Community 5 - "Brain"
Cohesion: 0.02
Nodes (14): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _clear_recall_emitted(), _event_token_tenant(), _is_automated_nudge() (+6 more)

### Community 6 - "queue.py"
Cohesion: 0.03
Nodes (79): get_token_meter(), get_archivist(), get_brain(), task_token_allows_private_event(), _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items(), apply_lessons() (+71 more)

### Community 7 - "Headhunter"
Cohesion: 0.03
Nodes (16): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+8 more)

### Community 8 - "dependencies.py"
Cohesion: 0.03
Nodes (52): require_authenticated_if_enabled(), get_aligner(), get_architect(), get_argocd_observer(), get_blackboard(), get_developer(), get_kargo_observer(), get_kg_store() (+44 more)

### Community 9 - "GitHubPlatform"
Cohesion: 0.03
Nodes (4): _get_static_maintainer_emails(), GitHubPlatform, _add_fail(), BoolOutcome

### Community 10 - "main.py"
Cohesion: 0.04
Nodes (54): can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_auth_enabled() (+46 more)

### Community 11 - "ref_lucide_react"
Cohesion: 0.04
Nodes (91): createChatEvent(), CiContext, ConversationTurn, EventEvidence, TokenUsageDict, TurnAttachment, AgentStreamCard(), AgentStreamCardProps (+83 more)

### Community 12 - "blackboard.py"
Cohesion: 0.03
Nodes (44): AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ArchitectureEvent, ChatRequest, ChatResponse, CIAnalysis (+36 more)

### Community 13 - "archive_models.py"
Cohesion: 0.04
Nodes (33): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+25 more)

### Community 14 - "ref_react"
Cohesion: 0.04
Nodes (80): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), getReport(), getReports(), submitApprovalDecision(), submitFeedback() (+72 more)

### Community 15 - "GitLabPlatform"
Cohesion: 0.04
Nodes (6): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 16 - "App.tsx"
Cohesion: 0.04
Nodes (89): dismissProposals(), EnhancementProposal, getCognitiveGraph(), getCognitiveTopology(), getConfig(), getCortexActivity(), getHandoffReports(), getProposals() (+81 more)

### Community 17 - "iam/models.py"
Cohesion: 0.05
Nodes (50): IAMDatabaseUnavailableError, IAMInternalError, normalize_email(), ResourceAlreadyBoundError, TeamMembershipClaim, IAMDatabasePool, _init_conn(), append_audit_log() (+42 more)

### Community 18 - "EventEvidence"
Cohesion: 0.04
Nodes (18): spawn_event_namer_task(), get_user_from_slack(), admit_slack_user(), sign_onboarding_token(), SlackChannel, handle_app_home_opened(), handle_app_mention(), handle_create_event_modal() (+10 more)

### Community 19 - "Archivist"
Cohesion: 0.04
Nodes (4): Archivist, _decode_cursor(), _encode_cursor(), VectorStore

### Community 20 - "EventDocument"
Cohesion: 0.03
Nodes (12): _batch_is_terminal_for_flush(), _build_event_state_tail_block(), _is_close_phase_fc(), EventDocument, _resolve_phase(), _build_active_row(), _defer_timeline_fields(), _has_active_subscription() (+4 more)

### Community 21 - "iam.ts"
Cohesion: 0.08
Nodes (85): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+77 more)

### Community 22 - "logging"
Cohesion: 0.04
Nodes (23): run_loop(), touch_health(), build(), _loop(), main(), touch_health(), clear_deep(), reschedule_or_dead() (+15 more)

### Community 23 - "nightwatcher.py"
Cohesion: 0.04
Nodes (33): _sanitize_lesson_text(), record_token_usage(), PulseContext, ShiftIncident, _append_user_turn(), _env_float(), _env_int(), NightwatcherObserver (+25 more)

### Community 24 - "EventRepository"
Cohesion: 0.02
Nodes (3): ConversationMessage, EventRepository, ActiveEventMeta

### Community 25 - "EventSidebar.tsx"
Cohesion: 0.05
Nodes (75): HeadhunterTodo, Incident, ActiveEvent, AgentRegistryEntry, JenkinsPendingItem, JiraMission, DeferCountdownBar(), STATUS_COLORS (+67 more)

### Community 26 - "dashboard_ws.py"
Cohesion: 0.05
Nodes (33): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, can_append_message(), prompt_display_name() (+25 more)

### Community 27 - "IAMNotFoundError"
Cohesion: 0.06
Nodes (14): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, IAMNotFoundError, IdpManagedError (+6 more)

### Community 28 - "IAMRepositoryPort"
Cohesion: 0.04
Nodes (11): MemoryOnboardingMixin, DecisionOutcome, IAMRepositoryPort, IamNotifierPort, IAMOnboardingPort, AssistanceRequestRecord, GroupSyncSnapshot, JoinRequestRecord (+3 more)

### Community 29 - "credentials.js"
Cohesion: 0.05
Nodes (72): buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner(), discoverInstallations(), findGoogleServiceAccountPath(), findPrivateKeyPath() (+64 more)

### Community 30 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 31 - "os"
Cohesion: 0.04
Nodes (26): _get_static_maintainer_emails(), build_manifest_table(), extract_event_links(), dex_proxy(), resolve_dsn(), get_github_auth(), get_installation_manager(), is_shared_installation_manager() (+18 more)

### Community 32 - "time"
Cohesion: 0.05
Nodes (24): _secret_name(), loads_dict(), _safe_seconds(), _parse_interval(), sign_card_token(), _sign_token(), _verify_token(), _needs_idp_upgrade() (+16 more)

### Community 33 - "api/types.ts"
Cohesion: 0.04
Nodes (67): getFlowHistory(), getLlmTelemetry(), AdminSource, Agent, AppNode, ApprovalEffect, ApprovalResolution, AttachmentKind (+59 more)

### Community 34 - "tenant_http_helpers.py"
Cohesion: 0.05
Nodes (23): resolve_automated_stamp(), is_verified_global_task_token_for_event(), _incident_candidates(), list_incidents(), _filter_journal_entries(), get_all_journal(), get_service_journal(), _kargo_candidates() (+15 more)

### Community 35 - "asyncio"
Cohesion: 0.06
Nodes (23): resolve_lesson_source_team_id(), _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, handle_google_web_search() (+15 more)

### Community 36 - "ToolContext"
Cohesion: 0.06
Nodes (17): _consecutive_tpm_defers(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent(), _max_tpm_reserve_defers() (+9 more)

### Community 37 - "BrainSkillLoader"
Cohesion: 0.04
Nodes (5): _parse_positive_int_env(), BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort, BroadcastPort

### Community 38 - "cli-executor.js"
Cohesion: 0.07
Nodes (54): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+46 more)

### Community 39 - "state/__init__.py"
Cohesion: 0.05
Nodes (5): SlackIamNotifier, sanitize_redis_port(), ObservationRepository, get_redis(), RedisClient

### Community 40 - "ArchitectureGraph.tsx"
Cohesion: 0.05
Nodes (49): getClosedEvents(), ArchitectureEvent, ArgoCDOperation, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout() (+41 more)

### Community 41 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 42 - "GitHubAppAuth"
Cohesion: 0.05
Nodes (8): AsyncGitHubClient, _find_pem_file(), GitHubAppAuth, _handle_rate_limit(), MultiInstallationManager, _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 43 - "DashboardWSAdapter"
Cohesion: 0.08
Nodes (7): DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _split_bindings(), _strip_expired_roles(), classify_onboarding(), get_cached_bindings()

### Community 44 - "dispatch.py"
Cohesion: 0.06
Nodes (19): _check_security(), _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), __getattr__() (+11 more)

### Community 45 - "slack.py"
Cohesion: 0.06
Nodes (23): build_access_denied_home_view(), build_home_tab_view(), build_onboarding_home_tab_view(), _context_line(), create_feedback_block(), extract_tables(), _replace(), _format_attachments_summary() (+15 more)

### Community 46 - "useMemory.ts"
Cohesion: 0.07
Nodes (50): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), ExtractedCorrection, ExtractedLesson (+42 more)

### Community 47 - "lifespan"
Cohesion: 0.04
Nodes (25): _patch_enum_fields(), set_incident_options(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_archive_pool(), get_flow_collector(), set_agents() (+17 more)

### Community 48 - "._process_with_llm"
Cohesion: 0.04
Nodes (9): _BatchContext, _clear_recall_pulses(), _ensure_recall_tool_if_needed(), _QuotaShedState, RepetitionCollapse, _retry_backoff_delay(), _wait_for_user_admissible(), _with_recall_cleanup() (+1 more)

### Community 49 - "archive_cold_tier.py"
Cohesion: 0.06
Nodes (13): _lookup_or_503(), bulk_read_scope(), NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), lookup_event() (+5 more)

### Community 50 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 51 - "ZsetKeysetCursor"
Cohesion: 0.06
Nodes (10): ArchiveAlertEvaluator, IntervalGate, MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), ZsetKeysetCursor, _missing() (+2 more)

### Community 52 - "routes/timekeeper.py"
Cohesion: 0.07
Nodes (19): UserContext, approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission() (+11 more)

### Community 53 - "repo_onboarding.py"
Cohesion: 0.10
Nodes (21): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), register_onboarding_handlers(), _handle_open() (+13 more)

### Community 54 - "Any"
Cohesion: 0.07
Nodes (23): _build_active_overlay(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _collect_turn_overlay_part(), _extract_accepted_domain(), _extract_accepted_phase() (+15 more)

### Community 56 - "handlers_integration.py"
Cohesion: 0.07
Nodes (24): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_notify_user_slack(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context() (+16 more)

### Community 57 - "CortexGraph.tsx"
Cohesion: 0.07
Nodes (28): CortexGraph(), SIGMA_SETTINGS, SIGMA_STYLE, DragAndEdgeHandler(), DragAndEdgeHandlerProps, GraphLoader(), writeNodePosition(), buildHullsFromGraph() (+20 more)

### Community 58 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 59 - "EscalationRepository"
Cohesion: 0.05
Nodes (5): ScheduledEvent, CortexRepository, EscalationRepository, ReportArchiveRepository, ScheduleRepository

### Community 60 - "agent_ws_handler.py"
Cohesion: 0.10
Nodes (14): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _heartbeat() (+6 more)

### Community 61 - "KnowledgeGraphStore"
Cohesion: 0.10
Nodes (8): _event_label_value(), K8sNonceSecretAdapter, _acquire(), _acquire_public_slot(), _close_pool(), KnowledgeGraphStore, _resolve_kg_connect_args(), _with_timeout()

### Community 62 - "slack_iam_actions.py"
Cohesion: 0.10
Nodes (23): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+15 more)

### Community 63 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 64 - ".start_event_loop"
Cohesion: 0.06
Nodes (5): get_infra_notify(), set_flow_collector(), _QueueEntry, StateWatcher, _Subscription

### Community 65 - "lifespan.py"
Cohesion: 0.08
Nodes (16): collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop(), init_iam_lifespan() (+8 more)

### Community 66 - "OpsStateContext.tsx"
Cohesion: 0.09
Nodes (35): ApprovalErrorKind, KargoStageStatus, Dashboard(), GridTile(), GridTileProps, TileType, InlineMarkdownViewer(), EmptyState() (+27 more)

### Community 67 - "ws-client.js"
Cohesion: 0.09
Nodes (32): abortPendingWake(), buildRegisterPayload(), clearIdleTimer(), crypto, {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument }, { executeCLIStreaming, prepareResultsDir, is429Error }, { filterSkillsByRole, filterSkillsByMode, swapActiveRules, restoreAllSkills } (+24 more)

### Community 68 - "reconcile.py"
Cohesion: 0.09
Nodes (18): handler(), main(), setup_subreaper(), _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown() (+10 more)

### Community 69 - "AgentRegistry"
Cohesion: 0.11
Nodes (5): AgentConnection, AgentRegistry, _build_prompt(), dispatch_to_agent(), send_cancel()

### Community 70 - "ConversationTurn"
Cohesion: 0.15
Nodes (27): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _emit_undelivered_tool_result(), handle_ask_release_ai(), handle_comment_jira_issue() (+19 more)

### Community 71 - "cortex/types.ts"
Cohesion: 0.12
Nodes (31): getEventPulses(), EventSource, TopologyEdge, TopologyNode, CortexInspectorRail(), CortexInspectorRailProps, TABS, CortexLiveFeed() (+23 more)

### Community 72 - "runTask"
Cohesion: 0.09
Nodes (36): is429Error(), { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync } (+28 more)

### Community 73 - "graphMerge.ts"
Cohesion: 0.09
Nodes (34): CognitiveTopologyResponse, AGENTS, DOMAINS, eventColor(), getStructuralEdges(), HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS (+26 more)

### Community 75 - "._poll_pr_feedback"
Cohesion: 0.06
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 76 - "jenkins_observer.py"
Cohesion: 0.08
Nodes (14): _annotation_replace(), _strip_pipeline_annotations(), _clamp_confidence(), _env_flag(), _parse_job_metadata(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text() (+6 more)

### Community 78 - "AgentClient"
Cohesion: 0.08
Nodes (4): Architect, AgentClient, Developer, SysAdmin

### Community 79 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 80 - "is_tenancy_enforced"
Cohesion: 0.10
Nodes (16): _cache_gen(), can_slack_user_mutate_event(), filter_slack_events_for_user(), resolve_slack_target_channel(), _BindingSnapshot, current_cache_gen(), _current_gen(), get_all_team_slack_channels() (+8 more)

### Community 82 - "archive_item.py"
Cohesion: 0.12
Nodes (11): canonical_digest(), stored_copy_matches(), ArchiveItemProcessor, ItemResult, _raw_exceeds_limit(), _accepts_param(), raw_sha1(), stale_copy_matches() (+3 more)

### Community 83 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.09
Nodes (4): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult

### Community 84 - "TokenMeter"
Cohesion: 0.08
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 85 - "_handle_wake_register"
Cohesion: 0.09
Nodes (6): _handle_wake_register(), consume_wake_task(), _dispatch_timeout_s(), TaskBridge, set_registry_and_bridge(), TaskTokenClaims

### Community 86 - "graphSync.ts"
Cohesion: 0.11
Nodes (26): DEFAULT_TYPE_BUDGET, KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron(), randomKnowledgeRingPosition() (+18 more)

### Community 87 - "TaskTokenRedisAdapter"
Cohesion: 0.13
Nodes (7): _decode(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 88 - "flow_collector.py"
Cohesion: 0.10
Nodes (7): _aggregate_wip_by_team(), default_redis_health(), FlowCollector, _norm_wip_team(), get_flow_metrics(), count_interactive_sessions(), fetch_active_events_meta()

### Community 89 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 91 - "reports.py"
Cohesion: 0.10
Nodes (11): extract_requested_scope(), get_report(), list_reports(), _report_filters(), _report_predicate(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports() (+3 more)

### Community 95 - "sanitize_untrusted_line"
Cohesion: 0.14
Nodes (17): _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block(), build_operational_briefing(), _build_related_block() (+9 more)

### Community 96 - "execute_approval_decision"
Cohesion: 0.11
Nodes (11): resolve_approval_identity(), _process_decision(), _PlanDecision, handle_approve(), handle_approve_sha(), execute_approval_decision(), ApprovalDecisionOutcome, DecisionRequest (+3 more)

### Community 99 - "orbitalPhysics.ts"
Cohesion: 0.15
Nodes (25): GraphLoaderProps, CortexView, MergedGraphData, WorkingSetRefs, PhysicsController(), PhysicsControllerProps, seedWorldFromGraph(), PulseEffectsOverlayProps (+17 more)

### Community 100 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 101 - "ArchiveDatabasePool"
Cohesion: 0.12
Nodes (4): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool

### Community 104 - "tool_router.py"
Cohesion: 0.09
Nodes (5): handle_classify_event(), handle_request_user_approval(), IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 105 - "jira_incident.py"
Cohesion: 0.12
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 106 - "ReflexSearcher"
Cohesion: 0.09
Nodes (3): _cancel_reflex_searcher(), ReflexSearcher, SentenceChunker

### Community 107 - "claude-guard.js"
Cohesion: 0.14
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 109 - "FailureLedger"
Cohesion: 0.13
Nodes (4): FailureLedger, is_oom(), is_transient(), LedgerReplayBuffer

### Community 110 - "PulseBatch"
Cohesion: 0.12
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 111 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 112 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 113 - "attachments.py"
Cohesion: 0.22
Nodes (13): _parse_ws_attachments(), TurnAttachment, _data_url(), is_credential_file(), _kind(), sanitize_attachment_filename(), sanitize_declared_mime(), _size() (+5 more)

### Community 116 - "archive_consumer.py"
Cohesion: 0.16
Nodes (4): claim_batch(), oom_tail(), ArchiveQueueConsumer, cold_tier_ready()

### Community 117 - "graph/types.ts"
Cohesion: 0.19
Nodes (14): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+6 more)

### Community 118 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 120 - "maintainers.py"
Cohesion: 0.17
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 121 - "._process_candidates"
Cohesion: 0.12
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 122 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 123 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (15): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+7 more)

### Community 124 - "slack_iam_blocks.py"
Cohesion: 0.24
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 126 - "HullLayerController.tsx"
Cohesion: 0.21
Nodes (14): computeCappedCommunityHulls(), drawNebulaHull(), HullLayerController(), HullLayerControllerProps, traceHullPath(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid() (+6 more)

### Community 127 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 128 - "._emit_executive_pulse"
Cohesion: 0.13
Nodes (5): _buffer_recall_pulses(), _drain_recall_pulses(), _init_tool_names(), _safe_bb_call(), _strip_tool_names()

### Community 132 - "NeuronInfoPanel.tsx"
Cohesion: 0.21
Nodes (11): asNumber(), asString(), asStringArray(), Badge(), colorForType(), describeNeuron(), FALLBACK_COLORS, Hdr() (+3 more)

### Community 135 - "AgentSessionStore"
Cohesion: 0.23
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 136 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 141 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 142 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 143 - "slack_stash.py"
Cohesion: 0.26
Nodes (6): _safe_stash(), claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt()

### Community 147 - "process-group.js"
Cohesion: 0.35
Nodes (10): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn() (+2 more)

### Community 148 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 151 - "prefix_builder.py"
Cohesion: 0.29
Nodes (5): build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json(), sha8_text()

### Community 152 - "tenant_tail.py"
Cohesion: 0.29
Nodes (6): can_cross_event_mutate(), _check_cross_event(), _clean_part(), _event_source(), format_tenant_overlay(), _same_private_owner()

### Community 153 - "d8_task_token.py"
Cohesion: 0.24
Nodes (5): _build_principal(), extract_task_token(), reset_task_token_missing_counts(), resolve_task_caller(), TaskTokenResolution

### Community 155 - "archive_outage.py"
Cohesion: 0.24
Nodes (4): is_archive_unavailable(), is_missing_schema(), is_saturated(), missing_schema_sqlstate()

### Community 160 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 169 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 173 - "followup_context.py"
Cohesion: 0.48
Nodes (3): _age_str(), build_followup_context(), build_followup_turns()

### Community 177 - "_compute_processed_up_to"
Cohesion: 0.33
Nodes (3): _compute_processed_up_to(), _is_participant_turn(), _is_steering_turn()

### Community 181 - "build_gate_context"
Cohesion: 0.33
Nodes (3): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len()

### Community 186 - "handle_recall_pruned_turns"
Cohesion: 0.50
Nodes (3): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int()

## Knowledge Gaps
- **90 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `brain.py`, `._validate_gitlab_ids`, `Brain`, `queue.py`, `dependencies.py`, `HeadhunterJira`, `main.py`, `blackboard.py`, `EventEvidence`, `EventDocument`, `logging`, `nightwatcher.py`, `EventRepository`, `dashboard_ws.py`, `time`, `tenant_http_helpers.py`, `asyncio`, `ArchiveReportWriter`, `BrainSkillLoader`, `state/__init__.py`, `DashboardWSAdapter`, `update_notebook_note`, `slack.py`, `lifespan`, `archive_cold_tier.py`, `ZsetKeysetCursor`, `routes/timekeeper.py`, `Any`, `rename_observation`, `._restage_pending_signal`, `._stage_pending_signal`, `KargoObserver`, `EscalationRepository`, `agent_ws_handler.py`, `._count_pending`, `delete_notebook_note`, `delete_observation`, `get_shift_detail`, `.cleanup_stale_services`, `ConversationTurn`, `LiveAPIAdapter`, `jenkins_observer.py`, `archive_item.py`, `flow_collector.py`, `reports.py`, `TopologyRepository`, `tool_router.py`?**
  _High betweenness centrality (0.133) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.009005806375162934 - nodes in this community are weakly interconnected._
- **Why does `Headhunter` connect `Headhunter` to `brain.py`, `GitHubPlatform`, `._github_poll_review_feedback`, `.extract_gitlab_state_key`, `._poll_pr_feedback`, `HeadhunterJira`, `GitLabPlatform`, `start_headhunter_task`, `.parse_mr_url`, `HeadhunterCircuitBreaker`, `.classify_severity`, `flow_collector.py`?**
  _High betweenness centrality (0.043) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `types.py` be split into smaller, more focused modules?**
  _Cohesion score 0.022578534031413612 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `._emit_executive_pulse`, `brain.py`, `PrincipalContext`, `AgentSessionStore`, `dependencies.py`, `main.py`, `blackboard.py`, `._extract_context_flags`, `EventEvidence`, `EventDocument`, `dashboard_ws.py`, `._resolve_llm_params`, `BrainSkillLoader`, `DashboardWSAdapter`, `dispatch.py`, `slack.py`, `lifespan`, `._process_with_llm`, `._escalation_blocked`, `ReconcileScheduler`, `Any`, `.start_event_loop`, `.append_and_broadcast`, `.broadcast`, `.set_headhunter_close_signal`, `ConversationTurn`, `._check_chat_staleness`, `._get_journal_cached`, `.last_processed_time`, `flow_collector.py`, `IdleTimeoutManager`, `ReflexSearcher`, `PulseBatch`, `JarvisPeerPort`, `maintainers.py`?**
  _High betweenness centrality (0.039) - this node is a cross-community bridge._