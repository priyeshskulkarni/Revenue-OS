"""Ship-readiness checks: tests, lockfiles, pinned deps, CI, god files."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .models import Finding, make_finding
from .scanner import SourceReader, is_code_file

TEST_BASENAME_RE = re.compile(
    r"^(test_.*|.*_test|.*\.test|.*\.spec|.*_spec)\.(py|js|jsx|ts|tsx|mjs|cjs|kt|kts|java|go|rb|php|cs|rs|swift)$",
    re.IGNORECASE,
)
TEST_DIRS = {"tests", "test", "__tests__", "spec", "specs", "e2e", "testcases"}

MANIFEST_NAMES = {
    "requirements.txt", "pyproject.toml", "pipfile", "package.json", "go.mod",
    "cargo.toml", "pom.xml", "build.gradle", "build.gradle.kts", "composer.json", "gemfile",
}
LOCKFILE_NAMES = {
    "requirements.lock", "poetry.lock", "pipfile.lock", "uv.lock", "package-lock.json",
    "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock", "go.sum", "cargo.lock",
    "gradle.lockfile", "composer.lock", "gemfile.lock", "packages.lock.json",
}
CI_NAMES = {
    ".gitlab-ci.yml", "azure-pipelines.yml", ".travis.yml", "appveyor.yml",
    "bitbucket-pipelines.yml", "jenkinsfile", ".drone.yml",
}
REQ_OPTION_PREFIX = ("-r", "-e", "--", "-c", "-f", "-i", "--requirement", "--editable",
                     "--index-url", "--extra-index-url", "--find-links", "--trusted-host")
VCS_PREFIX = ("git+", "http://", "https://", "svn+", "hg+", "file:", ".", "/", "~")


def is_test_path(rel: str) -> bool:
    p = Path(rel)
    if TEST_BASENAME_RE.match(p.name):
        return True
    parts = {part.lower() for part in p.parts[:-1]}
    if parts & TEST_DIRS and is_code_file(rel):
        return True
    return False


def is_ci_path(rel: str) -> bool:
    low = rel.lower()
    name = Path(rel).name.lower()
    if low.startswith(".github/workflows/") and low.endswith((".yml", ".yaml")):
        return True
    if low.startswith(".circleci/") and low.endswith((".yml", ".yaml")):
        return True
    return name in CI_NAMES


def _manifest_root_score(rel: str) -> int:
    return len(Path(rel).parts)


def scan_readiness(
    reader: SourceReader,
    all_files: list[str],
    scanned_code_files: list[str],
    scanned_files: list[str] | None = None,
) -> list[Finding]:
    findings: list[Finding] = []
    code_files = [f for f in all_files if is_code_file(f)]
    if not code_files:
        return findings
    scanned_set = set(scanned_files) if scanned_files is not None else set(all_files)

    # --- Tests ------------------------------------------------------------------
    if not any(is_test_path(f) for f in all_files):
        findings.append(make_finding(
            "TEST-MISSING", ".", 1, "no test files found in repository"))

    # --- Manifests / lockfiles ---------------------------------------------------
    manifests = [f for f in all_files if Path(f).name.lower() in MANIFEST_NAMES]
    lockfiles = [f for f in all_files if Path(f).name.lower() in LOCKFILE_NAMES]

    if manifests:
        # A monorepo is covered if any lockfile exists; otherwise flag the root-most manifest.
        if not lockfiles:
            rootish = sorted(manifests, key=_manifest_root_score)[0]
            findings.append(make_finding(
                "LOCKFILE-MISSING", rootish, 1,
                f"dependency manifest present ({Path(rootish).name}) but no lockfile found"))

        # Unpinned requirements*.txt (only for files that were not excluded)
        for rel in manifests:
            if rel not in scanned_set:
                continue
            name = Path(rel).name.lower()
            if not (name.startswith("requirements") and name.endswith(".txt")):
                continue
            text = reader.text(rel)
            if text is None:
                continue
            for lineno, raw in enumerate(text.splitlines(), start=1):
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                low = line.lower()
                if low.startswith(REQ_OPTION_PREFIX) or low.startswith(VCS_PREFIX):
                    continue
                if "==" not in line and "===" not in line and "@" not in line:
                    # skip editable/path lines and environment markers only lines
                    findings.append(make_finding("DEP-UNPINNED", rel, lineno, line))

        # Unpinned package.json deps
        for rel in manifests:
            if rel not in scanned_set or Path(rel).name.lower() != "package.json":
                continue
            text = reader.text(rel)
            if text is None:
                continue
            try:
                data = json.loads(text)
            except (ValueError, TypeError):
                continue
            for section in ("dependencies", "devDependencies", "optionalDependencies"):
                deps = data.get(section)
                if not isinstance(deps, dict):
                    continue
                for dep, version in deps.items():
                    if not isinstance(version, str):
                        continue
                    v = version.strip()
                    if v in {"", "*", "latest"} or v.startswith(("^", "~", ">", "<", ">=", "<=")):
                        lineno = _find_package_json_line(text, dep, v)
                        findings.append(make_finding(
                            "DEP-UNPINNED", rel, lineno, f'"{dep}": "{version}"'))

    # --- CI ------------------------------------------------------------------------
    if not any(is_ci_path(f) for f in all_files):
        findings.append(make_finding(
            "CI-MISSING", ".", 1, "no CI workflow file found (.github/workflows, .gitlab-ci.yml, etc.)"))

    # --- God files -------------------------------------------------------------------
    for rel in scanned_code_files:
        text = reader.text(rel)
        if text is None:
            continue
        loc = len(text.splitlines())
        if loc > 500:
            findings.append(make_finding(
                "GOD-FILE", rel, 1, f"{loc} lines (>500)"))

    return findings


def _find_package_json_line(text: str, dep: str, version: str) -> int:
    needle = f'"{dep}"'
    for lineno, line in enumerate(text.splitlines(), start=1):
        if needle in line:
            return lineno
    return 1
