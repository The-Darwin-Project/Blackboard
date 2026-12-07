# BlackBoard/src/iam/binding_resolver.py
# @ai-rules:
# 1. [Constraint]: <= 100L; NEVER import fastapi, asyncpg, redis, src.dependencies, src.agents, src.adapters, src.channels, or src.routes.
# 2. [Pattern]: Single-flight asyncio.Lock cache keyed by (id(repo), cache_gen) + 60s monotonic TTL; off-mode IAM_ENABLED=false executes zero I/O.
"""Cached resource-to-team and Slack-channel-to-team resolver for automated observers."""
from __future__ import annotations
import asyncio, logging, re, time, weakref
from dataclasses import dataclass, replace
from typing import Sequence
from src.iam.authz_tenancy import LEGACY_UNOWNED_WORKSPACE_ID, TenantStamp, canonical_workspace_id
from src.iam.models import ResourceType
from src.iam.runtime import get_iam_cache, get_iam_pool, get_iam_repo, is_iam_enabled
logger = logging.getLogger("darwin.iam.binding_resolver")
_TTL_S = 60.0
_REPO_PREFIX_RE = re.compile(r"^(?:https?://[^/]+/|ssh://[^/]+/|git@[^:]+:)")
_REPO_SUFFIX_RE = re.compile(r"(?:/-)?/(?:merge_requests|pull|issues)/\d+.*$", re.I)
@dataclass(frozen=True)
class _BindingSnapshot:
    repo_id: int; gen: tuple[int, int]; expires_at: float
    bindings: dict[tuple[str, str], str]; channel_to_team: dict[str, str]; team_to_channel: dict[str, str]
_CACHE: _BindingSnapshot | None = None
_LOCKS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = weakref.WeakKeyDictionary()
def _get_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    if (lock := _LOCKS.get(loop)) is None: lock = _LOCKS[loop] = asyncio.Lock()
    return lock
def invalidate_binding_cache() -> None:
    """Expire local binding and Slack channel lookup snapshot while preserving LKG fallback."""
    global _CACHE
    if _CACHE is not None: _CACHE = replace(_CACHE, expires_at=0.0)
def normalize_resource_key(resource_type: ResourceType | str, raw: str) -> str:
    """Normalize resource identifiers identically across create_binding and observer lookups."""
    cleaned = (raw or "").strip()
    if not cleaned: return ""
    if resource_type in ("github_repo", "gitlab_repo"):
        cleaned = _REPO_SUFFIX_RE.sub("", _REPO_PREFIX_RE.sub("", cleaned).strip("/"))
        if cleaned.lower().endswith(".git"): cleaned = cleaned[:-4]
        return cleaned.strip("/").lower()
    return cleaned.lower()
def _current_gen() -> tuple[int, int]:
    cache = get_iam_cache()
    return (int(getattr(cache, "_local_gen", 0)), int(getattr(cache, "_known_g", 0))) if cache is not None else (0, 0)
def current_cache_gen() -> tuple[int, int]:
    """Return current IAM cache generation tuple for WS binding-sync detection."""
    return _current_gen()
def get_cached_bindings() -> dict[tuple[str, str], str]:
    """Return a shallow copy of the current cached bindings map."""
    return dict(_CACHE.bindings) if _CACHE is not None else {}
async def _load_snapshot() -> _BindingSnapshot | None:
    global _CACHE
    if not is_iam_enabled() or (repo := get_iam_repo()) is None: return None
    pool = get_iam_pool()
    if pool is not None and not getattr(pool, "is_healthy", True):
        return _CACHE if (_CACHE is not None and _CACHE.repo_id == id(repo)) else None
    gen, now = _current_gen(), time.monotonic()
    if _CACHE is not None and _CACHE.repo_id == id(repo) and _CACHE.gen == gen and now < _CACHE.expires_at: return _CACHE
    async with _get_lock():
        gen, now = _current_gen(), time.monotonic()
        if _CACHE is not None and _CACHE.repo_id == id(repo) and _CACHE.gen == gen and now < _CACHE.expires_at: return _CACHE
        try: b_rows, t_rows = await asyncio.wait_for(asyncio.gather(repo.list_bindings(), repo.list_teams()), timeout=5.0)
        except Exception as exc:
            logger.warning("Binding cache refresh failed (%s): %s", type(exc).__name__, exc)
            return _CACHE if (_CACHE is not None and _CACHE.repo_id == id(repo)) else None
        bindings = {(b.resource_type, normalize_resource_key(b.resource_type, b.resource_key)): b.team_slug for b in b_rows}
        ch_to_team = {cid: t.slug for t in t_rows if (cid := getattr(t, "slack_channel_id", None))}
        team_to_ch = {slug: cid for cid, slug in ch_to_team.items()}
        _CACHE = _BindingSnapshot(id(repo), gen, time.monotonic() + _TTL_S, bindings, ch_to_team, team_to_ch)
        return _CACHE
def _match_snap_team(snap: _BindingSnapshot, candidates: Sequence[tuple[ResourceType | str, str]]) -> str | None:
    for rtype, raw in candidates:
        if not (norm := normalize_resource_key(rtype, raw)): continue
        if (hit := snap.bindings.get((rtype, norm))) is not None: return hit
        if rtype == "argocd_app" and "/" in norm and (hit := snap.bindings.get((rtype, norm.rsplit("/", 1)[-1]))) is not None: return hit
    return None
async def resolve_bound_team(candidates: Sequence[tuple[ResourceType | str, str]]) -> str | None:
    """Return the first matching bound team_slug for candidate (resource_type, raw_key) pairs."""
    if not is_iam_enabled() or not (snap := await _load_snapshot()): return None
    return _match_snap_team(snap, candidates)
async def resolve_automated_stamp(candidates: Sequence[tuple[ResourceType | str, str]]) -> TenantStamp:
    """Resolve TenantStamp for an automated observer; fail closed to private:__legacy_unowned__ on cold IAM outage."""
    if not is_iam_enabled() or get_iam_repo() is None: return TenantStamp("global", None, "global", None)
    if (snap := await _load_snapshot()) is None: return TenantStamp("private", None, LEGACY_UNOWNED_WORKSPACE_ID, None)
    if team := _match_snap_team(snap, candidates):
        try: return TenantStamp("team", team, canonical_workspace_id("team", team_id=team), None)
        except ValueError as exc: logger.warning("Invalid bound team slug %r (%s); falling back to global", team, exc)
    return TenantStamp("global", None, "global", None)
async def resolve_team_by_slack_channel(channel_id: str | None) -> str | None:
    """Return bound team_slug for a Slack channel ID, or None if unbound."""
    if not channel_id or not is_iam_enabled() or not (snap := await _load_snapshot()): return None
    return snap.channel_to_team.get(channel_id)
async def resolve_team_slack_channel(team_slug: str | None) -> str | None:
    """Return configured Slack channel ID for team_slug, or None if unset."""
    if not team_slug or not is_iam_enabled() or not (snap := await _load_snapshot()): return None
    return snap.team_to_channel.get(team_slug)
async def get_all_team_slack_channels() -> dict[str, str]:
    """Return {channel_id: team_slug} map for all configured team Slack channels."""
    if not is_iam_enabled() or not (snap := await _load_snapshot()): return {}
    return dict(snap.channel_to_team)
