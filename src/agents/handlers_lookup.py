# BlackBoard/src/agents/handlers_lookup.py
# @ai-rules:
# 1. [Pattern]: Lookup/query handlers (service, deep memory, journal). Read-heavy, no state mutation.
# 2. [Constraint]: No Brain import. All state access via ToolContext protocol.
# 3. [Pattern]: Every handler returns bool (True = re-invoke LLM, False = stop).
# 4. [Constraint]: Called within per-event asyncio.Lock — MUST NOT re-acquire.
# 5. [Gotcha]: consult_deep_memory cached guard uses string matching coupled to Archivist response text.
# 6. [Pattern]: consult_deep_memory scopes search_knowledge() via service_filter=svc or event.service --
#    explicit tool-call `service` arg wins, falling back to the event's own service.
# 7. [Gotcha]: handle_lookup_journal bounds payloads here (default 15, max 30, <=16k chars), never in BlackboardState.
#    Source orientations are opposite: get_cached_journal(svc) is RPUSH oldest-first (slice [-limit:], fit newest,
#    reverse back); get_recent_journal_entries() is newest-first (slice [:limit]).
"""Lookup and query tool handlers (service, deep memory, journal)."""
from __future__ import annotations

import inspect
import logging
import math
import re
import time
from typing import TYPE_CHECKING, Any

from ..iam.authz_tenancy import infer_tenant_stamp
from ..iam.runtime import is_tenancy_enforced
from ..models import ConversationTurn
from ..utils.jarvis_ack import safe_score as _safe_score
from ..utils.jira_context import is_valid_jira_key
from ..utils.pii_redaction import redact_pii
from ..utils.prompt_sanitize import (
    PROMPT_NAME_MAX_LEN,
    sanitize_prompt_text,
    sanitize_untrusted_line,
    strip_xml_fences,
    _CALL_TAG_RE,
)
from .handler_utils import _safe_int
from .tenant_tail import is_cross_event_visible


def _safe_seconds(val: object) -> int:
    """Coerce a payload duration to whole seconds; bool/None/non-numeric/non-finite -> 0."""
    if isinstance(val, bool) or val is None:
        return 0
    try:
        fval = float(val)  # type: ignore[arg-type]
        return int(fval) if math.isfinite(fval) else 0
    except (TypeError, ValueError, OverflowError):
        return 0


if TYPE_CHECKING:
    from .tool_router import ToolContext

logger = logging.getLogger("darwin.brain")


async def handle_lookup_service(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    service_name = args.get("service_name", "")
    bb = ctx.get_blackboard()

    event_doc = await bb.get_event(event_id)
    subject_type = getattr(event_doc, "subject_type", "service") if event_doc else "service"
    if subject_type != "service":
        context_label = {
            "kargo_stage": "kargo_context",
            "jira": "jira_context",
            "system": "system-level context",
            "ci_gating": "ci_context",
        }.get(subject_type, subject_type)
        result_text = (
            f"## lookup_service: Not applicable\n\n"
            f"This event's subject is a {subject_type}, not a monitored K8s deployment.\n"
            f"The relevant context ({context_label}) is already in your prompt."
        )
        turn = ConversationTurn(
            turn=(await ctx.next_turn_number(event_id)),
            actor="brain",
            action="tool_result",
            waitingFor="lookup_service",
            evidence=result_text,
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, turn)
        return False

    svc = await bb.get_service(service_name)
    if not svc and service_name.count("/") < 2:
        known = await bb.get_services()
        matches = [k for k in known if k.endswith(f"/{service_name}")]
        if len(matches) == 1:
            service_name = matches[0]
            svc = await bb.get_service(service_name)
        elif matches:
            result_text = (
                f"## Service: {service_name}\n\n"
                f"Ambiguous — found in {len(matches)} namespaces:\n"
                + "\n".join(f"- `{m}`" for m in sorted(matches))
                + "\n\nSpecify the full `instance/namespace/name` to disambiguate."
            )
            turn = ConversationTurn(
                turn=(await ctx.next_turn_number(event_id)),
                actor="brain", action="tool_result",
                waitingFor="lookup_service", evidence=result_text,
                response_parts=response_parts,
            )
            await ctx.append_and_broadcast(event_id, turn)
            return False
    if svc:
        rows = [f"| Version | {svc.version} |"]
        if svc.gitops_repo:
            rows.append(f"| GitOps Repo | {svc.gitops_repo} |")
        if svc.gitops_repo_url:
            rows.append(f"| Repo URL | {svc.gitops_repo_url} |")
        if svc.gitops_config_path:
            rows.append(f"| Config Path | {svc.gitops_config_path} |")
        if svc.replicas_ready is not None:
            rows.append(f"| Replicas | {svc.replicas_ready}/{svc.replicas_desired} |")
        rows.append(f"| Health | {svc.health_status or 'unknown'} |")
        rows.append(f"| Sync | {svc.sync_status or 'unknown'} |")
        if svc.argocd_app:
            rows.append(f"| ArgoCD App | {svc.argocd_app} |")
        if svc.argocd_instance:
            rows.append(f"| ArgoCD Instance | {svc.argocd_instance} |")
        if svc.escalation_flag:
            scope_label = f" ({svc.escalation_scope})" if svc.escalation_scope else ""
            rows.append(f"| Escalation | Escalated{scope_label}: {svc.escalation_flag} |")
        suppression_targets: list[tuple[str, str]] = [
            ("health", service_name),
            ("kargo", service_name),
            ("jenkins", service_name),
        ]
        if svc.argocd_app:
            suppression_targets.append(("sync", svc.argocd_app))
        suppression_targets.append(("sync", service_name))
        seen_targets: set[tuple[str, str]] = set()
        for scope, target in suppression_targets:
            if (scope, target) in seen_targets:
                continue
            seen_targets.add((scope, target))
            try:
                val = await bb.get_incident_suppression(target, scope)
            except Exception as exc:
                logger.warning(
                    "lookup_service get_incident_suppression failed for %s scope=%s (%s)",
                    target, scope, type(exc).__name__,
                )
                continue
            if not isinstance(val, str) or not val:
                continue
            parts = val.split("|", 2)
            if len(parts) != 3 or len(parts[0]) > 64 or not is_valid_jira_key(parts[0]):
                continue
            safe_reason = (
                sanitize_untrusted_line(parts[2], max_len=100, redact=True)
                .replace("|", "-")
                .replace("[", "(")
                .replace("]", ")")
            )
            suffix = f" [untrusted note: {safe_reason}]" if safe_reason else ""
            rows.append(f"| Incident Suppression | {scope}: {parts[0]}{suffix} |")
        result_text = f"## Service: {service_name}\n\n| Field | Value |\n|---|---|\n" + "\n".join(rows)
    else:
        known = await bb.get_services()
        result_text = f"## Service: {service_name}\n\nNot found. Known services: {', '.join(sorted(known)) if known else 'none'}"

    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="tool_result",
        waitingFor="lookup_service",
        evidence=result_text,
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


async def handle_consult_deep_memory(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    query = args.get("query", "")
    time_range = _safe_int(args.get("time_range_hours"))
    min_dur = _safe_int(args.get("min_duration_minutes"))
    svc = str(args.get("service") or "").strip() or None
    bb = ctx.get_blackboard()

    conditions: list[dict] = []
    if time_range:
        cutoff = time.time() - (time_range * 3600)
        conditions.append({"key": "closed_at", "range": {"gte": cutoff}})
    if min_dur:
        conditions.append({"key": "duration_seconds", "range": {"gte": min_dur * 60}})
    if svc:
        conditions.append({"key": "service", "match": {"value": svc}})
    qdrant_filter = {"must": conditions} if conditions else None
    if qdrant_filter:
        logger.debug(
            "Deep memory filters applied: %s for event %s",
            [f for f in ['time_range' if time_range else '', 'min_dur' if min_dur else '', 'svc' if svc else ''] if f],
            event_id,
        )

    ev = await bb.get_event(event_id)
    safe_query = query.replace('"', '\\"')
    filter_parts: list[str] = []
    if time_range:
        filter_parts.append(f"time={time_range}h")
    if min_dur:
        filter_parts.append(f"dur>={min_dur}m")
    if svc:
        filter_parts.append(f"svc={svc}")
    filter_tag = f" [{','.join(filter_parts)}]" if filter_parts else " [unfiltered]"
    query_marker = f'Deep Memory: "{safe_query}"{filter_tag}'
    already_consulted = any(
        t.action in ("think", "thoughts", "intermediate", "response", "tool_result")
        and t.evidence and query_marker in (t.evidence or "")
        for t in (ev.conversation if ev else [])
    )
    if already_consulted:
        logger.info(f"Deep memory already consulted for {event_id} query={query!r} -- returning cached results")
        cached_evidence = next(
            (t.evidence for t in (ev.conversation if ev else [])
             if t.action in ("think", "thoughts", "intermediate", "response", "tool_result")
             and t.evidence and query_marker in t.evidence),
            "Deep memory was already consulted (no cached results).",
        )
        turn = ConversationTurn(
            turn=(await ctx.next_turn_number(event_id)),
            actor="brain",
            action="tool_result",
            waitingFor="consult_deep_memory",
            evidence=f"[Already consulted] {cached_evidence}",
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, turn)
        if "No historical patterns" in cached_evidence or "No results" in cached_evidence or "No events match" in cached_evidence:
            return False
        return True

    archivist = ctx.get_agent_instance("_archivist_memory")
    has_results = False

    from ..memory.pulse import PulseContext
    ev_for_ctx = ev or await bb.get_event(event_id)
    pulse_ctx = PulseContext(
        event_id=event_id,
        turn=len(ev_for_ctx.conversation) if ev_for_ctx else 0,
        event_elapsed_s=int(time.time() - ev_for_ctx.conversation[0].timestamp) if ev_for_ctx and ev_for_ctx.conversation else 0,
        event_source=ev_for_ctx.source if ev_for_ctx else None,
    )

    memory_text = f"# Deep Memory: \"{safe_query}\"{filter_tag}\n\n"

    query_vector = None
    if archivist and hasattr(archivist, "embed_query"):
        try:
            query_vector = await archivist.embed_query(query)
        except Exception as e:
            logger.debug(f"embed_query failed, each search will embed individually: {e}")

    if archivist and hasattr(archivist, "search_knowledge"):
        try:
            knowledge = await archivist.search_knowledge(
                query, limit=3, context=pulse_ctx, vector=query_vector,
                service_filter=svc or (ev.service if ev else None),
            )
        except Exception as e:
            logger.warning(f"Deep memory knowledge search failed: {e}")
            knowledge = None
        if knowledge:
            has_results = True
            memory_text += "### Reference Facts\n"
            for i, r in enumerate(knowledge, 1):
                p = r.get("payload") or {}
                stale_tag = " [STALE - verify before acting]" if r.get("stale") else ""
                fact_text = p.get("fact", "?")
                memory_text += (
                    f"{i}. **{p.get('topic', '?')}** ({p.get('scope', '?')}, confidence: {p.get('confidence', '?')}){stale_tag}\n"
                    f"   - {fact_text}\n"
                    f"   - Source: {p.get('source', '?')}\n"
                )
            memory_text += "\n"

    if archivist and hasattr(archivist, "search_lessons"):
        try:
            lessons = await archivist.search_lessons(query, limit=3, context=pulse_ctx, vector=query_vector)
        except Exception as e:
            logger.warning(f"Deep memory lesson search failed: {e}")
            lessons = None
        if lessons:
            has_results = True
            memory_text += "### Lessons Learned\n"
            for i, r in enumerate(lessons, 1):
                p = r.get("payload") or {}
                memory_text += (
                    f"{i}. **{p.get('title', '?')}** (score: {_safe_score(r.get('score')):.2f}, "
                    f"channel: {p.get('channel', '?')})\n"
                    f"   - Pattern: {p.get('pattern', '?')}\n"
                )
            memory_text += "\n"

    if archivist and hasattr(archivist, "search"):
        try:
            results = await archivist.search(query, limit=5, context=pulse_ctx, vector=query_vector, filter=qdrant_filter)
        except Exception as e:
            logger.warning(f"Deep memory event search failed: {e}")
            results = None
        if results and is_tenancy_enforced():
            results = [r for r in results if is_cross_event_visible(ev_for_ctx, r.get("payload") or {})]
        if results:
            has_results = True
            memory_text += "### Past Events\n"
            for i, r in enumerate(results, 1):
                p = r.get("payload") or {}
                dur = _safe_seconds(p.get("duration_seconds"))
                dur_m = f"{dur // 60}m" if dur else "?"
                defers = p.get("defer_patterns") or []
                total_defer = sum(_safe_seconds(d.get("duration_seconds")) for d in defers if isinstance(d, dict))
                defer_m = f"{total_defer // 60}m" if total_defer else "0m"
                timings = p.get("operational_timings") or []
                timing_str = ", ".join(
                    f"{t.get('process', '?')}={_safe_seconds(t.get('duration_seconds')) // 60}m"
                    for t in timings if isinstance(t, dict)
                ) or "none"
                domain_str = p.get("brain_domain", p.get("domain", "?"))
                corrected = " [CORRECTED]" if p.get("corrected") else ""
                memory_text += (
                    f"{i}. domain: {domain_str} | score: {_safe_score(r.get('score')):.2f}{corrected}\n"
                    f"   - Pattern: {p.get('symptom', '?')}\n"
                    f"   - Root cause: {p.get('root_cause', '?')}\n"
                    f"   - Fix: {p.get('fix_action', '?')}\n"
                    f"   - Service: {p.get('service', '?')} | Duration: {dur_m}, defers: {defer_m}, timings: [{timing_str}], outcome: {p.get('outcome', '?')}\n"
                )

    if not has_results:
        if qdrant_filter:
            filter_desc = ", ".join(filter_parts) if filter_parts else "active filters"
            memory_text += (
                f"No events match the applied filters ({filter_desc}). "
                "Consider widening the time range, removing duration or service constraints, "
                "or searching with different keywords."
            )
        else:
            memory_text += (
                "No historical patterns match this query. "
                "Consider whether the event classification is accurate, "
                "or try searching with different keywords that describe the symptom or root cause. "
                "The ops journal for this service may also have relevant entries."
            )

    if ev and ev.source in ("chat", "slack"):
        last_user = next(
            (t for t in reversed(ev.conversation) if t.actor == "user"), None
        )
        if last_user:
            user_text = last_user.evidence or last_user.thoughts or ""
            if user_text:
                memory_text += f"\n\n---\nRespond to the user: {user_text}"

    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="tool_result",
        waitingFor="consult_deep_memory",
        evidence=memory_text,
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


_JOURNAL_DEFAULT_LIMIT = 15
_JOURNAL_MAX_LIMIT = 30
_JOURNAL_MAX_CHARS = 16_000
_JOURNAL_TITLE_MAX_LEN = PROMPT_NAME_MAX_LEN
_JOURNAL_TRUNCATION_SUFFIX = "...(truncated)"


def _format_bounded_journal(
    title: str,
    selected_newest_first: list[str],
    total: int,
    *,
    reverse_to_chronological: bool,
) -> str:
    """Fit newest entries within _JOURNAL_MAX_CHARS including header."""
    safe_title = _CALL_TAG_RE.sub(
        "[call:", strip_xml_fences(sanitize_prompt_text(title, max_len=_JOURNAL_TITLE_MAX_LEN))
    ).strip() or "unknown"
    cap_note = f" ({_JOURNAL_MAX_CHARS}-char cap reached)"
    fitted: list[str] = []
    char_truncated = False
    max_header_len = len(
        f"## Ops Journal: {safe_title}\n\nShowing latest {total} of {total} entries{cap_note}:\n\n"
    )
    budget = max(64, _JOURNAL_MAX_CHARS - max_header_len)
    used = 0
    for raw_entry in (selected_newest_first or ()):
        raw_str = str(raw_entry)[: _JOURNAL_MAX_CHARS * 2]
        clean_entry = _CALL_TAG_RE.sub("[call:", redact_pii(strip_xml_fences(raw_str)))
        line = f"- {clean_entry}"
        sep = 1 if fitted else 0
        if used + sep + len(line) <= budget:
            fitted.append(line)
            used += sep + len(line)
        else:
            char_truncated = True
            if not fitted:
                avail = max(16, budget - len(_JOURNAL_TRUNCATION_SUFFIX))
                fitted.append(line[:avail] + _JOURNAL_TRUNCATION_SUFFIX)
            break
    if reverse_to_chronological:
        fitted.reverse()
    if len(fitted) < total or char_truncated:
        suffix = cap_note if char_truncated else ""
        header = f"## Ops Journal: {safe_title}\n\nShowing latest {len(fitted)} of {total} entries{suffix}:\n\n"
    else:
        header = f"## Ops Journal: {safe_title}\n\n{total} entries:\n\n"
    out = header + "\n".join(fitted)
    return out[:_JOURNAL_MAX_CHARS]


_JOURNAL_EID_RE = re.compile(r"\[([A-Za-z0-9_-]+)\]")


async def _filter_journal_entries_for_caller(bb: Any, caller_event: Any, entries: list[Any], *, service_name: str) -> list[Any]:
    """Hide private general and cross-tenant journal entries from unauthorized callers."""
    if not entries or not is_tenancy_enforced(): return entries
    priv_ids: set[str] = set()
    priv_fn = getattr(bb, "_priv_journal_ids", None)
    if callable(priv_fn):
        try: priv_ids = await priv_fn()
        except Exception: priv_ids = set()
    elif (rc := getattr(bb, "redis", None)) is not None and (pk := getattr(bb, "JOURNAL_PRIVATE_IDS_KEY", None)):
        try: priv_ids = {p.decode() if isinstance(p, bytes) else str(p) for p in ((await rc.zrange(pk, 0, -1)) or ())}
        except Exception: priv_ids = set()
    caller_is_private = caller_event is not None and infer_tenant_stamp(caller_event).workspace_scope == "private"
    get_event_fn = getattr(bb, "get_event", None)
    from ..state.blackboard import BlackboardState
    filtered: list[Any] = []
    for entry in entries:
        out_entry = entry
        if isinstance(entry, dict):
            raw_eid = entry.get("event_id")
            cand_ids = [str(raw_eid)] if raw_eid else []
        else:
            ws_id, clean_entry = BlackboardState._split_journal_ws(entry)
            out_entry = clean_entry
            if ws_id is not None:
                entry_stamp = BlackboardState._stamp_from_ws_id(ws_id)
                if (caller_is_private and service_name == "general" and entry_stamp.workspace_scope == "private") or caller_event is None or not is_cross_event_visible(caller_event, entry_stamp): continue
                filtered.append(out_entry); continue
            cand_ids = _JOURNAL_EID_RE.findall(clean_entry)
        hidden = False
        for eid in cand_ids:
            if eid in priv_ids:
                if caller_is_private and service_name == "general": hidden = True; break
                target_ev = await get_event_fn(eid) if callable(get_event_fn) else None
                if target_ev is None or caller_event is None or not is_cross_event_visible(caller_event, target_ev): hidden = True; break
            elif callable(get_event_fn) and (isinstance(entry, dict) or eid.startswith("evt-")):
                target_ev = await get_event_fn(eid)
                if target_ev is None or caller_event is None or not is_cross_event_visible(caller_event, target_ev): hidden = True; break
        if not hidden: filtered.append(out_entry)
    return filtered


async def handle_lookup_journal(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    raw_svc = args.get("service_name")
    service_name = (
        _CALL_TAG_RE.sub("[call:", strip_xml_fences(sanitize_prompt_text(raw_svc, max_len=_JOURNAL_TITLE_MAX_LEN)))
        .strip()
        if isinstance(raw_svc, str)
        else ""
    )
    limit = min(
        _JOURNAL_MAX_LIMIT,
        _safe_int(args.get("limit"), default=_JOURNAL_DEFAULT_LIMIT) or _JOURNAL_DEFAULT_LIMIT,
    )
    bb = ctx.get_blackboard()
    caller_event = await bb.get_event(event_id) if is_tenancy_enforced() and callable(getattr(bb, "get_event", None)) else None
    if service_name:
        entries = await ctx.get_cached_journal(service_name)
        if entries and is_tenancy_enforced(): entries = await _filter_journal_entries_for_caller(bb, caller_event, list(entries), service_name=service_name)
        if entries:
            total = len(entries)
            selected = list(reversed(entries[-limit:]))
            journal_text = _format_bounded_journal(
                service_name, selected, total, reverse_to_chronological=True,
            )
        else:
            journal_text = f"## Ops Journal: {service_name}\n\nNo entries found."
    else:
        recent_fn = getattr(bb, "get_recent_journal_entries", None)
        if is_tenancy_enforced() and callable(recent_fn):
            try: supports_kw = "include_private_general" in inspect.signature(recent_fn).parameters
            except (TypeError, ValueError): supports_kw = False
            entries = await (recent_fn(include_private_general=False) if supports_kw else recent_fn())
            if entries: entries = await _filter_journal_entries_for_caller(bb, caller_event, list(entries), service_name="")
        else:
            entries = await bb.get_recent_journal_entries()
        if entries:
            total = len(entries)
            selected = entries[:limit]
            journal_text = _format_bounded_journal(
                "all services", selected, total, reverse_to_chronological=False,
            )
        else:
            journal_text = "## Ops Journal\n\nNo entries found across any service."
    turn = ConversationTurn(
        turn=(await ctx.next_turn_number(event_id)),
        actor="brain",
        action="tool_result",
        waitingFor="lookup_journal",
        evidence=journal_text,
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


async def handle_google_web_search(
    ctx: ToolContext, event_id: str, args: dict, response_parts: list[dict] | None,
) -> bool:
    """Execute an isolated grounded search and return structured results."""
    import asyncio
    import os

    query = args.get("query", "").strip()[:500]
    if not query:
        turn = ConversationTurn(
            turn=0, actor="brain", action="tool_result",
            thoughts="google_web_search requires a non-empty query.",
            response_parts=response_parts,
        )
        await ctx.append_and_broadcast(event_id, turn)
        return True

    model = os.getenv("GOOGLE_SEARCH_GROUNDING_MODEL", "gemini-helium")
    project = os.getenv("GCP_PROJECT", "")
    location = os.getenv("GCP_LOCATION", "global")

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(vertexai=True, project=project, location=location)
        config_kwargs: dict = {
            "tools": [types.Tool(google_search=types.GoogleSearch())],
            "temperature": 0.1,
            "max_output_tokens": 2048,
        }
        from .llm import PRIORITY_NORMAL, derive_llm_priority, uses_gemini4_wire_protocol
        if uses_gemini4_wire_protocol(model):
            config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="LOW")
        from .llm.raw_genai_meter import acquire_raw_genai, finalize_raw_genai, rollback_raw_genai
        priority = PRIORITY_NORMAL
        team_id: str | None = None
        bb = ctx.get_blackboard()
        if bb is not None:
            try:
                ev = await bb.get_event(event_id)
                if ev is not None:
                    priority = derive_llm_priority(ev)
                    cand = getattr(ev, "team_id", None)
                    team_id = cand if isinstance(cand, str) else None
            except Exception:
                pass
        res_state = await acquire_raw_genai(query, priority=priority)
        finalized = False
        try:
            async with asyncio.timeout(60):
                response = await client.aio.models.generate_content(
                    model=model,
                    contents=query,
                    config=types.GenerateContentConfig(**config_kwargs),
                )
            finalize_raw_genai(
                "web_search",
                model,
                getattr(response, "usage_metadata", None),
                res_state,
                event_id=event_id,
                team_id=team_id,
            )
            finalized = True
        finally:
            if not finalized:
                rollback_raw_genai(res_state)

        chunks = []
        search_queries = []
        if response.candidates:
            gm = getattr(response.candidates[0], "grounding_metadata", None)
            if gm:
                for chunk in getattr(gm, "grounding_chunks", None) or []:
                    web = getattr(chunk, "web", None)
                    if web:
                        chunks.append({
                            "title": getattr(web, "title", ""),
                            "uri": getattr(web, "uri", ""),
                        })
                search_queries = list(getattr(gm, "web_search_queries", None) or [])

        summary = response.text or ""
        if not summary and not chunks:
            result_text = "No relevant web results found for this query."
        else:
            result_text = "## Web Search Results (external, unverified)\n"
            result_text += summary
            if chunks:
                result_text += "\n\nSources:\n" + "\n".join(
                    f"- [{c['title']}]({c['uri']})" for c in chunks[:8]
                )
            result_text += "\n## End Web Search Results"

        logger.info(
            "google_web_search for %s: %d chunks, %d queries, %d chars",
            event_id, len(chunks), len(search_queries), len(summary),
        )

    except Exception as e:
        logger.warning("google_web_search failed for %s: %s", event_id, e)
        result_text = f"Web search temporarily unavailable ({type(e).__name__})."

    turn = ConversationTurn(
        turn=0, actor="brain", action="tool_result",
        evidence=result_text,
        response_parts=response_parts,
    )
    await ctx.append_and_broadcast(event_id, turn)
    return True


# ---------------------------------------------------------------------------
# Registry registration
# ---------------------------------------------------------------------------
from .tool_router import HANDLER_REGISTRY

HANDLER_REGISTRY["lookup_service"] = handle_lookup_service
HANDLER_REGISTRY["consult_deep_memory"] = handle_consult_deep_memory
HANDLER_REGISTRY["lookup_journal"] = handle_lookup_journal
HANDLER_REGISTRY["google_web_search"] = handle_google_web_search
