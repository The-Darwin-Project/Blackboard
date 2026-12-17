# BlackBoard/src/memory/knowledge_graph.py
# @ai-rules:
# 1. [Constraint]: Uses asyncpg for Postgres. Adjacency table model (kg_entities + kg_relationships).
# 2. [Pattern]: Lazy init via _ensure_initialized(). Creates tables on first use (idempotent DDL).
# 3. [Pattern]: All public methods fail-open (try/except, log warning, return empty). Never raises. (Note: get_full_graph validates entity_types via ValueError before failing open on DB/runtime errors).
# 4. [Constraint]: Node identity via INSERT ON CONFLICT UPDATE on natural keys.
# 5. [Pattern]: Parameterized queries only. Never string-interpolate user data into SQL.
# 6. [Pattern]: Service entity resolution (_resolve_service_id) — fuzzy ILIKE match on bare name,
#    ranked by relationship count. Belt: read path resolves before query. Suspenders: write path
#    resolves before upsert, rewrites relationship IDs via resolved_ids map.
# 7. [Pattern]: list_services() and get_service_detail() are read-only KG API methods for Cortex UI.
#    list_services returns 7-day filtered services with relationship counts (ORDER BY relationship_count DESC).
#    get_service_detail reuses query_related() for bidirectional relationship lookup.
# 8. [Constraint]: Two semaphores share one pool (max_size=4). _KG_SEMAPHORE
#    (internal: upsert_entities, has_entity, query_related, _resolve_service_id)
#    is uncapped relative to pool size. _KG_PUBLIC_SEMAPHORE (unauthenticated
#    REST reads: list_services, get_service_detail, get_stats, get_full_graph, get_full_graph_with_status) is capped well
#    below pool max_size so bursty public polling can never claim every
#    connection -- internal writes always have at least one free to acquire.
#    Do not raise _KG_PUBLIC_SEMAPHORE's count above (pool max_size - 1), and
#    do not add a write path gated by it. Always acquire via the _acquire()
#    helper and wrap every query in _with_timeout() -- a hung Postgres must
#    never hang a caller.
"""
Async Knowledge Graph adapter for Postgres (adjacency tables).

Stores entity relationships extracted from archived events. Fail-open:
all errors logged, never raised. Postgres unavailability does not block
event closure or archival.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
from contextlib import asynccontextmanager
from typing import Any

from ..utils.pii_redaction import redact_pii
from ..utils.prompt_sanitize import strip_all_xml_tags, _CALL_TAG_RE

logger = logging.getLogger(__name__)

KG_POSTGRES_URL = os.getenv("KG_POSTGRES_URL", "")

_VALID_ENTITY_TYPE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# Pool max_size is 4, but up to MAX_ACTIVE_EVENTS (default 20) workers may
# call KG methods concurrently. Bound concurrent pool.acquire() waiters to
# 2x pool size so excess callers fail fast via the existing timeout wrappers
# instead of queuing unboundedly on pool contention.
_KG_SEMAPHORE = asyncio.Semaphore(8)

# Separate, smaller semaphore for the unauthenticated public REST read
# endpoints (list_services, get_service_detail, get_stats). These are polled
# by every open Cortex UI browser tab. Sharing _KG_SEMAPHORE's budget (8, on
# a 4-connection pool) let public polling fill every physical connection and
# starve the internal write-critical path (upsert_entities, used by event
# archival). Capped at 2 -- strictly below the pool's max_size of 4 -- so
# public reads can never hold more than half the pool, guaranteeing internal
# callers always have a connection to acquire.
_KG_PUBLIC_SEMAPHORE = asyncio.Semaphore(2)

KG_ACQUIRE_TIMEOUT_SECONDS = float(os.getenv("KG_ACQUIRE_TIMEOUT_SECONDS", "5"))
KG_QUERY_TIMEOUT_SECONDS = float(os.getenv("KG_QUERY_TIMEOUT_SECONDS", "5"))


async def _with_timeout(coro: Any) -> Any:
    """Bound an asyncpg query so a hung/slow Postgres never hangs a caller forever."""
    return await asyncio.wait_for(coro, timeout=KG_QUERY_TIMEOUT_SECONDS)

@asynccontextmanager
async def _acquire_public_slot():
    await asyncio.wait_for(_KG_PUBLIC_SEMAPHORE.acquire(), timeout=KG_ACQUIRE_TIMEOUT_SECONDS)
    try:
        yield
    finally:
        _KG_PUBLIC_SEMAPHORE.release()


@asynccontextmanager
async def _acquire(pool: Any):
    """Acquire a pooled connection with a bounded wait, guaranteeing release.

    Uses asyncpg's native `timeout=` kwarg on pool.acquire() rather than
    wrapping acquire_ctx.__aenter__() in asyncio.wait_for(): wrapping it
    externally can let wait_for's timeout fire after asyncpg has internally
    claimed a connection but before __aenter__ returns it, leaking the
    connection since __aexit__ is never reached. asyncpg applies the timeout
    inside its own acquire path, so a timeout there never leaks a connection.
    """
    async with pool.acquire(timeout=KG_ACQUIRE_TIMEOUT_SECONDS) as conn:
        yield conn

# Free-text entity/relationship fields originate from LLM extraction over
# agent output and are persisted with no TTL. graph_recall.py sanitizes on
# read, but that is the only current consumer of query_related -- any future
# reader would inherit unsanitized data. Strip tag-like sequences at write
# time too, as defense-in-depth.

def _sanitize(text: Any) -> str:
    """Strip tag-like sequences from a string before it is persisted."""
    if not isinstance(text, str):
        text = "" if text is None else str(text)
    
    text = text.replace("\x00", "")
    text = strip_all_xml_tags(text)
    text = redact_pii(text)
    return _CALL_TAG_RE.sub("[call:", text)


_SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS kg_entities (
    id SERIAL PRIMARY KEY,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    properties JSONB DEFAULT '{}',
    summary TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    last_seen TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(entity_type, entity_id)
);

CREATE TABLE IF NOT EXISTS kg_relationships (
    id SERIAL PRIMARY KEY,
    from_entity_type TEXT NOT NULL,
    from_entity_id TEXT NOT NULL,
    rel_type TEXT NOT NULL,
    to_entity_type TEXT NOT NULL,
    to_entity_id TEXT NOT NULL,
    evidence TEXT DEFAULT '',
    source_event_id TEXT DEFAULT '',
    source_event_ids JSONB DEFAULT '[]'::jsonb,
    weight REAL DEFAULT 1.0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    last_seen TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(from_entity_type, from_entity_id, rel_type, to_entity_type, to_entity_id)
);

CREATE INDEX IF NOT EXISTS idx_kg_entities_lookup ON kg_entities(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_kg_rel_from ON kg_relationships(from_entity_type, from_entity_id);
CREATE INDEX IF NOT EXISTS idx_kg_entities_last_seen ON kg_entities(last_seen DESC);
CREATE INDEX IF NOT EXISTS idx_kg_rel_to ON kg_relationships(to_entity_type, to_entity_id);
CREATE INDEX IF NOT EXISTS idx_kg_rel_last_seen ON kg_relationships(last_seen DESC);

ALTER TABLE kg_entities ADD COLUMN IF NOT EXISTS summary TEXT DEFAULT '';
ALTER TABLE kg_relationships ADD COLUMN IF NOT EXISTS evidence TEXT DEFAULT '';
ALTER TABLE kg_relationships ADD COLUMN IF NOT EXISTS source_event_id TEXT DEFAULT '';
ALTER TABLE kg_relationships ADD COLUMN IF NOT EXISTS source_event_ids JSONB DEFAULT '[]'::jsonb;
ALTER TABLE kg_relationships ADD COLUMN IF NOT EXISTS weight REAL DEFAULT 1.0;
"""


class KnowledgeGraphStore:
    """Async Postgres knowledge graph using adjacency tables."""

    def __init__(self, url: str = ""):
        self._url = url or KG_POSTGRES_URL
        self._pool = None
        self._initialized = False
        self._init_lock: Any = None

    async def _ensure_initialized(self) -> bool:
        if self._initialized:
            return True
        if not self._url:
            return False
        if self._init_lock is None:
            self._init_lock = asyncio.Lock()
        async with self._init_lock:
            if self._initialized:
                return True
            try:
                import asyncpg

                pool = await asyncpg.create_pool(self._url, min_size=1, max_size=4)
                try:
                    async with _acquire(pool) as conn:
                        await _with_timeout(conn.execute(_SCHEMA_DDL))
                except Exception:
                    await pool.close()
                    raise
                self._pool = pool
                self._initialized = True
                logger.info("KnowledgeGraphStore initialized (postgres)")
                return True
            except Exception as e:
                logger.warning("KnowledgeGraphStore init failed (non-fatal): %s", e)
                return False

    async def close(self) -> None:
        if self._pool:
            await self._pool.close()
            self._pool = None
            self._initialized = False

    async def upsert_entities(
        self,
        entities: list[Any],
        relationships: list[Any],
    ) -> None:
        """Upsert entities and relationships. Idempotent."""
        try:
            if not await self._ensure_initialized():
                return

            async with _KG_SEMAPHORE, _acquire(self._pool) as conn:
                resolved_ids: dict[str, str] = {}
                for entity in entities:
                    is_dict = isinstance(entity, dict)
                    etype = entity.get("type", "Node") if is_dict else getattr(entity, "type", "Node")
                    eid = _sanitize(entity.get("id", "") if is_dict else getattr(entity, "id", ""))
                    props = (entity.get("properties") if is_dict else getattr(entity, "properties", None)) or {}
                    
                    summary_raw = entity.get("summary", "") if is_dict else getattr(entity, "summary", "")
                    if not summary_raw:
                        summary_raw = props.get("summary", "")
                    summary = _sanitize(summary_raw)
                    
                    props = {_sanitize(k): _sanitize(v) for k, v in props.items() if _sanitize(k)}

                    if not _VALID_ENTITY_TYPE_RE.match(etype):
                        logger.warning("Skipping entity with invalid type: %s", repr(etype))
                        continue

                    if etype == "Service":
                        canonical = await self._resolve_service_id(conn, eid)
                        if canonical != eid:
                            logger.debug("Write-time alias: %s -> %s", eid, canonical)
                            resolved_ids[eid] = canonical
                            eid = canonical

                    import json
                    await _with_timeout(conn.execute(
                        """
                        INSERT INTO kg_entities (entity_type, entity_id, properties, summary)
                        VALUES ($1, $2, $3::jsonb, $4)
                        ON CONFLICT (entity_type, entity_id)
                        DO UPDATE SET properties = COALESCE(kg_entities.properties, '{}'::jsonb) || $3::jsonb,
                                      summary = COALESCE(NULLIF($4, ''), kg_entities.summary),
                                      last_seen = NOW()
                        """,
                        etype, eid, json.dumps(props), summary
                    ))

                for rel in relationships:
                    is_dict = isinstance(rel, dict)
                    from_type = rel.get("from_type", "Node") if is_dict else getattr(rel, "from_type", "Node")
                    from_id = _sanitize(rel.get("from_id", "") if is_dict else getattr(rel, "from_id", ""))
                    rel_type = rel.get("rel_type", "RELATED_TO") if is_dict else getattr(rel, "rel_type", "RELATED_TO")
                    to_type = rel.get("to_type", "Node") if is_dict else getattr(rel, "to_type", "Node")
                    to_id = _sanitize(rel.get("to_id", "") if is_dict else getattr(rel, "to_id", ""))
                    
                    evidence = _sanitize(rel.get("evidence", "") if is_dict else getattr(rel, "evidence", ""))[:200]
                    source_event_id = _sanitize(rel.get("source_event_id", "") if is_dict else getattr(rel, "source_event_id", ""))

                    if from_type == "Service":
                        from_id = resolved_ids.get(from_id, from_id)
                    if to_type == "Service":
                        to_id = resolved_ids.get(to_id, to_id)

                    if not all(_VALID_ENTITY_TYPE_RE.match(t) for t in (from_type, to_type, rel_type)):
                        logger.warning("Skipping relationship with invalid types: %s->%s->%s", repr(from_type), repr(rel_type), repr(to_type))
                        continue

                    await _with_timeout(conn.execute(
                        """
                        INSERT INTO kg_relationships (from_entity_type, from_entity_id, rel_type, to_entity_type, to_entity_id, evidence, source_event_id, source_event_ids, weight)
                        VALUES ($1, $2, $3, $4, $5, $6, $7, CASE WHEN $7::text <> '' THEN jsonb_build_array($7::text) ELSE '[]'::jsonb END, 1.0)
                        ON CONFLICT (from_entity_type, from_entity_id, rel_type, to_entity_type, to_entity_id)
                        DO UPDATE SET
                            evidence = COALESCE(NULLIF($6, ''), kg_relationships.evidence),
                            source_event_id = COALESCE(NULLIF($7, ''), kg_relationships.source_event_id),
                            weight = CASE WHEN $7::text <> '' AND NOT (COALESCE(kg_relationships.source_event_ids, '[]'::jsonb) ? $7::text) THEN COALESCE(kg_relationships.weight, 1.0) + 1.0 ELSE COALESCE(kg_relationships.weight, 1.0) END,
                            source_event_ids = CASE WHEN $7::text <> '' AND NOT (COALESCE(kg_relationships.source_event_ids, '[]'::jsonb) ? $7::text) THEN COALESCE(kg_relationships.source_event_ids, '[]'::jsonb) || to_jsonb($7::text) ELSE COALESCE(kg_relationships.source_event_ids, '[]'::jsonb) END,
                            last_seen = NOW()
                        """,
                        from_type, from_id, rel_type, to_type, to_id, evidence, source_event_id
                    ))

            logger.info(
                "Knowledge graph: wrote %d entities, %d relationships",
                len(entities), len(relationships),
            )
        except Exception as e:
            logger.warning("Knowledge graph upsert failed (non-fatal): %s", e)

    async def query_related(
        self,
        entity_type: str,
        entity_id: str,
        depth: int = 1,
        days: int = 7,
    ) -> list[dict[str, Any]]:
        """Find entities related to a given node (1-hop by default).

        Uses exact match first; falls back to fuzzy resolution for Service
        entities when exact match yields no results (handles name variants
        like "Blackboard" vs "darwin-blackboard").
        """
        try:
            if not await self._ensure_initialized():
                return []

            async with _KG_SEMAPHORE, _acquire(self._pool) as conn:
                resolved_id = entity_id
                if entity_type == "Service":
                    resolved_id = await self._resolve_service_id(conn, entity_id)

                rows = await _with_timeout(conn.fetch(
                    """
                    SELECT e.entity_type, e.entity_id, e.properties, r.rel_type
                    FROM kg_relationships r
                    JOIN kg_entities e ON (e.entity_type = r.to_entity_type AND e.entity_id = r.to_entity_id)
                    WHERE r.from_entity_type = $1 AND r.from_entity_id = $2
                        AND e.last_seen > NOW() - make_interval(days => $3)
                    UNION
                    SELECT e.entity_type, e.entity_id, e.properties, r.rel_type
                    FROM kg_relationships r
                    JOIN kg_entities e ON (e.entity_type = r.from_entity_type AND e.entity_id = r.from_entity_id)
                    WHERE r.to_entity_type = $1 AND r.to_entity_id = $2
                        AND e.last_seen > NOW() - make_interval(days => $3)
                    """,
                    entity_type, resolved_id, days,
                ))
                return [dict(row) for row in rows]
        except Exception as e:
            logger.warning("Knowledge graph query failed (non-fatal): %s", e)
            return []

    async def _resolve_service_id(
        self, conn: Any, entity_id: str,
    ) -> str:
        """Resolve a service entity_id to the canonical ID with the most relationships.

        Handles name variants: "service:Blackboard" may need to resolve to
        "service:darwin-blackboard" (seeded from Qdrant archives). Extracts the
        bare name from "service:<name>" and searches ILIKE for variants.
        Returns the variant with the most relationships, or the original ID
        if no better match exists.
        """
        bare = entity_id.removeprefix("service:").lower()
        if "/" in bare:
            bare = bare.rsplit("/", 1)[-1]
        if not bare:
            return entity_id

        bare = bare.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

        row = await _with_timeout(conn.fetchrow(
            "SELECT 1 FROM kg_entities WHERE entity_type = 'Service' AND entity_id = $1",
            entity_id,
        ))
        if row:
            rel_count = await _with_timeout(conn.fetchval(
                """
                SELECT count(*) FROM kg_relationships
                WHERE (from_entity_type = 'Service' AND from_entity_id = $1)
                   OR (to_entity_type = 'Service' AND to_entity_id = $1)
                """,
                entity_id,
            ))
            if rel_count and rel_count >= 2:
                return entity_id

        candidate = await _with_timeout(conn.fetchrow(
            """
            SELECT e.entity_id, count(r.id) as rel_count
            FROM kg_entities e
            LEFT JOIN kg_relationships r ON (
                (r.from_entity_type = 'Service' AND r.from_entity_id = e.entity_id)
                OR (r.to_entity_type = 'Service' AND r.to_entity_id = e.entity_id)
            )
            WHERE e.entity_type = 'Service'
              AND LOWER(e.entity_id) LIKE $1 ESCAPE '\\'
            GROUP BY e.entity_id
            ORDER BY rel_count DESC
            LIMIT 1
            """,
            f"%{bare}%",
        ))
        if candidate and (candidate.get("rel_count") or 0) > 0:
            resolved = candidate["entity_id"]
            if resolved and resolved != entity_id:
                logger.debug(
                    "Service resolution: %s -> %s",
                    entity_id, resolved
                )
                return resolved

        return entity_id

    async def has_entity(self, entity_type: str, entity_id: str) -> bool:
        """Check if an entity exists (with fuzzy resolution for Services)."""
        try:
            if not await self._ensure_initialized():
                return False

            async with _KG_SEMAPHORE, _acquire(self._pool) as conn:
                if entity_type == "Service":
                    resolved = await self._resolve_service_id(conn, entity_id)
                    row = await _with_timeout(conn.fetchrow(
                        "SELECT 1 FROM kg_entities WHERE entity_type = $1 AND entity_id = $2",
                        entity_type, resolved,
                    ))
                else:
                    row = await _with_timeout(conn.fetchrow(
                        "SELECT 1 FROM kg_entities WHERE entity_type = $1 AND entity_id = $2",
                        entity_type, entity_id,
                    ))
                return row is not None
        except Exception as e:
            logger.warning("Knowledge graph has_entity failed (non-fatal): %s", e)
            return False

    async def list_services(self, days: int = 7) -> list[dict]:
        """List all Service entities seen in last N days with relationship counts."""
        try:
            if not await self._ensure_initialized():
                return []
            async with _acquire_public_slot(), _acquire(self._pool) as conn:
                rows = await _with_timeout(conn.fetch("""
                    SELECT e.entity_id, e.properties, e.last_seen,
                           count(r.id) as relationship_count
                    FROM kg_entities e
                    LEFT JOIN kg_relationships r ON (
                        (r.from_entity_type = 'Service' AND r.from_entity_id = e.entity_id)
                        OR (r.to_entity_type = 'Service' AND r.to_entity_id = e.entity_id)
                    )
                    WHERE e.entity_type = 'Service' AND e.last_seen > NOW() - make_interval(days => $1)
                    GROUP BY e.id
                    ORDER BY relationship_count DESC
                """, days))
                return [dict(row) for row in rows]
        except Exception as e:
            logger.warning("KG list_services failed (non-fatal): %s", e)
            return []

    async def get_service_detail(self, entity_id: str, days: int = 7) -> dict | None:
        """Get a single service with all its relationships (both directions)."""
        try:
            if not await self._ensure_initialized():
                return None
            async with _acquire_public_slot(), _acquire(self._pool) as conn:
                entity_row = await _with_timeout(conn.fetchrow(
                    "SELECT entity_id, properties, last_seen FROM kg_entities "
                    "WHERE entity_type = 'Service' AND entity_id = $1",
                    entity_id,
                ))
                if not entity_row:
                    return None
                rows = await _with_timeout(conn.fetch(
                    """
                    SELECT e.entity_type, e.entity_id, e.properties, r.rel_type, 'outgoing' as direction
                    FROM kg_relationships r
                    JOIN kg_entities e ON (e.entity_type = r.to_entity_type AND e.entity_id = r.to_entity_id)
                    WHERE r.from_entity_type = 'Service' AND r.from_entity_id = $1
                        AND e.last_seen > NOW() - make_interval(days => $2)
                    UNION
                    SELECT e.entity_type, e.entity_id, e.properties, r.rel_type, 'incoming' as direction
                    FROM kg_relationships r
                    JOIN kg_entities e ON (e.entity_type = r.from_entity_type AND e.entity_id = r.from_entity_id)
                    WHERE r.to_entity_type = 'Service' AND r.to_entity_id = $1
                        AND e.last_seen > NOW() - make_interval(days => $2)
                    """,
                    entity_id, days,
                ))
                return {
                    "entity_id": entity_row["entity_id"],
                    "properties": entity_row["properties"],
                    "last_seen": str(entity_row["last_seen"]),
                    "relationships": [dict(row) for row in rows],
                }
        except Exception as e:
            logger.warning("KG get_service_detail failed (non-fatal): %s", e)
            return None

    async def get_stats(self) -> dict:
        """Aggregate counts by entity type and relationship type."""
        try:
            if not await self._ensure_initialized():
                return {"entities": {}, "relationships": {}, "last_updated": None}
            async with _acquire_public_slot(), _acquire(self._pool) as conn:
                entity_rows = await _with_timeout(conn.fetch(
                    "SELECT entity_type, count(*) as cnt FROM kg_entities GROUP BY entity_type"
                ))
                rel_rows = await _with_timeout(conn.fetch(
                    "SELECT rel_type, count(*) as cnt FROM kg_relationships GROUP BY rel_type"
                ))
                last_row = await _with_timeout(conn.fetchrow(
                    "SELECT max(last_seen) as latest FROM kg_entities"
                ))
            return {
                "entities": {r["entity_type"]: r["cnt"] for r in entity_rows},
                "relationships": {r["rel_type"]: r["cnt"] for r in rel_rows},
                "last_updated": str(last_row["latest"]) if last_row and last_row["latest"] else None,
            }
        except Exception as e:
            logger.warning("KG get_stats failed (non-fatal): %s", e)
            return {"entities": {}, "relationships": {}, "last_updated": None}

    async def health_check(self) -> bool:
        """Verify Postgres is reachable."""
        try:
            if not await self._ensure_initialized():
                return False

            async with _KG_SEMAPHORE, _acquire(self._pool) as conn:
                row = await _with_timeout(conn.fetchrow("SELECT 1 AS ok"))
                return row is not None and row["ok"] == 1
        except Exception as e:
            logger.warning("Knowledge graph health check failed: %s", e)
            return False

    async def get_full_graph_with_status(
        self,
        days: int = 30,
        include_events: bool = True,
        entity_types: list[str] | None = None,
        limit_entities: int = 2000,
        limit_relationships: int = 5000,
    ) -> tuple[dict[str, Any], bool]:
        if entity_types:
            for et in entity_types:
                if not _VALID_ENTITY_TYPE_RE.match(et):
                    logger.warning("Invalid entity type in get_full_graph: %s", repr(et))
                    raise ValueError(f"Invalid entity type in get_full_graph: {et}")
                    
        try:
            if not await self._ensure_initialized():
                return {"entities": [], "relationships": []}, True
                
            async with _acquire_public_slot(), _acquire(self._pool) as conn:
                entity_query = """
                    SELECT entity_type, entity_id, properties, summary, last_seen
                    FROM kg_entities
                    WHERE last_seen > NOW() - make_interval(days => $1)
                """
                args_e = [days]
                if not include_events:
                    entity_query += " AND entity_type != 'Event'"
                if entity_types:
                    # use ANY($2)
                    entity_query += " AND entity_type = ANY($2::text[])"
                    args_e.append(entity_types)
                args_e.append(limit_entities)
                entity_query += f" ORDER BY last_seen DESC LIMIT ${len(args_e)}"

                rows_e = await _with_timeout(conn.fetch(entity_query, *args_e))

                rel_query = """
                    SELECT from_entity_type, from_entity_id, rel_type, to_entity_type, to_entity_id, evidence, source_event_id, source_event_ids, weight, last_seen
                    FROM kg_relationships
                    WHERE last_seen > NOW() - make_interval(days => $1)
                """
                args_r = [days]
                if not include_events:
                    rel_query += " AND from_entity_type != 'Event' AND to_entity_type != 'Event'"
                if entity_types:
                    rel_query += " AND from_entity_type = ANY($2::text[]) AND to_entity_type = ANY($2::text[])"
                    if len(args_r) == 1:
                        args_r.append(entity_types)
                args_r.append(limit_relationships)
                rel_query += f" ORDER BY last_seen DESC LIMIT ${len(args_r)}"

                rows_r = await _with_timeout(conn.fetch(rel_query, *args_r))

                import json
                entities = []
                for row in rows_e:
                    d = dict(row)
                    if isinstance(d.get("properties"), str):
                        try:
                            d["properties"] = json.loads(d["properties"])
                        except Exception:
                            d["properties"] = {}
                    d["last_seen"] = d["last_seen"].isoformat() if hasattr(d["last_seen"], "isoformat") else str(d["last_seen"])
                    entities.append(d)

                rels = []
                for row in rows_r:
                    d = dict(row)
                    if isinstance(d.get("source_event_ids"), str):
                        try:
                            d["source_event_ids"] = json.loads(d["source_event_ids"])
                        except Exception:
                            d["source_event_ids"] = []
                    d["last_seen"] = d["last_seen"].isoformat() if hasattr(d["last_seen"], "isoformat") else str(d["last_seen"])
                    rels.append(d)

            return {"entities": entities, "relationships": rels}, False
        except Exception as e:
            logger.warning("Knowledge graph get_full_graph failed (non-fatal): %s", e)
            return {"entities": [], "relationships": []}, True

    async def get_full_graph(
        self,
        days: int = 30,
        include_events: bool = True,
        entity_types: list[str] | None = None,
        limit_entities: int = 2000,
        limit_relationships: int = 5000,
    ) -> dict[str, Any]:
        graph_dict, degraded = await self.get_full_graph_with_status(
            days=days,
            include_events=include_events,
            entity_types=entity_types,
            limit_entities=limit_entities,
            limit_relationships=limit_relationships
        )
        return graph_dict
