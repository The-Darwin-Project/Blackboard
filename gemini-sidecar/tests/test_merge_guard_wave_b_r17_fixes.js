// gemini-sidecar/tests/test_merge_guard_wave_b_r17_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Rounds 17-21
//    (PR #397 evt-17aa717f, CI job 156190293752, evt-b885cfcb, evt-a615a416, evt-e4496ac4,
//    evt-65049315: HIGH-1, MEDIUM-1, MEDIUM-2, MEDIUM-4, F-1, F-2, R19 polish, R20 F-1..F-5, R21 N-1).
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

  static assertRedacted(cmd, secrets, preservedTokens = []) {
    const out = mg.redactCmd(cmd);
    assert.ok(out.includes('<redacted>'), `Expected <redacted> in output for ${JSON.stringify(cmd)}, got: ${out}`);
    for (const secret of secrets) {
      assert.ok(!out.includes(secret), `Expected redactCmd to hide "${secret}", got: ${out}`);
    }
    for (const tok of preservedTokens) {
      assert.ok(out.includes(tok), `Expected redactCmd to preserve "${tok}", got: ${out}`);
    }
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

describe('R18 F-1: Non-GitLab opaque/malformed note payloads and gh pr/issue comment', () => {
  const opaqueNoteCases = [
    'gh api repos/o/r/issues/5/comments --input -',
    'gh api repos/o/r/pulls/5/comments -F body=@/tmp/p',
    'curl -X POST https://api.github.com/repos/o/r/issues/5/comments -d @/tmp/p',
    'curl -X POST https://api.github.com/repos/o/r/issues/5/comments --json \'{"body":"x"}\'',
    'curl -X POST https://api.github.com/repos/o/r/issues/5/comments -F body=x',
    'curl -X POST https://api.github.com/repos/o/r/issues/5/comments -d \'{"body": invalid\'',
    'gh api repos/o/r/issues/5/comments -f "body=$UNDEF"',
    'A=1; gh api repos/o/r/issues/5/comments -f "body=$UNDEF"',
    'gh api repos/o/r/issues/5/comments -f "body=$(cat /tmp/p)"',
    'echo \'{"body":"x"}\' | http POST https://api.github.com/repos/o/r/issues/5/comments',
  ];

  for (const cmd of opaqueNoteCases) {
    it(`Given opaque note payload ${cmd}, When evaluated by shellNeedsGuard, Then returns true`, () => {
      Round17FixesDsl.assertShellGuarded(cmd, true);
    });
  }

  const ghCommentGuarded = [
    'gh pr comment 5',
    'echo /merge | gh pr comment 5',
    'gh pr comment 5 -b "/merge"',
    'gh issue comment 5 --body "/MERGE"',
    'gh pr comment 5 -F -',
    'gh pr comment 5 --body-file /tmp/p',
    'gh pr comment 5 -e',
    'gh pr comment 5 -b "$(cat /tmp/p)"',
    'MSG="/merge"; gh issue comment 5 --body "$MSG"',
    'gh pr comment 5 --body=/merge',
    'gh pr comment 5 -b/merge',
    'gh pr comment 5 -b=/merge',
    'gh pr comment 5 --body-file=/tmp/p',
    'gh pr comment 5 -w',
    'gh pr comment 5 --web',
    'gh pr comment 5 --editor',
    'gh pr comment 5 --body "LGTM" --body "/MERGE"',
  ];

  for (const cmd of ghCommentGuarded) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round17FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it("Given uppercase bin GH pr comment 5 -b /merge, When evaluated by ghGlabSubcmdGuard, Then returns true", () => {
    const api = require('../hooks/merge-guard-api.js');
    assert.equal(api.ghGlabSubcmdGuard('GH', ['pr', 'comment', '5', '-b', '/merge'], ['pr', 'comment', '5']), true);
  });

  const f1KeepGreens = [
    'gh issue comment 5 --body "$MSG"',
    'gh pr comment 5 -b "LGTM"',
    'gh pr comment 5 --delete-last',
    "gh api repos/o/r/issues/1/comments -f 'body=Please check $HOME'",
    'BODY="fixed #42"; gh api "repos/o/r/issues/$PR/comments" -f body="$BODY"',
    'B1="all"; B2="green"; gh api repos/o/r/pulls/5/comments -X POST -f "body=$B1 $B2"',
    'MSG="shipped fix"; gh pr comment 5 --body "$MSG"',
    'BODY=\'{"body":"looks good, no quick action"}\'; curl -X POST https://api.github.com/repos/o/r/pulls/5/comments -d "$BODY"',
    'curl -X POST https://api.github.com/repos/o/r/issues/5/comments -d \'{"body":"see https://x.test?a=1&b=2"}\'',
    'curl -X POST https://api.github.com/repos/o/r/issues/5/comments -d \'{"body":"100% pass & see https://x.test?a=1&b=2"}\'',
    'curl -X POST https://api.github.com/repos/o/r/issues/5/comments -d \'{"a":"x&body=/mergefoo&c=","d":1}\'',
    'curl -X POST https://api.github.com/repos/o/r/issues/5/comments -d \'{"body":"docs: foo & /merge prose"}\'',
    'curl -X POST https://api.github.com/repos/o/r/pulls/5/comments --data-urlencode "body=LGTM /retest"',
    'http --ignore-stdin POST https://api.github.com/repos/o/r/issues/5/comments body="LGTM from httpie"',
    'echo ignored | http --ignore-stdin POST https://api.github.com/repos/o/r/issues/5/comments body="LGTM"',
  ];

  for (const cmd of f1KeepGreens) {
    it(`Given benign F-1 keep-green ${cmd}, When evaluated, Then shellNeedsGuard returns false`, () => {
      Round17FixesDsl.assertShellGuarded(cmd, false);
    });
  }

  const r20FormJsonPolyglotGuarded = [
    'curl -X POST -d \'{"a":"x&body=/merge&c=","d":1}\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
    'curl -X POST -d \'{"a":"x&body=%2Fmerge&c=","d":1}\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
    'curl -X POST -d \'["x&body=/merge&c=",1]\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
    'curl -X POST --data-binary \'{"a":"x&body=/merge&c=","d":1}\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
    'curl -X POST --data-raw \'{"a":"x&body=/merge&c=","d":1}\' https://gitlab.com/api/v4/projects/1/merge_requests/5/discussions',
    'curl -X POST -d \'{"a":"x;body=/merge;c=","d":1}\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
    'BODY=\'{"a":"x&body=/merge&c=","d":1}\'; curl -X POST -d "$BODY" https://api.github.com/repos/o/r/pulls/5/comments',
    'B=\'{{M}}\'; curl --va M=/merge --expand-data "$B" https://api.github.com/repos/o/r/issues/5/comments',
    'http --form POST https://gitlab.com/api/v4/projects/1/merge_requests/5/notes --raw \'{"a":"x&body=/merge&c=","d":1}\'',
  ];

  for (const cmd of r20FormJsonPolyglotGuarded) {
    it(`Given R20 form/JSON polyglot ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round17FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  const r21LeadingSpaceFormGuarded = [
    'curl -X POST -d \'x=1& body=/merge\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
    'curl -X POST -d \' body=/merge\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
    'curl -X POST --data-raw \'x=1&  body=/merge\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
    'curl -X POST --data-binary \'x=1;  body=/merge\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
    'curl -X POST -d \'x=1&+body=%2fmerge\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
    'curl -X POST -d \'x=1&%20body=+%0A/MERGE\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
    'curl -X POST -d \'x=1&%62ody=/merge\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
    'curl -X POST -d \'&body[]=/merge&note[note]=ok\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
    'curl -X POST -d \' body={"note":"/merge"}\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
  ];

  for (const cmd of r21LeadingSpaceFormGuarded) {
    it(`Given R21 leading-space form ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round17FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R18 F-2: ubi9 curl 7.76.1 prefix & case-insensitive flags and redactCmd', () => {
  const curlGuarded = [
    'curl --form-s a=b https://api.github.com/repos/o/r/pulls/1/merge',
    'curl -X POST --data-urlenc "body=%2FMERGE" https://gitlab.example/api/v4/projects/1/merge_requests/5/notes',
    'curl -X POST --data-urlenc "body@/tmp/f" https://api.github.com/repos/o/r/issues/5/comments',
    'curl --url-que "body=%2Fmerge" -X POST https://api.github.com/repos/o/r/issues/5/comments',
    'curl --nex -X POST https://example.com',
    'curl --DATA \'{"body":"/merge"}\' https://api.github.com/repos/o/r/issues/5/comments',
    'curl --REQUEST PUT https://api.github.com/repos/o/r/pulls/1/merge',
    'curl -X PUT --request-t /repos/o/r/pulls/1/merge https://api.github.com/repos/o/r/pulls/1/comments',
    'curl -X PUT --ur=https://api.github.com/repos/o/r/pulls/1/merge',
    'curl -X POST --data-a \'{"body":"/merge"}\' https://api.github.com/repos/o/r/issues/5/comments',
    'curl -X POST --data-b \'{"body":"/merge"}\' https://api.github.com/repos/o/r/issues/5/comments',
    'curl -X POST --data-r \'{"body":"/merge"}\' https://api.github.com/repos/o/r/issues/5/comments',
    'curl -X POST --js \'{"body":"x"}\' https://api.github.com/repos/o/r/issues/5/comments',
    'curl --up /tmp/f https://api.github.com/repos/o/r/pulls/1/merge',
    'curl --conf /tmp/curlrc https://example.com',
    'curl --va M=/merge --expand-data-u "body={{M}}" https://api.github.com/repos/o/r/issues/5/comments',
    'curl --va U=https://api.github.com/repos/o/r/pulls/1/merge --expand-ur "{{U}}" -X PUT',
    'curl --upload-f /tmp/f https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of curlGuarded) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round17FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  const curlKeepGreens = [
    'curl --ge -d q=1 https://api.github.com/repos/o/r/pulls/1',
    'curl --heade "$AUTH_HDR" https://api.github.com/repos/o/r/pulls/1',
    'curl --form-escape -I https://example.com',
    'curl --proxy-u "$CREDS" --cookie- "$JAR" --max-t 5 --connect-ti 3 https://api.github.com/repos/o/r/pulls/1',
    'curl --user- "bot/pulls/1/merge" --ref "https://x.test/pulls/1/merge" --du "$HDR_OUT" https://api.github.com/repos/o/r/pulls/1',
    'curl --oa "$TOK" --cac /etc/ssl/cert.pem --res api.github.com:443:127.0.0.1 --max-r 2 https://api.github.com/repos/o/r/pulls/1',
    'curl --w "%{http_code}" --lim 100k --speed-l 10 --speed-t 5 --ti "2026-01-01" https://api.github.com/repos/o/r/pulls/1',
    'curl --upload-flags "$F" -I https://example.com',
    'curl --upload-flags=x -I https://example.com',
    'curl --UPLOAD-FLAGS "$F" -I https://example.com',
    'curl --dump-ca-embed https://example.com',
  ];

  for (const cmd of curlKeepGreens) {
    it(`Given benign curl keep-green ${cmd}, When evaluated, Then both return false`, () => {
      Round17FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, false);
    });
  }

  const redactCases = [
    { cmd: 'curl --proxy-u admin:s3cr3t https://x.test', secrets: ['s3cr3t'], keep: ['https://x.test'] },
    { cmd: 'curl --oa s3cr3t_tok https://x.test', secrets: ['s3cr3t_tok'], keep: ['https://x.test'] },
    { cmd: 'curl --oauth2 s3cr3t_o2 https://x.test', secrets: ['s3cr3t_o2'], keep: ['https://x.test'] },
    { cmd: 'curl --oauth2-b s3cr3t_o2b https://x.test', secrets: ['s3cr3t_o2b'], keep: ['https://x.test'] },
    { cmd: 'curl --netrc-f /etc/s3cr3t_netrc https://x.test', secrets: ['s3cr3t_netrc'], keep: ['https://x.test'] },
    { cmd: 'curl --pas s3cr3t_kp https://x.test', secrets: ['s3cr3t_kp'], keep: ['https://x.test'] },
    { cmd: 'curl --proxy-pa s3cr3t_pp https://x.test', secrets: ['s3cr3t_pp'], keep: ['https://x.test'] },
    { cmd: 'wget --http-pass s3cr3t_hp https://x.test', secrets: ['s3cr3t_hp'], keep: ['https://x.test'] },
    { cmd: 'wget --http-u s3cr3t_hu --http-proxy-p s3cr3t_hpp https://x.test', secrets: ['s3cr3t_hu', 's3cr3t_hpp'], keep: ['https://x.test'] },
    { cmd: 'wget --ftp-password s3cr3t_fp --ftp-user s3cr3t_fu https://x.test', secrets: ['s3cr3t_fp', 's3cr3t_fu'], keep: ['https://x.test'] },
    { cmd: 'wget --ftp-pass s3cr3t_fp2 --ftp-u s3cr3t_fu2 https://x.test', secrets: ['s3cr3t_fp2', 's3cr3t_fu2'], keep: ['https://x.test'] },
  ];

  for (const tc of redactCases) {
    it(`Given ${tc.cmd}, When redacted, Then hides secret and preserves URL`, () => {
      Round17FixesDsl.assertRedacted(tc.cmd, tc.secrets, tc.keep);
    });
  }

  it('Given curl --ftp-pasv https://x.test, When redacted, Then preserves URL without redacting', () => {
    const out = mg.redactCmd('curl --ftp-pasv https://x.test');
    assert.ok(out.includes('https://x.test') && !out.includes('<redacted>'), `Expected benign --ftp-pasv URL preserved, got: ${out}`);
  });
});
