// gemini-sidecar/tests/test_hook_http_authority_wave_b_r6.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 6
//    bash hook parity, credential redaction, ATDD case handling, and redact_cmd tmo budget
//    (#375 / VMER-2728: R6-CRIT-1..2, R6-CRIT-4..5, R6-HIGH-6, R6-MED-2, R6-LOW-3).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookAuthorityR6Dsl,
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

  static runValidateReviewerBash(command) {
    return HookProcessDriver.runHookPayload(
      REVIEWER_HOOK,
      { tool_name: 'Bash', tool_input: { command } },
    );
  }

  static extractMutationsRedactSnippet() {
    const src = fs.readFileSync(MUTATIONS_HOOK, 'utf8');
    const commonSrc = fs.readFileSync(COMMON_PATTERNS, 'utf8');
    const t0Match = src.match(/^HOOK_T0=.*$/m);
    const budgetMatch = src.match(/^HOOK_BUDGET=.*$/m);
    const tmoMatch = src.match(/^tmo\(\) \{[\s\S]*?^\}/m);
    const redactMatch = commonSrc.match(/^redact_cmd\(\) \{[\s\S]*?^\}/m);
    assert.ok(t0Match && budgetMatch && tmoMatch && redactMatch, 'Expected HOOK_T0/HOOK_BUDGET/tmo in validate-mutations.sh and redact_cmd in common-patterns.sh');
    return [t0Match[0], budgetMatch[0], tmoMatch[0], redactMatch[0]].join('\n');
  }

  static runMutationsRedactCmd(cmd, budgetSec) {
    return new Promise((resolve) => {
      const snippet = HookProcessDriver.extractMutationsRedactSnippet();
      const script = `${snippet}\nHOOK_DIR="$1"\nredact_cmd "$2"\n`;
      const env = {
        PATH: process.env.PATH,
        HOME: process.env.HOME,
        HOOK_BUDGET_SEC: String(budgetSec),
      };
      const proc = cp.spawn('bash', ['-c', script, '_', HOOK_DIR, cmd], {
        env,
        stdio: ['ignore', 'pipe', 'pipe'],
      });
      let stdout = '';
      let stderr = '';
      proc.stdout.on('data', (d) => { stdout += d.toString('utf8'); });
      proc.stderr.on('data', (d) => { stderr += d.toString('utf8'); });
      proc.on('close', (code) => resolve({ code, stdout, stderr }));
    });
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class HookAuthorityR6Dsl {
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

  static async assertReviewerDenied(command, reasonPattern = null) {
    const revRes = await HookProcessDriver.runValidateReviewerBash(command);
    assert.equal(
      revRes.code,
      2,
      `Expected validate-reviewer-bash.sh exit 2 deny for: ${command} (got rc=${revRes.code}, stderr=${revRes.stderr})`,
    );
    assert.ok(revRes.stderr.trim().length > 0, `Expected non-empty deny stderr for: ${command}`);
    if (reasonPattern) {
      assert.match(revRes.stderr, reasonPattern, `Expected stderr matching ${reasonPattern}, got: ${revRes.stderr}`);
    }
  }

  static async assertMutationsDenied(command, extraEnv = {}) {
    const mutRes = await HookProcessDriver.runValidateMutations(command, extraEnv);
    assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code}`);
    assert.equal(
      mutRes.json?.decision,
      'deny',
      `Expected validate-mutations.sh deny for: ${command} (got ${mutRes.stdout})`,
    );
    assert.ok(
      typeof mutRes.json?.reason === 'string' && mutRes.json.reason.trim().length > 0,
      `Expected non-empty deny reason for: ${command}`,
    );
    return mutRes;
  }

  static async assertSecretRedactedByBothHooks({ label, secret, cmd }) {
    const [mutRes, revRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(cmd),
      HookProcessDriver.runValidateReviewerBash(cmd),
    ]);
    assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code}`);
    assert.equal(mutRes.json?.decision, 'deny', `mutRes must deny (${label}): ${mutRes.stdout}`);
    assert.ok(!mutRes.combinedOutput.includes(secret), `mutRes leaked "${secret}": ${mutRes.combinedOutput}`);
    if (!mutRes.combinedOutput.includes('<command redacted>')) {
      assert.ok(mutRes.combinedOutput.includes('--user-agent MyAgent'), `mutRes altered benign flag: ${mutRes.combinedOutput}`);
      assert.ok(mutRes.combinedOutput.includes('--url https://example.com/ok'), `mutRes altered url: ${mutRes.combinedOutput}`);
    }

    assert.equal(revRes.code, 2, `revRes must deny rc=2 (${label}, got rc=${revRes.code})`);
    assert.ok(revRes.stderr.trim().length > 0, `revRes must emit stderr (${label})`);
    assert.ok(!revRes.combinedOutput.includes(secret), `revRes leaked "${secret}": ${revRes.combinedOutput}`);
    if (!revRes.combinedOutput.includes('<command redacted>')) {
      assert.ok(revRes.combinedOutput.includes('--user-agent MyAgent'), `revRes altered benign flag: ${revRes.combinedOutput}`);
      assert.ok(revRes.combinedOutput.includes('--url https://example.com/ok'), `revRes altered url: ${revRes.combinedOutput}`);
    }
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 6 Bash Hook Parity, Redaction & Budget)
// =============================================================================
describe('R6-CRIT-4: git clone -u and --template denied by both bash hooks', () => {
  const cloneBypasses = [
    'git clone -u /tmp/evil https://github.com/o/r.git',
    'git clone --template=/tmp/evil https://github.com/o/r.git',
  ];

  for (const cmd of cloneBypasses) {
    it(`Given ${cmd}, When evaluated by both bash hooks, Then both deny it`, async () => {
      await HookAuthorityR6Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('R6-CRIT-5: Reviewer _INLINE_WRAP, GIT_GAP, runuser, parallel, and flagged-wrapper _HTTP_ANCHOR', () => {
  const reviewerDenied = [
    { cmd: 'bash -c \'eval "git commit -m x"\'' },
    { cmd: 'bash -c -O extglob "git commit -m x"' },
    { cmd: 'runuser root -c "git commit -m x"' },
    { cmd: 'bash -c \'git -C "/tmp/my dir" commit -m x\'' },
    { cmd: 'bash -c \'FOO="a b" git commit -m x\'' },
    { cmd: 'parallel git commit -m {} ::: x', pattern: /Command matched a mutation pattern:/ },
  ];

  for (const { cmd, pattern } of reviewerDenied) {
    it(`Given reviewer bypass ${cmd}, When evaluated by validate-reviewer-bash.sh, Then exits 2 (deny)`, async () => {
      await HookAuthorityR6Dsl.assertReviewerDenied(cmd, pattern || null);
    });
  }

  const flaggedWrapperHttp = [
    'nsenter -S curl -X POST https://x.com',
    'env -i curl -X POST https://x.com',
    'chrt -T 1000 0 curl -X POST https://x.com',
  ];

  for (const cmd of flaggedWrapperHttp) {
    it(`Given flagged-wrapper HTTP mutation ${cmd}, When evaluated by both hooks, Then both deny it`, async () => {
      await HookAuthorityR6Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('R6-CRIT-1, R6-CRIT-2, R6-HIGH-6: Nested env -S, ${FOO:-$(case ...)}, and hook redaction leaks', () => {
  const parityCases = [
    'env -S \'-S "curl -X POST https://x.com"\'',
    'echo ${FOO:-$(case x in a) curl -X POST https://x.com;; esac)}',
  ];

  for (const cmd of parityCases) {
    it(`Given ${cmd}, When evaluated by both bash hooks, Then both deny it`, async () => {
      await HookAuthorityR6Dsl.assertDeniedByBothHooks(cmd);
    });
  }

  const redactionVectors = [
    {
      label: '--silent -u s3cr3t',
      secret: 's3cr3t',
      cmd: 'curl -X POST --silent -u s3cr3t --user-agent MyAgent --url https://example.com/ok',
    },
    {
      label: '-b=session=s3cr3t',
      secret: 's3cr3t',
      cmd: 'curl -X POST -b=session=s3cr3t --user-agent MyAgent --url https://example.com/ok',
    },
    {
      label: '-H multiline Bearer',
      secret: 's3cr3t',
      cmd: 'curl -X POST -H "Authorization: Bearer\ns3cr3t" --user-agent MyAgent --url https://example.com/ok',
    },
  ];

  for (const vec of redactionVectors) {
    it(`Given ${vec.label} alongside --user-agent MyAgent and --url https://example.com/ok, When denied by both hooks, Then secret is redacted`, async () => {
      await HookAuthorityR6Dsl.assertSecretRedactedByBothHooks(vec);
    });
  }
});

describe('R6-LOW-3 & R6-MED-2: Case-insensitive WORK_STYLE=ATDD_GREEN and redact_cmd tmo budget fallback', () => {
  it('Given AGENT_ROLE=developer and DARWIN_WORK_STYLE=ATDD_GREEN, When running rm -rf tests, Then validate-mutations.sh denies with Tampering Guard', async () => {
    const res = await HookAuthorityR6Dsl.assertMutationsDenied('rm -rf tests', {
      AGENT_ROLE: 'developer',
      DARWIN_WORK_STYLE: 'ATDD_GREEN',
    });
    assert.match(res.json.reason, /Tampering Guard/);
  });

  it('Given HOOK_BUDGET_SEC=0 (exhausted budget), When redact_cmd runs, Then immediately emits <command redacted> without leaking secret', async () => {
    const res = await HookProcessDriver.runMutationsRedactCmd('curl -u s3cr3t https://x.com', 0);
    assert.equal(res.code, 0, `redact_cmd exited ${res.code}: ${res.stderr}`);
    assert.equal(res.stdout, '<command redacted>');
  });
});
