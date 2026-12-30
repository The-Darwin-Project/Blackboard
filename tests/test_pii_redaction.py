# BlackBoard/tests/test_pii_redaction.py
# @ai-rules:
# 1. [Constraint]: Tests the shared src.utils.pii_redaction module used by both
#    LiveAPIAdapter (JARVIS MemoryCorpus) and Archivist (Vertex Ranking API).
"""
Tests for shared PII/secret redaction (src/utils/pii_redaction.py).

Codereview finding: the original single-site email-only redaction left several
outbound paths and a whole external-API call site unguarded, and didn't cover
non-email secret classes (API keys, tokens, IPs) at all.
"""
from __future__ import annotations

import pytest

from src.utils.pii_redaction import redact_pii, redact_secrets_only


class TestRedactEmails:
    def test_email_redacted(self):
        assert redact_pii("contact alice@example.com") == "contact [redacted-email]"

    def test_multiple_emails_redacted(self):
        result = redact_pii("alice@example.com and bob@example.co.uk")
        assert "alice@example.com" not in result
        assert "bob@example.co.uk" not in result
        assert result.count("[redacted-email]") == 2

    def test_no_email_unchanged(self):
        text = "no emails here, just plain text"
        assert redact_pii(text) == text


class TestRedactIpv4:
    def test_ipv4_redacted(self):
        assert redact_pii("server at 10.0.0.5 failed") == "server at [redacted-ip] failed"

    def test_multiple_ips_redacted(self):
        result = redact_pii("10.0.0.5 and 192.168.1.1")
        assert "10.0.0.5" not in result
        assert "192.168.1.1" not in result


class TestRedactSecrets:
    def test_bearer_token_redacted(self):
        result = redact_pii("Authorization: Bearer abc123.def456-ghi")
        assert "abc123.def456-ghi" not in result
        assert "Bearer [redacted-token]" in result

    def test_aws_key_redacted(self):
        result = redact_pii("access key: AKIAIOSFODNN7EXAMPLE")
        assert "AKIAIOSFODNN7EXAMPLE" not in result
        assert "[redacted-aws-key]" in result

    def test_google_api_key_redacted(self):
        key = "AIza" + "x" * 35
        result = redact_pii(f"the key is {key} for this project")
        assert key not in result
        assert "[redacted-google-api-key]" in result

    def test_github_token_redacted(self):
        token = "ghp_" + "a" * 36
        result = redact_pii(f"token={token}")
        assert token not in result
        assert "[redacted-github-token]" in result

    def test_slack_token_redacted(self):
        token = "xoxb-" + "1234567890"
        result = redact_pii(f"slack token {token}")
        assert token not in result
        assert "[redacted-slack-token]" in result

    def test_jwt_redacted(self):
        jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PYE"
        result = redact_pii(f"auth header: {jwt}")
        assert jwt not in result
        assert "[redacted-jwt]" in result

    def test_generic_keyed_secret_redacted(self):
        result = redact_pii('config: api_key="sk_live_abcdefghijklmnop"')
        assert "sk_live_abcdefghijklmnop" not in result
        assert "[redacted-secret]" in result

    def test_password_field_redacted(self):
        result = redact_pii("password: SuperSecret123456")
        assert "SuperSecret123456" not in result
        assert "[redacted-secret]" in result


class TestKeyedSecretScreamingSnakeCase:
    """Codereview HIGH finding: SCREAMING_SNAKE_CASE-prefixed names (the most common
    real-world secret-naming convention) previously bypassed the keyed-secret catch-all
    because '_' and the keyword's first letter are both \\w chars, so \\b never fired."""

    def test_db_password_redacted(self):
        result = redact_pii("DB_PASSWORD=supersecret123")
        assert "supersecret123" not in result
        assert "DB_PASSWORD=[redacted-secret]" in result

    def test_aws_secret_access_key_redacted(self):
        result = redact_pii("AWS_SECRET_ACCESS_KEY=abcdefgh12345678")
        assert "abcdefgh12345678" not in result
        assert "[redacted-secret]" in result

    def test_jwt_secret_env_var_redacted(self):
        result = redact_pii("JWT_SECRET=abcdefgh12345678")
        assert "abcdefgh12345678" not in result
        assert "[redacted-secret]" in result

    def test_compound_word_not_falsely_matched(self):
        """A compound word like MYPASSWORD (letter immediately before the keyword, no
        separator) should NOT match -- avoids over-matching unrelated identifiers."""
        text = "MYPASSWORD=abcdefgh12345678"
        assert redact_pii(text) == text


class TestKeyedSecretCharsetAndSeparator:
    """Codereview MEDIUM findings: value charset excluded common password punctuation,
    and the separator was always rewritten to '=' even when the original used ':'."""

    def test_punctuation_in_value_redacted(self):
        result = redact_pii("password: my!pass123456")
        assert "my!pass123456" not in result
        assert "[redacted-secret]" in result

    def test_colon_separator_preserved_not_rewritten_to_equals(self):
        result = redact_pii("token: abcdefgh12345678")
        assert "token:[redacted-secret]" in result
        assert "token=[redacted-secret]" not in result


class TestRedactCombined:
    def test_mixed_pii_all_redacted_in_one_pass(self):
        text = "Contact alice@example.com at 10.0.0.5 with Bearer sometoken123"
        result = redact_pii(text)
        assert "alice@example.com" not in result
        assert "10.0.0.5" not in result
        assert "sometoken123" not in result

    def test_empty_and_none_safe(self):
        assert redact_pii("") == ""
        assert redact_pii(None) is None

    def test_sentinel_strings_not_corrupted(self):
        """Regression guard: redaction must never alter control-flow sentinel strings
        that don't contain '@' (e.g. LiveAPIAdapter's "No handoff notes found.")."""
        sentinel = "No handoff notes found."
        assert redact_pii(sentinel) == sentinel


class TestKeyedSecretWhitespaceSeparator:
    """Whitespace before/after ':' or '=' must not bypass the keyed-secret pattern."""

    def test_spaces_around_equals(self):
        result = redact_pii("password = secretvalue123")
        assert "secretvalue123" not in result
        assert "password=[redacted-secret]" in result

    def test_spaces_around_colon(self):
        result = redact_pii("api_key : secretvalue123")
        assert "secretvalue123" not in result
        assert "api_key:[redacted-secret]" in result

    def test_space_only_before_separator(self):
        assert "secretvalue123" not in redact_pii("token =secretvalue123")

    def test_tab_before_separator(self):
        assert "secretvalue123" not in redact_pii("secret\t= secretvalue123")

    def test_quoted_value_with_spaces_around_equals(self):
        assert "sk_live_abcdefghijklmnop" not in redact_pii('api_key = "sk_live_abcdefghijklmnop"')

    def test_no_separator_unchanged(self):
        text = "the password is rotated weekly"
        assert redact_pii(text) == text


class TestRedactUrlCredentials:
    def test_basic_auth_password_redacted_host_preserved(self):
        result = redact_pii("clone https://deploy:hunter2pass@git.example.com/org/repo.git")
        assert "hunter2pass" not in result
        assert "deploy" not in result
        assert result == "clone https://[REDACTED]@git.example.com/org/repo.git"

    def test_scheme_variants(self):
        for scheme in ("postgres", "redis", "amqp"):
            result = redact_pii(f"{scheme}://user:p4ssw0rd@db.internal:5432/x")
            assert "p4ssw0rd" not in result
            assert f"{scheme}://[REDACTED]@db.internal:5432/x" in result

    def test_password_containing_at_sign_fully_redacted(self):
        result = redact_pii("https://user:p@ss@host.example.com/path")
        assert "p@ss" not in result and "ss@host" not in result
        assert "https://[REDACTED]@host.example.com/path" in result

    def test_url_without_credentials_unchanged(self):
        text = "see https://example.com:8443/path?x=1 for details"
        assert redact_pii(text) == text

    def test_port_is_not_mistaken_for_credentials(self):
        text = "connect to http://host:8080/a and mail later"
        assert redact_pii(text) == text

    def test_password_containing_slash_fully_redacted(self):
        result = redact_pii("https://user:pa/ss@host.example.com/path")
        assert "pa/ss" not in result
        assert result == "https://[REDACTED]@host.example.com/path"

    def test_username_containing_at_sign_fully_redacted(self):
        result = redact_pii("https://alice@corp.com:S3cretPw@git.example.com/repo")
        assert "S3cretPw" not in result
        assert "alice@corp.com" not in result
        assert result == "https://[REDACTED]@git.example.com/repo"

    def test_url_path_containing_at_sign_not_falsely_redacted(self):
        for url in (
            "https://example.com/foo/bar@baz",
            "https://example.com/foo@bar",
            "https://localhost:8080/@scope/pkg",
            "https://example.com:8080/foo@baz",
        ):
            assert redact_pii(url) == url

    def test_token_only_url_credentials_redacted(self):
        result = redact_pii("https://glpat-abcdef12345678@gitlab.com/api/v4")
        assert "glpat-abcdef12345678" not in result
        assert result == "https://[REDACTED]@gitlab.com/api/v4"


class TestRedactPemPrivateKeys:
    BODY = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7\nabcdEFGHijklMNOPqrstUVWX0123456789+/=="

    def test_full_block_redacted(self):
        text = f"key:\n-----BEGIN PRIVATE KEY-----\n{self.BODY}\n-----END PRIVATE KEY-----\nafter"
        result = redact_pii(text)
        assert "MIIEvQIBADANBg" not in result and "abcdEFGH" not in result
        assert result == "key:\n[REDACTED_PRIVATE_KEY]\nafter"

    def test_typed_headers(self):
        for kind in ("RSA PRIVATE KEY", "EC PRIVATE KEY", "OPENSSH PRIVATE KEY", "ENCRYPTED PRIVATE KEY"):
            text = f"-----BEGIN {kind}-----\n{self.BODY}\n-----END {kind}-----"
            assert redact_pii(text) == "[REDACTED_PRIVATE_KEY]"

    def test_unclosed_block_redacted_to_end_of_string(self):
        text = f"leading note\n-----BEGIN RSA PRIVATE KEY-----\n{self.BODY}"
        result = redact_pii(text)
        assert "MIIEvQIBADANBg" not in result and "abcdEFGH" not in result
        assert result == "leading note\n[REDACTED_PRIVATE_KEY]"

    def test_header_only_redacted(self):
        result = redact_pii("-----BEGIN PRIVATE KEY-----")
        assert "BEGIN" not in result
        assert "[REDACTED_PRIVATE_KEY]" in result

    def test_public_key_block_not_redacted(self):
        text = "-----BEGIN PUBLIC KEY-----\nMFkwEwYHKoZIzj0C\n-----END PUBLIC KEY-----"
        assert redact_pii(text) == text

    def test_multiple_blocks(self):
        block = f"-----BEGIN PRIVATE KEY-----\n{self.BODY}\n-----END PRIVATE KEY-----"
        result = redact_pii(f"{block}\nmid\n{block}")
        assert result == "[REDACTED_PRIVATE_KEY]\nmid\n[REDACTED_PRIVATE_KEY]"



class TestRedactionIsNotQuadratic:
    """L9: redact_pii runs synchronously on the asyncio loop; unbounded quantifiers made it O(n^2)."""

    @pytest.mark.parametrize(
        "payload",
        ["a" * 60_000, "://x" * 15_000, "a.b" * 20_000, "@" * 60_000, "user:" + "p" * 60_000, "eyJaaaaa-" * 12_000, 
         "Bearer " + "a$" * 25_000, "ghp_" + "a-" * 25_000, 'token="' + "a" * 50_000, 'token' + ' ' * 100_000, 'token"' + ' ' * 100_000],
        ids=["alnum-run", "repeated-scheme", "dotted", "at-signs", "long-password", "long-jwt-quad", 
             "long-bearer", "long-ghp", "long-token-quote", "long-token-space", "long-token-quote-space"],
    )
    def test_adversarial_input_completes_quickly(self, payload):
        import time

        started = time.monotonic()
        redact_pii(payload)
        assert time.monotonic() - started < 0.5

    def test_bounded_quantifiers_still_redact_realistic_values(self):
        assert redact_pii("mail alice.smith+tag@mail.example.co.uk now") == "mail [redacted-email] now"
        assert "[REDACTED]" in redact_pii("https://user:s3cretpass@host.example.com/path")

    @pytest.mark.parametrize(
        "payload",
        [
            "eyJ" + "a" * 100_000,
            "Bearer " + "a" * 100_000,
            "token=" + "a" * 100_000,
        ],
        ids=["long-jwt-prefix", "long-bearer-prefix", "long-token-prefix"],
    )
    def test_adversarial_token_inputs_complete_quickly(self, payload):
        import time
        t0 = time.perf_counter()
        redact_pii(payload)
        dt = time.perf_counter() - t0
        assert dt < 0.5, f"redact_pii took {dt:.4f}s on {len(payload)} chars, expected < 0.5s"

    @pytest.mark.parametrize("repeats", [4_000, 15_000], ids=["108KB-pem-begin", "405KB-pem-begin"])
    def test_repeated_unclosed_pem_begin_is_linear_and_fast(self, repeats):
        """H1: Repeated unclosed BEGIN PRIVATE KEY markers must be strictly O(n) (<0.2s),
        never quadratic, through both redact_pii() and sanitize_untrusted_block()."""
        import time
        from src.utils.prompt_sanitize import sanitize_untrusted_block

        payload = "-----BEGIN PRIVATE KEY-----" * repeats

        t0 = time.perf_counter()
        out = redact_pii(payload)
        dt = time.perf_counter() - t0
        assert dt < 0.2, f"redact_pii took {dt:.4f}s on {len(payload)} chars"
        assert out == "[REDACTED_PRIVATE_KEY]"

        t1 = time.perf_counter()
        out_block = sanitize_untrusted_block(payload, max_len=100_000)
        dt_block = time.perf_counter() - t1
        assert dt_block < 0.2, f"sanitize_untrusted_block took {dt_block:.4f}s on {len(payload)} chars"
        assert out_block == "[REDACTED_PRIVATE_KEY]"


    def test_long_secret_redaction_zero_leakage(self):
        # JWT segment limits
        for size in [2049, 3500]:
            jwt = "eyJhbGciOiJIUzI1NiJ9." + "a" * size + ".sig12345"
            res_pii = redact_pii(f"jwt={jwt}")
            res_sec = redact_secrets_only(f"jwt={jwt}")
            assert jwt not in res_pii
            assert jwt not in res_sec
            assert "aaaaa" not in res_pii
            assert "aaaaa" not in res_sec

        for token_prefix in ["ghp_", "xoxb-", "Bearer "]:
            token = token_prefix + "a" * 3000
            res_pii = redact_pii(f"val={token}")
            res_sec = redact_secrets_only(f"val={token}")
            assert "aaaaa" not in res_pii
            assert "aaaaa" not in res_sec

        for payload in ['api_key = "' + "b"*4000 + '"', "secret: '" + "c"*4000 + "'", "token=" + "d"*4000]:
            res_pii = redact_pii(payload)
            res_sec = redact_secrets_only(payload)
            assert "bbbbb" not in res_pii and "bbbbb" not in res_sec
            assert "ccccc" not in res_pii and "ccccc" not in res_sec
            assert "ddddd" not in res_pii and "ddddd" not in res_sec

class TestRedactPassOrder:
    def test_email_redacted_before_tokens(self):
        assert redact_pii("token=alice@example.com") == "token=[redacted-email]"

    def test_redact_secrets_only_preserves_email_and_ip(self):
        assert redact_secrets_only("user alice@example.com ip 10.0.0.1 token=secret123") == "user alice@example.com ip 10.0.0.1 token=[redacted-secret]"

def test_l4_slack_token_boundary():
    from src.utils.pii_redaction import redact_pii, redact_secrets_only
    assert redact_pii("-xoxb-1234567890-abcdef_") == "-[redacted-slack-token]_"
    assert redact_secrets_only("-xoxb-1234567890-abcdef_") == "-[redacted-slack-token]_"

def test_m5_bare_tokens_and_json_quoted():
    from src.utils.pii_redaction import redact_pii, redact_secrets_only
    tokens = [
        ("glpat-abcdef12345678901234", "[redacted-gitlab-token]"),
        ("sk-ant-api03-abcdef1234567890", "[redacted-anthropic-key]"),
        ("sk_live_abcdefghijklmnop", "[redacted-stripe-key]"),
        ("sk-proj-abcdefghijklmnop1234", "[redacted-openai-key]"),
    ]
    for token, redacted in tokens:
        assert redact_pii(token) == redacted
        assert redact_secrets_only(token) == redacted
        
    json_sec = '{"api_key": "mysecretjsonkey99"}'
    redacted_json = '{"api_key": "[redacted-secret]"}'
    assert redact_pii(json_sec) == redacted_json
    assert redact_secrets_only(json_sec) == redacted_json

class TestRedactAdditionalSecretFormats:
    def test_basic_auth_preserves_english_prose_and_redacts_valid_creds(self):
        from src.utils.pii_redaction import redact_secrets_only, redact_pii
        import base64
        
        prose_list = ["Basic configuration", "Basic authentication", "Basic Authentication", "Basic installation", "Basic documentation"]
        for p in prose_list:
            assert redact_secrets_only(p) == p
            assert redact_pii(p) == p
            
        res1 = redact_secrets_only("Authorization: Basic dXNlcjpwYXNzMTIzNDU2")
        assert res1 == "Authorization: Basic [redacted-token]"
        
        res2 = redact_secrets_only("Basic YWRtaW46c2VjcmV0")
        assert res2 == "Basic [redacted-token]"

        # N1: Truncated basic creds (len % 4 == 1)
        res_trunc = redact_secrets_only("Basic YWRtaW46c3VwZXJzZWNyZXRwYXNzd")
        assert res_trunc == "Basic [redacted-token]"

        # N1: Latin-1 base64 creds
        b64_latin1 = base64.b64encode(b"user:\xe9").decode()
        res_latin1 = redact_secrets_only(f"Basic {b64_latin1}")
        assert res_latin1 == "Basic [redacted-token]"

        # N1: Control/tab-containing base64 creds
        b64_tab = base64.b64encode(b"user:\tpass").decode()
        res_tab = redact_secrets_only(f"Basic {b64_tab}")
        assert res_tab == "Basic [redacted-token]"

        # N1: Colon-less opaque Basic token
        res_opaque = redact_secrets_only("Basic YWJjZGVmZ2hpamtsbW5vcA==")
        assert res_opaque == "Basic [redacted-token]"

    def test_redact_secrets_only_for_env_vars_and_keys(self):
        from src.utils.pii_redaction import redact_secrets_only
        res1 = redact_secrets_only("SECRET_KEY=supersecretkey1234")
        assert "supersecretkey1234" not in res1
        assert "[redacted-secret]" in res1
        
        res2 = redact_secrets_only("private_key=supersecretkey1234")
        assert "supersecretkey1234" not in res2
        assert "[redacted-secret]" in res2

    def test_redact_basic_auth_in_headers(self):
        from src.utils.pii_redaction import redact_secrets_only
        res = redact_secrets_only("Authorization: Basic dXNlcjpwYXNzMTIzNDU2")
        assert "dXNlcjpwYXNzMTIzNDU2" not in res
        assert "[redacted-token]" in res

    def test_redact_secrets_only_openai_keys_but_not_slugs(self):
        from src.utils.pii_redaction import redact_secrets_only
        res1 = redact_secrets_only("model=sk-learn-feature-extraction-v2")
        assert "sk-learn-feature-extraction-v2" in res1
        
        res2 = redact_secrets_only("sk-proj-abcdefghijklmnop1234")
        assert "[redacted-openai-key]" in res2
        assert "abcdefghijklmnop1234" not in res2

        res3 = redact_secrets_only("sk-AbCdEfGhIjKlMnOpQrSt1234")
        assert "[redacted-openai-key]" in res3
        assert "sk-AbCdEfGhIjKlMnOpQrSt1234" not in res3

    def test_unclosed_pgp_private_key(self):
        from src.utils.pii_redaction import redact_secrets_only
        res = redact_secrets_only("-----BEGIN PGP PRIVATE KEY BLOCK-----\nabc123\n-----END PGP PRIVATE KEY BLOCK-----")
        assert "abc123" not in res
        assert "[REDACTED_PRIVATE_KEY]" in res

    def test_linear_time_benchmark(self):
        from src.utils.pii_redaction import redact_secrets_only
        import time
        payload = ("-----BEGIN PGP PRIVATE KEY BLOCK-----abc\n" * 2000) + ("SECRET_KEY=" + " " * 100_000) + ("Basic " + "A" * 100_000) + ("sk-learn-" + "a-" * 50_000)
        t0 = time.perf_counter()
        redact_secrets_only(payload)
        dt = time.perf_counter() - t0
        assert dt < 0.5

    def test_extended_token_prefixes_quoted_bearer_and_markdown_bold(self):
        from src.utils.pii_redaction import redact_secrets_only

        cases = [
            ("github_pat" + "_11ABCDEFG0123456789_abcdefghijklmnop", "[redacted-github-token]"),
            ("github_pat" + "_" + ("a" * 300), "[redacted-github-token]"),
            ("glrt" + "-abc123DEF456_7890=", "[redacted-gitlab-token]"),
            ("glrt" + "-" + ("b" * 300), "[redacted-gitlab-token]"),
            ("gldt" + "-abc123DEF456_7890=", "[redacted-gitlab-token]"),
            ("glot" + "-abc123DEF456_7890=", "[redacted-gitlab-token]"),
            ("glpat" + "-abcdef12345678901234=", "[redacted-gitlab-token]"),
            ("ATATT3x" + "FfGF0123456789abcdefABCDEF_01234", "[redacted-atlassian-token]"),
            ("ATATT3x" + ("c" * 300), "[redacted-atlassian-token]"),
            ("ATATT3x" + "FfGF0123:abc+def/0123456789.xy=", "[redacted-atlassian-token]"),
            ('Authorization: Bearer "supersecretquotedtoken99"', "Authorization: Bearer [redacted-token]"),
            ("Authorization: Bearer 'singlequotedtoken99'", "Authorization: Bearer [redacted-token]"),
            ('Authorization: Basic "dXNlcjpwYXNzMTIzNDU2"', "Authorization: Basic [redacted-token]"),
            ("Bearer `backtickedtoken99`", "Bearer [redacted-token]"),
            ("- **Token:** `backticked_secret_99`", "- **Token:** [redacted-secret]"),
            ("`password`: `backticked_pw_99`", "`password`: `[redacted-secret]`"),
            ('{"clientSecret": "my_client_secret_99"}', '{"clientSecret": "[redacted-secret]"}'),
            ('{"accessToken": "my_access_token_99"}', '{"accessToken": "[redacted-secret]"}'),
            ("- **Secret:** actual_secret_value123", "- **Secret:** [redacted-secret]"),
        ]
        for raw, expected in cases:
            assert redact_secrets_only(raw) == expected, f"Failed for {raw!r}"

        assert redact_secrets_only("Bearer\nsupersecrettoken99") == "Bearer [redacted-token]"
        assert redact_secrets_only('Bearer\n"key": 1') == 'Bearer\n"key": 1'
        assert redact_secrets_only("secret: correct-horse-battery-staple") == "secret:[redacted-secret]"
        assert redact_secrets_only("- **Secret:** correct-horse-battery-staple") == "- **Secret:** [redacted-secret]"
        assert redact_secrets_only("secretName: app-auth") == "secretName: app-auth"
        assert redact_secrets_only("secretKeyRef: app-auth") == "secretKeyRef: app-auth"
        assert redact_secrets_only("token count is 5") == "token count is 5"

    def test_repeated_unclosed_begin_is_linear_and_redacts(self):
        import time

        from src.utils.pii_redaction import redact_secrets_only

        payload = "-----BEGIN PRIVATE KEY-----" * 5_000
        t0 = time.perf_counter()
        out = redact_secrets_only(payload)
        dt = time.perf_counter() - t0
        assert out == "[REDACTED_PRIVATE_KEY]"
        assert dt < 0.25, f"redact_secrets_only took {dt:.3f}s on repeated unclosed BEGIN"

    def test_bot_fix_k8s_exemption_punctuation_openshift_gitlab_and_marker_preservation(self):
        from src.utils.pii_redaction import redact_secrets_only

        redacted_cases = [
            ("secret: 550e8400-e29b-41d4-a716-446655440000", "secret:[redacted-secret]"),
            ("client_secret: 550e8400-e29b-41d4-a716-446655440000", "client_secret:[redacted-secret]"),
            ("db-secret: my-prod-pass-1234", "db-secret:[redacted-secret]"),
            ("secret: dead-beef-cafe-babe", "secret:[redacted-secret]"),
            ("password: abc)def?123", "password:[redacted-secret]"),
            ('"password": "p(a)s[s]?123"', '"password": "[redacted-secret]"'),
            ("sha256" + "~" + ("A" * 43), "[redacted-openshift-token]"),
            ("glcbt" + "-abc123DEF456_7890=", "[redacted-gitlab-token]"),
            ("glptt" + "-abc123DEF456_7890=", "[redacted-gitlab-token]"),
            ("gloas" + "-abc123DEF456_7890=", "[redacted-gitlab-token]"),
            ("client-key-data: LS0tLS1CRUdJTiBSU0EgUFJJVkFURSBLRVktLS0tLQ==", "client-key-data:[redacted-secret]"),
        ]
        for raw, expected in redacted_cases:
            assert redact_secrets_only(raw) == expected, f"Failed for {raw!r}"

        assert redact_secrets_only("secret: correct-horse-battery-staple") == "secret:[redacted-secret]"
        assert redact_secrets_only("- **Secret:** correct-horse-battery-staple") == "- **Secret:** [redacted-secret]"
        assert redact_secrets_only("secretName: app-auth") == "secretName: app-auth"
        assert redact_secrets_only("secretKeyRef: app-auth") == "secretKeyRef: app-auth"
        assert redact_secrets_only("token=[redacted-github-token]") == "token=[redacted-github-token]"
        assert redact_secrets_only("token=[redacted-email]") == "token=[redacted-email]"

    @pytest.mark.parametrize(
        "payload",
        [
            "secret={password=myrealsecret123}",
            "secret=(password=myrealsecret123)",
            "secret=[password=myrealsecret123]",
            'secret={"password":"myrealsecret123"}',
            "secret: [token:myrealsecret123]",
            "authorization=outer(token=myrealsecret123)",
        ],
    )
    def test_f2_nested_key_value_secrets_redacted(self, payload):
        assert "myrealsecret123" not in redact_secrets_only(payload)
        assert "myrealsecret123" not in redact_pii(payload)

    def test_f2_password_with_inner_parens_still_redacted(self):
        assert redact_secrets_only("password: abc(def)123") == "password:[redacted-secret]"
        assert redact_pii("password: abc(def)123") == "password:[redacted-secret]"

    def test_f1_quoted_key_after_bearer_or_basic_not_consumed_as_token(self):
        assert redact_secrets_only('Bearer\n"password": "myrealsecret123"') == 'Bearer\n"password": "[redacted-secret]"'
        assert redact_secrets_only('Basic "password": "myrealsecret123"') == 'Basic "password": "[redacted-secret]"'
        assert redact_secrets_only('Bearer "secret_key"="myrealsecret123"') == 'Bearer "secret_key"="[redacted-secret]"'
        assert redact_secrets_only('Authorization: Bearer "supersecretquotedtoken99"') == "Authorization: Bearer [redacted-token]"

    def test_f10_container_delimited_unquoted_values_not_consumed(self):
        assert redact_secrets_only("clientSecret: {abcdefghij}") == "clientSecret: {abcdefghij}"
        assert redact_secrets_only("clientSecret: (abcdefghij)") == "clientSecret: (abcdefghij)"
