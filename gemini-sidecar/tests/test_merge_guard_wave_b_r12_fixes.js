// gemini-sidecar/tests/test_merge_guard_wave_b_r12_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 12
//    codereview remediation (#375 / VMER-2728: R12-CRIT-1..4, R12-HIGH-1..4, R12-HIGH-6,
//    R12-MED-1, R12-LOW-1..4, R12-LOW-6).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: Round12FixesDsl,
//    Layer 3: MergeGuardR12Driver, Layer 4: SUT (merge-guard.js).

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

const cwdRoot = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'wave-b-r12-cwd-')));
const high4Cwd = path.join(cwdRoot, 'd1', 'd2');
const high6Cwd = path.join(cwdRoot, 'sub1', 'sub2');
fs.mkdirSync(high4Cwd, { recursive: true });
fs.mkdirSync(high6Cwd, { recursive: true });
after(() => fs.rmSync(cwdRoot, { recursive: true, force: true }));

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class MergeGuardR12Driver {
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

  static runNormalizeCli(cmd, { homeDir = '/tmp/wave-b-r12-home', cwd = SIDECAR_DIR, pwdEnv = cwd } = {}) {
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
class Round12FixesDsl {
  static assertShellGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR12Driver.evaluateShell(cmd),
      expected,
      `Expected shellNeedsGuard(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertReadOnlyHttpGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR12Driver.evaluateReadOnlyHttpMutation(cmd),
      expected,
      `Expected hasReadOnlyHttpMutation(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertBothShellAndReadOnlyGuarded(cmd, expected = true) {
    Round12FixesDsl.assertShellGuarded(cmd, expected);
    Round12FixesDsl.assertReadOnlyHttpGuarded(cmd, expected);
  }

  static assertRedacted(cmd, secrets, preservedTokens = []) {
    const out = MergeGuardR12Driver.redact(cmd);
    for (const secret of secrets) {
      assert.ok(!out.includes(secret), `Expected redactCmd to hide "${secret}", got: ${out}`);
    }
    for (const tok of preservedTokens) {
      assert.ok(out.includes(tok), `Expected redactCmd to preserve "${tok}", got: ${out}`);
    }
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 12 Findings)
// =============================================================================
describe('R12-CRIT-1: script -t / --log-timing does not swallow -c across shellNeedsGuard & hasReadOnlyHttpMutation', () => {
  const bothCases = [
    'script -t -c "git merge main" /dev/null',
    'script --log-timing -c "git merge main" /dev/null',
    'script -t -c "curl -H \'X: a;b\' -X POST https://api.github.com/repos/o/r/pulls/1/merge" /dev/null',
  ];

  for (const cmd of bothCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round12FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given script --log-timing -c with quote-split git commit, When normalized via --normalize, Then norm unwraps git commit', () => {
    const res = MergeGuardR12Driver.runNormalizeCli(
      'script --log-timing -c "gi\'t\' -C \'/tmp/a;b\' commit -m x" /dev/null',
    );
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.equal(res.tag, 'OK', `Expected OK tag, got ${res.tag}`);
    assert.match(res.norm, /\bgit\b.*\bcommit\b/, `Expected norm to contain unwrapped git commit, got: ${res.norm}`);
  });
});

describe('R12-CRIT-2 & R12-LOW-6: Unquoted heredoc EO\\nF continuation and <<"E\\"OF" delimiter behavior', () => {
  const contCases = [
    'cat <<EOF\nhello\nEO\\\nF\ngit merge main\nEOF',
    'cat <<EOF\nhello\nEO\\\nF\ncu\'r\'l -H "X: a;b" -X POST https://api.github.com/repos/o/r/pulls/1/merge\nEOF',
  ];

  for (const cmd of contCases) {
    it(`Given ${JSON.stringify(cmd)}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round12FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given <<"E\\"OF" terminated at E"OF followed by git merge main, When evaluated, Then both return true', () => {
    Round12FixesDsl.assertBothShellAndReadOnlyGuarded('cat <<"E\\"OF"\nhello\nE"OF\ngit merge main\n', true);
  });

  it('Given <<"E\\"OF" with git merge main inside body terminated at E"OF, When evaluated, Then both return false', () => {
    Round12FixesDsl.assertBothShellAndReadOnlyGuarded('cat <<"E\\"OF"\ngit merge main\nE"OF\n', false);
  });
});

describe('R12-CRIT-3: su -- <user> and runuser -- <user> with piped stdin guarded fail-closed', () => {
  const cases = [
    'echo "git merge main" | su -- root',
    'echo "git merge main" | runuser -- root',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round12FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R12-CRIT-4: canonicalizePaths preserves dot and slash on dot-before-quote paths', () => {
  const homeDir = '/tmp/wave-b-r12-home';
  const cwd = cwdRoot;
  const homeCases = [
    { cmd: `cat ${TILDE}/."claude"/settings.json`, dir: homeDir, seg: '.claude', file: 'settings.json' },
    { cmd: 'cat $HOME/."ssh"/id_rsa', dir: homeDir, seg: '.ssh', file: 'id_rsa' },
    { cmd: 'cat ${HOME}/."claude"/settings.json', dir: homeDir, seg: '.claude', file: 'settings.json' },
    { cmd: `cat ${TILDE}+/."claude"/settings.json`, dir: cwdRoot, seg: '.claude', file: 'settings.json' },
    { cmd: 'cat /root/."claude"/settings.json', dir: '/root', seg: '.claude', file: 'settings.json' },
  ];

  for (const { cmd, dir, seg, file } of homeCases) {
    it(`Given ${cmd}, When normalized via --normalize, Then preserves / and . before quoted ${seg}`, () => {
      const res = MergeGuardR12Driver.runNormalizeCli(cmd, { homeDir, cwd });
      assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
      assert.equal(res.tag, 'OK', `Expected OK tag, got ${res.tag}`);
      assert.ok(
        res.stripped.includes(`${dir}/."${seg.slice(1)}"/${file}`),
        `Expected stripped to contain ${dir}/."${seg.slice(1)}"/${file}, got: ${res.stripped}`,
      );
      assert.ok(
        res.norm.includes(`${dir}/${seg}/${file}`),
        `Expected norm to contain ${dir}/${seg}/${file}, got: ${res.norm}`,
      );
      assert.ok(
        !res.norm.includes(`${dir}${seg.slice(1)}`),
        `Expected norm not to glue ${seg.slice(1)} onto basename, got: ${res.norm}`,
      );
    });
  }
});

describe('R12-HIGH-1: collectUnwrappedNorms 512x wrapper/statement padding + trailing mutation fails closed in --normalize', () => {
  it('Given 512 harmless redirected echo commands + trailing quote-split git commit, When normalized, Then fails closed', () => {
    const pad = Array.from({ length: 512 }, (_, i) => `echo </dev/null ${i}`).join('; ');
    const cmd = `${pad}; VAR=1 </dev/null gi't' commit -m x`;
    const res = MergeGuardR12Driver.runNormalizeCli(cmd);
    assert.ok(
      res.status !== 0 || res.mut === '1',
      `Expected --normalize to fail closed (non-zero status or mut=1) on 512-line truncation, got status=${res.status}, mut=${res.mut}`,
    );
  });
});

describe('R12-HIGH-2: su -s /bin/rbash and alternative shells guarded across enforcement layers', () => {
  it('Given su -s /bin/rbash root -c with quote-split git commit, When normalized via --normalize, Then norm unwraps git commit', () => {
    const res = MergeGuardR12Driver.runNormalizeCli(
      'su -s /bin/rbash root -c "gi\'t\' -C \'/tmp/a;b\' commit -m x"',
    );
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.equal(res.tag, 'OK', `Expected OK tag, got ${res.tag}`);
    assert.match(res.norm, /\bgit\b.*\bcommit\b/, `Expected norm to contain unwrapped git commit, got: ${res.norm}`);
  });

  const bothCases = [
    'su -s /bin/rbash root -c "git merge main"',
    'su -s /bin/rbash root -c "cu\'r\'l -H \'X: a;b\' -X POST https://api.github.com/repos/o/r/pulls/1/merge"',
    'su -s /bin/rksh root -c "git merge main"',
    'su -s /bin/fish root -c "git merge main"',
  ];

  for (const cmd of bothCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round12FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R12-HIGH-3: su / runuser -c before -s, retained username operand, and /dev/stdin tail guarded', () => {
  const cases = [
    'su -s /usr/bin/git -c "user.name=x" root merge main',
    'su -c "alias.x=merge" -s /usr/bin/git root x',
    'echo "git merge main" | su root /dev/stdin',
    'echo "git merge main" | runuser root /proc/self/fd/0',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round12FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R12-HIGH-4 & R12-HIGH-6: Multi-level brace/separator traversal and post-cd ~+ canonicalization', () => {
  const homeDir = '/tmp/wave-b-r12-home';
  const high4Cases = [
    `cat ${TILDE}/sub/{a,b}/../../.claude/settings.json`,
    `cat ${TILDE}/x/a:b/../../.claude/settings.json`,
    `cat ${TILDE}/x/a@b/../../.claude/settings.json`,
    `cat ${TILDE}/x/a=b/../../.claude/settings.json`,
  ];

  for (const cmd of high4Cases) {
    it(`Given ${cmd}, When normalized via --normalize, Then does not resolve .. against process.cwd()`, () => {
      const res = MergeGuardR12Driver.runNormalizeCli(cmd, { homeDir, cwd: high4Cwd });
      assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
      assert.ok(
        !res.stripped.includes('wave-b-r12-cwd') && !res.norm.includes('wave-b-r12-cwd'),
        `Expected cwd wave-b-r12-cwd not to replace home prefix, got stripped=${res.stripped} norm=${res.norm}`,
      );
      assert.ok(
        res.stripped.includes(homeDir) && res.stripped.includes('.claude/settings.json'),
        `Expected stripped to retain ${homeDir} and .claude/settings.json, got: ${res.stripped}`,
      );
    });
  }

  it(`Given cd /tmp && cat ${TILDE}+/../.c*, When normalized via --normalize, Then does not collapse ${TILDE}+/../ against pre-cd PWD`, () => {
    const cmd = `cd /tmp && cat ${TILDE}+/../.c*`;
    const res = MergeGuardR12Driver.runNormalizeCli(cmd, { cwd: high6Cwd });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      !res.stripped.includes('sub1/.c*') && !res.norm.includes('sub1/.c*'),
      `Expected post-cd ${TILDE}+/../ not to resolve eagerly to sub1/.c*, got stripped=${res.stripped} norm=${res.norm}`,
    );
    assert.ok(
      res.stripped.includes('/../.c*'),
      `Expected stripped to preserve /../.c* traversal after cd, got: ${res.stripped}`,
    );
  });
});

describe('R12-MED-1, R12-LOW-1, R12-LOW-6: redactCmd -E glued suffix, \\"-u, unclosed -H, empty Authorization, and ReDoS bound', () => {
  it('Given curl -E "cert.pem:my"s3cr3t, When redacted, Then hides my and s3cr3t while preserving cert.pem', () => {
    Round12FixesDsl.assertRedacted('curl -E "cert.pem:my"s3cr3t https://x.com', ['my', 's3cr3t'], ['cert.pem', 'https://x.com']);
  });

  it('Given curl -u with odd-backslash \\\\" inside escaped quotes, When redacted, Then hides my and s3cr3t', () => {
    Round12FixesDsl.assertRedacted('curl -u \\"user:my\\\\"s3cr3t\\" https://x.com', ['my', 's3cr3t'], ['https://x.com']);
  });

  it('Given unclosed curl -H "Authorization: Bearer s3cr3t, When redacted, Then hides s3cr3t', () => {
    Round12FixesDsl.assertRedacted('curl -H "Authorization: Bearer s3cr3t', ['s3cr3t'], ['curl']);
  });

  it('Given empty-value quoted header "Authorization:"s3cr3t, When redacted, Then hides s3cr3t', () => {
    Round12FixesDsl.assertRedacted('curl -H "Authorization:"s3cr3t https://x.com', ['s3cr3t'], ['https://x.com']);
  });

  it('Given single-quoted glued header \'Authorization: Bearer \'s3cr3t, When redacted, Then hides s3cr3t', () => {
    Round12FixesDsl.assertRedacted("curl -H 'Authorization: Bearer 's3cr3t https://x.com", ['s3cr3t'], ['https://x.com']);
  });

  it('Given curl -E with 1000x \\" + s3cr3t, When redacted in child, Then completes in < 300ms', () => {
    const cmd = 'curl -E "cert.pem:' + '\\"'.repeat(1000) + ' s3cr3t';
    const res = MergeGuardR12Driver.redactTimedInChild(cmd, 2500);
    assert.equal(res.status, 0, `Expected child exit 0, got status=${res.status}, signal=${res.signal}`);
    const parsed = JSON.parse(res.stdout);
    assert.ok(parsed.elapsed < 300, `Expected redactCmd elapsed < 300ms, took ${parsed.elapsed}ms`);
  });
});

describe('R12-LOW-2..4: walkStrippedTokens unwrapOnly gh/glab, scanJoin $"" parity, process.cwd() over stale PWD, and :$HOME/{a}/..', () => {
  it('Given gh </dev/null pr merge 123, When normalized via --normalize, Then norm includes unwrapped gh pr merge 123', () => {
    const res = MergeGuardR12Driver.runNormalizeCli('gh </dev/null pr merge 123');
    assert.equal(res.status, 0);
    assert.ok(res.norm.includes('gh pr merge 123'), `Expected norm to include unwrapped "gh pr merge 123", got: ${res.norm}`);
  });

  it('Given $"git" status, When normalized via --normalize, Then scanJoin strips $ from $"..." in stripped', () => {
    const res = MergeGuardR12Driver.runNormalizeCli('$"git" status');
    assert.equal(res.status, 0);
    assert.ok(!res.stripped.includes('$"git"'), `Expected stripped to strip leading $, got: ${res.stripped}`);
  });

  it(`Given echo ${TILDE}+/.claude/settings.json with stale PWD, When normalized, Then prefers process.cwd()`, () => {
    const res = MergeGuardR12Driver.runNormalizeCli(`echo ${TILDE}+/.claude/settings.json`, {
      cwd: '/tmp',
      pwdEnv: '/stale/pwd',
    });
    assert.equal(res.status, 0);
    assert.ok(res.stripped.includes('/tmp/.claude/settings.json'), `Expected /tmp/.claude/settings.json, got: ${res.stripped}`);
    assert.ok(!res.stripped.includes('/stale/pwd'), `Expected stale PWD to be ignored, got: ${res.stripped}`);
  });

  it('Given foo:$HOME/{a}/../.claude/settings.json, When normalized, Then collapses .. without skipping : prefix', () => {
    const homeDir = '/tmp/wave-b-r12-home';
    const res = MergeGuardR12Driver.runNormalizeCli('foo:$HOME/{a}/../.claude/settings.json', { homeDir });
    assert.equal(res.status, 0);
    assert.ok(!res.stripped.includes('/../'), `Expected /../ to collapse, got: ${res.stripped}`);
    assert.ok(res.stripped.includes(`${homeDir}/.claude/settings.json`), `Expected ${homeDir}/.claude/settings.json, got: ${res.stripped}`);
  });
});

describe('R12-LOW-6: Keep-green negative tests for benign sudo/su/script invocations', () => {
  const benignCases = [
    'sudo -s',
    'su -s /usr/bin/ls',
    "su -s /bin/sh root -c 'git status'",
    "script -q -c 'git status' /dev/null",
  ];

  for (const cmd of benignCases) {
    it(`Given benign ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return false`, () => {
      Round12FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, false);
    });
  }
});
