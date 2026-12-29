# BlackBoard/src/agents/entity_extractor.py
# @ai-rules:
# 1. [Constraint]: Uses gemini-helium with responseSchema (not prompt-based JSON).
# 2. [Pattern]: Fail-open. Returns empty KnowledgeGraphEntities on any error.
# 3. [Constraint]: Entity types limited to Service, Event, Fix (narrow scope for Phase 1).
# 4. [Gotcha]: Must handle events with no clear service (source=chat/slack) gracefully.
# 5. [Pattern]: Natural keys for MERGE: Service.name, Event.event_id, Fix derived from event_id+type.
# 6. [Pattern]: 30s timeout. Returns empty on timeout -- never blocks archive.
"""
Entity extraction for the Knowledge Graph.

Extracts Service, Event, and Fix entities from archived event summaries
using gemini-helium with native structured output (responseSchema).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any

from pydantic import BaseModel, Field

from ..utils.prompt_sanitize import sanitize_untrusted_line, strip_all_xml_tags

_CANONICAL_ENTITY_TYPES = {"service": "Service", "event": "Event", "fix": "Fix", "error": "Error", "issue": "Issue"}

def _canonicalize_fix_id(raw_id: str, eid: str) -> str:
    remainder = raw_id[4:] if raw_id.lower().startswith("fix:") else raw_id
    if remainder.startswith(f"{eid}:"):
        suffix = remainder[len(eid) + 1:]
    elif ":" in remainder:
        suffix = remainder.rsplit(":", 1)[-1]
    else:
        suffix = remainder
    if not suffix:
        suffix = "unknown"
    return f"fix:{eid}:{suffix}"

logger = logging.getLogger(__name__)

KG_EXTRACTOR_MODEL = os.getenv("LLM_MODEL_KG_EXTRACTOR", "gemini-helium")
KG_EXTRACTOR_TIMEOUT = float(os.getenv("KG_EXTRACTOR_TIMEOUT", "30"))


class Entity(BaseModel):
    type: str = Field(description="Entity type: Service, Event, or Fix")
    id: str = Field(description="Composite key: service:{name}, event:{evt-id}, fix:{evt-id}:{type}")
    properties: dict[str, Any] = Field(default_factory=dict)


class Relationship(BaseModel):
    from_type: str
    from_id: str
    rel_type: str
    to_type: str
    to_id: str
    evidence: str = ""
    source_event_id: str = ""


class KnowledgeGraphEntities(BaseModel):
    entities: list[Entity] = Field(default_factory=list)
    relationships: list[Relationship] = Field(default_factory=list)


_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "entities": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "type": {"type": "STRING", "enum": ["Service", "Event", "Fix"]},
                    "id": {"type": "STRING"},
                    "properties": {
                        "type": "OBJECT",
                        "properties": {
                            "name": {"type": "STRING"},
                            "namespace": {"type": "STRING"},
                            "summary": {"type": "STRING"},
                            "domain": {"type": "STRING"},
                            "outcome": {"type": "STRING"},
                            "description": {"type": "STRING"},
                            "fix_type": {"type": "STRING"},
                            "effective": {"type": "BOOLEAN"},
                        },
                    },
                },
                "required": ["type", "id"],
            },
        },
        "relationships": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "from_type": {"type": "STRING"},
                    "from_id": {"type": "STRING"},
                    "rel_type": {"type": "STRING"},
                    "to_type": {"type": "STRING"},
                    "to_id": {"type": "STRING"},
                    "evidence": {"type": "STRING"},
                },
                "required": ["from_type", "from_id", "rel_type", "to_type", "to_id"],
            },
        },
    },
    "required": ["entities", "relationships"],
}

_EXTRACTION_PROMPT = (
    "Extract entities and relationships from this archived event summary.\n\n"
    "Entity types (use composite keys):\n"
    "- Service: id = 'service:{name}' (e.g., 'service:kubevirt-plugin')\n"
    "- Event: id = 'event:{event_id}' (e.g., 'event:evt-a1b2c3d4')\n"
    "- Fix: id = 'fix:{event_id}:{type}' where type is gitops|code|config|manual\n\n"
    "Relationship types:\n"
    "- AFFECTED: Event -> Service\n"
    "- APPLIED_TO: Fix -> Service\n"
    "- RESOLVED_BY: Event -> Fix\n"
    "- DEPENDS_ON: Service -> Service\n"
    "- CALLS: Service -> Service\n\n"
    "For relationships, you may provide an `evidence` string (<= 200 chars) explaining the link.\n"
    "Be precise with service names -- use the exact canonical name.\n"
    "If no service is identifiable, omit the Service entity."
)

_client = None


def _get_client():
    global _client
    if _client is None:
        from google import genai
        _client = genai.Client(
            vertexai=True,
            project=os.getenv("GCP_PROJECT", ""),
            location=os.getenv("GCP_LOCATION", "global"),
        )
    return _client


async def extract_entities(
    event_summary: dict[str, Any],
    service: str | None = None,
    event_id: str | None = None,
) -> KnowledgeGraphEntities:
    """Extract entities from an event summary using gemini-helium.

    `event_id` is the caller's authoritative event id (falls back to
    `event_summary['event_id']` when omitted). It is used both in the prompt
    and to deterministically overwrite the extracted Event entity's natural
    key -- the LLM's echoed id is a hint, not the source of truth, so a
    malformed/omitted echo can never produce an `event:unknown` node for a
    real event.

    Returns empty KnowledgeGraphEntities on any failure (fail-open).
    """
    empty = KnowledgeGraphEntities()
    eid = event_id or event_summary.get("event_id", "unknown")
    try:
        summary_text = (
            f"Event: {eid}\n"
            f"Service: {service or event_summary.get('service', 'unknown')}\n"
            f"Symptom: {event_summary.get('symptom', 'unknown')}\n"
            f"Root Cause: {event_summary.get('root_cause', 'unknown')}\n"
            f"Fix Action: {event_summary.get('fix_action', 'unknown')}\n"
            f"Domain: {event_summary.get('domain', 'unknown')}\n"
            f"Outcome: {event_summary.get('outcome', 'unknown')}\n"
            f"Procedures: {event_summary.get('procedures', 'unknown')}\n"
        )

        client = _get_client()
        from google.genai import types

        config_kwargs: dict[str, Any] = {
            "temperature": 0.1,
            "max_output_tokens": 4096,
            "response_mime_type": "application/json",
            "response_schema": _RESPONSE_SCHEMA,
        }
        from .llm import uses_gemini4_wire_protocol
        if uses_gemini4_wire_protocol(KG_EXTRACTOR_MODEL):
            config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="LOW")

        from .llm.raw_genai_meter import acquire_raw_genai, finalize_raw_genai, rollback_raw_genai
        full_prompt = f"{_EXTRACTION_PROMPT}\n\n---\n{summary_text}"
        res_state = await acquire_raw_genai(full_prompt)
        finalized = False
        try:
            response = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=KG_EXTRACTOR_MODEL,
                    contents=full_prompt,
                    config=types.GenerateContentConfig(**config_kwargs),
                ),
                timeout=KG_EXTRACTOR_TIMEOUT,
            )
            finalize_raw_genai(
                "entity_extractor",
                KG_EXTRACTOR_MODEL,
                getattr(response, "usage_metadata", None),
                res_state,
                event_id=eid,
            )
            finalized = True
        finally:
            if not finalized:
                rollback_raw_genai(res_state)

        result = json.loads(response.text)

        entities = [Entity(**e) for e in result.get("entities", [])]
        relationships = [Relationship(**r) for r in result.get("relationships", [])]

        canonical_event_id = f"event:{eid}"
        for entity in entities:
            etype = entity.type.lower()
            if etype == "event":
                entity.id = canonical_event_id
            elif etype == "service":
                entity.id = "service:" + entity.id[8:].lower() if entity.id.lower().startswith("service:") else "service:" + entity.id.lower()
            elif etype == "fix":
                entity.id = _canonicalize_fix_id(entity.id, eid)

        for rel in relationships:
            rel.source_event_id = eid
            if rel.evidence:
                rel.evidence = sanitize_untrusted_line(strip_all_xml_tags(rel.evidence), max_len=200, redact=True)
                
            rel.from_type = _CANONICAL_ENTITY_TYPES.get(rel.from_type.lower(), rel.from_type)
            rel.to_type = _CANONICAL_ENTITY_TYPES.get(rel.to_type.lower(), rel.to_type)
            
            if rel.from_type == "Event":
                rel.from_id = canonical_event_id
            elif rel.from_type == "Service":
                rel.from_id = "service:" + rel.from_id[8:].lower() if rel.from_id.lower().startswith("service:") else "service:" + rel.from_id.lower()
            elif rel.from_type == "Fix":
                rel.from_id = _canonicalize_fix_id(rel.from_id, eid)
                
            if rel.to_type == "Event":
                rel.to_id = canonical_event_id
            elif rel.to_type == "Service":
                rel.to_id = "service:" + rel.to_id[8:].lower() if rel.to_id.lower().startswith("service:") else "service:" + rel.to_id.lower()
            elif rel.to_type == "Fix":
                rel.to_id = _canonicalize_fix_id(rel.to_id, eid)

        return KnowledgeGraphEntities(entities=entities, relationships=relationships)

    except asyncio.TimeoutError:
        logger.warning(
            "Entity extraction timed out after %ss for %s",
            KG_EXTRACTOR_TIMEOUT,
            eid,
        )
        return empty
    except Exception as e:
        logger.warning(
            "Entity extraction failed for %s (non-fatal): %s",
            eid, e,
        )
        return empty
