# tests/test_vmer_2507_r4_hygiene.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs for VMER-2507 s02-r4-hygiene / T04 (TEAM_SLUG_RE.fullmatch, unused _log, sameNamespaceTrustedProxy removal).
# 2. [Pattern]: Layer 2/3 helpers wrap target modules with a TEAM_SLUG_RE spy and Helm CLI template renderer.
# 3. [Constraint]: Never touch production files; pytestmark enforces zero RuntimeWarnings.
"""ATDD specs for VMER-2507 s02-r4-hygiene and T04."""
from __future__ import annotations

import ast
import json
import shutil
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.iam.authz_tenancy import TEAM_SLUG_RE
from src.iam.models import PrincipalContext

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

REPO_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Layer 2 / Layer 3: DSL & Protocol Drivers
# ---------------------------------------------------------------------------


class _SlugRegexSpy:
    """Protocol spy wrapping TEAM_SLUG_RE to distinguish .match from .fullmatch."""

    def __init__(self, wrapped) -> None:
        self._wrapped = wrapped
        self.calls: list[str] = []

    def match(self, value: str):
        self.calls.append("match")
        return self._wrapped.match(value)

    def fullmatch(self, value: str):
        self.calls.append("fullmatch")
        return self._wrapped.fullmatch(value)


async def _validate_slug_at_site(site: str, raw_slug: str, monkeypatch) -> tuple[bool, list[str]]:
    """DSL op (validateSlug): invoke target site with raw_slug and capture TEAM_SLUG_RE usage."""
    if site == "team_slug_re":
        return TEAM_SLUG_RE.fullmatch(raw_slug) is None, ["fullmatch"]

    if site == "tenant_tail":
        from src.agents import tenant_tail

        spy = _SlugRegexSpy(TEAM_SLUG_RE)
        monkeypatch.setattr(tenant_tail, "TEAM_SLUG_RE", spy)
        overlay = tenant_tail.format_tenant_overlay(workspace_scope="team", team_id=raw_slug)
        rejected = "team=none" in overlay and "scope=global" in overlay
        return rejected, spy.calls

    if site == "dashboard_ws":
        from src.adapters import dashboard_ws

        spy = _SlugRegexSpy(TEAM_SLUG_RE)
        monkeypatch.setattr(dashboard_ws, "TEAM_SLUG_RE", spy)
        monkeypatch.setattr(dashboard_ws, "is_iam_enabled", lambda: True)
        monkeypatch.setattr(dashboard_ws, "is_onboarding_enforced", lambda: False)
        adapter = dashboard_ws.DashboardWSAdapter(brain=MagicMock(), blackboard=MagicMock(), auth_enabled=True)
        principal = PrincipalContext(
            user_id="pa",
            email="pa@example.com",
            is_platform_admin=True,
            resolution="db",
        )
        monkeypatch.setattr(adapter, "_require_live_ws_email", AsyncMock(return_value=principal))
        ws = AsyncMock()
        await adapter._handle_set_scope(
            ws,
            {"type": "set_scope", "scope": "team", "team_id": raw_slug},
            user=principal,
        )
        sent = [c.args[0] for c in ws.send_json.await_args_list if c.args]
        rejected = any(msg.get("type") == "error" and msg.get("kind") == "auth_rejected" for msg in sent)
        return rejected, spy.calls

    if site == "bootstrap_json":
        from src.iam import bootstrap

        spy = _SlugRegexSpy(TEAM_SLUG_RE)
        monkeypatch.setattr(bootstrap, "TEAM_SLUG_RE", spy)
        teams = bootstrap.parse_bootstrap_teams(json.dumps([{"slug": raw_slug, "name": "Team A"}]))
        return teams == [], spy.calls

    if site == "bootstrap_csv":
        from src.iam import bootstrap

        spy = _SlugRegexSpy(TEAM_SLUG_RE)
        monkeypatch.setattr(bootstrap, "TEAM_SLUG_RE", spy)
        teams = bootstrap.parse_bootstrap_teams(f"{raw_slug}:Team A")
        return teams == [], spy.calls

    raise ValueError(f"Unknown site: {site}")


def _helm_template_networkpolicy(*sets: str) -> subprocess.CompletedProcess[str]:
    cmd = ["helm", "template", "darwin", "./helm", "-s", "templates/networkpolicy-brain.yaml"]
    for item in sets:
        cmd.extend(["--set", item])
    return subprocess.run(cmd, capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=30)


def _count_slug_re_calls(rel_path: str) -> tuple[int, int]:
    tree = ast.parse((REPO_ROOT / rel_path).read_text(encoding="utf-8"))
    match_calls = 0
    fullmatch_calls = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name) and node.func.value.id == "TEAM_SLUG_RE":
                if node.func.attr == "match":
                    match_calls += 1
                elif node.func.attr == "fullmatch":
                    fullmatch_calls += 1
    return match_calls, fullmatch_calls


# ---------------------------------------------------------------------------
# Layer 1: Executable Specifications (T04 + s02-r4-hygiene)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("site", "raw_slug"),
    [
        ("team_slug_re", "team-a\n"),
        ("tenant_tail", "team-a\n"),
        # Advisory 1: dashboard_ws.py:943 and bootstrap.py:36,49 call .strip() before
        # TEAM_SLUG_RE, so test "team-a\nb" alongside TEAM_SLUG_RE.fullmatch("team-a\n").
        ("dashboard_ws", "team-a\nb"),
        ("bootstrap_json", "team-a\nb"),
        ("bootstrap_csv", "team-a\nb"),
    ],
)
async def test_t04_given_newline_team_slug_when_validated_then_rejected_with_fullmatch(
    site: str,
    raw_slug: str,
    monkeypatch,
) -> None:
    rejected, calls = await _validate_slug_at_site(site, raw_slug, monkeypatch)
    assert rejected is True, f"{site} must reject {raw_slug!r}"
    assert "fullmatch" in calls, f"{site} must validate slug with TEAM_SLUG_RE.fullmatch, got {calls}"
    assert "match" not in calls, f"{site} must not use TEAM_SLUG_RE.match, got {calls}"


@pytest.mark.parametrize(
    ("rel_path", "expected_fullmatch_count"),
    [
        ("src/adapters/dashboard_ws.py", 1),
        ("src/agents/tenant_tail.py", 1),
        ("src/iam/bootstrap.py", 2),
    ],
)
def test_t04_given_slug_validation_sites_when_ast_checked_then_only_fullmatch_used(
    rel_path: str,
    expected_fullmatch_count: int,
) -> None:
    match_calls, fullmatch_calls = _count_slug_re_calls(rel_path)
    assert match_calls == 0, f"{rel_path} still contains {match_calls} TEAM_SLUG_RE.match call(s)"
    assert fullmatch_calls >= expected_fullmatch_count, (
        f"{rel_path} expected >= {expected_fullmatch_count} TEAM_SLUG_RE.fullmatch call(s), got {fullmatch_calls}"
    )


def test_s02_given_tenant_http_helpers_when_inspected_then_unused_log_is_removed() -> None:
    src_path = REPO_ROOT / "src/routes/tenant_http_helpers.py"
    tree = ast.parse(src_path.read_text(encoding="utf-8"))
    log_names = [
        node.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and node.id == "_log"
    ]
    assert log_names == [], "Unused _log must be removed from src/routes/tenant_http_helpers.py"

    from src.routes import tenant_http_helpers

    assert not hasattr(tenant_http_helpers, "_log")


def test_s02_given_helm_values_when_inspected_then_same_namespace_trusted_proxy_defaults_false() -> None:
    import yaml

    values = yaml.safe_load((REPO_ROOT / "helm/values.yaml").read_text(encoding="utf-8"))
    np_brain = (values.get("networkPolicy") or {}).get("brain") or {}
    assert np_brain.get("sameNamespaceTrustedProxy") is False, (
        "networkPolicy.brain.sameNamespaceTrustedProxy must default to false (opt-in only)"
    )


def test_s02_given_trusted_proxy_secret_without_allowed_namespaces_when_rendered_then_fail_message_clean() -> None:
    tpl_text = (REPO_ROOT / "helm/templates/networkpolicy-brain.yaml").read_text(encoding="utf-8")
    assert "sameNamespaceTrustedProxy" in tpl_text
    assert "allowedNamespaces" in tpl_text
    assert "enabled=false" in tpl_text

    if shutil.which("helm") is None:
        pytest.skip("helm binary not installed")

    r_fail = _helm_template_networkpolicy("trustedProxy.existingSecret=bff-secret")
    assert r_fail.returncode != 0
    assert "allowedNamespaces" in r_fail.stderr
    assert "enabled=false" in r_fail.stderr

    r_allowed = _helm_template_networkpolicy(
        "trustedProxy.existingSecret=bff-secret",
        "networkPolicy.brain.allowedNamespaces={darwin-bff}",
    )
    assert r_allowed.returncode == 0, r_allowed.stderr
    assert "kind: NetworkPolicy" in r_allowed.stdout

    r_same_ns = _helm_template_networkpolicy(
        "trustedProxy.existingSecret=bff-secret",
        "networkPolicy.brain.sameNamespaceTrustedProxy=true",
    )
    assert r_same_ns.returncode == 0, r_same_ns.stderr
    assert "kind: NetworkPolicy" in r_same_ns.stdout

    r_disabled = _helm_template_networkpolicy(
        "trustedProxy.existingSecret=bff-secret",
        "networkPolicy.brain.enabled=false",
    )
    assert r_disabled.returncode == 0, r_disabled.stderr
