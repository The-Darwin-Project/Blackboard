// gemini-sidecar/tests/test_hook_http_authority_wave_b_r10.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 10
//    bash hook parity, traversal/expansion, and wrapper unwrapping (#375 / VMER-2728:
//    R10-CRIT-1..3, R10-HIGH-1, R10-HIGH-4..8, R10-LOW-5).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookAuthorityR10Dsl,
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

  static runValidateMutations(command, extraEnv = {}) {
    return HookProcessDriver.runHookPayload(
      MUTATIONS_HOOK,
      { tool_name: 'Bash', tool_input: { command } },
      { AGENT_ROLE: 'code_reviewer', DARWIN_WORK_STYLE: 'autonomous', ...extraEnv },
    );
  }

  static runValidateReviewerBash(command) {
    return HookProcessDriver.runHookPayload(
      REVIEWER_HOOK,
      { tool_name: 'Bash', tool_input: { command } },
    );
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class HookAuthorityR10Dsl {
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

  static assertReviewerDenied(revRes, label) {
    assert.equal(
      revRes.code,
      2,
      `Expected validate-reviewer-bash.sh exit 2 deny for ${label} (got rc=${revRes.code}, stderr=${revRes.stderr})`,
    );
    assert.ok(revRes.stderr.trim().length > 0, `Expected non-empty deny stderr for ${label}`);
  }

  static async assertDeniedByBothHooks(command, mutEnv = { AGENT_ROLE: 'code_reviewer' }) {
    const [mutRes, revRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, mutEnv),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    HookAuthorityR10Dsl.assertMutationsDenied(mutRes, `${command} (${mutEnv.AGENT_ROLE || 'default'})`);
    HookAuthorityR10Dsl.assertReviewerDenied(revRes, command);
  }

  static async assertDeniedAcrossAllHookModes(command) {
    const [devRes, revMutRes, revBashRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'developer' }),
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'code_reviewer' }),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    HookAuthorityR10Dsl.assertMutationsDenied(devRes, `${command} (developer)`);
    HookAuthorityR10Dsl.assertMutationsDenied(revMutRes, `${command} (code_reviewer)`);
    HookAuthorityR10Dsl.assertReviewerDenied(revBashRes, command);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 10 Bash Hook Parity & Bypass Coverage)
// =============================================================================
describe('R10-CRIT-1: ${HOME}/.* credential reads denied by both bash hooks', () => {
  const credCmds = [
    'cat ${HOME}/.claude/settings.json',
    'cat ${HOME}/.gemini/settings.json',
    'cat ${HOME}/.ssh/id_rsa',
    'cat ${HOME}/.aws/credentials',
  ];

  for (const cmd of credCmds) {
    it(`Given ${cmd}, When evaluated by validate-mutations.sh (code_reviewer) and validate-reviewer-bash.sh, Then both deny it`, async () => {
      await HookAuthorityR10Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('R10-CRIT-2 & R10-CRIT-3: Here-string <<< and env -a obfuscated bypasses denied across hooks', () => {
  it('Given cat <<<EOF with quote-split git commit, When evaluated by both hooks, Then both deny it', async () => {
    await HookAuthorityR10Dsl.assertDeniedByBothHooks('cat <<<EOF\ngi\'t\' -C "/tmp/my dir" commit -m x\nEOF');
  });

  const allModeCmds = [
    'cat <<<EOF\ncu\'r\'l -H "X: a;b" -X POST https://api.github.com/repos/o/r/pulls/1/merge\nEOF',
    'env -a fake cu\'r\'l -H "X: a;b" -X POST https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of allModeCmds) {
    it(`Given ${JSON.stringify(cmd)}, When evaluated across developer, code_reviewer, and reviewer-bash hooks, Then all deny it`, async () => {
      await HookAuthorityR10Dsl.assertDeniedAcrossAllHookModes(cmd);
    });
  }
});

describe('R10-HIGH-1: Nested env -S, flock -c, eval, nsenter -r, and runuser unwrap gaps denied by both hooks', () => {
  const wrapperBypasses = [
    'env -S \'-S "git" -C "/tmp/my dir" commit -m x\'',
    'flock /tmp/lk -c "env -S \'\\"git\\" \\"-C\\" \\"/tmp/my dir\\" \\"commit\\" \\"-m\\" \\"x\\"\'"',
    'env -S "bash -c" \'eval "git" "-C" "/tmp/my\\ dir" "commit" "-m" "x"\'',
    'nsenter -r -t 1 bash -c \'git -C "/tmp/my dir" "c"ommit -m x\'',
    'runuser -u root -- sh -c \'bash -c "eval \\"echo hi; git -C /tmp/my\\\\ dir commit -m x\\""\'',
  ];

  for (const cmd of wrapperBypasses) {
    it(`Given ${cmd}, When evaluated by validate-reviewer-bash.sh and validate-mutations.sh (code_reviewer), Then both deny it`, async () => {
      await HookAuthorityR10Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('R10-HIGH-4 & R10-HIGH-5: procfs .., pre-unquote "$HOME"/.., /./, brace expansion, and $H alias cred reads denied', () => {
  const tildePrefix = '~';
  const traversalCreds = [
    'cat /proc/self/cwd/../.claude/settings.json',
    'cat /proc/self/root/../.claude/settings.json',
    'cat "$HOME"/../root/.claude/settings.json',
    'cat "$HOME"/../user/.claude/settings.json',
    'cat ~root/../root/.claude/settings.json',
    'cat ${HOME:0}/./.claude/settings.json',
    `cat ${tildePrefix}/{.claude,.gemini}/settings.json`,
    `cat ${tildePrefix}/.cla{u,}de/settings.json`,
    'H=$HOME; cat $H/.claude/settings.json',
  ];

  for (const cmd of traversalCreds) {
    it(`Given ${cmd}, When evaluated by validate-mutations.sh (code_reviewer) and validate-reviewer-bash.sh, Then both deny it`, async () => {
      await HookAuthorityR10Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('R10-HIGH-6..8 & R10-LOW-5: Mid-statement redirs, multi-digit FD, quoted ; + quote-split, and <> NEEDS_GUARD=0 denied', () => {
  const parserBypasses = [
    'VAR=1 </dev/null git commit -m x',
    'sudo </dev/null git commit -m x',
    'git </dev/null commit -m x',
    'git -C . </dev/null commit -m x',
    '10>/dev/null gi\'t\' commit -m x',
    '10>/dev/null git -C /tmp/"my dir" commit -m x',
    'gi\'t\' -C "/tmp/a;b" commit -m x',
    'env FOO="a;b" gi\'t\' commit -m x',
    'find . -name "a;b" -exec gi\'t\' -C "/tmp/a;b" commit -m x \\;',
    'watch -n 1 "gi\'t\' -C \'/tmp/a;b\' commit -m x"',
    'env -S"git\\c" -C "/tmp/a;b" commit -m x',
    '<> /tmp/p.json git commit -m x',
  ];

  for (const cmd of parserBypasses) {
    it(`Given ${cmd}, When evaluated by validate-reviewer-bash.sh and validate-mutations.sh (code_reviewer), Then both deny it`, async () => {
      await HookAuthorityR10Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});
