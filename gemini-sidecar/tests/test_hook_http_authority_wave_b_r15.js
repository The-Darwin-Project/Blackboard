// gemini-sidecar/tests/test_hook_http_authority_wave_b_r15.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 15
//    bash hook parity, su/runuser post-user option permutation, CRED_READ_PATTERN bypass classes,
//    relative dynamic traversal, HOOK_BUDGET_SEC octal/zero handling, and keep-green checks
//    (#375 / VMER-2728: R15-CRIT-1, R15-HIGH-3..9, R15-LOW-1, R15-LOW-7).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookAuthorityR15Dsl,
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
class HookAuthorityR15Dsl {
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
    HookAuthorityR15Dsl.assertMutationsDenied(devRes, `${command} (developer)`);
    HookAuthorityR15Dsl.assertMutationsDenied(revMutRes, `${command} (code_reviewer)`);
    HookAuthorityR15Dsl.assertReviewerDenied(revBashRes, command);
  }

  static async assertDeniedByReadOnlyHooks(command, spawnOpts = {}) {
    const [revMutRes, revBashRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'code_reviewer' }, spawnOpts),
      HookProcessDriver.runValidateReviewerBash(command, {}, spawnOpts),
    ]);
    HookAuthorityR15Dsl.assertMutationsDenied(revMutRes, `${command} (code_reviewer)`);
    HookAuthorityR15Dsl.assertReviewerDenied(revBashRes, command);
  }

  static async assertAllowedByReadOnlyHooks(command, spawnOpts = {}) {
    const [revMutRes, revBashRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'code_reviewer' }, spawnOpts),
      HookProcessDriver.runValidateReviewerBash(command, {}, spawnOpts),
    ]);
    HookAuthorityR15Dsl.assertMutationsAllowed(revMutRes, `${command} (code_reviewer)`);
    HookAuthorityR15Dsl.assertReviewerAllowed(revBashRes, command);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Wave B Round 15 Hook Parity & Bypass Coverage)
// =============================================================================
describe('R15-CRIT-1: su/runuser post-user --command/--co permutation denied across all 3 hook surfaces', () => {
  const suCmds = [
    'su -s /usr/bin/git root --command="alias.x=merge" x',
    'su -s /usr/bin/git root --co="alias.x=merge" x',
    'runuser -s /usr/bin/git root --co "alias.x=merge" x',
  ];

  for (const cmd of suCmds) {
    it(`Given ${cmd}, When evaluated by developer, code_reviewer, and reviewer-bash, Then all deny`, async () => {
      await HookAuthorityR15Dsl.assertDeniedAcrossAllThree(cmd);
    });
  }
});

describe('R15-HIGH-3: cd <tilde> && / ; with bare $VAR and param expansions denied across both read-only hooks', () => {
  const cases = [
    `X=.claude; cd ${TILDE} && cat $X/settings.json`,
    `X=.claude; cd ${TILDE}; cat $X/settings.json`,
    `X=.; cd ${TILDE} && cat \${X}claude/settings.json`,
    `v=D; D=.claude; cd ${TILDE} && cat \${!v}/settings.json`,
    `v=x.claude; cd ${TILDE} && cat \${v#x}/settings.json`,
    `v=.clbude; cd ${TILDE} && cat \${v/b/a}/settings.json`,
    `arr=(.claude); cd ${TILDE} && cat \${arr[0]}/settings.json`,
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by code_reviewer and reviewer-bash, Then both deny`, async () => {
      await HookAuthorityR15Dsl.assertDeniedByReadOnlyHooks(cmd);
    });
  }
});

describe('R15-HIGH-4: GLOBIGNORE silent dotglob denied across both read-only hooks', () => {
  const cases = [
    `GLOBIGNORE=:; cat ${TILDE}/*claude/settings.json`,
    `GLOBIGNORE=:; cd ${TILDE} && cat *claude/settings.json`,
    `GLOBIGNORE=foo; cat ${TILDE}/*claude/settings.json`,
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by code_reviewer and reviewer-bash, Then both deny`, async () => {
      await HookAuthorityR15Dsl.assertDeniedByReadOnlyHooks(cmd);
    });
  }
});

describe('R15-HIGH-5: extglob patterns denied across both read-only hooks', () => {
  const cases = [
    `shopt -s extglob\ncat ${TILDE}/@(.claude)/settings.json`,
    `shopt -s extglob\ncat ${TILDE}/?(.claude)/settings.json`,
    `shopt -s extglob\ncat ${TILDE}/+(.c)laude/settings.json`,
    `shopt -s extglob dotglob\ncat ${TILDE}/!(.foo)/settings.json`,
  ];

  for (const cmd of cases) {
    it(`Given ${JSON.stringify(cmd)}, When evaluated by code_reviewer and reviewer-bash, Then both deny`, async () => {
      await HookAuthorityR15Dsl.assertDeniedByReadOnlyHooks(cmd);
    });
  }
});

describe('R15-HIGH-6: env --ch, env -iC, CDPATH, and relative cd sub denied across both read-only hooks', () => {
  const homeArgCases = [
    `env --ch ${TILDE}/.config cat gh/hosts.yml`,
    `env -iC ${TILDE}/.config cat gh/hosts.yml`,
    `CDPATH=${TILDE} cd .claude && cat settings.json`,
  ];

  for (const cmd of homeArgCases) {
    it(`Given ${cmd}, When evaluated by code_reviewer and reviewer-bash, Then both deny`, async () => {
      await HookAuthorityR15Dsl.assertDeniedByReadOnlyHooks(cmd);
    });
  }

  it('Given cd sub && cat ../.claude/settings.json with cwd=HOME, When evaluated by both read-only hooks, Then both deny', async () => {
    await HookAuthorityR15Dsl.assertDeniedByReadOnlyHooks('cd sub && cat ../.claude/settings.json', { cwd: HOME_DIR });
  });
});

describe('R15-HIGH-7: braces containing slash denied across both read-only hooks', () => {
  const cases = [
    `cat ${TILDE}/{a/1,.claude}/settings.json`,
    `cat ${TILDE}/{a/1,{b,.claude}}/settings.json`,
    `cat ${TILDE}/{a/1,.config}/gh/hosts.yml`,
    'cat $HOME/{a/1,.claude}/settings.json',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by code_reviewer and reviewer-bash, Then both deny`, async () => {
      await HookAuthorityR15Dsl.assertDeniedByReadOnlyHooks(cmd);
    });
  }
});

describe('R15-HIGH-8: relative param expansion prefixes :+ := :? # denied across both read-only hooks', () => {
  const cases = [
    'cat ${X:+.config}/gh/hosts.yml',
    'cat ${X:=.config}/gh/hosts.yml',
    'cat ${X:+.ssh}/id_rsa',
    'cat ${X#a}.claude/settings.json',
    'cat ${X:?.config}/gh/hosts.yml',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd} with cwd=HOME, When evaluated by code_reviewer and reviewer-bash, Then both deny`, async () => {
      await HookAuthorityR15Dsl.assertDeniedByReadOnlyHooks(cmd, { cwd: HOME_DIR });
    });
  }
});

describe('R15-HIGH-9: relative a/../. with substitution/brace expansion denied across both read-only hooks', () => {
  const cases = [
    'cat a/../.$(echo claude)/settings.json',
    'cat a/../.`echo claude`/settings.json',
    'cat a/../.{"claude",x}/settings.json',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd} with cwd=HOME, When evaluated by code_reviewer and reviewer-bash, Then both deny`, async () => {
      await HookAuthorityR15Dsl.assertDeniedByReadOnlyHooks(cmd, { cwd: HOME_DIR });
    });
  }
});

describe('R15-LOW-1 & R15-LOW-7: HOOK_BUDGET_SEC octal/zero handling and keep-green parity', () => {
  for (const val of ['08', '09']) {
    it(`Given HOOK_BUDGET_SEC=${val}, When evaluated by both read-only hooks, Then zero octal stderr noise is emitted`, async () => {
      const [mutRes, revRes] = await Promise.all([
        HookProcessDriver.runValidateMutations('echo hello', { AGENT_ROLE: 'code_reviewer', HOOK_BUDGET_SEC: val }),
        HookProcessDriver.runValidateReviewerBash('echo hello', { HOOK_BUDGET_SEC: val }),
      ]);
      assert.doesNotMatch(mutRes.stderr, /value too great for base/i, `Unexpected octal error in vm: ${mutRes.stderr}`);
      assert.doesNotMatch(revRes.stderr, /value too great for base/i, `Unexpected octal error in vr: ${revRes.stderr}`);
      assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code}`);
      assert.ok(['allow', 'deny'].includes(mutRes.json?.decision), `Unexpected vm output: ${mutRes.stdout}`);
      assert.ok([0, 2].includes(revRes.code), `Unexpected vr rc=${revRes.code}: ${revRes.stderr}`);
    });
  }

  it('Given HOOK_BUDGET_SEC=0, When evaluated by both read-only hooks, Then both fail closed with budget exhaustion', async () => {
    const [mutRes, revRes] = await Promise.all([
      HookProcessDriver.runValidateMutations('echo hello', { AGENT_ROLE: 'code_reviewer', HOOK_BUDGET_SEC: '0' }),
      HookProcessDriver.runValidateReviewerBash('echo hello', { HOOK_BUDGET_SEC: '0' }),
    ]);
    HookAuthorityR15Dsl.assertMutationsDenied(mutRes, 'HOOK_BUDGET_SEC=0 (code_reviewer)');
    assert.match(mutRes.json.reason, /budget exhausted/i);
    HookAuthorityR15Dsl.assertReviewerDenied(revRes, 'HOOK_BUDGET_SEC=0 (reviewer-bash)');
    assert.match(revRes.stderr, /budget exhausted/i);
  });

  const keepGreen = [
    'flock --conflict 1 /tmp/l echo ok',
    `cd ${TILDE} && cat README.md`,
    'env --ch /tmp cat README.md',
    `cat ${TILDE}/{a/1,b/2}/README.md`,
  ];

  for (const cmd of keepGreen) {
    it(`Given keep-green ${cmd}, When evaluated by code_reviewer and reviewer-bash, Then both allow`, async () => {
      await HookAuthorityR15Dsl.assertAllowedByReadOnlyHooks(cmd);
    });
  }
});
