"""The 9 dedicated, real-execution revenue agents powering Revenue_OS."""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta, timezone
from typing import Any

from .browser_service import explore_url
from .config import NO_WINDOW, at_root, bundle_path, find_gh_exe, is_paused, load_profile, load_settings
from .db import (
    compute_live_analysis,
    connect,
    create_task,
    list_bounties,
    list_drafts,
    list_leads,
    log_event,
    revenue_summary,
    upsert_lead,
    utc_now,
)
from .email_service import auto_send_approved_queue, create_draft, smtp_configured, sync_imap_inbox
from .security import sanitize_untrusted_text
from .shipcheck_runner import run_shipcheck_audit

AGENT_META: dict[str, dict[str, Any]] = {
    "orchestrator": {
        "id": "orchestrator",
        "name": "Nova",
        "title": "Orchestrator",
        "role": "Mission Commander · $5,000/mo Campaign Director",
        "zone": "Command",
        "color": "#38bdf8",
        "avatar": "/assets/avatar_orchestrator.jpg?v=cute",
        "speech_idle": "Tracking $5,000/mo target and specialist telemetry.",
        "speech_work": "Dispatching multi-agent revenue sprint across 8 desks.",
    },
    "scout": {
        "id": "scout",
        "name": "Radar",
        "title": "Lead Scout",
        "role": "All-Stack Startup, SaaS, AI, Web3 & Mobile Repo Discovery",
        "zone": "Zone 1 · Auto",
        "color": "#22d3ee",
        "avatar": "/assets/avatar_scout.jpg?v=cute",
        "speech_idle": "Ready to scan active startups across all tech stacks.",
        "speech_work": "Scanning GitHub API across SaaS, AI, Web3, Security & Mobile…",
    },
    "auditor": {
        "id": "auditor",
        "name": "Shield",
        "title": "Bug Auditor",
        "role": "Sandboxed shipcheck AST Scanner + False-Positive Firewall",
        "zone": "Zone 1 · Sandbox",
        "color": "#10b981",
        "avatar": "/assets/avatar_auditor.jpg?v=cute",
        "speech_idle": "Standing by to audit repos with shipcheck.",
        "speech_work": "Running static AST scan & stripping false positives…",
    },
    "bounty": {
        "id": "bounty",
        "name": "Hunter",
        "title": "Bounty Hunter",
        "role": "All-Category Bug Bounty Scanner (OSS, Security, Web3 & Paid Issues)",
        "zone": "Zone 1 · Auto",
        "color": "#f59e0b",
        "avatar": "/assets/avatar_bounty.jpg?v=cute",
        "speech_idle": "Monitoring paid OSS, security, web3 & app bug bounties.",
        "speech_work": "Scanning global GitHub bounty labels, Opire, Boss.dev & Expensify…",
    },
    "contacts": {
        "id": "contacts",
        "name": "Pulse",
        "title": "Contact Enricher",
        "role": "Public Org Metadata & Company Contact Resolver",
        "zone": "Zone 1 · Public",
        "color": "#a855f7",
        "avatar": "/assets/avatar_contacts.jpg?v=cute",
        "speech_idle": "Ready to verify public founder/company contacts.",
        "speech_work": "Resolving public GitHub org & website contact emails…",
    },
    "drafter": {
        "id": "drafter",
        "name": "Quill",
        "title": "Pitch Drafter",
        "role": "Evidence-Backed 120-Word Email & $1.5K–$4K Scope Writer",
        "zone": "Zone 1 · Drafts",
        "color": "#60a5fa",
        "avatar": "/assets/avatar_drafter.jpg?v=cute",
        "speech_idle": "Waiting for audited leads to draft custom pitches.",
        "speech_work": "Drafting verified file:line outreach & sprint scopes…",
    },
    "email": {
        "id": "email",
        "name": "Mercury",
        "title": "Email & Outreach Ops",
        "role": "Human-Gated Approval Queue, Gmail Studio & Inbox Sync",
        "zone": "Zone 2 · Gate",
        "color": "#ec4899",
        "avatar": "/assets/avatar_email.jpg?v=cute",
        "speech_idle": "Enforcing ≤15/day send cap & human approval gate.",
        "speech_work": "Checking inbox replies & staging approved outbox…",
    },
    "scheduler": {
        "id": "scheduler",
        "name": "Chrono",
        "title": "CRM & Follow-Up",
        "role": "Pipeline Stages, 3-Day Follow-Ups & Upwork/HN Cadence",
        "zone": "Zone 2 · CRM",
        "color": "#fbbf24",
        "avatar": "/assets/avatar_scheduler.jpg?v=cute",
        "speech_idle": "Keeping follow-ups & Jan 1–4 Q1 milestones on track.",
        "speech_work": "Scheduling follow-ups & updating deal velocity…",
    },
    "analytics": {
        "id": "analytics",
        "name": "Oracle",
        "title": "Analytics & Guardian",
        "role": "Tool Health, Security Audit Trail & Daily $5K Digest",
        "zone": "Zone 3 · Vault",
        "color": "#2dd4bf",
        "avatar": "/assets/avatar_analytics.jpg?v=cute",
        "speech_idle": "Watching security boundaries & revenue progress.",
        "speech_work": "Verifying tool health & compiling revenue digest…",
    },
}


def _run_gh(args: list[str], timeout: int = 18) -> tuple[bool, Any]:
    try:
        proc = subprocess.run(
            [find_gh_exe(), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            creationflags=NO_WINDOW,
        )
    except FileNotFoundError:
        return False, "GitHub CLI (gh) is not installed on PATH"
    except subprocess.TimeoutExpired:
        return False, "GitHub CLI request timed out"
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout or "gh command failed").strip()[:260]
    try:
        return True, json.loads(proc.stdout)
    except Exception:
        return True, proc.stdout.strip()


def run_scout(query_topic: str = "all") -> tuple[str, str, dict[str, Any]]:
    """Agent 2 — Multi-vertical GitHub API discovery across SaaS, AI, Security, Web3, Backend & Mobile."""
    if is_paused():
        return "blocked", "Paused via PAUSE_ALL kill-switch", {}
    cfg = load_settings()
    s_min = int(cfg.get("scout_star_min", 50))
    s_max = int(cfg.get("scout_star_max", 3000))
    max_new = int(cfg.get("max_leads_per_scout", 10))
    since = (datetime.now(timezone.utc) - timedelta(days=10)).strftime("%Y-%m-%d")
    allowed_langs = {l.lower() for l in cfg.get("scout_languages", ["python", "typescript", "javascript", "go", "rust", "kotlin", "solidity"])}

    topic_clean = (query_topic or "all").strip().lower()
    queries = (
        ["saas", "ai agent", "api", "security"]
        if topic_clean in {"all", "*", ""}
        else [topic_clean]
    )

    items: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    last_err = ""
    per_q = max(6, 16 // len(queries))
    for qt in queries:
        q = f"{qt} stars:{s_min}..{s_max} pushed:>{since} archived:false fork:false"
        ok, data = _run_gh(["api", f"search/repositories?q={q.replace(' ', '+')}&sort=updated&per_page={per_q}"])
        if not ok or not isinstance(data, dict):
            last_err = str(data)
            continue
        for repo in data.get("items") or []:
            fn = repo.get("full_name", "")
            if fn and fn not in seen_names:
                seen_names.add(fn)
                items.append(repo)

    if not items and last_err:
        return "blocked", f"GitHub API unavailable: {last_err}", {"error": last_err}

    added = []
    skipped = 0
    with connect() as conn:
        existing_repos = {r["repo_full_name"] for r in conn.execute("SELECT repo_full_name FROM leads WHERE repo_full_name IS NOT NULL").fetchall()}

    for repo in items:
        if len(added) >= max_new:
            break
        full_name = repo.get("full_name", "")
        homepage = (repo.get("homepage") or "").strip()
        desc = (repo.get("description") or "").lower()
        lang = (repo.get("language") or "").lower()
        if not full_name or full_name in existing_repos:
            skipped += 1
            continue
        if lang not in allowed_langs:
            skipped += 1
            continue
        if not homepage or any(w in desc for w in ("awesome", "tutorial", "course", "roadmap", "template", "boilerplate", "cheatsheet")):
            skipped += 1
            continue

        issue_num, issue_url, issue_title = None, "", ""
        i_ok, i_data = _run_gh(["api", f"repos/{full_name}/issues?state=open&per_page=5"], timeout=10)
        if i_ok and isinstance(i_data, list):
            real_issues = [i for i in i_data if isinstance(i, dict) and "pull_request" not in i]
            if real_issues:
                top = real_issues[0]
                issue_num = top.get("number")
                issue_url = top.get("html_url", "")
                issue_title = sanitize_untrusted_text(top.get("title", ""), 160)

        high_ticket = any(k in desc for k in ("security", "agent", "platform", "cloud", "database", "payment", "enterprise", "voice", "protocol", "sdk"))
        lead = upsert_lead(
            {
                "repo_full_name": full_name,
                "name": repo.get("name", full_name),
                "url": repo.get("html_url", ""),
                "website": homepage,
                "stack": f"{repo.get('language') or 'Full-Stack'} · Startup",
                "stars": int(repo.get("stargazers_count") or 0),
                "channel": "GitHub Startup",
                "open_issue_num": issue_num,
                "open_issue_url": issue_url,
                "open_issue_title": issue_title,
                "hook": f"#{issue_num} {issue_title}" if issue_num else sanitize_untrusted_text(repo.get("description", ""), 140),
                "deal_usd": 2500 if high_ticket else 1500,
                "stage": "discovered",
            }
        )
        added.append(lead["repo_full_name"])

    log_event("scout", "scout_completed", f"Topic={topic_clean}: added {len(added)} leads across all stacks (skipped {skipped})")
    if not added:
        return "idle", f"Checked {len(items)} repos ({topic_clean}); all {skipped} tracked or filtered", {"checked": len(items), "added": []}
    return "completed", f"Discovered {len(added)} multi-stack commercial startup leads", {"added": added, "skipped": skipped}


def run_auditor(lead_id: int | None = None) -> tuple[str, str, dict[str, Any]]:
    """Agent 3 — Runs embedded shipcheck.py + False-Positive Firewall on next unaudited lead."""
    if is_paused():
        return "blocked", "Paused via PAUSE_ALL kill-switch", {}
    target = None
    leads = list_leads(100)
    if lead_id is not None:
        target = next((l for l in leads if l["id"] == lead_id), None)
    else:
        target = next((l for l in leads if l["audit_score"] is None and l["url"].startswith("https://github.com/")), None)
    if not target:
        return "idle", "All GitHub leads already audited with shipcheck", {}
    try:
        res = run_shipcheck_audit(target["url"], lead_id=target["id"])
    except Exception as exc:
        return "failed", f"Audit failed for {target['name']}: {exc}", {"lead_id": target["id"]}
    return (
        "completed",
        f"Audited {target['name']}: {res['score']}/100 ({res['verified_count']} verified, {res['stripped_fp_count']} FP stripped)",
        res,
    )


def run_bounty() -> tuple[str, str, dict[str, Any]]:
    """Agent 4 — Multi-source live bug bounty scanner across ALL languages, repos & paid labels."""
    if is_paused():
        return "blocked", "Paused via PAUSE_ALL kill-switch", {}
    since = (datetime.now(timezone.utc) - timedelta(days=14)).strftime("%Y-%m-%d")
    queries = [
        ("Expensify/Upwork", f"repo:Expensify/App+is:issue+is:open+label:External+created:>{since}", "Upwork -> Wise/Payoneer", "MEDIUM"),
        ("GitHub Bounty Label", f"is:issue+is:open+label:bounty+comments:<6+created:>{since}", "Direct / Maintainer Payout", "LOW"),
        ("Opire / Paid Reward", f"is:issue+is:open+label:reward+comments:<6+created:>{since}", "Opire / Platform (verify India rail)", "HIGH"),
        ("Boss.dev / USD Issue", f"is:issue+is:open+\"bounty\"+\"USD\"+comments:<6+created:>{since}", "Verify repo payout rail", "MEDIUM"),
    ]

    added = 0
    checked_sources = 0
    now = utc_now()
    import re as _re

    with connect() as conn:
        for src_name, q, default_rail, default_friction in queries:
            ok, data = _run_gh(["api", f"search/issues?q={q}&sort=created&order=desc&per_page=6"], timeout=14)
            if not ok or not isinstance(data, dict):
                continue
            checked_sources += 1
            for item in data.get("items") or []:
                num = item.get("number")
                title = sanitize_untrusted_text(item.get("title", ""), 200)
                comments = int(item.get("comments") or 0)
                html_url = item.get("html_url", "")
                if not num or not html_url or comments > 6:
                    continue
                low_title = title.lower()
                # Skip noisy unfunded proposal threads & alert mirrors
                if "proposal" in low_title or "bounty-alert" in html_url.lower():
                    continue
                parts = html_url.replace("https://github.com/", "").split("/")
                repo_name = "/".join(parts[:2]) if len(parts) >= 2 else src_name
                key = f"{repo_name}#{num}"
                m_usd = _re.search(r"\$\s*(\d{2,5})", title)
                payout = int(m_usd.group(1)) if m_usd else (175 if repo_name == "Expensify/App" else 250)
                rail = "Opire (Stripe Connect — check India!)" if "opire" in low_title else default_rail
                friction = "HIGH" if "stripe" in rail.lower() else default_friction
                score = min(10, (8 if payout >= 500 else 6) - (1 if comments >= 4 else 0) - (2 if friction == "HIGH" else 0))
                cur = conn.execute(
                    """INSERT OR IGNORE INTO bounties(
                        issue_key, repo, issue_num, title, url, payout_usd,
                        payout_rail, india_friction, competition_count,
                        cash_speed_score, status, notes, created_at, updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,'open',?,?,?)""",
                    (
                        key,
                        repo_name,
                        num,
                        title,
                        html_url,
                        payout,
                        rail,
                        friction,
                        comments,
                        max(1, score),
                        f"Source: {src_name} · Verify 0 competing PRs & confirmed funding before coding",
                        now,
                        now,
                    ),
                )
                if cur.rowcount > 0:
                    added += 1

    if checked_sources == 0:
        return "blocked", "GitHub bounty API requests failed — check `gh auth status`", {}

    # Automated live status refresh for existing open GitHub bounties (detect closed/competition changes!)
    refreshed = 0
    closed_now = 0
    existing_gh = [
        b for b in list_bounties(80)
        if b["status"] == "open" and b["url"].startswith("https://github.com/") and "/" in b["repo"] and int(b.get("issue_num") or 0) > 0
    ][:5]
    with connect() as conn:
        for b in existing_gh:
            ok_i, idata = _run_gh(["api", f"repos/{b['repo']}/issues/{b['issue_num']}"], timeout=8)
            if ok_i and isinstance(idata, dict) and idata.get("state"):
                refreshed += 1
                live_comments = int(idata.get("comments") or 0)
                if idata.get("state") != "open":
                    conn.execute(
                        "UPDATE bounties SET status='closed', competition_count=?, updated_at=? WHERE id=?",
                        (live_comments, now, b["id"]),
                    )
                    closed_now += 1
                elif live_comments != int(b.get("competition_count") or 0):
                    conn.execute(
                        "UPDATE bounties SET competition_count=?, updated_at=? WHERE id=?",
                        (live_comments, now, b["id"]),
                    )

    open_count = sum(1 for b in list_bounties() if b["status"] == "open")
    log_event("bounty", "bounty_scan", f"Scanned {checked_sources} feeds: +{added} new, verified {refreshed} live ({closed_now} closed), {open_count} open")
    return (
        "completed",
        f"Scanned {checked_sources} bounty feeds: +{added} new · verified {refreshed} live ({open_count} open)",
        {"added": added, "refreshed": refreshed, "closed_now": closed_now, "open_total": open_count},
    )


def run_contacts(lead_id: int | None = None) -> tuple[str, str, dict[str, Any]]:
    """Agent 5 — Resolves public org emails & X handles for leads missing contact info."""
    if is_paused():
        return "blocked", "Paused via PAUSE_ALL kill-switch", {}
    leads = list_leads(100)
    targets = [l for l in leads if (lead_id is None and not l["contact_email"]) or l["id"] == lead_id][:3]
    if not targets:
        return "idle", "All current leads already have a contact email", {}

    enriched = 0
    for lead in targets:
        email_found = ""
        x_found = lead.get("x_handle") or ""
        if lead.get("repo_full_name") and "/" in lead["repo_full_name"]:
            owner = lead["repo_full_name"].split("/")[0]
            ok, u = _run_gh(["api", f"users/{owner}"], timeout=10)
            if ok and isinstance(u, dict):
                if u.get("email"):
                    email_found = u["email"].strip()
                if u.get("twitter_username") and not x_found:
                    x_found = "@" + u["twitter_username"].strip().lstrip("@")
        if not email_found and lead.get("website", "").startswith("http"):
            try:
                page = explore_url(lead["website"])
                if page.get("emails"):
                    email_found = page["emails"][0]
            except Exception:
                pass
        if email_found or x_found:
            with connect() as conn:
                conn.execute(
                    "UPDATE leads SET contact_email=COALESCE(NULLIF(?,''), contact_email), x_handle=COALESCE(NULLIF(?,''), x_handle), updated_at=? WHERE id=?",
                    (email_found, x_found, utc_now(), lead["id"]),
                )
            enriched += 1

    log_event("contacts", "contacts_enriched", f"Enriched {enriched}/{len(targets)} leads from public org/site data")
    return "completed", f"Resolved public contacts for {enriched} of {len(targets)} leads", {"enriched": enriched, "checked": len(targets)}


def run_drafter(lead_id: int | None = None) -> tuple[str, str, dict[str, Any]]:
    """Agent 6 — Drafts evidence-backed 120-word emails into the Human Approval Queue (NEVER auto-sends)."""
    if is_paused():
        return "blocked", "Paused via PAUSE_ALL kill-switch", {}
    profile = load_profile()
    leads = list_leads(100)
    existing_draft_leads = {d["lead_id"] for d in list_drafts(200) if d.get("lead_id")}

    if lead_id is not None:
        targets = [l for l in leads if l["id"] == lead_id]
    else:
        targets = [
            l for l in leads
            if l["stage"] in {"discovered", "audited"} and l["id"] not in existing_draft_leads
        ][:3]

    if not targets:
        return "idle", "No new un-drafted leads awaiting outreach copy", {}

    created_ids = []
    for lead in targets:
        findings = lead.get("verified_findings") or []
        proof_lines = []
        if lead.get("open_issue_num") and lead.get("open_issue_title"):
            proof_lines.append(f"- Open issue #{lead['open_issue_num']}: {lead['open_issue_title']}")
        for f in findings[:2]:
            proof_lines.append(f"- [{f.get('severity','HIGH').upper()}] {f.get('rule')}: {f.get('path')}:{f.get('line')}")
        if not proof_lines:
            proof_lines.append(f"- {lead.get('hook') or 'Q1 production reliability & AI backend hardening'}")

        deal = int(lead.get("deal_usd") or 1500)
        sprint_name = "5–7 day full-stack / AI engineering sprint" if deal >= 2500 else "3–4 day bug-fix & production rescue sprint"
        subject = (
            f"{lead['name']} #{lead['open_issue_num']} — verified fix + fast engineering sprint"
            if lead.get("open_issue_num")
            else f"{lead['name']} — verified security/code audit notes + Q1 sprint"
        )
        body = (
            f"Hi {lead['name']} team,\n\n"
            f"I was reviewing {lead.get('repo_full_name') or lead['name']} today and spotted concrete items worth fixing:\n"
            + "\n".join(proof_lines)
            + f"\n\nI'm a Full-Stack, Python/TypeScript, AI & Security engineer (recently open-sourced a stdlib production auditor: "
            f"{profile.get('public_tool_url')}). If your team wants this resolved fast without a slow hiring cycle, I can ship a clean, "
            f"tested fix in a flat ${deal:,} {sprint_name} (50% upfront via Wise/Skydo, 50% on delivery — or $750 for a scoped 48h bug patch).\n\n"
            f"Want me to send a tight 1-page scope?\n\n— {profile.get('name', 'Priyesh Kulkarni')}"
        )
        draft = create_draft(
            recipient=lead.get("contact_email", ""),
            subject=subject,
            body=body,
            lead_id=lead["id"],
            channel="email",
            evidence_summary=" | ".join(proof_lines),
        )
        created_ids.append(draft["id"])
        with connect() as conn:
            conn.execute(
                "UPDATE leads SET stage='drafted', updated_at=? WHERE id=? AND stage IN ('discovered','audited')",
                (utc_now(), lead["id"]),
            )

    return "completed", f"Staged {len(created_ids)} evidence-backed drafts for human approval", {"draft_ids": created_ids}


def run_email_ops() -> tuple[str, str, dict[str, Any]]:
    """Agent 7 — Automated IMAP reply matching, optional auto-send of approved queue & outbox monitoring."""
    if is_paused():
        return "blocked", "Paused via PAUSE_ALL kill-switch", {}
    summary = revenue_summary()
    smtp = smtp_configured()
    imap_result = {"status": "skipped", "synced": 0, "matched_replies": 0}
    auto_send_result = {"status": "disabled", "sent": 0, "skipped": 0}
    if smtp["configured"]:
        try:
            imap_result = sync_imap_inbox(limit=15)
        except Exception as exc:
            return "failed", f"IMAP inbox sync error: {exc}", {"smtp": smtp}
        auto_send_result = auto_send_approved_queue(max_batch=3)

    summary = revenue_summary()
    pending = summary["drafts_pending"]
    approved = summary["drafts_approved"]
    if not smtp["configured"]:
        return (
            "completed",
            f"Queue: {pending} to review · {approved} approved · Connect Gmail in Settings for auto-reply & 1-click send",
            {"pending_drafts": pending, "approved_drafts": approved, "smtp_configured": False},
        )
    parts = [
        f"Synced {imap_result.get('synced', 0)} inbox msgs",
    ]
    if imap_result.get("matched_replies", 0) > 0:
        parts.append(f"{imap_result['matched_replies']} lead reply matched!")
    if auto_send_result.get("sent", 0) > 0:
        parts.append(f"auto-sent {auto_send_result['sent']} approved")
    parts.append(f"{pending} pending · {summary['daily_sends_used']}/{summary['daily_sends_cap']} sent today")
    return (
        "completed",
        " · ".join(parts),
        {"pending_drafts": pending, "imap": imap_result, "auto_send": auto_send_result},
    )


def run_scheduler() -> tuple[str, str, dict[str, Any]]:
    """Agent 8 — Automated CRM tracking: 3-day follow-up reminders, auto follow-up drafts & hot-reply tasks."""
    if is_paused():
        return "blocked", "Paused via PAUSE_ALL kill-switch", {}
    created = 0
    followups_drafted = 0
    now_dt = datetime.now(timezone.utc)
    leads = list_leads(200)
    profile = load_profile()
    existing_drafts = list_drafts(200)

    for lead in leads:
        if lead["stage"] == "sent":
            key = f"followup:{lead['id']}"
            due = (now_dt + timedelta(days=3)).isoformat(timespec="seconds")
            if create_task(
                "scheduler",
                key,
                f"Follow up with {lead['name']} (${lead['deal_usd']:,} sprint)",
                f"Contact: {lead['contact_email'] or lead['x_handle'] or lead['website']} · Hook: {lead['hook']}",
                due_at=due,
            ):
                created += 1
            # Automatically stage a polite 1-line follow-up draft if 3+ days have passed with no reply!
            try:
                upd_dt = datetime.fromisoformat(str(lead["updated_at"]).replace("Z", "+00:00"))
                if upd_dt.tzinfo is None:
                    upd_dt = upd_dt.replace(tzinfo=timezone.utc)
                days_since = (now_dt - upd_dt).days
            except Exception:
                days_since = 0
            has_followup = any(
                d.get("lead_id") == lead["id"] and "follow-up" in (d.get("subject") or "").lower()
                for d in existing_drafts
            )
            if days_since >= 3 and lead.get("contact_email") and not has_followup and followups_drafted < 2:
                create_draft(
                    recipient=lead["contact_email"],
                    subject=f"Quick follow-up — {lead['name']} ({lead.get('hook', 'engineering sprint')[:60]})",
                    body=(
                        f"Hi {lead['name']} team,\n\n"
                        f"Floating my note from earlier this week back to the top in case it got buried. "
                        f"Still happy to send a tight 1-page scope for fixing {lead.get('hook') or 'your open engineering backlog'} "
                        f"in a flat ${int(lead['deal_usd']):,} sprint (or $750 for a 48h scoped patch).\n\n"
                        f"Worth a quick 10-minute look?\n\n— {profile.get('name', 'Priyesh Kulkarni')}"
                    ),
                    lead_id=lead["id"],
                    channel="email",
                    evidence_summary="Automated 3-day polite follow-up",
                )
                followups_drafted += 1
        elif lead["stage"] == "replied":
            key = f"bookcall:{lead['id']}"
            if create_task(
                "scheduler",
                key,
                f"Book 15-min discovery call & send 1-page scope to {lead['name']}",
                f"Target 50% upfront deposit (${int(lead['deal_usd']//2):,}) via Skydo/Wise.",
                due_at=now_dt.isoformat(timespec="seconds"),
            ):
                created += 1

    rev = revenue_summary()
    log_event("scheduler", "schedule_sync", f"Created {created} tasks, {followups_drafted} auto follow-up drafts; {rev['tasks_pending']} pending")
    return (
        "completed",
        f"Tracked CRM: +{created} tasks, +{followups_drafted} follow-up drafts ({rev['tasks_pending']} open)",
        {"created": created, "followups_drafted": followups_drafted, "pending": rev["tasks_pending"]},
    )


def run_analytics() -> tuple[str, str, dict[str, Any]]:
    """Agent 9 — Automated live analysis, pace calculation, tool health & daily $5,000 Markdown digest."""
    rev = revenue_summary()
    analysis = compute_live_analysis()
    cfg = load_settings()
    ok_gh, _ = _run_gh(["auth", "status"], timeout=8)
    tools_health = {
        "gh_cli": ok_gh,
        "shipcheck": bundle_path("revenue_os/shipcheck_pkg/shipcheck.py").is_file(),
        "smtp_ready": smtp_configured()["configured"],
        "autopilot_enabled": bool(cfg.get("autopilot_enabled", True)),
        "auto_send_approved": bool(cfg.get("auto_send_approved", False)),
        "pause_killswitch": is_paused(),
        "daily_cap_ok": rev["daily_sends_used"] < rev["daily_sends_cap"],
        "isolation_tier": cfg.get("account_isolation_tier", "Tier-2-Public-Only"),
    }
    reports_dir = at_root(cfg["reports_dir"])
    reports_dir.mkdir(parents=True, exist_ok=True)
    digest_name = f"daily_revenue_{datetime.now(timezone.utc).strftime('%Y-%m-%d')}.md"
    digest_path = reports_dir / digest_name
    actions_md = "\n".join(f"- {a}" for a in analysis["next_actions"])
    digest_text = f"""# Revenue_OS Automated Analysis — {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}

## $5,000 Monthly Target Progress
- **Cash Collected:** ${rev['cash_collected_usd']:,.2f} / ${rev['monthly_target_usd']:,.2f} ({rev['target_pct']}%)
- **Weighted Pipeline:** ${rev['weighted_pipeline_usd']:,.2f}
- **Remaining to Goal:** ${rev['remaining_usd']:,.2f} ({analysis['days_left']} days left → **${analysis['daily_pace_needed_usd']:,.0f}/day pace**)

## Automated Funnel & Bounty Analysis
- **Leads Tracked:** {rev['leads_total']} (Audited: {analysis['audit_coverage_pct']}%, Sent: {rev['leads_sent']}, Replied: {rev['leads_replied']} — **{analysis['reply_rate_pct']}% reply rate**)
- **Open Bounties:** {analysis['open_bounties_count']} (Potential Pool: ${analysis['bounty_pool_usd']:,} · {analysis['low_comp_bounties_count']} low-competition)
- **Outbox Queue:** {rev['drafts_pending']} to review · {rev['drafts_approved']} approved · {rev['daily_sends_used']}/{rev['daily_sends_cap']} sent today
- **Stale Sent Leads (>3 days):** {analysis['stale_sent_count']}

## Top Recommended Next Actions
{actions_md}

## Automation & Security Health
- Auto-Pilot Mode: {'ON' if tools_health['autopilot_enabled'] else 'OFF'}
- GitHub CLI (`gh`): {'Connected' if tools_health['gh_cli'] else 'Needs Sign-In'}
- Embedded `shipcheck` (in-process): {'Ready' if tools_health['shipcheck'] else 'Missing'}
- Gmail Direct SMTP/IMAP: {'Connected' if tools_health['smtp_ready'] else 'Browser Compose Mode'}
- Auto-Send Approved Queue: {'ON' if tools_health['auto_send_approved'] else 'Manual Approval Only'}
- Kill-Switch (`PAUSE_ALL`): {'ACTIVE' if tools_health['pause_killswitch'] else 'Off (Ready)'}
"""
    digest_path.write_text(digest_text, encoding="utf-8")
    log_event("analytics", "digest_written", f"Analysis saved ({digest_name}) · Pace ${analysis['daily_pace_needed_usd']:,.0f}/day · {analysis['reply_rate_pct']}% replies")
    return (
        "completed",
        f"${rev['cash_collected_usd']:,.0f}/${rev['monthly_target_usd']:,.0f} · Pace ${analysis['daily_pace_needed_usd']:,.0f}/d · {analysis['open_bounties_count']} open bounties · Analysis saved",
        {"health": tools_health, "analysis": analysis, "digest": digest_name},
    )


def run_orchestrator() -> tuple[str, str, dict[str, Any]]:
    """Agent 1 — Computes strategic status and next highest-ROI action toward $5,000."""
    rev = revenue_summary()
    if is_paused():
        return "blocked", "Campaign paused via PAUSE_ALL kill-switch", rev
    next_move = (
        f"Review & approve {rev['drafts_pending']} staged drafts"
        if rev["drafts_pending"] > 0
        else f"Pitch 5 live Upwork/LinkedIn leads & close ${rev['remaining_usd']:,.0f} remaining"
    )
    return (
        "completed",
        f"Target ${rev['cash_collected_usd']:,.0f}/${rev['monthly_target_usd']:,.0f} ({rev['target_pct']}%) · Next: {next_move}",
        {"next_move": next_move, "revenue": rev},
    )


AGENT_HANDLERS = {
    "orchestrator": run_orchestrator,
    "scout": run_scout,
    "auditor": run_auditor,
    "bounty": run_bounty,
    "contacts": run_contacts,
    "drafter": run_drafter,
    "email": run_email_ops,
    "scheduler": run_scheduler,
    "analytics": run_analytics,
}
