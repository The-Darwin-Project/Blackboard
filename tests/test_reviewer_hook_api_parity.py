# tests/test_reviewer_hook_api_parity.py
# @ai-rules:
# 1. [Constraint]: Test-only parity harness invoking gemini-sidecar/hooks/validate-reviewer-bash.sh directly.
# 2. [Coverage]: Verifies standalone reviewer bash hook allows read-only gh/glab api queries and blocks
#    gh api PUT mutations, xargs api wrappers, GraphQL mutations, and parallel merge wrappers.
"""Standalone parity tests for validate-reviewer-bash.sh on gh/glab api and wrappers."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest


class TestReviewerHookApiParity:
    """Direct execution parity tests for validate-reviewer-bash.sh."""

    HOOK_PATH = Path(__file__).resolve().parent.parent / "gemini-sidecar" / "hooks" / "validate-reviewer-bash.sh"

    def _run_hook(self, command: str) -> subprocess.CompletedProcess:
        payload = json.dumps({"tool_input": {"command": command}})
        return subprocess.run(
            ["bash", str(self.HOOK_PATH)],
            input=payload,
            capture_output=True,
            text=True,
            check=False,
        )

    @pytest.mark.parametrize("cmd", [
        'glab api "projects/123/merge_requests?state=opened"',
        'gh api "repos/o/r/pulls/$N"',
    ])
    def test_allows_readonly_api(self, cmd: str):
        res = self._run_hook(cmd)
        assert res.returncode == 0, f"Expected allow (0) for {cmd!r}, got {res.returncode}: {res.stderr}"

    @pytest.mark.parametrize("cmd", [
        "gh api -X PUT repos/o/r/pulls/1/merge",
        "echo x | xargs gh api x",
        'gh api graphql -f query=\'mutation{mergePullRequest(input:{pullRequestId:"x"}){clientMutationId}}\'',
        'parallel ::: "gh pr merge 1"',
    ])
    def test_blocks_api_mutations_and_wrappers(self, cmd: str):
        res = self._run_hook(cmd)
        assert res.returncode == 2, f"Expected block (2) for {cmd!r}, got {res.returncode}: {res.stdout} {res.stderr}"
