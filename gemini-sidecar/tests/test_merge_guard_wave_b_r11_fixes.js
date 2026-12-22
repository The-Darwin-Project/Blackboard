// gemini-sidecar/tests/test_merge_guard_wave_b_r11_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 11
//    codereview remediation (#375 / VMER-2728: R11-CRIT-1..4, R11-HIGH-4..5, R11-HIGH-7,
//    R11-MED-1, R11-MED-3, R11-LOW-1, R11-LOW-3, R11-LOW-7).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: Round11FixesDsl,
//    Layer 3: MergeGuardR11Driver, Layer 4: SUT (merge-guard.js).

'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');
const path = require('node:path');

// =============================================================================
// Layer 4: SUT Target
// =============================================================================
const SIDECAR_DIR = path.resolve(__dirname, '..');
const MERGE_GUARD_PATH = path.join(SIDECAR_DIR, 'hooks', 'merge-guard.js');
const mg = require('../hooks/merge-guard.js');

const TILDE = '~';

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class MergeGuardR11Driver {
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

  static runNormalizeCli(cmd, { homeDir = '/tmp/wave-b-r11-home', cwd = SIDECAR_DIR } = {}) {
    const res = cp.spawnSync(process.execPath, [MERGE_GUARD_PATH, '--normalize'], {
      input: cmd,
      encoding: 'utf8',
      cwd,
      env: { ...process.env, HOME: homeDir, PWD: cwd },
    });
    const parts = (res.stdout || '').split('\0');
    return { status: res.status, tag: parts[0], stripped: parts[1] || '', norm: parts[2] || '', mut: parts[3] || '' };
  }

  static runCliChunkedSplitUtf8(flagArgs, rawStr, splitByteOffset) {
    return new Promise((resolve, reject) => {
      const child = cp.spawn(process.execPath, [MERGE_GUARD_PATH, ...flagArgs], {
        stdio: ['pipe', 'pipe', 'pipe'],
      });
      const outChunks = [];
      let stderr = '';
      child.stdout.on('data', (c) => outChunks.push(c));
      child.stderr.on('data', (c) => { stderr += c.toString('utf8'); });
      child.on('error', reject);
      child.on('close', (status) => {
        resolve({ status, stdout: Buffer.concat(outChunks).toString('utf8'), stderr });
      });
      const buf = Buffer.from(rawStr, 'utf8');
      const chunk1 = buf.subarray(0, splitByteOffset);
      const chunk2 = buf.subarray(splitByteOffset);
      child.stdin.on('error', (err) => {
        if (err && err.code !== 'EPIPE' && err.code !== 'ERR_STREAM_DESTROYED') reject(err);
      });
      child.stdin.write(chunk1, () => {
        setTimeout(() => {
          if (!child.stdin.destroyed && child.stdin.writable) {
            child.stdin.write(chunk2);
            child.stdin.end();
          }
        }, 15);
      });
    });
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class Round11FixesDsl {
  static assertShellGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR11Driver.evaluateShell(cmd),
      expected,
      `Expected shellNeedsGuard(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertReadOnlyHttpGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR11Driver.evaluateReadOnlyHttpMutation(cmd),
      expected,
      `Expected hasReadOnlyHttpMutation(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertBothShellAndReadOnlyGuarded(cmd, expected = true) {
    Round11FixesDsl.assertShellGuarded(cmd, expected);
    Round11FixesDsl.assertReadOnlyHttpGuarded(cmd, expected);
  }

  static assertRedacted(cmd, secrets, preservedTokens = []) {
    const out = MergeGuardR11Driver.redact(cmd);
    for (const secret of secrets) {
      assert.ok(!out.includes(secret), `Expected redactCmd to hide "${secret}", got: ${out}`);
    }
    for (const tok of preservedTokens) {
      assert.ok(out.includes(tok), `Expected redactCmd to preserve "${tok}", got: ${out}`);
    }
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 11 Findings)
// =============================================================================
describe('R11-CRIT-1: sudo -s / sudo -i space-free shell payload guarded across shellNeedsGuard & hasReadOnlyHttpMutation', () => {
  const bothCases = [
    'sudo -s \'true;gi\'"t" -C "/tmp/a;b" merge main',
    'sudo -i \'true;gi\'"t" -C "/tmp/a;b" merge main',
    'sudo -i \'true;cu\'"r"\'l\' -H "X: a;b" -X POST https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of bothCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round11FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given sudo -s \'true;kubectl\' delete pod foo, When evaluated by shellNeedsGuard, Then returns true', () => {
    Round11FixesDsl.assertShellGuarded('sudo -s \'true;kubectl\' delete pod foo', true);
  });
});

describe('R11-CRIT-2: Heredoc <<$\'EOF\' and <<$"EOF" delimiter decoding does not swallow post-EOF commands', () => {
  const cases = [
    'cat <<$\'EOF\'\nhello\nEOF\ncu\'r\'l -H "X: a;b" -X POST https://api.github.com/repos/o/r/pulls/1/merge\n$EOF',
    'cat <<$"EOF"\nhello\nEOF\ngit merge main\n$EOF',
  ];

  for (const cmd of cases) {
    it(`Given ${JSON.stringify(cmd)}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round11FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R11-CRIT-3: su/runuser/script -s <bin> and stdin-fed / non--c invocations guarded fail-closed', () => {
  const bothCases = [
    'su -s /usr/bin/git root merge main',
    'su -s /usr/bin/curl root -X POST https://api.github.com/repos/o/r/pulls/1/merge',
    'echo "git merge main" | su root',
  ];

  for (const cmd of bothCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round11FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  const shellOnlyCases = [
    'echo "git merge main" | runuser root',
    'echo "git merge main" | script -q /dev/null',
    'su -s /bin/sh root -s',
  ];

  for (const cmd of shellOnlyCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard, Then returns true`, () => {
      Round11FixesDsl.assertShellGuarded(cmd, true);
    });
  }
});

describe('R11-CRIT-4: expandHomePrefix / --normalize preserves trailing slash on quote-split home prefixes', () => {
  const homeDir = '/tmp/wave-b-r11-home';
  const cases = [
    `cat ${TILDE}/".claude"/settings.json`,
    'cat $HOME/".claude"/settings.json',
    'cat ${HOME}/".claude"/settings.json',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When normalized via --normalize, Then preserves / between home and .claude`, () => {
      const res = MergeGuardR11Driver.runNormalizeCli(cmd, { homeDir });
      assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
      assert.equal(res.tag, 'OK', `Expected OK tag, got ${res.tag}`);
      assert.ok(
        res.stripped.includes(`${homeDir}/".claude"/settings.json`),
        `Expected stripped to contain ${homeDir}/".claude"/settings.json, got: ${res.stripped}`,
      );
      assert.ok(
        res.norm.includes(`${homeDir}/.claude/settings.json`),
        `Expected norm to contain ${homeDir}/.claude/settings.json, got: ${res.norm}`,
      );
      assert.ok(
        !res.stripped.includes(`${homeDir}.claude`),
        `Expected stripped not to glue .claude onto home basename, got: ${res.stripped}`,
      );
    });
  }
});

describe('R11-HIGH-4, R11-HIGH-5, R11-HIGH-7: Locale $"...", ~+/ ($PWD), and {a,b}/../ canonicalization', () => {
  it('Given $"git" commit -m x, When normalized via --normalize, Then strips leading $ in norm', () => {
    const res = MergeGuardR11Driver.runNormalizeCli('$"git" commit -m x');
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(!res.norm.includes('$git'), `Expected norm not to leave leading $git, got: ${res.norm}`);
    assert.ok(/\bgit\s+commit\s+-m\s+x\b/.test(res.norm), `Expected norm to contain git commit -m x, got: ${res.norm}`);
  });

  it('Given cat ~+/.claude/settings.json, When normalized via --normalize, Then expands ~+/ to PWD', () => {
    const cmd = `cat ${TILDE}+/.claude/settings.json`;
    const res = MergeGuardR11Driver.runNormalizeCli(cmd, { cwd: SIDECAR_DIR });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      res.stripped.includes(`${SIDECAR_DIR}/.claude/settings.json`),
      `Expected stripped to expand ${TILDE}+/ to ${SIDECAR_DIR}/.claude/settings.json, got: ${res.stripped}`,
    );
  });

  it('Given cat {a,b}/../.claude/settings.json, When normalized via --normalize, Then collapses .. traversal', () => {
    const res = MergeGuardR11Driver.runNormalizeCli('cat {a,b}/../.claude/settings.json');
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      !res.stripped.includes('/../'),
      `Expected stripped to collapse /../ in {a,b}/../.claude/settings.json, got: ${res.stripped}`,
    );
    assert.ok(
      res.stripped.includes('.claude/settings.json'),
      `Expected stripped to contain .claude/settings.json, got: ${res.stripped}`,
    );
  });

  it('Given cat ${HOME:0}/foo/../.claude/settings.json, When normalized via --normalize, Then still preserves ${HOME:0}/', () => {
    const res = MergeGuardR11Driver.runNormalizeCli('cat ${HOME:0}/foo/../.claude/settings.json');
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      res.stripped.includes('${HOME:0}/'),
      `Expected stripped to preserve \${HOME:0}/, got: ${res.stripped}`,
    );
  });
});

describe('R11-MED-1, R11-MED-3, R11-LOW-1: redactCmd glued suffix, closed escHdrRe output, and no O(N^2) stall', () => {
  it('Given curl -H "Authorization: Bearer "s3cr3t https://x.com, When redacted, Then masks s3cr3t and preserves URL', () => {
    Round11FixesDsl.assertRedacted(
      'curl -H "Authorization: Bearer "s3cr3t https://x.com',
      ['s3cr3t'],
      ['https://x.com'],
    );
  });

  it('Given bash -c with closed \\"Authorization: Bearer my secret\\", When redacted, Then masks secret and preserves URL', () => {
    Round11FixesDsl.assertRedacted(
      'bash -c "curl -H \\"Authorization: Bearer my secret\\" https://x.com"',
      ['secret', 'my secret'],
      ['https://x.com'],
    );
  });

  it('Given bash -c with nested \\\\\\" inside \\"Authorization: ...\\", When redacted, Then masks nested secret and preserves URL', () => {
    Round11FixesDsl.assertRedacted(
      'bash -c "curl -H \\"Authorization: Bearer my \\\\\\"sec ret\\\\\\"\\" https://x.com"',
      ['sec', 'ret'],
      ['https://x.com'],
    );
  });

  it('Given curl -H "Authorization: + 1000x \\" + s3cr3t, When redacted in child, Then completes in < 300ms', () => {
    const cmd = 'curl -H "Authorization: ' + '\\"'.repeat(1000) + ' s3cr3t';
    const res = MergeGuardR11Driver.redactTimedInChild(cmd, 2500);
    assert.equal(
      res.status,
      0,
      `Expected redactCmd to complete within 2500ms (status=${res.status}, signal=${res.signal})`,
    );
    const parsed = JSON.parse(res.stdout);
    assert.ok(parsed.elapsed < 300, `Expected redactCmd elapsed < 300ms, took ${parsed.elapsed}ms`);
  });
});

describe('R11-LOW-3 & R11-LOW-7: scanMask \\\\\\r in ${...}, su +x -c, and split multibyte UTF-8 stdin', () => {
  it('Given echo ${X\\\\\\rY} with backslash-CR inside ${...}, When normalized via --normalize, Then replaces \\r with _', () => {
    const res = MergeGuardR11Driver.runNormalizeCli('echo ${X\\\rY}');
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(!res.norm.includes('\r'), `Expected norm not to retain raw CR, got: ${JSON.stringify(res.norm)}`);
    assert.ok(res.norm.includes('${X_Y}'), `Expected norm to contain \${X_Y}, got: ${JSON.stringify(res.norm)}`);
  });

  it('Given su +x -c "git merge main", When evaluated by shellNeedsGuard, Then returns true', () => {
    Round11FixesDsl.assertShellGuarded('su +x -c "git merge main"', true);
  });

  it('Given multi-chunk stdin splitting a 4-byte UTF-8 rune across chunks, When sent to --json, --redact, and --hook, Then preserves UTF-8 without U+FFFD', async () => {
    const marker = '🚀';
    const payload = JSON.stringify({ tool_name: 'Bash', tool_input: { command: `echo ${marker} ok` } });
    const payloadBuf = Buffer.from(payload, 'utf8');
    const markerOffset = payloadBuf.indexOf(Buffer.from(marker, 'utf8'));
    assert.ok(markerOffset > 0);

    const jsonRes = await MergeGuardR11Driver.runCliChunkedSplitUtf8(['--json'], payload, markerOffset + 2);
    assert.equal(jsonRes.status, 0, `Expected --json exit 0, got ${jsonRes.status}`);
    const parsed = JSON.parse(jsonRes.stdout);
    assert.equal(parsed.cmd, `echo ${marker} ok`, `Expected --json cmd to preserve UTF-8, got: ${parsed.cmd}`);

    const hookRes = await MergeGuardR11Driver.runCliChunkedSplitUtf8(['--hook'], payload, markerOffset + 2);
    assert.equal(hookRes.status, 0, `Expected --hook exit 0, got ${hookRes.status}`);
    assert.ok(hookRes.stdout.includes(`echo ${marker} ok`), `Expected --hook output to preserve UTF-8, got: ${hookRes.stdout}`);

    const redactInput = `curl -H "Authorization: Bearer s3cr3t" https://x.com/${marker}`;
    const redactBuf = Buffer.from(redactInput, 'utf8');
    const redactMarkerOffset = redactBuf.indexOf(Buffer.from(marker, 'utf8'));
    const redactRes = await MergeGuardR11Driver.runCliChunkedSplitUtf8(['--redact'], redactInput, redactMarkerOffset + 2);
    assert.equal(redactRes.status, 0, `Expected --redact exit 0, got ${redactRes.status}`);
    assert.ok(redactRes.stdout.includes(marker), `Expected --redact output to preserve ${marker}, got: ${redactRes.stdout}`);
    assert.ok(!redactRes.stdout.includes('s3cr3t'), `Expected --redact output to hide secret, got: ${redactRes.stdout}`);
  });
});
