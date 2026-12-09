# src/utils/attachments.py
# @ai-rules:
# 1. [Constraint]: <= 100 lines. Validates & secret-scrubs turn attachments prior to Redis/broadcast.
# 2. [Security]: Reject SVG, archives, Office, executables, credential files, PEM keys, NUL & forged magic bytes.
"""Multimodal/text turn attachment validation, secret scrubbing, and sidecar payload stripping."""
from __future__ import annotations
import base64, re
from typing import Sequence
from ..models import TurnAttachment
from .pii_redaction import redact_secrets_only
from .attachment_limits import (MAX_ATTACHMENTS_PER_TURN, MAX_IMAGE_BYTES, MAX_PDF_BYTES, MAX_TEXT_BYTES, MAX_TURN_TOTAL_BYTES, MAX_FILENAME_CHARS,
    MAX_MIME_CHARS, MAX_EVENT_ATTACHMENT_BYTES, MAX_IMAGE_DATA_URI_LEN, MAX_PDF_DATA_URI_LEN, AttachmentValidationError, sanitize_attachment_filename,
    is_credential_file, enforce_event_attachment_budget, sanitize_declared_mime)

_BLOCKED_EXTS = (".svg", ".zip", ".tar", ".gz", ".tgz", ".7z", ".rar", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".exe", ".dll", ".so", ".dylib", ".bin", ".wasm", ".pyc", ".class", ".jar")
_BLOCKED_MIMES = {"image/svg+xml", "application/zip", "application/gzip", "application/x-tar", "application/x-msdownload"}
_IMG_SIGS = {"image/png": (0, b"\x89PNG\r\n\x1a\n", "PNG"), "image/jpeg": (0, b"\xff\xd8", "JPEG"), "image/jpg": (0, b"\xff\xd8", "JPEG"), "image/gif": (0, b"GIF8", "GIF"), "image/webp": (8, b"WEBP", "WEBP")}

def validate_image_attachment(image: str | None) -> str | None:
    if not image: return None
    if not isinstance(image, str): return "Invalid image type"
    if len(image) > MAX_IMAGE_DATA_URI_LEN: return "image_too_large"
    if not image.startswith("data:"): return "Invalid image URI scheme"
    parts = image[5:].split(";", 1)
    if len(parts) != 2 or not parts[1].startswith("base64,"): return "Invalid base64 encoding"
    mime_type = parts[0]
    if len(mime_type) > MAX_MIME_CHARS: return "mime length exceeds 128 chars"
    if mime_type.count("/") != 1: return "Invalid mime format"
    if mime_type not in _IMG_SIGS: return f"Unsupported image type: {mime_type}"
    try:
        b64_data = parts[1][7:].strip()
        if len(b64_data) < 16: return "Image payload too small"
        raw = base64.b64decode(b64_data, validate=True)
        off, sig, label = _IMG_SIGS[mime_type]
        if raw[off : off + len(sig)] != sig or (mime_type == "image/webp" and raw[:4] != b"RIFF"): return f"File content does not match {label} signature"
    except Exception: return "Invalid base64 encoding"
    return None

def _validate_one(att: TurnAttachment) -> tuple[TurnAttachment, int]:
    clean_name = sanitize_attachment_filename(att.name)
    if not clean_name or clean_name in {".", ".."}: raise AttachmentValidationError("Invalid attachment filename", status_code=422)
    mime = sanitize_declared_mime(att.mime_type)
    if is_credential_file(clean_name): raise AttachmentValidationError(f"Credential file rejected: {clean_name}", status_code=422)
    if clean_name.lower().endswith(_BLOCKED_EXTS) or mime in _BLOCKED_MIMES or mime.startswith(("application/vnd.openxmlformats", "application/vnd.ms-", "application/msword")):
        raise AttachmentValidationError(f"Blocked file type: {clean_name or mime}", status_code=422)
    if att.kind == "image":
        err = validate_image_attachment(att.data_url) if att.data_url else "Image attachment missing data_url"
        if err: raise AttachmentValidationError(err, status_code=413 if err == "image_too_large" else 422)
        canon_mime = "image/jpeg" if (sub := (att.data_url or "").split(";", 1)[0].split("/", 1)[1].lower()) == "jpg" else f"image/{sub}"
        if mime.startswith("image/") and ("image/jpeg" if mime == "image/jpg" else mime) != canon_mime: raise AttachmentValidationError("Declared mime_type mismatches image payload", status_code=422)
        raw = base64.b64decode(att.data_url.split(",", 1)[1].strip())
        return att.model_copy(update={"name": clean_name, "mime_type": canon_mime, "text_content": None, "size_bytes": len(raw)}), len(att.data_url)
    if att.kind == "pdf":
        url = att.data_url or ""
        if mime != "application/pdf" or not url.startswith("data:application/pdf;base64,"): raise AttachmentValidationError("Invalid PDF data URI", status_code=422)
        if len(url) > MAX_PDF_DATA_URI_LEN: raise AttachmentValidationError("PDF attachment too large", status_code=413)
        try: raw = base64.b64decode(url.split(",", 1)[1].strip(), validate=True)
        except Exception as exc: raise AttachmentValidationError("Invalid PDF base64 encoding", status_code=422) from exc
        if len(raw) > 2_097_152 or not raw.startswith(b"%PDF-"):
            raise AttachmentValidationError("Invalid or oversized PDF payload", status_code=413 if len(raw) > 2_097_152 else 422)
        return att.model_copy(update={"name": clean_name, "mime_type": "application/pdf", "text_content": None, "size_bytes": len(raw)}), len(url)
    raw_text = att.text_content or ""
    if "\x00" in raw_text or "PRIVATE KEY-----" in raw_text: raise AttachmentValidationError("Rejected NUL byte or private key in text attachment", status_code=422)
    raw_len = len(raw_text.encode("utf-8"))
    if raw_len > MAX_TEXT_BYTES: raise AttachmentValidationError("Text attachment exceeds 100 KB limit", status_code=413)
    return att.model_copy(update={"name": clean_name, "mime_type": mime, "data_url": None, "text_content": redact_secrets_only(raw_text), "size_bytes": raw_len}), raw_len

def validate_turn_attachments(attachments: list[TurnAttachment] | None, legacy_image: str | None = None) -> tuple[list[TurnAttachment], str | None]:
    if legacy_image is not None and not isinstance(legacy_image, str): raise AttachmentValidationError("legacy_image must be a string", status_code=422)
    if attachments is not None and not isinstance(attachments, (list, tuple)): raise AttachmentValidationError("attachments must be a list", status_code=422)
    items = []
    for a in (attachments or []):
        if not isinstance(a, (TurnAttachment, dict)): raise AttachmentValidationError("invalid attachment type", status_code=422)
        if isinstance(a, dict):
            try: items.append(TurnAttachment(**a))
            except Exception as e: raise AttachmentValidationError(str(e), status_code=422) from e
        else: items.append(a)
    if len(items) > MAX_ATTACHMENTS_PER_TURN or (len(items) + (1 if legacy_image and not any(a.kind == "image" for a in items) else 0) > MAX_ATTACHMENTS_PER_TURN):
        raise AttachmentValidationError(f"Maximum {MAX_ATTACHMENTS_PER_TURN} attachments allowed", status_code=422)
    scrubbed, total_bytes, first_image = [], 0, None
    for att in items:
        clean_att, item_bytes = _validate_one(att)
        total_bytes += item_bytes
        if clean_att.kind == "image" and first_image is None: first_image = clean_att.data_url
        scrubbed.append(clean_att)
    if legacy_image:
        if err := validate_image_attachment(legacy_image): raise AttachmentValidationError(err, status_code=413 if err == "image_too_large" else 422)
        if first_image and first_image != legacy_image: raise AttachmentValidationError("Conflicting legacy image and image attachment", status_code=422)
        if not first_image: total_bytes += len(legacy_image)
    if total_bytes > MAX_TURN_TOTAL_BYTES: raise AttachmentValidationError("Combined attachments exceed 3.5 MB limit", status_code=413)
    return scrubbed, (first_image if first_image is not None else (legacy_image or None))

def synthesize_attachment_seed_text(atts: Sequence[TurnAttachment]) -> str:
    names = [re.sub(r"[\r\n\t]+", " ", a.name).strip() for a in atts if a.name and a.name.strip()]
    return f"Attached: {', '.join(names)}" if names else ""

def strip_binary_turn_payloads(td: dict) -> dict:
    atts = td.get("attachments")
    return {**td, "image": None, **({"attachments": [{**a, "data_url": None} if isinstance(a, dict) and a.get("kind") in ("image", "pdf") else (dict(a) if isinstance(a, dict) else a) for a in atts]} if isinstance(atts, list) else {})}
