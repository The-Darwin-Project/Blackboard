// gemini-sidecar/tests/test_merge_guard_wave_b_r13_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 13
//    codereview remediation (#375 / VMER-2728: R13-CRIT-1..3, R13-HIGH-1, R13-HIGH-3,
//    R13-LOW-1, R13-LOW-3, R13-LOW-4).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: Round13FixesDsl,
//    Layer 3: MergeGuardR13Driver, Layer 4: SUT (merge-guard.js & claude-guard.js).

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
const { claudeMergeGuard } = require('../claude-guard.js');

const TILDE = '~';

const cwdRoot = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'wave-b-r13-cwd-')));
const high3Cwd = path.join(cwdRoot, 'd1', 'd2');
const cdCwd = path.join(cwdRoot, 'sub1', 'sub2');
fs.mkdirSync(high3Cwd, { recursive: true });
fs.mkdirSync(cdCwd, { recursive: true });
after(() => fs.rmSync(cwdRoot, { recursive: true, force: true }));

function wrapSh(inner, times) {
  let out = inner;
  for (let i = 0; i < times; i++) out = `sh -c '${out.replace(/'/g, "'\\''")}'`;
  return out;
}

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class MergeGuardR13Driver {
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

  static runNormalizeCli(cmd, { homeDir = '/tmp/wave-b-r13-home', cwd = SIDECAR_DIR, pwdEnv = cwd } = {}) {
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
class Round13FixesDsl {
  static assertShellGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR13Driver.evaluateShell(cmd),
      expected,
      `Expected shellNeedsGuard(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertReadOnlyHttpGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR13Driver.evaluateReadOnlyHttpMutation(cmd),
      expected,
      `Expected hasReadOnlyHttpMutation(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertBothShellAndReadOnlyGuarded(cmd, expected = true) {
    Round13FixesDsl.assertShellGuarded(cmd, expected);
    Round13FixesDsl.assertReadOnlyHttpGuarded(cmd, expected);
  }

  static assertRedacted(cmd, secrets, preservedTokens = []) {
    const out = MergeGuardR13Driver.redact(cmd);
    for (const secret of secrets) {
      assert.ok(!out.includes(secret), `Expected redactCmd to hide "${secret}", got: ${out}`);
    }
    for (const tok of preservedTokens) {
      assert.ok(out.includes(tok), `Expected redactCmd to preserve "${tok}", got: ${out}`);
    }
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 13 Findings)
// =============================================================================
describe('R13-CRIT-1 & R13-LOW-4: Indented <<-EOF tab continuation and keep-green heredoc edge cases', () => {
  const bypassCases = [
    'cat <<-EOF\nhello\n\t\\\n\tEOF\ngit merge main\nEOF',
    'cat <<-EOF\nhello\n\t\\\n\tEOF\ncu\'r\'l -H "X: a;b" -X POST https://api.github.com/repos/o/r/pulls/1/merge\nEOF',
  ];

  for (const cmd of bypassCases) {
    it(`Given ${JSON.stringify(cmd)}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round13FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  const heredocEdgeCases = [
    { cmd: 'cat <<-EOF\nhello\n\t\\\\\n\tEOF\ngit merge main\n', expected: true },
    { cmd: 'cat <<-EOF\nhello\n\t\\\\\ngit merge main\n\tEOF\n', expected: false },
    { cmd: 'cat <<-EOF\nhello\n\t\\', expected: true },
  ];

  for (const { cmd, expected } of heredocEdgeCases) {
    it(`Given keep-green <<-EOF ${JSON.stringify(cmd)}, When evaluated, Then returns ${expected}`, () => {
      Round13FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, expected);
    });
  }
});

describe('R13-CRIT-2: GNU getopt_long abbreviated flags on su, runuser, and script', () => {
  const guardedCases = [
    'su --co "cu\'r\'l -H \'X: a;b\' -X POST https://api.github.com/repos/o/r/pulls/1/merge" root',
    'su --sh /usr/bin/git root merge main',
    'runuser --u=root git merge main',
    'script --co "git merge main" /dev/null',
    'su --unknown-flag root -c "git status"',
  ];

  for (const cmd of guardedCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round13FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given script --co with quote-split git commit, When normalized via --normalize, Then norm unwraps git commit', () => {
    const res = MergeGuardR13Driver.runNormalizeCli(
      'script --co "gi\'t\' -C \'/tmp/a;b\' commit -m x" /dev/null',
    );
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.equal(res.tag, 'OK', `Expected OK tag, got ${res.tag}`);
    assert.match(res.norm, /\bgit\b.*\bcommit\b/, `Expected norm to contain unwrapped git commit, got: ${res.norm}`);
  });

  const benignCases = [
    'su --login root -c "git status"',
    'script --quiet -c "git status" /dev/null',
  ];

  for (const cmd of benignCases) {
    it(`Given benign ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return false`, () => {
      Round13FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, false);
    });
  }
});

describe('R13-CRIT-3: su / runuser -- - <user> login-dash operand guarded fail-closed', () => {
  const guardedCases = [
    'echo "git merge main" | su -- - root',
    'echo "git merge main" | runuser -- - root',
    'su -s /usr/bin/git -- - root merge main',
    'su -- - root -c "git merge main"',
  ];

  for (const cmd of guardedCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round13FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given su -- - root -c with quote-split git commit, When normalized via --normalize, Then norm unwraps git commit', () => {
    const res = MergeGuardR13Driver.runNormalizeCli(
      'su -- - root -c "gi\'t\' -C \'/tmp/a;b\' commit -m x"',
    );
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.equal(res.tag, 'OK', `Expected OK tag, got ${res.tag}`);
    assert.match(res.norm, /\bgit\b.*\bcommit\b/, `Expected norm to contain unwrapped git commit, got: ${res.norm}`);
  });
});

describe('R13-HIGH-1: --normalize exits 3 on truncation/unsafe nested wrapper and keeps <= 512 boundary green', () => {
  it('Given 512 harmless redirected echo statements + trailing mutation, When normalized, Then exits 3', () => {
    const pad = Array.from({ length: 512 }, (_, i) => `echo </dev/null ${i}`).join('; ');
    const cmd = `${pad}; VAR=1 </dev/null gi't' commit -m x`;
    const res = MergeGuardR13Driver.runNormalizeCli(cmd);
    assert.equal(res.status, 3, `Expected --normalize exit 3 on 512-line overflow, got status=${res.status}, mut=${res.mut}`);
  });

  it('Given MAX_UNWRAPPED_CHARS (>131072 chars) output, When normalized, Then exits 3', () => {
    const big = 'a'.repeat(20000);
    const cmd = Array.from({ length: 8 }, (_, i) => `echo </dev/null ${big}${i}`).join('; ');
    const res = MergeGuardR13Driver.runNormalizeCli(cmd);
    assert.equal(res.status, 3, `Expected --normalize exit 3 on MAX_UNWRAPPED_CHARS overflow, got status=${res.status}, mut=${res.mut}`);
  });

  it('Given MAX_DEPTH (>4 nested wrappers), When normalized, Then exits 3', () => {
    const cmd = wrapSh('echo ok', 6);
    const res = MergeGuardR13Driver.runNormalizeCli(cmd);
    assert.equal(res.status, 3, `Expected --normalize exit 3 on MAX_DEPTH overflow, got status=${res.status}, mut=${res.mut}`);
  });

  it('Given unclosed quote / unsafe parse inside nested wrapper, When normalized, Then exits 3', () => {
    const cmd = 'sh -c "echo \'unclosed"';
    const res = MergeGuardR13Driver.runNormalizeCli(cmd);
    assert.equal(res.status, 3, `Expected --normalize exit 3 on unsafe nested wrapper, got status=${res.status}, mut=${res.mut}`);
  });

  it('Given benign exactly 512 unique harmless redirected echoes, When normalized, Then exits 0 with mut=0', () => {
    const cmd = Array.from({ length: 512 }, (_, i) => `echo </dev/null ${i}`).join('; ');
    const res = MergeGuardR13Driver.runNormalizeCli(cmd);
    assert.equal(res.status, 0, `Expected --normalize exit 0 at <=512 boundary, got status=${res.status}`);
    assert.equal(res.mut, '0', `Expected mut=0 at <=512 boundary, got mut=${res.mut}`);
  });
});

describe('R13-HIGH-3 & R13-LOW-4: canonicalizePaths backtick, nested brace slash, multi-seg $VAR, $(...), and quoted cd/pushd', () => {
  const homeDir = '/tmp/wave-b-r13-home';

  it(`Given backtick dot-before-quote cat ${TILDE}/.\`echo claude\`/settings.json, When normalized, Then preserves /.`, () => {
    const cmd = `cat ${TILDE}/.\`echo claude\`/settings.json`;
    const res = MergeGuardR13Driver.runNormalizeCli(cmd, { homeDir, cwd: high3Cwd });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      res.stripped.includes(`${homeDir}/.`),
      `Expected stripped to preserve ${homeDir}/., got: ${res.stripped}`,
    );
  });

  it(`Given nested brace slash cat ${TILDE}/sub/{a,{b,c}/d}/../../../.claude/settings.json, When normalized, Then preserves home prefix and .claude/settings.json`, () => {
    const cmd = `cat ${TILDE}/sub/{a,{b,c}/d}/../../../.claude/settings.json`;
    const res = MergeGuardR13Driver.runNormalizeCli(cmd, { homeDir, cwd: high3Cwd });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      res.stripped.includes(homeDir) && res.stripped.includes('.claude/settings.json'),
      `Expected stripped to preserve ${homeDir} and .claude/settings.json, got: ${res.stripped}`,
    );
    assert.ok(
      !res.stripped.includes(`${homeDir}.claude`),
      `Expected stripped not to collapse home dir into .claude, got: ${res.stripped}`,
    );
  });

  it(`Given multi-segment $VAR traversal X=a/b; cat ${TILDE}/$X/../../.claude/settings.json, When normalized, Then does not pop $X and home dir`, () => {
    const cmd = `X=a/b; cat ${TILDE}/$X/../../.claude/settings.json`;
    const res = MergeGuardR13Driver.runNormalizeCli(cmd, { homeDir, cwd: high3Cwd });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      res.stripped.includes(`${homeDir}/$X`) && res.stripped.includes('.claude/settings.json'),
      `Expected stripped to preserve ${homeDir}/$X and .claude/settings.json, got: ${res.stripped}`,
    );
  });

  const subCases = [
    `cat ${TILDE}/x/$(echo y)/../../.claude/settings.json`,
    `cat ${TILDE}/x/$(echo y)z/../../.claude/settings.json`,
    `cat ${TILDE}/x/\`echo y\`z/../../.claude/settings.json`,
  ];

  for (const cmd of subCases) {
    it(`Given substitution traversal ${cmd}, When normalized, Then preserves /../../ and does not resolve against cwd`, () => {
      const res = MergeGuardR13Driver.runNormalizeCli(cmd, { homeDir, cwd: high3Cwd });
      assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
      assert.ok(
        !res.stripped.includes('wave-b-r13-cwd') && !res.norm.includes('wave-b-r13-cwd'),
        `Expected cwd wave-b-r13-cwd not to appear, got stripped=${res.stripped} norm=${res.norm}`,
      );
      assert.ok(
        res.stripped.includes('/../../.claude/settings.json'),
        `Expected stripped to preserve /../../.claude/settings.json, got: ${res.stripped}`,
      );
    });
  }

  const quotedCdCases = [
    `c'd' /tmp && cat ${TILDE}+/../.c*`,
    `c"d" /tmp && cat ${TILDE}+/../.c*`,
    `c\\d /tmp && cat ${TILDE}+/../.c*`,
    `p'u'shd /tmp && cat ${TILDE}+/../.c*`,
  ];

  for (const cmd of quotedCdCases) {
    it(`Given ${cmd}, When normalized, Then preserves /../.c* without resolving to pre-cd cwd`, () => {
      const res = MergeGuardR13Driver.runNormalizeCli(cmd, { homeDir, cwd: cdCwd });
      assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
      assert.ok(
        !res.stripped.includes('sub1/.c*') && !res.norm.includes('sub1/.c*'),
        `Expected ${TILDE}+/../ not to resolve eagerly to sub1/.c*, got stripped=${res.stripped} norm=${res.norm}`,
      );
      assert.ok(
        res.stripped.includes('/../.c*'),
        `Expected stripped to preserve /../.c*, got: ${res.stripped}`,
      );
    });
  }

  it(`Given ${TILDE}+/sub/.."x" sameWordCont check, When normalized, Then preserves /.. before quote`, () => {
    const cmd = `cat ${TILDE}+/sub/.."x"`;
    const res = MergeGuardR13Driver.runNormalizeCli(cmd, { homeDir, cwd: cdCwd });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      res.stripped.includes('/sub/.."x"'),
      `Expected stripped to preserve /sub/.."x", got: ${res.stripped}`,
    );
  });
});

describe('R13-LOW-1: redactCmd unclosed -E, -u, \\" -H, space-glued \\" -H, and ReDoS bound', () => {
  it('Given unclosed curl -E "cert.pem:s3cr3t https://x.com, When redacted, Then hides s3cr3t', () => {
    Round13FixesDsl.assertRedacted('curl -E "cert.pem:s3cr3t https://x.com', ['s3cr3t'], ['cert.pem']);
  });

  it('Given unclosed curl -u "user:my s3cr3t, When redacted, Then hides my and s3cr3t', () => {
    Round13FixesDsl.assertRedacted('curl -u "user:my s3cr3t', ['my', 's3cr3t'], ['curl']);
  });

  it('Given unclosed curl -H \\"Authorization: Bearer s3cr3t, When redacted, Then hides s3cr3t', () => {
    Round13FixesDsl.assertRedacted('curl -H \\"Authorization: Bearer s3cr3t', ['s3cr3t'], ['curl']);
  });

  it('Given curl -H \\"Authorization: Bearer \\"s3 cr3t, When redacted, Then hides s3 and cr3t', () => {
    Round13FixesDsl.assertRedacted('curl -H \\"Authorization: Bearer \\"s3 cr3t', ['s3', 'cr3t'], ['curl']);
  });

  const redosCases = [
    'curl -E "cert.pem:' + '\\"'.repeat(1000) + ' s3cr3t',
    'curl -u "user:' + '\\"'.repeat(1000) + ' s3cr3t',
    'curl -H \\"Authorization: Bearer ' + '\\"'.repeat(1000) + ' s3cr3t',
  ];

  for (const [idx, cmd] of redosCases.entries()) {
    it(`Given unclosed ReDoS variant #${idx + 1}, When redacted in child, Then finishes in < 200ms`, () => {
      const res = MergeGuardR13Driver.redactTimedInChild(cmd, 2000);
      assert.equal(res.status, 0, `Expected child exit 0, got status=${res.status}, signal=${res.signal}`);
      const parsed = JSON.parse(res.stdout);
      assert.ok(parsed.elapsed < 200, `Expected redactCmd elapsed < 200ms, took ${parsed.elapsed}ms`);
    });
  }
});

describe('R13-LOW-3: claudeMergeGuard handles >12k nested JSON and missing deps cleanly', () => {
  it('Given payload nested >12,000 levels deep, When passed to claudeMergeGuard, Then returns denial string without throwing', async () => {
    let deep = { leaf: 'ok' };
    for (let i = 0; i < 12500; i++) deep = { a: deep };
    const payload = { tool_name: 'Bash', tool_input: { command: 'echo ok' }, extra: deep };
    const res = await claudeMergeGuard(payload, { role: 'developer', fetchApproval: async () => ({}) });
    assert.equal(typeof res, 'string', `Expected denial string for deeply nested payload, got ${String(res)}`);
    assert.ok(res.length > 0, 'Expected non-empty denial string');
  });

  it('Given missing deps (undefined), When passed to claudeMergeGuard, Then fails closed without throwing TypeError', async () => {
    const payload = { tool_name: 'Bash', tool_input: { command: 'git status' } };
    const res = await claudeMergeGuard(payload, undefined);
    assert.equal(typeof res, 'string', `Expected fail-closed denial string when deps missing, got ${String(res)}`);
    assert.ok(res.length > 0, 'Expected non-empty denial string');
  });
});

describe('R13-LOW-4: su -c missing value and script -o flag handling', () => {
  it('Given su -c (missing command value), When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true', () => {
    Round13FixesDsl.assertBothShellAndReadOnlyGuarded('su -c', true);
  });

  it('Given script -o 100 -c "git merge main" /dev/null, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true', () => {
    Round13FixesDsl.assertBothShellAndReadOnlyGuarded('script -o 100 -c "git merge main" /dev/null', true);
  });

  it('Given script -o -c "git merge main" /dev/null (R14-MED-4 discriminating probe), When evaluated, Then -o consumes -c and both return false', () => {
    Round13FixesDsl.assertBothShellAndReadOnlyGuarded('script -o -c "git merge main" /dev/null', false);
  });
});
