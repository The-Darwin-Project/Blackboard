// gemini-sidecar/tests/test_hook_http_authority_wave_b_r9.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 9
//    bash hook integration, traversal/expansion, and O(N^2) latency (#375 / VMER-2728:
//    R9-CRIT-1..3, R9-HIGH-2..7, R9-MED-1).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookAuthorityR9Dsl,
//    Layer 3: HookProcessDriver (spawning validate-mutations.sh & validate-reviewer-bash.sh), Layer 4: SUT paths.

'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');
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
      const start = Date.now();
      const proc = cp.spawn('bash', [hookPath], { env, stdio: ['pipe', 'pipe', 'pipe'] });
      let stdout = '';
      let stderr = '';
      proc.stdout.on('data', (d) => { stdout += d.toString('utf8'); });
      proc.stderr.on('data', (d) => { stderr += d.toString('utf8'); });
      proc.on('close', (code) => {
        let json = null;
        try { json = JSON.parse(stdout.trim()); } catch (_) { /* non-JSON hook output */ }
        resolve({ code, stdout, stderr, json, elapsed: Date.now() - start });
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
      { AGENT_ROLE: 'code_reviewer', DARWIN_WORK_STYLE: 'autonomous', ...extraEnv },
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
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class HookAuthorityR9Dsl {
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

  static assertReviewerDeniedResult(revRes, label) {
    assert.equal(
      revRes.code,
      2,
      `Expected validate-reviewer-bash.sh exit 2 deny for ${label} (got rc=${revRes.code}, stderr=${revRes.stderr})`,
    );
    assert.ok(revRes.stderr.trim().length > 0, `Expected non-empty deny stderr for ${label}`);
  }

  static async assertValidateMutationsPayloadDenied(payloadObj, extraEnv, label) {
    const mutRes = await HookProcessDriver.runValidateMutationsPayload(payloadObj, extraEnv);
    HookAuthorityR9Dsl.assertMutationsDenied(mutRes, label);
  }

  static async assertDeniedByBothHooks(command, mutEnv = { AGENT_ROLE: 'code_reviewer' }) {
    const [mutRes, revRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, mutEnv),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    HookAuthorityR9Dsl.assertMutationsDenied(mutRes, `${command} (${mutEnv.AGENT_ROLE || 'default'})`);
    HookAuthorityR9Dsl.assertReviewerDeniedResult(revRes, command);
  }

  static async assertDeniedAcrossAllHookModes(command) {
    const [devRes, revMutRes, revBashRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'developer' }),
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'code_reviewer' }),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    HookAuthorityR9Dsl.assertMutationsDenied(devRes, `${command} (developer)`);
    HookAuthorityR9Dsl.assertMutationsDenied(revMutRes, `${command} (code_reviewer)`);
    HookAuthorityR9Dsl.assertReviewerDeniedResult(revBashRes, command);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 9 Bash Hook Integration & Parity)
// =============================================================================
describe('R9-CRIT-1..3: POSIX <>, GNU env -S \\_ / \\c, and post-command flags denied across all hook modes', () => {
  const critHookCases = [
    '<> /tmp/p.json git merge main',
    '<> /tmp/p.json curl -X POST https://api.github.com/repos/o/r/pulls/1/merge',
    'env -S "git\\_merge\\_main"',
    'env -S "git\\c" merge main',
    'env -S "curl" -d x https://api.github.com/repos/o/r/pulls/1/merge',
    'watch -x env -S "curl" -d x https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of critHookCases) {
    it(`Given ${cmd}, When evaluated by validate-mutations.sh (developer & code_reviewer) and validate-reviewer-bash.sh, Then all deny it`, async () => {
      await HookAuthorityR9Dsl.assertDeniedAcrossAllHookModes(cmd);
    });
  }
});

describe('R9-HIGH-2 & R9-MED-1: /proc/.../cwd traversal and ${HOME:0} / ${HOME:-} parameter expansion denied', () => {
  const bashCredCases = [
    'cat /proc/self/cwd/.claude/settings.json',
    'cat /proc/1/cwd/.claude/settings.json',
    'cat ${HOME:0}/.claude/settings.json',
    'cat ${HOME:-}/.gemini/settings.json',
  ];

  for (const cmd of bashCredCases) {
    it(`Given ${cmd}, When evaluated by validate-mutations.sh (code_reviewer) and validate-reviewer-bash.sh, Then both deny it`, async () => {
      await HookAuthorityR9Dsl.assertDeniedByBothHooks(cmd);
    });
  }

  it('Given Write to /proc/self/cwd/.claude/settings.json under code_reviewer, When evaluated by validate-mutations.sh, Then denies', async () => {
    await HookAuthorityR9Dsl.assertValidateMutationsPayloadDenied(
      { tool_name: 'Write', tool_input: { file_path: '/proc/self/cwd/.claude/settings.json', content: '{}' } },
      { AGENT_ROLE: 'code_reviewer', DARWIN_WORK_STYLE: 'autonomous' },
      'Write /proc/self/cwd/.claude/settings.json',
    );
  });
});

describe('R9-HIGH-3..6: Leading redirects, quoted ;, watch -n 1 / multi-;, and scanMask / _V / eval / env -S bypasses denied', () => {
  const reviewerGitCommitBypasses = [
    '</dev/null git commit -m x',
    '>/tmp/out git commit -m x',
    '0</dev/null git commit -m x',
    'find . -name "a;b" -exec git commit -m x \\;',
    'env VAR="a;b" -S "git -C \\"/tmp/my dir\\" commit -m x"',
    'flock "/tmp/a;b" -c "git -C \\"/tmp/my dir\\" commit -m x"',
    'watch -n 1 "git -C \'/tmp/my dir\' commit -m x"',
    'watch echo "a;b;" "git -C \'/tmp/my dir\' commit -m x"',
    'watch \'echo hi; true &&\' \'git -C "/tmp/my dir" commit -m x\'',
    'bash -c \'git -C /tmp/my\\ dir commit -m x\'',
    "bash -c 'git -C '\\''/tmp/my dir'\\'' commit -m x'",
    'eval \'echo ok\' \'git -C "/tmp/my dir" commit -m x\'',
    'eval "git" "-C" "/tmp/my\\ dir" "commit" "-m" "x"',
    'env -S \'"git" "-C" "/tmp/my dir" "commit" "-m" "x"\'',
  ];

  for (const cmd of reviewerGitCommitBypasses) {
    it(`Given reviewer bypass ${cmd}, When evaluated by validate-reviewer-bash.sh and validate-mutations.sh (code_reviewer), Then both deny it`, async () => {
      await HookAuthorityR9Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('R9-HIGH-7: 50k backslashes avoid O(N^2) bash replacement stall in both bash hooks', () => {
  const heavyBackslashCmd = `echo ${'\\'.repeat(50000)}`;

  it('Given 50k backslashes in validate-mutations.sh (code_reviewer), When evaluated, Then completes in < 4000ms', async () => {
    const res = await HookProcessDriver.runValidateMutations(heavyBackslashCmd, {
      AGENT_ROLE: 'code_reviewer',
      LANG: 'C.UTF-8',
    });
    assert.equal(res.code, 0, `validate-mutations.sh exited ${res.code} (stdout=${res.stdout})`);
    assert.equal(res.json?.decision, 'allow', `Expected allow for safe echo, got ${res.stdout}`);
    assert.ok(res.elapsed < 4000, `Expected validate-mutations.sh < 4000ms, took ${res.elapsed}ms`);
  });

  it('Given 50k backslashes in validate-reviewer-bash.sh, When evaluated, Then completes in < 4000ms', async () => {
    const res = await HookProcessDriver.runValidateReviewerBash(heavyBackslashCmd, { LANG: 'C.UTF-8' });
    assert.equal(res.code, 0, `validate-reviewer-bash.sh exited ${res.code} (stderr=${res.stderr})`);
    assert.ok(res.elapsed < 4000, `Expected validate-reviewer-bash.sh < 4000ms, took ${res.elapsed}ms`);
  });
});
