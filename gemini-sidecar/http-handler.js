// gemini-sidecar/http-handler.js
// @ai-rules:
// 1. [Pattern]: HTTP routing for /health, /messages, /teammate-notes, /callback, /execute, /current-event, /current-mode, /proxy/*. All state via state.js.
// 2. [Pattern]: /callback forwards sendResults/sendMessage/huddle_message/teammate_forward — task_id and event_id from state.getCurrentTask().
// 3. [Gotcha]: huddle_message holds HTTP response in pendingHuddleReply until huddle_reply WS message or 90s timeout.
// 4. [Gotcha]: /execute concurrency guard — rejects with 429 if state.getCurrentTask() already set.
// 5. [Pattern]: GET /messages drains _inboundMessages (Manager proactive). GET /teammate-notes drains _teammateMessages (peer reads).
// 6. [Pattern]: /proxy/* endpoints forward requests to Brain API at BRAIN_HTTP_URL || localhost:8000, attaching X-Darwin-Task-Token on Brain egress when an active task token exists (never Authorization: Bearer).
// 7. [Gotcha]: /proxy/turns returns empty response if no active task (eventId is null).
// 8a. [Security]: POST /hooks/pre-tool-use runs the merge-approval guard (claude-guard.js) BEFORE context injection and
//     denies via hookSpecificOutput.permissionDecision for merge-class calls it cannot approve (fail-closed).
// 8. [Pattern]: POST /hooks/stop — if currentTask.mode === 'message', allow exit without team_send_results (skips hasResults + pending queue gates).
// 9. [Security]: Every route except GET /health enforces loopback-only ingress via isLoopbackAddress() at the top of
//    handleRequest (before any route dispatch, including mutating /proxy/plan-step and /proxy/tamper).
// 10. [Pattern]: Role resolution ("task role, else AGENT_ROLE, else default") MUST go through
//     state.resolveRole() — do not inline `task?.role || AGENT_ROLE || x` at new call sites.

const { executeCLI } = require('./cli-executor');
const { tryWake } = require('./ws-client');
const {
  hasGitHubCredentials,
  discoverAndGenerateTokens,
  setupGitCredentials,
  setupGitHubTooling,
  hasGitLabCredentials,
  readGitLabToken,
  setupGitLabCredentials,
  setupGitLabTooling,
  setupArgoCDMCP,
  setupCLILogins,
  setupRegistryCredentials,
  setupRemoteK8sMCPs,
  getRemoteClustersMeta,
  GITLAB_HOST,
} = require('./credentials');
const state = require('./state');
const { AGENT_CLI, AGENT_MODEL, DEFAULT_WORK_DIR, PORT, BRAIN_HTTP_URL, EVENT_ID } = require('./config');
const { wsSend } = require('./ws-utils');
const { claudeMergeGuard } = require('./claude-guard');
const { isReadOnlyRoleName } = require('./roles');
const fs = require('fs');
const http = require('http');

const BRAIN_BASE = BRAIN_HTTP_URL || 'http://localhost:8000';
const VALID_EVENT_ID_RE = /^[A-Za-z0-9_-]{1,128}$/;
const VALID_PATH_SEGMENT_RE = /^[A-Za-z0-9._-]+$/;

function isValidPathSegment(raw) {
  if (!raw || raw.length > 128) return false;
  let decoded;
  try { decoded = decodeURIComponent(raw); } catch { return false; }
  if (decoded !== raw) return false;
  if (decoded === '.' || decoded.includes('..') || decoded.includes('/')) return false;
  return VALID_PATH_SEGMENT_RE.test(decoded);
}

/**
 * True if addr is a loopback address (IPv4, IPv6, or IPv4-mapped-IPv6 form).
 */
function isLoopbackAddress(addr) {
  return addr === '127.0.0.1' || addr === '::1' || addr === '::ffff:127.0.0.1';
}

function isBrainTarget(targetUrl, brainBase) {
  try {
    const base = new URL(brainBase);
    if (targetUrl.origin !== base.origin) return false;
    const basePath = base.pathname.replace(/\/+$/, '');
    return !basePath || targetUrl.pathname === basePath || targetUrl.pathname.startsWith(`${basePath}/`);
  } catch {
    return false;
  }
}

function resolveEgressHeaders(targetUrl, brainBase, options = {}, extra = {}) {
  const headers = { ...extra };
  if (options.attachToken !== false && isBrainTarget(targetUrl, brainBase)) {
    const task = state.getCurrentTask();
    const token = options.taskToken || (task?.taskId ? state.getTaskToken(task.taskId) : null);
    if (token) headers['X-Darwin-Task-Token'] = token;
  }
  return headers;
}

function proxyGet(brainPath, options = {}) {
  return new Promise((resolve, reject) => {
    const brainBase = process.env.BRAIN_HTTP_URL || BRAIN_BASE;
    const url = new URL(brainPath, brainBase);
    if (!isBrainTarget(url, brainBase)) {
      reject(new Error('Refusing proxyGet outside BRAIN_HTTP_URL'));
      return;
    }
    const headers = resolveEgressHeaders(url, brainBase, options);
    http.get(url.href, { timeout: 10000, headers }, (resp) => {
      let data = '';
      resp.on('data', c => data += c);
      resp.on('end', () => {
        if (resp.statusCode >= 400) {
          reject(new Error(`Brain HTTP ${resp.statusCode}`));
          return;
        }
        try { resolve(JSON.parse(data)); }
        catch { resolve(data); }
      });
    }).on('error', reject).on('timeout', function() { this.destroy(); reject(new Error('Brain proxy timeout')); });
  });
}

function proxyPost(brainPath, body, options = {}) {
  return new Promise((resolve, reject) => {
    const brainBase = process.env.BRAIN_HTTP_URL || BRAIN_BASE;
    const url = new URL(brainPath, brainBase);
    if (!isBrainTarget(url, brainBase)) {
      reject(new Error('Refusing proxyPost outside BRAIN_HTTP_URL'));
      return;
    }
    const data = JSON.stringify(body);
    const headers = resolveEgressHeaders(url, brainBase, options, {
      'Content-Type': 'application/json',
      'Content-Length': Buffer.byteLength(data),
    });
    const req = http.request(url.href, {
      method: 'POST', timeout: 10000,
      headers,
    }, (resp) => {
      let chunks = '';
      resp.on('data', c => chunks += c);
      resp.on('end', () => {
        try { resolve({ status: resp.statusCode, data: JSON.parse(chunks) }); }
        catch { resolve({ status: resp.statusCode, data: chunks }); }
      });
    });
    req.on('error', reject);
    req.on('timeout', () => { req.destroy(); reject(new Error('Brain proxy timeout')); });
    req.write(data);
    req.end();
  });
}

/**
 * Parse request body as JSON
 */
function parseBody(req) {
  return new Promise((resolve, reject) => {
    let body = '';
    req.on('data', chunk => body += chunk);
    req.on('end', () => {
      try {
        resolve(JSON.parse(body));
      } catch (e) {
        reject(new Error('Invalid JSON body'));
      }
    });
    req.on('error', reject);
  });
}

/**
 * HTTP request handler
 */
async function handleRequest(req, res) {
  const url = new URL(req.url, `http://localhost:${PORT}`);

  // Health check endpoint
  if (url.pathname === '/health' && req.method === 'GET') {
    const subreaper = process.env.DARWIN_SUBREAPER_STATUS || 'unknown';
    if (state.isPoisoned()) {
      res.writeHead(503, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ status: 'poisoned', reason: state.getPoisonReason(), subreaper }));
      return;
    }
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({
      status: 'healthy',
      service: 'agent-sidecar',
      cliType: AGENT_CLI,
      cliModel: AGENT_MODEL,
      // Ephemeral roles (security_analyst/code_reviewer) have AGENT_ROLE="" at process
      // start -- their role only exists per-task via state.getCurrentTask().role (set
      // in cli-executor.js buildCLICommand callers). Falling back to bare AGENT_ROLE
      // alone always misreported these two roles as 'full' here, since it never sees
      // the actual dispatched role for an ephemeral agent.
      agentRole: state.resolveRole('default'),
      toolRestrictions: isReadOnlyRoleName(state.resolveRole('default')) ? 'read-only (no file modification)' : 'full',
      hasGitHubCredentials: hasGitHubCredentials(),
      hasGitLabCredentials: hasGitLabCredentials(),
      hasArgocdCredentials: fs.existsSync('/secrets/argocd/auth-token'),
      hasKargoCredentials: fs.existsSync('/secrets/kargo/auth-token'),
      hasGitHubMCP: !!process.env.GH_TOKEN,
      hasGitLabMCP: !!process.env.GITLAB_TOKEN,
      gitlabHost: GITLAB_HOST,
      remoteK8sClusters: fs.existsSync('/secrets/remote-clusters')
        ? fs.readdirSync('/secrets/remote-clusters').filter(d =>
            fs.statSync(`/secrets/remote-clusters/${d}`).isDirectory())
        : [],
      subreaper,
    }));
    return;
  }

  // Only GET /health is exposed off-loopback (kubelet + Brain pod-IP health probes).
  // All other routes strictly require loopback (pod netns shared by sidecar/hooks/squad peers).
  if (!isLoopbackAddress(req.socket?.remoteAddress)) {
    res.writeHead(403, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ error: 'Forbidden: loopback-only endpoint' }));
    return;
  }

  // =========================================================================
  // Claude Code HTTP hook endpoints — return 2xx ALWAYS
  // =========================================================================

  if (url.pathname === '/hooks/pre-tool-use' && req.method === 'POST') {
    // Merge-approval guard (Claude path; the agy path enforces the same via validate-mutations.sh).
    // Fail CLOSED for merge-class calls: answered with a 200 + permissionDecision=deny.
    try {
      const payload = await parseBody(req).catch(() => null);
      const denial = await claudeMergeGuard(payload, {
        role: state.resolveRole(''),
        workStyle: state.resolveWorkStyle(),
        sidecarPort: PORT,
        fetchApproval: () => {
          const eventId = state.getCurrentTask()?.eventId;
          if (!eventId) return Promise.reject(new Error('no active event'));
          return proxyGet(`/queue/${eventId}/approval`);
        },
      });
      if (denial) {
        console.log(`[${new Date().toISOString()}] PreToolUse merge guard DENY (${payload?.tool_name || '?'}): ${denial}`);
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'deny', permissionDecisionReason: denial } }));
        return;
      }
    } catch (err) {
      console.error(`[${new Date().toISOString()}] PreToolUse merge guard error: ${err.message}`);
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'deny', permissionDecisionReason: 'Merge guard error (failing closed).' } }));
      return;
    }
    try {
      const bbTurns = state.getBlackboardTurnsSince(state.getHookHighwater());
      const inbound = state.drainInboundMessages();
      const tmCount = state.peekTeammateMessages().length;
      const parts = [];
      if (bbTurns.length > 0) {
        const summary = bbTurns.map(t => `[${t.actor || '?'}.${t.action || '?'}] ${(t.thoughts || t.result || '').slice(0, 120)}`).join('; ');
        parts.push(`Blackboard: ${bbTurns.length} new turn(s) — ${summary}`);
        const maxTurn = bbTurns.reduce((m, t) => Math.max(m, t.turn || 0), state.getHookHighwater());
        state.setHookHighwater(maxTurn);
      }
      if (inbound.length > 0) {
        parts.push(`Brain messages: ${inbound.map(m => m.content || '').join('; ')}`);
      }
      if (tmCount > 0) {
        parts.push(`You have ${tmCount} unread teammate message(s). Use team_read_teammate_notes to read them.`);
      }
      res.writeHead(200, { 'Content-Type': 'application/json' });
      if (parts.length > 0) {
        const ctx = parts.join('\n');
        console.log(`[${new Date().toISOString()}] PreToolUse hook: injecting ${bbTurns.length} bb turns, ${inbound.length} FRIDAY msgs, ${tmCount} teammate hint(s)`);
        res.end(JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', additionalContext: ctx } }));
      } else {
        res.end('{}');
      }
    } catch (err) {
      console.error(`[${new Date().toISOString()}] PreToolUse hook error: ${err.message}`);
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end('{}');
    }
    return;
  }

  if (url.pathname === '/hooks/stop' && req.method === 'POST') {
    try {
      const body = await parseBody(req).catch(() => ({}));
      if (body.stop_hook_active) {
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end('{}');
        return;
      }
      const task = state.getCurrentTask();
      const taskMode = task?.mode || '';
      if (taskMode === 'message') {
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end('{}');
        return;
      }
      const hasResults = !!state.getCallbackResult();
      const pendingInbound = state.peekInboundMessages();
      const pendingTeammate = state.peekTeammateMessages();
      if (!hasResults) {
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ decision: 'block', reason: 'You must call team_send_results with your final findings before finishing. Summarize your work and deliver results now.' }));
        return;
      }
      if (pendingInbound.length > 0 || pendingTeammate.length > 0) {
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ decision: 'block', reason: 'You have unread messages from the Brain or your teammate. Process them before finishing.' }));
        return;
      }
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end('{}');
    } catch (err) {
      console.error(`[${new Date().toISOString()}] Stop hook error: ${err.message}`);
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end('{}');
    }
    return;
  }

  if (url.pathname === '/hooks/session-start' && req.method === 'POST') {
    try {
      const task = state.getCurrentTask();
      const eid = task?.eventId || 'unknown';
      const role = state.resolveRole('unknown', task);
      let context = `Event ${eid} — you are ${role}.`;
      try {
        const data = await proxyGet(`/queue/${eid}/turns?role=${role}`);
        if (data.turns && data.turns.length > 0) {
          const last5 = data.turns.slice(-5);
          const summary = last5.map(t => `[${t.actor || '?'}.${t.action || '?'}] ${(t.thoughts || t.result || '').slice(0, 80)}`).join('; ');
          context += ` Status: ${data.event_status}. Last ${last5.length} turns: ${summary}`;
        }
      } catch { /* Brain unavailable — return minimal context */ }
      const clustersMeta = getRemoteClustersMeta();
      if (clustersMeta.length > 0) {
        const clusterLines = clustersMeta.map(c => {
          let line = `- K8s_${c.name}: ${c.displayName || c.name} (read-only MCP)`;
          if (c.namespacePattern) line += `\n  Namespace pattern: ${c.namespacePattern}`;
          if (c.namespaces?.length) line += `\n  Accessible namespaces: ${c.namespaces.join(', ')}`;
          return line;
        }).join('\n');
        context += `\n\nRemote K8s Clusters:\n${clusterLines}`;
        context += `\nUse resources_list with namespace param for PipelineRun queries. namespaces_list and events_list may not work on multi-tenant clusters.`;
      }
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ hookSpecificOutput: { hookEventName: 'SessionStart', additionalContext: context } }));
    } catch (err) {
      console.error(`[${new Date().toISOString()}] SessionStart hook error: ${err.message}`);
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end('{}');
    }
    return;
  }

  // Hook status for agent hooks (require-results.sh, validate-mutations.sh)
  if (url.pathname === '/hook-status' && req.method === 'GET') {
    const task = state.getCurrentTask();
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({
      hasResults: !!state.getCallbackResult(),
      taskMode: task?.mode || '',
      role: state.resolveRole('', task),
      taskId: task?.taskId || task?.eventId || '',
      workStyle: state.resolveWorkStyle(task),
    }));
    return;
  }

  // Inbound message inbox (Manager proactive messages, drained on read)
  if (url.pathname === '/messages' && req.method === 'GET') {
    const msgs = state.drainInboundMessages();
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify(msgs));
    return;
  }

  // Teammate notes (forwarded by teammate; drained by this sidecar's GET — hook or team_read_teammate_notes)
  if (url.pathname === '/teammate-notes' && req.method === 'GET') {
    const msgs = state.drainTeammateMessages();
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify(msgs));
    return;
  }

  // Agent callback endpoint (sendResults / sendMessage)
  if (url.pathname === '/callback' && req.method === 'POST') {
    try {
      const body = await parseBody(req);
      const callbackType = body.type || 'result';  // "result" or "message"
      const content = body.content || '';

      if (!content) {
        res.writeHead(400, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: 'content is required' }));
        return;
      }

      if (callbackType === 'result') {
        // sendResults: store as deliverable (last-write-wins)
        state.setCallbackResult(content);
        const task = state.getCurrentTask();
        const eid = task?.eventId || 'no-task';
        console.log(`[${new Date().toISOString()}] [${eid}] Callback result stored (${content.length} chars)`);
        // Forward as partial_result via WS if task is active
        if (task?.ws) {
          wsSend(task.ws, {
            type: 'partial_result',
            task_id: task?.taskId || '',
            event_id: eid,
            content,
          });
        }
      } else if (callbackType === 'huddle_message') {
        // HuddleSendMessage: forward to Manager, HOLD response until Manager replies
        const task = state.getCurrentTask();
        const eid3 = task?.eventId || 'no-task';
        console.log(`[${new Date().toISOString()}] [${eid3}] Huddle message forwarded (${content.length} chars), holding response...`);
        if (task?.ws) {
          wsSend(task.ws, {
            type: 'huddle_message',
            task_id: task?.taskId || '',
            event_id: eid3,
            content,
          });
          // Hold HTTP response -- Manager will reply via huddle_reply WS message
          const timeout = setTimeout(() => {
            if (state.getPendingHuddleReply()) {
              res.writeHead(408, { 'Content-Type': 'application/json' });
              res.end(JSON.stringify({ error: 'Manager reply timeout' }));
              state.clearPendingHuddleReply();
              console.log(`[${new Date().toISOString()}] [${eid3}] Huddle reply timed out (90s)`);
            }
          }, 90000);
          state.setPendingHuddleReply({ res, timeout });
          return; // do NOT respond yet -- response sent when huddle_reply arrives
        }
        // No WS available -- respond immediately with error
        res.writeHead(503, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: 'No active task connection' }));
        return;
      } else if (callbackType === 'teammate_forward') {
        if (typeof body.event_id !== 'string' || !VALID_EVENT_ID_RE.test(body.event_id)) {
          res.writeHead(400, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ error: 'Valid event_id is required' }));
          return;
        }
        const boundEventId = process.env.EVENT_ID || EVENT_ID;
        if (boundEventId && body.event_id !== boundEventId) {
          res.writeHead(403, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ error: 'Forbidden: event_id mismatch' }));
          return;
        }
        state.pushTeammateMessage({ from: body.from || 'unknown', content });
        console.log(`[${new Date().toISOString()}] Teammate message stored (${content.length} chars, from: ${body.from || 'unknown'})`);
        Promise.resolve(tryWake(body.from || 'unknown', content, body.event_id)).catch((err) => {
          console.error(`[${new Date().toISOString()}] Wake failed:`, err?.message || err);
        });
      } else if (callbackType === 'teammate_message') {
        const task = state.getCurrentTask();
        if (task?.ws) {
          wsSend(task.ws, {
            type: 'agent_teammate_message',
            task_id: task?.taskId || '',
            event_id: task?.eventId || '',
            content,
            from: state.resolveRole('unknown', task),
          });
          console.log(`[${new Date().toISOString()}] Teammate message mirrored to blackboard (${content.length} chars)`);
        }
      } else {
        // sendMessage: forward as progress note (do NOT overwrite deliverable)
        const task2 = state.getCurrentTask();
        const eid2 = task2?.eventId || 'no-task';
        console.log(`[${new Date().toISOString()}] [${eid2}] Callback message forwarded (${content.length} chars)`);
        if (task2?.ws) {
          wsSend(task2.ws, {
            type: 'progress',
            task_id: task2?.taskId || '',
            event_id: eid2,
            message: content,
            source: 'agent_message',
          });
        }
      }

      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ ok: true, type: callbackType }));
    } catch (err) {
      res.writeHead(400, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: err.message }));
    }
    return;
  }

  // Execute endpoint
  if (url.pathname === '/execute' && req.method === 'POST') {
    // Concurrency guard: reject if agent is already running a task
    if (state.getCurrentTask()) {
      res.writeHead(429, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: 'Agent busy', event_id: state.getCurrentTask()?.eventId || '' }));
      return;
    }

    try {
      const body = await parseBody(req);

      if (!body.prompt) {
        res.writeHead(400, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: 'Missing required field: prompt' }));
        return;
      }

      const workDir = body.cwd || DEFAULT_WORK_DIR;
      state.resetCallbackResult(); // Reset stale callback from previous WS task

      // Setup git credentials + GitHub tooling if GitHub App is configured (multi-org)
      if (hasGitHubCredentials()) {
        try {
          const tokenMap = await discoverAndGenerateTokens();
          setupGitCredentials(tokenMap, workDir);
          setupGitHubTooling(tokenMap);
        } catch (err) {
          console.error(`[${new Date().toISOString()}] Git credential setup failed:`, err.message);
          console.log(`[${new Date().toISOString()}] Continuing without git credentials`);
        }
      }

      // Setup GitLab credentials + MCP tooling if token is available
      if (hasGitLabCredentials()) {
        try {
          const glToken = readGitLabToken();
          setupGitLabCredentials(glToken, workDir);
          setupGitLabTooling(glToken);
        } catch (err) {
          console.error(`[${new Date().toISOString()}] GitLab credential setup failed:`, err.message);
          console.log(`[${new Date().toISOString()}] Continuing without GitLab credentials`);
        }
      }

      // Configure ArgoCD MCP server (session API -> JWT per-task)
      const taskRole = body.role || state.resolveRole();
      await setupArgoCDMCP(taskRole);

      // Login to ArgoCD/Kargo CLIs (awaited, with deduplication)
      await setupCLILogins();

      setupRegistryCredentials();
      setupRemoteK8sMCPs();

      // Execute agent CLI
      const result = await executeCLI(body.prompt, {
        autoApprove: body.autoApprove || false,
        cwd: workDir,
      });

      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify(result));

    } catch (err) {
      console.error(`[${new Date().toISOString()}] Error:`, err.message);
      res.writeHead(500, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({
        status: 'error',
        message: err.message
      }));
    }
    return;
  }

  // =========================================================================
  // Blackboard local cache endpoints — read from WebSocket-fed state.js
  // =========================================================================

  if (url.pathname === '/blackboard/sync-highwater' && req.method === 'POST') {
    try {
      const body = await parseBody(req);
      const hw = parseInt(body.highwater || '0', 10);
      if (hw > state.getHookHighwater()) state.setHookHighwater(hw);
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ highwater: state.getHookHighwater() }));
    } catch {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ highwater: state.getHookHighwater() }));
    }
    return;
  }

  if (url.pathname === '/blackboard/turns' && req.method === 'GET') {
    const since = parseInt(url.searchParams.get('since') || '0', 10);
    const turns = state.getBlackboardTurnsSince(since);
    const { status, total } = state.getBlackboardStatus();
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ turns, total, event_status: status, since }));
    return;
  }

  if (url.pathname === '/blackboard/status' && req.method === 'GET') {
    const { status, total, highwater } = state.getBlackboardStatus();
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ event_status: status, total, highwater }));
    return;
  }

  if (url.pathname === '/current-event' && req.method === 'GET') {
    const task = state.getCurrentTask();
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ eventId: task?.eventId || '' }));
    return;
  }

  if (url.pathname === '/current-mode' && req.method === 'GET') {
    const task = state.getCurrentTask();
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ mode: task?.mode || '' }));
    return;
  }

  // =========================================================================
  // Proxy endpoints — forward to Brain API (read-only)
  // =========================================================================

  if (url.pathname === '/proxy/turns' && req.method === 'GET') {
    const task = state.getCurrentTask();
    const eventId = task?.eventId;
    if (!eventId) {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ turns: [], total: 0, event_status: 'unknown', gap_from_turn: 0, role_last_seen_turn: 0 }));
      return;
    }
    const since = url.searchParams.get('since');
    if (since !== null && !/^\d+$/.test(since)) {
      res.writeHead(400, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: 'Invalid since parameter' }));
      return;
    }
    try {
      let brainPath = `/queue/${eventId}/turns?role=${state.resolveRole('', task)}`;
      if (since) brainPath += `&since=${since}`;
      const data = await proxyGet(brainPath);
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify(data));
    } catch (err) {
      res.writeHead(502, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: `Brain proxy failed: ${err.message}` }));
    }
    return;
  }

  if (url.pathname === '/proxy/approval' && req.method === 'GET') {
    const task = state.getCurrentTask();
    const queryEventId = url.searchParams.get('eventId');
    const eventId = queryEventId || task?.eventId;
    if (!eventId) {
      res.writeHead(400, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: 'No active event or eventId parameter provided' }));
      return;
    }
    if (!VALID_EVENT_ID_RE.test(eventId)) {
      res.writeHead(400, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: 'Invalid eventId format' }));
      return;
    }
    try {
      const attachToken = Boolean(task?.taskId && (!queryEventId || queryEventId === task.eventId));
      const data = await proxyGet(`/queue/${eventId}/approval`, { attachToken });
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify(data));
    } catch (err) {
      res.writeHead(502, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: `Brain proxy failed: ${err.message}` }));
    }
    return;
  }

  if (url.pathname === '/proxy/active-events' && req.method === 'GET') {
    try {
      const data = await proxyGet('/queue/active/sidecar');
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify(data));
    } catch (err) {
      res.writeHead(502, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: `Brain proxy failed: ${err.message}` }));
    }
    return;
  }

  if ((url.pathname === '/proxy/journal' || url.pathname.startsWith('/proxy/journal/')) && req.method === 'GET') {
    const service = url.pathname.replace('/proxy/journal', '').replace(/^\//, '');
    if (service && !isValidPathSegment(service)) {
      res.writeHead(400, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: 'Invalid service path segment' }));
      return;
    }
    try {
      const brainPath = service ? `/api/journal/${service}` : '/api/journal/';
      const data = await proxyGet(brainPath);
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify(data));
    } catch (err) {
      res.writeHead(502, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: `Brain proxy failed: ${err.message}` }));
    }
    return;
  }

  if (url.pathname.startsWith('/proxy/service/') && req.method === 'GET') {
    const name = url.pathname.replace('/proxy/service/', '');
    if (!isValidPathSegment(name)) {
      res.writeHead(400, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: 'Invalid service name path segment' }));
      return;
    }
    try {
      const data = await proxyGet(`/topology/service/${name}`);
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify(data));
    } catch (err) {
      res.writeHead(502, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: `Brain proxy failed: ${err.message}` }));
    }
    return;
  }

  if (url.pathname === '/proxy/topology/mermaid' && req.method === 'GET') {
    try {
      const data = await proxyGet('/topology/mermaid');
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify(data));
    } catch (err) {
      res.writeHead(502, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: `Brain proxy failed: ${err.message}` }));
    }
    return;
  }

  if (url.pathname === '/proxy/plan-step' && req.method === 'POST') {
    try {
      const body = await parseBody(req);
      const task = state.getCurrentTask();
      const eventId = task?.eventId;
      if (!eventId) {
        res.writeHead(400, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: 'No active task' }));
        return;
      }
      body.event_id = eventId;
      body.role = state.resolveRole('', task);
      const result = await proxyPost(`/queue/${eventId}/plan-step`, body);
      res.writeHead(result.status, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify(result.data));
    } catch (err) {
      res.writeHead(502, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: `Brain proxy failed: ${err.message}` }));
    }
    return;
  }

  if (url.pathname === '/proxy/tamper' && req.method === 'POST') {
    try {
      const task = state.getCurrentTask();
      const eventId = task?.eventId;
      if (!eventId) {
        console.warn(`[${new Date().toISOString()}] /proxy/tamper: no active event, tamper strike NOT recorded`);
        res.writeHead(409, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: 'No active task: tamper strike not recorded' }));
        return;
      }
      const result = await proxyPost(`/events/${eventId}/tamper`, {});
      res.writeHead(result.status, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify(result.data));
    } catch (err) {
      console.error(`[${new Date().toISOString()}] /proxy/tamper: Brain proxy failed, tamper strike NOT recorded: ${err.message}`);
      res.writeHead(502, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: `Brain proxy failed: ${err.message}` }));
    }
    return;
  }

  // 404 for unknown routes
  res.writeHead(404, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify({ error: 'Not found' }));
}

module.exports = { handleRequest, parseBody, isLoopbackAddress, proxyGet, proxyPost };
