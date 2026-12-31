# tests/test_escalation_flag_blackboard.py
# @ai-rules:
# 1. [Constraint]: Existing TestClearEscalationFlagLegacyCas/TestHasStagedEscalation use AsyncMock
#    redis (Lua script simulated in Python); TestIncidentSuppressionFakeRedis uses real
#    fakeredis.aioredis.FakeRedis (with Lua, no decode_responses=True) for SETEX/bytes/CAS checks.
# 2. [Gotcha]: Keep _simulate_lua() in lock-step with BlackboardState._LUA_CLEAR_ESCALATION.
"""BlackboardState.clear_escalation_flag legacy-field CAS + has_staged_escalation."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.state.blackboard import BlackboardState


def _bb():
    redis = AsyncMock()
    script = AsyncMock(return_value=1)
    redis.register_script = MagicMock(return_value=script)
    return BlackboardState(redis), redis, script


def _simulate_lua(hash_data: dict, args: list[str]) -> int:
    """Python mirror of _LUA_CLEAR_ESCALATION: ARGV[1]=event id, ARGV[2..]=fields."""
    expected = args[0]
    fields = args[1:] or ["escalation_flag"]
    deleted = 0
    for field in fields:
        val = hash_data.get(field)
        if val:
            prefix = val.split("|", 1)[0]
            if prefix == expected:
                del hash_data[field]
                deleted += 1
    return deleted


class TestClearEscalationFlagLegacyCas:
    async def test_cas_passes_scoped_and_legacy_field_to_lua(self):
        bb, redis, script = _bb()
        res = await bb.clear_escalation_flag("svc", scope="jenkins", expected_event_id="evt-1")
        assert res == 1
        script.assert_awaited_once_with(
            keys=["darwin:service:svc"],
            args=["evt-1", "escalation_flag:jenkins", "escalation_flag"],
        )
        redis.hdel.assert_not_called()  # no unconditional legacy delete under CAS

    async def test_cas_returns_zero_when_nothing_matched(self):
        bb, _, script = _bb()
        script.return_value = 0
        assert await bb.clear_escalation_flag("svc", scope="jenkins", expected_event_id="evt-x") == 0

    async def test_unconditional_clear_deletes_scoped_and_legacy(self):
        bb, redis, script = _bb()
        redis.hdel.return_value = 2
        res = await bb.clear_escalation_flag("svc", scope="jenkins")
        assert res == 2
        redis.hdel.assert_awaited_once_with(
            "darwin:service:svc", "escalation_flag:jenkins", "escalation_flag",
        )
        script.assert_not_called()

    def test_lua_source_compares_every_field_before_deleting(self):
        lua = BlackboardState._LUA_CLEAR_ESCALATION
        assert "for i = 2, nfields do" in lua
        assert lua.count("HDEL") == 1  # only inside the prefix-match branch
        assert "prefix == ARGV[1]" in lua

    def test_lua_semantics_legacy_of_other_event_is_preserved(self):
        h = {"escalation_flag:jenkins": "evt-1|a", "escalation_flag": "evt-2|legacy"}
        assert _simulate_lua(h, ["evt-1", "escalation_flag:jenkins", "escalation_flag"]) == 1
        assert h == {"escalation_flag": "evt-2|legacy"}

    def test_lua_semantics_legacy_of_same_event_is_cleared(self):
        h = {"escalation_flag:jenkins": "evt-1|a", "escalation_flag": "evt-1|legacy"}
        assert _simulate_lua(h, ["evt-1", "escalation_flag:jenkins", "escalation_flag"]) == 2
        assert h == {}

    def test_lua_semantics_flag_read_from_legacy_field_only(self):
        h = {"escalation_flag": "evt-1|legacy"}
        assert _simulate_lua(h, ["evt-1", "escalation_flag:jenkins", "escalation_flag"]) == 1
        assert h == {}

    def test_lua_semantics_no_match_returns_zero(self):
        h = {"escalation_flag:jenkins": "evt-9|a", "escalation_flag": "evt-8|b"}
        assert _simulate_lua(h, ["evt-1", "escalation_flag:jenkins", "escalation_flag"]) == 0
        assert len(h) == 2


class TestHasStagedEscalation:
    async def test_found_in_pending(self):
        bb, redis, _ = _bb()
        redis.zrange.return_value = [json.dumps({"event_id": "evt-1", "service": "s"})]
        redis.smembers.return_value = set()
        assert await bb.has_staged_escalation("evt-1") is True
        redis.zrange.assert_awaited_once_with(BlackboardState.NIGHTWATCHER_PENDING, 0, -1)
        redis.smembers.assert_awaited_once_with(BlackboardState.NIGHTWATCHER_INFLIGHT)

    async def test_found_in_inflight_bytes(self):
        bb, redis, _ = _bb()
        redis.zrange.return_value = []
        redis.smembers.return_value = {json.dumps({"event_id": "evt-2"}).encode()}
        assert await bb.has_staged_escalation("evt-2") is True

    async def test_not_found_and_substring_ids_do_not_match(self):
        bb, redis, _ = _bb()
        redis.zrange.return_value = [json.dumps({"event_id": "evt-10"})]
        redis.smembers.return_value = set()
        assert await bb.has_staged_escalation("evt-1") is False

    async def test_corrupt_members_are_skipped(self):
        bb, redis, _ = _bb()
        redis.zrange.return_value = ["not-json", json.dumps({"event_id": "evt-3"})]
        redis.smembers.return_value = {"{broken"}
        assert await bb.has_staged_escalation("evt-3") is True

    async def test_redis_error_propagates(self):
        bb, redis, _ = _bb()
        redis.zrange.side_effect = ConnectionError("down")
        with pytest.raises(ConnectionError):
            await bb.has_staged_escalation("evt-1")


class TestIncidentSuppressionFakeRedis:
    """Real fakeredis (no decode_responses=True, with Lua) tests for incident suppression."""

    @pytest.fixture
    async def real_bb(self):
        import fakeredis.aioredis

        redis = fakeredis.aioredis.FakeRedis()
        bb = BlackboardState(redis)
        yield bb, redis
        await redis.aclose()

    async def test_set_get_clear_lifecycle_and_bytes_decode(self, real_bb):
        bb, redis = real_bb
        key = "darwin:escalation:incident:sync:openshift-gitops/app-a"

        assert await bb.get_incident_suppression("openshift-gitops/app-a", scope="sync") is None
        ok = await bb.set_incident_suppression(
            "openshift-gitops/app-a", "sync", "VMER-3254",
            event_id="evt-123", reason="argocd sync drift",
        )
        assert ok is True
        raw = await redis.get(key)
        assert isinstance(raw, bytes)
        assert raw.decode("utf-8") == "VMER-3254|evt-123|argocd sync drift"
        ttl = await redis.ttl(key)
        assert 21580 <= ttl <= 21600

        val = await bb.get_incident_suppression("openshift-gitops/app-a", scope="sync")
        assert isinstance(val, str)
        assert val == "VMER-3254|evt-123|argocd sync drift"

        deleted = await bb.clear_incident_suppression("openshift-gitops/app-a", scope="sync")
        assert deleted == 1
        assert await bb.get_incident_suppression("openshift-gitops/app-a", scope="sync") is None
        assert await bb.clear_incident_suppression("openshift-gitops/app-a", scope="sync") == 0

    @pytest.mark.parametrize(
        "env_val,expect_written,min_ttl,max_ttl",
        [
            (None, True, 21580, 21600),
            ("", True, 21580, 21600),
            ("not-an-int", True, 21580, 21600),
            ("0", False, None, None),
            ("-30", False, None, None),
            ("999999", True, 86380, 86400),
            ("3600", True, 3580, 3600),
        ],
    )
    async def test_dynamic_env_ttl_parsing_and_clamps(
        self, real_bb, monkeypatch, env_val, expect_written, min_ttl, max_ttl,
    ):
        bb, redis = real_bb
        if env_val is None:
            monkeypatch.delenv("INCIDENT_SUPPRESSION_TTL_S", raising=False)
        else:
            monkeypatch.setenv("INCIDENT_SUPPRESSION_TTL_S", env_val)

        ok = await bb.set_incident_suppression("svc-a", "health", "VMER-100", event_id="evt-1")
        key = "darwin:escalation:incident:health:svc-a"
        assert ok is expect_written
        if expect_written:
            ttl = await redis.ttl(key)
            assert min_ttl <= ttl <= max_ttl
        else:
            assert await redis.get(key) is None

    @pytest.mark.parametrize(
        "explicit_ttl,expect_written,min_ttl,max_ttl",
        [
            (0, False, None, None),
            (-10, False, None, None),
            (300, True, 280, 300),
            (999999, True, 86380, 86400),
        ],
    )
    async def test_explicit_ttl_s_clamp_and_disable(
        self, real_bb, explicit_ttl, expect_written, min_ttl, max_ttl,
    ):
        bb, redis = real_bb
        ok = await bb.set_incident_suppression(
            "svc-a", "kargo", "VMER-200", event_id="evt-2", ttl_s=explicit_ttl,
        )
        key = "darwin:escalation:incident:kargo:svc-a"
        assert ok is expect_written
        if expect_written:
            ttl = await redis.ttl(key)
            assert min_ttl <= ttl <= max_ttl
        else:
            assert await redis.get(key) is None

    @pytest.mark.parametrize("scope", ["health", "sync", "kargo", "jenkins"])
    async def test_valid_suppression_scopes_accepted(self, real_bb, scope):
        bb, _ = real_bb
        assert await bb.set_incident_suppression("svc-a", scope, "VMER-1", event_id="evt-1") is True
        assert await bb.get_incident_suppression("svc-a", scope=scope) == "VMER-1|evt-1|"
        assert await bb.clear_incident_suppression("svc-a", scope=scope) == 1

    @pytest.mark.parametrize("bad_scope", ["review", "", "unknown", "HEALTH", "health "])
    async def test_invalid_scopes_rejected_across_all_methods(self, real_bb, bad_scope):
        bb, redis = real_bb
        assert await bb.set_incident_suppression("svc-a", bad_scope, "VMER-1", event_id="e1") is False
        assert await bb.get_incident_suppression("svc-a", scope=bad_scope) is None
        assert await bb.clear_incident_suppression("svc-a", scope=bad_scope) == 0
        assert await redis.keys("darwin:escalation:incident:*") == []

    @pytest.mark.parametrize(
        "bad_service",
        [
            "",
            "   ",
            " svc-a",
            "svc-a ",
            "a" * 257,
            "svc\na",
            "svc\ra",
            "svc\x00a",
            "svc\x7fa",
            "svc*",
            "svc?",
            "svc[0]",
            "svc]",
            "ns:svc",
        ],
    )
    async def test_invalid_service_rejected_across_all_methods(self, real_bb, bad_service):
        bb, redis = real_bb
        assert await bb.set_incident_suppression(bad_service, "health", "VMER-1") is False
        assert await bb.get_incident_suppression(bad_service, scope="health") is None
        assert await bb.clear_incident_suppression(bad_service, scope="health") == 0
        assert await redis.keys("darwin:escalation:incident:*") == []

    @pytest.mark.parametrize(
        "good_service",
        [
            "openshift-gitops/argocd-app",
            "verify-cnv-4.23.z-build-tier1|4.23",
            "a" * 256,
        ],
    )
    async def test_valid_service_preserves_slash_and_pipe_and_max_len(self, real_bb, good_service):
        bb, _ = real_bb
        scope = "jenkins" if "|" in good_service else "sync"
        assert await bb.set_incident_suppression(good_service, scope, "VMER-42", event_id="e1") is True
        assert await bb.get_incident_suppression(good_service, scope=scope) == "VMER-42|e1|"

    @pytest.mark.parametrize(
        "bad_key",
        ["", "   ", "vmer-123", "VMER-123\n", "VMER-abc", "123-45", "A" * 63 + "-1"],
    )
    async def test_invalid_or_oversize_jira_key_rejected(self, real_bb, bad_key):
        bb, redis = real_bb
        assert await bb.set_incident_suppression("svc-a", "sync", bad_key, event_id="evt-1") is False
        assert await redis.get("darwin:escalation:incident:sync:svc-a") is None

    async def test_max_len_64_jira_key_and_underscore_project_accepted(self, real_bb):
        bb, _ = real_bb
        key_64 = "A" * 62 + "-1"
        assert len(key_64) == 64
        assert await bb.set_incident_suppression("svc-a", "sync", key_64, event_id="evt-1") is True
        assert await bb.set_incident_suppression("svc-b", "sync", "TEAM_1-99", event_id="evt-2") is True

    async def test_event_id_and_reason_sanitization(self, real_bb):
        bb, _ = real_bb
        raw_eid = "evt-1|inj\nnext\x00" + "x" * 200
        raw_reason = "<context>bad</context>\n[!call:exec] ghp_" + "A" * 36 + " | pipe |" + "r" * 120
        assert await bb.set_incident_suppression(
            "svc-a", "sync", "VMER-3254", event_id=raw_eid, reason=raw_reason,
        ) is True
        val = await bb.get_incident_suppression("svc-a", scope="sync")
        assert val is not None
        issue_key, safe_eid, safe_reason = val.split("|", 2)
        assert issue_key == "VMER-3254"
        assert "|" not in safe_eid
        assert "\n" not in safe_eid and "\x00" not in safe_eid
        assert len(safe_eid) <= 128
        assert "|" not in safe_reason
        assert "<context>" not in safe_reason and "\n" not in safe_reason
        assert "[!call:" not in safe_reason
        assert "ghp_" not in safe_reason
        assert len(safe_reason) <= 100

    async def test_unconditional_clear_deletes_both_and_returns_hdel_count_only(self, real_bb):
        bb, redis = real_bb
        await redis.hset(
            "darwin:service:svc-a",
            mapping={"escalation_flag:health": "evt-1|r", "escalation_flag": "evt-0|legacy"},
        )
        await bb.set_incident_suppression("svc-a", "health", "VMER-10", event_id="evt-1")

        # Deletes scoped + legacy hash fields (2) AND suppression key, but returns hdel count ONLY (2)
        result = await bb.clear_escalation_flag("svc-a", scope="health")
        assert result == 2
        assert await redis.hget("darwin:service:svc-a", "escalation_flag:health") is None
        assert await redis.hget("darwin:service:svc-a", "escalation_flag") is None
        assert await bb.get_incident_suppression("svc-a", scope="health") is None

        # Only suppression key present: deleted cleanly, returns hdel count 0
        await bb.set_incident_suppression("svc-a", "health", "VMER-11", event_id="evt-2")
        assert await bb.clear_escalation_flag("svc-a", scope="health") == 0
        assert await bb.get_incident_suppression("svc-a", scope="health") is None

    async def test_cas_clear_preserves_incident_suppression_key(self, real_bb):
        bb, redis = real_bb
        await bb.set_escalation_flag("svc-a", "evt-1", "sync drift", scope="sync")
        await bb.set_incident_suppression("svc-a", "sync", "VMER-3254", event_id="evt-1", reason="drift")

        # Matching CAS clears staged hash field ONLY, preserving suppression key
        cleared = await bb.clear_escalation_flag("svc-a", scope="sync", expected_event_id="evt-1")
        assert cleared == 1
        assert await bb.get_escalation_flag("svc-a", scope="sync") is None
        assert await bb.get_incident_suppression("svc-a", scope="sync") == "VMER-3254|evt-1|drift"

        # Mismatched CAS also preserves suppression key
        assert await bb.clear_escalation_flag("svc-a", scope="sync", expected_event_id="evt-other") == 0
        assert await bb.get_incident_suppression("svc-a", scope="sync") == "VMER-3254|evt-1|drift"

    async def test_transition_matching_flag_sets_suppression_and_binding(self, real_bb):
        bb, redis = real_bb
        await bb.set_escalation_flag("svc-a", "evt-1", "sync drift", scope="sync")

        cleared, stored = await bb.transition_escalation_to_suppression(
            "svc-a", "sync", "evt-1", "VMER-3254", reason="drift", ttl_s=3600,
        )
        assert (cleared, stored) == (1, True)
        assert await bb.get_escalation_flag("svc-a", scope="sync") is None
        assert await bb.get_incident_suppression("svc-a", scope="sync") == "VMER-3254|evt-1|drift"
        supp_ttl = await redis.ttl("darwin:escalation:incident:sync:svc-a")
        binding_ttl = await redis.ttl("darwin:escalation:incident_binding:sync:svc-a")
        assert 3580 <= supp_ttl <= 3600
        assert 604780 <= binding_ttl <= 604800
        assert await bb.has_incident_binding("svc-a", "sync", "VMER-3254") is True
        assert await bb.has_incident_binding("svc-a", "sync", "VMER-9999") is False

    async def test_transition_missing_or_mismatched_flag_writes_neither(self, real_bb):
        bb, redis = real_bb
        # Missing flag
        assert await bb.transition_escalation_to_suppression(
            "svc-a", "health", "evt-1", "VMER-100", reason="down",
        ) == (0, False)
        assert await bb.get_incident_suppression("svc-a", scope="health") is None
        assert await redis.get("darwin:escalation:incident_binding:health:svc-a") is None

        # Mismatched newer flag preserved, nothing written
        await bb.set_escalation_flag("svc-a", "evt-2", "newer issue", scope="health")
        assert await bb.transition_escalation_to_suppression(
            "svc-a", "health", "evt-1", "VMER-100", reason="old",
        ) == (0, False)
        assert await bb.get_escalation_flag("svc-a", scope="health") == b"evt-2|newer issue"
        assert await bb.get_incident_suppression("svc-a", scope="health") is None
        assert await redis.get("darwin:escalation:incident_binding:health:svc-a") is None

    async def test_transition_ttl_disabled_clears_flag_and_writes_neither(self, real_bb):
        bb, redis = real_bb
        await bb.set_escalation_flag("svc-a", "evt-1", "drift", scope="sync")

        cleared, stored = await bb.transition_escalation_to_suppression(
            "svc-a", "sync", "evt-1", "VMER-3254", reason="drift", ttl_s=0,
        )
        assert (cleared, stored) == (1, False)
        assert await bb.get_escalation_flag("svc-a", scope="sync") is None
        assert await bb.get_incident_suppression("svc-a", scope="sync") is None
        assert await redis.get("darwin:escalation:incident_binding:sync:svc-a") is None

    async def test_transition_empty_event_id_does_not_unconditionally_clear(self, real_bb):
        bb, _ = real_bb
        await bb.set_escalation_flag("svc-a", "evt-live", "active", scope="health")
        assert await bb.transition_escalation_to_suppression(
            "svc-a", "health", "", "VMER-100", reason="bad",
        ) == (0, False)
        assert await bb.get_escalation_flag("svc-a", scope="health") == b"evt-live|active"

    async def test_clear_incident_suppression_removes_binding_and_returns_supp_count(self, real_bb):
        bb, redis = real_bb
        await bb.set_escalation_flag("svc-a", "evt-1", "drift", scope="sync")
        assert await bb.transition_escalation_to_suppression(
            "svc-a", "sync", "evt-1", "VMER-3254", reason="drift",
        ) == (1, True)

        assert await bb.clear_incident_suppression("svc-a", scope="sync") == 1
        assert await bb.get_incident_suppression("svc-a", scope="sync") is None
        assert await redis.get("darwin:escalation:incident_binding:sync:svc-a") is None
        assert await bb.has_incident_binding("svc-a", "sync", "VMER-3254") is False

        # Binding alone deleted cleanly, returns 0 (no suppression key)
        await redis.set("darwin:escalation:incident_binding:sync:svc-a", "VMER-3254")
        assert await bb.clear_incident_suppression("svc-a", scope="sync") == 0
        assert await redis.get("darwin:escalation:incident_binding:sync:svc-a") is None

    async def test_set_incident_suppression_record_binding_flag(self, real_bb):
        bb, redis = real_bb
        assert await bb.set_incident_suppression(
            "svc-a", "sync", "VMER-100", event_id="evt-1", record_binding=False,
        ) is True
        assert await redis.get("darwin:escalation:incident_binding:sync:svc-a") is None
        assert await bb.has_incident_binding("svc-a", "sync", "VMER-100") is False

        assert await bb.set_incident_suppression(
            "svc-b", "sync", "VMER-101", event_id="evt-2", record_binding=True,
        ) is True
        assert await bb.has_incident_binding("svc-b", "sync", "VMER-101") is True

    async def test_non_bytes_str_redis_get_fails_closed(self):
        bb, _, _ = _bb()
        # redis.get is an unstubbed AsyncMock (not bytes/str)
        assert await bb.get_incident_suppression("svc-a", scope="health") is None
        assert await bb.has_incident_binding("svc-a", "health", "VMER-100") is False

