// gemini-sidecar/hooks/shell-parse.js
// @ai-rules:
// 1. [Constraint]: Zero local require() dependencies and zero Node built-ins (pure stdlib-free JS) so
//    merge-guard-api.js and merge-guard.js can import it without cycles.
// 2. [Contract]: matchParen / matchBrace are quote-, comment-, and heredoc-aware and return n + 1 for
//    UNTERMINATED constructs; parseShell sets `unsafe = true` on any unterminated quote/$( )/backtick/$'..'/heredoc
//    or unsafe whitespace so callers fail closed.
// 3. [Invariant]: SPLIT / EXP side channels are keyed by post-quote token TEXT rather than per-token index
//    metadata. A token-text collision can only ADD guards (fail closed), never loosen; full per-token metadata
//    would require threading parallel arrays through stripPrefix() slices across 20+ call sites.
// 4. [Contract]: parseShell() attaches `.piped` (upstream `|`/`|&`, propagated across blank lines/comments and
//    piped `{ ... }` / `( ... )` compound groups) and `.inputRedir` (`<`/`<<`/`<<<` stdin redirects) on each cmd.
'use strict';

const UNSAFE_WS_RE = /[\x0b\x0c\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]/;
// Word that is only known at runtime (variable, substitution, brace expansion, glob) -- cannot be proven safe.
const DYN = /[$`{*?[]/;
// Words whose runtime value can split into SEVERAL argv words (unquoted $X/$(..)/`..`/${..}/<(..), quoted "$@"/"${A[@]}"/
// "${!P@}", brace/glob at word start or after a leading '-'). Filled by parseShell only while withShellMarks runs; null
// elsewhere => isSplittable falls back to DYN (fail closed).
// CR-M8 invariant: SPLIT and EXP are keyed by post-quote token text (not per-token index metadata on cmd arrays) because
// a collision only ADDS guards and never loosens; per-token metadata would need threading through stripPrefix slices at 20+ call sites.
const SPLIT = { cur: null };
const isSplittable = (t) => (SPLIT.cur ? SPLIT.cur.has(t) : DYN.test(t)) || /\$\{?@|\[@\]/.test(t);
const EXP = { cur: null };
const isExpanded = (t) => (EXP.cur ? EXP.cur.has(t) : /[$`]/.test(t));
const isArrayAssignPrefix = (s) => /^[A-Za-z_][A-Za-z0-9_]*(\[[^\]]*\])?\+?=$/.test(s);

function withShellMarks(fn) {
  const prev = SPLIT.cur;
  const prevExp = EXP.cur;
  SPLIT.cur = new Set();
  EXP.cur = new Set();
  try { return fn(); } finally { SPLIT.cur = prev; EXP.cur = prevExp; }
}

// Shared escape decoder for $'...' (printfMode=false) and printf '%b' (printfMode=true).
function decodeEscapes(s, printfMode = false) {
  const simple = { n: '\n', t: '\t', r: '\r', a: '\x07', b: '\b', e: '\x1b', E: '\x1b', f: '\f', v: '\v', '\\': '\\', "'": "'", '"': '"', '?': '?' };
  let out = '';
  for (let i = 0; i < s.length; i++) {
    const c = s[i];
    if (c !== '\\' || i + 1 >= s.length) { out += c; continue; }
    const d = s[++i];
    if (printfMode && d === 'c') break;
    if (Object.prototype.hasOwnProperty.call(simple, d)) { out += simple[d]; continue; }
    let m;
    if (d === 'x' && (m = /^[0-9a-fA-F]{1,2}/.exec(s.slice(i + 1)))) { out += String.fromCharCode(parseInt(m[0], 16)); i += m[0].length; continue; }
    if ((d === 'u' || d === 'U') && (m = new RegExp(`^[0-9a-fA-F]{1,${d === 'u' ? 4 : 8}}`).exec(s.slice(i + 1)))) {
      try { out += String.fromCodePoint(parseInt(m[0], 16)); } catch { /* invalid code point */ }
      i += m[0].length; continue;
    }
    if (printfMode && d === '0') {
      m = /^[0-7]{1,3}/.exec(s.slice(i + 1));
      out += String.fromCharCode(m ? (parseInt(m[0], 8) & 0xff) : 0);
      if (m) i += m[0].length;
      continue;
    }
    if ((printfMode ? /[1-7]/ : /[0-7]/).test(d) && (m = /^[0-7]{1,3}/.exec(s.slice(i)))) {
      out += String.fromCharCode(parseInt(m[0], 8) & 0xff); i += m[0].length - 1; continue;
    }
    if (!printfMode && d === 'c' && i + 1 < s.length) { out += String.fromCharCode(s[++i].charCodeAt(0) & 0x1f); continue; }
    out += `\\${d}`;
  }
  return out;
}

// Decode the body of an ANSI-C quoted string $'...' (\xHH, \NNN, \uHHHH, \n ...): `git $'m\x65rge'` IS `git merge`.
const decodeAnsiC = (s) => decodeEscapes(s, false);

// Decode bash `printf '%b'` escapes: `\0NNN` (leading 0 + up to 3 octal digits) and `\NNN` (1-3 octal digits).
const decodePrintfB = (s) => decodeEscapes(s, true);

// Index just past the closing quote of an ANSI-C string whose body starts at `start` (\' is an escaped quote).
function scanAnsiC(str, start) {
  let j = start;
  while (j < str.length && str[j] !== "'") j += str[j] === '\\' ? 2 : 1;
  const end = Math.min(j, str.length);
  return { text: decodeAnsiC(str.slice(start, end)), end: Math.min(end + 1, str.length), closed: j < str.length };
}

// Index of the closing backtick (honouring \` escapes), or n if unterminated.
function matchBacktick(str, start) {
  let j = start;
  while (j < str.length && str[j] !== '`') j += str[j] === '\\' ? 2 : 1;
  return Math.min(j, str.length);
}

function isWordStart(str, j, lo) {
  if (j === lo) return true;
  if (!/[ \t\n;&|()]/.test(str[j - 1])) return false;
  let bs = 0;
  for (let k = j - 2; k >= lo && str[k] === '\\'; k--) bs++;
  return (bs % 2) === 0;
}

// Parse `<<[-]WORD` starting at str[i] === '<' (not `<<<`). Returns { delim, strip, quoted, next } or null.
function readHeredocStart(str, i) {
  if (!(str[i] === '<' && str[i + 1] === '<' && str[i + 2] !== '<' && (i === 0 || str[i - 1] !== '<'))) return null;
  const n = str.length;
  let j = i + 2;
  const strip = str[j] === '-';
  if (strip) j++;
  while (str[j] === ' ' || str[j] === '\t') j++;
  let delim = '';
  let quoted = false;
  while (j < n && !/[\s;&|()<>]/.test(str[j])) {
    const ch = str[j];
    if (ch === '$' && str[j + 1] === "'") {
      quoted = true;
      const r = scanAnsiC(str, j + 2);
      delim += r.text;
      j = r.end;
      continue;
    }
    if (ch === '$' && str[j + 1] === '"') {
      quoted = true;
      j++;
      continue;
    }
    if (ch === "'") {
      quoted = true;
      const k = str.indexOf("'", j + 1);
      const e = k === -1 ? n : k;
      delim += str.slice(j + 1, e); j = Math.min(e + 1, n); continue;
    }
    if (ch === '"') {
      quoted = true;
      j++;
      while (j < n && str[j] !== '"') {
        if (str[j] === '\\' && j + 1 < n) {
          if (str[j + 1] === '\n') { j += 2; continue; }
          delim += '$`"\\'.includes(str[j + 1]) ? str[j + 1] : '\\' + str[j + 1];
          j += 2;
          continue;
        }
        delim += str[j++];
      }
      if (j < n) j++;
      continue;
    }
    if (ch === '\\') { quoted = true; delim += str[j + 1] ?? ''; j = Math.min(j + 2, n); continue; }
    delim += ch; j++;
  }
  return { delim, strip, quoted, next: j };
}

// Skip heredoc bodies starting at str[i] (just after a newline). Returns { next, bodies, ok } -- ok=false when a
// terminator line is missing (unterminated heredoc).
function skipHeredocBodies(str, i, pending) {
  const n = str.length;
  const bodies = [];
  let ok = true;
  const hasOddTrailingBs = (line) => {
    let bs = 0;
    for (let k = line.length - 1; k >= 0 && line[k] === '\\'; k--) bs++;
    return (bs % 2) === 1;
  };
  for (const hd of pending) {
    const body = [];
    let found = false;
    while (i < n) {
      let e = str.indexOf('\n', i);
      if (e === -1) e = n;
      const line = str.slice(i, e);
      i = Math.min(e + 1, n);
      if (!hd.quoted) {
        let joined = line;
        while (hasOddTrailingBs(joined) && i < n) {
          let e2 = str.indexOf('\n', i);
          if (e2 === -1) e2 = n;
          const nextLine = str.slice(i, e2);
          i = Math.min(e2 + 1, n);
          joined = joined.slice(0, -1) + nextLine;
        }
        if (hd.strip) joined = joined.replace(/^\t+/, '');
        if (hasOddTrailingBs(joined)) { ok = false; body.push(joined); break; }
        if (joined === hd.delim) { found = true; break; }
        body.push(joined);
        continue;
      }
      if ((hd.strip ? line.replace(/^\t+/, '') : line) === hd.delim) { found = true; break; }
      body.push(line);
    }
    if (!found) ok = false;
    bodies.push({ hd, text: body.join('\n') });
  }
  return { next: i, bodies, ok };
}

function matchBrace(str, start, depth = 0) {
  if (depth > 32) return str.length + 1;
  const n = str.length;
  const UNTERM = n + 1;
  let j = start;
  while (j < n) {
    const c = str[j];
    if (c === '}') return j + 1;
    if (c === '\\') {
      if (j + 1 >= n) return UNTERM;
      j += 2;
      continue;
    }
    if (c === '$' && str[j + 1] === "'") {
      const r = scanAnsiC(str, j + 2);
      if (!r.closed) return UNTERM;
      j = r.end;
      continue;
    }
    if (c === "'") {
      const k = str.indexOf("'", j + 1);
      if (k === -1) return UNTERM;
      j = k + 1;
      continue;
    }
    if (c === '"') {
      j++;
      while (j < n && str[j] !== '"') {
        if (str[j] === '\\') {
          if (j + 1 >= n) return UNTERM;
          j += 2;
          continue;
        }
        if (str[j] === '$' && str[j + 1] === '(') {
          j = matchParen(str, j + 2, depth + 1);
          if (j > n) return UNTERM;
          continue;
        }
        if (str[j] === '$' && str[j + 1] === '{') {
          j = matchBrace(str, j + 2, depth + 1);
          if (j > n) return UNTERM;
          continue;
        }
        if (str[j] === '`') {
          const k = matchBacktick(str, j + 1);
          if (k >= n) return UNTERM;
          j = k + 1;
          continue;
        }
        j++;
      }
      if (j >= n) return UNTERM;
      j++;
      continue;
    }
    if (c === '$' && str[j + 1] === '(') {
      j = matchParen(str, j + 2, depth + 1);
      if (j > n) return UNTERM;
      continue;
    }
    if (c === '$' && str[j + 1] === '{') {
      j = matchBrace(str, j + 2, depth + 1);
      if (j > n) return UNTERM;
      continue;
    }
    if (c === '`') {
      const k = matchBacktick(str, j + 1);
      if (k >= n) return UNTERM;
      j = k + 1;
      continue;
    }
    j++;
  }
  return UNTERM;
}

// Quote-, comment-, heredoc- and nesting-aware: returns the index just past the ')' matching the '(' before `start`,
// or n + 1 when the construct is UNTERMINATED (callers must fail closed). Quotes ('..', "..", $'..'), backticks,
// ${..}, `# comments`, heredoc bodies and nested $( ) must not close the substitution early; otherwise the remainder
// of the command is re-parsed with the wrong state and a trailing `git push origin main` hides.
const CASE_PREFIX_WORDS = new Set(['time', '!', 'then', 'do', 'else', 'elif', 'coproc']);
const REDIR_OP_RE = /^\d*(<>|>>?\|?|<<?<?|>&|<&|&>>?)/;
const REDIR_OP_EXACT_RE = /^\d*(<>|>>?\|?|<<?<?|>&|<&|&>>?)$/;
const IN_REDIR_RE = /^0*(?:<>|<)/;

function nextCompoundPrefixOk(word, isPlain, tokCount, firstWord, prevWord, allowBrace = false) {
  return isPlain && (
    CASE_PREFIX_WORDS.has(word)
    || (allowBrace && word === '{')
    || (word === '-p' && prevWord === 'time')
    || (tokCount === 2 && firstWord === 'coproc' && /^[A-Za-z_][A-Za-z0-9_]*$/.test(word))
  );
}

function setCasePhase(frame, phase) {
  frame.phase = phase;
  frame.inPatternParen = false;
  frame.inPatternPipe = false;
}

function isCaseEsacClose(top, below, nextCh) {
  return Boolean(top && top.kind === 'case' && !top.inPatternParen && !top.inPatternPipe
    && !(top.phase === 'pattern' && nextCh === ')' && below?.kind !== 'paren'));
}

function isCaseInTransition(top, isPlain, word, tokCount, prevWord) {
  return Boolean(isPlain && top && top.kind === 'case' && top.phase === 'word' && word === 'in' && (tokCount === 0 || prevWord !== 'case'));
}

function caseClauseDelimLen(str, idx, top) {
  if (!(top && top.kind === 'case' && (str[idx + 1] === ';' || str[idx + 1] === '&'))) return 0;
  return (str[idx + 1] === ';' && str[idx + 2] === '&') ? 3 : 2;
}

function matchParen(str, start, rdepth = 0) {
  if (rdepth > 32) return str.length + 1;
  const n = str.length;
  const UNTERM = n + 1;
  const stack = [{ kind: 'paren' }];
  let j = start;
  const pending = [];
  let word = '';
  let wordQuoted = false;
  let tokIdx = 0;
  let firstWord = '';
  let lastWord = '';
  let compoundPrefixOk = true;
  const resetCmd = () => { tokIdx = 0; firstWord = ''; lastWord = ''; compoundPrefixOk = true; };
  const flushWord = () => {
    if (!word && !wordQuoted) return;
    const top = stack[stack.length - 1];
    const below = stack[stack.length - 2];
    const inCaseHdr = Boolean(top && top.kind === 'case' && (top.phase === 'word' || top.phase === 'pattern'));
    if (!wordQuoted && tokIdx === 0 && word === 'esac' && isCaseEsacClose(top, below, str[j])) {
      stack.pop();
    } else if (!wordQuoted && word === 'case' && !inCaseHdr && (tokIdx === 0 || compoundPrefixOk)) {
      if (stack.length >= 512) { stack.length = 0; return false; }
      stack.push({ kind: 'case', phase: 'word', inPatternParen: false, inPatternPipe: false });
    }
    if (isCaseInTransition(top, !wordQuoted, word, tokIdx, lastWord)) {
      setCasePhase(top, 'pattern');
    }
    tokIdx++;
    if (tokIdx === 1) firstWord = word;
    if (compoundPrefixOk && !nextCompoundPrefixOk(word, !wordQuoted, tokIdx, firstWord, lastWord, true)) {
      compoundPrefixOk = false;
    }
    lastWord = word;
    word = '';
    wordQuoted = false;
    return true;
  };
  while (j < n && stack.length > 0) {
    const c = str[j];
    if (c === '\\') { wordQuoted = true; j += 2; continue; }
    if (c === "'") { const k = str.indexOf("'", j + 1); if (k === -1) return UNTERM; wordQuoted = true; j = k + 1; continue; }
    if (c === '$' && str[j + 1] === "'") { const r = scanAnsiC(str, j + 2); if (!r.closed) return UNTERM; wordQuoted = true; j = r.end; continue; }
    if (c === '"') {
      wordQuoted = true;
      j++;
      while (j < n && str[j] !== '"') {
        if (str[j] === '\\') { j += 2; continue; }
        if (str[j] === '$' && str[j + 1] === '(') { j = matchParen(str, j + 2, rdepth + 1); if (j > n) return UNTERM; continue; }
        if (str[j] === '$' && str[j + 1] === '{') { j = matchBrace(str, j + 2, rdepth + 1); if (j > n) return UNTERM; continue; }
        if (str[j] === '`') { const k = matchBacktick(str, j + 1); if (k >= n) return UNTERM; j = k + 1; continue; }
        j++;
      }
      if (j >= n) return UNTERM;
      j++; continue;
    }
    if (c === '`') { const k = matchBacktick(str, j + 1); if (k >= n) return UNTERM; wordQuoted = true; j = k + 1; continue; }
    if (c === '$' && str[j + 1] === '{') { j = matchBrace(str, j + 2, rdepth + 1); if (j > n) return UNTERM; wordQuoted = true; continue; }
    if (c === '#' && isWordStart(str, j, start)) { if (flushWord() === false) return UNTERM; const k = str.indexOf('\n', j); j = k === -1 ? n : k; continue; }
    if (c === '<' && str[j + 1] === '<' && str[j + 2] !== '<' && (j === 0 || str[j - 1] !== '<')) {
      if (flushWord() === false) return UNTERM;
      const hd = readHeredocStart(str, j);
      pending.push(hd); j = hd.next; continue;
    }
    if (c === '\n' && pending.length) {
      if (flushWord() === false) return UNTERM;
      resetCmd();
      const r = skipHeredocBodies(str, j + 1, pending.splice(0));
      if (!r.ok) return UNTERM;
      j = r.next; continue;
    }
    if (c === ' ' || c === '\t') { if (flushWord() === false) return UNTERM; j++; continue; }
    if ((c === '>' && (str[j + 1] === '&' || str[j + 1] === '|')) || (c === '<' && str[j + 1] === '&') || (c === '&' && str[j + 1] === '>')) {
      if (flushWord() === false) return UNTERM;
      j += 2; continue;
    }
    if ((c === '$' || c === '<' || c === '>') && str[j + 1] === '(') {
      if (flushWord() === false) return UNTERM;
      if (stack.length >= 512) return UNTERM;
      stack.push({ kind: 'paren' });
      resetCmd();
      j += 2; continue;
    }
    if (c === '<' || c === '>') { if (flushWord() === false) return UNTERM; j++; continue; }
    if (c === '(') {
      const top = stack[stack.length - 1];
      if (top && top.kind === 'case' && top.phase === 'pattern' && !word && !wordQuoted) {
        top.inPatternParen = true;
        resetCmd();
        j++; continue;
      }
      if (flushWord() === false) return UNTERM;
      if (stack.length >= 512) return UNTERM;
      stack.push({ kind: 'paren' });
      resetCmd();
      j++; continue;
    }
    if (c === ')') {
      if (flushWord() === false) return UNTERM;
      const top = stack[stack.length - 1];
      if (top && top.kind === 'case' && top.phase === 'pattern') {
        setCasePhase(top, 'body');
        resetCmd();
        j++; continue;
      }
      if (top && top.kind === 'paren') {
        stack.pop();
        resetCmd();
        j++;
        if (stack.length === 0) return j;
        continue;
      }
      return UNTERM;
    }
    if (c === ';') {
      if (flushWord() === false) return UNTERM;
      const top = stack[stack.length - 1];
      const caseStep = caseClauseDelimLen(str, j, top);
      if (caseStep) {
        setCasePhase(top, 'pattern');
        resetCmd();
        j += caseStep;
        continue;
      }
      resetCmd(); j++; continue;
    }
    if (c === '|' || c === '&' || c === '\n') {
      if (flushWord() === false) return UNTERM;
      if (c === '|' && str[j + 1] !== '|' && str[j + 1] !== '&') {
        const top = stack[stack.length - 1];
        if (top && top.kind === 'case' && top.phase === 'pattern') top.inPatternPipe = true;
      }
      resetCmd();
      j += (c !== '\n' && (str[j + 1] === c || (c === '|' && str[j + 1] === '&'))) ? 2 : 1;
      continue;
    }
    word += c;
    j++;
  }
  return stack.length === 0 ? j : UNTERM;
}

// Collect $( ) / backtick substitutions that an UNQUOTED heredoc body would execute. Returns true if one is
// unterminated (caller treats the whole command as unanalyzable => guarded).
// quoteAware=true is for array-assignment bodies `arr=('$(x)' "$(y)")`: inside '...' nothing expands (skip it), inside
// "..." substitutions are live. Heredoc bodies MUST stay quoteAware=false: a single quote there is a literal character
// and `$( )` still executes.
function bodySubstitutions(body, nested, quoteAware = false, pipedNested = null) {
  let unsafe = false;
  let inDouble = false;
  const addNested = (txt, isOut = false) => {
    nested.push(txt);
    if (pipedNested) pipedNested.push(isOut);
  };
  const handleParenSub = (startIdx, isOut = false) => {
    const end = matchParen(body, startIdx);
    if (end > body.length) { unsafe = true; addNested(body.slice(startIdx), isOut); return body.length; }
    addNested(body.slice(startIdx, Math.max(startIdx, end - 1)), isOut);
    return end - 1;
  };
  for (let i = 0; i < body.length; i++) {
    if (body[i] === '\\') { i++; continue; }
    if (quoteAware) {
      if (body[i] === '"') { inDouble = !inDouble; continue; }
      if (!inDouble) {
        if (body[i] === '$' && body[i + 1] === "'") {
          const r = scanAnsiC(body, i + 2);
          if (!r.closed || r.text.includes('\0')) { unsafe = true; break; }
          i = r.end - 1; continue;
        }
        if (body[i] === "'") {
          const k = body.indexOf("'", i + 1);
          if (k === -1) { unsafe = true; break; } // unterminated '...' => unanalyzable
          i = k; continue;
        }
        if (body[i] === '#' && isWordStart(body, i, 0)) {
          const k = body.indexOf('\n', i);
          if (k === -1) break;
          i = k; continue;
        }
      }
    }
    if (body[i] === '$' && body[i + 1] === '(') {
      i = handleParenSub(i + 2, false);
    } else if ((body[i] === '<' || body[i] === '>') && body[i + 1] === '(') {
      i = handleParenSub(i + 2, body[i] === '>');
    } else if (body[i] === '$' && body[i + 1] === '{') {
      const end = matchBrace(body, i + 2);
      if (end > body.length) { unsafe = true; addNested(body.slice(i + 2)); break; }
      if (bodySubstitutions(body.slice(i + 2, Math.max(i + 2, end - 1)), nested, false, pipedNested)) unsafe = true;
      i = end - 1;
    } else if (body[i] === '`') {
      const end = matchBacktick(body, i + 1);
      if (end >= body.length) { unsafe = true; addNested(body.slice(i + 1)); break; }
      addNested(body.slice(i + 1, end));
      i = end;
    }
  }
  return unsafe;
}

// Returns { cmds, nested, pipedNested, unsafe }; unsafe=true when ANY construct is unterminated (quote, $( ), backtick, $'..', heredoc
// without terminator) -- the shell would reject or mis-split it, so it is analyzed as guarded. `f[k]` marks token k as a redirection operator
// (built from an UNQUOTED < or >, so a quoted '>' argument is never mistaken for one). `nested` holds the bodies of
// $(...), `...`, <(...), >(...) and of command substitutions inside unquoted heredocs, to be analyzed as commands.
function parseShell(str) {
  const cmds = [];
  const nested = [];
  const pipedNested = [];
  const pending = []; // heredocs whose bodies start after the next newline
  let unsafe = false;
  let tokens = [];
  let flags = [];
  let cur = '';
  let has = false; // a token is in progress (so '' counts as a token)
  let curRedir = false;
  let curSplit = false;
  let braceDepth = 0;
  let curExp = false;
  let redirTail = false; // previous char appended was an unquoted < or >
  let nextPiped = false;
  let curInputRedir = false;
  let curRawBrace = false;
  let curRawCloseBrace = false;
  let curQuoted = false;
  let rootInputRedir = false;
  let closingGroup = null;
  let pendingTailGroup = null;
  const groupStack = [];
  let pipedGroupCount = 0;
  let sessionRedirCount = 0;
  const pushGroup = (frame) => {
    if (groupStack.length >= 512) { unsafe = true; return false; }
    groupStack.push(frame);
    if (frame.piped) pipedGroupCount++;
    if (frame.sessionInputRedir) sessionRedirCount++;
    return true;
  };
  const groupPiped = () => pipedGroupCount > 0;
  const sessionInRedir = () => rootInputRedir || sessionRedirCount > 0;
  const topGroup = () => (groupStack.length ? groupStack[groupStack.length - 1] : null);
  const inCaseHeader = () => { const g = topGroup(); return Boolean(g && g.kind === 'case' && (g.phase === 'word' || g.phase === 'pattern')); };
  const COMPOUND_START_KW = new Set(['if', 'while', 'until', 'for', 'select', 'case']);
  let compoundPrefixOk = true;
  const resetCur = () => {
    cur = ''; has = false; curRedir = false; curSplit = false; braceDepth = 0; curExp = false;
    curRawBrace = false; curRawCloseBrace = false; curQuoted = false;
  };
  const popGroupKind = (kind) => {
    const top = topGroup();
    if (!top || top.kind !== kind) return null;
    groupStack.pop();
    if (top.piped) pipedGroupCount--;
    if (top.sessionInputRedir) sessionRedirCount--;
    return top;
  };
  const hasOnlyRedirs = (skipFirst = false) => {
    let idx = skipFirst ? 1 : 0;
    while (idx < tokens.length) {
      if (!flags[idx]) return false;
      if (REDIR_OP_EXACT_RE.test(tokens[idx])) idx++;
      idx++;
    }
    return true;
  };
  const hasInRedirFlag = () => curInputRedir || tokens.some((tk, idx) => flags[idx] && IN_REDIR_RE.test(tk));
  const pushTok = () => {
    if (has) {
      const top = topGroup();
      const below = groupStack.length >= 2 ? groupStack[groupStack.length - 2] : null;
      if (!curRedir && !curQuoted && cur === '{' && curRawBrace && !inCaseHeader() && (tokens.length === 0 || compoundPrefixOk)) {
        pushGroup({ kind: 'brace', piped: nextPiped || groupPiped(), startIdx: cmds.length, nestedStartIdx: nested.length });
      } else if (tokens.length === 0 && !curRedir && !curQuoted && !inCaseHeader() && cur === '}' && curRawCloseBrace) {
        const frame = popGroupKind('brace');
        if (frame) closingGroup = { startIdx: frame.startIdx, endIdx: cmds.length, nestedStartIdx: frame.nestedStartIdx, nestedEndIdx: nested.length };
      } else if (!curRedir && !curQuoted && tokens.length === 0 && !inCaseHeader() && (cur === 'fi' || cur === 'done')) {
        const f = popGroupKind(cur === 'fi' ? 'if' : 'loop');
        if (f) closingGroup = { startIdx: f.startIdx, endIdx: cmds.length, nestedStartIdx: f.nestedStartIdx, nestedEndIdx: nested.length };
      } else if (!curRedir && !curQuoted && tokens.length === 0 && cur === 'esac' && isCaseEsacClose(top, below, str[i])) {
        const f = popGroupKind('case');
        if (f) closingGroup = { startIdx: f.startIdx, endIdx: cmds.length, nestedStartIdx: f.nestedStartIdx, nestedEndIdx: nested.length };
      } else if (!curRedir && !curQuoted && COMPOUND_START_KW.has(cur) && !inCaseHeader() && (tokens.length === 0 || compoundPrefixOk)) {
        if (cur === 'if') pushGroup({ kind: 'if', piped: nextPiped || groupPiped(), startIdx: cmds.length, nestedStartIdx: nested.length });
        else if (cur === 'case') {
          pushGroup({ kind: 'case', phase: 'word', inPatternParen: false, inPatternPipe: false, piped: nextPiped || groupPiped(), startIdx: cmds.length, nestedStartIdx: nested.length });
        } else {
          pushGroup({ kind: 'loop', piped: nextPiped || groupPiped(), startIdx: cmds.length, nestedStartIdx: nested.length });
        }
      }
      if (isCaseInTransition(top, !curRedir && !curQuoted, cur, tokens.length, tokens[tokens.length - 1] || '')) {
        setCasePhase(top, 'pattern');
      }
      tokens.push(cur); flags.push(curRedir);
      if (compoundPrefixOk) {
        const prev = tokens.length >= 2 ? tokens[tokens.length - 2] : '';
        if (!nextCompoundPrefixOk(cur, !curRedir && !curQuoted, tokens.length, tokens[0], prev, true)) {
          compoundPrefixOk = false;
        }
      }
      if (curSplit && SPLIT.cur) SPLIT.cur.add(cur);
      if (curExp && EXP.cur) EXP.cur.add(cur);
    }
    resetCur();
  };
  const pushCmd = (pipeNext = false, keepPipeIfEmpty = false) => {
    pushTok();
    const inRedir = hasInRedirFlag();
    const applyTailInRedir = (grp, skipFirst) => {
      if (!grp) return null;
      if (inRedir && hasOnlyRedirs(skipFirst)) {
        for (let j = grp.startIdx; j < grp.endIdx; j++) cmds[j].inputRedir = true;
        for (let ni = grp.nestedStartIdx; ni < grp.nestedEndIdx; ni++) pipedNested[ni] = true;
      }
      return null;
    };
    closingGroup = applyTailInRedir(closingGroup, true);
    pendingTailGroup = applyTailInRedir(pendingTailGroup, false);
    if (tokens.length) {
      const nonRedir = [];
      for (let k = 0; k < tokens.length; k++) {
        if (flags[k]) {
          if (REDIR_OP_EXACT_RE.test(tokens[k])) k++;
          continue;
        }
        nonRedir.push(tokens[k]);
      }
      const cmdInRedir = inRedir || sessionInRedir();
      cmds.push({ t: tokens, f: flags, piped: nextPiped || groupPiped(), inputRedir: cmdInRedir });
      let exIdx = 0;
      const EXEC_PREFIX_KW = new Set(['{', 'if', 'while', 'until', 'then', 'do', 'else', 'elif', '!']);
      while (exIdx < nonRedir.length) {
        const tk = nonRedir[exIdx];
        if (EXEC_PREFIX_KW.has(tk) || /^[A-Za-z_][A-Za-z0-9_]*(\[[^\]]*\])?\+?=/.test(tk)) { exIdx++; continue; }
        if (tk === 'time') {
          exIdx++;
          while (exIdx < nonRedir.length && nonRedir[exIdx] === '-p') exIdx++;
          continue;
        }
        if (tk === 'command') {
          exIdx++;
          while (exIdx < nonRedir.length && (nonRedir[exIdx] === '-p' || nonRedir[exIdx] === '--')) exIdx++;
          continue;
        }
        if (tk === 'builtin') {
          exIdx++;
          if (exIdx < nonRedir.length && nonRedir[exIdx] === '--') exIdx++;
          continue;
        }
        break;
      }
      if (inRedir && exIdx < nonRedir.length && nonRedir[exIdx] === 'exec') {
        let remIdx = exIdx + 1;
        while (remIdx < nonRedir.length) {
          const arg = nonRedir[remIdx];
          if (arg === '--') { remIdx++; break; }
          if (arg.startsWith('-') && arg.length > 1) {
            let needsVal = false;
            for (let k = 1; k < arg.length; k++) {
              if (arg[k] === 'a') { needsVal = !arg.slice(k + 1); break; }
            }
            remIdx++;
            if (needsVal && remIdx < nonRedir.length) remIdx++;
            continue;
          }
          break;
        }
        if (remIdx >= nonRedir.length) {
          let parenFrame = null;
          for (let gi = groupStack.length - 1; gi >= 0; gi--) {
            if (groupStack[gi].kind === 'paren') { parenFrame = groupStack[gi]; break; }
          }
          if (parenFrame) {
            if (!parenFrame.sessionInputRedir) { parenFrame.sessionInputRedir = true; sessionRedirCount++; }
          } else rootInputRedir = true;
        }
      }
      nextPiped = pipeNext;
    } else if (!keepPipeIfEmpty) {
      nextPiped = pipeNext;
    }
    tokens = []; flags = []; curInputRedir = false; compoundPrefixOk = true;
  };
  const n = str.length;
  let i = 0;

  const pushBodySubs = (text, quoteAware = false) => {
    const subPiped = [];
    if (bodySubstitutions(text, nested, quoteAware, subPiped)) unsafe = true;
    const inherit = nextPiped || groupPiped() || sessionInRedir();
    for (const bp of subPiped) pipedNested.push(Boolean(bp || inherit));
  };
  const grabParen = (start, isOutProc = false) => { // start points just after '('
    const end = matchParen(str, start);
    const closed = end <= n;
    if (!closed) unsafe = true;
    const body = str.slice(start, closed ? end - 1 : n);
    const subPiped = Boolean(isOutProc || nextPiped || groupPiped() || sessionInRedir());
    nested.push(body);
    pipedNested.push(subPiped);
    return Math.min(end, n);
  };
  const grabTick = (start) => { // start points just after the opening backtick
    const end = matchBacktick(str, start);
    if (end >= n) unsafe = true;
    nested.push(str.slice(start, end));
    pipedNested.push(Boolean(nextPiped || groupPiped() || sessionInRedir()));
    return end + 1;
  };
  const grabBrace = (start) => {
    const end = matchBrace(str, start);
    const closed = end <= n;
    if (!closed) unsafe = true;
    const body = str.slice(start, closed ? end - 1 : n);
    pushBodySubs(body, false);
    cur += '${' + body.replace(/\s+/g, '_') + '}';
    return Math.min(end, n);
  };
  const readHeredocBodies = () => {
    const r = skipHeredocBodies(str, i, pending);
    i = r.next;
    if (!r.ok) unsafe = true; // heredoc never terminated
    for (const { hd, text } of r.bodies) if (!hd.quoted) pushBodySubs(text, false);
    pending.length = 0;
  };

  while (i < n) {
    const c = str[i];
    const prevRedir = redirTail;
    redirTail = false;
    if (c === '\\') {
      if (str[i + 1] === '\n') { i += 2; continue; }
      if (str[i + 1] === '\r' || UNSAFE_WS_RE.test(str[i + 1] || '')) unsafe = true;
      cur += str[i + 1] ?? ''; has = true; curQuoted = true; i += 2; continue;
    }
    if (c === "'") {
      const j = str.indexOf("'", i + 1);
      if (j === -1) unsafe = true;
      const end = j === -1 ? n : j;
      cur += str.slice(i + 1, end); has = true; curQuoted = true; i = end + 1; continue;
    }
    if (c === '$' && str[i + 1] === "'") { const r = scanAnsiC(str, i + 2); if (!r.closed || r.text.includes('\0')) unsafe = true; cur += r.text; has = true; curQuoted = true; i = r.end; continue; }
    if (c === '$' && str[i + 1] === '"') { curQuoted = true; i++; continue; } // $"..." locale quoting: same as "..."
    if (c === '"') {
      i++; has = true; curQuoted = true;
      while (i < n && str[i] !== '"') {
        if (str[i] === '\\' && i + 1 < n) {
          if (str[i + 1] === '\n') { i += 2; continue; }
          cur += '$`"\\'.includes(str[i + 1]) ? str[i + 1] : '\\' + str[i + 1];
          i += 2; continue;
        }
        if (str[i] === '$' && str[i + 1] === '@') curSplit = true;
        if (str[i] === '$' && /[A-Za-z_{(@*#?!0-9-]/.test(str[i + 1] || '')) curExp = true;
        if (str[i] === '$' && str[i + 1] === '(') { i = grabParen(i + 2); cur += '$SUBST'; continue; }
        if (str[i] === '$' && str[i + 1] === '{') { const b = cur.length; i = grabBrace(i + 2); const g = cur.slice(b); if (g.startsWith('${!') || g.includes('@')) curSplit = true; continue; }
        if (str[i] === '`') { i = grabTick(i + 1); cur += '$SUBST'; curExp = true; continue; }
        cur += str[i]; i++;
      }
      if (i >= n) unsafe = true; // unterminated "..."
      i++; continue;
    }
    if (c === '$' && str[i + 1] === '(') { i = grabParen(i + 2); cur += '$SUBST'; has = true; curSplit = true; curExp = true; continue; }
    if (c === '$' && str[i + 1] === '{') { i = grabBrace(i + 2); has = true; curSplit = true; curExp = true; continue; }
    if ((c === '<' || c === '>') && str[i + 1] === '(') { i = grabParen(i + 2, c === '>'); cur += '$SUBST'; has = true; curSplit = true; curExp = true; continue; }
    if (c === '`') { i = grabTick(i + 1); cur += '$SUBST'; has = true; curSplit = true; curExp = true; continue; }
    if (c === '#' && !has) { const e = str.indexOf('\n', i); i = e === -1 ? n : e; continue; } // comment to end of line
    if (c === '<' && str[i + 1] === '<' && str[i + 2] !== '<' && (i === 0 || str[i - 1] !== '<')) { // heredoc: <<WORD / <<-WORD / <<'WORD'
      const hdFd = !curQuoted && /^\d+$/.test(cur) ? cur : '';
      if (hdFd) resetCur(); // fd prefix (3<<EOF)
      if (!hdFd || /^0+$/.test(hdFd)) curInputRedir = true;
      pushTok();
      const hd = readHeredocStart(str, i);
      pending.push(hd);
      i = hd.next; continue;
    }
    if (c === '(' && isArrayAssignPrefix(cur)) {
      const end = matchParen(str, i + 1);
      const closed = end <= n;
      if (!closed) unsafe = true;
      const body = str.slice(i + 1, closed ? end - 1 : n);
      pushBodySubs(body, true);
      const normBody = body.replace(/\r?\n/g, ' ');
      cur += '(' + normBody + ')';
      has = true;
      i = Math.min(end, n);
      continue;
    }
    if (c === ';' || c === '&' || c === '|' || c === '\n' || c === '(' || c === ')') {
      // `>&` / `2>&1` / `&>` / `>|` are redirections, not command separators.
      if (c === '|' && prevRedir && /^\d*>$/.test(cur)) { cur += c; has = true; i++; continue; }
      if (c === '&' && (prevRedir || str[i + 1] === '>')) {
        if (has && !prevRedir && (curQuoted || !/^\d*$/.test(cur))) pushTok();
        cur += c; has = true; i++; continue;
      }
      const top = topGroup();
      const caseStep = c === ';' ? caseClauseDelimLen(str, i, top) : 0;
      if (caseStep) {
        pushCmd(false);
        setCasePhase(top, 'pattern');
        i += caseStep;
        continue;
      }
      if (c === '|' && str[i + 1] === '|') { pushCmd(false); i += 2; continue; }
      if (c === '|' && str[i + 1] === '&') { pushCmd(true); i += 2; continue; }
      if (c === '|') {
        const isCasePipe = Boolean(top && top.kind === 'case' && top.phase === 'pattern');
        if (isCasePipe) top.inPatternPipe = true;
        pushCmd(!isCasePipe);
        i++; continue;
      }
      if (c === '&' && str[i + 1] === '&') { pushCmd(false); i += 2; continue; }
      if (c === '(') {
        if (top && top.kind === 'case' && top.phase === 'pattern') {
          pushCmd(false);
          top.inPatternParen = true;
          i++; continue;
        }
        const subPiped = nextPiped || groupPiped();
        pushCmd(false);
        pushGroup({ kind: 'paren', piped: subPiped, startIdx: cmds.length, nestedStartIdx: nested.length });
        i++; continue;
      }
      if (c === ')') {
        pushCmd(false);
        const postTop = topGroup();
        if (postTop && postTop.kind === 'case' && postTop.phase === 'pattern') {
          setCasePhase(postTop, 'body');
          i++; continue;
        }
        const frame = popGroupKind('paren');
        if (frame) pendingTailGroup = { startIdx: frame.startIdx, endIdx: cmds.length, nestedStartIdx: frame.nestedStartIdx, nestedEndIdx: nested.length };
        else unsafe = true;
        i++; continue;
      }
      pushCmd(false, c === '\n'); i++;
      if (c === '\n' && pending.length) readHeredocBodies();
      continue;
    }
    if (c === '\r' && str[i + 1] === '\n') { pushCmd(false, true); i += 2; if (pending.length) readHeredocBodies(); continue; }
    if (c === ' ' || c === '\t') { pushTok(); i++; continue; }
    if (c === '\r' || c === '\0' || UNSAFE_WS_RE.test(c)) { unsafe = true; cur += c; has = true; i++; continue; }
    if (cur.length > 0 && cur[0] !== '-' && /[A-Za-z0-9_/:=?+-]/.test(c)) {
      let j = i + 1;
      while (j < n && /[A-Za-z0-9_/:=?+-]/.test(str[j])) j++;
      cur += str.slice(i, j); has = true; i = j; continue;
    }
    if (c === '<' || c === '>') {
      if (has && !curRedir && (curQuoted || (!/^\d+$/.test(cur) && cur !== '&'))) pushTok();
      else if (curRedir && !REDIR_OP_EXACT_RE.test(cur + c)) pushTok();
      curRedir = true;
      redirTail = true;
    }
    // '{' is split-marked only if an unquoted ',' or '..' appears before the matching '}'.
    if (c === '$') { curSplit = true; curExp = true; }
    else if ('*?['.includes(c) && (cur === '' || cur[0] === '-')) curSplit = true;
    else if (c === '{') { if (!has) curRawBrace = true; braceDepth++; }
    else if (c === '}') { if (!has) curRawCloseBrace = true; if (braceDepth > 0) braceDepth--; }
    else if (braceDepth > 0 && (c === ',' || (c === '.' && str[i + 1] === '.'))) curSplit = true;
    cur += c; has = true; i++;
  }
  if (pending.length) unsafe = true; // heredoc operator with no body at all
  pushCmd();

  // Drop redirections (`> file`, `2>/dev/null`, `<<<`) so they don't pollute positional parsing. A bare operator
  // token consumes the next token (its target). Quoted '>' arguments are NOT flagged and are kept.
  // Redirection TARGETS are kept on `out.redirs` (`echo x >> .git/config` must stay visible to the config-file check).
  const cleaned = cmds.map(({ t, f, piped, inputRedir }) => {
    const out = [];
    out.redirs = [];
    let hasInRedir = Boolean(inputRedir);
    for (let k = 0; k < t.length; k++) {
      if (f[k]) {
        if (IN_REDIR_RE.test(t[k])) hasInRedir = true;
        const m = REDIR_OP_RE.exec(t[k]);
        const attached = m ? t[k].slice(m[0].length) : '';
        if (attached) out.redirs.push(attached);
        else if (m && k + 1 < t.length) { out.redirs.push(t[k + 1]); k++; }
        continue;
      }
      out.push(t[k]);
    }
    out.piped = Boolean(piped);
    out.inputRedir = hasInRedir;
    return out;
  }).filter((t) => t.length || t.redirs.length);
  return { cmds: cleaned, nested, pipedNested, unsafe };
}

module.exports = {
  UNSAFE_WS_RE,
  DYN,
  SPLIT,
  EXP,
  isSplittable,
  isExpanded,
  withShellMarks,
  decodeAnsiC,
  decodePrintfB,
  scanAnsiC,
  matchBacktick,
  isWordStart,
  readHeredocStart,
  skipHeredocBodies,
  matchBrace,
  matchParen,
  bodySubstitutions,
  parseShell,
};
