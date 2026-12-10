# Blackboard/tests/test_attachments.py
# @ai-rules:
# 1. [Constraint]: 4-layer ATDD executable specification for Step 1 (T-4, T-5 unit contracts).
# 2. [Pattern]: Layer 1 (Domain Intent) -> Layer 2 (DSL) -> Layer 3 (Fixture/Protocol Driver) -> Layer 4 (SUT).
"""Executable specification for attachment models, validation, secret-only scrubbing, and prompt fences."""
from __future__ import annotations

import base64
import copy
from typing import Any

import pytest
from unittest.mock import patch, AsyncMock



# =============================================================================
# Layer 3: Fixture & Protocol Driver
# =============================================================================


class AttachmentFixtureDriver:
    """Layer 3 driver constructing valid, oversized, forged, and hostile attachment payloads."""

    PNG_HEADER = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    JPEG_HEADER = b"\xff\xd8\xff\xe0" + b"\x00" * 16
    GIF_HEADER = b"GIF89a" + b"\x00" * 16
    WEBP_HEADER = b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 12
    PDF_HEADER = b"%PDF-1.7\n%payload\n"

    @classmethod
    def make_data_url(cls, mime: str, raw_bytes: bytes) -> str:
        encoded = base64.b64encode(raw_bytes).decode("ascii")
        return f"data:{mime};base64,{encoded}"

    @classmethod
    def png_data_url(cls, extra_bytes: bytes = b"") -> str:
        return cls.make_data_url("image/png", cls.PNG_HEADER + extra_bytes)

    @classmethod
    def jpeg_data_url(cls) -> str:
        return cls.make_data_url("image/jpeg", cls.JPEG_HEADER)

    @classmethod
    def gif_data_url(cls) -> str:
        return cls.make_data_url("image/gif", cls.GIF_HEADER)

    @classmethod
    def webp_data_url(cls) -> str:
        return cls.make_data_url("image/webp", cls.WEBP_HEADER)

    @classmethod
    def pdf_data_url(cls, extra_bytes: bytes = b"") -> str:
        return cls.make_data_url("application/pdf", cls.PDF_HEADER + extra_bytes)

    @classmethod
    def make_attachment(
        cls,
        *,
        name: str,
        mime_type: str,
        kind: str,
        size_bytes: int | None = None,
        data_url: str | None = None,
        text_content: str | None = None,
    ):
        from src.models import TurnAttachment

        if size_bytes is None:
            if text_content is not None:
                size_bytes = len(text_content.encode("utf-8"))
            elif data_url is not None:
                size_bytes = len(data_url)
            else:
                size_bytes = 0
        return TurnAttachment(
            name=name,
            mime_type=mime_type,
            kind=kind,
            size_bytes=size_bytes,
            data_url=data_url,
            text_content=text_content,
        )


# =============================================================================
# Layer 2: Domain DSL
# =============================================================================


class AttachmentContractDSL:
    """Layer 2 Domain DSL mediating attachment validation, scrubbing, and sanitization."""

    def validate_submission(self, attachments: list[Any] | None, *, legacy_image: str | None = None):
        from src.utils.attachments import validate_turn_attachments

        return validate_turn_attachments(attachments, legacy_image=legacy_image)

    def validate_legacy_image(self, image: str | None) -> str | None:
        from src.routes.approval_decision_helpers import validate_image_attachment

        return validate_image_attachment(image)

    def scrub_secrets_for_logs(self, text: str | None) -> str | None:
        from src.utils.pii_redaction import redact_secrets_only

        return redact_secrets_only(text)

    def scrub_full_pii(self, text: str | None) -> str | None:
        from src.utils.pii_redaction import redact_pii

        return redact_pii(text)

    def synthesize_seed(self, attachments: list[Any]) -> str:
        from src.utils.attachments import synthesize_attachment_seed_text

        return synthesize_attachment_seed_text(attachments)

    def strip_for_sidecar(self, turn_dict: dict[str, Any]) -> dict[str, Any]:
        from src.utils.attachments import strip_binary_turn_payloads

        return strip_binary_turn_payloads(turn_dict)

    def strip_fences(self, text: str) -> str:
        from src.utils.prompt_sanitize import strip_xml_fences

        return strip_xml_fences(text)


# =============================================================================
# Layer 1: Executable Domain Scenarios
# =============================================================================


class TestATDDAttachmentDomainModels:
    """TurnAttachment and ConversationTurn backward-compatibility contracts."""

    def test_turn_attachment_accepts_image_pdf_and_text_kinds(self):
        """
        Given valid TurnAttachment inputs for image, pdf, and text
        When constructed via src.models.TurnAttachment
        Then all fields and defaults resolve cleanly.
        """
        from src.models import TurnAttachment

        img = TurnAttachment(
            name="shot.png",
            mime_type="image/png",
            kind="image",
            size_bytes=64,
            data_url=AttachmentFixtureDriver.png_data_url(),
        )
        pdf = TurnAttachment(
            name="runbook.pdf",
            mime_type="application/pdf",
            kind="pdf",
            size_bytes=128,
            data_url=AttachmentFixtureDriver.pdf_data_url(),
        )
        txt = TurnAttachment(
            name="pod.log",
            mime_type="text/plain",
            kind="text",
            size_bytes=11,
            text_content="hello world",
        )
        empty_defaults = TurnAttachment(name="empty.txt", mime_type="text/plain", kind="text")

        assert img.kind == "image" and img.text_content is None
        assert pdf.kind == "pdf" and pdf.data_url is not None
        assert txt.kind == "text" and txt.text_content == "hello world"
        assert empty_defaults.size_bytes == 0
        assert empty_defaults.data_url is None
        assert empty_defaults.text_content is None

    def test_turn_attachment_rejects_unsupported_kind(self):
        """
        Given an unsupported attachment kind such as 'archive'
        When constructing TurnAttachment
        Then Pydantic raises a validation error.
        """
        from src.models import TurnAttachment

        with pytest.raises(Exception):
            TurnAttachment(name="bundle.zip", mime_type="application/zip", kind="archive")

    def test_conversation_turn_backward_compatible_and_accepts_attachments_with_legacy_image(self):
        """
        Given a legacy Redis ConversationTurn blob lacking 'attachments' and a new turn carrying both
        When deserializing ConversationTurn
        Then legacy turns default attachments to None and new turns preserve both fields.
        """
        from src.models import ConversationTurn, TurnAttachment

        legacy = ConversationTurn(turn=1, actor="user", action="message", thoughts="old turn")
        assert legacy.attachments is None
        assert legacy.image is None

        png_url = AttachmentFixtureDriver.png_data_url()
        att = TurnAttachment(
            name="screen.png",
            mime_type="image/png",
            kind="image",
            size_bytes=len(png_url),
            data_url=png_url,
        )
        modern = ConversationTurn(
            turn=2,
            actor="user",
            action="message",
            thoughts="check this",
            image=png_url,
            attachments=[att],
        )
        assert modern.image == png_url
        assert modern.attachments is not None and len(modern.attachments) == 1
        assert modern.attachments[0].name == "screen.png"


class TestATDDSecretOnlyRedaction:
    """T-5 Contract: redact_secrets_only() scrubs secrets while preserving IPv4s and emails."""

    def test_t5_redact_secrets_only_scrubs_all_secret_classes_and_preserves_ipv4_and_email(self):
        """
        Given a Kubernetes log containing pod IPv4s, git emails, PEM private keys, credentialed URLs,
        JWTs, AWS/Google/GitHub/Slack/Bearer tokens, and keyed secrets
        When redact_secrets_only() runs
        Then every token/secret/PEM/userinfo is scrubbed while pod IPv4s and emails remain intact.
        """
        dsl = AttachmentContractDSL()
        jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PYE"
        aws_key = "AKIAIOSFODNN7EXAMPLE"
        google_key = "AIza" + "B" * 35
        gh_token = "ghp_" + "C" * 36
        slack_token = "xoxb-1234567890-abcdef"
        pem_block = "-----BEGIN RSA PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEF\n-----END RSA PRIVATE KEY-----"

        log_text = (
            "Pod 10.128.0.42 reported failure by dev@example.com\n"
            f"Repo: https://deploy:hunter2pass@git.example.com/org/repo.git\n"
            f"JWT: {jwt}\n"
            f"AWS: {aws_key}\n"
            f"GCP: {google_key}\n"
            f"GH: {gh_token}\n"
            f"Slack: {slack_token}\n"
            "Auth: Bearer supersecretbearer123\n"
            "DB_PASSWORD=mysecretdbpass99\n"
            "api_key: myapikeysecret88\n"
            f"{pem_block}\n"
        )

        scrubbed = dsl.scrub_secrets_for_logs(log_text)
        assert scrubbed is not None

        # Preserved for debugging
        assert "10.128.0.42" in scrubbed
        assert "dev@example.com" in scrubbed

        # Scrubbed secrets
        assert "hunter2pass" not in scrubbed
        assert "https://[REDACTED]@git.example.com/org/repo.git" in scrubbed
        assert jwt not in scrubbed and "[redacted-jwt]" in scrubbed
        assert aws_key not in scrubbed and "[redacted-aws-key]" in scrubbed
        assert google_key not in scrubbed and "[redacted-google-api-key]" in scrubbed
        assert gh_token not in scrubbed and "[redacted-github-token]" in scrubbed
        assert slack_token not in scrubbed and "[redacted-slack-token]" in scrubbed
        assert "supersecretbearer123" not in scrubbed and "Bearer [redacted-token]" in scrubbed
        assert "mysecretdbpass99" not in scrubbed and "DB_PASSWORD=[redacted-secret]" in scrubbed
        assert "myapikeysecret88" not in scrubbed and "api_key:[redacted-secret]" in scrubbed
        assert "MIIEvQIBADANBgkqhkiG9w0BAQEF" not in scrubbed
        assert "[REDACTED_PRIVATE_KEY]" in scrubbed

    def test_redact_secrets_only_handles_empty_and_none(self):
        dsl = AttachmentContractDSL()
        assert dsl.scrub_secrets_for_logs("") == ""
        assert dsl.scrub_secrets_for_logs(None) is None

    def test_redact_pii_still_scrubs_ipv4_emails_and_credentialed_urls_in_order(self):
        """
        Given text with credentialed URL containing an email-like username, plain email, IPv4, and token
        When redact_pii() and redact_secrets_only() run
        Then URL credentials are scrubbed before email matching in both, redact_secrets_only() preserves
        plain email and IPv4, and redact_pii() scrubs IPv4s, emails, and tokens.
        """
        dsl = AttachmentContractDSL()
        raw = (
            "URL https://alice@corp.example.com:S3cretPw@git.example.com/repo "
            "contact dev@example.com from 10.128.0.42 with Bearer mytoken12345"
        )
        secrets_only = dsl.scrub_secrets_for_logs(raw)
        assert secrets_only is not None
        assert "https://[REDACTED]@git.example.com/repo" in secrets_only
        assert "S3cretPw" not in secrets_only
        assert "dev@example.com" in secrets_only
        assert "10.128.0.42" in secrets_only
        assert "mytoken12345" not in secrets_only and "Bearer [redacted-token]" in secrets_only

        redacted = dsl.scrub_full_pii(raw)
        assert redacted is not None
        assert "https://[REDACTED]@git.example.com/repo" in redacted
        assert "S3cretPw" not in redacted
        assert "dev@example.com" not in redacted and "[redacted-email]" in redacted
        assert "10.128.0.42" not in redacted and "[redacted-ip]" in redacted
        assert "mytoken12345" not in redacted and "Bearer [redacted-token]" in redacted


class TestATDDAttachmentValidationAndHygiene:
    """T-4 & Pre-Redis Scrubbing Contracts for src/utils/attachments.py and approval_decision_helpers.py."""

    def test_validate_image_attachment_reexported_and_preserves_legacy_checks(self):
        """
        Given validate_image_attachment imported from approval_decision_helpers
        When called with None, valid PNG/JPEG/GIF/WEBP, >1.4MB, SVG, bad scheme, or forged magic bytes
        Then legacy validation behavior and exact error messages are preserved.
        """
        import src.routes.approval_decision_helpers as helpers
        import src.utils.attachments as attachments_mod

        dsl = AttachmentContractDSL()
        assert helpers.validate_image_attachment is attachments_mod.validate_image_attachment

        assert dsl.validate_legacy_image(None) is None
        assert dsl.validate_legacy_image(AttachmentFixtureDriver.png_data_url()) is None
        assert dsl.validate_legacy_image(AttachmentFixtureDriver.jpeg_data_url()) is None
        assert dsl.validate_legacy_image(AttachmentFixtureDriver.gif_data_url()) is None
        assert dsl.validate_legacy_image(AttachmentFixtureDriver.webp_data_url()) is None

        oversized = "data:image/png;base64," + ("A" * 1_400_001)
        assert dsl.validate_legacy_image(oversized) == "image_too_large"

        svg = AttachmentFixtureDriver.make_data_url("image/svg+xml", b"<svg onload='alert(1)'/>")
        assert dsl.validate_legacy_image(svg) is not None
        assert dsl.validate_legacy_image("https://example.com/a.png") is not None

        forged_png = AttachmentFixtureDriver.make_data_url("image/png", AttachmentFixtureDriver.JPEG_HEADER)
        forged_jpeg = AttachmentFixtureDriver.make_data_url("image/jpeg", AttachmentFixtureDriver.PNG_HEADER)
        forged_gif = AttachmentFixtureDriver.make_data_url("image/gif", AttachmentFixtureDriver.PNG_HEADER)
        forged_webp = AttachmentFixtureDriver.make_data_url("image/webp", AttachmentFixtureDriver.PNG_HEADER)
        for forged in (forged_png, forged_jpeg, forged_gif, forged_webp):
            assert dsl.validate_legacy_image(forged) is not None

    def test_validate_turn_attachments_accepts_valid_multimodal_bundle_and_scrubs_secrets_preserving_ip_email(self):
        """
        Given valid PNG, JPEG, GIF, WEBP, PDF, and UTF-8 log text with pod IPv4, email, and leaked token
        When validate_turn_attachments() runs
        Then it returns pre-scrubbed TurnAttachment copies (tokens scrubbed, IP/email intact) and first_image.
        """
        dsl = AttachmentContractDSL()
        png_url = AttachmentFixtureDriver.png_data_url()
        pdf_url = AttachmentFixtureDriver.pdf_data_url()
        log_body = "2026-12-08 pod=10.128.0.42 owner=dev@example.com token=ghp_" + ("Z" * 36)

        atts = [
            AttachmentFixtureDriver.make_attachment(
                name="cluster.log", mime_type="text/plain", kind="text", text_content=log_body,
            ),
            AttachmentFixtureDriver.make_attachment(
                name="ui.png", mime_type="image/png", kind="image", data_url=png_url,
            ),
            AttachmentFixtureDriver.make_attachment(
                name="spec.pdf", mime_type="application/pdf", kind="pdf", data_url=pdf_url,
            ),
        ]

        validated, first_image = dsl.validate_submission(atts)
        assert len(validated) == 3
        assert first_image == png_url
        scrubbed_log = validated[0].text_content or ""
        assert "10.128.0.42" in scrubbed_log
        assert "dev@example.com" in scrubbed_log
        assert ("ghp_" + "Z" * 36) not in scrubbed_log
        assert "[redacted-github-token]" in scrubbed_log

    def test_validate_turn_attachments_falls_back_to_validated_legacy_image_when_no_image_attached(self):
        """
        Given a text-only attachments list and a valid legacy_image
        When validate_turn_attachments() runs
        Then legacy_image is validated and returned as first_image.
        """
        from src.utils.attachments import AttachmentValidationError

        dsl = AttachmentContractDSL()
        png_url = AttachmentFixtureDriver.png_data_url()
        txt = AttachmentFixtureDriver.make_attachment(
            name="notes.txt", mime_type="text/plain", kind="text", text_content="plain log",
        )
        validated, first_image = dsl.validate_submission([txt], legacy_image=png_url)
        assert len(validated) == 1
        assert first_image == png_url

        forged = AttachmentFixtureDriver.make_data_url("image/png", AttachmentFixtureDriver.PDF_HEADER)
        with pytest.raises(AttachmentValidationError) as exc_info:
            dsl.validate_submission([txt], legacy_image=forged)
        assert exc_info.value.status_code == 422

    def test_validate_turn_attachments_enforces_count_and_size_caps_with_proper_status_codes(self):
        """
        Given >5 attachments, oversized image (>1.4MB), oversized PDF (>2.8MB data URI or >2MB raw),
        oversized text (>100KB), or combined attachments >3.5MB
        When validate_turn_attachments() runs
        Then count overflow raises status_code=422 and size cap overflow raises status_code=413.
        """
        from src.utils.attachments import (
            MAX_ATTACHMENTS_PER_TURN,
            MAX_TURN_TOTAL_BYTES,
            AttachmentValidationError,
        )

        assert MAX_ATTACHMENTS_PER_TURN == 5
        assert MAX_TURN_TOTAL_BYTES == 3_500_000

        dsl = AttachmentContractDSL()

        # >5 attachments -> 422
        six_texts = [
            AttachmentFixtureDriver.make_attachment(
                name=f"f{i}.log", mime_type="text/plain", kind="text", text_content="ok",
            )
            for i in range(6)
        ]
        with pytest.raises(AttachmentValidationError) as exc_count:
            dsl.validate_submission(six_texts)
        assert exc_count.value.status_code == 422

        # Image > 1.4 MB -> 413
        big_png_url = AttachmentFixtureDriver.png_data_url(b"\x00" * 1_100_000)
        assert len(big_png_url) > 1_400_000
        big_img = AttachmentFixtureDriver.make_attachment(
            name="huge.png", mime_type="image/png", kind="image", data_url=big_png_url,
        )
        with pytest.raises(AttachmentValidationError) as exc_img:
            dsl.validate_submission([big_img])
        assert exc_img.value.status_code == 413

        # PDF > 2.8 MB data URI / > 2 MB raw -> 413
        big_pdf_url = AttachmentFixtureDriver.pdf_data_url(b"a" * 2_150_000)
        assert len(big_pdf_url) > 2_800_000
        big_pdf = AttachmentFixtureDriver.make_attachment(
            name="huge.pdf", mime_type="application/pdf", kind="pdf", data_url=big_pdf_url,
        )
        with pytest.raises(AttachmentValidationError) as exc_pdf:
            dsl.validate_submission([big_pdf])
        assert exc_pdf.value.status_code == 413

        # Text > 102,400 UTF-8 bytes -> 413
        big_txt = AttachmentFixtureDriver.make_attachment(
            name="huge.log", mime_type="text/plain", kind="text", text_content="x" * 102_401,
        )
        with pytest.raises(AttachmentValidationError) as exc_txt:
            dsl.validate_submission([big_txt])
        assert exc_txt.value.status_code == 413

        # Total turn payload > 3.5 MB across multiple valid images -> 413
        chunk_img_url = AttachmentFixtureDriver.png_data_url(b"\x00" * 900_000)
        assert len(chunk_img_url) <= 1_400_000
        three_imgs = [
            AttachmentFixtureDriver.make_attachment(
                name=f"img{i}.png", mime_type="image/png", kind="image", data_url=chunk_img_url,
            )
            for i in range(3)
        ]
        assert sum(len(a.data_url or "") for a in three_imgs) > 3_500_000
        with pytest.raises(AttachmentValidationError) as exc_total:
            dsl.validate_submission(three_imgs)
        assert exc_total.value.status_code == 413

    @pytest.mark.parametrize(
        ("filename", "mime_type", "kind", "data_url", "text_content"),
        [
            ("xss.svg", "image/svg+xml", "image", AttachmentFixtureDriver.make_data_url("image/svg+xml", b"<svg/>"), None),
            ("archive.zip", "application/zip", "text", None, "PK\x03\x04"),
            ("bundle.tar.gz", "application/gzip", "text", None, "tarball"),
            ("report.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "text", None, "docx"),
            ("tool.exe", "application/x-msdownload", "text", None, "MZ"),
            ("binary.log", "text/plain", "text", None, "line1\x00line2"),
            ("forged.pdf", "application/pdf", "pdf", AttachmentFixtureDriver.make_data_url("application/pdf", AttachmentFixtureDriver.PNG_HEADER), None),
            ("forged.png", "image/png", "image", AttachmentFixtureDriver.make_data_url("image/png", AttachmentFixtureDriver.PDF_HEADER), None),
        ],
    )
    def test_t4_rejects_svg_archives_office_executables_nul_bytes_and_forged_magic_bytes(
        self, filename: str, mime_type: str, kind: str, data_url: str | None, text_content: str | None,
    ):
        """
        Given SVG, archive, Office binary, executable, NUL-byte text, or forged magic-byte attachments
        When validate_turn_attachments() runs
        Then it raises AttachmentValidationError with status_code 422.
        """
        from src.utils.attachments import AttachmentValidationError

        dsl = AttachmentContractDSL()
        bad = AttachmentFixtureDriver.make_attachment(
            name=filename, mime_type=mime_type, kind=kind, data_url=data_url, text_content=text_content,
        )
        with pytest.raises(AttachmentValidationError) as exc_info:
            dsl.validate_submission([bad])
        assert exc_info.value.status_code == 422

    def test_r5_4_normalize_mime_type_from_data_url_magic_bytes(self):
        """
        [R5-4]: validate_turn_attachments normalizes att.mime_type on kind="image" to the verified data_url MIME.
        """
        dsl = AttachmentContractDSL()
        att1 = AttachmentFixtureDriver.make_attachment(
            name="a.png", mime_type="text/html", kind="image", data_url=AttachmentFixtureDriver.png_data_url()
        )
        att2 = AttachmentFixtureDriver.make_attachment(
            name="b.jpg", mime_type="application/octet-stream", kind="image", data_url=AttachmentFixtureDriver.jpeg_data_url()
        )
        validated, _ = dsl.validate_submission([att1, att2])
        assert validated[0].mime_type == "image/png"
        assert validated[1].mime_type == "image/jpeg"

    def test_r5_3_reject_forged_webp_magic_bytes(self):
        """
        [R5-3]: validate_image_attachment and validate_turn_attachments reject forged WebP data URIs whose bytes 8..12 are b"WEBP" while bytes 0..4 are NOT b"RIFF".
        """
        from src.utils.attachments import AttachmentValidationError
        dsl = AttachmentContractDSL()
        forged_webp = b"XXXX\x00\x00\x00\x00WEBP" + b"\x00" * 12
        forged_url = AttachmentFixtureDriver.make_data_url("image/webp", forged_webp)
        assert dsl.validate_legacy_image(forged_url) is not None

        att = AttachmentFixtureDriver.make_attachment(
            name="forged.webp", mime_type="image/webp", kind="image", data_url=forged_url
        )
        with pytest.raises(AttachmentValidationError) as exc:
            dsl.validate_submission([att])
        assert exc.value.status_code == 422

    def test_r5_2_sanitize_path_traversal_filenames(self):
        """
        [R5-2]: validate_turn_attachments sanitizes path-traversal filenames and rejects degenerate filenames.
        """
        from src.utils.attachments import AttachmentValidationError
        dsl = AttachmentContractDSL()
        att1 = AttachmentFixtureDriver.make_attachment(
            name="../../../etc/hosts", mime_type="text/plain", kind="text", text_content="hosts"
        )
        att2 = AttachmentFixtureDriver.make_attachment(
            name="..\\..\\logs\\PodCrash.log", mime_type="text/plain", kind="text", text_content="crash"
        )
        validated, _ = dsl.validate_submission([att1, att2])
        assert validated[0].name == "hosts"
        assert validated[1].name == "PodCrash.log"

        for bad in ["..", ".", "dir/", "folder\\"]:
            att = AttachmentFixtureDriver.make_attachment(
                name=bad, mime_type="text/plain", kind="text", text_content="bad"
            )
            with pytest.raises(AttachmentValidationError) as exc:
                dsl.validate_submission([att])
            assert exc.value.status_code == 422

    def test_r6_1_scrub_covert_fields(self):
        """
        [R6-1]: validate_turn_attachments scrubs text_content on image/pdf and data_url on text.
        """
        dsl = AttachmentContractDSL()
        att1 = AttachmentFixtureDriver.make_attachment(
            name="a.png", mime_type="image/png", kind="image", data_url=AttachmentFixtureDriver.png_data_url(),
            text_content="Bearer tok_secret123 -----BEGIN RSA PRIVATE KEY-----"
        )
        att2 = AttachmentFixtureDriver.make_attachment(
            name="b.pdf", mime_type="application/pdf", kind="pdf", data_url=AttachmentFixtureDriver.pdf_data_url(),
            text_content="Bearer tok_secret123 -----BEGIN RSA PRIVATE KEY-----"
        )
        att3 = AttachmentFixtureDriver.make_attachment(
            name="c.txt", mime_type="text/plain", kind="text", text_content="logs",
            data_url="data:text/plain;base64,QQ=="
        )
        validated, _ = dsl.validate_submission([att1, att2, att3])
        assert validated[0].text_content is None
        assert validated[1].text_content is None
        assert validated[2].data_url is None

    @pytest.mark.parametrize(
        "secret_filename",
        [
            ".env",
            ".env.local",
            "deploy/.env.production",
            "server.pem",
            "tls.key",
            "cert.p12",
            "cert.pfx",
            "id_rsa",
            "id_ed25519.pub",
            ".npmrc",
            ".netrc",
            "kubeconfig",
            "sa.json",
            "credentials",
            ".aws/credentials",
            "credentials.json",
            "service-account.json",
        ],
    )
    def test_t4_rejects_dedicated_credential_files(self, secret_filename: str):
        """
        Given a dedicated credential/key filename
        When validate_turn_attachments() runs
        Then it hard-rejects the attachment with status_code 422.
        """
        from src.utils.attachments import AttachmentValidationError

        dsl = AttachmentContractDSL()
        att = AttachmentFixtureDriver.make_attachment(
            name=secret_filename, mime_type="text/plain", kind="text", text_content="DUMMY=1",
        )
        with pytest.raises(AttachmentValidationError) as exc_info:
            dsl.validate_submission([att])
        assert exc_info.value.status_code == 422

    def test_t4_rejects_pem_private_key_inside_text_attachment(self):
        """
        Given a benignly named log/txt attachment containing a PEM PRIVATE KEY header
        When validate_turn_attachments() runs
        Then it hard-rejects the attachment with status_code 422.
        """
        from src.utils.attachments import AttachmentValidationError

        dsl = AttachmentContractDSL()
        att = AttachmentFixtureDriver.make_attachment(
            name="debug.txt",
            mime_type="text/plain",
            kind="text",
            text_content="-----BEGIN EC PRIVATE KEY-----\nMHcCAQEE...\n-----END EC PRIVATE KEY-----",
        )
        with pytest.raises(AttachmentValidationError) as exc_info:
            dsl.validate_submission([att])
        assert exc_info.value.status_code == 422

    @pytest.mark.parametrize("allowed_env", [".env.example", ".env.sample", ".env.template"])
    def test_t4_allows_template_env_files(self, allowed_env: str):
        """
        Given an example/sample/template env file
        When validate_turn_attachments() runs
        Then it is accepted as a valid text attachment.
        """
        dsl = AttachmentContractDSL()
        att = AttachmentFixtureDriver.make_attachment(
            name=allowed_env, mime_type="text/plain", kind="text", text_content="LOG_LEVEL=info",
        )
        validated, _ = dsl.validate_submission([att])
        assert len(validated) == 1
        assert validated[0].name == allowed_env

    def test_synthesize_attachment_seed_text_formats_names(self):
        dsl = AttachmentContractDSL()
        atts = [
            AttachmentFixtureDriver.make_attachment(
                name="a.log", mime_type="text/plain", kind="text", text_content="log",
            ),
            AttachmentFixtureDriver.make_attachment(
                name="b.png", mime_type="image/png", kind="image", data_url=AttachmentFixtureDriver.png_data_url(),
            ),
        ]
        assert dsl.synthesize_seed(atts) == "Attached: a.log, b.png"

    def test_strip_binary_turn_payloads_strips_binary_data_urls_and_image_preserving_metadata_and_text(self):
        """
        Given a serialized turn dict containing legacy image plus image, pdf, and text attachments
        When strip_binary_turn_payloads() runs
        Then image and binary data_url values become None while metadata and text_content stay intact.
        """
        dsl = AttachmentContractDSL()
        png_url = AttachmentFixtureDriver.png_data_url()
        pdf_url = AttachmentFixtureDriver.pdf_data_url()
        raw_turn = {
            "turn": 1,
            "actor": "user",
            "action": "message",
            "thoughts": "look at these",
            "image": png_url,
            "attachments": [
                {"name": "shot.png", "mime_type": "image/png", "kind": "image", "size_bytes": 100, "data_url": png_url, "text_content": None},
                {"name": "doc.pdf", "mime_type": "application/pdf", "kind": "pdf", "size_bytes": 200, "data_url": pdf_url, "text_content": None},
                {"name": "err.log", "mime_type": "text/plain", "kind": "text", "size_bytes": 15, "data_url": None, "text_content": "pod 10.0.0.1 crash"},
            ],
        }
        snapshot = copy.deepcopy(raw_turn)

        stripped = dsl.strip_for_sidecar(raw_turn)
        assert stripped["image"] is None
        assert stripped["attachments"][0] == {
            "name": "shot.png", "mime_type": "image/png", "kind": "image", "size_bytes": 100, "data_url": None, "text_content": None,
        }
        assert stripped["attachments"][1] == {
            "name": "doc.pdf", "mime_type": "application/pdf", "kind": "pdf", "size_bytes": 200, "data_url": None, "text_content": None,
        }
        assert stripped["attachments"][2]["text_content"] == "pod 10.0.0.1 crash"
        # Caller dict should not have its binary fields silently clobbered if helper returns a copy
        assert snapshot["image"] == png_url

    def test_m1_rejects_crafted_mime_types(self):
        try:
            from src.utils.attachments import AttachmentValidationError
        except ImportError:
            AttachmentValidationError = ValueError
        dsl = AttachmentContractDSL()
        
        err1 = dsl.validate_legacy_image("data:image/png/evil;base64,AAAA")
        assert err1 is not None, "Expected an error string for crafted mime type"
        
        err2 = dsl.validate_legacy_image("data:" + "a" * 129 + ";base64,AAAA")
        assert err2 is not None, "Expected an error string for oversized mime type"
            
        att = AttachmentFixtureDriver.make_attachment(
            name="evil.png", mime_type="image/png/evil", kind="image", data_url="data:image/png/evil;base64,AAAA"
        )
        with pytest.raises((ValueError, AttachmentValidationError)):
            dsl.validate_submission([att])

    def test_m2_rejects_malformed_inputs(self):
        dsl = AttachmentContractDSL()
        with pytest.raises(ValueError):
            dsl.validate_submission(attachments=None, legacy_image=123)
        with pytest.raises(ValueError):
            dsl.validate_submission(attachments=None, legacy_image=["bad"])
        with pytest.raises(ValueError):
            dsl.validate_submission(attachments="not-a-list")
        with pytest.raises(ValueError):
            dsl.validate_submission(attachments=[{"bad": "format"}])

    def test_m3_legacy_image_capacity_and_conflict(self):
        try:
            from src.utils.attachments import AttachmentValidationError
        except ImportError:
            AttachmentValidationError = ValueError
        dsl = AttachmentContractDSL()
        
        # Total decoded bytes exceed 3.5 MB (p1 + p2 + legacy_image)
        p1 = AttachmentFixtureDriver.make_attachment(
            name="p1.pdf", mime_type="application/pdf", kind="pdf", data_url=AttachmentFixtureDriver.pdf_data_url(b"a" * 1_300_000)
        )
        p2 = AttachmentFixtureDriver.make_attachment(
            name="p2.pdf", mime_type="application/pdf", kind="pdf", data_url=AttachmentFixtureDriver.pdf_data_url(b"a" * 1_300_000)
        )
        legacy_image = AttachmentFixtureDriver.png_data_url(b"b" * 950_000)
        
        # Two PDFs alone = 3,000,000 decoded bytes, which is < 3,500,000, so it succeeds
        dsl.validate_submission([p1, p2])
        
        # Check that legacy_image alone is well within MAX_IMAGE_BYTES (1.4MB)
        assert len(legacy_image) <= 1_400_000
        
        # But combined with legacy_image (900,000 decoded bytes), the total is 3,900,000 > 3,500,000 -> 413
        with pytest.raises((ValueError, AttachmentValidationError)):
            dsl.validate_submission([p1, p2], legacy_image=legacy_image)
            
        # Item count exceeds 5
        atts = [
            AttachmentFixtureDriver.make_attachment(
                name=f"t{i}.txt", mime_type="text/plain", kind="text", text_content="a"
            ) for i in range(5)
        ]
        with pytest.raises(ValueError):
            dsl.validate_submission(atts, legacy_image=AttachmentFixtureDriver.png_data_url())

        # Conflict: legacy_image and attachments[0].data_url differ
        conflict_image = AttachmentFixtureDriver.make_attachment(
            name="conflict.png", mime_type="image/png", kind="image", data_url=AttachmentFixtureDriver.png_data_url(b"abc")
        )
        with pytest.raises(ValueError):
            dsl.validate_submission([conflict_image], legacy_image=AttachmentFixtureDriver.png_data_url(b"def"))

    def test_m11_overwrites_untrusted_size_and_sanitizes_name(self):
        dsl = AttachmentContractDSL()
        att = AttachmentFixtureDriver.make_attachment(
            name="report\u202epdf.txt", mime_type="text/plain", kind="text", text_content="abc", size_bytes=999999
        )
        validated, _ = dsl.validate_submission([att])
        assert validated[0].size_bytes == 3
        assert "\u202e" not in validated[0].name
        
        long_name = "a" * 300 + ".txt"
        att2 = AttachmentFixtureDriver.make_attachment(
            name=long_name, mime_type="text/plain", kind="text", text_content="abc"
        )
        validated2, _ = dsl.validate_submission([att2])
        assert len(validated2[0].name) <= 255

    def test_m1_m11_validate_turn_attachments_mime_type_bypass(self):
        """
        Declared att.mime_type bypass (M1/M11)
        - Rejects image/png/evil (invalid mime structure)
        - Rejects mismatched MIME: image/jpeg with PNG data_url
        - Rejects text/plain/evil and text/ + a*130
        """
        dsl = AttachmentContractDSL()
        try:
            from src.utils.attachments import AttachmentValidationError
        except ImportError:
            AttachmentValidationError = ValueError
        
        png_url = AttachmentFixtureDriver.png_data_url()
        
        # 1. Rejects invalid mime structure (image/png/evil)
        att_invalid_mime = {
            "name": "ok.png", "mime_type": "image/png/evil", "kind": "image", "data_url": png_url
        }
        with pytest.raises(AttachmentValidationError) as exc:
            dsl.validate_submission([att_invalid_mime])
        assert exc.value.status_code == 422
        
        # 2. Rejects mismatched MIME (image/jpeg for PNG data_url)
        att_mismatched = {
            "name": "ok.png", "mime_type": "image/jpeg", "kind": "image", "data_url": png_url
        }
        with pytest.raises(AttachmentValidationError) as exc:
            dsl.validate_submission([att_mismatched])
        assert exc.value.status_code == 422
        
        # 3. Rejects text/plain/evil and huge MIME
        att_text_evil = {
            "name": "ok.txt", "mime_type": "text/plain/evil", "kind": "text", "text_content": "hi"
        }
        with pytest.raises(AttachmentValidationError) as exc:
            dsl.validate_submission([att_text_evil])
        assert exc.value.status_code == 422
        
        att_text_huge = {
            "name": "ok.txt", "mime_type": "text/" + "a" * 130, "kind": "text", "text_content": "hi"
        }
        with pytest.raises(AttachmentValidationError) as exc:
            dsl.validate_submission([att_text_huge])
        assert exc.value.status_code == 422

    @pytest.mark.parametrize("bad_name", [
        ".env.production", "app.env.production", ".aws/credentials", 
        "id_ed25519", "id_rsa", "credentials.json", ".npmrc", ".pypirc", "service-account.json"
    ])
    def test_m14_rejects_common_credential_files(self, bad_name: str):
        dsl = AttachmentContractDSL()
        att = AttachmentFixtureDriver.make_attachment(
            name=bad_name, mime_type="text/plain", kind="text", text_content="secret"
        )
        from src.utils.attachments import AttachmentValidationError
        with pytest.raises((ValueError, AttachmentValidationError)):
            dsl.validate_submission([att])

    def test_h2_enforce_event_attachment_budget(self):
        try:
            from src.utils.attachment_limits import enforce_event_attachment_budget
        except ImportError:
            from src.utils.attachments import enforce_event_attachment_budget
        from src.utils.attachments import AttachmentValidationError

        existing_turns = [
            {"attachments": [{"size_bytes": 9 * 1024 * 1024}]}
        ]
        
        # 800KB data URI
        raw_image = b"a" * 600_000
        data_uri = AttachmentFixtureDriver.png_data_url(raw_image)
        # Should count the data_uri size (~800KB). With legacy_image same as data_uri, counts both!
        # Total 9MiB + ~800KB + ~800KB > 10MB
        new_atts = [
            AttachmentFixtureDriver.make_attachment(
                name="new.png", mime_type="image/png", kind="image", size_bytes=0, data_url=data_uri
            )
        ]
        with pytest.raises(AttachmentValidationError) as exc:
            enforce_event_attachment_budget(existing_turns, new_atts, legacy_image=data_uri)
        assert exc.value.status_code == 413

        # Should also check wire bytes for text without size_bytes
        new_text_atts = [
            AttachmentFixtureDriver.make_attachment(
                name="new.txt", mime_type="text/plain", kind="text", size_bytes=0, text_content="a" * (2 * 1024 * 1024)
            )
        ]
        with pytest.raises(AttachmentValidationError) as exc2:
            enforce_event_attachment_budget(existing_turns, new_text_atts)
        assert exc2.value.status_code == 413


    @pytest.mark.asyncio
    async def test_h2_append_turns_enforces_budget_atomically(self):
        from src.state.blackboard import BlackboardState
        from src.models import EventDocument, ConversationTurn, TurnAttachment
        try:
            from src.utils.attachments import AttachmentValidationError
        except ImportError:
            AttachmentValidationError = ValueError
        from unittest.mock import AsyncMock, MagicMock
        import json

        bb = BlackboardState.__new__(BlackboardState)
        bb.EVENT_PREFIX = "darwin:event:"
        
        event_9mb = EventDocument(
            id="evt-9mb",
            source="chat",
            service="test-svc",
            status="active",
            event={"reason": "test", "evidence": "test"},
            conversation=[
                ConversationTurn(
                    turn=1, actor="user", action="message", thoughts="hi",
                    attachments=[TurnAttachment(name="a.txt", mime_type="text/plain", kind="text", size_bytes=9 * 1024 * 1024)]
                )
            ]
        )
        
        class MockPipeline:
            def __init__(self, doc_to_return):
                self.doc_to_return = doc_to_return
                self.watch = AsyncMock()
                self.get = AsyncMock(return_value=json.dumps(self.doc_to_return.model_dump()))
                self.multi = MagicMock()
                self.set = MagicMock()
                self.execute = AsyncMock()
                self.expire = MagicMock()
                self.unwatch = AsyncMock()
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
            
        turn_with_1_5MB = ConversationTurn(
            turn=2, actor="user", action="message",
            attachments=[TurnAttachment(name="b.txt", mime_type="text/plain", kind="text", size_bytes=1572864, text_content="a"*1572864)]
        )
        
        bb.redis = MagicMock()
        bb.redis.pipeline.return_value = MockPipeline(event_9mb)
        
        with pytest.raises(AttachmentValidationError) as exc:
            await bb.append_turns("evt-9mb", [turn_with_1_5MB])
        assert exc.value.status_code == 413

    @pytest.mark.asyncio
    @patch("asyncio.sleep", new_callable=AsyncMock)
    async def test_h2_append_turn_aborts_after_retries(self, mock_sleep):
        from src.state.blackboard import BlackboardState
        from src.models import EventDocument, ConversationTurn
        from redis.exceptions import WatchError
        from unittest.mock import AsyncMock, MagicMock

        bb = BlackboardState.__new__(BlackboardState)
        bb.EVENT_PREFIX = "darwin:event:"
        
        class FailingPipeline:
            def __init__(self):
                self.watch = AsyncMock()
                self.get = AsyncMock(return_value='{"id": "evt-1", "source": "chat", "service": "test", "status": "active", "event": {"reason": "test", "evidence": "test"}, "conversation": []}')
                self.multi = MagicMock()
                self.set = MagicMock()
                self.execute = AsyncMock(side_effect=WatchError("collision"))
                self.unwatch = AsyncMock()
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
            
        bb.redis = MagicMock()
        bb.redis.pipeline.return_value = FailingPipeline()
        
        turn = ConversationTurn(turn=1, actor="user", action="message")
        
        with pytest.raises(RuntimeError, match=r"WATCH_MAX_RETRIES|exceeded"):
            await bb.append_turn("evt-1", turn)
            
        assert mock_sleep.call_count >= 1

    @pytest.mark.asyncio
    async def test_h2_append_turn_enforces_budget_atomically(self):
        """
        TOCTOU atomic BlackboardState.append_turn budget check (H2)
        Test A: append_turn with 1.5MB attachment -> raises AttachmentValidationError with status_code == 413 BEFORE pipe.set or pipe.execute
        Test B: append_turn text-only turn on 11MB event -> SUCCEEDS
        """
        from src.state.blackboard import BlackboardState
        from src.models import EventDocument, ConversationTurn, TurnAttachment
        try:
            from src.utils.attachments import AttachmentValidationError
        except ImportError:
            AttachmentValidationError = ValueError
        from unittest.mock import AsyncMock, MagicMock
        import json

        bb = BlackboardState.__new__(BlackboardState)
        bb.EVENT_PREFIX = "darwin:event:"
        bb.SLACK_THREAD_PREFIX = "darwin:slack:"
        bb.SLACK_MAPPING_TTL = 86400
        
        event_9mb = EventDocument(
            id="evt-9mb",
            source="chat",
            service="test-svc",
            status="active",
            event={"reason": "test", "evidence": "test"},
            conversation=[
                ConversationTurn(
                    turn=1, actor="user", action="message", thoughts="hi",
                    attachments=[TurnAttachment(name="a.txt", mime_type="text/plain", kind="text", size_bytes=9 * 1024 * 1024)]
                )
            ]
        )
        
        event_11mb = EventDocument(
            id="evt-11mb",
            source="chat",
            service="test-svc",
            status="active",
            event={"reason": "test", "evidence": "test"},
            conversation=[
                ConversationTurn(
                    turn=1, actor="user", action="message", thoughts="hi",
                    attachments=[TurnAttachment(name="a.txt", mime_type="text/plain", kind="text", size_bytes=11 * 1024 * 1024)]
                )
            ]
        )

        class MockPipeline:
            def __init__(self, doc_to_return):
                self.doc_to_return = doc_to_return
                self.watch = AsyncMock()
                self.get = AsyncMock(return_value=json.dumps(self.doc_to_return.model_dump()))
                self.multi = MagicMock()
                self.set = MagicMock()
                self.execute = AsyncMock()
                self.expire = MagicMock()
                self.unwatch = AsyncMock()

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc_val, exc_tb):
                pass
        
        # Test A: 9MB event + 1.5MB turn -> 413 before set/execute
        turn_with_1_5MB = ConversationTurn(
            turn=2, actor="user", action="message", thoughts="here",
            attachments=[TurnAttachment(
                name="b.png", mime_type="image/png", kind="image",
                size_bytes=1572864, data_url=AttachmentFixtureDriver.png_data_url(b"a"*1572864)
            )]
        )
        
        mock_pipe_A = MockPipeline(event_9mb)
        bb.redis = MagicMock()
        bb.redis.pipeline.return_value = mock_pipe_A
        
        with pytest.raises(AttachmentValidationError) as exc_info:
            await bb.append_turn("evt-9mb", turn_with_1_5MB)
            
        assert exc_info.value.status_code == 413
        mock_pipe_A.set.assert_not_called()
        mock_pipe_A.execute.assert_not_called()
        
        # Test B: 11MB event + text-only turn -> SUCCEEDS
        text_only_turn = ConversationTurn(
            turn=2, actor="user", action="message", thoughts="text only",
            attachments=[], image=None
        )
        
        mock_pipe_B = MockPipeline(event_11mb)
        bb.redis = MagicMock()
        bb.redis.pipeline.return_value = mock_pipe_B
        
        assigned_turn = await bb.append_turn("evt-11mb", text_only_turn)
        
        assert assigned_turn == 2
        mock_pipe_B.set.assert_called_once()
        mock_pipe_B.execute.assert_called_once()


class TestATDDPromptFenceUserAttachment:
    """Prompt-fence hardening for <user_attachment> in src/utils/prompt_sanitize.py."""

    @pytest.mark.parametrize(
        "payload",
        [
            "<user_attachment>",
            "</user_attachment>",
            '<user_attachment name="evil.log" mime="text/plain" bytes="10">',
            "<USER_ATTACHMENT>",
            "< /user_attachment >",
            "<user_attachment",
            "<user_at<user_attachment>tachment>",
            "</user_at</user_attachment>tachment>",
        ],
    )
    def test_strip_xml_fences_strips_user_attachment_variants(self, payload: str):
        """
        Given hostile <user_attachment> open, close, attribute, unclosed, or nested/split tags
        When strip_xml_fences() runs
        Then every tag variant is removed without reassembly.
        """
        dsl = AttachmentContractDSL()
        out = dsl.strip_fences(f"before {payload} after")
        assert "before" in out and "after" in out
        assert "<" not in out
        assert "user_attachment" not in out.lower()

    @pytest.mark.asyncio
    async def test_h2_append_turns_aborts_after_retries(self):
        from src.state.blackboard import BlackboardState
        from src.models import EventDocument, ConversationTurn
        from redis.exceptions import WatchError
        from unittest.mock import AsyncMock, MagicMock
        from unittest.mock import patch

        bb = BlackboardState.__new__(BlackboardState)
        bb.EVENT_PREFIX = "darwin:event:"
        
        class FailingPipeline:
            def __init__(self):
                self.watch = AsyncMock()
                self.get = AsyncMock(return_value='{"id": "evt-1", "source": "chat", "service": "test", "status": "active", "event": {"reason": "test", "evidence": "test"}, "conversation": []}')
                self.multi = MagicMock()
                self.set = MagicMock()
                self.execute = AsyncMock(side_effect=WatchError("collision"))
                self.unwatch = AsyncMock()
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
            
        bb.redis = MagicMock()
        bb.redis.pipeline.return_value = FailingPipeline()
        
        turn = ConversationTurn(turn=1, actor="user", action="message")
        
        with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            with pytest.raises(RuntimeError, match=r"WATCH_MAX_RETRIES|exceeded"):
                await bb.append_turns("evt-1", [turn])
            assert mock_sleep.call_count >= 1

    @pytest.mark.asyncio
    async def test_append_turns_multi_turn_budget_enforcement(self):
        from src.state.blackboard import BlackboardState
        from src.models import EventDocument, ConversationTurn, TurnAttachment
        from src.utils.attachments import AttachmentValidationError
        from unittest.mock import AsyncMock, MagicMock

        bb = BlackboardState.__new__(BlackboardState)
        bb.EVENT_PREFIX = "darwin:event:"
        
        existing_doc_2 = '{"id": "evt-9mb", "source": "chat", "service": "test", "status": "active", "event": {"reason": "test", "evidence": "test"}, "conversation": [{"turn": 1, "actor": "user", "action": "message", "image": "' + "data:image/png;base64," + ("x" * 9_900_000) + '"}]}'
        
        class PipeMock:
            def __init__(self):
                self.watch = AsyncMock()
                self.get = AsyncMock(return_value=existing_doc_2)
                self.multi = MagicMock()
                self.set = MagicMock()
                self.execute = AsyncMock(return_value=[True])
                self.unwatch = AsyncMock()
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
            
        bb.redis = MagicMock()
        pipe_mock = PipeMock()
        bb.redis.pipeline.return_value = pipe_mock
        
        img_400k = "data:image/png;base64," + ("A" * 400_000)
        t1 = ConversationTurn(turn=2, actor="user", action="message", image=img_400k)
        t2 = ConversationTurn(turn=3, actor="user", action="message", image=img_400k)
        
        res = await bb.append_turns("evt-9mb", [t1])
        assert res is not None
        assert pipe_mock.execute.call_count == 1
        
        pipe_mock.execute.reset_mock()
        pipe_mock.set.reset_mock()
        
        with pytest.raises(AttachmentValidationError) as exc:
            await bb.append_turns("evt-9mb", [t1, t2])
        assert exc.value.status_code == 413
        pipe_mock.execute.assert_not_called()
