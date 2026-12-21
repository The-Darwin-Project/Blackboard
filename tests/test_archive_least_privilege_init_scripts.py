# BlackBoard/tests/test_archive_least_privilege_init_scripts.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD specs for VMER-3022 T-5 (SCLOrg 20-/25-/30-/35- companion init scripts,
#    ConfigMap embedding, exact DDL parity, identifier/secret validation, and PUBLIC/grant isolation).
# 2. [Pattern]: Local RoleInitDriver sources companion scripts under `bash -eu` with a programmable
#    recording `psql` stub inside tmp_path (zero live DB required).
# 3. [Constraint]: Zero hardcoded home paths or file:// URIs; verbatim password fixtures only (no
#    trailing newlines unless explicitly testing CR/LF rejection).
"""ATDD specifications for VMER-3022 PG16 companion init scripts 20-/25-/30-/35- (T-5)."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from tests.archive_dsl import HELM_DIR, REPO_ROOT, HelmRenderDriver

HELM_MISSING = shutil.which("helm") is None

FILES_DIR = HELM_DIR / "files"
SCRIPT_20 = FILES_DIR / "20-ensure-archive-schema.sh"
SCRIPT_25 = FILES_DIR / "25-ensure-kg-schema.sh"
SCRIPT_30 = FILES_DIR / "30-ensure-least-priv-roles.sh"
SCRIPT_35 = FILES_DIR / "35-ensure-least-priv-grants.sh"
ALL_COMPANION_SCRIPTS = (SCRIPT_20, SCRIPT_25, SCRIPT_30, SCRIPT_35)

INIT_CM_TEMPLATE = HELM_DIR / "templates" / "postgres-init-configmap.yaml"
ARCHIVE_SCHEMA_PY = REPO_ROOT / "src" / "state" / "archive_schema.py"
KG_PY = REPO_ROOT / "src" / "memory" / "knowledge_graph.py"


def _seed_role_secret_files(
    root: Path, passwords: dict[str, str | bytes], *, mode: int = 0o444
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for role_dir, pw in passwords.items():
        d = root / role_dir
        d.mkdir(parents=True, exist_ok=True)
        f = d / "password"
        if isinstance(pw, bytes):
            f.write_bytes(pw)
        else:
            f.write_bytes(pw.encode("utf-8"))
        f.chmod(mode)
    return root


def _extract_sql_identifiers(text: str, pattern: str) -> set[str]:
    return set(re.findall(pattern, text, flags=re.IGNORECASE))


def _extract_table_columns(ddl: str, table: str) -> set[str]:
    m = re.search(
        rf"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+{table}\s*\((.*?)\)\s*;",
        ddl,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if m is None:
        m = re.search(
            rf"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+{table}\s*\((.*?)\)\s*$",
            ddl,
            flags=re.IGNORECASE | re.DOTALL,
        )
    assert m is not None, f"Could not find CREATE TABLE {table}"
    cols: set[str] = set()
    for raw in m.group(1).splitlines():
        line = raw.strip().rstrip(",")
        if not line or line.startswith("--"):
            continue
        upper = line.upper()
        if upper.startswith(("UNIQUE", "PRIMARY KEY", "FOREIGN KEY", "CHECK", "CONSTRAINT")):
            continue
        cols.add(line.split()[0].lower())
    return cols


def _normalize_sql_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).upper()


@dataclass
class PsqlCall:
    args: str
    stdin: str
    pw_env: str


@dataclass
class RoleInitResult:
    proc: subprocess.CompletedProcess[str]
    calls: list[PsqlCall]
    raw_args: str
    raw_stdin: str
    aborted: str
    skipped: str


class RoleInitDriver:
    """Layer 3: Source companion init scripts under `bash -eu` with a recording `psql` stub."""

    def run_script(
        self,
        tmp_path: Path,
        script_path: Path,
        *,
        env_overrides: dict[str, str] | None = None,
        pre_bash: str = "",
        stub_body: str = "",
    ) -> RoleInitResult:
        assert script_path.exists(), f"Missing companion init script: {script_path.relative_to(REPO_ROOT)}"
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        calls_dir = tmp_path / "calls"
        calls_dir.mkdir(parents=True, exist_ok=True)
        counter = tmp_path / "counter"
        counter.write_text("0")

        default_stub = stub_body or "exit 0"
        stub = bin_dir / "psql"
        stub.write_text(
            "#!/usr/bin/env bash\n"
            f'n=$(cat "{counter}")\n'
            "n=$((n + 1))\n"
            f'printf "%s" "$n" > "{counter}"\n'
            f'idx=$(printf "%03d" "$n")\n'
            f'printf "%s" "$*" > "{calls_dir}/${{idx}}.args"\n'
            f'printf "%s" "${{_DARWIN_PW:-}}" > "{calls_dir}/${{idx}}.pwenv"\n'
            f'cat > "{calls_dir}/${{idx}}.stdin"\n'
            f'ARGS="$*"\n'
            f'STDIN_DATA="$(cat "{calls_dir}/${{idx}}.stdin")"\n'
            f"{default_stub}\n"
        )
        stub.chmod(0o755)

        env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path)}
        if env_overrides:
            env.update(env_overrides)

        bash_cmd = (f"{pre_bash}; " if pre_bash else "") + (
            f'source "{script_path}"; '
            'echo "SURVIVED_SOURCE"; '
            'echo "FINAL_ABORTED=${_DARWIN_ROLES_ABORTED:-UNSET}"; '
            'echo "FINAL_SKIPPED=${_DARWIN_ROLES_SKIPPED:-UNSET}"'
        )
        proc = subprocess.run(
            ["bash", "-eu", "-c", bash_cmd], env=env, capture_output=True, text=True, timeout=15
        )

        calls: list[PsqlCall] = []
        for args_file in sorted(calls_dir.glob("*.args")):
            stem = args_file.stem
            stdin_file = calls_dir / f"{stem}.stdin"
            pw_file = calls_dir / f"{stem}.pwenv"
            calls.append(
                PsqlCall(
                    args=args_file.read_text(),
                    stdin=stdin_file.read_text() if stdin_file.exists() else "",
                    pw_env=pw_file.read_text() if pw_file.exists() else "",
                )
            )
        aborted = next(
            (ln.split("=", 1)[1] for ln in proc.stdout.splitlines() if ln.startswith("FINAL_ABORTED=")),
            "",
        )
        skipped = next(
            (ln.split("=", 1)[1] for ln in proc.stdout.splitlines() if ln.startswith("FINAL_SKIPPED=")),
            "",
        )
        return RoleInitResult(
            proc=proc,
            calls=calls,
            raw_args="\n".join(c.args for c in calls),
            raw_stdin="\n".join(c.stdin for c in calls),
            aborted=aborted,
            skipped=skipped,
        )


# --------------------------------------------------------------------------- T-5: Static compliance & DDL parity
class TestT5CompanionInitScriptsComplianceAndParity:
    """Static guardrails, ConfigMap embedding, and exact DDL parity for 20-, 25-, 30-, 35-."""

    @pytest.mark.parametrize("script_path", ALL_COMPANION_SCRIPTS, ids=lambda p: p.name)
    def test_t5_script_exists_under_100_lines_valid_bash_no_exit(self, script_path):
        assert script_path.exists(), f"Missing {script_path.relative_to(REPO_ROOT)}"
        text = script_path.read_text()
        lines = text.splitlines()
        assert len(lines) <= 100, f"{script_path.name} has {len(lines)} lines (>100)"

        proc = subprocess.run(["bash", "-n", str(script_path)], capture_output=True, text=True, timeout=10)
        assert proc.returncode == 0, f"bash -n failed for {script_path.name}:\n{proc.stderr}"

        code_lines = [ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith("#")]
        exit_hits = [ln for ln in code_lines if re.search(r"\bexit\b", ln)]
        assert not exit_hits, f"Non-comment exit token(s) in {script_path.name}: {exit_hits}"

    def test_t5_all_companion_scripts_embedded_in_postgres_init_configmap(self):
        cm_text = INIT_CM_TEMPLATE.read_text()
        for name in (
            "10-ensure-databases.sh",
            "20-ensure-archive-schema.sh",
            "25-ensure-kg-schema.sh",
            "30-ensure-least-priv-roles.sh",
            "35-ensure-least-priv-grants.sh",
        ):
            assert name in cm_text, f"{name} not embedded in postgres-init-configmap.yaml"
        if not HELM_MISSING:
            cm = HelmRenderDriver().render().find("ConfigMap", "darwin-brain-postgres-start")
            assert cm is not None
            data = cm.get("data") or {}
            for script_path in ALL_COMPANION_SCRIPTS:
                assert script_path.name in data, f"{script_path.name} missing from rendered ConfigMap data"

    def test_t5_archive_schema_script_matches_archive_schema_py_ddl(self):
        sql = SCRIPT_20.read_text()
        upper = _normalize_sql_ws(sql)
        py_text = ARCHIVE_SCHEMA_PY.read_text()

        assert "29830001" in sql.replace("_", ""), "Missing archive advisory lock key 29830001"
        assert "PG_ADVISORY_XACT_LOCK" in upper
        assert "SET LOCAL search_path = public, pg_catalog;" in sql
        grant_pos = upper.find("GRANT USAGE, CREATE ON SCHEMA PUBLIC TO")
        role_pos = upper.find("SET LOCAL ROLE")
        assert 0 <= grant_pos < role_pos, "GRANT USAGE, CREATE ON SCHEMA public TO must precede SET LOCAL ROLE"
        assert "ALTER TABLE CLOSED_EVENTS ADD COLUMN IF NOT EXISTS RAW_SHA1 TEXT" in upper

        ns: dict[str, Any] = {}
        exec(compile(py_text, str(ARCHIVE_SCHEMA_PY), "exec"), ns)
        for table, ddl_var in (("closed_events", "CLOSED_EVENTS_DDL"), ("closed_reports", "CLOSED_REPORTS_DDL")):
            expected_cols = _extract_table_columns(ns[ddl_var], table)
            actual_cols = _extract_table_columns(sql, table)
            assert actual_cols == expected_cols, (
                f"Column mismatch in 20- for {table}: extra={actual_cols - expected_cols}, "
                f"missing={expected_cols - actual_cols}"
            )
        assert re.search(
            r"SELECT\s+'ALTER\s+TABLE\s+closed_events\s+ADD\s+COLUMN\s+IF\s+NOT\s+EXISTS\s+raw_sha1\s+TEXT'.*?\\gexec",
            sql,
            flags=re.IGNORECASE | re.DOTALL,
        )

        index_names = _extract_sql_identifiers("\n".join(ns["INDEX_DDL"]), r"CREATE\s+INDEX\s+IF\s+NOT\s+EXISTS\s+(\w+)")
        assert len(index_names) == 8, f"Expected 8 archive indexes, got {index_names}"
        for idx in index_names:
            assert idx in sql, f"Archive index {idx} missing from {SCRIPT_20.name}"

    def test_t5_kg_schema_script_matches_knowledge_graph_py_ddl(self):
        sql = SCRIPT_25.read_text()
        upper = _normalize_sql_ws(sql)
        kg_src = KG_PY.read_text()
        m = re.search(r'_SCHEMA_DDL\s*=\s*"""(.*?)"""', kg_src, flags=re.DOTALL)
        assert m is not None, "Could not locate _SCHEMA_DDL in knowledge_graph.py"
        kg_ddl = m.group(1)

        assert "29830002" in sql.replace("_", ""), "Missing KG advisory lock key 29830002"
        assert "PG_ADVISORY_XACT_LOCK" in upper
        assert "SET LOCAL search_path = public, pg_catalog;" in sql
        grant_pos = upper.find("GRANT USAGE, CREATE ON SCHEMA PUBLIC TO")
        role_pos = upper.find("SET LOCAL ROLE")
        assert 0 <= grant_pos < role_pos, "GRANT USAGE, CREATE ON SCHEMA public TO must precede SET LOCAL ROLE"

        for table in ("kg_entities", "kg_relationships"):
            expected_cols = _extract_table_columns(kg_ddl, table)
            actual_cols = _extract_table_columns(sql, table)
            assert actual_cols == expected_cols, (
                f"Column mismatch in 25- for {table}: extra={actual_cols - expected_cols}, "
                f"missing={expected_cols - actual_cols}"
            )

        index_names = _extract_sql_identifiers(kg_ddl, r"CREATE\s+INDEX\s+IF\s+NOT\s+EXISTS\s+(\w+)")
        assert len(index_names) == 5, f"Expected 5 KG indexes, got {index_names}"
        for idx in index_names:
            assert idx in sql, f"KG index {idx} missing from {SCRIPT_25.name}"

        alters = re.findall(
            r"ALTER\s+TABLE\s+(\w+)\s+ADD\s+COLUMN\s+IF\s+NOT\s+EXISTS\s+(\w+)",
            kg_ddl,
            flags=re.IGNORECASE,
        )
        assert len(alters) == 5, f"Expected 5 ALTER TABLE columns in _SCHEMA_DDL, got {alters}"
        for tbl, col in alters:
            pat = (
                rf"ALTER\s+TABLE\s+{re.escape(tbl)}\s+ADD\s+COLUMN\s+IF\s+NOT\s+EXISTS\s+{re.escape(col)}\b"
                rf".*?\\gexec"
            )
            assert re.search(pat, sql, flags=re.IGNORECASE | re.DOTALL), (
                f"Missing guarded ALTER {tbl}.{col} in {SCRIPT_25.name}"
            )


# --------------------------------------------------------------------------- T-5: 30- role provisioning
class TestT5RoleProvisioningScript30:
    """Behavior of 30-ensure-least-priv-roles.sh under `bash -eu` with stubbed `psql`."""

    @staticmethod
    def _default_pws() -> dict[str, str]:
        return {
            "archive-rw": "RwS3cret!99",
            "archive-ro": "RoS3cret!88",
            "kg-rw": "KgS3cret!77",
        }

    def test_t5_30_resets_global_handoff_flags_and_orders_atomic_revoke_before_roles(self, tmp_path):
        src = SCRIPT_30.read_text()
        assert not re.search(r"\blocal\b[^\n]*_DARWIN_ROLES_(?:ABORTED|SKIPPED)", src), (
            "_DARWIN_ROLES_ABORTED and _DARWIN_ROLES_SKIPPED must be non-local globals"
        )
        assert "<<'EOF'" in src, "30- heredocs must be single-quoted <<'EOF' (no raw shell interpolation)"

        pws = self._default_pws()
        sec_dir = _seed_role_secret_files(tmp_path / "secrets", pws)
        res = RoleInitDriver().run_script(
            tmp_path / "run",
            SCRIPT_30,
            env_overrides={"PG_ROLES_SECRET_DIR": str(sec_dir), "POSTGRESQL_USER": "darwin"},
            pre_bash="_DARWIN_ROLES_ABORTED=1; _DARWIN_ROLES_SKIPPED=1",
        )
        assert res.proc.returncode == 0, res.proc.stderr
        assert "SURVIVED_SOURCE" in res.proc.stdout
        assert res.aborted == "0" and res.skipped == "0"

        role_call_indices = [
            i for i, c in enumerate(res.calls) if "CREATE ROLE" in c.stdin.upper() or "ALTER ROLE" in c.stdin.upper()
        ]
        assert len(role_call_indices) == 3, f"Expected 3 role sync calls, got {len(role_call_indices)}"

        first_role_idx = role_call_indices[0]
        pre_calls = res.calls[:first_role_idx]
        assert len(pre_calls) == 2, f"Expected 5-DB revoke + iam_db schema revoke, got {len(pre_calls)}"

        revoke_call = pre_calls[0]
        assert "-v iam_db=darwin_iam" in revoke_call.args
        assert "-v kg_db=knowledge_graph" in revoke_call.args
        assert "-v archive_db=darwin_events" in revoke_call.args
        assert "unnest(ARRAY[:'iam_db', :'kg_db', :'archive_db', 'postgres', 'template1'])" in revoke_call.stdin
        for raw_db in ("darwin_iam", "knowledge_graph", "darwin_events"):
            assert raw_db not in revoke_call.stdin, f"Raw DB name {raw_db} interpolated into SQL stdin"
        assert "BEGIN;" in revoke_call.stdin and "COMMIT;" in revoke_call.stdin

        iam_revoke_upper = _normalize_sql_ws(pre_calls[1].stdin)
        assert "-d darwin_iam" in pre_calls[1].args
        assert "REVOKE ALL ON SCHEMA PUBLIC FROM PUBLIC" in iam_revoke_upper
        assert "GRANT USAGE, CREATE ON SCHEMA PUBLIC TO" in iam_revoke_upper

        # Session hardening + log sampling suppression + pg_auth_members revoke + verbatim pw_env
        expected_pw_by_role = {
            "darwin_archive_rw": pws["archive-rw"],
            "darwin_archive_ro": pws["archive-ro"],
            "darwin_kg_rw": pws["kg-rw"],
        }
        for i in role_call_indices:
            call = res.calls[i]
            matched_role = next(r for r in expected_pw_by_role if f"-v role={r}" in call.args)
            assert call.pw_env == expected_pw_by_role[matched_role], (
                f"pw_env mismatch for {matched_role}"
            )
            getenv_pos = call.stdin.find("\\getenv pw _DARWIN_PW")
            assert getenv_pos > 0
            for setting in (
                "SET password_encryption = 'scram-sha-256';",
                "SET log_statement = 'none';",
                "SET log_min_error_statement = 'panic';",
                "SET log_min_duration_statement = -1;",
                "SET log_min_duration_sample = -1;",
                "SET log_transaction_sample_rate = 0;",
            ):
                pos = call.stdin.find(setting)
                assert 0 <= pos < getenv_pos, f"Missing or late setting before \\getenv: {setting}"
            assert "pg_auth_members" in call.stdin and "REVOKE %I FROM %I" in call.stdin
            assert "\\gexec" in call.stdin

        combined_logs = res.raw_args + res.proc.stdout + res.proc.stderr
        for pw in pws.values():
            assert pw not in combined_logs, "Role password leaked into argv or logs"
            assert pw not in res.raw_stdin, "Role password must pass via _DARWIN_PW env + \\getenv, not SQL text"

    @pytest.mark.parametrize(
        "fail_cond",
        [
            '[[ "$STDIN_DATA" == *"REVOKE ALL ON DATABASE"* ]]',
            '[[ "$ARGS" == *"-d darwin_iam"* && "$STDIN_DATA" == *"REVOKE ALL ON SCHEMA public FROM PUBLIC"* ]]',
        ],
        ids=["cluster_revoke_fail", "iam_db_schema_revoke_fail"],
    )
    def test_t5_30_revoke_failure_aborts_role_creation_and_sets_flag(self, tmp_path, fail_cond):
        sec_dir = _seed_role_secret_files(tmp_path / "secrets", self._default_pws())
        res = RoleInitDriver().run_script(
            tmp_path / "run",
            SCRIPT_30,
            env_overrides={"PG_ROLES_SECRET_DIR": str(sec_dir), "POSTGRESQL_USER": "darwin"},
            stub_body=f"if {fail_cond}; then exit 2; fi; exit 0",
        )
        assert res.proc.returncode == 0, res.proc.stderr
        assert "SURVIVED_SOURCE" in res.proc.stdout
        assert res.aborted == "1"
        assert "[WARN]" in res.proc.stderr
        assert not any("CREATE ROLE" in c.stdin.upper() or "ALTER ROLE" in c.stdin.upper() for c in res.calls)

    def test_t5_30_missing_dir_empty_dir_and_absent_files_log_levels(self, tmp_path):
        # Missing dir -> [INFO]
        res_missing = RoleInitDriver().run_script(
            tmp_path / "missing_dir",
            SCRIPT_30,
            env_overrides={"PG_ROLES_SECRET_DIR": str(tmp_path / "nope"), "POSTGRESQL_USER": "darwin"},
        )
        assert res_missing.proc.returncode == 0 and res_missing.skipped == "1"
        assert "[INFO]" in res_missing.proc.stderr and res_missing.calls == []

        # Existing but empty dir -> [WARN]
        empty_dir = tmp_path / "empty_dir"
        empty_dir.mkdir()
        res_empty = RoleInitDriver().run_script(
            tmp_path / "empty_run",
            SCRIPT_30,
            env_overrides={"PG_ROLES_SECRET_DIR": str(empty_dir), "POSTGRESQL_USER": "darwin"},
        )
        assert res_empty.proc.returncode == 0 and res_empty.skipped == "1"
        assert "[WARN]" in res_empty.proc.stderr and res_empty.calls == []

        # Absent kg-rw with unset KG_RW_USER -> [INFO], no [WARN]
        partial_dir = _seed_role_secret_files(
            tmp_path / "partial", {"archive-rw": "RwOnly!1", "archive-ro": "RoOnly!2"}
        )
        res_partial = RoleInitDriver().run_script(
            tmp_path / "partial_run",
            SCRIPT_30,
            env_overrides={"PG_ROLES_SECRET_DIR": str(partial_dir), "POSTGRESQL_USER": "darwin"},
        )
        assert res_partial.proc.returncode == 0 and "[INFO]" in res_partial.proc.stderr
        assert "[WARN]" not in res_partial.proc.stderr

        # Absent non-KG role secret file (archive-rw) -> [WARN]
        no_rw_dir = _seed_role_secret_files(
            tmp_path / "no_rw", {"archive-ro": "RoOnly!2", "kg-rw": "KgOnly!3"}
        )
        res_no_rw = RoleInitDriver().run_script(
            tmp_path / "no_rw_run",
            SCRIPT_30,
            env_overrides={"PG_ROLES_SECRET_DIR": str(no_rw_dir), "POSTGRESQL_USER": "darwin"},
        )
        assert res_no_rw.proc.returncode == 0 and "[WARN]" in res_no_rw.proc.stderr
        assert "darwin_archive_rw" in res_no_rw.proc.stderr

    @pytest.mark.parametrize(
        "bad_pw",
        [b"", b"pw\n", b"pw\r\n", b"a\nb", b"a\x00b", b"   "],
        ids=["empty", "lf", "crlf", "embedded_lf", "nul", "whitespace"],
    )
    def test_t5_30_rejects_malformed_secret_passwords_with_warn(self, tmp_path, bad_pw):
        sec_dir = _seed_role_secret_files(
            tmp_path / "secrets", {"archive-rw": bad_pw, "archive-ro": "RoValid!2"}
        )
        res = RoleInitDriver().run_script(
            tmp_path / "run",
            SCRIPT_30,
            env_overrides={"PG_ROLES_SECRET_DIR": str(sec_dir), "POSTGRESQL_USER": "darwin"},
        )
        assert res.proc.returncode == 0 and "SURVIVED_SOURCE" in res.proc.stdout
        assert "[WARN]" in res.proc.stderr
        assert not any("-v role=darwin_archive_rw" in c.args for c in res.calls)
        assert any("-v role=darwin_archive_ro" in c.args for c in res.calls)

    def test_t5_30_distinguishes_unreadable_file_with_warn(self, tmp_path):
        src = SCRIPT_30.read_text()
        assert "! -e" in src and "! -r" in src
        if os.geteuid() == 0:
            pytest.skip("chmod 0000 is bypassed as euid=0")
        sec_dir = _seed_role_secret_files(
            tmp_path / "unreadable",
            {"archive-rw": "RwUnreadable!1", "archive-ro": "RoReadable!2"},
        )
        unreadable_file = sec_dir / "archive-rw" / "password"
        unreadable_file.chmod(0o000)
        try:
            res = RoleInitDriver().run_script(
                tmp_path / "run",
                SCRIPT_30,
                env_overrides={"PG_ROLES_SECRET_DIR": str(sec_dir), "POSTGRESQL_USER": "darwin"},
            )
        finally:
            unreadable_file.chmod(0o444)
        assert res.proc.returncode == 0 and "SURVIVED_SOURCE" in res.proc.stdout
        assert "[WARN]" in res.proc.stderr
        assert "darwin_archive_ro" in res.raw_args

    def test_t5_30_per_role_failure_isolation_and_no_password_in_warn(self, tmp_path):
        pws = self._default_pws()
        sec_dir = _seed_role_secret_files(tmp_path / "secrets", pws)
        res = RoleInitDriver().run_script(
            tmp_path / "iso",
            SCRIPT_30,
            env_overrides={"PG_ROLES_SECRET_DIR": str(sec_dir), "POSTGRESQL_USER": "darwin"},
            stub_body='if [[ "$ARGS" == *"darwin_archive_rw"* ]]; then echo "ERR_RW" >&2; exit 2; fi; exit 0',
        )
        assert res.proc.returncode == 0 and "SURVIVED_SOURCE" in res.proc.stdout
        assert "[WARN]" in res.proc.stderr
        assert "darwin_archive_ro" in res.raw_args and "darwin_kg_rw" in res.raw_args
        for pw in pws.values():
            assert pw not in res.proc.stderr + res.proc.stdout + res.raw_args

    @pytest.mark.parametrize(
        "bad_env",
        [
            {"ARCHIVE_RW_USER": "darwin"},
            {"ARCHIVE_RO_USER": "postgres"},
            {"KG_RW_USER": "pg_monitor"},
            {"ARCHIVE_RW_USER": "same_r", "ARCHIVE_RO_USER": "SAME_R"},
            {"ARCHIVE_RW_USER": "bad;drop"},
            {"IAM_PG_DB": "postgres"},
            {"ARCHIVE_PG_DB": "template1"},
            {"POSTGRESQL_DATABASE": "template0"},
            {"ARCHIVE_PG_DB": "DARWIN_IAM"},
            {"POSTGRESQL_DATABASE": "darwin_events"},
        ],
    )
    def test_t5_30_rejects_reserved_duplicate_or_invalid_identifiers(self, tmp_path, bad_env):
        sec_dir = _seed_role_secret_files(tmp_path / "secrets", self._default_pws())
        res = RoleInitDriver().run_script(
            tmp_path / "bad",
            SCRIPT_30,
            env_overrides={"PG_ROLES_SECRET_DIR": str(sec_dir), "POSTGRESQL_USER": "darwin", **bad_env},
        )
        assert res.proc.returncode == 0 and "SURVIVED_SOURCE" in res.proc.stdout
        assert res.aborted == "1"
        assert "[WARN]" in res.proc.stderr
        assert not any("CREATE ROLE" in c.stdin.upper() for c in res.calls)


# --------------------------------------------------------------------------- T-5: 35- grants enforcement
class TestT5GrantsScript35:
    """Behavior of 35-ensure-least-priv-grants.sh under `bash -eu` with stubbed `psql`."""

    @staticmethod
    def _has_priv_stub(output: str = "f", rc: int = 0) -> str:
        return (
            'if [[ "$STDIN_DATA" == *"bool_or"* && "$STDIN_DATA" == *"has_database_privilege"* ]]; then '
            f'printf "%s\\n" "{output}"; exit {rc}; fi; '
            'if [[ "$STDIN_DATA" == *"pg_database"* && "$STDIN_DATA" == *"THEN \'1\'"* ]]; then '
            'echo "1"; exit 0; fi; exit 0'
        )

    def test_t5_35_stage1_minimal_env_defaults_and_skips_cleanly(self, tmp_path):
        res = RoleInitDriver().run_script(
            tmp_path / "stage1",
            SCRIPT_35,
            env_overrides={},
            stub_body=self._has_priv_stub("f", 0),
        )
        assert res.proc.returncode == 0, f"35- failed under bash -eu:\n{res.proc.stderr}"
        assert "SURVIVED_SOURCE" in res.proc.stdout
        assert not any(tok in _normalize_sql_ws(res.raw_stdin) for tok in ("REVOKE ", "GRANT "))

    @pytest.mark.parametrize(
        "pre_bash,stub_output,stub_rc",
        [
            ("_DARWIN_ROLES_ABORTED=1", "f", 0),
            ("_DARWIN_ROLES_SKIPPED=1", "f", 0),
            ("", "t", 0),
            ("", "", 0),
            ("", "f", 2),
        ],
    )
    def test_t5_35_skips_when_aborted_skipped_or_public_connect_not_exact_f(
        self, tmp_path, pre_bash, stub_output, stub_rc
    ):
        sec_dir = _seed_role_secret_files(tmp_path / "secrets", {"archive-rw": "Rw!1", "archive-ro": "Ro!2"})
        res = RoleInitDriver().run_script(
            tmp_path / "skip",
            SCRIPT_35,
            env_overrides={"PG_ROLES_SECRET_DIR": str(sec_dir), "POSTGRESQL_USER": "darwin"},
            pre_bash=pre_bash,
            stub_body=self._has_priv_stub(stub_output, stub_rc),
        )
        assert res.proc.returncode == 0 and "SURVIVED_SOURCE" in res.proc.stdout
        assert not any(tok in _normalize_sql_ws(res.raw_stdin) for tok in ("REVOKE ", "GRANT "))

    @pytest.mark.parametrize(
        "bad_env",
        [
            {"ARCHIVE_RW_USER": "darwin"},
            {"ARCHIVE_RO_USER": "postgres"},
            {"KG_RW_USER": "pg_monitor"},
            {"ARCHIVE_RW_USER": "dup_role", "ARCHIVE_RO_USER": "DUP_ROLE"},
            {"ARCHIVE_RW_USER": "bad;drop"},
            {"IAM_PG_DB": "postgres"},
            {"ARCHIVE_PG_DB": "template1"},
            {"POSTGRESQL_DATABASE": "template0"},
            {"ARCHIVE_PG_DB": "DARWIN_IAM"},
            {"POSTGRESQL_DATABASE": "darwin_events"},
        ],
    )
    def test_t5_35_independently_rejects_reserved_duplicate_or_system_identifiers(self, tmp_path, bad_env):
        sec_dir = _seed_role_secret_files(tmp_path / "secrets", {"archive-rw": "Rw!1", "archive-ro": "Ro!2"})
        res = RoleInitDriver().run_script(
            tmp_path / "bad_role",
            SCRIPT_35,
            env_overrides={"PG_ROLES_SECRET_DIR": str(sec_dir), "POSTGRESQL_USER": "darwin", **bad_env},
            stub_body=self._has_priv_stub("f", 0),
        )
        assert res.proc.returncode == 0 and "SURVIVED_SOURCE" in res.proc.stdout
        assert "[WARN]" in res.proc.stderr
        assert not any(tok in _normalize_sql_ws(res.raw_stdin) for tok in ("REVOKE ", "GRANT "))

    def test_t5_35_enforces_minimal_dml_transactions_bool_or_and_to_regclass_guards(self, tmp_path):
        sec_dir = _seed_role_secret_files(
            tmp_path / "secrets",
            {"archive-rw": "Rw!1", "archive-ro": "Ro!2", "kg-rw": "Kg!3"},
        )
        res = RoleInitDriver().run_script(
            tmp_path / "happy",
            SCRIPT_35,
            env_overrides={"PG_ROLES_SECRET_DIR": str(sec_dir), "POSTGRESQL_USER": "darwin"},
            stub_body=self._has_priv_stub("f", 0),
        )
        assert res.proc.returncode == 0 and "SURVIVED_SOURCE" in res.proc.stdout

        # 5-DB bool_or PUBLIC check
        pub_check = next(c for c in res.calls if "bool_or" in c.stdin)
        assert "has_database_privilege('public', datname, 'CONNECT')" in pub_check.stdin
        assert "ARRAY[:'iam_db', :'kg_db', :'archive_db', 'postgres', 'template1']" in pub_check.stdin

        # Every mutating call wrapped in BEGIN; ... COMMIT;
        for call in res.calls:
            cu = _normalize_sql_ws(call.stdin)
            if "REVOKE " in cu or "GRANT " in cu:
                assert "BEGIN;" in cu and "COMMIT;" in cu, f"Non-atomic grant call: {call.args}"

        norm = _normalize_sql_ws(res.raw_stdin)
        assert 0 <= norm.find("REVOKE ALL ON DATABASE") < norm.find("GRANT CONNECT ON DATABASE")
        assert 0 <= norm.find("REVOKE ALL ON SCHEMA PUBLIC FROM") < norm.find("GRANT USAGE ON SCHEMA PUBLIC TO")

        # Strict D-4 minimal DML + SELECT,INSERT-only default privileges for archive_rw
        assert "GRANT SELECT, INSERT, UPDATE ON TABLE PUBLIC.CLOSED_EVENTS TO" in norm
        assert "GRANT SELECT, INSERT ON TABLE PUBLIC.CLOSED_REPORTS TO" in norm
        assert "GRANT SELECT ON TABLE PUBLIC.CLOSED_EVENTS, PUBLIC.CLOSED_REPORTS TO" in norm
        assert "GRANT SELECT, INSERT, UPDATE ON TABLE PUBLIC.KG_ENTITIES, PUBLIC.KG_RELATIONSHIPS TO" in norm
        assert "GRANT USAGE, SELECT ON SEQUENCE PUBLIC.KG_ENTITIES_ID_SEQ, PUBLIC.KG_RELATIONSHIPS_ID_SEQ TO" in norm
        assert "ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA PUBLIC GRANT SELECT, INSERT ON TABLES TO %I',:'OWNER',:'RW'" in norm

        # Per-relation to_regclass guards
        for rel in (
            "public.closed_events",
            "public.closed_reports",
            "public.kg_entities",
            "public.kg_relationships",
            "public.kg_entities_id_seq",
            "public.kg_relationships_id_seq",
        ):
            assert f"to_regclass('{rel}')" in res.raw_stdin, f"Missing to_regclass guard for {rel}"

        # Zero DELETE / TRUNCATE / UPDATE on closed_reports in ANY GRANT statement
        grant_stmts = re.findall(r"GRANT[^;'\\]+", norm)
        assert grant_stmts, "Expected GRANT statements in 35-"
        for stmt in grant_stmts:
            assert "DELETE" not in stmt, f"DELETE must never be granted: {stmt}"
            assert "TRUNCATE" not in stmt, f"TRUNCATE must never be granted: {stmt}"
            if "CLOSED_REPORTS" in stmt:
                assert "UPDATE" not in stmt, f"UPDATE must never be granted on closed_reports: {stmt}"

    def test_t5_35_public_reset_failure_gates_db_grants_and_isolates_failures(self, tmp_path):
        sec_dir = _seed_role_secret_files(
            tmp_path / "secrets",
            {"archive-rw": "Rw!1", "archive-ro": "Ro!2", "kg-rw": "Kg!3"},
        )
        # Fail archive PUBLIC reset -> archive RW/RO grants skipped, KG grants still run
        stub_reset = (
            'if [[ "$STDIN_DATA" == *"bool_or"* ]]; then echo "f"; exit 0; fi; '
            'if [[ "$STDIN_DATA" == *"THEN \'1\'"* ]]; then echo "1"; exit 0; fi; '
            'if [[ "$ARGS" == *"-d darwin_events"* && "$STDIN_DATA" == *"REVOKE ALL ON SCHEMA public FROM PUBLIC"* ]]; then exit 2; fi; '
            'exit 0'
        )
        res_gate = RoleInitDriver().run_script(
            tmp_path / "gate",
            SCRIPT_35,
            env_overrides={"PG_ROLES_SECRET_DIR": str(sec_dir), "POSTGRESQL_USER": "darwin"},
            stub_body=stub_reset,
        )
        assert res_gate.proc.returncode == 0 and "[WARN]" in res_gate.proc.stderr
        assert not any("-v rw=" in c.args or "-v ro=" in c.args for c in res_gate.calls)
        assert any("-v kg_rw=" in c.args for c in res_gate.calls)

        # Fail archive rw grant only -> ro and kg_rw still run
        stub_iso = (
            'if [[ "$STDIN_DATA" == *"bool_or"* ]]; then echo "f"; exit 0; fi; '
            'if [[ "$STDIN_DATA" == *"THEN \'1\'"* ]]; then echo "1"; exit 0; fi; '
            'if [[ "$ARGS" == *"darwin_archive_rw"* && "$ARGS" == *"-d darwin_events"* ]]; then exit 2; fi; '
            'exit 0'
        )
        res_iso = RoleInitDriver().run_script(
            tmp_path / "iso",
            SCRIPT_35,
            env_overrides={"PG_ROLES_SECRET_DIR": str(sec_dir), "POSTGRESQL_USER": "darwin"},
            stub_body=stub_iso,
        )
        assert res_iso.proc.returncode == 0 and "[WARN]" in res_iso.proc.stderr
        assert any("-v ro=darwin_archive_ro" in c.args for c in res_iso.calls)
        assert any("-v kg_rw=darwin_kg_rw" in c.args for c in res_iso.calls)

    def test_t5_35_revoke_db_failure_logs_real_exit_code(self, tmp_path):
        sec_dir = _seed_role_secret_files(
            tmp_path / "secrets",
            {"archive-rw": "Rw!1", "archive-ro": "Ro!2", "kg-rw": "Kg!3"},
        )
        stub_fail = (
            'if [[ "$STDIN_DATA" == *"bool_or"* ]]; then echo "f"; exit 0; fi; '
            'if [[ "$STDIN_DATA" == *"THEN \'1\'"* ]]; then echo "1"; exit 0; fi; '
            'if [[ "$STDIN_DATA" == *"REVOKE ALL ON DATABASE"* ]]; then exit 2; fi; '
            'exit 0'
        )
        res = RoleInitDriver().run_script(
            tmp_path / "revoke_rc",
            SCRIPT_35,
            env_overrides={"PG_ROLES_SECRET_DIR": str(sec_dir), "POSTGRESQL_USER": "darwin"},
            stub_body=stub_fail,
        )
        assert res.proc.returncode == 0 and "SURVIVED_SOURCE" in res.proc.stdout
        assert "failed (rc=2)" in res.proc.stderr
        assert "failed (rc=0)" not in res.proc.stderr
