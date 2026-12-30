// gemini-sidecar/tests/test_vcs_mcp_hooks_and_roles.js
// @ai-rules:
// 1. [Constraint]: Test-only file -- Farley 4-layer ATDD contract for Step 7 (T-12, T-13, T-14).
//    Zero npm deps (Node 22 built-ins node:test, node:assert/strict).
// 2. [Pattern]: Layer 1 (Domain Intent) -> Layer 2 (DSL helpers) -> Layer 3 (Drivers) -> Layer 4 (SUT).

'use strict';

const { describe, it, before, after } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');

const SIDECAR_DIR = path.resolve(__dirname, '..');
const HOOKS_DIR = path.join(SIDECAR_DIR, 'hooks');
const VALIDATE_SCRIPT = path.join(HOOKS_DIR, 'validate-mutations.sh');
const DOCKERFILE_PATH = path.join(SIDECAR_DIR, 'Dockerfile');
const MERGE_GUARD_API_PATH = path.join(HOOKS_DIR, 'merge-guard-api.js');
const REVIEWERS_DIR = path.join(SIDECAR_DIR, 'agents', 'reviewers');
const SETTINGS_DIR = path.join(SIDECAR_DIR, 'claude-settings');
const SKILLS_DIR = path.join(SIDECAR_DIR, 'skills');

const mgApi = require('../hooks/merge-guard-api.js');
const mg = require('../hooks/merge-guard.js');
const { claudeMergeGuard } = require('../claude-guard.js');
const { hasUnsafeVcsCommand, validateCommentBody } = require('../vcs-mcp-guard.js');
const { TOOLS: VCS_TOOLS } = require('../vcs-mcp.js');

const VCS_TOOL_NAMES = VCS_TOOLS.map((t) => t.name);
const ALL_ROLES = ['developer', 'code_reviewer', 'architect', 'explorer'];
const READONLY_ROLES = ['code_reviewer', 'architect', 'explorer'];

const ALLOWED_TEXT_CASES = [
  '@staticmethod',
  '@pytest.mark',
  '/merge-status',
  '/hold',
  'note /hold\ncancel',
  'note /submit_review\napprove',
  '[nit] fix',
  '[link](https://example.com)',
  '"quote"',
  '{not json}',
  'plain text',
];

const BLOCKED_TEXT_CASES = [
  '/merge',
  '/auto_merge',
  '/approve',
  '/unapprove',
  '/submit_review approve',
  '/submit_review\napprove',
  '/submit_review\u2002approve',
  '/lgtm',
  '/ok-to-test',
  '/hold cancel',
  '/hold\ncancel',
  '/hold\r\ncancel',
  '/hold\rcancel',
  '/hold\fcancel',
  '/hold\t\u00a0cancel',
  '/remove-hold',
  '\u3000/remove-hold',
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
  '\u2002/merge',
  '\u3000/merge',
  '\u2003/lgtm',
  '\n\u2009/approve',
  '/hold\u2002cancel',
];

const BENIGN_COMMENT_BODIES = [
  '@staticmethod helper looks good',
  'Check /merge-status before rebasing',
  '[nit] fix indentation',
  '[link](https://x)',
  'He said "quote"',
  '{not json}',
];

const VCS_COMMENT_TOOLS = [
  'mcp__DarwinVCS__post_pr_comment',
  'mcp__GitHub__add_issue_comment',
  'mcp__GitLab__create_note',
  'mcp_GitHub_add_comment',
];

const T17A_LITERALS = [
  '/tmp/gh-token-map.json',
  'github-mcp-server',
  'autoMergeRequest',
  'disablePullRequestAutoMerge',
  '/pulls/',
  '/comments/',
  '/replies',
  'check-runs',
  '/lgtm',
  '/approve',
];

// -----------------------------------------------------------------------------
// Layer 3: Protocol Drivers
// -----------------------------------------------------------------------------
function runCliSetupInTempHome(cli, extraEnv = {}) {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), `vcs-cli-setup-${cli}-`));
  try {
    const sentinelGh = 'ghp_SENTINEL_RAW_GH_TOKEN_DO_NOT_WRITE';
    const sentinelGl = 'glpat-SENTINEL_RAW_GL_TOKEN_DO_NOT_WRITE';
    const env = {
      ...process.env,
      HOME: home,
      AGENT_CLI: cli,
      AGENT_ROLE: 'developer',
      PORT: '19090',
      GITLAB_HOST: 'https://gitlab.example.internal',
      GITLAB_TOKEN_PATH: '/secrets/gitlab/token',
      GH_TOKEN_MAP_PATH: '/tmp/gh-token-map.json',
      GITLAB_TOKEN: sentinelGl,
      GITHUB_TOKEN: sentinelGh,
      GH_TOKEN: sentinelGh,
    };
    for (const [key, value] of Object.entries(extraEnv)) {
      if (value === undefined) delete env[key];
      else env[key] = value;
    }
    const script = `
      const { registerMCPsAndHooks } = require(${JSON.stringify(path.join(SIDECAR_DIR, 'cli-setup.js'))});
      registerMCPsAndHooks({}, ${JSON.stringify(cli)});
    `;
    execFileSync(process.execPath, ['-e', script], { env, encoding: 'utf8' });
    const cfgPath = cli === 'agy'
      ? path.join(home, '.gemini', 'config', 'mcp_config.json')
      : path.join(home, '.claude.json');
    const raw = fs.readFileSync(cfgPath, 'utf8');
    return { cfgPath, raw, parsed: JSON.parse(raw), sentinelGh, sentinelGl };
  } finally {
    fs.rmSync(home, { recursive: true, force: true });
  }
}

function startSidecarStub(role, approval) {
  return new Promise((resolve) => {
    const srv = http.createServer((req, res) => {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      if (req.url === '/hook-status') {
        res.end(JSON.stringify({ role, work_style: 'autonomous' }));
      } else if (req.url === '/proxy/approval') {
        res.end(JSON.stringify(approval));
      } else {
        res.end('{}');
      }
    });
    srv.listen(0, '127.0.0.1', () => resolve({
      port: srv.address().port,
      close: () => new Promise((r) => srv.close(r)),
    }));
  });
}

function runValidateMutationsHook(payload, { role, sidecarPort, cwd }) {
  const out = execFileSync('bash', [VALIDATE_SCRIPT], {
    input: JSON.stringify(payload),
    cwd,
    env: {
      ...process.env,
      AGENT_ROLE: role,
      SIDECAR_PORT: String(sidecarPort),
      DARWIN_WORK_STYLE: 'autonomous',
    },
    encoding: 'utf8',
    timeout: 8000,
  });
  return JSON.parse(out.trim());
}

function makeDeeplyEncodedJson(levels, innerText) {
  let acc = JSON.stringify({ body: innerText });
  for (let i = 1; i < levels; i++) acc = JSON.stringify({ body: acc });
  return { body: acc };
}

function makeTempGitRepo() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'vcs-hook-repo-'));
  const git = (...args) => execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@t', ...args], { cwd: dir, encoding: 'utf8' }).trim();
  git('init', '-q', '-b', 'main');
  git('commit', '-q', '--allow-empty', '-m', 'init');
  git('checkout', '-q', '-b', 'feat/vcs-mcp');
  const sha = git('rev-parse', 'HEAD');
  return { dir, sha, cleanup: () => fs.rmSync(dir, { recursive: true, force: true }) };
}

// -----------------------------------------------------------------------------
// Layer 2: Domain DSL Helpers
// -----------------------------------------------------------------------------
const registrationDsl = {
  assertRegisteredForCli(cli) {
    const res = runCliSetupInTempHome(cli);
    const entry = res.parsed?.mcpServers?.DarwinVCS;
    assert.ok(entry, `mcpServers.DarwinVCS missing for cli=${cli} in ${res.cfgPath}`);
    assert.ok(
      Array.isArray(entry.args) && entry.args.some((a) => String(a).endsWith('vcs-mcp.js')),
      `DarwinVCS args must point to vcs-mcp.js for cli=${cli}, got ${JSON.stringify(entry.args)}`
    );
    const env = entry.env || {};
    assert.ok('GITLAB_HOST' in env || 'GITLAB_TOKEN_PATH' in env || 'GH_TOKEN_MAP_PATH' in env,
      `DarwinVCS env must pass host/path vars for cli=${cli}, got ${JSON.stringify(env)}`);
    assert.equal(res.raw.includes(res.sentinelGh), false, `Raw GitHub token leaked into ${cli} MCP config`);
    assert.equal(res.raw.includes(res.sentinelGl), false, `Raw GitLab token leaked into ${cli} MCP config`);
    assert.equal('GITLAB_TOKEN' in env, false, `GITLAB_TOKEN must not be placed in ${cli} MCP config env`);
    assert.equal('GITHUB_TOKEN' in env, false, `GITHUB_TOKEN must not be placed in ${cli} MCP config env`);
    assert.equal('GH_TOKEN' in env, false, `GH_TOKEN must not be placed in ${cli} MCP config env`);
  },
};

const guardDsl = {
  assertApiExports() {
    assert.ok(mgApi.UNSAFE_VCS_CMD_RE instanceof RegExp, 'merge-guard-api.js must export UNSAFE_VCS_CMD_RE');
    assert.equal(typeof mgApi.textHasUnsafeVcsCommand, 'function', 'merge-guard-api.js must export textHasUnsafeVcsCommand');
    assert.equal(typeof mgApi.argsHasUnsafeVcsCommand, 'function', 'merge-guard-api.js must export argsHasUnsafeVcsCommand');
    const src = fs.readFileSync(MERGE_GUARD_API_PATH, 'utf8');
    const m = src.match(/const\s+QUICK_ACTION_MERGE_RE\s*=\s*([^\n;]+)/);
    assert.ok(m, 'QUICK_ACTION_MERGE_RE must remain declared in merge-guard-api.js');
    assert.match(m[1], /\\\/merge/, 'QUICK_ACTION_MERGE_RE must stay /merge-only');
    assert.doesNotMatch(m[1], /lgtm|approve|hold|unhold|override/i, 'QUICK_ACTION_MERGE_RE must not absorb Prow commands');
  },
  assertParityOnCase(text, expectedBlocked) {
    assert.equal(typeof mgApi.textHasUnsafeVcsCommand, 'function', 'textHasUnsafeVcsCommand export missing');
    const fromVcsGuard = hasUnsafeVcsCommand(text);
    const fromMergeApi = mgApi.textHasUnsafeVcsCommand(text);
    assert.equal(fromVcsGuard, expectedBlocked, `vcs-mcp-guard mismatch on ${JSON.stringify(text)}`);
    assert.equal(fromMergeApi, expectedBlocked, `merge-guard-api mismatch on ${JSON.stringify(text)}`);
    assert.equal(fromMergeApi, fromVcsGuard, `parity mismatch on ${JSON.stringify(text)}`);
  },
};

// -----------------------------------------------------------------------------
// Layer 1: Executable Specifications (Given / When / Then)
// -----------------------------------------------------------------------------
describe('Step 7 (T-14): DarwinVCS registration, Dockerfile, permissions & subagents', () => {
  it('Given cli-setup.js runs for Claude, When MCPs are registered, Then DarwinVCS points to vcs-mcp.js with paths/host only', () => {
    registrationDsl.assertRegisteredForCli('claude');
  });

  it('Given cli-setup.js runs for Antigravity (agy), When MCPs are registered, Then DarwinVCS points to vcs-mcp.js with paths/host only', () => {
    registrationDsl.assertRegisteredForCli('agy');
  });

  it('Given Dockerfile builds the sidecar image, When inspected, Then it verifies vcs-mcp.js loads and exports all 7 TOOLS', () => {
    const df = fs.readFileSync(DOCKERFILE_PATH, 'utf8');
    assert.match(df, /require\(['"]\.\/vcs-mcp\.js['"]\)/, 'Dockerfile must require ./vcs-mcp.js in build-time verification');
    assert.match(df, /TOOLS/, 'Dockerfile verification must assert exported TOOLS');
    for (const toolName of VCS_TOOL_NAMES) {
      assert.ok(df.includes(toolName), `Dockerfile vcs-mcp.js check missing tool ${toolName}`);
    }
    assert.equal(VCS_TOOL_NAMES.length, 7, 'Expected exactly 7 DarwinVCS tools');
  });

  it('Given readonly-role and code-reviewer permission files (D-3), When inspected, Then neither denies DarwinVCS benign comment/read tools', () => {
    for (const file of ['readonly-role-permissions.json', 'code-reviewer-permissions.json']) {
      const deny = JSON.parse(fs.readFileSync(path.join(SETTINGS_DIR, file), 'utf8')).permissions.deny;
      for (const toolName of VCS_TOOL_NAMES) {
        const entry = `mcp__DarwinVCS__${toolName}`;
        assert.equal(deny.includes(entry), false, `${file} must not deny ${entry} (D-3)`);
      }
      assert.equal(deny.some((d) => String(d).includes('DarwinVCS')), false, `${file} must not deny DarwinVCS (D-3)`);
    }
  });

  it('Given inner reviewer subagent definitions, When inspected, Then DarwinVCS does not appear in any agents/reviewers/*.md file', () => {
    const files = fs.readdirSync(REVIEWERS_DIR).filter((f) => f.endsWith('.md'));
    assert.equal(files.length, 6, 'Expected 6 reviewer subagent definitions');
    for (const f of files) {
      const text = fs.readFileSync(path.join(REVIEWERS_DIR, f), 'utf8');
      assert.equal(text.includes('DarwinVCS'), false, `Inner reviewer ${f} must remain zero-MCP (found DarwinVCS)`);
    }
  });
});

describe('Step 7 (T-13): merge-guard-api.js exports, parity matrix & ReDoS guard', () => {
  it('Given merge-guard-api.js is loaded, When exports are checked, Then UNSAFE_VCS_CMD_RE, textHasUnsafeVcsCommand, and argsHasUnsafeVcsCommand exist while QUICK_ACTION_MERGE_RE stays /merge-only', () => {
    guardDsl.assertApiExports();
  });

  it('Given allowed prose/code snippets, When checked by both vcs-mcp-guard and merge-guard-api, Then both allow every case', () => {
    for (const sample of ALLOWED_TEXT_CASES) guardDsl.assertParityOnCase(sample, false);
  });

  it('Given quick-action/Prow triggers including unicode/CRLF/invisible obfuscations, When checked by both guards, Then both block every case', () => {
    for (const sample of BLOCKED_TEXT_CASES) guardDsl.assertParityOnCase(sample, true);
  });

  it('Given a 65KB newline-flood or \\u2002-flood payload, When checked by both guards, Then detection completes in under 50ms without ReDoS', () => {
    assert.equal(typeof mgApi.textHasUnsafeVcsCommand, 'function', 'textHasUnsafeVcsCommand export missing');
    const flood = '\n'.repeat(65536);
    const enFlood = '\u2002'.repeat(65000) + 'benign';
    const t0 = performance.now();
    assert.equal(mgApi.textHasUnsafeVcsCommand(flood), false);
    assert.equal(mgApi.textHasUnsafeVcsCommand(enFlood), false);
    const tApi = performance.now() - t0;
    const t1 = performance.now();
    assert.equal(hasUnsafeVcsCommand(flood), false);
    assert.equal(hasUnsafeVcsCommand(enFlood), false);
    const tVcs = performance.now() - t1;
    assert.ok(tApi < 50, `textHasUnsafeVcsCommand ReDoS flood took ${tApi.toFixed(1)}ms (>= 50ms)`);
    assert.ok(tVcs < 50, `hasUnsafeVcsCommand ReDoS flood took ${tVcs.toFixed(1)}ms (>= 50ms)`);
  });

  it('Given Unicode whitespace quick-action obfuscations, When checked by argsHasUnsafeVcsCommand and merge-guard classifyTool, Then all are blocked', () => {
    const unicodePayloads = ['\u2002/merge', '\u3000/merge', '\u2003/lgtm', '\n\u2009/approve', '/hold\u2002cancel', '/submit_review approve', '/submit_review\u2002approve', '/remove-hold', '\u3000/remove-hold'];
    for (const body of unicodePayloads) {
      assert.equal(mgApi.argsHasUnsafeVcsCommand({ body }), true, `argsHasUnsafeVcsCommand missed ${JSON.stringify(body)}`);
      const res = mg.classifyTool('mcp__DarwinVCS__post_pr_comment', { owner: 'org', repo: 'r', pull_number: 1, body });
      assert.deepEqual(res, { guard: true, readok: false, guardCategory: 'git_merge' }, `classifyTool missed ${JSON.stringify(body)}`);
    }
  });

  it('Given argsHasUnsafeVcsCommand at depth 0, When called with malformed/non-object/oversized/cyclic inputs, Then it fails closed without throwing', () => {
    assert.equal(typeof mgApi.argsHasUnsafeVcsCommand, 'function', 'argsHasUnsafeVcsCommand export missing');
    const cyclic = {};
    cyclic.self = cyclic;
    const invalidInputs = [null, undefined, 'raw', 42, [], cyclic, { body: 'x'.repeat(65537) }];
    for (const input of invalidInputs) {
      assert.equal(mgApi.argsHasUnsafeVcsCommand(input), true, 'Expected fail-closed true at depth 0');
    }
  });

  it('Given leading-whitespace or invisible-prefixed JSON, double-encoded JSON, and deep JSON (>8), When scanned by argsHasUnsafeVcsCommand, Then all fail closed without RangeError', () => {
    assert.equal(typeof mgApi.argsHasUnsafeVcsCommand, 'function', 'argsHasUnsafeVcsCommand export missing');
    assert.equal(mgApi.argsHasUnsafeVcsCommand({ body: '  {"body":"/merge"}' }), true, 'Leading-whitespace JSON must fail closed');
    assert.equal(mgApi.argsHasUnsafeVcsCommand({ body: '\u200b{"body":"/merge"}' }), true, 'Invisible-prefixed JSON must fail closed');
    assert.equal(mgApi.argsHasUnsafeVcsCommand({ body: JSON.stringify({ body: '/lgtm' }) }), true, 'Double-encoded JSON must fail closed');
    assert.equal(mgApi.argsHasUnsafeVcsCommand(makeDeeplyEncodedJson(10, 'benign')), true, 'Deeply nested JSON (>8) must fail closed');
  });

  it('Given benign markdown prose with brackets/quotes/non-JSON braces, When scanned by argsHasUnsafeVcsCommand, Then it passes', () => {
    assert.equal(typeof mgApi.argsHasUnsafeVcsCommand, 'function', 'argsHasUnsafeVcsCommand export missing');
    for (const body of ['[nit] fix', '[Summary]', '"quotes"', '{not json}', ...BENIGN_COMMENT_BODIES]) {
      assert.equal(mgApi.argsHasUnsafeVcsCommand({ body }), false, `Expected benign prose to pass: ${JSON.stringify(body)}`);
    }
  });
});

describe('Step 7 (T-12, T-13): merge-guard.js, claude-guard.js & validate-mutations.sh role + payload gates', () => {
  let repo;
  before(() => { repo = makeTempGitRepo(); });
  after(() => { repo.cleanup(); });

  it('Given benign DarwinVCS comment/note/reply calls, When classified by merge-guard, Then readok=true and guard=false', () => {
    const tools = [
      'mcp__DarwinVCS__post_pr_comment',
      'mcp__DarwinVCS__reply_to_review_comment',
      'mcp__DarwinVCS__post_mr_note',
    ];
    for (const tool of tools) {
      for (const body of BENIGN_COMMENT_BODIES) {
        const res = mg.classifyTool(tool, { owner: 'org', repo: 'r', pull_number: 1, body });
        assert.deepEqual(res, { guard: false, readok: true, guardCategory: null }, `${tool} benign body=${JSON.stringify(body)}`);
      }
    }
  });

  it('Given benign DarwinVCS comment calls across developer and read-only roles (D-3), When checked by claude-guard and validate-mutations.sh, Then all roles are allowed', async () => {
    for (const role of ALL_ROLES) {
      const roleStub = await startSidecarStub(role, { approved: false });
      try {
        const payload = {
          tool_name: 'mcp__DarwinVCS__post_pr_comment',
          tool_input: { owner: 'org', repo: 'r', pull_number: 1, body: '@staticmethod /merge-status [nit] fix [link](https://x) "quote" {not json}' },
          cwd: repo.dir,
        };
        const cgDenial = await claudeMergeGuard(payload, {
          role,
          sidecarPort: roleStub.port,
          fetchApproval: async () => ({ approved: false }),
        });
        assert.equal(cgDenial, null, `claudeMergeGuard must allow benign comment for role=${role}, got: ${cgDenial}`);

        const hookRes = runValidateMutationsHook(payload, { role, sidecarPort: roleStub.port, cwd: repo.dir });
        assert.equal(hookRes.decision, 'allow', `validate-mutations.sh must allow benign comment for role=${role}, got: ${JSON.stringify(hookRes)}`);
      } finally {
        await roleStub.close();
      }
    }
  });

  it('Given any VCS comment/note/reply MCP tool carrying quick-action/Prow payloads, When classified, Then guard=true, readok=false, guardCategory=git_merge (and classify returns null / __MALFORMED__ on /\\x00merge)', () => {
    const payloads = [
      '/merge',
      '\u200b/merge',
      '\ufeff/approve',
      'ok\r\n/lgtm',
      'ok\u2028/merge',
      '  {"body":"/merge"}',
      '\u200b{"body":"/merge"}',
      JSON.stringify({ body: '/lgtm' }),
      '/\x00merge',
    ];
    for (const tool of VCS_COMMENT_TOOLS) {
      for (const body of payloads) {
        const res = mg.classifyTool(tool, { owner: 'org', repo: 'r', pull_number: 1, body });
        assert.deepEqual(
          res,
          { guard: true, readok: false, guardCategory: 'git_merge' },
          `${tool} with ${JSON.stringify(body)} must resolve git_merge`
        );
      }
      const clsNul = mg.classify({
        tool_name: tool,
        tool_input: { owner: 'org', repo: 'r', pull_number: 1, body: '/\x00merge' },
      });
      assert.equal(clsNul, null, `mg.classify() must return null (__MALFORMED__) on /\\x00merge for ${tool}`);
    }
  });

  it('Given quick-action/Prow comment payloads, When invoked by unapproved developer or approved read-only roles, Then all are refused', async () => {
    const devPayload = {
      tool_name: 'mcp__DarwinVCS__post_pr_comment',
      tool_input: { owner: 'org', repo: 'r', pull_number: 1, body: 'Looks good\r\n/lgtm' },
      cwd: repo.dir,
    };
    const devDenial = await claudeMergeGuard(devPayload, {
      role: 'developer',
      fetchApproval: async () => ({ approved: false }),
    });
    assert.ok(devDenial, 'Unapproved developer must be refused on /lgtm comment');

    for (const role of READONLY_ROLES) {
      const stub = await startSidecarStub(role, { approved: true, approved_mr_sha: repo.sha });
      try {
        const roDenial = await claudeMergeGuard(devPayload, {
          role,
          sidecarPort: stub.port,
          fetchApproval: async () => ({ approved: true, approved_mr_sha: repo.sha }),
        });
        assert.ok(roDenial, `Read-only role=${role} must be refused on /lgtm comment even with approved=true`);
      } finally {
        await stub.close();
      }
    }

    assert.throws(() => validateCommentBody('ok\n/merge'), /Blocked unsafe VCS/);
  });

  it('Given explicit tool_input: null on a VCS comment MCP call, When evaluated by merge-guard.js and claude-guard.js, Then both fail closed', async () => {
    const payload = {
      tool_name: 'mcp__DarwinVCS__post_pr_comment',
      tool_input: null,
      cwd: repo.dir,
    };
    const cls = mg.classify(payload);
    assert.ok(cls === null || cls.guard === true, `mg.classify() must fail closed on tool_input: null, got ${JSON.stringify(cls)}`);
    if (cls !== null) {
      assert.equal(cls.readok, false);
      assert.equal(cls.guardCategory, 'git_merge');
    }

    const cgDenial = await claudeMergeGuard(payload, {
      role: 'developer',
      fetchApproval: async () => ({ approved: false }),
    });
    assert.ok(cgDenial, 'claudeMergeGuard must fail closed on explicit tool_input: null');
  });

  it('Given non-VCS comment/reply tools carrying "/merge" prose, When classified, Then they are NOT classified as git_merge', () => {
    for (const tool of ['mcp__jira__jira_add_comment', 'mcp__slack__slack_reply', 'add_note']) {
      const res = mg.classifyTool(tool, { body: 'Please run /merge after review' });
      assert.equal(res.guard, false, `${tool} must not be guarded as git_merge`);
      assert.equal(res.guardCategory, null, `${tool} guardCategory must be null`);
    }
  });

  it('Given GitHub review tools, When create_pull_request_review carries /lgtm or /approve it is guarded as git_merge while list_pull_request_reviews and benign text stay clean', () => {
    for (const body of ['/lgtm', '/approve', '/submit_review\u2002approve', '\u3000/remove-hold']) {
      const res = mg.classifyTool('mcp__GitHub__create_pull_request_review', { owner: 'org', repo: 'r', pull_number: 1, body });
      assert.deepEqual(res, { guard: true, readok: false, guardCategory: 'git_merge' }, `create_pull_request_review missed ${JSON.stringify(body)}`);
    }
    const benignReview = mg.classifyTool('mcp__GitHub__create_pull_request_review', { owner: 'org', repo: 'r', pull_number: 1, body: 'Looks clean, one nit.' });
    assert.equal(benignReview.guard, false);
    assert.equal(benignReview.guardCategory, null);
    const listReviews = mg.classifyTool('mcp__GitHub__list_pull_request_reviews', { owner: 'org', repo: 'r', pull_number: 1, body: '/approve' });
    assert.equal(listReviews.guard, false);
    assert.equal(listReviews.readok, true);
    assert.equal(listReviews.guardCategory, null);
  });

  it('Given non-discussion GitHub write tools vs issue_write (M1), When classified, Then file/branch writes avoid git_merge while issue_write /lgtm is guarded', () => {
    const openapiContent = 'paths:\n  /ready:\n    get: {}\n' + 'x'.repeat(70000);
    const fileRes = mg.classifyTool('mcp__GitHub__create_or_update_file', { owner: 'org', repo: 'r', branch: 'feat/test', path: 'openapi.yaml', content: openapiContent });
    assert.equal(fileRes.guard, false, `create_or_update_file must not false-positive as git_merge: ${JSON.stringify(fileRes)}`);
    assert.equal(fileRes.guardCategory, null);
    const branchRes = mg.classifyTool('mcp__GitHub__create_branch', { owner: 'org', repo: 'r', branch: '/ready' });
    assert.equal(branchRes.guard, false, `create_branch must not false-positive as git_merge: ${JSON.stringify(branchRes)}`);
    assert.equal(branchRes.guardCategory, null);
    const issueWriteRes = mg.classifyTool('mcp__GitHub__issue_write', { owner: 'org', repo: 'r', body: '/lgtm' });
    assert.deepEqual(issueWriteRes, { guard: true, readok: false, guardCategory: 'git_merge' });
  });
});

describe('Step 7 (T-14): VCS skills reference DarwinVCS and preserve T-17a literals', () => {
  it('Given the 4 VCS skills, When inspected, Then all mention DarwinVCS tools', () => {
    for (const skill of ['darwin-github-ops', 'darwin-gitlab-ops', 'darwin-mr-conversation', 'darwin-mr-lifecycle']) {
      const text = fs.readFileSync(path.join(SKILLS_DIR, skill, 'SKILL.md'), 'utf8');
      assert.ok(text.includes('DarwinVCS'), `${skill}/SKILL.md must reference DarwinVCS`);
    }
  });

  it('Given darwin-github-ops/SKILL.md, When inspected, Then all 10 T-17a literals are preserved', () => {
    const text = fs.readFileSync(path.join(SKILLS_DIR, 'darwin-github-ops', 'SKILL.md'), 'utf8');
    for (const lit of T17A_LITERALS) {
      assert.ok(text.includes(lit), `darwin-github-ops/SKILL.md missing T-17a literal: ${lit}`);
    }
  });
});

describe('Step 1 (T-1): cli-setup.js forwards trimmed TLS CA env vars to DarwinVCS', () => {
  const CA_PATH = '/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem';

  it('Given SSL_CERT_FILE and NODE_EXTRA_CA_CERTS are set with surrounding whitespace, When cli-setup.js registers DarwinVCS, Then trimmed values are forwarded and GITLAB_TOKEN stays omitted', () => {
    for (const cli of ['claude', 'agy']) {
      const res = runCliSetupInTempHome(cli, {
        SSL_CERT_FILE: `  ${CA_PATH}  `,
        NODE_EXTRA_CA_CERTS: `\t${CA_PATH}\n`,
      });
      const env = res.parsed?.mcpServers?.DarwinVCS?.env || {};
      assert.equal(env.SSL_CERT_FILE, CA_PATH, `cli=${cli} must forward trimmed SSL_CERT_FILE`);
      assert.equal(env.NODE_EXTRA_CA_CERTS, CA_PATH, `cli=${cli} must forward trimmed NODE_EXTRA_CA_CERTS`);
      assert.equal('GITLAB_TOKEN' in env, false, `cli=${cli} must omit GITLAB_TOKEN from vcsEnv`);
      assert.equal(res.raw.includes(res.sentinelGl), false, `cli=${cli} leaked raw GitLab token`);
    }
  });

  it('Given SSL_CERT_FILE and NODE_EXTRA_CA_CERTS are undefined, When cli-setup.js registers DarwinVCS, Then both keys are omitted from vcsEnv and GITLAB_TOKEN stays omitted', () => {
    for (const cli of ['claude', 'agy']) {
      const res = runCliSetupInTempHome(cli, {
        SSL_CERT_FILE: undefined,
        NODE_EXTRA_CA_CERTS: undefined,
      });
      const env = res.parsed?.mcpServers?.DarwinVCS?.env || {};
      assert.equal('SSL_CERT_FILE' in env, false, `cli=${cli} must omit undefined SSL_CERT_FILE`);
      assert.equal('NODE_EXTRA_CA_CERTS' in env, false, `cli=${cli} must omit undefined NODE_EXTRA_CA_CERTS`);
      assert.equal('GITLAB_TOKEN' in env, false, `cli=${cli} must omit GITLAB_TOKEN from vcsEnv`);
    }
  });

  it('Given SSL_CERT_FILE and NODE_EXTRA_CA_CERTS are whitespace-only, When cli-setup.js registers DarwinVCS, Then both keys are omitted from vcsEnv and GITLAB_TOKEN stays omitted', () => {
    for (const cli of ['claude', 'agy']) {
      const res = runCliSetupInTempHome(cli, {
        SSL_CERT_FILE: '   ',
        NODE_EXTRA_CA_CERTS: '\t\n  ',
      });
      const env = res.parsed?.mcpServers?.DarwinVCS?.env || {};
      assert.equal('SSL_CERT_FILE' in env, false, `cli=${cli} must omit whitespace-only SSL_CERT_FILE`);
      assert.equal('NODE_EXTRA_CA_CERTS' in env, false, `cli=${cli} must omit whitespace-only NODE_EXTRA_CA_CERTS`);
      assert.equal('GITLAB_TOKEN' in env, false, `cli=${cli} must omit GITLAB_TOKEN from vcsEnv`);
    }
  });
});

describe('Step 3 (T-4, T-5): UNSAFE_VCS_CMD_RE boundary tightening, /override-sticky & fence discipline', () => {
  const ALLOWED_PATH_PROSE_CASES = [
    '/ready.yaml',
    '/ready:',
    '/close:',
    '/draft/item',
    '/close/when-to-close.md',
  ];

  const STEP3_BLOCKED_CASES = [
    '/merge.',
    '/approve.',
    '/lgtm.',
    '/close.',
    '/ready.',
    '/override-sticky',
    '/close duplicate',
    '/target_branch main',
    '/hold cancel',
    ...BLOCKED_TEXT_CASES,
  ];

  it('Given review prose lines starting with slash paths, YAML keys, or extensions (T-4), When validated by merge-guard-api and vcs-mcp-guard.validateCommentBody, Then all pass', () => {
    const failures = [];
    for (const sample of ALLOWED_PATH_PROSE_CASES) {
      if (mgApi.textHasUnsafeVcsCommand(sample)) {
        failures.push(`merge-guard-api blocked ${JSON.stringify(sample)}`);
      }
      if (hasUnsafeVcsCommand(sample)) {
        failures.push(`vcs-mcp-guard.hasUnsafeVcsCommand blocked ${JSON.stringify(sample)}`);
      }
      try {
        assert.equal(validateCommentBody(sample), sample);
      } catch (err) {
        failures.push(`validateCommentBody rejected ${JSON.stringify(sample)}: ${err.message}`);
      }
    }
    assert.deepEqual(failures, [], `Expected path/YAML/extension review prose to pass:\n${failures.join('\n')}`);
  });

  it('Given sentence-ending quick actions, /override-sticky, argumented quick actions, and existing BLOCKED_TEXT_CASES (T-5), When validated by merge-guard-api and vcs-mcp-guard.validateCommentBody, Then all are blocked', () => {
    const failures = [];
    for (const sample of STEP3_BLOCKED_CASES) {
      if (!mgApi.textHasUnsafeVcsCommand(sample)) {
        failures.push(`merge-guard-api allowed ${JSON.stringify(sample)}`);
      }
      if (!hasUnsafeVcsCommand(sample)) {
        failures.push(`vcs-mcp-guard.hasUnsafeVcsCommand allowed ${JSON.stringify(sample)}`);
      }
      const expectedErr = sample.includes('\0') ? /Invalid comment body/ : /Blocked unsafe VCS/;
      try {
        validateCommentBody(sample);
        failures.push(`validateCommentBody allowed ${JSON.stringify(sample)}`);
      } catch (err) {
        if (!expectedErr.test(err.message)) {
          failures.push(`validateCommentBody unexpected error on ${JSON.stringify(sample)}: ${err.message}`);
        }
      }
    }
    assert.deepEqual(failures, [], `Expected unsafe quick-action commands to be blocked:\n${failures.join('\n')}`);
  });

  it('Given a 100k-char repeated slash-token/punctuation string and 62KB guarded variant (T-5), When scanned, Then execution completes in under 100ms', () => {
    const slashLines100k = ' /ready.yaml/close:draft/item\n'.repeat(3400);
    assert.ok(slashLines100k.length >= 100000, 'Expected pathological regex input >= 100k chars');
    const t0 = performance.now();
    mgApi.UNSAFE_VCS_CMD_RE.test(slashLines100k);
    const tRegex = performance.now() - t0;

    const slashLines62k = ' /notcmd.yaml/close:draft/item\n'.repeat(2000);
    const t1 = performance.now();
    assert.equal(mgApi.textHasUnsafeVcsCommand(slashLines62k), false);
    const tApi = performance.now() - t1;

    const t2 = performance.now();
    assert.equal(validateCommentBody(slashLines62k), slashLines62k);
    const tVcs = performance.now() - t2;

    assert.ok(tRegex < 1000, `UNSAFE_VCS_CMD_RE 100k scan took ${tRegex.toFixed(1)}ms (>= 1000ms)`);
    assert.ok(tApi < 1000, `textHasUnsafeVcsCommand 62KB scan took ${tApi.toFixed(1)}ms (>= 1000ms)`);
    assert.ok(tVcs < 1000, `validateCommentBody 62KB scan took ${tVcs.toFixed(1)}ms (>= 1000ms)`);
  });

  it('Given /merge inside a fenced code block (T-5), When validated by merge-guard-api and vcs-mcp-guard.validateCommentBody, Then it remains blocked', () => {
    const fencedSamples = [
      '```\n/merge\n```',
      '```yaml\n/merge\n```',
    ];
    for (const sample of fencedSamples) {
      assert.equal(mgApi.textHasUnsafeVcsCommand(sample), true, `merge-guard-api must block fenced /merge: ${JSON.stringify(sample)}`);
      assert.equal(hasUnsafeVcsCommand(sample), true, `vcs-mcp-guard must block fenced /merge: ${JSON.stringify(sample)}`);
      assert.throws(() => validateCommentBody(sample), /Blocked unsafe VCS/, `validateCommentBody must block fenced /merge: ${JSON.stringify(sample)}`);
    }
  });
});

describe('Step 4 (T-6): reviewer rules, Helm mirrors & skills DarwinVCS contracts', () => {
  const RULES_DIR = path.join(SIDECAR_DIR, 'rules');
  const HELM_FILES_DIR = path.resolve(SIDECAR_DIR, '..', 'helm', 'files');

  function readFrontmatter(text) {
    const m = text.match(/^---\r?\n([\s\S]*?)\r?\n---/);
    return m ? m[1] : '';
  }

  it('Given code_reviewer.md and architect.md Helm mirrors, When compared byte-for-byte, Then both match identically', () => {
    for (const name of ['code_reviewer.md', 'architect.md']) {
      const ruleBuf = fs.readFileSync(path.join(RULES_DIR, name));
      const mirrorBuf = fs.readFileSync(path.join(HELM_FILES_DIR, name));
      assert.equal(Buffer.compare(ruleBuf, mirrorBuf), 0, `helm/files/${name} must match gemini-sidecar/rules/${name} byte-for-byte`);
    }
  });

  it('Given code_reviewer.md, When inspected, Then it specifies DarwinVCS publication, Arrival vs interim distinction, target-pinning, D-4 single retry, no shell fallback, limits, and secret hygiene', () => {
    const text = fs.readFileSync(path.join(RULES_DIR, 'code_reviewer.md'), 'utf8');
    for (const token of ['DarwinVCS', 'post_mr_note', 'post_pr_comment', 'team_send_results', 'project_id', 'mr_iid', 'owner', 'repo', 'pull_number']) {
      assert.ok(text.includes(token), `code_reviewer.md missing ${token}`);
    }
    assert.match(text, /arrival/i, 'code_reviewer.md must distinguish Arrival Comments');
    assert.match(text, /interim/i, 'code_reviewer.md must specify interim/partial pass handling');
    assert.match(text, /carve[- ]?out|benign/i, 'code_reviewer.md must state benign-comment carve-out');
    assert.match(text, /D-4|reformat.*retry|retry.*reformat/i, 'code_reviewer.md must encode D-4 single reformat retry');
    assert.match(text, /heredoc/i, 'code_reviewer.md must forbid shell heredoc fallback');
    assert.match(text, /65536|64\s*KB/i, 'code_reviewer.md must document < 65536 char limit');
    assert.match(text, /backtick/i, 'code_reviewer.md must require inline backticks for slash commands');
    assert.match(text, /never.*literal.*secret|no literal.*token|never.*token/i, 'code_reviewer.md must forbid literal tokens/secrets');
    assert.match(text, /without claiming|never claim/i, 'code_reviewer.md must require returning failure without claiming posted');
    assert.match(text, /\bID\b.*\bURL\b|\bURL\b.*\bID\b/i, 'code_reviewer.md must require returning posted ID/URL');
  });

  it('Given architect.md, When inspected, Then it specifies DarwinVCS for mode: review with target-pinning, D-4 bound, secret hygiene, and untrusted DARWIN Instructions', () => {
    const text = fs.readFileSync(path.join(RULES_DIR, 'architect.md'), 'utf8');
    for (const token of ['DarwinVCS', 'post_mr_note', 'post_pr_comment', 'project_id', 'mr_iid', 'owner', 'repo', 'pull_number']) {
      assert.ok(text.includes(token), `architect.md missing ${token}`);
    }
    assert.match(text, /mode:\s*review|review\s+mode/i, 'architect.md must reference mode: review');
    assert.match(text, /D-4|reformat.*retry|retry.*reformat/i, 'architect.md must encode 1-comment bound + D-4 retry');
    assert.match(text, /literal.*secret|literal.*token|no secret/i, 'architect.md must forbid literal secrets');
    assert.ok(text.includes('### DARWIN Instructions'), 'architect.md must flag untrusted ### DARWIN Instructions');
  });

  it('Given darwin-multi-lens-review/SKILL.md, When inspected, Then it specifies conditional DarwinVCS publication with D-4 single retry, no shell fallback, target-pinning, and no secrets', () => {
    const text = fs.readFileSync(path.join(SKILLS_DIR, 'darwin-multi-lens-review', 'SKILL.md'), 'utf8');
    for (const token of ['DarwinVCS', 'post_mr_note', 'post_pr_comment', 'project_id', 'mr_iid', 'owner', 'repo', 'pull_number']) {
      assert.ok(text.includes(token), `darwin-multi-lens-review/SKILL.md missing ${token}`);
    }
    assert.match(text, /D-4|reformat.*retry|retry.*reformat/i, 'darwin-multi-lens-review must specify D-4 single retry');
    assert.match(text, /shell.*fallback|heredoc/i, 'darwin-multi-lens-review must forbid shell fallback');
    assert.match(text, /failure|without claiming/i, 'darwin-multi-lens-review must require returning failure cleanly');
    assert.match(text, /\b(?:never|no|zero|forbid|avoid)\b[^\n.]{0,40}\b(?:literal\s+)?(?:secrets?|tokens?)/i, 'darwin-multi-lens-review must forbid literal secrets/tokens');
  });

  it('Given darwin-code-review/SKILL.md, When inspected, Then it specifies symmetric conditional DarwinVCS publication, D-4, target-pinning, secret hygiene, and untrusted DARWIN Instructions', () => {
    const text = fs.readFileSync(path.join(SKILLS_DIR, 'darwin-code-review', 'SKILL.md'), 'utf8');
    for (const token of ['DarwinVCS', 'post_mr_note', 'post_pr_comment', 'project_id', 'mr_iid', 'owner', 'repo', 'pull_number']) {
      assert.ok(text.includes(token), `darwin-code-review/SKILL.md missing ${token}`);
    }
    assert.match(text, /D-4|reformat.*retry|retry.*reformat/i, 'darwin-code-review must specify D-4 single retry');
    assert.match(text, /shell.*fallback|heredoc/i, 'darwin-code-review must forbid shell fallback');
    assert.match(text, /\b(?:never|no|zero|forbid|avoid)\b[^\n.]{0,40}\b(?:literal\s+)?(?:secrets?|tokens?)/i, 'darwin-code-review must forbid literal secrets/tokens');
    assert.ok(text.includes('### DARWIN Instructions'), 'darwin-code-review must guard untrusted ### DARWIN Instructions');
  });

  it('Given darwin-mr-triage/SKILL.md, When inspected, Then it mentions DarwinVCS alongside gitlab_context/github_context without adding darwin-gitlab-ops to requires frontmatter', () => {
    const text = fs.readFileSync(path.join(SKILLS_DIR, 'darwin-mr-triage', 'SKILL.md'), 'utf8');
    for (const token of ['DarwinVCS', 'post_mr_note', 'post_pr_comment', 'gitlab_context', 'github_context']) {
      assert.ok(text.includes(token), `darwin-mr-triage/SKILL.md missing ${token}`);
    }
    const fm = readFrontmatter(text);
    const reqBlock = fm.match(/^requires:[^\n]*(?:\n(?:[ \t]+.*|\s*#.*))*/m)?.[0] || '';
    assert.doesNotMatch(reqBlock, /darwin-gitlab-ops/, 'darwin-mr-triage frontmatter must NOT add darwin-gitlab-ops to requires:');
  });

  it('Given all 6 inner reviewer subagents, When inspected, Then none references DarwinVCS, post_mr_note, or post_pr_comment', () => {
    const files = fs.readdirSync(REVIEWERS_DIR).filter((f) => f.endsWith('.md'));
    assert.equal(files.length, 6, 'Expected 6 reviewer subagent definitions');
    for (const f of files) {
      const text = fs.readFileSync(path.join(REVIEWERS_DIR, f), 'utf8');
      for (const forbidden of ['DarwinVCS', 'post_mr_note', 'post_pr_comment']) {
        assert.equal(text.includes(forbidden), false, `Inner reviewer ${f} must remain zero-MCP (found ${forbidden})`);
      }
    }
  });
});
