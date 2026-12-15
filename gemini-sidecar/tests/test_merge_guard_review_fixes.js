// gemini-sidecar/tests/test_merge_guard_review_fixes.js
// @ai-rules:
// 1. [Constraint]: Test-only file -- classifies commands via mg.shellNeedsGuard() without executing them.
// 2. [Coverage]: Regression harness for codereview findings H1-H9, M1, M5, and SEC-F1 on gh/glab api,
//    GraphQL mutations, placeholder/brace/escape smuggling, curl/wget flag combos, and xargs/parallel wrappers.

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const mg = require('../hooks/merge-guard.js');

describe('merge-guard codereview regression fixes (H1-H9, M1, M5)', () => {
  const guardCmds = [
    // H1: --form GraphQL
    'glab api graphql --form query="$Q"',
    'glab api graphql --form query=@q.graphql',
    'gh api graphql --form query="$Q"',
    'gh api graphql -F query=@q.graphql',
    // H2: graphql $KV, ?query=$Q, #fragment, unlisted mutations
    'gh api graphql -f "$KV"',
    'gh api graphql -f "$K=$Q"',
    'gh api "graphql?query=$Q"',
    'gh api "graphql#x" -f query="$Q"',
    'glab api graphql -f \'query=mutation{mergeRequestAccept(input:{projectPath:"p",iid:"1"}){errors}}\'',
    'gh api graphql -f \'query=mutation{enqueuePullRequest(input:{pullRequestId:"x"}){clientMutationId}}\'',
    // H3: --placeholder / :placeholder / {branch}
    'glab api --placeholder ep=graphql -f query="$Q" :ep',
    'glab api -X PUT projects/1/repository/files/x -F branch=:branch -f commit_message=m',
    'gh api -X PUT repos/o/r/contents/x -f branch={branch} -f message=m',
    'glab api --placeholder ep=x :ep',
    // H4: contents PUT/POST branch smuggling, --input, braces, escapes, trailing empty branch=""
    'gh api -X PUT repos/o/r/contents/f -f message="branch=feat" -f content=SGVsbG8=',
    'gh api -X PUT repos/o/r/contents/f -f branch=feat --input payload.json',
    'gh api -X PUT repos/o/r/contents/f -f branch={main,feat} -f message=m',
    'gh api -X PUT repos/o/r/contents/f -f \'branch=\\u0069\' -f message=m',
    'gh api -X PUT repos/o/r/contents/f -f branch=%6d -f message=m',
    'gh api -X POST repos/o/r/contents/f -f branch=feat -f branch=""',
    // H5: mid-word brace expansion
    'curl -X PUT https://api.github.com/repos/o/r/pulls/1/mer{ge,x}',
    'gh api -X PUT repos/o/r/pulls/1/mer{ge,x}',
    // H6: quoted dynamic flags and positional flag injection on curl
    'curl "-$M" https://api.github.com/repos/o/r/pulls/1/merge',
    'curl -s "$FLAG" https://api.github.com/repos/o/r/pulls/1/merge',
    // H7: non-alphabetic short-flag combos on curl
    'curl -4XPUT https://api.github.com/repos/o/r/pulls/1/merge',
    'curl -4K /tmp/c https://example.com',
    // H8: xargs -l and stdinArgs across shell/wrapper recursion
    'echo origin main | xargs -l git push',
    'echo x | xargs -I{} bash -c \'gh api repos/o/r/pulls/{}\'',
    'echo x | xargs env -S \'gh api repos/o/r/pulls/1\'',
    // H9: parallel ::: and unlisted valued flags
    'parallel ::: "gh pr merge 5"',
    'parallel --workdir . gh pr merge ::: 1',
    // M1: curl --next overwriting httpMethod
    'curl -X PUT https://api.github.com/repos/o/r/pulls/1/merge --next -X GET https://x',
    // M5: boundary cases
    'wget --config=/tmp/c https://x',
    'gh api -- -XPUT repos/o/r/pulls/1/merge',
    'gh api * repos/o/r/pulls',
    // SEC-F1: contents/files/commits exact lowercase `branch` key only
    'gh api -X PUT repos/o/r/contents/f -f message=m -f content=eA== -f branch_name=feature',
    'gh api -X PUT repos/o/r/contents/f -f content=x -f Branch_Name=feature',
    'gh api -X PUT repos/o/r/contents/f -f content=x -f BRANCH_NAME=feature',
    'gh api -X PUT repos/o/r/contents/f -f content=x -f branchName=feature',
    'gh api -X PUT repos/o/r/contents/f -f content=x -f BRANCH=feature',
    'gh api -X PUT repos/o/r/contents/f -f content=x -f Branch=feature',
    'glab api projects/1/repository/commits -X POST -f branch_name=feature',
    'glab api projects/1/repository/files/f -X PUT -f branch_name=feature',
  ];

  for (const cmd of guardCmds) {
    it(`guards ${cmd}`, () => {
      assert.equal(mg.shellNeedsGuard(cmd), true);
    });
  }

  const allowCmds = [
    'gh api -- "repos/o/r/pulls?state=open"',
    'gh api repos/o/r/pulls --output /tmp/out.json',
    'glab api --output json projects/1/merge_requests',
    'gh api "repos/{owner}/{repo}/compare/main...feat"',
    'glab api projects/:id/merge_requests',
    'curl -s "$URL"',
  ];

  for (const cmd of allowCmds) {
    it(`allows ${cmd}`, () => {
      assert.equal(mg.shellNeedsGuard(cmd), false);
    });
  }

  it('guards mcp__GitLab__glab_api commits with non-exact branch_name field (SEC-F1)', () => {
    assert.equal(mg.classifyTool('mcp__GitLab__glab_api', { args: ['projects/1/repository/commits'], flags: { method: 'POST', field: ['branch_name=feature'] } }).guard, true);
  });
});
