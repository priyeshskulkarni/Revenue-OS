"""Native Windows Desktop Executable launcher using pywebview (Edge WebView2).

Runs the loopback Revenue_OS server & Auto-Pilot engine in-process and enables real native
child browser windows for Gmail, Upwork, LinkedIn, GitHub, X, HackerOne, Immunefi, and Skydo/Wise.
Supports `--headless-check` to verify frozen executable integrity end-to-end.
"""
from __future__ import annotations

import json
import sys
import threading
import traceback
import urllib.request
import webbrowser
from datetime import datetime, timezone

from .browser_service import register_desktop_browser_opener
from .config import IS_FROZEN, ROOT_DIR, at_root, ensure_dirs
from .server import create_server


def _log_desktop(message: str) -> None:
    try:
        log_file = at_root("logs/desktop.log")
        log_file.parent.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with log_file.open("a", encoding="utf-8") as fh:
            fh.write(f"[{ts}] {message}\n")
    except Exception:
        pass


def _run_headless_check() -> int:
    """Self-test mode for verifying frozen Revenue_OS.exe startup, assets, DB, and APIs."""
    ensure_dirs()
    srv, coord = create_server(port=0, start_autopilot=True)
    port = srv.server_address[1]
    base = f"http://127.0.0.1:{port}"
    thread = threading.Thread(target=srv.serve_forever, name="revenue-os-selfcheck", daemon=True)
    thread.start()
    try:
        checks = {}
        for path in ("/", "/styles.css", "/app.js", "/office3d_scene.js", "/vendor/three.module.min.js", "/api/state", "/api/connections", "/api/analysis"):
            with urllib.request.urlopen(base + path, timeout=10) as resp:
                body = resp.read()
                checks[path] = {"status": resp.status, "bytes": len(body), "ctype": resp.headers.get("Content-Type", "")}
        state = json.loads(urllib.request.urlopen(base + "/api/state", timeout=10).read().decode("utf-8"))
        conns = json.loads(urllib.request.urlopen(base + "/api/connections", timeout=10).read().decode("utf-8"))
        report = {
            "ok": True,
            "frozen": IS_FROZEN,
            "root_dir": str(ROOT_DIR),
            "autopilot_running": state.get("scheduler_running"),
            "theme": state.get("theme"),
            "agents": len(state.get("agents") or []),
            "github_connected": conns.get("github", {}).get("connected"),
            "github_user": conns.get("github", {}).get("username"),
            "analysis_pace_usd": state.get("analysis", {}).get("daily_pace_needed_usd"),
            "checks": checks,
        }
        print(json.dumps(report, indent=2))
        _log_desktop(f"Headless self-check PASSED (frozen={IS_FROZEN}, agents={report['agents']}, gh={report['github_user']})")
        return 0
    except Exception as exc:
        _log_desktop(f"Headless self-check FAILED: {exc}\n{traceback.format_exc()}")
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1
    finally:
        coord.stop_scheduler()
        srv.shutdown()
        srv.server_close()


def launch_desktop() -> None:
    if "--headless-check" in sys.argv:
        raise SystemExit(_run_headless_check())

    ensure_dirs()
    _log_desktop(f"Launching Revenue_OS desktop app (frozen={IS_FROZEN}, root={ROOT_DIR})")

    try:
        srv, coord = create_server(start_autopilot=True)
    except OSError:
        # If port 8788 is already serving in another window, bind a free loopback port cleanly.
        srv, coord = create_server(port=0, start_autopilot=True)
    url = f"http://{srv.server_address[0]}:{srv.server_address[1]}"
    thread = threading.Thread(target=srv.serve_forever, name="revenue-os-http", daemon=True)
    thread.start()

    try:
        import webview  # type: ignore
    except Exception as exc:
        _log_desktop(f"pywebview unavailable ({exc}); falling back to system browser at {url}")
        webbrowser.open(url)
        try:
            thread.join()
        except KeyboardInterrupt:
            pass
        finally:
            coord.stop_scheduler()
            srv.server_close()
        return

    storage_dir = str(at_root("data/webview_profile"))

    def open_child_browser(target_url: str, title: str = "Revenue_OS In-App Browser") -> None:
        webview.create_window(
            title=title,
            url=target_url,
            width=1220,
            height=820,
            resizable=True,
        )

    register_desktop_browser_opener(open_child_browser)

    webview.create_window(
        title="Revenue_OS — Automated AI Revenue Office ($5,000/mo)",
        url=url,
        width=1480,
        height=920,
        min_size=(1024, 680),
        resizable=True,
    )
    try:
        webview.start(private_mode=False, storage_path=storage_dir)
    except Exception as exc:
        _log_desktop(f"WebView2 start error ({exc}), opening fallback browser at {url}\n{traceback.format_exc()}")
        webbrowser.open(url)
        thread.join()
    finally:
        coord.stop_scheduler()
        srv.shutdown()
        srv.server_close()
        _log_desktop("Revenue_OS desktop app exited cleanly")


if __name__ == "__main__":
    launch_desktop()
