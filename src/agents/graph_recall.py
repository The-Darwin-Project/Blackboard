# BlackBoard/src/agents/graph_recall.py
# @ai-rules:
# 1. [Constraint]: Fail-open on ALL errors. Never raises. Returns None on failure.
# 2. [Pattern]: 3s total timeout via asyncio.wait_for. Fail-open on timeout.
# 3. [Constraint]: Output capped at ~2000 tokens (~8000 chars). Truncates oldest relationships.
# 4. [Pattern]: Returns None when graph is empty/insufficient — caller falls back to Qdrant.
# 5. [Gotcha]: kg_store may be None (KG_POSTGRES_URL not set). Check before querying.
# 6. [Pattern]: Uses <prior_knowledge> XML fence for SI injection (volatile=true).
"""
Graph recall module for pre-generation knowledge injection.

Queries the Postgres knowledge graph for entities related to the current
event's service, formats results as structured markdown inside a
<prior_knowledge> fence, and returns it for SI injection. Fail-open:
returns None on any error, letting the caller fall back to Qdrant.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from typing import TYPE_CHECKING, Any
from ..utils.prompt_sanitize import sanitize_untrusted_line, strip_all_xml_tags

if TYPE_CHECKING:
    from ..memory.knowledge_graph import KnowledgeGraphStore

logger = logging.getLogger(__name__)


def _clean_neuron_id(raw_val: Any, prefix: str) -> str:
    if raw_val is None:
        return ""
    pre = sanitize_untrusted_line(str(raw_val), max_len=640, redact=False)
    cleaned = sanitize_untrusted_line(strip_all_xml_tags(pre), max_len=160, redact=True).strip()
    cleaned = re.sub(r"\s+", "_", cleaned)
    if not cleaned:
        return ""
    nid = cleaned if cleaned.startswith(f"{prefix}:") else f"{prefix}:{cleaned}"
    return nid[:160]

_GRAPH_RECALL_TIMEOUT = float(os.getenv("GRAPH_RECALL_TIMEOUT", "3"))
_MAX_RESULT_CHARS = int(os.getenv("GRAPH_RECALL_MAX_CHARS", "8000"))
_MIN_USEFUL_ENTITIES = int(os.getenv("GRAPH_RECALL_MIN_ENTITIES", "2"))
_SKIP_SERVICES = frozenset({"general", "system", ""})

_FENCE_CLOSE_RE = re.compile(r"</prior_knowledge>", re.IGNORECASE)

# Entity properties originate from free-text agent output run through an LLM
# extractor that only constrains JSON *shape*, not content, then persist in
# Postgres with no TTL -- stripping only "</prior_knowledge>" is not enough to
# stop tag/fence-based prompt injection (same class of bug as brain.py's
# _sanitize_override_reason). Blanket-strip all tag-like sequences instead.
_TAG_RE = re.compile(r"<[^>]+>")


def _sanitize(text: Any) -> str:
    """Strip tag-like sequences from KG-derived text before it enters the SI fence."""
    if not isinstance(text, str):
        return "" if text is None else _TAG_RE.sub("", str(text))
    return _TAG_RE.sub("", text)


async def get_graph_context(
    kg_store: KnowledgeGraphStore | None,
    service: str,
    event_source: str = "",
    domain: str = "",
    recalled_out: list[tuple[str, str]] | None = None,
) -> str | None:
    """Query the knowledge graph for service-related context.

    Returns a formatted <prior_knowledge> fence block for SI injection,
    or None if the graph is empty/unavailable (triggering Qdrant fallback).
    """
    if not kg_store or not service or service.lower() in _SKIP_SERVICES:
        return None

    from .graph_translator import translate_to_lookups
    lookups = translate_to_lookups(service=service, event_source=event_source, domain=domain)
    if not lookups:
        return None

    try:
        entity_type, entity_id = lookups[0]
        related = await asyncio.wait_for(
            kg_store.query_related(entity_type, entity_id),
            timeout=_GRAPH_RECALL_TIMEOUT,
        )
        if len(related) < _MIN_USEFUL_ENTITIES:
            logger.debug(
                "Graph recall: insufficient entities (%d) for service=%s, falling back",
                len(related), service,
            )
            return None
        return _format_graph_context(related, service, recalled_out=recalled_out, focal_entity_id=entity_id)
    except asyncio.TimeoutError:
        logger.warning(
            "Graph recall timed out after %ss for service=%s",
            _GRAPH_RECALL_TIMEOUT, service,
        )
        return None
    except Exception as e:
        logger.warning("Graph recall query failed (non-fatal): %s", e)
        return None


def _format_graph_context(
    related: list[dict[str, Any]],
    service: str,
    *,
    recalled_out: list[tuple[str, str]] | None = None,
    focal_entity_id: str | None = None,
) -> str | None:
    """Format graph query results as a prior_knowledge fence block."""
    focal_nid = _clean_neuron_id(focal_entity_id if focal_entity_id is not None else f"service:{service}", "service") or _clean_neuron_id(service, "service")
    
    lines: list[str] = [
        f"## Knowledge Graph: {_sanitize(service)}",
        "",
    ]
    char_len = sum(len(l) + 1 for l in lines) - 1

    seen_out = set()
    if recalled_out is not None and focal_nid:
        recalled_out.append((focal_nid, "service"))
        seen_out.add((focal_nid, "service"))

    def _append_entity_lines(parts: list[str], raw_val: Any, prefix: str) -> None:
        nonlocal char_len
        start_offset = char_len + 1
        for part in parts:
            lines.append(part)
            char_len += len(part) + 1
        if recalled_out is not None and parts and start_offset + len(parts[0]) <= _MAX_RESULT_CHARS:
            nid = _clean_neuron_id(raw_val, prefix)
            if nid and (nid, prefix) not in seen_out:
                recalled_out.append((nid, prefix))
                seen_out.add((nid, prefix))


    events: list[dict] = []
    fixes: list[dict] = []
    services: list[dict] = []

    for entity in related:
        etype = entity.get("entity_type", "")
        if etype == "Event":
            events.append(entity)
        elif etype == "Fix":
            fixes.append(entity)
        elif etype == "Service":
            services.append(entity)

    if events:
        head = f"### Past Events ({len(events)})"
        lines.append(head)
        char_len += len(head) + 1
        for ev in events:
            props = _parse_props(ev.get("properties"))
            eid_raw = ev.get("entity_id", "")
            eid = _sanitize(eid_raw)
            summary = _sanitize(props.get("summary", ""))
            domain_val = _sanitize(props.get("domain", ""))
            outcome = _sanitize(props.get("outcome", ""))
            rel = _sanitize(ev.get("rel_type", ""))
            parts = [f"- **{eid}**"]
            if rel:
                parts[0] += f" ({rel})"
            if summary:
                parts.append(f"  Summary: {summary}")
            if domain_val:
                parts.append(f"  Domain: {domain_val}")
            if outcome:
                parts.append(f"  Outcome: {outcome}")
            
            _append_entity_lines(parts, eid_raw, "event")
            
        lines.append("")
        char_len += 1

    if fixes:
        head = f"### Applied Fixes ({len(fixes)})"
        lines.append(head)
        char_len += len(head) + 1
        for fix in fixes:
            props = _parse_props(fix.get("properties"))
            fid_raw = fix.get("entity_id", "")
            fid = _sanitize(fid_raw)
            desc = _sanitize(props.get("description", ""))
            fix_type = _sanitize(props.get("fix_type", ""))
            effective = _sanitize(props.get("effective"))
            rel = _sanitize(fix.get("rel_type", ""))
            parts = [f"- **{fid}**"]
            if rel:
                parts[0] += f" ({rel})"
            if fix_type:
                parts.append(f"  Type: {fix_type}")
            if desc:
                parts.append(f"  Description: {desc}")
            if effective:
                parts.append(f"  Effective: {effective}")
            
            _append_entity_lines(parts, fid_raw, "fix")
            
        lines.append("")
        char_len += 1

    if services:
        head = f"### Related Services ({len(services)})"
        lines.append(head)
        char_len += len(head) + 1
        for svc in services:
            props = _parse_props(svc.get("properties"))
            sid_raw = svc.get("entity_id", "")
            sid = _sanitize(sid_raw)
            name = _sanitize(props.get("name", sid))
            ns = _sanitize(props.get("namespace", ""))
            rel = _sanitize(svc.get("rel_type", ""))
            parts = [f"- **{name}**"]
            if rel:
                parts[0] += f" ({rel})"
            if ns:
                parts.append(f"  Namespace: {ns}")
            
            _append_entity_lines(parts, sid_raw, "service")
            
        lines.append("")
        char_len += 1

    body = "\n".join(lines)

    if len(body) > _MAX_RESULT_CHARS:
        body = body[:_MAX_RESULT_CHARS] + "\n\n[... truncated — older relationships omitted]"

    body = _FENCE_CLOSE_RE.sub("", body)

    return (
        '<prior_knowledge source="knowledge_graph" volatile="true">\n'
        f"{body}\n"
        "</prior_knowledge>"
    )


def _parse_props(raw: Any) -> dict[str, Any]:
    """Parse properties from either JSON string or dict."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return {}
    return {}
