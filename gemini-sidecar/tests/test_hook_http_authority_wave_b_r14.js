// gemini-sidecar/tests/test_hook_http_authority_wave_b_r14.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 14
//    bash hook parity, su/runuser flag canonicalization, GNU getopt_long abbreviations,
//    CRED_READ_PATTERN bypass classes, canonicalizePaths guard ordering, and HOOK_BUDGET_SEC
//    validation (#375 / VMER-2728: R14-CRIT-1..2, R14-HIGH-2..3, R14-LOW-4).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookAuthorityR14Dsl,
//    Layer 3: HookProcessDriver (validate-mutations.sh, validate-reviewer-bash.sh),
//    Layer 4: SUT paths.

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

const TILDE = '~';
const HOME_DIR = process.env.HOME;

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class HookProcessDriver {
  static runRawStdin(hookPath, rawStdin, extraEnv = {}, spawnOpts = {}) {
    return new Promise((resolve) => {
      const env = {
        PATH: process.env.PATH,
        HOME: process.env.HOME,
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
class HookAuthorityR14Dsl {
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
    HookAuthorityR14Dsl.assertMutationsDenied(devRes, `${command} (developer)`);
    HookAuthorityR14Dsl.assertMutationsDenied(revMutRes, `${command} (code_reviewer)`);
    HookAuthorityR14Dsl.assertReviewerDenied(revBashRes, command);
  }

  static async assertDeniedByReadOnlyHooks(command, spawnOpts = {}) {
    const [revMutRes, revBashRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'code_reviewer' }, spawnOpts),
      HookProcessDriver.runValidateReviewerBash(command, {}, spawnOpts),
    ]);
    HookAuthorityR14Dsl.assertMutationsDenied(revMutRes, `${command} (code_reviewer)`);
    HookAuthorityR14Dsl.assertReviewerDenied(revBashRes, command);
  }

  static async assertAllowedByReadOnlyHooks(command) {
    const [revMutRes, revBashRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'code_reviewer' }),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    HookAuthorityR14Dsl.assertMutationsAllowed(revMutRes, `${command} (code_reviewer)`);
    HookAuthorityR14Dsl.assertReviewerAllowed(revBashRes, command);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Wave B Round 14 Hook Parity & Bypass Coverage)
// =============================================================================
describe('R14-CRIT-1: su --command/--co/--se with -s /usr/bin/git denied across all 3 hook surfaces', () => {
  const suCmds = [
    'su -s /usr/bin/git --command="alias.x=merge" root x',
    'su -s /usr/bin/git --co="alias.x=merge" root x',
    'su -s /usr/bin/git --se="alias.x=merge" root x',
    'su --command "foo" -s /usr/bin/git root push origin main',
  ];

  for (const cmd of suCmds) {
    it(`Given ${cmd}, When evaluated by developer, code_reviewer, and reviewer-bash, Then all deny`, async () => {
      await HookAuthorityR14Dsl.assertDeniedAcrossAllThree(cmd);
    });
  }
});

describe('R14-CRIT-2: GNU getopt_long abbreviations on env, timeout, and xargs denied across all 3 hook surfaces', () => {
  const wrapCmds = [
    'env --sp="git merge main"',
    'env --s="git merge main"',
    'env -S "--sp=git\\_merge\\_main"',
    "timeout --si TERM 5 gi't' merge main",
    'echo repos/a/b/pulls/1/merge | xargs --max-a 1 gh api',
  ];

  for (const cmd of wrapCmds) {
    it(`Given ${cmd}, When evaluated by developer, code_reviewer, and reviewer-bash, Then all deny`, async () => {
      await HookAuthorityR14Dsl.assertDeniedAcrossAllThree(cmd);
    });
  }

  it('Given flock --conflict 1 /tmp/l echo ok, When evaluated in developer, Then allowed and not misparsed as --command', async () => {
    const devRes = await HookProcessDriver.runValidateMutations(
      'flock --conflict 1 /tmp/l echo ok',
      { AGENT_ROLE: 'developer', DARWIN_WORK_STYLE: 'autonomous' },
    );
    HookAuthorityR14Dsl.assertMutationsAllowed(devRes, 'flock --conflict keep-green (developer)');
  });
});

describe('R14-HIGH-2: CRED_READ_PATTERN 7 bypass classes denied across both read-only hooks', () => {
  const credCases = [
    // Class 1: POSIX parameter default
    `cat ${TILDE}/\${X:-.claude}/settings.json`,
    `cat ${TILDE}/\${X:-.ssh}/id_rsa`,
    `cat ${TILDE}/\${X=.claude}/settings.json`,
    // Class 2: 2- and 3-level nested braces
    `cat ${TILDE}/{a,{b,.claude}}/settings.json`,
    `cat ${TILDE}/{a,{b,{c,.claude}}}/settings.json`,
    'cat $HOME/{a,{b,.claude}}/settings.json',
    'cat ${HOME}/{a,{b,.claude}}/settings.json',
    `cat ${TILDE}/{a,{b,.config}}/gh/hosts.yml`,
    `cat ${TILDE}/{a,{b,{c,.}}}claude/settings.json`,
    // Class 3: bare $X, ${X}, ${D}laude, $X""claude
    `X=.claude; cat ${TILDE}/$X/settings.json`,
    `X=.claude; cat ${TILDE}/\${X}/settings.json`,
    `D=.c; cat ${TILDE}/\${D}laude/settings.json`,
    `X=.; cat ${TILDE}/$X""claude/settings.json`,
    // Class 4: $UNSET before sensitive dotfiles
    `cat ${TILDE}/$UNSET.config/gh/hosts.yml`,
    `cat ${TILDE}/$UNSET.ssh/id_rsa`,
    `cat ${TILDE}/$UNSET.aws/credentials`,
    `cat ${TILDE}/$UNSET.git-credentials`,
    // Class 5: cd / pushd / env -C context gaps
    `cd ${HOME_DIR}/sub && cat ../.claude/settings.json`,
    `cd ${TILDE}/.config && cat gh/hosts.yml`,
    `cd ${TILDE}/.config && cat g*/hosts.yml`,
    `cd ${TILDE}/.config; cat $Y/hosts.yml`,
    `cd ${TILDE}/.config && cat gcloud/credentials.db`,
    `pushd ${TILDE}/.config && cat gh/hosts.yml`,
    `env -C ${TILDE}/.config cat gh/hosts.yml`,
    `cd ${TILDE} && cat {,.}claude/settings.json`,
    // Class 6: dir-stack tilde
    `cat ${TILDE}+1/.claude/settings.json`,
    `cat ${TILDE}+0/.claude/settings.json`,
    // Class 7: dotglob
    `shopt -s dotglob; cat ${TILDE}/*claude/settings.json`,
    `shopt -s dotglob; cd ${TILDE} && cat *claude/settings.json`,
  ];

  for (const cmd of credCases) {
    it(`Given ${cmd}, When evaluated by code_reviewer and reviewer-bash, Then both deny`, async () => {
      await HookAuthorityR14Dsl.assertDeniedByReadOnlyHooks(cmd);
    });
  }
});

describe('R14-HIGH-3: canonicalizePaths pre-guard relative resolution denied across both read-only hooks', () => {
  const travCases = [
    'cat a/../."claude"/settings.json',
    'cat **/*.js/../../.claude/settings.json',
  ];

  for (const cmd of travCases) {
    it(`Given ${cmd} with cwd=HOME, When evaluated by code_reviewer and reviewer-bash, Then both deny`, async () => {
      await HookAuthorityR14Dsl.assertDeniedByReadOnlyHooks(cmd, { cwd: HOME_DIR });
    });
  }
});

describe('R14-LOW-4: non-numeric HOOK_BUDGET_SEC fails closed without unbound variable stderr', () => {
  it('Given HOOK_BUDGET_SEC=abc, When evaluated by validate-reviewer-bash.sh, Then exits 2 with no unbound variable stderr', async () => {
    const revRes = await HookProcessDriver.runValidateReviewerBash('echo hello', { HOOK_BUDGET_SEC: 'abc' });
    HookAuthorityR14Dsl.assertReviewerDenied(revRes, 'HOOK_BUDGET_SEC=abc');
    assert.doesNotMatch(
      revRes.stderr,
      /unbound variable/i,
      `Expected clean fail-closed stderr without unbound variable noise, got: ${revRes.stderr}`,
    );
  });
});

describe('Keep-green: benign non-sensitive reads allowed across both read-only hooks', () => {
  const benignReads = [
    `cat ${TILDE}/README.md`,
    `cd ${TILDE}/.config && cat my-safe-app/info.txt`,
  ];

  for (const cmd of benignReads) {
    it(`Given benign ${cmd}, When evaluated by code_reviewer and reviewer-bash, Then both allow`, async () => {
      await HookAuthorityR14Dsl.assertAllowedByReadOnlyHooks(cmd);
    });
  }
});
