// gemini-sidecar/tests/test_reviewer_shell_fp.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for evt-4bcf38e0
//    and PR #403 Round 6 (Option 1 KISS simplification): drops dynamic $var script-resolver,
//    hardens denial reasons, keeps literal bash -n / --version / --help / pure read-only GIT_*
//    allowlist, and isolates extractShellWrapperPayload + read-only sink mutant killers.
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
    assert.match(dev.json?.reason || '', /Merge REFUSED|Blocked:/, `Unexpected vm(developer) reason for ${command}: ${dev.stdout}`);
    assert.equal(sys.json?.decision, 'deny', `Expected vm(sysadmin) deny for ${command}, got ${sys.stdout}`);
    assert.match(sys.json?.reason || '', /Merge REFUSED|Blocked:/, `Unexpected vm(sysadmin) reason for ${command}: ${sys.stdout}`);
    assert.equal(rev.json?.decision, 'deny', `Expected vm(code_reviewer) deny for ${command}, got ${rev.stdout}`);
    assert.match(rev.json?.reason || '', /\S+/, `Expected non-empty vm(code_reviewer) reason for ${command}: ${rev.stdout}`);
    assert.equal(vr.code, 2, `Expected validate-reviewer-bash rc=2 for ${command}, got rc=${vr.code} stdout=${vr.stdout}`);
    assert.match(vr.stderr, /Blocked:/, `Unexpected validate-reviewer-bash stderr for ${command}: ${vr.stderr}`);
  }

  static async assertDeniedOnReadOnlyHooks(command) {
    const [rev, vr] = await Promise.all([
      GuardSurfaceDriver.runMutations(command, 'code_reviewer'),
      GuardSurfaceDriver.runReviewerBash(command),
    ]);
    assert.equal(rev.json?.decision, 'deny', `Expected vm(code_reviewer) deny for ${command}, got ${rev.stdout}`);
    assert.match(rev.json?.reason || '', /Blocked:|not on the read-only allowlist|read-only/i, `Unexpected vm(code_reviewer) reason for ${command}: ${rev.stdout}`);
    assert.equal(vr.code, 2, `Expected validate-reviewer-bash rc=2 for ${command}, got rc=${vr.code} stdout=${vr.stdout}`);
    assert.match(vr.stderr, /Blocked:/, `Unexpected validate-reviewer-bash stderr for ${command}: ${vr.stderr}`);
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (PR #403 Round 6 Option 1 KISS)
// =============================================================================
describe('PR #403 Round 6 keep-greens: benign shell inspection, literal -n, and reads', () => {
  const keepGreens = [
    'which yq ruby node python3 shellcheck jq curl; bash --version | head -1',
    'command -v yq jq python3 shellcheck; bash --version | head -1',
    'bash --help | head -5', 'sh --version', 'zsh --version',
    'for f in a.sh b.sh; do sh -n -- "$f"; done', 'sh -n -- "$UNSET_FILE"', 'bash -n a.sh b.sh',
    'bash -n script.sh < /dev/null', 'bash -euo pipefail -n script.sh',
    'echo x | bash -n script.sh', 'bash -n -o pipefail script.sh',
    "grep -n \"optional: true\\|GIT_CONFIG_GLOBAL\\|cat <<'EOF'\\|chmod 700\" pipelines/update-bundle.yaml",
    'grep -n "GIT_ASKPASS\\|SSH_ASKPASS\\|GIT_SSH_COMMAND" pipelines/update-bundle.yaml',
    'grep -n "export\\|env\\|for\\|GIT_CONFIG_GLOBAL" pipelines/update-bundle.yaml',
    'rg -n "GIT_CONFIG_GLOBAL" src/ | head -20', 'grep -rn "GIT_ASKPASS" src/ 2>/dev/null | wc -l',
    'printf "see GIT_ASKPASS\\n"', 'printf "100%%n GIT_ASKPASS\\n"',
    'export FOO="$BAR"', 'export "FOO=$BAR"', 'env FOO=bar true', 'env FOO="$BAR" git status',
    'read -r line <<< "$data"', 'read -r -p "$prompt" ans', 'read -u "$fd" line',
    'grep -n export "$f"', 'export MSG="hello $USER"', 'ls /usr/local/bin "$x"',
    'echo "Local path: $HOME"', 'grep -rn "declare" "$dir"',
    '[ "$env" != "prod" ]', '[[ $env != prod ]]',
    'for ((i=$start; i<=10; i++)); do echo $i; done', '(( rc == $x && y == 2 ))', '(( i++ ))',
    'ls | xargs grep -l env', 'git ls-files | xargs grep -n "env"',
    'declare -p "$v"', 'unset "arr[0]"', 'let "x=i*2"', 'read -a arr <<< "a b"', 'getopts "ab:" opt',
    'cat src/git_config.py', 'git diff -- src/git_config.py', 'ls lib/git_config/', 'env | grep GIT_CONFIG',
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

describe('PR #403 Round 6 adversarial guards: mutant killers, dynamic scripts, and GIT_* sinks', () => {
  const guardedAllSurfaces = [
    'echo "git merge main" | bash --version', 'xargs -a a.txt -I--version bash --version',
    'xargs -I --help sh --help', 'bash --version -c "git merge main"', 'bash -c "git merge main" --version',
    'for f in tests/*.sh; do bash -n "$f"; done', 'sh -n -i -- "$f"', 'sh -n -o posix -- "$f"',
    'bash --debugger -n -- "$f"', 'bash -n +n -- "$f"', 'echo "git merge main" | bash -n -- "$f"',
    'xargs -I{} bash -n -- "$f"', 'csh -n -- "$f"', 'bash -n -- "$f" extra.sh',
    'bash -n -- $UNQUOTED_SPLIT', 'bash -n -- "$@"', 'bash -n /dev/stdin', 'bash -n -',
    'S=tests/run.sh; bash "$S"', 'for t in a b; do bash tests/$t.sh; done', 'bash "$UNSET_SCRIPT"',
    'a=-c bash -c \'"a=x.sh"; bash "$a" "git push origin main"\'',
    'env a=-c bash -c \'a""=x.sh; bash "$a" "git merge main"\'',
    'a=-; ac=x.sh; bash "$a"c "git merge main"',
    'SHELL=-c rbash -c \'SHELL=x.sh; bash "$SHELL" "git push origin main"\'',
    'GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=alias.m GIT_CONFIG_VALUE_0=merge git m x',
    'GIT_CONFIG=/tmp/evil git status',
  ];

  for (const cmd of guardedAllSurfaces) {
    it(`Given adversarial ${cmd}, When evaluated across all 5 surfaces, Then denied`, async () => {
      await ReviewerShellFpDsl.assertDeniedAcrossAllSurfaces(cmd);
    });
  }

  const guardedReadOnlyHooks = [
    'env GIT_CONFIG_GLOBAL=/tmp/evil git status', 'export GIT_CONFIG_GLOBAL=/tmp/evil', 'GIT_CONFIG_COUNT=1; export GIT_CONFIG_COUNT',
    'unset GIT_CONFIG_NOSYSTEM', 'printf -v GIT_ASKPASS "%s" /tmp/evil', 'printf -vGIT_ASKPASS /tmp/evil',
    'r=GIT_ASKPASS; builtin printf -v "$r" /tmp/evil', ': "${GIT_ASKPASS:=/tmp/evil}"',
    'n=GIT_ASKPASS; : "${!n:=/tmp/evil}"', 'set -- GIT_ASKPASS; : "${!1:=/tmp/evil}"',
    'select GIT_ASKPASS in /tmp/evil; do break; done', 'for GIT_ASKPASS in /tmp/evil; do break; done',
    '(( GIT_CONFIG_COUNT = 1 ))', '(( GIT_CONFIG_COUNT++ ))', 'let "GIT_CONFIG_COUNT++"',
    'n=GIT_CONFIG_GLOBAL; env "$n=/tmp/gc" git status', 'n=GIT_ASKPASS; read $n <<< /tmp/evil',
    'n=GIT_ASKPASS; declare -n r=$n; r=/tmp/evil; export r',
    'echo GIT_ASKPASS | xargs -I{} env {}=/tmp/x git status', 'echo GIT_ASKPASS | xargs -I% env %=x git status', 'echo GIT_ASKPASS | xargs -IK env K=x git status',
    'node -e \'process.env["GIT_SSH_COMMAND"]="/tmp/x"\'', 'python3 -c \'import os; os.environ["GIT_ASKPASS"]="/tmp/x"\'',
    'perl -e \'$ENV{GIT_ASKPASS}="/tmp/x"\'', 'python3 -c \'import os; os.putenv("GIT_ASKPASS","/tmp/x")\'',
    'r=$(echo GIT_EXTERNAL_DIFF); export "$r=p.sh" command -v; git diff', 'unset GIT_CONFIG_NOSYSTEM command -v',
    'set -a; function f { read GIT_EXTERNAL_DIFF <<< p.sh; }; f; git diff',
    "set -a; trap 'printf -v GIT_SSH_COMMAND %s p.sh' DEBUG; git status",
    'n=GIT_SSH_COMMAND; : <<E\nx ${!n:=p.sh}\nE', "n=GIT_SSH_COMMAND; PS4='${!n:=p.sh}+ '; set -x",
    "n=GIT_SSH_COMMAND; compgen -W '${!n:=p.sh}'",
    'python3 -c \'import os; os.environ.update({"GIT_ASKPASS": "/tmp/x"})\'',
    'node -e \'Object.assign(process.env, {GIT_SSH_COMMAND: "/tmp/x"})\'',
    'ruby -e \'ENV.store("GIT_ASKPASS", "/tmp/x")\'',
    'env -u GIT_CONFIG_NOSYSTEM git status', 'printf -v out "GIT_ASKPASS"',
    'rg --pre ./evil.sh GIT_ASKPASS .', 'echo "GIT_ASKPASS" > /tmp/out', 'echo "${GIT_ASKPASS:=/tmp/x}"',
    'echo GIT_ASKPASS | sort --compress-program=sh', 'echo GIT_ASKPASS | sort -o /tmp/evil', 'echo GIT_ASKPASS | uniq - /tmp/evil',
    'grep -f /tmp/pats GIT_ASKPASS .', 'grep --file=/tmp/pats GIT_ASKPASS .', 'grep -e -- -f /tmp/pats GIT_ASKPASS .',
    'rg -e -- --pre ./evil.sh GIT_ASKPASS .', 'rg --hostname-bin=sh GIT_ASKPASS .', 'rg $Z--pre=./evil.sh GIT_ASKPASS .',
    'printf $Z-v GIT_PAGER ./x.sh', 'grep -n "GIT_ASKPASS" "$dir"',
    'printf "abc%n" GIT_ASKPASS', 'printf "abc%ln" GIT_ASKPASS', "printf \"%'n\" GIT_ASKPASS",
    'echo GIT_ASKPASS | tail -f', 'echo GIT_ASKPASS | cut -f1 /tmp/evil',
  ];

  for (const cmd of guardedReadOnlyHooks) {
    it(`Given read-only env mutation ${cmd}, When evaluated by read-only hooks, Then denied`, async () => {
      await ReviewerShellFpDsl.assertDeniedOnReadOnlyHooks(cmd);
    });
  }
});
