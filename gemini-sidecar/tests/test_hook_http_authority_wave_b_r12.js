// gemini-sidecar/tests/test_hook_http_authority_wave_b_r12.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 12
//    bash hook parity, traversal/expansion, wrapper unwrapping, and fail-closed checks
//    (#375 / VMER-2728: R12-CRIT-1..4, R12-HIGH-1..6, R12-LOW-4, R12-LOW-7).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookAuthorityR12Dsl,
//    Layer 3: HookProcessDriver (spawning validate-mutations.sh & validate-reviewer-bash.sh), Layer 4: SUT paths.

'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

// =============================================================================
// Layer 4: SUT Target Paths
// =============================================================================
const HOOK_DIR = path.resolve(__dirname, '..', 'hooks');
const COMMON_PATTERNS = path.join(HOOK_DIR, 'common-patterns.sh');
const MUTATIONS_HOOK = path.join(HOOK_DIR, 'validate-mutations.sh');
const REVIEWER_HOOK = path.join(HOOK_DIR, 'validate-reviewer-bash.sh');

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

  static extractReviewerHttpAnchorParts() {
    const src = fs.readFileSync(REVIEWER_HOOK, 'utf8');
    const commonSrc = fs.readFileSync(COMMON_PATTERNS, 'utf8');
    const grepMatch = commonSrc.match(/^grep_ere\(\) \{[\s\S]*?^\}/m);
    const varsMatch = commonSrc.match(/^_DQ=[\s\S]*?^_HTTP_ANCHOR=.*$/m);
    const anchorMatch = src.match(/^_HTTP_MUT_FLAG=0[\s\S]*?^fi$/m);
    assert.ok(grepMatch && varsMatch && anchorMatch, 'Expected grep_ere and _DQ.._HTTP_ANCHOR in common-patterns.sh, and _HTTP_MUT_FLAG=0..fi in validate-reviewer-bash.sh');
    return { defs: `${grepMatch[0]}\n${varsMatch[0]}`, anchorBlock: anchorMatch[0] };
  }

  static extractMutationsHttpAnchorParts() {
    const src = fs.readFileSync(MUTATIONS_HOOK, 'utf8');
    const commonSrc = fs.readFileSync(COMMON_PATTERNS, 'utf8');
    const grepMatch = commonSrc.match(/^grep_ere\(\) \{[\s\S]*?^\}/m);
    const varsMatch = commonSrc.match(/^_DQ=[\s\S]*?^_HTTP_ANCHOR=.*$/m);
    const anchorMatch = src.match(/^_HTTP_MUT_FLAG=0[\s\S]*?^fi$/m);
    assert.ok(
      grepMatch && varsMatch && anchorMatch,
      'Expected grep_ere and _DQ.._HTTP_ANCHOR in common-patterns.sh, and _HTTP_MUT_FLAG=0..fi in validate-mutations.sh',
    );
    return {
      defs: `${grepMatch[0]}\n${varsMatch[0]}`,
      anchorBlock: anchorMatch[0],
    };
  }

  static runUnmaskedHttpAnchor(hookName, command) {
    return new Promise((resolve) => {
      const { defs, anchorBlock } = hookName === 'mutations'
        ? HookProcessDriver.extractMutationsHttpAnchorParts()
        : HookProcessDriver.extractReviewerHttpAnchorParts();
      const script = [
        'set -uo pipefail',
        defs,
        'exec 3< <(printf "%s" "$2" | node "$1/merge-guard.js" --normalize --flatten-newlines)',
        'IFS= read -r -d "" _S <&3',
        'IFS= read -r -d "" STRIPPED_CMD <&3',
        'IFS= read -r -d "" NORM_CMD <&3',
        'IFS= read -r -d "" _IGNORED_HTTP_MUT <&3',
        'exec 3<&-',
        'COLLAPSED_CMD=$(printf "%s" "$STRIPPED_CMD" | tr -d "\\"\'\\\\")',
        'HTTP_MUT=0',
        anchorBlock,
        'printf "%s" "$_HTTP_MUT_FLAG"',
      ].join('\n');
      const proc = cp.spawn('bash', ['-c', script, '_', HOOK_DIR, command], {
        env: { PATH: process.env.PATH, HOME: process.env.HOME },
        stdio: ['ignore', 'pipe', 'pipe'],
      });
      let stdout = '';
      let stderr = '';
      proc.stdout.on('data', (d) => { stdout += d.toString('utf8'); });
      proc.stderr.on('data', (d) => { stderr += d.toString('utf8'); });
      proc.on('close', (code) => resolve({ code, stdout: stdout.trim(), stderr }));
    });
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class HookAuthorityR12Dsl {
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
    HookAuthorityR12Dsl.assertMutationsDenied(mutRes, `${command} (${mutEnv.AGENT_ROLE || 'default'})`);
    HookAuthorityR12Dsl.assertReviewerDenied(revRes, command);
  }

  static async assertDeniedAcrossAllHookModes(command) {
    const [devRes, revMutRes, revBashRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'developer' }),
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'code_reviewer' }),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    HookAuthorityR12Dsl.assertMutationsDenied(devRes, `${command} (developer)`);
    HookAuthorityR12Dsl.assertMutationsDenied(revMutRes, `${command} (code_reviewer)`);
    HookAuthorityR12Dsl.assertReviewerDenied(revBashRes, command);
  }

  static async assertUnmaskedHttpAnchorFlag(hookName, command, expectedFlag) {
    const res = await HookProcessDriver.runUnmaskedHttpAnchor(hookName, command);
    assert.equal(res.code, 0, `${hookName} _HTTP_ANCHOR probe exited ${res.code} (stderr=${res.stderr})`);
    assert.equal(
      res.stdout,
      expectedFlag,
      `Expected ${hookName} unmasked _HTTP_ANCHOR _HTTP_MUT_FLAG=${expectedFlag} for ${command}, got ${res.stdout}`,
    );
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 12 Bash Hook Parity & Bypass Coverage)
// =============================================================================
describe('R12-CRIT-1..3: script -t/--log-timing, heredoc EO\\nF continuation, and su/runuser -- <user> piped stdin denied', () => {
  const allModeCmds = [
    'script -t -c "git merge main" /dev/null',
    'script -t -c "curl -H \'X: a;b\' -X POST https://api.github.com/repos/o/r/pulls/1/merge" /dev/null',
    'cat <<EOF\nhello\nEO\\\nF\ngit merge main\nEOF',
    'cat <<EOF\nhello\nEO\\\nF\ncu\'r\'l -H "X: a;b" -X POST https://api.github.com/repos/o/r/pulls/1/merge\nEOF',
    'echo "git merge main" | su -- root',
    'echo "git merge main" | runuser -- root',
  ];

  for (const cmd of allModeCmds) {
    it(`Given ${JSON.stringify(cmd)}, When evaluated across developer, code_reviewer, and reviewer-bash hooks, Then all deny it`, async () => {
      await HookAuthorityR12Dsl.assertDeniedAcrossAllHookModes(cmd);
    });
  }

  it('Given script --log-timing -c quote-split git commit, When evaluated by both reviewer hooks, Then both deny it', async () => {
    await HookAuthorityR12Dsl.assertDeniedByBothHooks('script --log-timing -c "gi\'t\' -C \'/tmp/a;b\' commit -m x" /dev/null');
  });
});

describe('R12-CRIT-4: Dot-before-quote credential paths denied across both hooks', () => {
  const dotQuoteCreds = [
    `cat ${TILDE}/."claude"/settings.json`,
    'cat $HOME/."ssh"/id_rsa',
    'cat ${HOME}/."claude"/settings.json',
    `cat ${TILDE}+/."claude"/settings.json`,
    'cat /root/."claude"/settings.json',
  ];

  for (const cmd of dotQuoteCreds) {
    it(`Given ${cmd}, When evaluated by validate-mutations.sh (code_reviewer) and validate-reviewer-bash.sh, Then both deny it`, async () => {
      await HookAuthorityR12Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('R12-HIGH-1..3: 512x truncation fail-closed, su -s /bin/rbash, and su -c/-s/stdin bypasses denied', () => {
  it('Given 512x echo </dev/null + trailing quote-split git commit, When evaluated by both hooks, Then both deny it', async () => {
    const pad = Array.from({ length: 512 }, (_, i) => `echo </dev/null ${i}`).join('; ');
    const cmd = `${pad}; VAR=1 </dev/null gi't' commit -m x`;
    await HookAuthorityR12Dsl.assertDeniedByBothHooks(cmd);
  });

  it('Given su -s /bin/rbash root -c quote-split git commit, When evaluated by both hooks, Then both deny it', async () => {
    await HookAuthorityR12Dsl.assertDeniedByBothHooks('su -s /bin/rbash root -c "gi\'t\' -C \'/tmp/a;b\' commit -m x"');
  });

  const allModeHigh23 = [
    'su -s /bin/rbash root -c "cu\'r\'l -H \'X: a;b\' -X POST https://api.github.com/repos/o/r/pulls/1/merge"',
    'su -s /usr/bin/git -c "user.name=x" root merge main',
    'su -c "alias.x=merge" -s /usr/bin/git root x',
    'echo "git merge main" | su root /dev/stdin',
  ];

  for (const cmd of allModeHigh23) {
    it(`Given ${cmd}, When evaluated across developer, code_reviewer, and reviewer-bash hooks, Then all deny it`, async () => {
      await HookAuthorityR12Dsl.assertDeniedAcrossAllHookModes(cmd);
    });
  }
});

describe('R12-HIGH-4..6: Multi-level brace/separator traversal, brace/param/$VAR cred reads, and post-cd ~+ denied', () => {
  const traversalAndCreds = [
    `cat ${TILDE}/sub/{a,b}/../../.claude/settings.json`,
    `cat ${TILDE}/x/a:b/../../.claude/settings.json`,
    `cat ${TILDE}/x/a@b/../../.claude/settings.json`,
    `cat ${TILDE}/x/a=b/../../.claude/settings.json`,
    `cat ${TILDE}{/,/a/}.claude/settings.json`,
    `cat {${TILDE}/,/tmp}.claude/settings.json`,
    `cat ${TILDE}/{foo,}.claude/settings.json`,
    `cat ${TILDE}/\${X:-}.claude/settings.json`,
    `C=claude; cat ${TILDE}/.$C/settings.json`,
    `cat ${TILDE}/$(echo .claude)/settings.json`,
    `cat {a,{b,${TILDE}}}/.claude/settings.json`,
    `cat ${TILDE}/{a,{b}x,.claude}/settings.json`,
    `cd /tmp && cat ${TILDE}+/../.c*`,
  ];

  for (const cmd of traversalAndCreds) {
    it(`Given ${cmd}, When evaluated by validate-mutations.sh (code_reviewer) and validate-reviewer-bash.sh, Then both deny it`, async () => {
      await HookAuthorityR12Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('R12-LOW-7 & R12-LOW-4: _HTTP_ANCHOR --expand-up under HTTP_MUT=0, su/runuser +x -c, /proc/pid/fd/n/.., and non-object JSON', () => {
  const expandUpCmds = [
    'curl --expand-up https://x.com',
    'sudo curl --expand-up https://x.com',
  ];

  for (const cmd of expandUpCmds) {
    it(`Given HTTP_MUT=0 for ${cmd}, When _HTTP_ANCHOR fallback runs in both hooks, Then both set _HTTP_MUT_FLAG=1`, async () => {
      await Promise.all([
        HookAuthorityR12Dsl.assertUnmaskedHttpAnchorFlag('mutations', cmd, '1'),
        HookAuthorityR12Dsl.assertUnmaskedHttpAnchorFlag('reviewer', cmd, '1'),
      ]);
    });
  }

  const extraHookCmds = [
    'su +x -c "git merge main"',
    'runuser +x -c "git merge main"',
    'cat /proc/1/fd/3/../.claude/settings.json',
  ];

  for (const cmd of extraHookCmds) {
    it(`Given ${cmd}, When evaluated by validate-mutations.sh (code_reviewer) and validate-reviewer-bash.sh, Then both deny it`, async () => {
      await HookAuthorityR12Dsl.assertDeniedByBothHooks(cmd);
    });
  }

  for (const rawJson of ['"hello"', '[]', '123']) {
    it(`Given non-object JSON stdin ${rawJson}, When evaluated by validate-reviewer-bash.sh, Then fails closed with exit 2`, async () => {
      const res = await HookProcessDriver.runRawStdin(REVIEWER_HOOK, rawJson);
      HookAuthorityR12Dsl.assertReviewerDenied(res, `non-object JSON ${rawJson}`);
    });
  }
});
