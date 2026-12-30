# BlackBoard/src/auth.py
# @ai-rules:
# 1. [Constraint]: Gated on DEX_ENABLED env var. When false, all functions return anonymous stubs.
# 2. [Pattern]: UserContext is the single identity abstraction -- all consumers use .label for display.
# 3. [Gotcha]: Slack users always have named identity regardless of DEX_ENABLED setting.
# 4. [Pattern]: _validate_jwt() is pure crypto -- zero network calls. Keys provided by OIDCKeyAdapter.
# 5. [Pattern]: get_user_from_request/get_user_from_slack extract authenticated UserContext across JWT, TrustedProxy, and Slack.
# 6. [Pattern]: require_auth enforces named identity (401) + onboarding when enforced; require_authenticated_if_enabled delegates authN + onboarding read gate to src/iam/authz_identity.py.
# 7. [Pattern]: Trusted-proxy path (TRUSTED_PROXY_ENABLED) is checked BEFORE JWT. Uses hmac.compare_digest for timing-safe secret comparison.
# 8. [Gotcha]: TRUSTED_PROXY_ENABLED and TRUSTED_PROXY_SECRET are read at import time. Tests must patch module constants directly, not env vars.
# 9. [Pattern]: require_obs_admin enforces Privilege-First OBS_ADMIN_GROUPS / IAM platform_admin (with break-glass onboarding check when enforced) directly over get_user_from_request.
# 10. [Pattern]: can_append_message / can_override_domain are PURE boolean predicates -- zero side effects,
#     zero logging. Callers (dashboard_ws.py, chat.py, queue.py) own all structured audit/rejection logging.
# 11. [Pattern]: All src.iam.* imports in auth.py MUST remain function-local to avoid UserContext circular imports with src/iam/models.py.
"""User identity domain -- pure JWT validation and UserContext abstraction.

When dex.enabled=false (default): returns anonymous UserContext for Dashboard users.
When dex.enabled=true:  validates JWT against pre-cached keys, returns named UserContext.
When TRUSTED_PROXY_ENABLED=true: accepts X-Forwarded-Email + X-BFF-Token from in-cluster BFF.

Network concerns (JWKS fetch, SSL) live in adapters/oidc_adapter.py, not here;
require_authenticated_if_enabled and require_obs_admin delegate IAM resolution/fallback to src/iam/.
"""
from __future__ import annotations

import hmac
import logging
import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Optional

import jwt
from starlette.requests import Request

from .utils.prompt_sanitize import PROMPT_NAME_MAX_LEN, sanitize_prompt_text

if TYPE_CHECKING:
    from .adapters.oidc_adapter import OIDCKeyAdapter

logger = logging.getLogger(__name__)

DEX_ENABLED = os.getenv("DEX_ENABLED", "false").lower() == "true"
DEX_ISSUER_URL = os.getenv("DEX_ISSUER_URL", "")
DEX_CLIENT_ID = os.getenv("DEX_CLIENT_ID", "darwin-dashboard")
# Default false for single-connector OpenShift OAuth Dex (T-7); Helm defaults fail-closed true for non-OpenShift setups.
OIDC_REQUIRE_EMAIL_VERIFIED = os.getenv("OIDC_REQUIRE_EMAIL_VERIFIED", "false").lower() == "true"
OIDC_TREAT_MISSING_GROUPS_AS_EMPTY = os.getenv("OIDC_TREAT_MISSING_GROUPS_AS_EMPTY", "false").lower() == "true"

TRUSTED_PROXY_ENABLED = os.getenv("TRUSTED_PROXY_ENABLED", "false").lower() == "true"
TRUSTED_PROXY_SECRET = os.getenv("TRUSTED_PROXY_SECRET", "")

# Dex groups (JWT "groups" claim, see _claims_to_user) allowed to perform irreversible,
# global-scope observation-series mutations (delete/rename/bulk-delete). Comma-separated.
OBS_ADMIN_GROUPS_RAW = frozenset(
    g.strip() for g in os.getenv("OBS_ADMIN_GROUPS", "").split(",") if g.strip()
)
OBS_ADMIN_GROUPS = frozenset(g.lower() for g in OBS_ADMIN_GROUPS_RAW)

# Dex groups allowed to approve unowned automation events when DEX is enabled. Comma-separated.
# Fails closed like OBS_ADMIN_GROUPS: unset means deny-all, NOT a permissive built-in default --
# generic names like "admin"/"maintainer" risk silently granting approval rights if they
# collide with pre-existing corporate IdP groups once Dex is enabled.
APPROVER_GROUPS_RAW = frozenset(
    g.strip() for g in os.getenv("APPROVER_GROUPS", "").split(",") if g.strip()
)
APPROVER_GROUPS = frozenset(g.lower() for g in APPROVER_GROUPS_RAW)


def is_auth_enabled() -> bool:
    """Return True when either Dex OIDC or Trusted Proxy BFF auth is enabled."""
    return bool(DEX_ENABLED or TRUSTED_PROXY_ENABLED)


def is_valid_bff_token(raw_token: str | None) -> bool:
    """Timing-safe check of X-BFF-Token against TRUSTED_PROXY_SECRET; fails closed if secret unset."""
    if not TRUSTED_PROXY_SECRET or not raw_token:
        return False
    if not isinstance(raw_token, str) or not isinstance(TRUSTED_PROXY_SECRET, str):
        return False
    return hmac.compare_digest(raw_token.encode("utf-8"), TRUSTED_PROXY_SECRET.encode("utf-8"))

_oidc_adapter: OIDCKeyAdapter | None = None


def set_oidc_adapter(adapter: OIDCKeyAdapter) -> None:
    """Inject the OIDC key adapter at startup. Called from main.py lifespan."""
    global _oidc_adapter
    _oidc_adapter = adapter


@dataclass
class UserContext:
    """Authenticated user identity.

    dex.enabled=false: user_id="anonymous", display_name=None -> label returns "anonymous"
    dex.enabled=true:  populated from JWT claims -> label returns the user's real name
    Slack source:      always populated from Slack user profile regardless of dex setting
    """
    user_id: str = "anonymous"
    display_name: Optional[str] = None
    email: Optional[str] = None
    source: str = "dashboard"
    roles: list[str] = field(default_factory=list)
    full_name: Optional[str] = None  # JWT "name" claim (profile scope) -- prompt display only
    jwt_exp: float | None = field(default=None, repr=False, compare=False)
    groups_claim_present: bool = field(default=False, repr=False, compare=False)

    @property
    def label(self) -> str:
        return self.display_name or self.user_id


def prompt_display_name(user) -> Optional[str]:
    """Human name for prompts/turn labels: onboarded display_name > full_name > label (never 'anonymous').

    isinstance checks keep duck-typed test doubles (MagicMock) from leaking
    non-string values into pydantic-validated fields. label/display_name are NOT
    changed -- approval stamping and audit use them.
    """
    if getattr(user, "onboarding_completed_at", None) is not None:
        dn = getattr(user, "display_name", None)
        if isinstance(dn, str):
            cleaned_dn = sanitize_prompt_text(dn, max_len=PROMPT_NAME_MAX_LEN).strip()
            if cleaned_dn:
                return cleaned_dn
    full = getattr(user, "full_name", None)
    if isinstance(full, str):
        cleaned = sanitize_prompt_text(full, max_len=PROMPT_NAME_MAX_LEN).strip()
        if cleaned:
            return cleaned
    label = getattr(user, "label", None)
    if isinstance(label, str) and label != "anonymous":
        return sanitize_prompt_text(label, max_len=PROMPT_NAME_MAX_LEN).strip() or None
    return None


def _validate_jwt(token: str) -> dict:
    """Decode and validate a JWT against cached signing keys. Pure crypto, zero network.

    Validates: signature (pre-cached JWKS key), iss (DEX_ISSUER_URL), aud (DEX_CLIENT_ID), exp.
    Returns claims dict on success, raises on failure.
    """
    if not _oidc_adapter or not _oidc_adapter.loaded:
        raise ValueError("OIDC keys not loaded")

    header = jwt.get_unverified_header(token)
    kid = header.get("kid", "")
    key = _oidc_adapter.get_signing_key(kid)

    return jwt.decode(
        token,
        key,
        algorithms=["RS256", "ES256"],
        issuer=DEX_ISSUER_URL,
        audience=DEX_CLIENT_ID,
        options={"verify_exp": True, "require": ["exp"]},
    )


def _claims_to_user(claims: dict) -> UserContext:
    """Map JWT claims to UserContext."""
    if OIDC_REQUIRE_EMAIL_VERIFIED and claims.get("email_verified") is not True:
        raise ValueError("OIDC email_verified claim is required")
    email = _validate_raw_email(claims.get("email"))
    exp = claims.get("exp")
    raw_groups = claims.get("groups")
    groups_present = ("groups" in claims and isinstance(raw_groups, list)) or (
        OIDC_TREAT_MISSING_GROUPS_AS_EMPTY and raw_groups is None
    )
    return UserContext(
        user_id=claims.get("sub", "unknown"),
        display_name=claims.get("preferred_username") or claims.get("name") or email or "unknown",
        email=email,
        source="dashboard",
        roles=list(raw_groups) if isinstance(raw_groups, list) else [],
        full_name=claims.get("name"),
        jwt_exp=float(exp) if exp is not None else None,
        groups_claim_present=groups_present,
    )


def _get_header(headers: Any, name: str) -> str:
    """Case-insensitive header lookup supporting both Starlette Headers and plain dicts in tests."""
    val = headers.get(name)
    if val:
        return val
    target = name.lower()
    for k, v in headers.items():
        if isinstance(k, str) and k.lower() == target:
            return v
    return ""


def get_user_from_websocket(websocket) -> UserContext:
    """Extract user identity from WebSocket connection.

    Priority:
    1. Trusted proxy header (X-Forwarded-Email + X-BFF-Token) when TRUSTED_PROXY_ENABLED
    2. JWT from ?token= query param when DEX_ENABLED
    3. Anonymous fallback

    On validation failure: returns anonymous (caller decides whether to reject).
    """
    if TRUSTED_PROXY_ENABLED:
        bff_token = _get_header(websocket.headers, "x-bff-token")
        forwarded_email = _get_header(websocket.headers, "x-forwarded-email")
        if forwarded_email and is_valid_bff_token(bff_token):
            forwarded_email = _validate_raw_email(forwarded_email)
            if forwarded_email:
                logger.info("Trusted proxy auth: %s (source=release-console)", forwarded_email)
                return UserContext(
                    user_id=forwarded_email,
                    display_name=forwarded_email.split("@")[0],
                    email=forwarded_email,
                    source="release-console",
                )

    if not DEX_ENABLED:
        return UserContext()

    token = websocket.query_params.get("token", "")
    if not token:
        return UserContext()

    try:
        claims = _validate_jwt(token)
        return _claims_to_user(claims)
    except Exception as e:
        logger.debug("JWT validation failed for WS: %s", e)
        return UserContext()


def get_user_from_request(request) -> UserContext:
    """Extract user identity from REST Authorization: Bearer header.

    When DEX_ENABLED=false: returns anonymous stub.
    When DEX_ENABLED=true: validates JWT, returns named UserContext.
    """
    if TRUSTED_PROXY_ENABLED:
        email = _get_header(request.headers, "x-forwarded-email")
        token = _get_header(request.headers, "x-bff-token")
        if email and is_valid_bff_token(token):
            email = _validate_raw_email(email)
            if email:
                return UserContext(
                    user_id=email,
                    display_name=email.split("@")[0] if "@" in email else email,
                    email=email,
                    source="trusted_proxy",
                )

    if not DEX_ENABLED:
        return UserContext()

    auth_header = _get_header(request.headers, "authorization")
    if not auth_header.lower().startswith("bearer "):
        return UserContext()

    token = auth_header[7:]
    try:
        claims = _validate_jwt(token)
        return _claims_to_user(claims)
    except Exception as e:
        logger.debug("JWT validation failed for REST: %s", e)
        return UserContext()


def get_user_from_slack(
    user_id: str,
    display_name: str,
    email: str = "",
    roles: list[str] | None = None,
) -> UserContext:
    """Create UserContext from Slack user profile (always named, independent of dex setting)."""
    return UserContext(
        user_id=user_id,
        display_name=display_name,
        email=email,
        roles=roles or [],
        source="slack",
    )


async def require_auth(request: Request) -> UserContext:
    """FastAPI Depends() -- enforces named identity (401) and IAM/onboarding resolution when enabled.

    Use on mutation endpoints that need owner attribution (e.g., TimeKeeper CRUD).
    Read-only endpoints can use get_user_from_request() directly for graceful degradation.
    """
    from fastapi import HTTPException
    from .iam.authz_onboarding import assert_onboarded, is_onboarding_enforced
    from .iam.runtime import is_iam_enabled

    user = get_user_from_request(request)
    if not user.email:
        raise HTTPException(status_code=401, detail="Authentication required")
    if is_iam_enabled() and is_auth_enabled():
        from .iam.authz_identity import resolve_principal_from_user

        principal = await resolve_principal_from_user(user)
        if is_onboarding_enforced():
            assert_onboarded(principal, allow_degraded_read=False)
        elif getattr(principal, "iam_degraded", False):
            raise HTTPException(status_code=503, detail="iam_unavailable")
        return principal
    return user


async def require_authenticated_if_enabled(request: Request) -> UserContext:
    """FastAPI Depends() -- enforces 401 and onboarding read gate when enabled; stateless principal when off."""
    from .iam.authz_identity import require_authenticated_if_enabled as _impl

    return await _impl(request)


async def require_obs_admin(request: Request) -> UserContext:
    """FastAPI Depends() -- enforces named identity AND observation-admin group or IAM platform_admin.

    Privilege-First: checks OBS_ADMIN_GROUPS / platform_admin before onboarding (with break-glass on PG outage).
    """
    from fastapi import HTTPException
    from .iam.authz_identity import has_stateless_admin, resolve_principal_from_user
    from .iam.authz_onboarding import assert_onboarded, is_onboarding_enforced
    from .iam.runtime import is_iam_enabled

    user = get_user_from_request(request)
    if not user.email:
        raise HTTPException(status_code=401, detail="Authentication required")

    bg, enforced = has_stateless_admin(user), is_onboarding_enforced()
    if not enforced and bg:
        return user
    if enforced or (is_iam_enabled() and is_auth_enabled()):
        principal = await resolve_principal_from_user(user)
        if getattr(principal, "is_platform_admin", False) is True or (enforced and bg):
            if enforced:
                assert_onboarded(principal, stateless_break_glass=bg)
            return principal
        if getattr(principal, "iam_degraded", False) is True:
            raise HTTPException(status_code=503, detail="iam_unavailable")

    logger.warning(
        "Denied observation-admin action for %s: roles=%s do not intersect configured "
        "OBS_ADMIN_GROUPS=%s",
        user.email, user.roles, sorted(OBS_ADMIN_GROUPS),
    )
    raise HTTPException(status_code=403, detail="Observation-admin group membership required")


# =============================================================================
# Pure Boolean Ownership Predicates
# =============================================================================


def _validate_raw_email(email: str | None) -> str | None:
    """Validate email preserving original case."""
    if not email or not isinstance(email, str) or not email.isascii():
        return None
    cleaned = email.strip()
    if not cleaned or len(cleaned) > 254 or any(ord(c) < 32 or ord(c) == 127 for c in cleaned):
        return None
    return cleaned

def _normalize_email(email: str | None) -> str | None:
    if not email or not isinstance(email, str):
        return None
    if not email.isascii():
        return None
    s = email.strip().lower()
    if not s or len(s) > 254 or any(ord(c) < 32 or ord(c) == 127 for c in s):
        return None
    return s


def can_append_message(
    created_by_email: str | None,
    user_email: str | None,
    auth_enabled: bool | None = None,
) -> bool:
    """Decide whether a caller may append a message to an event.

    Pure boolean -- zero side effects, zero logging.  Callers own all
    structured audit logging (event_id, caller_email, owner_email).

    Rules:
    - Owned event (created_by_email is not None): unconditional ownership
      match required (created_by_email == user_email), regardless of auth mode.
    - Unowned/automated event (created_by_email is None):
        * auth_enabled=True  -> caller MUST be authenticated (bool(user_email)).
        * auth_enabled=False -> open to all (dev/local, no auth configured).
    - auth_enabled=None falls back to module-global DEX_ENABLED | TRUSTED_PROXY_ENABLED.
    """
    if auth_enabled is None:
        auth_enabled = bool(DEX_ENABLED or TRUSTED_PROXY_ENABLED)

    norm_created = _normalize_email(created_by_email)
    norm_user = _normalize_email(user_email)

    if norm_created is not None:
        return norm_created == norm_user

    # Unowned / automated event
    if auth_enabled:
        return norm_user is not None
    return True


def can_override_domain(
    created_by_email: str | None,
    user_email: str | None,
) -> bool:
    """Decide whether a caller may force-override an event's domain (enforce-casual).

    Strictly deny-by-default for unowned events:
    unconditionally requires created_by_email is not None AND created_by_email == user_email.
    Observer/automated events can NEVER be forced to casual.

    Pure boolean -- zero side effects, zero logging.
    """
    norm_created = _normalize_email(created_by_email)
    norm_user = _normalize_email(user_email)
    if norm_created is None:
        return False
    return norm_created == norm_user


def _repo_from_vcs_url(url: Any) -> tuple[str | None, str | None]:
    """Extract (platform, repo) from a validated VCS MR/PR URL, or (None, None)."""
    if not isinstance(url, str) or not url.strip():
        return None, None
    from .utils.vcs_target import parse_vcs_target_url
    if not (parsed := parse_vcs_target_url(url)):
        return None, None
    repo = (
        f"{parsed['owner']}/{parsed['repo']}"
        if parsed.get("platform") == "github" and parsed.get("owner") and parsed.get("repo")
        else parsed.get("project_path")
    )
    return parsed.get("platform"), repo


def _normalize_vcs_repo(repo: Any) -> str | None:
    """Return canonical owner/repo or group/project path, rejecting blank or numeric-only IDs."""
    if not isinstance(repo, str):
        return None
    s = repo.strip()
    return s if s and not s.isdigit() and "/" in s else None


def _interactive_git_merge_target(event: Any) -> tuple[str | None, str | None] | None:
    """Return (resource_type, repo) for interactive git_merge approvals, or None."""
    if getattr(event, "source", None) not in ("chat", "slack"):
        return None
    pending = getattr(event, "pending_approval", None)
    if pending is not None:
        if getattr(pending, "category", None) != "git_merge":
            return None
        plat = getattr(pending, "target_platform", None) or None
        repo = _normalize_vcs_repo(getattr(pending, "target_repo", None))
        if not (plat and repo):
            url_plat, url_repo = _repo_from_vcs_url(getattr(pending, "target_url", None))
            plat = plat or url_plat
            repo = repo or _normalize_vcs_repo(url_repo)
        if not repo:
            from .utils.vcs_target import extract_evidence_vcs

            ev = getattr(getattr(event, "event", None), "evidence", None) or getattr(event, "evidence", None)
            ev_plat, ev_repo, _mr_id, ev_url = extract_evidence_vcs(ev)
            if not plat or ev_plat == plat:
                _, ev_url_repo = _repo_from_vcs_url(ev_url)
                plat = plat or ev_plat
                repo = _normalize_vcs_repo(ev_url_repo or ev_repo)
    else:
        from .utils.vcs_target import extract_evidence_vcs

        ev = getattr(getattr(event, "event", None), "evidence", None) or getattr(event, "evidence", None)
        ev_plat, ev_repo, _mr_id, ev_url = extract_evidence_vcs(ev)
        if ev_plat not in ("github", "gitlab"):
            return None
        plat = ev_plat
        _, url_repo = _repo_from_vcs_url(ev_url)
        repo = _normalize_vcs_repo(url_repo or ev_repo)
    rtype = {"github": "github_repo", "gitlab": "gitlab_repo"}.get(str(plat).lower()) if plat else None
    return (rtype, repo) if (rtype and repo) else (rtype, None)


async def warm_approval_target_binding(event: Any) -> bool:
    """Warm IAM repo binding cache before pure can_approve_event evaluation.

    Returns False when tenancy is enforced, IAM repo is initialized, and the
    local binding cache remains cold (None) after lookup/error; True otherwise.
    """
    from .iam import binding_resolver
    from .iam.runtime import get_iam_repo, is_iam_enabled, is_tenancy_enforced

    if not (is_iam_enabled() and (target := _interactive_git_merge_target(event))):
        return True
    rtype, repo = target
    if not (rtype and repo):
        return True
    try:
        await binding_resolver.resolve_bound_team([(rtype, repo)])
    except Exception as exc:
        logger.warning(
            "Failed to warm IAM repo binding cache for event %s: %s",
            getattr(event, "id", "?"),
            exc,
        )
        if is_tenancy_enforced() and get_iam_repo() is not None and getattr(binding_resolver, "_CACHE", None) is None:
            return False
        return True
    if is_tenancy_enforced() and get_iam_repo() is not None and getattr(binding_resolver, "_CACHE", None) is None:
        logger.warning(
            "IAM repo binding cache remains cold for event %s during tenancy enforcement",
            getattr(event, "id", "?"),
        )
        return False
    return True


def can_approve_event(
    user: UserContext,
    event: Any,
    auth_enabled: bool | None = None,
) -> bool:
    """Decide whether a caller may approve an event.

    Pure boolean -- zero side effects, zero logging. Callers own audit logging.

    Rules:
    - auth_enabled=False (dev/local): open to all.
    - auth_enabled=True:
        * Caller MUST have authenticated identity (non-empty email).
        * Interactive chat/Slack git_merge approvals:
            - IAM mode: bound repo team maintainer/team_admin or platform admin (unresolvable repo fails closed).
            - Non-IAM mode: requires APPROVER_GROUPS or OBS_ADMIN_GROUPS membership.
        * Owned event (created_by_email is set): creator may approve, OR users with approver/admin role.
        * Unowned/automation event (created_by_email is None): requires maintainer/admin role in APPROVER_GROUPS (or OBS_ADMIN_GROUPS).
    """
    if auth_enabled is None:
        auth_enabled = bool(DEX_ENABLED or TRUSTED_PROXY_ENABLED)

    if not auth_enabled:
        return True

    norm_user = _normalize_email(user.email)
    if not norm_user:
        return False

    if getattr(user, "is_platform_admin", False) is True:
        return True

    user_roles_lower = {str(r).strip().lower() for r in (user.roles or ()) if str(r).strip()}
    approver_groups_lower = {str(g).strip().lower() for g in (APPROVER_GROUPS or ()) if str(g).strip()}
    obs_admin_groups_lower = {str(g).strip().lower() for g in (OBS_ADMIN_GROUPS or ()) if str(g).strip()}
    has_approver_role = bool(user_roles_lower & (approver_groups_lower | obs_admin_groups_lower))

    merge_target = _interactive_git_merge_target(event)

    from .iam.models import ROLE_RANK, PrincipalContext
    from .iam.runtime import is_iam_enabled

    if is_iam_enabled() and isinstance(user, PrincipalContext):
        from .iam.authz_tenancy import can_mutate_tenant_item, infer_tenant_stamp

        if merge_target is not None:
            from .iam.binding_resolver import get_cached_bindings, normalize_resource_key

            rtype, repo = merge_target
            if not (rtype and repo):
                if getattr(user, "iam_degraded", False) is True:
                    return bool(getattr(user, "break_glass_eligible", False) is True) or has_approver_role
                return False
            bound_team = get_cached_bindings().get((rtype, normalize_resource_key(rtype, repo)))
            if bound_team is not None:
                if user.has_team_role(bound_team, "maintainer"):
                    return True
                if getattr(user, "iam_degraded", False) is True:
                    return bool(getattr(user, "break_glass_eligible", False) is True) or has_approver_role
                return False
            stamp = infer_tenant_stamp(event)
            if stamp.workspace_scope == "team":
                if can_mutate_tenant_item(user, event, min_team_role="maintainer"):
                    return True
                if getattr(user, "iam_degraded", False) is True:
                    return bool(getattr(user, "break_glass_eligible", False) is True) or has_approver_role
                return False
            if stamp.workspace_scope == "private":
                if not can_mutate_tenant_item(user, event, min_team_role="maintainer"):
                    return bool(
                        getattr(user, "iam_degraded", False) is True
                        and getattr(user, "break_glass_eligible", False) is True
                    )
                return has_approver_role or any(
                    ROLE_RANK.get(m.role, 0) >= ROLE_RANK["maintainer"]
                    for m in getattr(user, "team_memberships", ())
                )
            if getattr(user, "iam_degraded", False) is True:
                return bool(getattr(user, "break_glass_eligible", False) is True) or has_approver_role
            return False

        if can_mutate_tenant_item(user, event, min_team_role="maintainer"):
            return True
        if getattr(user, "iam_degraded", False) is True:
            return bool(getattr(user, "break_glass_eligible", False) is True) or (
                has_approver_role and infer_tenant_stamp(event).workspace_scope != "private"
            )
        return False

    if merge_target is not None:
        return has_approver_role

    norm_created = _normalize_email(getattr(event, "created_by_email", None))
    if norm_created is not None:
        return norm_created == norm_user or has_approver_role

    # Unowned / automated event requires maintainer or admin group membership
    return has_approver_role


def approval_denial_detail(event: Any, *, action: str = "approve") -> str:
    """Return an actionable 403 detail string naming required roles for approval denials."""
    if _interactive_git_merge_target(event) is not None:
        from .iam.runtime import is_iam_enabled

        if is_iam_enabled():
            return (
                f"Forbidden: Interactive git_merge {action} requires bound team maintainer, "
                "team_admin, or platform_admin role."
            )
        return (
            f"Forbidden: Interactive git_merge {action} requires membership in "
            "APPROVER_GROUPS or OBS_ADMIN_GROUPS."
        )
    return f"Forbidden: User not authorized to {action} this event"


def warn_if_non_iam_approver_groups_empty() -> bool:
    """Warn at startup if auth is enabled without IAM and no approver groups are configured."""
    from .iam.runtime import is_iam_enabled

    if is_auth_enabled() and not is_iam_enabled() and not (APPROVER_GROUPS or OBS_ADMIN_GROUPS):
        logger.warning(
            "Auth is enabled with IAM disabled, but both APPROVER_GROUPS and OBS_ADMIN_GROUPS are empty; "
            "all unowned and interactive git_merge approvals will fail closed (403)."
        )
        return True
    return False


def can_rename_event(
    created_by_email: str | None,
    user_email: str | None,
    source: str,
    roles: list[str],
    auth_enabled: bool | None = None,
) -> bool:
    """Decide whether a caller may rename an event.

    Pure boolean -- zero side effects, zero logging. Callers own audit logging.

    Rules:
    - Strict source restriction: only user-initiated events (source in ("chat", "slack"))
      can be renamed via user API. Automated events return False.
    - If auth_enabled is False: open to all for permitted sources (dev/local).
    - If auth_enabled is True:
        * Approver or Observation-admin roles can rename any permitted-source event.
        * Otherwise, caller must be authenticated and match event owner:
          created_by_email is not None and user_email == created_by_email.
    """
    if source not in ("chat", "slack"):
        return False
    if auth_enabled is None:
        auth_enabled = bool(DEX_ENABLED or TRUSTED_PROXY_ENABLED)
    if not auth_enabled:
        return True
    user_roles_lower = {r.strip().lower() for r in (roles or [])}
    approver_groups_lower = {g.strip().lower() for g in APPROVER_GROUPS}
    obs_admin_groups_lower = {g.strip().lower() for g in OBS_ADMIN_GROUPS}
    if user_roles_lower & (approver_groups_lower | obs_admin_groups_lower):
        return True
    norm_created = _normalize_email(created_by_email)
    norm_user = _normalize_email(user_email)
    if not norm_user or not norm_created:
        return False
    return norm_user == norm_created


def resolve_approval_identity(
    email: str | None,
    label: str | None,
    fallback: str | None = None,
) -> tuple[str | None, str | None]:
    """Normalize (approved_by, display_name) for approval stamping and turn logging.

    Single source of truth for the REST, WebSocket, and Slack approval handlers. Each
    previously inlined its own copy of this logic and the copies had already drifted --
    Slack's never applied the "anonymous" placeholder filter the REST/WS copies do, so an
    unauthenticated Slack approval could stamp the literal string "anonymous" as approved_by.

    Priority for the identity value: email, then label, then fallback (e.g. a Slack user id).
    The literal string "anonymous" is treated as "no identity" and stripped from both outputs.
    """
    raw_identity = email if (isinstance(email, str) and email) else (label or fallback)
    clean_identity = (
        str(raw_identity)
        if raw_identity is not None and str(raw_identity) != "anonymous"
        else (str(email) if email else None)
    )
    clean_label = str(label) if label is not None and str(label) != "anonymous" else None
    return clean_identity, clean_label

