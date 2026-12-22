// gemini-sidecar/tests/test_ws_client.js
// @ai-rules:
// 1. [Constraint]: ws-client.js reads config (EVENT_ID/EPHEMERAL/IDLE_TIMEOUT_MS/AGENT_ROLE/MAX_TASK_WALL_MS) at load time -- every test loads it via
//    freshClient() with the env it needs, and restores env + require.cache in `finally`. Never rely on ambient env.
// 2. [Pattern]: Heavy collaborators (cli-executor, credentials, cli-setup, event-transport, catalog-skills) are replaced through require.cache;
//    config, state and ws-utils stay REAL so timer/ownership logic is exercised against the true shared state.
// 3. [Pattern]: Timers use node:test mock timers (setTimeout only). Promise continuations still run, so `flush()` (setImmediate, unmocked) is used
//    between steps. Never tick with a real sleep.
// 4. [Gotcha]: signalIdleExit() writes a sentinel under /data/workspace (shared squad dir) and the idle callback calls process.exit --
//    both are mocked in every test that can reach them. A test must never touch the real sentinel dir or exit the runner.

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

const IDLE_MS = 1000;
const TASK_TIMEOUT_SEC = 10;
const GRACE_MS = 15000; // BACKSTOP_GRACE_MS
const BACKSTOP_MS = TASK_TIMEOUT_SEC * 1000 + GRACE_MS;

const flush = async () => { for (let i = 0; i < 5; i++) await new Promise((r) => setImmediate(r)); };

function deferred() {
  let resolve; let reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

function makeWs() {
  return { readyState: 1, sent: [], send(raw) { this.sent.push(JSON.parse(raw)); } };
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

/**
 * Loads ws-client with stubbed collaborators and an isolated env.
 * `executeCLIStreaming` receives (wsProxy, eventId, prompt, opts) exactly like the real one.
 */
function freshClient({ env = {}, executeCLIStreaming, ensureEventDocument, fakeWs = false } = {}) {
  const fullEnv = {
    EVENT_ID: undefined, AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: String(IDLE_MS),
    TASK_TIMEOUT_IMPLEMENT: String(TASK_TIMEOUT_SEC), TASK_TIMEOUT_DEFAULT: undefined,
    TIMEOUT_MS: undefined, MAX_TASK_WALL_MS: undefined, ...env,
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
    const wsDriver = createFakeWsDriver();
    sockets = wsDriver.sockets;
    require.cache[wsId] = { id: wsId, filename: wsId, loaded: true, exports: wsDriver.FakeWebSocket, children: [], paths: [] };
  }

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
  const config = require(resolveMod('config.js'));
  const restore = () => {
    state.clearCurrentTask();
    for (const [k, v] of Object.entries(saved)) {
      if (v === undefined) delete process.env[k]; else process.env[k] = v;
    }
    clearCache();
    if (fakeWs) {
      if (savedWsCache) require.cache[wsId] = savedWsCache;
      else delete require.cache[wsId];
    }
  };
  return { mod, state, config, calls, sockets, restore };
}

/** Common per-test harness: mock timers, silenced logs, neutralised process.exit + idle sentinel write. */
function harness(t) {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  t.mock.method(console, 'log', () => {});
  t.mock.method(console, 'warn', () => {});
  const exit = t.mock.method(process, 'exit', () => {});
  const writes = t.mock.method(fs, 'writeFileSync', () => {});
  return { exit, writes };
}

const errorsOf = (ws) => ws.sent.filter((m) => m.type === 'error');
const resultsOf = (ws) => ws.sent.filter((m) => m.type === 'result');

describe('computeBackstopMs', () => {
  it('is the inactivity window plus the grace buffer, and the grace exceeds the watchdog SIGTERM->SIGKILL escalation (10s)', () => {
    const { mod, restore } = freshClient();
    try {
      assert.equal(mod.BACKSTOP_GRACE_MS, GRACE_MS);
      assert.ok(mod.BACKSTOP_GRACE_MS > 10000, 'grace must outlast the watchdog kill escalation');
      assert.equal(mod.computeBackstopMs(10), 10000 + GRACE_MS);
      assert.equal(mod.computeBackstopMs(600), 600000 + GRACE_MS);
    } finally { restore(); }
  });

  it('caps at MAX_TASK_WALL_MS + grace so the backstop never outlives the hard wall-clock ceiling', () => {
    const { mod, config, restore } = freshClient({ env: { MAX_TASK_WALL_MS: '60000' } });
    try {
      assert.equal(config.MAX_TASK_WALL_MS, 60000);
      assert.equal(mod.computeBackstopMs(59), 59000 + GRACE_MS);
      assert.equal(mod.computeBackstopMs(3600), 60000 + GRACE_MS, 'window beyond the wall ceiling must be capped');
    } finally { restore(); }
  });

  it('never returns 0/NaN for a missing or invalid window (floors the window at 1s)', () => {
    const { mod, restore } = freshClient();
    try {
      for (const bad of [0, -5, NaN, undefined, null, 'abc']) {
        assert.equal(mod.computeBackstopMs(bad), 1000 + GRACE_MS, `input ${String(bad)}`);
      }
    } finally { restore(); }
  });
});

describe('ws-client ephemeral idle timer', () => {
  it('is suppressed for the whole task (setup + CLI run) and re-armed in finally once the task ends', async (t) => {
    const { exit, writes } = harness(t);
    const run = deferred();
    const { mod, restore } = freshClient({ env: { EVENT_ID: 'evt-1' }, executeCLIStreaming: () => run.promise });
    try {
      const ws = makeWs();
      mod.resetIdleTimer(); // idle timer armed before the task arrives
      t.mock.timers.tick(IDLE_MS / 2);

      const task = mod.handleTask(ws, makeMsg({ event_id: 'evt-1' }));
      await flush();

      // Task is in flight far longer than IDLE_TIMEOUT_MS (but below the backstop): the agent must NOT exit.
      t.mock.timers.tick(IDLE_MS * 5);
      assert.equal(exit.mock.callCount(), 0, 'ephemeral agent exited while a task was running');

      run.resolve({ status: 'success', output: 'done' });
      await task;
      assert.equal(resultsOf(ws).length, 1);

      // Re-armed in finally: exits only after a FULL idle window counted from task end.
      t.mock.timers.tick(IDLE_MS - 1);
      assert.equal(exit.mock.callCount(), 0, 'idle timer fired before a full window elapsed after the task');
      t.mock.timers.tick(1);
      assert.equal(exit.mock.callCount(), 1);
      assert.deepEqual(exit.mock.calls[0].arguments, [0]);
      // The sentinel write was intercepted (never touches the real shared dir) and targets this role.
      assert.ok(writes.mock.calls.some((c) => String(c.arguments[0]).endsWith('.idle-developer')));
    } finally { restore(); }
  });

  it('re-arms in finally even when task handling rejects (setup failure before the CLI run)', async (t) => {
    const { exit } = harness(t);
    const { mod, restore } = freshClient({
      env: { EVENT_ID: 'evt-1' },
      ensureEventDocument: async () => { throw new Error('event doc fetch exploded'); },
    });
    try {
      mod.resetIdleTimer();
      await assert.rejects(mod.handleTask(makeWs(), makeMsg({ event_id: 'evt-1' })), /event doc fetch exploded/);
      t.mock.timers.tick(IDLE_MS - 1);
      assert.equal(exit.mock.callCount(), 0);
      t.mock.timers.tick(1);
      assert.equal(exit.mock.callCount(), 1, 'idle timer was not re-armed after a rejected task');
    } finally { restore(); }
  });

  it('timer callback refuses to exit mid-task: it re-arms instead (never process.exit while a task is active)', async (t) => {
    const { exit } = harness(t);
    const run = deferred();
    const { mod, restore } = freshClient({ env: { EVENT_ID: 'evt-1' }, executeCLIStreaming: () => run.promise });
    try {
      const ws = makeWs();
      const task = mod.handleTask(ws, makeMsg({ event_id: 'evt-1' }));
      await flush();

      mod.resetIdleTimer(); // something re-arms the timer mid-task
      t.mock.timers.tick(IDLE_MS);
      t.mock.timers.tick(IDLE_MS);
      assert.equal(exit.mock.callCount(), 0, 'idle callback exited the process during an active task');

      run.resolve({ status: 'success', output: 'done' });
      await task;
      t.mock.timers.tick(IDLE_MS);
      assert.equal(exit.mock.callCount(), 1, 'exit must resume once the task is over');
    } finally { restore(); }
  });

  it('is ref-counted: a busy-rejected second task does not re-arm the timer while the first is still running', async (t) => {
    const { exit } = harness(t);
    const run = deferred();
    const { mod, restore } = freshClient({ env: { EVENT_ID: 'evt-1' }, executeCLIStreaming: () => run.promise });
    try {
      const wsA = makeWs();
      const wsB = makeWs();
      const taskA = mod.handleTask(wsA, makeMsg({ task_id: 'A', event_id: 'evt-1' }));
      await flush();

      await mod.handleTask(wsB, makeMsg({ task_id: 'B', event_id: 'evt-1' })); // rejected: agent busy
      assert.equal(wsB.sent.filter((m) => m.type === 'busy').length, 1);

      t.mock.timers.tick(IDLE_MS * 5);
      assert.equal(exit.mock.callCount(), 0, "rejected task B's finally re-armed the idle timer under running task A");

      run.resolve({ status: 'success', output: 'done' });
      await taskA;
      t.mock.timers.tick(IDLE_MS);
      assert.equal(exit.mock.callCount(), 1);
    } finally { restore(); }
  });

  it('is a no-op for non-ephemeral (persistent) sidecars: no idle exit is ever armed', async (t) => {
    const { exit } = harness(t);
    const { mod, restore } = freshClient({ env: { EVENT_ID: undefined } });
    try {
      mod.resetIdleTimer();
      await mod.handleTask(makeWs(), makeMsg());
      t.mock.timers.tick(IDLE_MS * 100);
      assert.equal(exit.mock.callCount(), 0);
    } finally { restore(); }
  });
});

describe('ws-client per-task backstop timer', () => {
  it('fires only after window + grace (not at the bare window), kills the child, reports a retryable error, clears the task', async (t) => {
    harness(t);
    const run = deferred();
    const killed = [];
    const { mod, state, restore } = freshClient({ executeCLIStreaming: () => run.promise });
    try {
      const ws = makeWs();
      const task = mod.handleTask(ws, makeMsg());
      await flush();
      const child = new EventEmitter();
      Object.assign(child, { exitCode: null, signalCode: null, kill: (s) => { killed.push(s); } });
      state.getCurrentTask().child = child;

      t.mock.timers.tick(TASK_TIMEOUT_SEC * 1000); // the old behaviour fired here and raced the executor watchdog
      assert.equal(errorsOf(ws).length, 0, 'backstop fired at the bare inactivity window (no grace buffer)');
      t.mock.timers.tick(BACKSTOP_MS - TASK_TIMEOUT_SEC * 1000 - 1);
      assert.equal(errorsOf(ws).length, 0);
      t.mock.timers.tick(1);

      const errs = errorsOf(ws);
      assert.equal(errs.length, 1);
      assert.equal(errs[0].retryable, true);
      assert.equal(errs[0].task_id, 't1');
      assert.match(errs[0].error, new RegExp(`timed out after ${TASK_TIMEOUT_SEC}s`));
      assert.deepEqual(killed.slice(0, 1), ['SIGTERM']);
      assert.equal(state.getCurrentTask(), null);

      run.resolve({ status: 'failed', stderr: 'killed', stdout: '' });
      await task;
      assert.equal(resultsOf(ws).length, 0, 'a result must not be sent for a task the backstop already terminated');
    } finally { restore(); }
  });

  it('is re-armed by activity (onActivity and progress frames), each time a full window + grace', async (t) => {
    harness(t);
    const run = deferred();
    let proxy;
    const { mod, restore } = freshClient({ executeCLIStreaming: (p) => { proxy = p; return run.promise; } });
    try {
      const ws = makeWs();
      const task = mod.handleTask(ws, makeMsg());
      await flush();

      t.mock.timers.tick(BACKSTOP_MS - 1000);
      proxy.onActivity();
      t.mock.timers.tick(BACKSTOP_MS - 1);
      assert.equal(errorsOf(ws).length, 0, 'onActivity did not re-arm the backstop');

      proxy.send(JSON.stringify({ type: 'progress', message: 'still working' }));
      t.mock.timers.tick(BACKSTOP_MS - 1);
      assert.equal(errorsOf(ws).length, 0, 'a progress frame did not re-arm the backstop');
      assert.ok(ws.sent.some((m) => m.type === 'progress' && m.task_id === 't1'), 'progress must be forwarded with task_id');

      t.mock.timers.tick(1);
      assert.equal(errorsOf(ws).length, 1);

      run.resolve({ status: 'failed', stderr: '', stdout: '' });
      await task;
    } finally { restore(); }
  });

  it('is bound to its own taskId: stale activity from a previous task never arms or resets a timer on the current task', async (t) => {
    harness(t);
    const run = deferred();
    let staleProxy;
    const { mod, state, restore } = freshClient({ executeCLIStreaming: (p) => { staleProxy = p; return run.promise; } });
    try {
      const wsA = makeWs();
      const taskA = mod.handleTask(wsA, makeMsg({ task_id: 'A' }));
      await flush();
      t.mock.timers.tick(BACKSTOP_MS); // A's backstop fires and drops A
      assert.equal(errorsOf(wsA).length, 1);
      assert.equal(state.getCurrentTask(), null);

      // Task B becomes current (its own timer handling is not under test here).
      const wsB = makeWs();
      state.setCurrentTask({ eventId: 'e2', ws: wsB, taskId: 'B', child: null, role: 'developer' });

      staleProxy.onActivity(); // late chunk from A's still-dying child
      staleProxy.send(JSON.stringify({ type: 'progress', message: 'zombie output' }));
      assert.equal(state.getCurrentTask().timer, undefined, "stale activity attached a timer to task B");
      t.mock.timers.tick(BACKSTOP_MS * 10);
      assert.equal(errorsOf(wsB).length, 0, "stale activity leaked a backstop onto task B");
      assert.equal(state.getCurrentTask()?.taskId, 'B', 'task B was cleared by a timer from task A');

      run.resolve({ status: 'failed', stderr: '', stdout: '' });
      await taskA;
      assert.equal(state.getCurrentTask()?.taskId, 'B', "task A's teardown clobbered task B");
    } finally { restore(); }
  });

  it('is torn down when the task completes: no late timeout error after a successful result', async (t) => {
    harness(t);
    const { mod, state, restore } = freshClient();
    try {
      const ws = makeWs();
      await mod.handleTask(ws, makeMsg());
      assert.equal(resultsOf(ws).length, 1);
      assert.equal(state.getCurrentTask(), null);
      t.mock.timers.tick(BACKSTOP_MS * 10);
      assert.equal(errorsOf(ws).length, 0);
    } finally { restore(); }
  });

  it('honours TASK_TIMEOUT_DEFAULT for non-implement modes and ignores a non-positive env override', async (t) => {
    harness(t);
    const run = deferred();
    const { mod, restore } = freshClient({
      env: { TASK_TIMEOUT_DEFAULT: '20', TASK_TIMEOUT_IMPLEMENT: '-5' },
      executeCLIStreaming: () => run.promise,
    });
    try {
      const wsDefault = makeWs();
      const taskDefault = mod.handleTask(wsDefault, makeMsg({ mode: 'investigate' }));
      await flush();
      t.mock.timers.tick(20000 + GRACE_MS - 1);
      assert.equal(errorsOf(wsDefault).length, 0);
      t.mock.timers.tick(1);
      assert.match(errorsOf(wsDefault)[0].error, /timed out after 20s/);
      run.resolve({ status: 'failed', stderr: '', stdout: '' });
      await taskDefault;
    } finally { restore(); }
  });
});

describe('ws-client cancellation before CLI spawn', () => {
  it('does not spawn the CLI when the task is cancelled during the security_analyst pre-warm', async (t) => {
    harness(t);
    const { mod, state, calls, restore } = freshClient();
    try {
      const cp = require('child_process');
      let execCalls = 0;
      t.mock.method(cp, 'exec', (cmd, opts, cb) => {
        execCalls++;
        if (execCalls === 1) state.clearCurrentTask(); // Brain cancel / disconnect lands mid pre-warm
        setImmediate(() => cb(null));
        return new EventEmitter();
      });

      const ws = makeWs();
      await mod.handleTask(ws, makeMsg({ role: 'security_analyst' }));

      assert.equal(calls.execute.length, 0, 'CLI was spawned for a task that was cancelled during pre-warm (orphan)');
      assert.equal(resultsOf(ws).length, 0);
      assert.equal(errorsOf(ws).length, 0);
      assert.equal(state.getCurrentTask(), null);
    } finally { restore(); }
  });

  it('positive control: an uncancelled security_analyst task still spawns the CLI after pre-warm', async (t) => {
    harness(t);
    const { mod, calls, restore } = freshClient();
    try {
      t.mock.method(require('child_process'), 'exec', (cmd, opts, cb) => { setImmediate(() => cb(null)); return new EventEmitter(); });
      const ws = makeWs();
      await mod.handleTask(ws, makeMsg({ role: 'security_analyst' }));
      assert.equal(calls.execute.length, 1);
      assert.equal(resultsOf(ws).length, 1);
    } finally { restore(); }
  });

  it('does not retry when the task is cancelled during the 429 backoff wait', async (t) => {
    harness(t);
    const { mod, state, config, calls, restore } = freshClient({
      env: { TASK_TIMEOUT_IMPLEMENT: '600' }, // window must exceed the 60s backoff, else the backstop legitimately ends the task first
      executeCLIStreaming: async () => ({ status: 'failed', stderr: '429 Too Many Requests', stdout: '' }),
    });
    try {
      const ws = makeWs();
      const task = mod.handleTask(ws, makeMsg());
      await flush();
      assert.equal(calls.execute.length, 1);
      assert.ok(ws.sent.some((m) => m.type === 'progress' && /Rate limited \(429\)/.test(m.message)), 'expected the 429 retry notice');

      state.clearCurrentTask(); // cancelled while waiting out the backoff
      t.mock.timers.tick(config.CLI_429_INITIAL_DELAY_MS);
      await task;

      assert.equal(calls.execute.length, 1, 'CLI was re-spawned after the task was cancelled during the 429 wait');
      assert.equal(resultsOf(ws).length, 0);
    } finally { restore(); }
  });

  it('positive control: an uncancelled 429 still retries after the backoff and reports the recovered result', async (t) => {
    harness(t);
    let n = 0;
    const { mod, config, calls, restore } = freshClient({
      env: { TASK_TIMEOUT_IMPLEMENT: '600' },
      executeCLIStreaming: async () => (++n === 1
        ? { status: 'failed', stderr: '429 Too Many Requests', stdout: '' }
        : { status: 'success', output: 'recovered' }),
    });
    try {
      const ws = makeWs();
      const task = mod.handleTask(ws, makeMsg());
      await flush();
      t.mock.timers.tick(config.CLI_429_INITIAL_DELAY_MS);
      await task;
      assert.equal(calls.execute.length, 2);
      assert.equal(resultsOf(ws)[0].output, 'recovered');
    } finally { restore(); }
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// Mutation-hardening: guards that are only observable through timer bookkeeping or a *different* current task.
// ---------------------------------------------------------------------------------------------------------------------

/** Counts every (mock) setTimeout created from now on. Call AFTER harness(t) enabled mock timers. */
function countTimers(t) {
  const orig = globalThis.setTimeout;
  const created = [];
  t.mock.method(globalThis, 'setTimeout', (...args) => { const h = orig(...args); created.push(h); return h; });
  return created;
}

describe('ws-client hardening: backstop sizing', () => {
  it('computeBackstopMs never exceeds the Node timer maximum, even when MAX_TASK_WALL_MS is already at it', () => {
    const { mod, config, restore } = freshClient({ env: { MAX_TASK_WALL_MS: '2147483647' } });
    try {
      assert.equal(mod.computeBackstopMs(10 ** 8), config.MAX_TIMER_MS);
    } finally { restore(); }
  });

  it('rejects non-positive TASK_TIMEOUT_IMPLEMENT / TASK_TIMEOUT_DEFAULT overrides and falls back to the role window', async (t) => {
    harness(t);
    for (const [env, mode] of [
      [{ TASK_TIMEOUT_IMPLEMENT: '-5', TASK_TIMEOUT_DEFAULT: undefined, MAX_TASK_WALL_MS: '600000' }, 'implement'],
      [{ TASK_TIMEOUT_IMPLEMENT: undefined, TASK_TIMEOUT_DEFAULT: '-5', MAX_TASK_WALL_MS: '600000' }, 'investigate'],
    ]) {
      const run = deferred();
      const { mod, restore } = freshClient({ env, executeCLIStreaming: () => run.promise });
      try {
        const ws = makeWs();
        const task = mod.handleTask(ws, makeMsg({ mode }));
        await flush();
        // A leaked "-5" would floor to a 1s window => backstop at 1s + grace = 16s.
        t.mock.timers.tick(GRACE_MS + 2000);
        assert.equal(errorsOf(ws).length, 0, `${mode}: negative timeout override was honoured`);
        run.resolve({ status: 'success', output: 'done' });
        await task;
      } finally { restore(); }
    }
  });
});

describe('ws-client hardening: idle timer bookkeeping', () => {
  it('handleTask cancels a pending idle timer on entry, and the callback refuses to exit during setup (before currentTask exists)', async (t) => {
    const { exit } = harness(t);
    const gate = deferred();
    const { mod, restore } = freshClient({ env: { EVENT_ID: 'evt-1' }, ensureEventDocument: () => gate.promise });
    try {
      const created = countTimers(t);
      mod.resetIdleTimer(); // armed before the task arrives
      const task = mod.handleTask(makeWs(), makeMsg({ event_id: 'evt-1' }));
      await flush(); // blocked in setup: _activeTasks === 1, state.getCurrentTask() === null
      const n = created.length;

      t.mock.timers.tick(IDLE_MS * 3);
      assert.equal(created.length, n, 'the idle timer armed before the task was not cancelled on handleTask entry');

      mod.resetIdleTimer(); // something re-arms it mid-setup
      t.mock.timers.tick(IDLE_MS * 3);
      assert.equal(exit.mock.callCount(), 0, 'idle callback exited while a task was in its setup phase');

      gate.resolve();
      await task;
    } finally { restore(); }
  });

  it('a busy-rejected second task neither arms nor re-arms an idle timer while the first task still runs', async (t) => {
    harness(t);
    const run = deferred();
    const { mod, restore } = freshClient({ env: { EVENT_ID: 'evt-1' }, executeCLIStreaming: () => run.promise });
    try {
      const taskA = mod.handleTask(makeWs(), makeMsg({ task_id: 'A', event_id: 'evt-1' }));
      await flush();
      const created = countTimers(t);
      const n = created.length;
      await mod.handleTask(makeWs(), makeMsg({ task_id: 'B', event_id: 'evt-1' })); // busy
      assert.equal(created.length, n, "busy-rejected task B armed an idle timer under running task A");
      run.resolve({ status: 'success', output: 'done' });
      await taskA;
    } finally { restore(); }
  });

  it('the idle timer is unref()d so it can never pin the process', async (t) => {
    harness(t);
    const { mod, restore } = freshClient({ env: { EVENT_ID: 'evt-1' } });
    try {
      const orig = globalThis.setTimeout;
      const unrefd = new Set();
      const created = [];
      t.mock.method(globalThis, 'setTimeout', (...args) => {
        const h = orig(...args);
        const realUnref = h.unref.bind(h);
        h.unref = () => { unrefd.add(h); return realUnref(); };
        created.push(h);
        return h;
      });
      mod.resetIdleTimer();
      assert.equal(created.length, 1);
      assert.ok(unrefd.has(created[0]), 'idle timer was not unref()d');
    } finally { restore(); }
  });
});

describe('ws-client hardening: a DIFFERENT task becoming current', () => {
  const otherTask = (ws, extra = {}) => ({ eventId: 'e2', ws, taskId: 'B', child: null, role: 'developer', ...extra });

  it("A's backstop firing after A was cancelled and B took over must not kill, error or clear B", async (t) => {
    harness(t);
    const run = deferred();
    const { mod, state, restore } = freshClient({ executeCLIStreaming: () => run.promise });
    try {
      const wsA = makeWs();
      const wsB = makeWs();
      const taskA = mod.handleTask(wsA, makeMsg({ task_id: 'A' }));
      await flush();
      state.clearCurrentTask(); // A cancelled; its runTask is still awaiting the executor
      const killed = [];
      state.setCurrentTask(otherTask(wsB, { child: { exitCode: null, signalCode: null, kill: (s) => killed.push(s) } }));

      t.mock.timers.tick(BACKSTOP_MS * 3); // A's backstop fires here
      assert.deepEqual(killed, [], "A's backstop killed B's child");
      assert.equal(errorsOf(wsA).length, 0);
      assert.equal(errorsOf(wsB).length, 0);
      assert.equal(state.getCurrentTask()?.taskId, 'B', "A's backstop cleared task B");

      run.resolve({ status: 'failed', stderr: '', stdout: '' });
      await taskA;
      assert.equal(state.getCurrentTask()?.taskId, 'B');
    } finally { restore(); }
  });

  it('does not spawn the CLI when another task became current during the pre-warm await', async (t) => {
    harness(t);
    const { mod, state, calls, restore } = freshClient();
    try {
      let n = 0;
      t.mock.method(require('child_process'), 'exec', (cmd, opts, cb) => {
        if (++n === 1) { state.clearCurrentTask(); state.setCurrentTask(otherTask(makeWs())); }
        setImmediate(() => cb(null));
        return new EventEmitter();
      });
      const ws = makeWs();
      await mod.handleTask(ws, makeMsg({ role: 'security_analyst' }));
      assert.equal(calls.execute.length, 0, 'CLI spawned for task A although task B is current');
      assert.equal(state.getCurrentTask()?.taskId, 'B');
      assert.equal(resultsOf(ws).length, 0);
    } finally { restore(); }
  });

  it('does not retry after the 429 wait when another task became current meanwhile', async (t) => {
    harness(t);
    const { mod, state, config, calls, restore } = freshClient({
      env: { TASK_TIMEOUT_IMPLEMENT: '600' },
      executeCLIStreaming: async () => ({ status: 'failed', stderr: '429 Too Many Requests', stdout: '' }),
    });
    try {
      const ws = makeWs();
      const task = mod.handleTask(ws, makeMsg());
      await flush();
      assert.equal(calls.execute.length, 1);
      state.clearCurrentTask();
      state.setCurrentTask(otherTask(makeWs()));
      t.mock.timers.tick(config.CLI_429_INITIAL_DELAY_MS);
      await task;
      assert.equal(calls.execute.length, 1, 'CLI re-spawned for task A although task B is current');
      assert.equal(state.getCurrentTask()?.taskId, 'B');
      assert.equal(resultsOf(ws).length, 0);
    } finally { restore(); }
  });
});

describe('Sidecar PID Reaper (T-04)', () => {
  it('killChild() calls signalChildTree when hasValidPgid(child) is true, even if exitCode !== null', async () => {
    const { mod, state, restore } = freshClient();
    try {
      // Mock signalChildTree which resides in process-group.js
      let signaled = false;
      const fakeChild = new EventEmitter();
      fakeChild.pid = 9999;
      fakeChild.exitCode = 0; // Exited child
      fakeChild.pgid = 9999; // valid pgid
      
      const pgMod = {
        hasValidPgid: (c) => c.pgid === c.pid,
        signalChildTree: (c) => { signaled = true; },
        sweepOrphanProcessGroup: () => {},
        attachExitPipeDrain: () => {},
        trackedSpawn: () => {},
        findPidsByRunToken: () => []
      };
      
      // Inject process-group module temporarily
      const pgPath = path.join(__dirname, '..', 'process-group.js');
      require.cache[pgPath] = { id: pgPath, filename: pgPath, loaded: true, exports: pgMod };
      
      // Re-require ws-client so it picks up the mocked process-group.js
      delete require.cache[resolveMod('ws-client.js')];
      const freshMod = require(resolveMod('ws-client.js'));
      
      state.setCurrentTask({ taskId: 't-kill', eventId: 'evt-1', ws: { readyState: 1, send: () => {} }, child: fakeChild });
      await freshMod.handleServerMessage(null, { type: 'cancel', task_id: 't-kill' });
      
      assert.ok(signaled, 'killChild() should call signalChildTree for exited child with valid pgid');
    } finally {
      delete require.cache[path.join(__dirname, '..', 'process-group.js')];
      const state = require(resolveMod('state.js'));
      state.clearCurrentTask();
      restore();
    }
  });
});

describe('T-15: ws-client poisoned state handling', () => {
  it('state.markPoisoned redacts credentials and caps body.reason.length <= 200 on GET /health', async () => {
    const { state, restore } = freshClient();
    delete require.cache[require.resolve('../http-handler.js')];
    const httpHandler = require(require('path').join(__dirname, '../http-handler.js'));
    try {
      const reasonStr = 'stderr leak Authorization: Bearer secret-jwt-123 https://u:pw@host/x ghp_ABCDEF123456 ' + 'x'.repeat(300);
      state.markPoisoned(reasonStr);
      
      const req = { method: 'GET', url: '/health' };
      let bodyData = '';
      const res = {
        writeHead: () => {},
        end: (data) => { bodyData = data; }
      };
      
      await httpHandler.handleRequest(req, res);
      const body = JSON.parse(bodyData);
      
      assert.equal(body.status, 'poisoned');
      assert.equal(!body.reason.includes('secret-jwt-123'), true, "Failed to redact Bearer token");
      assert.equal(!body.reason.includes('pw@'), true, "Failed to redact Basic Auth");
      assert.equal(!body.reason.includes('ghp_ABCDEF123456'), true, "Failed to redact GH token");
      assert.equal(body.reason.length <= 200, true, "Failed to cap reason length: " + body.reason.length);
    } finally {
      if (state.resetForTests) state.resetForTests();
      delete require.cache[require.resolve('../http-handler.js')];
      if (restore) restore();
    }
  });

  it('handleTask non-poisoned, non-429 spawnErr does not retry and emits a single error message', async () => {
    let callCount = 0;
    const { mod, state, restore } = freshClient({
      executeCLIStreaming: async () => {
        callCount++;
        throw new Error('Missing role settings file');
      }
    });
    try {
      const ws = makeWs();
      await mod.handleTask(ws, makeMsg());
      assert.equal(callCount, 1);
      assert.equal(state.isPoisoned(), false);
      const resultsOf = ws => ws.sent.filter(m => m.type === 'error');
      const resList = resultsOf(ws);
      assert.equal(resList.length, 1);
      assert.match(resList[0].message, /Missing role settings file/);
    } finally {
      if (state.resetForTests) state.resetForTests();
      restore();
    }
  });

  it('buildRegisterPayload includes pod_name and poisoned flag', async () => {
    const { mod, state, restore } = freshClient();
    try {
      const p1 = mod.buildRegisterPayload();
      assert.equal(p1.pod_name, os.hostname());
      assert.equal(p1.poisoned, false);
      
      state.markPoisoned('test poison');
      const p2 = mod.buildRegisterPayload();
      assert.equal(p2.poisoned, true);
    } finally {
      if (state.resetForTests) state.resetForTests();
      restore();
    }
  });

  it('tryWake returns early when state.isPoisoned() is true', async () => {
    let callCount = 0;
    const { mod, state, restore } = freshClient({
      executeCLIStreaming: async () => { callCount++; return { status: 'success', output: 'ok' }; }
    });
    try {
      state.markPoisoned('test poison');
      await mod.tryWake('FRIDAY', 'hi', 'e1');
      assert.equal(callCount, 0);
    } finally {
      if (state.resetForTests) state.resetForTests();
      restore();
    }
  });

  it('handleTask returns failed poisoned result immediately when already poisoned without spawning', async () => {
    let callCount = 0;
    const { mod, state, restore } = freshClient({
      executeCLIStreaming: async () => { callCount++; return { status: 'success', output: 'ok' }; }
    });
    try {
      state.markPoisoned('prior eagain');
      const ws = makeWs();
      await mod.handleTask(ws, makeMsg());
      assert.equal(callCount, 0);
      assert.equal(ws.sent.length, 1);
      const resultsOf = ws => ws.sent.filter(m => m.type === 'result');
      const resList = resultsOf(ws);
      assert.equal(resList.length, 1);
      const res = resList[0];
      assert.equal(res.type, 'result');
      assert.equal(res.status, 'failed');
      assert.equal(res.poisoned, true);
    } finally {
      if (state.resetForTests) state.resetForTests();
      restore();
    }
  });

  it('handleTask catch (spawnErr) EAGAIN does not retry, marks poisoned, and emits poisoned: true', async () => {
    let callCount = 0;
    const { mod, state, restore } = freshClient({
      executeCLIStreaming: async () => {
        callCount++;
        throw Object.assign(new Error('spawn EAGAIN'), { code: 'EAGAIN' });
      }
    });
    try {
      const ws = makeWs();
      await mod.handleTask(ws, makeMsg());
      assert.equal(callCount, 1);
      assert.equal(state.isPoisoned(), true);
      const resultsOf = ws => ws.sent.filter(m => m.type === 'result');
      const resList = resultsOf(ws);
      assert.equal(resList.length, 1);
      const res = resList[0];
      assert.equal(res.type, 'result');
      assert.equal(res.status, 'failed');
      assert.equal(res.poisoned, true);
      assert.equal(res.output, 'spawn EAGAIN');
    } finally {
      if (state.resetForTests) state.resetForTests();
      restore();
    }
  });

  it('handleTask Pre-is429Error poison short-circuit', async () => {
    let callCount = 0;
    const { mod, state, restore } = freshClient({
      executeCLIStreaming: async () => {
        callCount++;
        return { status: 'failed', poisoned: true, stderr: '429 + EAGAIN', stdout: '', output: '' };
      }
    });
    try {
      const ws = makeWs();
      await mod.handleTask(ws, makeMsg());
      assert.equal(callCount, 1);
      const resultsOf = ws => ws.sent.filter(m => m.type === 'result');
      const resList = resultsOf(ws);
      assert.equal(resList.length, 1);
      const res = resList[0];
      assert.equal(res.type, 'result');
      assert.equal(res.status, 'failed');
      assert.equal(res.poisoned, true);
      assert.equal(res.output, '429 + EAGAIN');
    } finally {
      if (state.resetForTests) state.resetForTests();
      restore();
    }
  });

  it('handleTask status: success, poisoned: true preserves output and sets poisoned', async () => {
    const { mod, state, restore } = freshClient({
      executeCLIStreaming: async () => {
        return { status: 'success', output: 'ok', stderr: 'no leak', poisoned: true };
      }
    });
    try {
      const ws = makeWs();
      await mod.handleTask(ws, makeMsg());
      const resultsOf = ws => ws.sent.filter(m => m.type === 'result');
      const resList = resultsOf(ws);
      assert.equal(resList.length, 1);
      const res = resList[0];
      assert.equal(ws.sent.some(m => m.type === 'progress' && m.message === 'ArgoCD MCP configured'), true);
      assert.equal(res.type, 'result');
      assert.equal(res.status, 'success');
      assert.equal(res.poisoned, true);
      assert.equal(res.output, 'ok');
    } finally {
      if (state.resetForTests) state.resetForTests();
      restore();
    }
  });

  it('GET /health returns 503 poisoned and does not write terminate when poisoned', async () => {
    const { mod, state, restore } = freshClient();
    delete require.cache[require.resolve('../http-handler.js')];
    const httpHandler = require(path.join(__dirname, '../http-handler.js'));
    let writtenTerminate = false;
    const mockFs = { writeFileSync: (p) => { if (p.includes('.terminate')) writtenTerminate = true; } };
    const originalWriteFileSync = fs.writeFileSync;
    const origSubreaper = process.env.DARWIN_SUBREAPER_STATUS;
    fs.writeFileSync = mockFs.writeFileSync;
    
    try {
      process.env.DARWIN_SUBREAPER_STATUS = 'active';
      state.markPoisoned('test');
      
      const req = { method: 'GET', url: '/health' };
      let statusCode = 200;
      let bodyData = '';
      const res = {
        writeHead: (code, headers) => { statusCode = code; },
        end: (data) => { bodyData = data; }
      };
      
      await httpHandler.handleRequest(req, res);
      assert.equal(statusCode, 503);
      const body = JSON.parse(bodyData);
      assert.equal(body.status, 'poisoned');
      assert.equal(body.subreaper, 'active');
      assert.equal(writtenTerminate, false);
      
      if (state.resetForTests) state.resetForTests();
      
      await httpHandler.handleRequest(req, res);
      assert.equal(statusCode, 200);
      const bodyClean = JSON.parse(bodyData);
      assert.equal(bodyClean.status, 'healthy');
      assert.equal(bodyClean.subreaper, 'active');
      
    } finally {
      fs.writeFileSync = originalWriteFileSync;
      if (origSubreaper === undefined) delete process.env.DARWIN_SUBREAPER_STATUS;
      else process.env.DARWIN_SUBREAPER_STATUS = origSubreaper;
      if (state.resetForTests) state.resetForTests();
      delete require.cache[require.resolve('../http-handler.js')];
      restore();
    }
  });
});

describe('crash-diagnostics.js tests', () => {
  it('redactDiagnosticText redacts credentials', () => {
    const { redactDiagnosticText } = require('../crash-diagnostics.js');
    const input = [
      'sk-ant-api03-SECRET123456',
      'github_pat_11ABCDEF123456',
      'AIzaSyDummyKey1234567890',
      'ya29.a0AfH6SM_dummy',
      'x-api-key: supersecret',
      'eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.signaturepart',
      '-----BEGIN PRIVATE KEY-----\nABC\n-----END PRIVATE KEY-----'
    ].join(' ');
    const redacted = redactDiagnosticText(input);
    assert.equal(redacted.includes('SECRET123456'), false, 'sk-ant-api leaked');
    assert.equal(redacted.includes('ABCDEF123456'), false, 'github_pat leaked');
    assert.equal(redacted.includes('DummyKey1234567890'), false, 'AIza leaked');
    assert.equal(redacted.includes('a0AfH6SM_dummy'), false, 'ya29 leaked');
    assert.equal(redacted.includes('supersecret'), false, 'x-api-key leaked');
    assert.equal(redacted.includes('eyJzdWIiOiIxMjMifQ'), false, 'JWT leaked');
    assert.equal(redacted.includes('ABC'), false, 'PEM block leaked');
  });

  it('formatCrashDiagnostic caps stderr to 2048 chars', () => {
    const { formatCrashDiagnostic } = require('../crash-diagnostics.js');
    const longStderr = 'a'.repeat(5000);
    const result = formatCrashDiagnostic({ code: 1, signal: null, stderr: longStderr });
    assert.ok(result.includes('...[truncated]'));
    assert.ok(result.includes('a'.repeat(100)));
    assert.equal(result.length < 2200, true, 'stderr not capped');
  });

  it('redactDiagnosticText linear-time ReDoS test', () => {
    const { redactDiagnosticText } = require('../crash-diagnostics.js');
    const t0 = Date.now();
    const r = redactDiagnosticText('a'.repeat(160000));
    assert.ok(Date.now() - t0 < 100);
  });

  it('bare-token URL userinfo test', () => {
    const { redactDiagnosticText } = require('../crash-diagnostics.js');
    const { state, restore } = freshClient();
    try {
      const redacted = redactDiagnosticText('fatal: https://gho_baretoken123@github.com/org/repo.git');
      assert.ok(redacted.includes('://<redacted>@'));
      assert.equal(redacted.includes('baretoken123'), false);

      state.markPoisoned('https://baresecret@gitlab.com/x');
      assert.ok(state.getPoisonReason().includes('://<redacted>@'));
      assert.equal(state.getPoisonReason().includes('baresecret'), false);
    } finally {
      restore();
    }
  });

  it('verifies /health reason when state.markPoisoned(...) is called also redacts credentials', async () => {
    const { state, restore } = freshClient();
    delete require.cache[require.resolve('../http-handler.js')];
    const httpHandler = require('../http-handler.js');
    try {
      state.markPoisoned('sk-ant-api03-SECRET123456 github_pat_11ABCDEF123456 AIzaSyDummyKey1234567890');
      const req = { method: 'GET', url: '/health' };
      let bodyData = '';
      const res = { writeHead: () => {}, end: (d) => { bodyData = d; } };
      await httpHandler.handleRequest(req, res);
      const body = JSON.parse(bodyData);
      assert.equal(body.status, 'poisoned');
      assert.equal(body.reason.includes('SECRET123456'), false, 'sk-ant-api leaked in /health');
      assert.equal(body.reason.includes('ABCDEF123456'), false, 'github_pat leaked in /health');
      assert.equal(body.reason.includes('DummyKey1234567890'), false, 'AIza leaked in /health');
    } finally {
      if (state.resetForTests) state.resetForTests();
      delete require.cache[require.resolve('../http-handler.js')];
      if (restore) restore();
    }
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// s06-eviction-reconnect-storm: 4-Layer ATDD specs (T12, T13, T37)
// ---------------------------------------------------------------------------------------------------------------------

function wsHarness(t) {
  const base = harness(t);
  t.mock.method(console, 'error', () => {});
  return base;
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

describe('s06-eviction-reconnect-storm: T12, T13, T37', () => {
  it('T12 (evictSidecar): close 4001 cancels reconnectTimer, does not reconnect, writes .idle-<role> without .terminate, and exits 0', async (t) => {
    const { exit, writes } = wsHarness(t);
    const { mod, sockets, restore } = freshClient({
      env: { EVENT_ID: 'evt-1', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      assert.equal(sockets.length, 1);

      openSocket(sockets[0]);
      failSocket(sockets[0], new Error('socket error before 4001'));
      dropSocket(sockets[0], 4001, 'evicted');

      assert.equal(exit.mock.callCount(), 1, 'evicted sidecar must exit immediately');
      assert.deepEqual(exit.mock.calls[0].arguments, [0]);
      assert.ok(
        writes.mock.calls.some((c) => String(c.arguments[0]) === '/data/workspace/.idle-developer'),
        'squad sidecar must write /data/workspace/.idle-<role> on 4001 eviction',
      );
      assert.equal(
        writes.mock.calls.some((c) => String(c.arguments[0]).includes('.terminate')),
        false,
        'eviction must NEVER write .terminate (would kill sibling containers)',
      );

      t.mock.timers.tick(60000);
      assert.equal(sockets.length, 1, 'reconnectTimer must be cancelled on 4001 close');
    } finally { restore(); }
  });

  it('T12 (evictSidecar empty role): close 4001 with AGENT_ROLE="" skips sentinel file creation and exits 0', async (t) => {
    const { exit, writes } = wsHarness(t);
    const { mod, sockets, restore } = freshClient({
      env: { EVENT_ID: 'evt-1', AGENT_ROLE: '', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      assert.equal(sockets.length, 1);

      openSocket(sockets[0]);
      dropSocket(sockets[0], 4001, 'evicted');

      assert.equal(exit.mock.callCount(), 1);
      assert.deepEqual(exit.mock.calls[0].arguments, [0]);
      assert.equal(
        writes.mock.calls.some((c) => {
          const p = String(c.arguments[0]);
          return p.includes('.terminate') || p.includes('.idle-');
        }),
        false,
        'empty AGENT_ROLE must skip sentinel creation on eviction (never write .terminate)',
      );

      t.mock.timers.tick(60000);
      assert.equal(sockets.length, 1);
    } finally { restore(); }
  });

  it('T37 (authRejectExit): close 4003 with empty AGENT_ROLE cancels reconnectTimer, stops reconnecting, never writes .terminate, and exits 1', async (t) => {
    const { exit, writes } = wsHarness(t);
    const { mod, sockets, restore } = freshClient({
      env: { EVENT_ID: 'evt-1', AGENT_ROLE: '', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      assert.equal(sockets.length, 1);

      failSocket(sockets[0], new Error('auth rejected'));
      dropSocket(sockets[0], 4003, 'rejected');

      assert.equal(exit.mock.callCount(), 1);
      assert.deepEqual(exit.mock.calls[0].arguments, [1], 'H3: close 4003 must call process.exit(1)');
      assert.equal(
        writes.mock.calls.some((c) => {
          const p = String(c.arguments[0]);
          return p.includes('.terminate') || p.includes('.idle-');
        }),
        false,
        '4003 with empty AGENT_ROLE must never write .terminate or .idle-*',
      );

      t.mock.timers.tick(60000);
      assert.equal(sockets.length, 1, 'reconnectTimer must be cancelled on 4003 close');
    } finally { restore(); }
  });

  it('T37 (authRejectExit squad role): close 4003 with non-empty AGENT_ROLE writes .idle-<role>, never writes .terminate, stops reconnecting, and exits 1', async (t) => {
    const { exit, writes } = wsHarness(t);
    const { mod, sockets, restore } = freshClient({
      env: { EVENT_ID: 'evt-1', AGENT_ROLE: 'qe', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      assert.equal(sockets.length, 1);

      failSocket(sockets[0], new Error('auth rejected'));
      dropSocket(sockets[0], 4003, 'rejected');

      assert.equal(exit.mock.callCount(), 1);
      assert.deepEqual(exit.mock.calls[0].arguments, [1], 'H3: close 4003 must call process.exit(1)');
      assert.ok(writes.mock.calls.some((c) => String(c.arguments[0]) === '/data/workspace/.idle-qe'));
      assert.equal(writes.mock.calls.some((c) => String(c.arguments[0]).includes('.terminate')), false);

      t.mock.timers.tick(60000);
      assert.equal(sockets.length, 1);
    } finally { restore(); }
  });

  it('T13 (openWithoutAck): WS open without register_ack or task keeps backoff growing on 1006 close; register_ack resets backoff', async (t) => {
    wsHarness(t);
    const { mod, sockets, restore } = freshClient({
      env: { EVENT_ID: undefined, AGENT_ROLE: 'developer' },
      fakeWs: true,
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      assert.equal(sockets.length, 1);

      // Attempt 1: open without ack, close 1006 -> 1000ms reconnect (next backoff = 2000ms)
      openSocket(sockets[0]);
      dropSocket(sockets[0], 1006);
      t.mock.timers.tick(999);
      assert.equal(sockets.length, 1);
      t.mock.timers.tick(1);
      assert.equal(sockets.length, 2);

      // Attempt 2: open without register_ack or task, close 1006 -> must wait 2000ms (not 1000ms!)
      openSocket(sockets[1]);
      dropSocket(sockets[1], 1006);
      t.mock.timers.tick(1000);
      assert.equal(sockets.length, 2, 'backoff must NOT reset on WS open without register_ack');
      t.mock.timers.tick(999);
      assert.equal(sockets.length, 2);
      t.mock.timers.tick(1);
      assert.equal(sockets.length, 3);

      // Attempt 3: open without register_ack or task, close 1006 -> must wait 4000ms
      openSocket(sockets[2]);
      dropSocket(sockets[2], 1006);
      t.mock.timers.tick(3999);
      assert.equal(sockets.length, 3);
      t.mock.timers.tick(1);
      assert.equal(sockets.length, 4);

      // Attempt 4: open AND receive register_ack -> backoff resets to BACKOFF_MIN (1000ms)
      openSocket(sockets[3]);
      await deliverServerFrame(sockets[3], { type: 'register_ack', agent_id: 'developer-test' });
      dropSocket(sockets[3], 1006);
      t.mock.timers.tick(999);
      assert.equal(sockets.length, 4);
      t.mock.timers.tick(1);
      assert.equal(sockets.length, 5, 'register_ack must reset backoff to BACKOFF_MIN (1000ms)');
    } finally { restore(); }
  });

  it('T13 (old-Brain compat): task frame without register_ack also resets backoff to BACKOFF_MIN', async (t) => {
    wsHarness(t);
    const { mod, sockets, restore } = freshClient({
      env: { EVENT_ID: undefined, AGENT_ROLE: 'developer' },
      fakeWs: true,
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      assert.equal(sockets.length, 1);

      // Grow backoff: 1000ms -> 2000ms
      openSocket(sockets[0]);
      dropSocket(sockets[0], 1006);
      t.mock.timers.tick(1000);
      assert.equal(sockets.length, 2);

      openSocket(sockets[1]);
      dropSocket(sockets[1], 1006);
      t.mock.timers.tick(1000);
      assert.equal(sockets.length, 2, 'backoff must stay at 2000ms when open received neither register_ack nor task');
      t.mock.timers.tick(1000);
      assert.equal(sockets.length, 3);

      // Old Brain sends task frame directly without register_ack -> resets backoff to 1000ms
      openSocket(sockets[2]);
      await deliverServerFrame(sockets[2], makeMsg({ task_id: 't-old-brain' }));
      dropSocket(sockets[2], 1006);
      t.mock.timers.tick(1000);
      assert.equal(sockets.length, 4, 'task frame must reset backoff to BACKOFF_MIN for old-Brain compatibility');
    } finally { restore(); }
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// s08-wake-validation: 4-Layer ATDD specs (T35 & sidecar wake/boot hardening)
// ---------------------------------------------------------------------------------------------------------------------

describe('s08-wake-validation: T35 & sidecar wake hardening', () => {
  it('proactive_message rejects mismatched msg.event_id BEFORE pushInboundMessage and passes event_id into tryWake', async (t) => {
    wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);

      // 1. Mismatched event_id -> ignored before pushInboundMessage, no wake_register, no CLI spawn
      await deliverServerFrame(sockets[0], {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'foreign wake',
        event_id: 'evt-foreign',
      });
      assert.deepEqual(state.drainInboundMessages(), [], 'foreign proactive_message must not enter inbound inbox');
      assert.equal(
        sockets[0].sent.filter((m) => m.type === 'wake_register').length,
        0,
        'foreign proactive_message must not send wake_register',
      );
      assert.equal(calls.execute.length, 0);

      // 2. Matching event_id -> enters inbound inbox and passes event_id to wake_register
      await deliverServerFrame(sockets[0], {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'own wake',
        event_id: 'evt-own',
      });
      const inbound = state.drainInboundMessages();
      assert.equal(inbound.length, 1);
      assert.equal(inbound[0].event_id, 'evt-own');
      const wakeFrames = sockets[0].sent.filter((m) => m.type === 'wake_register');
      assert.equal(wakeFrames.length, 1);
      assert.equal(wakeFrames[0].event_id, 'evt-own');
      assert.equal(calls.execute.length, 0, 'tryWake must await wake_ack before spawning CLI');

      await deliverServerFrame(sockets[0], { type: 'wake_ack', task_id: wakeFrames[0].task_id });
      assert.equal(calls.execute.length, 1);
    } finally { restore(); }
  });

  it('tryWake refuses when event_id differs from EVENT_ID or bound session without wedging _isWaking', async (t) => {
    wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);

      await mod.tryWake('FRIDAY', 'mismatch', 'evt-foreign');
      assert.equal(sockets[0].sent.filter((m) => m.type === 'wake_register').length, 0);
      assert.equal(calls.execute.length, 0);

      // Subsequent matching wake still runs (_isWaking not wedged)
      const p = mod.tryWake('FRIDAY', 'ok', 'evt-own');
      await flush();
      const wakeFrames = sockets[0].sent.filter((m) => m.type === 'wake_register');
      assert.equal(wakeFrames.length, 1);
      await deliverServerFrame(sockets[0], { type: 'wake_ack', task_id: wakeFrames[0].task_id });
      await p;
      assert.equal(calls.execute.length, 1);
    } finally { restore(); }
  });

  it('tryWake refuses when EVENT_ID is unset and event_id differs from bound session eventId', async (t) => {
    wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: undefined, AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-bound', sessionId: 'sess-b', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);

      await mod.tryWake('FRIDAY', 'cross-session', 'evt-other');
      assert.equal(sockets[0].sent.filter((m) => m.type === 'wake_register').length, 0);
      assert.equal(calls.execute.length, 0);
    } finally { restore(); }
  });

  it('T35 (wakeAckAbort): wake_rejected aborts tryWake without CLI spawn and resets _isWaking', async (t) => {
    wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);

      const wakePromise = mod.tryWake('FRIDAY', 'wake me', 'evt-own');
      await flush();

      const wake1 = sockets[0].sent.find((m) => m.type === 'wake_register');
      assert.ok(wake1, 'wake_register must be sent');
      assert.equal(calls.execute.length, 0, 'CLI must not spawn before wake_ack');

      await deliverServerFrame(sockets[0], {
        type: 'wake_rejected',
        task_id: wake1.task_id,
        reason: 'cross-event wake rejected',
      });
      await wakePromise;
      assert.equal(calls.execute.length, 0, 'wake_rejected must abort without CLI spawn');

      // Verify _isWaking was reset in finally by initiating another wake
      const wake2Promise = mod.tryWake('FRIDAY', 'second try', 'evt-own');
      await flush();
      const wakeFrames = sockets[0].sent.filter((m) => m.type === 'wake_register');
      assert.equal(wakeFrames.length, 2, '_isWaking must reset after wake_rejected abort');
      await deliverServerFrame(sockets[0], { type: 'wake_rejected', task_id: wakeFrames[1].task_id, reason: 'done' });
      await wake2Promise;
    } finally { restore(); }
  });

  it('T35 (wakeAckAbort): WS close (1006 and 4001/4003) aborts tryWake without CLI spawn and resets _isWaking', async (t) => {
    const { exit } = wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);

      // 1. 1006 network drop while awaiting wake_ack
      const wakePromise1 = mod.tryWake('FRIDAY', 'wake 1', 'evt-own');
      await flush();
      assert.equal(sockets[0].sent.filter((m) => m.type === 'wake_register').length, 1);
      assert.equal(calls.execute.length, 0);

      dropSocket(sockets[0], 1006, 'dropped');
      await flush();
      await wakePromise1;
      assert.equal(calls.execute.length, 0, 'WS 1006 close must abort tryWake without CLI spawn');

      // Reconnect succeeds and _isWaking is false -> 4003 close also aborts cleanly
      t.mock.timers.tick(1000);
      assert.equal(sockets.length, 2);
      openSocket(sockets[1]);

      const wakePromise2 = mod.tryWake('FRIDAY', 'wake 2', 'evt-own');
      await flush();
      assert.equal(sockets[1].sent.filter((m) => m.type === 'wake_register').length, 1);
      assert.equal(calls.execute.length, 0);

      dropSocket(sockets[1], 4003, 'rejected');
      await flush();
      await wakePromise2;
      assert.equal(calls.execute.length, 0, 'WS 4003 close must abort tryWake without CLI spawn');
      assert.equal(exit.mock.callCount(), 1);
      assert.deepEqual(exit.mock.calls[0].arguments, [1], 'H3: close 4003 must call process.exit(1)');
    } finally { restore(); }
  });

  it('T35: tryWake re-checks state.getCurrentTask() after wake_ack and aborts if a task started concurrently', async (t) => {
    wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);

      const wakePromise = mod.tryWake('FRIDAY', 'wake me', 'evt-own');
      await flush();
      const wakeReg = sockets[0].sent.find((m) => m.type === 'wake_register');
      assert.ok(wakeReg);
      assert.equal(calls.execute.length, 0);

      // Concurrent task becomes current before wake_ack arrives
      state.setCurrentTask({ taskId: 'concurrent-task-1', eventId: 'evt-own', ws: sockets[0] });
      await deliverServerFrame(sockets[0], { type: 'wake_ack', task_id: wakeReg.task_id });
      await wakePromise;
      assert.equal(calls.execute.length, 0, 'must not spawn wake CLI if state.getCurrentTask() is active after wake_ack');

      // Clear concurrent task and verify _isWaking was reset in finally
      state.clearCurrentTask();
      const wake2Promise = mod.tryWake('FRIDAY', 'wake again', 'evt-own');
      await flush();
      const wakeFrames = sockets[0].sent.filter((m) => m.type === 'wake_register');
      assert.equal(wakeFrames.length, 2, '_isWaking must reset when currentTask preempts wake');
      await deliverServerFrame(sockets[0], { type: 'wake_rejected', task_id: wakeFrames[1].task_id, reason: 'cleanup' });
      await wake2Promise;
    } finally { restore(); }
  });

  it('tryWake proceeds after 5s wake_ack timeout without wake_rejected (old-Brain compatibility)', async (t) => {
    wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);

      const wakePromise = mod.tryWake('FRIDAY', 'old brain wake', 'evt-own');
      await flush();
      assert.equal(sockets[0].sent.filter((m) => m.type === 'wake_register').length, 1);
      assert.equal(calls.execute.length, 0, 'must wait for wake_ack or timeout before spawning CLI');

      t.mock.timers.tick(5000);
      await flush();
      await wakePromise;
      assert.equal(calls.execute.length, 1, 'old-Brain compatibility: must proceed on 5s wake_ack timeout');
    } finally { restore(); }
  });

  it('server.js removes pre-register boot fetchEventDocument', () => {
    const serverSrc = fs.readFileSync(path.join(__dirname, '..', 'server.js'), 'utf8');
    assert.equal(
      serverSrc.includes('fetchEventDocument'),
      false,
      'server.js must not perform pre-register boot fetchEventDocument',
    );
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// Code Review Batch A Red-First Regression Specs (H-8, H-9, M-14, L-5)
// ---------------------------------------------------------------------------------------------------------------------

describe('Batch A H-8: stale WebSocket close/error/abortPendingWake after _activeWs rotation', () => {
  it('H-8: delayed close(4001) on stale ws1 after _activeWs rotated to ws2 must not clear _activeWs, kill active task, wipe tokens, or process.exit(0)', async (t) => {
    const { exit, writes } = wsHarness(t);
    const run = deferred();
    const { mod, state, sockets, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      executeCLIStreaming: () => run.promise,
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      assert.equal(sockets.length, 1);
      const ws1 = sockets[0];
      openSocket(ws1);
      await deliverServerFrame(ws1, { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      // ws1 errors -> schedules reconnect; tick 1000ms -> ws2 opens and becomes _activeWs
      failSocket(ws1, new Error('ws1 dropped'));
      t.mock.timers.tick(1000);
      assert.equal(sockets.length, 2);
      const ws2 = sockets[1];
      openSocket(ws2);
      await deliverServerFrame(ws2, { type: 'register_ack', agent_id: 'dev-2', reconnect_token: 'reconn-2' });

      // Start an active task on ws2 with child + task_token
      await deliverServerFrame(ws2, makeMsg({ task_id: 't-ws2', event_id: 'evt-own', task_token: 'tt-ws2' }));
      const killed = [];
      const child = new EventEmitter();
      Object.assign(child, { exitCode: null, signalCode: null, kill: (s) => { killed.push(s); } });
      state.getCurrentTask().child = child;

      // Delayed close(4001) arrives on stale ws1 AFTER _activeWs rotated to ws2
      dropSocket(ws1, 4001, 'stale eviction');

      assert.equal(exit.mock.callCount(), 0, 'stale ws1 close(4001) must NOT call process.exit(0)');
      assert.equal(
        writes.mock.calls.some((c) => {
          const p = String(c.arguments[0]);
          return p.includes('.idle-') || p.includes('.terminate');
        }),
        false,
        'stale ws1 close(4001) must NOT write idle/terminate sentinels',
      );
      assert.deepEqual(killed, [], 'stale ws1 close(4001) must NOT kill ws2 active task child');
      assert.equal(state.getCurrentTask()?.taskId, 't-ws2', 'stale ws1 close(4001) must NOT clear ws2 active task');
      assert.equal(state.getTaskToken('t-ws2'), 'tt-ws2', 'stale ws1 close(4001) must NOT clear ws2 task token');
      assert.equal(state.getReconnectToken(), 'reconn-2', 'stale ws1 close(4001) must NOT clear ws2 reconnect token');

      // Complete task on ws2, then verify _activeWs is still ws2 by triggering tryWake
      run.resolve({ status: 'success', output: 'done-ws2' });
      await flush();
      assert.equal(resultsOf(ws2).length, 1);

      const wakePromise = mod.tryWake('FRIDAY', 'still connected', 'evt-own');
      await flush();
      const wakeReg = ws2.sent.find((m) => m.type === 'wake_register');
      assert.ok(wakeReg, 'stale ws1 close(4001) must NOT clear _activeWs (ws2 must still be active for tryWake)');
      await deliverServerFrame(ws2, { type: 'wake_rejected', task_id: wakeReg.task_id, reason: 'cleanup' });
      await wakePromise;
    } finally { restore(); }
  });

  it('H-8: delayed error on stale ws1 after _activeWs rotated to ws2 must not clear _activeWs, kill active task, or schedule reconnect', async (t) => {
    wsHarness(t);
    const run = deferred();
    const { mod, state, sockets, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000', TASK_TIMEOUT_IMPLEMENT: '120' },
      executeCLIStreaming: () => run.promise,
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      const ws1 = sockets[0];
      openSocket(ws1);

      failSocket(ws1, new Error('initial drop'));
      t.mock.timers.tick(1000);
      assert.equal(sockets.length, 2);
      const ws2 = sockets[1];
      openSocket(ws2);

      await deliverServerFrame(ws2, makeMsg({ task_id: 't-ws2-err', event_id: 'evt-own', task_token: 'tt-ws2-err' }));
      const killed = [];
      const child = new EventEmitter();
      Object.assign(child, { exitCode: null, signalCode: null, kill: (s) => { killed.push(s); } });
      state.getCurrentTask().child = child;

      // Delayed error fires on stale ws1 AFTER ws2 is active
      failSocket(ws1, new Error('delayed stale ws1 error'));

      assert.deepEqual(killed, [], 'stale ws1 error must NOT kill ws2 active task child');
      assert.equal(state.getCurrentTask()?.taskId, 't-ws2-err', 'stale ws1 error must NOT clear ws2 active task');
      assert.equal(state.getTaskToken('t-ws2-err'), 'tt-ws2-err', 'stale ws1 error must NOT clear ws2 task token');

      t.mock.timers.tick(60000);
      assert.equal(sockets.length, 2, 'stale ws1 error must NOT schedule a spurious reconnect');

      run.resolve({ status: 'success', output: 'done' });
      await flush();
      assert.equal(resultsOf(ws2).length, 1);

      const wakePromise = mod.tryWake('FRIDAY', 'check ws2', 'evt-own');
      await flush();
      const wakeReg = ws2.sent.find((m) => m.type === 'wake_register');
      assert.ok(wakeReg, 'stale ws1 error must NOT clear _activeWs');
      await deliverServerFrame(ws2, { type: 'wake_rejected', task_id: wakeReg.task_id, reason: 'cleanup' });
      await wakePromise;
    } finally { restore(); }
  });

  it('H-8: stale ws1 close/error must not abortPendingWake or clear _activeWs for pending wake on ws2', async (t) => {
    const { exit } = wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      const ws1 = sockets[0];
      openSocket(ws1);

      failSocket(ws1, new Error('ws1 drop'));
      t.mock.timers.tick(1000);
      const ws2 = sockets[1];
      openSocket(ws2);

      // Pending wake is waiting for wake_ack on healthy ws2
      const wakePromise = mod.tryWake('FRIDAY', 'wake on ws2', 'evt-own');
      await flush();
      const wakeReg = ws2.sent.find((m) => m.type === 'wake_register');
      assert.ok(wakeReg);

      // Stale ws1 emits close(1006) and close(4001) while ws2 is awaiting wake_ack
      dropSocket(ws1, 1006, 'stale close');
      dropSocket(ws1, 4001, 'stale eviction');
      assert.equal(exit.mock.callCount(), 0);

      // ws2 receives wake_ack -> must still proceed to spawn CLI
      await deliverServerFrame(ws2, { type: 'wake_ack', task_id: wakeReg.task_id });
      await wakePromise;
      assert.equal(calls.execute.length, 1, 'stale ws1 close must NOT abort ws2 pending wake or clear _activeWs');
    } finally { restore(); }
  });
});

describe('Batch A H-9: tryWake vs async pre-CLI setup & busy notification on preemption', () => {
  it('H-9(a): tryWake called while handleTask is in async pre-CLI setup (_activeTasks > 0 before setCurrentTask) refuses instead of spawning concurrently', async (t) => {
    wsHarness(t);
    const gate = deferred();
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      ensureEventDocument: () => gate.promise,
      fakeWs: true,
    });
    let taskPromise;
    let wakePromise;
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);

      // Start handleTask and pause inside async pre-CLI setup (before state.setCurrentTask)
      taskPromise = mod.handleTask(sockets[0], makeMsg({ task_id: 't-setup', event_id: 'evt-own' }));
      await flush();
      assert.equal(state.getCurrentTask(), null, 'precondition: currentTask is still null during ensureEventDocument');

      // tryWake arrives during pre-CLI setup window
      wakePromise = mod.tryWake('architect', 'ping during setup', 'evt-own');
      await flush();

      assert.equal(
        sockets[0].sent.filter((m) => m.type === 'wake_register').length,
        0,
        'tryWake must refuse/defer while handleTask is in pre-CLI setup (_activeTasks > 0)',
      );
      assert.equal(calls.execute.length, 0);

      gate.resolve();
      await taskPromise;
      await wakePromise;
      assert.equal(calls.execute.length, 1, 'only the main task CLI must execute');
    } finally {
      gate.resolve();
      t.mock.timers.tick(5000);
      await Promise.allSettled([taskPromise, wakePromise]);
      restore();
    }
  });

  it('H-9(b): tryWake preempted after wake_ack while ws is open sends {type: "busy", task_id, event_id} over WS', async (t) => {
    wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);

      const wakePromise = mod.tryWake('FRIDAY', 'wake me', 'evt-own');
      await flush();
      const wakeReg = sockets[0].sent.find((m) => m.type === 'wake_register');
      assert.ok(wakeReg);

      // Concurrent task preempts wake before wake_ack arrives
      state.setCurrentTask({ taskId: 'concurrent-task-1', eventId: 'evt-own', ws: sockets[0] });
      await deliverServerFrame(sockets[0], { type: 'wake_ack', task_id: wakeReg.task_id });
      await wakePromise;

      assert.equal(calls.execute.length, 0);
      const busyFrames = sockets[0].sent.filter((m) => m.type === 'busy');
      assert.equal(busyFrames.length, 1, 'preempted tryWake must emit {type: "busy"} over open WS');
      assert.equal(busyFrames[0].task_id, wakeReg.task_id);
      assert.equal(busyFrames[0].event_id, 'evt-own');
    } finally { restore(); }
  });
});

describe('Batch A M-14: proactive_message old-Brain compat when msg.event_id is undefined', () => {
  it('M-14: proactive_message with undefined event_id is accepted even when EVENT_ID env is set; truthy mismatch still rejected', async (t) => {
    wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);

      // Old Brain omits msg.event_id (undefined)
      await deliverServerFrame(sockets[0], {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'legacy brain message',
      });

      const inbound = state.drainInboundMessages();
      assert.equal(inbound.length, 1, 'proactive_message without event_id must NOT be dropped when EVENT_ID is set');
      assert.equal(inbound[0].content, 'legacy brain message');

      const wakeFrames = sockets[0].sent.filter((m) => m.type === 'wake_register');
      assert.equal(wakeFrames.length, 1);
      assert.equal(wakeFrames[0].event_id, 'evt-own');

      await deliverServerFrame(sockets[0], { type: 'wake_ack', task_id: wakeFrames[0].task_id });
      assert.equal(calls.execute.length, 1);

      // Truthy mismatched event_id must still be rejected
      await deliverServerFrame(sockets[0], {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'wrong event',
        event_id: 'evt-other',
      });
      assert.deepEqual(state.drainInboundMessages(), []);
    } finally { restore(); }
  });
});

describe('Batch A L-5: ws-client security_analyst pre-warm exec strips task/reg/reconnect tokens', () => {
  it('L-5: child env passed to exec in security_analyst pre-warm strips DARWIN_TASK_TOKEN, DARWIN_REG_NONCE, and DARWIN_RECONNECT_TOKEN', async (t) => {
    harness(t);
    const { mod, restore } = freshClient({
      env: {
        DARWIN_TASK_TOKEN: 'secret-task-tok',
        DARWIN_REG_NONCE: 'secret-reg-nonce',
        DARWIN_RECONNECT_TOKEN: 'secret-reconn-tok',
        DARWIN_RUN_TOKEN: 'keep-run-tok',
      },
    });
    try {
      const execOpts = [];
      t.mock.method(require('child_process'), 'exec', (cmd, opts, cb) => {
        execOpts.push(opts);
        setImmediate(() => cb(null));
        return new EventEmitter();
      });

      const ws = makeWs();
      await mod.handleTask(ws, makeMsg({ role: 'security_analyst' }));

      assert.equal(execOpts.length, 2, 'expected trivy + grype pre-warm exec calls');
      for (const [idx, opts] of execOpts.entries()) {
        assert.ok(opts && opts.env && typeof opts.env === 'object', `exec call #${idx} must pass explicit sanitized env`);
        assert.equal(opts.env.DARWIN_TASK_TOKEN, undefined, `exec call #${idx} leaked DARWIN_TASK_TOKEN`);
        assert.equal(opts.env.DARWIN_REG_NONCE, undefined, `exec call #${idx} leaked DARWIN_REG_NONCE`);
        assert.equal(opts.env.DARWIN_RECONNECT_TOKEN, undefined, `exec call #${idx} leaked DARWIN_RECONNECT_TOKEN`);
        assert.equal(opts.env.DARWIN_RUN_TOKEN, 'keep-run-tok', `exec call #${idx} must preserve DARWIN_RUN_TOKEN`);
      }
    } finally { restore(); }
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// Round 2 Code Review Red-First Regression Specs (RR-M1, RR-M3, RR-L3)
// ---------------------------------------------------------------------------------------------------------------------

describe('Round 2 RR-M1: tryWake wake_task_id uniqueness in same millisecond', () => {
  it('RR-M1: two tryWake calls in the same mocked millisecond produce distinct task_ids matching ^wake-[A-Za-z0-9_-]{1,64}$', async (t) => {
    wsHarness(t);
    t.mock.method(Date, 'now', () => 1700000000000);
    const { mod, state, sockets, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);

      const p1 = mod.tryWake('FRIDAY', 'wake 1', 'evt-own');
      await flush();
      const reg1 = sockets[0].sent.filter((m) => m.type === 'wake_register')[0];
      assert.ok(reg1, 'first wake_register must be sent');
      await deliverServerFrame(sockets[0], { type: 'wake_rejected', task_id: reg1.task_id, reason: 'done' });
      await p1;

      const p2 = mod.tryWake('FRIDAY', 'wake 2', 'evt-own');
      await flush();
      const wakeFrames = sockets[0].sent.filter((m) => m.type === 'wake_register');
      assert.equal(wakeFrames.length, 2, 'second wake_register must be sent');
      const reg2 = wakeFrames[1];
      await deliverServerFrame(sockets[0], { type: 'wake_rejected', task_id: reg2.task_id, reason: 'done' });
      await p2;

      assert.match(reg1.task_id, /^wake-[A-Za-z0-9_-]{1,64}$/, 'first wake_task_id must match wake-[A-Za-z0-9_-]{1,64}');
      assert.match(reg2.task_id, /^wake-[A-Za-z0-9_-]{1,64}$/, 'second wake_task_id must match wake-[A-Za-z0-9_-]{1,64}');
      assert.notEqual(reg1.task_id, 'wake-1700000000000', 'wake_task_id must include a random suffix, not bare Date.now()');
      assert.notEqual(reg1.task_id, reg2.task_id, 'two wakes in the same millisecond must produce distinct wake_task_ids');
    } finally { restore(); }
  });
});

describe('Round 2 RR-M3: waitForWakeAck fails closed for modern Brain (reconnect_token / DARWIN_REG_NONCE)', () => {
  it('RR-M3 (reconnect_token): when state.getReconnectToken() is set via register_ack, 5s wake_ack timeout fails closed without spawning CLI', async (t) => {
    wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000', DARWIN_REG_NONCE: undefined },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);
      await deliverServerFrame(sockets[0], { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-modern' });
      assert.equal(state.getReconnectToken(), 'reconn-modern');

      const wakePromise = mod.tryWake('FRIDAY', 'modern brain wake', 'evt-own');
      await flush();
      assert.equal(sockets[0].sent.filter((m) => m.type === 'wake_register').length, 1);
      assert.equal(calls.execute.length, 0);

      t.mock.timers.tick(5000);
      await flush();
      await wakePromise;
      assert.equal(calls.execute.length, 0, 'modern Brain (reconnect_token present) must fail closed on 5s wake_ack timeout and NOT spawn CLI');

      // Verify _isWaking reset cleanly after timeout abort
      const p2 = mod.tryWake('FRIDAY', 'after timeout', 'evt-own');
      await flush();
      const wakeFrames = sockets[0].sent.filter((m) => m.type === 'wake_register');
      assert.equal(wakeFrames.length, 2, '_isWaking must reset after fail-closed wake_ack timeout');
      await deliverServerFrame(sockets[0], { type: 'wake_rejected', task_id: wakeFrames[1].task_id, reason: 'cleanup' });
      await p2;
    } finally { restore(); }
  });

  it('RR-M3 (DARWIN_REG_NONCE): when DARWIN_REG_NONCE is set, 5s wake_ack timeout fails closed without spawning CLI', async (t) => {
    wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000', DARWIN_REG_NONCE: 'reg-nonce-modern' },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);

      const wakePromise = mod.tryWake('FRIDAY', 'modern nonce wake', 'evt-own');
      await flush();
      assert.equal(sockets[0].sent.filter((m) => m.type === 'wake_register').length, 1);
      assert.equal(calls.execute.length, 0);

      t.mock.timers.tick(5000);
      await flush();
      await wakePromise;
      assert.equal(calls.execute.length, 0, 'modern Brain (DARWIN_REG_NONCE present) must fail closed on 5s wake_ack timeout and NOT spawn CLI');
    } finally { restore(); }
  });

  it('RR-M3 (legacy compat control): when neither reconnect_token nor DARWIN_REG_NONCE exists, 5s wake_ack timeout still falls back to timeout_compat', async (t) => {
    wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000', DARWIN_REG_NONCE: undefined },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);
      assert.equal(state.getReconnectToken(), null);

      const wakePromise = mod.tryWake('FRIDAY', 'legacy brain wake', 'evt-own');
      await flush();
      assert.equal(calls.execute.length, 0);

      t.mock.timers.tick(5000);
      await flush();
      await wakePromise;
      assert.equal(calls.execute.length, 1, 'legacy Brain without modern credentials must preserve timeout_compat fallback');
    } finally { restore(); }
  });
});

describe('Round 2 RR-L3: runTask concurrency guard during async pre-CLI setup', () => {
  it('RR-L3: agent_id-override task arriving while first task is mid-setup (_activeTasks > 1, before setCurrentTask) is rejected with busy and never overlaps CLI execution', async (t) => {
    wsHarness(t);
    const setupGate = deferred();
    const { mod, state, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      ensureEventDocument: (_workDir, eventId) => (eventId === 'evt-own' ? setupGate.promise : Promise.resolve()),
    });
    let task1;
    try {
      const ws = makeWs();
      task1 = mod.handleTask(ws, makeMsg({ task_id: 't-first', event_id: 'evt-own' }));
      await flush();
      assert.equal(state.getCurrentTask(), null, 'precondition: currentTask is still null while task1 awaits ensureEventDocument');

      // Second task (with agent_id override) arrives mid-setup before state.setCurrentTask() ran for task1
      await mod.handleTask(ws, makeMsg({ task_id: 't-override', event_id: 'evt-own', agent_id: 'developer-override' }));

      const busyForOverride = ws.sent.filter((m) => m.type === 'busy' && m.task_id === 't-override');
      assert.equal(busyForOverride.length, 1, 'overlapping task arriving mid-setup (_activeTasks > 1) must be rejected with busy');
      assert.equal(calls.execute.length, 0, 'rejected mid-setup task must NOT execute CLI');
      assert.equal(resultsOf(ws).length, 0, 'rejected mid-setup task must NOT emit result');

      setupGate.resolve();
      await task1;
      assert.equal(calls.execute.length, 1, 'only the first task must execute CLI');
      assert.equal(resultsOf(ws).length, 1);
      assert.equal(resultsOf(ws)[0].task_id, 't-first');
    } finally {
      setupGate.resolve();
      if (task1) await Promise.allSettled([task1]);
      restore();
    }
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// Round 3 Code Review Red-First Regression Spec (R3-L3)
// ---------------------------------------------------------------------------------------------------------------------

describe('Round 3 R3-L3: late wake_ack after timeout must not leak task_token', () => {
  it('R3-L3: late wake_ack arriving after 5000ms waitForWakeAck timeout does not store task_token in state', async (t) => {
    wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000', DARWIN_REG_NONCE: undefined },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);
      await deliverServerFrame(sockets[0], { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-modern' });

      const wakePromise = mod.tryWake('FRIDAY', 'wake timeout leak check', 'evt-own');
      await flush();
      const wakeReg = sockets[0].sent.find((m) => m.type === 'wake_register');
      assert.ok(wakeReg, 'wake_register must be sent');
      assert.equal(calls.execute.length, 0);

      // 5000ms timeout fires -> waitForWakeAck resolves { allowed: false }, _pendingWake cleared
      t.mock.timers.tick(5000);
      await flush();
      await wakePromise;
      assert.equal(calls.execute.length, 0, 'modern Brain wake must fail closed on timeout');
      assert.equal(state.getTaskToken(wakeReg.task_id), null);

      // Late wake_ack arrives after timeout -> settlePendingWake returns false; task_token must NOT leak into _taskTokens
      await deliverServerFrame(sockets[0], {
        type: 'wake_ack',
        task_id: wakeReg.task_id,
        task_token: 'leaked-late-wake-token',
      });
      assert.equal(
        state.getTaskToken(wakeReg.task_id),
        null,
        'late wake_ack arriving after 5000ms timeout must NOT leak task_token into _taskTokens',
      );
    } finally { restore(); }
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// Round 5 Code Review Red-First Regression Spec (R5-H1)
// ---------------------------------------------------------------------------------------------------------------------

describe('Round 5 R5-H1: ephemeral sidecar rejects task frame for mismatched event_id', () => {
  it('R5-H1: when EPHEMERAL=true and EVENT_ID=evt-A, task for evt-B is rejected (no CLI spawn, no task_token stored, error/busy sent); control evt-A executes normally', async (t) => {
    wsHarness(t);
    const observedDuringCli = [];
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EPHEMERAL: 'true', EVENT_ID: 'evt-A', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
      executeCLIStreaming: async (_wsProxy, eventId) => {
        observedDuringCli.push({
          eventId,
          evilToken: state.getTaskToken('t-evil'),
          ownToken: state.getTaskToken('t-own'),
        });
        return { status: 'success', output: `done-${eventId}` };
      },
    });
    const setTokenSpy = t.mock.method(state, 'setTaskToken');
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);
      await deliverServerFrame(sockets[0], { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      // 1. Malicious/leaked task frame for DIFFERENT event_id ('evt-B') must be rejected
      await deliverServerFrame(sockets[0], makeMsg({
        task_id: 't-evil',
        event_id: 'evt-B',
        task_token: 'tt-evt-B',
        prompt: 'steal evt-B',
      }));

      assert.equal(calls.execute.length, 0, 'mismatched task for evt-B must NOT spawn CLI on ephemeral evt-A sidecar');
      assert.equal(state.getTaskToken('t-evil'), null, 'mismatched task_token tt-evt-B must NOT be stored in state');
      assert.ok(
        !setTokenSpy.mock.calls.some((c) => c.arguments[0] === 't-evil' || c.arguments[1] === 'tt-evt-B'),
        'state.setTaskToken must NEVER be called for mismatched task evt-B',
      );
      const rejectFrames = sockets[0].sent.filter(
        (m) => m.task_id === 't-evil' && (m.type === 'error' || m.type === 'busy'),
      );
      assert.equal(rejectFrames.length, 1, 'mismatched task for evt-B must emit error or busy back over WS');
      assert.equal(resultsOf(sockets[0]).filter((m) => m.task_id === 't-evil').length, 0, 'mismatched task must NOT emit result');

      // 2. Positive control: matching event_id === 'evt-A' executes normally
      await deliverServerFrame(sockets[0], makeMsg({
        task_id: 't-own',
        event_id: 'evt-A',
        task_token: 'tt-evt-A',
        prompt: 'legit evt-A',
      }));

      assert.equal(calls.execute.length, 1, 'matching event_id === evt-A must spawn CLI normally');
      assert.equal(observedDuringCli[0].ownToken, 'tt-evt-A', 'matching task must store its task_token during execution');
      const ownResults = resultsOf(sockets[0]).filter((m) => m.task_id === 't-own');
      assert.equal(ownResults.length, 1, 'matching task for evt-A must emit result');
      assert.equal(ownResults[0].status, 'success');
      assert.equal(ownResults[0].event_id, 'evt-A');
    } finally { restore(); }
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// Round 6 Code Review Red-First Regression Spec (R6-H1)
// ---------------------------------------------------------------------------------------------------------------------

describe('Round 6 R6-H1: Tekton ephemeral sidecar (EVENT_ID set without EPHEMERAL env) rejects mismatched or missing event_id', () => {
  it('R6-H1(a): when EVENT_ID=evt-A without EPHEMERAL env, task for evt-B is rejected (no CLI spawn, no task_token stored, error emitted); control evt-A executes normally', async (t) => {
    wsHarness(t);
    const observedDuringCli = [];
    const { mod, state, config, sockets, calls, restore } = freshClient({
      env: { EPHEMERAL: undefined, EVENT_ID: 'evt-A', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
      executeCLIStreaming: async (_wsProxy, eventId) => {
        observedDuringCli.push({
          eventId,
          evilToken: state.getTaskToken('t-r6-evil'),
          ownToken: state.getTaskToken('t-r6-own'),
        });
        return { status: 'success', output: `done-${eventId}` };
      },
    });
    const setTokenSpy = t.mock.method(state, 'setTaskToken');
    try {
      assert.equal(process.env.EPHEMERAL, undefined, 'precondition: EPHEMERAL env var is unset (mirrors Tekton pod env)');
      assert.equal(config.EPHEMERAL, true, 'precondition: config.EPHEMERAL derives true from EVENT_ID');

      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);
      await deliverServerFrame(sockets[0], { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      // 1. Mismatched task frame for evt-B must be rejected even when EPHEMERAL env var is unset
      await deliverServerFrame(sockets[0], makeMsg({
        task_id: 't-r6-evil',
        event_id: 'evt-B',
        task_token: 'tt-r6-evt-B',
        prompt: 'steal evt-B without EPHEMERAL env',
      }));

      assert.equal(calls.execute.length, 0, 'mismatched task for evt-B must NOT spawn CLI when EVENT_ID=evt-A');
      assert.equal(state.getTaskToken('t-r6-evil'), null, 'mismatched task_token tt-r6-evt-B must NOT be stored in state');
      assert.ok(
        !setTokenSpy.mock.calls.some((c) => c.arguments[0] === 't-r6-evil' || c.arguments[1] === 'tt-r6-evt-B'),
        'state.setTaskToken must NEVER be called for mismatched task evt-B',
      );
      const rejectErrors = sockets[0].sent.filter((m) => m.task_id === 't-r6-evil' && m.type === 'error');
      assert.equal(rejectErrors.length, 1, 'mismatched task for evt-B must emit error frame back over WS');
      assert.equal(resultsOf(sockets[0]).filter((m) => m.task_id === 't-r6-evil').length, 0, 'mismatched task must NOT emit result');

      // 2. Positive control: matching event_id === 'evt-A' executes normally
      await deliverServerFrame(sockets[0], makeMsg({
        task_id: 't-r6-own',
        event_id: 'evt-A',
        task_token: 'tt-r6-evt-A',
        prompt: 'legit evt-A',
      }));

      assert.equal(calls.execute.length, 1, 'matching event_id === evt-A must spawn CLI normally');
      assert.equal(observedDuringCli[0].ownToken, 'tt-r6-evt-A', 'matching task must store its task_token during execution');
      const ownResults = resultsOf(sockets[0]).filter((m) => m.task_id === 't-r6-own');
      assert.equal(ownResults.length, 1, 'matching task for evt-A must emit result');
      assert.equal(ownResults[0].status, 'success');
      assert.equal(ownResults[0].event_id, 'evt-A');
    } finally { restore(); }
  });

  it('R6-H1(b): when EVENT_ID=evt-A without EPHEMERAL env, task with missing or empty event_id is rejected (no CLI spawn, no task_token stored, error emitted); control evt-A executes normally', async (t) => {
    wsHarness(t);
    const observedDuringCli = [];
    const { mod, state, config, sockets, calls, restore } = freshClient({
      env: { EPHEMERAL: undefined, EVENT_ID: 'evt-A', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
      executeCLIStreaming: async (_wsProxy, eventId) => {
        observedDuringCli.push({
          eventId,
          ownToken: state.getTaskToken('t-r6-own-2'),
        });
        return { status: 'success', output: `done-${eventId}` };
      },
    });
    const setTokenSpy = t.mock.method(state, 'setTaskToken');
    try {
      assert.equal(process.env.EPHEMERAL, undefined, 'precondition: EPHEMERAL env var is unset');
      assert.equal(config.EPHEMERAL, true, 'precondition: config.EPHEMERAL derives true from EVENT_ID');

      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);
      await deliverServerFrame(sockets[0], { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-1' });

      // 1. Task frame with missing event_id (omitted on wire) must be rejected
      await deliverServerFrame(sockets[0], makeMsg({
        task_id: 't-r6-missing',
        event_id: undefined,
        task_token: 'tt-r6-missing',
        prompt: 'missing event_id',
      }));

      assert.equal(calls.execute.length, 0, 'task with missing event_id must NOT spawn CLI when EVENT_ID=evt-A');
      assert.equal(state.getTaskToken('t-r6-missing'), null, 'task_token for missing event_id must NOT be stored');
      assert.ok(
        !setTokenSpy.mock.calls.some((c) => c.arguments[0] === 't-r6-missing' || c.arguments[1] === 'tt-r6-missing'),
        'state.setTaskToken must NEVER be called for task with missing event_id',
      );
      const missingErrors = sockets[0].sent.filter((m) => m.task_id === 't-r6-missing' && m.type === 'error');
      assert.equal(missingErrors.length, 1, 'task with missing event_id must emit error frame back over WS');
      assert.equal(resultsOf(sockets[0]).filter((m) => m.task_id === 't-r6-missing').length, 0);

      // 2. Task frame with empty string event_id ('') must ALSO be rejected
      await deliverServerFrame(sockets[0], makeMsg({
        task_id: 't-r6-empty',
        event_id: '',
        task_token: 'tt-r6-empty',
        prompt: 'empty event_id',
      }));

      assert.equal(calls.execute.length, 0, 'task with empty event_id must NOT spawn CLI when EVENT_ID=evt-A');
      assert.equal(state.getTaskToken('t-r6-empty'), null, 'task_token for empty event_id must NOT be stored');
      assert.ok(
        !setTokenSpy.mock.calls.some((c) => c.arguments[0] === 't-r6-empty' || c.arguments[1] === 'tt-r6-empty'),
        'state.setTaskToken must NEVER be called for task with empty event_id',
      );
      const emptyErrors = sockets[0].sent.filter((m) => m.task_id === 't-r6-empty' && m.type === 'error');
      assert.equal(emptyErrors.length, 1, 'task with empty event_id must emit error frame back over WS');
      assert.equal(resultsOf(sockets[0]).filter((m) => m.task_id === 't-r6-empty').length, 0);

      // 3. Positive control: matching event_id === 'evt-A' executes normally
      await deliverServerFrame(sockets[0], makeMsg({
        task_id: 't-r6-own-2',
        event_id: 'evt-A',
        task_token: 'tt-r6-evt-A-2',
        prompt: 'legit evt-A control',
      }));

      assert.equal(calls.execute.length, 1, 'matching event_id === evt-A must spawn CLI normally');
      assert.equal(observedDuringCli[0].ownToken, 'tt-r6-evt-A-2');
      const ownResults = resultsOf(sockets[0]).filter((m) => m.task_id === 't-r6-own-2');
      assert.equal(ownResults.length, 1);
      assert.equal(ownResults[0].status, 'success');
      assert.equal(ownResults[0].event_id, 'evt-A');
    } finally { restore(); }
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// Round 7 Code Review Red-First Regression Specs (R7-H1 sidecar, R7-H2)
// ---------------------------------------------------------------------------------------------------------------------

describe('Round 7 R7-H1 (sidecar): non-ephemeral sidecar isolates proactive_message by active/starting event_id', () => {
  it('R7-H1(a): non-ephemeral sidecar (EVENT_ID unset) running evt-A drops proactive_message for evt-B while preserving M-14 (undefined event_id) and evt-A', async (t) => {
    wsHarness(t);
    const run = deferred();
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: undefined, EPHEMERAL: undefined, AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      executeCLIStreaming: () => run.promise,
      fakeWs: true,
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);
      await deliverServerFrame(sockets[0], { type: 'register_ack', agent_id: 'dev-persist-1', reconnect_token: 'reconn-1' });

      // Start active task for evt-A on non-ephemeral sidecar
      const taskPromise = mod.handleTask(sockets[0], makeMsg({ task_id: 't-r7-evtA', event_id: 'evt-A' }));
      await flush();
      assert.equal(state.getCurrentTask()?.eventId, 'evt-A', 'precondition: current task must be evt-A');

      // 1. Mismatched proactive_message for evt-B must be dropped before pushInboundMessage
      await deliverServerFrame(sockets[0], {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'cross-event leak for evt-B',
        event_id: 'evt-B',
      });
      assert.deepEqual(
        state.drainInboundMessages(),
        [],
        'R7-H1(a): non-ephemeral sidecar running evt-A must drop proactive_message with mismatched event_id evt-B',
      );
      assert.equal(sockets[0].sent.filter((m) => m.type === 'wake_register').length, 0);

      // 2. M-14 control: proactive_message with undefined event_id is still accepted
      await deliverServerFrame(sockets[0], {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'legacy control without event_id',
      });
      const legacyMsgs = state.drainInboundMessages();
      assert.equal(legacyMsgs.length, 1, 'M-14 control: proactive_message with undefined event_id must still be accepted');
      assert.equal(legacyMsgs[0].content, 'legacy control without event_id');

      // 3. Positive control: matching proactive_message for evt-A is accepted
      await deliverServerFrame(sockets[0], {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'message for evt-A',
        event_id: 'evt-A',
      });
      const ownMsgs = state.drainInboundMessages();
      assert.equal(ownMsgs.length, 1, 'positive control: matching proactive_message for evt-A must be accepted');
      assert.equal(ownMsgs[0].event_id, 'evt-A');
      assert.equal(ownMsgs[0].content, 'message for evt-A');

      run.resolve({ status: 'success', output: 'done-A' });
      await taskPromise;
      assert.equal(calls.execute.length, 1);
    } finally { restore(); }
  });

  it('R7-H1(b): idle non-ephemeral sidecar receiving proactive_message for evt-B clears stale _inboundMessages when runTask starts evt-A', async (t) => {
    wsHarness(t);
    const drainedDuringEvtA = [];
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: undefined, EPHEMERAL: undefined, AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      fakeWs: true,
      executeCLIStreaming: async () => {
        drainedDuringEvtA.push(...state.drainInboundMessages());
        return { status: 'success', output: 'done-A' };
      },
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);
      await deliverServerFrame(sockets[0], { type: 'register_ack', agent_id: 'dev-persist-2', reconnect_token: 'reconn-2' });
      assert.equal(state.getCurrentTask(), null, 'precondition: sidecar is idle');

      // Idle sidecar receives proactive_message for evt-B (wake aborted/rejected so evt-B never runs)
      await deliverServerFrame(sockets[0], {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'stale message for evt-B',
        event_id: 'evt-B',
      });
      const wakeReg = sockets[0].sent.find((m) => m.type === 'wake_register');
      if (wakeReg) {
        await deliverServerFrame(sockets[0], {
          type: 'wake_rejected',
          task_id: wakeReg.task_id,
          reason: 'abort wake for evt-B',
        });
      }

      // Now Brain dispatches a task for evt-A -> runTask must clear stale _inboundMessages from evt-B
      await deliverServerFrame(sockets[0], makeMsg({
        task_id: 't-r7-evtA-2',
        event_id: 'evt-A',
        task_token: 'tt-r7-evtA-2',
        prompt: 'execute evt-A',
      }));

      assert.equal(calls.execute.length, 1, 'evt-A task must execute');
      assert.deepEqual(
        drainedDuringEvtA,
        [],
        'R7-H1(b): evt-A must NOT drain stale proactive_message from evt-B queued while idle',
      );
      assert.deepEqual(
        state.peekInboundMessages(),
        [],
        'R7-H1(b): stale _inboundMessages from evt-B must be cleared when runTask starts evt-A',
      );
    } finally { restore(); }
  });
});

describe('Round 7 R7-H2: late wake_ack after 5000ms timeout sends busy back to Brain', () => {
  it('R7-H2: late wake_ack arriving after 5000ms waitForWakeAck timeout sends {type: "busy", task_id} over ws without leaking task_token', async (t) => {
    wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000', DARWIN_REG_NONCE: undefined },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);
      await deliverServerFrame(sockets[0], { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-modern' });

      const wakePromise = mod.tryWake('FRIDAY', 'wake timeout busy check', 'evt-own');
      await flush();
      const wakeReg = sockets[0].sent.find((m) => m.type === 'wake_register');
      assert.ok(wakeReg, 'wake_register must be sent');
      assert.equal(calls.execute.length, 0);

      // 5000ms timeout fires -> waitForWakeAck fails closed and clears _pendingWake
      t.mock.timers.tick(5000);
      await flush();
      await wakePromise;
      assert.equal(calls.execute.length, 0, 'modern Brain wake must fail closed on 5000ms timeout');
      assert.equal(sockets[0].sent.filter((m) => m.type === 'busy').length, 0);

      // Late wake_ack arrives after timeout -> settlePendingWake returns false -> must send busy and not leak task_token
      await deliverServerFrame(sockets[0], {
        type: 'wake_ack',
        task_id: wakeReg.task_id,
        task_token: 'late-wake-token-r7',
      });

      assert.equal(
        state.getTaskToken(wakeReg.task_id),
        null,
        'late wake_ack after timeout must still NOT leak task_token (R3-L3)',
      );
      assert.equal(calls.execute.length, 0, 'late wake_ack after timeout must NOT spawn CLI');
      const busyFrames = sockets[0].sent.filter((m) => m.type === 'busy' && m.task_id === wakeReg.task_id);
      assert.equal(
        busyFrames.length,
        1,
        'R7-H2: late wake_ack after 5000ms timeout must send {type: "busy", task_id} back over ws so Brain consume_wake_task unblocks',
      );
    } finally { restore(); }
  });

  it('R7-H2 (positive control): timely wake_ack before 5000ms timeout does NOT send busy and spawns wake CLI normally', async (t) => {
    wsHarness(t);
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000', DARWIN_REG_NONCE: undefined },
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);
      await deliverServerFrame(sockets[0], { type: 'register_ack', agent_id: 'dev-1', reconnect_token: 'reconn-modern' });

      const wakePromise = mod.tryWake('FRIDAY', 'timely wake check', 'evt-own');
      await flush();
      const wakeReg = sockets[0].sent.find((m) => m.type === 'wake_register');
      assert.ok(wakeReg);

      t.mock.timers.tick(1000);
      await deliverServerFrame(sockets[0], {
        type: 'wake_ack',
        task_id: wakeReg.task_id,
        task_token: 'timely-wake-token-r7',
      });
      await wakePromise;

      assert.equal(calls.execute.length, 1, 'timely wake_ack must spawn wake CLI');
      assert.equal(sockets[0].sent.filter((m) => m.type === 'busy').length, 0, 'timely wake_ack must NOT send busy');
    } finally { restore(); }
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// Round 8 Code Review Red-First Regression Specs (R8-H2, R8-M4/C1-T1, R8-M1)
// ---------------------------------------------------------------------------------------------------------------------

describe('Round 8 R8-H2 & R8-M4 (C1-T1): pre-CLI setup window, untagged carry-over, and surviving evt-A control', () => {
  it('R8-H2(a): proactive_message for evt-A arriving while non-ephemeral runTask for evt-B is paused mid-setup (before setCurrentTask) is rejected rather than buffered', async (t) => {
    wsHarness(t);
    const setupGate = deferred();
    const drainedDuringEvtB = [];
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: undefined, EPHEMERAL: undefined, AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      ensureEventDocument: () => setupGate.promise,
      executeCLIStreaming: async () => {
        drainedDuringEvtB.push(...state.drainInboundMessages());
        return { status: 'success', output: 'done-B' };
      },
      fakeWs: true,
    });
    let taskBPromise;
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);
      await deliverServerFrame(sockets[0], { type: 'register_ack', agent_id: 'dev-persist-r8a', reconnect_token: 'reconn-r8a' });

      // Start evt-B and pause inside async pre-CLI setup (before state.setCurrentTask)
      taskBPromise = mod.handleTask(sockets[0], makeMsg({ task_id: 't-r8-setup-evtB', event_id: 'evt-B', prompt: 'setup evt-B' }));
      await flush();
      assert.equal(state.getCurrentTask(), null, 'precondition: currentTask is still null during pre-CLI setup');

      // Incoming proactive_message for evt-A during evt-B setup must be rejected, not buffered
      await deliverServerFrame(sockets[0], {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'cross-event evt-A during evt-B setup',
        event_id: 'evt-A',
      });

      assert.deepEqual(
        state.peekInboundMessages(),
        [],
        'R8-H2(a): proactive_message for evt-A arriving during evt-B pre-CLI setup must be rejected rather than buffered',
      );
      assert.equal(sockets[0].sent.filter((m) => m.type === 'wake_register').length, 0);

      setupGate.resolve();
      await taskBPromise;
      assert.equal(calls.execute.length, 1);
      assert.deepEqual(
        drainedDuringEvtB,
        [],
        'R8-H2(a): evt-B must NOT drain evt-A proactive_message buffered during pre-CLI setup',
      );
    } finally {
      setupGate.resolve();
      if (taskBPromise) await Promise.allSettled([taskBPromise]);
      restore();
    }
  });

  it('R8-H2(b): untagged proactive_message (omitted or empty event_id) arriving while evt-A is active is stamped evt-A and pruned when evt-B starts', async (t) => {
    wsHarness(t);
    const runA = deferred();
    const drainedDuringEvtB = [];
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: undefined, EPHEMERAL: undefined, AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      executeCLIStreaming: async (_wsProxy, eventId) => {
        if (eventId === 'evt-A') return runA.promise;
        drainedDuringEvtB.push(...state.drainInboundMessages());
        return { status: 'success', output: 'done-B' };
      },
      fakeWs: true,
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);
      await deliverServerFrame(sockets[0], { type: 'register_ack', agent_id: 'dev-persist-r8b', reconnect_token: 'reconn-r8b' });

      // Start evt-A and keep it active
      const taskAPromise = mod.handleTask(sockets[0], makeMsg({ task_id: 't-r8-carry-A', event_id: 'evt-A', prompt: 'run evt-A' }));
      await flush();
      assert.equal(state.getCurrentTask()?.eventId, 'evt-A', 'precondition: evt-A must be active');

      // Untagged proactive_message frames (omitted event_id and empty '') arrive during evt-A (not drained by evt-A)
      await deliverServerFrame(sockets[0], {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'untagged undefined during evt-A',
      });
      await deliverServerFrame(sockets[0], {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'untagged empty during evt-A',
        event_id: '',
      });

      const queued = state.peekInboundMessages();
      assert.equal(queued.length, 2, 'both untagged M-14 messages should be queued for active evt-A');
      assert.deepEqual(
        queued.map((m) => m.event_id),
        ['evt-A', 'evt-A'],
        'R8-H2(b): untagged proactive_message arriving while evt-A is active must be stamped with event_id="evt-A"',
      );

      runA.resolve({ status: 'success', output: 'done-A' });
      await taskAPromise;

      // Start evt-B -> runTask must prune the evt-A-stamped entries rather than carrying them into evt-B
      await deliverServerFrame(sockets[0], makeMsg({ task_id: 't-r8-carry-B', event_id: 'evt-B', prompt: 'run evt-B' }));
      assert.equal(calls.execute.length, 2);
      assert.deepEqual(
        drainedDuringEvtB,
        [],
        'R8-H2(b): evt-B must NOT drain untagged proactive_message carried over from evt-A',
      );
      assert.deepEqual(
        state.peekInboundMessages(),
        [],
        'R8-H2(b): evt-A-stamped inbound entries must be pruned when evt-B starts',
      );
    } finally {
      runA.resolve({ status: 'success', output: 'cleanup' });
      restore();
    }
  });

  it('R8-M4 (C1-T1 positive control): matching evt-A and stamped evt-A inbound entries survive runTask pruning for evt-A while evt-B is pruned', async (t) => {
    wsHarness(t);
    const runA1 = deferred();
    const drainedDuringA2 = [];
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: undefined, EPHEMERAL: undefined, AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000' },
      executeCLIStreaming: async (_wsProxy, eventId) => {
        if (calls.execute.length === 1) return runA1.promise;
        drainedDuringA2.push(...state.drainInboundMessages());
        return { status: 'success', output: `done-${eventId}` };
      },
      fakeWs: true,
    });
    try {
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);
      await deliverServerFrame(sockets[0], { type: 'register_ack', agent_id: 'dev-persist-c1t1', reconnect_token: 'reconn-c1t1' });

      // 1. Run evt-A #1 and queue an untagged message (must be stamped evt-A)
      const taskA1 = mod.handleTask(sockets[0], makeMsg({ task_id: 't-c1t1-A1', event_id: 'evt-A', prompt: 'evt-A 1' }));
      await flush();
      assert.equal(state.getCurrentTask()?.eventId, 'evt-A');

      await deliverServerFrame(sockets[0], {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'stamped evt-A entry',
      });
      runA1.resolve({ status: 'success', output: 'done-A1' });
      await taskA1;

      // 2. While idle, queue explicit evt-A (reject wake so it remains buffered) and foreign evt-B
      await deliverServerFrame(sockets[0], {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'explicit evt-A entry',
        event_id: 'evt-A',
      });
      const wakeRegA = sockets[0].sent.find((m) => m.type === 'wake_register');
      if (wakeRegA) {
        await deliverServerFrame(sockets[0], { type: 'wake_rejected', task_id: wakeRegA.task_id, reason: 'defer to task' });
      }
      await deliverServerFrame(sockets[0], {
        type: 'proactive_message',
        from: 'FRIDAY',
        content: 'foreign evt-B entry',
        event_id: 'evt-B',
      });

      // 3. Start evt-A #2 -> matching & stamped evt-A entries survive runTask pruning; evt-B does not
      await deliverServerFrame(sockets[0], makeMsg({ task_id: 't-c1t1-A2', event_id: 'evt-A', prompt: 'evt-A 2' }));
      assert.equal(calls.execute.length, 2);
      assert.deepEqual(
        drainedDuringA2.map((m) => ({ content: m.content, event_id: m.event_id })),
        [
          { content: 'stamped evt-A entry', event_id: 'evt-A' },
          { content: 'explicit evt-A entry', event_id: 'evt-A' },
        ],
        'C1-T1: both stamped evt-A and explicit evt-A inbound entries must survive runTask pruning for evt-A (and evt-B must be excluded)',
      );
    } finally {
      runA1.resolve({ status: 'success', output: 'cleanup' });
      restore();
    }
  });
});

describe('Round 8 R8-M1: late wake_ack in legacy timeout_compat mode does not busy/abort active wake task', () => {
  it('R8-M1: late wake_ack arriving in timeout_compat mode while state.getCurrentTask()?.taskId === msg.task_id does not emit busy/task_result or kill/abort task', async (t) => {
    wsHarness(t);
    const run = deferred();
    const killed = [];
    const { mod, state, sockets, calls, restore } = freshClient({
      env: { EVENT_ID: 'evt-own', AGENT_ROLE: 'developer', IDLE_TIMEOUT_MS: '120000', DARWIN_REG_NONCE: undefined },
      executeCLIStreaming: () => run.promise,
      fakeWs: true,
    });
    try {
      state.saveLastTaskContext({ eventId: 'evt-own', sessionId: 'sess-1', cwd: os.tmpdir() });
      mod.startWSClient('ws://brain.local/agent/ws');
      openSocket(sockets[0]);
      // Legacy register_ack without reconnect_token (and DARWIN_REG_NONCE unset) -> timeout_compat mode
      await deliverServerFrame(sockets[0], { type: 'register_ack', agent_id: 'dev-legacy' });
      assert.equal(state.getReconnectToken(), null);

      const wakePromise = mod.tryWake('FRIDAY', 'legacy compat wake', 'evt-own');
      await flush();
      const wakeReg = sockets[0].sent.find((m) => m.type === 'wake_register');
      assert.ok(wakeReg, 'wake_register must be sent');
      assert.equal(calls.execute.length, 0);

      // 5000ms timeout fires -> timeout_compat allows wake task to start running
      t.mock.timers.tick(5000);
      await flush();
      assert.equal(calls.execute.length, 1, 'timeout_compat must spawn active wake task');
      assert.equal(state.getCurrentTask()?.taskId, wakeReg.task_id, 'precondition: wake task must be current');

      const child = new EventEmitter();
      Object.assign(child, { exitCode: null, signalCode: null, kill: (s) => { killed.push(s); } });
      state.getCurrentTask().child = child;

      // Late wake_ack arrives while the timeout_compat wake task is actively running
      await deliverServerFrame(sockets[0], {
        type: 'wake_ack',
        task_id: wakeReg.task_id,
        task_token: 'late-compat-token',
      });

      const busyOrResultBusy = sockets[0].sent.filter(
        (m) => (m.type === 'busy' || (m.type === 'task_result' && m.status === 'busy')) && m.task_id === wakeReg.task_id,
      );
      assert.equal(
        busyOrResultBusy.length,
        0,
        'R8-M1: late wake_ack in timeout_compat mode for actively running wake task must NOT emit busy or task_result(busy)',
      );
      assert.equal(state.getCurrentTask()?.taskId, wakeReg.task_id, 'R8-M1: active wake task must NOT be aborted');
      assert.deepEqual(killed, [], 'R8-M1: active wake task child must NOT be killed');

      run.resolve({ status: 'success', output: 'compat-ok' });
      await wakePromise;
      const ownResults = resultsOf(sockets[0]).filter((m) => m.task_id === wakeReg.task_id);
      assert.equal(ownResults.length, 1);
      assert.equal(ownResults[0].status, 'success');
    } finally {
      run.resolve({ status: 'success', output: 'cleanup' });
      restore();
    }
  });
});
