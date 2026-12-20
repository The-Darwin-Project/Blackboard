# BlackBoard/src/state/archive_consumer.py
# @ai-rules:
# 1. [Pattern]: Claim loop -- BLMOVE queue->inflight (batch) -> ArchiveItemProcessor per id. Gate BEFORE claiming
#    (archive_outage.cold_tier_ready): breaker open / schema wedged -> no LMOVE, grow backoff (H2/H3).
#    TRANSIENT and no ARCHIVED -> grow backoff; >=1 ARCHIVED or idle -> reset (C4-N2); worker waits next_delay_s.
# 2. [Pattern]: Memory relief is Redis-only (RELIEF_SCRIPT frees TTL>0, non-pending warm copies; no PG read), so it
#    runs even while the claim gate is closed: forced once if OOM was seen, else ratio-gated. Under OOM the claim
#    tail is processed in place (archive_claim.oom_tail) and forced relief runs (rate-limited in archive_relief).
# 3. [Gotcha]: ANY claim-path exception sets _recover (M8); recover_inflight clears it only after the LMOVE
#    loop completes. boot_recover() never raises (H4: OOM at boot -> OOM drain path). Never import src.agents.*.
from __future__ import annotations

import logging
from typing import Any

from src.state.archive_backoff import Backoff
from src.state.archive_claim import claim_batch, oom_tail
from src.state.archive_errors import FailureLedger, is_oom
from src.state.archive_item import ARCHIVED, TRANSIENT, ArchiveItemProcessor
from src.state.archive_outage import cold_tier_ready
from src.state.archive_keys import ARCHIVE_INFLIGHT, ARCHIVE_QUEUE

logger = logging.getLogger("darwin.archive.consumer")


class ArchiveQueueConsumer:
    def __init__(self, *, redis: Any, event_repo: Any, report_writer: Any, archivist: Any,
                 ledger: FailureLedger | None = None, relief: Any = None, batch: int = 10,
                 block_s: int = 5, pool: Any = None, schema_guard: Any = None,
                 backoff: Backoff | None = None) -> None:
        self.redis, self.relief, self.batch, self.block_s = redis, relief, batch, block_s
        self.ledger, self.pool, self.schema = ledger or FailureLedger(redis), pool, schema_guard
        self.backoff = backoff or Backoff()
        self.items = ArchiveItemProcessor(
            redis=redis, event_repo=event_repo, report_writer=report_writer, archivist=archivist,
            ledger=self.ledger, schema_guard=schema_guard)
        self.oom = self._recover = False

    @property
    def next_delay_s(self) -> float:
        return self.backoff.current

    @property
    def healthy(self) -> bool:
        """False while wedged on a missing table/database (liveness must go stale)."""
        return not (self.schema is not None and self.schema.wedged)

    async def recover_inflight(self) -> int:
        """Requeue every orphaned inflight id (tail); clears _recover only on success."""
        moved = 0
        while await self.redis.lmove(ARCHIVE_INFLIGHT, ARCHIVE_QUEUE, "RIGHT", "RIGHT"):
            moved += 1
        self._recover = False
        return moved

    async def boot_recover(self) -> int:
        """Boot-time recovery that never crash-loops: failures defer recovery to drain_once."""
        try:
            return await self.recover_inflight()
        except Exception as exc:  # noqa: BLE001 -- OOM/Redis blips must not CrashLoop the pod
            self._recover, self.oom = True, is_oom(exc)
            logger.warning("boot inflight recovery deferred (%s, oom=%s)",
                           type(exc).__name__, self.oom)
            return 0

    async def _gated_relief(self) -> None:
        """Claim gate closed (PG down / schema wedged): Redis-only relief still runs."""
        if self.relief is not None:
            forced, self.oom = self.oom, False
            await self.relief.relieve_if_needed(forced=forced)

    async def drain_once(self) -> int:
        """Claim and archive up to `batch` ids; returns successfully archived count."""
        await self.ledger.flush()
        if not await cold_tier_ready(self.pool, self.schema):
            self.backoff.next()
            await self._gated_relief()
            return 0
        try:
            if self._recover:
                await self.recover_inflight()
            claimed = await claim_batch(self.redis, self.batch, self.block_s)
            self.oom = False
        except Exception as exc:
            self._recover = True
            if not is_oom(exc):
                raise
            self.oom, claimed = True, await oom_tail(self.redis)
        if self.oom and self.relief is not None:
            await self.relief.relieve_if_needed(forced=True)
        outcomes = []
        for event_id, source in claimed:
            res = await self.items.process(event_id, source, oom=self.oom)
            self.oom, self._recover = self.oom or res.oom, self._recover or res.stuck
            outcomes.append(res.outcome)
        if not outcomes or ARCHIVED in outcomes:
            self.backoff.reset()
        elif TRANSIENT in outcomes:  # C4-N2: no ARCHIVED item -> never reset under partial outage
            self.backoff.next()
        return sum(o == ARCHIVED for o in outcomes)
