"""Text cleaning and normalization utilities for extracted document content."""

import re
import unicodedata


CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")
MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


def clean_text(text: str) -> str:
    """Normalize unicode, strip control characters, and collapse noisy whitespace."""
    normalized = unicodedata.normalize("NFKC", text)
    normalized = CONTROL_CHARS_RE.sub("", normalized)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
    lines = [MULTI_SPACE_RE.sub(" ", line).strip() for line in normalized.split("\n")]
    joined = "\n".join(lines)
    joined = MULTI_NEWLINE_RE.sub("\n\n", joined)
    return joined.strip()
