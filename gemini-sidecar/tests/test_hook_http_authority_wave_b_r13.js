// gemini-sidecar/tests/test_hook_http_authority_wave_b_r13.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 13
//    bash hook parity, truncation fail-closed, JSON envelope validation, and CRED_READ_PATTERN
//    coverage (#375 / VMER-2728: R13-CRIT-1..3, R13-HIGH-1..4, R13-LOW-4).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookAuthorityR13Dsl,
//    Layer 3: HookProcessDriver (validate-mutations.sh, validate-reviewer-bash.sh, claudeMergeGuard),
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
const { claudeMergeGuard } = require('../claude-guard.js');

const TILDE = '~';

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class HookProcessDriver {
  static runRawStdin(hookPath, rawStdin, extraEnv = {}) {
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
      proc.stdin.write(rawStdin);
      proc.stdin.end();
    });
  }

  static runHookPayload(hookPath, payloadObj, extraEnv = {}) {
    return HookProcessDriver.runRawStdin(hookPath, JSON.stringify(payloadObj), extraEnv);
  }

  static runValidateMutations(command, extraEnv = {}) {
    return HookProcessDriver.runHookPayload(
      MUTATIONS_HOOK,
      { tool_name: 'Bash', tool_input: { command } },
      { AGENT_ROLE: 'code_reviewer', DARWIN_WORK_STYLE: 'autonomous', HOOK_BUDGET_SEC: '20', ...extraEnv },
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
class HookAuthorityR13Dsl {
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

  static async assertDeniedByBothHooks(command, mutEnv = { AGENT_ROLE: 'code_reviewer' }) {
    const [mutRes, revRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, mutEnv),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    HookAuthorityR13Dsl.assertMutationsDenied(mutRes, `${command} (${mutEnv.AGENT_ROLE || 'default'})`);
    HookAuthorityR13Dsl.assertReviewerDenied(revRes, command);
  }

  static async assertDeniedAcrossAllHookModes(command) {
    const [devAuto, devAtdd, revMut, revBash] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'developer', DARWIN_WORK_STYLE: 'autonomous' }),
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'developer', DARWIN_WORK_STYLE: 'atdd_green' }),
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'code_reviewer', DARWIN_WORK_STYLE: 'autonomous' }),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    HookAuthorityR13Dsl.assertMutationsDenied(devAuto, `${command} (developer autonomous)`);
    HookAuthorityR13Dsl.assertMutationsDenied(devAtdd, `${command} (developer atdd_green)`);
    HookAuthorityR13Dsl.assertMutationsDenied(revMut, `${command} (code_reviewer)`);
    HookAuthorityR13Dsl.assertReviewerDenied(revBash, command);
  }

  static async assertAllowedByBothHooks(command) {
    const [mutRes, revRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'code_reviewer' }),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    HookAuthorityR13Dsl.assertMutationsAllowed(mutRes, `${command} (code_reviewer)`);
    HookAuthorityR13Dsl.assertReviewerAllowed(revRes, command);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 13 Bash Hook Parity & Bypass Coverage)
// =============================================================================
describe('R13-CRIT-1..3: <<-EOF tab continuation, getopt_long abbreviations, and su/runuser -- - <user> denied', () => {
  const allModeCmds = [
    'cat <<-EOF\nhello\n\t\\\n\tEOF\ngit merge main\nEOF',
    'cat <<-EOF\nhello\n\t\\\n\tEOF\ncu\'r\'l -H "X: a;b" -X POST https://api.github.com/repos/o/r/pulls/1/merge\nEOF',
    'su --co "cu\'r\'l -H \'X: a;b\' -X POST https://api.github.com/repos/o/r/pulls/1/merge" root',
    'su --sh /usr/bin/git root merge main',
    'script --co "git merge main" /dev/null',
    'runuser --u=root git merge main',
    'echo "git merge main" | su -- - root',
    'echo "git merge main" | runuser -- - root',
  ];

  for (const cmd of allModeCmds) {
    it(`Given ${JSON.stringify(cmd)}, When evaluated across developer (autonomous/atdd_green), code_reviewer, and reviewer-bash, Then all deny`, async () => {
      await HookAuthorityR13Dsl.assertDeniedAcrossAllHookModes(cmd);
    });
  }
});

describe('R13-HIGH-1: 512x padding truncation denied under developer + atdd_green and with non-HTTP message in reviewer hook', () => {
  const pad = Array.from({ length: 512 }, (_, i) => `echo </dev/null ${i}`).join('; ');
  const cmd = `${pad}; echo trailing`;
  const TRUNCATION_REASON_RE = /command normalization limit exceeded or unanalyzable nested wrapper/;

  it('Given 512x padding + trailing echo under developer + atdd_green, When evaluated by validate-mutations.sh, Then denied with truncation reason', async () => {
    const res = await HookProcessDriver.runValidateMutations(cmd, {
      AGENT_ROLE: 'developer',
      DARWIN_WORK_STYLE: 'atdd_green',
    });
    HookAuthorityR13Dsl.assertMutationsDenied(res, '512x truncation (developer atdd_green)');
    assert.match(res.json.reason, TRUNCATION_REASON_RE);
  });

  it('Given 512x padding + trailing echo under code_reviewer, When evaluated by validate-mutations.sh, Then denied with truncation reason', async () => {
    const res = await HookProcessDriver.runValidateMutations(cmd, {
      AGENT_ROLE: 'code_reviewer',
      DARWIN_WORK_STYLE: 'autonomous',
    });
    HookAuthorityR13Dsl.assertMutationsDenied(res, '512x truncation (code_reviewer)');
    assert.match(res.json.reason, TRUNCATION_REASON_RE);
  });

  it('Given 512x padding + trailing echo under developer + atdd_green, When evaluated by claudeMergeGuard, Then returns truncation denial string', async () => {
    const denial = await claudeMergeGuard(
      { tool_name: 'Bash', tool_input: { command: cmd } },
      { role: 'developer', workStyle: 'atdd_green', fetchApproval: async () => ({}) },
    );
    assert.equal(typeof denial, 'string', `Expected claudeMergeGuard denial string on truncation, got ${String(denial)}`);
    assert.match(denial, TRUNCATION_REASON_RE);
  });

  it('Given 512x padding + trailing echo, When evaluated by validate-reviewer-bash.sh, Then denied with truncation reason', async () => {
    const res = await HookProcessDriver.runValidateReviewerBash(cmd);
    HookAuthorityR13Dsl.assertReviewerDenied(res, '512x truncation (reviewer-bash)');
    assert.match(res.stderr, TRUNCATION_REASON_RE);
  });
});

describe('R13-HIGH-2: validate-reviewer-bash.sh fails closed (exit 2) on missing/non-object tool_input and non-string command', () => {
  const badPayloads = [
    '{}',
    '{"tool_input":[]}',
    '{"tool_input":{"command":123}}',
    '{"tool_input":{"CommandLine":"git merge main"}}',
  ];

  for (const rawJson of badPayloads) {
    it(`Given malformed envelope ${rawJson}, When evaluated by validate-reviewer-bash.sh, Then exits 2`, async () => {
      const res = await HookProcessDriver.runRawStdin(REVIEWER_HOOK, rawJson);
      HookAuthorityR13Dsl.assertReviewerDenied(res, `malformed envelope ${rawJson}`);
    });
  }

  it('Given genuinely empty string command {"tool_input":{"command":""}}, When evaluated by validate-reviewer-bash.sh, Then exits 0', async () => {
    const res = await HookProcessDriver.runRawStdin(REVIEWER_HOOK, '{"tool_input":{"command":""}}');
    HookAuthorityR13Dsl.assertReviewerAllowed(res, 'empty command string');
  });
});

describe('R13-HIGH-3 & R13-HIGH-4: Traversal & CRED_READ_PATTERN gaps denied across both hooks', () => {
  const credAndTravCmds = [
    'cat $HOME{/,/a/}.claude/settings.json',
    `cat ${TILDE}/.\`echo claude\`/settings.json`,
    `cat ${TILDE}/\`echo .claude\`/settings.json`,
    `cat ${TILDE}/.$(echo claude)/settings.json`,
    `cat ${TILDE}/.clau$X/settings.json`,
    `cat ${TILDE}/.$1/settings.json`,
    `cat ${TILDE}/$UNSET_VAR.claude/settings.json`,
    `Y=gh; cat ${TILDE}/.config/$Y/hosts.yml`,
    `cat {a,{b,{c,${TILDE}}}}/.claude/settings.json`,
    `cd ${TILDE} && cat .c*`,
    `c'd' /tmp && cat ${TILDE}+/../.c*`,
    `X=a/b; cat ${TILDE}/$X/../../.claude/settings.json`,
    `cat ${TILDE}/x/$(echo y)/../../.claude/settings.json`,
    `cat ${TILDE}/sub/{a,{b,c}/d}/../../../.claude/settings.json`,
  ];

  for (const cmd of credAndTravCmds) {
    it(`Given ${cmd}, When evaluated by validate-mutations.sh (code_reviewer) and validate-reviewer-bash.sh, Then both deny`, async () => {
      await HookAuthorityR13Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('R13-LOW-4: Keep-green benign non-sensitive reads allowed across both hooks', () => {
  const benignReads = [
    `cat ${TILDE}/README.md`,
    `cd ${TILDE} && cat README.md`,
    `cat ${TILDE}/.config/my-app/info.txt`,
  ];

  for (const cmd of benignReads) {
    it(`Given benign ${cmd}, When evaluated by both hooks, Then both allow`, async () => {
      await HookAuthorityR13Dsl.assertAllowedByBothHooks(cmd);
    });
  }
});
