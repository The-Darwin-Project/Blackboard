// gemini-sidecar/tests/test_remote_k8s_mcp.js
// @ai-rules:
// 1. [Constraint]: Test-only file for buildRemoteK8sMcpToml(), writeRemoteK8sMcpConfig(), and setupRemoteK8sMCPs().
// 2. [Pattern]: Uses node:test + node:assert with real temp directories and stubbed cli-setup writers.
// 3. [Gotcha]: credentials.js destructures cli-setup and child_process exports at require time, so stub them before freshRequire().

const { describe, it, beforeEach, afterEach } = require('node:test');
const assert = require('node:assert/strict');
const childProcess = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const CREDENTIALS_PATH = path.resolve(__dirname, '..', 'credentials.js');
const CLI_SETUP_PATH = path.resolve(__dirname, '..', 'cli-setup.js');

function freshRequire(modulePath) {
  const resolved = require.resolve(modulePath);
  delete require.cache[resolved];
  return require(resolved);
}

function clearModuleCache() {
  for (const modulePath of [CREDENTIALS_PATH, CLI_SETUP_PATH]) {
    const resolved = require.resolve(modulePath);
    delete require.cache[resolved];
  }
}

function withMockedCliSetup(stubs, fn) {
  const resolved = require.resolve(CLI_SETUP_PATH);
  const saved = require.cache[resolved];
  require.cache[resolved] = {
    id: resolved,
    filename: resolved,
    loaded: true,
    exports: stubs,
  };
  try {
    return fn();
  } finally {
    delete require.cache[resolved];
    if (saved) require.cache[resolved] = saved;
  }
}

describe('buildRemoteK8sMcpToml', () => {
  it('renders valid read-only TOML for a normal kubeconfigPath', () => {
    const { buildRemoteK8sMcpToml } = freshRequire(CREDENTIALS_PATH);
    const toml = buildRemoteK8sMcpToml({ kubeconfigPath: '/secrets/remote-clusters/konflux/kubeconfig' });
    assert.equal(
      toml,
      'read_only = true\nkubeconfig = "/secrets/remote-clusters/konflux/kubeconfig"\ntoolsets = ["core", "config", "tekton"]\n'
    );
  });

  it('escapes DEL (0x7f) as \\u007f in TOML basic strings', () => {
    const { buildRemoteK8sMcpToml } = freshRequire(CREDENTIALS_PATH);
    const toml = buildRemoteK8sMcpToml({ kubeconfigPath: '/tmp/kc\x7fname' });
    assert.match(toml, /^kubeconfig = "\/tmp\/kc\\u007fname"$/m);
  });

  it('throws on empty or non-string kubeconfigPath', () => {
    const { buildRemoteK8sMcpToml } = freshRequire(CREDENTIALS_PATH);
    for (const bad of ['', null, undefined, 123, {}]) {
      assert.throws(() => buildRemoteK8sMcpToml({ kubeconfigPath: bad }), /Invalid kubeconfigPath/);
    }
  });

  it('throws on unpaired UTF-16 surrogates', () => {
    const { buildRemoteK8sMcpToml } = freshRequire(CREDENTIALS_PATH);
    for (const bad of ['\uD800', 'a\uDC00b', 'prefix\uDBFF']) {
      assert.throws(() => buildRemoteK8sMcpToml({ kubeconfigPath: bad }), /surrogate/);
    }
  });
});

describe('writeRemoteK8sMcpConfig', () => {
  let tmpRoot;

  beforeEach(() => {
    clearModuleCache();
    tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'darwin-write-k8s-'));
  });

  afterEach(() => {
    clearModuleCache();
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  });

  it('creates configDir with 0o700, writes TOML with 0o600, and leaves no *.tmp.* files', () => {
    const configDir = path.join(tmpRoot, 'nested', 'k8s-mcp');
    const kubeconfigPath = path.join(tmpRoot, 'kubeconfig');
    fs.writeFileSync(kubeconfigPath, 'apiVersion: v1\nkind: Config\n');

    let desc;
    withMockedCliSetup(
      {
        resolveCommand: (bin) => `/usr/local/bin/${bin}`,
        writeClaudeMcpServer: () => {},
        writeAgyMcpServer: () => {},
      },
      () => {
        const { writeRemoteK8sMcpConfig } = freshRequire(CREDENTIALS_PATH);
        desc = writeRemoteK8sMcpConfig({ name: 'konflux', kubeconfigPath, configDir });
      }
    );

    assert.equal(desc.command, '/usr/local/bin/kubernetes-mcp-server');
    assert.deepEqual(desc.args, ['--config', path.join(configDir, 'k8s-mcp-konflux.toml')]);
    assert.equal(fs.statSync(configDir).mode & 0o777, 0o700);
    assert.equal(fs.statSync(desc.args[1]).mode & 0o777, 0o600);
    const entries = fs.readdirSync(configDir);
    assert.deepEqual(entries, ['k8s-mcp-konflux.toml']);
  });

  it('produces collision-free filenames for names that normalize identically (prod.us vs prod_us)', () => {
    const configDir = path.join(tmpRoot, 'cfg');
    const kc1 = path.join(tmpRoot, 'kc1');
    const kc2 = path.join(tmpRoot, 'kc2');

    let desc1;
    let desc2;
    withMockedCliSetup(
      {
        resolveCommand: (bin) => `/usr/local/bin/${bin}`,
        writeClaudeMcpServer: () => {},
        writeAgyMcpServer: () => {},
      },
      () => {
        const { writeRemoteK8sMcpConfig } = freshRequire(CREDENTIALS_PATH);
        desc1 = writeRemoteK8sMcpConfig({ name: 'prod.us', kubeconfigPath: kc1, configDir });
        desc2 = writeRemoteK8sMcpConfig({ name: 'prod_us', kubeconfigPath: kc2, configDir });
      }
    );

    assert.notEqual(desc1.args[1], desc2.args[1]);
    assert.ok(fs.existsSync(desc1.args[1]));
    assert.ok(fs.existsSync(desc2.args[1]));
    assert.match(fs.readFileSync(desc1.args[1], 'utf8'), /kc1/);
    assert.match(fs.readFileSync(desc2.args[1], 'utf8'), /kc2/);
  });

  it('throws on invalid cluster names', () => {
    const configDir = path.join(tmpRoot, 'cfg');
    const { writeRemoteK8sMcpConfig } = freshRequire(CREDENTIALS_PATH);
    for (const bad of ['', '.', '..', '../x', 'a/b', 'a\\b', null, undefined]) {
      assert.throws(() => writeRemoteK8sMcpConfig({ name: bad, kubeconfigPath: '/tmp/kc', configDir }), /Invalid cluster name/);
    }
  });

  it('atomically replaces an existing config via O_EXCL temp write without leftover temp files', () => {
    const configDir = path.join(tmpRoot, 'cfg');
    const { writeRemoteK8sMcpConfig } = freshRequire(CREDENTIALS_PATH);
    const first = writeRemoteK8sMcpConfig({ name: 'konflux', kubeconfigPath: '/tmp/kc-v1', configDir });
    const second = writeRemoteK8sMcpConfig({ name: 'konflux', kubeconfigPath: '/tmp/kc-v2', configDir });
    assert.equal(first.args[1], second.args[1]);
    assert.match(fs.readFileSync(second.args[1], 'utf8'), /kc-v2/);
    assert.deepEqual(fs.readdirSync(configDir), ['k8s-mcp-konflux.toml']);
  });
});

describe('setupRemoteK8sMCPs', () => {
  let tmpRoot;
  let clustersDir;
  let metaDir;
  let configDir;

  beforeEach(() => {
    clearModuleCache();
    tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'darwin-remote-k8s-'));
    clustersDir = path.join(tmpRoot, 'secrets');
    metaDir = path.join(tmpRoot, 'meta');
    configDir = path.join(tmpRoot, 'config');
    fs.mkdirSync(clustersDir, { recursive: true });
    fs.mkdirSync(metaDir, { recursive: true });
    fs.mkdirSync(configDir, { recursive: true });
  });

  afterEach(() => {
    clearModuleCache();
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  });

  it('registers K8s_<name> with --config TOML file for both claude and agy without removed v0.1.3 CLI flags', () => {
    const konfluxDir = path.join(clustersDir, 'konflux');
    fs.mkdirSync(konfluxDir, { recursive: true });
    const kubeconfigPath = path.join(konfluxDir, 'kubeconfig');
    fs.writeFileSync(kubeconfigPath, 'apiVersion: v1\nkind: Config\n');
    fs.writeFileSync(
      path.join(metaDir, 'konflux.json'),
      JSON.stringify({ name: 'konflux', displayName: 'Konflux', namespaces: ['v4-21-openshift-virtualization-tenant'] })
    );

    const claudeCalls = [];
    const agyCalls = [];

    withMockedCliSetup(
      {
        resolveCommand: (bin) => `/usr/local/bin/${bin}`,
        writeClaudeMcpServer: (name, cfg) => claudeCalls.push({ name, cfg }),
        writeAgyMcpServer: (name, cfg) => agyCalls.push({ name, cfg }),
      },
      () => {
        const { setupRemoteK8sMCPs } = freshRequire(CREDENTIALS_PATH);
        setupRemoteK8sMCPs({ clustersDir, metaDir, configDir });
      }
    );

    assert.equal(claudeCalls.length, 1);
    assert.equal(agyCalls.length, 1);
    assert.equal(claudeCalls[0].name, 'K8s_konflux');
    assert.equal(agyCalls[0].name, 'K8s_konflux');
    assert.deepEqual(claudeCalls[0].cfg, agyCalls[0].cfg);

    const { command, args } = claudeCalls[0].cfg;
    assert.equal(command, '/usr/local/bin/kubernetes-mcp-server');
    assert.equal(args.length, 2);
    assert.equal(args[0], '--config');

    const tomlPath = args[1];
    assert.ok(tomlPath.startsWith(configDir), `Expected TOML path under ${configDir}, got ${tomlPath}`);
    assert.ok(fs.existsSync(tomlPath), `Expected TOML config file at ${tomlPath}`);

    const toml = fs.readFileSync(tomlPath, 'utf8');
    assert.match(toml, /^read_only\s*=\s*true$/m);
    assert.match(toml, new RegExp(`^kubeconfig\\s*=\\s*${JSON.stringify(kubeconfigPath).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`, 'm'));
    assert.match(toml, /^toolsets\s*=\s*\["core",\s*"config",\s*"tekton"\]$/m);

    // Ensure removed v0.1.3 flags are never passed
    assert.ok(!args.includes('--kubeconfig'));
    assert.ok(!args.includes('--read-only'));
    assert.ok(!args.includes('--toolsets'));
  });

  it('is idempotent on repeated calls and leaves a single .toml with zero .tmp.* files', () => {
    const konfluxDir = path.join(clustersDir, 'konflux');
    fs.mkdirSync(konfluxDir, { recursive: true });
    fs.writeFileSync(path.join(konfluxDir, 'kubeconfig'), 'apiVersion: v1\nkind: Config\n');

    const claudeCalls = [];
    withMockedCliSetup(
      {
        resolveCommand: (bin) => `/usr/local/bin/${bin}`,
        writeClaudeMcpServer: (name, cfg) => claudeCalls.push({ name, cfg }),
        writeAgyMcpServer: () => {},
      },
      () => {
        const { setupRemoteK8sMCPs } = freshRequire(CREDENTIALS_PATH);
        setupRemoteK8sMCPs({ clustersDir, metaDir, configDir });
        setupRemoteK8sMCPs({ clustersDir, metaDir, configDir });
      }
    );

    assert.equal(claudeCalls.length, 2);
    assert.deepEqual(fs.readdirSync(configDir), ['k8s-mcp-konflux.toml']);
  });

  it('returns cleanly without throwing when clustersDir is missing or not a directory', () => {
    const fileAsDir = path.join(tmpRoot, 'not-a-dir');
    fs.writeFileSync(fileAsDir, 'x');

    withMockedCliSetup(
      {
        resolveCommand: (bin) => `/usr/local/bin/${bin}`,
        writeClaudeMcpServer: () => { throw new Error('should not be called'); },
        writeAgyMcpServer: () => { throw new Error('should not be called'); },
      },
      () => {
        const { setupRemoteK8sMCPs } = freshRequire(CREDENTIALS_PATH);
        assert.doesNotThrow(() => setupRemoteK8sMCPs({ clustersDir: path.join(tmpRoot, 'missing'), metaDir, configDir }));
        assert.doesNotThrow(() => setupRemoteK8sMCPs({ clustersDir: fileAsDir, metaDir, configDir }));
      }
    );
  });

  it('skips entries without a kubeconfig file', () => {
    fs.mkdirSync(path.join(clustersDir, 'empty-cluster'), { recursive: true });
    fs.writeFileSync(path.join(clustersDir, 'stray-file'), 'ignored');

    const claudeCalls = [];
    withMockedCliSetup(
      {
        resolveCommand: (bin) => `/usr/local/bin/${bin}`,
        writeClaudeMcpServer: (name, cfg) => claudeCalls.push({ name, cfg }),
        writeAgyMcpServer: () => {},
      },
      () => {
        const { setupRemoteK8sMCPs } = freshRequire(CREDENTIALS_PATH);
        setupRemoteK8sMCPs({ clustersDir, metaDir, configDir });
      }
    );

    assert.equal(claudeCalls.length, 0);
  });

  it('clears stale K8s_<name> registrations fail-closed on TOML write failure and still registers KubeArchive_<name>', (t) => {
    const konfluxDir = path.join(clustersDir, 'konflux');
    fs.mkdirSync(konfluxDir, { recursive: true });
    fs.writeFileSync(path.join(konfluxDir, 'kubeconfig'), 'apiVersion: v1\nkind: Config\n');
    fs.writeFileSync(
      path.join(metaDir, 'konflux.json'),
      JSON.stringify({ name: 'konflux', kubearchiveUrl: 'https://kubearchive.example.com' })
    );

    // Force writeRemoteK8sMcpConfig to fail by making configDir a regular file
    const brokenConfigDir = path.join(tmpRoot, 'config-file');
    fs.writeFileSync(brokenConfigDir, 'not-a-dir');

    t.mock.method(childProcess, 'execFileSync', () => 'static-ka-token\n');

    const claudeWrites = [];
    const agyWrites = [];
    const claudeRemoves = [];
    const agyRemoves = [];

    withMockedCliSetup(
      {
        resolveCommand: (bin) => `/usr/local/bin/${bin}`,
        writeClaudeMcpServer: (name, cfg) => claudeWrites.push({ name, cfg }),
        writeAgyMcpServer: (name, cfg) => agyWrites.push({ name, cfg }),
        removeClaudeMcpServer: (name) => claudeRemoves.push(name),
        removeAgyMcpServer: (name) => agyRemoves.push(name),
      },
      () => {
        const { setupRemoteK8sMCPs } = freshRequire(CREDENTIALS_PATH);
        setupRemoteK8sMCPs({ clustersDir, metaDir, configDir: brokenConfigDir });
      }
    );

    assert.deepEqual(claudeRemoves, ['K8s_konflux']);
    assert.deepEqual(agyRemoves, ['K8s_konflux']);
    assert.deepEqual(claudeWrites.map((c) => c.name), ['KubeArchive_konflux']);
    assert.deepEqual(agyWrites.map((c) => c.name), ['KubeArchive_konflux']);
  });

  it('isolates partial MCP writer failures so agy still registers if claude fails and vice versa', () => {
    const konfluxDir = path.join(clustersDir, 'konflux');
    fs.mkdirSync(konfluxDir, { recursive: true });
    fs.writeFileSync(path.join(konfluxDir, 'kubeconfig'), 'apiVersion: v1\nkind: Config\n');

    const agyCalls = [];
    withMockedCliSetup(
      {
        resolveCommand: (bin) => `/usr/local/bin/${bin}`,
        writeClaudeMcpServer: () => { throw new Error('claude write boom'); },
        writeAgyMcpServer: (name, cfg) => agyCalls.push({ name, cfg }),
      },
      () => {
        const { setupRemoteK8sMCPs } = freshRequire(CREDENTIALS_PATH);
        setupRemoteK8sMCPs({ clustersDir, metaDir, configDir });
      }
    );
    assert.equal(agyCalls.length, 1);
    assert.equal(agyCalls[0].name, 'K8s_konflux');

    clearModuleCache();
    const claudeCalls = [];
    withMockedCliSetup(
      {
        resolveCommand: (bin) => `/usr/local/bin/${bin}`,
        writeClaudeMcpServer: (name, cfg) => claudeCalls.push({ name, cfg }),
        writeAgyMcpServer: () => { throw new Error('agy write boom'); },
      },
      () => {
        const { setupRemoteK8sMCPs } = freshRequire(CREDENTIALS_PATH);
        setupRemoteK8sMCPs({ clustersDir, metaDir, configDir });
      }
    );
    assert.equal(claudeCalls.length, 1);
    assert.equal(claudeCalls[0].name, 'K8s_konflux');
  });
});

describe('getRemoteClustersMeta & cli-setup remove helpers', () => {
  const CONFIG_PATH = path.resolve(__dirname, '..', 'config.js');
  let tmpRoot;

  beforeEach(() => {
    clearModuleCache();
    delete require.cache[require.resolve(CONFIG_PATH)];
    tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'darwin-k8s-helpers-'));
  });

  afterEach(() => {
    clearModuleCache();
    delete require.cache[require.resolve(CONFIG_PATH)];
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  });

  it('getRemoteClustersMeta reads JSON metadata from metaDir and ignores invalid/missing files', () => {
    const metaDir = path.join(tmpRoot, 'meta');
    fs.mkdirSync(metaDir, { recursive: true });
    fs.writeFileSync(path.join(metaDir, 'konflux.json'), JSON.stringify({ name: 'konflux', namespaces: ['ns1'] }));
    fs.writeFileSync(path.join(metaDir, 'broken.json'), '{bad json');
    fs.writeFileSync(path.join(metaDir, 'notes.txt'), 'ignored');

    const { getRemoteClustersMeta } = freshRequire(CREDENTIALS_PATH);
    assert.deepEqual(getRemoteClustersMeta(metaDir), [{ name: 'konflux', namespaces: ['ns1'] }]);
    assert.deepEqual(getRemoteClustersMeta(path.join(tmpRoot, 'missing')), []);
  });

  it('removeClaudeMcpServer and removeAgyMcpServer remove entries atomically and respect AGENT_CLI gate', (t) => {
    t.mock.method(os, 'homedir', () => tmpRoot);
    const savedCli = process.env.AGENT_CLI;
    try {
      process.env.AGENT_CLI = 'agy';
      delete require.cache[require.resolve(CONFIG_PATH)];
      const {
        writeClaudeMcpServer,
        removeClaudeMcpServer,
        writeAgyMcpServer,
        removeAgyMcpServer,
      } = freshRequire(CLI_SETUP_PATH);

      writeClaudeMcpServer('K8s_konflux', { command: 'kubernetes-mcp-server', args: ['--config', '/tmp/k8s-mcp/a.toml'] });
      writeClaudeMcpServer('GitHub', { command: 'github-mcp-server', args: ['stdio'] });
      writeAgyMcpServer('K8s_konflux', { command: 'kubernetes-mcp-server', args: ['--config', '/tmp/k8s-mcp/a.toml'] });
      writeAgyMcpServer('GitHub', { command: 'github-mcp-server', args: ['stdio'] });

      removeClaudeMcpServer('K8s_konflux');
      removeClaudeMcpServer('__proto__');
      removeAgyMcpServer('K8s_konflux');
      removeAgyMcpServer('constructor');

      const claudeJson = path.join(tmpRoot, '.claude.json');
      const agyJson = path.join(tmpRoot, '.gemini', 'config', 'mcp_config.json');
      const claudeData = JSON.parse(fs.readFileSync(claudeJson, 'utf8'));
      const agyData = JSON.parse(fs.readFileSync(agyJson, 'utf8'));

      assert.deepEqual(Object.keys(claudeData.mcpServers), ['GitHub']);
      assert.deepEqual(Object.keys(agyData.mcpServers), ['GitHub']);
      assert.equal(fs.statSync(claudeJson).mode & 0o777, 0o600);
      assert.equal(fs.statSync(agyJson).mode & 0o777, 0o600);

      // When AGENT_CLI !== 'agy', removeAgyMcpServer is a no-op
      process.env.AGENT_CLI = 'claude';
      delete require.cache[require.resolve(CONFIG_PATH)];
      const cliSetupClaude = freshRequire(CLI_SETUP_PATH);
      cliSetupClaude.removeAgyMcpServer('GitHub');
      const agyAfterClaudeGate = JSON.parse(fs.readFileSync(agyJson, 'utf8'));
      assert.deepEqual(Object.keys(agyAfterClaudeGate.mcpServers), ['GitHub']);
    } finally {
      if (savedCli === undefined) delete process.env.AGENT_CLI;
      else process.env.AGENT_CLI = savedCli;
    }
  });
});
