// gemini-sidecar/tests/test_hook_http_authority_wave_b_r4.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 4
//    bash hook parity, credential redaction, and NUL-byte rejection (#375 / VMER-2728:
//    R4-CRIT-3, R4-CRIT-4, R4-CRIT-6, R4-HIGH-1, R4-HIGH-6, R4-MED-1, R4-MED-4, R4-MED-7).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookAuthorityR4Dsl,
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

  static runValidateMutations(command, extraEnv = {}) {
    return HookProcessDriver.runHook(MUTATIONS_HOOK, command, {
      AGENT_ROLE: 'explorer',
      DARWIN_WORK_STYLE: 'autonomous',
      ...extraEnv,
    });
  }

  static runValidateMutationsPayload(payloadObj, extraEnv = {}) {
    return HookProcessDriver.runHookPayload(MUTATIONS_HOOK, payloadObj, {
      AGENT_ROLE: 'explorer',
      DARWIN_WORK_STYLE: 'autonomous',
      ...extraEnv,
    });
  }

  static runValidateReviewerBash(command) {
    return HookProcessDriver.runHook(REVIEWER_HOOK, command);
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class HookAuthorityR4Dsl {
  static async assertReviewerDenied(command) {
    const revRes = await HookProcessDriver.runValidateReviewerBash(command);
    assert.equal(
      revRes.code,
      2,
      `Expected validate-reviewer-bash.sh exit 2 deny for: ${command} (got rc=${revRes.code}, stderr=${revRes.stderr})`,
    );
    assert.ok(revRes.stderr.trim().length > 0, `Expected non-empty deny stderr for: ${command}`);
  }

  static async assertMutationsDenied(command, extraEnv = {}) {
    const mutRes = await HookProcessDriver.runValidateMutations(command, extraEnv);
    assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code}`);
    assert.equal(
      mutRes.json?.decision,
      'deny',
      `Expected validate-mutations.sh deny for: ${JSON.stringify(command)} (got ${mutRes.stdout})`,
    );
    assert.ok(
      typeof mutRes.json?.reason === 'string' && mutRes.json.reason.trim().length > 0,
      'Expected non-empty deny reason from validate-mutations.sh',
    );
    return mutRes;
  }

  static async assertMutationsPayloadDenied(payloadObj, extraEnv = {}) {
    const mutRes = await HookProcessDriver.runValidateMutationsPayload(payloadObj, extraEnv);
    assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code}`);
    assert.equal(
      mutRes.json?.decision,
      'deny',
      `Expected validate-mutations.sh deny for payload (got ${mutRes.stdout})`,
    );
    assert.ok(
      typeof mutRes.json?.reason === 'string' && mutRes.json.reason.trim().length > 0,
      'Expected non-empty deny reason from validate-mutations.sh',
    );
    return mutRes;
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

  static async assertSecretRedactedByBothHooks({ flag, secret, cmd }) {
    const [mutRes, revRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(cmd),
      HookProcessDriver.runValidateReviewerBash(cmd),
    ]);

    assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code}`);
    assert.equal(mutRes.json?.decision, 'deny', `mutRes must deny (${flag}): ${mutRes.stdout}`);
    assert.ok(
      typeof mutRes.json?.reason === 'string' && mutRes.json.reason.trim().length > 0,
      `mutRes must provide non-empty reason (${flag})`,
    );
    HookAuthorityR4Dsl.assertRedactedDenyOutput(mutRes, secret, `validate-mutations (${flag})`);

    assert.equal(revRes.code, 2, `revRes must deny rc=2 (${flag}, got rc=${revRes.code})`);
    assert.ok(revRes.stderr.trim().length > 0, `revRes must provide non-empty stderr (${flag})`);
    HookAuthorityR4Dsl.assertRedactedDenyOutput(revRes, secret, `validate-reviewer-bash (${flag})`);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 4 Bash Hook Parity, Redaction & NUL Guard)
// =============================================================================
describe('R4-CRIT-3: Reviewer env -S split-token HTTP bypass', () => {
  it('Given env -S \'curl -X\' POST https://x.com, When evaluated by validate-reviewer-bash.sh, Then exits 2 (deny)', async () => {
    await HookAuthorityR4Dsl.assertReviewerDenied("env -S 'curl -X' POST https://x.com");
  });
});

describe('R4-CRIT-4, R4-CRIT-6, R4-HIGH-1: Reviewer STATEMENT_ANCHOR, WRAPPERS, coproc, and git -c overrides', () => {
  const reviewerDenied = [
    'env FOO=bar git commit -m x',
    'if git push origin main; then true; fi',
    'case a in a) git commit -m x;; esac',
    'flock /tmp/lock --command "git commit -m x"',
    'env --split-string="git commit -m x"',
    'setsid git commit -m x',
    'bash -c "git commit -m x"',
    'coproc git commit -m x',
    'git -c remote.origin.push=HEAD:main push',
    'git -c diff.external=/tmp/evil diff',
  ];

  for (const cmd of reviewerDenied) {
    it(`Given reviewer bypass ${cmd}, When evaluated by validate-reviewer-bash.sh, Then exits 2 (deny)`, async () => {
      await HookAuthorityR4Dsl.assertReviewerDenied(cmd);
    });
  }
});

describe('R4-HIGH-6: redact_cmd escaped JSON, generalized token headers, Cookie, and -u -secret', () => {
  const redactionVectors = [
    {
      flag: '-d \'{\\"Authorization\\":\\"Bearer s3cr3t\\"}\'',
      secret: 's3cr3t',
      cmd: 'curl -X POST -d \'{\\"Authorization\\":\\"Bearer s3cr3t\\"}\' --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-H "X-Gitlab-Token: Bearer s3cr3t"',
      secret: 's3cr3t',
      cmd: 'curl -X POST -H "X-Gitlab-Token: Bearer s3cr3t" --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-H "Cookie: session=s3cr3t"',
      secret: 's3cr3t',
      cmd: 'curl -X POST -H "Cookie: session=s3cr3t" --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-u -s3cr3t',
      secret: 's3cr3t',
      cmd: 'curl -X POST -u -s3cr3t --user-agent MyAgent --url https://example.com/ok',
    },
  ];

  for (const vec of redactionVectors) {
    it(`Given ${vec.flag} alongside --user-agent MyAgent and --url https://example.com/ok, When denied by both hooks, Then secret is redacted and benign flags stay intact`, async () => {
      await HookAuthorityR4Dsl.assertSecretRedactedByBothHooks(vec);
    });
  }
});

describe('R4-MED-1, R4-MED-4, R4-MED-7: Config env reviewer parity, explorer BLOCK_PATTERN parity, and NUL-byte fail-closed', () => {
  const reviewerEnvDenied = [
    'HTTPIE_CONFIG_DIR=/tmp http https://example.com',
    'readonly CURL_HOME=/tmp; curl https://example.com',
  ];

  for (const cmd of reviewerEnvDenied) {
    it(`Given config env override ${cmd}, When evaluated by validate-reviewer-bash.sh, Then exits 2 (deny)`, async () => {
      await HookAuthorityR4Dsl.assertReviewerDenied(cmd);
    });
  }

  const explorerParityDenied = [
    { cmd: 'npm publish', pattern: /Command matched denylist:/ },
    { cmd: 'git commit -m ok', pattern: /Command matched denylist:/ },
  ];

  for (const { cmd, pattern } of explorerParityDenied) {
    it(`Given explorer parity gap ${cmd}, When evaluated by validate-mutations.sh (explorer), Then decision is deny`, async () => {
      const mutRes = await HookAuthorityR4Dsl.assertMutationsDenied(cmd);
      if (pattern) assert.match(mutRes.json.reason, pattern);
    });
  }

  it('Given NUL byte inside curl PUT merge URL, When evaluated by validate-mutations.sh (developer, autonomous), Then decision is deny', async () => {
    await HookAuthorityR4Dsl.assertMutationsPayloadDenied(
      {
        tool_name: 'Bash',
        tool_input: { command: 'curl -X PUT https://api.github.com/repos/o/r/pulls/1/mer\u0000ge' },
      },
      { AGENT_ROLE: 'developer', DARWIN_WORK_STYLE: 'autonomous' },
    );
  });
});
