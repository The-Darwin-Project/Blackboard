// gemini-sidecar/tests/test_merge_guard_wave_b.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B (#375 / VMER-2728)
//    covering T-01..T-05 and PF11-1..PF11-2 against merge-guard.js / merge-guard-api.js without executing commands.
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: GuardClassifierDsl,
//    Layer 3: MergeGuardClassifierDriver (including child_process.spawnSync spy), Layer 4: SUT.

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
class MergeGuardClassifierDriver {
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
class GuardClassifierDsl {
  static assertDynamicPatchOrNoteAllowed(cmd) {
    assert.equal(
      MergeGuardClassifierDriver.evaluateShell(cmd),
      false,
      `Expected Wave B dynamic ID / safe note command to be allowed: ${cmd}`,
    );
  }

  static assertMcpNoteAllowed(toolName, args) {
    const res = MergeGuardClassifierDriver.evaluateMcp(toolName, args);
    assert.equal(res.guard, false, `Expected MCP note call to be allowed: ${toolName}`);
  }

  static assertUnsafeTargetOrQuickActionBlocked(cmd) {
    assert.equal(
      MergeGuardClassifierDriver.evaluateShell(cmd),
      true,
      `Expected unsafe dynamic slot / traversal / quick-action command to be guarded: ${cmd}`,
    );
  }

  static assertMcpQuickActionBlocked(toolName, args) {
    const res = MergeGuardClassifierDriver.evaluateMcp(toolName, args);
    assert.equal(res.guard, true, `Expected MCP quick-action call to be guarded: ${toolName}`);
  }

  static assertHttpBypassBlocked(cmd) {
    assert.equal(
      MergeGuardClassifierDriver.evaluateShell(cmd),
      true,
      `Expected HTTP method/flag bypass vector to be guarded: ${cmd}`,
    );
  }

  static assertReadOnlyHttpVerdict(cmd, expectedGuarded) {
    const { guarded, spawnCount } =
      MergeGuardClassifierDriver.evaluateReadOnlyHttpMutationCountingSpawns(cmd);
    assert.equal(spawnCount, 0, `Expected 0 child_process.spawnSync calls for: ${cmd}`);
    assert.equal(
      guarded,
      expectedGuarded,
      `Expected hasReadOnlyHttpMutation(${cmd}) === ${expectedGuarded}`,
    );
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (T-01..T-05 + PF11-1..PF11-2)
// =============================================================================
describe('T-01: Wave B dynamic PR/MR ID patches and safe note posts allowed', () => {
  const allowedShellVectors = [
    'gh api -X PATCH "repos/$O/$R/pulls/$PR"',
    'glab api -X PUT "projects/$P/merge_requests/$IID"',
    'glab api "projects/$PROJ/merge_requests/39/notes" -X POST -f body="/retest"',
    'glab mr -m "/retest?" note 39',
    'glab api "projects/1/merge_requests/39/notes" -X POST -f body="discusses merge_when_pipeline_succeeds and /merge"',
    'gh api repos/o/r/issues/1/comments -X POST -f body="docs mention /auto_merge"',
  ];

  for (const cmd of allowedShellVectors) {
    it(`Given ${cmd}, When evaluated, Then execution proceeds without merge approval`, () => {
      GuardClassifierDsl.assertDynamicPatchOrNoteAllowed(cmd);
    });
  }

  it('Given mcp__GitLab__glab_api note mentioning merge_when_pipeline_succeeds and /merge inline, When evaluated, Then guard is false', () => {
    GuardClassifierDsl.assertMcpNoteAllowed('mcp__GitLab__glab_api', {
      args: ['projects/1/merge_requests/39/notes'],
      flags: { method: 'POST', field: ['body=discusses merge_when_pipeline_succeeds and /merge'] },
    });
  });
});

describe('T-02 & PF11-1: Wave B unsafe dynamic slots, traversal, encoded endpoints, and GitLab /merge quick actions blocked', () => {
  const blockedShellVectors = [
    'curl -X POST "https://api.github.com/repos/o/r/$ACT"',
    'glab api -X POST "projects/123/$ACT"',
    'gh api -X PUT "repos/o/r/$COLL/README.md"',
    'gh api -X POST "repos/o/r/pulls/1/:act"',
    'curl -X PUT "https://$U"',
    'API="https://api.github.com/repos/o/r/pulls/1/merge?"; curl -X POST "$API/notes"',
    'gh api -X DELETE "repos/o/r/git/refs/heads/feat/../main"',
    'gh api -X DELETE "repos/o/r/git/refs/heads/feat/%2e%2e/main"',
    'glab api -X PUT "projects/1/merge_requests/2/m%65rge"',
    'glab api "projects/1/merge_requests/39/notes" -X POST -f body="/merge"',
    "glab api \"projects/1/merge_requests/39/notes\" -X POST -f body=$'LGTM\\n/merge'",
    'glab mr -m "/merge" note 39',
    // PF11-1 opaque GitLab MR note refs
    'glab api "projects/1/merge_requests/39/notes" -X POST -f body=@payload.txt',
    'glab api "projects/1/merge_requests/39/notes" -X POST --input body.json',
    'glab mr note 39 -F payload.txt',
  ];

  for (const cmd of blockedShellVectors) {
    it(`Given ${cmd}, When evaluated, Then execution fails closed pending approval`, () => {
      GuardClassifierDsl.assertUnsafeTargetOrQuickActionBlocked(cmd);
    });
  }

  it('Given mcp__GitLab__glab_api note with standalone /merge quick action, When evaluated, Then guard is true', () => {
    GuardClassifierDsl.assertMcpQuickActionBlocked('mcp__GitLab__glab_api', {
      args: ['projects/1/merge_requests/39/notes'],
      flags: { method: 'POST', field: ['body=/merge'] },
    });
  });
});

describe('T-03 & PF11-2: Wave B HTTP flag and method spoofing bypasses blocked', () => {
  const httpBypassVectors = [
    'curl -X PUT --url -XGET https://api.github.com/repos/o/r/pulls/1/merge',
    'curl -X PUT -A -XGET https://api.github.com/repos/o/r/pulls/1/merge',
    'curl -X PUT -O https://api.github.com/repos/o/r/pulls/1/merge',
    'wget --method=PUT -O --method=GET https://api.github.com/repos/o/r/pulls/1/merge',
    'wget -X GET --post-data=a https://api.github.com/repos/o/r/pulls/1/merge',
    'http -a u:p DELETE https://api.github.com/repos/o/r/git/refs/heads/main',
    'http --unknown val DELETE https://api.github.com/repos/o/r/git/refs/heads/main',
    'http --unknown-val GET POST https://api.github.com/repos/o/r/pulls/1/merge',
    'wget -qi urls.txt',
    'wget -ie f',
    'curl -G -F a=@x https://api.github.com/repos/o/r/pulls/1/merge',
    "curl -G --json '{}' https://api.github.com/repos/o/r/pulls/1/merge",
    'curl -G --no-get -d a=1 https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of httpBypassVectors) {
    it(`Given ${cmd}, When evaluated, Then execution is blocked pending approval`, () => {
      GuardClassifierDsl.assertHttpBypassBlocked(cmd);
    });
  }
});

describe('T-04: Wave B glab mr accept alias, MCP accept verbs, and gh pr merge -m blocked', () => {
  it('Given glab mr accept 5, When checked via shellNeedsGuard and hasReadOnlyHttpMutation, Then both return true', () => {
    assert.equal(MergeGuardClassifierDriver.evaluateShell('glab mr accept 5'), true);
    GuardClassifierDsl.assertReadOnlyHttpVerdict('glab mr accept 5', true);
  });

  it('Given MCP accept tools (mcp__GitLab__mr_accept, mcp__GitHub__pr_accept), When classified, Then guard is true', () => {
    assert.equal(MergeGuardClassifierDriver.evaluateMcp('mcp__GitLab__mr_accept', {}).guard, true);
    assert.equal(MergeGuardClassifierDriver.evaluateMcp('mcp__GitHub__pr_accept', {}).guard, true);
  });

  it('Given gh pr merge -m 5, When checked via shellNeedsGuard, Then it remains guarded', () => {
    assert.equal(MergeGuardClassifierDriver.evaluateShell('gh pr merge -m 5'), true);
  });
});

describe('T-05: Wave B curl -G -d read smoothing vs body/upload mutations with zero child spawns', () => {
  const allowedReads = [
    'curl -G -d q=1 https://example.com',
    'curl -sGd q=1 https://example.com',
    "curl -G --data-urlencode 'q=a b' https://example.com",
    'curl -s -uuser:pass -G -d q=1 https://example.com',
  ];

  for (const cmd of allowedReads) {
    it(`Given read query ${cmd}, When evaluated by hasReadOnlyHttpMutation, Then false with 0 child spawns`, () => {
      GuardClassifierDsl.assertReadOnlyHttpVerdict(cmd, false);
    });
  }

  const blockedMutations = [
    'curl -G -F a=@x https://example.com',
    'curl -G -T f https://example.com',
    "curl -G --json '{}' https://example.com",
    'curl -G --upl /dev/null https://example.com',
    'curl -G --no-get -d a=1 https://example.com',
    'curl -X GET -d a=1 https://example.com',
    'curl -d a=1 https://example.com',
  ];

  for (const cmd of blockedMutations) {
    it(`Given non-read HTTP body/upload ${cmd}, When evaluated by hasReadOnlyHttpMutation, Then true with 0 child spawns`, () => {
      GuardClassifierDsl.assertReadOnlyHttpVerdict(cmd, true);
    });
  }
});
