// gemini-sidecar/tests/test_ws_server_work_style.js
// @ai-rules:
// 1. [Constraint]: Test-only. Legacy ws-server `task` path must register work_style in state during execution (R2-4).
// 2. [Pattern]: cli-executor + credentials are stubbed via require.cache; no network, no CLI spawn.
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const path = require('path');
const EventEmitter = require('events');

const root = path.resolve(__dirname, '..');
const stub = (name, exports) => {
  const id = require.resolve(path.join(root, name));
  require.cache[id] = { id, filename: id, loaded: true, exports };
};
const noop = () => {};
const asyncNoop = async () => {};
let observed = null;
stub('credentials.js', {
  hasGitHubCredentials: () => false, discoverAndGenerateTokens: asyncNoop, setupGitCredentials: noop,
  setupGitHubTooling: noop, hasGitLabCredentials: () => false, readGitLabToken: noop, setupGitLabCredentials: noop,
  setupGitLabTooling: noop, setupArgoCDMCP: asyncNoop, setupCLILogins: asyncNoop, setupRegistryCredentials: noop,
  setupRemoteK8sMCPs: noop, GITLAB_HOST: 'x', hasJenkinsCredentials: () => false, setupJenkinsMCP: asyncNoop,
  hasGoogleServiceAccount: () => false, setupGoogleAuthForAgy: asyncNoop,
});
stub('event-transport.js', { ensureEventDocument: asyncNoop });
const state = require(path.join(root, 'state.js'));
stub('cli-executor.js', {
  executeCLIStreaming: async () => { observed = state.resolveWorkStyle(); return { status: 'ok', output: 'done' }; },
});
const { setupWSServer } = require(path.join(root, 'ws-server.js'));

describe('ws-server work style (R2-4)', () => {
  it('resolves atdd_green during the task and resets afterwards', async () => {
    delete process.env.DARWIN_WORK_STYLE;
    const wss = new EventEmitter();
    setupWSServer(wss);
    const ws = new EventEmitter();
    ws.readyState = 1;
    ws.send = noop;
    wss.emit('connection', ws);
    ws.emit('message', JSON.stringify({ type: 'task', event_id: 'e1', prompt: 'p', role: 'developer', work_style: 'atdd_green' }));
    for (let i = 0; i < 50 && state.getCurrentTask() !== null && observed === null; i++) await new Promise(r => setTimeout(r, 10));
    for (let i = 0; i < 50 && state.getCurrentTask(); i++) await new Promise(r => setTimeout(r, 10));
    assert.equal(observed, 'atdd_green');
    assert.equal(state.getCurrentTask(), null);
    assert.equal(state.resolveWorkStyle(), 'autonomous');
  });
});

describe('T-15: ws-server poisoned and output fallback handling', () => {
  it('result.status === "failed" with poisoned: true sends output: stderr and poisoned: true', async () => {
    let observed = null;
    const root = require('path').resolve(__dirname, '..');
    
    // override the cli-executor mock for this test
    const id = require.resolve(require('path').join(root, 'cli-executor.js'));
    const oldExports = require.cache[id].exports;
    require.cache[id].exports = {
      ...oldExports,
      executeCLIStreaming: async () => ({ status: 'failed', output: '', stderr: 'fatal err', poisoned: true })
    };
    
    const wsId = require.resolve(require('path').join(root, 'ws-server.js'));
    delete require.cache[wsId];
    const { setupWSServer } = require(wsId);
    
    const wss = new (require('events').EventEmitter)();
    setupWSServer(wss);
    
    try {
      const ws = new (require('events').EventEmitter)();
      ws.readyState = 1;
      ws.send = (data) => { observed = JSON.parse(data); };
      wss.emit('connection', ws);
      ws.emit('message', JSON.stringify({ type: 'task', event_id: 'e1', prompt: 'p', role: 'developer' }));
      
      for (let i = 0; i < 50 && observed === null; i++) await new Promise(r => setTimeout(r, 10));
      
      const assert = require('node:assert/strict');
      assert.ok(observed);
      assert.equal(observed.type, 'result');
      assert.equal(observed.status, 'failed');
      assert.equal(observed.poisoned, true);
      assert.equal(observed.output, 'fatal err');
    } finally {
      require.cache[id].exports = oldExports;
      delete require.cache[wsId];
    }
  });

  it('result.status === "success" with poisoned: false leaves output empty and poisoned: false', async () => {
    let observed = null;
    const root = require('path').resolve(__dirname, '..');
    
    const id = require.resolve(require('path').join(root, 'cli-executor.js'));
    const oldExports = require.cache[id].exports;
    require.cache[id].exports = {
      ...oldExports,
      executeCLIStreaming: async () => ({ status: 'success', output: '', stderr: 'non-fatal stderr', poisoned: false })
    };
    
    const wsId = require.resolve(require('path').join(root, 'ws-server.js'));
    delete require.cache[wsId];
    const { setupWSServer } = require(wsId);
    
    const wss = new (require('events').EventEmitter)();
    setupWSServer(wss);
    
    try {
      const ws = new (require('events').EventEmitter)();
      ws.readyState = 1;
      ws.send = (data) => { observed = JSON.parse(data); };
      wss.emit('connection', ws);
      ws.emit('message', JSON.stringify({ type: 'task', event_id: 'e1', prompt: 'p', role: 'developer' }));
      
      for (let i = 0; i < 50 && observed === null; i++) await new Promise(r => setTimeout(r, 10));
      
      const assert = require('node:assert/strict');
      assert.ok(observed);
      assert.equal(observed.type, 'result');
      assert.equal(observed.status, 'success');
      assert.equal(observed.poisoned, false);
      assert.equal(observed.output, '');
    } finally {
      require.cache[id].exports = oldExports;
      delete require.cache[wsId];
    }
  });

  it('executeCLIStreaming rejects after state.markPoisoned sends type: error, poisoned: true', async () => {
    let observed = null;
    const root = require('path').resolve(__dirname, '..');
    const state = require(require('path').join(root, 'state.js'));
    
    const id = require.resolve(require('path').join(root, 'cli-executor.js'));
    const oldExports = require.cache[id].exports;
    require.cache[id].exports = {
      ...oldExports,
      executeCLIStreaming: async () => {
        state.markPoisoned('eagain');
        throw new Error('spawn EAGAIN');
      }
    };
    
    const wsId = require.resolve(require('path').join(root, 'ws-server.js'));
    delete require.cache[wsId];
    const { setupWSServer } = require(wsId);
    
    const wss = new (require('events').EventEmitter)();
    setupWSServer(wss);
    
    try {
      const ws = new (require('events').EventEmitter)();
      ws.readyState = 1;
      ws.send = (data) => { observed = JSON.parse(data); };
      wss.emit('connection', ws);
      ws.emit('message', JSON.stringify({ type: 'task', event_id: 'e1', prompt: 'p', role: 'developer' }));
      
      for (let i = 0; i < 50 && observed === null; i++) await new Promise(r => setTimeout(r, 10));
      
      const assert = require('node:assert/strict');
      assert.ok(observed);
      assert.equal(observed.type, 'error');
      assert.equal(observed.poisoned, true);
    } finally {
      require.cache[id].exports = oldExports;
      delete require.cache[wsId];
      if (state.resetForTests) state.resetForTests();
    }
  });
});
