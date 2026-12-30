# src/channels/approval_binding_blocks.py
# @ai-rules:
# 1. [Constraint]: Strictly <= 100 lines. Pure Slack context blocks for approval binding.
# 2. [Pattern]: Renders bound PR/MR link + short SHA pill or unbound warning; silent on not_applicable.
from __future__ import annotations

from typing import Any


def _esc(text: str) -> str:
    return (
        text.replace("\n", " ")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("|", "&#124;")
        .strip()
    )


def _safe_url(url: Any) -> str | None:
    if not isinstance(url, str):
        return None
    u = url.strip()
    if not (u.startswith("https://") or u.startswith("http://")) or any(ch.isspace() or ch in "<>|" for ch in u):
        return None
    return u


def _target_link(platform: str | None, repo: str | None, mr_id: str | None, url: str | None) -> str:
    u = _safe_url(url)
    plat = (platform or "").lower()
    if not plat and u:
        plat = "gitlab" if "/-/merge_requests/" in u else ("github" if "/pull/" in u else "")
    sigil = "!" if plat == "gitlab" else "#"
    repo_s = repo.strip() if isinstance(repo, str) and repo.strip() else ""
    mr_s = str(mr_id).strip() if mr_id is not None and str(mr_id).strip() else ""
    if repo_s and mr_s:
        label = f"{repo_s} {sigil}{mr_s}"
    elif mr_s:
        label = f"{'MR' if sigil == '!' else 'PR'} {sigil}{mr_s}"
    else:
        label = repo_s
    if u and label:
        return f"<{u}|{_esc(label)}>"
    if u:
        return f"<{u}|{_esc(u)}>"
    return _esc(label) if label else ""


def _bound_context(platform: str | None, repo: str | None, mr_id: str | None, url: str | None, sha: Any) -> list[dict[str, Any]]:
    link = _target_link(platform, repo, mr_id, url)
    short_sha = sha.strip()[:7] if isinstance(sha, str) and sha.strip() else ""
    parts: list[str] = []
    if link:
        parts.append(f":link: {link}")
    if short_sha:
        parts.append(f"`{_esc(short_sha)}`")
    if not parts:
        return []
    return [{"type": "context", "elements": [{"type": "mrkdwn", "text": " · ".join(parts)}]}]


def build_binding_context_blocks(binding: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Build Slack context block(s) for active approval cards from canonical approval_binding."""
    if not isinstance(binding, dict):
        return []
    status = binding.get("binding_status")
    if not status or status == "not_applicable":
        return []
    if status == "unbound_merge_risk":
        return [{"type": "context", "elements": [{"type": "mrkdwn", "text": ":warning: Unbound merge approval — no target PR/MR or HEAD SHA pinned."}]}]
    if status == "target_unreachable":
        return [{"type": "context", "elements": [{"type": "mrkdwn", "text": ":warning: Target PR/MR HEAD SHA is unreachable; verify target before approving."}]}]
    if status == "bound":
        vcs = binding.get("vcs")
        if not isinstance(vcs, dict):
            return []
        return _bound_context(vcs.get("platform"), vcs.get("repo"), vcs.get("mr_id"), vcs.get("target_url"), vcs.get("sha"))
    return []


def build_frozen_binding_context_blocks(resolution: Any, binding: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Build Slack context block(s) for frozen approval cards from ApprovalResolution (or fallback binding)."""
    res_url = getattr(resolution, "target_url", None)
    res_repo = getattr(resolution, "target_repo", None)
    res_mr = getattr(resolution, "approved_mr_id", None)
    res_sha = getattr(resolution, "approved_mr_sha", None)
    res_cat = getattr(resolution, "category", None)
    if any((res_url, res_repo, res_mr, res_sha)):
        if res_cat in ("operational", "general") and not res_url and not res_sha:
            return []
        return _bound_context(None, res_repo, str(res_mr) if res_mr else None, res_url, res_sha)
    if res_cat in ("operational", "general"):
        return []
    if isinstance(binding, dict):
        return build_binding_context_blocks(binding)
    if res_cat == "git_merge":
        return [{"type": "context", "elements": [{"type": "mrkdwn", "text": ":warning: Unbound merge approval — no target PR/MR or HEAD SHA pinned."}]}]
    return []
