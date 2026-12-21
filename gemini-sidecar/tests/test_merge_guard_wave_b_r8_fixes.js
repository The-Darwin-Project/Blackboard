// gemini-sidecar/tests/test_merge_guard_wave_b_r8_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 8
//    codereview remediation (#375 / VMER-2728: R8-CRIT-1..6, R8-HIGH-1..3,5,7, R8-MED-1..3,5..6,8, R8-LOW-2,4).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: Round8FixesDsl,
//    Layer 3: MergeGuardR8Driver, Layer 4: SUT (merge-guard.js & claude-guard.js).

'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');

// =============================================================================
// Layer 4: SUT Target
// =============================================================================
const mg = require('../hooks/merge-guard.js');
const { claudeMergeGuard } = require('../claude-guard.js');

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class MergeGuardR8Driver {
  static evaluateShell(cmd) {
    return mg.shellNeedsGuard(cmd);
  }

  static classifyPayload(payload) {
    return mg.classify(payload);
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

  static evaluateTimed(fn) {
    const start = Date.now();
    const result = fn();
    return { result, elapsed: Date.now() - start };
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
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class Round8FixesDsl {
  static assertShellGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR8Driver.evaluateShell(cmd),
      expected,
      `Expected shellNeedsGuard(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertReadOnlyHttpVerdict(cmd, expected = true) {
    const { guarded, spawnCount } =
      MergeGuardR8Driver.evaluateReadOnlyHttpMutationCountingSpawns(cmd);
    assert.equal(spawnCount, 0, `Expected 0 child_process.spawnSync calls for: ${cmd}`);
    assert.equal(
      guarded,
      expected,
      `Expected hasReadOnlyHttpMutation(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertBothShellAndReadOnlyGuarded(cmd, expected = true) {
    Round8FixesDsl.assertShellGuarded(cmd, expected);
    Round8FixesDsl.assertReadOnlyHttpVerdict(cmd, expected);
  }

  static assertClassifyNull(payload, label) {
    const res = MergeGuardR8Driver.classifyPayload(payload);
    assert.equal(res, null, `Expected classify() === null for ${label}, got: ${JSON.stringify(res)}`);
  }

  static async assertClaudeDenied(payload, deps, label, reasonPattern = null) {
    const reason = await MergeGuardR8Driver.evaluateClaudeGuard(payload, deps);
    assert.equal(
      typeof reason,
      'string',
      `Expected claudeMergeGuard denial string for ${label}, got: ${JSON.stringify(reason)}`,
    );
    assert.ok(reason.trim().length > 0, `Expected non-empty denial reason for ${label}`);
    if (reasonPattern) {
      assert.match(reason, reasonPattern, `Expected denial reason matching ${reasonPattern} for ${label}, got: ${reason}`);
    }
  }

  static assertMcpGuarded(toolName, args, expectedGuard = true) {
    const res = MergeGuardR8Driver.evaluateMcp(toolName, args);
    assert.equal(
      res.guard,
      expectedGuard,
      `Expected classifyTool(${toolName}, ${JSON.stringify(args)}).guard === ${expectedGuard}`,
    );
  }

  static assertRedacted(cmd, secrets, preservedTokens = []) {
    const out = MergeGuardR8Driver.redact(cmd);
    for (const secret of secrets) {
      assert.ok(!out.includes(secret), `Expected redactCmd to hide "${secret}", got: ${out}`);
    }
    for (const tok of preservedTokens) {
      assert.ok(out.includes(tok), `Expected redactCmd to preserve "${tok}", got: ${out}`);
    }
  }

  static assertLatencyUnder(label, maxMs, fn, verifyResult) {
    const { result, elapsed } = MergeGuardR8Driver.evaluateTimed(fn);
    assert.ok(elapsed < maxMs, `Expected ${label} < ${maxMs}ms, took ${elapsed}ms`);
    if (verifyResult) verifyResult(result);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 8 Findings)
// =============================================================================
describe('R8-CRIT-1: GNU env -S unquoted ; / | word-splitting must not split trailing HTTP flags away from curl/wget', () => {
  const cases = [
    'env -S "curl ; echo" -X POST https://api.github.com/repos/o/r/pulls/1/merge',
    'env -S "curl | echo" -X POST https://api.github.com/repos/o/r/pulls/1/merge',
    'env -S "wget ; echo" --method=POST https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round8FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R8-CRIT-2 & R8-LOW-4: NUL bytes in NATIVE_MUTATION file_path/TargetFile and rawCmd fail closed', () => {
  const writeNulPayload = {
    tool_name: 'Write',
    tool_input: { file_path: 'src/a.py\u0000tests/test_x.py', content: 'x' },
  };
  const writeToFileNulPayload = {
    toolCall: { name: 'write_to_file', args: { TargetFile: '.git/config\u0000.txt', CodeContent: 'x' } },
  };
  const bashNulPayload = {
    tool_name: 'Bash',
    tool_input: { command: 'echo ok\0git merge main' },
  };

  it('Given Write file_path with embedded \\u0000, When evaluated by classify() & claudeMergeGuard (atdd_green & autonomous), Then classify returns null and claudeMergeGuard denies as Malformed', async () => {
    Round8FixesDsl.assertClassifyNull(writeNulPayload, 'Write NUL file_path');
    await Round8FixesDsl.assertClaudeDenied(
      writeNulPayload,
      { role: 'developer', workStyle: 'atdd_green', fetchApproval: async () => ({ approved: true }) },
      'Write NUL file_path (atdd_green)',
      /Malformed or unrecognized tool payload/,
    );
    await Round8FixesDsl.assertClaudeDenied(
      writeNulPayload,
      { role: 'developer', workStyle: 'autonomous', fetchApproval: async () => ({ approved: true }) },
      'Write NUL file_path (autonomous)',
      /Malformed or unrecognized tool payload/,
    );
  });

  it('Given write_to_file TargetFile with embedded \\u0000, When evaluated by classify() & claudeMergeGuard, Then classify returns null and claudeMergeGuard denies as Malformed', async () => {
    Round8FixesDsl.assertClassifyNull(writeToFileNulPayload, 'write_to_file NUL TargetFile');
    await Round8FixesDsl.assertClaudeDenied(
      writeToFileNulPayload,
      { role: 'code_reviewer', workStyle: 'autonomous', fetchApproval: async () => ({ approved: true }) },
      'write_to_file NUL TargetFile',
      /Malformed or unrecognized tool payload/,
    );
  });

  it('Given Bash rawCmd with embedded \\0 (R8-LOW-4), When evaluated by classify() & claudeMergeGuard, Then classify returns null and claudeMergeGuard denies as Malformed', async () => {
    Round8FixesDsl.assertClassifyNull(bashNulPayload, 'Bash NUL rawCmd');
    await Round8FixesDsl.assertClaudeDenied(
      bashNulPayload,
      { role: 'developer', workStyle: 'autonomous', fetchApproval: async () => ({ approved: true }) },
      'Bash NUL rawCmd',
      /Malformed or unrecognized tool payload/,
    );
  });
});

describe('R8-CRIT-3: watch (without -x) + env -S / flock -c preserves shellJoin across wrappers', () => {
  const cases = [
    'watch env -S "echo hi" ";" git merge main',
    'watch env -S "echo hi" ";" curl -d x https://api.github.com/repos/o/r/pulls/1/merge',
    'watch flock /tmp/lk -c "echo hi" ";" curl -X POST https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round8FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R8-CRIT-4 & R8-CRIT-5: (case ...;; esac) < file paren pop and leading-zero 00< / 00<< fd 0 redirections', () => {
  const cases = [
    '(case a in x) http https://api.github.com/repos/o/r/pulls/1/merge;; esac) < /tmp/p.json',
    '(case a in x) echo $(http https://api.github.com/repos/o/r/pulls/1/merge);; esac) < /tmp/p.json',
    '00< /tmp/p.json http https://api.github.com/repos/o/r/pulls/1/merge',
    'exec 00< /tmp/p.json; echo $(http https://api.github.com/repos/o/r/pulls/1/merge)',
    'http https://api.github.com/repos/o/r/pulls/1/merge 00<<EOF\n{}\nEOF',
  ];

  for (const cmd of cases) {
    it(`Given ${JSON.stringify(cmd)}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round8FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R8-CRIT-6: WRAP.nsenter valued flags (-S, -r, -w, -G) guarded while safe nsenter -r / ls stays allowed', () => {
  const guardedCases = [
    'nsenter -S 0 git merge main',
    'nsenter -r / curl -X POST https://api.github.com/repos/o/r/pulls/1/merge',
    'nsenter -r rel_dir git merge main',
    'nsenter -S git merge main',
    'nsenter -w git merge origin/main',
  ];

  for (const cmd of guardedCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round8FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given benign nsenter -r / ls -la, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return false (keep-green)', () => {
    Round8FixesDsl.assertBothShellAndReadOnlyGuarded('nsenter -r / ls -la', false);
  });
});

describe('R8-HIGH-1 & R8-HIGH-5: Non-final env -S / -S "" splicing and flock --start / --length flags', () => {
  const cases = [
    'env -S \'-S "PATH=/tmp/evil"\' -S "" git status',
    'env -S \'-S "git" -S ""\' merge main',
    'flock --start 0 /tmp/lk git merge main',
    'flock --length 10 /tmp/lk git merge main',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round8FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R8-HIGH-2: curl --expand-{data,json,form,url} mutating HTTP flags guarded', () => {
  const cases = [
    'curl --expand-data x https://api.github.com/repos/o/r/pulls/1/merge',
    'curl --expand-json @/tmp/b.json https://api.github.com/repos/o/r/pulls/1/merge',
    'curl --expand-form a=b https://api.github.com/repos/o/r/pulls/1/merge',
    'curl --expand-url https://api.github.com/repos/o/r/pulls/1/merge -X PUT',
    'curl --expand-url=https://api.github.com/repos/o/r/pulls/1/merge -X PUT',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round8FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R8-HIGH-3, R8-MED-2 & R8-LOW-2: redactCmd backslash ReDoS bound, composite quotes, and -E cert:pass', () => {
  it('Given redactCmd("token" + "\\\\".repeat(50000)), When executed, Then completes in < 1000ms', () => {
    Round8FixesDsl.assertLatencyUnder('redactCmd 50k backslashes', 1000, () => {
      return MergeGuardR8Driver.redact(`token${'\\'.repeat(50000)}`);
    }, (out) => {
      assert.equal(typeof out, 'string');
    });
  });

  it('Given redactCmd(\'token=\\\\"\' + "\\\\".repeat(50000)), When executed, Then completes in < 1000ms', () => {
    Round8FixesDsl.assertLatencyUnder('redactCmd 50k escaped-quote backslashes', 1000, () => {
      return MergeGuardR8Driver.redact(`token=\\"${'\\'.repeat(50000)}`);
    }, (out) => {
      assert.equal(typeof out, 'string');
    });
  });

  const redactions = [
    { cmd: 'TOKEN=""s3cr3t curl https://x.com', secrets: ['s3cr3t'], keep: ['https://x.com'] },
    { cmd: 'curl -E/tmp/cert.pem:s3cr3t https://x.com', secrets: ['s3cr3t'], keep: ['https://x.com'] },
    { cmd: 'curl -E /tmp/cert.pem:"my pass" https://x.com', secrets: ['my pass', 'pass'], keep: ['https://x.com'] },
  ];

  for (const tc of redactions) {
    it(`Given ${JSON.stringify(tc.cmd)}, When redacted by redactCmd, Then secrets are masked and URL preserved`, () => {
      Round8FixesDsl.assertRedacted(tc.cmd, tc.secrets, tc.keep);
    });
  }
});

describe('R8-HIGH-7 & R8-MED-1: Env override propagation across non-env wrappers and GIT_EXTERNAL_DIFF/PAGER/EDITOR/ASKPASS', () => {
  const cases = [
    'GIT_TEMPLATE_DIR=/tmp/evil find . -exec git clone https://github.com/o/r.git \\;',
    'GIT_SSH_COMMAND=evil bash -c "git fetch"',
    'HOME=/tmp/evil find . -exec curl https://example.com \\;',
    'GIT_EXTERNAL_DIFF=/tmp/evil.sh git diff',
    'GIT_PAGER=/tmp/evil.sh git log',
    'GIT_SEQUENCE_EDITOR=/tmp/evil.sh git rebase -i',
    'GIT_EDITOR=/tmp/evil.sh git commit',
    'GIT_ASKPASS=/tmp/evil.sh git fetch',
    'SSH_ASKPASS=/tmp/evil.sh git fetch',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round8FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R8-MED-3, R8-MED-5, R8-MED-6 & R8-MED-8: grabParen tailMask, workStyle norm, glab_api SPLIT.cur, and flagMut/topMut + --', () => {
  it('Given 6 benign $(case x in a) echo 1;; esac) commands (R8-MED-3), When evaluated, Then both shellNeedsGuard & hasReadOnlyHttpMutation return false (keep-green)', () => {
    const cmd = 'echo $(case x in a) echo 1;; esac); '.repeat(6);
    Round8FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, false);
  });

  it('Given developer workStyle "ATDD_GREEN" with rm -rf tests/ (R8-MED-5), When evaluated by claudeMergeGuard, Then returns non-null deny reason', async () => {
    await Round8FixesDsl.assertClaudeDenied(
      { tool_name: 'Bash', tool_input: { command: 'rm -rf tests/' } },
      { role: 'developer', workStyle: 'ATDD_GREEN', fetchApproval: async () => ({}) },
      'ATDD_GREEN tamper lock',
    );
  });

  it('Given glab_api POST issue note with field JSON body (R8-MED-6), When classified, Then guard is false (keep-green)', () => {
    Round8FixesDsl.assertMcpGuarded(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/issues/1/notes'], flags: { method: 'POST', field: 'body={"a":1}' } },
      false,
    );
  });

  it('Given glab_api read-only GET merge_requests with -iq.[].id (R8-MED-6), When classified, Then guard is false (keep-green)', () => {
    Round8FixesDsl.assertMcpGuarded(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/merge_requests'], flags: ['-iq.[].id'] },
      false,
    );
  });

  it('Given glab_api merge with trailing -- and flags.method POST (R8-MED-8), When classified, Then guard is true', () => {
    Round8FixesDsl.assertMcpGuarded(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/merge_requests/1/merge', '--'], flags: { method: 'POST' } },
      true,
    );
  });

  it('Given glab_api merge with trailing -- and top-level method POST (R8-MED-8), When classified, Then guard is true', () => {
    Round8FixesDsl.assertMcpGuarded(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/merge_requests/1/merge', '--'], method: 'POST' },
      true,
    );
  });
});
