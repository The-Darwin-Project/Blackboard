// gemini-sidecar/state.js
// @ai-rules:
// 1. [Pattern]: All shared mutable state accessed via getters/setters — NEVER import or mutate internal vars directly.
// 2. [Constraint]: Single source of truth for _callbackResult, currentTask, _pendingHuddleReply, _inboundMessages, _teammateMessages, _blackboard*.
// 3. [Gotcha]: pendingHuddleReply holds the HTTP response object — keeps /callback request open until huddle_reply arrives or 10min timeout.
// 4. [Gotcha]: currentTask shape includes { eventId, child?, ws?, taskId?, cwd?, mode?, model?, effort?, role? }; set by ws-client or ws-server before executeCLIStreaming.
// 5. [Pattern]: Two separate message queues — _inboundMessages (Manager proactive, drained by own GET /messages)
//    and _teammateMessages (peer forwards, drained by own GET via hook and team_read_teammate_notes). Never cross-drain.
// 6. [Pattern]: _lastTaskContext preserves sessionId/eventId/cwd after task completion for wake-on-message resume.
// 7. [Pattern]: Blackboard cache fed by WebSocket blackboard_update from Brain. Shared hookHighwater between MCP + PostToolUse hook prevents duplicate injection.
// 8. [Pattern]: peek* methods are non-destructive reads (for Stop hook). drain* methods consume and clear (for PostToolUse hook).
// 9. [Pattern]: resolveRole() is the single source of truth for "task role, else AGENT_ROLE, else default" --
//    all call sites (http-handler.js) MUST use it instead of inlining `task?.role || AGENT_ROLE || x`.
//    Uses `??` for the task.role hop so an explicitly-set-but-falsy role (e.g. '') is preserved rather
//    than papered over by AGENT_ROLE; AGENT_ROLE itself still uses `||` since '' genuinely means "unset".

// 15. [Pattern]: Per-task taskTokens (Map<taskId, token>) and _reconnectToken live here (never in process.env);
//     cleared on task completion and on 4001/4003 eviction.

const { AGENT_ROLE } = require('./config');
const { redactDiagnosticText } = require('./crash-diagnostics');

let _callbackResult = null;
let currentTask = null;
let _pendingHuddleReply = null; // { res, timeout } -- held HTTP response for huddle_message
let _inboundMessages = [];      // Manager proactive messages (own inbox, drained by GET /messages)
let _teammateMessages = [];     // Teammate-forwarded messages (drained by own GET /teammate-notes)
let _lastTaskContext = null;    // { sessionId, eventId, cwd } -- saved before clearCurrentTask for wake-on-message
let _blackboardTurns = [];      // Turns pushed by Brain via WebSocket blackboard_update
let _blackboardStatus = 'unknown';
let _blackboardTotal = 0;
let _hookHighwater = 0;         // Shared between PostToolUse hook and bb_catch_up MCP to prevent duplicate injection
let _poisoned = false;
let _poisonReason = '';
let _reconnectToken = null;
const _taskTokens = new Map();
const MAX_QUEUE_SIZE = 100;

function sanitizePoisonReason(raw) {
  return redactDiagnosticText(String(raw || 'poisoned').replace(/[\r\n\t]+/g, ' '), 200).trim() || 'poisoned';
}

module.exports = {
  getCallbackResult: () => _callbackResult,
  setCallbackResult: (v) => { _callbackResult = v; },
  resetCallbackResult: () => { _callbackResult = null; },
  getCurrentTask: () => currentTask,
  setCurrentTask: (t) => { currentTask = t; },
  clearCurrentTask: () => { currentTask = null; },
  setTaskToken: (taskId, token) => {
    if (!taskId) return;
    if (token) _taskTokens.set(taskId, token);
    else _taskTokens.delete(taskId);
  },
  getTaskToken: (taskId) => (taskId ? (_taskTokens.get(taskId) || null) : null),
  clearTaskToken: (taskId) => { if (taskId) _taskTokens.delete(taskId); },
  clearAllTaskTokens: () => { _taskTokens.clear(); },
  setReconnectToken: (token) => { _reconnectToken = token || null; },
  getReconnectToken: () => _reconnectToken,
  clearReconnectToken: () => { _reconnectToken = null; },
  resolveRole: (defaultValue = '', task = currentTask) => task?.role ?? (AGENT_ROLE || defaultValue),
  resolveWorkStyle: (task = currentTask) => task?.workStyle ?? (process.env.DARWIN_WORK_STYLE || 'autonomous'),
  getPendingHuddleReply: () => _pendingHuddleReply,
  setPendingHuddleReply: (v) => { _pendingHuddleReply = v; },
  clearPendingHuddleReply: () => { _pendingHuddleReply = null; },
  pushInboundMessage: (msg) => { if (_inboundMessages.length < MAX_QUEUE_SIZE) _inboundMessages.push({ ...msg, timestamp: new Date().toISOString() }); },
  drainInboundMessages: () => { const msgs = _inboundMessages; _inboundMessages = []; return msgs; },
  peekInboundMessages: () => [..._inboundMessages],
  pushTeammateMessage: (msg) => { if (_teammateMessages.length < MAX_QUEUE_SIZE) _teammateMessages.push({ ...msg, timestamp: new Date().toISOString() }); },
  drainTeammateMessages: () => { const msgs = _teammateMessages; _teammateMessages = []; return msgs; },
  peekTeammateMessages: () => [..._teammateMessages],
  saveLastTaskContext: (ctx) => { _lastTaskContext = ctx; },
  getLastTaskContext: () => _lastTaskContext,
  clearLastTaskContext: () => { _lastTaskContext = null; },
  pushBlackboardTurn: (turn, status, total) => {
    if (_blackboardTurns.length < MAX_QUEUE_SIZE) _blackboardTurns.push(turn);
    if (status) _blackboardStatus = status;
    if (total) _blackboardTotal = total;
  },
  getBlackboardTurnsSince: (n) => _blackboardTurns.filter(t => (t.turn || 0) > n),
  getBlackboardStatus: () => ({ status: _blackboardStatus, total: _blackboardTotal, highwater: _hookHighwater }),
  getHookHighwater: () => _hookHighwater,
  setHookHighwater: (n) => { _hookHighwater = n; },
  clearBlackboardCache: () => { _blackboardTurns = []; _blackboardStatus = 'unknown'; _blackboardTotal = 0; _hookHighwater = 0; },
  isPoisoned: () => _poisoned,
  getPoisonReason: () => _poisonReason,
  markPoisoned: (reason) => {
    const first = !_poisoned;
    _poisoned = true;
    if (!_poisonReason) _poisonReason = sanitizePoisonReason(reason);
    if (first) console.error(`[${new Date().toISOString()}] [POISON] Sidecar marked poisoned: ${_poisonReason}`);
  },
  resetForTests: () => {
    _poisoned = false; _poisonReason = '';
    _reconnectToken = null; _taskTokens.clear();
    _callbackResult = null; currentTask = null; _pendingHuddleReply = null;
    _inboundMessages = []; _teammateMessages = []; _lastTaskContext = null;
    _blackboardTurns = []; _blackboardStatus = 'unknown'; _blackboardTotal = 0; _hookHighwater = 0;
  }
};
