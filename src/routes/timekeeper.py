# BlackBoard/src/routes/timekeeper.py
# @ai-rules:
# 1. [Pattern]: Thin route -- delegates to BlackboardState for persistence.
# 2. [Constraint]: Mutation endpoints require Depends(require_auth); read endpoints require Depends(require_authenticated_if_enabled) (router mounted on is_auth_enabled()).
# 3. [Pattern]: Owner-only mutations compare sched.created_by == user.email.
# 4. [Pattern]: Refine endpoint throttled with module-level Semaphore(1), returns 429 when busy.
"""TimeKeeper CRUD + LLM refine endpoint for scheduled task management."""
from __future__ import annotations

import asyncio
import logging
import os

from fastapi import APIRouter, Depends, HTTPException, Request

from .. import auth
from ..auth import UserContext, require_auth
from ..dependencies import get_blackboard
from ..iam.authz_tenancy import resolve_interactive_scope
from ..iam.authz_tenant_deps import extract_requested_scope, require_tenant_read
from ..iam.models import IAMForbiddenError, PrincipalContext
from ..iam.runtime import is_iam_enabled
from .tenant_http_helpers import (
    assert_can_mutate_item_or_403,
    assert_can_view_item_or_403,
    filter_items_for_request,
    is_tenant_iam_active,
)
from ..models import (
    RefineRequest,
    RefineResponse,
    ScheduleCreateRequest,
    ScheduledEvent,
)
from ..state.blackboard import BlackboardState

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/timekeeper", tags=["timekeeper"])

TIMEKEEPER_MAX_PER_USER = int(os.getenv("TIMEKEEPER_MAX_PER_USER", "10"))
TIMEKEEPER_MAX_TOTAL = int(os.getenv("TIMEKEEPER_MAX_TOTAL", "50"))

_refine_semaphore = asyncio.Semaphore(1)
_brain_context_cache: str | None = None


def _load_brain_context() -> str:
    """Load Brain skill files once and cache. Gives the refiner LLM
    the same knowledge the Brain operates with."""
    global _brain_context_cache
    if _brain_context_cache is not None:
        return _brain_context_cache

    from pathlib import Path

    skills_dir = Path(__file__).parent.parent / "agents" / "brain_skills"
    helm_dir = Path(__file__).parent.parent.parent / "helm" / "files"

    sections: list[str] = []

    skill_files = [
        ("Brain Identity & Agents", skills_dir / "always" / "00-identity.md"),
        ("Function Rules", skills_dir / "always" / "01-function-rules.md"),
        ("Decision Guidelines", skills_dir / "always" / "06-decision-guidelines.md"),
        ("TimeKeeper Source Protocol", skills_dir / "source" / "timekeeper.md"),
    ]
    for label, path in skill_files:
        if path.exists():
            content = path.read_text().strip()
            for line in content.splitlines():
                if line.startswith("---") or line.startswith("description:") or line.startswith("tags:") or line.startswith("requires:"):
                    continue
                sections.append(line)
            sections.append("")

    agent_files = [
        ("Developer Agent Rules", helm_dir / "developer.md"),
        ("SysAdmin Agent Rules", helm_dir / "sysadmin.md"),
        ("Architect Agent Rules", helm_dir / "architect.md"),
    ]
    for label, path in agent_files:
        if path.exists():
            text = path.read_text().strip()
            summary = text[:800]
            if len(text) > 800:
                summary += "\n... (truncated)"
            sections.append(f"## {label}\n{summary}\n")

    _brain_context_cache = "\n".join(sections)
    logger.info("Brain context loaded for refiner (%d chars)", len(_brain_context_cache))
    return _brain_context_cache


@router.post("", status_code=201)
async def create_schedule(
    req: ScheduleCreateRequest,
    request: Request,
    user: UserContext = Depends(require_auth),
    blackboard: BlackboardState = Depends(get_blackboard),
) -> dict:
    """Create a new scheduled task."""
    user_count = await blackboard.count_user_schedules(user.email)
    if user_count >= TIMEKEEPER_MAX_PER_USER:
        raise HTTPException(422, f"Max {TIMEKEEPER_MAX_PER_USER} schedules per user")

    all_schedules = await blackboard.list_schedules()
    if len(all_schedules) >= TIMEKEEPER_MAX_TOTAL:
        raise HTTPException(422, f"System limit: max {TIMEKEEPER_MAX_TOTAL} active schedules")

    stamp_kwargs: dict = {"created_by_email": user.email}
    if is_iam_enabled() and auth.is_auth_enabled() and isinstance(user, PrincipalContext):
        req_scope, req_team = extract_requested_scope(request)
        try:
            stamp = resolve_interactive_scope(
                user,
                requested_scope=req_scope or req.workspace_scope,
                requested_team=req_team or req.team_id,
            )
        except IAMForbiddenError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        stamp_kwargs = {
            "workspace_scope": stamp.workspace_scope,
            "team_id": stamp.team_id,
            "workspace_id": stamp.workspace_id,
            "created_by_email": stamp.created_by_email or user.email,
        }

    sched = req.to_scheduled_event(created_by=user.email, **stamp_kwargs)
    sched_id = await blackboard.create_schedule(sched)
    logger.info("Schedule created: %s (%s) by %s", sched_id, sched.name, user.email)
    return {"id": sched_id, "status": "created"}


@router.get("")
async def list_schedules(
    request: Request,
    blackboard: BlackboardState = Depends(get_blackboard),
    caller: PrincipalContext = Depends(require_tenant_read),
) -> list[dict]:
    """List schedules visible in the caller's active workspace scope."""
    schedules = await blackboard.list_schedules()
    return [s.model_dump() for s in filter_items_for_request(request, caller, schedules)]


@router.get("/{sched_id}")
async def get_schedule(
    sched_id: str,
    blackboard: BlackboardState = Depends(get_blackboard),
    caller: PrincipalContext = Depends(require_tenant_read),
) -> dict:
    """Get a single schedule (404-then-403)."""
    sched = await blackboard.get_schedule(sched_id)
    assert_can_view_item_or_403(caller, sched, not_found_detail="Schedule not found")
    return sched.model_dump()


def _assert_schedule_mutate(user: UserContext, existing: ScheduledEvent) -> None:
    if is_tenant_iam_active() and isinstance(user, PrincipalContext):
        min_role = (
            "member"
            if getattr(existing, "workspace_scope", None) == "team" and existing.created_by == user.email
            else "maintainer"
        )
        assert_can_mutate_item_or_403(user, existing, min_team_role=min_role, not_found_detail="Schedule not found")
    elif existing.created_by != user.email:
        raise HTTPException(403, "Not the schedule owner")


@router.put("/{sched_id}")
async def update_schedule(
    sched_id: str,
    req: ScheduleCreateRequest,
    user: UserContext = Depends(require_auth),
    blackboard: BlackboardState = Depends(get_blackboard),
) -> dict:
    """Update a schedule."""
    existing = await blackboard.get_schedule(sched_id)
    if not existing:
        raise HTTPException(404, "Schedule not found")
    _assert_schedule_mutate(user, existing)

    updated = req.to_scheduled_event(
        created_by=user.email,
        workspace_scope=getattr(existing, "workspace_scope", None),
        team_id=getattr(existing, "team_id", None),
        workspace_id=getattr(existing, "workspace_id", None),
        created_by_email=getattr(existing, "created_by_email", None),
    )
    updates = updated.model_dump(exclude={"id", "created_by", "last_fired"})
    await blackboard.update_schedule(sched_id, updates)
    return {"id": sched_id, "status": "updated"}


@router.delete("/{sched_id}")
async def delete_schedule(
    sched_id: str,
    user: UserContext = Depends(require_auth),
    blackboard: BlackboardState = Depends(get_blackboard),
) -> dict:
    """Delete a schedule."""
    existing = await blackboard.get_schedule(sched_id)
    if not existing:
        raise HTTPException(404, "Schedule not found")
    _assert_schedule_mutate(user, existing)

    await blackboard.delete_schedule(sched_id, existing.created_by or user.email)
    return {"id": sched_id, "status": "deleted"}


@router.patch("/{sched_id}/toggle")
async def toggle_schedule(
    sched_id: str,
    user: UserContext = Depends(require_auth),
    blackboard: BlackboardState = Depends(get_blackboard),
) -> dict:
    """Enable/disable a schedule. ZREM on pause, ZADD on resume."""
    existing = await blackboard.get_schedule(sched_id)
    if not existing:
        raise HTTPException(404, "Schedule not found")
    _assert_schedule_mutate(user, existing)

    new_state = not existing.enabled
    await blackboard.toggle_schedule(sched_id, new_state)
    return {"id": sched_id, "enabled": new_state}


@router.post("/refine")
async def refine_instructions(
    req: RefineRequest,
    user: UserContext = Depends(require_auth),
) -> RefineResponse:
    """LLM-assisted instruction refinement. Throttled to 1 concurrent call system-wide."""
    if not _refine_semaphore._value:
        raise HTTPException(429, "Refine busy, try again in a few seconds")

    async with _refine_semaphore:
        try:
            from ..agents.llm import create_adapter

            model = os.getenv("LLM_MODEL_TIMEKEEPER", "gemini-4-hydrogen")
            adapter = create_adapter(
                provider="gemini",
                project=os.getenv("GCP_PROJECT", ""),
                location=os.getenv("GCP_LOCATION", "global"),
                model_name=model,
            )

            context_parts = []
            if req.repo_url:
                context_parts.append(f"Repository: {req.repo_url}")
            if req.mr_url:
                context_parts.append(f"MR: {req.mr_url}")
            if req.service:
                context_parts.append(f"Service: {req.service}")
            context_str = "\n".join(context_parts) if context_parts else "No specific context provided."

            brain_context = _load_brain_context()

            system_prompt = (
                "You are a prompt refinement assistant for an autonomous AI operations system called Darwin.\n"
                "Below is the system's actual Brain knowledge -- its identity, agents, decision patterns, and protocols.\n"
                "Use this to generate instructions that perfectly align with how the Brain reasons and routes tasks.\n\n"
                f"=== BRAIN KNOWLEDGE ===\n{brain_context}\n=== END BRAIN KNOWLEDGE ===\n\n"
                "Your job: refine the user's raw task description into clear instructions that:\n"
                "1. Describe the EXPECTED OUTCOME (what 'done' looks like) -- not HOW to achieve it\n"
                "2. Include SUCCESS CRITERIA the Brain can verify\n"
                "3. Specify a FAILURE PATH (what to do if it can't complete)\n"
                "4. Use vocabulary and patterns the Brain understands from its knowledge above\n"
                "5. Never prescribe which agent to use or what commands to run\n\n"
                "Return ONLY the refined instruction text. No JSON, no markdown, no explanation. Max 500 characters."
            )

            prompt = f"Context:\n{context_str}\n\nUser intent:\n{req.raw_intent}"

            temp = float(os.getenv("LLM_TEMPERATURE_TIMEKEEPER", "0.3"))
            max_tokens = int(os.getenv("LLM_MAX_TOKENS_TIMEKEEPER", "2048"))
            thinking_level = os.getenv("LLM_THINKING_TIMEKEEPER") or "low"

            from src.agents.llm import PRIORITY_HIGH, PROVIDER_VERTEX_GEMINI, record_token_usage
            async with asyncio.timeout(float(os.getenv("TIMEKEEPER_REFINE_TIMEOUT_SEC", "30"))):
                response = await adapter.generate(
                    system_prompt=system_prompt,
                    contents=prompt,
                    temperature=temp,
                    max_output_tokens=max_tokens,
                    thinking_level=thinking_level,
                    priority=PRIORITY_HIGH,
                )
            record_token_usage("timekeeper", response.usage, provider=PROVIDER_VERTEX_GEMINI)

            refined = (response.text or "").strip()
            return RefineResponse(refined=refined, reasoning="")

        except TimeoutError as e:
            logger.warning("Refine endpoint timed out")
            raise HTTPException(status_code=504, detail="LLM refine timed out") from e
        except Exception as e:
            logger.exception("Refine endpoint error")
            raise HTTPException(503, f"Refine unavailable: {e}") from e
