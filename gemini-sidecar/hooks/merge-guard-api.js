// gemini-sidecar/hooks/merge-guard-api.js
// @ai-rules:
// 1. [Constraint]: Requires ONLY ./shell-parse.js (no cycle with merge-guard.js).
// 2. [Contract]: Analyzes gh/glab CLI commands, gh/glab `api` / GraphQL invocations, and HTTP clients
//    (curl/wget/http/https/xh/xhs). Non-read methods or opaque argv shapes guard merge/ref/contents endpoints.
// 3. [Export]: Keep hasOpaqueTarget exported for httpGuard and merge-guard.js classifyTool() (glab_api MCP).
'use strict';

const { DYN, isSplittable, isExpanded } = require('./shell-parse.js');

const PROTECTED = new Set(['main', 'master']);
// `heads/main`, `refs/heads/main`, `+main` all name the same branch.
const normRef = (r) => r.trim().replace(/^\+/, '').replace(/^(refs\/)?heads\//, '').toLowerCase();
const isProtected = (r) => PROTECTED.has(normRef(r));

// Positional tokens of gh/glab, skipping the values of flags that take one.
const API_VALUED = new Set(['-R', '--repo', '--hostname', '-H', '--header', '-X', '--method', '-f', '--raw-field', '-F',
  '--field', '--input', '-q', '--jq', '-t', '--template', '--cache', '-p', '--preview', '-b', '--branch']);
function positionals(args) {
  const out = [];
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a.startsWith('-')) { if (API_VALUED.has(a)) i++; continue; }
    out.push(a);
  }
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
  if (scan.input) return true;
  if (scan.fields.some((f) => f.key === null || DYN.test(f.key))) return true;
  // GitHub Contents API and GitLab v4 files/commits APIs only honor an exact `branch` key; any other key defaults to the default branch.
  const branchFields = scan.fields.filter((f) => /^branch$/.test(f.key));
  if (!branchFields.length) return true;
  if (branchFields.some((f) => !f.val || isProtected(f.val) || f.val.startsWith('@') || f.val.startsWith(':') || /[$`{}:\\%\s*?\[]/.test(f.val) || f.dyn)) return true;
  const ep = scan.pos[1] || '';
  if (ep.includes('?') || /:branch\b/i.test(ep)) return true;
  return false;
}
// text = URL + body/fields of a NON-GET API call (shell curl/wget/gh api/glab api and the glab_api MCP tool).
function apiWriteNeedsGuard(text, scan = null) {
  if (MERGE_ENDPOINT_RE.test(text) || REFS_MAIN_RE.test(text)) return true;
  if (CONTENTS_RE.test(text)) return scan ? contentsBranchUnsafe(scan) : true;
  return false;
}

const BODY_FLAG = {
  curl: /^(-d|--data|--data-[a-z]+|--json|-F|--form|--form-string|-T|--upload-file)(=.*)?$|^-[dFT]./,
  wget: /^--(post-data|post-file|body-data|body-file)(=.*)?$/,
  api: /^(-f|-F|--field|--raw-field|--input)(=.*)?$|^-[fF]./,
};
// Flags whose NEXT token is a value, not the request target (used to find the URL/endpoint candidates).
const HTTP_VALUED = new Set(['-H', '--header', '-d', '--data', '--data-raw', '--data-binary', '--data-urlencode', '-X', '--request',
  '--method', '-o', '--output', '-u', '--user', '-F', '--form', '--form-string', '-T', '--upload-file', '-A', '--user-agent', '-e',
  '--referer', '-b', '--cookie', '-c', '--cookie-jar', '-w', '--write-out', '-m', '--max-time', '--connect-timeout', '--json',
  '-O', '-U', '--post-data', '--post-file', '--body-data', '--body-file', '--password', '--proxy', '-x', ...API_VALUED]);

const CURL_SHORT_VALUED = 'XdFTHoUuAebcDEwymxKCrtQ';
const WGET_SHORT_VALUED = 'tOoPiBUTwQaDXIRAe';

function hasHttpConfigFlag(bin, args) {
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a === '--') break;
    if (bin === 'curl') {
      if (a === '-:' || a === '--next') return true;
      if (a === '-K' || /^--config(=|$)/.test(a)) return true;
      if (a.startsWith('--')) {
        const eq = a.indexOf('=');
        const name = eq < 0 ? a : a.slice(0, eq);
        if (eq < 0 && HTTP_VALUED.has(name)) i++;
        continue;
      }
      if (a.startsWith('-') && a.length > 1) {
        for (let k = 1; k < a.length; k++) {
          const ch = a[k];
          if (ch === 'K' || ch === ':') return true;
          if (CURL_SHORT_VALUED.includes(ch)) {
            if (!a.slice(k + 1)) i++;
            break;
          }
        }
      }
    } else if (bin === 'wget') {
      if (a === '-e' || /^--(execute|config)(=|$)/.test(a)) return true;
      if (a.startsWith('--')) {
        const eq = a.indexOf('=');
        const name = eq < 0 ? a : a.slice(0, eq);
        if (eq < 0 && HTTP_VALUED.has(name)) i++;
        continue;
      }
      if (a.startsWith('-') && a.length > 1) {
        for (let k = 1; k < a.length; k++) {
          const ch = a[k];
          if (ch === 'e') return true;
          if (WGET_SHORT_VALUED.includes(ch)) {
            if (!a.slice(k + 1)) i++;
            break;
          }
        }
      }
    }
  }
  return false;
}

// Request method of an http-client invocation: explicit flag (incl. attached -XPUT for curl, gh and glab) or implied by body flags.
function httpMethod(bin, args) {
  let method = null;
  let body = false;
  let getFlag = false;
  const kind = (bin === 'gh' || bin === 'glab') ? 'api' : (BODY_FLAG[bin] ? bin : null);
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (bin === 'curl' && /^-[^-]./.test(a)) { // combined short flags: -sXPUT, -4XPUT, -sX PUT, -sd '{}', -fsSLd
      for (let k = 1; k < a.length; k++) {
        const ch = a[k];
        if (ch === 'G') getFlag = true;
        if (!CURL_SHORT_VALUED.includes(ch)) continue;
        const val = a.slice(k + 1) || args[i + 1] || '';
        if (ch === 'X') method = val.toUpperCase();
        else if ('dFT'.includes(ch)) body = true;
        if (!a.slice(k + 1)) i++; // value was the next token
        break;
      }
      continue;
    }
    if (a === '-X' || a === '--request' || a === '--method') { method = (args[i + 1] || '').toUpperCase(); i++; continue; }
    if (/^--(request|method)=/.test(a)) { method = a.split('=')[1].toUpperCase(); continue; }
    if ((bin === 'curl' || kind === 'api') && /^-X./.test(a)) { method = a.slice(2).toUpperCase().replace(/^=/, ''); continue; } // -XPUT (curl, gh api, glab api)
    if (bin === 'curl' && (a === '-G' || a === '--get')) getFlag = true;
    if (kind && BODY_FLAG[kind].test(a)) body = true;
    if (!kind && /^[A-Za-z0-9_.-]+(=|:=|=@|@)/.test(a) && !/[:/]\/|^\//.test(a)) body = true; // httpie items
  }
  if (!method && !kind) { const p = args.find((x) => !x.startsWith('-')); if (p && /^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)$/i.test(p)) method = p.toUpperCase(); }
  return method || ((body && !getFlag) ? 'POST' : 'GET');
}
const isReadMethod = (m) => m === 'GET' || m === 'HEAD' || m === 'OPTIONS';

// A request target that is ENTIRELY runtime-determined ($URL) cannot be checked against the endpoint lists.
function hasOpaqueTarget(args) {
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a.startsWith('-')) { if (HTTP_VALUED.has(a)) i++; continue; }
    if (DYN.test(a) && !a.includes('/') && !a.includes('=')) return true;
  }
  return false;
}

function httpArgvOpaque(bin, args) {
  if (hasHttpConfigFlag(bin, args)) return true;
  const shortValued = bin === 'curl' ? CURL_SHORT_VALUED : (bin === 'wget' ? WGET_SHORT_VALUED : '');
  let dd = false;
  let hasUrlFlag = false;
  const pos = [];
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (isSplittable(a)) return true;
    if (!dd && a === '--') { dd = true; continue; }
    if (!dd && a !== '-' && a.startsWith('-')) {
      if (a.startsWith('--')) {
        const eq = a.indexOf('=');
        const name = eq < 0 ? a : a.slice(0, eq);
        if (DYN.test(name) || name === '--next') return true;
        if (name === '--url') {
          hasUrlFlag = true;
          if (eq < 0) { const val = args[i + 1] ?? ''; if (isSplittable(val)) return true; i++; }
        } else if (eq < 0 && HTTP_VALUED.has(name)) {
          const val = args[i + 1] ?? '';
          if (isSplittable(val)) return true;
          i++;
        }
        continue;
      }
      for (let k = 1; k < a.length; k++) {
        const ch = a[k];
        if (DYN.test(ch)) return true;
        if (shortValued && shortValued.includes(ch)) {
          if (!a.slice(k + 1)) { const val = args[i + 1] ?? ''; if (isSplittable(val)) return true; i++; }
          break;
        }
      }
      continue;
    }
    pos.push(a);
  }
  return (pos.length >= 2 || hasUrlFlag) && pos.some((p) => /^[$`]/.test(p));
}

function httpGuard(bin, args) {
  if (httpArgvOpaque(bin, args)) return true;
  if (isReadMethod(httpMethod(bin, args))) return false;
  return apiWriteNeedsGuard(args.join(' ')) || hasOpaqueTarget(args);
}

// gh/glab `api` argv walk, pflag semantics: last -X wins, a valued flag consumes the next word (even '-x'),
// combined shorthand (-iXPUT, -iX PUT, -if k=v). opaque => argv SHAPE is runtime-determined: a splittable word,
// a dynamic flag NAME ("-$M", "--$M", -?PUT), or a positional after `api` starting with an expansion ("$EP" may be -XPUT).
const API_SCAN_VALUED = new Set([...API_VALUED, '--form', '--output', '--placeholder']); // api-only (glab 1.131)
const API_SHORT_VALUED = 'RHXfFqtpb';
const API_BODY_LONG = new Set(['--field', '--raw-field', '--input', '--form']);
function apiArgScan(args) {
  let method = null; let body = false; let opaque = false; let input = false; let placeholder = false; let dd = false;
  const pos = []; const fields = [];
  const pushField = (rawField, valTok) => {
    const eqIdx = rawField.indexOf('=');
    const key = eqIdx < 0 ? null : rawField.slice(0, eqIdx);
    const val = eqIdx < 0 ? rawField : rawField.slice(eqIdx + 1);
    fields.push({ key, val, dyn: isExpanded(valTok) || isSplittable(valTok) });
  };
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (isSplittable(a)) opaque = true;
    if (dd || a === '-' || !a.startsWith('-')) { pos.push(a); continue; }
    if (a === '--') { dd = true; continue; }
    if (a.startsWith('--')) {
      const eq = a.indexOf('=');
      const name = eq < 0 ? a : a.slice(0, eq);
      if (DYN.test(name)) { opaque = true; continue; }
      let val = eq < 0 ? null : a.slice(eq + 1);
      let valTok = a;
      if (val === null && API_SCAN_VALUED.has(name)) { val = args[i + 1] ?? ''; valTok = val; if (isSplittable(val)) opaque = true; i++; }
      if (name === '--method') method = (val ?? '').toUpperCase();
      else if (name === '--placeholder') placeholder = true;
      else if (API_BODY_LONG.has(name)) {
        body = true;
        if (name === '--input') input = true;
        else pushField(val ?? '', valTok);
      }
      continue;
    }
    for (let k = 1; k < a.length; k++) {
      const ch = a[k];
      if (DYN.test(ch)) { opaque = true; break; }
      if (!API_SHORT_VALUED.includes(ch)) continue; // boolean shorthand (-i)
      let val = a.slice(k + 1);
      let valTok = a;
      if (!val) { val = args[i + 1] ?? ''; valTok = val; if (isSplittable(val)) opaque = true; i++; }
      if (ch === 'X') method = val.replace(/^=/, '').toUpperCase();
      else if (ch === 'f' || ch === 'F') {
        body = true;
        pushField(val.replace(/^=/, ''), valTok);
      }
      break;
    }
  }
  if (placeholder || pos.slice(1).some((p) => /^[$`{*?[]/.test(p))) opaque = true; // pos[0] is `api`
  return { method: method || (body ? 'POST' : 'GET'), opaque, input, fields, pos };
}
function isGqlOpaque(scan, pos1, text) {
  return scan.input
    || scan.fields.some((f) => f.key === null || DYN.test(f.key))
    || scan.fields.some((f) => /^query$/i.test(f.key || '') && (f.dyn || f.val.startsWith('@')))
    || isExpanded(pos1)
    || pos1.includes('?')
    || apiWriteNeedsGuard(text, scan)
    || scan.pos.slice(1).some((p) => DYN.test(p) && !p.includes('/') && !p.includes('='));
}
// Shell gh/glab `api`: a READ (per apiArgScan AND httpMethod) with a static argv shape is allowed even with `?query` or
// quoted "$VAR" endpoint segments; a runtime-shaped argv always guards; non-read keeps endpoint/opaque checks from scan.
function apiShellGuard(bin, rest) {
  const s = apiArgScan(rest);
  if (s.opaque) return true;
  const text = rest.join(' ');
  const pos1 = s.pos[1] || '';
  if (/(^|\/)graphql\/?([?#]|$)/i.test(pos1)) return isGqlOpaque(s, pos1, text);
  // Keep httpMethod(bin, rest): catches `-- -XPUT` / `--request` where pflag-aware apiArgScan stops flags at `--`.
  if (isReadMethod(s.method) && isReadMethod(httpMethod(bin, rest))) return false;
  return DYN.test(pos1) || apiWriteNeedsGuard(text, s) || s.pos.slice(1).some((p) => DYN.test(p) && !p.includes('/') && !p.includes('='));
}

module.exports = {
  PROTECTED,
  normRef,
  isProtected,
  API_VALUED,
  positionals,
  GH_CMDS,
  GLAB_CMDS,
  hasSubseq,
  MERGE_ENDPOINT_RE,
  REFS_MAIN_RE,
  CONTENTS_RE,
  contentsBranchUnsafe,
  apiWriteNeedsGuard,
  BODY_FLAG,
  HTTP_VALUED,
  CURL_SHORT_VALUED,
  WGET_SHORT_VALUED,
  hasHttpConfigFlag,
  httpMethod,
  isReadMethod,
  hasOpaqueTarget,
  httpArgvOpaque,
  httpGuard,
  API_SCAN_VALUED,
  API_SHORT_VALUED,
  API_BODY_LONG,
  apiArgScan,
  isGqlOpaque,
  apiShellGuard,
};
