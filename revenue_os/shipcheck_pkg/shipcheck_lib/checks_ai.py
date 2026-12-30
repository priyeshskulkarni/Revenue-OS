"""AI/LLM production trap detection.

All checks are static heuristics and report the exact source line. They are
deliberately conservative: a finding is only emitted when the risky pattern is
visible in the call site / nearby lines.
"""

from __future__ import annotations

import re

from .models import Finding, make_finding
from .scanner import SourceReader

LLM_CALL_RE = re.compile(
    r"(\.chat\.completions\.create|\.responses\.create|\.messages\.create"
    r"|\.generate_content|ChatCompletion\.create|\.generateContent)\s*\("
)
TIMEOUT_RE = re.compile(r"\btimeout\b", re.IGNORECASE)
MAX_TOKEN_RE = re.compile(
    r"\b(max_tokens|max_output_tokens|max_completion_tokens|maxTokens|maxOutputTokens|max_new_tokens)\b",
    re.IGNORECASE,
)
JSON_PARSE_RE = re.compile(r"\b(?:json\.loads?|JSON\.parse)\s*\(")
LLM_HINT_RE = re.compile(
    r"(?i)\b(llm|gpt|openai|anthropic|claude|completion|choices|response|message|content|output|result|agent|model)\w*"
)
PROMPT_NAME_RE = re.compile(r"(?i)(prompt|system|instruction|template|messages?|content)")
PROMPT_DICT_RE = re.compile(r"(?i)['\"](role|content|prompt|system|instructions?)['\"]\s*:")
PROMPT_LHS_RE = re.compile(
    r"^\s*(?:export\s+)?(?:const|let|var)?\s*([A-Za-z_][\w.\[\]]*)\s*(?::[^=]+)?="
)
FSTRING_RE = re.compile(r"\b[fF][\"']")
USER_TOKEN_RE = re.compile(r"(?i)\b(user|input|query|request|message|content|name|text|comment|ticket)\b")


def _is_comment(stripped: str) -> bool:
    return stripped.startswith("#") or stripped.startswith("//") or stripped.startswith("*")


def _extract_call_block(lines: list[str], start_idx: int) -> str:
    """Collect a call expression starting on start_idx, balancing parentheses."""
    line = lines[start_idx]
    paren = line.find("(")
    if paren < 0:
        return line
    balance = 0
    block: list[str] = []
    for idx in range(start_idx, min(len(lines), start_idx + 30)):
        chunk = lines[idx]
        block.append(chunk)
        segment = chunk[paren:] if idx == start_idx else chunk
        for ch in segment:
            if ch == "(":
                balance += 1
            elif ch == ")":
                balance -= 1
                if balance <= 0:
                    return "\n".join(block)
    return "\n".join(block)


def _inside_try_python(lines: list[str], idx: int) -> bool:
    current = lines[idx]
    cur_indent = len(current) - len(current.lstrip())
    for j in range(idx - 1, max(-1, idx - 20), -1):
        prev = lines[j]
        if not prev.strip() or _is_comment(prev.strip()):
            continue
        ind = len(prev) - len(prev.lstrip())
        if ind < cur_indent:
            stripped = prev.strip()
            return stripped.startswith("try") and stripped.rstrip().endswith(":")
    return False


def _inside_try_js(lines: list[str], idx: int) -> bool:
    for j in range(max(0, idx - 10), idx):
        stripped = lines[j].strip()
        if re.match(r"^try\s*\{", stripped):
            return True
    return False


def scan_ai(reader: SourceReader, code_files: list[str]) -> list[Finding]:
    findings: list[Finding] = []
    for rel in code_files:
        text = reader.text(rel)
        if text is None:
            continue
        low = rel.lower()
        is_py = low.endswith(".py")
        is_js = low.endswith((".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte"))
        lines = text.splitlines()

        for idx, line in enumerate(lines):
            lineno = idx + 1
            stripped = line.strip()
            if not stripped or _is_comment(stripped):
                continue

            # --- LLM calls: timeout + max tokens --------------------------------
            m = LLM_CALL_RE.search(line)
            if m:
                block = _extract_call_block(lines, idx)
                if TIMEOUT_RE.search(block) is None:
                    findings.append(make_finding("AI-NO-TIMEOUT", rel, lineno, stripped))
                if MAX_TOKEN_RE.search(block) is None:
                    findings.append(make_finding("AI-NO-MAXTOKENS", rel, lineno, stripped))

            # --- JSON parsing of model output ------------------------------------
            if JSON_PARSE_RE.search(line):
                context = "\n".join(lines[max(0, idx - 3): idx + 1])
                has_hint = LLM_HINT_RE.search(context) is not None
                if has_hint:
                    guarded = _inside_try_python(lines, idx) if is_py else (
                        _inside_try_js(lines, idx) if is_js else False
                    )
                    if not guarded:
                        findings.append(make_finding("AI-UNVALIDATED-JSON", rel, lineno, stripped))

            # --- Prompt interpolation --------------------------------------------
            fstring_interp = bool(FSTRING_RE.search(line)) and "{" in line and "}" in line
            backtick_interp = "`" in line and "${" in line
            concat_interp = (
                ('"' in line or "'" in line) and "+" in line and USER_TOKEN_RE.search(line) is not None
            )
            if fstring_interp or backtick_interp or concat_interp:
                lhs = PROMPT_LHS_RE.match(line)
                var_name = lhs.group(1) if lhs else ""
                prompt_target = (
                    (bool(var_name) and PROMPT_NAME_RE.search(var_name) is not None)
                    or PROMPT_DICT_RE.search(line) is not None
                )
                if prompt_target:
                    findings.append(make_finding("AI-PROMPT-INTERPOLATION", rel, lineno, stripped))

    return findings
