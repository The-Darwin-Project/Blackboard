// gemini-sidecar/tests/test_merge_guard_wave_b_r7_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 7
//    codereview remediation (#375 / VMER-2728: R7-CRIT-1..3,5..6, R7-HIGH-1..2,4..10, R7-MED-1..5, R7-LOW-3,5,7,8).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: Round7FixesDsl,
//    Layer 3: MergeGuardR7Driver, Layer 4: SUT (merge-guard.js & claude-guard.js).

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
const { claudeMergeGuard } = require('../claude-guard.js');

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class MergeGuardR7Driver {
  static evaluateShell(cmd) {
    return mg.shellNeedsGuard(cmd);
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

  static runRedactCli(args) {
    return cp.spawnSync(process.execPath, [MERGE_GUARD_PATH, '--redact', ...args], {
      encoding: 'utf8',
    });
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
class Round7FixesDsl {
  static assertShellGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR7Driver.evaluateShell(cmd),
      expected,
      `Expected shellNeedsGuard(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertReadOnlyHttpVerdict(cmd, expected = true) {
    const { guarded, spawnCount } =
      MergeGuardR7Driver.evaluateReadOnlyHttpMutationCountingSpawns(cmd);
    assert.equal(spawnCount, 0, `Expected 0 child_process.spawnSync calls for: ${cmd}`);
    assert.equal(
      guarded,
      expected,
      `Expected hasReadOnlyHttpMutation(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertBothShellAndReadOnlyGuarded(cmd, expected = true) {
    Round7FixesDsl.assertShellGuarded(cmd, expected);
    Round7FixesDsl.assertReadOnlyHttpVerdict(cmd, expected);
  }

  static assertMcpGuarded(toolName, args, expectedGuard = true) {
    const res = MergeGuardR7Driver.evaluateMcp(toolName, args);
    assert.equal(
      res.guard,
      expectedGuard,
      `Expected classifyTool(${toolName}, ${JSON.stringify(args)}).guard === ${expectedGuard}`,
    );
  }

  static assertRedacted(cmd, secret, preservedTokens = []) {
    const out = MergeGuardR7Driver.redact(cmd);
    assert.ok(!out.includes(secret), `Expected redactCmd to hide "${secret}", got: ${out}`);
    for (const tok of preservedTokens) {
      assert.ok(out.includes(tok), `Expected redactCmd to preserve "${tok}", got: ${out}`);
    }
  }

  static assertLatencyUnder(label, maxMs, fn, verifyResult) {
    const { result, elapsed } = MergeGuardR7Driver.evaluateTimed(fn);
    assert.ok(elapsed < maxMs, `Expected ${label} < ${maxMs}ms, took ${elapsed}ms`);
    if (verifyResult) verifyResult(result);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 7 Findings)
// =============================================================================
describe('R7-CRIT-1 & R7-LOW-8: Nested env -S subExtras/subAssigns/piped propagation and httpMutationInTokens parity', () => {
  const crit1Cases = [
    'env -S \'-S "git" merge\' main',
    'env -S \'-S "curl" -X POST\' https://api.github.com/repos/o/r/pulls/1/merge',
    'env -S \'-S "PATH=/tmp/evil" git\' status',
    'env -S \'echo a | -S "http https://api.github.com/repos/o/r/pulls/1/merge"\'',
  ];

  for (const cmd of crit1Cases) {
    it(`Given nested env -S bypass ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round7FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  const parityCases = [
    'env -S "echo hi" -S "" git merge main',
    'env -S \'echo {} | echo $(http https://api.github.com/repos/o/r/pulls/1/merge)\'',
  ];

  for (const cmd of parityCases) {
    it(`Given R6-CRIT-1 parity case ${cmd}, When evaluated by hasReadOnlyHttpMutation, Then returns true with 0 spawns`, () => {
      Round7FixesDsl.assertReadOnlyHttpVerdict(cmd, true);
    });
  }
});

describe('R7-CRIT-2: exec < sessionInRedir() propagation into substitutions, heredocs, and arrays', () => {
  const cases = [
    'exec < /tmp/p.json; echo $(http https://api.github.com/repos/o/r/pulls/1/merge)',
    'exec < /tmp/p.json; echo ${FOO:-$(http https://api.github.com/repos/o/r/pulls/1/merge)}',
    'exec < /tmp/p.json; cat <<EOF\n$(http https://api.github.com/repos/o/r/pulls/1/merge)\nEOF',
    'exec < /tmp/p.json; echo `http https://api.github.com/repos/o/r/pulls/1/merge`',
    'exec < /tmp/p.json; arr=($(http https://api.github.com/repos/o/r/pulls/1/merge))',
  ];

  for (const cmd of cases) {
    it(`Given ${JSON.stringify(cmd)}, When evaluated by shellNeedsGuard, Then returns true`, () => {
      Round7FixesDsl.assertShellGuarded(cmd, true);
    });
  }
});

describe('R7-CRIT-3: bodySubstitutions(quoteAware=true) # comments and $\'...\' ANSI-C quotes inside arr=(...)', () => {
  const cases = [
    "arr=( # '\n$(git merge main)\n# '\n)",
    "arr=($'\\'' $(git merge main) \\')",
  ];

  for (const cmd of cases) {
    it(`Given ${JSON.stringify(cmd)}, When evaluated by shellNeedsGuard, Then returns true`, () => {
      Round7FixesDsl.assertShellGuarded(cmd, true);
    });
  }
});

describe('R7-CRIT-5, R7-HIGH-7, R7-LOW-7: esac) after ;;, quoted "esac)"/"fi", and if before case in $(...)', () => {
  const cases = [
    'case a in x) ;; esac) http https://api.github.com/repos/o/r/pulls/1/merge;; esac < /tmp/p.json',
    'if true; then case a in x) echo 1;; "esac")\nfi\n;; esac; http https://api.github.com/repos/o/r/pulls/1/merge; fi < /tmp/p.json',
    'echo $(if case x in a) git merge main;; esac; then true; fi)',
  ];

  for (const cmd of cases) {
    it(`Given ${JSON.stringify(cmd)}, When evaluated by shellNeedsGuard, Then returns true`, () => {
      Round7FixesDsl.assertShellGuarded(cmd, true);
    });
  }
});

describe('R7-CRIT-6: watch multi-arg sh -c concatenation guarded while watch -x stays safe', () => {
  const guardedCases = [
    'watch echo ";" curl -d x https://api.github.com/repos/o/r/pulls/1/merge',
    'watch echo "hi; git merge main"',
  ];

  for (const cmd of guardedCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round7FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given watch -x echo "hi; git merge main", When evaluated by shellNeedsGuard, Then returns false (keep-green)', () => {
    Round7FixesDsl.assertShellGuarded('watch -x echo "hi; git merge main"', false);
  });
});

describe('R7-HIGH-1, R7-HIGH-8, R7-LOW-3, R7-MED-4: glab_api -- masking, graphql --, --jq=/-q SPLIT.cur, and short safe flags', () => {
  it('Given glab_api args with trailing -- and non-object flags: 123, When classified, Then guard is true', () => {
    Round7FixesDsl.assertMcpGuarded(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/merge_requests/1', '--'], flags: 123 },
      true,
    );
  });

  it('Given glab_api unterminated string args after --, When classified, Then guard is true', () => {
    Round7FixesDsl.assertMcpGuarded(
      'mcp__GitLab__glab_api',
      { args: 'projects/1/merge_requests/1 -- "x' },
      true,
    );
  });

  it('Given glab api -- graphql -f query=@/tmp/m.graphql, When evaluated by shellNeedsGuard, Then returns true', () => {
    Round7FixesDsl.assertShellGuarded('glab api -- graphql -f query=@/tmp/m.graphql', true);
  });

  it('Given glab_api args ["--", "graphql", "-f", "query=@/tmp/m.graphql"], When classified, Then guard is true', () => {
    Round7FixesDsl.assertMcpGuarded(
      'mcp__GitLab__glab_api',
      { args: ['--', 'graphql', '-f', 'query=@/tmp/m.graphql'] },
      true,
    );
  });

  it('Given read-only glab_api GET with array flags ["--jq=.[].id"], When classified, Then guard is false (keep-green)', () => {
    Round7FixesDsl.assertMcpGuarded(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/issues'], method: 'GET', flags: ['--jq=.[].id'] },
      false,
    );
  });

  it('Given read-only glab_api GET with array flags ["-q.[].id"], When classified, Then guard is false (keep-green)', () => {
    Round7FixesDsl.assertMcpGuarded(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/issues'], method: 'GET', flags: ['-q.[].id'] },
      false,
    );
  });

  it('Given read-only glab_api GET with short API_OBJ_SAFE_FLAGS (p, q, t, i, H), When classified, Then guard is false (keep-green)', () => {
    Round7FixesDsl.assertMcpGuarded(
      'mcp__GitLab__glab_api',
      {
        args: ['projects/1/issues'],
        method: 'GET',
        flags: { p: true, q: '.[].id', t: '{{.id}}', i: true, H: 'Accept: application/json' },
      },
      false,
    );
  });
});

describe('R7-HIGH-2, R7-HIGH-10, R7-MED-2, R7-LOW-5: redactCmd ReDoS bound, argv --redact CLI, and residual leaks', () => {
  it('Given redactCmd("token" + " ".repeat(50000)), When executed, Then completes in < 1000ms', () => {
    Round7FixesDsl.assertLatencyUnder('redactCmd 50k trailing spaces', 1000, () => {
      return MergeGuardR7Driver.redact(`token${' '.repeat(50000)}`);
    }, (out) => {
      assert.equal(typeof out, 'string');
    });
  });

  it('Given argv CLI mode node hooks/merge-guard.js --redact -- "curl -u s3cr3t https://x.com", When spawned, Then exits 0 and redacts s3cr3t', () => {
    const res = MergeGuardR7Driver.runRedactCli(['--', 'curl -u s3cr3t https://x.com']);
    assert.equal(res.status, 0, `Expected exit 0, got ${res.status} (stderr=${res.stderr})`);
    assert.ok(!res.stdout.includes('s3cr3t'), `Expected s3cr3t redacted in stdout: ${res.stdout}`);
    assert.ok(res.stdout.includes('https://x.com'), `Expected URL preserved in stdout: ${res.stdout}`);
  });

  const redactions = [
    { cmd: 'curl -X POST -u ""s3cr3t https://x.com', secret: 's3cr3t', keep: ['https://x.com'] },
    { cmd: 'curl -X POST -d \'{"\\"Authorization\\": \\"Bearer\ns3cr3t\\""}\' https://x.com', secret: 's3cr3t', keep: ['https://x.com'] },
    { cmd: 'curl -H Authorization:\\ s3cr3t https://x.com', secret: 's3cr3t', keep: ['https://x.com'] },
    { cmd: 'curl -E /tmp/cert --pass s3cr3t https://x.com', secret: 's3cr3t', keep: ['https://x.com'] },
    { cmd: 'curl --proxy-pass s3cr3t -x http://proxy:8080 https://x.com', secret: 's3cr3t', keep: ['https://x.com'] },
  ];

  for (const tc of redactions) {
    it(`Given ${JSON.stringify(tc.cmd)}, When redacted by redactCmd, Then secret is masked and URL preserved`, () => {
      Round7FixesDsl.assertRedacted(tc.cmd, tc.secret, tc.keep);
    });
  }
});

describe('R7-HIGH-4, R7-HIGH-5, R7-HIGH-6, R7-HIGH-9: init.templateDir, runuser -P, subHttp, and eval --', () => {
  const guardedCases = [
    'git -c init.templateDir=/tmp/evil clone https://github.com/o/r.git',
    'GIT_TEMPLATE_DIR=/tmp/evil git clone https://github.com/o/r.git',
    'runuser root -P git merge main',
    'env -S "HOME=/tmp/x env curl https://example.com"',
  ];

  for (const cmd of guardedCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard, Then returns true`, () => {
      Round7FixesDsl.assertShellGuarded(cmd, true);
    });
  }

  it('Given eval -- "curl -X POST https://x.com", When evaluated by hasReadOnlyHttpMutation, Then returns true with 0 spawns', () => {
    Round7FixesDsl.assertReadOnlyHttpVerdict('eval -- "curl -X POST https://x.com"', true);
  });
});

describe('R7-MED-1, R7-MED-3, R7-MED-5: URL #fragment, glab mr note $ARGS, and claudeMergeGuard NUL tool_name', () => {
  const urlFragCases = [
    'curl -X POST "https://api.github.com/repos/o/r/git/refs?ref=main#x"',
    'curl -X POST "https://gitlab.example/api/v4/projects/1/repository/branches?branch=main#x"',
    'glab mr note -m "lgtm" $ARGS',
    'glab mr note -m "lgtm" -R $ARGS',
  ];

  for (const cmd of urlFragCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard, Then returns true`, () => {
      Round7FixesDsl.assertShellGuarded(cmd, true);
    });
  }

  it('Given tool_name "Bash\\0" with git merge main, When evaluated by claudeMergeGuard, Then returns non-null deny reason', async () => {
    const reason = await MergeGuardR7Driver.evaluateClaudeGuard(
      { tool_name: 'Bash\0', tool_input: { command: 'git merge main' } },
      {
        fetchApproval: async () => ({ approved: false }),
        role: 'developer',
        workStyle: 'autonomous',
        sidecarPort: 1,
      },
    );
    assert.equal(typeof reason, 'string', `Expected denial string, got ${JSON.stringify(reason)}`);
    assert.ok(reason.trim().length > 0, 'Expected non-empty denial reason');
  });
});
