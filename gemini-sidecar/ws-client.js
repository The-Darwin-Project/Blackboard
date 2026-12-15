// gemini-sidecar/ws-client.js
// @ai-rules:
// 1. [Pattern]: Sidecar connects TO Brain as WS client. Persistent connection with reconnect backoff.
// 2. [Pattern]: All outgoing messages include task_id for Queue correlation on Brain side.
// 3. [Pattern]: Per-task timer is an OUTER SAFETY BACKSTOP, not the primary timeout. cli-executor.js's watchdog (sliding inactivity window
//    from config.resolveTimeoutMs -- consumed by BOTH cli-executor.js and this file -- bounded by the hard MAX_TASK_WALL_MS ceiling) fires first
//    and resolves result.timedOut. This timer resets on activity (bound to its own taskId) and expires at computeBackstopMs(timeoutSec) =
//    window + BACKSTOP_GRACE_MS (capped at MAX_TASK_WALL_MS + grace), so it never races the watchdog or clears currentTask before it returns.
// 4. [Pattern]: Reconnect backoff: 1s, 2s, 4s, 8s, max 30s. Re-register after reconnect.
// 5. [Constraint]: state.setCurrentTask includes ws + taskId + mode (fixes pre-existing bug from legacy mode).
//    Also includes model/effort/role (per-task overrides) -- read from the WS task msg, default '' / AGENT_ROLE.
// 6. [Pattern]: proactive_message from Brain -> pushInboundMessage. Messages during WS disconnect are lost.
// 7. [Pattern]: 429 retry loop wraps executeCLIStreaming. Conditions: failed + is429Error + no callback result. resetTimer before/after backoff wait.
// 8. [Pattern]: _activeWs tracks live WS connection. tryWake() validates event_id against EVENT_ID and lastTaskContext, sends wake_register (unique wake-<ts>-<uuid8> task_id, same mode as synthetic task), awaits waitForWakeAck(ws, taskId) (5s timeout fails closed when reconnect_token/DARWIN_REG_NONCE is set, else timeout_compat; settled by wake_ack/wake_rejected/WS teardown), stores ack.taskToken, checks preemption before handleTask(ws, syntheticMsg), and cleans up token/idle timer in finally.
// 9. [Pattern]: Mode-based skill filtering: restoreAllSkills() (defensive) + filterSkillsByMode(mode) before CLI spawn; restoreAllSkills() in finally block.
// 10. [Pattern]: Role-gated pre-warm: security_analyst downloads vuln DBs (trivy, grype) before CLI spawn. MUST use async exec (not execSync). Non-blocking on failure.
// 11. [Gotcha]: Pong handler MUST fire before `await handleTask` -- ws library delivers messages sequentially. If pong is after the await, it's gated behind handleTask completion (pre-warm ~77s), causing Brain heartbeat timeout disconnect.
// 12. [Pattern]: Squad idle/terminate sentinels: idle -> per-role /data/workspace/.idle-<role>; Brain `terminate` -> /data/workspace/.terminate (whole squad pod). squad-keeper (tekton-eventlistener.yaml) exits on .terminate or when all roles are idle.
// 13. [Constraint]: The ephemeral idle timer (IDLE_TIMEOUT_MS) is PAUSED while any task is in flight: handleTask clears it on entry and re-arms it
//    in finally (ref-counted via _activeTasks); the timer callback also refuses to exit while a task is active. Never process.exit from it mid-task.

const WebSocket = require('ws');
const crypto = require('crypto');
const os = require('os');
const fs = require('fs');
const { executeCLIStreaming, prepareResultsDir, is429Error } = require('./cli-executor');
const {
  hasGitHubCredentials, discoverAndGenerateTokens, setupGitCredentials, setupGitHubTooling,
  hasGitLabCredentials, readGitLabToken, setupGitLabCredentials, setupGitLabTooling,
  setupArgoCDMCP, setupCLILogins, setupRemoteK8sMCPs, setupRegistryCredentials, GITLAB_HOST,
  hasJenkinsCredentials, setupJenkinsMCP, hasGoogleServiceAccount, setupGoogleAuthForAgy,
} = require('./credentials');
const state = require('./state');
const {
  DEFAULT_WORK_DIR, AGENT_CLI, AGENT_MODEL, AGENT_ROLE,
  EVENT_ID, EPHEMERAL, IDLE_TIMEOUT_MS,
  CLI_429_MAX_RETRIES, CLI_429_INITIAL_DELAY_MS, CLI_429_BACKOFF_MULTIPLIER,
  resolveTimeoutMs, parsePositiveInt, MAX_TASK_WALL_MS, MAX_TIMER_MS,
} = require('./config');
const { wsSend } = require('./ws-utils');
const { inferProvider } = require('./usage-tracker');
const { filterSkillsByRole, filterSkillsByMode, swapActiveRules, restoreAllSkills } = require('./cli-setup');
const { ensureEventDocument } = require('./event-transport');
const { hasValidPgid, signalChildTree } = require('./process-group');

const { startCatalogSync } = require('./catalog-skills');
const { isPoisonedProcessFailure } = require('./crash-diagnostics');
const { stripTaskTokens } = require('./spawn-env');

const BACKOFF_MIN = 1000;
const BACKOFF_MAX = 30000;
const WAKE_ACK_TIMEOUT_MS = 5000;
let _activeWs = null;
let _isWaking = false;
let _pendingWake = null; // { taskId, ws, resolve, timer }
let _catalogSynced = false;
let _idleTimer = null;
let _activeTasks = 0; // handleTask invocations in flight (covers setup before state.currentTask is set)
let _startingTask = null; // { taskId, eventId, ws, aborted, releaseSlot } during pre-CLI async setup before state.setCurrentTask

function settlePendingWake(taskId, allowed, reason = '', taskToken = null) {
  if (!_pendingWake) return false;
  if (taskId && _pendingWake.taskId !== taskId) return false;
  const pending = _pendingWake;
  _pendingWake = null;
  if (pending.timer) clearTimeout(pending.timer);
  pending.resolve({ allowed, reason, taskToken });
  return true;
}

function abortPendingWake(reason = 'ws_closed', ws = null) {
  if (!_pendingWake) return;
  if (ws && _pendingWake.ws !== ws) return;
  settlePendingWake(null, false, reason);
}

function waitForWakeAck(ws, taskId) {
  return new Promise((resolve) => {
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      resolve({ allowed: false, reason: 'ws_not_open' });
      return;
    }
    const timer = setTimeout(() => {
      if (!_pendingWake || _pendingWake.taskId !== taskId) return;
      _pendingWake = null;
      const isModernBrain = Boolean(state.getReconnectToken()) || Boolean(process.env.DARWIN_REG_NONCE);
      if (isModernBrain) {
        console.warn(`[${new Date().toISOString()}] Wake ack timeout (${WAKE_ACK_TIMEOUT_MS}ms) for ${taskId} -- failing closed (modern Brain)`);
        resolve({ allowed: false, reason: 'wake_ack_timeout' });
        return;
      }
      console.warn(`[${new Date().toISOString()}] Wake ack timeout (${WAKE_ACK_TIMEOUT_MS}ms) for ${taskId} -- proceeding (old-Brain compat)`);
      resolve({ allowed: true, reason: 'timeout_compat' });
    }, WAKE_ACK_TIMEOUT_MS);
    if (timer.unref) timer.unref();
    _pendingWake = { taskId, ws, resolve, timer };
  });
}

// Outer backstop grace: must exceed cli-executor's watchdog SIGTERM->SIGKILL escalation (10s) so the watchdog's
// result.timedOut path always resolves first and this timer only fires if the executor itself is wedged.
const BACKSTOP_GRACE_MS = 15000;

/** Backstop delay (ms) for a per-task inactivity window of `timeoutSec`: window + grace, capped at MAX_TASK_WALL_MS + grace. */
function computeBackstopMs(timeoutSec) {
  const windowMs = Math.max(1, Number(timeoutSec) || 0) * 1000;
  return Math.min(windowMs + BACKSTOP_GRACE_MS, MAX_TASK_WALL_MS + BACKSTOP_GRACE_MS, MAX_TIMER_MS);
}

function clearIdleTimer() {
  if (_idleTimer) { clearTimeout(_idleTimer); _idleTimer = null; }
}

// Arms the ephemeral idle-exit timer. Never exits while a task is active: the callback re-arms instead.
function resetIdleTimer() {
  if (!EPHEMERAL) return;
  clearIdleTimer();
  _idleTimer = setTimeout(() => {
    _idleTimer = null;
    if (_activeTasks > 0 || state.getCurrentTask()) {
      resetIdleTimer();
      return;
    }
    console.log(`[${new Date().toISOString()}] Idle timeout (${IDLE_TIMEOUT_MS}ms) -- ephemeral agent exiting`);
    signalIdleExit();
    if (_activeWs) try { _activeWs.close(); } catch {}
    process.exit(0);
  }, IDLE_TIMEOUT_MS);
  // The WS client / HTTP server keep the loop alive in production; this timer must not pin a bare process (e.g. a unit-test runner).
  if (_idleTimer.unref) _idleTimer.unref();
}

function killChild(child) {
  if (!child) return;
  if (hasValidPgid(child)) {
    signalChildTree(child, 'SIGTERM');
    const t = setTimeout(() => {
      if (child.exitCode === null && child.signalCode === null) {
        signalChildTree(child, 'SIGKILL');
      }
    }, 5000);
    if (t.unref) t.unref();
    child.once('exit', () => clearTimeout(t));
  } else {
    if (child.exitCode !== null || child.signalCode !== null) return;
    try { child.kill('SIGTERM'); } catch (_) {}
    const t = setTimeout(() => {
      if (child.exitCode === null && child.signalCode === null) {
        try { child.kill('SIGKILL'); } catch (_) {}
      }
    }, 5000);
    if (t.unref) t.unref();
    child.once('exit', () => clearTimeout(t));
  }
}

function sendMsg(ws, taskId, data) {
  wsSend(ws, { ...data, task_id: taskId });
}

// Squad pods run one sidecar per role next to a squad-keeper step that holds the TaskRun open.
// An idle role drops only its own `.idle-<role>` marker (the keeper exits once every role is
// idle); `.terminate` (event closed) tears the whole pod down. Single-agent pods
// (AGENT_ROLE="") ARE the step, so exiting is enough and the marker is harmless.
const SENTINEL_DIR = '/data/workspace';
function signalIdleExit({ isEviction = false } = {}) {
  if (isEviction && !AGENT_ROLE) return;
  const name = AGENT_ROLE ? `.idle-${AGENT_ROLE}` : '.terminate';
  try { fs.writeFileSync(`${SENTINEL_DIR}/${name}`, ''); } catch {}
}

function buildRegisterPayload(agentId = null) {
  const id = agentId || (EPHEMERAL
    ? (AGENT_ROLE ? `${AGENT_ROLE}-${os.hostname()}` : `oncall-${os.hostname()}`)
    : `${AGENT_ROLE}-${os.hostname()}`);
  const reconnectToken = state.getReconnectToken();
  const regNonce = !reconnectToken ? (process.env.DARWIN_REG_NONCE || '') : '';
  const payload = {
    type: 'register', agent_id: id, role: AGENT_ROLE,
    event_id: EVENT_ID || null, ephemeral: EPHEMERAL,
    capabilities: [], cli: AGENT_CLI, model: AGENT_MODEL,
    provider: inferProvider(AGENT_CLI, process.env),
    pod_name: os.hostname(), poisoned: state.isPoisoned(),
  };
  if (reconnectToken) payload.reconnect_token = reconnectToken;
  else if (regNonce) payload.reg_nonce = regNonce;
  return payload;
}

async function handleServerMessage(ws, msg, cleanupActiveTask = null) {
  // Pong must fire immediately -- never gated behind awaited handlers
  if (msg.type === 'ping') { wsSend(ws, { type: 'pong' }); return; }
  if (msg.type === 'register_ack') {
    if (msg.reconnect_token) state.setReconnectToken(msg.reconnect_token);
    console.log(`[${new Date().toISOString()}] Registered with Brain (${msg.agent_id || 'unknown'})`);
    return;
  }
  if (msg.type === 'task') await handleTask(ws, msg); // handleTask pauses/re-arms the idle timer itself
  else if (msg.type === 'cancel') handleCancel(msg);
  else if (msg.type === 'terminate') {
    console.log(`[${new Date().toISOString()}] Terminate received for ${msg.event_id || 'unknown'}`);
    abortPendingWake('terminated', ws);
    if (cleanupActiveTask) cleanupActiveTask();
    try { fs.writeFileSync('/data/workspace/.terminate', ''); } catch {}
    if (_activeWs) try { _activeWs.close(); } catch {}
    process.exit(0);
  }
  else if (msg.type === 'wake_ack') {
    if (msg.task_id) {
      const settled = settlePendingWake(msg.task_id, true, 'wake_ack', msg.task_token || null);
      if (settled && msg.task_token) {
        state.setTaskToken(msg.task_id, msg.task_token);
      } else if (!settled && state.getCurrentTask()?.taskId !== msg.task_id && _startingTask?.taskId !== msg.task_id) {
        sendMsg(ws, msg.task_id, {
          type: 'busy',
          event_id: msg.event_id || EVENT_ID || '',
          message: 'Wake ack arrived after timeout',
        });
      }
    }
  }
  else if (msg.type === 'wake_rejected') {
    console.warn(`[${new Date().toISOString()}] Wake rejected for ${msg.task_id || 'unknown'}: ${msg.reason || 'unknown'}`);
    if (msg.task_id) settlePendingWake(msg.task_id, false, msg.reason || 'wake_rejected');
  }
  else if (msg.type === 'huddle_reply') {
    // Brain replied to a HuddleSendMessage -- resolve the held HTTP response
    const pending = state.getPendingHuddleReply();
    if (pending) {
      clearTimeout(pending.timeout);
      pending.res.writeHead(200, { 'Content-Type': 'application/json' });
      pending.res.end(JSON.stringify({ reply: msg.content || '' }));
      state.clearPendingHuddleReply();
      console.log(`[${new Date().toISOString()}] Huddle reply delivered (${(msg.content || '').length} chars)`);
    }
  } else if (msg.type === 'blackboard_update') {
    state.pushBlackboardTurn(msg.turn, msg.event_status, msg.total_turns);
    console.log(`[${new Date().toISOString()}] Blackboard update: turn ${msg.turn?.turn || '?'} (${msg.turn?.actor || '?'}.${msg.turn?.action || '?'}), total=${msg.total_turns || '?'}`);
  } else if (msg.type === 'proactive_message') {
    const boundEnvEventId = process.env.EVENT_ID || EVENT_ID;
    const activeEventId = boundEnvEventId || state.getCurrentTask()?.eventId || _startingTask?.eventId || '';
    if (activeEventId && msg.event_id && msg.event_id !== activeEventId) {
      console.warn(`[${new Date().toISOString()}] Ignoring proactive_message for mismatched event ${msg.event_id || 'none'} (bound=${activeEventId})`);
      return;
    }
    const stampedEventId = msg.event_id || activeEventId || state.getLastTaskContext()?.eventId || '';
    state.pushInboundMessage({
      from: msg.from || 'FRIDAY',
      content: msg.content || '',
      event_id: stampedEventId,
    });
    console.log(`[${new Date().toISOString()}] Proactive message received (${(msg.content || '').length} chars, event=${stampedEventId || 'current'})`);
    tryWake(msg.from || 'FRIDAY', msg.content || '', msg.event_id || '').catch((err) => {
      console.error(`[${new Date().toISOString()}] Wake failed:`, err?.message || err);
    });
  }
}

function startWSClient(brainUrl) {
  const agentId = EPHEMERAL
    ? (AGENT_ROLE ? `${AGENT_ROLE}-${os.hostname()}` : `oncall-${os.hostname()}`)
    : `${AGENT_ROLE}-${os.hostname()}`;
  let backoff = BACKOFF_MIN;
  let reconnectTimer = null;
  let currentSocket = null;

  function connect() {
    const ws = new WebSocket(brainUrl);
    currentSocket = ws;

    ws.on('open', () => {
      _activeWs = ws;
      console.log(`[${new Date().toISOString()}] Connected to Brain: ${brainUrl}`);
      wsSend(ws, buildRegisterPayload(agentId));
      if (!_catalogSynced) {
        _catalogSynced = true;
        startCatalogSync(process.env.SKILLS_CATALOG_URL || '', EPHEMERAL);
      }
      resetIdleTimer();
    });

    ws.on('message', async (raw) => {
      let msg;
      try { msg = JSON.parse(raw.toString()); } catch (e) { return; }
      if (msg.type === 'register_ack' || msg.type === 'task') {
        if (backoff > BACKOFF_MIN) {
          console.warn(`[${new Date().toISOString()}] WS reconnected -- inbound messages during disconnect were lost`);
        }
        backoff = BACKOFF_MIN;
      }
      try {
        await handleServerMessage(ws, msg, cleanupActiveTask);
      } catch (err) {
        console.error(`[${new Date().toISOString()}] Unhandled WS message error (${msg?.type || 'unknown'}):`, err?.message || err);
      }
    });

    ws.on('close', (code) => {
      const isCurrent = _activeWs === ws || (currentSocket === ws && _activeWs === null);
      console.log(`[${new Date().toISOString()}] Disconnected from Brain (code=${code}${isCurrent ? '' : ', stale'})`);
      abortPendingWake(`ws_closed_${code}`, ws);
      if (!isCurrent) return;
      _activeWs = null;
      cleanupActiveTask(ws);
      if (code === 4001 || code === 4003) {
        state.clearReconnectToken();
        state.clearAllTaskTokens();
        if (reconnectTimer) {
          clearTimeout(reconnectTimer);
          reconnectTimer = null;
        }
        clearIdleTimer();
        console.log(`[${new Date().toISOString()}] Closed with ${code} -- exiting ${code === 4003 ? 'with code 1' : 'cleanly'} without reconnect`);
        signalIdleExit({ isEviction: true });
        process.exit(code === 4003 ? 1 : 0);
        return;
      }
      scheduleReconnect();
    });

    ws.on('error', (err) => {
      const isCurrent = _activeWs === ws || (currentSocket === ws && _activeWs === null);
      console.error(`[${new Date().toISOString()}] WS error${isCurrent ? '' : ' (stale)'}: ${err.message}`);
      abortPendingWake('ws_error', ws);
      if (!isCurrent) return;
      _activeWs = null;
      cleanupActiveTask(ws);
      scheduleReconnect();
    });
  }

  function scheduleReconnect() {
    if (reconnectTimer) return;
    console.log(`[${new Date().toISOString()}] Reconnecting in ${backoff}ms`);
    reconnectTimer = setTimeout(() => {
      reconnectTimer = null;
      backoff = Math.min(backoff * 2, BACKOFF_MAX);
      connect();
    }, backoff);
  }

  function cleanupActiveTask(closedWs = null) {
    const task = state.getCurrentTask();
    if (task && (!closedWs || task.ws === closedWs)) {
      console.log(`[${new Date().toISOString()}] Killing orphan for ${task.eventId} (disconnect)`);
      if (task.timer) clearTimeout(task.timer);
      if (task.child) {
        task.abort?.();
        killChild(task.child);
      } else {
        task.abort?.();
        task.releaseSlot?.();
      }
      if (task.taskId) state.clearTaskToken(task.taskId);
      state.clearCurrentTask();
    }
    if (_startingTask && (!closedWs || _startingTask.ws === closedWs)) {
      const starting = _startingTask;
      _startingTask = null;
      starting.aborted = true;
      starting.abortController?.abort();
      console.log(`[${new Date().toISOString()}] Aborting pre-CLI setup for ${starting.eventId || 'unknown'} (disconnect)`);
      if (starting.taskId) state.clearTaskToken(starting.taskId);
      starting.releaseSlot();
    }
  }

  connect();
}

function pruneInboundMessages(targetEventId) {
  const kept = state.drainInboundMessages().filter(
    (entry) => Boolean(entry.event_id) && entry.event_id === targetEventId
  );
  for (const entry of kept) state.pushInboundMessage(entry);
}

// Pauses the ephemeral idle-exit timer for the whole handling window (setup + CLI run) and re-arms it afterwards.
async function handleTask(ws, msg) {
  if (state.isPoisoned()) {
    wsSend(ws, { type: 'result', task_id: msg.task_id || '', event_id: msg.event_id || 'unknown', status: 'failed', poisoned: true, output: state.getPoisonReason() || 'Sidecar poisoned', source: 'poisoned' });
    return;
  }
  _activeTasks++;
  clearIdleTimer();
  let slotReleased = false;
  const releaseSlot = () => {
    if (slotReleased) return;
    slotReleased = true;
    _activeTasks = Math.max(0, _activeTasks - 1);
    if (_activeTasks === 0) resetIdleTimer();
  };
  try {
    await runTask(ws, msg, releaseSlot);
  } finally {
    releaseSlot();
  }
}

async function runTask(ws, msg, releaseSlot = () => {}) {
  const taskId = msg.task_id;
  const eventId = msg.event_id || 'unknown';
  const prompt = msg.prompt;
  const workDir = msg.cwd || DEFAULT_WORK_DIR;
  const autoApprove = msg.autoApprove || false;
  const sessionId = msg.session_id || null;
  const role = msg.role || AGENT_ROLE;
  const model = msg.model || '';
  const effort = msg.effort || '';
  // Task-scoped only: NEVER write this to process.env (a busy-rejected task would clobber the running task's lock).
  const workStyle = msg.work_style || 'autonomous';

  const boundEventId = process.env.EVENT_ID || EVENT_ID;
  const isEph = Boolean(EPHEMERAL || process.env.EPHEMERAL === 'true' || boundEventId);
  if (isEph && boundEventId && (!msg.event_id || msg.event_id !== boundEventId)) {
    console.warn(`[${new Date().toISOString()}] Rejecting task ${taskId}: event_id ${msg.event_id || 'missing'} differs from bound EVENT_ID ${boundEventId}`);
    sendMsg(_activeWs || ws, taskId, {
      type: 'error',
      event_id: msg.event_id || boundEventId,
      message: `Event mismatch: ephemeral sidecar bound to ${boundEventId}, got ${msg.event_id || 'missing'}`,
    });
    return;
  }

  if (!role) {
    sendMsg(ws, taskId, { type: 'error', event_id: eventId, message: 'No role specified' });
    return;
  }
  if (_activeTasks > 1 || state.getCurrentTask()) {
    sendMsg(ws, taskId, { type: 'busy', event_id: eventId, message: 'Agent busy, task rejected.' });
    return;
  }
  if (!prompt) {
    sendMsg(ws, taskId, { type: 'error', event_id: eventId, message: 'Missing prompt' });
    return;
  }

  const startedWithActiveWs = _activeWs === ws;
  const setupAbort = new AbortController();
  const startingRef = {
    taskId,
    eventId: msg.event_id || '',
    ws,
    aborted: false,
    abortController: setupAbort,
    releaseSlot,
  };
  const isStartingAborted = () => (
    startingRef.aborted
    || setupAbort.signal.aborted
    || (startedWithActiveWs && _activeWs !== ws)
    || (ws.readyState !== undefined && ws.readyState !== WebSocket.OPEN)
  );
  _startingTask = startingRef;
  state.resetCallbackResult();
  state.clearBlackboardCache();
  pruneInboundMessages(msg.event_id);
  if (msg.task_token) state.setTaskToken(taskId, msg.task_token);
  console.log(`[${new Date().toISOString()}] Task ${taskId}: ${eventId} (${prompt.length} chars, session: ${sessionId})`);
  try {
    if (hasGitHubCredentials()) {
      try {
        const tokenMap = await discoverAndGenerateTokens();
        if (isStartingAborted()) return;
        setupGitCredentials(tokenMap, workDir);
        setupGitHubTooling(tokenMap);
        sendMsg(ws, taskId, { type: 'progress', event_id: eventId, message: 'GitHub credentials configured' });
      } catch (err) {
        if (isStartingAborted()) return;
        sendMsg(ws, taskId, { type: 'progress', event_id: eventId, message: `GitHub creds failed: ${err.message}, continuing...` });
      }
    }
    if (isStartingAborted()) return;
    if (hasGitLabCredentials()) {
      try {
        const glToken = readGitLabToken();
        setupGitLabCredentials(glToken, workDir);
        setupGitLabTooling(glToken);
        sendMsg(ws, taskId, { type: 'progress', event_id: eventId, message: `GitLab credentials configured (${GITLAB_HOST})` });
      } catch (err) {
        if (isStartingAborted()) return;
        sendMsg(ws, taskId, { type: 'progress', event_id: eventId, message: `GitLab creds failed: ${err.message}, continuing...` });
      }
    }
    await setupArgoCDMCP(role, { signal: setupAbort.signal, isAborted: isStartingAborted });
    if (isStartingAborted()) return;
    sendMsg(ws, taskId, { type: 'progress', event_id: eventId, message: 'ArgoCD MCP configured' });
    if (hasJenkinsCredentials() && ['sysadmin', 'developer'].includes(role)) {
      await setupJenkinsMCP();
      if (isStartingAborted()) return;
    }
    await setupCLILogins({ signal: setupAbort.signal, isAborted: isStartingAborted });
    if (isStartingAborted()) return;
    setupRemoteK8sMCPs();
    setupRegistryCredentials();
    await ensureEventDocument(workDir, eventId, msg.task_token || state.getTaskToken(taskId), {
      signal: setupAbort.signal,
      isAborted: isStartingAborted,
    });
    if (isStartingAborted()) return;
    if (hasGoogleServiceAccount()) {
      try {
        await setupGoogleAuthForAgy({ signal: setupAbort.signal, isAborted: isStartingAborted });
        if (isStartingAborted()) return;
        sendMsg(ws, taskId, { type: 'progress', event_id: eventId, message: 'Google agy auth configured' });
      } catch (err) {
        if (isStartingAborted()) return;
        sendMsg(ws, taskId, { type: 'progress', event_id: eventId, message: `Google agy auth failed: ${err.message}, continuing...` });
      }
    }

    const mode = msg.mode || '';
    const roleTimeoutMs = resolveTimeoutMs(role || AGENT_ROLE);
    const timeoutSec = mode.includes('implement')
      ? (parsePositiveInt(process.env.TASK_TIMEOUT_IMPLEMENT, 0) || Math.round(roleTimeoutMs / 1000))
      : (parsePositiveInt(process.env.TASK_TIMEOUT_DEFAULT, 0) || Math.round(roleTimeoutMs / 1000));
    const backstopMs = computeBackstopMs(timeoutSec);

    // Outer safety backstop (see ai-rule 3). Bound to THIS task: a stale chunk from a previous/cancelled task's
    // child must never reset or leak a timer onto whatever task is current now.
    let backstopTimer = null; // local handle: guarantees teardown in finally even if the task object was already dropped
    function resetTimer() {
      const task = state.getCurrentTask();
      if (!task || task.taskId !== taskId) return;
      if (task.timer) clearTimeout(task.timer);
      if (backstopTimer) clearTimeout(backstopTimer);
      const timer = setTimeout(() => {
        const t = state.getCurrentTask();
        if (!t || t.taskId !== taskId) return;
        console.log(`[${new Date().toISOString()}] Task ${taskId} backstop timer fired (${backstopMs}ms) -- executor watchdog did not resolve`);
        t.abort?.();
        if (t.child) killChild(t.child);
        sendMsg(ws, taskId, {
          type: 'error', event_id: eventId, retryable: true,
          error: `Task timed out after ${timeoutSec}s`,
        });
        state.clearTaskToken(taskId);
        state.clearCurrentTask();
      }, backstopMs);
      backstopTimer = timer;
      task.timer = timer;
    }

    const wsProxy = {
      get readyState() { return ws ? ws.readyState : 3; },
      send(raw) {
        if (!ws) return;
        try {
          const obj = JSON.parse(raw);
          obj.task_id = taskId;
          ws.send(JSON.stringify(obj));
          if (obj.type === 'progress') resetTimer();
        } catch (e) { try { ws.send(raw); } catch {} }
      },
      onActivity() {
        resetTimer();
      },
    };

    const aggUsage = { used_model: null, provider: inferProvider(AGENT_CLI, process.env), usage: null, usage_by_provider: {} };
    let skillsFiltered = false;
    const restoreSkillsOnce = () => {
      if (!skillsFiltered) return;
      skillsFiltered = false;
      restoreAllSkills();
    };
    const taskAbortCtrl = new AbortController();

    try {
      if (isStartingAborted()) {
        console.log(`[${new Date().toISOString()}] Task ${taskId} aborted/disconnected during pre-CLI setup -- aborting`);
        return;
      }
      // Re-prune right before publishing currentTask in case a message slipped in before setup fenced it.
      pruneInboundMessages(msg.event_id);
      // Set full task state BEFORE execution so callbacks (sendResults, sendMessage)
      // can access ws + taskId immediately. executeCLIStreaming will overwrite the child field.
      state.setCurrentTask({
        eventId, ws, taskId, cwd: workDir, child: null, mode, model, effort, role, workStyle,
        abort: () => { restoreSkillsOnce(); taskAbortCtrl.abort(); },
        releaseSlot,
      });
      if (_startingTask === startingRef) _startingTask = null;
      resetTimer();

      skillsFiltered = true;
      restoreAllSkills();
      swapActiveRules(role);
      filterSkillsByRole(role);
      filterSkillsByMode(mode);

      // Role-gated pre-warm: security_analyst downloads vulnerability DBs before CLI spawn.
      // MUST use async exec -- execSync blocks the event loop, starving WS heartbeats,
      // which causes Brain to close the connection (heartbeat timeout ~30s).
      if (role === 'security_analyst') {
        const { exec } = require('child_process');
        const execPromise = (cmd) => new Promise((resolve) => {
          if (taskAbortCtrl.signal.aborted) { resolve(false); return; }
          let settled = false;
          const finish = (ok) => {
            if (settled) return;
            settled = true;
            taskAbortCtrl.signal.removeEventListener('abort', onAbort);
            resolve(ok);
          };
          const child = exec(cmd, { env: stripTaskTokens(process.env), timeout: 60000 }, (err) => finish(!err));
          const onAbort = () => {
            killChild(child);
            finish(false);
          };
          taskAbortCtrl.signal.addEventListener('abort', onAbort, { once: true });
          child.on('error', () => finish(false));
        });
        sendMsg(ws, taskId, { type: 'progress', event_id: eventId, message: 'Updating vulnerability databases...' });
        const trivyOk = await execPromise('trivy fs --download-db-only 2>/dev/null');
        if (isStartingAborted() || taskAbortCtrl.signal.aborted || state.getCurrentTask()?.taskId !== taskId) return;
        const grypeOk = await execPromise('grype db update 2>/dev/null');
        if (isStartingAborted() || taskAbortCtrl.signal.aborted || state.getCurrentTask()?.taskId !== taskId) return;
        if (trivyOk || grypeOk) {
          sendMsg(ws, taskId, { type: 'progress', event_id: eventId, message: 'Databases ready. Starting security scan.' });
        } else {
          sendMsg(ws, taskId, { type: 'progress', event_id: eventId, message: 'DB update skipped (will retry during scan). Proceeding.' });
        }
      }

      // A cancel/disconnect during the pre-warm await clears currentTask (child is still null, so nothing was killed).
      // Never spawn a CLI for a task that is no longer current -- it would run as an orphan.
      if (isStartingAborted() || taskAbortCtrl.signal.aborted || state.getCurrentTask()?.taskId !== taskId) {
        console.log(`[${new Date().toISOString()}] Task ${taskId} no longer current after pre-warm (cancelled/disconnected?) -- not spawning CLI`);
        return;
      }

      let result;
      let retryDelay = CLI_429_INITIAL_DELAY_MS;
      let retriesTaken = 0;
      const mergeUsageFrom = (res) => {
        if (!res) return;
        if (res.used_model) aggUsage.used_model = res.used_model;
        if (res.provider) aggUsage.provider = res.provider;
        if (res.usage) {
          if (!aggUsage.usage) aggUsage.usage = { ...res.usage };
          else for (const [k, v] of Object.entries(res.usage)) aggUsage.usage[k] = (aggUsage.usage[k] || 0) + (Number(v) || 0);
        }
        if (res.usage_by_provider) {
          for (const [prov, u] of Object.entries(res.usage_by_provider)) {
            if (!aggUsage.usage_by_provider[prov]) aggUsage.usage_by_provider[prov] = { ...u };
            else for (const [k, v] of Object.entries(u)) aggUsage.usage_by_provider[prov][k] = (aggUsage.usage_by_provider[prov][k] || 0) + (Number(v) || 0);
          }
        }
      };

      const isTaskAborted = () => isStartingAborted() || taskAbortCtrl.signal.aborted || state.getCurrentTask()?.taskId !== taskId;

      for (let attempt = 0; attempt <= CLI_429_MAX_RETRIES; attempt++) {
        if (attempt > 0) {
          if (isTaskAborted()) break;
          resetTimer();
          console.log(`[429-RETRY] attempt ${attempt}/${CLI_429_MAX_RETRIES}, waiting ${retryDelay / 1000}s (event: ${eventId})`);
          sendMsg(ws, taskId, {
            type: 'progress', event_id: eventId,
            message: `Rate limited (429). Retrying in ${retryDelay / 1000}s... (attempt ${attempt + 1})`,
          });
          await new Promise((resolve) => {
            if (taskAbortCtrl.signal.aborted) { resolve(); return; }
            const onAbort = () => { clearTimeout(t); resolve(); };
            const t = setTimeout(() => {
              taskAbortCtrl.signal.removeEventListener('abort', onAbort);
              resolve();
            }, retryDelay);
            taskAbortCtrl.signal.addEventListener('abort', onAbort, { once: true });
          });
          retryDelay *= CLI_429_BACKOFF_MULTIPLIER;
          if (isTaskAborted()) {
            console.log(`[${new Date().toISOString()}] Task ${taskId} no longer current after 429 backoff (cancelled?) -- not retrying`);
            return;
          }

          prepareResultsDir(workDir);
          state.resetCallbackResult();
          resetTimer();
          retriesTaken = attempt;
        }

        try {
          result = await executeCLIStreaming(wsProxy, eventId, prompt, {
            autoApprove, cwd: workDir, sessionId, model, effort, role, workStyle,
            signal: taskAbortCtrl.signal,
            isAborted: () => taskAbortCtrl.signal.aborted || isStartingAborted(),
          });
          mergeUsageFrom(result);
        } catch (spawnErr) {
          if (state.isPoisoned() || isPoisonedProcessFailure({ errorCode: spawnErr.code, errorMessage: spawnErr.message })) {
            state.markPoisoned(spawnErr.message || String(spawnErr));
            const errText = spawnErr.message || String(spawnErr);
            result = { status: 'failed', poisoned: true, stderr: errText, output: errText, stdout: '' };
            break;
          }
          if (!isTaskAborted() && attempt < CLI_429_MAX_RETRIES && is429Error(spawnErr.message)) {
            console.log(`[429-RETRY] spawn error on attempt ${attempt + 1}, will retry: ${spawnErr.message}`);
            result = { status: 'failed', stderr: spawnErr.message, stdout: '' };
            continue;
          }
          throw spawnErr;
        } finally {
          const cur = state.getCurrentTask();
          if (cur && cur.taskId === taskId) cur.child = null;
        }

        if (isTaskAborted()) break;
        if (result.status !== 'failed') break;
        if (result.timedOut) break;
        if (result.poisoned || state.isPoisoned()) break;
        if (!is429Error(result.stderr)) break;
        if (state.getCallbackResult()) {
          result = { ...result, status: 'success', output: state.getCallbackResult(), source: 'callback' };
          break;
        }
      }

      if (isTaskAborted()) return;

      if (result.status !== 'failed' && retriesTaken > 0) {
        console.log(`[429-RETRY] Recovered after ${retriesTaken} retries for ${eventId}`);
      }
      if (result.status === 'failed' && is429Error(result.stderr)) {
        console.log(`[429-RETRY] All retries exhausted for ${eventId}, returning failed result`);
      }

      const cur = state.getCurrentTask();
      if (cur?.timer) clearTimeout(cur.timer);
      if (cur?.taskId === taskId) {
        const hasByProv = Object.keys(aggUsage.usage_by_provider).length > 0;
        sendMsg(ws, taskId, {
          type: 'result', event_id: eventId, session_id: result.sessionId || null,
          status: result.status, output: result.output || result.stdout || (result.status === 'failed' ? result.stderr : '') || '',
          source: result.source || 'stdout',
          poisoned: Boolean(result.poisoned || state.isPoisoned()),
          callback_result: result.callback_result ?? state.getCallbackResult() ?? null,
          used_model: aggUsage.used_model,
          provider: aggUsage.provider,
          usage: aggUsage.usage,
          usage_by_provider: hasByProv ? aggUsage.usage_by_provider : null,
        });
        state.saveLastTaskContext({ sessionId: result.sessionId || null, eventId, cwd: workDir });
        state.clearTaskToken(taskId);
        state.clearCurrentTask();
      }
    } catch (err) {
      const cur = state.getCurrentTask();
      if (cur?.timer) clearTimeout(cur.timer);
      if (cur?.taskId === taskId) {
        sendMsg(ws, taskId, {
          type: 'error', event_id: eventId, message: err.message,
          poisoned: state.isPoisoned(),
          callback_result: state.getCallbackResult() || null,
          provider: inferProvider(AGENT_CLI, process.env),
          ...(aggUsage.usage ? { usage: aggUsage.usage, usage_by_provider: aggUsage.usage_by_provider } : {}),
        });
        state.saveLastTaskContext({ sessionId: cur?.sessionId || null, eventId, cwd: workDir });
        state.clearTaskToken(taskId);
        state.clearCurrentTask();
      }
    } finally {
      if (backstopTimer) { clearTimeout(backstopTimer); backstopTimer = null; }
      restoreSkillsOnce();
    }
  } catch (err) {
    const msgText = err?.message || String(err);
    console.error(`[${new Date().toISOString()}] Task ${taskId} setup failed:`, msgText);
    const cur = state.getCurrentTask();
    if (cur?.taskId === taskId) {
      if (cur.timer) clearTimeout(cur.timer);
      state.clearCurrentTask();
    }
    if (!isStartingAborted()) {
      sendMsg(ws, taskId, { type: 'error', event_id: eventId, message: msgText, error: msgText });
    }
    throw err;
  } finally {
    if (_startingTask === startingRef) _startingTask = null;
    if (!startingRef.aborted) state.clearTaskToken(taskId);
  }
}

function handleCancel(msg) {
  const task = state.getCurrentTask();
  if (task && task.taskId === msg.task_id) {
    console.log(`[${new Date().toISOString()}] Cancelling task ${msg.task_id}`);
    if (task.timer) clearTimeout(task.timer);
    if (task.child) {
      task.abort?.();
      killChild(task.child);
    } else {
      task.abort?.();
      task.releaseSlot?.();
    }
    sendMsg(task.ws, msg.task_id, {
      type: 'result', event_id: task.eventId,
      output: 'Cancelled by Brain', source: 'cancel',
    });
    state.clearTaskToken(msg.task_id);
    state.clearCurrentTask();
    return;
  }
  if (_startingTask && _startingTask.taskId === msg.task_id) {
    const starting = _startingTask;
    _startingTask = null;
    starting.aborted = true;
    starting.abortController?.abort();
    console.log(`[${new Date().toISOString()}] Cancelling pre-CLI task ${msg.task_id}`);
    sendMsg(starting.ws, msg.task_id, {
      type: 'result', event_id: starting.eventId || 'unknown',
      output: 'Cancelled by Brain', source: 'cancel',
    });
    state.clearTaskToken(msg.task_id);
    starting.releaseSlot();
  }
}

async function tryWake(from, content, eventId) {
  if (state.isPoisoned()) return;
  if (_activeTasks > 0 || state.getCurrentTask()) return;
  if (_isWaking) return;
  const ws = _activeWs;
  if (!ws || ws.readyState !== WebSocket.OPEN) return;

  const ctx = state.getLastTaskContext();
  const boundEnvEventId = process.env.EVENT_ID || EVENT_ID;
  if (boundEnvEventId && eventId && eventId !== boundEnvEventId) {
    console.warn(`[${new Date().toISOString()}] Wake refused: event_id ${eventId} differs from EVENT_ID ${boundEnvEventId}`);
    return;
  }
  if (ctx?.eventId && eventId && eventId !== ctx.eventId) {
    console.warn(`[${new Date().toISOString()}] Wake refused: event_id ${eventId} differs from bound session ${ctx.eventId}`);
    return;
  }
  const resolvedEventId = eventId || boundEnvEventId || (ctx && ctx.eventId) || '';
  if (!resolvedEventId) return;

  _isWaking = true;
  clearIdleTimer(); // waking = work is imminent; handleTask also pauses/re-arms
  const wakeTaskMode = 'implement';
  const wakeTaskId = `wake-${Date.now()}-${crypto.randomUUID().slice(0, 8)}`;
  const syntheticMsg = {
    type: 'task',
    task_id: wakeTaskId,
    event_id: resolvedEventId,
    session_id: ctx?.sessionId || null,
    prompt: `You have a pending message from your teammate (${from}). Read the event document at events/event-${resolvedEventId}.md for context, then check your inbox with team_read_teammate_notes and respond.`,
    cwd: ctx?.cwd || DEFAULT_WORK_DIR,
    autoApprove: true,
    mode: wakeTaskMode,
  };
  try {
    console.log(`[${new Date().toISOString()}] Wake triggered: event ${resolvedEventId} (from: ${from}, session: ${ctx?.sessionId || 'new'})`);
    const ackPromise = waitForWakeAck(ws, wakeTaskId);
    wsSend(ws, {
      type: 'wake_register',
      task_id: wakeTaskId,
      event_id: resolvedEventId,
      role: AGENT_ROLE,
      mode: wakeTaskMode,
    });
    const ack = await ackPromise;
    if (!ack.allowed) {
      console.warn(`[${new Date().toISOString()}] Wake aborted for ${wakeTaskId}: ${ack.reason || 'rejected'}`);
      return;
    }
    if (ack.taskToken) {
      syntheticMsg.task_token = ack.taskToken;
      state.setTaskToken(wakeTaskId, ack.taskToken);
    }
    if (state.isPoisoned() || _activeTasks > 0 || state.getCurrentTask() || _activeWs !== ws || ws.readyState !== WebSocket.OPEN) {
      console.warn(`[${new Date().toISOString()}] Wake ${wakeTaskId} preempted after ack -- not spawning CLI`);
      if (_activeWs === ws && _activeWs.readyState === WebSocket.OPEN) {
        wsSend(_activeWs, {
          type: 'busy',
          task_id: wakeTaskId,
          event_id: resolvedEventId,
          message: 'Wake preempted',
        });
      }
      return;
    }
    await handleTask(ws, syntheticMsg);
  } catch (err) {
    console.error(`[${new Date().toISOString()}] Wake failed:`, err.message);
  } finally {
    state.clearTaskToken(wakeTaskId);
    settlePendingWake(wakeTaskId, false, 'finally');
    _isWaking = false;
    if (_activeWs === ws && ws.readyState === WebSocket.OPEN && !state.getCurrentTask() && _activeTasks === 0) {
      resetIdleTimer();
    }
  }
}

module.exports = {
  startWSClient, tryWake, handleTask, handleServerMessage, buildRegisterPayload,
  resetIdleTimer, clearIdleTimer, computeBackstopMs, BACKSTOP_GRACE_MS,
};
