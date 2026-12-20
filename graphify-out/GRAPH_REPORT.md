# Graph Report - Blackboard  (2026-12-20)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8172 nodes · 22219 edges · 230 communities (135 shown, 95 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1778 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `3fa35abf`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- types.py
- PrincipalContext
- is_tenancy_enforced
- BlackboardState
- dashboard_ws.py
- headhunter_github.py
- ref_lucide_react
- typing
- queue.py
- client.ts
- ref_react
- Brain
- Archivist
- iam.ts
- brain.py
- infer_tenant_stamp
- api/types.ts
- time
- nightwatcher_tools.py
- GitLabPlatform
- EventRepository
- blackboard.py
- credentials.js
- AgentRegistry
- EventSidebar.tsx
- tool_gates.py
- GitHubPlatform
- IAMDatabasePool
- useWorkspaceScope
- Headhunter
- EventDocument
- archive_item.py
- agent_ws_handler.py
- CortexPage.tsx
- useMemory.ts
- IAMRepositoryPort
- main.py
- ws-client.js
- ToolContext
- slack_onboarding.py
- jenkins-mcp.js
- cli-executor.js
- Any
- IAMNotFoundError
- BrainSkillLoader
- ._process_with_llm
- EventEvidence
- ArchitectureGraph.tsx
- App.tsx
- ReconcileScheduler
- archive_sweeper.py
- live_api_adapter.py
- Aligner
- ephemeral_provisioner.py
- _BrainToolContext
- json
- handlers_integration.py
- ConversationTurn
- KargoObserver
- resolve_slack_principal
- graphMerge.ts
- cortex/types.ts
- chat.py
- storage-recycler.js
- ._append_and_broadcast
- formatter.py
- Any
- reconcile.py
- .start_event_loop
- SlackChannel
- Any
- AgentClient
- BoolOutcome
- Service
- archive_repo_memory.py
- LiveAPIAdapter
- KnowledgeGraphStore
- _run
- lifespan
- ._github_poll_and_process
- repo_teams.py
- InMemoryIAMRepository
- ArgoCDObserver
- observations_mgmt.py
- cache.py
- .get_event
- archive_repo_pg.py
- KubernetesSpawnHealthAdapter
- TokenMeter
- ColdLookupStatus
- ArchiveTenantFilter
- ArchiveDatabasePool
- TaskTokenRedisAdapter
- jira.py
- StreamGrid.tsx
- ._poll_pr_feedback
- IdleTimeoutManager
- Any
- lifespan.py
- CortexGraph.tsx
- sidecar_usage.py
- graphSync.ts
- slack.py
- JenkinsObserver
- llm_error_classifier.py
- cli-setup.js
- JenkinsAdapter
- PulseBatch
- slack_approvals.py
- SlackAccessGate
- authz_tenant_deps.py
- JarvisPeerPort
- start_headhunter_task
- routes/timekeeper.py
- ColdLookupResult
- TopologyRepository
- NeuronInfoPanel.tsx
- jira_incident.py
- ReflexSearcher
- EventArchiveRepository
- HeadhunterCircuitBreaker
- ._authorize_plan_decision
- SlackIamNotifier
- list_waiting_approval_events
- archive_models.py
- claude-guard.js
- state.js
- topology_assembler.py
- ._emit_executive_pulse
- slack_iam_blocks.py
- catalog-skills.js
- ._process_message
- OIDCKeyAdapter
- schema.py
- ObservationRepository
- tool_router.py
- ScheduleCreateRequest
- slack_signing.py
- maintainers.py
- ArchiveAlertEvaluator
- JenkinsPlatformPort
- ._connect
- handlers_planning.py
- .poll_review_feedback_all_installations
- HeadhunterJira
- ._process_candidates
- RedisClient
- GraphLoader.tsx
- ._poll_and_stage
- ._extract_context_flags
- ._cleanup_stale_events
- graph_recall.py
- evaluate_gates
- HullLayerController.tsx
- ._triage_and_build_evidence
- usage-tracker.js
- K8sNonceSecretAdapter
- ._latest_bot_comment
- tenant_tail.py
- InMemoryEventArchiveRepository
- GitLabTokenAuth
- generate_event_title
- ._handle_round_cap
- has_unevaluated_close_blocker
- _get_canonical_or_alias
- BrainLifecyclePort
- list_shifts
- ArchiveReportWriter
- ._create_system_review_event
- TimeKeeperObserver
- adf_to_markdown
- ._detect_repetition_collapse
- update_notebook_note
- llm_stats
- _compute_processed_up_to
- _env_flag
- build_gate_context
- OIDCKeyPrewarmMiddleware
- handle_recall_pruned_turns
- agent_ws_endpoint
- refine_instructions
- delete_notebook_note
- archive_tenant_sql.py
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
- `NightwatcherObserver` --uses--> `QuotaExhaustedError`  [INFERRED]
  src/observers/nightwatcher.py → src/agents/llm/quota_tracker.py
- `NightwatcherObserver` --uses--> `RequestExceedsBurstError`  [INFERRED]
  src/observers/nightwatcher.py → src/agents/llm/quota_tracker.py
- `create_adapter()` --uses--> `LLMPort`  [INFERRED]
  src/agents/llm/__init__.py → src/agents/llm/types.py
- `finalize_raw_genai()` --uses--> `TokenUsage`  [INFERRED]
  src/agents/llm/raw_genai_meter.py → src/agents/llm/types.py
- `record_raw_genai_post_hoc()` --uses--> `TokenUsage`  [INFERRED]
  src/agents/llm/raw_genai_meter.py → src/agents/llm/types.py

## Import Cycles
- None detected.

## Communities (230 total, 95 thin omitted)

### Community 0 - "types.py"
Cohesion: 0.02
Nodes (54): estimate_content_tokens(), _walk(), ClaudeAdapter, _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part() (+46 more)

### Community 1 - "PrincipalContext"
Cohesion: 0.03
Nodes (73): register_iam_action_handlers(), _resolve_and_submit(), resolve_principal(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin() (+65 more)

### Community 2 - "is_tenancy_enforced"
Cohesion: 0.03
Nodes (72): require_authenticated_if_enabled(), get_blackboard(), get_kg_store(), get_pulse_tracker(), extract_requested_scope(), require_tenant_read(), resolve_automated_stamp(), is_verified_global_task_token_for_event() (+64 more)

### Community 4 - "dashboard_ws.py"
Cohesion: 0.04
Nodes (57): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), _strip_expired_roles(), can_append_message() (+49 more)

### Community 5 - "headhunter_github.py"
Cohesion: 0.03
Nodes (31): _annotation_replace(), _strip_pipeline_annotations(), _get_static_maintainer_emails(), _safe_int(), dex_proxy(), AsyncGitHubClient, _find_pem_file(), get_github_auth() (+23 more)

### Community 6 - "ref_lucide_react"
Cohesion: 0.03
Nodes (100): updateEventTitle(), AgentRegistryEntry, AppConfig, ApprovalErrorKind, CiContext, ConversationTurn, EventEvidence, KargoStageStatus (+92 more)

### Community 7 - "typing"
Cohesion: 0.03
Nodes (24): run_loop(), touch_health(), build(), _loop(), main(), _parse_interval(), touch_health(), parse_bootstrap_admins() (+16 more)

### Community 8 - "queue.py"
Cohesion: 0.03
Nodes (72): get_token_meter(), get_archivist(), get_brain(), _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items(), apply_lessons(), ApproveRequest (+64 more)

### Community 9 - "client.ts"
Cohesion: 0.03
Nodes (105): ApiError, approveEvent(), bulkDeleteObservations(), createSchedule(), deleteObservation(), deleteSchedule(), exportObservations(), ExtractedCorrection (+97 more)

### Community 10 - "ref_react"
Cohesion: 0.04
Nodes (91): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getAgents(), getEventReport(), getReport(), getReports(), submitFeedback() (+83 more)

### Community 11 - "Brain"
Cohesion: 0.03
Nodes (10): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _event_token_tenant(), _sanitize_error_text(), _select_dispatch_tier() (+2 more)

### Community 12 - "Archivist"
Cohesion: 0.04
Nodes (6): Archivist, _sanitize_lesson_text(), Pulse, _decode_cursor(), _encode_cursor(), VectorStore

### Community 13 - "iam.ts"
Cohesion: 0.08
Nodes (85): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+77 more)

### Community 14 - "brain.py"
Cohesion: 0.04
Nodes (37): _close_unanswered_fc(), _contents_have_pruned_or_decayed(), _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), contents_have_pruned_or_decayed() (+29 more)

### Community 15 - "infer_tenant_stamp"
Cohesion: 0.05
Nodes (42): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, _degraded_allowed(), resolve_slack_followup_stamp() (+34 more)

### Community 16 - "api/types.ts"
Cohesion: 0.03
Nodes (89): createChatEvent(), submitApprovalDecision(), AdminSource, Agent, AppNode, ApprovalEffect, ApprovalOption, ApprovalResolution (+81 more)

### Community 17 - "time"
Cohesion: 0.04
Nodes (29): PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot, _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text() (+21 more)

### Community 18 - "nightwatcher_tools.py"
Cohesion: 0.04
Nodes (35): record_token_usage(), PulseContext, ShiftIncident, ShiftInvestigation, ShiftReport, _append_user_turn(), _env_float(), _env_int() (+27 more)

### Community 19 - "GitLabPlatform"
Cohesion: 0.05
Nodes (6): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 21 - "blackboard.py"
Cohesion: 0.04
Nodes (33): AppNode, ApprovalCommitResult, ApprovalOption, ArchitectureEvent, ChatRequest, ChatResponse, ConversationMessage, EventMetrics (+25 more)

### Community 22 - "credentials.js"
Cohesion: 0.05
Nodes (78): removeAgyMcpServer(), removeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner() (+70 more)

### Community 23 - "AgentRegistry"
Cohesion: 0.05
Nodes (13): AgentConnection, AgentRegistry, _build_prompt(), _check_security(), consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent(), send_cancel() (+5 more)

### Community 24 - "EventSidebar.tsx"
Cohesion: 0.06
Nodes (67): HeadhunterTodo, Incident, ActiveEvent, JenkinsPendingItem, JiraMission, DeferCountdownBar(), STATUS_COLORS, TICKET_COLORS (+59 more)

### Community 25 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 26 - "GitHubPlatform"
Cohesion: 0.04
Nodes (4): GitHubPlatform, _add_fail(), _poll_one(), _poll_one()

### Community 27 - "IAMDatabasePool"
Cohesion: 0.07
Nodes (37): TeamMembershipClaim, IAMDatabasePool, _init_conn(), GroupSyncSnapshot, UserRecord, append_audit_log(), count_pending_inbox(), list_audit_log() (+29 more)

### Community 28 - "useWorkspaceScope"
Cohesion: 0.06
Nodes (62): getClosedEvents(), getEventObservations(), getEvents(), getFlowMetrics(), getGlobalObservations(), getGraphData(), getIncidents(), getJiraMissions() (+54 more)

### Community 29 - "Headhunter"
Cohesion: 0.04
Nodes (4): Headhunter, HeadhunterOperationError, VcsWorkItem, VcsPlatformPort

### Community 30 - "EventDocument"
Cohesion: 0.04
Nodes (3): EventDocument, update_plan_step(), sweep_dangling_approvals()

### Community 31 - "archive_item.py"
Cohesion: 0.05
Nodes (12): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient(), ArchiveItemProcessor (+4 more)

### Community 32 - "agent_ws_handler.py"
Cohesion: 0.07
Nodes (22): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler() (+14 more)

### Community 33 - "CortexPage.tsx"
Cohesion: 0.06
Nodes (60): dismissProposals(), EnhancementProposal, getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getHandoffReports(), getKnowledgeById(), getMemory() (+52 more)

### Community 34 - "useMemory.ts"
Cohesion: 0.06
Nodes (56): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), deleteNote(), extractLessons() (+48 more)

### Community 35 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (7): MemoryOnboardingMixin, AuthzCachePort, GroupProviderPort, IAMRepositoryPort, AssistanceRequestRecord, JoinRequestRecord, PostgresOnboardingMixin

### Community 36 - "main.py"
Cohesion: 0.05
Nodes (31): archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner(), get_architect(), get_archive_pool(), get_argocd_observer(), get_developer() (+23 more)

### Community 37 - "ws-client.js"
Cohesion: 0.06
Nodes (51): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+43 more)

### Community 38 - "ToolContext"
Cohesion: 0.06
Nodes (17): _consecutive_tpm_defers(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_select_agent(), _max_tpm_reserve_defers(), _resolve_event_agent_conn() (+9 more)

### Community 39 - "slack_onboarding.py"
Cohesion: 0.07
Nodes (19): parse_onboarding_view_state(), register_onboarding_handlers(), _handle_open(), _handle_view(), IAMValidationError, DecisionOutcome, normalize_vcs_username(), OnboardingInput (+11 more)

### Community 40 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 41 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 42 - "Any"
Cohesion: 0.06
Nodes (25): _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _collect_turn_overlay_part(), _extract_accepted_domain() (+17 more)

### Community 43 - "IAMNotFoundError"
Cohesion: 0.09
Nodes (9): MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, DuplicatePendingRequestError, IAMNotFoundError, ResourceAlreadyBoundError, TeamMemberRecord (+1 more)

### Community 44 - "BrainSkillLoader"
Cohesion: 0.04
Nodes (4): _parse_positive_int_env(), BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort

### Community 45 - "._process_with_llm"
Cohesion: 0.04
Nodes (9): _batch_is_terminal_for_flush(), _BatchContext, _ensure_recall_tool_if_needed(), _is_close_phase_fc(), _QuotaShedState, _retry_backoff_delay(), _wait_for_user_admissible(), can_transition_to_close() (+1 more)

### Community 46 - "EventEvidence"
Cohesion: 0.07
Nodes (25): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+17 more)

### Community 47 - "ArchitectureGraph.tsx"
Cohesion: 0.06
Nodes (42): ArchitectureEvent, ArgoCDOperation, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout() (+34 more)

### Community 48 - "App.tsx"
Cohesion: 0.08
Nodes (36): getConfig(), getFlowHistory(), getLlmTelemetry(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AuthConfig (+28 more)

### Community 49 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 50 - "archive_sweeper.py"
Cohesion: 0.07
Nodes (12): warm_copy_confirmed(), memory_ratio(), MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), safe_doc_version(), relief_attempts() (+4 more)

### Community 51 - "live_api_adapter.py"
Cohesion: 0.07
Nodes (22): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, handle_google_web_search(), get_quota_registry() (+14 more)

### Community 53 - "ephemeral_provisioner.py"
Cohesion: 0.06
Nodes (5): RegNonceSecretPort, DispatchMetrics, EphemeralProvisioner, SpawnFailed, SpawnStatus

### Community 55 - "json"
Cohesion: 0.07
Nodes (19): _secret_name(), loads_dict(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json(), sha8_text(), stored_copy_matches() (+11 more)

### Community 56 - "handlers_integration.py"
Cohesion: 0.07
Nodes (23): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+15 more)

### Community 57 - "ConversationTurn"
Cohesion: 0.12
Nodes (31): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _emit_undelivered_tool_result(), handle_report_incident(), _resolve_escalation_scope() (+23 more)

### Community 58 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 59 - "resolve_slack_principal"
Cohesion: 0.08
Nodes (12): spawn_event_namer_task(), admit_slack_user(), _safe_stash(), handle_app_home_opened(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event() (+4 more)

### Community 60 - "graphMerge.ts"
Cohesion: 0.09
Nodes (37): CognitiveTopologyResponse, getStructuralEdges(), CortexGraphProps, buildMergedGraphData(), EXEC_TYPES, formatCommunityLabel(), getNeuronSize(), MergedEdge (+29 more)

### Community 61 - "cortex/types.ts"
Cohesion: 0.10
Nodes (36): getEventPulses(), EventSource, TopologyEdge, TopologyNode, CortexInspectorRail(), CortexInspectorRailProps, InspectorRailTab, TABS (+28 more)

### Community 62 - "chat.py"
Cohesion: 0.10
Nodes (20): TurnAttachment, ChatEventRequest, ChatEventResponse, _create_followup(), AttachmentValidationError, _data_url(), is_credential_file(), _kind() (+12 more)

### Community 63 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 64 - "._append_and_broadcast"
Cohesion: 0.06
Nodes (4): _is_automated_nudge(), _is_external_input_turn(), get_registry_and_bridge(), strip_binary_turn_payloads()

### Community 65 - "formatter.py"
Cohesion: 0.08
Nodes (19): build_access_denied_home_view(), build_event_report_md(), build_home_tab_view(), _context_line(), create_feedback_block(), _replace(), _format_attachments_summary(), format_event_summary() (+11 more)

### Community 66 - "Any"
Cohesion: 0.08
Nodes (7): _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _process_issue(), VcsContext, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 67 - "reconcile.py"
Cohesion: 0.09
Nodes (18): handler(), main(), setup_subreaper(), _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown() (+10 more)

### Community 68 - ".start_event_loop"
Cohesion: 0.06
Nodes (4): set_flow_collector(), _QueueEntry, StateWatcher, _Subscription

### Community 69 - "SlackChannel"
Cohesion: 0.08
Nodes (4): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel

### Community 71 - "AgentClient"
Cohesion: 0.07
Nodes (4): Architect, AgentClient, Developer, SysAdmin

### Community 73 - "Service"
Cohesion: 0.07
Nodes (3): Service, get_topology(), calculate_health_from_argocd()

### Community 74 - "archive_repo_memory.py"
Cohesion: 0.10
Nodes (12): keyset_rows(), OutageSwitch, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key(), sanitize_archive_payload(), sanitize_text() (+4 more)

### Community 76 - "KnowledgeGraphStore"
Cohesion: 0.11
Nodes (7): get_graph_context(), translate_to_lookups(), _acquire(), _acquire_public_slot(), KnowledgeGraphStore, _sanitize(), _with_timeout()

### Community 78 - "lifespan"
Cohesion: 0.06
Nodes (5): _patch_enum_fields(), set_incident_options(), lifespan(), close_redis(), close_installation_manager()

### Community 79 - "._github_poll_and_process"
Cohesion: 0.09
Nodes (6): _maybe_refresh_snapshot(), _on_gh_phase_b_settled(), _iref(), _try_queue_issue(), _on_gl_phase_b_settled(), redact_error_text()

### Community 80 - "repo_teams.py"
Cohesion: 0.11
Nodes (11): TeamRecord, ensure_team(), get_team(), list_teams(), create_team(), _eff_src(), _raise_team_unique(), remove_membership() (+3 more)

### Community 81 - "InMemoryIAMRepository"
Cohesion: 0.07
Nodes (7): InMemoryIAMRepository, IamAuditRecord, ResourceBindingRecord, validate_admin_demotion(), create_binding(), _to_binding(), update_binding()

### Community 82 - "ArgoCDObserver"
Cohesion: 0.09
Nodes (3): ArgoCDObserver, _extract_app_source(), _load_name_mapping()

### Community 83 - "observations_mgmt.py"
Cohesion: 0.09
Nodes (11): get_report_client(), render_pdf(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations(), generate_observations_report(), rename_observation() (+3 more)

### Community 84 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 85 - ".get_event"
Cohesion: 0.07
Nodes (4): FeedbackRequest, submit_feedback(), get_event_observations(), get_global_observations()

### Community 86 - "archive_repo_pg.py"
Cohesion: 0.08
Nodes (6): ArchiveCorruptError, build_upsert_args(), decode_event_doc(), PgEventArchiveRepository, sanitize_col(), ensure_schema()

### Community 87 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.09
Nodes (4): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult

### Community 88 - "TokenMeter"
Cohesion: 0.08
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 89 - "ColdLookupStatus"
Cohesion: 0.12
Nodes (12): clear_deep(), reschedule_or_dead(), safe_cold_get(), ColdLookupStatus, ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep(), next_outage_backoff() (+4 more)

### Community 90 - "ArchiveTenantFilter"
Cohesion: 0.07
Nodes (4): PgReportArchiveRepository, ArchiveTenantFilter, tenant_sql_args(), EscalationRepository

### Community 91 - "ArchiveDatabasePool"
Cohesion: 0.09
Nodes (6): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 92 - "TaskTokenRedisAdapter"
Cohesion: 0.13
Nodes (7): _decode(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 93 - "jira.py"
Cohesion: 0.13
Nodes (11): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+3 more)

### Community 94 - "StreamGrid.tsx"
Cohesion: 0.13
Nodes (25): Dashboard(), GridTile(), GridTileProps, TileType, InlineMarkdownViewer(), EmptyState(), LayoutMode, StreamGrid() (+17 more)

### Community 95 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 97 - "Any"
Cohesion: 0.12
Nodes (6): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt(), _refresh_home()

### Community 98 - "lifespan.py"
Cohesion: 0.11
Nodes (12): collect_extra_lookup_groups(), on_iam_healthy(), _health_supervisor_loop(), init_iam_lifespan(), shutdown_iam_lifespan(), _stop_step(), JITIdentityReconciler, _lower_set() (+4 more)

### Community 99 - "CortexGraph.tsx"
Cohesion: 0.11
Nodes (15): CortexGraph(), SIGMA_SETTINGS, SIGMA_STYLE, DragAndEdgeHandler(), DragAndEdgeHandlerProps, probeWebGLAvailability(), navBtnStyle, NavigationControls() (+7 more)

### Community 100 - "sidecar_usage.py"
Cohesion: 0.11
Nodes (13): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled(), get_default_role_cli_map() (+5 more)

### Community 101 - "graphSync.ts"
Cohesion: 0.15
Nodes (22): eventColor(), DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel() (+14 more)

### Community 102 - "slack.py"
Cohesion: 0.10
Nodes (9): build_onboarding_home_tab_view(), table_block_to_code_block(), _PlanDecision, claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt() (+1 more)

### Community 104 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 105 - "cli-setup.js"
Cohesion: 0.12
Nodes (24): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+16 more)

### Community 107 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 108 - "slack_approvals.py"
Cohesion: 0.18
Nodes (14): build_writein_modal(), _derive_writein_hmac_key(), sign_writein_metadata(), verify_writein_metadata(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields() (+6 more)

### Community 110 - "authz_tenant_deps.py"
Cohesion: 0.15
Nodes (11): _is_external_d8_request(), _renew_if_valid_path(), resolve_d8_optional_caller(), _build_principal(), extract_task_token(), get_task_token_missing_counts(), record_task_token_missing(), reset_task_token_missing_counts() (+3 more)

### Community 113 - "routes/timekeeper.py"
Cohesion: 0.12
Nodes (7): _assert_schedule_mutate(), create_schedule(), delete_schedule(), get_schedule(), list_schedules(), toggle_schedule(), update_schedule()

### Community 114 - "ColdLookupResult"
Cohesion: 0.14
Nodes (6): NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id(), ColdLookupResult

### Community 116 - "NeuronInfoPanel.tsx"
Cohesion: 0.12
Nodes (21): AGENTS, DOMAINS, HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS, PHASE_TOOL_PRIORITY, PHASES, StructuralEdge (+13 more)

### Community 117 - "jira_incident.py"
Cohesion: 0.12
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 118 - "ReflexSearcher"
Cohesion: 0.09
Nodes (3): _cancel_reflex_searcher(), ReflexSearcher, SentenceChunker

### Community 119 - "EventArchiveRepository"
Cohesion: 0.09
Nodes (3): CortexRepository, EventArchiveRepository, ReportArchiveRepository

### Community 122 - "._authorize_plan_decision"
Cohesion: 0.19
Nodes (10): get_user_from_slack(), build_approval_blocks(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), _process_decision(), handle_approve(), handle_approve_sha() (+2 more)

### Community 124 - "list_waiting_approval_events"
Cohesion: 0.10
Nodes (8): _build_active_row(), _defer_timeline_fields(), _fetch_live_active_events(), _has_active_subscription(), list_active_events(), list_waiting_approval_events(), _serialize_evidence(), _serialize_summary_row()

### Community 125 - "archive_models.py"
Cohesion: 0.25
Nodes (11): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+3 more)

### Community 126 - "claude-guard.js"
Cohesion: 0.15
Nodes (16): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+8 more)

### Community 127 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 128 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 129 - "._emit_executive_pulse"
Cohesion: 0.12
Nodes (5): _buffer_recall_pulses(), _drain_recall_pulses(), _init_tool_names(), _recall_hits_to_pulses(), _strip_tool_names()

### Community 130 - "slack_iam_blocks.py"
Cohesion: 0.23
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 131 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 134 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 136 - "tool_router.py"
Cohesion: 0.13
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 138 - "slack_signing.py"
Cohesion: 0.26
Nodes (7): derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token(), verify_card_token(), verify_onboarding_token(), _verify_token()

### Community 139 - "maintainers.py"
Cohesion: 0.20
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 142 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 147 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 150 - "._process_candidates"
Cohesion: 0.15
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 152 - "GraphLoader.tsx"
Cohesion: 0.27
Nodes (8): GraphLoader(), GraphLoaderProps, CortexView, MergedGraphData, createLensAnimator(), DEFAULT_LENS_DURATION_MS, dimHexColor(), STAGE_BG_HEX

### Community 154 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 155 - "._cleanup_stale_events"
Cohesion: 0.15
Nodes (6): _clear_recall_emitted(), _clear_recall_pulses(), _has_non_user_turns(), _is_seed_turn(), _with_recall_cleanup(), wrapper()

### Community 156 - "graph_recall.py"
Cohesion: 0.26
Nodes (6): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), _parse_props(), _sanitize(), strip_all_xml_tags()

### Community 157 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 158 - "HullLayerController.tsx"
Cohesion: 0.27
Nodes (11): drawNebulaHull(), HullLayerController(), HullLayerControllerProps, traceHullPath(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid(), generateNebulaParticles() (+3 more)

### Community 161 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 164 - "tenant_tail.py"
Cohesion: 0.29
Nodes (6): can_cross_event_mutate(), _check_cross_event(), _clean_part(), _event_source(), format_tenant_overlay(), _same_private_owner()

### Community 168 - "generate_event_title"
Cohesion: 0.22
Nodes (3): generate_event_title(), get_adapter(), _get_semaphore()

### Community 171 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 181 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 187 - "_compute_processed_up_to"
Cohesion: 0.33
Nodes (3): _compute_processed_up_to(), _is_participant_turn(), _is_steering_turn()

### Community 192 - "build_gate_context"
Cohesion: 0.33
Nodes (3): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len()

### Community 196 - "handle_recall_pruned_turns"
Cohesion: 0.50
Nodes (3): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int()

## Knowledge Gaps
- **95 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `is_tenancy_enforced`, `dashboard_ws.py`, `headhunter_github.py`, `typing`, `tool_router.py`, `queue.py`, `ScheduleCreateRequest`, `Brain`, `brain.py`, `infer_tenant_stamp`, `._validate_gitlab_ids`, `time`, `nightwatcher_tools.py`, `HeadhunterJira`, `blackboard.py`, `EventDocument`, `archive_item.py`, `agent_ws_handler.py`, `main.py`, `generate_event_title`, `BrainSkillLoader`, `EventEvidence`, `list_shifts`, `ArchiveReportWriter`, `archive_sweeper.py`, `live_api_adapter.py`, `update_notebook_note`, `ConversationTurn`, `KargoObserver`, `chat.py`, `._restage_pending_signal`, `._stage_pending_signal`, `Any`, `._count_pending`, `Service`, `._downsample_snapshots`, `LiveAPIAdapter`, `delete_notebook_note`, `.is_github_pr_feedback_seen`, `lifespan`, `.cleanup_stale_services`, `._drain_pending`, `.drain_notes`, `ArgoCDObserver`, `observations_mgmt.py`, `.get_edge_metadata`, `.get_event`, `.get_events_for_service`, `ColdLookupStatus`, `jira.py`, `.clear_escalation_flag`, `.get_github_pr_feedback_rounds`, `.has_wakeup_notes_cursor`, `.save_headhunter_snapshot`, `slack.py`, `routes/timekeeper.py`, `ColdLookupResult`, `._authorize_plan_decision`, `list_waiting_approval_events`?**
  _High betweenness centrality (0.089) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `types.py` be split into smaller, more focused modules?**
  _Cohesion score 0.02216761925110838 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `._emit_executive_pulse`, `PrincipalContext`, `BlackboardState`, `dashboard_ws.py`, `Archivist`, `brain.py`, `infer_tenant_stamp`, `time`, `blackboard.py`, `AgentRegistry`, `._extract_context_flags`, `._cleanup_stale_events`, `EventDocument`, `agent_ws_handler.py`, `main.py`, `._resolve_llm_params`, `Any`, `BrainSkillLoader`, `._process_with_llm`, `EventEvidence`, `ReconcileScheduler`, `._detect_repetition_collapse`, `ConversationTurn`, `._escalation_blocked`, `chat.py`, `._append_and_broadcast`, `.start_event_loop`, `Any`, `lifespan`, `IdleTimeoutManager`, `slack.py`, `PulseBatch`, `JarvisPeerPort`, `ReflexSearcher`?**
  _High betweenness centrality (0.037) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `PrincipalContext` be split into smaller, more focused modules?**
  _Cohesion score 0.03266797556719023 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `dashboard_ws.py`, `headhunter_github.py`, `typing`, `tool_router.py`, `queue.py`, `Brain`, `brain.py`, `infer_tenant_stamp`, `time`, `handlers_planning.py`, `GitLabPlatform`, `blackboard.py`, `EventRepository`, `GitHubPlatform`, `._cleanup_stale_events`, `EventDocument`, `ToolContext`, `Any`, `._process_with_llm`, `BrainLifecyclePort`, `live_api_adapter.py`, `Aligner`, `handlers_integration.py`, `_compute_processed_up_to`, `resolve_slack_principal`, `chat.py`, `._append_and_broadcast`, `formatter.py`, `handle_recall_pruned_turns`, `SlackChannel`, `LiveAPIAdapter`, `._poll_pr_feedback`, `IdleTimeoutManager`, `slack.py`, `._authorize_plan_decision`?**
  _High betweenness centrality (0.028) - this node is a cross-community bridge._