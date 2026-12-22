// gemini-sidecar/cli-executor.js
// @ai-rules:
// 1. [Pattern]: All shared state (_callbackResult, currentTask) accessed via state.js getters/setters -- NEVER direct variables.
// 2. [Pattern]: resolveResult() is the single result resolution function for BOTH executeCLI and executeCLIStreaming.
//    Priority: callback -> cachedFindings (fs.watch) -> disk findings -> retry prompt -> stdout tail.
// 3. [Pattern]: No agent should ever run in plan mode in autonomous sidecars. All agents execute with --dangerously-skip-permissions (when autoApprove !== false).
// 4. [Pattern]: AGENT_EFFORT_LEVEL -> --effort flag on Claude CLI and Antigravity CLI.
// 5. [Pattern]: Claude --mcp-config resolved lazily (fs.existsSync at call time) so it picks up ~/.claude.json even when created after module load.
// 6. [Gotcha]: requestFindings spawns a second CLI process -- keep timeout low (90s) and never reject.
// 7. [Gotcha]: fs.watch cachedFindings is captured by closure in spawn callbacks -- not in state.js.
// 8. [Pattern]: is400SessionError detects Claude thinking-block corruption on --resume. executeCLIStreaming retries once without session (_retryWithoutSession flag prevents loops).
// 9. [Pattern]: options.model/effort/role override env (AGENT_MODEL/AGENT_EFFORT_LEVEL/AGENT_ROLE) at the per-task level.
//    Stored on state.getCurrentTask() (model/role) so resolveResult -> requestFindings can read them without threading
//    extra params through the whole call chain -- mirrors the existing sessionId bridging pattern.
// 10. [Pattern]: ROLE_SETTINGS_FILE maps a role to a --settings JSON path (native Claude Code permissions.deny).
//     Read-only roles explorer/architect/security_analyst share readonly-role-permissions.json, and any other
//     read-only-looking role name falls back to it via settingsFileForRole. CLAUDE_SETTINGS_DIR overrides
//     /app/claude-settings (tests). Engine-enforced, independent of validate-reviewer-bash.sh -- add an entry
//     here (not a hardcoded role check) when a future role needs its own permission boundary.
// 11. [Pattern]: executeCLI and executeCLIStreaming share getRetryOptions() for the agy session retry and the
//     invalid-model fallback -- change the triggers THERE, never inline. Both are one-shot (flag-bounded), agy-only /
//     model-line-only, and match stderr only (stdout is model text and can mention these phrases).
// 12. [Gotcha]: agy uses ~/.gemini/config/hooks.json for PreToolUse (validate-mutations.sh) and Stop (require-results.sh) as defense-in-depth.
//     Claude uses --settings permissions.deny files (ROLE_SETTINGS_FILE) for engine-level read-only enforcement.
// 13. [Pattern]: withTaskStorage() is the ONLY pre-task storage hook; both spawn paths call it. It pins options.cwd for the whole
//     task (so a concurrent or in-flight storage sweep never reclaims the live workspace), runs the 70%-watermark fast-path
//     check bounded by STORAGE_PRETASK_TIMEOUT_MS (default 5s; a slow CephFS call can never stall a task), and unpins in a finally.
//     The storage root comes from config.resolveStorageRoot() -- never re-inline a DEFAULT_WORK_DIR fallback chain here.
// 14. [Pattern]: createInactivityWatchdog enforces TWO limits: a sliding inactivity window (resolveTimeoutMs, reset on output) AND an
//     absolute wall-clock ceiling (MAX_TASK_WALL_MS, a fixed timer armed once at creation -- reset() can never extend it).
//     This watchdog is the PRIMARY timeout: its result.timedOut path must resolve before ws-client.js's outer backstop timer
//     (which carries a +15s grace). Both timeouts go SIGTERM -> SIGKILL after WATCHDOG_KILL_GRACE_MS.
// 15. [Gotcha]: a timed-out run never returns an empty result: buildTimeoutResult salvages state callback result / cached findings into
//     `output` (alongside the diagnostic) and keeps a stdout tail in `stdout` (diagnostic only -- ws-client forwards `output`).
//     A child that exits code 0 / no signal after the watchdog fired is a CLEAN exit and is never downgraded to a failure.
//     The child 'error' handler must NOT clear the watchdog once it has fired (that would cancel the pending SIGKILL escalation).

const cp = require('child_process'); const crypto = require('crypto');
const spawn = (...args) => cp.spawn(...args); const fs = require('fs'); const path = require('path'); const os = require('os');
const { AGENT_CLI, AGY_CLI, AGENT_MODEL, AGENT_ROLE, AGENT_EFFORT_LEVEL, resolveTimeoutMs, MAX_TASK_WALL_MS, MAX_TIMER_MS, DEFAULT_WORK_DIR, FINDINGS_FRESHNESS_MS, STORAGE_PRETASK_TIMEOUT_MS, resolveStorageRoot } = require('./config');
const state = require('./state');
const processGroup = require('./process-group'); const trackedSpawn = (...a) => processGroup.trackedSpawn(...a); const signalChildTree = (...a) => processGroup.signalChildTree(...a); const hasValidPgid = (...a) => processGroup.hasValidPgid(...a);
const { parseStreamLine } = require('./stream-parser');
const { createTaskUsageAccumulator, inferProvider } = require('./usage-tracker');
const { wsSend } = require('./ws-utils');
const { READ_ONLY_ROLES, isReadOnlyRoleName, isMutatingRoleName } = require('./roles');
const { setupGoogleAuthForAgy } = require('./credentials');
const { checkAndRecycleStorage, pinTaskCwd, unpinTaskCwd } = require('./storage-recycler');
const { buildFailedResult, isPoisonedProcessFailure, settlePoison } = require('./crash-diagnostics');
const { stripTaskTokens } = require('./spawn-env');
const CLAUDE_JSON_PATH = path.join(os.homedir(), '.claude.json');
function resolveEffectiveRole(role) {
    const raw = role || AGENT_ROLE || '';
    return String(raw).trim().toLowerCase().replace(/[^a-z0-9_-]/g, '');
}

function resolveModel(options, agentCli) {
  const effectiveRole = resolveEffectiveRole(options.role);
  if (options.model) return options.model;
  if (effectiveRole === 'explorer' && process.env.EPHEMERAL_MODEL_EXPLORER) {
    return process.env.EPHEMERAL_MODEL_EXPLORER;
  }
  return AGENT_MODEL || (agentCli === 'claude' ? 'claude-sonnet-5-6' : 'gemini-4-argon');
}

// Per-role native permission files (Claude Code engine-enforced deny rules).
// Only roles listed here get --settings; all other roles are unaffected.
const CLAUDE_SETTINGS_DIR = process.env.CLAUDE_SETTINGS_DIR || path.join(__dirname, 'claude-settings');
const READONLY_SETTINGS_FILE = `${CLAUDE_SETTINGS_DIR}/readonly-role-permissions.json`;
const DEVELOPER_SETTINGS_FILE = `${CLAUDE_SETTINGS_DIR}/developer-permissions.json`;
const ROLE_SETTINGS_FILE = {
    code_reviewer: `${CLAUDE_SETTINGS_DIR}/code-reviewer-permissions.json`,
    // Read-only roles on the Claude path (the agy path enforces these via validate-mutations.sh).
    // Claude uses engine-enforced deny settings files to block perimeter mutations and credential reads.
    explorer: READONLY_SETTINGS_FILE,
    architect: READONLY_SETTINGS_FILE,
    security_analyst: READONLY_SETTINGS_FILE,
};

// Read-only role detection is shared (roles.js): name heuristics fail closed for unlisted read-only-looking roles.
// Any role that is not an explicitly allowed mutating role gets the read-only deny file (fail closed).
function settingsFileForRole(role, workStyle) {
    if (role === 'developer') {
        return workStyle === 'atdd_green' ? DEVELOPER_SETTINGS_FILE : undefined;
    }
    if (ROLE_SETTINGS_FILE[role]) return ROLE_SETTINGS_FILE[role];
    if (!role || !isMutatingRoleName(role) || isReadOnlyRoleName(role)) {
        return READONLY_SETTINGS_FILE;
    }
    return undefined;
}

// Per-spawn env: the hook scripts (agy path) read DARWIN_WORK_STYLE from the CLI's environment. Set it per child from the
// task's own workStyle -- never from a process-global write -- so concurrent/rejected tasks cannot change a running task's lock.
function spawnEnv(workStyle) { return { ...stripTaskTokens(process.env), ...(workStyle ? { DARWIN_WORK_STYLE: workStyle } : {}), DARWIN_RUN_TOKEN: crypto.randomUUID() }; }

function createLineUsageEmitter(usageAcc, agentCli, model, ws, eventId) {
    if (!usageAcc) return () => {};
    const tracker = usageAcc.startSpawn(agentCli, inferProvider(agentCli, process.env), model);
    return (line) => {
        if (!line || !line.trim()) return;
        try {
            const delta = tracker.onLine(line);
            if (delta && delta.usage && ws) wsSend(ws, { type: 'token_usage', event_id: eventId, ...delta });
        } catch (err) {
            console.error(`[${new Date().toISOString()}] Usage tracking error: ${err.message}`);
        }
    };
}

function resolveWithUsage(resolve, usageAcc, payload) {
    let summary = {};
    try { summary = usageAcc ? usageAcc.summary() : {}; } catch {}
    resolve({ ...summary, ...payload });
}

// Fallback model per CLI for the invalid-model retry (see getRetryOptions).
const FALLBACK_MODEL = {
    claude: 'claude-sonnet-5-6',
    agy: 'gemini-4-argon',
};

// Minimum load-bearing deny rules the settings-validity check requires (below) --
// a near-empty-but-shape-valid file would previously pass a bare "non-empty array" check
// while providing almost no real restriction. Checking for a representative sample across
// perimeter categories (git commit, git push, cluster mutations) catches wholesale content
// tampering/corruption without needing to enumerate every rule in the real file.
const REQUIRED_DENY_RULES_BY_ROLE = {
    default: ['Bash(git commit *)', 'Bash(git push *)', 'Bash(kubectl apply *)'],
    developer: ['Edit(**/tests/**)', 'Write(**/tests/**)'],
};
const REQUIRED_DENY_RULES = REQUIRED_DENY_RULES_BY_ROLE.default;

// agy rejects a model name that already carries an effort suffix alongside --effort, so
// peel any trailing "-low|medium|high|xhigh|max" off the model and let it win as the effort.
function splitModelEffortSuffix(model, effort) {
    let m;
    while ((m = model.match(/^(.+)-(low|medium|high|xhigh|max)$/))) {
        model = m[1];
        effort = m[2];
    }
    return { model, effort };
}

function buildCLICommand(prompt, options = {}) {
    const agentCli = options.agentCli || AGENT_CLI;
    if (agentCli !== 'claude' && agentCli !== 'agy') { throw new Error(`Unsupported AGENT_CLI: ${agentCli}. Supported runtimes: 'claude', 'agy'`); }
    const effectiveRole = resolveEffectiveRole(options.role);

    if (agentCli === 'agy') {
        const args = [];
        const binary = AGY_CLI;

        // No agent runs in plan mode in autonomous sidecars.
        // Safety boundaries are enforced by PreToolUse hook (validate-mutations.sh).
        if (options.autoApprove !== false) {
            args.push('--dangerously-skip-permissions');
        }
        args.push('--output-format', 'stream-json');
        // NOTE: Never pass --input-format stream-json; it conflicts with command-line -p prompt!

        // Model & effort normalization to prevent CLI conflict errors
        let model = resolveModel(options, agentCli);
        let effort = options.effort || AGENT_EFFORT_LEVEL || process.env.AGENT_EFFORT_LEVEL || process.env.AGENT_EFFORT;

        ({ model, effort } = splitModelEffortSuffix(model, effort));
        effort = effort || 'high'; // agy requires explicit --effort for flash/pro models

        if (model) args.push('--model', model);
        if (effort) args.push('--effort', effort);
        if (options.conversationId || options.sessionId) {
            args.push('--conversation', options.conversationId || options.sessionId);
        }

        args.push('-p', prompt);
        return { binary, args };
    }

    if (agentCli === 'claude') {
        const args = [];
        if (fs.existsSync(CLAUDE_JSON_PATH)) {
            args.push('--mcp-config', CLAUDE_JSON_PATH);
        }
        const effectiveWorkStyle = options.workStyle || process.env.DARWIN_WORK_STYLE || 'autonomous';
        const settingsFile = settingsFileForRole(effectiveRole, effectiveWorkStyle);
        if (settingsFile) {
            // Fail CLOSED, not a quiet degrade to hook-only enforcement: a role in
            // ROLE_SETTINGS_FILE EXPECTS the engine-enforced permissions.deny layer to
            // exist and be valid. Losing it silently (missing image layer, bad COPY, wrong
            // path, truncated/corrupted file) means this role now runs with a weaker
            // security posture than its own design assumes, with nothing but a log line
            // to notice. Checking existence alone (fs.existsSync) only proves the file is
            // THERE, not that Claude Code can actually parse and apply it -- verify it's
            // valid JSON with the expected shape before trusting it.
            let settingsValid = false;
            try {
                const parsed = JSON.parse(fs.readFileSync(settingsFile, 'utf8'));
                const denyList = parsed && parsed.permissions && parsed.permissions.deny;
                const requiredDenies = REQUIRED_DENY_RULES_BY_ROLE[effectiveRole] || REQUIRED_DENY_RULES_BY_ROLE.default;
                settingsValid = Array.isArray(denyList) && requiredDenies.every((rule) => denyList.includes(rule));
            } catch (e) {
                settingsValid = false;
            }
            if (!settingsValid) {
                const msg = `Expected --settings file missing or invalid for role '${effectiveRole}': ${settingsFile} -- refusing to launch without the native permissions.deny layer`;
                console.error(`[${new Date().toISOString()}] CRITICAL: ${msg}`);
                throw new Error(msg);
            }
            args.push('--settings', settingsFile);
        }
        // No agent runs in plan mode in autonomous sidecars.
        // Read-only boundaries are enforced by --settings permissions.deny and hooks.
        if (options.autoApprove !== false) {
            args.push('--dangerously-skip-permissions');
        }
        args.push('--output-format', 'stream-json', '--verbose');
        const model = resolveModel(options, agentCli);
        args.push('--model', model);
        const effort = options.effort || AGENT_EFFORT_LEVEL;
        if (effort) {
            args.push('--effort', effort);
        }
        if (options.sessionId) {
            args.push('--resume', options.sessionId);
        }
        const ultrathinkPrefix = effectiveRole === 'architect' ? 'ultrathink ' : '';
        args.push('-p', ultrathinkPrefix + prompt);
        return { binary: 'claude', args };
    }
}

function readFindings(workDir) {
    const findingsPath = `${workDir}/results/findings.md`;
    try {
        if (fs.existsSync(findingsPath)) {
            const stats = fs.statSync(findingsPath);
            const ageMs = Date.now() - stats.mtimeMs;
            if (ageMs > FINDINGS_FRESHNESS_MS) {
                console.log(`[${new Date().toISOString()}] findings.md is stale (${Math.round(ageMs/1000)}s old), ignoring`);
                return null;
            }
            const content = fs.readFileSync(findingsPath, 'utf8').trim();
            fs.unlinkSync(findingsPath);
            console.log(`[${new Date().toISOString()}] Read findings from ${findingsPath} (${content.length} chars)`);
            if (content.length > 0) return content;
            console.log(`[${new Date().toISOString()}] Findings file was empty`);
        }
    } catch (err) {
        console.log(`[${new Date().toISOString()}] Could not read findings file: ${err.message}`);
    }
    return null;
}

function stdoutFallback(effectiveOutput) {
    const MAX_FALLBACK_CHARS = 3000;
    if (effectiveOutput.length <= MAX_FALLBACK_CHARS) {
        console.log(`[${new Date().toISOString()}] No findings, using full stdout (${effectiveOutput.length} chars)`);
        return effectiveOutput;
    }
    const tail = effectiveOutput.slice(-MAX_FALLBACK_CHARS);
    console.log(`[${new Date().toISOString()}] No findings, using stdout tail (${MAX_FALLBACK_CHARS} of ${effectiveOutput.length} chars)`);
    return `[...truncated planning output...]\n\n${tail}`;
}

/**
 * Unified result resolution for CLI close handlers.
 * Priority: callback -> cachedFindings -> disk findings -> retry -> stdout tail.
 */
async function resolveResult(opts) {
    const { callbackResult, cachedFindings, findingsPath, workDir, autoApprove, effectiveOutput, usageAcc, agentCli, ws, eventId, sessionId } = opts;

    if (callbackResult && callbackResult.length > 0) {
        console.log(`[${new Date().toISOString()}] Using callback result (${callbackResult.length} chars)`);
        return { output: callbackResult, source: 'callback' };
    }

    if (cachedFindings && cachedFindings.content && cachedFindings.content.length > 0) {
        console.log(`[${new Date().toISOString()}] Using cached findings (${cachedFindings.content.length} chars)`);
        try { if (fs.existsSync(findingsPath)) fs.unlinkSync(findingsPath); } catch(e) {}
        return { output: cachedFindings.content, source: 'findings' };
    }

    if (fs.existsSync(findingsPath)) {
        try {
            const content = fs.readFileSync(findingsPath, 'utf8').trim();
            fs.unlinkSync(findingsPath);
            if (content.length > 0) {
                console.log(`[${new Date().toISOString()}] Read findings from disk (${content.length} chars)`);
                return { output: content, source: 'findings' };
            }
        } catch (err) { console.log(`[${new Date().toISOString()}] Could not read findings file: ${err.message}`); }
    }

    const task = state.getCurrentTask();
    const effectiveMode = opts.mode || task?.mode;
    if (effectiveMode === 'message' || !sessionId) {
        return { output: stdoutFallback(effectiveOutput), source: 'stdout' };
    }

    console.log(`[${new Date().toISOString()}] No findings, requesting report from agent`);
    const model = task?.model || '';
    const role = task?.role || '';
    const workStyle = task?.workStyle || '';
    const retryFindings = await requestFindings(workDir, autoApprove, model, role, workStyle, { usageAcc, agentCli, ws, eventId, sessionId });
    if (retryFindings) {
        if (typeof retryFindings === 'object' && retryFindings.poisoned) {
            return { output: stdoutFallback(effectiveOutput), source: 'stdout', poisoned: true };
        }
        return { output: retryFindings, source: 'findings' };
    }

    return { output: stdoutFallback(effectiveOutput), source: 'stdout' };
}

async function requestFindings(workDir, autoApprove, model, role, workStyle, usageOpts = {}) {
    const prompt = 'You completed your task but did not write a completion report. '
        + 'Write a brief summary of what you did to ./results/findings.md now. '
        + 'Include: files changed, what was implemented or verified, and the outcome.';
    // buildCLICommand can now throw (fail-closed on a missing --settings file) -- this
    // function must never reject (ai-rule 6), so catch it here and resolve(null) the
    // same as any other retry failure, rather than let it surface as an unhandled
    // rejection through resolveResult's un-guarded `await requestFindings(...)` call.
    let binary, args;
    try {
        const rawSid = usageOpts.sessionId;
        const sessionId = (typeof rawSid === 'string' && /^[A-Za-z0-9_-]{2,64}$/.test(rawSid)) ? rawSid : null;
        if (!sessionId) return null;
        ({ binary, args } = buildCLICommand(prompt, { autoApprove, sessionId, model, role, workStyle }));
        if (sessionId && !args.includes('--resume') && !args.includes('--conversation')) args.push('--resume', sessionId);
    } catch (e) {
        console.log(`[${new Date().toISOString()}] Retry findings buildCLICommand failed: ${e.message}`);
        return null;
    }
    const { usageAcc = null, agentCli = AGENT_CLI, ws = null, eventId = '' } = usageOpts;
    const emitLineUsage = createLineUsageEmitter(usageAcc, agentCli, model, ws, eventId);
    return new Promise((resolve) => {
        let child = null;
        let lineBuffer = '';
        const timeout = setTimeout(() => {
            if (child) signalChildTree(child, 'SIGKILL');
            resolve(null);
        }, 90000);
        if (timeout.unref) timeout.unref();

        usageOpts.ws?.onActivity?.();
        let stderr = '';
        try { child = trackedSpawn((...a) => cp.spawn(...a), binary, args, { env: spawnEnv(workStyle), cwd: workDir, stdio: ['ignore', 'pipe', 'pipe'] }); }
        catch (err) { clearTimeout(timeout); if (isPoisonedProcessFailure({ errorCode: err.code, errorMessage: err.message })) { state.markPoisoned(err.message); return resolve({ poisoned: true, output: err.message }); } return resolve(null); }
        if (child.stdout) {
            child.stdout.on('data', (data) => {
                usageOpts.ws?.onActivity?.();
                if (usageAcc) {
                    lineBuffer += data.toString();
                    const lines = lineBuffer.split('\n');
                    lineBuffer = lines.pop();
                    for (const line of lines) emitLineUsage(line);
                }
            });
        }
        if (child.stderr) {
            child.stderr.on('data', (data) => {
                stderr += data.toString();
            });
        }
        child.on('close', (code, signal) => {
            clearTimeout(timeout);
            if (isPoisonedProcessFailure({ code, signal, stderr })) {
                state.markPoisoned(stderr || signal || 'Sidecar poisoned');
                resolve({ poisoned: true, output: stderr || signal || 'Sidecar poisoned' });
                return;
            }
            if (usageAcc && lineBuffer.trim()) {
                emitLineUsage(lineBuffer);
            }
            const findingsPath = `${workDir}/results/findings.md`;
            try {
                if (fs.existsSync(findingsPath)) {
                    const content = fs.readFileSync(findingsPath, 'utf8').trim();
                    fs.unlinkSync(findingsPath);
                    if (content.length > 0) return resolve(content);
                }
            } catch (e) { console.log(`[${new Date().toISOString()}] Retry findings read failed: ${e.message}`); }
            resolve(null);
        });
        child.on('error', (err) => {
            console.log(`[${new Date().toISOString()}] Retry spawn error: ${err.message}`);
            clearTimeout(timeout);
            if (isPoisonedProcessFailure({ errorCode: err.code, errorMessage: err.message })) {
                state.markPoisoned(err.message);
                resolve({ poisoned: true, output: err.message });
                return;
            }
            resolve(null);
        });
    });
}

function prepareResultsDir(workDir) {
    const resultsDir = `${workDir}/results`;
    try {
        if (fs.existsSync(resultsDir)) {
            const files = fs.readdirSync(resultsDir);
            for (const f of files) {
                fs.unlinkSync(`${resultsDir}/${f}`);
            }
        } else {
            fs.mkdirSync(resultsDir, { recursive: true });
        }
    } catch (err) {
        console.log(`[${new Date().toISOString()}] Results dir prep warning: ${err.message}`);
    }
}

// --- fs.watch helper (shared by both execution paths) ---
function watchResultsDir(workDir) {
    const resultsDir = `${workDir}/results`;
    const findingsPath = `${resultsDir}/findings.md`;
    let cachedFindings = null;
    let watcher = null;
    try {
        watcher = fs.watch(resultsDir, (eventType, filename) => {
            if (filename === 'findings.md' && (eventType === 'rename' || eventType === 'change')) {
                try {
                    if (fs.existsSync(findingsPath)) {
                        const raw = fs.readFileSync(findingsPath, 'utf8').trim();
                        cachedFindings = { content: raw, timestamp: Date.now() };
                        console.log(`[${new Date().toISOString()}] Preemptive read: findings.md (${raw.length} chars)`);
                    }
                } catch (err) {
                    console.log(`[${new Date().toISOString()}] Preemptive read failed: ${err.message}`);
                }
            }
        });
    } catch (err) {
        console.log(`[${new Date().toISOString()}] fs.watch setup failed: ${err.message}`);
    }
    return {
        get cachedFindings() { return cachedFindings; },
        findingsPath,
        close() { if (watcher) { try { watcher.close(); } catch(e) {} } },
    };
}

// Pre-task storage hook shared by executeCLI and executeCLIStreaming (see ai-rule 13).
// Pins cwd for the task lifetime, runs a time-bounded recycle check, runs fn, always unpins.
async function withTaskStorage(cwd, label, fn, opts = {}) {
    pinTaskCwd(cwd);
    try {
        let timer, onAbort;
        const racers = [
            checkAndRecycleStorage(resolveStorageRoot(cwd), cwd),
            new Promise((resolve) => {
                timer = setTimeout(() => {
                    console.warn(`[${new Date().toISOString()}] Storage check exceeded ${STORAGE_PRETASK_TIMEOUT_MS}ms before ${label}; continuing without waiting`);
                    resolve();
                }, STORAGE_PRETASK_TIMEOUT_MS);
            }),
        ];
        if (opts.signal) racers.push(new Promise((r) => {
            if (opts.signal.aborted) return r();
            onAbort = () => r();
            opts.signal.addEventListener('abort', onAbort, { once: true });
        }));
        try {
            await Promise.race(racers);
        } catch (err) {
            console.warn(`[${new Date().toISOString()}] Storage check failed before ${label}: ${err.message}`);
        } finally {
            clearTimeout(timer);
            if (onAbort && opts.signal) opts.signal.removeEventListener('abort', onAbort);
        }
        if (opts.signal?.aborted || opts.isAborted?.()) return { status: 'failed', cancelled: true, output: 'Cancelled', stderr: '' };
        return await fn();
    } finally {
        unpinTaskCwd(cwd);
    }
}

const WATCHDOG_KILL_GRACE_MS = 10000; // SIGTERM -> SIGKILL escalation delay
const TIMEOUT_STDOUT_TAIL_CHARS = 3000;

/**
 * Creates an inactivity + wall-clock watchdog for a spawned child process.
 *  - Sliding inactivity window (`timeoutMs`): re-armed by reset() whenever stdout/stderr emits data or on external activity.
 *  - Hard wall-clock ceiling (`maxWallMs`, default MAX_TASK_WALL_MS): a fixed timer armed ONCE at creation. reset() never touches
 *    it, so continuous activity can never extend a task past creation + maxWallMs.
 * When either limit is reached: marks child._timedOut / child._timeoutReason ('inactivity' | 'wall'), calls onTimeout(child, reason),
 * sends SIGTERM, then SIGKILL after WATCHDOG_KILL_GRACE_MS. A non-positive/invalid limit disables that limit only.
 * clear() stops every timer (including a pending SIGKILL) and makes later reset() calls no-ops.
 */
function createInactivityWatchdog(child, timeoutMs, onTimeout, maxWallMs = MAX_TASK_WALL_MS) {
    const validMs = (v) => (Number.isFinite(v) && v > 0 ? Math.min(v, MAX_TIMER_MS) : 0);
    const inactivityMs = validMs(timeoutMs);
    const wallMs = validMs(maxWallMs);
    if (!inactivityMs && !wallMs) {
        return { reset: () => {}, clear: () => {} };
    }

    let inactivityTimer = null;
    let wallTimer = null;
    let killTimer = null;
    let cleared = false;

    const clearLimitTimers = () => {
        if (inactivityTimer) { clearTimeout(inactivityTimer); inactivityTimer = null; }
        if (wallTimer) { clearTimeout(wallTimer); wallTimer = null; }
    };

    const clear = () => {
        cleared = true;
        clearLimitTimers();
        if (killTimer) { clearTimeout(killTimer); killTimer = null; }
    };

    const fire = (reason) => {
        if (cleared || child._timedOut) return;
        clearLimitTimers();
        child._timedOut = true;
        child._timeoutReason = reason;
        if (typeof onTimeout === 'function') {
            try { onTimeout(child, reason); } catch (_) {}
        }
        try {
            if (hasValidPgid(child)) signalChildTree(child, 'SIGTERM'); else child.kill('SIGTERM');
        } catch (err) {
            console.error(`[watchdog] Failed to send SIGTERM to child: ${err.message}`);
        }
        killTimer = setTimeout(() => {
            killTimer = null;
            if (child.exitCode != null || child.signalCode != null) return;
            try {
                if (hasValidPgid(child)) signalChildTree(child, 'SIGKILL'); else child.kill('SIGKILL');
            } catch (_) {}
        }, WATCHDOG_KILL_GRACE_MS);
        if (killTimer.unref) killTimer.unref();
    };

    const reset = () => {
        if (cleared || child._timedOut || !inactivityMs) return;
        if (inactivityTimer) clearTimeout(inactivityTimer);
        inactivityTimer = setTimeout(() => fire('inactivity'), inactivityMs);
        if (inactivityTimer.unref) inactivityTimer.unref();
    };

    if (wallMs) {
        wallTimer = setTimeout(() => fire('wall'), wallMs);
        if (wallTimer.unref) wallTimer.unref();
    }
    reset();

    return { reset, clear };
}

/**
 * Builds the result for a watchdog-terminated run (inactivity or wall-clock). Never returns an empty result:
 * a callback result / cached findings the agent produced before hanging are salvaged into `output` (after the
 * diagnostic), and the stdout tail is kept in `stdout` for diagnostics. `stdout` is deliberately NOT promoted to
 * `output`: stale partial progress text must not be mistaken for the task's final report.
 */
function buildTimeoutResult({ child, code, timeoutMs, stderr, effectiveOutput, watch, usedModel, sessionId }) {
    const toMinutes = (ms) => Math.max(1, Math.round(ms / 60000));
    const diagnostic = child._timeoutReason === 'wall'
        ? `Task execution timed out: exceeded maximum wall-clock time of ${toMinutes(MAX_TASK_WALL_MS)} minutes`
        : `Task execution timed out: no output received for ${toMinutes(timeoutMs)} minutes`;

    const callbackResult = state.getCallbackResult();
    state.resetCallbackResult();
    const findings = watch?.cachedFindings?.content;
    const salvaged = (callbackResult && callbackResult.length > 0 ? callbackResult : '')
        || (findings && findings.length > 0 ? findings : '');
    const salvageSource = callbackResult && callbackResult.length > 0 ? 'callback' : 'findings';

    const text = effectiveOutput || '';
    const stdoutTail = text.length > TIMEOUT_STDOUT_TAIL_CHARS
        ? `[...truncated...]\n${text.slice(-TIMEOUT_STDOUT_TAIL_CHARS)}`
        : text;

    const result = {
        status: 'failed',
        timedOut: true,
        timeoutReason: child._timeoutReason || 'inactivity',
        exitCode: code ?? 143,
        output: salvaged ? `${diagnostic}\n\n--- Partial result salvaged before timeout ---\n${salvaged}` : diagnostic,
        partialOutput: salvaged || null,
        stderr,
        stdout: stdoutTail,
        source: salvaged ? salvageSource : 'stdout',
        usedModel,
    };
    if (sessionId !== undefined) result.sessionId = sessionId;
    return result;
}

async function executeCLI(prompt, options = {}) {
    let localSessionId = options.sessionId || options.conversationId || null;
    const agentCli = options.agentCli || AGENT_CLI;
    if (agentCli === 'agy') {
        try {
            await setupGoogleAuthForAgy();
        } catch (err) {
            console.error(`[${new Date().toISOString()}] setupGoogleAuthForAgy failed before executeCLI: ${err.message}`);
        }
    }

    // buildCLICommand can throw (fail-closed on a missing/invalid --settings file --
    // see ROLE_SETTINGS_FILE above). No try/catch needed HERE: a synchronous throw
    // inside a `new Promise((resolve, reject) => {...})` executor is caught by the
    // Promise constructor itself per the ECMAScript spec and auto-rejects -- this is
    // guaranteed language behavior, not an assumption. Every real caller of
    // executeCLI (http-handler.js's /execute handler) already awaits it inside its
    // own try/catch, so a throw here degrades to a clean error response, never an
    // unhandled rejection. (Raised repeatedly in AI review across multiple rounds --
    // documenting the reasoning here rather than adding a redundant try/catch.)
    const usageAcc = options._usageAcc || createTaskUsageAccumulator();
    return withTaskStorage(options.cwd, 'executeCLI', () => new Promise((resolve, reject) => {
        const { binary, args } = buildCLICommand(prompt, {
            autoApprove: options.autoApprove, model: options.model, effort: options.effort,
            role: options.role, workStyle: options.workStyle, sessionId: options.sessionId, conversationId: options.conversationId,
        });

        console.log(`[${new Date().toISOString()}] Executing: ${AGENT_CLI} (prompt length: ${prompt.length})`);

        const workDir = options.cwd || DEFAULT_WORK_DIR;
        prepareResultsDir(workDir);
        const watch = watchResultsDir(workDir);

        const timeoutMs = resolveTimeoutMs(options.role || AGENT_ROLE);
        const usedModel = resolveModel(options, agentCli);
        const emitLineUsage = createLineUsageEmitter(usageAcc, agentCli, usedModel, null, '');
        let child, watchdog;
        let settled = false;
        try {
            child = trackedSpawn((...a) => cp.spawn(...a), binary, args, { env: spawnEnv(options.workStyle), cwd: workDir, stdio: ['ignore', 'pipe', 'pipe'] });            watchdog = createInactivityWatchdog(child, timeoutMs);        } catch (spawnErr) {
            settled = true;
            watch.close();
            if (child) try { signalChildTree(child, 'SIGKILL'); } catch (_) {}
            if (settlePoison(spawnErr, null, null, null, null, usedModel, state, (r) => resolveWithUsage(resolve, usageAcc, r))) return;
            reject(spawnErr);
            return;
        }

        let stdout = '';
        let stderr = '';
        let lineBuffer = '';
        let streamTextAccum = '';

        child.stdout.on('data', (data) => { watchdog.reset(); (options.ws?.onActivity || options.onActivity)?.();             const text = data.toString();
            stdout += text;
            lineBuffer += text;

            const lines = lineBuffer.split('\n');
            lineBuffer = lines.pop();
            for (const line of lines) {
                if (!line.trim()) continue;
                emitLineUsage(line);
                const parsed = parseStreamLine(line);
                if (parsed?.text) streamTextAccum += parsed.text;
                const task = state.getCurrentTask();
                const sid = parsed?.sessionId || (() => { try { const o = JSON.parse(line); return o.session_id || o.conversation_id; } catch(e){} })();
                if (sid) { localSessionId = sid; if (task) task.sessionId = sid; }
            }
        });

        child.stderr.on('data', (data) => { watchdog.reset(); (options.ws?.onActivity || options.onActivity)?.();             stderr += data.toString();
        });

        child.on('close', (code, signal) => {
            if (settled) return; settled = true; if (!child._timedOut) watchdog?.clear(); watch.close();

            if (lineBuffer.trim()) {
                emitLineUsage(lineBuffer);
                const parsed = parseStreamLine(lineBuffer);
                if (parsed?.text) streamTextAccum += parsed.text;
                const task = state.getCurrentTask();
                if (parsed?.sessionId) { localSessionId = parsed.sessionId; if (task) task.sessionId = parsed.sessionId; }
                if (!parsed?.sessionId) {
                    try {
                        const obj = JSON.parse(lineBuffer);
                        if (obj.session_id || obj.conversation_id) { localSessionId = obj.session_id || obj.conversation_id; if (task) task.sessionId = obj.session_id || obj.conversation_id; }
                    } catch (e) {}
                }
            }

            const effectiveOutput = streamTextAccum || stdout;

            console.log(`[${new Date().toISOString()}] ${AGENT_CLI} exited with code ${code}`);
            console.log(`[${new Date().toISOString()}] stdout (${effectiveOutput.length} chars): ${effectiveOutput}`);
            if (stderr) {
                console.log(`[${new Date().toISOString()}] stderr: ${stderr}`);
            }

            // A child that exited 0 with no signal finished cleanly (it won the race against SIGTERM) -- never downgrade it.
            if (child._timedOut && !(code === 0 && !signal)) {
                const tr = buildTimeoutResult({ child, code, timeoutMs, stderr, effectiveOutput, watch, usedModel });
                resolveWithUsage(resolve, usageAcc, { ...tr, usedModel });
                return;
            }

            if (code === 0) {
                try { return resolveWithUsage(resolve, usageAcc, { status: 'success', exitCode: code, output: JSON.parse(effectiveOutput), source: 'stdout', usedModel }); } catch (e) {}
                const callbackResult = state.getCallbackResult(); state.resetCallbackResult();
                resolveResult({ callbackResult, cachedFindings: watch.cachedFindings, findingsPath: watch.findingsPath, workDir, autoApprove: options.autoApprove !== false, effectiveOutput, usageAcc, agentCli, sessionId: localSessionId, mode: options.mode, ws: options.ws || { onActivity: options.onActivity }, eventId: options.eventId })
                    .then(res => resolveWithUsage(resolve, usageAcc, { status: 'success', exitCode: code, usedModel, ...res }))
                    .catch(err => { console.error(`resolveResult error: ${err.message}`); resolveWithUsage(resolve, usageAcc, { status: 'success', exitCode: code, output: stdoutFallback(effectiveOutput), source: 'stdout', usedModel }); });
            } else {
                if (code === null && signal) {
                    console.warn(`[${new Date().toISOString()}] CLI process exited via signal ${signal} (possible timeout or SIGKILL)`);
                }
                if (settlePoison(null, code, signal, stderr, effectiveOutput, usedModel, state, (r) => resolveWithUsage(resolve, usageAcc, r))) return;
                const retry = getRetryOptions(options, code, stderr);
                if (retry) {
                    console.log(`[${new Date().toISOString()}] ${retry.reason}`);
                    executeCLI(prompt, { ...retry.options, _usageAcc: usageAcc }).then(resolve).catch(reject);
                    return;
                }
                resolveWithUsage(resolve, usageAcc, buildFailedResult({ code, signal, stderr, stdout: effectiveOutput, usedModel }));
            }
        });

        child.on('error', (err) => {
            if (settled) return; settled = true; if (!child._timedOut) watchdog?.clear(); watch.close();
            if (settlePoison(err, null, null, null, null, usedModel, state, (r) => resolveWithUsage(resolve, usageAcc, r))) return;
            console.error(`[${new Date().toISOString()}] Spawn error:`, err.message);
            reject(err);
        });
    }), options);
}

async function executeCLIStreaming(ws, eventId, prompt, options = {}) {
    const agentCli = options.agentCli || AGENT_CLI;
    const isCancelled = () => Boolean(options.signal?.aborted || options.isAborted?.());
    if (agentCli === 'agy') {
        try {
            await setupGoogleAuthForAgy(options);
        } catch (err) {
            console.error(`[${new Date().toISOString()}] setupGoogleAuthForAgy failed before executeCLIStreaming: ${err.message}`);
        }
        if (isCancelled()) return { status: 'failed', cancelled: true, output: 'Cancelled', stderr: '' };
    }

    // Same guarantee as executeCLI above: a buildCLICommand throw auto-rejects this
    // Promise via the executor-throw-to-reject spec behavior. Every real caller
    // (ws-server.js task/followup handlers, ws-client.js reconnect path) already
    // awaits this inside its own try/catch, converting a throw into a clean WS error
    // message -- never an unhandled rejection.
    const usageAcc = options._usageAcc || createTaskUsageAccumulator();
    return withTaskStorage(options.cwd, 'executeCLIStreaming', () => new Promise((resolve, reject) => {
        if (isCancelled()) return resolve({ status: 'failed', cancelled: true, output: 'Cancelled', stderr: '' });
        const { binary, args } = buildCLICommand(prompt, {
            autoApprove: options.autoApprove, sessionId: options.sessionId, conversationId: options.conversationId,
            model: options.model, effort: options.effort, role: options.role, workStyle: options.workStyle,
        });

        console.log(`[${new Date().toISOString()}] Streaming exec: ${AGENT_CLI} (prompt: ${prompt?.length || 0} chars)`);

        const workDir = options.cwd || DEFAULT_WORK_DIR;
        prepareResultsDir(workDir);
        const watch = watchResultsDir(workDir);

        const timeoutMs = resolveTimeoutMs(options.role || AGENT_ROLE);
        const usedModel = resolveModel(options, agentCli);
        const emitLineUsage = createLineUsageEmitter(usageAcc, agentCli, usedModel, ws, eventId);
        let child, watchdog;
        let settled = false;
        try {
            child = trackedSpawn((...a) => cp.spawn(...a), binary, args, { env: spawnEnv(options.workStyle), cwd: workDir, stdio: ['ignore', 'pipe', 'pipe'] });            watchdog = createInactivityWatchdog(child, timeoutMs);        } catch (spawnErr) {
            settled = true;
            watch.close();
            if (child) try { signalChildTree(child, 'SIGKILL'); } catch (_) {}
            if (settlePoison(spawnErr, null, null, null, null, usedModel, state, (r) => resolveWithUsage(resolve, usageAcc, r))) return;
            reject(spawnErr);
            return;
        }

        // Only mutate the existing task object in place when it's the SAME logical call
        // (e.g. the is400SessionError retry-without-session recursion below, which shares
        // eventId with its parent invocation). Anything else finding a task already parked
        // here means a busy-guard was missed upstream (ws-server.js/ws-client.js) and two
        // calls genuinely overlapped -- clobbering that task's tracking in place would
        // silently corrupt its sessionId/cancel/kill bookkeeping. Replace it with a fresh
        // object instead, and log loudly so the missed guard is visible rather than a
        // silent cross-contamination.
        const existing = state.getCurrentTask();
        if (existing && existing.eventId === eventId) {
            existing.child = child;
            existing.model = options.model || '';
            existing.role = options.role || '';
            existing.sessionId = options.sessionId || options.conversationId || null;
        } else {
            if (existing) {
                console.error(`[${new Date().toISOString()}] WARNING: replacing in-flight task state for event ${existing.eventId} with unrelated task ${eventId} -- an upstream busy-guard was missed`);
            }
            state.setCurrentTask({ eventId, child, model: options.model || '', role: options.role || '', sessionId: options.sessionId || options.conversationId || null });
        }

        let stdout = '';
        let stderr = '';
        let lineBuffer = '';
        let streamTextAccum = '';

        child.stdout.on('data', (data) => {
            watchdog.reset();
            ws?.onActivity?.();
            const text = data.toString();
            stdout += text;
            lineBuffer += text;

            const lines = lineBuffer.split('\n');
            lineBuffer = lines.pop();
            for (const line of lines) {
                if (!line.trim()) continue;
                emitLineUsage(line);
                const parsed = parseStreamLine(line);
                const task = state.getCurrentTask();
                const sid = parsed?.sessionId || (() => { try { const o = JSON.parse(line); return o.session_id || o.conversation_id; } catch(e){} })();
                if (sid && task) task.sessionId = sid;
                if (parsed?.text) {
                    streamTextAccum += parsed.text;
                    wsSend(ws, { type: 'progress', event_id: eventId, message: parsed.text });
                }
            }
        });

        child.stderr.on('data', (data) => {
            watchdog.reset();
            ws?.onActivity?.();
            stderr += data.toString();
        });

        child.on('close', (code, signal) => {
            if (settled) return; settled = true; if (!child._timedOut) watchdog?.clear(); watch.close();

            if (lineBuffer.trim()) {
                emitLineUsage(lineBuffer);
                const parsed = parseStreamLine(lineBuffer);
                const task = state.getCurrentTask();
                if (parsed?.sessionId && task) task.sessionId = parsed.sessionId;
                if (!parsed?.sessionId) {
                    try {
                        const obj = JSON.parse(lineBuffer);
                        if (obj.session_id || obj.conversation_id) {
                            if (task) task.sessionId = obj.session_id || obj.conversation_id;
                        }
                    } catch (e) {}
                }
                if (parsed?.text) {
                    streamTextAccum += parsed.text;
                    wsSend(ws, { type: 'progress', event_id: eventId, message: parsed.text });
                }
            }
            const capturedSessionId = state.getCurrentTask()?.sessionId || options.sessionId || options.conversationId || null;

            const effectiveOutput = streamTextAccum || stdout;

            console.log(`[${new Date().toISOString()}] ${AGENT_CLI} exited code ${code} (${effectiveOutput.length} chars)`);
            if (effectiveOutput.length > 0) {
                console.log(`[${new Date().toISOString()}] ${AGENT_CLI} stdout: ${effectiveOutput}`);
            } else {
                console.log(`[${new Date().toISOString()}] WARNING: ${AGENT_CLI} produced EMPTY stdout`);
            }
            if (stderr) {
                console.log(`[${new Date().toISOString()}] ${AGENT_CLI} stderr: ${stderr}`);
            }

            if (child._timedOut && !(code === 0 && !signal)) {
                const tr = buildTimeoutResult({
                    child, code, timeoutMs, stderr, effectiveOutput, watch, sessionId: capturedSessionId, usedModel,
                });
                resolveWithUsage(resolve, usageAcc, tr);
                return;
            }

            if (code === 0) {
                try { return resolveWithUsage(resolve, usageAcc, { status: 'success', sessionId: capturedSessionId, output: JSON.parse(effectiveOutput), source: 'stdout' }); } catch (e) {}
                const callbackResult = state.getCallbackResult(); state.resetCallbackResult();
                resolveResult({ callbackResult, cachedFindings: watch.cachedFindings, findingsPath: watch.findingsPath, workDir, autoApprove: options.autoApprove !== false, effectiveOutput, usageAcc, agentCli, ws, eventId, sessionId: capturedSessionId, mode: options.mode })
                    .then(res => resolveWithUsage(resolve, usageAcc, { status: 'success', sessionId: capturedSessionId, ...res }))
                    .catch(err => { console.error(`resolveResult error: ${err.message}`); resolveWithUsage(resolve, usageAcc, { status: 'success', sessionId: capturedSessionId, output: stdoutFallback(effectiveOutput), source: 'stdout' }); });
            } else {
                if (code === null && signal) {
                    console.warn(`[${new Date().toISOString()}] [${eventId}] CLI process exited via signal ${signal} (possible timeout or SIGKILL)`);
                }
                if (settlePoison(null, code, signal, stderr, effectiveOutput, usedModel, state, (r) => resolveWithUsage(resolve, usageAcc, r))) return;
                if (!isCancelled() && options.sessionId && !options._retryWithoutSession && is400SessionError(effectiveOutput, stderr)) {
                    console.log(`[${new Date().toISOString()}] [${eventId}] 400 session error detected, retrying without --resume`);
                    executeCLIStreaming(ws, eventId, prompt, {
                        ...options, sessionId: null, conversationId: null, _retryWithoutSession: true, _usageAcc: usageAcc,
                    }).then(resolve).catch(reject);
                    return;
                }
                const retry = !isCancelled() ? getRetryOptions(options, code, stderr) : null;
                if (retry) {
                    console.log(`[${new Date().toISOString()}] [${eventId}] ${retry.reason}`);
                    executeCLIStreaming(ws, eventId, prompt, { ...retry.options, _usageAcc: usageAcc }).then(resolve).catch(reject);
                    return;
                }
                resolveWithUsage(resolve, usageAcc, { sessionId: capturedSessionId, ...buildFailedResult({ code, signal, stderr, stdout: effectiveOutput, usedModel }) });
            }
        });

        child.on('error', (err) => {
            if (settled) return; settled = true; if (!child._timedOut) watchdog?.clear(); watch.close();
            if (settlePoison(err, null, null, null, null, usedModel, state, (r) => resolveWithUsage(resolve, usageAcc, r))) return;
            console.error(`[${new Date().toISOString()}] Spawn error:`, err.message);
            reject(err);
        });
    }), options);
}

function is429Error(stderr) {
    if (!stderr) return false;
    const lower = stderr.toLowerCase();
    return lower.includes('429') || lower.includes('resource_exhausted') || lower.includes('rate limit');
}

function is400SessionError(output, stderr) {
    const combined = ((output || '') + (stderr || '')).toLowerCase();
    if (combined.includes('no conversation found')) return true;
    return combined.includes('400') && (
        combined.includes('thinking') ||
        combined.includes('redacted_thinking') ||
        combined.includes('text content blocks must be non-empty') ||
        combined.includes('invalid_request_error')
    );
}

// agy only, stderr only: stdout carries the model's own text, so matching it would re-run
// (and repeat any mutating tool calls of) a task that merely *talked about* a missing
// conversation. Matches per-line to avoid spurious retries when unrelated lines combine.
// `agentCli` is a parameter so the predicate stays testable.
function isAgySessionError(exitCode, stderr, agentCli = AGENT_CLI) {
    if (agentCli !== 'agy') return false;
    return (stderr || '').toLowerCase().split('\n').some((line) =>
        line.includes('conversation') && (line.includes('not found') || line.includes('corrupt') || line.includes('invalid')));
}

// A model-selection failure names the model on the same stderr line as the error marker.
// Bare `invalid_argument` also covers bad --effort flags, MCP errors and oversized context,
// none of which a model swap can fix -- so require the line to mention the model.
function isInvalidModelError(stderr) {
    return (stderr || '').toLowerCase().split('\n').some((line) =>
        line.includes('model') && (line.includes('not found') || line.includes('invalid_argument') || line.includes('invalid model')));
}

// Shared by executeCLI and executeCLIStreaming: decide whether a failed run gets ONE retry
// and with which options. Returns { reason, options } or null. Both retries re-run the whole
// prompt, so each is bounded by its own flag and gated as narrowly as the evidence allows.
function getRetryOptions(options, exitCode, stderr, agentCli = AGENT_CLI) {
    const retryCount = options._retryCount || 0;
    if (retryCount >= 1) return null;

    if ((options.conversationId || options.sessionId) && !options._retryWithoutSession && isAgySessionError(exitCode, stderr, agentCli)) {
        return {
            reason: 'agy session error detected, retrying without --conversation',
            options: { ...options, conversationId: null, sessionId: null, _retryWithoutSession: true, _retryCount: retryCount + 1 },
        };
    }
    if (!options._retriedModel && isInvalidModelError(stderr)) {
        const currentModel = resolveModel(options, agentCli);
        const primaryFallback = FALLBACK_MODEL[agentCli];
        const fallbackModel = (agentCli === 'agy' && currentModel === primaryFallback)
            ? 'gemini-4-hydrogen'
            : primaryFallback;
        // Retrying the model that just failed (e.g. claude already on the default) is pointless.
        if (fallbackModel && fallbackModel !== currentModel) {
            return {
                reason: `Invalid model error, retrying with ${fallbackModel}`,
                options: { ...options, model: fallbackModel, _retriedModel: true, _retryCount: retryCount + 1 },
            };
        }
    }
    return null;
}

module.exports = {
    buildCLICommand,
    executeCLI,
    executeCLIStreaming,
    resolveResult,
    readFindings,
    stdoutFallback,
    requestFindings,
    prepareResultsDir,
    is429Error,
    is400SessionError,
    isAgySessionError,
    isInvalidModelError,
    getRetryOptions,
    resolveModel,
    withTaskStorage,
    settingsFileForRole,
    createInactivityWatchdog,
    buildTimeoutResult,
    WATCHDOG_KILL_GRACE_MS,
};
