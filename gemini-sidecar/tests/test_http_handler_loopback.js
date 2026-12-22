// gemini-sidecar/tests/test_http_handler_loopback.js
// @ai-rules:
// 1. [Pattern]: 4-Layer Farley ATDD executable specifications for s08-wake-validation (T20 loopback-only guard, T36 teammate_forward event_id check).
// 2. [Constraint]: Zero live sockets, Brain HTTP calls, or CLI spawns; heavy collaborators stubbed via require.cache with full restore in finally.
// 3. [Gotcha]: config.js reads EVENT_ID at load time -- freshHandler() reloads config/state/http-handler per env setup and restores cache + env.

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const { EventEmitter } = require('events');
const http = require('http');
const path = require('path');

const ROOT = path.join(__dirname, '..');
const resolveMod = (f) => require.resolve(path.join(ROOT, f));
const STUBBED = ['cli-executor.js', 'credentials.js', 'ws-client.js', 'claude-guard.js'];
const RELOADED = ['config.js', 'state.js', 'ws-utils.js', 'roles.js', 'http-handler.js'];

function freshHandler({ env = {}, tryWakeImpl } = {}) {
  const fullEnv = { EVENT_ID: undefined, AGENT_ROLE: 'developer', BRAIN_HTTP_URL: 'http://brain.local:8000', ...env };
  const saved = {};
  for (const [k, v] of Object.entries(fullEnv)) {
    saved[k] = process.env[k];
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }

  const clearCache = () => {
    for (const f of [...STUBBED, ...RELOADED]) delete require.cache[resolveMod(f)];
  };
  clearCache();

  const tryWakeCalls = [];
  const noop = () => {};
  const asyncNoop = async () => {};
  const stubs = {
    'cli-executor.js': { executeCLI: async () => ({ status: 'success', output: 'ok' }) },
    'credentials.js': {
      hasGitHubCredentials: () => false,
      discoverAndGenerateTokens: async () => ({}),
      setupGitCredentials: noop,
      setupGitHubTooling: noop,
      hasGitLabCredentials: () => false,
      readGitLabToken: () => '',
      setupGitLabCredentials: noop,
      setupGitLabTooling: noop,
      setupArgoCDMCP: asyncNoop,
      setupCLILogins: asyncNoop,
      setupRegistryCredentials: noop,
      setupRemoteK8sMCPs: noop,
      getRemoteClustersMeta: () => [],
      GITLAB_HOST: 'gitlab.test',
    },
    'ws-client.js': {
      tryWake: (...args) => {
        tryWakeCalls.push(args);
        return tryWakeImpl ? tryWakeImpl(...args) : Promise.resolve();
      },
    },
    'claude-guard.js': { claudeMergeGuard: async () => null },
  };
  for (const [f, exports] of Object.entries(stubs)) {
    const id = resolveMod(f);
    require.cache[id] = { id, filename: id, loaded: true, exports, children: [], paths: [] };
  }

  const httpHandler = require(resolveMod('http-handler.js'));
  const state = require(resolveMod('state.js'));

  const restore = () => {
    if (state.resetForTests) state.resetForTests();
    else state.clearCurrentTask();
    for (const [k, v] of Object.entries(saved)) {
      if (v === undefined) delete process.env[k];
      else process.env[k] = v;
    }
    clearCache();
  };

  return { httpHandler, state, tryWakeCalls, restore };
}

async function invokeRoute(httpHandler, { method = 'GET', url = '/health', remoteAddress = '127.0.0.1', body } = {}) {
  const req = new EventEmitter();
  req.method = method;
  req.url = url;
  req.headers = { host: 'localhost:9090' };
  req.socket = remoteAddress === null ? {} : { remoteAddress };

  let statusCode = 0;
  let headers = {};
  let rawBody = '';
  const res = {
    writeHead(code, hdrs = {}) {
      statusCode = code;
      headers = hdrs;
    },
    end(chunk = '') {
      rawBody += chunk;
    },
  };

  const pending = httpHandler.handleRequest(req, res);
  if (body !== undefined) {
    setImmediate(() => {
      req.emit('data', typeof body === 'string' ? body : JSON.stringify(body));
      req.emit('end');
    });
  }
  await pending;
  let json = null;
  try { json = JSON.parse(rawBody); } catch {}
  return { statusCode, headers, rawBody, json };
}

const NON_HEALTH_ROUTES = [
  { method: 'POST', url: '/callback', body: { type: 'message', content: 'hi' } },
  { method: 'POST', url: '/execute', body: { prompt: 'run' } },
  { method: 'GET', url: '/proxy/turns' },
  { method: 'GET', url: '/proxy/approval?eventId=evt-1' },
  { method: 'GET', url: '/proxy/active-events' },
  { method: 'GET', url: '/proxy/journal/svc' },
  { method: 'GET', url: '/proxy/service/svc' },
  { method: 'GET', url: '/proxy/topology/mermaid' },
  { method: 'POST', url: '/proxy/plan-step', body: { step: '1' } },
  { method: 'POST', url: '/proxy/tamper', body: {} },
  { method: 'POST', url: '/blackboard/sync-highwater', body: { highwater: 1 } },
  { method: 'GET', url: '/blackboard/turns' },
  { method: 'GET', url: '/blackboard/status' },
  { method: 'POST', url: '/hooks/pre-tool-use', body: { tool_name: 'Read' } },
  { method: 'POST', url: '/hooks/stop', body: { stop_hook_active: true } },
  { method: 'POST', url: '/hooks/session-start', body: {} },
  { method: 'GET', url: '/hook-status' },
  { method: 'GET', url: '/messages' },
  { method: 'GET', url: '/teammate-notes' },
  { method: 'GET', url: '/current-event' },
  { method: 'GET', url: '/current-mode' },
];

describe('s08-wake-validation: T20 loopback guard & T36 teammate_forward event_id check', () => {
  it('T20 (remoteCallback): non-loopback peers get 403 on every route except GET /health', async () => {
    const { httpHandler, restore } = freshHandler();
    try {
      for (const remoteAddress of ['10.0.0.5', '::ffff:10.0.0.5']) {
        const health = await invokeRoute(httpHandler, { method: 'GET', url: '/health', remoteAddress });
        assert.equal(health.statusCode, 200, `GET /health must stay exempt for ${remoteAddress}`);

        for (const route of NON_HEALTH_ROUTES) {
          const res = await invokeRoute(httpHandler, { ...route, remoteAddress });
          assert.equal(
            res.statusCode,
            403,
            `${route.method} ${route.url} from ${remoteAddress} must return 403 (got ${res.statusCode})`,
          );
        }
      }
    } finally {
      restore();
    }
  });

  it('T20: loopback addresses (127.0.0.1, ::1, ::ffff:127.0.0.1) are allowed across sidecar routes', async () => {
    const { httpHandler, restore } = freshHandler();
    try {
      const loopbackRoutes = [
        { method: 'GET', url: '/hook-status' },
        { method: 'GET', url: '/messages' },
        { method: 'GET', url: '/teammate-notes' },
        { method: 'GET', url: '/current-event' },
        { method: 'GET', url: '/current-mode' },
        { method: 'GET', url: '/blackboard/status' },
        { method: 'GET', url: '/blackboard/turns' },
        { method: 'GET', url: '/proxy/turns' },
        { method: 'POST', url: '/blackboard/sync-highwater', body: { highwater: 3 } },
        { method: 'POST', url: '/hooks/stop', body: { stop_hook_active: true } },
        { method: 'POST', url: '/callback', body: { type: 'result', content: 'done' } },
        { method: 'POST', url: '/execute', body: { prompt: 'hello' } },
      ];

      for (const remoteAddress of ['127.0.0.1', '::1', '::ffff:127.0.0.1']) {
        for (const route of loopbackRoutes) {
          const res = await invokeRoute(httpHandler, { ...route, remoteAddress });
          assert.equal(
            res.statusCode,
            200,
            `${route.method} ${route.url} from loopback ${remoteAddress} must succeed (got ${res.statusCode})`,
          );
        }
      }
    } finally {
      restore();
    }
  });

  it('T36 (teammateCrossEvent403): /callback teammate_forward with mismatched event_id returns 403 without pushing inbox or waking', async () => {
    const { httpHandler, state, tryWakeCalls, restore } = freshHandler({
      env: { EVENT_ID: 'evt-own' },
    });
    try {
      const res = await invokeRoute(httpHandler, {
        method: 'POST',
        url: '/callback',
        remoteAddress: '127.0.0.1',
        body: {
          type: 'teammate_forward',
          from: 'architect',
          content: 'cross-event note',
          event_id: 'evt-other',
        },
      });

      assert.equal(res.statusCode, 403, 'mismatched event_id on teammate_forward must return 403');
      assert.deepEqual(state.drainTeammateMessages(), [], 'must not pushTeammateMessage on event_id mismatch');
      assert.equal(tryWakeCalls.length, 0, 'must not call tryWake on event_id mismatch');
    } finally {
      restore();
    }
  });

  it('T36: /callback teammate_forward with matching event_id pushes message, invokes tryWake with event_id, and handles tryWake rejection', async () => {
    const { httpHandler, state, tryWakeCalls, restore } = freshHandler({
      env: { EVENT_ID: 'evt-own' },
      tryWakeImpl: () => Promise.reject(new Error('wake aborted')),
    });
    try {
      const res = await invokeRoute(httpHandler, {
        method: 'POST',
        url: '/callback',
        remoteAddress: '127.0.0.1',
        body: {
          type: 'teammate_forward',
          from: 'architect',
          content: 'own event note',
          event_id: 'evt-own',
        },
      });

      assert.equal(res.statusCode, 200);
      const msgs = state.drainTeammateMessages();
      assert.equal(msgs.length, 1);
      assert.equal(msgs[0].from, 'architect');
      assert.equal(msgs[0].content, 'own event note');
      assert.equal(tryWakeCalls.length, 1);
      assert.deepEqual(tryWakeCalls[0], ['architect', 'own event note', 'evt-own']);
      await new Promise((r) => setImmediate(r));
    } finally {
      restore();
    }
  });
});

describe('Batch A L-5: http-handler eventId validation & teammate_forward non-empty event_id', () => {
  it('L-5: /proxy/approval rejects invalid eventId (e.g. ../foo or non-[A-Za-z0-9_-]{1,128}) with 400 without calling Brain', async () => {
    const brainRequests = [];
    const brain = http.createServer((req, res) => {
      brainRequests.push(req.url);
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ approved: false }));
    });
    await new Promise((resolve) => brain.listen(0, '127.0.0.1', resolve));
    const { port } = brain.address();
    const { httpHandler, restore } = freshHandler({
      env: { BRAIN_HTTP_URL: `http://127.0.0.1:${port}` },
    });
    try {
      const invalidIds = ['../foo', 'foo/bar', 'bad event', 'a'.repeat(129), 'evt?x=1', 'evt%2f..'];
      for (const badId of invalidIds) {
        const res = await invokeRoute(httpHandler, {
          method: 'GET',
          url: `/proxy/approval?eventId=${encodeURIComponent(badId)}`,
          remoteAddress: '127.0.0.1',
        });
        assert.equal(
          res.statusCode,
          400,
          `GET /proxy/approval?eventId=${badId} must return 400 (got ${res.statusCode})`,
        );
      }
      assert.equal(brainRequests.length, 0, 'invalid eventId must be rejected before proxying to Brain');
    } finally {
      restore();
      await new Promise((resolve) => brain.close(resolve));
    }
  });

  it('L-5: /callback teammate_forward rejects missing, empty, or invalid body.event_id even when EVENT_ID is unset/empty', async () => {
    for (const envEventId of [undefined, '']) {
      const { httpHandler, state, tryWakeCalls, restore } = freshHandler({
        env: { EVENT_ID: envEventId },
      });
      try {
        for (const payload of [
          { type: 'teammate_forward', from: 'architect', content: 'missing event_id' },
          { type: 'teammate_forward', from: 'architect', content: 'empty event_id', event_id: '' },
        ]) {
          const res = await invokeRoute(httpHandler, {
            method: 'POST',
            url: '/callback',
            remoteAddress: '127.0.0.1',
            body: payload,
          });
          assert.ok(
            res.statusCode === 400 || res.statusCode === 403,
            `teammate_forward with event_id=${JSON.stringify(payload.event_id)} (EVENT_ID=${JSON.stringify(envEventId)}) must return 400 or 403 (got ${res.statusCode})`,
          );
        }

        const badFormat = await invokeRoute(httpHandler, {
          method: 'POST',
          url: '/callback',
          remoteAddress: '127.0.0.1',
          body: { type: 'teammate_forward', from: 'architect', content: 'traversal', event_id: '../foo' },
        });
        assert.equal(
          badFormat.statusCode,
          400,
          `teammate_forward with invalid event_id '../foo' must return 400 (got ${badFormat.statusCode})`,
        );

        assert.deepEqual(state.drainTeammateMessages(), [], 'rejected teammate_forward must not push message');
        assert.equal(tryWakeCalls.length, 0, 'rejected teammate_forward must not call tryWake');
      } finally {
        restore();
      }
    }
  });
});

describe('Round 9 R9-L1: http-handler path-segment & query validation on /proxy/journal, /proxy/service, and /proxy/turns', () => {
  it('R9-L1: rejects invalid segments/since with 400 without calling Brain, while valid /proxy/journal/svc-1, /proxy/service/svc-1, and /proxy/turns?since=5 forward normally', async () => {
    const brainRequests = [];
    const brain = http.createServer((req, res) => {
      brainRequests.push(req.url);
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ ok: true }));
    });
    await new Promise((resolve) => brain.listen(0, '127.0.0.1', resolve));
    const { port } = brain.address();
    const { httpHandler, state, restore } = freshHandler({
      env: { BRAIN_HTTP_URL: `http://127.0.0.1:${port}`, AGENT_ROLE: 'developer' },
    });
    try {
      state.setCurrentTask({ eventId: 'evt-r9-l1', taskId: 't-r9-l1', role: 'developer' });

      const invalidUrls = [
        '/proxy/journal/foo..bar',
        '/proxy/journal/a/b',
        '/proxy/service/foo%2Fbar',
        '/proxy/service/foo/bar',
        '/proxy/turns?since=1%26evil',
      ];
      for (const badUrl of invalidUrls) {
        const res = await invokeRoute(httpHandler, {
          method: 'GET',
          url: badUrl,
          remoteAddress: '127.0.0.1',
        });
        assert.equal(
          res.statusCode,
          400,
          `R9-L1: GET ${badUrl} must return 400 (got ${res.statusCode})`,
        );
      }
      assert.equal(brainRequests.length, 0, 'R9-L1: invalid proxy parameters must NOT forward to Brain');

      // Positive controls: valid requests forward normally
      const validCases = [
        { url: '/proxy/journal/svc-1', expectedBrainUrl: '/api/journal/svc-1' },
        { url: '/proxy/service/svc-1', expectedBrainUrl: '/topology/service/svc-1' },
        { url: '/proxy/turns?since=5', expectedBrainUrl: '/queue/evt-r9-l1/turns?role=developer&since=5' },
      ];
      for (const { url, expectedBrainUrl } of validCases) {
        const res = await invokeRoute(httpHandler, {
          method: 'GET',
          url,
          remoteAddress: '127.0.0.1',
        });
        assert.equal(res.statusCode, 200, `R9-L1 positive control: GET ${url} must return 200 (got ${res.statusCode})`);
        assert.equal(
          brainRequests[brainRequests.length - 1],
          expectedBrainUrl,
          `R9-L1 positive control: GET ${url} must forward to ${expectedBrainUrl}`,
        );
      }
    } finally {
      restore();
      await new Promise((resolve) => brain.close(resolve));
    }
  });
});

describe('Round 11 R10-L2: /proxy/journal exact-or-slash prefix boundary', () => {
  it('R10-L2: GET /proxy/journalFoo returns 404 without forwarding /api/journal/Foo to Brain (while /proxy/journal and /proxy/journal/svc-1 still forward)', async () => {
    const brainRequests = [];
    const brain = http.createServer((req, res) => {
      brainRequests.push(req.url);
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ ok: true }));
    });
    await new Promise((resolve) => brain.listen(0, '127.0.0.1', resolve));
    const { port } = brain.address();
    const { httpHandler, restore } = freshHandler({
      env: { BRAIN_HTTP_URL: `http://127.0.0.1:${port}`, AGENT_ROLE: 'developer' },
    });
    try {
      const badRes = await invokeRoute(httpHandler, {
        method: 'GET',
        url: '/proxy/journalFoo',
        remoteAddress: '127.0.0.1',
      });
      assert.equal(badRes.statusCode, 404, `R10-L2: GET /proxy/journalFoo must return 404 (got ${badRes.statusCode})`);
      assert.equal(brainRequests.length, 0, 'R10-L2: /proxy/journalFoo must NOT forward to Brain');

      // Positive controls
      const rootRes = await invokeRoute(httpHandler, { method: 'GET', url: '/proxy/journal', remoteAddress: '127.0.0.1' });
      assert.equal(rootRes.statusCode, 200);
      assert.equal(brainRequests[0], '/api/journal/');

      const svcRes = await invokeRoute(httpHandler, { method: 'GET', url: '/proxy/journal/svc-1', remoteAddress: '127.0.0.1' });
      assert.equal(svcRes.statusCode, 200);
      assert.equal(brainRequests[1], '/api/journal/svc-1');
    } finally {
      restore();
      await new Promise((resolve) => brain.close(resolve));
    }
  });
});
