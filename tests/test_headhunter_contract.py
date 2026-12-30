# BlackBoard/tests/test_headhunter_contract.py
# @ai-rules:
# 1. [Pattern]: 4-Layer Farley ATDD Contract Suite (T-19) exercising the full multi-head pipeline
#    poll_work_items -> fetch_context -> _build_analysis_prompt -> analyze_and_plan ->
#    create_platform_event -> build_event_header -> post_feedback + get_platform_snapshot.
# 2. [Constraint]: Zero live network or Redis; HTTP via httpx.MockTransport and state via JSON-roundtripped
#    in-memory Blackboard store proving Redis EventDocument schema compatibility.
"""
4-Layer Farley ATDD Contract Suite (T-19)
Multi-head Headhunter pipeline contract for GitLab MR and GitHub PR + VcsWorkItem/VcsContext.
"""
from __future__ import annotations

import json
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from src.agents.headhunter import Headhunter
from src.agents.headhunter_models import PlatformSnapshot, VcsContext, VcsWorkItem
from src.agents.headhunter_port import VcsPlatformPort
from src.agents.llm.prompt import build_event_header
from src.models import ConversationTurn, EventDocument, EventEvidence, EventInput, EventStatus


# =============================================================================
# Layer 3: Protocol Drivers (In-Memory JSON-Roundtripping Blackboard & HTTP)
# =============================================================================


class InMemoryContractBlackboard:
    """In-memory BlackboardState double that serializes EventDocument through JSON."""

    def __init__(self) -> None:
        self._events_json: dict[str, str] = {}
        self._active: dict[str, str] = {}
        self._waiting: set[str] = set()
        self._feedback_sent: set[str] = set()
        self._feedback_note_sent: set[str] = set()
        self._gitlab_mr_sha: dict[tuple[int, int], str] = {}
        self._github_pr_sha: dict[tuple[str, str, int], str] = {}
        self._counter = 0
        self.redis = AsyncMock()
        self.redis.get = AsyncMock(return_value=None)
        self.redis.set = AsyncMock(return_value=True)

    async def create_event(
        self,
        *,
        source: str,
        service: str,
        reason: str,
        evidence: EventEvidence,
    ) -> str:
        self._counter += 1
        eid = f"evt-contract-{self._counter:04d}"
        doc = EventDocument(
            id=eid,
            source=source,
            service=service,
            status=EventStatus.NEW,
            event=EventInput(reason=reason, evidence=evidence),
        )
        self._events_json[eid] = doc.model_dump_json()
        self._active[eid] = "new"
        return eid

    async def get_event(self, event_id: str) -> EventDocument | None:
        raw = self._events_json.get(event_id)
        if not raw:
            return None
        return EventDocument.model_validate_json(raw)

    async def save_event(self, doc: EventDocument) -> None:
        self._events_json[doc.id] = doc.model_dump_json()

    async def get_active_events(self) -> list[str]:
        return list(self._active.keys())

    async def get_active_events_with_status(self) -> dict[str, str]:
        return dict(self._active)

    async def get_waiting_approval_events(self) -> list[str]:
        return list(self._waiting)

    async def list_gitlab_queue(self) -> list[dict]:
        return []

    async def remove_gitlab_queue(self, project_id: int, mr_iid: int) -> bool:
        return True

    async def is_feedback_sent(self, event_id: str) -> bool:
        return event_id in self._feedback_sent

    async def mark_feedback_sent(self, event_id: str) -> None:
        self._feedback_sent.add(event_id)

    async def is_feedback_note_sent(self, event_id: str) -> bool:
        return event_id in self._feedback_note_sent

    async def mark_feedback_note_sent(self, event_id: str) -> None:
        self._feedback_note_sent.add(event_id)

    async def set_gitlab_mr_sha(self, project_id: int, mr_iid: int, sha: str) -> None:
        self._gitlab_mr_sha[(int(project_id), int(mr_iid))] = sha

    async def get_gitlab_mr_sha(self, project_id: int, mr_iid: int) -> str | None:
        return self._gitlab_mr_sha.get((int(project_id), int(mr_iid)))

    async def set_github_pr_sha(self, owner: str, repo: str, pr_number: int, sha: str) -> None:
        self._github_pr_sha[(owner, repo, int(pr_number))] = sha

    async def get_github_pr_sha(self, owner: str, repo: str, pr_number: int) -> str | None:
        return self._github_pr_sha.get((owner, repo, int(pr_number)))

    async def clear_event_approval(self, event_id: str) -> None:
        doc = await self.get_event(event_id)
        if doc:
            doc.approved_by = None
            doc.approved_mr_id = None
            doc.approved_mr_sha = None
            doc.approval_requested_sha = None
            await self.save_event(doc)


def _make_gitlab_transport(captured: dict) -> httpx.MockTransport:
    def _handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        captured["requests"].append((request.method, path))
        if request.method == "GET" and path == "/api/v4/todos":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": 701,
                        "action_name": "review_requested",
                        "created_at": "2026-09-01T00:00:00Z",
                        "target_url": "https://gitlab.example.com/group/repo/-/merge_requests/42",
                        "project": {"id": 100, "path_with_namespace": "group/repo"},
                        "target": {
                            "iid": 42,
                            "title": "Fix contract pipeline",
                            "state": "opened",
                            "merge_status": "can_be_merged",
                            "source_branch": "feat/contract",
                            "target_branch": "main",
                            "description": "MR body",
                            "author": {"username": "alice"},
                            "labels": ["ci"],
                            "sha": "abc1234567890abcdef1234567890abcdef12345",
                        },
                    }
                ],
            )
        if request.method == "GET" and path == "/api/v4/projects/100/merge_requests/42":
            return httpx.Response(
                200,
                json={
                    "iid": 42,
                    "title": "Fix contract pipeline",
                    "state": "opened",
                    "detailed_merge_status": "mergeable",
                    "sha": "abc1234567890abcdef1234567890abcdef12345",
                },
            )
        if request.method == "GET" and path == "/api/v4/projects/100/merge_requests/42/diffs":
            return httpx.Response(200, json=[{"new_path": "src/main.py"}])
        if request.method == "GET" and path == "/api/v4/projects/100/merge_requests/42/pipelines":
            return httpx.Response(200, json=[{"id": 9001, "status": "success"}])
        if request.method == "GET" and path == "/api/v4/projects/100/merge_requests/42/notes":
            return httpx.Response(200, json=[])
        if request.method == "POST" and path == "/api/v4/projects/100/merge_requests/42/notes":
            captured["posted_notes"].append(json.loads(request.content.decode()))
            return httpx.Response(201, json={"id": 888})
        if request.method == "POST" and path == "/api/v4/todos/701/mark_as_done":
            captured["marked_done"].append(701)
            return httpx.Response(200, json={"id": 701, "state": "done"})
        return httpx.Response(404, json={"error": f"unhandled {request.method} {path}"})

    return httpx.MockTransport(_handler)


def _make_github_transport(captured: dict) -> httpx.MockTransport:
    head_sha = "11223344556677889900aabbccddeeff11223344"

    def _handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        captured["requests"].append((request.method, path))
        if request.method == "GET" and path == "/repos/org/repo/pulls":
            return httpx.Response(
                200,
                json=[
                    {
                        "number": 77,
                        "title": "Fix GitHub contract",
                        "state": "open",
                        "user": {"login": "octocat"},
                        "labels": [{"name": "darwin-review"}],
                        "html_url": "https://github.com/org/repo/pull/77",
                        "created_at": "2026-09-01T00:00:00Z",
                        "head": {"sha": head_sha, "ref": "feat/gh"},
                        "base": {"ref": "main"},
                        "draft": False,
                    }
                ],
            )
        if request.method == "GET" and path == "/repos/org/repo/pulls/77":
            return httpx.Response(
                200,
                json={
                    "number": 77,
                    "title": "Fix GitHub contract",
                    "state": "open",
                    "merged": False,
                    "draft": False,
                    "mergeable": True,
                    "mergeable_state": "clean",
                    "body": "PR description",
                    "head": {"sha": head_sha, "ref": "feat/gh"},
                    "base": {"ref": "main"},
                    "html_url": "https://github.com/org/repo/pull/77",
                },
            )
        if request.method == "GET" and path == "/repos/org/repo/pulls/77/files":
            return httpx.Response(200, json=[{"filename": "src/app.py"}])
        if request.method == "GET" and path == f"/repos/org/repo/commits/{head_sha}/check-runs":
            return httpx.Response(200, json={"check_runs": [{"name": "ci", "conclusion": "success", "status": "completed"}]})
        if request.method == "GET" and path == f"/repos/org/repo/commits/{head_sha}/status":
            return httpx.Response(200, json={"state": "success", "statuses": []})
        if request.method == "GET" and path == "/repos/org/repo/issues/77/comments":
            return httpx.Response(200, json=[])
        if request.method == "GET" and path == "/repos/org/repo/pulls/77/reviews":
            return httpx.Response(200, json=[])
        if request.method == "GET" and path == "/repos/org/repo/pulls/77/comments":
            return httpx.Response(200, json=[])
        if request.method == "POST" and path == "/repos/org/repo/issues/77/labels":
            payload = json.loads(request.content.decode())
            captured["added_labels"].extend(payload.get("labels", []))
            return httpx.Response(200, json=[])
        if request.method == "DELETE" and path.startswith("/repos/org/repo/issues/77/labels/"):
            captured["removed_labels"].append(path.rsplit("/", 1)[-1])
            return httpx.Response(200, json=[])
        if request.method == "POST" and path == "/repos/org/repo/issues/77/comments":
            captured["posted_comments"].append(json.loads(request.content.decode())["body"])
            return httpx.Response(201, json={"id": 999})
        return httpx.Response(404, json={"error": f"unhandled {request.method} {path}"})

    return httpx.MockTransport(_handler)


class MultiHeadContractDSL:
    """Layer 2 Domain DSL for end-to-end Headhunter contract execution."""

    def __init__(self, bb: InMemoryContractBlackboard, hh: Headhunter) -> None:
        self.bb = bb
        self.hh = hh
        self.items: list = []
        self.context: object = None
        self.prompt: str = ""
        self.plan_text: str = ""
        self.event_id: str = ""
        self.event: EventDocument | None = None
        self.header: str = ""
        self.snapshot: PlatformSnapshot | None = None

    async def execute_full_lifecycle(self, adapter: VcsPlatformPort) -> None:
        assert isinstance(adapter, VcsPlatformPort)
        self.items = list(await adapter.poll_work_items())
        assert len(self.items) == 1

        self.context = await adapter.fetch_context(self.items[0])
        assert self.context is not None

        self.prompt = self.hh._build_analysis_prompt(self.context)
        assert "Produce a YAML frontmatter work plan." in self.prompt

        si = adapter.load_triage_instruction()
        self.plan_text = await self.hh.analyze_and_plan(self.context, si)
        assert "plan:" in self.plan_text

        self.event_id = await adapter.create_platform_event(self.items[0], self.plan_text, self.context)
        assert self.event_id.startswith("evt-")

        self.event = await self.bb.get_event(self.event_id)
        assert self.event is not None

        self.header = build_event_header(self.event)
        assert self.event_id in self.header

        # Simulate Brain closing the event and Headhunter delivering feedback
        self.event.conversation.append(
            ConversationTurn(turn=1, actor="brain", action="close", result="Done", evidence="resolved")
        )
        await self.bb.save_event(self.event)
        await adapter.post_feedback(self.event)
        assert await self.bb.is_feedback_sent(self.event_id)

        self.snapshot = adapter.get_platform_snapshot()
        assert isinstance(self.snapshot, PlatformSnapshot)


# =============================================================================
# Layer 1: Domain Scenarios (T-19)
# =============================================================================


class TestHeadhunterMultiHeadContractT19:
    """Layer 1-4 ATDD contract scenarios across GitLab MR and GitHub PR heads."""

    @pytest.mark.asyncio
    async def test_t19a_gitlab_mr_end_to_end_pipeline_and_snapshot_contract(self):
        """Given mocked GitLab HTTP API + in-memory JSON-roundtripping Blackboard
        When poll_work_items -> fetch_context -> _build_analysis_prompt -> analyze_and_plan ->
             create_platform_event -> build_event_header -> post_feedback -> get_platform_snapshot execute
        Then all seams complete with zero key drift and live mr_sha + feedback persisted."""
        bb = InMemoryContractBlackboard()
        captured = {"requests": [], "posted_notes": [], "marked_done": []}
        transport = _make_gitlab_transport(captured)
        fake_client = httpx.AsyncClient(transport=transport)

        mock_adapter = MagicMock()
        mock_adapter.generate = AsyncMock(
            return_value=SimpleNamespace(
                text="---\nplan: \"Investigate MR !42\"\nrisk: low\nsteps:\n  - id: \"1\"\n    agent: developer\n    summary: \"Check CI\"\n---",
                usage=SimpleNamespace(input_tokens=10, output_tokens=10, total_tokens=20),
            )
        )

        with patch.dict(
            os.environ,
            {
                "HEADHUNTER_ENABLED": "true",
                "GITLAB_HOST": "gitlab.example.com",
                "HEADHUNTER_MAINTAINERS": "maint@example.com",
                "GCP_PROJECT": "test-proj",
            },
            clear=False,
        ):
            with patch("src.utils.vcs_approval.resolve_ca_bundle", return_value=True):
                hh = Headhunter(bb, gitlab_enabled=True)
                hh._adapter = mock_adapter
                hh._gitlab._get_token = MagicMock(return_value="fake-gl-token")
                hh._gitlab._client = fake_client

                dsl = MultiHeadContractDSL(bb, hh)
                try:
                    await dsl.execute_full_lifecycle(hh._gitlab)
                finally:
                    await fake_client.aclose()

        assert dsl.event is not None
        assert dsl.event.event.evidence.gitlab_context["mr_iid"] == 42
        assert dsl.event.event.evidence.gitlab_context["todo_id"] == 701
        assert "MR: !42" in dsl.header
        assert "Project: " in dsl.header
        assert captured["marked_done"] == [701]
        assert len(captured["posted_notes"]) == 1
        assert await bb.get_gitlab_mr_sha(100, 42) == "abc1234567890abcdef1234567890abcdef12345"
        assert dsl.snapshot is not None
        assert dsl.snapshot.platform == "gitlab"

    @pytest.mark.asyncio
    async def test_t19b_github_pr_end_to_end_pipeline_and_snapshot_contract(self):
        """Given mocked GitHub HTTP API + in-memory JSON-roundtripping Blackboard
        When poll_work_items -> fetch_context -> _build_analysis_prompt -> analyze_and_plan ->
             create_platform_event -> build_event_header -> post_feedback -> get_platform_snapshot execute
        Then all seams complete with zero key drift, label swaps, and pr_sha persistence."""
        bb = InMemoryContractBlackboard()
        captured = {"requests": [], "added_labels": [], "removed_labels": [], "posted_comments": []}
        transport = _make_github_transport(captured)
        fake_http = httpx.AsyncClient(transport=transport, base_url="https://api.github.com")

        async def _gh_get(url, **kw):
            return await fake_http.get(url, params=kw.get("params"))

        async def _gh_post(url, **kw):
            return await fake_http.post(url, json=kw.get("json"))

        async def _gh_delete(url, **kw):
            return await fake_http.delete(url)

        gh_client = MagicMock()
        gh_client.get = AsyncMock(side_effect=_gh_get)
        gh_client.post = AsyncMock(side_effect=_gh_post)
        gh_client.delete = AsyncMock(side_effect=_gh_delete)

        fake_manager = MagicMock()
        fake_manager.get_clients_with_repos = AsyncMock(return_value=[("inst-1", gh_client, ["org/repo"])])
        fake_manager.get_client_for_repo = AsyncMock(return_value=("inst-1", gh_client))
        fake_manager.get_client_for = AsyncMock(return_value=gh_client)

        mock_adapter = MagicMock()
        mock_adapter.generate = AsyncMock(
            return_value=SimpleNamespace(
                text="---\nplan: \"Review PR #77\"\nrisk: low\nsteps:\n  - id: \"1\"\n    agent: developer\n    summary: \"Review\"\n---",
                usage=SimpleNamespace(input_tokens=10, output_tokens=10, total_tokens=20),
            )
        )

        with patch.dict(
            os.environ,
            {
                "HEADHUNTER_GITHUB_ENABLED": "true",
                "HEADHUNTER_GITHUB_REPOS": "org/repo",
                "HEADHUNTER_MAINTAINERS": "maint@example.com",
                "GCP_PROJECT": "test-proj",
            },
            clear=False,
        ):
            hh = Headhunter(bb, gitlab_enabled=False)
            hh._adapter = mock_adapter
            hh._github._manager = fake_manager
            hh._github._repos = ["org/repo"]

            dsl = MultiHeadContractDSL(bb, hh)
            try:
                await dsl.execute_full_lifecycle(hh._github)
            finally:
                await fake_http.aclose()

        assert dsl.event is not None
        assert dsl.event.event.evidence.github_context["pr_number"] == 77
        assert "PR: #77" in dsl.header
        assert "Repo: org/repo" in dsl.header
        assert "darwin-active" in captured["added_labels"]
        assert "darwin-done" in captured["added_labels"]
        assert await bb.get_github_pr_sha("org", "repo", 77) == "11223344556677889900aabbccddeeff11223344"
        assert dsl.snapshot is not None
        assert dsl.snapshot.platform == "github"

    @pytest.mark.asyncio
    async def test_t19c_typed_vcs_models_and_legacy_redis_event_backward_compat(self):
        """Given canonical VcsWorkItem/VcsContext and legacy Redis EventDocument JSON (todo_id + issue body)
        When flowing through _build_analysis_prompt, analyze_and_plan, and build_event_header
        Then zero key drift occurs and legacy Redis payloads deserialize and render cleanly."""
        work_item = VcsWorkItem(
            platform="gitlab",
            item_kind="mr",
            item_id=42,
            project_ref="group/repo",
            title="Typed MR",
            author="alice",
            action="review_requested",
            ci_status="success",
            head_sha="abc123",
            url="https://gitlab.example.com/group/repo/-/merge_requests/42",
        )
        ctx = VcsContext(
            platform="gitlab",
            item_kind="mr",
            item_id=42,
            project_ref="group/repo",
            title=work_item.title,
            description="Typed description",
            author=work_item.author,
            source_branch="feat/a",
            target_branch="main",
            head_sha=work_item.head_sha,
            state="opened",
            ci_status="success",
            url=work_item.url,
            raw={"action_name": "review_requested", "merge_status": "can_be_merged"},
        )
        hh = Headhunter(MagicMock(), gitlab_enabled=False)
        prompt = hh._build_analysis_prompt(ctx)
        assert "MR: Typed MR" in prompt
        assert "Project: group/repo" in prompt
        assert "Typed description" in prompt

        legacy_json = json.dumps(
            {
                "id": "evt-legacy-01",
                "source": "headhunter",
                "service": "repo",
                "status": "active",
                "event": {
                    "reason": "Legacy plan",
                    "evidence": {
                        "display_text": "GitLab MR !12",
                        "source_type": "headhunter",
                        "domain": "complicated",
                        "severity": "info",
                        "gitlab_context": {
                            "todo_id": 555,
                            "project_id": 9,
                            "project_path": "org/legacy",
                            "mr_iid": 12,
                            "mr_title": "Legacy MR",
                            "mr_description": "Legacy body",
                            "author": "bob",
                            "pipeline_status": "success",
                        },
                    },
                },
            }
        )
        doc = EventDocument.model_validate_json(legacy_json)
        assert doc.approval_requested_sha is None
        assert doc.event.evidence.gitlab_context["todo_id"] == 555
        header = build_event_header(doc)
        assert "Legacy MR" in header
        assert "Legacy body" in header

        legacy_issue_json = json.dumps(
            {
                "id": "evt-legacy-issue-01",
                "source": "headhunter",
                "service": "BlackBoard",
                "subject_type": "github_issue",
                "status": "active",
                "event": {
                    "reason": "Legacy issue plan",
                    "evidence": {
                        "display_text": "GitHub Issue #233",
                        "source_type": "headhunter",
                        "domain": "complicated",
                        "severity": "info",
                        "github_issue_context": {
                            "owner": "The-Darwin-Project",
                            "repo": "BlackBoard",
                            "issue_number": 233,
                            "title": "Legacy Issue Title",
                            "body": "Legacy issue body text",
                            "author": "octocat",
                            "html_url": "https://github.com/The-Darwin-Project/BlackBoard/issues/233",
                        },
                    },
                },
            }
        )
        issue_doc = EventDocument.model_validate_json(legacy_issue_json)
        assert issue_doc.approval_requested_sha is None
        assert issue_doc.event.evidence.github_issue_context["body"] == "Legacy issue body text"
        issue_header = build_event_header(issue_doc)
        assert "GitHub Issue: #233" in issue_header
        assert "Legacy Issue Title" in issue_header
        assert "Legacy issue body text" in issue_header


# =============================================================================
# Layer 1: Shared Closing Receipt & Quick-Action Neutralization (T-8, T-12)
# =============================================================================


class TestBuildFeedbackCommentContractT8:
    """T-8: Shared zero-import build_feedback_comment() parity and edge cases."""

    @staticmethod
    def _make_turn(
        turn: int,
        actor: str,
        action: str,
        *,
        result: str | None = None,
        thoughts: str | None = None,
        timestamp: object = None,
    ):
        return SimpleNamespace(
            turn=turn,
            actor=actor,
            action=action,
            result=result,
            thoughts=thoughts,
            timestamp=timestamp,
        )

    def test_build_feedback_comment_parity_and_header(self):
        """Given an event with mixed actors, >5 execute turns, # headings, >150-char result, and
        single-digit UTC timestamp
        When build_feedback_comment() runs for shared util, GitLab, and GitHub
        Then all three match verbatim with exact **Darwin** ({turns} turns) header and :02d padding."""
        import src.agents.headhunter_utils as hh_utils
        from src.agents.headhunter_github import GitHubPlatform
        from src.agents.headhunter_gitlab import GitLabPlatform

        long_line = "# " + ("x" * 200)
        turns = [
            self._make_turn(1, "user", "comment", result="ignore user"),
            self._make_turn(2, "brain", "plan", result="ignore brain"),
            self._make_turn(3, "developer", "execute", result=f"{long_line}\nsecond", timestamp=65.9),
            self._make_turn(4, "developer", "execute", result="step 2", timestamp=3665.2),
            self._make_turn(5, "developer", "execute", result="step 3", timestamp=7325),
            self._make_turn(6, "developer", "execute", result="step 4", timestamp=10985),
            self._make_turn(7, "developer", "execute", result="step 5", timestamp=14645),
            self._make_turn(8, "developer", "execute", result="step 6 capped", timestamp=18305),
            self._make_turn(9, "brain", "close", thoughts="Final summary"),
        ]
        ev = SimpleNamespace(id="evt-t8-parity", conversation=turns)

        shared = hh_utils.build_feedback_comment(ev, "resolved")
        gl = GitLabPlatform._build_feedback_comment(ev, "resolved")
        gh = GitHubPlatform._build_feedback_comment(ev, "resolved")

        assert shared == gl
        assert shared == gh
        assert shared.startswith("**Darwin** (9 turns)")
        assert "[evt-" not in shared
        assert "\nFinal summary" in shared
        assert "\n**Trace (UTC):**" in shared
        assert "- `00:01` " + ("x" * 150) in shared
        assert "#" not in shared.split("**Trace (UTC):**", 1)[1]
        assert "step 6 capped" not in shared
        trace_lines = [ln for ln in shared.split("**Trace (UTC):**", 1)[1].splitlines() if ln.startswith("- ")]
        assert len(trace_lines) == 5

    @pytest.mark.parametrize("ts", [0, None, False, True, float("nan"), float("inf")])
    def test_build_feedback_comment_timestamp_edge_cases(self, ts):
        """Given edge timestamp values (0, None, bool, NaN, inf)
        When build_feedback_comment() formats an execute turn
        Then it never raises and omits the timestamp gracefully."""
        import src.agents.headhunter_utils as hh_utils

        ev = SimpleNamespace(
            id="evt-t8-ts",
            conversation=[
                self._make_turn(1, "developer", "execute", result="ran check", timestamp=ts),
                self._make_turn(2, "brain", "close", thoughts="done"),
            ],
        )
        out = hh_utils.build_feedback_comment(ev, "resolved")
        assert "- `` ran check" in out

    def test_build_feedback_comment_empty_conversation_and_none_thoughts(self):
        """Given empty conversation or close_turn with thoughts=None
        When build_feedback_comment() runs
        Then header renders cleanly without None text or Trace block."""
        import src.agents.headhunter_utils as hh_utils

        empty_ev = SimpleNamespace(id="evt-t8-empty", conversation=[])
        assert hh_utils.build_feedback_comment(empty_ev, "") == "**Darwin** (0 turns)"

        none_ev = SimpleNamespace(
            id="evt-t8-none",
            conversation=[self._make_turn(1, "brain", "close", thoughts=None)],
        )
        assert hh_utils.build_feedback_comment(none_ev, "resolved") == "**Darwin** (1 turns)"

    def test_headhunter_utils_ast_imports_strictly_bounded(self):
        """Given src/agents/headhunter_utils.py
        When parsed with ast
        Then imports remain strictly within {__future__, os, re} with zero relative imports."""
        import ast
        from pathlib import Path

        path = Path(__file__).parent.parent / "src" / "agents" / "headhunter_utils.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 0
                if node.module:
                    imported.add(node.module.split(".")[0])
        assert imported <= {"__future__", "os", "re"}


class TestSanitizeVcsTextQuickActionNeutralizationT12:
    """T-12: Second-order quick-action neutralization in _sanitize_vcs_text & build_feedback_comment."""

    def test_sanitize_vcs_text_escapes_line_leading_quick_actions(self):
        """Given line-leading /merge, /approve, /lgtm, /close commands
        When _sanitize_vcs_text(..., single_line=False) runs
        Then each command is backslash-escaped without breaking mid-line paths."""
        import re
        import src.agents.headhunter_utils as hh_utils

        raw = "/merge\n  /approve\n\t/lgtm\n/close\nsee /path/to/file and foo /merge"
        out = hh_utils._sanitize_vcs_text(raw, single_line=False)
        assert re.search(r"(?m)^[^\S\r\n]*/(?:merge|approve|lgtm|close)\b", out) is None
        assert "\\/merge" in out
        assert "  \\/approve" in out
        assert "\t\\/lgtm" in out
        assert "\\/close" in out
        assert "see /path/to/file and foo /merge" in out

    @pytest.mark.parametrize(
        "sep",
        ["\r", "\x0b", "\x0c", "\u0085", "\u2028", "\u2029"],
    )
    def test_sanitize_vcs_text_normalizes_alt_line_separators(self, sep):
        """Given alternative Unicode/control line separators before /merge
        When _sanitize_vcs_text() runs
        Then multi-line normalizes to newline and escapes; single_line collapses to space."""
        import re
        import src.agents.headhunter_utils as hh_utils

        raw = f"note{sep}/merge"
        multi = hh_utils._sanitize_vcs_text(raw, single_line=False)
        assert sep not in multi
        assert multi == "note\n\\/merge"
        assert re.search(r"(?m)^[^\S\r\n]*/merge\b", multi) is None

        single = hh_utils._sanitize_vcs_text(raw, single_line=True)
        assert sep not in single
        assert "\n" not in single
        assert single == "note /merge"
        assert re.search(r"(?m)^[^\S\r\n]*/merge\b", single) is None

    @pytest.mark.parametrize("invis", ["\u200b", "\U000e0001"])
    def test_sanitize_vcs_text_strips_invisibles_including_plane14_before_escape(self, invis):
        """Given invisible chars (including plane-14 tag chars) preceding /merge
        When _sanitize_vcs_text() runs
        Then invisibles are stripped before backslash-escaping /merge."""
        import src.agents.headhunter_utils as hh_utils

        out = hh_utils._sanitize_vcs_text(f"{invis}/merge", single_line=False)
        assert invis not in out
        assert out == "\\/merge"

    def test_sanitize_vcs_text_odd_backtick_lines_still_escape(self):
        """Given an unmatched backtick on a preceding line
        When _sanitize_vcs_text() runs
        Then /merge on the next line is still backslash-escaped without altering backtick parity."""
        import src.agents.headhunter_utils as hh_utils

        raw = "`/foo\n/merge"
        out = hh_utils._sanitize_vcs_text(raw, single_line=False)
        assert out == "`/foo\n\\/merge"
        assert out.endswith("\n\\/merge")
        assert out.count("`") == 1

    def test_build_feedback_comment_neutralizes_close_summary_and_actions(self):
        """Given closing thoughts and execute actions quoting quick actions and bypass chars
        When build_feedback_comment() runs
        Then neither close_summary nor trace actions contain unescaped line-leading commands."""
        import re
        import src.agents.headhunter_utils as hh_utils

        ev = SimpleNamespace(
            id="evt-t12-receipt",
            conversation=[
                SimpleNamespace(
                    turn=1, actor="developer", action="execute",
                    result="/merge\nsecond line", thoughts=None, timestamp=120,
                ),
                SimpleNamespace(
                    turn=2, actor="developer", action="execute",
                    result="\r/close\u2028/lgtm", thoughts=None, timestamp=180,
                ),
                SimpleNamespace(
                    turn=3, actor="developer", action="execute",
                    result="\U000e0001/approve", thoughts=None, timestamp=240,
                ),
                SimpleNamespace(
                    turn=4, actor="brain", action="close",
                    result=None,
                    thoughts=(
                        "D-4 error:\n/merge\r/approve\x0b/lgtm\x0c/close"
                        "\u0085/merge\u2028/merge\u2029/merge\n\u200b/close\n\U000e0001/merge\n`/foo\n/merge"
                    ),
                    timestamp=300,
                ),
            ],
        )
        out = hh_utils.build_feedback_comment(ev, "resolved")
        assert re.search(r"(?m)^[^\S\r\n]*/(?:merge|approve|lgtm|close)\b", out) is None
        for bad in ("\r", "\x0b", "\x0c", "\u0085", "\u2028", "\u2029", "\u200b", "\U000e0001"):
            assert bad not in out
        assert "\\/merge" in out
        assert "\\/approve" in out
        assert "\\/lgtm" in out
        assert "\\/close" in out

    def test_sanitize_vcs_text_preserves_paragraph_breaks_multiline(self):
        """C6-2: multi-line mode preserves \\n\\n paragraph breaks and normalizes \\r\\n\\r\\n."""
        import src.agents.headhunter_utils as hh_utils

        assert hh_utils._sanitize_vcs_text("para1\n\npara2", single_line=False) == "para1\n\npara2"
        assert hh_utils._sanitize_vcs_text("para1\r\n\r\npara2", single_line=False) == "para1\n\npara2"
        assert hh_utils._sanitize_vcs_text("para1\n\npara2", single_line=True) == "para1 para2"

    def test_sanitize_vcs_text_redacts_secrets_and_preserves_bearer_prose(self):
        """R6-2/R5-3/C6-3: redacts tokens (incl. ZW-obfuscated & Bearer [REDACTED]eyJ...) while keeping prose."""
        import src.agents.headhunter_utils as hh_utils

        gh_tok = "ghp" + "_AbCdEf1234567890"
        gh_pat = "github" + "_pat_11AAABBBCCC_xyz"
        gl_tok = ("glpat" + "-") + "SecretToken_999"
        gl_dot = "glpat" + ".01.123456789"
        gl_runner = "GR1348941" + "AbCdEf_1234"
        pem_hdr = "-----BEGIN RSA" + " PRIVATE KEY-----"
        bearer_jwt = "Bearer " + "eyJhbGciOiJIUzI1NiJ9.payload123"
        bearer_bypass = "Bearer [REDACTED]" + "eyJhbGciOiJIUzI1NiJ9.payload123"
        zw_tok = "gh\u200bp" + "_Obfuscated999"

        for secret in (gh_tok, gh_pat, gl_tok, gl_dot, gl_runner, pem_hdr, zw_tok):
            out = hh_utils._sanitize_vcs_text(f"err: {secret}", single_line=False)
            assert secret not in out
            assert "[REDACTED]" in out

        assert hh_utils._sanitize_vcs_text(bearer_jwt) == "Bearer [REDACTED]"
        assert hh_utils._sanitize_vcs_text(bearer_bypass) == "Bearer [REDACTED]"

        for prose in (
            "missing bearer token",
            "Authorization: Bearer <token>",
            "Bearer [REDACTED]",
            "Missing Bearer authentication_header check",
        ):
            assert hh_utils._sanitize_vcs_text(prose) == prose

        ev = SimpleNamespace(
            id="evt-c6-3-secrets",
            conversation=[
                SimpleNamespace(
                    turn=1, actor="developer", action="execute",
                    result=f"curl {gh_tok} {bearer_bypass}", thoughts=None, timestamp=60,
                ),
                SimpleNamespace(
                    turn=2, actor="developer", action="execute",
                    result=12345, thoughts=None, timestamp=120,
                ),
                SimpleNamespace(
                    turn=3, actor="brain", action="close",
                    result=None, thoughts=f"leaked {gl_tok} and {pem_hdr}", timestamp=180,
                ),
            ],
        )
        rendered = hh_utils.build_feedback_comment(ev)
        for leak in (gh_tok, gl_tok, pem_hdr, "eyJhbGciOiJIUzI1NiJ9"):
            assert leak not in rendered
        assert "12345" in rendered

    def test_build_feedback_comment_truncates_oversized_close_summary(self):
        """C4-5: close_summary > 60000 chars truncates cleanly, keeping total < 65536 with header and trace."""
        import src.agents.headhunter_utils as hh_utils

        ev = SimpleNamespace(
            id="evt-c4-5-cap",
            conversation=[
                SimpleNamespace(
                    turn=1, actor="developer", action="execute",
                    result="ran checks", thoughts=None, timestamp=60,
                ),
                SimpleNamespace(
                    turn=2, actor="brain", action="close",
                    result=None, thoughts="x" * 70_000, timestamp=120,
                ),
            ],
        )
        out = hh_utils.build_feedback_comment(ev)
        assert len(out) < 65536
        assert out.startswith("**Darwin** (2 turns)")
        assert "... [truncated]" in out
        assert "**Trace (UTC):**" in out
        assert "ran checks" in out

    @pytest.mark.parametrize("bad_ts", [-1, float("-inf"), "123"])
    def test_build_feedback_comment_invalid_timestamps_render_empty(self, bad_ts):
        """C1-9: negative, -inf, and string timestamps render empty clock slot."""
        import src.agents.headhunter_utils as hh_utils

        ev = SimpleNamespace(
            id="evt-c1-9-ts",
            conversation=[
                SimpleNamespace(
                    turn=1, actor="developer", action="execute",
                    result="done", thoughts=None, timestamp=bad_ts,
                ),
            ],
        )
        out = hh_utils.build_feedback_comment(ev)
        assert "- `` done" in out

    def test_build_feedback_comment_invisible_only_result(self):
        """C1-9: invisible-only t.result='\\u200b\\r\\n' does not crash or emit raw invisibles."""
        import src.agents.headhunter_utils as hh_utils

        ev = SimpleNamespace(
            id="evt-c1-9-invis",
            conversation=[
                SimpleNamespace(
                    turn=1, actor="developer", action="execute",
                    result="\u200b\r\n", thoughts=None, timestamp=60,
                ),
            ],
        )
        out = hh_utils.build_feedback_comment(ev)
        assert "\u200b" not in out
        assert "\r" not in out
        assert "- `00:01` " in out

    def test_sanitize_vcs_text_redacts_glptt_and_glrtr_tokens(self):
        """Redact GitLab pipeline trigger (glptt-) and runner registration (glrtr-) tokens."""
        import src.agents.headhunter_utils as hh_utils

        gl_ptt = ("glptt" + "-") + "PipelineTriggerToken99"
        gl_rtr = ("glrtr" + "-") + "RunnerAuthToken_12345"
        for secret in (gl_ptt, gl_rtr):
            out = hh_utils._sanitize_vcs_text(f"token={secret}", single_line=False)
            assert secret not in out
            assert "[REDACTED]" in out

    def test_build_feedback_comment_trace_redacts_hash_split_token_and_keeps_first_line(self):
        """Trace strips '#' before redaction and emits only the first non-empty line."""
        import src.agents.headhunter_utils as hh_utils

        split_tok = "ghp" + "#_AbCdEf1234567890"
        joined_tok = "ghp" + "_AbCdEf1234567890"
        ev = SimpleNamespace(
            id="evt-trace-first-line",
            conversation=[
                SimpleNamespace(
                    turn=1, actor="developer", action="execute",
                    result=f"err {split_tok}", thoughts=None, timestamp=60,
                ),
                SimpleNamespace(
                    turn=2, actor="developer", action="execute",
                    result="first line\nsecond line details", thoughts=None, timestamp=120,
                ),
            ],
        )
        out = hh_utils.build_feedback_comment(ev)
        assert split_tok not in out
        assert joined_tok not in out
        assert "- `00:01` err [REDACTED]" in out
        assert "- `00:02` first line" in out
        assert "second line" not in out

    def test_sanitize_vcs_text_redacts_full_pem_blocks_and_is_linear(self):
        """F5: Terminated and unterminated PEM private-key blocks redact header, body, and footer in O(N)."""
        import time
        import src.agents.headhunter_utils as hh_utils

        hdr = "-----BEGIN RSA" + " PRIVATE KEY-----"
        ftr = "-----END RSA" + " PRIVATE KEY-----"
        body_1 = "MIIEowIBAAKCAQEA_FAKE_BODY_LINE_ONE"
        body_2 = "QUFBQUFBQUFBQUFB_FAKE_BODY_LINE_TWO"

        terminated = f"before\n{hdr}\n{body_1}\n{body_2}\n{ftr}\nafter"
        out_term = hh_utils._sanitize_vcs_text(terminated, single_line=False)
        for leak in (hdr, body_1, body_2, ftr):
            assert leak not in out_term
        assert out_term == "before\n[REDACTED]\nafter"

        unterminated = f"before\n{hdr}\n{body_1}\n{body_2}"
        out_unterm = hh_utils._sanitize_vcs_text(unterminated, single_line=False)
        for leak in (hdr, body_1, body_2):
            assert leak not in out_unterm
        assert out_unterm == "before\n[REDACTED]"

        for payload in (
            ("-----BEGIN " * 9000),
            (f"{hdr}\n" * 3000),
            (f"{hdr}" + "-----END " * 10000),
        ):
            t0 = time.perf_counter()
            hh_utils._sanitize_vcs_text(payload, single_line=False)
            elapsed_ms = (time.perf_counter() - t0) * 1000
            assert elapsed_ms < 200, f"PEM redaction too slow: {elapsed_ms:.1f}ms"

