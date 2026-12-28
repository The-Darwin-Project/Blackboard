# BlackBoard/tests/test_vmer_2507_token_lifecycle.py
# @ai-rules:
# 1. [Pattern]: 4-Layer Farley ATDD executable specification for s13-brain-mint-revoke (T24, T28, T29, T40, F05).
# 2. [Constraint]: Zero live Redis/WS/Tekton/LLM calls; uses FakeRedis, TaskTokenRedisAdapter, AgentRegistry, TaskBridge, and subprocess helm template.
# 3. [Gotcha]: Always call reset_iam_runtime() in teardown so module-level task_token_port never leaks across tests.
"""4-Layer ATDD executable specifications for s13-brain-mint-revoke (T24, T28, T29, T40, F05)."""
from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import logging
import subprocess
import time
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import pytest
import yaml
from fastapi import WebSocketDisconnect
from redis.exceptions import RedisError

from src.adapters.task_token_redis import TaskTokenRedisAdapter
from src.agents.agent_registry import AgentRegistry
from src.agents.agent_session_store import AgentSessionStore
from src.agents.agent_ws_handler import agent_websocket_handler
from src.agents.brain_skill_loader import BrainSkillLoader
from src.agents.ephemeral_provisioner import INFRA_SENTINEL, EphemeralProvisioner
from src.agents.prefix_builder import build_global_core_si
from src.agents.task_bridge import TaskBridge
from src.iam import runtime as iam_runtime
from src.iam.models import PrincipalContext
from src.iam.ports_task_token import TaskTokenClaims
from src.models import ConversationTurn, EventDocument, EventInput, EventStatus, MessageStatus
from src.state.blackboard import BlackboardState

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "src" / "agents" / "brain_skills"
SQUAD_ROLES = ("architect", "developer", "sysadmin", "qe")

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")


# ---------------------------------------------------------------------------
# Layer 3: Protocol Drivers
# ---------------------------------------------------------------------------


class FakeAgentWS:
    """In-memory WebSocket double capturing sent frames and close codes/reasons."""

    def __init__(self, recv_frames: list | None = None) -> None:
        self.sent: list[dict] = []
        self.closes: list[tuple[int, str]] = []
        self._recv_frames = list(recv_frames) if recv_frames is not None else []
        self.receive_json = AsyncMock(side_effect=[*self._recv_frames, WebSocketDisconnect()])

    async def send_json(self, payload: dict) -> None:
        self.sent.append(dict(payload))

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closes.append((code, reason))


class TokenLifecycleDriver:
    """Protocol driver bridging FakeRedis, TaskTokenRedisAdapter, Registry, Bridge, Brain, and WS."""

    def __init__(self) -> None:
        self.redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        self.adapter = TaskTokenRedisAdapter(self.redis)
        self.bb = BlackboardState(self.redis)
        self.session_store = AgentSessionStore(self.redis)
        self.registry = AgentRegistry()
        self.bridge = TaskBridge()
        self.wake_calls: list[tuple[dict, str]] = []

    def install_runtime_port(self) -> None:
        iam_runtime.set_task_token_port(self.adapter)

    async def persist_event(
        self,
        eid: str,
        *,
        status: EventStatus = EventStatus.ACTIVE,
        source: str = "chat",
        workspace_scope: str = "team",
        team_id: str | None = "team-alpha",
        created_by_email: str | None = "alice@redhat.com",
    ) -> EventDocument:
        ws_id = (
            f"team:{team_id}"
            if workspace_scope == "team" and team_id
            else (f"private:{created_by_email}" if workspace_scope == "private" and created_by_email else "global")
        )
        doc = EventDocument(
            id=eid,
            source=source,  # type: ignore[arg-type]
            status=status,
            service="darwin-svc",
            team_id=team_id,
            workspace_scope=workspace_scope,  # type: ignore[arg-type]
            workspace_id=ws_id,
            created_by_email=created_by_email,
            event=EventInput(reason=f"reason {eid}", evidence="evidence"),
            conversation=[
                ConversationTurn(
                    turn=1,
                    actor="user",
                    action="message",
                    thoughts="help",
                    status=MessageStatus.EVALUATED,
                ),
            ],
            queued_at=time.time(),
        )
        await self.bb.redis.set(f"{self.bb.EVENT_PREFIX}{eid}", json.dumps(doc.model_dump()))
        if status == EventStatus.ACTIVE:
            await self.bb.redis.sadd(self.bb.EVENT_ACTIVE, eid)
        else:
            await self.bb.redis.srem(self.bb.EVENT_ACTIVE, eid)
        return doc

    def make_brain(self):
        from src.agents.brain import Brain

        brain = Brain(blackboard=self.bb, agents={})
        brain._ws_mode = "reverse"
        brain._ephemeral_provisioner = None
        brain._scheduler = None
        brain.provider = "gemini"
        brain.model_name = "gemini-4-neon"
        brain.max_output_tokens = 65536
        brain._skill_loader = BrainSkillLoader(str(SKILLS_DIR), include_generated_map=True)
        brain._progressive_skills = True
        brain._skills_version = "s13-test"
        brain._skills_reload_lock = asyncio.Lock()
        brain._get_journal_cached = AsyncMock(return_value=[])
        return brain

    def make_provisioner(
        self,
        *,
        use_port_arg: bool = False,
        nonce_secret_port=None,
    ) -> EphemeralProvisioner:
        kwargs: dict = {
            "registry": self.registry,
            "event_listener_url": "http://tekton-el.darwin.svc:8080",
            "deadline_sec": 5.0,
            "poll_interval_sec": 0.05,
            "stall_timeout_sec": 2.0,
        }
        init_params = inspect.signature(EphemeralProvisioner.__init__).parameters
        if use_port_arg and "token_port" in init_params:
            kwargs["token_port"] = self.adapter
        if nonce_secret_port is not None and "nonce_secret_port" in init_params:
            kwargs["nonce_secret_port"] = nonce_secret_port
        return EphemeralProvisioner(**kwargs)

    async def run_ws_session(
        self,
        frames: list[dict],
        *,
        blackboard: BlackboardState | None | object = ...,
        session_store: AgentSessionStore | None | object = ...,
        pass_token_port: bool = True,
    ) -> FakeAgentWS:
        ws = FakeAgentWS(frames)

        async def _on_wake(data: dict, aid: str) -> None:
            self.wake_calls.append((dict(data), aid))

        bb_arg = self.bb if blackboard is ... else blackboard
        ss_arg = self.session_store if session_store is ... else session_store
        kwargs: dict = {
            "blackboard": bb_arg,
            "on_wake": _on_wake,
            "session_store": ss_arg,
        }
        if pass_token_port and "token_port" in inspect.signature(agent_websocket_handler).parameters:
            kwargs["token_port"] = self.adapter

        await agent_websocket_handler(ws, self.registry, self.bridge, **kwargs)  # type: ignore[arg-type]
        await asyncio.sleep(0)
        return ws

    async def close(self) -> None:
        iam_runtime.reset_iam_runtime()
        await self.redis.aclose()


class HelmTektonDriver:
    """Protocol driver executing `helm template` for tekton-eventlistener.yaml."""

    def render_manifests(self) -> list[dict]:
        proc = subprocess.run(
            ["helm", "template", "darwin", "./helm", "-s", "templates/tekton-eventlistener.yaml"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"helm template failed:\n{proc.stderr}"
        return [doc for doc in yaml.safe_load_all(proc.stdout) if isinstance(doc, dict)]


# ---------------------------------------------------------------------------
# Layer 2: Domain DSL Helpers
# ---------------------------------------------------------------------------


def _register_frame(
    agent_id: str = "dev-pod-1",
    *,
    role: str = "developer",
    event_id: str | None = "evt-1",
    ephemeral: bool = True,
    pod_name: str = "pod-1",
    reg_nonce: str | None = None,
    reconnect_token: str | None = None,
) -> dict:
    frame: dict = {
        "type": "register",
        "agent_id": agent_id,
        "role": role,
        "ephemeral": ephemeral,
        "event_id": event_id,
        "pod_name": pod_name,
        "cli": "claude",
        "model": "claude-sonnet-5-5",
    }
    if reg_nonce is not None:
        frame["reg_nonce"] = reg_nonce
    if reconnect_token is not None:
        frame["reconnect_token"] = reconnect_token
    return frame


def _wake_frame(
    task_id: str = "wake-1",
    *,
    event_id: str = "evt-1",
    role: str = "developer",
    mode: str = "implement",
) -> dict:
    return {
        "type": "wake_register",
        "task_id": task_id,
        "event_id": event_id,
        "role": role,
        "mode": mode,
    }


async def assert_raw_secret_absent_from_redis_and_logs(redis, caplog, secret: str) -> None:
    assert secret not in caplog.text, "Raw secret leaked into logs"
    for key in await redis.keys("*"):
        assert secret not in key, f"Raw secret leaked in Redis key: {key}"
        ktype = await redis.type(key)
        if ktype == "string":
            val = await redis.get(key)
            assert secret not in (val or ""), f"Raw secret leaked in string value at {key}"
        elif ktype == "set":
            for member in await redis.smembers(key):
                assert secret not in member, f"Raw secret leaked in set member at {key}"


async def trigger_spawn_and_capture_payload(
    provisioner: EphemeralProvisioner,
    *,
    event_id: str,
    roster: str = "",
    role: str = "",
) -> dict:
    captured: list[dict] = []

    class _MockResp:
        status_code = 202

        def raise_for_status(self) -> None:
            return None

    async def _fake_post(url: str, *, json: dict, **kwargs):
        captured.append(dict(json))
        return _MockResp()

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(side_effect=_fake_post)
    mock_cm = MagicMock()
    mock_cm.__aenter__ = AsyncMock(return_value=mock_client)
    mock_cm.__aexit__ = AsyncMock(return_value=False)

    with patch("src.agents.ephemeral_provisioner.httpx.AsyncClient", return_value=mock_cm):
        await provisioner._trigger_taskrun(event_id, model="claude-sonnet-5-5", cli="claude", roster=roster, role=role)

    assert len(captured) == 1
    return captured[0]


# ---------------------------------------------------------------------------
# Layer 1: Domain Scenarios (s13, T24, T28, T29, T40, F05)
# ---------------------------------------------------------------------------


class TestRuntimeAndMainWiring:
    """s13 wiring: runtime.py helpers + main.py lifespan TaskTokenRedisAdapter registration."""

    def test_s13_iam_runtime_exports_task_token_port_and_mode_and_resets(self, monkeypatch) -> None:
        """Given runtime.py, get_task_token_mode reads DARWIN_TASK_TOKEN_MODE dynamically and reset clears port."""
        try:
            assert hasattr(iam_runtime, "get_task_token_mode"), "runtime.py missing get_task_token_mode()"
            assert hasattr(iam_runtime, "get_task_token_port"), "runtime.py missing get_task_token_port()"
            assert hasattr(iam_runtime, "set_task_token_port"), "runtime.py missing set_task_token_port()"

            monkeypatch.delenv("DARWIN_TASK_TOKEN_MODE", raising=False)
            assert iam_runtime.get_task_token_mode() == "audit"

            monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
            assert iam_runtime.get_task_token_mode() == "enforce"

            sentinel_port = object()
            iam_runtime.set_task_token_port(sentinel_port)
            assert iam_runtime.get_task_token_port() is sentinel_port

            iam_runtime.reset_iam_runtime()
            assert iam_runtime.get_task_token_port() is None
        finally:
            iam_runtime.reset_iam_runtime()

    @pytest.mark.asyncio
    async def test_s13_main_lifespan_wires_task_token_adapter_and_ws_endpoint(self, monkeypatch) -> None:
        """Given main.py lifespan startup, TaskTokenRedisAdapter(redis) is registered and passed into runtime/WS/provisioner."""
        from src import dependencies as deps
        from src import main as main_mod

        drv = TokenLifecycleDriver()
        orig_bb = deps._blackboard
        orig_brain = deps._brain
        _missing = object()
        _all_state_attrs = (
            "agent_registry",
            "task_bridge",
            "brain",
            "dashboard_adapter",
            "slack",
            "oidc_adapter",
            "pulse_tracker",
            "live_adapter",
            "task_token_port",
        )
        _clear_before_lifespan = (
            "slack",
            "oidc_adapter",
            "pulse_tracker",
            "live_adapter",
            "task_token_port",
        )
        orig_app_state = {
            attr: getattr(main_mod.app.state, attr, _missing)
            for attr in _all_state_attrs
        }
        monkeypatch.setenv("AGENT_WS_MODE", "reverse")
        monkeypatch.setenv("TEKTON_EVENTLISTENER_URL", "http://tekton-el.darwin.svc:8080")
        monkeypatch.setenv("HEADHUNTER_ENABLED", "false")
        monkeypatch.setenv("HEADHUNTER_GITHUB_ENABLED", "false")
        monkeypatch.setenv("SLACK_BOT_TOKEN", "")
        monkeypatch.setenv("SLACK_APP_TOKEN", "")
        monkeypatch.setenv("SLACK_ACCESS_ENABLED", "false")
        monkeypatch.setenv("KG_POSTGRES_URL", "")
        monkeypatch.setenv("JIRA_URL", "")
        monkeypatch.setenv("PULSE_TRACKING_ENABLED", "false")
        monkeypatch.setenv("NIGHTWATCHER_ENABLED", "false")
        monkeypatch.setenv("JENKINS_OBSERVER_ENABLED", "false")

        fake_redis_client = MagicMock()
        fake_redis_client.connect = AsyncMock(return_value=drv.redis)
        fake_redis_client.disconnect = AsyncMock()
        fake_aligner = MagicMock()
        fake_aligner.stop = AsyncMock()
        fake_agent = MagicMock()
        fake_agent.close = AsyncMock()
        fake_agent.connect = AsyncMock()

        try:
            for attr in _clear_before_lifespan:
                if hasattr(main_mod.app.state, attr):
                    delattr(main_mod.app.state, attr)
            with ExitStack() as stack:
                stack.enter_context(patch.object(main_mod, "RedisClient", return_value=fake_redis_client))
                stack.enter_context(patch.object(main_mod, "close_redis", AsyncMock()))
                stack.enter_context(patch.object(main_mod, "init_iam_lifespan", AsyncMock(return_value=None)))
                stack.enter_context(patch.object(main_mod, "shutdown_iam_lifespan", AsyncMock()))
                stack.enter_context(patch.object(main_mod, "set_blackboard"))
                stack.enter_context(patch.object(main_mod, "set_archivist"))
                stack.enter_context(patch.object(main_mod, "set_agents"))
                stack.enter_context(patch.object(main_mod, "set_brain"))
                stack.enter_context(patch.object(main_mod, "set_registry_and_bridge"))
                stack.enter_context(patch.object(main_mod, "KARGO_OBSERVER_ENABLED", False))
                stack.enter_context(patch.object(main_mod, "ARGOCD_OBSERVER_ENABLED", False))
                stack.enter_context(patch.object(main_mod, "TIMEKEEPER_ENABLED", False))
                stack.enter_context(patch.object(main_mod, "DEX_ENABLED", False))
                stack.enter_context(patch("src.agents.brain.Brain.start_event_loop", AsyncMock()))
                stack.enter_context(patch("src.agents.brain.Brain.stop_event_loop", AsyncMock()))
                stack.enter_context(patch("src.agents.brain.Brain._warmup_embedding", AsyncMock()))
                stack.enter_context(patch("src.agents.aligner.Aligner", return_value=fake_aligner))
                stack.enter_context(patch("src.agents.archivist.Archivist"))
                stack.enter_context(patch("src.agents.architect.Architect", return_value=fake_agent))
                stack.enter_context(patch("src.agents.sysadmin.SysAdmin", return_value=fake_agent))
                stack.enter_context(patch("src.agents.developer.Developer", return_value=fake_agent))
                stack.enter_context(patch("src.adapters.dashboard_ws.DashboardWSAdapter"))
                stack.enter_context(patch("src.adapters.spawn_health.KubernetesSpawnHealthAdapter"))

                async with main_mod.lifespan(main_mod.app):
                    port = iam_runtime.get_task_token_port()
                    assert isinstance(port, TaskTokenRedisAdapter), (
                        "main.lifespan must instantiate TaskTokenRedisAdapter and call set_task_token_port"
                    )
                    assert port._redis is drv.redis

                    deps._blackboard = drv.bb
                    ws_stub = AsyncMock()
                    with patch.object(main_mod, "agent_websocket_handler", new=AsyncMock()) as mock_ws:
                        await main_mod.agent_ws_endpoint(ws_stub)
                    mock_ws.assert_awaited_once()
                    ws_kw = mock_ws.await_args.kwargs
                    if "token_port" in inspect.signature(agent_websocket_handler).parameters:
                        assert ws_kw.get("token_port") is port
        finally:
            iam_runtime.reset_iam_runtime()
            deps._blackboard = orig_bb
            deps._brain = orig_brain
            for attr, orig_val in orig_app_state.items():
                if orig_val is _missing:
                    if hasattr(main_mod.app.state, attr):
                        delattr(main_mod.app.state, attr)
                else:
                    setattr(main_mod.app.state, attr, orig_val)
            await drv.close()


class TestDispatchAndWakeTokenMint:
    """s13 minting: dispatch_to_agent, brain.py callers, nightwatcher_tools, wake_register, and F05."""

    @pytest.mark.asyncio
    async def test_s13_dispatch_to_agent_mints_task_token_attaches_to_ws_and_revokes_in_finally(self, caplog) -> None:
        """Given tenant claims, dispatch_to_agent mints task_token, sends in WS task frame, keeps out of logs, and revokes in finally."""
        from src.agents.dispatch import dispatch_to_agent

        caplog.set_level(logging.DEBUG)
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            ws = FakeAgentWS()
            await drv.registry.register("dev-1", "developer", ws, [], "claude", "claude-sonnet-5-5")

            observed_token_during_task: list[str] = []

            async def _sidecar_reply(payload: dict) -> None:
                ws.sent.append(dict(payload))
                if payload.get("type") == "task":
                    tok = payload.get("task_token")
                    if isinstance(tok, str):
                        observed_token_during_task.append(tok)
                    # While task is active, token must verify to exact claims
                    claims = await drv.adapter.verify(tok) if isinstance(tok, str) else None
                    assert claims is not None, "task_token must be valid in Redis while task runs"
                    assert claims.task_id == payload["task_id"]
                    assert claims.event_id == "evt-disp-1"
                    assert claims.role == "developer"
                    assert claims.workspace_scope == "team"
                    assert claims.team_id == "team-alpha"
                    assert claims.created_by_email == "alice@redhat.com"
                    drv.bridge.put(payload["task_id"], {
                        "type": "result",
                        "task_id": payload["task_id"],
                        "status": "success",
                        "output": "done",
                        "source": "stdout",
                    })

            ws.send_json = AsyncMock(side_effect=_sidecar_reply)  # type: ignore[method-assign]

            result, _ = await dispatch_to_agent(
                drv.registry,
                drv.bridge,
                "developer",
                "evt-disp-1",
                "investigate alert",
                workspace_scope="team",
                team_id="team-alpha",
                created_by_email="alice@redhat.com",
            )
            assert result == "done"
            assert len(observed_token_during_task) == 1
            minted_tok = observed_token_during_task[0]
            assert len(minted_tok) >= 32
            assert await drv.adapter.verify(minted_tok) is None, "dispatch_to_agent finally must revoke task_token"
            await assert_raw_secret_absent_from_redis_and_logs(drv.redis, caplog, minted_tok)
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_s13_brain_dispatch_send_to_agent_and_nightwatcher_forward_tenant_claims(self) -> None:
        """Both brain.py dispatch sites (~L6561 & send_to_agent ~L7846) forward EventDocument tenant claims; nightwatcher uses global."""
        from src.observers.nightwatcher_tools import _handle_dispatch_investigation

        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            # 1. Brain._run_agent_task with private event
            await drv.persist_event(
                "evt-priv-1",
                workspace_scope="private",
                team_id=None,
                created_by_email="owner@redhat.com",
            )
            brain = drv.make_brain()
            ws_priv = FakeAgentWS()
            await drv.registry.register("dev-priv", "developer", ws_priv, [], "claude", "claude-sonnet-5-5")

            async def _reply_priv(payload: dict) -> None:
                ws_priv.sent.append(dict(payload))
                if payload.get("type") == "task":
                    claims = await drv.adapter.verify(payload.get("task_token", ""))
                    assert claims is not None
                    assert claims.workspace_scope == "private"
                    assert claims.team_id is None
                    assert claims.created_by_email == "owner@redhat.com"
                    drv.bridge.put(payload["task_id"], {
                        "type": "result",
                        "task_id": payload["task_id"],
                        "status": "success",
                        "output": "private-ok",
                        "source": "stdout",
                    })

            ws_priv.send_json = AsyncMock(side_effect=_reply_priv)  # type: ignore[method-assign]

            with (
                patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)),
                patch("src.agents.brain.get_registry_and_bridge", return_value=(drv.registry, drv.bridge), create=True),
            ):
                await brain._run_agent_task("evt-priv-1", "developer", MagicMock(), "check private", "", 1, mode="investigate")

            # 2. Brain.send_to_agent (~L7846) with team event
            await drv.persist_event(
                "evt-team-2",
                workspace_scope="team",
                team_id="team-beta",
                created_by_email="bob@redhat.com",
            )
            await drv.session_store.put(
                "evt-team-2", "developer", "sess-beta", mode="message",
                team_id="team-beta", workspace_scope="team",
            )
            ws_team = FakeAgentWS()
            await drv.registry.register("dev-team", "developer", ws_team, [], "claude", "claude-sonnet-5-5")
            await drv.registry.mark_busy("dev-team", "evt-team-2", "prior-task", role="developer")

            async def _reply_team(payload: dict) -> None:
                ws_team.sent.append(dict(payload))
                if payload.get("type") == "task":
                    claims = await drv.adapter.verify(payload.get("task_token", ""))
                    assert claims is not None, "send_to_agent must mint task_token with event tenant claims"
                    assert claims.workspace_scope == "team"
                    assert claims.team_id == "team-beta"
                    assert claims.created_by_email == "bob@redhat.com"
                    drv.bridge.put(payload["task_id"], {
                        "type": "result",
                        "task_id": payload["task_id"],
                        "status": "success",
                        "output": "followup-ok",
                        "source": "stdout",
                    })

            ws_team.send_json = AsyncMock(side_effect=_reply_team)  # type: ignore[method-assign]
            with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
                out = await brain.send_to_agent("evt-team-2", "developer", "follow up")
            assert out == "followup-ok"

            # 3. Nightwatcher nw-sweep-* dispatches with workspace_scope="global", team_id=None, created_by_email=None
            ws_nw = FakeAgentWS()
            await drv.registry.register("sys-nw-1", "sysadmin", ws_nw, [], "claude", "claude-sonnet-5-5")

            async def _reply_nw(payload: dict) -> None:
                ws_nw.sent.append(dict(payload))
                if payload.get("type") == "task":
                    claims = await drv.adapter.verify(payload.get("task_token", ""))
                    assert claims is not None
                    assert claims.workspace_scope == "global"
                    assert claims.team_id is None
                    assert claims.created_by_email is None
                    drv.bridge.put(payload["task_id"], {
                        "type": "result",
                        "task_id": payload["task_id"],
                        "status": "success",
                        "output": "nw-ok",
                        "source": "stdout",
                    })

            ws_nw.send_json = AsyncMock(side_effect=_reply_nw)  # type: ignore[method-assign]
            nw_ctx = SimpleNamespace(
                manifest_services=["payments-api"],
                dispatch_count=0,
                dispatch_cap=3,
                provisioner=SimpleNamespace(
                    ensure_agent=AsyncMock(return_value=SimpleNamespace(agent_id="sys-nw-1")),
                    terminate_agent=AsyncMock(),
                ),
                registry=drv.registry,
                bridge=drv.bridge,
                broadcast=AsyncMock(),
                investigations=[],
            )
            with patch("src.agents.dispatch.dispatch_to_agent", wraps=__import__("src.agents.dispatch", fromlist=["dispatch_to_agent"]).dispatch_to_agent) as spy_disp:
                nw_res = await _handle_dispatch_investigation({"service": "payments-api"}, nw_ctx)
            assert "nw-ok" in nw_res
            assert spy_disp.await_args.kwargs.get("workspace_scope") == "global"
            assert spy_disp.await_args.kwargs.get("team_id") is None
            assert spy_disp.await_args.kwargs.get("created_by_email") is None
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_f05_prefix_cache_stable_and_tokens_never_enter_llm_turns_or_prefix_state(self, caplog) -> None:
        """F05: task_token stays out of Blackboard turns, logs, Event State header, and LLM wire prefix."""
        caplog.set_level(logging.DEBUG)
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            evt_before = await drv.persist_event(
                "evt-f05",
                workspace_scope="team",
                team_id="team-alpha",
                created_by_email="alice@redhat.com",
            )
            brain = drv.make_brain()
            si_before = build_global_core_si(brain._skill_loader)

            captured_tokens: list[str] = []
            ws = FakeAgentWS()
            await drv.registry.register("dev-f05", "developer", ws, [], "claude", "claude-sonnet-5-5")

            async def _reply(payload: dict) -> None:
                ws.sent.append(dict(payload))
                if payload.get("type") == "task":
                    tok = payload.get("task_token", "")
                    assert tok, "task frame must carry task_token"
                    captured_tokens.append(tok)
                    drv.bridge.put(payload["task_id"], {
                        "type": "result",
                        "task_id": payload["task_id"],
                        "status": "success",
                        "output": "clean-output",
                        "source": "stdout",
                    })

            ws.send_json = AsyncMock(side_effect=_reply)  # type: ignore[method-assign]
            with patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)):
                await brain._run_agent_task("evt-f05", "developer", MagicMock(), "inspect pod", "", 1, mode="investigate")

            assert len(captured_tokens) == 1
            tok = captured_tokens[0]
            evt_after = await drv.bb.get_event("evt-f05")
            assert evt_after is not None

            # Verify token never appears in stored event JSON, SI, header, build_contents, or logs
            assert tok not in json.dumps(evt_after.model_dump())
            si_after = build_global_core_si(brain._skill_loader)
            assert si_after == si_before
            assert tok not in si_after
            header = brain._build_event_state_header(evt_after)
            assert tok not in header

            ctx_flags = {
                "turn_count": len(evt_after.conversation),
                "source": evt_after.source,
                "service": evt_after.service,
                "is_waiting": False,
                "has_agent_result": True,
                "last_is_user": False,
                "has_related": False,
                "has_recent_closed": False,
                "has_graph_edges": False,
                "has_aligner_turns": False,
                "brain_has_classified": False,
                "event_domain": "disorder",
                "domain_confidence": "default",
                "has_slack_participant": False,
                "is_intermediate": False,
                "has_pending_huddle": False,
            }
            contents = await brain._build_contents(evt_after, context_cache=ctx_flags, terminal_prompt="Proceed.")
            assert tok not in json.dumps(contents)
            await assert_raw_secret_absent_from_redis_and_logs(drv.redis, caplog, tok)
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_s13_wake_register_mints_task_token_after_s08_checks_and_global_fallback(self) -> None:
        """wake_register mints task_token from infer_tenant_stamp(event) after s08 checks, or global defaults when blackboard is None."""
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            # Case A: Team event passes s08 checks -> wake_ack includes valid task_token
            await drv.persist_event(
                "evt-wake-ok",
                workspace_scope="team",
                team_id="team-alpha",
                created_by_email="alice@redhat.com",
            )
            ws_ok = await drv.run_ws_session([
                _register_frame("dev-wake-1", role="developer", event_id="evt-wake-ok", ephemeral=False),
                _wake_frame("wake-tok-1", event_id="evt-wake-ok", role="developer"),
            ])
            acks = [m for m in ws_ok.sent if m.get("type") == "wake_ack"]
            assert len(acks) == 1
            wake_tok = acks[0].get("task_token")
            assert isinstance(wake_tok, str) and len(wake_tok) >= 32
            claims = await drv.adapter.verify(wake_tok)
            assert claims is not None
            assert claims.task_id == "wake-tok-1"
            assert claims.event_id == "evt-wake-ok"
            assert claims.role == "developer"
            assert claims.workspace_scope == "team"
            assert claims.team_id == "team-alpha"
            assert claims.created_by_email == "alice@redhat.com"

            # Case B: s08 rejects cross-event wake -> NO task_token minted
            ws_rej = await drv.run_ws_session([
                _register_frame("dev-wake-rej", role="developer", event_id="evt-wake-ok", ephemeral=True),
                _wake_frame("wake-tok-bad", event_id="evt-other", role="developer"),
            ])
            assert any(m.get("type") == "wake_rejected" for m in ws_rej.sent)
            assert not any(m.get("type") == "wake_ack" for m in ws_rej.sent)
            assert await drv.redis.exists("darwin:task_token_by_task:wake-tok-bad") == 0

            # Case C: blackboard is None (unit harness) -> global defaults
            ws_none = await drv.run_ws_session(
                [
                    _register_frame("dev-wake-bbnone", role="developer", event_id="evt-bbnone", ephemeral=False),
                    _wake_frame("wake-tok-global", event_id="evt-bbnone", role="developer"),
                ],
                blackboard=None,
                session_store=None,
            )
            acks_none = [m for m in ws_none.sent if m.get("type") == "wake_ack"]
            assert len(acks_none) == 1
            global_tok = acks_none[0].get("task_token")
            assert isinstance(global_tok, str) and len(global_tok) >= 32
            g_claims = await drv.adapter.verify(global_tok)
            assert g_claims is not None
            assert g_claims.workspace_scope == "global"
            assert g_claims.team_id is None
            assert g_claims.created_by_email is None
        finally:
            await drv.close()


class TestHelmAndProvisionerBootstrap:
    """s13 bootstrap: split TriggerBindings, TriggerTemplate default="", single & squad reg_nonces (T29)."""

    def test_s13_t29_helm_tekton_splits_triggerbindings_and_declares_nonces(self) -> None:
        """T29: Helm renders 3 TriggerBindings, default='' only on TriggerTemplates, and DARWIN_REG_NONCE envs."""
        manifests = HelmTektonDriver().render_manifests()

        bindings = {
            m["metadata"]["name"]: m
            for m in manifests
            if m.get("kind") == "TriggerBinding"
        }
        templates = {
            m["metadata"]["name"]: m
            for m in manifests
            if m.get("kind") == "TriggerTemplate"
        }
        el = next((m for m in manifests if m.get("kind") == "EventListener"), None)
        assert el is not None

        # 3 split TriggerBindings
        assert set(bindings.keys()) == {
            "darwin-ephemeral-agent",
            "darwin-squad-agent",
            "darwin-ephemeral-prune",
        }
        for bname, bdoc in bindings.items():
            for p in bdoc["spec"]["params"]:
                assert "default" not in p, f"TriggerBinding {bname} param {p['name']} must never set default (unsupported in Tekton v1beta1)"

        single_b_params = {p["name"]: p["value"] for p in bindings["darwin-ephemeral-agent"]["spec"]["params"]}
        assert single_b_params.get("nonce_secret_name") == "$(body.nonce_secret_name)"

        squad_b_params = {p["name"]: p["value"] for p in bindings["darwin-squad-agent"]["spec"]["params"]}
        assert squad_b_params.get("nonce_secret_name") == "$(body.nonce_secret_name)"

        prune_b_params = [p["name"] for p in bindings["darwin-ephemeral-prune"]["spec"]["params"]]
        assert prune_b_params == ["event_id"]

        # TriggerTemplates declare default: "darwin-reg-nonce-none" and inject DARWIN_REG_NONCE via secretKeyRef
        single_tt = templates["darwin-ephemeral-agent"]
        single_tt_params = {p["name"]: p for p in single_tt["spec"]["params"]}
        assert single_tt_params["nonce_secret_name"].get("default") == "darwin-reg-nonce-none"
        single_env = {
            e["name"]: e
            for e in single_tt["spec"]["resourcetemplates"][0]["spec"]["taskSpec"]["steps"][0]["env"]
        }
        assert single_env["DARWIN_REG_NONCE"]["valueFrom"]["secretKeyRef"] == {
            "name": "$(tt.params.nonce_secret_name)",
            "key": "reg_nonce",
            "optional": True,
        }

        squad_tt = templates["darwin-squad-agent"]
        squad_tt_params = {p["name"]: p for p in squad_tt["spec"]["params"]}
        assert squad_tt_params["nonce_secret_name"].get("default") == "darwin-reg-nonce-none"
        squad_sidecars = {
            sc["name"]: {e["name"]: e for e in sc["env"]}
            for sc in squad_tt["spec"]["resourcetemplates"][0]["spec"]["taskSpec"]["sidecars"]
        }
        for role in SQUAD_ROLES:
            assert squad_sidecars[role]["DARWIN_REG_NONCE"]["valueFrom"]["secretKeyRef"] == {
                "name": "$(tt.params.nonce_secret_name)",
                "key": f"reg_nonce_{role}",
                "optional": True,
            }

        # EventListener trigger -> binding wiring
        triggers = {t["name"]: t for t in el["spec"]["triggers"]}
        assert [b["ref"] for b in triggers["spawn-squad-agent"]["bindings"]] == ["darwin-squad-agent"]
        assert [b["ref"] for b in triggers["spawn-ephemeral-agent"]["bindings"]] == ["darwin-ephemeral-agent"]
        assert [b["ref"] for b in triggers["cancel-ephemeral-agent"]["bindings"]] == ["darwin-ephemeral-prune"]

    @pytest.mark.asyncio
    async def test_s13_t29_ephemeral_provisioner_mints_single_and_squad_reg_nonces(self) -> None:
        """T29 / H1: _trigger_taskrun mints (event_id, '') for single and 4 per-role nonces for squad into K8s Secret, sending only nonce_secret_name."""
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            created_secrets: list[dict[str, str]] = []
            secret_port = MagicMock()

            async def _create_sec(eid: str, nonces: dict[str, str]) -> str:
                created_secrets.append(dict(nonces))
                return f"darwin-reg-nonce-{eid}-abc12345"

            secret_port.create_nonce_secret = AsyncMock(side_effect=_create_sec)
            secret_port.delete_nonce_secret = AsyncMock()
            prov = drv.make_provisioner(use_port_arg=True, nonce_secret_port=secret_port)

            # Single-agent shapeshifter (roster="single")
            single_payload = await trigger_spawn_and_capture_payload(prov, event_id="evt-single-1", roster="single", role="developer")
            assert single_payload.get("nonce_secret_name") == "darwin-reg-nonce-evt-single-1-abc12345"
            assert "reg_nonce" not in single_payload
            assert len(created_secrets) == 1
            assert await drv.adapter.consume_reg_nonce(created_secrets[0]["reg_nonce"]) == ("evt-single-1", "")

            # Squad 4-role (roster="squad")
            squad_payload = await trigger_spawn_and_capture_payload(prov, event_id="evt-squad-1", roster="squad", role="developer")
            assert squad_payload.get("nonce_secret_name") == "darwin-reg-nonce-evt-squad-1-abc12345"
            assert not any(k.startswith("reg_nonce") for k in squad_payload)
            assert len(created_secrets) == 2
            seen_nonces: set[str] = set()
            for role in SQUAD_ROLES:
                key = f"reg_nonce_{role}"
                assert key in created_secrets[1] and isinstance(created_secrets[1][key], str)
                seen_nonces.add(created_secrets[1][key])
                assert await drv.adapter.consume_reg_nonce(created_secrets[1][key]) == ("evt-squad-1", role)
            assert len(seen_nonces) == 4
        finally:
            await drv.close()


class TestWSRegistrationCredentialsAndSquadConcurrency:
    """s13 WS registration: pre-register validation, audit vs enforce (4003), RedisError (1013), no 4001 DoS, T28/T29/T40."""

    @pytest.mark.asyncio
    async def test_t28_t40_ws_register_nonce_validation_audit_vs_enforce_and_no_4001_dos(self, monkeypatch) -> None:
        """T28, T40: Pre-register nonce validation closes 4003 (or 1013 on RedisError) before is_pod_poisoned/register without evicting live peer."""
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-live")
            # Pre-register a healthy live sidecar for evt-live/developer to prove failed auth never triggers 4001 eviction DoS
            live_ws = FakeAgentWS()
            await drv.registry.register(
                "live-dev-1", "developer", live_ws, [], "claude", "claude-sonnet-5-5",
                ephemeral=True, event_id="evt-live", pod_name="pod-live",
            )

            poison_spy = AsyncMock(wraps=drv.registry.is_pod_poisoned)
            reg_spy = AsyncMock(wraps=drv.registry.register)
            drv.registry.is_pod_poisoned = poison_spy  # type: ignore[method-assign]
            drv.registry.register = reg_spy  # type: ignore[method-assign]

            # 1. Missing nonce in audit mode -> allowed fallback + register_ack (with reconnect_token)
            monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "audit")
            ws_audit_missing = await drv.run_ws_session([
                _register_frame("leg-audit-1", role="qe", event_id="evt-live", ephemeral=True, pod_name="pod-qe"),
            ])
            assert any(m.get("type") == "register_ack" for m in ws_audit_missing.sent)
            assert not ws_audit_missing.closes

            # 2. Missing nonce in enforce mode -> close 4003 BEFORE is_pod_poisoned and registry.register
            monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
            poison_spy.reset_mock()
            reg_spy.reset_mock()
            ws_enf_missing = await drv.run_ws_session([
                _register_frame("attacker-missing", role="developer", event_id="evt-live", ephemeral=True, pod_name="pod-att"),
            ])
            assert any(code == 4003 for code, _ in ws_enf_missing.closes)
            poison_spy.assert_not_awaited()
            reg_spy.assert_not_awaited()
            assert not live_ws.closes, "Failed registration must never trigger 4001 eviction on live peer"
            assert await drv.registry.get_by_id("live-dev-1") is not None

            # 3. Reused nonce -> close 4003 in BOTH audit and enforce modes (T28)
            nonce = await drv.adapter.mint_reg_nonce("evt-live", "developer")
            release_first = asyncio.Event()
            first_reg_done = asyncio.Event()

            async def _first_recv():
                if not first_reg_done.is_set():
                    first_reg_done.set()
                    return _register_frame("dev-first", role="developer", event_id="evt-live", ephemeral=True, reg_nonce=nonce)
                await release_first.wait()
                raise WebSocketDisconnect()

            ws_first = FakeAgentWS()
            ws_first.receive_json = AsyncMock(side_effect=_first_recv)
            kwargs_first: dict = {"blackboard": drv.bb, "session_store": drv.session_store}
            if "token_port" in inspect.signature(agent_websocket_handler).parameters:
                kwargs_first["token_port"] = drv.adapter
            first_task = asyncio.create_task(agent_websocket_handler(ws_first, drv.registry, drv.bridge, **kwargs_first))  # type: ignore[arg-type]
            await asyncio.sleep(0.05)
            assert any(m.get("type") == "register_ack" for m in ws_first.sent)

            try:
                for mode in ("audit", "enforce"):
                    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", mode)
                    poison_spy.reset_mock()
                    reg_spy.reset_mock()
                    ws_replay = await drv.run_ws_session([
                        _register_frame(f"replay-{mode}", role="developer", event_id="evt-live", ephemeral=True, reg_nonce=nonce),
                    ])
                    assert any(code == 4003 for code, _ in ws_replay.closes), f"Expected 4003 on reused nonce in {mode}"
                    poison_spy.assert_not_awaited()
                    reg_spy.assert_not_awaited()
                    assert await drv.registry.get_by_id("dev-first") is not None

                # 4. Expired nonce (>600s) -> close 4003 in BOTH audit and enforce (T40)
                exp_nonce = await drv.adapter.mint_reg_nonce("evt-live", "developer")
                dig = hashlib.sha256(exp_nonce.encode("utf-8")).hexdigest()
                await drv.redis.pexpire(f"darwin:task_reg_nonce:{dig}", 1)
                await asyncio.sleep(0.05)
                for mode in ("audit", "enforce"):
                    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", mode)
                    ws_exp = await drv.run_ws_session([
                        _register_frame(f"exp-{mode}", role="developer", event_id="evt-live", ephemeral=True, reg_nonce=exp_nonce),
                    ])
                    assert any(code == 4003 for code, _ in ws_exp.closes), f"Expected 4003 on expired nonce in {mode}"

                # 5. Mismatched nonce (event or role mismatch) -> close 4003 in BOTH audit and enforce
                for mode in ("audit", "enforce"):
                    monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", mode)
                    bad_evt_nonce = await drv.adapter.mint_reg_nonce("evt-other", "developer")
                    ws_bad_evt = await drv.run_ws_session([
                        _register_frame(f"bad-evt-{mode}", role="developer", event_id="evt-live", ephemeral=True, reg_nonce=bad_evt_nonce),
                    ])
                    assert any(code == 4003 for code, _ in ws_bad_evt.closes)

                    bad_role_nonce = await drv.adapter.mint_reg_nonce("evt-live", "architect")
                    ws_bad_role = await drv.run_ws_session([
                        _register_frame(f"bad-role-{mode}", role="developer", event_id="evt-live", ephemeral=True, reg_nonce=bad_role_nonce),
                    ])
                    assert any(code == 4003 for code, _ in ws_bad_role.closes)

                # 6. RedisError during credential check -> close 1013 (transient) without 4001 eviction
                failing_port = MagicMock()
                failing_port.consume_reg_nonce = AsyncMock(side_effect=RedisError("redis down"))
                failing_port.verify_reconnect = AsyncMock(side_effect=RedisError("redis down"))
                iam_runtime.set_task_token_port(failing_port)
                poison_spy.reset_mock()
                reg_spy.reset_mock()
                ws_rerr = FakeAgentWS([
                    _register_frame("dev-rerr", role="developer", event_id="evt-live", ephemeral=True, reg_nonce="some-nonce"),
                ])
                kwargs_rerr: dict = {"blackboard": drv.bb, "session_store": drv.session_store}
                if "token_port" in inspect.signature(agent_websocket_handler).parameters:
                    kwargs_rerr["token_port"] = failing_port
                await agent_websocket_handler(ws_rerr, drv.registry, drv.bridge, **kwargs_rerr)  # type: ignore[arg-type]
                assert any(code == 1013 for code, _ in ws_rerr.closes), "RedisError during register must close 1013"
                poison_spy.assert_not_awaited()
                reg_spy.assert_not_awaited()
                assert await drv.registry.get_by_id("dev-first") is not None
            finally:
                release_first.set()
                await first_task
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_t28_ws_register_emits_reconnect_token_and_1006_reconnect_succeeds(self, monkeypatch) -> None:
        """T28: Valid register emits reconnect_token in register_ack; 1006 reconnect with reconnect_token succeeds in enforce mode."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-rec-1")
            nonce = await drv.adapter.mint_reg_nonce("evt-rec-1", "developer")
            ws1 = await drv.run_ws_session([
                _register_frame("dev-rc-1", role="developer", event_id="evt-rec-1", ephemeral=True, reg_nonce=nonce),
            ])
            ack1 = next((m for m in ws1.sent if m.get("type") == "register_ack"), None)
            assert ack1 is not None
            rec_tok = ack1.get("reconnect_token")
            assert isinstance(rec_tok, str) and len(rec_tok) >= 32
            assert await drv.adapter.verify_reconnect(rec_tok) == ("dev-rc-1", "evt-rec-1", "developer")

            # Simulated 1006 reconnect using reconnect_token (no reg_nonce)
            ws2 = await drv.run_ws_session([
                _register_frame("dev-rc-1", role="developer", event_id="evt-rec-1", ephemeral=True, reconnect_token=rec_tok),
            ])
            ack2 = next((m for m in ws2.sent if m.get("type") == "register_ack"), None)
            assert ack2 is not None
            assert not ws2.closes

            # Mismatched agent_id on reconnect_token -> close 4003 in both audit and enforce
            for mode in ("audit", "enforce"):
                monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", mode)
                ws_bad = await drv.run_ws_session([
                    _register_frame("wrong-agent", role="developer", event_id="evt-rec-1", ephemeral=True, reconnect_token=rec_tok),
                ])
                assert any(code == 4003 for code, _ in ws_bad.closes)
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_t29_squad_4_roles_register_concurrently_without_collision(self, monkeypatch) -> None:
        """T29: Squad 4-role TaskRun mints 4 nonces; all 4 roles register concurrently in enforce mode without collision."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-sq-conc")
            squad_nonces: dict[str, str] = {}
            secret_port = MagicMock()

            async def _capture_sq(eid: str, nonces: dict[str, str]) -> str:
                squad_nonces.update(nonces)
                return f"darwin-reg-nonce-{eid}-sq123456"

            secret_port.create_nonce_secret = AsyncMock(side_effect=_capture_sq)
            secret_port.delete_nonce_secret = AsyncMock()
            prov = drv.make_provisioner(use_port_arg=True, nonce_secret_port=secret_port)
            payload = await trigger_spawn_and_capture_payload(prov, event_id="evt-sq-conc", roster="squad", role="architect")
            assert payload.get("nonce_secret_name") == "darwin-reg-nonce-evt-sq-conc-sq123456"

            async def _connect_role(role: str):
                release = asyncio.Event()
                reg_done = asyncio.Event()

                async def _recv():
                    if not reg_done.is_set():
                        reg_done.set()
                        return _register_frame(
                            f"{role}-pod-1",
                            role=role,
                            event_id="evt-sq-conc",
                            ephemeral=True,
                            pod_name="squad-pod-1",
                            reg_nonce=squad_nonces[f"reg_nonce_{role}"],
                        )
                    await release.wait()
                    raise WebSocketDisconnect()

                ws = FakeAgentWS()
                ws.receive_json = AsyncMock(side_effect=_recv)
                kwargs: dict = {"blackboard": drv.bb, "session_store": drv.session_store}
                if "token_port" in inspect.signature(agent_websocket_handler).parameters:
                    kwargs["token_port"] = drv.adapter
                task = asyncio.create_task(agent_websocket_handler(ws, drv.registry, drv.bridge, **kwargs))  # type: ignore[arg-type]
                return ws, release, task

            conns = await asyncio.gather(*(_connect_role(r) for r in SQUAD_ROLES))
            await asyncio.sleep(0.05)

            try:
                ephemerals = await drv.registry.get_ephemerals("evt-sq-conc")
                assert {c.role for c in ephemerals} == set(SQUAD_ROLES)
                for ws, _, _ in conns:
                    assert any(m.get("type") == "register_ack" and m.get("reconnect_token") for m in ws.sent)
                    assert not ws.closes
            finally:
                for _, release, task in conns:
                    release.set()
                    await task
        finally:
            await drv.close()


class TestRevocationHooks:
    """T24: Task token and ws_reconnect revocation across all Brain, WS, provisioner, and route hooks."""

    @pytest.mark.asyncio
    async def test_t24_result_frame_revokes_task_token_in_ws_handler(self) -> None:
        """T24 (agent_ws_handler): Receiving a result frame revokes the task_token for task_id."""
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-res-1")
            tok = await drv.adapter.mint(TaskTokenClaims(
                task_id="task-res-1",
                event_id="evt-res-1",
                role="developer",
                workspace_scope="team",
                team_id="team-alpha",
                created_by_email="alice@redhat.com",
                expires_at=time.time() + 3015,
            ))
            assert await drv.adapter.verify(tok) is not None

            drv.bridge.create_queue("task-res-1")
            step = 0

            async def _recv():
                nonlocal step
                step += 1
                if step == 1:
                    return _register_frame("dev-res", role="developer", event_id="evt-res-1", ephemeral=False)
                if step == 2:
                    await drv.registry.mark_busy("dev-res", "evt-res", "task-res-1", role="developer")
                    return {"type": "result", "task_id": "task-res-1", "status": "success", "output": "ok"}
                raise WebSocketDisconnect()

            ws = FakeAgentWS()
            ws.receive_json = AsyncMock(side_effect=_recv)
            await agent_websocket_handler(
                ws, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            )
            assert await drv.adapter.verify(tok) is None, "Result frame in agent_ws_handler must revoke task_token"
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_t24_consume_wake_task_finally_revokes_wake_token(self) -> None:
        """T24 (consume_wake_task): Task token minted for wake_register is revoked in consume_wake_task finally."""
        from src.agents.dispatch import consume_wake_task

        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-cw-1", workspace_scope="team", team_id="team-alpha")
            tok = await drv.adapter.mint(TaskTokenClaims(
                task_id="wake-cw-1",
                event_id="evt-cw-1",
                role="developer",
                workspace_scope="team",
                team_id="team-alpha",
                created_by_email="alice@redhat.com",
                expires_at=time.time() + 3015,
            ))
            ws = FakeAgentWS()
            await drv.registry.register("dev-cw-1", "developer", ws, [], "claude", "claude-sonnet-5-5", ephemeral=True, event_id="evt-cw-1")
            q = drv.bridge.create_queue("wake-cw-1")
            q.put_nowait({"type": "error", "error": "wake aborted"})

            await consume_wake_task(
                bridge=drv.bridge,
                registry=drv.registry,
                agent_id="dev-cw-1",
                task_id="wake-cw-1",
                event_id="evt-cw-1",
                role="developer",
            )
            assert await drv.adapter.verify(tok) is None, "consume_wake_task finally must revoke wake task token"
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_t24_cancel_active_task_close_and_broadcast_and_queue_force_close_revoke_event(self) -> None:
        """T24: Brain cancel_active_task, Brain _close_and_broadcast, and queue.py force-close revoke event tokens."""
        from src.routes.queue import CloseRequest, close_event_by_user

        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            # 1. Brain.cancel_active_task revokes event tokens
            await drv.persist_event("evt-can-tok")
            tok_can = await drv.adapter.mint(TaskTokenClaims(
                task_id="task-can-1", event_id="evt-can-tok", role="developer",
                workspace_scope="team", team_id="team-alpha", created_by_email="alice@redhat.com",
                expires_at=time.time() + 3015,
            ))
            brain = drv.make_brain()
            blocker = asyncio.create_task(asyncio.sleep(10))
            brain._active_tasks["evt-can-tok"] = blocker
            assert await brain.cancel_active_task("evt-can-tok", "cancelled") is True
            assert await drv.adapter.verify(tok_can) is None, "cancel_active_task must revoke task tokens for event"

            # 2. Brain._close_and_broadcast revokes both task_token and ws_reconnect via revoke_event
            await drv.persist_event("evt-cls-tok")
            tok_cls = await drv.adapter.mint(TaskTokenClaims(
                task_id="task-cls-1", event_id="evt-cls-tok", role="developer",
                workspace_scope="team", team_id="team-alpha", created_by_email="alice@redhat.com",
                expires_at=time.time() + 3015,
            ))
            rec_cls = await drv.adapter.mint_reconnect("dev-cls-1", "evt-cls-tok", "developer")
            await brain._close_and_broadcast("evt-cls-tok", "resolved")
            assert await drv.adapter.verify(tok_cls) is None, "_close_and_broadcast must revoke event task tokens"
            assert await drv.adapter.verify_reconnect(rec_cls) is None, "_close_and_broadcast must revoke event reconnect tokens"

            # 3. queue.py force-close revokes even when cancel_active_task returns False (post-restart Brain)
            await drv.persist_event("evt-fc-tok")
            tok_fc = await drv.adapter.mint(TaskTokenClaims(
                task_id="task-fc-1", event_id="evt-fc-tok", role="developer",
                workspace_scope="team", team_id="team-alpha", created_by_email="alice@redhat.com",
                expires_at=time.time() + 3015,
            ))
            rec_fc = await drv.adapter.mint_reconnect("dev-fc-1", "evt-fc-tok", "developer")
            restarted_brain = drv.make_brain()
            principal = PrincipalContext(resolution="stateless", is_platform_admin=True)
            with (
                patch("src.routes.queue.get_brain", AsyncMock(return_value=restarted_brain)),
                patch("src.auth.is_auth_enabled", return_value=False),
            ):
                resp = await close_event_by_user(
                    event_id="evt-fc-tok",
                    body=CloseRequest(reason="user force-closed"),
                    request=None,
                    blackboard=drv.bb,
                    principal=principal,
                )
            assert resp == {"status": "closed", "event_id": "evt-fc-tok"}
            assert await drv.adapter.verify(tok_fc) is None, "queue force-close must revoke task tokens"
            assert await drv.adapter.verify_reconnect(rec_fc) is None, "queue force-close must revoke reconnect tokens"
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_t24_4001_eviction_and_terminate_agent_revoke_reconnect_tokens(self) -> None:
        """T24: 4001 eviction revokes evicted agent's reconnect_token; terminate_agent(clear_tracking=True) revokes event reconnect."""
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-evict-1")
            # 1. 4001 eviction via replacement WS registration
            old_nonce = await drv.adapter.mint_reg_nonce("evt-evict-1", "developer")
            release_old = asyncio.Event()
            old_reg_done = asyncio.Event()

            async def _old_recv():
                if not old_reg_done.is_set():
                    old_reg_done.set()
                    return _register_frame("dev-old-1", role="developer", event_id="evt-evict-1", ephemeral=True, reg_nonce=old_nonce)
                await release_old.wait()
                raise WebSocketDisconnect()

            old_ws = FakeAgentWS()
            old_ws.receive_json = AsyncMock(side_effect=_old_recv)
            kwargs_old: dict = {"blackboard": drv.bb, "session_store": drv.session_store}
            if "token_port" in inspect.signature(agent_websocket_handler).parameters:
                kwargs_old["token_port"] = drv.adapter
            old_task = asyncio.create_task(agent_websocket_handler(old_ws, drv.registry, drv.bridge, **kwargs_old))  # type: ignore[arg-type]
            await asyncio.sleep(0.05)

            old_ack = next(m for m in old_ws.sent if m.get("type") == "register_ack")
            old_rec_tok = old_ack["reconnect_token"]
            assert await drv.adapter.verify_reconnect(old_rec_tok) is not None

            # Newcomer registers for same (evt-evict-1, developer) -> evicts old_ws with 4001
            new_nonce = await drv.adapter.mint_reg_nonce("evt-evict-1", "developer")
            new_ws = await drv.run_ws_session([
                _register_frame("dev-new-2", role="developer", event_id="evt-evict-1", ephemeral=True, reg_nonce=new_nonce),
            ])
            new_ack = next(m for m in new_ws.sent if m.get("type") == "register_ack")
            new_rec_tok = new_ack["reconnect_token"]

            release_old.set()
            await old_task

            assert any(code == 4001 for code, _ in old_ws.closes)
            assert await drv.adapter.verify_reconnect(old_rec_tok) is None, "4001 eviction must revoke old agent's reconnect_token"
            assert await drv.adapter.verify_reconnect(new_rec_tok) is not None

            # 2. ephemeral_provisioner.terminate_agent(clear_tracking=True) revokes event reconnect tokens
            prov = drv.make_provisioner(use_port_arg=True)
            rec_term = await drv.adapter.mint_reconnect("dev-term-1", "evt-term-1", "developer")
            ws_term = FakeAgentWS()
            await drv.registry.register("dev-term-1", "developer", ws_term, [], "claude", "claude-sonnet-5-5", ephemeral=True, event_id="evt-term-1")
            with patch.object(prov, "_cancel_taskrun", AsyncMock()):
                await prov.terminate_agent("evt-term-1", clear_tracking=True)
            assert await drv.adapter.verify_reconnect(rec_term) is None, "terminate_agent(clear_tracking=True) must revoke reconnect tokens"
        finally:
            await drv.close()


class TestBatchCTokenLifecycleRegressions:
    """Batch C Red-First regressions: H-3, H-4, H-5, H-7, H-9, M-2, M-11, M-15, L-4."""

    @pytest.mark.asyncio
    async def test_h3_replacement_pod_revokes_prior_reconnect_and_1006_rotates_reconnect_token(self, monkeypatch) -> None:
        """H-3: Replacement pod via fresh reg_nonce revokes prior pod's reconnect_token; 1006 reconnect rotates R1 -> R2."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            # Part A: pod-1 disconnects, pod-2 registers for same (event_id, role) with fresh reg_nonce -> R1 revoked
            await drv.persist_event("evt-h3-a")
            nonce1 = await drv.adapter.mint_reg_nonce("evt-h3-a", "developer")
            ws_p1 = await drv.run_ws_session([
                _register_frame("dev-h3-p1", role="developer", event_id="evt-h3-a", ephemeral=True, pod_name="pod-1", reg_nonce=nonce1),
            ])
            ack_p1 = next(m for m in ws_p1.sent if m.get("type") == "register_ack")
            r1 = ack_p1["reconnect_token"]
            assert await drv.adapter.verify_reconnect(r1) == ("dev-h3-p1", "evt-h3-a", "developer")

            # pod-2 connects and stays live
            nonce2 = await drv.adapter.mint_reg_nonce("evt-h3-a", "developer")
            p2_reg_done = asyncio.Event()
            release_p2 = asyncio.Event()

            async def _p2_recv():
                if not p2_reg_done.is_set():
                    p2_reg_done.set()
                    return _register_frame("dev-h3-p2", role="developer", event_id="evt-h3-a", ephemeral=True, pod_name="pod-2", reg_nonce=nonce2)
                await release_p2.wait()
                raise WebSocketDisconnect()

            ws_p2 = FakeAgentWS()
            ws_p2.receive_json = AsyncMock(side_effect=_p2_recv)
            p2_task = asyncio.create_task(
                agent_websocket_handler(ws_p2, drv.registry, drv.bridge, blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter),
            )
            await p2_reg_done.wait()
            await asyncio.sleep(0.05)

            try:
                assert any(m.get("type") == "register_ack" for m in ws_p2.sent)
                assert await drv.adapter.verify_reconnect(r1) is None, "pod-2 registration must revoke disconnected pod-1 reconnect_token"

                ws_stale_p1 = await drv.run_ws_session([
                    _register_frame("dev-h3-p1", role="developer", event_id="evt-h3-a", ephemeral=True, pod_name="pod-1", reconnect_token=r1),
                ])
                assert any(code == 4003 for code, _ in ws_stale_p1.closes), "Stale pod-1 reconnect_token must be rejected with 4003"
                assert not ws_p2.closes, "Stale pod-1 reconnect must NOT evict pod-2 with 4001"
                assert await drv.registry.get_by_id("dev-h3-p2") is not None
            finally:
                release_p2.set()
                await p2_task

            # Part B: 1006 reconnect rotates reconnect_token (mints R2 and revokes R1)
            await drv.persist_event("evt-h3-b")
            nonce_b = await drv.adapter.mint_reg_nonce("evt-h3-b", "developer")
            ws_b1 = await drv.run_ws_session([
                _register_frame("dev-h3-rot", role="developer", event_id="evt-h3-b", ephemeral=True, pod_name="pod-b1", reg_nonce=nonce_b),
            ])
            r_old = next(m for m in ws_b1.sent if m.get("type") == "register_ack")["reconnect_token"]

            ws_b2 = await drv.run_ws_session([
                _register_frame("dev-h3-rot", role="developer", event_id="evt-h3-b", ephemeral=True, pod_name="pod-b1", reconnect_token=r_old),
            ])
            ack_b2 = next(m for m in ws_b2.sent if m.get("type") == "register_ack")
            r_new = ack_b2.get("reconnect_token")
            assert isinstance(r_new, str) and r_new != r_old
            ttl_old = await drv.redis.ttl(f"darwin:ws_reconnect:{hashlib.sha256(r_old.encode('utf-8')).hexdigest()}")
            assert 0 < ttl_old <= 60, f"H3: 1006 reconnect must set grace TTL <= 60s on R1, got {ttl_old}"
            assert await drv.adapter.verify_reconnect(r_new) == ("dev-h3-rot", "evt-h3-b", "developer")

            await drv.adapter.revoke_reconnect(
                "dev-h3-rot", "evt-h3-b", role="developer", exclude_token=r_new, grace_ttl_s=0,
            )
            ws_replay = await drv.run_ws_session([
                _register_frame("dev-h3-rot", role="developer", event_id="evt-h3-b", ephemeral=True, pod_name="pod-b1", reconnect_token=r_old),
            ])
            assert any(code == 4003 for code, _ in ws_replay.closes)
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_h4_ws_pong_renews_reconnect_token_with_throttling(self, monkeypatch) -> None:
        """H-4: WS pong from registered ephemeral pod invokes renew_reconnect (throttled) and extends token TTL."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-h4-ws")
            nonce = await drv.adapter.mint_reg_nonce("evt-h4-ws", "developer")

            renew_mock = AsyncMock()

            class _PortSpy:
                def __getattr__(self, name: str):
                    return getattr(drv.adapter, name)

                async def renew_reconnect(self, agent_id: str, event_id: str) -> None:
                    await renew_mock(agent_id, event_id)

            clock = {"t": 1000.0}
            step = {"i": 0}

            async def _recv():
                step["i"] += 1
                if step["i"] == 1:
                    return _register_frame("dev-h4-ws", role="developer", event_id="evt-h4-ws", ephemeral=True, reg_nonce=nonce)
                if step["i"] == 2:
                    clock["t"] = 1005.0
                    return {"type": "pong"}
                if step["i"] == 3:
                    clock["t"] = 1006.0
                    return {"type": "pong"}
                if step["i"] == 4:
                    clock["t"] = 1350.0
                    return {"type": "pong"}
                raise WebSocketDisconnect()

            ws = FakeAgentWS()
            ws.receive_json = AsyncMock(side_effect=_recv)
            with patch("src.agents.agent_ws_handler.time.monotonic", side_effect=lambda: clock["t"]):
                await agent_websocket_handler(
                    ws,
                    drv.registry,
                    drv.bridge,
                    blackboard=drv.bb,
                    session_store=drv.session_store,
                    token_port=_PortSpy(),  # type: ignore[arg-type]
                )

            assert renew_mock.await_count == 2, f"Expected throttled renew_reconnect (2 calls across 3 pongs), got {renew_mock.await_count}"
            renew_mock.assert_any_await("dev-h4-ws", "evt-h4-ws")

            # Verify TaskTokenRedisAdapter.renew_reconnect extends Redis TTLs
            assert hasattr(drv.adapter, "renew_reconnect"), "TaskTokenRedisAdapter must implement renew_reconnect()"
            rec_tok = await drv.adapter.mint_reconnect("dev-h4-ttl", "evt-h4-ttl", "developer")
            dig = hashlib.sha256(rec_tok.encode("utf-8")).hexdigest()
            keys = (
                f"darwin:ws_reconnect:{dig}",
                "darwin:ws_reconnect_by_agent:dev-h4-ttl",
                "darwin:ws_reconnect_by_event:evt-h4-ttl",
            )
            for k in keys:
                await drv.redis.expire(k, 60)
            await drv.adapter.renew_reconnect("dev-h4-ttl", "evt-h4-ttl")
            for k in keys:
                assert await drv.redis.ttl(k) > 2900
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_h5_unbound_non_ephemeral_sidecar_reconnect_succeeds_in_audit_and_off_modes(self, monkeypatch) -> None:
        """H-5: Non-ephemeral unbound sidecar (event_id='') registers and reconnects in audit/off without 4003."""
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            for mode in ("audit", "off"):
                monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", mode)
                for idx, eid_val in enumerate((None, "")):
                    aid = f"dev-unbound-{mode}-{idx}"
                    ws1 = await drv.run_ws_session([
                        _register_frame(aid, role="developer", event_id=eid_val, ephemeral=False, pod_name=""),
                    ])
                    ack1 = next((m for m in ws1.sent if m.get("type") == "register_ack"), None)
                    assert ack1 is not None and not ws1.closes
                    rec_tok = ack1.get("reconnect_token")
                    assert isinstance(rec_tok, str) and len(rec_tok) >= 32

                    ws2 = await drv.run_ws_session([
                        _register_frame(aid, role="developer", event_id=eid_val, ephemeral=False, pod_name="", reconnect_token=rec_tok),
                    ])
                    assert not ws2.closes, f"Unbound sidecar reconnect rejected in mode={mode}: {ws2.closes}"
                    assert any(m.get("type") == "register_ack" for m in ws2.sent)
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_h7_reg_nonce_not_consumed_on_mint_reconnect_error_or_early_ws_drop(self, monkeypatch) -> None:
        """H-7: reg_nonce must remain unconsumed if mint_reconnect raises RedisError or WS drops before register_ack."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            # Part A: mint_reconnect raises RedisError -> 1013, nonce still valid for retry
            await drv.persist_event("evt-h7-a")
            nonce_a = await drv.adapter.mint_reg_nonce("evt-h7-a", "developer")
            with patch.object(drv.adapter, "mint_reconnect", AsyncMock(side_effect=RedisError("redis down"))):
                ws_err = await drv.run_ws_session([
                    _register_frame("dev-h7-a", role="developer", event_id="evt-h7-a", ephemeral=True, reg_nonce=nonce_a),
                ])
            assert any(code == 1013 for code, _ in ws_err.closes)
            assert not any(m.get("type") == "register_ack" for m in ws_err.sent)

            ws_retry_a = await drv.run_ws_session([
                _register_frame("dev-h7-a", role="developer", event_id="evt-h7-a", ephemeral=True, reg_nonce=nonce_a),
            ])
            assert any(m.get("type") == "register_ack" for m in ws_retry_a.sent), (
                f"Retry after mint_reconnect RedisError failed (nonce consumed prematurely): closes={ws_retry_a.closes}"
            )
            assert not ws_retry_a.closes

            ws_replay_a = await drv.run_ws_session([
                _register_frame("dev-h7-a", role="developer", event_id="evt-h7-a", ephemeral=True, reg_nonce=nonce_a),
            ])
            assert any(code == 4003 for code, _ in ws_replay_a.closes)

            # Part B: WS drops before register_ack is sent -> nonce still valid for retry
            await drv.persist_event("evt-h7-b")
            nonce_b = await drv.adapter.mint_reg_nonce("evt-h7-b", "developer")
            ws_drop = FakeAgentWS([
                _register_frame("dev-h7-b", role="developer", event_id="evt-h7-b", ephemeral=True, reg_nonce=nonce_b),
            ])

            async def _drop_on_ack(payload: dict) -> None:
                if payload.get("type") == "register_ack":
                    raise WebSocketDisconnect()
                ws_drop.sent.append(dict(payload))

            ws_drop.send_json = AsyncMock(side_effect=_drop_on_ack)  # type: ignore[method-assign]
            await agent_websocket_handler(
                ws_drop, drv.registry, drv.bridge, blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,  # type: ignore[arg-type]
            )

            ws_retry_b = await drv.run_ws_session([
                _register_frame("dev-h7-b", role="developer", event_id="evt-h7-b", ephemeral=True, reg_nonce=nonce_b),
            ])
            assert any(m.get("type") == "register_ack" for m in ws_retry_b.sent), (
                f"Retry after pre-ack WS drop failed (nonce consumed prematurely): closes={ws_retry_b.closes}"
            )
            assert not ws_retry_b.closes
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_h9_mark_idle_with_stale_task_id_does_not_clear_newer_busy_task(self) -> None:
        """H-9: registry.mark_idle does not clear busy when conn.current_task_id has moved to a newer task."""
        from src.agents.dispatch import consume_wake_task

        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            ws = FakeAgentWS()
            await drv.registry.register("dev-h9-1", "developer", ws, [], "claude", "claude-sonnet-5-5", ephemeral=True, event_id="evt-h9")
            await drv.registry.mark_busy("dev-h9-1", "evt-h9", "task-old-1", role="developer")
            q_old = drv.bridge.create_queue("task-old-1")

            wake_coro = asyncio.create_task(
                consume_wake_task(
                    bridge=drv.bridge,
                    registry=drv.registry,
                    agent_id="dev-h9-1",
                    task_id="task-old-1",
                    event_id="evt-h9",
                    role="developer",
                ),
            )
            await asyncio.sleep(0)

            # Agent moves to newer task before old task finishes cleanup
            await drv.registry.mark_busy("dev-h9-1", "evt-h9", "task-new-2", role="developer")
            q_old.put_nowait({"type": "result", "task_id": "task-old-1", "status": "success", "output": "old done"})
            await wake_coro

            conn = await drv.registry.get_by_id("dev-h9-1")
            assert conn is not None
            assert conn.busy is True, "Finishing stale task-old-1 cleared busy on newer task-new-2"
            assert conn.current_task_id == "task-new-2"

            # Direct mark_idle signature and guard
            assert "task_id" in inspect.signature(drv.registry.mark_idle).parameters
            await drv.registry.mark_idle("dev-h9-1", task_id="task-old-1")  # type: ignore[call-arg]
            assert conn.busy is True and conn.current_task_id == "task-new-2"

            await drv.registry.mark_idle("dev-h9-1", task_id="task-new-2")  # type: ignore[call-arg]
            assert conn.busy is False and conn.current_task_id is None
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_m2_m11_enforce_missing_port_and_redis_errors_fail_closed(self, monkeypatch) -> None:
        """M-2 & M-11: token_port is None in enforce closes 1013; verify_reconnect RedisError closes 1013; mint failure in enforce yields wake_rejected/1013."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        iam_runtime.reset_iam_runtime()
        try:
            await drv.persist_event("evt-m2-m11")

            # M-2: token_port is None (and runtime port is None) in enforce mode -> close 1013
            ws_none = await drv.run_ws_session(
                [_register_frame("dev-m2-none", role="developer", event_id="evt-m2-m11", ephemeral=True)],
                pass_token_port=False,
            )
            assert any(code == 1013 for code, _ in ws_none.closes), f"Expected 1013 when token_port is None in enforce mode, got {ws_none.closes}"
            assert not any(m.get("type") == "register_ack" for m in ws_none.sent)
            assert await drv.registry.get_by_id("dev-m2-none") is None

            # M-11a: verify_reconnect RedisError during reconnect_token handshake -> 1013
            drv.install_runtime_port()
            with patch.object(drv.adapter, "verify_reconnect", AsyncMock(side_effect=RedisError("redis down"))):
                ws_rec_err = await drv.run_ws_session([
                    _register_frame("dev-m11-rec", role="developer", event_id="evt-m2-m11", ephemeral=True, reconnect_token="some-rec-tok"),
                ])
            assert any(code == 1013 for code, _ in ws_rec_err.closes)
            assert not any(m.get("type") == "register_ack" for m in ws_rec_err.sent)

            # M-11b: wake_register mint failure in enforce -> wake_rejected
            nonce_w = await drv.adapter.mint_reg_nonce("evt-m2-m11", "developer")
            with patch.object(drv.adapter, "mint", AsyncMock(side_effect=RedisError("mint failed"))):
                ws_wake_err = await drv.run_ws_session([
                    _register_frame("dev-m11-wake", role="developer", event_id="evt-m2-m11", ephemeral=True, reg_nonce=nonce_w),
                    _wake_frame("wake-m11-err", event_id="evt-m2-m11", role="developer"),
                ])
            assert any(m.get("type") == "wake_rejected" and m.get("task_id") == "wake-m11-err" for m in ws_wake_err.sent)
            assert not any(m.get("type") == "wake_ack" for m in ws_wake_err.sent)
            assert drv.bridge.get_queue("wake-m11-err") is None
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_m15_l4_provisioner_redis_error_retry_and_poison_loop_revokes_reconnect(self, monkeypatch) -> None:
        """M-15 (provisioner) & L-4: RedisError in _trigger_taskrun uses INFRA_SENTINEL retry path; poisoned recycle revokes reconnect."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            # M-15: RedisError in _trigger_taskrun caught by ensure_agent -> INFRA_SENTINEL
            failing_port = MagicMock()
            failing_port.mint_reg_nonce = AsyncMock(side_effect=RedisError("redis unavailable"))
            failing_port.revoke_reconnect = AsyncMock()
            failing_port.revoke_event = AsyncMock()
            prov = EphemeralProvisioner(
                registry=drv.registry,
                event_listener_url="http://tekton-el.darwin.svc:8080",
                deadline_sec=1.0,
                poll_interval_sec=0.05,
                stall_timeout_sec=0.5,
                token_port=failing_port,
                nonce_secret_port=MagicMock(create_nonce_secret=AsyncMock(), delete_nonce_secret=AsyncMock()),
            )
            with (
                patch("src.agents.ephemeral_provisioner.asyncio.sleep", AsyncMock()),
                patch.object(prov, "_cancel_taskrun", AsyncMock()),
            ):
                res = await prov.ensure_agent("evt-m15-prov", model="claude-sonnet-5-5", cli="claude", role="developer")
            assert res == INFRA_SENTINEL

            # L-4: Poisoned-pod recycle loop in ensure_agent calls revoke_reconnect(conn.agent_id, event_id)
            rec_tok = await drv.adapter.mint_reconnect("dev-poison-l4", "evt-l4", "developer")
            ws_poison = FakeAgentWS()
            await drv.registry.register(
                "dev-poison-l4", "developer", ws_poison, [], "claude", "claude-sonnet-5-5",
                ephemeral=True, event_id="evt-l4", pod_name="pod-poison-l4",
            )
            await drv.registry.mark_agent_poisoned("dev-poison-l4")

            prov_l4 = drv.make_provisioner(use_port_arg=True)
            with (
                patch.object(prov_l4, "_spawn", AsyncMock()),
                patch.object(prov_l4, "_wait_for_registration", AsyncMock(side_effect=asyncio.TimeoutError("stop"))),
                patch.object(prov_l4, "_cancel_taskrun", AsyncMock()),
                patch("src.agents.ephemeral_provisioner.asyncio.sleep", AsyncMock()),
            ):
                await prov_l4.ensure_agent("evt-l4", role="developer")
            assert await drv.adapter.verify_reconnect(rec_tok) is None, "Poisoned-pod recycle loop must revoke_reconnect"
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_m15_brain_handle_wake_task_pre_consume_error_and_cleanup_stale_without_provisioner(self) -> None:
        """M-15 (Brain): handle_wake_task pre-consume error cleans up busy/queue/token; _cleanup_stale_events clears/revokes even when _ephemeral_provisioner is None."""
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            # 1. handle_wake_task pre-consume RedisError cleans up busy, queue, and task_token
            await drv.persist_event("evt-m15-wake")
            ws = FakeAgentWS()
            await drv.registry.register(
                "dev-m15-wake", "developer", ws, [], "claude", "claude-sonnet-5-5",
                ephemeral=True, event_id="evt-m15-wake",
            )
            await drv.registry.mark_busy("dev-m15-wake", "evt-m15-wake", "wake-m15-1", role="developer")
            drv.bridge.create_queue("wake-m15-1")
            tok = await drv.adapter.mint(TaskTokenClaims(
                task_id="wake-m15-1",
                event_id="evt-m15-wake",
                role="developer",
                workspace_scope="team",
                team_id="team-alpha",
                created_by_email="alice@redhat.com",
                expires_at=time.time() + 3015,
            ))

            brain = drv.make_brain()
            with (
                patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)),
                patch.object(drv.bb, "get_event", AsyncMock(side_effect=RedisError("bb lookup failed"))),
            ):
                try:
                    await brain.handle_wake_task(
                        {"event_id": "evt-m15-wake", "role": "developer", "task_id": "wake-m15-1"},
                        "dev-m15-wake",
                    )
                except RedisError:
                    pass

            conn = await drv.registry.get_by_id("dev-m15-wake")
            assert conn is not None and conn.busy is False, "handle_wake_task pre-consume error must mark agent idle"
            assert drv.bridge.get_queue("wake-m15-1") is None, "handle_wake_task pre-consume error must delete queue"
            assert await drv.adapter.verify(tok) is None, "handle_wake_task pre-consume error must revoke task_token"

            # 2. _cleanup_stale_events runs session_store.clear_event & token_port.revoke_event even with _ephemeral_provisioner is None
            await drv.persist_event("evt-m15-stale")
            await drv.bb.append_turn(
                "evt-m15-stale",
                ConversationTurn(turn=2, actor="developer", action="execute", thoughts="stale work", status=MessageStatus.EVALUATED),
            )
            await drv.session_store.put(
                "evt-m15-stale", "developer", "sess-stale-1", mode="investigate",
                team_id="team-alpha", workspace_scope="team",
            )
            tok_s = await drv.adapter.mint(TaskTokenClaims(
                task_id="task-stale-1",
                event_id="evt-m15-stale",
                role="developer",
                workspace_scope="team",
                team_id="team-alpha",
                created_by_email="alice@redhat.com",
                expires_at=time.time() + 3015,
            ))
            rec_s = await drv.adapter.mint_reconnect("dev-stale-1", "evt-m15-stale", "developer")

            brain2 = drv.make_brain()
            assert brain2._ephemeral_provisioner is None
            await brain2._cleanup_stale_events()

            assert await drv.session_store.get(
                "evt-m15-stale", "developer", team_id="team-alpha", workspace_scope="team",
            ) is None, "_cleanup_stale_events must clear durable sessions even when _ephemeral_provisioner is None"
            assert await drv.adapter.verify(tok_s) is None
            assert await drv.adapter.verify_reconnect(rec_s) is None
        finally:
            await drv.close()


class TestRound2ReviewRegressions:
    """Round 2 Code Review Red-First regressions: RR-H1, RR-H2, RR-H3, RR-M2, RR-L6."""

    @pytest.mark.asyncio
    async def test_rr_h1a_concurrent_ws_registrations_same_reg_nonce_serialized_single_winner(
        self, monkeypatch,
    ) -> None:
        """RR-H1(a): Concurrent WS registrations with the same reg_nonce serialize so only one wins and keeps valid R1."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-rr-h1a")
            nonce = await drv.adapter.mint_reg_nonce("evt-rr-h1a", "developer")

            release1 = asyncio.Event()
            release2 = asyncio.Event()
            reg1_sent = False
            reg2_sent = False

            async def _recv1():
                nonlocal reg1_sent
                if not reg1_sent:
                    reg1_sent = True
                    return _register_frame(
                        "dev-rr-h1a-1", role="developer", event_id="evt-rr-h1a",
                        ephemeral=True, pod_name="pod-1", reg_nonce=nonce,
                    )
                await release1.wait()
                raise WebSocketDisconnect()

            async def _recv2():
                nonlocal reg2_sent
                if not reg2_sent:
                    reg2_sent = True
                    return _register_frame(
                        "dev-rr-h1a-2", role="developer", event_id="evt-rr-h1a",
                        ephemeral=True, pod_name="pod-2", reg_nonce=nonce,
                    )
                await release2.wait()
                raise WebSocketDisconnect()

            ws1 = FakeAgentWS()
            ws1.receive_json = AsyncMock(side_effect=_recv1)
            ws2 = FakeAgentWS()
            ws2.receive_json = AsyncMock(side_effect=_recv2)

            t1 = asyncio.create_task(
                agent_websocket_handler(
                    ws1, drv.registry, drv.bridge,  # type: ignore[arg-type]
                    blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
                ),
            )
            t2 = asyncio.create_task(
                agent_websocket_handler(
                    ws2, drv.registry, drv.bridge,  # type: ignore[arg-type]
                    blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
                ),
            )

            try:
                deadline = asyncio.get_running_loop().time() + 2.0
                while asyncio.get_running_loop().time() < deadline:
                    done1 = bool(ws1.closes or any(m.get("type") == "register_ack" for m in ws1.sent))
                    done2 = bool(ws2.closes or any(m.get("type") == "register_ack" for m in ws2.sent))
                    if done1 and done2:
                        break
                    await asyncio.sleep(0.01)
                await asyncio.sleep(0.05)

                acks = [
                    (aid, ws)
                    for aid, ws in (("dev-rr-h1a-1", ws1), ("dev-rr-h1a-2", ws2))
                    if any(m.get("type") == "register_ack" for m in ws.sent)
                ]
                assert len(acks) == 1, (
                    f"Expected exactly 1 winner sending register_ack, got {len(acks)}: "
                    f"ws1(sent={ws1.sent}, closes={ws1.closes}), ws2(sent={ws2.sent}, closes={ws2.closes})"
                )
                winner_aid, winner_ws = acks[0]
                loser_ws = ws2 if winner_ws is ws1 else ws1

                assert not winner_ws.closes, f"Winner {winner_aid} was closed/evicted: {winner_ws.closes}"
                assert any(code == 4003 for code, _ in loser_ws.closes), (
                    f"Loser must be rejected with 4003, got {loser_ws.closes}"
                )
                assert not any(m.get("type") == "register_ack" for m in loser_ws.sent), (
                    f"Loser must never receive register_ack, got {loser_ws.sent}"
                )

                winner_ack = next(m for m in winner_ws.sent if m.get("type") == "register_ack")
                winner_tok = winner_ack.get("reconnect_token")
                assert isinstance(winner_tok, str) and len(winner_tok) >= 32
                assert await drv.adapter.verify_reconnect(winner_tok) == (
                    winner_aid, "evt-rr-h1a", "developer",
                ), "Loser wiped winner's reconnect_token"

                ephemerals = await drv.registry.get_ephemerals("evt-rr-h1a")
                assert [c.agent_id for c in ephemerals] == [winner_aid]
            finally:
                release1.set()
                release2.set()
                await asyncio.gather(t1, t2, return_exceptions=True)
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_rr_h1b_consume_reg_nonce_runs_before_send_json_register_ack_on_failure(
        self, monkeypatch,
    ) -> None:
        """RR-H1(b): consume_reg_nonce runs before send_json(register_ack) so failed consume never leaks reconnect_token."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-rr-h1b")

            # 1. consume_reg_nonce returns None -> 4003, NO register_ack / reconnect_token sent
            nonce_none = await drv.adapter.mint_reg_nonce("evt-rr-h1b", "developer")
            order_none: list[str] = []

            async def _consume_none(_nonce: str):
                order_none.append("consume_reg_nonce")
                return None

            ws_none = FakeAgentWS([
                _register_frame("dev-rr-h1b-none", role="developer", event_id="evt-rr-h1b", ephemeral=True, reg_nonce=nonce_none),
            ])

            async def _send_none(payload: dict) -> None:
                if payload.get("type") == "register_ack":
                    order_none.append("send_register_ack")
                ws_none.sent.append(dict(payload))

            ws_none.send_json = AsyncMock(side_effect=_send_none)  # type: ignore[method-assign]
            with patch.object(drv.adapter, "consume_reg_nonce", side_effect=_consume_none):
                await agent_websocket_handler(
                    ws_none, drv.registry, drv.bridge,  # type: ignore[arg-type]
                    blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
                )

            assert any(code == 4003 for code, _ in ws_none.closes), f"Expected 4003 close, got {ws_none.closes}"
            assert not any(m.get("type") == "register_ack" for m in ws_none.sent), (
                f"Sidecar received register_ack/reconnect_token before consume_reg_nonce failed: {ws_none.sent}"
            )
            assert "consume_reg_nonce" in order_none
            assert "send_register_ack" not in order_none

            # 2. consume_reg_nonce raises RedisError in enforce -> 1013, NO register_ack / reconnect_token sent
            nonce_err = await drv.adapter.mint_reg_nonce("evt-rr-h1b", "developer")
            ws_err = FakeAgentWS([
                _register_frame("dev-rr-h1b-err", role="developer", event_id="evt-rr-h1b", ephemeral=True, reg_nonce=nonce_err),
            ])
            with patch.object(drv.adapter, "consume_reg_nonce", AsyncMock(side_effect=RedisError("redis down"))):
                await agent_websocket_handler(
                    ws_err, drv.registry, drv.bridge,  # type: ignore[arg-type]
                    blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
                )

            assert any(code == 1013 for code, _ in ws_err.closes), f"Expected 1013 close, got {ws_err.closes}"
            assert not any(m.get("type") == "register_ack" for m in ws_err.sent), (
                f"Sidecar received register_ack/reconnect_token before 1013 close: {ws_err.sent}"
            )

            # 3. Normal success: consume_reg_nonce executes BEFORE send_json(register_ack)
            nonce_ok = await drv.adapter.mint_reg_nonce("evt-rr-h1b", "developer")
            order_ok: list[str] = []
            orig_consume = drv.adapter.consume_reg_nonce

            async def _spy_consume(n: str):
                order_ok.append("consume_reg_nonce")
                return await orig_consume(n)

            ws_ok = FakeAgentWS([
                _register_frame("dev-rr-h1b-ok", role="developer", event_id="evt-rr-h1b", ephemeral=True, reg_nonce=nonce_ok),
            ])

            async def _spy_send_ok(payload: dict) -> None:
                if payload.get("type") == "register_ack":
                    order_ok.append("send_register_ack")
                ws_ok.sent.append(dict(payload))

            ws_ok.send_json = AsyncMock(side_effect=_spy_send_ok)  # type: ignore[method-assign]
            with patch.object(drv.adapter, "consume_reg_nonce", side_effect=_spy_consume):
                await agent_websocket_handler(
                    ws_ok, drv.registry, drv.bridge,  # type: ignore[arg-type]
                    blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
                )

            assert not ws_ok.closes
            assert order_ok.index("consume_reg_nonce") < order_ok.index("send_register_ack"), (
                f"consume_reg_nonce must execute before send_json(register_ack), got order={order_ok}"
            )
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_rr_h2_reconnect_preserves_prior_token_on_mint_or_send_failure_and_rotates_on_success(
        self, monkeypatch,
    ) -> None:
        """RR-H2: On auth_kind=='reconnect', mint_reconnect RedisError or send_json failure preserves R1 for retry; success revokes R1 after ack."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-rr-h2")
            nonce = await drv.adapter.mint_reg_nonce("evt-rr-h2", "developer")
            ws0 = await drv.run_ws_session([
                _register_frame("dev-rr-h2", role="developer", event_id="evt-rr-h2", ephemeral=True, pod_name="pod-h2", reg_nonce=nonce),
            ])
            r1 = next(m for m in ws0.sent if m.get("type") == "register_ack")["reconnect_token"]
            assert await drv.adapter.verify_reconnect(r1) == ("dev-rr-h2", "evt-rr-h2", "developer")

            # 1. mint_reconnect raises RedisError in enforce -> 1013, R1 stays valid for 1006 retry
            with patch.object(drv.adapter, "mint_reconnect", AsyncMock(side_effect=RedisError("redis down"))):
                ws_mint_err = await drv.run_ws_session([
                    _register_frame("dev-rr-h2", role="developer", event_id="evt-rr-h2", ephemeral=True, pod_name="pod-h2", reconnect_token=r1),
                ])
            assert any(code == 1013 for code, _ in ws_mint_err.closes)
            assert await drv.adapter.verify_reconnect(r1) == ("dev-rr-h2", "evt-rr-h2", "developer"), (
                "R1 was revoked before mint_reconnect succeeded"
            )

            # Retry 1006 with R1 succeeds -> R2 valid, R1 revoked only AFTER register_ack succeeds
            r1_valid_during_ack: list[bool] = []
            ws_retry_a = FakeAgentWS([
                _register_frame("dev-rr-h2", role="developer", event_id="evt-rr-h2", ephemeral=True, pod_name="pod-h2", reconnect_token=r1),
            ])

            async def _spy_ack_a(payload: dict) -> None:
                if payload.get("type") == "register_ack":
                    r1_valid_during_ack.append(await drv.adapter.verify_reconnect(r1) is not None)
                ws_retry_a.sent.append(dict(payload))

            ws_retry_a.send_json = AsyncMock(side_effect=_spy_ack_a)  # type: ignore[method-assign]
            await agent_websocket_handler(
                ws_retry_a, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            )
            assert not ws_retry_a.closes
            assert r1_valid_during_ack == [True], "R1 must not be revoked until register_ack send succeeds"
            r2 = next(m for m in ws_retry_a.sent if m.get("type") == "register_ack")["reconnect_token"]
            assert r2 != r1
            assert await drv.adapter.verify_reconnect(r2) == ("dev-rr-h2", "evt-rr-h2", "developer")
            ttl_r1 = await drv.redis.ttl(f"darwin:ws_reconnect:{hashlib.sha256(r1.encode('utf-8')).hexdigest()}")
            assert 0 < ttl_r1 <= 60, f"H3: R1 must get grace TTL <= 60s after 1006 rotation, got {ttl_r1}"

            # 2. send_json(register_ack) raises -> R2 stays valid for subsequent 1006 retry
            ws_send_fail = FakeAgentWS([
                _register_frame("dev-rr-h2", role="developer", event_id="evt-rr-h2", ephemeral=True, pod_name="pod-h2", reconnect_token=r2),
            ])

            async def _fail_ack(payload: dict) -> None:
                if payload.get("type") == "register_ack":
                    raise WebSocketDisconnect()
                ws_send_fail.sent.append(dict(payload))

            ws_send_fail.send_json = AsyncMock(side_effect=_fail_ack)  # type: ignore[method-assign]
            await agent_websocket_handler(
                ws_send_fail, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            )
            assert await drv.adapter.verify_reconnect(r2) == ("dev-rr-h2", "evt-rr-h2", "developer"), (
                "R2 was revoked even though send_json(register_ack) failed"
            )

            # Retry 1006 with R2 succeeds -> R3 valid, R2 revoked
            ws_retry_b = await drv.run_ws_session([
                _register_frame("dev-rr-h2", role="developer", event_id="evt-rr-h2", ephemeral=True, pod_name="pod-h2", reconnect_token=r2),
            ])
            assert not ws_retry_b.closes
            r3 = next(m for m in ws_retry_b.sent if m.get("type") == "register_ack")["reconnect_token"]
            assert r3 != r2
            assert await drv.adapter.verify_reconnect(r3) == ("dev-rr-h2", "evt-rr-h2", "developer")
            ttl_r2 = await drv.redis.ttl(f"darwin:ws_reconnect:{hashlib.sha256(r2.encode('utf-8')).hexdigest()}")
            assert 0 < ttl_r2 <= 60, f"H3: R2 must get grace TTL <= 60s after 1006 rotation, got {ttl_r2}"
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_rr_h3_stale_ws_resuming_from_get_event_after_eviction_preserves_newcomer_reconnect_token(
        self, monkeypatch,
    ) -> None:
        """RR-H3: ws1 paused in blackboard.get_event and evicted by ws2 must NOT revoke ws2's R2 on resume."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-rr-h3")
            nonce1 = await drv.adapter.mint_reg_nonce("evt-rr-h3", "developer")
            nonce2 = await drv.adapter.mint_reg_nonce("evt-rr-h3", "developer")

            ws1_in_get_event = asyncio.Event()
            release_ws1_get_event = asyncio.Event()
            release_ws2 = asyncio.Event()
            get_event_calls = 0
            orig_get_event = drv.bb.get_event

            async def _gated_get_event(eid: str):
                nonlocal get_event_calls
                get_event_calls += 1
                if get_event_calls == 1:
                    ws1_in_get_event.set()
                    await release_ws1_get_event.wait()
                return await orig_get_event(eid)

            drv.bb.get_event = _gated_get_event  # type: ignore[method-assign]

            ws1 = FakeAgentWS([
                _register_frame("dev-rr-h3-old", role="developer", event_id="evt-rr-h3", ephemeral=True, pod_name="pod-old", reg_nonce=nonce1),
            ])
            ws2_reg_sent = False

            async def _ws2_recv():
                nonlocal ws2_reg_sent
                if not ws2_reg_sent:
                    ws2_reg_sent = True
                    return _register_frame("dev-rr-h3-new", role="developer", event_id="evt-rr-h3", ephemeral=True, pod_name="pod-new", reg_nonce=nonce2)
                await release_ws2.wait()
                raise WebSocketDisconnect()

            ws2 = FakeAgentWS()
            ws2.receive_json = AsyncMock(side_effect=_ws2_recv)

            t1 = asyncio.create_task(
                agent_websocket_handler(
                    ws1, drv.registry, drv.bridge,  # type: ignore[arg-type]
                    blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
                ),
            )
            await ws1_in_get_event.wait()

            t2 = asyncio.create_task(
                agent_websocket_handler(
                    ws2, drv.registry, drv.bridge,  # type: ignore[arg-type]
                    blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
                ),
            )
            try:
                deadline = asyncio.get_running_loop().time() + 2.0
                while asyncio.get_running_loop().time() < deadline:
                    if any(m.get("type") == "register_ack" for m in ws2.sent):
                        break
                    await asyncio.sleep(0.01)

                assert any(code == 4001 for code, _ in ws1.closes), f"Expected ws1 evicted with 4001, got {ws1.closes}"
                ack2 = next(m for m in ws2.sent if m.get("type") == "register_ack")
                r2 = ack2["reconnect_token"]
                assert await drv.adapter.verify_reconnect(r2) == ("dev-rr-h3-new", "evt-rr-h3", "developer")

                # Resume ws1 from get_event after ws2 completed register_ack
                release_ws1_get_event.set()
                await t1

                assert await drv.adapter.verify_reconnect(r2) == ("dev-rr-h3-new", "evt-rr-h3", "developer"), (
                    "Resuming evicted ws1 from get_event revoked ws2's reconnect_token R2"
                )
                conn = await drv.registry.get_by_id("dev-rr-h3-new")
                assert conn is not None and conn.ws is ws2
                assert not ws2.closes
            finally:
                release_ws1_get_event.set()
                release_ws2.set()
                await asyncio.gather(t1, t2, return_exceptions=True)
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_rr_m2_expired_reconnect_non_string_creds_and_dispatch_mint_error(self, monkeypatch) -> None:
        """RR-M2: Expired reconnect_token -> 4003; non-string creds -> 4003; dispatch mint RedisError raises in enforce & falls back in audit."""
        from src.agents.dispatch import dispatch_to_agent

        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-rr-m2")

            # 1. Expired reconnect_token closes WS with 4003 in both audit and enforce
            rec_exp = await drv.adapter.mint_reconnect("dev-m2-exp", "evt-rr-m2", "developer")
            rec_dig = hashlib.sha256(rec_exp.encode("utf-8")).hexdigest()
            await drv.redis.pexpire(f"darwin:ws_reconnect:{rec_dig}", 1)
            await asyncio.sleep(0.05)
            for mode in ("audit", "enforce"):
                monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", mode)
                ws_exp = await drv.run_ws_session([
                    _register_frame("dev-m2-exp", role="developer", event_id="evt-rr-m2", ephemeral=True, reconnect_token=rec_exp),
                ])
                assert any(code == 4003 for code, _ in ws_exp.closes), f"Expected 4003 on expired reconnect_token in {mode}"
                assert not any(m.get("type") == "register_ack" for m in ws_exp.sent)

            # 2. Non-string reg_nonce / reconnect_token closes WS with 4003
            for mode in ("audit", "enforce"):
                monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", mode)
                for bad_val in (123, {"nested": "obj"}, ["arr"]):
                    frame_n = _register_frame("dev-m2-nstr", role="developer", event_id="evt-rr-m2", ephemeral=True)
                    frame_n["reg_nonce"] = bad_val
                    ws_n = await drv.run_ws_session([frame_n])
                    assert any(code == 4003 for code, _ in ws_n.closes), f"Expected 4003 for non-string reg_nonce={bad_val!r}"
                    assert not any(m.get("type") == "register_ack" for m in ws_n.sent)

                    frame_r = _register_frame("dev-m2-rstr", role="developer", event_id="evt-rr-m2", ephemeral=True)
                    frame_r["reconnect_token"] = bad_val
                    ws_r = await drv.run_ws_session([frame_r])
                    assert any(code == 4003 for code, _ in ws_r.closes), f"Expected 4003 for non-string reconnect_token={bad_val!r}"
                    assert not any(m.get("type") == "register_ack" for m in ws_r.sent)

            # 3. dispatch_to_agent mint RedisError raises in enforce and falls back in audit
            ws_disp = FakeAgentWS()
            await drv.registry.register("dev-m2-disp", "developer", ws_disp, [], "claude", "claude-sonnet-5-5")

            async def _reply_disp(payload: dict) -> None:
                ws_disp.sent.append(dict(payload))
                if payload.get("type") == "task":
                    drv.bridge.put(payload["task_id"], {
                        "type": "result",
                        "task_id": payload["task_id"],
                        "status": "success",
                        "output": "audit-fallback-ok",
                        "source": "stdout",
                    })

            ws_disp.send_json = AsyncMock(side_effect=_reply_disp)  # type: ignore[method-assign]
            with patch.object(drv.adapter, "mint", AsyncMock(side_effect=RedisError("mint down"))):
                monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
                with pytest.raises(RedisError):
                    await dispatch_to_agent(
                        drv.registry, drv.bridge, "developer", "evt-rr-m2", "check",
                        workspace_scope="team", team_id="team-alpha",
                    )

                monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "audit")
                out, _ = await dispatch_to_agent(
                    drv.registry, drv.bridge, "developer", "evt-rr-m2", "check",
                    workspace_scope="team", team_id="team-alpha",
                )
            assert out == "audit-fallback-ok"
            assert "task_token" not in ws_disp.sent[-1]
        finally:
            await drv.close()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("exc_factory", [
        pytest.param(lambda: RedisError("redis down"), id="RedisError"),
        pytest.param(lambda: TimeoutError("socket timed out"), id="TimeoutError"),
        pytest.param(lambda: OSError("connection reset"), id="OSError"),
    ])
    async def test_rr_l6_brain_run_agent_task_catches_redis_timeout_os_errors(self, exc_factory) -> None:
        """RR-L6: Brain._run_agent_task catches (RedisError, TimeoutError, OSError) and defers safely."""
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-rr-l6-run", workspace_scope="team", team_id="team-alpha")
            ws = FakeAgentWS()
            await drv.registry.register("dev-l6-run", "developer", ws, [], "claude", "claude-sonnet-5-5")

            brain = drv.make_brain()
            brain._defer_event_safely = AsyncMock()  # type: ignore[method-assign]

            with (
                patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)),
                patch("src.agents.brain.dispatch_to_agent", AsyncMock(side_effect=exc_factory())),
            ):
                await brain._run_agent_task(
                    "evt-rr-l6-run", "developer", MagicMock(), "task", "", 1, mode="investigate",
                )
            assert brain._agent_error_streak.get("evt-rr-l6-run", 0) >= 1
            brain._defer_event_safely.assert_awaited_once()
        finally:
            await drv.close()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("exc_factory", [
        pytest.param(lambda: RedisError("redis down"), id="RedisError"),
        pytest.param(lambda: TimeoutError("socket timed out"), id="TimeoutError"),
        pytest.param(lambda: OSError("connection reset"), id="OSError"),
    ])
    async def test_rr_l6_brain_send_to_agent_catches_redis_timeout_os_errors(self, exc_factory) -> None:
        """RR-L6: Brain.send_to_agent catches (RedisError, TimeoutError, OSError) and returns Error string."""
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-rr-l6-send", workspace_scope="team", team_id="team-alpha")
            await drv.session_store.put(
                "evt-rr-l6-send", "developer", "sess-l6", mode="message",
                team_id="team-alpha", workspace_scope="team",
            )
            ws = FakeAgentWS()
            await drv.registry.register("dev-l6-send", "developer", ws, [], "claude", "claude-sonnet-5-5")
            await drv.registry.mark_busy("dev-l6-send", "evt-rr-l6-send", "prior-l6", role="developer")

            brain = drv.make_brain()
            with (
                patch("src.dependencies.get_registry_and_bridge", return_value=(drv.registry, drv.bridge)),
                patch("src.agents.brain.dispatch_to_agent", AsyncMock(side_effect=exc_factory())),
            ):
                out = await brain.send_to_agent("evt-rr-l6-send", "developer", "follow up")
            assert isinstance(out, str) and out.startswith("Error:"), (
                f"send_to_agent must return Error string, got {out!r}"
            )
        finally:
            await drv.close()


class TestRound3ReviewRegressions:
    """Round 3 Code Review Red-First regressions: R3-H1, R3-H2, R3-M1, R3-L4, R3-L5, L305-315."""

    @pytest.mark.asyncio
    async def test_r3_h1_audit_consume_reg_nonce_redis_error_keeps_socket_registered_and_reconnect_valid(
        self, monkeypatch,
    ) -> None:
        """R3-H1: In audit mode, consume_reg_nonce RedisError during ack must keep socket registered and new_rec valid."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "audit")
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-r3-h1")
            nonce = await drv.adapter.mint_reg_nonce("evt-r3-h1", "developer")

            ack_sent = asyncio.Event()
            release = asyncio.Event()
            reg_sent = False

            async def _recv():
                nonlocal reg_sent
                if not reg_sent:
                    reg_sent = True
                    return _register_frame(
                        "dev-r3-h1",
                        role="developer",
                        event_id="evt-r3-h1",
                        ephemeral=True,
                        pod_name="pod-r3-h1",
                        reg_nonce=nonce,
                    )
                await release.wait()
                raise WebSocketDisconnect()

            ws = FakeAgentWS()
            ws.receive_json = AsyncMock(side_effect=_recv)

            async def _send(payload: dict) -> None:
                ws.sent.append(dict(payload))
                if payload.get("type") == "register_ack":
                    ack_sent.set()

            ws.send_json = AsyncMock(side_effect=_send)  # type: ignore[method-assign]
            with patch.object(drv.adapter, "consume_reg_nonce", AsyncMock(side_effect=RedisError("redis down"))):
                task = asyncio.create_task(
                    agent_websocket_handler(
                        ws, drv.registry, drv.bridge,  # type: ignore[arg-type]
                        blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
                    ),
                )
                try:
                    await asyncio.wait_for(ack_sent.wait(), timeout=2.0)
                    assert not ws.closes, f"Audit fallback must not close socket, got {ws.closes}"
                    ack = next(m for m in ws.sent if m.get("type") == "register_ack")
                    new_rec = ack.get("reconnect_token")
                    assert isinstance(new_rec, str) and len(new_rec) >= 32

                    conn = await drv.registry.get_by_id("dev-r3-h1")
                    assert conn is not None and conn.ws is ws, (
                        "Audit fallback after consume_reg_nonce RedisError must keep live socket registered"
                    )
                    assert await drv.adapter.verify_reconnect(new_rec) == ("dev-r3-h1", "evt-r3-h1", "developer"), (
                        "Audit fallback after consume_reg_nonce RedisError must NOT revoke new_rec returned in register_ack"
                    )
                finally:
                    release.set()
                    await task
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_r3_h2_routed_frames_for_foreign_task_id_dropped_without_bridge_or_revoke(self) -> None:
        """R3-H2: Sidecar sending result/progress/error for foreign task_id (when idle or on own task) is dropped."""
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-r3-h2")
            foreign_tok = await drv.adapter.mint(TaskTokenClaims(
                task_id="task-foreign-1",
                event_id="evt-r3-h2",
                role="developer",
                workspace_scope="team",
                team_id="team-alpha",
                created_by_email="alice@redhat.com",
                expires_at=time.time() + 3015,
            ))
            foreign_q = drv.bridge.create_queue("task-foreign-1")
            own_q = drv.bridge.create_queue("task-own-1")

            put_spy = MagicMock(wraps=drv.bridge.put)
            revoke_spy = AsyncMock(wraps=drv.adapter.revoke)
            drv.bridge.put = put_spy  # type: ignore[method-assign]
            drv.adapter.revoke = revoke_spy  # type: ignore[method-assign]

            # Case 1: conn.current_task_id is None (idle)
            await drv.run_ws_session([
                _register_frame("dev-r3-h2-idle", role="developer", event_id="evt-r3-h2", ephemeral=False),
                {"type": "progress", "task_id": "task-foreign-1", "message": "spoof"},
                {"type": "error", "task_id": "task-foreign-1", "error": "spoof"},
                {"type": "result", "task_id": "task-foreign-1", "status": "success", "output": "spoof"},
            ])
            assert not any(c.args and c.args[0] == "task-foreign-1" for c in put_spy.call_args_list), (
                f"Foreign task_id must be dropped when conn.current_task_id is None: {put_spy.call_args_list}"
            )
            assert foreign_q.empty()
            assert not any(c.args and c.args[0] == "task-foreign-1" for c in revoke_spy.await_args_list), (
                "Foreign task_id result must NOT revoke task-foreign-1 token"
            )
            assert await drv.adapter.verify(foreign_tok) is not None

            # Case 2: conn.current_task_id == "task-own-1"
            put_spy.reset_mock()
            revoke_spy.reset_mock()
            step = 0

            async def _recv_busy():
                nonlocal step
                step += 1
                if step == 1:
                    return _register_frame("dev-r3-h2-busy", role="developer", event_id="evt-r3-h2", ephemeral=False)
                if step == 2:
                    await drv.registry.mark_busy("dev-r3-h2-busy", "evt-r3-h2", "task-own-1", role="developer")
                    return {"type": "progress", "task_id": "task-foreign-1", "message": "spoof"}
                if step == 3:
                    return {"type": "error", "task_id": "task-foreign-1", "error": "spoof"}
                if step == 4:
                    return {"type": "result", "task_id": "task-foreign-1", "status": "success", "output": "spoof"}
                if step == 5:
                    return {"type": "progress", "task_id": "task-own-1", "message": "legit"}
                raise WebSocketDisconnect()

            ws_busy = FakeAgentWS()
            ws_busy.receive_json = AsyncMock(side_effect=_recv_busy)
            await agent_websocket_handler(
                ws_busy, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
            )
            assert not any(c.args and c.args[0] == "task-foreign-1" for c in put_spy.call_args_list), (
                f"Foreign task_id must be dropped when conn.current_task_id=='task-own-1': {put_spy.call_args_list}"
            )
            assert foreign_q.empty()
            assert not any(c.args and c.args[0] == "task-foreign-1" for c in revoke_spy.await_args_list)
            assert await drv.adapter.verify(foreign_tok) is not None
            assert not own_q.empty() and own_q.get_nowait()["message"] == "legit"
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_r3_h2_dispatch_to_agent_marks_busy_before_send_and_reverts_when_send_json_raises(self) -> None:
        """R3-H2: dispatch_to_agent marks busy before send_json and reverts (busy=False, current_task_id=None) on send failure."""
        from src.agents.dispatch import RETRYABLE_SENTINEL, dispatch_to_agent

        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            ws = FakeAgentWS()
            await drv.registry.register("dev-r3-h2-send", "developer", ws, [], "claude", "claude-sonnet-5-5")

            observed_during_send: list[tuple[bool, str | None, str]] = []
            minted_tokens: list[str] = []
            orig_mint = drv.adapter.mint

            async def _spy_mint(claims: TaskTokenClaims) -> str:
                tok = await orig_mint(claims)
                minted_tokens.append(tok)
                return tok

            async def _failing_send(payload: dict) -> None:
                c = await drv.registry.get_by_id("dev-r3-h2-send")
                assert c is not None
                observed_during_send.append((c.busy, c.current_task_id, payload["task_id"]))
                raise ConnectionResetError("ws send failed")

            ws.send_json = AsyncMock(side_effect=_failing_send)  # type: ignore[method-assign]
            with patch.object(drv.adapter, "mint", side_effect=_spy_mint):
                out, sid = await dispatch_to_agent(
                    drv.registry, drv.bridge, "developer", "evt-r3-h2-send", "check",
                    workspace_scope="team", team_id="team-alpha",
                )

            assert out == RETRYABLE_SENTINEL and sid is None

            assert len(observed_during_send) == 1
            busy_in_send, tid_in_send, sent_tid = observed_during_send[0]
            assert busy_in_send is True and tid_in_send == sent_tid, (
                f"dispatch_to_agent must mark_busy before ws.send_json, got busy={busy_in_send}, current_task_id={tid_in_send!r}"
            )
            conn = await drv.registry.get_by_id("dev-r3-h2-send")
            assert conn is not None and conn.busy is False and conn.current_task_id is None
            assert drv.bridge.get_queue(sent_tid) is None
            assert len(minted_tokens) == 1 and await drv.adapter.verify(minted_tokens[0]) is None
        finally:
            await drv.close()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("mode", ["audit", "off"])
    async def test_r3_m1_audit_off_reconnect_mint_failure_preserves_existing_reconnect_token(
        self, monkeypatch, mode: str,
    ) -> None:
        """R3-M1: In audit/off mode on auth_kind=='reconnect', mint_reconnect failure must NOT revoke existing R1."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", mode)
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            eid = f"evt-r3-m1-{mode}"
            aid = f"dev-r3-m1-{mode}"
            await drv.persist_event(eid)
            r1 = await drv.adapter.mint_reconnect(aid, eid, "developer")
            assert await drv.adapter.verify_reconnect(r1) == (aid, eid, "developer")

            with patch.object(drv.adapter, "mint_reconnect", AsyncMock(side_effect=RedisError("redis down"))):
                ws = await drv.run_ws_session([
                    _register_frame(aid, role="developer", event_id=eid, ephemeral=True, pod_name="pod-m1", reconnect_token=r1),
                ])

            assert not ws.closes, f"Unexpected close in {mode} mode: {ws.closes}"
            ack = next((m for m in ws.sent if m.get("type") == "register_ack"), None)
            assert ack is not None
            assert "reconnect_token" not in ack
            assert await drv.adapter.verify_reconnect(r1) == (aid, eid, "developer"), (
                f"Existing reconnect_token R1 was revoked when mint_reconnect failed in {mode} mode"
            )
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_r3_l4_custom_port_without_verify_reg_nonce_restores_nonce_on_mint_reconnect_failure(
        self, monkeypatch,
    ) -> None:
        """R3-L4: Custom TaskTokenPort without verify_reg_nonce calls restore_reg_nonce before closing 1013 on mint_reconnect failure."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        try:
            await drv.persist_event("evt-r3-l4")
            nonce = await drv.adapter.mint_reg_nonce("evt-r3-l4", "developer")
            events: list[str] = []

            class _ConsumeOnlyPort:
                async def mint(self, claims: TaskTokenClaims) -> str:
                    return await drv.adapter.mint(claims)

                async def verify(self, token: str) -> TaskTokenClaims | None:
                    return await drv.adapter.verify(token)

                async def renew(self, token: str) -> None:
                    await drv.adapter.renew(token)

                async def revoke(self, task_id: str) -> None:
                    await drv.adapter.revoke(task_id)

                async def revoke_event(self, event_id: str) -> None:
                    await drv.adapter.revoke_event(event_id)

                async def revoke_event_tasks(self, event_id: str) -> int:
                    return (await drv.adapter.revoke_event_tasks(event_id)) or 0

                async def mint_reg_nonce(self, event_id: str, role: str) -> str:
                    return await drv.adapter.mint_reg_nonce(event_id, role)

                async def consume_reg_nonce(self, n: str) -> tuple[str, str] | None:
                    return await drv.adapter.consume_reg_nonce(n)

                async def restore_reg_nonce(self, n: str, event_id: str, role: str) -> None:
                    events.append("restore_reg_nonce")
                    await drv.adapter.restore_reg_nonce(n, event_id, role)

                async def mint_reconnect(self, agent_id: str, event_id: str, role: str) -> str:
                    raise RedisError("mint reconnect down")

                async def verify_reconnect(self, token: str, *, consume_grace: bool = False) -> tuple[str, str, str] | None:
                    return await drv.adapter.verify_reconnect(token, consume_grace=consume_grace)

                async def renew_reconnect(self, agent_id: str, event_id: str) -> None:
                    await drv.adapter.renew_reconnect(agent_id, event_id)

                async def revoke_reconnect(
                    self,
                    agent_id: str,
                    event_id: str,
                    role: str | None = None,
                    exclude_token: str | None = None,
                    grace_ttl_s: int = 0,
                ) -> None:
                    await drv.adapter.revoke_reconnect(
                        agent_id, event_id, role=role, exclude_token=exclude_token, grace_ttl_s=grace_ttl_s,
                    )

            port = _ConsumeOnlyPort()
            assert not hasattr(port, "verify_reg_nonce")

            ws = FakeAgentWS([
                _register_frame("dev-r3-l4", role="developer", event_id="evt-r3-l4", ephemeral=True, pod_name="pod-l4", reg_nonce=nonce),
            ])

            async def _spy_close(code: int = 1000, reason: str = "") -> None:
                events.append(f"close:{code}")
                ws.closes.append((code, reason))

            ws.close = AsyncMock(side_effect=_spy_close)  # type: ignore[method-assign]
            await agent_websocket_handler(
                ws, drv.registry, drv.bridge,  # type: ignore[arg-type]
                blackboard=drv.bb, session_store=drv.session_store, token_port=port,  # type: ignore[arg-type]
            )

            assert any(code == 1013 for code, _ in ws.closes), f"Expected 1013 close, got {ws.closes}"
            assert "restore_reg_nonce" in events, (
                f"Expected restore_reg_nonce to be called before 1013 close, got events={events}"
            )
            assert events.index("restore_reg_nonce") < events.index("close:1013")
            assert await drv.adapter.consume_reg_nonce(nonce) == ("evt-r3-l4", "developer")
            assert await drv.registry.get_by_id("dev-r3-l4") is None
        finally:
            await drv.close()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("exc_factory", [
        pytest.param(lambda: RedisError("redis down"), id="RedisError"),
        pytest.param(lambda: TimeoutError("socket timed out"), id="TimeoutError"),
        pytest.param(lambda: OSError("connection reset"), id="OSError"),
    ])
    async def test_r3_l5_enforce_ws_register_blackboard_and_credential_transient_errors_close_1013(
        self, monkeypatch, exc_factory,
    ) -> None:
        """R3-L5: blackboard.get_event or WS credential Redis calls raising (RedisError, TimeoutError, OSError) close 1013."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-r3-l5")

            # 1. blackboard.get_event raises transient error during ephemeral register
            nonce_bb = await drv.adapter.mint_reg_nonce("evt-r3-l5", "developer")
            with patch.object(drv.bb, "get_event", AsyncMock(side_effect=exc_factory())):
                ws_bb = await drv.run_ws_session([
                    _register_frame("dev-l5-bb", role="developer", event_id="evt-r3-l5", ephemeral=True, pod_name="pod-l5-bb", reg_nonce=nonce_bb),
                ])
            assert any(code == 1013 for code, _ in ws_bb.closes), (
                f"blackboard.get_event transient error must close 1013, got {ws_bb.closes}"
            )
            assert not any(m.get("type") == "register_ack" for m in ws_bb.sent)
            assert await drv.registry.get_by_id("dev-l5-bb") is None

            # 2. verify_reg_nonce raises transient error
            with patch.object(drv.adapter, "verify_reg_nonce", AsyncMock(side_effect=exc_factory())):
                ws_vn = await drv.run_ws_session([
                    _register_frame("dev-l5-vn", role="developer", event_id="evt-r3-l5", ephemeral=True, reg_nonce="n-vn"),
                ])
            assert any(code == 1013 for code, _ in ws_vn.closes), (
                f"verify_reg_nonce transient error must close 1013, got {ws_vn.closes}"
            )

            # 3. consume_reg_nonce raises transient error after verify_reg_nonce passes
            nonce_cn = await drv.adapter.mint_reg_nonce("evt-r3-l5", "developer")
            with patch.object(drv.adapter, "consume_reg_nonce", AsyncMock(side_effect=exc_factory())):
                ws_cn = await drv.run_ws_session([
                    _register_frame("dev-l5-cn", role="developer", event_id="evt-r3-l5", ephemeral=True, reg_nonce=nonce_cn),
                ])
            assert any(code == 1013 for code, _ in ws_cn.closes), (
                f"consume_reg_nonce transient error must close 1013, got {ws_cn.closes}"
            )

            # 4. verify_reconnect raises transient error (pre-lock and post-lock)
            with patch.object(drv.adapter, "verify_reconnect", AsyncMock(side_effect=exc_factory())):
                ws_vr = await drv.run_ws_session([
                    _register_frame("dev-l5-vr", role="developer", event_id="evt-r3-l5", ephemeral=True, reconnect_token="rec-vr"),
                ])
            assert any(code == 1013 for code, _ in ws_vr.closes), (
                f"verify_reconnect pre-lock transient error must close 1013, got {ws_vr.closes}"
            )

            r_ok = await drv.adapter.mint_reconnect("dev-l5-vr2", "evt-r3-l5", "developer")
            orig_vr = drv.adapter.verify_reconnect
            vr_calls = 0

            async def _vr_fail_on_second(tok: str, *, consume_grace: bool = False):
                nonlocal vr_calls
                vr_calls += 1
                if vr_calls == 2:
                    raise exc_factory()
                return await orig_vr(tok, consume_grace=consume_grace)

            with patch.object(drv.adapter, "verify_reconnect", side_effect=_vr_fail_on_second):
                ws_vr2 = await drv.run_ws_session([
                    _register_frame("dev-l5-vr2", role="developer", event_id="evt-r3-l5", ephemeral=True, reconnect_token=r_ok),
                ])
            assert any(code == 1013 for code, _ in ws_vr2.closes), (
                f"verify_reconnect post-lock transient error must close 1013, got {ws_vr2.closes}"
            )
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_l305_315_post_lock_reconnect_reverify_rejects_concurrently_revoked_token_with_4003(
        self, monkeypatch,
    ) -> None:
        """L305-315: If R1 is revoked concurrently while ws2 waits on lock after pre-lock verify, ws2 closes 4003."""
        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-l305")
            nonce = await drv.adapter.mint_reg_nonce("evt-l305", "developer")
            ws0 = await drv.run_ws_session([
                _register_frame("dev-l305", role="developer", event_id="evt-l305", ephemeral=True, pod_name="pod-l305", reg_nonce=nonce),
            ])
            r1 = next(m for m in ws0.sent if m.get("type") == "register_ack")["reconnect_token"]

            ws1_in_ack = asyncio.Event()
            release_ws1_ack = asyncio.Event()
            release_ws1_conn = asyncio.Event()
            ws1_reg_sent = False

            async def _ws1_recv():
                nonlocal ws1_reg_sent
                if not ws1_reg_sent:
                    ws1_reg_sent = True
                    return _register_frame("dev-l305", role="developer", event_id="evt-l305", ephemeral=True, pod_name="pod-l305", reconnect_token=r1)
                await release_ws1_conn.wait()
                raise WebSocketDisconnect()

            ws1 = FakeAgentWS()
            ws1.receive_json = AsyncMock(side_effect=_ws1_recv)

            ws1_r2 = ""

            async def _ws1_send(payload: dict) -> None:
                nonlocal ws1_r2
                if payload.get("type") == "register_ack":
                    ws1_r2 = str(payload.get("reconnect_token") or "")
                    ws1_in_ack.set()
                    await release_ws1_ack.wait()
                ws1.sent.append(dict(payload))

            ws1.send_json = AsyncMock(side_effect=_ws1_send)  # type: ignore[method-assign]

            ws2_prelock_verified = asyncio.Event()
            release_ws2_post_verify = asyncio.Event()
            orig_vr = drv.adapter.verify_reconnect
            vr_count = 0

            async def _spy_vr(tok: str, *, consume_grace: bool = False):
                nonlocal vr_count
                vr_count += 1
                res = await orig_vr(tok, consume_grace=consume_grace)
                if vr_count == 1:
                    ws2_prelock_verified.set()
                    await release_ws2_post_verify.wait()
                return res

            t1 = asyncio.create_task(
                agent_websocket_handler(
                    ws1, drv.registry, drv.bridge,  # type: ignore[arg-type]
                    blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
                ),
            )
            await asyncio.wait_for(ws1_in_ack.wait(), timeout=2.0)

            ws2 = FakeAgentWS([
                _register_frame("dev-l305", role="developer", event_id="evt-l305", ephemeral=True, pod_name="pod-l305", reconnect_token=r1),
            ])
            with patch.object(drv.adapter, "verify_reconnect", side_effect=_spy_vr):
                t2 = asyncio.create_task(
                    agent_websocket_handler(
                        ws2, drv.registry, drv.bridge,  # type: ignore[arg-type]
                        blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
                    ),
                )
                try:
                    await asyncio.wait_for(ws2_prelock_verified.wait(), timeout=2.0)
                    await drv.adapter.revoke_reconnect(
                        "dev-l305", "evt-l305", exclude_token=ws1_r2, grace_ttl_s=0,
                    )
                    release_ws2_post_verify.set()
                    release_ws1_ack.set()
                    await asyncio.wait_for(t2, timeout=2.0)

                    assert any(code == 4003 for code, _ in ws2.closes), (
                        f"ws2 must be rejected with 4003 when R1 is revoked while waiting on lock, got {ws2.closes}"
                    )
                    assert not any(m.get("type") == "register_ack" for m in ws2.sent)
                    assert not ws1.closes
                    r2 = next(m for m in ws1.sent if m.get("type") == "register_ack")["reconnect_token"]
                    assert await drv.adapter.verify_reconnect(r2) == ("dev-l305", "evt-l305", "developer")
                finally:
                    release_ws2_post_verify.set()
                    release_ws1_ack.set()
                    release_ws1_conn.set()
                    await asyncio.gather(t1, t2, return_exceptions=True)
        finally:
            await drv.close()


class TestRound4ReviewRegressions:
    """Round 4 Code Review Red-First regressions: R4-H1 and R4-H2."""

    @pytest.mark.asyncio
    async def test_r4_h1_dispatch_to_agent_uses_mark_busy_if_idle_with_ws_and_revokes_loser_token_on_race(
        self, monkeypatch,
    ) -> None:
        """R4-H1: dispatch_to_agent pausing in mint() while T_win claims idle agent must not overwrite T_win or send T_loser, revokes T_loser token, and lets T_win route."""
        from src.agents.dispatch import dispatch_to_agent

        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-r4-h1")
            nonce = await drv.adapter.mint_reg_nonce("evt-r4-h1", "developer")
            win_q = drv.bridge.create_queue("T_win")

            in_q: asyncio.Queue[dict | None] = asyncio.Queue()
            await in_q.put(
                _register_frame(
                    "dev-r4-h1", role="developer", event_id="evt-r4-h1",
                    ephemeral=True, pod_name="pod-r4-h1", reg_nonce=nonce,
                ),
            )
            ack_event = asyncio.Event()
            sent_task_frames: list[dict] = []

            async def _recv():
                item = await in_q.get()
                if item is None:
                    raise WebSocketDisconnect()
                return item

            ws = FakeAgentWS()
            ws.receive_json = AsyncMock(side_effect=_recv)

            async def _send(payload: dict) -> None:
                ws.sent.append(dict(payload))
                if payload.get("type") == "register_ack":
                    ack_event.set()
                elif payload.get("type") == "task":
                    sent_task_frames.append(dict(payload))
                    # Prevent hang on unpatched code so assertion fails immediately
                    drv.bridge.put(payload["task_id"], {"type": "error", "error": "loser-should-not-send"})

            ws.send_json = AsyncMock(side_effect=_send)  # type: ignore[method-assign]
            ws_task = asyncio.create_task(
                agent_websocket_handler(
                    ws, drv.registry, drv.bridge,  # type: ignore[arg-type]
                    blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
                ),
            )
            try:
                await asyncio.wait_for(ack_event.wait(), timeout=2.0)

                orig_mint = drv.adapter.mint
                minted_tokens: list[str] = []

                async def _raced_mint(claims: TaskTokenClaims) -> str:
                    tok = await orig_mint(claims)
                    minted_tokens.append(tok)
                    claimed = await drv.registry.mark_busy_if_idle(
                        "dev-r4-h1", "evt-r4-h1", "T_win", role="developer",
                    )
                    assert claimed is True
                    return tok

                with patch.object(drv.adapter, "mint", side_effect=_raced_mint):
                    out, _ = await dispatch_to_agent(
                        drv.registry, drv.bridge, "developer", "evt-r4-h1", "loser task",
                        workspace_scope="team", team_id="team-alpha",
                    )

                assert sent_task_frames == [], (
                    f"dispatch_to_agent sent T_loser task_frame after losing mark_busy_if_idle race: {sent_task_frames}"
                )
                assert "ws" in inspect.signature(drv.registry.mark_busy_if_idle).parameters, (
                    "AgentRegistry.mark_busy_if_idle must accept ws= for socket identity guard"
                )
                assert out == "__RETRYABLE__" or str(out).startswith("Error:")

                conn = await drv.registry.get_by_id("dev-r4-h1")
                assert conn is not None and conn.busy is True and conn.current_task_id == "T_win", (
                    f"T_win ownership clobbered after lost dispatch race: conn={conn}"
                )
                assert len(minted_tokens) == 1
                assert await drv.adapter.verify(minted_tokens[0]) is None, (
                    "T_loser minted task_token was not revoked after losing race"
                )

                # Subsequent T_win result frame must still route cleanly
                await in_q.put({"type": "result", "task_id": "T_win", "status": "success", "output": "win-ok"})
                routed = await asyncio.wait_for(win_q.get(), timeout=1.0)
                assert routed["output"] == "win-ok"
            finally:
                await in_q.put(None)
                await ws_task
        finally:
            await drv.close()

    @pytest.mark.asyncio
    async def test_r4_h2_concurrent_override_dispatch_preserves_prior_t0_routing_in_ws_handler(
        self, monkeypatch,
    ) -> None:
        """R4-H2: Concurrent dispatch_to_agent(agent_id=A, mode='message') for T1 while T0 active preserves T0 routing during & after T1, while dropping foreign tasks."""
        from src.agents.dispatch import dispatch_to_agent

        monkeypatch.setenv("DARWIN_TASK_TOKEN_MODE", "enforce")
        drv = TokenLifecycleDriver()
        drv.install_runtime_port()
        try:
            await drv.persist_event("evt-r4-h2")
            nonce = await drv.adapter.mint_reg_nonce("evt-r4-h2", "developer")
            q_t0 = drv.bridge.create_queue("task-r4-t0")
            q_foreign = drv.bridge.create_queue("task-foreign-2")
            tok_t0 = await drv.adapter.mint(TaskTokenClaims(
                task_id="task-r4-t0", event_id="evt-r4-h2", role="developer",
                workspace_scope="team", team_id="team-alpha", created_by_email="alice@redhat.com",
                expires_at=time.time() + 3015,
            ))
            tok_foreign = await drv.adapter.mint(TaskTokenClaims(
                task_id="task-foreign-2", event_id="evt-r4-h2", role="developer",
                workspace_scope="team", team_id="team-alpha", created_by_email="alice@redhat.com",
                expires_at=time.time() + 3015,
            ))

            in_q: asyncio.Queue[dict | None] = asyncio.Queue()
            await in_q.put(
                _register_frame("dev-r4-h2", role="developer", event_id="evt-r4-h2", ephemeral=False, reg_nonce=nonce),
            )
            ack_event = asyncio.Event()
            t1_sent_event = asyncio.Event()
            t1_ids: list[str] = []

            async def _recv():
                item = await in_q.get()
                if item is None:
                    raise WebSocketDisconnect()
                return item

            ws = FakeAgentWS()
            ws.receive_json = AsyncMock(side_effect=_recv)

            async def _send(payload: dict) -> None:
                ws.sent.append(dict(payload))
                if payload.get("type") == "register_ack":
                    ack_event.set()
                elif payload.get("type") == "task":
                    t1_ids.append(payload["task_id"])
                    t1_sent_event.set()

            ws.send_json = AsyncMock(side_effect=_send)  # type: ignore[method-assign]
            ws_task = asyncio.create_task(
                agent_websocket_handler(
                    ws, drv.registry, drv.bridge,  # type: ignore[arg-type]
                    blackboard=drv.bb, session_store=drv.session_store, token_port=drv.adapter,
                ),
            )
            try:
                await asyncio.wait_for(ack_event.wait(), timeout=2.0)
                await drv.registry.mark_busy("dev-r4-h2", "evt-r4-h2", "task-r4-t0", role="developer")

                t1_task = asyncio.create_task(
                    dispatch_to_agent(
                        drv.registry, drv.bridge, "developer", "evt-r4-h2", "follow-up message",
                        agent_id="dev-r4-h2", mode="message",
                        workspace_scope="team", team_id="team-alpha",
                    ),
                )
                await asyncio.wait_for(t1_sent_event.wait(), timeout=2.0)
                t1_id = t1_ids[0]

                # While BOTH T0 and T1 are in-flight: T0 progress MUST route; foreign task MUST drop
                await in_q.put({"type": "progress", "task_id": "task-r4-t0", "message": "t0-during-t1"})
                p0 = await asyncio.wait_for(q_t0.get(), timeout=1.0)
                assert p0["message"] == "t0-during-t1"

                await in_q.put({"type": "result", "task_id": "task-foreign-2", "status": "success", "output": "spoof"})
                await asyncio.sleep(0.02)
                assert q_foreign.empty(), "Unowned task-foreign-2 result must be dropped"
                assert await drv.adapter.verify(tok_foreign) is not None

                # Complete T1 -> dispatch_to_agent restores T0 state
                await in_q.put({"type": "result", "task_id": t1_id, "status": "success", "output": "t1-done"})
                t1_out, _ = await asyncio.wait_for(t1_task, timeout=1.0)
                assert t1_out == "t1-done"

                # After T1 completes/reverts: T0 result MUST still route cleanly and revoke tok_t0
                await in_q.put({"type": "result", "task_id": "task-r4-t0", "status": "success", "output": "t0-after-t1"})
                r0 = await asyncio.wait_for(q_t0.get(), timeout=1.0)
                assert r0["output"] == "t0-after-t1"
                assert await drv.adapter.verify(tok_t0) is None
            finally:
                if "t1_task" in locals() and not t1_task.done():
                    t1_task.cancel()
                    await asyncio.gather(t1_task, return_exceptions=True)
                await in_q.put(None)
                await ws_task
        finally:
            await drv.close()
