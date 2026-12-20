// gemini-sidecar/tests/test_merge_guard_wave_b_r16_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 16
//    codereview remediation (#375 / VMER-2728: R16-HIGH-1..5, R16-HIGH-9, R16-MED-2, R16-LOW-4).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: Round16FixesDsl,
//    Layer 3: MergeGuardR16Driver, Layer 4: SUT (merge-guard.js).

'use strict';

const { describe, it, after } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

// =============================================================================
// Layer 4: SUT Target
// =============================================================================
const SIDECAR_DIR = path.resolve(__dirname, '..');
const MERGE_GUARD_PATH = path.join(SIDECAR_DIR, 'hooks', 'merge-guard.js');
const mg = require('../hooks/merge-guard.js');

const TILDE = '~';

const cwdRoot = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'wave-b-r16-cwd-')));
after(() => fs.rmSync(cwdRoot, { recursive: true, force: true }));

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class MergeGuardR16Driver {
  static evaluateShell(cmd) {
    return mg.shellNeedsGuard(cmd);
  }

  static evaluateReadOnlyHttpMutation(cmd) {
    return mg.hasReadOnlyHttpMutation(cmd);
  }

  static redact(cmd) {
    return mg.redactCmd(cmd);
  }

  static redactTimedInChild(cmd, timeoutMs = 2500) {
    const script = [
      'const mg = require(process.argv[1]);',
      'const t0 = Date.now();',
      'const out = mg.redactCmd(process.argv[2]);',
      'process.stdout.write(JSON.stringify({ elapsed: Date.now() - t0, out }));',
    ].join('');
    return cp.spawnSync(process.execPath, ['-e', script, MERGE_GUARD_PATH, cmd], {
      encoding: 'utf8',
      timeout: timeoutMs,
    });
  }

  static runNormalizeCli(cmd, { homeDir = cwdRoot, cwd = cwdRoot, pwdEnv = cwd } = {}) {
    const res = cp.spawnSync(process.execPath, [MERGE_GUARD_PATH, '--normalize'], {
      input: cmd,
      encoding: 'utf8',
      cwd,
      env: { ...process.env, HOME: homeDir, PWD: pwdEnv },
    });
    const parts = (res.stdout || '').split('\0');
    return { status: res.status, tag: parts[0], stripped: parts[1] || '', norm: parts[2] || '', mut: parts[3] || '' };
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class Round16FixesDsl {
  static assertShellGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR16Driver.evaluateShell(cmd),
      expected,
      `Expected shellNeedsGuard(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertReadOnlyHttpGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR16Driver.evaluateReadOnlyHttpMutation(cmd),
      expected,
      `Expected hasReadOnlyHttpMutation(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertBothShellAndReadOnlyGuarded(cmd, expected = true) {
    Round16FixesDsl.assertShellGuarded(cmd, expected);
    Round16FixesDsl.assertReadOnlyHttpGuarded(cmd, expected);
  }

  static assertRedacted(cmd, secrets, preservedTokens = []) {
    const out = MergeGuardR16Driver.redact(cmd);
    assert.ok(out.includes('<redacted>'), `Expected <redacted> in output for ${JSON.stringify(cmd)}, got: ${out}`);
    for (const secret of secrets) {
      assert.ok(!out.includes(secret), `Expected redactCmd to hide "${secret}", got: ${out}`);
    }
    for (const tok of preservedTokens) {
      assert.ok(out.includes(tok), `Expected redactCmd to preserve "${tok}", got: ${out}`);
    }
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 16 Findings)
// =============================================================================
describe('R16-HIGH-1 & R16-LOW-4: script double -c/--command and -E/--echo handling', () => {
  const cases = [
    'script -c "echo ok" -c "git merge main" /dev/null',
    'script -c "echo ok" -c "glab api -X POST projects/1/merge_requests/1/merge" /dev/null',
    'script -E always -c "git merge main" /dev/null',
    'script -E -c "echo ok" -c "gh api -X PUT repos/o/r/pulls/1/merge" /dev/null',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round16FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R16-HIGH-2: su/runuser leading +user treated as positional <user> operand', () => {
  const cases = [
    'su -s /usr/bin/git +user merge main',
    'runuser -s /usr/bin/git +user merge main',
    'echo "git merge main" | su +user',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round16FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it("Given su +x -c 'git status' (keep-green), When evaluated, Then both return false", () => {
    Round16FixesDsl.assertBothShellAndReadOnlyGuarded("su +x -c 'git status'", false);
  });
});

describe('R16-HIGH-3 & R16-HIGH-4: redactCmd single-quote concat and escClosed/delimiter tails', () => {
  const redactionCases = [
    { cmd: 'curl -d \'{"token": "\'s3cr3t\' https://x.test', secrets: ['s3cr3t'], keep: ['https://x.test'] },
    { cmd: 'curl -d \'{"token": "foo\\\\\'s3cr3t\' https://x.test', secrets: ['s3cr3t'], keep: ['https://x.test'] },
    { cmd: 'MY_TOKEN=\\"foo\\"",s3cr3t', secrets: ['s3cr3t'], keep: ['MY_TOKEN='] },
    { cmd: 'MY_TOKEN=\\"foo\\",s3cr3t', secrets: ['s3cr3t'], keep: ['MY_TOKEN='] },
    { cmd: 'MY_TOKEN="foo",s3cr3t', secrets: ['s3cr3t'], keep: ['MY_TOKEN='] },
    { cmd: "MY_TOKEN='foo',s3cr3t", secrets: ['s3cr3t'], keep: ['MY_TOKEN='] },
    { cmd: 'curl -d "{\\"token\\": \\"foo\\"\\\\,s3cr3t\\"" https://x.test', secrets: ['s3cr3t'], keep: ['https://x.test'] },
  ];

  for (const tc of redactionCases) {
    it(`Given ${JSON.stringify(tc.cmd)}, When redacted, Then hides s3cr3t and preserves safe tokens`, () => {
      Round16FixesDsl.assertRedacted(tc.cmd, tc.secrets, tc.keep);
    });
  }

  const redosCases = [
    'curl -d \'{"token": "' + '\\'.repeat(1000) + '\'s3cr3t\' https://x.test',
    'MY_TOKEN=\\"' + 'a'.repeat(4000) + '\\"",s3cr3t',
    'curl -d "{\\"token\\": \\"' + '\\"'.repeat(1000) + '\\\\,s3cr3t\\"" https://x.test',
  ];

  for (const [idx, cmd] of redosCases.entries()) {
    it(`Given R16 redactCmd ReDoS variant #${idx + 1}, When run in child, Then finishes in < 200ms`, () => {
      const res = MergeGuardR16Driver.redactTimedInChild(cmd, 2000);
      assert.equal(res.status, 0, `Expected child exit 0, got status=${res.status}, signal=${res.signal}`);
      const parsed = JSON.parse(res.stdout);
      assert.ok(parsed.elapsed < 200, `Expected redactCmd elapsed < 200ms, took ${parsed.elapsed}ms`);
    });
  }
});

describe('R16-HIGH-5, R16-HIGH-9 & R16-MED-2: canonicalizePaths scoped env -C, KEY=seg/../x, and a/../.$(...)', () => {
  const scopedEnvChdirCases = [
    'env -C /tmp true && cat sub/../.claude/settings.json',
    'echo env -C && cat sub/../.claude/settings.json',
  ];

  for (const cmd of scopedEnvChdirCases) {
    it(`Given ${cmd}, When normalized with cwd=homeDir, Then collapses sub/../.claude cleanly`, () => {
      const res = MergeGuardR16Driver.runNormalizeCli(cmd, { homeDir: cwdRoot, cwd: cwdRoot });
      assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
      assert.ok(
        res.stripped.includes(`${cwdRoot}/.claude/settings.json`),
        `Expected sub/../.claude collapsed to ${cwdRoot}/.claude/settings.json, got: ${res.stripped}`,
      );
    });
  }

  it(`Given env -C /tmp cat ${TILDE}+/../.c*, When normalized, Then still preserves /../.c*`, () => {
    const res = MergeGuardR16Driver.runNormalizeCli(`env -C /tmp cat ${TILDE}+/../.c*`, {
      homeDir: cwdRoot,
      cwd: cwdRoot,
    });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      res.stripped.includes('/../.c*') && !res.stripped.includes(`${path.posix.dirname(cwdRoot)}/.c*`),
      `Expected ${TILDE}+/../.c* preserved, got: ${res.stripped}`,
    );
  });

  it('Given dd if=a/../b of=c/../d, When normalized, Then preserves if= and of= prefixes', () => {
    const res = MergeGuardR16Driver.runNormalizeCli('dd if=a/../b of=c/../d', {
      homeDir: cwdRoot,
      cwd: cwdRoot,
    });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      res.stripped.includes(`if=${cwdRoot}/b`) && res.stripped.includes(`of=${cwdRoot}/d`),
      `Expected if=/of= prefixes preserved, got: ${res.stripped}`,
    );
  });

  it('Given cat a/../.$(echo claude)/settings.json at cwd=homeDir, When normalized, Then resolves a/.. to homeDir prefix', () => {
    const res = MergeGuardR16Driver.runNormalizeCli('cat a/../.$(echo claude)/settings.json', {
      homeDir: cwdRoot,
      cwd: cwdRoot,
    });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      res.stripped.includes(`${cwdRoot}/.$(echo claude)/settings.json`),
      `Expected resolved prefix ${cwdRoot}/.$(echo claude)/settings.json, got: ${res.stripped}`,
    );
  });
});
