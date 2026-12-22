// gemini-sidecar/tests/test_merge_guard_api_read.js
// @ai-rules:
// 1. [Constraint]: Test-only file -- classifies commands without executing them.
// 2. [Coverage]: Covers gh/glab api read exemption, fail-closed bypass table, classify(),
//    direct parseShell() side-channel invariants, and CLI/approvalVerdict output format.

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const { execFileSync } = require('child_process');
const path = require('path');
const mg = require('../hooks/merge-guard.js');

describe('gh/glab api read exemption and fail-closed bypasses', () => {
  const allowCmds = [
    'glab api "projects/123/merge_requests?state=opened"',
    'glab api "projects/$ID/merge_requests"',
    'glab api "projects/${PROJECT_ID}/merge_requests/${MR_IID}/notes"',
    'gh api "repos/o/r/pulls?state=open"',
    'gh api -X GET "repos/o/r/pulls?state=open"',
    'gh api --method GET "repos/$O/$R/pulls/$PR/files"',
    'gh api --paginate "repos/$O/$R/pulls?per_page=100&state=all" --jq \'.[].number\'',
    'glab api --paginate "projects/1/merge_requests?state=merged&target_branch=main"',
    'glab api projects/123/merge_requests?state=opened',
    'gh api -H "Authorization: token $T" "repos/o/r/pulls/$N"',
    'env GH_HOST=github.com gh api "repos/o/r/pulls?state=open"',
    'gh api "repos/o/r/pulls/$N/merge"',
    'gh api -X PUT -X GET "repos/o/r/pulls/$N"',
    'bash -c \'glab api "projects/$ID/merge_requests?state=opened"\'',
    'gh pr view "$PR"',
    'glab mr list --label "$L"',
    'gh api repos/o/r/pulls',
    'gh api -H "${X:+-XPUT}" repos/o/r/pulls'
  ];

  for (const cmd of allowCmds) {
    it(`allows ${cmd}`, () => {
      assert.equal(mg.shellNeedsGuard(cmd), false);
    });
  }

  const guardInvariants = [
    'glab $ACTION 1',
    'gh pr $ACT 5',
    'gh $(echo api) x',
    'gh pr merge 5',
    'glab mr merge 5',
    'glab api -X PUT "projects/$ID/merge_requests/$IID/merge"',
    'gh api -X PUT repos/o/r/pulls/1/merge',
    'gh api --method=PUT repos/o/r/pulls/1/merge',
    'gh api -XPUT repos/o/r/pulls/$N/merge',
    'gh api --method PUT "repos/o/r/pulls/1/merge?x=1"',
    'gh api "repos/o/r/pulls/$N/merge" -f merge_method=squash',
    'gh api -X PUT repos/o/r/contents/x -f message=m',
    'gh api -X "$M" repos/o/r/pulls/1/merge',
    'glab api -X PUT "$URL"',
    'glab api "$URL"',
    'gh api "$EP"',
    'glab api "$CI_API_V4_URL/projects/$ID/merge_requests"',
    'glab api projects/$ID/merge_requests',
    'glab api projects/1/repository/commits --form branch=main',
    'glab api --output json -X PUT "projects/$ID/merge_requests/$IID/$ACTION"',
    '.gh-real pr merge 5',
    '/usr/local/bin/.gh-real pr merge 5',
    '/usr/local/bin/.gh-real api -X PUT repos/o/r/pulls/1/merge'
  ];

  for (const cmd of guardInvariants) {
    it(`guards invariant ${cmd}`, () => {
      assert.equal(mg.shellNeedsGuard(cmd), true);
    });
  }

  const guardSplittingBypasses = [
    'gh api $ARGS',
    'gh api repos/o/r/pulls/1/merge $M',
    'gh api "repos/o/r/pulls/1/merge${A[@]}"',
    'gh api "repos/o/r/pulls/1/merge$@"',
    'gh api x"${A[@]}"',
    'gh api -H "${A[@]}" repos/o/r/pulls/1/merge',
    'gh api -H "${!P@}" repos/o/r/pulls/1/merge',
    'gh api -H $X repos/o/r/pulls',
    'gh api "$A" repos/o/r/pulls/1/merge',
    'gh api repos/o/r/pulls --jq $Q',
    'gh api ${X:+-XPUT} repos/o/r/pulls/1/merge',
    'gh api $(echo -XPUT) repos/o/r/pulls/1/merge'
  ];

  for (const cmd of guardSplittingBypasses) {
    it(`guards splitting bypass ${cmd}`, () => {
      assert.equal(mg.shellNeedsGuard(cmd), true);
    });
  }

  const guardShorthandDynamic = [
    'gh api -iXPUT repos/o/r/pulls/1/merge',
    'gh api -iX PUT repos/o/r/pulls/1/merge',
    'gh api -if merge_method=squash repos/o/r/pulls/1/merge',
    'glab api -iXPUT projects/1/merge_requests/2/merge',
    'gh api -?PUT repos/o/r/pulls/1/merge',
    'gh api "-$M" repos/o/r/pulls/1/merge',
    'gh api "--$M" repos/o/r/pulls/1/merge',
    'gh api "-i$M" repos/o/r/pulls/1/merge',
    'gh api "--method$M" repos/o/r/pulls/1/merge',
    'gh api --{method=PUT,silent} repos/o/r/pulls/1/merge'
  ];

  for (const cmd of guardShorthandDynamic) {
    it(`guards shorthand/dynamic flag ${cmd}`, () => {
      assert.equal(mg.shellNeedsGuard(cmd), true);
    });
  }

  it('classify Claude path', () => {
    assert.equal(mg.classify({tool_name:'Bash',tool_input:{command:'glab api "projects/$ID/merge_requests"'}}).guard, false);
    assert.equal(mg.classify({tool_name:'Bash',tool_input:{command:'gh api -iXPUT repos/o/r/pulls/1/merge'}}).guard, true);
  });

  it('CLI output format', () => {
    const mgPath = path.join(__dirname, '../hooks/merge-guard.js');
    const outAllow = execFileSync(process.execPath, [mgPath], {
      input: JSON.stringify({tool_name:'run_shell_command',tool_input:{command:'glab api "projects/123/merge_requests?state=opened"'}}),
      encoding: 'utf8'
    });
    assert.ok(outAllow.startsWith('OK|||run_shell_command|||0|||'), 'Expected OK...0');

    const outGuard = execFileSync(process.execPath, [mgPath], {
      input: JSON.stringify({tool_name:'run_shell_command',tool_input:{command:'glab api -X PUT "projects/$ID/merge_requests/$IID/merge"'}}),
      encoding: 'utf8'
    });
    assert.equal(outGuard.split('|||')[2], '1');
  });

  it('parseShell direct call null side channel', () => {
    const { cmds } = mg.parseShell('gh api $X "$@"');
    assert.deepEqual(cmds[0].map(String), ['gh', 'api', '$X', '$@']);
    assert.equal(mg.shellNeedsGuard('gh api "repos/$ID/pulls"'), false);
    assert.equal(mg.shellNeedsGuard('gh api $X'), true);
  });

  it('approvalVerdict appends remediation hint only to git_merge refusals', () => {
    assert.ok(mg.approvalVerdict(null, 'a').reason.includes('Hint:'));
    assert.ok(mg.approvalVerdict({ approved: true, approved_mr_sha: 'b' }, 'a').reason.includes('Hint:'));
    assert.ok(!mg.approvalVerdict(null, '', 'operational').reason.includes('Hint:'));
  });

  it('.gh-real normalizes to gh for read-only HTTP and merge checks', () => {
    assert.equal(mg.hasReadOnlyHttpMutation('.gh-real api -X POST repos/o/r/issues/1/comments'), true);
    assert.equal(mg.shellNeedsGuard('.gh-real pr view 5'), false);
    assert.equal(mg.shellNeedsGuard('gh pr view 5'), false);
  });
});
