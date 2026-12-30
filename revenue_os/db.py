"""SQLite WAL state store for Revenue_OS with crash recovery and Day-1 seed data."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import at_root, load_settings


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def utc_today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def db_path() -> Path:
    path = at_root(load_settings()["database"])
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def connect():
    conn = sqlite3.connect(str(db_path()), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    repo_full_name TEXT UNIQUE,
    name TEXT NOT NULL,
    url TEXT NOT NULL DEFAULT '',
    website TEXT NOT NULL DEFAULT '',
    contact_email TEXT NOT NULL DEFAULT '',
    x_handle TEXT NOT NULL DEFAULT '',
    stack TEXT NOT NULL DEFAULT '',
    stars INTEGER NOT NULL DEFAULT 0,
    channel TEXT NOT NULL DEFAULT 'GitHub',
    open_issue_num INTEGER,
    open_issue_url TEXT NOT NULL DEFAULT '',
    open_issue_title TEXT NOT NULL DEFAULT '',
    hook TEXT NOT NULL DEFAULT '',
    deal_usd INTEGER NOT NULL DEFAULT 1500,
    stage TEXT NOT NULL DEFAULT 'discovered',
    audit_score INTEGER,
    audit_report_rel TEXT NOT NULL DEFAULT '',
    verified_findings_json TEXT NOT NULL DEFAULT '[]',
    stripped_fp_count INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bounties (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    issue_key TEXT NOT NULL UNIQUE,
    repo TEXT NOT NULL,
    issue_num INTEGER NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    payout_usd INTEGER NOT NULL DEFAULT 0,
    payout_rail TEXT NOT NULL DEFAULT '',
    india_friction TEXT NOT NULL DEFAULT 'MEDIUM',
    competition_count INTEGER NOT NULL DEFAULT 0,
    cash_speed_score INTEGER NOT NULL DEFAULT 5,
    status TEXT NOT NULL DEFAULT 'open',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER REFERENCES leads(id) ON DELETE SET NULL,
    recipient TEXT NOT NULL DEFAULT '',
    channel TEXT NOT NULL DEFAULT 'email',
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    evidence_summary TEXT NOT NULL DEFAULT '',
    eml_path TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    approved_at TEXT,
    sent_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS inbox_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    msg_uid TEXT NOT NULL UNIQUE,
    sender TEXT NOT NULL,
    subject TEXT NOT NULL,
    snippet TEXT NOT NULL DEFAULT '',
    classification TEXT NOT NULL DEFAULT 'general',
    received_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent TEXT NOT NULL,
    source_key TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    due_at TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent TEXT NOT NULL,
    workflow_id INTEGER,
    state TEXT NOT NULL,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    duration_ms INTEGER,
    summary TEXT NOT NULL DEFAULT '',
    details_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS workflows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    goal TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'running',
    created_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS workflow_steps (
    workflow_id INTEGER NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    agent TEXT NOT NULL,
    depends_on TEXT NOT NULL DEFAULT '',
    assignment TEXT NOT NULL,
    run_id INTEGER REFERENCES agent_runs(id),
    state TEXT NOT NULL DEFAULT 'queued',
    summary TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (workflow_id, position)
);

CREATE TABLE IF NOT EXISTS revenue_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER REFERENCES leads(id) ON DELETE SET NULL,
    label TEXT NOT NULL,
    amount_usd REAL NOT NULL,
    event_type TEXT NOT NULL,
    rail TEXT NOT NULL DEFAULT 'Wise/Skydo',
    fira_ref TEXT NOT NULL DEFAULT '',
    recorded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    agent TEXT NOT NULL,
    level TEXT NOT NULL DEFAULT 'info',
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS send_quota (
    day TEXT PRIMARY KEY,
    sent_count INTEGER NOT NULL DEFAULT 0
);
"""


SEED_LEADS = [
    ("mbailey/voicemode", "VoiceMode", "https://github.com/mbailey/voicemode", "https://voicemode.dev", "mike@bailey.net.au", "", "Python · Voice AI", 1548, "Email", 631, "https://github.com/mbailey/voicemode/issues/631", "OpenAI TTS models shut down Jan 6, 2027", "#631 Jan 6 TTS cutoff + 5 installer shell=True calls", 1500, "sent", 58, "audit-voicemode/audit_report.html"),
    ("Pomerado/pomerado", "Pomerado (YC F26)", "https://github.com/Pomerado/pomerado", "https://pomerado.ai", "hello@pomerado.ai", "@pomeradoai", "TypeScript · YC F26", 1983, "Email + X", 1481, "https://github.com/Pomerado/pomerado/issues/1481", "Expired idempotency_key records never expire on reuse", "#1481 idempotency bug + unguarded JSON.parse", 2500, "sent", 13, "audit-pomerado/audit_report.html"),
    ("bolna-ai/bolna", "Bolna AI", "https://github.com/bolna-ai/bolna", "https://bolna.ai", "founders@bolna.ai", "@bolna_ai", "Python · Voice AI", 872, "Founder Outreach", 1450, "https://github.com/bolna-ai/bolna/issues/1450", "Caller speech during tool call dropped", "#1450 dropped caller speech + 11 LLM timeout gaps", 2500, "sent", 20, "bolna_audit_report.html"),
    ("amicalhq/amical", "Amical", "https://github.com/amicalhq/amical", "https://amical.ai", "contact@amical.ai", "", "TypeScript · Voice Dictation", 1758, "Email", 203, "https://github.com/amicalhq/amical/issues/203", "Windows PTT never latches; RPC recheck prunes pressed key", "#203 Windows PTT latch bug (native Windows dev)", 1500, "sent", 72, "audit-amical/audit_report.html"),
    ("nottelabs/notte", "Notte", "https://github.com/nottelabs/notte", "https://www.notte.cc", "hello@notte.cc", "@nottecore", "Python · Browser Agents", 2151, "Email + X", 1846, "https://github.com/nottelabs/notte/issues/1846", "Root sdist packs entire 52 MB repo per release", "#1846 52 MB sdist + 5 official example LLM timeouts", 1500, "sent", 14, "audit-notte/audit_report.html"),
    ("agentset-ai/agentset", "Agentset", "https://github.com/agentset-ai/agentset", "https://agentset.ai", "contact@agentset.ai", "", "TypeScript · AI Infra", 2143, "Email", 156, "https://github.com/agentset-ai/agentset/issues/156", "Google embedding config only allows shut-down text-embedding-004", "#156 Google text-embedding-004 broken right now", 1500, "sent", None, ""),
    ("theopenco/llmgateway", "LLM Gateway", "https://github.com/theopenco/llmgateway", "https://llmgateway.io", "contact@llmgateway.io", "", "TypeScript · LLM Gateway", 1798, "Email", 5844, "https://github.com/theopenco/llmgateway/issues/5844", "Clear provider error details in log retention cleanup", "#5844 privacy/log retention cleanup bug", 1500, "sent", None, ""),
    ("kizuna-ai-lab/sokuji", "Sokuji (Kizuna AI)", "https://github.com/kizuna-ai-lab/sokuji", "https://sokuji.kizuna.ai", "support@kizuna.ai", "", "TypeScript · Speech AI", 1610, "Email", 1000, "https://github.com/kizuna-ai-lab/sokuji/issues/1000", "Windows keeps 1.0 ms timer resolution when idle", "#1000 Windows 1ms idle battery drain bug", 1500, "sent", None, ""),
]

SEED_BOUNTIES = [
    ("Expensify/App#111263", "Expensify/App", 111263, "[$175] Marketing window not appearing after sign-up and page refresh", "https://github.com/Expensify/App/issues/111263", 175, "Upwork -> Wise/Payoneer", "MEDIUM", 1, 6, "open", "TypeScript/React Native · 1 human proposal; no linked PR yet"),
    ("Expensify/App#110838", "Expensify/App", 110838, "[$175] Error when provisioning Expensify in Okta", "https://github.com/Expensify/App/issues/110838", 175, "Upwork -> Wise/Payoneer", "MEDIUM", 1, 5, "open", "SAML/SCIM backend · Needs Okta test tenant to repro"),
    ("Security:HackerOne", "HackerOne Programs", 1, "High/Critical Web, API & AI AppSec Bug Bounties ($500–$25,000+)", "https://hackerone.com/opportunities/all", 2500, "Wise / Bank Wire / PayPal", "LOW", 0, 9, "open", "All-stack security bounties — strong ROI for deep code/API bug hunting"),
    ("Security:Immunefi", "Immunefi / Code4rena", 2, "Web3, Smart Contract & Infrastructure Security Bounties & Audit Contests ($1,000–$50,000+)", "https://immunefi.com/bug-bounty/", 5000, "USDC / Direct Payout", "LOW", 0, 9, "open", "High-ticket security audits & logic bugs — global instant rails"),
    ("Hackathon:OpenAgenticWeb", "Devpost / Cognizant", 3, "Open Agentic Web Challenge (~$13,000 pool · Deadline Jan 11, 2027 · India Eligible)", "https://openagenticweb.devpost.com/", 5000, "Devpost / Wire", "MEDIUM", 0, 7, "open", "Open-source web/agent infra · Winners Jan 19 · Doubles as portfolio proof"),
    ("Hackathon:TwilioVoiceAI", "Devpost / Twilio", 4, "Twilio Voice AI Hackathon ($30,000 pool · $7,500/track · Deadline Jan 25, 2027)", "https://devpost.com/hackathons", 7500, "Devpost / Wire", "MEDIUM", 0, 7, "open", "Great commercial overlap + $0 free trial US number"),
    ("Expensify/App#111178", "Expensify/App", 111178, "[$175] Mweb - user not dropped into Expenses tab after onboarding", "https://github.com/Expensify/App/issues/111178", 175, "Upwork -> Wise/Payoneer", "MEDIUM", 0, 1, "disqualified", "Verified against main: intentional Concierge landing since PR #108895"),
]

SEED_TASKS = [
    ("scheduler", "seed:hn-jan1", "Post SEEKING WORK on HN 'Freelancer? Seeking freelancer?' (Jan 1, 9:30 PM IST)", "Cover Full-Stack, Python/TS, AI, Bug-Fix/Security Rescue ($750–$4,000 sprints) + shipcheck link.", "2027-01-01T16:00:00+00:00"),
    ("email", "seed:upwork-daily", "Send 5 targeted Upwork proposals across ALL stacks (Full-Stack, Backend, AI, Bug Fixes, Security)", "Filter $500–$4,000 fixed or $40+/hr + attach https://github.com/priyeshskulkarni/shipcheck.", "2026-12-28T18:00:00+00:00"),
    ("bounty", "seed:bounty-hunt", "Hunt 1–2 high-value bounties (GitHub paid issues, HackerOne, Immunefi, Code4rena, Opire/Boss.dev)", "Verify India payout rail & 0 competing PRs before writing code.", "2026-12-29T09:00:00+00:00"),
    ("scheduler", "seed:kyc-rails", "Verify Skydo / Wise Business India KYC for instant USD deposits + e-FIRC", "Required to collect 50% upfront client deposits & bounty payouts cleanly.", "2026-12-29T10:00:00+00:00"),
    ("scheduler", "seed:followup-jan4", "Send polite 1-line follow-up to pitched founders & agencies (Q1 reopening day)", "US/EU startups & agencies return Jan 4 with fresh Q1 engineering budgets.", "2027-01-04T14:00:00+00:00"),
]


def init_db(seed: bool = True) -> None:
    now = utc_now()
    with connect() as conn:
        conn.executescript(SCHEMA)
        if seed:
            existing = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
            if existing == 0:
                for row in SEED_LEADS:
                    conn.execute(
                        """INSERT OR IGNORE INTO leads(
                            repo_full_name, name, url, website, contact_email, x_handle,
                            stack, stars, channel, open_issue_num, open_issue_url,
                            open_issue_title, hook, deal_usd, stage, audit_score,
                            audit_report_rel, created_at, updated_at
                        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (*row, now, now),
                    )
                for b in SEED_BOUNTIES:
                    conn.execute(
                        """INSERT OR IGNORE INTO bounties(
                            issue_key, repo, issue_num, title, url, payout_usd,
                            payout_rail, india_friction, competition_count,
                            cash_speed_score, status, notes, created_at, updated_at
                        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (*b, now, now),
                    )
                for t in SEED_TASKS:
                    conn.execute(
                        """INSERT OR IGNORE INTO tasks(
                            agent, source_key, title, detail, due_at, status, created_at
                        ) VALUES(?,?,?,?,?,'pending',?)""",
                        (*t, now),
                    )
                conn.execute(
                    "INSERT INTO audit_log(ts, agent, level, action, detail) VALUES(?,?,?,?,?)",
                    (now, "orchestrator", "info", "system_init", "Initialized Revenue_OS database with 8 Day-1 pitched startups & shipcheck reports"),
                )


def log_event(agent: str, action: str, detail: str = "", level: str = "info") -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit_log(ts, agent, level, action, detail) VALUES(?,?,?,?,?)",
            (utc_now(), agent, level, action[:80], detail[:600]),
        )


def recover_interrupted_runs() -> None:
    now = utc_now()
    with connect() as conn:
        conn.execute(
            """UPDATE agent_runs SET state='failed', completed_at=?,
               summary='Stopped when previous session exited'
               WHERE state IN ('queued','working')""",
            (now,),
        )
        conn.execute(
            "UPDATE workflow_steps SET state='failed' WHERE state IN ('queued','working')"
        )
        conn.execute(
            "UPDATE workflows SET state='attention', completed_at=? WHERE state='running'",
            (now,),
        )


def get_daily_sends() -> int:
    with connect() as conn:
        row = conn.execute("SELECT sent_count FROM send_quota WHERE day=?", (utc_today(),)).fetchone()
        return int(row["sent_count"]) if row else 0


def increment_daily_sends() -> int:
    today = utc_today()
    with connect() as conn:
        conn.execute(
            """INSERT INTO send_quota(day, sent_count) VALUES(?, 1)
               ON CONFLICT(day) DO UPDATE SET sent_count = sent_count + 1""",
            (today,),
        )
        return int(conn.execute("SELECT sent_count FROM send_quota WHERE day=?", (today,)).fetchone()["sent_count"])


def list_leads(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM leads ORDER BY updated_at DESC, id DESC LIMIT ?", (limit,)
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["verified_findings"] = json.loads(d.get("verified_findings_json") or "[]")
            except Exception:
                d["verified_findings"] = []
            out.append(d)
        return out


def upsert_lead(payload: dict[str, Any]) -> dict[str, Any]:
    now = utc_now()
    repo = (payload.get("repo_full_name") or "").strip() or None
    name = (payload.get("name") or repo or "Untitled Lead").strip()[:160]
    with connect() as conn:
        if repo:
            existing = conn.execute("SELECT id FROM leads WHERE repo_full_name=?", (repo,)).fetchone()
            if existing:
                conn.execute(
                    """UPDATE leads SET
                        website=COALESCE(NULLIF(?,''), website),
                        contact_email=COALESCE(NULLIF(?,''), contact_email),
                        x_handle=COALESCE(NULLIF(?,''), x_handle),
                        stars=CASE WHEN ? > 0 THEN ? ELSE stars END,
                        open_issue_num=COALESCE(?, open_issue_num),
                        open_issue_url=COALESCE(NULLIF(?,''), open_issue_url),
                        open_issue_title=COALESCE(NULLIF(?,''), open_issue_title),
                        hook=COALESCE(NULLIF(?,''), hook),
                        updated_at=?
                       WHERE id=?""",
                    (
                        payload.get("website", ""),
                        payload.get("contact_email", ""),
                        payload.get("x_handle", ""),
                        int(payload.get("stars") or 0),
                        int(payload.get("stars") or 0),
                        payload.get("open_issue_num"),
                        payload.get("open_issue_url", ""),
                        payload.get("open_issue_title", ""),
                        payload.get("hook", ""),
                        now,
                        existing["id"],
                    ),
                )
                return dict(conn.execute("SELECT * FROM leads WHERE id=?", (existing["id"],)).fetchone())
        cur = conn.execute(
            """INSERT INTO leads(
                repo_full_name, name, url, website, contact_email, x_handle, stack,
                stars, channel, open_issue_num, open_issue_url, open_issue_title,
                hook, deal_usd, stage, notes, created_at, updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                repo,
                name,
                payload.get("url", ""),
                payload.get("website", ""),
                payload.get("contact_email", ""),
                payload.get("x_handle", ""),
                payload.get("stack", ""),
                int(payload.get("stars") or 0),
                payload.get("channel", "GitHub"),
                payload.get("open_issue_num"),
                payload.get("open_issue_url", ""),
                payload.get("open_issue_title", ""),
                payload.get("hook", ""),
                int(payload.get("deal_usd") or 1500),
                payload.get("stage", "discovered"),
                payload.get("notes", ""),
                now,
                now,
            ),
        )
        return dict(conn.execute("SELECT * FROM leads WHERE id=?", (cur.lastrowid,)).fetchone())


def update_lead_stage(lead_id: int, stage: str, deal_usd: int | None = None, contact_email: str | None = None) -> dict[str, Any]:
    valid = {"discovered", "audited", "drafted", "sent", "replied", "call", "deposit_50", "paid_100", "lost"}
    if stage not in valid:
        raise ValueError(f"Invalid stage: {stage}")
    now = utc_now()
    with connect() as conn:
        row = conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
        if not row:
            raise KeyError("Lead not found")
        new_deal = int(deal_usd) if deal_usd is not None else int(row["deal_usd"])
        new_email = contact_email.strip() if contact_email is not None else row["contact_email"]
        conn.execute(
            "UPDATE leads SET stage=?, deal_usd=?, contact_email=?, updated_at=? WHERE id=?",
            (stage, new_deal, new_email, now, lead_id),
        )
        return dict(conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone())


def list_bounties(limit: int = 100) -> list[dict[str, Any]]:
    with connect() as conn:
        return [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM bounties ORDER BY (status IN ('disqualified','closed')), cash_speed_score DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        ]


def update_bounty_status(bounty_id: int, status: str, notes: str | None = None) -> dict[str, Any]:
    valid = {"open", "working", "submitted", "won", "closed", "disqualified"}
    if status not in valid:
        raise ValueError(f"Invalid bounty status: {status}")
    now = utc_now()
    with connect() as conn:
        row = conn.execute("SELECT * FROM bounties WHERE id=?", (bounty_id,)).fetchone()
        if not row:
            raise KeyError("Bounty not found")
        new_notes = notes if notes is not None else row["notes"]
        conn.execute(
            "UPDATE bounties SET status=?, notes=?, updated_at=? WHERE id=?",
            (status, new_notes, now, bounty_id),
        )
        return dict(conn.execute("SELECT * FROM bounties WHERE id=?", (bounty_id,)).fetchone())


def list_drafts(limit: int = 120) -> list[dict[str, Any]]:
    with connect() as conn:
        return [
            dict(r)
            for r in conn.execute(
                """SELECT d.*, l.name AS lead_name, l.url AS lead_url, l.deal_usd
                   FROM drafts d LEFT JOIN leads l ON l.id = d.lead_id
                   ORDER BY (d.status!='pending'), d.id DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        ]


def list_tasks(limit: int = 100) -> list[dict[str, Any]]:
    with connect() as conn:
        return [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM tasks ORDER BY (status!='pending'), COALESCE(due_at, created_at) ASC LIMIT ?",
                (limit,),
            ).fetchall()
        ]


def create_task(agent: str, source_key: str, title: str, detail: str = "", due_at: str | None = None) -> bool:
    with connect() as conn:
        cur = conn.execute(
            """INSERT OR IGNORE INTO tasks(agent, source_key, title, detail, due_at, status, created_at)
               VALUES(?,?,?,?,?,'pending',?)""",
            (agent, source_key[:180], title[:220], detail[:800], due_at, utc_now()),
        )
        return cur.rowcount > 0


def set_task_done(task_id: int, done: bool) -> dict[str, Any]:
    with connect() as conn:
        found = conn.execute("SELECT id FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not found:
            raise KeyError("Task not found")
        conn.execute(
            "UPDATE tasks SET status=?, completed_at=? WHERE id=?",
            ("done" if done else "pending", utc_now() if done else None, task_id),
        )
        return dict(conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone())


def list_inbox(limit: int = 80) -> list[dict[str, Any]]:
    with connect() as conn:
        return [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM inbox_messages ORDER BY received_at DESC, id DESC LIMIT ?", (limit,)
            ).fetchall()
        ]


def list_audit_log(limit: int = 120) -> list[dict[str, Any]]:
    with connect() as conn:
        return [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        ]


def record_revenue_event(label: str, amount_usd: float, event_type: str = "deposit", rail: str = "Wise/Skydo", fira_ref: str = "", lead_id: int | None = None) -> dict[str, Any]:
    if amount_usd <= 0:
        raise ValueError("Amount must be positive")
    now = utc_now()
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO revenue_events(lead_id, label, amount_usd, event_type, rail, fira_ref, recorded_at)
               VALUES(?,?,?,?,?,?,?)""",
            (lead_id, label[:180], float(amount_usd), event_type[:40], rail[:60], fira_ref[:100], now),
        )
        return dict(conn.execute("SELECT * FROM revenue_events WHERE id=?", (cur.lastrowid,)).fetchone())


def revenue_summary() -> dict[str, Any]:
    cfg = load_settings()
    target = float(cfg.get("monthly_target_usd", 5000))
    stage_weights = {
        "discovered": 0.03,
        "audited": 0.05,
        "drafted": 0.08,
        "sent": 0.12,
        "replied": 0.30,
        "call": 0.50,
        "deposit_50": 0.50,
        "paid_100": 0.0,
        "lost": 0.0,
    }
    with connect() as conn:
        leads = [dict(r) for r in conn.execute("SELECT * FROM leads").fetchall()]
        events = [dict(r) for r in conn.execute("SELECT * FROM revenue_events ORDER BY id DESC").fetchall()]
        bounties = [dict(r) for r in conn.execute("SELECT * FROM bounties").fetchall()]
        drafts = [dict(r) for r in conn.execute("SELECT status FROM drafts").fetchall()]
        tasks_pending = conn.execute("SELECT COUNT(*) FROM tasks WHERE status='pending'").fetchone()[0]
        inbox_count = conn.execute("SELECT COUNT(*) FROM inbox_messages").fetchone()[0]

    cash_from_events = sum(float(e["amount_usd"]) for e in events)
    cash_from_stages = sum(
        float(l["deal_usd"]) * (1.0 if l["stage"] == "paid_100" else 0.5 if l["stage"] == "deposit_50" else 0.0)
        for l in leads
    )
    cash_collected = max(cash_from_events, cash_from_stages)
    weighted_pipeline = sum(
        float(l["deal_usd"]) * stage_weights.get(l["stage"], 0.0)
        for l in leads
        if l["stage"] not in {"paid_100", "lost"}
    )
    pct = min(100, round((cash_collected / target) * 100, 1)) if target > 0 else 0.0
    return {
        "monthly_target_usd": target,
        "cash_collected_usd": round(cash_collected, 2),
        "weighted_pipeline_usd": round(weighted_pipeline, 2),
        "remaining_usd": round(max(0.0, target - cash_collected), 2),
        "target_pct": pct,
        "leads_total": len(leads),
        "leads_sent": sum(1 for l in leads if l["stage"] in {"sent", "replied", "call", "deposit_50", "paid_100"}),
        "leads_replied": sum(1 for l in leads if l["stage"] in {"replied", "call", "deposit_50", "paid_100"}),
        "leads_audited": sum(1 for l in leads if l["audit_score"] is not None),
        "bounties_open": sum(1 for b in bounties if b["status"] == "open"),
        "drafts_pending": sum(1 for d in drafts if d["status"] == "pending"),
        "drafts_approved": sum(1 for d in drafts if d["status"] == "approved"),
        "drafts_sent": sum(1 for d in drafts if d["status"] == "sent"),
        "tasks_pending": tasks_pending,
        "inbox_count": inbox_count,
        "daily_sends_used": get_daily_sends(),
        "daily_sends_cap": int(cfg.get("max_daily_sends", 15)),
        "revenue_events": events[:20],
    }


def compute_live_analysis() -> dict[str, Any]:
    """Real-time automated funnel, pace, bounty, and next-action analysis (Oracle)."""
    cfg = load_settings()
    rev = revenue_summary()
    now_dt = datetime.now(timezone.utc)

    # Calculate days left in sprint
    try:
        end_str = str(cfg.get("sprint_end_date", "2027-01-27"))
        end_dt = datetime.fromisoformat(end_str).replace(tzinfo=timezone.utc)
        days_left = max(1, (end_dt - now_dt).days + 1)
    except Exception:
        days_left = 30

    with connect() as conn:
        leads = [dict(r) for r in conn.execute("SELECT * FROM leads").fetchall()]
        bounties = [dict(r) for r in conn.execute("SELECT * FROM bounties").fetchall()]
        inbox_replies = conn.execute(
            "SELECT COUNT(*) FROM inbox_messages WHERE classification='client_reply'"
        ).fetchone()[0]

    stage_counts: dict[str, int] = {}
    stale_sent = 0
    for l in leads:
        st = l["stage"]
        stage_counts[st] = stage_counts.get(st, 0) + 1
        if st == "sent":
            try:
                upd = datetime.fromisoformat(str(l["updated_at"]).replace("Z", "+00:00"))
                if upd.tzinfo is None:
                    upd = upd.replace(tzinfo=timezone.utc)
                if (now_dt - upd).days >= 3:
                    stale_sent += 1
            except Exception:
                pass

    open_bounties = [b for b in bounties if b["status"] == "open"]
    low_comp_bounties = [b for b in open_bounties if int(b.get("competition_count") or 0) <= 2]
    bounty_pool_usd = sum(int(b.get("payout_usd") or 0) for b in open_bounties)

    leads_sent = rev["leads_sent"]
    leads_replied = rev["leads_replied"]
    reply_rate_pct = round((leads_replied / leads_sent) * 100, 1) if leads_sent > 0 else 0.0
    audit_cov_pct = round((rev["leads_audited"] / rev["leads_total"]) * 100, 1) if rev["leads_total"] > 0 else 0.0
    daily_pace_usd = round(rev["remaining_usd"] / days_left, 0)

    next_actions: list[str] = []
    if rev["leads_replied"] > 0:
        next_actions.append(f"{rev['leads_replied']} lead(s) replied — book a 15-min call & send a 50% upfront scope today.")
    if rev["drafts_pending"] > 0:
        next_actions.append(f"Review {rev['drafts_pending']} ready AI email draft(s) in Emails & Browser (approve or send).")
    if stale_sent > 0:
        next_actions.append(f"{stale_sent} pitched startup(s) are 3+ days old — send a polite 1-line follow-up.")
    if low_comp_bounties:
        top_b = low_comp_bounties[0]
        next_actions.append(f"Top low-competition bounty: {top_b['repo']} (${int(top_b['payout_usd']):,}, {top_b['competition_count']} comments).")
    if len(next_actions) < 3:
        next_actions.append(f"Stay on pace (${daily_pace_usd:,.0f}/day needed across {days_left} days left) — pitch 5 fresh Upwork/LinkedIn buyers.")

    return {
        "days_left": days_left,
        "daily_pace_needed_usd": daily_pace_usd,
        "reply_rate_pct": reply_rate_pct,
        "audit_coverage_pct": audit_cov_pct,
        "stale_sent_count": stale_sent,
        "inbox_replies_count": int(inbox_replies),
        "open_bounties_count": len(open_bounties),
        "low_comp_bounties_count": len(low_comp_bounties),
        "bounty_pool_usd": bounty_pool_usd,
        "stage_counts": stage_counts,
        "next_actions": next_actions[:3],
    }
