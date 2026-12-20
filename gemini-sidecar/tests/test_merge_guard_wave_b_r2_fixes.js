// gemini-sidecar/tests/test_merge_guard_wave_b_r2_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 2
//    codereview remediation (#375 / VMER-2728: R2-CRIT-1..6, R2-HIGH-1..2,4..7, R2-MED-1..2,6,9,10, R2-LOW-4..5).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: Round2FixesDsl,
//    Layer 3: MergeGuardR2Driver (with child_process.spawnSync spy), Layer 4: SUT (merge-guard.js & merge-guard-api.js).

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
class MergeGuardR2Driver {
  static evaluateShell(cmd) {
    return mg.shellNeedsGuard(cmd);
  }

  static evaluateMcp(toolName, args) {
    return mg.classifyTool(toolName, args);
  }

  static evaluateUnsafeDynamicTarget(target, assignedValues) {
    return api.isUnsafeDynamicApiTarget(target, assignedValues);
  }

  static evaluateApiShellGuard(bin, rest) {
    return api.apiShellGuard(bin, rest);
  }

  static evaluateHttpGuard(bin, rest) {
    return api.httpGuard(bin, rest);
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
class Round2FixesDsl {
  static assertShellGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR2Driver.evaluateShell(cmd),
      expected,
      `Expected shellNeedsGuard(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertReadOnlyHttpVerdict(cmd, expected) {
    const { guarded, spawnCount } =
      MergeGuardR2Driver.evaluateReadOnlyHttpMutationCountingSpawns(cmd);
    assert.equal(spawnCount, 0, `Expected 0 child_process.spawnSync calls for: ${cmd}`);
    assert.equal(
      guarded,
      expected,
      `Expected hasReadOnlyHttpMutation(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertBothShellAndReadOnlyGuarded(cmd, expected = true) {
    Round2FixesDsl.assertShellGuarded(cmd, expected);
    Round2FixesDsl.assertReadOnlyHttpVerdict(cmd, expected);
  }

  static assertMcpVerdict(toolName, args, expectedGuard) {
    const res = MergeGuardR2Driver.evaluateMcp(toolName, args);
    assert.equal(
      res.guard,
      expectedGuard,
      `Expected classifyTool(${toolName}, ${JSON.stringify(args)}).guard === ${expectedGuard}`,
    );
  }

  static assertDynamicTargetGuarded(target, assignedValues, expected = true) {
    assert.equal(
      MergeGuardR2Driver.evaluateUnsafeDynamicTarget(target, assignedValues),
      expected,
      `Expected isUnsafeDynamicApiTarget(${JSON.stringify(target)}) === ${expected}`,
    );
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 2 Findings)
// =============================================================================
describe('R2-CRIT-1: HTTPie/xh stdin redirects, newline/compound pipes, bash -c & -I', () => {
  const blockedBoth = [
    'http https://api.github.com/repos/o/r/pulls/1/merge < /tmp/p.json',
    'http https://api.github.com/repos/o/r/pulls/1/merge <<EOF\n{}\nEOF',
    'echo {} |\nhttp https://api.github.com/repos/o/r/pulls/1/merge',
    'echo {} | { true; http https://api.github.com/repos/o/r/pulls/1/merge; }',
    "echo {} | bash -c 'http https://api.github.com/repos/o/r/pulls/1/merge'",
  ];

  for (const cmd of blockedBoth) {
    it(`Given HTTPie stdin/pipe bypass ${JSON.stringify(cmd)}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true with 0 spawns`, () => {
      Round2FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given http -I https://api.github.com/repos/o/r/pulls/1 < /tmp/empty, When evaluated, Then both return false with 0 spawns', () => {
    Round2FixesDsl.assertBothShellAndReadOnlyGuarded(
      'http -I https://api.github.com/repos/o/r/pulls/1 < /tmp/empty',
      false,
    );
  });
});

describe('R2-CRIT-2: Piped/redirected stdin to HTTPie/xh on GitLab MR notes', () => {
  const blockedNotes = [
    'echo \'{"body":"/merge"}\' | http POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes',
    'http POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes < /tmp/p.json',
  ];

  for (const cmd of blockedNotes) {
    it(`Given HTTPie stdin note ${cmd}, When evaluated, Then shellNeedsGuard returns true`, () => {
      Round2FixesDsl.assertShellGuarded(cmd, true);
    });
  }
});

describe('R2-CRIT-3: HTTPie bracketed items, := inside value, and dynamic-port header drop', () => {
  it("Given http https://api.github.com/repos/o/r/pulls/1/merge 'a[b]=1', When evaluated, Then both shellNeedsGuard & hasReadOnlyHttpMutation return true with 0 spawns", () => {
    Round2FixesDsl.assertBothShellAndReadOnlyGuarded(
      "http https://api.github.com/repos/o/r/pulls/1/merge 'a[b]=1'",
      true,
    );
  });

  const blockedShell = [
    "http POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes 'note[body]=@/tmp/note.txt'",
    "http POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes 'body=/merge:=1'",
    'http POST "api.github.com:$PORT/$TAIL" https://example.com',
  ];

  for (const cmd of blockedShell) {
    it(`Given HTTPie item/header bypass ${cmd}, When evaluated, Then shellNeedsGuard returns true`, () => {
      Round2FixesDsl.assertShellGuarded(cmd, true);
    });
  }
});

describe('R2-CRIT-4: Percent-encoded form-urlencoded note keys bypass', () => {
  const encodedFormNotes = [
    'curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes -d "note%5Bbody%5D=%2Fmerge"',
    'curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes -d "%62ody=%2Fmerge"',
  ];

  for (const cmd of encodedFormNotes) {
    it(`Given percent-encoded form key ${cmd}, When evaluated, Then shellNeedsGuard returns true`, () => {
      Round2FixesDsl.assertShellGuarded(cmd, true);
    });
  }
});

describe('R2-CRIT-5 & R2-LOW-5: glabMrNoteUnsafe expanded flags, -qF break, & edge flags', () => {
  it('Given M=/merge; glab mr note 1 -m"$M", When evaluated, Then both shellNeedsGuard & hasReadOnlyHttpMutation return true with 0 spawns', () => {
    Round2FixesDsl.assertBothShellAndReadOnlyGuarded('M=/merge; glab mr note 1 -m"$M"', true);
  });

  const blockedNoteCli = [
    'M=/merge; glab mr note 1 --message="$M"',
    'glab mr note 1 -m LGTM -qF /tmp/m',
    'glab mr note 1 --message-file /tmp/m',
    'glab mr note 1 -qm /merge',
    'glab mr note 1 -- -m /merge',
    'glab mr note 1 -m @/tmp/m',
    'glab mr note 1 -m ""',
  ];

  for (const cmd of blockedNoteCli) {
    it(`Given unsafe glab mr note ${cmd}, When evaluated, Then shellNeedsGuard returns true`, () => {
      Round2FixesDsl.assertShellGuarded(cmd, true);
    });
  }

  it('Given safe glab mr note 1 -m "LGTM", When evaluated, Then shellNeedsGuard returns false', () => {
    Round2FixesDsl.assertShellGuarded('glab mr note 1 -m "LGTM"', false);
  });
});

describe('R2-CRIT-6 & R2-HIGH-7: Dynamic ID_PARENTS, printf -v, for/overwrite, read, & declare -n', () => {
  const blockedDynamic = [
    'O=\'o/r/pulls/1/merge?\'; gh api -X PUT "repos/${O:-o}/r/pulls/$PR"',
    'gh api -X PUT "repos/${O:-o}/r/pulls/$PR"',
    'gh api -X PUT "repos/${A[0]}/r/pulls/$PR"',
    'N="1/notes"; curl -X POST "https://gitlab.example/api/v4/projects/1/merge_requests/$N" -d @/tmp/note.txt',
    'printf -v ID "1\\x2fmerge"; gh api -X PUT "repos/o/r/pulls/$ID"',
    'printf -v ID "%s" 1/m erge; gh api -X PUT "repos/o/r/pulls/$ID"',
    'printf -v ID -- "%s/%s" 1 merge ""; gh api -X PUT "repos/o/r/pulls/$ID"',
    'for X in 1/mer 2; do glab api -X PUT "projects/1/merge_requests/$X"; done',
    'X=1/mer; A="${X}ge"; X=2; curl -X PUT "https://api.github.com/repos/o/r/pulls/$A"',
    'read -r ID; gh api -X PUT "repos/o/r/pulls/$ID"',
    'declare -n ID=X; gh api -X PUT "repos/o/r/pulls/$ID"',
  ];

  for (const cmd of blockedDynamic) {
    it(`Given dynamic slot/assign smuggling ${cmd}, When evaluated, Then shellNeedsGuard returns true`, () => {
      Round2FixesDsl.assertShellGuarded(cmd, true);
    });
  }

  it('Given benign printf -v ID "%s" 42; gh api -X PATCH "repos/o/r/pulls/$ID" -f title=ok, When evaluated, Then shellNeedsGuard returns false', () => {
    Round2FixesDsl.assertShellGuarded(
      'printf -v ID "%s" 42; gh api -X PATCH "repos/o/r/pulls/$ID" -f title=ok',
      false,
    );
  });
});

describe('R2-HIGH-1 & R2-HIGH-2: Fail-closed bounds on self-referential $X & deep payload quick-action recursion', () => {
  it('Given self-referential X="$X".repeat(50), When evaluated by isUnsafeDynamicApiTarget, Then returns true without throwing RangeError', () => {
    Round2FixesDsl.assertDynamicTargetGuarded('issues/$X', [`X=${'$X'.repeat(50)}`], true);
  });

  it('Given 15000 "a=" prefixes in glab_api note field, When evaluated by classifyTool, Then guard is true without throwing RangeError', () => {
    Round2FixesDsl.assertMcpVerdict(
      'glab_api',
      {
        args: ['projects/1/merge_requests/2/notes'],
        flags: { method: 'POST', field: [`body=${'a='.repeat(15000)}ok`] },
      },
      true,
    );
  });
});

describe('R2-HIGH-4, R2-HIGH-5, R2-HIGH-6: Escaped \\/, // paths, GET -d, --interface, --met=, & array/top-level MCP flags', () => {
  const blockedShell = [
    'curl -X POST https://api.github.com/repos/o/r/git/refs -d \'{"ref":"refs\\/heads\\/main","sha":"abc"}\'',
    'glab api -X POST projects/1/repository//commits -f commit_message=x',
    'curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/1//notes -d @/tmp/note.txt',
    'curl -X GET -d "body=/merge" https://gitlab.example/api/v4/projects/1/merge_requests/1/notes',
    'curl -X PUT --interface -X GET https://api.github.com/repos/o/r/pulls/1/merge',
    'wget --met=PUT https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of blockedShell) {
    it(`Given ${cmd}, When evaluated, Then shellNeedsGuard returns true`, () => {
      Round2FixesDsl.assertShellGuarded(cmd, true);
    });
  }

  it('Given mcp__GitLab__glab_api with array flags ["--method", "POST"], When classified, Then guard is true', () => {
    Round2FixesDsl.assertMcpVerdict(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/merge_requests/1/merge'], flags: ['--method', 'POST'] },
      true,
    );
  });

  it('Given mcp__GitLab__glab_api with top-level method: "POST", When classified, Then guard is true', () => {
    Round2FixesDsl.assertMcpVerdict(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/merge_requests/1/merge'], method: 'POST' },
      true,
    );
  });
});

describe('R2-HIGH-7, R2-MED-1, R2-MED-2, R2-MED-6, R2-MED-9, R2-MED-10, R2-LOW-4, R2-LOW-5: Gaps, FPs & API surface', () => {
  const blockedShell = [
    'curl -X POST "https://gitlab.example/api/v4/projects/1/merge_requests/1/notes%3ffoo=1" -d @/tmp/note.txt',
    'wget --body-data="body=/merge" https://gitlab.example/api/v4/projects/1/merge_requests/1/notes',
    'wget --body-file=/tmp/n.txt https://gitlab.example/api/v4/projects/1/merge_requests/1/notes',
    'http POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes --raw \'{"body":"/merge"}\'',
    'curl -X POST -F body=@/tmp/n https://gitlab.example/api/v4/projects/1/merge_requests/1/notes',
    'curl -X PUT -T /tmp/n https://gitlab.example/api/v4/projects/1/merge_requests/1/notes',
    'curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes -d "body=%7B%22body%22%3A%22%2Fmerge%22%7D"',
    'http GET "$URL"',
    'curl -X PUT "https://$GITLAB_HOST/api/v4/projects/1/merge_requests/1"',
  ];

  for (const cmd of blockedShell) {
    it(`Given blocked command ${cmd}, When evaluated, Then shellNeedsGuard returns true`, () => {
      Round2FixesDsl.assertShellGuarded(cmd, true);
    });
  }

  const allowedShell = [
    'gh pr list --head merge',
    'glab mr list --source-branch merge',
    'gh pr --state "$STATE" list',
    'curl -s --dump-header "$HDR" https://example.com',
    'http POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes --raw \'{"body":"LGTM"}\'',
    'http -a u:p GET https://api.github.com/repos/o/r/pulls/1',
    'curl -X GET "https://$GITLAB_HOST/api/v4/projects/1/merge_requests/1"',
  ];

  for (const cmd of allowedShell) {
    it(`Given allowed read/benign command ${cmd}, When evaluated, Then shellNeedsGuard returns false`, () => {
      Round2FixesDsl.assertShellGuarded(cmd, false);
    });
  }

  it('Given R2-MED-2 mcp__GitLab__glab_api with opaque foo$EP and flags "-p", When classified, Then guard is true', () => {
    Round2FixesDsl.assertMcpVerdict(
      'mcp__GitLab__glab_api',
      { args: ['foo$EP'], flags: '-p' },
      true,
    );
  });

  it('Given R2-MED-9 mcp__GitLab__glab_api PUT on projects/$P/merge_requests/$IID with title=x, When classified, Then guard is false', () => {
    Round2FixesDsl.assertMcpVerdict(
      'mcp__GitLab__glab_api',
      { args: ['projects/$P/merge_requests/$IID'], flags: { method: 'PUT', field: ['title=x'] } },
      false,
    );
  });

  it('Given R2-MED-9 mcp__GitLab__glab_api PUT with .. traversal, When classified, Then guard is true', () => {
    Round2FixesDsl.assertMcpVerdict(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/merge_requests/..'], flags: { method: 'PUT' } },
      true,
    );
  });

  it('Given R2-MED-9 mcp__GitLab__glab_api PUT with %2e%2e traversal, When classified, Then guard is true', () => {
    Round2FixesDsl.assertMcpVerdict(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/merge_requests/%2e%2e'], flags: { method: 'PUT' } },
      true,
    );
  });

  it('Given R2-LOW-4 direct merge-guard-api exports, When apiShellGuard & httpGuard evaluate merge targets, Then both return true', () => {
    assert.equal(
      MergeGuardR2Driver.evaluateApiShellGuard('gh', ['api', '-X', 'PUT', 'repos/o/r/pulls/1/merge']),
      true,
    );
    assert.equal(
      MergeGuardR2Driver.evaluateHttpGuard('curl', ['-X', 'PUT', 'https://api.github.com/repos/o/r/pulls/1/merge']),
      true,
    );
  });
});
