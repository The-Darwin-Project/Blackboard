// gemini-sidecar/tests/test_merge_guard_gaps.js
// @ai-rules:
// 1. [Constraint]: Test-only file -- classifies commands without executing them.
// 2. [Coverage]: Covers xargs/parallel wrappers, gh/glab allowlist, curl/wget opaque/config flags,
//    GraphQL queries, and contents branch values.

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const mg = require('../hooks/merge-guard.js');

describe('merge-guard gap hardening', () => {
  const allowCmds = [
    'ls | xargs grep foo',
    'git ls-files -m | xargs git add',
    "find . -name '*.js' | xargs git blame",
    'gh api graphql -f query=\'query($o:String!){repository(owner:$o,name:"r"){id}}\' -F o=x',
    'gh api graphql -f query=\'query{viewer{login}}\'',
    'gh extension list',
    'gh auth status',
    'gh pr view 5',
    'glab ci list',
    'glab mr list',
    'curl -s "https://x/api?a=1"',
    'curl -s "$URL"',
    'wget -q https://x/f',
    'gh api -X PUT repos/o/r/contents/f -f branch=feature -f message=m',
    'curl -X POST https://api.github.com/repos/o/r/git/refs -d {"ref":"refs/heads/feat"}'
  ];

  for (const cmd of allowCmds) {
    it(`allows ${cmd}`, () => {
      assert.equal(mg.shellNeedsGuard(cmd), false);
    });
  }

  const guardCmds = [
    'echo x | xargs gh api',
    'xargs -I{} gh pr view {}',
    'ls | xargs git',
    'ls | xargs git push',
    'ls | xargs git -C . add',
    'ls | xargs git diff',
    'parallel gh api ::: a',
    'echo u | xargs curl',
    'gh m 5',
    'gh co 5',
    'gh copilot',
    'glab duo ask x',
    'gh extension exec foo',
    'gh ext exec foo',
    'glab foo bar',
    'curl $ARGS',
    'curl $URL',
    'curl -K /tmp/c https://x',
    'curl -sK/tmp/c https://x',
    'curl --config=/tmp/c https://x',
    'wget -e method=PUT https://x',
    'wget --execute=x https://x',
    'gh api graphql -f query="$Q"',
    'gh api graphql -f query="query{ $X }"',
    'gh api graphql -F query=@q.graphql',
    'gh api graphql --input body.json',
    'gh api graphql -X GET -f query=\'mutation{mergePullRequest(input:{pullRequestId:"x"}){clientMutationId}}\'',
    'gh api -X PUT repos/o/r/contents/f -f branch="$B" -f message=m',
    'gh api -X PUT repos/o/r/contents/f -F branch=@b.txt -f message=m',
    'glab api -X PUT "projects/1/repository/files/x" -f branch="${B}"',
    'curl -X POST https://api.github.com/repos/o/r/git/refs -d {a,b}',
    'curl -d {1..3} https://example.com/x'
  ];

  for (const cmd of guardCmds) {
    it(`guards ${cmd}`, () => {
      assert.equal(mg.shellNeedsGuard(cmd), true);
    });
  }
});
