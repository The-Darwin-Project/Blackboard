# BlackBoard/tests/test_vmer_2507_task_token.py
# @ai-rules:
# 1. [Pattern]: 4-Layer Farley ATDD executable specification for s12-task-token-port (T24, T25, T28, T40, F01, F02).
# 2. [Constraint]: Zero live Redis calls; uses fakeredis.aioredis.FakeRedis and AST boundary/budget checks.
# 3. [Gotcha]: Defer imports of unimplemented s12 modules inside drivers/tests so pytest collection succeeds and RED fails on domain/module absence cleanly.
"""4-Layer ATDD executable specifications for s12-task-token-port (T24, T25, T28, T40, F01, F02)."""
from __future__ import annotations

import ast
import asyncio
import dataclasses
import hashlib
import inspect
import logging
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis
import pytest
from redis.exceptions import RedisError

REPO_ROOT = Path(__file__).resolve().parent.parent
EXPECTED_TOKEN_TTL = 3015
EXPECTED_NONCE_TTL = 600


# ---------------------------------------------------------------------------
# Layer 3: Protocol Drivers
# ---------------------------------------------------------------------------


def _sha256(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _make_fakeredis(*, decode_responses: bool = True) -> fakeredis.aioredis.FakeRedis:
    return fakeredis.aioredis.FakeRedis(decode_responses=decode_responses)


def _spy_pipeline_ops(redis: fakeredis.aioredis.FakeRedis) -> list[tuple[str, tuple[object, ...]]]:
    recorded: list[tuple[str, tuple[object, ...]]] = []
    orig_pipeline = redis.pipeline

    def _wrapped_pipeline(*args, **kwargs):
        pipe = orig_pipeline(*args, **kwargs)
        for op in ("delete", "srem"):
            orig_method = getattr(pipe, op)

            def _make_spy(op_name: str, fn):
                def _spy(*call_args, **call_kwargs):
                    recorded.append((op_name, call_args))
                    return fn(*call_args, **call_kwargs)

                return _spy

            setattr(pipe, op, _make_spy(op, orig_method))
        return pipe

    redis.pipeline = _wrapped_pipeline  # type: ignore[method-assign]
    return recorded


def _make_adapter(redis):
    from src.adapters.task_token_redis import TaskTokenRedisAdapter

    return TaskTokenRedisAdapter(redis)


def _make_claims(
    *,
    task_id: str = "task-1",
    event_id: str = "evt-1",
    role: str = "developer",
    workspace_scope: str = "team",
    team_id: str | None = "team-alpha",
    created_by_email: str | None = "alice@redhat.com",
    expires_at: float | None = None,
):
    from src.iam.ports_task_token import TaskTokenClaims

    return TaskTokenClaims(
        task_id=task_id,
        event_id=event_id,
        role=role,
        workspace_scope=workspace_scope,
        team_id=team_id,
        created_by_email=created_by_email,
        expires_at=expires_at if expires_at is not None else time.time() + EXPECTED_TOKEN_TTL,
    )


def _failing_redis() -> MagicMock:
    redis = MagicMock()
    redis.get = AsyncMock(side_effect=RedisError("redis unavailable"))
    redis.set = AsyncMock(side_effect=RedisError("redis unavailable"))
    redis.getdel = AsyncMock(side_effect=RedisError("redis unavailable"))
    redis.smembers = AsyncMock(side_effect=RedisError("redis unavailable"))
    pipe = MagicMock()
    for m in ("set", "sadd", "expire", "delete", "srem"):
        setattr(pipe, m, MagicMock(return_value=pipe))
    pipe.execute = AsyncMock(side_effect=RedisError("redis unavailable"))
    redis.pipeline = MagicMock(return_value=pipe)
    return redis


def _imported_modules(py_path: Path) -> set[str]:
    tree = ast.parse(py_path.read_text(), filename=str(py_path))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            prefix = "." * node.level
            imports.add(f"{prefix}{mod}")
            for alias in node.names:
                imports.add(f"{prefix}{mod}.{alias.name}" if mod else f"{prefix}{alias.name}")
    return imports


# ---------------------------------------------------------------------------
# Layer 2: Domain DSL Helpers
# ---------------------------------------------------------------------------


async def mint_and_inspect(adapter, redis, **claim_overrides):
    claims = _make_claims(**claim_overrides)
    token = await adapter.mint(claims)
    digest = _sha256(token)
    return claims, token, digest, await redis.get(f"darwin:task_token:{digest}")


async def assert_raw_secret_absent_from_redis_and_logs(redis, caplog, secret: str) -> None:
    keys = await redis.keys("*")
    for key in keys:
        assert secret not in key, f"Raw secret leaked in Redis key: {key}"
        ktype = await redis.type(key)
        if ktype == "string":
            val = await redis.get(key)
            assert secret not in (val or ""), f"Raw secret leaked in string value at {key}"
        elif ktype == "set":
            members = await redis.smembers(key)
            for member in members:
                assert secret not in member, f"Raw secret leaked in set member at {key}"
    assert secret not in caplog.text, "Raw secret leaked in logs"


# ---------------------------------------------------------------------------
# Layer 1: Domain Scenarios (s12, T24, T25, T28, T40, F01, F02)
# ---------------------------------------------------------------------------


class TestTaskTokenPortAndFitness:
    """F01, F02, TaskTokenClaims frozen dataclass, and TaskTokenPort Protocol contract."""

    def test_f01_task_token_modules_exist_within_100_lines_with_headers(self) -> None:
        """F01: ports_task_token.py and task_token_redis.py exist, <= 100 lines, and carry @ai-rules + relpath headers."""
        for rel in ("src/iam/ports_task_token.py", "src/adapters/task_token_redis.py"):
            target = REPO_ROOT / rel
            assert target.exists(), f"Missing modular file: {rel}"
            lines = target.read_text().splitlines()
            assert len(lines) <= 100, f"{rel} has {len(lines)} lines (must be <= 100)"
            head = "\n".join(lines[:10])
            assert "@ai-rules:" in head, f"{rel} missing @ai-rules: header in top 10 lines"
            assert Path(rel).name in head or rel in head, f"{rel} missing relative path comment in top 10 lines"

    def test_f02_hexagonal_boundaries_for_task_token_modules(self) -> None:
        """F02: src/iam/ports_task_token.py is pure IAM; task_token_redis.py has no agents/fastapi imports."""
        port_path = REPO_ROOT / "src" / "iam" / "ports_task_token.py"
        adapter_path = REPO_ROOT / "src" / "adapters" / "task_token_redis.py"
        assert port_path.exists(), "Missing src/iam/ports_task_token.py"
        assert adapter_path.exists(), "Missing src/adapters/task_token_redis.py"

        port_forbidden = (
            "fastapi",
            "asyncpg",
            "redis",
            "src.dependencies",
            "src.agents",
            "src.adapters",
            "src.channels",
            "src.routes",
        )
        for imp in _imported_modules(port_path):
            for bad in port_forbidden:
                assert imp != bad and not imp.startswith(f"{bad}."), f"Purity violation in ports_task_token.py: {imp}"

        for imp in _imported_modules(adapter_path):
            for bad in ("src.agents", "fastapi"):
                assert imp != bad and not imp.startswith(f"{bad}."), f"Boundary violation in task_token_redis.py: {imp}"

    def test_s12_task_token_claims_is_frozen_and_port_has_async_methods(self) -> None:
        """s12: TaskTokenClaims is frozen with expected fields; TaskTokenPort defines all async methods."""
        from src.iam.ports_task_token import TaskTokenClaims, TaskTokenPort

        assert dataclasses.is_dataclass(TaskTokenClaims)
        field_names = {f.name for f in dataclasses.fields(TaskTokenClaims)}
        assert field_names == {
            "task_id",
            "event_id",
            "role",
            "workspace_scope",
            "team_id",
            "created_by_email",
            "expires_at",
        }

        claims = _make_claims()
        with pytest.raises(dataclasses.FrozenInstanceError):
            claims.role = "architect"  # type: ignore[misc]

        required_methods = (
            "mint",
            "verify",
            "renew",
            "revoke",
            "revoke_event",
            "revoke_event_tasks",
            "mint_reg_nonce",
            "consume_reg_nonce",
            "mint_reconnect",
            "verify_reconnect",
            "revoke_reconnect",
        )
        for name in required_methods:
            assert hasattr(TaskTokenPort, name), f"TaskTokenPort missing method {name}"
            assert inspect.iscoroutinefunction(getattr(TaskTokenPort, name)), f"TaskTokenPort.{name} must be async def"


class TestTaskTokenLifecycleAndRestart:
    """s12, T24, T25: Minting, sha256 storage, TTL, renewal, Brain restart survival, and revocation."""

    @pytest.mark.asyncio
    async def test_s12_mint_stores_hashed_claims_indexes_with_ttl_and_never_logs_raw_token(self, caplog) -> None:
        """Given claims, when minted, then sha256 key + task/event indexes get TTL 3015s and raw token is unlogged."""
        caplog.set_level(logging.DEBUG)
        redis = _make_fakeredis()
        adapter = _make_adapter(redis)

        claims, token, digest, raw_json = await mint_and_inspect(
            adapter,
            redis,
            task_id="task-mint-1",
            event_id="evt-mint-1",
            role="developer",
            workspace_scope="team",
            team_id="team-alpha",
            created_by_email="alice@redhat.com",
        )

        assert isinstance(token, str) and len(token) >= 32
        assert raw_json is not None

        token_key = f"darwin:task_token:{digest}"
        task_idx = f"darwin:task_token_by_task:{claims.task_id}"
        event_idx = f"darwin:task_token_by_event:{claims.event_id}"

        assert 3000 <= await redis.ttl(token_key) <= EXPECTED_TOKEN_TTL
        assert await redis.exists(task_idx) == 1
        assert await redis.ttl(task_idx) >= 3000
        assert f"{digest}:{claims.task_id}" in await redis.smembers(event_idx)
        assert await redis.ttl(event_idx) >= 3000

        await assert_raw_secret_absent_from_redis_and_logs(redis, caplog, token)

    @pytest.mark.asyncio
    async def test_t25_token_survives_adapter_reinstantiation_across_brain_restart(self, caplog) -> None:
        """T25: Given a minted task token, when Brain restarts (new adapter sharing Redis), verify returns identical claims."""
        caplog.set_level(logging.DEBUG)
        redis = _make_fakeredis()
        brain1_adapter = _make_adapter(redis)
        claims = _make_claims(
            task_id="task-t25",
            event_id="evt-t25",
            role="",
            workspace_scope="global",
            team_id=None,
            created_by_email=None,
        )
        token = await brain1_adapter.mint(claims)

        brain2_adapter = _make_adapter(redis)
        verified = await brain2_adapter.verify(token)
        assert verified == claims
        assert token not in caplog.text

    @pytest.mark.asyncio
    async def test_s12_renew_refreshes_ttl_on_token_and_index_keys(self) -> None:
        """Given a valid token near expiry, when renewed, then token + task/event index TTLs refresh to 3015s."""
        redis = _make_fakeredis()
        adapter = _make_adapter(redis)
        claims, token, digest, _ = await mint_and_inspect(adapter, redis, task_id="task-ren", event_id="evt-ren")

        token_key = f"darwin:task_token:{digest}"
        task_idx = f"darwin:task_token_by_task:{claims.task_id}"
        event_idx = f"darwin:task_token_by_event:{claims.event_id}"
        await redis.expire(token_key, 25)
        await redis.expire(task_idx, 25)
        await redis.expire(event_idx, 25)

        await adapter.renew(token)

        assert await redis.ttl(token_key) > 2900
        assert await redis.ttl(task_idx) > 2900
        assert await redis.ttl(event_idx) > 2900

        # Renewing an unknown/expired token is a safe no-op without phantom keys
        await adapter.renew("nonexistent-token-xyz")
        assert await redis.exists(f"darwin:task_token:{_sha256('nonexistent-token-xyz')}") == 0

    @pytest.mark.asyncio
    async def test_t24_revoke_by_task_and_revoke_event_pipeline_without_scan(self) -> None:
        """T24: Given tasks and reconnect tokens, revoke(task_id) and revoke_event(event_id) delete keys atomically without SCAN."""
        redis = _make_fakeredis()
        adapter = _make_adapter(redis)

        _, tok_a, dig_a, _ = await mint_and_inspect(adapter, redis, task_id="task-a", event_id="evt-rev")
        _, tok_b, dig_b, _ = await mint_and_inspect(adapter, redis, task_id="task-b", event_id="evt-rev")
        _, tok_other, _, _ = await mint_and_inspect(adapter, redis, task_id="task-other", event_id="evt-other")

        rec_a = await adapter.mint_reconnect("agent-a", "evt-rev", "developer")
        rec_b = await adapter.mint_reconnect("agent-b", "evt-rev", "qe")
        rec_other = await adapter.mint_reconnect("agent-other", "evt-other", "developer")

        # Revoking single task removes only task-a; task-b remains valid
        await adapter.revoke("task-a")
        assert await adapter.verify(tok_a) is None
        assert await redis.exists(f"darwin:task_token:{dig_a}") == 0
        assert await redis.exists("darwin:task_token_by_task:task-a") == 0
        assert await adapter.verify(tok_b) is not None

        # Safe no-op on unknown task
        await adapter.revoke("task-does-not-exist")

        # Guard against Redis SCAN during revoke_event
        redis.scan = AsyncMock(side_effect=AssertionError("SCAN forbidden"))
        await adapter.revoke_event("evt-rev")

        assert await adapter.verify(tok_b) is None
        assert await redis.exists(f"darwin:task_token:{dig_b}") == 0
        assert await redis.exists("darwin:task_token_by_task:task-b") == 0
        assert await redis.exists("darwin:task_token_by_event:evt-rev") == 0
        assert await adapter.verify_reconnect(rec_a) is None
        assert await adapter.verify_reconnect(rec_b) is None
        assert await redis.exists("darwin:ws_reconnect_by_event:evt-rev") == 0

        # Sibling event tokens and reconnect credentials remain untouched
        assert await adapter.verify(tok_other) is not None
        assert await adapter.verify_reconnect(rec_other) == ("agent-other", "evt-other", "developer")


class TestRegNonceAndReconnectCredentials:
    """s12, T28, T40: Single-use GETDEL registration nonces and multi-use ws_reconnect tokens."""

    @pytest.mark.asyncio
    async def test_t28_reg_nonce_atomic_getdel_prevents_reuse_and_isolates_squad_roles(self, caplog) -> None:
        """T28: Given a minted reg nonce, first consume returns (event_id, role) and concurrent/subsequent reuse returns None."""
        caplog.set_level(logging.DEBUG)
        redis = _make_fakeredis()
        adapter = _make_adapter(redis)

        nonce = await adapter.mint_reg_nonce("evt-sq", "developer")
        nonce_key = f"darwin:task_reg_nonce:{_sha256(nonce)}"
        assert 590 <= await redis.ttl(nonce_key) <= EXPECTED_NONCE_TTL
        await assert_raw_secret_absent_from_redis_and_logs(redis, caplog, nonce)

        # Concurrent consumers race via atomic GETDEL: strictly one winner
        results = await asyncio.gather(*(adapter.consume_reg_nonce(nonce) for _ in range(5)))
        winners = [r for r in results if r is not None]
        assert winners == [("evt-sq", "developer")]
        assert results.count(None) == 4
        assert await adapter.consume_reg_nonce(nonce) is None

        # Shapeshifter empty role ("") and 4-role squad nonces do not collide
        single_nonce = await adapter.mint_reg_nonce("evt-single", "")
        squad_nonces = {
            role: await adapter.mint_reg_nonce("evt-sq", role)
            for role in ("architect", "developer", "sysadmin", "qe")
        }
        assert await adapter.consume_reg_nonce(single_nonce) == ("evt-single", "")
        for role, r_nonce in squad_nonces.items():
            assert await adapter.consume_reg_nonce(r_nonce) == ("evt-sq", role)
            assert await adapter.consume_reg_nonce(r_nonce) is None

    @pytest.mark.asyncio
    async def test_t40_expired_reg_nonce_is_refused(self) -> None:
        """T40: Given a registration nonce older than TTL, when consumed, then None is returned."""
        redis = _make_fakeredis()
        adapter = _make_adapter(redis)

        nonce = await adapter.mint_reg_nonce("evt-exp", "sysadmin")
        nonce_key = f"darwin:task_reg_nonce:{_sha256(nonce)}"
        await redis.pexpire(nonce_key, 1)
        await asyncio.sleep(0.05)

        assert await adapter.consume_reg_nonce(nonce) is None

    @pytest.mark.asyncio
    async def test_t28_ws_reconnect_is_multi_use_within_ttl_and_revokes_without_scan(self, caplog) -> None:
        """T28: ws_reconnect survives repeated 1006 reconnects and revoke_reconnect cleans indexes without SCAN."""
        caplog.set_level(logging.DEBUG)
        redis = _make_fakeredis()
        adapter = _make_adapter(redis)

        tok1 = await adapter.mint_reconnect("agent-dev-1", "evt-rc", "developer")
        tok2 = await adapter.mint_reconnect("agent-qe-1", "evt-rc", "qe")

        rec_key = f"darwin:ws_reconnect:{_sha256(tok1)}"
        by_agent = "darwin:ws_reconnect_by_agent:agent-dev-1"
        by_event = "darwin:ws_reconnect_by_event:evt-rc"
        assert 3000 <= await redis.ttl(rec_key) <= EXPECTED_TOKEN_TTL
        assert await redis.ttl(by_agent) >= 3000
        assert await redis.ttl(by_event) >= 3000
        await assert_raw_secret_absent_from_redis_and_logs(redis, caplog, tok1)

        # Multi-use within TTL (survives repeated 1006 drops)
        for _ in range(3):
            assert await adapter.verify_reconnect(tok1) == ("agent-dev-1", "evt-rc", "developer")

        # Explicit revoke deletes agent's tokens via pipeline without SCAN, leaving sibling agent valid
        redis.scan = AsyncMock(side_effect=AssertionError("SCAN forbidden"))
        await adapter.revoke_reconnect("agent-dev-1", "evt-rc")
        assert await adapter.verify_reconnect(tok1) is None
        assert await redis.exists(rec_key) == 0
        assert await redis.exists(by_agent) == 0
        assert await adapter.verify_reconnect(tok2) == ("agent-qe-1", "evt-rc", "qe")


class TestTaskTokenEdgeAndErrorHandling:
    """s12 edge/failure paths: empty/invalid inputs, malformed JSON, and RedisError propagation."""

    @pytest.mark.asyncio
    async def test_empty_invalid_and_malformed_json_payloads_return_none(self) -> None:
        """Empty tokens, unknown tokens, and corrupt Redis JSON payloads safely return None."""
        redis = _make_fakeredis()
        adapter = _make_adapter(redis)

        assert await adapter.verify("") is None
        assert await adapter.verify("unknown-token-abc") is None
        assert await adapter.consume_reg_nonce("") is None
        assert await adapter.consume_reg_nonce("unknown-nonce-abc") is None
        assert await adapter.verify_reconnect("") is None
        assert await adapter.verify_reconnect("unknown-reconnect-abc") is None

        # Corrupt JSON stored at valid hashed key locations
        bad_tok = "corrupt-task-token"
        bad_nonce = "corrupt-nonce"
        bad_rec = "corrupt-reconnect"
        await redis.set(f"darwin:task_token:{_sha256(bad_tok)}", "{not-json", ex=60)
        await redis.set(f"darwin:task_reg_nonce:{_sha256(bad_nonce)}", "[]", ex=60)
        await redis.set(f"darwin:ws_reconnect:{_sha256(bad_rec)}", "{\"agent_id\": 1}", ex=60)

        assert await adapter.verify(bad_tok) is None
        assert await adapter.consume_reg_nonce(bad_nonce) is None
        assert await adapter.verify_reconnect(bad_rec) is None

    @pytest.mark.asyncio
    async def test_redis_error_propagates_on_mint_verify_nonce_and_reconnect(self) -> None:
        """RedisError propagates from mint, verify, consume_reg_nonce, and verify_reconnect for fail-closed/503 handling."""
        adapter = _make_adapter(_failing_redis())
        claims = _make_claims()

        with pytest.raises(RedisError):
            await adapter.mint(claims)
        with pytest.raises(RedisError):
            await adapter.verify("some-token")
        with pytest.raises(RedisError):
            await adapter.consume_reg_nonce("some-nonce")
        with pytest.raises(RedisError):
            await adapter.verify_reconnect("some-reconnect")


class TestH4TaskTokenRenewAndExpiry:
    """H-4: renew_reconnect TTL extension, role-selective revoke_reconnect, and verify() expires_at enforcement."""

    def test_h4_port_defines_renew_reconnect_and_role_aware_revoke_reconnect(self) -> None:
        """H-4: TaskTokenPort declares async renew_reconnect(agent_id, event_id) and role-aware revoke_reconnect(..., role=None)."""
        from src.iam.ports_task_token import TaskTokenPort

        assert hasattr(TaskTokenPort, "renew_reconnect"), "TaskTokenPort missing method renew_reconnect"
        assert inspect.iscoroutinefunction(TaskTokenPort.renew_reconnect), "TaskTokenPort.renew_reconnect must be async def"
        sig = inspect.signature(TaskTokenPort.revoke_reconnect)
        assert "role" in sig.parameters, "TaskTokenPort.revoke_reconnect must accept optional role parameter"
        assert sig.parameters["role"].default is None

    @pytest.mark.asyncio
    async def test_h4_renew_reconnect_extends_rec_agent_and_event_ttls(self) -> None:
        """H-4: Given a reconnect credential near expiry, renew_reconnect(agent_id, event_id) refreshes _REC/_REC_AGENT/_REC_EVT TTLs."""
        redis = _make_fakeredis()
        adapter = _make_adapter(redis)

        tok = await adapter.mint_reconnect("agent-dev-ren", "evt-rc-ren", "developer")
        rec_key = f"darwin:ws_reconnect:{_sha256(tok)}"
        by_agent = "darwin:ws_reconnect_by_agent:agent-dev-ren"
        by_event = "darwin:ws_reconnect_by_event:evt-rc-ren"
        for key in (rec_key, by_agent, by_event):
            await redis.expire(key, 25)

        await adapter.renew_reconnect("agent-dev-ren", "evt-rc-ren")

        assert 2900 < await redis.ttl(rec_key) <= EXPECTED_TOKEN_TTL
        assert 2900 < await redis.ttl(by_agent) <= EXPECTED_TOKEN_TTL
        assert 2900 < await redis.ttl(by_event) <= EXPECTED_TOKEN_TTL

        # Unknown agent/event is a safe no-op
        await adapter.renew_reconnect("unknown-agent", "evt-rc-ren")

    @pytest.mark.asyncio
    async def test_h4_revoke_reconnect_selective_by_role_preserves_sibling_role(self) -> None:
        """H-4: revoke_reconnect(agent_id, event_id, role=...) revokes only that role's token without SCAN."""
        redis = _make_fakeredis()
        adapter = _make_adapter(redis)

        tok_dev = await adapter.mint_reconnect("agent-dual", "evt-rc-role", "developer")
        tok_qe = await adapter.mint_reconnect("agent-dual", "evt-rc-role", "qe")

        redis.scan = AsyncMock(side_effect=AssertionError("SCAN forbidden"))
        await adapter.revoke_reconnect("agent-dual", "evt-rc-role", role="developer")

        assert await adapter.verify_reconnect(tok_dev) is None
        assert await redis.exists(f"darwin:ws_reconnect:{_sha256(tok_dev)}") == 0
        assert await adapter.verify_reconnect(tok_qe) == ("agent-dual", "evt-rc-role", "qe")

        # Role=None (default) revokes remaining role tokens for (agent_id, event_id)
        await adapter.revoke_reconnect("agent-dual", "evt-rc-role")
        assert await adapter.verify_reconnect(tok_qe) is None
        assert await redis.exists("darwin:ws_reconnect_by_agent:agent-dual") == 0
        assert await redis.exists("darwin:ws_reconnect_by_event:evt-rc-role") == 0

    @pytest.mark.asyncio
    async def test_h4_verify_rejects_expired_claims_even_when_redis_ttl_unexpired(self) -> None:
        """H-4: Given claims with expires_at < time.time(), verify() returns None even if Redis key TTL has not expired."""
        redis = _make_fakeredis()
        adapter = _make_adapter(redis)

        claims = _make_claims(task_id="task-exp", event_id="evt-exp", expires_at=time.time() - 10.0)
        token = await adapter.mint(claims)
        assert await redis.ttl(f"darwin:task_token:{_sha256(token)}") > 2900

        assert await adapter.verify(token) is None


class TestRound2TaskTokenRegressions:
    """Round 2 review regressions: RR-H2 (exclude_token), RR-M1 (atomic task_id NX), RR-M2 (expired ws_reconnect)."""

    @pytest.mark.asyncio
    async def test_rr_h2_revoke_reconnect_exclude_token_preserves_new_and_revokes_prior(self) -> None:
        """RR-H2: revoke_reconnect(agent_id, event_id, role=..., exclude_token=new_rec) preserves new_rec while revoking prior tokens for (event_id, role)."""
        from src.iam.ports_task_token import TaskTokenPort

        sig = inspect.signature(TaskTokenPort.revoke_reconnect)
        assert "exclude_token" in sig.parameters, "TaskTokenPort.revoke_reconnect must accept exclude_token parameter"
        assert sig.parameters["exclude_token"].default is None

        redis = _make_fakeredis()
        adapter = _make_adapter(redis)

        old_rec = await adapter.mint_reconnect("agent-dev", "evt-rc-excl", "developer")
        new_rec = await adapter.mint_reconnect("agent-dev", "evt-rc-excl", "developer")
        qe_rec = await adapter.mint_reconnect("agent-dev", "evt-rc-excl", "qe")
        other_old = await adapter.mint_reconnect("agent-old", "evt-rc-excl", "developer")

        redis.scan = AsyncMock(side_effect=AssertionError("SCAN forbidden"))
        await adapter.revoke_reconnect("agent-dev", "evt-rc-excl", role="developer", exclude_token=new_rec)

        assert await adapter.verify_reconnect(old_rec) is None
        assert await redis.exists(f"darwin:ws_reconnect:{_sha256(old_rec)}") == 0
        assert await adapter.verify_reconnect(new_rec) == ("agent-dev", "evt-rc-excl", "developer")
        assert await adapter.verify_reconnect(qe_rec) == ("agent-dev", "evt-rc-excl", "qe")

        # Event-wide role sweep (agent_id="") with exclude_token preserves new_rec across prior agents
        await adapter.revoke_reconnect("", "evt-rc-excl", role="developer", exclude_token=new_rec)
        assert await adapter.verify_reconnect(other_old) is None
        assert await adapter.verify_reconnect(new_rec) == ("agent-dev", "evt-rc-excl", "developer")
        assert await adapter.verify_reconnect(qe_rec) == ("agent-dev", "evt-rc-excl", "qe")

    @pytest.mark.asyncio
    async def test_rr_m1_mint_rejects_colliding_task_id_without_overwriting_by_task(self) -> None:
        """RR-M1: Calling mint(claims) with an existing task_id fails atomically via SET NX without overwriting prior _BY_TASK entry."""
        redis = _make_fakeredis()
        adapter = _make_adapter(redis)

        claims1 = _make_claims(task_id="task-collide", event_id="evt-col-1", role="developer")
        tok1 = await adapter.mint(claims1)
        by_task_before = await redis.get("darwin:task_token_by_task:task-collide")
        evt1_before = await redis.smembers("darwin:task_token_by_event:evt-col-1")
        assert by_task_before is not None

        claims2 = _make_claims(task_id="task-collide", event_id="evt-col-2", role="qe")
        with pytest.raises((ValueError, FileExistsError)):
            await adapter.mint(claims2)

        assert await redis.get("darwin:task_token_by_task:task-collide") == by_task_before
        assert await adapter.verify(tok1) == claims1
        assert await redis.smembers("darwin:task_token_by_event:evt-col-1") == evt1_before
        assert await redis.exists("darwin:task_token_by_event:evt-col-2") == 0
        assert await redis.keys("darwin:task_token:*") == [f"darwin:task_token:{_sha256(tok1)}"]

    @pytest.mark.asyncio
    async def test_rr_m2_expired_ws_reconnect_returns_none(self) -> None:
        """RR-M2: Expired darwin:ws_reconnect:{dig} in Redis returns verify_reconnect(...) is None."""
        redis = _make_fakeredis()
        adapter = _make_adapter(redis)

        rec_tok = await adapter.mint_reconnect("agent-exp", "evt-rc-exp", "developer")
        rec_key = f"darwin:ws_reconnect:{_sha256(rec_tok)}"
        await redis.pexpire(rec_key, 1)
        await asyncio.sleep(0.05)

        assert await adapter.verify_reconnect(rec_tok) is None


class TestRound5MissingTokenPort:
    """R5-M3: TaskTokenPort declares and TaskTokenRedisAdapter implements missing-token counter methods."""

    def test_r5_m3_port_declares_async_missing_token_methods(self) -> None:
        """R5-M3: TaskTokenPort declares async record_missing_token(route: str) and get_missing_token_counts()."""
        from src.iam.ports_task_token import TaskTokenPort

        for name in ("record_missing_token", "get_missing_token_counts"):
            assert hasattr(TaskTokenPort, name), f"TaskTokenPort missing method {name}"
            assert inspect.iscoroutinefunction(getattr(TaskTokenPort, name)), (
                f"TaskTokenPort.{name} must be async def"
            )

        sig = inspect.signature(TaskTokenPort.record_missing_token)
        assert "route" in sig.parameters, "TaskTokenPort.record_missing_token must accept route parameter"

    @pytest.mark.asyncio
    async def test_r5_m3_adapter_records_and_reads_missing_token_counts_in_redis(self) -> None:
        """R5-M3: TaskTokenRedisAdapter persists missing-token route counts in darwin:iam:task_token_missing and returns dict[str, int]."""
        redis = _make_fakeredis()
        adapter = _make_adapter(redis)

        assert await adapter.get_missing_token_counts() == {}

        await adapter.record_missing_token("/events/{event_id}/document")
        await adapter.record_missing_token("/events/{event_id}/document")
        await adapter.record_missing_token("/queue/active/sidecar")

        raw_hash = await redis.hgetall("darwin:iam:task_token_missing")
        assert raw_hash == {
            "/events/{event_id}/document": "2",
            "/queue/active/sidecar": "1",
        }

        counts = await adapter.get_missing_token_counts()
        assert counts == {
            "/events/{event_id}/document": 2,
            "/queue/active/sidecar": 1,
        }
        assert all(isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) for k, v in counts.items())

        # Survives adapter reinstantiation against shared Redis
        restarted_adapter = _make_adapter(redis)
        assert await restarted_adapter.get_missing_token_counts() == {
            "/events/{event_id}/document": 2,
            "/queue/active/sidecar": 1,
        }


def _assert_no_bytes_repr_leak(recorded_ops: list[tuple[str, tuple[object, ...]]]) -> None:
    for op_name, args in recorded_ops:
        for arg in args:
            if isinstance(arg, str):
                assert "b'" not in arg and not arg.endswith("'"), (
                    f"Leaked raw bytes repr in Redis {op_name} arg: {arg!r}"
                )


class TestRound6BytesSmembersDecoding:
    """R6-L3: TaskTokenRedisAdapter decodes raw bytes from redis.smembers without leaking b'...' prefixes."""

    @pytest.mark.asyncio
    async def test_r6_l3_revoke_event_decodes_raw_bytes_smembers_without_leaking_b_prefix(self) -> None:
        """R6-L3: Given decode_responses=False FakeRedis, revoke_event decodes bytes smembers cleanly."""
        redis = _make_fakeredis(decode_responses=False)
        recorded_ops = _spy_pipeline_ops(redis)
        adapter = _make_adapter(redis)

        tok_a = await adapter.mint(_make_claims(task_id="task-r6-a", event_id="evt-r6"))
        tok_b = await adapter.mint(_make_claims(task_id="task-r6-b", event_id="evt-r6"))
        tok_other = await adapter.mint(_make_claims(task_id="task-r6-other", event_id="evt-r6-other"))

        rec_a = await adapter.mint_reconnect("agent-r6-a", "evt-r6", "developer")
        rec_b = await adapter.mint_reconnect("agent-r6-b", "evt-r6", "qe")
        rec_other = await adapter.mint_reconnect("agent-r6-other", "evt-r6-other", "developer")

        raw_evt_members = await redis.smembers("darwin:task_token_by_event:evt-r6")
        raw_rec_members = await redis.smembers("darwin:ws_reconnect_by_event:evt-r6")
        assert raw_evt_members and all(isinstance(m, bytes) for m in raw_evt_members)
        assert raw_rec_members and all(isinstance(m, bytes) for m in raw_rec_members)

        await adapter.revoke_event("evt-r6")

        _assert_no_bytes_repr_leak(recorded_ops)
        assert await redis.exists(f"darwin:task_token:{_sha256(tok_a)}") == 0
        assert await redis.exists(f"darwin:task_token:{_sha256(tok_b)}") == 0
        assert await redis.exists("darwin:task_token_by_task:task-r6-a") == 0
        assert await redis.exists("darwin:task_token_by_task:task-r6-b") == 0
        assert await redis.exists("darwin:task_token_by_event:evt-r6") == 0
        assert await redis.exists(f"darwin:ws_reconnect:{_sha256(rec_a)}") == 0
        assert await redis.exists(f"darwin:ws_reconnect:{_sha256(rec_b)}") == 0
        assert await redis.exists("darwin:ws_reconnect_by_event:evt-r6") == 0
        assert await redis.smembers("darwin:ws_reconnect_by_agent:agent-r6-a") == set()
        assert await redis.smembers("darwin:ws_reconnect_by_agent:agent-r6-b") == set()

        # Sibling event credentials remain intact
        assert await redis.exists(f"darwin:task_token:{_sha256(tok_other)}") == 1
        assert await redis.exists(f"darwin:ws_reconnect:{_sha256(rec_other)}") == 1

    @pytest.mark.asyncio
    async def test_r6_l3_revoke_reconnect_decodes_raw_bytes_smembers_without_leaking_b_prefix(self) -> None:
        """R6-L3: Given decode_responses=False FakeRedis, revoke_reconnect decodes bytes smembers across agent/event sweeps."""
        redis = _make_fakeredis(decode_responses=False)
        recorded_ops = _spy_pipeline_ops(redis)
        adapter = _make_adapter(redis)

        old_rec = await adapter.mint_reconnect("agent-r6-dev", "evt-r6-rc", "developer")
        new_rec = await adapter.mint_reconnect("agent-r6-dev", "evt-r6-rc", "developer")
        qe_rec = await adapter.mint_reconnect("agent-r6-dev", "evt-r6-rc", "qe")
        other_rec = await adapter.mint_reconnect("agent-r6-other", "evt-r6-rc", "developer")

        raw_agent_members = await redis.smembers("darwin:ws_reconnect_by_agent:agent-r6-dev")
        assert raw_agent_members and all(isinstance(m, bytes) for m in raw_agent_members)

        # Role-selective + exclude_token revoke via _REC_AGENT bytes members
        await adapter.revoke_reconnect("agent-r6-dev", "evt-r6-rc", role="developer", exclude_token=new_rec)
        _assert_no_bytes_repr_leak(recorded_ops)
        assert await redis.exists(f"darwin:ws_reconnect:{_sha256(old_rec)}") == 0
        assert await redis.exists(f"darwin:ws_reconnect:{_sha256(new_rec)}") == 1
        assert await redis.exists(f"darwin:ws_reconnect:{_sha256(qe_rec)}") == 1
        assert await redis.smembers("darwin:ws_reconnect_by_agent:agent-r6-dev") == {
            f"{_sha256(new_rec)}:evt-r6-rc:developer".encode("utf-8"),
            f"{_sha256(qe_rec)}:evt-r6-rc:qe".encode("utf-8"),
        }
        assert f"{_sha256(old_rec)}:agent-r6-dev:developer".encode("utf-8") not in await redis.smembers(
            "darwin:ws_reconnect_by_event:evt-r6-rc"
        )

        # Event-wide role sweep (agent_id="") via _REC_EVT bytes members
        await adapter.revoke_reconnect("", "evt-r6-rc", role="developer", exclude_token=new_rec)
        _assert_no_bytes_repr_leak(recorded_ops)
        assert await redis.exists(f"darwin:ws_reconnect:{_sha256(other_rec)}") == 0
        assert await redis.smembers("darwin:ws_reconnect_by_agent:agent-r6-other") == set()
        assert await redis.exists(f"darwin:ws_reconnect:{_sha256(new_rec)}") == 1
        assert await redis.exists(f"darwin:ws_reconnect:{_sha256(qe_rec)}") == 1

        # Full agent/event revoke (role=None)
        await adapter.revoke_reconnect("agent-r6-dev", "evt-r6-rc")
        _assert_no_bytes_repr_leak(recorded_ops)
        assert await redis.exists(f"darwin:ws_reconnect:{_sha256(new_rec)}") == 0
        assert await redis.exists(f"darwin:ws_reconnect:{_sha256(qe_rec)}") == 0
        assert await redis.smembers("darwin:ws_reconnect_by_agent:agent-r6-dev") == set()
        assert await redis.smembers("darwin:ws_reconnect_by_event:evt-r6-rc") == set()

