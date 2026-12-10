# Graph Report - Blackboard  (2026-12-10)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7186 nodes · 19245 edges · 194 communities (108 shown, 86 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1554 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `33b0a66c`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- queue.py
- typing
- BlackboardState
- auth.py
- PrincipalContext
- Brain
- WorkspaceInspector.tsx
- GitHubPlatform
- client.ts
- brain.py
- main.py
- App.tsx
- IAMRepositoryPort
- GitLabPlatform
- src/models.py
- Archivist
- iam.ts
- OpsStateContext.tsx
- nightwatcher_tools.py
- useCortexData.ts
- ConversationTurn
- api/types.ts
- Headhunter
- EventRepository
- infer_tenant_stamp
- ref_react
- tool_gates.py
- BrainSkillLoader
- credentials.js
- gemini_client.py
- headhunter.py
- EventSidebar.tsx
- jenkins_observer.py
- ReconcileScheduler
- jenkins-mcp.js
- ._process_with_llm
- sanitize_untrusted_line
- Aligner
- agents/__init__.py
- .get_graph_data
- handlers_integration.py
- KargoObserver
- _BrainToolContext
- cli-executor.js
- is_tenancy_enforced
- _run
- KnowledgeGraphStore
- get_quota_registry
- llm/__init__.py
- slack.py
- types.py
- storage-recycler.js
- CortexGraph.tsx
- formatter.py
- ArchitectureGraph.tsx
- SlackChannel
- context_parts.py
- KubernetesSpawnHealthAdapter
- headhunter_github.py
- slack_iam_blocks.py
- ws-client.js
- HeadhunterJira
- os
- dispatch.py
- EphemeralProvisioner
- AgentRegistry
- ObservationRepository
- useTimeKeeper.ts
- github_app.py
- handlers_lookup.py
- OperationTimeline.tsx
- reconcile.py
- ClaudeAdapter
- lifespan.py
- server.js
- StateWatcher
- redact_pii
- QuotaTracker
- ArchitectureEvent
- SlackAccessGate
- ArgoCDObserver
- llm_error_classifier.py
- re
- LiveAPIAdapter
- slack_approvals.py
- TopologyRepository
- JenkinsAdapter
- PulseBatch
- vcs_approval.py
- jira_incident.py
- _filter_journal_entries_for_caller
- GitHubAppAuth
- handlers_dispatch.py
- ._handle_tool_call
- ReflexSearcher
- JenkinsObserver
- claude-guard.js
- jenkins.py
- utils/__init__.py
- ._authorize_plan_decision
- build_onboarding_cta_blocks
- cli-setup.js
- catalog-skills.js
- HeadhunterCircuitBreaker
- ShiftsPage.tsx
- RedisAuthzCache
- .list_observations
- OIDCKeyAdapter
- json
- pathlib
- rename_observation
- shifts.py
- handlers_planning.py
- ._process_candidates
- ._register_handlers
- ScheduleRepository
- MultiInstallationManager
- slack_stash.py
- generate_map.py
- ._poll_and_stage
- ._extract_context_flags
- evaluate_gates
- ScheduleCreateRequest
- IdleTimeoutManager
- resolve_live_head_sha
- ._process_message
- adf_to_markdown
- has_unevaluated_close_blocker
- usage-tracker.js
- ._connect
- decay_cutoff_index
- oidc_prewarm.py
- generate_event_title
- ._post_agent_recall
- ._triage_and_build_evidence
- .has_reeval_signal
- _get_canonical_or_alias
- ._create_system_review_event
- get_kg_store
- TimeKeeperObserver
- list_failed_stages
- ._cleanup_stale_events
- ._detect_repetition_collapse
- update_notebook_note
- HeadhunterItemActionRequest
- state.js
- io
- _compute_processed_up_to
- _env_flag
- refine_instructions
- _WSFrameFilter
- get_intermediate_tools
- findDuplicateJsonKeys.ts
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
1. `BlackboardState` - 350 edges
2. `Brain` - 173 edges
3. `ConversationTurn` - 157 edges
4. `PrincipalContext` - 147 edges
5. `EventDocument` - 110 edges
6. `ToolContext` - 103 edges
7. `GitHubPlatform` - 102 edges
8. `GateContext` - 100 edges
9. `EventRepository` - 98 edges
10. `Headhunter` - 89 edges

## Surprising Connections (you probably didn't know these)
- `ReportRequest` --uses--> `BlackboardState`  [INFERRED]
  src/routes/observations_mgmt.py → src/state/blackboard.py
- `MemoryOnboardingMixin` --uses--> `MemoryIAMStore`  [INFERRED]
  src/iam/memory_onboarding_repo.py → src/iam/memory_store.py
- `MemoryIAMStore` --uses--> `AssistanceRequestRecord`  [INFERRED]
  src/iam/memory_store.py → src/iam/records.py
- `MemoryIAMStore` --uses--> `JoinRequestRecord`  [INFERRED]
  src/iam/memory_store.py → src/iam/records.py
- `MemoryTeamsMixin` --uses--> `IAMError`  [INFERRED]
  src/iam/memory_teams_repo.py → src/iam/models.py

## Import Cycles
- None detected.

## Communities (194 total, 86 thin omitted)

### Community 0 - "queue.py"
Cohesion: 0.02
Nodes (134): get_token_meter(), require_authenticated_if_enabled(), get_archivist(), get_blackboard(), get_pulse_tracker(), extract_requested_scope(), _is_external_d8_request(), require_tenant_read() (+126 more)

### Community 1 - "typing"
Cohesion: 0.03
Nodes (74): parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email() (+66 more)

### Community 3 - "auth.py"
Cohesion: 0.03
Nodes (63): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _split_bindings(), _strip_expired_roles(), extract_event_id_from_frame(), WSClientSession (+55 more)

### Community 4 - "PrincipalContext"
Cohesion: 0.03
Nodes (67): resolve_principal(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), invalidate_binding_cache(), IAMError (+59 more)

### Community 5 - "Brain"
Cohesion: 0.02
Nodes (9): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _sanitize_error_text(), get_registry_and_bridge() (+1 more)

### Community 6 - "WorkspaceInspector.tsx"
Cohesion: 0.03
Nodes (105): CiContext, ConversationTurn, EventEvidence, ReportFull, ReportMeta, TokenUsageDict, AgentStreamCard(), AgentStreamCardProps (+97 more)

### Community 7 - "GitHubPlatform"
Cohesion: 0.02
Nodes (7): _get_static_maintainer_emails(), GitHubPlatform, _add_fail(), _poll_one(), _one(), _poll_one(), BoolOutcome

### Community 8 - "client.ts"
Cohesion: 0.03
Nodes (112): ApiError, applyLessons(), approveEvent(), bulkDeleteObservations(), correctMemory(), createChatEvent(), createKnowledge(), createLesson() (+104 more)

### Community 9 - "brain.py"
Cohesion: 0.03
Nodes (41): _batch_is_terminal_for_flush(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _close_unanswered_fc() (+33 more)

### Community 10 - "main.py"
Cohesion: 0.03
Nodes (35): agent_websocket_handler(), _heartbeat(), Architect, set_incident_options(), TaskBridge, set_oidc_adapter(), get_aligner(), get_architect() (+27 more)

### Community 11 - "App.tsx"
Cohesion: 0.03
Nodes (89): dismissProposals(), EnhancementProposal, getConfig(), getHandoffReports(), getProposals(), getWSAuthFailureCallback(), HandoffReport, Incident (+81 more)

### Community 12 - "IAMRepositoryPort"
Cohesion: 0.03
Nodes (20): MemoryOnboardingMixin, IAMForbiddenError, DecisionOutcome, OnboardingInput, OnboardingResult, PreferencesInput, submit_user_onboarding(), update_user_preferences() (+12 more)

### Community 13 - "GitLabPlatform"
Cohesion: 0.04
Nodes (7): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 14 - "src/models.py"
Cohesion: 0.04
Nodes (37): AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ChatRequest, ChatResponse, CIAnalysis, EventEvidence (+29 more)

### Community 15 - "Archivist"
Cohesion: 0.04
Nodes (4): Archivist, _decode_cursor(), _encode_cursor(), VectorStore

### Community 16 - "iam.ts"
Cohesion: 0.08
Nodes (84): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+76 more)

### Community 17 - "OpsStateContext.tsx"
Cohesion: 0.05
Nodes (77): getAgents(), getGraphData(), getIncidents(), getJiraMissions(), getKargoStages(), notifyOnboardingRequired(), postJiraAction(), ReportSearchParams (+69 more)

### Community 18 - "nightwatcher_tools.py"
Cohesion: 0.04
Nodes (35): _sanitize_lesson_text(), create_adapter(), record_token_usage(), PulseContext, ShiftIncident, ShiftInvestigation, ShiftReport, _append_user_turn() (+27 more)

### Community 19 - "useCortexData.ts"
Cohesion: 0.05
Nodes (80): getCognitiveGraph(), getCortexActivity(), getEventPulses(), getKGServiceDetail(), getKGServices(), getRecentPulses(), ActiveEvent, EventSource (+72 more)

### Community 20 - "ConversationTurn"
Cohesion: 0.07
Nodes (37): emit_tool_result(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent() (+29 more)

### Community 21 - "api/types.ts"
Cohesion: 0.03
Nodes (78): getFlowHistory(), getLlmTelemetry(), AdminSource, Agent, AlignerPendingItem, AppNode, ApprovalEffect, ApprovalResolution (+70 more)

### Community 22 - "Headhunter"
Cohesion: 0.04
Nodes (12): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+4 more)

### Community 24 - "infer_tenant_stamp"
Cohesion: 0.05
Nodes (34): BoundedEventStampCache, _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), can_slack_user_mutate_event(), filter_slack_events_for_user(), resolve_slack_intake_stamp(), resolve_slack_target_channel() (+26 more)

### Community 25 - "ref_react"
Cohesion: 0.05
Nodes (65): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), getReport(), getReports(), submitApprovalDecision(), submitFeedback() (+57 more)

### Community 26 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 27 - "BrainSkillLoader"
Cohesion: 0.03
Nodes (6): BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort, BrainLifecyclePort, BroadcastPort, JarvisPeerPort

### Community 28 - "credentials.js"
Cohesion: 0.06
Nodes (71): is429Error(), registerMCPsAndHooks(), removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), swapActiveRules(), writeAgyMcpServer(), writeClaudeMcpServer() (+63 more)

### Community 29 - "gemini_client.py"
Cohesion: 0.05
Nodes (25): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+17 more)

### Community 30 - "headhunter.py"
Cohesion: 0.04
Nodes (7): HeadhunterOperationError, PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot, VcsWorkItem, VcsPlatformPort, _validate_plan_yaml()

### Community 31 - "EventSidebar.tsx"
Cohesion: 0.06
Nodes (68): getAlignerPending(), getClosedEvents(), getHeadhunterPending(), getHeadhunterStatus(), getJenkinsPending(), headhunterItemAction(), HeadhunterItemActionPayload, HeadhunterTodo (+60 more)

### Community 32 - "jenkins_observer.py"
Cohesion: 0.04
Nodes (19): _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail(), _strip_newlines(), _validate_analysis() (+11 more)

### Community 33 - "ReconcileScheduler"
Cohesion: 0.04
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 34 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 35 - "._process_with_llm"
Cohesion: 0.04
Nodes (9): _BatchContext, _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json() (+1 more)

### Community 36 - "sanitize_untrusted_line"
Cohesion: 0.07
Nodes (23): turn_to_parts(), _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block() (+15 more)

### Community 38 - "agents/__init__.py"
Cohesion: 0.06
Nodes (7): AgentClient, Developer, _check_security(), safe_execution(), wrapper(), SecurityError, SysAdmin

### Community 39 - ".get_graph_data"
Cohesion: 0.05
Nodes (6): _defer_timeline_fields(), get_graph_data(), get_service_details(), get_topology(), list_services(), calculate_health_from_argocd()

### Community 40 - "handlers_integration.py"
Cohesion: 0.07
Nodes (25): _get_jira_reporter(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue(), handle_refresh_github_context(), _emit(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+17 more)

### Community 41 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 43 - "cli-executor.js"
Cohesion: 0.08
Nodes (41): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog(), createLineUsageEmitter() (+33 more)

### Community 44 - "is_tenancy_enforced"
Cohesion: 0.09
Nodes (10): spawn_event_namer_task(), get_user_from_slack(), handle_app_home_opened(), on_dm_message(), _refresh_home(), resolve_slack_principal(), _degraded(), get_all_team_slack_channels() (+2 more)

### Community 45 - "_run"
Cohesion: 0.09
Nodes (6): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 46 - "KnowledgeGraphStore"
Cohesion: 0.09
Nodes (9): _format_graph_context(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire(), KnowledgeGraphStore, _sanitize() (+1 more)

### Community 47 - "get_quota_registry"
Cohesion: 0.09
Nodes (20): Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, handle_google_web_search(), get_quota_registry(), acquire_raw_genai() (+12 more)

### Community 48 - "llm/__init__.py"
Cohesion: 0.06
Nodes (7): get_quota_tracker(), reset_quota_registry(), BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 49 - "slack.py"
Cohesion: 0.10
Nodes (16): register_iam_action_handlers(), _handle_action(), register_onboarding_handlers(), _handle_open(), _handle_view(), _resolve_and_submit(), derive_slack_hmac_key(), sign_card_token() (+8 more)

### Community 50 - "types.py"
Cohesion: 0.07
Nodes (17): _parse_priority_aging_sec(), Reservation, _stale_reservation_ttl_s(), derive_llm_priority(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), LLMPort (+9 more)

### Community 51 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 52 - "CortexGraph.tsx"
Cohesion: 0.08
Nodes (34): AGENTS, DOMAINS, eventColor(), getExecutiveNeurons(), getStructuralEdges(), HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS (+26 more)

### Community 53 - "formatter.py"
Cohesion: 0.07
Nodes (18): build_access_denied_home_view(), build_home_tab_view(), _context_line(), create_feedback_block(), _replace(), format_event_summary(), format_plan_block(), format_task_card() (+10 more)

### Community 54 - "ArchitectureGraph.tsx"
Cohesion: 0.07
Nodes (30): HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout(), ArchitectureGraphInner(), buildGraph() (+22 more)

### Community 55 - "SlackChannel"
Cohesion: 0.08
Nodes (4): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel

### Community 56 - "context_parts.py"
Cohesion: 0.09
Nodes (17): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), extract_model_parts() (+9 more)

### Community 57 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.08
Nodes (4): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnPollResult, SpawnStatus

### Community 58 - "headhunter_github.py"
Cohesion: 0.08
Nodes (10): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+2 more)

### Community 59 - "slack_iam_blocks.py"
Cohesion: 0.12
Nodes (9): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note() (+1 more)

### Community 60 - "ws-client.js"
Cohesion: 0.09
Nodes (29): buildRegisterPayload(), clearIdleTimer(), {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument }, { executeCLIStreaming, prepareResultsDir, is429Error }, { filterSkillsByRole, filterSkillsByMode, swapActiveRules, restoreAllSkills }, fs, handleCancel() (+21 more)

### Community 62 - "os"
Cohesion: 0.09
Nodes (11): _incident_candidates(), list_incidents(), approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions() (+3 more)

### Community 63 - "dispatch.py"
Cohesion: 0.11
Nodes (16): _build_prompt(), _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled() (+8 more)

### Community 64 - "EphemeralProvisioner"
Cohesion: 0.07
Nodes (4): DispatchMetrics, EphemeralProvisioner, SpawnFailed, SpawnHealthPort

### Community 65 - "AgentRegistry"
Cohesion: 0.09
Nodes (6): AgentConnection, AgentRegistry, consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent(), send_cancel()

### Community 67 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 68 - "github_app.py"
Cohesion: 0.11
Nodes (7): AsyncGitHubClient, _handle_rate_limit(), is_shared_installation_manager(), _paginate_github_get(), parse_github_next_link(), reset_installation_manager(), _safe_parse_int()

### Community 69 - "handlers_lookup.py"
Cohesion: 0.08
Nodes (10): _safe_int(), _format_bounded_journal(), handle_consult_deep_memory(), handle_lookup_journal(), _safe_seconds(), IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort (+2 more)

### Community 70 - "OperationTimeline.tsx"
Cohesion: 0.11
Nodes (26): getEvents(), ArchitectureEvent, ArgoCDOperation, ActivityStream(), ArchitectureGraph(), EVENT_LABELS, EventItem(), EventItemProps (+18 more)

### Community 71 - "reconcile.py"
Cohesion: 0.12
Nodes (11): sanitize_redis_port(), generate_phase_tool_map(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers() (+3 more)

### Community 73 - "lifespan.py"
Cohesion: 0.10
Nodes (12): collect_extra_lookup_groups(), on_iam_healthy(), _health_supervisor_loop(), init_iam_lifespan(), shutdown_iam_lifespan(), _stop_step(), JITIdentityReconciler, _lower_set() (+4 more)

### Community 74 - "server.js"
Cohesion: 0.08
Nodes (21): hasRegistryCredentials(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), fetchEventDocument(), fs (+13 more)

### Community 75 - "StateWatcher"
Cohesion: 0.09
Nodes (3): _QueueEntry, StateWatcher, _Subscription

### Community 76 - "redact_pii"
Cohesion: 0.09
Nodes (6): redact_error_text(), on_headhunter_done(), start_headhunter_task(), _redact_hh_error(), _redact_pem_private_keys(), redact_pii()

### Community 77 - "QuotaTracker"
Cohesion: 0.09
Nodes (5): _parse_ceiling_ratio(), QuotaPoolRegistry, QuotaExhaustedError, QuotaTracker, RequestExceedsBurstError

### Community 78 - "ArchitectureEvent"
Cohesion: 0.08
Nodes (4): ArchitectureEvent, list_events(), CortexRepository, MetricsRepository

### Community 81 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 82 - "re"
Cohesion: 0.12
Nodes (11): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), can_cross_event_mutate(), _check_cross_event(), _clean_part(), _event_source() (+3 more)

### Community 84 - "slack_approvals.py"
Cohesion: 0.18
Nodes (14): build_writein_modal(), _derive_writein_hmac_key(), sign_writein_metadata(), verify_writein_metadata(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields() (+6 more)

### Community 87 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 88 - "vcs_approval.py"
Cohesion: 0.12
Nodes (9): get_installation_manager(), get_gitlab_auth(), normalize_gitlab_host(), resolve_ca_bundle(), _usable_ca_file(), ApprovalDriftResult, _resolve_github_head(), _resolve_gitlab_head() (+1 more)

### Community 89 - "jira_incident.py"
Cohesion: 0.12
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 91 - "GitHubAppAuth"
Cohesion: 0.12
Nodes (3): _find_pem_file(), get_github_auth(), GitHubAppAuth

### Community 92 - "handlers_dispatch.py"
Cohesion: 0.11
Nodes (8): _consecutive_tpm_defers(), get_registry_and_bridge(), _max_tpm_reserve_defers(), _resolve_escalation_scope(), _sticky_work_style(), _esc(), _esc_join(), event_to_markdown()

### Community 96 - "claude-guard.js"
Cohesion: 0.15
Nodes (15): classifyInChild(), claudeMergeGuard(), { execFile, spawn }, gitHead(), GUARD_SCRIPT, { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard, path (+7 more)

### Community 97 - "jenkins.py"
Cohesion: 0.12
Nodes (6): _annotation_replace(), BuildDetails, JenkinsPlatformPort, JobRunState, _strip_pipeline_annotations(), ViewScanResult

### Community 98 - "utils/__init__.py"
Cohesion: 0.16
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 99 - "._authorize_plan_decision"
Cohesion: 0.16
Nodes (9): build_approval_blocks(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), _process_decision(), _PlanDecision, handle_approve(), handle_approve_sha() (+1 more)

### Community 100 - "build_onboarding_cta_blocks"
Cohesion: 0.16
Nodes (7): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt()

### Community 101 - "cli-setup.js"
Cohesion: 0.13
Nodes (17): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+9 more)

### Community 102 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 104 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (16): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+8 more)

### Community 108 - "json"
Cohesion: 0.28
Nodes (7): _parse_job_metadata(), _needs_idp_upgrade(), deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal()

### Community 110 - "rename_observation"
Cohesion: 0.13
Nodes (5): bulk_delete_observations(), BulkDeleteRequest, delete_observation(), rename_observation(), RenameRequest

### Community 111 - "shifts.py"
Cohesion: 0.15
Nodes (3): get_current_shift(), get_shift_detail(), list_shifts()

### Community 113 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 114 - "._process_candidates"
Cohesion: 0.15
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 115 - "._register_handlers"
Cohesion: 0.21
Nodes (5): admit_slack_user(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event()

### Community 118 - "slack_stash.py"
Cohesion: 0.23
Nodes (5): _safe_stash(), claim_stash(), _decode(), mark_stash_done(), stash_pending_prompt()

### Community 119 - "generate_map.py"
Cohesion: 0.19
Nodes (5): _enumerate_gates(), _GateInfo, _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 121 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 122 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 125 - "resolve_live_head_sha"
Cohesion: 0.24
Nodes (6): _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha(), is_stale_verification_gitlab_mirror(), _is_vcs_backed_event(), resolve_live_head_sha()

### Community 129 - "adf_to_markdown"
Cohesion: 0.32
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 130 - "has_unevaluated_close_blocker"
Cohesion: 0.20
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 131 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 133 - "decay_cutoff_index"
Cohesion: 0.20
Nodes (4): conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 135 - "generate_event_title"
Cohesion: 0.22
Nodes (3): generate_event_title(), get_adapter(), _get_semaphore()

### Community 148 - "get_kg_store"
Cohesion: 0.32
Nodes (4): get_kg_store(), get_service_detail(), get_stats(), list_services()

### Community 150 - "list_failed_stages"
Cohesion: 0.25
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 158 - "state.js"
Cohesion: 0.33
Nodes (4): { AGENT_ROLE }, _blackboardTurns, _inboundMessages, _teammateMessages

### Community 161 - "_compute_processed_up_to"
Cohesion: 0.33
Nodes (3): _compute_processed_up_to(), _is_participant_turn(), _is_steering_turn()

## Knowledge Gaps
- **86 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `queue.py`, `auth.py`, `Brain`, `generate_event_title`, `brain.py`, `main.py`, `src/models.py`, `nightwatcher_tools.py`, `ConversationTurn`, `EventRepository`, `infer_tenant_stamp`, `._update_event_vcs_context`, `BrainSkillLoader`, `update_notebook_note`, `headhunter.py`, `jenkins_observer.py`, `sanitize_untrusted_line`, `._restage_pending_signal`, `.get_graph_data`, `._stage_pending_signal`, `KargoObserver`, `._count_pending`, `get_quota_registry`, `slack.py`, `headhunter_github.py`, `HeadhunterJira`, `os`, `handlers_lookup.py`, `ArchitectureEvent`, `LiveAPIAdapter`, `TopologyRepository`, `PulseBatch`, `_filter_journal_entries_for_caller`, `.list_observations`, `rename_observation`, `shifts.py`, `._validate_gitlab_ids`, `ScheduleRepository`?**
  _High betweenness centrality (0.139) - this node is a cross-community bridge._
- **Are the 94 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 94 INFERRED edges - model-reasoned connections that need verification._
- **Should `queue.py` be split into smaller, more focused modules?**
  _Cohesion score 0.015697894338671036 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `auth.py`, `PrincipalContext`, `._resolve_llm_params`, `brain.py`, `._post_agent_recall`, `main.py`, `.get_system_stability_snapshot`, `IAMRepositoryPort`, `src/models.py`, `ConversationTurn`, `._cleanup_stale_events`, `._detect_repetition_collapse`, `infer_tenant_stamp`, `BrainSkillLoader`, `jenkins_observer.py`, `ReconcileScheduler`, `._process_with_llm`, `sanitize_untrusted_line`, `agents/__init__.py`, `._enrich_graph_from_agent`, `.count_global_wip`, `slack.py`, `StateWatcher`, `PulseBatch`, `_filter_journal_entries_for_caller`, `ReflexSearcher`, `._extract_context_flags`, `IdleTimeoutManager`?**
  _High betweenness centrality (0.063) - this node is a cross-community bridge._
- **Are the 23 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `ReflexSearcher`) actually correct?**
  _`Brain` has 23 INFERRED edges - model-reasoned connections that need verification._
- **Should `typing` be split into smaller, more focused modules?**
  _Cohesion score 0.028208796449139796 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `queue.py`, `BlackboardState`, `auth.py`, `Brain`, `GitHubPlatform`, `brain.py`, `GitLabPlatform`, `src/models.py`, `EventRepository`, `._cleanup_stale_events`, `infer_tenant_stamp`, `BrainSkillLoader`, `_compute_processed_up_to`, `._process_with_llm`, `sanitize_untrusted_line`, `Aligner`, `handlers_integration.py`, `is_tenancy_enforced`, `get_quota_registry`, `slack.py`, `formatter.py`, `SlackChannel`, `context_parts.py`, `headhunter_github.py`, `handlers_lookup.py`, `re`, `LiveAPIAdapter`, `slack_approvals.py`, `handlers_dispatch.py`, `._handle_tool_call`, `._authorize_plan_decision`, `handlers_planning.py`?**
  _High betweenness centrality (0.052) - this node is a cross-community bridge._