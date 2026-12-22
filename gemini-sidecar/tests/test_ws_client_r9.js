// gemini-sidecar/tests/test_ws_client_r9.js
// @ai-rules:
// 1. [Pattern]: Round-9 Red-First regression specs (R9-H1, R9-M1, R9-M2) kept separate from test_ws_client.js to avoid growing that file further.
// 2. [Constraint]: Zero live sockets or CLI spawns; heavy collaborators stubbed via require.cache with full env + cache restore in finally.
// 3. [Pattern]: Timers use node:test mock timers (setTimeout only); async continuations drained via flush() (setImmediate).

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const path = require('path');
const fs = require('fs');
const os = require('os');
const { EventEmitter } = require('events');

const ROOT = path.join(__dirname, '..');
const resolveMod = (f) => require.resolve(path.join(ROOT, f));
const STUBBED = ['cli-executor.js', 'credentials.js', 'cli-setup.js', 'event-transport.js', 'catalog-skills.js'];
const RELOADED = ['config.js', 'state.js', 'ws-utils.js', 'ws-client.js'];

const flush = async () => { for (let i = 0; i < 6; i++) await new Promise((r) => setImmediate(r)); };

function deferred() {
  let resolve; let reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

function makeMsg(overrides = {}) {
  return { type: 'task', task_id: 't1', event_id: 'e1', prompt: 'do it', mode: 'implement', role: 'developer', cwd: os.tmpdir(), ...overrides };
}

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
    send(raw) {
      this.sent.push(JSON.parse(raw));
    }
    close(code, reason) {
      this.readyState = FakeWebSocket.CLOSED;
      this.closedWith = { code, reason };
    }
  }
  FakeWebSocket.OPEN = 1;
  FakeWebSocket.CLOSED = 3;
  return { FakeWebSocket, sockets };
}

function freshClient({ env = {}, executeCLIStreaming, ensureEventDocument, credentials = {}, cliSetup = {} } = {}) {
  const fullEnv = {
    EVENT_ID: undefined, EPHEMERAL: undefined, AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000',
    TASK_TIMEOUT_IMPLEMENT: '10', TASK_TIMEOUT_DEFAULT: undefined,
    TIMEOUT_MS: undefined, MAX_TASK_WALL_MS: undefined, DARWIN_REG_NONCE: undefined, ...env,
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

  const wsDriver = createFakeWsDriver();
  const sockets = wsDriver.sockets;
  require.cache[wsId] = { id: wsId, filename: wsId, loaded: true, exports: wsDriver.FakeWebSocket, children: [], paths: [] };

  const calls = { execute: [] };
  const noop = () => {};
  const asyncNoop = async () => {};
  const stubs = {
    'cli-executor.js': {
      executeCLIStreaming: async (...args) => {
        calls.execute.push(args);
        return executeCLIStreaming ? executeCLIStreaming(...args) : { status: 'success', output: 'ok' };
      },
      prepareResultsDir: noop,
      is429Error: (s) => /429/.test(s || ''),
    },
    'credentials.js': {
      hasGitHubCredentials: () => false, discoverAndGenerateTokens: async () => ({}),
      setupGitCredentials: noop, setupGitHubTooling: noop,
      hasGitLabCredentials: () => false, readGitLabToken: () => '',
      setupGitLabCredentials: noop, setupGitLabTooling: noop,
      hasJenkinsCredentials: () => false, hasGoogleServiceAccount: () => false,
      setupArgoCDMCP: asyncNoop, setupCLILogins: asyncNoop, setupJenkinsMCP: asyncNoop,
      setupRemoteK8sMCPs: noop, setupRegistryCredentials: noop, GITLAB_HOST: 'gitlab.test',
      ...credentials,
    },
    'cli-setup.js': {
      filterSkillsByRole: noop, filterSkillsByMode: noop, swapActiveRules: noop, restoreAllSkills: noop,
      ...cliSetup,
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
    if (savedWsCache) require.cache[wsId] = savedWsCache;
    else delete require.cache[wsId];
  };
  return { mod, state, calls, sockets, restore };
}

function wsHarness(t) {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  t.mock.method(console, 'log', () => {});
  t.mock.method(console, 'warn', () => {});
  t.mock.method(console, 'error', () => {});
  t.mock.method(process, 'exit', () => {});
  t.mock.method(fs, 'writeFileSync', () => {});
}

const openSocket = (ws) => { ws.readyState = 1; ws.emit('open'); };
const deliverServerFrame = async (ws, frame) => {
  ws.emit('message', Buffer.from(JSON.stringify(frame)));
  await flush();
};
const failSocket = (ws, err = new Error('ws error')) => { ws.emit('error', err); };
const dropSocket = (ws, code = 1006, reason = '') => {
  ws.readyState = 3;
  ws.emit('close', code, Buffer.from(reason));
};
const resultsOf = (ws) => ws.sent.filter((m) => m.type === 'result');
const errorsOf = (ws) => ws.sent.filter((m) => m.type === 'error');

describe('Round 9 R9-H1: pre-CLI async setup disconnect & cancel handling', () => {
  it('R9-H1(a): ws1 disconnect during pre-CLI setup does not wedge ws2 as busy, accepts evt-2 proactive_message, and never spawns orphan CLI or overwrites ws2 state when ws1 setup resolves', async (t) => {
    wsHarness(t);
    const setupGate1 = deferred();
    const run2 = deferred();
    const { mod, state, calls, sockets, restore } = freshClient({
      ensureEventDocument: (_workDir, eventId) => (eventId === 'evt-1' ? setupGate1.promise : Promise.resolve()),
      executeCLIStreaming: (_wsProxy, eventId) => (eventId === 'evt-2' ? run2.promise : Promise.resolve({ status: 'success', output: `orphan-${eventId}` })),
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      assert.equal(sockets.length, 1);
      const ws1 = sockets[0];
      openSocket(ws1);
      await deliverServerFrame(ws1, { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      // T1 (evt-1) on ws1 pauses inside pre-CLI async setup (before state.setCurrentTask)
      await deliverServerFrame(ws1, makeMsg({ task_id: 'T1', event_id: 'evt-1', task_token: 'tt-1', prompt: 'run T1' }));
      assert.equal(state.getCurrentTask(), null, 'precondition: T1 is paused in pre-CLI setup before setCurrentTask');

      // ws1 disconnects/closes mid-setup; reconnect timer fires -> ws2 opens
      failSocket(ws1, new Error('ws1 drop mid-setup'));
      dropSocket(ws1, 1006, 'dropped');
      t.mock.timers.tick(1000);
      assert.equal(sockets.length, 2);
      const ws2 = sockets[1];
      openSocket(ws2);
      await deliverServerFrame(ws2, { type: 'register_ack', agent_id: 'dev-2', reconnect_token: 'reconn-2' });

      // ws2 receives new task T2 (evt-2) and proactive_message for evt-2
      await deliverServerFrame(ws2, makeMsg({ task_id: 'T2', event_id: 'evt-2', task_token: 'tt-2', prompt: 'run T2' }));
      assert.equal(
        ws2.sent.filter((m) => m.type === 'busy' && m.task_id === 'T2').length,
        0,
        'R9-H1(a): ws2 MUST NOT reject T2 as busy after ws1 disconnected mid-setup',
      );
      assert.equal(calls.execute.length, 1, 'R9-H1(a): T2 on ws2 must spawn CLI');
      assert.equal(state.getCurrentTask()?.taskId, 'T2');
      assert.equal(state.getCurrentTask()?.eventId, 'evt-2');

      await deliverServerFrame(ws2, {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'message for evt-2 on ws2',
        event_id: 'evt-2',
      });
      const inbound = state.drainInboundMessages();
      assert.equal(inbound.length, 1, 'R9-H1(a): ws2 must accept proactive_message for evt-2');
      assert.equal(inbound[0].event_id, 'evt-2');

      // Now ws1's delayed setup resolves -> must NOT spawn orphan CLI or overwrite ws2's state
      setupGate1.resolve();
      await flush();

      assert.equal(calls.execute.length, 1, 'R9-H1(a): delayed ws1 setup resolve must NOT spawn orphan CLI for T1');
      assert.equal(calls.execute[0][1], 'evt-2');
      assert.equal(state.getCurrentTask()?.taskId, 'T2', 'R9-H1(a): delayed ws1 setup must NOT overwrite ws2 currentTask');
      assert.equal(state.getCurrentTask()?.ws, ws2, 'R9-H1(a): ws2 task ws must remain intact');
      assert.equal(state.getTaskToken('T2'), 'tt-2', 'R9-H1(a): ws2 task_token must remain intact');

      run2.resolve({ status: 'success', output: 'done-T2' });
      await flush();
      assert.equal(resultsOf(ws2).filter((m) => m.task_id === 'T2' && m.status === 'success').length, 1);
      assert.deepEqual(resultsOf(ws1), []);
      assert.deepEqual(errorsOf(ws1), []);
    } finally {
      setupGate1.resolve();
      run2.resolve({ status: 'success', output: 'cleanup' });
      await flush();
      restore();
    }
  });

  it('R9-H1(b): cancel during pre-CLI async setup emits cancel result, skips CLI spawn on setup resolve, and leaves _activeTasks === 0', async (t) => {
    wsHarness(t);
    const setupGate = deferred();
    const { mod, state, calls, sockets, restore } = freshClient({
      ensureEventDocument: (_workDir, eventId) => (eventId === 'evt-1' ? setupGate.promise : Promise.resolve()),
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      const ws = sockets[0];
      openSocket(ws);
      await deliverServerFrame(ws, { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      // T1 paused mid-setup (before state.setCurrentTask)
      await deliverServerFrame(ws, makeMsg({ task_id: 'T1', event_id: 'evt-1', task_token: 'tt-1', prompt: 'run T1' }));
      assert.equal(state.getCurrentTask(), null, 'precondition: T1 is paused before setCurrentTask');

      // Brain sends cancel while T1 is mid-setup
      await deliverServerFrame(ws, { type: 'cancel', task_id: 'T1' });
      const cancelResults = resultsOf(ws).filter((m) => m.task_id === 'T1' && m.source === 'cancel');
      assert.equal(
        cancelResults.length,
        1,
        'R9-H1(b): cancel during pre-CLI async setup must emit result with source="cancel"',
      );
      assert.equal(state.getTaskToken('T1'), null, 'cancel mid-setup must clear T1 task_token');

      // Async setup resolves -> must NOT spawn CLI and must NOT leave _activeTasks > 0
      setupGate.resolve();
      await flush();
      assert.equal(calls.execute.length, 0, 'R9-H1(b): cancelled pre-CLI task must NOT spawn CLI when async setup resolves');
      assert.equal(state.getCurrentTask(), null);

      // Verify _activeTasks === 0: subsequent task T2 executes normally without busy rejection
      await deliverServerFrame(ws, makeMsg({ task_id: 'T2', event_id: 'evt-2', task_token: 'tt-2', prompt: 'run T2' }));
      assert.equal(ws.sent.filter((m) => m.type === 'busy' && m.task_id === 'T2').length, 0, 'R9-H1(b): _activeTasks must be 0 so T2 is not rejected as busy');
      assert.equal(calls.execute.length, 1, 'R9-H1(b): T2 must spawn CLI cleanly after T1 cancel');
    } finally {
      setupGate.resolve();
      await flush();
      restore();
    }
  });
});

describe('Round 9 R9-M1: late wake_ack in timeout_compat mode during pre-CLI setup', () => {
  it('R9-M1: late wake_ack arriving while timeout_compat wake task is in pre-CLI setup (before setCurrentTask) does NOT emit busy', async (t) => {
    wsHarness(t);
    const setupGate = deferred();
    const { mod, state, calls, sockets, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', DARWIN_REG_NONCE: undefined },
      ensureEventDocument: () => setupGate.promise,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      const ws = sockets[0];
      openSocket(ws);
      await deliverServerFrame(ws, { type: 'register_ack', agent_id: 'dev-legacy' });
      assert.equal(state.getReconnectToken(), null, 'precondition: legacy timeout_compat mode');

      const wakePromise = mod.tryWake('FRIDAY', 'compat wake setup window', 'evt-own');
      await flush();
      const wakeReg = ws.sent.find((m) => m.type === 'wake_register');
      assert.ok(wakeReg, 'wake_register must be sent');

      // 5000ms timeout fires -> timeout_compat starts wake task, which pauses in pre-CLI setup
      t.mock.timers.tick(5000);
      await flush();
      assert.equal(state.getCurrentTask(), null, 'precondition: wake task is still in pre-CLI setup (currentTask is null)');
      assert.equal(calls.execute.length, 0);

      // Late wake_ack arrives during pre-CLI setup of that same wake task -> must NOT emit busy
      await deliverServerFrame(ws, {
        type: 'wake_ack',
        task_id: wakeReg.task_id,
        task_token: 'late-compat-setup-tok',
      });
      assert.equal(
        ws.sent.filter((m) => m.type === 'busy' && m.task_id === wakeReg.task_id).length,
        0,
        'R9-M1: late wake_ack in timeout_compat mode during pre-CLI setup must NOT emit busy',
      );
      assert.equal(state.getTaskToken(wakeReg.task_id), null, 'unsettled late wake_ack must not store task_token');

      setupGate.resolve();
      await wakePromise;
      assert.equal(calls.execute.length, 1, 'wake task must finish CLI execution normally');
      assert.equal(resultsOf(ws).filter((m) => m.task_id === wakeReg.task_id && m.status === 'success').length, 1);
    } finally {
      setupGate.resolve();
      await flush();
      restore();
    }
  });
});

describe('Round 9 R9-M2: idle untagged proactive_message must not leak into subsequent unrelated runTask', () => {
  it('R9-M2: idle non-ephemeral sidecar receiving proactive_message omitting event_id does not carry it into subsequent runTask(evt-B)', async (t) => {
    wsHarness(t);
    const drainedDuringEvtB = [];
    const { mod, state, calls, sockets, restore } = freshClient({
      env: { EVENT_ID: undefined, EPHEMERAL: undefined },
      executeCLIStreaming: async () => {
        drainedDuringEvtB.push(...state.drainInboundMessages());
        return { status: 'success', output: 'done-B' };
      },
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      const ws = sockets[0];
      openSocket(ws);
      await deliverServerFrame(ws, { type: 'register_ack', agent_id: 'dev-persist-r9m2', reconnect_token: 'reconn-r9m2' });
      assert.equal(state.getCurrentTask(), null);
      assert.equal(state.getLastTaskContext(), null);

      // Idle non-ephemeral sidecar receives untagged proactive_message (omitting event_id)
      await deliverServerFrame(ws, {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'untagged idle message',
      });

      // Subsequent task for unrelated evt-B starts -> must NOT drain the untagged idle message
      await deliverServerFrame(ws, makeMsg({ task_id: 't-r9m2-B', event_id: 'evt-B', prompt: 'run evt-B' }));
      assert.equal(calls.execute.length, 1);
      assert.deepEqual(drainedDuringEvtB, [], 'R9-M2: untagged proactive_message received while idle must NOT carry into subsequent runTask(evt-B)');
      assert.deepEqual(state.peekInboundMessages(), []);
    } finally {
      restore();
    }
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// Round 11 Red-First Regression Specs (R10-H1, R10-M4)
// ---------------------------------------------------------------------------------------------------------------------

describe('Round 11 R10-H1 & R10-M4: pre-CLI setup abort tail isolation & uncaught setup rejection handling', () => {
  it('R10-H1: aborted T1 setup tail resolving after T2 enters skill filtering/execution does NOT invoke setupArgoCDMCP/setupCLILogins/ensureEventDocument, emit progress, or call restoreAllSkills over T2', async (t) => {
    wsHarness(t);
    const ghGate1 = deferred();
    const run2 = deferred();
    let ghChecks = 0;
    const argoCalls = [];
    const cliLoginCalls = [];
    const ensureDocCalls = [];
    const restoreCalls = [];

    const { mod, state, calls, sockets, restore } = freshClient({
      credentials: {
        hasGitHubCredentials: () => (++ghChecks === 1),
        discoverAndGenerateTokens: () => ghGate1.promise,
        setupArgoCDMCP: async (role) => { argoCalls.push(role); },
        setupCLILogins: async () => { cliLoginCalls.push(Date.now()); },
      },
      cliSetup: {
        restoreAllSkills: () => { restoreCalls.push(state.getCurrentTask()?.taskId || 'none'); },
      },
      ensureEventDocument: async (_workDir, eventId) => { ensureDocCalls.push(eventId); },
      executeCLIStreaming: (_wsProxy, eventId) => (eventId === 'evt-2' ? run2.promise : Promise.resolve({ status: 'success', output: `unexpected-${eventId}` })),
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      const ws1 = sockets[0];
      openSocket(ws1);
      await deliverServerFrame(ws1, { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      // T1 enters pre-CLI setup and pauses inside discoverAndGenerateTokens
      await deliverServerFrame(ws1, makeMsg({ task_id: 'T1', event_id: 'evt-1', task_token: 'tt-1', prompt: 'run T1' }));
      assert.equal(state.getCurrentTask(), null, 'precondition: T1 is paused before setCurrentTask');
      assert.equal(argoCalls.length, 0);
      assert.equal(restoreCalls.length, 0);

      // ws1 disconnects mid-setup; reconnect -> ws2 opens
      failSocket(ws1, new Error('ws1 drop mid-setup'));
      dropSocket(ws1, 1006, 'dropped');
      t.mock.timers.tick(1000);
      assert.equal(sockets.length, 2);
      const ws2 = sockets[1];
      openSocket(ws2);
      await deliverServerFrame(ws2, { type: 'register_ack', agent_id: 'dev-2', reconnect_token: 'reconn-2' });

      // T2 starts on ws2, filters skills (1 restoreAllSkills call at L547), and enters CLI execution
      await deliverServerFrame(ws2, makeMsg({ task_id: 'T2', event_id: 'evt-2', task_token: 'tt-2', prompt: 'run T2' }));
      assert.equal(calls.execute.length, 1, 'precondition: T2 must enter CLI execution');
      assert.equal(state.getCurrentTask()?.taskId, 'T2');
      assert.equal(argoCalls.length, 1, 'precondition: T2 ran setupArgoCDMCP once');
      assert.equal(cliLoginCalls.length, 1, 'precondition: T2 ran setupCLILogins once');
      assert.deepEqual(ensureDocCalls, ['evt-2'], 'precondition: T2 ran ensureEventDocument once');
      assert.equal(restoreCalls.length, 1, 'precondition: T2 called restoreAllSkills once on entry (L547)');

      // Now T1 suspended discoverAndGenerateTokens resolves while T2 is actively running
      ghGate1.resolve({});
      await flush();

      assert.equal(
        ws1.sent.filter((m) => m.type === 'progress').length,
        0,
        'R10-H1: aborted T1 must NOT emit progress frames after setup promise resolves',
      );
      assert.equal(
        argoCalls.length,
        1,
        'R10-H1: aborted T1 must NOT invoke subsequent setupArgoCDMCP after waking from setup await',
      );
      assert.equal(
        cliLoginCalls.length,
        1,
        'R10-H1: aborted T1 must NOT invoke subsequent setupCLILogins after waking from setup await',
      );
      assert.deepEqual(
        ensureDocCalls,
        ['evt-2'],
        'R10-H1: aborted T1 must NOT invoke subsequent ensureEventDocument after waking from setup await',
      );
      assert.equal(
        restoreCalls.length,
        1,
        'R10-H1: aborted T1 finally block must NOT call restoreAllSkills() over active T2',
      );
      assert.equal(calls.execute.length, 1, 'aborted T1 must not spawn CLI');

      run2.resolve({ status: 'success', output: 'done-T2' });
      await flush();
      assert.equal(resultsOf(ws2).filter((m) => m.task_id === 'T2' && m.status === 'success').length, 1);
      assert.equal(restoreCalls.length, 2, 'R11-L1: only T2 entry and T2 finally may call restoreAllSkills (2 calls total)');
      assert.equal(restoreCalls[0], 'T2');
    } finally {
      ghGate1.resolve({});
      run2.resolve({ status: 'success', output: 'cleanup' });
      await flush();
      restore();
    }
  });

  it('R10-M4: pre-setCurrentTask setup throw/rejection emits no unhandledRejection, sends {type: "error", event_id} on open ws, and resets _startingTask / _activeTasks cleanly', async (t) => {
    wsHarness(t);
    const rejections = [];
    const onUnhandled = (err) => { rejections.push(err); };
    process.on('unhandledRejection', onUnhandled);

    let failSetup = true;
    const { mod, state, calls, sockets, restore } = freshClient({
      credentials: {
        setupArgoCDMCP: async () => {
          if (failSetup) throw new Error('argocd setup boom');
        },
      },
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      const ws = sockets[0];
      openSocket(ws);
      await deliverServerFrame(ws, { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      // Trigger pre-setCurrentTask rejection inside ws.on('message')
      await deliverServerFrame(ws, makeMsg({ task_id: 'T-err', event_id: 'evt-err', task_token: 'tt-err', prompt: 'fail setup' }));
      await flush();

      assert.equal(rejections.length, 0, 'R10-M4: pre-setCurrentTask setup rejection must NOT produce unhandledRejection');
      const errFrames = errorsOf(ws).filter((m) => m.task_id === 'T-err' && m.event_id === 'evt-err');
      assert.equal(
        errFrames.length,
        1,
        'R10-M4: pre-setCurrentTask setup rejection must emit {type: "error", event_id} on open ws',
      );
      assert.match(errFrames[0].message || errFrames[0].error || '', /argocd setup boom/);
      assert.equal(state.getCurrentTask(), null);
      assert.equal(state.getTaskToken('T-err'), null);
      assert.equal(calls.execute.length, 0);

      // Verify _startingTask and _activeTasks reset cleanly by running a follow-up task
      failSetup = false;
      await deliverServerFrame(ws, makeMsg({ task_id: 'T-next', event_id: 'evt-next', task_token: 'tt-next', prompt: 'run next' }));
      assert.equal(ws.sent.filter((m) => m.type === 'busy' && m.task_id === 'T-next').length, 0, 'R10-M4: _activeTasks must reset to 0 after pre-CLI setup throw');
      assert.equal(calls.execute.length, 1, 'follow-up task must execute cleanly');
    } finally {
      process.off('unhandledRejection', onUnhandled);
      restore();
    }
  });

  it('R11-L1: pre-CLI cancel on STILL-OPEN ws1 suppresses subsequent T1 progress frames and keeps restoreCalls at 1 while T2 runs', async (t) => {
    wsHarness(t);
    const ghGate1 = deferred();
    const run2 = deferred();
    let ghChecks = 0;
    const restoreCalls = [];
    const { mod, state, calls, sockets, restore } = freshClient({
      credentials: {
        hasGitHubCredentials: () => (++ghChecks === 1),
        discoverAndGenerateTokens: () => ghGate1.promise,
      },
      cliSetup: {
        restoreAllSkills: () => { restoreCalls.push(state.getCurrentTask()?.taskId || 'none'); },
      },
      executeCLIStreaming: (_wsProxy, eventId) => (eventId === 'evt-2' ? run2.promise : Promise.resolve({ status: 'success', output: 'unexpected' })),
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      const ws1 = sockets[0];
      openSocket(ws1);
      await deliverServerFrame(ws1, { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      // T1 pauses inside discoverAndGenerateTokens while ws1 stays OPEN
      await deliverServerFrame(ws1, makeMsg({ task_id: 'T1', event_id: 'evt-1', task_token: 'tt-1', prompt: 'run T1' }));
      assert.equal(state.getCurrentTask(), null);

      // Cancel T1 while ws1 is STILL OPEN
      await deliverServerFrame(ws1, { type: 'cancel', task_id: 'T1' });
      assert.equal(resultsOf(ws1).filter((m) => m.task_id === 'T1' && m.source === 'cancel').length, 1);

      // T2 starts on the same still-open ws1 -> restoreCalls becomes 1
      await deliverServerFrame(ws1, makeMsg({ task_id: 'T2', event_id: 'evt-2', task_token: 'tt-2', prompt: 'run T2' }));
      assert.equal(calls.execute.length, 1);
      assert.equal(restoreCalls.length, 1, 'R11-L1: T2 entry produces 1 restoreAllSkills call');

      // T1 setup promise resolves on STILL-OPEN ws1 -> must NOT emit T1 progress frames or restoreAllSkills
      ghGate1.resolve({});
      await flush();
      assert.equal(
        ws1.sent.filter((m) => m.type === 'progress' && m.task_id === 'T1').length,
        0,
        'R11-L1: pre-CLI cancel on still-open ws1 must suppress subsequent T1 progress frames',
      );
      assert.equal(restoreCalls.length, 1, 'R11-L1: restoreCalls must remain 1 while T2 runs');

      run2.resolve({ status: 'success', output: 'done-T2' });
      await flush();
      assert.equal(restoreCalls.length, 2, 'R11-L1: restoreCalls becomes 2 only after T2 finishes');
    } finally {
      ghGate1.resolve({});
      run2.resolve({ status: 'success', output: 'cleanup' });
      await flush();
      restore();
    }
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// Round 12 Red-First Regression Specs (R11-M3, R11-M4)
// ---------------------------------------------------------------------------------------------------------------------

describe('Round 12 R11-M3: AbortSignal / isAborted propagation into setupArgoCDMCP & ws-client pre-CLI abort', () => {
  it('R11-M3: credentials.setupArgoCDMCP aborted right after session fetch resolves does NOT write Claude or Agy MCP configs', async (t) => {
    const savedArgocdServer = process.env.ARGOCD_SERVER;
    const originalFetch = global.fetch;
    const cliSetupId = resolveMod('cli-setup.js');
    const credId = resolveMod('credentials.js');
    const savedCliSetupCache = require.cache[cliSetupId];
    const savedCredCache = require.cache[credId];

    const claudeWrites = [];
    const agyWrites = [];
    delete require.cache[cliSetupId];
    delete require.cache[credId];
    require.cache[cliSetupId] = {
      id: cliSetupId,
      filename: cliSetupId,
      loaded: true,
      exports: {
        resolveCommand: (cmd) => cmd,
        writeClaudeMcpServer: (name, cfg) => claudeWrites.push({ name, cfg }),
        writeAgyMcpServer: (name, cfg) => agyWrites.push({ name, cfg }),
        removeClaudeMcpServer: () => {},
        removeAgyMcpServer: () => {},
      },
      children: [],
      paths: [],
    };

    const origExistsSync = fs.existsSync;
    const origReadFileSync = fs.readFileSync;
    t.mock.method(fs, 'existsSync', (p) => (p === '/secrets/argocd/auth-token' ? true : origExistsSync(p)));
    t.mock.method(fs, 'readFileSync', (p, enc) => (p === '/secrets/argocd/auth-token' ? 'argo-secret' : origReadFileSync(p, enc)));

    try {
      process.env.ARGOCD_SERVER = 'argocd.test';
      const credentials = require(credId);

      // 1. Aborted right after session fetch resolves -> MUST NOT write MCP configs
      const ac = new AbortController();
      let aborted = false;
      global.fetch = async () => ({
        ok: true,
        status: 200,
        json: async () => {
          ac.abort();
          aborted = true;
          return { token: 'jwt-should-not-write' };
        },
      });
      await credentials.setupArgoCDMCP('developer', { signal: ac.signal, isAborted: () => aborted });
      assert.equal(claudeWrites.length, 0, 'R11-M3: aborted setupArgoCDMCP must NOT call writeClaudeMcpServer');
      assert.equal(agyWrites.length, 0, 'R11-M3: aborted setupArgoCDMCP must NOT call writeAgyMcpServer');

      // 2. Positive control: non-aborted setupArgoCDMCP writes both configs
      const acOk = new AbortController();
      global.fetch = async () => ({
        ok: true,
        status: 200,
        json: async () => ({ token: 'jwt-valid' }),
      });
      await credentials.setupArgoCDMCP('developer', { signal: acOk.signal, isAborted: () => false });
      assert.equal(claudeWrites.length, 1, 'positive control: non-aborted setupArgoCDMCP writes Claude MCP');
      assert.equal(agyWrites.length, 1, 'positive control: non-aborted setupArgoCDMCP writes Agy MCP');
    } finally {
      global.fetch = originalFetch;
      if (savedArgocdServer === undefined) delete process.env.ARGOCD_SERVER;
      else process.env.ARGOCD_SERVER = savedArgocdServer;
      delete require.cache[credId];
      if (savedCredCache) require.cache[credId] = savedCredCache;
      if (savedCliSetupCache) require.cache[cliSetupId] = savedCliSetupCache;
      else delete require.cache[cliSetupId];
    }
  });

  it('R11-M3: ws-client passes { signal, isAborted } into setupArgoCDMCP & ensureEventDocument and aborts signal immediately on disconnect and pre-CLI cancel', async (t) => {
    wsHarness(t);
    const argoGate1 = deferred();
    const docGate2 = deferred();
    let argoOpts1 = null;
    let docOpts2 = null;
    let argoAbortFired = false;
    let docAbortFired = false;

    const { mod, sockets, restore } = freshClient({
      credentials: {
        setupArgoCDMCP: async (_role, opts) => {
          if (!argoOpts1) {
            argoOpts1 = opts;
            if (opts?.signal) opts.signal.addEventListener('abort', () => { argoAbortFired = true; });
            return argoGate1.promise;
          }
        },
      },
      ensureEventDocument: async (_workDir, _eventId, _token, opts) => {
        if (!docOpts2) {
          docOpts2 = opts;
          if (opts?.signal) opts.signal.addEventListener('abort', () => { docAbortFired = true; });
          return docGate2.promise;
        }
      },
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      const ws1 = sockets[0];
      openSocket(ws1);
      await deliverServerFrame(ws1, { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      // 1. T1 pauses inside setupArgoCDMCP -> disconnect triggers immediate abort signal
      await deliverServerFrame(ws1, makeMsg({ task_id: 'T1', event_id: 'evt-1', prompt: 'run T1' }));
      assert.ok(argoOpts1 && argoOpts1.signal && typeof argoOpts1.isAborted === 'function', 'R11-M3: setupArgoCDMCP must receive { signal, isAborted }');
      assert.equal(argoOpts1.signal.aborted, false);
      assert.equal(argoOpts1.isAborted(), false);

      failSocket(ws1, new Error('ws1 drop'));
      dropSocket(ws1, 1006, 'dropped');
      assert.equal(argoOpts1.signal.aborted, true, 'R11-M3: cleanupActiveTask must immediately abort setupArgoCDMCP signal');
      assert.equal(argoAbortFired, true, 'R11-M3: abort event must fire immediately on cleanupActiveTask');
      assert.equal(argoOpts1.isAborted(), true);

      // Reconnect -> ws2
      t.mock.timers.tick(1000);
      const ws2 = sockets[1];
      openSocket(ws2);
      await deliverServerFrame(ws2, { type: 'register_ack', agent_id: 'dev-2', reconnect_token: 'reconn-2' });

      // 2. T2 pauses inside ensureEventDocument -> pre-CLI cancel triggers immediate abort signal
      await deliverServerFrame(ws2, makeMsg({ task_id: 'T2', event_id: 'evt-2', prompt: 'run T2' }));
      assert.ok(docOpts2 && docOpts2.signal && typeof docOpts2.isAborted === 'function', 'R11-M3: ensureEventDocument must receive { signal, isAborted }');
      assert.equal(docOpts2.signal.aborted, false);
      assert.equal(docOpts2.isAborted(), false);

      await deliverServerFrame(ws2, { type: 'cancel', task_id: 'T2' });
      assert.equal(docOpts2.signal.aborted, true, 'R11-M3: pre-CLI handleCancel must immediately abort ensureEventDocument signal');
      assert.equal(docAbortFired, true, 'R11-M3: abort event must fire immediately on pre-CLI handleCancel');
      assert.equal(docOpts2.isAborted(), true);
    } finally {
      argoGate1.resolve();
      docGate2.resolve();
      await flush();
      restore();
    }
  });
});

describe('Round 12 R11-M4: post-setCurrentTask cancel/disconnect during 429 retry backoff releases _activeTasks immediately', () => {
  it('R11-M4: cancel while T1 is blocked in 429 retry backoff sleep wakes immediately and releases _activeTasks === 0 so immediate T2 runs without busy', async (t) => {
    wsHarness(t);
    const restoreCalls = [];
    const { mod, state, calls, sockets, restore } = freshClient({
      env: { TASK_TIMEOUT_IMPLEMENT: '600' },
      cliSetup: {
        restoreAllSkills: () => { restoreCalls.push(state.getCurrentTask()?.taskId || 'none'); },
      },
      executeCLIStreaming: async (_wsProxy, eventId) => (
        eventId === 'evt-1'
          ? { status: 'failed', stderr: '429 Too Many Requests', stdout: '' }
          : { status: 'success', output: `done-${eventId}` }
      ),
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      const ws = sockets[0];
      openSocket(ws);
      await deliverServerFrame(ws, { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      // T1 runs attempt 0 -> 429 -> enters 60s retry backoff sleep (child === null)
      await deliverServerFrame(ws, makeMsg({ task_id: 'T1', event_id: 'evt-1', task_token: 'tt-1', prompt: 'run T1' }));
      assert.equal(calls.execute.length, 1);
      assert.ok(ws.sent.some((m) => m.type === 'progress' && m.task_id === 'T1' && /Rate limited \(429\)/.test(m.message)));
      assert.equal(state.getCurrentTask()?.taskId, 'T1');
      assert.equal(state.getCurrentTask()?.child, null);

      // Cancel T1 WITHOUT advancing the 60s 429 timer
      await deliverServerFrame(ws, { type: 'cancel', task_id: 'T1' });
      assert.equal(resultsOf(ws).filter((m) => m.task_id === 'T1' && m.source === 'cancel').length, 1);
      assert.equal(state.getCurrentTask(), null);

      // Immediate follow-up T2 arrives BEFORE the 60s 429 sleep duration would have elapsed
      await deliverServerFrame(ws, makeMsg({ task_id: 'T2', event_id: 'evt-2', task_token: 'tt-2', prompt: 'run T2' }));
      assert.equal(
        ws.sent.filter((m) => m.type === 'busy' && m.task_id === 'T2').length,
        0,
        'R11-M4: cancel during 429 backoff sleep must release _activeTasks immediately so T2 is NOT rejected as busy',
      );
      assert.equal(calls.execute.length, 2, 'R11-M4: immediate T2 must execute CLI cleanly');
      assert.equal(resultsOf(ws).filter((m) => m.task_id === 'T2' && m.status === 'success').length, 1);

      // Advancing past the old 60s 429 timer must NOT trigger any retry or restoreAllSkills from cancelled T1
      const restoreCountAfterT2 = restoreCalls.length;
      t.mock.timers.tick(120000);
      await flush();
      assert.equal(calls.execute.length, 2, 'R11-M4: cancelled T1 must NOT retry after 429 sleep window');
      assert.equal(restoreCalls.length, restoreCountAfterT2, 'R11-M4: cancelled T1 must NOT call restoreAllSkills late');
    } finally {
      t.mock.timers.tick(120000);
      await flush();
      restore();
    }
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// Round 13 Red-First Regression Specs (R12-H1, R12-M1, R12-L1, R12-M3)
// ---------------------------------------------------------------------------------------------------------------------

describe('Round 13 R12-H1: ws-client threads { signal, isAborted } into real executeCLIStreaming during withTaskStorage', () => {
  it('R12-H1: ws-client passes { signal, isAborted } to real executeCLIStreaming; cancel during T1 withTaskStorage lets T2 run without T1 spawning orphan or overwriting T2', async (t) => {
    wsHarness(t);
    const cp = require('child_process');
    const tmpHome = fs.mkdtempSync(path.join(os.tmpdir(), 'ws-r12h1-home-'));
    const workDir = fs.mkdtempSync(path.join(os.tmpdir(), 'ws-r12h1-work-'));
    fs.mkdirSync(path.join(tmpHome, '.gemini'), { recursive: true });
    fs.mkdirSync(path.join(workDir, 'results'), { recursive: true });

    const srId = resolveMod('storage-recycler.js');
    const savedSrCache = require.cache[srId];
    const realSr = require(srId);
    const storageGate1 = deferred();
    let storageCalls = 0;

    const capturedOpts = [];
    const spawnCalls = [];
    const child2 = new EventEmitter();
    child2.stdout = new EventEmitter();
    child2.stderr = new EventEmitter();

    t.mock.method(os, 'homedir', () => tmpHome);
    t.mock.method(cp, 'spawn', (_cmd, args) => {
      spawnCalls.push(args);
      if (spawnCalls.length === 1) return child2;
      const orphan = new EventEmitter();
      orphan.stdout = new EventEmitter();
      orphan.stderr = new EventEmitter();
      setImmediate(() => orphan.emit('close', 0, null));
      return orphan;
    });

    const savedEnv = { HOME: process.env.HOME, AGENT_CLI: process.env.AGENT_CLI, STORAGE_PRETASK_TIMEOUT_MS: process.env.STORAGE_PRETASK_TIMEOUT_MS };
    process.env.HOME = tmpHome;
    process.env.AGENT_CLI = 'agy';
    process.env.STORAGE_PRETASK_TIMEOUT_MS = '5000';

    const { state, sockets, restore } = freshClient({
      env: { AGENT_CLI: 'agy', STORAGE_PRETASK_TIMEOUT_MS: '5000' },
    });

    // Replace stubbed cli-executor with REAL cli-executor wrapped to spy on options, backed by stubbed storage-recycler
    const wsClientId = resolveMod('ws-client.js');
    const cliExecId = resolveMod('cli-executor.js');
    delete require.cache[wsClientId];
    delete require.cache[cliExecId];
    require.cache[srId] = {
      id: srId,
      filename: srId,
      loaded: true,
      exports: {
        ...realSr,
        checkAndRecycleStorage: async () => (++storageCalls === 1 ? storageGate1.promise : undefined),
      },
      children: [],
      paths: [],
    };
    const realCliExec = require(cliExecId);
    require.cache[cliExecId] = {
      id: cliExecId,
      filename: cliExecId,
      loaded: true,
      exports: {
        ...realCliExec,
        executeCLIStreaming: (wsProxy, eventId, prompt, opts) => {
          capturedOpts.push({ eventId, opts });
          return realCliExec.executeCLIStreaming(wsProxy, eventId, prompt, opts);
        },
      },
      children: [],
      paths: [],
    };
    const modReal = require(wsClientId);

    try {
      modReal.startWSClient('ws://brain.local/agent/ws');
      const ws = sockets[0];
      openSocket(ws);
      await deliverServerFrame(ws, { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      // T1 starts and pauses inside real executeCLIStreaming -> withTaskStorage -> checkAndRecycleStorage
      await deliverServerFrame(ws, makeMsg({ task_id: 'T1', event_id: 'evt-1', cwd: workDir, prompt: 'run T1' }));
      assert.equal(capturedOpts.length, 1);
      assert.ok(
        capturedOpts[0].opts?.signal && typeof capturedOpts[0].opts?.isAborted === 'function',
        'R12-H1: ws-client must pass { signal, isAborted } into executeCLIStreaming',
      );
      assert.equal(spawnCalls.length, 0, 'precondition: T1 has not spawned yet (waiting in withTaskStorage)');

      // Cancel T1 while child === null in withTaskStorage -> frees slot immediately
      await deliverServerFrame(ws, { type: 'cancel', task_id: 'T1' });
      assert.equal(resultsOf(ws).filter((m) => m.task_id === 'T1' && m.source === 'cancel').length, 1);

      // T2 starts immediately and spawns its CLI
      await deliverServerFrame(ws, makeMsg({ task_id: 'T2', event_id: 'evt-2', cwd: workDir, prompt: 'run T2' }));
      assert.equal(ws.sent.filter((m) => m.type === 'busy' && m.task_id === 'T2').length, 0);
      assert.equal(spawnCalls.length, 1, 'T2 must spawn its CLI');
      assert.equal(state.getCurrentTask()?.taskId, 'T2');

      // Now T1's storage check resolves while T2 is actively running
      storageGate1.resolve();
      await flush();

      assert.equal(spawnCalls.length, 1, 'R12-H1: aborted T1 waking from withTaskStorage must NOT spawn orphan CLI');
      assert.equal(state.getCurrentTask()?.taskId, 'T2', 'R12-H1: aborted T1 must NOT overwrite T2 currentTask');

      // Complete T2's CLI -> T2 result must be delivered cleanly
      child2.stdout.emit('data', Buffer.from('{"ok":true}\n'));
      child2.emit('close', 0, null);
      await flush();
      const t2Results = resultsOf(ws).filter((m) => m.task_id === 'T2');
      assert.equal(t2Results.length, 1, 'R12-H1: T2 result must NOT be dropped');
      assert.equal(t2Results[0].status, 'success');
    } finally {
      storageGate1.resolve();
      await flush();
      child2.emit('close', 0, null);
      await flush();
      t.mock.timers.tick(120000);
      await flush();
      delete require.cache[cliExecId];
      if (savedSrCache) require.cache[srId] = savedSrCache;
      else delete require.cache[srId];
      restore();
      for (const [k, v] of Object.entries(savedEnv)) {
        if (v === undefined) delete process.env[k]; else process.env[k] = v;
      }
      fs.rmSync(tmpHome, { recursive: true, force: true });
      fs.rmSync(workDir, { recursive: true, force: true });
    }
  });
});

describe('Round 13 R12-M1 & R12-L1: stale task.child cleared across 429 retry, attempt 0 cancel progress, and 429 disconnect', () => {
  it('R12-M1(a): real-style cur.child mutated during attempt 0 (429 failure) is cleared before attempt 1 sleep so cancel releases _activeTasks immediately for T2', async (t) => {
    wsHarness(t);
    const { mod, state, calls, sockets, restore } = freshClient({
      env: { TASK_TIMEOUT_IMPLEMENT: '600' },
      executeCLIStreaming: async (_wsProxy, eventId) => {
        if (eventId === 'evt-1') {
          // Simulate real cli-executor.js:772 assigning cur.child before attempt 0 exits 429
          state.getCurrentTask().child = { exitCode: 1, signalCode: null, kill: () => {} };
          return { status: 'failed', stderr: '429 Too Many Requests', stdout: '' };
        }
        return { status: 'success', output: `done-${eventId}` };
      },
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      const ws = sockets[0];
      openSocket(ws);
      await deliverServerFrame(ws, { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      // T1 runs attempt 0 -> sets cur.child -> 429 -> enters attempt 1 backoff sleep
      await deliverServerFrame(ws, makeMsg({ task_id: 'T1', event_id: 'evt-1', task_token: 'tt-1', prompt: 'run T1' }));
      assert.equal(calls.execute.length, 1);
      assert.ok(ws.sent.some((m) => m.type === 'progress' && m.task_id === 'T1' && /Rate limited \(429\)/.test(m.message)));
      assert.equal(state.getCurrentTask()?.child, null, 'R12-M1(a): cur.child must be cleared after attempt 0 resolves');

      // Cancel T1 during attempt 1 backoff sleep -> must release _activeTasks immediately
      await deliverServerFrame(ws, { type: 'cancel', task_id: 'T1' });
      assert.equal(resultsOf(ws).filter((m) => m.task_id === 'T1' && m.source === 'cancel').length, 1);

      // Immediate T2 must NOT fail with busy
      await deliverServerFrame(ws, makeMsg({ task_id: 'T2', event_id: 'evt-2', task_token: 'tt-2', prompt: 'run T2' }));
      assert.equal(
        ws.sent.filter((m) => m.type === 'busy' && m.task_id === 'T2').length,
        0,
        'R12-M1(a): cancel during 429 sleep after cur.child was set in attempt 0 must release _activeTasks immediately for T2',
      );
      assert.equal(calls.execute.length, 2);
      assert.equal(resultsOf(ws).filter((m) => m.task_id === 'T2' && m.status === 'success').length, 1);
    } finally {
      t.mock.timers.tick(120000);
      await flush();
      restore();
    }
  });

  it('R12-M1(b): cancel during attempt 0 execution whose result has 429 in stderr must NOT emit stale Rate limited progress frame', async (t) => {
    wsHarness(t);
    const attempt0 = deferred();
    const { mod, state, calls, sockets, restore } = freshClient({
      env: { TASK_TIMEOUT_IMPLEMENT: '600' },
      executeCLIStreaming: async () => {
        const fakeChild = new EventEmitter();
        fakeChild.exitCode = null;
        fakeChild.signalCode = null;
        fakeChild.kill = () => {};
        state.getCurrentTask().child = fakeChild;
        return attempt0.promise;
      },
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      const ws = sockets[0];
      openSocket(ws);
      await deliverServerFrame(ws, { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      // T1 starts and pauses inside attempt 0 executeCLIStreaming
      await deliverServerFrame(ws, makeMsg({ task_id: 'T1', event_id: 'evt-1', task_token: 'tt-1', prompt: 'run T1' }));
      assert.equal(calls.execute.length, 1);

      // Brain cancels T1 while attempt 0 is still running
      await deliverServerFrame(ws, { type: 'cancel', task_id: 'T1' });
      assert.equal(resultsOf(ws).filter((m) => m.task_id === 'T1' && m.source === 'cancel').length, 1);

      // Attempt 0 exits with 429 in stderr -> must NOT emit stale "Rate limited (429). Retrying..." progress
      attempt0.resolve({ status: 'failed', stderr: '429 Too Many Requests', stdout: '' });
      await flush();

      const retryProgress = ws.sent.filter((m) => m.type === 'progress' && m.task_id === 'T1' && /Rate limited \(429\)/.test(m.message));
      assert.equal(
        retryProgress.length,
        0,
        'R12-M1(b): cancelled attempt 0 exiting with 429 must NOT emit stale Rate limited progress frame',
      );
      assert.equal(calls.execute.length, 1, 'cancelled attempt 0 must not retry');
    } finally {
      attempt0.resolve({ status: 'failed', stderr: '', stdout: '' });
      t.mock.timers.tick(120000);
      await flush();
      restore();
    }
  });

  it('R12-L1: WS disconnect during 429 backoff sleep releases _activeTasks === 0 so reconnected ws2 runs T2 immediately', async (t) => {
    wsHarness(t);
    const { mod, state, calls, sockets, restore } = freshClient({
      env: { TASK_TIMEOUT_IMPLEMENT: '600' },
      executeCLIStreaming: async (_wsProxy, eventId) => {
        if (eventId === 'evt-1') {
          state.getCurrentTask().child = { exitCode: 1, signalCode: null, kill: () => {} };
          return { status: 'failed', stderr: '429 Too Many Requests', stdout: '' };
        }
        return { status: 'success', output: `done-${eventId}` };
      },
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      const ws1 = sockets[0];
      openSocket(ws1);
      await deliverServerFrame(ws1, { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      await deliverServerFrame(ws1, makeMsg({ task_id: 'T1', event_id: 'evt-1', task_token: 'tt-1', prompt: 'run T1' }));
      assert.equal(calls.execute.length, 1);

      // ws1 disconnects during 429 backoff sleep; reconnect -> ws2 opens
      failSocket(ws1, new Error('ws1 drop during 429 sleep'));
      dropSocket(ws1, 1006, 'dropped');
      t.mock.timers.tick(1000);
      const ws2 = sockets[1];
      openSocket(ws2);
      await deliverServerFrame(ws2, { type: 'register_ack', agent_id: 'dev-2', reconnect_token: 'reconn-2' });

      // Immediate T2 on ws2 must NOT be rejected as busy
      await deliverServerFrame(ws2, makeMsg({ task_id: 'T2', event_id: 'evt-2', task_token: 'tt-2', prompt: 'run T2' }));
      assert.equal(
        ws2.sent.filter((m) => m.type === 'busy' && m.task_id === 'T2').length,
        0,
        'R12-L1: WS disconnect during 429 backoff sleep must release _activeTasks immediately for ws2 T2',
      );
      assert.equal(calls.execute.length, 2);
      assert.equal(resultsOf(ws2).filter((m) => m.task_id === 'T2' && m.status === 'success').length, 1);
    } finally {
      t.mock.timers.tick(120000);
      await flush();
      restore();
    }
  });
});

describe('Round 13 R12-M3: AbortSignal / isAborted propagation into setupGoogleAuthForAgy & setupCLILogins', () => {
  it('R12-M3: setupGoogleAuthForAgy aborted right after OAuth fetch resolves does NOT write token, oauth_creds.json, or settings.json', async (t) => {
    const crypto = require('crypto');
    const tmpHome = fs.mkdtempSync(path.join(os.tmpdir(), 'r12m3-home-'));
    const saPath = path.join(tmpHome, 'sa.json');
    const { privateKey } = crypto.generateKeyPairSync('rsa', { modulusLength: 2048 });
    fs.writeFileSync(saPath, JSON.stringify({
      client_email: 'sa@test.iam.gserviceaccount.com',
      private_key: privateKey.export({ type: 'pkcs8', format: 'pem' }),
      token_uri: 'https://oauth2.test/token',
      project_id: 'proj-test',
    }));

    const origHome = process.env.HOME;
    const origFetch = global.fetch;
    const credId = resolveMod('credentials.js');
    const savedCredCache = require.cache[credId];
    delete require.cache[credId];
    t.mock.method(os, 'homedir', () => tmpHome);
    process.env.HOME = tmpHome;

    try {
      const credentials = require(credId);
      const tokenPath = path.join(tmpHome, '.gemini', 'antigravity-cli', 'antigravity-oauth-token');
      const oauthCredsPath = path.join(tmpHome, '.gemini', 'oauth_creds.json');
      const settingsPath = path.join(tmpHome, '.gemini', 'antigravity-cli', 'settings.json');

      // 1. Aborted right after OAuth fetch resolves -> MUST NOT write any credential/settings files
      const ac = new AbortController();
      let aborted = false;
      global.fetch = async () => ({
        ok: true,
        status: 200,
        json: async () => {
          ac.abort();
          aborted = true;
          return { access_token: 'aborted-oauth-token', expires_in: 3600 };
        },
      });
      const okAborted = await credentials.setupGoogleAuthForAgy({
        saPath,
        force: true,
        signal: ac.signal,
        isAborted: () => aborted,
      });
      assert.equal(okAborted, false, 'R12-M3: aborted setupGoogleAuthForAgy must return false');
      assert.equal(fs.existsSync(tokenPath), false, 'R12-M3: aborted setupGoogleAuthForAgy must NOT write antigravity-oauth-token');
      assert.equal(fs.existsSync(oauthCredsPath), false, 'R12-M3: aborted setupGoogleAuthForAgy must NOT write oauth_creds.json');
      assert.equal(fs.existsSync(settingsPath), false, 'R12-M3: aborted setupGoogleAuthForAgy must NOT write settings.json');

      // 2. Positive control: non-aborted writes all 3 files
      const acOk = new AbortController();
      global.fetch = async () => ({
        ok: true,
        status: 200,
        json: async () => ({ access_token: 'valid-oauth-token', expires_in: 3600 }),
      });
      const okValid = await credentials.setupGoogleAuthForAgy({
        saPath,
        force: true,
        signal: acOk.signal,
        isAborted: () => false,
      });
      assert.equal(okValid, true);
      assert.equal(fs.existsSync(tokenPath), true);
      assert.equal(fs.existsSync(oauthCredsPath), true);
      assert.equal(fs.existsSync(settingsPath), true);
    } finally {
      global.fetch = origFetch;
      if (origHome === undefined) delete process.env.HOME;
      else process.env.HOME = origHome;
      delete require.cache[credId];
      if (savedCredCache) require.cache[credId] = savedCredCache;
      fs.rmSync(tmpHome, { recursive: true, force: true });
    }
  });

  it('R12-M3: ws-client runTask passes { signal, isAborted } into setupCLILogins & setupGoogleAuthForAgy and aborts on disconnect/cancel', async (t) => {
    wsHarness(t);
    const cliLoginGate = deferred();
    const gAuthGate = deferred();
    let cliLoginOpts = null;
    let gAuthOpts = null;

    const { mod, sockets, restore } = freshClient({
      credentials: {
        hasGoogleServiceAccount: () => true,
        setupCLILogins: async (opts) => {
          if (!cliLoginOpts) {
            cliLoginOpts = opts;
            return cliLoginGate.promise;
          }
        },
        setupGoogleAuthForAgy: async (opts) => {
          if (!gAuthOpts) {
            gAuthOpts = opts;
            return gAuthGate.promise;
          }
        },
      },
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      const ws1 = sockets[0];
      openSocket(ws1);
      await deliverServerFrame(ws1, { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      // 1. T1 pauses inside setupCLILogins -> verify opts passed & aborted on disconnect
      await deliverServerFrame(ws1, makeMsg({ task_id: 'T1', event_id: 'evt-1', prompt: 'run T1' }));
      assert.ok(cliLoginOpts && cliLoginOpts.signal && typeof cliLoginOpts.isAborted === 'function', 'R12-M3: setupCLILogins must receive { signal, isAborted }');
      assert.equal(cliLoginOpts.signal.aborted, false);
      failSocket(ws1, new Error('ws1 drop'));
      dropSocket(ws1, 1006, 'dropped');
      assert.equal(cliLoginOpts.signal.aborted, true, 'R12-M3: disconnect must immediately abort setupCLILogins signal');

      t.mock.timers.tick(1000);
      const ws2 = sockets[1];
      openSocket(ws2);
      await deliverServerFrame(ws2, { type: 'register_ack', agent_id: 'dev-2', reconnect_token: 'reconn-2' });

      // 2. T2 pauses inside setupGoogleAuthForAgy -> verify opts passed & aborted on pre-CLI cancel
      await deliverServerFrame(ws2, makeMsg({ task_id: 'T2', event_id: 'evt-2', prompt: 'run T2' }));
      assert.ok(gAuthOpts && gAuthOpts.signal && typeof gAuthOpts.isAborted === 'function', 'R12-M3: setupGoogleAuthForAgy must receive { signal, isAborted }');
      assert.equal(gAuthOpts.signal.aborted, false);
      await deliverServerFrame(ws2, { type: 'cancel', task_id: 'T2' });
      assert.equal(gAuthOpts.signal.aborted, true, 'R12-M3: pre-CLI cancel must immediately abort setupGoogleAuthForAgy signal');
    } finally {
      cliLoginGate.resolve();
      gAuthGate.resolve();
      await flush();
      restore();
    }
  });
});
