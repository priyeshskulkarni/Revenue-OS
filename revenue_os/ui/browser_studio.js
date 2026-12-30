'use strict';

window.RevenueBrowser = (function () {
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
  }

  let draftsCache = [];

  function init(api) {
    const urlInput = document.getElementById('browserUrlInput');
    const viewport = document.getElementById('browserViewport');
    const reportSelect = document.getElementById('localReportSelect');
    const draftSelect = document.getElementById('draftSelect');
    const compTo = document.getElementById('compTo');

    function syncConfirmPreview() {
      const preview = document.getElementById('confirmEmailPreview');
      if (preview) preview.textContent = compTo.value.trim() || '(enter email above)';
    }
    compTo.addEventListener('input', syncConfirmPreview);

    async function exploreUrl(rawUrl) {
      const target = (rawUrl || urlInput.value || '').trim();
      if (!target) return;
      urlInput.value = target;
      viewport.innerHTML = '<div class="browser-empty"><h3>Loading page…</h3><p>Checking site info and public contact emails.</p></div>';
      try {
        const res = await api.post('/api/browser/explore', { url: target });
        renderExploreResult(res);
      } catch (err) {
        viewport.innerHTML = `
          <div class="browser-empty">
            <h3>Open in Full Browser Window</h3>
            <p>This site requires interactive sign-in (${esc(err.message)}). Click <strong>↗ Open</strong> above to view it directly.</p>
          </div>
        `;
      }
    }

    async function openNative(rawUrl, title) {
      const target = (rawUrl || urlInput.value || '').trim();
      if (!target) return;
      urlInput.value = target;
      try {
        const res = await api.post('/api/browser/native-open', { url: target, title: title || target });
        if (res.opened) {
          api.toast(`Opened: ${title || target}`);
        } else {
          window.open(target, '_blank', 'noopener,noreferrer');
        }
      } catch (_) {
        window.open(target, '_blank', 'noopener,noreferrer');
      }
    }

    function openLocalReport(relUrl, label) {
      if (!relUrl) return;
      viewport.innerHTML = `
        <div class="row-between">
          <strong>Report: ${esc(label || relUrl)}</strong>
          <a href="${esc(relUrl)}" target="_blank" class="btn btn-ghost small-btn">↗ Full Screen</a>
        </div>
        <iframe src="${esc(relUrl)}" title="Saved code report"></iframe>
      `;
    }

    function renderExploreResult(res) {
      const emailsHtml = (res.emails || []).length
        ? res.emails.map(em => `<button type="button" class="bm-btn" data-use-email="${esc(em)}">✉ Email ${esc(em)}</button>`).join(' ')
        : '<span class="muted small">No email listed on this page</span>';

      const issuesHtml = (res.issues || []).length
        ? `<div class="explore-issues"><h4>Open Issues</h4>${res.issues.map(i => `
            <div class="explore-issue">
              <div class="row-between"><strong>#${esc(i.number)} ${esc(i.title)}</strong><a href="${esc(i.url)}" target="_blank" rel="noopener">View ↗</a></div>
            </div>`).join('')}</div>`
        : '';

      const actionsHtml = res.kind === 'github_repo'
        ? `<button type="button" class="btn btn-primary small-btn" id="btnAuditExplored">Check Code Health</button>
           <button type="button" class="btn btn-ghost small-btn" id="btnSaveExploredLead">+ Save Opportunity</button>`
        : `<button type="button" class="btn btn-ghost small-btn" id="btnSaveExploredLead">+ Save Opportunity</button>`;

      viewport.innerHTML = `
        <div class="explore-card">
          <div class="row-between"><h3>${esc(res.title)}</h3></div>
          ${res.description ? `<p class="muted small">${esc(res.description)}</p>` : ''}
          <div class="btn-row">${actionsHtml}</div>
          <div><strong class="small">Contacts Found:</strong> <div class="btn-row" style="margin-top:4px">${emailsHtml}</div></div>
          ${issuesHtml}
          <div class="explore-excerpt">${esc(res.excerpt || '')}</div>
        </div>
      `;

      viewport.querySelectorAll('[data-use-email]').forEach(b => {
        b.addEventListener('click', () => {
          compTo.value = b.dataset.useEmail;
          syncConfirmPreview();
          api.toast(`Added ${b.dataset.useEmail} to Email Composer`);
        });
      });

      const auditBtn = viewport.querySelector('#btnAuditExplored');
      if (auditBtn) {
        auditBtn.addEventListener('click', async () => {
          auditBtn.disabled = true; auditBtn.textContent = 'Checking…';
          try {
            const out = await api.post('/api/audit/run', { repo_url: res.url });
            api.toast(`Code check complete: Score ${out.score}/100`);
            await refreshReports();
            if (out.report_rel) openLocalReport(`/reports/${out.report_rel}`, res.title);
          } catch (err) { api.toast(err.message); }
          finally { auditBtn.disabled = false; auditBtn.textContent = 'Check Code Health'; }
        });
      }

      const saveBtn = viewport.querySelector('#btnSaveExploredLead');
      if (saveBtn) {
        saveBtn.addEventListener('click', async () => {
          try {
            const topIssue = (res.issues || [])[0];
            await api.post('/api/leads', {
              repo_full_name: res.kind === 'github_repo' ? res.url.replace('https://github.com/', '').replace(/\/$/, '') : '',
              name: (res.title || res.url).split('—')[0].trim(),
              url: res.url,
              website: res.homepage || res.url,
              contact_email: (res.emails || [])[0] || '',
              stack: res.language || 'Software',
              stars: res.stars || 0,
              open_issue_num: topIssue ? topIssue.number : null,
              open_issue_url: topIssue ? topIssue.url : '',
              open_issue_title: topIssue ? topIssue.title : '',
              hook: topIssue ? `#${topIssue.number} ${topIssue.title}` : (res.description || 'Added from browser'),
              deal_usd: 1500,
              stage: 'discovered',
            });
            api.toast('Saved to Opportunities!');
            api.refreshAll();
          } catch (err) { api.toast(err.message); }
        });
      }
    }

    document.getElementById('btnExploreUrl').addEventListener('click', () => exploreUrl());
    urlInput.addEventListener('keydown', e => { if (e.key === 'Enter') exploreUrl(); });
    document.getElementById('btnNativeOpen').addEventListener('click', () => openNative());

    document.querySelectorAll('.bm-btn[data-url]').forEach(btn => {
      btn.addEventListener('click', () => {
        if (btn.dataset.native === '1') openNative(btn.dataset.url, btn.textContent.trim());
        else exploreUrl(btn.dataset.url);
      });
    });

    async function refreshReports() {
      const files = await api.get('/api/reports');
      const prev = reportSelect.value;
      reportSelect.innerHTML = '<option value="">📄 Saved Reports…</option>' +
        files.map(f => `<option value="${esc(f.url)}">${esc(f.rel)}</option>`).join('');
      if (prev) reportSelect.value = prev;
    }

    reportSelect.addEventListener('change', () => {
      if (reportSelect.value) openLocalReport(reportSelect.value, reportSelect.selectedOptions[0].textContent);
    });

    async function refreshDrafts(selectId) {
      draftsCache = await api.get('/api/drafts');
      const currentVal = selectId != null ? String(selectId) : draftSelect.value;
      draftSelect.innerHTML = '<option value="">+ Write a New Email…</option>' +
        draftsCache.map(d => `<option value="${d.id}">${d.status === 'pending' ? '● ' : ''}${esc(d.lead_name || d.recipient || d.subject.slice(0, 34))} (${esc(d.status)})</option>`).join('');
      if (currentVal && draftsCache.some(d => String(d.id) === currentVal)) {
        draftSelect.value = currentVal;
        loadDraftIntoComposer(Number(currentVal));
      }
      syncConfirmPreview();
    }

    function loadDraftIntoComposer(id) {
      const d = draftsCache.find(x => x.id === id);
      if (!d) { document.getElementById('compDraftId').value = ''; return; }
      document.getElementById('compDraftId').value = String(d.id);
      compTo.value = d.recipient || '';
      document.getElementById('compSubject').value = d.subject || '';
      document.getElementById('compBody').value = d.body || '';
      document.getElementById('smtpConfirmCheck').checked = false;
      syncConfirmPreview();
    }

    draftSelect.addEventListener('change', () => {
      if (!draftSelect.value) {
        document.getElementById('compDraftId').value = '';
        compTo.value = '';
        document.getElementById('compSubject').value = '';
        document.getElementById('compBody').value = '';
        syncConfirmPreview();
      } else {
        loadDraftIntoComposer(Number(draftSelect.value));
      }
    });

    document.getElementById('btnDraftNextLeads').addEventListener('click', async () => {
      try {
        await api.post('/api/agents/run', { agent: 'drafter', async: false });
        await refreshDrafts();
        api.refreshAll();
        api.toast('Quill drafted ready-to-review emails');
      } catch (err) { api.toast(err.message); }
    });

    document.getElementById('emailComposerForm').addEventListener('submit', async e => {
      e.preventDefault();
      const id = document.getElementById('compDraftId').value;
      const payload = {
        recipient: compTo.value.trim(),
        subject: document.getElementById('compSubject').value.trim(),
        body: document.getElementById('compBody').value.trim(),
      };
      try {
        const saved = id
          ? await api.post('/api/drafts/update', { draft_id: Number(id), ...payload })
          : await api.post('/api/drafts', payload);
        await refreshDrafts(saved.id);
        api.refreshAll();
        api.toast('Draft saved!');
      } catch (err) { api.toast(err.message); }
    });

    document.getElementById('btnOpenGmailCompose').addEventListener('click', () => {
      const to = compTo.value.trim();
      const su = document.getElementById('compSubject').value.trim();
      const body = document.getElementById('compBody').value.trim();
      const url = `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(to)}&su=${encodeURIComponent(su)}&body=${encodeURIComponent(body)}`;
      openNative(url, `Gmail → ${to || 'Compose'}`);
    });

    document.getElementById('btnApproveDraft')?.addEventListener('click', async () => {
      let id = document.getElementById('compDraftId').value;
      try {
        if (!id) {
          const saved = await api.post('/api/drafts', {
            recipient: compTo.value.trim(),
            subject: document.getElementById('compSubject').value.trim(),
            body: document.getElementById('compBody').value.trim(),
          });
          id = String(saved.id);
        }
        await api.post('/api/drafts/status', { draft_id: Number(id), status: 'approved' });
        await refreshDrafts(Number(id));
        api.refreshAll();
        api.toast('Draft Approved! Ready for automated send queue.');
      } catch (err) { api.toast(err.message); }
    });

    document.getElementById('btnMarkSent').addEventListener('click', async () => {
      const id = document.getElementById('compDraftId').value;
      if (!id) { api.toast('Save your draft first, then mark sent.'); return; }
      try {
        await api.post('/api/drafts/status', { draft_id: Number(id), status: 'sent' });
        await refreshDrafts();
        api.refreshAll();
        api.toast('Marked as Sent!');
      } catch (err) { api.toast(err.message); }
    });

    document.getElementById('btnRejectDraft').addEventListener('click', async () => {
      const id = document.getElementById('compDraftId').value;
      if (!id) return;
      try {
        await api.post('/api/drafts/status', { draft_id: Number(id), status: 'rejected' });
        await refreshDrafts();
        api.refreshAll();
        api.toast('Draft removed');
      } catch (err) { api.toast(err.message); }
    });

    document.getElementById('btnSendSmtp').addEventListener('click', async () => {
      let id = document.getElementById('compDraftId').value;
      const to = compTo.value.trim();
      if (!to) { api.toast('Enter recipient email first.'); return; }
      try {
        if (!id) {
          const saved = await api.post('/api/drafts', {
            recipient: to,
            subject: document.getElementById('compSubject').value.trim(),
            body: document.getElementById('compBody').value.trim(),
          });
          id = String(saved.id);
        }
        await api.post('/api/drafts/send', {
          draft_id: Number(id),
          human_confirmed: document.getElementById('smtpConfirmCheck').checked,
          confirm_recipient: to,
        });
        await refreshDrafts();
        api.refreshAll();
        api.toast(`Email sent cleanly to ${to}!`);
      } catch (err) { api.toast(err.message); }
    });

    refreshReports();
    refreshDrafts();

    return { exploreUrl, openNative, openLocalReport, refreshReports, refreshDrafts, loadDraftIntoComposer };
  }

  return { init };
})();
