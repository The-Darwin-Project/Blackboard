# Graph Report - Blackboard  (2026-12-20)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8055 nodes · 21863 edges · 246 communities (128 shown, 118 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1750 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c2207910`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- typing
- queue.py
- BlackboardState
- PrincipalContext
- is_tenancy_enforced
- tenant_http_helpers.py
- Archivist
- archive_models.py
- EventEvidence
- client.ts
- ConversationTurn
- IAMDatabasePool
- TurnBubble.tsx
- auth.py
- GitLabPlatform
- Headhunter
- EventRepository
- src/models.py
- credentials.js
- Brain
- .start_event_loop
- ._run_agent_task
- IAMRepositoryPort
- iam.ts
- api/types.ts
- WorkspaceInspector.tsx
- ref_react
- App.tsx
- tool_gates.py
- useWorkspaceScope
- EventSidebar.tsx
- formatter.py
- dependencies.py
- IAMNotFoundError
- main.py
- context_parts.py
- topology.py
- UserRecord
- Any
- ws-client.js
- jenkins-mcp.js
- cli-executor.js
- brain.py
- prompt_sanitize.py
- GeminiAdapter
- FailureLedger
- ._process_with_llm
- BrainSkillLoader
- ArchitectureGraph.tsx
- DashboardWSAdapter
- VcsPlatformPort
- EventDocument
- types.py
- _BrainToolContext
- ClaudeAdapter
- handlers_integration.py
- KnowledgeGraphStore
- normalize_email
- routes/timekeeper.py
- useOpsControl
- lifespan
- observations_reporter.py
- Aligner
- storage-recycler.js
- get_quota_registry
- GitHubPlatform
- SlackChannel
- cortex/types.ts
- sanitize_untrusted_line
- BoolOutcome
- CortexPage.tsx
- build
- TaskTokenPort
- vcs_approval.py
- graphMerge.ts
- TokenMeter
- AgentRegistry
- _run
- useTimeKeeper.ts
- cache.py
- inspect
- ArchiveDatabasePool
- TaskTokenRedisAdapter
- fileAttachments.ts
- CortexGraph.tsx
- ZsetKeysetCursor
- graphSync.ts
- IdleTimeoutManager
- SlackAccessGate
- KubernetesSpawnHealthAdapter
- EphemeralProvisioner
- JenkinsObserver
- KargoObserver
- llm_error_classifier.py
- cli-setup.js
- resolve_slack_principal
- JenkinsAdapter
- jira.py
- TopologyRepository
- ArgoCDObserver
- reconcile.py
- JarvisPeerPort
- start_headhunter_task
- build_onboarding_cta_blocks
- GitHubAppAuth
- generate_observations_report
- LiveAPIAdapter
- ReflexSearcher
- nightwatcher_tools.py
- NeuronInfoPanel.tsx
- HeadhunterCircuitBreaker
- state/__init__.py
- NightwatcherObserver
- observers/kargo.py
- claude-guard.js
- state.js
- ._handle_tool_call
- ._poll_pr_feedback
- ._poll_issues
- QuotaTracker
- SlackIamNotifier
- topology_assembler.py
- Any
- catalog-skills.js
- utils/__init__.py
- ._feedback_reject_reason
- ._publish_home_tab
- schema.py
- ObservationRepository
- .fetch_context
- slack_iam_blocks.py
- ShiftsPage.tsx
- JiraIncidentAdapter
- RegNonceSecretPort
- OIDCKeyAdapter
- .poll_review_feedback_all_installations
- ._register_handlers
- nightwatcher.py
- ._run_report_cart
- ArchiveAlertEvaluator
- math
- JenkinsPlatformPort
- ._cleanup_stale_events
- ScheduleCreateRequest
- EscalationRepository
- AsyncGitHubClient
- GraphLoader.tsx
- ._connect
- ._get_graph_recall
- HeadhunterJira
- IncidentAdapterPort
- ScheduleRepository
- .search_reports
- RedisClient
- MultiInstallationManager
- FilterRule
- ._extract_context_flags
- handlers_planning.py
- evaluate_gates
- generate_map.py
- ._process_message
- PulseTracker
- usage-tracker.js
- build_gate_context
- archivist_worker_external
- FlowCollector
- src/ports.py
- GitLabTokenAuth
- adf_to_markdown
- routes/kargo.py
- MemoryRelief
- K8sNonceSecretAdapter
- .has_reeval_signal
- _get_canonical_or_alias
- ArchiveTenantFilter
- archive_tenant_filter.py
- EventArchiveRepository
- _handle_rate_limit
- ._create_system_review_event
- subreaper.py
- ._detect_repetition_collapse
- ._run_analysis_loop
- update_notebook_note
- llm_stats
- PgReportArchiveRepository
- CortexRepository
- Protocol
- io
- dex_proxy
- _patch_enum_fields
- is_stabilization_wake
- format_event_summary
- delete_notebook_note
- get_intermediate_tools
- _extract_app_source
- diagnose_rejection
- GateDefinition
- _pred_dispatch_defer
- _pred_hard_strip_defer
- _pred_idle_agent_wait
- _pred_jarvis_wait
- _pred_obs_plateau
- _pred_silent_park
- _pred_unevaluated_close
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
- `GitHubPlatform` --uses--> `PlatformBreakerStatus`  [INFERRED]
  src/agents/headhunter_github.py → src/agents/headhunter_models.py
- `GitLabPlatform` --uses--> `PlatformBreakerStatus`  [INFERRED]
  src/agents/headhunter_gitlab.py → src/agents/headhunter_models.py
- `Headhunter` --uses--> `PlatformBreakerStatus`  [INFERRED]
  src/agents/headhunter.py → src/agents/headhunter_models.py
- `GitHubPlatform` --uses--> `PlatformQueueItem`  [INFERRED]
  src/agents/headhunter_github.py → src/agents/headhunter_models.py
- `GitLabPlatform` --uses--> `PlatformQueueItem`  [INFERRED]
  src/agents/headhunter_gitlab.py → src/agents/headhunter_models.py

## Import Cycles
- None detected.

## Communities (246 total, 118 thin omitted)

### Community 0 - "typing"
Cohesion: 0.03
Nodes (27): _event_label_value(), _secret_name(), loads_dict(), _get_reg_lock(), _get_static_maintainer_emails(), PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot (+19 more)

### Community 1 - "queue.py"
Cohesion: 0.02
Nodes (92): resolve_lesson_source_team_id(), get_token_meter(), resolve_approval_identity(), get_archivist(), get_brain(), task_token_allows_private_event(), _acquire_hh_poll_lock(), _aligner_candidates() (+84 more)

### Community 3 - "PrincipalContext"
Cohesion: 0.04
Nodes (64): resolve_principal(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), invalidate_binding_cache(), IAMError (+56 more)

### Community 4 - "is_tenancy_enforced"
Cohesion: 0.03
Nodes (54): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), _filter_journal_entries_for_caller(), can_append_message(), prompt_display_name() (+46 more)

### Community 5 - "tenant_http_helpers.py"
Cohesion: 0.03
Nodes (58): require_authenticated_if_enabled(), get_blackboard(), get_kg_store(), get_pulse_tracker(), get_report_client(), extract_requested_scope(), scrub_kg_graph_for_tenant(), dismiss_proposals() (+50 more)

### Community 6 - "Archivist"
Cohesion: 0.03
Nodes (9): Archivist, _sanitize_lesson_text(), Pulse, PulseBatch, PulsePort, PulseObserver, _decode_cursor(), _encode_cursor() (+1 more)

### Community 7 - "archive_models.py"
Cohesion: 0.04
Nodes (33): cold_lookup(), _found(), is_valid_event_id(), journal_event_ids(), lookup_event(), prefetch_journal_stamps(), _uses_tri_state(), canonical_digest() (+25 more)

### Community 8 - "EventEvidence"
Cohesion: 0.03
Nodes (36): _annotation_replace(), _strip_pipeline_annotations(), generate_event_title(), get_adapter(), _get_semaphore(), spawn_event_namer_task(), _clamp_confidence(), _env_flag() (+28 more)

### Community 9 - "client.ts"
Cohesion: 0.04
Nodes (94): ApiError, applyLessons(), approveEvent(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson() (+86 more)

### Community 10 - "ConversationTurn"
Cohesion: 0.05
Nodes (47): emit_tool_result(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge() (+39 more)

### Community 11 - "IAMDatabasePool"
Cohesion: 0.05
Nodes (42): AdminGuardrailError, DuplicatePendingRequestError, IAMDatabasePool, _init_conn(), validate_membership_change(), append_audit_log(), count_pending_inbox(), list_audit_log() (+34 more)

### Community 12 - "TurnBubble.tsx"
Cohesion: 0.05
Nodes (75): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), getReport(), getReports(), submitFeedback(), MessageStatus (+67 more)

### Community 13 - "auth.py"
Cohesion: 0.05
Nodes (44): can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_auth_enabled() (+36 more)

### Community 14 - "GitLabPlatform"
Cohesion: 0.05
Nodes (6): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 15 - "Headhunter"
Cohesion: 0.04
Nodes (14): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+6 more)

### Community 16 - "EventRepository"
Cohesion: 0.02
Nodes (3): ApprovalCommitResult, ConversationMessage, EventRepository

### Community 17 - "src/models.py"
Cohesion: 0.04
Nodes (37): _batch_is_terminal_for_flush(), _is_close_phase_fc(), handle_request_user_approval(), can_transition_to_close(), has_unevaluated_close_blocker(), ApprovalOption, ApprovalResolution, ChatRequest (+29 more)

### Community 18 - "credentials.js"
Cohesion: 0.05
Nodes (78): removeAgyMcpServer(), removeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner() (+70 more)

### Community 20 - ".start_event_loop"
Cohesion: 0.03
Nodes (9): FairQueue, ReconcileScheduler, Trigger, _QueueEntry, StateWatcher, _Subscription, QueueTrigger, ResyncTrigger (+1 more)

### Community 21 - "._run_agent_task"
Cohesion: 0.05
Nodes (13): on_huddle(), on_progress(), on_huddle(), on_progress(), _compute_processed_up_to(), _is_automated_nudge(), _is_external_input_turn(), _is_participant_turn() (+5 more)

### Community 22 - "IAMRepositoryPort"
Cohesion: 0.04
Nodes (12): MemoryOnboardingMixin, DecisionOutcome, AuthzCachePort, GroupProviderPort, IAMRepositoryPort, IamNotifierPort, AssistanceRequestRecord, JoinRequestRecord (+4 more)

### Community 23 - "iam.ts"
Cohesion: 0.10
Nodes (71): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+63 more)

### Community 24 - "api/types.ts"
Cohesion: 0.04
Nodes (73): getFlowHistory(), getLlmTelemetry(), submitOnboarding(), AdminSource, Agent, AppNode, ApprovalEffect, ApprovalResolution (+65 more)

### Community 25 - "WorkspaceInspector.tsx"
Cohesion: 0.05
Nodes (64): Incident, CiContext, ConversationTurn, EventEvidence, TokenUsageDict, ChatInput(), CiContextCard(), CiContextCardProps (+56 more)

### Community 26 - "ref_react"
Cohesion: 0.05
Nodes (63): createChatEvent(), getAgents(), notifyOnboardingRequired(), ActiveEvent, AgentRegistryEntry, ApprovalErrorKind, KargoStageStatus, TurnAttachment (+55 more)

### Community 27 - "App.tsx"
Cohesion: 0.05
Nodes (57): getConfig(), getEventDocument(), getEvents(), getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback() (+49 more)

### Community 28 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 29 - "useWorkspaceScope"
Cohesion: 0.06
Nodes (66): bulkDeleteObservations(), deleteObservation(), exportObservations(), generateObservationsReport(), getClosedEvents(), getEventObservations(), getFlowMetrics(), getGlobalObservations() (+58 more)

### Community 30 - "EventSidebar.tsx"
Cohesion: 0.06
Nodes (71): getActiveEvents(), getAlignerPending(), getHeadhunterPending(), getHeadhunterStatus(), getJenkinsPending(), getWaitingApprovalEvents(), headhunterItemAction(), HeadhunterItemActionPayload (+63 more)

### Community 31 - "formatter.py"
Cohesion: 0.05
Nodes (41): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+33 more)

### Community 32 - "dependencies.py"
Cohesion: 0.04
Nodes (18): Architect, AgentClient, Developer, _check_security(), __getattr__(), safe_execution(), wrapper(), SecurityError (+10 more)

### Community 33 - "IAMNotFoundError"
Cohesion: 0.07
Nodes (11): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, IAMNotFoundError, ResourceAlreadyBoundError, IamAuditRecord (+3 more)

### Community 34 - "main.py"
Cohesion: 0.05
Nodes (30): set_oidc_adapter(), register_iam_action_handlers(), _handle_action(), register_onboarding_handlers(), _handle_open(), _handle_view(), _resolve_and_submit(), sign_onboarding_token() (+22 more)

### Community 35 - "context_parts.py"
Cohesion: 0.05
Nodes (29): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), contents_have_pruned_or_decayed(), estimate_msg_tokens(), estimate_tokens() (+21 more)

### Community 36 - "topology.py"
Cohesion: 0.04
Nodes (11): AppNode, GraphNode, GraphResponse, TicketNode, get_graph_data(), get_mermaid_diagram(), get_service_details(), get_topology() (+3 more)

### Community 37 - "UserRecord"
Cohesion: 0.09
Nodes (21): IAMValidationError, TeamMembershipClaim, normalize_vcs_username(), OnboardingInput, OnboardingResult, PreferencesInput, validate_display_name(), submit_user_onboarding() (+13 more)

### Community 38 - "Any"
Cohesion: 0.06
Nodes (25): _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _close_unanswered_fc(), _collect_turn_overlay_part() (+17 more)

### Community 39 - "ws-client.js"
Cohesion: 0.06
Nodes (51): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+43 more)

### Community 40 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 41 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 42 - "brain.py"
Cohesion: 0.06
Nodes (20): _handle_wake_register(), _event_token_tenant(), _build_prompt(), consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent(), send_cancel(), build_global_core_si() (+12 more)

### Community 43 - "prompt_sanitize.py"
Cohesion: 0.07
Nodes (28): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), TurnAttachment, execute_approval_decision(), ApprovalDecisionOutcome, DecisionRequest (+20 more)

### Community 44 - "GeminiAdapter"
Cohesion: 0.06
Nodes (16): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+8 more)

### Community 45 - "FailureLedger"
Cohesion: 0.05
Nodes (10): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient(), ArchiveItemProcessor (+2 more)

### Community 46 - "._process_with_llm"
Cohesion: 0.04
Nodes (7): _BatchContext, _contents_have_pruned_or_decayed(), _drain_recall_pulses(), _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), _wait_for_user_admissible()

### Community 47 - "BrainSkillLoader"
Cohesion: 0.05
Nodes (4): _parse_positive_int_env(), BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort

### Community 48 - "ArchitectureGraph.tsx"
Cohesion: 0.06
Nodes (42): ArchitectureEvent, ArgoCDOperation, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout() (+34 more)

### Community 49 - "DashboardWSAdapter"
Cohesion: 0.10
Nodes (9): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), _strip_expired_roles(), WSClientSession (+1 more)

### Community 50 - "VcsPlatformPort"
Cohesion: 0.05
Nodes (3): HeadhunterOperationError, VcsWorkItem, VcsPlatformPort

### Community 52 - "types.py"
Cohesion: 0.07
Nodes (22): QuotaExhaustedError, RequestExceedsBurstError, _stale_reservation_ttl_s(), derive_llm_priority(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), LLMStreamInterChunkTimeoutError (+14 more)

### Community 54 - "ClaudeAdapter"
Cohesion: 0.07
Nodes (9): estimate_content_tokens(), _walk(), ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMPort, LLMResponse (+1 more)

### Community 55 - "handlers_integration.py"
Cohesion: 0.07
Nodes (23): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+15 more)

### Community 56 - "KnowledgeGraphStore"
Cohesion: 0.08
Nodes (12): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire() (+4 more)

### Community 57 - "normalize_email"
Cohesion: 0.07
Nodes (18): collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop(), init_iam_lifespan() (+10 more)

### Community 58 - "routes/timekeeper.py"
Cohesion: 0.06
Nodes (12): RefineRequest, RefineResponse, assert_can_mutate_item_or_403(), _assert_schedule_mutate(), create_schedule(), delete_schedule(), get_schedule(), list_schedules() (+4 more)

### Community 59 - "useOpsControl"
Cohesion: 0.09
Nodes (39): dismissProposals(), EnhancementProposal, getHandoffReports(), getProposals(), HandoffReport, Dashboard(), FilterMode, formatDate() (+31 more)

### Community 60 - "lifespan"
Cohesion: 0.05
Nodes (13): set_agents(), set_archive_pool(), set_archivist(), set_argocd_observer(), set_blackboard(), set_brain(), set_infra_notify(), set_kargo_observer() (+5 more)

### Community 61 - "observations_reporter.py"
Cohesion: 0.09
Nodes (20): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, acquire_raw_genai(), extract_genai_usage() (+12 more)

### Community 63 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 64 - "get_quota_registry"
Cohesion: 0.08
Nodes (18): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), get_quota_registry(), is_enmaas_enabled() (+10 more)

### Community 66 - "SlackChannel"
Cohesion: 0.07
Nodes (5): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), table_block_to_code_block(), SlackChannel

### Community 67 - "cortex/types.ts"
Cohesion: 0.12
Nodes (35): getEventPulses(), EventSource, TopologyEdge, TopologyNode, CortexInspectorRail(), CortexInspectorRailProps, InspectorRailTab, TABS (+27 more)

### Community 68 - "sanitize_untrusted_line"
Cohesion: 0.10
Nodes (20): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+12 more)

### Community 70 - "CortexPage.tsx"
Cohesion: 0.11
Nodes (36): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getKnowledgeById(), getMemory(), getRecentPulses(), TopologyCommunity, getExecutiveNeurons() (+28 more)

### Community 71 - "build"
Cohesion: 0.07
Nodes (12): build(), _loop(), main(), touch_health(), cold_tier_ready(), is_archive_unavailable(), is_missing_schema(), is_saturated() (+4 more)

### Community 72 - "TaskTokenPort"
Cohesion: 0.10
Nodes (12): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _heartbeat(), _is_conn_or_pod_poisoned() (+4 more)

### Community 73 - "vcs_approval.py"
Cohesion: 0.09
Nodes (17): get_installation_manager(), get_gitlab_auth(), normalize_gitlab_host(), resolve_ca_bundle(), _usable_ca_file(), ApprovalDriftResult, check_approval_sha_drift(), _effective_gitlab_context() (+9 more)

### Community 74 - "graphMerge.ts"
Cohesion: 0.11
Nodes (30): getStructuralEdges(), buildMergedGraphData(), EXEC_TYPES, getNeuronSize(), MergedEdge, MergedNode, MergedNodeAttrs, neuronLabel() (+22 more)

### Community 75 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 78 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 79 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 80 - "inspect"
Cohesion: 0.12
Nodes (11): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), _accepts_raw_sha1(), raw_sha1(), stale_copy_matches() (+3 more)

### Community 81 - "ArchiveDatabasePool"
Cohesion: 0.09
Nodes (6): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 82 - "TaskTokenRedisAdapter"
Cohesion: 0.13
Nodes (7): _decode(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 83 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 84 - "CortexGraph.tsx"
Cohesion: 0.11
Nodes (19): CognitiveTopologyResponse, CortexGraph(), CortexGraphProps, SIGMA_SETTINGS, SIGMA_STYLE, DragAndEdgeHandler(), DragAndEdgeHandlerProps, MergeGraphInput (+11 more)

### Community 85 - "ZsetKeysetCursor"
Cohesion: 0.10
Nodes (7): cheap_candidates(), fetch_docs(), _get_many(), ZsetKeysetCursor, _missing(), trim_index(), ArchiveBackfillSweeper

### Community 86 - "graphSync.ts"
Cohesion: 0.14
Nodes (23): eventColor(), DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel() (+15 more)

### Community 89 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.10
Nodes (3): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnPollResult

### Community 93 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 94 - "cli-setup.js"
Cohesion: 0.12
Nodes (24): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+16 more)

### Community 95 - "resolve_slack_principal"
Cohesion: 0.13
Nodes (4): get_user_from_slack(), resolve_slack_principal(), _degraded(), fallback_title()

### Community 98 - "jira.py"
Cohesion: 0.17
Nodes (10): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+2 more)

### Community 101 - "reconcile.py"
Cohesion: 0.15
Nodes (11): sanitize_redis_port(), generate_phase_tool_map(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers() (+3 more)

### Community 104 - "build_onboarding_cta_blocks"
Cohesion: 0.13
Nodes (7): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt()

### Community 105 - "GitHubAppAuth"
Cohesion: 0.11
Nodes (3): _find_pem_file(), get_github_auth(), GitHubAppAuth

### Community 106 - "generate_observations_report"
Cohesion: 0.09
Nodes (9): render_pdf(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report(), rename_observation(), RenameRequest (+1 more)

### Community 108 - "ReflexSearcher"
Cohesion: 0.09
Nodes (3): _cancel_reflex_searcher(), ReflexSearcher, SentenceChunker

### Community 109 - "nightwatcher_tools.py"
Cohesion: 0.16
Nodes (12): PulseContext, ShiftIncident, ShiftInvestigation, execute_tool(), _handle_consult_deep_memory(), _handle_dispatch_investigation(), _handle_get_event_report(), _handle_post_shift_summary() (+4 more)

### Community 110 - "NeuronInfoPanel.tsx"
Cohesion: 0.12
Nodes (21): AGENTS, DOMAINS, HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS, PHASE_TOOL_PRIORITY, PHASES, StructuralEdge (+13 more)

### Community 112 - "state/__init__.py"
Cohesion: 0.11
Nodes (3): ArchitectureEvent, list_events(), MetricsRepository

### Community 113 - "NightwatcherObserver"
Cohesion: 0.14
Nodes (3): ShiftReport, _env_float(), NightwatcherObserver

### Community 114 - "observers/kargo.py"
Cohesion: 0.18
Nodes (7): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s()

### Community 115 - "claude-guard.js"
Cohesion: 0.15
Nodes (16): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+8 more)

### Community 116 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 120 - "QuotaTracker"
Cohesion: 0.12
Nodes (3): get_quota_tracker(), _parse_priority_aging_sec(), QuotaTracker

### Community 122 - "topology_assembler.py"
Cohesion: 0.27
Nodes (12): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons(), _ingest_memories() (+4 more)

### Community 123 - "Any"
Cohesion: 0.16
Nodes (4): _PlanDecision, handle_approve(), handle_approve_sha(), handle_reject()

### Community 124 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 125 - "utils/__init__.py"
Cohesion: 0.18
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 126 - "._feedback_reject_reason"
Cohesion: 0.13
Nodes (7): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _mention_pattern(), _review_ignore_logins(), _review_trusted_associations()

### Community 127 - "._publish_home_tab"
Cohesion: 0.18
Nodes (7): _safe_stash(), _refresh_home(), claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt()

### Community 128 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 131 - "slack_iam_blocks.py"
Cohesion: 0.24
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 132 - "ShiftsPage.tsx"
Cohesion: 0.25
Nodes (15): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+7 more)

### Community 134 - "RegNonceSecretPort"
Cohesion: 0.12
Nodes (3): RegNonceSecretPort, DispatchMetrics, SpawnHealthPort

### Community 138 - "._register_handlers"
Cohesion: 0.20
Nodes (7): admit_slack_user(), handle_app_home_opened(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), on_dm_message()

### Community 139 - "nightwatcher.py"
Cohesion: 0.17
Nodes (6): _env_int(), _fallback_platform(), _handle_declare_clusters(), reconcile_cluster_plan(), salvage_cluster_plan(), validate_cluster_plan()

### Community 140 - "._run_report_cart"
Cohesion: 0.13
Nodes (7): build_report_iteration_prompt(), build_summary_prompt(), extract_full_links(), build_extend_tool(), build_report_tool(), build_summary_tool(), _handle_extend_incident()

### Community 142 - "math"
Cohesion: 0.21
Nodes (6): collect_redis_health(), _is_finite_num(), parse_worker_status(), publish_worker_status(), sanitize_error_name(), WorkerStatusReporter

### Community 143 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 144 - "._cleanup_stale_events"
Cohesion: 0.13
Nodes (6): _clear_recall_emitted(), _clear_recall_pulses(), _has_non_user_turns(), _is_seed_turn(), _with_recall_cleanup(), wrapper()

### Community 150 - "GraphLoader.tsx"
Cohesion: 0.24
Nodes (9): GraphLoader(), GraphLoaderProps, CortexView, MergedGraphData, HullLayerController(), HullLayerControllerProps, createLensAnimator(), DEFAULT_LENS_DURATION_MS (+1 more)

### Community 152 - "._get_graph_recall"
Cohesion: 0.16
Nodes (4): _buffer_recall_pulses(), _init_tool_names(), _recall_hits_to_pulses(), _strip_tool_names()

### Community 154 - "IncidentAdapterPort"
Cohesion: 0.14
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 161 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 162 - "handlers_planning.py"
Cohesion: 0.24
Nodes (6): _auto_complete_step(), _canonical_role(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 163 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 164 - "generate_map.py"
Cohesion: 0.21
Nodes (5): _enumerate_gates(), _GateInfo, _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 168 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 170 - "build_gate_context"
Cohesion: 0.18
Nodes (5): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 171 - "archivist_worker_external"
Cohesion: 0.20
Nodes (6): archive_read_enabled(), archivist_worker_external(), _env_flag(), get_archive_pool(), get_flow_collector(), archive_health_check()

### Community 175 - "adf_to_markdown"
Cohesion: 0.40
Nodes (8): _adf_to_text(), adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 176 - "routes/kargo.py"
Cohesion: 0.24
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 183 - "archive_tenant_filter.py"
Cohesion: 0.36
Nodes (4): build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email()

### Community 185 - "_handle_rate_limit"
Cohesion: 0.28
Nodes (3): _handle_rate_limit(), parse_github_next_link(), _safe_parse_int()

### Community 192 - "subreaper.py"
Cohesion: 0.38
Nodes (3): handler(), main(), setup_subreaper()

### Community 195 - "._run_analysis_loop"
Cohesion: 0.33
Nodes (3): _append_user_turn(), _finalize_analysis_handover(), get_phase_tools()

## Knowledge Gaps
- **118 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `typing`, `queue.py`, `is_tenancy_enforced`, `tenant_http_helpers.py`, `archive_models.py`, `EventEvidence`, `ConversationTurn`, `nightwatcher.py`, `auth.py`, `EventRepository`, `src/models.py`, `Brain`, `._validate_gitlab_ids`, `HeadhunterJira`, `ScheduleRepository`, `.list_observations`, `.search_reports`, `dependencies.py`, `main.py`, `context_parts.py`, `topology.py`, `Any`, `PulseTracker`, `brain.py`, `prompt_sanitize.py`, `FailureLedger`, `BrainSkillLoader`, `DashboardWSAdapter`, `MemoryRelief`, `EventDocument`, `routes/timekeeper.py`, `lifespan`, `observations_reporter.py`, `._update_event_vcs_context`, `update_notebook_note`, `build`, `inspect`, `._restage_pending_signal`, `._stage_pending_signal`, `._count_pending`, `._downsample_snapshots`, `ZsetKeysetCursor`, `.is_github_pr_feedback_seen`, `delete_notebook_note`, `.cleanup_stale_services`, `.drain_notes`, `.get_edge_metadata`, `jira.py`, `TopologyRepository`, `generate_observations_report`, `LiveAPIAdapter`, `nightwatcher_tools.py`, `state/__init__.py`, `NightwatcherObserver`, `observers/kargo.py`?**
  _High betweenness centrality (0.129) - this node is a cross-community bridge._
- **Are the 111 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 111 INFERRED edges - model-reasoned connections that need verification._
- **Should `typing` be split into smaller, more focused modules?**
  _Cohesion score 0.025733927907840952 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `PrincipalContext`, `is_tenancy_enforced`, `Archivist`, `EventEvidence`, `ConversationTurn`, `._cleanup_stale_events`, `src/models.py`, `.start_event_loop`, `._run_agent_task`, `._get_graph_recall`, `dependencies.py`, `._extract_context_flags`, `main.py`, `Any`, `brain.py`, `prompt_sanitize.py`, `FlowCollector`, `._process_with_llm`, `BrainSkillLoader`, `DashboardWSAdapter`, `EventDocument`, `lifespan`, `._detect_repetition_collapse`, `sanitize_untrusted_line`, `inspect`, `IdleTimeoutManager`, `JarvisPeerPort`, `ReflexSearcher`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `queue.py` be split into smaller, more focused modules?**
  _Cohesion score 0.022998859064432834 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `typing`, `queue.py`, `BlackboardState`, `is_tenancy_enforced`, `EventEvidence`, `GitLabPlatform`, `._cleanup_stale_events`, `src/models.py`, `EventRepository`, `Brain`, `._run_agent_task`, `formatter.py`, `handlers_planning.py`, `context_parts.py`, `Any`, `brain.py`, `prompt_sanitize.py`, `src/ports.py`, `._process_with_llm`, `DashboardWSAdapter`, `EventDocument`, `handlers_integration.py`, `Aligner`, `GitHubPlatform`, `SlackChannel`, `IdleTimeoutManager`, `resolve_slack_principal`, `LiveAPIAdapter`, `._handle_tool_call`, `._poll_pr_feedback`, `Any`?**
  _High betweenness centrality (0.042) - this node is a cross-community bridge._