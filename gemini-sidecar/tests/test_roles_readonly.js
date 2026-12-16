// gemini-sidecar/tests/test_roles_readonly.js
// @ai-rules:
// 1. [Constraint]: Test-only file -- the shared read-only role predicate (roles.js) and its consumers:
//    ArgoCD MCP config (credentials.js buildArgoCDMcpConfig) and the Claude --settings deny file.
// 2. [Gotcha]: ephemeral agents boot with AGENT_ROLE="" and learn their role per task, so consumers MUST be handed the
//    per-task role; these tests pin that explorer/security_analyst (not just architect) are read-only.
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { isReadOnlyRoleName, isMutatingRoleName, normalizeRole } = require('../roles');

describe('isReadOnlyRoleName & isMutatingRoleName', () => {
  it('listed read-only roles', () => {
    for (const r of ['architect', 'explorer', 'code_reviewer', 'reviewer', 'security_analyst']) {
      assert.equal(isReadOnlyRoleName(r), true, r);
      assert.equal(isMutatingRoleName(r), false, r);
    }
  });
  it('mutating roles are mutating and not read-only', () => {
    for (const r of ['developer', 'sysadmin', 'qe', 'tester', 'executor']) {
      assert.equal(isReadOnlyRoleName(r), false, r);
      assert.equal(isMutatingRoleName(r), true, r);
    }
    // release_manager is unlisted mutating role, neither explicitly mutating nor read-only
    assert.equal(isReadOnlyRoleName('release_manager'), false);
    assert.equal(isMutatingRoleName('release_manager'), false);
  });
  it('read-only-looking and oddly-cased names fail closed', () => {
    for (const r of ['qa_reviewer_agent', 'ARCHITECT_LEAD', 'security-analyst', '  Explorer \n']) {
      assert.equal(isReadOnlyRoleName(r), true, JSON.stringify(r));
      assert.equal(isMutatingRoleName(r), false, JSON.stringify(r));
    }
  });
  it('unset role is neither (callers have their own unresolved-role fail-closed path)', () => {
    for (const r of ['', undefined, null]) {
      assert.equal(isReadOnlyRoleName(r), false);
      assert.equal(isMutatingRoleName(r), false);
    }
    assert.equal(normalizeRole(' A/B '), 'ab');
  });
});

describe('ArgoCD MCP config', () => {
  it('read-only roles get MCP_READ_ONLY, mutating roles do not', () => {
    // credentials.js needs no network at require time
    const { buildArgoCDMcpConfig } = require('../credentials');
    const cfg = (role) => buildArgoCDMcpConfig({ baseUrl: 'https://argocd.example', sessionJwt: 'jwt', role, insecure: false });
    for (const r of ['architect', 'explorer', 'security_analyst', 'code_reviewer', 'qa_reviewer_agent']) {
      assert.equal(cfg(r).env.MCP_READ_ONLY, 'true', r);
    }
    for (const r of ['developer', 'sysadmin', 'qe']) assert.equal(cfg(r).env.MCP_READ_ONLY, undefined, r);
    for (const r of ['', undefined, null]) assert.equal(cfg(r).env.MCP_READ_ONLY, 'true', JSON.stringify(r));
  });
});

describe('readonly-role-permissions.json (Claude engine-enforced deny list)', () => {
  const file = path.resolve(__dirname, '..', 'claude-settings', 'readonly-role-permissions.json');
  const deny = JSON.parse(fs.readFileSync(file, 'utf8')).permissions.deny;
  it('denies MCP write tools for every registered server', () => {
    for (const t of ['mcp__GitHub__push_files', 'mcp__GitHub__create_or_update_file', 'mcp__GitHub__merge_pull_request', 'mcp__GitHub__create_branch',
      'mcp__GitHub__pull_request_review_write', 'mcp__GitLab__glab_mr_merge', 'mcp__GitLab__glab_mr_create', 'mcp__GitLab__glab_ci_run',
      'mcp__ArgoCD__sync_application', 'mcp__ArgoCD__run_resource_action', 'mcp__Jenkins__jenkins_trigger_build',
      'mcp__Playwright__browser_evaluate', 'mcp__Playwright__browser_run_code_unsafe',
      'mcp__K8s_konflux__pods_delete', 'mcp__K8s_konflux__pods_exec', 'mcp__K8s_konflux__pods_run',
      'mcp__K8s_konflux__resources_create_or_update', 'mcp__K8s_konflux__resources_delete',
      'mcp__K8s_konflux__resources_scale', 'mcp__K8s_konflux__tekton_pipeline_start',
      'mcp__K8s_konflux__tekton_pipelinerun_lifecycle', 'mcp__K8s_konflux__tekton_task_start',
      'mcp__K8s_konflux__tekton_taskrun_restart']) assert.ok(deny.includes(t), t);
  });
  it('keeps read tools available', () => {
    for (const t of ['mcp__GitHub__get_file_contents', 'mcp__GitHub__list_pull_requests', 'mcp__GitLab__glab_mr_view', 'mcp__ArgoCD__get_application',
      'mcp__DarwinBlackboard__bb_catch_up', 'mcp__TeamChat__team_send_results']) assert.equal(deny.includes(t), false, t);
  });
  it('denies the credential stores beyond the original set', () => {
    for (const r of ['Read(~/.claude.json)', 'Read(~/.docker/**)', 'Read(~/.gemini/**)', 'Read(~/.config/gh/**)', 'Read(//var/run/secrets/**)', 'Read(~/.kube/**)']) {
      assert.ok(deny.includes(r), r);
    }
  });
  it('has Bash parity with the agy hook denylist (infra + merge commands)', () => {
    for (const r of ['Bash(helm install *)', 'Bash(argocd app sync *)', 'Bash(kubectl create *)', 'Bash(gh pr merge *)', 'Bash(glab mr merge *)', 'Bash(tkn pipeline start *)', 'Bash(kargo promote *)']) {
      assert.ok(deny.includes(r), r);
    }
  });
  it('allows WebFetch and WebSearch (not denied to preserve autonomous network capabilities)', () => {
    for (const tool of ['WebFetch', 'WebSearch']) {
      assert.equal(deny.includes(tool), false, tool);
    }
  });
  it('denies wildcard credential extraction rules', () => {
    for (const r of [
      'Bash(git* credential*)',
      'Bash(*git* credential*)',
      'Bash(*git-credential-darwin*)',
      'Bash(*git-credential-*)',
      'Bash(gh auth*)',
      'Bash(glab auth*)',
      'Bash(*git push*)',
      'Bash(*git config*)',
      'Bash(*gh-real*auth*)',
      'Bash(*gh-real*pr*merge*)',
    ]) {
      assert.ok(deny.includes(r), r);
    }

    for (const r of [
      'Bash(*git commit*)',
      'Bash(*git merge*)',
      'Bash(*gh*auth*)',
      'Bash(*glab*auth*)',
      'Bash(*gh*pr*merge*)',
      'Bash(*glab*mr*merge*)',
    ]) {
      assert.equal(deny.includes(r), false, r);
    }

    const verbs = ['commit', 'commit-tree', 'merge'];
    const seps = [';', '|', '&', '>', '<', '`', '$', "'", '"', '\\', '\t'];
    for (const verb of verbs) {
      assert.equal(deny.includes(`Bash(git ${verb} *)`), true);
      assert.equal(deny.includes(`Bash(git ${verb})`), true);
      assert.equal(deny.includes(`Bash(*git ${verb} *)`), true);
      assert.equal(deny.includes(`Bash(*git ${verb})`), true);
      assert.equal(deny.includes(`Bash(*git -C * ${verb} *)`), true);
      assert.equal(deny.includes(`Bash(*git -C * ${verb})`), true);
      for (const sep of seps) {
        assert.equal(deny.includes(`Bash(*${sep}git ${verb}*)`), true);
      }
    }

    const cmds = ['gh auth', 'glab auth', 'gh pr merge', 'glab mr merge', 'glab mr accept'];
    const flags = ['-R *', '--repo *', '--repo=*'];
    const ghPatterns = [
      ...cmds,
      ...[['gh', 'auth'], ['gh', 'pr merge'], ['glab', 'auth'], ['glab', 'mr merge'], ['glab', 'mr accept']]
        .flatMap(([cli, sub]) => flags.map((flag) => `${cli} ${flag} ${sub}`)),
      ...[['gh', 'pr', 'merge'], ['glab', 'mr', 'merge'], ['glab', 'mr', 'accept']]
        .flatMap(([cli, noun, verb]) => flags.map((flag) => `${cli} ${noun} ${flag} ${verb}`)),
    ];
    const ghSeps = [';', '|', '&', '>', '<', '`', '$', "'", '"', '\\', '\t', '/'];
    for (const p of ghPatterns) {
      for (const pat of [
        `Bash(${p})`,
        `Bash(${p} *)`,
        `Bash(* ${p})`,
        `Bash(* ${p} *)`,
        ...ghSeps.flatMap((sep) => [`Bash(*${sep}${p})`, `Bash(*${sep}${p} *)`]),
      ]) {
        assert.equal(deny.includes(pat), true, pat);
      }
    }
  });
  it('allows read-only PR/MR metadata while denying merge/accept/auth via glob matching', () => {
    const bashDenyRegexes = deny
      .filter((entry) => entry.startsWith('Bash(') && entry.endsWith(')'))
      .map((entry) => {
        const pat = entry.slice(5, -1);
        const escaped = pat.replace(/[.+?^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '[\\s\\S]*');
        return new RegExp(`^${escaped}$`);
      });

    const allowed = [
      'gh pr view 384 --repo The-Darwin-Project/Blackboard --json state,headRefOid,mergeable,mergeStateStatus,autoMergeRequest,labels',
      'gh pr view 5 --json author,mergeCommit',
      'gh api repos/o/r/pulls/5 --jq .merge_commit_sha',
      'gh pr list --state merged --author bot',
      'glab mr view 7 --output json',
      'gh api repos/o/r/compare/a5cd40bd...HEAD',
      'gh pr -R o/r view 384 --json state,mergeable,mergeStateStatus,autoMergeRequest',
      'glab mr --repo=g/p view 7 --output json',
      'grep .gh-real gemini-sidecar/Dockerfile',
    ];
    for (const cmd of allowed) {
      assert.equal(bashDenyRegexes.some((rx) => rx.test(cmd)), false, `Expected allowed: ${cmd}`);
    }

    const denied = [
      'gh pr merge 5',
      'gh auth token',
      'glab auth status',
      'cd /x && gh pr merge 5 --squash',
      'x;gh pr merge 5',
      '/usr/bin/gh pr merge 5',
      'gh -R o/r pr merge 5',
      'gh --repo=o/r pr merge 5',
      'glab mr merge 7',
      'glab mr accept 7',
      'glab -R g/p mr accept 7',
      '/usr/bin/gh -R o/r pr merge 5',
      '/usr/bin/gh --repo o/r pr merge 5',
      '/usr/bin/gh --repo=o/r auth token',
      'x;gh -R o/r pr merge 5',
      '/usr/bin/glab -R g/p mr accept 7',
      'gh pr -R o/r merge 5',
      'gh pr --repo=o/r merge 5',
      'glab mr -R g/p merge 7',
      'glab mr -R g/p accept 7',
      '/usr/bin/glab mr --repo=g/p accept 7',
      '.gh-real auth token',
      '/usr/local/bin/.gh-real auth token',
      '.gh-real pr merge 5',
      '/usr/local/bin/.gh-real pr merge 5',
      '/usr/local/bin/.gh-real -R o/r pr merge 5',
    ];
    for (const cmd of denied) {
      assert.equal(bashDenyRegexes.some((rx) => rx.test(cmd)), true, `Expected denied: ${cmd}`);
    }
  });
  it('maintains exact parity with code-reviewer-permissions.json', () => {
    const reviewerFile = path.resolve(__dirname, '..', 'claude-settings', 'code-reviewer-permissions.json');
    const reviewerDeny = JSON.parse(fs.readFileSync(reviewerFile, 'utf8')).permissions.deny;
    assert.deepEqual(deny, reviewerDeny);
  });
  it('denies Bash(cat ...) for all sensitive credential stores', () => {
    for (const r of [
      'Bash(cat ~/.claude.json*)', 'Bash(cat ~/.claude/.credentials.json*)', 'Bash(cat ~/.claude/*)',
      'Bash(cat ~/.gemini/*)', 'Bash(cat ~/.docker/*)', 'Bash(cat /var/run/secrets/*)', 'Bash(cat /run/secrets/*)',
      'Bash(cat /secrets/*)', 'Bash(cat ~/.ssh/*)', 'Bash(cat ~/.git-credentials*)', 'Bash(cat ~/.gitconfig*)',
      'Bash(cat ~/.config/git/*)', 'Bash(cat ~/.netrc*)', 'Bash(cat ~/.aws/*)', 'Bash(cat ~/.kube/config*)',
      'Bash(cat ~/.kube/*)', 'Bash(cat ~/.config/gh/*)', 'Bash(cat ~/.config/glab-cli/*)', 'Bash(cat ~/.config/gcloud/*)',
      'Bash(cat /tmp/vertex-sa*)', 'Bash(cat /tmp/*token*)', 'Bash(cat /tmp/*credential*)',
      'Bash(cat /tmp/git-creds-*)', 'Bash(cat /tmp/git-creds/**)', 'Bash(cat /tmp/gh-token-map*)',
      'Read(//tmp/k8s-mcp/**)', 'Read(//tmp/k8s-mcp/*)',
      'Bash(cat /tmp/k8s-mcp/*)', 'Bash(cat /tmp/k8s-mcp/**)',
    ]) {
      assert.ok(deny.includes(r), r);
    }
  });
  it('denies sensitive configuration and credential writes', () => {
    for (const r of [
      'Write(**/.git/**)', 'Edit(**/.git/**)',
      'Write(~/.gitconfig*)', 'Edit(~/.gitconfig*)',
      'Write(~/.bashrc*)', 'Edit(~/.bashrc*)',
      'Write(~/.profile*)', 'Edit(~/.profile*)',
      'Write(//tmp/git-creds/**)', 'Edit(//tmp/git-creds/**)',
      'Write(//tmp/gh-token-map*)', 'Edit(//tmp/gh-token-map*)',
      'Write(//tmp/k8s-mcp/**)', 'Write(//tmp/k8s-mcp/*)',
      'Edit(//tmp/k8s-mcp/**)', 'Edit(//tmp/k8s-mcp/*)',
      'Write(//secrets/**)', 'Edit(//secrets/**)',
    ]) {
      assert.ok(deny.includes(r), r);
    }
  });
  it('allows local container workspace operations (not denied)', () => {
    for (const tool of [
      'Bash(git clone *)', 'Bash(git checkout *)', 'Bash(git branch *)',
      'Bash(rm *)', 'Bash(mkdir *)', 'Bash(touch *)', 'Bash(cp *)', 'Bash(mv *)',
      'Bash(npm install *)', 'Bash(pip install *)', 'Bash(make *)',
    ]) {
      assert.equal(deny.includes(tool), false, tool);
    }
  });
});
