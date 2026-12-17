# Graph Report - Blackboard  (2026-12-17)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7982 nodes · 21675 edges · 234 communities (139 shown, 95 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1750 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `0cb93d30`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- main.py
- Brain
- queue.py
- PrincipalContext
- client.ts
- GitHubPlatform
- GitLabPlatform
- useQueue.ts
- blackboard.py
- typing
- tenant_http_helpers.py
- Headhunter
- IAMDatabasePool
- fetchApi
- EventEvidence
- LiveAPIAdapter
- iam/models.py
- AssistanceRequestRecord
- headhunter.py
- credentials.js
- brain.py
- logging
- tool_gates.py
- EventRepository
- ref_react
- colors.ts
- EventDocument
- Archivist
- ReconcileScheduler
- formatter.py
- App.tsx
- WorkspaceInspector.tsx
- TopologyRepository
- archive_models.py
- archive_item.py
- TurnBubble.tsx
- ws-client.js
- jenkins-mcp.js
- cli-executor.js
- BrainSkillLoader
- EventSidebar.tsx
- reject_event
- GeminiAdapter
- useMemory.ts
- DashboardWSAdapter
- ArchitectureGraph.tsx
- infer_tenant_stamp
- types.py
- archive_sweeper.py
- EventDrillDown.tsx
- context_parts.py
- _BrainToolContext
- archive_pool.py
- KnowledgeGraphStore
- StreamGrid.tsx
- time
- sanitize_untrusted_line
- agent_ws_handler.py
- IAMRepositoryPort
- ScheduleRepository
- KargoObserver
- asyncio
- live_api_adapter.py
- AgentRegistry
- re
- ._poll_pr_feedback
- storage-recycler.js
- CortexGraph.tsx
- ConversationTurn
- KubernetesSpawnHealthAdapter
- vcs_approval.py
- json
- EphemeralProvisioner
- slack_iam_actions.py
- JenkinsObserver
- reports.py
- TaskTokenRedisAdapter
- TokenMeter
- _run
- handlers_dispatch.py
- is_tenancy_enforced
- ToolContext
- ArchiveTenantFilter
- useTimeKeeper.ts
- slack.py
- PulseBatch
- ColdLookupStatus
- ClaudeAdapter
- QuotaTracker
- EscalationRepository
- observations_mgmt.py
- SlackAccessGate
- useCortexData.ts
- attachments.py
- TokenUsage
- state/__init__.py
- ArgoCDObserver
- llm_error_classifier.py
- cli-setup.js
- StateWatcher
- JenkinsAdapter
- VectorStore
- IAMError
- archive_rebuild.py
- TokenUtilizationPage.tsx
- GitHubAppAuth
- ws_tenancy.py
- archivist.py
- NightwatcherObserver
- AsyncGitHubClient
- SlackIamNotifier
- nightwatcher_tools.py
- claude-guard.js
- state.js
- jenkins.py
- ReflexSearcher
- HeadhunterCircuitBreaker
- _sanitize_analysis_text
- .broadcast_handler
- reconcile.py
- topology_assembler.py
- TaskBridge
- create_adapter
- HeadhunterJira
- catalog-skills.js
- JarvisPeerPort
- utils/__init__.py
- start_headhunter_task
- schema.py
- ObservationRepository
- archive_raw_sha1.py
- slack_iam_blocks.py
- ArchitectureEvent
- OIDCKeyAdapter
- resolve_active_queue_caller
- MultiInstallationManager
- K8sNonceSecretAdapter
- ._poll_and_stage
- AgentSessionStore
- Aligner
- create_schedule
- generate_map.py
- handlers_planning.py
- IncidentAdapterPort
- nightwatcher.py
- PgEventArchiveRepository
- FilterRule
- tenant_tail.py
- evaluate_gates
- IdleTimeoutManager
- NeuronInfoPanel.tsx
- adf_to_markdown
- has_unevaluated_close_blocker
- ._run_report_cart
- nightwatcher_prompt.py
- usage-tracker.js
- dispatch.py
- GitLabTokenAuth
- ._post_agent_recall
- ._clear_recovered_group_flags
- ._triage_and_build_evidence
- routes/kargo.py
- HeadhunterItemActionRequest
- SchemaGuard
- .has_reeval_signal
- _get_canonical_or_alias
- ._run_analysis_loop
- BrainLifecyclePort
- list_shifts
- ArchiveReportWriter
- useDeferCountdown.ts
- TimeKeeperObserver
- subreaper.py
- ._detect_repetition_collapse
- update_notebook_note
- llm_stats
- followup_context.py
- io
- .request_stabilization_watch
- _append_user_turn
- build_gate_context
- rename_observation
- LLMPort
- agent_ws_endpoint
- _safe_int_env
- delete_notebook_note
- estimate_content_tokens
- get_intermediate_tools
- _PlanDecision
- findDuplicateJsonKeys.ts
- gh-wrapper.sh
- huddleSendMessage.sh
- sendResults.sh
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
1. `BlackboardState` - 392 edges
2. `Brain` - 182 edges
3. `ConversationTurn` - 164 edges
4. `PrincipalContext` - 153 edges
5. `EventDocument` - 137 edges
6. `ToolContext` - 104 edges
7. `EventRepository` - 102 edges
8. `GitHubPlatform` - 102 edges
9. `GateContext` - 100 edges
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

## Communities (234 total, 95 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (4): _filter_journal_entries_for_caller(), get_report(), BlackboardState, _match()

### Community 1 - "main.py"
Cohesion: 0.02
Nodes (55): Architect, AgentClient, Developer, __getattr__(), set_incident_options(), safe_execution(), wrapper(), SecurityError (+47 more)

### Community 2 - "Brain"
Cohesion: 0.02
Nodes (9): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _is_automated_nudge(), _sanitize_error_text(), DispatchMeta (+1 more)

### Community 3 - "queue.py"
Cohesion: 0.03
Nodes (84): get_token_meter(), get_archivist(), get_brain(), _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items(), apply_lessons(), ApproveRequest (+76 more)

### Community 4 - "PrincipalContext"
Cohesion: 0.04
Nodes (54): resolve_principal(), assert_onboarded(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), PrincipalContext (+46 more)

### Community 5 - "client.ts"
Cohesion: 0.02
Nodes (127): ApiError, bulkDeleteObservations(), deleteNote(), deleteObservation(), exportObservations(), ExtractionResult, generateObservationsReport(), getCurrentShift() (+119 more)

### Community 6 - "GitHubPlatform"
Cohesion: 0.03
Nodes (6): GitHubPlatform, _add_fail(), _poll_one(), _poll_one(), BoolOutcome, resolve_event_domain()

### Community 7 - "GitLabPlatform"
Cohesion: 0.04
Nodes (7): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _valid_positive_int(), get_gitlab_auth()

### Community 8 - "useQueue.ts"
Cohesion: 0.05
Nodes (97): getActiveEvents(), getAlignerPending(), getClosedEvents(), getEventDocument(), getEvents(), getFlowMetrics(), getGraphData(), getHeadhunterPending() (+89 more)

### Community 9 - "blackboard.py"
Cohesion: 0.03
Nodes (43): resolve_approval_identity(), AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ChatRequest, ChatResponse, CIAnalysis (+35 more)

### Community 10 - "typing"
Cohesion: 0.03
Nodes (27): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter, _env_flag(), UserContext, _aggregate_wip_by_team(), _norm_wip_team(), dex_proxy() (+19 more)

### Community 11 - "tenant_http_helpers.py"
Cohesion: 0.04
Nodes (50): require_authenticated_if_enabled(), get_blackboard(), get_kg_store(), get_pulse_tracker(), has_stateless_approver(), _lower_set(), extract_requested_scope(), is_verified_global_task_token_for_event() (+42 more)

### Community 12 - "Headhunter"
Cohesion: 0.04
Nodes (12): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+4 more)

### Community 13 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (49): IAMNotFoundError, TeamMembershipClaim, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins() (+41 more)

### Community 14 - "fetchApi"
Cohesion: 0.08
Nodes (90): approveEvent(), fetchApi(), getSchedule(), rejectEvent(), bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam() (+82 more)

### Community 15 - "EventEvidence"
Cohesion: 0.04
Nodes (21): get_user_from_slack(), format_event_summary(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel, handle_app_home_opened(), handle_app_mention(), handle_approve() (+13 more)

### Community 16 - "LiveAPIAdapter"
Cohesion: 0.03
Nodes (3): _is_event_closed_or_missing(), _is_private_event(), LiveAPIAdapter

### Community 17 - "iam/models.py"
Cohesion: 0.05
Nodes (20): parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email() (+12 more)

### Community 18 - "AssistanceRequestRecord"
Cohesion: 0.05
Nodes (22): parse_onboarding_view_state(), register_onboarding_handlers(), _handle_view(), MemoryOnboardingMixin, IAMForbiddenError, IAMValidationError, DecisionOutcome, normalize_vcs_username() (+14 more)

### Community 19 - "headhunter.py"
Cohesion: 0.03
Nodes (20): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+12 more)

### Community 20 - "credentials.js"
Cohesion: 0.05
Nodes (78): removeAgyMcpServer(), removeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner() (+70 more)

### Community 21 - "brain.py"
Cohesion: 0.04
Nodes (41): _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _close_unanswered_fc(), _collect_turn_overlay_part() (+33 more)

### Community 22 - "logging"
Cohesion: 0.04
Nodes (26): _expired_principal(), _strip_expired_roles(), can_append_message(), can_override_domain(), can_rename_event(), _normalize_email(), has_stateless_admin(), _is_external_d8_request() (+18 more)

### Community 23 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 25 - "ref_react"
Cohesion: 0.05
Nodes (61): createChatEvent(), getAgents(), updateEventTitle(), TurnAttachment, AgentRegistryPanel(), formatConnectedSince(), ApprovalWriteInBox(), Props (+53 more)

### Community 26 - "colors.ts"
Cohesion: 0.06
Nodes (50): getReport(), getReports(), ReportFull, ReportMeta, DeferCountdownBar(), CompactCardStrip(), EventHistory(), TimeRange (+42 more)

### Community 27 - "EventDocument"
Cohesion: 0.03
Nodes (15): _batch_is_terminal_for_flush(), _BatchContext, compute_dispatch_backpressure(), _ensure_recall_tool_if_needed(), _is_close_phase_fc(), _QuotaShedState, _retry_backoff_delay(), _wait_for_user_admissible() (+7 more)

### Community 29 - "ReconcileScheduler"
Cohesion: 0.04
Nodes (8): collect_redis_health(), FlowCollector, FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 30 - "formatter.py"
Cohesion: 0.06
Nodes (37): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+29 more)

### Community 31 - "App.tsx"
Cohesion: 0.05
Nodes (50): dismissProposals(), EnhancementProposal, getConfig(), getHandoffReports(), getProposals(), getWSAuthFailureCallback(), HandoffReport, setOnOnboardingRequired() (+42 more)

### Community 32 - "WorkspaceInspector.tsx"
Cohesion: 0.07
Nodes (56): CiContext, ConversationTurn, EventEvidence, TokenUsageDict, ChatInput(), CiContextCard(), CiContextCardProps, ConsoleTailBlock() (+48 more)

### Community 33 - "TopologyRepository"
Cohesion: 0.04
Nodes (4): Service, get_event_document(), report_tampering(), TopologyRepository

### Community 34 - "archive_models.py"
Cohesion: 0.07
Nodes (17): canonical_digest(), keyset_rows(), OutageSwitch, _as_dict(), build_summary_json(), dedup_turn_images(), _evidence(), _first_image_index() (+9 more)

### Community 35 - "archive_item.py"
Cohesion: 0.06
Nodes (10): build(), Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient() (+2 more)

### Community 36 - "TurnBubble.tsx"
Cohesion: 0.07
Nodes (47): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), submitFeedback(), ApprovalResolution, MessageStatus, ApprovalResolvedSummary() (+39 more)

### Community 37 - "ws-client.js"
Cohesion: 0.06
Nodes (51): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+43 more)

### Community 38 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 39 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 40 - "BrainSkillLoader"
Cohesion: 0.04
Nodes (4): BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort, BroadcastPort

### Community 41 - "EventSidebar.tsx"
Cohesion: 0.07
Nodes (53): HeadhunterTodo, Incident, AgentRegistryEntry, JenkinsPendingItem, JiraMission, KargoStageStatus, COLUMNS, PRIORITY_COLORS (+45 more)

### Community 42 - "reject_event"
Cohesion: 0.04
Nodes (6): can_approve_event(), PendingApproval, approve_event(), _map_decision_error_response(), reject_event(), _wake_brain_after_decision()

### Community 43 - "GeminiAdapter"
Cohesion: 0.07
Nodes (14): _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature(), GeminiAdapter (+6 more)

### Community 44 - "useMemory.ts"
Cohesion: 0.07
Nodes (50): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), ExtractedCorrection, ExtractedLesson (+42 more)

### Community 45 - "DashboardWSAdapter"
Cohesion: 0.09
Nodes (6): DashboardWSAdapter, _is_jwt_expired(), _split_bindings(), prompt_display_name(), _create_followup(), synthesize_attachment_seed_text()

### Community 46 - "ArchitectureGraph.tsx"
Cohesion: 0.06
Nodes (43): ArchitectureEvent, ArgoCDOperation, GraphResponse, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout() (+35 more)

### Community 47 - "infer_tenant_stamp"
Cohesion: 0.09
Nodes (21): _degraded_allowed(), resolve_slack_followup_stamp(), can_slack_user_mutate_event(), resolve_slack_intake_stamp(), resolve_slack_target_channel(), resolve_chat_stamp(), resolve_followup_stamp(), _can_access() (+13 more)

### Community 48 - "types.py"
Cohesion: 0.07
Nodes (22): reset_quota_registry(), RequestExceedsBurstError, _stale_reservation_ttl_s(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), LLMResponse, LLMStreamInterChunkTimeoutError (+14 more)

### Community 49 - "archive_sweeper.py"
Cohesion: 0.07
Nodes (11): IntervalGate, memory_ratio(), MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), relief_attempts(), ZsetKeysetCursor (+3 more)

### Community 50 - "EventDrillDown.tsx"
Cohesion: 0.08
Nodes (42): getEventPulses(), EventSource, BrainCore(), CortexDevPage(), devQueryClient, CortexHeartbeat(), CortexHeartbeatProps, ensureKeyframes() (+34 more)

### Community 51 - "context_parts.py"
Cohesion: 0.07
Nodes (21): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), extract_model_parts() (+13 more)

### Community 53 - "archive_pool.py"
Cohesion: 0.07
Nodes (11): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveUnavailableError, cold_tier_ready(), is_archive_unavailable(), is_missing_schema(), is_saturated() (+3 more)

### Community 54 - "KnowledgeGraphStore"
Cohesion: 0.09
Nodes (10): _format_graph_context(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), _acquire(), _acquire_public_slot(), KnowledgeGraphStore (+2 more)

### Community 55 - "StreamGrid.tsx"
Cohesion: 0.08
Nodes (39): AgentStreamCard(), AgentStreamCardProps, MessageCards(), Dashboard(), GridTile(), GridTileProps, TileType, EmptyState() (+31 more)

### Community 56 - "time"
Cohesion: 0.08
Nodes (22): _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller(), _is_positive_int() (+14 more)

### Community 57 - "sanitize_untrusted_line"
Cohesion: 0.08
Nodes (20): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+12 more)

### Community 58 - "agent_ws_handler.py"
Cohesion: 0.10
Nodes (16): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+8 more)

### Community 59 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (4): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, TeamRecord

### Community 60 - "ScheduleRepository"
Cohesion: 0.06
Nodes (6): ScheduleCreateRequest, ScheduledEvent, delete_schedule(), toggle_schedule(), update_schedule(), ScheduleRepository

### Community 61 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 62 - "asyncio"
Cohesion: 0.08
Nodes (19): invalidate_binding_cache(), collect_extra_lookup_groups(), on_iam_healthy(), _health_supervisor_loop(), init_iam_lifespan(), shutdown_iam_lifespan(), _stop_step(), JITIdentityReconciler (+11 more)

### Community 63 - "live_api_adapter.py"
Cohesion: 0.08
Nodes (18): _build_skill_refs(), record_token_usage(), get_quota_registry(), acquire_raw_genai(), extract_genai_usage(), finalize_raw_genai(), _int_field(), record_raw_genai_post_hoc() (+10 more)

### Community 64 - "AgentRegistry"
Cohesion: 0.10
Nodes (4): AgentConnection, AgentRegistry, dispatch_to_agent(), send_cancel()

### Community 65 - "re"
Cohesion: 0.09
Nodes (14): _safe_int(), _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), _format_bounded_journal(), handle_consult_deep_memory(), handle_lookup_journal() (+6 more)

### Community 67 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 68 - "CortexGraph.tsx"
Cohesion: 0.08
Nodes (34): AGENTS, DOMAINS, eventColor(), getExecutiveNeurons(), getStructuralEdges(), HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS (+26 more)

### Community 69 - "ConversationTurn"
Cohesion: 0.14
Nodes (28): emit_tool_result(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _emit_undelivered_tool_result(), handle_report_incident(), handle_ask_release_ai(), handle_comment_jira_issue() (+20 more)

### Community 70 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.07
Nodes (5): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 71 - "vcs_approval.py"
Cohesion: 0.09
Nodes (17): get_installation_manager(), normalize_gitlab_host(), resolve_ca_bundle(), _usable_ca_file(), ApprovalDriftResult, check_approval_sha_drift(), _effective_gitlab_context(), _effective_kargo_context() (+9 more)

### Community 72 - "json"
Cohesion: 0.10
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 73 - "EphemeralProvisioner"
Cohesion: 0.07
Nodes (4): RegNonceSecretPort, DispatchMetrics, EphemeralProvisioner, SpawnFailed

### Community 74 - "slack_iam_actions.py"
Cohesion: 0.10
Nodes (17): register_iam_action_handlers(), _handle_action(), _handle_open(), _resolve_and_submit(), derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token() (+9 more)

### Community 76 - "reports.py"
Cohesion: 0.08
Nodes (10): _extract_bearer_or_ws_token(), OIDCKeyPrewarmMiddleware, list_reports(), _report_filters(), _report_predicate(), reports_spa_no_slash(), reports_spa_with_slash(), search_reports() (+2 more)

### Community 77 - "TaskTokenRedisAdapter"
Cohesion: 0.12
Nodes (8): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 78 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 80 - "handlers_dispatch.py"
Cohesion: 0.09
Nodes (12): _consecutive_tpm_defers(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_select_agent(), _max_tpm_reserve_defers(), _resolve_escalation_scope() (+4 more)

### Community 81 - "is_tenancy_enforced"
Cohesion: 0.10
Nodes (16): _cache_gen(), _BindingSnapshot, current_cache_gen(), _current_gen(), get_all_team_slack_channels(), get_cached_bindings(), _get_lock(), _load_snapshot() (+8 more)

### Community 82 - "ToolContext"
Cohesion: 0.10
Nodes (7): _alert_wrapper_retrigger(), handle_classify_event(), handle_defer_event(), handle_hold_watch(), handle_request_user_approval(), handle_wait_for_jarvis(), ToolContext

### Community 83 - "ArchiveTenantFilter"
Cohesion: 0.08
Nodes (10): _indexed_at(), PgReportArchiveRepository, ensure_schema(), ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email() (+2 more)

### Community 84 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (23): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+15 more)

### Community 85 - "slack.py"
Cohesion: 0.11
Nodes (13): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt(), admit_slack_user(), _safe_stash() (+5 more)

### Community 86 - "PulseBatch"
Cohesion: 0.08
Nodes (5): Pulse, PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 87 - "ColdLookupStatus"
Cohesion: 0.09
Nodes (10): cold_lookup(), _found(), is_valid_event_id(), journal_event_ids(), lookup_event(), prefetch_journal_stamps(), _uses_tri_state(), ColdLookupResult (+2 more)

### Community 88 - "ClaudeAdapter"
Cohesion: 0.10
Nodes (4): ClaudeAdapter, Reservation, LLMChunk, delta()

### Community 89 - "QuotaTracker"
Cohesion: 0.08
Nodes (7): get_quota_tracker(), _parse_ceiling_ratio(), parse_tpm_limit(), QuotaPoolRegistry, _parse_priority_aging_sec(), QuotaExhaustedError, QuotaTracker

### Community 90 - "EscalationRepository"
Cohesion: 0.06
Nodes (3): CortexRepository, EscalationRepository, ReportArchiveRepository

### Community 91 - "observations_mgmt.py"
Cohesion: 0.09
Nodes (12): get_report_client(), render_pdf(), build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation() (+4 more)

### Community 93 - "useCortexData.ts"
Cohesion: 0.17
Nodes (26): getCognitiveGraph(), getCortexActivity(), getKGServiceDetail(), getKGServices(), getKGStats(), getKnowledgeById(), getMemory(), getRecentPulses() (+18 more)

### Community 94 - "attachments.py"
Cohesion: 0.16
Nodes (17): _parse_ws_attachments(), TurnAttachment, AttachmentValidationError, _data_url(), enforce_event_attachment_budget(), is_credential_file(), _kind(), sanitize_attachment_filename() (+9 more)

### Community 95 - "TokenUsage"
Cohesion: 0.11
Nodes (13): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), is_enmaas_enabled(), get_default_role_cli_map() (+5 more)

### Community 96 - "state/__init__.py"
Cohesion: 0.10
Nodes (6): _loop(), main(), touch_health(), sanitize_redis_port(), redis_selftest(), RedisClient

### Community 98 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 99 - "cli-setup.js"
Cohesion: 0.12
Nodes (24): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+16 more)

### Community 100 - "StateWatcher"
Cohesion: 0.10
Nodes (3): _QueueEntry, StateWatcher, _Subscription

### Community 102 - "VectorStore"
Cohesion: 0.11
Nodes (3): _decode_cursor(), _encode_cursor(), VectorStore

### Community 103 - "IAMError"
Cohesion: 0.12
Nodes (8): IAMError, IAMInternalError, list_my_pending_requests(), patch_my_preferences(), post_onboarding(), _require_ready_user(), OnboardingSubmitRequest, PreferencesPatchRequest

### Community 104 - "archive_rebuild.py"
Cohesion: 0.13
Nodes (7): bulk_read_scope(), clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, _one(), rebuild_streams()

### Community 105 - "TokenUtilizationPage.tsx"
Cohesion: 0.20
Nodes (17): getFlowHistory(), getLlmTelemetry(), FlowSnapshot, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES, SparkCard(), SparkCardProps (+9 more)

### Community 106 - "GitHubAppAuth"
Cohesion: 0.12
Nodes (3): _find_pem_file(), get_github_auth(), GitHubAppAuth

### Community 107 - "ws_tenancy.py"
Cohesion: 0.16
Nodes (8): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, matches_active_scope_filter(), normalize_resource_key()

### Community 108 - "archivist.py"
Cohesion: 0.13
Nodes (10): resolve_lesson_source_team_id(), _sanitize_lesson_text(), _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship (+2 more)

### Community 109 - "NightwatcherObserver"
Cohesion: 0.14
Nodes (4): ShiftReport, _env_float(), _env_int(), NightwatcherObserver

### Community 110 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 112 - "nightwatcher_tools.py"
Cohesion: 0.18
Nodes (11): ShiftIncident, ShiftInvestigation, execute_tool(), _handle_consult_deep_memory(), _handle_dispatch_investigation(), _handle_get_event_report(), _handle_post_shift_summary(), _handle_search_existing_incidents() (+3 more)

### Community 113 - "claude-guard.js"
Cohesion: 0.15
Nodes (16): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+8 more)

### Community 114 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 115 - "jenkins.py"
Cohesion: 0.12
Nodes (6): _annotation_replace(), BuildDetails, JenkinsPlatformPort, JobRunState, _strip_pipeline_annotations(), ViewScanResult

### Community 118 - "_sanitize_analysis_text"
Cohesion: 0.12
Nodes (9): _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail(), _strip_newlines(), _validate_analysis() (+1 more)

### Community 120 - "reconcile.py"
Cohesion: 0.20
Nodes (9): _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main(), _parse_frontmatter() (+1 more)

### Community 121 - "topology_assembler.py"
Cohesion: 0.27
Nodes (12): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons(), _ingest_memories() (+4 more)

### Community 123 - "create_adapter"
Cohesion: 0.15
Nodes (6): generate_event_title(), get_adapter(), _get_semaphore(), spawn_event_namer_task(), create_adapter(), sanitize_title()

### Community 126 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 128 - "utils/__init__.py"
Cohesion: 0.18
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 130 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 132 - "archive_raw_sha1.py"
Cohesion: 0.18
Nodes (7): stored_copy_matches(), _accepts_raw_sha1(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1(), warm_copy_confirmed()

### Community 133 - "slack_iam_blocks.py"
Cohesion: 0.27
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 136 - "resolve_active_queue_caller"
Cohesion: 0.16
Nodes (8): _claims_to_user(), _get_header(), get_user_from_websocket(), is_valid_bff_token(), _validate_jwt(), _validate_raw_email(), is_bff_service_probe(), resolve_active_queue_caller()

### Community 138 - "K8sNonceSecretAdapter"
Cohesion: 0.21
Nodes (3): _event_label_value(), K8sNonceSecretAdapter, _secret_name()

### Community 140 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 142 - "create_schedule"
Cohesion: 0.14
Nodes (5): create_schedule(), get_schedule(), list_schedules(), _load_brain_context(), refine_instructions()

### Community 144 - "generate_map.py"
Cohesion: 0.21
Nodes (6): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 145 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 146 - "IncidentAdapterPort"
Cohesion: 0.14
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 147 - "nightwatcher.py"
Cohesion: 0.20
Nodes (5): _fallback_platform(), _handle_declare_clusters(), reconcile_cluster_plan(), salvage_cluster_plan(), validate_cluster_plan()

### Community 150 - "tenant_tail.py"
Cohesion: 0.24
Nodes (7): can_cross_event_mutate(), _check_cross_event(), _clean_part(), event_session_tenant_kwargs(), _event_source(), format_tenant_overlay(), _same_private_owner()

### Community 151 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 153 - "NeuronInfoPanel.tsx"
Cohesion: 0.24
Nodes (12): KGServiceDetail, asNumber(), asString(), asStringArray(), Badge(), describeNeuron(), Hdr(), NeuronInfoPanel() (+4 more)

### Community 154 - "adf_to_markdown"
Cohesion: 0.32
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 155 - "has_unevaluated_close_blocker"
Cohesion: 0.20
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 156 - "._run_report_cart"
Cohesion: 0.18
Nodes (5): extract_full_links(), build_extend_tool(), build_report_tool(), build_summary_tool(), _handle_extend_incident()

### Community 157 - "nightwatcher_prompt.py"
Cohesion: 0.20
Nodes (5): build_manifest_table(), build_report_iteration_prompt(), build_summary_prompt(), build_system_prompt(), extract_event_links()

### Community 158 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 159 - "dispatch.py"
Cohesion: 0.20
Nodes (3): _build_prompt(), _check_security(), TaskTokenClaims

### Community 165 - "routes/kargo.py"
Cohesion: 0.24
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 170 - "._run_analysis_loop"
Cohesion: 0.25
Nodes (3): _append_user_turn(), _finalize_analysis_handover(), get_phase_tools()

### Community 174 - "useDeferCountdown.ts"
Cohesion: 0.47
Nodes (7): DeferCountdownState, useDeferCountdown(), computeDeferProgress(), DeferTimeline, formatDeferRemaining(), inferDeferFromConversation(), resolveDeferTimeline()

### Community 179 - "subreaper.py"
Cohesion: 0.38
Nodes (3): handler(), main(), setup_subreaper()

### Community 186 - "followup_context.py"
Cohesion: 0.48
Nodes (3): _age_str(), build_followup_context(), build_followup_turns()

### Community 197 - "_append_user_turn"
Cohesion: 0.33
Nodes (3): _append_user_turn(), _is_function_response_part(), _validated_parts()

### Community 198 - "build_gate_context"
Cohesion: 0.33
Nodes (3): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len()

## Knowledge Gaps
- **95 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `main.py`, `Brain`, `queue.py`, `ArchitectureEvent`, `blackboard.py`, `typing`, `tenant_http_helpers.py`, `create_schedule`, `EventEvidence`, `LiveAPIAdapter`, `._validate_gitlab_ids`, `headhunter.py`, `nightwatcher.py`, `brain.py`, `logging`, `EventDocument`, `TopologyRepository`, `archive_item.py`, `BrainSkillLoader`, `reject_event`, `list_shifts`, `DashboardWSAdapter`, `ArchiveReportWriter`, `infer_tenant_stamp`, `archive_sweeper.py`, `._update_event_vcs_context`, `update_notebook_note`, `agent_ws_handler.py`, `ScheduleRepository`, `live_api_adapter.py`, `re`, `ConversationTurn`, `rename_observation`, `._restage_pending_signal`, `._stage_pending_signal`, `reports.py`, `._count_pending`, `._downsample_snapshots`, `is_tenancy_enforced`, `delete_notebook_note`, `slack.py`, `ColdLookupStatus`, `observations_mgmt.py`, `attachments.py`, `state/__init__.py`, `archive_rebuild.py`, `NightwatcherObserver`, `nightwatcher_tools.py`, `create_adapter`, `HeadhunterJira`?**
  _High betweenness centrality (0.115) - this node is a cross-community bridge._
- **Are the 111 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 111 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.009755944538553234 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `main.py`, `PrincipalContext`, `blackboard.py`, `AgentSessionStore`, `EventEvidence`, `AssistanceRequestRecord`, `brain.py`, `logging`, `IdleTimeoutManager`, `EventDocument`, `ReconcileScheduler`, `._resolve_llm_params`, `._post_agent_recall`, `BrainSkillLoader`, `DashboardWSAdapter`, `infer_tenant_stamp`, `context_parts.py`, `._detect_repetition_collapse`, `._is_rate_limit`, `sanitize_untrusted_line`, `._escalation_blocked`, `ConversationTurn`, `_safe_int_env`, `.set_headhunter_close_signal`, `slack.py`, `PulseBatch`, `attachments.py`, `StateWatcher`, `ReflexSearcher`, `JarvisPeerPort`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `main.py` be split into smaller, more focused modules?**
  _Cohesion score 0.02025011108995112 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `Brain`, `queue.py`, `GitHubPlatform`, `GitLabPlatform`, `blackboard.py`, `typing`, `Aligner`, `EventEvidence`, `LiveAPIAdapter`, `handlers_planning.py`, `headhunter.py`, `brain.py`, `logging`, `EventRepository`, `EventDocument`, `formatter.py`, `reject_event`, `BrainLifecyclePort`, `DashboardWSAdapter`, `infer_tenant_stamp`, `context_parts.py`, `time`, `followup_context.py`, `._notify_active_events`, `live_api_adapter.py`, `re`, `._poll_pr_feedback`, `handlers_dispatch.py`, `ToolContext`, `slack.py`?**
  _High betweenness centrality (0.038) - this node is a cross-community bridge._