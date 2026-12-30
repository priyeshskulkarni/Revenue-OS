"""Data models, rule metadata, and scoring for shipcheck."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2}
SEVERITY_WEIGHT = {"critical": 18, "high": 9, "medium": 4}
SEVERITY_LABEL = {
    "critical": "CRITICAL",
    "high": "HIGH",
    "medium": "MEDIUM",
}
# Maximum number of findings per rule that count toward the score.
# All findings are still listed in the report.
RULE_DEDUCTION_CAP = 2


@dataclass(frozen=True)
class Rule:
    rule_id: str
    title: str
    severity: str  # critical | high | medium
    category: str  # Secrets | Security | AI/LLM Production | Ship Readiness
    risk: str
    fix: str
    hours: float


RULES: dict[str, Rule] = {}


def _rule(rule_id: str, title: str, severity: str, category: str,
          risk: str, fix: str, hours: float) -> None:
    RULES[rule_id] = Rule(rule_id, title, severity, category, risk, fix, hours)


# --- Secrets -----------------------------------------------------------------
_rule("SEC-OPENAI", "OpenAI API key committed in source", "critical", "Secrets",
      "A leaked OpenAI key lets anyone run inference on your bill and can exhaust quota or expose data.",
      "Revoke the key in the OpenAI dashboard, remove it from git history, load it from a secret manager or env var, and rotate.", 0.5)
_rule("SEC-ANTHROPIC", "Anthropic API key committed in source", "critical", "Secrets",
      "A leaked Anthropic key gives an attacker paid access to Claude and your prompts.",
      "Revoke the key in the Anthropic console, purge it from git history, move it to a secret manager, and rotate.", 0.5)
_rule("SEC-GEMINI", "Google Gemini / AI API key committed in source", "critical", "Secrets",
      "A leaked Google API key can be abused for paid Gemini calls or other enabled Google services.",
      "Restrict the key by API and HTTP referrer in Google Cloud, rotate it, and load it from env or a secret manager.", 0.5)
_rule("SEC-AWS", "AWS access key ID committed in source", "critical", "Secrets",
      "A leaked AWS key can lead to full cloud account compromise and unexpected spend.",
      "Deactivate the key in AWS IAM immediately, review CloudTrail for abuse, rotate, and use IAM roles instead of static keys.", 0.5)
_rule("SEC-STRIPE", "Stripe live secret key committed in source", "critical", "Secrets",
      "A leaked Stripe live key allows charges, refunds, and customer-data access.",
      "Roll the key in the Stripe dashboard, remove it from git history, and use restricted keys stored in a secret manager.", 0.5)
_rule("SEC-TWILIO", "Twilio account SID committed in source", "critical", "Secrets",
      "A leaked Twilio SID plus auth token allows toll fraud and SMS/voice abuse on your account.",
      "Rotate the Twilio auth token, remove the SID from source, and store credentials in a secret manager.", 0.5)
_rule("SEC-GITHUB", "GitHub token committed in source", "critical", "Secrets",
      "A leaked GitHub token can expose private repositories and allow unauthorized pushes.",
      "Revoke the token on GitHub, review audit logs, and replace it with a fine-grained token stored outside the repo.", 0.5)
_rule("SEC-ENV-COMMITTED", ".env file committed to the repository", "critical", "Secrets",
      "Committed .env files usually contain production credentials and are indexed by attackers scanning public repos.",
      "Remove the .env file from git history, add it to .gitignore, publish only .env.example with placeholder names, and rotate all values.", 0.5)

# --- Security ----------------------------------------------------------------
_rule("WEB-CORS-WILDCARD", "CORS allows any origin (*)", "high", "Security",
      "Wildcard CORS lets any website call your API with the user's cookies and read the response.",
      "Replace '*' with an explicit allow-list of trusted origins, and keep credentials disabled for public endpoints.", 0.5)
_rule("CODE-EVAL", "Dynamic code execution via eval()/exec()", "high", "Security",
      "eval/exec on untrusted input gives an attacker arbitrary code execution inside your process.",
      "Replace eval/exec with an explicit parser, allow-list, or a safe library (ast.literal_eval, JSON, dispatch table).", 0.5)
_rule("CODE-SHELL-TRUE", "Shell command built with shell=True / os.system", "high", "Security",
      "Shell interpretation turns user-controlled arguments into command injection and remote code execution.",
      "Pass an argument list with shell=False, use subprocess.run([...], check=True), and validate input against an allow-list.", 0.75)
_rule("SQL-INJECTION", "SQL query built by string interpolation", "critical", "Security",
      "Interpolating input into SQL allows an attacker to read, alter, or delete your database.",
      "Use parameterized queries (placeholders + bound params) or an ORM; never format user input into SQL text.", 1.0)
_rule("DOCKER-ROOT", "Container runs as root", "high", "Security",
      "A root container that gets compromised gives the attacker root inside the container and a wider path to the host.",
      "Add a non-root USER to the Dockerfile, drop Linux capabilities, and run the app as an unprivileged account.", 0.25)
_rule("DEBUG-TRUE", "Hardcoded debug mode enabled", "medium", "Security",
      "Debug mode leaks stack traces and environment details, and Flask debug mode exposes an interactive console.",
      "Read DEBUG from an environment variable with a secure default of False, and never enable it in production.", 0.25)

# --- AI/LLM production traps -------------------------------------------------
_rule("AI-NO-TIMEOUT", "LLM API call has no timeout", "high", "AI/LLM Production",
      "A stalled provider call blocks the request or worker, causing timeouts, stuck queues, and worse user latency.",
      "Pass timeout=<seconds> on every LLM call (or set it on the client) and handle TimeoutError with a fallback or retry.", 0.5)
_rule("AI-NO-MAXTOKENS", "LLM API call has no max_tokens limit", "medium", "AI/LLM Production",
      "Unbounded completions can return huge outputs, spike cost, and overflow downstream context or storage.",
      "Set max_tokens / max_output_tokens on every call and cap output length in code.", 0.25)
_rule("AI-UNVALIDATED-JSON", "LLM output parsed as JSON without a guard", "medium", "AI/LLM Production",
      "Models often return malformed or wrapped JSON; unguarded parsing crashes requests or accepts unexpected fields.",
      "Wrap json.loads/JSON.parse in try/except plus schema validation (Pydantic/Zod), and retry or fall back on failure.", 0.5)
_rule("AI-PROMPT-INTERPOLATION", "Prompt built by string interpolation of input", "medium", "AI/LLM Production",
      "Interpolated user text can override system instructions (prompt injection) and change tool or data behavior.",
      "Keep instructions static, put user content in a separate message, delimit and escape it, and add output guardrails for tool use.", 1.5)

# --- Ship readiness ----------------------------------------------------------
_rule("TEST-MISSING", "No automated tests found", "high", "Ship Readiness",
      "Without tests, every change risks regressions and clients have no proof that a fix is safe to ship.",
      "Add a test runner and at least smoke tests for the critical path, then gate merges on a green CI run.", 12.0)
_rule("LOCKFILE-MISSING", "Dependency manifest without a lockfile", "medium", "Ship Readiness",
      "Unpinned transitive dependencies make builds non-reproducible and can break production without a code change.",
      "Commit a lockfile (package-lock.json, poetry.lock, uv.lock, requirements.lock, go.sum) and install from it in CI.", 1.0)
_rule("DEP-UNPINNED", "Dependencies are not pinned to exact versions", "medium", "Ship Readiness",
      "Range or bare dependency specs let a fresh install pull a different version than the one tested.",
      "Pin exact versions (== in requirements.txt, exact versions in package.json) and update them through lockfile refreshes.", 0.5)
_rule("CI-MISSING", "No CI workflow found", "medium", "Ship Readiness",
      "Without CI, lint and tests are optional and regressions reach production unnoticed.",
      "Add a CI workflow (GitHub Actions or equivalent) that runs tests and lint on every push and pull request.", 0.5)
_rule("GOD-FILE", "Large file (>500 LOC) mixing many responsibilities", "medium", "Ship Readiness",
      "God files are hard to test, review, and change, and they hide bugs from new contributors.",
      "Split the file by responsibility into smaller modules, add tests around the extracted pieces, and keep files under 500 lines.", 4.0)


@dataclass
class Finding:
    rule: str
    severity: str
    category: str
    title: str
    path: str
    line: int
    snippet: str
    risk: str
    fix: str
    hours: float

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AuditResult:
    target: str
    name: str
    generated_at: str
    score: int
    grade: str
    findings: list[Finding]
    counts: dict[str, int]
    hours: float
    files_scanned: int
    loc_scanned: int
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["findings"] = [f.to_dict() for f in self.findings]
        return data


def make_finding(rule_id: str, path: str, line: int, snippet: str) -> Finding:
    rule = RULES[rule_id]
    return Finding(
        rule=rule.rule_id,
        severity=rule.severity,
        category=rule.category,
        title=rule.title,
        path=path,
        line=max(1, int(line)),
        snippet=snippet.strip()[:180],
        risk=rule.risk,
        fix=rule.fix,
        hours=rule.hours,
    )


def grade_for_score(score: int) -> str:
    if score >= 90:
        return "Ship-ready"
    if score >= 75:
        return "Needs work"
    if score >= 50:
        return "At risk"
    return "Not ship-ready"


def score_findings(findings: list[Finding]) -> tuple[int, dict[str, int], float]:
    counts = {"critical": 0, "high": 0, "medium": 0}
    per_rule: dict[str, int] = {}
    for f in findings:
        counts[f.severity] = counts.get(f.severity, 0) + 1
        per_rule[f.rule] = per_rule.get(f.rule, 0) + 1

    deduction = 0
    for rule_id, count in per_rule.items():
        weight = SEVERITY_WEIGHT[RULES[rule_id].severity]
        deduction += weight * min(count, RULE_DEDUCTION_CAP)

    score = max(0, min(100, 100 - deduction))
    hours = round(sum(f.hours for f in findings), 2)
    return score, counts, hours
