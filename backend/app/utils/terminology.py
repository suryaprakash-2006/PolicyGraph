from __future__ import annotations

import re

# Guardrail: Payment Integrity review leads must NEVER assert fraud, confirmed overpayment,
# or quantified financial loss from policy variation alone.
PROHIBITED_ASSERTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bfraud(?:ulent)?\b", re.IGNORECASE),
    re.compile(r"\bconfirmed\s+overpayment\b", re.IGNORECASE),
    re.compile(r"\bimproper\s+payment\s+confirmed\b", re.IGNORECASE),
    re.compile(r"\bfinancial\s+loss\b", re.IGNORECASE),
    re.compile(r"\brecovery\s+amount\b", re.IGNORECASE),
    re.compile(r"\bbilling\s+abuse\b", re.IGNORECASE),
)


def find_prohibited_assertions(text: str) -> list[str]:
    """Return any prohibited claim phrases detected in generated insight text."""
    matches: list[str] = []
    for pattern in PROHIBITED_ASSERTION_PATTERNS:
        match = pattern.search(text)
        if match:
            matches.append(match.group(0))
    return matches


def assert_non_accusatory_language(text: str, *, context: str = "insight") -> None:
    """Raise ValueError if generated insight wording contains unsupported accusations."""
    hits = find_prohibited_assertions(text)
    if hits:
        raise ValueError(
            f"Prohibited payment-integrity assertion(s) in {context}: {', '.join(hits)}"
        )
