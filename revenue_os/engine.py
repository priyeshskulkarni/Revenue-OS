"""Observable multi-worker DAG coordinator & live execution telemetry for Revenue_OS."""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any

from .agents import AGENT_HANDLERS, AGENT_META
from .config import is_paused, load_settings
from .db import compute_live_analysis, connect, log_event, recover_interrupted_runs, revenue_summary, utc_now

DAG_EDGES = [
    {"from": "orchestrator", "to": "scout", "label": "Find startups"},
    {"from": "orchestrator", "to": "bounty", "label": "Scan bounties"},
    {"from": "scout", "to": "auditor", "label": "Run shipcheck"},
    {"from": "scout", "to": "contacts", "label": "Resolve emails"},
    {"from": "auditor", "to": "drafter", "label": "Verified bugs"},
    {"from": "contacts", "to": "drafter", "label": "Public contact"},
    {"from": "drafter", "to": "email", "label": "Human gate"},
    {"from": "email", "to": "scheduler", "label": "Follow-up"},
    {"from": "scheduler", "to": "analytics", "label": "$5K digest"},
    {"from": "analytics", "to": "orchestrator", "label": "Telemetry"},
]

DEFAULT_CAMPAIGN_STEPS = [
    ("orchestrator", "", "Initialize $5,000/mo revenue sprint & check security guardrails"),
    ("scout", "orchestrator", "Scan GitHub API across ALL stacks (SaaS, AI, Security, Web3, Mobile)"),
    ("bounty", "orchestrator", "Scan ALL paid bug bounty feeds (GitHub labels, Opire, Boss.dev, Expensify)"),
    ("auditor", "scout", "Run embedded shipcheck + False-Positive Firewall on next unaudited lead"),
    ("contacts", "scout", "Resolve public org emails & X handles for unenriched leads"),
    ("drafter", "auditor,contacts", "Draft verified 120-word outreach & fixed-price scopes into Approval Queue"),
    ("email", "drafter", "Check inbox replies & verify ≤15/day approval outbox"),
    ("scheduler", "email", "Schedule 3-day follow-ups & Q1 sprint milestones"),
    ("analytics", "scheduler,bounty", "Verify tool health & publish daily $5,000 revenue Markdown digest"),
]


class Coordinator:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="rev-agent")
        self._agent_state: dict[str, dict[str, Any]] = {
            aid: {
                **meta,
                "state": "idle",
                "last_summary": meta["speech_idle"],
                "last_run": None,
                "duration_ms": None,
                "active_task": "",
            }
            for aid, meta in AGENT_META.items()
        }
        self._scheduler_running = False
        self._scheduler_stop = threading.Event()
        self._scheduler_thread: threading.Thread | None = None
        self._campaign_running = False
        self._last_auto_cycle: str | None = None
        self._next_auto_cycle: str | None = None
        self._active_edges: list[dict[str, str]] = []
        self._live_feed: list[dict[str, Any]] = []
        self._hydrate_from_db()

    def _hydrate_from_db(self) -> None:
        with connect() as conn:
            for aid in AGENT_META:
                row = conn.execute(
                    "SELECT state, started_at, completed_at, duration_ms, summary FROM agent_runs WHERE agent=? ORDER BY id DESC LIMIT 1",
                    (aid,),
                ).fetchone()
                if row:
                    self._agent_state[aid]["state"] = row["state"]
                    self._agent_state[aid]["last_summary"] = row["summary"] or AGENT_META[aid]["speech_idle"]
                    self._agent_state[aid]["last_run"] = row["completed_at"] or row["started_at"]
                    self._agent_state[aid]["duration_ms"] = row["duration_ms"]

    def _emit_feed(self, agent: str, state: str, message: str) -> None:
        with self._lock:
            self._live_feed.insert(
                0,
                {
                    "ts": utc_now(),
                    "agent": agent,
                    "name": AGENT_META[agent]["name"],
                    "state": state,
                    "message": message[:240],
                },
            )
            self._live_feed = self._live_feed[:60]

    def _record_run_start(self, agent: str, workflow_id: int | None = None, assignment: str = "") -> int:
        now = utc_now()
        with connect() as conn:
            cur = conn.execute(
                "INSERT INTO agent_runs(agent, workflow_id, state, started_at, summary) VALUES(?,?,?,?,?)",
                (agent, workflow_id, "working", now, assignment or AGENT_META[agent]["speech_work"]),
            )
            run_id = int(cur.lastrowid)
        with self._lock:
            self._agent_state[agent]["state"] = "working"
            self._agent_state[agent]["active_task"] = assignment or AGENT_META[agent]["speech_work"]
            self._agent_state[agent]["last_summary"] = assignment or AGENT_META[agent]["speech_work"]
            self._active_edges = [e for e in DAG_EDGES if e["from"] == agent or e["to"] == agent]
        self._emit_feed(agent, "working", assignment or AGENT_META[agent]["speech_work"])
        return run_id

    def _record_run_end(self, run_id: int, agent: str, state: str, summary: str, details: dict[str, Any], t0: float) -> None:
        dur = int((time.perf_counter() - t0) * 1000)
        now = utc_now()
        with connect() as conn:
            conn.execute(
                "UPDATE agent_runs SET state=?, completed_at=?, duration_ms=?, summary=?, details_json=? WHERE id=?",
                (state, now, dur, summary[:400], json.dumps(details, default=str)[:8000], run_id),
            )
        with self._lock:
            self._agent_state[agent]["state"] = state
            self._agent_state[agent]["last_summary"] = summary
            self._agent_state[agent]["last_run"] = now
            self._agent_state[agent]["duration_ms"] = dur
            self._agent_state[agent]["active_task"] = ""
            # Clear edges only if no other agent is working
            if not any(v["state"] == "working" for v in self._agent_state.values()):
                self._active_edges = []
        self._emit_feed(agent, state, f"{summary} ({dur} ms)")

    def run_single_agent(self, agent: str, kwargs: dict[str, Any] | None = None, async_mode: bool = True) -> dict[str, Any]:
        if agent not in AGENT_HANDLERS:
            raise ValueError(f"Unknown agent: {agent}")
        if is_paused() and agent != "analytics":
            raise PermissionError("System is PAUSED (PAUSE_ALL). Resume before running agents.")

        def _exec() -> dict[str, Any]:
            t0 = time.perf_counter()
            run_id = self._record_run_start(agent, None, AGENT_META[agent]["speech_work"])
            try:
                fn = AGENT_HANDLERS[agent]
                state, summary, details = fn(**(kwargs or {}))
            except Exception as exc:
                state, summary, details = "failed", f"Agent error: {exc}", {"error": str(exc)}
                log_event(agent, "agent_error", str(exc), level="error")
            self._record_run_end(run_id, agent, state, summary, details, t0)
            return {"run_id": run_id, "agent": agent, "state": state, "summary": summary, "details": details}

        if async_mode:
            self._pool.submit(_exec)
            return {"queued": True, "agent": agent}
        return _exec()

    def launch_campaign(self, name: str = "Daily $5K All-Stack Revenue Sprint", topic: str = "all") -> dict[str, Any]:
        """Dispatch the full 9-agent DAG workflow respecting dependencies and running parallel branches."""
        if is_paused():
            raise PermissionError("System is PAUSED (PAUSE_ALL). Unpause before starting a campaign.")
        with self._lock:
            if self._campaign_running:
                wf = self.latest_workflow()
                return {"workflow_id": wf["id"] if wf else 0, "state": "running", "already_running": True}
            self._campaign_running = True
        now = utc_now()
        with connect() as conn:
            cur = conn.execute(
                "INSERT INTO workflows(name, goal, state, created_at) VALUES(?,?,?,?)",
                (name[:140], f"Target $5,000/mo · Query: {topic}", "running", now),
            )
            wf_id = int(cur.lastrowid)
            for pos, (aid, deps, assignment) in enumerate(DEFAULT_CAMPAIGN_STEPS):
                conn.execute(
                    "INSERT INTO workflow_steps(workflow_id, position, agent, depends_on, assignment, state) VALUES(?,?,?,?,?,'queued')",
                    (wf_id, pos, aid, deps, assignment),
                )

        log_event("orchestrator", "campaign_started", f"Launched workflow #{wf_id}: {name} (topic={topic})")

        def _run_dag():
            try:
                def _exec_step(pos: int, aid: str, assignment: str) -> str:
                    t0 = time.perf_counter()
                    run_id = self._record_run_start(aid, wf_id, assignment)
                    with connect() as conn:
                        conn.execute(
                            "UPDATE workflow_steps SET run_id=?, state='working' WHERE workflow_id=? AND position=?",
                            (run_id, wf_id, pos),
                        )
                    try:
                        kwargs = {"query_topic": topic} if aid == "scout" else {}
                        state, summary, details = AGENT_HANDLERS[aid](**kwargs)
                    except Exception as exc:
                        state, summary, details = "failed", f"Error: {exc}", {"error": str(exc)}
                    self._record_run_end(run_id, aid, state, summary, details, t0)
                    with connect() as conn:
                        conn.execute(
                            "UPDATE workflow_steps SET state=?, summary=? WHERE workflow_id=? AND position=?",
                            (state, summary[:350], wf_id, pos),
                        )
                    return state

                # Stage 0: Orchestrator
                _exec_step(0, "orchestrator", DEFAULT_CAMPAIGN_STEPS[0][2])
                # Stage 1 (Parallel): Scout + Bounty
                f_scout = self._pool.submit(_exec_step, 1, "scout", DEFAULT_CAMPAIGN_STEPS[1][2])
                f_bounty = self._pool.submit(_exec_step, 2, "bounty", DEFAULT_CAMPAIGN_STEPS[2][2])
                f_scout.result()
                # Stage 2 (Parallel): Auditor + Contacts
                f_audit = self._pool.submit(_exec_step, 3, "auditor", DEFAULT_CAMPAIGN_STEPS[3][2])
                f_contacts = self._pool.submit(_exec_step, 4, "contacts", DEFAULT_CAMPAIGN_STEPS[4][2])
                f_audit.result()
                f_contacts.result()
                # Stage 3: Drafter -> Email Ops -> Scheduler
                _exec_step(5, "drafter", DEFAULT_CAMPAIGN_STEPS[5][2])
                _exec_step(6, "email", DEFAULT_CAMPAIGN_STEPS[6][2])
                _exec_step(7, "scheduler", DEFAULT_CAMPAIGN_STEPS[7][2])
                f_bounty.result()
                # Stage 4: Analytics & Digest
                _exec_step(8, "analytics", DEFAULT_CAMPAIGN_STEPS[8][2])

                with connect() as conn:
                    steps = conn.execute("SELECT state FROM workflow_steps WHERE workflow_id=?", (wf_id,)).fetchall()
                    has_issue = any(r["state"] in {"blocked", "failed"} for r in steps)
                    conn.execute(
                        "UPDATE workflows SET state=?, completed_at=? WHERE id=?",
                        ("attention" if has_issue else "finished", utc_now(), wf_id),
                    )
                log_event("orchestrator", "campaign_finished", f"Workflow #{wf_id} finished")
            finally:
                with self._lock:
                    self._campaign_running = False

        threading.Thread(target=_run_dag, name=f"wf-{wf_id}", daemon=True).start()
        return {"workflow_id": wf_id, "state": "running"}

    def start_scheduler(self) -> dict[str, Any]:
        """Start 100% Automated Continuous Auto-Pilot (Mail/Reply sync + Full Tracking + Live Analysis)."""
        with self._lock:
            if self._scheduler_running:
                return {"running": True, "next_auto_cycle": self._next_auto_cycle}
            self._scheduler_running = True
            self._scheduler_stop.clear()

            def _loop():
                full_elapsed = 0.0
                while not self._scheduler_stop.is_set():
                    cfg = load_settings()
                    quick_s = max(180, int(cfg.get("reply_sync_interval_minutes", 15)) * 60)
                    full_s = max(900, int(cfg.get("autopilot_interval_minutes", 45)) * 60)
                    next_dt = (datetime.now(timezone.utc) + timedelta(seconds=quick_s)).isoformat(timespec="seconds")
                    with self._lock:
                        self._next_auto_cycle = next_dt
                    if self._scheduler_stop.wait(quick_s):
                        break
                    full_elapsed += quick_s
                    cfg = load_settings()
                    if is_paused() or not cfg.get("autopilot_enabled", True):
                        continue
                    with self._lock:
                        self._last_auto_cycle = utc_now()
                    if full_elapsed >= full_s:
                        full_elapsed = 0.0
                        try:
                            topic = str(cfg.get("default_campaign_topic", "all") or "all")
                            self.launch_campaign(name="Auto-Pilot Full Tracking & Analysis Cycle", topic=topic)
                        except Exception as exc:
                            log_event("scheduler", "autopilot_skip", str(exc), level="warning")
                    else:
                        # Quick automated pulse: check Gmail replies, auto-send approved if enabled, track CRM & analyze!
                        self.run_single_agent("email", async_mode=True)
                        self.run_single_agent("scheduler", async_mode=True)
                        self.run_single_agent("analytics", async_mode=True)

            self._scheduler_thread = threading.Thread(target=_loop, name="rev-autopilot", daemon=True)
            self._scheduler_thread.start()
        log_event("orchestrator", "autopilot_started", "100% Automated Auto-Pilot enabled (mail tracking, work/bounty tracking & live analysis)")
        return {"running": True, "next_auto_cycle": self._next_auto_cycle}

    def stop_scheduler(self) -> dict[str, Any]:
        with self._lock:
            self._scheduler_running = False
            self._next_auto_cycle = None
            self._scheduler_stop.set()
        log_event("orchestrator", "autopilot_stopped", "Auto-Pilot paused by user")
        return {"running": False}

    def latest_workflow(self) -> dict[str, Any] | None:
        with connect() as conn:
            wf = conn.execute("SELECT * FROM workflows ORDER BY id DESC LIMIT 1").fetchone()
            if not wf:
                return None
            steps = [
                dict(r)
                for r in conn.execute(
                    """SELECT s.position, s.agent, s.depends_on, s.assignment, s.state, s.summary,
                              r.started_at, r.completed_at, r.duration_ms
                       FROM workflow_steps s LEFT JOIN agent_runs r ON r.id = s.run_id
                       WHERE s.workflow_id=? ORDER BY s.position""",
                    (wf["id"],),
                ).fetchall()
            ]
        return {**dict(wf), "steps": steps}

    def recent_runs(self, limit: int = 40) -> list[dict[str, Any]]:
        with connect() as conn:
            return [
                dict(r)
                for r in conn.execute(
                    "SELECT id, agent, workflow_id, state, started_at, completed_at, duration_ms, summary FROM agent_runs ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            ]

    def snapshot(self) -> dict[str, Any]:
        cfg = load_settings()
        with self._lock:
            agents = [dict(v) for v in self._agent_state.values()]
            active_edges = list(self._active_edges)
            live_feed = list(self._live_feed[:25])
            sched = self._scheduler_running
            last_auto = self._last_auto_cycle
            next_auto = self._next_auto_cycle
        return {
            "timestamp": utc_now(),
            "paused": is_paused(),
            "scheduler_running": sched,
            "autopilot_enabled": bool(cfg.get("autopilot_enabled", True)),
            "auto_send_approved": bool(cfg.get("auto_send_approved", False)),
            "theme": cfg.get("theme", "dark"),
            "default_topic": cfg.get("default_campaign_topic", "all"),
            "last_auto_cycle": last_auto,
            "next_auto_cycle": next_auto,
            "revenue": revenue_summary(),
            "analysis": compute_live_analysis(),
            "agents": agents,
            "dag_edges": DAG_EDGES,
            "active_edges": active_edges,
            "workflow": self.latest_workflow(),
            "recent_runs": self.recent_runs(25),
            "live_feed": live_feed,
        }


def boot_coordinator() -> Coordinator:
    recover_interrupted_runs()
    return Coordinator()
