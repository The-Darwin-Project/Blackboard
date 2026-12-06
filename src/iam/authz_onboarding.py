# BlackBoard/src/iam/authz_onboarding.py
# @ai-rules:
# 1. [Constraint]: <= 100L; acyclic authz leaf -- imports ONLY typing, fastapi, src.auth, src.iam.models, src.iam.runtime.
# 2. [Pattern]: Canonical is_onboarding_enforced() and getattr-safe classify_onboarding() / assert_onboarded().
"""Acyclic onboarding enforcement leaf shared by auth, authz guards, routes, WS, and Slack."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import HTTPException

from src import auth
from src.iam.runtime import is_enforce_onboarding, is_iam_enabled

OnboardingOutcome = Literal["allow", "unauthenticated", "iam_unavailable", "onboarding_required"]


def is_onboarding_enforced() -> bool:
    """Return True iff IAM, auth, and IAM_ENFORCE_ONBOARDING are all enabled."""
    return bool(is_iam_enabled() and auth.is_auth_enabled() and is_enforce_onboarding())


def classify_onboarding(
    principal: Any,
    *,
    allow_degraded_read: bool = False,
    stateless_break_glass: bool = False,
) -> OnboardingOutcome:
    """Classify a principal or raw UserContext for onboarding enforcement."""
    if not getattr(principal, "email", None):
        return "unauthenticated"
    degraded = bool(getattr(principal, "iam_degraded", False))
    if degraded and not (allow_degraded_read or stateless_break_glass):
        return "iam_unavailable"
    onboarded = getattr(principal, "onboarding_completed_at", None)
    acked = getattr(principal, "ai_governance_ack_at", None)
    if not degraded and (onboarded is None or acked is None):
        return "onboarding_required"
    return "allow"


def assert_onboarded(
    principal: Any,
    *,
    allow_degraded_read: bool = False,
    stateless_break_glass: bool = False,
) -> None:
    """Raise 401, 503, or 403 onboarding_required when classify_onboarding denies access."""
    outcome = classify_onboarding(
        principal,
        allow_degraded_read=allow_degraded_read,
        stateless_break_glass=stateless_break_glass,
    )
    if outcome == "unauthenticated":
        raise HTTPException(status_code=401, detail="Authentication required")
    if outcome == "iam_unavailable":
        raise HTTPException(status_code=503, detail="iam_unavailable")
    if outcome == "onboarding_required":
        raise HTTPException(status_code=403, detail="onboarding_required")
