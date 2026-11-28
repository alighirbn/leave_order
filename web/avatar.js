/* الأفاتار (طلب المستخدم 2026-11-28): شخصية بجانب خانة الجواب تتفاعل مع حالة المحادثة.
   الحالات بالأولوية: مؤقتة (happy/error) ← مهمة (printing/saving) ← speaking (القراءة) ← listening (المايك)
   ← thinking (المساعد يجهّز الرد) ← waiting (ينتظر جوابك) ← idle (لا محادثة).
   app.js يربطه بـ Avatar.bind({...})، ويبلّغ المهام بـ Avatar.task() والنتائج بـ Avatar.flash()،
   ويمرّر صوت القراءة بـ Avatar.attachAudio(audio) فيتحرك الفم بمستوى الصوت الحقيقي. */
(function () {
  const LABEL = {
    idle: "", waiting: "بانتظار جوابك", speaking: "أقرأ…", listening: "أسمعك…", thinking: "أفكّر…",
    saving: "أجهّز الملف…", printing: "أطبع…", happy: "تم!", error: "حدثت مشكلة",
  };
  const SVG = `
<svg viewBox="0 0 120 124" class="av-svg" aria-hidden="true">
  <defs>
    <linearGradient id="avHead" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="var(--av-a)"/><stop offset="1" stop-color="var(--av-b)"/>
    </linearGradient>
  </defs>
  <g class="av-rings"><circle cx="60" cy="52" r="40"/><circle cx="60" cy="52" r="40"/></g>
  <g class="av-zzz"><text x="94" y="24">z</text><text x="102" y="14">z</text></g>
  <g class="av-think"><circle cx="98" cy="20" r="9"/><circle cx="93" cy="20" r="1.8"/><circle cx="98" cy="20" r="1.8"/><circle cx="103" cy="20" r="1.8"/><circle cx="88" cy="32" r="3"/></g>
  <g class="av-sparks"><path d="M14 22l2 5 5 2-5 2-2 5-2-5-5-2 5-2z"/><path d="M104 40l1.5 4 4 1.5-4 1.5-1.5 4-1.5-4-4-1.5 4-1.5z"/><path d="M98 8l1 3 3 1-3 1-1 3-1-3-3-1 3-1z"/></g>
  <path class="av-body" d="M22 124c0-22 17-34 38-34s38 12 38 34z"/>
  <g class="av-head">
    <line class="av-antenna" x1="60" y1="18" x2="60" y2="8"/><circle class="av-bulb" cx="60" cy="7" r="4"/>
    <rect class="av-skull" x="24" y="17" width="72" height="70" rx="30"/>
    <rect class="av-face" x="32" y="29" width="56" height="48" rx="22"/>
    <g class="av-brows"><path class="av-brow l" d="M42 41q6-4 12 0"/><path class="av-brow r" d="M66 41q6-4 12 0"/></g>
    <g class="av-eyes">
      <g class="av-eye l" transform="translate(48 51)"><ellipse class="av-pupil" rx="4.6" ry="5.6"/><circle class="av-glint" cx="1.6" cy="-2" r="1.4"/></g>
      <g class="av-eye r" transform="translate(72 51)"><ellipse class="av-pupil" rx="4.6" ry="5.6"/><circle class="av-glint" cx="1.6" cy="-2" r="1.4"/></g>
    </g>
    <g class="av-happy-eyes"><path d="M43 52q5-6 10 0"/><path d="M67 52q5-6 10 0"/></g>
    <circle class="av-cheek" cx="40" cy="62" r="4"/><circle class="av-cheek" cx="80" cy="62" r="4"/>
    <path class="av-smile" d="M52 64q8 6 16 0"/>
    <path class="av-frown" d="M52 68q8-6 16 0"/>
    <ellipse class="av-mouth" cx="60" cy="66" rx="6" ry="4"/>
  </g>
  <g class="av-waves"><path d="M100 46q5 6 0 12"/><path d="M106 42q8 10 0 20"/><path d="M20 46q-5 6 0 12"/><path d="M14 42q-8 10 0 20"/></g>
  <g class="av-doc">
    <rect x="38" y="78" width="44" height="40" rx="4"/>
    <line x1="45" y1="88" x2="75" y2="88"/><line x1="45" y1="95" x2="75" y2="95"/><line x1="45" y1="102" x2="75" y2="102"/><line x1="45" y1="109" x2="64" y2="109"/>
  </g>
  <g class="av-printer">
    <rect class="av-paper" x="44" y="86" width="32" height="24" rx="2"/>
    <rect class="av-pbody" x="30" y="98" width="60" height="22" rx="6"/>
    <circle class="av-led" cx="80" cy="109" r="2.4"/>
  </g>
</svg>`;

  let root, cap, hooks = {}, task = null, flashState = null, flashTimer = 0, cur = "";
  let ctx = null, analyser = null, buf = null, level = 0;
  const eye = { x: 0, y: 0, tx: 0, ty: 0 };
  let px = null, py = null;

  function mount() {
    root = document.getElementById("assistantAvatar");
    if (!root) return false;
    root.innerHTML = SVG + '<div class="av-cap" aria-live="polite"></div>' +
      '<button type="button" class="av-hide" title="إخفاء الأفاتار" aria-label="إخفاء الأفاتار">×</button>';
    cap = root.querySelector(".av-cap");
    root.querySelector(".av-hide").addEventListener("click", (e) => { e.stopPropagation(); setOff(true); });
    root.addEventListener("click", () => { if (root.classList.contains("off")) setOff(false); else flash("happy", 900); });
    let off = false;
    try { off = localStorage.getItem("avatar.off") === "1"; } catch {}
    setOff(off, true);
    document.addEventListener("pointermove", (e) => { px = e.clientX; py = e.clientY; }, { passive: true });
    document.addEventListener("pointerdown", () => { if (ctx && ctx.state === "suspended") ctx.resume().catch(() => {}); });
    requestAnimationFrame(loop);
    scheduleBlink();
    return true;
  }

  function setOff(off, quiet) {
    root.classList.toggle("off", off);
    root.title = off ? "إظهار الأفاتار" : "";
    try { localStorage.setItem("avatar.off", off ? "1" : "0"); } catch {}
  }

  function state() {
    if (flashState) return flashState;
    if (task) return task;
    const h = hooks;
    if (h.isSpeaking && h.isSpeaking()) return "speaking";
    if (h.isListening && h.isListening()) return "listening";
    if (h.isEnded && h.isEnded()) return "idle";
    if (h.isAwaiting && h.isAwaiting()) return "waiting";
    if (h.isBusy && h.isBusy()) return "thinking";
    return "idle";
  }

  function scheduleBlink() {
    setTimeout(() => {
      if (root && !document.hidden) {
        root.classList.add("blink");
        setTimeout(() => root.classList.remove("blink"), 150);
      }
      scheduleBlink();
    }, 2200 + Math.random() * 3200);
  }

  function readLevel() {
    if (!analyser) return 0;
    analyser.getByteTimeDomainData(buf);
    let s = 0;
    for (let i = 0; i < buf.length; i++) { const v = (buf[i] - 128) / 128; s += v * v; }
    return Math.min(1, Math.sqrt(s / buf.length) * 5);
  }

  function loop(t) {
    requestAnimationFrame(loop);
    if (!root || root.classList.contains("off") || document.hidden) return;
    const st = state();
    if (st !== cur) {
      cur = st;
      root.dataset.state = st;
      cap.textContent = LABEL[st] || "";
    }
    // العينان: تتبع المؤشر أثناء الانتظار، وتنظر للأعلى عند التفكير، وللورقة عند التجهيز والطباعة
    if (st === "thinking") { eye.tx = -1.6; eye.ty = -2.4; }
    else if (st === "saving" || st === "printing") { eye.tx = 0; eye.ty = 2.6; }
    else if (px != null) {
      const r = root.getBoundingClientRect();
      const dx = px - (r.left + r.width / 2), dy = py - (r.top + r.height * 0.4);
      const d = Math.hypot(dx, dy) || 1, k = Math.min(1, d / 260);
      eye.tx = (dx / d) * 2.4 * k; eye.ty = (dy / d) * 2.4 * k;
    }
    eye.x += (eye.tx - eye.x) * 0.15; eye.y += (eye.ty - eye.y) * 0.15;
    root.style.setProperty("--ex", eye.x.toFixed(2) + "px");
    root.style.setProperty("--ey", eye.y.toFixed(2) + "px");
    // الفم: مستوى الصوت الحقيقي (Piper)، وإلا حركة تقريبية (صوت المتصفح)
    let target = 0;
    if (st === "speaking") {
      target = analyser ? readLevel() : 0.35 + 0.35 * Math.abs(Math.sin(t / 95)) * Math.abs(Math.sin(t / 37));
    }
    level += (target - level) * (target > level ? 0.55 : 0.25);
    root.style.setProperty("--mouth", (0.15 + level * 1.25).toFixed(3));
  }

  // صوت القراءة يمر على محلّل حتى يتحرك الفم معه. فقط إذا كان AudioContext شغالاً (وإلا يُسمع الصوت مباشرة)
  function attachAudio(audio) {
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC || !audio) return;
      if (!ctx) {
        ctx = new AC();
        analyser = ctx.createAnalyser();
        analyser.fftSize = 512;
        buf = new Uint8Array(analyser.fftSize);
        analyser.connect(ctx.destination);
      }
      if (ctx.state !== "running") { ctx.resume().catch(() => {}); return; }
      ctx.createMediaElementSource(audio).connect(analyser);
    } catch { /* الصوت يبقى يعمل بلا تحريك الفم */ }
  }

  function flash(s, ms = 2400) {
    flashState = s;
    clearTimeout(flashTimer);
    flashTimer = setTimeout(() => { flashState = null; }, ms);
  }

  window.Avatar = {
    bind(h) { hooks = h || {}; },
    task(s) { task = s || null; },
    flash,
    attachAudio,
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
  else mount();
})();
