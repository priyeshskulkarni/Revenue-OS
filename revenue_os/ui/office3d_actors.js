import * as THREE from './vendor/three.module.min.js';
import { addCyl, addGroup, addSphere } from './office3d_env.js';

const mix = THREE.MathUtils.lerp;

// 9 Cute, Glossy, Smooth, Rounded Futuristic Cyber-Bots (Pixar Astro-Bot / EVE / Chibi-Transformers Fusion!)
// ZERO boxy bricks! Smooth high-segment domes, curved glass visors, big expressive glowing LED eyes,
// sleek rounded aero-wings / mini-ears / antennae, floating magnetic pod-hands & glowing anti-gravity hover rings!
export const CUTE_BOT_STYLES = {
  orchestrator: {
    // Nova — Chibi Prime Commander (glossy royal blue + pearl white + crimson crest, cute mini chrome stacks, glowing cyan LED eyes)
    body: 0x2563eb, shell: 0xf8fafc, trim: 0xe11d48, accent: 0x38bdf8, chrome: 0xe2e8f0,
    style: 'prime', scale: 1.12,
  },
  scout: {
    // Radar — Cute Bee-Scout Bot (glossy sunshine cyber-yellow + white pearl, cute rounded door-wings & dual antennae)
    body: 0xfacc15, shell: 0xf8fafc, trim: 0x0ea5e9, accent: 0x22d3ee, chrome: 0xe2e8f0,
    style: 'bee', scale: 0.98,
  },
  auditor: {
    // Shield — Cute Emerald Guardian Bot (glossy emerald-mint + white dome, rounded shield pauldrons, emerald sensor eyes)
    body: 0x10b981, shell: 0xf0fdf4, trim: 0x065f46, accent: 0x34d399, chrome: 0xd1fae5,
    style: 'guardian', scale: 1.02,
  },
  bounty: {
    // Hunter — Cute Gold-Obsidian Striker Bot (glossy jet-black + champagne gold V-crest, cute glowing amber eyes)
    body: 0x1e2438, shell: 0xf8fafc, trim: 0xf59e0b, accent: 0xfbbf24, chrome: 0xfde68a,
    style: 'striker', scale: 1.0,
  },
  contacts: {
    // Pulse — Cute Violet Comms Bot (glossy lavender-violet + pearl silver, cute glowing ear-muff pods & bouncing antennae)
    body: 0x8b5cf6, shell: 0xf5f3ff, trim: 0x4c1d95, accent: 0xd8b4fe, chrome: 0xe2e8f0,
    style: 'comms', scale: 0.98,
  },
  drafter: {
    // Quill — Cute Aero-Jet Bot (glossy cobalt blue + snow pearl, smooth swept rounded mini jet-wings & sky eyes)
    body: 0x3b82f6, shell: 0xf8fafc, trim: 0x1d4ed8, accent: 0x7dd3fc, chrome: 0xe0f2fe,
    style: 'aero', scale: 0.98,
  },
  email: {
    // Mercury — Cute Valkyrie Mail Bot (glossy rose-magenta + pearl white, curved pink crest ears & warm rose eyes)
    body: 0xec4899, shell: 0xfdf2f8, trim: 0x9d174d, accent: 0xf9a8d4, chrome: 0xfce7f3,
    style: 'valkyrie', scale: 0.98,
  },
  scheduler: {
    // Chrono — Cute Tactician Bot (glossy warm amber + cream-white, cute glowing side ear-fins & golden chest core)
    body: 0xf59e0b, shell: 0xfffbeb, trim: 0x334155, accent: 0xfde047, chrome: 0xe2e8f0,
    style: 'chrono', scale: 1.0,
  },
  analytics: {
    // Oracle — Sleek Pearl-Titanium Sentinel Hover-Bot (glossy white + royal navy, teal halo + orbital holo ring)
    body: 0xf8fafc, shell: 0xe2e8f0, trim: 0x1e3a8a, accent: 0x2dd4bf, chrome: 0xcbd5e1,
    style: 'sentinel', scale: 1.05,
  },
};

function glossyShell(color, metalness = 0.28, roughness = 0.14) {
  return new THREE.MeshPhysicalMaterial({
    color,
    metalness,
    roughness,
    clearcoat: 1.0,
    clearcoatRoughness: 0.08,
  });
}

function chromeShell(color) {
  return new THREE.MeshPhysicalMaterial({
    color,
    metalness: 0.85,
    roughness: 0.14,
    clearcoat: 0.9,
  });
}

function visorGlass() {
  return new THREE.MeshPhysicalMaterial({
    color: 0x0b1026,
    metalness: 0.15,
    roughness: 0.06,
    clearcoat: 1.0,
    clearcoatRoughness: 0.04,
  });
}

function ledGlow(color) {
  return new THREE.MeshBasicMaterial({ color });
}

function addCuteCapsule(parent, mat, x, y, z, radius, length, seg = 16) {
  const m = new THREE.Mesh(new THREE.CapsuleGeometry(radius, length, 10, seg), mat);
  m.position.set(x, y, z);
  m.castShadow = true;
  m.receiveShadow = true;
  parent.add(m);
  return m;
}

function buildCuteBot(parent, agentId, index) {
  const st = CUTE_BOT_STYLES[agentId] || CUTE_BOT_STYLES.scout;
  const bodyM = glossyShell(st.body, 0.34, 0.16);
  const shellM = glossyShell(st.shell, 0.18, 0.12);
  const trimM = glossyShell(st.trim, 0.45, 0.22);
  const chromeM = chromeShell(st.chrome);
  const glassM = visorGlass();
  const glowM = ledGlow(st.accent);

  const root = addGroup(parent);
  root.userData.agentId = agentId;
  root.scale.setScalar(st.scale || 1.0);

  // Smooth Anti-Gravity Plasma Hover Base Ring (robots hover smoothly above their station — zero boxy legs!)
  const hoverRingOuter = new THREE.Mesh(
    new THREE.TorusGeometry(0.24, 0.018, 12, 36),
    new THREE.MeshBasicMaterial({ color: st.accent, transparent: true, opacity: 0.82 })
  );
  hoverRingOuter.rotation.x = Math.PI / 2;
  hoverRingOuter.position.y = 0.28;
  root.add(hoverRingOuter);

  const hoverDisc = new THREE.Mesh(
    new THREE.CircleGeometry(0.22, 28),
    new THREE.MeshBasicMaterial({ color: st.accent, transparent: true, opacity: 0.24, side: THREE.DoubleSide })
  );
  hoverDisc.rotation.x = -Math.PI / 2;
  hoverDisc.position.y = 0.27;
  root.add(hoverDisc);

  // Main floating chassis container (hovers smoothly up & down!)
  const body = addGroup(root, 0, 0.92, 0);

  // Cute teardrop / egg-curved glossy torso (EVE / Astro-Bot silhouette!)
  addSphere(body, shellM, 0, -0.02, 0, 0.24, 0.29, 0.21, 28);
  // Smooth colored armored chest bib & rounded back carapace
  addSphere(body, bodyM, 0, 0.04, 0.045, 0.215, 0.20, 0.185, 24);
  addSphere(body, trimM, 0, -0.18, 0, 0.16, 0.12, 0.14, 20);
  // Smooth glowing belly/thruster pod at bottom tip
  addSphere(body, glowM, 0, -0.28, 0, 0.075, 0.04, 0.075, 16, false);

  // Glowing Cute Rounded Energon Spark Core on chest
  const sparkCore = addSphere(body, glowM, 0, 0.06, 0.222, 0.052, 0.052, 0.022, 18, false);
  const sparkBezel = new THREE.Mesh(new THREE.TorusGeometry(0.062, 0.011, 10, 28), chromeM);
  sparkBezel.position.set(0, 0.06, 0.222);
  body.add(sparkBezel);

  // Cute rounded hovering thruster-feet pods tucked neatly underneath
  [-0.10, 0.10].forEach(fx => {
    const foot = addCuteCapsule(body, bodyM, fx, -0.34, 0.02, 0.055, 0.06, 14);
    foot.rotation.x = Math.PI / 2.2;
    addSphere(body, glowM, fx, -0.38, 0.01, 0.036, 0.016, 0.04, 10, false);
  });

  // Rounded glossy shoulder pods + smooth floating magnetic pod-arms (EVE-style!)
  const armL = addGroup(body, -0.29, 0.06, 0.02);
  const armR = addGroup(body, 0.29, 0.06, 0.02);
  [[-1, armL], [1, armR]].forEach(([side, arm]) => {
    // Smooth rounded shoulder pauldron
    addSphere(arm, bodyM, 0, 0.08, 0, 0.095, 0.088, 0.092, 18);
    const shRing = new THREE.Mesh(new THREE.TorusGeometry(0.068, 0.010, 10, 24), glowM);
    shRing.rotation.y = Math.PI / 2;
    shRing.position.set(side * 0.078, 0.08, 0);
    arm.add(shRing);
    // Smooth teardrop floating cyber-arm
    const limb = addCuteCapsule(arm, shellM, side * 0.02, -0.09, 0.07, 0.056, 0.15, 16);
    limb.rotation.x = -0.38;
    // Glowing rounded hand emitter tip
    addSphere(arm, glowM, side * 0.02, -0.19, 0.14, 0.038, 0.032, 0.044, 14, false);
  });

  // Cute Rounded Swept Aero-Wings / Mini Chrome Stacks / Orbital Ring per Transformers Persona!
  const wings = [];
  if (st.style === 'prime') {
    // Cute rounded chrome mini exhaust stacks on shoulders!
    [-0.28, 0.28].forEach(sx => {
      addCuteCapsule(body, chromeM, sx, 0.24, -0.08, 0.034, 0.26, 14);
      addSphere(body, glowM, sx, 0.39, -0.08, 0.026, 0.026, 0.026, 12, false);
    });
  } else if (st.style === 'bee' || st.style === 'aero' || st.style === 'valkyrie' || st.style === 'striker' || st.style === 'sentinel') {
    // Sleek smooth curved chibi aero-wings (rounded sculpted ellipsoids, NOT flat boxes!)
    [-1, 1].forEach(side => {
      const wp = addGroup(body, side * 0.17, 0.10, -0.16);
      const wingLen = st.style === 'aero' ? 0.30 : 0.24;
      const wMesh = addSphere(wp, st.style === 'striker' ? chromeM : bodyM, side * wingLen * 0.72, 0.08, -0.05, wingLen, 0.085, 0.032, 18);
      wMesh.rotation.z = side * 0.42;
      wMesh.rotation.y = -side * 0.26;
      const wGlow = addSphere(wp, glowM, side * wingLen * 0.78, 0.13, -0.04, wingLen * 0.72, 0.022, 0.036, 14, false);
      wGlow.rotation.z = side * 0.42;
      wGlow.rotation.y = -side * 0.26;
      wings.push({ pivot: wp, side });
    });
  }

  // Cute Oversized Rounded Pixar-Style Helmet Head!
  const head = addGroup(body, 0, 0.42, 0);
  // Smooth glossy white/colored rounded dome cranium
  addSphere(head, shellM, 0, 0.02, 0, 0.255, 0.215, 0.23, 30);
  // Colored top helmet crown cap (Transformers chibi silhouette!)
  const crown = addSphere(head, bodyM, 0, 0.068, -0.015, 0.252, 0.185, 0.228, 28);
  crown.position.y = 0.055;
  // Curved glossy black glass face screen
  addSphere(head, glassM, 0, 0.005, 0.085, 0.212, 0.145, 0.165, 28, false);

  // Cute Glowing Expressive Capsule LED Eyes (big, friendly, high-tech!)
  const eyeL = addCuteCapsule(head, glowM, -0.072, 0.018, 0.232, 0.026, 0.024, 14);
  const eyeR = addCuteCapsule(head, glowM, 0.072, 0.018, 0.232, 0.026, 0.024, 14);
  eyeL.rotation.z = 0.08;
  eyeR.rotation.z = -0.08;

  // Cute glowing cheek LED dots (adds instant warmth & charm!)
  addSphere(head, glowM, -0.135, -0.032, 0.195, 0.014, 0.009, 0.009, 10, false);
  addSphere(head, glowM, 0.135, -0.032, 0.195, 0.014, 0.009, 0.009, 10, false);

  // Smooth Rounded Signature Transformers Head Crest / Ears / Antennae per Agent
  let halo = null;
  let orbitalRing = null;
  if (st.style === 'prime') {
    // Cute rounded Prime side ears + sleek forehead chevron dome
    [-0.255, 0.255].forEach(ex => {
      addCuteCapsule(head, bodyM, ex, 0.06, 0, 0.032, 0.13, 14);
      addSphere(head, glowM, ex, 0.14, 0, 0.024, 0.024, 0.024, 10, false);
    });
    addCuteCapsule(head, trimM, 0, 0.21, 0.04, 0.038, 0.07, 14).rotation.x = 0.35;
  } else if (st.style === 'bee') {
    // Cute rounded Bumblebee twin mini-antennae
    [-0.12, 0.12].forEach(ax => {
      const ant = addCuteCapsule(head, bodyM, ax, 0.23, 0.02, 0.024, 0.08, 12);
      ant.rotation.z = ax < 0 ? 0.38 : -0.38;
      addSphere(head, glowM, ax * 1.25, 0.28, 0.02, 0.022, 0.022, 0.022, 10, false);
    });
  } else if (st.style === 'striker') {
    // Cute swept smooth golden curved horns
    [-1, 1].forEach(side => {
      const horn = addCuteCapsule(head, chromeM, side * 0.11, 0.22, 0.07, 0.022, 0.12, 12);
      horn.rotation.z = -side * 0.72;
    });
  } else if (st.style === 'chrono') {
    // Cute chibi Wheeljack glowing rounded side ear-fins!
    [-0.265, 0.265].forEach(ex => {
      addCuteCapsule(head, glowM, ex, 0.02, 0.01, 0.036, 0.11, 14);
    });
  } else if (st.style === 'comms' || st.style === 'guardian') {
    // Cute rounded glowing headset ear-muffs + antenna bulb
    [-0.255, 0.255].forEach(ex => {
      addSphere(head, trimM, ex, 0.01, 0, 0.048, 0.075, 0.075, 16);
      const r = new THREE.Mesh(new THREE.TorusGeometry(0.056, 0.010, 10, 22), glowM);
      r.rotation.y = Math.PI / 2;
      r.position.set(ex + (ex < 0 ? -0.025 : 0.025), 0.01, 0);
      head.add(r);
    });
    const rod = addCuteCapsule(head, chromeM, 0.21, 0.21, -0.02, 0.012, 0.12, 10);
    rod.rotation.z = -0.25;
    addSphere(head, glowM, 0.23, 0.28, -0.02, 0.026, 0.026, 0.026, 12, false);
  } else if (st.style === 'valkyrie' || st.style === 'aero') {
    // Cute swept rounded curved crest ears
    [-1, 1].forEach(side => {
      const ear = addSphere(head, trimM, side * 0.23, 0.12, -0.05, 0.042, 0.12, 0.075, 14);
      ear.rotation.z = -side * 0.35;
      ear.rotation.x = -0.35;
    });
  }

  // Sleek Floating Glowing Halo Ring above head (for Nova Commander & Oracle Sentinel) + Orbital Data Ring!
  if (st.style === 'sentinel' || st.style === 'prime') {
    halo = new THREE.Mesh(new THREE.TorusGeometry(0.22, 0.016, 12, 40), glowM);
    halo.rotation.x = Math.PI / 2;
    halo.position.y = 0.29;
    head.add(halo);
  }
  if (st.style === 'sentinel') {
    orbitalRing = new THREE.Mesh(
      new THREE.TorusGeometry(0.46, 0.013, 10, 48),
      new THREE.MeshBasicMaterial({ color: st.accent, transparent: true, opacity: 0.6 })
    );
    orbitalRing.rotation.x = Math.PI / 2.2;
    body.add(orbitalRing);
  }

  // Holographic Scanning Laser Ring (appears during Scan / Sync / Working!)
  const scanRing = new THREE.Mesh(
    new THREE.TorusGeometry(0.38, 0.012, 10, 40),
    new THREE.MeshBasicMaterial({ color: st.accent, transparent: true, opacity: 0.0 })
  );
  scanRing.rotation.x = Math.PI / 2;
  scanRing.position.y = 0.05;
  body.add(scanRing);

  return {
    isRobot: true,
    id: agentId,
    root,
    body,
    head,
    eyeL,
    eyeR,
    sparkCore,
    armL,
    armR,
    wings,
    halo,
    orbitalRing,
    scanRing,
    hoverRingOuter,
    hoverDisc,
    offset: index * 0.77,
    baseY: 0,
    blinkTimer: 2.6 + (index % 5) * 0.55,
    patrol: null,
  };
}

export function createHumanActor(parent, agentId, index) {
  return buildCuteBot(parent, agentId, index);
}

export function createRobotActor(parent, agentId) {
  return buildCuteBot(parent, agentId, 8);
}

// Smooth anti-gravity Hover Patrol glide (replaces human walking!)
export function startWalkVisit(actor, destLocalPos, durationSec = 8.5) {
  actor.patrol = {
    elapsed: 0,
    duration: durationSec,
    dest: destLocalPos.clone(),
  };
}

// Pure Robotic Procedural Animations (ZERO human gestures, ZERO walking legs, 100% smooth futuristic Cyber-Bot motion!)
export function stepActor(actor, t, dt, action, chairObj = null) {
  const phase = t + actor.offset;

  // Hide unused office chairs slightly back so hover-bots glide cleanly in front of their stations
  if (chairObj) {
    chairObj.visible = false;
  }

  let posX = 0;
  let posZ = 0;
  let yaw = 0;
  let tiltPitch = 0;
  let hoverBoost = 0;

  // Anti-gravity smooth Hover Patrol glide toward Orchestrator podium & back
  if (actor.patrol) {
    actor.patrol.elapsed += dt;
    const p = actor.patrol.elapsed / actor.patrol.duration;
    const dest = actor.patrol.dest;
    if (p >= 1) {
      actor.patrol = null;
    } else if (p < 0.36) {
      const k = p / 0.36;
      const ease = k * k * (3 - 2 * k);
      posX = mix(0, dest.x, ease);
      posZ = mix(0, dest.z, ease);
      yaw = Math.atan2(dest.x, dest.z);
      tiltPitch = 0.22; // sleek aerodynamic forward lean while gliding!
      hoverBoost = 0.16;
    } else if (p < 0.64) {
      posX = dest.x;
      posZ = dest.z;
      yaw = Math.atan2(dest.x, dest.z);
      hoverBoost = 0.14;
      action = 'sync';
    } else {
      const k = (p - 0.64) / 0.36;
      const ease = k * k * (3 - 2 * k);
      posX = mix(dest.x, 0, ease);
      posZ = mix(dest.z, 0, ease);
      yaw = Math.atan2(-dest.x, -dest.z);
      tiltPitch = 0.20;
      hoverBoost = 0.16;
    }
  }

  actor.root.position.set(posX, actor.baseY || 0, posZ);
  actor.root.rotation.y = yaw;

  const isOverdrive = action === 'overdrive' || action === 'stretching';
  const isScanning = action === 'scanning';
  const isSync = action === 'sync' || action === 'talking' || action === 'gesturing';
  const isCompute = action === 'compute' || action === 'typing' || action === 'working';

  // Smooth magnetic hover bob + subtle aerodynamic tilt
  const hoverAmp = isOverdrive ? 0.11 : 0.065;
  const hoverSpeed = isOverdrive ? 4.2 : 2.3;
  const baseHover = isOverdrive ? 1.12 : 0.96;
  actor.body.position.y = baseHover + hoverBoost + Math.sin(phase * hoverSpeed) * hoverAmp;
  actor.body.rotation.x = THREE.MathUtils.lerp(actor.body.rotation.x, tiltPitch + (isCompute ? 0.07 : 0), 0.12);
  actor.body.rotation.z = Math.sin(phase * 1.4) * 0.035;

  // Anti-gravity plasma floor ring pulse
  const rScale = (isOverdrive ? 1.24 : 1.0) + Math.sin(phase * 5.2) * 0.09;
  actor.hoverRingOuter.scale.setScalar(rScale);
  actor.hoverRingOuter.rotation.z = t * (isOverdrive ? 3.2 : 1.2);
  actor.hoverDisc.scale.setScalar(rScale);

  // Cute Spark Core Pulse (properly scaled around 0.052!)
  const sPulse = 1.0 + Math.sin(t * (isOverdrive || isSync ? 8.5 : 3.2) + actor.offset) * (isOverdrive ? 0.28 : 0.12);
  actor.sparkCore.scale.set(0.052 * sPulse, 0.052 * sPulse, 0.022 * sPulse);

  // Halo & Orbital Ring Spin
  if (actor.halo) actor.halo.rotation.z = t * (isOverdrive ? 3.5 : 1.5);
  if (actor.orbitalRing) {
    actor.orbitalRing.rotation.z = -t * (isOverdrive ? 3.0 : 1.1);
    actor.orbitalRing.rotation.y = Math.sin(t * 1.1) * 0.35;
  }

  // Holographic Scanning / Data-Sync Ring Effect (pure sci-fi robotics!)
  if (isScanning || isSync || isOverdrive) {
    actor.scanRing.material.opacity = 0.55 + Math.sin(t * 7.0) * 0.25;
    actor.scanRing.position.y = Math.sin(t * 3.8 + actor.offset) * 0.34;
    const sr = 0.85 + Math.abs(Math.cos(t * 3.8 + actor.offset)) * 0.45;
    actor.scanRing.scale.setScalar(sr);
  } else {
    actor.scanRing.material.opacity = 0.0;
  }

  // Swept Cute Aero-Wings Flutter/Flare
  if (actor.wings && actor.wings.length) {
    const baseAngle = isOverdrive ? 0.45 : isScanning || isSync ? 0.22 : 0.08;
    actor.wings.forEach(w => {
      w.pivot.rotation.y = -w.side * (baseAngle + Math.sin(t * (isOverdrive ? 7.0 : 2.6) + actor.offset) * 0.07);
    });
  }

  // Robotic Head Sensor Tracking (smooth mechanical servo pan, zero human nodding/talking!)
  if (isScanning) {
    actor.head.rotation.y = Math.sin(phase * 2.4) * 0.52;
    actor.head.rotation.x = Math.sin(phase * 1.6) * 0.08;
  } else if (isOverdrive) {
    actor.head.rotation.y = Math.sin(phase * 1.5) * 0.22;
    actor.head.rotation.x = -0.14;
  } else if (isSync) {
    actor.head.rotation.y = Math.sin(phase * 1.8) * 0.26;
    actor.head.rotation.x = 0.0;
  } else {
    actor.head.rotation.y = Math.sin(phase * 0.9) * 0.18;
    actor.head.rotation.x = isCompute ? 0.10 : 0.02;
  }

  // Expressive Cute LED Eye Blink & Overdrive Glow!
  actor.blinkTimer -= dt;
  const blinking = actor.blinkTimer < 0.10;
  if (actor.blinkTimer < 0) actor.blinkTimer = 3.0 + ((actor.offset * 7) % 2.4);
  const eyeY = blinking ? 0.12 : isOverdrive ? 1.25 : 1.0;
  actor.eyeL.scale.set(1.0, eyeY, 1.0);
  actor.eyeR.scale.set(1.0, eyeY, 1.0);

  // Smooth Floating Magnetic Pod-Arms (pure robotic hover/interface positioning — ZERO human gestures!)
  if (isOverdrive) {
    actor.armL.position.y = 0.12 + Math.sin(phase * 6) * 0.03;
    actor.armR.position.y = 0.12 + Math.cos(phase * 6) * 0.03;
    actor.armL.rotation.set(-0.2, 0, -0.55);
    actor.armR.rotation.set(-0.2, 0, 0.55);
  } else if (isCompute) {
    // Hovering pod-hands projecting holographic interface pulses over desk
    actor.armL.position.y = 0.03 + Math.sin(t * 10 + actor.offset) * 0.025;
    actor.armR.position.y = 0.03 + Math.cos(t * 10 + actor.offset) * 0.025;
    actor.armL.rotation.set(-0.62, 0.18, -0.10);
    actor.armR.rotation.set(-0.62, -0.18, 0.10);
  } else if (isScanning || isSync) {
    // Precision sensor poise
    actor.armL.position.y = 0.08 + Math.sin(phase * 3.2) * 0.025;
    actor.armR.position.y = 0.08 + Math.cos(phase * 3.2) * 0.025;
    actor.armL.rotation.set(-0.35, 0.1, -0.24);
    actor.armR.rotation.set(-0.35, -0.1, 0.24);
  } else {
    // Calm floating idle hover
    actor.armL.position.y = 0.05 + Math.sin(phase * 2.2) * 0.02;
    actor.armR.position.y = 0.05 + Math.cos(phase * 2.2) * 0.02;
    actor.armL.rotation.set(-0.25, 0.08, -0.12);
    actor.armR.rotation.set(-0.25, -0.08, 0.12);
  }
}
