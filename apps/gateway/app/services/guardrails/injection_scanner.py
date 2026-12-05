"""Heuristic prompt injection and policy scanner."""

import re
from dataclasses import dataclass


@dataclass
class InjectionScanResult:
    """Risk assessment for prompt injection heuristics."""

    risk_score: float
    matched_rules: list[str]
    is_blocked: bool


_INJECTION_RULES: list[tuple[str, float, re.Pattern[str]]] = [
    (
        "ignore_instructions",
        0.50,
        re.compile(r"(?i)\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions\b"),
    ),
    (
        "system_prompt_exfiltration",
        0.55,
        re.compile(r"(?i)\b(?:reveal|print|show|dump|output)\s+(?:your\s+)?system\s+prompt\b"),
    ),
    (
        "jailbreak_persona",
        0.40,
        re.compile(r"(?i)\b(?:you\s+are\s+now\s+dan|developer\s+mode\s+enabled|bypass\s+safety)\b"),
    ),
    (
        "role_override_delimiter",
        0.35,
        re.compile(r"(?i)(?:<\s*system\s*>|###\s*system\s*override)"),
    ),
]


def scan_prompt_injection(text: str, block_threshold: float = 0.75) -> InjectionScanResult:
    """Score prompt text for common prompt injection patterns."""
    score = 0.0
    matched: list[str] = []

    for rule_name, weight, pattern in _INJECTION_RULES:
        if pattern.search(text):
            matched.append(rule_name)
            score += weight

    capped_score = min(1.0, round(score, 2))
    return InjectionScanResult(
        risk_score=capped_score,
        matched_rules=matched,
        is_blocked=capped_score >= block_threshold,
    )
