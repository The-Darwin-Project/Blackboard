# BlackBoard/src/models.py
# @ai-rules:
# 1. [Constraint]: All models are Pydantic BaseModel. Use Field() for defaults and descriptions.
# 2. [Pattern]: MessageStatus enum gates the read-receipt protocol (SENT -> DELIVERED -> EVALUATED).
# 3. [Gotcha]: ConversationTurn.status defaults to SENT for backward compat with existing Redis data.
# 4. [Pattern]: EventInput.evidence uses field_validator to coerce plain str -> EventEvidence for backward compat with existing Redis data.
# 5. [Pattern]: EventDocument.slack_* fields and ConversationTurn.source are Optional for backward compat with existing Redis data (pre-Slack events have None).
# 6. [Pattern]: EventDocument.created_by_email is Optional[str] for backward compat -- existing Redis events deserialize with None.
# 7. [Pattern]: EventDocument.created_by_email validator normalizes non-string/empty/whitespace values to None (defense against garbage data corrupting the None-vs-string ownership check in auth.py).
"""Pydantic schemas for Darwin Blackboard state layers."""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional, TypedDict

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .event_types import EventSource


# =============================================================================
# Escalation Scope Mapping (Domain constant — hexagonal boundary safe)
# =============================================================================

ESCALATION_SCOPE_MAP: dict[str, str] = {
    "kargo_stage": "kargo",
    "service": "health",
    "system": "sync",
    "jira": "jira",
    "github_issue": "health",
    "ci_gating": "jenkins",
    "gitlab_mr": "review",
    "github_pr": "review",
    "code_review": "review",
}
"""Maps subject_type -> escalation scope field suffix.

Used by: handlers_dispatch (set), aligner (gate check), nightwatcher (clear).
Storage: HASH field `escalation_flag:{scope}` on `darwin:service:{name}`.
"""


# =============================================================================
# Service State (Metadata Layer)
# =============================================================================

class Metrics(BaseModel):
    """Runtime metrics for a service. Legacy zero-value default -- no active writer
    (KubernetesObserver removed; ArgoCD health/sync is the sole health source)."""
    # Note: CPU can exceed 100% on multi-core systems or due to K8s metrics timing
    # Memory can briefly exceed 100% with swap. No upper bound enforced.
    cpu: float = Field(0.0, ge=0.0, description="CPU usage percentage")
    memory: float = Field(0.0, ge=0.0, description="Memory usage percentage")
    error_rate: float = Field(0.0, ge=0.0, description="Error rate percentage")

class Service(BaseModel):
    """A service in the Blackboard state."""
    name: str
    version: str = "unknown"
    metrics: Metrics = Field(default_factory=Metrics)
    dependencies: list[str] = Field(default_factory=list, description="List of dependency target names")
    last_seen: float = Field(default_factory=time.time, description="Unix timestamp of last telemetry")
    source_repo_url: Optional[str] = Field(None, description="Application source code repository URL")
    gitops_repo: Optional[str] = Field(None, description="GitOps repo short name (owner/repo)")
    gitops_repo_url: Optional[str] = Field(None, description="GitOps repository URL (Helm charts, values)")
    gitops_config_path: Optional[str] = Field(None, description="Config path within gitops repo (e.g., helm/values.yaml, kustomize/overlays)")
    replicas_ready: Optional[int] = Field(None, description="Number of ready replicas from K8s")
    replicas_desired: Optional[int] = Field(None, description="Desired replica count from K8s")
    escalation_flag: Optional[str] = Field(None, description="Escalation suppression: event_id|reason (synthesized from scoped fields)")
    escalation_scope: Optional[str] = Field(None, description="Which scope produced escalation_flag: health, kargo, or sync")
    namespace: Optional[str] = Field(None, description="K8s namespace of the owning Deployment (from ArgoCD resource entry)")
    health_status: Optional[str] = Field(None, description="ArgoCD resource health.status: Healthy, Progressing, Degraded, Missing, Unknown")
    sync_status: Optional[str] = Field(None, description="ArgoCD resource sync status: Synced, OutOfSync, Unknown")
    argocd_app: Optional[str] = Field(None, description="Owning ArgoCD Application key: '{namespace}/{name}'")
    argocd_instance: Optional[str] = Field(None, description="Owning ArgoCD instance slug")
    last_operations: Optional[list] = Field(None, description="Recent ArgoCD operation history (current + last 5 sync history entries)")


# =============================================================================
# Graph Visualization (Cytoscape.js - GRAPH_SPEC.md)
# =============================================================================

class NodeType(str, Enum):
    """Types of nodes in the architecture graph."""
    SERVICE = "service"
    DATABASE = "database"
    CACHE = "cache"
    EXTERNAL = "external"


class HealthStatus(str, Enum):
    """Health status for nodes."""
    HEALTHY = "healthy"
    WARNING = "warning"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


class GraphNode(BaseModel):
    """A node in the architecture graph."""
    id: str = Field(..., description="Unique node identifier (service name)")
    type: NodeType = Field(..., description="Node type determines shape/icon")
    label: str = Field(..., description="Display label")
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional data: version, health, health_status, sync_status, namespace, replicas"
    )


class GraphEdge(BaseModel):
    """An edge in the architecture graph."""
    source: str = Field(..., description="Source node ID")
    target: str = Field(..., description="Target node ID")
    protocol: str = Field("HTTP", description="Wire protocol: HTTP, SQL, REDIS, gRPC, etc.")
    type: str = Field("hard", description="Dependency type: 'hard' or 'async'")


class TicketNode(BaseModel):
    """An ephemeral node representing an active event/ticket in the graph."""
    id: str | None = None
    event_id: str
    service: str | None = None
    status: str = Field(..., description="EventStatus value: new, active, deferred, waiting_approval")
    source: str = Field("", description="aligner, chat, slack, headhunter (future)")
    reason: str = Field(..., description="Truncated event reason (first 80 chars)")
    turn_count: int = 0
    elapsed_seconds: float = 0.0
    current_agent: str | None = None
    defer_count: int = 0
    defer_until: float | None = Field(None, description="Unix seconds when defer timer fires")
    defer_started_at: float | None = Field(None, description="Unix seconds of last brain.defer turn")
    has_work_plan: bool = False
    resolved_service: str | None = None
    workspace_scope: Optional[Literal["private", "team", "global"]] = None
    team_id: Optional[str] = None
    workspace_id: Optional[str] = None
    created_by_email: Optional[str] = None


class AppNode(BaseModel):
    """A config-only ArgoCD Application node (zero workload resources)."""
    name: str = Field(..., description="ArgoCD Application name (from app key)")
    health: str = Field(..., description="ArgoCD app-level health: Healthy, Degraded, Missing, Unknown")
    sync_status: str = Field(..., description="ArgoCD sync status: Synced, OutOfSync, Unknown")
    namespace: str = Field(..., description="ArgoCD Application namespace")
    argocd_app: str = Field(..., description="Full app key: namespace/name")
    argocd_instance: Optional[str] = Field(None, description="Owning ArgoCD instance slug")
    last_seen: Optional[float] = Field(None, description="Unix timestamp of last observer tick")


class GraphResponse(BaseModel):
    """Response for /topology/graph endpoint."""
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    tickets: list[TicketNode] = Field(default_factory=list, description="Active event tickets as ephemeral nodes")
    apps: list[AppNode] = Field(default_factory=list, description="Config-only ArgoCD Application nodes")


# =============================================================================
# Architecture Events (for correlating metrics with changes)
# =============================================================================

class EventType(str, Enum):
    """Types of architecture events."""
    TELEMETRY_RECEIVED = "telemetry_received"
    SERVICE_DISCOVERED = "service_discovered"
    # Drift detection (version changes)
    DEPLOYMENT_DETECTED = "deployment_detected"
    # Anomaly events (Aligner observations)
    HIGH_CPU_DETECTED = "high_cpu_detected"
    HIGH_MEMORY_DETECTED = "high_memory_detected"
    HIGH_ERROR_RATE_DETECTED = "high_error_rate_detected"
    ANOMALY_RESOLVED = "anomaly_resolved"
    ALIGNER_OBSERVATION = "aligner_observation"
    # Architect autonomous analysis
    ARCHITECT_ANALYZING = "architect_analyzing"
    # SysAdmin execution
    SYSADMIN_EXECUTING = "sysadmin_executing"
    # Brain lifecycle (visible in Activity stream)
    BRAIN_EVENT_CREATED = "brain_event_created"
    BRAIN_AGENT_ROUTED = "brain_agent_routed"
    BRAIN_EVENT_CLOSED = "brain_event_closed"
    BRAIN_EVENT_DEFERRED = "brain_event_deferred"


class ArchitectureEvent(BaseModel):
    """An architecture event for correlation with metrics."""
    type: EventType
    timestamp: float = Field(default_factory=time.time)
    details: dict[str, Any] = Field(default_factory=dict)
    narrative: Optional[str] = None  # Human-readable explanation of the event


# =============================================================================
# Snapshot (Context for Architect)
# =============================================================================

class TopologySnapshot(BaseModel):
    """Current topology state (for Mermaid generation)."""
    services: list[str] = Field(default_factory=list)
    edges: dict[str, list[str]] = Field(default_factory=dict, description="service -> [dependencies]")


class Snapshot(BaseModel):
    """
    Complete Blackboard snapshot for Architect context.
    
    Combines Structure + Metadata for AI reasoning.
    """
    topology: TopologySnapshot = Field(default_factory=TopologySnapshot)
    services: dict[str, Service] = Field(default_factory=dict, description="service_name -> Service")


# =============================================================================
# Conversation History
# =============================================================================

class ConversationMessage(BaseModel):
    """A single message in a conversation."""
    role: Literal["user", "assistant"]
    content: str
    timestamp: float = Field(default_factory=time.time)


# =============================================================================
# Event Queue (Conversation Queue System)
# =============================================================================

class EventStatus(str, Enum):
    """Event lifecycle states."""
    NEW = "new"
    ACTIVE = "active"
    WAITING_APPROVAL = "waiting_approval"
    DEFERRED = "deferred"
    RESOLVED = "resolved"
    CLOSED = "closed"


class EventMetrics(BaseModel):
    """Snapshot metrics attached to event evidence."""
    cpu: float = 0.0
    memory: float = 0.0
    error_rate: float = 0.0
    replicas: str = "unknown"


class CIAnalysis(BaseModel):
    """Validated narrative failure analysis for a ci_gating event.

    LLM-derived and untrusted (built from attacker-influenceable Jenkins console
    logs) -- caps + redaction are applied upstream by
    jenkins_observer.py::_validate_analysis before construction. Stored on
    EventEvidence.ci_context["analysis"] via .model_dump() (ci_context itself
    stays a free-form dict so this model is a validation contract, not a wire
    schema change).
    """
    summary: str = ""
    probable_cause: str = ""
    suggested_next_step: str = ""
    signals: list[str] = []
    confidence: float = 0.0


class JiraContext(TypedDict, total=False):
    """Structured Jira mission context attached to EventEvidence.jira_context.

    TypedDict preserves runtime dict identity for legacy callers while ConfigDict(extra='allow')
    and nullable field annotations tolerate historical Redis/PG16 records with None or extra keys.
    """

    __pydantic_config__ = ConfigDict(extra="allow")

    issue_key: str | None
    project_key: str | None
    issue_url: str | None
    summary: str | None
    status: str | None
    priority: str | None
    components: list[str] | None
    labels: list[str] | None
    mission_label: str | None
    target_service: str | None
    target_repo: str | None


class EventEvidence(BaseModel):
    """Structured evidence for event ticket cards and multi-source rendering."""
    display_text: str = Field(..., description="Human-readable evidence string")
    source_type: str = Field("unknown", description="aligner | chat | headhunter | ...")
    domain: str = Field("disorder", description="Cynefin: disorder|clear|complicated|complex|chaotic|casual")
    severity: str = Field("warning", description="info|warning|critical")
    triggered_by: Optional[str] = Field(
        None, description="Who initiated: Slack display name, 'dashboard', 'system', 'gitlab-bot'"
    )
    metrics: Optional[EventMetrics] = None
    gitlab_context: Optional[dict] = Field(
        None, description="GitLab todo context: todo_id, action_name, project_id, mr_iid, pipeline_status, maintainer"
    )
    kargo_context: Optional[dict] = Field(
        None, description="Kargo stage context: project, stage, promotion, freight, phase, message, failed_step"
    )
    jira_context: Optional[JiraContext] = Field(
        None, description="Jira issue context: issue_key, project_key, issue_url, summary, status, priority, components, labels, mission_label, target_service, target_repo"
    )
    github_context: Optional[dict] = Field(
        None, description="GitHub PR context: owner, repo, pr_number, pr_title, pr_state, action, check_status, head_sha, pr_url, maintainer"
    )
    github_issue_context: Optional[dict] = Field(
        None, description="GitHub Issue context: owner, repo, issue_number, title, body, labels, assignees, html_url, state, author, created_at, skill_label"
    )
    argocd_app: Optional[str] = Field(None, description="Owning ArgoCD Application key (namespace/name) for evidence-based icon resolution")
    ci_context: Optional[dict] = Field(
        None, description="CI gating context: cnv_version, jenkins_url, failed_jobs, missing_jobs, llm_triage, "
        "maintainer, analysis (CIAnalysis.model_dump() -- narrative summary/probable_cause/suggested_next_step/"
        "signals/confidence, see jenkins_observer.py::_validate_analysis)"
    )
    brain_domain: Optional[str] = Field(None, description="Brain-assessed Cynefin domain (overrides source domain when set)")
    brain_severity: Optional[str] = Field(None, description="Brain-assessed severity (overrides source severity when set)")
    domain_confidence: Literal["assessed", "default"] = Field("default", description="Whether source did real triage or used a fallback")

    @model_validator(mode='after')
    def _validate_vcs_context_exclusivity(self) -> 'EventEvidence':
        if self.gitlab_context and self.github_context:
            raise ValueError("EventEvidence cannot have both gitlab_context and github_context (one-of invariant)")
        if self.gitlab_context and self.github_issue_context:
            raise ValueError("EventEvidence cannot have both gitlab_context and github_issue_context (one-of invariant)")
        if self.github_context and self.github_issue_context:
            raise ValueError("EventEvidence cannot have both github_context and github_issue_context — PR and Issue are mutually exclusive")
        return self


class EventInput(BaseModel):
    """Input data that triggered an event."""
    reason: str = Field(..., description="What triggered this event")
    evidence: "str | EventEvidence" = Field(..., description="Logs, metrics, event details")
    timeDate: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="ISO 8601 timestamp",
    )

    @field_validator("evidence", mode="before")
    @classmethod
    def _coerce_evidence(cls, v: Any) -> Any:
        """Accept plain strings (legacy) and wrap into EventEvidence for backward compat."""
        if isinstance(v, str):
            return EventEvidence(display_text=v, source_type="unknown")
        return v


class MessageStatus(str, Enum):
    """Message delivery status (WhatsApp read-receipt model).

    SENT → DELIVERED → EVALUATED → PROCESSED
    - SENT: turn created in conversation
    - DELIVERED: Brain dequeued the event (grey checks)
    - EVALUATED: Brain LLM has read the turn (blue checks, mark-on-read)
    - PROCESSED: Brain completed the full response cycle for this turn
    """
    SENT = "sent"
    DELIVERED = "delivered"
    EVALUATED = "evaluated"
    PROCESSED = "processed"



WRITE_IN_OPTION_ID = "__write_in__"
ApprovalEffect = Literal["approve", "steer", "reject"]
ApprovalCategory = Literal["git_merge", "operational", "general"]

class ApprovalOption(BaseModel):
    id: str
    label: str
    description: Optional[str] = None
    effect: ApprovalEffect

class PendingApproval(BaseModel):
    approval_id: str
    summary: str
    options: list[ApprovalOption]
    requested_sha: Optional[str] = None
    category: Optional[ApprovalCategory] = None
    target_url: Optional[str] = None
    target_platform: Optional[str] = None
    target_repo: Optional[str] = None
    target_mr_id: Optional[str] = None

class ApprovalResolution(BaseModel):
    approval_id: Optional[str] = None
    outcome: Literal["option", "write_in", "superseded", "closed", "expired"] = "option"
    option_id: Optional[str] = None
    option_label: Optional[str] = None
    effect: Optional[ApprovalEffect] = None
    write_in_text: Optional[str] = None
    resolved_by: Optional[str] = None
    resolved_at: float
    approved_mr_id: Optional[str] = None
    approved_mr_sha: Optional[str] = None
    target_url: Optional[str] = None
    target_repo: Optional[str] = None
    category: Optional[ApprovalCategory] = None

class TurnAttachment(BaseModel):
    """A validated multimodal or text attachment attached to a conversation turn."""
    name: str
    mime_type: str
    kind: Literal["image", "pdf", "text"]
    size_bytes: int = 0
    data_url: Optional[str] = None
    text_content: Optional[str] = None
    # VMER-2983: cold-archive 90d binary pruning markers (data_url dropped, metadata kept)
    binary_pruned_at: Optional[str] = None
    binary_pruned: bool = False


class ConversationTurn(BaseModel):
    """A single turn in an event conversation."""
    turn: int = Field(..., description="Turn number in conversation")
    actor: str = Field(..., description="brain, architect, sysadmin, developer, qe, security_analyst, code_reviewer, explorer, aligner, headhunter, cortex, dispatcher, user")
    action: str = Field(
        ...,
        description="triage, investigate, review, execute, plan, plan_step, question, clarify, approve, confirm, close, request_approval, route, decide, verify, defer, wait, message, huddle, reply, tool_result, evidence, phase, error",
    )
    thoughts: Optional[str] = None
    result: Optional[str] = None
    plan: Optional[str] = Field(None, description="Markdown format plan")
    selectedAgents: Optional[list[str]] = None
    taskForAgent: Optional[dict[str, Any]] = None
    requestingAgent: Optional[str] = None
    executed: Optional[bool] = None
    evidence: Optional[str] = None
    waitingFor: Optional[str] = None
    pendingApproval: Optional[bool] = None
    approval_id: Optional[str] = None
    approval_options: Optional[list[ApprovalOption]] = None
    approval_resolution: Optional[ApprovalResolution] = None
    approval_binding: Optional[dict[str, Any]] = None
    selected_option_id: Optional[str] = None
    selected_option_label: Optional[str] = None
    image: Optional[str] = Field(None, description="Base64 data URI of an attached image")
    attachments: Optional[list[TurnAttachment]] = Field(None, description="Validated multimodal/text turn attachments")
    status: "MessageStatus" = Field(default=MessageStatus.SENT, description="Message delivery status")
    source: Optional[str] = Field(None, description="Origin channel: 'dashboard' | 'slack' | None (legacy)")
    user: Optional[str] = Field(None, description="Username or display name of the user")
    user_name: Optional[str] = Field(None, description="Display name for multi-user conversations (e.g., 'Albert O.')")
    user_email: Optional[str] = Field(None, description="Email of the user actor")
    approved_by: Optional[str] = Field(None, description="Authenticated user who approved")
    approved_mr_id: Optional[str] = Field(None, description="Approved MR IID or PR number")
    approved_mr_sha: Optional[str] = Field(None, description="Live HEAD SHA captured at approval time")
    timestamp: float = Field(default_factory=time.time)
    response_parts: Optional[list[dict]] = Field(None, description="Raw model response parts for multi-turn replay (thought_signature, functionCall)")
    batch_size: Optional[int] = Field(None, description="Number of parallel FCs in this batch (set on first turn only)")
    batch_index: Optional[int] = Field(None, description="Position in parallel batch (1-based, set on continuation turns)")
    jarvis_intent: Optional[Literal["stabilization_clear", "concern"]] = Field(
        None,
        description="Structured JARVIS message intent set exclusively by LiveAPIAdapter._tool_send_event_message",
    )


_PHASE_ALIASES: dict[str, str] = {
    "investigate": "dispatch",
    "execute": "dispatch",
}

_CANONICAL_PHASES = {"triage", "dispatch", "verify", "escalate", "close"}


def _resolve_phase(phase: str | None) -> str:
    """Normalize legacy phase names to canonical values.

    Applies alias mapping and allowlist guard. Unknown values default to
    'triage' (fail-secure: unknown phase strips all phase-gated tools).
    """
    raw = phase or "triage"
    resolved = _PHASE_ALIASES.get(raw, raw)
    if resolved not in _CANONICAL_PHASES:
        return "triage"
    return resolved


_CANONICAL_DOMAINS = {"clear", "complicated", "complex", "chaotic", "casual", "disorder"}


def _resolve_domain(domain: str | None) -> str:
    """Normalize domain classification to canonical values.

    Unknown values default to 'disorder' (fail-secure: triggers no domain
    gates, forces reclassification).
    """
    raw = (domain or "disorder").lower().strip()
    if raw not in _CANONICAL_DOMAINS:
        return "disorder"
    return raw


def resolve_event_domain(event: EventDocument | None) -> str:
    """Extract and canonicalize domain classification from an EventDocument.

    Unknown values default to 'disorder' (fail-secure: triggers no domain
    gates, forces reclassification).
    """
    if not event or not getattr(event, "event", None):
        return "disorder"
    evidence = getattr(event.event, "evidence", None)
    if not evidence:
        return "disorder"
    if isinstance(evidence, dict):
        raw = evidence.get("brain_domain") or evidence.get("domain")
    else:
        raw = getattr(evidence, "brain_domain", None) or getattr(evidence, "domain", None)
    return _resolve_domain(raw)


class EventDocument(BaseModel):
    """A complete event document with conversation history."""

    id: str = Field(default_factory=lambda: f"evt-{uuid.uuid4().hex[:8]}")
    source: EventSource
    status: EventStatus = EventStatus.NEW
    brain_phase: Optional[str] = Field(
        None,
        description="Brain-declared processing phase (triage, dispatch, verify, escalate, close)"
    )

    @field_validator("brain_phase", mode="before")
    @classmethod
    def _normalize_phase(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _PHASE_ALIASES.get(v, v)
    service: str = Field(..., description="Target subject identifier (service name or stage@project)")
    subject_type: Literal[
        "service", "kargo_stage", "system", "jira", "github_issue", "ci_gating",
        "gitlab_mr", "github_pr", "code_review"
    ] = Field(
        "service", description="What the service field refers to: K8s service, Kargo stage, system-level, Jira issue, GitHub Issue, CI gating check, GitLab MR, GitHub PR, or code review"
    )
    event: EventInput
    conversation: list[ConversationTurn] = Field(default_factory=list)
    # Slack correlation fields (None for non-Slack events)
    slack_thread_ts: Optional[str] = Field(None, description="Slack thread timestamp (correlation key)")
    slack_channel_id: Optional[str] = Field(None, description="DM channel or public channel ID")
    slack_user_id: Optional[str] = Field(None, description="Slack user who initiated (for DM events)")
    slack_thread_title: Optional[str] = Field(None, description="Assistant thread title (informational)")
    # Value stream timestamps (epoch seconds) -- flow observability
    queued_at: Optional[float] = Field(None, description="When create_event() pushed to darwin:queue")
    processing_started_at: Optional[float] = Field(None, description="When Brain first processed this event")
    last_dispatched_at: Optional[float] = Field(None, description="Last select_agent call (multi-agent: tracks most recent)")
    last_completed_at: Optional[float] = Field(None, description="Last agent task completion")
    closed_at: Optional[float] = Field(None, description="When close_event() persisted the closure")
    # Multi-tenant ownership
    created_by_email: Optional[str] = Field(
        None,
        description="Email of the user who created this event (stable identity for multi-tenant filtering)"
    )
    team_id: Optional[str] = Field(
        None,
        description="Optional team/tenant attribution slug for token usage telemetry"
    )
    workspace_scope: Optional[Literal["private", "team", "global"]] = Field(
        None,
        description="Tenant workspace scope: private | team | global"
    )
    workspace_id: Optional[str] = Field(
        None,
        description="Canonical workspace identifier: private:<email> | team:<slug> | global"
    )
    # Human-readable title & origin
    title: Optional[str] = Field(None, description="Concise human-readable event title")
    title_source: Optional[Literal["fallback", "llm", "user"]] = Field(None, description="Origin of event title")
    # Approval metadata
    approved_by: Optional[str] = Field(None, description="Authenticated user who approved")
    approved_mr_id: Optional[str] = Field(None, description="Approved MR IID or PR number")
    approved_mr_sha: Optional[str] = Field(None, description="Live HEAD SHA captured at approval time")
    approval_requested_sha: Optional[str] = Field(None, description="Live HEAD SHA captured when approval was requested")
    approved_category: Optional[ApprovalCategory] = Field(None, description="Approval category recorded at resolution time")
    pending_approval: Optional[PendingApproval] = None

    @field_validator("created_by_email", mode="before")
    @classmethod
    def _normalize_created_by_email(cls, v: Any) -> str | None:
        """Normalize non-string, empty, or whitespace-only values to None.

        Defense against garbage data corrupting the None-vs-string ownership
        check in auth.can_append_message / can_override_domain.
        """
        if v is None or not isinstance(v, str):
            return None
        stripped = v.strip()
        return stripped if stripped else None

    @field_validator("team_id", mode="before")
    @classmethod
    def _normalize_team_id(cls, v: Any) -> str | None:
        """Normalize and bound team_id slug to 64 chars (non-string/blank -> None)."""
        if v is None or not isinstance(v, str):
            return None
        stripped = v.strip()[:64]
        return stripped if stripped else None
    # Sticky notes (FRIDAY-to-FRIDAY via JARVIS close phase)
    sticky_notes: list[dict] = Field(default_factory=list, description="Notes from FRIDAY-to-FRIDAY via JARVIS close phase")
    unread_notes: int = Field(0, description="Count of unread sticky notes")
    token_usage: Optional[dict[str, int]] = Field(None, description="Token usage totals stamped at event close")
    red_locked_at: Optional[float] = Field(None, description="Timestamp when QE locked failing ATDD acceptance criteria")
    atdd_cycle_sec: Optional[float] = Field(None, description="ATDD cycle duration (seconds from red_locked_at to green_verified)")
    # VMER-2983: cold-archive tiering (PG upsert guard, follow-up lineage, 90d binary pruning)
    doc_version: int = Field(0, description="Monotonic write counter; guards PG archive upserts against stale writes")
    followup_from: Optional[str] = Field(None, description="Parent closed event id when this event is a follow-up")
    binary_pruned_at: Optional[str] = Field(None, description="ISO timestamp when archived binary payloads were pruned")


# =============================================================================
# TimeKeeper (Scheduled Tasks)
# =============================================================================

class ScheduledEvent(BaseModel):
    """A scheduled task persisted in Redis. Created from ScheduleCreateRequest."""
    id: str = Field(default_factory=lambda: f"sched-{uuid.uuid4().hex[:8]}")
    name: str = Field(..., min_length=1, max_length=120)
    schedule_type: Literal["one_shot", "recurring"]
    cron: Optional[str] = None
    fire_at: float = Field(0.0, description="Next trigger timestamp (ZSET score)")
    repo_url: Optional[str] = None
    mr_url: Optional[str] = None
    service: Optional[str] = None
    instructions: str = Field(..., min_length=1, max_length=2000)
    approval_mode: Literal["autonomous", "notify_and_wait"] = "autonomous"
    on_failure: Literal["notify", "close_event", "retry_once", "escalate_human"] = "notify"
    notify_emails: list[str] = Field(default_factory=list)
    domain: Literal["clear", "complicated"] = "clear"
    severity: Literal["info", "warning"] = "info"
    created_by: str = "system"
    enabled: bool = True
    last_fired: Optional[float] = None
    workspace_scope: Optional[Literal["private", "team", "global"]] = None
    team_id: Optional[str] = None
    workspace_id: Optional[str] = None
    created_by_email: Optional[str] = None


class ScheduleCreateRequest(BaseModel):
    """API input for creating a scheduled task. Validates and converts to ScheduledEvent."""
    name: str = Field(..., min_length=5, max_length=120)
    schedule_type: Literal["one_shot", "recurring"]
    cron: Optional[str] = None
    fire_at: Optional[float] = None
    repo_url: Optional[str] = None
    mr_url: Optional[str] = None
    service: Optional[str] = None
    instructions: str = Field(..., max_length=2000)
    approval_mode: Literal["autonomous", "notify_and_wait"] = "autonomous"
    on_failure: Literal["notify", "close_event", "retry_once", "escalate_human"] = "notify"
    notify_emails: list[str] = Field(default_factory=list)
    domain: Literal["clear", "complicated"] = "clear"
    severity: Literal["info", "warning"] = "info"
    workspace_scope: Optional[Literal["private", "team", "global"]] = None
    team_id: Optional[str] = None

    @field_validator("cron")
    @classmethod
    def _validate_cron(cls, v: Any, info) -> Any:
        if v is None:
            return v
        from croniter import croniter
        if not croniter.is_valid(v):
            raise ValueError(f"Invalid cron expression: {v}")
        it = croniter(v)
        gap = it.get_next(float) - time.time()
        if gap < 3600:
            next_gap = it.get_next(float) - it.get_prev(float)
            if next_gap < 3600:
                raise ValueError("Minimum cron interval is 1 hour")
        return v

    @field_validator("instructions")
    @classmethod
    def _validate_instructions(cls, v: str, info) -> str:
        has_context = info.data.get("repo_url") or info.data.get("mr_url")
        min_len = 10 if has_context else 30
        if len(v.strip()) < min_len:
            raise ValueError(
                f"Instructions must be at least {min_len} characters"
                f"{' (more detail needed without repo/MR URL)' if not has_context else ''}"
            )
        return v.strip()

    @field_validator("fire_at")
    @classmethod
    def _validate_fire_at(cls, v: Any, info) -> Any:
        if v is None:
            return v
        if v <= time.time():
            raise ValueError("fire_at must be in the future")
        max_horizon = time.time() + 30 * 86400
        if v > max_horizon:
            raise ValueError("fire_at must be within 30 days")
        return v

    @field_validator("service")
    @classmethod
    def _validate_service(cls, v: Any) -> Any:
        if v is None:
            return v
        v = v.strip().lower()
        if len(v) < 2 or len(v) > 120:
            raise ValueError("Service name must be 2-120 characters")
        return v

    def to_scheduled_event(
        self, created_by: str, *, workspace_scope: Optional[Literal["private", "team", "global"]] = None,
        team_id: Optional[str] = None, workspace_id: Optional[str] = None, created_by_email: Optional[str] = None,
    ) -> "ScheduledEvent":
        """Convert validated request to a ScheduledEvent for Redis storage."""
        fire_at = self.fire_at
        if self.schedule_type == "recurring" and self.cron:
            if not self.cron:
                raise ValueError("cron is required for recurring schedules")
            from croniter import croniter
            fire_at = croniter(self.cron, time.time()).get_next(float)
        elif self.schedule_type == "one_shot" and fire_at is None:
            raise ValueError("fire_at is required for one-shot schedules")
        return ScheduledEvent(
            name=self.name,
            schedule_type=self.schedule_type,
            cron=self.cron,
            fire_at=fire_at,
            repo_url=self.repo_url,
            mr_url=self.mr_url,
            service=self.service,
            instructions=self.instructions,
            approval_mode=self.approval_mode,
            on_failure=self.on_failure,
            notify_emails=self.notify_emails,
            domain=self.domain, severity=self.severity, created_by=created_by,
            workspace_scope=workspace_scope, team_id=team_id, workspace_id=workspace_id, created_by_email=created_by_email,
        )


class RefineRequest(BaseModel):
    """Input for LLM-assisted instruction refinement."""
    raw_intent: str = Field(..., min_length=3, max_length=500)
    repo_url: Optional[str] = None
    mr_url: Optional[str] = None
    service: Optional[str] = None


class RefineResponse(BaseModel):
    """Refined instructions with reasoning."""
    refined: str
    reasoning: str


# =============================================================================
# Nightwatcher (Shift Consolidation Agent)
# =============================================================================

class StagedEscalation(BaseModel):
    """An escalation staged for Nightwatcher consolidation instead of immediate Jira write."""
    event_id: str = Field(..., description="Source event ID (e.g., evt-09ef9c7c)")
    service: str = Field(..., description="Affected service or kargo stage")
    source: str = Field(..., description="Event source: aligner | headhunter | timekeeper")
    reason: str = Field(..., description="Original event reason")
    summary: str | None = Field(default="", max_length=200, description="Brain's report_incident summary")
    scope: str = Field("health", description="Escalation scope for clear targeting (health, kargo, sync)")
    platform: str = Field("", description="Affected platform (Konflux, Kargo, etc.)")
    priority: str = Field("Normal", description="Normal | Major | Critical")
    description: str = Field("", description="Brain's report_incident description")
    evidence_snapshot: dict = Field(default_factory=dict, description="Serialized EventEvidence at staging time")
    slack_thread_url: str = Field("", description="Slack thread URL for traceability")
    staged_at: float = Field(default_factory=time.time, description="Unix timestamp when staged")


class ShiftInvestigation(BaseModel):
    """An on-call agent investigation dispatched during a Nightwatcher sweep."""
    task: str = Field(..., description="Fixed-template investigation prompt sent to ephemeral agent")
    service: str = Field("", description="Target service investigated")
    agent_result: str = Field("", description="Agent response text")
    duration_seconds: float = Field(0.0, description="Investigation wall-clock time")
    cluster_id: str = Field("", description="Which incident cluster this investigated")


class ShiftIncident(BaseModel):
    """A consolidated incident created by the Nightwatcher."""
    platform: str = Field(..., description="Affected platform")
    summary: str = Field(..., description="Consolidated root cause summary")
    description: str = Field("", description="Full consolidated description")
    priority: str = Field("Normal", description="Normal | Major | Critical")
    status: str = Field("New", description="Incident status (e.g. New, Closed)")
    affected_events: list[str] = Field(default_factory=list, description="Event IDs consolidated into this incident")
    jira_issue_key: str = Field("", description="Jira issue key after creation")
    jira_url: str = Field("", description="Jira issue browse URL")
    extended: bool = Field(False, description="True if this extended an existing issue")
    smartsheet_row_id: str = Field("", description="Deprecated -- legacy Smartsheet row ID")
    smartsheet_url: str = Field("", description="Deprecated -- legacy Smartsheet permalink")


class ShiftReport(BaseModel):
    """Persisted result of a Nightwatcher sweep for the Shifts UI."""
    shift_date: str = Field(..., description="Date string YYYY-MM-DD")
    window: Literal["morning", "evening"] = Field(..., description="Sweep window")
    window_start: str = Field(..., description="ISO timestamp of window start")
    window_end: str = Field(..., description="ISO timestamp of window end")
    status: Literal["completed", "running", "failed", "empty", "quota_exhausted"] = Field("running")
    manifest: list[StagedEscalation] = Field(default_factory=list, description="All staged escalations input")
    incidents: list[ShiftIncident] = Field(default_factory=list, description="Consolidated incidents created")
    investigations: list[ShiftInvestigation] = Field(default_factory=list, description="On-call agent dispatches")
    summary_text: str = Field("", description="Slack shift summary text")
    metrics: dict = Field(default_factory=dict, description="escalation_count, incident_count, noise_reduction_pct, etc.")
    started_at: Optional[float] = Field(None, description="Sweep start timestamp")
    completed_at: Optional[float] = Field(None, description="Sweep completion timestamp")


# =============================================================================
# API Response Models
# =============================================================================

class HealthResponse(BaseModel):
    """Health check response."""
    status: str = "brain_online"


class FlowMetricsResponse(BaseModel):
    """Flow observability metrics -- leading indicators for system health."""
    queue_depth: int = 0
    active_events: int = 0
    busy_agents: int = 0
    idle_agents: int = 0
    active_subscriptions: int = 0
    avg_event_age_sec: float = 0.0
    deferred_events: int = 0
    waiting_approval_events: int = 0
    headhunter_pending: int = 0
    headhunter_gitlab_pending: int = 0
    headhunter_github_pending: int = 0
    headhunter_jira_pending: int = 0
    headhunter_gitlab_breaker: str = "closed"
    headhunter_github_breaker: str = "closed"
    headhunter_jira_breaker: str = "closed"
    aligner_pending: int = 0
    jenkins_pending: int = 0
    jenkins_breaker_open: bool = False
    jenkins_view_unhealthy: bool = False
    wip_used: int = 0
    wip_cap: int = 0
    wip_by_team: dict[str, int] = Field(default_factory=dict)
    wip_utilization_pct: float = 0.0
    wip_available: int = 0
    avg_reconcile_ms: float = 0.0
    token_total_60s: int = 0
    token_calls_60s: int = 0
    token_input_60s: int = 0
    token_cached_60s: int = 0
    cache_hit_rate_pct: float = 0.0
    brain_cache_hit_rate_pct: float = 0.0
    snapshot_timestamp: float | None = None
    agents_by_role: dict[str, dict[str, int]] = Field(default_factory=dict)
    staleness_guards: list[dict] = Field(default_factory=list)
    active_user_sessions: int = 0
    peak_pool_utilization_pct: float = 0.0
    gemini_tpm_used: int = 0
    gemini_tpm_limit: int = 0
    claude_tpm_used: int = 0
    claude_tpm_limit: int = 0
    enmaas_tpm_used: int = 0
    enmaas_tpm_limit: int = 0


FLOW_QUOTA_SHED_TIER1_KEY = "darwin:flow:quota_shed_tier1_total"
FLOW_QUOTA_SHED_TIER2_KEY = "darwin:flow:quota_shed_tier2_total"


class FlowSnapshot(BaseModel):
    """Point-in-time flow health snapshot. Persisted to Redis sorted set every 60s."""
    timestamp: float
    queue_depth: int = 0
    active_events: int = 0
    deferred_events: int = 0
    waiting_approval_events: int = 0
    headhunter_pending: int = 0
    headhunter_gitlab_pending: int = 0
    headhunter_github_pending: int = 0
    headhunter_gitlab_breaker: str = "closed"
    headhunter_github_breaker: str = "closed"
    aligner_pending: int = 0
    jenkins_pending: int = 0
    jenkins_breaker_open: bool = False
    jenkins_view_unhealthy: bool = False
    wip_used: int = 0
    wip_cap: int = 0
    wip_utilization_pct: float = 0.0
    wip_available: int = 0
    busy_agents: int = 0
    idle_agents: int = 0
    active_subscriptions: int = 0
    avg_event_age_sec: float = 0.0
    avg_reconcile_ms: float = 0.0
    reconcile_count_delta: int = 0
    error_count_delta: int = 0
    dispatch_total: int = 0
    dispatch_success_rate_pct: float = 100.0
    dispatch_infra_fails: int = 0
    dispatch_circuit_breaks: int = 0
    avg_spawn_latency_sec: float = 0.0
    token_input_delta: int = 0
    token_output_delta: int = 0
    token_thinking_delta: int = 0
    token_cached_delta: int = 0
    token_tool_use_delta: int = 0
    token_total_delta: int = 0
    token_calls_delta: int = 0
    token_total_cumulative: int = 0
    brain_token_input_delta: int = 0
    brain_token_cached_delta: int = 0
    tpm_used: int = 0
    tpm_limit: int = 0
    tpm_utilization_pct: float = 0.0
    quota_throttle_delta: int = 0
    tampering_strikes: int = 0
    quota_shed_tier1_total: int = 0
    quota_shed_tier2_total: int = 0
    atdd_cycle_sec: float | None = None
    active_user_sessions: int = 0
    peak_pool_utilization_pct: float = 0.0
    gemini_tpm_used: int = 0
    gemini_tpm_limit: int = 0
    claude_tpm_used: int = 0
    claude_tpm_limit: int = 0
    enmaas_tpm_used: int = 0
    enmaas_tpm_limit: int = 0
    claude_token_total_delta: int = 0
    sidecar_token_total_delta: int = 0
    wip_by_team: dict[str, int] = Field(default_factory=dict)


class PendingAnomaly(BaseModel):
    """Aligner pending queue item — an anomaly signal dwelling before event creation."""
    key: str
    target: str
    anomaly_type: str
    display_text: str
    severity: str
    domain: str
    argocd_app: str
    namespace: str
    subject_type: str = Field(description="'service' for health, 'system' for sync")
    first_seen: float


class JenkinsPendingItem(BaseModel):
    """Jenkins CI pending queue item — a failed/missing job dwelling before event creation."""
    key: str
    target: str
    version: str = ""
    view: str = ""
    job_name: str = ""
    result: str = ""
    build_number: Optional[int] = None
    url: str = ""
    first_seen: float


class ReportMeta(BaseModel):
    """Report summary for list views. Created by persist_report, stored as JSON."""
    event_id: str
    service: str
    source: str = ""
    subject_type: str = "service"
    domain: str = "complicated"
    severity: str = "info"
    reason: str
    title: Optional[str] = None
    turns: int = 0
    closed_at: str | float = ""
    indexed_at: float = 0.0
    triggered_by: str | None = None
    workspace_scope: Optional[Literal["private", "team", "global"]] = None
    team_id: Optional[str] = None
    workspace_id: Optional[str] = None
    created_by_email: Optional[str] = None


class ReportSearchResponse(BaseModel):
    """Paginated response for /reports/search."""
    items: list[ReportMeta]
    next_cursor: Optional[str] = None
    has_more: bool = False


class ChatRequest(BaseModel):
    """Chat request to Architect."""
    message: str = Field(..., description="User intent (e.g., 'Scale inventory-api to 3 replicas')")
    conversation_id: Optional[str] = Field(None, description="Conversation ID for multi-turn context")


class ChatResponse(BaseModel):
    """Chat response from Architect."""
    message: str
    plan_id: Optional[str] = None
    conversation_id: Optional[str] = Field(None, description="Conversation ID for follow-up messages")


class ApprovalCommitResult(BaseModel):
    code: Literal["ok", "not_found", "closed", "not_waiting", "stale_approval", "sha_conflict", "image_too_large"]
    request_turn: Optional[ConversationTurn] = None
    user_turn: Optional[ConversationTurn] = None
    event_doc: Optional[EventDocument] = None
