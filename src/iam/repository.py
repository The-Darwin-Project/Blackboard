# BlackBoard/src/iam/repository.py
# @ai-rules:
# 1. [Constraint]: <= 100L; facade implementing IAMRepositoryPort over PostgresIAMRepository.
# 2. [Pattern]: SQLSTATE classes 08/53/57/58/XX & 25006/28000/28P01/3D000/3F000/42P01/42703/42883 -> IAMDatabaseUnavailableError; 22/23502 -> IAMValidationError; else IAMInternalError.
"""PostgreSQL IAM repository facade implementing IAMRepositoryPort."""
from __future__ import annotations
import logging
from typing import Any, Callable, Coroutine, Sequence, TypeVar
import asyncpg
from src.iam import repo_admin, repo_bindings, repo_requests, repo_teams, repo_team_reconcile, repo_users
from src.iam.models import IAMDatabaseUnavailableError, IAMError, IAMInternalError, IAMNotFoundError, IAMValidationError
from src.iam.pool import IAMDatabasePool
from src.iam.repo_onboarding import PostgresOnboardingMixin
from src.iam.schema import ensure_iam_schema
logger = logging.getLogger("darwin.iam.repository")
T = TypeVar("T")
_UNHEALTHY_SQLSTATE_PREFIXES = ("08", "53", "57", "58", "XX")
_UNHEALTHY_SQLSTATES = frozenset({"25006", "28000", "28P01", "3D000", "3F000", "42P01", "42703", "42883"})
async def _run(pool: IAMDatabasePool, fn: Callable[..., Coroutine[Any, Any, T]], *args: Any, **kwargs: Any) -> T:
    try: res = await fn(pool, *args, **kwargs)
    except IAMError: raise
    except ValueError as exc: raise IAMValidationError(str(exc))
    except asyncpg.ForeignKeyViolationError as exc: raise IAMNotFoundError("Referenced IAM record not found") from exc
    except asyncpg.UniqueViolationError as exc: raise IAMError("IAM record conflict") from exc
    except (asyncpg.DataError, asyncpg.CheckViolationError, asyncpg.ProgramLimitExceededError): raise IAMValidationError("Invalid IAM input")
    except (asyncpg.DeadlockDetectedError, asyncpg.SerializationError, asyncpg.QueryCanceledError, TimeoutError) as exc:
        if isinstance(exc, (TimeoutError, asyncpg.QueryCanceledError)) and hasattr(pool, "record_timeout"):
            pool.record_timeout()
        logger.warning("IAM transient error (%s): %s", type(exc).__name__, exc)
        raise IAMDatabaseUnavailableError(str(exc))
    except (asyncpg.PostgresConnectionError, asyncpg.CannotConnectNowError, asyncpg.OperatorInterventionError, asyncpg.InterfaceError, OSError) as exc:
        pool.mark_unhealthy(type(exc).__name__)
        logger.error("IAM Postgres failure tripped unhealthy (%s): %s", type(exc).__name__, exc)
        raise IAMDatabaseUnavailableError(f"IAM Postgres operation failed: {exc}") from exc
    except asyncpg.PostgresError as exc:
        code = getattr(exc, "sqlstate", "") or ""
        if code.startswith(_UNHEALTHY_SQLSTATE_PREFIXES) or code in _UNHEALTHY_SQLSTATES:
            pool.mark_unhealthy(type(exc).__name__); logger.error("IAM PostgresError [%s] tripped unhealthy (%s): %s", code, type(exc).__name__, exc)
            raise IAMDatabaseUnavailableError(f"IAM Postgres operation failed: {exc}") from exc
        if code.startswith("22") or code == "23502": raise IAMValidationError("Invalid IAM input") from exc
        logger.error("IAM unexpected PostgresError [%s] (%s): %s", code, type(exc).__name__, exc)
        raise IAMInternalError("Internal IAM storage error") from exc
    if hasattr(pool, "record_success"): pool.record_success()
    return res

class PostgresIAMRepository(PostgresOnboardingMixin):
    """Hexagonal PostgreSQL adapter implementing IAMRepositoryPort."""
    def __init__(self, pool: IAMDatabasePool) -> None: self._pool = pool
    async def _exec(self, fn: Callable[..., Coroutine[Any, Any, T]], *args: Any, **kwargs: Any) -> T:
        return await _run(self._pool, fn, *args, **kwargs)
    async def ensure_schema(self) -> None:
        async def _ddl(pool: IAMDatabasePool) -> None:
            async with pool.acquire() as conn: await ensure_iam_schema(conn)
        await _run(self._pool, _ddl)
    async def upsert_jit_user(self, **kw: Any): return await _run(self._pool, repo_users.upsert_jit_user, **kw)
    async def ensure_private_workspace(self, email: str) -> str: return await _run(self._pool, repo_users.ensure_private_workspace, email)
    async def fetch_principal(self, email: str): return await _run(self._pool, repo_users.fetch_principal, email)
    async def list_users(self, **kw: Any): return await _run(self._pool, repo_users.list_users, **kw)
    async def set_platform_admin(self, **kw: Any): return await _run(self._pool, repo_admin.set_platform_admin, **kw)
    async def promote_bootstrap_admins(self, admin_emails: Sequence[str]) -> int: return await _run(self._pool, repo_admin.promote_bootstrap_admins, admin_emails)
    async def ensure_team(self, **kw: Any): return await _run(self._pool, repo_team_reconcile.ensure_team, **kw)
    async def create_team(self, **kw: Any): return await _run(self._pool, repo_teams.create_team, **kw)
    async def update_team(self, **kw: Any): return await _run(self._pool, repo_teams.update_team, **kw)
    async def list_teams(self): return await _run(self._pool, repo_team_reconcile.list_teams)
    async def get_team(self, slug: str): return await _run(self._pool, repo_team_reconcile.get_team, slug)
    async def delete_team(self, slug: str, actor_email: str = "system") -> None: await _run(self._pool, repo_teams.delete_team, slug, actor_email)
    async def list_team_members(self, team_slug: str): return await _run(self._pool, repo_team_reconcile.list_team_members, team_slug)
    async def upsert_membership(self, **kw: Any): return await _run(self._pool, repo_teams.upsert_membership, **kw)
    async def remove_membership(self, **kw: Any) -> None: await _run(self._pool, repo_teams.remove_membership, **kw)
    async def reconcile_idp_memberships(self, email: str, matched: Sequence[str], revocable: Sequence[str]) -> None: await _run(self._pool, repo_team_reconcile.reconcile_idp_memberships, email, matched, revocable)
    async def create_join_request(self, **kw: Any): return await _run(self._pool, repo_requests.create_join_request, **kw)
    async def list_join_requests(self, **kw: Any): return await _run(self._pool, repo_requests.list_join_requests, **kw)
    async def decide_join_request(self, **kw: Any): return await _run(self._pool, repo_requests.decide_join_request, **kw)
    async def create_assistance_request(self, **kw: Any): return await _run(self._pool, repo_requests.create_assistance_request, **kw)
    async def list_assistance_requests(self, **kw: Any): return await _run(self._pool, repo_requests.list_assistance_requests, **kw)
    async def resolve_assistance_request(self, **kw: Any): return await _run(self._pool, repo_requests.resolve_assistance_request, **kw)
    async def count_pending_inbox(self, **kw: Any) -> int: return await _run(self._pool, repo_admin.count_pending_inbox, **kw)
    async def create_binding(self, **kw: Any): return await _run(self._pool, repo_bindings.create_binding, **kw)
    async def list_bindings(self, **kw: Any): return await _run(self._pool, repo_bindings.list_bindings, **kw)
    async def update_binding(self, **kw: Any): return await _run(self._pool, repo_bindings.update_binding, **kw)
    async def delete_binding(self, **kw: Any) -> None: await _run(self._pool, repo_bindings.delete_binding, **kw)
    async def list_audit_log(self, **kw: Any): return await _run(self._pool, repo_admin.list_audit_log, **kw)
