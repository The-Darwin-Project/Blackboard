# BlackBoard/tests/test_vmer_2507_report_cursor.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs for VMER-2507 s05-report-index-cursor (T11 sparse tenant cursor pagination, 2500 scan cap last_scanned, offset limit_needed, strict cursor validation, ports & UI client contract).
# 2. [Pattern]: Layer 3 driver wraps fakeredis BlackboardState + minimal FastAPI router client; Layer 2 DSL exposes page_all_reports / request_reports.
# 3. [Constraint]: Never modify production files; pytestmark enforces zero RuntimeWarnings.
"""4-Layer ATDD executable specifications for VMER-2507 s05-report-index-cursor (T11)."""
from __future__ import annotations

import inspect
import json
import re
from pathlib import Path
from typing import Any

import fakeredis.aioredis
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.dependencies import get_blackboard
from src.iam.authz_tenant_deps import require_tenant_read
from src.iam.models import PrincipalContext
from src.routes import reports as reports_routes
from src.state.blackboard import BlackboardState
from src.state.ports import EscalationRepository

pytestmark = pytest.mark.filterwarnings("error::RuntimeWarning")

REPO_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Layer 3: Protocol Driver & Layer 2: DSL
# ---------------------------------------------------------------------------


class _ReportCursorDriver:
    """Layer 3 driver wrapping FakeRedis BlackboardState and reports FastAPI router."""

    def __init__(self) -> None:
        self.redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        self.bb = BlackboardState(self.redis)

    async def __aenter__(self) -> "_ReportCursorDriver":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.redis.aclose()

    async def seed_reports(self, specs: list[tuple[str, float, str, str]]) -> None:
        """Seed (event_id, indexed_at, team_id, service) entries into REPORT_PREFIX and REPORT_INDEX."""
        async with self.redis.pipeline(transaction=False) as pipe:
            for eid, score, team_id, service in specs:
                payload = {
                    "event_id": eid,
                    "markdown": f"# Report {eid}",
                    "service": service,
                    "source": "headhunter",
                    "subject_type": "service",
                    "domain": "complicated",
                    "severity": "warning",
                    "turns": 2,
                    "reason": f"Alert for {eid}",
                    "display_text": f"Alert {eid}",
                    "closed_at": "2026-12-14T12:00:00",
                    "indexed_at": score,
                    "workspace_scope": "team",
                    "team_id": team_id,
                    "workspace_id": f"team:{team_id}",
                }
                pipe.set(f"{self.bb.REPORT_PREFIX}{eid}", json.dumps(payload), ex=3600)
                pipe.zadd(self.bb.REPORT_INDEX, {eid: score})
            await pipe.execute()

    async def list_page(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        cursor: str | None = None,
        team_id: str | None = None,
        service: str | None = None,
    ) -> dict[str, Any]:
        """Layer 2 DSL: fetch a single list_reports page."""
        pred = (lambda m: m.get("team_id") == team_id) if team_id else None
        return await self.bb.list_reports(
            limit=limit, offset=offset, cursor=cursor, service=service, predicate=pred,
        )

    async def page_all_reports(
        self,
        *,
        team_id: str,
        limit: int = 50,
        max_pages: int = 10,
    ) -> tuple[list[dict], list[dict]]:
        """Layer 2 DSL (pageReports): follow next_cursor until has_more is False."""
        pages: list[dict] = []
        collected: list[dict] = []
        cursor: str | None = None
        for _ in range(max_pages):
            page = await self.list_page(limit=limit, cursor=cursor, team_id=team_id)
            assert isinstance(page, dict), f"Expected paginated dict envelope, got {type(page).__name__}"
            assert {"items", "next_cursor", "has_more"}.issubset(page.keys())
            pages.append(page)
            collected.extend(page["items"])
            if not page["has_more"]:
                break
            cursor = page["next_cursor"]
            assert cursor, "has_more=True must supply a non-empty next_cursor"
        else:
            pytest.fail(f"Exceeded max_pages={max_pages} without exhausting cursor pagination")
        return collected, pages

    def http_client(self) -> AsyncClient:
        """Layer 3 driver: FastAPI AsyncClient mounted on src.routes.reports.router."""
        app = FastAPI()
        app.include_router(reports_routes.router)
        app.dependency_overrides[get_blackboard] = lambda: self.bb
        app.dependency_overrides[require_tenant_read] = lambda: PrincipalContext(
            user_id="pa",
            email="pa@example.com",
            is_platform_admin=True,
            resolution="stateless",
        )
        return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


# ---------------------------------------------------------------------------
# Layer 1: Domain Scenarios (T11 & s05-report-index-cursor)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_t11_sparse_tenant_beyond_250_batch_window_reaches_every_report() -> None:
    """T11: Given 300 foreign reports ahead of 3 alpha reports (beyond 250-batch), paging via cursor reaches all 3."""
    async with _ReportCursorDriver() as drv:
        specs: list[tuple[str, float, str, str]] = []
        base_ts = 1_700_000_000.0
        for i in range(300):
            specs.append((f"evt-beta-{i:04d}", base_ts + 1000.0 - i, "beta", "beta-svc"))
        for j in range(3):
            specs.append((f"evt-alpha-{j}", base_ts + 500.0 - j, "alpha", "alpha-svc"))
        await drv.seed_reports(specs)

        collected, pages = await drv.page_all_reports(team_id="alpha", limit=2)

        assert [r["event_id"] for r in collected] == ["evt-alpha-0", "evt-alpha-1", "evt-alpha-2"]
        assert len(pages) == 2
        assert pages[0]["has_more"] is True and pages[0]["next_cursor"] is not None
        assert pages[1]["has_more"] is False and pages[1]["next_cursor"] is None


@pytest.mark.asyncio
async def test_t11_sparse_tenant_beyond_2500_scan_cap_uses_last_scanned_cursor() -> None:
    """T11: Given >2500 foreign reports ahead of sparse tenant reports, scan cap returns has_more=True + last_scanned next_cursor."""
    async with _ReportCursorDriver() as drv:
        specs: list[tuple[str, float, str, str]] = []
        base_ts = 1_700_000_000.0
        for i in range(2550):
            specs.append((f"evt-beta-{i:04d}", base_ts + 5000.0 - i, "beta", "beta-svc"))
        specs.append(("evt-alpha-tail-1", base_ts + 100.0, "alpha", "alpha-svc"))
        specs.append(("evt-alpha-tail-2", base_ts + 99.0, "alpha", "alpha-svc"))
        await drv.seed_reports(specs)

        collected, pages = await drv.page_all_reports(team_id="alpha", limit=50)

        assert len(pages) == 2
        assert pages[0]["items"] == []
        assert pages[0]["has_more"] is True
        assert pages[0]["next_cursor"] is not None
        assert [r["event_id"] for r in collected] == ["evt-alpha-tail-1", "evt-alpha-tail-2"]
        assert pages[1]["has_more"] is False
        assert pages[1]["next_cursor"] is None


@pytest.mark.asyncio
async def test_list_reports_offset_without_cursor_exact_has_more_and_next_cursor() -> None:
    """Given 5 reports and cursor=None, offset>0 uses limit_needed = offset + limit + 1 so has_more/next_cursor are exact."""
    async with _ReportCursorDriver() as drv:
        base_ts = 1_700_000_000.0
        specs = [(f"evt-a-{i}", base_ts + 100.0 - i, "alpha", "alpha-svc") for i in range(5)]
        await drv.seed_reports(specs)

        page_mid = await drv.list_page(limit=2, offset=2, cursor=None, team_id="alpha")
        assert isinstance(page_mid, dict)
        assert [r["event_id"] for r in page_mid["items"]] == ["evt-a-2", "evt-a-3"]
        assert page_mid["has_more"] is True
        assert page_mid["next_cursor"] == f"{base_ts + 97.0}:evt-a-3"

        page_tail = await drv.list_page(limit=2, cursor=page_mid["next_cursor"], team_id="alpha")
        assert [r["event_id"] for r in page_tail["items"]] == ["evt-a-4"]
        assert page_tail["has_more"] is False
        assert page_tail["next_cursor"] is None

        page_exact_end = await drv.list_page(limit=2, offset=3, cursor=None, team_id="alpha")
        assert [r["event_id"] for r in page_exact_end["items"]] == ["evt-a-3", "evt-a-4"]
        assert page_exact_end["has_more"] is False
        assert page_exact_end["next_cursor"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_cursor",
    ["no-colon", "1234.5:", ":evt-1", "not-a-float:evt-1", "nan:evt-1", "inf:evt-1", "-inf:evt-1"],
)
async def test_strict_cursor_validation_rejects_malformed_cursors_in_list_and_search(bad_cursor: str) -> None:
    """Given a malformed cursor, both list_reports and search_reports raise ValueError."""
    async with _ReportCursorDriver() as drv:
        with pytest.raises(ValueError):
            await drv.bb.list_reports(cursor=bad_cursor)
        with pytest.raises(ValueError):
            await drv.bb.search_reports(cursor=bad_cursor)


@pytest.mark.asyncio
async def test_http_reports_list_and_search_return_400_on_invalid_cursor_and_paginate_envelope(monkeypatch) -> None:
    """Given GET /reports/list and /reports/search, invalid cursor returns HTTP 400 and valid list returns envelope."""
    monkeypatch.setattr(reports_routes, "is_tenant_iam_active", lambda: False)
    async with _ReportCursorDriver() as drv:
        base_ts = 1_700_000_000.0
        await drv.seed_reports(
            [(f"evt-http-{i}", base_ts + 50.0 - i, "alpha", "alpha-svc") for i in range(3)],
        )
        async with drv.http_client() as client:
            for bad in ("bad", "123:", "nan:evt-1", "inf:evt-1"):
                r_list_bad = await client.get("/reports/list", params={"cursor": bad})
                r_search_bad = await client.get("/reports/search", params={"cursor": bad})
                assert r_list_bad.status_code == 400, f"GET /reports/list?cursor={bad} returned {r_list_bad.status_code}"
                assert r_search_bad.status_code == 400, f"GET /reports/search?cursor={bad} returned {r_search_bad.status_code}"

            r_p1 = await client.get("/reports/list", params={"limit": 2})
            assert r_p1.status_code == 200
            body1 = r_p1.json()
            assert isinstance(body1, dict)
            assert [r["event_id"] for r in body1["items"]] == ["evt-http-0", "evt-http-1"]
            assert body1["has_more"] is True and body1["next_cursor"]

            r_p2 = await client.get("/reports/list", params={"limit": 2, "cursor": body1["next_cursor"]})
            assert r_p2.status_code == 200
            body2 = r_p2.json()
            assert [r["event_id"] for r in body2["items"]] == ["evt-http-2"]
            assert body2["has_more"] is False and body2["next_cursor"] is None


def test_ports_escalation_repository_list_reports_signature_accepts_cursor() -> None:
    """EscalationRepository.list_reports Protocol in src/state/ports.py accepts cursor: Optional[str] = None."""
    sig = inspect.signature(EscalationRepository.list_reports)
    assert "cursor" in sig.parameters, "EscalationRepository.list_reports must accept cursor parameter"
    assert sig.parameters["cursor"].default is None
    assert "dict" in str(sig.return_annotation) and "list" not in str(sig.return_annotation).lower()


def test_ui_client_get_reports_reads_items_from_paginated_envelope() -> None:
    """ui/src/api/client.ts getReports consumes the paginated {items, next_cursor, has_more} envelope."""
    client_src = (REPO_ROOT / "ui" / "src" / "api" / "client.ts").read_text(encoding="utf-8")
    match = re.search(
        r"export async function getReports\b.*?\n\}\n",
        client_src,
        flags=re.DOTALL,
    )
    assert match is not None, "getReports function not found in ui/src/api/client.ts"
    fn_body = match.group(0)
    assert "fetchApi<ReportMeta[]>" not in fn_body, "getReports still types /reports/list as bare ReportMeta[]"
    assert ".items" in fn_body, "getReports must read .items from the paginated /reports/list envelope"


def test_m7_ports_escalation_repository_list_and_search_accept_predicate() -> None:
    """M-7: EscalationRepository.list_reports and search_reports in src/state/ports.py include predicate parameter."""
    for method_name in ("list_reports", "search_reports"):
        sig = inspect.signature(getattr(EscalationRepository, method_name))
        assert "predicate" in sig.parameters, f"EscalationRepository.{method_name} must accept predicate parameter"
        assert sig.parameters["predicate"].default is None


@pytest.mark.asyncio
async def test_m16_http_reports_search_rejects_nan_and_inf_bounds_with_400(monkeypatch) -> None:
    """M-16: GET /reports/search?start_time=nan (and end_time=nan/inf/-inf) returns HTTP 400, never 500."""
    monkeypatch.setattr(reports_routes, "is_tenant_iam_active", lambda: False)
    async with _ReportCursorDriver() as drv:
        app = FastAPI()
        app.include_router(reports_routes.router)
        app.dependency_overrides[get_blackboard] = lambda: drv.bb
        app.dependency_overrides[require_tenant_read] = lambda: PrincipalContext(
            user_id="pa", email="pa@example.com", is_platform_admin=True, resolution="stateless",
        )
        async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as client:
            for params in (
                {"start_time": "nan"},
                {"end_time": "nan"},
                {"start_time": "inf"},
                {"end_time": "-inf"},
            ):
                resp = await client.get("/reports/search", params=params)
                assert resp.status_code == 400, f"GET /reports/search params={params} returned {resp.status_code} (expected 400)"


@pytest.mark.asyncio
async def test_m16_scan_report_index_handles_removed_equal_score_cursor_without_stalling() -> None:
    """M-16: _scan_report_index resumes past removed equal-score cursor items and never returns last_scanned=None past cap."""
    async with _ReportCursorDriver() as drv:
        eq_score = 1_700_000_000.0
        # 1. Small equal-score page where the cursor item expires/is deleted between pages
        await drv.seed_reports([
            (f"evt-eq-{i:02d}", eq_score, "alpha", "alpha-svc") for i in range(5, 0, -1)
        ])
        page1 = await drv.list_page(limit=2, team_id="alpha")
        assert [r["event_id"] for r in page1["items"]] == ["evt-eq-05", "evt-eq-04"]
        assert page1["next_cursor"] == f"{eq_score}:evt-eq-04"

        await drv.redis.zrem(drv.bb.REPORT_INDEX, "evt-eq-04")
        await drv.redis.delete(f"{drv.bb.REPORT_PREFIX}evt-eq-04")

        page2 = await drv.list_page(limit=2, cursor=page1["next_cursor"], team_id="alpha")
        assert [r["event_id"] for r in page2["items"]] == ["evt-eq-03", "evt-eq-02"]
        assert page2["has_more"] is True

    async with _ReportCursorDriver() as drv2:
        eq_score = 1_700_000_000.0
        # 2. >2500 equal-score foreign reports with a removed cursor item ahead of alpha report
        specs = [(f"evt-beta-{i:04d}", eq_score, "beta", "beta-svc") for i in range(2550)]
        specs.append(("evt-alpha-tail", eq_score - 1.0, "alpha", "alpha-svc"))
        await drv2.seed_reports(specs)

        results, zset_exhausted, last_scanned = await drv2.bb._scan_report_index(
            limit_needed=10,
            max_score=eq_score,
            cursor_score=eq_score,
            cursor_event_id="evt-beta-9999-removed",
            withscores=True,
            match_fn=lambda m: m.get("team_id") == "alpha",
        )
        assert zset_exhausted is False
        assert last_scanned is not None, "_scan_report_index must not return last_scanned=None past 2500 cap on removed equal-score cursor"
