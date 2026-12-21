// gemini-sidecar/tests/test_merge_guard_wave_b_r9_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only 4-Layer Farley ATDD executable specification for Wave B Round 9
//    codereview remediation (#375 / VMER-2728: R9-CRIT-1..7, R9-HIGH-1, R9-MED-2..3, R9-LOW-1,5).
// 2. [Pattern]: Layer 1: Domain Scenarios (Given/When/Then), Layer 2: Round9FixesDsl,
//    Layer 3: MergeGuardR9Driver, Layer 4: SUT (merge-guard.js & claude-guard.js).

'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const cp = require('node:child_process');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');

// =============================================================================
// Layer 4: SUT Target
// =============================================================================
const MERGE_GUARD_PATH = path.resolve(__dirname, '..', 'hooks', 'merge-guard.js');
const mg = require('../hooks/merge-guard.js');
const { claudeMergeGuard } = require('../claude-guard.js');

// =============================================================================
// Layer 3: Protocol Driver
// =============================================================================
class MergeGuardR9Driver {
  static evaluateShell(cmd) {
    return mg.shellNeedsGuard(cmd);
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

  static redact(cmd) {
    return mg.redactCmd(cmd);
  }

  static runRedactCli(args) {
    return cp.spawnSync(process.execPath, [MERGE_GUARD_PATH, '--redact', ...args], {
      encoding: 'utf8',
    });
  }

  static async runSlowAtddGreenRow5Stall() {
    let repoDir;
    let binDir;
    let server;
    const timers = [];
    const origPath = process.env.PATH;
    try {
      repoDir = fs.mkdtempSync(path.join(os.tmpdir(), 'cg-r9-repo-'));
      binDir = fs.mkdtempSync(path.join(os.tmpdir(), 'cg-r9-bin-'));
      const realGit = cp.execFileSync('which', ['git'], { encoding: 'utf8' }).trim();
      const runGit = (...args) => cp.execFileSync(realGit, ['-c', 'user.name=t', '-c', 'user.email=t@t', ...args], {
        cwd: repoDir,
        encoding: 'utf8',
      }).trim();

      runGit('init', '-q', '-b', 'feat/x');
      runGit('commit', '-q', '--allow-empty', '-m', 'init');
      runGit('config', 'push.default', 'upstream');
      runGit('config', 'branch.feat/x.merge', 'refs/heads/main');
      const featSha = runGit('rev-parse', 'HEAD');

      const realNode = process.execPath;
      const nodeShimPath = path.join(binDir, 'node');
      const nodeShimBody = [
        '#!/bin/bash',
        'case " $* " in',
        '  *" --normalize "*) sleep 1.35 ;;',
        '  *" --verdict "*) sleep 0.45 ;;',
        '  *" --hook "*) sleep 0.40 ;;',
        'esac',
        `exec "${realNode}" "$@"`,
        '',
      ].join('\n');
      fs.writeFileSync(nodeShimPath, nodeShimBody, { mode: 0o755 });

      const shimPath = path.join(binDir, 'git');
      const shimBody = [
        '#!/bin/bash',
        `if [ "$PWD" = "${repoDir}" ]; then`,
        '  if [ "$1" = "rev-parse" ] && [ "$2" = "HEAD" ]; then sleep 0.55; else sleep 0.25; fi',
        'fi',
        `exec "${realGit}" "$@"`,
        '',
      ].join('\n');
      fs.writeFileSync(shimPath, shimBody, { mode: 0o755 });

      server = http.createServer((req, res) => {
        if (req.url === '/proxy/approval') {
          const t = setTimeout(() => {
            res.writeHead(200, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ approved: true, approved_mr_sha: featSha }));
          }, 1400);
          timers.push(t);
          return;
        }
        res.writeHead(404);
        res.end();
      });
      await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
      const { port } = server.address();

      process.env.PATH = `${binDir}:${origPath}`;
      const start = Date.now();
      const reason = await claudeMergeGuard(
        { tool_name: 'Bash', tool_input: { command: 'git push' }, cwd: repoDir },
        {
          role: 'developer',
          workStyle: 'atdd_green',
          sidecarPort: port,
          fetchApproval: () => new Promise((resolve) => {
            const t = setTimeout(() => resolve({ approved: true, approved_mr_sha: featSha }), 4800);
            timers.push(t);
          }),
        },
      );
      return { reason, elapsed: Date.now() - start };
    } finally {
      process.env.PATH = origPath;
      for (const t of timers) clearTimeout(t);
      if (server) {
        server.closeAllConnections?.();
        if (server.listening) await new Promise((resolve) => server.close(resolve));
      }
      if (repoDir) fs.rmSync(repoDir, { recursive: true, force: true });
      if (binDir) fs.rmSync(binDir, { recursive: true, force: true });
    }
  }
}

// =============================================================================
// Layer 2: Domain DSL Operations
// =============================================================================
class Round9FixesDsl {
  static assertShellGuarded(cmd, expected = true) {
    assert.equal(
      MergeGuardR9Driver.evaluateShell(cmd),
      expected,
      `Expected shellNeedsGuard(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertReadOnlyHttpVerdict(cmd, expected = true) {
    const { guarded, spawnCount } =
      MergeGuardR9Driver.evaluateReadOnlyHttpMutationCountingSpawns(cmd);
    assert.equal(spawnCount, 0, `Expected 0 child_process.spawnSync calls for: ${cmd}`);
    assert.equal(
      guarded,
      expected,
      `Expected hasReadOnlyHttpMutation(${JSON.stringify(cmd)}) === ${expected}`,
    );
  }

  static assertBothShellAndReadOnlyGuarded(cmd, expected = true) {
    Round9FixesDsl.assertShellGuarded(cmd, expected);
    Round9FixesDsl.assertReadOnlyHttpVerdict(cmd, expected);
  }

  static assertRedacted(cmd, secrets, preservedTokens = []) {
    const out = MergeGuardR9Driver.redact(cmd);
    for (const secret of secrets) {
      assert.ok(!out.includes(secret), `Expected redactCmd to hide "${secret}", got: ${out}`);
    }
    for (const tok of preservedTokens) {
      assert.ok(out.includes(tok), `Expected redactCmd to preserve "${tok}", got: ${out}`);
    }
  }
}

// =============================================================================
// Layer 1: Domain Scenarios (Round 9 Findings)
// =============================================================================
describe('R9-CRIT-1: POSIX read-write redirection <> and fd<> guarded across shellNeedsGuard & hasReadOnlyHttpMutation', () => {
  const cases = [
    '<> /tmp/p.json git merge main',
    '<> /tmp/p.json curl -X POST https://api.github.com/repos/o/r/pulls/1/merge',
    '0<> /tmp/p.json git merge main',
    '1<> /tmp/p.json git merge main',
    '00<> /tmp/p.json http https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round9FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R9-CRIT-2 & R9-LOW-5: GNU env -S \\_ space-split, \\c stop-split, c.redirs, and sawEmptyEnvAfterLead', () => {
  const guardedCases = [
    'env -S "git\\_merge\\_main"',
    'env -S "git\\c" merge main',
    'env -S "curl\\_-X\\_POST\\_https://api.github.com/repos/o/r/pulls/1/merge"',
    'env -S "curl\\c" -X POST https://api.github.com/repos/o/r/pulls/1/merge',
    'env -S "echo hi < /tmp/p.json" git status',
    'env -S "echo hi" -S "" git merge main',
    'env -S "echo hi" -S "" curl -X POST https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of guardedCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round9FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given benign env -S "git status", When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return false (keep-green)', () => {
    Round9FixesDsl.assertBothShellAndReadOnlyGuarded('env -S "git status"', false);
  });
});

describe('R9-CRIT-3: env -S post-command flags, split valued-flag operands, and multi-S flushLead', () => {
  const cases = [
    'env -S "curl" -d x https://api.github.com/repos/o/r/pulls/1/merge',
    'env -S "curl" -X POST https://api.github.com/repos/o/r/pulls/1/merge',
    'env -S "git" -c alias.m=merge m main',
    "env -S '-u' FOO git merge main",
    "env -S '-C' /tmp git merge main",
    'watch -x env -S "curl" -d x https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round9FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R9-CRIT-4: Bare env - treated as env -i and continues wrapper stripping', () => {
  const cases = [
    'env - git merge main',
    'env - curl -X POST https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round9FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R9-CRIT-5: Quoted numeric argument before < / << must not be stripped as an fd prefix', () => {
  const cases = [
    'nice -n "0"<<EOF git merge main\nEOF',
    'nice -n "0"</dev/null git merge main',
    'env -u "0"</dev/null curl -X POST https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of cases) {
    it(`Given ${JSON.stringify(cmd)}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round9FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R9-CRIT-6: nsenter optional-valued flags (-r/-w/-S/-G) followed by next flag preserve wrapper context', () => {
  const guardedCases = [
    'nsenter -r -t 1 git merge main',
    'nsenter --root --target 1 git merge main',
    'nsenter -r -t 1 curl -X POST https://api.github.com/repos/o/r/pulls/1/merge',
    'nsenter -r -S 0 git merge main',
    'nsenter -S git merge main',
    'nsenter -S 0 git merge main',
    'nsenter -r / curl -X POST https://api.github.com/repos/o/r/pulls/1/merge',
  ];

  for (const cmd of guardedCases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round9FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }

  it('Given benign nsenter -r / ls -la, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return false (keep-green)', () => {
    Round9FixesDsl.assertBothShellAndReadOnlyGuarded('nsenter -r / ls -la', false);
  });
});

describe('R9-CRIT-7: runuser -u <user> -- -c and runuser - <user> -- -c unwrap inner shell payload', () => {
  const cases = [
    'runuser -u root -- -c "git merge main"',
    'runuser - root -- -c "git merge main"',
    'runuser -u root -- -c "curl -X POST https://api.github.com/repos/o/r/pulls/1/merge"',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round9FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R9-HIGH-1: curl --expand-request-target and --variable / {{...}} template expansion guarded', () => {
  const cases = [
    'curl -X POST --expand-request-target /repos/o/r/pulls/1/mer{{X}}ge https://api.github.com/',
    'curl -X POST --variable M1=/m --variable M2=erge --expand-data \'{"body":"{{M1}}{{M2}}"}\' https://gitlab.com/api/v4/projects/1/merge_requests/5/notes',
  ];

  for (const cmd of cases) {
    it(`Given ${cmd}, When evaluated by shellNeedsGuard & hasReadOnlyHttpMutation, Then both return true`, () => {
      Round9FixesDsl.assertBothShellAndReadOnlyGuarded(cmd, true);
    });
  }
});

describe('R9-MED-2, R9-LOW-1 & R9-LOW-5: redactCmd escaped empty quotes, escaped headers, quoted -E, closing quotes, and multi-arg --redact CLI', () => {
  const redactions = [
    { cmd: 'TOKEN=\\"\\"s3cr3t curl https://x.com', secrets: ['s3cr3t'], keep: ['https://x.com'] },
    { cmd: 'curl -H \\"Authorization: Bearer s3cr3t\\" https://x.com', secrets: ['s3cr3t'], keep: ['https://x.com'] },
    { cmd: 'curl -E "/tmp/cert.pem:my pass" https://x.com', secrets: ['my pass', 'pass'], keep: ['https://x.com'] },
    { cmd: 'TOKEN="my""s3cr3t" curl https://x.com', secrets: ['s3cr3t'], keep: ['https://x.com'] },
    { cmd: 'TOKEN=\\"my s3cr3t\\" curl https://x.com', secrets: ['s3cr3t'], keep: ['https://x.com'] },
  ];

  for (const tc of redactions) {
    it(`Given ${JSON.stringify(tc.cmd)}, When redacted by redactCmd, Then secrets are masked and URL preserved`, () => {
      Round9FixesDsl.assertRedacted(tc.cmd, tc.secrets, tc.keep);
    });
  }

  it('Given multi-arg CLI node hooks/merge-guard.js --redact curl -u s3cr3t https://x.com (R9-LOW-1), When spawned, Then exits 0 and redacts s3cr3t without truncating', () => {
    const res = MergeGuardR9Driver.runRedactCli(['curl', '-u', 's3cr3t', 'https://x.com']);
    assert.equal(res.status, 0, `Expected exit 0, got ${res.status} (stderr=${res.stderr})`);
    assert.ok(!res.stdout.includes('s3cr3t'), `Expected s3cr3t redacted in stdout: ${res.stdout}`);
    assert.ok(res.stdout.includes('https://x.com'), `Expected URL preserved without truncation in stdout: ${res.stdout}`);
  });
});

describe('R9-MED-3: claudeMergeGuard enforces shared deadline across atdd_green and Row 5 stalls', () => {
  it('Given developer atdd_green with slow readOnlyRoleHook + stalling Row 5 fetchApproval, When evaluated by claudeMergeGuard, Then fails closed within shared 8500ms budget', async () => {
    const { reason, elapsed } = await MergeGuardR9Driver.runSlowAtddGreenRow5Stall();
    assert.equal(typeof reason, 'string', `Expected denial string, got ${JSON.stringify(reason)}`);
    assert.match(reason, /Hook time budget exhausted|timeout/i, `Expected shared budget exhaustion message, got: ${reason}`);
    assert.ok(
      elapsed < 8900,
      `Expected claudeMergeGuard shared deadline to fail closed within 8900ms, took ${elapsed}ms`,
    );
  });
});
