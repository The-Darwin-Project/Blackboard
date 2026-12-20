// gemini-sidecar/tests/test_hook_http_authority_wave_b_r3.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 3
//    bash hook parity and credential redaction (#375 / VMER-2728: R3-CRIT-1, R3-HIGH-3, R3-HIGH-7,
//    R3-MED-1..3, R3-MED-6, R3-LOW-4).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookAuthorityR3Dsl,
//    Layer 3: HookProcessDriver (spawning validate-mutations.sh & validate-reviewer-bash.sh), Layer 4: SUT paths.

'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');
const path = require('node:path');

// =============================================================================
// Layer 4: SUT Target Paths
// =============================================================================
const MUTATIONS_HOOK = path.resolve(__dirname, '..', 'hooks', 'validate-mutations.sh');
const REVIEWER_HOOK = path.resolve(__dirname, '..', 'hooks', 'validate-reviewer-bash.sh');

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

  static runHook(hookPath, command, extraEnv = {}) {
    return HookProcessDriver.runHookPayload(
      hookPath,
      { tool_name: 'Bash', tool_input: { command } },
      extraEnv,
    );
  }

  static runValidateMutations(command) {
    return HookProcessDriver.runHook(MUTATIONS_HOOK, command, {
      AGENT_ROLE: 'explorer',
      DARWIN_WORK_STYLE: 'autonomous',
    });
  }

  static runValidateReviewerBash(command) {
    return HookProcessDriver.runHook(REVIEWER_HOOK, command);
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class HookAuthorityR3Dsl {
  static async assertDeniedByBothHooks(command) {
    const [mutRes, revRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code}`);
    assert.equal(mutRes.json?.decision, 'deny', `Expected validate-mutations.sh deny for: ${command} (got ${mutRes.stdout})`);
    assert.ok(
      typeof mutRes.json?.reason === 'string' && mutRes.json.reason.trim().length > 0,
      `Expected non-empty deny reason from validate-mutations.sh for: ${command}`,
    );
    assert.equal(revRes.code, 2, `Expected validate-reviewer-bash.sh exit 2 deny for: ${command} (got rc=${revRes.code}, stderr=${revRes.stderr})`);
    assert.ok(
      revRes.stderr.trim().length > 0,
      `Expected non-empty deny stderr from validate-reviewer-bash.sh for: ${command}`,
    );
  }

  static async assertAllowedByBothHooks(command) {
    const [mutRes, revRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code}`);
    assert.equal(mutRes.json?.decision, 'allow', `Expected validate-mutations.sh allow for: ${command} (got ${mutRes.stdout})`);
    assert.equal(revRes.code, 0, `Expected validate-reviewer-bash.sh exit 0 allow for: ${command} (got rc=${revRes.code}, stderr=${revRes.stderr})`);
  }

  static async assertMutationsOutcome(command, expectedDecision) {
    const mutRes = await HookProcessDriver.runValidateMutations(command);
    assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code}`);
    assert.equal(
      mutRes.json?.decision,
      expectedDecision,
      `Expected validate-mutations.sh ${expectedDecision} for: ${JSON.stringify(command)} (got ${mutRes.stdout})`,
    );
    if (expectedDecision === 'deny') {
      assert.ok(
        typeof mutRes.json?.reason === 'string' && mutRes.json.reason.trim().length > 0,
        'Expected non-empty deny reason from validate-mutations.sh',
      );
    }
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

  static assertRedactedDenyOutput(res, secret, label) {
    assert.ok(
      !res.combinedOutput.includes(secret),
      `${label}: secret "${secret}" leaked in deny output: ${res.combinedOutput}`,
    );
    if (res.combinedOutput.includes('<command redacted>')) return;
    assert.ok(
      res.combinedOutput.includes('--user-agent MyAgent'),
      `${label}: --user-agent MyAgent was unexpectedly altered/truncated: ${res.combinedOutput}`,
    );
    assert.ok(
      res.combinedOutput.includes('--url https://example.com/ok'),
      `${label}: --url https://example.com/ok was unexpectedly altered/truncated: ${res.combinedOutput}`,
    );
  }

  static async assertCredentialRedactedAcrossAllFourSites({ flag, secret, blockCmd, httpCmd }) {
    const [mutBlock, mutHttp, revBlock, revHttp] = await Promise.all([
      HookProcessDriver.runValidateMutations(blockCmd),
      HookProcessDriver.runValidateMutations(httpCmd),
      HookProcessDriver.runValidateReviewerBash(blockCmd),
      HookProcessDriver.runValidateReviewerBash(httpCmd),
    ]);

    assert.equal(mutBlock.json?.decision, 'deny', `mutBlock must deny (${flag}): ${mutBlock.stdout}`);
    assert.match(mutBlock.json?.reason || '', /Command matched denylist:/, `mutBlock must reach command-echo site (${flag})`);
    HookAuthorityR3Dsl.assertRedactedDenyOutput(mutBlock, secret, `validate-mutations BLOCK_PATTERN (${flag})`);

    assert.equal(mutHttp.json?.decision, 'deny', `mutHttp must deny (${flag}): ${mutHttp.stdout}`);
    assert.match(mutHttp.json?.reason || '', /Command matched denylist:/, `mutHttp must reach HTTP_MUT site (${flag})`);
    HookAuthorityR3Dsl.assertRedactedDenyOutput(mutHttp, secret, `validate-mutations HTTP_MUT (${flag})`);

    assert.equal(revBlock.code, 2, `revBlock must deny rc=2 (${flag})`);
    assert.match(revBlock.stderr, /Command matched a mutation pattern:/, `revBlock must reach BLOCK_PATTERN site (${flag})`);
    HookAuthorityR3Dsl.assertRedactedDenyOutput(revBlock, secret, `validate-reviewer-bash BLOCK_PATTERN (${flag})`);

    assert.equal(revHttp.code, 2, `revHttp must deny rc=2 (${flag})`);
    assert.match(revHttp.stderr, /Mutating HTTP requests are not permitted:/, `revHttp must reach HTTP_MUT site (${flag})`);
    HookAuthorityR3Dsl.assertRedactedDenyOutput(revHttp, secret, `validate-reviewer-bash HTTP_MUT (${flag})`);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 3 Bash Hook Parity & Redaction)
// =============================================================================
describe('R3-CRIT-1: Reviewer wrapper flag bypass (env -i git commit)', () => {
  it('Given env -i git commit -m x, When evaluated by validate-reviewer-bash.sh, Then exits 2 (deny)', async () => {
    await HookAuthorityR3Dsl.assertReviewerDenied('env -i git commit -m x');
  });
});

describe('R3-HIGH-3: JSON Authorization Bearer & multi-word X-Api-Key redaction across all 4 echo sites', () => {
  const r3CredentialVectors = [
    {
      flag: '-d \'{"Authorization":"Bearer s3cr3t"}\'',
      secret: 's3cr3t',
      blockCmd: 'git commit -m ok -d \'{"Authorization":"Bearer s3cr3t"}\' --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST -d \'{"Authorization":"Bearer s3cr3t"}\' --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-d \'{"X-Api-Key":"prefix ksec"}\'',
      secret: 'ksec',
      blockCmd: 'git commit -m ok -d \'{"X-Api-Key":"prefix ksec"}\' --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST -d \'{"X-Api-Key":"prefix ksec"}\' --user-agent MyAgent --url https://example.com/ok',
    },
  ];

  for (const vec of r3CredentialVectors) {
    it(`Given ${vec.flag} alongside --user-agent MyAgent and --url https://example.com/ok, When denied across all 4 echo sites, Then secret is redacted and benign flags stay intact`, async () => {
      await HookAuthorityR3Dsl.assertCredentialRedactedAcrossAllFourSites(vec);
    });
  }
});

describe('R3-HIGH-7: Operational xargs bypass denied by both bash hooks', () => {
  it('Given echo "delete pod foo" | xargs kubectl, When evaluated by validate-mutations.sh and validate-reviewer-bash.sh, Then both deny it', async () => {
    await HookAuthorityR3Dsl.assertDeniedByBothHooks('echo "delete pod foo" | xargs kubectl');
  });
});

describe('R3-MED-1: Large command (>64KB --normalize stdout) allowed without pipe truncation', () => {
  it('Given echo with 33000 chars, When evaluated by both bash hooks, Then both allow it without failing closed', async () => {
    await HookAuthorityR3Dsl.assertAllowedByBothHooks(`echo ${'a'.repeat(33000)}`);
  });
});

describe('R3-MED-2 & R3-MED-3: Reviewer parity gaps (.git cd/tee, ! negation, helm flags, $HOME cred read)', () => {
  const reviewerDenied = [
    'cd /repo/.git && echo x >> config',
    'cd .git && echo x | tee config',
    '! git push origin feature',
    'helm --namespace foo upgrade rel chart',
    'cat $HOME/.ssh/id_rsa',
  ];

  for (const cmd of reviewerDenied) {
    it(`Given reviewer bypass/cred read ${cmd}, When evaluated by validate-reviewer-bash.sh, Then exits 2 (deny)`, async () => {
      await HookAuthorityR3Dsl.assertReviewerDenied(cmd);
    });
  }
});

describe('R3-MED-6: validate-mutations.sh --flatten-newlines + /dev/null allow and ~ cred read deny', () => {
  it('Given git log\\n2>/dev/null, When evaluated by validate-mutations.sh (explorer), Then decision is allow', async () => {
    await HookAuthorityR3Dsl.assertMutationsOutcome('git log\n2>/dev/null', 'allow');
  });

  it('Given cat ~/.ssh/id_rsa, When evaluated by validate-mutations.sh (explorer), Then decision is deny', async () => {
    await HookAuthorityR3Dsl.assertMutationsOutcome('cat ~/.ssh/id_rsa', 'deny');
  });
});
