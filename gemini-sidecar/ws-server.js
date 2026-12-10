// gemini-sidecar/ws-server.js
// @ai-rules:
// 1. [Pattern]: Legacy WS server — clients connect TO sidecar. Message types: task, followup, cancel.
// 2. [Pattern]: All shared state via state.js. Concurrency guard — rejects both task AND followup
//    if getCurrentTask() already set. Both spawn a CLI child (`claude` or `agy`). Concurrency guard
//    ensures only one CLI task runs at a time on the sidecar. Any new message type that reaches executeCLIStreaming
//    MUST carry the same guard.
// 3. [Pattern]: Credentials (GitHub, GitLab, ArgoCD, Kargo) set up per task before executeCLIStreaming.
// 4. [Gotcha]: On ws.close, kills orphaned child process (SIGTERM then SIGKILL after 5s) and clears currentTask.
// 5. [Pattern]: model/effort/role read from the task/followup msg and threaded to executeCLIStreaming.
//    `model` is typically empty for local sidecars (they use their Deployment-configured AGENT_MODEL env).

const { executeCLIStreaming } = require('./cli-executor');
const { hasValidPgid, signalChildTree } = require('./process-group');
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
  GITLAB_HOST,
  hasJenkinsCredentials,
  setupJenkinsMCP,
  hasGoogleServiceAccount,
  setupGoogleAuthForAgy,
} = require('./credentials');
const state = require('./state');
const { DEFAULT_WORK_DIR } = require('./config');
const { wsSend } = require('./ws-utils');
const { inferProvider } = require('./usage-tracker');
const { ensureEventDocument } = require('./event-transport');

function setupWSServer(wss) {
  wss.on('connection', (ws) => {
    console.log(`[${new Date().toISOString()}] WebSocket client connected`);

    ws.on('message', async (data) => {
      let msg;
      try {
        msg = JSON.parse(data.toString());
      } catch (e) {
        ws.send(JSON.stringify({ type: 'error', message: 'Invalid JSON' }));
        return;
      }

      if (msg.type === 'task') {
        // Reject if already busy
        if (state.getCurrentTask()) {
          ws.send(JSON.stringify({
            type: 'busy',
            event_id: msg.event_id || '',
            message: 'Agent busy, task rejected. One task at a time.',
          }));
          return;
        }

        const eventId = msg.event_id || 'unknown';
        const prompt = msg.prompt;
        const workDir = msg.cwd || DEFAULT_WORK_DIR;
        const autoApprove = msg.autoApprove || false;
        const sessionId = msg.session_id || null;
        const model = msg.model || '';
        const effort = msg.effort || '';
        const role = msg.role || '';
        const workStyle = msg.work_style || 'autonomous';

        if (!prompt) {
          ws.send(JSON.stringify({ type: 'error', event_id: eventId, message: 'Missing prompt' }));
          return;
        }

        // Register the task so state.resolveWorkStyle() (hook /hook-status) sees work_style on this legacy path too
        state.setCurrentTask({ eventId, ws, cwd: workDir, child: null, model, effort, role, workStyle });
        // Reset callback result for new task
        state.resetCallbackResult();
        console.log(`[${new Date().toISOString()}] WS task received: ${eventId} (prompt: ${prompt.length} chars, session: ${sessionId})`);

        // Setup git credentials + GitHub tooling (multi-org)
        if (hasGitHubCredentials()) {
          try {
            const tokenMap = await discoverAndGenerateTokens();
            setupGitCredentials(tokenMap, workDir);
            setupGitHubTooling(tokenMap);
            wsSend(ws, { type: 'progress', event_id: eventId, message: 'GitHub credentials configured' });
          } catch (err) {
            wsSend(ws, { type: 'progress', event_id: eventId, message: `GitHub credentials failed: ${err.message}, continuing...` });
          }
        }

        // Setup GitLab credentials + MCP tooling
        if (hasGitLabCredentials()) {
          try {
            const glToken = readGitLabToken();
            setupGitLabCredentials(glToken, workDir);
            setupGitLabTooling(glToken);
            wsSend(ws, { type: 'progress', event_id: eventId, message: `GitLab credentials configured (${GITLAB_HOST})` });
          } catch (err) {
            wsSend(ws, { type: 'progress', event_id: eventId, message: `GitLab credentials failed: ${err.message}, continuing...` });
          }
        }

        // Configure ArgoCD MCP server (session API -> JWT per-task)
        await setupArgoCDMCP(role || process.env.AGENT_ROLE || '');

        if (hasJenkinsCredentials() && ['sysadmin', 'developer'].includes(role)) {
          await setupJenkinsMCP();
        }

        // Login to ArgoCD/Kargo CLIs (awaited, with deduplication)
        await setupCLILogins();

        setupRegistryCredentials();
        setupRemoteK8sMCPs();
        await ensureEventDocument(workDir, eventId);
        if (hasGoogleServiceAccount()) {
          try {
            await setupGoogleAuthForAgy();
            wsSend(ws, { type: 'progress', event_id: eventId, message: 'Google agy auth configured' });
          } catch (err) {
            wsSend(ws, { type: 'progress', event_id: eventId, message: `Google agy auth failed: ${err.message}, continuing...` });
          }
        }

        // Execute agent CLI with streaming progress (headless mode for both Gemini + Claude).
        // Both CLIs use -p (headless) + -o stream-json. Session IDs from the init event
        // enable --resume for follow-ups. No PTY needed -- env vars handle auth in headless.
        try {
          const result = await executeCLIStreaming(ws, eventId, prompt, {
            autoApprove, cwd: workDir, sessionId, model, effort, role, workStyle,
          });
          wsSend(ws, {
            type: 'result',
            event_id: eventId,
            session_id: result.sessionId || null,
            status: result.status,
            output: result.output || result.stdout || (result.status === 'failed' ? result.stderr : '') || '',
            source: result.source || 'stdout',
            poisoned: Boolean(result.poisoned || state.isPoisoned()),
            used_model: result.used_model || null,
            provider: result.provider || inferProvider(process.env.AGENT_CLI, process.env),
            usage: result.usage || null,
            usage_by_provider: result.usage_by_provider || null,
          });
        } catch (err) {
          wsSend(ws, {
            type: 'error',
            event_id: eventId,
            message: err.message,
            poisoned: state.isPoisoned(),
            provider: inferProvider(process.env.AGENT_CLI, process.env),
          });
        }
        state.clearCurrentTask();

      } else if (msg.type === 'followup') {
        // Forward follow-up message to an existing session via --resume.
        // Both Gemini and Claude CLIs support --resume <session_id>.
        const sessionId = msg.session_id || '';
        const followupMsg = msg.message || '';
        const eventId = msg.event_id || 'unknown';
        const model = msg.model || '';
        const effort = msg.effort || '';
        const role = msg.role || '';
        console.log(`[${new Date().toISOString()}] Followup for session ${sessionId} (event: ${eventId})`);

        // Same concurrency guard as `task` above -- without this, a followup can run
        // concurrently with an in-flight task (or another followup), and both spawn a
        // `gemini` child process that races on the shared ~/.gemini/settings.json.
        if (state.getCurrentTask()) {
          ws.send(JSON.stringify({
            type: 'busy',
            event_id: eventId,
            message: 'Agent busy, task rejected. One task at a time.',
          }));
          return;
        }

        if (sessionId) {
          try {
            const result = await executeCLIStreaming(ws, eventId, followupMsg, {
              autoApprove: true,
              cwd: DEFAULT_WORK_DIR,
              sessionId: sessionId,
              model, effort, role,
            });
            wsSend(ws, {
              type: 'result',
              event_id: eventId,
              session_id: result.sessionId || sessionId,
              output: result.output || result.stdout || (result.status === 'failed' ? result.stderr : '') || '',
              source: result.source || 'stdout',
              poisoned: Boolean(result.poisoned || state.isPoisoned()),
              used_model: result.used_model || null,
              provider: result.provider || inferProvider(process.env.AGENT_CLI, process.env),
              usage: result.usage || null,
              usage_by_provider: result.usage_by_provider || null,
            });
          } catch (err) {
            wsSend(ws, {
              type: 'error',
              event_id: eventId,
              message: err.message,
              poisoned: state.isPoisoned(),
              provider: inferProvider(process.env.AGENT_CLI, process.env),
            });
          }
          state.clearCurrentTask();
        } else {
          wsSend(ws, { type: 'error', event_id: eventId, message: 'No session_id for followup' });
        }

      } else if (msg.type === 'cancel') {
        const task = state.getCurrentTask();
        if (task && task.child) {
          console.log(`[${new Date().toISOString()}] Cancelling task: ${task.eventId}`);
          const child = task.child;
          if (hasValidPgid(child)) {
            signalChildTree(child, 'SIGTERM');
          } else {
            child.kill('SIGTERM');
          }
          const killTimer = setTimeout(() => {
            if (child.exitCode === null && child.signalCode === null) {
              console.log(`[${new Date().toISOString()}] SIGTERM timeout -- SIGKILL for ${task?.eventId || 'unknown'}`);
              if (hasValidPgid(child)) {
                signalChildTree(child, 'SIGKILL');
              } else {
                try { child.kill('SIGKILL'); } catch {}
              }
            }
          }, 5000);
          child.once('exit', () => clearTimeout(killTimer));
          state.clearCurrentTask();
        }
      }
    });

    ws.on('close', () => {
      console.log(`[${new Date().toISOString()}] WebSocket client disconnected`);
      const task = state.getCurrentTask();
      if (task && task.child) {
        // S5 probe: log whether the disconnecting client is the task owner
        console.log(`[${new Date().toISOString()}] Killing orphaned process for ${task.eventId} (disconnect-triggered, task was active)`);
        const child = task.child;
        if (hasValidPgid(child)) {
          signalChildTree(child, 'SIGTERM');
        } else {
          child.kill('SIGTERM');
        }
        const killTimer = setTimeout(() => {
          if (child.exitCode === null && child.signalCode === null) {
            console.log(`[${new Date().toISOString()}] SIGTERM timeout -- SIGKILL`);
            if (hasValidPgid(child)) {
              signalChildTree(child, 'SIGKILL');
            } else {
              try { child.kill('SIGKILL'); } catch {}
            }
          }
        }, 5000);
        child.once('exit', () => clearTimeout(killTimer));
        state.clearCurrentTask();
      }
    });

    ws.on('error', (err) => {
      console.error(`[${new Date().toISOString()}] WebSocket error:`, err.message);
    });
  });
}

module.exports = { setupWSServer };
