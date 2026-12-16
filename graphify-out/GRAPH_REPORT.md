# Graph Report - Blackboard  (2026-12-16)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7495 nodes · 20296 edges · 223 communities (120 shown, 103 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1661 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `8800e370`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- types.py
- PrincipalContext
- typing
- brain.py
- auth.py
- queue.py
- IAMError
- client.ts
- WorkspaceInspector.tsx
- Archivist
- src/models.py
- IAMDatabasePool
- IAMNotFoundError
- api/types.ts
- Headhunter
- nightwatcher_tools.py
- Brain
- credentials.js
- infer_tenant_stamp
- main.py
- ._append_and_broadcast
- iam.ts
- IAMRepositoryPort
- tool_gates.py
- EventRepository
- EventDocument
- App.tsx
- ref_react
- DashboardWSAdapter
- ReconcileScheduler
- GitLabPlatform
- SlackChannel
- ._process_with_llm
- BrainSkillLoader
- vcs_approval.py
- cli-executor.js
- ws-client.js
- jenkins-mcp.js
- EventHistory.tsx
- GitHubAppAuth
- Any
- EventSidebar.tsx
- TurnBubble.tsx
- UserRecord
- EventEvidence
- is_tenancy_enforced
- formatter.py
- _BrainToolContext
- StreamGrid.tsx
- AgentRegistry
- ToolContext
- KargoObserver
- ArchitectureGraph.tsx
- storage-recycler.js
- observations_mgmt.py
- handlers_integration.py
- ConversationTurn
- KubernetesSpawnHealthAdapter
- TaskTokenPort
- AgentClient
- _run
- OperationTimeline.tsx
- TaskTokenRedisAdapter
- useTimeKeeper.ts
- lifespan.py
- LiveAPIAdapter
- cache.py
- .poll_work_items
- VcsPlatformPort
- TokenMeter
- create_schedule
- CortexGraph.tsx
- slack_approvals.py
- fileAttachments.ts
- WorkspaceCenterStage.tsx
- useCortexData.ts
- ClaudeAdapter
- BoolOutcome
- EphemeralProvisioner
- VcsContext
- KnowledgeGraphStore
- resolve_slack_principal
- llm_error_classifier.py
- StateWatcher
- GitHubPlatform
- ._poll_issues
- JenkinsObserver
- ArgoCDObserver
- SlackAccessGate
- slack.py
- start_headhunter_task
- TopologyRepository
- JenkinsAdapter
- tool_router.py
- HeadhunterJira
- reconcile.py
- claude-guard.js
- cli-setup.js
- state.js
- ReflexSearcher
- HeadhunterCircuitBreaker
- ._authorize_plan_decision
- catalog-skills.js
- EventDrillDown.tsx
- JiraIncidentAdapter
- JarvisPeerPort
- handle_message_agent
- ._poll_pr_feedback
- SlackIamNotifier
- schema.py
- ObservationRepository
- ShiftsPage.tsx
- d8_task_token.py
- EscalationRepository
- slack_signing.py
- ._connect
- OIDCKeyAdapter
- maintainers.py
- slack_iam_blocks.py
- .client
- cortex/types.ts
- generate_map.py
- AgentSessionStore
- handlers_planning.py
- ._feedback_reject_reason
- .poll_review_feedback_all_installations
- ScheduleRepository
- FilterRule
- ._extract_context_flags
- evaluate_gates
- build_onboarding_cta_blocks
- IdleTimeoutManager
- JarvisMemoryPage.tsx
- NeuronInfoPanel.tsx
- usage-tracker.js
- prefix_builder.py
- JenkinsPlatformPort
- RegNonceSecretPort
- PulseTracker
- Aligner
- .fetch_context
- format_jira_for_llm
- CortexLiveFeed.tsx
- _handle_wake_register
- K8sNonceSecretAdapter
- GitLabTokenAuth
- cortex-constants.ts
- CortexDevPage.tsx
- ._post_agent_recall
- entity_extractor.py
- has_unevaluated_close_blocker
- .has_reeval_signal
- build_gate_context
- BrainLifecyclePort
- useDeferCountdown.ts
- io
- generate_event_title
- ConversationMessage
- TimeKeeperObserver
- CortexRepository
- adf_to_markdown
- subreaper.py
- ._cleanup_stale_events
- update_notebook_note
- _check_cross_event
- OIDCKeyPrewarmMiddleware
- BuildDetails
- handle_recall_pruned_turns
- sweep_dangling_approvals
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

## Communities (223 total, 103 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (6): _filter_journal_entries_for_caller(), delete_notebook_note(), get_topology(), BlackboardState, _match(), calculate_health_from_argocd()

### Community 1 - "types.py"
Cohesion: 0.02
Nodes (82): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), handle_google_web_search(), _safe_seconds() (+74 more)

### Community 2 - "PrincipalContext"
Cohesion: 0.02
Nodes (74): get_token_meter(), get_blackboard(), get_pulse_tracker(), extract_requested_scope(), _is_external_d8_request(), require_tenant_read(), PrincipalContext, dismiss_proposals() (+66 more)

### Community 3 - "typing"
Cohesion: 0.03
Nodes (27): _secret_name(), loads_dict(), _get_reg_lock(), _sanitize_lesson_text(), _check_security(), _dispatch_timeout_s(), _format_graph_context(), get_graph_context() (+19 more)

### Community 4 - "brain.py"
Cohesion: 0.02
Nodes (60): _annotation_replace(), _strip_pipeline_annotations(), _close_unanswered_fc(), _contents_have_pruned_or_decayed(), _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents() (+52 more)

### Community 5 - "auth.py"
Cohesion: 0.03
Nodes (71): _expired_principal(), _strip_expired_roles(), can_append_message(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header() (+63 more)

### Community 6 - "queue.py"
Cohesion: 0.03
Nodes (79): resolve_lesson_source_team_id(), get_archivist(), _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items(), apply_lessons(), ApproveRequest, _build_active_row() (+71 more)

### Community 7 - "IAMError"
Cohesion: 0.04
Nodes (54): _resolve_and_submit(), require_iam_enabled(), invalidate_binding_cache(), IAMError, IAMInternalError, get_iam_cache(), get_iam_notifier(), create_binding() (+46 more)

### Community 8 - "client.ts"
Cohesion: 0.04
Nodes (110): bulkDeleteObservations(), deleteObservation(), exportObservations(), ExtractedCorrection, ExtractedLesson, ExtractionResult, generateObservationsReport(), getActiveEvents() (+102 more)

### Community 9 - "WorkspaceInspector.tsx"
Cohesion: 0.05
Nodes (85): updateEventTitle(), ActiveEvent, CiContext, ConversationTurn, EventEvidence, TokenUsageDict, ChatInput(), ChatInputProps (+77 more)

### Community 10 - "Archivist"
Cohesion: 0.04
Nodes (5): Archivist, Pulse, _decode_cursor(), _encode_cursor(), VectorStore

### Community 11 - "src/models.py"
Cohesion: 0.04
Nodes (39): _is_close_phase_fc(), AppNode, ApprovalCommitResult, ApprovalOption, ArchitectureEvent, ChatRequest, ChatResponse, EventInput (+31 more)

### Community 12 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (44): IAMDatabaseUnavailableError, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins(), set_platform_admin() (+36 more)

### Community 13 - "IAMNotFoundError"
Cohesion: 0.05
Nodes (16): MemoryOnboardingMixin, InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, IAMNotFoundError (+8 more)

### Community 14 - "api/types.ts"
Cohesion: 0.03
Nodes (85): getLlmTelemetry(), submitApprovalDecision(), fetchMyPendingRequests(), patchMyPreferences(), submitOnboarding(), AdminSource, Agent, AlignerPendingItem (+77 more)

### Community 15 - "Headhunter"
Cohesion: 0.04
Nodes (13): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+5 more)

### Community 16 - "nightwatcher_tools.py"
Cohesion: 0.04
Nodes (35): record_token_usage(), PulseContext, ShiftIncident, ShiftInvestigation, ShiftReport, _append_user_turn(), _env_float(), _env_int() (+27 more)

### Community 17 - "Brain"
Cohesion: 0.03
Nodes (5): Brain, _event_token_tenant(), _select_dispatch_tier(), DispatchMeta, event_session_tenant_kwargs()

### Community 18 - "credentials.js"
Cohesion: 0.05
Nodes (81): removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), writeAgyMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto (+73 more)

### Community 19 - "infer_tenant_stamp"
Cohesion: 0.05
Nodes (33): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, can_slack_user_mutate_event(), filter_slack_events_for_user() (+25 more)

### Community 20 - "main.py"
Cohesion: 0.03
Nodes (33): _patch_enum_fields(), set_incident_options(), set_oidc_adapter(), get_aligner(), get_architect(), get_argocd_observer(), get_developer(), get_kargo_observer() (+25 more)

### Community 21 - "._append_and_broadcast"
Cohesion: 0.04
Nodes (12): on_huddle(), on_progress(), on_huddle(), on_progress(), _compute_processed_up_to(), _is_automated_nudge(), _is_external_input_turn(), _is_participant_turn() (+4 more)

### Community 22 - "iam.ts"
Cohesion: 0.10
Nodes (71): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+63 more)

### Community 23 - "IAMRepositoryPort"
Cohesion: 0.04
Nodes (13): DecisionOutcome, AuthzCachePort, GroupProviderPort, IAMRepositoryPort, IamNotifierPort, AssistanceRequestRecord, JoinRequestRecord, TeamRecord (+5 more)

### Community 24 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 27 - "App.tsx"
Cohesion: 0.05
Nodes (52): getConfig(), getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), AppConfig, AuthConfig (+44 more)

### Community 28 - "ref_react"
Cohesion: 0.06
Nodes (61): applyLessons(), approveEvent(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), deleteNote() (+53 more)

### Community 29 - "DashboardWSAdapter"
Cohesion: 0.07
Nodes (20): _cache_gen(), DashboardWSAdapter, _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), get_cached_bindings(), TurnAttachment, AttachmentValidationError (+12 more)

### Community 30 - "ReconcileScheduler"
Cohesion: 0.04
Nodes (7): FlowCollector, FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 31 - "GitLabPlatform"
Cohesion: 0.06
Nodes (4): GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch()

### Community 32 - "SlackChannel"
Cohesion: 0.06
Nodes (4): spawn_event_namer_task(), format_event_summary(), SlackChannel, fallback_title()

### Community 33 - "._process_with_llm"
Cohesion: 0.03
Nodes (7): _batch_is_terminal_for_flush(), _BatchContext, _ensure_recall_tool_if_needed(), _QuotaShedState, RepetitionCollapse, _retry_backoff_delay(), _wait_for_user_admissible()

### Community 34 - "BrainSkillLoader"
Cohesion: 0.04
Nodes (5): _parse_positive_int_env(), BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort, BroadcastPort

### Community 35 - "vcs_approval.py"
Cohesion: 0.05
Nodes (20): dex_proxy(), get_github_auth(), get_installation_manager(), is_shared_installation_manager(), reset_installation_manager(), get_gitlab_auth(), normalize_gitlab_host(), resolve_ca_bundle() (+12 more)

### Community 36 - "cli-executor.js"
Cohesion: 0.07
Nodes (52): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+44 more)

### Community 37 - "ws-client.js"
Cohesion: 0.06
Nodes (50): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+42 more)

### Community 38 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 39 - "EventHistory.tsx"
Cohesion: 0.07
Nodes (37): getReport(), getReports(), ReportFull, ReportMeta, SubjectType, CompactCardStrip(), EventHistory(), TimeRange (+29 more)

### Community 40 - "GitHubAppAuth"
Cohesion: 0.05
Nodes (8): AsyncGitHubClient, _find_pem_file(), GitHubAppAuth, _handle_rate_limit(), MultiInstallationManager, _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 41 - "Any"
Cohesion: 0.06
Nodes (25): _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _collect_turn_overlay_part(), _extract_accepted_domain() (+17 more)

### Community 42 - "EventSidebar.tsx"
Cohesion: 0.08
Nodes (52): HeadhunterTodo, AgentRegistryEntry, ContextMenu(), ContextMenuItem, ContextMenuProps, AgentGroups, agentSublabel(), EventSidebar() (+44 more)

### Community 43 - "TurnBubble.tsx"
Cohesion: 0.08
Nodes (43): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), submitFeedback(), MessageStatus, ApprovalResolvedSummary(), ConversationFeed() (+35 more)

### Community 44 - "UserRecord"
Cohesion: 0.10
Nodes (20): parse_onboarding_view_state(), register_onboarding_handlers(), _handle_view(), DuplicatePendingRequestError, IAMForbiddenError, IAMValidationError, TeamMembershipClaim, normalize_vcs_username() (+12 more)

### Community 45 - "EventEvidence"
Cohesion: 0.07
Nodes (25): _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block(), build_operational_briefing(), _build_related_block() (+17 more)

### Community 46 - "is_tenancy_enforced"
Cohesion: 0.06
Nodes (16): _is_event_closed_or_missing(), _get_static_maintainer_emails(), _flood_service_key(), _outage_service_key(), _service_key(), _BindingSnapshot, current_cache_gen(), _current_gen() (+8 more)

### Community 47 - "formatter.py"
Cohesion: 0.06
Nodes (22): build_access_denied_home_view(), build_event_report_md(), build_home_tab_view(), _context_line(), create_feedback_block(), extract_tables(), _replace(), _format_attachments_summary() (+14 more)

### Community 49 - "StreamGrid.tsx"
Cohesion: 0.08
Nodes (41): AgentStreamCard(), AgentStreamCardProps, MessageCards(), Dashboard(), GridTile(), GridTileProps, TileType, InlineMarkdownViewer() (+33 more)

### Community 50 - "AgentRegistry"
Cohesion: 0.09
Nodes (6): AgentConnection, AgentRegistry, _build_prompt(), consume_wake_task(), dispatch_to_agent(), send_cancel()

### Community 51 - "ToolContext"
Cohesion: 0.08
Nodes (11): _consecutive_tpm_defers(), handle_report_incident(), handle_select_agent(), _max_tpm_reserve_defers(), handle_classify_event(), handle_defer_event(), handle_hold_watch(), handle_request_user_approval() (+3 more)

### Community 52 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 53 - "ArchitectureGraph.tsx"
Cohesion: 0.07
Nodes (32): GraphResponse, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout(), ArchitectureGraph() (+24 more)

### Community 54 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 55 - "observations_mgmt.py"
Cohesion: 0.06
Nodes (12): get_report_client(), render_pdf(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations() (+4 more)

### Community 56 - "handlers_integration.py"
Cohesion: 0.09
Nodes (20): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+12 more)

### Community 57 - "ConversationTurn"
Cohesion: 0.15
Nodes (27): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _emit_undelivered_tool_result(), handle_ask_release_ai(), handle_comment_jira_issue() (+19 more)

### Community 58 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.07
Nodes (5): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 59 - "TaskTokenPort"
Cohesion: 0.11
Nodes (12): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _heartbeat(), _is_conn_or_pod_poisoned() (+4 more)

### Community 60 - "AgentClient"
Cohesion: 0.07
Nodes (4): Architect, AgentClient, Developer, SysAdmin

### Community 62 - "OperationTimeline.tsx"
Cohesion: 0.09
Nodes (29): ApiError, getClosedEvents(), getService(), getTopology(), ArchitectureEvent, ArgoCDOperation, Service, TopologyResponse (+21 more)

### Community 63 - "TaskTokenRedisAdapter"
Cohesion: 0.11
Nodes (8): _decode(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter, TaskTokenClaims

### Community 64 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 65 - "lifespan.py"
Cohesion: 0.10
Nodes (14): collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop(), init_iam_lifespan() (+6 more)

### Community 66 - "LiveAPIAdapter"
Cohesion: 0.10
Nodes (3): _build_skill_refs(), _is_private_event(), LiveAPIAdapter

### Community 67 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 70 - "TokenMeter"
Cohesion: 0.08
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 71 - "create_schedule"
Cohesion: 0.07
Nodes (6): create_schedule(), delete_schedule(), get_schedule(), list_schedules(), toggle_schedule(), update_schedule()

### Community 72 - "CortexGraph.tsx"
Cohesion: 0.11
Nodes (24): eventColor(), getExecutiveNeurons(), getStructuralEdges(), DEFAULT_TYPE_BUDGET, evictLru(), KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes (+16 more)

### Community 73 - "slack_approvals.py"
Cohesion: 0.15
Nodes (19): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+11 more)

### Community 74 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 75 - "WorkspaceCenterStage.tsx"
Cohesion: 0.13
Nodes (22): createChatEvent(), TurnAttachment, AttachmentTray(), AttachmentTrayProps, formatBytes(), Draft, LastSubmission, STARTER_CHIPS (+14 more)

### Community 76 - "useCortexData.ts"
Cohesion: 0.17
Nodes (27): getCognitiveGraph(), getCortexActivity(), getKGServiceDetail(), getKGServices(), getKGStats(), getKnowledgeById(), getMemory(), getRecentPulses() (+19 more)

### Community 77 - "ClaudeAdapter"
Cohesion: 0.11
Nodes (3): estimate_content_tokens(), _walk(), ClaudeAdapter

### Community 80 - "VcsContext"
Cohesion: 0.11
Nodes (3): _get_canonical_or_alias(), VcsContext, _validate_plan_yaml()

### Community 81 - "KnowledgeGraphStore"
Cohesion: 0.15
Nodes (4): _acquire(), KnowledgeGraphStore, _sanitize(), _with_timeout()

### Community 82 - "resolve_slack_principal"
Cohesion: 0.11
Nodes (13): get_user_from_slack(), build_onboarding_home_tab_view(), admit_slack_user(), _safe_stash(), handle_app_home_opened(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command() (+5 more)

### Community 83 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 84 - "StateWatcher"
Cohesion: 0.10
Nodes (4): PollFn, _QueueEntry, StateWatcher, _Subscription

### Community 90 - "slack.py"
Cohesion: 0.12
Nodes (8): _handle_open(), _PlanDecision, claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt(), _mask_email()

### Community 94 - "tool_router.py"
Cohesion: 0.10
Nodes (6): can_transition_to_close(), handle_set_phase(), IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort, resolve_event_domain()

### Community 96 - "reconcile.py"
Cohesion: 0.17
Nodes (10): sanitize_redis_port(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main() (+2 more)

### Community 97 - "claude-guard.js"
Cohesion: 0.15
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 98 - "cli-setup.js"
Cohesion: 0.13
Nodes (20): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+12 more)

### Community 99 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 102 - "._authorize_plan_decision"
Cohesion: 0.16
Nodes (7): _process_decision(), handle_approve(), handle_approve_sha(), handle_reject(), ApprovalDecisionOutcome, DecisionRequest, resolve_selected_option()

### Community 103 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 104 - "EventDrillDown.tsx"
Cohesion: 0.18
Nodes (13): getEventPulses(), BrainCore(), CortexLiveFeedProps, EventDrillDown(), EventDrillDownProps, FRICTION_COLORS, WHISPER_COLORS, PulseTimeline() (+5 more)

### Community 105 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 107 - "handle_message_agent"
Cohesion: 0.16
Nodes (7): _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), _resolve_event_agent_conn(), _sticky_work_style(), handle_wait_for_agent()

### Community 108 - "._poll_pr_feedback"
Cohesion: 0.12
Nodes (3): _is_slash_command_only(), _iso(), _parse_ts()

### Community 112 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 114 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (16): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+8 more)

### Community 117 - "d8_task_token.py"
Cohesion: 0.14
Nodes (8): _renew_if_valid_path(), _build_principal(), extract_task_token(), is_verified_global_task_token_for_event(), record_task_token_missing(), reset_task_token_missing_counts(), resolve_task_caller(), TaskTokenResolution

### Community 119 - "slack_signing.py"
Cohesion: 0.26
Nodes (7): derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token(), verify_card_token(), verify_onboarding_token(), _verify_token()

### Community 122 - "maintainers.py"
Cohesion: 0.20
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 123 - "slack_iam_blocks.py"
Cohesion: 0.30
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 125 - "cortex/types.ts"
Cohesion: 0.19
Nodes (13): EventSource, KGServiceEntity, CortexGraphProps, GraphLoaderProps, PulseTimelineProps, CognitiveGraphResponse, CortexHeartbeatMessage, FrictionIndicator (+5 more)

### Community 126 - "generate_map.py"
Cohesion: 0.21
Nodes (6): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 127 - "AgentSessionStore"
Cohesion: 0.23
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 128 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 129 - "._feedback_reject_reason"
Cohesion: 0.18
Nodes (6): _bot_login(), _csv_env(), _consider(), _mention_pattern(), _review_ignore_logins(), _review_trusted_associations()

### Community 133 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 134 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 135 - "build_onboarding_cta_blocks"
Cohesion: 0.29
Nodes (5): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 137 - "JarvisMemoryPage.tsx"
Cohesion: 0.27
Nodes (12): dismissProposals(), EnhancementProposal, getHandoffReports(), getProposals(), HandoffReport, FilterMode, formatDate(), formatTime() (+4 more)

### Community 138 - "NeuronInfoPanel.tsx"
Cohesion: 0.24
Nodes (12): KGServiceDetail, asNumber(), asString(), asStringArray(), Badge(), describeNeuron(), Hdr(), NeuronInfoPanel() (+4 more)

### Community 139 - "usage-tracker.js"
Cohesion: 0.26
Nodes (10): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+2 more)

### Community 140 - "prefix_builder.py"
Cohesion: 0.27
Nodes (5): build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json(), sha8_text()

### Community 141 - "JenkinsPlatformPort"
Cohesion: 0.17
Nodes (3): JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 150 - "CortexLiveFeed.tsx"
Cohesion: 0.24
Nodes (10): CortexHeartbeat(), CortexHeartbeatProps, ensureKeyframes(), CortexLiveFeed(), FILTER_PILLS, FilterKey, getStoredFilter(), MESSAGE_STYLES (+2 more)

### Community 154 - "cortex-constants.ts"
Cohesion: 0.18
Nodes (10): AGENTS, DOMAINS, HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS, PHASE_TOOL_PRIORITY, PHASES, StructuralEdge (+2 more)

### Community 155 - "CortexDevPage.tsx"
Cohesion: 0.31
Nodes (9): CortexDevPage(), devQueryClient, MOCK_CORTEX_STATUS, MOCK_EVENT_ID, MOCK_NEURONS, MOCK_PULSE_BATCHES, MOCK_SHADOW, MOCK_THINKING (+1 more)

### Community 157 - "entity_extractor.py"
Cohesion: 0.33
Nodes (5): Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship

### Community 158 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 162 - "build_gate_context"
Cohesion: 0.22
Nodes (4): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index()

### Community 164 - "useDeferCountdown.ts"
Cohesion: 0.47
Nodes (7): DeferCountdownState, useDeferCountdown(), computeDeferProgress(), DeferTimeline, formatDeferRemaining(), inferDeferFromConversation(), resolveDeferTimeline()

### Community 166 - "generate_event_title"
Cohesion: 0.29
Nodes (3): generate_event_title(), get_adapter(), _get_semaphore()

### Community 171 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 172 - "subreaper.py"
Cohesion: 0.38
Nodes (3): handler(), main(), setup_subreaper()

### Community 186 - "_check_cross_event"
Cohesion: 0.47
Nodes (4): can_cross_event_mutate(), _check_cross_event(), _event_source(), _same_private_owner()

### Community 189 - "handle_recall_pruned_turns"
Cohesion: 0.50
Nodes (3): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int()

## Knowledge Gaps
- **103 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `types.py`, `PrincipalContext`, `typing`, `brain.py`, `auth.py`, `queue.py`, `ScheduleRepository`, `src/models.py`, `nightwatcher_tools.py`, `PulseTracker`, `Brain`, `infer_tenant_stamp`, `main.py`, `EventDocument`, `DashboardWSAdapter`, `BrainSkillLoader`, `ConversationMessage`, `Any`, `EventEvidence`, `update_notebook_note`, `observations_mgmt.py`, `ConversationTurn`, `._downsample_snapshots`, `LiveAPIAdapter`, `sweep_dangling_approvals`, `create_schedule`, `slack_approvals.py`, `slack.py`, `tool_router.py`, `HeadhunterJira`?**
  _High betweenness centrality (0.108) - this node is a cross-community bridge._
- **Are the 97 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 97 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.007903390189027555 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `PrincipalContext`, `typing`, `brain.py`, `auth.py`, `._extract_context_flags`, `IdleTimeoutManager`, `Archivist`, `src/models.py`, `infer_tenant_stamp`, `main.py`, `._append_and_broadcast`, `EventDocument`, `._post_agent_recall`, `DashboardWSAdapter`, `ReconcileScheduler`, `._process_with_llm`, `BrainSkillLoader`, `Any`, `UserRecord`, `EventEvidence`, `._cleanup_stale_events`, `._escalation_blocked`, `ConversationTurn`, `StateWatcher`, `slack.py`, `ReflexSearcher`, `JarvisPeerPort`, `AgentSessionStore`?**
  _High betweenness centrality (0.069) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `types.py` be split into smaller, more focused modules?**
  _Cohesion score 0.018047725419281638 - nodes in this community are weakly interconnected._
- **Why does `PrincipalContext` connect `PrincipalContext` to `cache.py`, `brain.py`, `auth.py`, `queue.py`, `IAMError`, `create_schedule`, `src/models.py`, `UserRecord`, `Brain`, `resolve_slack_principal`, `infer_tenant_stamp`, `main.py`, `d8_task_token.py`, `observations_mgmt.py`, `IAMRepositoryPort`, `DashboardWSAdapter`?**
  _High betweenness centrality (0.036) - this node is a cross-community bridge._