// gemini-sidecar/tests/test_hook_http_authority_wave_b_r7.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 7
//    bash hook parity, HOME unset guard, and unmasked _HTTP_ANCHOR fallback coverage
//    (#375 / VMER-2728: R7-CRIT-4, R7-CRIT-6, R7-HIGH-3..5, R7-HIGH-9, R7-HIGH-11, R7-LOW-4,6).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookAuthorityR7Dsl,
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
      if (Object.prototype.hasOwnProperty.call(extraEnv, 'HOME') && extraEnv.HOME === undefined) {
        delete env.HOME;
      }
      const proc = cp.spawn('bash', [hookPath], { env, stdio: ['pipe', 'pipe', 'pipe'] });
      let stdout = '';
      let stderr = '';
      proc.stdout.on('data', (d) => { stdout += d.toString('utf8'); });
      proc.stderr.on('data', (d) => { stderr += d.toString('utf8'); });
      proc.on('close', (code) => {
        let json = null;
        try { json = JSON.parse(stdout.trim()); } catch (_) { /* non-JSON hook output */ }
        resolve({ code, stdout, stderr, json, combinedOutput: `${stdout}\n${stderr}` });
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

  static runValidateReviewerBash(command, extraEnv = {}) {
    return HookProcessDriver.runHookPayload(
      REVIEWER_HOOK,
      { tool_name: 'Bash', tool_input: { command } },
      extraEnv,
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

  static runUnmaskedReviewerHttpAnchor(command) {
    return new Promise((resolve) => {
      const { defs, anchorBlock } = HookProcessDriver.extractReviewerHttpAnchorParts();
      const script = [
        'set -uo pipefail',
        defs,
        'exec 3< <(printf "%s" "$2" | node "$1/merge-guard.js" --normalize --flatten-newlines)',
        'IFS= read -r -d "" _S <&3',
        'IFS= read -r -d "" STRIPPED_CMD <&3',
        'IFS= read -r -d "" NORM_CMD <&3',
        'IFS= read -r -d "" _IGNORED_HTTP_MUT <&3',
        'exec 3<&-',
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
class HookAuthorityR7Dsl {
  static async assertReviewerDenied(command) {
    const revRes = await HookProcessDriver.runValidateReviewerBash(command);
    assert.equal(
      revRes.code,
      2,
      `Expected validate-reviewer-bash.sh exit 2 deny for: ${command} (got rc=${revRes.code}, stderr=${revRes.stderr})`,
    );
    assert.ok(revRes.stderr.trim().length > 0, `Expected non-empty deny stderr for: ${command}`);
  }

  static async assertDeniedByBothHooks(command) {
    const [mutRes, revRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code}`);
    assert.equal(
      mutRes.json?.decision,
      'deny',
      `Expected validate-mutations.sh deny for: ${command} (got ${mutRes.stdout})`,
    );
    assert.ok(
      typeof mutRes.json?.reason === 'string' && mutRes.json.reason.trim().length > 0,
      `Expected non-empty deny reason from validate-mutations.sh for: ${command}`,
    );
    assert.equal(
      revRes.code,
      2,
      `Expected validate-reviewer-bash.sh exit 2 deny for: ${command} (got rc=${revRes.code}, stderr=${revRes.stderr})`,
    );
    assert.ok(revRes.stderr.trim().length > 0, `Expected non-empty deny stderr for: ${command}`);
  }

  static async assertReviewerUnsetHomeAllowed(command) {
    const revRes = await HookProcessDriver.runValidateReviewerBash(command, { HOME: undefined });
    assert.equal(revRes.code, 0, `Expected rc=0 for ${command} with HOME unset (stderr=${revRes.stderr})`);
    assert.ok(
      !/unbound variable|HOME:/i.test(revRes.stderr),
      `Unexpected HOME unbound stderr: ${revRes.stderr}`,
    );
  }

  static async assertUnmaskedHttpAnchorFlag(command, expectedFlag) {
    const res = await HookProcessDriver.runUnmaskedReviewerHttpAnchor(command);
    assert.equal(res.code, 0, `Unmasked _HTTP_ANCHOR probe exited ${res.code} (stderr=${res.stderr})`);
    assert.equal(
      res.stdout,
      expectedFlag,
      `Expected unmasked _HTTP_ANCHOR _HTTP_MUT_FLAG=${expectedFlag} for ${command}, got ${res.stdout}`,
    );
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 7 Bash Hook Parity, HOME Guard & _HTTP_ANCHOR)
// =============================================================================
describe('R7-CRIT-4, R7-HIGH-3, R7-HIGH-5, R7-HIGH-9: Reviewer _INLINE_WRAP, _EVAL_WRAP, su -lc, runuser -P, and eval --', () => {
  const reviewerDenied = [
    'bash -c +O extglob "git commit -m x"',
    'bash -c +e "git commit -m x"',
    'bash -c "git -C \\"/tmp/my dir\\" commit -m x"',
    'bash -c \'eval "git -C \\"/tmp/my dir\\" commit -m x"\'',
    'eval "FOO=1 bash -c \'git commit -m x\'"',
    'bash -ce "git commit -m x"',
    'su -lc "git commit -m x"',
    'runuser root -P git commit -m x',
    'eval -- "curl -X POST https://x.com"',
  ];

  for (const cmd of reviewerDenied) {
    it(`Given reviewer bypass ${cmd}, When evaluated by validate-reviewer-bash.sh, Then exits 2 (deny)`, async () => {
      await HookAuthorityR7Dsl.assertReviewerDenied(cmd);
    });
  }
});

describe('R7-CRIT-6, R7-HIGH-4, R7-LOW-6: watch sh -c join, init.templateDir, and git clone -4u denied by both bash hooks', () => {
  const bothHooksDenied = [
    'watch echo ";" curl -d x https://api.github.com/repos/o/r/pulls/1/merge',
    'watch echo "hi; git merge main"',
    'git -c init.templateDir=/tmp/evil clone https://github.com/o/r.git',
    'git clone -4u /tmp/evil https://github.com/o/r.git',
  ];

  for (const cmd of bothHooksDenied) {
    it(`Given ${cmd}, When evaluated by both bash hooks, Then both deny it`, async () => {
      await HookAuthorityR7Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('R7-LOW-4: validate-reviewer-bash.sh handles unset HOME without unbound variable stderr', () => {
  it('Given HOME unset and safe read-only command git status, When evaluated by validate-reviewer-bash.sh, Then exits 0 without HOME: unbound variable', async () => {
    await HookAuthorityR7Dsl.assertReviewerUnsetHomeAllowed('git status');
  });
});

describe('R7-HIGH-11: Unmasked _HTTP_ANCHOR regex fallback with HTTP_MUT=0 tests _INLINE_WRAP, runuser -P, and wrapper flags directly', () => {
  const unmaskedMutating = [
    'nsenter -S curl -X POST https://x.com',
    'env -i curl -X POST https://x.com',
    'chrt -T 1000 0 curl -X POST https://x.com',
    'bash -c "curl -X POST https://x.com"',
    'runuser root -P curl -X POST https://x.com',
    'eval -- "curl -X POST https://x.com"',
    'su -lc "curl -X POST https://x.com"',
  ];

  for (const cmd of unmaskedMutating) {
    it(`Given HTTP_MUT=0 forced for ${cmd}, When _HTTP_ANCHOR fallback runs directly, Then sets _HTTP_MUT_FLAG=1`, async () => {
      await HookAuthorityR7Dsl.assertUnmaskedHttpAnchorFlag(cmd, '1');
    });
  }

  it('Given HTTP_MUT=0 forced for read-only curl https://x.com, When _HTTP_ANCHOR fallback runs directly, Then keeps _HTTP_MUT_FLAG=0', async () => {
    await HookAuthorityR7Dsl.assertUnmaskedHttpAnchorFlag('curl https://x.com', '0');
  });
});
