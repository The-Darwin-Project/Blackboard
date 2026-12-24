# tests/test_helm_taskrun_naming.py
# @ai-rules:
# 1. [Constraint]: Render-only Helm contract probes for TaskRun generateName values plus EventListener CEL and Prune EVENT_ID regex guards.
# 2. [Pattern]: Uses subprocess.run('helm template') from the BlackBoard root and parses YAML docs; executes the extracted Prune /bin/sh guard via sh -c with EVENT_ID in env.
# 3. [Gotcha]: TriggerTemplate and EventListener exist only when ephemeralAgents.enabled is rendered; values.yaml keeps it on by default.
# 4. [Contract]: Assert generateName on the oncall TriggerTemplate (darwin-ephemeral-agent, resourcetemplates[0]) and prune TriggerTemplate (darwin-ephemeral-prune, resourcetemplates[0]); assert all 3 EventListener CEL filters (spawn-squad-agent, spawn-ephemeral-agent, cancel-ephemeral-agent) and the Prune TriggerTemplate /bin/sh guard enforce identical EVENT_ID rules.
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).parent.parent

EXPECTED_CEL_TRIGGERS = (
    "spawn-squad-agent",
    "spawn-ephemeral-agent",
    "cancel-ephemeral-agent",
)

_CEL_EVENT_ID_RE = re.compile(r"body\.event_id\.matches\('([^']+)'\)")

VALID_EVENT_IDS = [
    "evt-a75f5dc4",
    "nw-sweep-1798092891",
    "sched-0123456789abcdef",
    "a-01234567",
    "abcdef-" + "a" * 32,
    "nw-sweep-1234567890123456",
]

INVALID_EVENT_IDS = [
    "",
    "-n",
    "\nnw-sweep-1798092891",
    "nw-sweep-abc",
    "nw-sweep-123",
    "nw-sweep-123456789",
    "nw-sweep-12345678901234567",
    "evt-1234567",
    "evt-A75F5DC4",
    "EVT-a75f5dc4",
    "evt-" + "a" * 33,
    "abcdefg-a1b2c3d4",
    "nw-sweep-1798092891\nid",
    "nw-sweep-1798092891\n",
    "nw-sweep-1798092891\r",
    "evt-12345678;rm -rf /",
    "nw-sweep-1798092891$(id)",
]


def _render_chart(*extra_args: str) -> list[dict]:
    result = subprocess.run(
        ["helm", "template", "darwin", "./helm", *extra_args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return [doc for doc in yaml.safe_load_all(result.stdout) if isinstance(doc, dict)]


def _render_eventlistener_docs() -> list[dict]:
    result = subprocess.run(
        [
            "helm",
            "template",
            "darwin-brain",
            "helm/",
            "--set",
            "ephemeralAgents.enabled=true",
            "-s",
            "templates/tekton-eventlistener.yaml",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return [doc for doc in yaml.safe_load_all(result.stdout) if isinstance(doc, dict)]


def _get_doc(docs: list[dict], kind: str, name: str) -> dict:
    return next(doc for doc in docs if doc.get("kind") == kind and doc.get("metadata", {}).get("name") == name)


def _extract_cel_event_id_patterns(eventlistener: dict) -> dict[str, str]:
    triggers_by_name = {t["name"]: t for t in eventlistener["spec"]["triggers"]}
    patterns: dict[str, str] = {}
    for trigger_name in EXPECTED_CEL_TRIGGERS:
        trigger = triggers_by_name[trigger_name]
        cel_interceptor = next(
            inc for inc in trigger["interceptors"] if inc.get("ref", {}).get("name") == "cel"
        )
        filter_expr = next(
            p["value"] for p in cel_interceptor["params"] if p.get("name") == "filter"
        )
        match = _CEL_EVENT_ID_RE.search(filter_expr)
        assert match is not None, f"Missing body.event_id.matches(...) in {trigger_name}: {filter_expr}"
        patterns[trigger_name] = match.group(1)
    return patterns


def _extract_prune_guard_line(prune_trigger: dict) -> str:
    script = prune_trigger["spec"]["resourcetemplates"][0]["spec"]["taskSpec"]["steps"][0]["script"]
    guard_lines = [
        line.strip()
        for line in script.splitlines()
        if line.lstrip().startswith("if ")
        and "EVENT_ID" in line
        and "grep -qE" in line
        and line.rstrip().endswith("; then")
    ]
    assert len(guard_lines) == 1, f"Expected 1 EVENT_ID grep -qE guard line, found {len(guard_lines)}: {guard_lines}"
    return guard_lines[0]


_PRUNE_GREP_PATTERN_RE = re.compile(r"grep -qE '([^']+)'")


def _run_prune_guard(guard_line: str, event_id: str) -> bool:
    wrapper = f"{guard_line}\n  exit 1\nfi\nexit 0\n"
    result = subprocess.run(
        ["sh", "-c", wrapper],
        env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C", "EVENT_ID": event_id},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode in (0, 1), f"Unexpected exit {result.returncode}: {result.stderr}"
    return result.returncode == 0


class TestTaskRunNamingInTriggerTemplate:
    def test_oncall_taskrun_generate_name_includes_event_id_param(self):
        docs = _render_chart()
        trigger = _get_doc(docs, "TriggerTemplate", "darwin-ephemeral-agent")
        oncall = trigger["spec"]["resourcetemplates"][0]
        assert oncall["metadata"]["generateName"] == "darwin-oncall-$(tt.params.event_id)-"

    def test_prune_taskrun_generate_name_remains_unchanged(self):
        docs = _render_chart()
        trigger = _get_doc(docs, "TriggerTemplate", "darwin-ephemeral-prune")
        prune = trigger["spec"]["resourcetemplates"][0]
        assert prune["metadata"]["generateName"] == "darwin-prune-"


class TestEventListenerAndPruneEventIdValidation:
    @pytest.fixture(scope="class")
    def rendered_guards(self) -> tuple[dict[str, str], str]:
        docs = _render_eventlistener_docs()
        eventlistener = _get_doc(docs, "EventListener", "darwin-brain-ephemeral-agent")
        prune_trigger = _get_doc(docs, "TriggerTemplate", "darwin-brain-ephemeral-prune")
        return _extract_cel_event_id_patterns(eventlistener), _extract_prune_guard_line(prune_trigger)

    def test_cel_and_prune_share_identical_anchored_pattern_and_env_binding(
        self, rendered_guards: tuple[dict[str, str], str]
    ):
        cel_patterns, prune_guard = rendered_guards
        for trigger_name, pattern in cel_patterns.items():
            assert pattern.startswith("^") and pattern.endswith("$") and "(?m)" not in pattern, (
                f"CEL {trigger_name} pattern must be strictly single-line anchored: {pattern!r}"
            )
        unique_patterns = set(cel_patterns.values())
        assert len(unique_patterns) == 1, f"CEL patterns drifted: {cel_patterns}"
        cel_pattern = next(iter(unique_patterns))

        prune_match = _PRUNE_GREP_PATTERN_RE.search(prune_guard)
        assert prune_match is not None, f"Missing single-quoted grep -qE pattern in: {prune_guard}"
        assert prune_match.group(1) == cel_pattern

        docs = _render_eventlistener_docs()
        prune_trigger = _get_doc(docs, "TriggerTemplate", "darwin-brain-ephemeral-prune")
        prune_step = prune_trigger["spec"]["resourcetemplates"][0]["spec"]["taskSpec"]["steps"][0]
        assert {"name": "EVENT_ID", "value": "$(tt.params.event_id)"} in prune_step.get("env", [])
        assert "$(tt.params.event_id)" not in prune_step["script"]

    @pytest.mark.parametrize("event_id", VALID_EVENT_IDS, ids=lambda v: repr(v))
    def test_t9_accepts_valid_event_ids(self, rendered_guards: tuple[dict[str, str], str], event_id: str):
        cel_patterns, prune_guard = rendered_guards
        failures: list[str] = []
        for trigger_name, pattern in cel_patterns.items():
            if re.fullmatch(pattern, event_id) is None:
                failures.append(f"CEL {trigger_name} ({pattern}) rejected {event_id!r}")
        if not _run_prune_guard(prune_guard, event_id):
            failures.append(f"Prune guard ({prune_guard}) rejected {event_id!r}")
        assert not failures, "; ".join(failures)

    @pytest.mark.parametrize("event_id", INVALID_EVENT_IDS, ids=lambda v: repr(v))
    def test_t10_rejects_invalid_event_ids(self, rendered_guards: tuple[dict[str, str], str], event_id: str):
        cel_patterns, prune_guard = rendered_guards
        failures: list[str] = []
        for trigger_name, pattern in cel_patterns.items():
            if re.fullmatch(pattern, event_id) is not None:
                failures.append(f"CEL {trigger_name} ({pattern}) accepted {event_id!r}")
        if _run_prune_guard(prune_guard, event_id):
            failures.append(f"Prune guard ({prune_guard}) accepted {event_id!r}")
        assert not failures, "; ".join(failures)
