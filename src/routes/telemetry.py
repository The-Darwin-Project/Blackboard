# BlackBoard/src/routes/telemetry.py
# @ai-rules:
# 1. [Pattern]: POST / returns 410 Gone. DarwinClient telemetry push is deprecated.
# 2. [Constraint]: Do NOT add processing logic for POST. Service discovery uses K8s annotations now.
# 3. [Pattern]: GET /llm exposes QuotaPoolRegistry stats + callers/teams totals for observability (PV observation point).
"""
Telemetry endpoints.

POST / -- deprecated DarwinClient push (returns 410 Gone).
GET /llm -- LLM multi-pool quota stats (QuotaPoolRegistry) + callers/teams breakdown.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from ..agents.llm.types import PROVIDER_VERTEX_GEMINI
from ..dependencies import get_blackboard
from ..iam.authz_tenant_deps import require_tenant_read
from ..iam.models import PrincipalContext
from .tenant_http_helpers import authorized_team_slugs

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/telemetry", tags=["telemetry"])

BREAKEVEN_HIT_PCT = 20.83
_DEFAULT_ROLLUP_HOURS = 168


@router.post("/")
async def receive_telemetry() -> JSONResponse:
    """Return 410 Gone -- DarwinClient telemetry is deprecated."""
    logger.warning("DEPRECATED: DarwinClient telemetry POST received. Returning 410 Gone.")
    return JSONResponse(
        status_code=410,
        content={"error": "DarwinClient telemetry is deprecated. Use darwin.io/* pod annotations."},
    )


@router.get("/llm")
async def llm_stats(caller: PrincipalContext = Depends(require_tenant_read)) -> JSONResponse:
    """LLM quota rate limiter stats (multi-pool rolling 60s window + callers/teams breakdown)."""
    from ..agents.llm import get_cache_control_controller, get_quota_registry, get_token_meter
    all_stats, meter = get_quota_registry().get_all_stats(), get_token_meter()
    teams, allowed = meter.get_team_totals(), authorized_team_slugs(caller)
    if allowed is not None: teams = {k: v for k, v in teams.items() if k in allowed}
    global_stats = all_stats["global"]
    payload = {
        **global_stats, "global": global_stats, "pools": all_stats["pools"],
        "callers": meter.get_caller_totals(), "teams": teams,
        "cache_control": get_cache_control_controller().snapshot(),
    }
    return JSONResponse(status_code=200, content=payload)


@router.get("/tokens")
async def token_rollup(
    _caller: PrincipalContext = Depends(require_tenant_read),
    blackboard=Depends(get_blackboard),
    hours: int = Query(_DEFAULT_ROLLUP_HOURS, ge=1, le=_DEFAULT_ROLLUP_HOURS),
) -> JSONResponse:
    """Hourly per-(caller, model, provider) token cache hit-rate rollup with Vertex Gemini break-even.
    
    NOTE: Platform-wide (caller, model, provider) aggregate metrics only
    (no team slugs, event IDs, or prompt payloads; matching /telemetry/llm and /flow/redis).
    """
    rollup = await blackboard.get_hourly_token_usage(hours=hours)
    rows = []
    for (caller_name, model, provider), stats in sorted(rollup.items()):
        in_tok = int(stats.get("input_tokens", 0) or 0)
        cached_tok = int(stats.get("cached_tokens", 0) or 0)
        hit_pct = round(cached_tok / in_tok * 100.0, 2) if in_tok > 0 else 0.0
        applicable = provider == PROVIDER_VERTEX_GEMINI
        below = (hit_pct < BREAKEVEN_HIT_PCT) if applicable else None
        rows.append({
            "caller": caller_name,
            "model": model,
            "provider": provider,
            "input_tokens": in_tok,
            "cached_tokens": cached_tok,
            "output_tokens": int(stats.get("output_tokens", 0) or 0),
            "thinking_tokens": int(stats.get("thinking_tokens", 0) or 0),
            "total_tokens": int(stats.get("total_tokens", 0) or 0),
            "calls": int(stats.get("calls", 0) or 0),
            "cache_hit_pct": hit_pct,
            "breakeven_applicable": applicable,
            "below_breakeven": below,
        })
    from ..agents.llm import get_cache_control_controller
    return JSONResponse(
        status_code=200,
        content={
            "hours": hours,
            "breakeven_hit_pct": BREAKEVEN_HIT_PCT,
            "rows": rows,
            "cache_control": get_cache_control_controller().snapshot(),
        },
    )
