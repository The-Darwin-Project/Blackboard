# tests/test_helm_skills_catalog.py
# @ai-rules:
# 1. [Constraint]: Render-only Helm contract tests for SKILLS_CATALOG_URL normalization and omission (VMER-3283).
# 2. [Pattern]: Uses subprocess.run("helm template darwin ./helm ...") from REPO_ROOT with --values tempfile and parses YAML via yaml.safe_load_all.
# 3. [Contract]: All 6 consumers (Deployment/darwin-brain container "brain", TriggerTemplate/darwin-ephemeral-agent step "agent",
#    and TriggerTemplate/darwin-squad-agent sidecars "architect"/"developer"/"sysadmin"/"qe") MUST normalize trailing slashes/whitespace
#    and omit SKILLS_CATALOG_URL on null/empty/whitespace/slash-only inputs. Deployment/darwin-brain preserves SKILLS_CATALOG_SKILLS
#    with no blank line immediately before it.
# 4. [CI]: CI python-test does not run azure/setup-helm@v4 (only helm-validate does), so this guards against runner images without preinstalled helm.
# 5. [Gotcha]: Tekton templates do not wrap include in `{{- with }}`, so blank-line assertions apply only to the raw Deployment doc;
#    Tekton omission is verified on parsed YAML env lists.
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.skipif(
    shutil.which("helm") is None,
    reason="helm binary not installed",
)

REPO_ROOT = Path(__file__).parent.parent
SQUAD_ROLES = ("architect", "developer", "sysadmin", "qe")
_YAML_DOC_SPLIT_RE = re.compile(r"(?m)^---\s*$")


_SOURCE_DEPLOYMENT_RE = re.compile(r"(?m)^# Source: .*/templates/deployment\.yaml\s*$")


def _render_chart(
    tmp_path: Path,
    skills_catalog: dict[str, object],
    *,
    enabled: bool | None = None,
) -> tuple[str, list[dict]]:
    jenkins_observer: dict[str, object] = {"skillsCatalog": skills_catalog}
    if enabled is not None:
        jenkins_observer["enabled"] = enabled
    values_file = tmp_path / "skills-catalog-values.yaml"
    values_file.write_text(
        yaml.safe_dump(
            {
                "ephemeralAgents": {"enabled": True},
                "jenkinsObserver": jenkins_observer,
            }
        ),
        encoding="utf-8",
    )
    result = subprocess.run(
        ["helm", "template", "darwin", "./helm", "--values", str(values_file)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    docs = [doc for doc in yaml.safe_load_all(result.stdout) if isinstance(doc, dict)]
    return result.stdout, docs


def _get_doc(docs: list[dict], kind: str, name: str) -> dict:
    return next(
        doc
        for doc in docs
        if doc.get("kind") == kind and doc.get("metadata", {}).get("name") == name
    )


def _get_deployment_raw(raw_stdout: str, name: str = "darwin-brain") -> str:
    chunks = [chunk for chunk in _YAML_DOC_SPLIT_RE.split(raw_stdout) if chunk.strip()]
    ordered = [c for c in chunks if _SOURCE_DEPLOYMENT_RE.search(c)] + [
        c for c in chunks if not _SOURCE_DEPLOYMENT_RE.search(c)
    ]
    for chunk in ordered:
        try:
            doc = yaml.safe_load(chunk)
        except yaml.YAMLError:
            continue
        if (
            isinstance(doc, dict)
            and doc.get("kind") == "Deployment"
            and doc.get("metadata", {}).get("name") == name
        ):
            return chunk
    raise AssertionError(f"Raw YAML chunk for Deployment/{name} not found")


def _six_containers(docs: list[dict]) -> dict[str, dict]:
    deployment = _get_doc(docs, "Deployment", "darwin-brain")
    brain_containers = deployment["spec"]["template"]["spec"]["containers"]
    brain = next(c for c in brain_containers if c["name"] == "brain")

    ephemeral = _get_doc(docs, "TriggerTemplate", "darwin-ephemeral-agent")
    ephemeral_steps = ephemeral["spec"]["resourcetemplates"][0]["spec"]["taskSpec"]["steps"]
    agent = next(s for s in ephemeral_steps if s["name"] == "agent")

    squad = _get_doc(docs, "TriggerTemplate", "darwin-squad-agent")
    squad_sidecars = {
        s["name"]: s
        for s in squad["spec"]["resourcetemplates"][0]["spec"]["taskSpec"]["sidecars"]
    }

    containers: dict[str, dict] = {
        "Deployment/darwin-brain:brain": brain,
        "TriggerTemplate/darwin-ephemeral-agent:agent": agent,
    }
    for role in SQUAD_ROLES:
        containers[f"TriggerTemplate/darwin-squad-agent:{role}"] = squad_sidecars[role]
    assert len(containers) == 6
    return containers


def _env_values(container: dict, name: str) -> list[object]:
    return [e.get("value") for e in container.get("env") or [] if e.get("name") == name]


def _assert_no_blank_line_before(raw_doc: str, env_name: str) -> None:
    lines = raw_doc.splitlines()
    pattern = re.compile(rf"^\s*- name: {re.escape(env_name)}\s*$")
    matches = [idx for idx, line in enumerate(lines) if pattern.match(line)]
    assert len(matches) == 1, f"Expected single '- name: {env_name}' line, found {len(matches)}"
    idx = matches[0]
    assert idx > 0
    assert lines[idx - 1].strip() != "", (
        f"Unexpected blank/whitespace-only line immediately before '- name: {env_name}'"
    )


class TestSkillsCatalogNormalization:
    """T-10: Trailing slashes and surrounding whitespace are stripped across all 6 containers."""

    @pytest.mark.parametrize(
        ("raw_url", "expected_url"),
        [
            ("https://catalog.example/", "https://catalog.example"),
            ("  https://catalog.example///  ", "https://catalog.example"),
            ("https://catalog.example/prefix/", "https://catalog.example/prefix"),
        ],
    )
    def test_normalizes_url_and_preserves_skills(
        self, tmp_path: Path, raw_url: str, expected_url: str
    ) -> None:
        raw_stdout, docs = _render_chart(tmp_path, {"url": raw_url, "skills": "s1,s2"})
        containers = _six_containers(docs)

        mismatches = {
            target: _env_values(container, "SKILLS_CATALOG_URL")
            for target, container in containers.items()
            if _env_values(container, "SKILLS_CATALOG_URL") != [expected_url]
        }
        assert not mismatches, f"Expected [{expected_url!r}] in all 6 containers, got: {mismatches}"

        brain = containers["Deployment/darwin-brain:brain"]
        assert _env_values(brain, "SKILLS_CATALOG_SKILLS") == ["s1,s2"]

        deployment_raw = _get_deployment_raw(raw_stdout)
        _assert_no_blank_line_before(deployment_raw, "SKILLS_CATALOG_URL")
        _assert_no_blank_line_before(deployment_raw, "SKILLS_CATALOG_SKILLS")

    def test_emits_normalized_url_when_jenkins_observer_disabled(self, tmp_path: Path) -> None:
        _, docs = _render_chart(
            tmp_path,
            {"url": "  https://catalog.example///  ", "skills": "s1,s2"},
            enabled=False,
        )
        containers = _six_containers(docs)

        mismatches = {
            target: _env_values(container, "SKILLS_CATALOG_URL")
            for target, container in containers.items()
            if _env_values(container, "SKILLS_CATALOG_URL") != ["https://catalog.example"]
        }
        assert not mismatches, (
            f"Expected ['https://catalog.example'] when jenkinsObserver.enabled=false, got: {mismatches}"
        )


class TestSkillsCatalogOmission:
    """T-11: Null, empty, whitespace-only, slash-only, or scheme-only URLs omit SKILLS_CATALOG_URL across all 6 containers."""

    @pytest.mark.parametrize(
        "raw_url",
        [None, "", "   ", "/", "///", "http://", "https://", "https:///"],
    )
    def test_omits_url_and_preserves_skills_without_blank_line(
        self, tmp_path: Path, raw_url: str | None
    ) -> None:
        raw_stdout, docs = _render_chart(tmp_path, {"url": raw_url, "skills": "s1"})
        containers = _six_containers(docs)

        leaked = {
            target: _env_values(container, "SKILLS_CATALOG_URL")
            for target, container in containers.items()
            if _env_values(container, "SKILLS_CATALOG_URL")
        }
        assert not leaked, f"SKILLS_CATALOG_URL must be omitted for {raw_url!r}, got: {leaked}"

        brain = containers["Deployment/darwin-brain:brain"]
        assert _env_values(brain, "SKILLS_CATALOG_SKILLS") == ["s1"]

        deployment_raw = _get_deployment_raw(raw_stdout)
        _assert_no_blank_line_before(deployment_raw, "SKILLS_CATALOG_SKILLS")

    def test_omits_url_when_url_key_missing(self, tmp_path: Path) -> None:
        raw_stdout, docs = _render_chart(tmp_path, {"skills": "s1"})
        containers = _six_containers(docs)

        leaked = {
            target: _env_values(container, "SKILLS_CATALOG_URL")
            for target, container in containers.items()
            if _env_values(container, "SKILLS_CATALOG_URL")
        }
        assert not leaked, f"SKILLS_CATALOG_URL must be omitted when url key missing, got: {leaked}"

        brain = containers["Deployment/darwin-brain:brain"]
        assert _env_values(brain, "SKILLS_CATALOG_SKILLS") == ["s1"]

        deployment_raw = _get_deployment_raw(raw_stdout)
        _assert_no_blank_line_before(deployment_raw, "SKILLS_CATALOG_SKILLS")
