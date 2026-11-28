/* الأفاتار ثلاثي الأبعاد (طلب المستخدم 2026-11-28: «3D حقيقي وتفاعلي يكبر ويصغر»).
   Three.js محلياً (web/vendor/three.module.min.js r160، MIT) فيعمل بلا إنترنت. الشخصيات مبنية من أشكال (بلا ملفات موديل).
   لا منطق هنا: يقرأ من عنصر الأفاتار ما يحسبه avatar.js كل إطار — data-state / data-mood / data-gesture / class blink،
   ومتغيّرات CSS ‏--ex/--ey (النظر) و--mouth (فتحة الفم بمستوى الصوت) و--mic (صوت المايك) — ويرسمها.
   التفاعل: سحب الشخصية يديرها (وترجع بنابض)، والنقر المزدوج يلوّح. بدون WebGL يبقى الشكل المسطّح. */
import * as THREE from "./vendor/three.module.min.js";
import { RoomEnvironment } from "./vendor/RoomEnvironment.js";

const A = window.Avatar;
if (A && A._attach3d) init();

function init() {
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" });
  } catch { return; }                                   // بلا WebGL: المسطّح
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  const canvas = renderer.domElement;
  canvas.className = "av-canvas";

  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(renderer), 0.04).texture;
  const camera = new THREE.PerspectiveCamera(30, 120 / 124, 0.1, 50);
  camera.position.set(0, 0.1, 5.4);
  camera.lookAt(0, -0.12, 0);
  const key = new THREE.DirectionalLight(0xffffff, 1.6);
  key.position.set(2.5, 3, 4);
  scene.add(key, new THREE.HemisphereLight(0xdfefff, 0x223044, 0.7));

  let rig = null, parts = null, root = null, shown = false, onScreen = true;
  const S = { last: 0, yaw: 0, yawV: 0, drag: null, ex: 0, ey: 0, mouth: 0, mic: 0, blink: 1, t0: performance.now(), gestureAt: 0, gesture: "" };

  /* ---------------- البناء ---------------- */
  const mat = (color, o = {}) => new THREE.MeshPhysicalMaterial({ color, roughness: 0.35, metalness: 0.05, clearcoat: 0.6, clearcoatRoughness: 0.25, ...o });
  const sph = (r, m, seg = 40) => new THREE.Mesh(new THREE.SphereGeometry(r, seg, Math.round(seg * 0.7)), m);
  const at = (o, x, y, z) => { o.position.set(x, y, z); return o; };
  const sc = (o, x, y, z) => { o.scale.set(x, y, z); return o; };

  function textSprite(txt, color, size = 0.45) {
    const c = document.createElement("canvas");
    c.width = c.height = 128;
    const g = c.getContext("2d");
    g.font = "900 104px sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = color;
    g.fillText(txt, 64, 70);
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), transparent: true, depthWrite: false }));
    sp.scale.set(size, size, 1);
    return sp;
  }

  function build(ch, ca, cb) {
    if (rig) { scene.remove(rig); rig.traverse((o) => { if (o.geometry) o.geometry.dispose(); if (o.material) [].concat(o.material).forEach((m) => { if (m.map) m.map.dispose(); m.dispose(); }); }); }
    const cA = new THREE.Color(ca), cB = new THREE.Color(cb);
    const ink = mat(0x16233a, { roughness: 0.25, clearcoat: 1 });
    const white = mat(0xffffff, { roughness: 0.18, clearcoat: 1 });
    const skin = mat(0xf3c9a2, { roughness: 0.55, clearcoat: 0.15 });
    const glow = new THREE.MeshStandardMaterial({ color: cA, emissive: cA, emissiveIntensity: 1.2 });
    rig = new THREE.Group();
    const P = { glow };
    // الجسم
    const body = sc(at(sph(0.78, mat(cB, { roughness: 0.4 })), 0, -0.98, 0), 0.92, 0.72, 0.78);
    rig.add(body);
    if (ch === "grad") rig.add(sc(at(new THREE.Mesh(new THREE.ConeGeometry(0.2, 0.32, 3), white), 0, -0.52, 0.5), 1, 1, 0.3).rotateZ(Math.PI));
    if (ch === "owl") rig.add(sc(at(sph(0.5, mat(0xfff3df, { roughness: 0.6 })), 0, -0.95, 0.35), 0.9, 0.85, 0.5));
    const shadow = new THREE.Mesh(new THREE.CircleGeometry(0.85, 40), new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.22, depthWrite: false }));
    shadow.rotation.x = -Math.PI / 2; shadow.position.y = -1.56; sc(shadow, 1, 0.55, 1);
    rig.add(shadow);
    // الذراع (التلويح)
    const arm = new THREE.Group(); arm.position.set(-0.64, -0.66, 0.05);
    const armMesh = at(new THREE.Mesh(new THREE.CapsuleGeometry(0.09, 0.42, 6, 14), mat(cB, { roughness: 0.4 })), 0, -0.26, 0);
    const hand = at(sph(0.12, ch === "grad" ? skin : mat(cA)), 0, -0.55, 0);
    arm.add(armMesh, hand); arm.rotation.z = -0.25; rig.add(arm); P.arm = arm;
    const arm2 = arm.clone(); arm2.position.x = 0.64; arm2.rotation.z = 0.25; rig.add(arm2);
    // الرأس
    const head = new THREE.Group(); head.position.y = 0.22; rig.add(head); P.head = head;
    const faceZ = ch === "grad" ? 0.58 : 0.6;
    if (ch === "robot") {
      head.add(sc(sph(0.64, mat(cA, { metalness: 0.25, roughness: 0.3, clearcoat: 1 })), 1.12, 1, 0.88));
      head.add(sc(at(sph(0.52, mat(0xf4fbfa, { roughness: 0.15, clearcoat: 1 })), 0, -0.02, 0.36), 1.05, 0.82, 0.42));
      head.add(at(new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.26, 12), mat(cB)), 0, 0.74, 0));
      P.bulb = at(sph(0.08, glow, 20), 0, 0.89, 0); head.add(P.bulb);
    } else if (ch === "grad") {
      head.add(sc(sph(0.6, skin), 1, 1.06, 0.95));
      const hair = new THREE.Mesh(new THREE.SphereGeometry(0.625, 40, 24, 0, Math.PI * 2, 0, 1.15), mat(0x2b2118, { roughness: 0.7, clearcoat: 0 }));
      hair.rotation.x = -0.25; head.add(sc(hair, 1.02, 1.06, 0.98));
      head.add(at(sph(0.12, skin, 16), 0.6, 0.0, 0), at(sph(0.12, skin, 16), -0.6, 0.0, 0));
      const capM = mat(0x1f2937, { roughness: 0.5, clearcoat: 0.3 });
      head.add(at(new THREE.Mesh(new THREE.CylinderGeometry(0.44, 0.48, 0.22, 32), capM), 0, 0.56, -0.02));
      const board = at(new THREE.Mesh(new THREE.BoxGeometry(1.3, 0.05, 1.3), capM), 0, 0.69, -0.02); board.rotation.y = Math.PI / 4; head.add(board);
      head.add(at(new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 0.42, 6), mat(cA)), 0.62, 0.5, 0.25));
      P.bulb = at(sph(0.06, glow, 16), 0.62, 0.28, 0.25); head.add(P.bulb);
    } else {
      head.add(sc(sph(0.66, mat(cA, { roughness: 0.45, clearcoat: 0.3 })), 1.12, 1, 0.85));
      head.add(sc(at(sph(0.52, mat(0xfff3df, { roughness: 0.55 })), 0, -0.02, 0.4), 1.1, 0.86, 0.36));
      for (const sx of [-1, 1]) {
        const ring = at(new THREE.Mesh(new THREE.TorusGeometry(0.16, 0.035, 12, 32), mat(cB)), sx * 0.21, 0.07, faceZ - 0.01);
        head.add(ring);
        const tuft = at(new THREE.Mesh(new THREE.ConeGeometry(0.13, 0.34, 16), mat(cB)), sx * 0.46, 0.62, 0);
        tuft.rotation.z = -sx * 0.45; head.add(tuft);
      }
      const beak = at(new THREE.Mesh(new THREE.ConeGeometry(0.065, 0.16, 16), mat(0xf59e0b)), 0, -0.07, faceZ + 0.04);
      beak.rotation.x = Math.PI / 2 + 0.6; head.add(beak);
      P.bulb = null;
    }
    // الوجه المشترك
    P.eyes = [];
    for (const sx of [-1, 1]) {
      const g = at(new THREE.Group(), sx * 0.21, 0.07, faceZ);
      const sclera = sc(sph(0.14, white, 24), 1, 1.08, 0.5);
      const pupil = at(sph(0.085, ink, 20), 0, 0, 0.055); sc(pupil, 1, 1.15, 0.6);
      const glint = at(sph(0.022, new THREE.MeshBasicMaterial({ color: 0xffffff }), 10), 0.025, 0.035, 0.1);
      const pg = new THREE.Group(); pg.add(pupil, glint);
      g.add(sclera, pg); head.add(g);
      const happy = at(new THREE.Mesh(new THREE.TorusGeometry(0.085, 0.02, 8, 24, Math.PI), ink), sx * 0.21, 0.05, faceZ + 0.04);
      head.add(happy);
      const brow = at(new THREE.Mesh(new THREE.CapsuleGeometry(0.022, 0.15, 4, 10), ink), sx * 0.21, 0.27, faceZ - 0.01);
      brow.rotation.z = Math.PI / 2; head.add(brow);
      const cheek = sc(at(sph(0.075, new THREE.MeshBasicMaterial({ color: 0xff8fa3, transparent: true, opacity: 0.45, depthWrite: false }), 16), sx * 0.36, -0.1, faceZ - 0.05), 1, 0.8, 0.3);
      head.add(cheek);
      P.eyes.push({ g, pg, happy, brow, cheek, sx });
    }
    P.smile = at(new THREE.Mesh(new THREE.TorusGeometry(0.11, 0.022, 8, 28, Math.PI), ink), 0, -0.14, faceZ + 0.01); P.smile.rotation.z = Math.PI; head.add(P.smile);
    P.frown = at(new THREE.Mesh(new THREE.TorusGeometry(0.1, 0.022, 8, 28, Math.PI), ink), 0, -0.25, faceZ + 0.01); head.add(P.frown);
    P.mouth = sc(at(sph(0.085, mat(0x3b0d16, { roughness: 0.6 }), 20), 0, -0.2, faceZ - 0.02), 1.15, 0.6, 0.45); head.add(P.mouth);
    // المؤثرات
    const fx = (o) => { o.visible = false; rig.add(o); return o; };
    P.rings = fx(new THREE.Group());
    for (let i = 0; i < 2; i++) P.rings.add(at(new THREE.Mesh(new THREE.TorusGeometry(0.95, 0.018, 8, 64), new THREE.MeshBasicMaterial({ color: cA, transparent: true })), 0, 0.22, -0.2));
    P.waves = fx(new THREE.Group());
    for (const sx of [-1, 1]) for (const r of [0.2, 0.32]) {
      const w = at(new THREE.Mesh(new THREE.TorusGeometry(r, 0.02, 6, 20, Math.PI * 0.7), new THREE.MeshBasicMaterial({ color: cA, transparent: true })), sx * 0.82, 0.28, 0.2);
      w.rotation.z = sx > 0 ? -Math.PI * 0.35 : Math.PI * 0.65; P.waves.add(w);
    }
    P.think = fx(new THREE.Group());
    const bub = new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: 0.1, transmission: 0.2, clearcoat: 1 });
    P.think.add(at(sph(0.2, bub, 24), 0.95, 1.05, 0), at(sph(0.08, bub, 16), 0.72, 0.8, 0));
    P.dots = [-1, 0, 1].map((i) => { const d = at(sph(0.035, ink, 10), 0.95 + i * 0.09, 1.05, 0.19); P.think.add(d); return d; });
    P.q = fx(at(textSprite("؟", "#" + cA.getHexString(), 0.55), 0.9, 1.0, 0.2));
    P.zzz = fx(new THREE.Group());
    P.zzz.add(at(textSprite("z", "#93a4c1", 0.3), 0.75, 0.95, 0), at(textSprite("z", "#93a4c1", 0.22), 0.95, 1.2, 0));
    P.sparks = fx(new THREE.Group());
    const gold = new THREE.MeshStandardMaterial({ color: 0xffd166, emissive: 0xffb703, emissiveIntensity: 0.9, metalness: 0.4, roughness: 0.3 });
    [[-0.95, 0.85], [0.95, 0.6], [0.75, 1.15], [-0.7, 1.15]].forEach(([x, y]) => P.sparks.add(at(new THREE.Mesh(new THREE.OctahedronGeometry(0.09), gold), x, y, 0.2)));
    P.confetti = fx(new THREE.Group());
    for (let i = 0; i < 16; i++) {
      const c = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.1, 0.01), new THREE.MeshStandardMaterial({ color: [0xffd166, cA, cB, 0xff6b81][i % 4], metalness: 0.2, roughness: 0.4 }));
      c.userData = { x: (Math.random() - 0.5) * 2.2, s: 0.5 + Math.random() * 0.6, p: Math.random() * 3, r: Math.random() * 6 };
      P.confetti.add(c);
    }
    P.doc = fx(new THREE.Group());
    P.doc.add(at(new THREE.Mesh(new THREE.BoxGeometry(0.95, 1.1, 0.03), white), 0, 0, 0));
    P.lines = [0.3, 0.12, -0.06, -0.24].map((y, i) => { const l = at(new THREE.Mesh(new THREE.BoxGeometry(i === 3 ? 0.4 : 0.7, 0.05, 0.02), mat(0x9aa7b8)), 0, y, 0.025); P.doc.add(l); return l; });
    P.doc.position.set(0, -0.9, 0.82); P.doc.rotation.x = -0.12;
    P.mag = fx(new THREE.Group());
    P.mag.add(new THREE.Mesh(new THREE.TorusGeometry(0.17, 0.035, 10, 28), mat(0x44536a)));
    P.mag.add(at(new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.25, 10), mat(0x44536a)), 0.17, -0.17, 0).rotateZ(Math.PI / 4));
    P.mag.add(new THREE.Mesh(new THREE.CircleGeometry(0.16, 24), new THREE.MeshPhysicalMaterial({ color: 0xbfe9ff, transparent: true, opacity: 0.35, roughness: 0 })));
    P.printer = fx(new THREE.Group());
    P.printer.add(new THREE.Mesh(new THREE.BoxGeometry(1.4, 0.42, 0.7), mat(0x44536a, { roughness: 0.5 })));
    P.paper = at(new THREE.Mesh(new THREE.BoxGeometry(0.75, 0.6, 0.02), white), 0, 0.2, -0.05); P.printer.add(P.paper);
    P.led = at(sph(0.04, new THREE.MeshStandardMaterial({ color: 0x2dd4a7, emissive: 0x2dd4a7, emissiveIntensity: 1.5 }), 10), 0.5, 0, 0.36); P.printer.add(P.led);
    P.printer.position.set(0, -1.25, 0.6);
    P.flash = fx(new THREE.Mesh(new THREE.PlaneGeometry(6, 6), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0, depthTest: false })));
    P.flash.position.z = 2;
    scene.add(rig);
    parts = P;
  }

  /* ---------------- التحريك ---------------- */
  const lerp = (a, b, k) => a + (b - a) * k;
  const SHOW = {
    rings: ["listening"], waves: ["speaking"], think: ["thinking"], zzz: ["idle"], sparks: ["happy"],
    doc: ["saving", "reading"], mag: ["reading"], printer: ["printing"],
  };

  function frame(now) {
    requestAnimationFrame(frame);
    if (!shown || !root || !parts || !onScreen || document.hidden || root.classList.contains("off")) return;
    const st = root.dataset.state || "idle", mood = root.dataset.mood || "", ges = root.dataset.gesture || "";
    // خفيف على الخيط الرئيسي: 30 إطاراً، و12 أثناء الاستماع (نتائج Google تُكتب في المربع بلا تأخير)، والقراءة بكل الإطارات للفم
    const gap = st === "speaking" ? 0 : st === "listening" ? 80 : 33;
    if (now - S.last < gap) return;
    S.last = now;
    const t = (now - S.t0) / 1000, P = parts;
    if (ges !== S.gesture) { S.gesture = ges; S.gestureAt = t; }
    if (st !== S.st) { S.st = st; S.stAt = t; }
    const sAge = t - (S.stAt || 0);
    const gt = t - S.gestureAt;
    const L = A._live || {};                       // من avatar.js مباشرة (بلا getComputedStyle كل إطار)
    S.ex = lerp(S.ex, L.ex || 0, 0.3); S.ey = lerp(S.ey, L.ey || 0, 0.3);
    S.mouth = lerp(S.mouth, L.mouth || 0, 0.6); S.mic = lerp(S.mic, L.mic || 0, 0.4);
    const blinkT = root.classList.contains("blink") ? 0.08 : st === "idle" ? 0.25 : ges === "snap" ? 0.1 : 1;
    S.blink = lerp(S.blink, blinkT, 0.45);

    // الدوران: سحب المستخدم + نابض يرجعه، والرأس ينظر للمؤشر
    if (!S.drag) { S.yawV += -S.yaw * 0.08; S.yawV *= 0.82; S.yaw += S.yawV; }
    rig.rotation.y = S.yaw;
    const H = P.head;
    let hx = S.ey * 0.07, hy = S.ex * 0.13, hz = 0, py = 0.22, rigY = 0;
    const bob = Math.sin(t * (st === "idle" ? 1.0 : 1.6)) * 0.03;
    rigY = mood === "mourn" ? 0 : bob;
    if (st === "thinking") { hz = Math.sin(t * 2.6) * 0.1; hx -= 0.12; }
    if (st === "typing") { hz = Math.sin(t * 5) * 0.04; hx += 0.08; }
    if (st === "printing") hx += Math.sin(t * 8) * 0.06;
    if (st === "saving" || st === "reading" || mood === "mourn") hx += 0.18;
    if (st === "happy") rigY += Math.abs(Math.sin(sAge * 9)) * 0.14 * Math.max(0, 1 - sAge / 1.4);
    rig.position.x = st === "error" ? Math.sin(sAge * 40) * 0.06 * Math.max(0, 1 - sAge / 0.9) : 0;
    if (ges === "nod") hx += Math.sin(gt * 14) * 0.22 * Math.max(0, 1 - gt / 0.9);
    if (ges === "confused") hz += 0.22 * Math.min(1, gt * 4) * Math.max(0, 1 - Math.max(0, gt - 1.3) * 2);
    H.rotation.set(lerp(H.rotation.x, hx, 0.18), lerp(H.rotation.y, hy, 0.18), lerp(H.rotation.z, hz, 0.18));
    H.position.y = py;
    rig.position.y = rigY;
    rig.scale.setScalar(1 + Math.sin(t * 2) * 0.006);

    // العينان والحاجبان والفم
    const happy = st === "happy";
    const surprised = mood === "surprised", worried = mood === "worried";
    P.eyes.forEach((e) => {
      e.g.visible = !happy;
      e.happy.visible = happy;
      const big = surprised ? 1.22 : 1;
      e.g.scale.set(big, big * S.blink, big);
      let lx = S.ex * 0.016, ly = -S.ey * 0.016;
      if (st === "thinking") { lx = -0.03; ly = 0.035; }
      e.pg.position.x = lerp(e.pg.position.x, lx, 0.3); e.pg.position.y = lerp(e.pg.position.y, ly, 0.3);
      let br = 0, by = 0.27;
      if (worried || mood === "mourn") br = e.sx * 0.35;
      if (st === "error") br = -e.sx * 0.35;
      if (surprised || st === "listening") by = 0.33;
      if (ges === "confused" && e.sx < 0) { by = 0.34; br = -0.2; }
      e.brow.rotation.z = lerp(e.brow.rotation.z, Math.PI / 2 + br, 0.2);
      e.brow.position.y = lerp(e.brow.position.y, by, 0.2);
      e.cheek.material.opacity = happy || mood === "joy" ? 0.75 : mood === "mourn" ? 0 : 0.4;
    });
    const talking = st === "speaking";
    const openO = surprised && !talking;
    P.mouth.visible = talking || openO;
    P.mouth.scale.y = talking ? 0.15 + S.mouth * 0.75 : 0.85;
    P.smile.visible = !talking && !openO && st !== "error";
    P.frown.visible = st === "error";
    const grin = happy || mood === "joy" || ges === "wave" ? 1.35 : worried || mood === "mourn" ? 0.25 : st === "thinking" ? 0.5 : 1;
    P.smile.scale.set(1, lerp(P.smile.scale.y, grin, 0.2), 1);

    // الذراع: تلويح
    const wave = ges === "wave";
    P.arm.rotation.z = lerp(P.arm.rotation.z, wave ? -2.4 + Math.sin(t * 12) * 0.35 : -0.25, wave ? 0.25 : 0.12);

    // المصباح بلون الحالة
    if (P.bulb) {
      const col = st === "listening" ? 0xff6b81 : st === "error" ? 0xe11d48 : (st === "saving" || st === "printing" || st === "reading") ? 0xffd166 : null;
      P.glow.emissive.set(col == null ? P.glow.color : col);
      P.glow.emissiveIntensity = mood === "mourn" ? 0.1 : 0.7 + 0.6 * Math.abs(Math.sin(t * (st === "listening" ? 6 : st === "waiting" ? 2 : 4)));
    }

    // المؤثرات
    for (const [k, states] of Object.entries(SHOW)) P[k].visible = states.includes(st);
    P.q.visible = ges === "confused";
    P.confetti.visible = mood === "joy" || happy;
    P.rings.children.forEach((c, i) => {
      const ph = (t * 0.7 + i * 0.5) % 1;
      c.scale.setScalar(0.85 + ph * 0.4 + S.mic * 0.35);
      c.material.opacity = (1 - ph) * 0.8;
    });
    P.waves.children.forEach((w, i) => { w.material.opacity = 0.25 + 0.75 * Math.abs(Math.sin(t * 6 + i)); });
    P.dots.forEach((d, i) => { d.scale.setScalar(0.6 + 0.6 * Math.max(0, Math.sin(t * 6 - i))); });
    P.zzz.children.forEach((z, i) => { z.position.y = 0.95 + i * 0.25 + ((t * 0.4 + i * 0.5) % 1) * 0.3; z.material.opacity = 1 - ((t * 0.4 + i * 0.5) % 1); });
    P.sparks.children.forEach((s, i) => { s.rotation.y = t * 3 + i; s.scale.setScalar(0.7 + 0.5 * Math.abs(Math.sin(t * 4 + i))); });
    P.confetti.children.forEach((c) => {
      const u = c.userData, ph = (t * u.s + u.p) % 1.6;
      c.position.set(u.x, 1.5 - ph * 2, 0.4); c.rotation.set(t * 3 + u.r, t * 2, t + u.r);
    });
    P.lines.forEach((l, i) => { const ph = st === "saving" ? Math.min(1, Math.max(0, ((t * 0.45) % 1.2) * 4 - i)) : 1; l.scale.x = Math.max(0.02, ph); l.position.x = -(1 - ph) * (i === 3 ? 0.2 : 0.35); });
    if (P.mag.visible) { P.mag.position.set(Math.sin(t * 2.2) * 0.3, -0.95 + Math.cos(t * 1.7) * 0.25, 0.95); }
    P.paper.position.y = 0.05 + ((t * 0.6) % 1) * 0.45;
    P.led.material.emissiveIntensity = 0.5 + Math.abs(Math.sin(t * 9)) * 1.5;
    P.flash.visible = ges === "snap" && gt < 0.5;
    if (P.flash.visible) P.flash.material.opacity = 0.9 * (1 - gt / 0.5);

    renderer.render(scene, camera);
  }

  function fit() {
    const box = root && root.querySelector(".av-3d");
    if (!box) return;
    const w = box.clientWidth || 92, h = Math.round(w * 124 / 120);
    renderer.setSize(w, h, false);
    // عرض اللوحة من CSS (100% من صندوقها) فتصغر معه؛ هنا دقة الرسم فقط
  }

  // التفاعل: سحب يدير الشخصية، ونقر مزدوج يلوّح
  canvas.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "touch" && !e.isPrimary) return;
    S.drag = { x: e.clientX, yaw: S.yaw, moved: false };
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!S.drag) return;
    const dx = e.clientX - S.drag.x;
    if (Math.abs(dx) > 3) S.drag.moved = true;
    const prev = S.yaw;
    S.yaw = S.drag.yaw + dx * 0.02;
    S.yawV = S.yaw - prev;
  });
  const endDrag = () => { if (S.drag && S.drag.moved) canvas.dataset.dragged = String(performance.now()); S.drag = null; };
  canvas.addEventListener("pointerup", endDrag);
  canvas.addEventListener("pointercancel", endDrag);
  canvas.addEventListener("click", (e) => { if (performance.now() - (+canvas.dataset.dragged || 0) < 300) e.stopPropagation(); }, true);
  canvas.addEventListener("dblclick", (e) => { e.stopPropagation(); A.gesture("wave", 2000); });

  const api = {
    build(ch, ca, cb) {
      root = A._root();
      if (!root) return;
      const box = root.querySelector(".av-3d");
      if (canvas.parentNode !== box) box.appendChild(canvas);
      build(ch, ca, cb);
      shown = true;
      if (!api.io) { api.io = new IntersectionObserver((es) => { onScreen = es[0].isIntersecting; }); api.io.observe(root); }
      fit();
    },
    hide() { shown = false; },
  };
  new ResizeObserver(() => fit()).observe(document.documentElement);
  window.addEventListener("resize", fit);
  const ro = () => { const r = A._root(); if (r) new ResizeObserver(fit).observe(r); };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", ro); else ro();
  canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); shown = false; });
  requestAnimationFrame(frame);
  A._attach3d(api);
}
