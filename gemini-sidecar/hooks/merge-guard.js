#!/usr/bin/env node
// gemini-sidecar/hooks/merge-guard.js
// @ai-rules:
// 1. [Pattern]: Classifier helper for validate-mutations.sh. Reads the PreToolUse JSON on stdin and prints
//    ONE line: `OK|||<tool>|||<guard 0|1|2>|||<readok 0|1>|||<shell command>` or `__MALFORMED__`.
//    Modes: `--hook` emits `\0`-delimited `OK|||<tool>|||<guard>|||<readok>|||<cmd>\0[raw\0resolved\0]` (or `__MALFORMED__\0`);
//    `--normalize [--flatten-newlines] [--git-lit-ok]` emits `OK\0<stripped>\0<norm>\0<mut>[\0<gitLitOk>]\0` (exits 0=OK, 1=error, 2=NUL, 3=truncated);
//    `--redact [--] <cmd>|stdin` prints redacted shell text; `--json`, `--verdict`, and `--readonly <role>` share engines.
//    guard=1  -> category 'git_merge': the call can merge / write to a default branch. Needs approved === true AND
//                approved_mr_sha === live HEAD, for ANY role.
//    guard=2  -> category 'operational': mutating kubectl/oc/helm/argocd/kargo/tkn command or cluster/ArgoCD/Kargo MCP write.
//                Needs role `sysadmin` AND approved === true; there is no commit, so NO SHA check. git_merge always wins
//                when a call is both (combineCategories, find -exec clauses, pipelines).
//    readok=1 -> non-shell tool that is read-only / comms (the only MCP tools read-only roles may call).
// 2. [Contract]: Fail-CLOSED. Any exception, unparseable shape, NUL byte, or excessive shell nesting => guard=1 or
//    __MALFORMED__ (the shell wrapper denies). Never print anything else to stdout. A tool name containing `|||` is
//    MALFORMED (it would shift the delimited fields).
// 3. [Constraint]: Shell commands are TOKENIZED (quotes, escapes, ;&|, $(..), backticks, bash -c, eval,
//    env/sudo/xargs/find -exec wrappers, binary basename) -- not regex-matched -- so global options,
//    quoting and wrappers cannot hide `git merge|push`, `gh pr merge`, `glab mr merge`, or non-GET
//    curl/wget/gh api/glab api calls against merge endpoints.
// 4. [Gotcha]: Still defense-in-depth, not a sandbox: it cannot see inside scripts (`sh x.sh`), `python -c`,
//    `curl -d @file`, or what runs INSIDE a pod (`kubectl exec pod -- git merge x` is 'operational'; the payload after `--`
//    is not analyzed). A dynamic command word ($VAR, `eval`, glob) is guarded as git_merge (see rule 5); the test builtins
//    `[` and `[[` are NOT dynamic words.
// 5. [Contract]: Also the Claude path's engine: claude-guard.js require()s classify()/approvalVerdict() for the
//    HTTP PreToolUse hook (payload `cwd` -> git lookups). `--verdict` CLI mode shares approvalVerdict with the
//    agy shell hook. Dynamic words ($ { ` * ?) in the command/sub-command position, stdin-fed shells
//    (`| bash`, heredocs, `bash -s`) and `-c "$(...)"` payloads are treated as merge-class (fail closed). `[`/`[[` excepted.
//    Exception: `gh|glab api <endpoint>` — a READ (evaluateApiCall: apiArgScan and scanHttpClient agree) with a static argv shape is allowed even with `?query`/quoted `"$VAR"`; a runtime-shaped argv (SPLIT side channel: unquoted expansions, "$@"/"${A[@]}", dynamic flag names, expansion-leading positionals) always guards. `graphql` is never read-exempt (guarded if EXP-expanded query, `@file`, `--input`, or merge mutation). gh/glab enforce a top-level command allowlist (+ `extension exec` blocked); curl `-K`/`--config` and wget `-e`/`--execute`/`--config` are opaque.
// 6. [Pattern]: MCP tools are classified by NAME TOKENS (camelCase + snake_case split), so `mergePullRequest`,
//    `merge_pull_request` and `glab_mr_merge` all yield the verb `merge`; `merge_request` (the noun) does not.
//    apiTokens() supports string, array, object `flags` (fail-closed on unknown keys/non-plain-object args) and top-level method/field keys;
//    classifyTool() wraps API and hasReadOnlyHttpMutation() wraps shell parsing in fail-closed try/catch guards.
//    The read-only allowlist is verb-based -- extend READ/SAFE sets here, or set HOOK_EXTRA_ALLOWED_TOOLS in
//    validate-mutations.sh's env, rather than loosening the shell wrapper.
// 7. [Contract]: Tokenizer handles heredocs (<<, <<-, quoted/unquoted delimiters; unquoted bodies' $( ) are analyzed),
//    # comments, $'..' ANSI-C (escapes decoded), $"..", quoted vs unquoted < > (only unquoted ones are redirections),
//    and attaches `.piped` / `.inputRedir` directly in parseShell() (no duplicate lexer).
//    git state is read via gitQuery(): ok=false (budget/spawn-cap/timeout/not-a-repo) is UNKNOWN and always guards;
//    at most MAX_GIT_SPAWNS git processes per call. `--json` mode (+ MERGE_GUARD_CWD) is how the Claude HTTP hook
//    runs classification in a child process so git never blocks the sidecar event loop.
// 8. [Contract]: Defining git configuration by ANY route is merge-class because a same-command-line alias is invisible to the
//    pre-flight alias lookup: `git config alias.*|include.*|includeIf.*|protocol.*|url.*|diff.*|difftool.*|mergetool.*` writes, GIT_CONFIG_* env (and HOME/GIT_DIR/
//    GIT_EXEC_PATH/PATH for a git call), redirects/`tee`/`cp`/`sed -i`/interpreters writing .git/config|~/.gitconfig, an
//    unknown subcommand under -C/--git-dir (its aliases can't be looked up), and an executable git-<sub> on PATH.
// 9. [Contract]: matchParen is heredoc-aware and returns n+1 for UNTERMINATED constructs; parseShell reports `unsafe`
//    for any unterminated quote/$( )/backtick/$'..'/heredoc and analyzeString then guards (fail closed). Wrapper table
//    WRAP covers sudo/doas/env(-S payloads)/xargs/parallel/ionice/taskset/chrt/flock(pre+post-lock -c)/chroot/nsenter/unshare/watch/busybox/coproc;
//    GNU long options in WRAP resolve via resolveGnuLongOpt() and fail closed on unknown/ambiguous `--` prefixes;
//    xargs/parallel set stdinArgs (gh/glab/http always guarded; git guarded unless XARGS_GIT_OK subcommand);
//    su/script -c, `sudo -s 'cmd'`, and `bash -s` are handled in analyzeTokens. Non-piped, non-stdinArgs shell `--version`/`--help`
//    and POSIX `-n -- <single-non-splittable-operand>` noexec checks (without `-i`/`-o`/`-O`/long opts/stdin/stdinArgs) handle reviewer syntax checks;
//    dynamic script execution fails closed. `--normalize --git-lit-ok` emits a 5th field (`1`/`0`) exempting pure read-only search/print
//    pipelines (allowlisted `grep`/`egrep`/`fgrep`/`rg` & pipe-sink flags, zero flags & no `%n` on `printf`, zero `$` outside `'...'`, no inputRedir,
//    redirs limited to `/dev/null` or `>&1`/`>&2`) from bare-name `GIT_*` denial in `.sh` hooks. Strict depth-0 allowlist
//    folds a single <=16KB quoted-`cat` heredoc on standalone `gh`/`glab` comment/note/api-note calls (and optional single allowlisted
//    `SAFE_NOTE_VAR_ALLOW_RE` `VAR="$(cat ...)";` prelude, <=4 refs, <=32KB folded cap, unquoted raw binary).
//    `stripToolResults` accepts UUID-validated 4-depth (`<session-uuid>/tool-results/<file>`) and legacy 3-depth direct non-symlink
//    single-link files with whole-path `.`/`..` rejection and `realpathSync` containment. `--readonly <role>` exposes ../roles.js.
// 10. [Contract]: Operational classification is a READ ALLOWLIST per binary (kubectl/oc/helm/argocd/kargo/tkn): anything not
//    a known read verb/sub-verb is 'operational', value-taking flags before the verb cannot hide it, and a dynamic verb
//    ($VERB, "$@") is guarded like a dynamic git/gh/glab subcommand. Extend the *_READ sets to unguard a new read verb.
//    MCP tools: cluster-server/noun tools (ArgoCD, k8s, Helm, Kargo ...) with a mutating verb are 'operational'.
'use strict';
const cp = require('child_process');
const os = require('os');
const fs = require('fs');
const path = require('path');
const {
  UNSAFE_WS_RE, DYN, SPLIT, EXP, isExpanded, isSplittable, withShellMarks,
  decodeAnsiC, decodePrintfB, scanAnsiC, matchBacktick, isWordStart, readHeredocStart, skipHeredocBodies,
  matchBrace, matchParen, bodySubstitutions, parseShell,
} = require('./shell-parse.js');
const {
  isProtected, positionals, scanHttpClient,
  isReadMethod,
  httpGuard, ghGlabSubcmdGuard,
  isGraphqlEndpoint, evaluateApiCall, argsHasUnsafeVcsCommand,
} = require('./merge-guard-api.js');

const SHELLS = new Set(['bash', 'sh', 'zsh', 'dash', 'ksh', 'ash', 'rbash', 'rksh', 'mksh', 'pdksh', 'fish', 'csh', 'tcsh']);
const HTTP_CLIENTS = new Set(['curl', 'wget', 'http', 'https', 'xh', 'xhs']);
const MAX_DEPTH = 4;

const base = (p) => p.replace(/\/+$/, '').split('/').pop();
const normBin = (s) => { const b = base(s).toLowerCase(); return (b === '.gh-real' || b === 'gh-real') ? 'gh' : b; };
const isAssign = (t) => /^[A-Za-z_][A-Za-z0-9_]*(\[[^\]]*\])?\+?=/.test(t);

// Wrapper commands that merely run another command: option set (with values) and leading positionals.
const NOVAL = new Set();
const ENV_KNOWN_LONG = new Set(['--ignore-environment', '--null', '--unset', '--chdir', '--split-string', '--argv0', '--debug', '--block-signal', '--default-signal', '--ignore-signal', '--list-signal-handling', '--help', '--version']);
const ENV_KNOWN_SHORT = /^[iuCSa0v]+$/;
const WRAP = {
  env: {
    valued: new Set(['-u', '--unset', '-C', '--chdir', '-S', '--split-string', '-a', '--argv0']),
    knownLong: ENV_KNOWN_LONG, shortValued: 'uCSa', pos: 0,
  },
  command: { valued: NOVAL, pos: 0 },
  builtin: { valued: NOVAL, pos: 0 },
  exec: { valued: new Set(['-a']), shortValued: 'a', pos: 0 },
  sudo: {
    valued: new Set(['-u', '-g', '-h', '-p', '-C', '-D', '-R', '-T', '-U', '-r', '-t', '--user', '--group', '--host', '--prompt',
      '--chdir', '--role', '--type', '--other-user', '--close-from', '--command-timeout', '--chroot']),
    knownLong: new Set(['--askpass', '--background', '--bell', '--chdir', '--chroot', '--close-from', '--command-timeout',
      '--edit', '--group', '--help', '--host', '--list', '--login', '--non-interactive', '--other-user', '--preserve-env',
      '--preserve-groups', '--prompt', '--remove-timestamp', '--reset-timestamp', '--role', '--set-home', '--shell',
      '--stdin', '--type', '--user', '--validate', '--version']),
    shortValued: 'ughpCDRTUrt', pos: 0,
  },
  doas: { valued: new Set(['-u', '-C']), shortValued: 'uC', pos: 0 },
  nice: {
    valued: new Set(['-n', '--adjustment']),
    knownLong: new Set(['--adjustment', '--help', '--version']), shortValued: 'n', pos: 0,
  },
  nohup: { valued: NOVAL, pos: 0 },
  time: {
    valued: new Set(['-f', '-o', '--format', '--output']),
    knownLong: new Set(['--append', '--format', '--help', '--output', '--portability', '--quiet', '--verbose', '--version']),
    shortValued: 'fo', pos: 0,
  },
  timeout: {
    valued: new Set(['-k', '-s', '--kill-after', '--signal']),
    knownLong: new Set(['--foreground', '--help', '--kill-after', '--preserve-status', '--signal', '--verbose', '--version']),
    shortValued: 'ks', pos: 1,
  },
  stdbuf: {
    valued: new Set(['-i', '-o', '-e', '--input', '--output', '--error']),
    knownLong: new Set(['--error', '--help', '--input', '--output', '--version']), shortValued: 'ioe', pos: 0,
  },
  setsid: {
    valued: NOVAL,
    knownLong: new Set(['--ctty', '--fork', '--help', '--version', '--wait']), pos: 0,
  },
  xargs: {
    valued: new Set(['-I', '-n', '-P', '-d', '-L', '-s', '-E', '-a', '--max-args', '--max-procs', '--delimiter', '--arg-file',
      '--max-chars', '--process-slot-var']),
    knownLong: new Set(['--arg-file', '--delimiter', '--eof', '--exit', '--help', '--interactive', '--max-args', '--max-chars',
      '--max-lines', '--max-procs', '--no-run-if-empty', '--null', '--open-tty', '--process-slot-var', '--replace',
      '--show-limits', '--verbose', '--version']),
    shortValued: 'InPLdEas', pos: 0,
  },
  parallel: {
    valued: new Set(['-j', '--jobs', '-n', '--max-args', '-N', '-I', '-S', '--sshlogin', '-a', '--arg-file',
      '--workdir', '--colsep', '--results', '--tagstring', '--env', '-C']),
    knownLong: new Set(['--jobs', '--max-args', '--max-lines', '--replace', '--sshlogin', '--sshloginfile',
      '--arg-file', '--workdir', '--wd', '--colsep', '--results', '--res', '--tag', '--tagstring', '--env',
      '--dry-run', '--null', '--keep-order', '--line-buffer', '--ungroup', '--group', '--halt', '--halt-on-error',
      '--retries', '--timeout', '--delay', '--eta', '--progress', '--bar', '--verbose', '--quiet', '--help',
      '--version', '--no-run-if-empty', '--pipe', '--pipepart', '--block', '--trim', '--quote', '--skip-first-line']),
    shortValued: 'jnNISaC', pos: 0,
  },
  ionice: {
    valued: new Set(['-c', '-n', '-p', '-P', '-u', '--class', '--classdata', '--pid', '--pgid', '--uid']),
    knownLong: new Set(['--class', '--classdata', '--help', '--ignore', '--pgid', '--pid', '--uid', '--version']),
    shortValued: 'cnpPu', pos: 0,
  },
  taskset: {
    valued: NOVAL,
    knownLong: new Set(['--all-tasks', '--cpu-list', '--help', '--pid', '--version']), pos: 1, // `taskset [-c] MASK cmd`
  },
  chrt: {
    valued: new Set(['-T', '-P', '-D', '--sched-runtime', '--sched-period', '--sched-deadline']),
    knownLong: new Set(['--all-tasks', '--batch', '--deadline', '--ext', '--fifo', '--help', '--idle', '--max', '--other',
      '--pid', '--reset-on-fork', '--rr', '--sched-deadline', '--sched-period', '--sched-runtime', '--verbose', '--version']),
    shortValued: 'TPD', pos: 1, // `chrt [opts] PRIORITY cmd`
  },
  flock: {
    valued: new Set(['-w', '-E', '--wait', '--timeout', '--conflict-exit-code', '-c', '--command', '--start', '--length']),
    knownLong: new Set(['--close', '--command', '--conflict-exit-code', '--exclusive', '--fcntl', '--help', '--length',
      '--nb', '--no-fork', '--nonblocking', '--shared', '--start', '--timeout', '--unlock', '--verbose', '--version', '--wait']),
    shortValued: 'wEc', pos: 1, // `flock LOCKFILE [-c cmd | cmd]`
  },
  chroot: {
    valued: new Set(['--userspec', '--groups']),
    knownLong: new Set(['--groups', '--help', '--skip-chdir', '--userspec', '--version']), pos: 1, // `chroot NEWROOT cmd`
  },
  nsenter: {
    valued: new Set(['-t', '--target', '-N', '--net-socket', '-W', '--wdns']),
    optValued: new Set(['-S', '--setuid', '-G', '--setgid', '-r', '--root', '-w', '--wd']),
    knownLong: new Set(['--all', '--cgroup', '--env', '--follow-context', '--help', '--ipc', '--join-cgroup', '--keep-caps',
      '--mount', '--net', '--net-socket', '--no-fork', '--pid', '--preserve-credentials', '--root', '--setgid', '--setuid',
      '--target', '--time', '--user', '--user-parent', '--uts', '--version', '--wd', '--wdns']),
    shortValued: 'tNW', optShort: 'SGrw', pos: 0,
  },
  unshare: {
    valued: new Set(['--map-user', '--map-users', '--map-group', '--map-groups', '--propagation', '-S', '-G', '--setuid', '--setgid', '-w', '--wd', '-R', '--root', '-l', '--load-interp', '--owner', '--setgroups', '--monotonic', '--boottime']),
    knownLong: new Set(['--boottime', '--cgroup', '--fork', '--forward-signals', '--help', '--ipc', '--keep-caps', '--kill-child',
      '--load-interp', '--map-auto', '--map-current-user', '--map-group', '--map-groups', '--map-root-user', '--map-subids',
      '--map-user', '--map-users', '--monotonic', '--mount', '--mount-binfmt', '--mount-proc', '--net', '--owner', '--pid',
      '--propagation', '--root', '--setgid', '--setgroups', '--setuid', '--time', '--user', '--uts', '--version', '--wd']),
    shortValued: 'SGwRl', pos: 0,
  },
  watch: {
    valued: new Set(['-n', '--interval', '-q', '--equexit', '-s', '--shotsdir']),
    knownLong: new Set(['--beep', '--chgexit', '--color', '--differences', '--equexit', '--errexit', '--exec', '--follow',
      '--help', '--interval', '--no-color', '--no-rerun', '--no-title', '--no-wrap', '--precise', '--shotsdir', '--version']),
    shortValued: 'nqs', pos: 0,
  },
  busybox: { valued: NOVAL, pos: 0 },
  coproc: { valued: NOVAL, pos: 0 },
  // shell keywords that can precede a command word
  if: { valued: NOVAL, pos: 0 }, then: { valued: NOVAL, pos: 0 }, do: { valued: NOVAL, pos: 0 },
  else: { valued: NOVAL, pos: 0 }, elif: { valued: NOVAL, pos: 0 }, while: { valued: NOVAL, pos: 0 },
  until: { valued: NOVAL, pos: 0 }, '!': { valued: NOVAL, pos: 0 }, '{': { valued: NOVAL, pos: 0 },
};
const ENV_SPLIT_ESC = { t: '\t', n: '\n', r: '\r', f: '\f', v: '\v', '\\': '\\', '"': '"', "'": "'", '$': '$', '#': '#' };

function parseEnvSplit(str) {
  const tokens = [];
  let cur = '', has = false, curSplit = false, curExp = false, unsafe = false;
  const pushTok = () => {
    if (!has) return;
    tokens.push(cur);
    if (curSplit && SPLIT.cur) SPLIT.cur.add(cur);
    if (curExp && EXP.cur) EXP.cur.add(cur);
    cur = ''; has = false; curSplit = false; curExp = false;
  };
  const readVarRef = (i, inDouble) => {
    if (str[i + 1] !== '{') return null;
    const end = str.indexOf('}', i + 2);
    if (end === -1) return null;
    const name = str.slice(i + 2, end);
    if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(name)) return null;
    cur += str.slice(i, end + 1);
    has = true; curExp = true;
    if (!inDouble) curSplit = true;
    return end + 1;
  };
  for (let i = 0; i < str.length; ) {
    const c = str[i];
    if (c === ' ' || c === '\t' || c === '\n' || c === '\r' || c === '\f' || c === '\v') {
      pushTok(); i++; continue;
    }
    if (c === '#' && !has) {
      const nl = str.indexOf('\n', i);
      i = nl === -1 ? str.length : nl;
      continue;
    }
    if (c === ';' || c === '|' || c === '&' || c === '<' || c === '>' || c === '`') {
      unsafe = true; break;
    }
    if (c === '$') {
      const next = readVarRef(i, false);
      if (next === null) { unsafe = true; break; }
      i = next; continue;
    }
    if (c === '\\') {
      if (i + 1 >= str.length) { unsafe = true; break; }
      const d = str[i + 1];
      if (d === 'c') { pushTok(); return { cmds: tokens.length ? [tokens] : [], unsafe: false }; }
      if (d === '_') { pushTok(); i += 2; continue; }
      if (Object.prototype.hasOwnProperty.call(ENV_SPLIT_ESC, d)) { cur += ENV_SPLIT_ESC[d]; has = true; i += 2; continue; }
      unsafe = true; break;
    }
    if (c === "'") {
      has = true; i++;
      while (i < str.length && str[i] !== "'") {
        if (str[i] === '\\') {
          if (i + 1 >= str.length) { unsafe = true; break; }
          if (str[i + 1] === '\\' || str[i + 1] === "'") { cur += str[i + 1]; i += 2; continue; }
        }
        cur += str[i++];
      }
      if (unsafe || i >= str.length) { unsafe = true; break; }
      i++; continue;
    }
    if (c === '$' && str[i + 1] === '"') { i++; continue; }
    if (c === '"') {
      has = true; i++;
      while (i < str.length && str[i] !== '"') {
        if (str[i] === '\\') {
          if (i + 1 >= str.length) { unsafe = true; break; }
          const d = str[i + 1];
          if (d === '_') { cur += ' '; i += 2; continue; }
          if (d === 'c') { unsafe = true; break; }
          if (Object.prototype.hasOwnProperty.call(ENV_SPLIT_ESC, d)) { cur += ENV_SPLIT_ESC[d]; i += 2; continue; }
          unsafe = true; break;
        }
        if (str[i] === '$') {
          const next = readVarRef(i, true);
          if (next === null) { unsafe = true; break; }
          i = next; continue;
        }
        cur += str[i++];
      }
      if (unsafe || i >= str.length) { unsafe = true; break; }
      i++; continue;
    }
    cur += c; has = true; i++;
  }
  pushTok();
  return { cmds: tokens.length ? [tokens] : [], unsafe };
}

function envExtraState(text) {
  const p = parseEnvSplit(text);
  if (p.unsafe) return { unsafe: true, hasCmd: true, pendingValued: 0, pendingS: false };
  if (!p.cmds.length) return { unsafe: false, hasCmd: false, pendingValued: 0, pendingS: false };
  const st = { arr: p.cmds[0], i: 0 };
  const sa = [], se = [];
  const meta = consumeWrapperFlags('env', WRAP.env, st, sa, se, true);
  if (meta.envUnsafe || meta.wrapperFail) return { unsafe: true, hasCmd: true, pendingValued: 0, pendingS: false };
  const hasCmd = st.i < p.cmds[0].length || se.some((sub) => sub.hasCmd);
  return { unsafe: false, hasCmd, pendingValued: meta.pendingValued, pendingS: meta.pendingS };
}

function consumeWrapperFlags(b, spec, state, assigns, extras, stopOnUnknownAfterExtra = false, onOptArg = null) {
  const { arr } = state;
  let envHasCmd = b === 'env' && extras.some((e) => e.isEnv && e.hasCmd);
  let pendingValued = 0;
  let pendingS = false;
  let envUnsafe = false;
  let wrapperFail = false;
  const pushEnvExtra = (txt) => {
    const st = envExtraState(txt);
    if (st.unsafe) envUnsafe = true;
    if (st.hasCmd) envHasCmd = true;
    pendingValued = st.pendingValued;
    pendingS = st.pendingS;
    extras.push({ text: txt, isEnv: true, hasCmd: st.hasCmd, unconsumedPending: st.pendingValued > 0 || st.pendingS });
  };
  while (state.i < arr.length) {
    const x = arr[state.i];
    if (b === 'env' && pendingS) {
      pendingS = false;
      if (extras.length) extras[extras.length - 1].unconsumedPending = false;
      pushEnvExtra(arr[state.i++]);
      continue;
    }
    if (b === 'env' && pendingValued > 0) {
      pendingValued--;
      if (pendingValued === 0 && extras.length) extras[extras.length - 1].unconsumedPending = false;
      state.i++;
      continue;
    }
    if (x === '--') { state.i++; break; }
    const eqIdx = x.startsWith('--') ? x.indexOf('=') : -1;
    const rawLong = x.startsWith('--') ? (eqIdx === -1 ? x : x.slice(0, eqIdx)) : '';
    const resolvedLong = x.startsWith('--') && spec.knownLong ? resolveGnuLongOpt(rawLong, spec.knownLong) : (x.startsWith('--') ? rawLong : null);
    if (b === 'env' && envHasCmd) {
      const isSFlag = x === '-S' || resolvedLong === '--split-string';
      const isEmptyS = (isSFlag && eqIdx === -1 && state.i + 1 < arr.length && arr[state.i + 1] === '')
        || (isSFlag && eqIdx !== -1 && x.slice(eqIdx + 1) === '');
      if (!isEmptyS) break;
    }
    if (b === 'env' && x === '-') { state.i++; continue; }
    if (b === 'env' && isAssign(x)) { assigns.push(arr[state.i++]); continue; }
    if (b === 'env' && (x === '-S' || (resolvedLong === '--split-string' && eqIdx === -1))) {
      state.i++;
      if (state.i < arr.length) pushEnvExtra(arr[state.i++]);
      else pendingS = true;
      continue;
    }
    if (b === 'env' && /^-S./.test(x)) { pushEnvExtra(arr[state.i++].slice(2)); continue; }
    if (b === 'env' && resolvedLong === '--split-string' && eqIdx !== -1) {
      pushEnvExtra(arr[state.i++].slice(eqIdx + 1));
      continue;
    }
    if (b === 'env' && stopOnUnknownAfterExtra && extras.length > 0 && x.startsWith('-')) {
      if (x.startsWith('--') ? !resolvedLong : !ENV_KNOWN_SHORT.test(x.slice(1).replace(/[uCSa].*/, (m) => m[0]))) break;
    }
    if (b === 'flock' && (x === '-c' || (resolvedLong === '--command' && eqIdx === -1))) {
      state.i++;
      extras.push({ text: state.i < arr.length ? arr[state.i++] : '$SUBST', isEnv: false });
      continue;
    }
    if (b === 'flock' && /^-c./.test(x)) { extras.push({ text: arr[state.i++].slice(2), isEnv: false }); continue; }
    if (b === 'flock' && resolvedLong === '--command' && eqIdx !== -1) {
      extras.push({ text: arr[state.i++].slice(eqIdx + 1), isEnv: false });
      continue;
    }
    if (b === 'watch' && resolvedLong === '--exec') { state.watchExec = true; state.i++; continue; }
    if (b === 'sudo' && (resolvedLong === '--shell' || resolvedLong === '--login')) { state.shellJoin = true; state.i++; continue; }
    if (x.startsWith('--')) {
      if (spec.knownLong && !resolvedLong) {
        wrapperFail = true;
        break;
      }
      state.i++;
      if (eqIdx === -1 && spec.optValued && spec.optValued.has(resolvedLong) && state.i < arr.length && arr[state.i] !== '--') {
        if (onOptArg) onOptArg(state.i);
        state.i++;
      } else if (eqIdx === -1 && spec.valued.has(resolvedLong)) {
        if (state.i < arr.length) state.i++;
        else if (b === 'env') pendingValued++;
      }
      continue;
    }
    if (x.startsWith('-') && x.length > 1) {
      state.i++;
      const sv = spec.shortValued || '';
      const ov = spec.optShort || '';
      for (let k = 1; k < x.length; k++) {
        const ch = x[k];
        if (b === 'sudo' && (ch === 's' || ch === 'i')) state.shellJoin = true;
        if (b === 'env' && ch === 'S') {
          const restCh = x.slice(k + 1);
          if (restCh) pushEnvExtra(restCh);
          else if (state.i < arr.length) pushEnvExtra(arr[state.i++]);
          else pendingS = true;
          break;
        }
        if (b === 'flock' && ch === 'c') {
          const restCh = x.slice(k + 1);
          if (restCh) extras.push({ text: restCh, isEnv: false });
          else extras.push({ text: state.i < arr.length ? arr[state.i++] : '$SUBST', isEnv: false });
          break;
        }
        if (b === 'watch' && ch === 'x') state.watchExec = true;
        if (ov.includes(ch)) {
          if (!x.slice(k + 1) && state.i < arr.length && arr[state.i] !== '--') {
            if (onOptArg) onOptArg(state.i);
            state.i++;
          }
          break;
        }
        if (sv.includes(ch)) {
          if (!x.slice(k + 1)) {
            if (state.i < arr.length) state.i++;
            else if (b === 'env') pendingValued++;
          }
          break;
        }
      }
      continue;
    }
    break;
  }
  return { pendingValued, pendingS, envUnsafe, wrapperFail };
}

// Returns the command with wrappers/assignments removed; `.assigns` lists every VAR=value seen in front of it
// (leading assignments and `env VAR=value`), which matter for git (GIT_CONFIG_*, HOME, PATH ...).
function stripPrefix(tokens, altCtx = null, resumeBin = null) {
  const isRoot = !altCtx;
  const ctx = altCtx || { list: [], overflow: false };
  const assigns = Array.isArray(tokens.assigns) ? tokens.assigns.slice() : [];
  const extras = Array.isArray(tokens.extras) ? tokens.extras.slice() : []; // `env -S 'cmd args'` / `flock -c 'cmd args'` payloads
  const state = { arr: tokens, i: 0, watchExec: false, shellJoin: false };
  let stdinArgs = Boolean(tokens.stdinArgs);
  let parallel = Boolean(tokens.parallel);
  let shellJoin = Boolean(tokens.shellJoin);
  let wrapperFail = Boolean(tokens.wrapperFail);
  const pendingAlts = [];
  let curWrapper = null;
  const onOptArg = (altIdx) => {
    if (ctx.overflow) return;
    if (ctx.list.length >= 16) { ctx.overflow = true; return; }
    pendingAlts.push({ idx: altIdx, resumeBin: curWrapper, assigns: assigns.slice(), extras: extras.slice(), stdinArgs, parallel, shellJoin });
  };
  const runWrapperStep = (b) => {
    if (b === 'watch') state.watchExec = false;
    curWrapper = b;
    const spec = WRAP[b];
    const m1 = consumeWrapperFlags(b, spec, state, assigns, extras, false, onOptArg);
    if (m1.wrapperFail) { wrapperFail = true; return false; }
    if (state.shellJoin || (b === 'watch' && !state.watchExec)) { shellJoin = true; return false; }
    for (let k = 0; k < spec.pos && state.i < tokens.length; k++) state.i++;
    if (b === 'flock') {
      const m2 = consumeWrapperFlags(b, spec, state, assigns, extras, false, onOptArg);
      if (m2.wrapperFail) { wrapperFail = true; return false; }
    }
    return true;
  };
  if (resumeBin && Object.prototype.hasOwnProperty.call(WRAP, resumeBin)) runWrapperStep(resumeBin);
  for (;;) {
    if (shellJoin || wrapperFail) break;
    while (state.i < tokens.length && isAssign(tokens[state.i])) assigns.push(tokens[state.i++]);
    if (state.i >= tokens.length) break;
    const b = base(tokens[state.i]).toLowerCase();
    if (!Object.prototype.hasOwnProperty.call(WRAP, b)) break;
    if (b === 'xargs' || b === 'parallel') stdinArgs = true;
    if (b === 'parallel') parallel = true;
    state.i++;
    if (b === 'coproc' && state.i + 1 < tokens.length && /^[A-Za-z_][A-Za-z0-9_]*$/.test(tokens[state.i]) && /^(\{|if|while|until|for|select|case|\[\[)$/.test(tokens[state.i + 1])) {
      state.i++;
    }
    if (!runWrapperStep(b)) break;
  }
  const t = tokens.slice(state.i);
  t.assigns = assigns;
  t.extras = extras;
  t.stdinArgs = stdinArgs;
  t.parallel = parallel;
  t.shellJoin = shellJoin;
  t.wrapperFail = wrapperFail;
  for (const alt of pendingAlts) {
    if (ctx.overflow) break;
    const sub = tokens.slice(alt.idx);
    sub.assigns = alt.assigns; sub.extras = alt.extras; sub.stdinArgs = alt.stdinArgs; sub.parallel = alt.parallel; sub.shellJoin = alt.shellJoin;
    const strippedAlt = stripPrefix(sub, ctx, alt.resumeBin);
    if (ctx.list.length >= 16) { ctx.overflow = true; break; }
    ctx.list.push(strippedAlt);
  }
  if (isRoot) {
    t.optAlts = ctx.list;
    t.optOverflow = ctx.overflow;
  }
  return t;
}

// ---------------------------------------------------------------------------------------------
// git / gh / glab / http-client analysis
// ---------------------------------------------------------------------------------------------
// Per-invocation context. cwd: directory of the agent's repo (the agy command hook inherits it; the Claude HTTP
// hook runs this file as a child process with MERGE_GUARD_CWD). deadline: absolute ms. spawns: git processes
// started so far. Once the deadline passed or the spawn cap is hit, git lookups report "unknown" => fail closed.
const CTX = { cwd: undefined, deadline: Infinity, spawns: 0, aliasCache: new Map() };
const GIT_TIMEOUT_MS = 500;
const MAX_GIT_SPAWNS = 8;

// Run a read-only git query. ok=false means the answer is UNKNOWN (budget/cap/timeout/spawn error/not a repo) and
// callers must treat that as "guarded". ok=true with out==='' means the key/match is genuinely absent (exit 1).
function gitQuery(args) {
  if (Date.now() >= CTX.deadline || CTX.spawns >= MAX_GIT_SPAWNS) return { ok: false, out: '' };
  CTX.spawns++;
  const r = cp.spawnSync('git', args, {
    encoding: 'utf8', timeout: GIT_TIMEOUT_MS, killSignal: 'SIGKILL', cwd: CTX.cwd, stdio: ['ignore', 'pipe', 'ignore'],
  });
  if (r.error || r.signal) return { ok: false, out: '' };
  const out = String(r.stdout || '').trim();
  if (r.status === 0) return { ok: true, out };
  if (r.status === 1 && !out) return { ok: true, out: '' }; // `git config --get` / --get-regexp: no such key
  return { ok: false, out: '' };
}

function bareBranchProtected(hasDirOverride) {
  if (hasDirOverride) return true; // -C/--git-dir: cwd's repo state is not the target's
  const head = gitQuery(['rev-parse', '--abbrev-ref', 'HEAD']);
  if (!head.ok || head.out === 'HEAD' || isProtected(head.out)) return true; // unknown/detached/main => guarded
  const pdq = gitQuery(['config', '--get', 'push.default']);
  if (!pdq.ok) return true;
  const pd = (pdq.out || 'simple').toLowerCase();
  if (pd === 'matching') return true;
  if (pd === 'upstream' || pd === 'tracking') {
    const m = gitQuery(['config', '--get', `branch.${head.out}.merge`]);
    if (!m.ok || !m.out || isProtected(m.out)) return true;
  }
  const rp = gitQuery(['config', '--get-regexp', '^remote\\..*\\.push$']);
  if (!rp.ok) return true;
  for (const line of rp.out ? rp.out.split('\n') : []) {
    // HEAD-style values resolve to the current branch, already checked above
    if (refspecNamesProtected(line.split(/\s+/).slice(1).join(' '))) return true;
  }
  return false;
}

// Static check of a refspec's destination (no git lookups, so no recursion).
function refspecNamesProtected(rs) {
  if (/[$`*{]/.test(rs)) return true; // dynamic or glob refspec: cannot prove it avoids main
  const spec = rs.replace(/^\+/, '');
  const idx = spec.lastIndexOf(':');
  const src = idx === -1 ? spec : spec.slice(0, idx);
  const dst = idx === -1 ? '' : spec.slice(idx + 1);
  return isProtected(dst || src);
}

function refspecProtected(rs, hasDirOverride) {
  if (refspecNamesProtected(rs)) return true;
  const spec = rs.replace(/^\+/, '');
  const idx = spec.lastIndexOf(':');
  const target = (idx === -1 ? spec : spec.slice(idx + 1) || spec.slice(0, idx));
  if (target === 'HEAD' || target === '@') return bareBranchProtected(hasDirOverride);
  return false;
}

function pushGuard(args, hasDirOverride) {
  const pos = [];
  let repoOpt = false;
  let tags = false;
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a === '--') { pos.push(...args.slice(i + 1)); break; }
    if (a === '--all' || a === '--mirror' || a === '--stdin') return true;
    if (a === '--tags') { tags = true; continue; }
    if (a === '--repo') { repoOpt = true; i++; continue; }
    if (a.startsWith('--repo=')) { repoOpt = true; continue; }
    if (a === '-o' || a === '--push-option' || a === '--receive-pack' || a === '--exec') { i++; continue; }
    if (a.startsWith('-')) continue;
    pos.push(a);
  }
  const refspecs = repoOpt ? pos : pos.slice(1);
  if (refspecs.length === 0) return tags ? false : bareBranchProtected(hasDirOverride);
  return refspecs.some((rs) => refspecProtected(rs, hasDirOverride));
}

const GIT_BUILTINS = new Set(['status', 'log', 'diff', 'commit', 'add', 'checkout', 'switch', 'branch', 'fetch', 'pull',
  'clone', 'rev-parse', 'show', 'config', 'remote', 'stash', 'rebase', 'reset', 'tag', 'cherry-pick', 'blame', 'grep',
  'ls-files', 'ls-tree', 'describe', 'cat-file', 'worktree', 'apply', 'am', 'restore', 'mv', 'rm', 'clean', 'init',
  'submodule', 'bisect', 'reflog', 'shortlog', 'format-patch', 'merge-base', 'rev-list', 'symbolic-ref',
  'for-each-ref', 'show-ref', 'diff-tree', 'update-ref', 'version', 'help', 'archive', 'gc', 'fsck', 'notes', 'bundle',
  'ls-remote', 'cherry', 'count-objects', 'name-rev', 'merge-tree', 'diff-index', 'diff-files', 'write-tree', 'read-tree',
  'commit-tree', 'mktree', 'hash-object', 'verify-commit', 'verify-tag', 'stripspace', 'check-ignore', 'sparse-checkout',
  'maintenance', 'range-diff', 'whatchanged', 'revert', 'difftool', 'request-pull', 'prune', 'repack', 'pack-refs']);

// ---- Same-command-line / out-of-band git configuration (aliases, includes, env, config files) ----
// An alias (or git-<name> program) that is DEFINED and USED in one command line is invisible to the pre-flight alias
// lookup, so defining one by any route is itself merge-class: `git config alias.m merge; git m x`,
// `GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=alias.m GIT_CONFIG_VALUE_0=merge git m x`, `echo '[alias] m=merge' >> .git/config`.
const CONFIG_ENV_RE = /^GIT_CONFIG(_[A-Z0-9_]*)?$/i; // GIT_CONFIG_COUNT/KEY_n/VALUE_n/PARAMETERS/GLOBAL/SYSTEM/NOSYSTEM
const HTTP_CFG_ENV_RE = /^(WGETRC|CURL_HOME|HTTPIE_CONFIG_DIR)$/i;
const ASSIGN_ONLY_ENV_NAMES = 'HOME|XDG_CONFIG_HOME|GIT_DIR|GIT_COMMON_DIR|GIT_WORK_TREE|GIT_EXEC_PATH|GIT_TEMPLATE_DIR|GIT_SSH|GIT_SSH_COMMAND|GIT_EXTERNAL_DIFF|GIT_PAGER|GIT_SEQUENCE_EDITOR|GIT_EDITOR|GIT_ASKPASS|SSH_ASKPASS';
const ASSIGN_ONLY_ENV_RE = new RegExp(`^(${ASSIGN_ONLY_ENV_NAMES})$`, 'i'); // (PATH is too common to flag alone)
// .sh hooks intentionally omit HOME/XDG_CONFIG_HOME/GIT_DIR/GIT_COMMON_DIR/GIT_WORK_TREE/PATH from bare-name
// BLOCK_PATTERN because read-only commands legitimately reference $HOME/$PATH in paths/args while configEnvGuard guards assignments.
const GIT_ENV_RE = new RegExp(`^(${ASSIGN_ONLY_ENV_NAMES}|PATH)$`, 'i'); // redirect config/programs for a git call
const GIT_CFG_DANGEROUS_RE = /^(alias\.|include\.|includeif\.|credential\.|core\.|init\.|uploadpack\.|receivepack\.|remote\.|push\.|branch\..*\.merge|diff\.|difftool\.|merge\.|mergetool\.|gpg\.|fsmonitor\.|filter\.|pager\.|sequence\.|protocol\.|url\.)/i;
const GITCFG_PATH_RE = /(\.git\/config(\.worktree)?|\.gitconfig|\.config\/git\/config|\/etc\/gitconfig|gitdir\/config)(?![\w.-])/i;
// Programs that write to the file operands they are given.
const FILE_WRITERS = new Set(['tee', 'cp', 'mv', 'install', 'ln', 'dd', 'truncate', 'sponge', 'perl', 'python', 'python2', 'python3',
  'ruby', 'node', 'php', 'awk', 'gawk', 'ed', 'ex', 'vi', 'vim', 'nano']);
const ENV_BUILTINS = new Set(['export', 'declare', 'typeset', 'readonly', 'local']);

function assignName(a) { return a.slice(0, a.indexOf('=')).replace(/\[.*/, '').replace(/\+$/, ''); }

function configEnvGuard(assigns, bin, hasHttpBin = false) {
  for (const a of assigns) {
    const name = assignName(a);
    if (CONFIG_ENV_RE.test(name) || HTTP_CFG_ENV_RE.test(name)) return true;
    if (bin === 'git' && GIT_ENV_RE.test(name)) return true;
    if ((HTTP_CLIENTS.has(bin) || hasHttpBin) && /^(HOME|XDG_CONFIG_HOME)$/i.test(name)) return true;
    if (!bin && ASSIGN_ONLY_ENV_RE.test(name)) return true; // `HOME=/tmp/x; git ...` persists for later commands
  }
  return false;
}

// `git config` writes of alias.* / include.* / includeIf.* / core.* / credential.* keys (or opening the editor).
function configWriteGuard(args) {
  if (args.some((a) => /^(-e|--edit)$/.test(a))) return true;
  if (args.some((a) => /^(--get|--get-all|--get-regexp|--get-urlmatch|--list|-l|--show-origin|--show-scope|--name-only)$/.test(a))) return false;
  const keys = args.filter((a) => !a.startsWith('-'));
  const writeFlag = args.some((a) => /^--(add|replace-all|unset|unset-all|rename-section|remove-section)$/.test(a));
  if (keys.length < 2 && !writeFlag) return false; // `git config alias.m` is a read
  return keys.some((k) => GIT_CFG_DANGEROUS_RE.test(k) || DYN.test(k));
}

// Writes to git config files: redirection targets, or file operands of write-capable programs.
function configFileWriteGuard(bin, rest, redirs, src) {
  const gitish = /\.git\b|GIT_DIR/.test(src);
  for (const r of redirs) {
    if (GITCFG_PATH_RE.test(r)) return true;
    if (gitish && /(^|\/)config(\.worktree)?$/.test(r)) return true; // `cd .git; echo ... >> config`
  }
  const writer = FILE_WRITERS.has(bin) || (bin === 'sed' && rest.some((a) => /^(-[A-Za-z]*i|--in-place)/.test(a)));
  if (writer && rest.some((a) => GITCFG_PATH_RE.test(a) || (gitish && /(^|\/)config$/.test(a)))) return true;
  return false;
}

// `git <sub>` with no builtin/alias runs an external `git-<sub>` program found on PATH (an attacker-supplied
// shim can `exec git merge`). Git's own exec-path programs are not attacker controlled and are not checked.
const SAFE_EXTERNAL = new Set(['lfs']);
function externalGitCommand(sub) {
  if (!/^[A-Za-z0-9][A-Za-z0-9_.-]*$/.test(sub) || SAFE_EXTERNAL.has(sub)) return false;
  for (const dir of String(process.env.PATH || '').split(':')) {
    try {
      const f = path.join(dir || '.', `git-${sub}`);
      if (fs.statSync(f).isFile()) { fs.accessSync(f, fs.constants.X_OK); return true; }
    } catch { /* not here */ }
  }
  return false;
}

function scanGitGlobalFlags(args) {
  let i = 0;
  let dirOverride = false;
  while (i < args.length && args[i].startsWith('-')) {
    const a = args[i];
    if (a === '--') { i++; break; }
    if (a === '-C' || a === '--git-dir' || a === '--work-tree') { dirOverride = true; i += 2; continue; }
    if (a.startsWith('-C') && a.length > 2) { dirOverride = true; i++; continue; }
    if (a === '-c' || a === '--config-env') {
      const val = args[i + 1] || '';
      if (GIT_CFG_DANGEROUS_RE.test(val) || DYN.test(val)) return { dangerous: true, dirOverride, idx: i };
      i += 2; continue;
    }
    if (a.startsWith('-c') && a.length > 2) {
      const val = a.slice(2);
      if (GIT_CFG_DANGEROUS_RE.test(val) || DYN.test(val)) return { dangerous: true, dirOverride, idx: i };
      i++; continue;
    }
    if (a === '--exec-path' || /^--exec-path=/.test(a)) return { dangerous: true, dirOverride, idx: i };
    if (a === '--namespace' || a === '--super-prefix' || a === '--attr-source') { i += 2; continue; }
    if (/^--(git-dir|work-tree)=/.test(a)) dirOverride = true;
    if (/^--config-env=/.test(a)) {
      const val = a.slice(13);
      if (GIT_CFG_DANGEROUS_RE.test(val) || DYN.test(val)) return { dangerous: true, dirOverride, idx: i };
    }
    i++;
  }
  return { dangerous: false, dirOverride, idx: i };
}

function gitSubcmdUnsafe(sub, rest) {
  for (let k = 0; k < rest.length; k++) {
    const a = rest[k];
    if (a === '--') break;
    if (/^--(upload-pack|receive-pack|exec)(=|$)/.test(a)) return true;
    if (sub === 'clone') {
      if (a === '-u' || (a.startsWith('-') && !a.startsWith('--') && a.includes('u')) || a === '--template' || a.startsWith('--template=')) return true;
      if (a === '-c' || a === '--config') {
        const val = rest[k + 1] || '';
        if (GIT_CFG_DANGEROUS_RE.test(val) || DYN.test(val)) return true;
        k++; continue;
      }
      if (a.startsWith('-c') && a.length > 2) {
        if (GIT_CFG_DANGEROUS_RE.test(a.slice(2)) || DYN.test(a.slice(2))) return true;
      }
      if (a.startsWith('--config=')) {
        if (GIT_CFG_DANGEROUS_RE.test(a.slice(9)) || DYN.test(a.slice(9))) return true;
      }
    }
  }
  return false;
}

function gitGuard(args, depth) {
  const gf = scanGitGlobalFlags(args);
  if (gf.dangerous) return true;
  const i = gf.idx;
  const dirOverride = gf.dirOverride;
  const sub = (args[i] || '').toLowerCase();
  const rest = args.slice(i + 1);
  if (DYN.test(sub)) return true; // git $SUB / ${X} / m{er,}ge / mer*: dynamic subcommand
  if (sub === 'merge' || sub === 'commit-tree') return true;
  if (gitSubcmdUnsafe(sub, rest)) return true;
  if (sub === 'config') return configWriteGuard(rest);
  if (sub === 'push' || sub === 'send-pack') return pushGuard(rest, dirOverride);
  if (sub && !GIT_BUILTINS.has(sub)) {
    if (depth >= MAX_DEPTH) return true; // alias chain too deep to follow => guarded
    if (dirOverride) return true; // -C/--git-dir: that repo's aliases are not the ones we can look up
    if (externalGitCommand(sub)) return true; // user-supplied git-<sub> program on PATH
    let alias = CTX.aliasCache.get(args[i]);
    if (alias === undefined) {
      alias = gitQuery(['config', '--get', `alias.${args[i]}`]);
      CTX.aliasCache.set(args[i], alias);
    }
    // Unknown (budget/cap/timeout/not a repo) must NOT read as "no alias": that would fail open.
    if (!alias.ok) return true;
    if (alias.out) {
      if (alias.out.startsWith('!')) return analyzeString(alias.out.slice(1) + ' ' + rest.join(' '), depth + 1);
      return gitGuard(parseShell(alias.out).cmds.flat().concat(rest), depth + 1);
    }
  }
  return false;
}

const XARGS_GIT_OK = new Set(['add', 'rm', 'restore', 'ls-files', 'blame', 'status']);

const OPERATIONAL_BINS = new Set(['kargo', 'oc', 'kubectl', 'helm', 'argocd', 'tkn']);
// Operational classification is a READ ALLOWLIST: for an operational binary every invocation is 'operational' unless
// its verb (and, where the verb has sub-verbs, the sub-verb) is a known read-only one. A mutating verb we have never
// heard of (kubectl label, oc adm, kargo approve, argocd app rollback, tkn rerun ...) therefore fails CLOSED instead of
// slipping through a denylist.
const KUBE_READ = new Set(['get', 'describe', 'logs', 'top', 'explain', 'version', 'diff', 'events', 'api-resources',
  'api-versions', 'cluster-info', 'wait', 'help', 'completion', 'whoami', 'status', 'projects', 'kustomize']);
const KUBE_READ_SUB = {
  rollout: new Set(['status', 'history']),
  config: new Set(['view', 'current-context', 'get-contexts', 'get-clusters', 'get-users']),
  auth: new Set(['can-i', 'whoami']),
  plugin: new Set(['list'])
};
const HELM_READ = new Set(['list', 'ls', 'status', 'get', 'history', 'show', 'template', 'lint', 'version', 'env', 'search', 'help', 'completion']);
// Known mutating verbs. Defence in depth for kubectl/oc/helm: a read verb at pos[0] does NOT make the call safe if ANY other
// positional is one of these, because a mis-parsed flag (boolean vs valued) could have shifted the real verb out of pos[0].
// Cost: a resource literally named `delete` (`kubectl get pod delete`) is guarded -- fail closed.
const KUBE_MUTATING = new Set(['delete', 'apply', 'create', 'patch', 'replace', 'scale', 'edit', 'set', 'label', 'annotate', 'taint',
  'drain', 'cordon', 'uncordon', 'exec', 'run', 'expose', 'autoscale', 'cp', 'port-forward', 'attach', 'debug', 'adm', 'rsh', 'rsync',
  'new-app', 'start-build', 'import-image']);
// Verbs that are ALSO common resource / release / subcommand names (rollout, certificate, tag, policy, proxy; helm test|repo|plugin|pull)
// are left out so `kubectl get rollout x`, `kubectl get certificate`, `helm search repo x`, `helm get values test` stay read-only.
const HELM_MUTATING = new Set(['install', 'upgrade', 'uninstall', 'delete', 'rollback', 'push']);
// Same defence in depth for argocd / kargo / tkn (checked past the verb, only for non-help invocations). Ambiguous words that are also
// common resource names are left out.
const ARGO_MUTATING = new Set(['sync', 'delete', 'rollback', 'create', 'patch', 'set', 'unset', 'terminate-op', 'edit', 'add', 'remove', 'update']);
const KARGO_MUTATING = new Set(['promote', 'approve', 'delete', 'create', 'apply', 'update', 'refresh', 'abort', 'verify']);
const TKN_MUTATING = new Set(['start', 'delete', 'cancel', 'create', 'rerun', 'approve', 'deny', 'remove', 'update']);
const ARGO_READ_SUB = new Set(['get', 'list', 'ls', 'diff', 'history', 'manifests', 'logs', 'resources', 'wait', 'get-resource']);
const ARGO_READ_TOP = new Set(['version', 'help', 'completion']);
const KARGO_READ = new Set(['get', 'list', 'ls', 'describe', 'version', 'help', 'completion']);
const TKN_READ_SUB = new Set(['list', 'ls', 'describe', 'desc', 'logs', 'version']);
const TKN_READ_TOP = new Set(['version', 'help', 'completion']);
// Flags (before the verb) that consume the NEXT token as their value. ONLY genuine single-value flags belong here: a
// BOOLEAN flag listed here (--insecure-skip-tls-verify, --kube-insecure-skip-tls-verify, --debug, --plaintext ...) makes
// operationalPositionals swallow the VERB as its "value" (`helm --kube-insecure-skip-tls-verify upgrade list x` -> verb
// `list` => unguarded). An UNLISTED flag is handled by the "value-looking token after a flag" rule in
// operationalPositionals (a bare word after it is kept as the verb candidate and fails closed), so when unsure, leave it out.
const OP_VALUED = new Set([
  '-n', '--namespace', '--context', '--kube-context', '--kubeconfig', '-s', '--server', '--user', '--cluster',
  '-p', '--project', '--as', '--as-group', '--as-uid', '-l', '--selector', '-f', '--filename', '-k', '--kustomize',
  '-o', '--output', '--timeout', '--token', '--auth-token', '--kube-token', '--certificate-authority',
  '--client-certificate', '--client-key', '-v', '--v', '--vmodule', '--loglevel', '--log-level', '--request-timeout',
  '--config', '--config-path', '--tls-server-name', '--username', '--password', '--cache-dir', '--profile',
  '--profile-output', '--kube-apiserver', '--field-selector', '--grpc-web-root-path',
  '--argocd-context', '--controller-namespace', '--registry-config', '--repository-config', '--repository-cache',
  '--burst-limit', '--qps', '--kube-as-user', '--kube-as-group', '--kube-ca-file'
]);
const BARE_WORD = /^[A-Za-z][A-Za-z-]*$/;

// Positional words of an operational CLI invocation, in order. Tokens consumed as the value of a known valued flag are
// dropped. A token right after an UNKNOWN flag is dropped only when it LOOKS like a value (`6`, `5s`, `/x`, `a=b`): a bare
// alphabetic word there is as likely to be the verb (boolean flag + verb), so it is kept as a candidate and, being an
// unknown verb, fails closed. A dynamic token ($VERB, "$@") is always kept. Scanning stops at `--` (the remote command of
// `kubectl exec pod -- ...`); `sep` reports whether it was seen. `help` = --help/-h before `--`.
function operationalPositionals(args) {
  const pos = [];
  let help = false;
  let sep = false;
  let afterFlag = false;
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a === '--') { sep = true; break; }
    if (a.startsWith('-')) {
      if (a === '--help' || a === '-h') help = true;
      if (OP_VALUED.has(a)) { i++; afterFlag = false; continue; }
      afterFlag = !a.includes('=');
      continue;
    }
    if (afterFlag && !DYN.test(a) && !BARE_WORD.test(a)) { afterFlag = false; continue; }
    afterFlag = false;
    pos.push(a);
  }
  return { pos, help, sep };
}

function isOperationalMutation(bin, args) {
  const b = bin.toLowerCase();
  if (!OPERATIONAL_BINS.has(b)) return false;
  const { pos: rawPos, help, sep } = operationalPositionals(args);
  if (help) return false; // `kubectl delete pod x --help` prints usage and exits
  if (!rawPos.length) {
    // bare invocation / --version / -h: read-only. Tokens only after `--` have no verb => unknown => guarded.
    return sep;
  }
  // A dynamic verb or sub-verb ($VERB, "$@") can never match a read allowlist below, so it is guarded (the same fail-closed
  // rule as a dynamic git/gh/glab subcommand) without a special case; dynamic ARGUMENTS after a read verb are fine.
  const pos = rawPos.map((x) => x.toLowerCase());
  if (b === 'kubectl' || b === 'oc') {
    const sub = KUBE_READ_SUB[pos[0]];
    if (sub) return !sub.has(pos[1]) || pos.slice(2).some((x) => KUBE_MUTATING.has(x));
    return !KUBE_READ.has(pos[0]) || pos.slice(1).some((x) => KUBE_MUTATING.has(x));
  }
  if (b === 'helm') return !HELM_READ.has(pos[0]) || pos.slice(1).some((x) => HELM_MUTATING.has(x));
  if (b === 'kargo') return !KARGO_READ.has(pos[0]) || (pos[0] !== 'help' && pos.slice(1).some((x) => KARGO_MUTATING.has(x)));
  if (b === 'argocd') {
    if (ARGO_READ_TOP.has(pos[0])) return false;
    // `argocd app|appset|proj|repo|cluster|... <verb>`; `app actions list` is read, `app actions run` is not.
    if (pos[1] === 'actions') return pos[2] !== 'list';
    return !ARGO_READ_SUB.has(pos[1]) || pos.slice(2).some((x) => ARGO_MUTATING.has(x));
  }
  if (b === 'tkn') {
    if (TKN_READ_TOP.has(pos[0])) return false;
    return !TKN_READ_SUB.has(pos[1]) || pos.slice(2).some((x) => TKN_MUTATING.has(x));
  }
  return true;
}

function combineCategories(c1, c2) {
  if (c1 === 'git_merge' || c2 === 'git_merge') return 'git_merge';
  if (c1 === 'operational' || c2 === 'operational') return 'operational';
  return null;
}

const OPAQUE_FD_PATH_RE = /^(\/dev\/(stdin|fd\/)|\/proc\/[^/]+\/fd\/)/i;
const POSIX_NOEXEC_SHELLS = new Set(['sh', 'bash', 'dash', 'ksh', 'ash', 'mksh', 'pdksh', 'zsh', 'rbash', 'rksh']);

function isOpaqueScript(p) {
  return OPAQUE_FD_PATH_RE.test(p) || OPAQUE_FD_PATH_RE.test(path.posix.normalize(p));
}

function resolveGnuLongOpt(optName, knownSet) {
  if (knownSet.has(optName)) return optName;
  if (!optName.startsWith('--') || optName.length < 3) return null;
  let match = null;
  for (const cand of knownSet) {
    if (cand.startsWith(optName)) {
      if (match !== null) return null;
      match = cand;
    }
  }
  return match;
}

const SHELL_BOOL_LONG = new Set([
  '--login', '--norc', '--noprofile', '--posix', '--restricted', '--verbose',
  '--noediting', '--dump-strings', '--dump-po-strings', '--debugger', '--wordexp', '--pretty-print',
]);
function extractShellWrapperPayload(bin, rest, pipedStdin = false, stdinArgs = false) {
  if (SHELLS.has(bin)) {
    if (!pipedStdin && !stdinArgs && rest.length > 0 && rest.every((x) => x === '--version' || x === '--help')) return null;
    let cFlag = false;
    let sFlag = false;
    let nFlag = false;
    let iSeen = false;
    let oSeen = false;
    let longSeen = false;
    let sawDashDash = false;
    const operands = [];
    for (let i = 0; i < rest.length; i++) {
      const a = rest[i];
      if (a === '--' || a === '-') {
        if (a === '--') sawDashDash = true;
        if (a === '-' && !cFlag && i + 1 >= rest.length) return { kind: 'unseen' };
        operands.push(...rest.slice(i + 1));
        break;
      }
      if (a.startsWith('-') || a.startsWith('+')) {
        if (DYN.test(a)) return { kind: 'unseen' };
        if (a.startsWith('--')) {
          if (SHELL_BOOL_LONG.has(a)) { longSeen = true; continue; }
          return { kind: 'unseen' };
        }
        if (/^[-+][A-Za-z]+$/.test(a)) {
          if (a.includes('c')) cFlag = true;
          if (a.includes('s')) sFlag = true;
          if (a.includes('i')) iSeen = true;
          if (a.includes('o') || a.includes('O')) oSeen = true;
          if (a[0] === '-' && a.includes('n')) nFlag = true;
          if (a[0] === '+' && a.includes('n')) nFlag = false;
          const oCount = (a.slice(1).match(/[oO]/g) || []).length;
          if (i + oCount >= rest.length) return { kind: 'unseen' };
          i += oCount;
          continue;
        }
        return { kind: 'unseen' };
      }
      operands.push(...rest.slice(i));
      break;
    }
    if (cFlag) {
      return operands.length > 0 ? { kind: 'inline', script: operands[0] } : { kind: 'unseen' };
    }
    if (sFlag || operands.length === 0) return { kind: 'unseen' };
    const scriptFile = operands[0];
    if (isOpaqueScript(scriptFile) || scriptFile === '-') return { kind: 'unseen' };
    if (!DYN.test(scriptFile)) return { kind: 'file' };
    if (nFlag && sawDashDash && !iSeen && !oSeen && !longSeen && !pipedStdin
      && POSIX_NOEXEC_SHELLS.has(bin) && operands.length === 1 && !isSplittable(scriptFile)) {
      return { kind: 'file' };
    }
    return { kind: 'unseen' };
  }
  if (bin === 'su' || bin === 'runuser' || bin === 'script') {
    if (bin === 'script') {
      const SCRIPT_VAL_LONG = new Set(['--command', '--echo', '--log-in', '--log-out', '--log-io', '--output-limit']);
      const SCRIPT_KNOWN_LONG = new Set([
        '--command', '--log-in', '--log-out', '--log-io', '--output-limit',
        '--append', '--echo', '--return', '--flush', '--force',
        '--quiet', '--timing', '--log-timing', '--help', '--version',
      ]);
      const SCRIPT_VAL_SHORT = 'cIoBOoE';
      const cmdScripts = [];
      let missingCmdVal = false;
      for (let i = 0; i < rest.length; i++) {
        const a = rest[i];
        if (a === '--') break;
        if (a.startsWith('--')) {
          const eqIdx = a.indexOf('=');
          const longName = eqIdx === -1 ? a : a.slice(0, eqIdx);
          const resolved = resolveGnuLongOpt(longName, SCRIPT_KNOWN_LONG);
          if (!resolved) return { kind: 'unseen' };
          if (resolved === '--command') {
            if (eqIdx !== -1) cmdScripts.push(a.slice(eqIdx + 1));
            else if (rest[i + 1] !== undefined) cmdScripts.push(rest[++i]);
            else missingCmdVal = true;
            continue;
          }
          if (eqIdx === -1 && SCRIPT_VAL_LONG.has(resolved)) i++;
          continue;
        }
        if (a.startsWith('-') && a.length > 1) {
          for (let k = 1; k < a.length; k++) {
            const ch = a[k];
            if (ch === 'c') {
              const inline = a.slice(k + 1);
              if (inline) cmdScripts.push(inline);
              else if (rest[i + 1] !== undefined) cmdScripts.push(rest[++i]);
              else missingCmdVal = true;
              break;
            }
            if (SCRIPT_VAL_SHORT.includes(ch)) {
              if (!a.slice(k + 1)) i++;
              break;
            }
          }
        }
      }
      if (missingCmdVal) return { kind: 'unseen' };
      if (cmdScripts.length) {
        return { kind: 'inline', script: cmdScripts.length === 1 ? cmdScripts[0] : cmdScripts.join('; ') };
      }
      return pipedStdin ? { kind: 'unseen' } : null;
    }

    const VAL_LONG = new Set(['--user', '--group', '--supp-group', '--shell', '--whitelist-environment']);
    const KNOWN_LONG = new Set([
      '--preserve-environment', '--whitelist-environment', '--group', '--supp-group',
      '--login', '--command', '--session-command', '--fast', '--shell', '--pty',
      '--no-pty', '--help', '--version', ...(bin === 'runuser' ? ['--user'] : []),
    ]);
    const VAL_SHORT = bin === 'runuser' ? 'csgGwu' : 'csgGw';
    const KNOWN_SHORT = 'mplfPThV' + VAL_SHORT;
    const isKnownSuShort = (tok) => {
      for (let k = 1; k < tok.length; k++) {
        const ch = tok[k];
        if (!KNOWN_SHORT.includes(ch)) return false;
        if (VAL_SHORT.includes(ch)) return true;
      }
      return true;
    };
    let shellBin = null;
    let sawUserFlag = false;
    let missingCmdVal = false;
    const cmdFlags = [];
    const inlineScripts = [];
    const isShellTarget = (sb) => !sb || SHELLS.has(normBin(sb));
    const hasOpaqueFdTail = (tok) => OPAQUE_FD_PATH_RE.test(tok);
    const tailPayload = (toks) => {
      if (shellBin !== null && DYN.test(shellBin)) return { kind: 'unseen' };
      if (missingCmdVal) return { kind: 'unseen' };
      if (shellBin !== null && !isShellTarget(shellBin)) {
        return { kind: 'tokens', tokens: [shellBin, ...cmdFlags, ...(toks || [])] };
      }
      if (inlineScripts.length) {
        return { kind: 'inline', script: inlineScripts.length === 1 ? inlineScripts[0] : inlineScripts.join('; ') };
      }
      if (!toks || !toks.length) {
        if (pipedStdin || (shellBin !== null && isShellTarget(shellBin))) return { kind: 'unseen' };
        return null;
      }
      if (toks[0].startsWith('-') || toks[0].startsWith('+')) {
        return extractShellWrapperPayload(shellBin ? normBin(shellBin) : 'sh', toks, pipedStdin);
      }
      if (DYN.test(toks[0]) || hasOpaqueFdTail(toks[0])) return { kind: 'unseen' };
      return { kind: 'tokens', tokens: toks };
    };
    const recordCmdVal = (flag, val) => {
      if (val === undefined) { missingCmdVal = true; return; }
      cmdFlags.push(flag, val);
      inlineScripts.push(val);
    };
    const posArgs = [];
    const hasUser = () => sawUserFlag || posArgs.length > 0;
    for (let i = 0; i < rest.length; i++) {
      const a = rest[i];
      if (a === '--') {
        const after = rest.slice(i + 1);
        if (!hasUser() && after.length) {
          const uIdx = after[0] === '-' ? 1 : 0;
          if (after[uIdx] && !after[uIdx].startsWith('-') && !after[uIdx].startsWith('+')) {
            return tailPayload(after.slice(uIdx + 1));
          }
          if (uIdx === 1) return tailPayload(after.slice(1));
        }
        return tailPayload([...(sawUserFlag ? posArgs : posArgs.slice(1)), ...after]);
      }
      if (a.startsWith('--')) {
        const eqIdx = a.indexOf('=');
        const longName = eqIdx === -1 ? a : a.slice(0, eqIdx);
        const resolved = resolveGnuLongOpt(longName, KNOWN_LONG);
        if (!resolved) return { kind: 'unseen' };
        if (resolved === '--command' || resolved === '--session-command') {
          if (eqIdx !== -1) {
            recordCmdVal('-c', a.slice(eqIdx + 1));
          } else {
            recordCmdVal('-c', rest[i + 1]);
            if (rest[i + 1] !== undefined) i++;
          }
          continue;
        }
        if (resolved === '--shell') {
          shellBin = eqIdx !== -1 ? a.slice(eqIdx + 1) : (rest[i + 1] !== undefined ? rest[++i] : '');
          continue;
        }
        if (bin === 'runuser' && resolved === '--user') sawUserFlag = true;
        if (eqIdx === -1 && VAL_LONG.has(resolved)) i++;
        continue;
      }
      if (a.startsWith('-') && a.length > 1) {
        if (hasUser() && !isKnownSuShort(a)) {
          posArgs.push(a);
          continue;
        }
        for (let k = 1; k < a.length; k++) {
          const ch = a[k];
          if (ch === 'c') {
            const inline = a.slice(k + 1);
            if (inline) {
              cmdFlags.push(`-c${inline}`);
              inlineScripts.push(inline);
            } else {
              recordCmdVal('-c', rest[i + 1]);
              if (rest[i + 1] !== undefined) i++;
            }
            break;
          }
          if (ch === 's') {
            const inline = a.slice(k + 1);
            shellBin = inline || (rest[i + 1] !== undefined ? rest[++i] : '');
            break;
          }
          if (bin === 'runuser' && ch === 'u') sawUserFlag = true;
          if (VAL_SHORT.includes(ch)) {
            if (!a.slice(k + 1)) i++;
            break;
          }
        }
        continue;
      }
      if (a.startsWith('+') && a.length > 1) {
        posArgs.push(a);
        continue;
      }
      if (a === '-') {
        if (hasUser()) posArgs.push(a);
        continue;
      }
      posArgs.push(a);
    }
    return tailPayload(sawUserFlag ? posArgs : posArgs.slice(1));
  }
  return null;
}

function collectSrcAssignValues(srcText, preParsedCmds = null) {
  const cmds = preParsedCmds || (srcText && typeof srcText === 'string' ? parseShell(srcText).cmds : null);
  if (!cmds) return [];
  const rawEntries = [];
  const namerefs = new Map();
  const revRefs = new Map();
  const pendingNamerefs = new Set();
  const recordEntry = (name, val, isRefDecl = false) => {
    rawEntries.push({ name, val, isRefDecl });
  };
  const bindNameref = (vName, target) => {
    pendingNamerefs.delete(vName);
    if (/^[A-Za-z_][A-Za-z0-9_]*$/.test(target)) {
      recordEntry(vName, `${vName}=\${${target}}`, true);
      namerefs.set(vName, target);
      if (!revRefs.has(target)) revRefs.set(target, new Set());
      revRefs.get(target).add(vName);
    } else {
      recordEntry(vName, `${vName}=$SUBST`, true);
    }
  };
  const recordAssignStr = (a) => {
    const eq = a.indexOf('=');
    if (eq > 0) {
      const vName = a.slice(0, eq).replace(/\[.*/, '').replace(/\+$/, '');
      if (pendingNamerefs.has(vName)) bindNameref(vName, a.slice(eq + 1));
      else recordEntry(vName, a);
    } else {
      rawEntries.push({ name: '', val: a, isRefDecl: false });
    }
  };
  const scanDefaultAssigns = (tok, depth = 0) => {
    if (depth > 8 || !tok || typeof tok !== 'string') return;
    for (let i = 0; i < tok.length - 1; i++) {
      if (tok[i] === '\\') { i++; continue; }
      if (tok[i] === '$' && tok[i + 1] === '{') {
        const end = matchBrace(tok, i + 2);
        if (end <= tok.length) {
          const body = tok.slice(i + 2, end - 1);
          const m = /^([A-Za-z_][A-Za-z0-9_]*):?=(.*)$/s.exec(body);
          if (m) {
            recordAssignStr(`${m[1]}=${m[2]}`);
            scanDefaultAssigns(m[2], depth + 1);
          } else {
            scanDefaultAssigns(body, depth + 1);
          }
          i = end - 1;
        }
      }
    }
  };
  for (const c of cmds) {
    for (const tok of c) {
      if (isExpanded(tok)) scanDefaultAssigns(tok);
    }
    for (const redir of (c.redirs || [])) {
      if (isExpanded(redir)) scanDefaultAssigns(redir);
    }
    const stripped = stripPrefix(c);
    for (const cand of [stripped, ...(stripped.optAlts || [])]) {
      for (const a of (cand.assigns || [])) recordAssignStr(a);
    }
    const t = stripped;
    if (t.length) {
      const b = normBin(t[0]);
      if (ENV_BUILTINS.has(b)) {
        const isNameref = (b === 'declare' || b === 'typeset' || b === 'local')
          && t.slice(1).some((a) => /^-[A-Za-z]*n/.test(a));
        for (const a of t.slice(1)) {
          if (isNameref) {
            if (a.startsWith('-') || a.startsWith('+')) continue;
            const eq = a.indexOf('=');
            const vName = (eq >= 0 ? a.slice(0, eq) : a).replace(/\[.*/, '');
            const target = eq >= 0 ? a.slice(eq + 1) : '';
            if (/^[A-Za-z_][A-Za-z0-9_]*$/.test(vName)) {
              if (eq < 0) pendingNamerefs.add(vName);
              else bindNameref(vName, target);
            }
          } else if (isAssign(a)) {
            recordAssignStr(a);
          }
        }
      } else if (b === 'read' || b === 'mapfile' || b === 'readarray') {
        const isRead = b === 'read';
        const valuedChars = isRead ? 'dinNptu' : 'dnOsuCc';
        const vars = [];
        let dd = false;
        for (let j = 1; j < t.length; j++) {
          const a = t[j];
          if (!dd && a === '--') { dd = true; continue; }
          if (!dd && a.startsWith('-') && a.length > 1) {
            for (let k = 1; k < a.length; k++) {
              if (isRead && a[k] === 'a') {
                const arrName = (a.slice(k + 1) || t[++j] || '').replace(/\[.*/, '');
                if (/^[A-Za-z_][A-Za-z0-9_]*$/.test(arrName)) vars.push(arrName);
                break;
              }
              if (valuedChars.includes(a[k])) { if (!a.slice(k + 1)) j++; break; }
            }
            continue;
          }
          const vName = a.replace(/\[.*/, '');
          if (/^[A-Za-z_][A-Za-z0-9_]*$/.test(vName)) vars.push(vName);
        }
        if (!vars.length) vars.push(isRead ? 'REPLY' : 'MAPFILE');
        for (const v of vars) recordEntry(v, `${v}=$SUBST`);
      } else if (b === 'getopts') {
        const pos = t.slice(1).filter((a) => a !== '--');
        const vName = (pos[1] || '').replace(/\[.*/, '');
        if (/^[A-Za-z_][A-Za-z0-9_]*$/.test(vName)) recordEntry(vName, `${vName}=$SUBST`);
        recordEntry('OPTARG', 'OPTARG=$SUBST');
      } else if ((b === 'for' || b === 'select') && /^[A-Za-z_][A-Za-z0-9_]*$/.test(t[1] || '')) {
        if (t[2] === 'in') {
          for (const v of t.slice(3)) recordEntry(t[1], `${t[1]}=${v}`);
        } else if (t.length === 2) {
          recordEntry(t[1], `${t[1]}=$SUBST`);
        }
      } else if (b === 'printf') {
        let vName = null;
        let fmtIdx = 1;
        while (fmtIdx < t.length) {
          if (t[fmtIdx] === '--') { fmtIdx++; break; }
          if (t[fmtIdx] === '-v' && fmtIdx + 1 < t.length) { vName = t[fmtIdx + 1]; fmtIdx += 2; continue; }
          if (/^-v.+/.test(t[fmtIdx])) { vName = t[fmtIdx].slice(2); fmtIdx += 1; continue; }
          break;
        }
        if (vName && /^[A-Za-z_][A-Za-z0-9_]*$/.test(vName.replace(/\[.*/, ''))) {
          const cleanName = vName.replace(/\[.*/, '');
          const fmt = decodeAnsiC(t[fmtIdx] || '');
          const pArgs = t.slice(fmtIdx + 1);
          const specRe = /%[-+ #0]*(?:[1-9]\d*)?(?:\.\d+)?([a-zA-Z%])/g;
          let formatted = '';
          let k = 0;
          let iter = 0;
          do {
            const startK = k;
            formatted += fmt.replace(specRe, (_, sp) => {
              if (sp === '%') return '%';
              const arg = k < pArgs.length ? pArgs[k++] : '';
              return sp === 'b' ? decodePrintfB(arg) : arg;
            });
            if (k === startK || ++iter > 64) break;
          } while (k < pArgs.length);
          recordEntry(cleanName, `${cleanName}=${formatted}`);
          for (const pa of pArgs) recordEntry(cleanName, `${cleanName}=${pa}`);
        }
      }
    }
  }
  const out = rawEntries.map((e) => e.val);
  if (namerefs.size > 0) {
    for (const { name, val, isRefDecl } of rawEntries) {
      if (!name || isRefDecl) continue;
      const eq = val.indexOf('=');
      if (eq < 0) continue;
      const rhs = val.slice(eq > 0 && val[eq - 1] === '+' ? eq - 1 : eq); // includes '=' or '+='
      const seen = new Set([name]);
      const queue = [];
      if (namerefs.has(name)) queue.push(namerefs.get(name));
      if (revRefs.has(name)) for (const r of revRefs.get(name)) queue.push(r);
      while (queue.length) {
        const alias = queue.pop();
        if (seen.has(alias)) continue;
        seen.add(alias);
        out.push(`${alias}${rhs}`);
        if (namerefs.has(alias)) queue.push(namerefs.get(alias));
        if (revRefs.has(alias)) for (const r of revRefs.get(alias)) queue.push(r);
      }
    }
  }
  return out;
}

const toksHaveHttp = (toks) => toks.some((tok) => HTTP_CLIENTS.has(normBin(tok)));
function cmdsHaveHttpBin(cmds) {
  for (const cmd of cmds) {
    const t = stripPrefix(cmd);
    if ([t, ...(t.optAlts || [])].some((cand) => cand.length && HTTP_CLIENTS.has(normBin(cand[0])))) return true;
  }
  return false;
}
function makeAssignedGetter(str, cmds, inheritedAssigned = []) {
  let cached = null;
  return () => {
    if (!cached) {
      const local = collectSrcAssignValues(str, cmds);
      cached = inheritedAssigned.length ? [...inheritedAssigned, ...local] : local;
    }
    return cached;
  };
}

function expandExtrasAndDispatch(t, origRedirs, pipedStdin, hasHttpBin, h) {
  const assigns = t.assigns || [];
  if (h.checkEnv(assigns, '', hasHttpBin)) return h.failVal;
  let accAssigns = [...assigns];
  let category = h.initVal;
  let leadCmd = [];
  let leadAssigns = [];
  let sawEmptyEnvAfterLead = false;
  const dispatchCmd = (cmdToks, redirs, isPiped, isInRedir, cmdAssigns) => {
    const lc = [...cmdToks];
    lc.redirs = [...(redirs || [])];
    lc.piped = Boolean(isPiped);
    lc.inputRedir = Boolean(isInRedir);
    const subHttp = hasHttpBin || toksHaveHttp(lc);
    if (cmdAssigns.length && h.checkEnv(cmdAssigns, lc.length ? normBin(lc[0]) : '', subHttp)) {
      return h.failVal;
    }
    const pStdin = Boolean(pipedStdin || lc.piped || lc.inputRedir);
    return h.onTokens(lc, pStdin, cmdAssigns, subHttp);
  };
  const flushLead = () => {
    if (!leadCmd.length && !leadAssigns.length) return;
    const la = leadAssigns.length ? [...accAssigns, ...leadAssigns] : accAssigns;
    category = h.combine(category, dispatchCmd(leadCmd, leadCmd.redirs, leadCmd.piped, leadCmd.inputRedir, la));
    leadCmd = [];
    leadAssigns = [];
  };
  const queue = t.extras.map((e) => (typeof e === 'string' ? { text: e, isEnv: false, depth: 0 } : { ...e, depth: 0 }));
  for (let ei = 0; ei < queue.length; ei++) {
    const extraObj = queue[ei];
    if (extraObj.preCmd) {
      const cmd = extraObj.preCmd;
      leadCmd = [...leadCmd, ...cmd];
      leadCmd.redirs = [...(leadCmd.redirs || []), ...(cmd.redirs || [])];
      leadCmd.piped = Boolean(leadCmd.piped || cmd.piped);
      leadCmd.inputRedir = Boolean(leadCmd.inputRedir || cmd.inputRedir);
      continue;
    }
    if (extraObj.unconsumedPending) return h.failVal;
    const curDepth = extraObj.depth ?? 0;
    if (curDepth > MAX_DEPTH) return h.failVal;
    const extra = extraObj.text;
    const isEnv = Boolean(extraObj.isEnv);
    const p = isEnv ? parseEnvSplit(extra) : parseShell(extra);
    if (p.unsafe) return h.failVal;
    if (!isEnv) {
      for (let ni = 0; ni < p.nested.length; ni++) {
        const nPiped = Boolean(pipedStdin || (p.pipedNested && p.pipedNested[ni]));
        category = h.combine(category, h.onNested(p.nested[ni], nPiped, accAssigns));
        if (h.isFail(category)) return h.failVal;
      }
    }
    if (!p.cmds.length) {
      if (isEnv) {
        if (leadCmd.length) sawEmptyEnvAfterLead = true;
      } else {
        flushLead();
        if (h.isFail(category)) return h.failVal;
      }
      continue;
    }
    for (let ci = 0; ci < p.cmds.length; ci++) {
      const cmd = p.cmds[ci];
      if (ci === p.cmds.length - 1) {
        if (isEnv) {
          const subAssigns = [];
          const subExtras = [];
          const state = { arr: cmd, i: 0 };
          const meta = consumeWrapperFlags('env', WRAP.env, state, subAssigns, subExtras, true);
          if (meta.envUnsafe || meta.wrapperFail || (curDepth > 0 && (meta.pendingValued > 0 || meta.pendingS))) return h.failVal;
          const work = cmd.slice(state.i);
          if (subExtras.length) {
            if (curDepth + 1 > MAX_DEPTH) return h.failVal;
            if (subAssigns.length) accAssigns = [...accAssigns, ...subAssigns];
            const spliceItems = [];
            if (leadCmd.length) {
              const prevLead = leadCmd;
              leadCmd = [];
              spliceItems.push({ preCmd: prevLead });
            }
            if (leadAssigns.length) {
              accAssigns = [...accAssigns, ...leadAssigns];
              leadAssigns = [];
            }
            for (const se of subExtras) spliceItems.push({ ...se, depth: curDepth + 1 });
            if (work.length) spliceItems.push({ preCmd: work });
            queue.splice(ei + 1, 0, ...spliceItems);
          } else {
            const prevRedirs = leadCmd.redirs || [];
            const prevPiped = leadCmd.piped;
            const prevInRedir = leadCmd.inputRedir;
            leadCmd = [...leadCmd, ...work];
            leadCmd.redirs = [...prevRedirs, ...(cmd.redirs || [])];
            leadCmd.piped = Boolean(prevPiped || cmd.piped);
            leadCmd.inputRedir = Boolean(prevInRedir || cmd.inputRedir);
            if (subAssigns.length) {
              if (!leadCmd.length) accAssigns = [...accAssigns, ...subAssigns];
              else leadAssigns = [...leadAssigns, ...subAssigns];
            }
          }
        } else {
          flushLead();
          if (h.isFail(category)) return h.failVal;
          leadCmd = cmd;
          leadAssigns = [];
        }
        break;
      }
      const cmdHttp = hasHttpBin || toksHaveHttp(cmd);
      category = h.combine(category, h.onTokens(cmd, Boolean(pipedStdin || cmd.piped || cmd.inputRedir), accAssigns, cmdHttp));
      if (h.isFail(category)) return h.failVal;
    }
  }
  const merged = [...leadCmd, ...t];
  const mergedRedirs = [...(leadCmd.redirs || []), ...(origRedirs || [])];
  const allAssigns = leadAssigns.length ? [...accAssigns, ...leadAssigns] : accAssigns;
  category = h.combine(category, dispatchCmd(merged, mergedRedirs, leadCmd.piped, leadCmd.inputRedir, allAssigns));
  if (!h.isFail(category) && sawEmptyEnvAfterLead && t.length) {
    category = h.combine(category, dispatchCmd([...t], origRedirs, false, false, allAssigns));
  }
  return category;
}

const MAX_NOTE_HEREDOC_LEN = 16384;
const MAX_NOTE_VAR_REFS = 4;
const SAFE_NOTE_VAR_ALLOW_RE = /^(?:MSG|BODY|NOTE|COMMENT|TEXT|REVIEW|SUMMARY)(?:_[0-9]+)?$/i;

function extractPureQuotedCatHeredoc(subBody) {
  if (!subBody || subBody.length > MAX_NOTE_HEREDOC_LEN || subBody.includes('\0') || subBody.includes('\r')) return null;
  const hm = /^[ \t]*cat(?:[ \t]+--)?[ \t]*(<<-?)/.exec(subBody);
  if (!hm) return null;
  const hdIdx = hm[0].length - hm[1].length;
  const hd = readHeredocStart(subBody, hdIdx);
  if (!hd || !hd.quoted || !/^[A-Za-z_][A-Za-z0-9_-]*$/.test(hd.delim) || /\$['"]/.test(subBody.slice(hdIdx, hd.next))) return null;
  if (!/^[ \t]*\n/.test(subBody.slice(hd.next))) return null;
  const nlIdx = subBody.indexOf('\n', hd.next);
  const r = skipHeredocBodies(subBody, nlIdx + 1, [hd]);
  if (!r.ok || !/^[ \t\n]*$/.test(subBody.slice(r.next))) return null;
  const rawLines = r.bodies[0].text.split('\n');
  const cleanLines = [];
  for (const ln of rawLines) {
    const cl = hd.strip ? ln.replace(/^\t+/, '') : ln;
    if (cl.startsWith(hd.delim)) return null;
    cleanLines.push(cl);
  }
  const joined = cleanLines.join('\n');
  let end = joined.length;
  while (end > 0 && joined[end - 1] === '\n') end--;
  return joined.slice(0, end);
}

function foldStrictTopLevelNoteHeredoc(str, assignVarName, noteRawBin) {
  if (!str || str.length > MAX_NOTE_HEREDOC_LEN || str.includes('\0') || str.includes('\r')) return null;
  if (assignVarName !== null) {
    if (!new RegExp(`^[ \\t\\n]*${assignVarName}="\\$\\(`).test(str)) return null;
  } else {
    const lead = /^[ \t\n]*/.exec(str)[0].length;
    if (!str.slice(lead).startsWith(noteRawBin) || !/^[ \t]/.test(str.slice(lead + noteRawBin.length))) return null;
  }
  const n = str.length;
  let out = '';
  let foldCount = 0;
  let inSecondCmd = false;
  let assignedEscaped = null;
  let usedAssignVar = false;
  let varRefCount = 0;
  let i = 0;
  while (i < n) {
    const ch = str[i];
    if (ch === ' ' || ch === '\t') { out += ch; i++; continue; }
    if (ch === ';' || ch === '\n') {
      if (ch === '\n' && /^[ \t\n]*$/.test(str.slice(i))) { out += str.slice(i); break; }
      if (assignVarName !== null && !inSecondCmd && foldCount === 1) {
        inSecondCmd = true;
        out += ch;
        i++;
        while (i < n && (str[i] === ' ' || str[i] === '\t' || str[i] === '\n')) out += str[i++];
        if (i >= n || !str.slice(i).startsWith(noteRawBin) || !/^[ \t]/.test(str.slice(i + noteRawBin.length))) return null;
        continue;
      }
      return null;
    }
    if (ch === "'") {
      if (assignVarName !== null && !inSecondCmd) return null;
      const end = str.indexOf("'", i + 1);
      if (end === -1) return null;
      out += str.slice(i, end + 1);
      i = end + 1;
      continue;
    }
    if (ch === '"') {
      out += '"';
      i++;
      while (i < n && str[i] !== '"') {
        if (str[i] === '\\' && i + 1 < n) { out += str.slice(i, i + 2); i += 2; continue; }
        if (str[i] === '$' && str[i + 1] === '(') {
          if (foldCount > 0 || (assignVarName !== null && inSecondCmd)) return null;
          const end = matchParen(str, i + 2);
          if (end > n) return null;
          if (assignVarName !== null && !inSecondCmd && str[end] !== '"') return null;
          const lit = extractPureQuotedCatHeredoc(str.slice(i + 2, end - 1));
          if (lit === null) return null;
          const escaped = lit.replace(/[\\"$`]/g, '\\$&');
          if (out.length + escaped.length > MAX_NOTE_HEREDOC_LEN * 2) return null;
          foldCount++;
          assignedEscaped = escaped;
          out += escaped;
          i = end;
          continue;
        }
        if (str[i] === '$' && assignVarName !== null && inSecondCmd && assignedEscaped !== null) {
          const vm = /^\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))/.exec(str.slice(i));
          if (!vm || (vm[1] || vm[2]) !== assignVarName) return null;
          if (++varRefCount > MAX_NOTE_VAR_REFS || out.length + assignedEscaped.length > MAX_NOTE_HEREDOC_LEN * 2) return null;
          usedAssignVar = true;
          out += assignedEscaped;
          i += vm[0].length;
          continue;
        }
        if (str[i] === '$' || str[i] === '`') return null;
        out += str[i++];
      }
      if (i >= n) return null;
      out += '"';
      i++;
      if (assignVarName !== null && !inSecondCmd && !/^[ \t]*(?:;|\n)/.test(str.slice(i))) return null;
      continue;
    }
    if (!/^[A-Za-z0-9_./:=,@+%-]$/.test(ch)) return null;
    out += ch;
    i++;
  }
  if (foldCount !== 1) return null;
  if (assignVarName !== null && (!inSecondCmd || !usedAssignVar)) return null;
  return out;
}

function hasPosSubseq(pos, a, b) {
  for (let i = 0; i < pos.length; i++) {
    if ((pos[i] || '').toLowerCase() === a && (pos[i + 1] || '').toLowerCase() === b) return true;
  }
  return false;
}

function isGhGlabCommentOrNoteCall(bin, pos) {
  if (bin === 'glab') {
    return hasPosSubseq(pos, 'mr', 'note') || hasPosSubseq(pos, 'mr', 'comment')
      || ((pos[0] || '').toLowerCase() === 'api' && /(?:^|\/)(?:notes|discussions)(?:\/|$)/i.test(pos[1] || ''));
  }
  if (bin === 'gh') {
    return hasPosSubseq(pos, 'pr', 'comment') || hasPosSubseq(pos, 'issue', 'comment')
      || ((pos[0] || '').toLowerCase() === 'api' && /(?:^|\/)(?:comments|notes|discussions)(?:\/|$)/i.test(pos[1] || ''));
  }
  return false;
}

function evalTopLevelFoldedNote(str, depth, inheritedPiped, inheritedAssigned, cmds, nested, evalFn) {
  if (depth !== 0 || inheritedPiped || (inheritedAssigned && inheritedAssigned.length > 0)) return undefined;
  if (nested.length !== 1 || (cmds.length !== 1 && cmds.length !== 2)) return undefined;
  if (cmds.some((c) => c.piped || c.inputRedir || (c.redirs && c.redirs.length > 0))) return undefined;
  const noteIdx = cmds.length - 1;
  const noteCmd = cmds[noteIdx];
  if (noteCmd.length < 3 || !['gh', 'glab', '.gh-real', 'gh-real'].includes(noteCmd[0])) return undefined;
  const bin = normBin(noteCmd[0]);
  if (!isGhGlabCommentOrNoteCall(bin, positionals(noteCmd.slice(1), bin))) return undefined;
  let assignVarName = null;
  if (cmds.length === 2) {
    if (cmds[0].length !== 1) return undefined;
    const am = /^([A-Za-z_][A-Za-z0-9_]*)=\$SUBST$/.exec(cmds[0][0]);
    if (!am || !SAFE_NOTE_VAR_ALLOW_RE.test(am[1])) return undefined;
    assignVarName = am[1];
  }
  const foldedSrc = foldStrictTopLevelNoteHeredoc(str, assignVarName, noteCmd[0]);
  if (!foldedSrc) return undefined;
  return withShellMarks(() => {
    const fp = parseShell(foldedSrc);
    if (fp.unsafe || fp.nested.length !== 0 || fp.cmds.length !== cmds.length) return undefined;
    if (fp.cmds.some((fc) => fc.piped || fc.inputRedir || (fc.redirs && fc.redirs.length > 0)
      || fc.some((tk) => isExpanded(tk) || isSplittable(tk)))) return undefined;
    const fNote = fp.cmds[noteIdx];
    if (fNote.length !== noteCmd.length || fNote[0] !== noteCmd[0]) return undefined;
    const fRest = fNote.slice(1);
    return evalFn(bin, fRest, positionals(fRest, bin));
  });
}

function walkStrippedTokens(t, redirs, depth, ctx, h) {
  const { getAssigned = () => [], pipedStdin = false, hasHttpBin = false } = ctx;
  if (!h.unwrapOnly && t.parallel) return h.failVal;
  const preBin = t.length ? normBin(t[0]) : '';
  const preRest = t.slice(1);
  if (!h.unwrapOnly && t.stdinArgs && ((t.extras && t.extras.length) || (t.length && (
    t.shellJoin || /\s/.test(t[0]) || extractShellWrapperPayload(preBin, preRest, pipedStdin, true)
    || preBin === 'find' || preBin === 'eval' || preBin === 'source' || preBin === '.'
    || (h.stdinHttpPre && (preBin === 'gh' || preBin === 'glab' || HTTP_CLIENTS.has(preBin)))
  )))) {
    return h.failVal;
  }
  const assigns = t.assigns || [];
  const curAssigned = () => (assigns.length ? [...getAssigned(), ...assigns] : getAssigned());
  if (t.extras && t.extras.length) {
    return expandExtrasAndDispatch(t, redirs, pipedStdin, hasHttpBin, {
      initVal: h.initVal,
      failVal: h.failVal,
      combine: h.combine,
      isFail: h.isFail,
      checkEnv: h.unwrapOnly ? () => false : (la, bin, subHttp) => configEnvGuard(la.length ? [...getAssigned(), ...la] : getAssigned(), bin, subHttp),
      onNested: (n, nPiped, a) => h.onString(n, depth + 1, nPiped, a.length ? [...getAssigned(), ...a] : getAssigned()),
      onTokens: (toks, pStdin, la, subHttp) => h.onRecurse(toks, depth + 1, {
        getAssigned: () => (la.length ? [...getAssigned(), ...la] : getAssigned()),
        pipedStdin: pStdin,
        hasHttpBin: subHttp,
      }),
    });
  }
  if (!t.length) {
    if (t.shellJoin && pipedStdin) return h.failVal;
    return h.onEmpty(assigns, redirs, hasHttpBin);
  }
  const rawBin = t[0];
  const bin = normBin(rawBin);
  const rest = t.slice(1);
  const allAssigned = curAssigned();
  if (!h.unwrapOnly && configEnvGuard(allAssigned, bin, hasHttpBin)) return h.failVal;
  if (h.onConfigFile && h.onConfigFile(bin, rest, redirs)) return h.failVal;
  if (t.shellJoin || /\s/.test(rawBin)) {
    const shQuote = (s) => (/[\s;&|`$"'\\()<>]/.test(s) ? `'${s.replace(/'/g, "'\\''")}'` : s);
    const joined = t.join(' ');
    const qJoined = t.length > 1 && t.slice(1).some((a) => /[\s;&|`$"'\\()<>]/.test(a))
      ? [t[0], ...t.slice(1).map(shQuote)].join(' ')
      : '';
    const r1 = h.onString(joined, depth + 1, pipedStdin, allAssigned);
    if (h.isFail(r1) || !qJoined || qJoined === joined) return r1;
    return h.combine(r1, h.onString(qJoined, depth + 1, pipedStdin, allAssigned));
  }
  if (!h.unwrapOnly && ENV_BUILTINS.has(bin) && configEnvGuard(rest.filter(isAssign), '', hasHttpBin)) return h.failVal;
  if (bin === 'eval') {
    if (h.evalFailClosed) return h.failVal;
    const evalArgs = rest[0] === '--' ? rest.slice(1) : rest;
    if (h.unwrapOnly) return evalArgs.length ? h.onEval(evalArgs, depth, pipedStdin, allAssigned) : h.initVal;
    if (!evalArgs.length || evalArgs.some((x) => DYN.test(x)) || h.onString(evalArgs.join(' '), depth + 1, pipedStdin, allAssigned)) {
      return h.failVal;
    }
    return h.initVal;
  }
  if (bin !== '[' && bin !== '[[' && DYN.test(bin)) {
    if (rest.length > 0 && rest.every((x) => x === '--help' || x === '-h' || x === '--version' || x === '-v')) {
      return h.initVal;
    }
    return h.failVal;
  }
  const w = extractShellWrapperPayload(bin, rest, pipedStdin, Boolean(t.stdinArgs));
  if (w) {
    if (w.kind === 'unseen') return h.failVal;
    if (w.kind === 'inline') return h.onString(w.script, depth + 1, pipedStdin, allAssigned);
    if (w.kind === 'tokens') {
      const tokHttp = hasHttpBin || toksHaveHttp(w.tokens);
      return h.onRecurse(w.tokens, depth + 1, { ...ctx, hasHttpBin: tokHttp, getAssigned: curAssigned });
    }
    return h.initVal;
  }
  if (bin === 'source' || bin === '.') {
    if (!rest.length || DYN.test(rest[0]) || OPAQUE_FD_PATH_RE.test(rest[0])) return h.failVal;
    return h.initVal;
  }
  if (bin === 'find') {
    let category = h.initVal;
    for (let i = 0; i < rest.length; i++) {
      if (/^-(exec|execdir|ok|okdir)$/.test(rest[i])) {
        let j = i + 1; const sub = [];
        while (j < rest.length && rest[j] !== ';' && rest[j] !== '+') sub.push(rest[j++]);
        if (h.findEmptyFail && sub.length === 0) return h.failVal;
        const subHttp = hasHttpBin || toksHaveHttp(sub);
        category = h.combine(category, h.onRecurse(sub, depth + 1, { getAssigned: curAssigned, pipedStdin: false, hasHttpBin: subHttp }));
        if (h.isFail(category)) return h.failVal;
      }
    }
    return category;
  }
  if (!h.unwrapOnly && t.stdinArgs && (bin === 'gh' || bin === 'glab' || HTTP_CLIENTS.has(bin))) return h.failVal;
  if (!h.unwrapOnly && t.stdinArgs && bin === 'git' && (!rest.length || rest[0].startsWith('-') || !XARGS_GIT_OK.has(rest[0].toLowerCase()))) return h.failVal;
  if (bin === 'gh' || bin === 'glab') {
    const pos = positionals(rest, bin);
    if (!h.unwrapOnly && ghGlabSubcmdGuard(bin, rest, pos, getAssigned ? getAssigned() : [])) return h.failVal;
    if (pos[0] && pos[0].toLowerCase() === 'api') return h.onGhGlabApi(bin, rest, getAssigned);
    return h.unwrapOnly ? h.onTail(t, bin, rest, pipedStdin, getAssigned) : h.initVal;
  }
  return h.onTail(t, bin, rest, pipedStdin, getAssigned);
}

function walkShellTokens(tokens, depth, ctx, h) {
  if (depth > MAX_DEPTH) return h.failVal;
  const redirs = tokens.redirs || [];
  const t = stripPrefix(tokens);
  if (t.optOverflow || t.wrapperFail) return h.failVal;
  let category = walkStrippedTokens(t, redirs, depth, ctx, h);
  if (h.isFail(category)) return h.failVal;
  if (t.optAlts && t.optAlts.length) {
    for (const alt of t.optAlts) {
      if (alt.wrapperFail) return h.failVal;
      category = h.combine(category, walkStrippedTokens(alt, redirs, depth, ctx, h));
      if (h.isFail(category)) return h.failVal;
    }
  }
  return category;
}

function analyzeTokens(tokens, depth, ctx = {}) {
  const src = SRC.cur;
  return walkShellTokens(tokens, depth, ctx, {
    initVal: null,
    failVal: 'git_merge',
    combine: combineCategories,
    isFail: (v) => v === 'git_merge',
    stdinHttpPre: false,
    evalFailClosed: true,
    findEmptyFail: false,
    onString: (s, d, pStdin, assigned) => analyzeString(s, d, pStdin, assigned),
    onRecurse: (toks, d, nextCtx) => analyzeTokens(toks, d, nextCtx),
    onEmpty: (assigns, redirs, hasHttpBin) => (configEnvGuard(assigns, '', hasHttpBin) || configFileWriteGuard('', [], redirs, src)) ? 'git_merge' : null,
    onConfigFile: (bin, rest, redirs) => configFileWriteGuard(bin, rest, redirs, src),
    onGhGlabApi: (bin, rest, getAssigned) => evaluateApiCall(bin, rest, getAssigned(), { hasApiPrefix: true }).guard ? 'git_merge' : null,
    onTail: (t, bin, rest, pipedStdin, getAssigned) => {
      if (t.stdinArgs && OPERATIONAL_BINS.has(bin)) return 'operational';
      if (bin === 'git') return gitGuard(rest, depth) ? 'git_merge' : null;
      if (HTTP_CLIENTS.has(bin)) return httpGuard(bin, rest, getAssigned(), { pipedStdin }) ? 'git_merge' : null;
      if (isOperationalMutation(bin, rest)) return 'operational';
      return null;
    },
  });
}

// Source text currently being analyzed (config-file checks look for `.git` anywhere in it).
const SRC = { cur: '' };
function analyzeString(str, depth, inheritedPiped = false, inheritedAssigned = []) {
  if (depth > MAX_DEPTH) return 'git_merge'; // pathological nesting => fail closed
  const prev = SRC.cur;
  SRC.cur = str;
  try {
    const { cmds, nested, pipedNested, unsafe } = parseShell(str);
    if (unsafe) return 'git_merge'; // unterminated construct: cannot be analyzed reliably => guarded
    const folded = evalTopLevelFoldedNote(str, depth, inheritedPiped, inheritedAssigned, cmds, nested, (bin, fRest, fPos) => {
      if (ghGlabSubcmdGuard(bin, fRest, fPos, [])) return 'git_merge';
      if (fPos[0] && fPos[0].toLowerCase() === 'api') return evaluateApiCall(bin, fRest, [], { hasApiPrefix: true }).guard ? 'git_merge' : null;
      return null;
    });
    if (folded !== undefined) return folded;
    const hasHttpBin = cmdsHaveHttpBin(cmds);
    const getAssigned = makeAssignedGetter(str, cmds, inheritedAssigned);
    let category = null;
    for (let idx = 0; idx < cmds.length; idx++) {
      const pipedStdin = Boolean(inheritedPiped || cmds[idx].piped || cmds[idx].inputRedir);
      const cat = analyzeTokens(cmds[idx], depth, { getAssigned, pipedStdin, hasHttpBin });
      category = combineCategories(category, cat);
      if (category === 'git_merge') return 'git_merge';
    }
    for (let ni = 0; ni < nested.length; ni++) {
      const nPiped = Boolean(pipedNested && pipedNested[ni]);
      const cat = analyzeString(nested[ni], depth + 1, nPiped, getAssigned());
      category = combineCategories(category, cat);
      if (category === 'git_merge') return 'git_merge';
    }
    return category;
  } finally {
    SRC.cur = prev;
  }
}

function shellCategory(cmd) {
  return withShellMarks(() => {
    try { return analyzeString(cmd, 0); } catch { return 'git_merge'; }
  });
}

function shellNeedsGuard(cmd) {
  return shellCategory(cmd) !== null;
}

// ---------------------------------------------------------------------------------------------
// MCP / non-shell tool classification (name tokens, not substrings)
// ---------------------------------------------------------------------------------------------
const nameTokens = (name) => name.replace(/([a-z0-9])([A-Z])/g, '$1_$2').toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
const hasAdjPair = (toks, a, b) => {
  for (let i = 0; i + 1 < toks.length; i++) if (toks[i] === a && toks[i + 1] === b) return true;
  return false;
};
// Server-name fragments (mcp__GitHub__x, mcp_KubeArchive_x ...). Dropped before looking for the action verb.
const PREFIX_TOKENS = new Set(['mcp', 'github', 'gitlab', 'glab', 'gh', 'argocd', 'jenkins', 'darwin', 'blackboard', 'journal', 'teamchat', 'playwright', 'kubearchive', 'konflux',
  'git', 'hub', 'lab', 'argo', 'cd', 'k8s', 'kube', 'archive', 'chat', 'vcs']);
const READ_VERBS = new Set(['get', 'list', 'read', 'search', 'view', 'find', 'fetch', 'query', 'show', 'describe', 'status', 'top',
  'log', 'logs', 'events', 'trace', 'diff', 'summary', 'stats', 'lint', 'contributors', 'count', 'compare', 'snapshot']);
// PR/MR discussion, not code mutation. `review` is deliberately NOT here: *_review_write can APPROVE/submit reviews.
const SAFE_TOKENS = new Set(['comment', 'note', 'reply']);
const VCS_TEXT_WRITE = new Set(['comment', 'note', 'reply', 'review', 'create', 'update', 'edit', 'open', 'submit', 'write']);
const VCS_NON_DISCUSSION = new Set(['file', 'files', 'branch', 'branches', 'commit', 'commits', 'ref', 'refs', 'tag', 'tags', 'tree', 'blob', 'blobs', 'repo', 'repository', 'fork', 'release', 'workflow', 'secret', 'variable']);
const HARD_WRITE = new Set(['delete', 'remove', 'merge', 'push', 'revoke', 'destroy', 'drop', 'publish', 'transfer', 'archive', 'fork', 'assign']);
const WRITE = new Set(['create', 'update', 'write', 'set', 'add', 'run', 'sync', 'trigger', 'cancel', 'retry', 'close', 'reopen',
  'approve', 'upload', 'login', 'bootstrap', 'import', 'edit', 'save', 'amend', 'rebase', 'subscribe', 'unsubscribe', 'send',
  'execute', 'exec', 'start', 'stop', 'apply', 'patch', 'scale', 'rollback', 'promote', 'deploy', 'put', 'post', 'commit', 'upsert', 'submit']);
// Cluster / delivery MCP servers and tool nouns whose WRITE tools are 'operational' (sysadmin + event approval), not git_merge.
// Matched on the SERVER part of mcp__<server>__<tool> (first name token) and, for un-prefixed names, on the tool tokens.
const OPERATIONAL_SERVER_TOKENS = new Set(['argocd', 'argo', 'k8s', 'kube', 'kubernetes', 'kubectl', 'openshift', 'ocp', 'oc', 'helm', 'kargo', 'tekton', 'tkn']);
// Un-prefixed tool names (`delete_namespace`, `patch_secret`) are matched on these nouns. Generic words that other MCPs use for
// non-cluster objects (job, cluster, release, project, pipeline, role, route) are deliberately NOT here.
const OPERATIONAL_NOUNS = new Set(['application', 'applications', 'pod', 'pods', 'deployment', 'deployments', 'promotion', 'promotions',
  'freight', 'kargo', 'helm', 'k8s', 'kubectl', 'argocd', 'namespace', 'namespaces', 'node', 'nodes', 'secret', 'secrets', 'configmap',
  'configmaps', 'service', 'services', 'serviceaccount', 'serviceaccounts', 'statefulset', 'statefulsets', 'daemonset', 'daemonsets',
  'replicaset', 'replicasets', 'cronjob', 'cronjobs', 'ingress', 'ingresses', 'pv', 'pvc', 'pvcs', 'persistentvolume', 'persistentvolumes',
  'persistentvolumeclaim', 'persistentvolumeclaims', 'rolebinding', 'rolebindings', 'clusterrole', 'clusterrolebinding', 'pipelinerun',
  'pipelineruns', 'taskrun', 'taskruns']);
// Mutating verbs for those tools (WRITE/HARD_WRITE minus the git-only ones, plus cluster-specific ones).
const OPERATIONAL_WRITE = new Set([...WRITE, ...HARD_WRITE, 'restart', 'evict', 'drain', 'cordon', 'uncordon', 'taint', 'label', 'annotate',
  'terminate', 'refresh', 'install', 'uninstall', 'upgrade', 'replace', 'expose', 'autoscale', 'debug', 'attach', 'copy', 'cp', 'forward', 'rerun']);
const FAMILY_TOKENS = new Set(['team', 'bb', 'svc', 'ka']); // comms / blackboard / journal / kubearchive MCPs
// Tokens allowed after `browser_` for read-only roles (snapshot, take_screenshot, console_messages, network_requests,
// network_request, find, tabs, wait_for, navigate, navigate_back, resize, hover, click, close).
const BROWSER_READ = new Set(['snapshot', 'take', 'screenshot', 'console', 'messages', 'network', 'requests', 'request', 'find',
  'tabs', 'wait', 'for', 'navigate', 'back', 'resize', 'hover', 'click', 'close']);
// Native (non-MCP) tools that never mutate: agy built-ins and Claude Code's read/search/orchestration tools.
const NATIVE_ALLOW = new Set(['task_boundary', 'notify_user', 'browser_subagent',
  'read', 'grep', 'glob', 'ls', 'webfetch', 'websearch', 'todowrite', 'task', 'agent', 'exitplanmode', 'enterplanmode',
  'bashoutput', 'killshell', 'notebookread', 'skill', 'askuserquestion', 'taskoutput']);
// Native file-mutation tools: handled by validate-mutations.sh MUTATION_TOOLS (keep the two lists in sync).
const NATIVE_MUTATION = new Set(['write_to_file', 'replace_file_content', 'multi_replace_file_content', 'edit_file',
  'write', 'edit', 'multiedit', 'notebookedit']); // last four: Claude Code's file-mutation tools

// glab_api MCP shape: { args: ['endpoint'] | 'endpoint', flags: { method, field, ... } | ['--method', 'POST'] | '-X PUT' }.
const API_OBJ_SAFE_FLAGS = {
  hostname: true, header: true, jq: true, q: true, template: true, t: true,
  cache: true, preview: true, p: true, output: true,
  paginate: false, include: false, i: false, silent: false, slurp: false, verbose: false,
};
const MAX_NUL_CHECK_DEPTH = 1024;
function containsNulByte(val) {
  const seen = new Set();
  const stack = [[val, 0]];
  while (stack.length) {
    const [cur, depth] = stack.pop();
    if (depth > MAX_NUL_CHECK_DEPTH) return true;
    if (typeof cur === 'string') {
      if (cur.includes('\0')) return true;
      continue;
    }
    if (!cur || typeof cur !== 'object' || seen.has(cur)) continue;
    seen.add(cur);
    if (Array.isArray(cur)) {
      for (let i = 0; i < cur.length; i++) stack.push([cur[i], depth + 1]);
    } else {
      for (const k of Object.keys(cur)) {
        if (k.includes('\0')) return true;
        stack.push([cur[k], depth + 1]);
      }
    }
  }
  return false;
}
function extractApiObjFlags(obj, toks, { skipKeys = null, readOut, mutOut, isGlab = false } = {}) {
  if (!obj || typeof obj !== 'object') return;
  const emitMethod = (val) => {
    for (const m of [].concat(val)) {
      const ms = String(m).trim();
      if (!ms) { toks.push('--placeholder'); continue; }
      if (isReadMethod(ms.toUpperCase())) readOut.push(ms);
      else mutOut.push(ms);
    }
  };
  for (const [k, rawVal] of Object.entries(obj)) {
    if (skipKeys && skipKeys.has(k)) continue;
    if (rawVal === undefined || rawVal === null || rawVal === false) continue;
    const stripped = k.replace(/^-{1,2}/, '');
    const nk = stripped.replace(/([a-z0-9])([A-Z])/g, '$1-$2').toLowerCase().replace(/_/g, '-');
    if (stripped === 'X' || nk === 'method') {
      emitMethod(rawVal);
    } else if (nk === 'placeholder') {
      if (rawVal === true) toks.push('--placeholder');
      else for (const v of [].concat(rawVal)) toks.push('--placeholder', String(v));
    } else if (stripped === 'f' || nk === 'field' || nk === 'form') {
      for (const v of [].concat(rawVal)) toks.push('--field', String(v));
    } else if (stripped === 'F' || nk === 'raw-field') {
      for (const v of [].concat(rawVal)) toks.push('--raw-field', String(v));
    } else if (nk === 'input') {
      for (const v of [].concat(rawVal)) toks.push('--input', String(v));
    } else if (stripped === 'H' || stripped === 'q' || stripped === 't' || stripped === 'p' || stripped === 'i') {
      const takesVal = stripped === 'H' || (stripped === 'p' ? !isGlab : API_OBJ_SAFE_FLAGS[stripped]);
      if (takesVal) {
        for (const v of [].concat(rawVal)) toks.push(`-${stripped}`, String(v));
      } else if (rawVal === true) {
        toks.push(`-${stripped}`);
      } else {
        toks.push('--placeholder');
      }
    } else if (Object.prototype.hasOwnProperty.call(API_OBJ_SAFE_FLAGS, nk)) {
      if (API_OBJ_SAFE_FLAGS[nk]) {
        for (const v of [].concat(rawVal)) toks.push(`--${nk}`, String(v));
      } else if (rawVal === true) {
        toks.push(`--${nk}`);
      } else {
        toks.push('--placeholder');
      }
    } else {
      toks.push('--placeholder');
    }
  }
}
function apiTokens(args, isGlab = false) {
  if (containsNulByte(args)) return ['--placeholder'];
  const toks = [];
  let unsafe = false;
  const asTokens = (v) => {
    const p = parseShell(v);
    if (p.unsafe) unsafe = true;
    return p.cmds.flat();
  };
  const pushRaw = (items) => {
    for (let i = 0; i < items.length; i++) {
      const s = String(items[i]);
      if (/[$`]/.test(s)) {
        if (EXP.cur) EXP.cur.add(s);
        if (SPLIT.cur && (!s.includes('/') || /^[-$`\s]/.test(s) || /\s/.test(s))) SPLIT.cur.add(s);
      }
      toks.push(s);
    }
  };
  if (typeof args === 'string') {
    const strToks = asTokens(args);
    if (unsafe) return ['--placeholder'];
    return strToks;
  }
  if (args === undefined || args === null) return [];
  if (typeof args !== 'object' || Array.isArray(args)) return ['--placeholder'];
  const a = args;
  const topRead = [], topMut = [], topOther = [];
  extractApiObjFlags(a, topOther, { skipKeys: new Set(['args', 'flags']), readOut: topRead, mutOut: topMut, isGlab });
  const flagRead = [], flagMut = [], flagOther = [];
  let flagsRaw = null;
  if (typeof a.flags === 'string') flagsRaw = asTokens(a.flags);
  else if (Array.isArray(a.flags)) {
    if (a.flags.some((x) => typeof x !== 'string')) unsafe = true;
    else flagsRaw = a.flags;
  } else if (a.flags && typeof a.flags === 'object') {
    extractApiObjFlags(a.flags, flagOther, { readOut: flagRead, mutOut: flagMut, isGlab });
  } else if (a.flags !== undefined && a.flags !== null) {
    unsafe = true;
  }
  let argsToks = [];
  if (Array.isArray(a.args)) {
    if (a.args.some((x) => typeof x !== 'string')) unsafe = true;
    else argsToks = a.args;
  } else if (typeof a.args === 'string') {
    argsToks = asTokens(a.args);
  } else if (a.args !== undefined && a.args !== null) {
    unsafe = true;
  }
  if (unsafe) return ['--placeholder'];
  for (const m of [...topRead, ...flagRead]) toks.push('--method', m);
  if (flagsRaw) {
    if (flagsRaw.includes('--')) return ['--placeholder'];
    pushRaw(flagsRaw);
  } else {
    pushRaw(flagOther);
  }
  pushRaw(topOther);
  for (const m of [...flagMut, ...topMut]) toks.push('--method', m);
  pushRaw(argsToks);
  return toks;
}

// Returns { guard, readok, guardCategory } where guardCategory is 'git_merge' | 'operational' | null (null iff !guard).
function classifyTool(name, args) {
  const lname = name.toLowerCase();
  if (NATIVE_MUTATION.has(lname)) return { guard: false, readok: false, guardCategory: null };
  const a = args && typeof args === 'object' ? args : {};
  // mcp__<server>__<tool>: classify on the tool part only, so server names cannot masquerade as verbs/families.
  const parts = name.split('__');
  const toolPart = parts.length >= 3 && /^mcp$/i.test(parts[0]) ? parts.slice(2).join('__') : name;
  const tokens = nameTokens(toolPart);
  const set = new Set(tokens);
  const verb = tokens.find((t) => !PREFIX_TOKENS.has(t)) || '';
  const readFirst = READ_VERBS.has(verb);
  let guard = false;
  let guardCategory = null;

  // merge verb: any `merge` token that is not the noun in "merge request(s)"; `accept` + merge-noun / mr / pr too
  if (!readFirst) {
    for (let i = 0; i < tokens.length; i++) {
      if (/^(auto)?merge[sd]?$/.test(tokens[i]) || tokens[i] === 'automerge') {
        const nextIsRequest = /^requests?$/.test(tokens[i + 1] || '');
        if (!nextIsRequest || set.has('accept')) guard = true;
      }
    }
    if (set.has('accept') && (set.has('mr') || set.has('pr'))) guard = true;
  }
  // remote file/commit writes: default branch (or unspecified branch) needs approval
  const writeish = [...set].some((t) => WRITE.has(t) || t === 'delete');
  const isFileWrite = !readFirst && verb !== 'browser' && (set.has('push')
    || ((set.has('file') || set.has('files') || set.has('contents') || set.has('commit') || set.has('commits')) && writeish));
  if (isFileWrite) {
    const br = a.branch ?? a.ref ?? a.target_branch ?? a.base_branch;
    if (typeof br !== 'string' || !br.trim() || isProtected(br)) guard = true;
  }
  // generic API tool (glab_api): non-GET against a merge endpoint
  // Only a tool that IS the generic API caller (glab_api / gh_api / api) -- not any name that merely contains `api`
  // (create_api_key, get_api_docs): those go through the normal verb logic below.
  const isApi = tokens.filter((t) => !PREFIX_TOKENS.has(t)).join('_') === 'api';
  const apiBin = (lname.includes('gh') || lname.includes('github')) && !lname.includes('glab') && !lname.includes('gitlab') ? 'gh' : 'glab';
  let apiRead = false;
  if (isApi) {
    try {
      withShellMarks(() => {
        const toks = apiTokens(args, apiBin === 'glab');
        const res = evaluateApiCall(apiBin, toks, [], { hasApiPrefix: false, checkOpaqueTarget: true });
        if (res.guard) guard = true;
        apiRead = res.read;
      });
    } catch {
      guard = true;
    }
  }

  const prefixed = parts.length >= 3 && /^mcp$/i.test(parts[0]);
  const serverTokens = prefixed ? nameTokens(parts[1]) : [];
  const srvCompact = (prefixed ? (parts[1] || '') : '').toLowerCase().replace(/[^a-z0-9]/g, '');
  const fullNameTokens = nameTokens(name);
  const isVcsServer = (prefixed && (/^(?:darwin)?vcs$|^github|^gitlab|^gh$|^glab$/.test(srvCompact) || serverTokens.some((t) => t === 'github' || t === 'gitlab' || t === 'vcs' || t === 'gh' || t === 'glab') || hasAdjPair(serverTokens, 'git', 'hub') || hasAdjPair(serverTokens, 'git', 'lab')))
    || (!prefixed && (fullNameTokens.some((t) => ['pr', 'mr', 'pull', 'github', 'gitlab', 'vcs', 'gh', 'glab', 'darwinvcs'].includes(t)) || hasAdjPair(fullNameTokens, 'git', 'hub') || hasAdjPair(fullNameTokens, 'git', 'lab')));
  // Action tokens: server-name prefixes dropped, and `merge` dropped when it is only the noun
  // ("list_merge_requests") or the call is a read verb.
  const act = tokens.filter((t, i) => !PREFIX_TOKENS.has(t)
    && !(/^(auto)?merge[sd]?$/.test(t) && (readFirst || /^requests?$/.test(tokens[i + 1] || ''))));
  if (isVcsServer && (act.some((t) => SAFE_TOKENS.has(t)) || (!readFirst && act.some((t) => VCS_TEXT_WRITE.has(t)) && !act.some((t) => VCS_NON_DISCUSSION.has(t))) || /^(?:post_pr_comment|reply_to_review_comment|post_mr_note)$/i.test(toolPart)) && argsHasUnsafeVcsCommand(args)) {
    return { guard: true, readok: false, guardCategory: 'git_merge' };
  }

  if (guard) guardCategory = 'git_merge'; // VCS merge / default-branch write / merge-endpoint API call
  // Cluster / delivery MCP tools (k8s, OpenShift, ArgoCD, Helm, Kargo, Tekton): a MUTATING verb is operational. A VCS merge
  // verdict above always wins (git_merge is the stricter, SHA-bound rule).
  // `readFirst` (verb = first non-prefix token, e.g. `events` in events_create) must NOT exempt a tool that also carries a mutating
  // verb token: the read verb may just be the resource noun (K8s `events_create`, `pods_list_and_delete`).
  const opWrite = tokens.some((t) => OPERATIONAL_WRITE.has(t));
  if (!guard && (!readFirst || opWrite)) {
    const clusterServer = serverTokens.some((t) => OPERATIONAL_SERVER_TOKENS.has(t)) && !serverTokens.includes('archive');
    // Noun fallback is for UN-prefixed tool names only. A prefixed mcp__<server>__<tool> name is gated by its SERVER, so an unrelated
    // server's `create_pod_label`-style tool is not swept into the sysadmin gate just for sharing cluster vocabulary.
    const clusterNoun = !prefixed && tokens.some((t) => OPERATIONAL_NOUNS.has(t));
    if ((clusterServer || clusterNoun) && opWrite && !FAMILY_TOKENS.has(verb)) { guard = true; guardCategory = 'operational'; }
  }

  // Families are anchored: the tool's FIRST action token must be the family (bb_get_approval, team_send_results),
  // not merely contained somewhere in the name (create_team_discussion).
  const family = FAMILY_TOKENS.has(verb);
  let readok = false;
  if (!guard) {
    if (NATIVE_ALLOW.has(lname)) readok = true;
    else if (isApi) readok = apiRead;
    else if (act.some((t) => HARD_WRITE.has(t))) readok = false;
    else if (family) readok = true;
    // Playwright: observation + navigation only. Anything that evaluates JS, types/fills/uploads/drags, or presses
    // keys can submit forms or act on logged-in pages, so read-only roles don't get it.
    else if (verb === 'browser') readok = tokens.slice(tokens.indexOf('browser') + 1).every((t) => BROWSER_READ.has(t));
    else if (act.some((t) => SAFE_TOKENS.has(t))) readok = true;
    // read-verb-first tools (get_commit, get_workflow_run, list_*) may carry write-ish nouns (commit, run)
    else if (!readFirst && act.some((t) => WRITE.has(t))) readok = false;
    else readok = act.some((t) => READ_VERBS.has(t));
  }
  return { guard, readok, guardCategory };
}

// ---------------------------------------------------------------------------------------------
// Approval verdict (shared by validate-mutations.sh and the Claude HTTP hook)
// ---------------------------------------------------------------------------------------------
// category 'git_merge' (default; anything that is not exactly 'operational'): approval AND approved_mr_sha === local HEAD.
// category 'operational': approval only (no commit to bind to); the ROLE gate (sysadmin) is enforced by the callers.
// `approved` must be the boolean true: truthy non-booleans ("false", 1, {}) are rejected.
const MERGE_HINT = ' Hint: if this was a read-only call, wrap shell variables in double quotes, start endpoints/URLs with literal text, and run gh/glab/git/curl directly (not via xargs, aliases or extensions). For standalone <=16KB gh/glab comment/note commands (single command, no redirects or line continuations), pass a literal "-m/-b" string or quoted cat heredoc ("$(cat <<\'EOF\' ... EOF)") without /merge quick-actions.';

function approvalVerdict(approval, localSha, category = 'git_merge') {
  if (category !== 'operational') category = 'git_merge';
  if (!approval || typeof approval !== 'object' || approval.approved !== true) {
    if (category === 'operational') {
      return { allow: false, reason: 'Operational mutation REFUSED: event not approved by authorized maintainer (bb_get_approval/proxy/approval reports approved=false or was unreachable).' };
    }
    return { allow: false, reason: 'Merge REFUSED: event not approved by authorized maintainer (bb_get_approval/proxy/approval reports approved=false or was unreachable).' + MERGE_HINT };
  }
  const apvCat = approval.approval_category;
  if (apvCat !== undefined && apvCat !== null && apvCat !== '') {
    if (category === 'operational' && apvCat !== 'operational') {
      return { allow: false, reason: `Operational mutation REFUSED: approval category (${String(apvCat)}) does not authorize operational mutations.` };
    }
    if (category !== 'operational' && apvCat !== 'git_merge') {
      return { allow: false, reason: `Merge REFUSED: approval category (${String(apvCat)}) does not authorize git merge.` + MERGE_HINT };
    }
  }
  if (category === 'operational') {
    return { allow: true, reason: '' };
  }
  if (!approval.approved_mr_sha) {
    return { allow: false, reason: `Merge REFUSED: authenticated approval has no bound commit SHA (${approval.approved_mr_sha}), which differs from live HEAD (${localSha || ''}).` + MERGE_HINT };
  }
  if (!localSha) {
    return { allow: false, reason: `Merge REFUSED: live workspace HEAD is empty or unavailable (${localSha || ''}), so it differs from authenticated approval SHA (${approval.approved_mr_sha}).` + MERGE_HINT };
  }
  if (approval.approved_mr_sha !== localSha) {
    return { allow: false, reason: `Merge REFUSED: live HEAD (${localSha}) differs from authenticated approval SHA (${approval.approved_mr_sha}).` + MERGE_HINT };
  }
  return { allow: true, reason: '' };
}

// ---------------------------------------------------------------------------------------------
// Entry points
// ---------------------------------------------------------------------------------------------
// Keep in sync with SHELL_TOOLS in validate-mutations.sh. Claude Code's tool is named `Bash`.
const SHELL_TOOLS = new Set(['bash', 'shell', 'run_in_terminal', 'execute_command', 'run_shell_command', 'run_command', 'execute']);

function hasConflictingEnvelopes(d) {
  if (!d || typeof d !== 'object') return true;
  const count = Number(d.toolCall !== undefined && d.toolCall !== null)
    + Number(d.tool_name !== undefined || d.tool_input !== undefined)
    + Number(d.functionCall !== undefined && d.functionCall !== null);
  return count > 1;
}

// Classify a PreToolUse payload (agy {toolCall:{name,args}} or Claude {tool_name,tool_input}).
// Returns null if malformed, else { name, guard, readok, cmd, isShell, guardCategory }.
function classify(d, opts = {}) {
  CTX.cwd = opts.cwd || undefined;
  CTX.spawns = 0;
  CTX.aliasCache = new Map();
  CTX.deadline = Date.now() + (opts.budgetMs || 1500);
  if (!d || typeof d !== 'object' || Array.isArray(d)) return null;
  if (hasConflictingEnvelopes(d)) return null;
  let name = d.toolCall?.name || d.tool_name || d.functionCall?.name || '';
  if (!name || typeof name !== 'string') return null;
  if (name.includes('\0')) return null;
  name = name.trim();
  if (name.includes('|||')) return null; // would shift the `|||`-delimited fields of main()'s output (guard=0 => fast allow)
  const rawCmd = d.toolCall?.args?.CommandLine ?? d.toolCall?.args?.command ?? (d.tool_input && d.tool_input.command) ?? (d.functionCall?.args?.command) ?? '';
  if (rawCmd !== null && rawCmd !== undefined && typeof rawCmd !== 'string') return null;
  if (typeof rawCmd === 'string' && rawCmd.includes('\0')) return null;
  const cmd = (rawCmd || '').trim();
  const args = d.toolCall?.args !== undefined ? d.toolCall.args : (d.tool_input !== undefined ? d.tool_input : (d.functionCall?.args !== undefined ? d.functionCall.args : {}));
  if (containsNulByte(d)) return null;
  const isShell = SHELL_TOOLS.has(name.toLowerCase());
  if (isShell) {
    const cat = cmd ? shellCategory(cmd) : null;
    return { name, guard: cat !== null, readok: false, cmd, isShell, guardCategory: cat };
  }
  const c = classifyTool(name, args);
  return { name, guard: c.guard, readok: c.readok, cmd, isShell, guardCategory: c.guardCategory ?? (c.guard ? 'git_merge' : null) };
}

function main(raw) {
  const r = classify(JSON.parse(raw));
  if (!r) return '__MALFORMED__';
  const guardField = r.guardCategory === 'operational' ? 2 : (r.guard ? 1 : 0);
  return `OK|||${r.name}|||${guardField}|||${r.readok ? 1 : 0}|||${r.cmd}`;
}

const REDACT_LONG_FLAGS = new Set([
  '--user', '--auth', '--proxy-user', '--http-proxy-user', '--http-user', '--ftp-user',
  '--password', '--http-password', '--http-proxy-password', '--ftp-password', '--oauth2-bearer',
  '--proxy-password', '--cookie', '--netrc-file', '--pass', '--proxy-pass',
]);
const REDACT_CURL_PFX = [
  ['--proxy-u', '--proxy-user'], ['--oa', '--oauth2-bearer'], ['--netrc-f', '--netrc-file'],
  ['--pas', '--password'], ['--proxy-pa', '--proxy-password'], ['--http-pa', '--http-password'],
  ['--http-proxy-p', '--http-proxy-password'], ['--http-u', '--http-user'], ['--http-proxy-u', '--http-proxy-user'],
  ['--ftp-pass', '--ftp-password'], ['--ftp-u', '--ftp-user'],
];
const ESC_DQ_RE_STR = '(?<!\\\\)\\\\"(?:[^"\\\\]|\\\\{2,}"|\\\\+[^"\\\\])*\\\\"';
const SHELL_WORD_RE_STR = `(?:"(?:\\\\.|[^"\\\\])*"|'(?:\\\\.|[^'\\\\])*'|${ESC_DQ_RE_STR}|\\\\.|[^\\s"'\\\\])+`;
function consumeShellWordOrUnclosed(s, start) {
  let i = start;
  while (i < s.length && !/\s/.test(s[i])) {
    const ch = s[i];
    if (ch === '"') {
      i++;
      while (i < s.length && s[i] !== '"') {
        if (s[i] === '\\') i += i + 1 < s.length ? 2 : 1;
        else i++;
      }
      if (i >= s.length) return s.length;
      i++;
      continue;
    }
    if (ch === "'") {
      const k = s.indexOf("'", i + 1);
      if (k === -1) return s.length;
      i = k + 1;
      continue;
    }
    if (ch === '\\') {
      let run = 0;
      while (i + run < s.length && s[i + run] === '\\') run++;
      if (i + run < s.length && (s[i + run] === '"' || s[i + run] === "'")) {
        const q = s[i + run];
        let k = i + run + 1;
        let closed = false;
        while (k < s.length) {
          if (s[k] === '\\') {
            let r2 = 0;
            while (k + r2 < s.length && s[k + r2] === '\\') r2++;
            if (s[k + r2] === q) {
              if (r2 === run) { i = k + r2 + 1; closed = true; break; }
              if (r2 < run) break;
              k += r2 + 1; continue;
            }
            k += r2; continue;
          }
          if (s[k] === q) break;
          k++;
        }
        if (!closed) return s.length;
        continue;
      }
      i += run === 1 && i + 1 < s.length ? 2 : run;
      continue;
    }
    i++;
  }
  return i;
}
const AUTH_SCHEME_RE = /^(?:Bearer|Basic|Token|Digest|AWS4-HMAC-SHA256)$/i;
function consumeTrailingHeaderWords(s, start, emptyInside = false) {
  let end = start;
  const consumeSchemeAndArg = () => {
    let prev = s.slice(start, end).trim();
    while (end < s.length) {
      const ws = /^[ \t]+/.exec(s.slice(end));
      if (!ws) break;
      const tokStart = end + ws[0].length;
      if (tokStart >= s.length || /[;&|]/.test(s[tokStart])) break;
      const nextSlice = s.slice(tokStart);
      if (/^[a-zA-Z]+:\/\//.test(nextSlice)) break;
      if (!AUTH_SCHEME_RE.test(prev) && /^-[A-Za-z0-9]|^--/.test(nextSlice)) break;
      const tokEnd = consumeShellWordOrUnclosed(s, tokStart);
      prev = s.slice(tokStart, tokEnd);
      end = tokEnd;
    }
  };
  if (end < s.length && !/[\s;&|]/.test(s[end])) {
    end = consumeShellWordOrUnclosed(s, end);
    consumeSchemeAndArg();
  } else if (emptyInside && end < s.length) {
    const ws = /^[ \t]+/.exec(s.slice(end));
    if (ws) {
      const tokStart = end + ws[0].length;
      if (tokStart < s.length && !/[;&|]/.test(s[tokStart]) && !/^(?:[a-zA-Z]+:\/\/|-[A-Za-z0-9]|--)/.test(s.slice(tokStart))) {
        end = consumeShellWordOrUnclosed(s, tokStart);
        consumeSchemeAndArg();
      }
    }
  }
  return end;
}
function consumeKeyValEnd(s, start, isEnv = false) {
  if (s.startsWith('<redacted>', start)) return start;
  let i = start;
  const schemeM = /^(?:Bearer|Basic|Token|Digest|AWS4-HMAC-SHA256)[ \t]+/i.exec(s.slice(i));
  if (schemeM) i += schemeM[0].length;
  let sawPrefix = false;
  let escClosed = false;
  const stopRe = isEnv ? /\s/ : /[\s,;}\]]/;
  while (i < s.length && !stopRe.test(s[i])) {
    const ch = s[i];
    if (ch === '"' || ch === "'") {
      if (!isEnv && escClosed && i + 1 < s.length && /[,;}\]]/.test(s[i + 1])) break;
      const q = ch;
      let k = i + 1;
      while (k < s.length && s[k] !== q) {
        if (q === '"' && s[k] === '\\') k += k + 1 < s.length ? 2 : 1;
        else k++;
      }
      if (k >= s.length) {
        if (sawPrefix) {
          while (i < s.length && !/\s/.test(s[i])) i++;
        } else if (q === '"') {
          i++;
          let inSq = false;
          while (i < s.length) {
            if (s[i] === "'") {
              if (!inSq) {
                if (i + 1 < s.length && !/[\s;&|]/.test(s[i + 1])) { inSq = true; i++; continue; }
                break;
              }
              inSq = false;
              if (i + 1 < s.length && !/[\s;&|]/.test(s[i + 1])) { i++; continue; }
              break;
            }
            if (!inSq && s[i] === '\\') i += i + 1 < s.length ? 2 : 1;
            else i++;
          }
        } else {
          i = s.length;
        }
        return i;
      }
      i = k + 1;
      sawPrefix = true;
      escClosed = false;
      continue;
    }
    if (ch === '\\') {
      let run = 0;
      while (i + run < s.length && s[i + run] === '\\') run++;
      if (i + run < s.length && (s[i + run] === '"' || s[i + run] === "'")) {
        const q = s[i + run];
        let k = i + run + 1;
        let closed = false;
        while (k < s.length) {
          if (s[k] === '\\') {
            let r2 = 0;
            while (k + r2 < s.length && s[k + r2] === '\\') r2++;
            if (s[k + r2] === q) {
              if (r2 === run) { i = k + r2 + 1; closed = true; break; }
              if (r2 < run) break;
              k += r2 + 1; continue;
            }
            k += r2; continue;
          }
          if (s[k] === q) break;
          k++;
        }
        if (!closed) {
          if (sawPrefix) {
            while (i < s.length && !/\s/.test(s[i])) i++;
          } else {
            i += run + 1;
            while (i < s.length && s[i] !== q) {
              if (s[i] === '\\') i += i + 1 < s.length ? 2 : 1;
              else i++;
            }
          }
          return i;
        }
        sawPrefix = true;
        escClosed = true;
        continue;
      }
      if (!isEnv && i + run < s.length && /[,;}\]]/.test(s[i + run])) {
        i += run + 1;
      } else {
        i += run === 1 && i + 1 < s.length ? 2 : run;
      }
      sawPrefix = true;
      escClosed = false;
      continue;
    }
    i++;
    sawPrefix = true;
    escClosed = false;
  }
  return i;
}
function redactCmd(str) {
  let s = String(str || '').replace(/\\\n/g, '');
  if (s.includes('@')) {
    s = s.replace(/:\/\/[^\s"'<>]+@/g, '://<redacted>@');
    s = s.replace(/(^|[\s=])([^\s/:@=]+:[^\s/@]+(?:@[^\s/@]+)*@)/g, '$1<redacted>@');
  }
  const tokTail = '[A-Za-z0-9_-]+(?:\\.[A-Za-z0-9_-]+)*';
  s = s.replace(new RegExp(`\\b(ghp_|gho_|ghu_|ghs_|github_pat_|ghr_|glpat-|glptt-|gldt-|glrt-|glcbt-|glsoat-|glimt-|glft-|AKIA|ASIA|AIza|sk-proj-?|sk-ant-|xox[bpoas]-|xapp-|ya29\\.)${tokTail}`, 'g'), '$1<redacted>');
  s = s.replace(/\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+/g, '<redacted>');
  const certPfx = '((?:^|\\s)(?:-(?!-)[A-Za-z0-9]*E(?:=|\\s*)|--cert(?:=|\\s+)))';
  const certClosedRe = new RegExp(
    `${certPfx}(?:"((?:\\\\.|[^"\\\\:])+):(?:\\\\.|[^"\\\\])*"|'([^':]+):[^']*'|(\\\\+)"((?:\\\\{2,}"|\\\\+[^"\\\\:]|[^"\\\\:])+):(?:\\\\{2,}"|\\\\+[^"\\\\]|[^"\\\\])*\\\\+")`,
    'g',
  );
  let certOut = '', certPos = 0, cm;
  while ((cm = certClosedRe.exec(s)) !== null) {
    const [, pfx, dq, sq, bs, edq] = cm;
    const end = consumeShellWordOrUnclosed(s, certClosedRe.lastIndex);
    const repl = dq !== undefined ? `${pfx}"${dq}:<redacted>"` : sq !== undefined ? `${pfx}'${sq}:<redacted>'` : `${pfx}${bs}"${edq}:<redacted>${bs}"`;
    certOut += s.slice(certPos, cm.index) + repl;
    certPos = end;
    certClosedRe.lastIndex = end;
  }
  s = certOut + s.slice(certPos);
  s = s.replace(
    new RegExp(`${certPfx}(?:"([^":]+):(?:\\\\.|[^"\\\\])*$|'([^':]+):[^']*$|(\\\\+)"([^"\\\\:]+):[\\s\\S]*$)`, 'g'),
    (_, pfx, dq, sq, bs, edq) => (dq !== undefined ? `${pfx}"${dq}:<redacted>"` : sq !== undefined ? `${pfx}'${sq}:<redacted>'` : `${pfx}${bs}"${edq}:<redacted>${bs}"`),
  );
  s = s.replace(
    new RegExp(`${certPfx}(?:[^\\s:"'\\\\]+(?:"(?:\\\\.|[^"\\\\])*$|'[^']*$|\\\\+["'][\\s\\S]*$))`, 'g'),
    '$1<redacted>',
  );
  s = s.replace(
    new RegExp(`(${certPfx.slice(1, -1)}(?:"(?:\\\\.|[^"\\\\])*"|'(?:\\\\.|[^'\\\\])*'|\\\\.|[^\\s"'\\\\:])+):(?:[^\\s"'\\\\]*(?:"(?:\\\\.|[^"\\\\])*$|'[^']*$|\\\\+["'][\\s\\S]*$)|${SHELL_WORD_RE_STR})`, 'g'),
    '$1:<redacted>',
  );
  const flagRe = /(^|\s)(--[A-Za-z0-9-]+|-(?!-)[A-Za-z0-9]*[uaUb])(=|\s+)?/g;
  const isRedactLongFlag = (f) => {
    const lc = f.toLowerCase();
    return REDACT_LONG_FLAGS.has(lc) || REDACT_CURL_PFX.some(([minP, full]) => lc.startsWith(minP) && full.startsWith(lc));
  };
  let out = '', pos = 0, m;
  while ((m = flagRe.exec(s)) !== null) {
    const [full, pre, flag, sep] = m;
    if (flag.startsWith('--') && !isRedactLongFlag(flag)) {
      flagRe.lastIndex = m.index + pre.length + flag.length;
      continue;
    }
    const valStart = m.index + full.length;
    if (valStart >= s.length) continue;
    const valEnd = consumeShellWordOrUnclosed(s, valStart);
    if (valEnd === valStart) continue;
    const valTok = s.slice(valStart, valEnd);
    if (sep && /^\s+$/.test(sep) && (/^-[uaUb]$/.test(valTok) || isRedactLongFlag(valTok)) && /^\s+\S/.test(s.slice(valEnd))) {
      flagRe.lastIndex = m.index + pre.length + flag.length;
      continue;
    }
    out += s.slice(pos, m.index) + `${pre}${flag} <redacted>`;
    pos = valEnd;
    flagRe.lastIndex = valEnd;
  }
  s = out + s.slice(pos);
  const secretCore = '(?:authorization|token|api[-_]?key|private[-_]?key|access[-_]?key|bearer|secret|password)';
  const hdrRe = `(?:[A-Za-z0-9_-]*${secretCore}|cookie|set-cookie|x-(?:auth|session)[A-Za-z0-9_-]*)`;
  const envKeyRe = `(?:[A-Za-z0-9_-]*(?:${secretCore}|auth)[A-Za-z0-9_-]*|cookie|set-cookie|x-(?:auth|session)[A-Za-z0-9_-]*)`;
  const escHdrRe = new RegExp(`(?<!\\\\)(\\\\+)(['"])[ \\t]*(${hdrRe})[ \\t]*:[ \\t]*`, 'gi');
  let escOut = '', escPos = 0, em;
  while ((em = escHdrRe.exec(s)) !== null) {
    const [, openBs, q, key] = em;
    let k = escHdrRe.lastIndex, closeEnd = -1;
    while (k < s.length) {
      if (s[k] === '\\') {
        let run = 0;
        while (k + run < s.length && s[k + run] === '\\') run++;
        if (s[k + run] === q) {
          if (run === openBs.length) { closeEnd = k + run + 1; break; }
          if (run < openBs.length) break;
          k += run + 1; continue;
        }
        k += run; continue;
      }
      if (s[k] === q) break;
      k++;
    }
    if (closeEnd !== -1) {
      const emptyInside = s.slice(escHdrRe.lastIndex, closeEnd - openBs.length - 1).trim() === '';
      const end = consumeTrailingHeaderWords(s, closeEnd, emptyInside);
      escOut += s.slice(escPos, em.index) + `${openBs}${q}${key}: <redacted>${openBs}${q}`;
      escPos = end;
      escHdrRe.lastIndex = end;
    } else {
      escOut += s.slice(escPos, em.index) + `${openBs}${q}${key}: <redacted>${openBs}${q}`;
      escPos = s.length;
      break;
    }
  }
  s = escOut + s.slice(escPos);
  const redactQuotedHeaders = (input, q) => {
    const re = new RegExp(`((?<=^|[^\\\\])(?:\\\\\\\\)*)${q}[ \\t]*(${hdrRe})[ \\t]*:[ \\t]*`, 'gi');
    let qOut = '', qPos = 0, qm;
    while ((qm = re.exec(input)) !== null) {
      const [, bs, key] = qm;
      let k = re.lastIndex;
      while (k < input.length && input[k] !== q) {
        if (q === '"' && input[k] === '\\') k += k + 1 < input.length ? 2 : 1;
        else k++;
      }
      const emptyInside = input.slice(re.lastIndex, k).trim() === '';
      const end = k < input.length ? consumeTrailingHeaderWords(input, k + 1, emptyInside) : input.length;
      qOut += input.slice(qPos, qm.index) + `${bs}${q}${key}: <redacted>${q}`;
      qPos = end;
      re.lastIndex = end;
    }
    return qOut + input.slice(qPos);
  };
  s = redactQuotedHeaders(s, '"');
  s = redactQuotedHeaders(s, "'");
  const kvKeyRe = new RegExp(`(?<![A-Za-z0-9_-])(?:(${hdrRe})([ \\t]*(?:[\\\\*"']+[ \\t]*)?:[ \\t]*)|(${envKeyRe})([ \\t]*(?:[\\\\*"']+[ \\t]*)?=[ \\t]*))`, 'gi');
  let kvOut = '', kvPos = 0, km;
  while ((km = kvKeyRe.exec(s)) !== null) {
    const valStart = kvKeyRe.lastIndex;
    const valEnd = consumeKeyValEnd(s, valStart, Boolean(km[3]));
    if (valEnd === valStart) continue;
    kvOut += s.slice(kvPos, km.index) + `${km[1] || km[3]}${km[2] || km[4]}<redacted>`;
    kvPos = valEnd;
    kvKeyRe.lastIndex = valEnd;
  }
  return kvOut + s.slice(kvPos);
}

function expandHomePrefix(p, fallbackHome) {
  const home = (process.env.HOME || fallbackHome).replace(/\/+$/, '') || '/';
  const rawPwd = (() => { try { return process.cwd(); } catch { return (process.env.PWD && path.isAbsolute(process.env.PWD)) ? process.env.PWD : '/'; } })();
  const pwd = rawPwd.replace(/\/+$/, '') || '/';
  const joinRoot = (root, rest) => (root === '/' ? `/${rest}` : `${root}/${rest}`);
  if (p === '~' || p === '$HOME' || p === '${HOME}') return home;
  if (p === '~+') return pwd;
  if (p.startsWith('~/')) return joinRoot(home, p.slice(2));
  if (p.startsWith('~+/')) return joinRoot(pwd, p.slice(3));
  if (p.startsWith('$HOME/')) return joinRoot(home, p.slice(6));
  if (p.startsWith('${HOME}/')) return joinRoot(home, p.slice(8));
  return p;
}

function extractMutationTargets(d) {
  const args = d?.toolCall?.args ?? d?.tool_input ?? d?.functionCall?.args ?? {};
  const keys = ['TargetFile', 'file_path', 'path', 'Path', 'target_file', 'filePath', 'notebook_path'];
  const rawList = [];
  const grabRaw = (o) => {
    if (!o || typeof o !== 'object') return;
    for (const k of keys) { if (typeof o[k] === 'string' && o[k]) rawList.push(o[k]); }
  };
  grabRaw(args);
  if (Array.isArray(args.edits)) args.edits.forEach(grabRaw);

  const out = new Set();
  const addResolved = (val) => {
    if (typeof val !== 'string') return;
    const v = val.trim();
    if (!v) return;
    out.add(v);
    let c = expandHomePrefix(v, '/root');
    c = path.posix.resolve(process.cwd(), c);
    let cur = c, real = c;
    while (cur && cur !== '/') {
      try {
        if (fs.existsSync(cur)) {
          real = path.posix.join(fs.realpathSync(cur), c.slice(cur.length));
          break;
        }
      } catch {}
      cur = path.posix.dirname(cur);
    }
    out.add(c);
    out.add(real);
  };
  for (const k of keys) addResolved(args[k]);
  if (Array.isArray(args.edits)) {
    for (const e of args.edits) {
      if (e && typeof e === 'object') for (const k of keys) addResolved(e[k]);
    }
  }
  const resolved = out.size ? Array.from(out).join('\n') : (Object.keys(args).length ? '' : '__EMPTY__');
  return { raw: rawList.join('\n'), resolved };
}

const MAX_UNWRAPPED_LINES = 512;
const MAX_UNWRAPPED_CHARS = 131072;

const UNWRAP_FAIL = Symbol('unwrap_fail');
function collectUnwrappedNorms(str, depth = 0, out = [], state = { chars: 0, truncated: false }) {
  if (SPLIT.cur === null) return withShellMarks(() => collectUnwrappedNorms(str, depth, out, state));
  if (depth > MAX_DEPTH || out.length >= MAX_UNWRAPPED_LINES || state.chars >= MAX_UNWRAPPED_CHARS) {
    state.truncated = true;
    return out;
  }
  const p = parseShell(str);
  if (p.unsafe) {
    state.truncated = true;
    return out;
  }
  const safeMask = (s) => {
    try { return canonicalizePaths(maskQuotes(stripToolResults(joinContinuationsAndValidate(s)), 0)); }
    catch { state.truncated = true; return s; }
  };
  const pushOut = (line) => {
    if (!line || out.includes(line)) return;
    if (out.length >= MAX_UNWRAPPED_LINES || state.chars + line.length > MAX_UNWRAPPED_CHARS) {
      state.truncated = true;
      return;
    }
    out.push(line);
    state.chars += line.length;
  };
  const BAD_TOK_RE = /[\s;&|`()"'\\]/;
  const pushNormToks = (toks) => {
    if (!toks.length) return;
    pushOut(toks.map((tk) => tk.replace(/[\s;&|`()"'\\]+/g, '_')).join(' '));
  };
  const emitIfUnwrapped = (toks, d, origLen, hasRedirs) => {
    if (d > 0 || hasRedirs || toks.length !== origLen || toks.some((tk) => BAD_TOK_RE.test(tk))) {
      pushNormToks(toks);
    }
    return null;
  };
  const unwrapTokens = (tokens, d, origLen, hasRedirs, pipedStdin = false) => {
    if (d > MAX_DEPTH || out.length >= MAX_UNWRAPPED_LINES || state.chars >= MAX_UNWRAPPED_CHARS) {
      state.truncated = true;
      return null;
    }
    const walkRes = walkShellTokens(tokens, d, { pipedStdin }, {
      initVal: null,
      failVal: UNWRAP_FAIL,
      combine: (a, b) => (a === UNWRAP_FAIL || b === UNWRAP_FAIL ? UNWRAP_FAIL : null),
      isFail: (v) => v === UNWRAP_FAIL,
      unwrapOnly: true,
      evalFailClosed: false,
      findEmptyFail: false,
      onString: (s, nd) => {
        pushOut(safeMask(s));
        collectUnwrappedNorms(s, nd, out, state);
        return null;
      },
      onEval: (evalArgs, nd) => {
        const joined = evalArgs.join(' ');
        try {
          const preMasked = stripToolResults(joinContinuationsAndValidate(joined));
          pushOut(canonicalizePaths(maskQuotes(preMasked, 0)));
          pushOut(canonicalizePaths(maskQuotes(preMasked, 0, true).replace(/["'\\]+/g, '')));
        } catch {
          state.truncated = true;
          pushOut(joined);
        }
        collectUnwrappedNorms(joined, nd + 1, out, state);
        return null;
      },
      onRecurse: (toks, nd, nextCtx) => unwrapTokens(toks, nd, toks.length, Boolean(toks.redirs?.length), Boolean(nextCtx?.pipedStdin)),
      onEmpty: () => null,
      onConfigFile: null,
      onGhGlabApi: (bin, rest) => emitIfUnwrapped([bin, ...rest], d, origLen, hasRedirs),
      onTail: (t) => emitIfUnwrapped(t, d, origLen, hasRedirs),
    });
    if (walkRes === UNWRAP_FAIL) state.truncated = true;
    return walkRes;
  };
  for (const cmd of p.cmds) {
    unwrapTokens(cmd, depth, cmd.length, Boolean(cmd.redirs?.length), Boolean(cmd.piped || cmd.inputRedir));
  }
  for (const n of p.nested) collectUnwrappedNorms(n, depth + 1, out, state);
  return out;
}

if (require.main === module) {
  if (process.argv[2] === '--json') {
    // node merge-guard.js --json < payload  =>  JSON classify() result, or `null` if malformed.
    // MERGE_GUARD_CWD: directory git lookups must run in (the Claude HTTP hook runs us as a child process so the
    // sidecar's event loop never blocks on git).
    const chunks = [];
    process.stdin.on('data', (c) => chunks.push(c));
    process.stdin.on('end', () => {
      let out = 'null';
      try {
        const rawBuf = Buffer.concat(chunks);
        if (!rawBuf.includes(0)) {
          const raw = rawBuf.toString('utf8');
          out = JSON.stringify(classify(JSON.parse(raw), { cwd: process.env.MERGE_GUARD_CWD || undefined, budgetMs: 1500 }));
        }
      } catch { out = 'null'; }
      process.stdout.write(out);
    });

  } else if (process.argv[2] === '--normalize') {
    const flatten = process.argv.includes('--flatten-newlines');
    const wantGitLitOk = process.argv.includes('--git-lit-ok');
    const chunks = [];
    process.stdin.on('data', (c) => chunks.push(c));
    process.stdin.on('end', () => {
      const rawBuf = Buffer.concat(chunks);
      if (rawBuf.includes(0)) process.exit(2);
      const raw = rawBuf.toString('utf8');
      let stripped, norm, mut, gitLitOk = '0', truncated = false;
      try {
        const joined = joinContinuationsAndValidate(raw);
        stripped = canonicalizePaths(stripToolResults(joined));
        norm = canonicalizePaths(maskQuotes(stripped, 0));
        const unwrapState = { chars: 0, truncated: false };
        const unwrapped = collectUnwrappedNorms(stripped, 0, [], unwrapState);
        truncated = unwrapState.truncated;
        if (unwrapped.length) norm = `${norm}\n${unwrapped.join('\n')}`;
        mut = truncated ? '1' : ((hasReadOnlyHttpMutation(raw) || hasReadOnlyHttpMutation(stripped)) ? '1' : '0');
        gitLitOk = (wantGitLitOk && !truncated && mut === '0' && isPureReadOnlySearchPrintCmd(joined) && isPureReadOnlySearchPrintCmd(stripped)) ? '1' : '0';
      } catch (e) {
        if (e && e.message === 'NUL') process.exit(2);
        process.exit(1);
      }
      if (flatten) {
        stripped = stripped.replace(/\n/g, ';');
        norm = norm.replace(/\n/g, ';');
      }
      if (stripped.includes('\0') || norm.includes('\0')) process.exit(2);
      if (truncated) process.exit(3);
      process.stdout.write("OK\0" + stripped + "\0" + norm + "\0" + mut + (wantGitLitOk ? "\0" + gitLitOk : "") + "\0", () => process.exit(0));
    });
  } else if (process.argv[2] === '--readonly') {
    // node merge-guard.js --readonly <role>  =>  1 | 0 (shared predicate, ../roles.js)
    let ro = true;
    try { ro = require('../roles').isReadOnlyRoleName(process.argv[3]); } catch { ro = true; }
    process.stdout.write(ro ? '1' : '0');
  } else if (process.argv[2] === '--redact') {
    const idx = process.argv.indexOf('--redact') + 1;
    const rest = process.argv.slice(idx);
    if (rest[0] === '--') rest.shift();
    if (rest.length > 0) {
      process.stdout.write(redactCmd(rest.join(' ')));
    } else {
      const chunks = [];
      process.stdin.on('data', (c) => chunks.push(c));
      process.stdin.on('end', () => { process.stdout.write(redactCmd(Buffer.concat(chunks).toString('utf8'))); });
    }
  } else if (process.argv[2] === '--verdict') {
    // node merge-guard.js --verdict [--] <approval-json> <local-sha> [category]  =>  ALLOW||| | BLOCK|||<reason>
    const args = process.argv.slice(process.argv.indexOf('--verdict') + 1);
    if (args[0] === '--') args.shift();
    const [rawApproval, sha = '', category = 'git_merge'] = args;
    let approval = null;
    try { approval = JSON.parse(rawApproval || ''); } catch { approval = null; }
    const v = approvalVerdict(approval, sha, category);
    process.stdout.write(`${v.allow ? 'ALLOW' : 'BLOCK'}|||${v.reason}`);
  } else {
    const hookMode = process.argv[2] === '--hook';
    const chunks = [];
    process.stdin.on('data', (c) => chunks.push(c));
    process.stdin.on('end', () => {
      const rawBuf = Buffer.concat(chunks);
      if (rawBuf.length === 0 || rawBuf.includes(0)) {
        process.stdout.write(hookMode ? '__MALFORMED__\0' : '__MALFORMED__');
        return;
      }
      const raw = rawBuf.toString('utf8');
      if (hookMode) {
        let out = '__MALFORMED__\0';
        try {
          const parsed = JSON.parse(raw);
          const r = classify(parsed);
          if (r) {
            const guardField = r.guardCategory === 'operational' ? 2 : (r.guard ? 1 : 0);
            const head = `OK|||${r.name}|||${guardField}|||${r.readok ? 1 : 0}|||${r.cmd}`;
            if (NATIVE_MUTATION.has(r.name.toLowerCase())) {
              const targets = extractMutationTargets(parsed);
              if (targets.raw.includes('\0') || targets.resolved.includes('\0')) {
                out = '__MALFORMED__\0';
              } else {
                out = `${head}\0${targets.raw}\0${targets.resolved}\0`;
              }
            } else {
              out = `${head}\0`;
            }
          }
        } catch { out = '__MALFORMED__\0'; }
        process.stdout.write(out);
        return;
      }
      let out;
      try { out = main(raw); } catch { out = '__MALFORMED__'; }
      process.stdout.write(out);
    });
  }
}

module.exports = { shellNeedsGuard, classifyTool, classify, approvalVerdict, parseShell, SHELL_TOOLS, NATIVE_MUTATION, hasReadOnlyHttpMutation, hasConflictingEnvelopes, redactCmd, containsNulByte };



const UUID_SEG_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
function stripToolResults(str) {
  let re = /(^|[\s=<>"'@,]|:(?!\/\/))([^\s=<>"'@,;:|&()]+)/g;
  return str.replace(re, (m, prefix, p) => {
    if (!p.includes('/.claude/projects/')) return m;
    let parts = p.split('/');
    let tcIdx = parts.indexOf('.claude');
    if (tcIdx === -1 || parts[tcIdx + 1] !== 'projects') return m;
    const trRel = parts[tcIdx + 3] === 'tool-results' ? 3 : parts[tcIdx + 4] === 'tool-results' ? 4 : -1;
    if (trRel === -1 || tcIdx + trRel + 2 !== parts.length) return m;
    if (trRel === 4 && !UUID_SEG_RE.test(parts[tcIdx + 3])) return m;
    if (parts.some((s, idx) => s === '.' || s === '..' || (idx > 0 && !s))) return m;
    const fullPath = expandHomePrefix(p, os.homedir());

    try {
      if (!path.isAbsolute(fullPath)) return m;
      let cur = '/';
      let segments = fullPath.split('/').filter(Boolean);
      const fpTcIdx = segments.indexOf('.claude');
      if (fpTcIdx === -1 || fpTcIdx + trRel + 1 !== segments.length - 1) return m;
      if (segments[fpTcIdx + 1] !== 'projects' || segments[fpTcIdx + trRel] !== 'tool-results') return m;
      for (let seg of segments) {
        cur = path.join(cur, seg);
        let st = fs.lstatSync(cur);
        if (st.isSymbolicLink()) return m;
      }
      let st = fs.lstatSync(fullPath);
      if (!st.isFile() || st.nlink !== 1) return m;
      const toolResultsDir = '/' + segments.slice(0, fpTcIdx + trRel + 1).join('/');
      if (!fs.realpathSync(fullPath).startsWith(fs.realpathSync(toolResultsDir) + path.sep)) return m;
      return prefix + '/tmp/claude-tool-result-ok';
    } catch (e) {
      return m;
    }
  });
}

function canonicalizePaths(cmdStr) {
  const curCwd = process.cwd();
  const curHome = os.homedir();
  const unquotedCmd = (() => {
    try { return maskQuotes(cmdStr, 0, true).replace(/["'\\]+/g, ''); }
    catch { return cmdStr.replace(/["'\\]+/g, ''); }
  })();
  const unquotedHasCd = /\b(cd|pushd)\b/.test(unquotedCmd);
  const stripOuterQ = (s) => s.replace(/^["'\\]+|["'\\]+$/g, '');
  const segFirstEnvChdirEnd = (seg, segStart) => {
    const toks = [];
    const tokRe = /\S+/g;
    let tm;
    while ((tm = tokRe.exec(seg)) !== null) {
      toks.push({ text: tm[0], start: tm.index, end: tm.index + tm[0].length });
    }
    for (let idx = 0; idx < toks.length; ) {
      const cleanTok = stripOuterQ(toks[idx].text.replace(/^[({!]+/, ''));
      if (!cleanTok) { idx++; continue; }
      if (isAssign(cleanTok)) { idx++; continue; }
      const bin = base(cleanTok).toLowerCase();
      if (bin === 'env') {
        let j = idx + 1;
        while (j < toks.length) {
          const t = stripOuterQ(toks[j].text);
          if (t === '--') { j++; break; }
          if (/^-[i0v]*C$/.test(t) || /^--c[a-z-]*$/.test(t)) {
            return segStart + (j + 1 < toks.length ? toks[j + 1].end : toks[j].end);
          }
          if (/^-[i0v]*C.+/.test(t) || /^--c[a-z-]*=/.test(t)) {
            return segStart + toks[j].end;
          }
          if (/^-[i0v]*[uSa]$/.test(t) || /^--(?:unset|split-string|argv0)$/.test(t)) {
            j += 2;
            continue;
          }
          if (/^-[i0v]*[uSa].+/.test(t) || isAssign(t) || t.startsWith('-')) {
            j++;
            continue;
          }
          break;
        }
        idx = j;
        continue;
      }
      if (bin === 'su' || bin === 'runuser' || bin === 'eval') {
        idx++;
        while (idx < toks.length) {
          const t = stripOuterQ(toks[idx].text);
          if (!t.startsWith('-')) break;
          if (t === '--') { idx++; break; }
          if (bin !== 'eval' && /^(-[csgGwu]|--(?:command|session-command|shell|group|supp-group|user|whitelist-environment))$/.test(t)) idx += 2;
          else idx++;
        }
        if (bin !== 'eval' && idx < toks.length) idx++;
        continue;
      }
      if (!Object.prototype.hasOwnProperty.call(WRAP, bin)) return -1;
      const spec = WRAP[bin];
      idx++;
      const sv = spec.shortValued || '';
      while (idx < toks.length) {
        const t = stripOuterQ(toks[idx].text);
        if (!t.startsWith('-') || t.length <= 1) break;
        idx++;
        if (t === '--') break;
        if (t.startsWith('--')) {
          if (!t.includes('=') && spec.valued && spec.valued.has(t) && idx < toks.length) idx++;
        } else {
          const lastCh = t[t.length - 1];
          if (sv.includes(lastCh) && !t.slice(1, -1).split('').some((c) => sv.includes(c)) && idx < toks.length) {
            idx++;
          }
        }
      }
      idx += spec.pos || 0;
    }
    return -1;
  };
  const envChdirSpans = [];
  if (cmdStr.includes('env')) {
    let segStart = 0;
    for (let i = 0; i <= cmdStr.length; i++) {
      if (i === cmdStr.length || /[;&|\n]/.test(cmdStr[i])) {
        const chdirEnd = segFirstEnvChdirEnd(cmdStr.slice(segStart, i), segStart);
        if (chdirEnd !== -1) envChdirSpans.push([chdirEnd, i]);
        segStart = i + 1;
      }
    }
  }
  let spanIdx = 0;
  const offsetHasEnvChdir = (offset) => {
    while (spanIdx < envChdirSpans.length && offset >= envChdirSpans[spanIdx][1]) spanIdx++;
    return spanIdx < envChdirSpans.length && offset >= envChdirSpans[spanIdx][0];
  };
  const splitBraceAware = (str) => {
    const out = [];
    let cur = '', bDepth = 0;
    for (let i = 0; i < str.length; i++) {
      const ch = str[i];
      if (ch === '{') { bDepth++; cur += ch; }
      else if (ch === '}') { if (bDepth > 0) bDepth--; cur += ch; }
      else if (ch === '/' && bDepth === 0) { out.push(cur); cur = ''; }
      else cur += ch;
    }
    out.push(cur);
    return out;
  };
  const canonOne = (p, nextChar, hasCdOrPushd) => {
    if (!p || p.startsWith('://') || p.includes('://')) return p;
    const isTilde = p === '~' || p.startsWith('~/') || (!hasCdOrPushd && (p === '~+' || p.startsWith('~+/')));
    const isHome = p.startsWith('$HOME/') || p.startsWith('${HOME}/');
    const isAbs = p.startsWith('/');
    const hasDotDot = /(^|\/)\.\.(\/|$)/.test(p);
    const hasSlashDot = /\/\.(?:\/|$)/.test(p);
    if (!isTilde && !isHome && !isAbs && !hasDotDot && !hasSlashDot) return p;

    let expanded = p;
    const sameWordCont = Boolean(nextChar && '"\'\\$`'.includes(nextChar));
    const trailingDotCont = sameWordCont && /(^|\/)\.\.?$/.test(p);
    if (isTilde || isHome) expanded = expandHomePrefix(p, curHome);
    else if (!isAbs && hasDotDot && !hasCdOrPushd && !p.startsWith('~') && !trailingDotCont) {
      if (!/[{}()`$*?\[]/.test(p)) {
        expanded = path.posix.resolve(curCwd, expanded);
      } else {
        const rawParts = splitBraceAware(expanded);
        const dynIdx = rawParts.findIndex((seg) => /[{}()`$*?\[]/.test(seg));
        if (dynIdx > 0) {
          const staticPfx = rawParts.slice(0, dynIdx).join('/');
          if (/(^|\/)\.\.(\/|$)/.test(staticPfx)) {
            const resolvedPfx = path.posix.resolve(curCwd, staticPfx);
            const dynTail = rawParts.slice(dynIdx).join('/');
            expanded = (resolvedPfx === '/' ? '/' : `${resolvedPfx}/`) + dynTail;
          }
        }
      }
    }
    if (trailingDotCont) return expanded;

    const parts = splitBraceAware(expanded);
    const res = [];
    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      const isLast = i === parts.length - 1;
      if (part === '' && i > 0 && !isLast) continue;
      if (part === '.' && !(isLast && sameWordCont)) continue;
      if (part === '..') {
        if (isLast && sameWordCont) { res.push('..'); continue; }
        const isProcSymlink = res[0] === '' && res[1] === 'proc'
          && ((res.length === 4 && /^(root|cwd|task)$/.test(res[3])) || (res.length === 5 && res[3] === 'fd'));
        const isSymRoot = res.length === 1 && /^[~$]/.test(res[0]);
        const last = res[res.length - 1];
        const hasSlash = last && last.includes('/');
        const isDynamicSeg = last && /[$`*?\[]/.test(last);
        if (res.length > 0 && last !== '..' && !isProcSymlink && !isSymRoot && !hasSlash && !isDynamicSeg) {
          if (last !== '') res.pop();
        } else {
          res.push('..');
        }
      } else {
        res.push(part);
      }
    }
    let norm = res.join('/');
    if (norm.startsWith('//')) norm = '/' + norm.slice(2);
    return norm;
  };

  return cmdStr.replace(/(^|[\s<>"';&|()`])([^\s<>"';&|()`]+)/g, (m, prefix, tok, offset) => {
    if (prefix === ')') return m;
    if ((prefix === '"' || prefix === "'" || prefix === '`') && offset > 0 && !/[\s=<>;|&()]/.test(cmdStr[offset - 1])) return m;
    if (tok.includes('://')) return m;
    const nextChar = cmdStr[offset + m.length] || '';
    const tokStart = offset + prefix.length;
    const hasCdOrPushd = unquotedHasCd || offsetHasEnvChdir(tokStart);
    if (/^-[i0v]*C(?:~(?:\/|\+|$)|\$HOME\/|\$\{HOME\}\/|\/|\.\.?(?:\/|$))/.test(tok)) {
      const cIdx = tok.indexOf('C');
      return prefix + tok.slice(0, cIdx + 1) + canonOne(tok.slice(cIdx + 1), nextChar, hasCdOrPushd);
    }
    if (!/^(~(?:\/|\+|$)|\$HOME\/|\$\{HOME\}\/|\/|\.\.?\/)/.test(tok)) {
      let bDepth = 0;
      for (let i = 0; i < tok.length; i++) {
        const ch = tok[i];
        if (ch === '{') bDepth++;
        else if (ch === '}' && bDepth > 0) bDepth--;
        else if (bDepth === 0 && (ch === '=' || ch === '@' || ch === ',' || ch === ':')) {
          const tail = tok.slice(i + 1);
          if (/^(~(?:\/|\+|$)|\$HOME\/|\$\{HOME\}\/|\/|\.\.?\/)|(^|\/)\.\.?(\/|$)/.test(tail)) {
            return prefix + tok.slice(0, i + 1) + canonOne(tail, nextChar, hasCdOrPushd);
          }
        }
      }
    }
    return prefix + canonOne(tok, nextChar, hasCdOrPushd);
  });
}

function scanJoin(str, inBrace = false, depth = 0) {
  if (depth > 32) throw new Error('unclosed');
  let res = '';
  const n = str.length;
  const pending = [];
  for (let i = 0; i < n; ) {
    const c = str[i];
    if (c === '\\') {
      if (str[i + 1] === '\n') { i += 2; continue; }
      if (!inBrace && (str[i + 1] === '\r' || UNSAFE_WS_RE.test(str[i + 1] || ''))) throw new Error('unsafe_ws');
      res += str.slice(i, i + 2);
      i += i + 1 < n ? 2 : 1;
      continue;
    }
    if (c === '$' && str[i + 1] === "'") {
      const r = scanAnsiC(str, i + 2);
      if (!r.closed) throw new Error('unclosed');
      if (r.text.includes('\0')) throw new Error('NUL');
      res += str.slice(i, r.end);
      i = r.end;
      continue;
    }
    if (c === "'") {
      const k = str.indexOf("'", i + 1);
      if (k === -1) throw new Error('unclosed');
      res += str.slice(i, k + 1);
      i = k + 1;
      continue;
    }
    if (c === '$' && str[i + 1] === '"') { i++; continue; }
    if (c === '"') {
      res += '"';
      i++;
      while (i < n && str[i] !== '"') {
        if (str[i] === '\\') {
          if (str[i + 1] === '\n') {
            i += 2;
            continue;
          }
          res += str.slice(i, i + 2);
          i += i + 1 < n ? 2 : 1;
          continue;
        }
        if (str[i] === '$' && str[i + 1] === '(') {
          const end = matchParen(str, i + 2);
          if (end > n) throw new Error('unclosed');
          res += str.slice(i, end);
          i = end;
          continue;
        }
        if (str[i] === '$' && str[i + 1] === '{') {
          const end = matchBrace(str, i + 2);
          if (end > n) throw new Error('unclosed');
          res += '${' + scanJoin(str.slice(i + 2, end - 1), true, depth + 1) + '}';
          i = end;
          continue;
        }
        if (str[i] === '`') {
          const end = matchBacktick(str, i + 1);
          if (end >= n) throw new Error('unclosed');
          res += str.slice(i, end + 1);
          i = end + 1;
          continue;
        }
        res += str[i++];
      }
      if (i >= n) throw new Error('unclosed');
      res += '"';
      i++;
      continue;
    }
    if (c === '$' && str[i + 1] === '(') {
      const end = matchParen(str, i + 2);
      if (end > n) throw new Error('unclosed');
      res += str.slice(i, end);
      i = end;
      continue;
    }
    if (c === '$' && str[i + 1] === '{') {
      const end = matchBrace(str, i + 2);
      if (end > n) throw new Error('unclosed');
      res += '${' + scanJoin(str.slice(i + 2, end - 1), true, depth + 1) + '}';
      i = end;
      continue;
    }
    if (c === '`') {
      const end = matchBacktick(str, i + 1);
      if (end >= n) throw new Error('unclosed');
      res += str.slice(i, end + 1);
      i = end + 1;
      continue;
    }
    if (!inBrace) {
      if (c === '#' && isWordStart(str, i, 0)) {
        const end = str.indexOf('\n', i);
        i = end === -1 ? n : end;
        continue;
      }
      if (c === '<' && str[i + 1] === '<' && str[i + 2] !== '<' && (i === 0 || str[i - 1] !== '<')) {
        const hd = readHeredocStart(str, i);
        pending.push(hd);
        res += str.slice(i, hd.next);
        i = hd.next;
        continue;
      }
      if (c === '\r' && str[i + 1] === '\n') { i++; continue; }
      if (c === '\n' && pending.length) {
        res += '\n';
        const r = skipHeredocBodies(str, i + 1, pending.splice(0, pending.length));
        if (!r.ok) throw new Error('unclosed');
        for (const b of r.bodies) {
          if (!b.hd.quoted && bodySubstitutions(b.text, [], false)) throw new Error('unclosed');
        }
        res += str.slice(i + 1, r.next);
        i = r.next;
        continue;
      }
      if (c === '\r' || UNSAFE_WS_RE.test(c)) throw new Error('unsafe_ws');
    }
    res += c;
    i++;
  }
  if (!inBrace && pending.length) throw new Error('unclosed');
  return res;
}

const joinContinuationsAndValidate = (str) => scanJoin(str, false, 0);

function scanMask(str, depth = 0, inBrace = false, inDouble = false, keepInnerQuotes = false) {
  if (depth > 32) throw new Error('depth');
  const qMaskRe = keepInnerQuotes ? /[\s;&|`()]+/g : /[\s;&|`()"'\\]+/g;
  const escMaskChars = keepInnerQuotes ? ' \t\r;&|`()' : ' \t\r;&|`()"\'\\';
  const dblEscMaskChars = keepInnerQuotes ? ' \t\r\n;&|`()' : ' \t\r\n;&|`()"\'\\';
  const dblMaskChars = keepInnerQuotes ? ' \t\r\n;&|`()' : ' \t\r\n;&|`()\'\\';
  let res = '';
  const n = str.length;
  const pending = [];
  for (let i = 0; i < n; ) {
    const c = str[i];
    if (c === '\\') {
      if (str[i + 1] === '\n') { i += 2; continue; }
      if (!inBrace && (str[i + 1] === '\r' || UNSAFE_WS_RE.test(str[i + 1] || ''))) throw new Error('unsafe_ws');
      if (i + 1 < n) { res += (escMaskChars.includes(str[i + 1]) ? '_' : str[i + 1]); i += 2; } else i++;
      continue;
    }
    if (c === '$' && str[i + 1] === "'") {
      const r = scanAnsiC(str, i + 2);
      if (!r.closed) throw new Error('unclosed');
      if (r.text.includes('\0')) throw new Error('NUL');
      res += r.text.replace(qMaskRe, '_');
      i = r.end;
      continue;
    }
    if (c === '$' && str[i + 1] === '"') { i++; continue; }
    if (c === "'") {
      const k = str.indexOf("'", i + 1);
      if (k === -1) throw new Error('unclosed');
      const sqBody = str.slice(i + 1, k);
      if (inBrace && inDouble) {
        const subs = [];
        if (bodySubstitutions(sqBody, subs, false)) throw new Error('unclosed');
        res += subs.map((s) => '$(' + scanMask(s, depth + 1, false, false, keepInnerQuotes) + ')').join('_');
      } else {
        res += sqBody.replace(qMaskRe, '_');
      }
      i = k + 1;
      continue;
    }
    if (c === '"') {
      i++;
      while (i < n && str[i] !== '"') {
        if (str[i] === '\\') {
          if (str[i + 1] === '\n') {
            i += 2;
            continue;
          }
          res += dblEscMaskChars.includes(str[i + 1]) ? '_' : (str[i + 1] ?? '');
          i += i + 1 < n ? 2 : 1;
          continue;
        }
        if (str[i] === '$' && str[i + 1] === '(') {
          const end = matchParen(str, i + 2);
          if (end > n) throw new Error('unclosed');
          res += '$(' + scanMask(str.slice(i + 2, end - 1), depth + 1, false, false, keepInnerQuotes) + ')';
          i = end; continue;
        }
        if (str[i] === '$' && str[i + 1] === '{') {
          const end = matchBrace(str, i + 2);
          if (end > n) throw new Error('unclosed');
          res += '${' + scanMask(str.slice(i + 2, end - 1), depth + 1, true, true, keepInnerQuotes) + '}';
          i = end; continue;
        }
        if (str[i] === '`') {
          const end = matchBacktick(str, i + 1);
          if (end >= n) throw new Error('unclosed');
          res += '`' + scanMask(str.slice(i + 1, end), depth + 1, false, false, keepInnerQuotes) + '`';
          i = end + 1; continue;
        }
        if (dblMaskChars.includes(str[i])) { res += '_'; i++; continue; }
        res += str[i++];
      }
      if (i >= n) throw new Error('unclosed');
      i++; continue;
    }
    if (c === '$' && str[i + 1] === '(') {
      const end = matchParen(str, i + 2);
      if (end > n) throw new Error('unclosed');
      res += '$(' + scanMask(str.slice(i + 2, end - 1), depth + 1, false, false, keepInnerQuotes) + ')';
      i = end; continue;
    }
    if (c === '$' && str[i + 1] === '{') {
      const end = matchBrace(str, i + 2);
      if (end > n) throw new Error('unclosed');
      res += '${' + scanMask(str.slice(i + 2, end - 1), depth + 1, true, inBrace ? inDouble : false, keepInnerQuotes) + '}';
      i = end; continue;
    }
    if (c === '`') {
      const end = matchBacktick(str, i + 1);
      if (end >= n) throw new Error('unclosed');
      res += '`' + scanMask(str.slice(i + 1, end), depth + 1, false, false, keepInnerQuotes) + '`';
      i = end + 1; continue;
    }
    if (inBrace) {
      if (' \t\r\n;&|`()'.includes(c)) { res += '_'; i++; continue; }
    } else {
      if (c === '#' && isWordStart(str, i, 0)) {
        const end = str.indexOf('\n', i);
        i = end === -1 ? n : end;
        continue;
      }
      if (c === '<' && str[i + 1] === '<' && str[i + 2] !== '<' && (i === 0 || str[i - 1] !== '<')) {
        const hd = readHeredocStart(str, i);
        pending.push(hd);
        res += str.slice(i, hd.next);
        i = hd.next;
        continue;
      }
      if (c === '\r' && str[i + 1] === '\n') { i++; continue; }
      if (c === '\n' && pending.length) {
        res += '\n';
        const r = skipHeredocBodies(str, i + 1, pending.splice(0, pending.length));
        if (!r.ok) throw new Error('unclosed');
        for (const b of r.bodies) {
          if (!b.hd.quoted) {
            const subs = [];
            if (bodySubstitutions(b.text, subs, false)) throw new Error('unclosed');
            if (subs.length) res += ' ; ' + subs.map((s) => scanMask(s, depth + 1, false, false, keepInnerQuotes)).join(' ; ') + ' ; ';
          }
        }
        i = r.next;
        continue;
      }
      if (c === '\r' || UNSAFE_WS_RE.test(c)) throw new Error('unsafe_ws');
    }
    res += c;
    i++;
  }
  if (!inBrace && pending.length) throw new Error('unclosed');
  return res;
}

const maskQuotes = (str, depth = 0, keepInnerQuotes = false) => scanMask(str, depth, false, false, keepInnerQuotes);

function hasReadOnlyHttpMutation(str, depth = 0, inheritedPiped = false, inheritedAssigned = []) {
  try {
    if (depth > MAX_DEPTH) return true;
    if (depth === 0 || SPLIT.cur === null) {
      return withShellMarks(() => _hasReadOnlyHttpMutation(str, depth, inheritedPiped, inheritedAssigned));
    }
    return _hasReadOnlyHttpMutation(str, depth, inheritedPiped, inheritedAssigned);
  } catch {
    return true;
  }
}

// Default-deny GIT_* exemption for `.sh` hooks: bare-name `GIT_*` denial stays active
// unless `--normalize --git-lit-ok` emits `gitLitOk = '1'` for pure read-only search/print
// pipelines (`grep`/`egrep`/`fgrep`/`rg` with allowlisted flags, `echo`, `printf` without
// flags or `%n`, optional pipe into `head`/`tail`/`wc`/`cat`/`sort`/`uniq`/`cut` with
// allowlisted flags, zero `$` outside `'...'`, no `inputRedir`, and `c.redirs` limited to
// `/dev/null` or `>&1`/`>&2`).
const PURE_LIT_SEARCH_BINS = new Set(['grep', 'egrep', 'fgrep', 'rg', 'echo', 'printf']);
const PURE_LIT_PIPE_SINKS = new Set(['head', 'tail', 'wc', 'cat', 'sort', 'uniq', 'cut']);

function hasUnsafeReadOnlyLitSyntax(str) {
  if (!str || str.length > 8192 || str.includes('\0') || str.includes('\r')) return true;
  let quote = null;
  let atCmdStart = true;
  for (let i = 0; i < str.length; i++) {
    const ch = str[i];
    if (quote === "'") {
      if (ch === "'") quote = null;
      continue;
    }
    if (quote === '"') {
      if (ch === '"') { quote = null; continue; }
      if (ch === '`' || ch === '$') return true;
      if (ch === '\\') {
        const nxt = str[i + 1];
        if (nxt !== '"' && nxt !== '\\' && nxt !== '|' && nxt !== 'n' && nxt !== 't') return true;
        i++;
        continue;
      }
      continue;
    }
    if (ch === '#' && (i === 0 || ' \t\n;|'.includes(str[i - 1]))) {
      while (i < str.length && str[i] !== '\n') i++;
      atCmdStart = true;
      continue;
    }
    if (ch === ' ' || ch === '\t') continue;
    if (ch === ';' || ch === '\n') { atCmdStart = true; continue; }
    if (ch === '|') {
      if (str[i + 1] === '|' || str[i + 1] === '&') return true;
      atCmdStart = true;
      continue;
    }
    if (ch === '"' || ch === "'") {
      if (atCmdStart) return true;
      quote = ch;
      continue;
    }
    if (ch === '>') {
      const m = str.slice(i).match(/^>(?:\s*\/dev\/null(?=$|[\s;|])|&[12](?=$|[\s;|]))/);
      if (!m) return true;
      i += m[0].length - 1;
      atCmdStart = false;
      continue;
    }
    if ('$`\\~(){}<&'.includes(ch)) return true;
    atCmdStart = false;
  }
  return quote !== null;
}

function isSafePrintfArgs(args) {
  const rest = args[0] === '--' ? args.slice(1) : args;
  if (!rest.length || (args[0] !== '--' && rest[0].startsWith('-'))) return false;
  return !/%[-+ #'0-9.*Lhjlqtz]*n/.test(rest[0].replace(/%%/g, ''));
}

function isSafeSearchArgs(bin, args) {
  const isRg = bin === 'rg';
  const boolShort = isRg ? /^-[acFhiIlnoqrsSuvVwxy]+$/ : /^-[EFGHhIilnoqrsUvVwxyZ]+$/;
  const valShort = isRg ? /^-[acFhiIlnoqrsSuvVwxy]*[ABCemgtT](.*)$/ : /^-[EFGHhIilnoqrsUvVwxyZ]*[ABCem](.*)$/;
  const boolLong = /^--(?:line-number|ignore-case|fixed-strings|extended-regexp|basic-regexp|perl-regexp|files-with-matches|files-without-match|count|only-matching|quiet|silent|no-messages|recursive|word-regexp|line-regexp|with-filename|no-filename|text|hidden|no-ignore|smart-case|case-sensitive|vimgrep|column|heading|no-heading|color(?:=(?:always|never|auto))?)$/;
  const valLongEq = /^--(?:regexp|include|exclude|exclude-dir|max-count|after-context|before-context|context|glob|iglob|type|type-not|max-depth|max-filesize)=.+$/;
  const valLong = /^--(?:regexp|include|exclude|exclude-dir|max-count|after-context|before-context|context|glob|iglob|type|type-not|max-depth|max-filesize)$/;
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a === '--') return true;
    if (!a.startsWith('-') || a === '-') continue;
    if (boolShort.test(a)) continue;
    const vm = a.match(valShort);
    if (vm) {
      if (!vm[1] && ++i >= args.length) return false;
      continue;
    }
    if (boolLong.test(a) || valLongEq.test(a)) continue;
    if (valLong.test(a)) {
      if (++i >= args.length) return false;
      continue;
    }
    return false;
  }
  return true;
}

function isSafeLitPipeSinkArgs(bin, args) {
  if (bin === 'cat') return args.every((a) => /^-[AbeEnstTuv]+$/.test(a));
  if (bin === 'wc') return args.every((a) => /^-[clmwL]+$/.test(a));
  if (bin === 'uniq') return args.every((a) => /^-[cdiu]+$/.test(a));
  if (bin === 'head' || bin === 'tail') {
    for (let i = 0; i < args.length; i++) {
      const a = args[i];
      if (/^-[0-9]+$|^-[qv]+$|^-[nc][+]?[0-9]+[bkmGT]?$/.test(a)) continue;
      if ((a === '-n' || a === '-c') && i + 1 < args.length && /^[+]?[0-9]+[bkmGT]?$/.test(args[++i])) continue;
      return false;
    }
    return true;
  }
  if (bin === 'sort') {
    for (let i = 0; i < args.length; i++) {
      const a = args[i];
      if (/^-(?:[bcdfghiMmnrsuVz]+|k[0-9][0-9.,bdfghMnrV]*)$/.test(a)) continue;
      if (a === '-k' && i + 1 < args.length && /^[0-9][0-9.,bdfghMnrV]*$/.test(args[++i])) continue;
      return false;
    }
    return true;
  }
  if (bin === 'cut') {
    for (let i = 0; i < args.length; i++) {
      const a = args[i];
      if (/^-(?:[ns]+|[bcf][0-9,-]+|d.)$/.test(a)) continue;
      if ((a === '-b' || a === '-c' || a === '-f') && i + 1 < args.length && /^[0-9,-]+$/.test(args[++i])) continue;
      if (a === '-d' && i + 1 < args.length && args[++i].length === 1 && !DYN.test(args[i])) continue;
      return false;
    }
    return true;
  }
  return false;
}

function isPureReadOnlySearchPrintCmd(str) {
  if (hasUnsafeReadOnlyLitSyntax(str)) return false;
  const check = () => {
    const p = parseShell(str);
    if (p.unsafe || p.nested.length > 0 || p.cmds.length === 0) return false;
    for (const c of p.cmds) {
      if (!c.length || c.inputRedir) return false;
      if (!(c.redirs || []).every((r) => r === '/dev/null' || /^&[12]$/.test(r))) return false;
      const bin = c[0];
      if (isExpanded(bin) || isSplittable(bin) || !/^[a-z]+$/.test(bin)) return false;
      if (!PURE_LIT_SEARCH_BINS.has(bin)) {
        if (!c.piped || !PURE_LIT_PIPE_SINKS.has(bin) || !isSafeLitPipeSinkArgs(bin, c.slice(1))) return false;
        continue;
      }
      if (bin === 'echo') continue;
      if (bin === 'printf') {
        if (!isSafePrintfArgs(c.slice(1))) return false;
        continue;
      }
      if (!isSafeSearchArgs(bin, c.slice(1))) return false;
    }
    return true;
  };
  return SPLIT.cur !== null ? check() : withShellMarks(check);
}

function _hasReadOnlyHttpMutation(str, depth, inheritedPiped = false, inheritedAssigned = []) {
  const parsed = parseShell(str);
  if (parsed.unsafe) return true;
  const folded = evalTopLevelFoldedNote(str, depth, inheritedPiped, inheritedAssigned, parsed.cmds, parsed.nested, (bin, fRest, fPos) => {
    if (ghGlabSubcmdGuard(bin, fRest, fPos, [])) return true;
    if (fPos[0] && fPos[0].toLowerCase() === 'api') {
      const res = evaluateApiCall(bin, fRest, [], { hasApiPrefix: true });
      const pos1 = res.scan.pos[1] || '';
      if (isGraphqlEndpoint(pos1)) return res.guard || /\bmutation\b/i.test(fRest.join(' '));
      return !res.read;
    }
    return false;
  });
  if (folded !== undefined) return folded;
  const getAssigned = makeAssignedGetter(str, parsed.cmds, inheritedAssigned);
  for (let ni = 0; ni < parsed.nested.length; ni++) {
    const nPiped = Boolean(parsed.pipedNested && parsed.pipedNested[ni]);
    if (hasReadOnlyHttpMutation(parsed.nested[ni], depth + 1, nPiped, getAssigned())) return true;
  }

  const hasHttpBin = cmdsHaveHttpBin(parsed.cmds);

  for (let idx = 0; idx < parsed.cmds.length; idx++) {
    const pipedStdin = Boolean(inheritedPiped || parsed.cmds[idx].piped || parsed.cmds[idx].inputRedir);
    if (httpMutationInTokens(parsed.cmds[idx], hasHttpBin, depth, pipedStdin, getAssigned)) return true;
  }
  return false;
}

function httpMutationInTokens(cmd, hasHttpBin, depth, pipedStdin = false, getAssigned = () => []) {
  return walkShellTokens(cmd, depth, { pipedStdin, hasHttpBin, getAssigned }, {
    initVal: false,
    failVal: true,
    combine: (a, b) => a || b,
    isFail: (v) => v,
    stdinHttpPre: true,
    evalFailClosed: false,
    findEmptyFail: true,
    onString: (s, d, pStdin, assigned) => hasReadOnlyHttpMutation(s, d, pStdin, assigned),
    onRecurse: (toks, d, nextCtx) => httpMutationInTokens(toks, nextCtx.hasHttpBin, d, nextCtx.pipedStdin, nextCtx.getAssigned),
    onEmpty: (assigns, _redirs, curHttpBin) => configEnvGuard(assigns, '', curHttpBin),
    onConfigFile: null,
    onGhGlabApi: (bin, rest) => {
      const res = evaluateApiCall(bin, rest, [], { hasApiPrefix: true });
      const pos1 = res.scan.pos[1] || '';
      if (isGraphqlEndpoint(pos1)) return res.guard || /\bmutation\b/i.test(rest.join(' '));
      return !res.read;
    },
    onTail: (t, bin, rest, pStdin) => {
      if (bin === 'git') {
        const gf = scanGitGlobalFlags(rest);
        if (gf.dangerous) return true;
        const sub = (rest[gf.idx] || '').toLowerCase();
        return sub === 'merge' || sub === 'commit-tree' || sub === 'send-pack' || DYN.test(sub) || gitSubcmdUnsafe(sub, rest.slice(gf.idx + 1));
      }
      if (HTTP_CLIENTS.has(bin)) {
        const s = scanHttpClient(bin, rest, { pipedStdin: pStdin });
        if (s.configFlag || s.opaque || s.hasOpaquePos) return true;
        if (!isReadMethod(s.method)) return true;
        if (s.upload || s.nonGetBody || (s.dataBody && !s.getFlag)) return true;
      }
      return false;
    },
  });
}
