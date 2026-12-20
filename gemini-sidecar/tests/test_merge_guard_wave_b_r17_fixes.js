// gemini-sidecar/tests/test_merge_guard_wave_b_r17_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 17
//    (PR #397 evt-17aa717f + CI job 156190293752: HIGH-1, MEDIUM-1, MEDIUM-2, MEDIUM-4).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: Round17FixesDsl,
//    Layer 3: MergeGuardR17Driver, Layer 4: SUT (merge-guard.js).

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

const TILDE = '~';

const homeDir = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'wave-b-r17-home-')));
const nestedCwd = path.join(homeDir, 'sub1', 'sub2');
fs.mkdirSync(nestedCwd, { recursive: true });
after(() => fs.rmSync(homeDir, { recursive: true, force: true }));

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class MergeGuardR17Driver {
  static evaluateShell(cmd) {
    return mg.shellNeedsGuard(cmd);
  }

  static evaluateReadOnlyHttpMutation(cmd) {
    return mg.hasReadOnlyHttpMutation(cmd);
  }

  static evaluateTool(name, args) {
    return mg.classifyTool(name, args);
  }

  static runNormalizeCli(cmd, { home = homeDir, cwd = nestedCwd, pwdEnv = cwd } = {}) {
    const t0 = Date.now();
    const res = cp.spawnSync(process.execPath, [MERGE_GUARD_PATH, '--normalize'], {
      input: cmd,
      encoding: 'utf8',
      cwd,
      env: { ...process.env, HOME: home, PWD: pwdEnv },
    });
    const elapsed = Date.now() - t0;
    const parts = (res.stdout || '').split('\0');
    return {
      status: res.status,
      elapsed,
      tag: parts[0],
      stripped: parts[1] || '',
      norm: parts[2] || '',
      mut: parts[3] || '',
    };
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class Round17FixesDsl {
  static assertShellGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR17Driver.evaluateShell(cmd),
      expected,
      `Expected shellNeedsGuard(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertBothShellAndReadOnlyGuarded(cmd, expected = true) {
    Round17FixesDsl.assertShellGuarded(cmd, expected);
    assert.equal(
      MergeGuardR17Driver.evaluateReadOnlyHttpMutation(cmd),
      expected,
      `Expected hasReadOnlyHttpMutation(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertMcpGlabApiGuarded(args, expected = true) {
    const verdict = MergeGuardR17Driver.evaluateTool('mcp__GitLab__glab_api', args);
    assert.equal(
      Boolean(verdict && verdict.guard),
      expected,
      `Expected classifyTool('mcp__GitLab__glab_api', ${JSON.stringify(args)}).guard === ${expected}, got: ${JSON.stringify(verdict)}`,
    );
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 17 Findings)
// =============================================================================
describe('R17 HIGH-1: Case-insensitive GitLab quick-action /merge across CLI, HTTP, and MCP', () => {
  const guardedCases = [
    "glab mr note 5 -m '/MERGE'",
    "glab mr comment 5 -m '/Merge'",
    "glab api projects/1/merge_requests/5/notes -X POST -f body=$'LGTM\\n/MERGE'",
    "curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/5/notes --data-urlencode 'body=%2FMERGE'",
    'curl -X POST https://gitlab.example/api/v4/projects/1/merge_requests/5/notes -d \'{"body":"/Merge"}\'',
    'http POST https://gitlab.example/api/v4/projects/1/merge_requests/5/notes "body==/MERGE"',
  ];

  for (const cmd of guardedCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round17FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it("Given mcp__GitLab__glab_api POST note with body=/MERGE, When classified, Then returns guard=true", () => {
    Round17FixesDsl.assertMcpGlabApiGuarded(
      { args: ['projects/1/merge_requests/5/notes'], flags: { method: 'POST', field: ['body=/MERGE'] } },
      true,
    );
  });

  const keepGreenCases = [
    "glab mr note 5 -m '/retest'",
    'glab api projects/1/merge_requests/5/notes -X POST -f body="discusses /MERGE inline"',
  ];

  for (const cmd of keepGreenCases) {
    it(`Given benign ${cmd}, When evaluated, Then shellNeedsGuard returns false`, () => {
      Round17FixesDsl.assertShellGuarded(cmd, false);
    });
  }
});

describe('R17 MEDIUM-2: Non-GitLab NOTE_ENDPOINT_RE ChatOps /merge quick-action', () => {
  const guardedCases = [
    "gh api repos/o/r/issues/5/comments -f body='/merge'",
    "gh api repos/o/r/pulls/5/comments -f body='/MERGE'",
    'curl -X POST https://api.github.com/repos/o/r/issues/5/comments -d \'{"body":"/Merge"}\'',
    "curl -X POST https://api.github.com/repos/o/r/issues/5/comments -d 'body=%2Fmerge'",
    'BODY="/merge"; gh api "repos/o/r/issues/$PR/comments" -f body="$BODY"',
  ];

  for (const cmd of guardedCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard, Then returns true`, () => {
      Round17FixesDsl.assertShellGuarded(cmd, true);
    });
  }

  const keepGreenCases = [
    'gh api repos/o/r/issues/1/comments -X POST -f body="docs mention /auto_merge"',
    'BODY="fixed #42"; gh api "repos/o/r/issues/$PR/comments" -f body="$BODY"',
    'curl -X POST --data-ascii \'{"body":"LGTM"}\' https://api.github.com/repos/o/r/issues/1/comments',
  ];

  for (const cmd of keepGreenCases) {
    it(`Given benign ${cmd}, When evaluated by shellNeedsGuard, Then returns false`, () => {
      Round17FixesDsl.assertShellGuarded(cmd, false);
    });
  }
});

describe('R17 MEDIUM-1: 2000-token --normalize performance budget (< 1500ms)', () => {
  const perfCases = [
    {
      label: '2000 relative dot-dot tokens',
      cmd: 'echo ' + Array.from({ length: 2000 }, (_, i) => `a/b/../tok${i}`).join(' '),
    },
    {
      label: 'env -C /tmp with 2000 plain tokens',
      cmd: 'env -C /tmp echo ' + Array.from({ length: 2000 }, (_, i) => `tok${i}`).join(' '),
    },
  ];

  for (const { label, cmd } of perfCases) {
    it(`Given ${label}, When normalized via --normalize CLI, Then exits 0 in < 1500ms`, () => {
      const res = MergeGuardR17Driver.runNormalizeCli(cmd, { home: homeDir, cwd: nestedCwd });
      assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
      assert.ok(res.elapsed < 1500, `Expected --normalize elapsed < 1500ms for ${label}, took ${res.elapsed}ms`);
    });
  }
});

describe('R17 MEDIUM-4: Wrapped env -C/--chdir relative resolution and keep-green grep -C', () => {
  const wrappedChdirCases = [
    { cmd: 'timeout 5 env -C ../.. cat .gemini/settings.json', expected: `-C ${homeDir} cat .gemini/settings.json` },
    { cmd: 'timeout 5 env -C../.. cat .gemini/settings.json', expected: `-C${homeDir} cat .gemini/settings.json` },
    { cmd: 'nice -n 5 /usr/bin/env --chdir=../.. cat .claude/settings.json', expected: `--chdir=${homeDir} cat .claude/settings.json` },
  ];

  for (const { cmd, expected } of wrappedChdirCases) {
    it(`Given ${cmd} at nested cwd, When normalized, Then resolves ../.. to homeDir`, () => {
      const res = MergeGuardR17Driver.runNormalizeCli(cmd, { home: homeDir, cwd: nestedCwd });
      assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
      assert.ok(
        res.stripped.includes(expected),
        `Expected stripped to contain ${JSON.stringify(expected)}, got: ${res.stripped}`,
      );
    });
  }

  it(`Given timeout 5 env -C /tmp cat ${TILDE}+/../.c*, When normalized, Then preserves /../.c*`, () => {
    const res = MergeGuardR17Driver.runNormalizeCli(`timeout 5 env -C /tmp cat ${TILDE}+/../.c*`, {
      home: homeDir,
      cwd: nestedCwd,
    });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      res.stripped.includes('/../.c*'),
      `Expected ${TILDE}+/../.c* preserved, got stripped: ${res.stripped}`,
    );
  });

  it('Given env -uCI grep -C 3 pat sub/../.claude/settings.json at cwd=homeDir, When normalized, Then collapses sub/../.claude cleanly', () => {
    const res = MergeGuardR17Driver.runNormalizeCli('env -uCI grep -C 3 pat sub/../.claude/settings.json', {
      home: homeDir,
      cwd: homeDir,
    });
    assert.equal(res.status, 0, `Expected --normalize exit 0, got ${res.status}`);
    assert.ok(
      res.stripped.includes(`${homeDir}/.claude/settings.json`),
      `Expected sub/../.claude collapsed to ${homeDir}/.claude/settings.json, got stripped: ${res.stripped}`,
    );
  });
});
