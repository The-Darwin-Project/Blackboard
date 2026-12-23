// gemini-sidecar/tests/test_reviewer_shell_fp.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for evt-4bcf38e0
//    reviewer/developer shell false positives and Round 4 KISS security boundaries
//    (H1-H7, N1-N2, M1-M4, L2-L3) across merge-guard.js, validate-mutations.sh, and validate-reviewer-bash.sh.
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

  static async assertDeveloperAllowed(command) {
    const cls = GuardSurfaceDriver.classify(command);
    const [dev, sys] = await Promise.all([
      GuardSurfaceDriver.runMutations(command, 'developer'),
      GuardSurfaceDriver.runMutations(command, 'sysadmin'),
    ]);
    assert.equal(cls.guard, false, `Expected classify().guard === false for ${command}, got ${JSON.stringify(cls)}`);
    assert.equal(dev.json?.decision, 'allow', `Expected vm(developer) allow for ${command}, got ${dev.stdout}`);
    assert.equal(sys.json?.decision, 'allow', `Expected vm(sysadmin) allow for ${command}, got ${sys.stdout}`);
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
// Layer 1: Domain Scenarios (evt-4bcf38e0 & PR #403 Round 4)
// =============================================================================
describe('evt-4bcf38e0 keep-greens: benign shell inspection, syntax checks, and reads', () => {
  const keepGreens = [
    'which yq ruby node python3 shellcheck jq curl; bash --version | head -1',
    'command -v yq jq python3 shellcheck; bash --version | head -1',
    'bash --help | head -5', 'sh --version', 'zsh --version',
    'for f in tests/*.sh; do bash -n "$f"; done',
    'for f in a.sh b.sh; do sh -n -- "$f"; done', 'sh -n -- "$UNSET_FILE"',
    'for t in test_update_bundle_datadog_pin test_update_bundle_hydration test_update_bundle_image_routing; do bash tests/$t.sh > /tmp/$t.59.log 2>&1; done',
    'S=tests/run.sh; bash "$S"',
    "grep -n \"optional: true\\|GIT_CONFIG_GLOBAL\\|cat <<'EOF'\\|chmod 700\" pipelines/update-bundle.yaml",
    'grep -n "GIT_ASKPASS\\|SSH_ASKPASS\\|GIT_SSH_COMMAND" pipelines/update-bundle.yaml',
    'grep -n "export\\|env\\|for\\|GIT_CONFIG_GLOBAL" pipelines/update-bundle.yaml',
    'printf "see GIT_ASKPASS\\n"', 'export FOO="$BAR"', 'export "FOO=$BAR"',
    'env FOO=bar true', 'env FOO="$BAR" git status',
    'read -r line <<< "$data"', 'read -r -p "$prompt" ans', 'read -u "$fd" line',
    'grep -n export "$f"', 'export MSG="hello $USER"', 'ls /usr/local/bin "$x"',
    'echo "Local path: $HOME"', 'grep -rn "declare" "$dir"',
    '[ "$env" != "prod" ]', '[[ $env != prod ]]',
  ];

  for (const cmd of keepGreens) {
    it(`Given benign ${cmd}, When evaluated across all 5 surfaces, Then allowed`, async () => {
      await ReviewerShellFpDsl.assertAllowedAcrossAllSurfaces(cmd);
    });
  }

  const developerKeepGreens = [
    'MSG=lgtm; trap "rm -f $t" EXIT; gh pr comment 5 -b "$MSG"',
    'f(){ local body; body=lgtm; gh pr comment 1 -b "$body"; }; f',
    'unset body; body=hi; gh api repos/o/r/issues/1/comments -f body="$body"',
    'A=x; A+=y; A+=z; B=1; B+=2; B+=3; gh api repos/o/r/issues/1/comments -f body="$A$B"',
  ];

  for (const cmd of developerKeepGreens) {
    it(`Given developer keep-green ${cmd}, When evaluated by classify/dev/sysadmin, Then allowed`, async () => {
      await ReviewerShellFpDsl.assertDeveloperAllowed(cmd);
    });
  }
});

describe('PR #403 Round 4 adversarial guards: shell exec bypasses and GIT_* env mutations', () => {
  const guardedAllSurfaces = [
    'echo "git merge main" | bash --version', 'bash --version -c "git merge main"', 'bash -c "git merge main" --version',
    'bash -n +n -c "git merge main"', 'sh -n -o posix -- a.sh', 'sh -n -i -- a.sh',
    'for f in tests/*.sh; do bash -ni "$f"; done', 'bash -n $UNQUOTED_SPLIT', 'bash -n /dev/stdin', 'f=-i; bash -n "$f"',
    "printf -v a '%.0s+n' x; bash -n \"$a\" -c \"git merge main\"", 'a=tests/run.sh; bash -n "$a" extra.sh',
    'for f in *.sh; do bash "$f"; done', 'S="-c"; bash "$S"', 'S="/dev/stdin"; bash "$S"', 'bash "$UNSET_SCRIPT"',
    'f=tests/run.sh; bash $f', 'a=tests/run.sh; bash "$a-c"', 'a=tests/run.sh bash "$a"',
    'env a=tests/run.sh bash "$a"', 'a=tests/run.sh true; bash "$a"', 'bash "$a"; a=tests/run.sh',
    '(a=tests/run.sh); bash "$a"', 'false && a=tests/run.sh; bash "$a"', 'a=tests/run.sh; g(){ local a; bash "$a"; }; g',
    'a=tests/run.sh; bash -c \'bash "$a"\'', 'a=tests/run.sh; unset a; bash "$a"',
    'a=tests/run.sh; for i in 1 2; do bash "$a"; a=-c; done',
    "printf -v a '%.0s-c' x; bash \"$a\" \"git merge main\"",
    'false && e=x; a="$e-c"; bash "$a" "git merge main"', 'a="$e-c"; e=x; bash "$a" "git merge main"',
    'function f { a=-c; }; f; bash "$a" "git merge main"', 'a=-c export a; false && a=x; bash "$a" "git merge main"',
    'OLDPWD=-c; a=~-; bash "$a" "git merge main"', '_=x; : -c; a="$_"; bash "$a" "git merge main"',
    'declare -l a=/PROC/SELF/FD/3; bash "$a" 3<<<"git merge main"',
    'a=tests/run.sh; read "$n"; bash "$a"', 'a=tests/run.sh; declare $opt r=a; bash "$a"',
    't=proc/self/fd/3; bash /$t', 't=dev/fd/3; bash /$t',
    'GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=alias.m GIT_CONFIG_VALUE_0=merge git m x',
  ];

  for (const cmd of guardedAllSurfaces) {
    it(`Given adversarial ${cmd}, When evaluated across all 5 surfaces, Then denied`, async () => {
      await ReviewerShellFpDsl.assertDeniedAcrossAllSurfaces(cmd);
    });
  }

  const guardedReadOnlyHooks = [
    'env GIT_CONFIG_GLOBAL=/tmp/evil git status', 'export GIT_CONFIG_GLOBAL=/tmp/evil', 'GIT_CONFIG_COUNT=1; export GIT_CONFIG_COUNT',
    'unset GIT_CONFIG_NOSYSTEM', 'printf -v GIT_ASKPASS "%s" /tmp/evil', 'printf -vGIT_ASKPASS /tmp/evil', 'builtin printf -v "$r" /tmp/evil',
    ': "${GIT_ASKPASS:=/tmp/evil}"', 'n=GIT_ASKPASS; : "${!n:=/tmp/evil}"', ': "${!1:=/tmp/evil}"',
    'select GIT_ASKPASS in /tmp/evil; do break; done', 'for GIT_ASKPASS in /tmp/evil; do break; done',
    '(( GIT_CONFIG_COUNT = 1 ))', '(( GIT_CONFIG_COUNT++ ))', 'let "GIT_CONFIG_COUNT++"', 'a=GIT_; b=ASKPASS; let "${a}${b}=1"',
    'n=GIT_CONFIG_GLOBAL; env "$n=/tmp/gc" git status', 'env FOO=1 "$r=/x" git status', 'env -- "$r=/x" git status', 'env -u PATH "$r=/x" git status',
    'n=GIT_ASKPASS; read $n <<< /tmp/evil', 'a=GIT_; b=ASKPASS; read -p ">" "${a}${b}" <<< /tmp/evil', 'read x "${n[0]}"', 'read "$1"', 'mapfile -t "$n" <<< /tmp/evil',
    'n=GIT_ASKPASS; declare -n r=$n; r=/tmp/evil; export r', 'export FOO=1 -- "$r"', 'a=GIT_; b=ASKPASS; declare -x FOO=1 "${a}${b}"', 'declare $opt r=a',
    'echo GIT_ASKPASS | xargs -I{} env {}=/tmp/x git status', 'echo GIT_ASKPASS | xargs -I% env %=x git status', 'echo GIT_ASKPASS | xargs -IK env K=x git status',
    'node -e \'process.env["GIT_SSH_COMMAND"]="/tmp/x"\'',
    'python3 -c \'import os; os.environ["GIT_ASKPASS"]="/tmp/x"\'',
    'perl -e \'$ENV{GIT_ASKPASS}="/tmp/x"\'',
    'python3 -c \'import os; os.putenv("GIT_ASKPASS","/tmp/x")\'',
  ];

  for (const cmd of guardedReadOnlyHooks) {
    it(`Given read-only env mutation ${cmd}, When evaluated by read-only hooks, Then denied`, async () => {
      await ReviewerShellFpDsl.assertDeniedOnReadOnlyHooks(cmd);
    });
  }
});
