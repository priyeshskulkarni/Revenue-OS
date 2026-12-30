import * as THREE from './vendor/three.module.min.js';
import {
  applyOffice3DTheme,
  buildFuturisticOffice,
  buildWorkstationPod,
  createStudioLighting,
  drawAgentMonitor,
  drawCentralHoloBoard,
} from './office3d_env.js';
import { createHumanActor, createRobotActor, startWalkVisit, stepActor } from './office3d_actors.js';

const POD_LAYOUT = {
  orchestrator: { x: 0,     z: -0.05, yaw: 0,      podium: true },
  analytics:    { x: 2.35,  z: 1.55,  yaw: -0.55,  robot: true },
  scout:        { x: -6.4,  z: -4.2,  yaw: 0.65 },
  auditor:      { x: -7.4,  z: -0.6,  yaw: 1.15 },
  bounty:       { x: -6.2,  z: 3.4,   yaw: 1.85 },
  contacts:     { x: -2.8,  z: 5.5,   yaw: 2.65 },
  drafter:      { x: 6.4,   z: -4.2,  yaw: -0.65 },
  email:        { x: 7.4,   z: -0.6,  yaw: -1.15 },
  scheduler:    { x: 6.2,   z: 3.4,   yaw: -1.85 },
};

const METRIC_MAP = {
  orchestrator: rev => [rev ? `${Math.round(rev.target_pct)}%` : '0%', 'Monthly Goal'],
  scout:        rev => [rev ? rev.leads_total : 8, 'Companies Found'],
  auditor:      rev => [rev ? rev.leads_audited : 5, 'Code Checked'],
  bounty:       rev => [rev ? rev.bounties_open : 6, 'Open Bounties'],
  contacts:     rev => [rev ? rev.leads_sent : 8, 'Contacts Ready'],
  drafter:      rev => [rev ? rev.drafts_pending : 0, 'Emails to Review'],
  email:        rev => [rev ? `${rev.daily_sends_used}/${rev.daily_sends_cap}` : '0/15', 'Sent Today'],
  scheduler:    rev => [rev ? rev.tasks_pending : 5, 'Follow-Ups'],
  analytics:    rev => [rev ? `$${Math.round(rev.weighted_pipeline_usd)}` : '$0', 'In Progress'],
};

const CAMERA_PRESETS = {
  overview: { yaw: 0.0,  pitch: 0.50, dist: 16.5, target: [0, 1.35, 0.4] },
  podium:   { yaw: 0.16, pitch: 0.30, dist: 6.6,  target: [0, 1.85, -0.3] },
  floor:    { yaw: 0.0,  pitch: 1.24, dist: 18.5, target: [0, 0.2, 0.5] },
};

function init3DOffice() {
  const stage = document.getElementById('office3dStage');
  const canvas = document.getElementById('office3dCanvas');
  const labelLayer = document.getElementById('office3dLabels');
  if (!stage || !canvas) return;

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false, powerPreference: 'high-performance' });
  } catch (err) {
    stage.innerHTML = '<div style="padding:36px;text-align:center;color:#98a6d4">3D view requires WebGL. All tools below still work normally.</div>';
    return;
  }

  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.12;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0c0e26);
  scene.fog = new THREE.FogExp2(0x101334, 0.020);

  // Glossy sci-fi studio reflections for rounded Cyber-Bots
  try {
    const pmrem = new THREE.PMREMGenerator(renderer);
    const envScene = new THREE.Scene();
    envScene.background = new THREE.Color(0x161b42);
    const p1 = new THREE.Mesh(new THREE.PlaneGeometry(14, 6), new THREE.MeshBasicMaterial({ color: 0x7dd3fc, side: THREE.DoubleSide }));
    p1.position.set(0, 8, 6); p1.rotation.x = Math.PI / 2.4; envScene.add(p1);
    const p2 = new THREE.Mesh(new THREE.PlaneGeometry(12, 5), new THREE.MeshBasicMaterial({ color: 0xfde68a, side: THREE.DoubleSide }));
    p2.position.set(9, 5, 5); p2.rotation.y = -Math.PI / 2.5; envScene.add(p2);
    const p3 = new THREE.Mesh(new THREE.PlaneGeometry(12, 5), new THREE.MeshBasicMaterial({ color: 0xc084fc, side: THREE.DoubleSide }));
    p3.position.set(-9, 5, 5); p3.rotation.y = Math.PI / 2.5; envScene.add(p3);
    scene.environment = pmrem.fromScene(envScene, 0.04).texture;
    pmrem.dispose();
  } catch (_) {}

  const camera = new THREE.PerspectiveCamera(42, 16 / 9, 0.2, 95);
  const lights = createStudioLighting(scene);
  const env = buildFuturisticOffice(scene);

  const pods = new Map();
  const actors = new Map();
  const labelEls = new Map();
  const conduitLines = new Map();
  const prevStates = new Map();

  let latestState = null;
  let selectedAgentId = 'orchestrator';
  let activeTheme = document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
  applyOffice3DTheme(env, lights, scene, renderer, activeTheme);

  window.addEventListener('revenue-theme-changed', e => {
    activeTheme = e.detail === 'light' ? 'light' : 'dark';
    applyOffice3DTheme(env, lights, scene, renderer, activeTheme);
    updateLiveTextures(performance.now() * 0.001);
  });

  const camState = {
    yaw: 0.0, pitch: 0.50, dist: 16.5,
    targetYaw: 0.0, targetPitch: 0.50, targetDist: 16.5,
    lookAt: new THREE.Vector3(0, 1.35, 0.4),
    targetLookAt: new THREE.Vector3(0, 1.35, 0.4),
  };

  function setupAgents(agents) {
    if (actors.size > 0) return;

    agents.forEach((ag, index) => {
      const cfg = POD_LAYOUT[ag.id] || { x: 0, z: 0, yaw: 0 };
      if (cfg.podium) {
        const actor = createHumanActor(env.podium, ag.id, index);
        actor.baseY = 0.42;
        actor.root.position.set(0, 0.42, -0.05);
        actors.set(ag.id, { actor, chair: null, worldPos: new THREE.Vector3(0, 0.42, 0), isPodium: true });
      } else if (cfg.robot) {
        const podGroup = new THREE.Group();
        podGroup.position.set(cfg.x, 0, cfg.z);
        podGroup.rotation.y = cfg.yaw;
        scene.add(podGroup);
        const actor = createRobotActor(podGroup, ag.id);
        actors.set(ag.id, { actor, chair: null, worldPos: new THREE.Vector3(cfg.x, 0, cfg.z), isRobot: true });
      } else {
        const built = buildWorkstationPod(scene, ag, cfg.x, cfg.z, cfg.yaw);
        const actor = createHumanActor(built.pod, ag.id, index);
        actors.set(ag.id, { actor, chair: built.chair, worldPos: built.seatWorldPos, yaw: cfg.yaw });
        pods.set(ag.id, built);
      }

      const pin = document.createElement('button');
      pin.type = 'button';
      pin.className = 'pin-3d';
      pin.dataset.agentPin = ag.id;
      pin.innerHTML = `
        <span class="pin-bubble" hidden></span>
        <span class="pin-tag">
          <img src="${ag.avatar}" alt="" />
          <span><b>${ag.name}</b><small>${ag.title}</small></span>
          <i class="pin-dot"></i>
        </span>
      `;
      pin.addEventListener('click', () => {
        selectedAgentId = ag.id;
        window.dispatchEvent(new CustomEvent('office3d-select', { detail: ag.id }));
        focusAgentCamera(ag.id);
      });
      labelLayer.appendChild(pin);
      labelEls.set(ag.id, pin);
    });

    // Real-time data conduits (ONLY illuminate & emit orbs when an agent is genuinely running!)
    (latestState?.dag_edges || []).forEach((e, idx) => {
      const aPos = actors.get(e.from)?.worldPos;
      const bPos = actors.get(e.to)?.worldPos;
      if (!aPos || !bPos) return;
      const p1 = new THREE.Vector3(aPos.x, 0.14, aPos.z);
      const p3 = new THREE.Vector3(bPos.x, 0.14, bPos.z);
      const mid = p1.clone().lerp(p3, 0.5);
      mid.y = 0.55 + (idx % 3) * 0.20;
      const curve = new THREE.CatmullRomCurve3([p1, mid, p3]);
      const tubeMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.14 });
      const tube = new THREE.Mesh(new THREE.TubeGeometry(curve, 24, 0.028, 8, false), tubeMat);
      scene.add(tube);

      const orb = new THREE.Mesh(
        new THREE.SphereGeometry(0.10, 14, 14),
        new THREE.MeshBasicMaterial({ color: 0x7dd3fc })
      );
      orb.visible = false;
      scene.add(orb);
      conduitLines.set(`${e.from}->${e.to}`, { tubeMat, curve, orb, from: e.from, to: e.to, offset: idx * 0.19 });
    });
  }

  function applyPreset(name) {
    const p = CAMERA_PRESETS[name];
    if (!p) return;
    camState.targetYaw = p.yaw;
    camState.targetPitch = p.pitch;
    camState.targetDist = p.dist;
    camState.targetLookAt.set(...p.target);
    document.querySelectorAll('[data-cam-preset]').forEach(b => {
      b.setAttribute('aria-pressed', String(b.dataset.camPreset === name));
    });
  }

  function focusAgentCamera(agentId) {
    const entry = actors.get(agentId);
    if (!entry) return;
    const pos = entry.worldPos;
    camState.targetLookAt.set(pos.x, entry.isPodium ? 1.65 : 1.15, pos.z);
    camState.targetDist = entry.isPodium ? 6.2 : 5.4;
    camState.targetPitch = 0.34;
    camState.targetYaw = Math.atan2(pos.x, pos.z + 5.5) * 0.65;
  }

  // Smooth drag-to-orbit & scroll-to-zoom
  let dragging = false;
  let lastX = 0, lastY = 0;
  let downPos = { x: 0, y: 0 };
  canvas.addEventListener('pointerdown', e => {
    dragging = true;
    lastX = e.clientX; lastY = e.clientY;
    downPos = { x: e.clientX, y: e.clientY };
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener('pointermove', e => {
    if (!dragging) return;
    camState.targetYaw -= (e.clientX - lastX) * 0.0065;
    camState.targetPitch = THREE.MathUtils.clamp(camState.targetPitch + (e.clientY - lastY) * 0.0055, 0.16, 1.38);
    lastX = e.clientX; lastY = e.clientY;
  });
  canvas.addEventListener('pointerup', () => { dragging = false; });
  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    camState.targetDist = THREE.MathUtils.clamp(camState.targetDist + e.deltaY * 0.012, 4.5, 24);
  }, { passive: false });

  // Raycast click picking on any 3D Cyber-Bot
  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  canvas.addEventListener('click', e => {
    if (Math.hypot(e.clientX - downPos.x, e.clientY - downPos.y) > 6) return;
    const rect = canvas.getBoundingClientRect();
    pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
    raycaster.setFromCamera(pointer, camera);
    const hits = raycaster.intersectObjects(scene.children, true);
    for (const h of hits) {
      let obj = h.object;
      while (obj) {
        if (obj.userData && obj.userData.agentId) {
          selectedAgentId = obj.userData.agentId;
          window.dispatchEvent(new CustomEvent('office3d-select', { detail: selectedAgentId }));
          focusAgentCamera(selectedAgentId);
          return;
        }
        obj = obj.parent;
      }
    }
  });

  function resize() {
    const rect = stage.querySelector('.office3d-viewport').getBoundingClientRect();
    const w = Math.max(320, Math.floor(rect.width));
    const h = Math.max(300, Math.floor(rect.height));
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    renderer.setPixelRatio(dpr);
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  window.addEventListener('resize', resize);
  document.addEventListener('fullscreenchange', () => setTimeout(resize, 120));

  document.querySelectorAll('[data-cam-preset]').forEach(btn => {
    btn.addEventListener('click', () => applyPreset(btn.dataset.camPreset));
  });

  const fsBtn = document.getElementById('office3dFullscreen');
  if (fsBtn) {
    fsBtn.addEventListener('click', async () => {
      if (!document.fullscreenElement) await stage.requestFullscreen?.().catch(() => {});
      else await document.exitFullscreen?.().catch(() => {});
    });
  }

  // Real-Time State Synchronization (Triggers visual hover-report ONLY on real completion!)
  window.addEventListener('revenue-state-updated', e => {
    latestState = e.detail;
    if (latestState && latestState.agents) {
      setupAgents(latestState.agents);
      latestState.agents.forEach(ag => {
        const prev = prevStates.get(ag.id);
        if (prev === 'working' && ag.state === 'completed') {
          const entry = actors.get(ag.id);
          if (entry && !entry.isPodium && !entry.isRobot && !entry.actor.patrol) {
            // Real-time visual confirmation: bot glides briefly forward to sync finished report with Nova!
            startWalkVisit(entry.actor, new THREE.Vector3(0.25, 0, -1.5), 6.0);
          }
        }
        prevStates.set(ag.id, ag.state);
      });
      updateLiveTextures(performance.now() * 0.001);
    }
  });

  window.addEventListener('revenue-agent-selected', e => {
    selectedAgentId = e.detail;
  });

  let lastTexUpdate = 0;
  function updateLiveTextures(t) {
    if (!latestState) return;
    drawCentralHoloBoard(env.centralDisplay, latestState.revenue, latestState.workflow, t, activeTheme);
    latestState.agents.forEach(ag => {
      const pod = pods.get(ag.id);
      if (pod) {
        const [val, lbl] = (METRIC_MAP[ag.id] || (() => ['—', ag.title]))(latestState.revenue);
        drawAgentMonitor(pod.display, ag, val, lbl, t);
      }
    });
  }

  // 100% REAL-TIME 60 FPS RENDER LOOP (No fake previews — bots reflect real backend work ONLY!)
  let prevTime = performance.now() * 0.001;
  const projVec = new THREE.Vector3();

  function animate() {
    requestAnimationFrame(animate);
    const now = performance.now() * 0.001;
    const dt = Math.min(0.05, Math.max(0.001, now - prevTime));
    prevTime = now;

    camState.yaw = THREE.MathUtils.lerp(camState.yaw, camState.targetYaw, 0.09);
    camState.pitch = THREE.MathUtils.lerp(camState.pitch, camState.targetPitch, 0.09);
    camState.dist = THREE.MathUtils.lerp(camState.dist, camState.targetDist, 0.09);
    camState.lookAt.lerp(camState.targetLookAt, 0.09);

    const horiz = Math.cos(camState.pitch) * camState.dist;
    camera.position.set(
      camState.lookAt.x + Math.sin(camState.yaw) * horiz,
      camState.lookAt.y + Math.sin(camState.pitch) * camState.dist,
      camState.lookAt.z + Math.cos(camState.yaw) * horiz
    );
    camera.lookAt(camState.lookAt);

    const agentsById = latestState ? Object.fromEntries(latestState.agents.map(a => [a.id, a])) : {};
    const anyWorking = latestState ? latestState.agents.some(a => a.state === 'working') : false;

    // Gentle real-time ambient rings (speed up ONLY when bots are actively executing!)
    env.holoRingInner.rotation.z = now * (anyWorking ? 0.9 : 0.22);
    env.holoRingOuter.rotation.z = -now * (anyWorking ? 0.6 : 0.14);
    env.ceilingRing1.rotation.z = now * 0.08;
    env.centralBoard.position.y = 4.15 + Math.sin(now * 1.1) * 0.04;
    lights.podiumGlow.intensity = anyWorking ? 2.8 + Math.sin(now * 4.5) * 0.45 : 2.1;

    const rect = canvas.getBoundingClientRect();
    actors.forEach((entry, aid) => {
      const ag = agentsById[aid];
      // STRICT REAL-TIME STATE MAPPING:
      // idle / completed / blocked / failed -> calm peaceful hover ('idle')
      // working -> real robotic execution mode ('scanning' | 'sync' | 'compute')
      let act = 'idle';
      if (ag?.state === 'working') {
        if (aid === 'scout' || aid === 'auditor' || aid === 'bounty') act = 'scanning';
        else if (aid === 'orchestrator' || aid === 'email' || aid === 'contacts') act = 'sync';
        else act = 'compute';
      }
      stepActor(entry.actor, now, dt, act, entry.chair);

      const pod = pods.get(aid);
      if (pod) {
        const isW = ag?.state === 'working';
        const isDone = ag?.state === 'completed';
        const isAttn = ag?.state === 'blocked' || ag?.state === 'failed';
        pod.floorHalo.material.opacity = isW ? 0.65 + Math.sin(now * 6) * 0.25 : (aid === selectedAgentId ? 0.65 : 0.28);
        pod.keyGlow.material.opacity = isW ? 0.45 + Math.abs(Math.sin(now * 10 + entry.actor.offset)) * 0.5 : (isDone ? 0.28 : isAttn ? 0.12 : 0.16);
      }

      const pin = labelEls.get(aid);
      if (pin && rect.width > 0) {
        projVec.copy(entry.worldPos);
        projVec.y += entry.isPodium ? 1.85 : 1.95;
        projVec.project(camera);
        if (projVec.z < 1) {
          const sx = (projVec.x * 0.5 + 0.5) * rect.width;
          const sy = (-projVec.y * 0.5 + 0.5) * rect.height;
          pin.style.transform = `translate(${sx}px, ${sy}px) translate(-50%, -100%)`;
          pin.hidden = false;
          pin.classList.toggle('selected', aid === selectedAgentId);
          pin.dataset.state = ag?.state || 'idle';
          const bubble = pin.querySelector('.pin-bubble');
          if (ag?.state === 'working') {
            bubble.textContent = ag.active_task || ag.speech_work;
            bubble.hidden = false;
          } else if (entry.actor.patrol) {
            bubble.textContent = 'Synced completed report';
            bubble.hidden = false;
          } else {
            bubble.hidden = true;
          }
        } else {
          pin.hidden = true;
        }
      }
    });

    // Real-time data conduits: orbs ONLY fly when an edge connects an actually WORKING bot!
    const activeEdgeSet = new Set((latestState?.active_edges || []).map(e => `${e.from}->${e.to}`));
    conduitLines.forEach((c, key) => {
      const isLive = activeEdgeSet.has(key) || agentsById[c.from]?.state === 'working' || agentsById[c.to]?.state === 'working';
      c.tubeMat.opacity = isLive ? 0.82 : 0.12;
      c.orb.visible = isLive;
      if (isLive) {
        const u = (now * 0.72 + c.offset) % 1;
        c.orb.position.copy(c.curve.getPointAt(u));
      }
    });

    // Refresh live CanvasTexture screens ONLY when actively working or every 1.2s
    if (now - lastTexUpdate > (anyWorking ? 0.25 : 1.2)) {
      updateLiveTextures(now);
      lastTexUpdate = now;
    }

    renderer.render(scene, camera);
  }

  resize();
  animate();
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init3DOffice);
} else {
  init3DOffice();
}
