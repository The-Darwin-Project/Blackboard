# tests/test_helm_taskrun_naming.py
# @ai-rules:
# 1. [Constraint]: Render-only Helm contract probes for TaskRun generateName values plus EventListener CEL and Prune EVENT_ID regex guards.
# 2. [Pattern]: Uses subprocess.run('helm template --namespace default') from the BlackBoard root, checks raw YAML separators, and executes the FULL rendered Prune /bin/sh script verbatim via sh -c with EVENT_ID in env and a temporary stub kubectl on PATH.
# 3. [Gotcha]: TriggerTemplate and EventListener exist only when ephemeralAgents.enabled is rendered; values.yaml keeps it on by default.
# 4. [Contract]: Assert generateName on the oncall TriggerTemplate (darwin-ephemeral-agent, resourcetemplates[0]) and prune TriggerTemplate (darwin-ephemeral-prune, resourcetemplates[0]); assert all 3 EventListener CEL filters (spawn-squad-agent, spawn-ephemeral-agent, cancel-ephemeral-agent) and the Prune TriggerTemplate /bin/sh guard enforce identical EVENT_ID rules.
from __future__ import annotations

import os
import re
import shutil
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


def _render_eventlistener_docs() -> tuple[str, list[dict]]:
    result = subprocess.run(
        [
            "helm",
            "template",
            "darwin-brain",
            "helm/",
            "--namespace",
            "default",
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
    docs = [doc for doc in yaml.safe_load_all(result.stdout) if isinstance(doc, dict)]
    return result.stdout, docs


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


def _run_rendered_prune_script(
    script: str,
    event_id: str,
    tmp_path: Path,
    stub_get_output: str = "",
) -> tuple[int, str, list[str]]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    kubectl_stub = bin_dir / "kubectl"
    kubectl_stub.write_text(
        "#!/bin/sh\n"
        'printf \'%s\\n\' "$*" >> "${STUB_KUBECTL_LOG}"\n'
        'if [ "${1:-}" = "get" ] && [ -n "${STUB_KUBECTL_GET_OUTPUT:-}" ]; then\n'
        '  printf \'%s\\n\' "${STUB_KUBECTL_GET_OUTPUT}"\n'
        "fi\n"
        "exit 0\n"
    )
    kubectl_stub.chmod(0o755)
    log_path = tmp_path / "kubectl.log"
    result = subprocess.run(
        ["sh", "-c", script],
        env={
            "PATH": f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}",
            "LC_ALL": "C",
            "EVENT_ID": event_id,
            "STUB_KUBECTL_GET_OUTPUT": stub_get_output,
            "STUB_KUBECTL_LOG": str(log_path),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    calls = (
        [line for line in log_path.read_text().splitlines() if line]
        if log_path.exists()
        else []
    )
    return result.returncode, result.stdout, calls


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
    def rendered_guards(self) -> tuple[str, list[dict], dict[str, str], str, str]:
        raw_stdout, docs = _render_eventlistener_docs()
        eventlistener = _get_doc(docs, "EventListener", "darwin-brain-ephemeral-agent")
        prune_trigger = _get_doc(docs, "TriggerTemplate", "darwin-brain-ephemeral-prune")
        prune_script = prune_trigger["spec"]["resourcetemplates"][0]["spec"]["taskSpec"]["steps"][0]["script"]
        return (
            raw_stdout,
            docs,
            _extract_cel_event_id_patterns(eventlistener),
            _extract_prune_guard_line(prune_trigger),
            prune_script,
        )

    def test_cel_and_prune_share_identical_anchored_pattern_and_env_binding(
        self, rendered_guards: tuple[str, list[dict], dict[str, str], str, str]
    ):
        raw_stdout, docs, cel_patterns, prune_guard, _ = rendered_guards
        assert re.search(
            r"\n---\n(?:# Source: darwin-brain/templates/tekton-eventlistener\.yaml\n)?apiVersion: triggers\.tekton\.dev/v1beta1\nkind: TriggerTemplate\b",
            raw_stdout,
        ), (
            "YAML document separator before TriggerTemplate must start on its own line"
        )
        assert ").---" not in raw_stdout, (
            "Trailing -}} on template directive must not swallow the newline before ---"
        )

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

        prune_trigger = _get_doc(docs, "TriggerTemplate", "darwin-brain-ephemeral-prune")
        prune_step = prune_trigger["spec"]["resourcetemplates"][0]["spec"]["taskSpec"]["steps"][0]
        assert {"name": "EVENT_ID", "value": "$(tt.params.event_id)"} in prune_step.get("env", [])
        assert "$(tt.params.event_id)" not in prune_step["script"]

    @pytest.mark.parametrize("event_id", VALID_EVENT_IDS, ids=lambda v: repr(v))
    def test_t9_accepts_valid_event_ids(
        self,
        rendered_guards: tuple[str, list[dict], dict[str, str], str, str],
        event_id: str,
        tmp_path: Path,
    ):
        _, _, cel_patterns, _, prune_script = rendered_guards
        failures: list[str] = []
        for trigger_name, pattern in cel_patterns.items():
            if re.fullmatch(pattern, event_id) is None:
                failures.append(f"CEL {trigger_name} ({pattern}) rejected {event_id!r}")
        rc, stdout, calls = _run_rendered_prune_script(prune_script, event_id, tmp_path)
        expected_get = f"get taskrun -n default -l darwin.io/event-id={event_id} -o name"
        if rc != 0:
            failures.append(f"Prune script exited {rc} for {event_id!r}: {stdout!r}")
        if "ERROR: Invalid EVENT_ID format" in stdout:
            failures.append(f"Prune script emitted invalid-ID error for {event_id!r}: {stdout!r}")
        if expected_get not in calls:
            failures.append(f"Expected kubectl call {expected_get!r}, got {calls!r}")
        assert not failures, "; ".join(failures)

    @pytest.mark.parametrize("event_id", INVALID_EVENT_IDS, ids=lambda v: repr(v))
    def test_t10_rejects_invalid_event_ids(
        self,
        rendered_guards: tuple[str, list[dict], dict[str, str], str, str],
        event_id: str,
        tmp_path: Path,
    ):
        _, _, cel_patterns, _, prune_script = rendered_guards
        failures: list[str] = []
        for trigger_name, pattern in cel_patterns.items():
            if re.fullmatch(pattern, event_id) is not None:
                failures.append(f"CEL {trigger_name} ({pattern}) accepted {event_id!r}")
        rc, stdout, calls = _run_rendered_prune_script(prune_script, event_id, tmp_path)
        if rc != 1:
            failures.append(f"Prune script exited {rc} (expected 1) for {event_id!r}: {stdout!r}")
        if "ERROR: Invalid EVENT_ID format" not in stdout:
            failures.append(f"Prune script missing invalid-ID error for {event_id!r}: {stdout!r}")
        if calls:
            failures.append(f"Prune script must not invoke kubectl for {event_id!r}, got {calls!r}")
        assert not failures, "; ".join(failures)

    def test_prune_script_deletes_matching_taskruns_for_valid_event_id(
        self,
        rendered_guards: tuple[str, list[dict], dict[str, str], str, str],
        tmp_path: Path,
    ):
        _, _, _, _, prune_script = rendered_guards
        event_id = "nw-sweep-1798092891"
        taskruns = [
            "taskrun.tekton.dev/darwin-oncall-nw-sweep-1798092891-abcde",
            "taskrun.tekton.dev/darwin-oncall-nw-sweep-1798092891-fghij",
        ]
        rc, stdout, calls = _run_rendered_prune_script(
            prune_script,
            event_id,
            tmp_path,
            stub_get_output="\n".join(taskruns),
        )
        assert rc == 0, f"Unexpected exit {rc}: {stdout!r}"
        assert f"get taskrun -n default -l darwin.io/event-id={event_id} -o name" in calls
        assert f"delete -n default --force --grace-period=0 {' '.join(taskruns)}" in calls


def _get_brain_env(docs: list[dict]) -> dict[str, dict]:
    deployment = _get_doc(docs, "Deployment", "darwin-brain")
    container = next(c for c in deployment["spec"]["template"]["spec"]["containers"] if c["name"] == "brain")
    return {entry["name"]: entry for entry in container["env"]}


def _render_chart_without_nightwatcher_key(key: str, tmp_path: Path) -> list[dict]:
    chart_copy = tmp_path / "helm"
    shutil.copytree(REPO_ROOT / "helm", chart_copy)
    values_path = chart_copy / "values.yaml"
    values = yaml.safe_load(values_path.read_text())
    values.get("nightwatcher", {}).pop(key, None)
    values_path.write_text(yaml.safe_dump(values))
    result = subprocess.run(
        ["helm", "template", "darwin", str(chart_copy), "--set", "nightwatcher.enabled=true"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return [doc for doc in yaml.safe_load_all(result.stdout) if isinstance(doc, dict)]


class TestNightwatcherTimeoutHelmEnv:
    def test_stream_ttfb_timeout_default_and_brain_unchanged(self):
        docs = _render_chart("--set", "nightwatcher.enabled=true")
        env = _get_brain_env(docs)
        assert env["NIGHTWATCHER_STREAM_TTFB_TIMEOUT_SECONDS"]["value"] == "300"
        assert env["LLM_STREAM_TTFB_TIMEOUT_SEC"]["value"] == "600"

    def test_stream_ttfb_timeout_custom_override_leaves_brain_unchanged(self):
        docs = _render_chart(
            "--set", "nightwatcher.enabled=true",
            "--set-string", "nightwatcher.streamTtfbTimeoutSeconds=180",
        )
        env = _get_brain_env(docs)
        assert env["NIGHTWATCHER_STREAM_TTFB_TIMEOUT_SECONDS"]["value"] == "180"
        assert env["LLM_STREAM_TTFB_TIMEOUT_SEC"]["value"] == "600"

    def test_stream_ttfb_timeout_empty_string_fallback(self):
        docs = _render_chart(
            "--set", "nightwatcher.enabled=true",
            "--set-string", "nightwatcher.streamTtfbTimeoutSeconds=",
        )
        env = _get_brain_env(docs)
        assert env["NIGHTWATCHER_STREAM_TTFB_TIMEOUT_SECONDS"]["value"] == "300"

    def test_stream_ttfb_timeout_partial_map_haskey_fallback(self, tmp_path: Path):
        docs = _render_chart_without_nightwatcher_key("streamTtfbTimeoutSeconds", tmp_path)
        env = _get_brain_env(docs)
        assert env["NIGHTWATCHER_STREAM_TTFB_TIMEOUT_SECONDS"]["value"] == "300"

    def test_investigation_timeout_default(self):
        docs = _render_chart("--set", "nightwatcher.enabled=true")
        env = _get_brain_env(docs)
        assert env["NIGHTWATCHER_INVESTIGATION_TIMEOUT_SECONDS"]["value"] == "300"

    def test_investigation_timeout_custom_override(self):
        docs = _render_chart(
            "--set", "nightwatcher.enabled=true",
            "--set-string", "nightwatcher.investigationTimeoutSeconds=240",
        )
        env = _get_brain_env(docs)
        assert env["NIGHTWATCHER_INVESTIGATION_TIMEOUT_SECONDS"]["value"] == "240"

    def test_investigation_timeout_empty_string_fallback(self):
        docs = _render_chart(
            "--set", "nightwatcher.enabled=true",
            "--set-string", "nightwatcher.investigationTimeoutSeconds=",
        )
        env = _get_brain_env(docs)
        assert env["NIGHTWATCHER_INVESTIGATION_TIMEOUT_SECONDS"]["value"] == "300"

    def test_investigation_timeout_partial_map_haskey_fallback(self, tmp_path: Path):
        docs = _render_chart_without_nightwatcher_key("investigationTimeoutSeconds", tmp_path)
        env = _get_brain_env(docs)
        assert env["NIGHTWATCHER_INVESTIGATION_TIMEOUT_SECONDS"]["value"] == "300"
