# BlackBoard/src/state/archive_sweeper.py
# @ai-rules:
# 1. [Pattern]: Backfill = persisted (score, member) keyset scan of darwin:event:closed
#    (ZsetKeysetCursor "backfill"); the cursor advances BEFORE a page is processed so a poison doc
#    cannot stall the scan. Cheap TTL/STRLEN/ZSCORE pipeline first; GET only TTL-less,
#    non-pending, non-dead survivors in byte-budgeted chunks (archive_sweep_fetch).
# 2. [Pattern]: L1 -- PG doc_version == Redis doc_version AND raw_sha1 match (D-2; legacy NULL -> canonical
#    digest) (and PG report present when a report repo is wired) -> 4-KEY CAS TTL directly (no re-enqueue); PG absent/older -> shared
#    _coalesce_archive_script (ZADD NX pending + LPUSH) capped per tick.
# 3. [Pattern]: >7d PG-verified index trim (closed + reports index) delegated to
#    archive_sweep_trim.trim_index (persisted per-index cursor; alive-old head never blocks).
# 4. [Constraint]: <= 100 lines; never import src.agents.*; every sub-step is isolated (logged).
from __future__ import annotations

import hashlib
import logging
import time
from typing import Any

from src.state.archive_lua import CAS_TTL_SCRIPT
from src.state.archive_raw_sha1 import stored_raw_sha1s, warm_copy_confirmed
from src.state.archive_sweep_fetch import cheap_candidates, fetch_docs, safe_doc_version
from src.state.archive_sweep_scan import ZsetKeysetCursor
from src.state.archive_sweep_trim import trim_index
from src.state.blackboard import BlackboardState as BB

logger = logging.getLogger("darwin.archive.sweeper")
WARM_TTL_S, PRUNE_AGE_S = 7 * 86400, 90 * 86400
TRIM_INDEXES = ((BB.EVENT_CLOSED, BB.EVENT_PREFIX), (BB.REPORT_INDEX, BB.REPORT_PREFIX))


class ArchiveBackfillSweeper:
    def __init__(self, *, redis: Any, event_repo: Any, blackboard: Any, report_repo: Any = None,
                 relief: Any = None, rebuilder: Any = None, batch: int = 200,
                 max_batches: int = 25, enqueue_cap: int = 500) -> None:
        self.redis, self.repo, self.bb = redis, event_repo, blackboard
        self.report_repo = report_repo
        self.relief, self.rebuilder = relief, rebuilder
        self.batch, self.max_batches, self.enqueue_cap = batch, max_batches, enqueue_cap
        self._backfill_cursor = ZsetKeysetCursor(redis, BB.EVENT_CLOSED, "backfill")

    async def sweep_once(self) -> dict[str, Any]:
        stats: dict[str, Any] = {}
        steps = [("backfill", self._backfill), ("trim", self._trim), ("prune", self._prune)]
        if self.relief is not None:
            steps.append(("relief", self.relief.relieve_if_needed))
        if self.rebuilder is not None:
            steps.append(("deep_retry", self.rebuilder.drain_deep_retry))
            steps.append(("rebuild", self.rebuilder.rebuild_if_requested))
        for name, step in steps:
            try:
                stats[name] = await step()
            except Exception as exc:  # noqa: BLE001 -- a failing sub-step must not starve others
                logger.warning("sweeper %s failed (%s): %s", name, type(exc).__name__, exc)
        return stats

    async def _backfill(self) -> dict[str, int]:
        stats = {"ttl_set": 0, "enqueued": 0}
        for _ in range(self.max_batches):
            rows = await self._backfill_cursor.next_page(self.batch)
            await self._backfill_cursor.advance(rows, self.batch)
            cands = await cheap_candidates(self.redis, rows, BB.EVENT_PREFIX,
                                           BB.ARCHIVE_PENDING, BB.ARCHIVE_DEAD)
            async for docs in fetch_docs(self.redis, cands, BB.EVENT_PREFIX):
                await self._reconcile(docs, stats)
            if len(rows) < self.batch or stats["enqueued"] >= self.enqueue_cap:
                break
        return stats

    async def _reconcile(self, docs: dict[str, str], stats: dict[str, int]) -> None:
        pg = await self.repo.get_doc_versions(list(docs)) if docs else {}
        shas = await stored_raw_sha1s(self.repo, pg)  # D-2: exact raw match, not version alone
        for eid, raw in docs.items():
            sha = hashlib.sha1(raw.encode("utf-8")).hexdigest()
            doc_ver = safe_doc_version(raw)
            if doc_ver is not None and pg.get(eid) is not None and pg[eid] == doc_ver \
                    and (self.report_repo is None or await self.report_repo.has_report(eid)) \
                    and await warm_copy_confirmed(self.repo, raw, sha, shas.get(eid)):
                keys = [f"{BB.EVENT_PREFIX}{eid}", f"{BB.REPORT_PREFIX}{eid}",
                        BB.ARCHIVE_INFLIGHT, BB.ARCHIVE_ATTEMPTS]
                await self.redis.eval(CAS_TTL_SCRIPT, 4, *keys, sha, WARM_TTL_S, eid)
                stats["ttl_set"] += 1
            elif stats["enqueued"] < self.enqueue_cap:
                await self.bb._coalesce_archive_script(keys=[BB.ARCHIVE_PENDING, BB.ARCHIVE_QUEUE],
                                                       args=[time.time(), eid])
                stats["enqueued"] += 1

    async def _trim(self) -> int:
        trimmed = 0
        for index, prefix in TRIM_INDEXES:
            if index == BB.REPORT_INDEX and self.report_repo is None:
                continue  # without a cold report tier the hot list prunes its own expired ids
            trimmed += await trim_index(self.redis, self.repo, index, prefix,
                                        batch=self.batch, max_batches=self.max_batches)
        return trimmed

    async def _prune(self) -> int:
        prune = getattr(self.repo, "prune_binary_payloads", None)
        return int(await prune(older_than_s=PRUNE_AGE_S, limit=100)) if prune else 0
