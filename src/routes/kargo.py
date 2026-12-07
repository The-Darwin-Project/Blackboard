# BlackBoard/src/routes/kargo.py
# @ai-rules:
# 1. [Pattern]: Lightweight read-only endpoint. Returns cached observer state, no K8s API calls.
# 2. [Constraint]: Returns [] when KARGO_OBSERVER_ENABLED=false (brain.agents has no _kargo_observer).
# 3. [Pattern]: No prefix on router -- full path in decorator. Matches /api/agents pattern in main.py.
# 4. [Pattern]: KargoStageSnapshot response model enforces contract at API boundary (observer stores plain dicts).
# 5. [Pattern]: Reads observer from brain.agents (instance dict), NOT from dependencies.py module global.
#    Same approach as headhunter/pending endpoint. Module globals via Depends() have a known reliability
#    issue where _kargo_observer is None despite set_kargo_observer() being called in lifespan.
"""Kargo stage status REST endpoint -- polling fallback for WS-only kargo_stages_update."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from ..dependencies import get_brain
from ..iam.authz_tenant_deps import require_tenant_read
from ..iam.models import PrincipalContext
from .tenant_http_helpers import filter_bound_records_for_request

router = APIRouter(tags=["kargo"])


class KargoStageSnapshot(BaseModel):
    """Response model matching KargoObserver._failure_details values."""
    project: str
    stage: str
    promotion: str = ""
    freight: str = ""
    phase: str
    message: str = ""
    failed_step: str = ""
    mr_url: str = ""
    service: str
    started_at: str = ""
    finished_at: str = ""
    failure_type: str = "promotion"
    verification_id: str = ""
    analysis_run: str = ""


def _kargo_candidates(stage: dict) -> list[tuple[str, str]]:
    cands: list[tuple[str, str]] = []
    if proj := str(stage.get("project") or "").strip():
        cands.append(("kargo_project", proj))
    if svc := str(stage.get("service") or "").strip():
        cands.append(("service", svc))
    return cands


@router.get("/api/kargo/stages", response_model=list[KargoStageSnapshot])
async def list_failed_stages(
    request: Request,
    caller: PrincipalContext = Depends(require_tenant_read),
) -> list[KargoStageSnapshot]:
    """Return current failed Kargo stage snapshots from the observer cache."""
    try:
        brain = await get_brain()
    except RuntimeError:
        return []
    observer = brain.agents.get("_kargo_observer")
    if not observer:
        return []
    visible = await filter_bound_records_for_request(
        request, caller, observer.get_failed_stages(), _kargo_candidates,
    )
    return [KargoStageSnapshot(**s) for s in visible]


