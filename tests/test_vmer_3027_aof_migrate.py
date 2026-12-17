# BlackBoard/tests/test_vmer_3027_aof_migrate.py
# @ai-rules:
# 1. [Purpose]: 4-layer ATDD tests for VMER-3027 T-9 + Probe 5 Redis RDB->AOF migration hardening.
# 2. [Pattern]: Layer 3 AofMigrateDriver executes helm/files/redis-aof-migrate.sh under `/bin/sh` with Python stubs.
# 3. [Constraint]: Zero $( / $(( / $$ / ` -a ` anywhere in raw or helm-rendered script; bounded <= 5s runs.
"""ATDD specifications for hardened POSIX sh RDB->AOF migration (VMER-3027 T-9 / Probe 5)."""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.archive_dsl import HelmManifests, HelmRenderDriver

REPO_ROOT = Path(__file__).resolve().parent.parent
MIGRATE_SCRIPT = REPO_ROOT / "helm" / "files" / "redis-aof-migrate.sh"

_REDIS_SERVER_STUB = """#!{py}
import json, os, signal, sys, time
from pathlib import Path

stub_dir = Path(os.environ["STUB_DIR"])
data_dir = Path(os.environ["REDIS_DATA_DIR"])
events_log = stub_dir / "events.log"
args = sys.argv[1:]

def log_event(msg: str) -> None:
    with events_log.open("a") as f:
        f.write(msg + "\\n")

if len(args) >= 2 and args[-2:] == ["--appendonly", "no"]:
    (stub_dir / "bg.pid").write_text(str(os.getpid()))
    (stub_dir / "bg_args.json").write_text(json.dumps({{"args": args}}))
    log_event("bg_start")
    appendonly_dir = data_dir / "appendonlydir"
    saw_dir = appendonly_dir.is_dir()

    def _on_term(_signum, _frame):
        log_event("bg_sigterm")
        (stub_dir / "death_state.json").write_text(json.dumps({{
            "appendonlydir_existed_at_term": appendonly_dir.is_dir(),
            "saw_appendonlydir": saw_dir or appendonly_dir.is_dir(),
        }}))
        sys.exit(0)

    signal.signal(signal.SIGTERM, _on_term)
    signal.signal(signal.SIGINT, _on_term)
    shutdown_req = stub_dir / "shutdown.req"
    hang_shutdown = os.environ.get("STUB_HANG_SHUTDOWN") == "1"
    shutdown_rc = int(os.environ.get("STUB_SHUTDOWN_RC", "0"))
    while True:
        if appendonly_dir.is_dir():
            saw_dir = True
        if shutdown_req.exists():
            if hang_shutdown:
                log_event("shutdown_ignored")
                shutdown_req.unlink(missing_ok=True)
            else:
                (stub_dir / "bg_exit.json").write_text(json.dumps({{
                    "marker_existed_before_bg_exit": (data_dir / ".aof_migrated_ok").exists(),
                }}))
                log_event("bg_clean_shutdown")
                sys.exit(shutdown_rc)
        time.sleep(0.02)

log_event("exec_redis_server")
(stub_dir / "exec_env.json").write_text(json.dumps({{
    "has_rediscli_auth": "REDISCLI_AUTH" in os.environ,
    "rediscli_auth": os.environ.get("REDISCLI_AUTH"),
    "marker_existed_at_exec": (data_dir / ".aof_migrated_ok").exists(),
    "args": args,
}}))
sys.exit(0)
"""

_REDIS_CLI_STUB = """#!{py}
import json, os, sys
from pathlib import Path

stub_dir = Path(os.environ["STUB_DIR"])
data_dir = Path(os.environ["REDIS_DATA_DIR"])
args = sys.argv[1:]
if len(args) >= 2 and args[0] == "-h":
    cmd_args = args[2:]
else:
    cmd_args = args

cmd = " ".join(cmd_args)
with (stub_dir / "cli_calls.log").open("a") as f:
    f.write(json.dumps({{"cmd": cmd, "auth": os.environ.get("REDISCLI_AUTH")}}) + "\\n")

if cmd == "PING":
    if os.environ.get("STUB_PING_FAIL") == "1":
        sys.exit(1)
    print("PONG")
    sys.exit(0)

if cmd == "DBSIZE":
    if (stub_dir / "aof_configured").exists():
        out = os.environ.get("STUB_POST_DBSIZE", "5")
    else:
        out = os.environ.get("STUB_PRE_DBSIZE", "(integer) 5")
    if out:
        print(out)
    sys.exit(0)

if cmd == "CONFIG SET appendonly yes":
    (stub_dir / "aof_configured").write_text("1")
    if os.environ.get("STUB_NO_MANIFEST") != "1":
        aof_dir = data_dir / "appendonlydir"
        aof_dir.mkdir(parents=True, exist_ok=True)
        (aof_dir / "appendonly.aof.manifest").write_text("file appendonly.aof.1.base.rdb seq 1 type b\\n")
    print("OK")
    sys.exit(0)

if cmd == "INFO persistence":
    if os.environ.get("STUB_BGREWRITE_ERR") == "1":
        sys.stdout.write("# Persistence\\r\\naof_rewrite_in_progress:0\\r\\naof_rewrite_scheduled:0\\r\\naof_last_bgrewrite_status:err\\r\\n")
    elif (stub_dir / "aof_configured").exists():
        sys.stdout.write("# Persistence\\r\\naof_rewrite_in_progress:0\\r\\naof_rewrite_scheduled:0\\r\\naof_last_bgrewrite_status:ok\\r\\n")
    else:
        sys.stdout.write("# Persistence\\r\\naof_rewrite_in_progress:1\\r\\naof_rewrite_scheduled:0\\r\\naof_last_bgrewrite_status:ok\\r\\n")
    sys.exit(0)

if cmd == "INFO stats":
    if (stub_dir / "aof_configured").exists():
        exp = os.environ.get("STUB_POST_EXPIRED", "0")
    else:
        exp = os.environ.get("STUB_PRE_EXPIRED", "0")
    sys.stdout.write("# Stats\\r\\nexpired_keys:" + exp + "\\r\\n")
    sys.exit(0)

if cmd == "SHUTDOWN":
    (stub_dir / "shutdown.req").write_text("1")
    sys.exit(0)

sys.exit(0)
"""


@dataclass
class MigrateRunResult:
    """Captured outcome of executing redis-aof-migrate.sh under /bin/sh."""

    proc: subprocess.CompletedProcess[str]
    elapsed_s: float
    data_dir: Path
    stub_dir: Path
    bg_still_alive_on_exit: bool = False

    def read_json(self, filename: str) -> dict | None:
        p = self.stub_dir / filename
        return json.loads(p.read_text()) if p.exists() else None

    def events(self) -> list[str]:
        p = self.stub_dir / "events.log"
        return [ln for ln in p.read_text().splitlines() if ln.strip()] if p.exists() else []

    def cli_calls(self) -> list[dict]:
        p = self.stub_dir / "cli_calls.log"
        return [json.loads(ln) for ln in p.read_text().splitlines() if ln.strip()] if p.exists() else []


class AofMigrateDriver:
    """Layer 3: Executes redis-aof-migrate.sh under /bin/sh with isolated data dir and stubs."""

    def run(self, tmp_path: Path, *, env_overrides: dict[str, str] | None = None) -> MigrateRunResult:
        data_dir = tmp_path / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        stub_dir = tmp_path / "stub"
        stub_dir.mkdir(parents=True, exist_ok=True)
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir(parents=True, exist_ok=True)

        server_bin = bin_dir / "redis-server"
        server_bin.write_text(_REDIS_SERVER_STUB.format(py=sys.executable))
        server_bin.chmod(0o755)
        cli_bin = bin_dir / "redis-cli"
        cli_bin.write_text(_REDIS_CLI_STUB.format(py=sys.executable))
        cli_bin.chmod(0o755)

        env = {
            "PATH": f"{bin_dir}:/usr/bin:/bin",
            "HOME": str(tmp_path),
            "REDIS_DATA_DIR": str(data_dir),
            "STUB_DIR": str(stub_dir),
            "AOF_PING_TIMEOUT_S": "2",
            "AOF_REWRITE_TIMEOUT_S": "3",
            "AOF_SHUTDOWN_TIMEOUT_S": "2",
        }
        if env_overrides:
            env.update(env_overrides)

        script = MIGRATE_SCRIPT.read_text()
        t0 = time.monotonic()
        bg_still_alive = False
        try:
            proc = subprocess.run(
                [
                    "/bin/sh",
                    "-c",
                    script,
                    "redis-aof-migrate",
                    "--dir",
                    str(data_dir),
                    "--appendonly",
                    "yes",
                ],
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
        finally:
            pid_file = stub_dir / "bg.pid"
            if pid_file.exists():
                try:
                    pid = int(pid_file.read_text().strip())
                except ValueError:
                    pid = 0
                if pid > 0:
                    try:
                        os.kill(pid, 0)
                        bg_still_alive = True
                        os.kill(pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
        return MigrateRunResult(
            proc=proc,
            elapsed_s=time.monotonic() - t0,
            data_dir=data_dir,
            stub_dir=stub_dir,
            bg_still_alive_on_exit=bg_still_alive,
        )


def _assert_posix_safe(script: str) -> None:
    for forbidden in ("$(", "$((", "$$", " -a "):
        assert forbidden not in script, f"Forbidden construct {forbidden!r} found in script"


class TestRedisAofScriptSyntax:
    """Static POSIX sh and kubelet-expansion safety checks."""

    def test_raw_script_has_no_command_subst_or_double_dollar_or_test_a(self):
        _assert_posix_safe(MIGRATE_SCRIPT.read_text())

    @pytest.mark.skipif(shutil.which("helm") is None, reason="helm binary not installed")
    def test_helm_rendered_script_has_no_command_subst_or_double_dollar_or_test_a(self):
        render = HelmRenderDriver().render()
        cmd = HelmManifests.container(render.deployment("-redis"))["command"]
        _assert_posix_safe(cmd[2])


class TestRedisAofMigrationHardening:
    """Layer 1: T-9 + Probe 5 scenarios (a)-(g) for redis-aof-migrate.sh."""

    def test_a_boot1_migration_parity_writes_marker_after_shutdown_and_clears_auth(self, tmp_path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "dump.rdb").write_bytes(b"RDB_PAYLOAD")

        res = AofMigrateDriver().run(
            tmp_path,
            env_overrides={
                "REDIS_PASSWORD": "secret",
                "STUB_PRE_DBSIZE": "(integer) 5",
                "STUB_POST_DBSIZE": "5",
            },
        )
        assert res.proc.returncode == 0, res.proc.stderr
        assert (data_dir / ".aof_migrated_ok").exists()
        assert (data_dir / "dump.rdb.pre-aof").read_bytes() == b"RDB_PAYLOAD"
        assert not (data_dir / "dump.rdb.pre-aof.tmp").exists()

        bg_exit = res.read_json("bg_exit.json")
        assert bg_exit is not None and bg_exit["marker_existed_before_bg_exit"] is False
        exec_env = res.read_json("exec_env.json")
        assert exec_env is not None
        assert exec_env["marker_existed_at_exec"] is True
        assert exec_env["has_rediscli_auth"] is False
        assert any(c["auth"] == "secret" for c in res.cli_calls())

    def test_b_boot2_clean_aof_restart_deletes_pre_aof_and_marker_and_unsets_auth(self, tmp_path):
        data_dir = tmp_path / "data"
        aof_dir = data_dir / "appendonlydir"
        aof_dir.mkdir(parents=True)
        (aof_dir / "appendonly.aof.manifest").write_text("file base.rdb seq 1 type b\n")
        (data_dir / "dump.rdb").write_bytes(b"RDB_PAYLOAD")
        (data_dir / "dump.rdb.pre-aof").write_bytes(b"BACKUP")
        (data_dir / "dump.rdb.pre-aof.tmp").write_bytes(b"TMP")
        (data_dir / ".aof_migrated_ok").write_text("ok\n")

        res = AofMigrateDriver().run(tmp_path, env_overrides={"REDIS_PASSWORD": "secret"})
        assert res.proc.returncode == 0, res.proc.stderr
        assert not (data_dir / "dump.rdb.pre-aof").exists()
        assert not (data_dir / "dump.rdb.pre-aof.tmp").exists()
        assert not (data_dir / ".aof_migrated_ok").exists()
        assert (aof_dir / "appendonly.aof.manifest").exists()
        assert "bg_start" not in res.events()
        exec_env = res.read_json("exec_env.json")
        assert exec_env is not None and exec_env["has_rediscli_auth"] is False

    def test_c_boot2_after_crash_without_marker_preserves_pre_aof_backup(self, tmp_path):
        data_dir = tmp_path / "data"
        aof_dir = data_dir / "appendonlydir"
        aof_dir.mkdir(parents=True)
        (aof_dir / "appendonly.aof.manifest").write_text("file base.rdb seq 1 type b\n")
        (data_dir / "dump.rdb").write_bytes(b"RDB_PAYLOAD")
        (data_dir / "dump.rdb.pre-aof").write_bytes(b"BACKUP_SAFE")

        res = AofMigrateDriver().run(tmp_path, env_overrides={"REDIS_PASSWORD": "secret"})
        assert res.proc.returncode == 0, res.proc.stderr
        assert (data_dir / "dump.rdb.pre-aof").read_bytes() == b"BACKUP_SAFE"
        exec_env = res.read_json("exec_env.json")
        assert exec_env is not None and exec_env["has_rediscli_auth"] is False

    @pytest.mark.parametrize("bad_post", ["(integer) 3", "NOAUTH Authentication required.", ""])
    def test_d_key_drop_noauth_or_empty_dbsize_kills_pid_before_cleanup_and_preserves_backup(self, tmp_path, bad_post):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "dump.rdb").write_bytes(b"NEW_RDB")
        (data_dir / "dump.rdb.pre-aof").write_bytes(b"PRIOR_BACKUP")

        res = AofMigrateDriver().run(
            tmp_path,
            env_overrides={
                "REDIS_PASSWORD": "secret",
                "STUB_PRE_DBSIZE": "(integer) 5",
                "STUB_POST_DBSIZE": bad_post,
            },
        )
        assert res.proc.returncode != 0
        death = res.read_json("death_state.json")
        assert death is not None and death["appendonlydir_existed_at_term"] is True
        assert not (data_dir / "appendonlydir").exists()
        assert not (data_dir / ".aof_migrated_ok").exists()
        assert (data_dir / "dump.rdb.pre-aof").read_bytes() == b"PRIOR_BACKUP"
        assert res.read_json("exec_env.json") is None

    def test_e_bgrewrite_err_fails_fast_kills_pid_and_cleans_partial_aof(self, tmp_path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "dump.rdb").write_bytes(b"RDB_PAYLOAD")

        res = AofMigrateDriver().run(
            tmp_path,
            env_overrides={"REDIS_PASSWORD": "secret", "STUB_BGREWRITE_ERR": "1"},
        )
        assert res.proc.returncode != 0
        assert res.elapsed_s <= 5.0
        death = res.read_json("death_state.json")
        assert death is not None and death["appendonlydir_existed_at_term"] is True
        assert not (data_dir / "appendonlydir").exists()
        assert not (data_dir / ".aof_migrated_ok").exists()
        assert (data_dir / "dump.rdb.pre-aof").read_bytes() == b"RDB_PAYLOAD"
        assert res.read_json("exec_env.json") is None

    def test_f_hung_shutdown_times_out_kills_pid_and_omits_marker(self, tmp_path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "dump.rdb").write_bytes(b"RDB_PAYLOAD")

        res = AofMigrateDriver().run(
            tmp_path,
            env_overrides={
                "REDIS_PASSWORD": "secret",
                "STUB_HANG_SHUTDOWN": "1",
                "AOF_SHUTDOWN_TIMEOUT_S": "2",
            },
        )
        assert res.proc.returncode != 0
        assert res.bg_still_alive_on_exit is False
        assert res.elapsed_s <= 5.0
        assert not (data_dir / ".aof_migrated_ok").exists()
        assert (data_dir / "dump.rdb.pre-aof").read_bytes() == b"RDB_PAYLOAD"
        assert res.read_json("exec_env.json") is None
        assert res.read_json("death_state.json") is not None

    def test_g_clean_non_migration_boot_unsets_rediscli_auth(self, tmp_path):
        res = AofMigrateDriver().run(tmp_path, env_overrides={"REDIS_PASSWORD": "secret"})
        assert res.proc.returncode == 0, res.proc.stderr
        exec_env = res.read_json("exec_env.json")
        assert exec_env is not None
        assert exec_env["has_rediscli_auth"] is False

    def test_h_temp_migration_server_disables_rdb_save_and_binds_loopback_and_wipes_stale_dir(self, tmp_path):
        data_dir = tmp_path / "data"
        stale_dir = data_dir / "appendonlydir"
        stale_dir.mkdir(parents=True)
        (stale_dir / "stale.tmp").write_text("partial")
        (data_dir / "dump.rdb").write_bytes(b"RDB_PAYLOAD")

        res = AofMigrateDriver().run(
            tmp_path,
            env_overrides={"STUB_PRE_DBSIZE": "(integer) 5", "STUB_POST_DBSIZE": "7"},
        )
        assert res.proc.returncode == 0, res.proc.stderr
        assert (data_dir / ".aof_migrated_ok").exists()
        assert not (stale_dir / "stale.tmp").exists()
        bg_args = res.read_json("bg_args.json")
        assert bg_args is not None
        args = bg_args["args"]
        assert args[-6:] == ["--save", "", "--bind", "127.0.0.1", "--appendonly", "no"]

    def test_i_shutdown_nonzero_exit_aborts_without_marker(self, tmp_path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "dump.rdb").write_bytes(b"RDB_PAYLOAD")

        res = AofMigrateDriver().run(tmp_path, env_overrides={"STUB_SHUTDOWN_RC": "2"})
        assert res.proc.returncode != 0
        assert not (data_dir / ".aof_migrated_ok").exists()
        assert not (data_dir / "appendonlydir").exists()
        assert (data_dir / "dump.rdb.pre-aof").read_bytes() == b"RDB_PAYLOAD"
        assert res.read_json("exec_env.json") is None

    @pytest.mark.parametrize("env_extra", [
        {"STUB_PING_FAIL": "1", "AOF_PING_TIMEOUT_S": "1"},
        {"STUB_NO_MANIFEST": "1", "AOF_REWRITE_TIMEOUT_S": "1"},
    ])
    def test_j_ping_and_manifest_timeouts_abort_and_kill_bg(self, tmp_path, env_extra):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "dump.rdb").write_bytes(b"RDB_PAYLOAD")

        res = AofMigrateDriver().run(tmp_path, env_overrides=env_extra)
        assert res.proc.returncode != 0
        assert res.bg_still_alive_on_exit is False
        assert res.elapsed_s <= 5.0
        assert not (data_dir / "appendonlydir").exists()
        assert not (data_dir / ".aof_migrated_ok").exists()
        assert res.read_json("exec_env.json") is None

    @pytest.mark.parametrize("bad_pre", ["NOAUTH Authentication required.", "ERR operation not permitted"])
    def test_k_pre_dbsize_error_fails_parity_check(self, tmp_path, bad_pre):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "dump.rdb").write_bytes(b"RDB_PAYLOAD")

        res = AofMigrateDriver().run(
            tmp_path,
            env_overrides={"STUB_PRE_DBSIZE": bad_pre, "STUB_POST_DBSIZE": "5"},
        )
        assert res.proc.returncode != 0
        assert res.read_json("death_state.json") is not None
        assert not (data_dir / "appendonlydir").exists()
        assert not (data_dir / ".aof_migrated_ok").exists()
        assert res.read_json("exec_env.json") is None

    def test_l_ttl_key_expiry_during_rewrite_passes_parity_check(self, tmp_path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "dump.rdb").write_bytes(b"RDB_PAYLOAD")

        res = AofMigrateDriver().run(
            tmp_path,
            env_overrides={
                "STUB_PRE_DBSIZE": "(integer) 10",
                "STUB_POST_DBSIZE": "8",
                "STUB_PRE_EXPIRED": "5",
                "STUB_POST_EXPIRED": "7",
            },
        )
        assert res.proc.returncode == 0, res.proc.stderr
        assert (data_dir / ".aof_migrated_ok").exists()
        assert not (data_dir / ".rdb_exp.tmp").exists()
        assert not (data_dir / ".aof_exp.tmp").exists()
        assert res.read_json("exec_env.json") is not None

    def test_m_uncompensated_key_drop_with_equal_expired_keys_aborts(self, tmp_path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "dump.rdb").write_bytes(b"RDB_PAYLOAD")

        res = AofMigrateDriver().run(
            tmp_path,
            env_overrides={
                "STUB_PRE_DBSIZE": "(integer) 10",
                "STUB_POST_DBSIZE": "8",
                "STUB_PRE_EXPIRED": "5",
                "STUB_POST_EXPIRED": "5",
            },
        )
        assert res.proc.returncode != 0
        assert res.read_json("death_state.json") is not None
        assert not (data_dir / "appendonlydir").exists()
        assert not (data_dir / ".aof_migrated_ok").exists()
        assert (data_dir / "dump.rdb.pre-aof").read_bytes() == b"RDB_PAYLOAD"
        assert res.read_json("exec_env.json") is None

    def test_n_cp_failure_aborts_nonzero_before_starting_redis_server(self, tmp_path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        rdb = data_dir / "dump.rdb"
        rdb.write_bytes(b"RDB_PAYLOAD")
        if os.geteuid() != 0:
            rdb.chmod(0o000)
        else:
            bin_dir = tmp_path / "bin"
            bin_dir.mkdir(parents=True, exist_ok=True)
            cp_stub = bin_dir / "cp"
            cp_stub.write_text("#!/bin/sh\nexit 1\n")
            cp_stub.chmod(0o755)
        try:
            res = AofMigrateDriver().run(tmp_path)
        finally:
            rdb.chmod(0o644)

        assert res.proc.returncode != 0
        assert res.events() == []
        assert not (data_dir / "dump.rdb.pre-aof").exists()
        assert not (data_dir / ".aof_migrated_ok").exists()
        assert res.read_json("exec_env.json") is None
