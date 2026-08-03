"""Central deterministic redaction for local operations output."""
from __future__ import annotations
import re

_PATTERNS=(
    re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,]+"),
    re.compile(r"(?i)((?:access|refresh)?_?token\s*[:=]\s*)[^\s,]+"),
    re.compile(r"(?i)(client_secret\s*[:=]\s*)[^\s,]+"),
    re.compile(r"(?i)(https?://[^\s?]+\?[^\s]*(?:token|code|secret)=[^\s&]+)[^\s]*"),
)

def redact(value: object) -> str:
    text=str(value)
    for pattern in _PATTERNS: text=pattern.sub(lambda match: match.group(1)+"[redacted]",text)
    return text.replace("Traceback", "[diagnostic omitted]")
