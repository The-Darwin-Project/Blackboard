# Graph Report - Blackboard  (2026-12-17)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 7953 nodes · 21553 edges · 220 communities (139 shown, 81 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1747 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `b2bf569e`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- Brain
- GitHubPlatform
- queue.py
- client.ts
- tool_gates.py
- WorkspaceInspector.tsx
- PrincipalContext
- blackboard.py
- AssistanceRequestRecord
- GitLabPlatform
- brain.py
- Headhunter
- typing
- slack.py
- src/models.py
- iam.ts
- ReconcileScheduler
- EventRepository
- credentials.js
- iam/models.py
- is_iam_enabled
- IAMNotFoundError
- ToolContext
- App.tsx
- re
- api/types.ts
- ref_react
- archive_models.py
- main.py
- dependencies.py
- ._process_with_llm
- IAMRepositoryPort
- EventDocument
- archive_item.py
- Archivist
- jenkins_observer.py
- ws-client.js
- BrainSkillLoader
- useMemory.ts
- jenkins-mcp.js
- cli-executor.js
- GeminiAdapter
- nightwatcher_tools.py
- ConversationTurn
- useOpsControl
- archive_sweeper.py
- archive_pool.py
- DashboardWSAdapter
- types.py
- VcsPlatformPort
- EscalationRepository
- sidebarMenus.tsx
- runtime.py
- Service
- observations_mgmt.py
- chat.py
- _BrainToolContext
- os
- formatter.py
- AgentRegistry
- sanitize_untrusted_line
- agent_ws_handler.py
- KargoObserver
- context_parts.py
- CortexGraph.tsx
- SlackChannel
- EventEvidence
- storage-recycler.js
- ArchitectureGraph.tsx
- EventHistory.tsx
- SlackAccessGate
- KubernetesSpawnHealthAdapter
- time
- LiveAPIAdapter
- ref_lucide_react
- TaskTokenRedisAdapter
- _filter_journal_entries_for_caller
- JenkinsObserver
- TokenMeter
- _run
- cache.py
- EphemeralProvisioner
- ClaudeAdapter
- useTimeKeeper.ts
- Aligner
- dispatch.py
- get_quota_registry
- ObservationRepository
- fileAttachments.ts
- KnowledgeGraphStore
- TopologyRepository
- archive_cold_tier.py
- StreamGrid.tsx
- archivist.py
- redact_pii
- PulseBatch
- event_to_markdown
- VectorStore
- QuotaTracker
- state/__init__.py
- NightwatcherObserver
- llm_error_classifier.py
- cli-setup.js
- useCortexData.ts
- JenkinsAdapter
- agents/__init__.py
- ArgoCDObserver
- iam_schemas.py
- archive_rebuild.py
- cortex/types.ts
- update_schedule
- reconcile.py
- HeadhunterCircuitBreaker
- slack_approvals.py
- K8sNonceSecretAdapter
- claude-guard.js
- state.js
- jenkins.py
- ReflexSearcher
- _sanitize_analysis_text
- handlers_cross_event.py
- HeadhunterJira
- Any
- GitHubAppAuth
- catalog-skills.js
- JiraIncidentAdapter
- SlackIamNotifier
- schema.py
- ShiftsPage.tsx
- EventDrillDown.tsx
- ._authorize_plan_decision
- ArchitectureEvent
- slack_signing.py
- TaskBridge
- ._connect
- resolve_slack_principal
- RedisClient
- MultiInstallationManager
- ._poll_and_stage
- AgentSessionStore
- slack_iam_blocks.py
- ScheduleCreateRequest
- archive_raw_sha1.py
- math
- github_app.py
- IncidentAdapterPort
- PgEventArchiveRepository
- AsyncGitHubClient
- FilterRule
- slack_stash.py
- IdleTimeoutManager
- NeuronInfoPanel.tsx
- generate_map.py
- build_onboarding_cta_blocks
- usage-tracker.js
- d8_task_token.py
- GitLabTokenAuth
- SecurityError
- JarvisPeerPort
- entity_extractor.py
- _paginate_github_get
- ._clear_recovered_group_flags
- ._triage_and_build_evidence
- knowledge_graph_api.py
- routes/kargo.py
- CortexDevPage.tsx
- SchemaGuard
- live_api_adapter.py
- _get_canonical_or_alias
- BrainLifecyclePort
- ArchiveReportWriter
- ._create_system_review_event
- TimeKeeperObserver
- adf_to_markdown
- subreaper.py
- ._detect_repetition_collapse
- .has_reeval_signal
- QuotaExhaustedError
- _me_payload
- update_notebook_note
- llm_stats
- followup_context.py
- Pulse
- build_manifest_table
- create_schedule
- dex_proxy
- LLMPort
- _patch_enum_fields
- estimate_content_tokens
- sanitize_redis_port
- findDuplicateJsonKeys.ts
- gh-wrapper.sh
- huddleSendMessage.sh
- sendResults.sh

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
- `_filter_journal_entries_for_caller()` --uses--> `BlackboardState`  [INFERRED]
  src/agents/handlers_lookup.py → src/state/blackboard.py
- `handle_list_observations()` --uses--> `BlackboardState`  [INFERRED]
  src/agents/handlers_observations.py → src/state/blackboard.py

## Import Cycles
- None detected.

## Communities (220 total, 81 thin omitted)

### Community 1 - "Brain"
Cohesion: 0.02
Nodes (11): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _has_non_user_turns(), _is_automated_nudge(), _sanitize_error_text() (+3 more)

### Community 2 - "GitHubPlatform"
Cohesion: 0.02
Nodes (13): _bot_login(), _get_static_maintainer_emails(), GitHubPlatform, _consider(), _add_fail(), _poll_one(), _one(), _poll_one() (+5 more)

### Community 3 - "queue.py"
Cohesion: 0.03
Nodes (81): resolve_lesson_source_team_id(), get_archivist(), get_brain(), _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items(), apply_lessons(), ApproveRequest (+73 more)

### Community 4 - "client.ts"
Cohesion: 0.03
Nodes (131): approveEvent(), bulkDeleteObservations(), deleteObservation(), exportObservations(), ExtractionResult, fetchApi(), generateObservationsReport(), getActiveEvents() (+123 more)

### Community 5 - "tool_gates.py"
Cohesion: 0.03
Nodes (107): build_gate_context(), conversation_has_decayed_turns(), count_agent_waits_in_dispatch_epoch(), _decay_payload_len(), diagnose_rejection(), evaluate_gates(), GateContext, GateDefinition (+99 more)

### Community 6 - "WorkspaceInspector.tsx"
Cohesion: 0.03
Nodes (98): getAgents(), updateEventTitle(), ActiveEvent, AgentRegistryEntry, ConversationTurn, TokenUsageDict, AgentRegistryPanel(), formatConnectedSince() (+90 more)

### Community 7 - "PrincipalContext"
Cohesion: 0.05
Nodes (43): resolve_principal(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), IAMError, PrincipalContext (+35 more)

### Community 8 - "blackboard.py"
Cohesion: 0.05
Nodes (38): require_authenticated_if_enabled(), can_view_tenant_item(), matches_active_scope_filter(), extract_requested_scope(), resolve_automated_stamp(), is_verified_global_task_token_for_event(), task_token_allows_private_event(), is_tenancy_enforced() (+30 more)

### Community 9 - "AssistanceRequestRecord"
Cohesion: 0.05
Nodes (32): parse_onboarding_view_state(), register_iam_action_handlers(), register_onboarding_handlers(), _handle_open(), _handle_view(), _resolve_and_submit(), classify_onboarding(), MemoryOnboardingMixin (+24 more)

### Community 10 - "GitLabPlatform"
Cohesion: 0.04
Nodes (6): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _valid_positive_int()

### Community 11 - "brain.py"
Cohesion: 0.04
Nodes (47): _batch_is_terminal_for_flush(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _close_unanswered_fc() (+39 more)

### Community 12 - "Headhunter"
Cohesion: 0.04
Nodes (12): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+4 more)

### Community 13 - "typing"
Cohesion: 0.04
Nodes (17): _format_graph_context(), get_graph_context(), _parse_props(), _sanitize(), translate_to_lookups(), can_override_domain(), can_rename_event(), _claims_to_user() (+9 more)

### Community 14 - "slack.py"
Cohesion: 0.05
Nodes (38): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), can_approve_event(), _degraded_allowed(), resolve_slack_followup_stamp() (+30 more)

### Community 15 - "src/models.py"
Cohesion: 0.04
Nodes (35): handle_request_user_approval(), resolve_approval_identity(), AppNode, ApprovalCommitResult, ApprovalOption, ApprovalResolution, ChatRequest, ChatResponse (+27 more)

### Community 16 - "iam.ts"
Cohesion: 0.09
Nodes (79): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+71 more)

### Community 17 - "ReconcileScheduler"
Cohesion: 0.03
Nodes (9): FairQueue, ReconcileScheduler, Trigger, _QueueEntry, StateWatcher, _Subscription, QueueTrigger, ResyncTrigger (+1 more)

### Community 19 - "credentials.js"
Cohesion: 0.05
Nodes (78): removeAgyMcpServer(), removeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner() (+70 more)

### Community 20 - "iam/models.py"
Cohesion: 0.06
Nodes (36): IAMDatabaseUnavailableError, IAMInternalError, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins() (+28 more)

### Community 21 - "is_iam_enabled"
Cohesion: 0.06
Nodes (35): get_user_from_request(), is_auth_enabled(), require_auth(), require_obs_admin(), _handle_action(), has_stateless_admin(), has_stateless_approver(), _lower_set() (+27 more)

### Community 22 - "IAMNotFoundError"
Cohesion: 0.06
Nodes (13): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, IAMNotFoundError, IdpManagedError (+5 more)

### Community 23 - "ToolContext"
Cohesion: 0.05
Nodes (22): _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent() (+14 more)

### Community 24 - "App.tsx"
Cohesion: 0.05
Nodes (61): dismissProposals(), EnhancementProposal, getConfig(), getHandoffReports(), getProposals(), getWSAuthFailureCallback(), HandoffReport, setOnOnboardingRequired() (+53 more)

### Community 25 - "re"
Cohesion: 0.05
Nodes (26): _csv_env(), _review_ignore_logins(), _review_trusted_associations(), _parse_ts_epoch(), PlatformBreakerStatus, PlatformQueueItem, PlatformSnapshot, _safe_int() (+18 more)

### Community 26 - "api/types.ts"
Cohesion: 0.04
Nodes (66): getFlowHistory(), getLlmTelemetry(), AdminSource, Agent, AppNode, ApprovalEffect, AttachmentKind, AuthUser (+58 more)

### Community 27 - "ref_react"
Cohesion: 0.06
Nodes (55): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), submitApprovalDecision(), submitFeedback(), ApprovalOption, ApprovalResolution (+47 more)

### Community 28 - "archive_models.py"
Cohesion: 0.06
Nodes (20): canonical_digest(), stored_copy_matches(), keyset_rows(), OutageSwitch, ArchiveUnavailableError, _as_dict(), build_summary_json(), ColdLookupStatus (+12 more)

### Community 29 - "main.py"
Cohesion: 0.04
Nodes (24): set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_archive_pool(), set_agents(), set_archive_pool(), set_archivist() (+16 more)

### Community 30 - "dependencies.py"
Cohesion: 0.05
Nodes (27): get_aligner(), get_architect(), get_argocd_observer(), get_blackboard(), get_developer(), get_kargo_observer(), get_pulse_tracker(), get_sysadmin() (+19 more)

### Community 31 - "._process_with_llm"
Cohesion: 0.03
Nodes (11): _BatchContext, compute_dispatch_backpressure(), _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), _safe_int_env(), build_global_core_si(), canonical_wire_tools() (+3 more)

### Community 32 - "IAMRepositoryPort"
Cohesion: 0.05
Nodes (16): AuthzCachePort, GroupProviderPort, IAMRepositoryPort, GroupSyncSnapshot, TeamMemberRecord, TeamRecord, ensure_team(), get_team() (+8 more)

### Community 34 - "archive_item.py"
Cohesion: 0.05
Nodes (11): build(), Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient() (+3 more)

### Community 36 - "jenkins_observer.py"
Cohesion: 0.05
Nodes (13): _env_flag(), FlowMetricsResponse, FlowSnapshot, _aggregate_wip_by_team(), collect_redis_health(), FlowCollector, _norm_wip_team(), get_event_flow() (+5 more)

### Community 37 - "ws-client.js"
Cohesion: 0.06
Nodes (51): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+43 more)

### Community 38 - "BrainSkillLoader"
Cohesion: 0.04
Nodes (4): BrainSkillLoader, _SkillCorpus, BrainIntrospectionPort, BroadcastPort

### Community 39 - "useMemory.ts"
Cohesion: 0.07
Nodes (54): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), deleteNote(), ExtractedCorrection (+46 more)

### Community 40 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 41 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 42 - "GeminiAdapter"
Cohesion: 0.06
Nodes (17): _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature() (+9 more)

### Community 43 - "nightwatcher_tools.py"
Cohesion: 0.06
Nodes (26): ShiftIncident, ShiftInvestigation, ShiftReport, build_report_iteration_prompt(), build_summary_prompt(), extract_full_links(), build_extend_tool(), build_report_tool() (+18 more)

### Community 44 - "ConversationTurn"
Cohesion: 0.09
Nodes (34): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), _get_jira_reporter(), handle_ask_release_ai(), handle_comment_jira_issue() (+26 more)

### Community 45 - "useOpsControl"
Cohesion: 0.06
Nodes (43): ApiError, getEvents(), getService(), getTopology(), AppConfig, ArchitectureEvent, ArgoCDOperation, Service (+35 more)

### Community 46 - "archive_sweeper.py"
Cohesion: 0.07
Nodes (11): IntervalGate, memory_ratio(), MemoryRelief, cheap_candidates(), fetch_docs(), _get_many(), relief_attempts(), ZsetKeysetCursor (+3 more)

### Community 47 - "archive_pool.py"
Cohesion: 0.06
Nodes (14): _loop(), main(), touch_health(), ArchiveBreaker, in_bulk_read(), is_soft_failure(), is_archive_unavailable(), is_missing_schema() (+6 more)

### Community 48 - "DashboardWSAdapter"
Cohesion: 0.10
Nodes (8): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _split_bindings(), _strip_expired_roles(), WSClientSession, get_cached_bindings()

### Community 49 - "types.py"
Cohesion: 0.07
Nodes (21): reset_quota_registry(), Reservation, _stale_reservation_ttl_s(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), LLMResponse, LLMStreamInterChunkTimeoutError (+13 more)

### Community 50 - "VcsPlatformPort"
Cohesion: 0.06
Nodes (3): HeadhunterOperationError, VcsWorkItem, VcsPlatformPort

### Community 51 - "EscalationRepository"
Cohesion: 0.05
Nodes (11): _indexed_at(), PgReportArchiveRepository, ensure_schema(), ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email() (+3 more)

### Community 52 - "sidebarMenus.tsx"
Cohesion: 0.08
Nodes (45): HeadhunterTodo, CiContext, JenkinsPendingItem, JiraMission, CiContextCardProps, ConsoleTailBlock(), FailedJobRow(), ContextMenu() (+37 more)

### Community 53 - "runtime.py"
Cohesion: 0.07
Nodes (22): invalidate_binding_cache(), collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop() (+14 more)

### Community 54 - "Service"
Cohesion: 0.05
Nodes (6): Service, TicketNode, get_topology(), list_services(), calculate_health_from_argocd(), infer_node_type()

### Community 55 - "observations_mgmt.py"
Cohesion: 0.05
Nodes (14): get_report_client(), render_pdf(), build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation() (+6 more)

### Community 56 - "chat.py"
Cohesion: 0.08
Nodes (24): _parse_ws_attachments(), can_append_message(), prompt_display_name(), TurnAttachment, ChatEventRequest, ChatEventResponse, create_chat_event(), AttachmentValidationError (+16 more)

### Community 58 - "os"
Cohesion: 0.08
Nodes (16): UserContext, _load_name_mapping(), _incident_candidates(), list_incidents(), approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates() (+8 more)

### Community 59 - "formatter.py"
Cohesion: 0.07
Nodes (24): build_approval_blocks(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), build_access_denied_home_view(), build_home_tab_view() (+16 more)

### Community 60 - "AgentRegistry"
Cohesion: 0.09
Nodes (5): AgentConnection, AgentRegistry, consume_wake_task(), dispatch_to_agent(), send_cancel()

### Community 61 - "sanitize_untrusted_line"
Cohesion: 0.08
Nodes (20): _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block(), _build_mermaid_block() (+12 more)

### Community 62 - "agent_ws_handler.py"
Cohesion: 0.10
Nodes (16): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+8 more)

### Community 63 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 64 - "context_parts.py"
Cohesion: 0.08
Nodes (20): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), estimate_msg_tokens(), estimate_tokens(), extract_model_parts() (+12 more)

### Community 65 - "CortexGraph.tsx"
Cohesion: 0.07
Nodes (37): KGServiceEntity, AGENTS, DOMAINS, eventColor(), getStructuralEdges(), HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS (+29 more)

### Community 66 - "SlackChannel"
Cohesion: 0.07
Nodes (5): extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), table_block_to_code_block(), SlackChannel

### Community 67 - "EventEvidence"
Cohesion: 0.08
Nodes (10): spawn_event_namer_task(), admit_slack_user(), handle_app_mention(), handle_create_event_modal(), handle_darwin_command(), handle_home_create_event(), on_dm_message(), EventEvidence (+2 more)

### Community 68 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 69 - "ArchitectureGraph.tsx"
Cohesion: 0.07
Nodes (31): HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout(), ArchitectureGraph(), ArchitectureGraphInner() (+23 more)

### Community 70 - "EventHistory.tsx"
Cohesion: 0.11
Nodes (32): getReport(), getReports(), ReportMeta, SubjectType, CompactCardStrip(), EventHistory(), TimeRange, ViewMode (+24 more)

### Community 72 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.07
Nodes (5): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 73 - "time"
Cohesion: 0.09
Nodes (19): handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller(), _is_positive_int(), jenkins_retrigger_cooldown_key(), _parse_poll_interval() (+11 more)

### Community 75 - "ref_lucide_react"
Cohesion: 0.10
Nodes (26): createChatEvent(), TurnAttachment, AttachmentTray(), AttachmentTrayProps, formatBytes(), ChatInputProps, Draft, LastSubmission (+18 more)

### Community 76 - "TaskTokenRedisAdapter"
Cohesion: 0.11
Nodes (9): _decode(), loads_dict(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter (+1 more)

### Community 79 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 81 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 82 - "EphemeralProvisioner"
Cohesion: 0.09
Nodes (3): DispatchMetrics, EphemeralProvisioner, SpawnFailed

### Community 83 - "ClaudeAdapter"
Cohesion: 0.09
Nodes (4): ClaudeAdapter, FunctionCall, LLMChunk, delta()

### Community 84 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (23): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+15 more)

### Community 86 - "dispatch.py"
Cohesion: 0.11
Nodes (15): _build_prompt(), _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), parse_tpm_limit() (+7 more)

### Community 87 - "get_quota_registry"
Cohesion: 0.12
Nodes (14): get_quota_registry(), acquire_raw_genai(), extract_genai_usage(), finalize_raw_genai(), _int_field(), record_raw_genai_post_hoc(), rollback_raw_genai(), _analyze_series() (+6 more)

### Community 88 - "ObservationRepository"
Cohesion: 0.06
Nodes (3): CortexRepository, ObservationRepository, ReportArchiveRepository

### Community 89 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 90 - "KnowledgeGraphStore"
Cohesion: 0.14
Nodes (4): _acquire(), KnowledgeGraphStore, _sanitize(), _with_timeout()

### Community 91 - "TopologyRepository"
Cohesion: 0.07
Nodes (4): GraphResponse, Snapshot, TopologySnapshot, TopologyRepository

### Community 92 - "archive_cold_tier.py"
Cohesion: 0.10
Nodes (9): cold_lookup(), _found(), is_valid_event_id(), journal_event_ids(), lookup_event(), prefetch_journal_stamps(), _uses_tri_state(), ColdLookupResult (+1 more)

### Community 93 - "StreamGrid.tsx"
Cohesion: 0.14
Nodes (24): Dashboard(), GridTile(), GridTileProps, TileType, InlineMarkdownViewer(), EmptyState(), LayoutMode, StreamGrid() (+16 more)

### Community 94 - "archivist.py"
Cohesion: 0.09
Nodes (10): _sanitize_lesson_text(), generate_event_title(), get_adapter(), _get_semaphore(), create_adapter(), record_token_usage(), PulseContext, _load_brain_context() (+2 more)

### Community 95 - "redact_pii"
Cohesion: 0.09
Nodes (5): redact_error_text(), on_headhunter_done(), start_headhunter_task(), _redact_hh_error(), redact_pii()

### Community 96 - "PulseBatch"
Cohesion: 0.09
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 97 - "event_to_markdown"
Cohesion: 0.11
Nodes (12): _resolve_maintainer_enum(), CIAnalysis, _esc(), _esc_join(), event_to_markdown(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed() (+4 more)

### Community 98 - "VectorStore"
Cohesion: 0.10
Nodes (3): _decode_cursor(), _encode_cursor(), VectorStore

### Community 99 - "QuotaTracker"
Cohesion: 0.09
Nodes (6): get_quota_tracker(), is_enmaas_enabled(), _parse_ceiling_ratio(), QuotaPoolRegistry, _parse_priority_aging_sec(), QuotaTracker

### Community 100 - "state/__init__.py"
Cohesion: 0.09
Nodes (3): ScheduledEvent, MetricsRepository, ScheduleRepository

### Community 101 - "NightwatcherObserver"
Cohesion: 0.11
Nodes (5): _append_user_turn(), _env_float(), _env_int(), NightwatcherObserver, _finalize_analysis_handover()

### Community 102 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 103 - "cli-setup.js"
Cohesion: 0.12
Nodes (24): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+16 more)

### Community 104 - "useCortexData.ts"
Cohesion: 0.20
Nodes (23): getCortexActivity(), getKnowledgeById(), getLessonById(), getMemory(), getExecutiveNeurons(), CortexPage(), fetchOffRingNeuron(), isOffRingCollection() (+15 more)

### Community 106 - "agents/__init__.py"
Cohesion: 0.12
Nodes (5): Architect, AgentClient, Developer, __getattr__(), SysAdmin

### Community 108 - "iam_schemas.py"
Cohesion: 0.13
Nodes (14): OnboardingSubmitRequest, PreferencesPatchRequest, AssistanceRequestCreate, AssistanceResolveRequest, BindingCreateRequest, BindingUpdateRequest, JoinDecisionRequest, JoinRequestCreate (+6 more)

### Community 109 - "archive_rebuild.py"
Cohesion: 0.13
Nodes (7): bulk_read_scope(), clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, _one(), rebuild_streams()

### Community 110 - "cortex/types.ts"
Cohesion: 0.14
Nodes (21): CortexHeartbeat(), CortexHeartbeatProps, ensureKeyframes(), CortexLiveFeed(), CortexLiveFeedProps, FILTER_PILLS, FilterKey, getStoredFilter() (+13 more)

### Community 111 - "update_schedule"
Cohesion: 0.09
Nodes (5): delete_schedule(), get_schedule(), list_schedules(), toggle_schedule(), update_schedule()

### Community 112 - "reconcile.py"
Cohesion: 0.17
Nodes (10): generate_phase_tool_map(), _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main() (+2 more)

### Community 114 - "slack_approvals.py"
Cohesion: 0.20
Nodes (12): build_writein_modal(), verify_writein_metadata(), extract_action_context(), extract_action_fields(), extract_selected_option(), extract_view_fields(), get_slack_user_context(), post_slack_ephemeral_error() (+4 more)

### Community 115 - "K8sNonceSecretAdapter"
Cohesion: 0.13
Nodes (4): _event_label_value(), K8sNonceSecretAdapter, RegNonceSecretPort, _secret_name()

### Community 116 - "claude-guard.js"
Cohesion: 0.15
Nodes (16): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+8 more)

### Community 117 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 118 - "jenkins.py"
Cohesion: 0.12
Nodes (6): _annotation_replace(), BuildDetails, JenkinsPlatformPort, JobRunState, _strip_pipeline_annotations(), ViewScanResult

### Community 120 - "_sanitize_analysis_text"
Cohesion: 0.12
Nodes (9): _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail(), _strip_newlines(), _validate_analysis() (+1 more)

### Community 121 - "handlers_cross_event.py"
Cohesion: 0.17
Nodes (9): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), can_cross_event_mutate(), _check_cross_event(), event_session_tenant_kwargs(), _event_source() (+1 more)

### Community 125 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 126 - "JiraIncidentAdapter"
Cohesion: 0.15
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 129 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 130 - "ShiftsPage.tsx"
Cohesion: 0.23
Nodes (16): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+8 more)

### Community 131 - "EventDrillDown.tsx"
Cohesion: 0.18
Nodes (12): getEventPulses(), EventSource, BrainCore(), CortexDevPage(), EventDrillDown(), FRICTION_COLORS, WHISPER_COLORS, PulseTimeline() (+4 more)

### Community 133 - "._authorize_plan_decision"
Cohesion: 0.18
Nodes (6): _process_decision(), _PlanDecision, handle_approve(), handle_approve_sha(), handle_reject(), DecisionRequest

### Community 134 - "ArchitectureEvent"
Cohesion: 0.15
Nodes (4): ArchitectureEvent, get_event_document(), list_events(), report_tampering()

### Community 135 - "slack_signing.py"
Cohesion: 0.26
Nodes (7): derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token(), verify_card_token(), verify_onboarding_token(), _verify_token()

### Community 138 - "resolve_slack_principal"
Cohesion: 0.17
Nodes (6): get_user_from_slack(), handle_app_home_opened(), can_slack_user_mutate_event(), filter_slack_events_for_user(), resolve_slack_principal(), _degraded()

### Community 142 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 143 - "slack_iam_blocks.py"
Cohesion: 0.30
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 145 - "archive_raw_sha1.py"
Cohesion: 0.22
Nodes (6): _accepts_raw_sha1(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1(), warm_copy_confirmed()

### Community 146 - "math"
Cohesion: 0.23
Nodes (6): _auto_complete_step(), _canonical_role(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 147 - "github_app.py"
Cohesion: 0.14
Nodes (5): close_installation_manager(), _find_pem_file(), get_github_auth(), reset_installation_manager(), _safe_parse_int()

### Community 150 - "IncidentAdapterPort"
Cohesion: 0.14
Nodes (3): IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 154 - "slack_stash.py"
Cohesion: 0.26
Nodes (6): _safe_stash(), claim_stash(), _decode(), get_user_stash_nonce(), mark_stash_done(), stash_pending_prompt()

### Community 156 - "NeuronInfoPanel.tsx"
Cohesion: 0.24
Nodes (12): KGServiceDetail, asNumber(), asString(), asStringArray(), Badge(), describeNeuron(), Hdr(), NeuronInfoPanel() (+4 more)

### Community 157 - "generate_map.py"
Cohesion: 0.21
Nodes (5): _enumerate_gates(), _GateInfo, _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 159 - "build_onboarding_cta_blocks"
Cohesion: 0.32
Nodes (6): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt()

### Community 160 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 162 - "d8_task_token.py"
Cohesion: 0.24
Nodes (5): _build_principal(), extract_task_token(), reset_task_token_missing_counts(), resolve_task_caller(), TaskTokenResolution

### Community 164 - "SecurityError"
Cohesion: 0.24
Nodes (4): _check_security(), safe_execution(), wrapper(), SecurityError

### Community 168 - "entity_extractor.py"
Cohesion: 0.33
Nodes (5): Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship

### Community 169 - "_paginate_github_get"
Cohesion: 0.24
Nodes (3): is_shared_installation_manager(), _paginate_github_get(), parse_github_next_link()

### Community 172 - "knowledge_graph_api.py"
Cohesion: 0.31
Nodes (4): get_kg_store(), get_service_detail(), get_stats(), list_services()

### Community 173 - "routes/kargo.py"
Cohesion: 0.24
Nodes (3): _kargo_candidates(), KargoStageSnapshot, list_failed_stages()

### Community 174 - "CortexDevPage.tsx"
Cohesion: 0.36
Nodes (8): devQueryClient, MOCK_CORTEX_STATUS, MOCK_EVENT_ID, MOCK_NEURONS, MOCK_PULSE_BATCHES, MOCK_SHADOW, MOCK_THINKING, MOCK_WHISPERS

### Community 184 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 185 - "subreaper.py"
Cohesion: 0.38
Nodes (3): handler(), main(), setup_subreaper()

### Community 191 - "_me_payload"
Cohesion: 0.43
Nodes (3): get_auth_me(), get_iam_me(), _me_payload()

### Community 194 - "followup_context.py"
Cohesion: 0.48
Nodes (3): _age_str(), build_followup_context(), build_followup_turns()

### Community 201 - "build_manifest_table"
Cohesion: 0.33
Nodes (3): build_manifest_table(), build_system_prompt(), extract_event_links()

## Knowledge Gaps
- **81 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `Brain`, `queue.py`, `ArchitectureEvent`, `blackboard.py`, `brain.py`, `slack.py`, `src/models.py`, `EventRepository`, `is_iam_enabled`, `re`, `archive_models.py`, `main.py`, `dependencies.py`, `EventDocument`, `archive_item.py`, `jenkins_observer.py`, `BrainSkillLoader`, `nightwatcher_tools.py`, `ConversationTurn`, `archive_sweeper.py`, `DashboardWSAdapter`, `live_api_adapter.py`, `ArchiveReportWriter`, `Service`, `observations_mgmt.py`, `chat.py`, `os`, `agent_ws_handler.py`, `update_notebook_note`, `EventEvidence`, `LiveAPIAdapter`, `create_schedule`, `_filter_journal_entries_for_caller`, `get_quota_registry`, `TopologyRepository`, `archive_cold_tier.py`, `archivist.py`, `state/__init__.py`, `archive_rebuild.py`, `update_schedule`, `HeadhunterJira`?**
  _High betweenness centrality (0.133) - this node is a cross-community bridge._
- **Are the 111 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 111 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.0099867097019176 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `PrincipalContext`, `brain.py`, `slack.py`, `AgentSessionStore`, `src/models.py`, `ReconcileScheduler`, `IdleTimeoutManager`, `main.py`, `dependencies.py`, `._process_with_llm`, `EventDocument`, `jenkins_observer.py`, `._resolve_llm_params`, `BrainSkillLoader`, `JarvisPeerPort`, `ConversationTurn`, `DashboardWSAdapter`, `chat.py`, `._detect_repetition_collapse`, `sanitize_untrusted_line`, `EventEvidence`, `Pulse`, `PulseBatch`, `agents/__init__.py`, `ReflexSearcher`?**
  _High betweenness centrality (0.065) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `Brain` be split into smaller, more focused modules?**
  _Cohesion score 0.022027550307877865 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `Brain`, `GitHubPlatform`, `queue.py`, `._authorize_plan_decision`, `blackboard.py`, `GitLabPlatform`, `brain.py`, `slack.py`, `src/models.py`, `math`, `EventRepository`, `is_iam_enabled`, `ToolContext`, `re`, `._process_with_llm`, `EventDocument`, `jenkins_observer.py`, `DashboardWSAdapter`, `live_api_adapter.py`, `BrainLifecyclePort`, `chat.py`, `formatter.py`, `context_parts.py`, `SlackChannel`, `EventEvidence`, `followup_context.py`, `time`, `LiveAPIAdapter`, `Aligner`, `handlers_cross_event.py`?**
  _High betweenness centrality (0.055) - this node is a cross-community bridge._