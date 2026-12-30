"""Security controls: SSRF guard, False-Positive Firewall, secret masking, and send caps."""
from __future__ import annotations

import ipaddress
import re
import socket
from typing import Any
from urllib.parse import urlparse

SECRET_PATTERNS = [
    re.compile(r"sk-(?:proj-|ant-api\d*-)?[A-Za-z0-9_-]{16,}"),
    re.compile(r"sk_(?:live|test)_[A-Za-z0-9]{16,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"\bAC[0-9a-fA-F]{32}\b"),
]

# Paths & patterns that commonly trigger false positives on static scanners
FP_PATH_SUBSTRINGS = (
    "/tests/",
    "/test/",
    "\\tests\\",
    "\\test\\",
    "/__tests__/",
    "/fixtures/",
    "/fixture/",
    "/testdata/",
    "credential-masking",
    "secret-list.test",
    ".test.",
    ".spec.",
    "test_",
    "_test.py",
    "/mocks/",
    "/mock/",
)

FP_SNIPPET_SUBSTRINGS = (
    "maps.googleapis.com/maps/api/js",
    "urbnGoogleMapsApiReady",
    "fake(",
    "example-key",
    "YOUR_API_KEY",
    "placeholder",
    "dummy",
)

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def mask_secrets(text: str) -> str:
    """Ensure no raw secret-shaped token is ever written to logs, UI, or drafts."""
    if not text:
        return ""
    masked = text
    for pat in SECRET_PATTERNS:
        masked = pat.sub(lambda m: m.group(0)[:6] + "…" + m.group(0)[-4:], masked)
    return masked


def contains_raw_secret(text: str) -> bool:
    if not text:
        return False
    return any(pat.search(text) for pat in SECRET_PATTERNS)


def validate_email(email: str) -> bool:
    return bool(email and EMAIL_RE.match(email.strip()))


def validate_public_url(url: str) -> tuple[bool, str]:
    """Strict SSRF prevention for the in-app web explorer & contact fetcher."""
    raw = (url or "").strip()
    if not raw:
        return False, "URL is empty"
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        return False, "Only http:// and https:// URLs are permitted"
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "Missing hostname"
    if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"} or host.endswith(".local") or host.endswith(".internal"):
        return False, "Localhost and internal hosts are blocked by SSRF guard"
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        # Allow offline test validation of syntactically public hostnames if DNS unavailable?
        # Safer: fail closed for network fetch!
        return False, f"Cannot resolve hostname: {host}"
    for info in infos:
        addr = info[4][0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            return False, f"Blocked non-public IP address ({addr}) by SSRF guard"
    return True, raw


def filter_shipcheck_findings(findings: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """False-Positive Firewall: strips noisy test/fixture/doc hits before outreach drafting."""
    verified: list[dict[str, Any]] = []
    stripped = 0
    for item in findings:
        path = str(item.get("path", "")).replace("\\", "/")
        rule = str(item.get("rule", ""))
        snippet = str(item.get("snippet", ""))
        severity = str(item.get("severity", "")).lower()

        path_lower = ("/" + path.lstrip("/")).lower()
        # 1. Strip test/fixture/mock files completely
        if any(tok in path_lower for tok in FP_PATH_SUBSTRINGS):
            stripped += 1
            continue
        # 2. Strip known non-secret public Maps keys / fake placeholders
        if any(tok.lower() in snippet.lower() for tok in FP_SNIPPET_SUBSTRINGS):
            stripped += 1
            continue
        # 3. Strip noisy low-signal package.json semver / god-file / generic error f-strings
        if rule in {"DEP-UNPINNED", "GOD-FILE", "AI-PROMPT-INTERPOLATION"}:
            stripped += 1
            continue
        # 4. Strip JS/TS `exec({` helper calls misclassified as Python exec()
        if rule == "CODE-EVAL" and path_lower.endswith((".ts", ".tsx")) and "exec({" in snippet:
            stripped += 1
            continue
        # 5. Keep verified critical / high / meaningful medium production issues
        if severity in {"critical", "high"} or rule in {"AI-UNVALIDATED-JSON", "SEC-ENV-COMMITTED"}:
            clean = dict(item)
            clean["snippet"] = mask_secrets(snippet)
            verified.append(clean)
        else:
            stripped += 1

    return verified, stripped


def sanitize_untrusted_text(text: str, max_len: int = 800) -> str:
    """Neutralize control chars and cap untrusted external issue/web text."""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", str(text or ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return mask_secrets(cleaned[:max_len])
