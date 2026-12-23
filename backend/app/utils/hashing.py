from __future__ import annotations

import hashlib


def sha256_text(content: str) -> str:
    """Return a deterministic SHA-256 hex digest for UTF-8 policy content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()
