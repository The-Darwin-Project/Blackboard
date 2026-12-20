// gemini-sidecar/tests/test_merge_guard_wave_b_r4_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 4
//    codereview remediation (#375 / VMER-2728: R4-CRIT-1..3,5..6, R4-HIGH-1..5,7..8, R4-MED-1..3,7, R4-LOW-2,4).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: Round4FixesDsl,
//    Layer 3: MergeGuardR4Driver (with child_process.spawnSync spy), Layer 4: SUT (merge-guard.js & merge-guard-api.js).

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
class MergeGuardR4Driver {
  static evaluateShell(cmd) {
    return mg.shellNeedsGuard(cmd);
  }

  static evaluateBashClassify(cmd) {
    return mg.classify({ tool_name: 'Bash', tool_input: { command: cmd } });
  }

  static evaluateMcp(toolName, args) {
    return mg.classifyTool(toolName, args);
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
class Round4FixesDsl {
  static assertShellGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR4Driver.evaluateShell(cmd),
      expected,
      `Expected shellNeedsGuard(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertReadOnlyHttpVerdict(cmd, expected) {
    const { guarded, spawnCount } =
      MergeGuardR4Driver.evaluateReadOnlyHttpMutationCountingSpawns(cmd);
    assert.equal(spawnCount, 0, `Expected 0 child_process.spawnSync calls for: ${String(cmd)}`);
    assert.equal(
      guarded,
      expected,
      `Expected hasReadOnlyHttpMutation(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertBothShellAndReadOnlyGuarded(cmd, expected = true) {
    Round4FixesDsl.assertShellGuarded(cmd, expected);
    Round4FixesDsl.assertReadOnlyHttpVerdict(cmd, expected);
  }

  static assertMcpVerdict(toolName, args, expectedGuard) {
    const res = MergeGuardR4Driver.evaluateMcp(toolName, args);
    assert.equal(
      res.guard,
      expectedGuard,
      `Expected classifyTool(${toolName}, ${JSON.stringify(args)}).guard === ${expectedGuard}`,
    );
  }

  static assertShellBounded(cmd, maxMs = 1000, expectedGuard = undefined) {
    const start = Date.now();
    const guarded = MergeGuardR4Driver.evaluateShell(cmd);
    const elapsed = Date.now() - start;
    assert.ok(elapsed < maxMs, `Expected evaluation < ${maxMs}ms, took ${elapsed}ms`);
    if (expectedGuard !== undefined) {
      assert.equal(guarded, expectedGuard, `Expected shellNeedsGuard === ${expectedGuard}`);
    }
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 4 Findings)
// =============================================================================
describe('R4-CRIT-1: Compound fi/done/esac pop, time -p {, and piped leak keep-green', () => {
  const compoundBypasses = [
    'if true; then http https://api.github.com/repos/o/r/pulls/1/merge; fi < /tmp/p.json',
    'while true; do http https://api.github.com/repos/o/r/pulls/1/merge; break; done < /tmp/p.json',
    'case a in a) http https://api.github.com/repos/o/r/pulls/1/merge;; esac < /tmp/p.json',
    'echo {} | time -p { true; http https://api.github.com/repos/o/r/pulls/1/merge; }',
  ];

  for (const cmd of compoundBypasses) {
    it(`Given compound bypass ${cmd}, When evaluated by shellNeedsGuard, Then returns true`, () => {
      Round4FixesDsl.assertShellGuarded(cmd, true);
    });
  }

  it('Given piped if..fi followed by read-only http GET, When evaluated, Then both shellNeedsGuard & hasReadOnlyHttpMutation return false with 0 spawns', () => {
    Round4FixesDsl.assertBothShellAndReadOnlyGuarded(
      'echo {} | if true; then true; fi; http https://api.github.com/repos/o/r/issues/1',
      false,
    );
  });
});

describe('R4-CRIT-2 & R4-HIGH-3: Wrapper option/payload desyncs and xargs --process-slot-var', () => {
  const wrapperBypasses = [
    'flock /tmp/lock -x -c "git merge origin/main"',
    'env -S "curl https://api.github.com/repos/o/r/pulls/1/merge" -- -X POST',
    'env --default-signal git merge origin/main',
    'stdbuf --output 0 git merge origin/main',
    'nsenter -w git merge origin/main',
    'su -c"git merge origin/main"',
    'su -- -c "git merge origin/main"',
    'xargs --process-slot-var VAR git merge main',
  ];

  for (const cmd of wrapperBypasses) {
    it(`Given wrapper bypass ${cmd}, When evaluated by shellNeedsGuard, Then returns true`, () => {
      Round4FixesDsl.assertShellGuarded(cmd, true);
    });
  }
});

describe('R4-CRIT-3: env -S # comment masking bypass', () => {
  it('Given env -S "git #" merge main, When evaluated by shellNeedsGuard, Then returns true', () => {
    Round4FixesDsl.assertShellGuarded('env -S "git #" merge main', true);
  });
});

describe('R4-CRIT-5 & R4-MED-2: Default assignment ${VAR:=val}, deferred declare -n, and nameref FP check', () => {
  it('Given : "${PR:=1/merge}"; gh api -X PUT "repos/o/r/pulls/$PR", When evaluated, Then shellNeedsGuard returns true', () => {
    Round4FixesDsl.assertShellGuarded(': "${PR:=1/merge}"; gh api -X PUT "repos/o/r/pulls/$PR"', true);
  });

  it('Given declare -n REF; REF=ID; REF=1/merge; gh api -X PUT "repos/o/r/pulls/$ID", When evaluated, Then shellNeedsGuard returns true', () => {
    Round4FixesDsl.assertShellGuarded(
      'declare -n REF; REF=ID; REF=1/merge; gh api -X PUT "repos/o/r/pulls/$ID"',
      true,
    );
  });

  it('Given declare -n REF=ID; ID=123; gh api -X PATCH "repos/o/r/pulls/$ID" -f title=ok, When evaluated, Then shellNeedsGuard returns false', () => {
    Round4FixesDsl.assertShellGuarded(
      'declare -n REF=ID; ID=123; gh api -X PATCH "repos/o/r/pulls/$ID" -f title=ok',
      false,
    );
  });
});

describe('R4-CRIT-6: Dangerous git -c push/diff overrides', () => {
  const gitCfgBypasses = [
    'git -c remote.origin.push=HEAD:main push',
    'git -c push.default=matching push origin',
    'git -c diff.external=/tmp/evil diff',
  ];

  for (const cmd of gitCfgBypasses) {
    it(`Given git config override ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true with 0 spawns`, () => {
      Round4FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R4-HIGH-1: coproc, command exec <, and piped command substitution', () => {
  const execSubshellBypasses = [
    'coproc git merge main',
    'command exec < /tmp/p.json; http https://api.github.com/repos/o/r/pulls/1/merge',
    'echo {} | echo $(http https://gitlab.example/api/v4/projects/1/merge_requests/1/merge)',
  ];

  for (const cmd of execSubshellBypasses) {
    it(`Given execution/subshell bypass ${cmd}, When evaluated by shellNeedsGuard, Then returns true`, () => {
      Round4FixesDsl.assertShellGuarded(cmd, true);
    });
  }
});

describe('R4-HIGH-2: classifyTool mcp__GitLab__glab_api method/X merge, dashed flags, SPLIT.cur, and array args', () => {
  const mcpCases = [
    {
      label: 'method GET overridden by X POST',
      args: { args: ['projects/1/merge_requests/1/merge'], method: 'GET', X: 'POST' },
    },
    {
      label: 'dashed flag key -X POST in flags object',
      args: { args: ['projects/1/merge_requests/1/merge'], flags: { '-X': 'POST' } },
    },
    {
      label: 'dynamic --hostname $HOST in flags array',
      args: { args: ['projects/1/merge_requests/1'], flags: ['--hostname', '$HOST'] },
    },
    {
      label: 'top-level array args',
      args: ['projects/1/merge_requests/1/merge'],
    },
  ];

  for (const tc of mcpCases) {
    it(`Given mcp__GitLab__glab_api with ${tc.label}, When classified, Then guard is true`, () => {
      Round4FixesDsl.assertMcpVerdict('mcp__GitLab__glab_api', tc.args, true);
    });
  }
});

describe('R4-HIGH-4 & R4-MED-3: Linear-time ReDoS and deep parenthesis nesting bounds', () => {
  it('Given 60000 question marks (with and without =1) in HTTPie arg, When evaluated by shellNeedsGuard, Then completes in < 1000ms with expectedGuard true', () => {
    Round4FixesDsl.assertShellBounded(`http https://example.com ${'?'.repeat(60000)}=1`, 1000, true);
    Round4FixesDsl.assertShellBounded(`http https://example.com ${'?'.repeat(60000)}`, 1000, true);
  });

  it('Given 40000 nested opening parens, When evaluated by shellNeedsGuard, Then completes in < 1000ms and returns true', () => {
    const cmd = '('.repeat(40000);
    Round4FixesDsl.assertShellBounded(cmd, 1000, true);
  });
});

describe('R4-HIGH-5, R4-HIGH-7, R4-HIGH-8: HTTPie form/-f/==+, /git/refs body expansion, and graphql//', () => {
  const httpApiBypasses = [
    'http -f POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes "body=%2Fmerge"',
    'http POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes "body==+%2Fmerge"',
    'ID=refs/heads/main; curl -X POST https://api.github.com/repos/o/r/git/refs -d "ref=$ID"',
    'gh api "graphql//" -X GET -f "query=$Q"',
  ];

  for (const cmd of httpApiBypasses) {
    it(`Given HTTP/API bypass ${cmd}, When evaluated by shellNeedsGuard, Then returns true`, () => {
      Round4FixesDsl.assertShellGuarded(cmd, true);
    });
  }
});

describe('R4-MED-1, R4-MED-7, R4-LOW-2, R4-LOW-4: Config env parity, NUL rejection, --url= opaque target, and case word FP', () => {
  it('Given HTTPIE_CONFIG_DIR=/tmp http https://example.com, When evaluated by hasReadOnlyHttpMutation, Then returns true with 0 spawns', () => {
    Round4FixesDsl.assertReadOnlyHttpVerdict('HTTPIE_CONFIG_DIR=/tmp http https://example.com', true);
  });

  it('Given readonly CURL_HOME=/tmp; curl https://example.com, When evaluated by hasReadOnlyHttpMutation, Then returns true with 0 spawns', () => {
    Round4FixesDsl.assertReadOnlyHttpVerdict('readonly CURL_HOME=/tmp; curl https://example.com', true);
  });

  it('Given Bash command containing NUL byte, When evaluated by classify, Then returns null', () => {
    const res = MergeGuardR4Driver.evaluateBashClassify(
      'curl -X PUT https://api.github.com/repos/o/r/pulls/1/mer\u0000ge',
    );
    assert.equal(res, null);
  });

  it('Given 1-arg hasOpaqueTarget(["--url=$URL"]), When evaluated, Then returns true', () => {
    assert.equal(MergeGuardR4Driver.evaluateHasOpaqueTarget(['--url=$URL']), true);
  });

  it('Given 6 sequential $(grep -c case ...) substitutions, When evaluated by shellNeedsGuard, Then returns false', () => {
    const cmd = 'echo $(grep -c case a); echo $(grep -c case b); echo $(grep -c case c); echo $(grep -c case d); echo $(grep -c case e); echo $(grep -c case f)';
    Round4FixesDsl.assertShellGuarded(cmd, false);
  });
});
