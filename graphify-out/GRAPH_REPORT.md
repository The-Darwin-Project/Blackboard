# Graph Report - Blackboard  (2026-12-27)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8290 nodes · 22469 edges · 226 communities (141 shown, 85 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1796 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `b5b46e52`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- PrincipalContext
- typing
- BlackboardState
- is_tenancy_enforced
- Brain
- IAMError
- queue.py
- GitLabPlatform
- GitHubPlatform
- iam/models.py
- client.ts
- Headhunter
- brain.py
- iam.ts
- auth.py
- main.py
- Archivist
- EventEvidence
- EventRepository
- ref_react
- prompt_sanitize.py
- credentials.js
- WorkspaceInspector.tsx
- gemini_client.py
- tool_gates.py
- blackboard.py
- DashboardWSAdapter
- IAMRepositoryPort
- IAMNotFoundError
- archive_models.py
- AgentRegistry
- state/ports.py
- EventSidebar.tsx
- App.tsx
- api/types.ts
- ._process_with_llm
- useWorkspaceScope
- EventHistory.tsx
- HeadhunterJira
- EventDocument
- archive_item.py
- ToolContext
- TurnBubble.tsx
- UserRecord
- ArchiveTenantFilter
- ArchitectureGraph.tsx
- cli-executor.js
- ws-client.js
- jenkins-mcp.js
- Any
- agents/__init__.py
- _run
- archive_sweeper.py
- fileAttachments.ts
- agent_ws_handler.py
- VcsPlatformPort
- ReconcileScheduler
- _BrainToolContext
- TokenMeter
- handlers_integration.py
- llm/__init__.py
- KargoObserver
- GraphLoader.tsx
- BrainSkillLoader
- flow_collector.py
- ephemeral_provisioner.py
- sanitize_untrusted_line
- graphMerge.ts
- storage-recycler.js
- EphemeralProvisioner
- ClaudeAdapter
- record_token_usage
- ._process_event_inner
- headhunter.py
- EventDrillDown.tsx
- .start_event_loop
- ConversationTurn
- CortexPage.tsx
- formatter.py
- lifespan.py
- LiveAPIAdapter
- CortexGraph.tsx
- useTimeKeeper.ts
- types.py
- ArchiveDatabasePool
- TaskTokenRedisAdapter
- jira.py
- nightwatcher.py
- KnowledgeGraphStore
- ._create_system_review_event
- handlers_state.py
- archive_rebuild_cursor.py
- slack_iam_actions.py
- ArgoCDObserver
- TokenUsage
- JenkinsObserver
- llm_error_classifier.py
- build
- approval_blocks.py
- ._poll_issues
- JenkinsAdapter
- .poll_review_feedback_all_installations
- ColdReadTier
- NightwatcherObserver
- orbitalPhysics.ts
- PgEventArchiveRepository
- claude-guard.js
- cli-setup.js
- cortex-pulse-handler.ts
- PulseBatch
- ReflexSearcher
- state/__init__.py
- AsyncGitHubClient
- GitHubAppAuth
- SlackIamNotifier
- reconcile.py
- state.js
- topology_assembler.py
- slack_approvals.py
- archive_raw_sha1.py
- slack_iam_blocks.py
- EventType
- list_waiting_approval_events
- .list_observations
- catalog-skills.js
- JiraIncidentAdapter
- ._process_candidates
- archivist_worker.py
- ArchiveAlertEvaluator
- ObservationRepository
- cache.py
- ._send_turn_to_thread
- admit_slack_user
- RedisAuthzCache
- NeuronInfoPanel.tsx
- OIDCKeyAdapter
- JarvisPeerPort
- compress_contents
- maintainers.py
- MultiInstallationManager
- K8sNonceSecretAdapter
- JenkinsPlatformPort
- AgentSessionStore
- Aligner
- _clean_neuron_id
- generate_map.py
- ._connect
- handlers_planning.py
- ScheduleRepository
- ._poll_and_stage
- FilterRule
- ._extract_context_flags
- CacheControlController
- build_gate_context
- evaluate_gates
- ._run_clustering_agent
- IdleTimeoutManager
- usage-tracker.js
- has_unevaluated_close_blocker
- ._run_report_cart
- GitLabTokenAuth
- ._triage_and_build_evidence
- archive_worker_status.py
- extract_entities
- ._run_analysis_loop
- BrainLifecyclePort
- list_shifts
- ArchiveReportWriter
- adf_to_markdown
- subreaper.py
- ._detect_repetition_collapse
- update_notebook_note
- TimeKeeperObserver
- OIDCKeyPrewarmMiddleware
- rename_observation
- starterChips.ts
- dex_proxy
- handle_recall_pruned_turns
- delete_notebook_note
- delete_observation
- _walk_adf_mentions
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
1. `BlackboardState` - 384 edges
2. `Brain` - 184 edges
3. `ConversationTurn` - 164 edges
4. `PrincipalContext` - 155 edges
5. `EventDocument` - 143 edges
6. `EventRepository` - 109 edges
7. `ToolContext` - 104 edges
8. `GitHubPlatform` - 102 edges
9. `GateContext` - 100 edges
10. `is_tenancy_enforced()` - 91 edges

## Surprising Connections (you probably didn't know these)
- `DashboardWSAdapter` --uses--> `PrincipalContext`  [INFERRED]
  src/adapters/dashboard_ws.py → src/iam/models.py
- `Brain` --uses--> `PrincipalContext`  [INFERRED]
  src/agents/brain.py → src/iam/models.py
- `can_approve_event()` --uses--> `PrincipalContext`  [INFERRED]
  src/auth.py → src/iam/models.py
- `can_slack_user_mutate_event()` --uses--> `PrincipalContext`  [INFERRED]
  src/channels/slack_tenancy.py → src/iam/models.py
- `filter_slack_events_for_user()` --uses--> `PrincipalContext`  [INFERRED]
  src/channels/slack_tenancy.py → src/iam/models.py

## Import Cycles
- None detected.

## Communities (226 total, 85 thin omitted)

### Community 0 - "PrincipalContext"
Cohesion: 0.02
Nodes (89): require_authenticated_if_enabled(), get_archivist(), get_blackboard(), get_kg_store(), get_pulse_tracker(), extract_requested_scope(), PrincipalContext, scrub_kg_graph_for_tenant() (+81 more)

### Community 1 - "typing"
Cohesion: 0.02
Nodes (45): _annotation_replace(), _strip_pipeline_annotations(), _sanitize_lesson_text(), _get_static_maintainer_emails(), _clamp_confidence(), _env_flag(), _parse_job_metadata(), _prepare_console_tail() (+37 more)

### Community 3 - "is_tenancy_enforced"
Cohesion: 0.03
Nodes (67): _expired_principal(), _parse_ws_attachments(), _strip_expired_roles(), BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client() (+59 more)

### Community 4 - "Brain"
Cohesion: 0.02
Nodes (8): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), DispatchMeta, get_registry_and_bridge(), strip_binary_turn_payloads()

### Community 5 - "IAMError"
Cohesion: 0.04
Nodes (61): resolve_principal(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), invalidate_binding_cache(), shutdown_iam_lifespan() (+53 more)

### Community 6 - "queue.py"
Cohesion: 0.03
Nodes (71): resolve_lesson_source_team_id(), can_override_domain(), is_verified_global_task_token_for_event(), get_event_document(), report_tampering(), get_all_journal(), get_service_journal(), _acquire_hh_poll_lock() (+63 more)

### Community 7 - "GitLabPlatform"
Cohesion: 0.03
Nodes (8): _get_allowed_mention_authors(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int(), PlatformQueueItem, get_gitlab_auth()

### Community 8 - "GitHubPlatform"
Cohesion: 0.03
Nodes (6): _get_static_maintainer_emails(), GitHubPlatform, _add_fail(), _one(), _is_slash_command_only(), BoolOutcome

### Community 9 - "iam/models.py"
Cohesion: 0.04
Nodes (52): IAMInternalError, IdpManagedError, normalize_email(), TeamMembershipClaim, IAMDatabasePool, _init_conn(), GroupSyncSnapshot, validate_admin_demotion() (+44 more)

### Community 10 - "client.ts"
Cohesion: 0.04
Nodes (103): ApiError, applyLessons(), approveEvent(), bulkDeleteObservations(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge() (+95 more)

### Community 11 - "Headhunter"
Cohesion: 0.03
Nodes (15): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+7 more)

### Community 12 - "brain.py"
Cohesion: 0.03
Nodes (54): _batch_is_terminal_for_flush(), _buffer_recall_pulses(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx() (+46 more)

### Community 13 - "iam.ts"
Cohesion: 0.07
Nodes (93): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+85 more)

### Community 14 - "auth.py"
Cohesion: 0.05
Nodes (47): can_approve_event(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_auth_enabled(), is_valid_bff_token() (+39 more)

### Community 15 - "main.py"
Cohesion: 0.03
Nodes (43): _patch_enum_fields(), set_incident_options(), set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_aligner(), get_architect() (+35 more)

### Community 16 - "Archivist"
Cohesion: 0.04
Nodes (4): Archivist, _decode_cursor(), _encode_cursor(), VectorStore

### Community 17 - "EventEvidence"
Cohesion: 0.04
Nodes (25): generate_event_title(), get_adapter(), _get_semaphore(), spawn_event_namer_task(), get_user_from_slack(), build_onboarding_home_tab_view(), format_event_summary(), _process_decision() (+17 more)

### Community 18 - "EventRepository"
Cohesion: 0.02
Nodes (3): ApprovalCommitResult, ConversationMessage, EventRepository

### Community 19 - "ref_react"
Cohesion: 0.05
Nodes (74): getActiveEvents(), getAgents(), getEventDocument(), getWaitingApprovalEvents(), notifyOnboardingRequired(), AppConfig, ApprovalErrorKind, EventEvidence (+66 more)

### Community 20 - "prompt_sanitize.py"
Cohesion: 0.04
Nodes (40): _sanitize_inline_text(), _apply_sibling_signature(), build_function_response(), build_single_function_response(), extract_model_parts(), format_evidence_decay_reference(), _get_part_sig(), _is_empty_carrier_dict() (+32 more)

### Community 21 - "credentials.js"
Cohesion: 0.05
Nodes (81): removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), writeAgyMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto (+73 more)

### Community 22 - "WorkspaceInspector.tsx"
Cohesion: 0.04
Nodes (62): updateEventTitle(), CiContext, ConversationTurn, TokenUsageDict, AgentStreamCard(), AgentStreamCardProps, MessageCards(), ChatInput() (+54 more)

### Community 23 - "gemini_client.py"
Cohesion: 0.05
Nodes (26): build_extra_body(), is_unsupported_cache_control_error(), _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes() (+18 more)

### Community 24 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 25 - "blackboard.py"
Cohesion: 0.04
Nodes (33): AppNode, ApprovalResolution, ChatRequest, ChatResponse, CIAnalysis, EventInput, EventMetrics, EventStatus (+25 more)

### Community 26 - "DashboardWSAdapter"
Cohesion: 0.05
Nodes (7): _cache_gen(), DashboardWSAdapter, _is_jwt_expired(), _split_bindings(), WSClientSession, get_cached_bindings(), SlackAccessGate

### Community 27 - "IAMRepositoryPort"
Cohesion: 0.04
Nodes (11): MemoryOnboardingMixin, DecisionOutcome, AuthzCachePort, GroupProviderPort, IAMRepositoryPort, IamNotifierPort, AssistanceRequestRecord, JoinRequestRecord (+3 more)

### Community 28 - "IAMNotFoundError"
Cohesion: 0.06
Nodes (11): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, IAMNotFoundError, ResourceAlreadyBoundError, IamAuditRecord (+3 more)

### Community 29 - "archive_models.py"
Cohesion: 0.05
Nodes (19): keyset_rows(), OutageSwitch, ArchiveCorruptError, ArchiveUnavailableError, build_summary_json(), ColdLookupResult, _evidence(), InMemoryEventArchiveRepository (+11 more)

### Community 30 - "AgentRegistry"
Cohesion: 0.06
Nodes (12): AgentConnection, AgentRegistry, _handle_wake_register(), _build_prompt(), _check_security(), consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent() (+4 more)

### Community 31 - "state/ports.py"
Cohesion: 0.04
Nodes (8): Service, Snapshot, TicketNode, TopologySnapshot, get_topology(), list_services(), calculate_health_from_argocd(), TopologyRepository

### Community 32 - "EventSidebar.tsx"
Cohesion: 0.06
Nodes (64): getAlignerPending(), getHeadhunterPending(), getHeadhunterStatus(), getJenkinsPending(), headhunterItemAction(), HeadhunterItemActionPayload, HeadhunterTodo, Incident (+56 more)

### Community 33 - "App.tsx"
Cohesion: 0.05
Nodes (56): dismissProposals(), EnhancementProposal, getConfig(), getCurrentShift(), getHandoffReports(), getProposals(), getShiftDetail(), getShiftsList() (+48 more)

### Community 34 - "api/types.ts"
Cohesion: 0.04
Nodes (58): getFlowHistory(), getLlmTelemetry(), getTokenRollup(), AdminSource, Agent, AppNode, ApprovalEffect, ApprovalResolution (+50 more)

### Community 35 - "._process_with_llm"
Cohesion: 0.04
Nodes (10): _BatchContext, _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), _sanitize_error_text(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes() (+2 more)

### Community 36 - "useWorkspaceScope"
Cohesion: 0.07
Nodes (53): getEventObservations(), getEvents(), getFlowMetrics(), getGlobalObservations(), getGraphData(), getIncidents(), getJiraMissions(), getKargoStages() (+45 more)

### Community 37 - "EventHistory.tsx"
Cohesion: 0.07
Nodes (43): getReport(), getReports(), ReportFull, ReportMeta, DeferCountdownBar(), CompactCardStrip(), EventHistory(), TimeRange (+35 more)

### Community 40 - "archive_item.py"
Cohesion: 0.05
Nodes (12): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient(), ArchiveItemProcessor (+4 more)

### Community 41 - "ToolContext"
Cohesion: 0.06
Nodes (18): _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent() (+10 more)

### Community 42 - "TurnBubble.tsx"
Cohesion: 0.07
Nodes (46): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), submitFeedback(), MessageStatus, ApprovalResolvedSummary(), CollapsibleSection() (+38 more)

### Community 43 - "UserRecord"
Cohesion: 0.08
Nodes (21): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), register_onboarding_handlers(), _handle_view() (+13 more)

### Community 44 - "ArchiveTenantFilter"
Cohesion: 0.04
Nodes (11): PgReportArchiveRepository, ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email(), tenant_sql_args(), CortexRepository (+3 more)

### Community 45 - "ArchitectureGraph.tsx"
Cohesion: 0.05
Nodes (47): getClosedEvents(), ArchitectureEvent, ArgoCDOperation, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout() (+39 more)

### Community 46 - "cli-executor.js"
Cohesion: 0.07
Nodes (52): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+44 more)

### Community 47 - "ws-client.js"
Cohesion: 0.06
Nodes (50): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+42 more)

### Community 48 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 49 - "Any"
Cohesion: 0.05
Nodes (7): _filter_journal_entries_for_caller(), journal_event_ids(), prefetch_journal_stamps(), _match(), _is_valid_token_delta(), persist_hourly_token_usage_to_redis(), _sanitize_hourly_field_part()

### Community 50 - "agents/__init__.py"
Cohesion: 0.05
Nodes (8): Architect, AgentClient, Developer, __getattr__(), safe_execution(), wrapper(), SecurityError, SysAdmin

### Community 51 - "_run"
Cohesion: 0.08
Nodes (6): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 52 - "archive_sweeper.py"
Cohesion: 0.07
Nodes (11): memory_ratio(), MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), safe_doc_version(), relief_attempts(), ZsetKeysetCursor (+3 more)

### Community 53 - "fileAttachments.ts"
Cohesion: 0.06
Nodes (43): createChatEvent(), submitApprovalDecision(), ApprovalOption, DecisionPayload, TurnAttachment, ApprovalDecisionCard(), ErrState, Props (+35 more)

### Community 54 - "agent_ws_handler.py"
Cohesion: 0.08
Nodes (14): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _heartbeat() (+6 more)

### Community 55 - "VcsPlatformPort"
Cohesion: 0.05
Nodes (4): _get_canonical_or_alias(), PlatformSnapshot, VcsWorkItem, VcsPlatformPort

### Community 56 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 58 - "TokenMeter"
Cohesion: 0.05
Nodes (8): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), BoundedModelCounter, record_and_log_token_usage(), _sanitize_log_field(), TokenMeter, TokenUsageDict

### Community 59 - "handlers_integration.py"
Cohesion: 0.07
Nodes (23): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+15 more)

### Community 60 - "llm/__init__.py"
Cohesion: 0.06
Nodes (12): get_cache_control_controller(), get_cache_control_controller(), get_quota_tracker(), is_enmaas_enabled(), _parse_ceiling_ratio(), parse_tpm_limit(), QuotaPoolRegistry, reset_quota_registry() (+4 more)

### Community 61 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 62 - "GraphLoader.tsx"
Cohesion: 0.09
Nodes (37): evictLru(), KnowledgeNodeAttributes, rebuildMerge(), seedLastPulse(), GraphLoader(), GraphLoaderProps, writeNodePosition(), CortexView (+29 more)

### Community 64 - "flow_collector.py"
Cohesion: 0.07
Nodes (10): _aggregate_wip_by_team(), collect_redis_health(), default_redis_health(), FlowCollector, _norm_wip_team(), HourlyTokenRetryBuffer, ActiveEventMeta, count_interactive_sessions() (+2 more)

### Community 65 - "ephemeral_provisioner.py"
Cohesion: 0.07
Nodes (5): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 66 - "sanitize_untrusted_line"
Cohesion: 0.09
Nodes (20): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+12 more)

### Community 67 - "graphMerge.ts"
Cohesion: 0.09
Nodes (33): ActiveEvent, CognitiveTopologyResponse, CortexGraphProps, buildMergedGraphData(), computeActiveEventRadius(), EXEC_TYPES, formatCommunityLabel(), getNeuronColor() (+25 more)

### Community 68 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 69 - "EphemeralProvisioner"
Cohesion: 0.07
Nodes (4): RegNonceSecretPort, DispatchMetrics, EphemeralProvisioner, SpawnFailed

### Community 70 - "ClaudeAdapter"
Cohesion: 0.08
Nodes (7): estimate_content_tokens(), _walk(), ClaudeAdapter, FunctionCall, LLMChunk, LLMResponse, delta()

### Community 71 - "record_token_usage"
Cohesion: 0.09
Nodes (16): record_token_usage(), get_quota_registry(), acquire_raw_genai(), extract_genai_usage(), finalize_raw_genai(), _int_field(), record_raw_genai_post_hoc(), rollback_raw_genai() (+8 more)

### Community 72 - "._process_event_inner"
Cohesion: 0.05
Nodes (7): _compute_processed_up_to(), _has_non_user_turns(), _is_automated_nudge(), _is_participant_turn(), _is_seed_turn(), _is_steering_turn(), extract_jira_context()

### Community 73 - "headhunter.py"
Cohesion: 0.07
Nodes (6): HeadhunterCircuitBreaker, PlatformBreakerStatus, redact_error_text(), on_headhunter_done(), start_headhunter_task(), _safe_int()

### Community 74 - "EventDrillDown.tsx"
Cohesion: 0.11
Nodes (33): getEventPulses(), EventSource, TopologyEdge, TopologyNode, CortexInspectorRail(), CortexInspectorRailProps, InspectorRailTab, TABS (+25 more)

### Community 75 - ".start_event_loop"
Cohesion: 0.06
Nodes (5): get_infra_notify(), set_flow_collector(), _QueueEntry, StateWatcher, _Subscription

### Community 76 - "ConversationTurn"
Cohesion: 0.15
Nodes (27): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue() (+19 more)

### Community 77 - "CortexPage.tsx"
Cohesion: 0.12
Nodes (35): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getKnowledgeById(), getMemory(), TopologyCommunity, CortexPage(), EXEC_TYPES (+27 more)

### Community 78 - "formatter.py"
Cohesion: 0.08
Nodes (17): build_access_denied_home_view(), build_event_report_md(), build_home_tab_view(), _context_line(), create_feedback_block(), _format_attachments_summary(), format_plan_block(), format_task_card() (+9 more)

### Community 79 - "lifespan.py"
Cohesion: 0.09
Nodes (15): collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop(), init_iam_lifespan() (+7 more)

### Community 80 - "LiveAPIAdapter"
Cohesion: 0.08
Nodes (4): _build_skill_refs(), _is_private_event(), LiveAPIAdapter, strip_stabilization_wake_prefix()

### Community 81 - "CortexGraph.tsx"
Cohesion: 0.08
Nodes (16): SIGMA_SETTINGS, SIGMA_STYLE, DragAndEdgeHandler(), DragAndEdgeHandlerProps, probeWebGLAvailability(), isHidden(), MAX_REMOUNTS, RECOVERY_BACKOFF_MS (+8 more)

### Community 82 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 83 - "types.py"
Cohesion: 0.08
Nodes (15): _parse_priority_aging_sec(), Reservation, _stale_reservation_ttl_s(), derive_llm_priority(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), is_positive_finite_timeout() (+7 more)

### Community 84 - "ArchiveDatabasePool"
Cohesion: 0.08
Nodes (7): ArchiveBreaker, in_bulk_read(), is_soft_failure(), is_saturated(), ArchiveDatabasePool, conn_kwargs(), init_conn()

### Community 85 - "TaskTokenRedisAdapter"
Cohesion: 0.12
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 86 - "jira.py"
Cohesion: 0.13
Nodes (11): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+3 more)

### Community 87 - "nightwatcher.py"
Cohesion: 0.12
Nodes (16): PulseContext, ShiftIncident, ShiftInvestigation, execute_tool(), _handle_consult_deep_memory(), _handle_declare_clusters(), _handle_dispatch_investigation(), _handle_extend_incident() (+8 more)

### Community 88 - "KnowledgeGraphStore"
Cohesion: 0.15
Nodes (6): _acquire(), _acquire_public_slot(), _close_pool(), KnowledgeGraphStore, _resolve_kg_connect_args(), _with_timeout()

### Community 89 - "._create_system_review_event"
Cohesion: 0.10
Nodes (8): _find_wait_turn(), _format_event_summary_prefix(), _is_event_closed_or_missing(), _is_jarvis_visible(), _is_numeric_timestamp(), _normalize_status(), _resolve_user_wait_state(), BrainIntrospectionPort

### Community 90 - "handlers_state.py"
Cohesion: 0.09
Nodes (8): handle_classify_event(), handle_request_user_approval(), handle_wait_for_user(), IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort, ApprovalOption, synthesize_default_options()

### Community 91 - "archive_rebuild_cursor.py"
Cohesion: 0.13
Nodes (11): clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep(), next_outage_backoff(), parse_cursor() (+3 more)

### Community 92 - "slack_iam_actions.py"
Cohesion: 0.13
Nodes (12): register_iam_action_handlers(), _handle_action(), _resolve_and_submit(), classify_onboarding(), AdminGuardrailError, IAMDatabaseUnavailableError, decide_join_request_use_case(), resolve_assistance_use_case() (+4 more)

### Community 94 - "TokenUsage"
Cohesion: 0.13
Nodes (13): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), get_default_role_cli_map(), TokenUsage (+5 more)

### Community 96 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 97 - "build"
Cohesion: 0.10
Nodes (6): build(), is_archive_unavailable(), is_missing_schema(), missing_schema_sqlstate(), SchemaGuard, WorkerStatusReporter

### Community 98 - "approval_blocks.py"
Cohesion: 0.18
Nodes (15): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+7 more)

### Community 101 - ".poll_review_feedback_all_installations"
Cohesion: 0.09
Nodes (8): _bot_login(), _csv_env(), _consider(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins(), _review_trusted_associations()

### Community 102 - "ColdReadTier"
Cohesion: 0.13
Nodes (5): NegativeMissCache, cold_lookup(), ColdReadTier, _found(), is_valid_event_id()

### Community 103 - "NightwatcherObserver"
Cohesion: 0.13
Nodes (4): ShiftReport, _count_failed_clusters(), _env_int(), NightwatcherObserver

### Community 104 - "orbitalPhysics.ts"
Cohesion: 0.17
Nodes (21): CortexGraph(), PhysicsController(), seedWorldFromGraph(), MAX_ORBIT_DISCS, CommunitySeed, computeCommunityMotion(), computeNodeHome(), createPhysicsWorld() (+13 more)

### Community 105 - "PgEventArchiveRepository"
Cohesion: 0.18
Nodes (9): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+1 more)

### Community 106 - "claude-guard.js"
Cohesion: 0.14
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 107 - "cli-setup.js"
Cohesion: 0.13
Nodes (20): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+12 more)

### Community 108 - "cortex-pulse-handler.ts"
Cohesion: 0.14
Nodes (18): DEFAULT_TYPE_BUDGET, KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron(), randomKnowledgeRingPosition(), Pulse (+10 more)

### Community 109 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 111 - "state/__init__.py"
Cohesion: 0.14
Nodes (3): sanitize_redis_port(), get_redis(), RedisClient

### Community 112 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 115 - "reconcile.py"
Cohesion: 0.19
Nodes (9): _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main(), _parse_frontmatter() (+1 more)

### Community 116 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 117 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 118 - "slack_approvals.py"
Cohesion: 0.22
Nodes (10): extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error(), split_approval_value(), register_approval_handlers() (+2 more)

### Community 120 - "archive_raw_sha1.py"
Cohesion: 0.17
Nodes (8): canonical_digest(), stored_copy_matches(), _accepts_param(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1(), warm_copy_confirmed()

### Community 121 - "slack_iam_blocks.py"
Cohesion: 0.23
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 122 - "EventType"
Cohesion: 0.13
Nodes (3): ArchitectureEvent, EventType, MetricsRepository

### Community 123 - "list_waiting_approval_events"
Cohesion: 0.11
Nodes (8): _build_active_row(), _defer_timeline_fields(), _fetch_live_active_events(), _has_active_subscription(), list_active_events(), list_waiting_approval_events(), _serialize_evidence(), _serialize_summary_row()

### Community 125 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 126 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 127 - "._process_candidates"
Cohesion: 0.12
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 128 - "archivist_worker.py"
Cohesion: 0.17
Nodes (10): get_token_meter(), make_token_flusher(), _flush_tokens(), run_loop(), touch_health(), _loop(), main(), _parse_interval() (+2 more)

### Community 131 - "cache.py"
Cohesion: 0.27
Nodes (6): _needs_idp_upgrade(), deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal()

### Community 132 - "._send_turn_to_thread"
Cohesion: 0.14
Nodes (6): extract_tables(), _replace(), get_agent_notification_text(), get_turn_attachment_color(), _md_table_to_block_kit(), table_block_to_code_block()

### Community 133 - "admit_slack_user"
Cohesion: 0.18
Nodes (8): admit_slack_user(), _safe_stash(), _handle_open(), claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt()

### Community 135 - "NeuronInfoPanel.tsx"
Cohesion: 0.18
Nodes (11): asNumber(), asString(), asStringArray(), Badge(), colorForType(), describeNeuron(), FALLBACK_COLORS, Hdr() (+3 more)

### Community 139 - "compress_contents"
Cohesion: 0.16
Nodes (8): compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), format_prune_notice(), _is_event_state_msg(), _part_char_size(), prune_notice_count()

### Community 140 - "maintainers.py"
Cohesion: 0.20
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 142 - "K8sNonceSecretAdapter"
Cohesion: 0.21
Nodes (3): _event_label_value(), K8sNonceSecretAdapter, _secret_name()

### Community 143 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 144 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 146 - "_clean_neuron_id"
Cohesion: 0.17
Nodes (7): _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups()

### Community 148 - "generate_map.py"
Cohesion: 0.21
Nodes (6): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 150 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 154 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 156 - "build_gate_context"
Cohesion: 0.17
Nodes (5): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 157 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 159 - "._run_clustering_agent"
Cohesion: 0.15
Nodes (4): _sanitize_single_line(), _env_float(), _fallback_platform(), salvage_cluster_plan()

### Community 161 - "usage-tracker.js"
Cohesion: 0.26
Nodes (10): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+2 more)

### Community 163 - "has_unevaluated_close_blocker"
Cohesion: 0.20
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 164 - "._run_report_cart"
Cohesion: 0.18
Nodes (4): _describe_stream_timeout_failure(), build_extend_tool(), build_report_tool(), build_summary_tool()

### Community 169 - "archive_worker_status.py"
Cohesion: 0.42
Nodes (5): build_worker_status_payload(), _is_finite_num(), parse_worker_status(), sanitize_error_name(), publish_worker_status()

### Community 170 - "extract_entities"
Cohesion: 0.28
Nodes (6): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship

### Community 171 - "._run_analysis_loop"
Cohesion: 0.25
Nodes (3): _append_user_turn(), _finalize_analysis_handover(), get_phase_tools()

### Community 178 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 179 - "subreaper.py"
Cohesion: 0.38
Nodes (3): handler(), main(), setup_subreaper()

### Community 192 - "starterChips.ts"
Cohesion: 0.40
Nodes (3): STARTER_CHIPS, StarterChip, WorkspaceStarterChipsProps

### Community 194 - "handle_recall_pruned_turns"
Cohesion: 0.50
Nodes (3): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int()

## Knowledge Gaps
- **85 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `PrincipalContext`, `typing`, `is_tenancy_enforced`, `Brain`, `queue.py`, `brain.py`, `auth.py`, `main.py`, `EventEvidence`, `EventRepository`, `._validate_gitlab_ids`, `prompt_sanitize.py`, `ScheduleRepository`, `blackboard.py`, `DashboardWSAdapter`, `archive_models.py`, `state/ports.py`, `HeadhunterJira`, `EventDocument`, `archive_item.py`, `list_shifts`, `ArchiveReportWriter`, `Any`, `._update_event_vcs_context`, `archive_sweeper.py`, `agent_ws_handler.py`, `update_notebook_note`, `KargoObserver`, `rename_observation`, `BrainSkillLoader`, `flow_collector.py`, `._restage_pending_signal`, `._stage_pending_signal`, `._count_pending`, `._downsample_snapshots`, `record_token_usage`, `.is_github_pr_feedback_seen`, `headhunter.py`, `ConversationTurn`, `delete_notebook_note`, `delete_observation`, `.cleanup_stale_services`, `LiveAPIAdapter`, `._commit_pending_signal`, `._drain_pending`, `.drain_notes`, `.get_edge_metadata`, `jira.py`, `nightwatcher.py`, `handlers_state.py`, `build`, `ColdReadTier`, `NightwatcherObserver`, `PulseBatch`, `state/__init__.py`, `EventType`, `list_waiting_approval_events`, `.list_observations`?**
  _High betweenness centrality (0.111) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `PrincipalContext` be split into smaller, more focused modules?**
  _Cohesion score 0.020327498588368152 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `PrincipalContext`, `BlackboardState`, `is_tenancy_enforced`, `JarvisPeerPort`, `brain.py`, `main.py`, `AgentSessionStore`, `EventEvidence`, `prompt_sanitize.py`, `blackboard.py`, `._extract_context_flags`, `DashboardWSAdapter`, `AgentRegistry`, `IdleTimeoutManager`, `._process_with_llm`, `._resolve_llm_params`, `EventDocument`, `agents/__init__.py`, `._detect_repetition_collapse`, `ReconcileScheduler`, `BrainSkillLoader`, `flow_collector.py`, `._process_event_inner`, `.start_event_loop`, `ConversationTurn`, `PulseBatch`, `ReflexSearcher`, `EventType`?**
  _High betweenness centrality (0.052) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `typing` be split into smaller, more focused modules?**
  _Cohesion score 0.023739937445521202 - nodes in this community are weakly interconnected._
- **Why does `EventEvidence` connect `EventEvidence` to `typing`, `BlackboardState`, `is_tenancy_enforced`, `Brain`, `queue.py`, `GitLabPlatform`, `GitHubPlatform`, `brain.py`, `Archivist`, `Aligner`, `EventRepository`, `blackboard.py`, `DashboardWSAdapter`, `field_validator`, `state/ports.py`, `HeadhunterJira`, `._triage_and_build_evidence`, `._trigger_architect`, `.trigger_kargo_event`, `TimeKeeperObserver`, `sanitize_untrusted_line`, `LiveAPIAdapter`, `._create_system_review_event`, `JenkinsObserver`, `list_waiting_approval_events`?**
  _High betweenness centrality (0.037) - this node is a cross-community bridge._