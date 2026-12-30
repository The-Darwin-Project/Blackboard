# BlackBoard/src/utils/pii_redaction.py
# @ai-rules:
# 1. [Constraint]: No project imports here -- this module must be importable from both
#    src/agents/ and src/adapters/ without creating a cross-layer dependency in either direction.
# 2. [Constraint]: NOT exhaustive. Covers emails, IPv4 addresses, JWTs, and named-prefix secrets
#    (Bearer tokens, AWS/GitHub/GitLab/Slack/Google/Atlassian/Anthropic/Stripe/OpenAI API-key formats, generic key=value/key: value pairs
#    for api_key/secret/password/token/camelCase fields with optional whitespace, bold markdown, or quote/backtick delimiters around the ':'/'=',
#    URL and Basic auth credentials, and PEM/PGP PRIVATE KEY BLOCKs (an unclosed BEGIN header
#    redacts to end of string), matched via negative lookbehind so
#    SCREAMING_SNAKE_CASE names like DB_PASSWORD= are caught, not just space/start-prefixed
#    ones) -- categories with distinctive patterns and low false-positive rates. Value charset
#    intentionally excludes whitespace (unbounded on the right with no terminator otherwise) but
#    includes common password punctuation. Does NOT cover unrecognized/unnamed high-entropy
#    strings or free-text PII (names, addresses, space-containing secret values). Full
#    arbitrary-secret detection is a separately-scoped effort. Both redact_pii and redact_secrets_only are provided.
# 3. [Pattern]: Consolidated from two independent fixes for the same codereview HIGH finding on
#    PR #151 -- this repo's own Darwin agent (darwin-agent@darwin-project.io) autonomously pushed
#    a fix to live_api_adapter.py in parallel with a manually-driven session fix that additionally
#    extracted the utility to this shared module (so Archivist's Ranking API calls get the same
#    coverage). Merged: shared-module placement (manual fix) + fuller pattern set (Darwin's fix).
# 4. [Security]: _EMAIL_RE, _URL_CREDENTIALS_RE, and _redact_pem_private_keys are bounded / strictly O(n)
#    so redact_pii is linear on adversarial input (it runs synchronously on the asyncio loop). Do NOT
#    relax them back to unbounded `+` or `[\s\S]*?` regexes.
"""Shared PII/secret redaction for text eligible for durable external storage.

Used by:
- LiveAPIAdapter (JARVIS): text sent into a Live API session with store_context=True
  persists for the WHOLE session, not just one turn.
- handlers_integration.py: outbound Jira comments and file attachments redact secrets
  via redact_secrets_only() before calling Jira REST APIs.

Archivist Ranking API redaction is a separate restore (not wired on this branch).
"""
from __future__ import annotations

import re

# Quantifiers are BOUNDED (RFC 5321: local part <= 64, domain <= 255). Unbounded `+` made a long
# alphanumeric run with no '@' (e.g. a base64 blob) cost O(n^2): 4s at 30k chars, 16s at 60k.
_EMAIL_RE = re.compile(r"[\w.+-]{1,64}@[\w-]{1,255}\.[\w.-]{1,255}")
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_JWT_RE = re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{5,}+\.[A-Za-z0-9_-]{5,}+\.[A-Za-z0-9_-]{5,}+(?![A-Za-z0-9_-])")
_AWS_ACCESS_KEY_RE = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
_GOOGLE_API_KEY_RE = re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")
_GITHUB_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])gh[pousr]_[A-Za-z0-9]{36,}+(?![A-Za-z0-9_])")
_GITHUB_FINE_GRAINED_RE = re.compile(r"(?<![A-Za-z0-9_])github_pat_[A-Za-z0-9_]{20,}+(?![A-Za-z0-9_])")
_SLACK_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])xox[baprs]-[A-Za-z0-9-]{10,}+(?![A-Za-z0-9-])")
_GITLAB_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_-])glpat-[A-Za-z0-9_\-=]{14,}+(?![A-Za-z0-9_\-=])")
_GITLAB_EXTRA_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_-])gl(?:[rdo]t|cbt|ptt|oas)-[A-Za-z0-9_\-=]{8,}+(?![A-Za-z0-9_\-=])")
_ATLASSIAN_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_-])ATATT3x[A-Za-z0-9_\-=:+/.]{16,}+(?![A-Za-z0-9_\-=:+/.])")
_OPENSHIFT_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_-])sha256~[A-Za-z0-9_-]{32,}+(?![A-Za-z0-9_-])")
_ANTHROPIC_KEY_RE = re.compile(r"(?<![A-Za-z0-9_-])sk-ant-[A-Za-z0-9_-]{16,}+(?![A-Za-z0-9_-])")
_STRIPE_KEY_RE = re.compile(r"(?<![A-Za-z0-9_-])sk_(?:live|test)_[A-Za-z0-9]{16,}+(?![A-Za-z0-9_-])")
_OPENAI_KEY_RE = re.compile(r"(?<![A-Za-z0-9_-])sk-(?:(?:proj|svcacct|admin|None)-[A-Za-z0-9_-]{16,}+|[A-Za-z0-9]{20,}+)(?![A-Za-z0-9_-])")
_BEARER_TOKEN_RE = re.compile(
    r"\bBearer\s++(?:\"[A-Za-z0-9\-._~+/!@#$%^&*=]{8,}+\"(?![ \t]*[:=])|'[A-Za-z0-9\-._~+/!@#$%^&*=]{8,}+'(?![ \t]*[:=])|`[A-Za-z0-9\-._~+/!@#$%^&*=]{8,}+`(?![ \t]*[:=])|[A-Za-z0-9\-._~+/!@#$%^&*]{8,}+=*+)",
    re.IGNORECASE,
)
_BASIC_AUTH_RE = re.compile(
    r"\bBasic[ \t]++(?:\"([A-Za-z0-9+/]{8,}={0,2})\"(?![ \t]*[:=])|'([A-Za-z0-9+/]{8,}={0,2})'(?![ \t]*[:=])|`([A-Za-z0-9+/]{8,}={0,2})`(?![ \t]*[:=])|([A-Za-z0-9+/]{8,}={0,2})(?![A-Za-z0-9+/=]))",
    re.IGNORECASE,
)
_BASIC_PROSE_RE = re.compile(r"[A-Za-z][a-z]{7,}")
# Catch-all for "key=value"/"key: value" secrets (api_key, token, secret, password, ...).
# Codereview finding: `\b` before the keyword failed on SCREAMING_SNAKE_CASE names
# (DB_PASSWORD=, AWS_SECRET_ACCESS_KEY=) because '_' and the keyword's first letter are
# both \w chars, so \b never fires at that boundary. A negative lookbehind for
# alnum-only (letting '_', string-start, and punctuation all count as separators)
# fixes the common real-world naming convention without over-matching compound words
# like "MYPASSWORD" (still requires a non-alnum/underscore boundary immediately before).
# Value charset widened (space excluded -- unbounded on the right with no terminator --
# but common password punctuation included) per codereview finding on charset coverage.
# Narrow `main`-parity pass runs before the widened `_KEYED_SECRET_RE` pass so
# widened punctuation (e.g. parens/brackets) cannot swallow nested `key=` assignments.
_KEYED_SECRET_MAIN_RE = re.compile(
    r"(?<![A-Za-z0-9])(api[_-]?key|access[_-]?key|secret[_-]?key|private[_-]?key|secret|password|passwd|token|authorization)"
    r"([\"']?)([ \t]*+[:=][ \t]*+)"
    r"(?:\"([A-Za-z0-9\-._~+/!@#$%^&*=]{8,}+)\"|'([A-Za-z0-9\-._~+/!@#$%^&*=]{8,}+)'|(?!\[redacted-|\[REDACTED)([A-Za-z0-9\-._~+/!@#$%^&*]{8,}+=*+))",
    re.IGNORECASE,
)
_KEYED_SECRET_RE = re.compile(
    r"(?<![A-Za-z0-9])(api[ _-]?key|access[_-]?key|secret[_-]?key|private[_-]?key|client[_-]key[_-]data"
    r"|(?:client|access|auth|refresh|session|db|api)(?:Secret|Token|Password|Key)"
    r"|secret|password|passwd|token|authorization)"
    r"([\"'`]?)([ \t]*+(?:\*{1,2})?[:=](?:\*{1,2})?[ \t]*+)"
    r"(?:\"([^\s\"'`]{8,}+)\"|'([^\s\"'`]{8,}+)'|`([^\s\"'`]{8,}+)`|(?!\[redacted-|\[REDACTED)([A-Za-z0-9\-._~+/!@#$%^&*?)][A-Za-z0-9\-._~+/!@#$%^&*?()]{7,}+=*+))",
    re.IGNORECASE,
)
# URL basic-auth credentials (scheme://user:password@host). The whole userinfo is dropped
# (the user part can itself be a token, e.g. https://ghp_xxx:x-oauth-basic@github.com).
# Anchors on the last '@' before the host authority boundary, supporting usernames
# containing '@' (e.g. email identities) and passwords containing unencoded '/' or '@',
# while avoiding URL paths containing '@' (e.g. npm scopes or branch names).
# Userinfo quantifiers are bounded (1024): the unbounded form rescanned to end-of-string from every
# "://" and cost O(n^2) on repeated "://" input (7s at 60k chars).
_URL_CREDENTIALS_RE = re.compile(
    r"://(?:[^/\s?#]{1,1024}|[^/:\s?#]{1,1024}:(?![0-9]+(?:/|$))[^\s?#]{1,1024})"
    r"@(?=[a-zA-Z0-9_.-]+(?::[0-9]+)?(?:[^a-zA-Z0-9_.:-]|$))"
)
# PEM private key blocks. Strictly O(n) linear scanner: a regex like `BEGIN...[\s\S]*?END...` is O(n^2)
# when repeated BEGIN markers appear without an END marker (5.7s at 100k, ~90s at 400k on the asyncio loop).
# Unclosed BEGIN headers (e.g. tail-truncated text) redact through EOF since the following body is the secret.
_PEM_BEGIN_RE = re.compile(r"-----BEGIN (?:[A-Z0-9 ]{0,64} )?PRIVATE KEY(?: BLOCK)?-----")
_PEM_END_RE = re.compile(r"-----END (?:[A-Z0-9 ]{0,64} )?PRIVATE KEY(?: BLOCK)?-----")


def _redact_pem_private_keys(text: str) -> str:
    """Redact closed and unclosed PEM private key blocks in strictly O(n) linear time."""
    if "PRIVATE KEY" not in text:
        return text
    out: list[str] = []
    pos = 0
    while True:
        m_begin = _PEM_BEGIN_RE.search(text, pos)
        if m_begin is None:
            out.append(text[pos:])
            break
        out.append(text[pos:m_begin.start()])
        out.append("[REDACTED_PRIVATE_KEY]")
        m_end = _PEM_END_RE.search(text, m_begin.end())
        if m_end is None:
            break
        pos = m_end.end()
    return "".join(out)


def _redact_token_secrets(text: str) -> str:
    text = _JWT_RE.sub("[redacted-jwt]", text)
    text = _AWS_ACCESS_KEY_RE.sub("[redacted-aws-key]", text)
    text = _GOOGLE_API_KEY_RE.sub("[redacted-google-api-key]", text)
    text = _GITHUB_TOKEN_RE.sub("[redacted-github-token]", text)
    text = _GITHUB_FINE_GRAINED_RE.sub("[redacted-github-token]", text)
    text = _SLACK_TOKEN_RE.sub("[redacted-slack-token]", text)
    text = _BEARER_TOKEN_RE.sub("Bearer [redacted-token]", text)
    def _basic_auth_repl(m):
        val = m.group(1) or m.group(2) or m.group(3) or m.group(4) or ""
        if _BASIC_PROSE_RE.fullmatch(val):
            return m.group(0)
        return "Basic [redacted-token]"

    text = _BASIC_AUTH_RE.sub(_basic_auth_repl, text)

    # Preserve the original separator (':' or '=') instead of always rewriting to '='.
    def keyed_repl(m):
        key = m.group(1)
        kq = m.group(2)
        sep = m.group(3)
        if kq:
            return f"{key}{kq}{sep}{kq}[redacted-secret]{kq}"
        if "*" in sep:
            return f"{key}{sep}[redacted-secret]"
        return f"{key}{sep.strip()}[redacted-secret]"

    text = _KEYED_SECRET_MAIN_RE.sub(keyed_repl, text)
    text = _KEYED_SECRET_RE.sub(keyed_repl, text)

    text = _GITLAB_TOKEN_RE.sub("[redacted-gitlab-token]", text)
    text = _GITLAB_EXTRA_TOKEN_RE.sub("[redacted-gitlab-token]", text)
    text = _ATLASSIAN_TOKEN_RE.sub("[redacted-atlassian-token]", text)
    text = _OPENSHIFT_TOKEN_RE.sub("[redacted-openshift-token]", text)
    text = _ANTHROPIC_KEY_RE.sub("[redacted-anthropic-key]", text)
    text = _STRIPE_KEY_RE.sub("[redacted-stripe-key]", text)
    text = _OPENAI_KEY_RE.sub("[redacted-openai-key]", text)
    return text


def redact_secrets_only(text: str) -> str:
    """Strip PEM keys, URL credentials, JWTs, and named-prefix/keyed secrets while preserving IPv4s and emails."""
    if not text:
        return text
    # PEM and URL credentials run before email matching so userinfo@host isn't partially obscured.
    text = _redact_pem_private_keys(text)
    text = _URL_CREDENTIALS_RE.sub("://[REDACTED]@", text)
    return _redact_token_secrets(text)


def redact_pii(text: str) -> str:
    """Strip email addresses, IPv4 addresses, JWTs, and common named-prefix/keyed secret
    patterns before text becomes eligible for durable external storage. See module
    docstring and shebang for exhaustiveness caveats.
    """
    if not text:
        return text
    text = _redact_pem_private_keys(text)
    text = _URL_CREDENTIALS_RE.sub("://[REDACTED]@", text)
    text = _EMAIL_RE.sub("[redacted-email]", text)
    text = _redact_token_secrets(text)
    text = _IPV4_RE.sub("[redacted-ip]", text)
    return text
