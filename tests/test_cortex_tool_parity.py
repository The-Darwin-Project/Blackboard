# BlackBoard/tests/test_cortex_tool_parity.py
# @ai-rules:
# 1. [Constraint]: <= 100L; verifies live source-of-truth parity between TOOL_GROUPS in cortex-constants.ts and BRAIN_TOOL_SCHEMAS.
# 2. [Pattern]: Parses TS object literal dynamically instead of hardcoding tool counts.
"""Parity test: Cortex TOOL_GROUPS strictly matches BRAIN_TOOL_SCHEMAS."""
from __future__ import annotations

import re
from pathlib import Path

from src.agents.llm.types import BRAIN_TOOL_SCHEMAS

REPO_ROOT = Path(__file__).resolve().parent.parent
CORTEX_CONSTANTS = REPO_ROOT / "ui" / "src" / "components" / "cortex" / "cortex-constants.ts"


def _extract_tool_groups(ts_source: str) -> list[str]:
    marker = "export const TOOL_GROUPS"
    start = ts_source.index(marker)
    brace_open = ts_source.index("{", start)
    depth = 0
    brace_close = -1
    for idx in range(brace_open, len(ts_source)):
        if ts_source[idx] == "{":
            depth += 1
        elif ts_source[idx] == "}":
            depth -= 1
            if depth == 0:
                brace_close = idx
                break
    assert brace_close != -1, "Unterminated TOOL_GROUPS object in cortex-constants.ts"
    block = ts_source[brace_open + 1 : brace_close]
    tools: list[str] = []
    for array_match in re.finditer(r"\[([^\]]*)\]", block):
        tools.extend(re.findall(r"'([^']+)'", array_match.group(1)))
    return tools


def test_cortex_tool_groups_match_brain_tool_schemas():
    ts_source = CORTEX_CONSTANTS.read_text(encoding="utf-8")
    ts_tools = _extract_tool_groups(ts_source)
    schema_tools = [t["name"] for t in BRAIN_TOOL_SCHEMAS]

    assert len(ts_tools) == len(set(ts_tools)), (
        f"Duplicate tools in TOOL_GROUPS: {[t for t in set(ts_tools) if ts_tools.count(t) > 1]}"
    )
    assert len(schema_tools) == len(set(schema_tools)), "Duplicate names in BRAIN_TOOL_SCHEMAS"

    missing = set(schema_tools) - set(ts_tools)
    extra = set(ts_tools) - set(schema_tools)
    assert not missing and not extra, (
        f"TOOL_GROUPS out of sync with BRAIN_TOOL_SCHEMAS (missing={sorted(missing)}, extra={sorted(extra)})"
    )
