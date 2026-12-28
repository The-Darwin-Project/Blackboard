# gemini-sidecar/Dockerfile
# Agent CLI sidecar - HTTP wrapper for Claude Code + Antigravity (agy) CLIs with GitHub/GitLab auth
# Uses Node.js 22

FROM registry.access.redhat.com/ubi9/nodejs-22:latest

# Switch to root to install globally
USER 0

# Install git (for GitOps) and kubectl (for investigation)
RUN dnf install -y git && dnf clean all && \
    curl -LO "https://dl.k8s.io/release/$(curl -sL https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl" && \
    install -o root -g root -m 0755 kubectl /usr/local/bin/kubectl && \
    rm kubectl && \
    kubectl version --client

# Install developer productivity tools (code search, file ops, validation)
RUN dnf install -y diffutils patch xz && dnf clean all && \
    # ripgrep -- fast recursive code search (10x grep)
    RG_VERSION=$(basename $(curl -sIL -o /dev/null -w '%{url_effective}' https://github.com/BurntSushi/ripgrep/releases/latest)) && \
    curl -sL "https://github.com/BurntSushi/ripgrep/releases/download/${RG_VERSION}/ripgrep-${RG_VERSION}-x86_64-unknown-linux-musl.tar.gz" \
      | tar -xz --strip-components=1 -C /usr/local/bin/ --wildcards '*/rg' && \
    # fd -- fast file finder (alternative to find)
    FD_VERSION=$(basename $(curl -sIL -o /dev/null -w '%{url_effective}' https://github.com/sharkdp/fd/releases/latest)) && \
    curl -sL "https://github.com/sharkdp/fd/releases/download/${FD_VERSION}/fd-${FD_VERSION}-x86_64-unknown-linux-musl.tar.gz" \
      | tar -xz --strip-components=1 -C /usr/local/bin/ --wildcards '*/fd' && \
    # bat -- syntax-highlighted cat (log review, code inspection)
    BAT_VERSION=$(basename $(curl -sIL -o /dev/null -w '%{url_effective}' https://github.com/sharkdp/bat/releases/latest)) && \
    curl -sL "https://github.com/sharkdp/bat/releases/download/${BAT_VERSION}/bat-${BAT_VERSION}-x86_64-unknown-linux-musl.tar.gz" \
      | tar -xz --strip-components=1 -C /usr/local/bin/ --wildcards '*/bat' && \
    # shellcheck -- shell script validator
    SC_VERSION=$(basename $(curl -sIL -o /dev/null -w '%{url_effective}' https://github.com/koalaman/shellcheck/releases/latest)) && \
    curl -sL "https://github.com/koalaman/shellcheck/releases/download/${SC_VERSION}/shellcheck-${SC_VERSION}.linux.x86_64.tar.xz" \
      | tar -xJ --strip-components=1 -C /usr/local/bin/ && \
    rg --version && fd --version && bat --version && shellcheck --version && \
    make --version | head -1 && envsubst --version | head -1

# Install CLI tools: oc, argocd, kargo, tkn (all use latest/stable -- no pinned versions)
RUN \
    # oc -- OpenShift CLI (superset of kubectl, adds routes, projects, builds)
    curl -sL https://mirror.openshift.com/pub/openshift-v4/x86_64/clients/ocp/stable/openshift-client-linux.tar.gz \
      | tar -xz -C /usr/local/bin/ oc && \
    # argocd -- ArgoCD CLI (app sync status, diff, management)
    curl -sL https://github.com/argoproj/argo-cd/releases/latest/download/argocd-linux-amd64 \
      -o /usr/local/bin/argocd && chmod +x /usr/local/bin/argocd && \
    # kargo -- Kargo CLI (promotion stages, freight, warehouses)
    curl -sL https://github.com/akuity/kargo/releases/latest/download/kargo-linux-amd64 \
      -o /usr/local/bin/kargo && chmod +x /usr/local/bin/kargo && \
    # tkn -- Tekton CLI (pipelines, pipelineruns, taskruns)
    TKN_VERSION=$(curl -sL https://api.github.com/repos/tektoncd/cli/releases/latest \
      | grep '"tag_name"' | cut -d'"' -f4) && \
    curl -sL "https://github.com/tektoncd/cli/releases/download/${TKN_VERSION}/tkn_${TKN_VERSION#v}_Linux_x86_64.tar.gz" \
      | tar -xz -C /usr/local/bin/ tkn && \
    # helm -- Helm CLI (template --dry-run, lint, validate charts before pushing)
    curl -sL https://get.helm.sh/helm-$(curl -sL https://api.github.com/repos/helm/helm/releases/latest \
      | grep '"tag_name"' | cut -d'"' -f4)-linux-amd64.tar.gz \
      | tar -xz --strip-components=1 -C /usr/local/bin/ linux-amd64/helm && \
    # kustomize -- Kustomize CLI (render, validate, and edit Kustomize overlays)
    KUSTOMIZE_URL=$(curl -fsIL -o /dev/null -w '%{url_effective}' https://github.com/kubernetes-sigs/kustomize/releases/latest) && \
    KUSTOMIZE_VERSION=$(echo "${KUSTOMIZE_URL}" | sed -E -n 's#.*/tag/kustomize(/|%2[Ff])(v[0-9][^/]*)$#\2#p') && \
    test -n "${KUSTOMIZE_VERSION}" && \
    curl -fsSL "https://github.com/kubernetes-sigs/kustomize/releases/download/kustomize%2F${KUSTOMIZE_VERSION}/kustomize_${KUSTOMIZE_VERSION}_linux_amd64.tar.gz" \
      -o "/tmp/kustomize_${KUSTOMIZE_VERSION}_linux_amd64.tar.gz" && \
    curl -fsSL "https://github.com/kubernetes-sigs/kustomize/releases/download/kustomize%2F${KUSTOMIZE_VERSION}/checksums.txt" \
      -o /tmp/kustomize_checksums.txt && \
    (cd /tmp && grep "kustomize_${KUSTOMIZE_VERSION}_linux_amd64.tar.gz$" kustomize_checksums.txt | sha256sum -c) && \
    tar -xz -C /usr/local/bin/ -f "/tmp/kustomize_${KUSTOMIZE_VERSION}_linux_amd64.tar.gz" kustomize && \
    chmod 0755 /usr/local/bin/kustomize && \
    rm -f "/tmp/kustomize_${KUSTOMIZE_VERSION}_linux_amd64.tar.gz" /tmp/kustomize_checksums.txt && \
    # jq -- JSON processor (parsing kubectl output, API responses)
    curl -sL https://github.com/jqlang/jq/releases/latest/download/jq-linux-amd64 \
      -o /usr/local/bin/jq && chmod +x /usr/local/bin/jq && \
    # yq -- YAML processor (parsing/editing Helm values, K8s manifests)
    curl -sL https://github.com/mikefarah/yq/releases/latest/download/yq_linux_amd64 \
      -o /usr/local/bin/yq && chmod +x /usr/local/bin/yq && \
    # gh -- GitHub CLI (PR status, workflow runs, issue management)
    GH_VERSION=$(curl -sL https://api.github.com/repos/cli/cli/releases/latest \
      | grep '"tag_name"' | cut -d'"' -f4) && \
    curl -sL "https://github.com/cli/cli/releases/download/${GH_VERSION}/gh_${GH_VERSION#v}_linux_amd64.tar.gz" \
      -o /tmp/gh.tar.gz && tar -xzf /tmp/gh.tar.gz -C /tmp/ && \
    cp /tmp/gh_${GH_VERSION#v}_linux_amd64/bin/gh /usr/local/bin/gh && chmod +x /usr/local/bin/gh && \
    mv /usr/local/bin/gh /usr/local/bin/.gh-real && \
    rm -rf /tmp/gh* && \
    # github-mcp-server -- GitHub MCP server (native PR/issue/action tools for Gemini + Claude CLIs)
    curl -sL https://github.com/github/github-mcp-server/releases/latest/download/github-mcp-server_Linux_x86_64.tar.gz \
      -o /tmp/mcp.tar.gz && tar -xzf /tmp/mcp.tar.gz -C /tmp/ && \
    cp /tmp/github-mcp-server /usr/local/bin/github-mcp-server && chmod +x /usr/local/bin/github-mcp-server && \
    rm -rf /tmp/mcp* /tmp/github-mcp-server* && \
    # glab -- GitLab CLI (MR/PR status, pipeline runs, issue management)
    GLAB_VERSION=$(curl -sL https://gitlab.com/api/v4/projects/34675721/releases | \
      jq -r '.[0].tag_name') && \
    curl -sL "https://gitlab.com/gitlab-org/cli/-/releases/${GLAB_VERSION}/downloads/glab_${GLAB_VERSION#v}_linux_amd64.tar.gz" \
      -o /tmp/glab.tar.gz && mkdir -p /tmp/glab && tar -xzf /tmp/glab.tar.gz -C /tmp/glab && \
    cp /tmp/glab/bin/glab /usr/local/bin/glab && chmod +x /usr/local/bin/glab && \
    rm -rf /tmp/glab* && \
    # flux -- Flux CD CLI (HelmReleases, Kustomizations, GitRepositories)
    FLUX_VERSION=$(curl -sL https://api.github.com/repos/fluxcd/flux2/releases/latest | grep '"tag_name"' | cut -d'"' -f4 | tr -d v) && \
    curl -sL "https://github.com/fluxcd/flux2/releases/download/v${FLUX_VERSION}/flux_${FLUX_VERSION}_linux_amd64.tar.gz" -o /tmp/flux_${FLUX_VERSION}_linux_amd64.tar.gz && \
    curl -sL "https://github.com/fluxcd/flux2/releases/download/v${FLUX_VERSION}/flux_${FLUX_VERSION}_checksums.txt" -o /tmp/flux_checksums.txt && \
    cd /tmp && grep "flux_${FLUX_VERSION}_linux_amd64.tar.gz" flux_checksums.txt | sha256sum -c && \
    tar -xz -C /usr/local/bin/ -f /tmp/flux_${FLUX_VERSION}_linux_amd64.tar.gz flux && \
    rm -f /tmp/flux_${FLUX_VERSION}_linux_amd64.tar.gz /tmp/flux_checksums.txt && \
    # Verify all CLIs installed
    oc version --client && argocd version --client && kargo version && tkn version && \
    helm version --short && kustomize version && jq --version && yq --version && \
    .gh-real --version && github-mcp-server --help | head -1 && \
    glab --version && flux --version

# GitLab MCP server: provided by glab CLI (`glab mcp serve`), no separate npm package needed.
# The deprecated @modelcontextprotocol/server-gitlab has broken schemas -- glab is the replacement.

# Install Claude Code CLI (for agents using Claude models via Vertex AI)
RUN npm install -g @anthropic-ai/claude-code@latest && \
    ln -sf "$(npm prefix -g)/bin/claude" /usr/local/bin/claude && \
    /usr/local/bin/claude --version || echo "Claude CLI linked"

# Install Antigravity CLI (agy) with strict SHA512 verification (maintained via scripts/update-agy.sh and CI)
ARG AGY_VERSION="1.3.3"
ARG AGY_URL="https://storage.googleapis.com/antigravity-public/antigravity-cli/1.3.3-5524738307653632/linux-x64/cli_linux_x64.tar.gz"
ARG AGY_SHA512="abe3ddf5cf30d3adaa586acf505221aa19702f5ca71af3c8b1f9b1a5976bd8e5c151c41ea33b39c41675d25843462a3e8c382c054f580e9d7e1688919d3b5110"
RUN curl -fsSL "${AGY_URL}" -o /tmp/agy.tar.gz && \
    echo "${AGY_SHA512}  /tmp/agy.tar.gz" | sha512sum -c - && \
    tar -xz -C /usr/local/bin -f /tmp/agy.tar.gz antigravity && \
    chmod 0755 /usr/local/bin/antigravity && \
    ln -sf /usr/local/bin/antigravity /usr/local/bin/agy && \
    rm -f /tmp/agy.tar.gz && \
    /usr/local/bin/agy --help >/dev/null

# Install ArgoCD MCP server (native ArgoCD tools for Gemini + Claude CLIs, replaces CLI session auth)
RUN npm install -g argocd-mcp@latest && \
    ln -sf "$(npm prefix -g)/bin/argocd-mcp" /usr/local/bin/argocd-mcp && \
    /usr/local/bin/argocd-mcp --help 2>&1 | head -1 || echo "argocd-mcp installed"

# K8s MCP server (read-only remote cluster inspection: PipelineRuns, pod logs, events)
# Native Go binary via npm wrapper -- direct K8s API interaction, no kubectl dependency
# Pinned to 0.1.3: v0.1.3 removed --kubeconfig/--read-only/--toolsets CLI flags in favor of --config <file.toml>
# (explicit exception to :latest policy; re-run build-time TOML MCP handshake check below before bumping).
ARG KUBERNETES_MCP_SERVER_VERSION=0.1.3
RUN npm install -g "kubernetes-mcp-server@${KUBERNETES_MCP_SERVER_VERSION}" && \
    ln -sf "$(npm prefix -g)/bin/kubernetes-mcp-server" /usr/local/bin/kubernetes-mcp-server && \
    kubernetes-mcp-server --version

# Playwright MCP server (headless browser automation via accessibility snapshots)
# Agents can navigate, click, fill forms, take screenshots, monitor network -- no vision model needed
# PLAYWRIGHT_BROWSERS_PATH: shared location so chromium installed by root is found by non-root USER 1001
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers
RUN npm install -g @playwright/mcp@latest && \
    ln -sf "$(npm prefix -g)/bin/playwright-mcp" /usr/local/bin/playwright-mcp && \
    npx @playwright/mcp@latest --help 2>&1 | head -1 || echo "playwright-mcp installed"

# Install skopeo (container image inspection -- no daemon required)
RUN dnf install -y skopeo && dnf clean all && skopeo --version

# Install security scanning tools (vulnerability analysis, SBOM generation, signature verification)
RUN \
    curl -sfL https://raw.githubusercontent.com/aquasecurity/trivy/main/contrib/install.sh | sh -s -- -b /usr/local/bin && \
    curl -sSfL https://raw.githubusercontent.com/anchore/grype/main/install.sh | sh -s -- -b /usr/local/bin && \
    curl -sSfL https://raw.githubusercontent.com/anchore/syft/main/install.sh | sh -s -- -b /usr/local/bin && \
    curl -sL https://github.com/sigstore/cosign/releases/latest/download/cosign-linux-amd64 \
      -o /usr/local/bin/cosign && chmod +x /usr/local/bin/cosign && \
    trivy --version && grype version && syft version && cosign version

# Install oras CLI (OCI artifact push/pull/discover for registry operations)
# Downloads binary + checksums file, verifies SHA256 before moving to PATH
RUN ORAS_VERSION=$(curl -sL https://api.github.com/repos/oras-project/oras/releases/latest | grep '"tag_name"' | cut -d'"' -f4 | tr -d v) && \
    curl -sL "https://github.com/oras-project/oras/releases/download/v${ORAS_VERSION}/oras_${ORAS_VERSION}_linux_amd64.tar.gz" -o /tmp/oras_${ORAS_VERSION}_linux_amd64.tar.gz && \
    curl -sL "https://github.com/oras-project/oras/releases/download/v${ORAS_VERSION}/oras_${ORAS_VERSION}_checksums.txt" -o /tmp/oras_checksums.txt && \
    cd /tmp && grep "oras_${ORAS_VERSION}_linux_amd64.tar.gz$" oras_checksums.txt | sha256sum -c && \
    tar -xz -C /usr/local/bin/ -f /tmp/oras_${ORAS_VERSION}_linux_amd64.tar.gz oras && \
    rm -f /tmp/oras_${ORAS_VERSION}_linux_amd64.tar.gz /tmp/oras_checksums.txt && \
    oras version

# Install Python 3.12 + pip + test tools (QE agent needs pytest/httpx)
# Also install Chromium deps for Playwright headless browser testing
RUN dnf install -y \
    python3.12 python3.12-pip \
    nss atk at-spi2-atk cups-libs libdrm libXcomposite libXdamage \
    libXrandr mesa-libgbm pango alsa-lib libxkbcommon \
    && dnf clean all && \
    ln -sf /usr/bin/python3.12 /usr/local/bin/python3 && \
    ln -sf /usr/bin/python3.12 /usr/local/bin/python && \
    python3 -m pip install pytest httpx pip-audit pyyaml ruff jsonschema && \
    ln -sf "$(python3 -c 'import sysconfig; print(sysconfig.get_path("scripts"))')/pip" /usr/local/bin/pip && \
    ln -sf /usr/local/bin/pip /usr/local/bin/pip3 && \
    python3 --version && python3 -m pytest --version && \
    npm install -g playwright@latest && \
    npx playwright install chromium && \
    chmod -R o+rx $PLAYWRIGHT_BROWSERS_PATH && \
    npx playwright --version

# Create app directory
WORKDIR /app

# Copy package.json and install dependencies (jsonwebtoken for GitHub App auth)
COPY package.json .
RUN npm install --omit=dev

# Copy server code (modular -- entrypoint + modules + MCP servers + storage recycler)
COPY *.js ./
COPY subreaper.py /app/subreaper.py

# Verify jenkins-mcp.js's exported TOOLS array still matches the tool-name
# contract that server.js/ws-*.js role gating depends on (jenkins_trigger_build,
# jenkins_get_build_status, jenkins_get_recent_builds). This check MUST hard-fail
# the build -- a soft check here would let a tool rename ship silently unverified.
# Replaces the old @kud/mcp-jenkins upstream-contract verification RUN step
# removed when that npm dependency was dropped for this local server.
RUN node -e " \
      const { TOOLS } = require('./jenkins-mcp.js'); \
      const expected = ['jenkins_trigger_build', 'jenkins_get_build_status', 'jenkins_get_recent_builds']; \
      const names = (TOOLS || []).map((t) => t.name); \
      const missing = expected.filter((n) => !names.includes(n)); \
      if (missing.length > 0) { \
        console.error('FATAL: jenkins-mcp.js TOOLS array missing expected tool(s): ' + missing.join(', ') + ' -- build must not proceed'); \
        process.exit(1); \
      } \
      console.log('jenkins-mcp.js tool contract verified'); \
    "

# Verify kubernetes-mcp-server TOML config parsing and read_only enforcement at build time.
# Spawns the real binary against a dummy offline kubeconfig using writeRemoteK8sMcpConfig/buildRemoteK8sMcpToml,
# verifies read-only tools (tekton_pipelinerun_diagnose, resources_list) all carry readOnlyHint === true,
# confirms read_only = false exposes mutating tools (resources_delete, pods_exec), and cleans up /tmp.
RUN node -e " \
      const fs = require('fs'); \
      const os = require('os'); \
      const path = require('path'); \
      const { spawn } = require('child_process'); \
      const { writeRemoteK8sMcpConfig, buildRemoteK8sMcpToml } = require('./credentials.js'); \
      function listTools(tomlPath) { \
        return new Promise((resolve, reject) => { \
          const child = spawn('kubernetes-mcp-server', ['--config', tomlPath], { stdio: ['pipe', 'pipe', 'pipe'] }); \
          let buf = ''; \
          let stderr = ''; \
          let settled = false; \
          const finish = (err, res) => { \
            if (settled) return; \
            settled = true; \
            clearTimeout(timer); \
            try { child.kill('SIGKILL'); } catch {} \
            if (err) reject(err); else resolve(res); \
          }; \
          const timer = setTimeout(() => finish(new Error('MCP handshake timed out; stderr=' + stderr)), 15000); \
          child.stderr.on('data', (c) => { stderr += c.toString(); }); \
          child.on('error', (err) => finish(err)); \
          child.on('exit', (code) => { \
            if (!settled) finish(new Error('MCP server exited early (' + code + '); stderr=' + stderr)); \
          }); \
          child.stdout.on('data', (chunk) => { \
            buf += chunk.toString(); \
            const lines = buf.split('\\n'); \
            buf = lines.pop(); \
            for (const line of lines) { \
              if (!line.trim()) continue; \
              let msg; \
              try { msg = JSON.parse(line); } catch { continue; } \
              if (msg.id === 1) { \
                child.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\\n'); \
                child.stdin.write(JSON.stringify({ jsonrpc: '2.0', id: 2, method: 'tools/list', params: {} }) + '\\n'); \
              } else if (msg.id === 2) { \
                if (msg.error) return finish(new Error('tools/list error: ' + JSON.stringify(msg.error))); \
                return finish(null, (msg.result && msg.result.tools) || []); \
              } \
            } \
          }); \
          child.stdin.write(JSON.stringify({ \
            jsonrpc: '2.0', id: 1, method: 'initialize', \
            params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'build-check', version: '1.0.0' } }, \
          }) + '\\n'); \
        }); \
      } \
      (async () => { \
        const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'k8s-mcp-build-check-')); \
        try { \
          const kcPath = path.join(tmpDir, 'kubeconfig'); \
          fs.writeFileSync(kcPath, [ \
            'apiVersion: v1', \
            'kind: Config', \
            'clusters:', \
            '- name: test', \
            '  cluster:', \
            '    server: https://127.0.0.1:6443', \
            'contexts:', \
            '- name: test', \
            '  context:', \
            '    cluster: test', \
            '    user: test', \
            'current-context: test', \
            'users:', \
            '- name: test', \
            '  user:', \
            '    token: dummy-token', \
            '', \
          ].join('\\n')); \
          const cfgDir = path.join(tmpDir, 'cfg'); \
          const roDesc = writeRemoteK8sMcpConfig({ name: 'buildcheck', kubeconfigPath: kcPath, configDir: cfgDir }); \
          const roTools = await listTools(roDesc.args[1]); \
          if (!Array.isArray(roTools) || roTools.length === 0) throw new Error('read_only tools/list returned empty'); \
          const roNames = roTools.map((t) => t.name); \
          for (const req of ['tekton_pipelinerun_diagnose', 'resources_list']) { \
            if (!roNames.includes(req)) throw new Error('Missing expected read-only tool: ' + req); \
          } \
          const nonRo = roTools.filter((t) => !(t.annotations && t.annotations.readOnlyHint === true)); \
          if (nonRo.length > 0) throw new Error('Non-readOnly tool(s) exposed under read_only=true: ' + nonRo.map((t) => t.name).join(', ')); \
          const rwTomlPath = path.join(tmpDir, 'rw.toml'); \
          fs.writeFileSync(rwTomlPath, buildRemoteK8sMcpToml({ kubeconfigPath: kcPath }).replace('read_only = true', 'read_only = false')); \
          const rwTools = await listTools(rwTomlPath); \
          const rwNames = rwTools.map((t) => t.name); \
          for (const mut of ['resources_delete', 'pods_exec']) { \
            if (!rwNames.includes(mut)) throw new Error('Expected mutating tool missing under read_only=false: ' + mut); \
          } \
          console.log('kubernetes-mcp-server TOML + read_only contract verified (' + roTools.length + ' read-only tools, ' + rwTools.length + ' rw tools)'); \
        } finally { \
          fs.rmSync(tmpDir, { recursive: true, force: true }); \
        } \
      })().catch((err) => { console.error('FATAL:', err.message); process.exit(1); }); \
    "

# Install agent-to-FRIDAY callback scripts (sendResults + sendMessage symlink)
COPY sendResults.sh /usr/local/bin/sendResults
RUN chmod +x /usr/local/bin/sendResults && \
    ln -s /usr/local/bin/sendResults /usr/local/bin/sendMessage

# Install agent-to-manager callback script (huddleSendMessage -- team communication)
COPY huddleSendMessage.sh /usr/local/bin/huddleSendMessage
RUN chmod +x /usr/local/bin/huddleSendMessage

# Install multi-org GitHub credential helpers (gh-wrapper.sh wraps gh CLI, git-credential-darwin for git)
COPY gh-wrapper.sh /usr/local/bin/gh
COPY git-credential-darwin /app/git-credential-darwin
RUN chmod +x /usr/local/bin/gh /app/git-credential-darwin

# Install CLI hooks (team inbox + cluster context + exit gate + mutation validation)
COPY hooks/check-inbox.sh /app/hooks/check-inbox.sh
COPY hooks/cluster-context.sh /app/hooks/cluster-context.sh
COPY hooks/common-patterns.sh /app/hooks/common-patterns.sh
COPY hooks/require-results.sh /app/hooks/require-results.sh
COPY hooks/validate-mutations.sh /app/hooks/validate-mutations.sh
COPY hooks/merge-guard.js /app/hooks/merge-guard.js
COPY hooks/shell-parse.js /app/hooks/shell-parse.js
COPY hooks/merge-guard-api.js /app/hooks/merge-guard-api.js
RUN chmod +x /app/hooks/check-inbox.sh /app/hooks/cluster-context.sh \
    /app/hooks/require-results.sh /app/hooks/validate-mutations.sh

# Verify vcs-mcp.js loads cleanly and exports all 7 DarwinVCS tools (after hooks/merge-guard-api.js is copied).
RUN node -e " \
      const { TOOLS } = require('./vcs-mcp.js'); \
      const expected = ['get_pr_summary', 'list_pr_comments', 'post_pr_comment', 'reply_to_review_comment', 'get_mr_summary', 'list_mr_notes', 'post_mr_note']; \
      const names = (TOOLS || []).map((t) => t.name); \
      const missing = expected.filter((n) => !names.includes(n)); \
      if (names.length !== expected.length || missing.length > 0) { \
        console.error('FATAL: vcs-mcp.js TOOLS mismatch (expected ' + expected.join(', ') + '; got ' + names.join(', ') + ')'); \
        process.exit(1); \
      } \
      console.log('vcs-mcp.js tool contract verified (7 tools)'); \
    "

# Verify all relative requires in copied .js files resolve at build time.
# Prevents MODULE_NOT_FOUND runtime crashloops if a module dependency is omitted.
RUN node -e " \
      const fs = require('fs'); \
      const files = fs.readdirSync('.').filter(f => f.endsWith('.js')); \
      for (const f of files) { \
        const content = fs.readFileSync(f, 'utf8'); \
        const matches = [...content.matchAll(/require\\(['\"](\\.\\/[^'\"]+)['\"]\\)/g)]; \
        for (const [_, req] of matches) { \
          try { require.resolve(req); } \
          catch (e) { console.error('FATAL in ' + f + ': ' + e.message); process.exit(1); } \
        } \
      } \
      console.log('All local module requires verified successfully (' + files.length + ' files)'); \
    "

# Create CLI config directories (rules come from ConfigMap mount)
RUN mkdir -p /home/default/.gemini/config /home/default/.gemini/antigravity && \
    mkdir -p /home/default/.claude && \
    ln -sf /home/default/.gemini/config/mcp_config.json /home/default/.gemini/antigravity/mcp_config.json && \
    chown -R 1001:0 /home/default/.gemini && \
    chmod -R g=u /home/default/.gemini

# Install Darwin agent skills (shared skills, symlinked into both CLIs)
# Gemini: ~/.gemini/skills/  Claude: ~/.claude/skills/
COPY skills/ /home/default/.gemini/skills/
RUN mkdir -p /home/default/.claude/skills && \
    for skill in /home/default/.gemini/skills/*/; do \
      ln -s "$skill" /home/default/.claude/skills/"$(basename "$skill")"; \
    done

# Install Claude subagent definitions (code review reviewers) -- Claude-only, no Gemini equivalent
COPY agents/ /home/default/.claude/agents/
COPY hooks/validate-reviewer-bash.sh /app/hooks/validate-reviewer-bash.sh
RUN chmod +x /app/hooks/validate-reviewer-bash.sh && \
    for f in /app/hooks/common-patterns.sh /app/hooks/validate-mutations.sh /app/hooks/validate-reviewer-bash.sh; do bash -n "$f" || exit 1; done

# Native Claude Code permission files (engine-enforced permissions.deny), applied per-role
# via --settings in cli-executor.js -- NOT baked into a shared ~/.claude/settings.json, since
# this image runs every role (sysadmin/developer need to commit/push; only specific roles
# get a restrictive file here).
COPY claude-settings/ /app/claude-settings/

# Create non-root user directories
RUN mkdir -p /home/default /data/gitops && \
    chown -R 1001:0 /home/default /app /data && \
    chmod -R g=u /home/default /app /data

# Re-tighten the three artifacts enforcing code_reviewer's read-only guarantee:
# root:0-owned, mode 0550 (r-x for owner AND group, nothing for other). MUST run
# AFTER the broader chown/chmod above, which grants 1001:0 group-write via `g=u` --
# reversing that order would make these writable again for the runtime UID. The
# runtime USER 1001 has no /etc/passwd entry, so its primary GID defaults to 0,
# matching the GROUP permission bits (r-x) here, not owner -- it can read+execute
# but never WRITE. This closes the "compromise once, disable forever" root cause: a
# write primitive that slips past validate-reviewer-bash.sh (e.g. an undiscovered
# future bypass) can no longer overwrite/truncate the hook, the permissions file, or
# (the codereview-caught gap) the reviewer subagent definitions themselves -- the
# agents/ directory carries each subagent's `tools:` allowlist and `hooks:` wiring;
# leaving it group-writable would let a compromised session permanently disable
# layers 1+3 for the rest of the pod's lifetime by editing those files directly.
#
# Target the ENCLOSING DIRECTORY for the hook (/app/hooks), not just the file inside
# it -- codereview caught (and this was empirically reproduced) that hardening only
# the leaf file leaves its parent directory writable, and directory-entry create/
# delete is governed by the PARENT's write bit, independent of the child file's own
# permissions: `rm /app/hooks/validate-reviewer-bash.sh` only needs write on
# /app/hooks, not on the file itself. /app/claude-settings and
# /home/default/.claude/agents don't have this gap because they were already
# targeted as directories (their own entries become 0550 too, and removing a
# non-empty directory whose entries can't be individually unlinked fails closed).
# /app/hooks also contains check-inbox.sh/cluster-context.sh (unrelated, non-
# security-critical CLI hooks) -- hardening the whole directory after they're
# already copied in is safe since neither needs further writes at runtime.
RUN chown -R root:0 /app/hooks /app/claude-settings /home/default/.claude/agents /app/subreaper.py && \
    chmod -R 0550 /app/hooks /app/claude-settings /home/default/.claude/agents /app/subreaper.py

RUN /usr/local/bin/python3 -I -S /app/subreaper.py node -e "process.exit(3)"; test $? -eq 3

# Switch to non-root user
USER 1001
ENV HOME=/home/default

# Expose sidecar port
EXPOSE 9090

# Run the HTTP wrapper server
CMD ["/usr/local/bin/python3", "-I", "-S", "/app/subreaper.py", "node", "server.js"]
