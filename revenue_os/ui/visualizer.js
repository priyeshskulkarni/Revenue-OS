'use strict';

window.RevenueViz = (function () {
  const NODES = [
    {
      id: 'orchestrator',
      label: 'Nova Trigger',
      sub: 'Orchestrator',
      kind: 'trigger',
      x: 24, y: 146, w: 80, h: 60,
      icon: '⚡', iconBg: '#5da37e',
    },
    {
      id: 'scout',
      label: 'Radar Scout',
      sub: 'GitHub Leads',
      kind: 'agent',
      x: 146, y: 54, w: 146, h: 56,
      icon: '◎', iconBg: '#8b9cd6',
      subNode: { label: 'GitHub CLI', edgeLabel: 'API', icon: '⌘', cx: 238, cy: 146 },
    },
    {
      id: 'bounty',
      label: 'Hunter Bounty',
      sub: 'Paid Issues',
      kind: 'agent',
      x: 146, y: 232, w: 146, h: 56,
      icon: '◈', iconBg: '#a792d4',
    },
    {
      id: 'auditor',
      label: 'Shield Auditor',
      sub: 'Static Audit',
      kind: 'agent',
      x: 344, y: 34, w: 148, h: 56,
      icon: '⛨', iconBg: '#d9a05b',
      subNode: { label: 'shipcheck', edgeLabel: 'Tool', icon: '✓', cx: 438, cy: 126 },
    },
    {
      id: 'contacts',
      label: 'Pulse Enricher',
      sub: 'Public Contacts',
      kind: 'agent',
      x: 344, y: 194, w: 148, h: 56,
      icon: '⛓', iconBg: '#8b9cd6',
    },
    {
      id: 'drafter',
      label: 'Quill Drafter',
      sub: 'Evidence Pitch',
      kind: 'agent',
      x: 542, y: 112, w: 148, h: 56,
      icon: '✎', iconBg: '#d97757',
      subNode: { label: 'FP Firewall', edgeLabel: 'Guard', icon: '⛨', cx: 636, cy: 206 },
    },
    {
      id: 'email',
      label: 'Mercury Outbox',
      sub: 'HITL Email',
      kind: 'action',
      x: 744, y: 34, w: 116, h: 56,
      icon: '✉', iconBg: '#5da37e',
    },
    {
      id: 'scheduler',
      label: 'Chrono CRM',
      sub: 'Follow-Ups',
      kind: 'agent',
      x: 744, y: 146, w: 116, h: 56,
      icon: '◷', iconBg: '#8b9cd6',
    },
    {
      id: 'analytics',
      label: 'Oracle Guardian',
      sub: 'Live Analysis',
      kind: 'agent',
      x: 744, y: 254, w: 116, h: 56,
      icon: '∿', iconBg: '#d97757',
    },
  ];

  const EDGES = [
    { from: 'orchestrator', to: 'scout', path: 'M 104 176 C 126 176, 124 82, 146 82' },
    { from: 'orchestrator', to: 'bounty', path: 'M 104 176 C 126 176, 124 260, 146 260' },
    { from: 'scout', to: 'auditor', path: 'M 292 82 C 318 82, 318 62, 344 62' },
    { from: 'scout', to: 'contacts', path: 'M 292 82 C 322 82, 316 222, 344 222' },
    { from: 'bounty', to: 'contacts', path: 'M 292 260 C 318 260, 318 222, 344 222' },
    { from: 'auditor', to: 'drafter', path: 'M 492 62 C 518 62, 516 140, 542 140' },
    { from: 'contacts', to: 'drafter', path: 'M 492 222 C 518 222, 516 140, 542 140' },
    { from: 'drafter', to: 'email', path: 'M 690 140 C 718 140, 718 62, 744 62' },
    { from: 'drafter', to: 'scheduler', path: 'M 690 140 C 718 140, 718 174, 744 174' },
    { from: 'bounty', to: 'analytics', path: 'M 292 260 C 480 326, 610 282, 744 282' },
    { from: 'drafter', to: 'analytics', path: 'M 690 140 C 722 140, 716 282, 744 282' },
  ];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, m => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[m]));
  }

  function renderDAG(container, state, selectedId, onSelect) {
    if (!container || !state || !state.agents) return;
    const byId = Object.fromEntries(state.agents.map(a => [a.id, a]));
    const activePairs = new Set((state.active_edges || []).map(e => `${e.from}->${e.to}`));
    const pendingDrafts = Number(state.revenue?.drafts_pending || 0);

    const edgesSvg = EDGES.map((e, idx) => {
      const fromAg = byId[e.from];
      const toAg = byId[e.to];
      const isAct = activePairs.has(`${e.from}->${e.to}`) || fromAg?.state === 'working' || toAg?.state === 'working';
      const done = fromAg?.state === 'completed' || toAg?.state === 'completed';
      const stroke = isAct ? '#d97757' : done ? '#8c8981' : '#4a4741';
      return `
        <g>
          <path d="${e.path}" fill="none" stroke="${stroke}" stroke-width="${isAct ? 2.1 : 1.45}" stroke-opacity="${isAct || done ? 0.9 : 0.55}" />
          ${(isAct || done) ? `<circle r="2.8" fill="${isAct ? '#d97757' : '#5da37e'}"><animateMotion dur="${2.4 + (idx % 3) * 0.45}s" repeatCount="indefinite" path="${e.path}" /></circle>` : ''}
        </g>
      `;
    }).join('');

    const nodesSvg = NODES.map(n => {
      const ag = byId[n.id] || { id: n.id, name: n.label, title: n.sub, state: 'idle' };
      const isSel = ag.id === selectedId;
      const st = ag.state || 'idle';
      const isHitlWarn = n.id === 'email' && pendingDrafts > 0;
      const stroke = st === 'failed' || isHitlWarn
        ? '#d46a6a'
        : st === 'working' || isSel
          ? '#d97757'
          : st === 'completed'
            ? '#5da37e'
            : '#4a4741';
      const midY = n.y + n.h / 2;
      const statusText = ag.duration_ms != null ? `${ag.duration_ms}ms` : (st === 'idle' ? n.sub : st);

      let subSvg = '';
      if (n.subNode) {
        const sx = n.x + n.w * 0.35;
        const sy = n.y + n.h;
        subSvg = `
          <g>
            <path d="M ${sx} ${sy} C ${sx} ${sy + 16}, ${n.subNode.cx} ${n.subNode.cy - 30}, ${n.subNode.cx} ${n.subNode.cy - 19}"
                  fill="none" stroke="#6d6a63" stroke-width="1.2" stroke-dasharray="4 4" />
            <rect x="${sx - 3.5}" y="${sy - 3.5}" width="7" height="7" transform="rotate(45 ${sx} ${sy})" fill="#7f7c74" />
            <text x="${(sx + n.subNode.cx) / 2 + 14}" y="${sy + 14}" text-anchor="middle" fill="#8c8981" font-size="8.5" font-family="monospace">${esc(n.subNode.edgeLabel)}</text>
            <circle cx="${n.subNode.cx}" cy="${n.subNode.cy}" r="18" fill="#262522" stroke="#4f4c46" stroke-width="1.35" />
            <text x="${n.subNode.cx}" y="${n.subNode.cy + 4}" text-anchor="middle" fill="#ecebe6" font-size="11.5">${n.subNode.icon}</text>
            <text x="${n.subNode.cx}" y="${n.subNode.cy + 30}" text-anchor="middle" fill="#b8b5ad" font-size="8.5">${esc(n.subNode.label)}</text>
          </g>
        `;
      }

      const cardShape = n.kind === 'trigger'
        ? `<path class="wf-node-card" d="M ${n.x + 26} ${n.y} H ${n.x + n.w - 9} Q ${n.x + n.w} ${n.y} ${n.x + n.w} ${n.y + 9} V ${n.y + n.h - 9} Q ${n.x + n.w} ${n.y + n.h} ${n.x + n.w - 9} ${n.y + n.h} H ${n.x + 26} A 26 30 0 0 1 ${n.x + 26} ${n.y} Z" fill="#2b2a27" stroke="${stroke}" stroke-width="${isSel || isHitlWarn ? 1.8 : 1.4}" />`
        : `<rect class="wf-node-card" x="${n.x}" y="${n.y}" width="${n.w}" height="${n.h}" rx="9" fill="#2b2a27" stroke="${stroke}" stroke-width="${isSel || isHitlWarn ? 1.8 : 1.4}" />`;

      const innerContent = n.kind === 'trigger'
        ? `
          <text x="${n.x - 14}" y="${midY + 4}" fill="#d97757" font-size="11">⚡</text>
          <circle cx="${n.x + n.w / 2 + 2}" cy="${midY}" r="14" fill="${n.iconBg}" fill-opacity="0.22" />
          <text x="${n.x + n.w / 2 + 2}" y="${midY + 5}" text-anchor="middle" fill="${n.iconBg}" font-size="14">${n.icon}</text>
          <text x="${n.x + n.w / 2}" y="${n.y + n.h + 15}" text-anchor="middle" fill="#ecebe6" font-size="9.5" font-weight="600">${esc(ag.name || n.label)}</text>
          <text x="${n.x + n.w / 2}" y="${n.y + n.h + 26}" text-anchor="middle" fill="#8c8981" font-size="8.2">${esc(statusText)}</text>
        `
        : `
          <circle cx="${n.x + 20}" cy="${midY}" r="11.5" fill="${n.iconBg}" fill-opacity="0.2" />
          <text x="${n.x + 20}" y="${midY + 4}" text-anchor="middle" fill="${n.iconBg}" font-size="11.5" font-weight="700">${n.icon}</text>
          <text x="${n.x + 37}" y="${midY - 3}" fill="#ecebe6" font-size="10" font-weight="600">${esc(n.label)}</text>
          <text x="${n.x + 37}" y="${midY + 11}" fill="#8c8981" font-size="8.3">${esc(statusText.slice(0, 16))}</text>
          ${isHitlWarn ? `<text x="${n.x + n.w - 11}" y="${n.y + n.h - 7}" text-anchor="middle" fill="#d46a6a" font-size="10">▲</text>` : ''}
        `;

      const leftPort = n.kind !== 'trigger'
        ? `<circle cx="${n.x}" cy="${midY}" r="3.6" fill="#c5c2ba" stroke="#1d1c1a" stroke-width="1.2" />`
        : '';
      const rightPort = `<circle cx="${n.x + n.w}" cy="${midY}" r="3.6" fill="#c5c2ba" stroke="#1d1c1a" stroke-width="1.2" />`;

      return `
        <g>
          ${subSvg}
          <g class="dag-node" data-dag-agent="${esc(ag.id)}" style="cursor:pointer">
            ${cardShape}
            ${innerContent}
            ${leftPort}
            ${rightPort}
          </g>
        </g>
      `;
    }).join('');

    container.innerHTML = `
      <svg viewBox="0 0 886 332" style="width:100%;height:auto;display:block" role="img" aria-label="Revenue_OS 9-Agent Minimalist Workflow Graph">
        ${edgesSvg}
        ${nodesSvg}
      </svg>
    `;

    container.querySelectorAll('[data-dag-agent]').forEach(el => {
      el.addEventListener('click', () => onSelect(el.getAttribute('data-dag-agent')));
    });
  }

  return { renderDAG };
})();
