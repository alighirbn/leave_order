/* =====================================================================
   طبقة الحركة المشتركة (الحاسبة والموبايل): خلفية متحركة بأنماط يختارها المستخدم
   (كوكبة، سائل، نجوم، فقاعات، موجات، بلا) — كلها تتفاعل مع المؤشر/اللمس، وتستجيب للمايك وهو يسمع،
   وتسرع قليلاً والمساعد يفكر؛ وشرارة عند ضغط أي زر، واحتفال بالحفظ، وضوء يتبع المؤشر على الأزرار.
   خفيفة: تتوقف إذا الصفحة مخفية، وتقلّل الكثافة إذا الجهاز بطيء.
   لا تتبع «تقليل الحركة» من النظام: ويندوز هنا «تأثيرات الحركة» فيه مطفأة فكانت الخلفية ثابتة،
   والمستخدم طلب الحركة صراحة (2026-11-27). النمط محفوظ بكل جهاز: localStorage fx.style.
   ===================================================================== */
(() => {
  "use strict";
  const coarse = matchMedia("(pointer: coarse)").matches;
  const ls = {
    get(k) { try { return localStorage.getItem(k); } catch { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch {} },
  };

  const STYLES = [
    { id: "constellation", label: "كوكبة", icon: "✦" },
    { id: "flow", label: "سائل", icon: "≋" },
    { id: "stars", label: "نجوم", icon: "✧" },
    { id: "bubbles", label: "فقاعات", icon: "◯" },
    { id: "waves", label: "موجات", icon: "〰" },
    { id: "physics", label: "حروف (فيزياء حقيقية)", icon: "ح" },
    { id: "off", label: "بلا حركة", icon: "⦸" },
  ];
  let style = new URLSearchParams(location.search).get("fx")          // ?fx=stars للتجربة (لا يُحفظ)
    || ls.get("fx.style") || (ls.get("fx.off") === "1" ? "off" : "constellation");
  if (!STYLES.some((s) => s.id === style)) style = "constellation";

  /* ---------- اللوحتان: الخلفية خلف كل شيء، والشرارات فوق كل شيء ---------- */
  const mk = (cls) => {
    const c = document.createElement("canvas");
    c.className = cls; c.setAttribute("aria-hidden", "true");
    return c;
  };
  const cv = mk("fx-canvas"), top = mk("fx-sparks");
  const ctx = cv.getContext("2d"), tctx = top.getContext("2d");
  document.body.prepend(cv);
  document.body.append(top);

  let W = 0, H = 0, DPR = 1, quality = 1;
  let pts = [], sparks = [];
  let colors = ["#2dd4a7", "#38bdf8"], ink = "#eaf1ff", light = false;
  const mouse = { x: -1e4, y: -1e4, on: false };
  let listenEl = null, busy = false, running = false, last = 0, frames = 0, slowMs = 0, T = 0;

  /* ---------- الألوان من متغيّرات الصفحة (تتبدّل مع الداكن/الفاتح) ---------- */
  function readColors() {
    const cs = getComputedStyle(document.documentElement);
    const a = (cs.getPropertyValue("--accent") || cs.getPropertyValue("--brand")).trim() || "#2dd4a7";
    const b = cs.getPropertyValue("--accent-2").trim() || "#38bdf8";
    colors = [a, b];
    ink = (cs.getPropertyValue("--text") || cs.getPropertyValue("--ink")).trim() || "#eaf1ff";
    light = isLight(cs.getPropertyValue("--bg").trim());
    if (style === "flow") ctx.clearRect(0, 0, W, H);
  }
  function hexN(hex) { const m = /^#?([0-9a-f]{6})$/i.exec(hex || ""); return m ? parseInt(m[1], 16) : null; }
  function isLight(hex) {
    const n = hexN(hex);
    return n != null && ((n >> 16) * 299 + ((n >> 8) & 255) * 587 + (n & 255) * 114) / 1000 > 150;
  }
  function rgba(hex, a) {
    const n = hexN(hex);
    return n == null ? hex : `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`;
  }

  /* ---------- مساعدات مشتركة للأنماط ---------- */
  const R = Math.random, TAU = Math.PI * 2;
  function micCenter() {
    if (!listenEl || !listenEl.isConnected) return null;
    const r = listenEl.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
  }
  function pushFromMouse(p, k, R0 = 150, f = 0.55) {
    if (!mouse.on) return;
    const dx = p.x - mouse.x, dy = p.y - mouse.y, d2 = dx * dx + dy * dy;
    if (d2 < R0 * R0 && d2 > 1) {
      const d = Math.sqrt(d2), s = (1 - d / R0) * f * k;
      p.vx += (dx / d) * s; p.vy += (dy / d) * s;
    }
  }
  function swirlTo(p, c, k, pull = 22, swirl = 0.05) {
    const dx = c.x - p.x, dy = c.y - p.y, d = Math.hypot(dx, dy) || 1;
    const g = Math.min(0.05, pull / d) * k;
    p.vx += (dx / d) * g - (dy / d) * swirl * k;
    p.vy += (dy / d) * g + (dx / d) * swirl * k;
    return d;
  }
  function wrap(p, m = 20) {
    if (p.x < -m) p.x = W + m; else if (p.x > W + m) p.x = -m;
    if (p.y < -m) p.y = H + m; else if (p.y > H + m) p.y = -m;
  }
  function cap(p, c) {
    const s = Math.hypot(p.vx, p.vy);
    if (s > c) { p.vx *= c / s; p.vy *= c / s; }
    return s;
  }
  const dens = (desk, phone, per) => Math.round(Math.min(coarse ? phone : desk, Math.max(16, (W * H) / per)) * quality);

  /* =====================================================================
     الأنماط: count (العدد)، make (جزيء جديد)، init (اختياري)، frame(dt, k) يحرّك ويرسم
     ===================================================================== */
  const MODES = {
    /* كوكبة: نقاط تسبح في تيار ناعم وبينها خيوط، والمؤشر يزيحها ويمد لها خيوطاً */
    constellation: {
      count: () => dens(90, 42, coarse ? 11000 : 15000),
      make: () => {
        const sp = 0.12 + R() * 0.22, a = R() * TAU;
        return { x: R() * W, y: R() * H, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp, r: 0.8 + R() * 1.8, c: R() < 0.62 ? 0 : 1, tw: R() * TAU };
      },
      frame(dt, k) {
        const mc = micCenter();
        for (const p of pts) {
          const f = Math.sin(p.y * 0.0042 + T * 0.00021) + Math.cos(p.x * 0.0037 - T * 0.00017);
          p.vx += Math.cos(f * 1.7) * 0.0065 * k * (busy ? 2 : 1);
          p.vy += Math.sin(f * 1.7) * 0.0065 * k * (busy ? 2 : 1);
          pushFromMouse(p, k);
          if (mc && swirlTo(p, mc, k, 22, 0.05) < 26) { p.x = R() * W; p.y = R() < 0.5 ? -8 : H + 8; }
          const s = cap(p, mc ? 3.2 : busy ? 1.5 : 0.9);
          p.vx *= 1 - 0.012 * k; p.vy *= 1 - 0.012 * k;
          if (s < 0.08) { p.vx += (R() - 0.5) * 0.04; p.vy += (R() - 0.5) * 0.04; }
          p.x += p.vx * k; p.y += p.vy * k; wrap(p); p.tw += 0.02 * k;
        }
        ctx.clearRect(0, 0, W, H);
        const L = coarse ? 95 : 125, L2 = L * L, lineA = light ? 0.18 : 0.26, dotA = light ? 0.55 : 0.8;
        ctx.lineWidth = 1;
        for (let i = 0; i < pts.length; i++) {
          const a = pts[i];
          for (let j = i + 1; j < pts.length; j++) {
            const b = pts[j], dx = a.x - b.x, dy = a.y - b.y, d2 = dx * dx + dy * dy;
            if (d2 < L2) {
              ctx.strokeStyle = rgba(colors[a.c], (1 - d2 / L2) * lineA);
              ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
            }
          }
        }
        if (mouse.on && !coarse) {
          const M = 190 * 190;
          for (const p of pts) {
            const dx = p.x - mouse.x, dy = p.y - mouse.y, d2 = dx * dx + dy * dy;
            if (d2 < M) {
              ctx.strokeStyle = rgba(colors[p.c], (1 - d2 / M) * (light ? 0.22 : 0.3));
              ctx.beginPath(); ctx.moveTo(mouse.x, mouse.y); ctx.lineTo(p.x, p.y); ctx.stroke();
            }
          }
        }
        for (const p of pts) {
          const a = dotA * (0.65 + 0.35 * Math.sin(p.tw));
          ctx.fillStyle = rgba(colors[p.c], a * 0.18);
          ctx.beginPath(); ctx.arc(p.x, p.y, p.r * 3.2, 0, TAU); ctx.fill();
          ctx.fillStyle = rgba(colors[p.c], a);
          ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, TAU); ctx.fill();
        }
      },
    },

    /* سائل: مئات الذرات تتبع حقل تيارات وتترك أثراً يتلاشى كالحبر في الماء؛ المؤشر يصنع دوّامة */
    flow: {
      count: () => dens(520, 240, coarse ? 1500 : 2400),
      make: () => ({ x: R() * W, y: R() * H, px: 0, py: 0, vx: 0, vy: 0, life: 80 + R() * 220, c: R() < 0.6 ? 0 : 1 }),
      init() { ctx.clearRect(0, 0, W, H); },
      frame(dt, k) {
        // التلاشي: نمحو قليلاً من الإطار السابق فيبقى أثر الحركة
        ctx.globalCompositeOperation = "destination-out";
        ctx.fillStyle = `rgba(0,0,0,${0.022 * k})`;
        ctx.fillRect(0, 0, W, H);
        ctx.globalCompositeOperation = "source-over";
        const mc = micCenter(), sp = (busy ? 1.9 : 1.1) * k, t = T * 0.00008;
        ctx.lineWidth = coarse ? 1.3 : 1.1;
        for (const p of pts) {
          p.px = p.x; p.py = p.y;
          const a = (Math.sin(p.x * 0.0047 + t) + Math.cos(p.y * 0.0053 - t * 1.3) + Math.sin((p.x - p.y) * 0.0023 + t * 0.7)) * 1.5;
          p.vx = p.vx * 0.9 + Math.cos(a) * sp * 0.1;
          p.vy = p.vy * 0.9 + Math.sin(a) * sp * 0.1;
          if (mouse.on) {                               // دوّامة حول المؤشر
            const dx = p.x - mouse.x, dy = p.y - mouse.y, d2 = dx * dx + dy * dy;
            if (d2 < 170 * 170 && d2 > 1) {
              const d = Math.sqrt(d2), s = (1 - d / 170) * 0.9 * k;
              p.vx += (-dy / d) * s + (dx / d) * s * 0.25; p.vy += (dx / d) * s + (dy / d) * s * 0.25;
            }
          }
          if (mc) swirlTo(p, mc, k, 30, 0.12);
          cap(p, mc ? 4 : 2.6);
          p.x += p.vx * k; p.y += p.vy * k; p.life -= k;
          if (p.life <= 0 || p.x < -10 || p.x > W + 10 || p.y < -10 || p.y > H + 10 || (mc && Math.hypot(p.x - mc.x, p.y - mc.y) < 20)) {
            Object.assign(p, MODES.flow.make()); continue;
          }
          ctx.strokeStyle = rgba(colors[p.c], light ? 0.3 : 0.38);
          ctx.beginPath(); ctx.moveTo(p.px, p.py); ctx.lineTo(p.x, p.y); ctx.stroke();
        }
      },
    },

    /* نجوم: سفر هادئ بين النجوم نحوك؛ المؤشر يميل بالاتجاه، والمايك يسرّع السفر فتصير خطوطاً */
    stars: {
      count: () => dens(320, 160, coarse ? 2500 : 4500),
      // x/y بنسبة المسافة: x/z*f داخل الشاشة لحظة الولادة (كانت أغلب النجوم تولد خارجها)
      make: (fresh) => {
        const z = fresh ? 0.15 + R() * 0.85 : 1, f = Math.max(W, H) * 0.5;
        return { x: (R() - 0.5) * (W / f) * 1.1 * z, y: (R() - 0.5) * (H / f) * 1.1 * z, z, pz: z, c: R() < 0.25 ? 1 : R() < 0.45 ? 0 : 2, tw: R() * TAU };
      },
      frame(dt, k) {
        ctx.clearRect(0, 0, W, H);
        const mc = micCenter();
        const warp = mc ? 0.016 : busy ? 0.0055 : 0.0018;
        const cx = W / 2 + (mouse.on ? (mouse.x - W / 2) * -0.18 : 0), cy = H / 2 + (mouse.on ? (mouse.y - H / 2) * -0.18 : 0);
        const f = Math.max(W, H) * 0.5;
        for (const p of pts) {
          p.pz = p.z; p.z -= warp * k; p.tw += 0.05 * k;
          if (p.z <= 0.03) { Object.assign(p, MODES.stars.make(false)); continue; }
          const sx = cx + (p.x / p.z) * f, sy = cy + (p.y / p.z) * f;
          if (sx < -50 || sx > W + 50 || sy < -50 || sy > H + 50) { Object.assign(p, MODES.stars.make(false)); continue; }
          const near = 1 - p.z, a = Math.min(1, 0.28 + near * 1.3) * (0.7 + 0.3 * Math.sin(p.tw)) * (light ? 0.75 : 1);
          const col = p.c === 2 ? (light ? colors[0] : ink) : colors[p.c];
          if (mc || busy) {                              // سرعة: خط من الموضع السابق
            const ox = cx + (p.x / p.pz) * f, oy = cy + (p.y / p.pz) * f;
            ctx.strokeStyle = rgba(col, a * 0.8); ctx.lineWidth = 0.6 + near * 2;
            ctx.beginPath(); ctx.moveTo(ox, oy); ctx.lineTo(sx, sy); ctx.stroke();
          }
          ctx.fillStyle = rgba(col, a);
          ctx.beginPath(); ctx.arc(sx, sy, 0.6 + near * 2.4, 0, TAU); ctx.fill();
        }
      },
    },

    /* فقاعات: تصعد متمايلة بلمعتها، المؤشر يدفعها، والضغط عليها يفقعها شرارات */
    bubbles: {
      count: () => dens(38, 20, coarse ? 22000 : 36000),
      make: (fresh) => {
        const r = 5 + Math.pow(R(), 1.6) * 30;
        return { x: R() * W, y: fresh ? R() * H : H + r + R() * 60, r, vx: 0, vy: -(0.25 + R() * 0.55) * (16 / (r + 8)) * 1.6, w: R() * TAU, c: R() < 0.55 ? 0 : 1 };
      },
      frame(dt, k) {
        ctx.clearRect(0, 0, W, H);
        const mc = micCenter();
        for (const p of pts) {
          p.w += 0.02 * k;
          pushFromMouse(p, k, 140 + p.r, 0.4);
          if (mc) swirlTo(p, mc, k, 16, 0.03);
          p.vx *= 1 - 0.03 * k;
          p.x += (p.vx + Math.sin(p.w) * 0.35) * k;
          p.y += p.vy * (busy ? 1.8 : 1) * k;
          if (p.y < -p.r - 10 || p.x < -60 || p.x > W + 60) { Object.assign(p, MODES.bubbles.make(false)); continue; }
          const g = ctx.createRadialGradient(p.x - p.r * 0.35, p.y - p.r * 0.4, p.r * 0.1, p.x, p.y, p.r);
          g.addColorStop(0, rgba(colors[p.c], light ? 0.14 : 0.2));
          g.addColorStop(0.75, rgba(colors[p.c], light ? 0.05 : 0.06));
          g.addColorStop(1, rgba(colors[p.c], light ? 0.22 : 0.3));
          ctx.fillStyle = g;
          ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, TAU); ctx.fill();
          ctx.strokeStyle = rgba(colors[p.c], light ? 0.35 : 0.45); ctx.lineWidth = 1;
          ctx.stroke();
          ctx.fillStyle = rgba(light ? "#ffffff" : ink, light ? 0.8 : 0.55);   // اللمعة
          ctx.beginPath(); ctx.arc(p.x - p.r * 0.38, p.y - p.r * 0.42, Math.max(0.8, p.r * 0.14), 0, TAU); ctx.fill();
        }
      },
      tap(x, y) {
        for (const p of pts) {
          if (Math.hypot(p.x - x, p.y - y) < p.r + 6) {
            burst(p.x, p.y, 10 + Math.round(p.r / 2), 1.6 + p.r / 12, 600, colors[p.c]);
            Object.assign(p, MODES.bubbles.make(false));
            return;
          }
        }
      },
    },

    /* موجات: أشرطة ضوئية متموجة كالشفق؛ المؤشر يجذبها نحوه، والمايك يجعلها تهتز كموجة صوت */
    waves: {
      count: () => 0,
      frame(dt, k) {
        ctx.clearRect(0, 0, W, H);
        const mc = micCenter(), n = coarse ? 4 : 6, step = coarse ? 10 : 8;
        const t = T * 0.001 * (busy ? 2 : 1);
        const amp = mc ? 1.9 + 0.5 * Math.sin(T * 0.012) : 1;
        ctx.lineWidth = coarse ? 1.6 : 1.8;
        for (let i = 0; i < n; i++) {
          const base = H * (0.42 + i * (0.42 / n)), A = (18 + i * 9) * amp, fq = 0.0042 - i * 0.00035;
          const col = colors[i % 2], a = (light ? 0.26 : 0.34) * (1 - i / (n + 2));
          ctx.beginPath();
          for (let x = -step; x <= W + step; x += step) {
            let y = base + Math.sin(x * fq + t * (0.9 + i * 0.17) + i) * A + Math.sin(x * fq * 0.47 - t * 0.6 + i * 2.1) * A * 0.6;
            if (mc) y += Math.sin(x * 0.03 - T * 0.02 + i) * 6 * amp;
            if (mouse.on) {
              const dx = x - mouse.x, bump = Math.exp(-(dx * dx) / (2 * 140 * 140));
              y += (mouse.y - y) * bump * 0.28;
            }
            if (x === -step) ctx.moveTo(x, y); else ctx.lineTo(x, y);
          }
          ctx.strokeStyle = rgba(col, a);
          ctx.stroke();
          if (i === 0 || i === Math.floor(n / 2)) {      // ستارة ضوء خافتة تحت بعض الأشرطة
            ctx.lineTo(W + step, H); ctx.lineTo(-step, H); ctx.closePath();
            const g = ctx.createLinearGradient(0, base - A, 0, H);
            g.addColorStop(0, rgba(col, light ? 0.07 : 0.09)); g.addColorStop(1, rgba(col, 0));
            ctx.fillStyle = g; ctx.fill();
          }
        }
      },
    },

    /* فيزياء حقيقية بحروف عربية: كل حرف جسم صلب مأخوذ من شكل رسمه الحقيقي (مجموعة دوائر ملتصقة، والنقاط جزء منه)،
       بكتلة وعزم قصور ودوران؛ تصادم بدفع واحتكاك عند نقطة التلامس، فالحرف يتدحرج ويتقلب ويتكدس كقطعة حقيقية.
       تستقر فوق عناصر الصفحة. الماوس يدفعها، والضغط على حرف يمسكه من تلك النقطة فيتدلى منها، والإفلات يرميه.
       بالموبايل الجاذبية تتبع ميلان الجهاز والهزّ يبعثرها. المايك بئر جاذبية، والمساعد يفكر = جاذبية القمر. */
    physics: {
      count: () => Math.max(7, Math.round((coarse ? 11 : 18) * Math.min(1.3, Math.max(0.6, (W * H) / (1400 * 900))) * quality)),
      make: () => {
        const ch = LETTERS[Math.floor(R() * LETTERS.length)];
        const S = Math.round((coarse ? 38 : 50) + R() * (coarse ? 34 : 50));
        const shape = glyphShape(ch, S);
        const b = { ch, S, c: R() < 0.55 ? 0 : 1, shape, x: 0, y: 0, vx: (R() - 0.5) * 3, vy: R() * 2, a: (R() - 0.5) * 1.2, w: (R() - 0.5) * 0.04,
                    im: 1 / shape.mass, iI: 1 / shape.I, br: shape.br };
        b.x = b.br + R() * Math.max(1, W - 2 * b.br);
        b.y = R() * H * 0.55 - H * 0.35;
        return b;
      },
      frame(dt, k) {
        refreshSolids();
        // الخطوات الفرعية تزيد مع السرعة: لا يتحرك جزء أكثر من ربع قطره بخطوة (حرف سريع كان يعبر حرفاً آخر)
        let vmax = 0;
        for (const b of pts) vmax = Math.max(vmax, Math.hypot(b.vx, b.vy) + Math.abs(b.w) * b.br);
        const mc = micCenter(), S = Math.min(10, Math.max(3, Math.ceil((vmax * k) / 3))), h = k / S, E = 0.45, MU = 0.45;
        const G = busy ? 0.08 : 0.42;
        const gx = tilt ? tilt.x * G : 0, gy = tilt ? tilt.y * G : G;
        const seen = mouse.on && phys.mOn;            // سرعة الماوس (أول حركة بعد دخوله لا تُحسب قفزة)
        const mvx = seen ? Math.max(-30, Math.min(30, (mouse.x - phys.mx) / Math.max(k, 0.5))) : 0;
        const mvy = seen ? Math.max(-30, Math.min(30, (mouse.y - phys.my) / Math.max(k, 0.5))) : 0;
        phys.mx = mouse.x; phys.my = mouse.y; phys.mOn = mouse.on;
        const drag = phys.drag;
        const mouseBody = { kin: true, x: mouse.x, y: mouse.y, vx: mvx, vy: mvy, w: 0 };
        for (let s = 0; s < S; s++) {
          for (const b of pts) {
            b.vx += gx * h; b.vy += gy * h;
            if (mc) {                                   // بئر جاذبية المايك (∝ 1/d²، محدود)
              const dx = mc.x - b.x, dy = mc.y - b.y, d2 = dx * dx + dy * dy + 900, d = Math.sqrt(d2), f = Math.min(0.9, 2600 / d2) * h;
              b.vx += (dx / d) * f; b.vy += (dy / d) * f;
            }
            if (drag && drag.body === b) holdAt(b, drag, h);
            b.vx *= 1 - 0.0015 * h; b.vy *= 1 - 0.0015 * h; b.w *= 1 - 0.004 * h;
            const sp = Math.hypot(b.vx, b.vy);                // سرعة قصوى (مقاومة الهواء الحقيقية تحدّها)
            if (sp > 24) { b.vx *= 24 / sp; b.vy *= 24 / sp; }
            b.x += b.vx * h; b.y += b.vy * h; b.a += b.w * h;
          }
          for (let it = 0; it < 3; it++) {
            for (const b of pts) {
              const cs = Math.cos(b.a), sn = Math.sin(b.a);
              for (const c of b.shape.circles) {
                const px = b.x + cs * c.x - sn * c.y, py = b.y + sn * c.x + cs * c.y, r = c.r;
                // الجدران والأرض (n من الحرف نحو الجدار)
                if (px < r) contact(b, null, px - r, py, -1, 0, r - px, E, MU);
                else if (px > W - r) contact(b, null, px + r, py, 1, 0, px + r - W, E, MU);
                if (py > H - r) contact(b, null, px, py + r, 0, 1, py + r - H, E, MU);
                else if (py < -H) contact(b, null, px, py - r, 0, -1, -H - py, E, MU);
                if (tilt && py < r) contact(b, null, px, py - r, 0, -1, r - py, E, MU);   // سقف حقيقي مع الميلان
                for (const sb of phys.solids) boxContact(b, px, py, r, sb, E, MU);
                if (mouse.on && !coarse && !(drag && drag.body === b)) {   // الماوس جسم متحرك بكتلة لا نهائية
                  const dx = mouse.x - px, dy = mouse.y - py, rr = r + 14, d2 = dx * dx + dy * dy;
                  if (d2 < rr * rr && d2 > 0.01) { const d = Math.sqrt(d2); contact(b, mouseBody, px + dx / d * r, py + dy / d * r, dx / d, dy / d, rr - d, E, MU); }
                }
              }
            }
            // الحروف فيما بينها: فحص سريع بنصف القطر المحيط ثم دائرة بدائرة (أعمق تلامس)
            for (let i = 0; i < pts.length; i++) {
              const A = pts[i];
              for (let j = i + 1; j < pts.length; j++) {
                const B = pts[j], dx = B.x - A.x, dy = B.y - A.y, rr = A.br + B.br;
                if (dx * dx + dy * dy > rr * rr) continue;
                const ca = Math.cos(A.a), sa = Math.sin(A.a), cb = Math.cos(B.a), sb = Math.sin(B.a);
                const hits = [];
                for (const u of A.shape.circles) {
                  const ax = A.x + ca * u.x - sa * u.y, ay = A.y + sa * u.x + ca * u.y;
                  for (const v of B.shape.circles) {
                    const bx = B.x + cb * v.x - sb * v.y, by = B.y + sb * v.x + cb * v.y;
                    const ex = bx - ax, ey = by - ay, R2 = u.r + v.r, e2 = ex * ex + ey * ey;
                    if (e2 >= R2 * R2 || e2 < 1e-6) continue;
                    const d = Math.sqrt(e2);
                    hits.push({ nx: ex / d, ny: ey / d, pen: R2 - d, px: ax + ex / d * u.r, py: ay + ey / d * u.r, r: u.r });
                  }
                }
                // حتى 3 نقاط تلامس متباعدة (حرفان متشابكان يتلامسان بأكثر من مكان)، الأعمق أولاً
                hits.sort((p, q) => q.pen - p.pen);
                const used = [];
                for (const c of hits) {
                  if (used.length === 3) break;
                  if (used.some((u) => (u.px - c.px) ** 2 + (u.py - c.py) ** 2 < (c.r * 1.5) ** 2)) continue;
                  used.push(c);
                  contact(A, B, c.px, c.py, c.nx, c.ny, c.pen, E, MU);
                }
              }
            }
          }
          for (const b of pts) {                          // مقاومة التدحرج: الحركة الضئيلة تخمد
            if (!(drag && drag.body === b) && b.vx * b.vx + b.vy * b.vy < 0.02 && Math.abs(b.w) < 0.002) { b.vx *= 0.8; b.vy *= 0.8; b.w *= 0.8; }
          }
        }
        // الرسم: صورة الحرف مدوّرة حول مركز كتلته
        ctx.clearRect(0, 0, W, H);
        for (const b of pts) {
          if (b.y < -b.br) continue;
          const sp = sprite(b);
          ctx.save();
          ctx.translate(b.x, b.y); ctx.rotate(b.a);
          ctx.drawImage(sp.img, -sp.ox, -sp.oy, sp.w, sp.h);
          ctx.restore();
        }
        if (drag && drag.body) {                         // خيط من اليد لنقطة الإمساك
          const b = drag.body, cs = Math.cos(b.a), sn = Math.sin(b.a);
          const px = b.x + cs * drag.lx - sn * drag.ly, py = b.y + sn * drag.lx + cs * drag.ly;
          ctx.strokeStyle = rgba(colors[0], 0.6); ctx.lineWidth = 1.5;
          ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(drag.x, drag.y); ctx.stroke();
          ctx.fillStyle = rgba(colors[0], 0.9);
          ctx.beginPath(); ctx.arc(px, py, 3, 0, TAU); ctx.fill();
        }
      },
      // الضغط على حرف يمسكه من نقطة الضغط (إحداثيات محلية في الحرف)
      grab(e) {
        for (let i = pts.length - 1; i >= 0; i--) {
          const b = pts[i], dx = e.clientX - b.x, dy = e.clientY - b.y;
          if (dx * dx + dy * dy > (b.br + 10) * (b.br + 10)) continue;
          const cs = Math.cos(-b.a), sn = Math.sin(-b.a), lx = cs * dx - sn * dy, ly = sn * dx + cs * dy;
          if (b.shape.circles.some((c) => (c.x - lx) ** 2 + (c.y - ly) ** 2 < (c.r + (coarse ? 12 : 5)) ** 2)) {
            phys.drag = { id: e.pointerId, body: b, lx, ly, x: e.clientX, y: e.clientY };
            return true;
          }
        }
        return false;
      },
      blast(x, y) {                                       // الحفظ: انفجار يدفع الحروف ويدوّرها بحسب البعد والكتلة
        for (const b of pts) {
          const dx = b.x - x, dy = b.y - y, d = Math.hypot(dx, dy) || 1, f = Math.min(14, 9000 / (d + 60)) * Math.sqrt(b.im) * 18;
          b.vx += (dx / d) * f; b.vy += (dy / d) * f - 3; b.w += (R() - 0.5) * 0.25;
        }
      },
    },

    off: { count: () => 0, frame() {} },
  };

  /* ---------- أدوات الفيزياء: الأجسام الثابتة من عناصر الصفحة، والميلان ---------- */
  const phys = { solids: [], at: 0, drag: null, mx: 0, my: 0, mOn: false };
  // [عنصر، الحاوية التي تقصّه إن كان داخل قائمة تتمرر]
  const SOLIDS = [[".composer"], [".bubble", "#chat"], [".option", "#optionBar"], [".paper"], [".new-chat"],
                  [".card"], [".dock"], [".opt", "#opts"]];
  function refreshSolids() {
    if (T - phys.at < 250) return;
    phys.at = T;
    const out = [];
    for (const [sel, clipSel] of SOLIDS) {
      const clip = clipSel && document.querySelector(clipSel);
      const c = clip && clip.getBoundingClientRect();
      for (const el of document.querySelectorAll(sel)) {
        const r = el.getBoundingClientRect();
        if (r.width < 4 || r.height < 4) continue;
        let l = r.left, t = r.top, rr = r.right, b = r.bottom;
        if (c) { l = Math.max(l, c.left); t = Math.max(t, c.top); rr = Math.min(rr, c.right); b = Math.min(b, c.bottom); }
        if (rr - l < 4 || b - t < 4 || b < 0 || t > H) continue;
        // فراغ بين الجسم وحافة الشاشة أضيق من كرة كبيرة ← يمتد الجسم للحافة (كانت الكرة تنحشر وترتجف)
        const GAP = coarse ? 60 : 80;
        if (H - b < GAP) b = H + 50;
        if (l < GAP) l = -50;
        if (W - rr < GAP) rr = W + 50;
        out.push({ l, t, r: rr, b });
      }
    }
    // فراغ ضيق بين جسمين (رسائل متتالية، أزرار متجاورة، الكتاب وصندوق الكتابة) يُسد بجسر بقدر الفراغ فقط:
    // الكرة أعرض منه فكانت تنحشر فيه وترتجف. (دمج الجسمين كله كان يتسلسل حتى يغطي الشاشة)
    const M = coarse ? 44 : 60, n = out.length;
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const a = out[i], b = out[j];
        const ox = Math.min(a.r, b.r) - Math.max(a.l, b.l), oy = Math.min(a.b, b.b) - Math.max(a.t, b.t);
        if (ox > 0 && oy <= 0 && -oy < M) {                 // فوق بعض
          const [u, d] = a.t < b.t ? [a, b] : [b, a];
          out.push({ l: Math.max(a.l, b.l), r: Math.min(a.r, b.r), t: u.b - 1, b: d.t + 1 });
        } else if (oy > 0 && ox <= 0 && -ox < M) {          // جنب بعض
          const [L, Rt] = a.l < b.l ? [a, b] : [b, a];
          out.push({ l: L.r - 1, r: Rt.l + 1, t: Math.max(a.t, b.t), b: Math.min(a.b, b.b) });
        }
      }
    }
    for (const s of out) s.rad = Math.min(14, (s.r - s.l) / 2, (s.b - s.t) / 2);
    phys.solids = out;
  }
  /* ---------- الجسم الصلب: تلامس بدفع ودوران واحتكاك ---------- */
  // n من A نحو B (أو نحو الجسم الثابت)، والنقطة (px,py) موضع التلامس، وpen عمق التداخل
  function contact(A, B, px, py, nx, ny, pen, e, mu) {
    const dyn = B && !B.kin;
    const imA = A.im, iIA = A.iI, imB = dyn ? B.im : 0, iIB = dyn ? B.iI : 0, sum = imA + imB;
    if (!sum) return;
    // تصحيح الموضع بنسبة الكتلة، بسماحية صغيرة وبحد أعلى لكل خطوة (قفزة كبيرة كانت تضخ طاقة فيرتجف الكوم)
    const corr = Math.min(4, Math.max(0, pen - 0.3) * 0.8) / sum;
    A.x -= nx * corr * imA; A.y -= ny * corr * imA;
    if (dyn) { B.x += nx * corr * imB; B.y += ny * corr * imB; }
    const rax = px - A.x, ray = py - A.y;
    const rbx = B ? px - B.x : 0, rby = B ? py - B.y : 0;
    const vbx = B ? B.vx - (B.w || 0) * rby : 0, vby = B ? B.vy + (B.w || 0) * rbx : 0;
    let rvx = vbx - (A.vx - A.w * ray), rvy = vby - (A.vy + A.w * rax);
    const vn = rvx * nx + rvy * ny;
    if (vn >= 0) return;
    const rnA = rax * ny - ray * nx, rnB = rbx * ny - rby * nx;
    const kn = imA + imB + rnA * rnA * iIA + rnB * rnB * iIB;
    const J = -(1 + (-vn < 0.9 ? 0 : e)) * vn / kn;          // تلامس هادئ = بلا ارتداد (استقرار الأكوام)
    apply(A, B, dyn, px, py, -nx * J, -ny * J);
    // الاحتكاك (كولوم): يوقف الانزلاق بحدود μJ، وهو الذي يجعل الحرف يتدحرج ويتقلب بدل أن ينزلق
    rvx = (B ? B.vx - (B.w || 0) * rby : 0) - (A.vx - A.w * ray);
    rvy = (B ? B.vy + (B.w || 0) * rbx : 0) - (A.vy + A.w * rax);
    const tx = -ny, ty = nx, vt = rvx * tx + rvy * ty;
    const rtA = rax * ty - ray * tx, rtB = rbx * ty - rby * tx;
    const kt = imA + imB + rtA * rtA * iIA + rtB * rtB * iIB;
    const Jt = Math.max(-mu * J, Math.min(mu * J, vt / kt));
    apply(A, B, dyn, px, py, tx * Jt, ty * Jt);
  }
  // دفع (jx,jy) على A عند النقطة، وعكسه على B
  function apply(A, B, dyn, px, py, jx, jy) {
    A.vx += jx * A.im; A.vy += jy * A.im; A.w += ((px - A.x) * jy - (py - A.y) * jx) * A.iI;
    if (dyn) { B.vx -= jx * B.im; B.vy -= jy * B.im; B.w -= ((px - B.x) * jy - (py - B.y) * jx) * B.iI; }
  }
  // دائرة من حرف مقابل جسم ثابت من الصفحة (مستطيل بزوايا مدوّرة)
  function boxContact(b, px, py, r, s, E, MU) {
    if (px + r < s.l || px - r > s.r || py + r < s.t || py - r > s.b) return;
    const cx = Math.max(s.l + s.rad, Math.min(px, s.r - s.rad)), cy = Math.max(s.t + s.rad, Math.min(py, s.b - s.rad));
    const dx = cx - px, dy = cy - py, d = Math.hypot(dx, dy), lim = r + s.rad;
    if (d >= lim) return;
    if (d < 1e-6 || (px > s.l && px < s.r && py > s.t && py < s.b && d < s.rad)) {
      // المركز داخل الجسم: كل الحرف يخرج من الجهة الأقرب لمركز كتلته (كان «ا» العمودي ينغرز في زر:
      // دوائره العليا تخرج فوق والسفلى تحت فيعلق)، ومن ضلع لا يقود لجسم مجاور (الجسر تحته)، وإلا من فوق
      const sides = [[b.x - s.l, 1, 0, s.l - r, py], [s.r - b.x, -1, 0, s.r + r, py], [b.y - s.t, 0, 1, px, s.t - r], [s.b - b.y, 0, -1, px, s.b + r]]
        .sort((u, v) => u[0] - v[0]);
      const free = sides.find(([, , , qx, qy]) => qx > 0 && qx < W && qy < H &&           // لا مخرج خارج الشاشة
        !phys.solids.some((o) => o !== s && qx > o.l && qx < o.r && qy > o.t && qy < o.b)) || [0, 0, 1];
      const [, nx, ny] = free;
      const depth = nx ? (nx > 0 ? px - s.l : s.r - px) : (ny > 0 ? py - s.t : s.b - py);   // عمق هذه الدائرة نحو ذلك الضلع
      contact(b, null, px - nx * r, py - ny * r, nx, ny, Math.max(0, depth) + r, E, MU);
    } else {
      contact(b, null, px + dx / d * r, py + dy / d * r, dx / d, dy / d, lim - d, E, MU);
    }
  }
  // الإمساك: قيد نابضي عند نقطة الإمساك (الحرف يتدلى منها ويدور حولها كجسم حقيقي)
  function holdAt(b, d, h) {
    const cs = Math.cos(b.a), sn = Math.sin(b.a);
    const rx = cs * d.lx - sn * d.ly, ry = sn * d.lx + cs * d.ly;
    const px = b.x + rx, py = b.y + ry;
    for (const [nx, ny] of [[1, 0], [0, 1]]) {
      const v = (b.vx - b.w * ry) * nx + (b.vy + b.w * rx) * ny;
      const want = Math.max(-40, Math.min(40, ((d.x - px) * nx + (d.y - py) * ny) * 0.25 / h));
      const rn = rx * ny - ry * nx, meff = 1 / (b.im + rn * rn * b.iI);
      const J = (want - v) * meff * 0.6;
      b.vx += nx * J * b.im; b.vy += ny * J * b.im; b.w += rn * J * b.iI;
    }
    b.w *= 0.985;                                              // تخميد التأرجح
  }

  /* ---------- الحروف: شكل كل حرف من رسمه الحقيقي (دوائر)، وصورته مخزّنة ---------- */
  const LETTERS = "ابتثجحخدذرزسشصضطظعغفقكلمنهوي".split("");
  const FONT = (S) => `900 ${S}px "Segoe UI", "Dubai", Tahoma, "Noto Naskh Arabic", sans-serif`;
  const shapeCache = new Map(), spriteCache = new Map();
  function glyphCanvas(ch, S) {
    const c = document.createElement("canvas"), pad = Math.ceil(S * 0.35);
    const g = c.getContext("2d");
    g.font = FONT(S);
    const m = g.measureText(ch);
    const w = Math.ceil((m.width || S * 0.6) + pad * 2), hgt = Math.ceil(S * 1.6 + pad);
    c.width = w; c.height = hgt;
    g.font = FONT(S); g.textAlign = "center"; g.textBaseline = "middle"; g.direction = "rtl";
    return { c, g, w, h: hgt, cx: w / 2, cy: hgt / 2 };
  }
  function glyphShape(ch, S) {
    const key = ch + "|" + S;
    if (shapeCache.has(key)) return shapeCache.get(key);
    const gc = glyphCanvas(ch, S);
    gc.g.fillStyle = "#000"; gc.g.fillText(ch, gc.cx, gc.cy);
    let data = null;
    try { data = gc.g.getImageData(0, 0, gc.w, gc.h).data; } catch {}
    const filled = (x, y) => {
      x = Math.round(x); y = Math.round(y);
      return !!data && x >= 0 && y >= 0 && x < gc.w && y < gc.h && data[(y * gc.w + x) * 4 + 3] > 110;
    };
    let circles = [];
    for (let g = Math.max(5, S * 0.12); g < S; g *= 1.18) {   // شبكة أخشن حتى لا تزيد الدوائر عن 14
      circles = [];
      for (let y = g / 2; y < gc.h; y += g) {
        for (let x = g / 2; x < gc.w; x += g) {
          let hit = 0;
          for (const oy of [-0.33, 0, 0.33]) for (const ox of [-0.33, 0, 0.33]) if (filled(x + ox * g, y + oy * g)) hit++;
          if (hit >= 3) circles.push({ x, y, r: g * 0.62 });
        }
      }
      if (circles.length <= 14) break;
    }
    if (!circles.length) circles = [{ x: gc.cx, y: gc.cy, r: S * 0.25 }];
    // مركز الكتلة وعزم القصور (كل دائرة كتلتها ∝ r²)
    let mass = 0, mx = 0, my = 0;
    for (const c of circles) { const m = c.r * c.r; mass += m; mx += c.x * m; my += c.y * m; }
    mx /= mass; my /= mass;
    let I = 0, br = 0;
    for (const c of circles) {
      c.x -= mx; c.y -= my;
      const m = c.r * c.r;
      I += m * (c.x * c.x + c.y * c.y + 0.5 * c.r * c.r);
      br = Math.max(br, Math.hypot(c.x, c.y) + c.r);
    }
    const shape = { circles, mass, I, br, ox: mx, oy: my, w: gc.w, h: gc.h };
    shapeCache.set(key, shape);
    return shape;
  }
  // صورة الحرف بألوان المظهر الحالي (تدرّج + حافة رفيعة)، تُعاد مع تغيّر المظهر
  function sprite(b) {
    const key = b.ch + "|" + b.S + "|" + b.c + "|" + colors.join() + "|" + light;
    let sp = spriteCache.get(key);
    if (sp) return sp;
    const gc = glyphCanvas(b.ch, b.S), g = gc.g, col = colors[b.c], col2 = colors[1 - b.c];
    const grad = g.createLinearGradient(0, gc.cy - b.S * 0.6, 0, gc.cy + b.S * 0.6);
    grad.addColorStop(0, rgba(col, light ? 0.95 : 0.9));
    grad.addColorStop(1, rgba(col2, light ? 0.75 : 0.65));
    g.lineJoin = "round";
    g.lineWidth = Math.max(2, b.S * 0.05);
    g.strokeStyle = rgba(light ? "#0d1b34" : "#ffffff", light ? 0.18 : 0.22);
    g.strokeText(b.ch, gc.cx, gc.cy);
    g.fillStyle = grad;
    g.fillText(b.ch, gc.cx, gc.cy);
    sp = { img: gc.c, ox: b.shape.ox, oy: b.shape.oy, w: gc.w, h: gc.h };
    spriteCache.set(key, sp);
    return sp;
  }

  // الميلان (الموبايل): accelerationIncludingGravity ← اتجاه الجاذبية على الشاشة
  let tilt = null;
  function onMotion(e) {
    const g = e.accelerationIncludingGravity;
    if (!g || g.x == null) return;
    let x = -g.x / 9.8, y = g.y / 9.8;
    const ang = ((screen.orientation && screen.orientation.angle) || window.orientation || 0) * Math.PI / 180;
    if (ang) { const c = Math.cos(ang), s = Math.sin(ang); [x, y] = [x * c + y * s, -x * s + y * c]; }
    if (Math.hypot(x, y) < 0.05 && !tilt) return;
    tilt = { x: Math.max(-1.2, Math.min(1.2, x)), y: Math.max(-1.2, Math.min(1.2, y)) };
    const a = e.acceleration;                                // هزّ قوي ← تبعثر
    if (style === "physics" && a && Math.hypot(a.x || 0, a.y || 0, a.z || 0) > 14) {
      for (const p of pts) { p.vx += (R() - 0.5) * 14; p.vy += (R() - 0.5) * 14; }
    }
  }
  let motionOn = false;
  function enableMotion() {
    if (motionOn || !coarse || !("DeviceMotionEvent" in window)) return;
    const go = () => { motionOn = true; addEventListener("devicemotion", onMotion, { passive: true }); };
    if (typeof DeviceMotionEvent.requestPermission === "function") {   // iOS: يحتاج إذناً بعد لمسة
      DeviceMotionEvent.requestPermission().then((s) => { if (s === "granted") go(); }).catch(() => {});
    } else go();
  }

  const mode = () => MODES[style];

  function rebuild() {
    const m = mode(), n = m.count();
    pts = [];
    for (let i = 0; i < n; i++) pts.push(m.make(true));
    ctx.clearRect(0, 0, W, H);
  }

  /* ---------- الحجم ---------- */
  function resize() {
    DPR = Math.min(window.devicePixelRatio || 1, 1.5);
    const w = innerWidth, h = innerHeight, changed = Math.abs(w - W) > 40 || Math.abs(h - H) > 120;
    W = w; H = h;
    cv.width = top.width = Math.round(W * DPR); cv.height = top.height = Math.round(H * DPR);
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    tctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    if (changed || !pts.length) rebuild();
  }

  /* ---------- الحلقة ---------- */
  function frame(t) {
    if (!running) return;
    const dt = Math.min(50, last ? t - last : 16.67);
    last = t; T = t;
    const k = dt / 16.67;
    mode().frame(dt, k);
    tctx.clearRect(0, 0, W, H);                       // الشرارات (فوق كل شيء)
    for (const s of sparks) {
      s.vx *= 0.985; s.vy = s.vy * 0.985 + s.g * k;
      s.x += s.vx * k; s.y += s.vy * k; s.life -= dt;
      const a = Math.max(0, s.life / s.max);
      tctx.fillStyle = rgba(s.col, a);
      tctx.beginPath(); tctx.arc(s.x, s.y, s.r * (0.5 + a * 0.5), 0, TAU); tctx.fill();
    }
    sparks = sparks.filter((s) => s.life > 0);
    // الجهاز بطيء (متوسط > 22 ث/إطار): نقلّل الكثافة بدل التقطيع
    frames++; slowMs += dt;
    if (frames === 90) {
      if (slowMs / frames > 22 && quality > 0.35) { quality *= 0.7; rebuild(); }
      frames = 0; slowMs = 0;
    }
    if (style === "off" && !sparks.length) { running = false; return; }
    requestAnimationFrame(frame);
  }
  function start() { if (running || document.hidden) return; running = true; last = 0; requestAnimationFrame(frame); }
  function stop() { running = false; }

  /* ---------- الأحداث ---------- */
  addEventListener("resize", resize, { passive: true });
  document.addEventListener("visibilitychange", () => (document.hidden ? stop() : start()));
  addEventListener("pointermove", (e) => {
    if (e.pointerType === "touch") return;
    mouse.x = e.clientX; mouse.y = e.clientY; mouse.on = true;
  }, { passive: true });
  document.documentElement.addEventListener("pointerleave", () => { mouse.on = false; });
  addEventListener("blur", () => { mouse.on = false; });
  addEventListener("touchmove", (e) => {               // اللمس يحرّك الخلفية أثناء السحب
    const t = e.touches[0]; if (!t) return;
    mouse.x = t.clientX; mouse.y = t.clientY; mouse.on = true;
  }, { passive: true });
  addEventListener("touchend", () => { mouse.on = false; }, { passive: true });

  // شرارة عند ضغط زر (وإلا فرقعة فقاعة)، وضوء يتبع المؤشر على الأزرار
  const GLOW = ".fx-glow, .option, .nav-btn, .history-item, .opt, .chip";
  const PRESSABLE = "button, [role=button], .option, .opt, .nav-btn, a.btn";
  document.addEventListener("pointerdown", (e) => {
    const b = e.target.closest && e.target.closest(PRESSABLE);
    if (b && !b.disabled) { burst(e.clientX, e.clientY, coarse ? 10 : 12, 2.4, 520); return; }
    if (e.target.closest && e.target.closest("input, textarea, select, a, .bubble, .paper, .fx-pick, label")) return;
    const m = mode();
    if (m.grab && m.grab(e)) { e.preventDefault(); return; }    // كرة ممسوكة: بلا تحديد نص
    if (m.tap) m.tap(e.clientX, e.clientY);
  });
  // سحب الكرة الممسوكة وإفلاتها (السرعة لحظة الإفلات = سرعة اليد، من محاكاة النابض)
  addEventListener("pointermove", (e) => {
    const d = phys.drag;
    if (d && e.pointerId === d.id) { d.x = e.clientX; d.y = e.clientY; }
  }, { passive: true });
  const release = (e) => { if (phys.drag && e.pointerId === phys.drag.id) phys.drag = null; };
  addEventListener("pointerup", release, { passive: true });
  addEventListener("pointercancel", release, { passive: true });
  document.addEventListener("pointermove", (e) => {
    const b = e.target.closest && e.target.closest(GLOW);
    if (!b) return;
    const r = b.getBoundingClientRect();
    b.style.setProperty("--mx", `${e.clientX - r.left}px`);
    b.style.setProperty("--my", `${e.clientY - r.top}px`);
  }, { passive: true });

  // المايك: يكفي أن يحمل الزر الصنف rec أو recording
  for (const el of document.querySelectorAll("#micBtn")) {
    const upd = () => {
      if (el.classList.contains("rec") || el.classList.contains("recording")) listenEl = el;
      else if (listenEl === el) listenEl = null;
    };
    new MutationObserver(upd).observe(el, { attributes: true, attributeFilter: ["class"] });
    upd();
  }

  // تغيّر المظهر (زر الحاسبة أو إعداد الجهاز)
  new MutationObserver(() => requestAnimationFrame(readColors))
    .observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change", () => requestAnimationFrame(readColors));

  /* ---------- الشرارات والاحتفال ---------- */
  function burst(x, y, n = 14, power = 3, life = 700, col = null) {
    for (let i = 0; i < n; i++) {
      const a = R() * TAU, v = power * (0.4 + R() * 0.8);
      sparks.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, g: 0.02, r: 1.2 + R() * 1.8,
                    col: col || colors[R() < 0.6 ? 0 : 1], life: life * (0.6 + R() * 0.5), max: life });
    }
    start();
  }
  // احتفال الحفظ: نافورة من العنصر (أو منتصف الشاشة) + الجزيئات تندفع للخارج لحظة
  function celebrate(el) {
    let x = W / 2, y = H / 2;
    if (el && el.getBoundingClientRect) {
      const r = el.getBoundingClientRect();
      if (r.width) { x = r.left + r.width / 2; y = r.top + r.height / 2; }
    }
    for (let i = 0; i < 70; i++) {
      const a = -Math.PI / 2 + (R() - 0.5) * 2.4, v = 3 + R() * 6;
      sparks.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, g: 0.09, r: 1.4 + R() * 2.4,
                    col: colors[i % 3 === 0 ? 1 : 0], life: 1300 + R() * 700, max: 2000 });
    }
    if (mode().blast) mode().blast(x, y);
    else for (const p of pts) {
      if (p.vx === undefined) continue;
      const dx = p.x - x, dy = p.y - y, d = Math.hypot(dx, dy) || 1;
      p.vx += (dx / d) * 2.2; p.vy += (dy / d) * 2.2;
    }
    start();
  }

  /* ---------- اختيار النمط: زر [data-fx-picker] يفتح قائمة صغيرة (الحاسبة والموبايل) ---------- */
  function setStyle(id) {
    if (!MODES[id]) return;
    style = id; ls.set("fx.style", id);
    phys.drag = null;
    if (id === "physics") enableMotion();      // لمسة المستخدم هنا تسمح بإذن الميلان (iOS)
    rebuild();
    document.querySelectorAll(".fx-pick [data-fx]").forEach((b) => b.setAttribute("aria-checked", b.dataset.fx === id ? "true" : "false"));
    start();
  }

  let pop = null;
  function closePicker() { if (pop) { pop.remove(); pop = null; } }
  function openPicker(anchor) {
    if (pop) return closePicker();
    pop = document.createElement("div");
    pop.className = "fx-pick";
    pop.setAttribute("role", "radiogroup");
    pop.setAttribute("aria-label", "نمط الخلفية");
    const h = document.createElement("div");
    h.className = "fx-pick-h"; h.textContent = "نمط الخلفية";
    pop.append(h);
    for (const s of STYLES) {
      const b = document.createElement("button");
      b.type = "button"; b.dataset.fx = s.id;
      b.setAttribute("role", "radio");
      b.setAttribute("aria-checked", s.id === style ? "true" : "false");
      const i = document.createElement("span"); i.className = "fx-ic"; i.textContent = s.icon;
      const l = document.createElement("span"); l.textContent = s.label;
      b.append(i, l);
      b.addEventListener("click", () => setStyle(s.id));
      pop.append(b);
    }
    document.body.append(pop);
    const r = anchor.getBoundingClientRect(), pw = pop.offsetWidth, ph = pop.offsetHeight;
    const x = r.left + r.width / 2 - pw / 2;
    let y = r.bottom + 8;
    if (y + ph > innerHeight - 8) y = r.top - ph - 8;
    pop.style.left = `${Math.max(8, Math.min(innerWidth - pw - 8, x))}px`;
    pop.style.top = `${Math.max(8, y)}px`;
  }
  document.addEventListener("pointerdown", (e) => {
    if (pop && !pop.contains(e.target) && !e.target.closest("[data-fx-picker]")) closePicker();
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closePicker(); });
  for (const b of document.querySelectorAll("[data-fx-picker]")) b.addEventListener("click", () => openPicker(b));

  // تنسيق القائمة (بمتغيّرات الصفحتين: --surface-2/--card و --text/--ink و --accent/--brand)
  const css = document.createElement("style");
  css.textContent = `
    .fx-pick { position: fixed; z-index: 2147482000; min-width: 168px; padding: 6px; border-radius: 16px;
      background: var(--surface-2, var(--card)); border: 1px solid var(--line-strong, var(--line2));
      backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px); box-shadow: 0 24px 50px -24px rgba(0,0,0,.6);
      display: grid; gap: 2px; animation: fxPop .28s cubic-bezier(.16, 1, .3, 1) both; }
    .fx-pick-h { font-size: 12px; font-weight: 700; color: var(--muted); padding: 4px 10px 6px; }
    .fx-pick button { display: flex; align-items: center; gap: 10px; width: 100%; padding: 8px 10px; min-height: 38px;
      border: 1px solid transparent; border-radius: 11px; background: transparent; color: var(--text, var(--ink));
      font: inherit; font-size: 14px; text-align: start; cursor: pointer; }
    .fx-pick button:hover { background: var(--accent-soft, var(--soft)); }
    .fx-pick button[aria-checked="true"] { border-color: var(--accent, var(--brand)); color: var(--accent, var(--brand)); font-weight: 700; }
    .fx-pick .fx-ic { width: 22px; text-align: center; font-size: 16px; }
    @keyframes fxPop { from { opacity: 0; transform: translateY(-6px) scale(.96); } to { opacity: 1; transform: none; } }
  `;
  document.head.append(css);

  window.FX = {
    burst, celebrate, setStyle, styles: STYLES,
    get style() { return style; },
    _debug: () => ({ pts, solids: phys.solids, W, H }),
    busy(on) { busy = !!on; },
    listen(el) { listenEl = el || null; },
  };

  readColors();
  resize();
  if (style === "physics") enableMotion();
  start();
})();
