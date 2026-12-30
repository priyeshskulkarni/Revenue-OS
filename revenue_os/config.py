"""Configuration, paths, profile, frozen-exe bootstrap, and kill-switch management for Revenue_OS."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

IS_FROZEN = bool(getattr(sys, "frozen", False))
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)).resolve()
ROOT_DIR = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parent.parent
SETTINGS_PATH = ROOT_DIR / "settings.json"
PROFILE_PATH = ROOT_DIR / "profile.json"
NO_WINDOW: int = int(getattr(subprocess, "CREATE_NO_WINDOW", 0)) if os.name == "nt" else 0


def bundle_path(rel: str | Path) -> Path:
    """Resolve a read-only bundled resource (UI assets, default configs, embedded packages)."""
    p = Path(rel)
    if p.is_absolute():
        return p
    cand = (BUNDLE_DIR / p).resolve()
    if cand.exists():
        return cand
    return (ROOT_DIR / p).resolve()


def at_root(rel: str | Path) -> Path:
    """Resolve a writable user-data path next to Revenue_OS.exe (or workspace root in dev)."""
    p = Path(rel)
    return p if p.is_absolute() else (ROOT_DIR / p).resolve()


def bootstrap_runtime_files() -> None:
    """Ensure writable settings.json, profile.json, and initial reports exist beside the .exe."""
    ROOT_DIR.mkdir(parents=True, exist_ok=True)
    for fname, fallback in (
        ("settings.json", "settings.example.json"),
        ("profile.json", "profile.example.json"),
    ):
        dst = ROOT_DIR / fname
        if dst.is_file():
            continue
        for candidate in (BUNDLE_DIR / fname, BUNDLE_DIR / fallback, ROOT_DIR / fallback):
            if candidate.is_file() and candidate.resolve() != dst.resolve():
                shutil.copy2(candidate, dst)
                break
    # Seed bundled initial reports on first launch of a portable exe if reports/ is empty
    dst_reports = ROOT_DIR / "reports"
    src_reports = BUNDLE_DIR / "reports"
    if src_reports.is_dir() and src_reports.resolve() != dst_reports.resolve():
        if not dst_reports.exists() or not any(dst_reports.iterdir()):
            shutil.copytree(src_reports, dst_reports, dirs_exist_ok=True)


def ensure_dirs(settings: dict[str, Any] | None = None) -> None:
    bootstrap_runtime_files()
    cfg = settings or load_settings()
    for key in ("reports_dir", "outbox_dir"):
        at_root(cfg[key]).mkdir(parents=True, exist_ok=True)
    at_root(cfg["database"]).parent.mkdir(parents=True, exist_ok=True)
    at_root("logs").mkdir(parents=True, exist_ok=True)
    for sub in ("pending", "approved", "sent", "rejected"):
        (at_root(cfg["outbox_dir"]) / sub).mkdir(parents=True, exist_ok=True)


def load_settings() -> dict[str, Any]:
    bootstrap_runtime_files()
    with SETTINGS_PATH.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    # Safe defaults for newly added fields
    data.setdefault("theme", "dark")
    data.setdefault("autopilot_enabled", True)
    data.setdefault("auto_send_approved", False)
    data.setdefault("autopilot_interval_minutes", 45)
    data.setdefault("reply_sync_interval_minutes", 15)
    data.setdefault("default_campaign_topic", "all")
    if os.environ.get("REVENUE_OS_DB"):
        data["database"] = os.environ["REVENUE_OS_DB"]
    return data


def save_settings(updates: dict[str, Any]) -> dict[str, Any]:
    current = load_settings()
    allowed = {
        "monthly_target_usd",
        "max_daily_sends",
        "max_leads_per_scout",
        "audit_timeout_seconds",
        "scout_star_min",
        "scout_star_max",
        "smtp_host",
        "smtp_port",
        "smtp_user",
        "imap_host",
        "imap_port",
        "account_isolation_tier",
        "theme",
        "autopilot_enabled",
        "auto_send_approved",
        "autopilot_interval_minutes",
        "reply_sync_interval_minutes",
        "default_campaign_topic",
        "scheduler_enabled_on_start",
    }
    for k, v in updates.items():
        if k in allowed:
            if k == "theme" and v not in {"dark", "light"}:
                continue
            current[k] = v
    with SETTINGS_PATH.open("w", encoding="utf-8") as fh:
        json.dump(current, fh, indent=2, ensure_ascii=False)
    return current


def load_profile() -> dict[str, Any]:
    bootstrap_runtime_files()
    with PROFILE_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def save_profile(updates: dict[str, Any]) -> dict[str, Any]:
    current = load_profile()
    for k in ("name", "email", "github_handle", "public_tool_url", "location", "payout_rails", "skills", "offers"):
        if k in updates:
            current[k] = updates[k]
    with PROFILE_PATH.open("w", encoding="utf-8") as fh:
        json.dump(current, fh, indent=2, ensure_ascii=False)
    return current


def pause_flag_path() -> Path:
    return at_root(load_settings().get("pause_flag_file", "PAUSE_ALL"))


def is_paused() -> bool:
    return pause_flag_path().exists()


def set_paused(paused: bool) -> bool:
    flag = pause_flag_path()
    if paused:
        flag.write_text("PAUSED BY USER\n", encoding="utf-8")
    elif flag.exists():
        flag.unlink()
    return is_paused()


def find_gh_exe() -> str:
    """Resolve `gh` reliably on Windows even before a shell/session PATH refresh or inside a frozen exe."""
    found = shutil.which("gh")
    if found:
        return found
    for candidate in (
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "GitHub CLI" / "gh.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "GitHub CLI" / "gh.exe",
        Path(r"C:\Program Files (x86)\GitHub CLI\gh.exe"),
    ):
        if candidate.is_file():
            return str(candidate)
    return "gh"


def find_git_exe() -> str:
    """Resolve `git` reliably on Windows even inside a frozen exe."""
    found = shutil.which("git")
    if found:
        return found
    for candidate in (
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "cmd" / "git.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "git.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Git" / "cmd" / "git.exe",
    ):
        if candidate.is_file():
            return str(candidate)
    return "git"
