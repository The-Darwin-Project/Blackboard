# Graph Report - Blackboard  (2026-12-14)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7314 nodes · 19665 edges · 239 communities (120 shown, 119 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1587 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `547230ec`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- queue.py
- typing
- PrincipalContext
- ConversationTurn
- brain.py
- client.ts
- main.py
- auth.py
- src/models.py
- WorkspaceInspector.tsx
- iam.ts
- OpsStateContext.tsx
- Headhunter
- IAMDatabasePool
- App.tsx
- Brain
- ._run_agent_task
- tool_gates.py
- api/types.ts
- vcs_approval.py
- EventRepository
- GitLabPlatform
- EventDocument
- GitHubPlatform
- ref_react
- ReconcileScheduler
- iam/models.py
- jenkins-mcp.js
- TurnBubble.tsx
- EventHistory.tsx
- IAMNotFoundError
- IAMRepositoryPort
- cli-executor.js
- UserRecord
- EventSidebar.tsx
- ._process_with_llm
- handlers_integration.py
- GeminiAdapter
- credentials.js
- ._ensure_initialized
- _BrainToolContext
- nightwatcher_tools.py
- http-handler.js
- observations_mgmt.py
- KargoObserver
- llm/__init__.py
- dispatch.py
- DashboardWSAdapter
- types.py
- dashboard_ws.py
- get_quota_registry
- ArchitectureGraph.tsx
- SlackChannel
- storage-recycler.js
- formatter.py
- Archivist
- sanitize_untrusted_line
- infer_tenant_stamp
- ws-client.js
- VcsPlatformPort
- Any
- routes/timekeeper.py
- useTimeKeeper.ts
- TokenMeter
- _run
- cache.py
- ClaudeAdapter
- StateWatcher
- VcsContext
- NightwatcherObserver
- fileAttachments.ts
- CortexGraph.tsx
- ._poll_pr_feedback
- .poll_work_items
- slack_approvals.py
- KnowledgeGraphStore
- BoolOutcome
- HeadhunterCircuitBreaker
- SlackAccessGate
- useCortexData.ts
- server.js
- agents/__init__.py
- llm_error_classifier.py
- LiveAPIAdapter
- slack_iam_actions.py
- TopologyRepository
- JenkinsAdapter
- BrainSkillLoader
- JenkinsObserver
- jira.py
- ArgoCDObserver
- OperationTimeline.tsx
- reconcile.py
- classify_onboarding
- claude-guard.js
- dispatch_to_agent
- ._connect
- AgentRegistry
- .create_platform_event
- resolve_slack_principal
- PulseBatch
- AsyncGitHubClient
- GitHubAppAuth
- binding_resolver.py
- IdleTimeoutManager
- EphemeralProvisioner
- .fetch_context
- ._handle_tool_call
- ws_tenancy.py
- ReflexSearcher
- catalog-skills.js
- JiraIncidentAdapter
- JarvisPeerPort
- SlackIamNotifier
- schema.py
- ObservationRepository
- ShiftsPage.tsx
- slack_iam_blocks.py
- EscalationRepository
- cortex/types.ts
- slack_signing.py
- OIDCKeyAdapter
- agent_websocket_handler
- BrainIntrospectionPort
- ._ingest_slash
- list_reports
- MultiInstallationManager
- CortexDevPage.tsx
- JenkinsPlatformPort
- KubernetesSpawnHealthAdapter
- Aligner
- ._discover
- graph_recall.py
- HeadhunterJira
- ._process_candidates
- ScheduleRepository
- EventDrillDown.tsx
- spawn_event_namer_task
- ._poll_and_stage
- FilterRule
- evaluate_gates
- IncidentAdapterPort
- usage-tracker.js
- generate_map.py
- ._drain_once
- CortexLiveFeed.tsx
- ._shed_context_for_quota
- ._latest_bot_comment
- GitLabTokenAuth
- cortex-constants.ts
- NeuronInfoPanel.tsx
- ._run_clustering_agent
- SecurityError
- ._extract_context_flags
- ._post_agent_recall
- ._triage_and_build_evidence
- knowledge_graph_api.py
- routes/kargo.py
- HeadhunterItemActionRequest
- state.js
- process-group.js
- oidc_prewarm.py
- SpawnPollResult
- ._create_system_review_event
- ._evaluate_health
- Pulse
- ConversationMessage
- TimeKeeperObserver
- CortexRepository
- adf_to_markdown
- subreaper.py
- ._detect_repetition_collapse
- LLMResponse
- llm_stats
- DispatchMetrics
- _append_user_turn
- build_gate_context
- is_jarvis_acknowledgment
- SpawnStatus
- get_event_flow
- ._wait_for_registration
- dismiss_proposals
- submit_feedback
- ._current_binding_maps
- _NoAliasSafeLoader
- estimate_content_tokens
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
- _pred_unevaluated_close
- _tools_wait_loop

## God Nodes (most connected - your core abstractions)
1. `BlackboardState` - 351 edges
2. `Brain` - 179 edges
3. `ConversationTurn` - 159 edges
4. `PrincipalContext` - 147 edges
5. `EventDocument` - 110 edges
6. `ToolContext` - 103 edges
7. `GitHubPlatform` - 102 edges
8. `GateContext` - 100 edges
9. `EventRepository` - 98 edges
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

## Communities (239 total, 119 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (8): delete_notebook_note(), NotePatchRequest, update_notebook_note(), rebuild_deep_memory(), get_topology(), BlackboardState, _match(), calculate_health_from_argocd()

### Community 1 - "queue.py"
Cohesion: 0.02
Nodes (117): require_authenticated_if_enabled(), get_archivist(), get_blackboard(), get_pulse_tracker(), matches_active_scope_filter(), extract_requested_scope(), list_agents(), _filter_cortex_records() (+109 more)

### Community 2 - "typing"
Cohesion: 0.02
Nodes (43): _annotation_replace(), _strip_pipeline_annotations(), _heartbeat(), _sanitize_lesson_text(), _get_static_maintainer_emails(), _safe_int(), _clamp_confidence(), _env_flag() (+35 more)

### Community 3 - "PrincipalContext"
Cohesion: 0.04
Nodes (64): _resolve_and_submit(), resolve_principal(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), invalidate_binding_cache() (+56 more)

### Community 4 - "ConversationTurn"
Cohesion: 0.04
Nodes (64): emit_tool_result(), _safe_int(), _coerce_turn_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_recall_pruned_turns(), _parse_turn_int() (+56 more)

### Community 5 - "brain.py"
Cohesion: 0.03
Nodes (69): _batch_is_terminal_for_flush(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _close_unanswered_fc() (+61 more)

### Community 6 - "client.ts"
Cohesion: 0.04
Nodes (118): ApiError, approveEvent(), bulkDeleteObservations(), deleteObservation(), exportObservations(), ExtractedCorrection, ExtractedLesson, ExtractionResult (+110 more)

### Community 7 - "main.py"
Cohesion: 0.03
Nodes (51): set_incident_options(), SysAdmin, set_oidc_adapter(), get_aligner(), get_architect(), get_argocd_observer(), get_developer(), get_kargo_observer() (+43 more)

### Community 8 - "auth.py"
Cohesion: 0.05
Nodes (47): can_append_message(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_slack() (+39 more)

### Community 9 - "src/models.py"
Cohesion: 0.03
Nodes (38): resolve_approval_identity(), AppNode, ApprovalCommitResult, ApprovalResolution, ArchitectureEvent, ChatRequest, ChatResponse, EventInput (+30 more)

### Community 10 - "WorkspaceInspector.tsx"
Cohesion: 0.05
Nodes (86): ActiveEvent, CiContext, ConversationTurn, TokenUsageDict, AgentStreamCard(), AgentStreamCardProps, MessageCards(), CiContextCard() (+78 more)

### Community 11 - "iam.ts"
Cohesion: 0.08
Nodes (82): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+74 more)

### Community 12 - "OpsStateContext.tsx"
Cohesion: 0.05
Nodes (72): createChatEvent(), getAgents(), getConfig(), getEventDocument(), notifyOnboardingRequired(), AppConfig, ApprovalErrorKind, EventEvidence (+64 more)

### Community 13 - "Headhunter"
Cohesion: 0.04
Nodes (12): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+4 more)

### Community 14 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (35): IAMDatabaseUnavailableError, TeamMembershipClaim, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins() (+27 more)

### Community 15 - "App.tsx"
Cohesion: 0.04
Nodes (71): dismissProposals(), EnhancementProposal, getHandoffReports(), getProposals(), getWSAuthFailureCallback(), HandoffReport, setOnOnboardingRequired(), setOnUnauthorized() (+63 more)

### Community 17 - "._run_agent_task"
Cohesion: 0.05
Nodes (10): on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _sanitize_error_text(), _sanitize_override_reason(), _select_dispatch_tier() (+2 more)

### Community 18 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 19 - "api/types.ts"
Cohesion: 0.04
Nodes (72): getFlowHistory(), getLlmTelemetry(), submitApprovalDecision(), AdminSource, Agent, AlignerPendingItem, AppNode, ApprovalEffect (+64 more)

### Community 20 - "vcs_approval.py"
Cohesion: 0.04
Nodes (27): _get_jira_reporter(), _is_darwin_reentrant_caller(), handle_request_user_approval(), format_jira_for_llm(), ApprovalOption, PendingApproval, build_manifest_table(), extract_event_links() (+19 more)

### Community 22 - "GitLabPlatform"
Cohesion: 0.05
Nodes (4): GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch()

### Community 24 - "GitHubPlatform"
Cohesion: 0.04
Nodes (6): GitHubPlatform, _poll_one(), _one(), _poll_one(), PlatformBreakerStatus, PlatformQueueItem

### Community 25 - "ref_react"
Cohesion: 0.07
Nodes (54): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), deleteNote(), extractLessons() (+46 more)

### Community 26 - "ReconcileScheduler"
Cohesion: 0.04
Nodes (7): get_token_meter(), FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 27 - "iam/models.py"
Cohesion: 0.07
Nodes (11): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), IdpManagedError, normalize_email(), ResourceAlreadyBoundError, GroupSyncSnapshot (+3 more)

### Community 28 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 29 - "TurnBubble.tsx"
Cohesion: 0.07
Nodes (45): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), submitFeedback(), MessageStatus, ApprovalResolvedSummary(), CollapsibleSection() (+37 more)

### Community 30 - "EventHistory.tsx"
Cohesion: 0.07
Nodes (37): getReport(), getReports(), ReportFull, ReportMeta, SubjectType, CompactCardStrip(), EventHistory(), TimeRange (+29 more)

### Community 31 - "IAMNotFoundError"
Cohesion: 0.08
Nodes (20): MemoryOnboardingMixin, AdminGuardrailError, DuplicatePendingRequestError, IAMNotFoundError, AssistanceRequestRecord, JoinRequestRecord, validate_membership_change(), complete_onboarding() (+12 more)

### Community 32 - "IAMRepositoryPort"
Cohesion: 0.04
Nodes (6): MemoryTeamsMixin, AuthzCachePort, GroupProviderPort, IAMRepositoryPort, TeamMemberRecord, TeamRecord

### Community 33 - "cli-executor.js"
Cohesion: 0.07
Nodes (51): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+43 more)

### Community 34 - "UserRecord"
Cohesion: 0.09
Nodes (20): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), register_onboarding_handlers(), _handle_view() (+12 more)

### Community 35 - "EventSidebar.tsx"
Cohesion: 0.09
Nodes (50): HeadhunterTodo, AgentRegistryEntry, ContextMenu(), ContextMenuItem, ContextMenuProps, AgentGroups, agentSublabel(), EventSidebar() (+42 more)

### Community 36 - "._process_with_llm"
Cohesion: 0.05
Nodes (7): _BatchContext, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json(), sha8_text()

### Community 37 - "handlers_integration.py"
Cohesion: 0.07
Nodes (26): handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_positive_int(), jenkins_retrigger_cooldown_key(), _parse_poll_interval(), _resolve_maintainer_enum() (+18 more)

### Community 38 - "GeminiAdapter"
Cohesion: 0.08
Nodes (13): _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature(), GeminiAdapter (+5 more)

### Community 39 - "credentials.js"
Cohesion: 0.07
Nodes (48): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+40 more)

### Community 42 - "nightwatcher_tools.py"
Cohesion: 0.08
Nodes (22): PulseContext, ShiftIncident, ShiftInvestigation, build_report_iteration_prompt(), build_summary_prompt(), extract_full_links(), build_extend_tool(), build_report_tool() (+14 more)

### Community 43 - "http-handler.js"
Cohesion: 0.08
Nodes (41): is429Error(), swapActiveRules(), parsePositiveInt(), findGoogleServiceAccountPath(), findPrivateKeyPath(), getRemoteClustersMeta(), hasGitHubCredentials(), hasGitLabCredentials() (+33 more)

### Community 44 - "observations_mgmt.py"
Cohesion: 0.06
Nodes (13): get_report_client(), render_pdf(), build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation() (+5 more)

### Community 45 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 46 - "llm/__init__.py"
Cohesion: 0.07
Nodes (11): create_adapter(), get_quota_tracker(), _parse_ceiling_ratio(), QuotaPoolRegistry, reset_quota_registry(), _parse_priority_aging_sec(), QuotaExhaustedError, QuotaTracker (+3 more)

### Community 47 - "dispatch.py"
Cohesion: 0.08
Nodes (18): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), _consecutive_tpm_defers(), get_registry_and_bridge() (+10 more)

### Community 48 - "DashboardWSAdapter"
Cohesion: 0.13
Nodes (5): DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _strip_expired_roles(), prompt_display_name()

### Community 49 - "types.py"
Cohesion: 0.08
Nodes (20): _parse_drain_timeout(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), LLMStreamInterChunkTimeoutError, LLMStreamTimeoutError, LLMStreamTotalTimeoutError, LLMStreamTTFBTimeoutError (+12 more)

### Community 50 - "dashboard_ws.py"
Cohesion: 0.10
Nodes (20): _parse_ws_attachments(), build_event_report_md(), _format_attachments_summary(), TurnAttachment, AttachmentValidationError, _data_url(), enforce_event_attachment_budget(), is_credential_file() (+12 more)

### Community 51 - "get_quota_registry"
Cohesion: 0.09
Nodes (19): Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, get_quota_registry(), acquire_raw_genai(), extract_genai_usage() (+11 more)

### Community 52 - "ArchitectureGraph.tsx"
Cohesion: 0.07
Nodes (31): HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout(), ArchitectureGraph(), ArchitectureGraphInner() (+23 more)

### Community 53 - "SlackChannel"
Cohesion: 0.07
Nodes (4): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel

### Community 54 - "storage-recycler.js"
Cohesion: 0.08
Nodes (34): withTaskStorage(), parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS, STORAGE_PRETASK_TIMEOUT_MS (+26 more)

### Community 55 - "formatter.py"
Cohesion: 0.07
Nodes (18): build_access_denied_home_view(), build_home_tab_view(), _context_line(), create_feedback_block(), _replace(), format_event_summary(), format_plan_block(), format_task_card() (+10 more)

### Community 57 - "sanitize_untrusted_line"
Cohesion: 0.09
Nodes (19): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+11 more)

### Community 58 - "infer_tenant_stamp"
Cohesion: 0.11
Nodes (16): can_slack_user_mutate_event(), resolve_slack_intake_stamp(), resolve_slack_target_channel(), _can_access(), can_mutate_tenant_item(), can_view_tenant_item(), canonical_workspace_id(), _f() (+8 more)

### Community 59 - "ws-client.js"
Cohesion: 0.09
Nodes (31): MAX_TASK_WALL_MS, clearIdleTimer(), {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
}, { ensureEventDocument }, { executeCLIStreaming, prepareResultsDir, is429Error }, { filterSkillsByRole, filterSkillsByMode, swapActiveRules, restoreAllSkills }, fs, handleCancel() (+23 more)

### Community 60 - "VcsPlatformPort"
Cohesion: 0.07
Nodes (3): PlatformSnapshot, VcsWorkItem, VcsPlatformPort

### Community 61 - "Any"
Cohesion: 0.10
Nodes (8): _process_decision(), _PlanDecision, handle_app_mention(), handle_approve(), handle_approve_sha(), handle_reject(), DecisionRequest, fallback_title()

### Community 62 - "routes/timekeeper.py"
Cohesion: 0.07
Nodes (9): _assert_schedule_mutate(), create_schedule(), delete_schedule(), get_schedule(), list_schedules(), _load_brain_context(), refine_instructions(), toggle_schedule() (+1 more)

### Community 63 - "useTimeKeeper.ts"
Cohesion: 0.11
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 64 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 66 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 67 - "ClaudeAdapter"
Cohesion: 0.09
Nodes (3): ClaudeAdapter, LLMChunk, TokenUsage

### Community 68 - "StateWatcher"
Cohesion: 0.08
Nodes (4): PollFn, _QueueEntry, StateWatcher, _Subscription

### Community 69 - "VcsContext"
Cohesion: 0.10
Nodes (3): _get_canonical_or_alias(), VcsContext, _validate_plan_yaml()

### Community 70 - "NightwatcherObserver"
Cohesion: 0.10
Nodes (7): ShiftReport, _append_user_turn(), _env_float(), _env_int(), NightwatcherObserver, _finalize_analysis_handover(), build_system_prompt()

### Community 71 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 72 - "CortexGraph.tsx"
Cohesion: 0.12
Nodes (23): eventColor(), getExecutiveNeurons(), getStructuralEdges(), DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes (+15 more)

### Community 73 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 75 - "slack_approvals.py"
Cohesion: 0.16
Nodes (18): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+10 more)

### Community 76 - "KnowledgeGraphStore"
Cohesion: 0.14
Nodes (4): _acquire(), KnowledgeGraphStore, _sanitize(), _with_timeout()

### Community 78 - "HeadhunterCircuitBreaker"
Cohesion: 0.08
Nodes (4): HeadhunterCircuitBreaker, on_headhunter_done(), _raise_if_systemic_failure(), start_headhunter_task()

### Community 80 - "useCortexData.ts"
Cohesion: 0.17
Nodes (26): getCognitiveGraph(), getCortexActivity(), getKGServiceDetail(), getKGServices(), getKGStats(), getKnowledgeById(), getMemory(), KGServiceDetail (+18 more)

### Community 81 - "server.js"
Cohesion: 0.08
Nodes (20): { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), fetchEventDocument(), fs, { handleRequest } (+12 more)

### Community 82 - "agents/__init__.py"
Cohesion: 0.10
Nodes (3): Architect, AgentClient, Developer

### Community 83 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 85 - "slack_iam_actions.py"
Cohesion: 0.11
Nodes (7): register_iam_action_handlers(), DecisionOutcome, IamNotifierPort, create_assistance_with_notify(), create_join_with_notify(), decide_join_request_use_case(), resolve_assistance_use_case()

### Community 90 - "jira.py"
Cohesion: 0.16
Nodes (9): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+1 more)

### Community 92 - "OperationTimeline.tsx"
Cohesion: 0.13
Nodes (22): getClosedEvents(), ArchitectureEvent, ArgoCDOperation, EVENT_LABELS, EventItem(), EventItemProps, healthTone(), lastOperationSummary() (+14 more)

### Community 93 - "reconcile.py"
Cohesion: 0.15
Nodes (11): sanitize_redis_port(), generate_phase_tool_map(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers() (+3 more)

### Community 94 - "classify_onboarding"
Cohesion: 0.13
Nodes (9): admit_slack_user(), _safe_stash(), _handle_open(), claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt() (+1 more)

### Community 95 - "claude-guard.js"
Cohesion: 0.14
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 96 - "dispatch_to_agent"
Cohesion: 0.13
Nodes (6): _build_prompt(), consume_wake_task(), _dispatch_timeout_s(), dispatch_to_agent(), send_cancel(), TaskBridge

### Community 100 - "resolve_slack_principal"
Cohesion: 0.11
Nodes (8): build_onboarding_home_tab_view(), handle_app_home_opened(), handle_create_event_modal(), handle_home_create_event(), on_dm_message(), filter_slack_events_for_user(), resolve_slack_principal(), get_all_team_slack_channels()

### Community 101 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 102 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 104 - "binding_resolver.py"
Cohesion: 0.16
Nodes (11): _cache_gen(), _BindingSnapshot, current_cache_gen(), _current_gen(), _get_lock(), _load_snapshot(), _match_snap_team(), resolve_automated_stamp() (+3 more)

### Community 109 - "ws_tenancy.py"
Cohesion: 0.16
Nodes (7): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, normalize_resource_key()

### Community 111 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 112 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 117 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 119 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (16): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+8 more)

### Community 121 - "slack_iam_blocks.py"
Cohesion: 0.27
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 123 - "cortex/types.ts"
Cohesion: 0.16
Nodes (15): EventSource, KGServiceEntity, CortexGraphProps, GraphLoaderProps, NeuronInfoPanelProps, PulseTimelineProps, CognitiveGraphResponse, CortexHeartbeatMessage (+7 more)

### Community 124 - "slack_signing.py"
Cohesion: 0.26
Nodes (7): derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token(), verify_card_token(), verify_onboarding_token(), _verify_token()

### Community 126 - "agent_websocket_handler"
Cohesion: 0.13
Nodes (3): agent_websocket_handler(), agent_ws_endpoint(), websocket_endpoint()

### Community 129 - "list_reports"
Cohesion: 0.14
Nodes (6): get_report(), list_reports(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa()

### Community 131 - "CortexDevPage.tsx"
Cohesion: 0.23
Nodes (14): devQueryClient, CortexLiveFeedProps, EventDrillDownProps, MOCK_CORTEX_STATUS, MOCK_EVENT_ID, MOCK_NEURONS, MOCK_PULSE_BATCHES, MOCK_SHADOW (+6 more)

### Community 132 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 136 - "graph_recall.py"
Cohesion: 0.19
Nodes (5): _format_graph_context(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups()

### Community 139 - "._process_candidates"
Cohesion: 0.15
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 141 - "EventDrillDown.tsx"
Cohesion: 0.22
Nodes (8): getEventPulses(), BrainCore(), CortexDevPage(), EventDrillDown(), FRICTION_COLORS, WHISPER_COLORS, PulseTimeline(), useFrictionIndicators()

### Community 142 - "spawn_event_namer_task"
Cohesion: 0.18
Nodes (4): generate_event_title(), get_adapter(), _get_semaphore(), spawn_event_namer_task()

### Community 145 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 146 - "IncidentAdapterPort"
Cohesion: 0.15
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 147 - "usage-tracker.js"
Cohesion: 0.26
Nodes (10): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+2 more)

### Community 148 - "generate_map.py"
Cohesion: 0.21
Nodes (5): _enumerate_gates(), _GateInfo, _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 151 - "CortexLiveFeed.tsx"
Cohesion: 0.24
Nodes (10): CortexHeartbeat(), CortexHeartbeatProps, ensureKeyframes(), CortexLiveFeed(), FILTER_PILLS, FilterKey, getStoredFilter(), MESSAGE_STYLES (+2 more)

### Community 156 - "cortex-constants.ts"
Cohesion: 0.18
Nodes (10): AGENTS, DOMAINS, HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS, PHASE_TOOL_PRIORITY, PHASES, StructuralEdge (+2 more)

### Community 157 - "NeuronInfoPanel.tsx"
Cohesion: 0.29
Nodes (10): asNumber(), asString(), asStringArray(), Badge(), describeNeuron(), Hdr(), NeuronInfoPanel(), AGENT_NEURON_COLORS (+2 more)

### Community 158 - "._run_clustering_agent"
Cohesion: 0.24
Nodes (3): _fallback_platform(), reconcile_cluster_plan(), salvage_cluster_plan()

### Community 159 - "SecurityError"
Cohesion: 0.24
Nodes (4): _check_security(), safe_execution(), wrapper(), SecurityError

### Community 165 - "knowledge_graph_api.py"
Cohesion: 0.31
Nodes (4): get_kg_store(), get_service_detail(), get_stats(), list_services()

### Community 166 - "routes/kargo.py"
Cohesion: 0.24
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 168 - "state.js"
Cohesion: 0.25
Nodes (7): redactDiagnosticText(), { AGENT_ROLE }, _blackboardTurns, _inboundMessages, { redactDiagnosticText }, sanitizePoisonReason(), _teammateMessages

### Community 169 - "process-group.js"
Cohesion: 0.44
Nodes (8): attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree(), sweepOrphanProcessGroup(), trackedSpawn()

### Community 183 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 184 - "subreaper.py"
Cohesion: 0.38
Nodes (3): handler(), main(), setup_subreaper()

### Community 198 - "_append_user_turn"
Cohesion: 0.33
Nodes (3): _append_user_turn(), _is_function_response_part(), _validated_parts()

### Community 199 - "build_gate_context"
Cohesion: 0.33
Nodes (3): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len()

### Community 200 - "is_jarvis_acknowledgment"
Cohesion: 0.33
Nodes (3): _pred_jarvis_response(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 202 - "get_event_flow"
Cohesion: 0.33
Nodes (3): get_event_flow(), delta(), get_flow_history()

## Knowledge Gaps
- **119 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `queue.py`, `typing`, `list_reports`, `ConversationTurn`, `brain.py`, `main.py`, `auth.py`, `src/models.py`, `HeadhunterJira`, `ScheduleRepository`, `spawn_event_namer_task`, `Brain`, `vcs_approval.py`, `EventDocument`, `nightwatcher_tools.py`, `observations_mgmt.py`, `DashboardWSAdapter`, `dashboard_ws.py`, `get_quota_registry`, `ConversationMessage`, `infer_tenant_stamp`, `routes/timekeeper.py`, `NightwatcherObserver`, `submit_feedback`, `._downsample_snapshots`, `LiveAPIAdapter`, `TopologyRepository`, `BrainSkillLoader`, `jira.py`, `PulseBatch`?**
  _High betweenness centrality (0.101) - this node is a cross-community bridge._
- **Are the 95 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 95 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.007856583072100314 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `typing`, `PrincipalContext`, `ConversationTurn`, `brain.py`, `main.py`, `src/models.py`, `._run_agent_task`, `EventDocument`, `._shed_context_for_quota`, `ReconcileScheduler`, `._extract_context_flags`, `._resolve_llm_params`, `._post_agent_recall`, `UserRecord`, `._process_with_llm`, `handlers_integration.py`, `DashboardWSAdapter`, `Pulse`, `dashboard_ws.py`, `._detect_repetition_collapse`, `infer_tenant_stamp`, `sanitize_untrusted_line`, `StateWatcher`, `agents/__init__.py`, `BrainSkillLoader`, `PulseBatch`, `IdleTimeoutManager`, `ReflexSearcher`, `JarvisPeerPort`, `BrainIntrospectionPort`?**
  _High betweenness centrality (0.080) - this node is a cross-community bridge._
- **Are the 25 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `ReflexSearcher`) actually correct?**
  _`Brain` has 25 INFERRED edges - model-reasoned connections that need verification._
- **Should `queue.py` be split into smaller, more focused modules?**
  _Cohesion score 0.0199203187250996 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `._ingest_slash`, `queue.py`, `typing`, `BlackboardState`, `brain.py`, `Aligner`, `auth.py`, `src/models.py`, `Brain`, `._run_agent_task`, `vcs_approval.py`, `EventRepository`, `GitLabPlatform`, `EventDocument`, `GitHubPlatform`, `._process_with_llm`, `handlers_integration.py`, `dispatch.py`, `DashboardWSAdapter`, `dashboard_ws.py`, `SlackChannel`, `formatter.py`, `infer_tenant_stamp`, `Any`, `._notify_active_events`, `._poll_pr_feedback`, `slack_approvals.py`, `LiveAPIAdapter`, `resolve_slack_principal`, `._handle_tool_call`?**
  _High betweenness centrality (0.058) - this node is a cross-community bridge._