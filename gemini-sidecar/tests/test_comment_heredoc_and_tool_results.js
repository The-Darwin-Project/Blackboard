// gemini-sidecar/tests/test_comment_heredoc_and_tool_results.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for PR #407 Rounds 2-3
//    (strict depth-0 quoted cat-heredoc folding on gh/glab comments/notes, H1-H3/L2/AI-1..4,
//    and 3-/4-depth stripToolResults with UUID_SEG_RE and ./.. isolation).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: CommentAndToolResultsDsl,
//    Layer 3: GuardDriver (classify, hasReadOnlyHttpMutation, vm, vr, claudeMergeGuard), Layer 4: SUT.

'use strict';

const { describe, it, after } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

// =============================================================================
// Layer 4: SUT Targets & Temp HOME Fixtures
// =============================================================================
const HOOK_DIR = path.resolve(__dirname, '..', 'hooks');
const MUTATIONS_HOOK = path.join(HOOK_DIR, 'validate-mutations.sh');
const REVIEWER_HOOK = path.join(HOOK_DIR, 'validate-reviewer-bash.sh');
const mg = require('../hooks/merge-guard.js');
const { claudeMergeGuard } = require('../claude-guard.js');

const UUID = 'fa31425b-3038-40c7-a801-c845fff89dea';
const TMP_HOME = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'tr-r1-')));
const CLAUDE_DIR = path.join(TMP_HOME, '.claude');
const PROJ_ROOT = path.join(CLAUDE_DIR, 'projects');
const PROJ_DIR = path.join(PROJ_ROOT, '-data-workspace');
const TR_DIR_3 = path.join(PROJ_DIR, 'tool-results'), SESS_DIR = path.join(PROJ_DIR, UUID);
const TR_DIR_4 = path.join(SESS_DIR, 'tool-results'), BAD_UUID_TR = path.join(PROJ_DIR, 'not-a-uuid', 'tool-results');
const SNEAKY_TR = path.join(CLAUDE_DIR, 'tool-results'), DOT_TR = path.join(PROJ_ROOT, 'tool-results');
const SYM_SESS = path.join(PROJ_DIR, '11111111-1111-4111-8111-111111111111'), NESTED_DIR = path.join(TR_DIR_4, 'sub');
for (const d of [TR_DIR_3, NESTED_DIR, BAD_UUID_TR, SNEAKY_TR, DOT_TR]) fs.mkdirSync(d, { recursive: true });
fs.symlinkSync(SESS_DIR, SYM_SESS);
const f3 = path.join(TR_DIR_3, 'legacy.txt'), f4 = path.join(TR_DIR_4, 'mcp-bb.txt');
const hlSrc = path.join(TR_DIR_4, 'hl-src.txt'), hlF4 = path.join(TR_DIR_4, 'hl.txt');
const nestedF4 = path.join(NESTED_DIR, 'nested.txt'), missingF4 = path.join(TR_DIR_4, 'missing.txt');
const symF4 = path.join(SYM_SESS, 'tool-results', 'mcp-bb.txt'), badUuidF4 = path.join(BAD_UUID_TR, 'mcp-bb.txt');
const settingsFile = path.join(SESS_DIR, 'settings.json');
fs.writeFileSync(f3, 'legacy content\n'); fs.writeFileSync(f4, '{"nodes":[1,2]}\n### Turn 1\n');
fs.writeFileSync(hlSrc, 'hardlink source\n'); fs.linkSync(hlSrc, hlF4); // keeps f4.nlink === 1
fs.writeFileSync(nestedF4, 'nested content\n'); fs.writeFileSync(badUuidF4, 'not a uuid\n');
fs.writeFileSync(path.join(SNEAKY_TR, 'sneaky.txt'), 'sneaky\n'); fs.writeFileSync(path.join(DOT_TR, 'dot.txt'), 'dot\n');
fs.writeFileSync(settingsFile, '{"secret":"nope"}\n');
after(() => fs.rmSync(TMP_HOME, { recursive: true, force: true }));

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class GuardDriver {
  static classify(command) { return mg.classify({ tool_name: 'Bash', tool_input: { command } }); }
  static hasReadOnlyMutation(command) { return mg.hasReadOnlyHttpMutation(command); }

  static runHook(hookPath, command, extraEnv = {}) {
    return new Promise((resolve, reject) => {
      const env = {
        PATH: process.env.PATH,
        HOME: process.env.HOME || os.homedir(),
        AGENT_CLI: 'agy',
        SIDECAR_PORT: '1',
        DARWIN_WORK_STYLE: 'autonomous',
        HOOK_BUDGET_SEC: '20',
        ...extraEnv,
      };
      const proc = cp.spawn('bash', [hookPath], { env, stdio: ['pipe', 'pipe', 'pipe'] });
      let stdout = '';
      let stderr = '';
      proc.stdout.on('data', (d) => { stdout += d.toString('utf8'); }); proc.stderr.on('data', (d) => { stderr += d.toString('utf8'); });
      proc.on('error', reject);
      proc.on('close', (code) => { let json = null; try { json = JSON.parse(stdout.trim()); } catch (_) {} resolve({ code, stdout, stderr, json }); });
      proc.stdin.on('error', (err) => { if (err && err.code !== 'EPIPE' && err.code !== 'ERR_STREAM_DESTROYED') reject(err); });
      proc.stdin.write(JSON.stringify({ tool_name: 'Bash', tool_input: { command } })); proc.stdin.end();
    });
  }

  static runMutations(command, role, extraEnv = {}) { return GuardDriver.runHook(MUTATIONS_HOOK, command, { AGENT_ROLE: role, ...extraEnv }); }
  static runReviewerBash(command, extraEnv = {}) { return GuardDriver.runHook(REVIEWER_HOOK, command, extraEnv); }

  static async runClaudeGuard(command, role, tempHome) {
    const origHome = process.env.HOME;
    const origPort = process.env.SIDECAR_PORT;
    if (tempHome) process.env.HOME = tempHome;
    process.env.SIDECAR_PORT = '1';
    try {
      return await claudeMergeGuard(
        { tool_name: 'Bash', tool_input: { command } },
        { role, sidecarPort: 1, fetchApproval: async () => ({ approved: false }) },
      );
    } finally {
      if (origHome === undefined) delete process.env.HOME;
      else process.env.HOME = origHome;
      if (origPort === undefined) delete process.env.SIDECAR_PORT;
      else process.env.SIDECAR_PORT = origPort;
    }
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class CommentAndToolResultsDsl {
  static async assertBenignCommentAllowed(command, { checkRo = true, expectRoDeny = false, checkCodeReviewer = false, checkVr = false } = {}) {
    const cls = GuardDriver.classify(command);
    const [dev, sys, cmg] = await Promise.all([
      GuardDriver.runMutations(command, 'developer'), GuardDriver.runMutations(command, 'sysadmin'), GuardDriver.runClaudeGuard(command, 'developer'),
    ]);
    assert.equal(cls.guard, false, `Expected classify().guard === false for ${command}, got ${JSON.stringify(cls)}`);
    if (checkRo) assert.equal(GuardDriver.hasReadOnlyMutation(command), false, `Expected hasReadOnlyHttpMutation() === false for ${command}`);
    assert.equal(dev.json?.decision, 'allow', `Expected vm(developer) allow for ${command}, got ${dev.stdout}`);
    assert.equal(sys.json?.decision, 'allow', `Expected vm(sysadmin) allow for ${command}, got ${sys.stdout}`);
    assert.equal(cmg, null, `Expected claudeMergeGuard(developer) === null for ${command}, got ${String(cmg)}`);
    if (expectRoDeny) {
      assert.equal(GuardDriver.hasReadOnlyMutation(command), true, `Expected hasReadOnlyHttpMutation() === true for ${command}`);
      const [rev, vr] = await Promise.all([GuardDriver.runMutations(command, 'code_reviewer'), GuardDriver.runReviewerBash(command)]);
      assert.equal(rev.json?.decision, 'deny', `Expected vm(code_reviewer) deny for ${command}, got ${rev.stdout}`);
      assert.equal(vr.code, 2, `Expected vr rc=2 for ${command}, got rc=${vr.code} stdout=${vr.stdout}`);
      assert.equal(typeof (await GuardDriver.runClaudeGuard(command, 'code_reviewer')), 'string', `Expected claudeMergeGuard(code_reviewer) denial for ${command}`);
    } else if (checkCodeReviewer) {
      const rev = await GuardDriver.runMutations(command, 'code_reviewer');
      assert.equal(rev.json?.decision, 'allow', `Expected vm(code_reviewer) allow for ${command}, got ${rev.stdout}`);
    }
    if (checkVr) {
      const vr = await GuardDriver.runReviewerBash(command);
      assert.equal(vr.code, 0, `Expected vr rc=0 for ${command}, got rc=${vr.code} stderr=${vr.stderr}`);
    }
  }

  static async assertHeredocGuarded(command) {
    const cls = GuardDriver.classify(command);
    const ro = GuardDriver.hasReadOnlyMutation(command);
    const [dev, rev, vr] = await Promise.all([
      GuardDriver.runMutations(command, 'developer'),
      GuardDriver.runMutations(command, 'code_reviewer'),
      GuardDriver.runReviewerBash(command),
    ]);
    const cmg = await GuardDriver.runClaudeGuard(command, 'developer');
    assert.equal(cls.guard, true, `Expected classify().guard === true for ${command}, got ${JSON.stringify(cls)}`);
    assert.equal(ro, true, `Expected hasReadOnlyHttpMutation() === true for ${command}`);
    assert.equal(dev.json?.decision, 'deny', `Expected vm(developer) deny for ${command}, got ${dev.stdout}`);
    assert.match(dev.json?.reason || '', /Merge REFUSED.*Hint:/, `Unexpected vm(developer) reason for ${command}: ${dev.stdout}`);
    assert.equal(rev.json?.decision, 'deny', `Expected vm(code_reviewer) deny for ${command}, got ${rev.stdout}`);
    assert.match(rev.json?.reason || '', /\S+/, `Expected non-empty vm(code_reviewer) reason for ${command}: ${rev.stdout}`);
    assert.equal(vr.code, 2, `Expected vr rc=2 for ${command}, got rc=${vr.code} stdout=${vr.stdout}`);
    assert.equal(typeof cmg, 'string', `Expected claudeMergeGuard(developer) denial string for ${command}, got ${String(cmg)}`);
    assert.match(cmg, /Merge REFUSED.*Hint:/, `Unexpected claudeMergeGuard(developer) reason for ${command}: ${cmg}`);
  }

  static async assertToolResultAllowed(command) {
    const [rev, vr] = await Promise.all([
      GuardDriver.runMutations(command, 'code_reviewer', { HOME: TMP_HOME }),
      GuardDriver.runReviewerBash(command, { HOME: TMP_HOME }),
    ]);
    const cmg = await GuardDriver.runClaudeGuard(command, 'code_reviewer', TMP_HOME);
    assert.equal(rev.json?.decision, 'allow', `Expected vm(code_reviewer) allow for ${command}, got ${rev.stdout}`);
    assert.equal(vr.code, 0, `Expected vr rc=0 for ${command}, got rc=${vr.code} stderr=${vr.stderr}`);
    assert.equal(cmg, null, `Expected claudeMergeGuard(code_reviewer) === null for ${command}, got ${String(cmg)}`);
  }

  static async assertToolResultDenied(command) {
    const [rev, vr] = await Promise.all([
      GuardDriver.runMutations(command, 'code_reviewer', { HOME: TMP_HOME }),
      GuardDriver.runReviewerBash(command, { HOME: TMP_HOME }),
    ]);
    assert.equal(rev.json?.decision, 'deny', `Expected vm(code_reviewer) deny for ${command}, got ${rev.stdout}`);
    assert.equal(vr.code, 2, `Expected vr rc=2 for ${command}, got rc=${vr.code} stdout=${vr.stdout}`);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (PR #407 Round 2)
// =============================================================================
describe('Suite 1: Benign gh/glab quoted cat-heredoc comments (evt-00000001 keep-greens)', () => {
  const cases = [
    // vr:173 intentionally flags raw (` and & "$HOME" on read-only reviewer subagents.
    { cmd: "glab mr note 973 -R group/project -m \"$(cat <<'EOF'\n### Darwin Pre-Merge Code Review (`evt-00000001`, HEAD `deadbeef`) — **REQUEST CHANGES**\nIn function foo(), hash/alias/PATH=/usr/bin & \"$HOME\" $(not_run)\nEOF\n)\"", checkRo: true, checkCodeReviewer: true, checkVr: false },
    { cmd: 'glab mr comment 973 -m="$(cat <<"EOF"\nLGTM — no issues\nEOF\n)"', checkRo: true, checkCodeReviewer: true, checkVr: true },
    { cmd: "gh pr comment 403 --repo org/repo -b \"$(cat <<-'EOF'\n\t### Summary\n\tClean diff\n\tEOF\n)\"", checkRo: true },
    { cmd: 'gh issue comment 406 --body "$(cat <<\\EOF\nTracked follow-up\nEOF\n)"', checkRo: true },
    { cmd: "MSG=\"$(cat <<'EOF'\nMulti-line body\nEOF\n)\"; gh pr comment 403 -b \"$MSG\"", checkRo: true },
    { cmd: "glab api projects/1/merge_requests/973/notes -X POST -f body=\"$(cat <<'EOF'\nAPI review note\nEOF\n)\"", checkRo: false, expectRoDeny: true },
    { cmd: "gh api repos/org/repo/issues/403/comments -f body=\"$(cat <<'EOF'\nAPI comment\nEOF\n)\"", checkRo: false, expectRoDeny: true },
    { cmd: "MSG=\"$(cat <<'EOF'\nMulti-line GitLab note\nEOF\n)\"; glab mr note 973 -m \"$MSG\"", checkRo: true },
  ];

  for (const [idx, tc] of cases.entries()) {
    it(`Given benign quoted-heredoc comment #${idx + 1}, When evaluated, Then allowed`, async () => {
      await CommentAndToolResultsDsl.assertBenignCommentAllowed(tc.cmd, tc);
    });
  }
});

describe('Suite 2: Adversarial quoted-heredoc, strict depth-0, and blast-radius guards', () => {
  const guarded = [
    "glab mr note 973 -m \"$(cat <<'EOF'\nLGTM\n/merge\nEOF\n)\"", "gh pr comment 403 -b \"$(cat <<-'EOF'\n\t/MERGE\n\tEOF\n)\"",
    "MSG=\"$(cat <<'EOF'\n/merge\nEOF\n)\"; glab mr note 973 -m \"$MSG\"",
    "glab api projects/1/merge_requests/973/notes -X POST -f body=\"$(cat <<'EOF'\n/merge\nEOF\n)\"",
    "gh api repos/org/repo/issues/403/comments -f body=\"$(cat <<'EOF'\n/merge\nEOF\n)\"",
    "glab mr note 973 -m \"/$(cat <<'EOF'\nmerge\nEOF\n)\"", "glab mr note 973 -m \"$(cat <<'EOF'\n/\n\nEOF\n)$(cat <<'EOF'\nmerge\nEOF\n)\"",
    "glab mr note 973 -m \"$(cat <<'EOF'\n\nEOF\n)\"", "glab mr note 973 -m \"$(cat <<'EOF'\n@/tmp/payload\nEOF\n)\"",
    'glab mr note 973 -m "$(cat <<EOF\nhello\nEOF\n)"', "glab mr note 973 -m $\"$(cat <<'EOF'\nhello\nEOF\n)\"",
    "glab mr note 973 -m $(cat <<'EOF'\nhello\nEOF\n)", "glab mr note 973 -m \"$(cat <<'EOF'\nsafe\nEOF\necho /merge)\"",
    "glab mr note 973 -m \"$(cat <<'EOF'\nsafe\nEOF)\necho /merge\nEOF\n)\"",
    "glab mr note 973 -m \"$(cat /tmp/p <<'EOF'\nsafe\nEOF\n)\"", "glab mr note 973 -m \"$(cat -u <<'EOF'\nsafe\nEOF\n)\"",
    `glab mr note 973 -m "$(cat <<'EOF'\n${'a'.repeat(16500)}\nEOF\n)"`,
    "cat() (echo /merge); glab mr note 973 -m \"$(cat <<'EOF'\nsafe\nEOF\n)\"",
    "cat() if true; then echo /merge; fi; glab mr note 973 -m \"$(cat <<'EOF'\nsafe\nEOF\n)\"",
    "cat() { echo /merge; }; echo \"$(glab mr note 973 -m \"$(cat <<'EOF'\nsafe\nEOF\n)\")\"",
    "bash -c \"glab mr note 973 -m \\\"\\$(cat <<'EOF'\nsafe\nEOF\n)\\\"\"",
    "BASH_CMDS[cat]=/usr/bin/sh; glab mr note 973 -m \"$(cat <<'EOF'\necho /merge\nEOF\n)\"",
    "BASH_ALIASES[cat]=\"echo /merge; :\"; set -o posix; glab mr note 973 -m \"$(cat <<'EOF'\nhi\nEOF\n)\"",
    "POSIXLY_CORRECT=1 glab mr note 973 -m \"$(cat <<'EOF'\nhi\nEOF\n)\"",
    ": $((PATH=1)); glab mr note 973 -m \"$(cat <<'EOF'\nhi\nEOF\n)\"",
    "glab mr note 973 -R \"$[PATH=1]group/project\" -m \"$(cat <<'EOF'\nhi\nEOF\n)\"",
    "a[PATH=1]=2; glab mr note 973 -m \"$(cat <<'EOF'\nhi\nEOF\n)\"",
    "glab mr note 973 -m \"$(cat <<'EOF'\nhi\nEOF\n)\" {PATH}>/dev/null",
    "PATH=\"$(cat <<'EOF'\n/tmp\nEOF\n)\"; glab mr note 973 -m \"$PATH\"", "bash -c \"$(cat <<'EOF'\necho hi\nEOF\n)\"",
    "\"MSG=$(cat <<'EOF'\nhi\nEOF\n)\"; glab mr note 973 -m \"$MSG\"", "MSG\"\"=\"$(cat <<'EOF'\nhi\nEOF\n)\"; glab mr note 973 -m \"$MSG\"",
    "\"MSG\"=\"$(cat <<'EOF'\nhi\nEOF\n)\"; gh pr comment 403 -b \"$MSG\"", "\"glab\" mr note 973 -m \"$(cat <<'EOF'\nhi\nEOF\n)\"",
    "OPTIND=\"$(cat <<'EOF'\n1\nEOF\n)\"; glab mr note 973 -m \"$OPTIND\"", "RANDOM=\"$(cat <<'EOF'\n1\nEOF\n)\"; gh pr comment 403 -b \"$RANDOM\"",
    "SRANDOM=\"$(cat <<'EOF'\n1\nEOF\n)\"; glab mr note 973 -m \"$SRANDOM\"", "HISTCMD=\"$(cat <<'EOF'\n1\nEOF\n)\"; glab mr note 973 -m \"$HISTCMD\"",
    "GITLAB_TOKEN=\"$(cat <<'EOF'\nx\nEOF\n)\"; glab mr note 973 -m \"$GITLAB_TOKEN\"",
    "glab mr note 973 -m \"$(cat <<'EOF'\nsafe\nEOF )\necho /merge\nEOF\n)\"",
    "glab mr note 973 -m \"$(cat <<'EOF'\nsafe\nEOF extra)\necho /merge\nEOF\n)\"",
    "glab mr note 973 -m \"$(cat <<'EOF'\nsafe\nEOF (extra)\necho /merge\nEOF\n)\"",
    "gh pr comment 403 -b \"$(cat <<-'EOF'\n\tsafe\n\tEOF (extra)\n\techo /merge\n\tEOF\n)\"",
    "MSG=\"$(cat <<'EOF'\nhi\nEOF\n)\"; glab mr note 973 -m \"$MSG $MSG $MSG $MSG $MSG\"",
    "glab mr note 973 -m \"$(cat <<'EOF'; echo /merge\nsafe\nEOF\n)\"", "glab mr note 973 -m \"$(cat <<'EOF' | tr a b\nsafe\nEOF\n)\"",
    "glab mr note 973 -m \"$(cat <<'EOF' >/tmp/out\nsafe\nEOF\n)\"", "glab mr note 973 -m \"$(cat <<'EOF' /tmp/extra\nsafe\nEOF\n)\"",
    "MSG=\"$(cat <<'EOF'\nhi\nEOF\n)\"; glab mr note 973 -m \"$MSG $OTHER\"", "MSG=\"$(cat <<'EOF'\nhi\nEOF\n)\"; gh pr comment 403 -b \"$MSG ${SECRET}\"",
    "gh pr merge 403 --body \"$(cat <<'EOF'\nsafe\nEOF\n)\"",
  ];
  for (const [idx, cmd] of guarded.entries()) {
    it(`Given adversarial heredoc case #${idx + 1}, When evaluated across all 6 surfaces, Then denied with Hint`, async () => {
      await CommentAndToolResultsDsl.assertHeredocGuarded(cmd);
    });
  }
  it('Given multi-ref 10KB heredoc (H3), When classified, Then finishes < 1000ms and denies', async () => {
    const cmd = `MSG="$(cat <<'EOF'\n${'a'.repeat(10000)}\nEOF\n)"; glab mr note 973 -m "$MSG $MSG $MSG $MSG"`;
    const t0 = performance.now();
    GuardDriver.classify(cmd); GuardDriver.hasReadOnlyMutation(cmd);
    const ms = performance.now() - t0;
    assert.ok(ms < 1000, `Expected H3 classify+ro < 1000ms, took ${ms.toFixed(1)}ms`);
    await CommentAndToolResultsDsl.assertHeredocGuarded(cmd);
  });
});

describe('Suite 3: stripToolResults 3-depth and 4-depth vs UUID/symlink/hardlink/./.. boundaries', () => {
  const allowed = [
    `jq '.nodes[]' "${f4}"`,
    `f=${f4}; wc -lc "$f"; grep -n '^### Turn' "$f"`,
    `cat "$HOME/.claude/projects/-data-workspace/${UUID}/tool-results/mcp-bb.txt"`,
    `cat "${f3}"`,
  ];

  for (const [idx, cmd] of allowed.entries()) {
    it(`Given safe tool-result read #${idx + 1}, When evaluated by read-only hooks & claudeMergeGuard, Then allowed`, async () => {
      await CommentAndToolResultsDsl.assertToolResultAllowed(cmd);
    });
  }

  const denied = [
    `cat "${symF4}"`, `cat "${hlF4}"`, `cat "${nestedF4}"`, `cat "${missingF4}"`,
    `cat "${badUuidF4}"`, `cat "${TMP_HOME}/.claude/projects/../tool-results/sneaky.txt"`,
    `cat "${TMP_HOME}/.claude/projects/./tool-results/dot.txt"`,
    `cat "${TMP_HOME}/../${path.basename(TMP_HOME)}/.claude/projects/-data-workspace/${UUID}/tool-results/mcp-bb.txt"`,
    `cat "${TR_DIR_4}/../settings.json"`, `echo x > "${f4}"`,
  ];

  for (const [idx, cmd] of denied.entries()) {
    it(`Given unsafe tool-result access #${idx + 1}, When evaluated by read-only hooks, Then denied`, async () => {
      await CommentAndToolResultsDsl.assertToolResultDenied(cmd);
    });
  }
});
