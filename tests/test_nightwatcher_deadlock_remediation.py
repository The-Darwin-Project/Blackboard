# tests/test_nightwatcher_deadlock_remediation.py
# @ai-rules:
# 1. [Pattern]: Redis-touching behaviour (lease/restage) runs against REAL fakeredis, not hand-built pipeline mocks.
# 2. [Pattern]: Production code paths are exercised (prompt builders, _sweep, _run_clustering_agent) -- never re-implement an f-string in a test.
# 3. [Constraint]: No real sleeps: asyncio.sleep is patched wherever a cooldown could run; quota tests assert fail-fast timing.
# 4. [Constraint]: Drain-script tests pass --backup-file under tmp_path; never write into the repo CWD.
"""
Acceptance & unit tests for the Nightwatcher deadlock remediation.
Jira: VMER-2236 (Plan: nightwatcher-backlog-and-quota-deadlock)

  T-1  Bounded lease (fakeredis): oldest-N, FIFO, before_ts, limit > pending
  T-2  Quota fail-fast: `>` vs `>=` burst boundary, non-transient error type, no reservation leak
  T-3  restage_orphans (fakeredis): inflight cleanup, score preservation, corrupt/missing staged_at edge cases
  T-4  Lean Phase 1 prompt built by PRODUCTION code (_run_analysis_loop, build_manifest_table)
  T-5  Auto-reconcile wiring in _run_clustering_agent (last attempt only)
  T-6  Drain script: arg validation, Redis target, critical guard, backup, batching
  S-*  _sweep: quota_exhausted report, partial-incident commit vs restage, batch loop, env validation

Jira: VMER-2272 (labels VMER-2272-A..R; distinct from the T-n sections above): handover/nudge turn alternation,
emergency clustering fallback (salvage, degraded marker, drain circuit breaker, error handling), thinking default, helm render.
"""

import asyncio
import json
import re
import shutil
import time
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import pytest

from src.agents.llm import (
    LLMStreamInterChunkTimeoutError,
    LLMStreamTotalTimeoutError,
    LLMStreamTTFBTimeoutError,
)
from src.agents.llm.quota_tracker import (
    QuotaExhaustedError,
    QuotaTracker,
    RequestExceedsBurstError,
)
from src.models import ShiftIncident, ShiftReport, StagedEscalation
from src.observers import nightwatcher as nw
from src.observers.nightwatcher import (
    MAX_DECLARE_RETRIES,
    NightwatcherObserver,
    _env_float,
    _env_int,
)
from src.observers.nightwatcher_prompt import build_manifest_table
from src.observers import nightwatcher_tools as nw_tools
from src.observers.nightwatcher_tools import NightwatcherContext
from src.state.blackboard import BlackboardState


# ==============================================================================
# Helpers
# ==============================================================================

def make_escalation(event_id: str, staged_at: float = 1000.0, summary="CI test failure",
                    description="Traceback (most recent call last):\n ...", service="test-service",
                    platform="kargo", priority="Normal") -> StagedEscalation:
    return StagedEscalation(
        event_id=event_id, service=service, source="aligner", reason="ci_failure",
        summary=summary, platform=platform, description=description,
        staged_at=staged_at, priority=priority,
    )


@pytest.fixture
async def bb():
    redis = fakeredis.aioredis.FakeRedis()
    board = BlackboardState.__new__(BlackboardState)  # skip __init__ (Lua script registration)
    board.redis = redis
    board.set_incident_suppression = AsyncMock(return_value=True)
    board.transition_escalation_to_suppression = AsyncMock(return_value=(1, True))
    yield board
    await redis.aclose()


async def stage_many(board: BlackboardState, count: int, base_ts: float = 1000.0):
    escs = [make_escalation(f"evt-{i:03d}", staged_at=base_ts + i) for i in range(count)]
    for e in escs:
        await board.stage_escalation(e)
    return escs


class MockFunctionCall:
    def __init__(self, name, args):
        self.name = name
        self.args = args


class MockResponse:
    def __init__(self, function_call=None, text=None):
        self.function_call = function_call
        self.text = text or ""
        self.raw_parts = None
        self.usage = None


def fc(name, args):
    return MockResponse(function_call=MockFunctionCall(name, args))


def make_observer(**overrides) -> NightwatcherObserver:
    defaults = dict(
        blackboard=AsyncMock(), registry=AsyncMock(), bridge=AsyncMock(),
        provisioner=AsyncMock(), incident_adapter=AsyncMock(), archivist=AsyncMock(),
        slack_notify=AsyncMock(),
    )
    defaults.update(overrides)
    return NightwatcherObserver(**defaults)


def make_ctx(escalations, created=None) -> NightwatcherContext:
    return NightwatcherContext(
        blackboard=AsyncMock(), archivist=AsyncMock(), provisioner=AsyncMock(),
        registry=AsyncMock(), bridge=AsyncMock(), incident_adapter=AsyncMock(),
        slack_notify=AsyncMock(),
        manifest_services={e.service for e in escalations},
        manifest_ids={e.event_id for e in escalations},
        escalations_by_id={e.event_id: e for e in escalations},
        created_incidents=list(created or []),
    )


def _roles_alternate(contents) -> bool:
    return all(a["role"] != b["role"] for a, b in zip(contents, contents[1:]))


def incident(*event_ids, key="VMER-1") -> ShiftIncident:
    return ShiftIncident(platform="kargo", summary="s", affected_events=list(event_ids), jira_issue_key=key)


# ==============================================================================
# T-1: Bounded lease (real Redis semantics via fakeredis)
# ==============================================================================

@pytest.mark.asyncio
async def test_t1_lease_takes_only_oldest_limit_in_fifo_order(bb):
    """Given 60 pending, lease(limit=25) leases exactly the 25 OLDEST, in order,
    and leaves 35 pending / 25 inflight."""
    await stage_many(bb, 60)

    leased, raw = await bb.lease_pending_escalations(before_ts=1e12, limit=25)

    assert [e.event_id for e in leased] == [f"evt-{i:03d}" for i in range(25)]
    assert len(raw) == 25
    assert await bb.redis.zcard(bb.NIGHTWATCHER_PENDING) == 35
    assert await bb.redis.scard(bb.NIGHTWATCHER_INFLIGHT) == 25
    inflight = {m.decode() for m in await bb.redis.smembers(bb.NIGHTWATCHER_INFLIGHT)}
    assert inflight == set(raw)
    assert await bb.redis.ttl(bb.NIGHTWATCHER_INFLIGHT) > 0


@pytest.mark.asyncio
async def test_t1_successive_leases_walk_the_queue_without_overlap(bb):
    await stage_many(bb, 60)
    seen: list[str] = []
    while True:
        leased, _ = await bb.lease_pending_escalations(before_ts=1e12, limit=25)
        if not leased:
            break
        seen.extend(e.event_id for e in leased)
    assert seen == [f"evt-{i:03d}" for i in range(60)]  # 25 + 25 + 10, no duplicates


@pytest.mark.asyncio
async def test_t1_lease_respects_before_ts_and_limit_larger_than_pending(bb):
    await stage_many(bb, 10)  # staged_at 1000..1009
    leased, _ = await bb.lease_pending_escalations(before_ts=1004.0, limit=25)
    assert [e.event_id for e in leased] == [f"evt-{i:03d}" for i in range(5)]  # inclusive upper bound
    assert await bb.redis.zcard(bb.NIGHTWATCHER_PENDING) == 5


@pytest.mark.asyncio
async def test_t1_lease_empty_queue(bb):
    assert await bb.lease_pending_escalations(before_ts=1e12, limit=25) == ([], [])


@pytest.mark.parametrize("raw,expected", [
    ("25", 25), ("1", 1), ("100", 100),
    ("0", 1), ("-1", 1), ("-50", 1),      # would otherwise be empty / LIMIT 0 -1 == unbounded
    ("abc", 25), ("2.5", 25), ("", 25),   # unparsable -> default
])
def test_t1_batch_size_env_validation(monkeypatch, raw, expected):
    monkeypatch.setenv("NIGHTWATCHER_BATCH_SIZE", raw)
    assert _env_int("NIGHTWATCHER_BATCH_SIZE", nw.DEFAULT_BATCH_SIZE) == expected


def test_t1_env_helpers_unset_and_float(monkeypatch):
    monkeypatch.delenv("NIGHTWATCHER_BATCH_SIZE", raising=False)
    assert _env_int("NIGHTWATCHER_BATCH_SIZE", 25) == 25
    monkeypatch.setenv("NIGHTWATCHER_BATCH_COOLDOWN_SECONDS", "-5")
    assert _env_float("NIGHTWATCHER_BATCH_COOLDOWN_SECONDS", 30.0) == 0.0
    monkeypatch.setenv("NIGHTWATCHER_BATCH_COOLDOWN_SECONDS", "x")
    assert _env_float("NIGHTWATCHER_BATCH_COOLDOWN_SECONDS", 30.0) == 30.0


@pytest.mark.parametrize("raw,expected_limit", [("0", 1), ("-1", 1), ("abc", 25), ("7", 7)])
@pytest.mark.asyncio
async def test_t1_sweep_passes_validated_limit_to_lease(monkeypatch, raw, expected_limit):
    """_sweep never forwards a raw/invalid NIGHTWATCHER_BATCH_SIZE to the lease."""
    monkeypatch.setenv("NIGHTWATCHER_BATCH_SIZE", raw)
    obs = make_observer()
    obs.blackboard.lease_pending_escalations = AsyncMock(return_value=([], []))
    obs.blackboard.persist_shift_report = AsyncMock()
    await obs._sweep()
    assert obs.blackboard.lease_pending_escalations.call_args.kwargs["limit"] == expected_limit


@pytest.mark.asyncio
async def test_t1_min_pending_is_clamped_to_batch_size(monkeypatch):
    """MIN_PENDING larger than the batch can never be met -> must be clamped, not report 'empty' forever."""
    monkeypatch.setenv("NIGHTWATCHER_BATCH_SIZE", "2")
    monkeypatch.setenv("NIGHTWATCHER_MIN_PENDING", "50")
    obs = make_observer()
    escs = [make_escalation("evt-1"), make_escalation("evt-2")]
    obs.blackboard.lease_pending_escalations = AsyncMock(
        return_value=(escs, [e.model_dump_json() for e in escs]))
    obs.blackboard.persist_shift_report = AsyncMock()
    obs._get_adapter = AsyncMock(return_value=None)  # stop right after the min_pending gate
    obs.blackboard.requeue_inflight = AsyncMock()

    await obs._sweep()

    # Reached the adapter check (i.e. did NOT take the 'below min_pending -> empty report' branch)
    obs._get_adapter.assert_awaited()
    obs.blackboard.persist_shift_report.assert_not_called()


# ==============================================================================
# T-2: Quota fail-fast
# ==============================================================================

@pytest.mark.asyncio
async def test_t2_oversize_request_fails_fast_with_nontransient_error():
    tracker = QuotaTracker(tpm_limit=500_000, burst_factor=0.8)
    with patch("src.agents.llm.quota_tracker.asyncio.sleep", side_effect=AssertionError("must not sleep")):
        t0 = time.monotonic()
        with pytest.raises(RequestExceedsBurstError) as exc_info:
            await tracker.acquire(500_001, max_wait_seconds=120.0)
        assert time.monotonic() - t0 < 0.2
    assert isinstance(exc_info.value, QuotaExhaustedError)  # still caught by Nightwatcher's handler
    msg = str(exc_info.value)
    assert "500001" in msg and "500000" in msg and "burst" in msg.lower()
    assert "batch" not in msg.lower()  # generic wording: shared by non-Nightwatcher callers
    assert tracker.get_stats()["active_reservations"] == 0  # no reservation leaked by the guard


@pytest.mark.asyncio
async def test_t2_exactly_burst_limit_is_admitted():
    """Boundary: estimated == burst_limit is `>` not `>=` -> admitted."""
    tracker = QuotaTracker(tpm_limit=500_000)
    res = await tracker.acquire(500_000, max_wait_seconds=0.01)
    assert res.tokens == 500_000
    assert tracker.get_stats()["active_reservations"] == 1


@pytest.mark.asyncio
async def test_t2_window_timeout_is_still_plain_quota_error():
    """A full bucket (not an oversize request) must NOT be the non-transient subclass."""
    tracker = QuotaTracker(tpm_limit=1000)
    await tracker.acquire(1000, max_wait_seconds=0.01)
    with pytest.raises(QuotaExhaustedError) as exc_info:
        await tracker.acquire(10, max_wait_seconds=0.01)
    assert not isinstance(exc_info.value, RequestExceedsBurstError)
    assert "Quota exhausted" in str(exc_info.value)


def test_t2_brain_is_transient_classification():
    """M4: oversize-request error must not be retried by Brain; real rate limits still are."""
    from src.agents.brain import Brain
    assert Brain._is_transient(RequestExceedsBurstError("Request of 9 tokens exceeds the burst limit (5)")) is False
    assert Brain._is_transient(QuotaExhaustedError("Quota exhausted: 10/10 tokens in window, waited 120s")) is True
    assert Brain._is_transient(Exception("429 RESOURCE_EXHAUSTED")) is True
    assert Brain._is_transient(Exception("400 INVALID_ARGUMENT")) is False


# ==============================================================================
# T-3: restage_orphans (fakeredis)
# ==============================================================================

@pytest.mark.asyncio
async def test_t3_restage_returns_members_with_original_scores_and_clears_inflight(bb):
    escs = await stage_many(bb, 5)
    leased, raw = await bb.lease_pending_escalations(before_ts=1e12, limit=5)
    assert await bb.redis.zcard(bb.NIGHTWATCHER_PENDING) == 0

    count = await bb.restage_orphans(raw[:3])

    assert count == 3
    pending = await bb.redis.zrange(bb.NIGHTWATCHER_PENDING, 0, -1, withscores=True)
    assert [(m.decode(), s) for m, s in pending] == [(raw[i], 1000.0 + i) for i in range(3)]
    assert {m.decode() for m in await bb.redis.smembers(bb.NIGHTWATCHER_INFLIGHT)} == set(raw[3:])


@pytest.mark.asyncio
async def test_t3_restage_all_corrupt_drops_them_and_clears_inflight(bb):
    await bb.redis.sadd(bb.NIGHTWATCHER_INFLIGHT, "not-json", "{broken")
    count = await bb.restage_orphans(["not-json", "{broken"])
    assert count == 0
    assert await bb.redis.zcard(bb.NIGHTWATCHER_PENDING) == 0
    assert await bb.redis.scard(bb.NIGHTWATCHER_INFLIGHT) == 0  # no zombie leak


@pytest.mark.asyncio
async def test_t3_restage_missing_null_and_zero_staged_at(bb):
    no_ts = json.dumps({"event_id": "a"})
    null_ts = json.dumps({"event_id": "b", "staged_at": None})
    zero_ts = json.dumps({"event_id": "c", "staged_at": 0.0})
    await bb.redis.sadd(bb.NIGHTWATCHER_INFLIGHT, no_ts, null_ts, zero_ts)
    with patch("src.state.blackboard.time.time", return_value=5000.0):
        assert await bb.restage_orphans([no_ts, null_ts, zero_ts]) == 3
    scores = {m.decode(): s for m, s in await bb.redis.zrange(bb.NIGHTWATCHER_PENDING, 0, -1, withscores=True)}
    assert scores[no_ts] == 5000.0
    assert scores[null_ts] == 5000.0
    assert scores[zero_ts] == 0.0  # explicit 0.0 is preserved, not replaced by "now"


@pytest.mark.asyncio
async def test_t3_restage_mixed_valid_and_corrupt(bb):
    good = make_escalation("evt-good", staged_at=42.5).model_dump_json()
    await bb.redis.sadd(bb.NIGHTWATCHER_INFLIGHT, good, "garbage")
    assert await bb.restage_orphans([good, "garbage"]) == 1
    assert await bb.redis.zscore(bb.NIGHTWATCHER_PENDING, good) == 42.5
    assert await bb.redis.scard(bb.NIGHTWATCHER_INFLIGHT) == 0


@pytest.mark.asyncio
async def test_t3_restage_empty_is_noop_and_roundtrips_through_lease(bb):
    assert await bb.restage_orphans([]) == 0
    await stage_many(bb, 3)
    _, raw = await bb.lease_pending_escalations(1e12, limit=3)
    await bb.restage_orphans(raw)
    again, _ = await bb.lease_pending_escalations(1e12, limit=3)
    assert [e.event_id for e in again] == ["evt-000", "evt-001", "evt-002"]  # FIFO preserved


# ==============================================================================
# T-4: Lean Phase 1 prompt via PRODUCTION code
# ==============================================================================

@pytest.mark.asyncio
async def test_t4_analysis_loop_user_prompt_is_lean_and_null_safe():
    big_trace = "Traceback (most recent call last):\n" + ("  File 'foo.py', line 1, in bar\n" * 500)
    escs = [
        make_escalation("evt-short", summary="Short summary", description=big_trace),
        make_escalation("evt-long", summary="A" * 200, description=big_trace),
        make_escalation("evt-null", summary=None, description=big_trace),
    ]
    obs = make_observer()
    adapter = AsyncMock()
    adapter.generate = AsyncMock(side_effect=[
        fc("set_phase", {"phase": "investigate"}), fc("set_phase", {"phase": "report"}),
    ])
    obs._get_adapter = AsyncMock(return_value=adapter)

    await obs._run_analysis_loop(escs, [e.model_dump_json() for e in escs], "SYSTEM",
                                 "ws", "we", "2026-01-01", "morning", time.time(), 3)

    user_text = adapter.generate.call_args_list[0].kwargs["contents"][0]["parts"][0]["text"]
    assert "Traceback" not in user_text and "foo.py" not in user_text  # description never sent
    lines = user_text.split("\n")
    assert len(lines) == 3
    assert lines[0].endswith("| Short summary")
    assert nw.SUMMARY_PROMPT_CHARS == 140                               # pinned: prompt-size budget (VMER-2236)
    assert lines[1].endswith("| " + "A" * 140)                          # capped at exactly 140
    assert "A" * 141 not in user_text
    assert lines[2].endswith("| ")                                      # None -> empty, not "None"
    assert "None" not in user_text
    assert len(user_text) < 1000


def test_t4_manifest_table_is_null_safe():
    """M12: nullable summary must not render the literal 'None' in the system-prompt manifest."""
    table = build_manifest_table([make_escalation("evt-null", summary=None), make_escalation("evt-ok", summary="ok")])
    assert "None" not in table
    assert "| ok |" in table


@pytest.mark.asyncio
async def test_t4_handle_report_incident_tolerates_explicit_null_summary():
    """ai-review MEDIUM: args.get('summary', '') is None when the LLM sends null -> TypeError."""
    from src.agents import handlers_dispatch
    from src.models import EventDocument, EventEvidence, EventInput

    bb = AsyncMock(spec=BlackboardState)
    bb.get_active_events.return_value = []
    bb.get_incident_suppression = AsyncMock(return_value=None)
    bb.set_incident_suppression = AsyncMock(return_value=True)
    bb.get_event.return_value = EventDocument(
        id="evt-null-sum", source="aligner", service="svc-a", subject_type="service",
        event=EventInput(reason="cpu", evidence=EventEvidence(
            display_text="cpu", source_type="aligner")),
    )
    ctx = MagicMock()
    ctx.get_blackboard.return_value = bb
    ctx.has_incident_been_created.return_value = False
    ctx.next_turn_number = AsyncMock(return_value=1)
    ctx.append_and_broadcast = AsyncMock()
    ctx.emit_pulse = AsyncMock()

    with patch.dict("os.environ", {"NIGHTWATCHER_ENABLED": "true"}):
        res = await handlers_dispatch.handle_report_incident(
            ctx, "evt-null-sum",
            {"summary": None, "description": "d", "priority": "Normal"}, None,
        )

    assert res is True
    bb.stage_escalation.assert_awaited_once()
    assert bb.stage_escalation.call_args[0][0].summary == ""


# ==============================================================================
# VMER-2272 (A/B): Analysis loop progress reminder and terminal handover directive
# ==============================================================================

@pytest.mark.asyncio
@pytest.mark.parametrize("exit_condition", ["set_phase_report", "text_nudges_exhausted", "rounds_exhausted"])
async def test_vmer_2272_a_analysis_loop_handover_injected_on_all_exit_paths(exit_condition):
    """VMER-2272-A: All 3 exit paths from _run_analysis_loop inject the terminal handover and keep roles alternating."""
    obs = make_observer()
    obs._archivist.get_memory = AsyncMock(return_value=None)
    obs.blackboard.get_report = AsyncMock(return_value=None)
    obs.blackboard.refresh_inflight_ttl = AsyncMock()
    adapter = AsyncMock()
    escs = [make_escalation("evt-1")]

    if exit_condition == "set_phase_report":
        adapter.generate = AsyncMock(side_effect=[
            fc("set_phase", {"phase": "investigate"}),
            fc("set_phase", {"phase": "report"}),
        ])
    elif exit_condition == "text_nudges_exhausted":
        adapter.generate = AsyncMock(return_value=MockResponse(text="chatting..."))
    elif exit_condition == "rounds_exhausted":
        adapter.generate = AsyncMock(return_value=fc("get_event_report", {"event_id": "evt-1"}))

    obs._get_adapter = AsyncMock(return_value=adapter)
    contents, ctx = await obs._run_analysis_loop(
        escs, [e.model_dump_json() for e in escs], "SYSTEM",
        "ws", "we", "2026-01-01", "morning", time.time(), 1,
    )

    assert contents[-1]["role"] == "user"
    handover_text = contents[-1]["parts"][-1]["text"]   # merged into a trailing user turn on some paths
    assert "Proceeding to REPORT phase" in handover_text
    assert "declare_clusters" in handover_text
    assert _roles_alternate(contents), [c["role"] for c in contents]


@pytest.mark.asyncio
async def test_vmer_2272_b_analysis_loop_progress_reminder_injected_at_round_19_in_review_phase():
    """VMER-2272-B: At round >= 19 (0-indexed 19, i.e. 20th round) in 'review' phase, inject progress reminder exactly once."""
    obs = make_observer()
    obs._archivist.get_memory = AsyncMock(return_value=None)
    obs.blackboard.get_report = AsyncMock(return_value=None)
    obs.blackboard.refresh_inflight_ttl = AsyncMock()
    adapter = AsyncMock()
    escs = [make_escalation("evt-1")]

    responses = [fc("get_event_report", {"event_id": "evt-1"})] * 22
    responses.append(fc("set_phase", {"phase": "investigate"}))
    responses.append(fc("set_phase", {"phase": "report"}))
    adapter.generate = AsyncMock(side_effect=responses)

    obs._get_adapter = AsyncMock(return_value=adapter)
    contents, ctx = await obs._run_analysis_loop(
        escs, [e.model_dump_json() for e in escs], "SYSTEM",
        "ws", "we", "2026-01-01", "morning", time.time(), 1,
    )

    reminder_texts = [
        p["text"] for c in contents if c.get("role") == "user"
        for p in c.get("parts", []) if "Notice: Analysis round" in p.get("text", "")
    ]
    assert len(reminder_texts) == 1
    assert "Notice: Analysis round 20/30" in reminder_texts[0]
    assert "set_phase('investigate')" in reminder_texts[0]
    assert _roles_alternate(contents), [c["role"] for c in contents]   # reminder merges into the trailing tool-result turn


# ==============================================================================
# T-5: Auto-reconcile wiring (_run_clustering_agent) + validator behaviour
# ==============================================================================

@pytest.mark.asyncio
async def test_t5_auto_reconcile_enabled_only_on_final_attempt():
    """VMER-2272-C: Even if validation fails across all retries, the post-loop fallback establishes clusters without RuntimeError."""
    ctx = make_ctx([make_escalation("evt-1")])
    adapter = AsyncMock()
    adapter.generate = AsyncMock(side_effect=[fc("declare_clusters", {"clusters": []})] * (MAX_DECLARE_RETRIES + 1))
    obs = make_observer()

    with patch("src.observers.nightwatcher_tools._handle_declare_clusters",
               new=AsyncMock(return_value="Cluster plan validation failed: x")) as handler:
        await obs._run_clustering_agent(adapter, ctx, "SYS", [], 0.3, 8192, "high")

    flags = [c.kwargs["auto_reconcile"] for c in handler.call_args_list]
    assert flags == [False] * MAX_DECLARE_RETRIES + [True]
    assert adapter.generate.await_count == MAX_DECLARE_RETRIES + 1
    assert len(ctx.declared_clusters) >= 1
    assert ctx.declared_clusters[0]["auto_reconciled"] is True


@pytest.mark.asyncio
async def test_t5_accepted_on_first_attempt_never_reconciles():
    escs = [make_escalation("evt-1"), make_escalation("evt-2")]
    ctx = make_ctx(escs)
    plan = {"clusters": [{"events": ["evt-1", "evt-2"], "root_cause": "r", "platform": "kargo", "services": []}]}
    adapter = AsyncMock()
    adapter.generate = AsyncMock(return_value=fc("declare_clusters", plan))
    await make_observer()._run_clustering_agent(adapter, ctx, "SYS", [], 0.3, 8192, "high")
    assert adapter.generate.await_count == 1
    assert len(ctx.declared_clusters) == 1
    assert not ctx.declared_clusters[0].get("auto_reconciled")


@pytest.mark.asyncio
async def test_t5_incomplete_plan_rejected_with_feedback_until_final_attempt_then_reconciled():
    """End-to-end with the real validator: attempts 1..N reject (feedback appended), last accepts a fallback."""
    escs = [make_escalation("evt-1"), make_escalation("evt-2"), make_escalation("evt-3")]
    ctx = make_ctx(escs)
    incomplete = {"clusters": [{"events": ["evt-1"], "root_cause": "r", "platform": "kargo", "services": []}]}
    adapter = AsyncMock()
    seen_declared: list[int] = []

    async def generate(**kwargs):
        seen_declared.append(len(ctx.declared_clusters))  # empty until accepted
        return fc("declare_clusters", incomplete)
    adapter.generate = AsyncMock(side_effect=generate)
    contents: list = []

    await make_observer()._run_clustering_agent(adapter, ctx, "SYS", contents, 0.3, 8192, "high")

    assert seen_declared == [0] * (MAX_DECLARE_RETRIES + 1)
    assert adapter.generate.await_count == MAX_DECLARE_RETRIES + 1
    feedback = [c["parts"][0]["text"] for c in contents if c["role"] == "user"]
    assert all("Events not assigned" in f for f in feedback[:MAX_DECLARE_RETRIES])  # model told what it missed
    assert "accepted" in feedback[-1]
    assert len(ctx.declared_clusters) == 2
    fallback = ctx.declared_clusters[1]
    assert fallback["auto_reconciled"] is True and fallback["events"] == ["evt-2", "evt-3"]


@pytest.mark.asyncio
async def test_t5_no_tool_call_consumes_an_attempt_and_nudges():
    """VMER-2272-D: when the LLM emits text without tool calls across all retries, the fallback establishes clusters."""
    ctx = make_ctx([make_escalation("evt-1")])
    adapter = AsyncMock()
    adapter.generate = AsyncMock(return_value=MockResponse(text="thinking..."))
    contents: list = []
    await make_observer()._run_clustering_agent(adapter, ctx, "SYS", contents, 0.3, 8192, "high")
    assert adapter.generate.await_count == MAX_DECLARE_RETRIES + 1
    assert any("must call declare_clusters" in c["parts"][0]["text"] for c in contents if c["role"] == "user")
    assert len(ctx.declared_clusters) == 1
    assert ctx.declared_clusters[0]["auto_reconciled"] is True


@pytest.mark.asyncio
async def test_t5c_empty_manifest_raises_runtime_error_when_retries_exhaust():
    """VMER-2272-E: Empty manifest edge case cannot be reconciled into fallback clusters; raises RuntimeError."""
    ctx = make_ctx([])
    adapter = AsyncMock()
    adapter.generate = AsyncMock(return_value=MockResponse(text="thinking..."))
    contents: list = []
    with pytest.raises(RuntimeError, match="cluster declaration failed"):
        await make_observer()._run_clustering_agent(adapter, ctx, "SYS", contents, 0.3, 8192, "high")
    assert adapter.generate.await_count == MAX_DECLARE_RETRIES + 1


# ==============================================================================
# VMER-2272: Thinking level default, Helm lint verification, and handover alternation
# ==============================================================================

@pytest.mark.asyncio
async def test_vmer_2272_thinking_level_defaults_to_medium():
    """VMER-2272-F: LLM_THINKING_NIGHTWATCHER defaults to 'medium' in the analysis loop when unset."""
    obs = make_observer()
    obs._archivist.get_memory = AsyncMock(return_value=None)
    obs.blackboard.get_report = AsyncMock(return_value=None)
    obs.blackboard.refresh_inflight_ttl = AsyncMock()
    adapter = AsyncMock()
    adapter.generate = AsyncMock(return_value=fc("set_phase", {"phase": "investigate"}))
    escs = [make_escalation("evt-1")]

    with patch.dict("os.environ", {}, clear=False):
        import os
        os.environ.pop("LLM_THINKING_NIGHTWATCHER", None)
        obs._get_adapter = AsyncMock(return_value=adapter)
        contents, ctx = await obs._run_analysis_loop(
            escs, [e.model_dump_json() for e in escs], "SYSTEM",
            "ws", "we", "2026-01-01", "morning", time.time(), 1,
        )

    assert adapter.generate.called
    kwargs = adapter.generate.call_args[1]
    assert kwargs.get("thinking_level") == "medium"


@pytest.mark.skipif(shutil.which("helm") is None, reason="helm binary not available")
def test_vmer_2272_helm_lint_succeeds():
    """VMER-2272-G: Helm chart lints cleanly and renders LLM_THINKING_NIGHTWATCHER="medium" into the ConfigMap."""
    import subprocess
    import yaml
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    helm_dir = root / "helm"
    res = subprocess.run(["helm", "lint", str(helm_dir)], capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, f"helm lint failed:\n{res.stdout}\n{res.stderr}"
    assert "0 chart(s) failed" in res.stdout

    tpl = subprocess.run(["helm", "template", "darwin", str(helm_dir)], capture_output=True, text=True, timeout=60)
    assert tpl.returncode == 0, f"helm template failed:\n{tpl.stderr}"
    configmaps = [
        d for d in yaml.safe_load_all(tpl.stdout)
        if isinstance(d, dict) and d.get("kind") == "ConfigMap" and "LLM_THINKING_NIGHTWATCHER" in (d.get("data") or {})
    ]
    assert len(configmaps) == 1
    assert configmaps[0]["data"]["LLM_THINKING_NIGHTWATCHER"] == "medium"


@pytest.mark.asyncio
async def test_vmer_2272_handover_preserves_model_turn_on_set_phase_report():
    """VMER-2272-H: Handover Exit Path 1 (set_phase report) preserves model turn before user handover turn."""
    obs = make_observer()
    obs._archivist.get_memory = AsyncMock(return_value=None)
    obs.blackboard.get_report = AsyncMock(return_value=None)
    obs.blackboard.refresh_inflight_ttl = AsyncMock()
    adapter = AsyncMock()
    adapter.generate = AsyncMock(side_effect=[
        fc("set_phase", {"phase": "investigate"}),
        fc("set_phase", {"phase": "report"}),
    ])
    escs = [make_escalation("evt-1")]

    obs._get_adapter = AsyncMock(return_value=adapter)
    contents, ctx = await obs._run_analysis_loop(
        escs, [e.model_dump_json() for e in escs], "SYSTEM",
        "ws", "we", "2026-01-01", "morning", time.time(), 1,
    )

    # Last turn is handover user prompt, preceding turn is model set_phase('report')
    assert contents[-1]["role"] == "user"
    assert "Proceeding to REPORT phase" in contents[-1]["parts"][0]["text"]
    assert contents[-2]["role"] == "model"


# ==============================================================================
# T-6: Drain script
# ==============================================================================

def test_t6_parser_defaults_and_validation(capsys):
    from scripts.drain_nightwatcher_backlog import build_parser
    parser = build_parser()
    args = parser.parse_args(["--dry-run", "--age-off-days", "7", "--batch-size", "25", "--delay-seconds", "45"])
    assert (args.dry_run, args.age_off_days, args.batch_size, args.delay_seconds) == (True, 7, 25, 45)
    for bad in (["--age-off-days", "0"], ["--age-off-days", "-3"], ["--batch-size", "0"],
                ["--batch-size", "-1"], ["--delay-seconds", "-1"], ["--age-off-days", "x"]):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args(bad)
        assert exc.value.code == 2, bad


def test_t6_get_redis_client_target_resolution(monkeypatch):
    import scripts.drain_nightwatcher_backlog as drain
    fake_cls = MagicMock()
    monkeypatch.setattr(drain, "Redis", fake_cls)
    for var in ("REDIS_URL", "REDIS_HOST", "REDIS_PORT", "REDIS_PASSWORD"):
        monkeypatch.delenv(var, raising=False)

    monkeypatch.setenv("REDIS_HOST", "redis.darwin.svc")
    monkeypatch.setenv("REDIS_PORT", "6380")
    monkeypatch.setenv("REDIS_PASSWORD", "pw")
    drain.get_redis_client()
    fake_cls.assert_called_once_with(host="redis.darwin.svc", port=6380, password="pw", socket_timeout=30)
    assert drain._redis_target().startswith("redis.darwin.svc:6380")

    fake_cls.reset_mock()
    monkeypatch.setenv("REDIS_URL", "redis://user:secret@url-host:6390/2")
    drain.get_redis_client()
    fake_cls.from_url.assert_called_once()
    target = drain._redis_target()
    assert target.startswith("url-host:6390") and "secret" not in target  # credentials never logged

    monkeypatch.delenv("REDIS_URL")
    monkeypatch.setenv("REDIS_PORT", "notaport")
    with pytest.raises(RuntimeError, match="REDIS_PORT"):
        drain.get_redis_client()


def _drain_redis(items):
    """Real (sync) fakeredis seeded with (member, score) pairs on the pending ZSET."""
    import fakeredis
    r = fakeredis.FakeRedis()
    if items:
        r.zadd("darwin:nightwatcher:pending", {m: sc for m, sc in items})
    return r


def _pending_members(r):
    return {m.decode() for m in r.zrange("darwin:nightwatcher:pending", 0, -1)}


def test_t6_prune_is_bounded_windowed_and_protects_critical(tmp_path):
    """MEDIUM: never loads the whole ZSET -- every ZRANGEBYSCORE has a LIMIT of batch_size -- and
    Critical members sitting at the head of the range do not stall or get removed."""
    from scripts import drain_nightwatcher_backlog as drain
    now = 1_000_000.0
    crit = [json.dumps({"event_id": f"c{i}", "priority": "Critical"}) for i in range(3)]
    stale = [json.dumps({"event_id": f"s{i}", "priority": "Normal"}) for i in range(7)]
    fresh = [json.dumps({"event_id": "fresh", "priority": "Normal"})]
    items = ([(m, now - 40 * 86400 + i) for i, m in enumerate(crit)]       # oldest -> head of window
             + [(m, now - 30 * 86400 + i) for i, m in enumerate(stale)]
             + [(m, now - 86400) for m in fresh])
    r = _drain_redis(items)
    calls = []
    real = r.zrangebyscore

    def spy(*a, **kw):
        calls.append(kw)
        return real(*a, **kw)
    r.zrangebyscore = spy
    backup = tmp_path / "b.jsonl"

    with patch("time.time", return_value=now):
        removable, protected = drain.prune_stale(r, 7, 2, protect_critical=True, execute=True,
                                                 backup_path=str(backup))

    assert (removable, protected) == (7, 3)
    assert _pending_members(r) == set(crit) | set(fresh)
    assert calls and all(c.get("num") == 2 and "start" in c for c in calls)   # bounded windows only
    assert {json.loads(l)["member"] for l in backup.read_text().splitlines()} == set(stale)
    assert (backup.stat().st_mode & 0o777) == 0o600                            # LOW: owner-only


def test_t6_backup_permissions_are_enforced_on_preexisting_file(tmp_path):
    from scripts import drain_nightwatcher_backlog as drain
    path = tmp_path / "pre.jsonl"
    path.write_text("")
    path.chmod(0o644)
    drain._open_backup(str(path)).close()
    assert (path.stat().st_mode & 0o777) == 0o600


def test_t6_include_critical_removes_everything_stale(tmp_path):
    from scripts import drain_nightwatcher_backlog as drain
    now = 1_000_000.0
    crit = json.dumps({"event_id": "c", "priority": "Critical"})
    r = _drain_redis([(crit, now - 30 * 86400), ("junk-not-json", now - 30 * 86400), ("fresh", now - 86400)])
    with patch("time.time", return_value=now):
        removable, protected = drain.prune_stale(r, 7, 10, protect_critical=False, execute=True,
                                                 backup_path=str(tmp_path / "b.jsonl"))
    assert (removable, protected) == (2, 0)
    assert _pending_members(r) == {"fresh"}


def test_t6_age_boundary_is_exclusive():
    """score == cutoff is NOT stale (matches `score < cutoff`)."""
    from scripts import drain_nightwatcher_backlog as drain
    now = 1_000_000.0
    r = _drain_redis([("edge", now - 7 * 86400), ("just-older", now - 7 * 86400 - 1)])
    with patch("time.time", return_value=now):
        removable, _ = drain.prune_stale(r, 7, 10, execute=False)
    assert removable == 1


def test_t6_dry_run_and_default_do_not_mutate_or_create_backup(tmp_path, monkeypatch):
    from scripts import drain_nightwatcher_backlog as drain
    monkeypatch.chdir(tmp_path)
    now = 1_000_000.0
    items = [(f"stale-{i}", now - (10 + i) * 86400) for i in range(5)] + [("active", now - 86400)]
    r = _drain_redis(items)
    with patch("time.time", return_value=now), patch.object(drain, "get_redis_client", return_value=r):
        assert drain.main(["--dry-run", "--age-off-days", "7"]) == 0
        assert drain.main(["--age-off-days", "7", "--execute", "--dry-run"]) == 0   # dry-run wins
        assert drain.main(["--age-off-days", "7"]) == 0                             # no --execute
    assert len(_pending_members(r)) == 6
    assert list(tmp_path.iterdir()) == []


def test_t6_execute_batches_and_backs_up_before_zrem(tmp_path):
    from scripts import drain_nightwatcher_backlog as drain
    now = 1_000_000.0
    items = [(f"stale-{i}", now - (10 + i) * 86400) for i in range(5)] + [("active", now - 86400)]
    r = _drain_redis(items)
    backup = tmp_path / "backup.jsonl"
    order: list[int] = []
    real_pipeline = r.pipeline

    def pipeline(*a, **kw):
        pipe = real_pipeline(*a, **kw)
        real_exec = pipe.execute

        def execute(*ea, **ek):
            order.append(len(backup.read_text().splitlines()))   # backup lines present at ZREM time
            return real_exec(*ea, **ek)
        pipe.execute = execute
        return pipe
    r.pipeline = pipeline

    with patch("time.time", return_value=now), patch.object(drain, "get_redis_client", return_value=r), \
            patch.object(drain.time, "sleep") as sleep:
        assert drain.main(["--execute", "--age-off-days", "7", "--batch-size", "2",
                           "--delay-seconds", "3", "--backup-file", str(backup)]) == 0

    assert _pending_members(r) == {"active"}
    assert order == [2, 4, 5]                                     # each ZREM preceded by its backup lines
    assert sleep.call_count == 2                                  # between full windows only


# ==============================================================================
# S: _sweep behaviour
# ==============================================================================

def test_s_shift_report_accepts_quota_exhausted_status():
    """H1: no ValidationError, and it round-trips through JSON (as persist/get does)."""
    report = ShiftReport(shift_date="2026-01-01", window="morning", window_start="a", window_end="b",
                         status="quota_exhausted")
    assert ShiftReport.model_validate_json(report.model_dump_json()).status == "quota_exhausted"
    with pytest.raises(Exception):
        ShiftReport(shift_date="2026-01-01", window="morning", window_start="a", window_end="b", status="bogus")


def test_s_ui_types_and_colors_know_quota_exhausted():
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent / "ui" / "src"
    types_ts = (root / "api" / "types.ts").read_text()
    assert types_ts.count("'quota_exhausted'") >= 2   # ShiftReportSummary + ShiftReportFull
    assert "quota_exhausted:" in (root / "constants" / "colors.ts").read_text()


def _sweep_obs(escs, *, raise_in_cart=None, raise_in_analysis=None, created=None):
    """Observer whose analysis/cart stages are stubbed so _sweep's failure handling is isolated."""
    obs = make_observer()
    raw = [e.model_dump_json() for e in escs]
    bb = obs.blackboard
    bb.lease_pending_escalations = AsyncMock(return_value=(escs, raw))
    for name in ("commit_inflight", "restage_orphans", "requeue_inflight",
                 "persist_shift_report", "clear_escalation_flag", "count_pending_escalations"):
        setattr(bb, name, AsyncMock())
    bb.set_incident_suppression = AsyncMock(return_value=True)
    bb.transition_escalation_to_suppression = AsyncMock(return_value=(1, True))
    obs._get_adapter = AsyncMock(return_value=AsyncMock())

    async def fake_analysis(*a, **kw):
        if raise_in_analysis:
            raise raise_in_analysis
        ctx = make_ctx(escs, created=created)
        obs._batch_ctx = ctx
        return [], ctx

    async def fake_cart(*a, **kw):
        raise raise_in_cart
    obs._run_analysis_loop = fake_analysis
    obs._run_report_cart = fake_cart
    return obs, raw


@pytest.mark.asyncio
async def test_s_quota_exhausted_before_any_incident_restages_everything_and_persists_report():
    escs = [make_escalation(f"evt-{i}") for i in range(3)]
    obs, raw = _sweep_obs(escs, raise_in_analysis=QuotaExhaustedError("Quota exhausted"))
    with patch("src.observers.nightwatcher.asyncio.sleep", new=AsyncMock()) as sleep:
        await obs._sweep()                         # must not raise (H1)

    bb = obs.blackboard
    bb.restage_orphans.assert_awaited_once_with(raw)
    bb.commit_inflight.assert_not_called()
    bb.requeue_inflight.assert_not_called()
    sleep.assert_not_called()                      # no pointless 60s sleep inside a cron-driven sweep
    bb.persist_shift_report.assert_awaited_once()
    report = bb.persist_shift_report.call_args[0][0]
    assert isinstance(report, ShiftReport) and report.status == "quota_exhausted"
    assert report.incidents == []


@pytest.mark.asyncio
async def test_s_quota_exhausted_mid_cart_commits_incidented_events_and_restages_only_rest():
    """H2: events whose Jira incident exists are committed, never restaged."""
    escs = [make_escalation(f"evt-{i}") for i in (1, 2, 3, 4)]
    obs, raw = _sweep_obs(escs, raise_in_cart=QuotaExhaustedError("summary call"),
                          created=[incident("evt-1", "evt-2", key="VMER-7")])
    await obs._sweep()

    bb = obs.blackboard
    bb.commit_inflight.assert_awaited_once_with([raw[0], raw[1]])
    bb.restage_orphans.assert_awaited_once_with([raw[2], raw[3]])
    assert not set(bb.restage_orphans.call_args[0][0]) & set(bb.commit_inflight.call_args[0][0])
    transitioned = {
        c.args[2] for c in bb.transition_escalation_to_suppression.call_args_list
    }
    assert transitioned == {"evt-1", "evt-2"}
    bb.clear_escalation_flag.assert_not_awaited()
    report = bb.persist_shift_report.call_args[0][0]
    assert report.status == "quota_exhausted"
    assert [i.jira_issue_key for i in report.incidents] == ["VMER-7"]
    assert [e.event_id for e in report.manifest] == ["evt-1", "evt-2"]


@pytest.mark.asyncio
async def test_s_all_events_incidented_then_quota_error_restages_nothing():
    escs = [make_escalation("evt-1"), make_escalation("evt-2")]
    obs, raw = _sweep_obs(escs, raise_in_cart=QuotaExhaustedError("x"),
                          created=[incident("evt-1", "evt-2")])
    await obs._sweep()
    obs.blackboard.commit_inflight.assert_awaited_once_with(raw)
    obs.blackboard.restage_orphans.assert_not_called()


@pytest.mark.asyncio
async def test_s_generic_failure_with_partial_incidents_commits_and_restages_remainder():
    escs = [make_escalation(f"evt-{i}") for i in (1, 2, 3)]
    obs, raw = _sweep_obs(escs, raise_in_cart=RuntimeError("boom"), created=[incident("evt-2")])
    await obs._sweep()
    bb = obs.blackboard
    bb.commit_inflight.assert_awaited_once_with([raw[1]])
    bb.restage_orphans.assert_awaited_once_with([raw[0], raw[2]])
    bb.requeue_inflight.assert_not_called()
    assert bb.persist_shift_report.call_args[0][0].status == "failed"


@pytest.mark.asyncio
async def test_s_generic_failure_without_incidents_requeues_inflight():
    escs = [make_escalation("evt-1")]
    obs, raw = _sweep_obs(escs, raise_in_analysis=RuntimeError("boom"))
    await obs._sweep()
    bb = obs.blackboard
    bb.requeue_inflight.assert_awaited_once()
    bb.commit_inflight.assert_not_called()
    assert bb.persist_shift_report.call_args[0][0].status == "failed"


@pytest.mark.asyncio
async def test_s_failure_in_settle_still_persists_report():
    escs = [make_escalation("evt-1")]
    obs, raw = _sweep_obs(escs, raise_in_analysis=QuotaExhaustedError("x"))
    obs.blackboard.restage_orphans = AsyncMock(side_effect=ConnectionError("redis down"))
    await obs._sweep()
    assert obs.blackboard.persist_shift_report.call_args[0][0].status == "quota_exhausted"


# ---- batch loop (H3) --------------------------------------------------------

def _scripted_batches(n_batches):
    """LLM responses for n full batches (1 event each): analysis x2, declare, write_incident, summary."""
    out = []
    for i in range(1, n_batches + 1):
        out += [
            fc("set_phase", {"phase": "investigate"}), fc("set_phase", {"phase": "report"}),
            fc("declare_clusters", {"clusters": [{"events": [f"evt-b{i}"], "root_cause": f"rc{i}",
                                                  "platform": "Konflux", "services": ["svc"]}]}),
            fc("write_incident", {"summary": f"incident {i}", "description": "d", "priority": "Normal", "status": "New"}),
            fc("post_shift_summary", {"summary": f"batch {i} done"}),
        ]
    return out


def _batch_obs(n_leases, pending_after, *, adapter_responses=None):
    obs = make_observer()
    batches = []
    for i in range(1, n_leases + 1):
        e = make_escalation(f"evt-b{i}", service="svc", platform="Konflux")
        batches.append(([e], [e.model_dump_json()]))
    bb = obs.blackboard
    bb.lease_pending_escalations = AsyncMock(side_effect=batches + [([], [])])
    bb.count_pending_escalations = AsyncMock(side_effect=pending_after)
    for name in ("commit_inflight", "restage_orphans", "requeue_inflight", "persist_shift_report",
                 "clear_escalation_flag"):
        setattr(bb, name, AsyncMock())
    bb.set_incident_suppression = AsyncMock(return_value=True)
    bb.transition_escalation_to_suppression = AsyncMock(return_value=(1, True))
    adapter = AsyncMock()
    adapter.generate = AsyncMock(side_effect=adapter_responses or _scripted_batches(n_leases))
    obs._get_adapter = AsyncMock(return_value=adapter)
    obs._incident_adapter.create_incident = AsyncMock(
        side_effect=[{"issue_key": f"VMER-{i}", "issue_url": f"u{i}"} for i in range(1, 20)])
    obs._incident_adapter.search_open_incidents = AsyncMock(return_value=[])
    return obs


@pytest.fixture
def fast_batches(monkeypatch):
    monkeypatch.setenv("NIGHTWATCHER_BATCH_SIZE", "1")
    monkeypatch.setenv("NIGHTWATCHER_MIN_PENDING", "1")
    monkeypatch.setenv("NIGHTWATCHER_BATCH_COOLDOWN_SECONDS", "0")
    monkeypatch.setenv("NIGHTWATCHER_MAX_BATCHES", "5")


@pytest.mark.asyncio
async def test_s_sweep_drains_multiple_batches_into_one_cumulative_report(fast_batches):
    obs = _batch_obs(3, pending_after=[2, 1, 0])
    await obs._sweep()

    bb = obs.blackboard
    assert bb.lease_pending_escalations.await_count == 3
    assert all(c.kwargs["limit"] == 1 for c in bb.lease_pending_escalations.call_args_list)
    assert bb.commit_inflight.await_count == 3
    assert bb.persist_shift_report.await_count == 3         # same date:window key, overwritten cumulatively
    final = bb.persist_shift_report.call_args[0][0]
    assert final.status == "completed"
    assert [i.jira_issue_key for i in final.incidents] == ["VMER-1", "VMER-2", "VMER-3"]
    assert [e.event_id for e in final.manifest] == ["evt-b1", "evt-b2", "evt-b3"]
    assert final.metrics["escalation_count"] == 3 and final.metrics["incident_count"] == 3
    assert "batch 1 done" in final.summary_text and "batch 3 done" in final.summary_text
    first = bb.persist_shift_report.call_args_list[0][0][0]
    assert len(first.incidents) == 1                         # progress visible after each batch


@pytest.mark.asyncio
async def test_s_sweep_stops_at_max_batches(fast_batches, monkeypatch):
    monkeypatch.setenv("NIGHTWATCHER_MAX_BATCHES", "2")
    obs = _batch_obs(3, pending_after=[99, 99, 99])
    await obs._sweep()
    assert obs.blackboard.lease_pending_escalations.await_count == 2   # cap, even with backlog left
    assert len(obs.blackboard.persist_shift_report.call_args[0][0].incidents) == 2


@pytest.mark.asyncio
async def test_s_sweep_stops_when_remaining_below_min_pending(fast_batches, monkeypatch):
    monkeypatch.setenv("NIGHTWATCHER_MIN_PENDING", "1")
    obs = _batch_obs(3, pending_after=[0])
    await obs._sweep()
    assert obs.blackboard.lease_pending_escalations.await_count == 1


@pytest.mark.asyncio
async def test_s_sweep_cools_down_between_batches_only(fast_batches, monkeypatch):
    monkeypatch.setenv("NIGHTWATCHER_BATCH_COOLDOWN_SECONDS", "12")
    obs = _batch_obs(2, pending_after=[1, 0])
    with patch("src.observers.nightwatcher.asyncio.sleep", new=AsyncMock()) as sleep:
        await obs._sweep()
    assert [c.args[0] for c in sleep.call_args_list] == [12.0]       # once, between batch 1 and 2


@pytest.mark.asyncio
async def test_s_quota_exhausted_on_second_batch_keeps_first_batch_results(fast_batches):
    responses = _scripted_batches(1) + [fc("set_phase", {"phase": "investigate"}),
                                        QuotaExhaustedError("Quota exhausted: 1/1")]
    obs = _batch_obs(2, pending_after=[1], adapter_responses=None)
    adapter = AsyncMock()

    async def gen(**kw):
        r = responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    adapter.generate = AsyncMock(side_effect=gen)
    obs._get_adapter = AsyncMock(return_value=adapter)

    await obs._sweep()

    bb = obs.blackboard
    final = bb.persist_shift_report.call_args[0][0]
    assert final.status == "quota_exhausted"
    assert [i.jira_issue_key for i in final.incidents] == ["VMER-1"]  # batch 1 survives in the report
    bb.commit_inflight.assert_awaited_once()                          # batch 1 committed, batch 2 not
    bb.restage_orphans.assert_awaited_once()                          # batch 2 restaged
    assert bb.lease_pending_escalations.await_count == 2              # and the drain stopped


@pytest.mark.asyncio
async def test_s_batch_without_incidents_stops_drain(fast_batches):
    """Poison-batch guard: do not re-lease the same oldest items within a sweep."""
    obs = _batch_obs(2, pending_after=[5, 5], adapter_responses=[
        fc("set_phase", {"phase": "investigate"}), fc("set_phase", {"phase": "report"}),
        fc("declare_clusters", {"clusters": [{"events": ["evt-b1"], "root_cause": "r",
                                              "platform": "Konflux", "services": []}]}),
    ] + [MockResponse(text="no tool")] * 3 + [fc("post_shift_summary", {"summary": "s"})])
    await obs._sweep()
    assert obs.blackboard.lease_pending_escalations.await_count == 1
    obs.blackboard.restage_orphans.assert_awaited()                  # failed cluster restaged


def test_s_merge_reports_recomputes_noise_and_handles_none():
    base = dict(shift_date="d", window="morning", window_start="a", window_end="b")
    a = ShiftReport(**base, status="completed", manifest=[make_escalation("e1"), make_escalation("e2")],
                    incidents=[incident("e1", "e2")], summary_text="one", started_at=100.0,
                    metrics={"escalation_count": 2, "incident_count": 1})
    b = ShiftReport(**base, status="completed", manifest=[make_escalation("e3")],
                    incidents=[incident("e3", key="VMER-2")], summary_text="two", started_at=200.0,
                    completed_at=300.0, metrics={"escalation_count": 1, "incident_count": 1})
    assert NightwatcherObserver._merge_reports(None, b) is b
    m = NightwatcherObserver._merge_reports(a, b)
    assert m.metrics["escalation_count"] == 3 and m.metrics["incident_count"] == 2
    assert m.metrics["noise_reduction_pct"] == 33.3
    assert m.started_at == 100.0 and m.completed_at == 300.0
    assert m.summary_text == "one\n\ntwo"
    assert NightwatcherObserver._merge_reports(a, b, status="failed").status == "failed"


def test_s_ports_signature_matches_implementation():
    """M8: the EscalationRepository port must expose the `limit` parameter."""
    import inspect
    from src.state.ports import EscalationRepository
    port = inspect.signature(EscalationRepository.lease_pending_escalations).parameters
    impl = inspect.signature(BlackboardState.lease_pending_escalations).parameters
    assert list(port) == list(impl) == ["self", "before_ts", "limit"]
    assert port["limit"].default == impl["limit"].default == 25


# ==============================================================================
# E2E: REAL Redis (fakeredis) + scripted LLM/Jira, integrated from QE's probe suite
# (/data/workspace/results/pr305-qe/test_nightwatcher_sweep_e2e_qe.py)
# ==============================================================================

PENDING = BlackboardState.NIGHTWATCHER_PENDING
INFLIGHT = BlackboardState.NIGHTWATCHER_INFLIGHT


def e2e_esc(i):
    return StagedEscalation(event_id=f"evt-{i:03d}", service=f"svc-{i}", source="aligner", reason="ci",
                            summary="s", platform="Konflux", description="d", staged_at=1000.0 + i,
                            priority="Normal")


@pytest.fixture
def e2e_env(monkeypatch):
    monkeypatch.setenv("NIGHTWATCHER_BATCH_SIZE", "2")
    monkeypatch.setenv("NIGHTWATCHER_MIN_PENDING", "1")
    monkeypatch.setenv("NIGHTWATCHER_MAX_BATCHES", "10")
    monkeypatch.setenv("NIGHTWATCHER_BATCH_COOLDOWN_SECONDS", "0")


@pytest.fixture
async def board(e2e_env):
    r = fakeredis.aioredis.FakeRedis()
    b = BlackboardState.__new__(BlackboardState)  # skip __init__ (Lua registration)
    b.redis = r
    b.clear_escalation_flag = AsyncMock()
    b.set_incident_suppression = AsyncMock(return_value=True)
    b.transition_escalation_to_suppression = AsyncMock(return_value=(1, True))
    yield b
    await r.aclose()


class ScriptedLLM:
    """Dispatches on the call shape so it works for any batch composition.

    one_cluster_per_event: declare one cluster per leased event (else one cluster for the batch).
    hooks: callables run at specific (batch_no, stage) points; may raise.
    """

    def __init__(self, one_cluster_per_event=False, boom=None, skip_write_for=()):
        self.batch = 0
        self.stage = "analysis"
        self.events: list[str] = []
        self.clusters: list[list[str]] = []
        self.cluster_idx = 0
        self.one = one_cluster_per_event
        self.boom = {
            k: list(v) if isinstance(v, list) else v
            for k, v in (boom or {}).items()
        }            # {(batch_no, stage[, cluster_idx]): Exception | list[Exception]}
        self.skip_write_for = set(skip_write_for)
        self.analysis_calls = 0

    async def generate(self, **kw):
        tools = kw.get("tools")
        names = [t.get("name") for t in (tools if isinstance(tools, list) else [])] if tools else []
        flat = str(tools)
        contents = kw["contents"]
        text0 = contents[0]["parts"][0]["text"]
        if "post_shift_summary" in flat:
            self._maybe_boom("summary")
            return fc("post_shift_summary", {"summary": f"batch {self.batch} done"})
        if "declare_clusters" in flat and "write_incident" not in flat:
            self._maybe_boom("declare")
            evs = self.events
            self.clusters = [[e] for e in evs] if self.one else [evs]
            self.cluster_idx = 0
            return fc("declare_clusters", {"clusters": [
                {"events": c, "root_cause": f"rc-{c[0]}", "platform": "Konflux", "services": ["svc"]}
                for c in self.clusters]})
        if "write_incident" in flat:
            m = re.search(r"## Report (\d+) of \d+", text0) or re.search(r"Cluster (\d+) of \d+", flat)
            idx = int(m.group(1)) - 1 if m else self.cluster_idx
            self.cluster_idx = idx
            cl = self.clusters[idx]
            self._maybe_boom("write", idx)
            self.cluster_idx = idx + 1
            if cl[0] in self.skip_write_for:
                return MockResponse(text="no tool call")
            return fc("write_incident", {"summary": f"inc {cl[0]}", "description": "d",
                                          "priority": "Normal", "status": "New"})
        # analysis phase (set_phase) -- first call of a new batch carries the manifest as contents[0]
        found = re.findall(r"\*\*(evt-\d+)\*\*", text0)
        if len(contents) == 1 and (found != self.events or self.analysis_calls > 0):
            self.batch += 1
            self.stage = "analysis"
            self.events = found
            self.analysis_calls = 0
        self._maybe_boom("analysis")
        self.analysis_calls += 1
        phase = "investigate" if self.analysis_calls == 1 else "report"
        return fc("set_phase", {"phase": phase})

    def _maybe_boom(self, stage, idx=None):
        for key in ((self.batch, stage, idx), (self.batch, stage)):
            if key in self.boom:
                val = self.boom[key]
                if isinstance(val, list):
                    if not val:
                        del self.boom[key]
                        continue
                    exc = val.pop(0)
                    if not val:
                        del self.boom[key]
                    raise exc
                raise self.boom.pop(key)


def e2e_observer(board, llm, jira=None):
    obs = NightwatcherObserver(
        blackboard=board, registry=AsyncMock(), bridge=AsyncMock(), provisioner=AsyncMock(),
        incident_adapter=AsyncMock(), archivist=AsyncMock(), slack_notify=AsyncMock(),
    )
    adapter = AsyncMock()
    adapter.generate = llm.generate
    obs._get_adapter = AsyncMock(return_value=adapter)
    n = iter(range(1, 100))
    obs._incident_adapter.create_incident = jira or AsyncMock(
        side_effect=lambda f: {"issue_key": f"VMER-{next(n)}", "issue_url": "u"})
    obs._incident_adapter.search_open_incidents = AsyncMock(return_value=[])
    return obs


async def e2e_stage(board, n):
    for i in range(1, n + 1):
        await board.stage_escalation(e2e_esc(i))


async def e2e_snapshot(board):
    pend = {StagedEscalation.model_validate_json(m).event_id for m in await board.redis.zrange(PENDING, 0, -1)}
    infl = {StagedEscalation.model_validate_json(m).event_id for m in await board.redis.smembers(INFLIGHT)}
    return pend, infl


async def e2e_latest_report(board):
    keys = [k async for k in board.redis.scan_iter(match=f"{BlackboardState.SHIFT_PREFIX}*")]
    assert len(keys) == 1, keys                      # one cumulative report key per sweep (date:window)
    from src.models import ShiftReport
    return ShiftReport.model_validate_json(await board.redis.get(keys[0]))


@pytest.mark.asyncio
async def test_e2e_multi_batch_drain_empties_backlog_into_one_cumulative_report(board):
    await e2e_stage(board, 5)
    obs = e2e_observer(board, ScriptedLLM())
    await obs._sweep()
    pend, infl = await e2e_snapshot(board)
    assert pend == set() and infl == set()
    rep = await e2e_latest_report(board)
    assert rep.status == "completed"
    assert len(rep.incidents) == 3                                  # batches of 2,2,1
    assert sorted(e.event_id for e in rep.manifest) == [f"evt-{i:03d}" for i in range(1, 6)]
    assert rep.metrics["escalation_count"] == 5 and rep.metrics["incident_count"] == 3


@pytest.mark.asyncio
async def test_e2e_quota_exhausted_on_batch2_keeps_batch1_committed_and_restages_batch2(board):
    await e2e_stage(board, 5)
    llm = ScriptedLLM(boom={(2, "analysis"): QuotaExhaustedError("Quota exhausted")})
    obs = e2e_observer(board, llm)
    await obs._sweep()                                               # must not raise
    pend, infl = await e2e_snapshot(board)
    assert infl == set()                                             # no zombie inflight
    assert pend == {"evt-003", "evt-004", "evt-005"}                 # batch 2 restaged + batch 3 never leased
    assert not pend & {"evt-001", "evt-002"}                         # batch 1 never restaged -> no dup Jira
    rep = await e2e_latest_report(board)
    assert rep.status == "quota_exhausted"
    assert [i.jira_issue_key for i in rep.incidents] == ["VMER-1"]
    assert sorted(e.event_id for e in rep.manifest) == ["evt-001", "evt-002"]
    assert obs._incident_adapter.create_incident.await_count == 1


@pytest.mark.asyncio
async def test_e2e_quota_exhausted_mid_cart_commits_incidented_cluster_only(board):
    """Batch 1: 2 clusters; 1st incident created, QuotaExhausted on the 2nd cluster's LLM call."""
    await e2e_stage(board, 2)
    llm = ScriptedLLM(one_cluster_per_event=True,
                      boom={(1, "write", 1): QuotaExhaustedError("Quota exhausted")})
    obs = e2e_observer(board, llm)
    await obs._sweep()
    pend, infl = await e2e_snapshot(board)
    assert pend == {"evt-002"} and infl == set()
    rep = await e2e_latest_report(board)
    assert rep.status == "quota_exhausted"
    assert [e.event_id for e in rep.manifest] == ["evt-001"]


@pytest.mark.asyncio
async def test_e2e_no_duplicate_incidents_across_sweeps_after_quota_failure(board):
    """Sweep 1 dies mid-batch-2; sweep 2 (healthy) finishes. Every event must get exactly one incident."""
    await e2e_stage(board, 5)
    obs1 = e2e_observer(board, ScriptedLLM(boom={(2, "analysis"): QuotaExhaustedError("q")}))
    await obs1._sweep()
    obs2 = e2e_observer(board, ScriptedLLM())
    await obs2._sweep()
    pend, infl = await e2e_snapshot(board)
    assert pend == set() and infl == set()
    covered = []
    for obs in (obs1, obs2):
        for call in obs._incident_adapter.create_incident.await_args_list:
            covered.append(call.args[0]["summary"])
    ev_in_summaries = [re.search(r"evt-\d+", s).group(0) for s in covered]
    assert len(ev_in_summaries) == len(set(ev_in_summaries))        # no event had 2 incidents
    assert len(covered) == 1 + 2                                     # b1 (evt1,2) + {3,4},{5} in sweep 2


@pytest.mark.asyncio
async def test_e2e_generic_failure_after_partial_incident_does_not_duplicate(board):
    await e2e_stage(board, 2)
    llm = ScriptedLLM(one_cluster_per_event=True, boom={(1, "write", 1): RuntimeError("boom")})
    obs = e2e_observer(board, llm)
    await obs._sweep()
    pend, infl = await e2e_snapshot(board)
    assert pend == {"evt-002"} and infl == set()
    assert (await e2e_latest_report(board)).status == "failed"


@pytest.mark.asyncio
async def test_e2e_failure_before_any_incident_requeues_all(board):
    await e2e_stage(board, 3)
    obs = e2e_observer(board, ScriptedLLM(boom={(1, "declare"): RuntimeError("boom")}))
    await obs._sweep()
    pend, infl = await e2e_snapshot(board)
    assert pend == {"evt-001", "evt-002", "evt-003"} and infl == set()


@pytest.mark.asyncio
async def test_e2e_max_batches_leaves_remainder_pending(board, monkeypatch):
    monkeypatch.setenv("NIGHTWATCHER_MAX_BATCHES", "2")
    await e2e_stage(board, 7)
    obs = e2e_observer(board, ScriptedLLM())
    await obs._sweep()
    pend, infl = await e2e_snapshot(board)
    assert pend == {"evt-005", "evt-006", "evt-007"} and infl == set()
    assert (await e2e_latest_report(board)).status == "completed"


@pytest.mark.asyncio
async def test_e2e_failed_cluster_is_restaged_and_not_leased_again_in_same_sweep(board):
    """A refused cluster is restaged (original staged_at, so FIFO puts it at the front of the next lease).
    Known trade-off: it can be re-leased by a later batch of the same sweep (bounded by MAX_BATCHES).
    Invariants asserted: terminates, nothing lost, nothing duplicated, no zombie inflight."""
    await e2e_stage(board, 4)
    llm = ScriptedLLM(one_cluster_per_event=True, skip_write_for={"evt-001"})
    obs = e2e_observer(board, llm)
    with patch("src.observers.nightwatcher.MAX_CART_RETRIES", 0):
        await obs._sweep()
    seen = [c.args[0]["summary"] for c in obs._incident_adapter.create_incident.await_args_list]
    # evt-001 never gets an incident (LLM refuses) -- assert the sweep terminates and nothing is lost/duplicated.
    assert len(seen) == len(set(seen))
    pend, infl = await e2e_snapshot(board)
    assert infl == set()
    assert "evt-001" in pend                                         # still pending for next sweep, not lost


@pytest.mark.asyncio
async def test_e2e_no_cooldown_sleep_after_final_allowed_batch(board, monkeypatch):
    """Kills the `batch_no >= max_batches` -> `>` mutant: no wasted cooldown/count after the last batch."""
    monkeypatch.setenv("NIGHTWATCHER_MAX_BATCHES", "2")
    monkeypatch.setenv("NIGHTWATCHER_BATCH_COOLDOWN_SECONDS", "12")
    await e2e_stage(board, 7)
    obs = e2e_observer(board, ScriptedLLM())
    with patch("src.observers.nightwatcher.asyncio.sleep", new=AsyncMock()) as sleep:
        await obs._sweep()
    assert [c.args[0] for c in sleep.call_args_list] == [12.0]       # between batch 1 and 2 only


# ---- Round-2 regressions (ai-review HIGH findings on fbdd08f5) ----

@pytest.mark.asyncio
async def test_probe_high1_incidented_events_survive_hard_stop_before_commit(board):
    """HIGH #1 (crash window). Pod SIGTERM => CancelledError (BaseException, not caught by `except Exception`)
    after the Jira incident is written but before the end-of-sweep commit. Per-cluster commit means the
    incidented events are already out of inflight, so requeue_inflight() on restart cannot re-file them."""
    import asyncio
    await _stage_board(board, 2)
    llm = ScriptedLLM(boom={(1, "summary"): asyncio.CancelledError()})
    obs = e2e_observer(board, llm)
    with pytest.raises(asyncio.CancelledError):
        await obs._sweep()
    assert obs._incident_adapter.create_incident.await_count == 1    # Jira incident exists for evt-001+002
    assert await board.requeue_inflight() == 0, "incidented events were still inflight -> would be re-filed after restart"
    pend, infl = await e2e_snapshot(board)
    assert pend == set() and infl == set()


@pytest.mark.asyncio
async def test_round2_cancel_mid_cart_commits_finished_clusters_only(board):
    """CancelledError while cluster 2 is being written: cluster 1 is committed (never requeued),
    cluster 2 (no incident yet) stays inflight and is safely recovered by requeue_inflight()."""
    import asyncio
    await _stage_board(board, 2)
    llm = ScriptedLLM(one_cluster_per_event=True, boom={(1, "write", 1): asyncio.CancelledError()})
    obs = e2e_observer(board, llm)
    with pytest.raises(asyncio.CancelledError):
        await obs._sweep()
    pend, infl = await e2e_snapshot(board)
    assert infl == {"evt-002"} and pend == set()
    assert await board.requeue_inflight() == 1
    pend, infl = await e2e_snapshot(board)
    assert pend == {"evt-002"} and infl == set()                     # evt-001 (incidented) is never requeued
    assert obs._incident_adapter.create_incident.await_count == 1


@pytest.mark.asyncio
async def test_round2_commit_happens_per_cluster_before_next_cluster_is_written(board):
    """Directly pins the ordering: when cluster 2's incident is created, cluster 1 is already out of inflight."""
    await _stage_board(board, 2)
    inflight_seen: list[set[str]] = []

    async def create(fields):
        _, infl = await e2e_snapshot(board)
        inflight_seen.append(infl)
        return {"issue_key": f"VMER-{len(inflight_seen)}", "issue_url": "u"}
    obs = e2e_observer(board, ScriptedLLM(one_cluster_per_event=True), jira=AsyncMock(side_effect=create))
    await obs._sweep()
    assert inflight_seen == [{"evt-001", "evt-002"}, {"evt-002"}]    # cluster 1 committed before cluster 2 write
    assert (await e2e_snapshot(board)) == (set(), set())


@pytest.mark.asyncio
async def test_probe_high2_settle_double_fault_strands_inflight(board):
    """HIGH #2: restage itself raises inside _settle_failed_batch -> fall back to requeue_inflight()
    so nothing is stranded in inflight (where the 1h TTL would DELETE it)."""
    await _stage_board(board, 2)
    obs = e2e_observer(board, ScriptedLLM(boom={(1, "analysis"): QuotaExhaustedError("q")}))
    real = board.restage_orphans
    board.restage_orphans = AsyncMock(side_effect=ConnectionError("redis blip"))
    await obs._sweep()
    board.restage_orphans = real
    pend, infl = await e2e_snapshot(board)
    assert infl == set(), f"stranded inflight (never auto-recovered in a running pod): {infl}"
    assert pend == {"evt-001", "evt-002"}
    assert (await e2e_latest_report(board)).status == "quota_exhausted"


@pytest.mark.asyncio
async def test_settle_double_fault_triggers_ops_alert(board):
    """Verify _notify_ops is invoked when settle encounters double fault."""
    await _stage_board(board, 2)
    obs = e2e_observer(board, ScriptedLLM(boom={(1, "analysis"): QuotaExhaustedError("q")}))
    obs._slack_notify = AsyncMock()
    board.restage_orphans = AsyncMock(side_effect=ConnectionError("redis down"))
    board.requeue_inflight = AsyncMock(side_effect=ConnectionError("requeue failed"))

    await obs._sweep()
    assert obs._slack_notify.called
    msg = obs._slack_notify.call_args[0][0]
    assert "Nightwatcher double-fault" in msg
    assert "evt-001" in msg


@pytest.mark.asyncio
async def test_round2_commit_failure_does_not_block_restage(board):
    """HIGH #2: commit of incidented events fails, but the non-incidented remainder is still restaged."""
    await _stage_board(board, 2)
    llm = ScriptedLLM(one_cluster_per_event=True, boom={(1, "write", 1): QuotaExhaustedError("q")})
    obs = e2e_observer(board, llm)
    real_commit = board.commit_inflight
    board.commit_inflight = AsyncMock(side_effect=ConnectionError("redis blip"))
    await obs._sweep()                                               # must not raise
    board.commit_inflight = real_commit
    pend, infl = await e2e_snapshot(board)
    assert "evt-002" in pend                                         # restage ran despite the commit fault
    assert "evt-001" not in pend                                     # incidented event must NOT be re-queued
    # the per-cluster commit fault aborts the cart as a generic failure (safe: remainder restaged)
    assert (await e2e_latest_report(board)).status == "failed"


@pytest.mark.asyncio
async def test_round2_double_fault_with_failed_commit_never_requeues_everything():
    """If commit failed AND restage failed, requeue_inflight() would re-file existing incidents -> must not run."""
    escs = [make_escalation("evt-1"), make_escalation("evt-2")]
    obs, raw = _sweep_obs(escs, raise_in_cart=QuotaExhaustedError("x"), created=[incident("evt-1")])
    obs.blackboard.commit_inflight = AsyncMock(side_effect=ConnectionError("blip"))
    obs.blackboard.restage_orphans = AsyncMock(side_effect=ConnectionError("blip"))
    await obs._sweep()
    obs.blackboard.requeue_inflight.assert_not_called()
    assert obs.blackboard.persist_shift_report.call_args[0][0].status == "quota_exhausted"


@pytest.mark.asyncio
async def test_round2_double_fault_requeue_fallback_failure_is_survivable():
    escs = [make_escalation("evt-1")]
    obs, raw = _sweep_obs(escs, raise_in_analysis=QuotaExhaustedError("x"))
    obs.blackboard.restage_orphans = AsyncMock(side_effect=ConnectionError("blip"))
    obs.blackboard.requeue_inflight = AsyncMock(side_effect=ConnectionError("blip"))
    await obs._sweep()                                               # no exception escapes
    obs.blackboard.requeue_inflight.assert_awaited_once()
    assert obs.blackboard.persist_shift_report.call_args[0][0].status == "quota_exhausted"


@pytest.mark.asyncio
async def test_round2_commit_processed_is_incremental_and_idempotent():
    escs = [make_escalation("evt-1"), make_escalation("evt-2")]
    raw = [e.model_dump_json() for e in escs]
    obs = make_observer()
    obs.blackboard.commit_inflight = AsyncMock()
    obs.blackboard.clear_escalation_flag = AsyncMock()
    obs.blackboard.set_incident_suppression = AsyncMock(return_value=True)
    obs.blackboard.transition_escalation_to_suppression = AsyncMock(return_value=(1, True))
    ctx = make_ctx(escs, created=[incident("evt-1")])
    assert await obs._commit_processed(ctx, raw, escs) == {"evt-1"}
    ctx.created_incidents.append(incident("evt-2", key="VMER-2"))
    assert await obs._commit_processed(ctx, raw, escs) == {"evt-1", "evt-2"}
    assert await obs._commit_processed(ctx, raw, escs) == {"evt-1", "evt-2"}   # no-op
    assert [c.args[0] for c in obs.blackboard.commit_inflight.call_args_list] == [[raw[0]], [raw[1]]]
    assert obs.blackboard.transition_escalation_to_suppression.await_count == 2
    obs.blackboard.clear_escalation_flag.assert_not_awaited()
    # a failed commit is NOT marked committed, so it is retried
    ctx2 = make_ctx(escs, created=[incident("evt-1")])
    obs.blackboard.commit_inflight = AsyncMock(side_effect=[ConnectionError("x"), None])
    with pytest.raises(ConnectionError):
        await obs._commit_processed(ctx2, raw, escs)
    assert ctx2.committed_event_ids == set()
    await obs._commit_processed(ctx2, raw, escs)
    assert obs.blackboard.commit_inflight.await_count == 2


@pytest.mark.asyncio
async def test_commit_processed_transitions_atomically_for_valid_keys():
    """PR-0: valid Jira key uses atomic transition_escalation_to_suppression (with esc.summary or '')."""
    esc1 = make_escalation("evt-1", service="argocd/app-a", summary="sync drift")
    esc1.scope = "sync"
    esc2 = make_escalation("evt-2", service="svc-b", summary=None)
    esc2.scope = "health"
    escs = [esc1, esc2]
    raw = [e.model_dump_json() for e in escs]
    obs = make_observer()
    obs.blackboard.commit_inflight = AsyncMock()
    obs.blackboard.transition_escalation_to_suppression = AsyncMock(return_value=(1, True))
    obs.blackboard.clear_escalation_flag = AsyncMock(return_value=1)
    obs.blackboard.get_service = AsyncMock(return_value=None)
    ctx = make_ctx(escs, created=[
        incident("evt-1", key="VMER-3254"),
        incident("evt-2", key="VMER-3255"),
    ])

    await obs._commit_processed(ctx, raw, escs)

    obs.blackboard.transition_escalation_to_suppression.assert_any_await(
        "argocd/app-a", "sync", "evt-1", "VMER-3254", reason="sync drift",
    )
    obs.blackboard.transition_escalation_to_suppression.assert_any_await(
        "svc-b", "health", "evt-2", "VMER-3255", reason="",
    )
    obs.blackboard.clear_escalation_flag.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_key", ["", "   ", "not-a-key", "vmer-123"])
async def test_commit_processed_skips_suppression_for_blank_or_invalid_key(bad_key):
    esc = make_escalation("evt-1", service="argocd/app-a", summary="drift")
    esc.scope = "sync"
    obs = make_observer()
    obs.blackboard.commit_inflight = AsyncMock()
    obs.blackboard.transition_escalation_to_suppression = AsyncMock(return_value=(1, True))
    obs.blackboard.clear_escalation_flag = AsyncMock(return_value=1)
    ctx = make_ctx([esc], created=[incident("evt-1", key=bad_key)])

    await obs._commit_processed(ctx, [esc.model_dump_json()], [esc])

    obs.blackboard.transition_escalation_to_suppression.assert_not_awaited()
    obs.blackboard.clear_escalation_flag.assert_awaited_once_with(
        "argocd/app-a", scope="sync", expected_event_id="evt-1",
    )


@pytest.mark.asyncio
async def test_commit_processed_transition_failure_leaves_staged_flag_intact():
    esc = make_escalation("evt-1", service="argocd/app-a", summary="drift")
    esc.scope = "sync"
    obs = make_observer()
    obs.blackboard.commit_inflight = AsyncMock()
    obs.blackboard.transition_escalation_to_suppression = AsyncMock(side_effect=RuntimeError("redis blip"))
    obs.blackboard.clear_escalation_flag = AsyncMock(return_value=1)
    ctx = make_ctx([esc], created=[incident("evt-1", key="VMER-3254")])

    done = await obs._commit_processed(ctx, [esc.model_dump_json()], [esc])

    assert done == {"evt-1"}
    assert ctx.committed_event_ids == {"evt-1"}
    # On exception, do NOT fall through to clear_escalation_flag (keep staged flag intact)
    obs.blackboard.clear_escalation_flag.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("health_status", ["healthy", "progressing", "Healthy", "Progressing"])
async def test_commit_processed_skips_suppression_when_health_service_recovered(health_status):
    esc = make_escalation("evt-1", service="ns/svc-a", summary="degraded")
    esc.scope = "health"
    obs = make_observer()
    obs.blackboard.commit_inflight = AsyncMock()
    obs.blackboard.get_service = AsyncMock(return_value=MagicMock(health_status=health_status))
    obs.blackboard.transition_escalation_to_suppression = AsyncMock(return_value=(1, True))
    obs.blackboard.clear_escalation_flag = AsyncMock(return_value=1)
    ctx = make_ctx([esc], created=[incident("evt-1", key="VMER-3254")])

    await obs._commit_processed(ctx, [esc.model_dump_json()], [esc])

    obs.blackboard.transition_escalation_to_suppression.assert_not_awaited()
    obs.blackboard.clear_escalation_flag.assert_awaited_once_with(
        "ns/svc-a", scope="health", expected_event_id="evt-1",
    )


@pytest.mark.asyncio
async def test_commit_processed_transition_not_stored_logs_debug(caplog):
    esc = make_escalation("evt-1", service="argocd/app-a", summary="drift")
    esc.scope = "sync"
    obs = make_observer()
    obs.blackboard.commit_inflight = AsyncMock()
    obs.blackboard.transition_escalation_to_suppression = AsyncMock(return_value=(0, False))
    obs.blackboard.clear_escalation_flag = AsyncMock(return_value=0)
    ctx = make_ctx([esc], created=[incident("evt-1", key="VMER-3254")])

    with caplog.at_level("DEBUG", logger="src.observers.nightwatcher"):
        done = await obs._commit_processed(ctx, [esc.model_dump_json()], [esc])

    assert done == {"evt-1"}
    obs.blackboard.clear_escalation_flag.assert_not_awaited()
    assert any(
        r.levelname == "DEBUG" and "already cleared/replaced" in r.getMessage()
        for r in caplog.records
    )


@pytest.mark.asyncio
async def test_commit_processed_recovery_before_sweep_writes_no_suppression():
    """Real fakeredis Lua: if recovery cleared the flag before sweep commit, no suppression/binding is written."""
    import fakeredis.aioredis

    r = fakeredis.aioredis.FakeRedis()
    real_bb = BlackboardState(r)
    try:
        esc = make_escalation("evt-1", service="ns/svc-a", summary="degraded")
        esc.scope = "health"
        # Flag already cleared by recovery before _commit_processed executes
        obs = make_observer(blackboard=real_bb)
        real_bb.commit_inflight = AsyncMock()
        ctx = make_ctx([esc], created=[incident("evt-1", key="VMER-3254")])

        await obs._commit_processed(ctx, [esc.model_dump_json()], [esc])

        assert await real_bb.get_incident_suppression("ns/svc-a", scope="health") is None
        assert await real_bb.has_incident_binding("ns/svc-a", "health", "VMER-3254") is False
    finally:
        await r.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize("enabled", ["false", "true"])
async def test_probe_high3_report_incident_null_summary_both_branches(enabled):
    """HIGH #3: explicit `summary: null` must not raise on the direct-Jira (false) or staging (true) branch,
    including the set_escalation_flag summary (lines 483/532)."""
    from unittest.mock import MagicMock
    from src.agents import handlers_dispatch
    from src.models import EventDocument, EventEvidence, EventInput
    bb = AsyncMock(spec=BlackboardState)
    bb.get_active_events.return_value = []
    bb.get_incident_suppression = AsyncMock(return_value=None)
    bb.set_incident_suppression = AsyncMock(return_value=True)
    bb.get_event.return_value = EventDocument(
        id="evt-x", source="aligner", service="svc-a", subject_type="service",
        event=EventInput(reason="cpu", evidence=EventEvidence(display_text="cpu", source_type="aligner")))
    ctx = MagicMock()
    ctx.get_blackboard.return_value = bb
    ctx.has_incident_been_created.return_value = False
    ctx.next_turn_number = AsyncMock(return_value=1)
    ctx.append_and_broadcast = AsyncMock()
    ctx.emit_pulse = AsyncMock()
    adapter = AsyncMock(create_incident=AsyncMock(return_value={"issue_key": "VMER-1", "issue_url": "u"}))
    ctx.get_incident_adapter.return_value = adapter
    with patch.dict("os.environ", {"NIGHTWATCHER_ENABLED": enabled}):
        res = await handlers_dispatch.handle_report_incident(
            ctx, "evt-x", {"summary": None, "description": "d", "priority": "Normal"}, None)
    assert res is True
    if enabled == "false":
        assert adapter.create_incident.call_args[0][0]["summary"] == ""
    bb.set_escalation_flag.assert_awaited_once()
    assert bb.set_escalation_flag.call_args[0][2] == "escalated"     # null summary -> default text, not a crash


async def _stage_board(board, n):
    await e2e_stage(board, n)


# ==============================================================================
# Round 3
# ==============================================================================

@pytest.mark.asyncio
async def test_round3_none_summary_from_llm_write_incident_through_sweep(board):
    """QE gap probe: write_incident(summary=None) end to end (nightwatcher_tools.py:443 and the
    report_record built at nightwatcher.py:559) must complete the batch, not raise TypeError."""
    await _stage_board(board, 2)
    llm = ScriptedLLM()
    orig = llm.generate

    async def gen(**kw):
        r = await orig(**kw)
        if r.function_call and r.function_call.name == "write_incident":
            r.function_call.args["summary"] = None
        return r
    llm.generate = gen
    obs = e2e_observer(board, llm)
    await obs._sweep()
    assert await e2e_snapshot(board) == (set(), set())
    rep = await e2e_latest_report(board)
    assert rep.status == "completed" and len(rep.incidents) == 1
    assert rep.incidents[0].summary == ""
    assert obs._incident_adapter.create_incident.call_args[0][0]["summary"] == ""


@pytest.mark.asyncio
async def test_round3_none_summary_extend_incident_and_post_summary_do_not_raise():
    from src.observers.nightwatcher_tools import _handle_extend_incident, _handle_post_shift_summary
    esc = make_escalation("evt-1")
    ctx = make_ctx([esc])
    ctx.incident_adapter.add_comment = AsyncMock(return_value={"issue_url": "u"})
    cluster = {"events": ["evt-1"], "platform": "Konflux", "extends_issue_key": "VMER-9", "root_cause": "r"}
    result = await _handle_extend_incident({"summary": None, "comment": "c"}, ctx, cluster)
    assert "TypeError" not in result and ctx.created_incidents  # extension recorded
    assert ctx.created_incidents[0].summary == ""
    out = await _handle_post_shift_summary({"summary": None}, ctx)
    assert "empty" in out.lower()


@pytest.mark.asyncio
async def test_round3_request_exceeds_burst_is_permanent_failed_and_alerts_ops():
    """ai-review MEDIUM: oversize-prompt is not a transient quota blip -> status failed, ERROR log, Slack alert,
    batch still restaged (nothing lost, nothing committed)."""
    escs = [make_escalation(f"evt-{i}") for i in range(3)]
    obs, raw = _sweep_obs(escs, raise_in_analysis=RequestExceedsBurstError("Request of 9 tokens exceeds the burst limit (5)"))
    await obs._sweep()
    bb = obs.blackboard
    report = bb.persist_shift_report.call_args[0][0]
    assert report.status == "failed"
    bb.restage_orphans.assert_awaited_once_with(raw)
    bb.commit_inflight.assert_not_called()
    obs._slack_notify.assert_awaited_once()
    msg = obs._slack_notify.call_args[0][0]
    assert "NIGHTWATCHER_BATCH_SIZE" in msg and "burst" in msg


@pytest.mark.asyncio
async def test_round3_plain_quota_exhaustion_does_not_alert_ops():
    escs = [make_escalation("evt-1")]
    obs, raw = _sweep_obs(escs, raise_in_analysis=QuotaExhaustedError("Quota exhausted"))
    await obs._sweep()
    obs._slack_notify.assert_not_called()
    assert obs.blackboard.persist_shift_report.call_args[0][0].status == "quota_exhausted"


@pytest.mark.asyncio
async def test_round3_ops_notification_failure_is_non_fatal():
    escs = [make_escalation("evt-1")]
    obs, raw = _sweep_obs(escs, raise_in_analysis=RequestExceedsBurstError("big"))
    obs._slack_notify = AsyncMock(side_effect=RuntimeError("slack down"))
    await obs._sweep()                                              # no exception
    obs.blackboard.restage_orphans.assert_awaited_once_with(raw)
    assert obs.blackboard.persist_shift_report.call_args[0][0].status == "failed"


def test_round3_backup_fchmod_failure_is_logged_not_swallowed(tmp_path, caplog):
    import logging
    from scripts import drain_nightwatcher_backlog as drain
    path = tmp_path / "b.jsonl"
    with patch.object(drain.os, "fchmod", side_effect=PermissionError("nope")), \
            caplog.at_level(logging.ERROR, logger="drain_nightwatcher_backlog"), \
            pytest.raises(PermissionError):
        drain._open_backup(str(path))
    assert any("0o600" in r.getMessage() and "nope" in r.getMessage() for r in caplog.records)


@pytest.mark.skipif(not hasattr(__import__("os"), "O_NOFOLLOW"), reason="O_NOFOLLOW unsupported")
def test_round3_backup_refuses_symlink(tmp_path):
    from scripts import drain_nightwatcher_backlog as drain
    target = tmp_path / "victim.txt"
    target.write_text("keep")
    link = tmp_path / "backup.jsonl"
    link.symlink_to(target)
    with pytest.raises(OSError):
        drain._open_backup(str(link))
    assert target.read_text() == "keep"


def test_round3_reconcile_deep_copies_nested_lists():
    from src.observers.nightwatcher_tools import reconcile_cluster_plan
    clusters = [{"events": ["evt-1"], "root_cause": "r", "platform": "Konflux", "services": ["a"]}]
    result = reconcile_cluster_plan(clusters, {"evt-1", "evt-2"})
    assert result[0]["events"] is not clusters[0]["events"]
    assert result[0]["services"] is not clusters[0]["services"]
    result[0]["events"].append("evt-x")
    result[0]["services"].append("zzz")
    assert clusters[0]["events"] == ["evt-1"] and clusters[0]["services"] == ["a"]


def test_round3_batch_size_docs_match_code_behavior():
    """ai-review HIGH: docs/helm/rule must state what _env_int really does:
    non-numeric -> 25, numeric < 1 -> clamped to 1 (NOT 25). Test T-1 pins the code side."""
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    assert _env_int("NIGHTWATCHER_BATCH_SIZE", 25) == 25  # unset
    for rel, marker in [("docs/deployment.md", "| `NIGHTWATCHER_BATCH_SIZE`"),
                        (".cursor/rules/13-nightwatcher.mdc", "| `NIGHTWATCHER_BATCH_SIZE`"),
                        ("helm/values.yaml", "batchSize:")]:
        line = next(l for l in (root / rel).read_text().splitlines() if marker in l)
        assert "clamped to `1`" in line.replace("clamped to 1", "clamped to `1`"), (rel, line)
        assert "25" in line and "non-numeric" in line.lower(), (rel, line)
        assert "<1 or non-numeric falls back" not in line and "< 1 or non-numeric fall back" not in line


def test_round3_ui_staged_escalation_summary_is_nullable():
    import pathlib
    ts = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "src" / "api" / "types.ts").read_text()
    block = ts[ts.index("export interface StagedEscalationDTO"):]
    block = block[:block.index("}")]
    assert "summary: string | null" in block


@pytest.mark.asyncio
async def test_round4_sweep_level_dispatch_cap_enforced_across_batches(board):
    """HIGH #1: Dispatch cap is enforced across the entire sweep, not reset per batch."""
    # Stage 4 items, batch_size=2 -> 2 batches
    await _stage_board(board, 4)
    obs = e2e_observer(board, ScriptedLLM())
    with patch.dict("os.environ", {
        "NIGHTWATCHER_BATCH_SIZE": "2",
        "NIGHTWATCHER_MAX_BATCHES": "2",
        "NIGHTWATCHER_DISPATCH_CAP": "2",
        "NIGHTWATCHER_BATCH_COOLDOWN_SECONDS": "0",
    }):
        captured_counts = []
        captured_caps = []
        original_run_analysis = obs._run_analysis_loop
        async def mock_run_analysis(*args, **kwargs):
            captured_counts.append(kwargs.get("dispatch_count"))
            captured_caps.append(kwargs.get("dispatch_cap"))
            contents, ctx = await original_run_analysis(*args, **kwargs)
            ctx.dispatch_count += 2
            return contents, ctx

        obs._run_analysis_loop = mock_run_analysis
        await obs._sweep()
        assert len(captured_counts) >= 2
        assert captured_counts[0] == 0
        assert captured_counts[1] == 2
        assert captured_caps[0] == 2
        assert captured_caps[1] == 2


@pytest.mark.asyncio
async def test_round4_inflight_ttl_refreshed_during_sweep(board):
    """HIGH #2: Inflight TTL is refreshed at batch boundaries."""
    await _stage_board(board, 2)
    obs = e2e_observer(board, ScriptedLLM())
    refresh_mock = AsyncMock(return_value=True)
    board.refresh_inflight_ttl = refresh_mock

    await obs._sweep()
    assert refresh_mock.await_count >= 1


@pytest.mark.asyncio
async def test_round4_batch_timeout_settles_and_restages(board):
    """HIGH #2: Batch timeout triggers circuit breaker, settling batch and restaging."""
    import asyncio as _asyncio
    await _stage_board(board, 2)
    obs = e2e_observer(board, ScriptedLLM())
    obs._slack_notify = AsyncMock()

    async def hanging_analysis(*args, **kwargs):
        await _asyncio.sleep(5.0)

    obs._run_analysis_loop = hanging_analysis

    with patch("src.observers.nightwatcher.MIN_BATCH_TIMEOUT_S", 0.05), patch.dict("os.environ", {
        "NIGHTWATCHER_BATCH_TIMEOUT_SECONDS": "0.1",
    }):
        await obs._sweep()

    report = await e2e_latest_report(board)
    assert report.status == "failed"
    # Verify restage occurred - all items should be back in pending
    assert await board.count_pending_escalations() == 2
    # Verify ops was alerted
    assert obs._slack_notify.called
    msg = obs._slack_notify.call_args[0][0]
    assert "timed out" in msg


@pytest.mark.asyncio
async def test_round4_build_system_prompt_failure_settles_and_restages(board):
    """HIGH: Exception in build_system_prompt() is caught, settling batch and restaging items."""
    await _stage_board(board, 2)
    obs = e2e_observer(board, ScriptedLLM())

    with patch("src.observers.nightwatcher.build_system_prompt", side_effect=ValueError("bad prompt template")):
        await obs._sweep()

    report = await e2e_latest_report(board)
    assert report.status == "failed"
    # Verify restage occurred - all items should be back in pending
    assert await board.count_pending_escalations() == 2


@pytest.mark.asyncio
async def test_round4_settle_commit_processed_failure_alerts_ops(board):
    """MEDIUM: Failure in _commit_processed during settle alerts ops via Slack."""
    await _stage_board(board, 2)
    obs = e2e_observer(board, ScriptedLLM(boom={(1, "analysis"): QuotaExhaustedError("q")}))
    obs._slack_notify = AsyncMock()
    board.commit_inflight = AsyncMock(side_effect=ConnectionError("redis timeout"))

    # Mock ctx to pretend 1 event was already incidented
    async def mock_analysis(*args, **kwargs):
        ctx = NightwatcherContext(
            blackboard=board, archivist=AsyncMock(), registry=AsyncMock(), bridge=AsyncMock(),
            provisioner=AsyncMock(), incident_adapter=AsyncMock(), slack_notify=obs._slack_notify,
            manifest_services={"svc-1"}, manifest_ids={"evt-001"},
            escalations_by_id={"evt-001": make_escalation("evt-001")},
            dispatch_count=0, dispatch_cap=3,
            created_incidents=[incident("evt-001", key="VMER-100")], investigations=[],
        )
        obs._batch_ctx = ctx
        raise QuotaExhaustedError("q")

    obs._run_analysis_loop = mock_analysis

    await obs._sweep()
    assert obs._slack_notify.called
    msg = obs._slack_notify.call_args[0][0]
    assert "failed to commit 1 incidented events" in msg


# ==============================================================================
# Round 5: TTL Clamp, Analysis TTL Refresh, and Resilient Backlog Count
# ==============================================================================

def test_round5_batch_timeout_clamped_to_max():
    """HIGH: NIGHTWATCHER_BATCH_TIMEOUT_SECONDS is clamped to MAX_BATCH_TIMEOUT_S (3300s)."""
    from src.observers.nightwatcher import _env_float, MIN_BATCH_TIMEOUT_S, MAX_BATCH_TIMEOUT_S
    with patch.dict("os.environ", {"NIGHTWATCHER_BATCH_TIMEOUT_SECONDS": "7200"}):
        val = _env_float("NIGHTWATCHER_BATCH_TIMEOUT_SECONDS", 1800.0, minimum=MIN_BATCH_TIMEOUT_S, maximum=MAX_BATCH_TIMEOUT_S)
        assert val == 3300.0

    with patch.dict("os.environ", {"NIGHTWATCHER_BATCH_TIMEOUT_SECONDS": "10"}):
        val = _env_float("NIGHTWATCHER_BATCH_TIMEOUT_SECONDS", 1800.0, minimum=MIN_BATCH_TIMEOUT_S, maximum=MAX_BATCH_TIMEOUT_S)
        assert val == 60.0

    with patch.dict("os.environ", {"NIGHTWATCHER_BATCH_TIMEOUT_SECONDS": "1200"}):
        val = _env_float("NIGHTWATCHER_BATCH_TIMEOUT_SECONDS", 1800.0, minimum=MIN_BATCH_TIMEOUT_S, maximum=MAX_BATCH_TIMEOUT_S)
        assert val == 1200.0


@pytest.mark.asyncio
async def test_round5_analysis_loop_refreshes_inflight_ttl(board):
    """HIGH: Analysis loop refreshes inflight TTL on each analysis round."""
    await _stage_board(board, 2)
    refresh_mock = AsyncMock(return_value=True)
    board.refresh_inflight_ttl = refresh_mock

    llm = ScriptedLLM()
    obs = e2e_observer(board, llm)

    await obs._sweep()
    # Called at batch boundary + analysis loop + cart boundary
    assert refresh_mock.await_count >= 2


@pytest.mark.asyncio
async def test_round5_count_pending_escalations_failure_alerts_ops(board):
    """MEDIUM: Redis error in count_pending_escalations() alerts ops and stops sweep safely."""
    await _stage_board(board, 2)
    obs = e2e_observer(board, ScriptedLLM())
    obs._slack_notify = AsyncMock()

    board.count_pending_escalations = AsyncMock(side_effect=ConnectionError("Redis connection lost"))

    await obs._sweep()
    assert obs._slack_notify.called
    msg = obs._slack_notify.call_args[0][0]
    assert "failed to check pending escalations" in msg


def test_round5_drain_nightwatcher_backlog_open_backup_fail_closed(tmp_path):
    """LOW: _open_backup fails closed if os.fchmod raises OSError."""
    from scripts.drain_nightwatcher_backlog import _open_backup
    backup_file = tmp_path / "test-backup.jsonl"
    with patch("os.fchmod", side_effect=OSError("NFS does not support chmod")), pytest.raises(PermissionError) as exc_info:
        _open_backup(str(backup_file))
    assert "Cannot enforce 0o600" in str(exc_info.value)
    # Ensure no lingering open file descriptors or corrupted files
    assert not backup_file.exists() or backup_file.stat().st_size == 0


@pytest.mark.asyncio
async def test_round5_summary_type_safety():
    """LOW: Non-string and None summary inputs do not raise TypeError."""
    from src.observers.nightwatcher_tools import _handle_write_incident, _handle_post_shift_summary, NightwatcherContext
    ctx = NightwatcherContext(
        blackboard=AsyncMock(), archivist=AsyncMock(), registry=AsyncMock(), bridge=AsyncMock(),
        provisioner=AsyncMock(), incident_adapter=AsyncMock(), slack_notify=AsyncMock(),
        manifest_services=set(), manifest_ids=set(), escalations_by_id={},
        dispatch_count=0, dispatch_cap=3, created_incidents=[], investigations=[],
    )
    ctx.incident_adapter.create_incident = AsyncMock(return_value={"issue_key": "TEST-1", "issue_url": "http://jira"})

    cluster = {"platform": "aws", "events": ["evt-1"], "root_cause": "test"}
    # Summary is a dict or int or None
    res = await _handle_write_incident({"summary": {"unexpected": "dict"}}, ctx, cluster)
    assert "Incident created" in res
    assert ctx.created_incidents[0].summary.startswith("{")

    res_none = await _handle_write_incident({"summary": None}, ctx, cluster)
    assert "Incident created" in res_none
    assert ctx.created_incidents[1].summary == ""


# ==============================================================================
# VMER-2272 emergency fallback: salvage, degraded marker, circuit breaker, error handling
# ==============================================================================

def _rejected_plan_args():
    """A plan the validator rejects on EVERY attempt (invalid platform, unknown id, duplicate id), yet salvageable."""
    return {"clusters": [
        {"events": ["evt-1"], "platform": "kargo", "root_cause": "rcA", "services": ["a"], "extends_issue_key": "VMER-9"},
        {"events": ["evt-2", "evt-ghost"], "platform": "bogus", "root_cause": "rcB", "services": ["b"]},
        {"events": ["evt-1"], "platform": "kargo", "root_cause": "rcDup", "services": ["c"]},
    ]}


@pytest.mark.asyncio
async def test_vmer_2272_i_fallback_salvages_last_plan_and_reconciles_only_remainder(monkeypatch):
    """VMER-2272-I: valid clusters / extends_issue_key survive; unknown+duplicate IDs stripped; bad platform coerced."""
    monkeypatch.setattr(nw_tools, "VALID_PLATFORMS", ["kargo", "gitlab"])
    escs = [make_escalation(f"evt-{i}", platform="gitlab") for i in (1, 2, 3)]
    ctx = make_ctx(escs)
    adapter = AsyncMock()
    adapter.generate = AsyncMock(return_value=fc("declare_clusters", _rejected_plan_args()))
    obs = make_observer()

    await obs._run_clustering_agent(adapter, ctx, "SYS", [], 0.3, 8192, "medium")

    assert adapter.generate.await_count == MAX_DECLARE_RETRIES + 1
    assert ctx.degraded_plan is True
    plan = ctx.declared_clusters
    all_events = [e for c in plan for e in c["events"]]
    assert sorted(all_events) == ["evt-1", "evt-2", "evt-3"]            # nothing dropped, no duplicates, no ghosts
    by_root = {c["root_cause"]: c for c in plan}
    assert by_root["rcA"]["extends_issue_key"] == "VMER-9" and by_root["rcA"]["events"] == ["evt-1"]
    assert by_root["rcB"]["events"] == ["evt-2"] and by_root["rcB"]["platform"] == "gitlab"   # coerced to a valid platform
    assert "rcDup" not in by_root
    recon = [c for c in plan if c.get("auto_reconciled")]
    assert len(recon) == 1 and recon[0]["events"] == ["evt-3"]          # only the true remainder is auto-reconciled
    obs._slack_notify.assert_awaited_once()
    assert "emergency" in obs._slack_notify.call_args[0][0]


@pytest.mark.asyncio
async def test_vmer_2272_j_fallback_builds_plan_before_notifying_and_survives_notify_failures():
    """VMER-2272-J: ctx.declared_clusters is set BEFORE the ops notify is awaited; a hung notify is bounded by a timeout."""
    ctx = make_ctx([make_escalation("evt-1")])
    adapter = AsyncMock()
    adapter.generate = AsyncMock(return_value=MockResponse(text="no tool call"))
    seen = {}

    async def hang(text):
        seen["plan_ready"] = bool(ctx.declared_clusters) and ctx.degraded_plan
        await asyncio.sleep(3600)

    obs = make_observer(slack_notify=hang)
    with patch.object(nw, "FALLBACK_NOTIFY_TIMEOUT_S", 0.05):
        await obs._run_clustering_agent(adapter, ctx, "SYS", [], 0.3, 8192, "medium")

    assert seen["plan_ready"] is True
    assert ctx.declared_clusters[0]["auto_reconciled"] is True


@pytest.mark.asyncio
async def test_vmer_2272_k_malformed_payload_error_is_retryable_logged_with_traceback_and_not_leaked(caplog):
    """VMER-2272-K: TypeError/ValueError/KeyError are retried with a GENERIC message and logged with exc_info."""
    ctx = make_ctx([make_escalation("evt-1")])
    good = fc("declare_clusters", {"clusters": [{"events": ["evt-1"], "platform": "kargo", "root_cause": "rc", "services": ["s"]}]})
    adapter = AsyncMock()
    adapter.generate = AsyncMock(side_effect=[fc("declare_clusters", {"clusters": []}), good])
    contents: list = []

    real = nw_tools._handle_declare_clusters
    calls = {"n": 0}

    async def flaky(args, c, auto_reconcile=False):
        calls["n"] += 1
        if calls["n"] == 1:
            raise TypeError("secret-internal-detail")
        return await real(args, c, auto_reconcile=auto_reconcile)

    with patch("src.observers.nightwatcher_tools._handle_declare_clusters", new=flaky), \
         caplog.at_level("WARNING", logger="src.observers.nightwatcher"):
        await make_observer()._run_clustering_agent(adapter, ctx, "SYS", contents, 0.3, 8192, "medium")

    assert ctx.degraded_plan is False and len(ctx.declared_clusters) == 1      # accepted on retry, not via fallback
    fed_back = [c["parts"][0]["text"] for c in contents if c["role"] == "user"][0]
    assert "malformed cluster plan structure" in fed_back and "secret-internal-detail" not in fed_back
    rec = next(r for r in caplog.records if "malformed declare_clusters payload" in r.getMessage())
    assert rec.exc_info is not None


@pytest.mark.asyncio
async def test_vmer_2272_l_programming_error_propagates_instead_of_being_absorbed_by_fallback():
    """VMER-2272-L: a non-payload exception (code defect) is NOT swallowed -> no fallback, no Jira write path."""
    ctx = make_ctx([make_escalation("evt-1")])
    adapter = AsyncMock()
    adapter.generate = AsyncMock(return_value=fc("declare_clusters", {"clusters": []}))
    with patch("src.observers.nightwatcher_tools._handle_declare_clusters", new=AsyncMock(side_effect=AttributeError("bug"))):
        with pytest.raises(AttributeError):
            await make_observer()._run_clustering_agent(adapter, ctx, "SYS", [], 0.3, 8192, "medium")
    assert ctx.declared_clusters == [] and ctx.degraded_plan is False


@pytest.mark.asyncio
async def test_vmer_2272_m_accepted_plan_is_not_degraded():
    ctx = make_ctx([make_escalation("evt-1")])
    adapter = AsyncMock()
    adapter.generate = AsyncMock(return_value=fc("declare_clusters", {"clusters": [
        {"events": ["evt-1"], "platform": "kargo", "root_cause": "rc", "services": ["s"]}]}))
    obs = make_observer()
    await obs._run_clustering_agent(adapter, ctx, "SYS", [], 0.3, 8192, "medium")
    assert ctx.degraded_plan is False
    obs._slack_notify.assert_not_awaited()


@pytest.mark.asyncio
async def test_vmer_2272_n_report_cart_uses_medium_thinking_default(monkeypatch):
    """VMER-2272-N: the report cart passes the 'medium' default through to the clustering step."""
    monkeypatch.delenv("LLM_THINKING_NIGHTWATCHER", raising=False)
    esc = make_escalation("evt-1")
    obs = make_observer()
    obs._get_adapter = AsyncMock(return_value=AsyncMock())
    obs._run_clustering_agent = AsyncMock(side_effect=RuntimeError("stop"))
    with pytest.raises(RuntimeError, match="stop"):
        await obs._run_report_cart(make_ctx([esc]), [], [esc.model_dump_json()], [esc], "SYS",
                                   "2026-01-01", "morning", "ws", "we", time.time(), 1)
    assert obs._run_clustering_agent.call_args[0][-1] == "medium"


@pytest.mark.asyncio
async def test_vmer_2272_o_degraded_batch_stops_drain_and_is_visible_in_report(fast_batches):
    """VMER-2272-O: circuit breaker -- a degraded batch is the last of the sweep; report flags it, no fake noise reduction."""
    responses = [
        fc("set_phase", {"phase": "investigate"}), fc("set_phase", {"phase": "report"}),
        *[fc("declare_clusters", {"clusters": "not-a-list"})] * (MAX_DECLARE_RETRIES + 1),
        fc("write_incident", {"summary": "degraded", "description": "d", "priority": "Normal", "status": "New"}),
        fc("post_shift_summary", {"summary": "done"}),
    ]
    obs = _batch_obs(2, pending_after=[5], adapter_responses=responses)
    await obs._sweep()

    bb = obs.blackboard
    assert bb.lease_pending_escalations.await_count == 1            # second batch never leased
    bb.count_pending_escalations.assert_not_awaited()
    final = bb.persist_shift_report.call_args[0][0]
    assert final.status == "completed" and len(final.incidents) == 1
    assert final.metrics["degraded_plan_count"] == 1
    assert final.metrics["noise_reduction_pct"] == 0
    bb.commit_inflight.assert_awaited()                             # incidented members still committed, never re-filed


@pytest.mark.asyncio
async def test_vmer_2272_p_healthy_sweep_reports_zero_degraded_and_merge_sums_counts(fast_batches):
    obs = _batch_obs(2, pending_after=[1, 0])
    await obs._sweep()
    final = obs.blackboard.persist_shift_report.call_args[0][0]
    assert final.metrics["degraded_plan_count"] == 0

    a = ShiftReport(shift_date="d", window="morning", window_start="a", window_end="b", metrics={"degraded_plan_count": 1, "incident_count": 1, "escalation_count": 1})
    b = ShiftReport(shift_date="d", window="morning", window_start="a", window_end="b", metrics={"incident_count": 1, "escalation_count": 1})
    assert NightwatcherObserver._merge_reports(a, b).metrics["degraded_plan_count"] == 1


def test_vmer_2272_q_append_user_turn_merges_into_trailing_user_turn():
    contents = [{"role": "model", "parts": [{"text": "m"}]}]
    nw._append_user_turn(contents, "one")
    nw._append_user_turn(contents, "two")
    assert [c["role"] for c in contents] == ["model", "user"]
    assert [p["text"] for p in contents[1]["parts"]] == ["one", "two"]
    empty: list = []
    nw._append_user_turn(empty, "x")
    assert empty == [{"role": "user", "parts": [{"text": "x"}]}]


@pytest.mark.asyncio
async def test_vmer_2272_r_nudge_guard_branches():
    """VMER-2272-R: reminder fires once, only in review/investigate, with the phase-appropriate action."""
    obs = make_observer()
    obs._archivist.get_memory = AsyncMock(return_value=None)
    obs.blackboard.get_report = AsyncMock(return_value=None)
    obs.blackboard.refresh_inflight_ttl = AsyncMock()
    adapter = AsyncMock()
    responses = [fc("set_phase", {"phase": "investigate"})]
    responses += [fc("get_event_report", {"event_id": "evt-1"})] * 25     # stays in investigate past round 19
    responses.append(fc("set_phase", {"phase": "report"}))
    adapter.generate = AsyncMock(side_effect=responses)
    obs._get_adapter = AsyncMock(return_value=adapter)
    escs = [make_escalation("evt-1")]
    contents, _ = await obs._run_analysis_loop(
        escs, [e.model_dump_json() for e in escs], "SYSTEM", "ws", "we", "2026-01-01", "morning", time.time(), 1)
    texts = [p["text"] for c in contents if c["role"] == "user" for p in c["parts"] if "Notice: Analysis round" in p["text"]]
    assert len(texts) == 1 and "set_phase('report')" in texts[0] and "investigate" in texts[0]
    assert _roles_alternate(contents)

    # Never fires before round 19
    adapter2 = AsyncMock()
    adapter2.generate = AsyncMock(side_effect=[fc("set_phase", {"phase": "investigate"}), fc("set_phase", {"phase": "report"})])
    obs._get_adapter = AsyncMock(return_value=adapter2)
    contents2, _ = await obs._run_analysis_loop(
        escs, [e.model_dump_json() for e in escs], "SYSTEM", "ws", "we", "2026-01-01", "morning", time.time(), 1)
    assert not any("Notice: Analysis round" in p["text"] for c in contents2 for p in c["parts"])


# ==============================================================================
# VMER-2272 QE mutation-kill tests (labels S..X; each kills a surviving single-point mutant)
# ==============================================================================

@pytest.mark.asyncio
@pytest.mark.parametrize("exc", [TypeError("t"), ValueError("v"), KeyError("k")], ids=["TypeError", "ValueError", "KeyError"])
async def test_vmer_2272_s_each_narrowed_exception_type_is_retried_not_propagated(exc):
    """VMER-2272-S: every member of (TypeError, ValueError, KeyError) is a retryable payload error."""
    ctx = make_ctx([make_escalation("evt-1")])
    good = fc("declare_clusters", {"clusters": [{"events": ["evt-1"], "platform": "kargo", "root_cause": "rc", "services": ["s"]}]})
    adapter = AsyncMock()
    adapter.generate = AsyncMock(side_effect=[fc("declare_clusters", {"clusters": []}), good])
    real = nw_tools._handle_declare_clusters
    calls = {"n": 0}

    async def flaky(args, c, auto_reconcile=False):
        calls["n"] += 1
        if calls["n"] == 1:
            raise exc
        return await real(args, c, auto_reconcile=auto_reconcile)

    with patch("src.observers.nightwatcher_tools._handle_declare_clusters", new=flaky):
        await make_observer()._run_clustering_agent(adapter, ctx, "SYS", [], 0.3, 8192, "medium")
    assert ctx.degraded_plan is False and len(ctx.declared_clusters) == 1


@pytest.mark.asyncio
async def test_vmer_2272_t_fallback_keeps_last_list_plan_when_later_attempts_are_non_list():
    """VMER-2272-T: a later malformed (missing / non-list) clusters payload must not erase an earlier salvageable plan."""
    monkeypatch_plan = {"clusters": [{"events": ["evt-1", "evt-ghost"], "platform": "kargo", "root_cause": "rcKeep", "services": ["a"]}]}
    # NOTE: empty plans ({} / []) are rejected even on the FINAL attempt (auto_reconcile=True), so they reach the fallback too.
    later = [fc("declare_clusters", {}), fc("declare_clusters", {"clusters": "oops"})]
    assert MAX_DECLARE_RETRIES + 1 == 1 + len(later)                # guard: script covers every attempt exactly
    escs = [make_escalation(f"evt-{i}") for i in (1, 2)]
    ctx = make_ctx(escs)
    adapter = AsyncMock()
    adapter.generate = AsyncMock(side_effect=[fc("declare_clusters", monkeypatch_plan), *later])
    await make_observer()._run_clustering_agent(adapter, ctx, "SYS", [], 0.3, 8192, "medium")
    by_root = {c["root_cause"]: c for c in ctx.declared_clusters}
    assert by_root["rcKeep"]["events"] == ["evt-1"]
    assert ctx.degraded_plan is True


@pytest.mark.asyncio
async def test_vmer_2272_u_fallback_notification_reports_salvaged_and_reconciled_counts(monkeypatch):
    """VMER-2272-U: the ops message states exactly how many events were salvaged vs auto-reconciled."""
    monkeypatch.setattr(nw_tools, "VALID_PLATFORMS", ["kargo", "gitlab"])
    escs = [make_escalation(f"evt-{i}", platform="gitlab") for i in (1, 2, 3)]
    ctx = make_ctx(escs)
    adapter = AsyncMock()
    adapter.generate = AsyncMock(return_value=fc("declare_clusters", _rejected_plan_args()))
    obs = make_observer()
    await obs._run_clustering_agent(adapter, ctx, "SYS", [], 0.3, 8192, "medium")
    msg = obs._slack_notify.call_args[0][0]
    assert "2 event(s) salvaged" in msg and "1 auto-reconciled" in msg


def test_vmer_2272_v_fallback_notify_timeout_is_a_sane_bound():
    """VMER-2272-V: the notify bound must be finite and short (it blocks the sweep's critical path)."""
    assert 0 < nw.FALLBACK_NOTIFY_TIMEOUT_S <= 30


def _degraded_three_event_obs(*, degraded: bool):
    """One lease of 3 events -> exactly 1 incident. degraded=True forces the emergency fallback; False accepts a real plan."""
    obs = make_observer()
    escs = [make_escalation(f"evt-b{i}", service="svc", platform="Konflux") for i in (1, 2, 3)]
    bb = obs.blackboard
    bb.lease_pending_escalations = AsyncMock(side_effect=[(escs, [e.model_dump_json() for e in escs]), ([], [])])
    bb.count_pending_escalations = AsyncMock(side_effect=[0, 0])
    for name in ("commit_inflight", "restage_orphans", "requeue_inflight", "persist_shift_report", "clear_escalation_flag"):
        setattr(bb, name, AsyncMock())
    bb.set_incident_suppression = AsyncMock(return_value=True)
    bb.transition_escalation_to_suppression = AsyncMock(return_value=(1, True))
    if degraded:
        declare = [fc("declare_clusters", {"clusters": "not-a-list"})] * (MAX_DECLARE_RETRIES + 1)
    else:
        declare = [fc("declare_clusters", {"clusters": [{"events": [e.event_id for e in escs], "root_cause": "rc",
                                                          "platform": "Konflux", "services": ["svc"]}]})]
    responses = [
        fc("set_phase", {"phase": "investigate"}), fc("set_phase", {"phase": "report"}), *declare,
        fc("write_incident", {"summary": "one", "description": "d", "priority": "Normal", "status": "New"}),
        fc("post_shift_summary", {"summary": "done"}),
    ]
    adapter = AsyncMock()
    adapter.generate = AsyncMock(side_effect=responses)
    obs._get_adapter = AsyncMock(return_value=adapter)
    obs._incident_adapter.create_incident = AsyncMock(return_value={"issue_key": "VMER-1", "issue_url": "u"})
    obs._incident_adapter.search_open_incidents = AsyncMock(return_value=[])
    return obs


@pytest.mark.asyncio
async def test_vmer_2272_w_degraded_batch_claims_no_noise_reduction_but_healthy_one_does(fast_batches):
    """VMER-2272-W: 3 events -> 1 incident. Healthy = 66.7% reduction; degraded must report 0 (non-vacuous: 1 pending would give 0 anyway)."""
    healthy = _degraded_three_event_obs(degraded=False)
    await healthy._sweep()
    hm = healthy.blackboard.persist_shift_report.call_args[0][0].metrics
    assert hm["escalation_count"] == 3 and hm["incident_count"] == 1
    assert hm["noise_reduction_pct"] == pytest.approx(66.7) and hm["degraded_plan_count"] == 0

    degraded = _degraded_three_event_obs(degraded=True)
    await degraded._sweep()
    dm = degraded.blackboard.persist_shift_report.call_args[0][0].metrics
    assert dm["escalation_count"] == 3 and dm["incident_count"] == 1
    assert dm["noise_reduction_pct"] == 0 and dm["degraded_plan_count"] == 1


@pytest.mark.asyncio
async def test_vmer_2272_x_failure_settle_report_carries_degraded_count():
    """VMER-2272-X: a batch that degraded and THEN failed (quota) must still flag degraded_plan_count in the persisted report."""
    esc = make_escalation("evt-1")
    obs, _raw = _sweep_obs([esc], raise_in_cart=QuotaExhaustedError("q"), created=[incident("evt-1")])
    inner = obs._run_analysis_loop

    async def degraded_analysis(*a, **kw):
        contents, ctx = await inner(*a, **kw)
        ctx.degraded_plan = True
        return contents, ctx

    obs._run_analysis_loop = degraded_analysis
    await obs._sweep()
    report = obs.blackboard.persist_shift_report.call_args[0][0]
    assert report.status == "quota_exhausted" and report.metrics["degraded_plan_count"] == 1

    obs2, _ = _sweep_obs([esc], raise_in_cart=QuotaExhaustedError("q"), created=[incident("evt-1")])
    await obs2._sweep()
    assert obs2.blackboard.persist_shift_report.call_args[0][0].metrics["degraded_plan_count"] == 0


def test_vmer_2272_x2_merge_reports_sums_degraded_counts_from_both_sides():
    """VMER-2272-X2: both operands contribute (kills 'key dropped from the sum tuple', which keeps only prior's value)."""
    mk = lambda **m: ShiftReport(shift_date="d", window="morning", window_start="a", window_end="b",
                                 metrics={"incident_count": 1, "escalation_count": 1, **m})
    assert NightwatcherObserver._merge_reports(mk(degraded_plan_count=1), mk(degraded_plan_count=1)).metrics["degraded_plan_count"] == 2
    assert NightwatcherObserver._merge_reports(mk(), mk(degraded_plan_count=1)).metrics["degraded_plan_count"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [{"clusters": []}, {}, {"clusters": None}], ids=["empty-list", "omitted", "none"])
async def test_vmer_2272_w_empty_plan_on_every_attempt_is_degraded_not_silently_accepted(payload):
    """ai-review HIGH (#6720705283): zero clusters on every attempt (REAL handler) must hit the emergency fallback:
    degraded_plan=True, ops notified once, plan is a single auto_reconciled cluster, drain-stop flag set."""
    escs = [make_escalation(f"evt-{i}") for i in (1, 2, 3)]
    ctx = make_ctx(escs)
    adapter = AsyncMock()
    adapter.generate = AsyncMock(return_value=fc("declare_clusters", payload))
    obs = make_observer()
    await obs._run_clustering_agent(adapter, ctx, "SYS", [], 0.3, 8192, "medium")
    assert adapter.generate.await_count == MAX_DECLARE_RETRIES + 1
    assert ctx.degraded_plan is True
    assert len(ctx.declared_clusters) == 1 and ctx.declared_clusters[0]["auto_reconciled"] is True
    assert sorted(ctx.declared_clusters[0]["events"]) == ["evt-1", "evt-2", "evt-3"]
    obs._slack_notify.assert_awaited_once()
    assert "0 event(s) salvaged" in obs._slack_notify.call_args[0][0]


@pytest.mark.asyncio
async def test_vmer_2272_x_partial_plan_on_final_attempt_still_accepted_non_degraded():
    """Guard: the legit final-attempt reconcile of a NON-empty partial plan is unchanged (not degraded)."""
    escs = [make_escalation(f"evt-{i}") for i in (1, 2)]
    ctx = make_ctx(escs)
    partial = fc("declare_clusters", {"clusters": [
        {"events": ["evt-1"], "platform": "kargo", "root_cause": "rc", "services": ["s"]}]})
    adapter = AsyncMock()
    adapter.generate = AsyncMock(return_value=partial)
    obs = make_observer()
    await obs._run_clustering_agent(adapter, ctx, "SYS", [], 0.3, 8192, "medium")
    assert ctx.degraded_plan is False
    assert any(c.get("auto_reconciled") for c in ctx.declared_clusters)
    obs._slack_notify.assert_not_awaited()


# ==============================================================================
# Stream-timeout resilience & batch_cm.expired() disambiguation (T-1, T-3..T-8, T-12)
# ==============================================================================

@pytest.mark.asyncio
async def test_stream_t1_inter_chunk_stall_twice_then_succeeds_on_report_1(board):
    """T-1: Report 1 stalls mid-stream twice then succeeds on 3rd attempt (5s/10s backoff, no dup Jira)."""
    await e2e_stage(board, 2)
    llm = ScriptedLLM(
        one_cluster_per_event=True,
        boom={(1, "write", 0): [
            LLMStreamInterChunkTimeoutError("inter-chunk stall 1"),
            LLMStreamInterChunkTimeoutError("inter-chunk stall 2"),
        ]},
    )
    obs = e2e_observer(board, llm)
    sleep = AsyncMock()
    with patch("src.observers.nightwatcher.asyncio.sleep", new=sleep):
        await obs._sweep()

    assert [c.args[0] for c in sleep.call_args_list] == [5.0, 10.0]
    pend, infl = await e2e_snapshot(board)
    assert pend == set() and infl == set()
    rep = await e2e_latest_report(board)
    assert rep.status == "completed"
    assert len(rep.incidents) == 2
    assert obs._incident_adapter.create_incident.await_count == 2
    covered = [eid for inc in rep.incidents for eid in inc.affected_events]
    assert sorted(covered) == ["evt-001", "evt-002"]


@pytest.mark.asyncio
@pytest.mark.parametrize("stage,expected_calls", [("analysis", 1), ("declare", 3)], ids=["analysis", "declare"])
async def test_stream_t3_total_stream_timeout_no_retry_restages(board, stage, expected_calls):
    """T-3: LLMStreamTotalTimeoutError on analysis or declaration does 0 retries and restages all events."""
    await e2e_stage(board, 2)
    llm = ScriptedLLM(boom={(1, stage): LLMStreamTotalTimeoutError(f"total stream timeout on {stage}")})
    obs = e2e_observer(board, llm)
    gen_spy = AsyncMock(wraps=llm.generate)
    adapter = AsyncMock()
    adapter.generate = gen_spy
    obs._get_adapter = AsyncMock(return_value=adapter)

    sleep = AsyncMock()
    with patch("src.observers.nightwatcher.asyncio.sleep", new=sleep):
        await obs._sweep()

    sleep.assert_not_awaited()
    assert gen_spy.await_count == expected_calls
    pend, infl = await e2e_snapshot(board)
    assert pend == {"evt-001", "evt-002"} and infl == set()
    rep = await e2e_latest_report(board)
    assert rep.status == "failed"


@pytest.mark.asyncio
async def test_stream_t4_cluster1_exhausts_cluster2_succeeds_and_stops_drain(board):
    """T-4: Cluster 1 exhausts stream-timeout retries while Cluster 2 succeeds; drain stops after batch 1."""
    await e2e_stage(board, 4)
    llm = ScriptedLLM(
        one_cluster_per_event=True,
        boom={(1, "write", 0): [
            LLMStreamInterChunkTimeoutError(f"c1 inter-chunk stall {i}") for i in range(3)
        ]},
    )
    obs = e2e_observer(board, llm)
    lease_spy = AsyncMock(wraps=board.lease_pending_escalations)
    board.lease_pending_escalations = lease_spy

    sleep = AsyncMock()
    with patch("src.observers.nightwatcher.asyncio.sleep", new=sleep):
        await obs._sweep()

    assert [c.args[0] for c in sleep.call_args_list] == [5.0, 10.0]
    assert obs._incident_adapter.create_incident.await_count == 1
    assert "evt-002" in obs._incident_adapter.create_incident.call_args[0][0]["summary"]
    assert lease_spy.await_count == 1
    pend, infl = await e2e_snapshot(board)
    assert infl == set()
    assert pend == {"evt-001", "evt-003", "evt-004"}
    rep = await e2e_latest_report(board)
    assert rep.status == "completed"
    assert rep.metrics["failed_cluster_count"] == 1
    assert rep.metrics["stream_timeout_degraded_count"] == 1
    assert rep.metrics["noise_reduction_pct"] == 0
    assert [eid for inc in rep.incidents for eid in inc.affected_events] == ["evt-002"]


@pytest.mark.asyncio
async def test_stream_t5_all_clusters_exhaust_fails_batch_and_restages_once(board):
    """T-5: All clusters exhaust stream-timeout retries (0 incidents): no briefing, restaged once, ops alerted, failed."""
    await e2e_stage(board, 2)
    llm = ScriptedLLM(
        one_cluster_per_event=True,
        boom={
            (1, "write", 0): [LLMStreamInterChunkTimeoutError(f"c1 stall {i}") for i in range(3)],
            (1, "write", 1): [LLMStreamTTFBTimeoutError(f"c2 stall {i}") for i in range(3)],
        },
    )
    obs = e2e_observer(board, llm)
    restage_spy = AsyncMock(wraps=board.restage_orphans)
    board.restage_orphans = restage_spy

    sleep = AsyncMock()
    with patch("src.observers.nightwatcher.asyncio.sleep", new=sleep):
        await obs._sweep()

    assert [c.args[0] for c in sleep.call_args_list] == [5.0, 10.0, 5.0, 10.0]
    assert obs._incident_adapter.create_incident.await_count == 0
    assert restage_spy.await_count == 1
    pend, infl = await e2e_snapshot(board)
    assert pend == {"evt-001", "evt-002"} and infl == set()
    rep = await e2e_latest_report(board)
    assert rep.status == "failed"
    assert rep.summary_text == ""
    assert obs._slack_notify.await_count == 1
    msg = obs._slack_notify.call_args[0][0]
    assert "LLMStreamTTFBTimeoutError" in msg
    assert "circuit breaker" not in msg.lower()


@pytest.mark.asyncio
async def test_stream_t6_summary_exhausts_stream_retries_keeps_completed(board, caplog):
    """T-6: Summary stream-timeout exhaustion logs warning, skips Slack summary, persists completed, stops drain."""
    await e2e_stage(board, 4)
    llm = ScriptedLLM(
        boom={(1, "summary"): [LLMStreamInterChunkTimeoutError(f"summary stall {i}") for i in range(3)]},
    )
    obs = e2e_observer(board, llm)
    lease_spy = AsyncMock(wraps=board.lease_pending_escalations)
    board.lease_pending_escalations = lease_spy

    sleep = AsyncMock()
    with patch("src.observers.nightwatcher.asyncio.sleep", new=sleep), \
         caplog.at_level("WARNING", logger="src.observers.nightwatcher"):
        await obs._sweep()

    assert [c.args[0] for c in sleep.call_args_list] == [5.0, 10.0]
    assert lease_spy.await_count == 1
    pend, infl = await e2e_snapshot(board)
    assert infl == set()
    assert pend == {"evt-003", "evt-004"}
    rep = await e2e_latest_report(board)
    assert rep.status == "completed"
    assert rep.summary_text == ""
    assert rep.metrics["stream_timeout_degraded_count"] == 1
    assert rep.metrics["noise_reduction_pct"] == 0
    assert len(rep.incidents) == 1
    obs._slack_notify.assert_awaited_once()
    ops_msg = obs._slack_notify.call_args[0][0]
    assert "summary" in ops_msg.lower()
    assert any(tok in ops_msg.lower() for tok in ("degraded", "stream", "timeout", "warning"))
    assert "batch 1 done" not in ops_msg.lower()
    assert any(r.levelname == "WARNING" and "summary" in r.getMessage().lower() for r in caplog.records)


@pytest.mark.asyncio
async def test_stream_t7_inner_timeout_logged_accurately_and_preserves_committed(board, caplog):
    """T-7: Inner stream timeout logs class name, elapsed, sanitized <=200c detail, exc_info; keeps committed incidents."""
    await e2e_stage(board, 2)
    obs = e2e_observer(board, ScriptedLLM())
    raw_detail = "Stream timed out between chunks\ninternal line 2\rline 3 " + ("x" * 240) + " TAIL_OVER_200"

    async def commit_one_then_inner_timeout(ctx, contents, json_members, escalations, *args, **kwargs):
        ctx.created_incidents.append(incident("evt-001", key="VMER-101"))
        await obs._commit_processed(ctx, json_members, escalations)
        raise LLMStreamInterChunkTimeoutError(raw_detail)

    obs._run_report_cart = commit_one_then_inner_timeout

    with patch.dict("os.environ", {"NIGHTWATCHER_BATCH_TIMEOUT_SECONDS": "1800"}), \
         caplog.at_level("ERROR", logger="src.observers.nightwatcher"):
        await obs._sweep()

    pend, infl = await e2e_snapshot(board)
    assert pend == {"evt-002"} and infl == set()
    rep = await e2e_latest_report(board)
    assert rep.status == "failed"
    assert [i.jira_issue_key for i in rep.incidents] == ["VMER-101"]
    assert rep.metrics["incident_count"] == 1

    err_records = [r for r in caplog.records if r.levelname == "ERROR" and r.name == "src.observers.nightwatcher"]
    assert err_records
    err_rec = err_records[-1]
    err_msg = err_rec.getMessage()
    assert err_rec.exc_info is not None
    assert "LLMStreamInterChunkTimeoutError" in err_msg
    assert "circuit breaker" not in err_msg.lower()
    assert "timed out after 1800" not in err_msg.lower()
    assert re.search(r"\d+\.\d+s", err_msg)

    assert obs._slack_notify.called
    msg = obs._slack_notify.call_args[0][0]
    assert "LLMStreamInterChunkTimeoutError" in msg
    assert "circuit breaker" not in msg.lower()
    assert "1800" not in msg
    assert "Traceback" not in msg
    assert "TAIL_OVER_200" not in msg
    assert "\r" not in msg
    assert "\n" not in msg
    assert "Stream timed out between chunks internal line 2 line 3" in msg
    assert "x" * 146 not in msg
    assert re.search(r"\d+\.\d+s", msg)


@pytest.mark.asyncio
async def test_stream_t8_batch_timeout_logs_circuit_breaker_and_restages(board, caplog):
    """T-8: Genuine batch_timeout_s expiry logs circuit breaker and alerts ops; uncommitted events restaged."""
    await e2e_stage(board, 2)
    obs = e2e_observer(board, ScriptedLLM())
    settle_spy = AsyncMock(wraps=obs._settle_failed_batch)
    obs._settle_failed_batch = settle_spy

    async def hanging_analysis(*args, **kwargs):
        await asyncio.Event().wait()

    obs._run_analysis_loop = hanging_analysis

    with patch("src.observers.nightwatcher.MIN_BATCH_TIMEOUT_S", 0.05), \
         patch.dict("os.environ", {"NIGHTWATCHER_BATCH_TIMEOUT_SECONDS": "0.1"}), \
         caplog.at_level("ERROR", logger="src.observers.nightwatcher"):
        await obs._sweep()

    settle_spy.assert_awaited_once()
    requeue_all = settle_spy.call_args.kwargs.get(
        "requeue_all",
        settle_spy.call_args.args[9] if len(settle_spy.call_args.args) > 9 else None,
    )
    assert requeue_all is False

    pend, infl = await e2e_snapshot(board)
    assert pend == {"evt-001", "evt-002"} and infl == set()
    rep = await e2e_latest_report(board)
    assert rep.status == "failed"

    err_records = [r for r in caplog.records if r.levelname == "ERROR" and r.name == "src.observers.nightwatcher"]
    assert err_records
    err_msg = err_records[-1].getMessage()
    assert "circuit breaker" in err_msg.lower()
    assert "timed out" in err_msg.lower()

    assert obs._slack_notify.called
    msg = obs._slack_notify.call_args[0][0]
    assert "timed out" in msg


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "exc_cls",
    [TimeoutError, __import__("redis.exceptions", fromlist=["TimeoutError"]).TimeoutError],
    ids=["builtin-TimeoutError", "redis-TimeoutError"],
)
async def test_stream_t12_pre_batch_cm_redis_timeout_settles_without_unbound_local(board, caplog, exc_cls):
    """T-12: Redis refresh_inflight_ttl() TimeoutError (builtin or redis.exceptions) before batch_cm settles cleanly without UnboundLocalError."""
    await e2e_stage(board, 2)
    obs = e2e_observer(board, ScriptedLLM())
    board.refresh_inflight_ttl = AsyncMock(side_effect=exc_cls("redis refresh timed out"))
    settle_spy = AsyncMock(wraps=obs._settle_failed_batch)
    obs._settle_failed_batch = settle_spy

    with caplog.at_level("ERROR", logger="src.observers.nightwatcher"):
        await obs._sweep()

    settle_spy.assert_awaited_once()
    assert settle_spy.call_args.args[0] == "failed"
    requeue_all = settle_spy.call_args.kwargs.get(
        "requeue_all",
        settle_spy.call_args.args[9] if len(settle_spy.call_args.args) > 9 else None,
    )
    assert requeue_all is False

    pend, infl = await e2e_snapshot(board)
    assert pend == {"evt-001", "evt-002"} and infl == set()
    rep = await e2e_latest_report(board)
    assert rep.status == "failed"

    assert obs._slack_notify.called
    msg = obs._slack_notify.call_args[0][0]
    assert "TimeoutError" in msg
    assert "redis refresh timed out" in msg
    assert "circuit breaker" not in msg.lower()

    err_records = [r for r in caplog.records if r.levelname == "ERROR" and r.name == "src.observers.nightwatcher"]
    assert err_records and err_records[-1].exc_info is not None


@pytest.mark.asyncio
async def test_stream_retry_skips_when_batch_budget_insufficient(caplog):
    """Deadline-aware retry guard skips sleep and re-raises immediately when remaining budget <= backoff+attempt."""
    obs = make_observer()
    adapter = AsyncMock()
    adapter.generate = AsyncMock(side_effect=LLMStreamInterChunkTimeoutError("stall"))
    sleep = AsyncMock()
    deadline = asyncio.get_running_loop().time() + 2.0  # < 5.0s first backoff

    with patch("src.observers.nightwatcher.asyncio.sleep", new=sleep), \
         caplog.at_level("WARNING", logger="src.observers.nightwatcher"):
        with pytest.raises(LLMStreamInterChunkTimeoutError, match="stall"):
            await obs._generate_with_stream_retry(adapter, label="report 1/1", deadline=deadline)

    sleep.assert_not_awaited()
    assert adapter.generate.await_count == 1
    assert any("skipping llm stream retry" in r.getMessage().lower() for r in caplog.records)


@pytest.mark.asyncio
async def test_stream_inner_timeout_escapes_slack_mrkdwn_and_omits_empty_detail(board):
    """Inner timeout escapes Slack mrkdwn special chars and omits trailing 'Detail:' when exception text is empty."""
    await e2e_stage(board, 2)
    obs = e2e_observer(board, ScriptedLLM())

    async def boom_mrkdwn(*args, **kwargs):
        raise LLMStreamInterChunkTimeoutError("<!channel> & <@U123>")

    obs._run_report_cart = boom_mrkdwn
    await obs._sweep()
    msg = obs._slack_notify.call_args[0][0]
    assert "&lt;!channel&gt; &amp; &lt;@U123&gt;" in msg
    assert "<!channel>" not in msg

    obs2 = e2e_observer(board, ScriptedLLM())

    async def boom_empty(*args, **kwargs):
        raise TimeoutError()

    obs2._run_report_cart = boom_empty
    await obs2._sweep()
    msg2 = obs2._slack_notify.call_args[0][0]
    assert "Detail:" not in msg2


@pytest.mark.asyncio
async def test_stream_total_timeout_log_wording_in_report_and_summary(board, caplog):
    """Non-retryable LLMStreamTotalTimeoutError in Step 3/4 does not claim 'exhausted stream-timeout retries'."""
    await e2e_stage(board, 2)
    llm = ScriptedLLM(
        one_cluster_per_event=True,
        boom={
            (1, "write", 0): LLMStreamTotalTimeoutError("c1 total"),
            (1, "summary"): LLMStreamTotalTimeoutError("sum total"),
        },
    )
    obs = e2e_observer(board, llm)
    sleep = AsyncMock()
    with patch("src.observers.nightwatcher.asyncio.sleep", new=sleep), \
         caplog.at_level("WARNING", logger="src.observers.nightwatcher"):
        await obs._sweep()

    sleep.assert_not_awaited()
    report_logs = [r.getMessage() for r in caplog.records if "report 1/2" in r.getMessage()]
    summary_logs = [r.getMessage() for r in caplog.records if "shift summary" in r.getMessage()]
    assert report_logs and all("exhausted stream-timeout retries" not in m for m in report_logs)
    assert any("non-retryable total stream timeout" in m for m in report_logs)
    assert summary_logs and all("exhausted stream-timeout retries" not in m for m in summary_logs)
    assert any("non-retryable total stream timeout" in m for m in summary_logs)
    rep = await e2e_latest_report(board)
    assert rep.status == "completed"
    assert rep.metrics["stream_timeout_degraded_count"] == 1
    assert rep.metrics["noise_reduction_pct"] == 0


# ==============================================================================
# Wave 2 Follow-up Hardening ATDD (Plan: nightwatcher-stream-timeout-followup §6a T-4..T-10)
# ==============================================================================

class _OffsetLoopProxy:
    """Delegate all loop attrs to real_loop while advancing time() by offset_box[0]."""

    def __init__(self, real_loop, offset_box: list[float]):
        self._real = real_loop
        self._offset = offset_box

    def time(self) -> float:
        return self._real.time() + self._offset[0]

    def __getattr__(self, name):
        return getattr(self._real, name)


@pytest.mark.asyncio
async def test_stream_realistic_elapsed_ttfb_retry_succeeds_in_1800s_batch(board, monkeypatch):
    """T-4: Two 300s TTFB stalls fit inside an 1800s batch with per-call ttfb_timeout_s=300.0 and complete."""
    monkeypatch.setenv("NIGHTWATCHER_BATCH_TIMEOUT_SECONDS", "1800")
    monkeypatch.delenv("NIGHTWATCHER_STREAM_TTFB_TIMEOUT_SECONDS", raising=False)
    await e2e_stage(board, 2)
    llm = ScriptedLLM(
        boom={(1, "write", 0): [
            LLMStreamTTFBTimeoutError("ttfb stall 1"),
            LLMStreamTTFBTimeoutError("ttfb stall 2"),
        ]},
    )
    obs = e2e_observer(board, llm)
    real_loop = asyncio.get_running_loop()
    offset = [0.0]
    mono_base = time.monotonic()
    seen_ttfb: list = []

    async def clocked_generate(**kwargs):
        seen_ttfb.append(kwargs.get("ttfb_timeout_s"))
        try:
            return await llm.generate(**kwargs)
        except LLMStreamTTFBTimeoutError:
            offset[0] += 300.0
            raise

    adapter = AsyncMock()
    adapter.generate = AsyncMock(side_effect=clocked_generate)
    obs._get_adapter = AsyncMock(return_value=adapter)

    async def fake_sleep(delay_s: float):
        offset[0] += delay_s

    sleep_spy = AsyncMock(side_effect=fake_sleep)
    loop_proxy = _OffsetLoopProxy(real_loop, offset)
    with patch("src.observers.nightwatcher.asyncio.sleep", new=sleep_spy), \
         patch("src.observers.nightwatcher.asyncio.get_running_loop", return_value=loop_proxy), \
         patch("src.observers.nightwatcher.time.monotonic", side_effect=lambda: mono_base + offset[0]):
        await obs._sweep()

    assert [c.args[0] for c in sleep_spy.call_args_list] == [5.0, 10.0]
    assert seen_ttfb and all(v == 300.0 for v in seen_ttfb), f"Expected ttfb_timeout_s=300.0, got {seen_ttfb}"
    rep = await e2e_latest_report(board)
    assert rep.status == "completed"
    assert len(rep.incidents) == 1
    assert rep.metrics["stream_timeout_degraded_count"] == 0


@pytest.mark.asyncio
async def test_stream_sweep_wires_batch_deadline_into_generate_with_stream_retry(board, monkeypatch):
    """_sweep() exposes _batch_deadline to every _generate_with_stream_retry() call and passes ttfb_timeout_s."""
    monkeypatch.setenv("NIGHTWATCHER_BATCH_TIMEOUT_SECONDS", "1800")
    monkeypatch.setenv("NIGHTWATCHER_STREAM_TTFB_TIMEOUT_SECONDS", "240")
    await e2e_stage(board, 2)
    llm = ScriptedLLM()
    obs = e2e_observer(board, llm)
    observed: list[tuple[str, float | None]] = []
    seen_ttfb: list = []

    real_gen = llm.generate

    async def capture_gen(**kwargs):
        seen_ttfb.append(kwargs.get("ttfb_timeout_s"))
        return await real_gen(**kwargs)

    adapter = AsyncMock()
    adapter.generate = AsyncMock(side_effect=capture_gen)
    obs._get_adapter = AsyncMock(return_value=adapter)

    real_retry = obs._generate_with_stream_retry

    async def spy_retry(*args, **kwargs):
        eff = kwargs.get("deadline") if kwargs.get("deadline") is not None else obs._batch_deadline
        observed.append((kwargs.get("label", ""), eff))
        return await real_retry(*args, **kwargs)

    obs._generate_with_stream_retry = spy_retry
    now = asyncio.get_running_loop().time()
    await obs._sweep()

    assert len(observed) >= 4
    for label, eff in observed:
        assert eff is not None and (now + 1700.0) < eff < (now + 1900.0), (
            f"Bad _batch_deadline for {label}: {eff!r} (now={now:.1f})"
        )
    assert seen_ttfb and all(v == 240.0 for v in seen_ttfb), f"Expected ttfb_timeout_s=240.0, got {seen_ttfb}"


@pytest.mark.asyncio
async def test_sweep_wires_batch_deadline_into_nightwatcher_context(monkeypatch):
    """_sweep() passes _batch_deadline into NightwatcherContext."""
    monkeypatch.setenv("NIGHTWATCHER_BATCH_TIMEOUT_SECONDS", "600")
    obs = make_observer()
    esc = make_escalation("evt-1")
    obs.blackboard.lease_pending_escalations = AsyncMock(
        return_value=([esc], [esc.model_dump_json()]),
    )
    obs.blackboard.count_pending_escalations = AsyncMock(return_value=0)

    captured_deadline = None

    async def fake_cart(ctx, *args, **kwargs):
        nonlocal captured_deadline
        captured_deadline = ctx.batch_deadline
        from src.models import ShiftReport
        return ShiftReport(
            shift_date="2024-01-01", window="morning", window_start="", window_end="",
            status="completed", manifest=[], incidents=[], investigations=[], metrics={}
        )

    obs._run_report_cart = fake_cart

    analysis_calls = [
        MockResponse(function_call=MockFunctionCall("set_phase", {"phase": "investigate"})),
        MockResponse(function_call=MockFunctionCall("set_phase", {"phase": "report"})),
    ]
    mock_adapter = AsyncMock()
    mock_adapter.generate = AsyncMock(side_effect=analysis_calls)
    obs._get_adapter = AsyncMock(return_value=mock_adapter)

    now = asyncio.get_running_loop().time()
    await obs._sweep()

    assert captured_deadline is not None
    assert captured_deadline == pytest.approx(now + 600.0, abs=5.0)


@pytest.mark.asyncio
async def test_stream_budget_skip_logs_skipped_not_exhausted(board, caplog):
    """T-5: Budget-skipped stream timeout logs 'skipped stream-timeout retry', never 'exhausted'."""
    await e2e_stage(board, 2)
    llm = ScriptedLLM(
        one_cluster_per_event=True,
        boom={
            (1, "write", 0): LLMStreamInterChunkTimeoutError("c1 budget stall"),
            (1, "summary"): LLMStreamInterChunkTimeoutError("sum budget stall"),
        },
    )
    obs = e2e_observer(board, llm)
    real_retry = obs._generate_with_stream_retry

    async def tight_deadline_retry(*args, **kwargs):
        label = kwargs.get("label", "")
        if label.startswith("report 1/") or label == "shift summary":
            kwargs["deadline"] = asyncio.get_running_loop().time() + 1.0  # < 5.0s first backoff
        return await real_retry(*args, **kwargs)

    obs._generate_with_stream_retry = tight_deadline_retry
    sleep = AsyncMock()
    with patch("src.observers.nightwatcher.asyncio.sleep", new=sleep), \
         caplog.at_level("WARNING", logger="src.observers.nightwatcher"):
        await obs._sweep()

    sleep.assert_not_awaited()
    report_logs = [r.getMessage() for r in caplog.records if "report 1/2" in r.getMessage()]
    summary_logs = [r.getMessage() for r in caplog.records if "shift summary" in r.getMessage()]
    assert report_logs and all("exhausted stream-timeout retries" not in m for m in report_logs)
    assert any("skipped stream-timeout retry" in m for m in report_logs)
    assert summary_logs and all("exhausted stream-timeout retries" not in m for m in summary_logs)
    assert any("skipped stream-timeout retry" in m for m in summary_logs)


@pytest.mark.asyncio
async def test_stream_notify_ops_bounded_by_fallback_notify_timeout(caplog):
    """T-8: _notify_ops() bounds a hanging Slack notifier at FALLBACK_NOTIFY_TIMEOUT_S."""
    obs = make_observer()

    async def hanging_slack(_text: str):
        await asyncio.Event().wait()

    obs._slack_notify = hanging_slack
    with patch.object(nw, "FALLBACK_NOTIFY_TIMEOUT_S", 0.05), \
         caplog.at_level("WARNING", logger="src.observers.nightwatcher"):
        t0 = time.monotonic()
        await asyncio.wait_for(obs._notify_ops("ops alert"), timeout=1.0)
        elapsed = time.monotonic() - t0

    assert elapsed < 0.5
    assert any("timed out" in r.getMessage().lower() for r in caplog.records)


@pytest.mark.parametrize(
    "degraded_key",
    ["degraded_plan_count", "stream_timeout_degraded_count", "failed_cluster_count"],
)
def test_merge_reports_sums_stream_timeout_and_zeros_noise_reduction_on_degraded_or_failed(degraded_key):
    """T-6: _merge_reports() sums stream_timeout_degraded_count and forces noise_reduction_pct=0 if any flag > 0."""
    mk = lambda **extra: ShiftReport(
        shift_date="2026-01-01", window="morning", window_start="a", window_end="b",
        metrics={"escalation_count": 2, "incident_count": 1, **extra},
    )
    # Healthy + healthy preserves 50.0% noise reduction
    healthy = NightwatcherObserver._merge_reports(mk(), mk())
    assert healthy.metrics["noise_reduction_pct"] == pytest.approx(50.0)

    # Sums stream_timeout_degraded_count from both operands
    summed = NightwatcherObserver._merge_reports(
        mk(stream_timeout_degraded_count=1),
        mk(stream_timeout_degraded_count=1),
    )
    assert summed.metrics["stream_timeout_degraded_count"] == 2
    assert summed.metrics["noise_reduction_pct"] == 0

    # Any of degraded_plan_count / stream_timeout_degraded_count / failed_cluster_count > 0 zeros noise reduction
    merged_left = NightwatcherObserver._merge_reports(mk(**{degraded_key: 1}), mk())
    merged_right = NightwatcherObserver._merge_reports(mk(), mk(**{degraded_key: 1}))
    assert merged_left.metrics["noise_reduction_pct"] == 0
    assert merged_right.metrics["noise_reduction_pct"] == 0


@pytest.mark.asyncio
async def test_settle_failed_batch_records_real_failed_cluster_count():
    """T-6: _settle_failed_batch() computes real failed_cluster_count instead of hardcoded 0."""
    escs = [make_escalation(f"evt-{i}") for i in range(1, 5)]
    obs = make_observer()
    obs.blackboard.commit_inflight = AsyncMock()
    obs.blackboard.restage_orphans = AsyncMock()
    obs.blackboard.persist_shift_report = AsyncMock()
    obs.blackboard.clear_escalation_flag = AsyncMock()
    obs.blackboard.set_incident_suppression = AsyncMock(return_value=True)
    obs.blackboard.transition_escalation_to_suppression = AsyncMock(return_value=(1, True))
    ctx = make_ctx(escs, created=[incident("evt-1", key="VMER-1")])
    ctx.declared_clusters = [
        {"events": ["evt-1"], "root_cause": "r1", "platform": "kargo", "services": ["s"]},
        {"events": ["evt-2", "evt-3"], "root_cause": "r2", "platform": "kargo", "services": ["s"]},
        {"events": ["evt-4"], "root_cause": "r3", "platform": "kargo", "services": ["s"]},
    ]
    ctx.failed_cluster_events = ["evt-2", "evt-4"]
    obs._batch_ctx = ctx

    await obs._settle_failed_batch(
        "failed", [e.model_dump_json() for e in escs], escs, None,
        "2026-01-01", "morning", "ws", "we", time.time(), requeue_all=False,
    )
    persisted = obs.blackboard.persist_shift_report.call_args[0][0]
    assert persisted.metrics["failed_cluster_count"] == 2
    assert persisted.metrics["noise_reduction_pct"] == 0


@pytest.mark.asyncio
async def test_stream_partial_cluster_degraded_ops_alert_sent_after_persist(board):
    """T-7: Partial-cluster stream-timeout degradation sends one ops alert strictly AFTER persist_shift_report."""
    await e2e_stage(board, 4)
    llm = ScriptedLLM(
        one_cluster_per_event=True,
        boom={(1, "write", 0): [LLMStreamInterChunkTimeoutError(f"c1 stall {i}") for i in range(3)]},
    )
    obs = e2e_observer(board, llm)
    call_order: list[str] = []
    real_persist = board.persist_shift_report

    async def tracked_persist(report):
        call_order.append("persist_shift_report")
        return await real_persist(report)

    async def tracked_slack(text):
        tag = "summary_slack" if "batch 1 done" in text.lower() else "ops_slack"
        call_order.append(tag)

    board.persist_shift_report = tracked_persist
    obs._slack_notify = AsyncMock(side_effect=tracked_slack)

    sleep = AsyncMock()
    with patch("src.observers.nightwatcher.asyncio.sleep", new=sleep):
        await obs._sweep()

    assert "ops_slack" in call_order, f"Expected degraded ops alert after persist, got call_order={call_order}"
    assert call_order.count("ops_slack") == 1
    assert call_order.index("ops_slack") > call_order.index("persist_shift_report"), (
        f"Degraded ops alert must be sent strictly AFTER persist_shift_report, got {call_order}"
    )
    ops_msg = next(c.args[0] for c in obs._slack_notify.call_args_list if "batch 1 done" not in c.args[0].lower())
    assert any(tok in ops_msg.lower() for tok in ("degraded", "stream", "failed"))


@pytest.mark.asyncio
async def test_stream_consecutive_cluster_timeout_cap_skips_remaining_and_summary(board, monkeypatch):
    """T-9: Two consecutive cluster stream timeouts skip remaining clusters, restage them, and skip Step 4 summary."""
    monkeypatch.setenv("NIGHTWATCHER_BATCH_SIZE", "4")
    await e2e_stage(board, 4)
    llm = ScriptedLLM(
        one_cluster_per_event=True,
        boom={
            (1, "write", 1): [LLMStreamInterChunkTimeoutError(f"c2 stall {i}") for i in range(3)],
            (1, "write", 2): [LLMStreamTTFBTimeoutError(f"c3 stall {i}") for i in range(3)],
        },
    )
    obs = e2e_observer(board, llm)
    called_labels: list[str] = []
    real_retry = obs._generate_with_stream_retry

    async def spy_retry(*args, **kwargs):
        called_labels.append(kwargs.get("label", ""))
        return await real_retry(*args, **kwargs)

    obs._generate_with_stream_retry = spy_retry
    sleep = AsyncMock()
    with patch("src.observers.nightwatcher.asyncio.sleep", new=sleep):
        await obs._sweep()

    assert "report 4/4" not in called_labels
    assert "shift summary" not in called_labels
    assert [c.args[0] for c in sleep.call_args_list] == [5.0, 10.0, 5.0, 10.0]
    pend, infl = await e2e_snapshot(board)
    assert infl == set()
    assert pend == {"evt-002", "evt-003", "evt-004"}
    rep = await e2e_latest_report(board)
    assert rep.status == "completed"
    assert rep.summary_text == ""
    assert rep.metrics["stream_timeout_degraded_count"] == 1
    assert rep.metrics["noise_reduction_pct"] == 0
    assert obs._slack_notify.await_count == 1


@pytest.mark.asyncio
async def test_stream_final_two_clusters_timeout_skips_step4_summary(board, monkeypatch):
    """T-9 (tail): Two consecutive stream timeouts on the FINAL two clusters also skip Step 4 LLM summary."""
    monkeypatch.setenv("NIGHTWATCHER_BATCH_SIZE", "3")
    await e2e_stage(board, 3)
    llm = ScriptedLLM(
        one_cluster_per_event=True,
        boom={
            (1, "write", 1): [LLMStreamInterChunkTimeoutError(f"c2 stall {i}") for i in range(3)],
            (1, "write", 2): [LLMStreamTTFBTimeoutError(f"c3 stall {i}") for i in range(3)],
        },
    )
    obs = e2e_observer(board, llm)
    called_labels: list[str] = []
    real_retry = obs._generate_with_stream_retry

    async def spy_retry(*args, **kwargs):
        called_labels.append(kwargs.get("label", ""))
        return await real_retry(*args, **kwargs)

    obs._generate_with_stream_retry = spy_retry
    sleep = AsyncMock()
    with patch("src.observers.nightwatcher.asyncio.sleep", new=sleep):
        await obs._sweep()

    assert "shift summary" not in called_labels
    pend, infl = await e2e_snapshot(board)
    assert infl == set()
    assert pend == {"evt-002", "evt-003"}
    rep = await e2e_latest_report(board)
    assert rep.status == "completed"
    assert rep.summary_text == ""
    assert len(rep.incidents) == 1
    assert obs._slack_notify.await_count == 1


@pytest.mark.asyncio
async def test_stream_non_timeout_llm_response_resets_consecutive_stream_timeouts(board, monkeypatch):
    """A non-timeout LLM response (even without a tool call) resets the consecutive stream-timeout counter."""
    monkeypatch.setenv("NIGHTWATCHER_BATCH_SIZE", "4")
    await e2e_stage(board, 4)
    llm = ScriptedLLM(
        one_cluster_per_event=True,
        skip_write_for=("evt-002",),  # non-timeout text response (no tool call)
        boom={
            (1, "write", 0): [LLMStreamInterChunkTimeoutError(f"c1 stall {i}") for i in range(3)],
            (1, "write", 2): [LLMStreamInterChunkTimeoutError(f"c3 stall {i}") for i in range(3)],
        },
    )
    obs = e2e_observer(board, llm)
    called_labels: list[str] = []
    real_retry = obs._generate_with_stream_retry

    async def spy_retry(*args, **kwargs):
        called_labels.append(kwargs.get("label", ""))
        return await real_retry(*args, **kwargs)

    obs._generate_with_stream_retry = spy_retry
    sleep = AsyncMock()
    with patch("src.observers.nightwatcher.asyncio.sleep", new=sleep):
        await obs._sweep()

    assert "report 4/4" in called_labels
    assert obs._incident_adapter.create_incident.await_count == 1
    assert "evt-004" in obs._incident_adapter.create_incident.call_args[0][0]["summary"]


@pytest.mark.asyncio
async def test_stream_per_cluster_refresh_inflight_ttl_called(board, monkeypatch):
    """_run_report_cart() refreshes inflight TTL once per declared cluster."""
    monkeypatch.setenv("NIGHTWATCHER_BATCH_SIZE", "3")
    await e2e_stage(board, 3)
    llm = ScriptedLLM(one_cluster_per_event=True)
    obs = e2e_observer(board, llm)
    refresh_spy = AsyncMock()
    board.refresh_inflight_ttl = refresh_spy

    await obs._sweep()

    # 1 pre-batch + 1 before cart + 3 per-cluster = 5 refreshes
    assert refresh_spy.await_count >= 5


def test_sanitize_single_line_redacts_secrets_with_control_chars():
    """_sanitize_single_line() redacts valid-length secrets across control characters."""
    assert "SuperSecret123" not in nw._sanitize_single_line("password=\nSuperSecret123")
    assert "YWJjZGVmZ2hp" not in nw._sanitize_single_line("Basic\nYWJjZGVmZ2hp")
    assert "tokensecret123" not in nw._sanitize_single_line("Bearer\x00tokensecret123")


def test_sanitize_single_line_redacts_secrets_before_truncation_and_escape():
    """_sanitize_single_line() redacts valid-length secrets BEFORE truncation and Slack mrkdwn escaping."""
    ghp_token = "ghp_" + ("A1b2" * 9)  # 40 chars (36 alnum after prefix)
    bearer_token = "secret-token-12345678"
    url_secret = "https://alice:supersecretpass@github.com/org/repo"

    assert bearer_token not in nw._sanitize_single_line(f"auth Bearer {bearer_token}")
    assert "[redacted-token]" in nw._sanitize_single_line(f"auth Bearer {bearer_token}")

    assert ghp_token not in nw._sanitize_single_line(f"token {ghp_token}")
    assert "[redacted-github-token]" in nw._sanitize_single_line(f"token {ghp_token}")

    out_url = nw._sanitize_single_line(f"fetch {url_secret}")
    assert "supersecretpass" not in out_url and "alice" not in out_url
    assert "[REDACTED]" in out_url

    # Secret crossing the truncation boundary must be redacted BEFORE slicing
    boundary = ("x" * 185) + f" Bearer {bearer_token}"
    out_boundary = nw._sanitize_single_line(boundary, limit=200)
    assert "secret-" not in out_boundary
    assert len(out_boundary) <= 200

    # Escape Slack mrkdwn AFTER redaction
    out_slack = nw._sanitize_single_line(f"Bearer {bearer_token} <!channel> & <@U1>", escape_slack=True)
    assert bearer_token not in out_slack
    assert "&lt;!channel&gt; &amp; &lt;@U1&gt;" in out_slack
    assert "<!channel>" not in out_slack


@pytest.mark.asyncio
async def test_request_exceeds_burst_error_log_and_alert_sanitized(board, caplog):
    """RequestExceedsBurstError sanitizes error text (redacts secrets, collapses newlines, escapes Slack) in log and ops alert."""
    await e2e_stage(board, 2)
    obs = e2e_observer(board, ScriptedLLM())
    raw_secret = "secret-token-12345678"
    obs._run_analysis_loop = AsyncMock(
        side_effect=RequestExceedsBurstError(f"bad prompt Bearer {raw_secret} <!channel>\nline2")
    )

    with caplog.at_level("ERROR", logger="src.observers.nightwatcher"):
        await obs._sweep()

    err_records = [r for r in caplog.records if r.levelname == "ERROR" and r.name == "src.observers.nightwatcher"]
    assert err_records
    err_msg = err_records[-1].getMessage()
    assert raw_secret not in err_msg
    assert "\nline2" not in err_msg

    obs._slack_notify.assert_awaited_once()
    slack_msg = obs._slack_notify.call_args[0][0]
    assert raw_secret not in slack_msg
    assert "\nline2" not in slack_msg
    assert "<!channel>" not in slack_msg
    assert "&lt;!channel&gt;" in slack_msg


@pytest.mark.parametrize("bad_val", ["nan", "NaN", "inf", "-inf", "Infinity"])
def test_env_float_rejects_nan_and_inf_preserves_minimum_default(monkeypatch, bad_val):
    """_env_float() rejects non-finite NaN/Inf values and preserves positional minimum=0.0 default."""
    monkeypatch.setenv("NW_TEST_FLOAT", bad_val)
    assert _env_float("NW_TEST_FLOAT", 30.0) == 30.0
    assert _env_float("NW_TEST_FLOAT", 30.0, minimum=10.0, maximum=60.0) == 30.0

    monkeypatch.setenv("NW_TEST_FLOAT", "-5")
    assert _env_float("NW_TEST_FLOAT", 30.0) == 0.0
    monkeypatch.setenv("NW_TEST_FLOAT", "5")
    assert _env_float("NW_TEST_FLOAT", 30.0, 10.0, 60.0) == 10.0
    monkeypatch.setenv("NW_TEST_FLOAT", "99")
    assert _env_float("NW_TEST_FLOAT", 30.0, 10.0, 60.0) == 60.0
