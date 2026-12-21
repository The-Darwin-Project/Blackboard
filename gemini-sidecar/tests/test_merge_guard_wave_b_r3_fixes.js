// gemini-sidecar/tests/test_merge_guard_wave_b_r3_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 3
//    codereview remediation (#375 / VMER-2728: R3-CRIT-1..4, R3-HIGH-1..2,4..8, R3-MED-4..6, R3-LOW-6).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: Round3FixesDsl,
//    Layer 3: MergeGuardR3Driver (with child_process.spawnSync spy), Layer 4: SUT (merge-guard.js & merge-guard-api.js).

'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');

// =============================================================================
// Layer 4: SUT Target
// =============================================================================
const mg = require('../hooks/merge-guard.js');
const api = require('../hooks/merge-guard-api.js');

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class MergeGuardR3Driver {
  static evaluateShell(cmd) {
    return mg.shellNeedsGuard(cmd);
  }

  static evaluateBashClassify(cmd) {
    return mg.classify({ tool_name: 'Bash', tool_input: { command: cmd } });
  }

  static evaluateMcp(toolName, args) {
    return mg.classifyTool(toolName, args);
  }

  static evaluateUnsafeDynamicTarget(target, assignedValues) {
    return api.isUnsafeDynamicApiTarget(target, assignedValues);
  }

  static evaluateHasOpaqueTarget(args) {
    return api.hasOpaqueTarget(args);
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
class Round3FixesDsl {
  static assertShellGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR3Driver.evaluateShell(cmd),
      expected,
      `Expected shellNeedsGuard(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertReadOnlyHttpVerdict(cmd, expected) {
    const { guarded, spawnCount } =
      MergeGuardR3Driver.evaluateReadOnlyHttpMutationCountingSpawns(cmd);
    assert.equal(spawnCount, 0, `Expected 0 child_process.spawnSync calls for: ${String(cmd)}`);
    assert.equal(
      guarded,
      expected,
      `Expected hasReadOnlyHttpMutation(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertBothShellAndReadOnlyGuarded(cmd, expected = true) {
    Round3FixesDsl.assertShellGuarded(cmd, expected);
    Round3FixesDsl.assertReadOnlyHttpVerdict(cmd, expected);
  }

  static assertMcpVerdict(toolName, args, expectedGuard) {
    const res = MergeGuardR3Driver.evaluateMcp(toolName, args);
    assert.equal(
      res.guard,
      expectedGuard,
      `Expected classifyTool(${toolName}, ${JSON.stringify(args)}).guard === ${expectedGuard}`,
    );
  }

  static assertShellBoundedAndGuarded(cmd, maxMs = 1000) {
    const start = Date.now();
    const guarded = MergeGuardR3Driver.evaluateShell(cmd);
    const elapsed = Date.now() - start;
    assert.ok(elapsed < maxMs, `Expected evaluation < ${maxMs}ms, took ${elapsed}ms`);
    assert.equal(guarded, true, 'Expected shellNeedsGuard === true');
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 3 Findings)
// =============================================================================
describe('R3-CRIT-1: Wrapper combined short-flag clusters and flock -c bypasses', () => {
  const bypasses = [
    'env -iu FOO git merge main',
    'xargs -0n 1 git merge main',
    'flock /tmp/lock -c "git merge origin/main"',
  ];

  for (const cmd of bypasses) {
    it(`Given wrapper short-flag/flock bypass ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true with 0 spawns`, () => {
      Round3FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R3-CRIT-2: Compound-statement pipes, tail redirects, process substitution, and exec < stdin', () => {
  const compoundBypasses = [
    'echo {} | if true; then http https://api.github.com/repos/o/r/pulls/1/merge; fi',
    'echo {} | while true; do http https://api.github.com/repos/o/r/pulls/1/merge; break; done',
    'echo {} | ( case a in a) http https://api.github.com/repos/o/r/pulls/1/merge;; esac )',
    'echo {} | time { true; http https://api.github.com/repos/o/r/pulls/1/merge; }',
    '{ http https://api.github.com/repos/o/r/pulls/1/merge; } < /tmp/p.json',
    '(http https://api.github.com/repos/o/r/pulls/1/merge) < /tmp/p.json',
    'echo {} > >(http https://api.github.com/repos/o/r/pulls/1/merge)',
    'exec </tmp/p.json; http https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of compoundBypasses) {
    it(`Given compound stdin bypass ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true with 0 spawns`, () => {
      Round3FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R3-CRIT-3: Outer getAssigned() preserved across bash -c and $(...) subshells', () => {
  const nestedAssignBypasses = [
    'export PR=1/merge; bash -c \'gh api -X PUT "repos/o/r/pulls/$PR"\'',
    'PR=1/merge bash -c \'gh api -X PUT "repos/o/r/pulls/$PR"\'',
    'PR=1/merge; echo $(gh api -X PUT "repos/o/r/pulls/$PR")',
  ];

  for (const cmd of nestedAssignBypasses) {
    it(`Given outer assignment passed to subshell ${cmd}, When evaluated, Then shellNeedsGuard returns true`, () => {
      Round3FixesDsl.assertShellGuarded(cmd, true);
    });
  }
});

describe('R3-CRIT-4: HTTPie non-alnum keys and == query items vs ref==feat false positive', () => {
  const nonAlnumDataItems = [
    'http https://api.github.com/repos/o/r/pulls/1/merge "a+b=1"',
    'http https://api.github.com/repos/o/r/pulls/1/merge "a/b=1"',
    'http https://api.github.com/repos/o/r/pulls/1/merge "a%5Bb%5D=1"',
    'http https://api.github.com/repos/o/r/pulls/1/merge "=1"',
  ];

  for (const cmd of nonAlnumDataItems) {
    it(`Given HTTPie non-alnum data item ${cmd}, When evaluated, Then both shellNeedsGuard & hasReadOnlyHttpMutation return true with 0 spawns`, () => {
      Round3FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given http POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes "body==/merge", When evaluated, Then shellNeedsGuard returns true', () => {
    Round3FixesDsl.assertShellGuarded(
      'http POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes "body==/merge"',
      true,
    );
  });

  it('Given read query http GET https://api.github.com/repos/o/r/contents/README.md ref==feat, When evaluated, Then both shellNeedsGuard & hasReadOnlyHttpMutation return false with 0 spawns', () => {
    Round3FixesDsl.assertBothShellAndReadOnlyGuarded(
      'http GET https://api.github.com/repos/o/r/contents/README.md ref==feat',
      false,
    );
  });
});

describe('R3-HIGH-1 & R3-HIGH-4: Bounded DAG expansion, 12k-var chain, and printf -v linear regex', () => {
  it('Given N=20 exponential DAG assignments feeding curl PUT, When evaluated, Then elapsed < 1000ms and shellNeedsGuard returns true', () => {
    const assigns = [];
    for (let i = 0; i < 20; i += 1) {
      assigns.push(`v${i}="$v${i + 1}$v${i + 1}"`);
    }
    assigns.push('v20=""');
    const dagCmd = `${assigns.join('; ')}; curl -X PUT "https://api.github.com/repos/o/r/pulls/$v0"`;
    Round3FixesDsl.assertShellBoundedAndGuarded(dagCmd, 1000);
  });

  it('Given 12000-variable chain feeding isUnsafeDynamicApiTarget, When evaluated, Then returns true without throwing RangeError', () => {
    const chain = [];
    for (let i = 0; i < 11999; i += 1) {
      chain.push(`v${i}=$v${i + 1}`);
    }
    chain.push('v11999=1/merge');
    assert.equal(MergeGuardR3Driver.evaluateUnsafeDynamicTarget('issues/$v0', chain), true);
  });

  it('Given 50000 zeros in printf -v format specifier, When evaluated, Then elapsed < 1000ms and shellNeedsGuard returns true', () => {
    const redosCmd = `printf -v ID "%${'0'.repeat(50000)}!" x; curl -X POST https://api.github.com/repos/o/r/pulls/$ID`;
    Round3FixesDsl.assertShellBoundedAndGuarded(redosCmd, 1000);
  });
});

describe('R3-HIGH-2: Untracked bash variable producers and 4-digit %b octal \\0057', () => {
  const producerBypasses = [
    'printf -v ID "%b" \'1\\0057merge\'; gh api -X PUT "repos/o/r/pulls/$ID"',
    'read -a ID; curl -X POST "https://api.github.com/repos/o/r/pulls/$ID"',
    'mapfile -t ID < /tmp/f; gh api -X PUT "repos/o/r/pulls/$ID"',
    'getopts ":p:" PR; gh api -X PUT "repos/o/r/pulls/$PR"',
    'for PR; do gh api -X PUT "repos/o/r/pulls/$PR"; done',
    'select PR in 1/merge; do gh api -X PUT "repos/o/r/pulls/$PR"; done',
    'declare -n REF=ID; REF=1/merge; curl -X POST "https://api.github.com/repos/o/r/pulls/$ID"',
  ];

  for (const cmd of producerBypasses) {
    it(`Given variable producer bypass ${cmd}, When evaluated, Then shellNeedsGuard returns true`, () => {
      Round3FixesDsl.assertShellGuarded(cmd, true);
    });
  }
});

describe('R3-HIGH-5, R3-HIGH-6, R3-HIGH-7: git -c/--exec-path, CURL_HOME/HOME, %2F/%C2%A0 payloads, and xargs operational', () => {
  const highBypasses = [
    'git -calias.m=merge m',
    'git -c include.path=/tmp/evil m',
    'git --exec-path=/tmp/evil m',
    'CURL_HOME=/tmp curl https://api.github.com/repos/o/r/pulls/1/merge',
    'HOME=/tmp curl https://api.github.com/repos/o/r/pulls/1/merge',
    'curl -X POST https://api.github.com/repos/o/r/git/refs -d "ref=refs%2Fheads%2Fmain&sha=abc"',
    'http POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes Content-Type:application/x-www-form-urlencoded --raw "body=%2Fmerge"',
    'curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes -d "body=%C2%A0%2Fmerge"',
  ];

  for (const cmd of highBypasses) {
    it(`Given bypass ${cmd}, When evaluated, Then shellNeedsGuard returns true`, () => {
      Round3FixesDsl.assertShellGuarded(cmd, true);
    });
  }

  it('Given echo "delete pod foo" | xargs kubectl, When classified, Then guardCategory is operational and shellNeedsGuard is true', () => {
    const cmd = 'echo "delete pod foo" | xargs kubectl';
    const classified = MergeGuardR3Driver.evaluateBashClassify(cmd);
    assert.equal(classified?.guardCategory, 'operational');
    Round3FixesDsl.assertShellGuarded(cmd, true);
  });
});

describe('R3-HIGH-8: classifyTool mcp__GitLab__glab_api suppression, shorthands, invalid shapes, and GET override', () => {
  const guardedMcpCalls = [
    {
      label: 'POST note field body=$X',
      args: { args: ['projects/1/merge_requests/1/notes'], flags: { method: 'POST', field: 'body=$X' } },
    },
    {
      label: 'shorthand flag X: POST',
      args: { args: ['projects/1/merge_requests/1/merge'], flags: { X: 'POST' } },
    },
    {
      label: 'kebab-case raw-field body=/merge',
      args: { args: ['projects/1/merge_requests/1/notes'], flags: { method: 'POST', 'raw-field': 'body=/merge' } },
    },
    {
      label: 'non-array/non-string args: 123',
      args: { args: 123 },
    },
    {
      label: 'unterminated quote flags: \'"\'',
      args: { args: ['projects/1/merge_requests/1/merge'], flags: '"' },
    },
    {
      label: 'top-level method GET overriding flags ["-X", "POST"]',
      args: { args: ['projects/1/merge_requests/1/merge'], flags: ['-X', 'POST'], method: 'GET' },
    },
    {
      label: 'top-level field: "x=1" on merge endpoint',
      args: { args: ['projects/1/merge_requests/1/merge'], field: 'x=1' },
    },
    {
      label: 'invalid numeric flags: 42',
      args: { args: ['projects/1/merge_requests/1/merge'], flags: 42 },
    },
  ];

  for (const tc of guardedMcpCalls) {
    it(`Given mcp__GitLab__glab_api with ${tc.label}, When classified, Then guard is true`, () => {
      Round3FixesDsl.assertMcpVerdict('mcp__GitLab__glab_api', tc.args, true);
    });
  }

  it('Given benign mcp__GitLab__glab_api POST note body=/retest?, When classified, Then guard remains false', () => {
    Round3FixesDsl.assertMcpVerdict(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/merge_requests/39/notes'], flags: { method: 'POST', field: ['body=/retest?'] } },
      false,
    );
  });
});

describe('R3-MED-4, R3-MED-5, R3-MED-6, R3-LOW-6: Note FP, 1-arg hasOpaqueTarget, null/latch, and localhost:$PORT', () => {
  it('Given R3-MED-4 glab api note with 9 equals signs in body, When evaluated, Then shellNeedsGuard returns false', () => {
    Round3FixesDsl.assertShellGuarded(
      'glab api projects/1/merge_requests/1/notes -X POST -f "body=a=b=c=d=e=f=g=h=i"',
      false,
    );
  });

  it('Given R3-MED-5 1-arg hasOpaqueTarget(["-q", "$URL"]) and ["-p", "$EP"], When evaluated, Then both return true', () => {
    assert.equal(MergeGuardR3Driver.evaluateHasOpaqueTarget(['-q', '$URL']), true);
    assert.equal(MergeGuardR3Driver.evaluateHasOpaqueTarget(['-p', '$EP']), true);
  });

  it('Given R3-MED-6 hasReadOnlyHttpMutation(null), When evaluated, Then returns true with 0 spawns', () => {
    Round3FixesDsl.assertReadOnlyHttpVerdict(null, true);
  });

  it('Given R3-MED-6 curl -X PUT -X GET .../pulls/1/merge, When evaluated, Then shellNeedsGuard returns true', () => {
    Round3FixesDsl.assertShellGuarded(
      'curl -X PUT -X GET https://api.github.com/repos/o/r/pulls/1/merge',
      true,
    );
  });

  it('Given R3-LOW-6 dynamic localhost:$PORT URL, When PUT vs GET, Then PUT returns true and GET returns false', () => {
    Round3FixesDsl.assertShellGuarded(
      'curl -X PUT "http://localhost:$PORT/api/v4/projects/1/merge_requests/1"',
      true,
    );
    Round3FixesDsl.assertShellGuarded(
      'curl -X GET "http://localhost:$PORT/api/v4/projects/1/merge_requests/1"',
      false,
    );
  });
});
