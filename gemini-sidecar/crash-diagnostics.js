// gemini-sidecar/crash-diagnostics.js
// @ai-rules:
// 1. Crash diagnostic formatting.

const fs = require('fs');

function isPoisonedProcessFailure(opts = {}) {
    if (!opts || typeof opts !== 'object') return false;
    const { code, signal, stderr = '', errorMessage = '', errorCode = '', timedOut = false, cancelled = false, cgroupDir = '/sys/fs/cgroup' } = opts;
    if (timedOut || cancelled || signal === 'SIGTERM' || signal === 'SIGKILL') return false;
    if (errorCode === 'EAGAIN' || errorCode === 'ENOMEM' || /\bspawn\s+(EAGAIN|ENOMEM)\b/.test(errorMessage)) return true;

    if (signal === 'SIGABRT' || (code != null && code !== 0)) {
        let current = NaN, max = NaN;
        let isMaxStr = false;
        try {
            current = Number(fs.readFileSync(`${cgroupDir}/pids.current`, 'utf8').trim());
            const maxStr = fs.readFileSync(`${cgroupDir}/pids.max`, 'utf8').trim();
            if (maxStr === 'max') isMaxStr = true;
            else max = Number(maxStr);
        } catch (e) { /* ignore */ }

        const POISON_RE = /EAGAIN|ENOMEM|Resource temporarily unavailable|pthread_create|newosproc|fork:\s*retry|uv_thread_create|uv_spawn/i;
        if (Number.isFinite(current) && Number.isFinite(max) && max > 0) {
            return (current / max >= 0.85) && POISON_RE.test(stderr);
        }
        
        if (isMaxStr || Number.isNaN(current) || Number.isNaN(max)) {
            return (Number.isFinite(current) && current >= 3480 && POISON_RE.test(stderr)) ||
                /\b(spawn|uv_spawn|uv_thread_create)\s+(EAGAIN|ENOMEM)\b|fork:\s*retry:\s*Resource temporarily unavailable|\bcannot fork\b|runtime:\s*failed to create new OS thread/i.test(stderr);
        }
    }
    return false;
}

function redactDiagnosticText(raw, maxLen = 2048) {
    if (!raw) return '';
    let s = String(raw);
    const cap = Math.max(maxLen * 4, 8192);
    const preTrunc = s.length > cap;
    if (preTrunc) s = s.slice(0, cap);
    let ret = s
        .replace(/-----BEGIN [A-Z0-9 _-]+-----[\s\S]*?(?:-----END [A-Z0-9 _-]+-----|$)/g, '<redacted-pem>')
        .replace(/:\/\/[^/\s@]+@/g, '://<redacted>@')
        .replace(/\b(Bearer|Basic|token)\s+[^\s,"']+/gi, '$1 <redacted>')
        .replace(/\b(ghp_|gho_|ghu_|ghs_|github_pat_|glpat-|sk-ant-|xox[abprs]-|AKIA)[A-Za-z0-9_-]+/g, '$1<redacted>')
        .replace(/\bAIza[0-9A-Za-z_-]{10,}\b/g, 'AIza<redacted>')
        .replace(/\bya29\.[0-9A-Za-z._-]+\b/g, 'ya29.<redacted>')
        .replace(/\beyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+/g, '<redacted-jwt>')
        .replace(/\b([A-Za-z_-]{0,64}(?:token|password|passwd|apikey|api_key|api-key|secret|private-token|x-auth-token)\s*[:=]\s*)[^\s,"']+/ig, '$1<redacted>');
    if (ret.length > maxLen || preTrunc) {
        ret = ret.slice(0, maxLen >= 512 ? maxLen - 13 : maxLen - 3) + (maxLen >= 512 ? '...[truncated]' : '...');
    }
    return ret;
}

function formatCrashDiagnostic({ code, signal, stderr = '', stdout = '' }) {
    const diag = `[CRASH] exit=${code ?? 'null'} signal=${signal ?? 'null'} stderr=${redactDiagnosticText(stderr, 2048).trim() || '(none)'}`;
    return stdout ? `${diag}\n\n${stdout}` : diag;
}

function buildFailedResult({ code, signal, stderr = '', stdout = '', usedModel, ...extra }) {
    return {
        status: 'failed',
        exitCode: code,
        signal,
        stderr,
        stdout,
        output: formatCrashDiagnostic({ code, signal, stderr, stdout }),
        source: 'stdout',
        usedModel,
        ...extra
    };
}

function settlePoison(err, code, signal, stderr, extraOutput, usedModel, state, resolveFn) {
    let poisoned = false, errText = '';
    if (err && isPoisonedProcessFailure({ errorCode: err.code, errorMessage: err.message })) {
        poisoned = true; errText = err.message || String(err);
    } else if (!err && isPoisonedProcessFailure({ code, signal, stderr })) {
        poisoned = true; errText = stderr || signal || 'Sidecar poisoned';
    }
    if (poisoned) {
        state.markPoisoned(errText);
        const cb = state.getCallbackResult();
        resolveFn({ ...buildFailedResult({ code: err ? null : code, signal, stderr: err ? errText : stderr, stdout: extraOutput, usedModel }), poisoned: true, ...(cb ? { callback_result: cb } : {}) });
        return true;
    }
    return false;
}

module.exports = { isPoisonedProcessFailure, formatCrashDiagnostic, buildFailedResult, settlePoison, redactDiagnosticText };
