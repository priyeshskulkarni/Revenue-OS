<div align="center">
  <img src="./docs/banner.svg" alt="Revenue_OS — Local-First 9-Agent Multi-Agent AI Revenue Office" width="100%">

  <br><br>

  <img src="https://img.shields.io/badge/Python-3.12%2B-D97757?style=for-the-badge&logo=python&logoColor=191817" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/Agents-9%20Specialists-5DA37E?style=for-the-badge" alt="9 Specialist Agents">
  <img src="https://img.shields.io/badge/UI-Claude%20Dark%20%2B%20Workflow%20Canvas-2B2A27?style=for-the-badge" alt="Claude Dark UI">
  <img src="https://img.shields.io/badge/Security-Loopback%20%2B%20SSRF%20%2B%20HITL-8B9CD6?style=for-the-badge" alt="Security Controls">
  <img src="https://img.shields.io/badge/Tests-10%2F10%20Passing-5DA37E?style=for-the-badge" alt="10/10 Tests Passing">
</div>

---

# Revenue_OS

**Local-First, Human-Gated 9-Agent Multi-Agent AI Revenue Office & Security Audit Suite**

`Revenue_OS` coordinates **9 specialized autonomous assistants** over a clean **Claude-dark minimalist horizontal workflow canvas** to discover active open-source startups and paid bug bounties, verify real production & security findings using an embedded [`shipcheck`](https://github.com/priyeshskulkarni/shipcheck) static auditor + False-Positive Firewall, draft evidence-backed outreach for human review, and track pipeline stages in a local **SQLite WAL CRM**.

For the full operator walkthrough, see **[docs/how-to-use.md](./docs/how-to-use.md)**.

---

## Live Screenshots

### 1. Minimalist 9-Agent Workflow Canvas (Claude Dark Theme)
Interactive horizontal node-and-edge DAG showing all 9 agents (`Nova`, `Radar Scout`, `Hunter Bounty`, `Shield Auditor`, `Pulse Enricher`, `Quill Drafter`, `Mercury Outbox`, `Chrono CRM`, `Oracle Guardian`) with live execution latency, dashed tool/firewall sub-nodes (`GitHub CLI`, `shipcheck`, `FP Firewall`), node inspector bar, and a 1-click toggle to the optional 3D office view.

![Revenue_OS 9-Agent Minimalist Workflow Canvas](./docs/screenshots/01-workflow-canvas.png)

### 2. SSRF-Protected In-App Browser & Human-Gated Email Studio
Inspect repositories, open saved `shipcheck` HTML audit reports, and review or edit AI-drafted outreach before sending via **Open in Gmail** or explicitly confirmed SMTP under a hard daily anti-spam cap (`0 / 15 Sent Today`).

![Revenue_OS Browser and Email Composer](./docs/screenshots/02-browser-email-studio.png)

### 3. CRM Pipeline, Bug Bounties & Live Goal Tracking
Live KPI strip tracking monthly earnings progress, daily pace needed, open bounty pool, and funnel conversion alongside clickable node inspection (`Shield Auditor` selected).

![Revenue_OS Work, Bounties and Earnings Pipeline](./docs/screenshots/03-crm-pipeline.png)

### 4. Real-Time Team Progress & Execution Log
Displays actual completed agent actions with timestamps and execution durations (`Radar`, `Oracle`, `Shield`, etc.).

![Revenue_OS Real-Time Activity Log](./docs/screenshots/04-realtime-activity.png)

---

## The 9 Real Specialist Agents

| Agent | Role | Real Operation |
|---|---|---|
| **Nova** | Orchestrator | Supervises the monthly revenue target, dispatches coordinated 9-agent DAG sprints, and tracks telemetry |
| **Radar** | Lead Scout | Queries official GitHub CLI (`gh`) for active commercial AI, SaaS, Web3 & security startups; deduplicates in SQLite |
| **Hunter** | Bounty Hunter | Scans live paid GitHub issues & bounty opportunities, flagging competition and payout rails |
| **Shield** | Bug Auditor | Clones repositories ephemerally and runs embedded `shipcheck.py` static security auditing + False-Positive Firewall |
| **Pulse** | Contact Enricher | Resolves public GitHub org emails/handles and public company contact pages |
| **Quill** | Pitch Drafter | Drafts concise, evidence-backed engineering pitches directly into the human approval queue |
| **Mercury** | Email & Outreach Ops | Manages `.eml` drafts, pre-filled Gmail Compose links, optional confirmed SMTP/IMAP, and hard `<= 15/day` cap |
| **Chrono** | CRM & Follow-Up | Tracks pipeline stages (`New` -> `Paid 100%`) and schedules follow-up reminders |
| **Oracle** | Analytics & Guardian | Verifies tool/connection health and generates daily live revenue & funnel analysis |

---

## Security & Anti-Spam Architecture

- **Loopback-Only Binding (`127.0.0.1:8788`)**: Enforces `Host`, Same-Origin, and `X-Office-Action: human` headers on mutating `POST` routes.
- **SSRF Firewall**: In-app web explorer blocks `localhost`, private RFC-1918 IP ranges, link-local metadata addresses, and non-HTTP schemes.
- **False-Positive Firewall**: Strips `tests/`, fixtures, and noisy static findings before drafting outreach.
- **Human-in-the-Loop Outreach**: Zero silent email blasting. Direct Gmail SMTP requires `REVENUE_OS_SMTP_APP_PASSWORD` in OS environment variables (never stored in JSON/code), explicit recipient confirmation, and enforcement of the daily cap.
- **One-Click Kill Switch**: Halts all background agent cycles and outbound actions immediately.

---

## Quick Start

```powershell
git clone https://github.com/priyeshskulkarni/Revenue-OS.git
cd Revenue-OS
pip install -r requirements.txt

# Copy safe templates (runtime data, settings & outbox are gitignored)
copy settings.example.json settings.json
copy profile.example.json profile.json

# Launch local Web UI on http://127.0.0.1:8788
python -m revenue_os.server

# Or launch Windows Native Desktop App (WebView2)
python -m revenue_os.desktop
```

### Run Unit Tests

```powershell
python -X utf8 -m unittest discover -s tests -v
```

---

## Author

**Priyesh Shailesh Kulkarni** — AI/ML Engineer, Agentic AI Developer, Full-Stack & Cloud Engineer, Ph.D. Scholar (Computer Science)
- Portfolio: [priyeshskulkarni.github.io](https://priyeshskulkarni.github.io/)
- GitHub: [@priyeshskulkarni](https://github.com/priyeshskulkarni)
