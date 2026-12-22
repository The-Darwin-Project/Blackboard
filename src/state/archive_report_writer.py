# BlackBoard/src/state/archive_report_writer.py
# @ai-rules:
# 1. [Pattern]: Sole closed-report writer when ARCHIVIST_WORKER_EXTERNAL=true. Order: PG closed_reports has it ->
#    done; else copy the existing Redis darwin:report:{id} VERBATIM (keeps observation_summary/indexed_at);
#    else regenerate via BlackboardState.build_report_data stamped with event.closed_at.
# 2. [Constraint]: PG insert is ON CONFLICT DO NOTHING (insert_report_if_absent). Under Redis OOM the regenerated
#    report is written PG-only (no Redis SET/ZADD). Obs cleanup reads SMEMBERS :obs:_names (legacy bounded SCAN
#    fallback lives in obs_keys_for_event) and deletes :obs:* + :obs:_names.
# 3. [Constraint]: <= 100 lines; never import src.agents.*.
"""Archive worker closed-report writer (VMER-2983)."""
from __future__ import annotations

import json
import logging
from typing import Any

from src.state.archive_errors import is_oom
from src.state.archive_keys import OBS_NAMES_SUFFIX
from src.state.blackboard import BlackboardState as BB

logger = logging.getLogger("darwin.archive.report_writer")


class ArchiveReportWriter:
    """Ensures a closed event's report exists in PG (and Redis when memory allows)."""

    def __init__(self, *, redis: Any, blackboard: Any, report_repo: Any) -> None:
        self.redis, self.blackboard, self.repo = redis, blackboard, report_repo

    async def write(self, event: Any, *, oom: bool = False) -> bool:
        """Return True once PG holds the report. Raises on PG failure so the consumer can retry."""
        event_id = event.id
        if self.repo is None:
            return True
        if await self.repo.has_report(event_id):
            await self._cleanup_obs(event_id)
            return True
        legacy = await self._redis_report(event_id)
        if legacy is not None:
            await self.repo.insert_report_if_absent(legacy)
            await self._cleanup_obs(event_id)
            return True
        report = await self.blackboard.build_report_data(
            event, closed_at=getattr(event, "closed_at", None),
        )
        await self.repo.insert_report_if_absent(report)
        if not oom:
            await self._write_redis(event_id, report)
        await self._cleanup_obs(event_id)
        return True

    async def _redis_report(self, event_id: str) -> dict | None:
        try:
            raw = await self.redis.get(f"{BB.REPORT_PREFIX}{event_id}")
        except Exception as exc:  # noqa: BLE001 -- a GET failure just means regenerate
            logger.debug("legacy report GET %s failed (%s)", event_id, type(exc).__name__)
            return None
        if not raw:
            return None
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            logger.warning("legacy report %s is not JSON; regenerating", event_id)
            return None
        return data if isinstance(data, dict) and data.get("event_id") else None

    async def _write_redis(self, event_id: str, report: dict) -> None:
        try:
            await self.redis.set(
                f"{BB.REPORT_PREFIX}{event_id}", json.dumps(report), ex=BB.REPORT_TTL,
            )
            await self.redis.zadd(BB.REPORT_INDEX, {event_id: report.get("indexed_at") or 0})
        except Exception as exc:  # noqa: BLE001 -- PG already holds the report
            level = logging.WARNING if is_oom(exc) else logging.ERROR
            logger.log(
                level, "Redis report write %s skipped (%s); PG-only", event_id, type(exc).__name__,
            )

    async def _cleanup_obs(self, event_id: str) -> None:
        try:
            keys = list((await self.blackboard.obs_keys_for_event(event_id)).values())
            keys.append(f"{BB.OBS_KEY_PREFIX}{event_id}{OBS_NAMES_SUFFIX}")
            await self.redis.delete(*keys)
        except Exception as exc:  # noqa: BLE001 -- obs keys carry their own TTL
            logger.debug("obs cleanup %s failed (%s)", event_id, type(exc).__name__)
