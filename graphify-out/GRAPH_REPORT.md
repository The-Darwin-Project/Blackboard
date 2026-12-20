# Graph Report - Blackboard  (2026-12-20)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 8204 nodes · 22329 edges · 232 communities (131 shown, 101 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 1781 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `ee06a303`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- BlackboardState
- PrincipalContext
- typing
- infer_tenant_stamp
- Brain
- src/models.py
- queue.py
- client.ts
- main.py
- auth.py
- WorkspaceInspector.tsx
- GitHubPlatform
- ref_react
- is_tenancy_enforced
- GitLabPlatform
- Archivist
- Headhunter
- iam.ts
- brain.py
- json
- EventRepository
- EventSidebar.tsx
- credentials.js
- archive_item.py
- IAMNotFoundError
- EventDocument
- IAMDatabasePool
- tool_gates.py
- AssistanceRequestRecord
- useWorkspaceScope
- formatter.py
- api/types.ts
- VcsPlatformPort
- iam/models.py
- ws-client.js
- slack.py
- GitHubAppAuth
- jenkins-mcp.js
- cli-executor.js
- dashboard_ws.py
- App.tsx
- ._process_with_llm
- record_token_usage
- context_parts.py
- dispatch.py
- cognitive_graph.py
- DashboardWSAdapter
- GeminiAdapter
- handlers_integration.py
- _BrainToolContext
- ArchiveUnavailableError
- CortexGraph.tsx
- types.py
- KargoObserver
- agent_ws_handler.py
- storage-recycler.js
- ConversationTurn
- ClaudeAdapter
- CortexPage.tsx
- KubernetesSpawnHealthAdapter
- authz_tenancy.py
- ArchitectureGraph.tsx
- JenkinsAdapter
- handlers_dispatch.py
- headhunter.py
- cortex/types.ts
- archive_reports_pg.py
- _run
- IAMRepositoryPort
- graphMerge.ts
- approval_decision.py
- AgentRegistry
- headhunter_github.py
- TokenMeter
- cache.py
- ArchiveTenantFilter
- ToolContext
- .generate_mermaid
- observations_mgmt.py
- archive_rebuild_cursor.py
- reconcile.py
- StreamGrid.tsx
- graphSync.ts
- TaskTokenRedisAdapter
- graph_recall.py
- KnowledgeGraphStore
- OperationTimeline.tsx
- fileAttachments.ts
- jira.py
- SlackAccessGate
- EphemeralProvisioner
- handlers_cross_event.py
- lifespan.py
- ArgoCDObserver
- archive_models.py
- BrainSkillLoader
- llm_error_classifier.py
- cli-setup.js
- binding_resolver.py
- LiveAPIAdapter
- TopologyRepository
- TokenUtilizationPage.tsx
- handlers_lookup.py
- QuotaTracker
- ColdLookupResult
- archive_repo_pg.py
- ._poll_issues
- archivist_worker.py
- StateWatcher
- jira_incident.py
- dispatch_to_agent
- ReflexSearcher
- ._handle_tool_call
- PulseBatch
- state/ports.py
- ReconcileScheduler
- ws_tenancy.py
- SlackIamNotifier
- claude-guard.js
- state.js
- topology_assembler.py
- AgentSessionStore
- ._github_poll_review_feedback
- FairQueue
- InMemoryEventArchiveRepository
- ref_tanstack_react_query
- catalog-skills.js
- JarvisPeerPort
- utils/__init__.py
- schema.py
- FlowCollector
- ObservationRepository
- graph/types.ts
- orbitalPhysics.ts
- slack_iam_blocks.py
- OIDCKeyAdapter
- ArchiveAlertEvaluator
- HullLayerController.tsx
- Aligner
- BrainLifecyclePort
- ._discover
- JenkinsObserver
- NeuronInfoPanel.tsx
- fetch_active_events_meta
- handlers_planning.py
- HeadhunterJira
- FilterRule
- ._extract_context_flags
- evaluate_gates
- ArchitectureEvent
- IdleTimeoutManager
- RegNonceSecretPort
- ._process_message
- generate_event_title
- ._process_candidates
- has_unevaluated_close_blocker
- usage-tracker.js
- ._poll_and_stage
- ._connect
- ._latest_bot_comment
- GitLabTokenAuth
- ._triage_and_build_evidence
- ._drain_once
- BrainIntrospectionPort
- oidc_prewarm.py
- K8sNonceSecretAdapter
- Trigger
- ArchiveReportWriter
- ._create_system_review_event
- .start_event_loop
- ConversationMessage
- TimeKeeperObserver
- adf_to_markdown
- ._detect_repetition_collapse
- extract_jira_context
- .stop_event_loop
- update_notebook_note
- llm_stats
- prefetch_journal_stamps
- CortexRepository
- _append_user_turn
- build_gate_context
- dex_proxy
- LLMPort
- default_redis_health
- archive_tenant_sql.py
- CognitiveTopologyResponse
- estimate_content_tokens
- get_intermediate_tools
- _PlanDecision
- _parse_drain_timeout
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

## Communities (232 total, 101 thin omitted)

### Community 0 - "BlackboardState"
Cohesion: 0.01
Nodes (4): _filter_journal_entries_for_caller(), delete_notebook_note(), BlackboardState, _match()

### Community 1 - "PrincipalContext"
Cohesion: 0.03
Nodes (74): has_stateless_admin(), _lower_set(), require_authenticated_if_enabled(), require_onboarded_mutation(), resolve_principal(), assert_onboarded(), is_onboarding_enforced(), is_effective_iam_active() (+66 more)

### Community 2 - "typing"
Cohesion: 0.03
Nodes (35): _annotation_replace(), _strip_pipeline_annotations(), _event_label_value(), _secret_name(), _clamp_confidence(), _env_flag(), _prepare_console_tail(), _redact_match() (+27 more)

### Community 3 - "infer_tenant_stamp"
Cohesion: 0.03
Nodes (65): can_view_tenant_item(), infer_tenant_stamp(), matches_active_scope_filter(), extract_requested_scope(), _is_external_d8_request(), _renew_if_valid_path(), require_tenant_read(), resolve_d8_optional_caller() (+57 more)

### Community 4 - "Brain"
Cohesion: 0.02
Nodes (13): Brain, on_huddle(), on_progress(), on_huddle(), on_progress(), _event_token_tenant(), _is_automated_nudge(), _is_participant_turn() (+5 more)

### Community 5 - "src/models.py"
Cohesion: 0.02
Nodes (59): QuotaExhaustedError, RequestExceedsBurstError, TaskBridge, PulseContext, AppNode, ApprovalOption, ChatRequest, ChatResponse (+51 more)

### Community 6 - "queue.py"
Cohesion: 0.03
Nodes (81): resolve_lesson_source_team_id(), get_token_meter(), get_archivist(), EventStatus, _acquire_hh_poll_lock(), _aligner_candidates(), aligner_pending_items(), apply_lessons() (+73 more)

### Community 7 - "client.ts"
Cohesion: 0.03
Nodes (120): ApiError, applyLessons(), approveEvent(), correctMemory(), createKnowledge(), createLesson(), createSchedule(), deleteKnowledge() (+112 more)

### Community 8 - "main.py"
Cohesion: 0.02
Nodes (44): Architect, AgentClient, Developer, set_incident_options(), SysAdmin, set_oidc_adapter(), archive_read_enabled(), archivist_worker_external() (+36 more)

### Community 9 - "auth.py"
Cohesion: 0.03
Nodes (37): can_approve_event(), can_override_domain(), can_rename_event(), _claims_to_user(), _get_header(), get_user_from_request(), get_user_from_websocket(), is_auth_enabled() (+29 more)

### Community 10 - "WorkspaceInspector.tsx"
Cohesion: 0.03
Nodes (96): createChatEvent(), getActiveEvents(), getEventDocument(), getWaitingApprovalEvents(), updateEventTitle(), AppConfig, CiContext, EventEvidence (+88 more)

### Community 11 - "GitHubPlatform"
Cohesion: 0.02
Nodes (4): _get_static_maintainer_emails(), GitHubPlatform, _add_fail(), BoolOutcome

### Community 12 - "ref_react"
Cohesion: 0.04
Nodes (90): closeEvent(), dispatchOpsError(), enforceCasualDomain(), getEventReport(), getReport(), getReports(), submitFeedback(), MessageStatus (+82 more)

### Community 13 - "is_tenancy_enforced"
Cohesion: 0.04
Nodes (22): spawn_event_namer_task(), get_user_from_slack(), extract_tables(), get_agent_notification_text(), get_turn_attachment_color(), SlackChannel, handle_app_home_opened(), handle_app_mention() (+14 more)

### Community 14 - "GitLabPlatform"
Cohesion: 0.04
Nodes (7): _get_allowed_mention_authors(), _get_static_maintainer_emails(), GitLabPlatform, _reconcile_synthetic(), _check_one(), _parse_ts_epoch(), _valid_positive_int()

### Community 15 - "Archivist"
Cohesion: 0.03
Nodes (6): Archivist, _sanitize_lesson_text(), Pulse, _decode_cursor(), _encode_cursor(), VectorStore

### Community 16 - "Headhunter"
Cohesion: 0.04
Nodes (13): Headhunter, _maybe_refresh_snapshot(), _notify_phase_b(), _prune_from_snapshot(), _skip_phase_b(), _on_gh_phase_b_settled(), _iref(), _process_issue() (+5 more)

### Community 17 - "iam.ts"
Cohesion: 0.08
Nodes (83): bustUserCache(), createAssistanceRequest(), createIamBinding(), createIamTeam(), createJoinRequest(), decideJoinRequest(), deleteIamBinding(), deleteIamTeam() (+75 more)

### Community 18 - "brain.py"
Cohesion: 0.04
Nodes (46): _batch_is_terminal_for_flush(), _build_active_overlay(), _build_event_state_tail_block(), _build_transient_overlays(), _build_turn0_anchor(), _call_anchor_get(), _call_anchor_set_nx(), _clear_recall_emitted() (+38 more)

### Community 19 - "json"
Cohesion: 0.04
Nodes (26): loads_dict(), _parse_job_metadata(), canonical_digest(), stored_copy_matches(), _accepts_param(), raw_sha1(), stale_copy_matches(), stored_raw_sha1s() (+18 more)

### Community 20 - "EventRepository"
Cohesion: 0.02
Nodes (3): MessageStatus, PendingApproval, EventRepository

### Community 21 - "EventSidebar.tsx"
Cohesion: 0.05
Nodes (76): getAlignerPending(), getHeadhunterPending(), getHeadhunterStatus(), getJenkinsPending(), getJiraMissions(), headhunterItemAction(), HeadhunterItemActionPayload, HeadhunterTodo (+68 more)

### Community 22 - "credentials.js"
Cohesion: 0.05
Nodes (78): removeAgyMcpServer(), removeClaudeMcpServer(), buildArgoCDMcpConfig(), buildRemoteK8sMcpToml(), createAppJWT(), crypto, discoverAndGenerateTokens(), _discoverAndGenerateTokensInner() (+70 more)

### Community 23 - "archive_item.py"
Cohesion: 0.04
Nodes (14): build(), Backoff, claim_batch(), oom_tail(), ArchiveQueueConsumer, FailureLedger, is_oom(), is_transient() (+6 more)

### Community 24 - "IAMNotFoundError"
Cohesion: 0.06
Nodes (12): MemoryOnboardingMixin, InMemoryIAMRepository, MemoryIAMStore, now_utc(), require_email(), MemoryTeamsMixin, DuplicatePendingRequestError, IAMNotFoundError (+4 more)

### Community 25 - "EventDocument"
Cohesion: 0.04
Nodes (26): _close_unanswered_fc(), _clean_lines(), format_event_state_tail(), _build_closed_block(), build_event_header(), _build_identity_block(), build_immutable_event_anchor(), _build_journal_block() (+18 more)

### Community 26 - "IAMDatabasePool"
Cohesion: 0.06
Nodes (36): IAMDatabaseUnavailableError, IAMDatabasePool, _init_conn(), TeamRecord, append_audit_log(), count_pending_inbox(), list_audit_log(), promote_bootstrap_admins() (+28 more)

### Community 27 - "tool_gates.py"
Cohesion: 0.05
Nodes (79): GateContext, _msg_budget_exhausted(), _msg_defer_wake_iter0(), _msg_domain_casual(), _msg_domain_chaotic(), _msg_domain_clear(), _msg_domain_complex(), _msg_hard_strip_defer() (+71 more)

### Community 28 - "AssistanceRequestRecord"
Cohesion: 0.06
Nodes (25): register_iam_action_handlers(), _handle_action(), AdminGuardrailError, IAMForbiddenError, DecisionOutcome, OnboardingInput, OnboardingResult, submit_user_onboarding() (+17 more)

### Community 29 - "useWorkspaceScope"
Cohesion: 0.06
Nodes (64): bulkDeleteObservations(), deleteObservation(), exportObservations(), generateObservationsReport(), getAgents(), getEventObservations(), getGlobalObservations(), getIncidents() (+56 more)

### Community 30 - "formatter.py"
Cohesion: 0.05
Nodes (39): build_approval_blocks(), build_writein_modal(), _derive_writein_hmac_key(), _escape_mrkdwn(), format_frozen_approval_blocks(), _safe_text(), sign_writein_metadata(), verify_writein_metadata() (+31 more)

### Community 31 - "api/types.ts"
Cohesion: 0.04
Nodes (66): AdminSource, Agent, AppNode, ApprovalEffect, ApprovalResolution, AttachmentKind, AuthUser, BulkDeleteRequest (+58 more)

### Community 32 - "VcsPlatformPort"
Cohesion: 0.04
Nodes (5): _get_canonical_or_alias(), HeadhunterOperationError, PlatformSnapshot, VcsWorkItem, VcsPlatformPort

### Community 33 - "iam/models.py"
Cohesion: 0.07
Nodes (23): collect_extra_lookup_groups(), parse_bootstrap_admins(), parse_bootstrap_teams(), _parse_json_list(), run_iam_bootstrap(), IAMValidationError, IdpManagedError, normalize_email() (+15 more)

### Community 34 - "ws-client.js"
Cohesion: 0.06
Nodes (51): is429Error(), parsePositiveInt(), attachExitPipeDrain(), forceKill(), findPidsByRunToken(), fs, hasValidPgid(), signalChildTree() (+43 more)

### Community 35 - "slack.py"
Cohesion: 0.07
Nodes (26): build_onboarding_home_tab_view(), build_onboarding_cta_blocks(), build_onboarding_modal(), _inp(), _opt(), parse_onboarding_view_state(), _pt(), admit_slack_user() (+18 more)

### Community 36 - "GitHubAppAuth"
Cohesion: 0.05
Nodes (9): AsyncGitHubClient, _find_pem_file(), get_github_auth(), GitHubAppAuth, _handle_rate_limit(), MultiInstallationManager, _paginate_github_get(), parse_github_next_link() (+1 more)

### Community 37 - "jenkins-mcp.js"
Cohesion: 0.05
Nodes (46): handleToolCall(), http, httpGet(), httpPost(), readline, rl, syncHighwater(), TOOLS (+38 more)

### Community 38 - "cli-executor.js"
Cohesion: 0.07
Nodes (53): { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot }, buildCLICommand(), { buildFailedResult, isPoisonedProcessFailure, settlePoison }, buildTimeoutResult(), { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd }, CLAUDE_JSON_PATH, cp, createInactivityWatchdog() (+45 more)

### Community 39 - "dashboard_ws.py"
Cohesion: 0.08
Nodes (28): _parse_ws_attachments(), can_append_message(), TurnAttachment, ChatEventRequest, ChatEventResponse, create_chat_event(), _create_followup(), lookup_event() (+20 more)

### Community 40 - "App.tsx"
Cohesion: 0.06
Nodes (45): dismissProposals(), EnhancementProposal, getConfig(), getHandoffReports(), getProposals(), getWSAuthFailureCallback(), HandoffReport, Incident (+37 more)

### Community 41 - "._process_with_llm"
Cohesion: 0.04
Nodes (10): _BatchContext, _contents_have_pruned_or_decayed(), _ensure_recall_tool_if_needed(), _QuotaShedState, _retry_backoff_delay(), build_global_core_si(), canonical_wire_tools(), compute_prefix_hashes() (+2 more)

### Community 42 - "record_token_usage"
Cohesion: 0.06
Nodes (25): _canonicalize_fix_id(), Entity, extract_entities(), _get_client(), KnowledgeGraphEntities, Relationship, record_token_usage(), get_quota_registry() (+17 more)

### Community 43 - "context_parts.py"
Cohesion: 0.06
Nodes (25): _apply_sibling_signature(), build_function_response(), build_single_function_response(), compress_contents(), _compress_single_msg_parts(), contents_have_pruned_or_decayed(), estimate_msg_tokens(), estimate_tokens() (+17 more)

### Community 44 - "dispatch.py"
Cohesion: 0.06
Nodes (20): _check_security(), _commit_with_task_cap(), consume_wake_task(), _consume(), _consume_queue(), _reconcile_terminal_token_usage(), _record_live_token_usage(), _sanitize_stdout() (+12 more)

### Community 45 - "cognitive_graph.py"
Cohesion: 0.07
Nodes (25): get_blackboard(), get_kg_store(), get_pulse_tracker(), scrub_kg_graph_for_tenant(), dismiss_proposals(), DismissRequest, _filter_cortex_records(), _filter_pulse_batches() (+17 more)

### Community 46 - "DashboardWSAdapter"
Cohesion: 0.10
Nodes (6): DashboardWSAdapter, _expired_principal(), _is_jwt_expired(), _split_bindings(), _strip_expired_roles(), prompt_display_name()

### Community 47 - "GeminiAdapter"
Cohesion: 0.08
Nodes (12): _attach_signature_to_parts(), _clone_part_with_sig(), _clone_part_with_text(), _coerce_part(), _decode_sig_bytes(), _extract_call_syntax(), _extract_part_signature(), GeminiAdapter (+4 more)

### Community 48 - "handlers_integration.py"
Cohesion: 0.07
Nodes (24): _alert_wrapper_retrigger(), _do_retrigger(), _get_jira_reporter(), handle_refresh_github_context(), _emit(), handle_refresh_gitlab_context(), handle_refresh_kargo_context(), _is_darwin_reentrant_caller() (+16 more)

### Community 50 - "ArchiveUnavailableError"
Cohesion: 0.07
Nodes (12): ArchiveBreaker, in_bulk_read(), is_soft_failure(), ArchiveUnavailableError, cold_tier_ready(), is_archive_unavailable(), is_missing_schema(), is_saturated() (+4 more)

### Community 51 - "CortexGraph.tsx"
Cohesion: 0.09
Nodes (30): CortexGraph(), SIGMA_SETTINGS, SIGMA_STYLE, DragAndEdgeHandler(), DragAndEdgeHandlerProps, GraphLoader(), GraphLoaderProps, writeNodePosition() (+22 more)

### Community 52 - "types.py"
Cohesion: 0.08
Nodes (21): reset_quota_registry(), derive_llm_priority(), get_default_role_cli_map(), _get_timeout_env_warned(), _get_timeout_order_warned(), is_partial_control_token(), LLMStreamInterChunkTimeoutError, LLMStreamTimeoutError (+13 more)

### Community 53 - "KargoObserver"
Cohesion: 0.08
Nodes (9): build_verification_dedup_key(), extract_latest_verification(), is_verification_stale(), _parse_ts(), project_stage_status(), resolve_stage_freight(), _s(), KargoObserver (+1 more)

### Community 54 - "agent_ws_handler.py"
Cohesion: 0.10
Nodes (14): _abort_pending_registration(), _acquire_reg_locks(), agent_websocket_handler(), _close_quietly(), _complete_registration(), _get_by_id_internal(), _get_reg_lock(), _heartbeat() (+6 more)

### Community 55 - "storage-recycler.js"
Cohesion: 0.08
Nodes (35): withTaskStorage(), MAX_TASK_WALL_MS, parseTimerMs(), resolveStorageRoot(), resolveTimeoutMs(), ROLE_TIMEOUTS, STORAGE_ACTIVITY_HEARTBEAT_MS, STORAGE_MAX_TIER3_DELETIONS (+27 more)

### Community 56 - "ConversationTurn"
Cohesion: 0.13
Nodes (27): emit_tool_result(), handle_inspect_event(), handle_post_sticky_note(), handle_read_sticky_notes(), handle_ask_release_ai(), handle_comment_jira_issue(), handle_fetch_jira_issue(), handle_greenwave() (+19 more)

### Community 57 - "ClaudeAdapter"
Cohesion: 0.08
Nodes (7): ClaudeAdapter, Reservation, FunctionCall, LLMChunk, LLMResponse, TokenUsage, delta()

### Community 58 - "CortexPage.tsx"
Cohesion: 0.10
Nodes (39): getCognitiveGraph(), getCognitiveTopology(), getCortexActivity(), getKnowledgeById(), getMemory(), getRecentPulses(), TopologyCommunity, InspectorRailTab (+31 more)

### Community 59 - "KubernetesSpawnHealthAdapter"
Cohesion: 0.07
Nodes (5): KubernetesSpawnHealthAdapter, _PodHealthState, SpawnHealthPort, SpawnPollResult, SpawnStatus

### Community 60 - "authz_tenancy.py"
Cohesion: 0.11
Nodes (16): _degraded_allowed(), resolve_slack_followup_stamp(), resolve_slack_intake_stamp(), resolve_chat_stamp(), resolve_followup_stamp(), _can_access(), can_mutate_tenant_item(), canonical_workspace_id() (+8 more)

### Community 61 - "ArchitectureGraph.tsx"
Cohesion: 0.08
Nodes (29): getGraphData(), GraphResponse, HealthStatus, NodeType, AppNodeData, applyDagreLayout(), applyGridLayout(), applyLayout() (+21 more)

### Community 62 - "JenkinsAdapter"
Cohesion: 0.07
Nodes (5): BuildDetails, JenkinsAdapter, JenkinsPlatformPort, JobRunState, ViewScanResult

### Community 63 - "handlers_dispatch.py"
Cohesion: 0.08
Nodes (14): _consecutive_tpm_defers(), _emit_undelivered_tool_result(), _get_event_role_conn(), get_registry_and_bridge(), handle_message_agent(), handle_reply_to_agent(), handle_report_incident(), handle_select_agent() (+6 more)

### Community 64 - "headhunter.py"
Cohesion: 0.07
Nodes (8): HeadhunterCircuitBreaker, PlatformBreakerStatus, PlatformQueueItem, on_headhunter_done(), _raise_if_systemic_failure(), start_headhunter_task(), _safe_int(), _validate_plan_yaml()

### Community 65 - "cortex/types.ts"
Cohesion: 0.12
Nodes (32): getEventPulses(), EventSource, TopologyEdge, TopologyNode, CortexInspectorRail(), CortexInspectorRailProps, TABS, CortexLiveFeed() (+24 more)

### Community 66 - "archive_reports_pg.py"
Cohesion: 0.08
Nodes (11): _indexed_at(), PgReportArchiveRepository, report_key(), sanitize_archive_payload(), sanitize_col(), sanitize_text(), build_tenant_filter(), _is_break_glass() (+3 more)

### Community 67 - "_run"
Cohesion: 0.13
Nodes (3): IAMInternalError, PostgresIAMRepository, _run()

### Community 68 - "IAMRepositoryPort"
Cohesion: 0.06
Nodes (3): AuthzCachePort, GroupProviderPort, IAMRepositoryPort

### Community 69 - "graphMerge.ts"
Cohesion: 0.10
Nodes (33): AGENTS, DOMAINS, eventColor(), getExecutiveNeurons(), getStructuralEdges(), HEMISPHERE_X, NEURON_DESCRIPTIONS, PHASE_SKILL_FOLDERS (+25 more)

### Community 70 - "approval_decision.py"
Cohesion: 0.09
Nodes (15): resolve_approval_identity(), execute_approval_decision(), ApprovalDecisionOutcome, DecisionRequest, resolve_selected_option(), synthesize_default_options(), ApprovalDriftResult, check_approval_sha_drift() (+7 more)

### Community 72 - "headhunter_github.py"
Cohesion: 0.08
Nodes (10): _bot_login(), _csv_env(), _consider(), _is_slash_command_only(), _iso(), _mention_pattern(), _parse_ts(), _review_ignore_logins() (+2 more)

### Community 73 - "TokenMeter"
Cohesion: 0.07
Nodes (5): BoundedTeamCounter, normalize_team_id(), _zero_bucket(), TokenMeter, TokenUsageDict

### Community 74 - "cache.py"
Cohesion: 0.12
Nodes (8): _needs_idp_upgrade(), AuthzCacheSubscriber, deserialize_principal(), is_break_glass(), publish_invalidation(), rebind_principal(), serialize_principal(), RedisAuthzCache

### Community 75 - "ArchiveTenantFilter"
Cohesion: 0.07
Nodes (4): ArchiveTenantFilter, EscalationRepository, EventArchiveRepository, ReportArchiveRepository

### Community 76 - "ToolContext"
Cohesion: 0.10
Nodes (8): handle_classify_event(), handle_defer_event(), handle_hold_watch(), handle_request_user_approval(), handle_respond_to_jarvis(), handle_wait_for_jarvis(), IdleTimeoutPort, ToolContext

### Community 78 - "observations_mgmt.py"
Cohesion: 0.08
Nodes (12): render_pdf(), build_obs_point_pred(), get_event_observations(), get_global_observations(), bulk_delete_observations(), BulkDeleteRequest, delete_observation(), export_observations() (+4 more)

### Community 79 - "archive_rebuild_cursor.py"
Cohesion: 0.12
Nodes (13): is_valid_event_id(), clear_deep(), reschedule_or_dead(), safe_cold_get(), ArchiveRebuilder, checkpoint_cursor(), cooperative_sleep(), next_outage_backoff() (+5 more)

### Community 80 - "reconcile.py"
Cohesion: 0.11
Nodes (15): _enumerate_gates(), _GateInfo, generate_phase_tool_map(), _load_gate_registry(), _render_markdown(), _render_ooda_overlay(), _build_redis_client(), _fetch_commit_sha() (+7 more)

### Community 81 - "StreamGrid.tsx"
Cohesion: 0.12
Nodes (25): getFlowMetrics(), FlowMetrics, Dashboard(), FlowHealthWidget(), queueColor(), wipColor(), EmptyState(), LayoutMode (+17 more)

### Community 82 - "graphSync.ts"
Cohesion: 0.11
Nodes (26): DEFAULT_TYPE_BUDGET, KNOWLEDGE_RING, KNOWLEDGE_RING_TYPES, KnowledgeNodeAttributes, knowledgeRingColor(), knowledgeRingLabel(), materializeNeuron(), randomKnowledgeRingPosition() (+18 more)

### Community 83 - "TaskTokenRedisAdapter"
Cohesion: 0.13
Nodes (7): _decode(), parse_rec_member(), _rec_mem(), sadd_ttl(), sha256_hex(), TaskTokenReconnectMixin, TaskTokenRedisAdapter

### Community 84 - "graph_recall.py"
Cohesion: 0.09
Nodes (11): _buffer_recall_pulses(), _init_tool_names(), _recall_hits_to_pulses(), _strip_tool_names(), _clean_neuron_id(), _format_graph_context(), _append_entity_lines(), get_graph_context() (+3 more)

### Community 85 - "KnowledgeGraphStore"
Cohesion: 0.15
Nodes (5): _acquire(), _acquire_public_slot(), KnowledgeGraphStore, _sanitize(), _with_timeout()

### Community 86 - "OperationTimeline.tsx"
Cohesion: 0.11
Nodes (26): getClosedEvents(), getEvents(), ArchitectureEvent, ArgoCDOperation, ActivityStream(), ArchitectureGraph(), EVENT_LABELS, EventItem() (+18 more)

### Community 87 - "fileAttachments.ts"
Cohesion: 0.10
Nodes (27): ApprovalWriteInBox(), Props, useComposerAttachments(), ALLOWED_IMAGE_MIMES, BLOCKED_EXTS, BLOCKED_MIMES, buildPastedSnippetAttachment(), CRED_EXACT (+19 more)

### Community 88 - "jira.py"
Cohesion: 0.13
Nodes (11): approve_mission(), dismiss_mission(), _infer_phase(), _jira_candidates(), _jira_config(), list_missions(), reanalyze_mission(), retry_mission() (+3 more)

### Community 91 - "handlers_cross_event.py"
Cohesion: 0.11
Nodes (12): _coerce_turn_int(), handle_recall_pruned_turns(), _parse_turn_int(), _sanitize_recalled(), can_cross_event_mutate(), _check_cross_event(), _event_source(), _same_private_owner() (+4 more)

### Community 92 - "lifespan.py"
Cohesion: 0.11
Nodes (11): on_iam_healthy(), _health_supervisor_loop(), init_iam_lifespan(), shutdown_iam_lifespan(), _stop_step(), JITIdentityReconciler, _lower_set(), get_iam_reconnect_task() (+3 more)

### Community 94 - "archive_models.py"
Cohesion: 0.17
Nodes (12): as_dict(), _atts(), dedup_turn_images(), _dict_turns(), has_binary_payloads(), _is_binary_att(), restore_image_refs(), strip_archived_binary_payloads() (+4 more)

### Community 96 - "llm_error_classifier.py"
Cohesion: 0.13
Nodes (9): _extract_status_code(), _has_non_retryable_cause(), _is_google_auth_transport_error(), is_rate_limit(), is_transient(), is_transient_llm_error_turn(), _iter_exception_chain(), _matches_mro() (+1 more)

### Community 97 - "cli-setup.js"
Cohesion: 0.12
Nodes (24): { AGENT_CLI }, AGY_HOOKS_PATH, AGY_MCP_PATH, AGY_SKILLS_DIR, CLAUDE_JSON_PATH, CLAUDE_SKILLS_DIR, { execFileSync }, filterSkillsByMode() (+16 more)

### Community 98 - "binding_resolver.py"
Cohesion: 0.13
Nodes (14): _cache_gen(), _BindingSnapshot, current_cache_gen(), _current_gen(), get_all_team_slack_channels(), get_cached_bindings(), _get_lock(), _load_snapshot() (+6 more)

### Community 101 - "TokenUtilizationPage.tsx"
Cohesion: 0.18
Nodes (19): getFlowHistory(), getLlmTelemetry(), FlowSnapshot, LlmTelemetryBreakdown, FlowHistoryPage(), RANGES, SparkCard(), SparkCardProps (+11 more)

### Community 102 - "handlers_lookup.py"
Cohesion: 0.10
Nodes (7): _safe_int(), handle_consult_deep_memory(), handle_lookup_journal(), _safe_seconds(), IncidentAdapterPort, StateWatcherPort, safe_score()

### Community 103 - "QuotaTracker"
Cohesion: 0.10
Nodes (4): get_quota_tracker(), _parse_ceiling_ratio(), QuotaPoolRegistry, QuotaTracker

### Community 104 - "ColdLookupResult"
Cohesion: 0.13
Nodes (5): NegativeMissCache, cold_lookup(), ColdReadTier, _found(), ColdLookupResult

### Community 105 - "archive_repo_pg.py"
Cohesion: 0.10
Nodes (4): ArchiveCorruptError, decode_event_doc(), PgEventArchiveRepository, ensure_schema()

### Community 107 - "archivist_worker.py"
Cohesion: 0.13
Nodes (9): handler(), main(), setup_subreaper(), run_loop(), touch_health(), _loop(), main(), touch_health() (+1 more)

### Community 108 - "StateWatcher"
Cohesion: 0.11
Nodes (3): _QueueEntry, StateWatcher, _Subscription

### Community 109 - "jira_incident.py"
Cohesion: 0.12
Nodes (3): _adf_to_text(), _escape_jql_string(), JiraIncidentAdapter

### Community 110 - "dispatch_to_agent"
Cohesion: 0.11
Nodes (6): _handle_wake_register(), _build_prompt(), _dispatch_timeout_s(), dispatch_to_agent(), TaskTokenClaims, get_task_token_mode()

### Community 111 - "ReflexSearcher"
Cohesion: 0.09
Nodes (3): _cancel_reflex_searcher(), ReflexSearcher, SentenceChunker

### Community 113 - "PulseBatch"
Cohesion: 0.11
Nodes (4): PulseBatch, PulsePort, PulseObserver, PulseTracker

### Community 114 - "state/ports.py"
Cohesion: 0.12
Nodes (4): ApprovalCommitResult, ApprovalResolution, ScheduledEvent, ScheduleRepository

### Community 115 - "ReconcileScheduler"
Cohesion: 0.12
Nodes (4): ReconcileScheduler, QueueTrigger, ResyncTrigger, StalenessGuard

### Community 116 - "ws_tenancy.py"
Cohesion: 0.14
Nodes (6): BoundedEventStampCache, extract_event_id_from_frame(), _filter_argocd_health(), _filter_kargo_stages(), filter_ws_frame_for_client(), WSClientSession

### Community 118 - "claude-guard.js"
Cohesion: 0.15
Nodes (16): classifyInChild(), claudeMergeGuard(), cp, gitHead(), GUARD_SCRIPT, inHookExtraAllowed(), { isReadOnlyRoleName, isMutatingRoleName, normalizeRole }, mergeGuard (+8 more)

### Community 119 - "state.js"
Cohesion: 0.11
Nodes (14): redactDiagnosticText(), { BRAIN_HTTP_URL, DEFAULT_WORK_DIR }, ensureEventDocument(), fs, path, stageEventDocument(), state, { AGENT_ROLE } (+6 more)

### Community 120 - "topology_assembler.py"
Cohesion: 0.26
Nodes (13): _bridge_co_occurrence(), build_topology(), _cluster_communities(), _community_label(), _get_payload(), _ingest_kg(), _ingest_knowledge(), _ingest_lessons() (+5 more)

### Community 121 - "AgentSessionStore"
Cohesion: 0.16
Nodes (7): AgentSession, AgentSessionStore, _maybe_await(), _norm_opt(), _norm_scope(), agent_ws_endpoint(), websocket_endpoint()

### Community 124 - "InMemoryEventArchiveRepository"
Cohesion: 0.16
Nodes (4): OutageSwitch, InMemoryEventArchiveRepository, InMemoryReportArchiveRepository, _score()

### Community 125 - "ref_tanstack_react_query"
Cohesion: 0.21
Nodes (15): getCurrentShift(), getShiftDetail(), getShiftsList(), ShiftReportFull, ShiftReportSummary, FailedClusterBadge(), getISOWeek(), getWeekDates() (+7 more)

### Community 126 - "catalog-skills.js"
Cohesion: 0.15
Nodes (13): AdmZip, AGY_SKILLS_DIR, CLAUDE_SKILLS_DIR, downloadAndExtract(), fs, http, httpGet(), https (+5 more)

### Community 128 - "utils/__init__.py"
Cohesion: 0.18
Nodes (8): _resolve_maintainer_enum(), _dedupe(), _extract_evidence_maintainer_emails(), is_slack_recipient_allowed(), maintainer_env_key(), _resolve_evidence_env_maintainer_emails(), resolve_maintainer_emails(), _resolve_static_env_emails()

### Community 129 - "schema.py"
Cohesion: 0.14
Nodes (4): _ddl(), ensure_iam_schema(), apply_schema_v2(), apply_schema_v3()

### Community 132 - "graph/types.ts"
Cohesion: 0.21
Nodes (13): buildCausalDagLevels(), bfsCollect(), selectColdStartDagNodes(), DEFAULT_BASE_CURVATURE, MAX_EDGE_CURVATURE, tarjanSCC(), CurvedEdgeAssignment, CurvedEdgeDirection (+5 more)

### Community 133 - "orbitalPhysics.ts"
Cohesion: 0.20
Nodes (17): compareCommunityIds(), CommunitySeed, computeCommunityMotion(), computeNodeHome(), finiteOr(), getWorldRestPositions(), hashPhase(), isBeltCommunity() (+9 more)

### Community 134 - "slack_iam_blocks.py"
Cohesion: 0.27
Nodes (8): _btn(), build_assistance_card_blocks(), build_join_request_card_blocks(), _escape_mrkdwn(), format_frozen_assistance_card_blocks(), format_frozen_join_card_blocks(), _identity_line(), _safe_note()

### Community 137 - "HullLayerController.tsx"
Cohesion: 0.21
Nodes (14): createCachedBucketHullComputer(), drawNebulaHull(), HullLayerController(), HullLayerControllerProps, traceHullPath(), computeCommunityHulls(), convexHullAndrew(), expandPolygonFromCentroid() (+6 more)

### Community 143 - "NeuronInfoPanel.tsx"
Cohesion: 0.21
Nodes (11): asNumber(), asString(), asStringArray(), Badge(), colorForType(), describeNeuron(), FALLBACK_COLORS, Hdr() (+3 more)

### Community 144 - "fetch_active_events_meta"
Cohesion: 0.16
Nodes (3): ActiveEventMeta, fetch_active_events_meta(), is_automated_wip_event()

### Community 145 - "handlers_planning.py"
Cohesion: 0.23
Nodes (7): _auto_complete_step(), _canonical_role(), handle_create_plan(), handle_get_plan_progress(), _is_failed_turn(), _is_orchestrator_turn(), _normalize_step_id()

### Community 148 - "._extract_context_flags"
Cohesion: 0.15
Nodes (3): compute_dispatch_backpressure(), ContextFlags, _safe_int_env()

### Community 149 - "evaluate_gates"
Cohesion: 0.15
Nodes (7): count_agent_waits_in_dispatch_epoch(), evaluate_gates(), is_defer_event_available(), is_wait_for_user_admissible_after_response(), _msg_wait_loop(), _pred_wait_loop(), _single_tool_survives_gates()

### Community 156 - "generate_event_title"
Cohesion: 0.18
Nodes (4): generate_event_title(), get_adapter(), _get_semaphore(), sanitize_title()

### Community 158 - "has_unevaluated_close_blocker"
Cohesion: 0.20
Nodes (5): has_unevaluated_close_blocker(), _pred_jarvis_response(), _pred_unevaluated_close(), is_jarvis_acknowledgment(), is_stabilization_wake()

### Community 159 - "usage-tracker.js"
Cohesion: 0.29
Nodes (9): ALL_KEYS, createTaskUsageAccumulator(), startSpawn(), diffAndAdd(), emptyUsage(), extractStreamUsage(), inferProvider(), normalizeUsage() (+1 more)

### Community 182 - "adf_to_markdown"
Cohesion: 0.57
Nodes (7): adf_to_markdown(), _apply_marks(), _children(), _render(), _render_list(), _render_list_item(), _render_table_like()

### Community 199 - "_append_user_turn"
Cohesion: 0.33
Nodes (3): _append_user_turn(), _is_function_response_part(), _validated_parts()

### Community 200 - "build_gate_context"
Cohesion: 0.33
Nodes (3): build_gate_context(), conversation_has_decayed_turns(), _decay_payload_len()

### Community 211 - "CognitiveTopologyResponse"
Cohesion: 0.67
Nodes (4): CognitiveTopologyResponse, CortexGraphProps, MergeGraphInput, DagDirection

## Knowledge Gaps
- **101 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `BlackboardState` connect `BlackboardState` to `typing`, `infer_tenant_stamp`, `Brain`, `src/models.py`, `queue.py`, `FlowCollector`, `main.py`, `auth.py`, `fetch_active_events_meta`, `brain.py`, `HeadhunterJira`, `json`, `EventRepository`, `ArchitectureEvent`, `archive_item.py`, `EventDocument`, `generate_event_title`, `slack.py`, `dashboard_ws.py`, `record_token_usage`, `cognitive_graph.py`, `DashboardWSAdapter`, `ArchiveReportWriter`, `ConversationMessage`, `agent_ws_handler.py`, `ConversationTurn`, `update_notebook_note`, `authz_tenancy.py`, `handlers_dispatch.py`, `headhunter.py`, `headhunter_github.py`, `.generate_mermaid`, `observations_mgmt.py`, `archive_rebuild_cursor.py`, `jira.py`, `BrainSkillLoader`, `LiveAPIAdapter`, `TopologyRepository`, `handlers_lookup.py`, `ColdLookupResult`, `PulseBatch`, `state/ports.py`, `ws_tenancy.py`?**
  _High betweenness centrality (0.129) - this node is a cross-community bridge._
- **Are the 104 inferred relationships involving `BlackboardState` (e.g. with `DashboardWSAdapter` and `LiveAPIAdapter`) actually correct?**
  _`BlackboardState` has 104 INFERRED edges - model-reasoned connections that need verification._
- **Should `BlackboardState` be split into smaller, more focused modules?**
  _Cohesion score 0.008895478131949592 - nodes in this community are weakly interconnected._
- **Why does `ConversationTurn` connect `ConversationTurn` to `BlackboardState`, `typing`, `Brain`, `src/models.py`, `queue.py`, `auth.py`, `Aligner`, `GitHubPlatform`, `BrainLifecyclePort`, `is_tenancy_enforced`, `GitLabPlatform`, `handlers_planning.py`, `brain.py`, `EventRepository`, `EventDocument`, `formatter.py`, `slack.py`, `dashboard_ws.py`, `._process_with_llm`, `context_parts.py`, `DashboardWSAdapter`, `handlers_integration.py`, `authz_tenancy.py`, `handlers_dispatch.py`, `._notify_active_events`, `approval_decision.py`, `headhunter_github.py`, `ToolContext`, `handlers_cross_event.py`, `LiveAPIAdapter`, `handlers_lookup.py`, `._handle_tool_call`, `state/ports.py`?**
  _High betweenness centrality (0.047) - this node is a cross-community bridge._
- **Are the 26 inferred relationships involving `Brain` (e.g. with `DashboardWSAdapter` and `AgentSessionStore`) actually correct?**
  _`Brain` has 26 INFERRED edges - model-reasoned connections that need verification._
- **Should `PrincipalContext` be split into smaller, more focused modules?**
  _Cohesion score 0.03337836316559721 - nodes in this community are weakly interconnected._
- **Why does `Brain` connect `Brain` to `BlackboardState`, `PrincipalContext`, `FlowCollector`, `queue.py`, `main.py`, `BrainLifecyclePort`, `Archivist`, `fetch_active_events_meta`, `brain.py`, `._extract_context_flags`, `EventRepository`, `IdleTimeoutManager`, `EventDocument`, `AssistanceRequestRecord`, `slack.py`, `._resolve_llm_params`, `dashboard_ws.py`, `._process_with_llm`, `dispatch.py`, `DashboardWSAdapter`, `.start_event_loop`, `._detect_repetition_collapse`, `extract_jira_context`, `.stop_event_loop`, `ConversationTurn`, `authz_tenancy.py`, `handlers_dispatch.py`, `._escalation_blocked`, `._sweep_waiting_approval_zombies`, `graph_recall.py`, `.set_headhunter_close_signal`, `BrainSkillLoader`, `StateWatcher`, `ReflexSearcher`, `PulseBatch`, `ReconcileScheduler`, `ws_tenancy.py`, `AgentSessionStore`, `JarvisPeerPort`?**
  _High betweenness centrality (0.042) - this node is a cross-community bridge._