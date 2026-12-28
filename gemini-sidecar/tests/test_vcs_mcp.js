// gemini-sidecar/tests/test_vcs_mcp.js
// @ai-rules:
// 1. [Constraint]: Test-only ATDD harness for DarwinVCS stdio MCP (T-11, T-12, T-13, D-2, D-3).
// 2. [Pattern]: Uses Node 22 built-ins only (node:test, node:assert/strict, node:https, node:child_process). Zero npm deps.
// 3. [Contract]: Loads ../vcs-mcp*.js lazily per test so every scenario reports clean RED status before implementation.
// 4. [Security]: Never sets NODE_TLS_REJECT_UNAUTHORIZED=0; uses ephemeral openssl cert for loopback TLS tests.
'use strict';

const { describe, it, before, after, beforeEach, afterEach } = require('node:test');
const assert = require('node:assert/strict');
const { spawn, execFileSync } = require('node:child_process');
const fs = require('node:fs');
const https = require('node:https');
const os = require('node:os');
const path = require('node:path');
const readline = require('node:readline');

const SIDECAR_DIR = path.resolve(__dirname, '..');
const VCS_MCP_PATH = path.join(SIDECAR_DIR, 'vcs-mcp.js');
const VCS_GUARD_PATH = path.join(SIDECAR_DIR, 'vcs-mcp-guard.js');
const VCS_GITHUB_PATH = path.join(SIDECAR_DIR, 'vcs-mcp-github.js');
const VCS_GITLAB_PATH = path.join(SIDECAR_DIR, 'vcs-mcp-gitlab.js');

const EXPECTED_TOOLS = [
  'get_pr_summary',
  'list_pr_comments',
  'post_pr_comment',
  'reply_to_review_comment',
  'get_mr_summary',
  'list_mr_notes',
  'post_mr_note',
];

const FIVE_MIB_PLUS = 5 * 1024 * 1024 + 1024;
const VALID_SHA = 'a'.repeat(40);
const FUTURE_ISO = new Date(Date.now() + 3600_000).toISOString();
const PAST_ISO = new Date(Date.now() - 3600_000).toISOString();
// Runtime-joined prefixes avoid GitHub Push Protection (GH013) false positives on synthetic fixtures.
const glTok = (s) => 'glpat-' + s;
const ghTok = (prefix, s) => prefix + '_' + s;

function freshRequire(modulePath) {
  const resolved = require.resolve(modulePath);
  delete require.cache[resolved];
  return require(resolved);
}

function clearVcsCache() {
  for (const p of [VCS_MCP_PATH, VCS_GUARD_PATH, VCS_GITHUB_PATH, VCS_GITLAB_PATH]) {
    try { delete require.cache[require.resolve(p)]; } catch { /* not cached or missing */ }
  }
}

function withEnv(overrides, fn) {
  const saved = {};
  for (const [k, v] of Object.entries(overrides)) {
    saved[k] = process.env[k];
    if (v === undefined) delete process.env[k];
    else process.env[k] = v;
  }
  const restore = () => {
    for (const [k, v] of Object.entries(saved)) {
      if (v === undefined) delete process.env[k];
      else process.env[k] = v;
    }
  };
  try {
    const out = fn();
    if (out && typeof out.finally === 'function') return out.finally(restore);
    restore();
    return out;
  } catch (err) {
    restore();
    throw err;
  }
}

function hasOpenssl() {
  try {
    execFileSync('openssl', ['version'], { stdio: 'ignore' });
    return true;
  } catch {
    return false;
  }
}

function generateSelfSignedCert(dir) {
  const keyPath = path.join(dir, 'key.pem');
  const certPath = path.join(dir, 'cert.pem');
  execFileSync('openssl', [
    'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
    '-keyout', keyPath,
    '-out', certPath,
    '-days', '1',
    '-subj', '/CN=localhost',
    '-addext', 'subjectAltName=DNS:localhost,IP:127.0.0.1,IP:::1',
  ], { stdio: 'ignore' });
  return { key: fs.readFileSync(keyPath), cert: fs.readFileSync(certPath) };
}

function startTlsServer(tlsOpts, host, handler) {
  return new Promise((resolve, reject) => {
    const server = https.createServer(tlsOpts, handler);
    server.on('error', reject);
    server.listen(0, host, () => {
      const addr = server.address();
      resolve({
        server,
        port: addr.port,
        close: () => new Promise((res) => server.close(() => res())),
      });
    });
  });
}

function interceptGitHubHttps(targetPort, caPem, onAttempt) {
  const origRequest = https.request;
  https.request = function patchedRequest(arg1, arg2, arg3) {
    let urlObj = null;
    let opts = {};
    let cb;
    if (typeof arg1 === 'string' || arg1 instanceof URL) {
      urlObj = new URL(String(arg1));
      if (typeof arg2 === 'function') {
        cb = arg2;
      } else {
        opts = { ...(arg2 || {}) };
        cb = arg3;
      }
    } else {
      opts = { ...(arg1 || {}) };
      cb = arg2;
    }
    const rawHost = String(urlObj ? urlObj.hostname : (opts.hostname || opts.host || '')).replace(/:\d+$/, '');
    if (rawHost === 'api.github.com') {
      const targetPath = urlObj ? (urlObj.pathname + urlObj.search) : (opts.path || '/');
      assert.notEqual(opts.rejectUnauthorized, false, 'GitHub client must never disable TLS verification');
      assert.notEqual(opts.agent?.options?.rejectUnauthorized, false, 'GitHub client agent must never disable TLS verification');
      if (onAttempt) {
        onAttempt({
          hostname: rawHost,
          path: targetPath,
          method: opts.method || 'GET',
          headers: opts.headers || {},
        });
      }
      const redirected = {
        ...opts,
        hostname: '127.0.0.1',
        port: targetPort,
        path: targetPath,
        ca: caPem,
        servername: '127.0.0.1',
      };
      delete redirected.host;
      delete redirected.agent;
      return origRequest.call(https, redirected, cb);
    }
    return origRequest.apply(https, arguments);
  };
  return () => { https.request = origRequest; };
}

function writeTokenMap(dir, name, obj, mode = 0o600) {
  const filePath = path.join(dir, name);
  const content = typeof obj === 'string' ? obj : JSON.stringify(obj, null, 2);
  fs.writeFileSync(filePath, content, { mode });
  fs.chmodSync(filePath, mode);
  return filePath;
}

function parseToolText(res) {
  assert.ok(res && Array.isArray(res.content) && res.content.length > 0, 'MCP response must have content array');
  return res.content[0].text;
}

function parseToolJson(res) {
  return JSON.parse(parseToolText(res));
}

function spawnVcsServer(envOverrides = {}) {
  const env = { ...process.env };
  delete env.GH_TOKEN_MAP_PATH;
  delete env.GITLAB_HOST;
  delete env.GITLAB_TOKEN;
  delete env.GITLAB_TOKEN_PATH;
  Object.assign(env, envOverrides);

  const child = spawn(process.execPath, [VCS_MCP_PATH], {
    env,
    stdio: ['pipe', 'pipe', 'pipe'],
  });
  const rl = readline.createInterface({ input: child.stdout });
  const queue = [];
  const waiters = [];
  let stderr = '';
  let exitInfo = null;

  rl.on('line', (line) => {
    if (waiters.length) waiters.shift().resolve(line);
    else queue.push(line);
  });
  child.stderr.on('data', (chunk) => { stderr += chunk.toString(); });
  child.once('exit', (code, signal) => {
    exitInfo = { code, signal };
    while (waiters.length) {
      waiters.shift().reject(new Error(`MCP process exited early (code=${code}, signal=${signal}): ${stderr.trim()}`));
    }
  });

  return {
    child,
    stderr: () => stderr,
    send: (obj) => {
      if (child.stdin.writable) child.stdin.write(JSON.stringify(obj) + '\n');
    },
    nextLine: (timeoutMs = 5000) => {
      if (queue.length) return Promise.resolve(queue.shift());
      if (exitInfo) {
        return Promise.reject(new Error(`MCP process exited early (code=${exitInfo.code}, signal=${exitInfo.signal}): ${stderr.trim()}`));
      }
      return new Promise((resolve, reject) => {
        const timer = setTimeout(
          () => reject(new Error(`timed out waiting for MCP line (stderr: ${stderr})`)),
          timeoutMs,
        );
        waiters.push({
          resolve: (line) => { clearTimeout(timer); resolve(line); },
          reject: (err) => { clearTimeout(timer); reject(err); },
        });
      });
    },
    stop: () => {
      try { child.stdin.end(); } catch { /* ignore */ }
      try { child.kill(); } catch { /* ignore */ }
    },
  };
}

describe('DarwinVCS exports, modularity, and lazy stdio startup (D-2, T-11)', () => {
  const children = [];

  beforeEach(() => clearVcsCache());
  afterEach(() => {
    while (children.length) children.pop().stop();
    clearVcsCache();
  });

  it('exports TOOLS (exact 7 tools) and handleToolCall from vcs-mcp.js', () => {
    const mod = freshRequire(VCS_MCP_PATH);
    assert.ok(Array.isArray(mod.TOOLS), 'TOOLS must be an array');
    assert.equal(typeof mod.handleToolCall, 'function', 'handleToolCall must be a function');
    assert.deepEqual(mod.TOOLS.map((t) => t.name), EXPECTED_TOOLS);
  });

  it('keeps each vcs-mcp*.js module strictly <= 100 lines', () => {
    for (const filePath of [VCS_MCP_PATH, VCS_GUARD_PATH, VCS_GITHUB_PATH, VCS_GITLAB_PATH]) {
      assert.ok(fs.existsSync(filePath), `missing module: ${path.basename(filePath)}`);
      const content = fs.readFileSync(filePath, 'utf8');
      const lineCount = (content.match(/\n/g) || []).length;
      assert.ok(lineCount <= 100, `${path.basename(filePath)} has ${lineCount} lines (must be <= 100)`);
    }
  });

  it('loads vcs-mcp-github.js and vcs-mcp-gitlab.js lazily with zero required env vars', () => {
    withEnv({ GH_TOKEN_MAP_PATH: undefined, GITLAB_HOST: undefined, GITLAB_TOKEN: undefined, GITLAB_TOKEN_PATH: undefined }, () => {
      assert.doesNotThrow(() => freshRequire(VCS_GITHUB_PATH));
      assert.doesNotThrow(() => freshRequire(VCS_GITLAB_PATH));
    });
  });

  it('responds cleanly to JSON-RPC initialize and tools/list with neither GH_TOKEN_MAP_PATH nor GITLAB_HOST', async () => {
    const srv = spawnVcsServer();
    children.push(srv);

    srv.send({ jsonrpc: '2.0', id: 1, method: 'initialize', params: {} });
    const initResp = JSON.parse(await srv.nextLine());
    assert.equal(initResp.id, 1);
    assert.equal(initResp.result.protocolVersion, '2024-11-05');
    assert.deepEqual(initResp.result.capabilities, { tools: {} });
    assert.equal(initResp.result.serverInfo.name, 'DarwinVCS');

    srv.send({ jsonrpc: '2.0', id: 2, method: 'tools/list' });
    const listResp = JSON.parse(await srv.nextLine());
    assert.equal(listResp.id, 2);
    assert.deepEqual(listResp.result.tools.map((t) => t.name), EXPECTED_TOOLS);
    assert.equal(srv.child.exitCode, null);
  });

  it('returns { isError: true } for unknown tool without crashing stdio process', async () => {
    const srv = spawnVcsServer();
    children.push(srv);

    srv.send({ jsonrpc: '2.0', id: 3, method: 'tools/call', params: { name: 'merge_pr', arguments: {} } });
    const resp = JSON.parse(await srv.nextLine());
    assert.equal(resp.id, 3);
    assert.equal(resp.result.isError, true);
    assert.match(parseToolText(resp.result), /unknown/i);
    assert.equal(srv.child.exitCode, null);
  });

  it('ignores blank lines, returns -32700 for malformed JSON, and exits 0 on stdin EOF', async () => {
    const srv = spawnVcsServer();
    children.push(srv);

    srv.child.stdin.write('   \n\n{not-valid-json\n');
    const errResp = JSON.parse(await srv.nextLine());
    assert.equal(errResp.jsonrpc, '2.0');
    assert.equal(errResp.id, null);
    assert.equal(errResp.error?.code, -32700);
    assert.match(errResp.error?.message || '', /parse error/i);

    srv.send({ jsonrpc: '2.0', id: 4, method: 'tools/list' });
    const listResp = JSON.parse(await srv.nextLine());
    assert.equal(listResp.id, 4);
    assert.equal(listResp.result.tools.length, 7);

    const exitCode = await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('MCP process did not exit on stdin EOF')), 3000);
      srv.child.once('exit', (code) => { clearTimeout(timer); resolve(code); });
      srv.child.stdin.end();
    });
    assert.equal(exitCode, 0);
  });
});

describe('DarwinVCS guard and payload safety (vcs-mcp-guard.js, D-3, T-12, T-13)', () => {
  let tmpDir;

  beforeEach(() => {
    clearVcsCache();
    tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'darwin-vcs-guard-'));
  });

  afterEach(() => {
    fs.rmSync(tmpDir, { recursive: true, force: true });
    clearVcsCache();
  });

  it('exports hasUnsafeVcsCommand, redactTokens, and safeReadSecretFile', () => {
    const guard = freshRequire(VCS_GUARD_PATH);
    assert.equal(typeof guard.hasUnsafeVcsCommand, 'function');
    assert.equal(typeof guard.redactTokens, 'function');
    assert.equal(typeof guard.safeReadSecretFile, 'function');
  });

  it('allows benign code comments and prose (D-3, T-12)', () => {
    const { hasUnsafeVcsCommand } = freshRequire(VCS_GUARD_PATH);
    const benign = [
      '@staticmethod\ndef helper(): pass',
      '@pytest.mark.parametrize("x", [1, 2])',
      'Checked /merge-status and all checks are green.',
      '[nit] fix indentation before merge',
      'See [link](https://example.com/merge)',
      '"quote" with /lgtm-check reference',
      '{not json}',
      '@ai-rules verified',
      'Discussed /approve-policy in triage',
    ];
    for (const text of benign) {
      assert.equal(hasUnsafeVcsCommand(text), false, `false positive on benign comment: ${JSON.stringify(text)}`);
    }
  });

  it('blocks all quick-action, Prow, case, whitespace, ZW, BOM, CRLF, and line-separator variants (T-13)', () => {
    const { hasUnsafeVcsCommand } = freshRequire(VCS_GUARD_PATH);
    const blocked = [
      '/merge',
      '/MERGE',
      '/auto_merge',
      '/approve',
      '/unapprove',
      '/lgtm',
      '/ok-to-test',
      '/hold cancel',
      '/hold\t\u00a0cancel',
      '/unhold',
      '/override',
      '/rebase',
      '/close',
      '/reopen',
      '/ready',
      '/draft',
      '/target_branch',
      '/cherry_pick',
      '/cherry-pick',
      '\u200b/merge',
      '\ufeff/approve',
      'ok\r\n/lgtm',
      'ok\u2028/merge',
      'ok\u2029/lgtm',
      'ok\u0085/merge',
      'ok\x0b/merge',
      '/\u2061merge',
      '/\x00merge',
      'ok\x0c/merge',
      '  \t\u00a0/Rebase',
      '\u2002/merge',
      '\u3000/merge',
      '\u2003/lgtm',
      '\n\u2009/approve',
      '/hold\u2002cancel',
    ];
    for (const payload of blocked) {
      assert.equal(hasUnsafeVcsCommand(payload), true, `missed unsafe payload: ${JSON.stringify(payload)}`);
    }
    assert.equal(hasUnsafeVcsCommand(null), true, 'null must fail closed');
    assert.equal(hasUnsafeVcsCommand(123), true, 'non-string must fail closed');
  });

  it('completes 65KB newline and \\u2002 floods in < 50ms (ReDoS guard, T-13)', () => {
    const { hasUnsafeVcsCommand } = freshRequire(VCS_GUARD_PATH);
    const flood = '\n'.repeat(65536 - 'benign tail'.length) + 'benign tail';
    const floodCmd = '\n'.repeat(65000) + '  /merge-status';
    const enSpaceFlood = '\u2002'.repeat(65000) + 'benign tail';
    const t0 = performance.now();
    assert.equal(hasUnsafeVcsCommand(flood), false);
    assert.equal(hasUnsafeVcsCommand(floodCmd), false);
    assert.equal(hasUnsafeVcsCommand(enSpaceFlood), false);
    assert.equal(hasUnsafeVcsCommand('\n'.repeat(65536) + 'benign tail'), true);
    const elapsedMs = performance.now() - t0;
    assert.ok(elapsedMs < 50, `hasUnsafeVcsCommand took ${elapsedMs.toFixed(1)}ms (budget < 50ms)`);
  });

  it('safeReadSecretFile strict mode rejects symlinks and group/world-readable modes', () => {
    const { safeReadSecretFile } = freshRequire(VCS_GUARD_PATH);
    const goodPath = path.join(tmpDir, 'token.json');
    fs.writeFileSync(goodPath, '{"ok":true}', { mode: 0o600 });
    fs.chmodSync(goodPath, 0o600);
    assert.equal(safeReadSecretFile(goodPath), '{"ok":true}');

    const linkPath = path.join(tmpDir, 'link.json');
    fs.symlinkSync(goodPath, linkPath);
    assert.throws(() => safeReadSecretFile(linkPath), /symlink/i);

    const openPath = path.join(tmpDir, 'open.json');
    fs.writeFileSync(openPath, '{"ok":true}', { mode: 0o644 });
    fs.chmodSync(openPath, 0o644);
    assert.throws(() => safeReadSecretFile(openPath), /mode|perm|readable|0600/i);
  });

  it('safeReadSecretFile isK8sSecret allows inside-parent symlink, rejects prefix-sibling, resolves symlinked parent', () => {
    const { safeReadSecretFile } = freshRequire(VCS_GUARD_PATH);
    const secretsRoot = path.join(tmpDir, 'secrets');
    const allowedParent = path.join(secretsRoot, 'gitlab');
    const siblingParent = path.join(secretsRoot, 'gitlab-evil');
    const dataDir = path.join(allowedParent, '..data');
    fs.mkdirSync(dataDir, { recursive: true });
    fs.mkdirSync(siblingParent, { recursive: true });

    const realToken = path.join(dataDir, 'token');
    fs.writeFileSync(realToken, glTok('inside'), { mode: 0o444 });
    fs.chmodSync(realToken, 0o444);
    const validLink = path.join(allowedParent, 'token');
    fs.symlinkSync(realToken, validLink);
    assert.equal(
      safeReadSecretFile(validLink, { isK8sSecret: true, allowedParent }),
      glTok('inside'),
    );

    const evilToken = path.join(siblingParent, 'token');
    fs.writeFileSync(evilToken, glTok('evil'), { mode: 0o444 });
    fs.chmodSync(evilToken, 0o444);
    const escapeLink = path.join(allowedParent, 'evil-token');
    fs.symlinkSync(evilToken, escapeLink);
    assert.throws(
      () => safeReadSecretFile(escapeLink, { isK8sSecret: true, allowedParent }),
      /outside|parent|boundary|allowed/i,
    );

    const parentLink = path.join(tmpDir, 'gitlab-parent-link');
    fs.symlinkSync(allowedParent, parentLink);
    assert.equal(
      safeReadSecretFile(path.join(parentLink, 'token'), { isK8sSecret: true, allowedParent: parentLink }),
      glTok('inside'),
    );
  });

  it('redactTokens strips ghp_*, gho_*, ghs_*, glpat-*, Bearer tokens, and extra raw secrets', () => {
    const { redactTokens } = freshRequire(VCS_GUARD_PATH);
    const raw = [
      ghTok('ghp', 'AlphaBeta1234567890'),
      ghTok('gho', 'GammaDelta0987654321'),
      ghTok('ghs', 'InstallTok5555566666'),
      glTok('GitLabSecretValue99'),
      'Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig',
      'custom=ultra-raw-secret-xyz',
    ].join(' ');
    const scrubbed = redactTokens(raw, ['ultra-raw-secret-xyz']);
    for (const secret of [
      ghTok('ghp', 'AlphaBeta1234567890'),
      ghTok('gho', 'GammaDelta0987654321'),
      ghTok('ghs', 'InstallTok5555566666'),
      glTok('GitLabSecretValue99'),
      'eyJhbGciOiJIUzI1NiJ9.payload.sig',
      'ultra-raw-secret-xyz',
    ]) {
      assert.ok(!scrubbed.includes(secret), `redactTokens leaked: ${secret}`);
    }
  });
});

describe('DarwinVCS GitHub multi-org client (vcs-mcp-github.js, T-11, T-13)', () => {
  const opensslOk = hasOpenssl();
  let tmpDir;
  let ghServer;
  let caPem;
  let restoreHttps;
  let requests;
  let routeHandler;

  before(async () => {
    if (!opensslOk) return;
    tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'darwin-vcs-gh-'));
    const tls = generateSelfSignedCert(tmpDir);
    caPem = tls.cert;
    ghServer = await startTlsServer(tls, '127.0.0.1', (req, res) => {
      let body = '';
      req.on('data', (c) => { body += c; });
      req.on('end', () => {
        const entry = { method: req.method, url: req.url, auth: req.headers.authorization || '', body };
        requests.push(entry);
        routeHandler(entry, req, res);
      });
    });
  });

  after(async () => {
    if (restoreHttps) restoreHttps();
    if (ghServer) await ghServer.close();
    if (tmpDir) fs.rmSync(tmpDir, { recursive: true, force: true });
  });

  beforeEach(() => {
    clearVcsCache();
    requests = [];
    routeHandler = (_entry, _req, res) => {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ ok: true }));
    };
    if (ghServer) restoreHttps = interceptGitHubHttps(ghServer.port, caPem);
  });

  afterEach(() => {
    if (restoreHttps) { restoreHttps(); restoreHttps = null; }
    clearVcsCache();
  });

  it('resolves mixed-case owner (Org-A -> org-a) and org-b tokens and combines PR + check-runs + status', { skip: !opensslOk }, async () => {
    const mapPath = writeTokenMap(tmpDir, 'gh-map.json', {
      'org-a': { token: ghTok('ghs', 'OrgAToken111111111'), installation_id: '1', expires_at: FUTURE_ISO },
      'org-b': { token: ghTok('ghs', 'OrgBToken222222222'), installation_id: '2', expires_at: FUTURE_ISO },
    });

    routeHandler = (entry, _req, res) => {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      if (entry.url.endsWith('/pulls/42')) {
        res.end(JSON.stringify({ number: 42, title: 'Fix TLS', head: { sha: VALID_SHA } }));
      } else if (entry.url.includes('/check-runs')) {
        res.end(JSON.stringify({ total_count: 150, check_runs: [{ name: 'ci', conclusion: 'success' }] }));
      } else if (entry.url.includes('/status')) {
        res.end(JSON.stringify({ state: 'success', total_count: 105, statuses: [{ context: 'gate', state: 'success' }] }));
      } else if (entry.url.includes('/issues/') && entry.url.includes('/comments')) {
        res.end(JSON.stringify([{ id: 10, user: { login: 'alice' }, body: 'Looks good', created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z' }]));
      } else if (entry.url.includes('/pulls/') && entry.url.includes('/comments')) {
        res.end(JSON.stringify([{ id: 20, user: { login: 'bob' }, body: 'R'.repeat(4050), path: 'src/a.js', original_line: 12, created_at: '2026-01-02T00:00:00Z', updated_at: '2026-01-02T00:00:00Z' }]));
      } else {
        res.end(JSON.stringify({ id: 99 }));
      }
    };

    await withEnv({ GH_TOKEN_MAP_PATH: mapPath }, async () => {
      const { handleToolCall } = freshRequire(VCS_MCP_PATH);
      const summary = await handleToolCall('get_pr_summary', { owner: 'Org-A', repo: 'repo-1', pull_number: 42 });
      assert.notEqual(summary.isError, true);
      const data = parseToolJson(summary);
      assert.equal(data.pr?.number ?? data.number, 42);
      assert.ok(data.check_runs || data.checkRuns, 'get_pr_summary must include check-runs');
      assert.equal(data.check_runs_total_count, 150);
      assert.equal(data.check_runs_truncated, true);
      assert.ok(data.status, 'get_pr_summary must include commit status');
      assert.equal(data.status.total_count, 105);
      assert.equal(data.status.truncated, true);
      assert.ok(requests.length >= 3, 'expected PR + check-runs + status calls');
      assert.ok(requests.every((r) => r.auth === `Bearer ${ghTok('ghs', 'OrgAToken111111111')}`));
      assert.ok(requests.some((r) => r.url.includes(`/commits/${VALID_SHA}/check-runs?per_page=100`)));
      assert.ok(requests.some((r) => r.url.includes(`/commits/${VALID_SHA}/status?per_page=100`)));

      requests.length = 0;
      const mismatch = await handleToolCall('get_pr_summary', { owner: 'Org-A', repo: 'repo-1', pull_number: 42, head_sha: 'b'.repeat(40) });
      assert.equal(mismatch.isError, true, 'mismatched head_sha must be rejected');
      assert.match(parseToolText(mismatch), /head_sha mismatch/i);
      const matchedUpper = await handleToolCall('get_pr_summary', { owner: 'Org-A', repo: 'repo-1', pull_number: 42, head_sha: VALID_SHA.toUpperCase() });
      assert.notEqual(matchedUpper.isError, true, 'matching uppercase head_sha must succeed');

      requests.length = 0;
      const comments = await handleToolCall('list_pr_comments', { owner: 'org-b', repo: 'repo-2', pull_number: 7, per_page: 1, page: 2 });
      assert.notEqual(comments.isError, true);
      assert.equal(requests.length, 2);
      assert.ok(requests.every((r) => r.auth === `Bearer ${ghTok('ghs', 'OrgBToken222222222')}`));
      assert.ok(requests.some((r) => r.url.includes('/issues/7/comments?per_page=1&page=2')));
      assert.ok(requests.some((r) => r.url.includes('/pulls/7/comments?per_page=1&page=2&sort=created&direction=desc')));
      const commentsData = parseToolJson(comments);
      assert.equal(commentsData.page, 2);
      assert.equal(commentsData.per_page, 1);
      assert.equal(commentsData.truncated, true);
      assert.equal(commentsData.issue_comments[0].id, 10);
      assert.equal(commentsData.issue_comments[0].user, 'alice');
      assert.equal(commentsData.review_comments[0].id, 20);
      assert.equal(commentsData.review_comments[0].path, 'src/a.js');
      assert.equal(commentsData.review_comments[0].line, 12);
      assert.ok(commentsData.review_comments[0].body.endsWith('... [truncated]'));

      requests.length = 0;
      const posted = await handleToolCall('post_pr_comment', {
        owner: 'Org-A',
        repo: 'repo-1',
        pull_number: 42,
        body: '@staticmethod checked /merge-status',
      });
      assert.notEqual(posted.isError, true, `post_pr_comment failed: ${parseToolText(posted)}`);
      assert.equal(requests.length, 1);
      assert.equal(requests[0].method, 'POST');
      assert.equal(requests[0].auth, `Bearer ${ghTok('ghs', 'OrgAToken111111111')}`);
      assert.match(requests[0].url, /\/issues\/42\/comments$/);

      requests.length = 0;
      const replied = await handleToolCall('reply_to_review_comment', {
        owner: 'org-b',
        repo: 'repo-2',
        pull_number: 7,
        comment_id: 55,
        body: '[nit] fixed in latest commit',
      });
      assert.notEqual(replied.isError, true, `reply_to_review_comment failed: ${parseToolText(replied)}`);
      assert.equal(requests.length, 1);
      assert.equal(requests[0].method, 'POST');
      assert.equal(requests[0].auth, `Bearer ${ghTok('ghs', 'OrgBToken222222222')}`);
      assert.match(requests[0].url, /\/pulls\/7\/comments\/55\/replies$/);
    });
  });

  it('rejects forbidden prototype keys and _default without falling back to _default', { skip: !opensslOk }, async () => {
    const mapPath = writeTokenMap(tmpDir, 'gh-proto.json', {
      _default: { token: ghTok('ghs', 'DefaultFallback999'), installation_id: '9', expires_at: '' },
    });
    await withEnv({ GH_TOKEN_MAP_PATH: mapPath }, async () => {
      const { handleToolCall } = freshRequire(VCS_MCP_PATH);
      for (const badOwner of ['__proto__', 'constructor', 'prototype', 'toString', 'valueOf', '_default']) {
        const res = await handleToolCall('list_pr_comments', { owner: badOwner, repo: 'r', pull_number: 1 });
        assert.equal(res.isError, true, `forbidden owner ${badOwner} must fail closed`);
        assert.equal(requests.length, 0, `forbidden owner ${badOwner} must not issue HTTP request`);
      }
    });
  });

  it('fails closed on expired org entry without falling back to valid _default', { skip: !opensslOk }, async () => {
    const mapPath = writeTokenMap(tmpDir, 'gh-exp.json', {
      'org-a': { token: ghTok('ghs', 'ExpiredOrgToken111'), installation_id: '1', expires_at: PAST_ISO },
      _default: { token: ghTok('ghs', 'DefaultFallback999'), installation_id: '9', expires_at: '' },
    });
    await withEnv({ GH_TOKEN_MAP_PATH: mapPath }, async () => {
      const { handleToolCall } = freshRequire(VCS_MCP_PATH);
      const res = await handleToolCall('list_pr_comments', { owner: 'org-a', repo: 'r', pull_number: 1 });
      assert.equal(res.isError, true);
      assert.equal(requests.length, 0);
    });
  });

  it('allows legacy _default with empty expires_at when org has no explicit entry', { skip: !opensslOk }, async () => {
    const mapPath = writeTokenMap(tmpDir, 'gh-default.json', {
      _default: { token: ghTok('ghs', 'LegacyDefault77777'), installation_id: '9', expires_at: '' },
    });
    await withEnv({ GH_TOKEN_MAP_PATH: mapPath }, async () => {
      const { handleToolCall } = freshRequire(VCS_MCP_PATH);
      const res = await handleToolCall('list_pr_comments', { owner: 'some-org', repo: 'r', pull_number: 5 });
      assert.notEqual(res.isError, true);
      assert.equal(requests.length, 2);
      assert.ok(requests.some((r) => r.url.includes('/issues/5/comments?per_page=50&page=1')));
      assert.ok(requests.some((r) => r.url.includes('/pulls/5/comments?per_page=50&page=1&sort=created&direction=desc')));
      assert.ok(requests.every((r) => r.auth === `Bearer ${ghTok('ghs', 'LegacyDefault77777')}`));
    });
  });

  it('sanitizes malformed JSON token map errors without leaking secret snippets', { skip: !opensslOk }, async () => {
    const mapPath = writeTokenMap(tmpDir, 'gh-bad.json', `{ "org-a": "${ghTok('ghp', 'LeakSnippetInBadJson99')}`);
    await withEnv({ GH_TOKEN_MAP_PATH: mapPath }, async () => {
      const { handleToolCall } = freshRequire(VCS_MCP_PATH);
      const res = await handleToolCall('list_pr_comments', { owner: 'org-a', repo: 'r', pull_number: 1 });
      assert.equal(res.isError, true);
      assert.ok(!parseToolText(res).includes(ghTok('ghp', 'LeakSnippetInBadJson99')));
    });
  });

  it('validates head_sha, pull_number, comment_id, body, and rejects CR/LF/NUL', { skip: !opensslOk }, async () => {
    const mapPath = writeTokenMap(tmpDir, 'gh-val.json', {
      'org-a': { token: ghTok('ghs', 'ValidToken12345678'), installation_id: '1', expires_at: FUTURE_ISO },
    });
    await withEnv({ GH_TOKEN_MAP_PATH: mapPath }, async () => {
      const { handleToolCall } = freshRequire(VCS_MCP_PATH);
      const badCalls = [
        ['get_pr_summary', { owner: 'org-a', repo: 'r', pull_number: 1, head_sha: 'abc123' }],
        ['get_pr_summary', { owner: 'org-a', repo: 'r', pull_number: 1, head_sha: 'z'.repeat(40) }],
        ['get_pr_summary', { owner: 'org-a', repo: 'r', pull_number: 0 }],
        ['get_pr_summary', { owner: 'org-a', repo: 'r', pull_number: -3 }],
        ['get_pr_summary', { owner: 'org-a', repo: 'r', pull_number: 1.5 }],
        ['get_pr_summary', { owner: 'org-a', repo: 'r', pull_number: Number.MAX_SAFE_INTEGER + 1 }],
        ['reply_to_review_comment', { owner: 'org-a', repo: 'r', pull_number: 1, comment_id: 0, body: 'ok' }],
        ['reply_to_review_comment', { owner: 'org-a', repo: 'r', pull_number: 1, comment_id: '5', body: 'ok' }],
        ['list_pr_comments', { owner: 'org-a\r\n', repo: 'r', pull_number: 1 }],
        ['list_pr_comments', { owner: 'org-a', repo: 'r\0x', pull_number: 1 }],
        ['post_pr_comment', { owner: 'org-a', repo: 'r', pull_number: 1, body: '' }],
        ['post_pr_comment', { owner: 'org-a', repo: 'r', pull_number: 1, body: 'x'.repeat(65537) }],
        ['post_pr_comment', { owner: 'org-a', repo: 'r', pull_number: 1, body: 'bad\0body' }],
        ['post_pr_comment', { owner: 'org-a', repo: 'r', pull_number: 1, body: '/merge' }],
        ['reply_to_review_comment', { owner: 'org-a', repo: 'r', pull_number: 1, comment_id: 9, body: 'ok\r\n/lgtm' }],
      ];
      for (const [toolName, args] of badCalls) {
        const res = await handleToolCall(toolName, args);
        assert.equal(res.isError, true, `expected validation failure for ${toolName}(${JSON.stringify(args).slice(0, 80)})`);
      }
      assert.equal(requests.length, 0);
    });
  });

  it('refuses 3xx redirect without forwarding Authorization', { skip: !opensslOk }, async () => {
    const mapPath = writeTokenMap(tmpDir, 'gh-redir.json', {
      'org-a': { token: ghTok('ghs', 'NoRedirectToken123'), installation_id: '1', expires_at: FUTURE_ISO },
    });
    routeHandler = (_entry, _req, res) => {
      res.writeHead(302, { Location: 'https://evil.example/collect' });
      res.end();
    };
    await withEnv({ GH_TOKEN_MAP_PATH: mapPath }, async () => {
      const { handleToolCall } = freshRequire(VCS_MCP_PATH);
      const res = await handleToolCall('list_pr_comments', { owner: 'org-a', repo: 'r', pull_number: 1 });
      assert.equal(res.isError, true);
      assert.equal(requests.length, 2, 'redirect must not be followed (only initial issue + review requests)');
      assert.ok(requests.every((r) => !r.url.includes('collect')), 'must not follow redirect location');
      assert.ok(!parseToolText(res).includes(ghTok('ghs', 'NoRedirectToken123')));
    });
  });
});

describe('DarwinVCS GitLab host-scoped TLS client (vcs-mcp-gitlab.js, T-11, T-13)', () => {
  const opensslOk = hasOpenssl();
  let tmpDir;
  let glServer;
  let otherServer;
  let requests;
  let glHandler;

  before(async () => {
    if (!opensslOk) return;
    tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'darwin-vcs-gl-'));
    const tls = generateSelfSignedCert(tmpDir);
    glServer = await startTlsServer(tls, '::1', (req, res) => {
      let body = '';
      req.on('data', (c) => { body += c; });
      req.on('end', () => {
        const entry = { method: req.method, url: req.url, token: req.headers['private-token'] || '', body };
        requests.push(entry);
        glHandler(entry, req, res);
      });
    });
    otherServer = await startTlsServer(tls, '127.0.0.1', (_req, res) => {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ wrongHost: true }));
    });
  });

  after(async () => {
    if (glServer) await glServer.close();
    if (otherServer) await otherServer.close();
    if (tmpDir) fs.rmSync(tmpDir, { recursive: true, force: true });
  });

  beforeEach(() => {
    clearVcsCache();
    requests = [];
    glHandler = (_entry, _req, res) => {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ iid: 12, title: 'MR title' }));
    };
  });

  afterEach(() => {
    assert.notEqual(process.env.NODE_TLS_REJECT_UNAUTHORIZED, '0', 'must never disable TLS globally');
    clearVcsCache();
  });

  it('connects to self-signed IPv6 GITLAB_HOST (both bare and bracketed URL) for all 3 MR tools', { skip: !opensslOk }, async () => {
    const token = glTok('TestSecretToken12345');
    glHandler = (entry, _req, res) => {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      if (entry.url.includes('/notes') && entry.method === 'GET') {
        res.end(JSON.stringify([{ id: 1, author: { username: 'reviewer' }, body: 'N'.repeat(4050), created_at: '2026-01-03T00:00:00Z', system: false }]));
      } else if (entry.url.includes('/notes') && entry.method === 'POST') {
        res.end(JSON.stringify({ id: 2, body: JSON.parse(entry.body).body }));
      } else if (entry.url.includes('/pipelines')) {
        res.end(JSON.stringify([{ id: 55, status: 'success' }]));
      } else {
        res.end(JSON.stringify({ iid: 12, title: 'Self-signed MR', merge_status: 'can_be_merged', head_pipeline: { id: 55, status: 'success' } }));
      }
    };

    for (const hostForm of [`[::1]:${glServer.port}`, `https://[::1]:${glServer.port}`]) {
      requests.length = 0;
      await withEnv({ GITLAB_HOST: hostForm, GITLAB_TOKEN: token, NODE_TLS_REJECT_UNAUTHORIZED: undefined }, async () => {
        const { handleToolCall } = freshRequire(VCS_MCP_PATH);
        const s = await handleToolCall('get_mr_summary', { project_id: 'group/proj', mr_iid: 12 });
        assert.notEqual(s.isError, true, `get_mr_summary failed for ${hostForm}: ${parseToolText(s)}`);
        assert.equal(parseToolJson(s).merge_status, 'can_be_merged');
        const n = await handleToolCall('list_mr_notes', { project_id: 'group/proj', mr_iid: 12, per_page: 1, page: 3 });
        assert.notEqual(n.isError, true, `list_mr_notes failed for ${hostForm}`);
        assert.ok(requests.some((r) => r.url.includes('/notes?per_page=1&page=3&sort=desc')));
        const notesData = parseToolJson(n);
        assert.equal(notesData.page, 3);
        assert.equal(notesData.per_page, 1);
        assert.equal(notesData.truncated, true);
        assert.equal(notesData.notes[0].author, 'reviewer');
        assert.equal(notesData.notes[0].system, false);
        assert.ok(notesData.notes[0].body.endsWith('... [truncated]'));
        const p = await handleToolCall('post_mr_note', { project_id: 'group/proj', mr_iid: 12, body: '@staticmethod ok /merge-status' });
        assert.notEqual(p.isError, true, `post_mr_note failed for ${hostForm}`);
        assert.ok(requests.every((r) => r.token === token));
        assert.notEqual(process.env.NODE_TLS_REJECT_UNAUTHORIZED, '0');
      });
    }
  });

  it('keeps TLS verification enabled for hosts/ports other than configured GITLAB_HOST', { skip: !opensslOk }, async () => {
    await withEnv({ GITLAB_HOST: `https://[::1]:${glServer.port}`, GITLAB_TOKEN: glTok('OtherHostTest0000') }, async () => {
      freshRequire(VCS_GITLAB_PATH);
      await assert.rejects(
        () => new Promise((resolve, reject) => {
          const req = https.request({ hostname: '127.0.0.1', port: otherServer.port, path: '/' }, (res) => {
            res.resume();
            res.on('end', resolve);
          });
          req.on('error', reject);
          req.end();
        }),
        /self[- ]signed|unable to verify|DEPTH_ZERO_SELF_SIGNED_CERT/i,
      );
    });
  });

  it('rejects invalid GITLAB_HOST forms and invalid project_id / mr_iid / comment payloads', { skip: !opensslOk }, async () => {
    const badHosts = [
      'http://[::1]:443',
      'https://gitlab.example?foo=bar',
      'https://gitlab.example#frag',
      'https://gitlab.example/api/v4',
      'https://user:pass@gitlab.example',
      'https://gitlab.example\r\n',
    ];
    for (const badHost of badHosts) {
      await withEnv({ GITLAB_HOST: badHost, GITLAB_TOKEN: glTok('BadHostTest12345') }, async () => {
        const { handleToolCall } = freshRequire(VCS_MCP_PATH);
        const res = await handleToolCall('get_mr_summary', { project_id: 'g/p', mr_iid: 1 });
        assert.equal(res.isError, true, `expected rejection for GITLAB_HOST=${JSON.stringify(badHost)}`);
      });
    }

    await withEnv({ GITLAB_HOST: `https://[::1]:${glServer.port}`, GITLAB_TOKEN: glTok('BadProjTest12345') }, async () => {
      const { handleToolCall } = freshRequire(VCS_MCP_PATH);
      for (const badProj of ['.', '..', 'group/../proj', 'group//proj', 'group/proj\r\n', 123]) {
        const res = await handleToolCall('get_mr_summary', { project_id: badProj, mr_iid: 1 });
        assert.equal(res.isError, true, `expected rejection for project_id=${JSON.stringify(badProj)}`);
      }
      const badNote = await handleToolCall('post_mr_note', { project_id: 'g/p', mr_iid: 1, body: '/merge' });
      assert.equal(badNote.isError, true);
      assert.equal(requests.length, 0);
    });
  });

  it('falls back to /secrets/gitlab/token when GITLAB_TOKEN_PATH is empty string', { skip: !opensslOk }, async () => {
    await withEnv({
      GITLAB_HOST: `https://[::1]:${glServer.port}`,
      GITLAB_TOKEN: undefined,
      GITLAB_TOKEN_PATH: '',
    }, async () => {
      const { handleToolCall } = freshRequire(VCS_MCP_PATH);
      const res = await handleToolCall('get_mr_summary', { project_id: 'g/p', mr_iid: 1 });
      assert.equal(res.isError, true);
      assert.match(parseToolText(res), /\/secrets\/gitlab/);
    });
  });

  it('refuses 3xx redirect and scrubs raw secrets from error responses', { skip: !opensslOk }, async () => {
    const secret = glTok('SuperSecretLeakCheck99');
    glHandler = (_entry, _req, res) => {
      res.writeHead(302, { Location: 'https://evil.example/steal' });
      res.end();
    };
    await withEnv({ GITLAB_HOST: `https://[::1]:${glServer.port}`, GITLAB_TOKEN: secret }, async () => {
      const { handleToolCall } = freshRequire(VCS_MCP_PATH);
      const redirRes = await handleToolCall('list_mr_notes', { project_id: 'g/p', mr_iid: 1 });
      assert.equal(redirRes.isError, true);
      assert.equal(requests.length, 1);
      assert.ok(!parseToolText(redirRes).includes(secret));
    });

    glHandler = (_entry, _req, res) => {
      res.writeHead(500, { 'Content-Type': 'text/plain' });
      res.end(`upstream failed with ${secret}`);
    };
    await withEnv({ GITLAB_HOST: `https://[::1]:${glServer.port}`, GITLAB_TOKEN: secret }, async () => {
      const { handleToolCall } = freshRequire(VCS_MCP_PATH);
      const errRes = await handleToolCall('list_mr_notes', { project_id: 'g/p', mr_iid: 1 });
      assert.equal(errRes.isError, true);
      assert.ok(!parseToolText(errRes).includes(secret));
    });
  });

  it('rejects self-signed cert when GITLAB_INSECURE_TLS=false and allows default host-scoped mode (cache keyed by env)', { skip: !opensslOk }, async () => {
    const { handleToolCall } = freshRequire(VCS_MCP_PATH);
    const baseEnv = {
      GITLAB_HOST: `https://[::1]:${glServer.port}`,
      GITLAB_TOKEN: glTok('TlsToggleTest0000'),
      GITLAB_CA_CERT_PATH: undefined,
    };
    await withEnv({ ...baseEnv, GITLAB_INSECURE_TLS: undefined }, async () => {
      const okRes = await handleToolCall('list_mr_notes', { project_id: 'g/p', mr_iid: 1 });
      assert.notEqual(okRes.isError, true, `default host-scoped TLS should allow self-signed cert: ${parseToolText(okRes)}`);
    });
    await withEnv({ ...baseEnv, GITLAB_INSECURE_TLS: 'false' }, async () => {
      const rejRes = await handleToolCall('list_mr_notes', { project_id: 'g/p', mr_iid: 1 });
      assert.equal(rejRes.isError, true, 'GITLAB_INSECURE_TLS=false must reject self-signed cert');
      assert.match(parseToolText(rejRes), /self[- ]signed|unable to verify|DEPTH_ZERO_SELF_SIGNED_CERT/i);
    });
    await withEnv({ ...baseEnv, GITLAB_INSECURE_TLS: undefined }, async () => {
      const okAgain = await handleToolCall('list_mr_notes', { project_id: 'g/p', mr_iid: 1 });
      assert.notEqual(okAgain.isError, true, `restored default TLS should succeed again: ${parseToolText(okAgain)}`);
    });
  });

  it('aborts cleanly to { isError: true } when raw response Buffer exceeds 5 MiB', { skip: !opensslOk }, async () => {
    glHandler = (_entry, _req, res) => {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(Buffer.alloc(FIVE_MIB_PLUS, 0x61));
    };
    await withEnv({ GITLAB_HOST: `https://[::1]:${glServer.port}`, GITLAB_TOKEN: glTok('CapTestToken0000') }, async () => {
      const { handleToolCall } = freshRequire(VCS_MCP_PATH);
      const res = await handleToolCall('list_mr_notes', { project_id: 'g/p', mr_iid: 1 });
      assert.equal(res.isError, true);
      assert.match(parseToolText(res), /5\s*MiB|size|limit|large|too big|cap/i);
    });
  });

  it('settles cleanly with Invalid JSON (HTTP 200) on non-JSON 200 OK HTML and rejects boolean GITLAB_SSL_VERIFY', { skip: !opensslOk }, async () => {
    glHandler = (_entry, _req, res) => {
      res.writeHead(200, { 'Content-Type': 'text/html' });
      res.end('<html><body>login</body></html>');
    };
    await withEnv({ GITLAB_HOST: `https://[::1]:${glServer.port}`, GITLAB_TOKEN: glTok('HtmlTestToken0000'), GITLAB_SSL_VERIFY: undefined, GITLAB_CA_CERT_PATH: undefined }, async () => {
      const { handleToolCall } = freshRequire(VCS_MCP_PATH);
      const res = await handleToolCall('list_mr_notes', { project_id: 'g/p', mr_iid: 1 });
      assert.equal(res.isError, true);
      assert.match(parseToolText(res), /Invalid JSON \(HTTP 200\)/);
    });
    for (const badVal of ['false', '0', 'no', 'off']) {
      await withEnv({ GITLAB_HOST: `https://[::1]:${glServer.port}`, GITLAB_TOKEN: glTok('SslFlagTest0000'), GITLAB_SSL_VERIFY: badVal, GITLAB_CA_CERT_PATH: undefined }, async () => {
        const { handleToolCall } = freshRequire(VCS_MCP_PATH);
        const res = await handleToolCall('list_mr_notes', { project_id: 'g/p', mr_iid: 1 });
        assert.equal(res.isError, true);
        assert.match(parseToolText(res), /GITLAB_SSL_VERIFY/);
      });
    }
    for (const envOverrides of [
      { GITLAB_SSL_VERIFY: 'true', GITLAB_INSECURE_TLS: undefined },
      { GITLAB_SSL_VERIFY: '1', GITLAB_INSECURE_TLS: undefined },
      { GITLAB_SSL_VERIFY: undefined, GITLAB_INSECURE_TLS: 'False' },
      { GITLAB_SSL_VERIFY: undefined, GITLAB_INSECURE_TLS: '0' },
    ]) {
      await withEnv({ GITLAB_HOST: `https://[::1]:${glServer.port}`, GITLAB_TOKEN: glTok('SslStrictTest0000'), GITLAB_CA_CERT_PATH: undefined, ...envOverrides }, async () => {
        const { handleToolCall } = freshRequire(VCS_MCP_PATH);
        const res = await handleToolCall('list_mr_notes', { project_id: 'g/p', mr_iid: 1 });
        assert.equal(res.isError, true, `expected TLS rejection for ${JSON.stringify(envOverrides)}`);
        assert.doesNotMatch(parseToolText(res), /ENOENT/);
        assert.match(parseToolText(res), /self[- ]signed|unable to verify|DEPTH_ZERO_SELF_SIGNED_CERT/i);
      });
    }
  });

  it('honors GITLAB_CA_CERT_PATH both alone and combined with GITLAB_SSL_VERIFY=true (and trims whitespace)', { skip: !opensslOk }, async () => {
    const caCertPath = path.join(tmpDir, 'cert.pem');
    const token = glTok('CaCertPrecedence00');
    glHandler = (_entry, _req, res) => {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify([{ id: 1, author: { username: 'bot' }, body: 'ok', created_at: '2026-01-03T00:00:00Z', system: false }]));
    };
    for (const envOverrides of [
      { GITLAB_CA_CERT_PATH: caCertPath, GITLAB_SSL_VERIFY: undefined },
      { GITLAB_CA_CERT_PATH: caCertPath, GITLAB_SSL_VERIFY: 'true' },
      { GITLAB_CA_CERT_PATH: `  ${caCertPath}  `, GITLAB_SSL_VERIFY: 'true' },
    ]) {
      await withEnv({
        GITLAB_HOST: `https://[::1]:${glServer.port}`,
        GITLAB_TOKEN: token,
        GITLAB_INSECURE_TLS: undefined,
        ...envOverrides,
      }, async () => {
        const { handleToolCall } = freshRequire(VCS_MCP_PATH);
        const res = await handleToolCall('list_mr_notes', { project_id: 'g/p', mr_iid: 1 });
        assert.notEqual(res.isError, true, `expected success for ${JSON.stringify(envOverrides)}: ${parseToolText(res)}`);
      });
    }
    await withEnv({
      GITLAB_HOST: `https://[::1]:${glServer.port}`,
      GITLAB_TOKEN: token,
      GITLAB_CA_CERT_PATH: '   ',
      GITLAB_SSL_VERIFY: 'true',
      GITLAB_INSECURE_TLS: undefined,
    }, async () => {
      const { handleToolCall } = freshRequire(VCS_MCP_PATH);
      const res = await handleToolCall('list_mr_notes', { project_id: 'g/p', mr_iid: 1 });
      assert.equal(res.isError, true, 'whitespace-only GITLAB_CA_CERT_PATH with GITLAB_SSL_VERIFY=true must reject self-signed cert');
      assert.doesNotMatch(parseToolText(res), /ENOENT/);
      assert.match(parseToolText(res), /self[- ]signed|unable to verify|DEPTH_ZERO_SELF_SIGNED_CERT/i);
    });
  });
});
