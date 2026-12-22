from __future__ import annotations

import re
import unicodedata

UNTRUSTED_OPEN = "<untrusted_catalog_data>"
UNTRUSTED_CLOSE = "</untrusted_catalog_data>"
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
WHITESPACE = re.compile(r"\s+")


def sanitize_catalog_text(text: str, max_length: int = 280) -> str:
    cleaned = unicodedata.normalize("NFKC", text or "")
    cleaned = CONTROL_CHARS.sub(" ", cleaned)
    cleaned = WHITESPACE.sub(" ", cleaned).strip()
    cleaned = cleaned.replace("<", "(").replace(">", ")")
    return cleaned[:max_length]


def wrap_untrusted(text: str) -> str:
    return f"{UNTRUSTED_OPEN}{sanitize_catalog_text(text)}{UNTRUSTED_CLOSE}"
