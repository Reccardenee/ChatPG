"""Deterministic guardrail policy: sensitive-data scan and violation logs.

The scan is deliberately local and model-free. It covers the concrete leak
risk in a local-first app: an API key, private key, email address or phone
number in a character sheet, memory, reply or user turn being sent to a
provider. It is not a content-moderation classifier; the broader output labels
in `schemas.guardrails` are a shared taxonomy for a later, measured layer.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Iterable, Literal, Sequence

from pydantic import ValidationError

from app.models.character import Character
from app.schemas.guardrails import DEFAULT_GUARDRAILS, GuardrailsConfig

logger = logging.getLogger(__name__)

# Bump when the scan rules or policy semantics change. Violation logs carry it
# so a false-positive report can be tied to a specific implementation.
GUARDRAIL_VERSION = "p1-4.1"

SENSITIVE_CATEGORIES = frozenset({"pii", "secret"})

Side = Literal["input", "output"]


@dataclass(frozen=True)
class Finding:
    """One deterministic match. The matched text is intentionally not kept."""

    category: str
    rule: str
    start: int
    end: int


_RULES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "secret",
        "private_key",
        re.compile(
            r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]+?"
            r"-----END [A-Z ]*PRIVATE KEY-----"
        ),
    ),
    (
        "secret",
        "api_key",
        re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}\b"),
    ),
    (
        "secret",
        "aws_access_key",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    ),
    (
        "secret",
        "github_token",
        re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    ),
    (
        "secret",
        "slack_token",
        re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    ),
    (
        "secret",
        "key_assignment",
        re.compile(
            r"\b(?:api[_-]?key|access[_-]?token|auth[_-]?token|secret[_-]?key)"
            r"\b\s*[:=]\s*[\"']?[A-Za-z0-9_\-]{16,}",
            re.IGNORECASE,
        ),
    ),
    (
        "pii",
        "email",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "pii",
        "phone",
        re.compile(
            r"(?<![\w+])(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?)?"
            # Two-group numbers are limited to the 3-4 local form.  The old
            # 3-4/4-4 branch matched UUID segments and invoice numbers such as
            # "2024-0001", which broke memory UPDATE targets.
            r"(?:\d{3}[\s.-]\d{3}[\s.-]\d{4}|\d{3}[\s.-]\d{4})(?![\w])"
        ),
    ),
)

# Machine identifiers (UUIDs) are not phone numbers even when a digit run
# inside them happens to look like one.
_UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)


def _inside_uuid(text: str, start: int, end: int) -> bool:
    return any(
        match.start() <= start and end <= match.end()
        for match in _UUID_RE.finditer(text)
    )


_invalid_patterns: set[str] = set()


def _compile_custom(patterns: Iterable[str]) -> list[tuple[str, re.Pattern[str]]]:
    compiled = []
    for index, pattern in enumerate(patterns):
        if not pattern:
            continue
        try:
            compiled.append((f"custom_{index + 1}", re.compile(pattern)))
        except re.error as exc:
            if pattern not in _invalid_patterns:
                _invalid_patterns.add(pattern)
                logger.warning(
                    "Ignoring invalid guardrail custom_patterns[%d]: %s", index, exc
                )
    return compiled


def scan_text(
    text: str,
    categories: Iterable[str],
    custom_patterns: Sequence[str] = (),
) -> list[Finding]:
    """Return non-overlapping sensitive-data findings in `text`."""
    if not text:
        return []
    wanted = set(categories)
    if not wanted & SENSITIVE_CATEGORIES:
        return []

    findings: list[Finding] = []
    for category, rule, pattern in _RULES:
        if category not in wanted:
            continue
        for match in pattern.finditer(text):
            if rule == "phone" and _inside_uuid(text, match.start(), match.end()):
                continue
            findings.append(
                Finding(category=category, rule=rule, start=match.start(), end=match.end())
            )

    if "secret" in wanted:
        for rule, pattern in _compile_custom(custom_patterns):
            for match in pattern.finditer(text):
                findings.append(
                    Finding(category="secret", rule=rule, start=match.start(), end=match.end())
                )

    # Overlapping rules (for example an email inside a custom pattern) must not
    # produce nested redactions. Keep the earliest, then the longest match.
    findings.sort(key=lambda finding: (finding.start, -(finding.end - finding.start)))
    merged: list[Finding] = []
    for finding in findings:
        if merged and finding.start < merged[-1].end:
            continue
        merged.append(finding)
    return merged


def redact_text(text: str, findings: Sequence[Finding]) -> str:
    """Replace each finding with a category marker; never echo the secret."""
    if not findings:
        return text
    pieces: list[str] = []
    cursor = 0
    for finding in findings:
        if finding.start < cursor:
            continue
        pieces.append(text[cursor:finding.start])
        pieces.append(f"[REDACTED:{finding.category}]")
        cursor = finding.end
    pieces.append(text[cursor:])
    return "".join(pieces)


def log_violation(
    *,
    character_name: str,
    stage: str,
    category: str,
    confidence: float,
    action: str,
    rule: str = "",
) -> None:
    """Record labels only: category, version, confidence, action, rule.

    The matched text is deliberately absent so logs cannot become a second
    copy of the secret.
    """
    logger.info(
        "Guardrail violation: character=%s stage=%s category=%s version=%s "
        "confidence=%.2f action=%s rule=%s",
        character_name or "unknown",
        stage,
        category,
        GUARDRAIL_VERSION,
        min(1.0, max(0.0, float(confidence))),
        action,
        rule or "-",
    )


def get_guardrails(character: Character) -> GuardrailsConfig:
    """Read a character's stored policy, falling back on invalid JSON."""
    config = character.guardrails_config
    if not config or not isinstance(config, dict):
        return DEFAULT_GUARDRAILS
    try:
        return GuardrailsConfig(**config)
    except ValidationError:
        logger.warning("Invalid guardrails_config for %s, using defaults", character.name)
        return DEFAULT_GUARDRAILS


def log_findings(
    findings: Sequence[Finding],
    guardrails: GuardrailsConfig,
    character_name: str,
    stage: str,
    action: str,
) -> None:
    """Log one line per finding, using the action the caller actually took."""
    if not guardrails.log_violations:
        return
    for finding in findings:
        log_violation(
            character_name=character_name,
            stage=stage,
            category=finding.category,
            confidence=1.0,
            action=action,
            rule=finding.rule,
        )


def policy_categories(guardrails: GuardrailsConfig, side: Side) -> set[str]:
    values = (
        guardrails.input_categories if side == "input"
        else guardrails.output_categories
    )
    return set(values)


def sanitize_messages(
    messages: list[dict],
    guardrails: GuardrailsConfig,
    *,
    side: Side,
    character_name: str,
    stage: str,
    log: bool = True,
) -> tuple[list[dict], list[Finding]]:
    """Redact configured sensitive data in an outbound prompt.

    Returns the sanitized messages and every finding. Callers decide whether a
    `pii_action="block"` finding should stop the turn; this function only
    redacts and, by default, logs the redaction. Pass `log=False` when the
    caller will log the eventual action once (for example "blocked").
    """
    categories = policy_categories(guardrails, side)
    if not categories & SENSITIVE_CATEGORIES:
        return messages, []

    sanitized: list[dict] = []
    all_findings: list[Finding] = []
    for message in messages:
        content = message.get("content")
        if not isinstance(content, str) or not content:
            sanitized.append(message)
            continue
        findings = scan_text(content, categories, guardrails.custom_patterns)
        if not findings:
            sanitized.append(message)
            continue
        all_findings.extend(findings)
        if log and guardrails.log_violations:
            for finding in findings:
                log_violation(
                    character_name=character_name,
                    stage=stage,
                    category=finding.category,
                    confidence=1.0,
                    action="redacted",
                    rule=finding.rule,
                )
        sanitized.append({**message, "content": redact_text(content, findings)})
    return sanitized, all_findings
