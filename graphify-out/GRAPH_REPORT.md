# Graph Report - Blackboard  (2026-12-15)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7492 nodes · 20288 edges · 273 communities (111 shown, 162 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1661 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `75bedd95`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- queue.py
- iam/models.py
- typing
- PrincipalContext
- BlackboardState
- ref_lucide_react
- client.ts
- useCortexData.ts
- EventSidebar.tsx
- tenant_http_helpers.py
- ConversationTurn
- colors.ts
- iam.ts
- Brain
- credentials.js
- GitLabPlatform
- brain.py
- App.tsx
- main.py
- tool_gates.py
- gemini_client.py
- EventRepository
- ReconcileScheduler
- llm/__init__.py
- infer_tenant_stamp
- slack_onboarding.py
- ref_react
- EventEvidence
- Archivist
- cli-executor.js
- ws-client.js
- jenkins-mcp.js
- ._append_and_broadcast
- src/models.py
- Headhunter
- TopologyRepository
- _run
- nightwatcher_tools.py
- handlers_integration.py
- VcsPlatformPort
- ._process_with_llm
- formatter.py
- _BrainToolContext
- StreamGrid.tsx
- is_tenancy_enforced
- context_parts.py
- runtime.py
- dispatch.py
- KargoObserver
- ._drain_platform_phase_ab
- storage-recycler.js
- get_quota_registry
- ArchitectureGraph.tsx
- AgentClient
- EventDocument
- KnowledgeGraphStore
- build_obs_point_pred
- live_api_adapter.py
- TokenMeter
- .get_graph_data
- TaskTokenRedisAdapter
- useTimeKeeper.ts
- HeadhunterJira
- SlackChannel
- KubernetesSpawnHealthAdapter
- TaskTokenPort
- create_schedule
- event_to_markdown
- VectorStore
- fileAttachments.ts
- ._poll_pr_feedback
- ._ingest_dm
- BoolOutcome
- NightwatcherObserver
- SlackAccessGate
- JenkinsObserver
- EphemeralProvisioner
- DashboardWSAdapter
- llm_error_classifier.py
- StateWatcher
- _handle_wake_register
- RedisAuthzCache
- JenkinsAdapter
- BrainSkillLoader
- types.py
- ArgoCDObserver
- ._handle_tool_call
- GitHubPlatform
- ._poll_issues
- start_headhunter_task
- BaseModel
- OperationTimeline.tsx
- jira_incident.py
- TokenUtilizationPage.tsx
- dispatch_to_agent
- .create_platform_event
- claude-guard.js
- cli-setup.js
- .websocket_handler
- PulseBatch
- ScheduleCreateRequest
- reconcile.py
- AgentRegistry
- Any
- SlackIamNotifier
- state.js
- ReflexSearcher
- .queue_item
- HeadhunterCircuitBreaker
- build_onboarding_cta_blocks
- search_reports
- GitHubAppAuth
- catalog-skills.js
- JarvisPeerPort
- resolve_slack_principal
- ObservationRepository
- ArchitectureEvent
- state/__init__.py
- EscalationRepository
- LiveAPIAdapter
- OIDCKeyAdapter
- .enforce_domain_override
- BrainIntrospectionPort
- .poll_review_feedback_all_installations
- approval_blocks.py
- d8_task_token.py
- nightwatcher_prompt.py
- JenkinsPlatformPort
- ._discover
- ._fetch_checks_and_legacy_status
- .replay_stashed_prompt
- MultiInstallationManager
- attachments.py
- prefix_builder.py
- AgentSessionStore
- ._process_candidates
- ScheduleRepository
- AsyncGitHubClient
- spawn_event_namer_task
- _prepare_console_tail
- ._connect
- FilterRule
- evaluate_gates
- IdleTimeoutManager
- attachment_limits.py
- usage-tracker.js
- generate_map.py
- RegNonceSecretPort
- Aligner
- _paginate_github_get
- _sanitize_analysis_text
- K8sNonceSecretAdapter
- build_gate_context
- IncidentAdapterPort
- AuthzCachePort
- GitLabTokenAuth
- has_unevaluated_close_blocker
- routes/kargo.py
- .has_reeval_signal
- _get_canonical_or_alias
- list_shifts
- useDeferCountdown.ts
- ._clear_recovered_group_flags
- ._triage_and_build_evidence
- get_kg_store
- ConversationMessage
- TimeKeeperObserver
- CortexRepository
- adf_to_markdown
- subreaper.py
- BoundedEventStampCache
- update_notebook_note
- HeadhunterItemActionRequest
- llm_stats
- io
- Pulse
- OIDCKeyPrewarmMiddleware
- get_notebook
- dex_proxy
- extract_jira_context
- ChatEventRequest
- ._current_binding_maps
- delete_notebook_note
- _WSFrameFilter
- _cache_gen
- estimate_content_tokens
- get_intermediate_tools
- ApprovalCommitResult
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
- `_process_decision()` --uses--> `UserContext`  [INFERRED]
  src/channels/slack_approvals.py → src/auth.py
- `dismiss_proposals()` --uses--> `UserContext`  [INFERRED]
  src/routes/cognitive_graph.py → src/auth.py
- `_assert_schedule_mutate()` --uses--> `UserContext`  [INFERRED]
  src/routes/timekeeper.py → src/auth.py
- `create_schedule()` --uses--> `UserContext`  [INFERRED]
  src/routes/timekeeper.py → src/auth.py
- `delete_schedule()` --uses--> `UserContext`  [INFERRED]
  src/routes/timekeeper.py → src/auth.py

## Import Cycles
- None detected.

## Communities (273 total, 162 thin omitted)

### Community 0 - "queue.py"
Cohesion: 0.02
Nodes (146): _expired_principal(), _strip_expired_roles(), redact_error_text(), can_append_message(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user() (+138 more)

### Community 1 - "iam/models.py"
Cohesion: 0.02
Nodes (85): MemoryOnboardingMixin, InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError (+77 more)

### Community 2 - "typing"
Cohesion: 0.03
Nodes (34): _secret_name(), _get_reg_lock(), _heartbeat(), resolve_lesson_source_team_id(), _sanitize_lesson_text(), PlatformBreakerStatus, PlatformSnapshot, _safe_int() (+26 more)

### Community 3 - "PrincipalContext"
Cohesion: 0.04
Nodes (62): is_effective_iam_active(), require_iam_enabled(), require_platform_admin(), invalidate_binding_cache(), get_task_token_missing_counts(), IAMError, IAMInternalError, IdpManagedError (+54 more)

### Community 5 - "ref_lucide_react"
Cohesion: 0.03
Nodes (120): createChatEvent(), enforceCasualDomain(), getAgents(), getEventReport(), notifyOnboardingRequired(), updateEventTitle(), AgentRegistryEntry, ApprovalErrorKind (+112 more)

### Community 6 - "client.ts"
Cohesion: 0.02
Nodes (128): ApiError, bulkDeleteObservations(), deleteNote(), deleteObservation(), exportObservations(), ExtractionResult, generateObservationsReport(), getCurrentShift() (+120 more)

### Community 7 - "useCortexData.ts"
Cohesion: 0.03
Nodes (120): getCognitiveGraph(), getCortexActivity(), getEventPulses(), getKGServiceDetail(), getKGServices(), getKGStats(), getKnowledgeById(), getMemory() (+112 more)

### Community 8 - "EventSidebar.tsx"
Cohesion: 0.04
Nodes (114): closeEvent(), dispatchOpsError(), getActiveEvents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getHeadhunterPending(), getHeadhunterStatus() (+106 more)

### Community 9 - "tenant_http_helpers.py"
Cohesion: 0.04
Nodes (47): get_blackboard(), get_pulse_tracker(), extract_requested_scope(), is_verified_global_task_token_for_event(), task_token_allows_private_event(), FlowMetricsResponse, dismiss_proposals(), DismissRequest (+39 more)

### Community 10 - "ConversationTurn"
Cohesion: 0.05
Nodes (49): emit_tool_result(), _safe_int(), handle_inspect_event(), _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent() (+41 more)

### Community 11 - "colors.ts"
Cohesion: 0.04
Nodes (75): getReport(), getReports(), submitFeedback(), ApprovalResolution, MessageStatus, ReportFull, ReportMeta, SubjectType (+67 more)

### Community 12 - "iam.ts"
Cohesion: 0.08
Nodes (84): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+76 more)

### Community 13 - "Brain"
Cohesion: 0.03
Nodes (5): Brain, _event_token_tenant(), _select_dispatch_tier(), DispatchMeta, event_session_tenant_kwargs()

### Community 14 - "credentials.js"
Cohesion: 0.05
Nodes (81): removeAgyMcpServer(), removeClaudeMcpServer(), resolveCommand(), writeAgyMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto (+73 more)

### Community 15 - "GitLabPlatform"
Cohesion: 0.05
Nodes (7): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 16 - "brain.py"
Cohesion: 0.05
Nodes (44): _batch_is_terminal_for_flush(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _close_unanswered_fc() (+36 more)

### Community 17 - "App.tsx"
Cohesion: 0.04
Nodes (62): dismissProposals(), EnhancementProposal, getConfig(), getEvents(), getHandoffReports(), getProposals(), getWSAuthFailureCallback(), HandoffReport (+54 more)

### Community 18 - "main.py"
Cohesion: 0.04
Nodes (34): Architect, Developer, SysAdmin, set_oidc_adapter(), get_aligner(), get_architect(), get_argocd_observer(), get_developer() (+26 more)

### Community 19 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 20 - "gemini_client.py"
Cohesion: 0.05
Nodes (25): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+17 more)

### Community 22 - "ReconcileScheduler"
Cohesion: 0.04
Nodes (8): get_token_meter(), FlowCollector, FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 23 - "llm/__init__.py"
Cohesion: 0.05
Nodes (13): ClaudeAdapter, create_adapter(), get_quota_tracker(), _parse_priority_aging_sec(), QuotaExhaustedError, QuotaTracker, RequestExceedsBurstError, Reservation (+5 more)

### Community 24 - "infer_tenant_stamp"
Cohesion: 0.07
Nodes (32): extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), resolve_slack_intake_stamp(), _can_access(), can_mutate_tenant_item(), can_view_tenant_item() (+24 more)

### Community 25 - "slack_onboarding.py"
Cohesion: 0.07
Nodes (30): parse_onboarding_view_state(), extract_action_context(), extract_action_fields(), extract_selected_option(), get_slack_user_context(), post_slack_ephemeral_error(), split_approval_value(), handle_submit() (+22 more)

### Community 26 - "ref_react"
Cohesion: 0.07
Nodes (54): applyLessons(), approveEvent(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), ExtractedCorrection (+46 more)

### Community 27 - "EventEvidence"
Cohesion: 0.06
Nodes (26): turn_to_parts(), _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block() (+18 more)

### Community 29 - "cli-executor.js"
Cohesion: 0.07
Nodes (52): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+44 more)

### Community 30 - "ws-client.js"
Cohesion: 0.06
Nodes (50): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+42 more)

### Community 31 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 32 - "._append_and_broadcast"
Cohesion: 0.06
Nodes (9): on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _is_participant_turn(), _sanitize_error_text(), get_registry_and_bridge() (+1 more)

### Community 33 - "src/models.py"
Cohesion: 0.06
Nodes (19): handle_classify_event(), handle_request_user_approval(), IdleTimeoutPort, ApprovalOption, EventStatus, EventType, HealthStatus, MessageStatus (+11 more)

### Community 34 - "Headhunter"
Cohesion: 0.06
Nodes (4): Headhunter, VcsContext, _NoAliasSafeLoader, _validate_plan_yaml()

### Community 35 - "TopologyRepository"
Cohesion: 0.05
Nodes (7): GraphResponse, Service, Snapshot, TopologySnapshot, get_topology(), list_services(), TopologyRepository

### Community 36 - "_run"
Cohesion: 0.08
Nodes (6): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 37 - "nightwatcher_tools.py"
Cohesion: 0.08
Nodes (23): PulseContext, ShiftIncident, ShiftInvestigation, extract_full_links(), build_extend_tool(), build_report_tool(), build_summary_tool(), execute_tool() (+15 more)

### Community 38 - "handlers_integration.py"
Cohesion: 0.07
Nodes (25): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+17 more)

### Community 39 - "VcsPlatformPort"
Cohesion: 0.06
Nodes (3): HeadhunterOperationError, VcsWorkItem, VcsPlatformPort

### Community 40 - "._process_with_llm"
Cohesion: 0.04
Nodes (5): _BatchContext, _ensure_recall_tool_if_needed(), _QuotaShedState, RepetitionCollapse, _retry_backoff_delay()

### Community 41 - "formatter.py"
Cohesion: 0.07
Nodes (21): build_access_denied_home_view(), build_home_tab_view(), _context_line(), create_feedback_block(), extract_tables(), _replace(), _format_attachments_summary(), format_event_summary() (+13 more)

### Community 43 - "StreamGrid.tsx"
Cohesion: 0.08
Nodes (40): AgentStreamCard(), AgentStreamCardProps, MessageCards(), Dashboard(), GridTile(), GridTileProps, TileType, InlineMarkdownViewer() (+32 more)

### Community 44 - "is_tenancy_enforced"
Cohesion: 0.06
Nodes (19): compute_dispatch_backpressure(), _safe_int_env(), _coerce_turn_int(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled() (+11 more)

### Community 45 - "context_parts.py"
Cohesion: 0.06
Nodes (20): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), extract_model_parts() (+12 more)

### Community 46 - "runtime.py"
Cohesion: 0.07
Nodes (18): collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop(), init_iam_lifespan() (+10 more)

### Community 47 - "dispatch.py"
Cohesion: 0.08
Nodes (18): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled(), _parse_ceiling_ratio() (+10 more)

### Community 48 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 49 - "._drain_platform_phase_ab"
Cohesion: 0.08
Nodes (9): _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue(), _try_queue_issue() (+1 more)

### Community 50 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 51 - "get_quota_registry"
Cohesion: 0.09
Nodes (19): Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, get_quota_registry(), acquire_raw_genai(), extract_genai_usage() (+11 more)

### Community 52 - "ArchitectureGraph.tsx"
Cohesion: 0.07
Nodes (31): HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout(), ArchitectureGraph(), ArchitectureGraphInner() (+23 more)

### Community 53 - "AgentClient"
Cohesion: 0.06
Nodes (5): AgentClient, _check_security(), safe_execution(), wrapper(), SecurityError

### Community 54 - "EventDocument"
Cohesion: 0.05
Nodes (6): EventDocument, _build_active_row(), _defer_timeline_fields(), _has_active_subscription(), _serialize_evidence(), _serialize_summary_row()

### Community 55 - "KnowledgeGraphStore"
Cohesion: 0.09
Nodes (9): _format_graph_context(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire(), KnowledgeGraphStore, _sanitize() (+1 more)

### Community 56 - "build_obs_point_pred"
Cohesion: 0.06
Nodes (12): render_pdf(), build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations() (+4 more)

### Community 57 - "live_api_adapter.py"
Cohesion: 0.07
Nodes (9): _is_event_closed_or_missing(), _auto_complete_step(), _canonical_role(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id(), BrainLifecyclePort (+1 more)

### Community 58 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 59 - ".get_graph_data"
Cohesion: 0.06
Nodes (5): AppNode, GraphNode, TicketNode, calculate_health_from_argocd(), infer_node_type()

### Community 60 - "TaskTokenRedisAdapter"
Cohesion: 0.12
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 61 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (23): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+15 more)

### Community 64 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.09
Nodes (4): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult

### Community 65 - "TaskTokenPort"
Cohesion: 0.12
Nodes (11): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _is_conn_or_pod_poisoned(), _restore_reg_nonce_quietly() (+3 more)

### Community 66 - "create_schedule"
Cohesion: 0.07
Nodes (7): _assert_schedule_mutate(), create_schedule(), delete_schedule(), get_schedule(), list_schedules(), toggle_schedule(), update_schedule()

### Community 67 - "event_to_markdown"
Cohesion: 0.10
Nodes (12): _resolve_maintainer_enum(), CIAnalysis, _esc(), _esc_join(), event_to_markdown(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed() (+4 more)

### Community 68 - "VectorStore"
Cohesion: 0.08
Nodes (3): _decode_cursor(), _encode_cursor(), VectorStore

### Community 69 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 70 - "._poll_pr_feedback"
Cohesion: 0.08
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 71 - "._ingest_dm"
Cohesion: 0.11
Nodes (8): admit_slack_user(), _safe_stash(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), on_dm_message(), fallback_title()

### Community 73 - "NightwatcherObserver"
Cohesion: 0.11
Nodes (6): ShiftReport, _append_user_turn(), _env_float(), _env_int(), NightwatcherObserver, _finalize_analysis_handover()

### Community 78 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 79 - "StateWatcher"
Cohesion: 0.10
Nodes (3): _QueueEntry, StateWatcher, _Subscription

### Community 80 - "_handle_wake_register"
Cohesion: 0.11
Nodes (4): _handle_wake_register(), consume_wake_task(), _dispatch_timeout_s(), TaskBridge

### Community 81 - "RedisAuthzCache"
Cohesion: 0.14
Nodes (5): _needs_idp_upgrade(), AuthzCacheSubscriber, is_break_glass(), rebind_principal(), RedisAuthzCache

### Community 84 - "types.py"
Cohesion: 0.11
Nodes (12): _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), parse_timeout_env(), _patch_enum_fields(), process_stream_call_syntax_buffer(), resolve_stream_timeouts(), set_incident_options() (+4 more)

### Community 90 - "BaseModel"
Cohesion: 0.09
Nodes (11): ChatRequest, ChatResponse, EventMetrics, GraphEdge, Metrics, RefineRequest, RefineResponse, ReportMeta (+3 more)

### Community 91 - "OperationTimeline.tsx"
Cohesion: 0.13
Nodes (21): ArchitectureEvent, ArgoCDOperation, EVENT_LABELS, EventItem(), EventItemProps, healthTone(), lastOperationSummary(), NodeInspector() (+13 more)

### Community 92 - "jira_incident.py"
Cohesion: 0.12
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 93 - "TokenUtilizationPage.tsx"
Cohesion: 0.20
Nodes (17): getFlowHistory(), getLlmTelemetry(), FlowSnapshot, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES, SparkCard(), SparkCardProps (+9 more)

### Community 94 - "dispatch_to_agent"
Cohesion: 0.15
Nodes (4): AgentConnection, _build_prompt(), dispatch_to_agent(), send_cancel()

### Community 96 - "claude-guard.js"
Cohesion: 0.15
Nodes (18): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+10 more)

### Community 97 - "cli-setup.js"
Cohesion: 0.13
Nodes (20): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+12 more)

### Community 99 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 101 - "reconcile.py"
Cohesion: 0.18
Nodes (10): generate_phase_tool_map(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main() (+2 more)

### Community 103 - "Any"
Cohesion: 0.17
Nodes (6): _process_decision(), _PlanDecision, handle_approve(), handle_approve_sha(), handle_reject(), ApprovalResolution

### Community 105 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 109 - "build_onboarding_cta_blocks"
Cohesion: 0.17
Nodes (5): build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 110 - "search_reports"
Cohesion: 0.13
Nodes (6): list_reports(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports(), _serve_spa(), _match()

### Community 111 - "GitHubAppAuth"
Cohesion: 0.13
Nodes (3): _find_pem_file(), get_github_auth(), GitHubAppAuth

### Community 112 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 115 - "resolve_slack_principal"
Cohesion: 0.15
Nodes (7): get_user_from_slack(), build_onboarding_home_tab_view(), handle_app_home_opened(), can_slack_user_mutate_event(), filter_slack_events_for_user(), resolve_slack_principal(), _degraded()

### Community 126 - "approval_blocks.py"
Cohesion: 0.24
Nodes (11): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+3 more)

### Community 127 - "d8_task_token.py"
Cohesion: 0.17
Nodes (7): _build_principal(), extract_task_token(), record_task_token_missing(), reset_task_token_missing_counts(), resolve_task_caller(), TaskTokenResolution, TaskTokenClaims

### Community 128 - "nightwatcher_prompt.py"
Cohesion: 0.14
Nodes (7): StagedEscalation, build_manifest_table(), build_report_iteration_prompt(), build_summary_prompt(), build_system_prompt(), extract_event_links(), normalize_gitlab_host()

### Community 129 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 132 - ".replay_stashed_prompt"
Cohesion: 0.22
Nodes (6): _refresh_home(), claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt()

### Community 135 - "attachments.py"
Cohesion: 0.30
Nodes (8): _parse_ws_attachments(), TurnAttachment, AttachmentValidationError, is_credential_file(), sanitize_declared_mime(), validate_image_attachment(), _validate_one(), validate_turn_attachments()

### Community 136 - "prefix_builder.py"
Cohesion: 0.23
Nodes (5): build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes(), sha8_json(), sha8_text()

### Community 137 - "AgentSessionStore"
Cohesion: 0.23
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 141 - "spawn_event_namer_task"
Cohesion: 0.18
Nodes (4): generate_event_title(), get_adapter(), _get_semaphore(), spawn_event_namer_task()

### Community 142 - "_prepare_console_tail"
Cohesion: 0.15
Nodes (6): _annotation_replace(), _strip_pipeline_annotations(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_console_tail()

### Community 145 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 147 - "attachment_limits.py"
Cohesion: 0.31
Nodes (7): _data_url(), enforce_event_attachment_budget(), _kind(), sanitize_attachment_filename(), _size(), strip_bidi_and_control(), _text_content()

### Community 148 - "usage-tracker.js"
Cohesion: 0.26
Nodes (10): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+2 more)

### Community 149 - "generate_map.py"
Cohesion: 0.21
Nodes (5): _enumerate_gates(), _GateInfo, _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 155 - "_paginate_github_get"
Cohesion: 0.20
Nodes (4): is_shared_installation_manager(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 158 - "_sanitize_analysis_text"
Cohesion: 0.20
Nodes (5): _clamp_confidence(), _sanitize_analysis_text(), _strip_newlines(), _validate_analysis(), _validate_triage_entry()

### Community 161 - "build_gate_context"
Cohesion: 0.18
Nodes (5): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len(), decay_cutoff_index(), get_decay_epoch_size()

### Community 168 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 169 - "routes/kargo.py"
Cohesion: 0.24
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 174 - "useDeferCountdown.ts"
Cohesion: 0.47
Nodes (7): DeferCountdownState, useDeferCountdown(), computeDeferProgress(), DeferTimeline, formatDeferRemaining(), inferDeferFromConversation(), resolveDeferTimeline()

### Community 180 - "get_kg_store"
Cohesion: 0.32
Nodes (4): get_kg_store(), get_service_detail(), get_stats(), list_services()

### Community 185 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 186 - "subreaper.py"
Cohesion: 0.38
Nodes (3): handler(), main(), setup_subreaper()

## Knowledge Gaps
- **162 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `queue.py`, `typing`, `tenant_http_helpers.py`, `ConversationTurn`, `Brain`, `brain.py`, `main.py`, `infer_tenant_stamp`, `EventEvidence`, `src/models.py`, `TopologyRepository`, `nightwatcher_tools.py`, `is_tenancy_enforced`, `get_quota_registry`, `EventDocument`, `build_obs_point_pred`, `live_api_adapter.py`, `.get_graph_data`, `HeadhunterJira`, `create_schedule`, `NightwatcherObserver`, `DashboardWSAdapter`, `BrainSkillLoader`, `BaseModel`, `PulseBatch`, `ScheduleCreateRequest`, `Any`, `search_reports`, `ArchitectureEvent`, `state/__init__.py`, `LiveAPIAdapter`, `nightwatcher_prompt.py`, `._validate_gitlab_ids`, `attachments.py`, `ScheduleRepository`, `spawn_event_namer_task`, `attachment_limits.py`, `._filter_journal_entry`, `list_shifts`, `ConversationMessage`, `._update_event_vcs_context`, `update_notebook_note`, `get_notebook`, `._restage_pending_signal`, `._stage_pending_signal`, `._count_pending`, `._downsample_snapshots`, `.is_github_pr_feedback_seen`, `delete_notebook_note`, `.cleanup_stale_services`, `._drain_pending`, `.drain_notes`, `.get_edge_metadata`, `ApprovalCommitResult`, `.add_edge_with_metadata`, `.clear_github_issue_processed`, `.clear_jenkins_last_outage_fingerprint`, `.clear_jira_mission_state`, `.count_pending_escalations`, `.delete_slack_mapping`, `.get_github_issue_processed`, `.get_github_pr_sha`, `.get_handoff_reports`, `.get_jenkins_last_alerted_build`, `.get_or_set_github_review_response_watermark`, `.get_proposals`, `.has_drained_notes`, `._infer_protocol_from_type`, `.mark_feedback_note_sent`, `.mark_turn_status`, `.mark_turns_delivered`, `.mark_wakeup_notes_seen`, `.persist_shift_report`, `.restage_orphans`, `.stage_escalation`, `.update_event_phase`, `.update_event_slack_context`, `.update_service_discovery`?**
  _High betweenness centrality (0.141) - this node is a cross-community bridge._
- **Are the 97 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 97 INFERRED edges - model-reasoned connections that need verification._
- **Should `queue.py` be split into smaller, more focused modules?**
  _Cohesion score 0.017024688595509808 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `queue.py`, `typing`, `BlackboardState`, `Brain`, `GitLabPlatform`, `brain.py`, `attachment_limits.py`, `EventRepository`, `infer_tenant_stamp`, `Aligner`, `EventEvidence`, `._append_and_broadcast`, `src/models.py`, `handlers_integration.py`, `._process_with_llm`, `formatter.py`, `is_tenancy_enforced`, `context_parts.py`, `EventDocument`, `live_api_adapter.py`, `SlackChannel`, `._notify_active_events`, `._poll_pr_feedback`, `._ingest_dm`, `DashboardWSAdapter`, `._handle_tool_call`, `GitHubPlatform`, `BaseModel`, `.append_and_broadcast`, `.websocket_handler`, `ScheduleCreateRequest`, `ApprovalCommitResult`, `Any`, `LiveAPIAdapter`, `.enforce_domain_override`, `approval_blocks.py`?**
  _High betweenness centrality (0.039) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `iam/models.py` be split into smaller, more focused modules?**
  _Cohesion score 0.0213467369406402 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `queue.py`, `PrincipalContext`, `BlackboardState`, `attachments.py`, `prefix_builder.py`, `AgentSessionStore`, `ConversationTurn`, `brain.py`, `IdleTimeoutManager`, `main.py`, `._filter_journal_entry`, `ReconcileScheduler`, `infer_tenant_stamp`, `EventEvidence`, `._append_and_broadcast`, `src/models.py`, `._resolve_llm_params`, `._process_with_llm`, `is_tenancy_enforced`, `EventDocument`, `event_to_markdown`, `Pulse`, `._escalation_blocked`, `DashboardWSAdapter`, `StateWatcher`, `BrainSkillLoader`, `._count_global_wip`, `._sweep_waiting_approval_zombies`, `.append_and_broadcast`, `.next_turn_number`, `.set_headhunter_close_signal`, `PulseBatch`, `ReflexSearcher`, `JarvisPeerPort`, `.enforce_domain_override`, `BrainIntrospectionPort`?**
  _High betweenness centrality (0.034) - this node is a cross-community bridge._