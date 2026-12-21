// gemini-sidecar/tests/test_merge_guard_wave_b_r14_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 14
//    codereview remediation (#375 / VMER-2728: R14-CRIT-1..2, R14-HIGH-1, R14-HIGH-3,
//    R14-HIGH-4, R14-MED-3, R14-LOW-5, R14-LOW-7, R14-LOW-8).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: Round14FixesDsl,
//    Layer 3: MergeGuardR14Driver, Layer 4: SUT (merge-guard.js & merge-guard-api.js).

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
const api = require('../hooks/merge-guard-api.js');

const TILDE = '~';

const cwdRoot = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'wave-b-r14-cwd-')));
const cwdSub = path.join(cwdRoot, 'sub');
fs.mkdirSync(cwdSub, { recursive: true });
after(() => fs.rmSync(cwdRoot, { recursive: true, force: true }));

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class MergeGuardR14Driver {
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
class Round14FixesDsl {
  static assertShellGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR14Driver.evaluateShell(cmd),
      expected,
      `Expected shellNeedsGuard(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertReadOnlyHttpGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR14Driver.evaluateReadOnlyHttpMutation(cmd),
      expected,
      `Expected hasReadOnlyHttpMutation(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertBothShellAndReadOnlyGuarded(cmd, expected = true) {
    Round14FixesDsl.assertShellGuarded(cmd, expected);
    Round14FixesDsl.assertReadOnlyHttpGuarded(cmd, expected);
  }

  static assertRedacted(cmd, secrets, preservedTokens = []) {
    const out = MergeGuardR14Driver.redact(cmd);
    for (const secret of secrets) {
      assert.ok(!out.includes(secret), `Expected redactCmd to hide "${secret}", got: ${out}`);
    }
    for (const tok of preservedTokens) {
      assert.ok(out.includes(tok), `Expected redactCmd to preserve "${tok}", got: ${out}`);
    }
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 14 Findings)
// =============================================================================
describe('R14-CRIT-1: su/runuser -s /usr/bin/git --command/--session-command/--co/--se canonical -c', () => {
  const cases = [
    'su -s /usr/bin/git --command="alias.x=merge" root x',
    'su -s /usr/bin/git --co="alias.x=merge" root x',
    'su -s /usr/bin/git --command "alias.x=merge" root x',
    'su -s /usr/bin/git --se="alias.x=merge" root x',
    'su --co "alias.x=merge" --sh /usr/bin/git root x',
    'runuser -s /usr/bin/git --session-command="alias.x=merge" root x',
    'runuser -s /usr/bin/git --co "alias.x=merge" root x',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round14FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given su --command "foo" -s /usr/bin/git root push origin main, When evaluated by shellNeedsGuard, Then returns true', () => {
    Round14FixesDsl.assertShellGuarded('su --command "foo" -s /usr/bin/git root push origin main', true);
  });
});

describe('R14-CRIT-2 & R14-HIGH-1: GNU getopt_long abbreviated flags across WRAP wrappers', () => {
  const crit2Cases = [
    'env --sp="git merge main"',
    'env --s="git merge main"',
    'env --sp="cu\'r\'l -X POST https://api.github.com/repos/o/r/pulls/1/merge"',
    'env -S "--sp=git merge main"',
    'timeout --si TERM 5 git merge main',
    'echo repos/a/b/pulls/1/merge | xargs --max-a 1 gh api',
  ];

  for (const cmd of crit2Cases) {
    it(`Given R14-CRIT-2 ${cmd}, When evaluated, Then shellNeedsGuard & hasReadOnlyHttpMutation return true`, () => {
      Round14FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  const high1Cases = [
    'env --un GIT_CONFIG_COUNT git merge main',
    'env --ch /tmp git merge main',
    'env --ar x git merge main',
    'timeout --ki 1 5 git merge main',
    'timeout --kill-a 1 5 git merge main',
    'flock --ti 1 /tmp/l git merge main',
    "flock --wa 1 /tmp/l -c 'git merge main'",
    'flock --st 0 /tmp/l git merge main',
    'flock --le 10 /tmp/l git merge main',
    "flock --conflict 1 /tmp/l -c 'git merge main'",
    'nice --ad 1 git merge main',
    'stdbuf --ou 0 git merge main',
    'ionice --classd 0 git merge main',
    'xargs --ar /tmp/f git merge',
    'xargs --de "\\n" git merge',
    'watch --in 1 git merge main',
    'sudo --us root git merge main',
    'sudo --pr p git merge main',
    'sudo --ch /tmp git merge main',
    'sudo --cl 3 git merge main',
    'chrt --sched-r 1 0 git merge main',
    'nsenter --tar 1 git merge main',
    'chroot --usersp u:g /tmp git merge main',
  ];

  for (const cmd of high1Cases) {
    it(`Given R14-HIGH-1 ${cmd}, When evaluated, Then shellNeedsGuard & hasReadOnlyHttpMutation return true`, () => {
      Round14FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  const failClosedLongPrefixCases = [
    'env --unknown-flag git status',
    'env --d git status',
    'env --i git status',
  ];

  for (const cmd of failClosedLongPrefixCases) {
    it(`Given unknown/ambiguous long prefix ${cmd}, When evaluated, Then fails closed`, () => {
      Round14FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given benign flock --conflict 1 /tmp/l git status, When evaluated, Then both return false (keep-green)', () => {
    Round14FixesDsl.assertBothShellAndReadOnlyGuarded('flock --conflict 1 /tmp/l git status', false);
  });
});

describe('R14-HIGH-3 & R14-LOW-8: canonicalizePaths guards before path.posix.resolve and keep-green', () => {
  it('Given cat a/../."claude"/settings.json with cwd=homeDir, When normalized, Then preserves / before "claude"', () => {
    const res = MergeGuardR14Driver.runNormalizeCli('cat a/../."claude"/settings.json', {
      homeDir: cwdRoot,
      cwd: cwdRoot,
    });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(!res.stripped.includes(`${cwdRoot}"claude"`), `Expected cwd not fused into "claude", got: ${res.stripped}`);
    assert.ok(
      res.stripped.includes('/."claude"/settings.json'),
      `Expected / before "claude" preserved, got: ${res.stripped}`,
    );
  });

  it('Given cat a/.."claude"/settings.json with cwd=homeDir, When normalized, Then preserves / before "claude"', () => {
    const res = MergeGuardR14Driver.runNormalizeCli('cat a/.."claude"/settings.json', {
      homeDir: cwdRoot,
      cwd: cwdRoot,
    });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(!res.stripped.includes(`${cwdRoot}"claude"`), `Expected cwd not fused into "claude", got: ${res.stripped}`);
    assert.ok(
      res.stripped.includes('/.."claude"/settings.json'),
      `Expected /.. before "claude" preserved, got: ${res.stripped}`,
    );
  });

  it('Given cd <homeDir>/sub && cat ../.claude/settings.json, When normalized, Then does not resolve ../.claude against pre-cd cwd', () => {
    const parentOfCwd = path.posix.dirname(cwdRoot);
    const res = MergeGuardR14Driver.runNormalizeCli(`cd ${cwdSub} && cat ../.claude/settings.json`, {
      homeDir: cwdRoot,
      cwd: cwdRoot,
    });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      !res.stripped.includes(`${parentOfCwd}/.claude/settings.json`)
      && !res.norm.includes(`${parentOfCwd}/.claude/settings.json`),
      `Expected ../.claude not resolved against pre-cd cwd, got stripped=${res.stripped} norm=${res.norm}`,
    );
    assert.ok(
      res.stripped.includes('cat ../.claude/settings.json'),
      `Expected relative ../.claude/settings.json preserved, got: ${res.stripped}`,
    );
  });

  it('Given cat **/*.js/../../.claude/settings.json, When normalized, Then does not collapse ** against cwd', () => {
    const res = MergeGuardR14Driver.runNormalizeCli('cat **/*.js/../../.claude/settings.json', {
      homeDir: cwdRoot,
      cwd: cwdRoot,
    });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      !res.stripped.includes(`${cwdRoot}/.claude/settings.json`)
      && !res.norm.includes(`${cwdRoot}/.claude/settings.json`),
      `Expected ** not collapsed against cwd, got stripped=${res.stripped} norm=${res.norm}`,
    );
    assert.ok(
      res.stripped.includes('**/*.js/../../.claude/settings.json'),
      `Expected glob traversal preserved, got: ${res.stripped}`,
    );
  });

  it('Given benign cat a/b/../c.txt, When normalized, Then canonicalizes cleanly (R14-LOW-8 keep-green)', () => {
    const res = MergeGuardR14Driver.runNormalizeCli('cat a/b/../c.txt', {
      homeDir: cwdRoot,
      cwd: cwdRoot,
    });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.equal(res.tag, 'OK', `Expected OK tag, got ${res.tag}`);
    assert.ok(
      res.stripped.includes(`${cwdRoot}/a/c.txt`),
      `Expected benign path canonicalized to ${cwdRoot}/a/c.txt, got: ${res.stripped}`,
    );
  });
});

describe('R14-HIGH-4 & R14-LOW-5: redactCmd residual leaks, extended prefixes/JSON keys, URL keep-green, and ReDoS', () => {
  const redactionCases = [
    { cmd: "curl -E 'cert.pem:s3cr3t", secrets: ['s3cr3t'], keep: ['cert.pem'] },
    { cmd: "curl --cert='cert.pem:s3cr3t", secrets: ['s3cr3t'], keep: ['cert.pem'] },
    { cmd: 'curl -E cert.pem:"my s3cr3t', secrets: ['my', 's3cr3t'], keep: ['cert.pem'] },
    { cmd: "curl -E cert.pem:'my s3cr3t", secrets: ['my', 's3cr3t'], keep: ['cert.pem'] },
    { cmd: 'curl -sE cert.pem:s3cr3t https://x.test', secrets: ['s3cr3t'], keep: ['cert.pem', 'https://x.test'] },
    { cmd: 'curl -u"user:my s3cr3t', secrets: ['my', 's3cr3t'], keep: ['curl'] },
    { cmd: "curl -u'user:my s3cr3t", secrets: ['my', 's3cr3t'], keep: ['curl'] },
    { cmd: 'curl -u \\"u:my s3cr3t', secrets: ['my', 's3cr3t'], keep: ['curl'] },
    { cmd: 'curl -u foo"bar:my s3cr3t', secrets: ['bar', 'my', 's3cr3t'], keep: ['curl'] },
    { cmd: 'curl --user=foo"bar:my s3cr3t', secrets: ['bar', 'my', 's3cr3t'], keep: ['curl'] },
    { cmd: 'curl --oauth2-bearer=foo"bar s3cr3t', secrets: ['bar', 's3cr3t'], keep: ['curl'] },
    { cmd: 'curl --pass=foo"s3cr3t', secrets: ['s3cr3t'], keep: ['curl'] },
    { cmd: 'curl -E "cert.pem:a"s3"cr3t', secrets: ['s3', 'cr3t'], keep: ['cert.pem'] },
    { cmd: 'MY_TOKEN=foo"s3cr3t', secrets: ['s3cr3t'], keep: ['MY_TOKEN='] },
    { cmd: 'curl https://user:p@s3cr3t@example.com/path', secrets: ['user:p', 's3cr3t'], keep: ['example.com/path'] },
    { cmd: 'curl -H Authorization: Bearer s3cr3t', secrets: ['s3cr3t'], keep: ['Authorization:'] },
    { cmd: 'curl -H "Authorization: "s3 cr3t', secrets: ['s3', 'cr3t'], keep: ['Authorization:'] },
    { cmd: 'echo ASIA1234567890ABCDEF', secrets: ['1234567890ABCDEF'], keep: ['ASIA'] },
    { cmd: 'echo AIzaSyABCDEFGH123456', secrets: ['SyABCDEFGH123456'], keep: ['AIza'] },
    { cmd: 'echo sk-proj-abc123def456', secrets: ['abc123def456'], keep: ['sk-proj-'] },
    { cmd: 'echo sk-ant-api03-abc123', secrets: ['api03-abc123'], keep: ['sk-ant-'] },
    { cmd: 'echo glptt-abc123def456', secrets: ['abc123def456'], keep: ['glptt-'] },
    { cmd: 'echo ya29.a0AfH6SMBxyz', secrets: ['a0AfH6SMBxyz'], keep: ['ya29.'] },
    { cmd: 'curl -d \'{"private_key":"s3cr3t"}\' https://x.test', secrets: ['s3cr3t'], keep: ['private_key', 'https://x.test'] },
    { cmd: 'curl -d \'{"accessKey":"s3cr3t"}\' https://x.test', secrets: ['s3cr3t'], keep: ['accessKey', 'https://x.test'] },
    { cmd: 'curl -d \'{"bearer":"s3cr3t"}\' https://x.test', secrets: ['s3cr3t'], keep: ['bearer', 'https://x.test'] },
  ];

  for (const tc of redactionCases) {
    it(`Given ${JSON.stringify(tc.cmd)}, When redacted, Then hides secrets and preserves safe tokens`, () => {
      Round14FixesDsl.assertRedacted(tc.cmd, tc.secrets, tc.keep);
    });
  }

  it('Given escaped header followed by trailing URL, When redacted, Then hides secret and preserves URL', () => {
    Round14FixesDsl.assertRedacted(
      'curl -H \\"Authorization: Bearer s3cr3t\\" https://x.test/api',
      ['s3cr3t'],
      ['https://x.test/api'],
    );
  });

  const redosCases = [
    "curl -E 'cert.pem:" + 'a'.repeat(4000) + ' s3cr3t',
    'curl -u"user:' + '\\"'.repeat(1000) + ' s3cr3t',
    'curl -H "Authorization: "' + 'a'.repeat(4000) + ' s3cr3t',
  ];

  for (const [idx, cmd] of redosCases.entries()) {
    it(`Given R14 redactCmd ReDoS variant #${idx + 1}, When run in child, Then finishes in < 200ms`, () => {
      const res = MergeGuardR14Driver.redactTimedInChild(cmd, 2000);
      assert.equal(res.status, 0, `Expected child exit 0, got status=${res.status}, signal=${res.signal}`);
      const parsed = JSON.parse(res.stdout);
      assert.ok(parsed.elapsed < 200, `Expected redactCmd elapsed < 200ms, took ${parsed.elapsed}ms`);
    });
  }
});

describe('R14-MED-3: scanMask heredoc substitution preserves keepInnerQuotes and trailing separator', () => {
  it(`Given heredoc $(echo "cd") followed by cat ${TILDE}+/../.c*, When normalized, Then does not fuse echo cdcat or collapse ${TILDE}+/../`, () => {
    const cmd = `cat <<EOF\n$(echo "cd")\nEOF\ncat ${TILDE}+/../.c*`;
    const res = MergeGuardR14Driver.runNormalizeCli(cmd, { homeDir: cwdRoot, cwd: cwdSub });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(!res.norm.includes('echo cdcat'), `Expected echo cd not fused with cat, got norm: ${res.norm}`);
    assert.ok(!res.stripped.includes(`${cwdRoot}/.c*`), `Expected ${TILDE}+/../ not collapsed to pre-command cwd, got stripped: ${res.stripped}`);
    assert.ok(res.stripped.includes('/../.c*'), `Expected /../.c* preserved in stripped, got: ${res.stripped}`);
  });
});

describe('R14-LOW-7: --message not skipped by API_SCAN_VALUED while gh/glab CLI keep-green holds', () => {
  it('Given gh api --message repos/o/r/pulls/1/merge -X PUT, When scanned and evaluated, Then keeps endpoint positional and guards command', () => {
    const scan = api.apiArgScan(['--message', 'repos/o/r/pulls/1/merge', '-X', 'PUT'], 'gh');
    assert.deepEqual(scan.pos, ['repos/o/r/pulls/1/merge'], `Expected --message operand to remain positional, got: ${JSON.stringify(scan.pos)}`);
    Round14FixesDsl.assertBothShellAndReadOnlyGuarded('gh api --message repos/o/r/pulls/1/merge -X PUT', true);
  });

  it('Given glab mr -m "/retest" note 39, When evaluated, Then remains unguarded (keep-green)', () => {
    Round14FixesDsl.assertBothShellAndReadOnlyGuarded('glab mr -m "/retest" note 39', false);
  });

  it('Given gh pr merge -m 5, When evaluated, Then remains guarded (keep-green)', () => {
    Round14FixesDsl.assertBothShellAndReadOnlyGuarded('gh pr merge -m 5', true);
  });
});
