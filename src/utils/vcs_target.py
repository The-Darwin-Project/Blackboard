# src/utils/vcs_target.py
# @ai-rules:
# 1. [Constraint]: Strictly <= 100 lines. Leaf VCS target URL parser and approval binding helper.
# 2. [Security]: Fail-closed HTTPS host allowlist (github.com or configured GITLAB_HOST); rejects
#    raw IPs, userinfo, query/fragment, dot segments, invalid chars, and non-positive PR/MR IDs.
from __future__ import annotations

import ipaddress, os, re, urllib.parse
from typing import Any

from .tls import normalize_gitlab_host

_SEG_RE = re.compile(r"\A[A-Za-z0-9_.-]+\Z")
_CATS = ("git_merge", "operational", "general")


def _valid_seg(seg: str) -> bool:
    return bool(seg and seg not in (".", "..") and _SEG_RE.fullmatch(seg))


def _pos_id(s: str) -> str | None:
    return str(int(s)) if s.isascii() and s.isdigit() and len(s) <= 18 and int(s) > 0 else None


def _split_https_url(url: str) -> tuple[str, str] | None:
    raw = url.strip() if isinstance(url, str) else ""
    if not raw or any(ch.isspace() or ch in "@?#[]" for ch in raw): return None
    try: parts = urllib.parse.urlsplit(raw)
    except ValueError: return None
    host = (parts.hostname or "").lower()
    if parts.scheme.lower() != "https" or not parts.netloc or parts.query or parts.fragment or parts.username is not None or parts.password is not None or not host or "[" in parts.netloc or "]" in parts.netloc:
        return None
    try:
        ipaddress.ip_address(host)
        return None
    except ValueError:
        return parts.netloc.lower(), (parts.path[:-1] if parts.path.endswith("/") else parts.path)


def parse_github_pr_url(url: str) -> dict[str, str] | None:
    """Validate and parse an HTTPS github.com PR URL."""
    split = _split_https_url(url)
    if not split or split[0] != "github.com": return None
    segs = split[1].split("/")
    if not ((len(segs) == 5 or (len(segs) == 6 and segs[5] in ("files", "commits", "checks"))) and segs[0] == "" and segs[3] == "pull"): return None
    owner, repo, mr_id = segs[1], segs[2], _pos_id(segs[4])
    if not (mr_id and _valid_seg(owner) and _valid_seg(repo)): return None
    return {"platform": "github", "owner": owner, "repo": repo, "mr_id": mr_id, "target_url": f"https://github.com/{owner}/{repo}/pull/{mr_id}"}


def parse_vcs_target_url(url: str) -> dict[str, str] | None:
    """Validate and parse a GitHub PR or allowlisted GitLab MR HTTPS URL."""
    if (gh := parse_github_pr_url(url)) is not None: return gh
    split = _split_https_url(url)
    gl_host = normalize_gitlab_host(os.getenv("GITLAB_HOST", "")).lower()
    if not split or not gl_host or split[0] != gl_host or split[1].count("/-/merge_requests/") != 1: return None
    left, mr_str = split[1].split("/-/merge_requests/", 1)
    mp = mr_str.split("/")
    mr_id = _pos_id(mp[0] if len(mp) == 1 or (len(mp) == 2 and mp[1] in ("diffs", "commits", "pipelines")) else "")
    if not left.startswith("/") or not mr_id: return None
    proj_segs = left[1:].split("/")
    if len(proj_segs) < 2 or not all(_valid_seg(s) for s in proj_segs): return None
    project_path = "/".join(proj_segs)
    return {"platform": "gitlab", "project_path": project_path, "mr_id": mr_id, "target_url": f"https://{gl_host}/{project_path}/-/merge_requests/{mr_id}"}


def extract_evidence_vcs(ev: Any) -> tuple[str | None, str | None, str | None, str | None]:
    if isinstance(gh := getattr(ev, "github_context", None) if ev else None, dict) and gh:
        o, r = gh.get("owner"), gh.get("repo")
        return "github", (f"{o}/{r}" if o and r else None), str(gh.get("pr_number") or gh.get("number") or "") or None, gh.get("pr_url") or gh.get("target_url")
    if isinstance(gl := getattr(ev, "gitlab_context", None) if ev else None, dict) and gl and not gl.get("mirrored_from_kargo"):
        return "gitlab", str(gl.get("project_path") or gl.get("project_id") or "") or None, str(gl.get("mr_iid") or gl.get("mr_id") or "") or None, gl.get("target_url") or gl.get("mr_url")
    if isinstance(kc := getattr(ev, "kargo_context", None) if ev else None, dict) and kc.get("failure_type") != "verification" and kc.get("mr_url"):
        return "gitlab", None, None, kc.get("mr_url")
    return None, None, None, None


def build_approval_binding(event: Any, *, unreachable: bool = False, live_sha: str | None = None, live_mr_id: str | None = None) -> dict[str, Any]:
    """Build canonical {category, vcs, binding_status} metadata for UI/Slack/WS."""
    pending = getattr(event, "pending_approval", None)
    ev_plat, ev_repo, ev_mr, ev_url = extract_evidence_vcs(getattr(getattr(event, "event", None), "evidence", None))
    raw_url = getattr(pending, "target_url", None) if pending else None
    p_url = raw_url.strip() if isinstance(raw_url, str) and raw_url.strip() else None
    cat = getattr(pending, "category", None) if pending else None
    cat = cat if cat in _CATS else getattr(event, "approved_category", None)
    cat = cat if cat in _CATS else ("git_merge" if (p_url or ev_plat) else "general")
    if cat != "git_merge" and not p_url: return {"category": cat, "vcs": None, "binding_status": "not_applicable"}
    if p_url:
        pt = parse_vcs_target_url(p_url)
        fb = (pt["platform"], f"{pt['owner']}/{pt['repo']}" if pt["platform"] == "github" else pt["project_path"], pt["mr_id"], pt["target_url"]) if pt else (None, None, None, None)
    else:
        fb = (ev_plat, ev_repo, ev_mr, ev_url)
    platform, repo, mr_id, target_url = ((getattr(pending, k, None) if pending else None) or v for k, v in zip(("target_platform", "target_repo", "target_mr_id", "target_url"), fb))
    target_url = pt_f["target_url"] if isinstance(target_url, str) and (pt_f := parse_vcs_target_url(target_url)) else None
    if live_mr_id and str(live_mr_id).strip(): mr_id = str(live_mr_id).strip()
    raw_sha = live_sha if (isinstance(live_sha, str) and live_sha.strip()) else ((getattr(pending, "requested_sha", None) if pending else None) or getattr(event, "approval_requested_sha", None) or getattr(event, "approved_mr_sha", None))
    sha = raw_sha.strip() if isinstance(raw_sha, str) and raw_sha.strip() else None
    vcs = {"platform": platform, "repo": repo, "mr_id": str(mr_id) if mr_id else None, "target_url": target_url, "sha": sha} if any((platform, repo, mr_id, target_url, sha)) else None
    status = "target_unreachable" if unreachable else ("bound" if sha and (target_url or (repo and mr_id)) else "unbound_merge_risk")
    return {"category": cat, "vcs": vcs, "binding_status": status}
