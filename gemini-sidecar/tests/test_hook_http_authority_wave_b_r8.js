// gemini-sidecar/tests/test_hook_http_authority_wave_b_r8.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 8
//    bash hook integration and parity (#375 / VMER-2728: R8-CRIT-1..2,4..6, R8-HIGH-2,4,6, R8-MED-1,7).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookAuthorityR8Dsl,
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
const HOOK_DIR = path.resolve(__dirname, '..', 'hooks');
const MUTATIONS_HOOK = path.join(HOOK_DIR, 'validate-mutations.sh');
const REVIEWER_HOOK = path.join(HOOK_DIR, 'validate-reviewer-bash.sh');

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
      const proc = cp.spawn('bash', [hookPath], { env, stdio: ['pipe', 'pipe', 'pipe'] });
      let stdout = '';
      let stderr = '';
      proc.stdout.on('data', (d) => { stdout += d.toString('utf8'); });
      proc.stderr.on('data', (d) => { stderr += d.toString('utf8'); });
      proc.on('close', (code) => {
        let json = null;
        try { json = JSON.parse(stdout.trim()); } catch (_) { /* non-JSON hook output */ }
        resolve({ code, stdout, stderr, json });
      });
      proc.stdin.on('error', (err) => { if (err && err.code !== 'EPIPE' && err.code !== 'ERR_STREAM_DESTROYED') throw err; });
      proc.stdin.write(JSON.stringify(payloadObj));
      proc.stdin.end();
    });
  }

  static runValidateMutationsPayload(payloadObj, extraEnv = {}) {
    return HookProcessDriver.runHookPayload(
      MUTATIONS_HOOK,
      payloadObj,
      { AGENT_ROLE: 'explorer', DARWIN_WORK_STYLE: 'autonomous', ...extraEnv },
    );
  }

  static runValidateMutations(command, extraEnv = {}) {
    return HookProcessDriver.runValidateMutationsPayload(
      { tool_name: 'Bash', tool_input: { command } },
      extraEnv,
    );
  }

  static runValidateReviewerBash(command, extraEnv = {}) {
    return HookProcessDriver.runHookPayload(
      REVIEWER_HOOK,
      { tool_name: 'Bash', tool_input: { command } },
      extraEnv,
    );
  }

  static async withApprovalServer(fn) {
    const localSha = cp.execFileSync('git', ['rev-parse', 'HEAD'], {
      cwd: HOOK_DIR,
      encoding: 'utf8',
    }).trim();
    const server = http.createServer((req, res) => {
      if (req.url === '/proxy/approval') {
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ approved: true, approved_mr_sha: localSha }));
        return;
      }
      res.writeHead(404);
      res.end();
    });
    await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
    const { port } = server.address();
    try {
      return await fn(port);
    } finally {
      await new Promise((resolve) => server.close(resolve));
    }
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class HookAuthorityR8Dsl {
  static assertMutationsDenied(mutRes, label) {
    assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code} for ${label}`);
    assert.equal(
      mutRes.json?.decision,
      'deny',
      `Expected validate-mutations.sh deny for ${label} (got ${mutRes.stdout})`,
    );
    assert.ok(
      typeof mutRes.json?.reason === 'string' && mutRes.json.reason.trim().length > 0,
      `Expected non-empty deny reason from validate-mutations.sh for ${label}`,
    );
  }

  static async assertValidateMutationsPayloadDenied(payloadObj, extraEnv, label) {
    const mutRes = await HookProcessDriver.runValidateMutationsPayload(payloadObj, extraEnv);
    HookAuthorityR8Dsl.assertMutationsDenied(mutRes, label);
  }

  static async assertValidateMutationsDeniedWithApproval(command, role) {
    await HookProcessDriver.withApprovalServer(async (port) => {
      const mutRes = await HookProcessDriver.runValidateMutations(command, {
        AGENT_ROLE: role,
        SIDECAR_PORT: String(port),
      });
      HookAuthorityR8Dsl.assertMutationsDenied(mutRes, `${command} (${role} + approved)`);
    });
  }

  static async assertReviewerDenied(command) {
    const revRes = await HookProcessDriver.runValidateReviewerBash(command);
    assert.equal(
      revRes.code,
      2,
      `Expected validate-reviewer-bash.sh exit 2 deny for: ${command} (got rc=${revRes.code}, stderr=${revRes.stderr})`,
    );
    assert.ok(revRes.stderr.trim().length > 0, `Expected non-empty deny stderr for: ${command}`);
  }

  static async assertDeniedByBothHooks(command, mutEnv = {}) {
    const [mutRes, revRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, mutEnv),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    HookAuthorityR8Dsl.assertMutationsDenied(mutRes, command);
    assert.equal(
      revRes.code,
      2,
      `Expected validate-reviewer-bash.sh exit 2 deny for: ${command} (got rc=${revRes.code}, stderr=${revRes.stderr})`,
    );
    assert.ok(revRes.stderr.trim().length > 0, `Expected non-empty deny stderr for: ${command}`);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 8 Bash Hook Integration & Parity)
// =============================================================================
describe('R8-CRIT-1, R8-CRIT-4, R8-CRIT-5, R8-HIGH-2, R8-MED-1: env -S, case-paren, 00<, curl --expand-*, and GIT_EXTERNAL_DIFF denied by both hooks', () => {
  const bothDenied = [
    'env -S "curl ; echo" -X POST https://api.github.com/repos/o/r/pulls/1/merge',
    '(case a in x) http https://api.github.com/repos/o/r/pulls/1/merge;; esac) < /tmp/p.json',
    '00< /tmp/p.json http https://api.github.com/repos/o/r/pulls/1/merge',
    'curl --expand-data x https://api.github.com/repos/o/r/pulls/1/merge',
    'curl --expand-json @/tmp/b.json https://api.github.com/repos/o/r/pulls/1/merge',
    'GIT_EXTERNAL_DIFF=/tmp/evil.sh git diff',
  ];

  for (const cmd of bothDenied) {
    it(`Given ${cmd}, When evaluated by both bash hooks, Then both deny it`, async () => {
      await HookAuthorityR8Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('R8-CRIT-6: nsenter -S 0 and nsenter -r / denied under developer merge-guard and reviewer hook', () => {
  it('Given nsenter -S 0 git merge main, When evaluated by validate-mutations.sh (developer) and validate-reviewer-bash.sh, Then both deny it', async () => {
    await HookAuthorityR8Dsl.assertDeniedByBothHooks('nsenter -S 0 git merge main', { AGENT_ROLE: 'developer' });
  });

  it('Given nsenter -r / curl -X POST https://api.github.com/repos/o/r/pulls/1/merge, When evaluated by validate-mutations.sh (developer) and validate-reviewer-bash.sh, Then both deny it', async () => {
    await HookAuthorityR8Dsl.assertDeniedByBothHooks(
      'nsenter -r / curl -X POST https://api.github.com/repos/o/r/pulls/1/merge',
      { AGENT_ROLE: 'developer' },
    );
  });
});

describe('R8-CRIT-2: JSON \\u0000 in Write (developer atdd_green) and write_to_file (code_reviewer) denied by validate-mutations.sh', () => {
  it('Given Write with file_path "src/a.py\\u0000tests/test_x.py" under developer atdd_green, When evaluated by validate-mutations.sh, Then denies', async () => {
    await HookAuthorityR8Dsl.assertValidateMutationsPayloadDenied(
      { tool_name: 'Write', tool_input: { file_path: 'src/a.py\u0000tests/test_x.py', content: 'x' } },
      { AGENT_ROLE: 'developer', DARWIN_WORK_STYLE: 'atdd_green' },
      'Write NUL file_path under atdd_green',
    );
  });

  it('Given write_to_file with TargetFile ".git/config\\u0000.txt" under code_reviewer, When evaluated by validate-mutations.sh, Then denies', async () => {
    await HookAuthorityR8Dsl.assertValidateMutationsPayloadDenied(
      { toolCall: { name: 'write_to_file', args: { TargetFile: '.git/config\u0000.txt', CodeContent: 'x' } } },
      { AGENT_ROLE: 'code_reviewer', DARWIN_WORK_STYLE: 'autonomous' },
      'write_to_file NUL TargetFile under code_reviewer',
    );
  });
});

describe('R8-HIGH-4 & R8-HIGH-6: validate-reviewer-bash.sh and validate-mutations.sh (code_reviewer) deny _INLINE_WRAP, WRAPPERS, _V escaped quotes, watch, and eval bypasses', () => {
  const reviewerDenied = [
    'bash -c - "git commit -m x"',
    'bash -c "  git -C \'/tmp/my dir\' commit -m x"',
    'FOO="a\\"b" git -C "/tmp/my dir" commit -m x',
    'watch echo "; " git -C \'"/tmp/my dir"\' commit -m x',
    'runuser - root -P git commit -m x',
    'su - root -- git commit -m x',
    'eval "FOO=\'a b\'" "git commit -m x"',
    'env -iS "git -C \\"/tmp/my dir\\" commit -m x"',
    'flock -uc /tmp/lk "git -C \\"/tmp/my dir\\" commit -m x"',
  ];

  for (const cmd of reviewerDenied) {
    it(`Given reviewer bypass ${cmd}, When evaluated by validate-reviewer-bash.sh & validate-mutations.sh (code_reviewer), Then both deny it`, async () => {
      await HookAuthorityR8Dsl.assertDeniedByBothHooks(cmd, { AGENT_ROLE: 'code_reviewer' });
    });
  }
});

describe('R8-MED-7: validate-mutations.sh mirrors _GIT_DYN_TAIL for code_reviewer', () => {
  it('Given dynamic git subcommand git $SUB main under code_reviewer even with active approval, When evaluated by validate-mutations.sh, Then denies', async () => {
    await HookAuthorityR8Dsl.assertValidateMutationsDeniedWithApproval('git $SUB main', 'code_reviewer');
  });
});
