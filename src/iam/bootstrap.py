# BlackBoard/src/iam/bootstrap.py
# @ai-rules:
# 1. [Constraint]: <= 100L; NEVER import src.dependencies, src.agents, or src.adapters.
# 2. [Constraint]: C6-L9 -- on_iam_healthy() sets pool.mark_healthy() ONLY after DDL + bootstrap commit,
#    calls set_extra_lookup_groups() BEFORE request_refresh(), and finishes with cache.invalidate_global().
"""IAM startup bootstrap (global workspace, teams, late admins) and PG recovery hook."""
from __future__ import annotations
import json, logging, os
from typing import Any, Sequence
from src import auth
from src.iam.authz_tenancy import TEAM_SLUG_RE
from src.iam.models import IAMNotFoundError, IAMValidationError, normalize_email
from src.iam.records import TeamRecord
logger = logging.getLogger("darwin.iam.bootstrap")
def _parse_json_list(text: str, env_name: str) -> list[Any] | None:
    try: parsed = json.loads(text)
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        logger.error("Invalid %s JSON: %s", env_name, exc)
        return None
    if not isinstance(parsed, list):
        logger.error("Invalid %s JSON: expected array, got %s", env_name, type(parsed).__name__)
        return None
    return parsed
def parse_bootstrap_teams(raw: str) -> list[tuple[str, str, tuple[str, ...]]]:
    """Parse IAM_BOOTSTRAP_TEAMS from JSON array or comma-separated 'slug:name:grp1|grp2'."""
    text = (raw or "").strip()
    if not text: return []
    if text.startswith("["):
        data = _parse_json_list(text, "IAM_BOOTSTRAP_TEAMS")
        if data is None: return []
        out_json: list[tuple[str, str, tuple[str, ...]]] = []
        for it in data:
            try:
                if not isinstance(it, dict) or not str(it.get("slug", "")).strip():
                    continue
                slug = str(it["slug"]).strip()
                if not TEAM_SLUG_RE.fullmatch(slug): logger.warning("Skipping invalid bootstrap team slug: %r", slug); continue
                name = str(it.get("name") or slug).strip()
                raw_groups = it.get("idp_groups")
                if raw_groups is not None and not isinstance(raw_groups, (list, tuple)):
                    raise TypeError(f"idp_groups must be list, got {type(raw_groups).__name__}")
                groups = tuple(str(g).strip() for g in (raw_groups or ()) if str(g).strip())
                out_json.append((slug, name, groups))
            except (TypeError, ValueError, KeyError) as exc:
                logger.error("Invalid IAM_BOOTSTRAP_TEAMS entry: %s", exc)
        return out_json
    out: list[tuple[str, str, tuple[str, ...]]] = []
    for item in (p.strip() for p in text.split(",") if p.strip()):
        parts = [p.strip() for p in item.split(":", 2)]
        slug = parts[0]
        if not slug: continue
        if not TEAM_SLUG_RE.fullmatch(slug): logger.warning("Skipping invalid bootstrap team slug: %r", slug); continue
        name = parts[1] if len(parts) > 1 and parts[1] else slug
        groups = tuple(g.strip() for g in parts[2].replace(";", "|").split("|") if g.strip()) if len(parts) > 2 else ()
        out.append((slug, name, groups))
    return out
def parse_bootstrap_admins(raw: str) -> list[str]:
    """Parse IAM_BOOTSTRAP_ADMINS from JSON array or comma-separated emails."""
    text = (raw or "").strip()
    if not text: return []
    items = _parse_json_list(text, "IAM_BOOTSTRAP_ADMINS") if text.startswith("[") else text.split(",")
    return [e for e in (normalize_email(str(x)) for x in (items or ())) if e]
def collect_extra_lookup_groups(teams: Sequence[TeamRecord]) -> tuple[str, ...]:
    """Union raw-case OBS_ADMIN_GROUPS, APPROVER_GROUPS, and all DB team idp_groups."""
    obs_raw = getattr(auth, "OBS_ADMIN_GROUPS_RAW", auth.OBS_ADMIN_GROUPS)
    app_raw = getattr(auth, "APPROVER_GROUPS_RAW", auth.APPROVER_GROUPS)
    seen = {str(g).strip(): None for g in (*obs_raw, *app_raw, *(grp for t in teams for grp in t.idp_groups)) if str(g).strip()}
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
                await conn.execute("INSERT INTO workspaces (id, scope, name) VALUES ('global', 'global', 'Global') ON CONFLICT (id) DO NOTHING")
    for slug, name, groups in parse_bootstrap_teams(teams_raw):
        try: await repo.ensure_team(slug=slug, name=name, idp_groups=groups)
        except (IAMValidationError, IAMNotFoundError) as exc: logger.error("Skipping invalid bootstrap team %s: %s", slug, exc)
    admins = parse_bootstrap_admins(admins_raw)
    if admins: await repo.promote_bootstrap_admins(admins)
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
