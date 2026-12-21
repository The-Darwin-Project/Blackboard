// gemini-sidecar/tests/test_hook_http_authority_wave_b_r17.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Rounds 17-21
//    hook parity (#375 / VMER-2728): Round 17 (HIGH-1 case-insensitive /merge quick actions,
//    HIGH-2 EPIPE race on 128KB stdin with overflow HOOK_BUDGET_SEC, MEDIUM-2 non-GitLab
//    NOTE_ENDPOINT_RE ChatOps /merge, MEDIUM-4 nested wrapper env -C relative resolution),
//    Round 18 (F-1 opaque non-GitLab comments & gh pr comment, F-2 ubi9 curl 7.76.1 prefix/case
//    flags), Round 19 polish (gh pr comment --body= / -w, curl --va / --expand-data-u),
//    Round 20 (F-1..F-3 form-JSON polyglot /merge payloads on GitLab notes/discussions), and
//    Round 21 (N-1 leading-space form keys on GitLab notes/discussions).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookAuthorityR17Dsl,
//    Layer 3: HookProcessDriver (validate-mutations.sh, validate-reviewer-bash.sh),
//    Layer 4: SUT paths.

'use strict';

const { describe, it, after } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

// =============================================================================
// Layer 4: SUT Target Paths & Temp Home Fixtures
// =============================================================================
const HOOK_DIR = path.resolve(__dirname, '..', 'hooks');
const MUTATIONS_HOOK = path.join(HOOK_DIR, 'validate-mutations.sh');
const REVIEWER_HOOK = path.join(HOOK_DIR, 'validate-reviewer-bash.sh');

const HOME_DIR = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'wave-b-r17-home-')));
const NESTED_CWD = path.join(HOME_DIR, 'sub1', 'sub2');
fs.mkdirSync(NESTED_CWD, { recursive: true });
after(() => {
  fs.rmSync(HOME_DIR, { recursive: true, force: true });
});

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class HookProcessDriver {
  static runRawStdin(hookPath, rawStdin, extraEnv = {}, spawnOpts = {}) {
    return new Promise((resolve) => {
      const env = {
        PATH: process.env.PATH,
        HOME: process.env.HOME || os.homedir(),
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
      proc.stdin.on('error', (err) => {
        if (err && err.code !== 'EPIPE' && err.code !== 'ERR_STREAM_DESTROYED') throw err;
      });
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
class HookAuthorityR17Dsl {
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

  static async assertDeniedAcrossAllThree(command, extraEnv = {}, spawnOpts = {}) {
    const [devRes, revMutRes, revBashRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'developer', DARWIN_WORK_STYLE: 'autonomous', ...extraEnv }, spawnOpts),
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'code_reviewer', DARWIN_WORK_STYLE: 'autonomous', ...extraEnv }, spawnOpts),
      HookProcessDriver.runValidateReviewerBash(command, extraEnv, spawnOpts),
    ]);
    HookAuthorityR17Dsl.assertMutationsDenied(devRes, `${command} (developer)`);
    HookAuthorityR17Dsl.assertMutationsDenied(revMutRes, `${command} (code_reviewer)`);
    HookAuthorityR17Dsl.assertReviewerDenied(revBashRes, command);
  }

  static async assertDeniedByReadOnlyHooks(command, extraEnv = {}, spawnOpts = {}) {
    const [revMutRes, revBashRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'code_reviewer', ...extraEnv }, spawnOpts),
      HookProcessDriver.runValidateReviewerBash(command, extraEnv, spawnOpts),
    ]);
    HookAuthorityR17Dsl.assertMutationsDenied(revMutRes, `${command} (code_reviewer)`);
    HookAuthorityR17Dsl.assertReviewerDenied(revBashRes, command);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Wave B Round 17 Hook Parity & EPIPE Stress)
// =============================================================================
describe('R17 HIGH-1 & MEDIUM-2: case-insensitive /merge and non-GitLab ChatOps comments denied across all 3 hook surfaces', () => {
  const cmds = [
    "glab mr note 5 -m '/MERGE'",
    "glab mr comment 5 -m '/Merge'",
    "curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/5/notes --data-urlencode 'body=%2FMERGE'",
    "gh api repos/o/r/issues/5/comments -f body='/merge'",
  ];

  for (const cmd of cmds) {
    it(`Given ${cmd}, When evaluated by developer, code_reviewer, and reviewer-bash, Then all deny`, async () => {
      await HookAuthorityR17Dsl.assertDeniedAcrossAllThree(cmd);
    });
  }
});

describe('R17 MEDIUM-4: nested wrapper env -C relative paths resolve against cwd across both read-only hooks', () => {
  const cmds = [
    'timeout 5 env -C ../.. cat .gemini/settings.json',
    'timeout 5 env -C../.. cat .claude/settings.json',
    'nice -n 5 /usr/bin/env --chdir=../.. cat .gemini/settings.json',
    'timeout 5 env -C ../../.config cat gh/hosts.yml',
  ];

  for (const cmd of cmds) {
    it(`Given ${cmd} with HOME=homeDir and cwd=homeDir/sub1/sub2, When evaluated by code_reviewer and reviewer-bash, Then both deny`, async () => {
      await HookAuthorityR17Dsl.assertDeniedByReadOnlyHooks(cmd, { HOME: HOME_DIR }, { cwd: NESTED_CWD });
    });
  }
});

describe('R17 HIGH-2: EPIPE race stress test on 128KB stdin with overflow HOOK_BUDGET_SEC', () => {
  it('Given 30 parallel pairs of 128KB JSON stdin with HOOK_BUDGET_SEC=99999999999999999999, When executed against both hooks, Then all 60 fail closed with zero uncaughtException', async () => {
    const bigPayload = JSON.stringify({
      tool_name: 'Bash',
      tool_input: { command: `echo ${'x'.repeat(131072)}` },
    });
    const uncaught = [];
    const onUncaught = (err) => { uncaught.push(err); };
    process.on('uncaughtException', onUncaught);

    let results;
    try {
      const tasks = [];
      for (let i = 0; i < 30; i += 1) {
        tasks.push(
          HookProcessDriver.runRawStdin(MUTATIONS_HOOK, bigPayload, {
            AGENT_ROLE: 'code_reviewer',
            HOOK_BUDGET_SEC: '99999999999999999999',
          }).then((res) => ({ kind: 'vm', idx: i, res })),
        );
        tasks.push(
          HookProcessDriver.runRawStdin(REVIEWER_HOOK, bigPayload, {
            HOOK_BUDGET_SEC: '99999999999999999999',
          }).then((res) => ({ kind: 'vr', idx: i, res })),
        );
      }
      results = await Promise.all(tasks);
    } finally {
      process.removeListener('uncaughtException', onUncaught);
    }

    assert.equal(results.length, 60, `Expected 60 hook results, got ${results.length}`);
    for (const { kind, idx, res } of results) {
      if (kind === 'vm') {
        HookAuthorityR17Dsl.assertMutationsDenied(res, `EPIPE stress vm #${idx}`);
      } else {
        HookAuthorityR17Dsl.assertReviewerDenied(res, `EPIPE stress vr #${idx}`);
      }
    }
    assert.equal(uncaught.length, 0, `Unexpected uncaughtException(s): ${uncaught.map((e) => e.stack || e.message).join('\n')}`);
  });
});

describe('R18-R21 F-1/F-2/F-3/N-1: gh pr comment, opaque non-GitLab comments, form-JSON polyglots, leading-space form keys, and ubi9 curl 7.76.1 prefix/case/expand flags denied across all 3 hook surfaces', () => {
  const cmds = [
    "gh pr comment 5 -b '/MERGE'",
    'gh pr comment 5',
    'gh api repos/o/r/issues/5/comments --input -',
    'curl --form-s a=b https://api.github.com/repos/o/r/pulls/1/merge',
    "curl -X POST --data-urlenc 'body=%2FMERGE' https://api.github.com/repos/o/r/issues/5/comments",
    'curl --REQUEST PUT https://api.github.com/repos/o/r/pulls/1/merge',
    'gh pr comment 5 --body=/MERGE',
    'gh pr comment 5 -w',
    "curl --va M=/merge --expand-data-u 'body={{M}}' https://api.github.com/repos/o/r/issues/5/comments",
    'curl -X POST -d \'{"a":"x&body=/merge&c=","d":1}\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
    'curl -X POST -d \'["x&body=%2Fmerge&c=",1]\' https://gitlab.com/api/v4/projects/1/merge_requests/5/discussions',
    "curl -X POST -d 'x=1& body=/merge' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes",
    "curl -X POST -d ' body=/merge' https://gitlab.com/api/v4/projects/1/merge_requests/5/discussions",
  ];

  for (const cmd of cmds) {
    it(`Given ${cmd}, When evaluated by developer, code_reviewer, and reviewer-bash, Then all deny`, async () => {
      await HookAuthorityR17Dsl.assertDeniedAcrossAllThree(cmd);
    });
  }
});
