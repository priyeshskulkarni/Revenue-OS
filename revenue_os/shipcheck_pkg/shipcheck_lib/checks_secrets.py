"""Secret and committed-.env detection."""

from __future__ import annotations

import re
from pathlib import Path

from .models import Finding, make_finding
from .scanner import SourceReader

PLACEHOLDER_RE = re.compile(
    r"(xxx+|your[_-]?|example|placeholder|changeme|change[_-]?me|replace[_-]?me|"
    r"insert[_-]?|dummy|fake|sample|test[_-]?key|redacted|todo|\.\.\.|<[^>]+>)",
    re.IGNORECASE,
)

# Order matters: more specific prefixes first.
SECRET_PATTERNS: list[tuple[str, re.Pattern[str], bool]] = [
    # (rule id, pattern, skip_if_starts_with_other_provider)
    ("SEC-ANTHROPIC", re.compile(r"\bsk-ant-(?:api\d+-)?[A-Za-z0-9_-]{20,}\b"), False),
    ("SEC-OPENAI", re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{24,}\b"), True),
    ("SEC-STRIPE", re.compile(r"\b(?:sk|rk)_live_[0-9A-Za-z]{16,}\b"), False),
    ("SEC-GEMINI", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"), False),
    ("SEC-AWS", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), False),
    ("SEC-TWILIO", re.compile(r"\bAC[0-9a-fA-F]{32}\b"), False),
    ("SEC-GITHUB", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})\b"), False),
]

ENV_EXEMPT_SUFFIXES = ("example", "sample", "template", "dist", "default", "schema")


def mask_secret(token: str) -> str:
    if len(token) <= 10:
        return "*" * len(token)
    return token[:6] + "…" + token[-4:]


def redact_snippet(line: str, token: str) -> str:
    return line.strip().replace(token, mask_secret(token))[:180]


def scan_secrets(reader: SourceReader, files: list[str]) -> list[Finding]:
    findings: list[Finding] = []
    for rel in files:
        text = reader.text(rel)
        if text is None:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            for rule_id, pattern, skip_other in SECRET_PATTERNS:
                for match in pattern.finditer(line):
                    token = match.group(0)
                    if skip_other and token.startswith("sk-ant-"):
                        continue
                    if PLACEHOLDER_RE.search(token) or re.search(r"(.)\1{7,}", token):
                        continue
                    snippet = redact_snippet(line, token)
                    findings.append(make_finding(rule_id, rel, lineno, snippet))
    return findings


def scan_committed_env(all_files: list[str], reader: SourceReader) -> list[Finding]:
    findings: list[Finding] = []
    for rel in all_files:
        name = Path(rel).name.lower()
        if not (name == ".env" or name.startswith(".env.")):
            continue
        parts = name.split(".")
        if len(parts) > 2 and parts[-1] in ENV_EXEMPT_SUFFIXES:
            continue
        if name in {".env.example", ".env.sample", ".env.template"}:
            continue
        text = reader.text(rel)
        if text is None:
            continue
        first_line = 0
        has_assignment = False
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if "=" in stripped and stripped.split("=", 1)[1].strip():
                has_assignment = True
                if not first_line:
                    first_line = lineno
                break
        if has_assignment:
            snippet = "committed .env file with key=value entries (values hidden)"
            findings.append(make_finding("SEC-ENV-COMMITTED", rel, first_line or 1, snippet))
    return findings
