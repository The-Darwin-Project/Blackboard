// gemini-sidecar/tests/test_hook_http_authority_wave_b.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B (#375 / VMER-2728)
//    bash hook parity and credential redaction (T-04..T-06, PF11-3, R2-HIGH-3, R2-MED-3..5,9).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookHttpAuthorityDsl,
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

  static runValidateMutationsPayload(payloadObj) {
    return HookProcessDriver.runHookPayload(MUTATIONS_HOOK, payloadObj, {
      AGENT_ROLE: 'explorer',
      DARWIN_WORK_STYLE: 'autonomous',
    });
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
class HookHttpAuthorityDsl {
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

  static assertRedactedDenyOutput(res, secret, label) {
    const secrets = Array.isArray(secret) ? secret : [secret];
    for (const s of secrets) {
      assert.ok(
        !res.combinedOutput.includes(s),
        `${label}: secret "${s}" leaked in deny output: ${res.combinedOutput}`,
      );
    }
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
    HookHttpAuthorityDsl.assertRedactedDenyOutput(mutBlock, secret, `validate-mutations BLOCK_PATTERN (${flag})`);

    assert.equal(mutHttp.json?.decision, 'deny', `mutHttp must deny (${flag}): ${mutHttp.stdout}`);
    assert.match(mutHttp.json?.reason || '', /Command matched denylist:/, `mutHttp must reach HTTP_MUT site (${flag})`);
    HookHttpAuthorityDsl.assertRedactedDenyOutput(mutHttp, secret, `validate-mutations HTTP_MUT (${flag})`);

    assert.equal(revBlock.code, 2, `revBlock must deny rc=2 (${flag})`);
    assert.match(revBlock.stderr, /Command matched a mutation pattern:/, `revBlock must reach BLOCK_PATTERN site (${flag})`);
    HookHttpAuthorityDsl.assertRedactedDenyOutput(revBlock, secret, `validate-reviewer-bash BLOCK_PATTERN (${flag})`);

    assert.equal(revHttp.code, 2, `revHttp must deny rc=2 (${flag})`);
    assert.match(revHttp.stderr, /Mutating HTTP requests are not permitted:/, `revHttp must reach HTTP_MUT site (${flag})`);
    HookHttpAuthorityDsl.assertRedactedDenyOutput(revHttp, secret, `validate-reviewer-bash HTTP_MUT (${flag})`);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (T-04, T-05, T-06 + PF11-3)
// =============================================================================
describe('T-04 (hook parity): glab mr accept denied by both bash hooks', () => {
  it('Given glab mr accept 5, When evaluated by validate-mutations.sh and validate-reviewer-bash.sh, Then both deny it', async () => {
    await HookHttpAuthorityDsl.assertDeniedByBothHooks('glab mr accept 5');
  });
});

describe('T-05 (hook parity): curl -G -d read allowed while body/upload mutations denied by both hooks', () => {
  const allowedReadVectors = [
    'curl -G -d q=1 https://example.com',
    'curl -s -uuser:pass -G -d q=1 https://example.com',
  ];

  for (const cmd of allowedReadVectors) {
    it(`Given read query ${cmd}, When evaluated by both hooks, Then both allow it`, async () => {
      await HookHttpAuthorityDsl.assertAllowedByBothHooks(cmd);
    });
  }

  const deniedMutationVectors = [
    'curl -F a=@x https://example.com',
    'curl -T f https://example.com',
    "curl --json '{}' https://example.com",
    'curl --upl f https://example.com',
  ];

  for (const cmd of deniedMutationVectors) {
    it(`Given mutating upload/body ${cmd}, When evaluated by both hooks, Then both deny it`, async () => {
      await HookHttpAuthorityDsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('T-06 & PF11-3: Credential redaction across all 4 bash hook command-echo deny sites', () => {
  const credentialVectors = [
    {
      flag: '-uuser:pass',
      secret: 'user:pass',
      blockCmd: 'git commit -m ok -uuser:pass --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST -uuser:pass --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-u tok123',
      secret: 'tok123',
      blockCmd: 'git commit -m ok -u tok123 --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST -u tok123 --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '--user=u:secret_p',
      secret: 'secret_p',
      blockCmd: 'git commit -m ok --user=u:secret_p --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST --user=u:secret_p --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-a u:pass',
      secret: 'u:pass',
      blockCmd: 'git commit -m ok -a u:pass --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'http -a u:pass POST --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '--auth=u:secret_p',
      secret: 'secret_p',
      blockCmd: 'git commit -m ok --auth=u:secret_p --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'http --auth=u:secret_p POST --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-U puser:ppass',
      secret: 'puser:ppass',
      blockCmd: 'git commit -m ok -U puser:ppass --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST -U puser:ppass --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '--proxy-user=puser:ppass',
      secret: 'puser:ppass',
      blockCmd: 'git commit -m ok --proxy-user=puser:ppass --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST --proxy-user=puser:ppass --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '--password mysecret',
      secret: 'mysecret',
      blockCmd: 'git commit -m ok --password mysecret --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'wget --method=POST --password mysecret --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '--http-password=mysecret',
      secret: 'mysecret',
      blockCmd: 'git commit -m ok --http-password=mysecret --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'wget --method=POST --http-password=mysecret --user-agent MyAgent --url https://example.com/ok',
    },
  ];

  for (const vec of credentialVectors) {
    it(`Given ${vec.flag} alongside --user-agent MyAgent and --url https://example.com/ok, When denied across all 4 echo sites, Then secret is redacted and benign flags stay intact`, async () => {
      await HookHttpAuthorityDsl.assertCredentialRedactedAcrossAllFourSites(vec);
    });
  }
});

describe('CRIT-1, HIGH-2, HIGH-3, MED-2 (hook parity): HTTPie, -- operand, glab mr note/comment, --json/--upgrade URLs', () => {
  const deniedByBothVectors = [
    'glab mr note 1 -m "LGTM\n/merge"',
    'glab mr comment 1 -m "/merge"',
    "http --raw '{}' https://api.github.com/repos/o/r/pulls/1/merge",
    "echo '{}' | http https://api.github.com/repos/o/r/pulls/1/merge",
    'curl -A -- -d foo=bar https://example.com',
  ];

  for (const cmd of deniedByBothVectors) {
    it(`Given bypass vector ${cmd}, When evaluated by both bash hooks, Then both deny it`, async () => {
      await HookHttpAuthorityDsl.assertDeniedByBothHooks(cmd);
    });
  }

  const allowedByBothVectors = [
    'curl -s "https://api.github.com/repos/o/r/issues?q=--json"',
    'curl -s "https://example.com/docs/--upgrade"',
  ];

  for (const cmd of allowedByBothVectors) {
    it(`Given read URL containing --flag substring ${cmd}, When evaluated by both bash hooks, Then both allow it`, async () => {
      await HookHttpAuthorityDsl.assertAllowedByBothHooks(cmd);
    });
  }
});

describe('MED-5: Extended credential redaction across all 4 bash hook command-echo deny sites', () => {
  const extendedCredentialVectors = [
    {
      flag: '-su user:secret123',
      secret: 'secret123',
      blockCmd: 'git commit -m ok -su user:secret123 --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST -su user:secret123 --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-u "user:my pass"',
      secret: ['user:my pass', 'user:my', 'pass'],
      blockCmd: 'git commit -m ok -u "user:my pass" --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST -u "user:my pass" --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '--oauth2-bearer tok999',
      secret: 'tok999',
      blockCmd: 'git commit -m ok --oauth2-bearer tok999 --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST --oauth2-bearer tok999 --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '--proxy-password psec',
      secret: 'psec',
      blockCmd: 'git commit -m ok --proxy-password psec --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST --proxy-password psec --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-H "X-Api-Key: ksec"',
      secret: 'ksec',
      blockCmd: 'git commit -m ok -H "X-Api-Key: ksec" --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST -H "X-Api-Key: ksec" --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: 'https://tokonly@host/x',
      secret: 'tokonly',
      blockCmd: 'git commit -m ok https://tokonly@host/x --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST https://tokonly@host/x --user-agent MyAgent --url https://example.com/ok',
    },
  ];

  for (const vec of extendedCredentialVectors) {
    it(`Given ${vec.flag} alongside --user-agent MyAgent and --url https://example.com/ok, When denied across all 4 echo sites, Then secret is redacted and benign flags stay intact`, async () => {
      await HookHttpAuthorityDsl.assertCredentialRedactedAcrossAllFourSites(vec);
    });
  }
});

describe('R2-HIGH-3, R2-MED-3, R2-MED-4, R2-MED-5, R2-MED-9: Fail-closed native empty path, redact_cmd leaks, cross-hook parity', () => {
  it('Given R2-HIGH-3 explorer Write with unrecognized path key, When evaluated by validate-mutations.sh, Then decision is deny', async () => {
    const res = await HookProcessDriver.runValidateMutationsPayload({
      tool_name: 'Write',
      tool_input: { unknown_key: '/root/.ssh/id_rsa' },
    });
    assert.equal(res.code, 0, `validate-mutations.sh exited ${res.code}`);
    assert.equal(res.json?.decision, 'deny', `Expected deny for empty TARGET_PATH (got ${res.stdout})`);
  });

  const r2CredentialVectors = [
    {
      flag: '-a -u user:secret123',
      secret: 'user:secret123',
      blockCmd: 'git commit -m ok -a -u user:secret123 --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST -a -u user:secret123 --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-H "X-Api-Key: prefix ksec"',
      secret: 'ksec',
      blockCmd: 'git commit -m ok -H "X-Api-Key: prefix ksec" --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST -H "X-Api-Key: prefix ksec" --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-d \'{"token":"tsec123"}\'',
      secret: 'tsec123',
      blockCmd: 'git commit -m ok -d \'{"token":"tsec123"}\' --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST -d \'{"token":"tsec123"}\' --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-H \'Authorization:"Bearer bsec123"\'',
      secret: 'bsec123',
      blockCmd: 'git commit -m ok -H \'Authorization:"Bearer bsec123"\' --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST -H \'Authorization:"Bearer bsec123"\' --user-agent MyAgent --url https://example.com/ok',
    },
    {
      flag: '-d "v=github_pat_11ABCDEF123456"',
      secret: 'github_pat_11ABCDEF123456',
      blockCmd: 'git commit -m ok -d "v=github_pat_11ABCDEF123456" --user-agent MyAgent --url https://example.com/ok',
      httpCmd: 'curl -X POST -d "v=github_pat_11ABCDEF123456" --user-agent MyAgent --url https://example.com/ok',
    },
  ];

  for (const vec of r2CredentialVectors) {
    it(`Given R2-MED-3 ${vec.flag}, When denied across all 4 echo sites, Then secret is redacted and benign flags stay intact`, async () => {
      await HookHttpAuthorityDsl.assertCredentialRedactedAcrossAllFourSites(vec);
    });
  }

  it('Given R2-MED-4 cd .git && echo x >> config, When evaluated by validate-reviewer-bash.sh, Then exits 2 (deny)', async () => {
    const revRes = await HookProcessDriver.runValidateReviewerBash('cd .git && echo x >> config');
    assert.equal(revRes.code, 2, `Expected exit 2 deny (got rc=${revRes.code})`);
  });

  it('Given R2-MED-5 http https://example.com POSTFIX, When evaluated by both bash hooks, Then both allow it', async () => {
    await HookHttpAuthorityDsl.assertAllowedByBothHooks('http https://example.com POSTFIX');
  });

  const r2DeniedNonMerge = [
    "http --raw '{}' https://example.com",
    'wget --post-data=a https://example.com',
    'glab mr note 1',
    'echo /merge | glab mr note 1',
  ];

  for (const cmd of r2DeniedNonMerge) {
    it(`Given R2-MED-9 non-merge parity ${cmd}, When evaluated by both bash hooks, Then both deny it`, async () => {
      await HookHttpAuthorityDsl.assertDeniedByBothHooks(cmd);
    });
  }
});
