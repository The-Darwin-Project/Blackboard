# gemini-sidecar/subreaper.py
# @ai-rules:
# 1. Container subreaper init wrapper
import os
import sys
import signal
import ctypes

main_pid = None
_pending_sig = None

def handler(signum, frame):
    global _pending_sig
    if main_pid is not None:
        try:
            os.kill(main_pid, signum)
        except ProcessLookupError:
            pass
    else:
        _pending_sig = signum

def setup_subreaper():
    if sys.platform == "linux":
        if os.getpid() == 1:
            return "active"
        try:
            try:
                libc = ctypes.CDLL(None)
            except Exception:
                libc = ctypes.CDLL("libc.so.6")
            libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
            libc.prctl.restype = ctypes.c_int
            rc = libc.prctl(36, 1, 0, 0, 0)
            if rc == 0:
                return "active"
        except Exception:
            pass
        sys.stderr.write("[subreaper] WARNING: prctl(PR_SET_CHILD_SUBREAPER) failed\n")
    return "degraded"

def main():
    global main_pid, _pending_sig
    if len(sys.argv) < 2:
        sys.exit(1)
        
    status = setup_subreaper()
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, handler)
    
    env = {**os.environ, "DARWIN_SUBREAPER_STATUS": status}
    main_pid = os.posix_spawnp(
        sys.argv[1], sys.argv[1:], env,
        setsigdef={signal.SIGPIPE, signal.SIGXFSZ}
    )
    
    if _pending_sig is not None:
        try:
            os.kill(main_pid, _pending_sig)
        except ProcessLookupError:
            pass
            
    while True:
        try:
            pid, sts = os.waitpid(-1, 0)
        except InterruptedError:
            continue
        except ChildProcessError:
            break
            
        if pid == main_pid:
            main_pid = None
            ec = os.waitstatus_to_exitcode(sts)
            exit_code = 128 + (-ec) if ec < 0 else ec
            while True:
                try:
                    wpid, _ = os.waitpid(-1, os.WNOHANG)
                    if wpid == 0:
                        break
                except InterruptedError:
                    continue
                except ChildProcessError:
                    break
            sys.exit(exit_code)

if __name__ == "__main__":
    main()