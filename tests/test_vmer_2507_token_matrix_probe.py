# tests/test_vmer_2507_token_matrix_probe.py
# @ai-rules:
# 1. [Pattern]: Complex probe (s11-probe-token-matrix) validating mixed-version token matrix,
#    per-role squad GETDEL nonces, 1006 reconnect_token, email=None automated D8 callbacks,
#    and Brain restart persistence via FastAPI TestClient + fakeredis.aioredis + src/iam/models.py.
# 2. [Constraint]: Inline prototype only — NEVER import uncreated s12-s14 production modules.
"""Probe for VMER-2507 s11: task-token compatibility matrix, squad nonces, and 1006 reconnect."""
from __future__ import annotations

import asyncio
import hashlib
import json
import secrets
from contextlib import suppress
from dataclasses import asdict, dataclass
from types import SimpleNamespace
from typing import Any

import fakeredis.aioredis as fakeredis_aio
import pytest
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.testclient import TestClient

from src import auth as darwin_auth
from src.agents.agent_registry import AgentRegistry
from src.auth import UserContext
from src.iam.authz_tenancy import (
    can_mutate_tenant_item,
    can_view_tenant_item,
    infer_tenant_stamp,
    matches_active_scope_filter,
)
from src.iam.authz_tenant_deps import _is_external_d8_request
from src.iam.models import PrincipalContext, TeamMembershipClaim
from src.routes.tenant_http_helpers import (
    assert_can_mutate_item_or_403,
    assert_can_view_item_or_404,
    filter_items_for_request,
)

TOKEN_TTL_S = 3015
NONCE_TTL_S = 600
SQUAD_ROLES = ("architect", "developer", "sysadmin", "qe")


def _sha256(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class _ProtoClaims:
    task_id: str
    event_id: str
    role: str
    workspace_scope: str
    team_id: str | None
    created_by_email: str | None


class _ProtoTaskTokenStore:
    """Inline Redis-opaque task token, GETDEL nonce, and ws_reconnect prototype."""

    def __init__(self, redis: fakeredis_aio.FakeRedis) -> None:
        self.redis = redis

    async def mint(self, claims: _ProtoClaims) -> str:
        raw = secrets.token_urlsafe(32)
        digest = _sha256(raw)
        key = f"darwin:task_token:{digest}"
        by_task = f"darwin:task_token_by_task:{claims.task_id}"
        by_event = f"darwin:task_token_by_event:{claims.event_id}"
        compound = f"{digest}:{claims.task_id}"
        pipe = self.redis.pipeline()
        pipe.set(key, json.dumps(asdict(claims)), ex=TOKEN_TTL_S)
        pipe.set(by_task, digest, ex=TOKEN_TTL_S)
        pipe.sadd(by_event, compound)
        pipe.expire(by_event, TOKEN_TTL_S)
        await pipe.execute()
        return raw

    async def verify(self, raw: str) -> _ProtoClaims | None:
        if not raw:
            return None
        payload = await self.redis.get(f"darwin:task_token:{_sha256(raw)}")
        if not payload:
            return None
        data = json.loads(payload)
        return _ProtoClaims(**data)

    async def renew(self, raw: str) -> bool:
        claims = await self.verify(raw)
        if not claims:
            return False
        digest = _sha256(raw)
        pipe = self.redis.pipeline()
        pipe.expire(f"darwin:task_token:{digest}", TOKEN_TTL_S)
        pipe.expire(f"darwin:task_token_by_task:{claims.task_id}", TOKEN_TTL_S)
        pipe.expire(f"darwin:task_token_by_event:{claims.event_id}", TOKEN_TTL_S)
        await pipe.execute()
        return True

    async def revoke(self, task_id: str) -> None:
        digest = await self.redis.get(f"darwin:task_token_by_task:{task_id}")
        if not digest:
            return
        d_str = digest.decode() if isinstance(digest, bytes) else digest
        pipe = self.redis.pipeline()
        pipe.delete(f"darwin:task_token:{d_str}")
        pipe.delete(f"darwin:task_token_by_task:{task_id}")
        await pipe.execute()

    async def revoke_event_tasks(self, event_id: str) -> int:
        by_event = f"darwin:task_token_by_event:{event_id}"
        members = await self.redis.smembers(by_event)
        pipe = self.redis.pipeline()
        count = 0
        for m in members:
            entry = m.decode() if isinstance(m, bytes) else m
            digest, _, tid = entry.partition(":")
            if digest:
                pipe.delete(f"darwin:task_token:{digest}")
                count += 1
            if tid:
                pipe.delete(f"darwin:task_token_by_task:{tid}")
        pipe.delete(by_event)
        await pipe.execute()
        return count

    async def revoke_event(self, event_id: str) -> None:
        await self.revoke_event_tasks(event_id)

    async def mint_reg_nonce(self, event_id: str, role: str, *, ttl_s: int = NONCE_TTL_S) -> str:
        raw = secrets.token_urlsafe(24)
        key = f"darwin:task_reg_nonce:{_sha256(raw)}"
        await self.redis.set(key, json.dumps({"event_id": event_id, "role": role}), ex=ttl_s)
        return raw

    async def consume_reg_nonce(self, raw: str) -> tuple[str, str] | None:
        if not raw:
            return None
        payload = await self.redis.getdel(f"darwin:task_reg_nonce:{_sha256(raw)}")
        if not payload:
            return None
        data = json.loads(payload)
        return data["event_id"], data["role"]

    async def mint_reconnect(self, agent_id: str, event_id: str, role: str) -> str:
        raw = secrets.token_urlsafe(32)
        digest = _sha256(raw)
        key = f"darwin:ws_reconnect:{digest}"
        by_agent = f"darwin:ws_reconnect_by_agent:{agent_id}"
        by_event = f"darwin:ws_reconnect_by_event:{event_id}"
        pipe = self.redis.pipeline()
        pipe.set(key, json.dumps({"agent_id": agent_id, "event_id": event_id, "role": role}), ex=TOKEN_TTL_S)
        pipe.sadd(by_agent, digest)
        pipe.expire(by_agent, TOKEN_TTL_S)
        pipe.sadd(by_event, digest)
        pipe.expire(by_event, TOKEN_TTL_S)
        await pipe.execute()
        return raw

    async def verify_reconnect(self, token: str, *, consume_grace: bool = False) -> tuple[str, str, str] | None:
        if not token:
            return None
        payload = await self.redis.get(f"darwin:ws_reconnect:{_sha256(token)}")
        if not payload:
            return None
        data = json.loads(payload)
        return data["agent_id"], data["event_id"], data["role"]

    async def revoke_reconnect(
        self,
        agent_id: str,
        event_id: str,
        role: str | None = None,
        exclude_token: str | None = None,
        grace_ttl_s: int = 0,
    ) -> None:
        by_agent = f"darwin:ws_reconnect_by_agent:{agent_id}"
        members = await self.redis.smembers(by_agent)
        pipe = self.redis.pipeline()
        for m in members:
            digest = m.decode() if isinstance(m, bytes) else m
            pipe.delete(f"darwin:ws_reconnect:{digest}")
            pipe.srem(f"darwin:ws_reconnect_by_event:{event_id}", digest)
        pipe.delete(by_agent)
        await pipe.execute()


def _principal_from_claims(claims: _ProtoClaims) -> PrincipalContext:
    """Mirror s14 PrincipalContext derivation (private-only created_by_email + synthetic email)."""
    email = (
        claims.created_by_email
        if claims.workspace_scope == "private" and claims.created_by_email
        else f"task-token+{claims.role or 'agent'}@darwin.internal"
    )
    user = UserContext(
        user_id=f"task-token:{claims.role or 'agent'}:{claims.task_id}",
        email=email,
        display_name=f"agent:{claims.role or 'agent'}",
        source="task_token",
    )
    memberships = (
        (TeamMembershipClaim(team_slug=claims.team_id, role="member", source="manual"),)
        if claims.workspace_scope == "team" and claims.team_id
        else ()
    )
    return PrincipalContext.from_user(
        user,
        resolution="task_token",
        is_platform_admin=False,
        team_memberships=memberships,
    )


def _is_verified_global_for_event(claims: _ProtoClaims | None, event_id: str) -> bool:
    return bool(claims is not None and claims.workspace_scope == "global" and claims.event_id == event_id)


def _make_event(
    event_id: str,
    *,
    scope: str,
    team_id: str | None = None,
    created_by_email: str | None = None,
    status: str = "active",
) -> SimpleNamespace:
    ws_id = (
        f"team:{team_id}"
        if scope == "team"
        else (f"private:{created_by_email}" if scope == "private" else "global")
    )
    return SimpleNamespace(
        id=event_id,
        event_id=event_id,
        service="demo-svc",
        workspace_scope=scope,
        team_id=team_id,
        workspace_id=ws_id,
        created_by_email=created_by_email,
        status=SimpleNamespace(value=status),
        source="headhunter" if created_by_email is None else "chat",
    )


class _ProtoBrain:
    """Inline Brain prototype supporting old_brain / off / audit / enforce modes."""

    def __init__(
        self,
        *,
        mode: str,
        redis: fakeredis_aio.FakeRedis,
        events: dict[str, SimpleNamespace] | None = None,
    ) -> None:
        self.mode = mode
        self.redis = redis
        self.store = _ProtoTaskTokenStore(redis)
        self.registry = AgentRegistry()
        self.events = events if events is not None else _default_events()
        self.missing_total: dict[str, int] = {}
        self.plan_steps: list[tuple[str, str]] = []
        self.tamper_counts: dict[str, int] = {}
        self.app = self._build_app()

    def _build_app(self) -> FastAPI:
        app = FastAPI()
        app.state.agent_registry = self.registry

        async def _resolve_d8_caller(request: Request, route_label: str) -> tuple[PrincipalContext | None, _ProtoClaims | None]:
            if self.mode in ("old_brain", "off"):
                # Old Brain does not know X-Darwin-Task-Token; off disables token checks.
                # Note: AC1 mentions off/audit missing token behaviour; off acts as kill-switch.
                return None, None

            raw_token = (request.headers.get("x-darwin-task-token") or "").strip()
            is_ext = _is_external_d8_request(request)
            if raw_token:
                if is_ext:
                    raise HTTPException(status_code=401, detail="Invalid task token origin")
                claims = await self.store.verify(raw_token)
                if claims is None:
                    raise HTTPException(status_code=401, detail="Invalid or expired task token")
                principal = _principal_from_claims(claims)
                # Mirror tenant_http_helpers.py:35 email guard (must never 401 when created_by_email=None)
                if not getattr(principal, "email", None):
                    raise HTTPException(status_code=401, detail="Authentication required")
                return principal, claims

            if is_ext:
                raise HTTPException(status_code=401, detail="Authentication required")
            if self.mode == "audit":
                self.missing_total[route_label] = self.missing_total.get(route_label, 0) + 1
                return None, None
            raise HTTPException(status_code=401, detail="Task token required")

        def _assert_d8_item(
            request: Request,
            caller: PrincipalContext | None,
            claims: _ProtoClaims | None,
            event_id: str,
            *,
            mutate: bool = False,
        ) -> SimpleNamespace:
            event = self.events.get(event_id)
            not_found = f"Event {event_id} not found"
            if caller is not None:
                # Path event_id binding runs BEFORE TTL renewal (uniform 404 on mismatch).
                if claims is None or claims.event_id != event_id:
                    raise HTTPException(status_code=404, detail=not_found)
                if event is None:
                    raise HTTPException(status_code=404, detail=not_found)
                if mutate:
                    if _is_verified_global_for_event(claims, event_id) and infer_tenant_stamp(event).workspace_scope == "global":
                        return event
                    if not can_mutate_tenant_item(caller, event, min_team_role="member"):
                        if not can_view_tenant_item(caller, event):
                            raise HTTPException(status_code=404, detail=not_found)
                        raise HTTPException(status_code=403, detail="Forbidden")
                else:
                    if not can_view_tenant_item(caller, event):
                        raise HTTPException(status_code=404, detail=not_found)
                return event

            # Legacy headerless D8 path (used by old_brain, off, and audit-missing-token)
            if event is None:
                raise HTTPException(status_code=404, detail=not_found)
            if infer_tenant_stamp(event).workspace_scope == "private":
                req_host = (getattr(getattr(request, "client", None), "host", None) or "").strip()
                bound_ok = any(
                    (c.bound_event_id == event_id)
                    and req_host
                    and ((getattr(getattr(c.ws, "client", None), "host", None) or "").strip() == req_host)
                    for c in self.registry._agents.values()
                )
                if not bound_ok:
                    raise HTTPException(status_code=404, detail=not_found)
            return event

        @app.get("/events/{event_id}/document")
        async def get_event_document(event_id: str, request: Request) -> dict[str, Any]:
            caller, claims = await _resolve_d8_caller(request, "events.document")
            event = _assert_d8_item(request, caller, claims, event_id, mutate=False)
            if claims is not None:
                await self.store.renew(request.headers["x-darwin-task-token"])
            return {"event_id": event.id, "scope": event.workspace_scope}

        @app.post("/events/{event_id}/tamper")
        async def post_tamper(event_id: str, request: Request) -> dict[str, Any]:
            caller, claims = await _resolve_d8_caller(request, "events.tamper")
            _assert_d8_item(request, caller, claims, event_id, mutate=True)
            if claims is not None:
                await self.store.renew(request.headers["x-darwin-task-token"])
            self.tamper_counts[event_id] = self.tamper_counts.get(event_id, 0) + 1
            return {"ok": True, "strikes": self.tamper_counts[event_id]}

        @app.post("/queue/{event_id}/plan-step")
        async def post_plan_step(event_id: str, request: Request) -> dict[str, Any]:
            caller, claims = await _resolve_d8_caller(request, "queue.plan_step")
            _assert_d8_item(request, caller, claims, event_id, mutate=True)
            if claims is not None:
                await self.store.renew(request.headers["x-darwin-task-token"])
            body = await request.json()
            self.plan_steps.append((event_id, body.get("step_id", "s1")))
            return {"ok": True, "event_id": event_id}

        @app.get("/queue/active/sidecar")
        async def get_active_sidecar(request: Request) -> dict[str, Any]:
            caller, claims = await _resolve_d8_caller(request, "queue.active_sidecar")
            if claims is not None:
                await self.store.renew(request.headers["x-darwin-task-token"])
            all_items = list(self.events.values())
            if caller is not None:
                visible = [ev.id for ev in all_items if matches_active_scope_filter(caller, ev)]
            else:
                visible = [ev.id for ev in all_items if infer_tenant_stamp(ev).workspace_scope != "private"]
            return {"event_ids": visible}

        @app.websocket("/agent/ws")
        async def agent_ws(websocket: WebSocket) -> None:
            await websocket.accept()
            agent_id: str | None = None
            try:
                raw = await websocket.receive_json()
                if not isinstance(raw, dict) or raw.get("type") != "register" or not raw.get("agent_id"):
                    await websocket.close(code=1008, reason="Expected register")
                    return
                candidate_id = raw["agent_id"]
                role = raw.get("role", "")
                event_id = raw.get("event_id")
                is_ephemeral = bool(raw.get("ephemeral", True))
                reg_nonce = raw.get("reg_nonce")
                reconnect_token = raw.get("reconnect_token")
                issued_reconnect: str | None = None

                # Credential validation MUST run BEFORE registry.register (prevents 4001 DoS)
                if self.mode in ("audit", "enforce"):
                    if reconnect_token:
                        verified = await self.store.verify_reconnect(reconnect_token)
                        if not verified or verified[0] != candidate_id or verified[1] != event_id or verified[2] != role:
                            await websocket.close(code=4003, reason="Invalid reconnect_token")
                            return
                        event_id, role = verified[1], verified[2]
                        issued_reconnect = reconnect_token
                    elif reg_nonce:
                        consumed = await self.store.consume_reg_nonce(reg_nonce)
                        if not consumed or consumed[0] != event_id or consumed[1] != role:
                            await websocket.close(code=4003, reason="Invalid or expired reg_nonce")
                            return
                        event_id, role = consumed
                        issued_reconnect = await self.store.mint_reconnect(candidate_id, event_id, role)
                    elif self.mode == "enforce":
                        await websocket.close(code=4003, reason="Missing registration credential")
                        return

                await self.registry.register(
                    candidate_id,
                    role,
                    websocket,
                    [],
                    "claude",
                    "sonnet",
                    ephemeral=is_ephemeral,
                    event_id=event_id,
                )
                agent_id = candidate_id
                ack: dict[str, Any] = {"type": "register_ack", "agent_id": agent_id}
                if issued_reconnect:
                    ack["reconnect_token"] = issued_reconnect
                if self.mode != "old_brain":
                    await websocket.send_json(ack)

                while True:
                    msg = await websocket.receive_json()
                    if msg.get("type") == "wake_register":
                        wake_tid = msg.get("task_id", "")
                        wake_eid = msg.get("event_id", "")
                        wake_role = msg.get("role", "")
                        conn = await self.registry.get_by_id(agent_id, include_poisoned=True)
                        if not conn or (conn.bound_event_id and conn.bound_event_id != wake_eid):
                            await websocket.send_json({"type": "wake_rejected", "task_id": wake_tid, "reason": "event mismatch"})
                            continue
                        if self.mode == "enforce" and not conn.bound_event_id:
                            await websocket.send_json({"type": "wake_rejected", "task_id": wake_tid, "reason": "unbound"})
                            continue
                        if conn.role and wake_role != conn.role:
                            await websocket.send_json({"type": "wake_rejected", "task_id": wake_tid, "reason": "role mismatch"})
                            continue
                        ev = self.events.get(wake_eid)
                        if not ev or ev.status.value == "closed":
                            await websocket.send_json({"type": "wake_rejected", "task_id": wake_tid, "reason": "missing/closed"})
                            continue
                        wake_ack: dict[str, Any] = {"type": "wake_ack", "task_id": wake_tid}
                        if self.mode in ("audit", "enforce"):
                            wake_ack["task_token"] = await self.store.mint(
                                _ProtoClaims(
                                    task_id=wake_tid,
                                    event_id=wake_eid,
                                    role=wake_role,
                                    workspace_scope=ev.workspace_scope,
                                    team_id=ev.team_id,
                                    created_by_email=ev.created_by_email,
                                )
                            )
                        await websocket.send_json(wake_ack)
                    elif msg.get("type") == "result":
                        if self.mode in ("audit", "enforce") and msg.get("task_id"):
                            await self.store.revoke(msg["task_id"])
                        await websocket.send_json({"type": "result_ack", "task_id": msg.get("task_id")})
            except WebSocketDisconnect:
                pass
            finally:
                if agent_id:
                    await self.registry.unregister(agent_id, ws=websocket)

        return app


def _default_events() -> dict[str, SimpleNamespace]:
    return {
        "evt-priv-alice": _make_event("evt-priv-alice", scope="private", created_by_email="alice@example.com"),
        "evt-team-a-auto": _make_event("evt-team-a-auto", scope="team", team_id="team-a", created_by_email=None),
        "evt-team-a-alice": _make_event("evt-team-a-alice", scope="team", team_id="team-a", created_by_email="alice@example.com"),
        "evt-team-b": _make_event("evt-team-b", scope="team", team_id="team-b", created_by_email=None),
        "evt-global-auto": _make_event("evt-global-auto", scope="global", created_by_email=None),
        "evt-global-alice": _make_event("evt-global-alice", scope="global", created_by_email="alice@example.com"),
    }


def _d8_headers(sidecar: str, token: str | None) -> dict[str, str]:
    if sidecar == "new" and token:
        return {"X-Darwin-Task-Token": token}
    return {}


@pytest.fixture
def fake_redis() -> fakeredis_aio.FakeRedis:
    return fakeredis_aio.FakeRedis()


@pytest.mark.parametrize("brain_mode", ["old_brain", "off", "audit", "enforce"])
@pytest.mark.parametrize("sidecar_ver", ["old", "new"])
def test_compatibility_matrix_register_d8_wake(
    fake_redis: fakeredis_aio.FakeRedis,
    monkeypatch: pytest.MonkeyPatch,
    brain_mode: str,
    sidecar_ver: str,
) -> None:
    """Exercise {old,new} sidecar x {old_brain,off,audit,enforce} x {register, D8 GET, D8 POST, wake}."""
    monkeypatch.setenv("DEX_ENABLED", "true")
    monkeypatch.setattr(darwin_auth, "DEX_ENABLED", True)
    monkeypatch.setenv("IAM_ENABLED", "true")
    brain = _ProtoBrain(mode=brain_mode, redis=fake_redis)
    client = TestClient(brain.app)

    async def _mint_setup() -> tuple[str, str, str]:
        nonce = await brain.store.mint_reg_nonce("evt-global-auto", "")
        tok_global = await brain.store.mint(
            _ProtoClaims("t-glob", "evt-global-auto", "", "global", None, None)
        )
        tok_team = await brain.store.mint(
            _ProtoClaims("t-team", "evt-team-a-auto", "developer", "team", "team-a", None)
        )
        return nonce, tok_global, tok_team

    nonce, tok_global, tok_team = asyncio.run(_mint_setup())

    # 1) Register + Wake cell
    reg_payload: dict[str, Any] = {
        "type": "register",
        "agent_id": f"agent-{sidecar_ver}-{brain_mode}",
        "role": "",
        "event_id": "evt-global-auto",
        "ephemeral": True,
    }
    if sidecar_ver == "new":
        reg_payload["reg_nonce"] = nonce

    if sidecar_ver == "old" and brain_mode == "enforce":
        with client.websocket_connect("/agent/ws") as ws:
            ws.send_json(reg_payload)
            with pytest.raises(WebSocketDisconnect) as exc:
                ws.receive_json()
            assert exc.value.code == 4003
    else:
        with client.websocket_connect("/agent/ws") as ws:
            ws.send_json(reg_payload)
            if brain_mode != "old_brain":
                ack = ws.receive_json()
                assert ack["type"] == "register_ack"
                if sidecar_ver == "new" and brain_mode in ("audit", "enforce"):
                    assert ack.get("reconnect_token")
                else:
                    assert "reconnect_token" not in ack
            ws.send_json({"type": "wake_register", "task_id": "t-wake-1", "event_id": "evt-global-auto", "role": ""})
            w_ack = ws.receive_json()
            assert w_ack["type"] == "wake_ack"
            if brain_mode in ("audit", "enforce"):
                assert w_ack.get("task_token")
            else:
                assert "task_token" not in w_ack

    # 2) D8 GET & D8 POST (including global plan-step & tamper)
    r_get_global = client.get("/events/evt-global-auto/document", headers=_d8_headers(sidecar_ver, tok_global))
    r_post_plan = client.post(
        "/queue/evt-global-auto/plan-step",
        json={"step_id": "s1", "status": "completed"},
        headers=_d8_headers(sidecar_ver, tok_global),
    )
    r_post_tamper = client.post("/events/evt-global-auto/tamper", headers=_d8_headers(sidecar_ver, tok_global))
    r_post_team = client.post(
        "/queue/evt-team-a-auto/plan-step",
        json={"step_id": "s2", "status": "in_progress"},
        headers=_d8_headers(sidecar_ver, tok_team),
    )

    if sidecar_ver == "old" and brain_mode == "enforce":
        assert r_get_global.status_code == 401
        assert r_post_plan.status_code == 401
        assert r_post_tamper.status_code == 401
        assert r_post_team.status_code == 401
    else:
        assert r_get_global.status_code == 200
        assert r_post_plan.status_code == 200
        assert r_post_tamper.status_code == 200
        assert r_post_team.status_code == 200

    # AC1: audit missing-token increments darwin_task_token_missing_total{route}
    if sidecar_ver == "old" and brain_mode == "audit":
        assert brain.missing_total == {
            "events.document": 1,
            "queue.plan_step": 2,
            "events.tamper": 1,
        }
    elif sidecar_ver == "new" and brain_mode == "audit":
        assert brain.missing_total == {}


@pytest.mark.parametrize("brain_mode", ["audit", "enforce"])
def test_invalid_spoofed_and_cross_event_tokens_refused_in_both_modes(
    fake_redis: fakeredis_aio.FakeRedis,
    brain_mode: str,
) -> None:
    """AC2: Present-but-invalid, revoked, external-spoofed, and cross-event tokens fail in both audit and enforce."""
    brain = _ProtoBrain(mode=brain_mode, redis=fake_redis)
    client = TestClient(brain.app)

    async def _setup() -> tuple[str, str]:
        tok_a = await brain.store.mint(_ProtoClaims("t-a", "evt-team-a-auto", "developer", "team", "team-a", None))
        tok_rev = await brain.store.mint(_ProtoClaims("t-rev", "evt-team-a-auto", "developer", "team", "team-a", None))
        await brain.store.revoke("t-rev")
        return tok_a, tok_rev

    tok_a, tok_rev = asyncio.run(_setup())

    # Present-but-invalid & revoked -> 401 in BOTH audit and enforce
    assert client.get("/events/evt-team-a-auto/document", headers={"X-Darwin-Task-Token": "bogus-token"}).status_code == 401
    assert client.get("/events/evt-team-a-auto/document", headers={"X-Darwin-Task-Token": tok_rev}).status_code == 401

    # External spoofed request carrying X-Darwin-Task-Token -> 401 in BOTH modes
    assert (
        client.get(
            "/events/evt-team-a-auto/document",
            headers={"X-Darwin-Task-Token": tok_a, "X-Forwarded-For": "198.51.100.10"},
        ).status_code
        == 401
    )

    # Cross-event token: uniform 404 matching missing-event body, and MUST NOT renew TTL
    ttl_before = asyncio.run(fake_redis.ttl(f"darwin:task_token:{_sha256(tok_a)}"))
    cross_existing = client.get("/events/evt-team-b/document", headers={"X-Darwin-Task-Token": tok_a})
    cross_priv = client.post(
        "/queue/evt-priv-alice/plan-step",
        json={"step_id": "s1", "status": "completed"},
        headers={"X-Darwin-Task-Token": tok_a},
    )
    missing_resp = client.get("/events/evt-does-not-exist/document", headers={"X-Darwin-Task-Token": tok_a})
    assert cross_existing.status_code == 404
    assert cross_priv.status_code == 404
    assert missing_resp.status_code == 404
    assert cross_existing.json()["detail"] == "Event evt-team-b not found"
    assert missing_resp.json()["detail"] == "Event evt-does-not-exist not found"
    ttl_after = asyncio.run(fake_redis.ttl(f"darwin:task_token:{_sha256(tok_a)}"))
    assert ttl_after <= ttl_before


def test_shapeshifter_and_4_role_squad_nonces_without_getdel_collision(
    fake_redis: fakeredis_aio.FakeRedis,
) -> None:
    """AC3a: Single-agent (role='') and 4-role squad pod register concurrently without GETDEL collisions."""
    brain = _ProtoBrain(mode="enforce", redis=fake_redis)
    client = TestClient(brain.app)

    async def _mint_nonces() -> tuple[str, dict[str, str], str]:
        single = await brain.store.mint_reg_nonce("evt-global-auto", "")
        squad = {r: await brain.store.mint_reg_nonce("evt-team-a-auto", r) for r in SQUAD_ROLES}
        expired = await brain.store.mint_reg_nonce("evt-team-a-auto", "developer", ttl_s=1)
        await fake_redis.delete(f"darwin:task_reg_nonce:{_sha256(expired)}")
        return single, squad, expired

    single_nonce, squad_nonces, expired_nonce = asyncio.run(_mint_nonces())

    # Shapeshifter role=""
    with client.websocket_connect("/agent/ws") as ws_single:
        ws_single.send_json(
            {"type": "register", "agent_id": "single-1", "role": "", "event_id": "evt-global-auto", "reg_nonce": single_nonce}
        )
        ack = ws_single.receive_json()
        assert ack["type"] == "register_ack"
        assert ack["reconnect_token"]

    # 4-role squad racing concurrently across threads (TestClient sync WS per role)
    from concurrent.futures import ThreadPoolExecutor

    def _connect_role(role: str) -> tuple[str, dict[str, Any]]:
        with client.websocket_connect("/agent/ws") as ws:
            ws.send_json(
                {
                    "type": "register",
                    "agent_id": f"squad-{role}",
                    "role": role,
                    "event_id": "evt-team-a-auto",
                    "reg_nonce": squad_nonces[role],
                }
            )
            ack_msg = ws.receive_json()
            return role, ack_msg

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(pool.map(_connect_role, SQUAD_ROLES))

    assert set(results.keys()) == set(SQUAD_ROLES)
    for role, ack_msg in results.items():
        assert ack_msg["type"] == "register_ack"
        assert ack_msg["agent_id"] == f"squad-{role}"
        assert ack_msg["reconnect_token"]

    # Reused nonce -> 4003 in BOTH audit and enforce
    for mode in ("audit", "enforce"):
        b_mode = _ProtoBrain(mode=mode, redis=fake_redis)
        c_mode = TestClient(b_mode.app)
        with c_mode.websocket_connect("/agent/ws") as ws_bad:
            ws_bad.send_json(
                {
                    "type": "register",
                    "agent_id": "squad-developer",
                    "role": "developer",
                    "event_id": "evt-team-a-auto",
                    "reg_nonce": squad_nonces["developer"],
                }
            )
            with pytest.raises(WebSocketDisconnect) as exc:
                ws_bad.receive_json()
            assert exc.value.code == 4003

        # Expired nonce -> 4003
        with c_mode.websocket_connect("/agent/ws") as ws_exp:
            ws_exp.send_json(
                {
                    "type": "register",
                    "agent_id": "squad-developer",
                    "role": "developer",
                    "event_id": "evt-team-a-auto",
                    "reg_nonce": expired_nonce,
                }
            )
            with pytest.raises(WebSocketDisconnect) as exc2:
                ws_exp.receive_json()
            assert exc2.value.code == 4003

    # Cross-event nonce + pre-register 4001 DoS guard:
    # A live healthy developer connection must NOT be evicted (4001) when an attacker sends a stale/cross-event nonce.
    async def _mint_cross_and_check() -> None:
        fresh_dev = await brain.store.mint_reg_nonce("evt-team-a-auto", "developer")
        cross_nonce = await brain.store.mint_reg_nonce("evt-team-b", "developer")
        with client.websocket_connect("/agent/ws") as ws_live:
            ws_live.send_json(
                {
                    "type": "register",
                    "agent_id": "squad-dev-live",
                    "role": "developer",
                    "event_id": "evt-team-a-auto",
                    "reg_nonce": fresh_dev,
                }
            )
            assert ws_live.receive_json()["type"] == "register_ack"

            with client.websocket_connect("/agent/ws") as ws_cross:
                ws_cross.send_json(
                    {
                        "type": "register",
                        "agent_id": "squad-dev-attacker",
                        "role": "developer",
                        "event_id": "evt-team-a-auto",
                        "reg_nonce": cross_nonce,
                    }
                )
                with pytest.raises(WebSocketDisconnect) as exc3:
                    ws_cross.receive_json()
                assert exc3.value.code == 4003

            # Live connection is still registered and healthy (no 4001 eviction)
            assert "squad-dev-live" in brain.registry._agents
            ws_live.send_json({"type": "wake_register", "task_id": "t-ok", "event_id": "evt-team-a-auto", "role": "developer"})
            assert ws_live.receive_json()["type"] == "wake_ack"

    asyncio.run(_mint_cross_and_check())


def test_ws_1006_reconnect_and_eviction_revocation(
    fake_redis: fakeredis_aio.FakeRedis,
) -> None:
    """AC3b: After GETDEL consumes initial nonce, 1006 disconnect reconnects via reconnect_token in enforce."""
    brain = _ProtoBrain(mode="enforce", redis=fake_redis)
    client = TestClient(brain.app)
    nonce = asyncio.run(brain.store.mint_reg_nonce("evt-team-a-auto", "architect"))

    with client.websocket_connect("/agent/ws") as ws1:
        ws1.send_json(
            {
                "type": "register",
                "agent_id": "squad-arch-1",
                "role": "architect",
                "event_id": "evt-team-a-auto",
                "reg_nonce": nonce,
            }
        )
        ack1 = ws1.receive_json()
        reconnect_token = ack1["reconnect_token"]
        assert reconnect_token
        # Simulated 1006 network drop on exit of ws1

    # Original nonce is consumed (GETDEL), so reconnect MUST use reconnect_token (and can survive repeated 1006s)
    for _ in range(2):
        with client.websocket_connect("/agent/ws") as ws_re:
            ws_re.send_json(
                {
                    "type": "register",
                    "agent_id": "squad-arch-1",
                    "role": "architect",
                    "event_id": "evt-team-a-auto",
                    "reconnect_token": reconnect_token,
                }
            )
            ack_re = ws_re.receive_json()
            assert ack_re["type"] == "register_ack"
            assert ack_re["reconnect_token"] == reconnect_token

    # Mismatched agent_id/event_id/role on reconnect_token -> 4003
    with client.websocket_connect("/agent/ws") as ws_spoof:
        ws_spoof.send_json(
            {
                "type": "register",
                "agent_id": "squad-arch-OTHER",
                "role": "architect",
                "event_id": "evt-team-a-auto",
                "reconnect_token": reconnect_token,
            }
        )
        with pytest.raises(WebSocketDisconnect) as exc:
            ws_spoof.receive_json()
        assert exc.value.code == 4003

    # Revoking reconnect on 4001/event close blocks further reconnects with 4003
    asyncio.run(brain.store.revoke_reconnect("squad-arch-1", "evt-team-a-auto"))
    with client.websocket_connect("/agent/ws") as ws_after_revoke:
        ws_after_revoke.send_json(
            {
                "type": "register",
                "agent_id": "squad-arch-1",
                "role": "architect",
                "event_id": "evt-team-a-auto",
                "reconnect_token": reconnect_token,
            }
        )
        with pytest.raises(WebSocketDisconnect) as exc2:
            ws_after_revoke.receive_json()
        assert exc2.value.code == 4003


def test_automated_events_email_none_and_private_isolation_and_brain_restart(
    fake_redis: fakeredis_aio.FakeRedis,
) -> None:
    """AC4 + T42 + T25: created_by_email=None succeeds; team/global tokens exclude private:{creator}; token survives Brain restart."""
    brain1 = _ProtoBrain(mode="enforce", redis=fake_redis)
    client1 = TestClient(brain1.app)

    async def _mint_tokens() -> tuple[str, str, str, str]:
        t_team_none = await brain1.store.mint(_ProtoClaims("t1", "evt-team-a-auto", "developer", "team", "team-a", None))
        t_glob_none = await brain1.store.mint(_ProtoClaims("t2", "evt-global-auto", "", "global", None, None))
        t_team_alice = await brain1.store.mint(
            _ProtoClaims("t3", "evt-team-a-alice", "developer", "team", "team-a", "alice@example.com")
        )
        t_priv_alice = await brain1.store.mint(
            _ProtoClaims("t4", "evt-priv-alice", "", "private", None, "alice@example.com")
        )
        return t_team_none, t_glob_none, t_team_alice, t_priv_alice

    t_team_none, t_glob_none, t_team_alice, t_priv_alice = asyncio.run(_mint_tokens())

    # AC4: created_by_email=None D8 GET & POST (plan-step / tamper) succeed without 401
    for eid, tok in (("evt-team-a-auto", t_team_none), ("evt-global-auto", t_glob_none)):
        hdr = {"X-Darwin-Task-Token": tok}
        assert client1.get(f"/events/{eid}/document", headers=hdr).status_code == 200
        assert client1.post(f"/queue/{eid}/plan-step", json={"step_id": "s1", "status": "completed"}, headers=hdr).status_code == 200
        assert client1.post(f"/events/{eid}/tamper", headers=hdr).status_code == 200

    # T42 security check: team token carrying created_by_email="alice@example.com" MUST NOT see private:alice items
    r_sidecar_team = client1.get("/queue/active/sidecar", headers={"X-Darwin-Task-Token": t_team_alice})
    assert r_sidecar_team.status_code == 200
    assert "evt-priv-alice" not in r_sidecar_team.json()["event_ids"]
    assert "evt-team-a-alice" in r_sidecar_team.json()["event_ids"]

    # Whereas private token for alice DOES see evt-priv-alice and can mutate it
    r_sidecar_priv = client1.get("/queue/active/sidecar", headers={"X-Darwin-Task-Token": t_priv_alice})
    assert r_sidecar_priv.status_code == 200
    assert "evt-priv-alice" in r_sidecar_priv.json()["event_ids"]
    assert client1.post(
        "/queue/evt-priv-alice/plan-step",
        json={"step_id": "s1", "status": "completed"},
        headers={"X-Darwin-Task-Token": t_priv_alice},
    ).status_code == 200

    # T25: Brain restart mid-task (new FastAPI app + new _ProtoBrain backed by same FakeRedis)
    brain2 = _ProtoBrain(mode="enforce", redis=fake_redis)
    client2 = TestClient(brain2.app)
    assert client2.get("/events/evt-global-auto/document", headers={"X-Darwin-Task-Token": t_glob_none}).status_code == 200
    assert client2.post(
        "/queue/evt-team-a-auto/plan-step",
        json={"step_id": "s3", "status": "completed"},
        headers={"X-Darwin-Task-Token": t_team_none},
    ).status_code == 200

    # Event close revokes all tokens for that event
    asyncio.run(brain2.store.revoke_event("evt-team-a-auto"))
    assert client2.get("/events/evt-team-a-auto/document", headers={"X-Darwin-Task-Token": t_team_none}).status_code == 401


def test_real_tenant_helpers_global_creator_isolation_and_eviction_scoping(
    fake_redis: fakeredis_aio.FakeRedis,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify real tenant_http_helpers compatibility, global-with-creator isolation, result revoke, and 4001 scoping."""
    monkeypatch.setenv("DEX_ENABLED", "true")
    monkeypatch.setattr(darwin_auth, "DEX_ENABLED", True)
    monkeypatch.setenv("IAM_ENABLED", "true")
    brain = _ProtoBrain(mode="enforce", redis=fake_redis)
    client = TestClient(brain.app)

    async def _mint_all() -> tuple[str, str, str, str]:
        t_glob_alice = await brain.store.mint(
            _ProtoClaims("t-ga", "evt-global-alice", "", "global", None, "alice@example.com")
        )
        t_team_none = await brain.store.mint(
            _ProtoClaims("t-tn", "evt-team-a-auto", "developer", "team", "team-a", None)
        )
        n_old = await brain.store.mint_reg_nonce("evt-team-a-auto", "developer")
        n_new = await brain.store.mint_reg_nonce("evt-team-a-auto", "developer")
        return t_glob_alice, t_team_none, n_old, n_new

    t_glob_alice, t_team_none, n_old, n_new = asyncio.run(_mint_all())

    # 1) Real tenant_http_helpers work with derived PrincipalContext (no 401 on email=None)
    claims_team = asyncio.run(brain.store.verify(t_team_none))
    assert claims_team is not None
    p_team = _principal_from_claims(claims_team)
    assert getattr(p_team, "email", None) == "task-token+developer@darwin.internal"
    assert assert_can_view_item_or_404(p_team, brain.events["evt-team-a-auto"]) is brain.events["evt-team-a-auto"]
    assert assert_can_mutate_item_or_403(p_team, brain.events["evt-team-a-auto"], view_404=True) is brain.events["evt-team-a-auto"]
    with pytest.raises(HTTPException) as exc_404:
        assert_can_view_item_or_404(p_team, brain.events["evt-priv-alice"])
    assert exc_404.value.status_code == 404

    # Real filter_items_for_request excludes private and foreign team items
    fake_req = SimpleNamespace(headers={}, query_params={})
    visible = filter_items_for_request(fake_req, p_team, list(brain.events.values()))
    visible_ids = {ev.id for ev in visible}
    assert "evt-team-a-auto" in visible_ids
    assert "evt-priv-alice" not in visible_ids
    assert "evt-team-b" not in visible_ids

    # 2) Global token carrying created_by_email="alice@example.com" can mutate its own global event,
    #    but CANNOT read/mutate alice's private event or see it on /queue/active/sidecar.
    hdr_ga = {"X-Darwin-Task-Token": t_glob_alice}
    assert client.post("/queue/evt-global-alice/plan-step", json={"step_id": "s1", "status": "completed"}, headers=hdr_ga).status_code == 200
    assert client.post("/events/evt-global-alice/tamper", headers=hdr_ga).status_code == 200
    assert client.get("/events/evt-priv-alice/document", headers=hdr_ga).status_code == 404
    sidecar_ids = client.get("/queue/active/sidecar", headers=hdr_ga).json()["event_ids"]
    assert "evt-priv-alice" not in sidecar_ids
    assert "evt-global-alice" in sidecar_ids

    # 3) Result frame revokes task token, and 4001 eviction revokes ONLY old agent's reconnect_token
    with client.websocket_connect("/agent/ws") as ws_old:
        ws_old.send_json({"type": "register", "agent_id": "dev-old", "role": "developer", "event_id": "evt-team-a-auto", "reg_nonce": n_old})
        re_old = ws_old.receive_json()["reconnect_token"]
        with client.websocket_connect("/agent/ws") as ws_new:
            ws_new.send_json({"type": "register", "agent_id": "dev-new", "role": "developer", "event_id": "evt-team-a-auto", "reg_nonce": n_new})
            re_new = ws_new.receive_json()["reconnect_token"]
            # Simulate 4001 eviction cleanup for dev-old ONLY
            asyncio.run(brain.store.revoke_reconnect("dev-old", "evt-team-a-auto"))
            # dev-old reconnect is refused (4003) while dev-new reconnect still works
            with pytest.raises(WebSocketDisconnect) as exc_ev:
                ws_old.receive_json()
            assert exc_ev.value.code == 4001
            # Verify result frame revokes t_team_none
            ws_new.send_json({"type": "result", "task_id": "t-tn"})
            assert ws_new.receive_json()["type"] == "result_ack"

    assert client.get("/events/evt-team-a-auto/document", headers={"X-Darwin-Task-Token": t_team_none}).status_code == 401
    with client.websocket_connect("/agent/ws") as ws_new_re:
        ws_new_re.send_json({"type": "register", "agent_id": "dev-new", "role": "developer", "event_id": "evt-team-a-auto", "reconnect_token": re_new})
        assert ws_new_re.receive_json()["type"] == "register_ack"
    with client.websocket_connect("/agent/ws") as ws_old_re:
        ws_old_re.send_json({"type": "register", "agent_id": "dev-old", "role": "developer", "event_id": "evt-team-a-auto", "reconnect_token": re_old})
        with pytest.raises(WebSocketDisconnect) as exc_re:
            ws_old_re.receive_json()
        assert exc_re.value.code == 4003


@pytest.mark.parametrize("brain_mode", ["old_brain", "off", "audit", "enforce"])
def test_old_sidecar_private_event_legacy_ip_binding_vs_enforce(
    fake_redis: fakeredis_aio.FakeRedis,
    monkeypatch: pytest.MonkeyPatch,
    brain_mode: str,
) -> None:
    """AC1: Old sidecar on a private event matches legacy IP-binding in old_brain/off/audit, refused in enforce."""
    monkeypatch.setenv("DEX_ENABLED", "true")
    monkeypatch.setattr(darwin_auth, "DEX_ENABLED", True)
    monkeypatch.setenv("IAM_ENABLED", "true")
    brain = _ProtoBrain(mode=brain_mode, redis=fake_redis)
    client = TestClient(brain.app)

    # Unregistered old sidecar on private event -> 404 in old_brain/off/audit, 401 in enforce
    r_unbound = client.get("/events/evt-priv-alice/document")
    if brain_mode == "enforce":
        assert r_unbound.status_code == 401
    else:
        assert r_unbound.status_code == 404

    # Registered old sidecar (same client host 'testclient') -> 200 in old_brain/off/audit; 4003 at WS in enforce
    if brain_mode != "enforce":
        with client.websocket_connect("/agent/ws") as ws:
            ws.send_json({"type": "register", "agent_id": "old-priv", "role": "", "event_id": "evt-priv-alice", "ephemeral": True})
            if brain_mode != "old_brain":
                assert ws.receive_json()["type"] == "register_ack"
            r_bound = client.get("/events/evt-priv-alice/document")
            assert r_bound.status_code == 200
            if brain_mode == "audit":
                assert brain.missing_total["events.document"] == 2
