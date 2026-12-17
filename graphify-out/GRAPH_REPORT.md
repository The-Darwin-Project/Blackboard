# Graph Report - Blackboard  (2026-12-17)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7983 nodes · 21676 edges · 203 communities (122 shown, 81 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1750 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `4e32d619`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- PrincipalContext
- queue.py
- Brain
- ConversationTurn
- iam/models.py
- EventSidebar.tsx
- brain.py
- main.py
- useCortexData.ts
- types.py
- GitHubPlatform
- cognitive_graph.py
- GitLabPlatform
- ReconcileScheduler
- client.ts
- dashboard_ws.py
- Headhunter
- LiveAPIAdapter
- iam.ts
- IAMDatabasePool
- credentials.js
- ref_react
- logging
- ._process_with_llm
- tool_gates.py
- IAMRepositoryPort
- EventRepository
- infer_tenant_stamp
- EventChatPanel.tsx
- Archivist
- IAMNotFoundError
- WorkspaceInspector.tsx
- dataclasses
- headhunter.py
- fileAttachments.ts
- ArchitectureGraph.tsx
- blackboard.py
- ws-client.js
- TurnBubble.tsx
- App.tsx
- jenkins-mcp.js
- cli-executor.js
- nightwatcher_tools.py
- Any
- ephemeral_provisioner.py
- AgentRegistry
- Aligner
- VcsPlatformPort
- KnowledgeGraphStore
- sidebarMenus.tsx
- _BrainToolContext
- KargoObserver
- record_token_usage
- live_api_adapter.py
- agent_ws_handler.py
- EventEvidence
- formatter.py
- prompt_sanitize.py
- storage-recycler.js
- SlackChannel
- typing
- reconcile.py
- archive_pool.py
- archive_repo_memory.py
- archive_consumer.py
- EscalationRepository
- slack_iam_blocks.py
- TaskTokenRedisAdapter
- ._poll_pr_feedback
- _run
- slack.py
- jenkins_observer.py
- cache.py
- state/ports.py
- useTimeKeeper.ts
- StreamGrid.tsx
- QuotaTracker
- TokenMeter
- ObservationRepository
- NightwatcherObserver
- state/__init__.py
- EphemeralProvisioner
- approval_blocks.py
- JenkinsObserver
- VectorStore
- BrainSkillLoader
- TeamRecord
- archive_models.py
- vcs_approval.py
- llm_error_classifier.py
- cli-setup.js
- utils/__init__.py
- SlackAccessGate
- archive_repo_pg.py
- JenkinsAdapter
- ArgoCDObserver
- TokenUtilizationPage.tsx
- list_missions
- build_onboarding_cta_blocks
- update_schedule
- ColdLookupStatus
- ZsetKeysetCursor
- GitHubAppAuth
- tenant_tail.py
- archive_rebuild.py
- claude-guard.js
- state.js
- AgentSessionStore
- ReflexSearcher
- slack_approvals.py
- topology_assembler.py
- HeadhunterJira
- d8_task_token.py
- archive_item.py
- archive_relief.py
- catalog-skills.js
- re
- JiraIncidentAdapter
- archive_errors.py
- schema.py
- event_namer.py
- OIDCKeyAdapter
- ScheduleRepository
- BrainLifecyclePort
- ._discover
- ._process_candidates
- EventType
- ScheduleCreateRequest
- _report_filters
- AsyncGitHubClient
- MultiInstallationManager
- _batch_is_terminal_for_flush
- evaluate_gates
- IncidentAdapterPort
- IdleTimeoutManager
- archive_sweeper.py
- JenkinsPlatformPort
- has_unevaluated_close_blocker
- usage-tracker.js
- GitLabTokenAuth
- ._post_agent_recall
- JarvisPeerPort
- resolve_ca_bundle
- ._triage_and_build_evidence
- BrainIntrospectionPort
- InMemoryEventArchiveRepository
- .get_graph_data
- SchemaGuard
- oidc_prewarm.py
- resolve_event_domain
- _get_canonical_or_alias
- FlowSnapshot
- ArchiveReportWriter
- _handle_rate_limit
- ConversationMessage
- TimeKeeperObserver
- adf_to_markdown
- .has_reeval_signal
- update_notebook_note
- llm_stats
- archive_pool_config.py
- io
- .request_stabilization_watch
- list_incidents
- dex_proxy
- submit_feedback
- refine_instructions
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
1. `BlackboardState` - 392 edges
2. `Brain` - 182 edges
3. `ConversationTurn` - 164 edges
4. `PrincipalContext` - 153 edges
5. `EventDocument` - 137 edges
6. `ToolContext` - 104 edges
7. `GitHubPlatform` - 102 edges
8. `EventRepository` - 102 edges
9. `GateContext` - 100 edges
10. `Headhunter` - 89 edges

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

## Communities (203 total, 81 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (13): delete_notebook_note(), get_event_observations(), get_global_observations(), delete_observation(), rename_observation(), get_report(), get_current_shift(), get_shift_detail() (+5 more)

### Community 1 - "PrincipalContext"
Cohesion: 0.03
Nodes (86): register_iam_action_handlers(), _handle_action(), _resolve_and_submit(), classify_onboarding(), is_effective_iam_active(), require_iam_enabled(), require_platform_admin(), _BindingSnapshot (+78 more)

### Community 2 - "queue.py"
Cohesion: 0.02
Nodes (105): get_token_meter(), can_approve_event(), can_override_domain(), can_rename_event(), _normalize_email(), resolve_approval_identity(), get_archivist(), get_brain() (+97 more)

### Community 3 - "Brain"
Cohesion: 0.02
Nodes (10): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _is_participant_turn(), DispatchMeta (+2 more)

### Community 4 - "ConversationTurn"
Cohesion: 0.04
Nodes (73): emit_tool_result(), _coerce_turn_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_recall_pruned_turns(), _parse_turn_int(), _consecutive_tpm_defers() (+65 more)

### Community 5 - "iam/models.py"
Cohesion: 0.04
Nodes (49): _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_auth_enabled(), is_valid_bff_token(), require_auth(), require_authenticated_if_enabled() (+41 more)

### Community 6 - "EventSidebar.tsx"
Cohesion: 0.04
Nodes (121): getActiveEvents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getEventObservations(), getEvents(), getGlobalObservations(), getGraphData() (+113 more)

### Community 7 - "brain.py"
Cohesion: 0.03
Nodes (61): _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _close_unanswered_fc(), _collect_turn_overlay_part() (+53 more)

### Community 8 - "main.py"
Cohesion: 0.02
Nodes (45): Architect, AgentClient, Developer, _check_security(), __getattr__(), _patch_enum_fields(), set_incident_options(), safe_execution() (+37 more)

### Community 9 - "useCortexData.ts"
Cohesion: 0.03
Nodes (121): getCognitiveGraph(), getCortexActivity(), getEventPulses(), getKGServiceDetail(), getKGServices(), getKGStats(), getKnowledgeById(), getMemory() (+113 more)

### Community 10 - "types.py"
Cohesion: 0.03
Nodes (40): estimate_content_tokens(), _walk(), ClaudeAdapter, _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part() (+32 more)

### Community 11 - "GitHubPlatform"
Cohesion: 0.02
Nodes (6): _get_static_maintainer_emails(), GitHubPlatform, _add_fail(), _poll_one(), _poll_one(), BoolOutcome

### Community 12 - "cognitive_graph.py"
Cohesion: 0.03
Nodes (52): get_kg_store(), get_pulse_tracker(), resolve_automated_stamp(), task_token_allows_private_event(), list_agents(), scrub_kg_graph_for_tenant(), dismiss_proposals(), DismissRequest (+44 more)

### Community 13 - "GitLabPlatform"
Cohesion: 0.04
Nodes (6): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _valid_positive_int()

### Community 14 - "ReconcileScheduler"
Cohesion: 0.03
Nodes (17): collect_redis_health(), FlowCollector, FairQueue, ReconcileScheduler, Trigger, GitHubPrRef, GitHubRunRef, GitLabMrRef (+9 more)

### Community 15 - "client.ts"
Cohesion: 0.03
Nodes (103): ApiError, ExtractedCorrection, ExtractedLesson, ExtractionResult, getCurrentShift(), getService(), getShiftDetail(), getShiftsList() (+95 more)

### Community 16 - "dashboard_ws.py"
Cohesion: 0.05
Nodes (32): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), _strip_expired_roles(), can_append_message() (+24 more)

### Community 17 - "Headhunter"
Cohesion: 0.04
Nodes (13): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+5 more)

### Community 18 - "LiveAPIAdapter"
Cohesion: 0.03
Nodes (3): _is_event_closed_or_missing(), _is_private_event(), LiveAPIAdapter

### Community 19 - "iam.ts"
Cohesion: 0.08
Nodes (81): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+73 more)

### Community 20 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (46): IAMDatabaseUnavailableError, TeamMembershipClaim, IAMDatabasePool, _init_conn(), UserRecord, append_audit_log(), count_pending_inbox(), list_audit_log() (+38 more)

### Community 21 - "credentials.js"
Cohesion: 0.05
Nodes (78): removeAgyMcpServer(), removeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner() (+70 more)

### Community 22 - "ref_react"
Cohesion: 0.05
Nodes (74): applyLessons(), approveEvent(), bulkDeleteObservations(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson() (+66 more)

### Community 23 - "logging"
Cohesion: 0.04
Nodes (24): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled(), parse_tpm_limit() (+16 more)

### Community 24 - "._process_with_llm"
Cohesion: 0.03
Nodes (11): _BatchContext, compute_dispatch_backpressure(), ContextFlags, RepetitionCollapse, _retry_backoff_delay(), _safe_int_env(), build_global_core_si(), canonical_wire_tools() (+3 more)

### Community 25 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 26 - "IAMRepositoryPort"
Cohesion: 0.04
Nodes (13): DecisionOutcome, AuthzCachePort, GroupProviderPort, IAMRepositoryPort, IamNotifierPort, IAMOnboardingPort, AssistanceRequestRecord, JoinRequestRecord (+5 more)

### Community 28 - "infer_tenant_stamp"
Cohesion: 0.06
Nodes (30): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, _degraded_allowed(), resolve_slack_followup_stamp() (+22 more)

### Community 29 - "EventChatPanel.tsx"
Cohesion: 0.06
Nodes (49): getReport(), getReports(), ReportFull, ReportMeta, DeferCountdownBar(), CompactCardStrip(), EventHistory(), TimeRange (+41 more)

### Community 31 - "IAMNotFoundError"
Cohesion: 0.06
Nodes (14): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, IAMNotFoundError, ResourceAlreadyBoundError, IamAuditRecord (+6 more)

### Community 32 - "WorkspaceInspector.tsx"
Cohesion: 0.06
Nodes (59): ConversationTurn, TokenUsageDict, AgentStreamCard(), AgentStreamCardProps, MessageCards(), BORDER_COLOR, PlanProgress(), PlanProgressProps (+51 more)

### Community 33 - "dataclasses"
Cohesion: 0.06
Nodes (17): parse_onboarding_view_state(), register_onboarding_handlers(), _handle_view(), MemoryOnboardingMixin, AdminGuardrailError, DuplicatePendingRequestError, IAMValidationError, normalize_vcs_username() (+9 more)

### Community 34 - "headhunter.py"
Cohesion: 0.04
Nodes (12): _iso(), _parse_ts_epoch(), HeadhunterCircuitBreaker, PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot, on_headhunter_done(), _raise_if_systemic_failure() (+4 more)

### Community 35 - "fileAttachments.ts"
Cohesion: 0.05
Nodes (53): createChatEvent(), TurnAttachment, ApprovalWriteInBox(), Props, AttachmentTray(), AttachmentTrayProps, formatBytes(), ChatInput() (+45 more)

### Community 36 - "ArchitectureGraph.tsx"
Cohesion: 0.05
Nodes (54): ArchitectureEvent, ArgoCDOperation, GraphResponse, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout() (+46 more)

### Community 37 - "blackboard.py"
Cohesion: 0.05
Nodes (28): AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ChatRequest, ChatResponse, CIAnalysis, EventInput (+20 more)

### Community 38 - "ws-client.js"
Cohesion: 0.06
Nodes (51): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+43 more)

### Community 39 - "TurnBubble.tsx"
Cohesion: 0.07
Nodes (46): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), submitFeedback(), ApprovalResolution, MessageStatus, ApprovalResolvedSummary() (+38 more)

### Community 40 - "App.tsx"
Cohesion: 0.06
Nodes (48): dismissProposals(), EnhancementProposal, getConfig(), getHandoffReports(), getProposals(), getWSAuthFailureCallback(), HandoffReport, setOnOnboardingRequired() (+40 more)

### Community 41 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 42 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 43 - "nightwatcher_tools.py"
Cohesion: 0.06
Nodes (27): ShiftIncident, ShiftInvestigation, build_manifest_table(), build_report_iteration_prompt(), build_summary_prompt(), build_system_prompt(), extract_event_links(), extract_full_links() (+19 more)

### Community 44 - "Any"
Cohesion: 0.07
Nodes (16): get_user_from_slack(), _process_decision(), admit_slack_user(), _safe_stash(), handle_app_mention(), handle_approve(), handle_approve_sha(), handle_create_event_modal() (+8 more)

### Community 45 - "ephemeral_provisioner.py"
Cohesion: 0.05
Nodes (7): RegNonceSecretPort, KubernetesSpawnHealthAdapter, _PodHealthState, DispatchMetrics, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 46 - "AgentRegistry"
Cohesion: 0.08
Nodes (7): AgentConnection, AgentRegistry, _build_prompt(), consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent(), send_cancel()

### Community 48 - "VcsPlatformPort"
Cohesion: 0.05
Nodes (3): HeadhunterOperationError, VcsWorkItem, VcsPlatformPort

### Community 49 - "KnowledgeGraphStore"
Cohesion: 0.08
Nodes (12): _format_graph_context(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _loop(), touch_health(), _acquire() (+4 more)

### Community 50 - "sidebarMenus.tsx"
Cohesion: 0.07
Nodes (47): headhunterItemAction(), HeadhunterTodo, Incident, resetHeadhunterBreaker(), triggerHeadhunterPoll(), CiContext, JenkinsPendingItem, JiraMission (+39 more)

### Community 52 - "KargoObserver"
Cohesion: 0.09
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 53 - "record_token_usage"
Cohesion: 0.08
Nodes (22): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, record_token_usage(), get_quota_registry() (+14 more)

### Community 54 - "live_api_adapter.py"
Cohesion: 0.06
Nodes (9): _build_skill_refs(), resolve_lesson_source_team_id(), Pulse, PulseBatch, PulseContext, PulsePort, PulseObserver, PulseTracker (+1 more)

### Community 55 - "agent_ws_handler.py"
Cohesion: 0.09
Nodes (15): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+7 more)

### Community 56 - "EventEvidence"
Cohesion: 0.08
Nodes (19): _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block(), build_operational_briefing(), _build_related_block() (+11 more)

### Community 57 - "formatter.py"
Cohesion: 0.07
Nodes (19): build_access_denied_home_view(), build_event_report_md(), build_home_tab_view(), _context_line(), create_feedback_block(), _replace(), _format_attachments_summary(), format_event_summary() (+11 more)

### Community 58 - "prompt_sanitize.py"
Cohesion: 0.07
Nodes (18): _clean_lines(), format_event_state_tail(), _safe_int(), _sanitize_recalled(), _format_bounded_journal(), handle_lookup_journal(), _safe_seconds(), derive_llm_priority() (+10 more)

### Community 59 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 60 - "SlackChannel"
Cohesion: 0.07
Nodes (4): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel

### Community 61 - "typing"
Cohesion: 0.08
Nodes (8): create_adapter(), _aggregate_wip_by_team(), _norm_wip_team(), ActiveEventMeta, count_interactive_sessions(), fetch_active_events_meta(), is_automated_wip_event(), extract_jira_context()

### Community 62 - "reconcile.py"
Cohesion: 0.09
Nodes (18): handler(), main(), setup_subreaper(), _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown() (+10 more)

### Community 63 - "archive_pool.py"
Cohesion: 0.09
Nodes (8): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveUnavailableError, is_archive_unavailable(), is_missing_schema(), is_saturated(), ArchiveDatabasePool

### Community 64 - "archive_repo_memory.py"
Cohesion: 0.09
Nodes (12): keyset_rows(), OutageSwitch, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key(), sanitize_archive_payload(), sanitize_text() (+4 more)

### Community 65 - "archive_consumer.py"
Cohesion: 0.07
Nodes (7): Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, ArchiveItemProcessor, cold_tier_ready()

### Community 66 - "EscalationRepository"
Cohesion: 0.06
Nodes (5): PgReportArchiveRepository, ArchiveTenantFilter, tenant_sql_args(), EscalationRepository, EventArchiveRepository

### Community 67 - "slack_iam_blocks.py"
Cohesion: 0.12
Nodes (9): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note() (+1 more)

### Community 68 - "TaskTokenRedisAdapter"
Cohesion: 0.12
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 69 - "._poll_pr_feedback"
Cohesion: 0.07
Nodes (9): _bot_login(), _csv_env(), _consider(), _one(), _is_slash_command_only(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 71 - "slack.py"
Cohesion: 0.08
Nodes (12): build_onboarding_home_tab_view(), table_block_to_code_block(), _PlanDecision, handle_app_home_opened(), claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done() (+4 more)

### Community 72 - "jenkins_observer.py"
Cohesion: 0.09
Nodes (14): _annotation_replace(), _strip_pipeline_annotations(), ViewScanResult, _clamp_confidence(), _env_flag(), _parse_job_metadata(), _prepare_console_tail(), _redact_match() (+6 more)

### Community 73 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 74 - "state/ports.py"
Cohesion: 0.07
Nodes (5): GraphResponse, Service, Snapshot, TopologySnapshot, TopologyRepository

### Community 75 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (23): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+15 more)

### Community 76 - "StreamGrid.tsx"
Cohesion: 0.11
Nodes (27): getFlowMetrics(), FlowMetrics, Dashboard(), FlowHealthWidget(), queueColor(), wipColor(), GridTile(), GridTileProps (+19 more)

### Community 77 - "QuotaTracker"
Cohesion: 0.08
Nodes (7): get_quota_tracker(), _parse_ceiling_ratio(), QuotaPoolRegistry, _parse_priority_aging_sec(), QuotaExhaustedError, QuotaTracker, RequestExceedsBurstError

### Community 78 - "TokenMeter"
Cohesion: 0.08
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 79 - "ObservationRepository"
Cohesion: 0.06
Nodes (3): CortexRepository, ObservationRepository, ReportArchiveRepository

### Community 80 - "NightwatcherObserver"
Cohesion: 0.11
Nodes (6): ShiftReport, _append_user_turn(), _env_float(), _env_int(), NightwatcherObserver, _finalize_analysis_handover()

### Community 81 - "state/__init__.py"
Cohesion: 0.10
Nodes (3): sanitize_redis_port(), get_redis(), RedisClient

### Community 83 - "approval_blocks.py"
Cohesion: 0.17
Nodes (16): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+8 more)

### Community 85 - "VectorStore"
Cohesion: 0.10
Nodes (3): _decode_cursor(), _encode_cursor(), VectorStore

### Community 87 - "TeamRecord"
Cohesion: 0.11
Nodes (9): collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop(), init_iam_lifespan() (+1 more)

### Community 88 - "archive_models.py"
Cohesion: 0.13
Nodes (10): canonical_digest(), stored_copy_matches(), _as_dict(), build_summary_json(), dedup_turn_images(), _evidence(), _first_image_index(), has_binary_payloads() (+2 more)

### Community 89 - "vcs_approval.py"
Cohesion: 0.13
Nodes (13): get_gitlab_auth(), normalize_gitlab_host(), ApprovalDriftResult, _effective_gitlab_context(), _effective_kargo_context(), extract_context_head_sha(), _gitlab_ctx_matches_mr_url(), is_stale_verification_gitlab_mirror() (+5 more)

### Community 90 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 91 - "cli-setup.js"
Cohesion: 0.12
Nodes (24): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+16 more)

### Community 92 - "utils/__init__.py"
Cohesion: 0.11
Nodes (10): _resolve_maintainer_enum(), _esc(), _esc_join(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails() (+2 more)

### Community 94 - "archive_repo_pg.py"
Cohesion: 0.09
Nodes (4): ArchiveCorruptError, PgEventArchiveRepository, ensure_schema(), tenant_predicate_sql()

### Community 97 - "TokenUtilizationPage.tsx"
Cohesion: 0.19
Nodes (18): getFlowHistory(), getLlmTelemetry(), FlowSnapshot, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES, SparkCard(), SparkCardProps (+10 more)

### Community 98 - "list_missions"
Cohesion: 0.13
Nodes (10): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+2 more)

### Community 99 - "build_onboarding_cta_blocks"
Cohesion: 0.14
Nodes (6): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt(), _refresh_home()

### Community 100 - "update_schedule"
Cohesion: 0.09
Nodes (5): delete_schedule(), get_schedule(), list_schedules(), toggle_schedule(), update_schedule()

### Community 101 - "ColdLookupStatus"
Cohesion: 0.15
Nodes (9): cold_lookup(), _found(), is_valid_event_id(), journal_event_ids(), lookup_event(), prefetch_journal_stamps(), _uses_tri_state(), ColdLookupResult (+1 more)

### Community 102 - "ZsetKeysetCursor"
Cohesion: 0.13
Nodes (4): ZsetKeysetCursor, _missing(), trim_index(), ArchiveBackfillSweeper

### Community 103 - "GitHubAppAuth"
Cohesion: 0.12
Nodes (3): _find_pem_file(), get_github_auth(), GitHubAppAuth

### Community 104 - "tenant_tail.py"
Cohesion: 0.14
Nodes (9): _filter_journal_entries_for_caller(), can_cross_event_mutate(), _check_cross_event(), _clean_part(), event_session_tenant_kwargs(), _event_source(), format_tenant_overlay(), is_cross_event_visible() (+1 more)

### Community 105 - "archive_rebuild.py"
Cohesion: 0.15
Nodes (6): clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, _one(), rebuild_streams()

### Community 106 - "claude-guard.js"
Cohesion: 0.15
Nodes (16): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+8 more)

### Community 107 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 108 - "AgentSessionStore"
Cohesion: 0.16
Nodes (7): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), agent_ws_endpoint(), websocket_endpoint()

### Community 110 - "slack_approvals.py"
Cohesion: 0.22
Nodes (10): extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error(), split_approval_value(), register_approval_handlers() (+2 more)

### Community 111 - "topology_assembler.py"
Cohesion: 0.27
Nodes (12): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons(), _ingest_memories() (+4 more)

### Community 113 - "d8_task_token.py"
Cohesion: 0.15
Nodes (7): _build_principal(), extract_task_token(), is_verified_global_task_token_for_event(), reset_task_token_missing_counts(), resolve_task_caller(), TaskTokenResolution, TaskTokenClaims

### Community 114 - "archive_item.py"
Cohesion: 0.18
Nodes (7): ItemResult, _accepts_raw_sha1(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1(), warm_copy_confirmed()

### Community 115 - "archive_relief.py"
Cohesion: 0.15
Nodes (4): IntervalGate, memory_ratio(), MemoryRelief, relief_attempts()

### Community 116 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 117 - "re"
Cohesion: 0.18
Nodes (3): _event_label_value(), K8sNonceSecretAdapter, _secret_name()

### Community 118 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 120 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 121 - "event_namer.py"
Cohesion: 0.16
Nodes (5): generate_event_title(), get_adapter(), _get_semaphore(), spawn_event_namer_task(), sanitize_title()

### Community 127 - "._process_candidates"
Cohesion: 0.13
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 128 - "EventType"
Cohesion: 0.17
Nodes (3): ArchitectureEvent, EventType, MetricsRepository

### Community 130 - "_report_filters"
Cohesion: 0.18
Nodes (7): list_reports(), _report_filters(), _report_predicate(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa()

### Community 134 - "_batch_is_terminal_for_flush"
Cohesion: 0.15
Nodes (7): _batch_is_terminal_for_flush(), _is_close_phase_fc(), _wait_for_user_admissible(), can_transition_to_close(), build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len()

### Community 135 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 136 - "IncidentAdapterPort"
Cohesion: 0.15
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 138 - "archive_sweeper.py"
Cohesion: 0.24
Nodes (3): cheap_candidates(), fetch_docs(), _get_many()

### Community 139 - "JenkinsPlatformPort"
Cohesion: 0.17
Nodes (3): BuildDetails, JenkinsPlatformPort, JobRunState

### Community 141 - "has_unevaluated_close_blocker"
Cohesion: 0.20
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 142 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 146 - "resolve_ca_bundle"
Cohesion: 0.20
Nodes (3): get_installation_manager(), resolve_ca_bundle(), _resolve_github_head()

### Community 157 - "_handle_rate_limit"
Cohesion: 0.28
Nodes (3): _handle_rate_limit(), parse_github_next_link(), _safe_parse_int()

### Community 161 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 167 - "archive_pool_config.py"
Cohesion: 0.38
Nodes (3): conn_kwargs(), init_conn(), resolve_dsn()

## Knowledge Gaps
- **81 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `EventType`, `queue.py`, `Brain`, `ConversationTurn`, `iam/models.py`, `_report_filters`, `brain.py`, `main.py`, `archive_sweeper.py`, `cognitive_graph.py`, `dashboard_ws.py`, `LiveAPIAdapter`, `.get_graph_data`, `logging`, `FlowSnapshot`, `ArchiveReportWriter`, `infer_tenant_stamp`, `ConversationMessage`, `headhunter.py`, `update_notebook_note`, `blackboard.py`, `nightwatcher_tools.py`, `submit_feedback`, `KargoObserver`, `record_token_usage`, `live_api_adapter.py`, `agent_ws_handler.py`, `EventEvidence`, `prompt_sanitize.py`, `typing`, `archive_consumer.py`, `slack.py`, `jenkins_observer.py`, `state/ports.py`, `NightwatcherObserver`, `state/__init__.py`, `BrainSkillLoader`, `list_missions`, `update_schedule`, `ColdLookupStatus`, `ZsetKeysetCursor`, `tenant_tail.py`, `archive_rebuild.py`, `HeadhunterJira`, `archive_item.py`, `archive_relief.py`, `archive_errors.py`, `event_namer.py`, `ScheduleRepository`?**
  _High betweenness centrality (0.149) - this node is a cross-community bridge._
- **Are the 111 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 111 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.006862868931834449 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `queue.py`, `Brain`, `iam/models.py`, `brain.py`, `GitHubPlatform`, `GitLabPlatform`, `dashboard_ws.py`, `LiveAPIAdapter`, `._process_with_llm`, `EventRepository`, `infer_tenant_stamp`, `headhunter.py`, `blackboard.py`, `Any`, `Aligner`, `live_api_adapter.py`, `formatter.py`, `prompt_sanitize.py`, `SlackChannel`, `typing`, `._poll_pr_feedback`, `slack.py`, `state/ports.py`, `state/__init__.py`, `approval_blocks.py`, `BrainLifecyclePort`?**
  _High betweenness centrality (0.048) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `PrincipalContext` be split into smaller, more focused modules?**
  _Cohesion score 0.027051895472948104 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `PrincipalContext`, `queue.py`, `EventType`, `ConversationTurn`, `brain.py`, `main.py`, `IdleTimeoutManager`, `ReconcileScheduler`, `dashboard_ws.py`, `._post_agent_recall`, `JarvisPeerPort`, `._process_with_llm`, `infer_tenant_stamp`, `blackboard.py`, `.set_headhunter_close_signal`, `live_api_adapter.py`, `EventEvidence`, `slack.py`, `BrainSkillLoader`, `utils/__init__.py`, `AgentSessionStore`, `ReflexSearcher`, `BrainLifecyclePort`?**
  _High betweenness centrality (0.046) - this node is a cross-community bridge._