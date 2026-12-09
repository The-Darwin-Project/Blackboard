# BlackBoard/tests/test_subreaper.py
# @ai-rules:
# 1. [Constraint]: Execute Red-First tests proving subreaper.py doesn't exist and Dockerfile isn't updated.

import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SIDECAR_DIR = REPO_ROOT / "gemini-sidecar"
SUBREAPER_PY = SIDECAR_DIR / "subreaper.py"


def run_subreaper_probe(args: list[str], **kwargs) -> subprocess.CompletedProcess:
    """Helper to run the subreaper with the given arguments."""
    cmd = [sys.executable, "-I", "-S", str(SUBREAPER_PY)] + args
    return subprocess.run(cmd, capture_output=True, text=True, **kwargs)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux prctl/procfs only")
class TestSubreaperDomainIntent:
    """T-01: Linux prctl and zombie reaping."""

    def test_zombie_reaping_and_active_status(self, tmp_path):
        """
        Given prctl(PR_SET_CHILD_SUBREAPER) succeeds,
        When a grandchild is reparented and exits,
        Then /proc/<pid>/stat shows zero 'Z' zombies under subreaper.py
        And DARWIN_SUBREAPER_STATUS=active.
        """
        assert SUBREAPER_PY.exists(), f"Missing {SUBREAPER_PY}"
        
        script = """
import os, time, sys
if os.environ.get('DARWIN_SUBREAPER_STATUS') != 'active':
    sys.exit(99)
pid = os.fork()
if pid == 0:
    os.setsid()
    # grandchild exits immediately
    os._exit(42)
else:
    # main_pid sleeps
    time.sleep(0.8)
    sys.exit(0)
"""
        probe_py = tmp_path / "probe.py"
        probe_py.write_text(script)
        
        env = os.environ.copy()
        proc = subprocess.Popen([sys.executable, "-I", "-S", str(SUBREAPER_PY), sys.executable, str(probe_py)], env=env)
        
        time.sleep(0.3) # wait for grandchild to exit and subreaper to reap
        
        # Scan /proc/*/stat
        zombies = []
        for pdir in Path("/proc").glob("[0-9]*"):
            try:
                stat = (pdir / "stat").read_text().split()
                # stat[2] is state, stat[3] is ppid
                if stat[3] == str(proc.pid) and stat[2] == 'Z':
                    zombies.append(pdir.name)
            except (FileNotFoundError, IndexError, ValueError):
                pass
                
        assert len(zombies) == 0, f"Found zombie grandchildren: {zombies}"
        
        proc.wait(timeout=5)
        assert proc.returncode == 0

    def test_prctl_failure_degrades_gracefully(self, capsys):
        """
        Given prctl(PR_SET_CHILD_SUBREAPER) fails,
        When subreaper spawns the child,
        Then DARWIN_SUBREAPER_STATUS=degraded and WARNING is logged.
        """
        assert SUBREAPER_PY.exists(), f"Missing {SUBREAPER_PY}"
        
        import importlib.util
        import ctypes
        spec = importlib.util.spec_from_file_location("subreaper", SUBREAPER_PY)
        subreaper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(subreaper)
        
        with mock.patch("ctypes.CDLL") as mock_cdll, mock.patch("os.getpid") as mock_getpid:
            mock_libc = mock.Mock()
            mock_cdll.return_value = mock_libc
            mock_libc.prctl.return_value = -1 # simulate failure
            mock_getpid.return_value = 9999
            
            status = subreaper.setup_subreaper()
            assert status == "degraded"
            assert mock_libc.prctl.restype is ctypes.c_int
            assert "[subreaper] WARNING: prctl(PR_SET_CHILD_SUBREAPER) failed" in capsys.readouterr().err

    def test_sigpipe_restoration(self):
        """
        Given parent ignores SIGPIPE,
        When subreaper spawns a child,
        Then SIGPIPE disposition is restored in the spawned child.
        """
        assert SUBREAPER_PY.exists(), f"Missing {SUBREAPER_PY}"
        
        try:
            signal.signal(signal.SIGPIPE, signal.SIG_IGN)
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            
            proc = run_subreaper_probe(["sh", "-c", "grep ^SigIgn: /proc/self/status"])
            assert proc.returncode == 0
            
            mask_line = [line for line in proc.stdout.splitlines() if line.startswith("SigIgn:")]
            assert mask_line, "Could not find SigIgn in /proc/self/status"
            
            mask_val = mask_line[0].split()[1]
            mask = int(mask_val, 16)
            
            assert (mask & (1 << (signal.SIGPIPE - 1))) == 0, "SIGPIPE not restored"
            assert (mask & (1 << (signal.SIGXFSZ - 1))) == 0, "SIGXFSZ not restored"
        finally:
            signal.signal(signal.SIGPIPE, signal.SIG_DFL)
            signal.signal(signal.SIGXFSZ, signal.SIG_DFL)

    def test_signal_buffering_and_drain_ast(self):
        """
        Verify pre-main_pid signal buffering and WNOHANG drain cleanly via AST.
        """
        assert SUBREAPER_PY.exists(), f"Missing {SUBREAPER_PY}"
        content = SUBREAPER_PY.read_text()
        assert "_pending_sig" in content
        assert "WNOHANG" in content
        assert "main_pid = None" in content


class TestSubreaperExitCodes:
    """T-02: Exit code forwarding and SIGTERM."""

    def test_main_pid_exit_code_forwarded(self, tmp_path):
        assert SUBREAPER_PY.exists(), f"Missing {SUBREAPER_PY}"
        
        script = """
import os, sys, time
if os.fork() == 0:
    os.setsid()
    sys.exit(42) # reparented grandchild exits non-zero
time.sleep(0.1)
sys.exit(0) # main child exits 0
"""
        probe = tmp_path / "probe.py"
        probe.write_text(script)
        
        proc = run_subreaper_probe([sys.executable, str(probe)])
        assert proc.returncode == 0

    def test_sigterm_forwarded(self, tmp_path):
        assert SUBREAPER_PY.exists(), f"Missing {SUBREAPER_PY}"
        
        script = """
import time
time.sleep(10)
"""
        probe = tmp_path / "probe.py"
        probe.write_text(script)
        
        proc = subprocess.Popen([sys.executable, "-I", "-S", str(SUBREAPER_PY), sys.executable, str(probe)])
        time.sleep(0.5)
        proc.terminate()
        proc.wait(timeout=2)
        assert proc.returncode == 143 # 128 + 15

    def test_wnohang_handles_child_process_error(self):
        assert SUBREAPER_PY.exists(), f"Missing {SUBREAPER_PY}"
        # Purely checking that it's implemented via AST or running code.
        content = SUBREAPER_PY.read_text()
        assert "ChildProcessError" in content


class TestDockerfileAssertions:
    """T-03: Static Dockerfile assertions."""

    def test_dockerfile_subreaper_commands(self):
        dockerfile = SIDECAR_DIR / "Dockerfile"
        assert dockerfile.exists()
        lines = dockerfile.read_text().splitlines()
        
        # 1. COPY subreaper.py /app/subreaper.py
        assert any(l.strip() == "COPY subreaper.py /app/subreaper.py" for l in lines), "Missing COPY subreaper.py /app/subreaper.py"
        
        # 2. chown root:0 and chmod 0550 covers /app/subreaper.py strictly AFTER chown -R 1001:0 /app and BEFORE USER 1001
        chown_1001_idx = next(i for i, l in enumerate(lines) if "chown -R 1001:0" in l)
        user_1001_idx = next(i for i, l in enumerate(lines) if l.strip() == "USER 1001")
        
        chown_root_idx = next(i for i, l in enumerate(lines) if "chown -R root:0" in l and "/app/subreaper.py" in l)
        chmod_idx = next(i for i, l in enumerate(lines) if "chmod -R 0550" in l and "/app/subreaper.py" in l)
        
        assert chown_1001_idx < chown_root_idx < user_1001_idx
        assert chown_1001_idx < chmod_idx < user_1001_idx
        
        # 3. Smoke RUN checks BEFORE USER 1001
        smoke_idx = next(i for i, l in enumerate(lines) if 'RUN /usr/local/bin/python3 -I -S /app/subreaper.py node -e "process.exit(3)"; test $? -eq 3' in l)
        assert smoke_idx < user_1001_idx
        
        # 4. CMD ["/usr/local/bin/python3", "-I", "-S", "/app/subreaper.py", "node", "server.js"]
        assert any('CMD ["/usr/local/bin/python3", "-I", "-S", "/app/subreaper.py", "node", "server.js"]' in l for l in lines)
