import * as THREE from './vendor/three.module.min.js';

export function addGroup(parent, x = 0, y = 0, z = 0) {
  const g = new THREE.Group();
  g.position.set(x, y, z);
  parent.add(g);
  return g;
}

export function addBox(parent, mat, x, y, z, w, h, d, cast = true, receive = true) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
  m.position.set(x, y, z);
  m.castShadow = cast;
  m.receiveShadow = receive;
  parent.add(m);
  return m;
}

export function addCyl(parent, mat, x, y, z, rt, rb, h, seg = 24, cast = true, receive = true) {
  const m = new THREE.Mesh(new THREE.CylinderGeometry(rt, rb, h, seg), mat);
  m.position.set(x, y, z);
  m.castShadow = cast;
  m.receiveShadow = receive;
  parent.add(m);
  return m;
}

export function addSphere(parent, mat, x, y, z, sx, sy, sz, seg = 18, cast = true) {
  const m = new THREE.Mesh(new THREE.SphereGeometry(1, seg, seg), mat);
  m.position.set(x, y, z);
  m.scale.set(sx, sy, sz);
  m.castShadow = cast;
  m.receiveShadow = true;
  parent.add(m);
  return m;
}

export function createStudioLighting(scene) {
  const hemi = new THREE.HemisphereLight(0xdbeafe, 0x312561, 1.4);
  scene.add(hemi);

  const key = new THREE.DirectionalLight(0xfff4e6, 1.85);
  key.position.set(10, 17, 14);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.camera.near = 2;
  key.shadow.camera.far = 48;
  const d = 14;
  key.shadow.camera.left = -d;
  key.shadow.camera.right = d;
  key.shadow.camera.top = d;
  key.shadow.camera.bottom = -d;
  key.shadow.bias = -0.0005;
  scene.add(key);

  // Soft front studio fill so character faces, blazers & hands are warmly illuminated
  const frontFill = new THREE.DirectionalLight(0xc7d2fe, 0.85);
  frontFill.position.set(-4, 7, 16);
  scene.add(frontFill);

  // Warm twilight rim light from skyline windows
  const rim = new THREE.DirectionalLight(0xf472b6, 0.72);
  rim.position.set(-14, 9, -14);
  scene.add(rim);

  // Central cyan holographic podium uplight
  const podiumGlow = new THREE.PointLight(0x38bdf8, 2.6, 16, 1.5);
  podiumGlow.position.set(0, 2.6, 0);
  scene.add(podiumGlow);

  // Left & Right studio purple/teal accent pools
  const leftAccent = new THREE.PointLight(0x8b5cf6, 1.4, 15, 1.6);
  leftAccent.position.set(-7.5, 4.2, -1);
  scene.add(leftAccent);

  const rightAccent = new THREE.PointLight(0x2dd4bf, 1.4, 15, 1.6);
  rightAccent.position.set(7.5, 4.2, -1);
  scene.add(rightAccent);

  return { hemi, key, frontFill, rim, podiumGlow, leftAccent, rightAccent };
}

function makeFloorTexture(theme = 'dark') {
  const c = document.createElement('canvas');
  c.width = 1024;
  c.height = 1024;
  const ctx = c.getContext('2d');
  const grad = ctx.createRadialGradient(512, 512, 60, 512, 512, 620);
  if (theme === 'light') {
    grad.addColorStop(0, '#ffffff');
    grad.addColorStop(0.5, '#eef4fb');
    grad.addColorStop(1, '#dce7f5');
  } else {
    grad.addColorStop(0, '#2a2468');
    grad.addColorStop(0.45, '#191a46');
    grad.addColorStop(1, '#0e112e');
  }
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 1024, 1024);

  // Subtle architectural tile grid
  ctx.strokeStyle = theme === 'light' ? 'rgba(14, 116, 144, 0.12)' : 'rgba(125, 211, 252, 0.08)';
  ctx.lineWidth = 2;
  for (let i = 0; i <= 1024; i += 64) {
    ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i, 1024); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, i); ctx.lineTo(1024, i); ctx.stroke();
  }
  // Concentric studio rings around central podium
  [160, 270, 390].forEach((r, idx) => {
    ctx.beginPath();
    ctx.arc(512, 512, r, 0, Math.PI * 2);
    ctx.strokeStyle = theme === 'light'
      ? (idx === 0 ? 'rgba(2, 132, 199, 0.40)' : 'rgba(99, 102, 241, 0.18)')
      : (idx === 0 ? 'rgba(56, 189, 248, 0.45)' : 'rgba(139, 92, 246, 0.22)');
    ctx.lineWidth = idx === 0 ? 4 : 2;
    ctx.stroke();
  });

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  return tex;
}

function makeSkylineTexture(theme = 'dark') {
  const c = document.createElement('canvas');
  c.width = 1024;
  c.height = 384;
  const ctx = c.getContext('2d');
  const sky = ctx.createLinearGradient(0, 0, 0, 384);
  if (theme === 'light') {
    sky.addColorStop(0, '#7dd3fc');
    sky.addColorStop(0.45, '#bae6fd');
    sky.addColorStop(0.82, '#e0f2fe');
    sky.addColorStop(1, '#fff7ed');
  } else {
    sky.addColorStop(0, '#171546');
    sky.addColorStop(0.45, '#432b7a');
    sky.addColorStop(0.76, '#b4538d');
    sky.addColorStop(1, '#f59e6c');
  }
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, 1024, 384);

  // Soft clouds
  ctx.fillStyle = theme === 'light' ? 'rgba(255, 255, 255, 0.72)' : 'rgba(255, 224, 242, 0.14)';
  for (let i = 0; i < 8; i++) {
    ctx.beginPath();
    ctx.ellipse(90 + i * 135, 100 + (i % 3) * 28, 95, 18, 0, 0, Math.PI * 2);
    ctx.fill();
  }

  // City skyline towers
  let x = 0;
  let seed = 17;
  const rand = () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; };
  while (x < 1024) {
    const w = 26 + Math.floor(rand() * 44);
    const h = 80 + Math.floor(rand() * 195);
    ctx.fillStyle = theme === 'light'
      ? `rgba(148, 163, 184, ${0.42 + rand() * 0.25})`
      : `rgba(21, 18, 56, ${0.78 + rand() * 0.2})`;
    ctx.fillRect(x, 384 - h, w, h);
    for (let wy = 384 - h + 10; wy < 372; wy += 12) {
      for (let wx = x + 5; wx < x + w - 6; wx += 9) {
        if (rand() > 0.42) {
          ctx.fillStyle = theme === 'light'
            ? (rand() > 0.65 ? 'rgba(255, 255, 255, 0.85)' : 'rgba(186, 230, 253, 0.75)')
            : (rand() > 0.72 ? 'rgba(125, 211, 252, 0.75)' : 'rgba(253, 224, 150, 0.65)');
          ctx.fillRect(wx, wy, 4, 6);
        }
      }
    }
    x += w + 4;
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function addPlant(parent, x, z) {
  const g = addGroup(parent, x, 0, z);
  const potMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.35, metalness: 0.1 });
  const soilMat = new THREE.MeshStandardMaterial({ color: 0x3b2a22, roughness: 0.95 });
  const leafMat = new THREE.MeshStandardMaterial({ color: 0x22c55e, roughness: 0.45, metalness: 0.05 });
  const leafDark = new THREE.MeshStandardMaterial({ color: 0x15803d, roughness: 0.5 });
  addCyl(g, potMat, 0, 0.34, 0, 0.34, 0.24, 0.68, 18);
  addCyl(g, soilMat, 0, 0.66, 0, 0.30, 0.30, 0.05, 16, false);
  for (let i = 0; i < 9; i++) {
    const a = (i / 9) * Math.PI * 2;
    const r = 0.18 + (i % 3) * 0.08;
    const h = 0.88 + (i % 4) * 0.18;
    const leaf = addSphere(g, i % 2 ? leafMat : leafDark, Math.cos(a) * r, h, Math.sin(a) * r, 0.14, 0.30, 0.07, 12);
    leaf.rotation.set(Math.sin(a) * 0.45, -a, Math.cos(a) * 0.45);
  }
}

export function createMonitorCanvas(width = 384, height = 224) {
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  const map = new THREE.CanvasTexture(canvas);
  map.colorSpace = THREE.SRGBColorSpace;
  return { canvas, ctx, map };
}

export function drawAgentMonitor(display, agent, metricValue, metricLabel, tick = 0) {
  const { ctx, map } = display;
  const w = ctx.canvas.width;
  const h = ctx.canvas.height;
  const accent = agent.color || '#38bdf8';

  const bg = ctx.createLinearGradient(0, 0, w, h);
  bg.addColorStop(0, '#0c1438');
  bg.addColorStop(1, '#191c4f');
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, w, h);

  // Top header bar
  ctx.fillStyle = 'rgba(56, 189, 248, 0.14)';
  ctx.fillRect(0, 0, w, 40);
  ctx.fillStyle = accent;
  ctx.fillRect(0, 0, 6, 40);

  ctx.fillStyle = '#f1f5ff';
  ctx.font = '700 18px system-ui, sans-serif';
  ctx.fillText(`${agent.name.toUpperCase()} · ${agent.title.toUpperCase()}`, 16, 26);

  // State pill
  const st = (agent.state || 'idle').toUpperCase();
  const stColor = { WORKING: '#38bdf8', COMPLETED: '#10b981', BLOCKED: '#f59e0b', FAILED: '#f43f5e' }[st] || '#94a3b8';
  ctx.fillStyle = stColor;
  ctx.beginPath();
  ctx.roundRect(w - 116, 8, 104, 24, 12);
  ctx.fill();
  ctx.fillStyle = '#070b1a';
  ctx.font = '800 12px system-ui, sans-serif';
  ctx.fillText(st, w - 102, 24);

  // Big metric readout
  ctx.fillStyle = '#ffffff';
  ctx.font = '800 48px system-ui, sans-serif';
  ctx.fillText(String(metricValue ?? '—'), 20, 108);
  ctx.fillStyle = '#94a3b8';
  ctx.font = '600 15px system-ui, sans-serif';
  ctx.fillText(metricLabel, 20, 134);

  // Live animated telemetry bars on right side
  for (let i = 0; i < 6; i++) {
    const bh = st === 'WORKING'
      ? 24 + Math.abs(Math.sin(tick * 2.6 + i * 0.9)) * 66
      : 18 + ((i * 19 + 17) % 44);
    ctx.fillStyle = i % 2 === 0 ? accent : '#818cf8';
    ctx.fillRect(w - 150 + i * 21, 134 - bh, 13, bh);
  }

  // Footer status line
  ctx.fillStyle = 'rgba(255,255,255,0.08)';
  ctx.fillRect(16, 152, w - 32, 54);
  ctx.fillStyle = '#dbeafe';
  ctx.font = '500 14px system-ui, sans-serif';
  const summary = (agent.last_summary || agent.speech_idle || '').slice(0, 62);
  ctx.fillText(summary, 26, 184);

  map.needsUpdate = true;
}

export function drawCentralHoloBoard(display, rev, workflow, tick = 0, theme = 'dark') {
  const { ctx, map } = display;
  const w = ctx.canvas.width;
  const h = ctx.canvas.height;
  const isLight = theme === 'light';

  const bg = ctx.createLinearGradient(0, 0, w, h);
  if (isLight) {
    bg.addColorStop(0, 'rgba(255, 255, 255, 0.96)');
    bg.addColorStop(1, 'rgba(235, 245, 255, 0.96)');
  } else {
    bg.addColorStop(0, 'rgba(13, 21, 60, 0.96)');
    bg.addColorStop(1, 'rgba(31, 24, 82, 0.96)');
  }
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, w, h);

  ctx.strokeStyle = isLight ? 'rgba(2, 132, 199, 0.55)' : 'rgba(56, 189, 248, 0.65)';
  ctx.lineWidth = 4;
  ctx.strokeRect(4, 4, w - 8, h - 8);

  // Header
  ctx.fillStyle = isLight ? '#0369a1' : '#7dd3fc';
  ctx.font = '800 22px system-ui, sans-serif';
  ctx.fillText('∞  REVENUE_OS · $5,000 MONTHLY COMMAND', 26, 38);

  const pct = rev ? Number(rev.target_pct || 0) : 0;
  const cash = rev ? Number(rev.cash_collected_usd || 0) : 0;
  const pipe = rev ? Number(rev.weighted_pipeline_usd || 0) : 0;

  // Progress Ring (Left)
  const cx = 128, cy = 152, r = 68;
  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, Math.PI * 2);
  ctx.strokeStyle = isLight ? 'rgba(2, 132, 199, 0.16)' : 'rgba(125, 211, 252, 0.18)';
  ctx.lineWidth = 16;
  ctx.stroke();

  const endAng = -Math.PI / 2 + (Math.max(4, pct) / 100) * Math.PI * 2;
  ctx.beginPath();
  ctx.arc(cx, cy, r, -Math.PI / 2, endAng);
  ctx.strokeStyle = isLight ? '#0d9488' : '#2dd4bf';
  ctx.lineWidth = 16;
  ctx.lineCap = 'round';
  ctx.stroke();

  ctx.fillStyle = isLight ? '#0f172a' : '#ffffff';
  ctx.font = '800 32px system-ui, sans-serif';
  ctx.textAlign = 'center';
  ctx.fillText(`${Math.round(pct)}%`, cx, cy + 6);
  ctx.fillStyle = isLight ? '#0284c7' : '#7dd3fc';
  ctx.font = '700 13px system-ui, sans-serif';
  ctx.fillText('TARGET', cx, cy + 28);
  ctx.textAlign = 'left';

  // Center Cash & Pipeline Readout
  ctx.fillStyle = isLight ? '#059669' : '#10b981';
  ctx.font = '800 38px system-ui, sans-serif';
  ctx.fillText(`$${cash.toLocaleString()} / $5,000`, 230, 108);

  ctx.fillStyle = isLight ? '#b45309' : '#fcd34d';
  ctx.font = '700 20px system-ui, sans-serif';
  ctx.fillText(`Weighted Pipeline: $${Math.round(pipe).toLocaleString()}`, 230, 142);

  ctx.fillStyle = isLight ? '#334155' : '#cbd5e1';
  ctx.font = '600 16px system-ui, sans-serif';
  const leads = rev ? rev.leads_total : 8;
  const drafts = rev ? rev.drafts_pending : 0;
  const sends = rev ? `${rev.daily_sends_used}/${rev.daily_sends_cap}` : '0/15';
  ctx.fillText(`Leads: ${leads}   ·   Pending Drafts: ${drafts}   ·   Daily Cap: ${sends}`, 230, 178);

  // Live animated wave bars at bottom right
  for (let i = 0; i < 12; i++) {
    const bh = 14 + Math.abs(Math.sin(tick * 2.1 + i * 0.55)) * 42;
    ctx.fillStyle = i % 3 === 0 ? '#0ea5e9' : i % 3 === 1 ? '#6366f1' : '#14b8a6';
    ctx.fillRect(230 + i * 28, 250 - bh, 18, bh);
  }

  ctx.fillStyle = isLight ? '#0369a1' : '#93c5fd';
  ctx.font = '600 14px system-ui, sans-serif';
  const wfLabel = workflow ? `Active Campaign: ${workflow.name} (${workflow.state.toUpperCase()})` : 'All 9 AI Specialists Online · 100% Automated Local Office';
  ctx.fillText(wfLabel, 26, 266);

  map.needsUpdate = true;
}

export function buildFuturisticOffice(scene) {
  const room = addGroup(scene);

  // 1. Reflective futuristic floor (supports instant Dark/Light theme swap)
  const floorTexDark = makeFloorTexture('dark');
  const floorTexLight = makeFloorTexture('light');
  const floorMat = new THREE.MeshPhysicalMaterial({
    map: floorTexDark,
    roughness: 0.24,
    metalness: 0.22,
    clearcoat: 0.55,
    clearcoatRoughness: 0.22,
  });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(34, 28), floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  room.add(floor);

  // 2. Back panoramic glass wall + twilight/daylight skyline backdrop
  const skyTexDark = makeSkylineTexture('dark');
  const skyTexLight = makeSkylineTexture('light');
  const skylineMat = new THREE.MeshBasicMaterial({ map: skyTexDark });
  const skyline = new THREE.Mesh(new THREE.PlaneGeometry(34, 11.5), skylineMat);
  skyline.position.set(0, 5.4, -12.6);
  room.add(skyline);

  const frameMat = new THREE.MeshStandardMaterial({ color: 0x1e244d, roughness: 0.35, metalness: 0.65 });
  const glassMat = new THREE.MeshPhysicalMaterial({
    color: 0x93c5fd,
    roughness: 0.08,
    metalness: 0.1,
    transmission: 0.72,
    transparent: true,
    opacity: 0.28,
  });
  // Architectural mullions across panoramic skyline
  addBox(room, frameMat, 0, 0.35, -10.8, 32, 0.7, 0.4, false, true);
  addBox(room, frameMat, 0, 8.6, -10.8, 32, 0.6, 0.5, false, false);
  for (let x = -14; x <= 14; x += 4.65) {
    addBox(room, frameMat, x, 4.5, -10.8, 0.28, 8.4, 0.38, false, false);
  }
  const glassWall = new THREE.Mesh(new THREE.PlaneGeometry(31, 8.2), glassMat);
  glassWall.position.set(0, 4.5, -10.75);
  room.add(glassWall);

  // Side accent walls with glowing neon cove strips
  const sideWallMat = new THREE.MeshStandardMaterial({ color: 0x181c44, roughness: 0.65, metalness: 0.2 });
  const neonCyanMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8 });
  const neonVioletMat = new THREE.MeshBasicMaterial({ color: 0xa855f7 });

  addBox(room, sideWallMat, -15.5, 4.4, -1, 0.5, 8.8, 22, false, true);
  addBox(room, sideWallMat, 15.5, 4.4, -1, 0.5, 8.8, 22, false, true);
  addBox(room, neonCyanMat, -15.15, 3.2, -1, 0.08, 0.08, 19, false, false);
  addBox(room, neonVioletMat, 15.15, 3.2, -1, 0.08, 0.08, 19, false, false);

  // Floating overhead glowing ceiling light rings
  const ringMat = new THREE.MeshBasicMaterial({ color: 0xbae6fd });
  const ceilingRing1 = new THREE.Mesh(new THREE.TorusGeometry(4.2, 0.075, 12, 64), ringMat);
  ceilingRing1.rotation.x = Math.PI / 2;
  ceilingRing1.position.set(0, 7.6, 0);
  room.add(ceilingRing1);

  const ceilingRing2 = new THREE.Mesh(new THREE.TorusGeometry(7.2, 0.055, 12, 72), neonVioletMat);
  ceilingRing2.rotation.x = Math.PI / 2;
  ceilingRing2.position.set(0, 8.1, -0.8);
  room.add(ceilingRing2);

  // Architectural lush plants framing the office
  [[-12.2, -8.5], [12.2, -8.5], [-12.5, 6.2], [12.5, 6.2]].forEach(([px, pz]) => addPlant(room, px, pz));

  // 3. Central Raised Circular Holographic Command Podium (Orchestrator Nova)
  const podium = addGroup(room, 0, 0, 0);
  const podiumBaseMat = new THREE.MeshStandardMaterial({ color: 0x262562, roughness: 0.28, metalness: 0.55 });
  const podiumTopMat = new THREE.MeshStandardMaterial({ color: 0x383685, roughness: 0.22, metalness: 0.45 });
  addCyl(podium, podiumBaseMat, 0, 0.16, 0, 2.55, 2.75, 0.32, 48);
  addCyl(podium, podiumTopMat, 0, 0.36, 0, 2.25, 2.38, 0.12, 48);

  const holoRingMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.85 });
  const holoRingInner = new THREE.Mesh(new THREE.TorusGeometry(2.38, 0.045, 12, 64), holoRingMat);
  holoRingInner.rotation.x = Math.PI / 2;
  holoRingInner.position.y = 0.43;
  podium.add(holoRingInner);

  const holoRingOuter = new THREE.Mesh(new THREE.TorusGeometry(2.86, 0.03, 12, 64), new THREE.MeshBasicMaterial({ color: 0xa855f7, transparent: true, opacity: 0.65 }));
  holoRingOuter.rotation.x = Math.PI / 2;
  holoRingOuter.position.y = 0.12;
  podium.add(holoRingOuter);

  // Curved Executive Command Desk on podium
  const deskMat = new THREE.MeshStandardMaterial({ color: 0xede9fe, roughness: 0.25, metalness: 0.18 });
  const trimMat = new THREE.MeshStandardMaterial({ color: 0x4338ca, roughness: 0.35, metalness: 0.6 });
  addBox(podium, deskMat, 0, 1.14, 0.68, 1.95, 0.09, 0.85);
  addBox(podium, trimMat, 0, 0.78, 0.74, 1.72, 0.66, 0.62);
  addBox(podium, neonCyanMat, 0, 1.11, 1.11, 1.88, 0.03, 0.03, false, false);

  // Sleek silver laptop on Orchestrator desk
  const laptopMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.28, metalness: 0.78 });
  addBox(podium, laptopMat, 0, 1.20, 0.56, 0.44, 0.025, 0.30);
  const lid = addBox(podium, laptopMat, 0, 1.33, 0.69, 0.44, 0.28, 0.02);
  lid.rotation.x = -0.22;

  // Giant Floating 3D Holographic Analytics Board behind/above Orchestrator (unobstructed!)
  const centralDisplay = createMonitorCanvas(640, 290);
  const centralScreenMat = new THREE.MeshBasicMaterial({ map: centralDisplay.map, transparent: true, opacity: 0.94, side: THREE.DoubleSide });
  const centralBoard = new THREE.Mesh(new THREE.PlaneGeometry(5.6, 2.52), centralScreenMat);
  centralBoard.position.set(0, 4.15, -2.25);
  podium.add(centralBoard);

  // Subtle holographic support frame around central board
  const boardGlow = new THREE.Mesh(
    new THREE.RingGeometry(0.1, 0.14, 4),
    new THREE.MeshBasicMaterial({ color: 0x38bdf8 })
  );
  boardGlow.visible = false;
  podium.add(boardGlow);

  return {
    room,
    podium,
    holoRingInner,
    holoRingOuter,
    ceilingRing1,
    centralDisplay,
    centralBoard,
    themeRefs: {
      floorMat,
      floorTexDark,
      floorTexLight,
      skylineMat,
      skyTexDark,
      skyTexLight,
      sideWallMat,
      frameMat,
      podiumBaseMat,
      podiumTopMat,
    },
  };
}

export function applyOffice3DTheme(env, lights, scene, renderer, theme) {
  const isLight = theme === 'light';
  const r = env.themeRefs;
  scene.background = new THREE.Color(isLight ? 0xe6effa : 0x0c0e26);
  scene.fog = new THREE.FogExp2(isLight ? 0xe2ecf8 : 0x101334, isLight ? 0.011 : 0.020);
  renderer.toneMappingExposure = isLight ? 1.06 : 1.12;

  r.floorMat.map = isLight ? r.floorTexLight : r.floorTexDark;
  r.floorMat.needsUpdate = true;
  r.skylineMat.map = isLight ? r.skyTexLight : r.skyTexDark;
  r.skylineMat.needsUpdate = true;

  r.sideWallMat.color.setHex(isLight ? 0xeaf1fa : 0x181c44);
  r.frameMat.color.setHex(isLight ? 0xcbd5e1 : 0x1e244d);
  r.podiumBaseMat.color.setHex(isLight ? 0xdbeafe : 0x262562);
  r.podiumTopMat.color.setHex(isLight ? 0xf8fafc : 0x383685);

  if (lights.hemi) {
    lights.hemi.color.setHex(isLight ? 0xffffff : 0xdbeafe);
    lights.hemi.groundColor.setHex(isLight ? 0xcbd5e1 : 0x312561);
    lights.hemi.intensity = isLight ? 1.8 : 1.4;
  }
  lights.key.intensity = isLight ? 2.1 : 1.85;
  if (lights.rim) lights.rim.color.setHex(isLight ? 0x93c5fd : 0xf472b6);
}

export function buildWorkstationPod(parent, agent, x, z, yaw) {
  const pod = addGroup(parent, x, 0, z);
  pod.rotation.y = yaw;
  pod.userData.agentId = agent.id;

  const accentColor = new THREE.Color(agent.color || '#38bdf8');
  const floorHalo = new THREE.Mesh(
    new THREE.RingGeometry(1.18, 1.34, 40),
    new THREE.MeshBasicMaterial({ color: accentColor, transparent: true, opacity: 0.42, side: THREE.DoubleSide })
  );
  floorHalo.rotation.x = -Math.PI / 2;
  floorHalo.position.y = 0.02;
  pod.add(floorHalo);

  // Sleek curved-edge studio desk
  const deskTopMat = new THREE.MeshStandardMaterial({ color: 0xe9e7ff, roughness: 0.26, metalness: 0.15 });
  const deskBodyMat = new THREE.MeshStandardMaterial({ color: 0x2a2966, roughness: 0.38, metalness: 0.48 });
  const accentMat = new THREE.MeshBasicMaterial({ color: accentColor });

  addBox(pod, deskTopMat, 0, 0.78, 0.56, 1.72, 0.08, 0.82);
  addBox(pod, deskBodyMat, -0.72, 0.39, 0.56, 0.14, 0.76, 0.68);
  addBox(pod, deskBodyMat, 0.72, 0.39, 0.56, 0.14, 0.76, 0.68);
  addBox(pod, deskBodyMat, 0, 0.44, 0.88, 1.48, 0.64, 0.08);
  addBox(pod, accentMat, 0, 0.75, 0.98, 1.66, 0.03, 0.03, false, false);

  // Glowing keyboard & mouse
  const kbMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.4, metalness: 0.6 });
  addBox(pod, kbMat, -0.04, 0.835, 0.36, 0.46, 0.02, 0.16, false);
  const keyGlow = addBox(pod, new THREE.MeshBasicMaterial({ color: accentColor, transparent: true, opacity: 0.55 }), -0.04, 0.847, 0.36, 0.42, 0.004, 0.12, false, false);
  addSphere(pod, kbMat, 0.30, 0.835, 0.36, 0.045, 0.02, 0.065, 10, false);

  // Coffee mug on desk corner for lived-in realism
  const mugMat = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.25 });
  addCyl(pod, mugMat, -0.62, 0.88, 0.38, 0.05, 0.046, 0.11, 14, false);

  // Sleek angled floating holographic monitor offset to desk side so full character torso/hands stay visible!
  const display = createMonitorCanvas(384, 224);
  const monGroup = addGroup(pod, 0.72, 1.24, 0.52);
  monGroup.rotation.y = -0.42;
  const bezelMat = new THREE.MeshStandardMaterial({ color: 0x141b3d, roughness: 0.3, metalness: 0.75 });
  addCyl(monGroup, bezelMat, 0, -0.34, 0.02, 0.032, 0.048, 0.30, 12, false);
  addBox(monGroup, bezelMat, 0, 0, 0.02, 1.12, 0.66, 0.04);
  const screenMesh = new THREE.Mesh(
    new THREE.PlaneGeometry(1.06, 0.60),
    new THREE.MeshBasicMaterial({ map: display.map })
  );
  screenMesh.position.set(0, 0, -0.005);
  screenMesh.rotation.y = Math.PI;
  monGroup.add(screenMesh);

  // Outward holographic display facing viewer cleanly
  const outerScreen = new THREE.Mesh(
    new THREE.PlaneGeometry(1.06, 0.60),
    new THREE.MeshBasicMaterial({ map: display.map, transparent: true, opacity: 0.94 })
  );
  outerScreen.position.set(0, 0.02, 0.055);
  monGroup.add(outerScreen);

  // Slim front desk laptop right under character's typing hands
  const lapMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, roughness: 0.28, metalness: 0.75 });
  addBox(pod, lapMat, -0.08, 0.835, 0.38, 0.40, 0.02, 0.26, false);
  const lapLid = addBox(pod, lapMat, -0.08, 0.94, 0.50, 0.40, 0.22, 0.016, false);
  lapLid.rotation.x = -0.26;

  // Ergonomic rolling office chair (animates sliding back when agent stands to walk!)
  const chair = addGroup(pod, 0, 0, -0.22);
  const chairFabric = new THREE.MeshStandardMaterial({ color: 0x262e58, roughness: 0.72, metalness: 0.1 });
  const chromeMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.25, metalness: 0.85 });
  addCyl(chair, chromeMat, 0, 0.22, 0, 0.04, 0.04, 0.40, 12);
  addCyl(chair, chromeMat, 0, 0.04, 0, 0.32, 0.32, 0.04, 10, false);
  addBox(chair, chairFabric, 0, 0.46, 0.02, 0.50, 0.08, 0.48);
  const backRest = addBox(chair, chairFabric, 0, 0.80, -0.22, 0.48, 0.58, 0.08);
  backRest.rotation.x = -0.08;

  return {
    pod,
    chair,
    display,
    floorHalo,
    keyGlow,
    seatWorldPos: new THREE.Vector3(x, 0, z),
    yaw,
  };
}
