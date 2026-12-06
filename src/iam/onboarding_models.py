# BlackBoard/src/iam/onboarding_models.py
# @ai-rules:
# 1. [Constraint]: <= 100L; pure domain DTOs & validators -- NEVER import fastapi, asyncpg, redis, or adapter layers.
# 2. [Pattern]: JOIN_ROLES & MAX_PENDING_JOIN_REQUESTS_PER_USER are canonical constants shared across use-cases & repos.
"""Pure onboarding DTOs, constants, and display_name / VCS handle validators."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

from src.iam.models import IAMValidationError, WorkspaceScope
from src.iam.records import AssistanceRequestRecord, JoinRequestRecord, UserRecord

WorkspaceView = Literal["workspace", "ops"]
JOIN_ROLES: frozenset[str] = frozenset({"viewer", "member", "maintainer"})
MAX_PENDING_JOIN_REQUESTS_PER_USER = 10

_GH_RE = re.compile(r"^[a-zA-Z0-9](?:[a-zA-Z0-9]|-(?=[a-zA-Z0-9])){0,38}$")
_GL_RE = re.compile(r"^[a-zA-Z0-9_](?:[a-zA-Z0-9._-]{0,62}[a-zA-Z0-9_])?$")
_BANNED_DISPLAY_CHARS = frozenset("<>[]")
_BANNED_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp"})
_RESERVED_DISPLAY_NAMES = frozenset({"friday", "jarvis", "darwin", "system", "brain", "dispatcher", "anonymous"})


def normalize_vcs_username(raw: str | None, kind: Literal["github", "gitlab"]) -> str | None:
    """Strip optional leading '@' and validate GitHub/GitLab username format."""
    if raw is None:
        return None
    val = raw.strip()
    if val.startswith("@"):
        val = val[1:].strip()
    if not val:
        return None
    field = f"{kind}_username"
    if kind == "github":
        if len(val) > 39 or not _GH_RE.match(val):
            raise IAMValidationError("Invalid GitHub username format", field=field)
    else:
        if len(val) > 64 or ".." in val or "/" in val or not _GL_RE.match(val):
            raise IAMValidationError("Invalid GitLab username format", field=field)
    return val


def validate_display_name(raw: str) -> str:
    """Validate and normalize display_name, rejecting control/bidi/tag and prompt-injection chars."""
    if not isinstance(raw, str):
        raise IAMValidationError("Display name is required", field="display_name")
    for ch in raw:
        if ch in _BANNED_DISPLAY_CHARS or unicodedata.category(ch) in _BANNED_CATEGORIES or 0xE0000 <= ord(ch) <= 0xE007F:
            raise IAMValidationError("Display name contains forbidden characters", field="display_name")
    cleaned = raw.strip()
    if not cleaned or len(cleaned) > 120:
        raise IAMValidationError("Display name must be between 1 and 120 characters", field="display_name")
    if cleaned.lower() in _RESERVED_DISPLAY_NAMES:
        raise IAMValidationError("Display name is reserved", field="display_name")
    return cleaned


@dataclass(frozen=True)
class OnboardingInput:
    """Pure command payload for completing user onboarding."""
    display_name: str
    github_username: str | None = None
    gitlab_username: str | None = None
    default_view: WorkspaceView = "workspace"
    default_scope: WorkspaceScope = "private"
    join_team_slugs: tuple[str, ...] = ()
    request_assistance: bool = False
    assistance_message: str = ""
    ai_governance_ack: bool = False
    surface: Literal["web", "slack"] = "web"


@dataclass(frozen=True)
class PreferencesInput:
    """Pure command payload for updating user preferences."""
    display_name: str | None = None
    github_username: str | None = None
    clear_github: bool = False
    gitlab_username: str | None = None
    clear_gitlab: bool = False
    default_view: WorkspaceView | None = None
    default_scope: WorkspaceScope | None = None


@dataclass(frozen=True)
class OnboardingResult:
    """Result returned after committing user onboarding."""
    user: UserRecord
    created_join_requests: tuple[JoinRequestRecord, ...] = ()
    created_assistance_request: AssistanceRequestRecord | None = None


@dataclass(frozen=True)
class DecisionOutcome:
    """Outcome of deciding a join request or resolving an assistance request."""
    record: JoinRequestRecord | AssistanceRequestRecord
    already_decided: bool = False
