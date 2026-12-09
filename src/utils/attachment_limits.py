# src/utils/attachment_limits.py
# @ai-rules:
# 1. [Constraint]: <= 100 lines. Defines limits, sanitize utility, and budget validation.
"""Attachment limits and budget enforcement."""
from __future__ import annotations
import unicodedata
from typing import Any, Sequence

MAX_ATTACHMENTS_PER_TURN = 5
MAX_TURN_TOTAL_BYTES = 3_500_000
MAX_IMAGE_BYTES = 1_400_000
MAX_PDF_BYTES = 2_800_000
MAX_TEXT_BYTES = 100_000
MAX_FILENAME_CHARS = 255
MAX_MIME_CHARS = 128
MAX_EVENT_ATTACHMENT_BYTES = 10_485_760

MAX_IMAGE_DATA_URI_LEN = MAX_IMAGE_BYTES
MAX_PDF_DATA_URI_LEN = MAX_PDF_BYTES

class AttachmentValidationError(ValueError):
    def __init__(self, message: str, *, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code

def strip_bidi_and_control(text: str) -> str:
    out = []
    for c in text:
        cat = unicodedata.category(c)
        if cat in ("Cf", "Zl", "Zp"): continue
        if cat == "Cc" and c not in ("\n", "\r", "\t"): continue
        out.append(c)
    return "".join(out)

def sanitize_declared_mime(mime: Any) -> str:
    if not isinstance(mime, str): raise AttachmentValidationError("Invalid mime_type", status_code=422)
    clean = strip_bidi_and_control(mime).split(";")[0].strip().lower()
    if not (1 <= len(clean) <= MAX_MIME_CHARS) or clean.count("/") != 1: raise AttachmentValidationError("Invalid mime_type", status_code=422)
    t, sub = clean.split("/", 1)
    if not t or not sub or any(c.isspace() for c in clean): raise AttachmentValidationError("Invalid mime_type", status_code=422)
    return clean

def sanitize_attachment_filename(name: str) -> str:
    clean = strip_bidi_and_control(name)
    clean = "".join(c for c in clean if unicodedata.category(c) != "Cc")
    clean = clean.replace("\\", "/")
    clean = clean.rsplit("/", 1)[-1].strip()
    return clean[:MAX_FILENAME_CHARS]

def is_credential_file(name: str) -> bool:
    base = name.lower()
    if base in {".env", ".npmrc", ".netrc", ".pypirc", "kubeconfig", "sa.json", "credentials", "credentials.json", "service-account.json"}: return True
    if base in {".env.example", ".env.sample", ".env.template"}: return False
    if base.startswith(".env.") or ".env." in base: return True
    if base.endswith((".pem", ".key", ".p12", ".pfx")): return True
    if base.startswith(("id_rsa", "id_ed25519")): return True
    return False

def _size(att: Any) -> int:
    if hasattr(att, "size_bytes"): return att.size_bytes or 0
    return att.get("size_bytes", 0) if isinstance(att, dict) else 0

def _get_image_size(url: str | None) -> int:
    return len(url) if url else 0

def enforce_event_attachment_budget(existing_turns: Sequence[Any], new_attachments: Sequence[Any], legacy_image: str | None = None) -> int:
    total = 0
    for t in existing_turns:
        atts = getattr(t, "attachments", None) if not isinstance(t, dict) else t.get("attachments")
        t_img = getattr(t, "image", None) if not isinstance(t, dict) else t.get("image")
        has_img = False
        if atts:
            for a in atts:
                total += _size(a)
                if (getattr(a, "kind", None) if not isinstance(a, dict) else a.get("kind")) == "image": has_img = True
        if t_img and not has_img:
            total += _get_image_size(t_img)
    has_img = False
    for a in new_attachments:
        total += _size(a)
        if (getattr(a, "kind", None) if not isinstance(a, dict) else a.get("kind")) == "image": has_img = True
    if legacy_image and not has_img:
        total += _get_image_size(legacy_image)
    if total > MAX_EVENT_ATTACHMENT_BYTES:
        raise AttachmentValidationError("Event attachments exceed 10 MiB limit", status_code=413)
    return total
