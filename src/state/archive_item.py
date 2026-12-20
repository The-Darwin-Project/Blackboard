# BlackBoard/src/state/archive_item.py
# @ai-rules:
# 1. [Pattern]: Fail-closed per-item archival: claim-time ZREM pending -> GET raw -> sha1(raw UTF-8, BEFORE
#    sanitize) -> PG upsert (confirmed) -> report -> deep memory (bool) -> 4-KEY CAS TTL. A Brain write after
#    the claim re-enqueues (pending was cleared) and the CAS misses, so no lost update.
# 2. [Pattern]: H6/D-2 -- a stale-reject upsert (False) is confirmed ONLY by the PG row's raw_sha1 (exact
#    match) or, on legacy NULL rows, a canonical content match (archive_raw_sha1); mismatch quarantines.
# 3. [Gotcha]: Failures are classified by FailureLedger.handle (transient never consumes attempts) and fed to
#    SchemaGuard.observe (42P01/3D000 wedge). Deep-memory False schedules deep_retry, never blocks the TTL.
#    Never import src.agents.*.
from __future__ import annotations

import inspect, json, logging
from typing import Any, NamedTuple

from src.models import EventDocument
from src.state.archive_raw_sha1 import raw_sha1, stale_copy_matches, upsert_with_raw_sha1
from src.state.archive_errors import FailureLedger, is_oom, is_transient
from src.state.archive_keys import ARCHIVE_ATTEMPTS, ARCHIVE_INFLIGHT, ARCHIVE_PENDING
from src.state.archive_lua import CAS_TTL_SCRIPT, CLAIM_SCRIPT
from src.state.blackboard import BlackboardState as BB

logger = logging.getLogger("darwin.archive.consumer")
WARM_TTL_S, MAX_RAW_BYTES = 7 * 86400, 16 * 1024 * 1024
ARCHIVED, SKIPPED, TRANSIENT, FAILED = "archived", "skipped", "transient", "failed"

def _raw_exceeds_limit(raw: str | bytes | bytearray) -> bool:
    if isinstance(raw, (bytes, bytearray)):
        return len(raw) > MAX_RAW_BYTES
    return len(raw) > MAX_RAW_BYTES or (
        len(raw) * 4 > MAX_RAW_BYTES and
        len(raw.encode("utf-8", "surrogatepass")) > MAX_RAW_BYTES
    )

class ItemResult(NamedTuple):
    outcome: str
    stuck: bool = False
    oom: bool = False

class ArchiveItemProcessor:
    def __init__(self, *, redis: Any, event_repo: Any, report_writer: Any, archivist: Any,
                 ledger: FailureLedger, schema_guard: Any = None) -> None:
        self.redis, self.repo, self.report_writer = redis, event_repo, report_writer
        self.archivist, self.ledger, self.schema = archivist, ledger, schema_guard

    async def process(self, event_id: str, source: str, *, oom: bool) -> ItemResult:
        try:
            await self.redis.eval(CLAIM_SCRIPT, 1, ARCHIVE_PENDING, event_id)
            raw = await self.redis.get(f"{BB.EVENT_PREFIX}{event_id}")
            if not raw:
                await self.redis.lrem(source, 1, event_id)
                return ItemResult(SKIPPED)
            if _raw_exceeds_limit(raw):
                raise ValueError(f"raw event payload exceeds {MAX_RAW_BYTES} bytes")
            try:
                raw_doc = json.loads(raw)
            except (json.JSONDecodeError, TypeError, RecursionError) as exc:
                raise ValueError(f"invalid raw event JSON: {type(exc).__name__}") from exc
            if not isinstance(raw_doc, dict):
                raise ValueError("raw event JSON must be an object")
            event = EventDocument(**raw_doc)
            if str(getattr(event.status, "value", event.status)) != "closed":
                await self.redis.lrem(source, 1, event_id)
                return ItemResult(SKIPPED)
            sha = raw_sha1(raw)
            stored = await upsert_with_raw_sha1(self.repo, event, sha, raw_doc=raw_doc)
            if not stored and not await stale_copy_matches(self.repo, event, sha):
                logger.warning("archive %s: stored PG copy differs from warm copy; quarantining",
                               event_id)
                await self.ledger.quarantine(event_id, source)
                return ItemResult(SKIPPED)
            await self.report_writer.write(event, oom=oom)
            if not await self._deep_archive(event):
                await self.ledger.schedule_deep_retry(event_id)
            keys = [f"{BB.EVENT_PREFIX}{event_id}", f"{BB.REPORT_PREFIX}{event_id}", source,
                    ARCHIVE_ATTEMPTS]
            await self.redis.eval(CAS_TTL_SCRIPT, 4, *keys, sha, WARM_TTL_S, event_id)
            return ItemResult(ARCHIVED)
        except Exception as exc:  # noqa: BLE001 -- ledger classifies; the loop survives every item
            return await self._fail(event_id, source, exc)

    async def _fail(self, event_id: str, source: str, exc: BaseException) -> ItemResult:
        if self.schema is not None:
            self.schema.observe(exc)
        retry = is_transient(exc) or is_oom(exc)
        left = not await self.ledger.handle(event_id, source, exc) and source == ARCHIVE_INFLIGHT
        return ItemResult(TRANSIENT if retry else FAILED, stuck=left, oom=is_oom(exc))

    async def _deep_archive(self, event: EventDocument) -> bool:
        try:  # cheap uuid5 existence probe (with_payload/with_vector=False) before LLM archive
            probe = getattr(self.archivist, "has_archived", None)
            if inspect.iscoroutinefunction(probe) and await probe(event.id):
                return True
            return bool(await self.archivist.archive_event(event))
        except Exception as exc:  # noqa: BLE001 -- deep memory is retried from PG via deep_retry
            logger.warning("deep archive %s failed (%s)", event.id, type(exc).__name__)
            return False
