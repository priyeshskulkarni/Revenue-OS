"""Orchestrate all shipcheck checks over a directory."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .checks_ai import scan_ai
from .checks_readiness import is_test_path, scan_readiness
from .checks_secrets import scan_committed_env, scan_secrets
from .checks_security import scan_security
from .models import (
    SEVERITY_ORDER,
    AuditResult,
    Finding,
    grade_for_score,
    score_findings,
)
from .scanner import (
    SourceReader,
    apply_excludes,
    collect_files,
    is_code_file,
    is_scannable_text,
)


def sort_findings(findings: list[Finding]) -> list[Finding]:
    return sorted(
        findings,
        key=lambda f: (
            SEVERITY_ORDER.get(f.severity, 9),
            f.category,
            f.rule,
            f.path,
            f.line,
        ),
    )


def audit_directory(
    root: str | Path,
    *,
    name: str | None = None,
    target_label: str | None = None,
    excludes: list[str] | None = None,
    generated_at: str | None = None,
) -> AuditResult:
    root_path = Path(root).resolve()
    if not root_path.is_dir():
        raise NotADirectoryError(f"not a directory: {root_path}")

    all_files = collect_files(root_path)
    scanned_all = apply_excludes(all_files, excludes)
    reader = SourceReader(root_path)

    text_files = [f for f in scanned_all if is_scannable_text(f)]
    code_files = [f for f in text_files if is_code_file(f)]
    # Test files still get secret-scanned, but production-trap checks skip them.
    prod_code_files = [f for f in code_files if not is_test_path(f)]

    findings: list[Finding] = []
    # Secrets: scan every scannable text file (code, config, .env, docs, CI).
    findings += scan_secrets(reader, text_files)
    findings += scan_committed_env(scanned_all, reader)
    # Security sinks + Dockerfile checks (production code only).
    findings += scan_security(reader, prod_code_files, scanned_all)
    # AI/LLM production traps (production code only).
    findings += scan_ai(reader, prod_code_files)
    # Readiness uses the full inventory so excluded test dirs still count as tests.
    findings += scan_readiness(reader, all_files, prod_code_files, scanned_all)

    findings = sort_findings(findings)
    score, counts, hours = score_findings(findings)

    loc_scanned = 0
    for rel in text_files:
        text = reader.text(rel)
        if text is not None:
            loc_scanned += len(text.splitlines())

    stamp = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    resolved_name = name or root_path.name
    return AuditResult(
        target=target_label or str(root_path),
        name=resolved_name,
        generated_at=stamp,
        score=score,
        grade=grade_for_score(score),
        findings=findings,
        counts=counts,
        hours=hours,
        files_scanned=len(text_files),
        loc_scanned=loc_scanned,
        extra={"excludes": list(excludes or [])},
    )
