"""Non-tech-friendly connection manager for GitHub, Gmail (App Password), and Payout accounts.

Secrets are stored ONLY in a local loopback-only file (`data/.secrets.json`), never returned
in plain text over HTTP, and never written to logs.
"""
from __future__ import annotations

import imaplib
import json
import os
import smtplib
import subprocess
from pathlib import Path
from typing import Any

from .config import NO_WINDOW, at_root, find_gh_exe, load_profile, load_settings, save_profile, save_settings
from .db import log_event
from .security import validate_email

SECRETS_FILE = at_root("data/.secrets.json")


def _load_secrets() -> dict[str, str]:
    if not SECRETS_FILE.is_file():
        return {}
    try:
        data = json.loads(SECRETS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_secrets(updates: dict[str, str]) -> None:
    SECRETS_FILE.parent.mkdir(parents=True, exist_ok=True)
    current = _load_secrets()
    for k, v in updates.items():
        if v:
            current[k] = v
        elif k in current:
            del current[k]
    SECRETS_FILE.write_text(json.dumps(current, indent=2), encoding="utf-8")


def get_gmail_app_password() -> str:
    """Resolve Gmail App Password from env var first, then local protected secrets file."""
    cfg = load_settings()
    env_key = cfg.get("smtp_password_env", "REVENUE_OS_SMTP_APP_PASSWORD")
    env_val = os.environ.get(env_key, "").strip()
    if env_val:
        return env_val
    return (_load_secrets().get("gmail_app_password") or "").strip()


def check_github_status() -> dict[str, Any]:
    try:
        proc = subprocess.run(
            [find_gh_exe(), "api", "user", "--jq", ".login"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
            check=False,
            creationflags=NO_WINDOW,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return {"connected": True, "username": proc.stdout.strip(), "message": f"Connected as @{proc.stdout.strip()}"}
        return {"connected": False, "username": "", "message": "Not signed in to GitHub yet"}
    except FileNotFoundError:
        return {"connected": False, "username": "", "message": "GitHub CLI (gh) not installed"}
    except Exception as exc:
        return {"connected": False, "username": "", "message": str(exc)[:140]}


def connect_github_with_token(token: str) -> dict[str, Any]:
    """Authenticate GitHub CLI safely using a Personal Access Token via stdin (never logged)."""
    clean = (token or "").strip()
    if len(clean) < 12:
        raise ValueError("Please paste a valid GitHub Personal Access Token.")
    proc = subprocess.run(
        [find_gh_exe(), "auth", "login", "--with-token"],
        input=clean + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
        check=False,
        creationflags=NO_WINDOW,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "GitHub sign-in failed").strip()[:200]
        raise RuntimeError(err)
    status = check_github_status()
    if status.get("username"):
        save_profile({"github_handle": status["username"]})
    log_event("orchestrator", "github_connected", status.get("message", "GitHub connected"))
    return status


def launch_github_web_login() -> dict[str, Any]:
    """Start interactive browser sign-in in a new Windows terminal if user prefers one-click OAuth."""
    try:
        gh_exe = find_gh_exe()
        subprocess.Popen(
            ["cmd", "/c", "start", "GitHub Sign-In", "cmd", "/k", f'"{gh_exe}" auth login -h github.com -p https -w'],
            shell=False,
        )
        return {"launched": True, "message": "Opened GitHub sign-in window. Complete sign-in there, then click Refresh."}
    except Exception as exc:
        return {"launched": False, "message": f"Could not launch window: {exc}"}


def save_gmail_connection(email_addr: str, app_password: str = "") -> dict[str, Any]:
    clean_email = (email_addr or "").strip()
    if clean_email and not validate_email(clean_email):
        raise ValueError("Please enter a valid Gmail address.")
    save_settings({"smtp_user": clean_email})
    if clean_email:
        save_profile({"email": clean_email})
    if app_password.strip():
        # Strip spaces Gmail puts between 4-char blocks automatically!
        compact_pw = app_password.replace(" ", "").strip()
        _save_secrets({"gmail_app_password": compact_pw})
    log_event("email", "gmail_updated", f"Updated Gmail connection for {clean_email or '(cleared)'}")
    return get_connections_status()["gmail"]


def disconnect_gmail() -> dict[str, Any]:
    save_settings({"smtp_user": ""})
    _save_secrets({"gmail_app_password": ""})
    log_event("email", "gmail_disconnected", "Cleared saved Gmail credentials")
    return get_connections_status()["gmail"]


def test_gmail_connection() -> dict[str, Any]:
    cfg = load_settings()
    user = (cfg.get("smtp_user") or "").strip()
    pw = get_gmail_app_password()
    if not user or not pw:
        return {"ok": False, "message": "Enter both your Gmail address and 16-character App Password first."}
    try:
        with smtplib.SMTP(cfg.get("smtp_host", "smtp.gmail.com"), int(cfg.get("smtp_port", 587)), timeout=12) as srv:
            srv.starttls()
            srv.login(user, pw)
        with imaplib.IMAP4_SSL(cfg.get("imap_host", "imap.gmail.com"), int(cfg.get("imap_port", 993))) as imap:
            imap.login(user, pw)
            imap.logout()
        log_event("email", "gmail_verified", f"Verified live Gmail SMTP & IMAP for {user}")
        return {"ok": True, "message": f"Connected & verified! Ready to send approved emails as {user}."}
    except Exception as exc:
        return {"ok": False, "message": f"Gmail sign-in failed: {str(exc)[:180]}"}


def get_connections_status() -> dict[str, Any]:
    cfg = load_settings()
    prof = load_profile()
    gh = check_github_status()
    gmail_user = (cfg.get("smtp_user") or "").strip()
    has_pw = bool(get_gmail_app_password())
    return {
        "github": gh,
        "gmail": {
            "connected": bool(gmail_user and has_pw),
            "email": gmail_user or prof.get("email", ""),
            "has_app_password": has_pw,
            "message": f"Direct send ready ({gmail_user})" if (gmail_user and has_pw) else "Browser compose ready (add App Password for 1-click send)",
        },
        "payouts": {
            "configured": bool((prof.get("payout_rails") or "").strip()),
            "rails": prof.get("payout_rails", ""),
            "monthly_target_usd": cfg.get("monthly_target_usd", 5000),
            "max_daily_sends": cfg.get("max_daily_sends", 15),
        },
        "profile": {
            "name": prof.get("name", ""),
            "email": prof.get("email", ""),
            "public_tool_url": prof.get("public_tool_url", ""),
        },
    }
