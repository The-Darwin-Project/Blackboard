// gemini-sidecar/tests/test_merge_guard_wave_b_r10_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 10
//    codereview remediation (#375 / VMER-2728: R10-CRIT-1..4, R10-HIGH-2..3, R10-MED-1..2, R10-LOW-2,5).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: Round10FixesDsl,
//    Layer 3: MergeGuardR10Driver, Layer 4: SUT (merge-guard.js, merge-guard-api.js, claude-guard.js).

'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');
const path = require('node:path');

// =============================================================================
// Layer 4: SUT Target
// =============================================================================
const MERGE_GUARD_PATH = path.resolve(__dirname, '..', 'hooks', 'merge-guard.js');
const mg = require('../hooks/merge-guard.js');
const api = require('../hooks/merge-guard-api.js');
const { claudeMergeGuard } = require('../claude-guard.js');

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class MergeGuardR10Driver {
  static evaluateShell(cmd) {
    return mg.shellNeedsGuard(cmd);
  }

  static evaluateReadOnlyHttpMutationCountingSpawns(cmd) {
    const origSpawnSync = cp.spawnSync;
    let spawnCount = 0;
    cp.spawnSync = (...args) => {
      spawnCount += 1;
      return origSpawnSync.apply(cp, args);
    };
    try {
      const guarded = mg.hasReadOnlyHttpMutation(cmd);
      return { guarded, spawnCount };
    } finally {
      cp.spawnSync = origSpawnSync;
    }
  }

  static evaluateApiShell(bin, rest) {
    return api.apiShellGuard(bin, rest);
  }

  static evaluateMcp(toolName, args) {
    return mg.classifyTool(toolName, args);
  }

  static evaluateClaudeGuard(payload, deps) {
    return claudeMergeGuard(payload, deps);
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

  static runNormalizeCli(cmd, homeDir = '/tmp/wave-b-r10-home') {
    const res = cp.spawnSync(process.execPath, [MERGE_GUARD_PATH, '--normalize'], {
      input: cmd,
      encoding: 'utf8',
      env: { ...process.env, HOME: homeDir },
    });
    const parts = (res.stdout || '').split('\0');
    return { status: res.status, tag: parts[0], stripped: parts[1] || '', norm: parts[2] || '', mut: parts[3] || '' };
  }

  static runJsonCli(rawBuf) {
    return cp.spawnSync(process.execPath, [MERGE_GUARD_PATH, '--json'], {
      input: rawBuf,
      encoding: 'utf8',
    });
  }

  static checkNulByte(val) {
    return mg.containsNulByte(val);
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class Round10FixesDsl {
  static assertShellGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR10Driver.evaluateShell(cmd),
      expected,
      `Expected shellNeedsGuard(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertReadOnlyHttpVerdict(cmd, expected = true) {
    const { guarded, spawnCount } =
      MergeGuardR10Driver.evaluateReadOnlyHttpMutationCountingSpawns(cmd);
    assert.equal(spawnCount, 0, `Expected 0 child_process.spawnSync calls for: ${cmd}`);
    assert.equal(
      guarded,
      expected,
      `Expected hasReadOnlyHttpMutation(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertBothShellAndReadOnlyGuarded(cmd, expected = true) {
    Round10FixesDsl.assertShellGuarded(cmd, expected);
    Round10FixesDsl.assertReadOnlyHttpVerdict(cmd, expected);
  }

  static assertRedactFast(cmd, maxMs = 200) {
    const res = MergeGuardR10Driver.redactTimedInChild(cmd, 2500);
    assert.equal(
      res.status,
      0,
      `Expected redactCmd(${JSON.stringify(cmd.slice(0, 24))}...) to finish within 2500ms without timeout/ReDoS (status=${res.status}, signal=${res.signal})`,
    );
    const parsed = JSON.parse(res.stdout);
    assert.ok(
      parsed.elapsed < maxMs,
      `Expected redactCmd elapsed < ${maxMs}ms, took ${parsed.elapsed}ms`,
    );
  }

  static assertRedacted(cmd, secrets, preservedTokens = []) {
    const out = MergeGuardR10Driver.redact(cmd);
    for (const secret of secrets) {
      assert.ok(!out.includes(secret), `Expected redactCmd to hide "${secret}", got: ${out}`);
    }
    for (const tok of preservedTokens) {
      assert.ok(out.includes(tok), `Expected redactCmd to preserve "${tok}", got: ${out}`);
    }
  }

  static async assertClaudeDenied(payload, deps, label, reasonPattern) {
    const reason = await MergeGuardR10Driver.evaluateClaudeGuard(payload, deps);
    assert.equal(
      typeof reason,
      'string',
      `Expected claudeMergeGuard denial string for ${label}, got: ${JSON.stringify(reason)}`,
    );
    assert.match(reason, reasonPattern, `Expected denial matching ${reasonPattern} for ${label}, got: ${reason}`);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 10 Findings)
// =============================================================================
describe('R10-CRIT-1: expandHomePrefix / --normalize preserves leading dot on ${HOME}/.* paths', () => {
  const homeDir = '/tmp/wave-b-r10-home';
  const dotPaths = [
    '.claude/settings.json',
    '.ssh/id_rsa',
    '.git-credentials',
    '.aws/credentials',
  ];

  for (const rel of dotPaths) {
    const cmd = `cat \${HOME}/${rel}`;
    it(`Given ${cmd}, When normalized via --normalize, Then preserves leading dot in ${homeDir}/${rel}`, () => {
      const res = MergeGuardR10Driver.runNormalizeCli(cmd, homeDir);
      assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
      assert.equal(res.tag, 'OK', `Expected OK tag, got ${res.tag}`);
      assert.ok(
        res.stripped.includes(`${homeDir}/${rel}`),
        `Expected stripped to contain ${homeDir}/${rel}, got: ${res.stripped}`,
      );
      assert.ok(
        res.norm.includes(`${homeDir}/${rel}`),
        `Expected norm to contain ${homeDir}/${rel}, got: ${res.norm}`,
      );
    });
  }
});

describe('R10-CRIT-2: Here-string <<< must not be misparsed as << heredoc across shellNeedsGuard & hasReadOnlyHttpMutation', () => {
  const bothCases = [
    'cat <<<EOF\ngit merge main\nEOF',
    'cat <<<EOF\ncurl -X POST https://api.github.com/repos/o/r/pulls/1/merge\nEOF',
  ];

  for (const cmd of bothCases) {
    it(`Given ${JSON.stringify(cmd)}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round10FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given "cat <<<EOF\\nkubectl delete pod foo\\nEOF", When evaluated by shellNeedsGuard, Then returns true', () => {
    Round10FixesDsl.assertShellGuarded('cat <<<EOF\nkubectl delete pod foo\nEOF', true);
  });
});

describe('R10-CRIT-3: GNU env -a / --argv0 wrapper flags stripped across shellNeedsGuard & hasReadOnlyHttpMutation', () => {
  const bothCases = [
    'env -a fake git merge main',
    'env --argv0 fake git merge main',
    'env -a fake curl -X POST https://api.github.com/repos/o/r/pulls/1/merge',
    'env -S "-a fake git merge main"',
  ];

  for (const cmd of bothCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round10FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given env -a fake kubectl delete pod foo, When evaluated by shellNeedsGuard, Then returns true', () => {
    Round10FixesDsl.assertShellGuarded('env -a fake kubectl delete pod foo', true);
  });
});

describe('R10-CRIT-4: runuser POSIX +option (+x, +e) before -c unwraps shell payload', () => {
  const cases = [
    'runuser root -- +x -c "git merge main"',
    'runuser root +x -c "git merge main"',
    'runuser - root -- +e -c "git merge main"',
    'runuser root -- +x -c "curl -X POST https://api.github.com/repos/o/r/pulls/1/merge"',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round10FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R10-HIGH-2: redactCmd finishes in < 200ms without exponential O(2^N) ReDoS on unclosed escaped quotes', () => {
  const redosVectors = [
    { label: '\\"Authorization: + 35x a', cmd: '\\"Authorization: ' + 'a'.repeat(35) },
    { label: "\\'Authorization: + 35x a", cmd: "\\'Authorization: " + 'a'.repeat(35) },
    { label: 'Authorization=\\" + 35x a', cmd: 'Authorization=\\"' + 'a'.repeat(35) },
  ];

  for (const vec of redosVectors) {
    it(`Given ${vec.label}, When redacted by redactCmd, Then completes in < 200ms`, () => {
      Round10FixesDsl.assertRedactFast(vec.cmd, 200);
    });
  }
});

describe('R10-HIGH-3: glab api MR notes -- post-separator file/dynamic payload guarded in shell & MCP', () => {
  it('Given apiShellGuard glab api MR notes with -- --input /tmp/note.txt, When evaluated, Then returns true', () => {
    assert.equal(
      MergeGuardR10Driver.evaluateApiShell('glab', ['api', 'projects/1/merge_requests/5/notes', '-X', 'POST', '--', '--input', '/tmp/note.txt']),
      true,
    );
  });

  it('Given classifyTool mcp__GitLab__glab_api MR notes with -- --input /tmp/note.txt, When evaluated, Then guard is true', () => {
    const res = MergeGuardR10Driver.evaluateMcp('mcp__GitLab__glab_api', {
      args: ['projects/1/merge_requests/5/notes', '-X', 'POST', '--', '--input', '/tmp/note.txt'],
    });
    assert.equal(res.guard, true, `Expected guard === true, got ${JSON.stringify(res)}`);
  });

  it('Given apiShellGuard glab api MR notes with -- -F body=@/tmp/p, When evaluated, Then returns true', () => {
    assert.equal(
      MergeGuardR10Driver.evaluateApiShell('glab', ['api', 'projects/1/merge_requests/5/notes', '-X', 'POST', '--', '-F', 'body=@/tmp/p']),
      true,
    );
  });

  it('Given shellNeedsGuard glab api MR notes with -- -f "body=$X", When evaluated, Then returns true', () => {
    Round10FixesDsl.assertShellGuarded('glab api projects/1/merge_requests/5/notes -X POST -- -f "body=$X"', true);
  });
});

describe('R10-MED-1 & R10-MED-2: redactCmd suffixed secret env / escaped creds & canonicalizePaths colon split', () => {
  it('Given AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI curl https://x.com, When redacted, Then masks secret and preserves URL', () => {
    Round10FixesDsl.assertRedacted(
      'AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI curl https://x.com',
      ['wJalrXUtnFEMI'],
      ['https://x.com'],
    );
  });

  it('Given bash -c "curl -u \\"user:my secret\\" https://x.com", When redacted, Then masks secret and preserves URL', () => {
    Round10FixesDsl.assertRedacted(
      'bash -c "curl -u \\"user:my secret\\" https://x.com"',
      ['secret', 'my secret'],
      ['https://x.com'],
    );
  });

  it('Given cat ${HOME:0}/foo/../.claude/settings.json, When normalized via --normalize, Then does not resolve around :', () => {
    const res = MergeGuardR10Driver.runNormalizeCli('cat ${HOME:0}/foo/../.claude/settings.json');
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      res.stripped.includes('${HOME:0}/'),
      `Expected stripped to preserve \${HOME:0}/ without resolving around :, got: ${res.stripped}`,
    );
    assert.ok(
      !res.stripped.includes(process.cwd()),
      `Expected stripped not to inject cwd into \${HOME:0}: ${res.stripped}`,
    );
  });
});

describe('R10-LOW-2 & R10-LOW-5: mcp__github__api gh parity, cwd/object-key NUL rejection, --json NUL, and flock redir', () => {
  it('Given mcp__github__api merge call, When evaluated by classifyTool, Then guard is true', () => {
    const res = MergeGuardR10Driver.evaluateMcp('mcp__github__api', {
      args: ['repos/o/r/pulls/1/merge', '-X', 'PUT'],
    });
    assert.equal(res.guard, true, `Expected guard === true, got ${JSON.stringify(res)}`);
  });

  it('Given mcp__github__api with -p preview flag on POST and object-form p, When evaluated by classifyTool, Then matches mcp__gh__api (gh semantics)', () => {
    const postPreview = MergeGuardR10Driver.evaluateMcp('mcp__github__api', {
      args: ['-p', 'repos/o/r/issues/1', '-X', 'POST'],
    });
    assert.equal(postPreview.guard, true, `Expected gh -p preview POST without target to guard, got ${JSON.stringify(postPreview)}`);

    const objPreview = MergeGuardR10Driver.evaluateMcp('mcp__github__api', {
      p: 'squirrel-girl',
      args: ['repos/o/r/issues/1'],
    });
    assert.deepEqual(
      objPreview,
      { guard: false, readok: true, guardCategory: null },
      `Expected mcp__github__api object p preview to match mcp__gh__api readok=true`,
    );
  });

  it('Given payload.cwd containing NUL byte, When evaluated by claudeMergeGuard (Bash & Read), Then rejects as Malformed', async () => {
    const deps = { role: 'developer', workStyle: 'autonomous', fetchApproval: async () => ({ approved: true }) };
    await Round10FixesDsl.assertClaudeDenied(
      { tool_name: 'Bash', tool_input: { command: 'echo ok' }, cwd: '/tmp/a\0b' },
      deps,
      'Bash NUL cwd',
      /Malformed or unrecognized tool payload/,
    );
    await Round10FixesDsl.assertClaudeDenied(
      { tool_name: 'Read', tool_input: { file_path: 'a.js' }, cwd: '/tmp/a\0b' },
      deps,
      'Read NUL cwd',
      /Malformed or unrecognized tool payload/,
    );
  });

  it('Given raw 0x00 byte in --json CLI stdin, When spawned, Then outputs null', () => {
    const buf = Buffer.from('{"tool_name":"Bash","tool_input":{"command":"git status"}}\0', 'utf8');
    const res = MergeGuardR10Driver.runJsonCli(buf);
    assert.equal(res.status, 0, `Expected --json exit 0, got ${res.status}`);
    assert.equal(res.stdout.trim(), 'null', `Expected null output for raw 0x00, got: ${res.stdout}`);
  });

  it("Given flock /tmp/lk -c 'http https://api.github.com/repos/o/r/pulls/1/merge < /tmp/p.json', When evaluated, Then both shellNeedsGuard & hasReadOnlyHttpMutation return true", () => {
    Round10FixesDsl.assertBothShellAndReadOnlyGuarded(
      "flock /tmp/lk -c 'http https://api.github.com/repos/o/r/pulls/1/merge < /tmp/p.json'",
      true,
    );
  });

  it('Given object with NUL byte inside key, When checked by containsNulByte, Then returns true', () => {
    assert.equal(MergeGuardR10Driver.checkNulByte({ ['a\0b']: 'x' }), true);
  });
});
