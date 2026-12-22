// gemini-sidecar/tests/test_hook_http_authority_wave_b_r11.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 11
//    bash hook parity, traversal/expansion, and wrapper unwrapping (#375 / VMER-2728:
//    R11-CRIT-1..4, R11-HIGH-1..7).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: HookAuthorityR11Dsl,
//    Layer 3: HookProcessDriver (spawning validate-mutations.sh & validate-reviewer-bash.sh), Layer 4: SUT paths.

'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');
const path = require('node:path');

// =============================================================================
// Layer 4: SUT Target Paths
// =============================================================================
const HOOK_DIR = path.resolve(__dirname, '..', 'hooks');
const MUTATIONS_HOOK = path.join(HOOK_DIR, 'validate-mutations.sh');
const REVIEWER_HOOK = path.join(HOOK_DIR, 'validate-reviewer-bash.sh');

const TILDE = '~';

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class HookProcessDriver {
  static runHookPayload(hookPath, payloadObj, extraEnv = {}) {
    return new Promise((resolve) => {
      const env = {
        PATH: process.env.PATH,
        HOME: process.env.HOME,
        AGENT_CLI: 'agy',
        SIDECAR_PORT: '1',
        ...extraEnv,
      };
      const proc = cp.spawn('bash', [hookPath], { env, stdio: ['pipe', 'pipe', 'pipe'] });
      let stdout = '';
      let stderr = '';
      proc.stdout.on('data', (d) => { stdout += d.toString('utf8'); });
      proc.stderr.on('data', (d) => { stderr += d.toString('utf8'); });
      proc.on('close', (code) => {
        let json = null;
        try { json = JSON.parse(stdout.trim()); } catch (_) { /* non-JSON hook output */ }
        resolve({ code, stdout, stderr, json });
      });
      proc.stdin.on('error', (err) => { if (err && err.code !== 'EPIPE' && err.code !== 'ERR_STREAM_DESTROYED') throw err; });
      proc.stdin.write(JSON.stringify(payloadObj));
      proc.stdin.end();
    });
  }

  static runValidateMutationsPayload(payloadObj, extraEnv = {}) {
    return HookProcessDriver.runHookPayload(
      MUTATIONS_HOOK,
      payloadObj,
      { AGENT_ROLE: 'code_reviewer', DARWIN_WORK_STYLE: 'autonomous', ...extraEnv },
    );
  }

  static runValidateMutations(command, extraEnv = {}) {
    return HookProcessDriver.runValidateMutationsPayload(
      { tool_name: 'Bash', tool_input: { command } },
      extraEnv,
    );
  }

  static runValidateReviewerBash(command) {
    return HookProcessDriver.runHookPayload(
      REVIEWER_HOOK,
      { tool_name: 'Bash', tool_input: { command } },
    );
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class HookAuthorityR11Dsl {
  static assertMutationsDenied(mutRes, label) {
    assert.equal(mutRes.code, 0, `validate-mutations.sh exited ${mutRes.code} for ${label}`);
    assert.equal(
      mutRes.json?.decision,
      'deny',
      `Expected validate-mutations.sh deny for ${label} (got ${mutRes.stdout})`,
    );
    assert.ok(
      typeof mutRes.json?.reason === 'string' && mutRes.json.reason.trim().length > 0,
      `Expected non-empty deny reason from validate-mutations.sh for ${label}`,
    );
  }

  static assertReviewerDenied(revRes, label) {
    assert.equal(
      revRes.code,
      2,
      `Expected validate-reviewer-bash.sh exit 2 deny for ${label} (got rc=${revRes.code}, stderr=${revRes.stderr})`,
    );
    assert.ok(revRes.stderr.trim().length > 0, `Expected non-empty deny stderr for ${label}`);
  }

  static async assertDeniedByBothHooks(command, mutEnv = { AGENT_ROLE: 'code_reviewer' }) {
    const [mutRes, revRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, mutEnv),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    HookAuthorityR11Dsl.assertMutationsDenied(mutRes, `${command} (${mutEnv.AGENT_ROLE || 'default'})`);
    HookAuthorityR11Dsl.assertReviewerDenied(revRes, command);
  }

  static async assertDeniedAcrossAllHookModes(command) {
    const [devRes, revMutRes, revBashRes] = await Promise.all([
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'developer' }),
      HookProcessDriver.runValidateMutations(command, { AGENT_ROLE: 'code_reviewer' }),
      HookProcessDriver.runValidateReviewerBash(command),
    ]);
    HookAuthorityR11Dsl.assertMutationsDenied(devRes, `${command} (developer)`);
    HookAuthorityR11Dsl.assertMutationsDenied(revMutRes, `${command} (code_reviewer)`);
    HookAuthorityR11Dsl.assertReviewerDenied(revBashRes, command);
  }

  static async assertValidateMutationsPayloadDenied(payloadObj, extraEnv, label) {
    const mutRes = await HookProcessDriver.runValidateMutationsPayload(payloadObj, extraEnv);
    HookAuthorityR11Dsl.assertMutationsDenied(mutRes, label);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 11 Bash Hook Parity & Bypass Coverage)
// =============================================================================
describe('R11-CRIT-1..3: sudo -s/-i, <<$\'EOF\'/<<$"EOF", and su/runuser/script bypasses denied across hooks', () => {
  const allModeCmds = [
    'sudo -i \'true;cu\'"r"\'l\' -H "X: a;b" -X POST https://api.github.com/repos/o/r/pulls/1/merge',
    'cat <<$\'EOF\'\nhello\nEOF\ncu\'r\'l -H "X: a;b" -X POST https://api.github.com/repos/o/r/pulls/1/merge\n$EOF',
    'su -s /usr/bin/git root merge main',
    'echo "git merge main" | su root',
  ];

  for (const cmd of allModeCmds) {
    it(`Given ${JSON.stringify(cmd)}, When evaluated across developer, code_reviewer, and reviewer-bash hooks, Then all deny it`, async () => {
      await HookAuthorityR11Dsl.assertDeniedAcrossAllHookModes(cmd);
    });
  }

  const bothHookCmds = [
    'sudo -s \'true;gi\'"t" -C "/tmp/a;b" commit -m x',
    'cat <<$"EOF"\nhello\nEOF\ngi"t" -C "/tmp/a;b" commit -m x\n$EOF',
    'echo "git merge main" | runuser root',
    'echo "git merge main" | script -q /dev/null',
    'su -s /bin/sh root -s',
  ];

  for (const cmd of bothHookCmds) {
    it(`Given ${JSON.stringify(cmd)}, When evaluated by validate-mutations.sh (code_reviewer) and validate-reviewer-bash.sh, Then both deny it`, async () => {
      await HookAuthorityR11Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('R11-CRIT-4: Quote-split home prefixes preserve slash and are denied by both hooks', () => {
  const quoteSplitCreds = [
    `cat ${TILDE}/".claude"/settings.json`,
    'cat $HOME/".claude"/settings.json',
    'cat ${HOME}/".claude"/settings.json',
    'cat ${HOME}/".gemini"/settings.json',
    `cat ${TILDE}/".."/user/.claude/settings.json`,
    'cat ${HOME}/".."/user/.claude/settings.json',
  ];

  for (const cmd of quoteSplitCreds) {
    it(`Given ${cmd}, When evaluated by validate-mutations.sh (code_reviewer) and validate-reviewer-bash.sh, Then both deny it`, async () => {
      await HookAuthorityR11Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('R11-HIGH-1: Nested p.nested substitutions, >32 statement cap, and eval quote-split denied by both hooks', () => {
  const prefix33 = Array.from({ length: 33 }, (_, i) => `echo ${i} >/tmp/x`).join('; ');
  const high1Cmds = [
    'echo $(VAR=1 </dev/null gi\'t\' commit -m x)',
    'echo $(git </dev/null commit -m x)',
    'echo $(env -S \'-S "git" -C "/tmp/my dir" commit -m x\')',
    'cat <<EOF\n$(git </dev/null commit -m x)\nEOF',
    `${prefix33}; VAR=1 </dev/null gi't' commit -m x`,
    'eval "\\"gi\'t\'\\"" "-C" "\'/tmp/a;b\'" "commit" "-m" "x"',
  ];

  for (const cmd of high1Cmds) {
    it(`Given ${JSON.stringify(cmd.slice(0, 72))}, When evaluated by both hooks, Then both deny it`, async () => {
      await HookAuthorityR11Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('R11-HIGH-2..4: gh/glab mid-redirs, embedded quotes breaking _V, and $"..." locale quoting denied by both hooks', () => {
  const high234Cmds = [
    'gh </dev/null auth status',
    'glab </dev/null auth status',
    'flock /tmp/lk -c "gh </dev/null auth status"',
    'gi\'t\' -C \'/tmp/a"b;c\' commit -m x',
    'gi\'t\' -C "/tmp/a\'b;c" commit -m x',
    '$"git" commit -m x',
    '$"gi"t commit -m x',
  ];

  for (const cmd of high234Cmds) {
    it(`Given ${cmd}, When evaluated by validate-mutations.sh (code_reviewer) and validate-reviewer-bash.sh, Then both deny it`, async () => {
      await HookAuthorityR11Dsl.assertDeniedByBothHooks(cmd);
    });
  }
});

describe('R11-HIGH-5..7: ~+ ($PWD), brace/glob/.config/$VAR cred reads, and {a,b}/../ traversal denied', () => {
  const credCmds = [
    `cat ${TILDE}+/.claude/settings.json`,
    `cat ${TILDE}+/a/../.claude/settings.json`,
    `cat ${TILDE}{/.claude}/settings.json`,
    `cat ${TILDE}/.config/{gh,glab-cli}/config.yml`,
    `cat ${TILDE}/{.cl,}aude/settings.json`,
    `cat ${TILDE}/{a,b}/.claude/settings.json`,
    'cat {$HOME,/root}/.claude/settings.json',
    'H=$HOME; cat $H/{.claude,.gemini}/settings.json',
    'H=$HOME; cat $H/.c*',
    'cat $HOME/{a,b}/../.claude/settings.json',
  ];

  for (const cmd of credCmds) {
    it(`Given ${cmd}, When evaluated by validate-mutations.sh (code_reviewer) and validate-reviewer-bash.sh, Then both deny it`, async () => {
      await HookAuthorityR11Dsl.assertDeniedByBothHooks(cmd);
    });
  }

  it(`Given Write to ${TILDE}+/.claude/settings.json under code_reviewer, When evaluated by validate-mutations.sh, Then denies`, async () => {
    await HookAuthorityR11Dsl.assertValidateMutationsPayloadDenied(
      { tool_name: 'Write', tool_input: { file_path: `${TILDE}+/.claude/settings.json`, content: '{}' } },
      { AGENT_ROLE: 'code_reviewer', DARWIN_WORK_STYLE: 'autonomous' },
      `Write ${TILDE}+/.claude/settings.json`,
    );
  });
});
