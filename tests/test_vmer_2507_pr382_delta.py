# BlackBoard/tests/test_vmer_2507_pr382_delta.py
# @ai-rules:
# 1. [Purpose]: 4-Layer Farley ATDD executable specifications for PR #382 review delta (Rounds 1-4)
#    (H1-H5, MEDIUMs, R2-H1, R2-H1b, M2-M8, L2, CEL, R3-H1, R3-T1, R3-T2, R3-M2, R3-M4, R4-H1, R4-M4).
# 2. [Constraint]: Zero live Redis, K8s cluster, or LLM calls; uses FakeRedis, TaskTokenRedisAdapter,
#    AgentRegistry, TaskBridge, FastAPI AsyncClient, mocked CoreV1Api, and Helm CLI.
# 3. [Gotcha]: Always reset iam_runtime and _MISSING_COUNTS in teardown; never modify production files.
"""4-Layer ATDD executable specifications for PR #382 delta items (H1-H5 + MEDIUMs)."""
from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import logging
import re
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import httpx
import pytest
import yaml
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from redis.exceptions import RedisError

from src.adapters.task_token_redis import TaskTokenRedisAdapter
from src.agents.agent_registry import AgentRegistry
from src.agents.agent_session_store import AgentSessionStore
from src.agents.agent_ws_handler import agent_websocket_handler
from src.agents.ephemeral_provisioner import INFRA_SENTINEL, SQUAD_ROLES, EphemeralProvisioner, SpawnFailed
from src.agents.task_bridge import TaskBridge
from src.iam import runtime as iam_runtime
from src.iam.authz_privilege import require_any_admin
from src.iam.d8_task_token import (
    get_task_token_missing_counts,
    record_task_token_missing,
    reset_task_token_missing_counts,
)
from src.iam.models import PrincipalContext
from src.iam.ports_task_token import TaskTokenClaims
from src.routes import iam_me
from src.state.blackboard import BlackboardState

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

REPO_ROOT = Path(__file__).resolve().parent.parent


def _sha256(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Layer 3: Protocol Drivers & Layer 2: DSL Helpers
# ---------------------------------------------------------------------------


class FakeAgentWS:
    """In-memory WebSocket double capturing sent frames and close codes/reasons."""

    def __init__(self, recv_frames: list | None = None) -> None:
        self.sent: list[dict] = []
        self.closes: list[tuple[int, str]] = []
        self._recv_frames = list(recv_frames) if recv_frames is not None else []
        from fastapi import WebSocketDisconnect

        self.receive_json = AsyncMock(side_effect=[*self._recv_frames, WebSocketDisconnect()])

    async def send_json(self, payload: dict) -> None:
        self.sent.append(dict(payload))

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closes.append((code, reason))


class PR382DeltaDriver:
    """Protocol driver bridging FakeRedis, TaskTokenRedisAdapter, Registry, Bridge, and Blackboard."""

    def __init__(self) -> None:
        self.redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        self.adapter = TaskTokenRedisAdapter(self.redis)
        self.bb = BlackboardState(self.redis)
        self.session_store = AgentSessionStore(self.redis)
        self.registry = AgentRegistry()
        self.bridge = TaskBridge()

    def install_runtime_port(self, port=None) -> None:
        iam_runtime.set_task_token_port(self.adapter if port is None else port)

    async def close(self) -> None:
        reset_task_token_missing_counts()
        iam_runtime.reset_iam_runtime()
        await self.redis.aclose()


def _helm_render(*sets: str, template: str | None = None) -> subprocess.CompletedProcess[str]:
    if shutil.which("helm") is None:
        pytest.skip("helm binary not installed")
    cmd = ["helm", "template", "darwin", "./helm"]
    if template is not None:
        cmd.extend(["-s", template])
    for item in sets:
        cmd.extend(["--set", item])
    return subprocess.run(cmd, capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=30)


@contextmanager
def _mount_iam_health_app():
    app = FastAPI()
    app.include_router(iam_me.me_router)
    admin = PrincipalContext(
        user_id="pa-admin",
        email="pa@example.com",
        is_platform_admin=True,
        resolution="stateless",
    )
    app.dependency_overrides[require_any_admin] = lambda: admin
    yield app
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# H1: K8sNonceSecretAdapter + EphemeralProvisioner + Helm RBAC/EventListener
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_h1_k8s_nonce_secret_adapter_crud_dns1123_and_404_ignore() -> None:
    """H1: K8sNonceSecretAdapter creates DNS-1123 <=63 char Secrets with required labels/string_data, ignores 404 on delete_nonce_secret, and deletes event secrets by label selector."""
    from kubernetes.client.exceptions import ApiException
    from src.adapters.k8s_nonce_secret import K8sNonceSecretAdapter

    mock_core = MagicMock()
    mock_core.create_namespaced_secret = MagicMock()
    mock_core.delete_namespaced_secret = MagicMock()
    mock_core.delete_collection_namespaced_secret = MagicMock()
    mock_core.list_namespaced_secret = MagicMock(
        return_value=SimpleNamespace(
            items=[SimpleNamespace(metadata=SimpleNamespace(name="darwin-reg-nonce-evt-abc-12345678"))],
        ),
    )

    with (
        patch("kubernetes.config.load_incluster_config"),
        patch("kubernetes.client.CoreV1Api", return_value=mock_core),
    ):
        adapter = K8sNonceSecretAdapter("darwin")
        raw_eid = "evt_Weird.ID+" + ("x" * 70)
        secret_name = await adapter.create_nonce_secret(raw_eid, {"reg_nonce": "nonce-secret-1"})

        assert secret_name.startswith("darwin-reg-nonce-")
        assert len(secret_name) <= 63
        assert re.fullmatch(r"darwin-reg-nonce-[a-z0-9-]+-[0-9a-f]{8}", secret_name), (
            f"Secret name must be valid DNS-1123 <=63 chars, got {secret_name!r}"
        )

        mock_core.create_namespaced_secret.assert_called_once()
        create_call = mock_core.create_namespaced_secret.call_args
        ns_arg = create_call.kwargs.get("namespace") or (create_call.args[0] if create_call.args else None)
        body_arg = create_call.kwargs.get("body") or (create_call.args[1] if len(create_call.args) > 1 else None)
        assert ns_arg == "darwin"
        assert body_arg is not None
        meta = body_arg.metadata if hasattr(body_arg, "metadata") else body_arg["metadata"]
        meta_name = meta.name if hasattr(meta, "name") else meta["name"]
        labels = meta.labels if hasattr(meta, "labels") else meta["labels"]
        sdata = body_arg.string_data if hasattr(body_arg, "string_data") else body_arg["string_data"]
        assert meta_name == secret_name
        assert "darwin.io/reg-nonce-event" in labels
        assert labels.get("app.kubernetes.io/component") == "ephemeral-agent-nonce"
        assert sdata == {"reg_nonce": "nonce-secret-1"}

        # delete_nonce_secret ignores 404
        mock_core.delete_namespaced_secret.side_effect = ApiException(status=404, reason="Not Found")
        await adapter.delete_nonce_secret(secret_name)
        assert mock_core.delete_namespaced_secret.called

        # delete_event_secrets deletes by label selector darwin.io/reg-nonce-event
        mock_core.delete_namespaced_secret.reset_mock()
        mock_core.delete_namespaced_secret.side_effect = None
        await adapter.delete_event_secrets("evt-abc")
        if mock_core.delete_collection_namespaced_secret.called:
            ls = mock_core.delete_collection_namespaced_secret.call_args.kwargs.get("label_selector", "")
            assert "darwin.io/reg-nonce-event=" in ls
        else:
            assert mock_core.list_namespaced_secret.called
            ls = mock_core.list_namespaced_secret.call_args.kwargs.get("label_selector", "")
            assert "darwin.io/reg-nonce-event=" in ls
            assert mock_core.delete_namespaced_secret.called


@pytest.mark.asyncio
async def test_h1_provisioner_trigger_taskrun_uses_nonce_secret_and_cleans_up(monkeypatch) -> None:
    """H1: _trigger_taskrun sends ONLY nonce_secret_name (never raw reg_nonce*), cleans up on HTTP POST failure, soft-fails in audit vs raises in enforce, and terminate_agent deletes event secrets."""
    drv = PR382DeltaDriver()
    drv.install_runtime_port()
    try:
        secret_port = MagicMock()
        created_calls: list[tuple[str, dict[str, str]]] = []

        async def _create_secret(eid: str, nonces: dict[str, str]) -> str:
            created_calls.append((eid, dict(nonces)))
            return f"darwin-reg-nonce-{eid}-deadbeef"

        secret_port.create_nonce_secret = AsyncMock(side_effect=_create_secret)
        secret_port.delete_nonce_secret = AsyncMock()
        secret_port.delete_event_secrets = AsyncMock()

        prov = EphemeralProvisioner(
            registry=drv.registry,
            event_listener_url="http://tekton-el.darwin.svc:8080",
            token_port=drv.adapter,
            nonce_secret_port=secret_port,  # type: ignore[call-arg]
        )

        sent_payloads: list[dict] = []

        class _OkResp:
            status_code = 202

            def raise_for_status(self) -> None:
                return None

        async def _fake_post(url: str, *, json: dict, **kwargs):
            sent_payloads.append(dict(json))
            return _OkResp()

        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=_fake_post)
        mock_cm = MagicMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cm.__aexit__ = AsyncMock(return_value=False)

        # 1. Single & Squad: sends nonce_secret_name, NEVER raw reg_nonce*
        with patch("src.agents.ephemeral_provisioner.httpx.AsyncClient", return_value=mock_cm):
            await prov._trigger_taskrun("evt-h1-single", model="claude-sonnet-5-5", cli="claude", roster="single", role="developer")
            await prov._trigger_taskrun("evt-h1-squad", model="claude-sonnet-5-5", cli="claude", roster="squad", role="developer")

        assert len(sent_payloads) == 2
        single_p, squad_p = sent_payloads[0], sent_payloads[1]
        assert single_p.get("nonce_secret_name") == "darwin-reg-nonce-evt-h1-single-deadbeef"
        assert squad_p.get("nonce_secret_name") == "darwin-reg-nonce-evt-h1-squad-deadbeef"
        for p in (single_p, squad_p):
            assert not any(k.startswith("reg_nonce") for k in p), f"Raw reg_nonce key leaked in EL payload: {p}"
        assert list(created_calls[0][1].keys()) == ["reg_nonce"]
        assert set(created_calls[1][1].keys()) == {f"reg_nonce_{r}" for r in SQUAD_ROLES}
        # Raw nonce values must not appear anywhere in serialized HTTP JSON
        for raw_val in [*created_calls[0][1].values(), *created_calls[1][1].values()]:
            assert raw_val not in json.dumps(sent_payloads)

        # 2. HTTP POST failure cleans up created Secret
        mock_client.post = AsyncMock(side_effect=httpx.ConnectError("el down"))
        with (
            patch("src.agents.ephemeral_provisioner.httpx.AsyncClient", return_value=mock_cm),
            pytest.raises(httpx.ConnectError),
        ):
            await prov._trigger_taskrun("evt-h1-post-fail", roster="single", role="developer")
        secret_port.delete_nonce_secret.assert_awaited_with("darwin-reg-nonce-evt-h1-post-fail-deadbeef")

        # 3. Secret creation failure: audit defaults to darwin-reg-nonce-none; enforce raises
        sent_payloads.clear()
        mock_client.post = AsyncMock(side_effect=_fake_post)
        secret_port.create_nonce_secret = AsyncMock(side_effect=RuntimeError("k8s api error"))
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "audit")
        with patch("src.agents.ephemeral_provisioner.httpx.AsyncClient", return_value=mock_cm):
            await prov._trigger_taskrun("evt-h1-audit-soft", roster="single", role="developer")
        assert sent_payloads[-1].get("nonce_secret_name") == "darwin-reg-nonce-none"

        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        with (
            patch("src.agents.ephemeral_provisioner.httpx.AsyncClient", return_value=mock_cm),
            pytest.raises(RuntimeError, match="k8s api error"),
        ):
            await prov._trigger_taskrun("evt-h1-enforce-fail", roster="single", role="developer")

        # 4. terminate_agent best-effort deletes event secrets (swallows error)
        secret_port.delete_event_secrets = AsyncMock(side_effect=RuntimeError("k8s down"))
        with patch.object(prov, "_cancel_taskrun", AsyncMock()):
            await prov.terminate_agent("evt-h1-term", clear_tracking=True)
        secret_port.delete_event_secrets.assert_awaited_once_with("evt-h1-term")
    finally:
        await drv.close()


def test_h1_helm_eventlistener_and_rbac_use_nonce_secret_ref_and_restrict_secrets() -> None:
    """H1: Helm renders nonce_secret_name + secretKeyRef(optional=true) on single/squad TriggerTemplates, and secrets RBAC is ONLY on -ephemeral-agent -> -brain SA."""
    proc = _helm_render("ephemeralAgents.enabled=true")
    assert proc.returncode == 0, proc.stderr
    docs = [d for d in yaml.safe_load_all(proc.stdout) if isinstance(d, dict)]

    bindings = {d["metadata"]["name"]: d for d in docs if d.get("kind") == "TriggerBinding"}
    templates = {d["metadata"]["name"]: d for d in docs if d.get("kind") == "TriggerTemplate"}
    roles = {d["metadata"]["name"]: d for d in docs if d.get("kind") in ("Role", "ClusterRole")}
    role_bindings = {d["metadata"]["name"]: d for d in docs if d.get("kind") in ("RoleBinding", "ClusterRoleBinding")}

    # Single & Squad TriggerBindings use nonce_secret_name
    for bname in ("darwin-ephemeral-agent", "darwin-squad-agent"):
        bparams = {p["name"]: p["value"] for p in bindings[bname]["spec"]["params"]}
        assert bparams.get("nonce_secret_name") == "$(body.nonce_secret_name)"
        assert not any(k.startswith("reg_nonce") for k in bparams), f"Stale reg_nonce param in {bname}: {bparams}"

    # Single TriggerTemplate
    single_tt = templates["darwin-ephemeral-agent"]
    single_params = {p["name"]: p for p in single_tt["spec"]["params"]}
    assert single_params["nonce_secret_name"].get("default") == "darwin-reg-nonce-none"
    single_envs = {
        e["name"]: e
        for e in single_tt["spec"]["resourcetemplates"][0]["spec"]["taskSpec"]["steps"][0]["env"]
    }
    single_nonce_env = single_envs["DARWIN_REG_NONCE"]
    assert "value" not in single_nonce_env, "DARWIN_REG_NONCE must use secretKeyRef, not plain env value"
    single_ref = single_nonce_env["valueFrom"]["secretKeyRef"]
    assert single_ref["name"] == "$(tt.params.nonce_secret_name)"
    assert single_ref["key"] == "reg_nonce"
    assert single_ref.get("optional") is True

    # Squad TriggerTemplate
    squad_tt = templates["darwin-squad-agent"]
    squad_params = {p["name"]: p for p in squad_tt["spec"]["params"]}
    assert squad_params["nonce_secret_name"].get("default") == "darwin-reg-nonce-none"
    for sc in squad_tt["spec"]["resourcetemplates"][0]["spec"]["taskSpec"]["sidecars"]:
        role = sc["name"]
        sc_envs = {e["name"]: e for e in sc["env"]}
        sc_nonce_env = sc_envs["DARWIN_REG_NONCE"]
        assert "value" not in sc_nonce_env
        sc_ref = sc_nonce_env["valueFrom"]["secretKeyRef"]
        assert sc_ref["name"] == "$(tt.params.nonce_secret_name)"
        assert sc_ref["key"] == f"reg_nonce_{role}"
        assert sc_ref.get("optional") is True

    # RBAC: -ephemeral-agent grants secrets [get, list, create, delete] ONLY to -brain SA
    eph_role_rules = roles["darwin-ephemeral-agent"]["rules"]
    secrets_rules = [r for r in eph_role_rules if "secrets" in r.get("resources", [])]
    assert secrets_rules, "darwin-ephemeral-agent Role must grant secrets access"
    assert any({"get", "list", "create", "delete"}.issubset(set(r.get("verbs", []))) for r in secrets_rules)
    eph_subjects = role_bindings["darwin-ephemeral-agent"]["subjects"]
    assert [s["name"] for s in eph_subjects] == ["darwin-brain"]

    # -agent SA Role and cluster-reader ClusterRole have ZERO secrets RBAC
    for rname in ("darwin-agent", "darwin-cluster-reader"):
        for rule in roles[rname]["rules"]:
            assert "secrets" not in rule.get("resources", []), f"{rname} must NOT grant secrets RBAC"


# ---------------------------------------------------------------------------
# H2: WS missing metrics & unified /api/iam/health
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_h2_ws_register_audit_records_missing_metric_and_health_prefers_redis(monkeypatch) -> None:
    """H2: Tokenless WS register in audit mode records 'ws_register' locally and in Redis; /api/iam/health prefers Redis without split-brain and falls back cleanly when Redis is unavailable."""
    drv = PR382DeltaDriver()
    drv.install_runtime_port()
    try:
        reset_task_token_missing_counts()
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "audit")

        ws = FakeAgentWS([
            {
                "type": "register",
                "agent_id": "dev-h2-audit",
                "role": "developer",
                "cli": "claude",
                "model": "claude-sonnet-5",
                "ephemeral": False,
            },
        ])
        await agent_websocket_handler(
            ws, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )

        assert any(m.get("type") == "register_ack" for m in ws.sent)
        assert get_task_token_missing_counts().get("ws_register") == 1
        assert await drv.adapter.get_missing_token_counts() == {"ws_register": 1}

        # Seed Redis and in-process counts to verify M3 max(local, redis) merge without double-counting
        await drv.adapter.record_missing_token("ws_register")  # now 2 in Redis vs 1 local -> max=2
        await drv.adapter.record_missing_token("/events/{event_id}/document")
        await drv.adapter.record_missing_token("/queue/active/sidecar")
        await drv.adapter.record_missing_token("/queue/active/sidecar")
        record_task_token_missing("/local-only")

        with _mount_iam_health_app() as app:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.get("/api/iam/health")
                assert resp.status_code == 200
                missing = resp.json()["darwin_task_token_missing_total"]
                assert missing["ws_register"] == 2, f"Expected max(1, 2)=2 for ws_register, got {missing}"
                assert missing["http"] == 4, f"Expected aggregated http=4 (1+2+1), got {missing}"
                assert missing["total"] == 6, f"Expected total=6 (no double counting), got {missing}"
                assert missing["/events/{event_id}/document"] == 1
                assert missing["/queue/active/sidecar"] == 2
                assert missing["/local-only"] == 1

                # M3: When Redis returns {} (e.g., swallowed HINCRBY failure), local counts are still reflected via max(local, redis)
                with patch.object(drv.adapter, "get_missing_token_counts", AsyncMock(return_value={})):
                    resp_empty = await client.get("/api/iam/health")
                    assert resp_empty.status_code == 200
                    empty_m = resp_empty.json()["darwin_task_token_missing_total"]
                    assert empty_m["ws_register"] == 1, f"Expected local ws_register=1 when Redis returns {{}}, got {empty_m}"
                    assert empty_m["http"] == 1, f"Expected local http=1 when Redis returns {{}}, got {empty_m}"
                    assert empty_m["total"] == 2, f"Expected local total=2 when Redis returns {{}}, got {empty_m}"
                    assert empty_m["/local-only"] == 1

                # Fallback to in-process counts when Redis get_missing_token_counts raises
                with patch.object(drv.adapter, "get_missing_token_counts", AsyncMock(side_effect=RedisError("down"))):
                    resp_fb = await client.get("/api/iam/health")
                    assert resp_fb.status_code == 200
                    fb = resp_fb.json()["darwin_task_token_missing_total"]
                    assert fb["ws_register"] == 1
                    assert fb["http"] == 1
                    assert fb["total"] == 2
                    assert fb["/local-only"] == 1
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# H3: Python reconnect grace TTL
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_h3_revoke_reconnect_grace_ttl_60_vs_immediate_delete() -> None:
    """H3: revoke_reconnect(..., exclude_token=new_tok, grace_ttl_s=60) sets EXPIRE 60 so old_tok verifies during grace window, whereas grace_ttl_s=0 deletes immediately."""
    drv = PR382DeltaDriver()
    try:
        old_tok = await drv.adapter.mint_reconnect("dev-h3", "evt-h3", "developer")
        new_tok = await drv.adapter.mint_reconnect("dev-h3", "evt-h3", "developer")

        await drv.adapter.revoke_reconnect(
            "dev-h3", "evt-h3", role="developer", exclude_token=new_tok, grace_ttl_s=60,  # type: ignore[call-arg]
        )

        # Prior token still verifies during grace window with TTL <= 60s
        assert await drv.adapter.verify_reconnect(old_tok) == ("dev-h3", "evt-h3", "developer")
        ttl_old = await drv.redis.ttl(f"darwin:ws_reconnect:{_sha256(old_tok)}")
        assert 0 < ttl_old <= 60, f"Expected grace TTL <= 60s on old_tok, got {ttl_old}"
        assert await drv.adapter.verify_reconnect(new_tok) == ("dev-h3", "evt-h3", "developer")

        # grace_ttl_s=0 deletes immediately (eviction / poison / event close) on active indexed token
        imm_tok = await drv.adapter.mint_reconnect("dev-h3", "evt-h3", "developer")
        await drv.adapter.revoke_reconnect(
            "dev-h3", "evt-h3", role="developer", exclude_token=new_tok, grace_ttl_s=0,  # type: ignore[call-arg]
        )
        assert await drv.adapter.verify_reconnect(imm_tok) is None
        assert await drv.redis.exists(f"darwin:ws_reconnect:{_sha256(imm_tok)}") == 0
        assert await drv.adapter.verify_reconnect(new_tok) == ("dev-h3", "evt-h3", "developer")
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# H4: renew() vs revoke() TOCTOU race + mint() pipeline rollback
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_h4_renew_after_concurrent_revoke_does_not_resurrect_and_mint_failure_rolls_back() -> None:
    """H4: renew(token) racing with revoke(task_id) must NOT resurrect _TOK{dig}; mint() pipeline failure rolls back _BY_TASK{tid} so retry succeeds."""
    drv = PR382DeltaDriver()
    try:
        claims = TaskTokenClaims(
            task_id="task-h4-race",
            event_id="evt-h4-race",
            role="developer",
            workspace_scope="team",
            team_id="team-alpha",
            created_by_email=None,
            expires_at=time.time() + 60,
        )
        tok = await drv.adapter.mint(claims)
        dig = _sha256(tok)

        # Simulate TOCTOU: revoke() runs right after renew() reads _TOK{dig}
        orig_get_hashed = drv.adapter._get_hashed
        revoked_mid_renew = False

        async def _raced_get_hashed(prefix: str, secret: str, *, delete: bool = False):
            nonlocal revoked_mid_renew
            res = await orig_get_hashed(prefix, secret, delete=delete)
            if not revoked_mid_renew and prefix == "darwin:task_token:":
                revoked_mid_renew = True
                await drv.adapter.revoke("task-h4-race")
            return res

        with patch.object(drv.adapter, "_get_hashed", side_effect=_raced_get_hashed):
            await drv.adapter.renew(tok)

        assert await drv.redis.exists(f"darwin:task_token:{dig}") == 0, (
            "renew() resurrected revoked token key _TOK{dig} after concurrent revoke()"
        )
        assert await drv.adapter.verify(tok) is None

        # mint() pipeline failure rolls back _BY_TASK{tid} so retry succeeds without FileExistsError
        claims_rb = TaskTokenClaims(
            task_id="task-h4-rollback",
            event_id="evt-h4-rb",
            role="qe",
            workspace_scope="global",
            team_id=None,
            created_by_email=None,
            expires_at=time.time() + 120,
        )
        orig_pipeline = drv.redis.pipeline

        def _failing_pipeline(*args, **kwargs):
            p = orig_pipeline(*args, **kwargs)
            p.execute = AsyncMock(side_effect=RedisError("pipeline failure"))
            return p

        with (
            patch.object(drv.redis, "pipeline", side_effect=_failing_pipeline),
            pytest.raises(RedisError),
        ):
            await drv.adapter.mint(claims_rb)

        assert await drv.redis.exists("darwin:task_token_by_task:task-h4-rollback") == 0, (
            "mint() failure leaked _BY_TASK lock key"
        )
        tok_retry = await drv.adapter.mint(claims_rb)
        assert await drv.adapter.verify(tok_retry) == claims_rb
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# H5: DARWIN_TASK_TOKEN_MODE fail-closed & Helm validation
# ---------------------------------------------------------------------------


def test_h5_get_task_token_mode_fails_closed_and_helm_rejects_unknown_mode(monkeypatch, caplog) -> None:
    """H5: Unrecognized non-empty DARWIN_TASK_TOKEN_MODE logs ERROR and returns 'enforce'; Helm rejects unrecognized taskTokenMode."""
    monkeypatch.delenv("DARWIN_TASK_TOKEN_MODE", raising=False)
    assert iam_runtime.get_task_token_mode() == "audit"

    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "")
    assert iam_runtime.get_task_token_mode() == "audit"

    for valid in ("off", "audit", "enforce", " ENFORCE "):
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", valid)
        assert iam_runtime.get_task_token_mode() == valid.strip().lower()

    caplog.clear()
    with caplog.at_level(logging.ERROR):
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforced")
        assert iam_runtime.get_task_token_mode() == "enforce"
    assert any(rec.levelno >= logging.ERROR for rec in caplog.records), (
        "Unrecognized DARWIN_TASK_TOKEN_MODE must log at ERROR level"
    )

    proc = _helm_render("iam.taskTokenMode=enforced", template="templates/deployment.yaml")
    assert proc.returncode != 0, "Helm must fail at render time for unrecognized taskTokenMode='enforced'"


# ---------------------------------------------------------------------------
# Priority MEDIUMs: Score-only report cursor & sameNamespaceTrustedProxy
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_medium_report_scan_cap_emits_score_only_cursor_and_advances() -> None:
    """MEDIUM: Hitting 2,500 scan cap on foreign rows emits score-only next_cursor '{l_score}:' (no foreign event_id leaked) and passing it advances past l_score."""
    drv = PR382DeltaDriver()
    try:
        base_ts = 1_700_000_000.0
        async with drv.redis.pipeline(transaction=False) as pipe:
            for i in range(2550):
                eid = f"evt-foreign-{i:04d}"
                score = base_ts + 5000.0 - i
                payload = {
                    "event_id": eid,
                    "markdown": "# Foreign",
                    "service": "foreign-svc",
                    "source": "headhunter",
                    "subject_type": "service",
                    "domain": "complicated",
                    "severity": "warning",
                    "turns": 1,
                    "reason": "foreign",
                    "display_text": "foreign",
                    "closed_at": "2026-12-14T12:00:00",
                    "indexed_at": score,
                    "workspace_scope": "team",
                    "team_id": "beta",
                    "workspace_id": "team:beta",
                }
                pipe.set(f"{drv.bb.REPORT_PREFIX}{eid}", json.dumps(payload), ex=3600)
                pipe.zadd(drv.bb.REPORT_INDEX, {eid: score})
            target_score = base_ts + 100.0
            target_payload = {
                "event_id": "evt-alpha-match",
                "markdown": "# Alpha",
                "service": "alpha-svc",
                "source": "headhunter",
                "subject_type": "service",
                "domain": "complicated",
                "severity": "warning",
                "turns": 1,
                "reason": "alpha",
                "display_text": "alpha",
                "closed_at": "2026-12-14T12:00:00",
                "indexed_at": target_score,
                "workspace_scope": "team",
                "team_id": "alpha",
                "workspace_id": "team:alpha",
            }
            pipe.set(f"{drv.bb.REPORT_PREFIX}evt-alpha-match", json.dumps(target_payload), ex=3600)
            pipe.zadd(drv.bb.REPORT_INDEX, {"evt-alpha-match": target_score})
            await pipe.execute()

        page1 = await drv.bb.list_reports(limit=50, predicate=lambda m: m.get("team_id") == "alpha")
        assert page1["items"] == []
        assert page1["has_more"] is True
        nc = page1["next_cursor"]
        assert isinstance(nc, str) and nc.endswith(":"), (
            f"Expected score-only next_cursor ending with ':', got {nc!r}"
        )
        assert "evt-foreign" not in nc, f"Foreign event_id leaked in next_cursor: {nc!r}"

        # Passing score-only cursor advances cleanly past l_score and finds alpha report
        page2 = await drv.bb.list_reports(limit=50, cursor=nc, predicate=lambda m: m.get("team_id") == "alpha")
        assert [r["event_id"] for r in page2["items"]] == ["evt-alpha-match"]
        assert page2["has_more"] is False
        assert page2["next_cursor"] is None
    finally:
        await drv.close()


def test_medium_helm_same_namespace_trusted_proxy_renders_pod_selector_empty() -> None:
    """MEDIUM: trustedProxy.existingSecret with sameNamespaceTrustedProxy=true renders cleanly with empty allowedNamespaces and includes podSelector: {}."""
    proc = _helm_render(
        "trustedProxy.existingSecret=tp-sec",
        "networkPolicy.brain.sameNamespaceTrustedProxy=true",
        template="templates/networkpolicy-brain.yaml",
    )
    assert proc.returncode == 0, proc.stderr
    np_doc = yaml.safe_load(proc.stdout)
    assert np_doc["kind"] == "NetworkPolicy"
    from_rules = np_doc["spec"]["ingress"][0]["from"]
    assert any(rule == {"podSelector": {}} for rule in from_rules), (
        f"Expected same-namespace podSelector: {{}} ingress rule, got {from_rules}"
    )


# ---------------------------------------------------------------------------
# Round 2 Delta: R2-H1, R2-H1b, M2, M4, M8, L2, CEL
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_r2_h1_revoke_reconnect_grace_srems_from_index_so_renew_does_not_reset_ttl() -> None:
    """R2-H1: revoke_reconnect(..., grace_ttl_s=60) srem's old digest from _REC_AGENT & _REC_EVT so renew_reconnect keeps old TTL <= 60 while renewing new_tok to 3015."""
    drv = PR382DeltaDriver()
    try:
        old_tok = await drv.adapter.mint_reconnect("dev-r2-h1", "evt-r2-h1", "developer")
        new_tok = await drv.adapter.mint_reconnect("dev-r2-h1", "evt-r2-h1", "developer")
        old_dig, new_dig = _sha256(old_tok), _sha256(new_tok)

        await drv.adapter.revoke_reconnect(
            "dev-r2-h1", "evt-r2-h1", role="developer", exclude_token=new_tok, grace_ttl_s=60,
        )

        # Lower new_tok TTL so we can prove renew_reconnect refreshes new_tok back to 3015
        await drv.redis.expire(f"darwin:ws_reconnect:{new_dig}", 100)
        await drv.adapter.renew_reconnect("dev-r2-h1", "evt-r2-h1")

        agent_members = await drv.redis.smembers("darwin:ws_reconnect_by_agent:dev-r2-h1")
        evt_members = await drv.redis.smembers("darwin:ws_reconnect_by_event:evt-r2-h1")
        assert not any(m.startswith(f"{old_dig}:") for m in agent_members), (
            f"R2-H1: old digest must be srem'd from _REC_AGENT during grace rotate, got {agent_members}"
        )
        assert not any(m.startswith(f"{old_dig}:") for m in evt_members), (
            f"R2-H1: old digest must be srem'd from _REC_EVT during grace rotate, got {evt_members}"
        )
        assert any(m.startswith(f"{new_dig}:") for m in agent_members)
        assert any(m.startswith(f"{new_dig}:") for m in evt_members)

        ttl_old = await drv.redis.ttl(f"darwin:ws_reconnect:{old_dig}")
        ttl_new = await drv.redis.ttl(f"darwin:ws_reconnect:{new_dig}")
        assert 0 < ttl_old <= 60, f"R2-H1: renew_reconnect must NOT reset old grace token TTL to 3015, got {ttl_old}"
        assert 3000 <= ttl_new <= 3015, f"R2-H1: new_tok TTL must be renewed to 3015, got {ttl_new}"

        # Old token verifies during grace, then fails after grace expiry/deletion
        assert await drv.adapter.verify_reconnect(old_tok) == ("dev-r2-h1", "evt-r2-h1", "developer")
        await drv.redis.delete(f"darwin:ws_reconnect:{old_dig}")
        assert await drv.adapter.verify_reconnect(old_tok) is None
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r2_h1b_lost_register_ack_retry_with_superseded_token_succeeds_while_peer_ready(monkeypatch) -> None:
    """R2-H1b: When live_peer.ready is True in AgentRegistry, retrying /agent/ws with superseded reconnect_token during 60s grace window MUST succeed (not 4003)."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = PR382DeltaDriver()
    drv.install_runtime_port()
    try:
        from fastapi import WebSocketDisconnect

        evt_doc = MagicMock()
        evt_doc.status = MagicMock(value="active")
        drv.bb.get_event = AsyncMock(return_value=evt_doc)  # type: ignore[method-assign]

        nonce = await drv.adapter.mint_reg_nonce("evt-r2-h1b", "developer")
        ws1 = FakeAgentWS([
            {
                "type": "register",
                "agent_id": "dev-r2-h1b",
                "role": "developer",
                "cli": "claude",
                "model": "claude-sonnet-5",
                "ephemeral": True,
                "pod_name": "pod-r2-h1b",
                "event_id": "evt-r2-h1b",
                "reg_nonce": nonce,
            },
        ])
        await agent_websocket_handler(
            ws1, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        r1 = next(m for m in ws1.sent if m.get("type") == "register_ack")["reconnect_token"]

        # ws2 reconnects with r1 (rotating r1 -> r2 with grace_ttl_s=60) and stays live & ready in registry
        ws2_ack = asyncio.Event()
        ws2_release = asyncio.Event()
        ws2_reg_sent = False

        async def _ws2_recv():
            nonlocal ws2_reg_sent
            if not ws2_reg_sent:
                ws2_reg_sent = True
                return {
                    "type": "register",
                    "agent_id": "dev-r2-h1b",
                    "role": "developer",
                    "cli": "claude",
                    "model": "claude-sonnet-5",
                    "ephemeral": True,
                    "pod_name": "pod-r2-h1b",
                    "event_id": "evt-r2-h1b",
                    "reconnect_token": r1,
                }
            await ws2_release.wait()
            raise WebSocketDisconnect()

        ws2 = FakeAgentWS()
        ws2.receive_json = AsyncMock(side_effect=_ws2_recv)
        orig_ws2_send = ws2.send_json

        async def _ws2_send(payload: dict) -> None:
            await orig_ws2_send(payload)
            if payload.get("type") == "register_ack":
                ws2_ack.set()

        ws2.send_json = AsyncMock(side_effect=_ws2_send)  # type: ignore[method-assign]
        t2 = asyncio.create_task(
            agent_websocket_handler(
                ws2, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            ),
        )
        try:
            await asyncio.wait_for(ws2_ack.wait(), timeout=2.0)
            live_peer = await drv.registry.get_by_id("dev-r2-h1b", include_pending=True)
            assert live_peer is not None and live_peer.ready is True

            # ws3 retries with r1 (simulating lost register_ack for r2 while ws2 still ready)
            ws3 = FakeAgentWS([
                {
                    "type": "register",
                    "agent_id": "dev-r2-h1b",
                    "role": "developer",
                    "cli": "claude",
                    "model": "claude-sonnet-5",
                    "ephemeral": True,
                    "pod_name": "pod-r2-h1b",
                    "event_id": "evt-r2-h1b",
                    "reconnect_token": r1,
                },
            ])
            await agent_websocket_handler(
                ws3, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            )

            assert not any(code == 4003 for code, _ in ws3.closes), (
                f"R2-H1b: retry with grace-window r1 must succeed even when live_peer.ready=True, got closes={ws3.closes}"
            )
            assert any(m.get("type") == "register_ack" and m.get("reconnect_token") for m in ws3.sent)
        finally:
            ws2_release.set()
            await t2
    finally:
        await drv.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("exc_pair", [
    (asyncio.TimeoutError("t1"), asyncio.TimeoutError("t2")),
    (SpawnFailed("s1"), SpawnFailed("s2")),
])
async def test_m2_ensure_agent_cleans_up_nonce_secrets_on_spawn_and_retry_failure(exc_pair) -> None:
    """M2: EphemeralProvisioner.ensure_agent calls delete_event_secrets(event_id) in BOTH first-spawn and retry except branches."""
    drv = PR382DeltaDriver()
    try:
        secret_port = MagicMock()
        secret_port.delete_event_secrets = AsyncMock()
        prov = EphemeralProvisioner(
            registry=drv.registry,
            event_listener_url="http://tekton-el.darwin.svc:8080",
            deadline_sec=5.0,
            poll_interval_sec=0.05,
            stall_timeout_sec=2.0,
            token_port=drv.adapter,
            nonce_secret_port=secret_port,
        )
        with (
            patch.object(prov, "_spawn", AsyncMock()),
            patch.object(prov, "_wait_for_registration", AsyncMock(side_effect=list(exc_pair))),
            patch.object(prov, "_cancel_taskrun", AsyncMock()),
            patch("src.agents.ephemeral_provisioner.asyncio.sleep", AsyncMock()),
        ):
            res = await prov.ensure_agent("evt-m2-cleanup", role="developer")

        assert res == INFRA_SENTINEL
        assert secret_port.delete_event_secrets.await_count >= 2, (
            f"M2: expected delete_event_secrets called on both attempt 1 and retry failure, got {secret_port.delete_event_secrets.await_count}"
        )
        secret_port.delete_event_secrets.assert_any_await("evt-m2-cleanup")
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_m4_trigger_taskrun_without_nonce_secret_port_enforce_raises_and_audit_warns(monkeypatch, caplog) -> None:
    """M4: _trigger_taskrun with token_port set and nonce_secret_port=None raises RuntimeError in enforce mode and logs WARNING in audit mode."""
    drv = PR382DeltaDriver()
    drv.install_runtime_port()
    try:
        prov = EphemeralProvisioner(
            registry=drv.registry,
            event_listener_url="http://tekton-el.darwin.svc:8080",
            token_port=drv.adapter,
            nonce_secret_port=None,
        )

        mock_client = AsyncMock()
        mock_resp = MagicMock(status_code=202)
        mock_resp.raise_for_status = MagicMock()
        mock_client.post = AsyncMock(return_value=mock_resp)
        mock_cm = MagicMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cm.__aexit__ = AsyncMock(return_value=False)

        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        with (
            patch("src.agents.ephemeral_provisioner.httpx.AsyncClient", return_value=mock_cm),
            pytest.raises(RuntimeError),
        ):
            await prov._trigger_taskrun("evt-m4-enf", roster="single", role="developer")
        mock_client.post.assert_not_awaited()

        caplog.clear()
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "audit")
        with (
            caplog.at_level(logging.WARNING),
            patch("src.agents.ephemeral_provisioner.httpx.AsyncClient", return_value=mock_cm),
        ):
            await prov._trigger_taskrun("evt-m4-aud", roster="single", role="developer")
        assert any(rec.levelno >= logging.WARNING for rec in caplog.records), (
            "M4: expected WARNING log when nonce_secret_port is None in audit mode"
        )
        mock_client.post.assert_awaited_once()
        assert mock_client.post.call_args.kwargs["json"]["nonce_secret_name"] == "darwin-reg-nonce-none"
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_m8_and_l2_port_revoke_reconnect_signature_and_cancelled_error_mint_rollback() -> None:
    """M8 & L2: TaskTokenPort.revoke_reconnect accepts grace_ttl_s; mint() rolls back _BY_TASK on asyncio.CancelledError."""
    from src.iam.ports_task_token import TaskTokenPort

    sig = inspect.signature(TaskTokenPort.revoke_reconnect)
    assert "grace_ttl_s" in sig.parameters, (
        f"M8: TaskTokenPort.revoke_reconnect must declare grace_ttl_s, got {list(sig.parameters)}"
    )
    assert sig.parameters["grace_ttl_s"].default == 0

    drv = PR382DeltaDriver()
    try:
        claims = TaskTokenClaims(
            task_id="task-l2-cancel",
            event_id="evt-l2-cancel",
            role="developer",
            workspace_scope="global",
            team_id=None,
            created_by_email=None,
            expires_at=time.time() + 120,
        )
        orig_pipeline = drv.redis.pipeline

        def _cancelled_pipeline(*args, **kwargs):
            p = orig_pipeline(*args, **kwargs)
            p.execute = AsyncMock(side_effect=asyncio.CancelledError())
            return p

        with (
            patch.object(drv.redis, "pipeline", side_effect=_cancelled_pipeline),
            pytest.raises(asyncio.CancelledError),
        ):
            await drv.adapter.mint(claims)

        assert await drv.redis.exists("darwin:task_token_by_task:task-l2-cancel") == 0, (
            "L2: mint() leaked _BY_TASK key on asyncio.CancelledError"
        )
        tok = await drv.adapter.mint(claims)
        assert await drv.adapter.verify(tok) == claims
    finally:
        await drv.close()


def test_cel_eventlistener_filters_validate_nonce_secret_name() -> None:
    """CEL: Single & squad EventListener CEL filters validate body.nonce_secret_name.matches('^darwin-reg-nonce-[a-z0-9-]+$')."""
    proc = _helm_render("ephemeralAgents.enabled=true", template="templates/tekton-eventlistener.yaml")
    assert proc.returncode == 0, proc.stderr
    docs = [d for d in yaml.safe_load_all(proc.stdout) if isinstance(d, dict)]
    el = next(d for d in docs if d.get("kind") == "EventListener")
    triggers = {t["name"]: t for t in el["spec"]["triggers"]}
    expected_expr = "body.nonce_secret_name.matches('^darwin-reg-nonce-[a-z0-9-]+$')"
    for trig_name in ("spawn-squad-agent", "spawn-ephemeral-agent"):
        cel_params = {p["name"]: p["value"] for p in triggers[trig_name]["interceptors"][0]["params"]}
        assert expected_expr in cel_params["filter"], (
            f"CEL: {trig_name} filter missing {expected_expr!r}: {cel_params['filter']!r}"
        )


# ---------------------------------------------------------------------------
# Round 3 Delta: R3-H1, R3-T1, R3-T2, R3-M2, R3-M4
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_r3_h1_t1_grace_index_sweep_and_hard_deletion() -> None:
    """R3-H1 / R3-T1: grace tokens tracked in _REC_GA/_REC_GE (not _REC_AGENT/_REC_EVT), renew_reconnect preserves grace TTLs, and both revoke_reconnect(grace_ttl_s=0) & revoke_event() hard-delete grace tokens."""
    drv = PR382DeltaDriver()
    try:
        # Part A: revoke_reconnect(..., grace_ttl_s=0) hard-deletes grace tokens via _REC_GA / _REC_GE
        old_a = await drv.adapter.mint_reconnect("dev-r3-t1a", "evt-r3-t1a", "developer")
        new_a = await drv.adapter.mint_reconnect("dev-r3-t1a", "evt-r3-t1a", "developer")
        old_a_dig, new_a_dig = _sha256(old_a), _sha256(new_a)

        await drv.adapter.revoke_reconnect(
            "dev-r3-t1a", "evt-r3-t1a", role="developer", exclude_token=new_a, grace_ttl_s=60,
        )

        rec_agent_a = await drv.redis.smembers("darwin:ws_reconnect_by_agent:dev-r3-t1a")
        rec_evt_a = await drv.redis.smembers("darwin:ws_reconnect_by_event:evt-r3-t1a")
        grace_agent_a = await drv.redis.smembers("darwin:ws_reconnect_grace_by_agent:dev-r3-t1a")
        grace_evt_a = await drv.redis.smembers("darwin:ws_reconnect_grace_by_event:evt-r3-t1a")
        assert not any(m == old_a_dig or m.startswith(f"{old_a_dig}:") for m in rec_agent_a)
        assert not any(m == old_a_dig or m.startswith(f"{old_a_dig}:") for m in rec_evt_a)
        assert any(m == old_a_dig or m.startswith(f"{old_a_dig}:") for m in grace_agent_a), (
            f"R3-T1: grace digest missing from _REC_GA: {grace_agent_a}"
        )
        assert any(m == old_a_dig or m.startswith(f"{old_a_dig}:") for m in grace_evt_a), (
            f"R3-T1: grace digest missing from _REC_GE: {grace_evt_a}"
        )

        # Lower new_a + grace index TTLs, then renew_reconnect() must refresh new_a to 3015 without extending grace TTLs
        await drv.redis.expire(f"darwin:ws_reconnect:{new_a_dig}", 100)
        await drv.redis.expire("darwin:ws_reconnect_grace_by_agent:dev-r3-t1a", 45)
        await drv.redis.expire("darwin:ws_reconnect_grace_by_event:evt-r3-t1a", 45)
        await drv.adapter.renew_reconnect("dev-r3-t1a", "evt-r3-t1a")

        assert 3000 <= await drv.redis.ttl(f"darwin:ws_reconnect:{new_a_dig}") <= 3015
        assert 0 < await drv.redis.ttl(f"darwin:ws_reconnect:{old_a_dig}") <= 60
        assert 0 < await drv.redis.ttl("darwin:ws_reconnect_grace_by_agent:dev-r3-t1a") <= 60
        assert 0 < await drv.redis.ttl("darwin:ws_reconnect_grace_by_event:evt-r3-t1a") <= 60

        await drv.adapter.revoke_reconnect(
            "dev-r3-t1a", "evt-r3-t1a", role="developer", exclude_token=new_a, grace_ttl_s=0,
        )
        assert await drv.redis.exists(f"darwin:ws_reconnect:{old_a_dig}") == 0, (
            "R3-T1: revoke_reconnect(..., grace_ttl_s=0) failed to hard-delete grace token"
        )
        assert await drv.adapter.verify_reconnect(old_a) is None
        assert not any(
            m == old_a_dig or m.startswith(f"{old_a_dig}:")
            for m in await drv.redis.smembers("darwin:ws_reconnect_grace_by_agent:dev-r3-t1a")
        )
        assert not any(
            m == old_a_dig or m.startswith(f"{old_a_dig}:")
            for m in await drv.redis.smembers("darwin:ws_reconnect_grace_by_event:evt-r3-t1a")
        )
        assert await drv.adapter.verify_reconnect(new_a) == ("dev-r3-t1a", "evt-r3-t1a", "developer")

        # Part B: revoke_event(event_id) hard-deletes both active and grace tokens + clears _REC_GA/_REC_GE
        old_b = await drv.adapter.mint_reconnect("dev-r3-t1b", "evt-r3-t1b", "developer")
        new_b = await drv.adapter.mint_reconnect("dev-r3-t1b", "evt-r3-t1b", "developer")
        old_b_dig, new_b_dig = _sha256(old_b), _sha256(new_b)
        await drv.adapter.revoke_reconnect(
            "dev-r3-t1b", "evt-r3-t1b", role="developer", exclude_token=new_b, grace_ttl_s=60,
        )
        await drv.adapter.revoke_event("evt-r3-t1b")

        assert await drv.redis.exists(f"darwin:ws_reconnect:{old_b_dig}") == 0, (
            "R3-T1: revoke_event() failed to hard-delete grace token"
        )
        assert await drv.redis.exists(f"darwin:ws_reconnect:{new_b_dig}") == 0
        assert await drv.adapter.verify_reconnect(old_b) is None
        assert await drv.adapter.verify_reconnect(new_b) is None
        assert await drv.redis.smembers("darwin:ws_reconnect_grace_by_agent:dev-r3-t1b") == set()
        assert await drv.redis.smembers("darwin:ws_reconnect_grace_by_event:evt-r3-t1b") == set()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r3_h1_t2_m2_single_use_grace_consumption_and_concurrent_ws_replay(monkeypatch) -> None:
    """R3-H1 / R3-T2 / R3-M2: verify_reconnect(consume_grace=True) atomically consumes grace tokens (not active tokens), concurrent WS replay closes 4003, _RECONNECT_ROTATION_SEQ & TypeError fallback ladder removed."""
    from fastapi import WebSocketDisconnect
    from src.agents import agent_ws_handler as ws_mod

    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = PR382DeltaDriver()
    drv.install_runtime_port()
    try:
        # 1. R3-M2: _RECONNECT_ROTATION_SEQ and _revoke_reconnect TypeError fallback ladder must be gone
        assert not hasattr(ws_mod, "_RECONNECT_ROTATION_SEQ"), (
            "R3-M2: _RECONNECT_ROTATION_SEQ process-local state must be removed"
        )
        legacy_calls: list[tuple[str, str]] = []

        class _LegacyNoKwargsPort:
            async def revoke_reconnect(self, agent_id: str, event_id: str) -> None:
                legacy_calls.append((agent_id, event_id))

        await ws_mod._revoke_reconnect(
            _LegacyNoKwargsPort(), "dev-m2", "evt-m2", role="developer", exclude_token="tok-x", grace_ttl_s=0,  # type: ignore[arg-type]
        )
        assert legacy_calls == [], (
            f"R3-M2: _revoke_reconnect still fell back via TypeError ladder: {legacy_calls}"
        )

        # 2. Direct adapter: single-use grace consumption (sequential & concurrent gather) + non-grace active preservation
        old_tok = await drv.adapter.mint_reconnect("dev-r3-t2", "evt-r3-t2", "developer")
        new_tok = await drv.adapter.mint_reconnect("dev-r3-t2", "evt-r3-t2", "developer")
        old_dig = _sha256(old_tok)
        await drv.adapter.revoke_reconnect(
            "dev-r3-t2", "evt-r3-t2", role="developer", exclude_token=new_tok, grace_ttl_s=60,
        )

        first = await drv.adapter.verify_reconnect(old_tok, consume_grace=True)
        assert first == ("dev-r3-t2", "evt-r3-t2", "developer")
        assert await drv.redis.exists(f"darwin:ws_reconnect:{old_dig}") == 0
        assert not any(
            m == old_dig or m.startswith(f"{old_dig}:")
            for m in await drv.redis.smembers("darwin:ws_reconnect_grace_by_agent:dev-r3-t2")
        )
        assert not any(
            m == old_dig or m.startswith(f"{old_dig}:")
            for m in await drv.redis.smembers("darwin:ws_reconnect_grace_by_event:evt-r3-t2")
        )
        assert await drv.adapter.verify_reconnect(old_tok, consume_grace=True) is None
        assert await drv.adapter.verify_reconnect(old_tok, consume_grace=False) is None

        # Active token is NOT consumed when consume_grace=True
        assert await drv.adapter.verify_reconnect(new_tok, consume_grace=True) == ("dev-r3-t2", "evt-r3-t2", "developer")
        assert await drv.adapter.verify_reconnect(new_tok, consume_grace=True) == ("dev-r3-t2", "evt-r3-t2", "developer")

        # Concurrent adapter gather on a grace token: strictly 1 winner
        conc_old = await drv.adapter.mint_reconnect("dev-r3-t2", "evt-r3-t2", "developer")
        conc_new = await drv.adapter.mint_reconnect("dev-r3-t2", "evt-r3-t2", "developer")
        await drv.adapter.revoke_reconnect(
            "dev-r3-t2", "evt-r3-t2", role="developer", exclude_token=conc_new, grace_ttl_s=60,
        )
        gather_results = await asyncio.gather(
            *(drv.adapter.verify_reconnect(conc_old, consume_grace=True) for _ in range(5)),
        )
        winners = [r for r in gather_results if r is not None]
        assert winners == [("dev-r3-t2", "evt-r3-t2", "developer")], (
            f"R3-T2: concurrent consume_grace=True must have exactly 1 winner, got {gather_results}"
        )

        # 3. WS handler: lost-ack duplicate reconnect succeeds once, 2nd sequential AND concurrent replays close 4003
        evt_doc = MagicMock()
        evt_doc.status = MagicMock(value="active")
        drv.bb.get_event = AsyncMock(return_value=evt_doc)  # type: ignore[method-assign]

        nonce = await drv.adapter.mint_reg_nonce("evt-r3-ws", "developer")
        ws1 = FakeAgentWS([{
            "type": "register", "agent_id": "dev-r3-ws", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
            "pod_name": "pod-r3-ws", "event_id": "evt-r3-ws", "reg_nonce": nonce,
        }])
        await agent_websocket_handler(
            ws1, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        r1 = next(m for m in ws1.sent if m.get("type") == "register_ack")["reconnect_token"]

        async def _live_reconnect(rec_tok: str):
            ack_ev = asyncio.Event()
            rel_ev = asyncio.Event()
            sent_flag = False

            async def _recv():
                nonlocal sent_flag
                if not sent_flag:
                    sent_flag = True
                    return {
                        "type": "register", "agent_id": "dev-r3-ws", "role": "developer",
                        "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
                        "pod_name": "pod-r3-ws", "event_id": "evt-r3-ws", "reconnect_token": rec_tok,
                    }
                await rel_ev.wait()
                raise WebSocketDisconnect()

            ws = FakeAgentWS()
            ws.receive_json = AsyncMock(side_effect=_recv)
            orig_send = ws.send_json

            async def _send(payload: dict) -> None:
                await orig_send(payload)
                if payload.get("type") == "register_ack":
                    ack_ev.set()

            ws.send_json = AsyncMock(side_effect=_send)  # type: ignore[method-assign]
            task = asyncio.create_task(
                agent_websocket_handler(
                    ws, drv.registry, drv.bridge,  # type: ignore[arg-type]
                    blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
                ),
            )
            await asyncio.wait_for(ack_ev.wait(), timeout=2.0)
            r_next = next(m for m in ws.sent if m.get("type") == "register_ack")["reconnect_token"]
            return ws, rel_ev, task, r_next

        ws2, ws2_rel, t2, r2 = await _live_reconnect(r1)
        try:
            # First grace retry with r1 succeeds and consumes r1
            ws3 = FakeAgentWS([{
                "type": "register", "agent_id": "dev-r3-ws", "role": "developer",
                "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
                "pod_name": "pod-r3-ws", "event_id": "evt-r3-ws", "reconnect_token": r1,
            }])
            await agent_websocket_handler(
                ws3, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            )
            assert any(m.get("type") == "register_ack" and m.get("reconnect_token") for m in ws3.sent)
            assert not any(c == 4003 for c, _ in ws3.closes)

            # Second sequential replay with already-consumed r1 MUST close 4003
            ws4 = FakeAgentWS([{
                "type": "register", "agent_id": "dev-r3-ws", "role": "developer",
                "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
                "pod_name": "pod-r3-ws", "event_id": "evt-r3-ws", "reconnect_token": r1,
            }])
            await agent_websocket_handler(
                ws4, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            )
            assert any(c == 4003 for c, _ in ws4.closes), (
                f"R3-T2: sequential replay of consumed grace token must close 4003, got {ws4.closes}"
            )
        finally:
            ws2_rel.set()
            await t2

        # Concurrent WS replay on a fresh grace token r5 -> r6: strictly 1 ack, 3 close 4003
        n2 = await drv.adapter.mint_reg_nonce("evt-r3-ws", "developer")
        ws5_init = FakeAgentWS([{
            "type": "register", "agent_id": "dev-r3-ws", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
            "pod_name": "pod-r3-ws", "event_id": "evt-r3-ws", "reg_nonce": n2,
        }])
        await agent_websocket_handler(
            ws5_init, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        r5 = next(m for m in ws5_init.sent if m.get("type") == "register_ack")["reconnect_token"]

        ws6, ws6_rel, t6, _r6 = await _live_reconnect(r5)
        try:
            replay_sockets = [
                FakeAgentWS([{
                    "type": "register", "agent_id": "dev-r3-ws", "role": "developer",
                    "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
                    "pod_name": "pod-r3-ws", "event_id": "evt-r3-ws", "reconnect_token": r5,
                }])
                for _ in range(4)
            ]
            await asyncio.gather(*(
                agent_websocket_handler(
                    w, drv.registry, drv.bridge,  # type: ignore[arg-type]
                    blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
                )
                for w in replay_sockets
            ))
            ack_count = sum(1 for w in replay_sockets if any(m.get("type") == "register_ack" for m in w.sent))
            close_4003_count = sum(1 for w in replay_sockets if any(c == 4003 for c, _ in w.closes))
            assert ack_count == 1 and close_4003_count == 3, (
                f"R3-T2: concurrent WS grace replay expected 1 ack + 3 closes(4003), got acks={ack_count}, 4003s={close_4003_count}"
            )
        finally:
            ws6_rel.set()
            await t6
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r3_h1_fail_closed_pod_name_poison_and_closed_event_non_ephemeral(monkeypatch) -> None:
    """R3-H1: record_poisoned_pod rejects empty/omitted pod_name on poisoned events (allowing pod-b); closed events terminate non-ephemeral non-sweep agents with 1000."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = PR382DeltaDriver()
    drv.install_runtime_port()
    try:
        # Subtest A: mark_agent_poisoned records pod-a; empty/omitted pod_name fails closed (allowing pod-b)
        await drv.registry.register(
            "dev-pois-a", "developer", MagicMock(), [], "claude", "claude-sonnet-5",
            ephemeral=True, event_id="evt-r3-pois", pod_name="pod-a",
        )
        await drv.registry.mark_agent_poisoned("dev-pois-a")
        assert await drv.registry.is_pod_poisoned("evt-r3-pois", "pod-a") is True
        assert await drv.registry.is_pod_poisoned("evt-r3-pois", "") is True, (
            "R3-H1: is_pod_poisoned(event_id, '') must fail closed once any pod on event_id is poisoned"
        )
        assert await drv.registry.is_pod_poisoned("evt-r3-pois", "pod-b") is False

        open_evt = MagicMock()
        open_evt.status = MagicMock(value="active")
        drv.bb.get_event = AsyncMock(return_value=open_evt)  # type: ignore[method-assign]

        for bad_idx, pod_frame in enumerate(({}, {"pod_name": ""})):
            nonce_bad = await drv.adapter.mint_reg_nonce("evt-r3-pois", "developer")
            ws_bad = FakeAgentWS([{
                "type": "register", "agent_id": f"dev-pois-{bad_idx}", "role": "developer",
                "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
                "event_id": "evt-r3-pois", "reg_nonce": nonce_bad, **pod_frame,
            }])
            await agent_websocket_handler(
                ws_bad, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            )
            assert any(c == 4003 for c, _ in ws_bad.closes), (
                f"R3-H1: omitted/empty pod_name on poisoned event must close 4003, got {ws_bad.closes}"
            )
            assert not any(m.get("type") == "register_ack" for m in ws_bad.sent)

        nonce_ok = await drv.adapter.mint_reg_nonce("evt-r3-pois", "developer")
        ws_ok = FakeAgentWS([{
            "type": "register", "agent_id": "dev-pois-ok", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
            "pod_name": "pod-b", "event_id": "evt-r3-pois", "reg_nonce": nonce_ok,
        }])
        await agent_websocket_handler(
            ws_ok, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        assert any(m.get("type") == "register_ack" and m.get("reconnect_token") for m in ws_ok.sent)
        assert not any(c == 4003 for c, _ in ws_ok.closes)

        # Subtest B: closed event with ephemeral=False (and non-nw-sweep- event_id) MUST terminate (1000) without minting reconnect token
        closed_evt = MagicMock()
        closed_evt.status = MagicMock(value="closed")
        drv.bb.get_event = AsyncMock(return_value=closed_evt)  # type: ignore[method-assign]

        nonce_closed = await drv.adapter.mint_reg_nonce("evt-r3-closed", "developer")
        ws_closed = FakeAgentWS([{
            "type": "register", "agent_id": "dev-closed-nonephem", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": False,
            "pod_name": "pod-c", "event_id": "evt-r3-closed", "reg_nonce": nonce_closed,
        }])
        await agent_websocket_handler(
            ws_closed, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        assert any(m.get("type") == "terminate" for m in ws_closed.sent), (
            f"R3-H1: closed event with ephemeral=False must send terminate, got {ws_closed.sent}"
        )
        assert any(c == 1000 for c, _ in ws_closed.closes), (
            f"R3-H1: closed event with ephemeral=False must close 1000, got {ws_closed.closes}"
        )
        assert not any(m.get("type") == "register_ack" for m in ws_closed.sent)
        assert await drv.redis.smembers("darwin:ws_reconnect_by_agent:dev-closed-nonephem") == set()
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r3_m4_trigger_taskrun_fails_before_minting_reg_nonce_when_secret_port_missing(monkeypatch) -> None:
    """R3-M4: When nonce_secret_port is None in enforce mode, _trigger_taskrun fails before calling token_port.mint_reg_nonce."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = PR382DeltaDriver()
    try:
        spy_token_port = MagicMock()
        spy_token_port.mint_reg_nonce = AsyncMock(return_value="should-not-mint")
        prov = EphemeralProvisioner(
            registry=drv.registry,
            event_listener_url="http://tekton-el.darwin.svc:8080",
            token_port=spy_token_port,
            nonce_secret_port=None,
        )
        with pytest.raises(RuntimeError, match="nonce_secret_port"):
            await prov._trigger_taskrun("evt-r3-m4", "developer", None)
        assert spy_token_port.mint_reg_nonce.await_count == 0, (
            f"R3-M4: mint_reg_nonce called before nonce_secret_port guard ({spy_token_port.mint_reg_nonce.await_count} calls)"
        )
    finally:
        await drv.close()


# ---------------------------------------------------------------------------
# Round 4 Delta: R4-H1 (including F1b), R4-M4
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_r4_h1_grace_token_survives_pre_commit_aborts_and_consumes_on_commit(monkeypatch) -> None:
    """R4-H1: Grace token MUST survive pre-commit aborts (get_event 1013, mint_reconnect 1013, send_json RuntimeError) and only be consumed on commit."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = PR382DeltaDriver()
    drv.install_runtime_port()
    try:
        open_evt = MagicMock()
        open_evt.status = MagicMock(value="active")
        drv.bb.get_event = AsyncMock(return_value=open_evt)  # type: ignore[method-assign]

        n1 = await drv.adapter.mint_reg_nonce("evt-r4-h1", "developer")
        ws0 = FakeAgentWS([{
            "type": "register", "agent_id": "dev-r4-h1", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
            "pod_name": "pod-r4-h1", "event_id": "evt-r4-h1", "reg_nonce": n1,
        }])
        await agent_websocket_handler(
            ws0, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        r1 = next(m for m in ws0.sent if m.get("type") == "register_ack")["reconnect_token"]

        # Rotate r1 -> r2 so r1 sits in 60s grace (_REC_GA / _REC_GE)
        ws_rot = FakeAgentWS([{
            "type": "register", "agent_id": "dev-r4-h1", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
            "pod_name": "pod-r4-h1", "event_id": "evt-r4-h1", "reconnect_token": r1,
        }])
        await agent_websocket_handler(
            ws_rot, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        assert await drv.adapter.verify_reconnect(r1) == ("dev-r4-h1", "evt-r4-h1", "developer")

        # Abort path A: get_event transient RedisError -> 1013, grace token r1 intact
        with patch.object(drv.bb, "get_event", AsyncMock(side_effect=RedisError("transient"))):
            ws_a = FakeAgentWS([{
                "type": "register", "agent_id": "dev-r4-h1", "role": "developer",
                "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
                "pod_name": "pod-r4-h1", "event_id": "evt-r4-h1", "reconnect_token": r1,
            }])
            await agent_websocket_handler(
                ws_a, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            )
        assert any(c == 1013 for c, _ in ws_a.closes), f"R4-H1 path A expected 1013 close, got {ws_a.closes}"
        assert await drv.adapter.verify_reconnect(r1) == ("dev-r4-h1", "evt-r4-h1", "developer"), (
            "R4-H1 path A: grace token r1 was destroyed on get_event 1013 abort"
        )

        # Abort path B: mint_reconnect raises RedisError -> 1013, grace token r1 intact
        with patch.object(drv.adapter, "mint_reconnect", AsyncMock(side_effect=RedisError("mint fail"))):
            ws_b = FakeAgentWS([{
                "type": "register", "agent_id": "dev-r4-h1", "role": "developer",
                "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
                "pod_name": "pod-r4-h1", "event_id": "evt-r4-h1", "reconnect_token": r1,
            }])
            await agent_websocket_handler(
                ws_b, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            )
        assert any(c == 1013 for c, _ in ws_b.closes), f"R4-H1 path B expected 1013 close, got {ws_b.closes}"
        assert await drv.adapter.verify_reconnect(r1) == ("dev-r4-h1", "evt-r4-h1", "developer"), (
            "R4-H1 path B: grace token r1 was destroyed on mint_reconnect 1013 abort"
        )

        # Abort path C: websocket.send_json raises RuntimeError on register_ack -> minted new_rec revoked, r1 intact
        orig_mint = drv.adapter.mint_reconnect
        minted_c: list[str] = []

        async def _spy_mint(agent_id: str, event_id: str, role: str) -> str:
            tok = await orig_mint(agent_id, event_id, role)
            minted_c.append(tok)
            return tok

        ws_c = FakeAgentWS([{
            "type": "register", "agent_id": "dev-r4-h1", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
            "pod_name": "pod-r4-h1", "event_id": "evt-r4-h1", "reconnect_token": r1,
        }])

        async def _drop_on_ack(payload: dict) -> None:
            if payload.get("type") == "register_ack":
                raise RuntimeError("socket drop")
            ws_c.sent.append(dict(payload))

        ws_c.send_json = AsyncMock(side_effect=_drop_on_ack)  # type: ignore[method-assign]
        with patch.object(drv.adapter, "mint_reconnect", side_effect=_spy_mint):
            await agent_websocket_handler(
                ws_c, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            )
        assert not any(m.get("type") == "register_ack" for m in ws_c.sent)
        assert len(minted_c) == 1
        assert await drv.adapter.verify_reconnect(minted_c[0]) is None, (
            "R4-H1 path C: minted reconnect token was not revoked after send_json abort"
        )
        assert await drv.adapter.verify_reconnect(r1) == ("dev-r4-h1", "evt-r4-h1", "developer"), (
            "R4-H1 path C: grace token r1 was destroyed on send_json abort"
        )

        # Commit path: normal reconnect with r1 succeeds and consumes r1; follow-up replay closes 4003
        ws_ok = FakeAgentWS([{
            "type": "register", "agent_id": "dev-r4-h1", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
            "pod_name": "pod-r4-h1", "event_id": "evt-r4-h1", "reconnect_token": r1,
        }])
        await agent_websocket_handler(
            ws_ok, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        assert any(m.get("type") == "register_ack" and m.get("reconnect_token") for m in ws_ok.sent)
        assert not any(c in (1013, 4003) for c, _ in ws_ok.closes)
        assert await drv.adapter.verify_reconnect(r1) is None, (
            "R4-H1 commit path: grace token r1 must be consumed on successful commit"
        )

        ws_replay = FakeAgentWS([{
            "type": "register", "agent_id": "dev-r4-h1", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
            "pod_name": "pod-r4-h1", "event_id": "evt-r4-h1", "reconnect_token": r1,
        }])
        await agent_websocket_handler(
            ws_replay, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        assert any(c == 4003 for c, _ in ws_replay.closes)
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r4_h1_f1b_post_getdel_grace_index_cleanup_failure_is_best_effort() -> None:
    """R4-H1 F1b: When post-GETDEL SREM index cleanup raises RedisError, verify_reconnect(consume_grace=True) returns verified tuple cleanly and r1 is gone."""
    drv = PR382DeltaDriver()
    try:
        r1 = await drv.adapter.mint_reconnect("dev-r4-f1b", "evt-r4-f1b", "developer")
        r2 = await drv.adapter.mint_reconnect("dev-r4-f1b", "evt-r4-f1b", "developer")
        await drv.adapter.revoke_reconnect(
            "dev-r4-f1b", "evt-r4-f1b", role="developer", exclude_token=r2, grace_ttl_s=60,
        )

        orig_pipeline = drv.redis.pipeline

        def _failing_cleanup_pipeline(*args, **kwargs):
            pipe = orig_pipeline(*args, **kwargs)
            pipe.execute = AsyncMock(side_effect=RedisError("srem fail"))
            return pipe

        with patch.object(drv.redis, "pipeline", side_effect=_failing_cleanup_pipeline):
            res = await drv.adapter.verify_reconnect(r1, consume_grace=True)

        assert res == ("dev-r4-f1b", "evt-r4-f1b", "developer")
        assert await drv.adapter.verify_reconnect(r1) is None
    finally:
        await drv.close()


@pytest.mark.asyncio
async def test_r4_m4_deterministic_grace_interleaving_and_ws_guard_edges(monkeypatch) -> None:
    """R4-M4: Deterministic 2-socket grace lock interleaving grants 1 ack + 4003; missing, nw-sweep-, and empty-pod poisoned guards behave strictly."""
    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
    drv = PR382DeltaDriver()
    drv.install_runtime_port()
    try:
        open_evt = MagicMock()
        open_evt.status = MagicMock(value="active")
        drv.bb.get_event = AsyncMock(return_value=open_evt)  # type: ignore[method-assign]

        n1 = await drv.adapter.mint_reg_nonce("evt-r4-m4", "developer")
        ws0 = FakeAgentWS([{
            "type": "register", "agent_id": "dev-r4-m4", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
            "pod_name": "pod-r4-m4", "event_id": "evt-r4-m4", "reg_nonce": n1,
        }])
        await agent_websocket_handler(
            ws0, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        r1 = next(m for m in ws0.sent if m.get("type") == "register_ack")["reconnect_token"]

        ws_rot = FakeAgentWS([{
            "type": "register", "agent_id": "dev-r4-m4", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
            "pod_name": "pod-r4-m4", "event_id": "evt-r4-m4", "reconnect_token": r1,
        }])
        await agent_websocket_handler(
            ws_rot, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )

        # Deterministic 2-socket grace lock interleaving
        ws1_in_ack = asyncio.Event()
        release_ws1_ack = asyncio.Event()
        ws1 = FakeAgentWS([{
            "type": "register", "agent_id": "dev-r4-m4", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
            "pod_name": "pod-r4-m4", "event_id": "evt-r4-m4", "reconnect_token": r1,
        }])
        orig_ws1_send = ws1.send_json

        async def _ws1_send(payload: dict) -> None:
            if payload.get("type") == "register_ack":
                ws1_in_ack.set()
                await release_ws1_ack.wait()
            await orig_ws1_send(payload)

        ws1.send_json = AsyncMock(side_effect=_ws1_send)  # type: ignore[method-assign]

        ws2 = FakeAgentWS([{
            "type": "register", "agent_id": "dev-r4-m4", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
            "pod_name": "pod-r4-m4", "event_id": "evt-r4-m4", "reconnect_token": r1,
        }])
        t1 = asyncio.create_task(
            agent_websocket_handler(
                ws1, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            ),
        )
        t2 = None
        try:
            await asyncio.wait_for(ws1_in_ack.wait(), timeout=2.0)
            t2 = asyncio.create_task(
                agent_websocket_handler(
                    ws2, drv.registry, drv.bridge,  # type: ignore[arg-type]
                    blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
                ),
            )
            await asyncio.sleep(0.02)
            release_ws1_ack.set()
            await asyncio.wait_for(asyncio.gather(t1, t2), timeout=2.0)
        finally:
            release_ws1_ack.set()
            await asyncio.gather(*(t for t in (t1, t2) if t is not None), return_exceptions=True)

        assert sum(1 for m in ws1.sent if m.get("type") == "register_ack") == 1
        assert not ws1.closes
        assert any(c == 4003 for c, _ in ws2.closes), f"R4-M4: ws2 must close 4003, got {ws2.closes}"
        assert not any(m.get("type") == "register_ack" for m in ws2.sent)

        # Guard edge 1: missing event with ephemeral=False & reconnect auth -> terminate + 1000
        drv.bb.get_event = AsyncMock(return_value=None)  # type: ignore[method-assign]
        r_miss = await drv.adapter.mint_reconnect("dev-r4-miss", "evt-r4-missing", "developer")
        ws_miss = FakeAgentWS([{
            "type": "register", "agent_id": "dev-r4-miss", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": False,
            "pod_name": "pod-r4-miss", "event_id": "evt-r4-missing", "reconnect_token": r_miss,
        }])
        await agent_websocket_handler(
            ws_miss, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        assert any(m.get("type") == "terminate" for m in ws_miss.sent)
        assert any(c == 1000 for c, _ in ws_miss.closes)

        # Guard edge 2: nw-sweep-r4 missing from Blackboard & ephemeral=False -> exempted, gets register_ack
        r_sweep = await drv.adapter.mint_reconnect("dev-r4-sweep", "nw-sweep-r4", "developer")
        ws_sweep = FakeAgentWS([{
            "type": "register", "agent_id": "dev-r4-sweep", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": False,
            "pod_name": "pod-r4-sweep", "event_id": "nw-sweep-r4", "reconnect_token": r_sweep,
        }])
        await agent_websocket_handler(
            ws_sweep, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        assert any(m.get("type") == "register_ack" for m in ws_sweep.sent)
        assert not ws_sweep.closes

        # Guard edge 3: reconnect-auth with pod_name="" on event with poisoned pod -> closes 4003
        drv.bb.get_event = AsyncMock(return_value=open_evt)  # type: ignore[method-assign]
        await drv.registry.register(
            "dev-r4-pois-a", "developer", MagicMock(), [], "claude", "claude-sonnet-5",
            ephemeral=True, event_id="evt-r4-pois", pod_name="pod-r4-a",
        )
        await drv.registry.mark_agent_poisoned("dev-r4-pois-a")
        r_pois = await drv.adapter.mint_reconnect("dev-r4-pois-b", "evt-r4-pois", "developer")
        ws_pois = FakeAgentWS([{
            "type": "register", "agent_id": "dev-r4-pois-b", "role": "developer",
            "cli": "claude", "model": "claude-sonnet-5", "ephemeral": True,
            "pod_name": "", "event_id": "evt-r4-pois", "reconnect_token": r_pois,
        }])
        await agent_websocket_handler(
            ws_pois, drv.registry, drv.bridge,  # type: ignore[arg-type]
            blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
        )
        assert any(c == 4003 for c, _ in ws_pois.closes)
        assert not any(m.get("type") == "register_ack" for m in ws_pois.sent)
    finally:
        await drv.close()
