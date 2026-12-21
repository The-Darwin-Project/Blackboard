# BlackBoard/src/archivist_wiring.py
# @ai-rules:
# 1. [Pattern]: Composition root for darwin-archivist: RW ArchiveDatabasePool -> PG repos ->
#    SchemaGuard (forced boot ensure, lazy rate-limited retry) -> consumer + sweeper.
# 2. [Constraint]: Imported lazily by src/archivist_worker.main(); NEVER import src.agents.brain
#    (only Archivist). Heavy imports stay inside build() so module import is side-effect free.
# 3. [Pattern]: Every opened resource registers async close() in `closers` (closed in reverse).
"""darwin-archivist dependency wiring (VMER-2983)."""
from __future__ import annotations

import logging
import os


async def build(redis, closers: list) -> tuple:
    """Return (ArchiveQueueConsumer, ArchiveBackfillSweeper) wired to the RW archive pool."""
    from src.agents.archivist import Archivist
    from src.state import archive_consumer as ac, archive_errors as ae, archive_pool as ap
    from src.state import archive_rebuild as ar, archive_relief as al, archive_report_writer as aw
    from src.state import archive_repo_pg as ep, archive_reports_pg as rp
    from src.state import archive_schema_guard as sg, archive_sweeper as asw
    from src.state.archive_worker_status import WorkerStatusReporter
    from src.state.blackboard import BlackboardState
    pool = ap.ArchiveDatabasePool(read_only=False)
    closers.append(pool.close)
    events, reports = ep.PgEventArchiveRepository(pool), rp.PgReportArchiveRepository(pool)
    guard = sg.SchemaGuard([events.ensure_schema])
    await guard.maybe_ensure(force=True)  # not ready -> consumer re-runs it lazily
    kg_store = None
    if "KG_POSTGRES_HOST" in os.environ:
        if os.environ["KG_POSTGRES_HOST"].strip():
            from src.memory.knowledge_graph import KnowledgeGraphStore
            kg_store = KnowledgeGraphStore(url="")
            closers.append(kg_store.close)
        else:
            logging.getLogger("darwin.archivist.wiring").warning(
                "KG_POSTGRES_HOST is set but blank; disabling KnowledgeGraphStore"
            )
    elif os.getenv("KG_POSTGRES_URL"):
        from src.memory.knowledge_graph import KnowledgeGraphStore
        kg_store = KnowledgeGraphStore(url=os.environ["KG_POSTGRES_URL"])
        closers.append(kg_store.close)
    bb = BlackboardState(redis, archivist_worker_external=True,
                         event_archive_repo=events, report_archive_repo=reports)
    archivist, relief = Archivist(kg_store=kg_store), al.MemoryRelief(redis)
    writer = aw.ArchiveReportWriter(redis=redis, blackboard=bb, report_repo=reports)
    consumer = ac.ArchiveQueueConsumer(
        redis=redis, event_repo=events, report_writer=writer, archivist=archivist,
        ledger=ae.FailureLedger(redis), relief=relief, pool=pool, schema_guard=guard)
    rebuilder = ar.ArchiveRebuilder(redis=redis, event_repo=events, archivist=archivist)
    sweeper = asw.ArchiveBackfillSweeper(redis=redis, event_repo=events, blackboard=bb,
                                         report_repo=reports, relief=relief, rebuilder=rebuilder)
    consumer.status_reporter = WorkerStatusReporter(redis, pool=pool, schema_guard=guard)
    return consumer, sweeper
