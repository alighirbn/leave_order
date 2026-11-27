/* =====================================================================
   طبقة الحركة المشتركة (الحاسبة والموبايل): جزيئات بالخلفية تتفاعل مع المؤشر واللمس،
   تلتف حول المايك وهو يسمع، وتسرع قليلاً والمساعد يفكر، وتنفجر احتفالاً بالحفظ،
   وشرارة صغيرة عند ضغط أي زر، وضوء يتبع المؤشر على الأزرار.
   خفيفة: تتوقف إذا الصفحة مخفية، تقلّل العدد إذا الجهاز بطيء، وثابتة مع «تقليل الحركة».
   ===================================================================== */
(() => {
  "use strict";
  // لا نتبع «تقليل الحركة» من النظام: ويندوز هنا «تأثيرات الحركة» فيه مطفأة فكانت الخلفية ثابتة،
  // والمستخدم طلب الحركة صراحة (2026-11-27). للإطفاء: localStorage fx.off = 1
  const reduce = (() => { try { return localStorage.getItem("fx.off") === "1"; } catch { return false; } })();
  const coarse = matchMedia("(pointer: coarse)").matches;

  const cv = document.createElement("canvas");
  cv.className = "fx-canvas";
  cv.setAttribute("aria-hidden", "true");
  const ctx = cv.getContext("2d");
  document.body.prepend(cv);
  // الشرارات فوق كل شيء (تظهر فوق الزر المضغوط)، والجزيئات خلف كل شيء
  const top = document.createElement("canvas");
  top.className = "fx-sparks";
  top.setAttribute("aria-hidden", "true");
  const tctx = top.getContext("2d");
  document.body.append(top);

  let W = 0, H = 0, DPR = 1;
  let pts = [], sparks = [];
  let colors = ["#2dd4a7", "#38bdf8"], light = false;
  const mouse = { x: -1e4, y: -1e4, on: false };
  let listenEl = null, busy = false, running = false, last = 0, frames = 0, slowMs = 0;

  const area = () => W * H;
  const targetCount = () => Math.round(Math.min(coarse ? 42 : 90, Math.max(22, area() / (coarse ? 11000 : 15000))));
  const linkDist = () => (coarse ? 95 : 125);

  /* ---------- الألوان من متغيّرات الصفحة (تتبدّل مع الداكن/الفاتح) ---------- */
  function readColors() {
    const cs = getComputedStyle(document.documentElement);
    const a = (cs.getPropertyValue("--accent") || cs.getPropertyValue("--brand")).trim() || "#2dd4a7";
    const b = cs.getPropertyValue("--accent-2").trim() || (cs.getPropertyValue("--fx-2").trim() || "#38bdf8");
    colors = [a, b];
    const bg = cs.getPropertyValue("--bg").trim();
    light = isLight(bg);
    if (reduce) drawStatic();
  }
  function isLight(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
    if (!m) return false;
    const n = parseInt(m[1], 16);
    return ((n >> 16) * 299 + ((n >> 8) & 255) * 587 + (n & 255) * 114) / 1000 > 150;
  }
  function rgba(hex, a) {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex);
    if (!m) return hex;
    const n = parseInt(m[1], 16);
    return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`;
  }

  /* ---------- الحجم والجزيئات ---------- */
  function resize() {
    DPR = Math.min(window.devicePixelRatio || 1, 1.5);
    W = innerWidth; H = innerHeight;
    cv.width = top.width = Math.round(W * DPR); cv.height = top.height = Math.round(H * DPR);
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    tctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    const n = targetCount();
    while (pts.length < n) pts.push(spawn());
    if (pts.length > n) pts.length = n;
    if (reduce) drawStatic();
  }
  function spawn(x, y) {
    const sp = 0.12 + Math.random() * 0.22, ang = Math.random() * Math.PI * 2;
    return {
      x: x ?? Math.random() * W, y: y ?? Math.random() * H,
      vx: Math.cos(ang) * sp, vy: Math.sin(ang) * sp,
      r: 0.8 + Math.random() * 1.8, c: Math.random() < 0.62 ? 0 : 1,
      tw: Math.random() * Math.PI * 2,          // وميض خفيف لكل جزيء
    };
  }

  /* ---------- الحركة ---------- */
  function step(dt, t) {
    const k = dt / 16.67;
    const speedCap = busy ? 1.5 : 0.9;
    let cx = 0, cy = 0, lr = 0;
    if (listenEl && listenEl.isConnected) {
      const r = listenEl.getBoundingClientRect();
      cx = r.left + r.width / 2; cy = r.top + r.height / 2; lr = Math.max(W, H);
    }
    for (const p of pts) {
      // تيار ناعم (حقل اتجاهات يتبدّل ببطء) فتبدو الحركة سائلة لا عشوائية
      const f = Math.sin(p.y * 0.0042 + t * 0.00021) + Math.cos(p.x * 0.0037 - t * 0.00017);
      p.vx += Math.cos(f * 1.7) * 0.0065 * k * (busy ? 2 : 1);
      p.vy += Math.sin(f * 1.7) * 0.0065 * k * (busy ? 2 : 1);

      if (mouse.on) {                         // المؤشر يزيح الجزيئات كإصبع في الماء
        const dx = p.x - mouse.x, dy = p.y - mouse.y, d2 = dx * dx + dy * dy, R = 150;
        if (d2 < R * R && d2 > 1) {
          const d = Math.sqrt(d2), s = (1 - d / R) * 0.55 * k;
          p.vx += (dx / d) * s; p.vy += (dy / d) * s;
        }
      }
      if (lr) {                                // المايك يسمع: الجزيئات تدور حوله وتقترب
        const dx = cx - p.x, dy = cy - p.y, d = Math.hypot(dx, dy) || 1;
        const pull = Math.min(0.05, 22 / d) * k, swirl = 0.035 * k;
        p.vx += (dx / d) * pull - (dy / d) * swirl * 1.4;
        p.vy += (dy / d) * pull + (dx / d) * swirl * 1.4;
        if (d < 26) { p.x = Math.random() * W; p.y = Math.random() < 0.5 ? -8 : H + 8; }
      }
      const sp = Math.hypot(p.vx, p.vy), cap = lr ? 3.2 : speedCap;
      if (sp > cap) { p.vx *= cap / sp; p.vy *= cap / sp; }
      p.vx *= 1 - 0.012 * k; p.vy *= 1 - 0.012 * k;
      if (sp < 0.08) { p.vx += (Math.random() - 0.5) * 0.04; p.vy += (Math.random() - 0.5) * 0.04; }
      p.x += p.vx * k; p.y += p.vy * k;
      if (p.x < -20) p.x = W + 20; else if (p.x > W + 20) p.x = -20;
      if (p.y < -20) p.y = H + 20; else if (p.y > H + 20) p.y = -20;
      p.tw += 0.02 * k;
    }
    for (const s of sparks) {
      s.vx *= 0.985; s.vy = s.vy * 0.985 + s.g * k;
      s.x += s.vx * k; s.y += s.vy * k; s.life -= dt;
    }
    sparks = sparks.filter((s) => s.life > 0);
  }

  function draw() {
    ctx.clearRect(0, 0, W, H);
    const L = linkDist(), L2 = L * L;
    const lineA = light ? 0.18 : 0.26, dotA = light ? 0.55 : 0.8;
    ctx.lineWidth = 1;
    for (let i = 0; i < pts.length; i++) {      // خيوط بين المتقاربة (كوكبة)
      const a = pts[i];
      for (let j = i + 1; j < pts.length; j++) {
        const b = pts[j], dx = a.x - b.x, dy = a.y - b.y, d2 = dx * dx + dy * dy;
        if (d2 < L2) {
          ctx.strokeStyle = rgba(colors[a.c], (1 - d2 / L2) * lineA);
          ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
        }
      }
    }
    if (mouse.on && !coarse) {                   // خيوط من المؤشر لأقرب الجزيئات
      for (const p of pts) {
        const dx = p.x - mouse.x, dy = p.y - mouse.y, d2 = dx * dx + dy * dy;
        if (d2 < 190 * 190) {
          ctx.strokeStyle = rgba(colors[p.c], (1 - d2 / (190 * 190)) * (light ? 0.22 : 0.3));
          ctx.beginPath(); ctx.moveTo(mouse.x, mouse.y); ctx.lineTo(p.x, p.y); ctx.stroke();
        }
      }
    }
    for (const p of pts) {
      const a = dotA * (0.65 + 0.35 * Math.sin(p.tw));
      ctx.fillStyle = rgba(colors[p.c], a * 0.18);
      ctx.beginPath(); ctx.arc(p.x, p.y, p.r * 3.2, 0, 6.2832); ctx.fill();   // هالة
      ctx.fillStyle = rgba(colors[p.c], a);
      ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, 6.2832); ctx.fill();
    }
    tctx.clearRect(0, 0, W, H);
    for (const s of sparks) {
      const a = Math.max(0, s.life / s.max);
      tctx.fillStyle = rgba(s.col, a);
      tctx.beginPath(); tctx.arc(s.x, s.y, s.r * (0.5 + a * 0.5), 0, 6.2832); tctx.fill();
    }
  }

  function drawStatic() {                        // «تقليل الحركة»: لوحة ثابتة بلا تحريك
    if (!W) return;
    draw();
  }

  function frame(t) {
    if (!running) return;
    const dt = Math.min(50, last ? t - last : 16.67);
    last = t;
    step(dt, t); draw();
    // الجهاز بطيء (متوسط > 22 ث/إطار): نقلّل الجزيئات بدل التقطيع
    frames++; slowMs += dt;
    if (frames === 90) {
      if (slowMs / frames > 22 && pts.length > 18) pts.length = Math.round(pts.length * 0.7);
      frames = 0; slowMs = 0;
    }
    requestAnimationFrame(frame);
  }
  function start() { if (reduce || running) return; running = true; last = 0; requestAnimationFrame(frame); }
  function stop() { running = false; }

  /* ---------- الأحداث ---------- */
  addEventListener("resize", resize, { passive: true });
  document.addEventListener("visibilitychange", () => (document.hidden ? stop() : start()));
  addEventListener("pointermove", (e) => {
    if (e.pointerType === "touch") return;
    mouse.x = e.clientX; mouse.y = e.clientY; mouse.on = true;
  }, { passive: true });
  document.addEventListener("pointerleave", () => { mouse.on = false; });
  addEventListener("blur", () => { mouse.on = false; });
  addEventListener("touchmove", (e) => {      // اللمس يحرّك الجزيئات أثناء السحب
    const t = e.touches[0]; if (!t) return;
    mouse.x = t.clientX; mouse.y = t.clientY; mouse.on = true;
  }, { passive: true });
  addEventListener("touchend", () => { mouse.on = false; }, { passive: true });

  // شرارة عند ضغط زر، وضوء يتبع المؤشر عليه
  const GLOW = ".fx-glow, .option, .nav-btn, .history-item, .opt, .chip";
  const PRESSABLE = "button, [role=button], .option, .opt, .nav-btn, a.btn";
  document.addEventListener("pointerdown", (e) => {
    const b = e.target.closest && e.target.closest(PRESSABLE);
    if (!b || b.disabled) return;
    burst(e.clientX, e.clientY, coarse ? 10 : 12, 2.4, 520);
  }, { passive: true });
  document.addEventListener("pointermove", (e) => {
    const b = e.target.closest && e.target.closest(GLOW);
    if (!b) return;
    const r = b.getBoundingClientRect();
    b.style.setProperty("--mx", `${e.clientX - r.left}px`);
    b.style.setProperty("--my", `${e.clientY - r.top}px`);
  }, { passive: true });

  // المايك: يكفي أن يحمل الزر الصنف rec أو recording
  function watchMic() {
    for (const el of document.querySelectorAll("#micBtn")) {
      const upd = () => { listenEl = (el.classList.contains("rec") || el.classList.contains("recording")) ? el : (listenEl === el ? null : listenEl); };
      new MutationObserver(upd).observe(el, { attributes: true, attributeFilter: ["class"] });
      upd();
    }
  }

  // تغيّر المظهر (زر الحاسبة أو إعداد الجهاز)
  new MutationObserver(() => requestAnimationFrame(readColors))
    .observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "class"] });
  matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change", () => requestAnimationFrame(readColors));

  /* ---------- الواجهة العامة ---------- */
  function burst(x, y, n = 14, power = 3, life = 700) {
    if (reduce) return;
    for (let i = 0; i < n; i++) {
      const a = Math.random() * Math.PI * 2, v = power * (0.4 + Math.random() * 0.8);
      sparks.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, g: 0.02, r: 1.2 + Math.random() * 1.8,
                    col: colors[Math.random() < 0.6 ? 0 : 1], life: life * (0.6 + Math.random() * 0.5), max: life });
    }
    start();
  }
  // احتفال الحفظ: نافورة من العنصر (أو منتصف الشاشة) + الجزيئات تندفع للخارج لحظة
  function celebrate(el) {
    if (reduce) return;
    let x = W / 2, y = H / 2;
    if (el && el.getBoundingClientRect) {
      const r = el.getBoundingClientRect();
      if (r.width) { x = r.left + r.width / 2; y = r.top + r.height / 2; }
    }
    for (let i = 0; i < 70; i++) {
      const a = -Math.PI / 2 + (Math.random() - 0.5) * 2.4, v = 3 + Math.random() * 6;
      sparks.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, g: 0.09, r: 1.4 + Math.random() * 2.4,
                    col: colors[i % 3 === 0 ? 1 : 0], life: 1300 + Math.random() * 700, max: 2000 });
    }
    for (const p of pts) {
      const dx = p.x - x, dy = p.y - y, d = Math.hypot(dx, dy) || 1;
      p.vx += (dx / d) * 2.2; p.vy += (dy / d) * 2.2;
    }
    start();
  }

  window.FX = {
    burst, celebrate,
    busy(on) { busy = !!on; },
    listen(el) { listenEl = el || null; },
  };

  readColors();
  resize();
  watchMic();
  if (reduce) drawStatic(); else start();
})();
