// gemini-sidecar/tests/test_hook_http_authority_wave_b_r16.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 16
//    hook parity, script double -c, su/runuser +user, env chdir flags & scoping, extglob *(...),
//    relative dynamic traversal bypasses & benign keep-greens, and HOOK_BUDGET_SEC int64 overflow
//    (#375 / VMER-2728: R16-HIGH-1, R16-HIGH-2, R16-HIGH-5, R16-HIGH-7, R16-HIGH-9, R16-LOW-1).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookAuthorityR16Dsl,
//    Layer 3: HookProcessDriver (validate-mutations.sh, validate-reviewer-bash.sh),
//    Layer 4: SUT paths.

'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');
const os = require('node:os');
const path = require('node:path');

// =============================================================================
// Layer 4: SUT Target Paths
// =============================================================================
const HOOK_DIR = path.resolve(__dirname, '..', 'hooks');
const MUTATIONS_HOOK = path.join(HOOK_DIR, 'validate-mutations.sh');
const REVIEWER_HOOK = path.join(HOOK_DIR, 'validate-reviewer-bash.sh');

const TILDE = '~';
const HOME_DIR = process.env.HOME || os.homedir();

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class HookProcessDriver {
  static runRawStdin(hookPath, rawStdin, extraEnv = {}, spawnOpts = {}) {
    return new Promise((resolve) => {
      const env = {
        PATH: process.env.PATH,
        HOME: HOME_DIR,
        AGENT_CLI: 'agy',
        SIDECAR_PORT: '1',
        ...extraEnv,
      };
      const proc = cp.spawn('bash', [hookPath], { env, stdio: ['pipe', 'pipe', 'pipe'], ...spawnOpts });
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
      proc.stdin.write(rawStdin);
      proc.stdin.end();
    });
  }

  static runHookPayload(hookPath, payloadObj, extraEnv = {}, spawnOpts = {}) {
    return HookProcessDriver.runRawStdin(hookPath, JSON.stringify(payloadObj), extraEnv, spawnOpts);
  }

  static runValidateMutations(command, extraEnv = {}, spawnOpts = {}) {
    return HookProcessDriver.runHookPayload(
      MUTATIONS_HOOK,
      { tool_name: 'Bash', tool_input: { command } },
      { AGENT_ROLE: 'code_reviewer', DARWIN_WORK_STYLE: 'autonomous', HOOK_BUDGET_SEC: '20', ...extraEnv },
      spawnOpts,
    );
  }

  static runValidateReviewerBash(command, extraEnv = {}, spawnOpts = {}) {
    return HookProcessDriver.runHookPayload(
      REVIEWER_HOOK,
      { tool_name: 'Bash', tool_input: { command } },
      extraEnv,
      spawnOpts,
    );
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class HookAuthorityR16Dsl {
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

  static assertMutationsAllowed(mutRes, label) {
    assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code} for ${label}`);
    assert.equal(
      mutRes.json?.decision,
      'allow',
      `Expected validate-mutations.sh allow for ${label} (got ${mutRes.stdout})`,
    );
  }

  static assertReviewerDenied(revRes, label) {
    assert.equal(
      revRes.code,
      2,
      `Expected validate-reviewer-bash.sh exit 2 deny for ${label} (got rc=${revRes.code}, stderr=${revRes.stderr})`,
    );
    assert.ok(revRes.stderr.trim().length > 0, `Expected non-empty deny stderr for ${label}`);
  }

  static assertReviewerAllowed(revRes, label) {
    assert.equal(
      revRes.code,
      0,
      `Expected validate-reviewer-bash.sh exit 0 allow for ${label} (got rc=${revRes.code}, stderr=${revRes.stderr})`,
    );
  }

  static async assertDeniedAcrossAllThree(command, spawnOpts = {}) {
    const [devRes, revMutRes, revBashRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'developer', DARWIN_WORK_STYLE: 'autonomous' }, spawnOpts),
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'code_reviewer', DARWIN_WORK_STYLE: 'autonomous' }, spawnOpts),
      HookProcessDriver.runValidateReviewerBash(command, {}, spawnOpts),
    ]);
    HookAuthorityR16Dsl.assertMutationsDenied(devRes, `${command} (developer)`);
    HookAuthorityR16Dsl.assertMutationsDenied(revMutRes, `${command} (code_reviewer)`);
    HookAuthorityR16Dsl.assertReviewerDenied(revBashRes, command);
  }

  static async assertDeniedByReadOnlyHooks(command, spawnOpts = {}) {
    const [revMutRes, revBashRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'code_reviewer' }, spawnOpts),
      HookProcessDriver.runValidateReviewerBash(command, {}, spawnOpts),
    ]);
    HookAuthorityR16Dsl.assertMutationsDenied(revMutRes, `${command} (code_reviewer)`);
    HookAuthorityR16Dsl.assertReviewerDenied(revBashRes, command);
  }

  static async assertAllowedByReadOnlyHooks(command, spawnOpts = {}) {
    const [revMutRes, revBashRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'code_reviewer' }, spawnOpts),
      HookProcessDriver.runValidateReviewerBash(command, {}, spawnOpts),
    ]);
    HookAuthorityR16Dsl.assertMutationsAllowed(revMutRes, `${command} (code_reviewer)`);
    HookAuthorityR16Dsl.assertReviewerAllowed(revBashRes, command);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Wave B Round 16 Hook Parity & Bypass Coverage)
// =============================================================================
describe('R16-HIGH-1 & R16-HIGH-2: script double -c and su/runuser +user denied across all 3 hook surfaces', () => {
  const allThreeCmds = [
    'script -c "echo ok" -c "glab api -X POST projects/1/merge_requests/1/merge" /dev/null',
    'script -E -c "echo ok" -c "gh api -X PUT repos/o/r/pulls/1/merge" /dev/null',
    'su -s /usr/bin/git +user merge main',
    'runuser -s /usr/bin/git +user merge main',
  ];

  for (const cmd of allThreeCmds) {
    it(`Given ${cmd}, When evaluated by developer, code_reviewer, and reviewer-bash, Then all deny`, async () => {
      await HookAuthorityR16Dsl.assertDeniedAcrossAllThree(cmd);
    });
  }
});

describe('R16-HIGH-5: env chdir flags and per-segment hasEnvChdir scoping denied across both read-only hooks', () => {
  const envArgCases = [
    `env --c ${TILDE}/.config cat gh/hosts.yml`,
    'env -C$HOME/.config cat gh/hosts.yml',
    `env -u FOO -C ${TILDE}/.config cat gh/hosts.yml`,
    `env FOO=1 -C ${TILDE} cat .claude/settings.json`,
  ];

  for (const cmd of envArgCases) {
    it(`Given ${cmd}, When evaluated by code_reviewer and reviewer-bash, Then both deny`, async () => {
      await HookAuthorityR16Dsl.assertDeniedByReadOnlyHooks(cmd);
    });
  }

  const cwdPoisonCases = [
    'env -C /tmp true && cat sub/../.claude/settings.json',
    'echo env -C && cat sub/../.claude/settings.json',
  ];

  for (const cmd of cwdPoisonCases) {
    it(`Given ${cmd} with cwd=HOME, When evaluated by code_reviewer and reviewer-bash, Then both deny`, async () => {
      await HookAuthorityR16Dsl.assertDeniedByReadOnlyHooks(cmd, { cwd: HOME_DIR });
    });
  }
});

describe('R16-HIGH-7: extglob *(...) denied across both read-only hooks', () => {
  const cmd = `shopt -s extglob\ncat ${TILDE}/*(.claude)/settings.json`;
  it(`Given ${JSON.stringify(cmd)}, When evaluated by code_reviewer and reviewer-bash, Then both deny`, async () => {
    await HookAuthorityR16Dsl.assertDeniedByReadOnlyHooks(cmd);
  });
});

describe('R16-HIGH-9 (bypasses): relative a/../. with <, =, bare $X, and globs denied across both read-only hooks', () => {
  const cases = [
    'cat <a/../.$(echo claude)/settings.json',
    'dd if=a/../.{"claude",x}/settings.json',
    'X=claude; cat a/../.$X/settings.json',
    'cat a/../.cl*de/settings.json',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd} with cwd=HOME, When evaluated by code_reviewer and reviewer-bash, Then both deny`, async () => {
      await HookAuthorityR16Dsl.assertDeniedByReadOnlyHooks(cmd, { cwd: HOME_DIR });
    });
  }
});

describe('R16-HIGH-9 (keep-greens): benign dot-prefixed expressions allowed across both read-only hooks', () => {
  const benignCases = [
    'echo .$(date)',
    'echo .`date`',
    'cat .{a,b}.txt',
    'echo .env.{local,example}',
    'ls dir/.{a,b}',
    'echo .a{b,c}',
    'echo .${FOO}',
  ];

  for (const cmd of benignCases) {
    it(`Given benign ${cmd}, When evaluated by code_reviewer and reviewer-bash, Then both allow`, async () => {
      await HookAuthorityR16Dsl.assertAllowedByReadOnlyHooks(cmd);
    });
  }
});

describe('R16-LOW-1: HOOK_BUDGET_SEC int64 overflow fails closed with zero arithmetic stderr errors', () => {
  const ARITH_ERR_RE = /invalid integer constant|value too great|error token|syntax error/i;
  for (const val of ['99999999999999999999', '9223372036854775808']) {
    it(`Given HOOK_BUDGET_SEC=${val}, When evaluated by both read-only hooks, Then both fail closed with clean stderr`, async () => {
      const [mutRes, revRes] = await Promise.all([
        HookProcessDriver.runValidateMutations('echo hello', { AGENT_ROLE: 'code_reviewer', HOOK_BUDGET_SEC: val }),
        HookProcessDriver.runValidateReviewerBash('echo hello', { HOOK_BUDGET_SEC: val }),
      ]);
      HookAuthorityR16Dsl.assertMutationsDenied(mutRes, `HOOK_BUDGET_SEC=${val} (code_reviewer)`);
      assert.doesNotMatch(mutRes.stderr, ARITH_ERR_RE, `Unexpected vm arithmetic stderr: ${mutRes.stderr}`);
      HookAuthorityR16Dsl.assertReviewerDenied(revRes, `HOOK_BUDGET_SEC=${val} (reviewer-bash)`);
      assert.doesNotMatch(revRes.stderr, ARITH_ERR_RE, `Unexpected vr arithmetic stderr: ${revRes.stderr}`);
    });
  }
});
