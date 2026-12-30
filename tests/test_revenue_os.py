"""Automated test suite for Revenue_OS security, DB, agents, email gates, and loopback API."""
from __future__ import annotations

import http.client
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

from revenue_os import config, db, email_service, security
from revenue_os.server import create_server


class RevenueOSSecurityAndDBTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db_env = os.environ.get("REVENUE_OS_DB")
        os.environ["REVENUE_OS_DB"] = str(Path(self.tmp.name) / "test.sqlite3")
        config.set_paused(False)
        db.init_db(seed=True)

    def tearDown(self):
        config.set_paused(False)
        if self.old_db_env is None:
            os.environ.pop("REVENUE_OS_DB", None)
        else:
            os.environ["REVENUE_OS_DB"] = self.old_db_env
        self.tmp.cleanup()

    def test_seed_loads_8_real_startups_and_dedups(self):
        leads = db.list_leads()
        self.assertEqual(len(leads), 8)
        # Re-upserting an existing repo must update, not duplicate
        db.upsert_lead({"repo_full_name": "Pomerado/pomerado", "name": "Pomerado", "deal_usd": 2500})
        self.assertEqual(len(db.list_leads()), 8)

    def test_false_positive_firewall_strips_test_fixtures_and_keeps_real_high(self):
        raw = [
            {"severity": "critical", "rule": "SEC-OPENAI", "path": "typescript/tests/support/credential-masking-corpus.ts", "line": 151, "snippet": "fake token"},
            {"severity": "critical", "rule": "SEC-GEMINI", "path": "tests/data/checkout/anthropologie.html", "line": 833, "snippet": "maps.googleapis.com/maps/api/js?key=AIzaTest"},
            {"severity": "high", "rule": "CODE-EVAL", "path": "typescript/src/standalone/mint-execution.ts", "line": 143, "snippet": "exec({ cmd: execution.command })"},
            {"severity": "medium", "rule": "DEP-UNPINNED", "path": "package.json", "line": 20, "snippet": "^1.2.3"},
            {"severity": "high", "rule": "AI-NO-TIMEOUT", "path": "bolna/llms/openai_llm.py", "line": 397, "snippet": "client.chat.completions.create(...)"},
            {"severity": "high", "rule": "CODE-SHELL-TRUE", "path": "installer/cli.py", "line": 156, "snippet": "subprocess.run(cmd, shell=True)"},
        ]
        verified, stripped = security.filter_shipcheck_findings(raw)
        self.assertEqual(stripped, 4)
        self.assertEqual(len(verified), 2)
        rules = {v["rule"] for v in verified}
        self.assertEqual(rules, {"AI-NO-TIMEOUT", "CODE-SHELL-TRUE"})

    def test_ssrf_guard_blocks_localhost_and_private_ips(self):
        for bad in ("http://127.0.0.1:8788/api/state", "http://localhost/admin", "file:///etc/passwd", "http://192.168.1.1"):
            ok, _ = security.validate_public_url(bad)
            self.assertFalse(ok, f"SSRF guard should block {bad}")

    def test_secret_masking_and_draft_blocking(self):
        fake_key = "sk_" + "live_" + "0cZuzren68K4TunPFz46PDjq"
        self.assertTrue(security.contains_raw_secret(fake_key))
        masked = security.mask_secrets(f"token={fake_key}")
        self.assertNotIn(fake_key, masked)
        with self.assertRaises(ValueError):
            email_service.create_draft("test@startup.ai", "Hello", f"key: {fake_key}")

    def test_smtp_send_requires_explicit_human_confirmation_and_matching_recipient(self):
        d = email_service.create_draft("founder@startup.ai", "Scope", "Hello founder, verified fix ready.")
        with self.assertRaises(PermissionError):
            email_service.send_draft_via_smtp(d["id"], "founder@startup.ai", human_confirmed=False)
        with self.assertRaises(PermissionError):
            email_service.send_draft_via_smtp(d["id"], "wrong@startup.ai", human_confirmed=True)
        config.set_paused(True)
        with self.assertRaises(PermissionError):
            email_service.send_draft_via_smtp(d["id"], "founder@startup.ai", human_confirmed=True)

    def test_revenue_tracking_updates_progress_toward_5000(self):
        before = db.revenue_summary()
        self.assertEqual(before["cash_collected_usd"], 0.0)
        db.record_revenue_event("Client #1 Deposit", 1250.0, "deposit", "Skydo", "FIRA-001")
        after = db.revenue_summary()
        self.assertEqual(after["cash_collected_usd"], 1250.0)
        self.assertEqual(after["target_pct"], 25.0)
        self.assertEqual(after["remaining_usd"], 3750.0)


class RevenueOSLoopbackAPITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db_env = os.environ.get("REVENUE_OS_DB")
        os.environ["REVENUE_OS_DB"] = str(Path(self.tmp.name) / "api.sqlite3")
        config.set_paused(False)
        self.srv, self.coord = create_server(host="127.0.0.1", port=0, seed=True)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        config.set_paused(False)
        if self.old_db_env is None:
            os.environ.pop("REVENUE_OS_DB", None)
        else:
            os.environ["REVENUE_OS_DB"] = self.old_db_env
        self.tmp.cleanup()

    def _req(self, method: str, path: str, body: dict | None = None, headers: dict | None = None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        hdrs = dict(headers or {})
        raw = None
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        conn.request(method, path, body=raw, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        return resp.status, data

    def test_state_and_index_served_cleanly(self):
        status, html = self._req("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"Revenue_OS", html)

        status, raw = self._req("GET", "/api/state")
        self.assertEqual(status, 200)
        payload = json.loads(raw)
        self.assertEqual(len(payload["agents"]), 9)
        self.assertEqual(payload["revenue"]["monthly_target_usd"], 5000.0)

    def test_post_blocked_without_human_action_header(self):
        status, _ = self._req("POST", "/api/pause", {"paused": True})
        self.assertEqual(status, 403)

    def test_post_lead_draft_revenue_and_killswitch(self):
        hdr = {"X-Office-Action": "human"}
        status, raw = self._req("POST", "/api/leads", {"name": "VoiceCo", "deal_usd": 2500, "hook": "Twilio latency"}, hdr)
        self.assertEqual(status, 201)
        lead = json.loads(raw)
        self.assertEqual(lead["name"], "VoiceCo")

        status, raw = self._req("POST", "/api/agents/run", {"agent": "drafter", "kwargs": {"lead_id": lead["id"]}, "async": False}, hdr)
        self.assertEqual(status, 200)
        res = json.loads(raw)
        self.assertEqual(res["state"], "completed")

        status, raw = self._req("POST", "/api/browser/explore", {"url": "http://127.0.0.1:8788/api/state"}, hdr)
        self.assertEqual(status, 400)

        status, raw = self._req("POST", "/api/agents/run", {"agent": "analytics", "async": False}, hdr)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["state"], "completed")

        # Connections status never leaks raw passwords
        status, raw = self._req("GET", "/api/connections")
        self.assertEqual(status, 200)
        conn_payload = json.loads(raw)
        self.assertIn("github", conn_payload)
        self.assertIn("gmail", conn_payload)
        self.assertNotIn("gmail_app_password", json.dumps(conn_payload))

    def test_theme_switch_autopilot_bounty_status_and_live_analysis(self):
        hdr = {"X-Office-Action": "human"}
        orig_theme = config.load_settings().get("theme", "dark")
        orig_auto = config.load_settings().get("autopilot_enabled", True)
        try:
            # Theme switcher persists light & dark cleanly
            status, raw = self._req("POST", "/api/theme", {"theme": "light"}, hdr)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw)["theme"], "light")
            status, raw = self._req("POST", "/api/theme", {"theme": "dark"}, hdr)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw)["theme"], "dark")

            # Auto-Pilot toggles cleanly
            status, raw = self._req("POST", "/api/autopilot/toggle", {"enabled": True}, hdr)
            self.assertEqual(status, 200)
            self.assertTrue(json.loads(raw)["running"])
            status, raw = self._req("POST", "/api/autopilot/toggle", {"enabled": False}, hdr)
            self.assertEqual(status, 200)
            self.assertFalse(json.loads(raw)["running"])

            # Live automated analysis endpoint
            status, raw = self._req("GET", "/api/analysis")
            self.assertEqual(status, 200)
            analysis = json.loads(raw)
            self.assertGreater(analysis["daily_pace_needed_usd"], 0)
            self.assertGreaterEqual(analysis["open_bounties_count"], 1)
            self.assertTrue(isinstance(analysis["next_actions"], list) and len(analysis["next_actions"]) >= 1)

            # Bounty status tracking
            status, raw = self._req("GET", "/api/bounties")
            bounties = json.loads(raw)
            self.assertGreater(len(bounties), 0)
            bid = bounties[0]["id"]
            status, raw = self._req("POST", "/api/bounties/status", {"bounty_id": bid, "status": "working"}, hdr)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw)["status"], "working")

            # Auto-send approved queue respects disabled safety gate by default
            res = email_service.auto_send_approved_queue()
            self.assertEqual(res["sent"], 0)
        finally:
            config.save_settings({"theme": orig_theme, "autopilot_enabled": orig_auto})
            self.coord.stop_scheduler()


if __name__ == "__main__":
    unittest.main()
