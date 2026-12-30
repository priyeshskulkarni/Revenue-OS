"""Security sink detection: CORS, eval/exec, shell=True, SQL, Docker root, DEBUG."""

from __future__ import annotations

import re

from .models import Finding, make_finding
from .scanner import SourceReader, is_code_file, is_dockerfile

CORS_RE = re.compile(
    r"(?i)(access-control-allow-origin['\"]?\s*[:=]\s*['\"]\*['\"]"
    r"|\borigins?\s*[:=]\s*['\"]\*['\"]"
    r"|allow_origins\s*=\s*\[[^\]]*['\"]\*['\"]"
    r"|cors\s*\([^)]*['\"]\*['\"])"
)
EVAL_RE = re.compile(r"(?<![\w.])(eval|exec)\s*\(")
SUBPROCESS_RE = re.compile(r"(?<![\w.])(subprocess\.(?:run|Popen|call|check_call|check_output)\s*\(|os\.(?:system|popen)\s*\()")
SHELL_TRUE_RE = re.compile(r"\bshell\s*=\s*True\b")
DEBUG_TRUE_RE = re.compile(r"\b(?:DEBUG|debug)\s*=\s*True\b")
SQL_KEYWORD_RE = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE|DROP|ALTER|WHERE|FROM)\b", re.IGNORECASE)
PY_SQL_CALL_RE = re.compile(r"(?i)(?:execute|executemany|raw|query|sql)\s*\(\s*")
FORMAT_CALL_RE = re.compile(r"\.format\s*\(")
PARAM_TAIL_RE = re.compile(r",\s*\(")
JS_QUERY_RE = re.compile(r"(?i)(?:query|execute)\s*\(\s*")
JS_INTERP_RE = re.compile(r"`[^`]*\$\{[^}]*\}[^`]*`")
JS_CONCAT_RE = re.compile(r"['\"][^'\"]*['\"]\s*\+|\+\s*['\"]")

DOCKER_USER_RE = re.compile(r"^\s*USER\s+(\S+)", re.IGNORECASE)
DOCKER_FROM_RE = re.compile(r"^\s*FROM\s+\S+", re.IGNORECASE)


def _is_comment(stripped: str) -> bool:
    return stripped.startswith("#") or stripped.startswith("//") or stripped.startswith("*")


def _inside_string_at(line: str, pos: int) -> bool:
    """True when pos falls inside a single-line quoted literal."""
    quote = None
    i = 0
    limit = min(pos, len(line))
    while i < limit:
        ch = line[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in ('"', "'"):
            quote = ch
        i += 1
    return quote is not None


def _is_sql_line(line: str) -> bool:
    """True when a DB call line interpolates values instead of binding params."""
    if SQL_KEYWORD_RE.search(line) is None:
        return False
    if re.search(r"\bf[\"']", line) or re.search(r"\bF[\"']", line):
        return True
    if FORMAT_CALL_RE.search(line):
        return True
    if "%" in line and ("execute" in line.lower() or "query" in line.lower()):
        return True
    # JS template literal inside query/execute
    if JS_INTERP_RE.search(line):
        return True
    # "..." + user_input
    if re.search(r"['\"]\s*\+", line):
        after_plus = line.split("+", 1)[1]
        # ignore safe second-argument binding like execute(sql, (a, b))
        if not PARAM_TAIL_RE.search(after_plus):
            return True
    return False


def scan_security(reader: SourceReader, code_files: list[str], all_files: list[str]) -> list[Finding]:
    findings: list[Finding] = []

    for rel in code_files:
        text = reader.text(rel)
        if text is None:
            continue
        is_py = rel.lower().endswith(".py")
        lines = text.splitlines()
        in_docstring = False
        for idx, line in enumerate(lines):
            lineno = idx + 1
            stripped = line.strip()
            if is_py:
                triple = line.count('"""') + line.count("'''")
                if in_docstring:
                    if triple % 2 == 1:
                        in_docstring = False
                    continue
                if triple % 2 == 1:
                    in_docstring = True
                    continue
            if not stripped or _is_comment(stripped):
                continue

            if CORS_RE.search(line):
                findings.append(make_finding("WEB-CORS-WILDCARD", rel, lineno, stripped))

            eval_match = EVAL_RE.search(line)
            if eval_match and "def " not in stripped:
                if not _inside_string_at(line, eval_match.start()):
                    findings.append(make_finding("CODE-EVAL", rel, lineno, stripped))

            if SUBPROCESS_RE.search(line):
                block = line
                if not SHELL_TRUE_RE.search(line):
                    for nxt in lines[idx + 1: idx + 6]:
                        block += " " + nxt
                        if SHELL_TRUE_RE.search(nxt):
                            break
                if SHELL_TRUE_RE.search(block):
                    findings.append(make_finding("CODE-SHELL-TRUE", rel, lineno, stripped))

            if is_py and PY_SQL_CALL_RE.search(line):
                call_part = line[PY_SQL_CALL_RE.search(line).start():]
                if _is_sql_line(call_part):
                    findings.append(make_finding("SQL-INJECTION", rel, lineno, stripped))

            if not is_py and JS_QUERY_RE.search(line) and SQL_KEYWORD_RE.search(line):
                call_part = line[JS_QUERY_RE.search(line).start():]
                if JS_INTERP_RE.search(call_part) or JS_CONCAT_RE.search(call_part):
                    findings.append(make_finding("SQL-INJECTION", rel, lineno, stripped))

            if DEBUG_TRUE_RE.search(line):
                findings.append(make_finding("DEBUG-TRUE", rel, lineno, stripped))

    # Dockerfile checks
    for rel in all_files:
        if not is_dockerfile(rel):
            continue
        text = reader.text(rel)
        if text is None:
            continue
        lines = text.splitlines()
        if not any(DOCKER_FROM_RE.search(l) for l in lines):
            continue
        user_lines = [(i + 1, l.strip()) for i, l in enumerate(lines) if DOCKER_USER_RE.search(l)]
        if not user_lines:
            findings.append(make_finding(
                "DOCKER-ROOT", rel, 1,
                "no USER directive; container runs as root by default"))
        else:
            last_line_no, last_user = user_lines[-1]
            user_val = DOCKER_USER_RE.search(last_user).group(1).split(":")[0].lower()
            if user_val in {"root", "0"}:
                findings.append(make_finding("DOCKER-ROOT", rel, last_line_no, last_user))

    return findings
