"""Removes secrets and personal data from any text before a model sees it."""

import re

PATTERNS = [
    (re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), "[EMAIL]"),
    (re.compile(r"\b(sk|pk|rk)[-_][A-Za-z0-9_\-]{8,}"), "[SECRET]"),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{8,}"), "Bearer [SECRET]"),
    # name=value or "name": "value"
    (re.compile(r"(?i)\b(api[_-]?key|token|password|secret)([\"']?\s*[=:]\s*[\"']?)"
                r"(?!\[)[^\s\"'&,)}]+"), r"\1\2[SECRET]"),
    (re.compile(r"\b\d(?:[ -]?\d){12,18}\b"), "[CARD]"),
]


def redact(text: str) -> str:
    for pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    return text
