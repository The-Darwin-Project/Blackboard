// gemini-sidecar/tests/test_merge_guard_wave_b_r15_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 15
//    codereview remediation (#375 / VMER-2728: R15-CRIT-1, R15-HIGH-1..2, R15-HIGH-6,
//    R15-MED-2..3, R15-LOW-3, R15-LOW-7).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: Round15FixesDsl,
//    Layer 3: MergeGuardR15Driver, Layer 4: SUT (merge-guard.js).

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

const cwdRoot = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'wave-b-r15-cwd-')));
const cwdSub = path.join(cwdRoot, 'sub');
fs.mkdirSync(cwdSub, { recursive: true });
after(() => fs.rmSync(cwdRoot, { recursive: true, force: true }));

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class MergeGuardR15Driver {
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

  static runNormalizeCli(cmd, { homeDir = cwdRoot, cwd = cwdSub, pwdEnv = cwd } = {}) {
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
class Round15FixesDsl {
  static assertShellGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR15Driver.evaluateShell(cmd),
      expected,
      `Expected shellNeedsGuard(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertReadOnlyHttpGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR15Driver.evaluateReadOnlyHttpMutation(cmd),
      expected,
      `Expected hasReadOnlyHttpMutation(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertBothShellAndReadOnlyGuarded(cmd, expected = true) {
    Round15FixesDsl.assertShellGuarded(cmd, expected);
    Round15FixesDsl.assertReadOnlyHttpGuarded(cmd, expected);
  }

  static assertRedacted(cmd, secrets, preservedTokens = []) {
    const out = MergeGuardR15Driver.redact(cmd);
    for (const secret of secrets) {
      assert.ok(!out.includes(secret), `Expected redactCmd to hide "${secret}", got: ${out}`);
    }
    for (const tok of preservedTokens) {
      assert.ok(out.includes(tok), `Expected redactCmd to preserve "${tok}", got: ${out}`);
    }
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 15 Findings)
// =============================================================================
describe('R15-CRIT-1: su/runuser -s /usr/bin/git <user> post-user GNU getopt_long permutation', () => {
  const guardedBothCases = [
    'su -s /usr/bin/git root --command="alias.x=merge" x',
    'su -s /usr/bin/git root --co="alias.x=merge" x',
    'su -s /usr/bin/git root --se="alias.x=merge" x',
    'su -s /usr/bin/git root x --co="alias.x=merge"',
    'runuser -s /usr/bin/git root --command="alias.x=merge" x',
    'runuser -s /usr/bin/git root --co "alias.x=merge" x',
    'su -s /usr/bin/git root --command',
  ];

  for (const cmd of guardedBothCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round15FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given su -s /usr/bin/git root --command="foo" push origin main, When evaluated by shellNeedsGuard, Then returns true', () => {
    Round15FixesDsl.assertShellGuarded('su -s /usr/bin/git root --command="foo" push origin main', true);
  });

  const benignCases = [
    "su -s /bin/sh root -c 'git status'",
    "su -- - root -c 'git status'",
  ];

  for (const cmd of benignCases) {
    it(`Given benign ${cmd}, When evaluated, Then both return false (keep-green)`, () => {
      Round15FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, false);
    });
  }
});

describe('R15-HIGH-1 & R15-HIGH-2: redactCmd unclosed leading-quote JSON values and delimiter-after-quote tails', () => {
  const high1Cases = [
    { cmd: 'curl -d \'{"Authorization": "Bearer s3cr3t', secrets: ['s3cr3t'], keep: ['Authorization'] },
    { cmd: 'curl -d \'{"token": "s3cr3t', secrets: ['s3cr3t'], keep: ['token'] },
    { cmd: 'curl -X POST --data-raw \'{"password":"s3cr3t\' https://x.test', secrets: ['s3cr3t'], keep: ['https://x.test'] },
    { cmd: 'curl -d \'{"token": "foo", "secret": "s3cr3t', secrets: ['s3cr3t'], keep: ['token', 'secret'] },
    { cmd: 'curl -d "{\\"Authorization\\": \\"Bearer s3cr3t"', secrets: ['s3cr3t'], keep: ['Authorization'] },
  ];

  for (const tc of high1Cases) {
    it(`Given R15-HIGH-1 ${JSON.stringify(tc.cmd)}, When redacted, Then hides secret and preserves context`, () => {
      Round15FixesDsl.assertRedacted(tc.cmd, tc.secrets, tc.keep);
    });
  }

  const high2Cases = [
    { cmd: 'MY_TOKEN=foo",s3cr3t', secrets: ['s3cr3t'], keep: ['MY_TOKEN='] },
    { cmd: 'MY_TOKEN=foo";s3cr3t', secrets: ['s3cr3t'], keep: ['MY_TOKEN='] },
    { cmd: 'MY_TOKEN=foo"}s3cr3t', secrets: ['s3cr3t'], keep: ['MY_TOKEN='] },
    { cmd: 'MY_TOKEN=foo"]s3cr3t', secrets: ['s3cr3t'], keep: ['MY_TOKEN='] },
    { cmd: 'curl -H \'Authorization: Bearer foo",s3cr3t\' https://x.test', secrets: ['s3cr3t'], keep: ['https://x.test'] },
    { cmd: 'env MY_TOKEN=foo",s3cr3t node app.js', secrets: ['s3cr3t'], keep: ['node app.js'] },
  ];

  for (const tc of high2Cases) {
    it(`Given R15-HIGH-2 ${JSON.stringify(tc.cmd)}, When redacted, Then hides suffix and preserves trailing tokens`, () => {
      Round15FixesDsl.assertRedacted(tc.cmd, tc.secrets, tc.keep);
    });
  }

  const redosCases = [
    'curl -d \'{"Authorization": "' + 'a'.repeat(4000) + ' s3cr3t',
    'MY_TOKEN=' + 'a'.repeat(4000) + '",s3cr3t',
    'curl -d "{\\"token\\": \\"' + '\\"'.repeat(1000) + ' s3cr3t"',
  ];

  for (const [idx, cmd] of redosCases.entries()) {
    it(`Given R15 redactCmd ReDoS variant #${idx + 1}, When run in child, Then finishes in < 200ms`, () => {
      const res = MergeGuardR15Driver.redactTimedInChild(cmd, 2000);
      assert.equal(res.status, 0, `Expected child exit 0, got status=${res.status}, signal=${res.signal}`);
      const parsed = JSON.parse(res.stdout);
      assert.ok(parsed.elapsed < 200, `Expected redactCmd elapsed < 200ms, took ${parsed.elapsed}ms`);
    });
  }
});

describe('R15-MED-2, R15-MED-3 & R15-LOW-7: dot-separated token tails, -E/URL/header edges, and remaining prefixes', () => {
  const med2Cases = [
    { cmd: 'echo glpat-abc.01.s3cr3t', secrets: ['s3cr3t'], keep: ['glpat-'] },
    { cmd: 'echo glptt-abc.01.s3cr3t', secrets: ['s3cr3t'], keep: ['glptt-'] },
    { cmd: 'echo ya29.a0.s3cr3t', secrets: ['s3cr3t'], keep: ['ya29.'] },
    { cmd: 'echo AIzaSyABC.s3cr3t', secrets: ['s3cr3t'], keep: ['AIza'] },
    { cmd: 'echo sk-proj12345', secrets: ['12345'], keep: ['sk-proj'] },
    { cmd: 'echo eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJzM2NyM3QifQ.sig_s3cr3t', secrets: ['eyJzdWIi', 'sig_s3cr3t'], keep: ['echo'] },
  ];

  for (const tc of med2Cases) {
    it(`Given R15-MED-2 ${tc.cmd}, When redacted, Then masks full token tail`, () => {
      Round15FixesDsl.assertRedacted(tc.cmd, tc.secrets, tc.keep);
    });
  }

  const med3Cases = [
    { cmd: 'curl -E a"b:s3cr3t https://x.test', secrets: ['s3cr3t'], keep: ['curl'] },
    { cmd: 'curl --cert=a"b:my s3cr3t', secrets: ['my', 's3cr3t'], keep: ['curl'] },
    { cmd: 'curl -E cert.pem:a"s3cr3t', secrets: ['s3cr3t'], keep: ['cert.pem'] },
    { cmd: 'curl user:p@s3cr3t@example.com/path', secrets: ['user:p', 's3cr3t'], keep: ['example.com/path'] },
    { cmd: 'curl https://user:p/s3cr3t@example.com/path', secrets: ['user:p', 's3cr3t'], keep: ['example.com/path'] },
    { cmd: 'curl -H "Authorization: " "Bearer s3cr3t" https://x.test', secrets: ['s3cr3t'], keep: ['https://x.test'] },
    { cmd: 'curl -H "Authorization: "Bearer -s3cr3t https://x.test', secrets: ['s3cr3t'], keep: ['https://x.test'] },
    { cmd: 'env AUTH_HEADER="Bearer s3cr3t" curl https://x.test', secrets: ['s3cr3t'], keep: ['https://x.test'] },
  ];

  for (const tc of med3Cases) {
    it(`Given R15-MED-3 ${JSON.stringify(tc.cmd)}, When redacted, Then hides secret and preserves safe tokens`, () => {
      Round15FixesDsl.assertRedacted(tc.cmd, tc.secrets, tc.keep);
    });
  }

  const remainingPrefixes = [
    { cmd: 'echo gldt-abc123def456', secrets: ['abc123def456'], keep: ['gldt-'] },
    { cmd: 'echo glrt-abc123def456', secrets: ['abc123def456'], keep: ['glrt-'] },
    { cmd: 'echo glcbt-abc123def456', secrets: ['abc123def456'], keep: ['glcbt-'] },
    { cmd: 'echo glsoat-abc123def456', secrets: ['abc123def456'], keep: ['glsoat-'] },
    { cmd: 'echo glimt-abc123def456', secrets: ['abc123def456'], keep: ['glimt-'] },
    { cmd: 'echo glft-abc123def456', secrets: ['abc123def456'], keep: ['glft-'] },
    { cmd: 'echo xapp-1-abc123def456', secrets: ['1-abc123def456'], keep: ['xapp-'] },
  ];

  for (const tc of remainingPrefixes) {
    it(`Given R14-LOW-5 prefix ${tc.cmd}, When redacted, Then hides token body`, () => {
      Round15FixesDsl.assertRedacted(tc.cmd, tc.secrets, tc.keep);
    });
  }
});

describe('R15-HIGH-6: hasCdOrPushd recognizes env -C/--ch/-iC before canonicalizing tilde-plus traversal', () => {
  const envChdirCases = [
    `env -C /tmp cat ${TILDE}+/../.c*`,
    `env --ch /tmp cat ${TILDE}+/../.c*`,
    `env -iC /tmp cat ${TILDE}+/../.c*`,
  ];

  for (const cmd of envChdirCases) {
    it(`Given ${cmd}, When normalized, Then does not collapse ${TILDE}+/../ against pre-command cwd`, () => {
      const res = MergeGuardR15Driver.runNormalizeCli(cmd, { homeDir: cwdRoot, cwd: cwdSub });
      assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
      assert.ok(
        !res.stripped.includes(`${cwdRoot}/.c*`) && !res.norm.includes(`${cwdRoot}/.c*`),
        `Expected ${TILDE}+/../ not collapsed to ${cwdRoot}/.c*, got stripped=${res.stripped} norm=${res.norm}`,
      );
      assert.ok(
        res.stripped.includes('/../.c*'),
        `Expected stripped to preserve /../.c*, got: ${res.stripped}`,
      );
    });
  }
});

describe('R15-LOW-3 & R15-LOW-7: WRAP.parallel abbreviated flag, runuser/script unknown flags, and isDynamicSeg', () => {
  it('Given parallel --work /tmp git merge main, When evaluated by shellNeedsGuard, Then returns true', () => {
    Round15FixesDsl.assertShellGuarded('parallel --work /tmp git merge main', true);
  });

  it('Given runuser -u root --unknown git status, When evaluated, Then fails closed', () => {
    Round15FixesDsl.assertBothShellAndReadOnlyGuarded('runuser -u root --unknown git status', true);
  });

  it('Given script --unknown-opt -c "git status" /dev/null, When evaluated, Then fails closed', () => {
    Round15FixesDsl.assertBothShellAndReadOnlyGuarded('script --unknown-opt -c "git status" /dev/null', true);
  });

  it(`Given cat ${TILDE}/*a/../.claude/settings.json, When normalized, Then isDynamicSeg preserves ..`, () => {
    const cmd = `cat ${TILDE}/*a/../.claude/settings.json`;
    const res = MergeGuardR15Driver.runNormalizeCli(cmd, { homeDir: cwdRoot, cwd: cwdSub });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      res.stripped.includes('/*a/../.claude/settings.json'),
      `Expected isDynamicSeg to preserve .. after *a, got: ${res.stripped}`,
    );
  });
});
