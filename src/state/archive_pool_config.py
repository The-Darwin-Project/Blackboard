# BlackBoard/src/state/archive_pool_config.py
# @ai-rules:
# 1. [Pattern]: Static connection config for ArchiveDatabasePool: env-derived conn kwargs and per-role
#    profiles. read_only=True (Brain): max=3, acquire 1.0s, command 2.0s (server_settings stay in
#    archive_pool). read_only=False (worker): max=4 RW, acquire 5.0s, command 30.0s.
# 2. [Constraint]: No I/O at import; never log the password.
from __future__ import annotations

import json
import os
from typing import Any

# read_only -> (max_size, acquire_s, command_s)
PROFILES = {True: (3, 1.0, 2.0), False: (4, 5.0, 30.0)}
PLAN_CACHE_MODE = "force_custom_plan"


def resolve_dsn(dsn: str | None) -> str | None:
    return dsn or os.getenv("ARCHIVE_PG_URL") or None


def conn_kwargs(dsn: str | None) -> dict[str, Any]:
    """Discrete ARCHIVE_PG_* kwargs when no DSN is configured."""
    if dsn:
        return {}
    env = os.getenv
    return {"host": env("ARCHIVE_PG_HOST", "localhost"),
            "port": int(env("ARCHIVE_PG_PORT", "5432")),
            "database": env("ARCHIVE_PG_DB", "darwin_events"),
            "user": env("ARCHIVE_PG_USER", "darwin"),
            "password": env("ARCHIVE_PG_PASSWORD", "")}


async def init_conn(conn: Any) -> None:
    await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")
