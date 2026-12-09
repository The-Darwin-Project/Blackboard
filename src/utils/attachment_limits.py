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
MAX_PDF_RAW_BYTES = 2_097_152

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
    norm = name.replace("\\", "/").lower()
    base = norm.rsplit("/", 1)[-1]
    if base in {".env", ".npmrc", ".netrc", ".pypirc", ".git-credentials", ".htpasswd", ".dockercfg", "kubeconfig", "sa.json", "credentials", "credentials.json", "service-account.json", "terraform.tfstate"}: return True
    if base in {".env.example", ".env.sample", ".env.template"}: return False
    if base.startswith(".env.") or ".env." in base: return True
    if base.endswith((".pem", ".key", ".p12", ".pfx", ".jks", ".kdbx", ".tfstate")): return True
    if base.startswith(("id_rsa", "id_ed25519", "id_ecdsa", "id_dsa")): return True
    if "/.aws/" in norm or norm.startswith(".aws/") or "/.docker/" in norm or norm.startswith(".docker/"): return True
    return False

def _data_url(a: Any) -> str | None:
    return getattr(a, "data_url", None) if not isinstance(a, dict) else a.get("data_url")

def _text_content(a: Any) -> str | None:
    return getattr(a, "text_content", None) if not isinstance(a, dict) else a.get("text_content")

def _kind(a: Any) -> str | None:
    return getattr(a, "kind", None) if not isinstance(a, dict) else a.get("kind")

def _size(att: Any) -> int:
    if du := _data_url(att): return len(du)
    if tc := _text_content(att): return len(tc.encode("utf-8"))
    return (getattr(att, "size_bytes", 0) or 0) if not isinstance(att, dict) else int(att.get("size_bytes", 0) or 0)

def enforce_event_attachment_budget(existing_turns: Sequence[Any], new_attachments: Sequence[Any], legacy_image: str | None = None) -> int:
    total = 0
    for t in existing_turns:
        atts = getattr(t, "attachments", None) if not isinstance(t, dict) else t.get("attachments")
        t_img = getattr(t, "image", None) if not isinstance(t, dict) else t.get("image")
        if atts:
            total += sum(_size(a) for a in atts)
        if isinstance(t_img, str) and t_img:
            total += len(t_img)
    for a in new_attachments:
        total += _size(a)
    effective_img = legacy_image if (isinstance(legacy_image, str) and legacy_image) else next((_data_url(a) for a in new_attachments if _kind(a) == "image" and _data_url(a)), None)
    if effective_img:
        total += len(effective_img)
    if total > MAX_EVENT_ATTACHMENT_BYTES:
        raise AttachmentValidationError("Event attachments exceed 10 MiB limit", status_code=413)
    return total
