# BlackBoard/tests/test_modularity_and_boundaries.py
# @ai-rules:
# 1. [Constraint]: Section 7c fitness gates — modularity <= 100 lines, @ai-rules headers, and hexagonal AST boundaries.
# 2. [Pattern]: AST-scans module imports without importing unimplemented runtime modules unless checking existence.
"""Section 7c fitness gates: <=100L modularity, @ai-rules headers, and hexagonal AST import boundaries."""
from __future__ import annotations

import ast
import itertools
import subprocess
import sys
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
    # VMER-2506 PR 2: 22 new <=100L modules + 3 newly registered touched <=100L modules (81 total)
    "src/iam/schema_v2.py",
    "src/iam/onboarding_models.py",
    "src/iam/ports_onboarding.py",
    "src/iam/repo_onboarding.py",
    "src/iam/memory_onboarding_repo.py",
    "src/iam/onboarding.py",
    "src/iam/request_decisions.py",
    "src/iam/authz_onboarding.py",
    "src/routes/iam_onboarding_schemas.py",
    "src/routes/iam_onboarding.py",
    "src/channels/slack_signing.py",
    "src/channels/slack_stash.py",
    "src/channels/onboarding_blocks.py",
    "src/channels/slack_iam_blocks.py",
    "src/channels/slack_onboarding.py",
    "src/channels/slack_iam_notifier.py",
    "src/channels/slack_iam_actions.py",
    "src/channels/slack_approvals.py",
    "src/channels/approval_blocks.py",
    "ui/src/api/iamOnboarding.ts",
    "ui/src/hooks/useOnboarding.ts",
    "ui/src/components/onboarding/OnboardingWizard.tsx",
    "ui/src/components/onboarding/OnboardingTeamSection.tsx",
    "ui/src/components/onboarding/ProfilePreferencesModal.tsx",
    "ui/src/components/Header.tsx",
    # Workspace composer & attachments: 13 new/refactored <=100L modules (102 total)
    "src/utils/attachment_limits.py",
    "src/utils/attachments.py",
    "src/routes/approval_decision_helpers.py",
    "ui/src/utils/imageResize.ts",
    "ui/src/utils/fileAttachments.ts",
    "ui/src/hooks/useComposerAttachments.ts",
    "ui/src/components/AttachmentTray.tsx",
    "ui/src/components/TurnAttachments.tsx",
    "ui/src/components/workspace/WorkspacePromptForm.tsx",
    "ui/src/components/workspace/WorkspaceEmptyState.tsx",
    "ui/src/components/workspace/WorkspaceCenterStage.tsx",
    "ui/src/components/approval/ApprovalWriteInBox.tsx",
    "ui/src/hooks/useChat.ts",
    # VMER-2506 PR 3: 12 new <=100L modules
    "src/iam/schema_v3.py",
    "src/iam/authz_tenancy.py",
    "src/iam/binding_resolver.py",
    "src/iam/authz_tenant_deps.py",
    "src/routes/tenant_http_helpers.py",
    "src/adapters/ws_tenancy.py",
    "src/channels/slack_tenancy.py",
    "src/agents/tenant_tail.py",
    "ui/src/utils/workspaceScope.ts",
    "ui/src/contexts/WorkspaceScopeContext.tsx",
    "ui/src/components/ScopeSwitcher.tsx",
    "ui/src/components/admin/AdminTeamChannelCard.tsx",
    # VMER-2749
    "gemini-sidecar/subreaper.py",
    "gemini-sidecar/process-group.js",
    "gemini-sidecar/crash-diagnostics.js",
    "src/agents/pod_poison.py",
    "src/agents/agent_session_store.py",
    # VMER-2507
    "src/iam/ports_task_token.py",
    "src/adapters/task_token_reconnect.py",
    "src/adapters/task_token_redis.py",
    "src/iam/d8_task_token.py",
    "gemini-sidecar/spawn-env.js",
    # VMER-3282
    "src/utils/vcs_target.py",
    "src/channels/approval_binding_blocks.py",
    "ui/src/components/approval/ApprovalBindingBanner.tsx",
    "ui/src/components/approval/ApprovalStatusAlerts.tsx",
    "ui/src/components/timekeeper/scheduleTime.ts",
]

# VMER-2983 / VMER-3021: closed-event PG archival modules -- each <= 100L + @ai-rules header.
ARCHIVE_BUDGET_MODULES = [
    *(f"src/state/archive_{name}.py" for name in (
        "sanitize", "models", "pool", "schema", "repo_pg", "reports_pg", "repo_memory",
        "lua", "errors", "report_writer", "relief", "rebuild", "consumer", "sweeper",
        "backoff", "breaker", "claim", "cold_tier", "content", "deep_retry", "item",
        "memory_base", "outage", "pool_config", "raw_sha1", "relief_gate", "repo_sql",
        "reports_memory", "schema_guard", "selftest", "sweep_fetch", "sweep_scan",
        "sweep_trim", "tenant_filter", "tenant_sql", "worker_status", "alert_evaluator",
        "keys", "cold_cache", "journal_prefetch", "rebuild_cursor", "binary",
        "ledger_buffer", "repo_pg_helpers", "status_codec",
    )),
    "src/archivist_worker.py",
    "src/archivist_loops.py",
    "src/archivist_wiring.py",
    "src/channels/slack_followup.py",
    "src/iam/authz_chat_scope.py",
    "src/utils/followup_context.py",
    "src/utils/followup_creation.py",
]
LINE_BUDGET_FILES = [*LINE_BUDGET_FILES, *ARCHIVE_BUDGET_MODULES]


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

    def test_line_budget_registry_entries_are_unique(self):
        assert len(ARCHIVE_BUDGET_MODULES) == 52
        assert len(LINE_BUDGET_FILES) == 117 + len(ARCHIVE_BUDGET_MODULES)
        assert len(set(LINE_BUDGET_FILES)) == len(LINE_BUDGET_FILES)

    def test_pod_poison_has_no_agents_or_relative_imports(self):
        py_file = REPO_ROOT / "src" / "agents" / "pod_poison.py"
        assert py_file.exists(), "src/agents/pod_poison.py does not exist"
        for raw in _imported_modules(py_file):
            assert not raw.startswith("src.agents"), f"Boundary violation: imports {raw}"
            assert not raw.startswith("."), f"Boundary violation: relative import {raw}"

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
        forbidden = ("src.agents.brain", "google", "anthropic", "src.dependencies", "src.channels")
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
        pure_modules = (
            "src/iam/models.py",
            "src/iam/records.py",
            "src/iam/ports.py",
            "src/iam/onboarding_models.py",
            "src/iam/ports_onboarding.py",
            "src/iam/onboarding.py",
            "src/iam/request_decisions.py",
            "src/iam/authz_tenancy.py",
            "src/iam/ports_task_token.py",
            "src/iam/d8_task_token.py",
        )
        for rel in pure_modules:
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
        forbidden = ("src.dependencies", "src.agents", "src.adapters", "src.channels", "src.routes")
        for py_file in py_files:
            for raw in _imported_modules(py_file, top_level_only=False):
                resolved = _resolve_relative_import(py_file, raw)
                for bad in forbidden:
                    assert resolved != bad and not resolved.startswith(f"{bad}."), (
                        f"Hexagonal boundary violation in {py_file.name}: imports {resolved!r} ({raw!r})"
                    )

    @pytest.mark.parametrize(
        "module_name",
        [
            "src.iam.repo_onboarding",
            "src.iam.memory_repo",
            "src.iam.memory_onboarding_repo",
        ],
    )
    def test_iam_repo_modules_cold_import_cleanly(self, module_name: str):
        proc = subprocess.run(
            [sys.executable, "-c", f"import {module_name}"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert proc.returncode == 0, f"Cold import failed for {module_name}:\n{proc.stderr}"

    @pytest.mark.parametrize(
        "order",
        list(
            itertools.permutations(
                ("src.iam.authz_onboarding", "src.iam.authz_identity", "src.iam.authz_privilege")
            )
        )
        + list(
            itertools.permutations(
                ("src.auth", "src.iam.authz_tenancy", "src.iam.authz_tenant_deps"),
                2,
            )
        )
        + [
            ("src.auth", "src.iam.authz_onboarding"),
            ("src.iam.authz_onboarding", "src.auth"),
            ("src.iam.authz_tenancy", "src.iam.authz_identity"),
            ("src.iam.authz_identity", "src.iam.authz_tenancy"),
            ("src.iam.authz_tenancy", "src.iam.authz_tenant_deps"),
            ("src.iam.authz_tenant_deps", "src.iam.authz_tenancy"),
            ("src.iam.authz_tenant_deps", "src.iam.authz_identity"),
            ("src.iam.authz_identity", "src.iam.authz_tenant_deps"),
            ("src.iam.authz_tenant_deps", "src.iam.authz_privilege"),
            ("src.iam.authz_privilege", "src.iam.authz_tenant_deps"),
            ("src.iam.authz_tenancy", "src.iam.authz_onboarding", "src.iam.authz_identity", "src.iam.authz_privilege", "src.iam.authz_tenant_deps", "src.auth"),
            ("src.auth", "src.iam.authz_tenant_deps", "src.iam.authz_privilege", "src.iam.authz_identity", "src.iam.authz_onboarding", "src.iam.authz_tenancy"),
        ],
    )
    def test_authz_and_auth_cold_import_orders_are_acyclic(self, order: tuple[str, ...]):
        stmts = "; ".join(f"import {mod}" for mod in order)
        proc = subprocess.run(
            [sys.executable, "-c", stmts],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert proc.returncode == 0, f"Cold import order {order} failed:\n{proc.stderr}"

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

    def test_t16_auth_identity_rule_globs_cover_tenancy_paths(self):
        """F-19: .cursor/rules/11-auth-identity.mdc globs must match all IAM, Slack, onboarding, and scope paths."""
        import yaml

        rule_path = REPO_ROOT / ".cursor" / "rules" / "11-auth-identity.mdc"
        assert rule_path.exists(), "Missing .cursor/rules/11-auth-identity.mdc"
        text = rule_path.read_text(encoding="utf-8")
        assert text.startswith("---\n"), "11-auth-identity.mdc must start with YAML frontmatter"
        frontmatter = yaml.safe_load(text.split("---\n", 2)[1])
        globs = {g.strip() for g in str(frontmatter.get("globs", "")).split(",") if g.strip()}
        required = {
            "**/src/iam/**",
            "**/src/routes/iam_*.py",
            "**/src/channels/slack*.py",
            "**/ui/src/components/onboarding/**",
            "**/ui/src/components/admin/**",
            "**/ui/src/contexts/WorkspaceScope*",
            "**/ui/src/components/ScopeSwitcher*",
        }
        missing = sorted(required - globs)
        assert not missing, f"F-19: 11-auth-identity.mdc globs missing {missing}"

    def test_t16_helm_values_preserve_g6_phased_rollout_defaults(self):
        """G-6: helm/values.yaml keeps iam.enabled=true/enforceOnboarding=false, NetworkPolicy renders, & passthrough fails."""
        import os, shutil, yaml
        data = yaml.safe_load((REPO_ROOT / "helm" / "values.yaml").read_text(encoding="utf-8"))
        iam_cfg = data.get("iam", {})
        assert iam_cfg.get("enabled") is True and iam_cfg.get("enforceOnboarding") is False
        helm_bin = shutil.which("helm")
        if helm_bin or os.getenv("CI"):
            assert helm_bin, "helm CLI required to verify chart security guards"
            _ht = lambda *a: subprocess.run([helm_bin, "template", "darwin-brain", "helm/", *a], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=20)
            ok, bff_bad, bff_ok = _ht(), _ht("--set", "trustedProxy.existingSecret=bff-sec"), _ht("--set", "trustedProxy.existingSecret=bff-sec", "--set", "networkPolicy.brain.allowedNamespaces[0]=bff-ns")
            assert ok.returncode == 0 and "kind: NetworkPolicy" in ok.stdout and "darwin-brain-brain-ingress" in ok.stdout and "policy-group: ingress" in ok.stdout and "release-console-services" not in ok.stdout
            assert bff_bad.returncode != 0 and "allowedNamespaces" in bff_bad.stderr and bff_ok.returncode == 0 and "bff-ns" in bff_ok.stdout
            ing_bad, ing_ok = _ht("--set", "route.enabled=false", "--set", "ingress.enabled=true"), _ht("-s", "templates/networkpolicy-brain.yaml", "--set", "route.enabled=false", "--set", "ingress.enabled=true", "--set", "networkPolicy.brain.ingressNamespaceLabels.app=ingress-nginx")
            assert ing_bad.returncode != 0 and "ingressNamespaceLabels" in ing_bad.stderr and ing_ok.returncode == 0 and "ingress-nginx" in ing_ok.stdout and "policy-group: ingress" not in ing_ok.stdout and "namespaceSelector: {}" not in " ".join(ing_ok.stdout.split())
            bad = _ht("--set", "route.tls.termination=passthrough"); assert bad.returncode != 0 and "passthrough" in bad.stderr


class TestArchiveBoundaries:
    """VMER-2983 T-9: cold-archive hexagonal boundaries (pure domain modules, Brain-free worker, RO pool settings)."""

    _ARCHIVE_INFRA = ("asyncpg", "redis", "fastapi", "src.agents")

    @staticmethod
    def _assert_no_imports(rel_path: str, forbidden: tuple[str, ...]) -> None:
        py_file = REPO_ROOT / rel_path
        assert py_file.exists(), f"Missing {rel_path}"
        for raw in _imported_modules(py_file):
            resolved = _resolve_relative_import(py_file, raw)
            for bad in forbidden:
                assert resolved != bad and not resolved.startswith(f"{bad}."), (
                    f"Boundary violation in {rel_path}: imports {resolved!r} ({raw!r})"
                )

    @pytest.mark.parametrize("rel_path", [
        "src/state/archive_sanitize.py", "src/state/archive_models.py", "src/utils/followup_context.py",
        "src/state/archive_binary.py", "src/state/archive_keys.py",
    ])
    def test_archive_pure_modules_have_no_infra_imports(self, rel_path: str):
        self._assert_no_imports(rel_path, self._ARCHIVE_INFRA)

    def test_state_ports_declare_archive_protocols_without_infra_imports(self):
        self._assert_no_imports("src/state/ports.py", ("asyncpg", "fastapi", "src.agents"))
        source = (REPO_ROOT / "src" / "state" / "ports.py").read_text()
        assert "class EventArchiveRepository" in source and "class ReportArchiveRepository" in source

    def test_authz_chat_scope_is_domain_only(self):
        self._assert_no_imports("src/iam/authz_chat_scope.py", (
            "src.dependencies", "src.adapters", "src.channels", "src.routes", *self._ARCHIVE_INFRA,
        ))

    def test_blackboard_never_imports_asyncpg_directly(self):
        self._assert_no_imports("src/state/blackboard.py", ("asyncpg",))

    def test_archive_pool_uses_native_acquire_timeout_and_read_only_session(self):
        pool_file = REPO_ROOT / "src" / "state" / "archive_pool.py"
        assert pool_file.exists(), "Missing src/state/archive_pool.py"
        source = pool_file.read_text()
        tree = ast.parse(source, filename=str(pool_file))
        native = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func_src = ast.unparse(node.func)
                native = native or (func_src.endswith(".acquire") and any(kw.arg == "timeout" for kw in node.keywords))
                if func_src in ("wait_for", "asyncio.wait_for") and node.args:
                    assert "acquire" not in ast.unparse(node.args[0]), "wait_for wraps acquire() in archive_pool.py"
        assert native, "archive_pool.py must call acquire(timeout=...) natively"
        assert "default_transaction_read_only" in source and "statement_timeout" in source

    def test_archive_pure_modules_cold_import_without_agents_or_asyncpg(self):
        mods = ["src.state.archive_sanitize", "src.state.archive_models", "src.utils.followup_context",
                "src.iam.authz_chat_scope", "src.state.archive_binary", "src.state.archive_keys"]
        code = ("import importlib, sys\n"
                f"for m in {mods!r}: importlib.import_module(m)\n"
                "bad = [m for m in sys.modules if m.startswith(('src.agents', 'asyncpg'))]\n"
                "assert not bad, bad\n")
        proc = subprocess.run([sys.executable, "-c", code], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=60)
        assert proc.returncode == 0, proc.stderr[-1500:]

    @pytest.mark.parametrize("rel_path", [
        "src/state/archive_worker_status.py",
        "src/state/archive_alert_evaluator.py",
    ])
    def test_vmer3027_archive_observability_modules_stay_hexagonal(self, rel_path: str):
        self._assert_no_imports(rel_path, ("src.agents", "src.dependencies", "src.channels"))
