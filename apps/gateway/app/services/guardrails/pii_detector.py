"""PII and secret detection with reversible redaction support."""

import re
from dataclasses import dataclass, field


@dataclass
class PiiScanResult:
    """Result of scanning and optionally redacting text for PII/secrets."""

    redacted_text: str
    mappings: dict[str, str] = field(default_factory=dict)
    detected_types: list[str] = field(default_factory=list)


_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("API_KEY", re.compile(r"\bsk-[A-Za-z0-9\-_]{16,}\b")),
    ("API_KEY", re.compile(r"\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("API_KEY", re.compile(r"\bAIza[0-9A-Za-z\-_]{30,}\b")),
    ("API_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")),
]

_EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_VN_PHONE_PATTERN = re.compile(
    r"(?<!\d)(?:\+84[.\-\s]?|0)(?:3|5|7|8|9)(?:[.\-\s]?\d){8}(?!\d)"
)
_TAX_CODE_PREFIX_RE = re.compile(
    r"(?i)(?:\bmst(?:\s+(?:mua|bán|bên\s*[ab]))?|\bmã\s*số\s*thuế|"
    r"\btax\s*(?:code|id|no\.?)?)\s*[:#\-]?\s*$"
)
_CARD_CANDIDATE_PATTERN = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_CCCD_CONTEXT_PATTERN = re.compile(
    r"(?i)(?:cccd|cmnd|căn cước|citizen\s*id|id\s*card)\s*[:#\-]?\s*(\d{12})\b"
)


def _passes_luhn(digits: str) -> bool:
    """Validate a candidate credit card number using the Luhn checksum."""
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        num = int(ch)
        if idx % 2 == 1:
            num *= 2
            if num > 9:
                num -= 9
        total += num
    return total % 10 == 0


def redact_pii_text(
    text: str,
    existing_mappings: dict[str, str] | None = None,
    counters: dict[str, int] | None = None,
) -> PiiScanResult:
    """Detect secrets and PII in text and replace them with reversible placeholders."""
    mappings = dict(existing_mappings) if existing_mappings else {}
    reverse_lookup = {val: key for key, val in mappings.items()}
    type_counts = dict(counters) if counters else {}
    detected_set: list[str] = []

    def _register(pii_type: str, raw_value: str) -> str:
        if pii_type not in detected_set:
            detected_set.append(pii_type)
        if raw_value in reverse_lookup:
            return reverse_lookup[raw_value]
        next_idx = type_counts.get(pii_type, 0) + 1
        type_counts[pii_type] = next_idx
        placeholder = f"<<{pii_type}_{next_idx}>>"
        mappings[placeholder] = raw_value
        reverse_lookup[raw_value] = placeholder
        return placeholder

    working = text

    for pii_type, pattern in _SECRET_PATTERNS:
        working = pattern.sub(lambda m, t=pii_type: _register(t, m.group(0)), working)

    def _card_replacer(match: re.Match[str]) -> str:
        raw = match.group(0).strip()
        digits = re.sub(r"[ -]", "", raw)
        if _passes_luhn(digits):
            return _register("CREDIT_CARD", raw)
        return match.group(0)

    working = _CARD_CANDIDATE_PATTERN.sub(_card_replacer, working)
    working = _EMAIL_PATTERN.sub(lambda m: _register("EMAIL", m.group(0)), working)

    def _phone_replacer(match: re.Match[str]) -> str:
        prefix = working[max(0, match.start() - 32) : match.start()]
        if _TAX_CODE_PREFIX_RE.search(prefix):
            return match.group(0)
        return _register("PHONE", match.group(0))

    working = _VN_PHONE_PATTERN.sub(_phone_replacer, working)

    def _cccd_replacer(match: re.Match[str]) -> str:
        full_match = match.group(0)
        cccd_digits = match.group(1)
        placeholder = _register("CCCD", cccd_digits)
        return full_match.replace(cccd_digits, placeholder)

    working = _CCCD_CONTEXT_PATTERN.sub(_cccd_replacer, working)

    if counters is not None:
        counters.clear()
        counters.update(type_counts)

    return PiiScanResult(
        redacted_text=working,
        mappings=mappings,
        detected_types=detected_set,
    )


def restore_pii_text(text: str, mappings: dict[str, str]) -> str:
    """Restore redacted placeholders back to original values in model output."""
    restored = text
    for placeholder, original in mappings.items():
        restored = restored.replace(placeholder, original)
    return restored
