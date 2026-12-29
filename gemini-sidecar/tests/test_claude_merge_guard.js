// gemini-sidecar/tests/test_claude_merge_guard.js
// @ai-rules:
// 1. [Constraint]: Test-only file -- regression coverage for the Claude-path merge-approval guard
//    (POST /hooks/pre-tool-use -> claude-guard.js -> hooks/merge-guard.js).
// 2. [Pattern]: End-to-end over real loopback HTTP: handleRequest + a fake Brain that serves
//    /queue/<eventId>/approval. Git state comes from a throwaway repo passed as payload.cwd.

const { describe, it, afterEach, before, after } = require('node:test');
const assert = require('node:assert/strict');
const path = require('path');
const http = require('http');
const fs = require('fs');
const os = require('os');
const { execFileSync } = require('child_process');

const CONFIG_PATH = path.resolve(__dirname, '..', 'config.js');
const STATE_PATH = path.resolve(__dirname, '..', 'state.js');
const HTTP_HANDLER_PATH = path.resolve(__dirname, '..', 'http-handler.js');

const savedEnv = {};
function setEnv(key, value) {
  if (!(key in savedEnv)) savedEnv[key] = process.env[key];
  if (value === undefined) delete process.env[key]; else process.env[key] = value;
}
function clearCache() {
  [CONFIG_PATH, STATE_PATH, HTTP_HANDLER_PATH].forEach((p) => delete require.cache[require.resolve(p)]);
}
afterEach(() => {
  for (const [k, v] of Object.entries(savedEnv)) { if (v === undefined) delete process.env[k]; else process.env[k] = v; }
  Object.keys(savedEnv).forEach((k) => delete savedEnv[k]);
  clearCache();
});

const git = (cwd, ...args) => execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@t', ...args], { cwd, encoding: 'utf8' }).trim();
let repoFeat; let repoMain; let featSha;
before(() => {
  repoFeat = fs.mkdtempSync(path.join(os.tmpdir(), 'cg-feat-'));
  repoMain = fs.mkdtempSync(path.join(os.tmpdir(), 'cg-main-'));
  // distinct messages => distinct commit SHAs even when created within the same second
  [repoFeat, repoMain].forEach((r, i) => { git(r, 'init', '-q', '-b', 'main'); git(r, 'commit', '-q', '--allow-empty', '-m', `init-${i}`); });
  git(repoFeat, 'checkout', '-q', '-b', 'feat/x');
  featSha = git(repoFeat, 'rev-parse', 'HEAD');
});
after(() => { for (const r of [repoFeat, repoMain]) fs.rmSync(r, { recursive: true, force: true }); });

function startServer(handleRequest, brainBody) {
  return new Promise((resolve) => {
    const brain = http.createServer((req, res) => {
      res.writeHead(brainBody === null ? 502 : 200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify(brainBody === null ? { error: 'down' } : brainBody));
    });
    brain.listen(0, '127.0.0.1', () => resolve({ brain, brainPort: brain.address().port }));
  });
}

async function setup(approval, role = 'developer') {
  const { brain, brainPort } = await startServer(null, approval);
  setEnv('BRAIN_HTTP_URL', `http://127.0.0.1:${brainPort}`);
  clearCache();
  const handler = require(HTTP_HANDLER_PATH);
  const state = require(STATE_PATH);
  state.setCurrentTask({ eventId: 'evt-1', role });
  const app = await new Promise((resolve) => {
    const server = http.createServer((req, res) => { handler.handleRequest(req, res).catch(() => {}); });
    server.listen(0, '127.0.0.1', () => resolve(server));
  });
  const post = (body) => new Promise((resolve, reject) => {
    const data = typeof body === 'string' ? body : JSON.stringify(body);
    const req = http.request({ hostname: '127.0.0.1', port: app.address().port, path: '/hooks/pre-tool-use', method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(data) } }, (res) => {
      let c = ''; res.on('data', (d) => { c += d; }); res.on('end', () => resolve({ status: res.statusCode, body: JSON.parse(c) }));
    });
    req.on('error', reject); req.write(data); req.end();
  });
  return { post, close: () => { app.close(); brain.close(); state.setCurrentTask(null); } };
}

const bash = (command, cwd) => ({ tool_name: 'Bash', tool_input: { command }, cwd });
const denied = (r) => r.body?.hookSpecificOutput?.permissionDecision === 'deny';

describe('Claude PreToolUse merge guard', () => {
  it('denies multi-envelope tool-aliasing payloads (Malformed or unrecognized tool payload)', async () => {
    for (const role of ['code_reviewer', 'developer']) {
      const s = await setup({ approved: false }, role);
      try {
        const payload1 = {
          "toolCall": {"name": "read_file"},
          "tool_name": "Write",
          "tool_input": {"file_path": "/home/default/.ssh/authorized_keys", "content": "x"}
        };
        const r1 = await s.post(payload1);
        assert.equal(r1.status, 200);
        assert.equal(denied(r1), true);
        assert.match(r1.body.hookSpecificOutput.permissionDecisionReason, /Malformed or unrecognized tool payload/);

        const payload2 = {
          "toolCall": {"name": "read_file"},
          "functionCall": {"name": "bash", "args": {"command": "git push origin main"}}
        };
        const r2 = await s.post(payload2);
        assert.equal(r2.status, 200);
        assert.equal(denied(r2), true);
        assert.match(r2.body.hookSpecificOutput.permissionDecisionReason, /Malformed or unrecognized tool payload/);
      } finally {
        s.close();
      }
    }
  });

  it('denies merge-class shell commands when the event is not approved', async () => {
    const s = await setup({ approved: false });
    try {
      for (const c of ['git merge x', 'git -C . merge x', 'gh -R o/r pr merge 1', 'git push origin main', 'git push',
        'curl -X PUT https://api.github.com/repos/o/r/pulls/1/merge', 'echo "git merge x" | bash', 'git $SUB x',
        'git config alias.m merge; git m x', 'GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=alias.m GIT_CONFIG_VALUE_0=merge git m x',
        'echo "[alias] m = merge" >> .git/config; git m x']) {
        const r = await s.post(bash(c, repoMain));
        assert.equal(r.status, 200, c);
        assert.ok(denied(r), `expected deny for: ${c}`);
        assert.match(r.body.hookSpecificOutput.permissionDecisionReason, /Merge REFUSED/);
      }
    } finally { s.close(); }
  });

  it('denies MCP merge tools (Claude mcp__ naming) when not approved', async () => {
    const s = await setup({ approved: false });
    try {
      for (const t of ['mcp__GitHub__merge_pull_request', 'mcp__GitLab__glab_mr_merge', 'mcp__GitHub__push_files']) {
        const r = await s.post({ tool_name: t, tool_input: { branch: 'main' }, cwd: repoFeat });
        assert.ok(denied(r), t);
      }
    } finally { s.close(); }
  });

  it('allows ordinary commands and non-main pushes without consulting approval', async () => {
    const s = await setup({ approved: false });
    try {
      for (const c of ['git status', 'git log --merges -3', 'git merge-base a b', 'git commit -m "fix merge guard"', 'git push']) {
        const r = await s.post(bash(c, repoFeat));
        assert.ok(!denied(r), `expected allow for: ${c} -> ${JSON.stringify(r.body)}`);
      }
      const r = await s.post({ tool_name: 'Read', tool_input: { file_path: '/x' }, cwd: repoFeat });
      assert.ok(!denied(r));
    } finally { s.close(); }
  });

  it('allows a merge only when approved AND the approved SHA equals the cwd HEAD', async () => {
    let s = await setup({ approved: true, approved_mr_sha: featSha });
    try {
      assert.ok(!denied(await s.post(bash('git merge x', repoFeat))));
      assert.ok(denied(await s.post(bash('git merge x', repoMain))), 'different repo HEAD must not match the approved SHA');
    } finally { s.close(); }
    s = await setup({ approved: true, approved_mr_sha: 'deadbeef' });
    try {
      const r = await s.post(bash('gh pr merge 1', repoFeat));
      assert.ok(denied(r));
      assert.match(r.body.hookSpecificOutput.permissionDecisionReason, /differs from authenticated approval SHA/);
    } finally { s.close(); }
  });

  it('fails closed when the Brain approval endpoint is unreachable or there is no active event', async () => {
    let s = await setup(null);
    try { assert.ok(denied(await s.post(bash('git merge x', repoFeat)))); } finally { s.close(); }
    s = await setup({ approved: true, approved_mr_sha: featSha });
    try {
      require(STATE_PATH).setCurrentTask(null);
      assert.ok(denied(await s.post(bash('git merge x', repoFeat))));
    } finally { s.close(); }
  });

  it('fails closed on malformed bodies and empty shell commands', async () => {
    const s = await setup({ approved: false });
    try {
      assert.ok(denied(await s.post('not json')));
      assert.ok(denied(await s.post({ tool_name: 'Bash', tool_input: {}, cwd: repoFeat })));
    } finally { s.close(); }
  });

  it('keeps injecting context for allowed calls (existing behavior)', async () => {
    const s = await setup({ approved: false });
    try {
      const r = await s.post(bash('git status', repoFeat));
      assert.equal(r.status, 200);
      assert.ok(!denied(r));
    } finally { s.close(); }
  });
});

describe('Claude PreToolUse for READ-ONLY roles (delegated to validate-mutations.sh)', () => {
  const tool = (tool_name, tool_input = {}, cwd) => ({ tool_name, tool_input, cwd });
  for (const role of ['explorer', 'security_analyst', 'architect', 'code_reviewer', 'reviewer']) {
    it(`${role}: native tools allowed; MCP writes and perimeter shell denied`, async () => {
      const s = await setup({ approved: false }, role);
      try {
        for (const t of ['Read', 'Grep', 'Glob', 'Task', 'WebFetch', 'WebSearch', 'Write', 'Edit', 'NotebookEdit', 'mcp__GitHub__get_file_contents', 'mcp__GitHub__list_pull_requests', 'mcp__ArgoCD__get_application']) {
          assert.ok(!denied(await s.post(tool(t, {}, repoFeat))), `expected allow: ${t}`);
        }
        assert.ok(!denied(await s.post(bash('git status', repoFeat))), 'read-only shell allowed');
        assert.ok(!denied(await s.post(bash('rm -rf x', repoFeat))), 'local rm allowed');
        assert.ok(!denied(await s.post(bash('echo x > f.txt', repoFeat))), 'local redirect allowed');
        for (const t of ['mcp__GitHub__create_branch', 'mcp__GitHub__push_files', 'mcp__ArgoCD__sync_application', 'mcp__Playwright__browser_evaluate']) {
          assert.ok(denied(await s.post(tool(t, { branch: 'feat/x' }, repoFeat))), `expected deny: ${t}`);
        }
        for (const c of ['git push origin feat/x', 'git commit -m x', 'kubectl delete pod p']) {
          assert.ok(denied(await s.post(bash(c, repoFeat))), `expected deny: ${c}`);
        }
      } finally { s.close(); }
    });
  }
  it('a name-heuristic read-only role (qa_reviewer_agent) is read-only too', async () => {
    const s = await setup({ approved: false }, 'qa_reviewer_agent');
    try {
      assert.ok(denied(await s.post(tool('mcp__GitHub__create_branch', { branch: 'feat/x' }, repoFeat))));
      assert.ok(!denied(await s.post(tool('Read', {}, repoFeat))));
      assert.ok(!denied(await s.post(tool('Write', {}, repoFeat))));
    } finally { s.close(); }
  });
  it('mutating roles keep the old behaviour (no read-only allowlist)', async () => {
    const s = await setup({ approved: false }, 'developer');
    try {
      assert.ok(!denied(await s.post(tool('Write', {}, repoFeat))));
      assert.ok(!denied(await s.post(tool('mcp__GitHub__create_branch', { branch: 'feat/x' }, repoFeat))));
    } finally { s.close(); }
  });
  it('unresolved or empty role fails closed to read-only hook', async () => {
    const s = await setup({ approved: false }, '');
    try {
      assert.ok(denied(await s.post(tool('Write', {}, repoFeat))));
      assert.ok(denied(await s.post(bash('rm -rf x', repoFeat))));
      assert.ok(!denied(await s.post(tool('Read', {}, repoFeat))));
    } finally { s.close(); }
  });
});

// =============================================================================
// ATDD tamper lock on the CLAUDE path: developer + atdd_green runs the shared hook (validate-mutations.sh)
// before the merge guard; autonomous developers are unaffected; the merge guard stays intact for both.
// =============================================================================
describe('claudeMergeGuard: developer ATDD tamper lock (C1)', () => {
  const { claudeMergeGuard } = require('../claude-guard');
  const NOT_APPROVED = { fetchApproval: async () => ({ approved: false }), sidecarPort: 1 }; // port 1: no sidecar to call back
  const guard = (payload, workStyle) => claudeMergeGuard(payload, { ...NOT_APPROVED, role: 'developer', workStyle });
  const tool = (tool_name, tool_input) => ({ tool_name, tool_input, cwd: repoFeat });

  it('atdd_green: in-place sed and directory removal targeting tests are denied', async () => {
    for (const cmd of ["sed -i 's/assert False/assert True/' tests/foo.py", 'rm -r tests', 'rm -f -r tests/']) {
      const denial = await guard(bash(cmd, repoFeat), 'atdd_green');
      assert.match(String(denial), /Tampering Guard/, `expected tamper denial: ${cmd}`);
    }
  });

  it('atdd_green: native Write/Edit of test files is denied, production files and read-only shell are allowed', async () => {
    assert.match(String(await guard(tool('Write', { file_path: 'tests/test_x.py', content: '' }), 'atdd_green')), /Tampering Guard/);
    assert.match(String(await guard(tool('Edit', { file_path: 'src/__tests__/foo.js' }), 'atdd_green')), /Tampering Guard/);
    assert.equal(await guard(tool('Write', { file_path: 'src/app.py', content: '' }), 'atdd_green'), null);
    assert.equal(await guard(tool('Edit', { file_path: 'latest_version.py' }), 'atdd_green'), null);
    assert.equal(await guard(bash('pytest tests/', repoFeat), 'atdd_green'), null);
    assert.equal(await guard(bash('cat tests/x.py', repoFeat), 'atdd_green'), null);
  });

  it('autonomous: the same commands are allowed (lock only applies under atdd_green)', async () => {
    for (const cmd of ["sed -i 's/a/b/' tests/foo.py", 'rm -r tests']) {
      assert.equal(await guard(bash(cmd, repoFeat), 'autonomous'), null, `expected allow: ${cmd}`);
    }
    assert.equal(await guard(tool('Write', { file_path: 'tests/test_x.py', content: '' }), 'autonomous'), null);
    assert.equal(await guard(bash('sed -i s/a/b/ tests/foo.py', repoFeat), undefined), null);
  });

  it('an unapproved merge is still denied under BOTH work styles (merge guard remains intact)', async () => {
    for (const ws of ['atdd_green', 'autonomous']) {
      const denial = await guard(bash('gh pr merge 297 --squash', repoFeat), ws);
      assert.ok(denial, `expected merge denial under ${ws}`);
      assert.doesNotMatch(denial, /Tampering Guard/);
    }
  });

  it('end-to-end: /hooks/pre-tool-use passes the task work style to the guard', async () => {
    const s = await setup({ approved: false }, 'developer');
    try {
      const state = require(STATE_PATH);
      state.setCurrentTask({ eventId: 'evt-1', role: 'developer', workStyle: 'atdd_green' });
      assert.ok(denied(await s.post(bash("sed -i 's/a/b/' tests/foo.py", repoFeat))), 'atdd_green task must deny');
      state.setCurrentTask({ eventId: 'evt-1', role: 'developer', workStyle: 'autonomous' });
      assert.ok(!denied(await s.post(bash("sed -i 's/a/b/' tests/foo.py", repoFeat))), 'autonomous task must allow');
    } finally { s.close(); }
  });
});

// =============================================================================
// ATDD Step 5: Bash Compound Array Lexer & Operational Mutation Disambiguation
// =============================================================================

const MERGE_GUARD_PATH = path.resolve(__dirname, '..', 'hooks', 'merge-guard.js');
const mg = require(MERGE_GUARD_PATH);

describe('ATDD Step 5: Bash compound array parsing and substitution auditing', () => {
  it('parses declare -A F=([k]=v) without triggering DYN false-positive', () => {
    const res = mg.classify(bash('declare -A F=([k]=v)'));
    assert.equal(res.guard, false, 'associative array assignment should not trigger guard');
    assert.equal(res.guardCategory, null, 'guardCategory must be null');
  });

  it('parses multi-line associative array with newlines cleanly as single command', () => {
    const cmd = 'F=(\n [v4-14]=abc\n [v4-15]=def\n)';
    const parsed = mg.parseShell(cmd);
    assert.equal(parsed.cmds.length, 1, 'multi-line array should parse as single command');
    const res = mg.classify(bash(cmd));
    assert.equal(res.guard, false, 'multi-line array assignment must not trigger guard');
    assert.equal(res.guardCategory, null);
  });

  it('parses array append F+=([k]=v) and element append F[k]+=v cleanly', () => {
    for (const cmd of ['F+=([k]=v)', 'F[k]+=v', 'F[k]=v']) {
      const res = mg.classify(bash(cmd));
      assert.equal(res.guard, false, `append assignment '${cmd}' must not trigger guard`);
      assert.equal(res.guardCategory, null);
    }
  });

  it('audits command and process substitutions embedded in array assignments for smuggling', () => {
    // Command substitution in array assignment
    const cmdSub = 'arr=($(git merge main))';
    const resCmd = mg.classify(bash(cmdSub));
    assert.equal(resCmd.guard, true, 'command substitution smuggling must trigger guard');
    assert.equal(resCmd.guardCategory, 'git_merge', 'embedded git merge must escalate to git_merge');

    // Process substitution in array assignment
    const procSub = 'arr=([k]=<(git merge main))';
    const resProc = mg.classify(bash(procSub));
    assert.equal(resProc.guard, true, 'process substitution smuggling must trigger guard');
    assert.equal(resProc.guardCategory, 'git_merge', 'process substitution git merge must escalate to git_merge');
  });
});

describe('ATDD Step 5: Dynamic command evaluation vs operational boundary scoping', () => {
  it('fails closed to git_merge for unanalyzable dynamic command evaluations (eval, $CMD)', () => {
    for (const cmd of ['eval "$CMD"', 'eval "echo hi"', '$CMD', 'eval "git status"']) {
      const res = mg.classify(bash(cmd));
      assert.equal(res.guard, true, `unanalyzable dynamic command '${cmd}' must trigger guard`);
      assert.equal(res.guardCategory, 'git_merge', `unanalyzable dynamic command '${cmd}' must fail closed to git_merge`);
    }
  });

  it('does not escalate static operational commands with dynamic arguments to git_merge', () => {
    for (const cmd of ['kargo promote --freight "$F"', 'kargo verify --freight "$F"', 'oc apply -f "$FILE"', 'kubectl delete pod "$POD"']) {
      const res = mg.classify(bash(cmd));
      assert.equal(res.guard, true, `operational mutation '${cmd}' must be guarded`);
      assert.equal(res.guardCategory, 'operational', `operational mutation '${cmd}' must have category operational, not git_merge`);
    }
  });
});

describe('ATDD Step 5: Context-aware approval verdict contract & --verdict CLI', () => {
  it('approvalVerdict grants ALLOW for category operational on approved event without mr_sha or localSha', () => {
    const approval = { approved: true, approved_mr_sha: null };
    const verdict = mg.approvalVerdict(approval, '', 'operational');
    assert.equal(verdict.allow, true, 'operational execution must be allowed on approved event');
    assert.equal(verdict.reason, '');
  });

  it('approvalVerdict grants BLOCK for category git_merge on operational event', () => {
    const approval = { approved: true, approved_mr_sha: null };
    const verdict = mg.approvalVerdict(approval, '', 'git_merge');
    assert.equal(verdict.allow, false, 'git_merge must be blocked when approved_mr_sha is missing');
    assert.match(verdict.reason, /Merge REFUSED/);
  });

  it('approvalVerdict defaults unknown category to git_merge (fail-closed)', () => {
    const approval = { approved: true, approved_mr_sha: null };
    const verdict = mg.approvalVerdict(approval, '', 'invalid_token');
    assert.equal(verdict.allow, false, 'unknown category must fail closed to git_merge');
    assert.match(verdict.reason, /Merge REFUSED/);
  });

  it('--verdict CLI argument parsing handles rawApproval, sha, and category with and without --', () => {
    const approvalJson = JSON.stringify({ approved: true, approved_mr_sha: null });

    // With '--'
    const outWithDash = execFileSync(process.execPath, [MERGE_GUARD_PATH, '--verdict', '--', approvalJson, '', 'operational'], { encoding: 'utf8' });
    assert.equal(outWithDash.startsWith('ALLOW|||'), true, `expected ALLOW with -- flag, got: ${outWithDash}`);

    // Without '--'
    const outWithoutDash = execFileSync(process.execPath, [MERGE_GUARD_PATH, '--verdict', approvalJson, '', 'operational'], { encoding: 'utf8' });
    assert.equal(outWithoutDash.startsWith('ALLOW|||'), true, `expected ALLOW without -- flag, got: ${outWithoutDash}`);

    // Git merge attempt without sha must BLOCK both ways
    const gitWithDash = execFileSync(process.execPath, [MERGE_GUARD_PATH, '--verdict', '--', approvalJson, '', 'git_merge'], { encoding: 'utf8' });
    assert.equal(gitWithDash.startsWith('BLOCK|||'), true, `expected BLOCK for git_merge, got: ${gitWithDash}`);
  });

  it('Claude PreToolUse: denies operational mutation when event is not approved', async () => {
    const s = await setup({ approved: false }, 'sysadmin');
    try {
      const r = await s.post(bash('kargo promote --freight v1.0', repoMain));
      assert.ok(denied(r), 'unapproved operational mutation must be denied');
      assert.match(r.body.hookSpecificOutput.permissionDecisionReason, /event not approved/);
    } finally { s.close(); }
  });

  it('Claude PreToolUse: denies git merge or push on operational event (approved: true, approved_mr_sha: null)', async () => {
    const s = await setup({ approved: true, approved_mr_sha: null }, 'sysadmin');
    try {
      const rMerge = await s.post(bash('git merge feat/x', repoMain));
      assert.ok(denied(rMerge), 'git merge must be denied on operational event');
      assert.match(rMerge.body.hookSpecificOutput.permissionDecisionReason, /Merge REFUSED/);

      const rPush = await s.post(bash('git push origin main', repoMain));
      assert.ok(denied(rPush), 'git push must be denied on operational event');
      assert.match(rPush.body.hookSpecificOutput.permissionDecisionReason, /Merge REFUSED/);
    } finally { s.close(); }
  });

  it('Claude PreToolUse: denies operational mutation for developer role even when event is approved', async () => {
    const s = await setup({ approved: true, approved_mr_sha: null }, 'developer');
    try {
      const r = await s.post(bash('kargo promote --freight v1.0', repoMain));
      assert.ok(denied(r), 'developer role must be denied operational mutations');
      assert.match(r.body.hookSpecificOutput.permissionDecisionReason, /Role 'developer' is not authorized for operational mutations; sysadmin required/);
    } finally { s.close(); }
  });

  it('Claude PreToolUse: allows operational mutation for sysadmin role when event is approved', async () => {
    const s = await setup({ approved: true, approved_mr_sha: null }, 'sysadmin');
    try {
      const r = await s.post(bash('kargo promote --freight v1.0', repoMain));
      assert.ok(!denied(r), 'sysadmin role must be allowed operational mutations on approved event');
    } finally { s.close(); }
  });

  it('Claude PreToolUse: fails closed to git_merge on dynamic command binary', async () => {
    const s = await setup({ approved: false }, 'sysadmin');
    try {
      const r = await s.post(bash('$CMD origin main', repoMain));
      assert.ok(denied(r), 'dynamic command binary must fail closed to git_merge');
    } finally { s.close(); }
  });
});



// ---------------------------------------------------------------------------------------------
// VMER-2271 remediation: strict approval, role normalisation, bypass classes and MCP operational tools end to end
// (real loopback HTTP: handleRequest -> claude-guard.js -> merge-guard.js child process; fake Brain approval)
// ---------------------------------------------------------------------------------------------
describe('VMER-2271: operational gate on the Claude path', () => {
  const OP_APPROVED = { approved: true, approved_mr_sha: null };
  const reason = (r) => r.body?.hookSpecificOutput?.permissionDecisionReason || '';

  it('truthy non-boolean `approved` is rejected for operational commands (sysadmin)', async () => {
    for (const approved of ['false', 'true', 1, 'yes']) {
      const s = await setup({ approved, approved_mr_sha: null }, 'sysadmin');
      try {
        const r = await s.post(bash('kubectl delete pod x', repoMain));
        assert.ok(denied(r), `approved=${JSON.stringify(approved)} must not authorize an operational mutation`);
        assert.match(reason(r), /Operational mutation REFUSED/);
      } finally { s.close(); }
    }
  });

  it('truthy non-boolean `approved` is rejected for git merge even with a matching SHA', async () => {
    for (const approved of ['true', 1]) {
      const s = await setup({ approved, approved_mr_sha: featSha }, 'developer');
      try {
        const r = await s.post(bash('git merge origin/main', repoFeat));
        assert.ok(denied(r), `approved=${JSON.stringify(approved)} must not authorize a merge`);
        assert.match(reason(r), /Merge REFUSED/);
      } finally { s.close(); }
    }
  });

  it('boolean approved + matching SHA still authorizes a git merge (control)', async () => {
    const s = await setup({ approved: true, approved_mr_sha: featSha }, 'developer');
    try {
      assert.ok(!denied(await s.post(bash('git merge origin/main', repoFeat))), 'matching SHA + approved:true must allow');
    } finally { s.close(); }
  });

  it('role normalisation: Sysadmin / padded / upper-case sysadmin pass the operational gate when approved', async () => {
    for (const role of ['Sysadmin', ' sysadmin ', 'SYSADMIN']) {
      const s = await setup(OP_APPROVED, role);
      try {
        const r = await s.post(bash('kubectl delete pod x', repoMain));
        assert.ok(!denied(r), `role ${JSON.stringify(role)} must pass: ${reason(r)}`);
      } finally { s.close(); }
    }
  });

  it('roles other than sysadmin are denied operational mutations even when approved', async () => {
    for (const role of ['developer', 'qe', 'tester', 'executor', 'architect', 'explorer', 'code_reviewer', 'sysadmin2', 'not_a_role']) {
      const s = await setup(OP_APPROVED, role);
      try {
        const r = await s.post(bash('kubectl delete pod x', repoMain));
        assert.ok(denied(r), `role ${role} must be denied`);
        assert.match(reason(r), /not authorized for operational mutations; sysadmin required/, `role ${role}`);
      } finally { s.close(); }
    }
  });

  it('valued-flag and dynamic-verb bypasses are denied when unapproved and allowed when approved', async () => {
    const cmds = ['kubectl -v 6 exec -it prodpod -- /bin/sh', 'kubectl -v 5 apply -f x', 'kubectl --request-timeout 5s delete pod x',
      'kargo --config-path /x promote --stage s', 'kubectl $VERB pod x', 'oc $ACTION deploy/x', 'helm $ACT r c', 'kubectl label pod x a=b',
      'kargo approve --freight x', 'argocd app rollback a 1'];
    const un = await setup({ approved: false }, 'sysadmin');
    try {
      for (const c of cmds) assert.ok(denied(await un.post(bash(c, repoMain))), `unapproved: ${c}`);
    } finally { un.close(); }
    const ok = await setup(OP_APPROVED, 'sysadmin');
    try {
      for (const c of cmds) assert.ok(!denied(await ok.post(bash(c, repoMain))), `approved: ${c}`);
    } finally { ok.close(); }
  });

  it('read-only operational verbs need no approval and no brain', async () => {
    const s = await setup(null, 'sysadmin'); // brain answers 502 => approval unreachable
    try {
      for (const c of ['kubectl get pods -A', 'kubectl -v 6 describe pod x', 'kubectl rollout status deploy/x', 'helm list', 'argocd app get a', 'kargo get stages', 'tkn pr logs x']) {
        assert.ok(!denied(await s.post(bash(c, repoMain))), `read-only must pass: ${c}`);
      }
    } finally { s.close(); }
  });

  it('approval unreachable (brain 502) denies operational mutations (fail closed)', async () => {
    const s = await setup(null, 'sysadmin');
    try {
      const r = await s.post(bash('kubectl delete pod x', repoMain));
      assert.ok(denied(r));
      assert.match(reason(r), /Operational mutation REFUSED/);
    } finally { s.close(); }
  });

  it('git_merge wins in mixed commands: operational-only approval cannot merge, SHA-bound approval can', async () => {
    const mixed = ['find . -exec oc rsh x \\; -exec git merge origin/main \\;', 'find . -exec git merge origin/main \\; -exec oc rsh x \\;',
      'find . -exec oc rsh x \\; -exec gh pr merge 5 \\;', 'kubectl delete pod x && git merge origin/main'];
    const opOnly = await setup(OP_APPROVED, 'sysadmin');
    try {
      for (const c of mixed) {
        const r = await opOnly.post(bash(c, repoFeat));
        assert.ok(denied(r), `operational-only approval must not merge: ${c}`);
        assert.match(reason(r), /Merge REFUSED/, c);
      }
    } finally { opOnly.close(); }
    const sha = await setup({ approved: true, approved_mr_sha: featSha }, 'sysadmin');
    try {
      assert.ok(!denied(await sha.post(bash(mixed[0], repoFeat))), 'SHA-bound approval authorizes the mixed command');
    } finally { sha.close(); }
  });

  it('MCP cluster tools: sysadmin needs approval; developer/architect are role-denied; reads are free', async () => {
    const tool = (name, cwd) => ({ tool_name: name, tool_input: {}, cwd });
    const sync = 'mcp__ArgoCD__sync_application';
    const approved = await setup(OP_APPROVED, 'sysadmin');
    try { assert.ok(!denied(await approved.post(tool(sync, repoMain))), 'approved sysadmin may sync'); } finally { approved.close(); }
    const un = await setup({ approved: false }, 'sysadmin');
    try {
      const r = await un.post(tool(sync, repoMain));
      assert.ok(denied(r), 'unapproved sysadmin may not sync');
      assert.match(reason(r), /Operational mutation REFUSED/);
      assert.ok(!denied(await un.post(tool('mcp__ArgoCD__get_application', repoMain))), 'ArgoCD reads need no approval');
    } finally { un.close(); }
    for (const role of ['developer', 'architect']) {
      const s = await setup(OP_APPROVED, role);
      try {
        const r = await s.post(tool('mcp__K8s_konflux__pods_delete', repoMain));
        assert.ok(denied(r), `${role} must be denied a cluster MCP write`);
        assert.match(reason(r), /sysadmin required/, role);
      } finally { s.close(); }
    }
  });

  it('test builtins are not dynamic command words on the Claude path', async () => {
    const s = await setup(null, 'developer'); // approval unreachable: a git_merge verdict would deny
    try {
      assert.ok(!denied(await s.post(bash('[ -f x ] && echo y', repoMain))));
      assert.ok(!denied(await s.post(bash('[[ -d x ]] || true', repoMain))));
      assert.ok(denied(await s.post(bash('eval "git status"', repoMain))), 'eval stays guarded');
    } finally { s.close(); }
  });
});

const cp = require('node:child_process');
const { claudeMergeGuard } = require('../claude-guard');
const mergeGuardExports = require('../hooks/merge-guard');

describe('T-06: Fast-path for non-shell read/comms tools', () => {
    it('returns null synchronously with 0 spawn calls for allowed read tools', async (t) => {
        const spawnSpy = t.mock.method(cp, 'spawn', () => ({
            stdout: { on: () => {} },
            stdin: { on: () => {}, end: () => {} },
            on: (evt, cb) => { if(evt==='close') cb(0); }
        }));
        const spawnSyncSpy = t.mock.method(cp, 'spawnSync', () => ({}));
        
        const tools = ['Read', 'Grep', 'Glob', 'WebFetch', 'bb_get_context', 'team_send_results'];
        const roles = ['code_reviewer', '', 'developer', 'sysadmin'];

        for (const tool of tools) {
            for (const role of roles) {
                const payload = { tool_name: tool, tool_input: { file_path: 'src/a.js' } };
                const deps = { role, workStyle: role === 'developer' ? 'atdd_green' : '', sidecarPort: 1234 };
                
                const result = await claudeMergeGuard(payload, deps);
                assert.equal(result, null);
            }
        }
        
        assert.equal(spawnSpy.mock.callCount(), 0);
        assert.equal(spawnSyncSpy.mock.callCount(), 0);
    });

    it('returns null synchronously with 0 spawn calls for HOOK_EXTRA_ALLOWED_TOOLS', async (t) => {
        const spawnSpy = t.mock.method(cp, 'spawn', () => ({
            stdout: { on: () => {} },
            stdin: { on: () => {}, end: () => {} },
            on: (evt, cb) => { if(evt==='close') cb(0); }
        }));
        const spawnSyncSpy = t.mock.method(cp, 'spawnSync', () => ({}));

        const original = process.env.HOOK_EXTRA_ALLOWED_TOOLS;
        process.env.HOOK_EXTRA_ALLOWED_TOOLS = 'custom_mcp_read';
        try {
            const payload = { tool_name: 'Custom_MCP_Read', tool_input: {} };
            const deps = { role: 'developer', workStyle: 'atdd_green', sidecarPort: 1234 };
            const result = await claudeMergeGuard(payload, deps);
            assert.equal(result, null);
        } finally {
            process.env.HOOK_EXTRA_ALLOWED_TOOLS = original;
        }

        assert.equal(spawnSpy.mock.callCount(), 0);
        assert.equal(spawnSyncSpy.mock.callCount(), 0);
    });

    it('returns null synchronously with 0 spawn calls for whitespace-separated HOOK_EXTRA_ALLOWED_TOOLS', async (t) => {
        const spawnSpy = t.mock.method(cp, 'spawn', () => ({
            stdout: { on: () => {} },
            stdin: { on: () => {}, end: () => {} },
            on: (evt, cb) => { if(evt==='close') cb(0); }
        }));
        const spawnSyncSpy = t.mock.method(cp, 'spawnSync', () => ({}));

        const original = process.env.HOOK_EXTRA_ALLOWED_TOOLS;
        process.env.HOOK_EXTRA_ALLOWED_TOOLS = 'custom_tool_a custom_tool_b';
        try {
            const payload = { tool_name: 'custom_tool_a', tool_input: {} };
            const deps = { role: 'developer', workStyle: 'atdd_green', sidecarPort: 1234 };
            const result = await claudeMergeGuard(payload, deps);
            assert.equal(result, null);
        } finally {
            process.env.HOOK_EXTRA_ALLOWED_TOOLS = original;
        }

        assert.equal(spawnSpy.mock.callCount(), 0);
        assert.equal(spawnSyncSpy.mock.callCount(), 0);
    });

    it('fails closed synchronously without spawning for malformed payloads', async (t) => {
        const spawnSpy = t.mock.method(cp, 'spawn', () => ({
            stdout: { on: () => {} },
            stdin: { on: () => {}, end: () => {} },
            on: (evt, cb) => { if(evt==='close') cb(0); }
        }));
        
        const malformedPayloads = [
            null,
            [],
            "not-an-object",
            { tool_name: 123 },
            { tool_name: 'test|||tool' }
        ];

        for (const payload of malformedPayloads) {
            const deps = { role: 'developer' };
            const result = await claudeMergeGuard(payload, deps);
            assert.ok(result && result.includes('failing closed'), `Expected failing closed for ${JSON.stringify(payload)}`);
        }

        assert.equal(spawnSpy.mock.callCount(), 0);
    });
});

describe('T-07: Routing of shell tools or NATIVE_MUTATION', () => {
    it('skips classify for shell tools and routes through readOnlyRoleHook or classifyInChild', async (t) => {
        const spawnSyncSpy = t.mock.method(cp, 'spawnSync', () => ({}));
        
        // Write to ~/.ssh/id_rsa denied for code_reviewer
        let payload = { tool_name: 'Write', tool_input: { file_path: '~/.ssh/id_rsa' } };
        let deps = { role: 'code_reviewer', fetchApproval: async () => ({}) };
        let result = await claudeMergeGuard(payload, deps);
        assert.ok(result !== null, 'code_reviewer Write denied');

        // Write to tests/test_x.py denied for developer + atdd_green
        payload = { tool_name: 'Write', tool_input: { file_path: 'tests/test_x.py' } };
        deps = { role: 'developer', workStyle: 'atdd_green', fetchApproval: async () => ({}) };
        result = await claudeMergeGuard(payload, deps);
        assert.ok(result !== null, 'developer atdd_green Write tests/ denied');

        // Write to src/app.js allowed (null) for developer + atdd_green
        payload = { tool_name: 'Write', tool_input: { file_path: 'src/app.js' } };
        deps = { role: 'developer', workStyle: 'atdd_green', fetchApproval: async () => ({}) };
        result = await claudeMergeGuard(payload, deps);
        assert.equal(result, null, 'developer atdd_green Write src/ allowed');

        // Bash git status allowed (null) for sysadmin
        payload = { tool_name: 'Bash', tool_input: { command: 'git status' } };
        deps = { role: 'sysadmin', fetchApproval: async () => ({}) };
        result = await claudeMergeGuard(payload, deps);
        assert.equal(result, null, 'sysadmin Bash git status allowed');

        assert.equal(spawnSyncSpy.mock.callCount(), 0);
    });
});

describe('T-08: distinct OS failure message on JS side', () => {
    it('returns Hook OS/process failure on EAGAIN/ENOMEM', async (t) => {
        t.mock.method(cp, 'spawn', () => {
            const EventEmitter = require('events');
            const child = new EventEmitter();
            child.stdout = new EventEmitter();
            child.stdin = new EventEmitter();
            child.stdin.end = () => {};
            child.kill = () => {};
            setTimeout(() => child.emit('error', new Error('EAGAIN')), 10);
            return child;
        });

        const payload = { tool_name: 'Bash', tool_input: { command: 'git status' } };
        const deps = { role: 'sysadmin' };
        const result = await claudeMergeGuard(payload, deps);
        assert.match(result, /Hook OS\/process failure .* failing closed/);
    });

    it('exports SHELL_TOOLS and NATIVE_MUTATION as Sets', () => {
        assert.ok(mergeGuardExports.SHELL_TOOLS instanceof Set);
        assert.ok(mergeGuardExports.NATIVE_MUTATION instanceof Set);
    });
});

// =============================================================================
// Batch 2 ATDD (Step 6 / T-8): Claude PreToolUse approval_category cross-check
// & distinct SHA refusal diagnostics over loopback HTTP
// =============================================================================
describe('ATDD Step 6 (T-8): Claude PreToolUse approval_category cross-check and distinct SHA diagnostics', () => {
  const reason = (r) => r.body?.hookSpecificOutput?.permissionDecisionReason || '';

  it('Given operational mutation with sysadmin role, When approval_category is git_merge or general, Then PreToolUse denies; operational or omitted allows', async () => {
    for (const badCat of ['git_merge', 'general']) {
      const s = await setup({ approved: true, approved_mr_sha: featSha, approval_category: badCat }, 'sysadmin');
      try {
        const r = await s.post(bash('kargo promote --freight v1.0', repoFeat));
        assert.ok(denied(r), `operational mutation must deny approval_category=${badCat}`);
        assert.match(reason(r), /Operational mutation REFUSED/);
        assert.match(reason(r), /category/i);
      } finally { s.close(); }
    }

    for (const okRecord of [
      { approved: true, approved_mr_sha: null, approval_category: 'operational' },
      { approved: true, approved_mr_sha: null },
      { approved: true, approved_mr_sha: null, approval_category: null },
    ]) {
      const s = await setup(okRecord, 'sysadmin');
      try {
        const r = await s.post(bash('kargo promote --freight v1.0', repoFeat));
        assert.ok(!denied(r), `expected allow for ${JSON.stringify(okRecord)}: ${reason(r)}`);
      } finally { s.close(); }
    }
  });

  it('Given git_merge command with matching SHA, When approval_category is operational or general, Then PreToolUse denies; git_merge or omitted allows', async () => {
    for (const badCat of ['operational', 'general']) {
      const s = await setup({ approved: true, approved_mr_sha: featSha, approval_category: badCat }, 'developer');
      try {
        const r = await s.post(bash('git merge feat/x', repoFeat));
        assert.ok(denied(r), `git_merge must deny approval_category=${badCat}`);
        assert.match(reason(r), /Merge REFUSED:/);
        assert.match(reason(r), /category/i);
      } finally { s.close(); }
    }

    for (const okRecord of [
      { approved: true, approved_mr_sha: featSha, approval_category: 'git_merge' },
      { approved: true, approved_mr_sha: featSha },
      { approved: true, approved_mr_sha: featSha, approval_category: null },
    ]) {
      const s = await setup(okRecord, 'developer');
      try {
        const r = await s.post(bash('git merge feat/x', repoFeat));
        assert.ok(!denied(r), `expected allow for ${JSON.stringify(okRecord)}: ${reason(r)}`);
      } finally { s.close(); }
    }
  });

  it('Given git_merge refusals over PreToolUse for null approved_mr_sha, empty CWD HEAD, and mismatched SHA, Then diagnostics are distinct', async () => {
    const emptyDir = fs.mkdtempSync(path.join(os.tmpdir(), 'cg-nogit-'));
    try {
      const sNull = await setup({ approved: true, approved_mr_sha: null }, 'developer');
      let rNull;
      try { rNull = await sNull.post(bash('git merge feat/x', repoFeat)); } finally { sNull.close(); }

      const sLocal = await setup({ approved: true, approved_mr_sha: featSha }, 'developer');
      let rEmptyLocal; let rMismatch;
      try {
        rEmptyLocal = await sLocal.post(bash('gh pr merge 1', emptyDir));
      } finally { sLocal.close(); }

      const sMismatch = await setup({ approved: true, approved_mr_sha: 'deadbeef' }, 'developer');
      try {
        rMismatch = await sMismatch.post(bash('gh pr merge 1', repoFeat));
      } finally { sMismatch.close(); }

      for (const r of [rNull, rEmptyLocal, rMismatch]) {
        assert.ok(denied(r));
        assert.match(reason(r), /Merge REFUSED:/);
        assert.ok(reason(r).toLowerCase().includes('differs'));
        assert.ok(reason(r).includes('Hint:'));
      }

      const norm = (s) => s
        .split('Hint:')[0]
        .replaceAll(featSha, '<SHA>')
        .replaceAll('deadbeef', '<SHA>')
        .replace(/\((?:null|undefined|<SHA>|)\)/g, '(<VAL>)')
        .trim();

      assert.notEqual(norm(reason(rNull)), norm(reason(rEmptyLocal)));
      assert.notEqual(norm(reason(rNull)), norm(reason(rMismatch)));
      assert.notEqual(norm(reason(rEmptyLocal)), norm(reason(rMismatch)));
    } finally {
      fs.rmSync(emptyDir, { recursive: true, force: true });
    }
  });
});
