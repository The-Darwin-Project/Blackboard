# BlackBoard/src/iam/bootstrap.py
# @ai-rules:
# 1. [Constraint]: <= 100L; NEVER import src.dependencies, src.agents, or src.adapters.
# 2. [Constraint]: C6-L9 -- on_iam_healthy() sets pool.mark_healthy() ONLY after DDL + bootstrap commit,
#    calls set_extra_lookup_groups() BEFORE request_refresh(), and finishes with cache.invalidate_global().
"""IAM startup bootstrap (global workspace, teams, late admins) and PG recovery hook."""
from __future__ import annotations

import json
import logging
import os
from typing import Any, Sequence

from src import auth
from src.iam.models import normalize_email
from src.iam.records import TeamRecord

logger = logging.getLogger("darwin.iam.bootstrap")


def parse_bootstrap_teams(raw: str) -> list[tuple[str, str, tuple[str, ...]]]:
    """Parse IAM_BOOTSTRAP_TEAMS from JSON array or comma-separated 'slug:name:grp1|grp2'."""
    text = (raw or "").strip()
    if not text:
        return []
    if text.startswith("["):
        return [
            (str(it["slug"]).strip(), str(it.get("name") or it["slug"]).strip(),
             tuple(str(g).strip() for g in (it.get("idp_groups") or ()) if str(g).strip()))
            for it in json.loads(text) if isinstance(it, dict) and str(it.get("slug", "")).strip()
        ]
    out: list[tuple[str, str, tuple[str, ...]]] = []
    for item in (p.strip() for p in text.split(",") if p.strip()):
        parts = [p.strip() for p in item.split(":", 2)]
        slug = parts[0]
        if not slug:
            continue
        name = parts[1] if len(parts) > 1 and parts[1] else slug
        groups = tuple(g.strip() for g in parts[2].replace(";", "|").split("|") if g.strip()) if len(parts) > 2 else ()
        out.append((slug, name, groups))
    return out


def parse_bootstrap_admins(raw: str) -> list[str]:
    """Parse IAM_BOOTSTRAP_ADMINS from JSON array or comma-separated emails."""
    text = (raw or "").strip()
    if not text:
        return []
    items = json.loads(text) if text.startswith("[") else text.split(",")
    return [e for e in (normalize_email(str(x)) for x in items) if e]


def collect_extra_lookup_groups(teams: Sequence[TeamRecord]) -> tuple[str, ...]:
    """Union raw-case OBS_ADMIN_GROUPS, APPROVER_GROUPS, and all DB team idp_groups."""
    obs_raw = getattr(auth, "OBS_ADMIN_GROUPS_RAW", auth.OBS_ADMIN_GROUPS)
    app_raw = getattr(auth, "APPROVER_GROUPS_RAW", auth.APPROVER_GROUPS)
    seen: dict[str, None] = {}
    for g in (*obs_raw, *app_raw, *(grp for t in teams for grp in t.idp_groups)):
        cleaned = str(g).strip()
        if cleaned:
            seen[cleaned] = None
    return tuple(seen)


async def run_iam_bootstrap(
    repo: Any, pool: Any = None, *,
    bootstrap_teams_env: str | None = None, bootstrap_admins_env: str | None = None,
) -> tuple[str, ...]:
    """Seed global workspace, bootstrap teams, and late bootstrap admins atomically."""
    teams_raw = os.getenv("IAM_BOOTSTRAP_TEAMS", "") if bootstrap_teams_env is None else bootstrap_teams_env
    admins_raw = os.getenv("IAM_BOOTSTRAP_ADMINS", "") if bootstrap_admins_env is None else bootstrap_admins_env
    if pool is not None and hasattr(pool, "acquire"):
        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock(hashtext('darwin_iam_bootstrap'))")
                await conn.execute(
                    "INSERT INTO workspaces (id, scope, name) VALUES ('global', 'global', 'Global') "
                    "ON CONFLICT (id) DO NOTHING"
                )
    for slug, name, groups in parse_bootstrap_teams(teams_raw):
        await repo.ensure_team(slug=slug, name=name, idp_groups=groups)
    admins = parse_bootstrap_admins(admins_raw)
    if admins:
        await repo.promote_bootstrap_admins(admins)
    return collect_extra_lookup_groups(await repo.list_teams())


async def on_iam_healthy(pool: Any, repo: Any, cache: Any = None, ocp_group_gate: Any = None) -> None:
    """C6-L9 idempotent PG recovery hook: DDL -> bootstrap -> mark_healthy -> gate sync -> invalidate_global."""
    await repo.ensure_schema()
    extra_groups = await run_iam_bootstrap(repo, pool=pool)
    if pool is not None and hasattr(pool, "mark_healthy"):
        pool.mark_healthy()
    if ocp_group_gate is not None:
        ocp_group_gate.set_extra_lookup_groups(extra_groups)
        ocp_group_gate.request_refresh()
    if cache is not None:
        await cache.invalidate_global()
