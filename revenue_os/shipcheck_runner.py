"""In-process sandboxed shipcheck static auditor runner with False-Positive Firewall.

Runs shipcheck_lib directly in-process (zero Python subprocess spawn), so it works
identically in dev mode AND inside a frozen PyInstaller Revenue_OS.exe.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from .config import at_root, load_settings
from .db import connect, log_event, utc_now
from .security import filter_shipcheck_findings
from .shipcheck_pkg.shipcheck_lib.checks import audit_directory
from .shipcheck_pkg.shipcheck_lib.report import write_reports
from .shipcheck_pkg.shipcheck_lib.scanner import clone_repo


def _slugify(repo_url: str) -> str:
    cleaned = repo_url.rstrip("/").split("/")[-2:]
    slug = "-".join(cleaned) if len(cleaned) == 2 else repo_url
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", slug).strip("-").lower()[:60] or "repo"


def _finding_to_dict(f: Any) -> dict[str, Any]:
    return {
        "severity": str(getattr(f, "severity", "medium")).lower(),
        "rule": str(getattr(f, "rule", "STATIC-CHECK")),
        "title": str(getattr(f, "title", "")),
        "path": str(getattr(f, "path", "")),
        "line": int(getattr(f, "line", 1) or 1),
        "snippet": str(getattr(f, "snippet", getattr(f, "title", "")))[:200],
        "risk": str(getattr(f, "risk", "")),
        "hours": str(getattr(f, "hours", "0.5")),
    }


def run_shipcheck_audit(repo_url: str, lead_id: int | None = None, timeout: int | None = None) -> dict[str, Any]:
    """Shallow-clone a public repo URL into an ephemeral temp dir, audit in-process, write HTML/MD reports."""
    cfg = load_settings()
    wait_s = int(timeout or cfg.get("audit_timeout_seconds", 55))
    reports_root = at_root(cfg["reports_dir"])
    slug = _slugify(repo_url)
    out_dir = reports_root / f"audit-{slug}"
    out_dir.mkdir(parents=True, exist_ok=True)

    clone_dir: Path | None = None
    try:
        clone_dir, derived_name = clone_repo(repo_url, timeout=wait_s)
        result = audit_directory(
            clone_dir,
            name=derived_name,
            target_label=repo_url,
            excludes=[],
        )
        html_path, md_path = write_reports(result, out_dir)
    finally:
        if clone_dir is not None:
            shutil.rmtree(clone_dir.parent, ignore_errors=True)

    summary_md = md_path.read_text(encoding="utf-8", errors="replace") if md_path.is_file() else ""
    score = int(result.score)
    raw_findings = [_finding_to_dict(f) for f in result.findings]
    verified, stripped = filter_shipcheck_findings(raw_findings)
    rel_html = f"audit-{slug}/audit_report.html" if html_path.is_file() else ""

    if lead_id is not None:
        with connect() as conn:
            row = conn.execute("SELECT stage FROM leads WHERE id=?", (lead_id,)).fetchone()
            next_stage = "audited" if (row and row["stage"] == "discovered") else (row["stage"] if row else "audited")
            conn.execute(
                """UPDATE leads SET
                    audit_score=?, audit_report_rel=?, verified_findings_json=?,
                    stripped_fp_count=?, stage=?, updated_at=?
                   WHERE id=?""",
                (
                    score,
                    rel_html,
                    json.dumps(verified[:25], ensure_ascii=False),
                    stripped,
                    next_stage,
                    utc_now(),
                    lead_id,
                ),
            )

    log_event(
        "auditor",
        "shipcheck_completed",
        f"{repo_url} -> score={score}/100, verified={len(verified)}, stripped_fp={stripped}",
    )
    return {
        "repo_url": repo_url,
        "score": score,
        "raw_count": len(raw_findings),
        "verified_count": len(verified),
        "stripped_fp_count": stripped,
        "verified_findings": verified[:15],
        "report_rel": rel_html,
        "summary_md": summary_md[:4000],
    }
