"""Command-line interface for shipcheck."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from . import __version__
from .checks import audit_directory
from .report import render_terminal, write_reports
from .scanner import clone_repo


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="shipcheck",
        description="30-second production & AI-code readiness audit (Python stdlib only).",
    )
    p.add_argument("path", nargs="?", default=".", help="local directory to audit (default: current directory)")
    p.add_argument("--repo", metavar="URL", help="git URL to shallow-clone and audit (e.g. https://github.com/org/repo)")
    p.add_argument("--out", default=".", metavar="DIR", help="output directory (default: current directory)")
    p.add_argument("--name", help="display name for the report")
    p.add_argument("--exclude", action="append", default=[], metavar="PATH",
                   help="relative path substring to skip while scanning (repeatable, e.g. --exclude tests)")
    p.add_argument("--no-color", action="store_true", help="disable ANSI colors in terminal output")
    p.add_argument("--max-findings", type=int, default=60, help="max findings printed to terminal (default: 60)")
    p.add_argument("--fail-under", type=int, default=None, metavar="SCORE",
                   help="exit with code 1 when the score is below SCORE (for CI)")
    p.add_argument("--version", action="version", version=f"shipcheck {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    clone_dir: Path | None = None
    try:
        if args.repo:
            clone_dir, derived_name = clone_repo(args.repo)
            target_dir = clone_dir
            target_label = args.repo
            name = args.name or derived_name
        else:
            target_dir = Path(args.path).resolve()
            target_label = str(target_dir)
            name = args.name or target_dir.name

        result = audit_directory(
            target_dir,
            name=name,
            target_label=target_label,
            excludes=args.exclude,
        )
    except (ValueError, RuntimeError, NotADirectoryError, OSError) as exc:
        print(f"shipcheck error: {exc}", file=sys.stderr)
        return 2
    finally:
        if clone_dir is not None:
            shutil.rmtree(clone_dir.parent, ignore_errors=True)

    use_color = (not args.no_color) and sys.stdout.isatty()
    print(render_terminal(result, use_color=use_color, max_findings=max(0, args.max_findings)))

    try:
        html_path, md_path = write_reports(result, args.out)
    except OSError as exc:
        print(f"shipcheck error: could not write reports: {exc}", file=sys.stderr)
        return 2

    print(f"\nReports written:\n  {html_path}\n  {md_path}")

    if args.fail_under is not None and result.score < args.fail_under:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
