"""Report renderers: terminal scorecard, standalone HTML, Markdown summary."""

from __future__ import annotations

import html
from pathlib import Path

from .models import SEVERITY_ORDER, AuditResult, Finding

SEV_COLORS = {"critical": "\033[91m", "high": "\033[93m", "medium": "\033[96m"}
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
GREEN = "\033[92m"


def _bar(score: int, width: int = 24) -> str:
    filled = round(width * score / 100)
    return "#" * filled + "." * (width - filled)


def _score_color(score: int, use_color: bool) -> str:
    if not use_color:
        return ""
    if score >= 90:
        return GREEN
    if score >= 75:
        return "\033[93m"
    return "\033[91m"


def _loc(f: Finding) -> str:
    return f"{f.path}:{f.line}"


def _ordered_findings(result: AuditResult) -> list[Finding]:
    return sorted(
        result.findings,
        key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), f.category, f.rule, f.path, f.line),
    )


# --------------------------------------------------------------------------- #
# Terminal
# --------------------------------------------------------------------------- #

def render_terminal(result: AuditResult, *, use_color: bool = True, max_findings: int = 60) -> str:
    c = use_color
    bold, dim, reset = (BOLD, DIM, RESET) if c else ("", "", "")
    color = _score_color(result.score, c)
    out: list[str] = []
    rule_line = "=" * 62
    out.append(f"{bold}{rule_line}{reset}")
    out.append(f"{bold}  SHIPCHECK — Production & AI-Code Readiness Audit{reset}")
    out.append(f"{bold}{rule_line}{reset}")
    out.append(f"  Project : {result.name}")
    out.append(f"  Target  : {result.target}")
    out.append(f"  Scanned : {result.files_scanned} files, {result.loc_scanned} LOC")
    out.append(f"  When    : {result.generated_at}")
    out.append("")
    out.append(f"  {bold}SHIP-READINESS SCORE: {color}{result.score}/100{reset}  [{result.grade}]")
    out.append(f"  {color}[{_bar(result.score)}]{reset}")
    out.append("")
    out.append(
        f"  Critical: {result.counts.get('critical', 0):<3}  "
        f"High: {result.counts.get('high', 0):<3}  "
        f"Medium: {result.counts.get('medium', 0):<3}  "
        f"Est. fix: {result.hours:g} h"
    )
    out.append("")

    findings = _ordered_findings(result)
    if not findings:
        out.append(f"  {GREEN if c else ''}No issues found by the enabled checks.{reset}")
    else:
        out.append(f"  {bold}Findings{reset}")
        for idx, f in enumerate(findings):
            if idx >= max_findings:
                out.append(f"  {dim}… and {len(findings) - max_findings} more — see the HTML report.{reset}")
                break
            sev = f.severity.upper()
            sev_col = SEV_COLORS.get(f.severity, "") if c else ""
            out.append("")
            out.append(
                f"  {sev_col}[{sev}]{reset} {bold}{f.rule}{reset}  {f.title}"
            )
            out.append(f"     {dim}{_loc(f)}{reset}  {f.snippet}")
            out.append(f"     {dim}Risk:{reset} {f.risk}")
            out.append(f"     {dim}Fix :{reset} {f.fix}  ({f.hours:g} h)")
    out.append("")
    out.append(f"{dim}  Heuristic static checks. Verify before sharing externally.{reset}")
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# Markdown
# --------------------------------------------------------------------------- #

def _md_cell(text: str, limit: int = 140) -> str:
    clean = str(text).replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()
    if len(clean) > limit:
        clean = clean[: limit - 1].rstrip() + "…"
    return clean


def render_markdown(result: AuditResult, top: int = 12) -> str:
    findings = _ordered_findings(result)
    lines: list[str] = []
    lines.append(f"# Ship-Readiness Audit — {result.name}")
    lines.append("")
    lines.append(f"**Ship-Readiness Score: {result.score}/100 ({result.grade})**")
    lines.append("")
    lines.append(f"- Target: `{result.target}`")
    lines.append(f"- Scanned: {result.files_scanned} files / {result.loc_scanned} LOC")
    lines.append(f"- Generated: {result.generated_at}")
    lines.append(
        f"- Findings: {result.counts.get('critical', 0)} critical, "
        f"{result.counts.get('high', 0)} high, {result.counts.get('medium', 0)} medium"
    )
    lines.append(f"- Estimated fix effort: {result.hours:g} hours")
    lines.append("")

    if not findings:
        lines.append("No issues were found by the checks that ran.")
        return "\n".join(lines) + "\n"

    lines.append("## Top issues (exact file:line)")
    lines.append("")
    lines.append("| Severity | Issue | Location | Business risk | Est. h |")
    lines.append("|---|---|---|---|---|")
    for f in findings[:top]:
        sev = f.severity.upper()
        issue = f"**{f.rule}** — {_md_cell(f.title)}"
        loc = f"`{_loc(f)}`"
        risk = _md_cell(f.risk)
        lines.append(f"| {sev} | {issue} | {loc} | {risk} | {f.hours:g} |")
    if len(findings) > top:
        lines.append("")
        lines.append(f"_{len(findings) - top} more findings are listed in `audit_report.html`._")

    lines.append("")
    lines.append("## Suggested next step")
    lines.append("")
    lines.append(
        "Fix the critical items first (secrets, SQL injection), then high items "
        "(shell/CORS/LLM timeouts, tests), then medium polish. "
        f"Estimated {result.hours:g} hours to a clean baseline."
    )
    lines.append("")
    lines.append("---")
    lines.append("_Generated by shipcheck — static heuristics; validate each finding before external use._")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- #
# HTML
# --------------------------------------------------------------------------- #

def _e(text: object) -> str:
    return html.escape(str(text), quote=True)


def _finding_card(f: Finding) -> str:
    return f"""
      <article class="finding sev-{_e(f.severity)}" data-severity="{_e(f.severity)}">
        <div class="finding-top">
          <span class="badge badge-{_e(f.severity)}">{_e(f.severity.upper())}</span>
          <span class="rule">{_e(f.rule)}</span>
          <span class="hours">{f.hours:g} h</span>
        </div>
        <h3>{_e(f.title)}</h3>
        <p class="loc"><code>{_e(_loc(f))}</code></p>
        <pre class="snippet"><code>{_e(f.snippet)}</code></pre>
        <p class="label">Business risk</p>
        <p class="text">{_e(f.risk)}</p>
        <p class="label">Fix</p>
        <p class="text">{_e(f.fix)}</p>
      </article>"""


def render_html(result: AuditResult) -> str:
    findings = _ordered_findings(result)
    counts = result.counts
    cards = "\n".join(_finding_card(f) for f in findings)
    if not findings:
        cards = '<p class="empty">No issues were found by the enabled checks.</p>'

    css = """
:root{--bg:#0b1020;--panel:#131a2e;--panel2:#0f1526;--text:#e8edf8;--muted:#9aa8c7;--line:#26314f;
--critical:#ff5d6c;--high:#ffb020;--medium:#38bdf8;--ok:#34d399;--accent:#7c5cff;--code:#070b16}
[data-theme="light"]{--bg:#f4f6fb;--panel:#ffffff;--panel2:#f8fafc;--text:#141a2a;--muted:#5b6785;--line:#dfe5f1;
--critical:#c81e3a;--high:#a15c00;--medium:#0369a1;--ok:#047857;--accent:#5b3df5;--code:#0f172a}
*{box-sizing:border-box}body{margin:0;font-family:Inter,Segoe UI,Roboto,Helvetica,Arial,sans-serif;background:var(--bg);color:var(--text);line-height:1.5}
.wrap{max-width:1120px;margin:0 auto;padding:28px 20px 60px}
header{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap;margin-bottom:22px}
.brand{font-size:13px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);font-weight:700}
h1{font-size:28px;margin:6px 0 4px} .meta{color:var(--muted);font-size:13px}
.toggle{background:var(--panel);border:1px solid var(--line);color:var(--text);border-radius:10px;padding:8px 12px;cursor:pointer;font-size:13px}
.grid{display:grid;grid-template-columns:1.15fr 1fr;gap:16px;margin-bottom:18px}
@media(max-width:800px){.grid{grid-template-columns:1fr}}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:18px 20px}
.score-row{display:flex;align-items:center;gap:18px;flex-wrap:wrap}
.score{font-size:52px;font-weight:800;line-height:1}
.score small{font-size:20px;color:var(--muted);font-weight:600}
.grade{font-size:14px;color:var(--muted);margin-top:4px}
.bar{height:10px;background:var(--panel2);border:1px solid var(--line);border-radius:99px;overflow:hidden;margin-top:14px}
.bar>div{height:100%;background:linear-gradient(90deg,var(--critical),var(--high),var(--ok));border-radius:99px}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:16px}
.stat{background:var(--panel2);border:1px solid var(--line);border-radius:12px;padding:10px 12px}
.stat b{display:block;font-size:22px}.stat span{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em}
.stat.c b{color:var(--critical)}.stat.h b{color:var(--high)}.stat.m b{color:var(--medium)}
.kv{display:grid;grid-template-columns:110px 1fr;gap:6px 12px;font-size:13px;margin-top:8px}
.kv dt{color:var(--muted)}.kv dd{margin:0;overflow-wrap:anywhere}
.filters{display:flex;gap:8px;flex-wrap:wrap;margin:22px 0 12px}
.chip{background:var(--panel);border:1px solid var(--line);color:var(--text);border-radius:99px;padding:6px 12px;font-size:12px;cursor:pointer}
.chip.active{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent) inset}
.findings{display:grid;gap:12px}
.finding{background:var(--panel);border:1px solid var(--line);border-left:5px solid var(--line);border-radius:14px;padding:16px 18px}
.finding.sev-critical{border-left-color:var(--critical)}.finding.sev-high{border-left-color:var(--high)}.finding.sev-medium{border-left-color:var(--medium)}
.finding-top{display:flex;align-items:center;gap:10px;font-size:12px}
.badge{padding:2px 8px;border-radius:99px;font-weight:700;letter-spacing:.05em}
.badge-critical{background:color-mix(in srgb,var(--critical) 18%,transparent);color:var(--critical)}
.badge-high{background:color-mix(in srgb,var(--high) 18%,transparent);color:var(--high)}
.badge-medium{background:color-mix(in srgb,var(--medium) 18%,transparent);color:var(--medium)}
.rule{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;color:var(--muted)}
.hours{margin-left:auto;color:var(--muted)}
.finding h3{margin:9px 0 4px;font-size:16px}.loc{margin:0 0 9px;font-size:12.5px}
code{font-family:ui-monospace,SFMono-Regular,Consolas,monospace}
.loc code{color:var(--accent);font-weight:600;background:var(--panel2);padding:2px 6px;border-radius:6px}
.snippet{background:var(--code);color:#d7e2ff;border-radius:10px;padding:10px 12px;overflow-x:auto;font-size:12.5px;margin:0 0 10px;border:1px solid var(--line)}
[data-theme="light"] .snippet{color:#e2e8f0}
.label{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);margin:8px 0 2px}
.text{margin:0;font-size:13.5px;color:var(--text)}
.empty{color:var(--muted)}
footer{margin-top:26px;color:var(--muted);font-size:12px}
.hidden{display:none}
"""
    js = """
(function(){
  var root=document.documentElement;
  var saved=null; try{saved=localStorage.getItem('shipcheck-theme')}catch(e){}
  if(saved){root.setAttribute('data-theme',saved)}
  else if(window.matchMedia&&window.matchMedia('(prefers-color-scheme: light)').matches){root.setAttribute('data-theme','light')}
  var btn=document.getElementById('theme-toggle');
  btn.addEventListener('click',function(){
    var cur=root.getAttribute('data-theme')==='light'?'dark':'light';
    root.setAttribute('data-theme',cur);
    try{localStorage.setItem('shipcheck-theme',cur)}catch(e){}
  });
  var chips=document.querySelectorAll('.chip');
  chips.forEach(function(chip){
    chip.addEventListener('click',function(){
      chips.forEach(function(c){c.classList.remove('active')});
      chip.classList.add('active');
      var want=chip.getAttribute('data-filter');
      document.querySelectorAll('.finding').forEach(function(card){
        var sev=card.getAttribute('data-severity');
        card.classList.toggle('hidden', want!=='all' && sev!==want);
      });
    });
  });
})();
"""
    total = len(findings)
    top_action = findings[0].rule if findings else "—"

    return f"""<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ship-Readiness Audit — {_e(result.name)}</title>
<style>{css}</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <div class="brand">shipcheck · production &amp; AI-code audit</div>
      <h1>{_e(result.name)}</h1>
      <div class="meta">Audit target: {_e(result.target)}</div>
    </div>
    <button class="toggle" id="theme-toggle" type="button">Light / Dark</button>
  </header>

  <section class="grid">
    <div class="panel">
      <div class="score-row">
        <div>
          <div class="score">{result.score}<small>/100</small></div>
          <div class="grade">{_e(result.grade)}</div>
        </div>
      </div>
      <div class="bar"><div style="width:{result.score}%"></div></div>
      <div class="stats">
        <div class="stat c"><b>{counts.get('critical', 0)}</b><span>Critical</span></div>
        <div class="stat h"><b>{counts.get('high', 0)}</b><span>High</span></div>
        <div class="stat m"><b>{counts.get('medium', 0)}</b><span>Medium</span></div>
      </div>
    </div>
    <div class="panel">
      <dl class="kv">
        <dt>Generated</dt><dd>{_e(result.generated_at)}</dd>
        <dt>Files scanned</dt><dd>{result.files_scanned}</dd>
        <dt>Lines scanned</dt><dd>{result.loc_scanned}</dd>
        <dt>Findings</dt><dd>{total}</dd>
        <dt>Est. fix effort</dt><dd>{result.hours:g} hours</dd>
        <dt>Top rule</dt><dd>{_e(top_action)}</dd>
      </dl>
    </div>
  </section>

  <div class="filters">
    <button class="chip active" type="button" data-filter="all">All ({total})</button>
    <button class="chip" type="button" data-filter="critical">Critical ({counts.get('critical', 0)})</button>
    <button class="chip" type="button" data-filter="high">High ({counts.get('high', 0)})</button>
    <button class="chip" type="button" data-filter="medium">Medium ({counts.get('medium', 0)})</button>
  </div>

  <section class="findings">
{cards}
  </section>

  <footer>
    Generated by shipcheck. These are static heuristic findings; confirm each one in the running system
    before sharing or acting on it.
  </footer>
</div>
<script>{js}</script>
</body>
</html>
"""


def write_reports(result: AuditResult, out_dir: str | Path) -> tuple[Path, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    html_path = out / "audit_report.html"
    md_path = out / "audit_summary.md"
    html_path.write_text(render_html(result), encoding="utf-8")
    md_path.write_text(render_markdown(result), encoding="utf-8")
    return html_path, md_path
