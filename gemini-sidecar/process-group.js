// gemini-sidecar/process-group.js
// @ai-rules:
// 1. Process group management and reaping logic.
const fs = require('fs');
function hasValidPgid(child) {
    return Boolean(child && Number.isInteger(child.pid) && child.pid > 1);
}
function findPidsByRunToken(token) {
    if (!token) return [];
    let pids = [], scanCount = 0;
    try {
        for (const entry of fs.readdirSync('/proc')) {
            const pid = Number(entry);
            if (Number.isInteger(pid) && pid > 1 && pid !== process.pid) {
                if (scanCount++ >= 4096) break;
                try {
                    const envBuf = fs.readFileSync(`/proc/${pid}/environ`);
                    const search = `DARWIN_RUN_TOKEN=${token}`;
                    const idx = envBuf.indexOf(search);
                    if (idx === 0 || (idx > 0 && envBuf[idx - 1] === 0)) {
                        const after = idx + search.length;
                        if (after === envBuf.length || envBuf[after] === 0) {
                            const stat = fs.readFileSync(`/proc/${pid}/stat`).toString();
                            const rparen = stat.lastIndexOf(')');
                            if (rparen > 0) {
                                const fields = stat.slice(rparen + 2).split(' ');
                                if (fields[0] !== 'Z') pids.push({ pid, pgid: Number(fields[2]) });
                            }
                        }
                    }
                } catch (e) {}
            }
        }
    } catch (e) {}
    return pids;
}
function signalChildTree(child, sig = "SIGTERM") {
    try { child?.kill?.(sig); } catch {}
    if (hasValidPgid(child)) {
        const tokenPids = findPidsByRunToken(child._darwinRunToken);
        const exited = (child.exitCode != null) || (child.signalCode != null);
        for (const { pid } of tokenPids) {
            try { process.kill(pid, sig); } catch {}
        }
        if (!exited || tokenPids.some((p) => p.pgid === child.pid)) {
            try { process.kill(-child.pid, sig); } catch {}
        }
    }
}
function sweepOrphanProcessGroup(child, graceMs = 2000) {
    if (hasValidPgid(child)) {
        signalChildTree(child, 'SIGTERM');
        const t = setTimeout(() => signalChildTree(child, 'SIGKILL'), graceMs);
        if (t.unref) t.unref();
        child.once('close', () => clearTimeout(t));
    }
}
function attachExitPipeDrain(child, idleDrainMs = 2000, maxCapMs = 10000) {
    if (hasValidPgid(child)) {
        child.on('exit', () => {
            signalChildTree(child, 'SIGTERM');
            let idleTimer = setTimeout(forceKill, idleDrainMs);
            const capTimer = setTimeout(forceKill, maxCapMs);
            if (idleTimer.unref) idleTimer.unref();
            if (capTimer.unref) capTimer.unref();
            function forceKill() {
                signalChildTree(child, 'SIGKILL');
                try { child.stdout?.destroy?.(); } catch {}
                try { child.stderr?.destroy?.(); } catch {}
            }
            const resetIdle = () => {
                clearTimeout(idleTimer);
                idleTimer = setTimeout(forceKill, idleDrainMs);
                if (idleTimer.unref) idleTimer.unref();
            };
            child.stdout?.on?.('data', resetIdle);
            child.stderr?.on?.('data', resetIdle);
            child.once('close', () => { clearTimeout(idleTimer); clearTimeout(capTimer); });
        });
    }
}
function trackedSpawn(spawnFn, binary, args, opts = {}) {
    const child = spawnFn(binary, args, { ...opts, detached: true });
    child._darwinRunToken = opts?.env?.DARWIN_RUN_TOKEN || '';
    attachExitPipeDrain(child);
    return child;
}
module.exports = { hasValidPgid, findPidsByRunToken, signalChildTree, sweepOrphanProcessGroup, attachExitPipeDrain, trackedSpawn };
