# How to Use Revenue_OS (Complete Operator Guide)

`Revenue_OS` is a **local-first, human-gated 9-agent automation workspace** designed to discover real engineering opportunities (open-source startups, bug bounties, and codebase audits), run static security verification via `shipcheck`, draft evidence-backed outreach, and track follow-ups in a local SQLite WAL CRM.

---

## 1. Quick Start

### Prerequisites
- **Python 3.12+** (zero heavy external dependencies required for core web server mode)
- **GitHub CLI (`gh`)** authenticated via `gh auth login` (for live repository & bounty discovery)

### Launch in Web Browser Mode (Recommended for Cross-Platform Dev)
```powershell
git clone https://github.com/priyeshskulkarni/Revenue-OS.git
cd Revenue-OS
copy settings.example.json settings.json
copy profile.example.json profile.json
python -m revenue_os.server
```
Open **`http://127.0.0.1:8788`** in your browser.

### Launch as Native Windows Desktop App
Double-click `run_Revenue_OS.bat` or run:
```powershell
python -m revenue_os.desktop
```

---

## 2. Using the Minimalist 9-Agent Workflow Canvas

At the top of the workspace is the live **n8n-style horizontal 9-Agent Workflow Canvas**:
- **Click any agent node** (`Nova`, `Radar`, `Hunter`, `Shield`, `Pulse`, `Quill`, `Mercury`, `Chrono`, `Oracle`) to inspect its status, latency, and last summary in the bottom inspector bar.
- Click **`▶ Run Selected Agent`** to execute a single specialist on demand, or click **`▶ Find Work & Draft Emails`** in the top bar to launch a coordinated 9-agent DAG sprint.
- Toggle **`Workflow Graph` / `3D Office`** in the canvas header to switch between the minimalist dotted DAG canvas and the optional Three.js 3D office view.

---

## 3. Working Through the Three Workspace Tabs

1. **✉️ Emails & Browser**:
   - Use the **In-App Browser** (protected by an SSRF firewall blocking localhost/private RFC-1918 IPs) to inspect target repositories, view saved `shipcheck` HTML audit reports, or jump to Gmail, Upwork, HackerOne, Immunefi, Opire, and Devpost.
   - Review AI-drafted outreach in the **Email Composer**. Every draft stays in `pending` state until a human approves it, clicks **Open in Gmail**, or enables explicitly confirmed SMTP delivery under the daily cap (default `15/day`).
2. **💰 Work, Bounties & Earnings**:
   - Track monthly progress against your revenue target, daily pace needed, open bounty pool, and reply funnel.
   - Review Oracle's **Automated Live Analysis** recommendations, manage **Clients & Startups**, scan **Bug Bounties & Contests**, check your **Daily Checklist**, or log new payments/opportunities.
3. **📡 Real-Time Activity**:
   - Inspect step-by-step team progress across all 9 agents and read the live timestamped execution log.

---

## 4. Security & Anti-Spam Guardrails

- **Loopback-only HTTP binding (`127.0.0.1:8788`)** with `Host`, Same-Origin, and `X-Office-Action: human` CSRF/action headers enforced on every mutating `POST` route.
- **False-Positive Firewall**: Filters out `tests/`, fixtures, and noisy false alarms before Quill drafts any evidence-backed security pitch.
- **Human-in-the-Loop Outreach**: No silent cold-email blasting. Direct SMTP requires `REVENUE_OS_SMTP_APP_PASSWORD` as an OS environment variable (never stored in JSON/code), explicit recipient confirmation, and enforcement of the daily cap.
- **One-Click Kill Switch (`Pause All Assistants`)**: Immediately stops all scheduled background automation in Settings.

---

## 5. Running the Automated Test Suite

```powershell
python -X utf8 -m unittest discover -s tests -v
```
