# BlackBoard/tests/test_iam_routes_and_p0_gates.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs for IAM REST routes, 6-column Matrix, OIDC single-flight prewarm, BFF parity, and P0 security gates (T-5, T-6b, T-7, T-9, T-10, T-10b, T-11, T-12, T-13, T-14, T-14b, T-15).
# 2. [Constraint]: pytestmark enforces zero RuntimeWarnings; never touch production files; reset IAM runtime & dependency_overrides in finally.
"""ATDD specs for /api/iam/*, /auth/me, OIDC prewarm, 6-column Matrix, and P0 security gates."""
from __future__ import annotations

import asyncio
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
from fastapi import params as fastapi_params
from httpx import ASGITransport, AsyncClient

from src import auth
from src.models import EventDocument, EventEvidence, EventInput, EventStatus

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")


def _make_event(
    event_id: str = "evt-iam-1",
    *,
    created_by_email: str | None = None,
    team_id: str | None = None,
    status: EventStatus = EventStatus.ACTIVE,
) -> EventDocument:
    return EventDocument(
        id=event_id,
        event_id=event_id,
        source="chat",
        service="blackboard",
        status=status,
        team_id=team_id,
        created_by_email=created_by_email,
        event=EventInput(
            reason="Test event",
            evidence=EventEvidence(
                display_text="Test",
                source_type="chat",
                domain="disorder",
                severity="info",
            ),
        ),
    )


class IamHttpDriver:
    """Layer 3: AsyncClient protocol driver against src.main.app with IAM runtime."""

    def __init__(self, *, healthy_pool: bool = True) -> None:
        from src.iam.cache import RedisAuthzCache
        from src.iam.memory_repo import InMemoryIAMRepository
        from src.iam.reconciler import JITIdentityReconciler
        from src.iam.runtime import reset_iam_runtime, set_iam_runtime

        self._reset = reset_iam_runtime
        self._set_runtime = set_iam_runtime
        self.repo = InMemoryIAMRepository()
        self.redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        self.pool = SimpleNamespace(
            is_healthy=healthy_pool,
            health_snapshot=lambda: {"healthy": self.pool.is_healthy},
        )
        self.gate = MagicMock()
        self.gate.set_extra_lookup_groups = MagicMock()
        self.gate.request_refresh = MagicMock()
        self.gate.get_user_group_snapshot = MagicMock(
            return_value=(frozenset(), frozenset(), True)
        )
        self.reconciler = JITIdentityReconciler(self.repo, group_provider=self.gate)
        self.cache = RedisAuthzCache(
            self.redis, self.reconciler, pool=self.pool, ttl_s=60, micro_ttl_s=5.0
        )

    async def __aenter__(self):
        self._set_runtime(
            pool=self.pool,
            repo=self.repo,
            cache=self.cache,
            ocp_group_gate=self.gate,
        )
        return self

    async def __aexit__(self, exc_type, exc, tb):
        self._reset()
        await self.redis.aclose()

    def client(self) -> AsyncClient:
        from src.main import app
        return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _seed_admin_and_member(repo):
    await repo.upsert_jit_user(
        email="admin@redhat.com", display_name="Admin", full_name="Admin",
        is_platform_admin=True, is_platform_admin_source="bootstrap",
    )
    await repo.upsert_jit_user(
        email="member@redhat.com", display_name="Member", full_name="Member",
        is_platform_admin=False,
    )
    await repo.upsert_jit_user(
        email="teamadmin@redhat.com", display_name="TeamAdmin", full_name="TeamAdmin",
        is_platform_admin=False,
    )
    await repo.create_team(
        slug="ci-release", name="CI Release", description="",
        idp_groups=["ci-release-team"], actor_email="admin@redhat.com",
    )
    await repo.create_team(
        slug="cnv-qe", name="CNV QE", description="",
        idp_groups=["cnv-qe-team"], actor_email="admin@redhat.com",
    )
    await repo.upsert_membership(
        team_slug="ci-release", user_email="teamadmin@redhat.com",
        role="team_admin", source="manual", actor_email="admin@redhat.com",
    )
    await repo.upsert_membership(
        team_slug="ci-release", user_email="member@redhat.com",
        role="member", source="manual", actor_email="admin@redhat.com",
    )


def _jwt_auth(monkeypatch, email: str, groups: list[str] | None = None, *, email_verified: bool | None = None):
    claims = {"sub": email, "email": email, "name": email.split("@")[0], "groups": groups or []}
    if email_verified is not None:
        claims["email_verified"] = email_verified
    monkeypatch.setattr(auth, "DEX_ENABLED", True)
    monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
    monkeypatch.setattr(auth, "_validate_jwt", lambda _tok: dict(claims))
    return {"Authorization": "Bearer test-jwt"}


# =============================================================================
# T-5, T-6b, T-15: /api/iam/* CRUD, 409 idp_managed, Dynamic Group Refresh & Guardrails
# =============================================================================


class TestIamRestRoutesAndGuardrails:
    """Layer 1: T-5, T-6b, T-15 over /api/iam/*."""

    @pytest.mark.asyncio
    async def test_t5_http_binding_collision_and_assistance_spam_cap_return_409(self, monkeypatch):
        monkeypatch.setenv("IAM_ENABLED", "true")
        async with IamHttpDriver() as drv:
            await _seed_admin_and_member(drv.repo)
            async with drv.client() as client:
                hdr_admin = _jwt_auth(monkeypatch, "admin@redhat.com")
                r1 = await client.post(
                    "/api/iam/bindings",
                    json={"team_slug": "ci-release", "resource_type": "gitlab_repo", "resource_key": "openshift-virtualization/release-app"},
                    headers=hdr_admin,
                )
                assert r1.status_code in (200, 201), r1.text

                r2 = await client.post(
                    "/api/iam/bindings",
                    json={"team_slug": "cnv-qe", "resource_type": "gitlab_repo", "resource_key": "openshift-virtualization/release-app"},
                    headers=hdr_admin,
                )
                assert r2.status_code == 409

                hdr_member = _jwt_auth(monkeypatch, "member@redhat.com")
                a1 = await client.post("/api/iam/assistance-request", json={"message": "Need help"}, headers=hdr_member)
                assert a1.status_code in (200, 201), a1.text
                a2 = await client.post("/api/iam/assistance-request", json={"message": "Spam"}, headers=hdr_member)
                assert a2.status_code == 409

    @pytest.mark.asyncio
    async def test_t6b_team_idp_groups_trigger_lookup_before_refresh_and_idp_member_rules(self, monkeypatch):
        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS_RAW", frozenset({"Obs-Admins"}), raising=False)
        monkeypatch.setattr(auth, "APPROVER_GROUPS_RAW", frozenset({"Approvers"}), raising=False)

        call_order: list[str] = []
        async with IamHttpDriver() as drv:
            await _seed_admin_and_member(drv.repo)
            drv.gate.set_extra_lookup_groups.side_effect = lambda g: call_order.append("set")
            drv.gate.request_refresh.side_effect = lambda: call_order.append("refresh")

            await drv.repo.upsert_jit_user(email="idpuser@redhat.com", display_name="Idp", full_name="Idp")
            await drv.repo.reconcile_idp_memberships("idpuser@redhat.com", ["ci-release"], [])

            async with drv.client() as client:
                hdr_admin = _jwt_auth(monkeypatch, "admin@redhat.com")
                rt = await client.post(
                    "/api/iam/teams",
                    json={"slug": "new-team", "name": "New Team", "description": "", "idp_groups": ["New-IdP-Group"]},
                    headers=hdr_admin,
                )
                assert rt.status_code in (200, 201), rt.text
                assert call_order[:2] == ["set", "refresh"]
                passed_groups = set(drv.gate.set_extra_lookup_groups.call_args.args[0])
                assert {"Obs-Admins", "Approvers", "New-IdP-Group"}.issubset(passed_groups)

                # IdP row: promotion to maintainer keeps source='idp'; viewer or DELETE -> 409 idp_managed
                r_promo = await client.put(
                    "/api/iam/teams/ci-release/members/idpuser@redhat.com",
                    json={"role": "maintainer"},
                    headers=hdr_admin,
                )
                assert r_promo.status_code == 200, r_promo.text
                assert r_promo.json().get("source") == "idp"

                r_viewer = await client.put(
                    "/api/iam/teams/ci-release/members/idpuser@redhat.com",
                    json={"role": "viewer"},
                    headers=hdr_admin,
                )
                assert r_viewer.status_code == 409
                assert "idp_managed" in r_viewer.text

                r_del = await client.delete(
                    "/api/iam/teams/ci-release/members/idpuser@redhat.com",
                    headers=hdr_admin,
                )
                assert r_del.status_code == 409
                assert "idp_managed" in r_del.text

    @pytest.mark.asyncio
    async def test_t15_admin_guardrails_last_admin_self_demote_ceiling_and_bindings_rbac(self, monkeypatch):
        monkeypatch.setenv("IAM_ENABLED", "true")
        async with IamHttpDriver() as drv:
            await _seed_admin_and_member(drv.repo)
            async with drv.client() as client:
                hdr_admin = _jwt_auth(monkeypatch, "admin@redhat.com")
                # Self-demote & last-admin rejected (400 or 409)
                r_self = await client.patch(
                    "/api/iam/users/admin@redhat.com/platform-admin",
                    json={"is_platform_admin": False},
                    headers=hdr_admin,
                )
                assert r_self.status_code in (400, 409)

                # Team admin ceiling & non-platform-admin bindings / bust-cache denied (403)
                hdr_ta = _jwt_auth(monkeypatch, "teamadmin@redhat.com")
                r_ceil = await client.put(
                    "/api/iam/teams/ci-release/members/member@redhat.com",
                    json={"role": "team_admin"},
                    headers=hdr_ta,
                )
                assert r_ceil.status_code == 403

                r_bind = await client.post(
                    "/api/iam/bindings",
                    json={"team_slug": "ci-release", "resource_type": "service", "resource_key": "svc-x"},
                    headers=hdr_ta,
                )
                assert r_bind.status_code == 403

                r_bust = await client.post(
                    "/api/iam/users/member@redhat.com/bust-cache",
                    headers=hdr_ta,
                )
                assert r_bust.status_code == 403


# =============================================================================
# T-7, T-9, T-11: 6-Column Decision Matrix, Dex email_verified, Dynamic /config
# =============================================================================


class TestDecisionMatrixDexAndConfig:
    """Layer 1: T-7, T-9, T-11 across /api/iam/*, /auth/me, /config, and WS."""

    @pytest.mark.asyncio
    async def test_t7_dex_email_verified_flag_bff_case_and_slack_channel_gate(self, monkeypatch):
        # 1. Default OIDC_REQUIRE_EMAIL_VERIFIED=false accepts Dex JWT omitting email_verified
        assert auth.OIDC_REQUIRE_EMAIL_VERIFIED is False
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        monkeypatch.setattr(
            auth, "_validate_jwt",
            lambda _t: {"sub": "u1", "email": "Dev@RedHat.com", "groups": ["ci-release"]},
        )
        req = MagicMock()
        req.headers = {"authorization": "Bearer tok"}
        u_default = auth.get_user_from_request(req)
        assert u_default.email == "Dev@RedHat.com"

        # 2. Strict OIDC_REQUIRE_EMAIL_VERIFIED=true rejects omitted / false email_verified
        monkeypatch.setattr(auth, "OIDC_REQUIRE_EMAIL_VERIFIED", True)
        u_strict = auth.get_user_from_request(req)
        assert u_strict.email is None

        # 3. Raw BFF email case preserved
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_SECRET", "s3cr3t")
        bff_req = MagicMock()
        bff_req.headers = {"x-forwarded-email": "Dev@RedHat.com", "x-bff-token": "s3cr3t"}
        u_bff = auth.get_user_from_request(bff_req)
        assert u_bff.email == "Dev@RedHat.com"

        # 4. SLACK_ACCESS_ENABLED=false -> SlackChannel._access_gate stays None
        from src.channels.slack import SlackChannel
        sc = SlackChannel(bot_token="", app_token="", access_gate=None)
        assert sc._access_gate is None

    @pytest.mark.asyncio
    async def test_t9_matrix_auth_off_crud_503_rollback_and_degraded_health(self, monkeypatch):
        from src.main import app
        from src.iam.runtime import reset_iam_runtime

        # Auth-Off x IAM_ENABLED=true -> /me iam_enabled=False, inbox/count=0, CRUD=503 iam_disabled
        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)

        async with IamHttpDriver() as drv:
            async with drv.client() as client:
                me = await client.get("/api/iam/me")
                assert me.status_code == 200
                body = me.json()
                assert body["iam_enabled"] is False
                assert body["is_platform_admin"] is True
                assert body["resolution"] == "stateless"

                me_alias = await client.get("/auth/me")
                assert me_alias.status_code == 200

                cnt = await client.get("/api/iam/inbox/count")
                assert cnt.status_code == 200 and cnt.json() == {"count": 0}

                hlth = await client.get("/api/iam/health")
                assert hlth.status_code == 200

                for method, path, payload in (
                    ("POST", "/api/iam/teams", {"slug": "t1", "name": "T1", "description": "", "idp_groups": []}),
                    ("POST", "/api/iam/bindings", {"team_slug": "t1", "resource_type": "service", "resource_key": "s1"}),
                    ("POST", "/api/iam/join-requests", {"team_slug": "t1", "requested_role": "member", "message": "hi"}),
                    ("POST", "/api/iam/assistance-request", {"message": "help"}),
                ):
                    r = await client.request(method, path, json=payload)
                    assert r.status_code == 503, f"{method} {path} expected 503 iam_disabled, got {r.status_code}"
                    assert r.json().get("detail") == "iam_disabled"

        # PG Outage with IAM_ENABLED=true & Auth-On -> /me degraded, /health 200 for OBS_ADMIN_GROUPS, CRUD=503 iam_unavailable
        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
        async with IamHttpDriver(healthy_pool=False) as drv_down:
            async with drv_down.client() as client:
                hdr_break_glass = _jwt_auth(monkeypatch, "breakglass@redhat.com", groups=["obs-admins"])
                me_bg = await client.get("/api/iam/me", headers=hdr_break_glass)
                assert me_bg.status_code == 200
                assert me_bg.json()["resolution"] == "degraded"
                assert me_bg.json()["iam_degraded"] is True
                assert me_bg.json()["break_glass_eligible"] is True

                hlth_bg = await client.get("/api/iam/health", headers=hdr_break_glass)
                assert hlth_bg.status_code == 200

                crud_down = await client.post(
                    "/api/iam/teams",
                    json={"slug": "x", "name": "X", "description": "", "idp_groups": []},
                    headers=hdr_break_glass,
                )
                assert crud_down.status_code == 503
                assert "iam_unavailable" in crud_down.text

                hdr_non_admin = _jwt_auth(monkeypatch, "user@redhat.com", groups=[])
                hlth_denied = await client.get("/api/iam/health", headers=hdr_non_admin)
                assert hlth_denied.status_code == 403

        reset_iam_runtime()

    @pytest.mark.asyncio
    async def test_t11_dynamic_get_config_and_require_authenticated_if_enabled(self, monkeypatch):
        from src.main import app

        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", True)
        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "false")

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            cfg = await client.get("/config")
            assert cfg.status_code == 200
            data = cfg.json()
            assert data["auth"]["enabled"] is False
            assert data["trustedProxyEnabled"] is True
            assert data["iam"]["enabled"] is True  # is_iam_enabled() and is_auth_enabled()

            monkeypatch.setattr(auth, "DEX_ENABLED", True)
            cfg2 = await client.get("/config")
            assert cfg2.status_code == 200
            assert cfg2.json()["auth"]["enabled"] is True
            assert cfg2.json()["iam"]["enabled"] is True


# =============================================================================
# T-10, T-10b: OIDCKeyPrewarmMiddleware & OIDCKeyAdapter Single-Flight Rotation
# =============================================================================


class TestOIDCPrewarmAndSingleFlight:
    """Layer 1: T-10 & T-10b — non-blocking single-flight JWKS refresh on key rotation."""

    @pytest.mark.asyncio
    async def test_t10_concurrent_unknown_kid_triggers_single_fetch_and_pure_lookup(self):
        from src.adapters.oidc_adapter import OIDCKeyAdapter

        priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        jwk_dict = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(priv.public_key()))
        jwk_dict["kid"] = "kid-rotated-1"
        jwk_dict["use"] = "sig"
        jwk_dict["alg"] = "RS256"

        fetch_count = 0

        async def _fake_get(*args, **kwargs):
            nonlocal fetch_count
            fetch_count += 1
            await asyncio.sleep(0.05)
            resp = MagicMock()
            resp.raise_for_status = MagicMock()
            resp.json = MagicMock(return_value={"keys": [jwk_dict]})
            return resp

        adapter = OIDCKeyAdapter("https://dex.internal/keys")
        # Pure lookup must fail immediately without calling _sync_refetch
        with pytest.raises(KeyError):
            adapter.get_signing_key("kid-rotated-1")

        mock_client = MagicMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(side_effect=_fake_get)

        with patch("src.adapters.oidc_adapter.httpx.AsyncClient", return_value=mock_client):
            await asyncio.gather(*[adapter.ensure_signing_key("kid-rotated-1") for _ in range(10)])
            assert fetch_count == 1
            assert adapter.get_signing_key("kid-rotated-1") is not None

            # Negative kid cache + 5s global interval prevents stampeding unknown kid
            await asyncio.gather(*[adapter.ensure_signing_key("kid-unknown") for _ in range(5)])
            assert fetch_count == 1

    @pytest.mark.asyncio
    async def test_t10b_prewarm_middleware_handles_http_bearer_ws_token_and_bad_jwt(self, monkeypatch):
        from src.oidc_prewarm import OIDCKeyPrewarmMiddleware

        priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        token = jwt.encode(
            {"sub": "u1", "email": "u1@redhat.com", "exp": int(time.time()) + 300},
            priv.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ),
            algorithm="RS256",
            headers={"kid": "kid-new"},
        )

        adapter = MagicMock()
        adapter.ensure_signing_key = AsyncMock()
        monkeypatch.setattr(auth, "_oidc_adapter", adapter)
        monkeypatch.setattr(auth, "DEX_ENABLED", True)

        inner_app = AsyncMock()
        mw = OIDCKeyPrewarmMiddleware(inner_app)

        # HTTP Bearer triggers prewarm
        await mw(
            {"type": "http", "headers": [(b"authorization", f"Bearer {token}".encode())], "query_string": b""},
            AsyncMock(),
            AsyncMock(),
        )
        # WS ?token= triggers prewarm
        await mw(
            {"type": "websocket", "headers": [], "query_string": f"token={token}".encode()},
            AsyncMock(),
            AsyncMock(),
        )
        assert adapter.ensure_signing_key.await_count == 2

        # Malformed JWT swallowed cleanly without blocking inner_app
        await mw(
            {"type": "http", "headers": [(b"authorization", b"Bearer not-a-jwt")], "query_string": b""},
            AsyncMock(),
            AsyncMock(),
        )
        assert inner_app.await_count == 3


# =============================================================================
# T-12, T-13, T-14, T-14b: P0 Control-Plane Gates, BFF Secret & Async Headhunter
# =============================================================================


class TestP0SecurityGatesAndBffParity:
    """Layer 1: T-12, T-13, T-14, T-14b."""

    @pytest.mark.asyncio
    async def test_t12_is_valid_bff_token_empty_fails_closed_and_owned_chat_append(self, monkeypatch):
        from src.dependencies import get_blackboard, get_brain
        from src.main import app

        monkeypatch.setattr(auth, "TRUSTED_PROXY_SECRET", "")
        assert auth.is_valid_bff_token("") is False
        assert auth.is_valid_bff_token("anything") is False

        monkeypatch.setattr(auth, "DEX_ENABLED", False)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_SECRET", "real-secret")

        owned = _make_event("evt-chat-own", created_by_email="Dev@RedHat.com")
        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=owned)
        mock_bb.append_turn = AsyncMock()
        mock_bb.create_event = AsyncMock(return_value="evt-new")
        mock_bb.get_active_events_with_status = AsyncMock(return_value={})

        app.dependency_overrides[get_blackboard] = lambda: mock_bb
        app.dependency_overrides[get_brain] = lambda: MagicMock()
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                # Invalid BFF secret -> anonymous -> 403 on owned chat append
                bad = await client.post(
                    "/chat/",
                    json={"message": "hijack", "event_id": "evt-chat-own"},
                    headers={"X-Forwarded-Email": "Dev@RedHat.com", "X-BFF-Token": "wrong"},
                )
                assert bad.status_code == 403

                # Valid BFF secret + raw case -> 200
                good = await client.post(
                    "/chat/",
                    json={"message": "legit", "event_id": "evt-chat-own"},
                    headers={"X-Forwarded-Email": "Dev@RedHat.com", "X-BFF-Token": "real-secret"},
                )
                assert good.status_code == 200

                # GET /queue/active remains untouched for PR 3 BFF compatibility
                active = await client.get("/queue/active")
                assert active.status_code == 200
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_t13_17_queue_admin_routes_11_mutations_gated_6_gets_open_to_member(self, monkeypatch):
        from src.dependencies import get_blackboard
        from src.main import app

        mock_arch = AsyncMock()
        mock_arch.scroll_memories = AsyncMock(return_value={"items": [], "next_offset": None})
        mock_arch.get_memory = AsyncMock(return_value=None)
        mock_arch.correct_memory = AsyncMock(return_value=True)
        mock_arch.scroll_lessons = AsyncMock(return_value={"items": [], "next_offset": None})
        mock_arch.get_lesson = AsyncMock(return_value=None)
        mock_arch.store_lesson = AsyncMock(return_value="l-1")
        mock_arch.delete_lesson = AsyncMock(return_value=True)
        mock_arch.extract_lessons = AsyncMock(return_value={"lessons": [], "corrections": []})
        mock_arch.store_knowledge = AsyncMock(return_value="k-1")
        mock_arch.scroll_knowledge = AsyncMock(return_value={"items": [], "next_offset": None})
        mock_arch.get_knowledge = AsyncMock(return_value=None)
        mock_arch.delete_knowledge = AsyncMock(return_value=True)
        mock_arch.update_knowledge = AsyncMock(return_value=True)
        mock_arch._ensure_initialized = AsyncMock(return_value=True)
        mock_arch._embed = AsyncMock(return_value=[0.1])
        mock_arch._vector_store = AsyncMock()
        mock_arch._vector_store.get_points = AsyncMock(return_value=[])

        mock_bb = AsyncMock()
        mock_bb.get_all_closed_event_ids = AsyncMock(return_value=[])
        app.dependency_overrides[get_blackboard] = lambda: mock_bb

        mutations = [
            ("POST", "/queue/admin/rebuild-deep-memory", None),
            ("POST", "/queue/admin/correct-memory", {"event_id": "e1", "corrected_root_cause": "r", "corrected_fix_action": "f"}),
            ("POST", "/queue/admin/lessons", {"title": "t", "pattern": "p"}),
            ("PATCH", "/queue/admin/lessons/l-1/demote", None),
            ("PATCH", "/queue/admin/lessons/l-1/verify", None),
            ("DELETE", "/queue/admin/lessons/l-1", None),
            ("POST", "/queue/admin/lessons/extract", {"document": "doc"}),
            ("POST", "/queue/admin/lessons/apply", {"lessons": [], "corrections": []}),
            ("POST", "/queue/admin/knowledge", {"topic": "t", "fact": "f", "scope": "ownership", "source": "s"}),
            ("DELETE", "/queue/admin/knowledge/k-1", None),
            ("PATCH", "/queue/admin/knowledge/k-1", {"fact": "f2"}),
        ]
        reads = [
            "/queue/admin/memories",
            "/queue/admin/memories/e1",
            "/queue/admin/lessons",
            "/queue/admin/lessons/l-1",
            "/queue/admin/knowledge",
            "/queue/admin/knowledge/k-1",
        ]

        monkeypatch.setenv("IAM_ENABLED", "true")
        with patch("src.routes.queue.get_archivist", AsyncMock(return_value=mock_arch)):
            async with IamHttpDriver() as drv:
                await _seed_admin_and_member(drv.repo)
                async with drv.client() as client:
                    hdr_member = _jwt_auth(monkeypatch, "member@redhat.com")
                    for method, path, body in mutations:
                        r = await client.request(method, path, json=body, headers=hdr_member)
                        assert r.status_code == 403, f"Expected 403 for member on {method} {path}, got {r.status_code}"

                    for path in reads:
                        r = await client.get(path, headers=hdr_member)
                        assert r.status_code in (200, 404), f"Expected 200/404 for member on GET {path}, got {r.status_code}"

                    # Anonymous rejected on reads too when DEX_ENABLED=True
                    r_anon = await client.get("/queue/admin/memories")
                    assert r_anon.status_code == 401
        app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_t14_t14b_bootstrap_admin_honored_headhunter_async_and_close_sentinel(self, monkeypatch):
        from src.dependencies import get_blackboard, get_brain
        from src.main import app
        from src.routes.queue import close_event_by_user

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
        monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset({"approvers"}))

        ev_unowned = _make_event("evt-unowned", created_by_email=None, team_id=None, status=EventStatus.WAITING_APPROVAL)
        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(return_value=ev_unowned)
        mock_bb.append_turn = AsyncMock()
        mock_bb.stamp_event = AsyncMock()
        mock_bb.close_event = AsyncMock()
        mock_bb.append_journal = AsyncMock()
        mock_bb.get_headhunter_snapshot = AsyncMock(return_value=None)

        mock_hh = MagicMock()
        mock_hh._poll_lock = asyncio.Lock()
        mock_hh.trigger_poll = MagicMock()
        mock_hh.reset_breaker = AsyncMock()

        mock_brain = MagicMock()
        mock_brain.agents = {"_headhunter": mock_hh}
        mock_brain.clear_waiting = MagicMock()
        mock_brain.resume_if_parked = AsyncMock(return_value=True)
        mock_brain.enqueue_for_processing = MagicMock()
        mock_brain.cancel_active_task = AsyncMock()
        mock_brain.cancel_subscription = MagicMock()
        mock_brain.clear_cycle_id = MagicMock()
        mock_brain.cleanup_jarvis_event_state = MagicMock()
        mock_brain.emergency_stop = AsyncMock(return_value=1)

        app.dependency_overrides[get_blackboard] = lambda: mock_bb
        app.dependency_overrides[get_brain] = lambda: mock_brain

        try:
            async with IamHttpDriver() as drv:
                await _seed_admin_and_member(drv.repo)
                async with drv.client() as client:
                    # 1. team_admin (non-platform-admin) gets uniform 404 on unowned team_id=None approve (s03-uniform-404-oracle) & 403 on 3/3 Headhunter
                    hdr_ta = _jwt_auth(monkeypatch, "teamadmin@redhat.com", groups=[])
                    r_app_ta = await client.post("/queue/evt-unowned/approve", json={}, headers=hdr_ta)
                    assert r_app_ta.status_code == 404

                    # Same-team non-approver still receives 403 from can_approve_event after passing 404 visibility
                    ev_team = _make_event("evt-team-ci", created_by_email="owner@redhat.com", team_id="ci-release", status=EventStatus.WAITING_APPROVAL)
                    mock_bb.get_event = AsyncMock(return_value=ev_team)
                    hdr_member = _jwt_auth(monkeypatch, "member@redhat.com", groups=[])
                    r_app_member = await client.post("/queue/evt-team-ci/approve", json={}, headers=hdr_member)
                    assert r_app_member.status_code == 403
                    mock_bb.get_event = AsyncMock(return_value=ev_unowned)

                    for hh_path, hh_body in (
                        ("/queue/headhunter/poll", None),
                        ("/queue/headhunter/breaker/gitlab/reset", None),
                        ("/queue/headhunter/items/promote", {"platform": "gitlab", "project_path": "g/p", "item_number": 1, "is_issue": False}),
                    ):
                        r_hh = await client.post(hh_path, json=hh_body, headers=hdr_ta)
                        assert r_hh.status_code == 403, f"Expected 403 on {hh_path} for team_admin, got {r_hh.status_code}"

                    # 2. bootstrap is_platform_admin (JWT groups=[]) honored across approve, Headhunter, /close, and require_obs_admin
                    hdr_boot = _jwt_auth(monkeypatch, "admin@redhat.com", groups=[])
                    r_app_boot = await client.post("/queue/evt-unowned/approve", json={}, headers=hdr_boot)
                    assert r_app_boot.status_code == 200, r_app_boot.text

                    r_hh_poll = await client.post("/queue/headhunter/poll", headers=hdr_boot)
                    assert r_hh_poll.status_code in (200, 202), r_hh_poll.text

                    r_hh_brk = await client.post("/queue/headhunter/breaker/gitlab/reset", headers=hdr_boot)
                    assert r_hh_brk.status_code in (200, 202), r_hh_brk.text

                    r_close_boot = await client.post("/queue/evt-unowned/close", json={"reason": "done"}, headers=hdr_boot)
                    assert r_close_boot.status_code == 200, r_close_boot.text

                    # C6-L3: require_obs_admin honors bootstrap is_platform_admin
                    req_boot = MagicMock()
                    req_boot.headers = hdr_boot
                    obs_user = await auth.require_obs_admin(req_boot)
                    assert obs_user.email == "admin@redhat.com"

                    # 3. Direct call to close_event_by_user without HTTP DI (Depends sentinel) must fail closed, never crash
                    ev_owned = _make_event("evt-owned-close", created_by_email="owner@redhat.com", status=EventStatus.ACTIVE)
                    mock_bb.get_event = AsyncMock(return_value=ev_owned)
                    raw_req = MagicMock()
                    raw_req.headers = {}
                    from fastapi import HTTPException
                    with pytest.raises(HTTPException) as exc:
                        await close_event_by_user("evt-owned-close", request=raw_req, blackboard=mock_bb)
                    assert exc.value.status_code in (401, 403)
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_t14_ws_emergency_stop_security_invariant_2(self, monkeypatch):
        """Security Invariant #2: WS emergency_stop checks OBS_ADMIN_GROUPS first, else re-resolves L1/DB; degraded non-admin -> iam_unavailable."""
        from src.adapters.dashboard_ws import DashboardWSAdapter

        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
        monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))

        mock_brain = MagicMock()
        mock_brain.emergency_stop = AsyncMock(return_value=2)
        mock_bb = MagicMock()
        adapter = DashboardWSAdapter(brain=mock_brain, blackboard=mock_bb, auth_enabled=True)

        # Degraded resolver without OBS_ADMIN_GROUPS -> iam_unavailable, emergency_stop NOT awaited
        async def _degraded_resolver(user):
            from src.iam.models import PrincipalContext
            return PrincipalContext.from_user(user, resolution="degraded", iam_degraded=True, is_platform_admin=False)

        adapter.set_iam_resolver(_degraded_resolver)
        monkeypatch.setattr(auth, "_validate_jwt", lambda _t: {"sub": "u1", "email": "user@redhat.com", "groups": []})

        ws = AsyncMock()
        ws.headers = {}
        ws.query_params = {"token": "jwt"}
        ws.receive_json = AsyncMock(side_effect=[{"type": "emergency_stop"}, Exception("disconnect")])
        await adapter.websocket_handler(ws)

        mock_brain.emergency_stop.assert_not_awaited()
        sent_errs = [c.args[0] for c in ws.send_json.await_args_list if c.args and c.args[0].get("type") == "error"]
        assert any(e.get("kind") == "iam_unavailable" for e in sent_errs), f"Expected iam_unavailable, got {sent_errs}"

    @pytest.mark.asyncio
    async def test_t14_observations_report_auth_gate_and_close_degraded_503(self, monkeypatch):
        from src.dependencies import get_blackboard, get_brain, get_report_client
        from src.main import app

        mock_bb = AsyncMock()
        ev_owned = _make_event("evt-owned-deg", created_by_email="owner@redhat.com", status=EventStatus.ACTIVE)
        mock_bb.get_event = AsyncMock(return_value=ev_owned)
        mock_bb.list_observations = AsyncMock(return_value={"observations": []})

        app.dependency_overrides[get_blackboard] = lambda: mock_bb
        app.dependency_overrides[get_brain] = lambda: MagicMock()
        app.dependency_overrides[get_report_client] = lambda: MagicMock()
        try:
            # 1. POST /api/observations/manage/report requires auth when DEX_ENABLED=True
            monkeypatch.setattr(auth, "DEX_ENABLED", True)
            monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                r_unauth = await client.post(
                    "/api/observations/manage/report",
                    json={"series_names": ["error_count"]},
                )
                assert r_unauth.status_code == 401

            # 2. Non-owner, non-stateless-admin calling POST /queue/{id}/close during PG outage -> 503
            monkeypatch.setenv("IAM_ENABLED", "true")
            monkeypatch.setattr(auth, "OBS_ADMIN_GROUPS", frozenset({"obs-admins"}))
            monkeypatch.setattr(auth, "APPROVER_GROUPS", frozenset({"approvers"}))
            async with IamHttpDriver(healthy_pool=False) as drv_down:
                async with drv_down.client() as client:
                    hdr_other = _jwt_auth(monkeypatch, "other@redhat.com", groups=[])
                    r_close_503 = await client.post(
                        "/queue/evt-owned-deg/close",
                        json={"reason": "force"},
                        headers=hdr_other,
                    )
                    assert r_close_503.status_code == 503
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_h2_unauthenticated_title_approve_reject_return_uniform_401(self, monkeypatch):
        """H-2: Unauthenticated caller on PATCH /title, POST /approve, POST /reject gets 401 identically on existing and missing events."""
        from src.dependencies import get_blackboard, get_brain
        from src.main import app

        ev_existing = _make_event("evt-exists", created_by_email="member@redhat.com", team_id="ci-release", status=EventStatus.WAITING_APPROVAL)
        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(side_effect=lambda eid: ev_existing if eid == "evt-exists" else None)

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)

        app.dependency_overrides[get_blackboard] = lambda: mock_bb
        app.dependency_overrides[get_brain] = lambda: MagicMock()
        try:
            async with IamHttpDriver() as drv:
                await _seed_admin_and_member(drv.repo)
                async with drv.client() as client:
                    for method, path_tpl, body in (
                        ("PATCH", "/queue/{eid}/title", {"title": "Renamed"}),
                        ("POST", "/queue/{eid}/approve", {}),
                        ("POST", "/queue/{eid}/reject", {"reason": "no"}),
                    ):
                        r_exist = await client.request(method, path_tpl.format(eid="evt-exists"), json=body)
                        r_miss = await client.request(method, path_tpl.format(eid="evt-missing"), json=body)
                        assert r_exist.status_code == 401, f"{method} existing expected 401, got {r_exist.status_code}"
                        assert r_miss.status_code == 401, f"{method} missing expected 401 (no 401-vs-404 oracle), got {r_miss.status_code}"
                        assert r_exist.json() == r_miss.json()
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_m3_unonboarded_close_foreign_team_returns_uniform_404(self, monkeypatch):
        """M-3: Un-onboarded caller on POST /queue/{id}/close targeting foreign team gets 404 identically to missing event."""
        from src.dependencies import get_blackboard, get_brain
        from src.main import app

        ev_foreign = _make_event("evt-ci-rel", created_by_email="member@redhat.com", team_id="ci-release", status=EventStatus.ACTIVE)
        ev_foreign = ev_foreign.model_copy(update={"workspace_scope": "team", "workspace_id": "team:ci-release"})
        ev_own = _make_event("evt-cnv-qe", created_by_email="unonb@redhat.com", team_id="cnv-qe", status=EventStatus.ACTIVE)
        ev_own = ev_own.model_copy(update={"workspace_scope": "team", "workspace_id": "team:cnv-qe"})
        events = {ev_foreign.id: ev_foreign, ev_own.id: ev_own}

        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(side_effect=lambda eid: events.get(eid))

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)

        app.dependency_overrides[get_blackboard] = lambda: mock_bb
        app.dependency_overrides[get_brain] = lambda: MagicMock()
        try:
            async with IamHttpDriver() as drv:
                await _seed_admin_and_member(drv.repo)
                await drv.repo.upsert_jit_user(email="unonb@redhat.com", display_name="Unonb", full_name="Unonb")
                await drv.repo.upsert_membership(team_slug="cnv-qe", user_email="unonb@redhat.com", role="member", source="manual", actor_email="admin@redhat.com")

                async with drv.client() as client:
                    hdr_unonb = _jwt_auth(monkeypatch, "unonb@redhat.com", groups=[])
                    r_miss = await client.post("/queue/evt-missing/close", json={"reason": "no"}, headers=hdr_unonb)
                    r_foreign = await client.post(f"/queue/{ev_foreign.id}/close", json={"reason": "no"}, headers=hdr_unonb)
                    assert r_miss.status_code == 404
                    assert r_foreign.status_code == 404, f"Expected 404 on foreign event for un-onboarded caller, got {r_foreign.status_code}: {r_foreign.text}"
                    assert r_foreign.json()["detail"].replace(ev_foreign.id, "evt-missing") == r_miss.json()["detail"]

                    # Same-team event still fails with 403 onboarding_required
                    r_own = await client.post(f"/queue/{ev_own.id}/close", json={"reason": "no"}, headers=hdr_unonb)
                    assert r_own.status_code == 403
                    assert r_own.json()["detail"] == "onboarding_required"
        finally:
            app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_m8_team_creator_enforce_casual_with_principal_context_succeeds(self, monkeypatch):
        """M-8: Team creator of team-scoped chat/slack event calling POST /queue/{id}/enforce-casual resolves PrincipalContext team_memberships and returns 200."""
        from src import dependencies as deps
        from src.dependencies import get_blackboard
        from src.iam.onboarding_models import OnboardingInput
        from src.main import app

        ev_chat = _make_event("evt-team-chat", created_by_email="member@redhat.com", team_id="ci-release", status=EventStatus.ACTIVE)
        ev_chat = ev_chat.model_copy(update={"source": "chat", "workspace_scope": "team", "workspace_id": "team:ci-release"})
        ev_slack = _make_event("evt-team-slack", created_by_email="member@redhat.com", team_id="ci-release", status=EventStatus.ACTIVE)
        ev_slack = ev_slack.model_copy(update={"source": "slack", "workspace_scope": "team", "workspace_id": "team:ci-release"})
        events = {ev_chat.id: ev_chat, ev_slack.id: ev_slack}

        mock_bb = AsyncMock()
        mock_bb.get_event = AsyncMock(side_effect=lambda eid: events.get(eid))
        mock_brain = MagicMock()
        mock_brain.enforce_domain_override = AsyncMock(return_value=True)

        monkeypatch.setenv("IAM_ENABLED", "true")
        monkeypatch.setenv("IAM_ENFORCE_ONBOARDING", "true")
        monkeypatch.setattr(auth, "DEX_ENABLED", True)
        monkeypatch.setattr(auth, "TRUSTED_PROXY_ENABLED", False)

        orig_brain = deps._brain
        deps.set_brain(mock_brain)
        app.dependency_overrides[get_blackboard] = lambda: mock_bb
        try:
            async with IamHttpDriver() as drv:
                await _seed_admin_and_member(drv.repo)
                await drv.repo.complete_onboarding(email="member@redhat.com", data=OnboardingInput(display_name="Member", ai_governance_ack=True))
                async with drv.client() as client:
                    hdr_member = _jwt_auth(monkeypatch, "member@redhat.com", groups=[])
                    for eid in (ev_chat.id, ev_slack.id):
                        resp = await client.post(f"/queue/{eid}/enforce-casual", json={"reason": "casual override"}, headers=hdr_member)
                        assert resp.status_code == 200, f"Expected 200 for team creator on {eid}, got {resp.status_code}: {resp.text}"
                        assert resp.json() == {"status": "enforced", "event_id": eid, "domain": "casual"}
        finally:
            deps._brain = orig_brain
            app.dependency_overrides.clear()
