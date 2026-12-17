# BlackBoard/src/state/archive_selftest.py
# @ai-rules:
# 1. [Gotcha]: Redis >= 7.0 is mandatory for the `#!lua flags=allow-oom` shebang; the archivist runs a REAL
#    EVAL of ALLOW_OOM_HEADER at boot and fails fast (CrashLoop is correct: the worker cannot run safely).
# 2. [Pattern]: Skipped under fakeredis (no INFO/shebang parity) or ARCHIVIST_SKIP_REDIS_SELFTEST=true.
# 3. [Constraint]: No src.agents.* imports.
from __future__ import annotations

import logging
import os
from typing import Any

from src.state.archive_lua import SELFTEST_SCRIPT

logger = logging.getLogger("darwin.archivist_worker")


async def redis_selftest(redis: Any) -> None:
    skip = os.getenv("ARCHIVIST_SKIP_REDIS_SELFTEST", "").lower() == "true"
    if skip or "fakeredis" in type(redis).__module__:
        logger.info("redis self-test skipped")
        return
    version = str((await redis.info("server")).get("redis_version", "0"))
    if tuple(int(p) for p in (version.split(".") + ["0"])[:2] if p.isdigit()) < (7, 0):
        raise RuntimeError(f"darwin-archivist requires Redis >= 7.0 (got {version})")
    if int(await redis.eval(SELFTEST_SCRIPT, 0)) != 1:
        raise RuntimeError("allow-oom EVAL self-test returned unexpected result")
