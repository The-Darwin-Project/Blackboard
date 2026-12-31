# BlackBoard/tests/test_argocd_iam_binding_isolation.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs for Step 2 (T-4, T-5, F-6, D-1): binding_match.py purity, cross-instance collision isolation, 2-pass precedence, primary-only legacy alias, non-ArgoCD 2-segment service protection, and dashboard_ws 4-tuple LKG truthiness.
# 2. [Pattern]: Layer 3 drivers wrap subprocess import probe, InMemory/stub binding resolver, WSClientSession, Aligner + fake Blackboard, and DashboardWSAdapter; imports SUT lazily inside tests so pytest collects cleanly in RED phase.
# 3. [Constraint]: pytestmark enforces zero RuntimeWarnings; never touch production files.
"""ATDD specs for Step 2: Collision-safe IAM & WS tenancy ArgoCD binding resolution (T-4, T-5, F-6, D-1)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from src import auth
from src.iam.models import PrincipalContext, TeamMembershipClaim

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

REPO_ROOT = Path(__file__).resolve().parent.parent


def _principal(email: str, team_slug: str, role: str = "member", *, is_pa: bool = False) -> PrincipalContext:
    return PrincipalContext(
        user_id=email,
        email=email,
        display_name=email.split("@")[0],
        source="dashboard",
        roles=[],
        resolution="db",
        is_platform_admin=is_pa,
        team_memberships=(TeamMembershipClaim(team_slug=team_slug, role=role),),
    )


class _BindingDriver:
    """Layer 3: Drives src.iam.binding_match & binding_resolver without external I/O."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, bindings: dict[tuple[str, str], str]) -> None:
        from src.iam import binding_resolver
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        self._mp = monkeypatch
        self._resolver = binding_resolver
        self._reset = reset_iam_runtime
        self._set_runtime = set_iam_runtime
        self._bindings = dict(bindings)
        self._prev_cache = binding_resolver._CACHE

    def __enter__(self) -> _BindingDriver:
        self._mp.setenv("IAM_ENABLED", "true")
        self._mp.setattr(auth, "DEX_ENABLED", True)
        rows = [
            SimpleNamespace(resource_type=rt, resource_key=rk, team_slug=slug)
            for (rt, rk), slug in self._bindings.items()
        ]
        repo = SimpleNamespace(
            list_bindings=AsyncMock(return_value=rows),
            list_teams=AsyncMock(return_value=[]),
        )
        pool = SimpleNamespace(is_healthy=True)
        self._set_runtime(pool=pool, repo=repo, cache=None, ocp_group_gate=None)
        self._mp.setattr(self._resolver, "_CACHE", None)
        self._mp.setattr(self._resolver, "_FAIL_UNTIL", 0.0)
        self._mp.setattr(self._resolver, "_FAIL_REPO_ID", 0)
        return self

    def __exit__(self, *_: object) -> None:
        self._resolver._CACHE = self._prev_cache
        self._reset()

    async def resolve_owner(self, candidates: list[tuple[str, str]]) -> str | None:
        return await self._resolver.resolve_bound_team(candidates)

    async def resolve_stamp(self, candidates: list[tuple[str, str]]):
        return await self._resolver.resolve_automated_stamp(candidates)


class _WsTenancyDriver:
    """Layer 3: Drives filter_ws_frame_for_client for team-scoped WS sessions."""

    def __init__(self) -> None:
        from src.adapters.ws_tenancy import BoundedEventStampCache, WSClientSession, filter_ws_frame_for_client

        self._cache = BoundedEventStampCache(max_entries=16)
        self._session_cls = WSClientSession
        self._filter = filter_ws_frame_for_client

    def filter_health(
        self,
        team_slug: str,
        applications: list[dict],
        *,
        app_teams: dict[str, str] | None = None,
        service_teams: dict[str, str] | None = None,
        instance_teams: dict[str, str] | None = None,
    ) -> list[dict]:
        session = self._session_cls(
            websocket=None,
            principal=_principal(f"{team_slug}@example.com", team_slug),
            active_scope="team",
            active_team=team_slug,
        )
        frame = {"type": "argocd_health_update", "applications": applications}
        res = self._filter(
            session,
            frame,
            self._cache,
            iam_enabled=True,
            argocd_app_teams=app_teams,
            service_teams=service_teams,
            argocd_instance_teams=instance_teams,
        )
        assert res is not None
        return list(res["applications"])


class _AlignerDSL:
    """Layer 2: Triggers Aligner event creation over a fake Blackboard."""

    def __init__(self) -> None:
        from src.agents.aligner import Aligner

        self.created_events: list[dict] = []
        fake_redis = SimpleNamespace(get=AsyncMock(return_value=None), set=AsyncMock())

        async def _create_event(**kwargs):
            self.created_events.append(kwargs)
            return f"evt-{len(self.created_events)}"

        self.blackboard = SimpleNamespace(
            redis=fake_redis,
            get_active_events=AsyncMock(return_value=[]),
            get_event=AsyncMock(return_value=None),
            get_escalation_flag=AsyncMock(return_value=None),
            get_incident_suppression=AsyncMock(return_value=None),
            create_event=AsyncMock(side_effect=_create_event),
        )
        self.aligner = Aligner(self.blackboard)

    async def trigger(
        self,
        service: str,
        *,
        subject_type: str = "service",
        argocd_app: str = "",
        anomaly_type: str = "degraded",
    ) -> str:
        return await self.aligner._trigger_architect(
            service,
            anomaly_type,
            f"test {service}",
            subject_type=subject_type,
            argocd_app=argocd_app,
        )


# =============================================================================
# D-1: Cold-import purity & module exports
# =============================================================================


class TestD1BindingMatchPurityAndExports:
    """Layer 1: D-1 — src.iam.binding_match is pure domain with zero heavy/observer imports."""

    def test_d1_cold_import_binding_match_loads_zero_forbidden_modules(self):
        code = (
            "import json, sys; "
            "import src.iam.binding_match; "
            "prefixes = ('src.observers', 'asyncpg', 'redis', 'fastapi', 'httpx', 'kubernetes'); "
            "bad = sorted(m for m in sys.modules if any(m == p or m.startswith(p + '.') for p in prefixes)); "
            "print(json.dumps(bad))"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"Import failed: {proc.stderr.strip()}"
        loaded_forbidden = json.loads(proc.stdout.strip())
        assert loaded_forbidden == [], f"Forbidden modules loaded on cold import: {loaded_forbidden}"

    def test_d1_normalize_resource_key_exported_and_reexported(self):
        from src.iam import binding_match, binding_resolver

        assert binding_resolver.normalize_resource_key is binding_match.normalize_resource_key
        assert binding_match.normalize_resource_key("argocd_app", "  OpenShift-GitOps/App-1 ") == (
            "openshift-gitops/app-1"
        )
        assert binding_match.normalize_resource_key(
            "gitlab_repo", "https://gitlab.example.com/org/repo.git/-/merge_requests/42"
        ) == "org/repo"

    @pytest.mark.parametrize(
        ("rtype", "norm_key", "expected"),
        [
            ("argocd_app", "openshift-gitops/payments", "openshift-gitops"),
            ("argocd_app", "cnv-eng-gitops/team-ns/app-1", "cnv-eng-gitops"),
            ("argocd_app", "payments", None),
            ("service", "cnv-eng-gitops/prod/api", "cnv-eng-gitops"),
            ("service", "openshift-gitops/redis", None),
            ("service", "redis", None),
            ("argocd_instance", "cnv-eng-gitops", "cnv-eng-gitops"),
            ("argocd_instance", "", None),
            ("kargo_project", "cnv-eng-gitops/proj", None),
            ("gitlab_repo", "org/repo", None),
        ],
    )
    def test_d1_extract_instance_slug_semantics(self, rtype: str, norm_key: str, expected: str | None):
        from src.iam.binding_match import extract_instance_slug

        assert extract_instance_slug(rtype, norm_key) == expected


# =============================================================================
# T-4: Cross-instance collision isolation
# =============================================================================


class TestT4CrossInstanceCollisionIsolation:
    """Layer 1: T-4 — Non-primary instance never leaks to primary or legacy basename bindings."""

    def test_t4_match_candidates_isolates_non_primary_from_primary_and_legacy_basename(self):
        from src.iam.binding_match import match_candidates_in_bindings

        bindings = {
            ("argocd_app", "openshift-gitops/app-1"): "team-a",
            ("argocd_app", "app-1"): "team-a",
            ("argocd_instance", "cnv-eng-gitops"): "team-b",
        }
        assert match_candidates_in_bindings(bindings, [("argocd_app", "cnv-eng-gitops/app-1")]) == "team-b"
        assert match_candidates_in_bindings(bindings, [("argocd_app", "openshift-gitops/app-1")]) == "team-a"

    def test_t4_match_candidates_unbound_non_primary_does_not_leak_to_legacy_basename(self):
        from src.iam.binding_match import match_candidates_in_bindings

        bindings = {
            ("argocd_app", "openshift-gitops/app-1"): "team-a",
            ("argocd_app", "app-1"): "team-a",
        }
        assert match_candidates_in_bindings(bindings, [("argocd_app", "cnv-eng-gitops/app-1")]) is None

    @pytest.mark.asyncio
    async def test_t4_resolve_bound_team_isolates_cross_instance_collision(self, monkeypatch: pytest.MonkeyPatch):
        bindings = {
            ("argocd_app", "openshift-gitops/app-1"): "team-a",
            ("argocd_app", "app-1"): "team-a",
            ("argocd_instance", "cnv-eng-gitops"): "team-b",
        }
        with _BindingDriver(monkeypatch, bindings) as drv:
            assert await drv.resolve_owner([("argocd_app", "cnv-eng-gitops/app-1")]) == "team-b"
            assert await drv.resolve_owner([("argocd_app", "openshift-gitops/app-1")]) == "team-a"

    def test_t4_ws_tenancy_filters_cross_instance_app_without_rsplit_leakage(self):
        from src.iam.binding_match import match_argocd_health_team

        app_teams = {"openshift-gitops/app-1": "team-a", "app-1": "team-a"}
        instance_teams = {"cnv-eng-gitops": "team-b"}

        assert match_argocd_health_team(
            "cnv-eng-gitops/app-1",
            "",
            app_teams=app_teams,
            service_teams={},
            instance_teams=instance_teams,
        ) == "team-b"

        ws_drv = _WsTenancyDriver()
        apps = [{"argocd_app": "cnv-eng-gitops/app-1"}, {"argocd_app": "openshift-gitops/app-1"}]
        seen_by_a = ws_drv.filter_health("team-a", apps, app_teams=app_teams, service_teams={}, instance_teams=instance_teams)
        seen_by_b = ws_drv.filter_health("team-b", apps, app_teams=app_teams, service_teams={}, instance_teams=instance_teams)
        assert seen_by_a == [{"argocd_app": "openshift-gitops/app-1"}]
        assert seen_by_b == [{"argocd_app": "cnv-eng-gitops/app-1"}]


# =============================================================================
# T-5: 2-pass precedence & primary-only legacy alias
# =============================================================================


class TestT5TwoPassPrecedenceAndPrimaryOnlyAlias:
    """Layer 1: T-5 — Specific resource beats argocd_instance regardless of candidate order; legacy alias is primary-only."""

    def test_t5_specific_beats_explicit_argocd_instance_even_when_instance_listed_first(self):
        from src.iam.binding_match import match_candidates_in_bindings

        bindings = {
            ("argocd_instance", "openshift-gitops"): "team-a",
            ("argocd_app", "openshift-gitops/payments"): "team-b",
            ("service", "openshift-gitops/ns/payments"): "team-b",
        }
        assert match_candidates_in_bindings(
            bindings,
            [("argocd_instance", "openshift-gitops"), ("service", "openshift-gitops/ns/payments")],
        ) == "team-b"
        assert match_candidates_in_bindings(
            bindings,
            [("argocd_instance", "openshift-gitops"), ("argocd_app", "openshift-gitops/payments")],
        ) == "team-b"
        # Unbound app/service under openshift-gitops falls through to Pass 2 instance match
        assert match_candidates_in_bindings(
            bindings, [("argocd_app", "openshift-gitops/other")]
        ) == "team-a"
        assert match_candidates_in_bindings(
            bindings, [("service", "openshift-gitops/ns/other")]
        ) == "team-a"

    def test_t5_primary_only_legacy_alias_for_app_and_service(self):
        from src.iam.binding_match import match_argocd_health_team, match_candidates_in_bindings

        bindings = {
            ("argocd_instance", "openshift-gitops"): "team-a",
            ("argocd_app", "payments"): "team-b",
            ("service", "ns/payments"): "team-b",
        }
        # Primary slug aliases to legacy unprefixed / 2-segment keys and beats instance (Pass 1 > Pass 2)
        assert match_candidates_in_bindings(bindings, [("argocd_app", "openshift-gitops/payments")]) == "team-b"
        assert match_candidates_in_bindings(bindings, [("service", "openshift-gitops/ns/payments")]) == "team-b"
        assert match_candidates_in_bindings(
            bindings,
            [("argocd_instance", "openshift-gitops"), ("service", "openshift-gitops/ns/payments")],
        ) == "team-b"

        # Non-primary slug MUST NOT alias to legacy unprefixed / 2-segment keys
        assert match_candidates_in_bindings(bindings, [("argocd_app", "cnv-eng-gitops/payments")]) is None
        assert match_candidates_in_bindings(bindings, [("service", "cnv-eng-gitops/ns/payments")]) is None
        assert match_argocd_health_team(
            "cnv-eng-gitops/payments",
            "cnv-eng-gitops/ns/payments",
            app_teams={"payments": "team-b"},
            service_teams={"ns/payments": "team-b"},
            instance_teams={"openshift-gitops": "team-a"},
        ) is None
        assert match_argocd_health_team(
            "openshift-gitops/payments",
            "",
            app_teams={"payments": "team-b"},
            service_teams={},
            instance_teams={"openshift-gitops": "team-a"},
        ) == "team-b"
        assert match_argocd_health_team(
            "",
            "openshift-gitops/ns/payments",
            app_teams={},
            service_teams={"ns/payments": "team-b"},
            instance_teams={"openshift-gitops": "team-a"},
        ) == "team-b"

    def test_r5_4_primary_3_segment_app_matches_legacy_binding(self):
        """R5-4: 3-segment primary app matches legacy 2-seg binding, non-primary does not."""
        from src.iam.binding_match import match_argocd_health_team, match_candidates_in_bindings
        
        bindings = {("argocd_app", "team-ns/payments"): "team-b"}
        assert match_candidates_in_bindings(bindings, [("argocd_app", "openshift-gitops/team-ns/payments")]) == "team-b"
        assert match_candidates_in_bindings(bindings, [("argocd_app", "p02/team-ns/payments")]) is None
        
        assert match_argocd_health_team(
            "openshift-gitops/team-ns/payments",
            "",
            app_teams={"team-ns/payments": "team-b"},
            service_teams={},
            instance_teams={}
        ) == "team-b"
        assert match_argocd_health_team(
            "p02/team-ns/payments",
            "",
            app_teams={"team-ns/payments": "team-b"},
            service_teams={},
            instance_teams={}
        ) is None

    def test_m4_primary_3_segment_bare_name_fallback_and_precedence(self):
        """M4: bare argocd_app matches primary 3-seg, team-ns/app wins over bare, non-primary never matches."""
        from src.iam.binding_match import match_argocd_health_team, match_candidates_in_bindings

        bare_only = {("argocd_app", "my-app"): "team-bare"}
        assert match_candidates_in_bindings(bare_only, [("argocd_app", "openshift-gitops/team-ns/my-app")]) == "team-bare"
        assert match_candidates_in_bindings(bare_only, [("argocd_app", "other-inst/team-ns/my-app")]) is None

        both = {
            ("argocd_app", "my-app"): "team-bare",
            ("argocd_app", "team-ns/my-app"): "team-ns",
        }
        assert match_candidates_in_bindings(both, [("argocd_app", "openshift-gitops/team-ns/my-app")]) == "team-ns"
        assert match_candidates_in_bindings(both, [("argocd_app", "other-inst/team-ns/my-app")]) is None

        assert match_argocd_health_team(
            "openshift-gitops/team-ns/my-app",
            "",
            app_teams={"my-app": "team-bare"},
            service_teams={},
            instance_teams={},
        ) == "team-bare"
        assert match_argocd_health_team(
            "openshift-gitops/team-ns/my-app",
            "",
            app_teams={"my-app": "team-bare", "team-ns/my-app": "team-ns"},
            service_teams={},
            instance_teams={},
        ) == "team-ns"
        assert match_argocd_health_team(
            "other-inst/team-ns/my-app",
            "",
            app_teams={"my-app": "team-bare", "team-ns/my-app": "team-ns"},
            service_teams={},
            instance_teams={},
        ) is None


# =============================================================================
# F-6: Non-ArgoCD 2-segment service protection & WS instance-only maps
# =============================================================================


class TestF6NonArgoCDServiceProtectionAndWsInstanceOnly:
    """Layer 1: F-6 — Generic 2-segment services never inherit argocd_instance; sync/ArgoCD subjects do."""

    @pytest.mark.asyncio
    async def test_f6_aligner_does_not_emit_argocd_app_for_non_argocd_2seg_service(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        bindings = {("argocd_instance", "openshift-gitops"): "team-a"}
        with _BindingDriver(monkeypatch, bindings):
            dsl = _AlignerDSL()
            # Generic 2-segment non-ArgoCD health event -> must NOT inherit openshift-gitops
            assert await dsl.trigger("openshift-gitops/redis", subject_type="service", argocd_app="") == "created"
            ev_generic = dsl.created_events[-1]
            assert ev_generic["workspace_scope"] == "global"
            assert ev_generic["team_id"] is None

            # Sync event (subject_type="system" -> scope="sync") -> DOES emit ("argocd_app", service) -> inherits team-a
            assert await dsl.trigger("openshift-gitops/payments", subject_type="system", argocd_app="") == "created"
            ev_sync = dsl.created_events[-1]
            assert ev_sync["workspace_scope"] == "team"
            assert ev_sync["team_id"] == "team-a"

            # Explicit argocd_app -> DOES emit ("argocd_app", argocd_app) -> inherits team-a
            assert await dsl.trigger(
                "openshift-gitops/ns/svc",
                subject_type="service",
                argocd_app="openshift-gitops/payments",
            ) == "created"
            ev_app = dsl.created_events[-1]
            assert ev_app["workspace_scope"] == "team"
            assert ev_app["team_id"] == "team-a"

    def test_f6_queue_aligner_candidates_gates_argocd_app_to_sync_or_explicit(self):
        from src.routes.queue import _aligner_candidates

        assert _aligner_candidates(
            {"target": "openshift-gitops/redis", "key": "openshift-gitops/redis|health"}
        ) == [("service", "openshift-gitops/redis")]

        sync_by_key = _aligner_candidates(
            {"target": "openshift-gitops/payments", "key": "openshift-gitops/payments|sync"}
        )
        assert ("argocd_app", "openshift-gitops/payments") in sync_by_key
        assert ("service", "openshift-gitops/payments") in sync_by_key

        sync_by_subject = _aligner_candidates(
            {"target": "openshift-gitops/payments", "subject_type": "system"}
        )
        assert ("argocd_app", "openshift-gitops/payments") in sync_by_subject

        explicit_app = _aligner_candidates(
            {"target": "openshift-gitops/ns/svc", "argocd_app": "openshift-gitops/payments"}
        )
        assert ("argocd_app", "openshift-gitops/payments") in explicit_app
        assert ("service", "openshift-gitops/ns/svc") in explicit_app

    def test_f6_dashboard_ws_split_bindings_4tuple_and_instance_only_lkg(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        from src.adapters.dashboard_ws import DashboardWSAdapter, _split_bindings
        from src.iam import binding_resolver

        app_m, kargo_m, svc_m, inst_m = _split_bindings(
            {
                ("argocd_app", "openshift-gitops/payments"): "team-a",
                ("kargo_project", "proj-a"): "team-a",
                ("service", "ns/svc"): "team-a",
                ("argocd_instance", "cnv-eng-gitops"): "team-b",
            }
        )
        assert app_m == {"openshift-gitops/payments": "team-a"}
        assert kargo_m == {"proj-a": "team-a"}
        assert svc_m == {"ns/svc": "team-a"}
        assert inst_m == {"cnv-eng-gitops": "team-b"}

        adapter = DashboardWSAdapter(brain=MagicMock(), blackboard=MagicMock(), auth_enabled=True)
        monkeypatch.setattr(binding_resolver, "_CACHE", None)
        monkeypatch.setattr(binding_resolver, "get_cached_bindings", lambda: {})
        adapter._argocd_instance_teams = {"cnv-eng-gitops": "team-b"}

        am, km, sm, im = adapter._current_binding_maps()
        assert am == {} and km == {} and sm == {} and im == {"cnv-eng-gitops": "team-b"}

    @pytest.mark.asyncio
    async def test_f6_dashboard_ws_broadcast_forwards_instance_only_bindings(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        from src.adapters.dashboard_ws import DashboardWSAdapter
        from src.adapters.ws_tenancy import WSClientSession
        from src.iam import binding_resolver

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)

        adapter = DashboardWSAdapter(brain=MagicMock(), blackboard=MagicMock(), auth_enabled=True)
        monkeypatch.setattr(binding_resolver, "_CACHE", None)
        monkeypatch.setattr(binding_resolver, "get_cached_bindings", lambda: {})
        adapter._argocd_instance_teams = {"cnv-eng-gitops": "team-b"}

        sent_payloads: list[dict] = []
        ws = MagicMock()
        ws.send_text = AsyncMock(side_effect=lambda s: sent_payloads.append(json.loads(s)))
        adapter._clients.add(ws)
        adapter._sessions[ws] = WSClientSession(
            websocket=ws,
            principal=_principal("b@example.com", "team-b"),
            active_scope="team",
            active_team="team-b",
        )

        await adapter(
            {
                "type": "argocd_health_update",
                "applications": [
                    {"argocd_app": "cnv-eng-gitops/app-1"},
                    {"argocd_app": "other-gitops/app-2"},
                ],
            }
        )
        assert sent_payloads == [
            {
                "type": "argocd_health_update",
                "applications": [{"argocd_app": "cnv-eng-gitops/app-1"}],
            }
        ]
