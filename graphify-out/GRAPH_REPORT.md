# Graph Report - Blackboard  (2026-12-17)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8067 nodes · 21862 edges · 222 communities (119 shown, 103 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1762 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `00178467`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- queue.py
- dependencies.py
- PrincipalContext
- typing
- GitHubPlatform
- client.ts
- is_tenancy_enforced
- useCortexData.ts
- IAMRepositoryPort
- brain.py
- types.py
- GitLabPlatform
- iam/models.py
- EventDocument
- ref_lucide_react
- blackboard.py
- SlackChannel
- Headhunter
- EventSidebar.tsx
- App.tsx
- TurnBubble.tsx
- IAMDatabasePool
- Archivist
- EventRepository
- api/types.ts
- DashboardWSAdapter
- nightwatcher_tools.py
- credentials.js
- dispatch.py
- Brain
- prompt_sanitize.py
- tool_gates.py
- fetchApi
- src/models.py
- formatter.py
- slack.py
- main.py
- AgentRegistry
- ref_react
- ws-client.js
- jenkins-mcp.js
- cli-executor.js
- VcsPlatformPort
- agent_ws_handler.py
- Aligner
- ._process_event_inner
- ReconcileScheduler
- _BrainToolContext
- ._run_agent_task
- vcs_approval.py
- graph/types.ts
- handlers_integration.py
- observations_mgmt.py
- agents/__init__.py
- EphemeralProvisioner
- JarvisMemoryPage.tsx
- storage-recycler.js
- ClaudeAdapter
- lifespan.py
- handlers_dispatch.py
- _run
- TokenMeter
- ._append_and_broadcast
- ConversationTurn
- OperationTimeline.tsx
- ArchitectureGraph.tsx
- useTimeKeeper.ts
- cache.py
- KubernetesSpawnHealthAdapter
- .start_event_loop
- ToolContext
- llm_error_classifier.py
- archive_models.py
- ._poll_pr_feedback
- jira.py
- TaskTokenRedisAdapter
- BrainSkillLoader
- KnowledgeGraphStore
- fileAttachments.ts
- archive_repo_memory.py
- ArchiveDatabasePool
- IdleTimeoutManager
- JenkinsObserver
- cli-setup.js
- StateWatcher
- LiveAPIAdapter
- TopologyRepository
- SlackAccessGate
- JenkinsAdapter
- ArgoCDObserver
- d8_task_token.py
- PulseBatch
- entity_extractor.py
- HeadhunterCircuitBreaker
- jira_incident.py
- create_schedule
- ZsetKeysetCursor
- ArchiveTenantFilter
- ReflexSearcher
- AsyncGitHubClient
- GitHubAppAuth
- inspect
- claude-guard.js
- state.js
- ._handle_tool_call
- tool_router.py
- reconcile.py
- topology_assembler.py
- observers/kargo.py
- catalog-skills.js
- create_adapter
- _sanitize_analysis_text
- ._process_candidates
- SlackIamNotifier
- ObservationRepository
- utils/__init__.py
- src/ports.py
- .poll_and_process
- slack_iam_actions.py
- ArchiveAlertEvaluator
- KargoObserver
- EventArchiveRepository
- ShiftsPage.tsx
- slack_signing.py
- OIDCKeyAdapter
- EscalationRepository
- MultiInstallationManager
- JenkinsPlatformPort
- AgentSessionStore
- ._discover
- ArchitectureEvent
- ScheduleCreateRequest
- RedisClient
- generate_map.py
- handlers_planning.py
- HeadhunterJira
- schema.py
- ScheduleRepository
- ArchiveBackfillSweeper
- ._poll_and_stage
- evaluate_gates
- PgEventArchiveRepository
- SchemaGuard
- ._process_message
- handlers_cross_event.py
- build
- usage-tracker.js
- K8sNonceSecretAdapter
- ._connect
- AuthzCachePort
- EventType
- InMemoryEventArchiveRepository
- GitLabTokenAuth
- SecurityError
- JarvisPeerPort
- ._triage_and_build_evidence
- has_unevaluated_close_blocker
- BrainIntrospectionPort
- .has_reeval_signal
- _get_canonical_or_alias
- ArchiveReportWriter
- ._create_system_review_event
- nightwatcher_prompt.py
- TimeKeeperObserver
- HeadhunterItemActionRequest
- adf_to_markdown
- subreaper.py
- redis_client.py
- ._detect_repetition_collapse
- update_notebook_note
- llm_stats
- Backoff
- PgReportArchiveRepository
- get_graph_context
- build_gate_context
- OIDCKeyPrewarmMiddleware
- dex_proxy
- ._put_bounded
- archive_schema.py
- archive_tenant_sql.py
- get_intermediate_tools
- _extract_app_source
- colorDim.ts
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
7. `EventRepository` - 102 edges
8. `GitHubPlatform` - 102 edges
9. `GateContext` - 100 edges
10. `fetchApi()` - 90 edges

## Surprising Connections (you probably didn't know these)
- `ArchiveQueueConsumer` --uses--> `Backoff`  [INFERRED]
  src/state/archive_consumer.py → src/state/archive_backoff.py
- `ArchiveItemProcessor` --uses--> `EventDocument`  [INFERRED]
  src/state/archive_item.py → src/models.py
- `DashboardWSAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/dashboard_ws.py → src/state/blackboard.py
- `LiveAPIAdapter` --uses--> `BlackboardState`  [INFERRED]
  src/adapters/live_api_adapter.py → src/state/blackboard.py
- `Brain` --uses--> `BlackboardState`  [INFERRED]
  src/agents/brain.py → src/state/blackboard.py

## Import Cycles
- None detected.

## Communities (222 total, 103 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (17): EventInput, delete_notebook_note(), get_current_shift(), get_shift_detail(), list_shifts(), claim_batch(), oom_tail(), ArchiveQueueConsumer (+9 more)

### Community 1 - "queue.py"
Cohesion: 0.02
Nodes (121): resolve_lesson_source_team_id(), can_append_message(), can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request() (+113 more)

### Community 2 - "dependencies.py"
Cohesion: 0.03
Nodes (72): require_authenticated_if_enabled(), get_aligner(), get_architect(), get_argocd_observer(), get_blackboard(), get_developer(), get_kargo_observer(), get_kg_store() (+64 more)

### Community 3 - "PrincipalContext"
Cohesion: 0.04
Nodes (69): _resolve_and_submit(), resolve_principal(), is_effective_iam_active(), require_any_admin(), require_iam_enabled(), require_onboarded_any_admin(), require_platform_admin(), IAMError (+61 more)

### Community 4 - "typing"
Cohesion: 0.03
Nodes (26): _annotation_replace(), _strip_pipeline_annotations(), _secret_name(), loads_dict(), _sanitize_lesson_text(), _safe_int(), _env_flag(), _parse_job_metadata() (+18 more)

### Community 5 - "GitHubPlatform"
Cohesion: 0.02
Nodes (6): _get_static_maintainer_emails(), GitHubPlatform, _poll_one(), _one(), _poll_one(), BoolOutcome

### Community 6 - "client.ts"
Cohesion: 0.03
Nodes (127): approveEvent(), bulkDeleteObservations(), deleteObservation(), exportObservations(), ExtractionResult, generateObservationsReport(), getActiveEvents(), getAgents() (+119 more)

### Community 7 - "is_tenancy_enforced"
Cohesion: 0.03
Nodes (47): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession, _filter_journal_entries_for_caller(), _check_cross_event() (+39 more)

### Community 8 - "useCortexData.ts"
Cohesion: 0.03
Nodes (114): getCognitiveGraph(), getCortexActivity(), getEventPulses(), getKGServiceDetail(), getKGServices(), getKGStats(), getKnowledgeById(), getLessonById() (+106 more)

### Community 9 - "IAMRepositoryPort"
Cohesion: 0.04
Nodes (29): parse_onboarding_view_state(), register_iam_action_handlers(), _handle_action(), register_onboarding_handlers(), _handle_open(), _handle_view(), classify_onboarding(), MemoryOnboardingMixin (+21 more)

### Community 10 - "brain.py"
Cohesion: 0.03
Nodes (54): _batch_is_terminal_for_flush(), _BatchContext, _build_active_overlay(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _cancel_reflex_searcher() (+46 more)

### Community 11 - "types.py"
Cohesion: 0.04
Nodes (42): estimate_content_tokens(), _walk(), _append_user_turn(), _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes() (+34 more)

### Community 12 - "GitLabPlatform"
Cohesion: 0.04
Nodes (9): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int(), PlatformQueueItem (+1 more)

### Community 13 - "iam/models.py"
Cohesion: 0.04
Nodes (24): InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, AdminGuardrailError, DuplicatePendingRequestError, IAMNotFoundError (+16 more)

### Community 14 - "EventDocument"
Cohesion: 0.03
Nodes (32): _buffer_recall_pulses(), _build_event_state_tail_block(), _init_tool_names(), _is_close_phase_fc(), _strip_tool_names(), _clean_lines(), format_event_state_tail(), _add_fail() (+24 more)

### Community 15 - "ref_lucide_react"
Cohesion: 0.04
Nodes (88): createChatEvent(), updateEventTitle(), ConversationTurn, EventEvidence, TokenUsageDict, TurnAttachment, AgentStreamCard(), AgentStreamCardProps (+80 more)

### Community 16 - "blackboard.py"
Cohesion: 0.03
Nodes (26): AppNode, GraphEdge, GraphNode, TicketNode, _lookup_or_503(), get_service_details(), get_topology(), list_services() (+18 more)

### Community 17 - "SlackChannel"
Cohesion: 0.04
Nodes (15): spawn_event_namer_task(), get_user_from_slack(), format_event_summary(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel, handle_approve(), handle_approve_sha() (+7 more)

### Community 18 - "Headhunter"
Cohesion: 0.04
Nodes (16): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+8 more)

### Community 19 - "EventSidebar.tsx"
Cohesion: 0.04
Nodes (82): HeadhunterTodo, AgentRegistryEntry, CiContext, JenkinsPendingItem, JiraMission, CiContextCard(), CiContextCardProps, ConsoleTailBlock() (+74 more)

### Community 20 - "App.tsx"
Cohesion: 0.05
Nodes (72): getConfig(), getWSAuthFailureCallback(), setOnOnboardingRequired(), setOnUnauthorized(), setTokenGetter(), setWSAuthFailureCallback(), DEFAULT_LOGIN_DISCLAIMER, fetchMyPendingRequests() (+64 more)

### Community 21 - "TurnBubble.tsx"
Cohesion: 0.05
Nodes (75): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), getReport(), getReports(), submitFeedback(), MessageStatus (+67 more)

### Community 22 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (43): IAMDatabaseUnavailableError, normalize_email(), TeamMembershipClaim, IAMDatabasePool, _init_conn(), append_audit_log(), count_pending_inbox(), list_audit_log() (+35 more)

### Community 23 - "Archivist"
Cohesion: 0.04
Nodes (4): Archivist, _decode_cursor(), _encode_cursor(), VectorStore

### Community 25 - "api/types.ts"
Cohesion: 0.03
Nodes (79): getLlmTelemetry(), submitApprovalDecision(), AdminSource, Agent, AppNode, ApprovalEffect, ApprovalOption, ApprovalResolution (+71 more)

### Community 26 - "DashboardWSAdapter"
Cohesion: 0.06
Nodes (27): _cache_gen(), DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _parse_ws_attachments(), _split_bindings(), _strip_expired_roles(), prompt_display_name() (+19 more)

### Community 27 - "nightwatcher_tools.py"
Cohesion: 0.04
Nodes (31): PulseContext, ShiftIncident, ShiftInvestigation, ShiftReport, _append_user_turn(), _env_float(), _env_int(), NightwatcherObserver (+23 more)

### Community 28 - "credentials.js"
Cohesion: 0.05
Nodes (78): removeAgyMcpServer(), removeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner() (+70 more)

### Community 29 - "dispatch.py"
Cohesion: 0.05
Nodes (34): _commit_with_task_cap(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout(), handle_google_web_search(), record_token_usage() (+26 more)

### Community 31 - "prompt_sanitize.py"
Cohesion: 0.04
Nodes (32): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), contents_have_pruned_or_decayed(), estimate_msg_tokens(), estimate_tokens() (+24 more)

### Community 32 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 33 - "fetchApi"
Cohesion: 0.11
Nodes (67): fetchApi(), bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding() (+59 more)

### Community 34 - "src/models.py"
Cohesion: 0.04
Nodes (30): resolve_approval_identity(), ApprovalCommitResult, ApprovalOption, ApprovalResolution, ChatRequest, ChatResponse, CIAnalysis, EventMetrics (+22 more)

### Community 35 - "formatter.py"
Cohesion: 0.06
Nodes (38): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+30 more)

### Community 36 - "slack.py"
Cohesion: 0.05
Nodes (28): build_onboarding_home_tab_view(), table_block_to_code_block(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), _pt(), admit_slack_user() (+20 more)

### Community 37 - "main.py"
Cohesion: 0.04
Nodes (29): _patch_enum_fields(), set_incident_options(), set_oidc_adapter(), archive_read_enabled(), archivist_worker_external(), _env_flag(), get_archive_pool(), get_flow_collector() (+21 more)

### Community 38 - "AgentRegistry"
Cohesion: 0.06
Nodes (7): AgentConnection, AgentRegistry, _build_prompt(), consume_wake_task(), dispatch_to_agent(), send_cancel(), TaskBridge

### Community 39 - "ref_react"
Cohesion: 0.07
Nodes (54): applyLessons(), correctMemory(), createKnowledge(), createLesson(), deleteKnowledge(), deleteLesson(), deleteNote(), ExtractedCorrection (+46 more)

### Community 40 - "ws-client.js"
Cohesion: 0.06
Nodes (51): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+43 more)

### Community 41 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 42 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 43 - "VcsPlatformPort"
Cohesion: 0.05
Nodes (4): HeadhunterOperationError, PlatformSnapshot, VcsWorkItem, VcsPlatformPort

### Community 44 - "agent_ws_handler.py"
Cohesion: 0.08
Nodes (19): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _handle_wake_register() (+11 more)

### Community 46 - "._process_event_inner"
Cohesion: 0.04
Nodes (6): on_progress(), _compute_processed_up_to(), _has_non_user_turns(), _is_participant_turn(), _is_seed_turn(), _is_steering_turn()

### Community 47 - "ReconcileScheduler"
Cohesion: 0.05
Nodes (6): FairQueue, ReconcileScheduler, Trigger, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 49 - "._run_agent_task"
Cohesion: 0.07
Nodes (7): on_huddle(), on_progress(), on_huddle(), _event_token_tenant(), _select_dispatch_tier(), DispatchMeta, event_session_tenant_kwargs()

### Community 50 - "vcs_approval.py"
Cohesion: 0.07
Nodes (19): get_installation_manager(), is_shared_installation_manager(), reset_installation_manager(), normalize_gitlab_host(), resolve_ca_bundle(), _usable_ca_file(), ApprovalDriftResult, check_approval_sha_drift() (+11 more)

### Community 51 - "graph/types.ts"
Cohesion: 0.06
Nodes (30): HullLayerControllerProps, DEFAULT_LENS_DURATION_MS, GL_FLOAT, GL_TRIANGLES, GL_UNSIGNED_BYTE, NodeDiamondProgram, UNIFORMS, buildCausalDagLevels() (+22 more)

### Community 52 - "handlers_integration.py"
Cohesion: 0.08
Nodes (22): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+14 more)

### Community 53 - "observations_mgmt.py"
Cohesion: 0.06
Nodes (12): get_report_client(), render_pdf(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations() (+4 more)

### Community 54 - "agents/__init__.py"
Cohesion: 0.06
Nodes (5): Architect, AgentClient, Developer, __getattr__(), SysAdmin

### Community 55 - "EphemeralProvisioner"
Cohesion: 0.06
Nodes (5): RegNonceSecretPort, DispatchMetrics, EphemeralProvisioner, SpawnFailed, SpawnHealthPort

### Community 56 - "JarvisMemoryPage.tsx"
Cohesion: 0.09
Nodes (37): dismissProposals(), EnhancementProposal, getHandoffReports(), getProposals(), HandoffReport, Dashboard(), FilterMode, formatDate() (+29 more)

### Community 57 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 58 - "ClaudeAdapter"
Cohesion: 0.07
Nodes (3): ClaudeAdapter, _parse_priority_aging_sec(), QuotaTracker

### Community 59 - "lifespan.py"
Cohesion: 0.09
Nodes (17): invalidate_binding_cache(), collect_extra_lookup_groups(), on_iam_healthy(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), _health_supervisor_loop() (+9 more)

### Community 60 - "handlers_dispatch.py"
Cohesion: 0.08
Nodes (13): _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent() (+5 more)

### Community 61 - "_run"
Cohesion: 0.12
Nodes (4): PostgresIAMRepository, _ddl(), _run(), ensure_iam_schema()

### Community 62 - "TokenMeter"
Cohesion: 0.07
Nodes (6): get_token_meter(), BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 63 - "._append_and_broadcast"
Cohesion: 0.07
Nodes (4): _is_automated_nudge(), _is_external_input_turn(), get_registry_and_bridge(), strip_binary_turn_payloads()

### Community 64 - "ConversationTurn"
Cohesion: 0.16
Nodes (26): emit_tool_result(), _safe_int(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue() (+18 more)

### Community 65 - "OperationTimeline.tsx"
Cohesion: 0.09
Nodes (30): ApiError, getClosedEvents(), getService(), getTopology(), ArchitectureEvent, ArgoCDOperation, Service, TopologyResponse (+22 more)

### Community 66 - "ArchitectureGraph.tsx"
Cohesion: 0.09
Nodes (26): HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout(), ArchitectureGraphInner(), buildGraph() (+18 more)

### Community 67 - "useTimeKeeper.ts"
Cohesion: 0.12
Nodes (24): createSchedule(), deleteSchedule(), getSchedules(), refineInstructions(), ScheduleCreatePayload, ScheduleItem, toggleSchedule(), updateSchedule() (+16 more)

### Community 68 - "cache.py"
Cohesion: 0.13
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 69 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.08
Nodes (4): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnPollResult, SpawnStatus

### Community 70 - ".start_event_loop"
Cohesion: 0.07
Nodes (4): get_infra_notify(), set_flow_collector(), FlowSnapshot, FlowCollector

### Community 71 - "ToolContext"
Cohesion: 0.11
Nodes (8): handle_classify_event(), handle_defer_event(), handle_hold_watch(), handle_request_user_approval(), handle_respond_to_jarvis(), handle_wait_for_agent(), handle_wait_for_jarvis(), ToolContext

### Community 72 - "llm_error_classifier.py"
Cohesion: 0.10
Nodes (11): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+3 more)

### Community 73 - "archive_models.py"
Cohesion: 0.12
Nodes (11): canonical_digest(), stored_copy_matches(), ArchiveUnavailableError, _as_dict(), build_summary_json(), dedup_turn_images(), _evidence(), _first_image_index() (+3 more)

### Community 74 - "._poll_pr_feedback"
Cohesion: 0.07
Nodes (9): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+1 more)

### Community 75 - "jira.py"
Cohesion: 0.13
Nodes (12): UserContext, approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission() (+4 more)

### Community 76 - "TaskTokenRedisAdapter"
Cohesion: 0.13
Nodes (7): _decode(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 78 - "KnowledgeGraphStore"
Cohesion: 0.15
Nodes (5): _acquire(), _acquire_public_slot(), KnowledgeGraphStore, _sanitize(), _with_timeout()

### Community 79 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 80 - "archive_repo_memory.py"
Cohesion: 0.12
Nodes (8): keyset_rows(), OutageSwitch, InMemoryReportArchiveRepository, _score(), _indexed_at(), report_key(), sanitize_archive_payload(), sanitize_text()

### Community 81 - "ArchiveDatabasePool"
Cohesion: 0.10
Nodes (5): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveDatabasePool, WorkerStatusReporter

### Community 84 - "cli-setup.js"
Cohesion: 0.12
Nodes (24): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+16 more)

### Community 85 - "StateWatcher"
Cohesion: 0.10
Nodes (3): _QueueEntry, StateWatcher, _Subscription

### Community 91 - "d8_task_token.py"
Cohesion: 0.11
Nodes (11): _is_external_d8_request(), _renew_if_valid_path(), resolve_d8_optional_caller(), _build_principal(), extract_task_token(), get_task_token_missing_counts(), is_verified_global_task_token_for_event(), record_task_token_missing() (+3 more)

### Community 92 - "PulseBatch"
Cohesion: 0.10
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 93 - "entity_extractor.py"
Cohesion: 0.14
Nodes (12): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, _clean_neuron_id(), _format_graph_context() (+4 more)

### Community 94 - "HeadhunterCircuitBreaker"
Cohesion: 0.10
Nodes (3): HeadhunterCircuitBreaker, PlatformBreakerStatus, _raise_if_systemic_failure()

### Community 95 - "jira_incident.py"
Cohesion: 0.12
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 96 - "create_schedule"
Cohesion: 0.09
Nodes (6): RefineRequest, RefineResponse, create_schedule(), list_schedules(), _load_brain_context(), refine_instructions()

### Community 97 - "ZsetKeysetCursor"
Cohesion: 0.13
Nodes (4): MemoryRelief, ZsetKeysetCursor, _missing(), trim_index()

### Community 98 - "ArchiveTenantFilter"
Cohesion: 0.13
Nodes (7): ArchiveTenantFilter, build_tenant_filter(), _is_break_glass(), matches_tenant_filter(), _norm_email(), tenant_sql_args(), ReportArchiveRepository

### Community 100 - "AsyncGitHubClient"
Cohesion: 0.17
Nodes (5): AsyncGitHubClient, _handle_rate_limit(), _paginate_github_get(), parse_github_next_link(), _safe_parse_int()

### Community 102 - "inspect"
Cohesion: 0.18
Nodes (7): ItemResult, _accepts_raw_sha1(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s(), upsert_with_raw_sha1(), warm_copy_confirmed()

### Community 103 - "claude-guard.js"
Cohesion: 0.15
Nodes (16): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+8 more)

### Community 104 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 106 - "tool_router.py"
Cohesion: 0.11
Nodes (4): handle_search_open_incidents(), IdleTimeoutPort, IncidentAdapterPort, StateWatcherPort

### Community 107 - "reconcile.py"
Cohesion: 0.20
Nodes (9): _build_redis_client(), _fetch_commit_sha(), _fetch_file_content(), _fetch_tree(), _get_github_headers(), _get_gitlab_headers(), main(), _parse_frontmatter() (+1 more)

### Community 108 - "topology_assembler.py"
Cohesion: 0.27
Nodes (12): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons(), _ingest_memories() (+4 more)

### Community 109 - "observers/kargo.py"
Cohesion: 0.19
Nodes (7): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s()

### Community 110 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 111 - "create_adapter"
Cohesion: 0.14
Nodes (6): generate_event_title(), get_adapter(), _get_semaphore(), create_adapter(), get_quota_tracker(), sanitize_title()

### Community 112 - "_sanitize_analysis_text"
Cohesion: 0.12
Nodes (9): _clamp_confidence(), _prepare_console_tail(), _redact_match(), _redact_secrets_in_text(), _sanitize_analysis_text(), _sanitize_console_tail(), _strip_newlines(), _validate_analysis() (+1 more)

### Community 113 - "._process_candidates"
Cohesion: 0.12
Nodes (3): _flood_service_key(), _outage_service_key(), _service_key()

### Community 116 - "utils/__init__.py"
Cohesion: 0.18
Nodes (8): get_github_auth(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 119 - "slack_iam_actions.py"
Cohesion: 0.26
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 123 - "ShiftsPage.tsx"
Cohesion: 0.25
Nodes (15): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+7 more)

### Community 124 - "slack_signing.py"
Cohesion: 0.26
Nodes (7): derive_slack_hmac_key(), sign_card_token(), sign_onboarding_token(), _sign_token(), verify_card_token(), verify_onboarding_token(), _verify_token()

### Community 128 - "JenkinsPlatformPort"
Cohesion: 0.13
Nodes (4): BuildDetails, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 129 - "AgentSessionStore"
Cohesion: 0.25
Nodes (5): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope()

### Community 131 - "ArchitectureEvent"
Cohesion: 0.16
Nodes (3): ArchitectureEvent, list_events(), report_tampering()

### Community 134 - "generate_map.py"
Cohesion: 0.21
Nodes (6): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay()

### Community 135 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 139 - "ArchiveBackfillSweeper"
Cohesion: 0.18
Nodes (4): cheap_candidates(), fetch_docs(), _get_many(), ArchiveBackfillSweeper

### Community 141 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 146 - "handlers_cross_event.py"
Cohesion: 0.23
Nodes (5): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), can_cross_event_mutate()

### Community 147 - "build"
Cohesion: 0.29
Nodes (5): build(), _loop(), main(), touch_health(), redis_selftest()

### Community 148 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 156 - "SecurityError"
Cohesion: 0.24
Nodes (4): _check_security(), safe_execution(), wrapper(), SecurityError

### Community 161 - "has_unevaluated_close_blocker"
Cohesion: 0.22
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 170 - "nightwatcher_prompt.py"
Cohesion: 0.32
Nodes (3): build_manifest_table(), build_system_prompt(), extract_event_links()

### Community 173 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 174 - "subreaper.py"
Cohesion: 0.38
Nodes (3): handler(), main(), setup_subreaper()

### Community 190 - "build_gate_context"
Cohesion: 0.33
Nodes (3): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len()

## Knowledge Gaps
- **103 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `queue.py`, `dependencies.py`, `ArchitectureEvent`, `typing`, `is_tenancy_enforced`, `HeadhunterJira`, `brain.py`, `ArchiveBackfillSweeper`, `GitLabPlatform`, `ScheduleRepository`, `EventDocument`, `blackboard.py`, `build`, `EventRepository`, `EventType`, `DashboardWSAdapter`, `nightwatcher_tools.py`, `dispatch.py`, `Brain`, `prompt_sanitize.py`, `src/models.py`, `slack.py`, `main.py`, `ArchiveReportWriter`, `agent_ws_handler.py`, `update_notebook_note`, `observations_mgmt.py`, `handlers_dispatch.py`, `ConversationTurn`, `.start_event_loop`, `jira.py`, `BrainSkillLoader`, `LiveAPIAdapter`, `TopologyRepository`, `PulseBatch`, `create_schedule`, `ZsetKeysetCursor`, `inspect`, `tool_router.py`, `observers/kargo.py`, `create_adapter`?**
  _High betweenness centrality (0.148) - this node is a cross-community bridge._
- **Are the 111 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 111 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.008001464799047881 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `queue.py`, `typing`, `GitHubPlatform`, `is_tenancy_enforced`, `handlers_planning.py`, `brain.py`, `GitLabPlatform`, `EventDocument`, `blackboard.py`, `SlackChannel`, `handlers_cross_event.py`, `EventRepository`, `DashboardWSAdapter`, `dispatch.py`, `Brain`, `prompt_sanitize.py`, `src/models.py`, `formatter.py`, `slack.py`, `Aligner`, `._process_event_inner`, `._run_agent_task`, `handlers_integration.py`, `handlers_dispatch.py`, `._append_and_broadcast`, `ToolContext`, `._poll_pr_feedback`, `IdleTimeoutManager`, `LiveAPIAdapter`, `._handle_tool_call`, `tool_router.py`, `src/ports.py`?**
  _High betweenness centrality (0.047) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `queue.py` be split into smaller, more focused modules?**
  _Cohesion score 0.0212844903190987 - nodes in this community are weakly interconnected._
- **Why does `GitHubPlatform` connect `GitHubPlatform` to `ConversationTurn`, `.extract_github_state_key`, `.parse_pr_url`, `queue.py`, `typing`, `.load_review_response_instruction`, `AsyncGitHubClient`, `._poll_pr_feedback`, `VcsPlatformPort`, `GitLabPlatform`, `EventDocument`, `Headhunter`, `HeadhunterCircuitBreaker`?**
  _High betweenness centrality (0.047) - this node is a cross-community bridge._