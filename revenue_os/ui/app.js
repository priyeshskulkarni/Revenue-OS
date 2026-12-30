'use strict';

(function () {
  const STAGES = [
    ['discovered', 'New'],
    ['audited', 'Code Checked'],
    ['drafted', 'Draft Ready'],
    ['sent', 'Email Sent'],
    ['replied', 'Replied'],
    ['call', 'Call Booked'],
    ['deposit_50', '50% Paid'],
    ['paid_100', '100% Paid'],
    ['lost', 'Skipped'],
  ];

  const SIMPLE_ROLES = {
    orchestrator: 'Coordinates all assistants toward your monthly goal',
    scout: 'Finds companies & startups that need engineering help',
    auditor: 'Checks codebases for real bugs and security issues',
    bounty: 'Finds open bug bounties & paid coding challenges',
    contacts: 'Finds public contact emails for companies',
    drafter: 'Writes clear, personalized outreach emails for review',
    email: 'Manages your email approval queue and reply checks',
    scheduler: 'Tracks follow-up dates so no opportunity slips',
    analytics: 'Monitors connections, safety limits, and daily progress',
  };

  let appState = null;
  let selectedAgent = 'orchestrator';
  let browserCtrl = null;
  let currentTopic = 'all';
  let currentTheme = localStorage.getItem('revenue_os_theme') || 'dark';

  function applyTheme(theme, persist = false) {
    currentTheme = theme === 'light' ? 'light' : 'dark';
    document.documentElement.dataset.theme = currentTheme;
    try { localStorage.setItem('revenue_os_theme', currentTheme); } catch (_) {}
    const btn = document.getElementById('btnThemeToggle');
    if (btn) {
      btn.textContent = currentTheme === 'light' ? '🌙' : '☀️';
      btn.title = currentTheme === 'light' ? 'Switch to Dark Studio' : 'Switch to Light Studio';
    }
    window.dispatchEvent(new CustomEvent('revenue-theme-changed', { detail: currentTheme }));
    if (persist) {
      apiPost('/api/theme', { theme: currentTheme }).catch(() => {});
    }
  }
  applyTheme(currentTheme, false);

  document.getElementById('btnThemeToggle')?.addEventListener('click', () => {
    applyTheme(currentTheme === 'dark' ? 'light' : 'dark', true);
    toast(`Switched to ${currentTheme === 'light' ? 'Light' : 'Dark'} Studio theme`);
  });

  document.getElementById('btnAutoPilot')?.addEventListener('click', async () => {
    const nextEnabled = !(appState?.autopilot_enabled && appState?.scheduler_running);
    try {
      await apiPost('/api/autopilot/toggle', { enabled: nextEnabled });
      toast(nextEnabled ? '⚡ 100% Automated Auto-Pilot is ON' : 'Auto-Pilot paused');
      refreshState();
    } catch (err) { toast(err.message); }
  });

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
  }

  let toastTimer = null;
  function toast(msg) {
    const el = document.getElementById('toast');
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 3800);
  }

  async function apiGet(path) {
    const res = await fetch(path, { cache: 'no-store' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  async function apiPost(path, body = {}) {
    const res = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Office-Action': 'human' },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  // --- MAIN TABS & SUBTABS ---
  function switchTab(tabId) {
    document.querySelectorAll('.wtab').forEach(b => {
      const active = b.dataset.wtab === tabId;
      b.classList.toggle('active', active);
      b.setAttribute('aria-selected', String(active));
    });
    document.querySelectorAll('.wpanel').forEach(p => {
      p.hidden = p.id !== `wtab-${tabId}`;
    });
  }
  document.querySelectorAll('.wtab').forEach(b => b.addEventListener('click', () => switchTab(b.dataset.wtab)));

  document.querySelectorAll('.subpill').forEach(b => {
    b.addEventListener('click', () => {
      document.querySelectorAll('.subpill').forEach(x => x.classList.toggle('active', x === b));
      document.querySelectorAll('.subpanel').forEach(p => { p.hidden = p.id !== `sub-${b.dataset.sub}`; });
    });
  });

  function updateWorkflowInspector(agentId) {
    selectedAgent = agentId;
    const a = appState?.agents?.find(x => x.id === agentId);
    if (!a) return;
    const wfTitle = document.getElementById('wfNodeTitle');
    const wfState = document.getElementById('wfNodeState');
    const wfSummary = document.getElementById('wfNodeSummary');
    if (wfTitle) wfTitle.textContent = `${a.name} (${a.title})`;
    if (wfState) {
      wfState.className = `status-badge ${a.state}`;
      wfState.textContent = a.state === 'idle' ? 'ready' : a.state;
    }
    if (wfSummary) wfSummary.textContent = a.last_summary || SIMPLE_ROLES[a.id] || a.speech_idle;
    if (window.RevenueViz && appState) {
      window.RevenueViz.renderDAG(document.getElementById('dagStage'), appState, selectedAgent, updateWorkflowInspector);
    }
  }

  document.getElementById('btnRunSelectedNode')?.addEventListener('click', async () => {
    try {
      await apiPost('/api/agents/run', { agent: selectedAgent, async: true });
      toast(`Started ${selectedAgent}… live workflow updated.`);
      refreshState();
    } catch (err) { toast(err.message); }
  });

  document.getElementById('btnViewWorkflow')?.addEventListener('click', () => {
    document.getElementById('dagStage').hidden = false;
    document.getElementById('wfNodeBar').hidden = false;
    document.getElementById('office3dStage').hidden = true;
    document.getElementById('btnViewWorkflow').classList.add('active');
    document.getElementById('btnView3D').classList.remove('active');
  });

  document.getElementById('btnView3D')?.addEventListener('click', () => {
    document.getElementById('dagStage').hidden = true;
    document.getElementById('wfNodeBar').hidden = true;
    document.getElementById('office3dStage').hidden = false;
    document.getElementById('btnView3D').classList.add('active');
    document.getElementById('btnViewWorkflow').classList.remove('active');
  });

  // --- FLOATING BOT QUICK CARD ---
  function openBotCard(agentId) {
    selectedAgent = agentId;
    if (!appState) return;
    const a = appState.agents.find(x => x.id === agentId);
    if (!a) return;
    document.getElementById('bqcAvatar').src = a.avatar;
    document.getElementById('bqcName').textContent = `${a.name} · ${a.title}`;
    document.getElementById('bqcRole').textContent = SIMPLE_ROLES[a.id] || a.role;
    document.getElementById('bqcSummary').textContent = a.last_summary || a.speech_idle;
    document.getElementById('bqcLastRun').textContent = a.last_run ? `Updated ${a.last_run.slice(11, 16)} UTC` : 'Ready';
    const badge = document.getElementById('bqcState');
    badge.className = `status-badge ${a.state}`;
    badge.textContent = a.state === 'idle' ? 'ready' : a.state;
    document.getElementById('botQuickCard').hidden = false;
    window.dispatchEvent(new CustomEvent('revenue-agent-selected', { detail: agentId }));
  }

  document.getElementById('btnCloseBotCard').addEventListener('click', () => {
    document.getElementById('botQuickCard').hidden = true;
  });

  document.getElementById('btnRunSelectedBot').addEventListener('click', async () => {
    try {
      await apiPost('/api/agents/run', { agent: selectedAgent, async: true });
      toast(`Started ${selectedAgent}… watch the 3D office!`);
      refreshState();
    } catch (err) { toast(err.message); }
  });

  window.addEventListener('office3d-select', e => {
    if (e.detail) openBotCard(e.detail);
  });

  // --- REAL-TIME STATE RENDER ---
  function renderState(state) {
    const rev = state.revenue;
    const analysis = state.analysis || {};
    if (state.theme && !localStorage.getItem('revenue_os_theme')) {
      applyTheme(state.theme, false);
    }
    if (state.default_topic) currentTopic = state.default_topic;

    document.getElementById('topTargetText').textContent = `$${rev.cash_collected_usd.toLocaleString()} / $${rev.monthly_target_usd.toLocaleString()}`;
    document.getElementById('topTargetBar').style.width = `${rev.target_pct}%`;

    const autoOn = Boolean(state.autopilot_enabled && state.scheduler_running && !state.paused);
    const autoBtn = document.getElementById('btnAutoPilot');
    if (autoBtn) {
      autoBtn.classList.toggle('on', autoOn);
      autoBtn.textContent = autoOn ? '⚡ Auto: ON' : '⚡ Auto: OFF';
    }

    const workingBots = state.agents.filter(a => a.state === 'working');
    const dot = document.getElementById('sysPulseDot');
    const lbl = document.getElementById('sysStatusLabel');
    dot.className = `pulse-dot ${state.paused ? 'paused' : workingBots.length ? 'working' : ''}`;
    lbl.textContent = state.paused
      ? 'Paused (turn off in Settings to resume)'
      : workingBots.length
        ? `Working live: ${workingBots.map(b => b.name).join(', ')}…`
        : autoOn
          ? 'Auto-Pilot ON · All 9 assistants monitoring live'
          : 'All 9 assistants standing by';

    const pill = document.getElementById('tabDraftsCount');
    pill.textContent = rev.drafts_pending;
    pill.hidden = rev.drafts_pending === 0;

    document.getElementById('emailCapBadge').textContent = `${rev.daily_sends_used} / ${rev.daily_sends_cap} Sent Today`;
    document.getElementById('browserModeChip').textContent = state.native_desktop_browser ? 'Desktop Browser Ready' : 'Web Browser Ready';

    // Direct Gmail send box toggle
    const smtpReady = Boolean(state.smtp?.configured);
    document.getElementById('smtpStatusNote').textContent = smtpReady
      ? `Gmail connected (${state.smtp.smtp_user}) — ${state.auto_send_approved ? 'Auto-Send Approved is ON' : 'ready for 1-click approved send'}.`
      : 'Use "Open in Gmail" right now, or connect Gmail in Settings for 1-click & automated sending.';
    document.getElementById('directSendControls').hidden = !smtpReady;
    document.getElementById('btnShortcutGmailSettings').hidden = smtpReady;

    // CRM & Automated Analysis summary cards
    document.getElementById('crmCash').textContent = `$${rev.cash_collected_usd.toLocaleString()}`;
    document.getElementById('crmPace').textContent = `$${Math.round(analysis.daily_pace_needed_usd || 0).toLocaleString()}/d`;
    document.getElementById('crmBountyPool').textContent = `$${Math.round(analysis.bounty_pool_usd || 0).toLocaleString()}`;
    document.getElementById('crmFunnel').textContent = `${analysis.reply_rate_pct || 0}% (${rev.leads_replied}/${rev.leads_sent})`;

    const ab = document.getElementById('analysisAutoBadge');
    if (ab) {
      ab.className = `status-badge ${autoOn ? 'ok' : 'idle'}`;
      ab.textContent = autoOn ? 'Auto-Tracking Active' : 'Manual Mode';
    }
    const sub = document.getElementById('analysisSubline');
    if (sub) {
      const nextNote = state.next_auto_cycle ? ` · Next auto-cycle ${state.next_auto_cycle.slice(11, 16)} UTC` : '';
      sub.textContent = `${analysis.days_left || 30} days left · ${analysis.audit_coverage_pct || 0}% leads code-checked · ${analysis.low_comp_bounties_count || 0} low-competition bounties${nextNote}`;
    }
    const alist = document.getElementById('analysisActionsList');
    if (alist) {
      const acts = analysis.next_actions || [];
      alist.innerHTML = acts.map(a => `<li>${esc(a)}</li>`).join('') || '<li>Run your first search cycle to generate live recommendations.</li>';
    }

    // Update open Bot Quick Card live if visible
    if (!document.getElementById('botQuickCard').hidden) {
      const a = state.agents.find(x => x.id === selectedAgent);
      if (a) {
        document.getElementById('bqcSummary').textContent = a.last_summary || a.speech_idle;
        const badge = document.getElementById('bqcState');
        badge.className = `status-badge ${a.state}`;
        badge.textContent = a.state === 'idle' ? 'ready' : a.state;
      }
    }

    // Live Progress & Minimalist 9-Agent Workflow Canvas
    if (window.RevenueViz) {
      window.RevenueViz.renderDAG(
        document.getElementById('dagStage'),
        state,
        selectedAgent,
        updateWorkflowInspector
      );
      const curAg = state.agents.find(x => x.id === selectedAgent);
      if (curAg) {
        const wfTitle = document.getElementById('wfNodeTitle');
        const wfState = document.getElementById('wfNodeState');
        const wfSummary = document.getElementById('wfNodeSummary');
        if (wfTitle) wfTitle.textContent = `${curAg.name} (${curAg.title})`;
        if (wfState) {
          wfState.className = `status-badge ${curAg.state}`;
          wfState.textContent = curAg.state === 'idle' ? 'ready' : curAg.state;
        }
        if (wfSummary) wfSummary.textContent = curAg.last_summary || SIMPLE_ROLES[curAg.id] || curAg.speech_idle;
      }
    }
    renderWorkflow(state.workflow, state.agents);
    const feed = document.getElementById('liveFeedList');
    const items = state.live_feed || [];
    feed.innerHTML = items.length
      ? items.map(f => `<li><span class="feed-ts">${esc(f.ts.slice(11, 19))}</span> <strong>${esc(f.name)}</strong>: ${esc(f.message)}</li>`).join('')
      : '<li class="muted">Real-time updates appear here whenever an assistant runs.</li>';
  }

  function renderWorkflow(workflow, agents) {
    const badge = document.getElementById('workflowBadge');
    const summary = document.getElementById('wfSummaryText');
    const bar = document.getElementById('wfProgressBar');
    const list = document.getElementById('wfStepList');
    if (!workflow || !workflow.steps || !workflow.steps.length) {
      badge.className = 'status-badge idle';
      badge.textContent = 'Standing By';
      bar.style.width = '0%';
      list.innerHTML = '<li class="wf-step-item"><p>No search running right now. Click <strong>Find Work &amp; Draft Emails</strong> at the top to start.</p></li>';
      return;
    }
    const byId = Object.fromEntries((agents || []).map(a => [a.id, a]));
    const total = workflow.steps.length;
    const done = workflow.steps.filter(s => !['queued', 'working'].includes(s.state)).length;
    const pct = Math.round((done / total) * 100);
    badge.className = `status-badge ${workflow.state}`;
    badge.textContent = workflow.state === 'running' ? `Running · ${pct}%` : workflow.state === 'finished' ? 'Completed' : `Done · ${pct}%`;
    summary.textContent = `${done} of ${total} assistants finished`;
    bar.style.width = `${pct}%`;

    list.innerHTML = workflow.steps.map(s => {
      const ag = byId[s.agent] || { name: s.agent, title: s.agent };
      return `
        <li class="wf-step-item">
          <div class="row-between">
            <strong>${esc(ag.name)} · ${esc(ag.title)}</strong>
            <span class="status-badge ${esc(s.state)}">${esc(s.state === 'idle' ? 'ready' : s.state)}</span>
          </div>
          <p>${esc(s.summary || s.assignment)}</p>
        </li>
      `;
    }).join('');
  }

  // --- CRM DATA ---
  async function refreshCRMData() {
    const [leads, bounties, tasks] = await Promise.all([
      apiGet('/api/leads'),
      apiGet('/api/bounties'),
      apiGet('/api/tasks'),
    ]);

    const tbody = document.getElementById('leadsTbody');
    tbody.innerHTML = leads.map(l => `
      <tr>
        <td><strong>${esc(l.name)}</strong><br/><span class="muted tiny">${esc(l.stack || l.channel)}</span></td>
        <td><div>${esc(l.contact_email || '—')}</div><div class="muted tiny">${esc(l.x_handle || '')}</div></td>
        <td>
          <div>${esc(l.hook || l.open_issue_title || '—')}</div>
          ${l.audit_score != null ? `<span class="muted tiny">Code Score: ${l.audit_score}/100</span>` : ''}
        </td>
        <td><strong>$${Number(l.deal_usd).toLocaleString()}</strong></td>
        <td>
          <select data-stage-lead="${l.id}">
            ${STAGES.map(([k, lbl]) => `<option value="${k}" ${l.stage === k ? 'selected' : ''}>${lbl}</option>`).join('')}
          </select>
        </td>
        <td>
          <div class="btn-row">
            ${l.audit_report_rel ? `<button type="button" class="bm-btn" data-open-report="/reports/${esc(l.audit_report_rel)}" data-report-name="${esc(l.name)}">Report</button>` : ''}
            ${l.url && l.url.startsWith('https://github.com/') && !l.audit_report_rel ? `<button type="button" class="bm-btn" data-audit-lead="${l.id}">Check Code</button>` : ''}
            <button type="button" class="bm-btn" data-draft-lead="${l.id}">Write Email</button>
          </div>
        </td>
      </tr>
    `).join('');

    tbody.querySelectorAll('[data-stage-lead]').forEach(sel => {
      sel.addEventListener('change', async () => {
        try {
          await apiPost('/api/leads/stage', { lead_id: Number(sel.dataset.stageLead), stage: sel.value });
          toast('Status saved');
          refreshState();
        } catch (err) { toast(err.message); }
      });
    });

    tbody.querySelectorAll('[data-open-report]').forEach(btn => {
      btn.addEventListener('click', () => {
        switchTab('browser');
        browserCtrl.openLocalReport(btn.dataset.openReport, btn.dataset.reportName);
      });
    });

    tbody.querySelectorAll('[data-audit-lead]').forEach(btn => {
      btn.addEventListener('click', async () => {
        btn.disabled = true; btn.textContent = 'Checking…';
        try {
          await apiPost('/api/agents/run', { agent: 'auditor', kwargs: { lead_id: Number(btn.dataset.auditLead) }, async: false });
          toast('Code report ready!');
          await refreshAll();
        } catch (err) { toast(err.message); }
      });
    });

    tbody.querySelectorAll('[data-draft-lead]').forEach(btn => {
      btn.addEventListener('click', async () => {
        try {
          const res = await apiPost('/api/agents/run', { agent: 'drafter', kwargs: { lead_id: Number(btn.dataset.draftLead) }, async: false });
          const ids = res.details?.draft_ids || [];
          await browserCtrl.refreshDrafts(ids[0]);
          switchTab('browser');
          toast('Email draft ready for your review');
          refreshState();
        } catch (err) { toast(err.message); }
      });
    });

    const BOUNTY_STATES = [
      ['open', 'Open'],
      ['working', 'Working'],
      ['submitted', 'PR Submitted'],
      ['won', 'Paid / Won'],
      ['closed', 'Closed'],
      ['disqualified', 'Skipped'],
    ];
    const bList = document.getElementById('bountiesList');
    bList.innerHTML = bounties.map(b => `
      <div class="list-item">
        <div class="row-between">
          <strong>${esc(b.repo)} — $${Number(b.payout_usd).toLocaleString()}</strong>
          <div class="btn-row">
            <span class="muted tiny">${Number(b.competition_count || 0)} comments</span>
            <select data-bounty-status="${b.id}" aria-label="Bounty status">
              ${BOUNTY_STATES.map(([k, lbl]) => `<option value="${k}" ${b.status === k ? 'selected' : ''}>${lbl}</option>`).join('')}
            </select>
          </div>
        </div>
        <div><a href="${esc(b.url)}" target="_blank" rel="noopener">${esc(b.title)} ↗</a></div>
        <div class="muted tiny">Payout: ${esc(b.payout_rail)} · ${esc(b.notes)}</div>
      </div>
    `).join('') || '<p class="muted">No bug bounties yet. Click "Scan Fresh Bounties".</p>';

    bList.querySelectorAll('[data-bounty-status]').forEach(sel => {
      sel.addEventListener('change', async () => {
        try {
          await apiPost('/api/bounties/status', { bounty_id: Number(sel.dataset.bountyStatus), status: sel.value });
          toast('Bounty status saved');
          refreshState();
        } catch (err) { toast(err.message); }
      });
    });

    const tasksEl = document.getElementById('tasksList');
    tasksEl.innerHTML = tasks.map(t => `
      <div class="list-item">
        <label class="task-row ${t.status === 'done' ? 'task-done' : ''}">
          <input type="checkbox" data-task-id="${t.id}" ${t.status === 'done' ? 'checked' : ''} />
          <div><strong>${esc(t.title)}</strong><div class="muted tiny">${esc(t.detail)}</div></div>
        </label>
      </div>
    `).join('') || '<p class="muted">All caught up!</p>';

    tasksEl.querySelectorAll('[data-task-id]').forEach(cb => {
      cb.addEventListener('change', async () => {
        try { await apiPost('/api/tasks/toggle', { task_id: Number(cb.dataset.taskId), done: cb.checked }); refreshAll(); }
        catch (err) { toast(err.message); }
      });
    });
  }

  // --- GUIDED SETTINGS & CONNECTIONS MODAL ---
  const settingsModal = document.getElementById('settingsModal');

  async function refreshConnections() {
    try {
      const [conn, cfg] = await Promise.all([apiGet('/api/connections'), apiGet('/api/settings')]);
      const ghB = document.getElementById('ghConnBadge');
      ghB.className = `status-badge ${conn.github.connected ? 'ok' : 'blocked'}`;
      ghB.textContent = conn.github.connected ? 'Connected' : 'Not Connected';
      document.getElementById('ghConnText').textContent = conn.github.message;

      const gmB = document.getElementById('gmailConnBadge');
      gmB.className = `status-badge ${conn.gmail.connected ? 'ok' : 'idle'}`;
      gmB.textContent = conn.gmail.connected ? 'Connected' : 'Browser Mode';
      document.getElementById('gmailConnText').textContent = conn.gmail.message;
      document.getElementById('setGmailAddr').value = conn.gmail.email || '';

      document.getElementById('setTarget').value = conn.payouts.monthly_target_usd || 5000;
      document.getElementById('setDailyCap').value = conn.payouts.max_daily_sends || 15;
      document.getElementById('setPayoutRails').value = conn.payouts.rails || '';
      document.getElementById('setTopic').value = cfg.default_campaign_topic || 'all';
      document.getElementById('setAutopilotInterval').value = cfg.autopilot_interval_minutes || 45;
      document.getElementById('setAutopilotToggle').checked = cfg.autopilot_enabled !== false;
      document.getElementById('setAutoSendToggle').checked = Boolean(cfg.auto_send_approved);
      document.getElementById('setPauseToggle').checked = Boolean(appState?.paused);

      document.getElementById('settingsConnDot').classList.toggle('ok', conn.github.connected);
    } catch (_) {}
  }

  function openSettings() {
    refreshConnections();
    settingsModal.showModal();
  }
  document.getElementById('btnOpenSettings').addEventListener('click', openSettings);
  document.getElementById('btnShortcutGmailSettings').addEventListener('click', openSettings);
  document.getElementById('btnCloseSettings').addEventListener('click', () => settingsModal.close());

  document.getElementById('btnGhWebLogin').addEventListener('click', async () => {
    try {
      const res = await apiPost('/api/connections/github/web');
      toast(res.message);
    } catch (err) { toast(err.message); }
  });

  document.getElementById('btnGhRefresh').addEventListener('click', async () => {
    await refreshConnections();
    toast('Refreshed GitHub status');
  });

  document.getElementById('btnGhSaveToken').addEventListener('click', async () => {
    const token = document.getElementById('ghTokenInput').value.trim();
    if (!token) { toast('Paste your GitHub token first.'); return; }
    try {
      const res = await apiPost('/api/connections/github/token', { token });
      document.getElementById('ghTokenInput').value = '';
      await refreshConnections();
      toast(res.message || 'GitHub connected!');
    } catch (err) { toast(err.message); }
  });

  document.getElementById('btnSaveGmail').addEventListener('click', async () => {
    try {
      const email = document.getElementById('setGmailAddr').value.trim();
      const pw = document.getElementById('setGmailAppPw').value.trim();
      await apiPost('/api/connections/gmail/save', { email, app_password: pw });
      document.getElementById('setGmailAppPw').value = '';
      await refreshConnections();
      await refreshState();
      toast('Gmail settings saved securely on your device!');
    } catch (err) { toast(err.message); }
  });

  document.getElementById('btnTestGmail').addEventListener('click', async () => {
    toast('Testing Gmail connection…');
    try {
      const res = await apiPost('/api/connections/gmail/test');
      toast(res.message);
      await refreshConnections();
    } catch (err) { toast(err.message); }
  });

  document.getElementById('btnDisconnectGmail').addEventListener('click', async () => {
    try {
      await apiPost('/api/connections/gmail/disconnect');
      await refreshConnections();
      await refreshState();
      toast('Gmail disconnected');
    } catch (err) { toast(err.message); }
  });

  document.getElementById('settingsForm').addEventListener('submit', async e => {
    e.preventDefault();
    try {
      currentTopic = document.getElementById('setTopic').value || 'all';
      const autopilotOn = document.getElementById('setAutopilotToggle').checked;
      await apiPost('/api/settings', {
        monthly_target_usd: Number(document.getElementById('setTarget').value) || 5000,
        max_daily_sends: Number(document.getElementById('setDailyCap').value) || 15,
        default_campaign_topic: currentTopic,
        autopilot_enabled: autopilotOn,
        auto_send_approved: document.getElementById('setAutoSendToggle').checked,
        autopilot_interval_minutes: Number(document.getElementById('setAutopilotInterval').value) || 45,
      });
      await apiPost('/api/autopilot/toggle', { enabled: autopilotOn });
      await apiPost('/api/profile', {
        payout_rails: document.getElementById('setPayoutRails').value.trim(),
      });
      await apiPost('/api/pause', { paused: document.getElementById('setPauseToggle').checked });
      settingsModal.close();
      toast('Settings & Automation saved!');
      refreshAll();
    } catch (err) { toast(err.message); }
  });

  // --- TOP & CRM BUTTONS ---
  document.getElementById('btnLaunchCampaign').addEventListener('click', async () => {
    try {
      await apiPost('/api/campaign/start', { name: 'All-Stack Work & Bounty Search', topic: currentTopic });
      toast('Your 9 assistants are working live — watch the 3D office!');
      refreshState();
    } catch (err) { toast(err.message); }
  });

  document.getElementById('btnToggleAddLead').addEventListener('click', () => {
    document.getElementById('addLeadForm').hidden = !document.getElementById('addLeadForm').hidden;
  });
  document.getElementById('btnToggleAddCash').addEventListener('click', () => {
    document.getElementById('addRevenueForm').hidden = !document.getElementById('addRevenueForm').hidden;
  });
  document.querySelectorAll('[data-close-drawer]').forEach(btn => {
    btn.addEventListener('click', () => { document.getElementById(btn.dataset.closeDrawer).hidden = true; });
  });

  document.getElementById('addLeadForm').addEventListener('submit', async e => {
    e.preventDefault();
    try {
      await apiPost('/api/leads', {
        name: document.getElementById('nlName').value.trim(),
        contact_email: document.getElementById('nlEmail').value.trim(),
        url: document.getElementById('nlUrl').value.trim(),
        deal_usd: Number(document.getElementById('nlDeal').value) || 1500,
        hook: document.getElementById('nlHook').value.trim(),
        channel: 'Manual',
        stage: 'discovered',
      });
      e.target.reset();
      document.getElementById('nlDeal').value = '1500';
      document.getElementById('addLeadForm').hidden = true;
      toast('Added new opportunity!');
      refreshAll();
    } catch (err) { toast(err.message); }
  });

  document.getElementById('addRevenueForm').addEventListener('submit', async e => {
    e.preventDefault();
    try {
      await apiPost('/api/revenue', {
        label: document.getElementById('rvLabel').value.trim(),
        amount_usd: Number(document.getElementById('rvAmount').value),
        rail: document.getElementById('rvRail').value,
        fira_ref: document.getElementById('rvFira').value.trim(),
      });
      e.target.reset();
      document.getElementById('addRevenueForm').hidden = true;
      toast('Payment recorded toward your monthly goal!');
      refreshAll();
    } catch (err) { toast(err.message); }
  });

  document.getElementById('btnQuickScout').addEventListener('click', async () => {
    try { await apiPost('/api/agents/run', { agent: 'scout', kwargs: { query_topic: currentTopic }, async: true }); toast('Radar is searching for new startups…'); refreshState(); }
    catch (err) { toast(err.message); }
  });
  document.getElementById('btnQuickAuditNext').addEventListener('click', async () => {
    try { await apiPost('/api/agents/run', { agent: 'auditor', async: true }); toast('Shield is checking the next codebase…'); refreshState(); }
    catch (err) { toast(err.message); }
  });
  document.getElementById('btnScanBounties').addEventListener('click', async () => {
    try { await apiPost('/api/agents/run', { agent: 'bounty', async: true }); toast('Hunter is scanning fresh bug bounties…'); refreshState(); }
    catch (err) { toast(err.message); }
  });
  document.getElementById('btnSyncSchedule').addEventListener('click', async () => {
    try { await apiPost('/api/agents/run', { agent: 'scheduler', async: false }); toast('Follow-ups updated!'); refreshAll(); }
    catch (err) { toast(err.message); }
  });
  document.getElementById('btnRunHealth').addEventListener('click', async () => {
    try { await apiPost('/api/agents/run', { agent: 'analytics', async: false }); toast('Health & daily summary updated!'); refreshAll(); }
    catch (err) { toast(err.message); }
  });

  async function refreshState() {
    try {
      appState = await apiGet('/api/state');
      renderState(appState);
      window.dispatchEvent(new CustomEvent('revenue-state-updated', { detail: appState }));
    } catch (_) {
      document.getElementById('sysStatusLabel').textContent = 'Connecting to local office…';
    }
  }

  async function refreshAll() {
    await refreshState();
    await refreshCRMData();
    await refreshConnections();
    if (browserCtrl) await browserCtrl.refreshReports();
  }

  browserCtrl = window.RevenueBrowser.init({ get: apiGet, post: apiPost, toast, refreshAll });
  refreshAll();
  setInterval(refreshState, 2200);
})();
