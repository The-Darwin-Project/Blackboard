# tests/test_kustomize_tool_availability.py
"""Verify kustomize CLI installation and availability across sidecar docs, personas, and skills."""

from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parent.parent

ALL_ROLES = (
    "architect",
    "code_reviewer",
    "developer",
    "explorer",
    "qe",
    "security_analyst",
    "sysadmin",
)

SYNCED_ROLES = tuple(r for r in ALL_ROLES if r != "explorer")

TOOL_SKILLS = (
    "darwin-tools-execute",
    "darwin-tools-implement",
    "darwin-tools-investigate",
    "darwin-tools-test",
)


def test_dockerfile_installs_and_verifies_kustomize() -> None:
    dockerfile = (ROOT / "gemini-sidecar" / "Dockerfile").read_text(encoding="utf-8")
    assert "kubernetes-sigs/kustomize" in dockerfile
    assert "sha256sum -c" in dockerfile
    assert re.search(r"tar\s+-xz\s+-C\s+/usr/local/bin/\s+-f.*kustomize", dockerfile)
    assert "kustomize version" in dockerfile


@pytest.mark.parametrize("role", ALL_ROLES)
def test_personas_mention_kustomize(role: str) -> None:
    rules_path = ROOT / "gemini-sidecar" / "rules" / f"{role}.md"
    helm_path = ROOT / "helm" / "files" / f"{role}.md"
    assert "kustomize" in rules_path.read_text(encoding="utf-8")
    assert "kustomize" in helm_path.read_text(encoding="utf-8")


@pytest.mark.parametrize("role", SYNCED_ROLES)
def test_synced_personas_have_byte_for_byte_parity(role: str) -> None:
    rules_bytes = (ROOT / "gemini-sidecar" / "rules" / f"{role}.md").read_bytes()
    helm_bytes = (ROOT / "helm" / "files" / f"{role}.md").read_bytes()
    assert rules_bytes == helm_bytes, f"Mismatch between rules/{role}.md and helm/files/{role}.md"


@pytest.mark.parametrize("skill", TOOL_SKILLS)
def test_tool_skills_mention_kustomize(skill: str) -> None:
    skill_path = ROOT / "gemini-sidecar" / "skills" / skill / "SKILL.md"
    assert "kustomize" in skill_path.read_text(encoding="utf-8")


def test_docs_agents_lists_kustomize_in_sidecar_cli_toolkit() -> None:
    agents_doc = (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")
    match = re.search(r"## Sidecar CLI Toolkit\s*(.*?)(?=\n## |\n### |\Z)", agents_doc, re.S)
    assert match is not None, "Sidecar CLI Toolkit section not found in docs/agents.md"
    assert "`kustomize`" in match.group(1)
