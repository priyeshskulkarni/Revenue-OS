"""Safe local email composer, `.eml` draft staging, Gmail Compose URLs, and optional SMTP/IMAP."""
from __future__ import annotations

import email
import imaplib
import os
import re
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

from .config import at_root, is_paused, load_profile, load_settings
from .connections import get_gmail_app_password
from .db import connect, create_task, get_daily_sends, increment_daily_sends, log_event, utc_now
from .security import contains_raw_secret, mask_secrets, sanitize_untrusted_text, validate_email


def gmail_compose_url(to: str, subject: str, body: str) -> str:
    return (
        "https://mail.google.com/mail/?view=cm&fs=1"
        f"&to={quote(to or '')}"
        f"&su={quote(subject or '')}"
        f"&body={quote(body or '')}"
    )


def mailto_url(to: str, subject: str, body: str) -> str:
    return f"mailto:{quote(to or '')}?subject={quote(subject or '')}&body={quote(body or '')}"


def smtp_configured() -> dict[str, Any]:
    cfg = load_settings()
    user = (cfg.get("smtp_user") or "").strip()
    env_var = cfg.get("smtp_password_env", "REVENUE_OS_SMTP_APP_PASSWORD")
    has_pw = bool(get_gmail_app_password())
    return {
        "configured": bool(user and has_pw),
        "smtp_user": user,
        "smtp_host": cfg.get("smtp_host", "smtp.gmail.com"),
        "password_env_var": env_var,
        "has_password_env": has_pw,
    }


def _write_eml(folder: str, draft_id: int, sender: str, recipient: str, subject: str, body: str) -> str:
    cfg = load_settings()
    out_dir = at_root(cfg["outbox_dir"]) / folder
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"draft_{draft_id}.eml"
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = recipient or "undisclosed-recipient@pending.local"
    msg["Subject"] = subject
    msg.set_content(body)
    path.write_bytes(msg.as_bytes())
    return str(path.relative_to(at_root(".")))


def create_draft(
    recipient: str,
    subject: str,
    body: str,
    lead_id: int | None = None,
    channel: str = "email",
    evidence_summary: str = "",
) -> dict[str, Any]:
    if contains_raw_secret(body) or contains_raw_secret(subject):
        raise ValueError("Blocked: draft contains an unmasked secret pattern.")
    prof = load_profile()
    now = utc_now()
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO drafts(lead_id, recipient, channel, subject, body, evidence_summary, status, created_at)
               VALUES(?,?,?,?,?,?,'pending',?)""",
            (
                lead_id,
                recipient.strip()[:180],
                channel[:40],
                subject.strip()[:220],
                body.strip(),
                evidence_summary[:500],
                now,
            ),
        )
        draft_id = int(cur.lastrowid)
        eml_rel = _write_eml("pending", draft_id, prof.get("email", ""), recipient.strip(), subject.strip(), body.strip())
        conn.execute("UPDATE drafts SET eml_path=? WHERE id=?", (eml_rel, draft_id))
        row = dict(conn.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone())
    row["gmail_compose_url"] = gmail_compose_url(row["recipient"], row["subject"], row["body"])
    row["mailto_url"] = mailto_url(row["recipient"], row["subject"], row["body"])
    log_event("drafter", "draft_created", f"Staged pending draft #{draft_id} -> {recipient or '(contact TBD)'}")
    return row


def update_draft(draft_id: int, recipient: str, subject: str, body: str) -> dict[str, Any]:
    if contains_raw_secret(body) or contains_raw_secret(subject):
        raise ValueError("Blocked: draft contains an unmasked secret pattern.")
    prof = load_profile()
    with connect() as conn:
        row = conn.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone()
        if not row:
            raise KeyError("Draft not found")
        eml_rel = _write_eml("pending", draft_id, prof.get("email", ""), recipient.strip(), subject.strip(), body.strip())
        conn.execute(
            "UPDATE drafts SET recipient=?, subject=?, body=?, eml_path=? WHERE id=?",
            (recipient.strip()[:180], subject.strip()[:220], body.strip(), eml_rel, draft_id),
        )
        updated = dict(conn.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone())
    updated["gmail_compose_url"] = gmail_compose_url(updated["recipient"], updated["subject"], updated["body"])
    updated["mailto_url"] = mailto_url(updated["recipient"], updated["subject"], updated["body"])
    return updated


def set_draft_status(draft_id: int, status: str) -> dict[str, Any]:
    if status not in {"pending", "approved", "sent", "rejected"}:
        raise ValueError(f"Invalid draft status: {status}")
    now = utc_now()
    with connect() as conn:
        row = conn.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone()
        if not row:
            raise KeyError("Draft not found")
        approved_at = now if status == "approved" else row["approved_at"]
        sent_at = now if status == "sent" else row["sent_at"]
        conn.execute(
            "UPDATE drafts SET status=?, approved_at=?, sent_at=? WHERE id=?",
            (status, approved_at, sent_at, draft_id),
        )
        if status == "sent" and row["lead_id"]:
            conn.execute(
                "UPDATE leads SET stage='sent', updated_at=? WHERE id=? AND stage IN ('discovered','audited','drafted')",
                (now, row["lead_id"]),
            )
        updated = dict(conn.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone())
    if status == "sent":
        increment_daily_sends()
    log_event("email", f"draft_{status}", f"Draft #{draft_id} -> {status} ({updated['recipient']})")
    return updated


def send_draft_via_smtp(draft_id: int, confirm_recipient: str, human_confirmed: bool) -> dict[str, Any]:
    """Send an explicitly approved draft over Gmail SMTP with anti-spam daily cap & kill-switch checks."""
    if is_paused():
        raise PermissionError("System is PAUSED (PAUSE_ALL active). Unpause before sending.")
    if not human_confirmed:
        raise PermissionError("Explicit human confirmation checkbox is required before sending.")
    cfg = load_settings()
    cap = int(cfg.get("max_daily_sends", 15))
    used = get_daily_sends()
    if used >= cap:
        raise PermissionError(f"Daily anti-spam send cap reached ({used}/{cap}). Resume tomorrow.")

    with connect() as conn:
        row = conn.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone()
        if not row:
            raise KeyError("Draft not found")
        draft = dict(row)

    recipient = draft["recipient"].strip()
    if not validate_email(recipient):
        raise ValueError(f"Invalid recipient email: {recipient}")
    if confirm_recipient.strip().lower() != recipient.lower():
        raise PermissionError("Confirmed recipient does not match draft recipient.")
    if contains_raw_secret(draft["body"]) or contains_raw_secret(draft["subject"]):
        raise ValueError("Blocked: draft contains an unmasked secret.")

    smtp_info = smtp_configured()
    if not smtp_info["configured"]:
        raise RuntimeError(
            f"Direct SMTP not configured. Set smtp_user in Settings and env var {smtp_info['password_env_var']} "
            f"(Gmail App Password), or click 'Open in Gmail Compose' inside the In-App Browser."
        )

    password = get_gmail_app_password()
    msg = EmailMessage()
    msg["From"] = smtp_info["smtp_user"]
    msg["To"] = recipient
    msg["Subject"] = draft["subject"]
    msg.set_content(draft["body"])

    with smtplib.SMTP(cfg.get("smtp_host", "smtp.gmail.com"), int(cfg.get("smtp_port", 587)), timeout=20) as srv:
        srv.starttls()
        srv.login(smtp_info["smtp_user"], password)
        srv.send_message(msg)

    updated = set_draft_status(draft_id, "sent")
    _write_eml("sent", draft_id, smtp_info["smtp_user"], recipient, draft["subject"], draft["body"])
    log_event("email", "smtp_sent", f"Sent approved draft #{draft_id} to {recipient}")
    return updated


def auto_send_approved_queue(max_batch: int = 3) -> dict[str, Any]:
    """Automatically send ONLY user-approved drafts when Auto-Send is explicitly enabled in Settings."""
    cfg = load_settings()
    if is_paused():
        return {"status": "paused", "sent": 0, "skipped": 0}
    if not cfg.get("auto_send_approved", False):
        return {"status": "disabled", "sent": 0, "skipped": 0}
    smtp_info = smtp_configured()
    if not smtp_info["configured"]:
        return {"status": "no_smtp", "sent": 0, "skipped": 0}

    cap = int(cfg.get("max_daily_sends", 15))
    used = get_daily_sends()
    remaining = max(0, cap - used)
    if remaining <= 0:
        return {"status": "cap_reached", "sent": 0, "skipped": 0}

    cutoff = (datetime.now(timezone.utc) - timedelta(hours=72)).isoformat(timespec="seconds")
    sent_count = 0
    skipped = 0
    with connect() as conn:
        approved = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM drafts WHERE status='approved' ORDER BY id ASC LIMIT ?",
                (min(max_batch, remaining),),
            ).fetchall()
        ]
        recent_recipients = {
            r["recipient"].strip().lower()
            for r in conn.execute(
                "SELECT recipient FROM drafts WHERE status='sent' AND sent_at >= ?",
                (cutoff,),
            ).fetchall()
            if r["recipient"]
        }

    for draft in approved:
        rec = (draft.get("recipient") or "").strip()
        if not validate_email(rec) or rec.lower() in recent_recipients:
            skipped += 1
            continue
        if contains_raw_secret(draft.get("body", "")) or contains_raw_secret(draft.get("subject", "")):
            skipped += 1
            continue
        try:
            send_draft_via_smtp(int(draft["id"]), rec, human_confirmed=True)
            recent_recipients.add(rec.lower())
            sent_count += 1
        except Exception as exc:
            log_event("email", "auto_send_error", f"Draft #{draft['id']} skipped: {exc}", level="warning")
            skipped += 1

    if sent_count > 0:
        log_event("email", "auto_send_batch", f"Auto-sent {sent_count} approved draft(s) cleanly")
    return {"status": "completed", "sent": sent_count, "skipped": skipped}


def _extract_domain(url_or_email: str) -> str:
    s = (url_or_email or "").strip().lower()
    if "@" in s:
        dom = s.split("@")[-1].strip()
    else:
        dom = (urlparse(s if "://" in s else "https://" + s).hostname or "").lower()
    dom = re.sub(r"^www\.", "", dom)
    if dom in {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "proton.me", "protonmail.com", "github.com"}:
        return ""
    return dom


def sync_imap_inbox(limit: int = 15) -> dict[str, Any]:
    """Read-only Gmail IMAP inbox sync that automatically detects & matches lead replies."""
    cfg = load_settings()
    smtp_info = smtp_configured()
    if not smtp_info["configured"]:
        return {
            "status": "blocked",
            "synced": 0,
            "matched_replies": 0,
            "reason": "Gmail App Password not saved yet (add in Settings for automatic inbox reply tracking).",
        }
    password = get_gmail_app_password()
    synced = 0
    matched_replies = 0
    now = utc_now()
    with imaplib.IMAP4_SSL(cfg.get("imap_host", "imap.gmail.com"), int(cfg.get("imap_port", 993))) as imap:
        imap.login(smtp_info["smtp_user"], password)
        imap.select("INBOX", readonly=True)
        _, data = imap.search(None, "ALL")
        ids = (data[0].split() if data and data[0] else [])[-limit:]
        with connect() as conn:
            leads = [dict(r) for r in conn.execute("SELECT id, name, contact_email, website, stage, deal_usd FROM leads").fetchall()]
            email_to_lead = {l["contact_email"].strip().lower(): l for l in leads if l.get("contact_email")}
            domain_to_lead = {}
            for l in leads:
                for src in (l.get("contact_email", ""), l.get("website", "")):
                    d = _extract_domain(src)
                    if d and d not in domain_to_lead:
                        domain_to_lead[d] = l

            for msg_id in reversed(ids):
                _, msg_data = imap.fetch(msg_id, "(RFC822.HEADER)")
                if not msg_data or not msg_data[0]:
                    continue
                parsed = email.message_from_bytes(msg_data[0][1])
                uid = str(parsed.get("Message-ID") or f"imap:{msg_id.decode()}")[:180]
                raw_from = str(parsed.get("From", ""))
                _, from_email = parseaddr(raw_from)
                from_email_low = (from_email or "").strip().lower()
                from_dom = _extract_domain(from_email_low)

                sender = sanitize_untrusted_text(raw_from, 160)
                subject = sanitize_untrusted_text(str(parsed.get("Subject", "(no subject)")), 200)
                date_str = sanitize_untrusted_text(str(parsed.get("Date", now)), 80)

                matched_lead = email_to_lead.get(from_email_low) or (domain_to_lead.get(from_dom) if from_dom else None)
                low = (subject + " " + sender).lower()
                is_reply = bool(matched_lead) or any(
                    k in low for k in ("re:", "scope", "sprint", "call", "invoice", "upwork", "wise", "skydo", "bounty")
                )
                kind = "client_reply" if is_reply else "general"
                cur = conn.execute(
                    """INSERT OR IGNORE INTO inbox_messages(msg_uid, sender, subject, snippet, classification, received_at, created_at)
                       VALUES(?,?,?,?,?,?,?)""",
                    (uid, sender, subject, mask_secrets(subject), kind, date_str, now),
                )
                if cur.rowcount > 0:
                    synced += 1

                # Automatically upgrade lead stage from sent -> replied when a tracked company replies!
                if matched_lead and matched_lead["stage"] in {"sent", "drafted"} and from_email_low != smtp_info["smtp_user"].lower():
                    conn.execute(
                        "UPDATE leads SET stage='replied', updated_at=? WHERE id=?",
                        (now, matched_lead["id"]),
                    )
                    matched_lead["stage"] = "replied"
                    matched_replies += 1
                    create_task(
                        "email",
                        f"reply:{matched_lead['id']}",
                        f"HOT REPLY from {matched_lead['name']} — book call now!",
                        f"Subject: {subject} · From: {from_email_low} · Target 50% deposit (${int(matched_lead['deal_usd']//2):,}).",
                        due_at=now,
                    )
                    log_event("email", "auto_reply_matched", f"Auto-detected reply from {matched_lead['name']} ({from_email_low})")

    log_event("email", "imap_sync", f"Synced {synced} inbox headers · auto-matched {matched_replies} lead replies")
    return {"status": "completed", "synced": synced, "matched_replies": matched_replies}
