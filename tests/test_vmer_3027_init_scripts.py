# BlackBoard/tests/test_vmer_3027_init_scripts.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD tests for VMER-3027 T-7 per-database isolation in helm/files/10-ensure-databases.sh.
# 2. [Pattern]: Layer 3 ShellInitIsolationDriver sources script under `bash -eu` with a recording `psql` stub.
# 3. [Constraint]: Never write outside tmp_path; script must stay <= 100 lines with zero bare `exit` statements.
"""ATDD specifications for per-DB fault isolation in 10-ensure-databases.sh (VMER-3027 T-7)."""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
INIT_SCRIPT = REPO_ROOT / "helm" / "files" / "10-ensure-databases.sh"


@dataclass
class InitRunResult:
    """Captured outcome of sourcing 10-ensure-databases.sh under bash -eu."""

    proc: subprocess.CompletedProcess[str]
    psql_calls: list[str]
    stdin_text: str


class ShellInitIsolationDriver:
    """Layer 3: Sources 10-ensure-databases.sh under `bash -eu` with programmable `psql` stub."""

    def run_sourced(
        self,
        tmp_path: Path,
        *,
        env_overrides: dict[str, str],
        fail_on_db: str = "",
        psql_exit: int = 0,
        extra_bash: str = "",
    ) -> InitRunResult:
        assert INIT_SCRIPT.exists(), f"Missing {INIT_SCRIPT}"
        args_log = tmp_path / "psql_args.log"
        stdin_log = tmp_path / "psql_stdin.log"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        psql_stub = bin_dir / "psql"
        psql_stub.write_text(
            "#!/usr/bin/env bash\n"
            f'printf "%s\\n" "$*" >> "{args_log}"\n'
            f'cat >> "{stdin_log}"\n'
            f'if [[ -n "{fail_on_db}" && "$*" == *"db={fail_on_db}"* ]]; then\n'
            "  exit 2\n"
            "fi\n"
            f"exit {psql_exit}\n"
        )
        psql_stub.chmod(0o755)
        env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path), **env_overrides}
        script = f'source "{INIT_SCRIPT}"; echo "SURVIVED_SOURCE"'
        if extra_bash:
            script = f"{script}; {extra_bash}"
        proc = subprocess.run(["bash", "-eu", "-c", script], env=env, capture_output=True, text=True, timeout=15)
        calls = [ln for ln in args_log.read_text().splitlines() if ln.strip()] if args_log.exists() else []
        stdin_text = stdin_log.read_text() if stdin_log.exists() else ""
        return InitRunResult(proc=proc, psql_calls=calls, stdin_text=stdin_text)


class TestInitScriptCompliance:
    """Static guardrails for 10-ensure-databases.sh."""

    def test_init_script_under_100_lines_and_no_bare_exit(self):
        lines = INIT_SCRIPT.read_text().splitlines()
        assert len(lines) <= 100, f"10-ensure-databases.sh exceeds 100 lines ({len(lines)})"
        code_lines = [ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith("#")]
        assert not any(re.search(r"\bexit\b", ln) for ln in code_lines)


class TestEnsureDatabasesIsolation:
    """Layer 1: T-7 per-DB validation, independent psql calls, and rc accumulation."""

    def test_default_run_creates_all_three_databases_via_separate_psql_calls(self, tmp_path):
        res = ShellInitIsolationDriver().run_sourced(
            tmp_path / "default",
            env_overrides={"POSTGRESQL_USER": "darwin"},
        )
        assert res.proc.returncode == 0, res.proc.stderr
        assert "SURVIVED_SOURCE" in res.proc.stdout
        assert len(res.psql_calls) == 3, f"Expected 3 psql calls, got {res.psql_calls}"
        for call in res.psql_calls:
            assert "-v ON_ERROR_STOP=1" in call
            assert "-U postgres" in call
            assert "-d postgres" in call
            assert "-v owner=darwin" in call
            assert "-v db=" in call
        joined = "\n".join(res.psql_calls)
        for db in ("darwin_iam", "knowledge_graph", "darwin_events"):
            assert f"-v db={db}" in joined
        assert "\\gexec" in res.stdin_text

    @pytest.mark.parametrize("bad_archive_db", ["bad;drop", "a" * 64])
    def test_invalid_archive_db_warns_and_skips_only_archive_db(self, tmp_path, bad_archive_db):
        res = ShellInitIsolationDriver().run_sourced(
            tmp_path / "bad_archive",
            env_overrides={"POSTGRESQL_USER": "darwin", "ARCHIVE_PG_DB": bad_archive_db},
            extra_bash='if _darwin_ensure_dbs; then echo "FN_RC=0"; else echo "FN_RC=$?"; fi',
        )
        assert res.proc.returncode == 0, res.proc.stderr
        assert "SURVIVED_SOURCE" in res.proc.stdout
        assert "FN_RC=1" in res.proc.stdout
        assert "WARN" in res.proc.stderr
        joined = "\n".join(res.psql_calls)
        assert "-v db=darwin_iam" in joined
        assert "-v db=knowledge_graph" in joined
        assert bad_archive_db not in joined

    def test_failing_psql_on_first_db_warns_and_still_attempts_remaining_dbs(self, tmp_path):
        res = ShellInitIsolationDriver().run_sourced(
            tmp_path / "fail_first",
            env_overrides={"POSTGRESQL_USER": "darwin"},
            fail_on_db="darwin_iam",
            extra_bash='if _darwin_ensure_dbs; then echo "FN_RC=0"; else echo "FN_RC=$?"; fi',
        )
        assert res.proc.returncode == 0, res.proc.stderr
        assert "SURVIVED_SOURCE" in res.proc.stdout
        assert "FN_RC=1" in res.proc.stdout
        assert "WARN" in res.proc.stderr
        # 3 calls from initial source + 3 calls from explicit _darwin_ensure_dbs check = 6 total
        assert len(res.psql_calls) == 6
        joined = "\n".join(res.psql_calls[:3])
        for db in ("darwin_iam", "knowledge_graph", "darwin_events"):
            assert f"-v db={db}" in joined

    @pytest.mark.parametrize("env_overrides", [
        {"POSTGRESQL_USER": "bad;drop"},
        {"POSTGRESQL_USER": "darwin", "POSTGRES_USER": "bad;drop"},
    ])
    def test_invalid_postgresql_user_or_psql_user_aborts_early_with_zero_psql_calls(self, tmp_path, env_overrides):
        res = ShellInitIsolationDriver().run_sourced(
            tmp_path / "bad_user",
            env_overrides=env_overrides,
        )
        assert res.proc.returncode == 0, res.proc.stderr
        assert "SURVIVED_SOURCE" in res.proc.stdout
        assert "WARN" in res.proc.stderr
        assert res.psql_calls == []

    def test_valid_unix_hyphenated_postgres_user_creates_all_three_databases(self, tmp_path):
        res = ShellInitIsolationDriver().run_sourced(
            tmp_path / "pg_admin",
            env_overrides={"POSTGRESQL_USER": "darwin", "POSTGRES_USER": "pg-admin"},
        )
        assert res.proc.returncode == 0, res.proc.stderr
        assert "SURVIVED_SOURCE" in res.proc.stdout
        assert len(res.psql_calls) == 3
        for call in res.psql_calls:
            assert "-U pg-admin" in call
            assert "-v owner=darwin" in call
        joined = "\n".join(res.psql_calls)
        for db in ("darwin_iam", "knowledge_graph", "darwin_events"):
            assert f"-v db={db}" in joined
