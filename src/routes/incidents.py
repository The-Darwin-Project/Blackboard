# BlackBoard/src/routes/incidents.py
# @ai-rules:
# 1. [Pattern]: Read-only endpoint. Adapter handles caching + filtering.
# 2. [Pattern]: Returns [] when Jira incident adapter not configured -- graceful degradation.
# 3. [Pattern]: Adapter returns normalized dicts directly -- no key remapping needed.
# 4. [Constraint]: Gets adapter from request.app.state.incident_adapter (DI from main.py).
"""
Incidents API -- lists Darwin-created Jira incidents via JQL read-back.
"""
from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import APIRouter, Depends, Request

from ..iam.authz_tenant_deps import require_tenant_read
from .tenant_http_helpers import filter_bound_records_for_request

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/incidents", tags=["incidents"])


def _incident_candidates(row: dict) -> list[tuple[str, str]]:
    key = str(row.get("issue_key") or row.get("key") or "").strip()
    proj = key.split("-", 1)[0] if key else ""
    return [("jira_project", proj), ("service", proj.lower())] if proj else []


@router.get("/list")
async def list_incidents(
    request: Request,
    caller: Any = Depends(require_tenant_read),
) -> list[dict]:
    """List Darwin-created incidents from Jira, filtered by configured label."""
    adapter = getattr(request.app.state, "incident_adapter", None)
    if not adapter:
        return []
    try:
        label = os.getenv("JIRA_INCIDENT_LABEL_FILTER", "")
        items = await adapter.list_incidents(label_filter=label)
        return await filter_bound_records_for_request(request, caller, items, _incident_candidates)
    except Exception as e:
        logger.warning("Failed to fetch incidents from Jira: %s", e)
        return []
