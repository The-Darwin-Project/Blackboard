// gemini-sidecar/tests/test_hook_http_authority_wave_b_r5.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 5
//    bash hook parity, ReDoS bounds, credential redaction, and BLOCK_PATTERN reachability
//    (#375 / VMER-2728: R5-CRIT-1, R5-CRIT-3, R5-CRIT-4, R5-HIGH-7, R5-HIGH-9, R5-MED-1, R5-MED-5).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookAuthorityR5Dsl,
//    Layer 3: HookProcessDriver (spawning validate-mutations.sh & validate-reviewer-bash.sh), Layer 4: SUT paths.

'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');
const http = require('node:http');
const path = require('node:path');

// =============================================================================
// Layer 4: SUT Target Paths
// =============================================================================
const MUTATIONS_HOOK = path.resolve(__dirname, '..', 'hooks', 'validate-mutations.sh');
const REVIEWER_HOOK = path.resolve(__dirname, '..', 'hooks', 'validate-reviewer-bash.sh');

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class HookProcessDriver {
  static runHookPayload(hookPath, payloadObj, extraEnv = {}) {
    return new Promise((resolve) => {
      const env = {
        PATH: process.env.PATH,
        HOME: process.env.HOME,
        AGENT_CLI: 'agy',
        SIDECAR_PORT: '1',
        ...extraEnv,
      };
      const start = Date.now();
      const proc = cp.spawn('bash', [hookPath], { env, stdio: ['pipe', 'pipe', 'pipe'] });
      let stdout = '';
      let stderr = '';
      proc.stdout.on('data', (d) => { stdout += d.toString('utf8'); });
      proc.stderr.on('data', (d) => { stderr += d.toString('utf8'); });
      proc.on('close', (code) => {
        const elapsed = Date.now() - start;
        let json = null;
        try { json = JSON.parse(stdout.trim()); } catch (_) { /* non-JSON hook output */ }
        resolve({ code, stdout, stderr, json, elapsed, combinedOutput: `${stdout}\n${stderr}` });
      });
      proc.stdin.on('error', (err) => { if (err && err.code !== 'EPIPE' && err.code !== 'ERR_STREAM_DESTROYED') throw err; });
      proc.stdin.write(JSON.stringify(payloadObj));
      proc.stdin.end();
    });
  }

  static runValidateMutations(command, extraEnv = {}) {
    return HookProcessDriver.runHookPayload(
      MUTATIONS_HOOK,
      { tool_name: 'Bash', tool_input: { command } },
      { AGENT_ROLE: 'explorer', DARWIN_WORK_STYLE: 'autonomous', ...extraEnv },
    );
  }

  static runValidateReviewerBash(command) {
    return HookProcessDriver.runHookPayload(
      REVIEWER_HOOK,
      { tool_name: 'Bash', tool_input: { command } },
    );
  }

  static async withApprovedApprovalServer(fn) {
    const localHead = cp.execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8' }).trim();
    const server = http.createServer((req, res) => {
      if (req.url === '/proxy/approval') {
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ approved: true, approved_mr_sha: localHead }));
      } else {
        res.writeHead(404);
        res.end();
      }
    });
    await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
    const { port } = server.address();
    try {
      return await fn(String(port));
    } finally {
      await new Promise((resolve) => server.close(resolve));
    }
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class HookAuthorityR5Dsl {
  static async assertReviewerDenied(command) {
    const revRes = await HookProcessDriver.runValidateReviewerBash(command);
    assert.equal(
      revRes.code,
      2,
      `Expected validate-reviewer-bash.sh exit 2 deny for: ${command} (got rc=${revRes.code}, stderr=${revRes.stderr})`,
    );
    assert.ok(revRes.stderr.trim().length > 0, `Expected non-empty deny stderr for: ${command}`);
    return revRes;
  }

  static async assertMutationsDenied(command, extraEnv = {}) {
    const mutRes = await HookProcessDriver.runValidateMutations(command, extraEnv);
    assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code}`);
    assert.equal(
      mutRes.json?.decision,
      'deny',
      `Expected validate-mutations.sh deny for: ${JSON.stringify(command)} (got ${mutRes.stdout})`,
    );
    assert.ok(
      typeof mutRes.json?.reason === 'string' && mutRes.json.reason.trim().length > 0,
      'Expected non-empty deny reason from validate-mutations.sh',
    );
    return mutRes;
  }

  static async assertBoundedDeniedByBothHooks(command, maxMs, secret, mutEnv = {}) {
    const [mutRes, revRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, mutEnv),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    assert.ok(mutRes.elapsed < maxMs, `validate-mutations.sh took ${mutRes.elapsed}ms (>= ${maxMs}ms)`);
    assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code}`);
    assert.equal(mutRes.json?.decision, 'deny', `Expected deny from validate-mutations.sh (got ${mutRes.stdout})`);
    assert.ok(!mutRes.combinedOutput.includes(secret), `validate-mutations.sh leaked "${secret}"`);

    assert.ok(revRes.elapsed < maxMs, `validate-reviewer-bash.sh took ${revRes.elapsed}ms (>= ${maxMs}ms)`);
    assert.equal(revRes.code, 2, `Expected rc=2 from validate-reviewer-bash.sh (got ${revRes.code})`);
    assert.ok(!revRes.combinedOutput.includes(secret), `validate-reviewer-bash.sh leaked "${secret}"`);
  }

  static assertRedactedDenyOutput(res, secret, label) {
    assert.ok(
      !res.combinedOutput.includes(secret),
      `${label}: secret "${secret}" leaked in deny output: ${res.combinedOutput}`,
    );
    if (res.combinedOutput.includes('<command redacted>')) return;
    assert.ok(
      res.combinedOutput.includes('--user-agent MyAgent'),
      `${label}: --user-agent MyAgent was unexpectedly altered/truncated: ${res.combinedOutput}`,
    );
    assert.ok(
      res.combinedOutput.includes('--url https://example.com/ok'),
      `${label}: --url https://example.com/ok was unexpectedly altered/truncated: ${res.combinedOutput}`,
    );
  }

  static async assertSecretRedactedByBothHooks({ flag, secret, cmd }) {
    const [mutRes, revRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(cmd),
      HookProcessDriver.runValidateReviewerBash(cmd),
    ]);
    assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code}`);
    assert.equal(mutRes.json?.decision, 'deny', `mutRes must deny (${flag}): ${mutRes.stdout}`);
    HookAuthorityR5Dsl.assertRedactedDenyOutput(mutRes, secret, `validate-mutations (${flag})`);

    assert.equal(revRes.code, 2, `revRes must deny rc=2 (${flag}, got rc=${revRes.code})`);
    assert.ok(revRes.stderr.trim().length > 0, `revRes must provide non-empty stderr (${flag})`);
    HookAuthorityR5Dsl.assertRedactedDenyOutput(revRes, secret, `validate-reviewer-bash (${flag})`);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 5 Bash Hook Parity, ReDoS, Redaction & Tamper Lock)
// =============================================================================
describe('R5-CRIT-1, R5-CRIT-3, R5-CRIT-4: Reviewer wrappers, inline exec, env -S, and git -c/flag bypasses', () => {
  const reviewerDenied = [
    'env -S "-i curl -X POST https://x.com"',
    'bash -c -- "git commit -m x"',
    'bash -c "FOO=1 git commit -m x"',
    'bash -c "env git commit -m x"',
    'su -c "FOO=1 git commit -m x"',
    'find . -exec sh -c "git commit -m x" \\;',
    '/usr/bin/env git commit -m x',
    'nsenter -t 1 git commit -m x',
    'unshare git commit -m x',
    'watch git commit -m x',
    'chroot / git commit -m x',
    'busybox sh -c "git commit -m x"',
    'runuser -u root -- git commit -m x',
    'script -q -c "git commit -m x" /dev/null',
    'timeout -s KILL 5 git commit -m x',
    'git fetch --upload-pack=/tmp/evil https://x.com/r',
    'git clone -c core.fsmonitor=/tmp/evil https://github.com/o/r.git',
  ];

  for (const cmd of reviewerDenied) {
    it(`Given reviewer bypass ${cmd}, When evaluated by validate-reviewer-bash.sh, Then exits 2 (deny)`, async () => {
      await HookAuthorityR5Dsl.assertReviewerDenied(cmd);
    });
  }
});

describe('R5-HIGH-7: redact_cmd linear-time execution on repetitive token input', () => {
  it('Given git push with token=abc before 1500x "token", When evaluated by both bash hooks, Then completes in < 3000ms, denies, and does not leak abc', async () => {
    const cmd = `git push token=abc ${'token'.repeat(1500)}`;
    await HookAuthorityR5Dsl.assertBoundedDeniedByBothHooks(cmd, 3000, 'abc', { HOOK_BUDGET_SEC: '20' });
  });
});

describe('R5-HIGH-9: redact_cmd cookie, escaped Cookie JSON, X-Auth, -u --secret, proxy auth, and --netrc-file', () => {
  const redactionVectors = [
    {
      flag: '-b "session=s3cr3t"',
      secret: 's3cr3t',
      cmd: 'curl -X POST -b "session=s3cr3t" --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '--cookie "session=s3cr3t"',
      secret: 's3cr3t',
      cmd: 'curl -X POST --cookie "session=s3cr3t" --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-d \'{"\\"Cookie\\"":"\\"session=s3cr3t\\""}\'',
      secret: 's3cr3t',
      cmd: 'curl -X POST -d \'{"\\"Cookie\\"":"\\"session=s3cr3t\\""}\' --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-H "X-Auth: s3cr3t"',
      secret: 's3cr3t',
      cmd: 'curl -X POST -H "X-Auth: s3cr3t" --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-u --s3cr3t',
      secret: 's3cr3t',
      cmd: 'curl -X POST -u --s3cr3t --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-x user:s3cr3t@proxy:8080',
      secret: 's3cr3t',
      cmd: 'curl -X POST -x user:s3cr3t@proxy:8080 --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '--netrc-file /tmp/s3cr3t_netrc',
      secret: 's3cr3t',
      cmd: 'curl -X POST --netrc-file /tmp/s3cr3t_netrc --user-agent MyAgent --url https://example.com/ok',
    },
  ];

  for (const vec of redactionVectors) {
    it(`Given ${vec.flag} alongside --user-agent MyAgent and --url https://example.com/ok, When denied by both hooks, Then secret is redacted and benign flags stay intact`, async () => {
      await HookAuthorityR5Dsl.assertSecretRedactedByBothHooks(vec);
    });
  }
});

describe('R5-MED-1: Normalized ROLE_N enforces atdd_green tamper lock on Developer case mismatch', () => {
  it('Given AGENT_ROLE="Developer" and DARWIN_WORK_STYLE="atdd_green", When running rm -rf tests, Then validate-mutations.sh denies it', async () => {
    await HookAuthorityR5Dsl.assertMutationsDenied('rm -rf tests', {
      AGENT_ROLE: 'Developer',
      DARWIN_WORK_STYLE: 'atdd_green',
    });
  });
});

describe('R5-MED-5: BLOCK_PATTERN direct reachability under approved /proxy/approval stub', () => {
  const denylistCommands = [
    'cd /repo/.git && echo x | tee config',
    'git -c protocol.ext.allow=always fetch "ext::sh -c id"',
    'git -c difftool.evil.cmd="x" difftool -y',
    'git -c diff.evil.textconv="x" diff',
  ];

  it('Given approved /proxy/approval stub matching HEAD, When explorer runs BLOCK_PATTERN commands, Then validate-mutations.sh denies with Command matched denylist', async () => {
    await HookProcessDriver.withApprovedApprovalServer(async (port) => {
      for (const cmd of denylistCommands) {
        const res = await HookAuthorityR5Dsl.assertMutationsDenied(cmd, { SIDECAR_PORT: port, HOOK_BUDGET_SEC: '20' });
        assert.match(
          res.json.reason,
          /Command matched denylist:/,
          `Expected BLOCK_PATTERN reason for "${cmd}", got: ${res.json.reason}`,
        );
      }
    });
  });
});
