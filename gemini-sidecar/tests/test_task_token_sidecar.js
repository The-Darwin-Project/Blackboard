// gemini-sidecar/tests/test_task_token_sidecar.js
// @ai-rules:
// 1. [Pattern]: 4-Layer Farley ATDD executable specifications for s15-sidecar-attach-token (T27, T30, T31, F01).
// 2. [Constraint]: Zero external network or real CLI spawns; uses ephemeral 127.0.0.1 HTTP servers, fake WS driver, and mocked cp.spawn.
// 3. [Gotcha]: config.js / ws-client.js / http-handler.js / cli-executor.js read env at load time -- always reload via fresh helpers and restore env + require.cache in finally.

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');
const http = require('node:http');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { EventEmitter } = require('node:events');

const ROOT = path.join(__dirname, '..');
const resolveMod = (f) => require.resolve(path.join(ROOT, f));

const flush = async () => { for (let i = 0; i < 6; i++) await new Promise((r) => setImmediate(r)); };

function createFakeWsDriver() {
  const sockets = [];
  class FakeWebSocket extends EventEmitter {
    constructor(url) {
      super();
      this.url = url;
      this.readyState = FakeWebSocket.OPEN;
      this.sent = [];
      this.closedWith = null;
      sockets.push(this);
    }
    send(raw) { this.sent.push(JSON.parse(raw)); }
    close(code, reason) { this.readyState = FakeWebSocket.CLOSED; this.closedWith = { code, reason }; }
  }
  FakeWebSocket.OPEN = 1;
  FakeWebSocket.CLOSED = 3;
  return { FakeWebSocket, sockets };
}

function makeWs() {
  return { readyState: 1, sent: [], send(raw) { this.sent.push(JSON.parse(raw)); } };
}

function makeTaskMsg(overrides = {}) {
  return {
    type: 'task',
    task_id: 't-default',
    event_id: 'evt-default',
    prompt: 'inspect issue',
    mode: 'implement',
    role: 'developer',
    cwd: os.tmpdir(),
    ...overrides,
  };
}

function wsHarness(t) {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  t.mock.method(console, 'log', () => {});
  t.mock.method(console, 'warn', () => {});
  t.mock.method(console, 'error', () => {});
  const exit = t.mock.method(process, 'exit', () => {});
  const writes = t.mock.method(fs, 'writeFileSync', () => {});
  return { exit, writes };
}

const openSocket = (ws) => { ws.readyState = 1; ws.emit('open'); };
const deliverFrame = async (ws, frame) => { ws.emit('message', Buffer.from(JSON.stringify(frame))); await flush(); };
const dropSocket = (ws, code = 1006, reason = '') => { ws.readyState = 3; ws.emit('close', code, Buffer.from(reason)); };

function freshWsClient({ env = {}, executeCLIStreaming, ensureEventDocument, fakeWs = true } = {}) {
  const STUBBED = ['cli-executor.js', 'credentials.js', 'cli-setup.js', 'event-transport.js', 'catalog-skills.js'];
  const RELOADED = ['config.js', 'state.js', 'ws-utils.js', 'ws-client.js'];
  const fullEnv = {
    EVENT_ID: undefined, AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000',
    DARWIN_REG_NONCE: undefined, TASK_TIMEOUT_IMPLEMENT: '10', TASK_TIMEOUT_DEFAULT: undefined,
    MAX_TASK_WALL_MS: undefined, ...env,
  };
  const saved = {};
  for (const [k, v] of Object.entries(fullEnv)) {
    saved[k] = process.env[k];
    if (v === undefined) delete process.env[k]; else process.env[k] = v;
  }
  const wsId = require.resolve('ws');
  const savedWsCache = require.cache[wsId];
  const clearCache = () => {
    for (const f of [...STUBBED, ...RELOADED]) delete require.cache[resolveMod(f)];
  };
  clearCache();

  let sockets = [];
  if (fakeWs) {
    const driver = createFakeWsDriver();
    sockets = driver.sockets;
    require.cache[wsId] = { id: wsId, filename: wsId, loaded: true, exports: driver.FakeWebSocket, children: [], paths: [] };
  }

  const noop = () => {};
  const asyncNoop = async () => {};
  const stubs = {
    'cli-executor.js': {
      executeCLIStreaming: async (...args) => (executeCLIStreaming ? executeCLIStreaming(...args) : { status: 'success', output: 'ok' }),
      prepareResultsDir: noop,
      is429Error: (s) => /429/.test(s || ''),
    },
    'credentials.js': {
      hasGitHubCredentials: () => false, hasGitLabCredentials: () => false,
      hasJenkinsCredentials: () => false, hasGoogleServiceAccount: () => false,
      setupArgoCDMCP: asyncNoop, setupCLILogins: asyncNoop, setupJenkinsMCP: asyncNoop,
      setupRemoteK8sMCPs: noop, setupRegistryCredentials: noop, GITLAB_HOST: 'gitlab.test',
    },
    'cli-setup.js': {
      filterSkillsByRole: noop, filterSkillsByMode: noop, swapActiveRules: noop, restoreAllSkills: noop,
    },
    'event-transport.js': { ensureEventDocument: ensureEventDocument || asyncNoop },
    'catalog-skills.js': { startCatalogSync: noop },
  };
  for (const [f, exports] of Object.entries(stubs)) {
    const id = resolveMod(f);
    require.cache[id] = { id, filename: id, loaded: true, exports, children: [], paths: [] };
  }

  const mod = require(resolveMod('ws-client.js'));
  const state = require(resolveMod('state.js'));
  const restore = () => {
    if (state.resetForTests) state.resetForTests();
    else state.clearCurrentTask();
    for (const [k, v] of Object.entries(saved)) {
      if (v === undefined) delete process.env[k]; else process.env[k] = v;
    }
    clearCache();
    if (fakeWs) {
      if (savedWsCache) require.cache[wsId] = savedWsCache;
      else delete require.cache[wsId];
    }
  };
  return { mod, state, sockets, restore };
}

async function startMockHttpServer() {
  const requests = [];
  const server = http.createServer((req, res) => {
    let body = '';
    req.on('data', (c) => { body += c; });
    req.on('end', () => {
      requests.push({ method: req.method, url: req.url, headers: { ...req.headers }, body });
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ ok: true, turns: [], total: 0, event_status: 'open' }));
    });
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  return {
    baseUrl: `http://127.0.0.1:${port}`,
    port,
    requests,
    close: () => new Promise((resolve) => server.close(resolve)),
  };
}

function freshHttpAndTransport({ brainUrl, defaultWorkDir } = {}) {
  const STUBBED = ['cli-executor.js', 'credentials.js', 'ws-client.js', 'claude-guard.js'];
  const RELOADED = ['config.js', 'state.js', 'ws-utils.js', 'roles.js', 'http-handler.js', 'event-transport.js'];
  const env = {
    EVENT_ID: 'evt-egress',
    AGENT_ROLE: 'developer',
    BRAIN_HTTP_URL: brainUrl,
    ...(defaultWorkDir ? { DEFAULT_WORK_DIR: defaultWorkDir } : {}),
  };
  const saved = {};
  for (const [k, v] of Object.entries(env)) {
    saved[k] = process.env[k];
    if (v === undefined) delete process.env[k]; else process.env[k] = v;
  }
  const clearCache = () => {
    for (const f of [...STUBBED, ...RELOADED]) delete require.cache[resolveMod(f)];
  };
  clearCache();

  const noop = () => {};
  const asyncNoop = async () => {};
  const stubs = {
    'cli-executor.js': { executeCLI: async () => ({ status: 'success', output: 'ok' }) },
    'credentials.js': {
      hasGitHubCredentials: () => false, discoverAndGenerateTokens: async () => ({}),
      setupGitCredentials: noop, setupGitHubTooling: noop, hasGitLabCredentials: () => false,
      readGitLabToken: () => '', setupGitLabCredentials: noop, setupGitLabTooling: noop,
      setupArgoCDMCP: asyncNoop, setupCLILogins: asyncNoop, setupRegistryCredentials: noop,
      setupRemoteK8sMCPs: noop, getRemoteClustersMeta: () => [], GITLAB_HOST: 'gitlab.test',
    },
    'ws-client.js': { tryWake: async () => {} },
    'claude-guard.js': { claudeMergeGuard: async () => null },
  };
  for (const [f, exports] of Object.entries(stubs)) {
    const id = resolveMod(f);
    require.cache[id] = { id, filename: id, loaded: true, exports, children: [], paths: [] };
  }

  const httpHandler = require(resolveMod('http-handler.js'));
  const eventTransport = require(resolveMod('event-transport.js'));
  const state = require(resolveMod('state.js'));

  const restore = () => {
    if (state.resetForTests) state.resetForTests();
    else state.clearCurrentTask();
    for (const [k, v] of Object.entries(saved)) {
      if (v === undefined) delete process.env[k]; else process.env[k] = v;
    }
    clearCache();
  };
  return { httpHandler, eventTransport, state, restore };
}

async function invokeLoopback(httpHandler, { method = 'GET', url, body } = {}) {
  const req = new EventEmitter();
  req.method = method;
  req.url = url;
  req.headers = { host: '127.0.0.1:9090' };
  req.socket = { remoteAddress: '127.0.0.1' };
  let statusCode = 0;
  let rawBody = '';
  const res = {
    writeHead(code) { statusCode = code; },
    end(chunk = '') { rawBody += chunk; },
  };
  const pending = httpHandler.handleRequest(req, res);
  if (body !== undefined) {
    setImmediate(() => {
      req.emit('data', JSON.stringify(body));
      req.emit('end');
    });
  }
  await pending;
  let json = null;
  try { json = JSON.parse(rawBody); } catch {}
  return { statusCode, rawBody, json };
}

function freshCliExecutor(env = {}) {
  const fakeHome = fs.mkdtempSync(path.join(os.tmpdir(), 'tt-cli-home-'));
  fs.mkdirSync(path.join(fakeHome, '.gemini'), { recursive: true });
  const fullEnv = { HOME: fakeHome, AGENT_CLI: 'claude', AGENT_ROLE: 'developer', ...env };
  const saved = {};
  for (const [k, v] of Object.entries(fullEnv)) {
    saved[k] = process.env[k];
    if (v === undefined) delete process.env[k]; else process.env[k] = v;
  }
  const toClear = ['config.js', 'state.js', 'spawn-env.js', 'cli-executor.js'];
  for (const f of toClear) {
    try { delete require.cache[resolveMod(f)]; } catch {}
  }
  let mod, state;
  const restore = () => {
    if (state?.resetForTests) state.resetForTests();
    for (const [k, v] of Object.entries(saved)) {
      if (v === undefined) delete process.env[k]; else process.env[k] = v;
    }
    for (const f of toClear) {
      try { delete require.cache[resolveMod(f)]; } catch {}
    }
    fs.rmSync(fakeHome, { recursive: true, force: true });
  };
  try {
    state = require(resolveMod('state.js'));
    mod = require(resolveMod('cli-executor.js'));
  } catch (err) {
    restore();
    throw err;
  }
  return { mod, state, restore };
}

function mockSpawnCapturingEnv(t, stdout = '{"ok":true}') {
  const spawned = [];
  t.mock.method(cp, 'spawn', (cmd, args, opts) => {
    spawned.push({ cmd, args, env: opts?.env });
    const child = new EventEmitter();
    child.pid = 42000 + spawned.length;
    child.stdout = new EventEmitter();
    child.stderr = new EventEmitter();
    setImmediate(() => {
      if (stdout) child.stdout.emit('data', Buffer.from(stdout));
      child.emit('close', 0, null);
    });
    return child;
  });
  return spawned;
}

// =====================================================================================================================
// 1. state.js: taskTokens & reconnectToken store
// =====================================================================================================================

describe('s15-sidecar-attach-token: state.js token & reconnect store', () => {
  it('stores, reads, and clears taskTokens per task_id and reconnectToken independently', () => {
    delete require.cache[resolveMod('state.js')];
    const state = require(resolveMod('state.js'));
    try {
      assert.equal(typeof state.setTaskToken, 'function', 'state.setTaskToken must exist');
      assert.equal(typeof state.getTaskToken, 'function', 'state.getTaskToken must exist');
      assert.equal(typeof state.clearTaskToken, 'function', 'state.clearTaskToken must exist');
      assert.equal(typeof state.setReconnectToken, 'function', 'state.setReconnectToken must exist');
      assert.equal(typeof state.getReconnectToken, 'function', 'state.getReconnectToken must exist');
      assert.equal(typeof state.clearReconnectToken, 'function', 'state.clearReconnectToken must exist');

      state.setTaskToken('task-a', 'tok-a');
      state.setTaskToken('task-b', 'tok-b');
      assert.equal(state.getTaskToken('task-a'), 'tok-a');
      assert.equal(state.getTaskToken('task-b'), 'tok-b');

      state.clearTaskToken('task-a');
      assert.ok(!state.getTaskToken('task-a'));
      assert.equal(state.getTaskToken('task-b'), 'tok-b');

      state.setReconnectToken('reconn-xyz');
      assert.equal(state.getReconnectToken(), 'reconn-xyz');
      state.clearReconnectToken();
      assert.ok(!state.getReconnectToken());

      state.setTaskToken('task-b', 'tok-b');
      state.setReconnectToken('reconn-2');
      state.resetForTests();
      assert.ok(!state.getTaskToken('task-b'), 'resetForTests must clear taskTokens');
      assert.ok(!state.getReconnectToken(), 'resetForTests must clear reconnectToken');
    } finally {
      if (state.resetForTests) state.resetForTests();
      delete require.cache[resolveMod('state.js')];
    }
  });
});

// =====================================================================================================================
// 2. T31: WS DARWIN_REG_NONCE, reconnect_token, task_token propagation & cleanup
// =====================================================================================================================

describe('s15-sidecar-attach-token: T31 WS nonce, reconnect_token, and task_token lifecycle', () => {
  it('T31 (sendNonceAndReconnect): sends DARWIN_REG_NONCE on initial register, stores reconnect_token from register_ack, and sends reconnect_token on 1006 reconnects', async (t) => {
    wsHarness(t);
    const { mod, state, sockets, restore } = freshWsClient({
      env: { EVENT_ID: 'evt-reg', AGENT_ROLE: 'developer', DARWIN_REG_NONCE: 'nonce-once-123' },
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      assert.equal(sockets.length, 1);

      openSocket(sockets[0]);
      const reg1 = sockets[0].sent.find((m) => m.type === 'register');
      assert.ok(reg1, 'initial register payload must be sent on open');
      assert.equal(reg1.reg_nonce, 'nonce-once-123', 'initial register must include DARWIN_REG_NONCE as reg_nonce');
      assert.ok(!reg1.reconnect_token, 'initial register must not include reconnect_token');

      await deliverFrame(sockets[0], {
        type: 'register_ack',
        agent_id: 'developer-pod',
        reconnect_token: 'reconn-secret-1',
      });
      assert.equal(state.getReconnectToken(), 'reconn-secret-1', 'register_ack reconnect_token must be stored in state');

      dropSocket(sockets[0], 1006, 'network drop');
      t.mock.timers.tick(1000);
      assert.equal(sockets.length, 2, '1006 must trigger reconnect');

      openSocket(sockets[1]);
      const reg2 = sockets[1].sent.find((m) => m.type === 'register');
      assert.ok(reg2, 'reconnect register payload must be sent');
      assert.equal(reg2.reconnect_token, 'reconn-secret-1', '1006 reconnect must send stored reconnect_token');
      assert.ok(!reg2.reg_nonce, '1006 reconnect must NOT resend the already-consumed reg_nonce');
    } finally { restore(); }
  });

  it('T31: task frame stores task_token, passes it into ensureEventDocument before setCurrentTask, and clears it on task end', async (t) => {
    wsHarness(t);
    const ensureCalls = [];
    let tokenDuringCli = null;
    let currentTaskDuringEnsure = 'UNSET';
    let capturedState = null;

    const { mod, state, restore } = freshWsClient({
      env: { EVENT_ID: 'evt-1', AGENT_ROLE: 'developer' },
      ensureEventDocument: async (workDir, eventId, taskToken) => {
        currentTaskDuringEnsure = capturedState.getCurrentTask();
        ensureCalls.push({ workDir, eventId, taskToken });
      },
      executeCLIStreaming: async () => {
        tokenDuringCli = capturedState.getTaskToken('t-task-tok');
        return { status: 'success', output: 'done' };
      },
    });
    capturedState = state;
    try {
      const ws = makeWs();
      await mod.handleTask(ws, makeTaskMsg({
        task_id: 't-task-tok',
        event_id: 'evt-1',
        task_token: 'tt-task-secret',
      }));

      assert.equal(ensureCalls.length, 1);
      assert.equal(ensureCalls[0].eventId, 'evt-1');
      assert.equal(ensureCalls[0].taskToken, 'tt-task-secret', 'ensureEventDocument must receive msg.task_token explicitly');
      assert.equal(currentTaskDuringEnsure, null, 'ensureEventDocument must run BEFORE state.setCurrentTask (preserving test_ws_client.js:503)');
      assert.equal(tokenDuringCli, 'tt-task-secret', 'task_token must be stored in state during task execution');
      assert.ok(!state.getTaskToken('t-task-tok'), 'task_token must be cleared after task completion');
    } finally { restore(); }
  });

  it('T31: wake_ack delivers task_token to state and ensureEventDocument, and clears it when wake task completes', async (t) => {
    wsHarness(t);
    const ensureCalls = [];
    let tokenDuringWakeCli = null;
    let capturedState = null;

    const { mod, state, sockets, restore } = freshWsClient({
      env: { EVENT_ID: 'evt-wake', AGENT_ROLE: 'developer' },
      ensureEventDocument: async (workDir, eventId, taskToken) => {
        ensureCalls.push({ workDir, eventId, taskToken });
      },
      executeCLIStreaming: async () => {
        const active = capturedState.getCurrentTask();
        tokenDuringWakeCli = active ? capturedState.getTaskToken(active.taskId) : null;
        return { status: 'success', output: 'woke' };
      },
    });
    capturedState = state;
    try {
      state.saveLastTaskContext({ eventId: 'evt-wake', sessionId: 'sess-w', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);

      const wakePromise = mod.tryWake('architect', 'please check', 'evt-wake');
      await flush();
      const wakeReg = sockets[0].sent.find((m) => m.type === 'wake_register');
      assert.ok(wakeReg, 'wake_register must be emitted');

      await deliverFrame(sockets[0], {
        type: 'wake_ack',
        task_id: wakeReg.task_id,
        task_token: 'tt-wake-secret',
      });
      await wakePromise;

      assert.equal(ensureCalls.length, 1);
      assert.equal(ensureCalls[0].taskToken, 'tt-wake-secret', 'ensureEventDocument must receive wake_ack task_token');
      assert.equal(tokenDuringWakeCli, 'tt-wake-secret', 'wake_ack task_token must be stored in state for active wake task');
      assert.ok(!state.getTaskToken(wakeReg.task_id), 'wake task_token must be cleared after wake task finishes');
    } finally { restore(); }
  });

  it('T31 / D12: close 4001 (exit 0) and 4003 (exit 1) clear stored reconnectToken and taskToken on eviction', async (t) => {
    const { exit } = wsHarness(t);
    for (const code of [4001, 4003]) {
      exit.mock.resetCalls();
      const { mod, state, sockets, restore } = freshWsClient({
        env: { EVENT_ID: 'evt-evict', AGENT_ROLE: 'developer' },
      });
      try {
        mod.startWSClient('ws://brain.local/agent/ws');
        openSocket(sockets[0]);
        await deliverFrame(sockets[0], { type: 'register_ack', agent_id: 'dev', reconnect_token: 'reconn-live' });
        state.setCurrentTask({ taskId: 't-evict', eventId: 'evt-evict', ws: sockets[0] });
        state.setTaskToken('t-evict', 'tt-evict');

        dropSocket(sockets[0], code, 'evicted');

        assert.equal(exit.mock.callCount(), 1);
        const expectedExit = code === 4003 ? 1 : 0;
        assert.deepEqual(exit.mock.calls[0].arguments, [expectedExit], `close ${code} must exit ${expectedExit}`);
        assert.ok(!state.getReconnectToken(), `close ${code} must clear reconnectToken`);
        assert.ok(!state.getTaskToken('t-evict'), `close ${code} must clear taskToken`);
      } finally { restore(); }
    }
  });

  it('L-7: clearTaskToken runs on handleCancel, 1006 disconnect, and backstopTimer expiry', async (t) => {
    wsHarness(t);
    const makeDeferred = () => {
      let resolve; let reject;
      const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
      return { promise, resolve, reject };
    };

    // 1. handleCancel clears taskToken immediately
    {
      const run = makeDeferred();
      const { mod, state, sockets, restore } = freshWsClient({
        env: { EVENT_ID: 'evt-c', AGENT_ROLE: 'developer' },
        executeCLIStreaming: () => run.promise,
      });
      try {
        mod.startWSClient('ws://brain.local/agent/ws');
        openSocket(sockets[0]);
        await deliverFrame(sockets[0], makeTaskMsg({
          task_id: 't-cancel-tok', event_id: 'evt-c', task_token: 'tt-cancel-secret',
        }));
        assert.equal(state.getTaskToken('t-cancel-tok'), 'tt-cancel-secret');

        await deliverFrame(sockets[0], { type: 'cancel', task_id: 't-cancel-tok' });
        assert.equal(state.getTaskToken('t-cancel-tok'), null, 'handleCancel must clear taskToken');

        run.resolve({ status: 'failed', stderr: 'cancelled', stdout: '' });
        await flush();
      } finally { restore(); }
    }

    // 2. 1006 disconnect clears taskToken via cleanupActiveTask
    {
      const run = makeDeferred();
      const { mod, state, sockets, restore } = freshWsClient({
        env: { EVENT_ID: 'evt-d', AGENT_ROLE: 'developer' },
        executeCLIStreaming: () => run.promise,
      });
      try {
        mod.startWSClient('ws://brain.local/agent/ws');
        openSocket(sockets[0]);
        await deliverFrame(sockets[0], makeTaskMsg({
          task_id: 't-drop-tok', event_id: 'evt-d', task_token: 'tt-drop-secret',
        }));
        assert.equal(state.getTaskToken('t-drop-tok'), 'tt-drop-secret');

        dropSocket(sockets[0], 1006, 'network drop');
        assert.equal(state.getTaskToken('t-drop-tok'), null, '1006 disconnect must clear taskToken');

        run.resolve({ status: 'failed', stderr: 'dropped', stdout: '' });
        await flush();
      } finally { restore(); }
    }

    // 3. backstopTimer expiry clears taskToken
    {
      const run = makeDeferred();
      const { mod, state, restore } = freshWsClient({
        env: { EVENT_ID: 'evt-b', AGENT_ROLE: 'developer' },
        executeCLIStreaming: () => run.promise,
        fakeWs: false,
      });
      try {
        const ws = makeWs();
        const taskPromise = mod.handleTask(ws, makeTaskMsg({
          task_id: 't-backstop-tok', event_id: 'evt-b', task_token: 'tt-backstop-secret',
        }));
        await flush();
        assert.equal(state.getTaskToken('t-backstop-tok'), 'tt-backstop-secret');

        t.mock.timers.tick(10 * 1000 + 15000);
        assert.equal(state.getTaskToken('t-backstop-tok'), null, 'backstopTimer expiry must clear taskToken');

        run.resolve({ status: 'failed', stderr: 'timed out', stdout: '' });
        await taskPromise;
      } finally { restore(); }
    }
  });
});

// =====================================================================================================================
// 3. T30: http-handler.js & event-transport.js X-Darwin-Task-Token egress
// =====================================================================================================================

describe('s15-sidecar-attach-token: T30 egress X-Darwin-Task-Token attachment', () => {
  it('T30 (attachTaskTokenEgress): http-handler proxyGet/proxyPost and /proxy/* routes attach X-Darwin-Task-Token only to BRAIN_HTTP_URL for active matching task, never Authorization: Bearer', async () => {
    const brain = await startMockHttpServer();
    const external = await startMockHttpServer();
    const { httpHandler, state, restore } = freshHttpAndTransport({ brainUrl: brain.baseUrl });
    try {
      // 1. Active task present -> /proxy/turns, /proxy/plan-step, /proxy/tamper attach X-Darwin-Task-Token
      state.setCurrentTask({ taskId: 't-eg-1', eventId: 'evt-egress', role: 'developer' });
      state.setTaskToken('t-eg-1', 'tok-egress-abc');

      const turnsRes = await invokeLoopback(httpHandler, { method: 'GET', url: '/proxy/turns' });
      assert.equal(turnsRes.statusCode, 200);
      const planRes = await invokeLoopback(httpHandler, { method: 'POST', url: '/proxy/plan-step', body: { step: 's1' } });
      assert.equal(planRes.statusCode, 200);
      const tamperRes = await invokeLoopback(httpHandler, { method: 'POST', url: '/proxy/tamper', body: {} });
      assert.equal(tamperRes.statusCode, 200);

      assert.equal(brain.requests.length, 3);
      for (const req of brain.requests) {
        assert.equal(req.headers['x-darwin-task-token'], 'tok-egress-abc', `missing X-Darwin-Task-Token on ${req.method} ${req.url}`);
        assert.equal(req.headers['authorization'], undefined, `Authorization header must NEVER be sent on ${req.method} ${req.url}`);
      }

      // 2. Direct proxyGet / proxyPost against BRAIN_HTTP_URL attach X-Darwin-Task-Token
      assert.equal(typeof httpHandler.proxyGet, 'function', 'http-handler must export proxyGet');
      assert.equal(typeof httpHandler.proxyPost, 'function', 'http-handler must export proxyPost');
      brain.requests.length = 0;
      await httpHandler.proxyGet('/queue/evt-egress/turns');
      await httpHandler.proxyPost('/queue/evt-egress/plan-step', { step: 's2' });
      assert.equal(brain.requests.length, 2);
      for (const req of brain.requests) {
        assert.equal(req.headers['x-darwin-task-token'], 'tok-egress-abc', `missing X-Darwin-Task-Token on direct ${req.method} ${req.url}`);
        assert.equal(req.headers['authorization'], undefined);
      }

      // 2. /proxy/approval?eventId= attaches token ONLY when eventId matches active task's eventId
      brain.requests.length = 0;
      const appMatch = await invokeLoopback(httpHandler, { method: 'GET', url: '/proxy/approval?eventId=evt-egress' });
      assert.equal(appMatch.statusCode, 200);
      assert.equal(brain.requests[0].headers['x-darwin-task-token'], 'tok-egress-abc');

      const appDefault = await invokeLoopback(httpHandler, { method: 'GET', url: '/proxy/approval' });
      assert.equal(appDefault.statusCode, 200);
      assert.equal(brain.requests[1].headers['x-darwin-task-token'], 'tok-egress-abc');

      const appMismatch = await invokeLoopback(httpHandler, { method: 'GET', url: '/proxy/approval?eventId=evt-foreign' });
      assert.equal(appMismatch.statusCode, 200);
      assert.equal(brain.requests[2].headers['x-darwin-task-token'], undefined, 'mismatched eventId on /proxy/approval must NOT attach X-Darwin-Task-Token');

      // 3. Arbitrary non-BRAIN_HTTP_URL target must NEVER receive X-Darwin-Task-Token
      for (const badUrl of [`${external.baseUrl}/exfil`, `//127.0.0.1:${external.port}/exfil`]) {
        await assert.rejects(() => httpHandler.proxyGet(badUrl), /Refusing proxyGet outside BRAIN_HTTP_URL/);
        await assert.rejects(() => httpHandler.proxyPost(badUrl, { leak: true }), /Refusing proxyPost outside BRAIN_HTTP_URL/);
      }
      for (const extReq of external.requests) {
        assert.equal(extReq.headers['x-darwin-task-token'], undefined, `X-Darwin-Task-Token leaked to non-Brain URL ${extReq.url}`);
        assert.equal(extReq.headers['authorization'], undefined);
      }

      // 4. No active task -> omit X-Darwin-Task-Token
      brain.requests.length = 0;
      state.clearCurrentTask();
      await invokeLoopback(httpHandler, { method: 'GET', url: '/proxy/active-events' });
      await invokeLoopback(httpHandler, { method: 'GET', url: '/proxy/approval?eventId=evt-egress' });
      assert.equal(brain.requests.length, 2);
      for (const req of brain.requests) {
        assert.equal(req.headers['x-darwin-task-token'], undefined, `X-Darwin-Task-Token must be omitted when no task is active (${req.url})`);
        assert.equal(req.headers['authorization'], undefined);
      }
    } finally {
      restore();
      await brain.close();
      await external.close();
    }
  });

  it('T30: event-transport ensureEventDocument attaches explicit taskToken via X-Darwin-Task-Token and omits when none is active', async () => {
    const brain = await startMockHttpServer();
    const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'tt-evt-trans-'));
    const workA = path.join(tmpRoot, 'work-a');
    const workB = path.join(tmpRoot, 'work-b');
    const { eventTransport, restore } = freshHttpAndTransport({ brainUrl: brain.baseUrl, defaultWorkDir: tmpRoot });
    try {
      await eventTransport.ensureEventDocument(workA, 'evt-doc-tok', 'tok-doc-777');
      await eventTransport.ensureEventDocument(workB, 'evt-doc-notok');

      assert.equal(brain.requests.length, 2);
      assert.equal(brain.requests[0].url, '/events/evt-doc-tok/document');
      assert.equal(brain.requests[0].headers['x-darwin-task-token'], 'tok-doc-777');
      assert.equal(brain.requests[0].headers['authorization'], undefined);

      assert.equal(brain.requests[1].url, '/events/evt-doc-notok/document');
      assert.equal(brain.requests[1].headers['x-darwin-task-token'], undefined);
      assert.equal(brain.requests[1].headers['authorization'], undefined);
    } finally {
      restore();
      await brain.close();
      fs.rmSync(tmpRoot, { recursive: true, force: true });
    }
  });
});

// =====================================================================================================================
// 4. T27 & F01: spawn-env.js stripTaskTokens & cli-executor.js child env stripping
// =====================================================================================================================

describe('s15-sidecar-attach-token: T27 child env token stripping & F01 line budget', () => {
  it('T27 / F01: gemini-sidecar/spawn-env.js exists (<=100 lines, @ai-rules + relpath header) and cli-executor.js stays <1000 lines with 3 spawnEnv sites', () => {
    const spawnEnvPath = path.join(ROOT, 'spawn-env.js');
    assert.equal(fs.existsSync(spawnEnvPath), true, 'gemini-sidecar/spawn-env.js must exist');
    const spawnEnvLines = fs.readFileSync(spawnEnvPath, 'utf8').split(/\r?\n/);
    assert.ok(spawnEnvLines.length <= 100, `spawn-env.js has ${spawnEnvLines.length} lines (must be <=100)`);
    const head = spawnEnvLines.slice(0, 10).join('\n');
    assert.match(head, /@ai-rules:/);
    assert.match(head, /spawn-env\.js/);

    const { stripTaskTokens } = require(spawnEnvPath);
    assert.equal(typeof stripTaskTokens, 'function', 'spawn-env.js must export stripTaskTokens');
    const input = {
      PATH: '/usr/bin',
      DARWIN_RUN_TOKEN: 'run-tok-keep',
      DARWIN_TASK_TOKEN: 'task-tok-strip',
      DARWIN_REG_NONCE: 'nonce-strip',
      DARWIN_RECONNECT_TOKEN: 'reconn-strip',
    };
    const out = stripTaskTokens(input);
    assert.equal(out.DARWIN_TASK_TOKEN, undefined);
    assert.equal(out.DARWIN_REG_NONCE, undefined);
    assert.equal(out.DARWIN_RECONNECT_TOKEN, undefined);
    assert.equal(out.DARWIN_RUN_TOKEN, 'run-tok-keep');
    assert.equal(out.PATH, '/usr/bin');
    assert.equal(input.DARWIN_TASK_TOKEN, 'task-tok-strip', 'stripTaskTokens must not mutate caller object');

    const cliExecSrc = fs.readFileSync(path.join(ROOT, 'cli-executor.js'), 'utf8');
    const cliExecLines = cliExecSrc.split('\n').length;
    assert.ok(cliExecLines < 1000, `cli-executor.js has ${cliExecLines} lines (must be <1000)`);
    assert.equal((cliExecSrc.match(/env: spawnEnv\(/g) || []).length, 3, 'all 3 spawnEnv call sites must be preserved');
  });

  it('T27 (inspectChildEnv): executeCLIStreaming, executeCLI, and requestFindings strip DARWIN_TASK_TOKEN, DARWIN_REG_NONCE, and DARWIN_RECONNECT_TOKEN while preserving DARWIN_RUN_TOKEN', async (t) => {
    const scratchCwd = fs.mkdtempSync(path.join(os.tmpdir(), 'tt-cli-cwd-'));
    const { mod, restore } = freshCliExecutor({
      DARWIN_TASK_TOKEN: 'secret-task-token',
      DARWIN_REG_NONCE: 'secret-reg-nonce',
      DARWIN_RECONNECT_TOKEN: 'secret-reconnect-token',
      DARWIN_RUN_TOKEN: 'outer-run-token',
    });
    try {
      const spawned = mockSpawnCapturingEnv(t, '{"ok":true}');

      await mod.executeCLIStreaming(null, 'evt-1', 'run streaming', {
        cwd: scratchCwd, role: 'developer', workStyle: 'autonomous',
      });
      await mod.executeCLI('run sync', {
        cwd: scratchCwd, role: 'developer', workStyle: 'autonomous',
      });
      await mod.requestFindings(scratchCwd, false, '', 'developer', 'autonomous', { sessionId: 'sess-findings-1' });

      assert.equal(spawned.length, 3, 'expected 3 CLI spawns (executeCLIStreaming, executeCLI, requestFindings)');
      for (const [idx, call] of spawned.entries()) {
        assert.equal(call.env.DARWIN_TASK_TOKEN, undefined, `spawn #${idx} leaked DARWIN_TASK_TOKEN`);
        assert.equal(call.env.DARWIN_REG_NONCE, undefined, `spawn #${idx} leaked DARWIN_REG_NONCE`);
        assert.equal(call.env.DARWIN_RECONNECT_TOKEN, undefined, `spawn #${idx} leaked DARWIN_RECONNECT_TOKEN`);
        assert.ok(call.env.DARWIN_RUN_TOKEN && call.env.DARWIN_RUN_TOKEN.length > 0, `spawn #${idx} missing DARWIN_RUN_TOKEN`);
        assert.equal(call.env.DARWIN_WORK_STYLE, 'autonomous', `spawn #${idx} missing DARWIN_WORK_STYLE`);
      }
    } finally {
      restore();
      fs.rmSync(scratchCwd, { recursive: true, force: true });
    }
  });
});
