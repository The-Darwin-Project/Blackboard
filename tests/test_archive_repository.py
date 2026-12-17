# BlackBoard/tests/test_archive_repository.py
# @ai-rules:
# 1. [Pattern]: Plan step-2 (VMER-2983) 4-layer ATDD -- T-3/T-4 cold-archive ports, models, sanitize, pool, repos.
# 2. [Constraint]: SUT modules are imported lazily via archive_dsl.sut() so a missing module is a per-test RED.
# 3. [Gotcha]: Live-PG cases skip unless ARCHIVE_TEST_DATABASE_URL (or IAM_TEST_DATABASE_URL) is set.
from __future__ import annotations

import inspect
import json
import os

import pytest

from tests.archive_dsl import make_event, make_event_dict, sut

LIVE_PG_URL = os.getenv("ARCHIVE_TEST_DATABASE_URL") or os.getenv("IAM_TEST_DATABASE_URL")


class TestArchiveModelFields:
    """Given the EventDocument/TurnAttachment schema, When archived, Then versioning + lineage fields exist."""

    def test_event_document_has_doc_version_followup_from_and_binary_pruned_at_defaults(self):
        from src.models import EventDocument
        raw = make_event_dict("evt-def00001")
        raw.pop("doc_version")
        doc = EventDocument(**raw)
        assert doc.doc_version == 0
        assert doc.followup_from is None
        assert doc.binary_pruned_at is None

    def test_turn_attachment_has_binary_pruned_fields(self):
        from src.models import TurnAttachment
        att = TurnAttachment(name="a.png", mime_type="image/png", kind="image")
        assert att.binary_pruned_at is None
        assert att.binary_pruned is False

    def test_doc_version_round_trips_through_json(self):
        doc = make_event("evt-dv000001", doc_version=7)
        assert json.loads(doc.model_dump_json())["doc_version"] == 7


class TestArchiveSanitize:
    """Given raw Redis JSON with NUL bytes / lone surrogates, When sanitized, Then PG-safe UTF-8 results."""

    def test_recursively_strips_nul_and_lone_surrogates_in_keys_and_values(self):
        mod = sut("src.state.archive_sanitize")
        dirty = {"a\x00b": "x\x00y", "nested": [{"k\ud800": "v\udfff", "n": 1, "f": 1.5, "t": None}], "md": "ok"}
        clean = mod.sanitize_archive_payload(dirty)
        blob = json.dumps(clean, ensure_ascii=False)
        assert "\x00" not in blob
        blob.encode("utf-8")  # lone surrogates would raise UnicodeEncodeError
        assert "ab" in clean and clean["ab"] == "xy"
        assert clean["nested"][0]["n"] == 1 and clean["nested"][0]["f"] == 1.5 and clean["nested"][0]["t"] is None
        assert clean["md"] == "ok"

    def test_does_not_mutate_input(self):
        mod = sut("src.state.archive_sanitize")
        dirty = {"v": "a\x00"}
        mod.sanitize_archive_payload(dirty)
        assert dirty == {"v": "a\x00"}


class TestArchiveModels:
    """Given cold lookups and binary turns, When modeled, Then 3-state results + att:{i} refs."""

    def test_cold_lookup_status_has_three_states_and_result_carries_event(self):
        m = sut("src.state.archive_models")
        assert {s.name for s in m.ColdLookupStatus} >= {"FOUND", "ABSENT", "UNAVAILABLE"}
        ev = make_event("evt-cl000001")
        res = m.ColdLookupResult(status=m.ColdLookupStatus.FOUND, event=ev)
        assert res.status == m.ColdLookupStatus.FOUND and res.event is ev
        miss = m.ColdLookupResult(status=m.ColdLookupStatus.UNAVAILABLE, event=None)
        assert miss.event is None

    def test_summary_json_builder_is_19_fields_without_conversation_or_binary(self):
        m = sut("src.state.archive_models")
        doc = make_event_dict("evt-sj000001", conversation=[{"turn": 1, "actor": "user", "action": "message",
                                                             "image": "data:image/png;base64,AAAA"}])
        summary = m.build_summary_json(doc)
        assert isinstance(summary, dict) and len(summary) == 19
        assert "conversation" not in summary
        assert "data:image" not in json.dumps(summary)
        assert summary.get("id", summary.get("event_id")) == "evt-sj000001"

    def test_strip_archived_binary_payloads_drops_binary_and_dedups_image_ref(self):
        m = sut("src.state.archive_models")
        data_url = "data:image/png;base64,AAAA"
        doc = make_event_dict("evt-bin00001", conversation=[{
            "turn": 1, "actor": "user", "action": "message", "image": data_url,
            "attachments": [
                {"name": "a.png", "mime_type": "image/png", "kind": "image", "data_url": data_url},
                {"name": "n.txt", "mime_type": "text/plain", "kind": "text", "text_content": "keep me"},
            ],
        }])
        out = m.strip_archived_binary_payloads(doc)
        turn = out["conversation"][0]
        assert "data:image" not in json.dumps(out)
        assert turn.get("image_ref") == "att:0"
        assert turn["attachments"][1]["text_content"] == "keep me"
        assert doc["conversation"][0]["image"] == data_url, "input must not be mutated"


class TestArchivePoolClassification:
    """Given PG outage errors, When the RO pool classifies them, Then 42P01/3D000/timeouts == UNAVAILABLE."""

    def test_undefined_table_missing_db_and_timeout_are_unavailable(self):
        import asyncpg.exceptions as pgx
        pool = sut("src.state.archive_pool")
        assert pool.is_archive_unavailable(pgx.UndefinedTableError("closed_events"))
        assert pool.is_archive_unavailable(pgx.InvalidCatalogNameError("darwin_events"))
        assert pool.is_archive_unavailable(TimeoutError())
        assert not pool.is_archive_unavailable(ValueError("bad input"))

    def test_pool_class_exposes_read_only_settings(self):
        pool = sut("src.state.archive_pool")
        assert hasattr(pool, "ArchiveDatabasePool")
        src = inspect.getsource(pool)
        assert "default_transaction_read_only" in src and "statement_timeout" in src


class TestArchivePorts:
    """Given the hexagonal ports, When extended, Then get_event signature is unchanged and archive ports exist."""

    def test_event_repository_keeps_get_event_signature_and_adds_hot_and_stamps(self):
        from src.state import ports
        sig = inspect.signature(ports.EventRepository.get_event)
        assert list(sig.parameters) == ["self", "event_id"]
        assert hasattr(ports.EventRepository, "get_event_hot")
        assert hasattr(ports.EventRepository, "get_tenant_stamps")

    def test_in_memory_repos_satisfy_runtime_checkable_archive_ports(self):
        from src.state import ports
        mem = sut("src.state.archive_repo_memory")
        assert isinstance(mem.InMemoryEventArchiveRepository(), ports.EventArchiveRepository)
        assert isinstance(mem.InMemoryReportArchiveRepository(), ports.ReportArchiveRepository)


class TestInMemoryArchiveRepository:
    """Given the in-memory adapter (contract twin of PG), When upserting, Then doc_version guards + 3-state reads."""

    async def test_upsert_guards_doc_version_and_get_event_returns_found_or_absent(self):
        mem, m = sut("src.state.archive_repo_memory"), sut("src.state.archive_models")
        repo = mem.InMemoryEventArchiveRepository()
        assert await repo.upsert_event(make_event("evt-mem00001", doc_version=3)) is True
        assert await repo.upsert_event(make_event("evt-mem00001", doc_version=2, service="older")) is False
        found = await repo.get_event("evt-mem00001")
        assert found.status == m.ColdLookupStatus.FOUND and found.event.doc_version == 3
        assert found.event.service == "svc-a"
        absent = await repo.get_event("evt-missing1")
        assert absent.status == m.ColdLookupStatus.ABSENT and absent.event is None

    async def test_get_tenant_stamps_batches_by_id(self):
        mem = sut("src.state.archive_repo_memory")
        repo = mem.InMemoryEventArchiveRepository()
        await repo.upsert_event(make_event("evt-st000001", workspace_scope="private", created_by_email="a@x.io"))
        stamps = await repo.get_tenant_stamps(["evt-st000001", "evt-nope0001"])
        stamp = stamps["evt-st000001"]
        scope = stamp["workspace_scope"] if isinstance(stamp, dict) else stamp.workspace_scope
        assert scope == "private"
        assert stamps.get("evt-nope0001") is None

    async def test_report_insert_if_absent_is_idempotent(self):
        mem = sut("src.state.archive_repo_memory")
        repo = mem.InMemoryReportArchiveRepository()
        report = {"id": "rpt-000001", "event_id": "evt-r0000001", "markdown": "# r"}
        assert await repo.insert_report_if_absent(report) is True
        assert await repo.insert_report_if_absent({**report, "markdown": "# changed"}) is False
        got = await repo.get_report("rpt-000001")
        assert (got["markdown"] if isinstance(got, dict) else got.markdown) == "# r"


@pytest.mark.skipif(not LIVE_PG_URL, reason="live PG archive tests need ARCHIVE_TEST_DATABASE_URL/IAM_TEST_DATABASE_URL")
class TestLivePgArchiveRepository:
    """Given a real PG16, When the PG adapter upserts, Then doc_version guard + NUL-safe JSONB hold."""

    async def test_pg_upsert_doc_version_guard_and_cold_read(self):
        pool_mod, repo_mod = sut("src.state.archive_pool"), sut("src.state.archive_repo_pg")
        m = sut("src.state.archive_models")
        pool = pool_mod.ArchiveDatabasePool(dsn=LIVE_PG_URL, read_only=False)
        repo = repo_mod.PgEventArchiveRepository(pool)
        await repo.ensure_schema()
        ev = make_event("evt-livepg01", doc_version=5, service="nul\x00svc")
        assert await repo.upsert_event(ev) is True
        assert await repo.upsert_event(make_event("evt-livepg01", doc_version=4)) is False
        res = await repo.get_event("evt-livepg01")
        assert res.status == m.ColdLookupStatus.FOUND and res.event.doc_version == 5
        await pool.close()
