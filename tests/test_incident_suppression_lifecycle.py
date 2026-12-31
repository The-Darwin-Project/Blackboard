# tests/test_incident_suppression_lifecycle.py
# @ai-rules:
# 1. [Pattern]: 4-layer ATDD tests (Scenarios -> SuppressionDSL -> Drivers -> SUT) for PR-0
#    TTL-bounded incident suppression across Nightwatcher, Aligner, JenkinsObserver,
#    JiraIncidentAdapter, handle_close_event, and handle_lookup_service.
# 2. [Constraint]: Real fakeredis.aioredis.FakeRedis (with Lua, no decode_responses=True) for
#    Redis TTL/bytes/CAS fidelity; mocked httpx transport for Jira REST API; no real network/LLM.
# 3. [Constraint]: Red-first collection safety -- exercise only locked public methods and existing
#    handlers (no top-level imports of non-existent private helpers).
"""4-layer ATDD suite for PR-0 incident suppression lifecycle (T-1..T-10)."""
from __future__ import annotations

import asyncio
import logging
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import httpx
import pytest

from src.adapters.jira_incident import JiraIncidentAdapter, _closed_statuses
from src.agents.aligner import Aligner
from src.agents.handlers_lookup import handle_lookup_service
from src.agents.handlers_state import handle_close_event
from src.agents.jenkins_observer import JenkinsObserver
from src.models import (
    ConversationTurn,
    EventDocument,
    EventEvidence,
    EventInput,
    EventStatus,
    MessageStatus,
    Service,
    ShiftIncident,
    StagedEscalation,
)
from src.observers.nightwatcher import NightwatcherObserver
from src.observers.nightwatcher_tools import NightwatcherContext
from src.state.blackboard import BlackboardState


# =========================================================================
# Layer 3: Protocol Drivers / Adapters
# =========================================================================

class FakeRedisDriver:
    """Wraps a real BlackboardState backed by fakeredis (no decode_responses=True)."""

    def __init__(self) -> None:
        self.redis = fakeredis.aioredis.FakeRedis()
        self.bb = BlackboardState(self.redis)

    async def close(self) -> None:
        await self.redis.aclose()


class MockJiraTransportDriver:
    """Scripted httpx transport capturing requests, timeouts, and follow_redirects."""

    def __init__(self, handler=None) -> None:
        self.requests: list[tuple[str, dict]] = []
        self.client_kwargs: list[dict] = []
        self._handler = handler or (lambda key, req_no: (200, _open_issue_payload(key)))

    def make_client_patch(self):
        driver = self

        class _FakeAsyncClient:
            def __init__(self, **kwargs):
                driver.client_kwargs.append(kwargs)

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def get(self, url, headers=None, params=None, follow_redirects=None):
                if follow_redirects is not None:
                    assert follow_redirects is False
                key = url.rsplit("/", 1)[-1]
                driver.requests.append((url, dict(params or {})))
                status_code, body = driver._handler(key, len(driver.requests))
                if isinstance(body, Exception):
                    raise body
                req = httpx.Request("GET", url, params=params)
                if isinstance(body, (dict, list)):
                    return httpx.Response(status_code, json=body, request=req)
                return httpx.Response(status_code, text=str(body), request=req)

        return patch("src.adapters.jira_incident.httpx.AsyncClient", _FakeAsyncClient)


def _open_issue_payload(
    key: str,
    *,
    project_key: str = "VMER",
    status_name: str = "New",
    category_key: str = "new",
    labels: list[str] | None = None,
) -> dict:
    return {
        "key": key,
        "fields": {
            "project": {"key": project_key},
            "labels": ["darwin-incident"] if labels is None else labels,
            "status": {
                "name": status_name,
                "statusCategory": {"key": category_key},
            },
        },
    }


def _make_event(
    event_id: str = "evt-1",
    *,
    source: str = "aligner",
    service: str = "argocd/app-a",
    subject_type: str = "service",
    status: EventStatus = EventStatus.ACTIVE,
    conversation: list[ConversationTurn] | None = None,
    gitlab_context: dict | None = None,
    kargo_context: dict | None = None,
) -> EventDocument:
    return EventDocument(
        id=event_id,
        source=source,
        service=service,
        subject_type=subject_type,
        status=status,
        conversation=conversation or [],
        event=EventInput(
            reason="sync drift",
            evidence=EventEvidence(
                display_text="OutOfSync",
                source_type=source,
                gitlab_context=gitlab_context,
                kargo_context=kargo_context,
            ),
        ),
    )


class CloseHandlerDriver:
    """Drives handle_close_event with a spy order log and real BlackboardState."""

    def __init__(self, bb: BlackboardState, adapter=None) -> None:
        self.bb = bb
        self.adapter = adapter
        self.order: list[str] = []

    def make_ctx(self):
        driver = self
        ctx = AsyncMock()
        ctx.get_blackboard = MagicMock(return_value=driver.bb)
        ctx.get_incident_adapter = MagicMock(return_value=driver.adapter)
        ctx.append_and_broadcast = AsyncMock(return_value=1)
        ctx.next_turn_number = AsyncMock(return_value=2)

        async def _close(eid, summary):
            driver.order.append(f"close:{eid}")

        ctx.close_and_broadcast = AsyncMock(side_effect=_close)
        return ctx


def _make_job_result(job_name: str, result: str = "FAILURE", build_number: int = 10):
    from src.adapters.jenkins import JobResult

    return JobResult(
        job_name=job_name,
        result=result,
        build_number=build_number,
        url=f"https://jenkins.example/{job_name}/{build_number}/",
        timestamp=int(time.time() * 1000),
        color="red" if result == "FAILURE" else "blue",
    )


# =========================================================================
# Layer 2: Domain DSL
# =========================================================================

class SuppressionDSL:
    """Domain-level operations hiding Redis, Jira HTTP, and handler wiring."""

    def __init__(self, redis_driver: FakeRedisDriver) -> None:
        self.redis_driver = redis_driver
        self.bb = redis_driver.bb
        self.aligner = Aligner(self.bb)
        self.nw = NightwatcherObserver(
            blackboard=self.bb,
            registry=AsyncMock(),
            bridge=AsyncMock(),
            provisioner=AsyncMock(),
            incident_adapter=AsyncMock(),
            archivist=AsyncMock(),
            slack_notify=AsyncMock(),
        )

    async def file_or_extend_incident_via_nightwatcher(
        self, service: str, scope: str, issue_key: str,
        *, event_id: str = "evt-nw-1", summary: str = "argocd OutOfSync",
    ) -> None:
        esc = StagedEscalation(
            event_id=event_id, service=service, source="aligner",
            reason="sync_drift", summary=summary, scope=scope,
            platform="kargo", description="drift", staged_at=1000.0,
        )
        # Stage escalation flag first so Nightwatcher's atomic Lua transition commits suppression.
        await self.bb.set_escalation_flag(service, event_id, summary, scope=scope)
        await self.bb.stage_escalation(esc)
        raw = [esc.model_dump_json()]
        _, leased_raw = await self.bb.lease_pending_escalations(before_ts=1e12, limit=10)
        assert leased_raw
        inc = ShiftIncident(
            platform="kargo", summary=summary,
            affected_events=[event_id], jira_issue_key=issue_key,
        )
        ctx = NightwatcherContext(
            blackboard=self.bb, archivist=AsyncMock(), provisioner=AsyncMock(),
            registry=AsyncMock(), bridge=AsyncMock(), incident_adapter=AsyncMock(),
            slack_notify=AsyncMock(), manifest_services={service},
            manifest_ids={event_id}, escalations_by_id={event_id: esc},
            created_incidents=[inc],
        )
        await self.nw._commit_processed(ctx, raw, [esc])

    async def trigger_drift(self, service: str, scope: str) -> str:
        if scope == "sync":
            suppressed = await self.aligner._check_escalation_gate(service, "sync")
            return "suppressed_escalation" if suppressed else "created"
        return await self.aligner._trigger_architect(
            service, "argocd_health_degraded", "ArgoCD health: Degraded",
        )

    async def expire_suppression(self, service: str, scope: str) -> None:
        await self.redis_driver.redis.delete(f"darwin:escalation:incident:{scope}:{service}")

    async def recover(self, service: str, scope: str) -> None:
        self.aligner._notify_active_events = AsyncMock()
        if scope == "kargo":
            await self.aligner.handle_promotion_recovery(
                service=service, project="proj", stage="stage", promotion="p1",
            )
        else:
            await self.aligner.handle_recovery(service, "recovered", scope)

    async def lookup_service_event(
        self, service_name: str, *, argocd_app: str = "",
    ) -> tuple[str, list[tuple[str, str]]]:
        svc = Service(
            name=service_name, version="1.0.0",
            health_status="Degraded", sync_status="OutOfSync",
            argocd_app=argocd_app,
        )
        evt = _make_event("evt-lookup", service=service_name, subject_type="service")
        queried: list[tuple[str, str]] = []
        orig_get_supp = self.bb.get_incident_suppression

        async def _spy_get_supp(target: str, scope: str = "health"):
            queried.append((scope, target))
            return await orig_get_supp(target, scope=scope)

        self.bb.get_event = AsyncMock(return_value=evt)
        self.bb.get_service = AsyncMock(return_value=svc)
        self.bb.get_incident_suppression = AsyncMock(side_effect=_spy_get_supp)

        ctx = AsyncMock()
        ctx.get_blackboard = MagicMock(return_value=self.bb)
        ctx.next_turn_number = AsyncMock(return_value=3)
        ctx.append_and_broadcast = AsyncMock(return_value=3)

        await handle_lookup_service(ctx, "evt-lookup", {"service_name": service_name}, None)
        turn = ctx.append_and_broadcast.call_args.args[1]
        return turn.evidence, queried


@pytest.fixture
async def dsl():
    driver = FakeRedisDriver()
    try:
        yield SuppressionDSL(driver)
    finally:
        await driver.close()


# =========================================================================
# Layer 1: Executable Scenarios (T-1..T-10)
# =========================================================================

class TestIncidentSuppressionLifecycle:
    async def test_t1_nightwatcher_create_suppresses_subsequent_sync_drift(self, dsl):
        """T-1: Filing VMER-3254 sets suppression and CAS-clears staged flag; drift stays blocked."""
        svc = "openshift-gitops/argocd-app"
        await dsl.file_or_extend_incident_via_nightwatcher(svc, "sync", "VMER-3254")

        assert await dsl.bb.get_escalation_flag(svc, scope="sync") is None
        supp = await dsl.bb.get_incident_suppression(svc, scope="sync")
        assert supp is not None and supp.startswith("VMER-3254|")
        assert await dsl.trigger_drift(svc, "sync") == "suppressed_escalation"

    async def test_t2_nightwatcher_extend_keeps_sync_drift_suppressed(self, dsl):
        """T-2: Extending an existing open incident writes suppression and blocks follow-up drift."""
        svc = "openshift-gitops/argocd-app"
        await dsl.file_or_extend_incident_via_nightwatcher(
            svc, "sync", "VMER-3254", event_id="evt-ext-2", summary="extended drift",
        )
        assert await dsl.bb.get_incident_suppression(svc, scope="sync") == "VMER-3254|evt-ext-2|extended drift"
        assert await dsl.trigger_drift(svc, "sync") == "suppressed_escalation"

    async def test_t3_after_ttl_expiry_one_reverification_event_allowed(self, dsl):
        """T-3: Once suppression expires, drift is no longer blocked."""
        svc = "openshift-gitops/argocd-app"
        await dsl.bb.set_incident_suppression(svc, "sync", "VMER-3254", event_id="evt-1")
        assert await dsl.trigger_drift(svc, "sync") == "suppressed_escalation"

        await dsl.expire_suppression(svc, "sync")
        assert await dsl.trigger_drift(svc, "sync") == "created"

    async def test_t4_close_refreshes_with_lru_cache_and_lookup_sanitizes_and_drops_poisoned(self, dsl):
        """T-4: Verified close refreshes suppression after close_and_broadcast; repeated HTTP 200
        hits LRU cache; lookup_service queries deduped pairs, marks reason untrusted, drops poisoned keys;
        close_event schema preserves top-level description verbatim."""
        svc = "ns/svc-a"
        argocd_app = "openshift-gitops/svc-a-app"
        # Establish Nightwatcher-origin binding before testing close_event TTL renewal.
        await dsl.file_or_extend_incident_via_nightwatcher(
            svc, "sync", "VMER-3254", event_id="evt-nw-r1",
        )
        await dsl.expire_suppression(svc, "sync")
        transport = MockJiraTransportDriver()
        adapter = JiraIncidentAdapter(
            "https://jira.example", "bot@example", "tok", "VMER",
        )
        close_drv = CloseHandlerDriver(dsl.bb, adapter=adapter)
        orig_set_supp = dsl.bb.set_incident_suppression

        async def _spy_set_supp(*args, **kwargs):
            close_drv.order.append(f"set:{args[0]}:{args[1]}:{args[2]}")
            return await orig_set_supp(*args, **kwargs)

        dsl.bb.set_incident_suppression = AsyncMock(side_effect=_spy_set_supp)
        evt1 = _make_event("evt-r1", source="aligner", service=svc, subject_type="system")
        evt2 = _make_event("evt-r2", source="aligner", service=svc, subject_type="system")
        dsl.bb.get_event = AsyncMock(side_effect=lambda eid: evt1 if eid == "evt-r1" else evt2)

        with transport.make_client_patch(), patch.dict(
            "os.environ", {"JIRA_INCIDENT_LABEL_FILTER": "darwin-incident"},
        ):
            ctx = close_drv.make_ctx()
            await handle_close_event(
                ctx, "evt-r1",
                {
                    "summary": "<context>sum</context> ghp_" + "A" * 36 + " | pipe",
                    "consolidated_incident": "vmer-3254",
                },
                None,
            )
            # Dirty summary passed into handle_close_event is sanitized on write
            stored_evt1 = await dsl.bb.get_incident_suppression(svc, scope="sync")
            assert stored_evt1 is not None
            assert stored_evt1.startswith("VMER-3254|evt-r1|")
            assert "<context>" not in stored_evt1
            assert "ghp_" not in stored_evt1
            assert stored_evt1.count("|") == 2
            await handle_close_event(
                ctx, "evt-r2",
                {"summary": "second verify", "consolidated_incident": "VMER-3254"},
                None,
            )

        assert len(transport.requests) == 1  # HTTP 200 coalesced via LRU cache
        assert close_drv.order[0] == "close:evt-r1"
        assert close_drv.order[1].startswith(f"set:{svc}:sync:VMER-3254")
        assert close_drv.order[2] == "close:evt-r2"
        assert close_drv.order[3].startswith(f"set:{svc}:sync:VMER-3254")
        assert await dsl.trigger_drift(svc, "sync") == "suppressed_escalation"

        # Lookup visibility: deduped pairs incl. argocd_app for sync, poisoned key dropped, reason re-sanitized
        await dsl.redis_driver.redis.set(
            f"darwin:escalation:incident:sync:{argocd_app}",
            "VMER-3254|evt-r1|<event_state>evil</event_state> [breakout] ghp_" + "B" * 36 + " | tail",
        )
        await dsl.redis_driver.redis.set(
            f"darwin:escalation:incident:health:{svc}",
            "POISON_NOT_A_KEY|evt-x|should-be-dropped",
        )
        await dsl.redis_driver.redis.set(
            f"darwin:escalation:incident:kargo:{svc}",
            "VMER-77",  # missing pipes -> malformed
        )

        # Restore real method before lookup spy
        dsl.bb.set_incident_suppression = orig_set_supp
        evidence, queried = await dsl.lookup_service_event(svc, argocd_app=argocd_app)

        assert ("health", svc) in queried
        assert ("kargo", svc) in queried
        assert ("jenkins", svc) in queried
        assert ("sync", argocd_app) in queried
        assert ("sync", svc) in queried
        assert len(queried) == len(set(queried))  # deduplicated
        assert "| Incident Suppression | sync:" in evidence
        assert "[untrusted note: " in evidence
        assert "(breakout)" in evidence
        assert "[breakout]" not in evidence
        assert "VMER-3254" in evidence
        assert "<event_state>" not in evidence
        assert "ghp_" not in evidence
        assert "POISON_NOT_A_KEY" not in evidence
        assert "VMER-77" not in evidence
        # Check no raw extra pipe inside the rendered reason column
        for line in evidence.splitlines():
            if line.startswith("| Incident Suppression | sync:"):
                assert line.count("|") == 3

        # Duplicate argocd_app == service_name is deduplicated
        _, queried_dup = await dsl.lookup_service_event(svc, argocd_app=svc)
        assert queried_dup.count(("sync", svc)) == 1

        # Schema check: optional consolidated_incident added; top-level description preserved verbatim
        from src.agents.llm.types import BRAIN_TOOL_SCHEMAS

        close_schema = next(t for t in BRAIN_TOOL_SCHEMAS if t["name"] == "close_event")
        props = close_schema["input_schema"]["properties"]
        assert "consolidated_incident" in props
        assert props["consolidated_incident"]["type"] == "string"
        assert "consolidated_incident" not in close_schema["input_schema"].get("required", [])
        assert (
            "either generated as text alongside this close_event call or emitted earlier in the "
            "current cycle alongside set_phase(phase='close')"
        ) in close_schema["description"]

    async def test_t4_close_event_runs_suppression_after_unevaluated_close_blocker(self, dsl):
        """Close aborted by unevaluated user message must NEVER query Jira or write suppression."""
        adapter = AsyncMock()
        adapter.is_incident_open = AsyncMock(return_value=True)
        close_drv = CloseHandlerDriver(dsl.bb, adapter=adapter)
        evt = _make_event(
            "evt-abort",
            source="aligner",
            service="argocd/app-a",
            subject_type="system",
            conversation=[ConversationTurn(turn=1, actor="user", action="message", status=MessageStatus.SENT)],
        )
        dsl.bb.get_event = AsyncMock(return_value=evt)

        res = await handle_close_event(
            close_drv.make_ctx(), "evt-abort",
            {"summary": "s", "consolidated_incident": "VMER-3254"}, None,
        )
        assert res is True
        adapter.is_incident_open.assert_not_called()
        assert await dsl.bb.get_incident_suppression("argocd/app-a", scope="sync") is None
        assert close_drv.order == []

    async def test_t5_rejects_chat_source_malformed_cross_project_moved_label_and_review_scope(self, dsl, caplog):
        """T-5: Non-aligner sources, malformed/cross-project/oversized keys, moved issues, missing
        labels, SimpleNamespace without .source/.service, review scope, blank/padded service,
        rejected write log suppression, lookup resilience, and bad target keys fail safely."""
        transport = MockJiraTransportDriver(
            handler=lambda key, _: (
                (200, _open_issue_payload(key, project_key="OTHER"))
                if key == "VMER-9"
                else (200, {"key": key, "fields": {"project": "VMER", "labels": ["darwin-incident"], "status": {"name": "New", "statusCategory": {"key": "new"}}}})
                if key == "VMER-99"
                else (200, _open_issue_payload(key, labels=["other-label"]))
                if key == "VMER-10"
                else (200, _open_issue_payload(key))
            ),
        )
        adapter = JiraIncidentAdapter("https://jira.example", "bot@example", "tok", " vmer ")

        with transport.make_client_patch(), patch.dict(
            "os.environ", {"JIRA_INCIDENT_LABEL_FILTER": "darwin-incident"},
        ):
            # Malformed / cross-project / oversized keys fail BEFORE any outbound HTTP request
            oversized_key = "VMER-" + "1" * 60  # len == 65 > 64
            for bad_key in ("VMER-3254\ninject", "VMER-\u0661\u0662\u0663", "../VMER-1", "VMER-1?x=1", "CNV-1", "", oversized_key):
                assert await adapter.is_incident_open(bad_key) is False
            assert transport.requests == []

            # Moved issue / non-dict project / missing required label fail closed
            assert await adapter.is_incident_open("VMER-9") is False
            assert await adapter.is_incident_open("VMER-99") is False
            assert await adapter.is_incident_open("VMER-10") is False
            assert await adapter.is_incident_open("VMER-1") is True

        # Invalid/empty project key fails closed with zero HTTP calls
        bad_proj_adapter = JiraIncidentAdapter("https://jira.example", "bot@example", "tok", "")
        t_empty = MockJiraTransportDriver()
        with t_empty.make_client_patch():
            assert await bad_proj_adapter.is_incident_open("VMER-1") is False
        assert t_empty.requests == []

        # chat event never triggers adapter or suppression
        spy_adapter = AsyncMock()
        spy_adapter.is_incident_open = AsyncMock(return_value=True)
        close_drv = CloseHandlerDriver(dsl.bb, adapter=spy_adapter)
        chat_evt = _make_event("evt-chat", source="chat", service="svc-a", subject_type="service")
        dsl.bb.get_event = AsyncMock(return_value=chat_evt)
        await handle_close_event(
            close_drv.make_ctx(), "evt-chat",
            {"summary": "done", "consolidated_incident": "VMER-3254"}, None,
        )
        spy_adapter.is_incident_open.assert_not_called()
        assert await dsl.bb.get_incident_suppression("svc-a", scope="health") is None

        # Blank / padded / >256 service in handle_close_event skips Jira HTTP call
        for bad_service in ("", "   ", " svc-pad ", "s" * 257):
            bad_svc_evt = _make_event("evt-badsvc", source="aligner", service=bad_service, subject_type="system")
            dsl.bb.get_event = AsyncMock(return_value=bad_svc_evt)
            await handle_close_event(
                close_drv.make_ctx(), "evt-badsvc",
                {"summary": "done", "consolidated_incident": "VMER-3254"}, None,
            )
        spy_adapter.is_incident_open.assert_not_called()

        # SimpleNamespace lacking .source/.service closes safely (isinstance(raw_key, str) short-circuit)
        bare_evt = SimpleNamespace(conversation=[], status=SimpleNamespace(value="active"))
        dsl.bb.get_event = AsyncMock(return_value=bare_evt)
        await handle_close_event(close_drv.make_ctx(), "evt-bare", {"summary": "ok"}, None)
        await handle_close_event(
            close_drv.make_ctx(), "evt-bare",
            {"summary": "ok", "consolidated_incident": 123}, None,
        )
        assert "close:evt-bare" in close_drv.order

        # review scope (aligner service event with gitlab_context) skips Jira HTTP call
        review_evt = _make_event(
            "evt-rev", source="aligner", service="svc-rev", subject_type="service",
            gitlab_context={"project_id": "org/repo", "mr_iid": 1},
        )
        dsl.bb.get_event = AsyncMock(return_value=review_evt)
        await handle_close_event(
            close_drv.make_ctx(), "evt-rev",
            {"summary": "done", "consolidated_incident": "VMER-3254"}, None,
        )
        spy_adapter.is_incident_open.assert_not_called()
        assert await dsl.redis_driver.redis.keys("darwin:escalation:incident:review:*") == []

        # set_incident_suppression returning False must NOT log "refreshed" at INFO
        await dsl.file_or_extend_incident_via_nightwatcher(
            "svc-ok", "sync", "VMER-3254", event_id="evt-nw-ok",
        )
        await dsl.expire_suppression("svc-ok", "sync")
        orig_set_supp = dsl.bb.set_incident_suppression
        dsl.bb.set_incident_suppression = AsyncMock(return_value=False)
        ok_evt = _make_event("evt-norefresh", source="aligner", service="svc-ok", subject_type="system")
        dsl.bb.get_event = AsyncMock(return_value=ok_evt)
        try:
            with caplog.at_level(logging.INFO, logger="darwin.brain"):
                caplog.clear()
                await handle_close_event(
                    close_drv.make_ctx(), "evt-norefresh",
                    {"summary": "done", "consolidated_incident": "VMER-3254"}, None,
                )
        finally:
            dsl.bb.set_incident_suppression = orig_set_supp
        assert not any("refreshed incident suppression" in r.message for r in caplog.records)

        # handle_lookup_service: empty reason omits trailing "()", oversized key dropped,
        # and an exception on one scope does not hide remaining scopes.
        svc_lk = "ns/svc-lk"
        oversized = "VMER-" + "9" * 60
        await dsl.redis_driver.redis.set(f"darwin:escalation:incident:sync:{svc_lk}", "VMER-42|evt-1|")
        await dsl.redis_driver.redis.set(f"darwin:escalation:incident:kargo:{svc_lk}", f"{oversized}|evt-2|too-long")
        orig_get_supp = dsl.bb.get_incident_suppression

        async def _flaky_get_supp(target: str, scope: str = "health"):
            if scope == "health":
                raise RuntimeError("redis timeout")
            return await orig_get_supp(target, scope=scope)

        dsl.bb.get_service = AsyncMock(return_value=Service(name=svc_lk, version="1.0.0", health_status="Degraded", sync_status="OutOfSync"))
        dsl.bb.get_event = AsyncMock(return_value=_make_event("evt-lk", service=svc_lk, subject_type="service"))
        dsl.bb.get_incident_suppression = AsyncMock(side_effect=_flaky_get_supp)
        lk_ctx = AsyncMock()
        lk_ctx.get_blackboard = MagicMock(return_value=dsl.bb)
        lk_ctx.next_turn_number = AsyncMock(return_value=3)
        lk_ctx.append_and_broadcast = AsyncMock(return_value=3)
        try:
            await handle_lookup_service(lk_ctx, "evt-lk", {"service_name": svc_lk}, None)
        finally:
            dsl.bb.get_incident_suppression = orig_get_supp
        lk_evidence = lk_ctx.append_and_broadcast.call_args.args[1].evidence
        assert "| Incident Suppression | sync: VMER-42 |" in lk_evidence
        assert "()" not in lk_evidence
        assert "[untrusted note:" not in lk_evidence
        assert oversized not in lk_evidence

        # Service key validation preserves / and | while rejecting controls, C1/bidi, glob, and :
        assert await dsl.bb.set_incident_suppression("ns/svc", "sync", "VMER-1") is True
        assert await dsl.bb.set_incident_suppression("job|4.22", "jenkins", "VMER-1") is True
        for bad_svc in ("ns:svc", "svc*", "svc?", "svc[1]", "svc\n", "svc\u0085x", "svc\u202ex"):
            assert await dsl.bb.set_incident_suppression(bad_svc, "sync", "VMER-1") is False

        # Non-finite float TTL rejected cleanly (no OverflowError)
        assert await dsl.bb.set_incident_suppression("ns/svc", "sync", "VMER-1", ttl_s=float("inf")) is False

    async def test_t6_recovery_clears_immediately_and_healthy_health_event_never_rearms(self, dsl):
        """T-6: health/kargo recovery clears immediately; close_event skips re-arming healthy
        or unreadable scope='health' services."""
        await dsl.bb.set_incident_suppression("svc-h", "health", "VMER-1", event_id="e1")
        await dsl.bb.set_incident_suppression("stage@proj", "kargo", "VMER-2", event_id="e2")
        await dsl.recover("svc-h", "health")
        await dsl.recover("stage@proj", "kargo")
        assert await dsl.bb.get_incident_suppression("svc-h", scope="health") is None
        assert await dsl.bb.get_incident_suppression("stage@proj", scope="kargo") is None

        # Seed trusted binding so Healthy / Progressing / get_service error guards are tested directly
        await dsl.file_or_extend_incident_via_nightwatcher(
            "svc-h", "health", "VMER-1", event_id="evt-nw-h1",
        )
        await dsl.expire_suppression("svc-h", "health")

        adapter = AsyncMock()
        adapter.is_incident_open = AsyncMock(return_value=True)
        close_drv = CloseHandlerDriver(dsl.bb, adapter=adapter)
        evt = _make_event("evt-h1", source="aligner", service="svc-h", subject_type="service")
        dsl.bb.get_event = AsyncMock(return_value=evt)

        # Already Healthy (mixed-case) -> skip refresh AND skip Jira HTTP call
        dsl.bb.get_service = AsyncMock(return_value=Service(name="svc-h", health_status="Healthy"))
        await handle_close_event(
            close_drv.make_ctx(), "evt-h1",
            {"summary": "recovered", "consolidated_incident": "VMER-1"}, None,
        )
        adapter.is_incident_open.assert_not_awaited()
        assert await dsl.bb.get_incident_suppression("svc-h", scope="health") is None

        # Progressing -> skip refresh AND skip Jira HTTP call
        dsl.bb.get_service = AsyncMock(return_value=Service(name="svc-h", health_status="Progressing"))
        await handle_close_event(
            close_drv.make_ctx(), "evt-h1",
            {"summary": "rolling out", "consolidated_incident": "VMER-1"}, None,
        )
        adapter.is_incident_open.assert_not_awaited()
        assert await dsl.bb.get_incident_suppression("svc-h", scope="health") is None

        # get_service() raises -> skip refresh AND skip Jira HTTP call
        dsl.bb.get_service = AsyncMock(side_effect=RuntimeError("redis blip"))
        await handle_close_event(
            close_drv.make_ctx(), "evt-h1",
            {"summary": "unknown", "consolidated_incident": "VMER-1"}, None,
        )
        adapter.is_incident_open.assert_not_awaited()
        assert await dsl.bb.get_incident_suppression("svc-h", scope="health") is None

    async def test_t7_sync_flicker_recovery_preserves_suppression(self, dsl):
        """T-7: Auto-synced app flickering back to Synced keeps suppression intact."""
        svc = "openshift-gitops/selfheal-app"
        await dsl.bb.set_incident_suppression(svc, "sync", "VMER-3254", event_id="evt-1")
        await dsl.recover(svc, "sync")
        assert await dsl.bb.get_incident_suppression(svc, scope="sync") == "VMER-3254|evt-1|"
        assert await dsl.trigger_drift(svc, "sync") == "suppressed_escalation"

    async def test_t8_jenkins_suppression_no_prune_and_success_clears_immediately(self, dsl):
        """T-8: Jenkins suppression with no staged hash flag suppresses without pruning;
        SUCCESS poll clears immediately; outage group recovery clears even on partial read blip."""
        job = "verify-cnv-4.23.z-tier1"
        job_key = f"{job}|4.23"
        await dsl.bb.set_incident_suppression(job_key, "jenkins", "VMER-2", event_id="evt-j1")

        adapter = AsyncMock()
        adapter.enabled = MagicMock(return_value=True)
        with patch.dict("os.environ", {"JENKINS_OBSERVER_DRY_RUN": "false"}):
            obs = JenkinsObserver(blackboard=dsl.bb, jenkins_adapter=adapter)
        obs._views = ["Gating Wrappers"]
        dsl.bb.get_event = AsyncMock(return_value=None)

        # Suppressed with no staged hash flag -> True, no stale-flag pruning
        assert await obs._is_duplicate_or_escalated(job_key) is True
        assert await dsl.bb.get_incident_suppression(job_key, scope="jenkins") == "VMER-2|evt-j1|"
        dsl.bb.get_event.assert_not_called()

        # Polling SUCCESS clears suppression immediately
        from src.adapters.jenkins import ViewScanResult

        adapter.scan_view = AsyncMock(
            return_value=ViewScanResult(status_code=200, jobs=[_make_job_result(job, "SUCCESS")]),
        )
        await obs._poll_and_stage()
        assert await dsl.bb.get_incident_suppression(job_key, scope="jenkins") is None

        # Outage group recovery: partial Redis read blip on view-a does not block clearing view-b
        outage_a = "ci-gating-outage|view-a"
        outage_b = "ci-gating-outage|view-b"
        await dsl.bb.set_incident_suppression(outage_a, "jenkins", "VMER-10", event_id="evt-oa")
        await dsl.bb.set_incident_suppression(outage_b, "jenkins", "VMER-11", event_id="evt-ob")
        orig_get_flag = dsl.bb.get_escalation_flag

        async def _flaky_get_flag(svc: str, scope: str = "health"):
            if svc == outage_a:
                raise RuntimeError("redis blip on view-a")
            return await orig_get_flag(svc, scope=scope)

        dsl.bb.get_escalation_flag = AsyncMock(side_effect=_flaky_get_flag)
        try:
            await obs._clear_recovered_group_flags(
                [("view-a", [], []), ("view-b", [], [])], all_views_ok=True,
            )
        finally:
            dsl.bb.get_escalation_flag = orig_get_flag
        assert await dsl.bb.get_incident_suppression(outage_a, scope="jenkins") == "VMER-10|evt-oa|"
        assert await dsl.bb.get_incident_suppression(outage_b, scope="jenkins") is None

    async def test_t9_cas_clear_blank_key_and_write_failure_resilience(self, dsl):
        """T-9: CAS clear preserves suppression; blank key skipped; write failure non-fatal."""
        svc = "argocd/app-t9"
        await dsl.file_or_extend_incident_via_nightwatcher(svc, "sync", "VMER-90", event_id="evt-90")
        assert await dsl.bb.get_escalation_flag(svc, scope="sync") is None
        assert await dsl.bb.get_incident_suppression(svc, scope="sync") is not None

        svc_blank = "argocd/app-blank"
        await dsl.file_or_extend_incident_via_nightwatcher(svc_blank, "sync", "", event_id="evt-blank")
        assert await dsl.bb.get_incident_suppression(svc_blank, scope="sync") is None

        svc_fail = "argocd/app-fail"
        orig_transition = dsl.bb.transition_escalation_to_suppression
        dsl.bb.transition_escalation_to_suppression = AsyncMock(
            side_effect=RuntimeError("redis write failed"),
        )
        try:
            await dsl.file_or_extend_incident_via_nightwatcher(
                svc_fail, "sync", "VMER-91", event_id="evt-fail",
            )
        finally:
            dsl.bb.transition_escalation_to_suppression = orig_transition
        assert await dsl.bb.get_escalation_flag(svc_fail, scope="sync") is not None
        assert await dsl.bb.get_incident_suppression(svc_fail, scope="sync") is None

    async def test_t10_closed_legacy_missing_cat_429_timeout_404_flood_and_strict_bool(self, dsl):
        """T-10: Closed statuses (incl. legacy JIRA_INCIDENT_STATUSES fallback), missing/null
        statusCategory, uncached 429/5xx/timeout, 404 flood NOT evicting 200 cache, redirect/timeout
        hardening, adapter timeout in close_event, and strict `is True` check."""
        # 1. Explicit JIRA_INCIDENT_CLOSED_STATUSES (case-insensitive, trimmed)
        t_closed = MockJiraTransportDriver(
            handler=lambda key, _: (200, _open_issue_payload(key, status_name=" Done ", category_key="indeterminate")),
        )
        adapter = JiraIncidentAdapter("https://jira.example", "bot@example", "tok", "VMER")
        with t_closed.make_client_patch(), patch.dict(
            "os.environ",
            {"JIRA_INCIDENT_LABEL_FILTER": "", "JIRA_INCIDENT_CLOSED_STATUSES": " Closed , Done "},
        ):
            assert await adapter.is_incident_open("VMER-10") is False
        # Verify HTTP hardening options
        assert t_closed.client_kwargs[0].get("follow_redirects") is False
        timeout = t_closed.client_kwargs[0].get("timeout")
        assert isinstance(timeout, httpx.Timeout)
        assert timeout.connect == 2.0
        assert timeout.read == 5.0

        # 2. Legacy JIRA_INCIDENT_STATUSES fallback when JIRA_INCIDENT_CLOSED_STATUSES is empty or ","
        for empty_env in ("", " , "):
            t_leg = MockJiraTransportDriver(
                handler=lambda key, _: (200, _open_issue_payload(key, status_name="Resolved", category_key="indeterminate")),
            )
            a_leg = JiraIncidentAdapter("https://jira.example", "bot@example", "tok", "VMER")
            with t_leg.make_client_patch(), patch.dict(
                "os.environ",
                {
                    "JIRA_INCIDENT_LABEL_FILTER": "",
                    "JIRA_INCIDENT_CLOSED_STATUSES": empty_env,
                    "JIRA_INCIDENT_STATUSES": "New,In Progress,Resolved",
                },
            ):
                assert await a_leg.is_incident_open("VMER-13") is False

        # Trailing-comma legacy fallback picks last non-empty entry; all-comma defaults to ("Closed",)
        with patch.dict(
            "os.environ",
            {"JIRA_INCIDENT_CLOSED_STATUSES": "", "JIRA_INCIDENT_STATUSES": "New,Resolved,"},
        ):
            assert _closed_statuses() == ("Resolved",)
        with patch.dict(
            "os.environ",
            {"JIRA_INCIDENT_CLOSED_STATUSES": "", "JIRA_INCIDENT_STATUSES": " , ,, "},
        ):
            assert _closed_statuses() == ("Closed",)

        # 3. Missing / empty / null statusCategory fails closed to False
        for bad_cat in ({}, {"statusCategory": None}, {"statusCategory": {"key": ""}}, {"statusCategory": {"key": "done"}}):
            status_obj = {"name": "New", **bad_cat}
            t_cat = MockJiraTransportDriver(
                handler=lambda key, _, s=status_obj: (200, {"key": key, "fields": {"project": {"key": "VMER"}, "labels": [], "status": s}}),
            )
            a_cat = JiraIncidentAdapter("https://jira.example", "bot@example", "tok", "VMER")
            with t_cat.make_client_patch(), patch.dict(
                "os.environ", {"JIRA_INCIDENT_LABEL_FILTER": "", "JIRA_INCIDENT_CLOSED_STATUSES": ""},
            ):
                assert await a_cat.is_incident_open("VMER-11") is False

        # 4. HTTP 429 / 500 / timeout are NEVER cached as False
        seq = iter([
            (429, "rate limited"),
            (200, _open_issue_payload("VMER-12", labels=[])),
            (500, "err"),
            (200, _open_issue_payload("VMER-14", labels=[])),
            (0, httpx.ReadTimeout("timeout")),
            (200, _open_issue_payload("VMER-15", labels=[])),
        ])
        t_trans = MockJiraTransportDriver(handler=lambda _k, _n: next(seq))
        a_trans = JiraIncidentAdapter("https://jira.example", "bot@example", "tok", "VMER")
        with t_trans.make_client_patch(), patch.dict(
            "os.environ", {"JIRA_INCIDENT_LABEL_FILTER": "", "JIRA_INCIDENT_CLOSED_STATUSES": ""},
        ):
            assert await a_trans.is_incident_open("VMER-12") is False
            assert await a_trans.is_incident_open("VMER-12") is True
            assert await a_trans.is_incident_open("VMER-14") is False
            assert await a_trans.is_incident_open("VMER-14") is True
            assert await a_trans.is_incident_open("VMER-15") is False
            assert await a_trans.is_incident_open("VMER-15") is True

        # 5. Separate HTTP 404 negative cache (10s/128) does NOT evict cached HTTP 200 entry
        def _flood_handler(key, _n):
            if key == "VMER-3254":
                return (200, _open_issue_payload(key, labels=[]))
            return (404, "not found")

        t_flood = MockJiraTransportDriver(handler=_flood_handler)
        a_flood = JiraIncidentAdapter("https://jira.example", "bot@example", "tok", "VMER")
        with t_flood.make_client_patch(), patch.dict(
            "os.environ", {"JIRA_INCIDENT_LABEL_FILTER": "", "JIRA_INCIDENT_CLOSED_STATUSES": ""},
        ):
            assert await a_flood.is_incident_open("VMER-3254") is True
            for i in range(140):
                assert await a_flood.is_incident_open(f"VMER-{1000 + i}") is False
            req_count_before = len(t_flood.requests)
            assert await a_flood.is_incident_open("VMER-3254") is True
            assert len(t_flood.requests) == req_count_before  # still cached!

        # 6. handle_close_event catches timeout AND enforces strict `is True`
        await dsl.file_or_extend_incident_via_nightwatcher(
            "argocd/app-t10", "sync", "VMER-3254", event_id="evt-nw-t10",
        )
        await dsl.expire_suppression("argocd/app-t10", "sync")
        slow_adapter = AsyncMock()
        slow_adapter.is_incident_open = AsyncMock(side_effect=asyncio.TimeoutError("jira hung"))
        close_drv = CloseHandlerDriver(dsl.bb, adapter=slow_adapter)
        evt = _make_event("evt-t10", source="aligner", service="argocd/app-t10", subject_type="system")
        dsl.bb.get_event = AsyncMock(return_value=evt)
        await handle_close_event(
            close_drv.make_ctx(), "evt-t10",
            {"summary": "closed anyway", "consolidated_incident": "VMER-3254"}, None,
        )
        slow_adapter.is_incident_open.assert_awaited_once_with("VMER-3254")
        assert close_drv.order == ["close:evt-t10"]
        assert await dsl.bb.get_incident_suppression("argocd/app-t10", scope="sync") is None

        # Non-bool truthy return (e.g. MagicMock / "true" / 1) must NOT write suppression
        for truthy in (MagicMock(), "true", 1):
            weird_adapter = AsyncMock()
            weird_adapter.is_incident_open = AsyncMock(return_value=truthy)
            cd = CloseHandlerDriver(dsl.bb, adapter=weird_adapter)
            await handle_close_event(
                cd.make_ctx(), "evt-t10",
                {"summary": "closed", "consolidated_incident": "VMER-3254"}, None,
            )
            weird_adapter.is_incident_open.assert_awaited_once_with("VMER-3254")
            assert cd.order == ["close:evt-t10"]
            assert await dsl.bb.get_incident_suppression("argocd/app-t10", scope="sync") is None

    async def test_close_event_runs_suppression_after_close_and_broadcast(self, dsl):
        """close_event must invoke close_and_broadcast strictly before refreshing suppression;
        a failed close_and_broadcast must never query Jira or write suppression."""
        svc = "ns/svc-order"
        await dsl.file_or_extend_incident_via_nightwatcher(svc, "sync", "VMER-3254", event_id="evt-nw-ord")
        await dsl.expire_suppression(svc, "sync")
        adapter = AsyncMock()
        adapter.is_incident_open = AsyncMock(return_value=True)
        close_drv = CloseHandlerDriver(dsl.bb, adapter=adapter)
        orig_set_supp = dsl.bb.set_incident_suppression

        async def _spy_set_supp(*args, **kwargs):
            close_drv.order.append(f"set:{args[0]}:{args[1]}:{args[2]}")
            return await orig_set_supp(*args, **kwargs)

        dsl.bb.set_incident_suppression = AsyncMock(side_effect=_spy_set_supp)
        evt = _make_event("evt-ord", source="aligner", service=svc, subject_type="system")
        dsl.bb.get_event = AsyncMock(return_value=evt)

        ctx = close_drv.make_ctx()
        await handle_close_event(
            ctx, "evt-ord", {"summary": "done", "consolidated_incident": "VMER-3254"}, None,
        )
        assert close_drv.order == ["close:evt-ord", f"set:{svc}:sync:VMER-3254"]

        # Aborted/failing close_and_broadcast must skip Jira and suppression writes entirely
        await dsl.expire_suppression(svc, "sync")
        adapter.is_incident_open.reset_mock()
        fail_ctx = close_drv.make_ctx()
        fail_ctx.close_and_broadcast = AsyncMock(side_effect=RuntimeError("close failed"))
        with pytest.raises(RuntimeError, match="close failed"):
            await handle_close_event(
                fail_ctx, "evt-ord", {"summary": "done", "consolidated_incident": "VMER-3254"}, None,
            )
        adapter.is_incident_open.assert_not_awaited()
        assert await dsl.bb.get_incident_suppression(svc, scope="sync") is None

    async def test_trusted_binding_gate_allows_renewal_and_rejects_unbound_ticket(self, dsl):
        """Nightwatcher-written binding allows close_event renewal after TTL expiry;
        an unbound open ticket VMER-999 is rejected with zero Jira HTTP call."""
        svc = "ns/svc-bind"
        await dsl.file_or_extend_incident_via_nightwatcher(svc, "sync", "VMER-3254", event_id="evt-nw-bind")
        await dsl.expire_suppression(svc, "sync")
        assert await dsl.bb.get_incident_suppression(svc, scope="sync") is None
        assert await dsl.bb.has_incident_binding(svc, "sync", "VMER-3254") is True

        adapter = AsyncMock()
        adapter.is_incident_open = AsyncMock(return_value=True)
        close_drv = CloseHandlerDriver(dsl.bb, adapter=adapter)
        evt = _make_event("evt-bind", source="aligner", service=svc, subject_type="system")
        dsl.bb.get_event = AsyncMock(return_value=evt)

        # Unbound ticket VMER-999 -> rejected with zero Jira call
        await handle_close_event(
            close_drv.make_ctx(), "evt-bind",
            {"summary": "unbound", "consolidated_incident": "VMER-999"}, None,
        )
        adapter.is_incident_open.assert_not_awaited()
        assert await dsl.bb.get_incident_suppression(svc, scope="sync") is None

        # Bound ticket VMER-3254 -> allowed to renew after 6h TTL expiry
        await handle_close_event(
            close_drv.make_ctx(), "evt-bind",
            {"summary": "renewed", "consolidated_incident": "VMER-3254"}, None,
        )
        adapter.is_incident_open.assert_awaited_once_with("VMER-3254")
        renewed = await dsl.bb.get_incident_suppression(svc, scope="sync")
        assert renewed is not None and renewed.startswith("VMER-3254|evt-bind|renewed")

    async def test_recovery_before_sweep_prevents_atomic_transition(self, dsl):
        """If handle_recovery clears the staged flag before Nightwatcher commits,
        transition_escalation_to_suppression returns (0, False) with no suppression or binding."""
        svc = "ns/svc-race"
        await dsl.bb.set_escalation_flag(svc, "evt-rbs", "degraded", scope="health")
        await dsl.recover(svc, "health")
        assert await dsl.bb.get_escalation_flag(svc, scope="health") is None

        cleared, stored = await dsl.bb.transition_escalation_to_suppression(
            svc, "health", "evt-rbs", "VMER-777", reason="late sweep",
        )
        assert (cleared, stored) == (0, False)
        assert await dsl.bb.get_incident_suppression(svc, scope="health") is None
        assert await dsl.bb.has_incident_binding(svc, "health", "VMER-777") is False

    async def test_kargo_recovery_clears_binding_blocking_close_event_rearm(self, dsl):
        """Kargo promotion recovery clears both suppression and origin binding so a subsequent
        close_event(consolidated_incident=...) cannot re-arm suppression."""
        svc = "stage@proj"
        await dsl.file_or_extend_incident_via_nightwatcher(svc, "kargo", "VMER-888", event_id="evt-nw-k")
        assert await dsl.bb.get_incident_suppression(svc, scope="kargo") is not None
        assert await dsl.bb.has_incident_binding(svc, "kargo", "VMER-888") is True

        await dsl.recover(svc, "kargo")
        assert await dsl.bb.get_incident_suppression(svc, scope="kargo") is None
        assert await dsl.bb.has_incident_binding(svc, "kargo", "VMER-888") is False

        adapter = AsyncMock()
        adapter.is_incident_open = AsyncMock(return_value=True)
        close_drv = CloseHandlerDriver(dsl.bb, adapter=adapter)
        evt = _make_event(
            "evt-k-close", source="aligner", service=svc, subject_type="kargo_stage",
            kargo_context={"project": "proj", "stage": "stage", "promotion": "p1"},
        )
        dsl.bb.get_event = AsyncMock(return_value=evt)
        await handle_close_event(
            close_drv.make_ctx(), "evt-k-close",
            {"summary": "late close", "consolidated_incident": "VMER-888"}, None,
        )
        adapter.is_incident_open.assert_not_awaited()
        assert await dsl.bb.get_incident_suppression(svc, scope="kargo") is None

    async def test_close_event_skips_progressing_health_without_jira_call(self, dsl):
        """Progressing health status skips close_event refresh with zero Jira HTTP call."""
        svc = "ns/svc-prog"
        await dsl.file_or_extend_incident_via_nightwatcher(svc, "health", "VMER-555", event_id="evt-nw-prog")
        await dsl.expire_suppression(svc, "health")

        adapter = AsyncMock()
        adapter.is_incident_open = AsyncMock(return_value=True)
        close_drv = CloseHandlerDriver(dsl.bb, adapter=adapter)
        evt = _make_event("evt-prog", source="aligner", service=svc, subject_type="service")
        dsl.bb.get_event = AsyncMock(return_value=evt)
        dsl.bb.get_service = AsyncMock(return_value=Service(name=svc, health_status="Progressing"))

        await handle_close_event(
            close_drv.make_ctx(), "evt-prog",
            {"summary": "rolling out", "consolidated_incident": "VMER-555"}, None,
        )
        adapter.is_incident_open.assert_not_awaited()
        assert await dsl.bb.get_incident_suppression(svc, scope="health") is None


class TestJiraIncidentOpenCacheContracts:
    """Cache TTL, LRU eviction, policy-tuple isolation, and opposite-cache invalidation."""

    async def test_open_cache_ttl_expiry_and_lru_eviction(self):
        clock = [100.0]
        transport = MockJiraTransportDriver()
        adapter = JiraIncidentAdapter("https://jira.example", "bot@example", "tok", "VMER")
        env = {"JIRA_INCIDENT_LABEL_FILTER": "", "JIRA_INCIDENT_CLOSED_STATUSES": ""}

        with transport.make_client_patch(), patch.dict("os.environ", env), patch(
            "src.adapters.jira_incident.time.monotonic", side_effect=lambda: clock[0],
        ):
            assert await adapter.is_incident_open("VMER-1") is True
            assert len(transport.requests) == 1
            # Still valid at +59s
            clock[0] = 159.0
            assert await adapter.is_incident_open("VMER-1") is True
            assert len(transport.requests) == 1
            # Expired at +60s
            clock[0] = 160.0
            assert await adapter.is_incident_open("VMER-1") is True
            assert len(transport.requests) == 2

            # LRU eviction at 256 entries: touch VMER-100 so VMER-101 becomes oldest
            for i in range(100, 356):
                assert await adapter.is_incident_open(f"VMER-{i}") is True
            assert await adapter.is_incident_open("VMER-100") is True  # hit -> MRU
            reqs_after_touch = len(transport.requests)
            assert await adapter.is_incident_open("VMER-356") is True  # evicts VMER-101
            assert len(transport.requests) == reqs_after_touch + 1
            # VMER-100 is still cached; VMER-101 was evicted and refetches
            assert await adapter.is_incident_open("VMER-100") is True
            assert len(transport.requests) == reqs_after_touch + 1
            assert await adapter.is_incident_open("VMER-101") is True
            assert len(transport.requests) == reqs_after_touch + 2

    async def test_not_found_cache_coalescing_ttl_and_cap(self):
        clock = [200.0]
        transport = MockJiraTransportDriver(handler=lambda _k, _n: (404, "missing"))
        adapter = JiraIncidentAdapter("https://jira.example", "bot@example", "tok", "VMER")
        env = {"JIRA_INCIDENT_LABEL_FILTER": "", "JIRA_INCIDENT_CLOSED_STATUSES": ""}

        with transport.make_client_patch(), patch.dict("os.environ", env), patch(
            "src.adapters.jira_incident.time.monotonic", side_effect=lambda: clock[0],
        ):
            assert await adapter.is_incident_open("VMER-404") is False
            assert await adapter.is_incident_open("VMER-404") is False
            assert len(transport.requests) == 1  # coalesced
            clock[0] = 209.0
            assert await adapter.is_incident_open("VMER-404") is False
            assert len(transport.requests) == 1  # still within 10s TTL
            clock[0] = 210.0
            assert await adapter.is_incident_open("VMER-404") is False
            assert len(transport.requests) == 2  # expired at 10s

            # 128-entry cap
            for i in range(130):
                assert await adapter.is_incident_open(f"VMER-{500 + i}") is False
            assert len(adapter._not_found_cache) == 128
            reqs_before = len(transport.requests)
            assert await adapter.is_incident_open("VMER-500") is False  # evicted
            assert len(transport.requests) == reqs_before + 1

    async def test_policy_tuple_cache_key_isolation(self):
        transport = MockJiraTransportDriver(
            handler=lambda key, _n: (200, _open_issue_payload(key, status_name="Done", category_key="indeterminate", labels=["darwin-incident"])),
        )
        adapter = JiraIncidentAdapter("https://jira.example", "bot@example", "tok", "VMER")

        with transport.make_client_patch():
            with patch.dict("os.environ", {"JIRA_INCIDENT_LABEL_FILTER": "darwin-incident", "JIRA_INCIDENT_CLOSED_STATUSES": "Closed"}):
                assert await adapter.is_incident_open("VMER-7") is True
            # Changing closed statuses isolates cache key -> re-fetches and returns False
            with patch.dict("os.environ", {"JIRA_INCIDENT_LABEL_FILTER": "darwin-incident", "JIRA_INCIDENT_CLOSED_STATUSES": "Closed,Done"}):
                assert await adapter.is_incident_open("VMER-7") is False
            # Changing label filter isolates cache key -> re-fetches and returns False
            with patch.dict("os.environ", {"JIRA_INCIDENT_LABEL_FILTER": "other-label", "JIRA_INCIDENT_CLOSED_STATUSES": "Closed"}):
                assert await adapter.is_incident_open("VMER-7") is False
        assert len(transport.requests) == 3

    async def test_opposite_cache_popped_on_write(self):
        clock = [300.0]
        cache_key = ("VMER-8", "VMER", "", ("closed",))
        adapter = JiraIncidentAdapter("https://jira.example", "bot@example", "tok", "VMER")
        env = {"JIRA_INCIDENT_LABEL_FILTER": "", "JIRA_INCIDENT_CLOSED_STATUSES": "Closed"}

        def _concurrent_handler(key, req_no):
            if req_no == 1:
                # Simulate concurrent write to _open_cache while 404 is in flight
                adapter._open_cache[cache_key] = (True, clock[0])
                return (404, "deleted")
            # Simulate concurrent write to _not_found_cache while 200 is in flight
            adapter._not_found_cache[cache_key] = (False, clock[0])
            return (200, _open_issue_payload(key, labels=[]))

        transport = MockJiraTransportDriver(handler=_concurrent_handler)
        with transport.make_client_patch(), patch.dict("os.environ", env), patch(
            "src.adapters.jira_incident.time.monotonic", side_effect=lambda: clock[0],
        ):
            assert await adapter.is_incident_open("VMER-8") is False
            assert cache_key not in adapter._open_cache
            assert cache_key in adapter._not_found_cache

            clock[0] = 311.0
            assert await adapter.is_incident_open("VMER-8") is True
            assert cache_key not in adapter._not_found_cache
            assert cache_key in adapter._open_cache
