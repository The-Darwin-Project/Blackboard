# BlackBoard/src/iam/binding_match.py
# @ai-rules:
# 1. [Constraint]: <= 100L; pure domain ONLY -- NEVER import src.observers, asyncpg, redis, fastapi, httpx, kubernetes, src.dependencies, src.agents, src.adapters, src.channels, or src.routes.
# 2. [Pattern]: 2-pass precedence: Pass 1 checks exact specific bindings + primary-only legacy alias (openshift-gitops); Pass 2 cascades to argocd_instance inheritance.
# 3. [Constraint]: NEVER strip instance prefix for any non-primary slug; lazy-import PRIMARY_ARGOCD_SLUG from src.iam.models because src.auth -> src.utils.__init__ eagerly pulls httpx.
"""Pure collision-safe resource key normalization and 2-pass ArgoCD binding matching."""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.iam.models import ResourceType

_REPO_PREFIX_RE = re.compile(r"^(?:https?://[^/]+/|ssh://[^/]+/|git@[^:]+:)")
_REPO_SUFFIX_RE = re.compile(r"(?:/-)?/(?:merge_requests|pull|issues)/\d+.*$", re.I)


def normalize_resource_key(resource_type: ResourceType | str, raw: str) -> str:
    """Normalize resource identifiers identically across create_binding and observer lookups."""
    cleaned = (raw or "").strip()
    if not cleaned: return ""
    if resource_type in ("github_repo", "gitlab_repo"):
        cleaned = _REPO_SUFFIX_RE.sub("", _REPO_PREFIX_RE.sub("", cleaned).strip("/"))
        return (cleaned[:-4] if cleaned.lower().endswith(".git") else cleaned).strip("/").lower()
    return cleaned.lower()


def extract_instance_slug(rtype: ResourceType | str, norm_key: str) -> str | None:
    """Extract ArgoCD instance slug from a normalized resource key, or None if not instance-scoped."""
    if not norm_key: return None
    if rtype == "argocd_instance": return norm_key
    if rtype == "argocd_app": return norm_key.split("/", 1)[0] if "/" in norm_key else None
    if rtype == "service": return norm_key.split("/", 1)[0] if norm_key.count("/") >= 2 else None
    return None


def _primary_legacy_aliases(rtype: ResourceType | str, norm_key: str) -> tuple[tuple[str, str], ...]:
    """Return ordered primary-only legacy aliases for openshift-gitops resources."""
    if not norm_key or "/" not in norm_key: return ()
    slashes = norm_key.count("/")
    if not ((rtype == "argocd_app" and slashes in (1, 2)) or (rtype == "service" and slashes == 2)): return ()
    prefix, rest = norm_key.split("/", 1)
    if not rest: return ()
    from src.iam.models import PRIMARY_ARGOCD_SLUG
    if prefix != PRIMARY_ARGOCD_SLUG: return ()
    if rtype == "argocd_app" and slashes == 2:
        _, bare = rest.split("/", 1)
        return (("argocd_app", rest), ("argocd_app", bare)) if bare else (("argocd_app", rest),)
    return ((str(rtype), rest),)


def match_candidates_in_bindings(
    bindings: Mapping[tuple[str, str], str],
    candidates: Sequence[tuple[ResourceType | str, str]],
) -> str | None:
    """Resolve owning team_slug via 2-pass precedence: specific (+ primary alias) before argocd_instance."""
    instance_slugs: list[str] = []
    # Pass 1: specific resource bindings (exact, then primary-only legacy alias)
    for rtype, raw in candidates:
        if not (norm := normalize_resource_key(rtype, raw)): continue
        if rtype == "argocd_instance":
            instance_slugs.append(norm); continue
        if (hit := bindings.get((rtype, norm))) is not None: return hit
        for alias in _primary_legacy_aliases(rtype, norm):
            if (hit := bindings.get(alias)) is not None: return hit
        if (slug := extract_instance_slug(rtype, norm)) is not None: instance_slugs.append(slug)
    # Pass 2: instance-level inheritance (explicit and derived)
    for slug in instance_slugs:
        if (hit := bindings.get(("argocd_instance", slug))) is not None: return hit
    return None


def match_argocd_health_team(
    app_key: str,
    svc_key: str,
    *,
    app_teams: Mapping[str, str],
    service_teams: Mapping[str, str],
    instance_teams: Mapping[str, str],
) -> str | None:
    """Zero-allocation O(1) 2-pass team lookup for ArgoCD health WebSocket frames."""
    ak, sk = normalize_resource_key("argocd_app", app_key), normalize_resource_key("service", svc_key)
    # Pass 1: exact app/service, then primary-only legacy alias
    for rtype, key, table in (("argocd_app", ak, app_teams), ("service", sk, service_teams)):
        if not key: continue
        if (hit := table.get(key)) is not None: return hit
        for _, alias_key in _primary_legacy_aliases(rtype, key):
            if (hit := table.get(alias_key)) is not None: return hit
    # Pass 2: instance-level inheritance
    for rtype, key in (("argocd_app", ak), ("service", sk)):
        if key and (slug := extract_instance_slug(rtype, key)) is not None and (hit := instance_teams.get(slug)) is not None: return hit
    return None
