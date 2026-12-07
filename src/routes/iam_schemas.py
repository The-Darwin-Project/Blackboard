# BlackBoard/src/routes/iam_schemas.py
# @ai-rules:
# 1. [Constraint]: <= 100L; shared Pydantic request/response schemas and IAM error-to-HTTP mapping.
# 2. [Pattern]: Never return 204; all IAM routes return JSON bodies and map domain errors consistently.
"""Pydantic schemas and error mappers for /api/iam/* endpoints."""
from __future__ import annotations
from dataclasses import asdict
import re
from typing import Annotated, Any, Optional
from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator, ConfigDict
from src.iam.authz_privilege import is_effective_iam_active
from src.iam.models import (
    AdminGuardrailError, DuplicatePendingRequestError, IAMDatabaseUnavailableError,
    IAMError, IAMForbiddenError, IAMInternalError, IAMNotFoundError, IdpManagedError,
    ResourceAlreadyBoundError, ResourceType, TeamRole, IAMValidationError,
)
from src.iam.runtime import get_iam_pool, get_iam_repo
class SafeBaseModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    @model_validator(mode="after")
    def _v(self) -> "SafeBaseModel":
        for k, v in self.__dict__.items():
            if isinstance(v, str):
                if "\x00" in v or any(0xD800 <= ord(c) <= 0xDFFF for c in v): raise ValueError(f"Invalid characters in {k}")
                if "email" in k.lower() and ("@" not in v or len(v) > 254): raise ValueError(f"Invalid email in {k}")
            elif isinstance(v, (list, tuple)):
                for item in v:
                    if isinstance(item, str) and ("\x00" in item or any(0xD800 <= ord(c) <= 0xDFFF for c in item)): raise ValueError(f"Invalid characters in {k}")
        return self
_SLACK_CHAN_RE = re.compile(r"^C[A-Z0-9]{4,31}$")
def _validate_slack_channel_id(v: Optional[str]) -> Optional[str]:
    if v is None: return None
    cleaned = v.strip()
    if not cleaned: return None
    if not _SLACK_CHAN_RE.match(cleaned): raise ValueError("slack_channel_id must be a public Slack channel ID (^C[A-Z0-9]{4,31}$)")
    return cleaned
class TeamCreateRequest(SafeBaseModel):
    slug: str = Field(..., min_length=1, max_length=63, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    idp_groups: list[Annotated[str, Field(min_length=1, max_length=256)]] = Field(default_factory=list, max_length=50)
    slack_channel_id: Optional[str] = None
    _check_ch = field_validator("slack_channel_id")(_validate_slack_channel_id)
class TeamUpdateRequest(SafeBaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)
    idp_groups: Optional[list[Annotated[str, Field(min_length=1, max_length=256)]]] = Field(default=None, max_length=50)
    slack_channel_id: Optional[str] = None
    _check_ch = field_validator("slack_channel_id")(_validate_slack_channel_id)
class MembershipUpsertRequest(SafeBaseModel):
    role: TeamRole
class JoinRequestCreate(SafeBaseModel): team_slug: str = Field(..., min_length=1, max_length=64); requested_role: TeamRole = "member"; message: str = Field(default="", max_length=1000)
class JoinDecisionRequest(SafeBaseModel): approve: bool; role: Optional[TeamRole] = None
class AssistanceRequestCreate(SafeBaseModel): message: str = Field(default="", max_length=1000)
class AssistanceResolveRequest(SafeBaseModel): assigned_team_slug: Optional[str] = Field(default=None, max_length=64); role: TeamRole = "member"
class BindingCreateRequest(SafeBaseModel): team_slug: str = Field(..., min_length=1, max_length=64); resource_type: ResourceType; resource_key: str = Field(..., min_length=1, max_length=256)
class BindingUpdateRequest(SafeBaseModel): team_slug: str = Field(..., min_length=1, max_length=64)
class PlatformAdminPatchRequest(SafeBaseModel): is_platform_admin: Optional[bool] = None; is_admin: Optional[bool] = None
def _serialize_val(v: Any) -> Any:
    if hasattr(v, "isoformat"): return v.isoformat()
    if hasattr(v, "__dataclass_fields__"): return {k: _serialize_val(val) for k, val in asdict(v).items()}
    if isinstance(v, dict): return {k: _serialize_val(val) for k, val in v.items()}
    if isinstance(v, (list, tuple)): return [_serialize_val(x) for x in v]
    return v
def serialize_record(rec: Any) -> dict[str, Any]:
    """Convert IAM dataclass record to JSON-safe dict."""
    if hasattr(rec, "__dataclass_fields__"):
        return _serialize_val(rec)
    return {k: _serialize_val(v) for k, v in rec.items()} if isinstance(rec, dict) else _serialize_val(rec)
def active_repo_or_503() -> Any:
    """Return active IAM repository if IAM+auth enabled and PG healthy, else 503."""
    if not is_effective_iam_active(): raise HTTPException(status_code=503, detail="iam_disabled")
    pool = get_iam_pool()
    if pool is not None and not pool.is_healthy: raise HTTPException(status_code=503, detail="iam_unavailable")
    repo = get_iam_repo()
    if repo is None: raise HTTPException(status_code=503, detail="iam_unavailable")
    return repo
def raise_iam_http(exc: IAMError) -> None:
    """Map domain IAMError subclasses to HTTP status codes."""
    if isinstance(exc, IAMDatabaseUnavailableError): raise HTTPException(status_code=503, detail="iam_unavailable") from exc
    if isinstance(exc, IAMForbiddenError): raise HTTPException(status_code=403, detail=str(exc)) from exc
    if isinstance(exc, (IdpManagedError, DuplicatePendingRequestError, ResourceAlreadyBoundError)): raise HTTPException(status_code=409, detail=str(exc)) from exc
    if isinstance(exc, IAMNotFoundError): raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, (AdminGuardrailError, IAMValidationError)): raise HTTPException(status_code=400, detail=str(exc)) from exc
    if isinstance(exc, IAMInternalError): raise HTTPException(status_code=500, detail="iam_internal_error") from exc
    raise HTTPException(status_code=409, detail=str(exc)) from exc
