"""Loopback-only HTTP server and REST API for Revenue_OS (127.0.0.1:8788)."""
from __future__ import annotations

import argparse
import json
import mimetypes
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from .browser_service import explore_url, has_native_desktop_browser, open_native_browser_window
from .config import at_root, bundle_path, ensure_dirs, is_paused, load_profile, load_settings, save_profile, save_settings, set_paused
from .connections import (
    connect_github_with_token,
    disconnect_gmail,
    get_connections_status,
    launch_github_web_login,
    save_gmail_connection,
    test_gmail_connection,
)
from .db import (
    compute_live_analysis,
    init_db,
    list_audit_log,
    list_bounties,
    list_drafts,
    list_inbox,
    list_leads,
    list_tasks,
    log_event,
    record_revenue_event,
    set_task_done,
    update_bounty_status,
    update_lead_stage,
    upsert_lead,
)
from .email_service import (
    create_draft,
    gmail_compose_url,
    mailto_url,
    send_draft_via_smtp,
    set_draft_status,
    smtp_configured,
    update_draft,
)
from .engine import Coordinator, boot_coordinator
from .shipcheck_runner import run_shipcheck_audit

STATIC_DIR = bundle_path("revenue_os/ui")
MAX_BODY = 128_000


def _enrich_draft(d: dict[str, Any]) -> dict[str, Any]:
    out = dict(d)
    out["gmail_compose_url"] = gmail_compose_url(out.get("recipient", ""), out.get("subject", ""), out.get("body", ""))
    out["mailto_url"] = mailto_url(out.get("recipient", ""), out.get("subject", ""), out.get("body", ""))
    return out


def make_handler(coord: Coordinator):
    class Handler(BaseHTTPRequestHandler):
        server_version = "RevenueOS/1.0"
        timeout = 15

        def log_message(self, fmt: str, *args: Any) -> None:
            # Never log credentials or email bodies
            pass

        def _local_host(self) -> bool:
            port = self.server.server_port
            host = (self.headers.get("Host") or "").lower()
            return host in {f"127.0.0.1:{port}", f"localhost:{port}"}

        def _origin_safe(self) -> bool:
            origin = self.headers.get("Origin", "")
            host = self.headers.get("Host", "")
            if not origin:
                return True
            return origin.lower() == f"http://{host.lower()}"

        def _json(self, payload: Any, status: int = 200) -> None:
            raw = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(raw)

        def _read_body(self) -> dict[str, Any]:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError as exc:
                raise ValueError("Invalid Content-Length") from exc
            if length < 0 or length > MAX_BODY:
                raise ValueError("Request body too large")
            raw = self.rfile.read(length) if length > 0 else b""
            if self.headers.get("X-Office-Action") != "human":
                raise PermissionError("Mutating requests require X-Office-Action: human header")
            if not self._origin_safe():
                raise PermissionError("Cross-origin request rejected")
            if not raw:
                return {}
            val = json.loads(raw.decode("utf-8"))
            if not isinstance(val, dict):
                raise ValueError("JSON object expected")
            return val

        def _serve_file(self, base: Path, rel_path: str, allow_inline_report: bool = False) -> None:
            clean_rel = unquote(rel_path).lstrip("/")
            resolved = (base / clean_rel).resolve()
            if not resolved.is_relative_to(base.resolve()) or not resolved.is_file():
                self.send_error(404)
                return
            ext = resolved.suffix.lower()
            mime_overrides = {
                ".js": "application/javascript; charset=utf-8",
                ".mjs": "application/javascript; charset=utf-8",
                ".css": "text/css; charset=utf-8",
                ".html": "text/html; charset=utf-8",
                ".svg": "image/svg+xml",
                ".json": "application/json; charset=utf-8",
            }
            mime = mime_overrides.get(ext) or mimetypes.guess_type(str(resolved))[0] or "application/octet-stream"
            data = resolved.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            if allow_inline_report:
                # Local shipcheck HTML reports use inline style/script for severity filter
                self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'none'; object-src 'none'")
            else:
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'",
                )
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            if not self._local_host():
                self._json({"error": "Loopback access only (127.0.0.1)"}, 403)
                return
            route = urlsplit(self.path).path
            try:
                if route == "/api/state":
                    snap = coord.snapshot()
                    snap["native_desktop_browser"] = has_native_desktop_browser()
                    snap["smtp"] = smtp_configured()
                    self._json(snap)
                    return
                if route == "/api/leads":
                    self._json(list_leads(200))
                    return
                if route == "/api/bounties":
                    self._json(list_bounties(100))
                    return
                if route == "/api/drafts":
                    self._json([_enrich_draft(d) for d in list_drafts(120)])
                    return
                if route == "/api/tasks":
                    self._json(list_tasks(100))
                    return
                if route == "/api/inbox":
                    self._json(list_inbox(80))
                    return
                if route == "/api/logs":
                    self._json(list_audit_log(120))
                    return
                if route == "/api/settings":
                    cfg = load_settings()
                    cfg["paused"] = is_paused()
                    cfg["smtp"] = smtp_configured()
                    self._json(cfg)
                    return
                if route == "/api/profile":
                    self._json(load_profile())
                    return
                if route == "/api/connections":
                    self._json(get_connections_status())
                    return
                if route == "/api/analysis":
                    self._json(compute_live_analysis())
                    return
                if route == "/api/reports":
                    rep_root = at_root(load_settings()["reports_dir"])
                    files = []
                    if rep_root.is_dir():
                        for p in sorted(rep_root.rglob("*"), key=lambda x: x.stat().st_mtime, reverse=True):
                            if p.is_file() and p.suffix.lower() in {".html", ".md"}:
                                rel = p.relative_to(rep_root).as_posix()
                                files.append({"name": p.name, "rel": rel, "url": f"/reports/{rel}", "ext": p.suffix.lower()})
                    self._json(files[:40])
                    return
                if route.startswith("/reports/"):
                    rep_root = at_root(load_settings()["reports_dir"])
                    self._serve_file(rep_root, route[len("/reports/"):], allow_inline_report=True)
                    return
                if route == "/" or route == "":
                    self._serve_file(STATIC_DIR, "index.html")
                    return
                self._serve_file(STATIC_DIR, route)
            except KeyError as exc:
                self._json({"error": str(exc)}, 404)
            except Exception as exc:
                self._json({"error": str(exc)}, 500)

        def do_POST(self) -> None:
            if not self._local_host():
                self._json({"error": "Loopback access only (127.0.0.1)"}, 403)
                return
            route = urlsplit(self.path).path
            try:
                body = self._read_body()

                if route == "/api/campaign/start":
                    name = str(body.get("name") or "Daily $5K All-Stack Revenue Sprint")
                    default_topic = str(load_settings().get("default_campaign_topic", "all") or "all")
                    topic = str(body.get("topic") or default_topic).strip() or "all"
                    self._json(coord.launch_campaign(name=name, topic=topic))
                    return

                if route == "/api/theme":
                    theme = str(body.get("theme") or "dark").strip().lower()
                    if theme not in {"dark", "light"}:
                        raise ValueError("Theme must be 'dark' or 'light'")
                    saved = save_settings({"theme": theme})
                    self._json({"theme": saved["theme"]})
                    return

                if route == "/api/autopilot/toggle":
                    enabled = bool(body.get("enabled", True))
                    save_settings({"autopilot_enabled": enabled})
                    res = coord.start_scheduler() if enabled else coord.stop_scheduler()
                    self._json({"autopilot_enabled": enabled, **res})
                    return

                if route == "/api/bounties/status":
                    updated = update_bounty_status(
                        int(body["bounty_id"]),
                        str(body["status"]),
                        str(body["notes"]) if body.get("notes") is not None else None,
                    )
                    log_event("bounty", "bounty_updated", f"{updated['issue_key']} -> {updated['status']}")
                    self._json(updated)
                    return

                if route == "/api/agents/run":
                    agent = str(body.get("agent") or "")
                    kwargs = body.get("kwargs") if isinstance(body.get("kwargs"), dict) else {}
                    async_mode = bool(body.get("async", True))
                    self._json(coord.run_single_agent(agent, kwargs=kwargs, async_mode=async_mode))
                    return

                if route == "/api/scheduler/start":
                    self._json(coord.start_scheduler())
                    return

                if route == "/api/scheduler/stop":
                    self._json(coord.stop_scheduler())
                    return

                if route == "/api/pause":
                    paused = bool(body.get("paused", True))
                    state = set_paused(paused)
                    log_event("orchestrator", "kill_switch", f"PAUSE_ALL set to {state}", level="warning" if state else "info")
                    self._json({"paused": state})
                    return

                if route == "/api/leads":
                    lead = upsert_lead(body)
                    log_event("scheduler", "lead_added", f"Added lead: {lead['name']} (${lead['deal_usd']})")
                    self._json(lead, 201)
                    return

                if route == "/api/leads/stage":
                    lead_id = int(body["lead_id"])
                    stage = str(body["stage"])
                    deal_usd = int(body["deal_usd"]) if body.get("deal_usd") is not None else None
                    contact_email = str(body["contact_email"]) if body.get("contact_email") is not None else None
                    updated = update_lead_stage(lead_id, stage, deal_usd=deal_usd, contact_email=contact_email)
                    log_event("scheduler", "stage_updated", f"{updated['name']} -> {stage}")
                    self._json(updated)
                    return

                if route == "/api/audit/run":
                    repo_url = str(body.get("repo_url") or "").strip()
                    lead_id = int(body["lead_id"]) if body.get("lead_id") is not None else None
                    if not repo_url.startswith("https://github.com/"):
                        raise ValueError("Provide a valid public https://github.com/owner/repo URL")
                    res = run_shipcheck_audit(repo_url, lead_id=lead_id)
                    self._json(res)
                    return

                if route == "/api/drafts":
                    draft = create_draft(
                        recipient=str(body.get("recipient") or ""),
                        subject=str(body.get("subject") or ""),
                        body=str(body.get("body") or ""),
                        lead_id=int(body["lead_id"]) if body.get("lead_id") else None,
                        channel=str(body.get("channel") or "email"),
                        evidence_summary=str(body.get("evidence_summary") or ""),
                    )
                    self._json(draft, 201)
                    return

                if route == "/api/drafts/update":
                    updated = update_draft(
                        int(body["draft_id"]),
                        str(body.get("recipient") or ""),
                        str(body.get("subject") or ""),
                        str(body.get("body") or ""),
                    )
                    self._json(updated)
                    return

                if route == "/api/drafts/status":
                    updated = set_draft_status(int(body["draft_id"]), str(body["status"]))
                    self._json(_enrich_draft(updated))
                    return

                if route == "/api/drafts/send":
                    sent = send_draft_via_smtp(
                        int(body["draft_id"]),
                        str(body.get("confirm_recipient") or ""),
                        bool(body.get("human_confirmed", False)),
                    )
                    self._json(_enrich_draft(sent))
                    return

                if route == "/api/tasks/toggle":
                    updated = set_task_done(int(body["task_id"]), bool(body.get("done", True)))
                    self._json(updated)
                    return

                if route == "/api/revenue":
                    ev = record_revenue_event(
                        label=str(body.get("label") or "Client Deposit"),
                        amount_usd=float(body.get("amount_usd") or 0),
                        event_type=str(body.get("event_type") or "deposit"),
                        rail=str(body.get("rail") or "Wise/Skydo"),
                        fira_ref=str(body.get("fira_ref") or ""),
                        lead_id=int(body["lead_id"]) if body.get("lead_id") else None,
                    )
                    log_event("analytics", "revenue_recorded", f"+${ev['amount_usd']:,.2f} ({ev['label']})")
                    self._json(ev, 201)
                    return

                if route == "/api/browser/explore":
                    url = str(body.get("url") or "").strip()
                    self._json(explore_url(url))
                    return

                if route == "/api/browser/native-open":
                    url = str(body.get("url") or "").strip()
                    title = str(body.get("title") or "Revenue_OS In-App Browser")[:90]
                    self._json(open_native_browser_window(url, title))
                    return

                if route == "/api/settings":
                    self._json(save_settings(body))
                    return

                if route == "/api/profile":
                    self._json(save_profile(body))
                    return

                if route == "/api/connections/github/token":
                    self._json(connect_github_with_token(str(body.get("token") or "")))
                    return

                if route == "/api/connections/github/web":
                    self._json(launch_github_web_login())
                    return

                if route == "/api/connections/gmail/save":
                    self._json(
                        save_gmail_connection(
                            str(body.get("email") or ""),
                            str(body.get("app_password") or ""),
                        )
                    )
                    return

                if route == "/api/connections/gmail/disconnect":
                    self._json(disconnect_gmail())
                    return

                if route == "/api/connections/gmail/test":
                    self._json(test_gmail_connection())
                    return

                self._json({"error": f"Unknown endpoint: {route}"}, 404)
            except PermissionError as exc:
                self._json({"error": str(exc)}, 403)
            except ValueError as exc:
                self._json({"error": str(exc)}, 400)
            except KeyError as exc:
                self._json({"error": str(exc)}, 404)
            except Exception as exc:
                self._json({"error": str(exc)}, 500)

    return Handler


def create_server(
    host: str | None = None,
    port: int | None = None,
    seed: bool = True,
    start_autopilot: bool = False,
) -> tuple[ThreadingHTTPServer, Coordinator]:
    ensure_dirs()
    init_db(seed=seed)
    coord = boot_coordinator()
    cfg = load_settings()
    if start_autopilot and cfg.get("autopilot_enabled", True) and not is_paused():
        coord.start_scheduler()
    bind_host = host or cfg.get("host", "127.0.0.1")
    bind_port = int(port if port is not None else cfg.get("port", 8788))
    if bind_host not in {"127.0.0.1", "localhost"}:
        raise ValueError("Revenue_OS strictly binds to loopback (127.0.0.1) for security")
    srv = ThreadingHTTPServer((bind_host, bind_port), make_handler(coord))
    return srv, coord


def main() -> None:
    parser = argparse.ArgumentParser(description="Revenue_OS Local Multi-Agent Server")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    srv, coord = create_server(host=args.host, port=args.port, start_autopilot=True)
    url = f"http://{srv.server_address[0]}:{srv.server_address[1]}"
    print(f"[Revenue_OS] Running at {url} (loopback-only · Auto-Pilot active · Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n[Revenue_OS] Shutting down cleanly…")
    finally:
        coord.stop_scheduler()
        srv.server_close()


if __name__ == "__main__":
    main()
