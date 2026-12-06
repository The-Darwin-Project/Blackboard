# BlackBoard/src/channels/onboarding_blocks.py
# @ai-rules:
# 1. [Constraint]: <= 92L; pure Slack Block Kit modal & CTA builders for user onboarding.
# 2. [Pattern]: Non-admin omits 'global' scope; 0-team list omits blk_teams; <= 100 options, <= 75-char labels.
"""Pure Block Kit builders and view-state parser for Slack user onboarding."""
from __future__ import annotations

from typing import Any, Sequence
from ..iam.onboarding_models import OnboardingInput


def _pt(text: str, max_len: int = 75) -> dict[str, Any]:
    s = (text or "").replace("\n", " ").strip()
    return {"type": "plain_text", "text": s[: max_len - 3] + "..." if len(s) > max_len else s}


def _opt(label: str, value: str) -> dict[str, Any]:
    return {"text": _pt(label, 75), "value": value}


def _inp(block_id: str, label: str, element: dict[str, Any], *, optional: bool = False) -> dict[str, Any]:
    blk: dict[str, Any] = {"type": "input", "block_id": block_id, "label": _pt(label, 75), "element": element}
    if optional:
        blk["optional"] = True
    return blk


def build_onboarding_modal(
    *, teams: Sequence[Any] = (), private_metadata: str = "", display_name: str = "",
    github_username: str = "", gitlab_username: str = "",
    is_platform_admin: bool = False, default_view: str = "workspace", default_scope: str = "private",
) -> dict[str, Any]:
    """Build the Block Kit darwin_onboarding_modal payload."""
    txt_el = lambda aid, val, cap: {"type": "plain_text_input", "action_id": aid, "max_length": cap, **({"initial_value": val[:cap]} if val else {})}
    view_opts = [_opt("Workspace", "workspace"), _opt("Ops Console", "ops")]
    init_view = view_opts[1] if default_view == "ops" else view_opts[0]
    scope_opts = [_opt("Private", "private"), _opt("Team", "team")] + ([_opt("Global", "global")] if is_platform_admin else [])
    init_scope = next((o for o in scope_opts if o["value"] == default_scope), scope_opts[0])
    blocks: list[dict[str, Any]] = [
        _inp("blk_display_name", "Display name", txt_el("inp_display_name", display_name, 120)),
        _inp("blk_github", "GitHub username", txt_el("inp_github", github_username, 64), optional=True),
        _inp("blk_gitlab", "GitLab username", txt_el("inp_gitlab", gitlab_username, 64), optional=True),
    ]
    if teams:
        t_opts = [_opt(f"{getattr(t, 'name', t.slug)} ({t.slug})", t.slug) for t in list(teams)[:100]]
        blocks.append(_inp("blk_teams", "Request team access", {"type": "multi_static_select", "action_id": "inp_teams", "options": t_opts}, optional=True))
    blocks.extend([
        _inp("blk_view", "Default landing view", {"type": "static_select", "action_id": "inp_view", "options": view_opts, "initial_option": init_view}),
        _inp("blk_scope", "Default scope (when workspace scoping is active)", {"type": "static_select", "action_id": "inp_scope", "options": scope_opts, "initial_option": init_scope}),
        _inp("blk_assist", "Assistance", {"type": "checkboxes", "action_id": "inp_assist", "options": [_opt("Request platform admin assistance", "yes")]}, optional=True),
        _inp("blk_assist_msg", "Assistance note", {"type": "plain_text_input", "action_id": "inp_assist_msg", "multiline": True, "max_length": 1000}, optional=True),
        _inp("blk_gov_ack", "AI Governance", {"type": "checkboxes", "action_id": "inp_gov_ack", "options": [_opt("I acknowledge AI responses require human review", "ack")]}),
    ])
    return {
        "type": "modal", "callback_id": "darwin_onboarding_modal", "private_metadata": (private_metadata or "")[:3000],
        "title": _pt("Darwin Onboarding", 24), "submit": _pt("Complete Setup", 24), "close": _pt("Cancel", 24), "blocks": blocks,
    }


def parse_onboarding_view_state(view: dict[str, Any]) -> OnboardingInput:
    """Parse Slack darwin_onboarding_modal view state into pure OnboardingInput."""
    vals = (view.get("state") or {}).get("values") or {}
    g = lambda bid, aid: (vals.get(bid) or {}).get(aid) or {}
    view_val = (g("blk_view", "inp_view").get("selected_option") or {}).get("value") or "workspace"
    scope_val = (g("blk_scope", "inp_scope").get("selected_option") or {}).get("value") or "private"
    return OnboardingInput(
        display_name=str(g("blk_display_name", "inp_display_name").get("value") or ""),
        github_username=g("blk_github", "inp_github").get("value"),
        gitlab_username=g("blk_gitlab", "inp_gitlab").get("value"),
        default_view="ops" if view_val == "ops" else "workspace",
        default_scope=scope_val if scope_val in ("private", "team", "global") else "private",
        join_team_slugs=tuple(str(o.get("value") or "")[:64] for o in (g("blk_teams", "inp_teams").get("selected_options") or []) if o.get("value")),
        request_assistance=bool(g("blk_assist", "inp_assist").get("selected_options")),
        assistance_message=str(g("blk_assist_msg", "inp_assist_msg").get("value") or "").strip(),
        ai_governance_ack=any(o.get("value") == "ack" for o in (g("blk_gov_ack", "inp_gov_ack").get("selected_options") or [])),
        surface="slack",
    )


def build_onboarding_cta_blocks(*, nonce: str = "", text: str = "Complete one-time Darwin onboarding to continue.") -> list[dict[str, Any]]:
    """Build an ephemeral/DM onboarding call-to-action with darwin_open_onboarding button."""
    return [
        {"type": "section", "text": {"type": "mrkdwn", "text": f":wave: {text}"}},
        {"type": "actions", "elements": [{"type": "button", "text": _pt("Complete Onboarding"), "style": "primary", "action_id": "darwin_open_onboarding", "value": nonce}]},
    ]
