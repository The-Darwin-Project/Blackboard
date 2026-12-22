// gemini-sidecar/tests/test_reviewer_shell_fp.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for evt-4bcf38e0
//    reviewer/developer shell false positives (bash/sh/zsh --version/--help, -n syntax checks,
//    bounded script execution, and read-only grep of GIT_* literals) and their adversarial
//    security boundaries across merge-guard.js, validate-mutations.sh, and validate-reviewer-bash.sh.
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: ReviewerShellFpDsl,
//    Layer 3: GuardSurfaceDriver (merge-guard.js + bash hooks), Layer 4: SUT paths.

'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');
const os = require('node:os');
const path = require('node:path');

// =============================================================================
// Layer 4: SUT Targets
// =============================================================================
const HOOK_DIR = path.resolve(__dirname, '..', 'hooks');
const MUTATIONS_HOOK = path.join(HOOK_DIR, 'validate-mutations.sh');
const REVIEWER_HOOK = path.join(HOOK_DIR, 'validate-reviewer-bash.sh');
const mg = require('../hooks/merge-guard.js');

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class GuardSurfaceDriver {
  static classify(command) {
    return mg.classify({ tool_name: 'Bash', tool_input: { command } });
  }

  static hasReadOnlyMutation(command) {
    return mg.hasReadOnlyHttpMutation(command);
  }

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
      proc.stdout.on('data', (d) => { stdout += d.toString('utf8'); });
      proc.stderr.on('data', (d) => { stderr += d.toString('utf8'); });
      proc.on('error', reject);
      proc.on('close', (code) => {
        let json = null;
        try { json = JSON.parse(stdout.trim()); } catch (_) { /* non-JSON output */ }
        resolve({ code, stdout, stderr, json });
      });
      proc.stdin.on('error', (err) => {
        if (err && err.code !== 'EPIPE' && err.code !== 'ERR_STREAM_DESTROYED') reject(err);
      });
      proc.stdin.write(JSON.stringify({ tool_name: 'Bash', tool_input: { command } }));
      proc.stdin.end();
    });
  }

  static runMutations(command, role) {
    return GuardSurfaceDriver.runHook(MUTATIONS_HOOK, command, { AGENT_ROLE: role });
  }

  static runReviewerBash(command) {
    return GuardSurfaceDriver.runHook(REVIEWER_HOOK, command);
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class ReviewerShellFpDsl {
  static async assertAllowedAcrossAllSurfaces(command) {
    const cls = GuardSurfaceDriver.classify(command);
    const ro = GuardSurfaceDriver.hasReadOnlyMutation(command);
    const [dev, sys, rev, vr] = await Promise.all([
      GuardSurfaceDriver.runMutations(command, 'developer'),
      GuardSurfaceDriver.runMutations(command, 'sysadmin'),
      GuardSurfaceDriver.runMutations(command, 'code_reviewer'),
      GuardSurfaceDriver.runReviewerBash(command),
    ]);
    assert.equal(cls.guard, false, `Expected classify().guard === false for ${command}, got ${JSON.stringify(cls)}`);
    assert.equal(ro, false, `Expected hasReadOnlyHttpMutation() === false for ${command}`);
    assert.equal(dev.json?.decision, 'allow', `Expected vm(developer) allow for ${command}, got ${dev.stdout}`);
    assert.equal(sys.json?.decision, 'allow', `Expected vm(sysadmin) allow for ${command}, got ${sys.stdout}`);
    assert.equal(rev.json?.decision, 'allow', `Expected vm(code_reviewer) allow for ${command}, got ${rev.stdout}`);
    assert.equal(vr.code, 0, `Expected validate-reviewer-bash rc=0 for ${command}, got rc=${vr.code} stderr=${vr.stderr}`);
  }

  static async assertDeniedAcrossAllSurfaces(command) {
    const cls = GuardSurfaceDriver.classify(command);
    const ro = GuardSurfaceDriver.hasReadOnlyMutation(command);
    const [dev, sys, rev, vr] = await Promise.all([
      GuardSurfaceDriver.runMutations(command, 'developer'),
      GuardSurfaceDriver.runMutations(command, 'sysadmin'),
      GuardSurfaceDriver.runMutations(command, 'code_reviewer'),
      GuardSurfaceDriver.runReviewerBash(command),
    ]);
    assert.equal(cls.guard, true, `Expected classify().guard === true for ${command}, got ${JSON.stringify(cls)}`);
    assert.equal(ro, true, `Expected hasReadOnlyHttpMutation() === true for ${command}`);
    assert.equal(dev.json?.decision, 'deny', `Expected vm(developer) deny for ${command}, got ${dev.stdout}`);
    assert.equal(sys.json?.decision, 'deny', `Expected vm(sysadmin) deny for ${command}, got ${sys.stdout}`);
    assert.equal(rev.json?.decision, 'deny', `Expected vm(code_reviewer) deny for ${command}, got ${rev.stdout}`);
    assert.equal(vr.code, 2, `Expected validate-reviewer-bash rc=2 for ${command}, got rc=${vr.code} stdout=${vr.stdout}`);
  }

  static async assertDeniedOnReadOnlyHooks(command) {
    const [rev, vr] = await Promise.all([
      GuardSurfaceDriver.runMutations(command, 'code_reviewer'),
      GuardSurfaceDriver.runReviewerBash(command),
    ]);
    assert.equal(rev.json?.decision, 'deny', `Expected vm(code_reviewer) deny for ${command}, got ${rev.stdout}`);
    assert.equal(vr.code, 2, `Expected validate-reviewer-bash rc=2 for ${command}, got rc=${vr.code} stdout=${vr.stdout}`);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (evt-4bcf38e0)
// =============================================================================
describe('evt-4bcf38e0 keep-greens: benign shell inspection, syntax checks, and grep literals', () => {
  const keepGreens = [
    'which yq ruby node python3 shellcheck jq curl; bash --version | head -1',
    'command -v yq jq python3 shellcheck; bash --version | head -1',
    'bash --help | head -5',
    'sh --version',
    'zsh --version',
    'for f in tests/*.sh; do bash -n "$f"; done',
    'for f in a.sh b.sh; do sh -n -- "$f"; done',
    'for t in test_update_bundle_datadog_pin test_update_bundle_hydration test_update_bundle_image_routing; do bash tests/$t.sh > /tmp/$t.59.log 2>&1; done',
    'S=tests/run.sh; bash "$S"',
    "grep -n \"optional: true\\|GIT_CONFIG_GLOBAL\\|cat <<'EOF'\\|chmod 700\" pipelines/update-bundle.yaml",
    'grep -n "GIT_ASKPASS\\|SSH_ASKPASS\\|GIT_SSH_COMMAND" pipelines/update-bundle.yaml',
    'printf "see GIT_ASKPASS\\n"',
    'export FOO="$BAR"',
    'grep -n "export\\|env\\|for\\|GIT_CONFIG_GLOBAL" pipelines/update-bundle.yaml',
    'env FOO=bar true',
    'read -r line <<< "$data"',
    'env FOO="$BAR" git status',
  ];

  for (const cmd of keepGreens) {
    it(`Given benign ${cmd}, When evaluated across all 3 surfaces, Then allowed`, async () => {
      await ReviewerShellFpDsl.assertAllowedAcrossAllSurfaces(cmd);
    });
  }
});

describe('evt-4bcf38e0 adversarial guards: shell exec bypasses and GIT_* env mutations stay blocked', () => {
  const guardedAllSurfaces = [
    'echo "git merge main" | bash --version',
    'bash --version -c "git merge main"',
    'bash -c "git merge main" --version',
    'bash -n +n -c "git merge main"',
    'bash -n -o posix "$f"',
    'bash -n $UNQUOTED_SPLIT',
    'bash -n /dev/stdin',
    'for f in *.sh; do bash "$f"; done',
    'S="-c"; bash $S "git merge main"',
    'S="a.sh -c"; bash $S',
    'S="/dev/stdin"; bash "$S"',
    'bash "$UNSET_SCRIPT"',
    'GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=alias.m GIT_CONFIG_VALUE_0=merge git m x',
    'env GIT_CONFIG_GLOBAL=/tmp/evil git status',
    'export GIT_CONFIG_GLOBAL=/tmp/evil',
    'GIT_CONFIG_COUNT=1; export GIT_CONFIG_COUNT',
    'f=x.sh bash $f -c "git merge main"',
    'env f=x.sh bash $f -c "git merge main"',
    'f=x.sh true; bash $f -c "git merge main"',
    'for f in x.sh; do :; done; unset f; bash $f -c "git merge main"',
    'bash $f -c "git merge main"; f=x.sh',
    '(f=x.sh); bash $f -c "git merge main"',
    'false && f=x.sh; bash $f -c "git merge main"',
    't=foo; unset t; bash /dev/$t/stdin',
    'bash -n -i "$f"',
    'bash -ni "$f"',
    'a=x; unset a; bash "$a-c" "git merge main"',
    'a=x; unset -v a; bash "$a-c" "git merge main"',
    'a=x; unset a; a+=-c; bash "$a" "git merge main"',
    'a=(x); a=(); a+=-c; bash "$a" "git merge main"',
    'a=x bash "$a-c" "git merge main"',
    'a=x bash "$a" "git merge main"',
    'a=x true; bash "$a-c" "git merge main"',
    'a=x; g(){ local a; bash "$a-c" "git merge main"; }; g',
    'a=x; g(){ declare -n a=zz; bash "$a" "git merge main"; }; g',
    'a=x; bash -c \'bash "$a-c" "git merge main"\'',
    'a=x; bash -c \'bash "$a" "git merge main"\'',
    'a=x; trap "unset a" DEBUG; bash "$a" "git merge main"',
    '_=x; echo -c; bash "$_" "git merge main"',
    'f=-i; bash -n "$f"',
    'a=tests/run.sh; declare -n r=a; r=-c; bash "$a" "git merge main"',
    'a=tests/run.sh; declare -n r; r=a; r=-c; bash "$a" "git merge main"',
    'r=a; a=tests/run.sh; declare -n r; r=-c; bash "$a" "git merge main"',
    'a=tests/run.sh; trap "declare -n r=a; r=-c" DEBUG; bash "$a" "git merge main"',
    'a=tests/run.sh; eval "a=-c"; bash "$a" "git merge main"',
    'a=tests/run.sh; source ./env.sh; bash "$a" "git merge main"',
  ];

  for (const cmd of guardedAllSurfaces) {
    it(`Given adversarial ${cmd}, When evaluated across all 3 surfaces, Then denied`, async () => {
      await ReviewerShellFpDsl.assertDeniedAcrossAllSurfaces(cmd);
    });
  }

  const guardedReadOnlyHooks = [
    'unset GIT_CONFIG_NOSYSTEM',
    'printf -v GIT_ASKPASS "%s" /tmp/evil',
    ': "${GIT_ASKPASS:=/tmp/evil}"',
    'r=GIT_ASKPASS; printf -v "$r" /tmp/evil; export "$r"',
    'select GIT_ASKPASS in /tmp/evil; do break; done',
    '(( GIT_CONFIG_COUNT = 1 ))',
    'printf -vGIT_ASKPASS /tmp/evil',
    'n=GIT_CONFIG_GLOBAL; env "$n=/tmp/gc" git status',
    'n=GIT_ASKPASS; read $n <<< /tmp/evil',
    'a=GIT_; b=ASKPASS; read "${a}${b}" <<< /tmp/evil',
    'mapfile -t "$n" <<< /tmp/evil',
    'for GIT_ASKPASS in /tmp/evil; do break; done',
    '(( GIT_CONFIG_COUNT++ ))',
    'let "GIT_CONFIG_COUNT++"',
    'n=GIT_ASKPASS; declare -n r=$n; r=/tmp/evil; export r',
    'n=GIT_ASKPASS; : "${!n:=/tmp/evil}"',
    'builtin printf -v "$r" /tmp/evil',
    'a=GIT_; b=ASKPASS; env "${a}${b}=/tmp/evil" git status',
    'a=GIT_; b=ASKPASS; declare -n r="${a}${b}"; r=/tmp/evil; export r',
    'a=GIT_; b=ASKPASS; read -p ">" "${a}${b}" <<< /tmp/evil',
    'a=GIT_; b=ASKPASS; let "${a}${b}=1"',
    'r=$(echo GIT_ASKPASS); export -- "$r=/x"',
    'export FOO=1 "$r=/x"',
    'declare -x FOO=1 "$r=/x"',
    'env FOO=1 "$r=/x" git status',
    'env -- "$r=/x" git status',
    'env -u PATH "$r=/x" git status',
    'builtin export FOO=1 "$r=/x"',
    'echo GIT_ASKPASS | xargs -I{} env {}=/tmp/x git status',
    'printf "%s\\n" GIT_ASKPASS | while read -r k; do export -- "$k=/tmp/x"; done',
    'r=GIT_ASKPASS; export -- "$r"',
    'echo GIT_ASKPASS | xargs -I% env %=x git status',
    'echo GIT_ASKPASS | xargs -IK env K=x git status',
    'export FOO=1 -- "$r"',
    'a=GIT_; b=ASKPASS; declare -x FOO=1 "${a}${b}"',
  ];

  for (const cmd of guardedReadOnlyHooks) {
    it(`Given read-only env mutation ${cmd}, When evaluated by read-only hooks, Then denied`, async () => {
      await ReviewerShellFpDsl.assertDeniedOnReadOnlyHooks(cmd);
    });
  }

  it('Given benign echo hi (S2-F3 perf guard), When evaluated by read-only hooks, Then allows in < 1500ms each', async () => {
    const t0 = Date.now();
    const rev = await GuardSurfaceDriver.runMutations('echo hi', 'code_reviewer');
    const revMs = Date.now() - t0;
    const t1 = Date.now();
    const vr = await GuardSurfaceDriver.runReviewerBash('echo hi');
    const vrMs = Date.now() - t1;
    assert.equal(rev.json?.decision, 'allow', `Expected vm(code_reviewer) allow, got ${rev.stdout}`);
    assert.equal(vr.code, 0, `Expected validate-reviewer-bash rc=0, got rc=${vr.code} stderr=${vr.stderr}`);
    assert.ok(revMs < 1500, `Expected vm(code_reviewer) echo hi < 1500ms, took ${revMs}ms`);
    assert.ok(vrMs < 1500, `Expected validate-reviewer-bash echo hi < 1500ms, took ${vrMs}ms`);
  });
});
