# BlackBoard/src/state/blackboard.py
# @ai-rules:
# 1. [Constraint]: Redis mutations use WATCH/MULTI/EXEC or Lua scripts for atomicity. Catch redis.WatchError specifically -- NEVER bare Exception.
# 2. [Pattern]: mark_turns_delivered/evaluated/mark_turn_status/update_turn_evidence follow the pipeline pattern from append_turn.
# 3. [Gotcha]: close_event uses WATCH/MULTI/EXEC to prevent turn loss from concurrent writers.
# 4. [Pattern]: Ops journal (darwin:journal:{service}) is a capped LIST (RPUSH + LTRIM). Brain caches reads with 60s TTL.
# 5. [Pattern]: Journal writes happen in 3 places: Brain._close_and_broadcast(), queue.py close_event_by_user(), Brain._startup_cleanup().
# 6. [Pattern]: _should_include_service() is the shared node filter for BOTH get_graph_data() and generate_mermaid(). Ticket nodes bypass this filter -- they are loaded via _get_ticket_nodes() from active events, not from the K8s topology.
# 7. [Pattern]: Slack thread mapping (darwin:slack:thread:{channel_id}:{thread_ts}) is NOT deleted on event close -- delete_slack_mapping() sets a 14-day archival-retention TTL (SLACK_MAPPING_TTL) instead, so follow-up replies in the thread can still resolve to the closed event for smart continuation routing.
# 8. [Pattern]: create_event() accepts optional created_by_email for multi-tenant event ownership. Callers (chat WS) pass user.email; automated sources default to None. User-initiated sources MUST seed their first turn(s) via create_event(initial_turns=...), never via a follow-up append_turn (evt-996e33ec). create_event persists doc + active-set + queue push in ONE transaction=True pipeline (all-or-nothing).
# 9. [Pattern]: update_event_sticky_notes() follows same WATCH/MULTI as all update_event_* methods.
# 10. [Pattern]: Lua scripts registered once at __init__ via register_script() — used for atomic compare-and-delete (escalation flag) and atomic observation rename-and-reindex.
# 11. [Pattern]: Field Notes Notebook (darwin:notebook HASH). RENAMENX for atomic drain; ResponseError for missing-source guard. Quarantine via RENAME after MAX_DIGEST_RETRIES. Retry counter is Redis INCR with TTL (survives pod restart).
# 12. [Pattern]: Aligner pending queue — darwin:aligner:pending ZSET (ZADD NX score=first_seen) + darwin:aligner:pending:meta HASH. Pipelined stage/commit/restage. remove_service() auto-cleans health pending.
# 13. [Constraint]: EVERY EventDocument write goes through `await self._write_event_in_pipe(pipe, key, event)` -- plain SET
#     (no EX, TTL -1), doc_version += 1, and (CLOSED + archivist_worker_external) a coalesced archive enqueue via
#     _coalesce_archive_script(client=pipe) inside the same MULTI (SCRIPT LOAD at execute -> SCRIPT FLUSH safe).
#     Never add a direct pipe.set() of an event doc. Raw-dict writers must bump doc_version themselves.
# 14. [Pattern]: darwin:event:{id}:obs:_names SET is written unconditionally by record_observation (30d TTL);
#     _obs_keys_for_event reads it and only SCANs for legacy events lacking it (skipping the _names key).
# 15. [Pattern]: Cold tier is opt-in (ARCHIVE_READ_ENABLED=true + repo wired, read per call). get_event is 3-state:
#     FOUND (no rehydrate), ABSENT (30s / 4096-id negative LRU), UNAVAILABLE (never cached). get_event_hot is Redis-only.
#     Report listing unions Redis + archive under a (score, event_id) frontier; ZREM-on-miss disabled when repo wired.
"""
Blackboard State Repository - Central state management for Darwin Brain.

Implements the Blackboard Pattern with two layers:
- Structure Layer: Topology graph (services and edges)
- Metadata Layer: Service health and version info

Redis Schema (Flat Keys - PoC Simple):
    darwin:services                     SET     [service names]
    darwin:edges:{service}              SET     [dependency names]
    darwin:edge:{source}:{target}       HASH    {protocol, type, env_var, created_at}
    darwin:service:{name}               HASH    {version, health_status, sync_status,
                                                  argocd_app, namespace, last_operations, last_seen}
    darwin:events                       ZSET    {timestamp: event_json}
    darwin:ip:{ip_address}              STRING  {service_name}  TTL=60s
"""
from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
import math
import os
import random
import re
import time
import uuid
from collections import OrderedDict
from collections.abc import Mapping
from datetime import datetime
from typing import TYPE_CHECKING, Any, Callable, List, Optional

from redis.exceptions import ResponseError, WatchError



from ..utils.jira_context import is_valid_jira_key
from ..utils.prompt_sanitize import sanitize_prompt_text, sanitize_untrusted_line
from ..utils.vcs_approval import HEX_SHA_RE, is_already_resolved_non_waiting
from ..utils.attachment_limits import enforce_event_attachment_budget, AttachmentValidationError
from .wip_meta import ActiveEventMeta
from .archive_models import ColdLookupResult, ColdLookupStatus, TENANT_STAMP_FIELDS
from .archive_cold_tier import ColdReadTier, cold_lookup, is_valid_event_id, prefetch_journal_stamps
from .archive_breaker import bulk_read_scope
from . import archive_keys as _ak
from .archive_lua import LUA_COALESCE_ARCHIVE

from .approval_ops import sweep_dangling_approvals
from .ports import VALID_SUPPRESSION_SCOPES
from ..models import (
    ApprovalCommitResult,
    ApprovalEffect,
    ApprovalResolution,
    PendingApproval,
    AppNode,
    ConversationMessage,
    ConversationTurn,
    ArchitectureEvent,
    EventDocument,
    EventEvidence,
    EventInput,
    EventStatus,
    EventType,
    GraphEdge,
    GraphNode,
    GraphResponse,
    HealthStatus,
    MessageStatus,
    NodeType,
    Service,
    Snapshot,
    TicketNode,
    TopologySnapshot,
    _resolve_phase,
)

if TYPE_CHECKING:
    from redis.asyncio import Redis

logger = logging.getLogger(__name__)

# Conversation TTL (24 hours)
CONVERSATION_TTL_SECONDS = 86400

# Zombie detection: seconds without an ArgoCDObserver watch update before a
# service's health collapses to "unknown". Must exceed ArgoCD's reconciliation
# interval (typically 3-5 minutes) to avoid false "gray node" flapping.
ZOMBIE_THRESHOLD = float(os.getenv("ARGOCD_ZOMBIE_THRESHOLD", "360"))
_UNSET = object()
_WATCH_MAX_RETRIES = 10

_SUPPRESSION_DEFAULT_TTL_S = 21600
_SUPPRESSION_MAX_TTL_S = 86400
_SUPPRESSION_BINDING_TTL_S = 604800
_SUPPRESSION_KEY_PREFIX = "darwin:escalation:incident"
_SUPPRESSION_BINDING_KEY_PREFIX = "darwin:escalation:incident_binding"
_SUPPRESSION_INVALID_SERVICE_RE = re.compile(
    r"[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069*?\[\]:]"
)


def _incident_suppression_ttl_s() -> int:
    """Read INCIDENT_SUPPRESSION_TTL_S dynamically; <=0 disables, invalid->21600, max 86400."""
    raw = os.getenv("INCIDENT_SUPPRESSION_TTL_S", str(_SUPPRESSION_DEFAULT_TTL_S))
    if not isinstance(raw, str) or not raw.strip():
        return _SUPPRESSION_DEFAULT_TTL_S
    try:
        ttl = int(raw.strip())
    except (ValueError, TypeError):
        return _SUPPRESSION_DEFAULT_TTL_S
    if ttl <= 0:
        return 0
    return min(ttl, _SUPPRESSION_MAX_TTL_S)


def _resolve_suppression_ttl(ttl_s: int | None) -> int:
    """Resolve and clamp suppression TTL seconds; returns 0 when disabled or invalid."""
    if ttl_s is None:
        effective_ttl = _incident_suppression_ttl_s()
    else:
        if isinstance(ttl_s, bool):
            return 0
        try:
            effective_ttl = int(ttl_s)
        except (ValueError, TypeError, OverflowError):
            return 0
    if effective_ttl <= 0:
        return 0
    return min(effective_ttl, _SUPPRESSION_MAX_TTL_S)


def _valid_suppression_target(service: str, scope: str) -> bool:
    """Validate scope allowlist and service key safety (preserving '/' and '|')."""
    if not isinstance(scope, str) or scope not in VALID_SUPPRESSION_SCOPES:
        return False
    if not isinstance(service, str) or not service or len(service) > 256:
        return False
    if service != service.strip():
        return False
    if _SUPPRESSION_INVALID_SERVICE_RE.search(service):
        return False
    return True


def _incident_suppression_key(service: str, scope: str) -> str:
    """Canonical Redis string key for TTL-bounded incident suppression."""
    return f"{_SUPPRESSION_KEY_PREFIX}:{scope}:{service}"


def _incident_suppression_binding_key(service: str, scope: str) -> str:
    """Canonical Redis string key for trusted-origin incident suppression binding."""
    return f"{_SUPPRESSION_BINDING_KEY_PREFIX}:{scope}:{service}"


def infer_node_type(service_name: str) -> NodeType:
    """
    Infer node type from service name.
    
    Used to determine the visual shape/icon for the node in the graph.
    
    Args:
        service_name: Name of the service
    
    Returns:
        NodeType enum value
    """
    name_lower = service_name.lower()
    
    # Database patterns
    if any(db in name_lower for db in ["postgres", "mysql", "mongo", "db", "database", "mariadb"]):
        return NodeType.DATABASE
    
    # Cache patterns
    if any(cache in name_lower for cache in ["redis", "memcache", "cache", "elasticache"]):
        return NodeType.CACHE
    
    # External service patterns
    if any(ext in name_lower for ext in ["stripe", "twilio", "aws", "gcp", "azure", "external", "api"]):
        return NodeType.EXTERNAL
    
    return NodeType.SERVICE


def calculate_health_from_argocd(
    argocd_health: Optional[str],
    argocd_sync: Optional[str],
    last_seen: float = 0.0,
) -> str:
    """
    Calculate health status from ArgoCD resource health + sync status.

    Sole health source for the topology graph and Mermaid diagram.

    Mapping:
        Healthy + Synced   -> healthy
        Progressing        -> healthy   (normal deploy transient, not an alert condition)
        Degraded           -> critical
        OutOfSync+Healthy  -> warning   (drifted but the running workload is fine)
        Missing/Unknown    -> unknown
        zombie (stale last_seen) -> unknown (overrides all other signals)

    Args:
        argocd_health: ArgoCD resource health.status (Healthy, Progressing, Degraded, Missing, Unknown)
        argocd_sync: ArgoCD resource sync status (Synced, OutOfSync, Unknown)
        last_seen: Unix timestamp of last ArgoCD watch update for this service

    Returns:
        'healthy', 'warning', 'critical', or 'unknown'
    """
    # Zombie check takes precedence -- ArgoCDObserver has stopped reporting this service
    if last_seen and (time.time() - last_seen) > ZOMBIE_THRESHOLD:
        return "unknown"

    if not argocd_health or argocd_health in ("Missing", "Unknown"):
        return "unknown"

    if argocd_health == "Degraded":
        return "critical"

    if argocd_health in ("Healthy", "Progressing"):
        if argocd_sync == "OutOfSync":
            return "warning"
        return "healthy"

    return "unknown"


HOURLY_TOKENS_KEY_PREFIX = "darwin:tokens:hourly:"
HOURLY_TOKENS_RETENTION_SECONDS = 604800  # 7 days
HOURLY_TOKENS_MAX_HOURS = 168
_HOURLY_CALLER_MAX_LEN = 128
_HOURLY_PROVIDER_MAX_LEN = 64
_HOURLY_TOKEN_METRICS = (
    "input_tokens",
    "output_tokens",
    "thinking_tokens",
    "cached_tokens",
    "tool_use_tokens",
    "total_tokens",
    "calls",
)
_HOURLY_TOKEN_METRICS_SET = frozenset(_HOURLY_TOKEN_METRICS)


def _sanitize_hourly_field_part(raw: object, max_len: int) -> str:
    """Replace delimiter and CRLF characters with '_' and truncate."""
    s = str(raw) if raw is not None else ""
    for ch in ("|", "\r", "\n"):
        s = s.replace(ch, "_")
    return s[:max_len]


def _is_valid_token_delta(val: Any) -> bool:
    """Reject bool (checked before int), non-int, negative, and non-positive values."""
    return isinstance(val, int) and not isinstance(val, bool) and val > 0


async def persist_hourly_token_usage_to_redis(
    redis: Any,
    rows: Mapping[tuple[str, str, str], Mapping[str, Any]],
    *,
    epoch_hour: int | None = None,
    ttl_seconds: int = HOURLY_TOKENS_RETENTION_SECONDS,
) -> int:
    """Persist one epoch_hour bucket in a single transaction=True pipeline with EXPIRE NX."""
    if redis is None or not rows:
        return 0
    bucket_hour = int(time.time() // 3600) if epoch_hour is None else int(epoch_hour)
    ops: list[tuple[str, int]] = []
    for (caller, model, provider), counts in rows.items():
        if not isinstance(counts, Mapping):
            continue
        c_part = _sanitize_hourly_field_part(caller, _HOURLY_CALLER_MAX_LEN)
        from ..agents.llm.token_attribution import normalize_model_id
        m_part = "_other" if model == "_other" else normalize_model_id(model)
        p_part = _sanitize_hourly_field_part(provider, _HOURLY_PROVIDER_MAX_LEN)
        for metric, val in counts.items():
            if metric in _HOURLY_TOKEN_METRICS_SET and _is_valid_token_delta(val):
                ops.append((f"{c_part}|{m_part}|{p_part}|{metric}", val))
    if not ops:
        return 0
    key = f"{HOURLY_TOKENS_KEY_PREFIX}{bucket_hour}"
    async with redis.pipeline(transaction=True) as pipe:
        for field, amount in ops:
            pipe.hincrby(key, field, amount)
        pipe.expire(key, ttl_seconds, nx=True)
        await pipe.execute()
    return len(ops)


class HourlyTokenRetryBuffer:
    """Bounded per-epoch_hour retry buffer (max 168 buckets, pop-on-ack, drop oldest with WARN)."""

    def __init__(self, max_buckets: int = HOURLY_TOKENS_MAX_HOURS) -> None:
        self._max_buckets = max(1, max_buckets)
        self._buckets: OrderedDict[int, dict[tuple[str, str, str], dict[str, int]]] = OrderedDict()

    def add(
        self,
        epoch_hour: int,
        rows: Mapping[tuple[str, str, str], Mapping[str, Any]],
    ) -> None:
        if not rows:
            return
        valid_rows: dict[tuple[str, str, str], dict[str, int]] = {}
        for key, counts in rows.items():
            if not isinstance(counts, Mapping):
                continue
            clean = {
                m: v for m, v in counts.items()
                if m in _HOURLY_TOKEN_METRICS_SET and _is_valid_token_delta(v)
            }
            if clean:
                valid_rows[key] = clean
        if not valid_rows:
            return
        bucket = self._buckets.get(epoch_hour)
        if bucket is None:
            while len(self._buckets) >= self._max_buckets:
                dropped_hour, _ = self._buckets.popitem(last=False)
                logger.warning(
                    "HourlyTokenRetryBuffer: cap %d reached, dropping oldest epoch_hour=%d",
                    self._max_buckets, dropped_hour,
                )
            bucket = {}
            self._buckets[epoch_hour] = bucket
        for key, clean in valid_rows.items():
            target = bucket.setdefault(key, {})
            for metric, val in clean.items():
                target[metric] = target.get(metric, 0) + val

    async def flush(self, redis: Any) -> int:
        """Flush buffered buckets oldest-first; pop immediately on per-bucket ack."""
        if redis is None or not self._buckets:
            return 0
        flushed = 0
        for epoch_hour in list(self._buckets.keys()):
            rows = self._buckets[epoch_hour]
            try:
                await persist_hourly_token_usage_to_redis(redis, rows, epoch_hour=epoch_hour)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(
                    "HourlyTokenRetryBuffer: flush failed for epoch_hour=%d (%s): %s",
                    epoch_hour, type(exc).__name__, exc,
                )
                continue
            self._buckets.pop(epoch_hour, None)
            flushed += 1
        return flushed

    def __len__(self) -> int:
        return len(self._buckets)


class BlackboardState:
    """
    Repository for Blackboard state operations.
    
    Agents interact with this class, never directly with Redis.
    """
    
    _LUA_CLEAR_ESCALATION = """
-- KEYS[1] = darwin:service:{name}
-- ARGV[1] = expected event id (exact prefix before the first '|')
-- ARGV[2..n] = hash fields to compare-and-delete (scoped field, then legacy field).
-- Returns the number of fields deleted.
local deleted = 0
local nfields = #ARGV
if nfields < 2 then
    nfields = 2
end
for i = 2, nfields do
    local field = ARGV[i] or 'escalation_flag'
    local val = redis.call('HGET', KEYS[1], field)
    if val and val ~= '' then
        local delim = string.find(val, '|')
        local prefix = delim and string.sub(val, 1, delim - 1) or val
        if prefix == ARGV[1] then
            redis.call('HDEL', KEYS[1], field)
            deleted = deleted + 1
        end
    end
end
return deleted
"""

    _LUA_TRANSITION_ESCALATION_TO_SUPPRESSION = """
-- KEYS[1] = darwin:service:{service}
-- KEYS[2] = darwin:escalation:incident:{scope}:{service}
-- KEYS[3] = darwin:escalation:incident_binding:{scope}:{service}
-- ARGV[1] = expected_event_id
-- ARGV[2] = escalation_flag:{scope}
-- ARGV[3] = escalation_flag
-- ARGV[4] = suppression value ({issue_key}|{safe_event_id}|{safe_reason})
-- ARGV[5] = suppression TTL seconds
-- ARGV[6] = issue_key
-- ARGV[7] = binding TTL seconds
-- Atomically CAS-clears matching escalation flag field(s) and, only if deleted > 0,
-- sets incident suppression and its trusted-origin binding.
local deleted = 0
for i = 2, 3 do
    local field = ARGV[i]
    local val = redis.call('HGET', KEYS[1], field)
    if val and val ~= '' then
        local delim = string.find(val, '|', 1, true)
        local prefix = delim and string.sub(val, 1, delim - 1) or val
        if prefix == ARGV[1] then
            redis.call('HDEL', KEYS[1], field)
            deleted = deleted + 1
        end
    end
end
if deleted > 0 then
    redis.call('SET', KEYS[2], ARGV[4], 'EX', tonumber(ARGV[5]))
    redis.call('SET', KEYS[3], ARGV[6], 'EX', tonumber(ARGV[7]))
end
return deleted
"""

    _LUA_RENAME_OBS = """
-- KEYS[1] = darwin:obs:{old_name}
-- KEYS[2] = darwin:obs:{new_name}
-- KEYS[3] = darwin:obs:_index
-- ARGV[1] = old_name
-- ARGV[2] = new_name
if redis.call('EXISTS', KEYS[1]) == 0 then return 0 end
if redis.call('EXISTS', KEYS[2]) == 1 then return -1 end
redis.call('RENAME', KEYS[1], KEYS[2])
redis.call('SREM', KEYS[3], ARGV[1])
redis.call('SADD', KEYS[3], ARGV[2])
return 1
"""

    _LUA_SET_MAX = """
if tonumber(redis.call('GET', KEYS[1]) or 0) < tonumber(ARGV[1]) then
    redis.call('SETEX', KEYS[1], ARGV[2], ARGV[1])
end
return 1
"""

    # Closed-event archival keyspace (canonical definitions live in src.state.archive_keys).
    ARCHIVE_QUEUE = _ak.ARCHIVE_QUEUE
    ARCHIVE_PENDING = _ak.ARCHIVE_PENDING
    ARCHIVE_INFLIGHT = _ak.ARCHIVE_INFLIGHT
    ARCHIVE_DEAD = _ak.ARCHIVE_DEAD
    ARCHIVE_ATTEMPTS = _ak.ARCHIVE_ATTEMPTS
    ARCHIVE_DEEP_RETRY = _ak.ARCHIVE_DEEP_RETRY
    ARCHIVE_REBUILD_FLAG = _ak.ARCHIVE_REBUILD_FLAG
    OBS_NAMES_SUFFIX = _ak.OBS_NAMES_SUFFIX
    OBS_NAMES_TTL_SECONDS = _ak.OBS_NAMES_TTL_SECONDS
    ARCHIVE_NEG_CACHE_MAX = _ak.ARCHIVE_NEG_CACHE_MAX
    ARCHIVE_NEG_CACHE_TTL_SECONDS = _ak.ARCHIVE_NEG_CACHE_TTL_SECONDS
    ARCH_EVENTS_KEY = _ak.ARCH_EVENTS_KEY
    ARCH_EVENTS_RETENTION_SECONDS = _ak.ARCH_EVENTS_RETENTION_SECONDS
    ARCH_EVENTS_MAX = _ak.ARCH_EVENTS_MAX

    # Safe class-level defaults for callers/tests using BlackboardState.__new__(BlackboardState).
    _archivist_worker_external: bool = False
    _event_archive_repo: Any = None
    _cold_tier: ColdReadTier | None = None

    def __init__(
        self,
        redis: Redis,
        *,
        archivist_worker_external: bool = False,
        event_archive_repo: Any = None,
        report_archive_repo: Any = None,
    ):
        self.redis = redis
        self._stamp_listeners: list[Callable[[Any], None]] = []
        self._archivist_worker_external = bool(archivist_worker_external)
        self._event_archive_repo = event_archive_repo
        self._report_archive_repo = report_archive_repo
        self._cold_tier = ColdReadTier(event_archive_repo)
        self._coalesce_archive_script = self.redis.register_script(
            LUA_COALESCE_ARCHIVE
        )
        self._clear_escalation_script = self.redis.register_script(
            self._LUA_CLEAR_ESCALATION
        )
        self._transition_escalation_script = self.redis.register_script(
            self._LUA_TRANSITION_ESCALATION_TO_SUPPRESSION
        )
        self._rename_obs_script = self.redis.register_script(
            self._LUA_RENAME_OBS
        )
        self._set_max_script = self.redis.register_script(
            self._LUA_SET_MAX
        )

    def register_stamp_listener(self, cb: Callable[[Any], None]) -> None:
        """Register a synchronous listener notified on event creation/hydration/tenant update."""
        listeners = getattr(self, "_stamp_listeners", None)
        if listeners is None: listeners = self._stamp_listeners = []
        if cb not in listeners: listeners.append(cb)

    def _notify_stamp_listeners(self, event: EventDocument) -> None:
        for cb in getattr(self, "_stamp_listeners", ()):
            try: cb(event)
            except Exception as exc: logger.warning("Stamp listener error (non-fatal): %s", exc)
    
    # =========================================================================
    # Structure Layer (Topology Graph)
    # =========================================================================
    
    async def add_service(self, name: str) -> None:
        """Add a service node to the topology."""
        if not name or not name.strip():
            logger.debug("Skipping empty/whitespace service name")
            return
        # Don't add IP addresses as services - they should only be used for edge resolution
        if self._is_ip_address(name):
            logger.debug(f"Skipping IP address from service set: {name}")
            return
        await self.redis.sadd("darwin:services", name)
        logger.debug(f"Added service: {name}")
    
    async def remove_service(self, name: str) -> int:
        """
        Remove a stale service and all its associated data from the topology.

        Cleans: service set membership, metadata hash, outbound edges,
        inbound edge references from other services, and edge metadata.

        Returns the number of Redis keys deleted.
        """
        if not name or not name.strip():
            return 0
        deleted = 0
        # Remove from service set
        deleted += await self.redis.srem("darwin:services", name)
        # Remove metadata hash
        deleted += await self.redis.delete(f"darwin:service:{name}")
        # Remove outbound edges set and their metadata
        outbound = await self.redis.smembers(f"darwin:edges:{name}")
        for target in outbound:
            await self.redis.delete(f"darwin:edge:{name}:{target}")
            deleted += 1
        deleted += await self.redis.delete(f"darwin:edges:{name}")
        # Remove inbound edge references from all other services
        all_services = await self.redis.smembers("darwin:services")
        for other in all_services:
            removed = await self.redis.srem(f"darwin:edges:{other}", name)
            if removed:
                await self.redis.delete(f"darwin:edge:{other}:{name}")
                deleted += removed + 1
        # Clean pending aligner anomaly for this service
        await self.remove_aligner_pending(f"{name}|health")
        logger.info(f"Removed stale service '{name}' ({deleted} keys cleaned)")
        return deleted

    async def add_edge(self, source: str, target: str) -> None:
        """Add a dependency edge from source to target."""
        if not source or not source.strip() or not target or not target.strip():
            logger.debug(f"Skipping edge with empty source/target: '{source}' -> '{target}'")
            return
        await self.redis.sadd(f"darwin:edges:{source}", target)
        logger.debug(f"Added edge: {source} -> {target}")
    
    async def add_edge_with_metadata(
        self,
        source: str,
        target: str,
        protocol: str = "HTTP",
        dep_type: str = "hard",
        env_var: Optional[str] = None,
    ) -> None:
        """
        Store edge with full metadata for rich graph visualization.
        
        Args:
            source: Source service name
            target: Target service name
            protocol: Wire protocol (HTTP, SQL, REDIS, gRPC, etc.)
            dep_type: Dependency type ('hard' or 'async')
            env_var: Environment variable name for this dependency
        """
        if not source or not source.strip() or not target or not target.strip():
            logger.debug(f"Skipping edge_with_metadata with empty source/target: '{source}' -> '{target}'")
            return
        # Keep backward-compat SET for listing
        await self.redis.sadd(f"darwin:edges:{source}", target)
        
        # Store rich metadata in hash
        edge_key = f"darwin:edge:{source}:{target}"
        await self.redis.hset(edge_key, mapping={
            "protocol": protocol,
            "type": dep_type,
            "env_var": env_var or "",
            "created_at": str(time.time()),
        })
        logger.debug(f"Added edge with metadata: {source} -> {target} ({protocol})")
    
    async def get_edge_metadata(self, source: str, target: str) -> dict:
        """
        Get edge metadata, with fallback for legacy edges.
        
        Returns dict with protocol, type, env_var fields.
        """
        edge_key = f"darwin:edge:{source}:{target}"
        data = await self.redis.hgetall(edge_key)
        if data:
            return data
        # Fallback: infer protocol from target service type
        return {
            "protocol": self._infer_protocol(target),
            "type": "hard",
            "env_var": "",
        }
    
    def _infer_protocol(self, service_name: str) -> str:
        """Infer protocol from service name for legacy edges."""
        name = service_name.lower()
        if any(db in name for db in ["postgres", "mysql", "mongo"]):
            return "SQL"
        if any(c in name for c in ["redis", "memcache"]):
            return "REDIS"
        return "HTTP"
    
    def _infer_protocol_from_type(self, dep_type: str) -> str:
        """
        Map Dependency.type to wire protocol.
        
        Args:
            dep_type: Dependency type from telemetry (db, http, cache, etc.)
        
        Returns:
            Protocol string (SQL, HTTP, REDIS, gRPC, etc.)
        """
        TYPE_TO_PROTOCOL = {
            "db": "SQL",
            "postgres": "SQL",
            "mysql": "SQL",
            "mongo": "MONGO",
            "cache": "REDIS",
            "redis": "REDIS",
            "http": "HTTP",
            "grpc": "gRPC",
            "queue": "AMQP",
            "kafka": "KAFKA",
        }
        return TYPE_TO_PROTOCOL.get(dep_type.lower(), "TCP")
    
    async def get_services(self) -> list[str]:
        """Get all service names (excluding IPs, empty strings, bare ports)."""
        all_services = await self.redis.smembers("darwin:services")
        # Filter out phantom entries that may exist in Redis from before ingestion guards
        return [s for s in all_services
                if s and s.strip()
                and not self._is_ip_address(s)
                and not self._is_bare_port(s)]
    
    async def get_edges(self, service: str) -> list[str]:
        """Get all dependencies for a service (excluding empty strings, bare ports)."""
        raw = await self.redis.smembers(f"darwin:edges:{service}")
        return [t for t in raw if t and t.strip() and not self._is_bare_port(t)]
    
    # =========================================================================
    # IP-to-Service Mapping (for graph deduplication)
    # =========================================================================
    
    async def register_service_ips(self, service: str, ips: list[str]) -> None:
        """
        Register IP-to-service mapping with 60s TTL.
        
        Refreshed on each telemetry push. Allows correlating IP-based
        dependency targets with named services.
        """
        for ip in ips:
            await self.redis.set(f"darwin:ip:{ip}", service, ex=60)
            logger.debug(f"Registered IP mapping: {ip} -> {service}")
    
    async def resolve_ip_to_service(self, target: str) -> str:
        """
        Resolve IP to service name if mapping exists.
        
        Args:
            target: Dependency target (could be IP or service name)
        
        Returns:
            Resolved service name, or original target if not found
        """
        if self._is_ip_address(target):
            resolved = await self.redis.get(f"darwin:ip:{target}")
            if resolved:
                logger.debug(f"Resolved IP {target} -> {resolved}")
                return resolved
        return target
    
    def _is_ip_address(self, value: str) -> bool:
        """Check if value looks like an IPv4 address."""
        import re
        return bool(re.match(r'^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$', value))
    
    def _is_bare_port(self, value: str) -> bool:
        """Check if value is a bare port number (e.g., '5432', '6379')."""
        return value.isdigit() and 0 < int(value) <= 65535
    
    def _is_external_service(self, name: str, metadata: Optional[Service]) -> bool:
        """
        Check if service is external (dependency target but never sent telemetry).
        
        External services like github.com, api.stripe.com appear only as dependency
        targets. They don't send telemetry so they have no meaningful metadata.
        We detect this by checking:
        1. Has common external TLD (.com, .io, .org, etc.)
        2. Has no meaningful telemetry data (last_seen is 0 or very old)
        """
        # Common external domain TLDs
        external_tlds = ['.com', '.io', '.org', '.net', '.dev', '.cloud', '.app']
        
        # Check if name looks like an external domain
        is_external_domain = any(tld in name.lower() for tld in external_tlds)
        if not is_external_domain:
            return False
        
        # If it has metadata with recent telemetry, it's our internal service
        # (might just have an external-looking name)
        if metadata and metadata.last_seen > 0:
            # Check if service has recent telemetry (within last hour)
            import time
            age_seconds = time.time() - metadata.last_seen
            if age_seconds < 3600:  # Has sent telemetry in last hour
                return False
        
        return True
    
    def _should_include_service(self, name: str, metadata: Optional[Service]) -> bool:
        """
        Shared filter for topology graph consumers.
        
        Returns True if the service should appear as a node in both the
        Cytoscape graph and Mermaid diagram.  Centralises the filtering
        logic so get_graph_data() and generate_mermaid() stay in sync.
        """
        if not name or not name.strip():
            return False
        if self._is_ip_address(name):
            return False
        if self._is_bare_port(name):
            return False
        if name in ("darwin-brain", "darwin-blackboard-brain"):
            return False
        if self._is_external_service(name, metadata):
            return False
        return True
    
    async def get_topology(self) -> TopologySnapshot:
        """Get complete topology snapshot."""
        services = await self.get_services()
        edges: dict[str, list[str]] = {}
        
        for service in services:
            deps = await self.get_edges(service)
            if deps:
                edges[service] = deps
        
        return TopologySnapshot(services=services, edges=edges)
    
    async def get_graph_data(self) -> GraphResponse:
        """
        Get topology as rich graph data for React Flow visualization.
        
        Combines:
        - Services with ArgoCD health/sync status and namespace metadata
        - Ticket nodes from active events
        
        Edges are always empty -- namespace (from node metadata) replaces the
        env-var dependency heuristic as the UI's grouping mechanism.
        
        Returns:
            GraphResponse with nodes, empty edges, and ticket nodes
        """
        topology = await self.get_topology()
        
        # Debug: Log all services being processed
        logger.debug(f"Building graph with {len(topology.services)} services: {sorted(topology.services)}")
        
        # Build nodes with health status
        # Filter using shared _should_include_service() predicate
        nodes: list[GraphNode] = []
        for service_name in topology.services:
            metadata = await self.get_service(service_name)
            if not self._should_include_service(service_name, metadata):
                logger.debug(f"Skipping filtered service node: {service_name}")
                continue

            last_seen = metadata.last_seen if metadata else 0
            version = metadata.version if metadata else "unknown"
            health_status = metadata.health_status if metadata else None
            sync_status = metadata.sync_status if metadata else None

            health = calculate_health_from_argocd(health_status, sync_status, last_seen)
            node_type = infer_node_type(service_name)
            
            # Log any service that resolves to "unknown" -- helps debug gray nodes
            if health == "unknown":
                age = time.time() - last_seen if last_seen else -1
                logger.warning(
                    f"Gray node detected: {service_name} health=unknown, "
                    f"last_seen={last_seen:.0f} (age={age:.0f}s), "
                    f"health_status={health_status}, sync_status={sync_status}"
                )
            
            icon = await self.redis.hget(f"darwin:service:{service_name}", "icon")

            nodes.append(GraphNode(
                id=service_name,
                type=node_type,
                label=service_name.split("/")[-1] if "/" in service_name else service_name,
                metadata={
                    "version": version,
                    "health": health,
                    "health_status": health_status,
                    "sync_status": sync_status,
                    "namespace": metadata.namespace if metadata else None,
                    "argocd_app": metadata.argocd_app if metadata else None,
                    "argocd_instance": metadata.argocd_instance if metadata else None,
                    "last_seen": last_seen,
                    "source_repo_url": metadata.source_repo_url if metadata else None,
                    "gitops_repo": metadata.gitops_repo if metadata else None,
                    "gitops_repo_url": metadata.gitops_repo_url if metadata else None,
                    "gitops_config_path": metadata.gitops_config_path if metadata else None,
                    "replicas_ready": metadata.replicas_ready if metadata else None,
                    "replicas_desired": metadata.replicas_desired if metadata else None,
                    "escalation_flag": metadata.escalation_flag if metadata else None,
                    "escalation_scope": metadata.escalation_scope if metadata else None,
                    "icon": icon,
                }
            ))
        
        # Dependency edges are no longer sourced from the env-var heuristic --
        # namespace grouping (via node metadata) replaces the graph's edge layer.
        # Always empty; the field stays on the response for backward compat.
        edges: list[GraphEdge] = []
        
        # Build ticket nodes from active general/headhunter events
        ticket_nodes = await self._get_ticket_nodes()

        # Build config-only ArgoCD app nodes (sibling pattern to ticket_nodes)
        app_nodes = await self._get_app_nodes()

        logger.debug(
            f"Graph response: {len(nodes)} nodes, {len(edges)} edges, "
            f"{len(ticket_nodes)} ticket nodes, {len(app_nodes)} app nodes. "
            f"Node IDs: {[n.id for n in nodes]}"
        )
        
        return GraphResponse(nodes=nodes, edges=edges, tickets=ticket_nodes, apps=app_nodes)
    
    async def generate_mermaid(
        self,
        ticket_filter: Optional[Callable[[TicketNode], bool]] = None,
    ) -> str:
        """
        Generate Mermaid diagram from topology with health-based colors.
        
        Applies the same filtering as get_graph_data() via
        _should_include_service() so phantom nodes (empty strings,
        bare ports, IPs, Brain, externals) never appear in Mermaid output.
        
        Returns a graph TD syntax string with:
        - Node labels showing service name, version, and ArgoCD health/sync
        - Node colors based on ArgoCD health status (green/yellow/red/gray)
        """
        topology = await self.get_topology()
        
        if not topology.services:
            return "graph TD\n    Empty[No services registered]"
        
        # ── Filter services using the shared predicate ──
        # Fetch metadata first (needed by the filter) then build
        # service_data only for included services.
        filtered_services: set[str] = set()
        service_data: dict[str, dict] = {}
        
        for service in topology.services:
            metadata = await self.get_service(service)
            if not self._should_include_service(service, metadata):
                logger.debug(f"Mermaid: skipping filtered service: {service}")
                continue
            
            filtered_services.add(service)
            version = metadata.version if metadata else "?"

            health_status = metadata.health_status if metadata else None
            sync_status = metadata.sync_status if metadata else None
            last_seen = metadata.last_seen if metadata else 0
            status = calculate_health_from_argocd(health_status, sync_status, last_seen)
            
            service_data[service] = {
                "version": version,
                "health_status": health_status or "?",
                "sync_status": sync_status or "?",
                "status": status,
            }
        
        if not filtered_services:
            return "graph TD\n    Empty[No services registered]"
        
        lines = ["graph TD"]
        
        # Track which nodes we've defined (to avoid duplicates)
        defined_nodes: set[str] = set()
        
        def get_node_def(service: str) -> str:
            """Generate node definition with version and ArgoCD health/sync."""
            svc_id = service.replace("-", "_")
            data = service_data.get(service, {"version": "?", "health_status": "?", "sync_status": "?", "status": "unknown"})
            version = data["version"]
            label = f"{service}<br/>v{version}<br/>{data.get('health_status', '?')}/{data.get('sync_status', '?')}"
            return f"{svc_id}[\"{label}\"]"
        
        # ── Add edges -- only where both source and target are included ──
        for source, targets in topology.edges.items():
            if source not in filtered_services:
                continue
            for target in targets:
                if target not in filtered_services:
                    continue
                src_def = get_node_def(source) if source not in defined_nodes else source.replace("-", "_")
                tgt_def = get_node_def(target) if target not in defined_nodes else target.replace("-", "_")
                
                lines.append(f"    {src_def} --> {tgt_def}")
                defined_nodes.add(source)
                defined_nodes.add(target)
        
        # Add isolated nodes (filtered services with no edges)
        connected = set()
        for source, targets in topology.edges.items():
            if source in filtered_services:
                connected.add(source)
                connected.update(t for t in targets if t in filtered_services)
        
        for service in filtered_services:
            if service not in connected and service not in defined_nodes:
                lines.append(f"    {get_node_def(service)}")
                defined_nodes.add(service)
        
        # Add ticket nodes from active general/headhunter events
        ticket_nodes = await self._get_ticket_nodes()
        if ticket_filter is not None:
            ticket_nodes = [t for t in ticket_nodes if ticket_filter(t)]
        ticket_ids: list[str] = []
        for ticket in ticket_nodes:
            tid = f"ticket_{ticket.event_id.replace('-', '_')}"
            ticket_ids.append(tid)
            agent = ticket.current_agent or "pending"
            label = f"{ticket.event_id}<br/>{ticket.status} | {agent}<br/>turns: {ticket.turn_count}"
            lines.append(f'    {tid}["{label}"]')

        # Add style classes for health status
        lines.append("")
        lines.append("    %% Health-based styling")
        lines.append("    classDef healthy fill:#22c55e,stroke:#166534,color:#fff")
        lines.append("    classDef warning fill:#eab308,stroke:#a16207,color:#000")
        lines.append("    classDef critical fill:#ef4444,stroke:#dc2626,color:#fff")
        lines.append("    classDef unknown fill:#64748b,stroke:#475569,color:#fff")
        lines.append("    classDef ticket fill:#f59e0b,stroke:#d97706,color:#000")
        
        # Apply classes only to filtered nodes
        for service in filtered_services:
            svc_id = service.replace("-", "_")
            data = service_data.get(service, {"status": "unknown"})
            status = data.get("status", "unknown")
            lines.append(f"    class {svc_id} {status}")

        for tid in ticket_ids:
            lines.append(f"    class {tid} ticket")
        
        return "\n".join(lines)
    
    # =========================================================================
    # Metadata Layer (Service Health)
    # =========================================================================
    
    async def update_service_discovery(
        self,
        name: str,
        version: str,
        source_repo_url: Optional[str] = None,
        gitops_repo: Optional[str] = None,
        gitops_repo_url: Optional[str] = None,
        gitops_config_path: Optional[str] = None,
        icon: Optional[str] = None,
    ) -> None:
        """Update service discovery metadata WITHOUT overwriting health/sync state.

        Called by ArgoCDObserver alongside update_service_argocd_status() to write
        the Application-level GitOps repo/path (spec.source) and version (first
        status.summary.images[] tag) without touching health_status/sync_status.
        """
        key = f"darwin:service:{name}"
        mapping: dict[str, str] = {
            "version": version,
            "last_seen": str(time.time()),
        }
        if source_repo_url:
            mapping["source_repo_url"] = source_repo_url
        if gitops_repo:
            mapping["gitops_repo"] = gitops_repo
        if gitops_repo_url:
            mapping["gitops_repo_url"] = gitops_repo_url
        if gitops_config_path:
            mapping["gitops_config_path"] = gitops_config_path
        if icon:
            mapping["icon"] = icon
        
        await self.redis.hset(key, mapping=mapping)

    async def update_service_argocd_status(
        self,
        name: str,
        health_status: str,
        sync_status: str,
        argocd_app: str,
        namespace: str,
        last_operations: Optional[list] = None,
        argocd_instance: Optional[str] = None,
    ) -> None:
        """Update service health/sync state from ArgoCDObserver. Also refreshes last_seen.

        last_operations is JSON-serialized -- Redis HASH values are strings only.
        """
        key = f"darwin:service:{name}"
        mapping: dict[str, str] = {
            "health_status": health_status,
            "sync_status": sync_status,
            "argocd_app": argocd_app,
            "namespace": namespace,
            "last_seen": str(time.time()),
        }
        if argocd_instance is not None:
            mapping["argocd_instance"] = argocd_instance
        if last_operations is not None:
            mapping["last_operations"] = json.dumps(last_operations)
        await self.redis.hset(key, mapping=mapping)
    
    async def get_service(self, name: str) -> Optional[Service]:
        """Get service metadata.

        Synthesizes escalation_flag from scoped fields (priority: health → kargo → sync).
        First non-None wins — deterministic, backward-compatible.
        """
        key = f"darwin:service:{name}"
        data = await self.redis.hgetall(key)
        
        if not data:
            return None
        
        deps = await self.get_edges(name)

        try:
            last_operations = json.loads(data.get("last_operations", "[]"))
        except (json.JSONDecodeError, TypeError):
            last_operations = []

        # Synthesize escalation_flag from per-scope fields (health → kargo → sync)
        escalation_flag = None
        escalation_scope = None
        for scope in ("health", "kargo", "sync"):
            val = data.get(f"escalation_flag:{scope}")
            if val:
                escalation_flag = val
                escalation_scope = scope
                break
        # Backward compat: fall back to legacy unscoped field
        if not escalation_flag:
            legacy = data.get("escalation_flag")
            if legacy:
                escalation_flag = legacy
                escalation_scope = "health"

        return Service(
            name=name,
            version=data.get("version", "unknown"),
            metrics={
                "cpu": float(data.get("cpu", 0)),
                "memory": float(data.get("memory", 0)),
                "error_rate": float(data.get("error_rate", 0)),
            },
            dependencies=deps,
            last_seen=float(data.get("last_seen", 0)),
            source_repo_url=data.get("source_repo_url"),
            gitops_repo=data.get("gitops_repo"),
            gitops_repo_url=data.get("gitops_repo_url"),
            gitops_config_path=data.get("gitops_config_path"),
            replicas_ready=int(data["replicas_ready"]) if data.get("replicas_ready") else None,
            replicas_desired=int(data["replicas_desired"]) if data.get("replicas_desired") else None,
            escalation_flag=escalation_flag,
            escalation_scope=escalation_scope,
            namespace=data.get("namespace"),
            health_status=data.get("health_status"),
            sync_status=data.get("sync_status"),
            argocd_app=data.get("argocd_app"),
            argocd_instance=data.get("argocd_instance"),
            last_operations=last_operations,
        )
    
    async def get_all_services(self) -> dict[str, Service]:
        """Get metadata for all services."""
        names = await self.get_services()
        services: dict[str, Service] = {}
        
        for name in names:
            service = await self.get_service(name)
            if service:
                services[name] = service
        
        return services

    # =========================================================================
    # Escalation Flag (Service-level suppression)
    # =========================================================================

    async def get_escalation_flag(self, service: str, scope: str = "health") -> Optional[str]:
        """Targeted HGET for scoped escalation flag — cheaper than full get_service().

        Falls back to legacy unscoped `escalation_flag` field for ANY scope during rolling deploy.
        Once all pods are upgraded, legacy field is never written — fallback becomes a no-op.
        """
        key = f"darwin:service:{service}"
        field = f"escalation_flag:{scope}"
        val = await self.redis.hget(key, field)
        if val:
            return val
        # Backward compat: legacy data uses unscoped `escalation_flag` for ALL scopes.
        # During rolling deploy, old pods still write the unscoped field regardless of subject_type.
        # Conservative: suppress across all scopes until legacy data is cleared by recovery/NW.
        return await self.redis.hget(key, "escalation_flag")

    async def set_escalation_flag(
        self, service: str, event_id: str, reason: str, scope: str = "health",
    ) -> None:
        """Set escalation suppression flag on a scoped HASH field."""
        safe_reason = reason.replace('\n', ' ').replace('\r', '').replace('|', '-')[:100]
        value = f"{event_id}|{safe_reason}"
        field = f"escalation_flag:{scope}"
        await self.redis.hset(f"darwin:service:{service}", field, value)
        logger.info(f"Escalation flag SET for {service} scope={scope}: {event_id}")

    async def clear_escalation_flag(
        self,
        service: str,
        scope: str = "health",
        expected_event_id: str | None = None,
        clear_suppression: bool = True,
    ) -> int:
        """Clear scoped escalation flag. Atomic compare-and-delete when expected_event_id given.

        Also clears the legacy unscoped `escalation_flag` field to prevent permanently sticky
        flags from pre-migration data surviving indefinitely. When expected_event_id is given
        the legacy field is compare-and-deleted in the same Lua call, so a legacy flag that
        belongs to a different event is left untouched.

        Returns the number of hash fields deleted (scoped + legacy); 0 means nothing matched
        (flag absent, or it now references a different event).
        """
        key = f"darwin:service:{service}"
        field = f"escalation_flag:{scope}"
        if expected_event_id:
            result = await self._clear_escalation_script(
                keys=[key], args=[expected_event_id, field, "escalation_flag"],
            )
        else:
            # Unconditional clear (recovery paths): scoped field plus legacy unscoped field
            # (rolling deploy compat: prevents sticky pre-migration flags).
            result = await self.redis.hdel(key, field, "escalation_flag")
            if expected_event_id is None and clear_suppression:
                try:
                    await self.clear_incident_suppression(service, scope)
                except Exception as exc:
                    logger.warning(
                        "Incident suppression CLEAR failed for %s scope=%s (non-fatal): %s",
                        service, scope, type(exc).__name__,
                    )
        logger.info(
            f"Escalation flag CLEAR for {service} scope={scope}: "
            f"expected={expected_event_id}, result={result}"
        )
        return int(result)

    # =========================================================================
    # Incident Suppression (TTL-bounded post-Jira-creation suppression)
    # =========================================================================

    async def set_incident_suppression(
        self,
        service: str,
        scope: str,
        issue_key: str,
        event_id: str = "",
        reason: str = "",
        ttl_s: int | None = None,
        record_binding: bool = False,
    ) -> bool:
        """Set TTL-bounded incident suppression key for an open Jira incident.

        Validates scope/service, Jira key syntax (len <= 64), and TTL bounds.
        Returns True when stored, False when disabled (ttl <= 0) or rejected.
        When record_binding=True, also writes the trusted-origin binding key.
        """
        if not _valid_suppression_target(service, scope):
            logger.warning("Incident suppression SET rejected: invalid target scope=%r", scope)
            return False
        if not isinstance(issue_key, str) or len(issue_key) > 64 or not is_valid_jira_key(issue_key):
            logger.warning("Incident suppression SET rejected: invalid issue key")
            return False
        effective_ttl = _resolve_suppression_ttl(ttl_s)
        if effective_ttl <= 0:
            return False
        safe_event_id = sanitize_prompt_text(event_id, max_len=128).replace("|", "")
        safe_reason = sanitize_untrusted_line(reason, max_len=100, redact=True).replace("|", "-")
        key = _incident_suppression_key(service, scope)
        value = f"{issue_key}|{safe_event_id}|{safe_reason}"
        await self.redis.set(key, value, ex=effective_ttl)
        if record_binding:
            binding_key = _incident_suppression_binding_key(service, scope)
            binding_ttl = max(effective_ttl, _SUPPRESSION_BINDING_TTL_S)
            await self.redis.set(binding_key, issue_key, ex=binding_ttl)
        logger.info(
            "Incident suppression SET for %s scope=%s issue=%s event=%s ttl=%ds binding=%s",
            service, scope, issue_key, safe_event_id, effective_ttl, record_binding,
        )
        return True

    async def transition_escalation_to_suppression(
        self,
        service: str,
        scope: str,
        expected_event_id: str,
        issue_key: str,
        reason: str = "",
        ttl_s: int | None = None,
    ) -> tuple[int, bool]:
        """Atomically CAS-clear escalation flag and write suppression + trusted-origin binding.

        Falls back to CAS-clearing the escalation flag only when target/issue_key is invalid
        or TTL is disabled (<=0). Returns (cleared_field_count, suppression_stored).
        """
        if not isinstance(expected_event_id, str) or not expected_event_id:
            logger.warning(
                "Incident suppression TRANSITION rejected: invalid event_id scope=%r", scope,
            )
            return 0, False
        if (
            not _valid_suppression_target(service, scope)
            or not isinstance(issue_key, str)
            or len(issue_key) > 64
            or not is_valid_jira_key(issue_key)
        ):
            logger.warning(
                "Incident suppression TRANSITION rejected: invalid target or issue key scope=%r",
                scope,
            )
            cleared = await self.clear_escalation_flag(
                service, scope=scope, expected_event_id=expected_event_id,
            )
            return cleared, False
        effective_ttl = _resolve_suppression_ttl(ttl_s)
        if effective_ttl <= 0:
            logger.debug(
                "Incident suppression TRANSITION disabled (ttl<=0) for %s scope=%s",
                service, scope,
            )
            cleared = await self.clear_escalation_flag(
                service, scope=scope, expected_event_id=expected_event_id,
            )
            return cleared, False
        safe_event_id = sanitize_prompt_text(expected_event_id, max_len=128).replace("|", "")
        safe_reason = sanitize_untrusted_line(reason, max_len=100, redact=True).replace("|", "-")
        supp_value = f"{issue_key}|{safe_event_id}|{safe_reason}"
        binding_ttl = max(effective_ttl, _SUPPRESSION_BINDING_TTL_S)
        deleted = int(await self._transition_escalation_script(
            keys=[
                f"darwin:service:{service}",
                _incident_suppression_key(service, scope),
                _incident_suppression_binding_key(service, scope),
            ],
            args=[
                expected_event_id,
                f"escalation_flag:{scope}",
                "escalation_flag",
                supp_value,
                str(effective_ttl),
                issue_key,
                str(binding_ttl),
            ],
        ))
        if deleted > 0:
            logger.info(
                "Incident suppression TRANSITION for %s scope=%s issue=%s event=%s ttl=%ds deleted=%d",
                service, scope, issue_key, safe_event_id, effective_ttl, deleted,
            )
            return deleted, True
        logger.debug(
            "Incident suppression TRANSITION skipped for %s scope=%s event=%s: "
            "flag already cleared or replaced",
            service, scope, safe_event_id,
        )
        return 0, False

    async def has_incident_binding(self, service: str, scope: str, issue_key: str) -> bool:
        """Return True iff the trusted-origin binding for (service, scope) equals issue_key."""
        if not _valid_suppression_target(service, scope):
            return False
        if not isinstance(issue_key, str) or len(issue_key) > 64 or not is_valid_jira_key(issue_key):
            return False
        key = _incident_suppression_binding_key(service, scope)
        raw = await self.redis.get(key)
        if isinstance(raw, bytes):
            text = raw.decode("utf-8", errors="replace")
        elif isinstance(raw, str):
            text = raw
        else:
            return False
        return text == issue_key

    async def get_incident_suppression(self, service: str, scope: str = "health") -> str | None:
        """Return active incident suppression value string or None (decoding bytes)."""
        if not _valid_suppression_target(service, scope):
            return None
        key = _incident_suppression_key(service, scope)
        raw = await self.redis.get(key)
        if isinstance(raw, bytes):
            text = raw.decode("utf-8", errors="replace")
        elif isinstance(raw, str):
            text = raw
        else:
            return None
        return text if text else None

    async def clear_incident_suppression(self, service: str, scope: str = "health") -> int:
        """Delete incident suppression key (and best-effort its origin binding); returns 0 or 1."""
        if not _valid_suppression_target(service, scope):
            return 0
        key = _incident_suppression_key(service, scope)
        deleted = int(await self.redis.delete(key))
        binding_key = _incident_suppression_binding_key(service, scope)
        try:
            await self.redis.delete(binding_key)
        except Exception as exc:
            logger.warning(
                "Incident suppression binding CLEAR failed for %s scope=%s (non-fatal): %s",
                service, scope, type(exc).__name__,
            )
        return deleted

    # =========================================================================
    # Config-Only ArgoCD Apps (sibling node list)
    # =========================================================================

    async def get_config_only_apps(self) -> list[dict]:
        """Read all config-only ArgoCD app entries from Redis SET + pipeline HGETALL."""
        app_keys = await self.redis.smembers("darwin:argocd_apps")
        if not app_keys:
            return []
        pipe = self.redis.pipeline(transaction=False)
        for app_key in app_keys:
            pipe.hgetall(f"darwin:argocd_app:{app_key}")
        results = await pipe.execute()
        apps = []
        for app_key, data in zip(app_keys, results):
            if data:
                data["argocd_app"] = app_key
                apps.append(data)
        return apps

    async def cleanup_stale_services(self) -> int:
        """Remove orphan entries from darwin:services and darwin:argocd_apps.

        Targets entries without `argocd_app` field AND stale `last_seen` beyond ZOMBIE_THRESHOLD.
        Called during ArgoCD observer _initial_sync().
        """
        removed = 0
        now = time.time()

        # Clean stale services
        service_names = await self.redis.smembers("darwin:services")
        for name in service_names:
            data = await self.redis.hgetall(f"darwin:service:{name}")
            if not data:
                await self.remove_service(name)
                removed += 1
                continue
            has_argocd = bool(data.get("argocd_app"))
            last_seen = float(data.get("last_seen", 0))
            if not has_argocd and (now - last_seen) > ZOMBIE_THRESHOLD:
                logger.info(f"Removing orphan service: {name} (no argocd_app, stale {now - last_seen:.0f}s)")
                await self.remove_service(name)
                removed += 1

        # Clean stale config-only apps
        app_keys = await self.redis.smembers("darwin:argocd_apps")
        for app_key in app_keys:
            data = await self.redis.hgetall(f"darwin:argocd_app:{app_key}")
            if not data:
                await self.redis.srem("darwin:argocd_apps", app_key)
                removed += 1
                continue
            if data.get("argocd_instance"):
                continue
            last_seen = float(data.get("last_seen", 0))
            if (now - last_seen) > ZOMBIE_THRESHOLD:
                logger.info(f"Removing stale config-only app: {app_key} (stale {now - last_seen:.0f}s)")
                await self.redis.srem("darwin:argocd_apps", app_key)
                await self.redis.delete(f"darwin:argocd_app:{app_key}")
                removed += 1

        if removed:
            logger.info(f"cleanup_stale_services: removed {removed} orphan entries")
        return removed

    @staticmethod
    def _as_redis_str(val: Any) -> str:
        return val.decode("utf-8", errors="replace") if isinstance(val, bytes) else ("" if val is None else str(val))

    @classmethod
    def _decode_redis_hash(cls, raw: Any) -> dict[str, str]:
        if not isinstance(raw, dict):
            return {}
        return {cls._as_redis_str(k): cls._as_redis_str(v) for k, v in raw.items()}

    async def purge_argocd_instance_state(
        self,
        instance_slug: str,
        *,
        clear_suppressions: bool = False,
    ) -> dict[str, int]:
        """Purge Redis state owned by one ArgoCD instance using exact '{slug}/' prefix and scan_iter."""
        if not instance_slug or "/" in instance_slug:
            return {"services": 0, "apps": 0, "sync_hashes": 0, "pending": 0, "suppressions": 0}
        prefix = f"{instance_slug}/"
        counts = {"services": 0, "apps": 0, "sync_hashes": 0, "pending": 0, "suppressions": 0}

        svc_members = [
            s for s in (self._as_redis_str(m) for m in (await self.redis.smembers("darwin:services") or set()))
            if s.startswith(prefix)
        ]
        app_members = [
            a for a in (self._as_redis_str(m) for m in (await self.redis.smembers("darwin:argocd_apps") or set()))
            if a.startswith(prefix)
        ]
        svc_keys = [self._as_redis_str(k) async for k in self.redis.scan_iter(match=f"darwin:service:{prefix}*")]
        app_keys = [self._as_redis_str(k) async for k in self.redis.scan_iter(match=f"darwin:argocd_app:{prefix}*")]
        sync_keys = [self._as_redis_str(k) async for k in self.redis.scan_iter(match=f"darwin:argocd_app_sync:{prefix}*")]

        supp_keys: list[str] = []
        if clear_suppressions:
            for base in (
                f"{_SUPPRESSION_KEY_PREFIX}:health:{prefix}*",
                f"{_SUPPRESSION_KEY_PREFIX}:sync:{prefix}*",
                f"{_SUPPRESSION_BINDING_KEY_PREFIX}:health:{prefix}*",
                f"{_SUPPRESSION_BINDING_KEY_PREFIX}:sync:{prefix}*",
            ):
                async for k in self.redis.scan_iter(match=base):
                    supp_keys.append(self._as_redis_str(k))

        pending_zmembers: list[str] = []
        async for item in self.redis.zscan_iter(self.ALIGNER_PENDING):
            m = self._as_redis_str(item[0])
            if m.startswith(prefix) and (m.endswith("|health") or m.endswith("|sync")):
                pending_zmembers.append(m)
        pending_hfields: list[str] = []
        async for item in self.redis.hscan_iter(self.ALIGNER_PENDING_META):
            f = self._as_redis_str(item[0])
            if f.startswith(prefix) and (f.endswith("|health") or f.endswith("|sync")):
                pending_hfields.append(f)

        pipe = self.redis.pipeline(transaction=False)
        for s in svc_members:
            pipe.srem("darwin:services", s)
        for k in svc_keys:
            pipe.delete(k)
        for a in app_members:
            pipe.srem("darwin:argocd_apps", a)
        for k in app_keys:
            pipe.delete(k)
        for k in sync_keys:
            pipe.delete(k)
        for m in pending_zmembers:
            pipe.zrem(self.ALIGNER_PENDING, m)
        for f in pending_hfields:
            pipe.hdel(self.ALIGNER_PENDING_META, f)
        for k in supp_keys:
            pipe.delete(k)

        counts["services"] = max(len(svc_members), len(svc_keys))
        counts["apps"] = max(len(app_members), len(app_keys))
        counts["sync_hashes"] = len(sync_keys)
        counts["pending"] = len(set(pending_zmembers) | set(pending_hfields))
        counts["suppressions"] = len(supp_keys)

        if any(counts.values()):
            await pipe.execute()
        return counts

    async def migrate_legacy_argocd_keys(
        self,
        primary_slug: str,
        registered_slugs: set[str] | None = None,
    ) -> dict[str, int]:
        """One-shot idempotent migration from pre-PR-1 unprefixed ArgoCD Redis keys to '{slug}/...'."""
        sentinel_key = "darwin:argocd:legacy_migrated_v1"
        lock_key = "darwin:argocd:legacy_migrated_v1:lock"
        if self._as_redis_str(await self.redis.get(sentinel_key)) == "1":
            return {"skipped": 1, "migrated_suppressions": 0, "removed_services": 0, "removed_apps": 0}
        if not await self.redis.set(lock_key, "1", nx=True, ex=60):
            return {"locked": 1, "migrated_suppressions": 0, "removed_services": 0, "removed_apps": 0}

        try:
            allowed_slugs = set(registered_slugs) if registered_slugs is not None else {primary_slug}
            non_primary_slugs = allowed_slugs - {primary_slug}

            raw_svcs = await self.redis.smembers("darwin:services") or set()
            svc_names = [self._as_redis_str(m) for m in raw_svcs]
            svc_data_map: dict[str, dict[str, str]] = {}
            if svc_names:
                rpipe = self.redis.pipeline(transaction=False)
                for s in svc_names:
                    rpipe.hgetall(f"darwin:service:{s}")
                results = await rpipe.execute()
                for s, raw_hash in zip(svc_names, results):
                    svc_data_map[s] = self._decode_redis_hash(raw_hash)

            # Discriminate legacy vs post-PR-1 darwin:services SOLELY by argocd_instance
            legacy_services: list[tuple[str, dict[str, str], bool]] = []
            for s, data in svc_data_map.items():
                if data.get("argocd_instance"):
                    continue
                app_val = data.get("argocd_app", "")
                if not app_val:
                    continue
                app_prefix = app_val.split("/", 1)[0] if "/" in app_val else ""
                belongs_primary = (
                    app_val.startswith(f"{primary_slug}/")
                    or app_prefix not in non_primary_slugs
                )
                legacy_services.append((s, data, belongs_primary))

            legacy_supp_reads: dict[str, tuple[Any, int, Any, int]] = {}
            primary_legacy = [item for item in legacy_services if item[2]]
            if primary_legacy:
                spipe = self.redis.pipeline(transaction=False)
                for s, _data, _bp in primary_legacy:
                    skey = _incident_suppression_key(s, "health")
                    bkey = _incident_suppression_binding_key(s, "health")
                    spipe.get(skey)
                    spipe.pttl(skey)
                    spipe.get(bkey)
                    spipe.pttl(bkey)
                sres = await spipe.execute()
                for idx, (s, _data, _bp) in enumerate(primary_legacy):
                    base = idx * 4
                    legacy_supp_reads[s] = (
                        sres[base],
                        int(sres[base + 1]),
                        sres[base + 2],
                        int(sres[base + 3]),
                    )

            # Scan config-only apps & sync hashes; retain registered_slugs allowlist guard
            app_members = [
                self._as_redis_str(m)
                for m in (await self.redis.smembers("darwin:argocd_apps") or set())
            ]
            app_hash_keys = [
                self._as_redis_str(k)[len("darwin:argocd_app:"):]
                async for k in self.redis.scan_iter(match="darwin:argocd_app:*")
            ]
            sync_hash_keys = [
                self._as_redis_str(k)[len("darwin:argocd_app_sync:"):]
                async for k in self.redis.scan_iter(match="darwin:argocd_app_sync:*")
            ]
            all_app_keys = sorted(set(app_members) | set(app_hash_keys))
            app_hashes: dict[str, dict[str, str]] = {}
            if all_app_keys:
                apipe = self.redis.pipeline(transaction=False)
                for ak in all_app_keys:
                    apipe.hgetall(f"darwin:argocd_app:{ak}")
                ares = await apipe.execute()
                for ak, raw_h in zip(all_app_keys, ares):
                    app_hashes[ak] = self._decode_redis_hash(raw_h)

            sync_hashes: dict[str, dict[str, str]] = {}
            if sync_hash_keys:
                ykpipe = self.redis.pipeline(transaction=False)
                for ak in sync_hash_keys:
                    ykpipe.hgetall(f"darwin:argocd_app_sync:{ak}")
                ykres = await ykpipe.execute()
                for ak, raw_h in zip(sync_hash_keys, ykres):
                    sync_hashes[ak] = self._decode_redis_hash(raw_h)

            wpipe = self.redis.pipeline(transaction=True)
            migrated_suppressions = 0
            removed_services = 0
            removed_apps = 0
            queued_ops = 0

            for s, data, belongs_primary in legacy_services:
                skey = _incident_suppression_key(s, "health")
                bkey = _incident_suppression_binding_key(s, "health")
                if belongs_primary:
                    target = f"{primary_slug}/{s}"
                    target_data = svc_data_map.get(target)
                    target_degraded = target_data is not None and target_data.get("health_status", "") != "Healthy"
                    if target_degraded:
                        legacy_flag = data.get("escalation_flag:health") or data.get("escalation_flag")
                        if legacy_flag:
                            wpipe.hsetnx(f"darwin:service:{target}", "escalation_flag:health", legacy_flag)
                            queued_ops += 1
                            migrated_suppressions += 1
                        supp_val, supp_pttl, bind_val, bind_pttl = legacy_supp_reads.get(s, (None, -2, None, -2))
                        if supp_val is not None:
                            t_skey = _incident_suppression_key(target, "health")
                            if supp_pttl > 0:
                                wpipe.set(t_skey, supp_val, nx=True, px=supp_pttl)
                                queued_ops += 1
                                migrated_suppressions += 1
                            elif supp_pttl == -1:
                                wpipe.set(t_skey, supp_val, nx=True)
                                queued_ops += 1
                                migrated_suppressions += 1
                        if bind_val is not None:
                            t_bkey = _incident_suppression_binding_key(target, "health")
                            if bind_pttl > 0:
                                wpipe.set(t_bkey, bind_val, nx=True, px=bind_pttl)
                                queued_ops += 1
                            elif bind_pttl == -1:
                                wpipe.set(t_bkey, bind_val, nx=True)
                                queued_ops += 1
                wpipe.delete(skey, bkey)
                wpipe.srem("darwin:services", s)
                wpipe.delete(f"darwin:service:{s}")
                wpipe.zrem(self.ALIGNER_PENDING, f"{s}|health")
                wpipe.hdel(self.ALIGNER_PENDING_META, f"{s}|health")
                queued_ops += 5
                removed_services += 1

            for ak in all_app_keys:
                if app_hashes.get(ak, {}).get("argocd_instance"):
                    continue
                prefix = ak.split("/", 1)[0] if "/" in ak else ""
                if prefix == primary_slug or prefix in allowed_slugs:
                    continue
                wpipe.srem("darwin:argocd_apps", ak)
                wpipe.delete(f"darwin:argocd_app:{ak}")
                wpipe.delete(f"darwin:argocd_app_sync:{ak}")
                wpipe.zrem(self.ALIGNER_PENDING, f"{ak}|sync")
                wpipe.hdel(self.ALIGNER_PENDING_META, f"{ak}|sync")
                queued_ops += 5
                removed_apps += 1

            for ak in sync_hash_keys:
                if sync_hashes.get(ak, {}).get("argocd_instance"):
                    continue
                prefix = ak.split("/", 1)[0] if "/" in ak else ""
                if prefix == primary_slug or prefix in allowed_slugs:
                    continue
                wpipe.delete(f"darwin:argocd_app_sync:{ak}")
                wpipe.zrem(self.ALIGNER_PENDING, f"{ak}|sync")
                wpipe.hdel(self.ALIGNER_PENDING_META, f"{ak}|sync")
                queued_ops += 3

            if queued_ops > 0:
                await wpipe.execute()

            await self.redis.set(sentinel_key, "1")
            return {
                "skipped": 0,
                "migrated_suppressions": migrated_suppressions,
                "removed_services": removed_services,
                "removed_apps": removed_apps,
            }
        finally:
            await self.redis.delete(lock_key)

    # =========================================================================
    # Architecture Events (for correlation)
    # =========================================================================
    
    async def record_event(
        self,
        event_type: EventType,
        details: dict,
        narrative: Optional[str] = None,
    ) -> None:
        """Record an architecture event with optional narrative."""
        event = ArchitectureEvent(
            type=event_type,
            details=details,
            narrative=narrative,
        )
        
        # Store as JSON in sorted set (score = timestamp)
        await self.redis.zadd(
            "darwin:events",
            {json.dumps(event.model_dump()): event.timestamp}
        )
        # Bound the architecture-event ZSET: 30d age window + 10k member cap.
        try:
            await self.redis.zremrangebyscore(
                self.ARCH_EVENTS_KEY, "-inf", time.time() - self.ARCH_EVENTS_RETENTION_SECONDS,
            )
            await self.redis.zremrangebyrank(self.ARCH_EVENTS_KEY, 0, -(self.ARCH_EVENTS_MAX + 1))
        except Exception as exc:  # retention trim is best-effort; the write already landed
            logger.debug("darwin:events trim skipped: %s", exc)
        logger.debug(f"Recorded event: {event_type.value}")
    
    async def get_events_in_range(
        self,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        limit: int = 200,
    ) -> List[ArchitectureEvent]:
        """Get most recent events within time range (newest first)."""
        start = start_time if start_time else 0
        end = end_time if end_time else time.time()
        
        results = await self.redis.zrevrangebyscore(
            "darwin:events", end, start, start=0, num=limit,
        )
        
        events = []
        for event_json in results:
            try:
                data = json.loads(event_json)
                events.append(ArchitectureEvent(**data))
            except Exception as e:
                logger.debug(f"Skipping malformed architecture event: {e}")
        
        return events

    # =========================================================================
    # Task Queue Layer (Blackboard-Centric Communication)
    # =========================================================================
    
    # Task queue Redis keys
    TASK_KEY_ARCHITECT = "darwin:tasks:architect"
    TASK_KEY_SYSADMIN = "darwin:tasks:sysadmin"
    
    async def enqueue_architect_task(self, task: dict) -> str:
        """
        DEPRECATED: Use create_event() instead.
        
        Enqueue task for Architect to process.
        
        Used by Aligner to trigger Architect analysis via Blackboard.
        
        Returns task_id.
        """
        task_id = f"task-{uuid.uuid4().hex[:8]}"
        task["id"] = task_id
        task["created_at"] = time.time()
        await self.redis.lpush(self.TASK_KEY_ARCHITECT, json.dumps(task))
        logger.debug(f"Enqueued architect task: {task_id}")
        return task_id
    
    async def dequeue_architect_task(self) -> Optional[dict]:
        """
        DEPRECATED: Use dequeue_event() instead.
        
        Dequeue next task for Architect (blocking pop with timeout).
        
        Returns task dict or None if queue is empty after timeout.
        """
        result = await self.redis.brpop(self.TASK_KEY_ARCHITECT, timeout=5)
        if result:
            _, task_json = result
            task = json.loads(task_json)
            logger.debug(f"Dequeued architect task: {task.get('id')}")
            return task
        return None
    
    async def get_events_for_service(
        self,
        service: str,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        limit: int = 200,
    ) -> List[ArchitectureEvent]:
        """Get events filtered by service name in details."""
        all_events = await self.get_events_in_range(start_time, end_time, limit=limit * 5)
        return [
            e for e in all_events 
            if e.details.get("service") == service
        ][:limit]
    
    # =========================================================================
    # Snapshot (Context for Architect)
    # =========================================================================
    
    async def get_snapshot(self) -> Snapshot:
        """
        Get complete Blackboard snapshot for Architect context.
        
        Combines topology and service metadata for AI reasoning.
        """
        topology = await self.get_topology()
        services = await self.get_all_services()
        
        return Snapshot(
            topology=topology,
            services=services,
        )
    
    # =========================================================================
    # Conversation History Layer
    # =========================================================================
    
    async def create_conversation(self) -> str:
        """
        Create a new conversation and return its ID.
        
        Conversations use Redis HASH with 24-hour TTL.
        """
        conversation_id = str(uuid.uuid4())
        key = f"darwin:conversation:{conversation_id}"
        
        # Initialize with creation timestamp
        await self.redis.hset(key, "created", str(time.time()))
        await self.redis.expire(key, CONVERSATION_TTL_SECONDS)
        
        logger.debug(f"Created conversation: {conversation_id}")
        return conversation_id
    
    async def get_conversation(self, conversation_id: str) -> List[ConversationMessage]:
        """
        Get all messages in a conversation.
        
        Messages are stored as numbered fields (msg:0, msg:1, etc.)
        """
        key = f"darwin:conversation:{conversation_id}"
        data = await self.redis.hgetall(key)
        
        messages = []
        # Extract numbered message fields and sort by index
        msg_keys = sorted(
            [k for k in data.keys() if k.startswith("msg:")],
            key=lambda k: int(k.split(":")[1])
        )
        
        for msg_key in msg_keys:
            msg_data = json.loads(data[msg_key])
            messages.append(ConversationMessage(**msg_data))
        
        return messages
    
    async def append_to_conversation(
        self,
        conversation_id: str,
        message: ConversationMessage,
    ) -> None:
        """
        Append a message to a conversation.
        
        Messages are stored with incrementing indices (msg:0, msg:1, etc.)
        """
        key = f"darwin:conversation:{conversation_id}"
        
        # Get current message count
        data = await self.redis.hgetall(key)
        msg_count = len([k for k in data.keys() if k.startswith("msg:")])
        
        # Add new message
        await self.redis.hset(
            key,
            f"msg:{msg_count}",
            json.dumps(message.model_dump())
        )
        
        # Refresh TTL on each message
        await self.redis.expire(key, CONVERSATION_TTL_SECONDS)
        
        logger.debug(
            f"Appended {message.role} message to conversation {conversation_id}"
        )

    # =========================================================================
    # Event Queue Layer (Conversation Queue System)
    # =========================================================================
    #
    # Redis Schema:
    #     darwin:queue                        LIST    [event IDs awaiting Brain triage]
    #     darwin:event:{id}                   STRING  {JSON EventDocument}
    #     darwin:event:active                 SET     [event IDs currently processing]
    #     darwin:event:closed                 ZSET    {close_timestamp: event_id}
    #     darwin:agent:notify:{agent_name}    LIST    [event IDs for agent attention]
    
    EVENT_QUEUE = "darwin:queue"
    EVENT_PREFIX = "darwin:event:"
    EVENT_ACTIVE = "darwin:event:active"
    EVENT_WAITING_APPROVAL = "darwin:event:waiting_approval"
    EVENT_CLOSED = "darwin:event:closed"
    # AGENT_NOTIFY_PREFIX removed -- WebSocket replaces Redis agent notifications

    # Ops journal -- per-service temporal memory for pattern recognition
    JOURNAL_PREFIX = "darwin:journal:"
    JOURNAL_MAX_ENTRIES = 100

    # Slack thread_ts <-> event_id reverse index
    SLACK_THREAD_PREFIX = "darwin:slack:thread:"

    async def create_event(
        self,
        source: str,
        service: str,
        reason: str,
        evidence: "str | EventEvidence",
        subject_type: str = "service",
        created_by_email: Optional[str] = None,
        slack_channel_id: Optional[str] = None,
        slack_thread_ts: Optional[str] = None,
        slack_user_id: Optional[str] = None,
        initial_turns: Optional[list[ConversationTurn]] = None,
        title: Optional[str] = None,
        title_source: Optional[str] = None,
        workspace_scope: Optional[str] = None,
        team_id: Optional[str] = None,
        workspace_id: Optional[str] = None,
        followup_from: Optional[str] = None,
    ) -> str:
        """Create a new event and add to the queue for Brain triage.

        Evidence contract: callers MUST pass a structured EventEvidence object.
        Plain strings are accepted only for backward compat (_coerce_evidence).

        Source patterns:
          aligner    -- source_type="aligner", LLM domain/severity, EventMetrics
          chat/slack -- source_type="chat"/"slack", domain="complicated", severity="info"
          headhunter -- source_type="headhunter", domain="complicated", severity="info"
        """
        from datetime import datetime, timezone
        event = EventDocument(
            source=source,
            service=service,
            subject_type=subject_type,
            brain_phase="triage",
            event=EventInput(
                reason=reason,
                evidence=evidence,
                timeDate=datetime.now(timezone.utc).isoformat(),
            ),
            queued_at=time.time(),
            created_by_email=created_by_email,
            team_id=team_id,
            workspace_scope=workspace_scope,
            workspace_id=workspace_id,
            title=title,
            title_source=title_source,
            slack_channel_id=slack_channel_id,
            slack_thread_ts=slack_thread_ts,
            slack_user_id=slack_user_id,
            followup_from=followup_from,
            conversation=list(initial_turns or []),
        )
        # Seeded turns are numbered 1..N and persisted WITH the document, so a queue pop
        # can never observe a blank user-initiated event (evt-996e33ec: LPUSH-before-
        # append_turn gave Run 1 turn_snapshot=0).
        for i, t in enumerate(event.conversation, start=1):
            t.turn = i
        # SET + SADD + LPUSH in one MULTI/EXEC: all-or-nothing, and the queue entry only
        # becomes visible together with the (seeded) document. A failure can no longer leave
        # an active-set member with no queue entry, or a queued id with no document.
        async with self.redis.pipeline(transaction=True) as pipe:
            await self._write_event_in_pipe(pipe, f"{self.EVENT_PREFIX}{event.id}", event)
            pipe.delete(f"{self.EVENT_PREFIX}{event.id}:anchor")
            pipe.sadd(self.EVENT_ACTIVE, event.id)
            pipe.lpush(self.EVENT_QUEUE, event.id)
            await pipe.execute()
        self._notify_stamp_listeners(event)
        logger.info(
            f"Created event: {event.id} ({source}) for {service} "
            f"({len(event.conversation)} seeded turn(s))"
        )
        return event.id

    @property
    def archive_worker_external(self) -> bool:
        """True when darwin-archivist owns archival/report writes (strict bool check)."""
        return getattr(self, "_archivist_worker_external", False) is True

    async def enqueue_archive(self, event_id: str, *, client: Any = None) -> None:
        """Coalesce event_id onto archive pending/queue (no-op if uninitialized)."""
        script = getattr(self, "_coalesce_archive_script", None)
        if script is None:
            return
        kw: dict[str, Any] = {"client": client} if client is not None else {}
        await script(keys=[self.ARCHIVE_PENDING, self.ARCHIVE_QUEUE],
                     args=[time.time(), event_id], **kw)

    async def request_deep_memory_rebuild(self) -> None:
        """Set ARCHIVE_REBUILD_FLAG idempotently, preserving any active rebuild cursor."""
        await self.redis.set(self.ARCHIVE_REBUILD_FLAG, str(time.time()))

    async def list_closed_summaries(
        self, *, limit: int = 50, before_score: float | None = None,
        before_id: str | None = None, service: str | None = None,
        query: str | None = None, tenant: Any = None,
    ) -> list[dict]:
        """List closed event summaries from the cold tier inside bulk_read_scope."""
        tier = getattr(self, "_cold_tier", None)
        if tier is None:
            return []
        return await tier.list_closed_summaries(
            limit=limit, before_score=before_score, before_id=before_id,
            service=service, query=query, tenant=tenant,
        )

    async def _write_event_in_pipe(self, pipe: Any, key: str, event: EventDocument) -> None:
        """Sole EventDocument writer: plain SET (no EX -> TTL -1), monotonic doc_version,
        and -- when CLOSED and the external archivist owns archival -- a coalesced
        archive enqueue buffered in the SAME pipeline/MULTI (register_script with
        client=pipe preloads via SCRIPT LOAD at execute(), so SCRIPT FLUSH is safe).
        """
        event.doc_version = int(event.doc_version or 0) + 1
        pipe.set(key, json.dumps(event.model_dump()))
        if self.archive_worker_external and event.status == EventStatus.CLOSED:
            await self.enqueue_archive(event.id, client=pipe)

    @staticmethod
    def _archive_read_enabled() -> bool:
        return ColdReadTier.read_enabled()

    def cold_events_enabled(self) -> bool:
        """True when cold event archive reads are configured and enabled."""
        tier = getattr(self, "_cold_tier", None)
        return tier.cold_events_enabled() if tier is not None else False

    async def get_event_hot(self, event_id: str) -> Optional[EventDocument]:
        """Redis-only (hot/warm) event read. Never touches the cold archive."""
        data = await self.redis.get(f"{self.EVENT_PREFIX}{event_id}")
        if not data:
            return None
        event = EventDocument(**json.loads(data))
        self._notify_stamp_listeners(event)
        return event

    async def get_event_lookup(self, event_id: str) -> ColdLookupResult:
        """Tri-state read (FOUND/ABSENT/UNAVAILABLE): Redis first, then opt-in cold archive."""
        return await cold_lookup(self, event_id)

    async def get_event(self, event_id: str) -> Optional[EventDocument]:
        """Event by ID or None. Collapses UNAVAILABLE -> None: follow-up creators use
        get_event_lookup (archive_cold_tier.lookup_event) and refuse on UNAVAILABLE."""
        result = await self.get_event_lookup(event_id)
        return result.event if result.status == ColdLookupStatus.FOUND else None

    async def get_tenant_stamps(self, event_ids: list[str]) -> dict[str, dict]:
        """Batch tenant stamps {id: {workspace_scope, team_id, ...}}; Redis MGET then cold.

        Ids unresolved in both tiers (or during an archive outage) are omitted -- callers
        must treat a missing id as unauthorised (fail closed).
        """
        ids = [i for i in dict.fromkeys(event_ids or []) if i]
        if not ids:
            return {}
        stamps: dict[str, dict] = {}
        raws = await self.redis.mget([f"{self.EVENT_PREFIX}{i}" for i in ids])
        for eid, raw in zip(ids, raws):
            if not raw:
                continue
            try:
                doc = json.loads(raw)
            except (TypeError, ValueError):
                continue
            stamps[eid] = {f: doc.get(f) for f in TENANT_STAMP_FIELDS}
        missing = [i for i in ids if i not in stamps and is_valid_event_id(i)]
        tier = getattr(self, "_cold_tier", None)
        if missing and tier is not None:
            cold = await tier.get_tenant_stamps(missing)
            for eid, st in (cold or {}).items():
                if eid in missing and isinstance(st, dict):
                    stamps[eid] = {f: st.get(f) for f in TENANT_STAMP_FIELDS}
        return stamps

    async def update_event_tenant(self, event_id: str, *, workspace_scope: str, team_id: Optional[str], workspace_id: str) -> Optional[EventDocument]:
        """Atomically update tenant ownership fields on an EventDocument (WATCH/MULTI)."""
        key, retries = f"{self.EVENT_PREFIX}{event_id}", max(10, _WATCH_MAX_RETRIES)
        async with self.redis.pipeline(transaction=True) as pipe:
            for attempt in range(retries):
                try:
                    await pipe.watch(key)
                    if not (data := await pipe.get(key)): await pipe.unwatch(); return None
                    event = EventDocument(**json.loads(data))
                    event.workspace_scope, event.team_id, event.workspace_id = workspace_scope, team_id, workspace_id
                    pipe.multi(); await self._write_event_in_pipe(pipe, key, event); await pipe.execute()
                    self._notify_stamp_listeners(event); return event
                except WatchError:
                    if attempt < retries - 1: await asyncio.sleep(0.005)
        logger.warning("update_event_tenant exhausted %d WatchError retries for %s", retries, event_id)
        return None

    async def append_turn(
        self,
        event_id: str,
        turn: ConversationTurn,
        *,
        max_retries: int = _WATCH_MAX_RETRIES,
    ) -> int:
        """Append a conversation turn to an event document.

        Assigns ``turn.turn`` atomically inside WATCH/MULTI from the
        current conversation length.  Returns the assigned turn number,
        or 0 if the event no longer exists (fail-closed).
        """
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            retries = 0
            while retries < max_retries:
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        logger.warning(f"Event {event_id} not found for append_turn")
                        await pipe.unwatch()
                        return 0
                    event = EventDocument(**json.loads(data))
                    has_atts = bool(isinstance(getattr(turn, "attachments", None), (list, tuple)) and turn.attachments)
                    has_img = isinstance(getattr(turn, "image", None), str) and bool(turn.image)
                    if has_atts or has_img:
                        enforce_event_attachment_budget(event.conversation, getattr(turn, "attachments", []) or [], legacy_image=turn.image if has_img else None)
                    turn.turn = len(event.conversation) + 1
                    event.conversation.append(turn)
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    if event.slack_channel_id and event.slack_thread_ts:
                        slack_key = f"{self.SLACK_THREAD_PREFIX}{event.slack_channel_id}:{event.slack_thread_ts}"
                        pipe.expire(slack_key, self.SLACK_MAPPING_TTL)
                    await pipe.execute()
                    logger.debug(f"Appended turn {turn.turn} ({turn.actor}.{turn.action}) to event {event_id}")
                    return turn.turn
                except WatchError:
                    retries += 1
                    if retries < max_retries:
                        await asyncio.sleep(random.uniform(0.002, 0.015))
                    continue
            raise RuntimeError("WATCH_MAX_RETRIES exceeded in append_turn")

    async def append_turns(
        self,
        event_id: str,
        turns: list[ConversationTurn],
        *,
        max_retries: int = _WATCH_MAX_RETRIES
    ) -> list[int]:
        """Append multiple conversation turns to an event document atomically."""
        if not turns:
            return []
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            retries = 0
            while retries < max_retries:
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        logger.warning(f"Event {event_id} not found for append_turns")
                        await pipe.unwatch()
                        return []
                    event = EventDocument(**json.loads(data))
                    has_atts = any(bool(isinstance(getattr(t, "attachments", None), (list, tuple)) and t.attachments) for t in turns)
                    has_img = any(isinstance(getattr(t, "image", None), str) and bool(t.image) for t in turns)
                    if has_atts or has_img:
                        sim_conv = list(event.conversation)
                        for t in turns:
                            if getattr(t, "attachments", None) or getattr(t, "image", None):
                                enforce_event_attachment_budget(sim_conv, getattr(t, "attachments", []) or [], legacy_image=t.image if isinstance(getattr(t, "image", None), str) else None)
                            sim_conv.append(t)
                    start_turn = len(event.conversation) + 1
                    assigned = []
                    for i, t in enumerate(turns):
                        t.turn = start_turn + i
                        assigned.append(t.turn)
                        event.conversation.append(t)
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    if event.slack_channel_id and event.slack_thread_ts:
                        slack_key = f"{self.SLACK_THREAD_PREFIX}{event.slack_channel_id}:{event.slack_thread_ts}"
                        pipe.expire(slack_key, self.SLACK_MAPPING_TTL)
                    await pipe.execute()
                    logger.debug(f"Appended {len(turns)} turns ({assigned[0]}..{assigned[-1]}) to event {event_id}")
                    return assigned
                except WatchError:
                    retries += 1
                    if retries < max_retries:
                        await asyncio.sleep(random.uniform(0.002, 0.015))
                    continue
            logger.error(f"Failed to append_turns to {event_id} after {max_retries} retries")
            raise RuntimeError("WATCH_MAX_RETRIES exceeded in append_turns")

    async def mark_turns_delivered(
        self,
        event_id: str,
        up_to_turn: int,
    ) -> int:
        """Mark all SENT turns as DELIVERED up to index (exclusive).

        Uses WATCH/MULTI/EXEC for safe concurrent mutation.
        Returns count of turns updated.
        """
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            while True:
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        return 0
                    event = EventDocument(**json.loads(data))
                    changed = 0
                    for t in event.conversation[:up_to_turn]:
                        if t.status == MessageStatus.SENT:
                            t.status = MessageStatus.DELIVERED
                            changed += 1
                    if changed == 0:
                        return 0
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    await pipe.execute()
                    logger.debug(f"Marked {changed} turns DELIVERED for event {event_id}")
                    return changed
                except WatchError:
                    continue

    async def mark_turns_evaluated(
        self,
        event_id: str,
        up_to_turn: Optional[int] = None,
    ) -> int:
        """Mark SENT/DELIVERED turns as EVALUATED.

        If up_to_turn is given, only marks turns up to that index (exclusive).
        If None, marks all turns. This prevents marking turns that arrive
        during process_event as EVALUATED before the Brain reads them.

        Uses WATCH/MULTI/EXEC for safe concurrent mutation.
        Returns count of turns updated.
        """
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            while True:
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        return 0
                    event = EventDocument(**json.loads(data))
                    scope = event.conversation[:up_to_turn] if up_to_turn is not None else event.conversation
                    changed = 0
                    for t in scope:
                        if t.status in (MessageStatus.SENT, MessageStatus.DELIVERED):
                            t.status = MessageStatus.EVALUATED
                            changed += 1
                    if changed == 0:
                        return 0
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    await pipe.execute()
                    logger.debug(f"Marked {changed} turns EVALUATED for event {event_id}")
                    return changed
                except WatchError:
                    continue

    _STATUS_RANK: dict = {
        "sent": 0, "delivered": 1, "evaluated": 2, "processed": 3,
    }

    async def mark_turns_status(
        self,
        event_id: str,
        up_to_turn: Optional[int] = None,
        status: Optional["MessageStatus"] = None,
    ) -> int:
        """Mark turns up to index with arbitrary status (batch version).

        Only upgrades — never downgrades. Uses _STATUS_RANK ordering.
        """
        if status is None:
            return 0
        target_rank = self._STATUS_RANK.get(status.value, 99)
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            while True:
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        return 0
                    event = EventDocument(**json.loads(data))
                    scope = event.conversation[:up_to_turn] if up_to_turn is not None else event.conversation
                    changed = 0
                    for t in scope:
                        current_rank = self._STATUS_RANK.get(
                            t.status.value if hasattr(t.status, "value") else t.status, -1
                        )
                        if current_rank < target_rank:
                            t.status = status
                            changed += 1
                    if changed == 0:
                        return 0
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    await pipe.execute()
                    logger.debug(f"Marked {changed} turns {status.value.upper()} for event {event_id}")
                    return changed
                except WatchError:
                    continue

    async def mark_turn_status(
        self,
        event_id: str,
        turn_number: int,
        status: "MessageStatus",
    ) -> bool:
        """Update a single turn's status by turn number.

        Used for agent-side tracking of brain.route turns.
        Returns True if updated, False if turn not found.
        """
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            while True:
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        return False
                    event = EventDocument(**json.loads(data))
                    found = False
                    for t in event.conversation:
                        if t.turn == turn_number:
                            t.status = status
                            found = True
                            break
                    if not found:
                        return False
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    await pipe.execute()
                    logger.debug(f"Marked turn {turn_number} as {status.value} for event {event_id}")
                    return True
                except WatchError:
                    continue

    async def update_turn_evidence(
        self,
        event_id: str,
        turn_num: int,
        evidence: str,
    ) -> bool:
        """Update a single turn's evidence by turn number (WATCH/MULTI/EXEC).

        Used by Aligner last-write-wins: update pending confirm evidence in-place.
        Returns True if updated, False if turn not found.
        """
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            while True:
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        return False
                    event = EventDocument(**json.loads(data))
                    found = False
                    for t in event.conversation:
                        if t.turn == turn_num:
                            t.evidence = evidence
                            found = True
                            break
                    if not found:
                        return False
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    await pipe.execute()
                    logger.debug(f"Updated turn {turn_num} evidence for event {event_id}")
                    return True
                except WatchError:
                    continue

    async def transition_event_status(
        self,
        event_id: str,
        from_status: str,
        to_status: "EventStatus",
    ) -> bool:
        """Atomically transition an event's status using WATCH/MULTI/EXEC.

        Returns True if the transition succeeded, False if the current status
        didn't match from_status (no-op).
        """
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            while True:
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        logger.warning(f"Event {event_id} not found for status transition")
                        return False
                    event = EventDocument(**json.loads(data))
                    if event.status.value != from_status:
                        logger.debug(f"Event {event_id} status is '{event.status.value}', expected '{from_status}' -- skipping transition")
                        return False
                    event.status = to_status
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    await pipe.execute()
                    break
                except WatchError:
                    continue
        logger.info(f"Event {event_id} status: {from_status} -> {to_status.value}")
        return True

    async def defer_event_status(
        self, event_id: str, defer_until: float, delay: int,
    ) -> bool:
        """Atomically set event status to DEFERRED and store defer_until timestamp.

        Uses WATCH/MULTI/EXEC for optimistic locking (same pattern as
        transition_event_status). Also sets the defer_until key with TTL.
        Returns True if the event was found and updated.

        while True (no retry cap): caller appends a "defer" turn BEFORE calling
        this method, so failure would leave conversation/state divergent.
        WatchError means concurrent modification — self-resolves on next iteration.
        """
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            while True:
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        return False
                    event = EventDocument(**json.loads(data))
                    event.status = EventStatus.DEFERRED
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    pipe.set(
                        f"{key}:defer_until",
                        str(defer_until),
                        ex=delay + 60,
                    )
                    if event.slack_channel_id and event.slack_thread_ts:
                        slack_key = f"{self.SLACK_THREAD_PREFIX}{event.slack_channel_id}:{event.slack_thread_ts}"
                        pipe.expire(slack_key, self.SLACK_MAPPING_TTL)
                    await pipe.execute()
                    return True
                except WatchError:
                    continue

    # NOTE: notify_agent and dequeue_agent_notification REMOVED.
    # Agent communication now uses WebSocket (Brain -> Agent direct).
    # Redis agent notification queues (darwin:agent:notify:*) are no longer used.

    async def dequeue_event(self) -> Optional[str]:
        """Dequeue next event_id from the Brain queue (blocking pop with timeout)."""
        result = await self.redis.brpop(self.EVENT_QUEUE, timeout=5)
        if result:
            _, event_id = result
            logger.debug(f"Dequeued event: {event_id}")
            return event_id
        return None

    async def get_active_events(self) -> list[str]:
        """Get all active event IDs."""
        members = await self.redis.smembers(self.EVENT_ACTIVE)
        return [eid.decode("utf-8", errors="replace") if isinstance(eid, bytes) else str(eid) for eid in members]

    async def get_active_events_with_status(self) -> dict[str, str]:
        """Get all active event IDs with their current status.

        Returns dict[event_id, status_string]. Uses pipeline for efficiency.
        Covers all IDs in the EVENT_ACTIVE set (new, active, deferred).
        """
        members = list(await self.redis.smembers(self.EVENT_ACTIVE))
        if not members:
            return {}
        pipe = self.redis.pipeline(transaction=False)
        for eid in members:
            pipe.get(f"{self.EVENT_PREFIX}{eid}")
        results = await pipe.execute()
        status_map: dict[str, str] = {}
        for eid, raw in zip(members, results):
            if not raw:
                continue
            try:
                data = json.loads(raw)
                status_map[eid] = data.get("status", "active")
            except (json.JSONDecodeError, TypeError):
                continue
        return status_map

    async def get_active_events_metadata(self) -> dict[str, ActiveEventMeta]:
        """Get active event metadata projections in a single 2-RTT Redis pipeline.

        Computes is_waiting_user from the final conversation turn's waitingFor/action
        so Brain, observers, and FlowCollector share consistent automated-WIP views.
        """
        raw_members = list(await self.redis.smembers(self.EVENT_ACTIVE))
        if not raw_members:
            return {}
        members = [
            eid.decode("utf-8", errors="replace") if isinstance(eid, bytes) else str(eid)
            for eid in raw_members
        ]
        pipe = self.redis.pipeline(transaction=False)
        for eid in members:
            pipe.get(f"{self.EVENT_PREFIX}{eid}")
        results = await pipe.execute()
        meta_map: dict[str, ActiveEventMeta] = {}
        for eid, raw in zip(members, results):
            if not raw:
                continue
            try:
                data = json.loads(raw)
                if not isinstance(data, dict):
                    continue
            except (UnicodeDecodeError, json.JSONDecodeError, TypeError):
                continue
            conv = data.get("conversation")
            conv = conv if isinstance(conv, list) else []
            last_turn = conv[-1] if conv and isinstance(conv[-1], dict) else None
            is_waiting_user = bool(
                last_turn is not None
                and last_turn.get("waitingFor") == "user"
                and last_turn.get("action") in ("wait", "response")
            )
            raw_status = data.get("status")
            status = raw_status if isinstance(raw_status, str) and raw_status else "active"
            raw_source = data.get("source")
            source = raw_source if isinstance(raw_source, str) else ""
            raw_q = data.get("queued_at")
            queued_at = (
                raw_q
                if isinstance(raw_q, (int, float)) and not isinstance(raw_q, bool) and math.isfinite(raw_q)
                else None
            )
            raw_a = data.get("atdd_cycle_sec")
            atdd_cycle_sec = (
                raw_a
                if isinstance(raw_a, (int, float)) and not isinstance(raw_a, bool) and math.isfinite(raw_a)
                else None
            )
            raw_t = data.get("team_id")
            team_id = (raw_t.strip()[:64] or None) if isinstance(raw_t, str) else None
            meta_map[eid] = ActiveEventMeta(
                status=status,
                source=source,
                is_waiting_user=is_waiting_user,
                queued_at=queued_at,
                atdd_cycle_sec=atdd_cycle_sec,
                team_id=team_id,
            )
        return meta_map

    async def find_active_event_by_source(self, source: str) -> str | None:
        """Find an active event by source. Returns event_id or None."""
        for eid in await self.redis.smembers(self.EVENT_ACTIVE):
            eid_str = eid.decode("utf-8", errors="replace") if isinstance(eid, bytes) else str(eid)
            data = await self.redis.get(f"{self.EVENT_PREFIX}{eid_str}")
            if not data:
                await self.redis.srem(self.EVENT_ACTIVE, eid)
                logger.debug("Pruned stale event %s from %s (missing=%s)", eid_str, self.EVENT_ACTIVE, not data)
                continue
            try:
                event = json.loads(data)
                if not isinstance(event, dict):
                    continue
            except (json.JSONDecodeError, TypeError):
                continue
            if str(event.get("status", "")).lower() in ("closed", "resolved"):
                await self.redis.srem(self.EVENT_ACTIVE, eid)
                logger.debug("Pruned stale event %s from %s (missing=%s)", eid_str, self.EVENT_ACTIVE, not data)
                continue
            if event.get("source") == source:
                return eid_str
        return None

    async def get_flow_metrics(self) -> dict:
        """Flow observability: queue depth + active + waiting_approval. All O(1) Redis ops."""
        async with self.redis.pipeline(transaction=False) as pipe:
            pipe.llen(self.EVENT_QUEUE)
            pipe.scard(self.EVENT_ACTIVE)
            pipe.scard(self.EVENT_WAITING_APPROVAL)
            queue_depth, active_count, waiting_approval = await pipe.execute()
        return {
            "queue_depth": queue_depth,
            "active_events": active_count,
            "waiting_approval_events": waiting_approval,
        }

    # =========================================================================
    # Flow History (time-series snapshots for /flow/history)
    # =========================================================================
    FLOW_HISTORY_KEY = "darwin:flow:history"
    FLOW_RETENTION_SECONDS = 604800  # 7 days
    FLOW_DOWNSAMPLE_THRESHOLD = 86400  # 24h — aggregate beyond this

    async def persist_flow_snapshot(self, snapshot: "FlowSnapshot") -> None:
        """Persist a flow snapshot to the time-series sorted set (pipelined)."""
        from ..models import FlowSnapshot  # noqa: F811
        member = json.dumps(snapshot.model_dump(), sort_keys=True, separators=(",", ":"))
        cutoff = snapshot.timestamp - self.FLOW_RETENTION_SECONDS
        async with self.redis.pipeline(transaction=False) as pipe:
            pipe.zadd(self.FLOW_HISTORY_KEY, {member: snapshot.timestamp})
            pipe.zremrangebyscore(self.FLOW_HISTORY_KEY, "-inf", cutoff)
            await pipe.execute()

    _FLOW_MAX_RAW_ENTRIES = 1500

    async def get_flow_history(
        self, range_seconds: int = 3600, downsample: bool = True
    ) -> "list[FlowSnapshot]":
        """Retrieve flow history with optional downsampling for large ranges."""
        from ..models import FlowSnapshot
        now = time.time()
        start = now - min(max(0, range_seconds), self.FLOW_RETENTION_SECONDS)
        results = await self.redis.zrangebyscore(
            self.FLOW_HISTORY_KEY, start, now,
            start=0, num=self._FLOW_MAX_RAW_ENTRIES,
        )
        snapshots: list[FlowSnapshot] = []
        for r in results:
            try:
                snapshots.append(FlowSnapshot(**json.loads(r)))
            except Exception as exc:
                logger.warning("FlowHistory: skipping corrupt entry: %s", exc)
        if downsample and range_seconds > self.FLOW_DOWNSAMPLE_THRESHOLD and len(snapshots) > 300:
            return self._downsample_snapshots(snapshots, bucket_seconds=300)
        return snapshots

    async def get_latest_flow_snapshot(self) -> "FlowSnapshot | None":
        """Read the most recent snapshot (O(1) for /flow enrichment)."""
        from ..models import FlowSnapshot
        results = await self.redis.zrevrangebyscore(
            self.FLOW_HISTORY_KEY, "+inf", "-inf", start=0, num=1
        )
        if results:
            try:
                return FlowSnapshot(**json.loads(results[0]))
            except Exception:
                return None
        return None

    async def persist_hourly_token_usage(
        self,
        rows: Mapping[tuple[str, str, str], Mapping[str, Any]],
        *,
        epoch_hour: int | None = None,
    ) -> int:
        """Persist hourly per-(caller, model, provider) token deltas to Redis."""
        return await persist_hourly_token_usage_to_redis(
            self.redis, rows, epoch_hour=epoch_hour
        )

    async def get_hourly_token_usage(
        self, hours: int = HOURLY_TOKENS_MAX_HOURS
    ) -> dict[tuple[str, str, str], dict[str, int]]:
        """Read up to 168 hourly token rollup buckets in one pipelined round-trip."""
        clamped = max(1, min(HOURLY_TOKENS_MAX_HOURS, int(hours)))
        now_hour = int(time.time() // 3600)
        async with self.redis.pipeline(transaction=False) as pipe:
            for offset in range(clamped):
                pipe.hgetall(f"{HOURLY_TOKENS_KEY_PREFIX}{now_hour - offset}")
            results = await pipe.execute()
        totals: dict[tuple[str, str, str], dict[str, int]] = {}
        for raw_hash in results or ():
            if not isinstance(raw_hash, Mapping):
                continue
            for raw_field, raw_val in raw_hash.items():
                field = (
                    raw_field.decode("utf-8", errors="ignore")
                    if isinstance(raw_field, bytes)
                    else str(raw_field)
                )
                if "|" not in field:
                    continue
                triple, metric = field.rsplit("|", 1)
                if metric not in _HOURLY_TOKEN_METRICS_SET:
                    continue
                parts = triple.split("|")
                if len(parts) != 3:
                    continue
                if isinstance(raw_val, (bool, float)):
                    continue
                val_s = raw_val.decode("utf-8") if isinstance(raw_val, bytes) else raw_val
                try:
                    amount = int(val_s)
                except (TypeError, ValueError):
                    continue
                if amount < 0:
                    continue
                row_key = (parts[0], parts[1], parts[2])
                bucket = totals.get(row_key)
                if bucket is None:
                    bucket = {m: 0 for m in _HOURLY_TOKEN_METRICS}
                    totals[row_key] = bucket
                bucket[metric] += amount
        return totals

    def _downsample_snapshots(
        self, snapshots: "list[FlowSnapshot]", bucket_seconds: int = 300
    ) -> "list[FlowSnapshot]":
        """Aggregate snapshots into time buckets (5-min averages)."""
        if not snapshots:
            return []
        from ..models import FlowSnapshot
        buckets: dict[int, list] = {}
        for s in snapshots:
            bucket_key = int(s.timestamp // bucket_seconds) * bucket_seconds
            buckets.setdefault(bucket_key, []).append(s)
        result: list[FlowSnapshot] = []
        breaker_rank = {"closed": 0, "half_open": 1, "open": 2}

        def _worst_breaker(values) -> str:
            worst = "closed"
            worst_score = 0
            for raw_val in values:
                state = str(raw_val or "closed")
                score = breaker_rank.get(state, 0)
                if score > worst_score:
                    worst = state
                    worst_score = score
            return worst

        for ts, group in sorted(buckets.items()):
            n = len(group)
            valid_cycles = [
                s.atdd_cycle_sec for s in group
                if getattr(s, "atdd_cycle_sec", None) is not None
            ]
            wip_by_team: dict[str, int] = {}
            for s in group:
                for tk, tv in (getattr(s, "wip_by_team", None) or {}).items():
                    if isinstance(tv, int) and not isinstance(tv, bool):
                        wip_by_team[tk] = max(wip_by_team.get(tk, 0), tv)
            result.append(FlowSnapshot(
                timestamp=float(ts),
                # Gauges: round(sum/n)
                queue_depth=round(sum(s.queue_depth for s in group) / n),
                active_events=round(sum(s.active_events for s in group) / n),
                deferred_events=round(sum(s.deferred_events for s in group) / n),
                waiting_approval_events=round(sum(s.waiting_approval_events for s in group) / n),
                headhunter_pending=round(sum(s.headhunter_pending for s in group) / n),
                headhunter_gitlab_pending=round(sum(getattr(s, "headhunter_gitlab_pending", 0) for s in group) / n),
                headhunter_github_pending=round(sum(getattr(s, "headhunter_github_pending", 0) for s in group) / n),
                headhunter_gitlab_breaker=_worst_breaker(getattr(s, "headhunter_gitlab_breaker", "closed") for s in group),
                headhunter_github_breaker=_worst_breaker(getattr(s, "headhunter_github_breaker", "closed") for s in group),
                aligner_pending=round(sum(s.aligner_pending for s in group) / n),
                jenkins_pending=round(sum(s.jenkins_pending for s in group) / n),
                jenkins_breaker_open=any(s.jenkins_breaker_open for s in group),
                jenkins_view_unhealthy=any(s.jenkins_view_unhealthy for s in group),
                wip_used=round(sum(s.wip_used for s in group) / n),
                wip_cap=round(sum(s.wip_cap for s in group) / n),
                wip_utilization_pct=sum(s.wip_utilization_pct for s in group) / n,
                wip_available=round(sum(s.wip_available for s in group) / n),
                busy_agents=round(sum(s.busy_agents for s in group) / n),
                idle_agents=round(sum(s.idle_agents for s in group) / n),
                active_subscriptions=round(sum(s.active_subscriptions for s in group) / n),
                avg_event_age_sec=sum(s.avg_event_age_sec for s in group) / n,
                avg_reconcile_ms=sum(s.avg_reconcile_ms for s in group) / n,
                avg_spawn_latency_sec=sum(s.avg_spawn_latency_sec for s in group) / n,
                dispatch_success_rate_pct=sum(s.dispatch_success_rate_pct for s in group) / n,
                tpm_used=round(sum(s.tpm_used for s in group) / n),
                tpm_limit=max(s.tpm_limit for s in group),
                tpm_utilization_pct=round(sum(s.tpm_utilization_pct for s in group) / n, 1),
                active_user_sessions=round(sum(getattr(s, "active_user_sessions", 0) for s in group) / n),
                peak_pool_utilization_pct=max((getattr(s, "peak_pool_utilization_pct", 0.0) for s in group), default=0.0),
                gemini_tpm_used=round(sum(getattr(s, "gemini_tpm_used", 0) for s in group) / n),
                gemini_tpm_limit=max((getattr(s, "gemini_tpm_limit", 0) for s in group), default=0),
                claude_tpm_used=round(sum(getattr(s, "claude_tpm_used", 0) for s in group) / n),
                claude_tpm_limit=max((getattr(s, "claude_tpm_limit", 0) for s in group), default=0),
                enmaas_tpm_used=round(sum(getattr(s, "enmaas_tpm_used", 0) for s in group) / n),
                enmaas_tpm_limit=max((getattr(s, "enmaas_tpm_limit", 0) for s in group), default=0),
                wip_by_team=wip_by_team,
                # Deltas: sum()
                reconcile_count_delta=sum(s.reconcile_count_delta for s in group),
                error_count_delta=sum(s.error_count_delta for s in group),
                quota_throttle_delta=sum(s.quota_throttle_delta for s in group),
                token_input_delta=sum(s.token_input_delta for s in group),
                token_output_delta=sum(s.token_output_delta for s in group),
                token_thinking_delta=sum(s.token_thinking_delta for s in group),
                token_cached_delta=sum(s.token_cached_delta for s in group),
                token_tool_use_delta=sum(s.token_tool_use_delta for s in group),
                token_total_delta=sum(s.token_total_delta for s in group),
                token_calls_delta=sum(s.token_calls_delta for s in group),
                brain_token_input_delta=sum(getattr(s, "brain_token_input_delta", 0) for s in group),
                brain_token_cached_delta=sum(getattr(s, "brain_token_cached_delta", 0) for s in group),
                claude_token_total_delta=sum(getattr(s, "claude_token_total_delta", 0) for s in group),
                sidecar_token_total_delta=sum(getattr(s, "sidecar_token_total_delta", 0) for s in group),
                # Cumulative counters: max()
                dispatch_total=max(s.dispatch_total for s in group),
                dispatch_infra_fails=max(s.dispatch_infra_fails for s in group),
                dispatch_circuit_breaks=max(s.dispatch_circuit_breaks for s in group),
                token_total_cumulative=max(s.token_total_cumulative for s in group),
                tampering_strikes=max((getattr(s, "tampering_strikes", 0) for s in group), default=0),
                quota_shed_tier1_total=max((getattr(s, "quota_shed_tier1_total", 0) for s in group), default=0),
                quota_shed_tier2_total=max((getattr(s, "quota_shed_tier2_total", 0) for s in group), default=0),
                atdd_cycle_sec=(sum(valid_cycles) / len(valid_cycles)) if valid_cycles else None,
            ))
        return result

    _event_fields: set[str] = set(EventDocument.model_fields.keys())

    async def stamp_event(
        self,
        event_id: str,
        *,
        _expected_requested_sha: object = _UNSET,
        _require_no_pending: bool = False,
        max_retries: int = _WATCH_MAX_RETRIES,
        **fields,
    ) -> bool:
        """Atomically set fields on an EventDocument (WATCH/MULTI/EXEC) with approval CAS."""
        invalid = set(fields) - self._event_fields
        if invalid:
            logger.warning(f"stamp_event: unknown fields {invalid} for event {event_id}, skipping")
            return False
        key = f"{self.EVENT_PREFIX}{event_id}"
        retries = max(1, max_retries)
        async with self.redis.pipeline(transaction=True) as pipe:
            for attempt in range(retries):
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        await pipe.unwatch()
                        return False
                    event = EventDocument(**json.loads(data))
                    if fields.get("approved_by") is not None:
                        has_turn_resolution = any(
                            getattr(t, "approved_by", None) or getattr(t, "approval_resolution", None) is not None
                            for t in (getattr(event, "conversation", None) or ())
                        )
                        if is_already_resolved_non_waiting(event) or (
                            _require_no_pending
                            and (
                                getattr(event, "pending_approval", None) is not None
                                or bool(getattr(event, "approved_by", None))
                                or has_turn_resolution
                            )
                        ):
                            await pipe.unwatch()
                            return False
                    if _expected_requested_sha is not _UNSET and (
                        getattr(event, "approval_requested_sha", None) != _expected_requested_sha
                    ):
                        await pipe.unwatch()
                        return False
                    for field, value in fields.items():
                        setattr(event, field, value)
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    await pipe.execute()
                    return True
                except WatchError:
                    if attempt + 1 >= retries:
                        raise
                    await asyncio.sleep(random.uniform(0.002, 0.015))
        return False

    async def update_event_title_if_not_user(
        self,
        event_id: str,
        title: str,
        title_source: str = "llm",
        max_retries: int = 3,
    ) -> bool:
        """Atomically update event title only if not already set by a user (WATCH/MULTI).

        Returns True if updated, False if skipped (event closed, title_source == 'user', or missing).
        Note: Operates on raw JSON dict to preserve schema-divergent keys and prevent Pydantic overhead.
        """
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            for _ in range(max_retries):
                try:
                    await pipe.watch(key)
                    raw = await pipe.get(key)
                    if not raw:
                        await pipe.unwatch()
                        return False
                    doc = json.loads(raw)
                    # Re-check inside the WATCH window: a concurrent user rename must win.
                    if str(doc.get("status", "")).lower() in ("closed", "resolved") or doc.get("title_source") == "user":
                        await pipe.unwatch()
                        return False
                    doc["title"] = title
                    doc["title_source"] = title_source
                    # Raw-dict writer (never CLOSED here -- closed docs return above): keep the
                    # doc_version monotonic like _write_event_in_pipe so archive upserts stay ordered.
                    doc["doc_version"] = int(doc.get("doc_version") or 0) + 1
                    pipe.multi()
                    pipe.set(key, json.dumps(doc))
                    await pipe.execute()
                    logger.debug(
                        f"Updated title for event {event_id} to '{title}' (source={title_source})"
                    )
                    return True
                except WatchError:
                    continue
        return False

    MIN_DEFER_DELAY = 30  # seconds -- matches brain.py clamp floor

    async def resolve_defer_timestamps(
        self,
        event_id: str,
        event: "EventDocument",
    ) -> tuple[float | None, float | None]:
        """Return (defer_until, defer_started_at) for a deferred event.

        Reads defer_until from the Redis side key and defer_started_at from the
        last brain.defer conversation turn.  Clamps started > until to avoid
        negative-width countdown bars.
        """
        defer_until: float | None = None
        defer_started_at: float | None = None
        raw = await self.redis.get(f"{self.EVENT_PREFIX}{event_id}:defer_until")
        if raw:
            try:
                defer_until = float(raw)
            except (TypeError, ValueError):
                pass
        for turn in reversed(event.conversation):
            if turn.actor == "brain" and turn.action == "defer":
                defer_started_at = turn.timestamp
                break
        if defer_until is not None and defer_started_at is not None:
            if defer_started_at > defer_until:
                defer_started_at = max(defer_until - float(self.MIN_DEFER_DELAY), 0.0)
        return defer_until, defer_started_at

    async def _get_app_nodes(self) -> list[AppNode]:
        """Load config-only ArgoCD app entries as AppNode objects (mirrors _get_ticket_nodes pattern).

        Applies same ZOMBIE_THRESHOLD last_seen filter as calculate_health_from_argocd().
        """
        apps_raw = await self.get_config_only_apps()
        if not apps_raw:
            return []

        now = time.time()
        nodes: list[AppNode] = []
        for data in apps_raw:
            last_seen = float(data.get("last_seen", 0))
            if (now - last_seen) > ZOMBIE_THRESHOLD:
                continue
            nodes.append(AppNode(
                name=data.get("name", ""),
                health=data.get("health", "Unknown"),
                sync_status=data.get("sync_status", "Unknown"),
                namespace=data.get("namespace", ""),
                argocd_app=data.get("argocd_app", ""),
                argocd_instance=data.get("argocd_instance"),
                last_seen=last_seen,
            ))
        return nodes

    async def _get_ticket_nodes(self) -> list[TicketNode]:
        """Batch-load active general/headhunter events as ticket nodes.

        Uses redis.mget() for O(1) roundtrips regardless of event count.
        Shared by get_graph_data() and generate_mermaid().
        """
        event_ids = await self.get_active_events()
        if not event_ids:
            return []

        keys = [f"{self.EVENT_PREFIX}{eid}" for eid in event_ids]
        raw_values = await self.redis.mget(keys)

        tickets: list[TicketNode] = []
        now = time.time()

        for eid, raw in zip(event_ids, raw_values):
            if not raw:
                continue
            event = EventDocument(**json.loads(raw))

            if (event.service != "general"
                    and event.source != "headhunter"
                    and getattr(event, "subject_type", "service") != "kargo_stage"):
                continue

            # Elapsed time from event creation
            try:
                created = datetime.fromisoformat(event.event.timeDate).timestamp()
                elapsed = now - created
            except (ValueError, AttributeError):
                elapsed = 0.0

            # Current agent: last route turn's selectedAgents[0]
            current_agent: str | None = None
            defer_count = 0
            for turn in reversed(event.conversation):
                if current_agent is None and turn.action == "route" and turn.selectedAgents:
                    current_agent = turn.selectedAgents[0]
                if turn.action == "defer":
                    defer_count += 1

            has_plan = any(t.action == "plan" for t in event.conversation)
            if not has_plan:
                has_plan = event.event.reason.lstrip().startswith("---")
            if not has_plan and isinstance(event.event.evidence, EventEvidence):
                has_plan = event.event.evidence.source_type == "headhunter"

            # PROBE: log Brain think-turn evidence for resolved_service heuristic discovery
            if logger.isEnabledFor(logging.DEBUG):
                for turn in event.conversation:
                    if turn.actor == "brain" and turn.action == "triage" and turn.thoughts:
                        logger.debug(
                            f"[resolved_service probe] event={eid} "
                            f"actor={turn.actor} action={turn.action} "
                            f"thoughts={turn.thoughts[:120]}"
                        )

            defer_until, defer_started_at = await self.resolve_defer_timestamps(
                eid, event,
            ) if event.status.value == "deferred" else (None, None)

            tickets.append(TicketNode(
                id=eid,
                event_id=eid,
                service=event.service,
                status=event.status.value,
                source=event.source,
                reason=event.event.reason[:80],
                turn_count=len(event.conversation),
                elapsed_seconds=round(elapsed, 1),
                current_agent=current_agent,
                defer_count=defer_count,
                defer_until=defer_until,
                defer_started_at=defer_started_at,
                has_work_plan=has_plan,
                workspace_scope=event.workspace_scope,
                team_id=event.team_id,
                workspace_id=event.workspace_id,
                created_by_email=event.created_by_email,
            ))

        return tickets

    async def get_closed_event_ids(self, limit: int = 500) -> list[str]:
        """Get closed event IDs from the ZSET (most recent first, capped)."""
        return await self.redis.zrevrange(self.EVENT_CLOSED, 0, limit - 1)

    async def get_recent_closed_for_service(
        self, service: str, minutes: int = 15, *, exclude_private: bool = False
    ) -> list[tuple[str, float, str]]:
        """Get recently closed events for a service.
        Returns list of (event_id, close_timestamp, closing_summary).

        Uses withscores + pipeline to avoid N+1 Redis roundtrips.
        """
        cutoff = time.time() - (minutes * 60)
        # Single ZRANGEBYSCORE with scores -- no separate zscore() calls needed
        closed_with_scores: list[tuple[str, float]] = list(reversed(await self.redis.zrevrangebyscore(
            self.EVENT_CLOSED, time.time(), cutoff, start=0, num=500, withscores=True
        )))
        if not closed_with_scores:
            return []

        # Pipeline: batch-GET all event documents in one roundtrip
        async with self.redis.pipeline(transaction=False) as pipe:
            for eid, _ in closed_with_scores:
                pipe.get(f"{self.EVENT_PREFIX}{eid}")
            docs = await pipe.execute()

        results = []
        for (eid, close_time), raw in zip(closed_with_scores, docs):
            if not raw:
                continue
            event = EventDocument(**json.loads(raw))
            if event.service != service:
                continue
            if exclude_private and getattr(event, "workspace_scope", None) == "private":
                continue
            # Get closing summary from last turn
            summary = ""
            if event.conversation:
                last = event.conversation[-1]
                summary = (last.thoughts or last.result or "")[:150]
            results.append((eid, close_time, summary))
        return results

    async def get_recent_closed_by_source(
        self, source: str, minutes: int = 30
    ) -> list[EventDocument]:
        """Get recently closed events filtered by source (e.g., 'headhunter').

        Uses pipeline for batch-GET. Scoped to source to keep the result set small.
        """
        cutoff = time.time() - (minutes * 60)
        event_ids = await self.redis.zrangebyscore(self.EVENT_CLOSED, cutoff, "+inf")
        if not event_ids:
            return []
        async with self.redis.pipeline(transaction=False) as pipe:
            for eid in event_ids:
                pipe.get(f"{self.EVENT_PREFIX}{eid}")
            docs = await pipe.execute()
        results = []
        for raw in docs:
            if not raw:
                continue
            event = EventDocument(**json.loads(raw))
            if event.source == source:
                results.append(event)
        return results

    async def is_feedback_sent(self, event_id: str) -> bool:
        """Check if headhunter feedback was already sent for an event."""
        return bool(await self.redis.get(f"darwin:headhunter:feedback:{event_id}"))

    async def mark_feedback_sent(self, event_id: str, ttl: int = 172800) -> None:
        """Mark headhunter feedback as sent (48h TTL covers 24h scan window + margin)."""
        await self.redis.set(f"darwin:headhunter:feedback:{event_id}", "1", ex=ttl)

    async def is_feedback_note_sent(self, event_id: str) -> bool:
        """Check if headhunter feedback note (Phase 1) was already posted for an event."""
        return bool(await self.redis.get(f"darwin:headhunter:feedback_note:{event_id}"))

    async def mark_feedback_note_sent(self, event_id: str, ttl: int = 172800) -> None:
        """Mark headhunter feedback note as posted (48h TTL matches mark_feedback_sent)."""
        await self.redis.set(f"darwin:headhunter:feedback_note:{event_id}", "1", ex=ttl)

    _PR_SHA_KEY = "darwin:github:pr_sha"

    async def set_github_pr_sha(self, owner: str, repo: str, pr_number: int, sha: str) -> None:
        """Store head SHA for GitHub PR re-trigger detection (O(1) HSET)."""
        await self.redis.hset(self._PR_SHA_KEY, f"{owner}:{repo}:{pr_number}", sha)

    async def get_github_pr_sha(self, owner: str, repo: str, pr_number: int) -> str | None:
        """Look up stored head SHA for re-trigger comparison (O(1) HGET)."""
        return await self.redis.hget(self._PR_SHA_KEY, f"{owner}:{repo}:{pr_number}")

    async def delete_github_pr_sha(self, owner: str, repo: str, pr_number: int) -> None:
        """Remove stored head SHA for a GitHub PR (operator requeue)."""
        await self.redis.hdel(self._PR_SHA_KEY, f"{owner}:{repo}:{pr_number}")

    async def set_github_issue_processed(self, owner: str, repo: str, number: int) -> None:
        """Mark a GitHub Issue as processed (7d TTL for dedup)."""
        key = f"darwin:github:issue:{owner}:{repo}:{number}"
        await self.redis.set(key, "1", ex=604800)  # 7 days

    async def get_github_issue_processed(self, owner: str, repo: str, number: int) -> bool:
        """Check if a GitHub Issue has already been processed."""
        key = f"darwin:github:issue:{owner}:{repo}:{number}"
        return await self.redis.exists(key) > 0

    async def clear_github_issue_processed(self, owner: str, repo: str, number: int) -> None:
        """Clear processed dedup marker for a GitHub Issue (operator requeue)."""
        key = f"darwin:github:issue:{owner}:{repo}:{number}"
        await self.redis.delete(key)

    # --- GitLab hybrid FIFO queue & bounded MR SHA tracking ---

    _GITLAB_QUEUE_KEY = "darwin:gitlab:queue"
    _GITLAB_QUEUE_META_KEY = "darwin:gitlab:queue:meta"
    _GITLAB_MR_SHA_KEY = "darwin:gitlab:mr_sha"

    @staticmethod
    def _validate_gitlab_ids(project_id: int, mr_iid: int) -> tuple[int, int]:
        if isinstance(project_id, bool) or isinstance(mr_iid, bool):
            raise TypeError("project_id and mr_iid must be integers, not bool")
        pid, iid = int(project_id), int(mr_iid)
        if pid <= 0 or iid <= 0:
            raise ValueError("project_id and mr_iid must be positive integers")
        return pid, iid

    async def enqueue_gitlab_mr(
        self,
        project_id: int,
        mr_iid: int,
        metadata: dict,
        *,
        score: float | None = None,
        action_priority: dict[str, int] | None = None,
        max_retries: int = _WATCH_MAX_RETRIES,
    ) -> bool:
        """Atomically enqueue/merge a GitLab MR into the FIFO queue (WATCH/MULTI/EXEC, capped)."""
        pid, iid = self._validate_gitlab_ids(project_id, mr_iid)
        member = f"{pid}:{iid}"
        initial_score = float(score) if score is not None else time.time()
        try:
            max_entries = max(1, int(os.getenv("HEADHUNTER_GITLAB_QUEUE_MAX_ENTRIES", "500")))
        except (TypeError, ValueError):
            max_entries = 500
        retries = max(1, max_retries)
        async with self.redis.pipeline(transaction=True) as pipe:
            for attempt in range(retries):
                try:
                    await pipe.watch(self._GITLAB_QUEUE_KEY, self._GITLAB_QUEUE_META_KEY)
                    existing_score = await pipe.zscore(self._GITLAB_QUEUE_KEY, member)
                    existing_raw = await pipe.hget(self._GITLAB_QUEUE_META_KEY, member)
                    is_new = existing_score is None
                    if is_new:
                        current_size = await pipe.zcard(self._GITLAB_QUEUE_KEY)
                        if current_size >= max_entries:
                            await pipe.unwatch()
                            logger.warning(
                                "GitLab FIFO queue at capacity (%d/%d); rejecting %s",
                                current_size,
                                max_entries,
                                member,
                            )
                            return False
                    merged: dict = {}
                    if existing_raw:
                        try:
                            text = (
                                existing_raw.decode("utf-8", errors="replace")
                                if isinstance(existing_raw, bytes)
                                else str(existing_raw)
                            )
                            parsed = json.loads(text)
                            if isinstance(parsed, dict):
                                merged = dict(parsed)
                        except (TypeError, ValueError):
                            merged = {}

                    incoming = dict(metadata)
                    raw_prev_sibs = merged.get("_sibling_todo_ids")
                    raw_new_sibs = incoming.get("_sibling_todo_ids")
                    prev_siblings = raw_prev_sibs if isinstance(raw_prev_sibs, list) else []
                    new_siblings = raw_new_sibs if isinstance(raw_new_sibs, list) else []
                    combined_siblings: list[int] = []
                    seen_sibs: set[int] = set()
                    for sid in list(prev_siblings) + list(new_siblings):
                        if sid is not None and not isinstance(sid, bool):
                            try:
                                iv = int(sid)
                            except (TypeError, ValueError):
                                continue
                            if iv not in seen_sibs:
                                seen_sibs.add(iv)
                                combined_siblings.append(iv)

                    prev_action = merged.get("action_name")
                    new_action = incoming.get("action_name")
                    if prev_action and new_action and action_priority:
                        prev_rank = action_priority.get(str(prev_action), 99)
                        new_rank = action_priority.get(str(new_action), 99)
                        best_action = new_action if new_rank < prev_rank else prev_action
                    else:
                        best_action = new_action or prev_action

                    prev_comment_posted = bool(merged.get("comment_posted", False))
                    prev_head_sha = merged.get("head_sha") or ""
                    new_head_sha = incoming.get("head_sha") or ""

                    merged.update(incoming)
                    merged["project_id"] = pid
                    merged["mr_iid"] = iid
                    merged["_sibling_todo_ids"] = combined_siblings
                    if best_action is not None:
                        merged["action_name"] = best_action
                    if new_head_sha:
                        merged["head_sha"] = new_head_sha
                    elif prev_head_sha:
                        merged["head_sha"] = prev_head_sha
                    if prev_comment_posted or incoming.get("comment_posted"):
                        merged["comment_posted"] = True

                    final_score = float(existing_score) if existing_score is not None else initial_score
                    merged.setdefault("enqueued_at", final_score)

                    pipe.multi()
                    if is_new:
                        pipe.zadd(self._GITLAB_QUEUE_KEY, {member: final_score})
                    pipe.hset(self._GITLAB_QUEUE_META_KEY, member, json.dumps(merged))
                    await pipe.execute()
                    return is_new
                except WatchError:
                    if attempt + 1 >= retries:
                        raise
                    await asyncio.sleep(random.uniform(0.002, 0.015))
        return False

    async def get_gitlab_queue_entry(self, project_id: int, mr_iid: int) -> dict | None:
        """O(1) metadata lookup for a single queued GitLab MR."""
        pid, iid = self._validate_gitlab_ids(project_id, mr_iid)
        raw = await self.redis.hget(self._GITLAB_QUEUE_META_KEY, f"{pid}:{iid}")
        if not raw:
            return None
        text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
        try:
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else None
        except (TypeError, ValueError):
            return None

    async def list_gitlab_queue(self) -> list[dict]:
        """Return queued GitLab MRs in FIFO order (ascending ZSET score)."""
        members = await self.redis.zrange(self._GITLAB_QUEUE_KEY, 0, -1, withscores=True)
        if not members:
            return []
        raw_meta = await self.redis.hgetall(self._GITLAB_QUEUE_META_KEY)
        meta_map: dict[str, str] = {}
        for k, v in raw_meta.items():
            ks = k.decode("utf-8", errors="replace") if isinstance(k, bytes) else str(k)
            vs = v.decode("utf-8", errors="replace") if isinstance(v, bytes) else str(v)
            meta_map[ks] = vs
        items: list[dict] = []
        for member_raw, score_val in members:
            member = member_raw.decode("utf-8", errors="replace") if isinstance(member_raw, bytes) else str(member_raw)
            raw = meta_map.get(member)
            if not raw:
                continue
            try:
                entry = json.loads(raw)
                if isinstance(entry, dict):
                    entry.setdefault("score", float(score_val))
                    items.append(entry)
            except (TypeError, ValueError):
                continue
        return items

    async def remove_gitlab_queue(self, project_id: int, mr_iid: int) -> None:
        """Atomically remove a GitLab MR from both the FIFO ZSET and metadata HASH."""
        pid, iid = self._validate_gitlab_ids(project_id, mr_iid)
        member = f"{pid}:{iid}"
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.zrem(self._GITLAB_QUEUE_KEY, member)
            pipe.hdel(self._GITLAB_QUEUE_META_KEY, member)
            await pipe.execute()

    async def promote_gitlab_queue(
        self,
        project_id: int,
        mr_iid: int,
        *,
        max_retries: int = _WATCH_MAX_RETRIES,
    ) -> bool:
        """Move a GitLab MR to the head of the FIFO ZSET atomically (WATCH/MULTI/EXEC)."""
        pid, iid = self._validate_gitlab_ids(project_id, mr_iid)
        member = f"{pid}:{iid}"
        retries = max(1, max_retries)
        async with self.redis.pipeline(transaction=True) as pipe:
            for attempt in range(retries):
                try:
                    await pipe.watch(self._GITLAB_QUEUE_KEY, self._GITLAB_QUEUE_META_KEY)
                    score = await pipe.zscore(self._GITLAB_QUEUE_KEY, member)
                    raw_meta = await pipe.hget(self._GITLAB_QUEUE_META_KEY, member)
                    if score is None or not raw_meta:
                        await pipe.unwatch()
                        return False
                    try:
                        text = raw_meta.decode("utf-8", errors="replace") if isinstance(raw_meta, bytes) else str(raw_meta)
                        parsed = json.loads(text)
                    except (TypeError, ValueError):
                        await pipe.unwatch()
                        return False
                    if not isinstance(parsed, dict):
                        await pipe.unwatch()
                        return False
                    meta = dict(parsed)
                    head = await pipe.zrange(self._GITLAB_QUEUE_KEY, 0, 0, withscores=True)
                    head_score = float(head[0][1]) if head else 0.0
                    promoted_score = min(0.0, head_score - 1.0)
                    meta["promoted"] = True
                    pipe.multi()
                    pipe.zadd(self._GITLAB_QUEUE_KEY, {member: promoted_score})
                    pipe.hset(self._GITLAB_QUEUE_META_KEY, member, json.dumps(meta))
                    await pipe.execute()
                    return True
                except WatchError:
                    if attempt + 1 >= retries:
                        raise
                    await asyncio.sleep(random.uniform(0.002, 0.015))
        return False

    async def get_gitlab_mr_sha(self, project_id: int, mr_iid: int) -> str | None:
        """Return the stored head SHA for a tracked GitLab MR, or None."""
        pid, iid = self._validate_gitlab_ids(project_id, mr_iid)
        raw = await self.redis.hget(self._GITLAB_MR_SHA_KEY, f"{pid}:{iid}")
        if not raw:
            return None
        text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                sha = parsed.get("sha")
                return str(sha) if sha else None
        except (TypeError, ValueError):
            pass
        cleaned = text.strip()
        return cleaned if HEX_SHA_RE.fullmatch(cleaned) else None

    async def set_gitlab_mr_sha(
        self, project_id: int, mr_iid: int, sha: str, *, recorded_at: float | None = None,
    ) -> None:
        """Store head SHA and timestamp for bounded GitLab MR re-trigger sweeps."""
        pid, iid = self._validate_gitlab_ids(project_id, mr_iid)
        payload = {
            "sha": sha,
            "recorded_at": float(recorded_at) if recorded_at is not None else time.time(),
        }
        await self.redis.hset(self._GITLAB_MR_SHA_KEY, f"{pid}:{iid}", json.dumps(payload))

    async def delete_gitlab_mr_sha(self, project_id: int, mr_iid: int) -> None:
        """Remove a tracked GitLab MR from the SHA re-trigger store."""
        pid, iid = self._validate_gitlab_ids(project_id, mr_iid)
        await self.redis.hdel(self._GITLAB_MR_SHA_KEY, f"{pid}:{iid}")

    async def get_all_gitlab_mr_shas(self) -> dict[str, dict]:
        """Return all tracked GitLab MR SHA entries as { 'pid:iid': {'sha': ..., 'recorded_at': ...} }."""
        raw_all = await self.redis.hgetall(self._GITLAB_MR_SHA_KEY)
        result: dict[str, dict] = {}
        for k, v in raw_all.items():
            ks = k.decode("utf-8", errors="replace") if isinstance(k, bytes) else str(k)
            vs = v.decode("utf-8", errors="replace") if isinstance(v, bytes) else str(v)
            try:
                parsed = json.loads(vs)
                if isinstance(parsed, dict) and parsed.get("sha"):
                    try:
                        rec_at = float(parsed.get("recorded_at") or 0.0)
                    except (TypeError, ValueError):
                        rec_at = 0.0
                    result[ks] = {"sha": str(parsed["sha"]), "recorded_at": rec_at}
                    continue
            except (TypeError, ValueError):
                pass
            cleaned = vs.strip()
            if cleaned and HEX_SHA_RE.fullmatch(cleaned):
                result[ks] = {"sha": cleaned, "recorded_at": 0.0}
        return result

    # --- Active-event wake-up cursors (GitLab / GitHub) ---

    async def get_wakeup_sha(self, platform: str, event_id: str) -> str | None:
        """Read last observed HEAD SHA cursor for an active VCS event."""
        raw = await self.redis.get(f"darwin:{platform}:wakeup:sha:{event_id}")
        if not raw:
            return None
        return raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)

    async def set_wakeup_sha(
        self, platform: str, event_id: str, sha: str, ttl_s: int = 604800,
    ) -> None:
        """Persist last observed HEAD SHA cursor for an active VCS event."""
        await self.redis.set(f"darwin:{platform}:wakeup:sha:{event_id}", sha, ex=ttl_s)

    async def has_wakeup_notes_cursor(self, platform: str, event_id: str) -> bool:
        """Return True if a wake-up notes cursor set exists for this event."""
        return bool(await self.redis.exists(f"darwin:{platform}:wakeup:notes:{event_id}"))

    async def is_wakeup_note_seen(self, platform: str, event_id: str, note_id: str) -> bool:
        """Check whether a note ID has already been recorded for this event."""
        return bool(await self.redis.sismember(f"darwin:{platform}:wakeup:notes:{event_id}", str(note_id)))

    async def mark_wakeup_notes_seen(
        self, platform: str, event_id: str, note_ids: list[str], ttl_s: int = 604800,
    ) -> None:
        """Record one or more note IDs as seen and refresh TTL."""
        cleaned = [str(nid) for nid in note_ids if nid is not None and str(nid)]
        if not cleaned:
            return
        key = f"darwin:{platform}:wakeup:notes:{event_id}"
        await self.redis.sadd(key, *cleaned)
        await self.redis.expire(key, ttl_s)

    # --- GitHub PR review-feedback tracking (Headhunter review-response) ---

    _PR_FEEDBACK_CURSOR_KEY = "darwin:github:pr_feedback_cursor"
    _PR_FEEDBACK_ROUNDS_KEY = "darwin:github:pr_feedback_rounds"
    _PR_FEEDBACK_WATERMARK_KEY = "darwin:github:review_response_watermark"
    _PR_FEEDBACK_TTL = 604800  # 7 days

    async def get_or_set_github_review_response_watermark(self, now_iso: str) -> str:
        """Atomically initialize and return the rollout watermark ISO timestamp (SET NX, persistent).

        Items older than this watermark are treated as pre-rollout history and skipped during
        first-sight bootstrap; items at or after it on brand-new PRs are delivered normally.
        """
        await self.redis.set(self._PR_FEEDBACK_WATERMARK_KEY, now_iso, nx=True)
        val = await self.redis.get(self._PR_FEEDBACK_WATERMARK_KEY)
        return val or now_iso

    async def get_github_pr_feedback_cursor(self, owner: str, repo: str, pr_number: int) -> dict | None:
        """Return the review-feedback cursor for a PR, or None if never bootstrapped.

        Shape: {review_id, review_comment_id, issue_comment_id, ts}.
        """
        raw = await self.redis.hget(self._PR_FEEDBACK_CURSOR_KEY, f"{owner}:{repo}:{pr_number}")
        if not raw:
            return None
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    async def set_github_pr_feedback_cursor(
        self, owner: str, repo: str, pr_number: int, cursor: dict,
    ) -> None:
        """Persist the review-feedback cursor for a PR (O(1) HSET)."""
        await self.redis.hset(
            self._PR_FEEDBACK_CURSOR_KEY, f"{owner}:{repo}:{pr_number}", json.dumps(cursor),
        )

    @staticmethod
    def _pr_feedback_item_key(owner: str, repo: str, pr_number: int, kind: str, item_id: int | str) -> str:
        return f"darwin:github:pr_feedback:{owner}:{repo}:{pr_number}:{kind}:{item_id}"

    async def is_github_pr_feedback_seen(
        self, owner: str, repo: str, pr_number: int, kind: str, item_id: int | str,
    ) -> bool:
        """Check whether a review/comment item was already handled (7d TTL)."""
        key = self._pr_feedback_item_key(owner, repo, pr_number, kind, item_id)
        return await self.redis.exists(key) > 0

    async def mark_github_pr_feedback_seen(
        self, owner: str, repo: str, pr_number: int, kind: str, item_id: int | str,
    ) -> bool:
        """Atomically mark an item handled (SET NX, 7d TTL). True if newly marked."""
        key = self._pr_feedback_item_key(owner, repo, pr_number, kind, item_id)
        return bool(await self.redis.set(key, "1", nx=True, ex=self._PR_FEEDBACK_TTL))

    async def get_github_pr_feedback_rounds(self, owner: str, repo: str, pr_number: int) -> int:
        """Number of review-response rounds already started on this PR."""
        raw = await self.redis.hget(self._PR_FEEDBACK_ROUNDS_KEY, f"{owner}:{repo}:{pr_number}")
        try:
            return int(raw) if raw else 0
        except (TypeError, ValueError):
            return 0

    async def incr_github_pr_feedback_rounds(self, owner: str, repo: str, pr_number: int) -> int:
        """Increment and return the review-response round count for a PR."""
        return int(await self.redis.hincrby(
            self._PR_FEEDBACK_ROUNDS_KEY, f"{owner}:{repo}:{pr_number}", 1,
        ))

    async def mark_github_pr_feedback_cap_notified(self, owner: str, repo: str, pr_number: int) -> bool:
        """SET NX guard so the round-cap notice is emitted once per PR. True if newly marked."""
        key = f"darwin:github:pr_feedback_cap:{owner}:{repo}:{pr_number}"
        return bool(await self.redis.set(key, "1", nx=True, ex=self._PR_FEEDBACK_TTL))

    async def clear_github_pr_feedback_cap_notified(self, owner: str, repo: str, pr_number: int) -> None:
        """Roll back the round-cap NX guard if comment/event emission failed."""
        await self.redis.delete(f"darwin:github:pr_feedback_cap:{owner}:{repo}:{pr_number}")

    JOURNAL_PRIVATE_IDS_KEY = "darwin:journal_private_ids"
    _JOURNAL_EID_RE = re.compile(r"\[([A-Za-z0-9_-]+)\]")
    _JOURNAL_EID_TAG_RE = re.compile(r"\[(evt-[A-Za-z0-9_-]+)\]")
    _JOURNAL_WS_RE = re.compile(r"^(\[[^\]]+\]\s+)\[ws=([^\]]+)\]\s*(.*)$", re.DOTALL)

    @staticmethod
    def _split_journal_ws(raw: Any) -> tuple[str | None, str]:
        s = raw if isinstance(raw, str) else raw.decode()
        return (m.group(2), f"{m.group(1)}{m.group(3)}") if (m := BlackboardState._JOURNAL_WS_RE.match(s)) else (None, s)

    @staticmethod
    def _stamp_from_ws_id(ws_id: str):
        from ..iam.authz_tenancy import LEGACY_UNOWNED_WORKSPACE_ID, TEAM_SLUG_RE, TenantStamp
        if ws_id == "global": return TenantStamp("global", None, "global", None)
        if ws_id.startswith("team:") and TEAM_SLUG_RE.fullmatch(slug := ws_id[5:]): return TenantStamp("team", slug, ws_id, None)
        if ws_id.startswith("private:") and len(ws_id) > 8 and not any(c.isspace() for c in ws_id):
            return TenantStamp("private", None, ws_id, None if ws_id == LEGACY_UNOWNED_WORKSPACE_ID else ws_id[8:])
        return TenantStamp("private", None, LEGACY_UNOWNED_WORKSPACE_ID, None)

    async def append_journal(self, *args: Any, service: str | None = None, entry: str | None = None, workspace_scope: str | None = None, workspace_id: str | None = None) -> None:
        """Append a one-line ops journal entry for a service."""
        from datetime import datetime, timezone
        eid: str | None = str(args[1]) if len(args) >= 3 else None
        svc = service or (str(args[0]) if args else "general")
        if len(args) >= 3:
            raw_entry = str(args[2]); text = raw_entry if raw_entry.startswith(f"[{eid}]") else f"[{eid}] {raw_entry}"
        else:
            text = str(args[1]) if len(args) == 2 else (entry or "")
        if eid is None and (m := self._JOURNAL_EID_RE.search(text)): eid = m.group(1)
        is_priv, ws_id = False, "global"
        if eid and (ev := await self.get_event(eid)) is not None:
            from ..iam.authz_tenancy import infer_tenant_stamp
            stamp = infer_tenant_stamp(ev); ws_id, is_priv = stamp.workspace_id, stamp.workspace_scope == "private"
        elif workspace_scope == "private" or str(workspace_id or "").startswith("private:"): ws_id, is_priv = (workspace_id or "private:__legacy_unowned__"), True
        elif workspace_id: ws_id = workspace_id
        if eid and is_priv:
            await self.redis.zadd(self.JOURNAL_PRIVATE_IDS_KEY, {eid: time.time()})
            await self.redis.expire(self.JOURNAL_PRIVATE_IDS_KEY, 30 * 86400)
            if await self.redis.zcard(self.JOURNAL_PRIVATE_IDS_KEY) > 4096: await self.redis.zremrangebyrank(self.JOURNAL_PRIVATE_IDS_KEY, 0, -4097)
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
        await self.redis.rpush(f"{self.JOURNAL_PREFIX}{svc}", f"[{timestamp}] [ws={ws_id}] {text}")
        await self.redis.ltrim(f"{self.JOURNAL_PREFIX}{svc}", -self.JOURNAL_MAX_ENTRIES, -1)

    @staticmethod
    def _include_priv_journal(include_private_general: bool | None) -> bool:
        if include_private_general is not None: return include_private_general
        from ..iam.runtime import is_tenancy_enforced
        return not is_tenancy_enforced()

    async def _priv_journal_ids(self) -> set[str]:
        raw = await self.redis.zrange(self.JOURNAL_PRIVATE_IDS_KEY, 0, -1)
        return {p if isinstance(p, str) else p.decode() for p in raw} if raw else set()

    async def _filter_journal_entry(self, raw: Any, *, service: str, include_priv: bool, priv_ids_box: list[set[str] | None], viewer_event: Any, caller: Any, ev_cache: dict[str, Any]) -> str | None:
        ws_id, clean = self._split_journal_ws(raw)
        from ..iam.runtime import is_tenancy_enforced
        iam_on = is_tenancy_enforced()
        if ws_id is not None:
            entry_stamp = self._stamp_from_ws_id(ws_id)
            if not include_priv and entry_stamp.workspace_scope == "private": return None
            if iam_on and caller is not None:
                from ..iam.authz_tenancy import can_view_tenant_item
                if not can_view_tenant_item(caller, entry_stamp): return None
            if iam_on and viewer_event is not None:
                from ..agents.tenant_tail import is_cross_event_visible
                from ..iam.authz_tenancy import infer_tenant_stamp
                if not is_cross_event_visible(viewer_event, entry_stamp) or (infer_tenant_stamp(viewer_event).workspace_scope == "global" and entry_stamp.workspace_scope != "global"): return None
            return clean
        if not include_priv:
            if priv_ids_box[0] is None: priv_ids_box[0] = await self._priv_journal_ids()
            if priv_ids_box[0] and any(f"[{pid}]" in clean for pid in priv_ids_box[0]): return None
        if iam_on and (viewer_event is not None or caller is not None):
            from ..agents.tenant_tail import is_cross_event_visible
            from ..iam.authz_tenancy import can_view_tenant_item, infer_tenant_stamp
            v_scope = infer_tenant_stamp(viewer_event).workspace_scope if viewer_event is not None else None
            is_pa = bool(caller is not None and getattr(caller, "is_platform_admin", False) is True)
            for eid in self._JOURNAL_EID_TAG_RE.findall(clean):
                if eid not in ev_cache: ev_cache[eid] = await self.get_event(eid)
                if (ev := ev_cache[eid]) is None:
                    if (caller is not None and not is_pa) or (viewer_event is not None and not include_priv and (service == "general" or v_scope in ("team", "private"))): return None
                    continue
                if (not include_priv and infer_tenant_stamp(ev).workspace_scope == "private") or (caller is not None and not can_view_tenant_item(caller, ev)): return None
                if viewer_event is not None and (not is_cross_event_visible(viewer_event, ev) or (v_scope == "global" and infer_tenant_stamp(ev).workspace_scope != "global")): return None
        return clean

    async def _prefetch_journal_cache(self, raws: list[Any], ev_cache: dict[str, Any], wanted: bool) -> None:
        """M3: one batched get_tenant_stamps per journal page instead of a get_event per entry."""
        from ..iam.runtime import is_tenancy_enforced
        if wanted and is_tenancy_enforced():
            ev_cache.update(await prefetch_journal_stamps(self, raws))

    async def get_journal(self, service: str, *, include_private_general: bool | None = None, viewer_event: Any = None, caller: Any = None) -> list[str]:
        """Get all ops journal entries for a service (newest last)."""
        include_priv, priv_ids_box, ev_cache, out = self._include_priv_journal(include_private_general), [None], {}, []
        raws = await self.redis.lrange(f"{self.JOURNAL_PREFIX}{service}", 0, -1)
        await self._prefetch_journal_cache(raws, ev_cache, viewer_event is not None or caller is not None)
        for raw in raws:
            if (clean := await self._filter_journal_entry(raw, service=service, include_priv=include_priv, priv_ids_box=priv_ids_box, viewer_event=viewer_event, caller=caller, ev_cache=ev_cache)) is not None:
                out.append(clean)
        return out

    async def get_recent_journal_entries(self, limit: int = 30, per_service: int = 3, *, include_private_general: bool | None = None, caller: Any = None, general_global_only: bool = False) -> list[str]:
        """Get recent journal entries across ALL services, sorted by timestamp descending."""
        from datetime import datetime as _dt
        from ..iam.authz_tenancy import TenantStamp
        include_priv, priv_ids_box, ev_cache = self._include_priv_journal(include_private_general), [None], {}
        global_sentinel = TenantStamp("global", None, "global", None) if general_global_only else None
        entries: list[tuple[_dt, str, str]] = []
        pages: list[tuple[str, list[Any]]] = []
        async for key in self.redis.scan_iter(match=f"{self.JOURNAL_PREFIX}*"):
            service = key.removeprefix(self.JOURNAL_PREFIX) if isinstance(key, str) else key.decode().removeprefix(self.JOURNAL_PREFIX)
            pages.append((service, await self.redis.lrange(key, -per_service, -1)))
        scoped = [r for svc, rs in pages if caller is not None or svc == "general" for r in rs]
        await self._prefetch_journal_cache(scoped, ev_cache, caller is not None or global_sentinel is not None)
        for service, raws in pages:
            viewer_ev = global_sentinel if (global_sentinel is not None and service == "general") else None
            for raw in raws:
                if (clean := await self._filter_journal_entry(raw, service=service, include_priv=include_priv, priv_ids_box=priv_ids_box, viewer_event=viewer_ev, caller=caller, ev_cache=ev_cache)) is None: continue
                try: ts = _dt.strptime(clean.split("]")[0].lstrip("["), "%Y-%m-%d %H:%M")
                except (ValueError, IndexError): ts = _dt.min
                entries.append((ts, service, clean))
        entries.sort(key=lambda x: x[0], reverse=True)
        return [f"[{svc}] {text}" for _, svc, text in entries[:limit]]

    async def close_event(
        self, event_id: str, summary: str = "", close_reason: str = "resolved",
        token_usage: dict | None = None,
        *,
        swept_turns_out: Optional[list[ConversationTurn]] = None,
    ) -> None:
        """Close an event with summary. Move from active to closed.

        close_reason: structured reason for closure. Stored in close turn's evidence field.
        Values: resolved, stale, timeout, force_closed, duplicate, user_closed, error.
        token_usage: pre-drained per-event token totals (caller drains BEFORE calling this).
        Uses WATCH/MULTI/EXEC to prevent losing turns appended between
        GET and SET by concurrent writers (mark_turns_*, append_turn).
        """
        # Doc status write and the active/waiting_approval->closed set migration run in
        # ONE WATCH/MULTI/EXEC -- not two sequential pipelines. Two pipelines meant a
        # crash/connection drop between them could leave the doc CLOSED while the id
        # stayed stranded in EVENT_ACTIVE and/or EVENT_WAITING_APPROVAL, recreating the
        # exact #240 desync one step later. Set migration always runs (even if the doc
        # itself is missing) to match pre-existing cleanup behavior for a raced-away doc.
        key = f"{self.EVENT_PREFIX}{event_id}"
        retries = max(1, _WATCH_MAX_RETRIES)
        async with self.redis.pipeline(transaction=True) as pipe:
            for attempt in range(retries):
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    pipe.multi()
                    if data:
                        event = EventDocument(**json.loads(data))
                        event.closed_at = time.time()
                        event.status = EventStatus.CLOSED
                        event.pending_approval = None
                        event.approval_requested_sha = None
                        if token_usage:
                            event.token_usage = token_usage
                        close_turn = ConversationTurn(
                            turn=len(event.conversation) + 1,
                            actor="brain",
                            action="close",
                            thoughts=summary,
                            evidence=close_reason,
                        )
                        swept = sweep_dangling_approvals(event, outcome="closed")
                        if swept_turns_out is not None:
                            swept_turns_out.clear()
                            swept_turns_out.extend(swept)
                        event.conversation.append(close_turn)
                        await self._write_event_in_pipe(pipe, key, event)
                    pipe.srem(self.EVENT_ACTIVE, event_id)
                    pipe.srem(self.EVENT_WAITING_APPROVAL, event_id)
                    pipe.zadd(self.EVENT_CLOSED, {event_id: time.time()})
                    pipe.delete(f"{self.EVENT_PREFIX}{event_id}:anchor")
                    await pipe.execute()
                    break
                except WatchError:
                    if attempt + 1 >= retries:
                        raise
                    await asyncio.sleep(random.uniform(0.002, 0.015))
        logger.info(f"Closed event: {event_id}")

    # =========================================================================
    # Frozen Turn-0 Event Anchor (write-once Redis SSOT for context caching)
    # =========================================================================

    EVENT_ANCHOR_TTL_SECONDS = 2592000  # 30d sliding TTL

    async def get_event_anchor(self, event_id: str) -> dict | None:
        """Read frozen Turn-0 anchor payload from companion key and refresh sliding 30d TTL."""
        key = f"{self.EVENT_PREFIX}{event_id}:anchor"
        raw = None
        if hasattr(self.redis, "getex"):
            try:
                raw = await self.redis.getex(key, ex=self.EVENT_ANCHOR_TTL_SECONDS)
                if raw is not None and not isinstance(raw, (bytes, bytearray, str)):
                    # Unconfigured AsyncMock fallback
                    raw = await self.redis.get(key)
                    if raw is not None:
                        await self.redis.expire(key, self.EVENT_ANCHOR_TTL_SECONDS)
            except (AttributeError, NotImplementedError):
                raw = await self.redis.get(key)
                if raw is not None:
                    await self.redis.expire(key, self.EVENT_ANCHOR_TTL_SECONDS)
        else:
            raw = await self.redis.get(key)
            if raw is not None:
                await self.redis.expire(key, self.EVENT_ANCHOR_TTL_SECONDS)

        if not raw:
            return None

        text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
        try:
            parsed = json.loads(text)
        except (TypeError, ValueError):
            logger.warning("Corrupt anchor JSON for %s; ignoring", event_id)
            return None

        if not isinstance(parsed, dict):
            logger.warning("Corrupt anchor JSON for %s; ignoring", event_id)
            return None

        return parsed

    async def set_event_anchor_nx(
        self, event_id: str, payload: dict, ttl_sec: int = 2592000,
    ) -> bool:
        """Write-once SET NX EX for frozen Turn-0 anchor companion key."""
        key = f"{self.EVENT_PREFIX}{event_id}:anchor"
        ttl = max(1, int(ttl_sec))
        ok = await self.redis.set(key, json.dumps(payload), nx=True, ex=ttl)
        return bool(ok)

    # =========================================================================
    # Approval Parking (park/resume for events awaiting human authorization)
    # =========================================================================

    async def park_for_approval(
        self,
        event_id: str,
        approval_requested_sha: Optional[str] = None,
        *,
        max_retries: int = _WATCH_MAX_RETRIES,
        pending_approval: Optional[PendingApproval] = None,
    ) -> list[ConversationTurn]:
        """Move event to waiting_approval set, clear stale approval fields, and stamp requested SHA atomically."""
        key = f"{self.EVENT_PREFIX}{event_id}"
        retries = max(1, max_retries)
        async with self.redis.pipeline(transaction=True) as pipe:
            for attempt in range(retries):
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        await pipe.unwatch()
                        logger.warning(f"park_for_approval: {event_id} not found")
                        return []
                    event = EventDocument(**json.loads(data))
                    if event.status in (EventStatus.CLOSED, EventStatus.RESOLVED):
                        await pipe.unwatch()
                        logger.warning(f"park_for_approval: {event_id} already closed, skipping park")
                        return []
                    event.status = EventStatus.WAITING_APPROVAL
                    event.approved_by = None
                    event.approved_mr_id = None
                    event.approved_mr_sha = None
                    event.approved_category = None
                    event.approval_requested_sha = approval_requested_sha
                    event.pending_approval = pending_approval
                    swept_turns = sweep_dangling_approvals(event, "superseded")
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    pipe.srem(self.EVENT_ACTIVE, event_id)
                    pipe.sadd(self.EVENT_WAITING_APPROVAL, event_id)
                    if event.slack_channel_id and event.slack_thread_ts:
                        slack_key = f"{self.SLACK_THREAD_PREFIX}{event.slack_channel_id}:{event.slack_thread_ts}"
                        pipe.set(slack_key, event_id, ex=self.SLACK_MAPPING_TTL)
                    await pipe.execute()
                    break
                except WatchError:
                    if attempt + 1 >= retries:
                        raise
                    await asyncio.sleep(random.uniform(0.002, 0.015))
        logger.info(f"Parked event for approval: {event_id}")
        return swept_turns

    async def clear_event_approval(self, event_id: str) -> None:
        """Atomically clear all approval fields on an event document (WATCH/MULTI/EXEC)."""
        await self.stamp_event(
            event_id,
            approved_by=None,
            approved_mr_id=None,
            approved_mr_sha=None,
            approved_category=None,
            approval_requested_sha=None,
        )

    async def resume_from_approval(self, event_id: str, *, swept_turns_out: Optional[list[ConversationTurn]] = None) -> None:
        """Move event from waiting_approval back to active set + update status atomically."""
        key = f"{self.EVENT_PREFIX}{event_id}"
        retries = max(1, _WATCH_MAX_RETRIES)
        async with self.redis.pipeline(transaction=True) as pipe:
            for attempt in range(retries):
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        logger.warning(f"resume_from_approval: {event_id} not found")
                        return
                    event = EventDocument(**json.loads(data))
                    if event.status in (EventStatus.CLOSED, EventStatus.RESOLVED):
                        await pipe.unwatch()
                        return
                    event.status = EventStatus.ACTIVE
                    event.pending_approval = None
                    event.approval_requested_sha = None
                    swept = sweep_dangling_approvals(event, outcome="closed")
                    if swept_turns_out is not None:
                        swept_turns_out.clear()
                        swept_turns_out.extend(swept)
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    pipe.srem(self.EVENT_WAITING_APPROVAL, event_id)
                    pipe.sadd(self.EVENT_ACTIVE, event_id)
                    await pipe.execute()
                    break
                except WatchError:
                    if attempt + 1 >= retries:
                        raise
                    await asyncio.sleep(random.uniform(0.002, 0.015))
        logger.info(f"Resumed event from approval: {event_id}")


    async def resolve_approval_decision(
        self,
        event_id: str,
        approval_id: str = "",
        effect: ApprovalEffect = "approve",
        expected_sha: str | None = None,
        user_turn: ConversationTurn | None = None,
        resolution: ApprovalResolution | None = None,
        approved_by: str | None = None,
        approved_mr_id: str | None = None,
        approved_mr_sha: str | None = None,
    ) -> ApprovalCommitResult:
        key = f"{self.EVENT_PREFIX}{event_id}"
        retries = max(1, _WATCH_MAX_RETRIES)
        async with self.redis.pipeline(transaction=True) as pipe:
            for attempt in range(retries):
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        await pipe.unwatch()
                        return ApprovalCommitResult(code="not_found", request_turn=None, user_turn=user_turn, event_doc=None)
                    event = EventDocument(**json.loads(data))
                    if event.status in (EventStatus.CLOSED, EventStatus.RESOLVED):
                        await pipe.unwatch()
                        return ApprovalCommitResult(code="closed", request_turn=None, user_turn=user_turn, event_doc=event)
                    if event.status != EventStatus.WAITING_APPROVAL:
                        await pipe.unwatch()
                        return ApprovalCommitResult(code="not_waiting", request_turn=None, user_turn=user_turn, event_doc=event)

                    req_turn = next(
                        (t for t in reversed(event.conversation) if t.action == "request_approval" and getattr(t, "pendingApproval", False) is True),
                        None,
                    )
                    if not req_turn:
                        await pipe.unwatch()
                        return ApprovalCommitResult(code="stale_approval", request_turn=None, user_turn=user_turn, event_doc=event)

                    req_apv = getattr(req_turn, "approval_id", None)
                    if approval_id and req_apv and approval_id != req_apv:
                        await pipe.unwatch()
                        return ApprovalCommitResult(code="stale_approval", request_turn=None, user_turn=user_turn, event_doc=event)

                    eff_res = resolution or ApprovalResolution(
                        approval_id=approval_id or req_apv,
                        outcome="option",
                        effect=effect,
                        resolved_by=approved_by or "system",
                        resolved_at=time.time(),
                    )
                    eff_turn = (
                        user_turn.model_copy()
                        if user_turn is not None
                        else ConversationTurn(
                            turn=len(event.conversation) + 1,
                            actor="user",
                            action="approve" if effect == "approve" else ("reject" if effect == "reject" else "select_option"),
                            thoughts=f"Decision: {effect}",
                            approved_by=approved_by if effect == "approve" else None,
                            approved_mr_id=approved_mr_id if effect == "approve" else None,
                            approved_mr_sha=approved_mr_sha if effect == "approve" else None,
                        )
                    )
                    eff_turn.turn = len(event.conversation) + 1
                    if approval_id:
                        eff_turn.approval_id = approval_id

                    if getattr(eff_turn, "attachments", None) or (isinstance(getattr(eff_turn, "image", None), str) and eff_turn.image):
                        try:
                            enforce_event_attachment_budget(event.conversation, getattr(eff_turn, "attachments", []) or [], legacy_image=eff_turn.image if isinstance(getattr(eff_turn, "image", None), str) else None)
                        except AttachmentValidationError:
                            await pipe.unwatch()
                            return ApprovalCommitResult(code="image_too_large", request_turn=req_turn, user_turn=eff_turn, event_doc=event)

                    if effect == "approve":
                        if expected_sha:
                            if not approved_mr_sha or expected_sha != approved_mr_sha:
                                await pipe.unwatch()
                                return ApprovalCommitResult(code="sha_conflict", request_turn=req_turn, user_turn=eff_turn, event_doc=event)
                        elif event.approval_requested_sha and (not approved_mr_sha or event.approval_requested_sha != approved_mr_sha):
                            await pipe.unwatch()
                            return ApprovalCommitResult(code="sha_conflict", request_turn=req_turn, user_turn=eff_turn, event_doc=event)
                        event.approved_by = approved_by
                        event.approved_mr_id = approved_mr_id
                        event.approved_mr_sha = approved_mr_sha
                        event.approved_category = eff_res.category
                    else:
                        event.approved_by = None
                        event.approved_mr_id = None
                        event.approved_mr_sha = None
                        event.approved_category = None

                    req_turn.pendingApproval = False
                    req_turn.approval_resolution = eff_res
                    if getattr(eff_turn, "approval_binding", None) is not None:
                        req_turn.approval_binding = eff_turn.approval_binding
                    event.pending_approval = None
                    event.approval_requested_sha = None
                    event.status = EventStatus.ACTIVE
                    event.conversation.append(eff_turn)

                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    pipe.srem(self.EVENT_WAITING_APPROVAL, event_id)
                    pipe.sadd(self.EVENT_ACTIVE, event_id)
                    await pipe.execute()
                    return ApprovalCommitResult(code="ok", request_turn=req_turn, user_turn=eff_turn, event_doc=event)
                except WatchError:
                    if attempt + 1 >= retries:
                        raise
                    await asyncio.sleep(random.uniform(0.002, 0.015))

    async def get_waiting_approval_events(self) -> list[str]:
        """Return all event IDs in the waiting_approval set."""
        return [eid.decode() if isinstance(eid, bytes) else eid
                for eid in await self.redis.smembers(self.EVENT_WAITING_APPROVAL)]

    # =========================================================================
    # Slack Thread Mapping (reverse index for DM thread replies)
    # =========================================================================

    async def update_event_slack_context(
        self, event_id: str, channel_id: str, thread_ts: str, user_id: str = "",
    ) -> None:
        """Set Slack correlation fields on an EventDocument (WATCH/MULTI)."""
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            while True:
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        logger.warning(f"Event {event_id} not found for slack context update")
                        return
                    event = EventDocument(**json.loads(data))
                    event.slack_channel_id = channel_id
                    event.slack_thread_ts = thread_ts
                    if user_id:
                        event.slack_user_id = user_id
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    await pipe.execute()
                    break
                except WatchError:
                    continue
        logger.debug(f"Slack context set on event {event_id}: ch={channel_id} ts={thread_ts}")

    async def update_event_domain(self, event_id: str, brain_domain: str) -> None:
        """Set Brain's Cynefin classification on an EventDocument (WATCH/MULTI)."""
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            while True:
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        logger.warning(f"Event {event_id} not found for domain update")
                        return
                    event = EventDocument(**json.loads(data))
                    if isinstance(event.event.evidence, EventEvidence):
                        event.event.evidence.brain_domain = brain_domain
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    await pipe.execute()
                    break
                except WatchError:
                    continue
        logger.debug(f"Brain domain set on event {event_id}: {brain_domain}")

    async def update_event_phase(self, event_id: str, brain_phase: str) -> None:
        """Set Brain's declared processing phase on an EventDocument (WATCH/MULTI)."""
        brain_phase = _resolve_phase(brain_phase)
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            while True:
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        logger.warning(f"Event {event_id} not found for phase update")
                        return
                    event = EventDocument(**json.loads(data))
                    event.brain_phase = brain_phase
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    await pipe.execute()
                    break
                except WatchError:
                    continue
        logger.debug(f"Brain phase set on event {event_id}: {brain_phase}")

    async def _update_event_vcs_context(
        self,
        event_id: str,
        updates: dict,
        *,
        target_attr: str,
        conflict_attrs: tuple[str, ...],
        copy_severity: bool = False,
        max_retries: int = _WATCH_MAX_RETRIES,
    ) -> bool:
        """Atomically patch one of the three mutually-exclusive VCS context dicts (WATCH/MULTI)."""
        key = f"{self.EVENT_PREFIX}{event_id}"
        retries = max(1, max_retries)
        async with self.redis.pipeline(transaction=True) as pipe:
            for attempt in range(retries):
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        logger.warning(f"Event {event_id} not found for {target_attr} update")
                        await pipe.unwatch()
                        return False
                    event = EventDocument(**json.loads(data))
                    if isinstance(event.event.evidence, EventEvidence):
                        if any(getattr(event.event.evidence, a) is not None for a in conflict_attrs):
                            logger.warning(
                                f"Rejecting {target_attr} update on event {event_id}: conflicting VCS context already set"
                            )
                            await pipe.unwatch()
                            return False
                        ctx = dict(getattr(event.event.evidence, target_attr) or {})
                        ctx.update(updates)
                        setattr(event.event.evidence, target_attr, ctx)
                        if copy_severity and "severity" in updates:
                            event.event.evidence.severity = updates["severity"]
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    await pipe.execute()
                    break
                except WatchError:
                    if attempt + 1 >= retries:
                        raise
                    await asyncio.sleep(random.uniform(0.002, 0.015))
        logger.debug(f"{target_attr} updated on event {event_id}: {list(updates.keys())}")
        return True

    async def update_event_gitlab_context(self, event_id: str, updates: dict) -> bool:
        """Patch gitlab_context fields on an active event's evidence (3-way VCS exclusivity)."""
        return await self._update_event_vcs_context(
            event_id,
            updates,
            target_attr="gitlab_context",
            conflict_attrs=("github_context", "github_issue_context"),
            copy_severity=True,
        )

    async def update_event_github_context(self, event_id: str, updates: dict) -> bool:
        """Patch github_context fields on an active event's evidence (3-way VCS exclusivity)."""
        return await self._update_event_vcs_context(
            event_id,
            updates,
            target_attr="github_context",
            conflict_attrs=("gitlab_context", "github_issue_context"),
            copy_severity=True,
        )

    async def update_event_github_issue_context(self, event_id: str, updates: dict) -> bool:
        """Patch github_issue_context fields on an active event's evidence (3-way VCS exclusivity)."""
        return await self._update_event_vcs_context(
            event_id,
            updates,
            target_attr="github_issue_context",
            conflict_attrs=("gitlab_context", "github_context"),
            copy_severity=False,
        )

    async def update_event_kargo_context(self, event_id: str, updates: dict) -> None:
        """Patch kargo_context fields on an active event's evidence (WATCH/MULTI).

        Merges `updates` into the existing kargo_context dict. Used by
        refresh_kargo_context to update mr_url when a re-promotion creates a new MR.
        """
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            while True:
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        logger.warning(f"Event {event_id} not found for kargo_context update")
                        return
                    event = EventDocument(**json.loads(data))
                    if isinstance(event.event.evidence, EventEvidence):
                        kc = event.event.evidence.kargo_context or {}
                        kc.update(updates)
                        event.event.evidence.kargo_context = kc
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    await pipe.execute()
                    break
                except WatchError:
                    continue
        logger.debug(f"Kargo context updated on event {event_id}: {list(updates.keys())}")

    async def update_event_severity(self, event_id: str, brain_severity: str) -> None:
        """Set Brain-assessed severity override on event evidence (WATCH/MULTI)."""
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            while True:
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        logger.warning(f"Event {event_id} not found for severity update")
                        return
                    event = EventDocument(**json.loads(data))
                    if isinstance(event.event.evidence, EventEvidence):
                        event.event.evidence.brain_severity = brain_severity
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    await pipe.execute()
                    break
                except WatchError:
                    continue
        logger.debug(f"Brain severity set on event {event_id}: {brain_severity}")

    async def update_event_sticky_notes(
        self, event_id: str, sticky_notes: list[dict], unread_notes: int,
    ) -> None:
        """Update sticky notes and unread counter on an EventDocument (WATCH/MULTI)."""
        key = f"{self.EVENT_PREFIX}{event_id}"
        async with self.redis.pipeline(transaction=True) as pipe:
            while True:
                try:
                    await pipe.watch(key)
                    data = await pipe.get(key)
                    if not data:
                        logger.warning(f"Event {event_id} not found for sticky_notes update")
                        return
                    event = EventDocument(**json.loads(data))
                    event.sticky_notes = sticky_notes
                    event.unread_notes = unread_notes
                    pipe.multi()
                    await self._write_event_in_pipe(pipe, key, event)
                    await pipe.execute()
                    break
                except WatchError:
                    continue
        logger.debug(f"Sticky notes updated on event {event_id}: {unread_notes} unread")

    SLACK_MAPPING_TTL = 1209600  # 14 days safety net (archival retention post-close)

    async def set_slack_mapping(
        self, channel_id: str, thread_ts: str, event_id: str,
    ) -> None:
        """Map a Slack thread to an event for reverse-lookup by on_dm_message."""
        key = f"{self.SLACK_THREAD_PREFIX}{channel_id}:{thread_ts}"
        await self.redis.set(key, event_id, ex=self.SLACK_MAPPING_TTL)
        logger.debug(f"Slack mapping: {channel_id}:{thread_ts} -> {event_id}")

    async def get_event_by_slack_thread(
        self, channel_id: str, thread_ts: str,
    ) -> Optional[str]:
        """Reverse-lookup event_id from a Slack thread_ts. Returns None if not found.

        Performs direct GET on mapping key. On cache miss, executes atomic SUNION
        across EVENT_ACTIVE and EVENT_WAITING_APPROVAL sets, pipelined GETs candidate
        event documents, filters active non-closed events matching channel_id and thread_ts,
        disambiguates, and self-heals the mapping key via SET NX EX.
        """
        key = f"{self.SLACK_THREAD_PREFIX}{channel_id}:{thread_ts}"
        event_id = await self.redis.get(key)
        if event_id:
            return event_id.decode() if isinstance(event_id, bytes) else event_id

        # Mapping key expired or missing -- atomic fallback across active & waiting_approval sets
        active_ids = await self.redis.sunion(self.EVENT_ACTIVE, self.EVENT_WAITING_APPROVAL)
        if not active_ids:
            return None

        clean_ids = [
            eid.decode() if isinstance(eid, bytes) else eid
            for eid in active_ids
            if eid
        ]
        if not clean_ids:
            return None

        # Pipelined GET for candidate docs
        async with self.redis.pipeline(transaction=False) as pipe:
            for eid in clean_ids:
                pipe.get(f"{self.EVENT_PREFIX}{eid}")
            raw_docs = await pipe.execute()

        candidates: list[EventDocument] = []
        for raw in raw_docs:
            if not raw:
                continue
            try:
                data = json.loads(raw)
                doc = EventDocument(**data)
                if (
                    doc.status != EventStatus.CLOSED
                    and doc.slack_channel_id == channel_id
                    and doc.slack_thread_ts == thread_ts
                ):
                    candidates.append(doc)
            except Exception as e:
                logger.warning(f"Error parsing candidate event document during Slack lookup: {e}")
                continue

        if not candidates:
            return None

        # Disambiguate if multiple: pick newest by queued_at / id
        selected = max(candidates, key=lambda d: (d.queued_at or 0.0, d.id))
        selected_id = selected.id

        await self.redis.set(key, selected_id, ex=self.SLACK_MAPPING_TTL, nx=True)
        logger.info(
            f"Self-healed expired Slack thread mapping: {channel_id}:{thread_ts} -> {selected_id}"
        )
        return selected_id

    async def delete_slack_mapping(
        self, channel_id: str, thread_ts: str,
    ) -> None:
        """Set post-closure archival retention TTL (14 days) on Slack thread mapping.

        Retains the mapping so follow-up replies in the Slack thread can resolve
        the closed event context for smart continuation rather than creating orphan threads.
        """
        if not channel_id or not thread_ts:
            return
        key = f"{self.SLACK_THREAD_PREFIX}{channel_id}:{thread_ts}"
        await self.redis.expire(key, self.SLACK_MAPPING_TTL)
        logger.debug(f"Slack mapping retained with archival TTL ({self.SLACK_MAPPING_TTL}s): {channel_id}:{thread_ts}")

    # =========================================================================
    # Report Persistence (90-day TTL snapshots)
    # =========================================================================

    REPORT_PREFIX = "darwin:report:"
    REPORT_INDEX = "darwin:reports:index"
    REPORT_TTL = 7_776_000  # 90 days in seconds

    async def persist_report(self, event_id: str) -> None:
        """Generate and persist a markdown report for a closed event.

        Fault-tolerant: logs a warning and returns on any failure.
        Must NEVER crash the caller's close flow.
        """
        try:
            event = await self.get_event(event_id)
            if not event:
                logger.warning(f"persist_report: event {event_id} not found in Redis, skipping")
                return

            report_data = await self.build_report_data(event)
            indexed_at = report_data["indexed_at"]

            # Cleanup observation keys after summary is captured
            obs_keys: list[str] = []
            async for k in self.redis.scan_iter(
                match=f"{self.OBS_KEY_PREFIX}{event_id}{self.OBS_KEY_INFIX}*", count=100
            ):
                obs_keys.append(k if isinstance(k, str) else k.decode())
            if obs_keys:
                await self.redis.delete(*obs_keys)

            key = f"{self.REPORT_PREFIX}{event_id}"
            await self.redis.set(key, json.dumps(report_data), ex=self.REPORT_TTL)
            await self.redis.zadd(self.REPORT_INDEX, {event_id: indexed_at})
            logger.info(f"Persisted report for event {event_id} (TTL={self.REPORT_TTL}s)")

        except Exception as e:
            logger.warning(f"persist_report failed for {event_id} (non-fatal): {e}")

    async def build_report_data(self, event: EventDocument, closed_at: Optional[float] = None) -> dict:
        """Build the closed-event report dict (pure read; no Redis writes).

        Shared by persist_report (Brain, in-process) and the archivist worker's
        report writer. ``closed_at`` (epoch seconds) stamps closed_at/indexed_at;
        defaults to now to preserve the in-process close-time behaviour.
        """
        event_id = event.id
        service_meta = None
        mermaid = ""
        try:
            service_meta = await self.get_service(event.service)
        except Exception:
            pass

        from ..utils.event_markdown import event_to_markdown
        markdown = event_to_markdown(event, service_meta, mermaid)

        # Add journal context
        journal = await self.get_journal(event.service, include_private_general=False, viewer_event=event)
        if journal:
            markdown += "\n\n## Service Ops Journal\n\n"
            for entry in journal:
                markdown += f"- {entry}\n"

        # Extract evidence metadata
        evidence = event.event.evidence
        domain = "complicated"
        severity = "warning"
        if isinstance(evidence, EventEvidence):
            domain = evidence.brain_domain or evidence.domain
            severity = evidence.brain_severity or evidence.severity

        triggered_by = None
        if isinstance(evidence, EventEvidence) and evidence.triggered_by:
            triggered_by = evidence.triggered_by

        indexed_at = closed_at or time.time()
        display_text = ""
        if isinstance(evidence, EventEvidence) and evidence.display_text:
            display_text = evidence.display_text

        report_data = {
            "event_id": event_id,
            "markdown": markdown,
            "service": event.service,
            "source": event.source,
            "subject_type": getattr(event, "subject_type", "service"),
            "domain": domain,
            "severity": severity,
            "turns": len(event.conversation),
            "reason": event.event.reason,
            "title": getattr(event, "title", None),
            "display_text": display_text,
            "closed_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(indexed_at)),
            "indexed_at": indexed_at,
            "triggered_by": triggered_by,
            "workspace_scope": getattr(event, "workspace_scope", None),
            "team_id": getattr(event, "team_id", None),
            "workspace_id": getattr(event, "workspace_id", None),
            "created_by_email": getattr(event, "created_by_email", None),
        }

        obs_summary = await self.get_observation_summary(event_id)
        if obs_summary:
            report_data["observation_summary"] = obs_summary
        return report_data

    @staticmethod
    def _parse_report_cursor(cursor: Optional[str]) -> tuple[Optional[float], Optional[str]]:
        if cursor is None:
            return None, None
        if ":" not in cursor:
            raise ValueError(f"Invalid report cursor format: {cursor!r}")
        score_str, event_id = cursor.split(":", 1)
        if not score_str:
            raise ValueError(f"Invalid report cursor (empty score): {cursor!r}")
        score = float(score_str)
        if not math.isfinite(score):
            raise ValueError(f"Invalid report cursor (non-finite score): {cursor!r}")
        return score, event_id

    async def _scan_report_index(
        self, *, limit_needed: int, max_score: Any = "+inf", min_score: Any = "-inf",
        cursor_score: Optional[float] = None, cursor_event_id: Optional[str] = None,
        withscores: bool = False, match_fn: Optional[Callable[[dict], bool]] = None,
    ) -> tuple[list[dict], bool, Optional[tuple[str, float]]]:
        results: list[dict] = []
        expired_ids: list[str] = []
        past_cursor, scanned, zset_exhausted = cursor_score is None, 0, False
        last_scanned: Optional[tuple[str, float]] = None
        last_seen: Optional[tuple[str, float]] = None
        while scanned < 2500 and len(results) < limit_needed:
            batch_num = min(250, 2500 - scanned)
            batch = await self.redis.zrevrangebyscore(
                self.REPORT_INDEX, max=max_score, min=min_score, start=scanned, num=batch_num, withscores=withscores,
            )
            if not batch: zset_exhausted = True; break
            scanned += len(batch)
            eids = [eid for eid, _ in batch] if withscores else batch
            raw_values = await self.redis.mget([f"{self.REPORT_PREFIX}{eid}" for eid in eids])
            for item, raw in zip(batch, raw_values):
                eid, score = item if withscores else (item, None)
                if score is not None: last_seen = (eid, score)
                if not past_cursor:
                    if cursor_event_id == "":
                        if score < cursor_score: past_cursor = True  # type: ignore[operator]
                        else: continue
                    elif score == cursor_score and eid == cursor_event_id: past_cursor = True; continue
                    elif score < cursor_score or (score == cursor_score and eid <= (cursor_event_id or "")): past_cursor = True  # type: ignore[operator]
                    else: continue
                if score is not None: last_scanned = (eid, score)
                if not raw: expired_ids.append(eid); continue
                meta = {k: v for k, v in json.loads(raw).items() if k != "markdown"}
                if score is not None: meta.setdefault("indexed_at", score)
                elif meta.get("indexed_at") is not None: last_scanned = (eid, float(meta["indexed_at"]))
                if match_fn is None or match_fn(meta):
                    results.append(meta)
                    if len(results) >= limit_needed: break
            if len(batch) < batch_num: zset_exhausted = True; break
        if not zset_exhausted and last_scanned is None and last_seen is not None: last_scanned = last_seen
        # With a report archive wired, an expired Redis body means "moved to cold", not "gone":
        # keep the index entry so the union frontier can still page across tiers.
        if expired_ids and getattr(self, "_report_archive_repo", None) is None:
            await self.redis.zrem(self.REPORT_INDEX, *expired_ids)
        return results, zset_exhausted, last_scanned

    async def list_reports(
        self, limit: int = 50, offset: int = 0, service: Optional[str] = None,
        cursor: Optional[str] = None, *, predicate: Optional[Callable[[dict], bool]] = None,
        tenant: Any = None,
    ) -> dict:
        """List persisted report metadata, sorted newest first with cursor pagination.

        `tenant` (ArchiveTenantFilter) only prefilters the cold tier (M2); `predicate` stays
        the authoritative visibility check on every row.
        """
        cursor_score, cursor_event_id = self._parse_report_cursor(cursor)
        effective_offset = 0 if cursor is not None else offset
        max_score: Any = cursor_score if cursor_score is not None else "+inf"
        def _match(m: dict) -> bool:
            return (not service or m.get("service") == service) and (predicate is None or predicate(m))
        results, zset_exhausted, last_scanned = await self._scan_report_index(
            limit_needed=effective_offset + limit + 1,
            max_score=max_score,
            cursor_score=cursor_score,
            cursor_event_id=cursor_event_id,
            withscores=True,
            match_fn=_match,
        )
        if self._cold_reports_enabled():
            union = await self._union_report_page(
                redis_results=results, zset_exhausted=zset_exhausted, last_scanned=last_scanned,
                offset=effective_offset, limit=limit, before_score=cursor_score,
                before_id=cursor_event_id, min_score=None, max_score=None, match_fn=_match, service=service,
                tenant=tenant,
            )
            if union is not None:
                return union
        if len(results) > effective_offset + limit and limit > 0:
            page = results[effective_offset : effective_offset + limit]
            last = page[-1]
            return {"items": page, "next_cursor": f"{last['indexed_at']}:{last['event_id']}", "has_more": True}
        page = results[effective_offset:]
        if not zset_exhausted and last_scanned is not None:
            l_eid, l_score = last_scanned
            if page and page[-1].get("event_id") == l_eid:
                return {"items": page, "next_cursor": f"{l_score}:{l_eid}", "has_more": True}
            return {"items": page, "next_cursor": f"{l_score}:", "has_more": True}
        return {"items": page, "next_cursor": None, "has_more": False}

    async def search_reports(
        self, *, limit: int = 50, cursor: Optional[str] = None, start_time: Optional[float] = None,
        end_time: Optional[float] = None, service: Optional[str] = None, source: Optional[str] = None,
        domain: Optional[str] = None, severity: Optional[str] = None, q: Optional[str] = None,
        predicate: Optional[Callable[[dict], bool]] = None, tenant: Any = None,
    ) -> dict:
        """Search reports with compound cursor pagination and facet filters.

        Returns {items: list[dict], next_cursor: str|None, has_more: bool}.
        Cursor format: '{score}:{event_id}' for stable keyset pagination.
        """
        for bound_name, bound_val in (("start_time", start_time), ("end_time", end_time)):
            if bound_val is not None and not math.isfinite(bound_val):
                raise ValueError(f"Invalid {bound_name} (must be finite): {bound_val!r}")
        cursor_score, cursor_event_id = self._parse_report_cursor(cursor)
        max_score: Any = end_time if end_time is not None else "+inf"
        if cursor_score is not None:
            max_score = min(cursor_score, end_time) if end_time is not None else cursor_score
        q_lower = q.lower() if q else None
        def _match(m: dict) -> bool:
            if service and m.get("service") != service: return False
            if source and m.get("source") != source: return False
            if domain and m.get("domain") != domain: return False
            if severity and m.get("severity") != severity: return False
            if q_lower and q_lower not in f"{m.get('event_id', '')} {m.get('service', '')} {m.get('reason', '')}".lower(): return False
            return predicate is None or predicate(m)
        results, zset_exhausted, last_scanned = await self._scan_report_index(
            limit_needed=limit + 1, max_score=max_score, min_score=start_time if start_time is not None else "-inf",
            cursor_score=cursor_score, cursor_event_id=cursor_event_id, withscores=True, match_fn=_match,
        )
        if self._cold_reports_enabled():
            before_score, before_id = cursor_score, cursor_event_id
            if end_time is not None and (cursor_score is None or end_time < cursor_score):
                # Inclusive end bound as a strict keyset bound: score < nextafter(end) <=> score <= end.
                before_score, before_id = math.nextafter(end_time, math.inf), None
            union = await self._union_report_page(
                redis_results=results, zset_exhausted=zset_exhausted, last_scanned=last_scanned,
                offset=0, limit=limit, before_score=before_score, before_id=before_id,
                min_score=start_time, max_score=end_time, match_fn=_match, service=service,
                tenant=tenant,
            )
            if union is not None:
                return union
        if len(results) > limit:
            page = results[:limit]; last = page[-1]
            return {"items": page, "next_cursor": f"{last['indexed_at']}:{last['event_id']}", "has_more": True}
        if not zset_exhausted and last_scanned is not None:
            l_eid, l_score = last_scanned
            if results and results[-1].get("event_id") == l_eid:
                return {"items": results, "next_cursor": f"{l_score}:{l_eid}", "has_more": True}
            return {"items": results, "next_cursor": f"{l_score}:", "has_more": True}
        return {"items": results, "next_cursor": None, "has_more": False}

    async def get_report(self, event_id: str) -> Optional[dict]:
        """Get a persisted report by event ID (full content including markdown).

        Falls back to the cold report archive (ARCHIVE_READ_ENABLED + repo wired) so
        union-listed archived reports stay openable; archive outages read as a miss.
        """
        raw = await self.redis.get(f"{self.REPORT_PREFIX}{event_id}")
        if raw:
            return json.loads(raw)
        if not self._cold_reports_enabled():
            return None
        try:
            return await self._report_archive_repo.get_report(event_id)
        except Exception as exc:
            logger.warning("archive get_report unavailable for %s: %s", event_id, exc)
            return None

    def _cold_reports_enabled(self) -> bool:
        return getattr(self, "_report_archive_repo", None) is not None and self._archive_read_enabled()

    @staticmethod
    def _report_key(meta: dict) -> tuple[float, str]:
        return float(meta.get("indexed_at") or 0.0), str(meta.get("event_id") or "")

    async def _union_report_page(
        self, *, redis_results: list[dict], zset_exhausted: bool,
        last_scanned: Optional[tuple[str, float]], offset: int, limit: int,
        before_score: Optional[float], before_id: Optional[str], min_score: Optional[float],
        max_score: Optional[float], match_fn: Callable[[dict], bool], service: Optional[str],
        tenant: Any = None,
    ) -> Optional[dict]:
        """Merge the Redis page with the cold report archive under one keyset frontier.

        Order is (score DESC, event_id DESC) -- Python str order == COLLATE "C". Each
        non-exhausted source contributes its last key; only rows >= max(frontiers) are
        complete across BOTH tiers, so rows below it are deferred to the next page (zero
        skips/duplicates). Returns None on archive failure (caller serves Redis-only).
        """
        need = offset + limit + 1
        try:
            with bulk_read_scope():  # NEW-2: list 57014 must not trip the point-lookup breaker
                rows = await self._report_archive_repo.list_report_meta(
                    limit=need, before_score=before_score, before_id=before_id, service=service,
                    **({"tenant": tenant} if tenant is not None else {}),
                )
        except Exception as exc:
            logger.warning("archive list_report_meta unavailable, serving Redis-only page: %s", exc)
            return None
        merged: dict[str, dict] = {str(m.get("event_id") or ""): m for m in redis_results}
        pg_exhausted, pg_last = len(rows) < need, None
        for row in rows:
            meta = {k: v for k, v in row.items() if k not in ("markdown", "indexed_score")}
            score = float(row.get("indexed_score", meta.get("indexed_at") or 0.0))
            meta["indexed_at"] = score
            eid = str(meta.get("event_id") or row.get("id") or "")
            pg_last = (score, eid)
            if min_score is not None and score < min_score:
                pg_exhausted = True
                break
            if max_score is not None and score > max_score:
                continue
            if eid and eid not in merged and match_fn(meta):
                merged[eid] = meta
        frontiers = []
        if not zset_exhausted and last_scanned is not None:
            frontiers.append((float(last_scanned[1]), str(last_scanned[0])))
        if not pg_exhausted and pg_last is not None:
            frontiers.append(pg_last)
        frontier = max(frontiers) if frontiers else None
        items = sorted(
            (m for m in merged.values() if frontier is None or self._report_key(m) >= frontier),
            key=self._report_key, reverse=True,
        )
        if len(items) > offset + limit and limit > 0:
            page = items[offset: offset + limit]
            last_score, last_eid = self._report_key(page[-1])
            return {"items": page, "next_cursor": f"{last_score}:{last_eid}", "has_more": True}
        page = items[offset:]
        if frontier is not None:
            return {"items": page, "next_cursor": f"{frontier[0]}:{frontier[1]}", "has_more": True}
        return {"items": page, "next_cursor": None, "has_more": False}

    # =========================================================================
    # TimeKeeper (Scheduled Tasks)
    # =========================================================================

    TIMEKEEPER_SCHEDULES = "darwin:timekeeper:schedules"
    TIMEKEEPER_PENDING = "darwin:timekeeper:pending"
    TIMEKEEPER_USER_PREFIX = "darwin:timekeeper:user:"

    async def create_schedule(self, sched) -> str:
        """Persist a ScheduledEvent. HSET + ZADD + SADD user set."""
        key = self.TIMEKEEPER_SCHEDULES
        pending = self.TIMEKEEPER_PENDING
        user_key = f"{self.TIMEKEEPER_USER_PREFIX}{sched.created_by}"

        async with self.redis.pipeline(transaction=True) as pipe:
            await pipe.watch(key)
            pipe.multi()
            pipe.hset(key, sched.id, sched.model_dump_json())
            if sched.enabled:
                pipe.zadd(pending, {sched.id: sched.fire_at})
            pipe.sadd(user_key, sched.id)
            await pipe.execute()
        return sched.id

    async def get_schedule(self, sched_id: str):
        """Get a single ScheduledEvent by ID."""
        from ..models import ScheduledEvent
        raw = await self.redis.hget(self.TIMEKEEPER_SCHEDULES, sched_id)
        if not raw:
            return None
        return ScheduledEvent.model_validate_json(raw)

    async def list_schedules(self) -> list:
        """List all ScheduledEvents."""
        from ..models import ScheduledEvent
        all_raw = await self.redis.hgetall(self.TIMEKEEPER_SCHEDULES)
        return [ScheduledEvent.model_validate_json(v) for v in all_raw.values()]

    async def update_schedule(self, sched_id: str, updates: dict) -> bool:
        """Update fields on a schedule. Re-ZADD if fire_at changed."""
        raw = await self.redis.hget(self.TIMEKEEPER_SCHEDULES, sched_id)
        if not raw:
            return False
        data = json.loads(raw)
        data.update(updates)

        async with self.redis.pipeline(transaction=True) as pipe:
            await pipe.watch(self.TIMEKEEPER_SCHEDULES)
            pipe.multi()
            pipe.hset(self.TIMEKEEPER_SCHEDULES, sched_id, json.dumps(data))
            if "fire_at" in updates and data.get("enabled", True):
                pipe.zadd(self.TIMEKEEPER_PENDING, {sched_id: updates["fire_at"]})
            await pipe.execute()
        return True

    async def delete_schedule(self, sched_id: str, created_by: str) -> bool:
        """Delete a schedule. HDEL + ZREM + SREM user set."""
        async with self.redis.pipeline(transaction=True) as pipe:
            await pipe.watch(self.TIMEKEEPER_SCHEDULES)
            pipe.multi()
            pipe.hdel(self.TIMEKEEPER_SCHEDULES, sched_id)
            pipe.zrem(self.TIMEKEEPER_PENDING, sched_id)
            pipe.srem(f"{self.TIMEKEEPER_USER_PREFIX}{created_by}", sched_id)
            await pipe.execute()
        return True

    async def pop_due_schedule(self):
        """Atomically pop the next due schedule via ZPOPMIN.

        Returns (sched_id, ScheduledEvent) or None if nothing is due.
        """
        import time as _time
        from ..models import ScheduledEvent
        result = await self.redis.zpopmin(self.TIMEKEEPER_PENDING, count=1)
        if not result:
            return None
        sched_id_bytes, score = result[0]
        sched_id = sched_id_bytes if isinstance(sched_id_bytes, str) else sched_id_bytes.decode()
        if score > _time.time():
            await self.redis.zadd(self.TIMEKEEPER_PENDING, {sched_id: score})
            return None
        raw = await self.redis.hget(self.TIMEKEEPER_SCHEDULES, sched_id)
        if not raw:
            return None
        return (sched_id, ScheduledEvent.model_validate_json(raw))

    async def requeue_schedule(self, sched_id: str, score: float) -> None:
        """Re-ZADD a schedule on fire failure (fallback safety net)."""
        await self.redis.zadd(self.TIMEKEEPER_PENDING, {sched_id: score})

    async def advance_schedule(self, sched_id: str, next_fire_at: float) -> None:
        """Update fire_at in HASH and ZADD new score for recurring schedules."""
        import time as _time
        raw = await self.redis.hget(self.TIMEKEEPER_SCHEDULES, sched_id)
        if not raw:
            return
        data = json.loads(raw)
        data["fire_at"] = next_fire_at
        data["last_fired"] = _time.time()

        async with self.redis.pipeline(transaction=True) as pipe:
            await pipe.watch(self.TIMEKEEPER_SCHEDULES)
            pipe.multi()
            pipe.hset(self.TIMEKEEPER_SCHEDULES, sched_id, json.dumps(data))
            if data.get("enabled", True):
                pipe.zadd(self.TIMEKEEPER_PENDING, {sched_id: next_fire_at})
            await pipe.execute()

    async def toggle_schedule(self, sched_id: str, enabled: bool) -> bool:
        """Enable/disable a schedule. ZREM on pause, ZADD on resume."""
        raw = await self.redis.hget(self.TIMEKEEPER_SCHEDULES, sched_id)
        if not raw:
            return False
        data = json.loads(raw)
        data["enabled"] = enabled

        async with self.redis.pipeline(transaction=True) as pipe:
            await pipe.watch(self.TIMEKEEPER_SCHEDULES)
            pipe.multi()
            pipe.hset(self.TIMEKEEPER_SCHEDULES, sched_id, json.dumps(data))
            if enabled:
                pipe.zadd(self.TIMEKEEPER_PENDING, {sched_id: data["fire_at"]})
            else:
                pipe.zrem(self.TIMEKEEPER_PENDING, sched_id)
            await pipe.execute()
        return True

    async def count_user_schedules(self, email: str) -> int:
        """Count active schedules for a user."""
        return await self.redis.scard(f"{self.TIMEKEEPER_USER_PREFIX}{email}")

    # =========================================================================
    # Nightwatcher (Shift Consolidation Staging)
    # =========================================================================

    NIGHTWATCHER_PENDING = "darwin:nightwatcher:pending"
    NIGHTWATCHER_INFLIGHT = "darwin:nightwatcher:inflight"
    SHIFT_PREFIX = "darwin:nightwatcher:shift:"
    SHIFT_INDEX = "darwin:nightwatcher:shifts:index"
    SHIFT_TTL = 2_592_000   # 30 days
    INFLIGHT_TTL = 3_600    # 1h safety net

    async def stage_escalation(self, data) -> None:
        """Stage an escalation for Nightwatcher consolidation. ZADD to pending ZSET."""
        payload = data.model_dump_json()
        await self.redis.zadd(self.NIGHTWATCHER_PENDING, {payload: data.staged_at})
        logger.info("Nightwatcher: staged escalation %s (service=%s)", data.event_id, data.service)

    async def lease_pending_escalations(self, before_ts: float, limit: int = 25) -> tuple[list, list[str]]:
        """Atomically lease pending escalations up to limit: move from pending ZSET to inflight SET.

        Returns (parsed_escalations, raw_json_members) tuple. The raw JSON strings
        are needed for commit_inflight() and requeue -- the inflight SET stores
        the same JSON strings as the ZSET members.
        """
        import redis.exceptions as _rexc
        from ..models import StagedEscalation

        while True:
            try:
                async with self.redis.pipeline(transaction=True) as pipe:
                    await pipe.watch(self.NIGHTWATCHER_PENDING)
                    members = await pipe.zrangebyscore(
                        self.NIGHTWATCHER_PENDING, "-inf", before_ts, start=0, num=limit
                    )
                    if not members:
                        await pipe.reset()
                        return [], []
                    json_members = [m if isinstance(m, str) else m.decode() for m in members]
                    pipe.multi()
                    for jm in json_members:
                        pipe.zrem(self.NIGHTWATCHER_PENDING, jm)
                        pipe.sadd(self.NIGHTWATCHER_INFLIGHT, jm)
                    pipe.expire(self.NIGHTWATCHER_INFLIGHT, self.INFLIGHT_TTL)
                    await pipe.execute()
                    break
            except _rexc.WatchError:
                logger.info("Nightwatcher: lease WatchError, retrying")
                continue

        escalations = [StagedEscalation.model_validate_json(jm) for jm in json_members]
        logger.info("Nightwatcher: leased %d escalations (inflight TTL=%ds)", len(escalations), self.INFLIGHT_TTL)
        return escalations, json_members

    async def refresh_inflight_ttl(self) -> bool:
        """Refresh the TTL on the inflight SET to prevent silent expiration during multi-batch sweeps.

        Returns True if the timeout was set/extended, False if the key does not exist.
        """
        res = await self.redis.expire(self.NIGHTWATCHER_INFLIGHT, self.INFLIGHT_TTL)
        logger.debug("Nightwatcher: refreshed inflight TTL=%ds (result=%s)", self.INFLIGHT_TTL, res)
        return bool(res)

    async def commit_inflight(self, json_members: list[str]) -> None:
        """Remove committed items from inflight SET after successful persist."""
        if not json_members:
            return
        await self.redis.srem(self.NIGHTWATCHER_INFLIGHT, *json_members)
        logger.info("Nightwatcher: committed %d inflight items", len(json_members))

    async def requeue_inflight(self) -> int:
        """On startup: recover inflight items from a prior crash back to pending.

        Reads all members from inflight SET, re-ZADDs to pending with
        original staged_at timestamps, then DELetes the inflight SET.
        Returns the number of requeued items.
        """
        import json as _json
        members = await self.redis.smembers(self.NIGHTWATCHER_INFLIGHT)
        if not members:
            return 0
        json_members = [m if isinstance(m, str) else m.decode() for m in members]
        mapping: dict[str, float] = {}
        for jm in json_members:
            try:
                data = _json.loads(jm)
                mapping[jm] = data.get("staged_at", 0.0)
            except Exception:
                logger.warning("Nightwatcher: skipping corrupt inflight member: %s", jm[:100])
        if mapping:
            await self.redis.zadd(self.NIGHTWATCHER_PENDING, mapping)
        await self.redis.delete(self.NIGHTWATCHER_INFLIGHT)
        logger.warning("Nightwatcher: requeued %d inflight items from prior crash", len(mapping))
        return len(mapping)

    async def has_staged_escalation(self, event_id: str) -> bool:
        """True if event_id has an escalation still pending or in flight for Nightwatcher.

        Scans the pending ZSET and inflight SET (both bounded by the shift window / 1h
        inflight TTL). Corrupt members are skipped. Raises on Redis errors so callers can
        fail closed.
        """
        import json as _json
        members = list(await self.redis.zrange(self.NIGHTWATCHER_PENDING, 0, -1))
        members.extend(await self.redis.smembers(self.NIGHTWATCHER_INFLIGHT))
        for m in members:
            try:
                raw = m if isinstance(m, str) else m.decode()
                if _json.loads(raw).get("event_id") == event_id:
                    return True
            except Exception:
                continue
        return False

    async def count_pending_escalations(self) -> int:
        """Count pending escalations waiting for next sweep."""
        return await self.redis.zcard(self.NIGHTWATCHER_PENDING)

    async def restage_orphans(self, json_members: list[str]) -> int:
        """Re-stage orphan escalations back to pending ZSET for next sweep and clear inflight.

        Every member in json_members is removed from inflight (prevents zombie leaks).
        Members that parse are re-ZADDed with their original staged_at (a missing/null
        staged_at falls back to now; an explicit 0.0 is preserved). Corrupt members are
        dropped and counted separately in the log. Returns the number restaged.
        """
        import json as _json
        if not json_members:
            return 0
        valid_items: list[tuple[str, float]] = []
        corrupt = 0
        now = time.time()
        for jm in json_members:
            try:
                data = _json.loads(jm)
                raw_ts = data.get("staged_at")
                staged_at = float(raw_ts) if raw_ts is not None else now
                valid_items.append((jm, staged_at))
            except Exception:
                corrupt += 1
                logger.warning("Nightwatcher: corrupt orphan dropped from restage: %s", str(jm)[:100])

        async with self.redis.pipeline(transaction=True) as pipe:
            for jm, staged_at in valid_items:
                pipe.zadd(self.NIGHTWATCHER_PENDING, {jm: staged_at})
            # Always clear all leased members from inflight to prevent zombie leaks
            pipe.srem(self.NIGHTWATCHER_INFLIGHT, *json_members)
            await pipe.execute()

        logger.warning(
            "Nightwatcher: restaged %d orphan escalations, dropped %d corrupt, cleared %d from inflight",
            len(valid_items), corrupt, len(json_members)
        )
        return len(valid_items)

    async def persist_shift_report(self, report) -> None:
        """Persist a ShiftReport for the Shifts UI. SET + ZADD index."""
        key = f"{self.SHIFT_PREFIX}{report.shift_date}:{report.window}"
        await self.redis.set(key, report.model_dump_json(), ex=self.SHIFT_TTL)
        await self.redis.zadd(self.SHIFT_INDEX, {f"{report.shift_date}:{report.window}": report.started_at or time.time()})
        logger.info("Nightwatcher: persisted shift report %s:%s (status=%s)", report.shift_date, report.window, report.status)

    async def get_shift_report(self, date: str, window: str):
        """Get a persisted ShiftReport by date and window."""
        from ..models import ShiftReport
        raw = await self.redis.get(f"{self.SHIFT_PREFIX}{date}:{window}")
        if not raw:
            return None
        return ShiftReport.model_validate_json(raw)

    async def list_shift_reports(self, from_ts: float, to_ts: float) -> list[dict]:
        """List shift report metadata for a time range. ZRANGEBYSCORE + MGET."""
        import json as _json
        keys = await self.redis.zrangebyscore(self.SHIFT_INDEX, from_ts, to_ts)
        if not keys:
            return []
        decoded = [k if isinstance(k, str) else k.decode() for k in keys]
        full_keys = [f"{self.SHIFT_PREFIX}{k}" for k in decoded]
        raw_reports = await self.redis.mget(full_keys)
        results = []
        for raw in raw_reports:
            if not raw:
                continue
            data = _json.loads(raw)
            metrics = data.get("metrics", {})
            results.append({
                "shift_date": data.get("shift_date", ""),
                "window": data.get("window", ""),
                "status": data.get("status", ""),
                "escalation_count": len(data.get("manifest", [])),
                "incident_count": len(data.get("incidents", [])),
                "noise_reduction_pct": metrics.get("noise_reduction_pct", 0),
                "failed_cluster_count": metrics.get("failed_cluster_count", 0),
            })
        results.sort(key=lambda r: r["shift_date"], reverse=True)
        return results

    # =========================================================================
    # Shared Pending-Queue Primitives (ZSET + metadata HASH)
    #
    # Backs both the Aligner and Jenkins dwell queues below. Each queue owns its own
    # ZSET/HASH key pair but shares this read/write logic to avoid drift between them.
    # =========================================================================

    async def _stage_pending_signal(self, zset_key: str, meta_key: str, key: str, metadata: dict) -> None:
        """Stage a signal into a dwell queue.

        ZADD NX preserves first_seen timestamp (dwell correctness).
        HSET overwrites metadata with latest values.
        """
        pipe = self.redis.pipeline()
        pipe.zadd(zset_key, {key: time.time()}, nx=True)
        pipe.hset(meta_key, key, json.dumps(metadata))
        await pipe.execute()

    async def _drain_pending(self, zset_key: str, dwell_seconds: float) -> list[str]:
        """Return pending keys that have dwelled longer than threshold."""
        cutoff = time.time() - dwell_seconds
        return await self.redis.zrangebyscore(zset_key, 0, cutoff)

    async def _commit_pending_signal(self, zset_key: str, meta_key: str, key: str) -> None:
        """Remove a pending signal after event creation or self-resolution."""
        pipe = self.redis.pipeline()
        pipe.zrem(zset_key, key)
        pipe.hdel(meta_key, key)
        await pipe.execute()

    async def _restage_pending_signal(self, zset_key: str, meta_key: str, key: str, metadata: dict) -> None:
        """Re-stage a suppressed signal with fresh dwell timestamp.

        ZREM + ZADD (no NX) resets the dwell clock.
        """
        pipe = self.redis.pipeline()
        pipe.zrem(zset_key, key)
        pipe.zadd(zset_key, {key: time.time()})
        pipe.hset(meta_key, key, json.dumps(metadata))
        await pipe.execute()

    async def _count_pending(self, zset_key: str) -> int:
        """Count of pending signals in the dwell queue."""
        return await self.redis.zcard(zset_key)

    # =========================================================================
    # Aligner Pending Queue (ZSET + metadata HASH)
    # =========================================================================

    ALIGNER_PENDING = "darwin:aligner:pending"
    ALIGNER_PENDING_META = "darwin:aligner:pending:meta"

    async def stage_aligner_signal(self, key: str, metadata: dict) -> None:
        """Stage an anomaly signal into the pending dwell queue."""
        await self._stage_pending_signal(self.ALIGNER_PENDING, self.ALIGNER_PENDING_META, key, metadata)

    async def drain_aligner_pending(self, dwell_seconds: float) -> list[str]:
        """Return pending keys that have dwelled longer than threshold."""
        return await self._drain_pending(self.ALIGNER_PENDING, dwell_seconds)

    async def commit_aligner_signal(self, key: str) -> None:
        """Remove a pending signal after event creation or self-resolution."""
        await self._commit_pending_signal(self.ALIGNER_PENDING, self.ALIGNER_PENDING_META, key)

    remove_aligner_pending = commit_aligner_signal  # semantic alias for recovery path

    async def count_aligner_pending(self) -> int:
        """Count of pending anomalies in the dwell queue."""
        return await self._count_pending(self.ALIGNER_PENDING)

    async def restage_aligner_signal(self, key: str, metadata: dict) -> None:
        """Re-stage a suppressed signal with fresh dwell timestamp.

        Used when _trigger_architect returns suppressed_cooldown or suppressed_escalation.
        """
        await self._restage_pending_signal(self.ALIGNER_PENDING, self.ALIGNER_PENDING_META, key, metadata)

    # =========================================================================
    # Jenkins CI Pending Queue (ZSET + metadata HASH)
    # =========================================================================

    JENKINS_PENDING = "darwin:jenkins:pending"
    JENKINS_PENDING_META = "darwin:jenkins:pending:meta"

    async def stage_jenkins_signal(self, key: str, metadata: dict) -> None:
        """Stage a CI gating signal into the Jenkins pending dwell queue.

        Key format: {category}:{job_name}|{version}
        """
        await self._stage_pending_signal(self.JENKINS_PENDING, self.JENKINS_PENDING_META, key, metadata)

    async def drain_jenkins_pending(self, dwell_seconds: float) -> list[str]:
        """Return pending keys that have dwelled longer than threshold."""
        return await self._drain_pending(self.JENKINS_PENDING, dwell_seconds)

    async def commit_jenkins_signal(self, key: str) -> None:
        """Remove a pending signal after event creation or self-resolution."""
        await self._commit_pending_signal(self.JENKINS_PENDING, self.JENKINS_PENDING_META, key)

    async def restage_jenkins_signal(self, key: str, metadata: dict) -> None:
        """Re-stage a suppressed signal with fresh dwell timestamp."""
        await self._restage_pending_signal(self.JENKINS_PENDING, self.JENKINS_PENDING_META, key, metadata)

    async def count_jenkins_pending(self) -> int:
        """Count of pending CI gating signals in the dwell queue."""
        return await self._count_pending(self.JENKINS_PENDING)

    # =========================================================================
    # Jenkins Duplicate Prevention (last_alerted_build)
    # =========================================================================
    _JENKINS_LAST_ALERT_PREFIX = "darwin:jenkins:last_alert:"
    _JENKINS_LAST_ALERT_TTL = 604800  # 7 days
    _JENKINS_LAST_OUTAGE_PREFIX = "darwin:jenkins:last_outage:"

    async def get_jenkins_last_alerted_build(self, job_name: str) -> int:
        """Return the last alerted build_number for a Jenkins job, or 0 if missing/corrupt."""
        val = await self.redis.get(f"{self._JENKINS_LAST_ALERT_PREFIX}{job_name}")
        try:
            return int(val.decode("utf-8", errors="replace")) if isinstance(val, bytes) else int(val)
        except (TypeError, ValueError):
            return 0

    async def set_jenkins_last_alerted_build(
        self, job_name: str, build_number: int,
    ) -> None:
        """Record *build_number* as the last alerted build for *job_name*.

        Only writes if *build_number* exceeds the currently stored value
        (monotonic-increase guard). 7-day TTL auto-expires stale entries.
        Uses a Lua script for atomicity.
        """
        key = f"{self._JENKINS_LAST_ALERT_PREFIX}{job_name}"
        try:
            await self._set_max_script(keys=[key], args=[str(build_number), str(self._JENKINS_LAST_ALERT_TTL)])
        except Exception as e:
            logger.warning("Failed to set last_alerted_build for %s: %s", job_name, e)

    async def get_jenkins_last_outage_fingerprint(self, view: str) -> str | None:
        """Return the last recorded outage fingerprint for a Jenkins view, or None."""
        try:
            val = await self.redis.get(f"{self._JENKINS_LAST_OUTAGE_PREFIX}{view}")
            if val is None:
                return None
            return val.decode("utf-8", errors="replace") if isinstance(val, bytes) else str(val)
        except Exception as e:
            logger.warning("Failed to get last_outage_fingerprint for %s: %s", view, e)
            return None

    async def set_jenkins_last_outage_fingerprint(self, view: str, fingerprint: str) -> None:
        """Record the outage fingerprint for a Jenkins view with standard alert TTL."""
        try:
            await self.redis.set(f"{self._JENKINS_LAST_OUTAGE_PREFIX}{view}", fingerprint, ex=self._JENKINS_LAST_ALERT_TTL)
        except Exception as e:
            logger.warning("Failed to set last_outage_fingerprint for %s: %s", view, e)

    async def clear_jenkins_last_outage_fingerprint(self, view: str) -> None:
        """Clear the recorded outage fingerprint for a Jenkins view upon recovery."""
        try:
            await self.redis.delete(f"{self._JENKINS_LAST_OUTAGE_PREFIX}{view}")
        except Exception as e:
            logger.warning("Failed to clear last_outage_fingerprint for %s: %s", view, e)

    # =========================================================================
    # Observations (FRIDAY numeric series -- event-scoped + global timeline)
    # =========================================================================
    # Event key:  darwin:event:{id}:obs:{name}  ZSET (archive, cleaned on close)
    # Global key: darwin:obs:{name}             ZSET (7-day rolling window)
    # Index key:  darwin:obs:_index             SET  (all observation names)
    # Member format (both): {iso}:{value}:{unit}:{phase}:{event_id}:{service}
    # ZADD is atomic; no WATCH needed.

    OBS_KEY_PREFIX = "darwin:event:"
    OBS_KEY_INFIX = ":obs:"
    OBS_GLOBAL_PREFIX = "darwin:obs:"
    OBS_INDEX_KEY = "darwin:obs:_index"
    OBS_RETENTION_SECONDS = 604800  # 7 days

    # Single source of truth for observation series name validation. Served to the
    # frontend via list_observations()["name_pattern"] so ObservationCard.tsx never
    # hand-duplicates this rule out of sync with the backend.
    OBS_NAME_PATTERN = r'^[a-z][a-z0-9_]{1,63}$'

    # Single source of truth for the "series per report" cap. Consumed by
    # ReportRequest.series_names (max_length), observations_reporter's selection slice,
    # and served to the frontend via list_observations()["max_report_series"] so
    # InsightsPage.tsx/ObservationCard.tsx never hand-duplicate this number.
    OBS_MAX_REPORT_SERIES = 10

    async def record_observation(
        self, event_id: str, name: str, value: float, unit: str, brain_phase: str = "",
        reason: str = "",
    ) -> dict:
        """Record a numeric observation to both event-scoped and global timelines.

        Uses pipe '|' separator in member format to avoid collision with ISO timestamp colons.
        Reason is URL-encoded to avoid pipe conflicts.
        """
        from urllib.parse import quote as url_quote

        now = time.time()
        event = await self.get_event(event_id)
        if not brain_phase and event:
            brain_phase = _resolve_phase(event.brain_phase)

        service = ""
        if event:
            service = getattr(event, "service", "") or ""

        from ..iam.authz_tenancy import infer_tenant_stamp
        from ..iam.runtime import is_tenancy_enforced
        stamp = infer_tenant_stamp(event) if event is not None else None
        skip_global = is_tenancy_enforced() and (event is None or stamp.workspace_scope == "private")
        ws_id = stamp.workspace_id if stamp is not None else "global"
        safe_unit, safe_phase = (unit or "").replace("|", "/"), (brain_phase or "").replace("|", "/")
        safe_eid, safe_svc = (event_id or "").replace("|", "/"), (service or "").replace("|", "/")
        reason_encoded = url_quote(reason, safe="") if reason else ""
        iso = datetime.utcfromtimestamp(now).strftime("%Y-%m-%dT%H:%M:%SZ")
        member = f"{iso}|{value}|{safe_unit}|{safe_phase}|{safe_eid}|{safe_svc}|{reason_encoded}"
        if not skip_global: member = f"{member}|{ws_id}"
        event_key, global_key = f"{self.OBS_KEY_PREFIX}{event_id}{self.OBS_KEY_INFIX}{name}", f"{self.OBS_GLOBAL_PREFIX}{name}"
        names_key = f"{self.OBS_KEY_PREFIX}{event_id}{self.OBS_NAMES_SUFFIX}"
        pipe = self.redis.pipeline(transaction=False)
        pipe.zadd(event_key, {member: now})
        # Unconditional per-event names index (private + global events) so readers never SCAN.
        pipe.sadd(names_key, name)
        pipe.expire(names_key, self.OBS_NAMES_TTL_SECONDS)
        pipe.expire(event_key, self.OBS_NAMES_TTL_SECONDS)
        if not skip_global:
            pipe.zadd(global_key, {member: now})
            pipe.sadd(self.OBS_INDEX_KEY, name)
            pipe.zremrangebyscore(global_key, "-inf", now - self.OBS_RETENTION_SECONDS)
        results = await pipe.execute()
        count = await self.redis.zcard(event_key)

        event_opened = ""
        event_age_minutes = 0.0
        if event and event.event:
            created = event.event.timeDate
            if created:
                event_opened = created
                try:
                    from datetime import datetime as _dt
                    opened_ts = _dt.fromisoformat(created.replace("Z", "+00:00")).timestamp()
                    event_age_minutes = round((now - opened_ts) / 60, 1)
                except (ValueError, TypeError, AttributeError):
                    pass

        res = {"recorded": True, "name": name, "value": value, "unit": safe_unit, "count": count, "recorded_at": iso, "event_age_minutes": event_age_minutes}
        if skip_global: res["skipped_global"] = True
        return res

    async def list_observations(
        self,
        event_id: str | None = None,
        service: str | None = None,
        name: str | None = None,
        *,
        point_pred: Callable[[dict], bool] | None = None,
    ) -> dict:
        """List observation series with temporal stats.

        Modes:
        - event_id set: read event-scoped keys (existing behaviour for archive/drill-down)
        - event_id None: read global timeline (darwin:obs:{name}), 7-day window
        Filters: service, name narrow the results post-read.
        """
        now = time.time()

        if event_id:
            keys_map = await self.obs_keys_for_event(event_id, name)
        else:
            keys_map = await self._obs_keys_global(name)

        event_opened = ""
        event_age_minutes = 0.0
        if event_id:
            event = await self.get_event(event_id)
            if event and event.event:
                created = event.event.timeDate
                if created:
                    event_opened = created
                    try:
                        from datetime import datetime as _dt
                        opened_ts = _dt.fromisoformat(created.replace("Z", "+00:00")).timestamp()
                        event_age_minutes = round((now - opened_ts) / 60, 1)
                    except (ValueError, TypeError, AttributeError):
                        pass

        cutoff = now - self.OBS_RETENTION_SECONDS if not event_id else 0
        series_list = []
        for obs_name, redis_key in sorted(keys_map.items()):
            min_score = cutoff if cutoff else "-inf"
            members = await self.redis.zrangebyscore(redis_key, min_score, "+inf", withscores=True)
            if not members:
                continue

            points = []
            for raw_member, score in members:
                m = raw_member if isinstance(raw_member, str) else raw_member.decode()
                pt = self._parse_obs_member(m, score)
                if service and pt.get("service", "") != service: continue
                if not event_id and point_pred is not None and not point_pred(pt): continue
                if event_id and not pt.get("event_id"): pt["event_id"] = event_id
                points.append(pt)

            if not points:
                continue

            values = [p["value"] for p in points]
            first_at = points[0]["timestamp"]
            last_at = points[-1]["timestamp"]
            span_minutes = round((points[-1]["epoch"] - points[0]["epoch"]) / 60, 1) if len(points) > 1 else 0.0

            trend = "stable"
            if len(values) >= 2:
                first_half = sum(values[:len(values) // 2]) / max(len(values) // 2, 1)
                second_half = sum(values[len(values) // 2:]) / max(len(values) - len(values) // 2, 1)
                if second_half > first_half * 1.1:
                    trend = "rising"
                elif second_half < first_half * 0.9:
                    trend = "falling"

            series_list.append({
                "name": obs_name,
                "count": len(points),
                "min": min(values),
                "max": max(values),
                "latest_value": values[-1],
                "unit": points[-1]["unit"],
                "first_at": first_at,
                "last_at": last_at,
                "span_minutes": span_minutes,
                "trend": trend,
                "points": points,
            })

        return {
            "event_id": event_id or "",
            "event_opened": event_opened,
            "event_age_minutes": event_age_minutes,
            "observations": series_list,
            "name_pattern": self.OBS_NAME_PATTERN,
            "max_report_series": self.OBS_MAX_REPORT_SERIES,
        }

    async def obs_keys_for_event(self, event_id: str, name: str | None = None) -> dict[str, str]:
        """Return {obs_name: redis_key} for event-scoped observation keys."""
        if not is_valid_event_id(event_id):
            return {}
        prefix = f"{self.OBS_KEY_PREFIX}{event_id}{self.OBS_KEY_INFIX}"
        if name:
            return {name: f"{prefix}{name}"}
        raw_names = await self.redis.smembers(f"{self.OBS_KEY_PREFIX}{event_id}{self.OBS_NAMES_SUFFIX}")
        if raw_names:
            names = sorted(n if isinstance(n, str) else n.decode() for n in raw_names)
            return {n: f"{prefix}{n}" for n in names}
        # Legacy fallback: events whose obs predate the :obs:_names index (bounded SCAN).
        result: dict[str, str] = {}
        async for key in self.redis.scan_iter(match=f"{prefix}*", count=100):
            k = key if isinstance(key, str) else key.decode()
            if k.endswith(self.OBS_NAMES_SUFFIX):
                continue
            obs_name = k.split(self.OBS_KEY_INFIX, 1)[1] if self.OBS_KEY_INFIX in k else k
            result[obs_name] = k
        return result

    _obs_keys_for_event = obs_keys_for_event

    async def _obs_keys_global(self, name: str | None = None) -> dict[str, str]:
        """Return {obs_name: redis_key} from the global observation index."""
        if name:
            return {name: f"{self.OBS_GLOBAL_PREFIX}{name}"}
        raw_names = await self.redis.smembers(self.OBS_INDEX_KEY)
        result: dict[str, str] = {}
        for n in raw_names:
            n_str = n if isinstance(n, str) else n.decode()
            result[n_str] = f"{self.OBS_GLOBAL_PREFIX}{n_str}"
        return result

    _OBS_RESERVED_NAMES = frozenset({"_index"})

    _OBS_NAME_RE = re.compile(OBS_NAME_PATTERN)

    @classmethod
    def validate_obs_name(cls, name: str) -> str:
        """Validate observation series name. Raises ValueError if invalid."""
        if name in cls._OBS_RESERVED_NAMES:
            raise ValueError(f"Reserved observation name: '{name}'")
        if not cls._OBS_NAME_RE.match(name):
            raise ValueError(
                f"Invalid observation name: must match {cls.OBS_NAME_PATTERN}"
            )
        return name

    async def delete_observation(self, name: str) -> bool:
        """Delete a global observation series. Returns True if existed."""
        if name in self._OBS_RESERVED_NAMES:
            return False
        key = f"{self.OBS_GLOBAL_PREFIX}{name}"
        pipe = self.redis.pipeline()
        pipe.delete(key)
        pipe.srem(self.OBS_INDEX_KEY, name)
        results = await pipe.execute()
        return results[0] > 0

    async def rename_observation(self, old_name: str, new_name: str) -> bool:
        """Atomically rename a global observation series via Lua script.

        Returns True on success. Raises ValueError on not-found or collision.
        """
        if old_name in self._OBS_RESERVED_NAMES or new_name in self._OBS_RESERVED_NAMES:
            raise ValueError(f"Observation '{old_name}' not found")
        result = await self._rename_obs_script(
            keys=[
                f"{self.OBS_GLOBAL_PREFIX}{old_name}",
                f"{self.OBS_GLOBAL_PREFIX}{new_name}",
                self.OBS_INDEX_KEY,
            ],
            args=[old_name, new_name],
        )
        if result == 0:
            raise ValueError(f"Observation '{old_name}' not found")
        if result == -1:
            raise ValueError(f"Observation '{new_name}' already exists")
        return True

    @staticmethod
    def _parse_obs_member(m: str, score: float) -> dict:
        """Parse observation member. Pipe-separated (new) or colon-separated (legacy).

        New format (pipe): {iso}|{value}|{unit}|{phase}|{event_id}|{service}|{reason_encoded}
        Legacy format (colon): {iso}:{value}:{unit}:{phase}:{event_id}:{service}
        """
        from urllib.parse import unquote as url_unquote

        if "|" in m:
            segs = m.split("|")
            ts_str = segs[0] if len(segs) > 0 else ""
            val_str = segs[1] if len(segs) > 1 else "0"
            u = segs[2] if len(segs) > 2 else ""
            ph = segs[3] if len(segs) > 3 else ""
            eid = segs[4] if len(segs) > 4 else ""
            svc = segs[5] if len(segs) > 5 else ""
            reason_enc = segs[6] if len(segs) > 6 else ""
            reason = url_unquote(reason_enc) if reason_enc else ""
            ws_id = segs[7] if len(segs) > 7 and segs[7] else "global"
        else:
            # Legacy colon format. Count colons to determine field count:
            # 4-field (legacy): {iso}:{val}:{unit}:{phase} — 5 colons (2 in timestamp + 3 separators)
            # 6-field: {iso}:{val}:{unit}:{phase}:{eid}:{svc} — 7 colons (2 in timestamp + 5 separators)
            # 7-field (broken, briefly deployed): adds :reason — 8+ colons
            colon_count = m.count(":")
            if colon_count >= 7:
                # 6-field format: rsplit by 5 to preserve timestamp colons
                segs = m.rsplit(":", 5)
                ts_str, val_str, u, ph, eid, svc = segs
            elif colon_count >= 5:
                # 4-field with timestamp: rsplit by 3
                segs = m.rsplit(":", 3)
                ts_str, val_str, u, ph = segs
                eid, svc = "", ""
            else:
                ts_str, val_str, u, ph = m, "0", "", ""
                eid, svc = "", ""
            reason = ""
            ws_id = "global"

        try:
            v = float(val_str)
        except ValueError:
            v = 0.0
        result = {
            "timestamp": ts_str, "epoch": score, "value": v,
            "unit": u, "phase": ph, "event_id": eid, "service": svc, "workspace_id": ws_id,
        }
        if reason:
            result["reason"] = reason
        return result

    async def get_observation_summary(self, event_id: str) -> Optional[dict]:
        """Compact observation summary for Archivist archival. Returns None if no observations."""
        data = await self.list_observations(event_id)
        if not data["observations"]:
            return None

        now = time.time()
        from datetime import datetime as _dt
        day_of_week = _dt.utcfromtimestamp(now).strftime("%A")
        time_of_day_utc = _dt.utcfromtimestamp(now).strftime("%H:%M")

        series_summaries = []
        for s in data["observations"]:
            values = [p["value"] for p in s["points"]]
            mean_val = sum(values) / len(values) if values else 0
            series_summaries.append({
                "name": s["name"],
                "trend": s["trend"],
                "peak": s["max"],
                "mean": round(mean_val, 2),
                "points": s["count"],
                "unit": s["unit"],
                "first_at": s["first_at"],
                "last_at": s["last_at"],
                "span_minutes": s["span_minutes"],
            })

        return {
            "event_duration_minutes": data["event_age_minutes"],
            "day_of_week": day_of_week,
            "time_of_day_utc": time_of_day_utc,
            "series": series_summaries,
        }

    # =========================================================================
    # Field Notes Notebook (qualitative knowledge capture)
    # =========================================================================
    NOTEBOOK_KEY = "darwin:notebook"
    NOTEBOOK_DIGESTING_KEY = "darwin:notebook:digesting"
    NOTEBOOK_QUARANTINE_KEY = "darwin:notebook:quarantine"
    NOTEBOOK_RETRY_KEY = "darwin:notebook:digesting:retries"
    NOTEBOOK_TTL_SECONDS = 604800  # 7 days
    MAX_NOTES = 200
    MAX_DIGEST_RETRIES = 3
    VALID_CATEGORIES = frozenset({
        "env-quirk", "correction", "cross-event", "workflow", "convention",
    })

    async def take_note(
        self, event_id: str, content: str, category: str,
    ) -> dict:
        """Record a qualitative field note. Returns {note_id, count}."""
        content, note_id = content[:5000], str(uuid.uuid4())
        from ..iam.authz_tenancy import TenantStamp, infer_tenant_stamp
        ev = await self.get_event(event_id)
        stamp = infer_tenant_stamp(ev) if ev is not None else TenantStamp("global", None, "global", None)
        note = json.dumps({"note_id": note_id, "content": content, "category": category, "event_id": event_id, "workspace_scope": stamp.workspace_scope, "team_id": stamp.team_id, "workspace_id": stamp.workspace_id, "timestamp": datetime.utcnow().isoformat() + "Z"})
        pipe = self.redis.pipeline()
        pipe.hset(self.NOTEBOOK_KEY, note_id, note)
        pipe.expire(self.NOTEBOOK_KEY, self.NOTEBOOK_TTL_SECONDS)
        pipe.hlen(self.NOTEBOOK_KEY)
        results = await pipe.execute()
        count = results[2]

        if count > self.MAX_NOTES:
            all_notes = await self.redis.hgetall(self.NOTEBOOK_KEY)
            entries = []
            corrupt_ids = []
            for nid, raw in all_notes.items():
                nid_str = nid if isinstance(nid, str) else nid.decode()
                try:
                    entries.append((nid_str, json.loads(raw)))
                except (json.JSONDecodeError, TypeError):
                    corrupt_ids.append(nid_str)
            if corrupt_ids:
                await self.redis.hdel(self.NOTEBOOK_KEY, *corrupt_ids)
                count -= len(corrupt_ids)
            entries.sort(key=lambda x: x[1].get("timestamp", ""))
            excess = len(entries) - self.MAX_NOTES
            if excess > 0:
                to_remove = [p[0] for p in entries[:excess]]
                await self.redis.hdel(self.NOTEBOOK_KEY, *to_remove)
                count -= excess

        return {"note_id": note_id, "count": count}

    async def get_notes(self) -> list[dict]:
        """Return all notebook entries sorted by timestamp."""
        raw = await self.redis.hgetall(self.NOTEBOOK_KEY)
        notes = []
        for _, val in raw.items():
            v = val if isinstance(val, str) else val.decode()
            try:
                notes.append(json.loads(v))
            except (json.JSONDecodeError, TypeError):
                logger.warning("Corrupt notebook entry skipped")
                continue
        notes.sort(key=lambda n: n.get("timestamp", ""))
        return notes

    _UPDATE_NOTE_LUA = """
local raw = redis.call('HGET', KEYS[1], ARGV[1])
if not raw then return 0 end
local note = cjson.decode(raw)
if ARGV[2] ~= '' then note['content'] = ARGV[2] end
if ARGV[3] ~= '' then note['category'] = ARGV[3] end
redis.call('HSET', KEYS[1], ARGV[1], cjson.encode(note))
return 1
"""

    async def update_note(
        self, note_id: str, content: str | None = None, category: str | None = None,
    ) -> bool:
        """Atomically update a note's content and/or category via Lua. Returns False if not found."""
        result = await self.redis.eval(
            self._UPDATE_NOTE_LUA, 1, self.NOTEBOOK_KEY,
            note_id,
            content[:5000] if content is not None else "",
            category if category is not None else "",
        )
        return bool(result)

    async def delete_note(self, note_id: str) -> bool:
        """Delete a note. Returns False if not found."""
        removed = await self.redis.hdel(self.NOTEBOOK_KEY, note_id)
        return removed > 0

    async def drain_notes(self) -> list[dict]:
        """Atomically move notebook to digesting key via RENAMENX.

        Returns [] if source empty or target already exists (orphan batch).
        """
        try:
            renamed = await self.redis.renamenx(
                self.NOTEBOOK_KEY, self.NOTEBOOK_DIGESTING_KEY,
            )
        except ResponseError as e:
            if "no such key" in str(e).lower():
                return []
            raise
        if not renamed:
            logger.warning(
                "Notebook drain skipped: digesting key exists (orphan batch)",
            )
            return []
        return await self.get_drained_notes()

    async def has_drained_notes(self) -> bool:
        """Check if an orphan digesting batch exists."""
        return bool(await self.redis.exists(self.NOTEBOOK_DIGESTING_KEY))

    async def get_drained_notes(self) -> list[dict]:
        """Read the digesting batch without removing it."""
        raw = await self.redis.hgetall(self.NOTEBOOK_DIGESTING_KEY)
        notes = []
        for _, val in raw.items():
            v = val if isinstance(val, str) else val.decode()
            try:
                notes.append(json.loads(v))
            except (json.JSONDecodeError, TypeError):
                logger.warning("Corrupt digesting entry skipped")
                continue
        notes.sort(key=lambda n: n.get("timestamp", ""))
        return notes

    async def clear_drained_notes(self) -> None:
        """Delete the digesting key after successful digest."""
        pipe = self.redis.pipeline()
        pipe.delete(self.NOTEBOOK_DIGESTING_KEY)
        pipe.delete(self.NOTEBOOK_RETRY_KEY)
        await pipe.execute()

    async def quarantine_drained_notes(self) -> None:
        """Move failed digesting batch to timestamped quarantine key (no overwrite)."""
        ts = datetime.utcnow().strftime("%Y%m%dT%H%M%S")
        quarantine_key = f"{self.NOTEBOOK_QUARANTINE_KEY}:{ts}"
        try:
            await self.redis.rename(self.NOTEBOOK_DIGESTING_KEY, quarantine_key)
        except ResponseError:
            logger.warning("Quarantine rename failed (source missing?)")
        await self.redis.delete(self.NOTEBOOK_RETRY_KEY)
        await self.redis.expire(quarantine_key, self.NOTEBOOK_TTL_SECONDS)

    async def increment_digest_retries(self) -> int:
        """Increment and return the durable retry counter for the digesting batch."""
        pipe = self.redis.pipeline()
        pipe.incr(self.NOTEBOOK_RETRY_KEY)
        pipe.expire(self.NOTEBOOK_RETRY_KEY, self.NOTEBOOK_TTL_SECONDS)
        results = await pipe.execute()
        return results[0]

    # =========================================================================
    # Recently Closed Events (facade for route bypasses)
    # =========================================================================

    async def get_recently_closed_event_ids(
        self, limit: int = 50, since_seconds: int = 86400,
    ) -> list[str]:
        """Get closed event IDs within a time window (most recent first)."""
        now = time.time()
        return await self.redis.zrevrangebyscore(
            self.EVENT_CLOSED,
            max=now,
            min=now - since_seconds,
            start=0,
            num=limit,
        )

    async def get_all_closed_event_ids(self) -> list[str]:
        """Get all closed event IDs (oldest first). Used for bulk rebuild."""
        return await self.redis.zrange(self.EVENT_CLOSED, 0, -1)

    # =========================================================================
    # Cortex Shadow / Proposals / Handoff Reports (facade for route bypasses)
    # =========================================================================

    SHADOW_PREFIX = "darwin:cortex:shadow:"
    SHADOW_INDEX = "darwin:cortex:shadow:_index"
    HANDOFF_REPORTS_KEY = "darwin:cortex:handoff_reports"
    PROPOSALS_KEY = "darwin:cortex:proposals"
    PROPOSALS_DISMISSED_KEY = "darwin:cortex:proposals:dismissed"
    PROPOSALS_TTL_SECONDS = 30 * 86400

    async def get_shadow_event_ids(self) -> list[str]:
        """Get event IDs that have shadow intervention data."""
        raw = await self.redis.smembers(self.SHADOW_INDEX)
        return [m if isinstance(m, str) else m.decode() for m in raw]

    async def get_shadow_interventions(self, event_id: str, limit: int = 50) -> list[dict]:
        """Get shadow intervention entries for a specific event."""
        raw_items = await self.redis.lrange(f"{self.SHADOW_PREFIX}{event_id}", -limit, -1)
        entries = []
        for raw in raw_items:
            try:
                entry = json.loads(raw)
                entry["event_id"] = event_id
                entries.append(entry)
            except (json.JSONDecodeError, TypeError):
                continue
        return entries

    async def get_handoff_reports(self, limit: int = 100) -> list[dict]:
        """Get JARVIS session handoff reports."""
        raw = await self.redis.lrange(self.HANDOFF_REPORTS_KEY, -limit, -1)
        reports = []
        for entry in raw:
            try:
                reports.append(json.loads(entry))
            except (json.JSONDecodeError, TypeError):
                continue
        reports.sort(key=lambda r: r.get("timestamp", 0), reverse=True)
        return reports

    async def get_proposals(
        self, limit: int = 100, include_dismissed: bool = False,
    ) -> list[dict]:
        """Get JARVIS enhancement proposals, optionally including dismissed."""
        raw = await self.redis.lrange(self.PROPOSALS_KEY, -limit, -1)
        dismissed: set[str] = set()
        if not include_dismissed:
            dismissed = {
                m.decode() if isinstance(m, bytes) else m
                for m in await self.redis.smembers(self.PROPOSALS_DISMISSED_KEY)
            }
        proposals = []
        for entry in raw:
            try:
                p = json.loads(entry)
                ts_key = str(p.get("timestamp", ""))
                if ts_key in dismissed:
                    p["status"] = "dismissed"
                    if not include_dismissed:
                        continue
                proposals.append(p)
            except (json.JSONDecodeError, TypeError):
                continue
        proposals.sort(key=lambda r: r.get("timestamp", 0), reverse=True)
        return proposals

    async def dismiss_proposals(self, timestamps: list) -> int:
        """Mark proposals as dismissed by timestamp."""
        str_timestamps = [str(t) for t in timestamps]
        await self.redis.sadd(self.PROPOSALS_DISMISSED_KEY, *str_timestamps)
        await self.redis.expire(self.PROPOSALS_DISMISSED_KEY, self.PROPOSALS_TTL_SECONDS)
        return len(str_timestamps)

    # =========================================================================
    # Jira Mission State (facade for route bypasses)
    # =========================================================================

    JIRA_MISSION_PREFIX = "darwin:headhunter:jira:"
    JIRA_MISSION_DISMISSED_PREFIX = "darwin:headhunter:jira:dismissed:"

    async def get_jira_mission_state(self, issue_key: str) -> dict | None:
        """Load cached mission state dict for a Jira issue, or None if missing/invalid."""
        if not is_valid_jira_key(issue_key):
            raise ValueError("Invalid Jira issue key format")
        raw = await self.redis.get(f"{self.JIRA_MISSION_PREFIX}{issue_key}")
        if not raw:
            return None
        text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
        try:
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else None
        except (TypeError, ValueError):
            return None

    async def set_jira_mission_state(
        self, issue_key: str, state: dict, ttl_seconds: int = 604800,
    ) -> None:
        """Persist mission state dict for a Jira issue with TTL."""
        if not is_valid_jira_key(issue_key):
            raise ValueError("Invalid Jira issue key format")
        await self.redis.set(
            f"{self.JIRA_MISSION_PREFIX}{issue_key}",
            json.dumps(state),
            ex=max(1, int(ttl_seconds)),
        )

    async def cas_set_jira_mission_state(
        self,
        issue_key: str,
        expected_nonce: str | None,
        new_state: dict,
        *,
        forbid_phases: tuple[str, ...] = (),
        ignore_dismissed: bool = False,
        clear_dismissed: bool | None = None,
        ttl_seconds: int = 604800,
    ) -> bool:
        """Atomically write Jira mission state iff not dismissed (unless ignore_dismissed), not in forbid_phases, and op_nonce matches (WATCH/MULTI). Clears dismissed tombstone iff clear_dismissed (defaults to ignore_dismissed)."""
        if not is_valid_jira_key(issue_key):
            raise ValueError("Invalid Jira issue key format")
        state_key = f"{self.JIRA_MISSION_PREFIX}{issue_key}"
        dismissed_key = f"{self.JIRA_MISSION_DISMISSED_PREFIX}{issue_key}"
        payload = json.dumps(new_state)
        ttl = max(1, int(ttl_seconds))
        should_clear = ignore_dismissed if clear_dismissed is None else clear_dismissed
        async with self.redis.pipeline(transaction=True) as pipe:
            try:
                await pipe.watch(state_key, dismissed_key)
                if not ignore_dismissed and await pipe.exists(dismissed_key):
                    await pipe.unwatch()
                    return False
                raw = await pipe.get(state_key)
                current: dict | None = None
                if raw:
                    text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
                    try:
                        parsed = json.loads(text)
                        current = parsed if isinstance(parsed, dict) else None
                    except (TypeError, ValueError):
                        current = None
                if current is None:
                    if expected_nonce is not None:
                        await pipe.unwatch()
                        return False
                else:
                    if forbid_phases and current.get("phase") in forbid_phases:
                        await pipe.unwatch()
                        return False
                    if current.get("op_nonce") != expected_nonce:
                        await pipe.unwatch()
                        return False
                pipe.multi()
                pipe.set(state_key, payload, ex=ttl)
                if should_clear:
                    pipe.delete(dismissed_key)
                await pipe.execute()
                return True
            except WatchError:
                return False
            finally:
                try:
                    await pipe.reset()
                except Exception:
                    pass

    async def get_jira_mission_states(self, issue_keys: list[str]) -> dict[str, dict | None]:
        """Batch-load cached mission state dicts for Jira issues via MGET."""
        if not issue_keys:
            return {}
        result: dict[str, dict | None] = {}
        valid_keys: list[str] = []
        for key in issue_keys:
            if not is_valid_jira_key(key):
                logger.warning("Skipping invalid Jira issue key in batch state read")
                result[key] = None
                continue
            valid_keys.append(key)
        if not valid_keys:
            return result
        redis_keys = [f"{self.JIRA_MISSION_PREFIX}{key}" for key in valid_keys]
        raw_values = await self.redis.mget(redis_keys)
        for key, raw in zip(valid_keys, raw_values):
            if not raw:
                result[key] = None
                continue
            text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
            try:
                parsed = json.loads(text)
                result[key] = parsed if isinstance(parsed, dict) else None
            except (TypeError, ValueError):
                result[key] = None
        return result

    async def set_jira_mission_dismissed(self, issue_key: str, ttl_seconds: int = 1800) -> None:
        """Set a short-lived dismissed tombstone for a Jira issue."""
        if not is_valid_jira_key(issue_key):
            raise ValueError("Invalid Jira issue key format")
        await self.redis.set(
            f"{self.JIRA_MISSION_DISMISSED_PREFIX}{issue_key}",
            "1",
            ex=max(1, int(ttl_seconds)),
        )

    async def is_jira_mission_dismissed(self, issue_key: str) -> bool:
        """Return True iff the Jira issue currently has a dismissed tombstone."""
        if not is_valid_jira_key(issue_key):
            raise ValueError("Invalid Jira issue key format")
        return bool(await self.redis.exists(f"{self.JIRA_MISSION_DISMISSED_PREFIX}{issue_key}"))

    async def clear_jira_mission_dismissed(self, issue_key: str) -> None:
        """Clear the dismissed tombstone for a Jira issue."""
        if not is_valid_jira_key(issue_key):
            raise ValueError("Invalid Jira issue key format")
        await self.redis.delete(f"{self.JIRA_MISSION_DISMISSED_PREFIX}{issue_key}")

    async def clear_jira_mission_state(self, issue_key: str) -> None:
        """Clear cached mission analysis state for a Jira issue."""
        if not is_valid_jira_key(issue_key):
            raise ValueError("Invalid Jira issue key format")
        await self.redis.delete(f"{self.JIRA_MISSION_PREFIX}{issue_key}")

    # =========================================================================
    # Headhunter Queue Snapshots (pure-Redis read path for /pending & /status)
    # =========================================================================

    _HEADHUNTER_SNAPSHOT_PREFIX = "darwin:headhunter:snapshot:"

    async def save_headhunter_snapshot(
        self, platform: str, snapshot: object, ttl_seconds: int = 900,
    ) -> None:
        """Persist a redacted Headhunter platform snapshot to Redis with TTL."""
        plat = str(platform).strip().lower()
        if plat not in ("gitlab", "github", "jira"):
            raise ValueError(f"Unsupported Headhunter snapshot platform: {platform!r}")
        if dataclasses.is_dataclass(snapshot):
            payload = dataclasses.asdict(snapshot)
        elif isinstance(snapshot, dict):
            payload = dict(snapshot)
        elif hasattr(snapshot, "model_dump"):
            payload = snapshot.model_dump()
        else:
            raise TypeError(f"Unsupported Headhunter snapshot payload type: {type(snapshot).__name__}")
        await self.redis.set(
            f"{self._HEADHUNTER_SNAPSHOT_PREFIX}{plat}",
            json.dumps(payload),
            ex=max(1, int(ttl_seconds)),
        )

    async def get_headhunter_snapshot(self, platform: str) -> dict | None:
        """Load the latest Headhunter platform snapshot from Redis, or None if missing/invalid."""
        plat = str(platform).strip().lower()
        if plat not in ("gitlab", "github", "jira"):
            return None
        raw = await self.redis.get(f"{self._HEADHUNTER_SNAPSHOT_PREFIX}{plat}")
        if not raw:
            return None
        text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
        try:
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else None
        except (TypeError, ValueError):
            return None
