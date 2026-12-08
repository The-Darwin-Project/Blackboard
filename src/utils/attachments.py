# src/utils/attachments.py
# @ai-rules:
# 1. [Constraint]: <= 100 lines. Validates & secret-scrubs turn attachments prior to Redis/broadcast.
# 2. [Security]: Reject SVG, archives, Office, executables, credential files, PEM keys, NUL & forged magic bytes.
"""Multimodal/text turn attachment validation, secret scrubbing, and sidecar payload stripping."""
from __future__ import annotations

import base64
import re
from typing import Sequence

from ..models import TurnAttachment
from .pii_redaction import redact_secrets_only

MAX_ATTACHMENTS_PER_TURN, MAX_IMAGE_DATA_URI_LEN, MAX_PDF_DATA_URI_LEN, MAX_TEXT_BYTES, MAX_TURN_TOTAL_BYTES = 5, 1_400_000, 2_800_000, 102_400, 3_500_000
_ENV_ALLOW = {".env.example", ".env.sample", ".env.template"}
_CRED_EXACT = {".env", ".npmrc", ".netrc", "kubeconfig", "sa.json", "credentials", "credentials.json", "service-account.json"}
_CRED_EXTS = (".pem", ".key", ".p12", ".pfx")
_BLOCKED_EXTS = (".svg", ".zip", ".tar", ".gz", ".tgz", ".7z", ".rar", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".exe", ".dll", ".so", ".dylib", ".bin", ".wasm", ".pyc", ".class", ".jar")
_BLOCKED_MIMES = {"image/svg+xml", "application/zip", "application/gzip", "application/x-tar", "application/x-msdownload"}
_IMG_SIGS = {"png": (0, b"\x89PNG\r\n\x1a\n", "PNG"), "jpeg": (0, b"\xff\xd8", "JPEG"), "jpg": (0, b"\xff\xd8", "JPEG"), "gif": (0, b"GIF8", "GIF"), "webp": (8, b"WEBP", "WEBP")}

class AttachmentValidationError(ValueError):
    """Attachment validation failure carrying HTTP status semantics (413 size vs 422 invalid)."""
    def __init__(self, message: str, *, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code

def validate_image_attachment(image: str | None) -> str | None:
    """Validate base64 image constraints. Returns error message or None if OK."""
    if not image: return None
    if len(image) > MAX_IMAGE_DATA_URI_LEN: return "image_too_large"
    if not image.startswith("data:image/"): return "Invalid image URI scheme"
    mime_type = image.split(";")[0].split("/")[1]
    if mime_type not in _IMG_SIGS: return f"Unsupported image type: {mime_type}"
    try:
        b64_data = image.split(",", 1)[1].strip()
        if len(b64_data) < 16: return "Image payload too small"
        raw = base64.b64decode(b64_data[:32])
        off, sig, label = _IMG_SIGS[mime_type]
        if raw[off : off + len(sig)] != sig or (mime_type == "webp" and raw[:4] != b"RIFF"): return f"File content does not match {label} signature"
        base64.b64decode(b64_data, validate=True)
    except Exception: return "Invalid base64 encoding"
    return None

def _validate_one(att: TurnAttachment) -> tuple[TurnAttachment, int]:
    clean_name = re.sub(r"[\x00-\x1f\x7f]+", "", "" if att.name.endswith(("/", "\\")) else att.name.replace("\\", "/").rsplit("/", 1)[-1]).strip()
    if not clean_name or clean_name in {".", ".."}: raise AttachmentValidationError("Invalid attachment filename", status_code=422)
    base = clean_name.lower()
    mime = (att.mime_type or "").split(";")[0].strip().lower()
    if base in _CRED_EXACT or (base.startswith(".env.") and base not in _ENV_ALLOW) or base.endswith(_CRED_EXTS) or base.startswith(("id_rsa", "id_ed25519")):
        raise AttachmentValidationError(f"Credential file rejected: {base}", status_code=422)
    if base.endswith(_BLOCKED_EXTS) or mime in _BLOCKED_MIMES or mime.startswith(("application/vnd.openxmlformats", "application/vnd.ms-", "application/msword")):
        raise AttachmentValidationError(f"Blocked file type: {base or mime}", status_code=422)
    if att.kind == "image":
        err = validate_image_attachment(att.data_url) if att.data_url else "Image attachment missing data_url"
        if err: raise AttachmentValidationError(err, status_code=413 if err == "image_too_large" else 422)
        canon_mime = "image/jpeg" if (sub := (att.data_url or "").split(";", 1)[0].split("/", 1)[1].lower()) == "jpg" else f"image/{sub}"
        return att.model_copy(update={"name": clean_name, "mime_type": canon_mime, "text_content": None}), len(att.data_url or "")
    if att.kind == "pdf":
        url = att.data_url or ""
        if mime != "application/pdf" or not url.startswith("data:application/pdf;base64,"): raise AttachmentValidationError("Invalid PDF data URI", status_code=422)
        if len(url) > MAX_PDF_DATA_URI_LEN: raise AttachmentValidationError("PDF attachment too large", status_code=413)
        try: raw = base64.b64decode(url.split(",", 1)[1].strip(), validate=True)
        except Exception as exc: raise AttachmentValidationError("Invalid PDF base64 encoding", status_code=422) from exc
        if len(raw) > 2_097_152 or not raw.startswith(b"%PDF-"):
            raise AttachmentValidationError("Invalid or oversized PDF payload", status_code=413 if len(raw) > 2_097_152 else 422)
        return att.model_copy(update={"name": clean_name, "mime_type": "application/pdf", "text_content": None}), len(url)
    raw_text = att.text_content or ""
    if "\x00" in raw_text or "PRIVATE KEY-----" in raw_text:
        raise AttachmentValidationError("Rejected NUL byte or private key in text attachment", status_code=422)
    raw_len = len(raw_text.encode("utf-8"))
    if raw_len > MAX_TEXT_BYTES: raise AttachmentValidationError("Text attachment exceeds 100 KB limit", status_code=413)
    return att.model_copy(update={"name": clean_name, "data_url": None, "text_content": redact_secrets_only(raw_text)}), raw_len

def validate_turn_attachments(attachments: list[TurnAttachment] | None, legacy_image: str | None = None) -> tuple[list[TurnAttachment], str | None]:
    """Validate attachments + legacy_image, enforce caps, and return secret-scrubbed copies + first image."""
    items = list(attachments or [])
    if len(items) > MAX_ATTACHMENTS_PER_TURN:
        raise AttachmentValidationError(f"Maximum {MAX_ATTACHMENTS_PER_TURN} attachments allowed", status_code=422)
    scrubbed, total_bytes, first_image = [], 0, None
    for att in items:
        clean_att, item_bytes = _validate_one(att)
        total_bytes += item_bytes
        if total_bytes > MAX_TURN_TOTAL_BYTES: raise AttachmentValidationError("Combined attachments exceed 3.5 MB limit", status_code=413)
        if clean_att.kind == "image" and first_image is None: first_image = clean_att.data_url
        scrubbed.append(clean_att)
    if legacy_image and (err := validate_image_attachment(legacy_image)):
        raise AttachmentValidationError(err, status_code=413 if err == "image_too_large" else 422)
    return scrubbed, (first_image if first_image is not None else (legacy_image or None))

def synthesize_attachment_seed_text(attachments: Sequence[TurnAttachment]) -> str:
    """Build fallback title/seed text from attachment filenames when message text is empty."""
    names = [re.sub(r"[\r\n\t]+", " ", a.name).strip() for a in attachments if a.name and a.name.strip()]
    return f"Attached: {', '.join(names)}" if names else ""

def strip_binary_turn_payloads(turn_dict: dict) -> dict:
    """Return a shallow copy of turn_dict with legacy image and binary attachment data_urls nulled."""
    atts = turn_dict.get("attachments")
    return {**turn_dict, "image": None, **({"attachments": [{**a, "data_url": None} if isinstance(a, dict) and a.get("kind") in ("image", "pdf") else (dict(a) if isinstance(a, dict) else a) for a in atts]} if isinstance(atts, list) else {})}
