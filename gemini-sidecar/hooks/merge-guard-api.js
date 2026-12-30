// gemini-sidecar/hooks/merge-guard-api.js
// @ai-rules:
// 1. [Constraint]: Requires ONLY ./shell-parse.js (no cycle with merge-guard.js).
// 2. [Contract]: Analyzes gh/glab CLI commands, gh/glab `api` / GraphQL invocations, and HTTP clients
//    (curl/wget/http/https/xh/xhs). Non-read methods, opaque argv shapes, unsafe dynamic endpoint slots,
//    traversal, case-insensitive `/merge` quick-actions & opaque payloads across GitLab MR notes and non-GitLab
//    NOTE_ENDPOINT_RE / `gh pr|issue comment` (with `assigned` var resolution on non-GitLab comments), plus `curl`
//    unambiguous long-option prefix/case canonicalization (ubi9 curl 7.76+ & 8.x), guard merge/ref/contents endpoints.
// 3. [Export]: isProtected(), positionals(), scanHttpClient(), isReadMethod(), hasOpaqueTarget(),
//    isUnsafeDynamicApiTarget(), httpGuard(), ghGlabSubcmdGuard(), apiArgScan(), isGqlOpaque(),
//    isGraphqlEndpoint(), apiShellGuard(), evaluateApiCall(), UNSAFE_VCS_CMD_RE,
//    textHasUnsafeVcsCommand(), argsHasUnsafeVcsCommand(), and canonicalizeVcsText().
'use strict';

const { DYN, isSplittable, isExpanded } = require('./shell-parse.js');

const PROTECTED = new Set(['main', 'master']);
// `heads/main`, `refs/heads/main`, `+main` all name the same branch.
const normRef = (r) => r.trim().replace(/^\+/, '').replace(/^(refs\/)?heads\//, '').toLowerCase();
const isProtected = (r) => PROTECTED.has(normRef(r));

function clientKind(bin) {
  const b = String(bin || '').toLowerCase();
  if (b === 'gh' || b === 'glab') return 'api';
  if (b === 'curl' || b === 'wget') return b;
  return 'httpie';
}

// Positional tokens of gh/glab, skipping the values of flags that take one.
const API_VALUED = new Set(['-R', '--repo', '--hostname', '-H', '--header', '-X', '--method', '-f', '--raw-field', '-F',
  '--field', '--input', '-q', '--jq', '-t', '--template', '--cache', '-p', '--preview', '-b', '--branch']);
const CLI_READ_VALUED = new Set([...API_VALUED, '-m', '--message', '--body', '--body-file', '--search', '-S', '--label', '-l', '--state', '--assignee', '-a', '--author', '-A',
  '--head', '--base', '-B', '--source-branch', '--target-branch', '--milestone', '-M']);
const CLI_READ_SHORT = 'RHXfFqtpbmSlaABM';
function positionals(args, bin = '') {
  const isGlab = String(bin || '').toLowerCase() === 'glab';
  const out = [];
  walkHttpArgs(bin || 'gh', args, {
    flagsAfterDashDash: false,
    longValued: CLI_READ_VALUED,
    shortValued: isGlab ? CLI_READ_SHORT.replace('p', '') : CLI_READ_SHORT,
    onPositional(a) { out.push(a); },
  });
  return out;
}
// Top-level command allowlist for gh/glab (`co`/`copilot` and `duo` intentionally omitted: AI/deprecated subcommands capable of tool/shell/interactive mutation rather than bounded CLI ops).
const GH_CMDS = new Set(['alias', 'api', 'agent-task', 'attestation', 'auth', 'browse', 'cache', 'codespace', 'cs', 'completion', 'config', 'extension', 'ext', 'extensions', 'gist', 'gpg-key', 'help', 'issue', 'label', 'licenses', 'org', 'pr', 'preview', 'project', 'release', 'repo', 'ruleset', 'rs', 'run', 'search', 'secret', 'ssh-key', 'status', 'variable', 'workflow', 'version', 'accessibility', 'actions', 'environment', 'exit-codes', 'formatting', 'mintty', 'reference']);
const GLAB_CMDS = new Set(['alias', 'api', 'artifact-registry', 'attestation', 'auth', 'changelog', 'check-update', 'ci', 'pipe', 'pipeline', 'cluster', 'completion', 'config', 'container-registry', 'dependency-firewall', 'deploy-key', 'deploy-token', 'gpg-key', 'help', 'incident', 'issue', 'iteration', 'job', 'label', 'milestone', 'minder', 'mr', 'opentofu', 'orbit', 'packages', 'release', 'repo', 'project', 'runner', 'runner-controller', 'schedule', 'search', 'securefile', 'security', 'service-account', 'skills', 'snippet', 'ssh-key', 'stack', 'timelog', 'todo', 'token', 'user', 'variable', 'var', 'version', 'whatsnew', 'work-items']);
const hasSubseq = (arr, seq) => { let k = 0; for (const x of arr) { if (x.toLowerCase() === seq[k]) k++; if (k === seq.length) return true; } return false; };

// Endpoints/mutations that merge or rewrite a branch regardless of which branch the body names.
const MERGE_ENDPOINT_RE = new RegExp([
  '\\/merges?(?![A-Za-z0-9_-])', '\\/merge-upstream', 'merge_when_pipeline_succeeds', 'mergePullRequest',
  'enablePullRequestAutoMerge', 'mergeBranch', 'merge_pull_request', '\\/auto[-_]?merge', 'createCommitOnBranch', 'updateRef',
  'mergeRequestAccept', 'mergeRequestSetAutoMerge', 'commitCreate', 'enqueuePullRequest',
].join('|'), 'i');
// Direct writes to the default branch's ref / branch resource.
const REFS_MAIN_RE = /refs\/heads\/(main|master)(?![\w.-])|\/git\/refs\/(heads\/)?(main|master)(?![\w.-])|\/branches\/(main|master)(?![\w.-])/i;
// Contents/commit APIs write to the DEFAULT branch unless a non-default `branch` is given.
const CONTENTS_RE = /\/contents\/|\/repository\/files\/|\/repository\/commits(?![\w-])/i;
function contentsBranchUnsafe(scan) {
  if (scan.input || scan.fields.some((f) => f.key === null || DYN.test(f.key))) return true;
  // GitHub Contents API and GitLab v4 files/commits APIs only honor an exact `branch` key; any other key defaults to the default branch.
  const branchFields = scan.fields.filter((f) => f.key === 'branch');
  if (!branchFields.length) return true;
  if (branchFields.some((f) => !f.val || isProtected(f.val) || f.val.startsWith('@') || f.val.startsWith(':') || /[$`{}:\\%\s*?\[]/.test(f.val) || f.dyn)) return true;
  const ep = scan.pos[1] || '';
  return ep.includes('?') || /:branch\b/i.test(ep);
}
const collapsePathSlashes = (s) => String(s || '').replace(/(?<![a-z0-9+.-])([a-z][a-z0-9+.-]*:\/\/)|\/{2,}/gi, (m, sch) => sch || '/');
const unescapeJsonUnicode = (s) => String(s || '')
  .replace(/\\\//g, '/')
  .replace(/\\u([0-9A-Fa-f]{4})/g, (_, h) => String.fromCharCode(parseInt(h, 16)));
const decodePercentOnce = (s) => String(s || '').replace(/(?:%[0-9A-Fa-f]{2})+/g, (seq) => {
  try { return decodeURIComponent(seq); } catch {
    return seq.replace(/%([0-9A-Fa-f]{2})/g, (_, h) => String.fromCharCode(parseInt(h, 16)));
  }
});
const decodePercent2 = (s) => decodePercentOnce(decodePercentOnce(s));
const normTargetPath = (t) => collapsePathSlashes(decodePercent2(String(t || '')).replace(/[?#].*$/, ''));

// text = URL + body/fields of a NON-GET API call (shell curl/wget/gh api/glab api and the glab_api MCP tool).
function apiWriteNeedsGuard(text, scan = null) {
  const raw = String(text || '');
  const norm = collapsePathSlashes(raw);
  const unesc = unescapeJsonUnicode(raw);
  const dec = collapsePathSlashes(unesc);
  const pctDec = collapsePathSlashes(decodePercent2(unesc));
  const probe = [raw, norm, dec, pctDec].filter((v, i, a) => a.indexOf(v) === i).join('\n');
  if (MERGE_ENDPOINT_RE.test(probe) || REFS_MAIN_RE.test(probe)) return true;
  if (CONTENTS_RE.test(probe)) return scan ? contentsBranchUnsafe(scan) : true;
  return false;
}

// Flags whose NEXT token is a value, not the request target (HTTP clients only; separate from API_VALUED so -q/-p stay boolean).
const HTTP_VALUED = new Set(['-H', '--header', '-d', '--data', '--data-ascii', '--data-raw', '--data-binary', '--data-urlencode',
  '--url-query', '-X', '--request', '--method', '--request-target', '-o', '--output', '-u', '--user', '-F', '--form', '--form-string', '-T', '--upload-file',
  '-A', '--user-agent', '-e', '--referer', '-b', '--cookie', '-c', '--cookie-jar', '-w', '--write-out', '-m', '--max-time',
  '--connect-timeout', '--json', '-U', '--post-data', '--post-file', '--body-data', '--body-file', '--password', '--proxy', '-x',
  '--retry', '--cacert', '--cert', '--key', '--resolve', '--connect-to', '--max-redirs', '--oauth2-bearer',
  '--interface', '--unix-socket', '--limit-rate', '--range', '--speed-limit', '--speed-time', '--time-cond', '--continue-at',
  '--telnet-option', '--quote', '--config', '--proxy-user', '--tries', '--directory-prefix', '--dump-header', '--variable',
  '--expand-data', '--expand-data-ascii', '--expand-data-raw', '--expand-data-binary', '--expand-data-urlencode',
  '--expand-json', '--expand-form', '--expand-form-string', '--expand-url', '--expand-url-query', '--upload-flags']);

const CURL_SHORT_VALUED = 'XdFTHoUuAebcDEwymxKCrtQYz';
const WGET_SHORT_VALUED = 'tOoPiBUTwQaDXIRAe';
const HTTPIE_VALUED = new Set([
  '-a', '--auth', '-A', '--auth-type', '-o', '--output', '--session', '--session-read-only',
  '--verify', '--cert', '--cert-key', '--proxy', '-p', '--print', '--pretty', '-s', '--style',
  '--timeout', '--max-redirects', '--default-scheme', '--format-options', '--boundary', '--raw',
]);

const ID_PARENTS = new Set(['pulls', 'issues', 'merge_requests', 'notes', 'comments', 'discussions']);
const UNSAFE_DYN_PREV = new Set(['refs', 'heads', 'branches', 'git', 'repository']);
const SIMPLE_VAR_RE = /^\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})$/;
const SIMPLE_VAR_ONLY_RE = /\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})/g;
const VAR_REF_RE = /\$\{([A-Za-z_][A-Za-z0-9_]*)(?:[^}]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)/g;
const MAX_VAR_EXPAND_LEN = 16384;
const MAX_VAR_CANDIDATES = 32;
const DOT_SEG_RE = /(^|\/)\.\.?(\/|$)/;
const BAD_PCT_RE = /%(?![0-9A-Fa-f]{2})/;
const ASSIGN_BAD_RE = /[?#]|\.\.|%2[ef]|%3f|%23/i;
const NOTE_ENDPOINT_RE = /(?:^|\/)(?:issues|pulls|merge_requests|commits|discussions|epics|snippets)(?:\/[^/]+)?\/(comments|notes|discussions)(?:\/[A-Za-z0-9_-]+(?:\/(?:replies|notes)(?:\/[A-Za-z0-9_-]+)?)?)?$/i;
const GITLAB_MR_NOTE_RE = /(?:^|\/)merge_requests(?:\/[^/]+)?\/(?:notes|discussions)(?:\/|$)/i;
const QUICK_ACTION_MERGE_RE = /(?:^|[\r\n])[ \t\v\f\u00a0]*\/merge(?![A-Za-z0-9_-])/i;
const REFS_ENDPOINT_RE = /\/git\/(?:matching-)?refs(?![\w-])|\/(?:repository\/)?branches(?![\w-])/i;
const REFS_COLLECTION_RE = /\/git\/(?:matching-)?refs\/?$|\/(?:repository\/)?branches\/?$/i;
const REF_KEY_RE = /(?:^|[&,{?\s"'\\])(?:ref|branch|new_branch|branch_name)(?:\\*["'])*\s*(?:==?|:=?)/i;
const REF_BRANCH_RE = /(?:^|[&,{?\s"'\\])(?:ref|branch|new_branch|branch_name)(?:\\*["'])*\s*(?:==?|:=?)\s*(?:\\*["'])*([^&,"'}\s\\]+)/gi;
const API_SCAN_VALUED = new Set([...API_VALUED, '--form', '--output', '--placeholder']); // api-only (glab 1.131)
const API_SHORT_VALUED = 'RHXfFqtpb';
const API_BODY_LONG = new Set(['--field', '--raw-field', '--input', '--form']);

const ABS_OR_URL_RE = /^[a-z][a-z0-9+.-]*:\/\/|^\//i;
const isHttpieHeader = (a) => !DYN.test(a) && !ABS_OR_URL_RE.test(a) && !/^[A-Za-z0-9_.-]+:[0-9]+(?:\/|$)/.test(a) && /^[A-Za-z0-9_-]+(?::(?!=)|;$)/.test(a);
function classifyHttpieArg(a) {
  if (!a || ABS_OR_URL_RE.test(a) || /^:[0-9]/.test(a)) return null;
  if (isHttpieHeader(a)) return { kind: 'header', key: '', op: ':', val: '' };
  if (/^[^=@?]*\?[^=]*=/.test(a)) return null;
  if (a.startsWith('@')) return { kind: 'data', key: '', op: '@', val: a.slice(1) };
  const m = /^(.*?)(==@|:=|=@|==|=|@)(.*)$/s.exec(a);
  if (!m) return null;
  const [, key, op, val] = m;
  return { kind: (op === '==' || op === '==@') ? 'query' : 'data', key, op, val };
}
const HTTPIE_METHOD_RE = /^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)$/i;

const CURL_EXACT_KEEP = new Set(['--form-escape', '--dump-ca-embed']);
// Disjoint unambiguous curl 7.76+/8.x prefix ranges (full.startsWith(sub) makes entry order irrelevant).
const CURL_PFX = [
  ['--conf', '--config'], ['--nex', '--next'], ['--ge', '--get'], ['--no-get', '--no-get'], ['--url-', '--url-query'],
  ['--ur', '--url'], ['--request-', '--request-target'], ['--js', '--json'], ['--va', '--variable'], ['--data-a', '--data-ascii'],
  ['--data-b', '--data-binary'], ['--data-r', '--data-raw'], ['--data-u', '--data-urlencode'], ['--form-', '--form-string'],
  ['--up', '--upload-file'], ['--heade', '--header'], ['--proxy-u', '--proxy-user'], ['--cookie-', '--cookie-jar'],
  ['--w', '--write-out'], ['--max-t', '--max-time'], ['--connect-ti', '--connect-timeout'], ['--user-', '--user-agent'],
  ['--ref', '--referer'], ['--du', '--dump-header'], ['--oa', '--oauth2-bearer'], ['--cac', '--cacert'], ['--res', '--resolve'],
  ['--max-r', '--max-redirs'], ['--int', '--interface'], ['--un', '--unix-socket'], ['--lim', '--limit-rate'],
  ['--rang', '--range'], ['--speed-l', '--speed-limit'], ['--speed-t', '--speed-time'], ['--ti', '--time-cond'],
  ['--cont', '--continue-at'], ['--te', '--telnet-option'], ['--q', '--quote'],
];
function normCurlLong(raw) {
  if (DYN.test(raw)) return raw;
  const lc = raw.toLowerCase();
  if (HTTP_VALUED.has(lc) || CURL_EXACT_KEEP.has(lc)) return lc;
  const isExp = lc.startsWith('--expand-');
  const sub = isExp ? `--${lc.slice(9)}` : lc;
  if (HTTP_VALUED.has(sub)) return lc;
  for (const [minP, full] of CURL_PFX) if (sub.startsWith(minP) && full.startsWith(sub)) return isExp ? `--expand-${full.slice(2)}` : full;
  return lc;
}

function walkHttpArgs(bin, args, h) {
  const kind = clientKind(bin);
  const isGlab = String(bin || '').toLowerCase() === 'glab';
  const shortValued = h.shortValued !== undefined ? h.shortValued
    : kind === 'curl' ? CURL_SHORT_VALUED
    : kind === 'wget' ? WGET_SHORT_VALUED
    : kind === 'api' ? (isGlab ? API_SHORT_VALUED.replace('p', '') : API_SHORT_VALUED)
    : '';
  const apiLongValued = h.longValued || API_SCAN_VALUED;
  let dd = false;
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (h.onToken && h.onToken(a, i, dd) === true) return true;
    if (!dd && a === '--') {
      dd = true;
      if (h.stopAtDashDash) break;
      if (h.onDashDash && h.onDashDash(i) === true) return true;
      continue;
    }
    if (dd && !h.flagsAfterDashDash) {
      if (h.onPositional && h.onPositional(a, i, dd) === true) return true;
      continue;
    }
    if (a !== '-' && a.startsWith('-')) {
      if (a.startsWith('--')) {
        const eq = a.indexOf('=');
        const rawName = eq < 0 ? a : a.slice(0, eq);
        const name = kind === 'curl' ? normCurlLong(rawName) : rawName;
        const hasEq = eq >= 0;
        const eqVal = hasEq ? a.slice(eq + 1) : null;
        if (h.onLongFlag) {
          const r = h.onLongFlag(a, name, hasEq, eqVal, i);
          if (r === 'stop') return true;
          if (r === 'consumed') { i++; continue; }
          if (r === 'handled') continue;
        }
        if (!hasEq) {
          const valued = kind === 'api' ? apiLongValued.has(name)
            : kind === 'httpie' ? HTTPIE_VALUED.has(name)
            : (HTTP_VALUED.has(name) || name === '--url' || (kind === 'curl' && name.startsWith('--expand-') && HTTP_VALUED.has(`--${name.slice(9)}`)));
          if (valued) {
            const nextVal = args[i + 1] ?? '';
            if (h.onConsumedValue && h.onConsumedValue(name, nextVal, i + 1) === true) return true;
            i++;
          }
        }
        continue;
      }
      if (kind === 'httpie') {
        if (h.onShortHttpie) {
          const r = h.onShortHttpie(a, i);
          if (r === 'stop') return true;
          if (r === 'consumed') { i++; continue; }
          if (r === 'handled') continue;
        }
        if (HTTPIE_VALUED.has(a)) {
          const nextVal = args[i + 1] ?? '';
          if (h.onConsumedValue && h.onConsumedValue(a, nextVal, i + 1) === true) return true;
          i++;
        }
        continue;
      }
      let stop = false;
      for (let k = 1; k < a.length; k++) {
        const ch = a[k];
        if (h.onShortChar) {
          const r = h.onShortChar(ch, a, k, i);
          if (r === 'stop') return true;
          if (r === 'consumed_break') { i++; stop = true; break; }
          if (r === 'break') { stop = true; break; }
        }
        if (!stop && shortValued.includes(ch)) {
          if (!a.slice(k + 1)) {
            const nextVal = args[i + 1] ?? '';
            if (h.onConsumedValue && h.onConsumedValue(`-${ch}`, nextVal, i + 1) === true) return true;
            i++;
          }
          break;
        }
      }
      continue;
    }
    if (h.onPositional && h.onPositional(a, i, dd) === true) return true;
  }
  return false;
}

function scanHttpClient(bin, args, opts = {}) {
  const kind = clientKind(bin);
  let method = null, dataBody = false, nonGetBody = false, upload = false, getFlag = false;
  let ignoreStdin = false, configFlag = false, opaque = false, hasUrlFlag = false;
  let hasFileBody = false, hasFormFlag = false;
  const isFormUrlEncoded = kind === 'httpie' && args.some((x) => /application\/x-www-form-urlencoded/i.test(String(x || '')));
  const targets = [], pos = [], httpieWords = [], dataVals = [], postDdPositionals = [];
  let targetsBeforeDD = null;
  const flagsAfterDashDash = opts.flagsAfterDashDash !== undefined ? opts.flagsAfterDashDash : (kind === 'api');

  const setMethod = (val) => {
    const next = String(val ?? '').trim().toUpperCase();
    if (!next) { opaque = true; return; }
    if ((kind !== 'api' || opts.noMethodDowngrade) && method && !isReadMethod(method) && isReadMethod(next)) return;
    method = next;
  };
  const consumeVal = (hasEq, eqVal, i, isExpand = false) => {
    const val = hasEq ? eqVal : (args[i + 1] ?? '');
    if (!hasEq && isSplittable(val)) opaque = true;
    if (isExpand && /\{\{/.test(val)) opaque = true;
    return { val, consumed: !hasEq };
  };
  const pushData = (val, rawTok, formEncoded, isUrlencode = false, extra = {}) => {
    if (val.startsWith('@') || (isUrlencode && /^[^=]*@/.test(val))) hasFileBody = true;
    dataVals.push({ val, rawTok, formEncoded, isUrlencode, ...extra });
  };

  walkHttpArgs(bin, args, {
    flagsAfterDashDash,
    onToken(a, _, dd) {
      if (isSplittable(a)) opaque = true;
      if (dd && a !== '-') postDdPositionals.push(a);
    },
    onDashDash() {
      if (targetsBeforeDD === null) targetsBeforeDD = targets.length;
    },
    onConsumedValue(name, val) {
      if (isSplittable(val)) opaque = true;
      const isExpand = kind === 'curl' && name.startsWith('--expand-');
      const curlName = isExpand ? `--${name.slice(9)}` : name;
      if (isExpand && /\{\{/.test(val)) opaque = true;
      if (curlName === '--url' || curlName === '--request-target') targets.push(val);
    },
    onLongFlag(a, name, hasEq, eqVal, i) {
      if (DYN.test(name)) { opaque = true; return 'handled'; }
      const isExpand = kind === 'curl' && name.startsWith('--expand-');
      const curlName = isExpand ? `--${name.slice(9)}` : name;
      if (isExpand && hasEq && /\{\{/.test(eqVal)) opaque = true;
      if (curlName === '--url' || curlName === '--request-target') {
        hasUrlFlag = true;
        if (hasEq) { targets.push(eqVal); return 'handled'; }
        return null;
      }
      if (name === '--method' || (kind !== 'wget' && curlName === '--request')) {
        const r = consumeVal(hasEq, eqVal, i);
        setMethod(r.val);
        return r.consumed ? 'consumed' : 'handled';
      }
      if (/^--(input|message-file)$/i.test(name)) hasFileBody = true;
      if (kind === 'curl') {
        if (name === '--next' || /^--conf[a-z-]*$/.test(curlName)) configFlag = true;
        if (name === '--get') { getFlag = true; return 'handled'; }
        if (name === '--no-get') { getFlag = false; return 'handled'; }
        if (/^--(data|data-[a-z]+)$/i.test(curlName)) {
          dataBody = true;
          const r = consumeVal(hasEq, eqVal, i, isExpand);
          pushData(r.val, hasEq ? a : r.val, true, curlName.toLowerCase() === '--data-urlencode', { isExpand });
          return r.consumed ? 'consumed' : 'handled';
        }
        if (curlName === '--url-query') {
          const r = consumeVal(hasEq, eqVal, i, isExpand);
          pushData(r.val, hasEq ? a : r.val, true, true, { isExpand });
          return r.consumed ? 'consumed' : 'handled';
        }
        if (/^--(form|form-string|json)$/i.test(curlName)) {
          nonGetBody = true;
          hasFileBody = true;
          return consumeVal(hasEq, eqVal, i, isExpand).consumed ? 'consumed' : 'handled';
        }
        if (curlName !== '--upload-flags' && /^--up[a-z-]*$/i.test(curlName)) {
          upload = true;
          hasFileBody = true;
          return consumeVal(hasEq, eqVal, i, isExpand).consumed ? 'consumed' : 'handled';
        }
      } else if (kind === 'wget') {
        if (/^--(exe|conf|input-f)[a-z-]*$/.test(name)) { configFlag = true; if (/^--input-f/i.test(name)) hasFileBody = true; }
        if (/^--met[a-z-]*$/.test(name)) {
          const r = consumeVal(hasEq, eqVal, i);
          setMethod(r.val);
          return r.consumed ? 'consumed' : 'handled';
        }
        if (/^--(post-f|body-f)[a-z-]*$/i.test(name)) {
          nonGetBody = true;
          hasFileBody = true;
          return consumeVal(hasEq, eqVal, i).consumed ? 'consumed' : 'handled';
        }
        if (/^--(post-d|body-d)[a-z-]*$/i.test(name)) {
          nonGetBody = true;
          const r = consumeVal(hasEq, eqVal, i);
          pushData(r.val, hasEq ? a : r.val, true);
          return r.consumed ? 'consumed' : 'handled';
        }
      } else if (kind === 'httpie') {
        if (name === '--ignore-stdin') { ignoreStdin = true; return 'handled'; }
        if (name === '--form') { hasFormFlag = true; return 'handled'; }
        if (name.toLowerCase() === '--raw') {
          nonGetBody = true;
          const r = consumeVal(hasEq, eqVal, i);
          pushData(r.val, hasEq ? a : r.val, false, false, { isRaw: true });
          return r.consumed ? 'consumed' : 'handled';
        }
      } else if (kind === 'api' && API_BODY_LONG.has(name)) {
        nonGetBody = true;
        return consumeVal(hasEq, eqVal, i).consumed ? 'consumed' : 'handled';
      }
      return null;
    },
    onShortHttpie(a) {
      if (a === '-I') { ignoreStdin = true; return 'handled'; }
      if (DYN.test(a)) { opaque = true; return 'handled'; }
      if (/^-[A-Za-z]*f/.test(a)) hasFormFlag = true;
      return null;
    },
    onShortChar(ch, a, k, i) {
      if (DYN.test(ch)) { opaque = true; return 'break'; }
      if (kind === 'curl') {
        if (ch === 'K' || ch === ':') configFlag = true;
        if (ch === 'G') getFlag = true;
        if (ch === 'X') setMethod((a.slice(k + 1) || args[i + 1] || '').replace(/^=/, ''));
        else if (ch === 'd') {
          dataBody = true;
          const inline = a.slice(k + 1);
          const val = inline || args[i + 1] || '';
          pushData(val, inline ? a : val, true);
        } else if (ch === 'F') { nonGetBody = true; hasFileBody = true; }
        else if (ch === 'T') { upload = true; hasFileBody = true; }
      } else if (kind === 'wget') {
        if (ch === 'e' || ch === 'i') { configFlag = true; if (ch === 'i') hasFileBody = true; }
      } else if (kind === 'api') {
        if (ch === 'X') setMethod((a.slice(k + 1) || args[i + 1] || '').replace(/^=/, ''));
        else if (ch === 'f' || ch === 'F') nonGetBody = true;
      }
      return null;
    },
    onPositional(a) {
      if (kind === 'httpie') {
        const item = classifyHttpieArg(a);
        if (item) {
          if (item.kind === 'data') nonGetBody = true;
          if (item.kind !== 'header') {
            if (item.op === '@' || item.op === '=@' || item.op === '==@' || !item.val || item.val.startsWith('@')) hasFileBody = true;
            dataVals.push({ val: item.val, rawTok: a, payloadTok: a, httpieItem: item });
          }
          return;
        }
        if (HTTPIE_METHOD_RE.test(a)) { httpieWords.push(a); return; }
      }
      pos.push(a);
      if (a !== '-') targets.push(a);
    },
  });

  if (kind === 'httpie' && (opts.pipedStdin || opts.inputRedir) && !ignoreStdin) nonGetBody = true;
  if (!method && kind === 'httpie') {
    const mut = httpieWords.find((w) => /^(POST|PUT|PATCH|DELETE)$/i.test(w));
    const rd = httpieWords.find((w) => /^(GET|HEAD|OPTIONS)$/i.test(w));
    if (mut) setMethod(mut);
    else if (rd) setMethod(rd);
  }
  const resolved = method || (upload ? 'PUT' : ((nonGetBody || (dataBody && !getFlag)) ? 'POST' : 'GET'));
  const totalPos = pos.length + (kind === 'httpie' ? httpieWords.length : 0);
  const extraPos = kind === 'api' ? pos.slice(2) : (pos.length >= 2 || hasUrlFlag ? pos : []);
  const hasOpaquePos = extraPos.some((p) => DYN.test(p))
    || ((totalPos >= 2 || hasUrlFlag) && pos.some((p) => /^[$`]/.test(p)));
  const targetsNoDD = targetsBeforeDD !== null ? [...targets.slice(0, targetsBeforeDD), ...postDdPositionals] : targets;
  return {
    method: resolved, dataBody, nonGetBody, upload, getFlag, ignoreStdin, configFlag, opaque, hasOpaquePos,
    targets, targetsNoDD, hasFileBody, hasFormFlag, isFormUrlEncoded, dataVals,
  };
}

const isReadMethod = (m) => m === 'GET' || m === 'HEAD' || m === 'OPTIONS';

function parseAssignedEntries(assignedValues) {
  const entries = [];
  const map = new Map();
  const addCandidate = (name, val, isAppend) => {
    if (!name) return;
    const prev = map.get(name) || [];
    const next = isAppend
      ? [...prev, ...(prev.length ? prev.map((p) => (p.length + val.length > MAX_VAR_EXPAND_LEN ? '$SUBST' : p + val)) : [val])]
      : [...prev, val];
    const dedup = [];
    for (const c of next) {
      if (!dedup.includes(c)) dedup.push(c);
      if (dedup.length >= 16) { map.set(name, ['$SUBST']); return; }
    }
    map.set(name, dedup);
  };
  for (const item of (assignedValues || [])) {
    if (item && typeof item === 'object') {
      const name = item.name ? String(item.name) : '';
      const value = item.value !== undefined ? String(item.value) : '';
      entries.push({ name, value });
      addCandidate(name, value, Boolean(item.append));
    } else if (typeof item === 'string') {
      const m = /^([A-Za-z_][A-Za-z0-9_]*)(?:\[[^\]]*\])?(\+?=)(.*)$/s.exec(item);
      if (m) {
        entries.push({ name: m[1], value: m[3] });
        addCandidate(m[1], m[3], m[2] === '+=');
      } else {
        entries.push({ name: '', value: item });
      }
    }
  }
  return { entries, map };
}

function expandVarCandidates(str, map, visiting = new Set(), depth = 0, state = { memo: new Map(), steps: 0, allowBodyChars: false }) {
  if (depth > 64 || ++state.steps > 512 || str.length > MAX_VAR_EXPAND_LEN || str.includes('$SUBST')) return { vals: [], unsafe: true };
  if (state.memo.has(str)) return state.memo.get(str);
  const badLit = state.allowBodyChars ? /[$`]/ : DYN;
  const m = /\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))/.exec(str);
  if (!m) {
    if (badLit.test(str)) return { vals: [], unsafe: true };
    const res = { vals: [str], unsafe: false };
    state.memo.set(str, res);
    return res;
  }
  const prefix = str.slice(0, m.index);
  if (badLit.test(prefix)) return { vals: [], unsafe: true };
  const key = m[1] || m[2];
  if (visiting.has(key)) return { vals: [], unsafe: true };
  const tailRes = expandVarCandidates(str.slice(m.index + m[0].length), map, visiting, depth + 1, state);
  if (tailRes.unsafe) return { vals: [], unsafe: true };
  let midVals;
  if (!map.has(key)) {
    midVals = [m[0]];
  } else {
    visiting.add(key);
    midVals = [];
    for (const c of map.get(key)) {
      const cRes = expandVarCandidates(c, map, visiting, depth + 1, state);
      if (cRes.unsafe) { visiting.delete(key); return { vals: [], unsafe: true }; }
      for (const v of cRes.vals) {
        if (!midVals.includes(v)) midVals.push(v);
        if (midVals.length > MAX_VAR_CANDIDATES) { visiting.delete(key); return { vals: [], unsafe: true }; }
      }
    }
    visiting.delete(key);
  }
  const out = [];
  for (const mv of midVals) {
    for (const tv of tailRes.vals) {
      const joined = prefix + mv + tv;
      if (joined.length > MAX_VAR_EXPAND_LEN) return { vals: [], unsafe: true };
      if (!out.includes(joined)) out.push(joined);
      if (out.length > MAX_VAR_CANDIDATES) return { vals: [], unsafe: true };
    }
  }
  const res = { vals: out, unsafe: false };
  state.memo.set(str, res);
  return res;
}

function splitPathOutsideBraces(pathPart) {
  const segs = [];
  let cur = '', depth = 0;
  for (const ch of pathPart) {
    if (ch === '{') depth++;
    else if (ch === '}' && depth > 0) depth--;
    if (ch === '/' && depth === 0) { if (cur) segs.push(cur); cur = ''; continue; }
    cur += ch;
  }
  if (cur) segs.push(cur);
  return segs;
}

function isUnsafeDynamicApiTarget(rawU, assignedValues = []) {
  const u = String(rawU || '');
  const noQuery = u.replace(/[?#].*$/, '');
  const authMatch = /^[a-z][a-z0-9+.-]*:\/\/([^/]*)/i.exec(noQuery);
  if (authMatch && DYN.test(authMatch[1])) return true;
  const pathPart = noQuery.replace(/^[a-z][a-z0-9+.-]*:\/\/[^/]*/i, '');
  const segs = splitPathOutsideBraces(pathPart);
  if (!segs.length) return DYN.test(noQuery);
  for (const seg of segs) {
    if (!DYN.test(seg)) continue;
    if (seg.includes('$SUBST') || DYN.test(seg.replace(SIMPLE_VAR_ONLY_RE, ''))) return true;
  }
  const last = segs[segs.length - 1];
  if (last.startsWith(':')) return true;
  const lastParent = segs.length >= 2 ? segs[segs.length - 2].toLowerCase() : '';
  const lastIsAllowedId = DYN.test(last) && ID_PARENTS.has(lastParent) && SIMPLE_VAR_RE.test(last);
  if (DYN.test(last) && !lastIsAllowedId) return true;
  const lastVar = lastIsAllowedId ? last.slice(1).replace(/^\{|\}$/g, '') : null;
  for (let k = 0; k < segs.length; k++) {
    const seg = segs[k];
    if (!DYN.test(seg)) continue;
    if (seg.includes('..') || /%2[ef]/i.test(seg)) return true;
    if (k > 0 && UNSAFE_DYN_PREV.has(segs[k - 1].toLowerCase())) return true;
    if ((k >= 3 && segs[k - 3].toLowerCase() === 'repos') || (k >= 2 && segs[k - 2].toLowerCase() === 'projects')) return true;
  }
  if (DYN.test(noQuery) && Array.isArray(assignedValues) && assignedValues.length > 0) {
    const { entries, map } = parseAssignedEntries(assignedValues);
    const referenced = new Set();
    const queue = [noQuery];
    while (queue.length) {
      const s = queue.pop();
      const re = new RegExp(VAR_REF_RE.source, 'g');
      let m;
      while ((m = re.exec(s)) !== null) {
        const key = m[1] || m[2];
        if (!referenced.has(key)) {
          referenced.add(key);
          for (const c of (map.get(key) || [])) if (DYN.test(c)) queue.push(c);
        }
      }
    }
    const expanded = expandVarCandidates(noQuery, map);
    if (expanded.unsafe) return true;
    for (const sub of expanded.vals) {
      const normSub = collapsePathSlashes(sub), subDec = collapsePathSlashes(decodePercent2(sub));
      if (DOT_SEG_RE.test(normSub) || DOT_SEG_RE.test(subDec) || apiWriteNeedsGuard(normSub) || apiWriteNeedsGuard(subDec)) return true;
    }
    for (const key of referenced) {
      for (const rawCand of (map.get(key) || [])) {
        const expCand = expandVarCandidates(rawCand, map);
        if (expCand.unsafe) return true;
        for (const v of expCand.vals) {
          const vDec = decodePercent2(v);
          if (DYN.test(v) || ASSIGN_BAD_RE.test(v) || ASSIGN_BAD_RE.test(vDec)) return true;
          if (key === lastVar && (!v || v.includes('/') || vDec.includes('/'))) return true;
          if (apiWriteNeedsGuard(v) || apiWriteNeedsGuard(vDec)) return true;
        }
      }
    }
    for (const { name, value } of entries) {
      if (name && !referenced.has(name)) continue;
      const dec = decodePercent2(value);
      if (ASSIGN_BAD_RE.test(value) || ASSIGN_BAD_RE.test(dec) || apiWriteNeedsGuard(value) || apiWriteNeedsGuard(dec)) return true;
    }
  }
  return false;
}

function isSafeNoteTarget(rawU) {
  const rawNoQ = String(rawU || '').replace(/[?#].*$/, '');
  if (!rawNoQ || BAD_PCT_RE.test(rawNoQ) || rawNoQ.includes('..') || /%2[ef]/i.test(rawNoQ)) return false;
  const decNoQ = normTargetPath(rawU);
  if (decNoQ.includes('..') || apiWriteNeedsGuard(decNoQ)) return false;
  const m = NOTE_ENDPOINT_RE.exec(decNoQ);
  if (!m) return false;
  const noteTail = m[0].slice(m[0].toLowerCase().indexOf(m[1].toLowerCase()));
  return !DYN.test(noteTail);
}

function jsonHasMergeQuickAction(val) {
  const stack = [val];
  while (stack.length) {
    const cur = stack.pop();
    if (typeof cur === 'string') { if (QUICK_ACTION_MERGE_RE.test(cur)) return true; }
    else if (Array.isArray(cur)) { for (const item of cur) stack.push(item); }
    else if (cur && typeof cur === 'object') { for (const v of Object.values(cur)) stack.push(v); }
  }
  return false;
}

function jsonStrHasQuickAction(trimmed) {
  if (!(trimmed.startsWith('{') || trimmed.startsWith('[') || trimmed.startsWith('"'))) return false;
  try { return jsonHasMergeQuickAction(JSON.parse(trimmed)); } catch { return true; }
}

function formPairsHaveMergeQuickAction(s, strictPct) {
  const pairs = /[&;]/.test(s) ? s.split(/[&;]/) : [s];
  for (const rawPair of pairs) {
    if (strictPct && BAD_PCT_RE.test(rawPair)) return true;
    const pair = rawPair.replace(/^[ \t\r\n]+/, ''), eq = pair.indexOf('=');
    if (!strictPct && eq < 0) continue;
    const rhs = eq >= 0 ? pair.slice(eq + 1) : pair;
    const decPair = decodePercent2(pair.replace(/\+/g, ' ')), dec = decodePercent2(rhs.replace(/\+/g, ' '));
    if ((strictPct && (QUICK_ACTION_MERGE_RE.test(pair) || QUICK_ACTION_MERGE_RE.test(decPair)))
      || QUICK_ACTION_MERGE_RE.test(rhs) || QUICK_ACTION_MERGE_RE.test(dec)) return true;
    if (strictPct) {
      const rk = eq >= 0 ? pair.slice(0, eq).trim() : '', dk = eq >= 0 ? decodePercent2(rk.replace(/\+/g, ' ')).trim() : '';
      const jt = (eq <= 0 || /^[A-Za-z0-9_.\[\]-]+$/.test(rk) || /^[A-Za-z0-9_.\[\]-]+$/.test(dk)) ? dec : decPair;
      if (jsonStrHasQuickAction(jt.trim())) return true;
    }
  }
  return false;
}

function payloadTextHasMergeQuickAction(raw, formEncoded = false, depth = 0) {
  const s = String(raw || '');
  if (depth >= 8 || s.length > MAX_VAR_EXPAND_LEN || QUICK_ACTION_MERGE_RE.test(s)) return true;
  const trimmed = s.trim();
  if (trimmed.startsWith('{') || trimmed.startsWith('[')) {
    return jsonStrHasQuickAction(trimmed) || (formEncoded && formPairsHaveMergeQuickAction(s, false));
  }
  if (jsonStrHasQuickAction(trimmed)) return true;
  if (formEncoded) return formPairsHaveMergeQuickAction(s, true);
  if (depth === 0) {
    const eq = s.indexOf('=');
    if (eq >= 0 && /^[A-Za-z0-9_.\[\]-]*$/.test(s.slice(0, eq).trim())) {
      return payloadTextHasMergeQuickAction(s.slice(eq + 1), false, 1);
    }
  }
  return false;
}

function hasUnsafeNotePayload(bin, targets, args, scan = null, opts = {}, hc = null, assigned = []) {
  if (!targets.some((t) => NOTE_ENDPOINT_RE.test(normTargetPath(t)))) return false;
  const isGitlab = targets.some((t) => GITLAB_MR_NOTE_RE.test(normTargetPath(t)));
  const map = (!isGitlab && Array.isArray(assigned) && assigned.length) ? parseAssignedEntries(assigned).map : null;
  const checkNoteVal = (val, rawTok, { formEncoded = false, isUrlencode = false, isExpand = false, forceDyn = false } = {}) => {
    if (!val || val.startsWith('@') || /^[^=]+=@/.test(val) || (isUrlencode && /^[^=]+@/.test(val))) return true;
    if (isExpand && (/\{\{/.test(val) || /\{\{/.test(rawTok))) return true;
    if (isSplittable(rawTok) || isSplittable(val)) return true;
    if (forceDyn || isExpanded(rawTok) || isExpanded(val)) {
      if (isGitlab || !map) return true;
      const res = expandVarCandidates(val, map, new Set(), 0, { memo: new Map(), steps: 0, allowBodyChars: !isExpand });
      if (res.unsafe || !res.vals.length) return true;
      return res.vals.some((v) => !v || /[$`]/.test(v) || (isExpand && /\{\{/.test(v)) || v.startsWith('@') || /^[^=]+=@/.test(v)
        || (isUrlencode && /^[^=]+@/.test(v)) || payloadTextHasMergeQuickAction(v, formEncoded)
        || QUICK_ACTION_MERGE_RE.test(decodePercent2(v)));
    }
    return payloadTextHasMergeQuickAction(val, formEncoded) || QUICK_ACTION_MERGE_RE.test(decodePercent2(val));
  };
  if (scan) {
    if (scan.input || hc?.hasFileBody) return true;
    return scan.fields.some((f) => f.key === null || DYN.test(f.key) || checkNoteVal(f.val, f.val, { forceDyn: Boolean(f.dyn) }));
  }
  const s = hc || scanHttpClient(bin, args, { ...opts, flagsAfterDashDash: false });
  if (s.hasFileBody || (clientKind(bin) === 'httpie' && (opts.pipedStdin || opts.inputRedir) && !s.ignoreStdin)) return true;
  for (const d of s.dataVals) {
    if (d.httpieItem) {
      const item = d.httpieItem;
      if (item.op === '@' || item.op === '=@' || item.op === '==@' || !item.val || item.val.startsWith('@')) return true;
      if (checkNoteVal(item.val, d.rawTok, { formEncoded: s.isFormUrlEncoded || s.hasFormFlag })
        || (item.kind === 'query' && QUICK_ACTION_MERGE_RE.test(decodePercent2(item.val.replace(/\+/g, ' '))))) return true;
    } else if (checkNoteVal(d.val, d.rawTok, { formEncoded: d.isRaw ? (s.isFormUrlEncoded || s.hasFormFlag || !/^\s*[{["]/.test(String(d.val || ''))) : d.formEncoded, isUrlencode: d.isUrlencode, isExpand: d.isExpand })) {
      return true;
    }
  }
  return false;
}

const isOpaqueDynToken = (a) => DYN.test(a) && !a.includes('/') && !a.includes('=');
const scanHasOpaqueTarget = (s) => s.opaque || s.targets.some(isOpaqueDynToken);

// A request target that is ENTIRELY runtime-determined ($URL) cannot be checked against the endpoint lists.
function hasOpaqueTarget(args, bin = '') {
  const b = bin || 'curl';
  return scanHasOpaqueTarget(scanHttpClient(b, args, { flagsAfterDashDash: clientKind(b) === 'api' }));
}

function guardNonReadTargets(bin, targets, text, scan, args, assigned = [], opts = {}, hc = null) {
  if (!targets.length) return true;
  for (const t of targets) {
    if (BAD_PCT_RE.test(t)) return true;
    const rawNoQ = t.replace(/[?#].*$/, ''), dec = decodePercent2(t), decNoQ = collapsePathSlashes(dec.replace(/[?#].*$/, ''));
    if (DOT_SEG_RE.test(rawNoQ) || DOT_SEG_RE.test(decNoQ) || apiWriteNeedsGuard(dec, scan) || isUnsafeDynamicApiTarget(t, assigned)) return true;
  }
  const expandedTargets = [...targets];
  if (Array.isArray(assigned) && assigned.length > 0) {
    const { map } = parseAssignedEntries(assigned);
    for (const t of targets) {
      if (DYN.test(t)) {
        const res = expandVarCandidates(t.replace(/[?#].*$/, ''), map);
        if (!res.unsafe) expandedTargets.push(...res.vals);
      }
    }
  }
  const s = hc || (scan ? null : scanHttpClient(bin, args, { ...opts, flagsAfterDashDash: false }));
  if (hasUnsafeNotePayload(bin, expandedTargets, args, scan, opts, s, assigned)) return true;
  if (targets.every((t) => isSafeNoteTarget(t))) return false;
  const isRefEndpoint = expandedTargets.some((t) => REFS_ENDPOINT_RE.test(normTargetPath(t)));
  if (isRefEndpoint) {
    if (scan) {
      if (scan.input || scan.fields.some((f) => f.key === null || DYN.test(f.key) || f.val.startsWith('@'))) return true;
    } else if (s) {
      if (s.hasFileBody || ((opts.pipedStdin || opts.inputRedir) && !(clientKind(bin) === 'httpie' && s.ignoreStdin))) return true;
    }
  }
  const hasRefKey = (s) => REF_KEY_RE.test(s) || REF_KEY_RE.test(decodePercent2(unescapeJsonUnicode(s)));
  const checkRefBodyVal = (rawVal, isRefKey = false) => {
    const dec = collapsePathSlashes(decodePercent2(unescapeJsonUnicode(String(rawVal || ''))));
    if (apiWriteNeedsGuard(dec, scan)) return true;
    if (!isRefEndpoint) return false;
    if (isRefKey && (isExpanded(dec) || /[$`]/.test(dec))) return true;
    REF_BRANCH_RE.lastIndex = 0;
    let rm;
    while ((rm = REF_BRANCH_RE.exec(dec)) !== null) {
      if (isExpanded(rm[1]) || /[$`*?[]/.test(rm[1]) || isProtected(rm[1])) return true;
    }
    return false;
  };
  let sawRefKey = false;
  if (isRefEndpoint) {
    for (const t of expandedTargets) {
      const qi = t.indexOf('?');
      if (qi >= 0) {
        const qPart = t.slice(qi).replace(/#.*$/, '');
        if (hasRefKey(qPart)) sawRefKey = true;
        if (checkRefBodyVal(qPart, true)) return true;
      }
    }
  }
  if (/[$`]/.test(text) || isRefEndpoint) {
    const hasAssigned = Array.isArray(assigned) && assigned.length > 0;
    const { map } = hasAssigned ? parseAssignedEntries(assigned) : { map: new Map() };
    let nonTargetTokens;
    if (scan && scan.fields.length) {
      nonTargetTokens = scan.fields.map((f) => (f.key !== null ? `${f.key}=${f.val}` : f.val));
    } else if (s && s.dataVals.length) {
      nonTargetTokens = s.dataVals.map((d) => d.payloadTok ?? d.val);
    } else {
      const targetSet = new Set(targets);
      nonTargetTokens = args.filter((a) => !targetSet.has(a));
    }
    for (const tok of nonTargetTokens) {
      const hasExplicitRefKey = hasRefKey(tok);
      if (hasExplicitRefKey) sawRefKey = true;
      const isRefKey = (!tok.includes('=') && !tok.includes(':'))
        || hasExplicitRefKey
        || (isRefEndpoint && /[$`]/.test(tok));
      const hasVar = isExpanded(tok) || /[$`]/.test(tok);
      if (!hasVar) {
        if (isRefEndpoint && checkRefBodyVal(tok, isRefKey)) return true;
        continue;
      }
      if (!hasAssigned) {
        if (isRefEndpoint && isRefKey) return true;
        continue;
      }
      const res = expandVarCandidates(tok, map);
      if (res.unsafe) {
        if (isRefEndpoint && isRefKey) return true;
        continue;
      }
      for (const v of res.vals) {
        if (hasRefKey(v)) sawRefKey = true;
        if (checkRefBodyVal(v, isRefKey)) return true;
      }
    }
  }
  if (isRefEndpoint && !sawRefKey && expandedTargets.some((t) => REFS_COLLECTION_RE.test(normTargetPath(t)))) return true;
  return apiWriteNeedsGuard(text, scan);
}

function httpGuard(bin, args, assigned = [], opts = {}) {
  const s = scanHttpClient(bin, args, opts);
  if (s.configFlag || s.opaque || s.hasOpaquePos) return true;
  const bodyOverride = s.upload || s.nonGetBody || (s.dataBody && !s.getFlag);
  if (isReadMethod(s.method) && !bodyOverride) return false;
  return guardNonReadTargets(bin, s.targets, args.join(' '), null, args, assigned, opts, s);
}

function cliNoteUnsafe(bin, rest, assigned = []) {
  const b = String(bin || '').toLowerCase();
  const isGh = b === 'gh';
  const hasAssigned = Array.isArray(assigned) && assigned.length > 0;
  let sawSafeMsg = false;
  const isMsgUnsafe = (msg, tok) => {
    if (!msg || isSplittable(msg) || isSplittable(tok) || QUICK_ACTION_MERGE_RE.test(msg)) return true;
    if (!isGh) return isExpanded(msg) || isExpanded(tok) || msg.startsWith('@');
    if (msg.includes('$SUBST')) return true;
    // Untracked simple $VAR in `gh pr|issue comment -b "$MSG"` is allowed by static-analysis railway (T-11u).
    if ((isExpanded(msg) || isExpanded(tok)) && hasAssigned) {
      const res = expandVarCandidates(msg, parseAssignedEntries(assigned).map);
      if (res.unsafe || res.vals.some((v) => QUICK_ACTION_MERGE_RE.test(v))) return true;
    }
    return false;
  };
  const unsafe = walkHttpArgs(b, rest, {
    stopAtDashDash: true,
    longValued: CLI_READ_VALUED,
    shortValued: isGh ? 'RbF' : 'RmF',
    onToken(a) { return isSplittable(a); },
    onConsumedValue(_, val) { return isSplittable(val); },
    onLongFlag(a, name, hasEq, eqVal, i) {
      if (isGh && name === '--delete-last') { sawSafeMsg = true; return 'handled'; }
      if (isGh ? (name === '--body-file' || name === '--editor' || name === '--web') : name === '--message-file') return 'stop';
      if (name !== (isGh ? '--body' : '--message')) return null;
      const msg = hasEq ? eqVal : (rest[i + 1] ?? '');
      if (isMsgUnsafe(msg, hasEq ? a : msg)) return 'stop';
      sawSafeMsg = true;
      return hasEq ? 'handled' : 'consumed';
    },
    onShortChar(ch, a, k, i) {
      if (ch === 'F' || (isGh && (ch === 'e' || ch === 'w'))) return 'stop';
      if (ch !== (isGh ? 'b' : 'm')) return null;
      const inline = a.slice(k + 1);
      const msg = inline ? inline.replace(/^=/, '') : (rest[i + 1] ?? '');
      if (isMsgUnsafe(msg, inline ? a : msg)) return 'stop';
      sawSafeMsg = true;
      return inline ? 'break' : 'consumed_break';
    },
  });
  return unsafe || !sawSafeMsg;
}

function ghGlabSubcmdGuard(bin, rest, pos, assigned = []) {
  const b = String(bin || '').toLowerCase();
  if (DYN.test(pos[0] || '')) return true;
  const cmds = b === 'gh' ? GH_CMDS : GLAB_CMDS;
  if (pos[0] && !cmds.has(pos[0].toLowerCase())) return true;
  if (/^(extension|extensions|ext)$/i.test(pos[0] || '') && (pos[1] || '').toLowerCase() === 'exec') return true;
  if (b === 'gh' && hasSubseq(pos, ['pr', 'merge'])) return true;
  if (b === 'glab' && (hasSubseq(pos, ['mr', 'merge']) || hasSubseq(pos, ['mr', 'accept']))) return true;
  if (b === 'glab' && (hasSubseq(pos, ['mr', 'note']) || hasSubseq(pos, ['mr', 'comment'])) && cliNoteUnsafe('glab', rest, assigned)) return true;
  if (b === 'gh' && (hasSubseq(pos, ['pr', 'comment']) || hasSubseq(pos, ['issue', 'comment'])) && cliNoteUnsafe('gh', rest, assigned)) return true;
  if (pos[0] && pos[0].toLowerCase() === 'api') return false;
  return DYN.test(pos[1] || '');
}

// gh/glab `api` argv walk, pflag semantics: last -X wins (unless noMethodDowngrade), combined shorthand (-iXPUT, -if k=v).
function apiArgScan(args, bin = '', opts = {}) {
  const isGlab = String(bin || '').toLowerCase() === 'glab';
  const shortValued = isGlab ? API_SHORT_VALUED.replace('p', '') : API_SHORT_VALUED;
  let method = null, body = false, opaque = false, input = false, placeholder = false;
  const pos = [], fields = [];
  const pushField = (rawField, valTok) => {
    const eqIdx = rawField.indexOf('=');
    fields.push({
      key: eqIdx < 0 ? null : rawField.slice(0, eqIdx),
      val: eqIdx < 0 ? rawField : rawField.slice(eqIdx + 1),
      dyn: isExpanded(valTok) || isSplittable(valTok),
    });
  };
  const setMethod = (val) => {
    const next = String(val ?? '').trim().toUpperCase();
    if (!next) { opaque = true; return; }
    if (opts.noMethodDowngrade && method && !isReadMethod(method) && isReadMethod(next)) return;
    method = next;
  };
  walkHttpArgs(bin || 'gh', args, {
    flagsAfterDashDash: false,
    shortValued,
    onToken(a) { if (isSplittable(a)) opaque = true; },
    onConsumedValue(_, val) { if (isSplittable(val)) opaque = true; },
    onLongFlag(a, name, hasEq, eqVal, i) {
      if (DYN.test(name)) { opaque = true; return 'handled'; }
      let val = hasEq ? eqVal : null;
      let consumed = false;
      if (!hasEq && API_SCAN_VALUED.has(name)) {
        val = args[i + 1] ?? '';
        if (isSplittable(val)) opaque = true;
        consumed = true;
      }
      const valTok = hasEq ? a : (val ?? '');
      if (name === '--method') setMethod(val);
      else if (name === '--placeholder') placeholder = true;
      else if (API_BODY_LONG.has(name)) {
        body = true;
        if (name === '--input') input = true;
        else pushField(val ?? '', valTok);
      }
      return consumed ? 'consumed' : 'handled';
    },
    onShortChar(ch, a, k, i) {
      if (DYN.test(ch)) { opaque = true; return 'break'; }
      if (!shortValued.includes(ch)) return null;
      const inline = a.slice(k + 1);
      const val = inline || (args[i + 1] ?? '');
      const valTok = inline ? a : val;
      if (!inline && isSplittable(val)) opaque = true;
      if (ch === 'X') setMethod(val.replace(/^=/, ''));
      else if (ch === 'f' || ch === 'F') { body = true; pushField(val.replace(/^=/, ''), valTok); }
      return inline ? 'break' : 'consumed_break';
    },
    onPositional(a) { pos.push(a); },
  });
  if (placeholder || pos.slice(1).some((p) => /^[$`{*?[]/.test(p) || isOpaqueDynToken(p))) opaque = true;
  return { method: method || (body ? 'POST' : 'GET'), opaque, input, fields, pos };
}

function isGqlOpaque(scan, pos1, text) {
  return scan.input
    || scan.pos.length > 2
    || scan.fields.some((f) => f.key === null || DYN.test(f.key) || (/^query$/i.test(f.key) && (f.dyn || f.val.startsWith('@'))))
    || isExpanded(pos1) || pos1.includes('?') || apiWriteNeedsGuard(text, scan)
    || scan.pos.slice(1).some(isOpaqueDynToken);
}
const isGraphqlEndpoint = (ep) => /(^|\/)graphql(?:\/+|[?#]|$)/i.test(collapsePathSlashes(ep));

// Unified gh/glab `api` evaluator shared by apiShellGuard() (shell) and classifyTool() (MCP).
function evaluateApiCall(bin, rest, assigned = [], opts = {}) {
  const hasApiPrefix = opts.hasApiPrefix !== false;
  const noMethodDowngrade = opts.noMethodDowngrade !== undefined ? opts.noMethodDowngrade : !hasApiPrefix;
  const scanArgs = hasApiPrefix ? rest : ['api', ...rest];
  const scan = apiArgScan(scanArgs, bin, { noMethodDowngrade });
  if (scan.opaque) return { guard: true, read: false, scan };
  const text = rest.join(' ');
  const pos1 = collapsePathSlashes(scan.pos[1] || '');
  if (isGraphqlEndpoint(pos1)) {
    return { guard: isGqlOpaque(scan, pos1, text), read: false, scan };
  }
  const hc = scanHttpClient(bin, rest, { flagsAfterDashDash: clientKind(bin) === 'api', noMethodDowngrade });
  const ddIdx = rest.indexOf('--');
  if (ddIdx >= 0 && rest.slice(ddIdx + 1).some((a) => /^--(?:input|field|raw-field|form|message|message-file)(?:=|$)/i.test(a) || (/^-[^-]/.test(a) && /[fFm]/.test(a)))) {
    return { guard: true, read: false, scan };
  }
  const opaqueTarget = opts.checkOpaqueTarget ? scanHasOpaqueTarget(hc) : false;
  if (opaqueTarget) return { guard: true, read: false, scan };
  // Keep hc.method: catches `-- -XPUT` / `--request` where pflag-aware apiArgScan stops flags at `--`.
  if (isReadMethod(scan.method) && isReadMethod(hc.method)) {
    return { guard: false, read: true, scan };
  }
  const rawTargets = hc.targetsNoDD;
  const targets = hasApiPrefix && (rawTargets[0] || '').toLowerCase() === 'api' ? rawTargets.slice(1) : rawTargets;
  return { guard: guardNonReadTargets(bin, targets, text, scan, rest, assigned, opts, hc), read: false, scan };
}

const apiShellGuard = (bin, rest, assigned = []) => evaluateApiCall(bin, rest, assigned, { hasApiPrefix: true }).guard;

// Shared VCS quick-action / Prow command guard (imported by vcs-mcp-guard.js).
const VCS_LINE_SEP_RE = /[\u2028\u2029\u0085\x0b\x0c]/g;
const VCS_INVISIBLE_RE = /[\x00-\x08\x0e-\x1f\x7f-\x84\x86-\x9f\u00ad\u034f\u061c\u180b-\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufe00-\ufe0f\ufeff\u{e0000}-\u{e007f}\u{e0100}-\u{e01ef}]/gu;
const UNSAFE_VCS_CMD_RE = /(?:^|[\r\n])[^\S\r\n]*\/(?:merge|auto_merge|approve|unapprove|submit_review\s+approve|lgtm|ok-to-test|hold\s+cancel|remove-hold|unhold|override(?:-sticky)?|rebase|close|reopen|ready|draft|target_branch|cherry[_-]?pick)(?![A-Za-z0-9_/:-]|\.[A-Za-z0-9])/i;
const MAX_VCS_STR_LEN = 65536;
const MAX_VCS_DEPTH = 8;

const canonicalizeVcsText = (s) => s.replace(VCS_LINE_SEP_RE, '\n').replace(VCS_INVISIBLE_RE, '');

function textHasUnsafeVcsCommand(s) {
  if (typeof s !== 'string' || s.length > MAX_VCS_STR_LEN) return true;
  return UNSAFE_VCS_CMD_RE.test(canonicalizeVcsText(s));
}

function argsHasUnsafeVcsCommand(rawArgs, depth = 0, seen = new Set()) {
  if (depth > MAX_VCS_DEPTH) return true;
  if (depth === 0 && (rawArgs === null || typeof rawArgs !== 'object' || Array.isArray(rawArgs))) return true;
  if (typeof rawArgs === 'string') {
    if (rawArgs.length > MAX_VCS_STR_LEN) return true;
    const canon = canonicalizeVcsText(rawArgs);
    if (UNSAFE_VCS_CMD_RE.test(canon)) return true;
    const trimmed = canon.trim();
    if (trimmed.startsWith('{') || trimmed.startsWith('[') || trimmed.startsWith('"')) {
      let parsed;
      try { parsed = JSON.parse(trimmed); } catch { return false; }
      return argsHasUnsafeVcsCommand(parsed, depth + 1, seen);
    }
    return false;
  }
  if (rawArgs === null || typeof rawArgs !== 'object') return false;
  if (seen.has(rawArgs)) return true;
  seen.add(rawArgs);
  try {
    if (Array.isArray(rawArgs)) {
      for (let i = 0; i < rawArgs.length; i++) {
        if (argsHasUnsafeVcsCommand(rawArgs[i], depth + 1, seen)) return true;
      }
      return false;
    }
    for (const k of Object.keys(rawArgs)) {
      if (argsHasUnsafeVcsCommand(k, depth + 1, seen) || argsHasUnsafeVcsCommand(rawArgs[k], depth + 1, seen)) return true;
    }
    return false;
  } finally {
    seen.delete(rawArgs);
  }
}

module.exports = {
  isProtected, positionals, scanHttpClient, isReadMethod,
  hasOpaqueTarget, isUnsafeDynamicApiTarget, httpGuard, ghGlabSubcmdGuard,
  apiArgScan, isGqlOpaque, isGraphqlEndpoint, apiShellGuard, evaluateApiCall,
  UNSAFE_VCS_CMD_RE, textHasUnsafeVcsCommand, argsHasUnsafeVcsCommand, canonicalizeVcsText,
};
