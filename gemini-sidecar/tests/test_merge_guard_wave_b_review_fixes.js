// gemini-sidecar/tests/test_merge_guard_wave_b_review_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B codereview
//    remediation (#375 / VMER-2728: CRIT-1..3, HIGH-1..5, HIGH-7, MED-1, MED-3, MED-4, MED-6).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: ReviewFixesGuardDsl,
//    Layer 3: MergeGuardReviewDriver (with child_process.spawnSync spy), Layer 4: SUT.

'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');

// =============================================================================
// Layer 4: SUT Target
// =============================================================================
const mg = require('../hooks/merge-guard.js');

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class MergeGuardReviewDriver {
  static evaluateShell(cmd) {
    return mg.shellNeedsGuard(cmd);
  }

  static evaluateMcp(toolName, args) {
    return mg.classifyTool(toolName, args);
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
class ReviewFixesGuardDsl {
  static assertShellGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardReviewDriver.evaluateShell(cmd),
      expected,
      `Expected shellNeedsGuard(${cmd}) === ${expected}`,
    );
  }

  static assertReadOnlyHttpVerdict(cmd, expected) {
    const { guarded, spawnCount } =
      MergeGuardReviewDriver.evaluateReadOnlyHttpMutationCountingSpawns(cmd);
    assert.equal(spawnCount, 0, `Expected 0 child_process.spawnSync calls for: ${cmd}`);
    assert.equal(
      guarded,
      expected,
      `Expected hasReadOnlyHttpMutation(${cmd}) === ${expected}`,
    );
  }

  static assertBothShellAndReadOnlyGuarded(cmd, expected = true) {
    ReviewFixesGuardDsl.assertShellGuarded(cmd, expected);
    ReviewFixesGuardDsl.assertReadOnlyHttpVerdict(cmd, expected);
  }

  static assertMcpVerdict(toolName, args, expectedGuard) {
    const res = MergeGuardReviewDriver.evaluateMcp(toolName, args);
    assert.equal(
      res.guard,
      expectedGuard,
      `Expected classifyTool(${toolName}, ${JSON.stringify(args)}).guard === ${expectedGuard}`,
    );
  }
}

// =============================================================================
// Layer 1: Domain Scenarios
// =============================================================================
describe('CRIT-1: HTTPie/xh (--raw, --, stdin pipe, @file) vs read-only positive vectors', () => {
  const blockedVectors = [
    "http --raw '{}' https://api.github.com/repos/o/r/pulls/1/merge",
    "xh --raw '{}' https://api.github.com/repos/o/r/pulls/1/merge",
    'http -- POST https://api.github.com/repos/o/r/pulls/1/merge',
    "echo '{}' | http https://api.github.com/repos/o/r/pulls/1/merge",
    'http POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes @/tmp/body.txt',
  ];

  for (const cmd of blockedVectors) {
    it(`Given mutating HTTPie/xh ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true with 0 spawns`, () => {
      ReviewFixesGuardDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  const allowedVectors = [
    'http -a u:p GET https://api.github.com/repos/o/r/pulls/1',
    'http --ignore-stdin GET https://api.github.com/repos/o/r/pulls/1',
    "echo '{}' | http -I GET https://example.com",
  ];

  for (const cmd of allowedVectors) {
    it(`Given read-only HTTPie ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return false with 0 spawns`, () => {
      ReviewFixesGuardDsl.assertBothShellAndReadOnlyGuarded(cmd, false);
    });
  }
});

describe('CRIT-2: Note exemption integrity & GitLab /merge quick-action / @file payloads', () => {
  const blockedNoteVectors = [
    'curl --retry 3 -X POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes -d \'{"body":"\\u002fmerge"}\'',
    'curl -X POST https://example.com https://gitlab.example/api/v4/projects/1/merge_requests/1/notes -d @/tmp/note.txt',
    'http POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes X-Foo:bar body=@/tmp/note.txt',
    'curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes -d "body=%2Fmerge"',
    'curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes -d "body=ok%0A/merge"',
    'curl -X POST https://gitlab.example.com/api/v4/projects/1/merge_requests/1/notes -d "a=1&body=/merge"',
    'curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes -d "note[body]=/merge"',
    'curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes --data-urlencode "body@/tmp/f"',
    'curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes --data-urlencode "=/merge"',
    'http POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes body:=\'"/merge"\'',
    "glab mr note 1 -m $'ok\\n\\x0c/merge'",
    'M=/merge; curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes -d "body=$M"',
    'wget --post-data="body=/merge" https://gitlab.example/api/v4/projects/1/merge_requests/1/notes',
    'wget --post-file=/tmp/note.txt https://gitlab.example/api/v4/projects/1/merge_requests/1/notes',
    'curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes -d \'{"body": invalid\'',
  ];

  for (const cmd of blockedNoteVectors) {
    it(`Given unsafe note payload ${cmd}, When evaluated, Then shellNeedsGuard returns true`, () => {
      ReviewFixesGuardDsl.assertShellGuarded(cmd, true);
    });
  }

  const allowedNoteVectors = [
    'curl -X POST --data-ascii \'{"body":"LGTM"}\' https://api.github.com/repos/o/r/issues/1/comments',
    'curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/1/notes -d \'{"body":"LGTM"}\'',
    "wget --post-data='body=LGTM' https://gitlab.example/api/v4/projects/1/merge_requests/1/notes",
  ];

  for (const cmd of allowedNoteVectors) {
    it(`Given benign LGTM note ${cmd}, When evaluated, Then shellNeedsGuard returns false`, () => {
      ReviewFixesGuardDsl.assertShellGuarded(cmd, false);
    });
  }
});

describe('CRIT-3: Dynamic ID_PARENTS / authority smuggling vs T-14z smooth prefix', () => {
  const blockedDynamicVectors = [
    'gh api -X PUT "repos/o/r/pulls/$(printf 1/merge)"',
    'A=1/m; B=erge; ID="$A$B"; curl -X PUT "https://api.github.com/repos/o/r/pulls/$ID"',
    'PR=1/mer; PR+=ge; curl -X PUT "https://api.github.com/repos/o/r/pulls/$PR"',
    'for X in 5/merge; do glab api -X PUT "projects/1/merge_requests/$X"; done',
    'gh api -X PUT "repos/o/r/pulls/${UNSET:-1/mer}ge"',
    'curl -X PUT "https://api.github.com/repos/o/r/pulls/{1/mer,2/mer}ge"',
    'curl -X PUT "https://$U/pulls/1"',
  ];

  for (const cmd of blockedDynamicVectors) {
    it(`Given dynamic slot/authority smuggling ${cmd}, When evaluated, Then shellNeedsGuard returns true`, () => {
      ReviewFixesGuardDsl.assertShellGuarded(cmd, true);
    });
  }

  it('Given T-14z smooth host/prefix curl -X POST "$API/merge_requests" -d title=x, When evaluated, Then shellNeedsGuard returns false', () => {
    ReviewFixesGuardDsl.assertShellGuarded('curl -X POST "$API/merge_requests" -d title=x', false);
  });
});

describe('HIGH-1 & HIGH-5: Encoded contents/commits, \\u006d refs, option prefixes, -X GET upload/json', () => {
  const blockedVectors = [
    'gh api -X PUT repos/o/r/c%6fntents/README.md -f message=x -f content=YQ==',
    'glab api -X POST projects/1/repository/c%6fmmits -f commit_message=x',
    'curl -X POST https://api.github.com/repos/o/r/git/refs -d \'{"ref":"refs/heads/\\u006dain","sha":"abc"}\'',
    'curl --conf x.cfg https://api.github.com/repos/o/r/pulls/1/merge',
    'wget --meth=PUT https://api.github.com/repos/o/r/pulls/1/merge',
    'wget --post-d="x=1" https://api.github.com/repos/o/r/merges',
    'curl -X GET -T f https://api.github.com/repos/o/r/pulls/1/merge',
    "curl -X GET --json '{}' https://api.github.com/repos/o/r/pulls/1/merge",
  ];

  for (const cmd of blockedVectors) {
    it(`Given encoded/prefixed/body-override vector ${cmd}, When evaluated, Then shellNeedsGuard returns true`, () => {
      ReviewFixesGuardDsl.assertShellGuarded(cmd, true);
    });
  }
});

describe('HIGH-2, HIGH-3, HIGH-4: -- operand slice, glab mr comment/note, MCP glab_api opaque/graphql', () => {
  it('Given curl -A -- -d foo=bar https://example.com, When checked via hasReadOnlyHttpMutation, Then true with 0 spawns', () => {
    ReviewFixesGuardDsl.assertReadOnlyHttpVerdict('curl -A -- -d foo=bar https://example.com', true);
  });

  it('Given glab mr comment 1 -m "/merge", When checked via shellNeedsGuard and hasReadOnlyHttpMutation, Then both return true', () => {
    ReviewFixesGuardDsl.assertBothShellAndReadOnlyGuarded('glab mr comment 1 -m "/merge"', true);
  });

  it('Given echo "/merge" | glab mr note 1, When evaluated, Then shellNeedsGuard returns true', () => {
    ReviewFixesGuardDsl.assertShellGuarded('echo "/merge" | glab mr note 1', true);
  });

  it('Given glab mr note 1 (no -m/-F), When evaluated, Then shellNeedsGuard returns true', () => {
    ReviewFixesGuardDsl.assertShellGuarded('glab mr note 1', true);
  });

  it('Given mcp__GitLab__glab_api with --placeholder --method GET, When classified, Then guard is true', () => {
    ReviewFixesGuardDsl.assertMcpVerdict(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/merge_requests/1'], flags: '--placeholder --method GET' },
      true,
    );
  });

  it('Given mcp__GitLab__glab_api graphql with query=@file.gql, When classified, Then guard is true', () => {
    ReviewFixesGuardDsl.assertMcpVerdict(
      'mcp__GitLab__glab_api',
      { args: ['graphql'], flags: { method: 'POST', field: ['query=@file.gql'] } },
      true,
    );
  });
});

describe('HIGH-7: Wave B gaps (BAD_PCT_RE, 2-pass decode, wget -i, curl --url=/--, MCP ID_PARENTS)', () => {
  const blockedShellVectors = [
    'glab api -X PUT "projects/1/merge_requests/%ZZ"',
    'glab api -X PUT "projects/1/merge_requests/2/m%2565rge"',
    'wget -i urls.txt',
    'wget --input-file=urls.txt',
    'curl -X PUT --url=https://api.github.com/repos/o/r/pulls/1/merge',
    'curl -X PUT -- https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of blockedShellVectors) {
    it(`Given ${cmd}, When evaluated, Then shellNeedsGuard returns true`, () => {
      ReviewFixesGuardDsl.assertShellGuarded(cmd, true);
    });
  }

  it('Given mcp__GitLab__glab_api PUT on numeric MR ID with title=x, When classified, Then guard is false', () => {
    ReviewFixesGuardDsl.assertMcpVerdict(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/merge_requests/42'], flags: { method: 'PUT', field: ['title=x'] } },
      false,
    );
  });

  it('Given mcp__GitLab__glab_api PUT on encoded m%65rge endpoint, When classified, Then guard is true', () => {
    ReviewFixesGuardDsl.assertMcpVerdict(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/merge_requests/2/m%65rge'], flags: { method: 'PUT' } },
      true,
    );
  });
});

describe('MED-1, MED-3, MED-4, MED-6: False-positive smoothing, glab api -p, HTTPie a=b & --auth', () => {
  it('Given MED-1 mcp__GitLab__glab_api note with literal ? (body=/retest?), When classified, Then guard is false', () => {
    ReviewFixesGuardDsl.assertMcpVerdict(
      'mcp__GitLab__glab_api',
      { args: ['projects/1/merge_requests/39/notes'], flags: { method: 'POST', field: ['body=/retest?'] } },
      false,
    );
  });

  it('Given MED-3 glab api -p -F body=@/tmp/note.txt, When evaluated, Then shellNeedsGuard returns true', () => {
    ReviewFixesGuardDsl.assertShellGuarded(
      'glab api -p -F body=@/tmp/note.txt projects/1/merge_requests/1/notes',
      true,
    );
  });

  const med4Allowed = [
    'gh pr list --search merge',
    'glab mr list --label merge',
    'BODY="fixed #42"; gh api "repos/o/r/issues/$PR/comments" -f body="$BODY"',
    'curl -s -Y 1000 -z yesterday "$URL"',
  ];

  for (const cmd of med4Allowed) {
    it(`Given MED-4 read/benign command ${cmd}, When evaluated, Then shellNeedsGuard returns false`, () => {
      ReviewFixesGuardDsl.assertShellGuarded(cmd, false);
    });
  }

  it('Given MED-6 http GET https://example.com a=b, When checked via hasReadOnlyHttpMutation, Then true with 0 spawns', () => {
    ReviewFixesGuardDsl.assertReadOnlyHttpVerdict('http GET https://example.com a=b', true);
  });

  it('Given MED-6 http --auth "$AUTH" GET https://example.com, When evaluated, Then shellNeedsGuard returns false', () => {
    ReviewFixesGuardDsl.assertShellGuarded('http --auth "$AUTH" GET https://example.com', false);
  });
});
