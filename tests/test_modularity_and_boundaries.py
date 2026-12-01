# BlackBoard/tests/test_modularity_and_boundaries.py
# @ai-rules:
# 1. [Constraint]: Section 7c fitness gates — modularity <= 100 lines, @ai-rules headers, and hexagonal AST boundaries.
# 2. [Pattern]: AST-scans module imports without importing unimplemented runtime modules unless checking existence.
"""Section 7c fitness gates: <=100L modularity, @ai-rules headers, and hexagonal AST import boundaries."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

LINE_BUDGET_FILES = [
    "src/state/wip_meta.py",
    "src/agents/llm/quota_registry.py",
    "src/agents/llm/token_attribution.py",
    "src/agents/llm/raw_genai_meter.py",
    "src/agents/sidecar_usage.py",
    "gemini-sidecar/usage-tracker.js",
    "src/agents/event_namer.py",
    "src/agents/llm/__init__.py",
    # VMER-2506 PR 1: 43 new <=100L modules
    "src/oidc_prewarm.py",
    "src/iam/__init__.py",
    "src/iam/models.py",
    "src/iam/records.py",
    "src/iam/ports.py",
    "src/iam/schema.py",
    "src/iam/schema_requests.py",
    "src/iam/pool.py",
    "src/iam/repo_users.py",
    "src/iam/repo_admin.py",
    "src/iam/repo_teams.py",
    "src/iam/repo_team_reconcile.py",
    "src/iam/repo_requests.py",
    "src/iam/repo_bindings.py",
    "src/iam/repository.py",
    "src/iam/memory_store.py",
    "src/iam/memory_repo.py",
    "src/iam/memory_teams_repo.py",
    "src/iam/cache_pubsub.py",
    "src/iam/cache.py",
    "src/iam/bootstrap.py",
    "src/iam/reconciler.py",
    "src/iam/runtime.py",
    "src/iam/authz_identity.py",
    "src/iam/authz_privilege.py",
    "src/iam/lifespan.py",
    "src/routes/iam_schemas.py",
    "src/routes/iam_me.py",
    "src/routes/iam_inbox.py",
    "src/routes/iam_teams.py",
    "src/routes/iam_team_members.py",
    "src/routes/iam_bindings.py",
    "src/routes/iam_users.py",
    "ui/src/api/iam.ts",
    "ui/src/hooks/useIam.ts",
    "ui/src/components/admin/AdminPrimitives.tsx",
    "ui/src/components/admin/AdminPage.tsx",
    "ui/src/components/admin/AdminInboxTab.tsx",
    "ui/src/components/admin/AdminTeamsTab.tsx",
    "ui/src/components/admin/AdminTeamMembersPanel.tsx",
    "ui/src/components/admin/AdminBindingsTab.tsx",
    "ui/src/components/admin/AdminUsersTab.tsx",
    "ui/src/components/admin/AdminUserRow.tsx",
    "ui/src/components/admin/AdminHealthTab.tsx",
]


def _imported_modules(py_path: Path, *, top_level_only: bool = False) -> set[str]:
    """Extract imported module paths from a Python file using AST."""
    tree = ast.parse(py_path.read_text(), filename=str(py_path))
    imports: set[str] = set()
    nodes = tree.body if top_level_only else ast.walk(tree)
    for node in nodes:
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            prefix = "." * node.level
            imports.add(f"{prefix}{mod}")
            for alias in node.names:
                imports.add(f"{prefix}{mod}.{alias.name}" if mod else f"{prefix}{alias.name}")
    return imports


def _resolve_relative_import(py_path: Path, raw_imp: str) -> str:
    """Resolve leading-dot relative imports to dotted src.* paths."""
    if not raw_imp.startswith("."):
        return raw_imp
    dots = len(raw_imp) - len(raw_imp.lstrip("."))
    rest = raw_imp[dots:]
    rel_parts = py_path.relative_to(REPO_ROOT).with_suffix("").parts
    pkg_parts = rel_parts[:-1]
    up = max(0, dots - 1)
    base_parts = pkg_parts[: len(pkg_parts) - up] if up else pkg_parts
    return ".".join([*base_parts, *([rest] if rest else [])])


class TestModularityAndHeaders:
    """Section 7c Gate 1: All 8 target files exist, declare path + @ai-rules, and are strictly <= 100 lines."""

    @pytest.mark.parametrize("rel_path", LINE_BUDGET_FILES)
    def test_file_exists_has_header_and_within_100_lines(self, rel_path: str):
        target = REPO_ROOT / rel_path
        assert target.exists(), f"Missing required modular file: {rel_path}"
        lines = target.read_text().splitlines()
        assert len(lines) <= 100, f"{rel_path} has {len(lines)} lines (must be <= 100)"
        head = "\n".join(lines[:10])
        assert "@ai-rules:" in head, f"{rel_path} missing @ai-rules: header"
        assert Path(rel_path).name in head or rel_path in head, (
            f"{rel_path} missing relative path header comment"
        )

    def test_cli_executor_under_1000_lines(self):
        target = REPO_ROOT / "gemini-sidecar" / "cli-executor.js"
        assert target.exists(), "Missing gemini-sidecar/cli-executor.js"
        line_count = len(target.read_text().splitlines())
        assert line_count < 1000, f"gemini-sidecar/cli-executor.js has {line_count} lines (must be < 1000)"


class TestHexagonalBoundaries:
    """Section 7c Gate 2: AST import boundaries across scheduling, state, observers, and sidecar_usage."""

    def test_scheduling_has_no_redis_llm_or_brain_imports(self):
        sched_dir = REPO_ROOT / "src" / "scheduling"
        forbidden = ("redis", "google", "anthropic", "src.agents.brain", "src.agents.llm")
        for py_file in sorted(sched_dir.glob("*.py")):
            for raw in _imported_modules(py_file):
                resolved = _resolve_relative_import(py_file, raw)
                for bad in forbidden:
                    assert resolved != bad and not resolved.startswith(f"{bad}."), (
                        f"Boundary violation in {py_file.name}: imports {resolved!r} ({raw!r})"
                    )

    def test_state_ports_and_wip_meta_have_no_agents_imports(self):
        for rel in ("src/state/ports.py", "src/state/wip_meta.py"):
            py_file = REPO_ROOT / rel
            assert py_file.exists(), f"Missing {rel}"
            for raw in _imported_modules(py_file):
                resolved = _resolve_relative_import(py_file, raw)
                assert not resolved.startswith("src.agents"), (
                    f"Boundary violation in {rel}: imports {resolved!r} ({raw!r})"
                )

    def test_flow_collector_has_no_brain_or_llm_sdk_imports(self):
        py_file = REPO_ROOT / "src" / "observers" / "flow_collector.py"
        forbidden = ("src.agents.brain", "google", "anthropic")
        for raw in _imported_modules(py_file):
            resolved = _resolve_relative_import(py_file, raw)
            for bad in forbidden:
                assert resolved != bad and not resolved.startswith(f"{bad}."), (
                    f"Boundary violation in flow_collector.py: imports {resolved!r} ({raw!r})"
                )

    def test_sidecar_usage_has_no_brain_import_anywhere(self):
        py_file = REPO_ROOT / "src" / "agents" / "sidecar_usage.py"
        assert py_file.exists(), "Missing src/agents/sidecar_usage.py"
        for raw in _imported_modules(py_file, top_level_only=False):
            resolved = _resolve_relative_import(py_file, raw)
            assert resolved != "src.agents.brain" and not resolved.startswith("src.agents.brain."), (
                f"Circular import hazard: sidecar_usage.py imports {resolved!r} ({raw!r})"
            )

    def test_iam_domain_and_ports_are_pure(self):
        forbidden = ("fastapi", "asyncpg", "redis")
        for rel in ("src/iam/models.py", "src/iam/records.py", "src/iam/ports.py"):
            py_file = REPO_ROOT / rel
            assert py_file.exists(), f"Missing {rel}"
            for raw in _imported_modules(py_file, top_level_only=False):
                resolved = _resolve_relative_import(py_file, raw)
                for bad in forbidden:
                    assert resolved != bad and not resolved.startswith(f"{bad}."), (
                        f"Purity violation in {rel}: imports {resolved!r} ({raw!r})"
                    )

    def test_iam_imports_no_dependencies_agents_or_adapters(self):
        iam_dir = REPO_ROOT / "src" / "iam"
        assert iam_dir.is_dir(), "Missing src/iam package directory"
        py_files = sorted(iam_dir.glob("*.py"))
        assert py_files, "No Python files found in src/iam/"
        forbidden = ("src.dependencies", "src.agents", "src.adapters")
        for py_file in py_files:
            for raw in _imported_modules(py_file, top_level_only=False):
                resolved = _resolve_relative_import(py_file, raw)
                for bad in forbidden:
                    assert resolved != bad and not resolved.startswith(f"{bad}."), (
                        f"Hexagonal boundary violation in {py_file.name}: imports {resolved!r} ({raw!r})"
                    )

    def test_iam_init_is_docstring_only(self):
        init_file = REPO_ROOT / "src" / "iam" / "__init__.py"
        assert init_file.exists(), "Missing src/iam/__init__.py"
        tree = ast.parse(init_file.read_text(), filename=str(init_file))
        assert not _imported_modules(init_file, top_level_only=False), (
            "src/iam/__init__.py must have zero imports"
        )
        non_docstring = [
            node for node in tree.body
            if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str))
        ]
        assert non_docstring == [], (
            f"src/iam/__init__.py must be docstring-only, found statements: {[ast.dump(n) for n in non_docstring]}"
        )

    def test_iam_pool_does_not_wrap_acquire_in_wait_for(self):
        """C6-L1: pool.py must use acquire(timeout=...) natively without asyncio.wait_for(pool.acquire())."""
        pool_file = REPO_ROOT / "src" / "iam" / "pool.py"
        assert pool_file.exists(), "Missing src/iam/pool.py"
        source = pool_file.read_text()
        tree = ast.parse(source, filename=str(pool_file))
        has_native_acquire_timeout = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func_src = ast.unparse(node.func)
                if func_src.endswith(".acquire") and any(kw.arg == "timeout" for kw in node.keywords):
                    has_native_acquire_timeout = True
                if func_src in ("wait_for", "asyncio.wait_for") and node.args:
                    arg_src = ast.unparse(node.args[0])
                    assert "acquire" not in arg_src, (
                        f"C6-L1 violation: wait_for wraps acquire() in pool.py: {ast.unparse(node)}"
                    )
        assert has_native_acquire_timeout, (
            "src/iam/pool.py must call pool.acquire(timeout=...) natively"
        )
