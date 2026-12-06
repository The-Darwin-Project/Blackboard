# BlackBoard/src/routes/iam_onboarding_schemas.py
# @ai-rules:
# 1. [Constraint]: <= 100L; Pydantic request schemas for /api/iam/onboarding and /api/iam/me/preferences.
# 2. [Pattern]: Inherits SafeBaseModel (ConfigDict(extra="forbid") -> 422 on unknown JSON keys).
"""Pydantic schemas for user onboarding and profile preference endpoints."""
from __future__ import annotations

from typing import Annotated, Optional

from pydantic import Field

from src.iam.models import WorkspaceScope
from src.iam.onboarding_models import WorkspaceView
from src.routes.iam_schemas import SafeBaseModel


class OnboardingSubmitRequest(SafeBaseModel):
    """POST /api/iam/onboarding request payload."""

    display_name: str = Field(..., min_length=1, max_length=120)
    github_username: Optional[str] = Field(default=None, max_length=64)
    gitlab_username: Optional[str] = Field(default=None, max_length=64)
    default_view: WorkspaceView = "workspace"
    default_scope: WorkspaceScope = "private"
    join_team_slugs: list[Annotated[str, Field(min_length=1, max_length=64)]] = Field(default_factory=list, max_length=10)
    request_assistance: bool = False
    assistance_message: str = Field(default="", max_length=1000)
    ai_governance_ack: bool


class PreferencesPatchRequest(SafeBaseModel):
    """PATCH /api/iam/me/preferences request payload."""

    display_name: Optional[str] = Field(default=None, max_length=120)
    github_username: Optional[str] = Field(default=None, max_length=64)
    gitlab_username: Optional[str] = Field(default=None, max_length=64)
    default_view: Optional[WorkspaceView] = None
    default_scope: Optional[WorkspaceScope] = None
