// gemini-sidecar/claude-guard.js
// @ai-rules:
// 1. [Pattern]: Merge-approval guard for the CLAUDE path. Claude Code PreToolUse hooks are HTTP
//    (POST /hooks/pre-tool-use in http-handler.js); the agy path uses hooks/validate-mutations.sh.
//    Both share hooks/merge-guard.js (classification) + approvalVerdict. The classifier's guardCategory selects the rule:
//    'git_merge' (guard code 1 on the agy side) = any role, approved === true AND approved_mr_sha == live HEAD;
//    'operational' (guard code 2) = normalised role must be `sysadmin` AND approved === true, NO SHA binding.
//    A call that is both is classified git_merge, so the SHA-bound rule always wins.
// 2. [Contract]: Returns null (allow) or a denial reason string. Malformed envelopes or NUL bytes
//    (rawName/rawCmd or recursive containsNulByte(payload), caught on error) fail CLOSED. Any failure while the call is
//    guarded (merge-class OR operational: analysis error, approval unreachable, git unavailable) => denial (fail CLOSED).
//    The role gate uses roles.js normalizeRole (validate-mutations.sh normalises its role the same way).
//    For MUTATING roles, calls that are not merge-class are never blocked here. READ-ONLY roles (roles.js) are
//    delegated wholesale to hooks/validate-mutations.sh (denylist + read-only tool allowlist + merge guard), on top of
//    Claude's engine-level permission files (cli-executor.js ROLE_SETTINGS_FILE). developer + atdd_green (deps.workStyle)
//    additionally runs that hook first for the test/spec tamper lock, then continues to the merge guard; missing/empty
//    deps.workStyle is treated as non-atdd_green because live http-handler.js supplies resolveWorkStyle().
// 3. [Constraint]: Latency budget < the hook timeout (cli-setup.js, 10s): shared TOTAL_BUDGET_MS=8500 across
//    atdd_green + Row 5 stages, with per-stage caps classify <=2.5s, approval fetch <=3s, git rev-parse <=1s.
//    classify runs in a CHILD PROCESS (async) so git never blocks the event loop. A timed-out hook is a non-blocking
//    error (fail-open), so we must answer with a denial ourselves before that.
// 4. [Gotcha]: The Claude payload carries `cwd`; git lookups (bare `git push`, HEAD SHA) MUST run there,
//    not in the sidecar's own cwd.
const cp = require('child_process');
const path = require('path');
const { isMutatingRoleName, normalizeRole } = require('./roles');
const mergeGuard = require('./hooks/merge-guard.js'); // approvalVerdict only; classification runs in a child process
const GUARD_SCRIPT = path.join(__dirname, 'hooks', 'merge-guard.js');
const VALIDATE_SCRIPT = path.join(__dirname, 'hooks', 'validate-mutations.sh');

const APPROVAL_TIMEOUT_MS = 3000;
const GIT_TIMEOUT_MS = 1000;
const READONLY_HOOK_TIMEOUT_MS = 9000; // validate-mutations.sh enforces its own 8s budget; this is the hard kill
const CLASSIFY_TIMEOUT_MS = 2500; // child kill deadline; the child enforces its own 1.5s git budget
const TOTAL_BUDGET_MS = 8500; // shared deadline across atdd_green + Row 5 stages (<10s Claude HTTP hook timeout)

function gitHead(cwd, timeoutMs = GIT_TIMEOUT_MS) {
  return new Promise((resolve, reject) => {
    cp.execFile('git', ['rev-parse', 'HEAD'], { cwd: cwd || undefined, timeout: Math.max(1, timeoutMs), killSignal: 'SIGKILL' },
      (err, out) => {
        if (err && (typeof err.code === 'string' || err.killed || err.signal)) {
          // true OS/spawn failure or timeout kill
          reject(err);
        } else {
          resolve(err ? '' : String(out).trim());
        }
      });
  });
}

function withTimeout(promise, ms) {
  let timer;
  const timeout = new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('timeout')), ms); });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

// Classification shells out to git (bare-push / alias lookups). Doing that synchronously would block the sidecar's
// event loop (WS, /health, other hooks), so run merge-guard.js --json as a child process instead. Resolves to the
// classify() result, or null when malformed. Rejects on spawn failure/timeout/garbled output (caller fails closed).
function classifyInChild(payload, timeoutMs = CLASSIFY_TIMEOUT_MS) {
  return new Promise((resolve, reject) => {
    const cwd = typeof payload?.cwd === 'string' ? payload.cwd : '';
    const child = cp.spawn(process.execPath, [GUARD_SCRIPT, '--json'], {
      env: { ...process.env, MERGE_GUARD_CWD: cwd }, stdio: ['pipe', 'pipe', 'ignore'],
    });
    const chunks = [];
    const killer = setTimeout(() => { child.kill('SIGKILL'); reject(new Error('classify timeout')); }, Math.max(1, timeoutMs));
    child.stdout.on('data', (c) => { chunks.push(Buffer.isBuffer(c) ? c : Buffer.from(String(c))); });
    child.on('error', (e) => { clearTimeout(killer); reject(e); });
    child.on('close', () => {
      clearTimeout(killer);
      try { resolve(JSON.parse(Buffer.concat(chunks).toString('utf8'))); } catch (e) { reject(e); }
    });
    child.stdin.on('error', () => {});
    child.stdin.end(JSON.stringify(payload ?? null));
  });
}

// Read-only roles on the Claude path get the SAME enforcement as the agy hook: run validate-mutations.sh (role
// denylist for shell, read-only tool allowlist for everything else, merge-approval guard) with the Claude payload
// as-is (it understands {tool_name, tool_input}). Spawned, never execSync: the sidecar event loop stays free (the
// script may call back into this process's /hook-status and /proxy/approval). Resolves to a denial reason or null.
function readOnlyRoleHook(payload, role, sidecarPort, workStyle, timeoutMs = READONLY_HOOK_TIMEOUT_MS) {
  return new Promise((resolve) => {
    const cwd = typeof payload?.cwd === 'string' && payload.cwd ? payload.cwd : undefined;
    const child = cp.spawn('bash', [VALIDATE_SCRIPT], {
      cwd,
      env: {
        ...process.env,
        AGENT_ROLE: role,
        SIDECAR_PORT: String(sidecarPort || process.env.PORT || 9090),
        // Task-scoped work style (never the process-global env) so the ATDD tamper lock sees the running task's style.
        ...(workStyle ? { DARWIN_WORK_STYLE: workStyle } : {}),
      },
      stdio: ['pipe', 'pipe', 'ignore'],
    });
    const chunks = [];
    const fail = (why) => resolve(role
      ? `Read-only role '${role}': tool call could not be validated (${why}); failing closed.`
      : `Unresolved or empty agent role: tool call could not be validated (${why}); failing closed.`);
    const killer = setTimeout(() => { child.kill('SIGKILL'); fail('timeout'); }, Math.max(1, timeoutMs));
    child.stdout.on('data', (c) => { chunks.push(Buffer.isBuffer(c) ? c : Buffer.from(String(c))); });
    child.on('error', (err) => { clearTimeout(killer); fail(`Hook OS/process failure (${err.code || err.message})`); });
    child.on('close', () => {
      clearTimeout(killer);
      try {
        const d = JSON.parse(Buffer.concat(chunks).toString('utf8'));
        if (d.decision === 'allow') return resolve(null);
        return resolve(d.reason || (role ? `Read-only role '${role}': tool call denied.` : 'Unresolved or empty agent role: tool call denied.'));
      } catch { return fail('unparseable hook output'); }
    });
    child.stdin.on('error', () => {});
    child.stdin.end(JSON.stringify(payload ?? null));
  });
}

function inHookExtraAllowed(lname, envVar) {
  if (!envVar) return false;
  return envVar.split(/[\s,]+/).map(s => s.trim().toLowerCase()).includes(lname);
}

/**
 * @param {object} payload   Claude PreToolUse payload ({tool_name, tool_input, cwd, ...})
 * @param {{fetchApproval: () => Promise<object>, role?: string, sidecarPort?: number, workStyle?: string}} deps  fetchApproval
 *   resolves the Brain approval JSON for the current event; role is the resolved per-task role (read-only roles get the
 *   full hook policy); workStyle is the per-task work style (developer + atdd_green also gets the tamper-lock hook)
 * @returns {Promise<string|null>} denial reason, or null to allow
 */
async function claudeMergeGuard(payload, deps) {
  // Row 1 - Envelope Validation
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    return 'Malformed or unrecognized tool payload (failing closed).';
  }
  if (mergeGuard.hasConflictingEnvelopes(payload)) return 'Malformed or unrecognized tool payload (failing closed).';
  
  const rawName = (payload.toolCall?.name || payload.tool_name || payload.functionCall?.name || '');
  const args = payload.toolCall?.args !== undefined ? payload.toolCall.args : (payload.tool_input !== undefined ? payload.tool_input : (payload.functionCall?.args !== undefined ? payload.functionCall.args : {}));
  const rawCmd = payload.toolCall?.args?.CommandLine ?? payload.toolCall?.args?.command ?? (payload.tool_input && payload.tool_input.command) ?? payload.functionCall?.args?.command ?? '';

  let hasNul = false;
  try {
    hasNul = mergeGuard.containsNulByte(payload);
  } catch {
    return 'Malformed or unrecognized tool payload (failing closed).';
  }
  if (!rawName || typeof rawName !== 'string' || !rawName.trim() || rawName.includes('\0') || (rawCmd !== null && rawCmd !== undefined && typeof rawCmd !== 'string') || (typeof rawCmd === 'string' && rawCmd.includes('\0')) || rawName.includes('|||') || hasNul) {
    return 'Malformed or unrecognized tool payload (failing closed).';
  }

  const lname = rawName.trim().toLowerCase();
  const cmd = (rawCmd || '').trim();
  const isShell = mergeGuard.SHELL_TOOLS.has(lname);
  if (isShell && !cmd) return 'Shell tool call with empty or unextractable command (failing closed).';

  // Row 2 - Shell vs Non-Shell
  let classified;
  if (!isShell) {
    try {
      classified = mergeGuard.classifyTool(rawName.trim(), args);
    } catch {
      return 'Malformed or unrecognized tool payload (failing closed).';
    }
    if (!classified) return 'Malformed or unrecognized tool payload (failing closed).';
  }

  // Row 3 - Zero-Fork Fast Allow
  if (!isShell && !cmd && !mergeGuard.NATIVE_MUTATION.has(lname) && !classified.guard) {
    if (classified.readok || inHookExtraAllowed(lname, process.env.HOOK_EXTRA_ALLOWED_TOOLS)) {
      return null;
    }
  }

  // Row 4 - Read-Only Roles & atdd_green Gate
  const deadlineMs = Date.now() + TOTAL_BUDGET_MS;
  const budgetTimeout = (capMs) => Math.min(capMs, deadlineMs - Date.now());
  const role = normalizeRole(deps?.role);
  if (!isMutatingRoleName(role)) return readOnlyRoleHook(payload, role, deps?.sidecarPort, undefined, budgetTimeout(READONLY_HOOK_TIMEOUT_MS));
  const workStyle = normalizeRole(deps?.workStyle);
  if (role === 'developer' && workStyle === 'atdd_green') {
    const hookBudget = budgetTimeout(READONLY_HOOK_TIMEOUT_MS);
    if (hookBudget <= 0) return 'Hook time budget exhausted before the call could be validated: failing closed';
    const tamperDenial = await readOnlyRoleHook(payload, role, deps?.sidecarPort, workStyle, hookBudget);
    if (tamperDenial) return tamperDenial;
  }

  // Row 5 - Mutating Role Shell & Approval Gate
  let result;
  if (isShell) {
    const classifyBudget = budgetTimeout(CLASSIFY_TIMEOUT_MS);
    if (classifyBudget <= 0) return 'Hook time budget exhausted before the call could be validated: failing closed';
    try {
      result = await classifyInChild(payload, classifyBudget);
    } catch (err) {
      return `Hook OS/process failure (${err.code || err.message}) — failing closed`;
    }
    if (!result) return 'Malformed or unrecognized tool payload (failing closed).';
    if (!result.cmd) return 'Shell tool call with empty or unextractable command (failing closed).';
  } else {
    result = { 
      guard: classified.guard, 
      guardCategory: classified.guardCategory ?? (classified.guard ? 'git_merge' : null), 
      isShell: false, 
      cmd 
    };
  }

  if (!result.guard) return null;
  if (result.guardCategory === 'operational' && role !== 'sysadmin') {
    return `Operational mutation REFUSED: Role '${role}' is not authorized for operational mutations; sysadmin required.`;
  }

  const appBudget = budgetTimeout(APPROVAL_TIMEOUT_MS);
  if (appBudget <= 0) return 'Hook time budget exhausted before approval could be verified: failing closed';
  let approval = null;
  try { approval = typeof deps?.fetchApproval === 'function' ? await withTimeout(deps.fetchApproval(), appBudget) : null; } catch { approval = null; }
  if (deadlineMs - Date.now() <= 0) {
    return 'Hook time budget exhausted before approval could be verified: failing closed';
  }
  
  let sha = null;
  if (result.guardCategory !== 'operational') {
    const gitBudget = budgetTimeout(GIT_TIMEOUT_MS);
    if (gitBudget <= 0) return 'Hook time budget exhausted before HEAD SHA could be verified: failing closed';
    try {
      sha = await gitHead(payload.cwd, gitBudget);
    } catch (err) {
      return `Hook OS/process failure (${err.code || err.message}) — failing closed`;
    }
  }
  
  const verdict = mergeGuard.approvalVerdict(approval, sha, result.guardCategory || 'git_merge');
  return verdict.allow ? null : verdict.reason;
}

module.exports = { claudeMergeGuard };
