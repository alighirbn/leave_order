/* الأفاتار (طلب المستخدم 2026-11-28): شخصية بجانب خانة الجواب (الحاسبة) وفي بطاقة السؤال (الموبايل) تتفاعل مع المحادثة.
   الطبقات:
   - الحالة (data-state، تُحسب كل إطار بالأولوية): flash (happy/error) ← task (saving/printing) ← speaking ← listening
     ← bg (reading: قراءة صورة الكتاب) ← idle (انتهت) ← typing (تكتب) ← waiting (ينتظر جوابك) ← thinking.
   - المزاج (data-mood، من نص الرسالة، يبقى حتى جوابك): worried (تجاوز الرصيد)، surprised (العطلة الصيفية/تاريخ بعيد)، mourn (ذكرى وفاة)، joy (عيد/مولد).
   - الإيماءة (data-gesture، مؤقتة): nod (فهم جوابك)، confused (لم يفهم وأعاد السؤال)، wave (الترحيب)، snap (تصوير بالموبايل).
   الشخصية (robot/grad/owl) واللون يُختاران من زر 🎨 ويُحفظان بكل جهاز. */
(function () {
  const LABEL = {
    idle: "", waiting: "بانتظار جوابك", typing: "أتابع ما تكتب…", speaking: "أقرأ…", listening: "أسمعك…",
    thinking: "أفكّر…", saving: "أجهّز الملف…", printing: "أطبع…", reading: "أقرأ صورة الكتاب…", happy: "تم!", error: "حدثت مشكلة",
  };
  const MOOD_LABEL = { worried: "انتبه للرصيد", surprised: "تأكد من التاريخ", mourn: "", joy: "" };
  const CHARS = { robot: "روبوت", grad: "خرّيج", owl: "بومة" };
  const PALETTES = {
    auto: ["var(--accent, var(--brand, #2dd4a7))", "var(--accent-2, #38bdf8)"],
    teal: ["#2dd4a7", "#38bdf8"], blue: ["#60a5fa", "#6366f1"], purple: ["#a78bfa", "#ec4899"],
    orange: ["#fb923c", "#facc15"], green: ["#4ade80", "#15803d"],
  };
  const PAL_LABEL = { auto: "لون المظهر", teal: "فيروزي", blue: "أزرق", purple: "بنفسجي", orange: "برتقالي", green: "أخضر" };

  // الوجه مشترك (العينان 48/72،51 والفم 60،66) فكل الحالات تعمل مع كل شخصية
  const FACE = `
    <g class="av-brows"><path class="av-brow l" d="M42 41q6-4 12 0"/><path class="av-brow r" d="M66 41q6-4 12 0"/></g>
    <g class="av-eyes">
      <g class="av-eye l"><ellipse class="av-pupil" rx="4.6" ry="5.6"/><circle class="av-glint" cx="1.6" cy="-2" r="1.4"/></g>
      <g class="av-eye r"><ellipse class="av-pupil" rx="4.6" ry="5.6"/><circle class="av-glint" cx="1.6" cy="-2" r="1.4"/></g>
    </g>
    <g class="av-happy-eyes"><path d="M43 52q5-6 10 0"/><path d="M67 52q5-6 10 0"/></g>
    <circle class="av-cheek" cx="40" cy="62" r="4"/><circle class="av-cheek" cx="80" cy="62" r="4"/>
    <path class="av-smile" d="M52 64q8 6 16 0"/>
    <path class="av-frown" d="M52 68q8-6 16 0"/>
    <path class="av-wavy" d="M52 67q2-2 4 0t4 0t4 0t4 0"/>
    <ellipse class="av-mouth" cx="60" cy="66" rx="6" ry="4"/>`;

  const CHAR_SVG = {
    robot: {
      body: `<path class="av-body" d="M22 124c0-22 17-34 38-34s38 12 38 34z"/>`,
      back: `<line class="av-antenna" x1="60" y1="18" x2="60" y2="8"/><circle class="av-bulb" cx="60" cy="7" r="4"/>`,
      head: `<rect class="av-skull" x="24" y="17" width="72" height="70" rx="30"/><rect class="av-face" x="32" y="29" width="56" height="48" rx="22"/>`,
      top: "",
    },
    grad: {
      body: `<path class="av-body" d="M20 124c0-22 18-34 40-34s40 12 40 34z"/><path class="av-collar" d="M48 92l12 14 12-14"/>`,
      back: `<circle class="av-ear" cx="27" cy="54" r="6"/><circle class="av-ear" cx="93" cy="54" r="6"/>`,
      head: `<rect class="av-skin" x="27" y="20" width="66" height="68" rx="31"/>
             <path class="av-hair" d="M27 46c0-20 14-28 33-28s33 8 33 28c-6-9-18-12-33-12s-27 3-33 12z"/>`,
      top: `<path class="av-cap-base" d="M40 18h40v10c-12 4-28 4-40 0z"/>
            <path class="av-cap-top" d="M60 4l40 13-40 13-40-13z"/>
            <path class="av-tassel" d="M60 17l30 6v12"/><circle class="av-bulb" cx="90" cy="37" r="3.4"/>`,
    },
    owl: {
      body: `<path class="av-body" d="M24 124c0-24 16-36 36-36s36 12 36 36z"/>
             <path class="av-feathers" d="M48 104l6 5 6-5 6 5 6-5M44 114l6 5 6-5 6 5 6-5 6 5"/>`,
      back: `<path class="av-tuft" d="M28 30l-4-20 18 12z"/><path class="av-tuft" d="M92 30l4-20-18 12z"/>`,
      head: `<rect class="av-skull" x="22" y="16" width="76" height="74" rx="34"/>
             <path class="av-face owl" d="M60 34c-8-8-30-6-30 14 0 16 14 26 30 26s30-10 30-26c0-20-22-22-30-14z"/>
             <circle class="av-disc" cx="48" cy="51" r="10.5"/><circle class="av-disc" cx="72" cy="51" r="10.5"/>
             <path class="av-beak" d="M56 58h8l-4 6z"/>`,
      top: `<circle class="av-bulb" cx="60" cy="22" r="0"/>`,
    },
  };

  function svgFor(ch) {
    const c = CHAR_SVG[ch] || CHAR_SVG.robot;
    return `
<svg viewBox="0 0 120 124" class="av-svg" aria-hidden="true">
  <defs><linearGradient id="avHead-${ch}" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="var(--av-a)"/><stop offset="1" stop-color="var(--av-b)"/></linearGradient></defs>
  <g class="av-rings"><circle cx="60" cy="52" r="40"/><circle cx="60" cy="52" r="40"/></g>
  <g class="av-zzz"><text x="94" y="24">z</text><text x="102" y="14">z</text></g>
  <g class="av-think"><circle cx="99" cy="20" r="9"/><circle cx="94" cy="20" r="1.8"/><circle cx="99" cy="20" r="1.8"/><circle cx="104" cy="20" r="1.8"/><circle cx="89" cy="32" r="3"/></g>
  <text class="av-q" x="98" y="30">؟</text>
  <g class="av-sparks"><path d="M14 22l2 5 5 2-5 2-2 5-2-5-5-2 5-2z"/><path d="M104 40l1.5 4 4 1.5-4 1.5-1.5 4-1.5-4-4-1.5 4-1.5z"/><path d="M98 8l1 3 3 1-3 1-1 3-1-3-3-1 3-1z"/></g>
  <g class="av-confetti"><rect x="16" y="10" width="4" height="7"/><rect x="34" y="2" width="4" height="7"/><rect x="86" y="4" width="4" height="7"/><rect x="104" y="14" width="4" height="7"/><rect x="8" y="34" width="4" height="7"/></g>
  <g class="av-body-g">${c.body}</g>
  <g class="av-head" style="--skull:url(#avHead-${ch})">${c.back}${c.head}${FACE}${c.top}</g>
  <g class="av-arm"><path d="M90 104q10-14 12-30"/><circle cx="102" cy="72" r="6"/></g>
  <g class="av-waves"><path d="M100 46q5 6 0 12"/><path d="M106 42q8 10 0 20"/><path d="M20 46q-5 6 0 12"/><path d="M14 42q-8 10 0 20"/></g>
  <g class="av-doc"><rect x="38" y="78" width="44" height="40" rx="4"/>
    <line x1="45" y1="88" x2="75" y2="88"/><line x1="45" y1="95" x2="75" y2="95"/><line x1="45" y1="102" x2="75" y2="102"/><line x1="45" y1="109" x2="64" y2="109"/></g>
  <g class="av-mag"><circle cx="0" cy="0" r="8"/><line x1="6" y1="6" x2="13" y2="13"/></g>
  <g class="av-printer"><rect class="av-paper" x="44" y="86" width="32" height="24" rx="2"/>
    <rect class="av-pbody" x="30" y="98" width="60" height="22" rx="6"/><circle class="av-led" cx="80" cy="109" r="2.4"/></g>
  <circle class="av-flashlight" cx="60" cy="56" r="56"/>
</svg>`;
  }

  let root, svgBox, cap, hooks = {};
  let task = null, bg = null, flashState = null, flashTimer = 0, gestTimer = 0, mood = null;
  let typingAt = 0, pendingNod = false, mic = 0, micAt = 0, cur = "";
  let ctx = null, analyser = null, buf = null, level = 0;
  const eye = { x: 0, y: 0, tx: 0, ty: 0 };
  let px = null, py = null;
  const pref = { char: "robot", color: "auto", off: false, mode: "3d", size: 0 };
  let r3d = null;                                   // عارض ثلاثي الأبعاد (avatar3d.js) إذا اشتغل WebGL
  const SIZE_MIN = 56, SIZE_MAX = 280;

  function load() {
    try {
      pref.char = CHARS[localStorage.getItem("avatar.char")] ? localStorage.getItem("avatar.char") : "robot";
      pref.color = PALETTES[localStorage.getItem("avatar.color")] ? localStorage.getItem("avatar.color") : "auto";
      pref.off = localStorage.getItem("avatar.off") === "1";
      pref.mode = localStorage.getItem("avatar.mode") === "2d" ? "2d" : "3d";
      pref.size = +localStorage.getItem("avatar.size") || 0;
    } catch {}
  }
  function save(k, v) { try { localStorage.setItem("avatar." + k, v); } catch {} }

  function render() {
    svgBox.innerHTML = svgFor(pref.char);
    root.dataset.char = pref.char;
    const [a, b] = PALETTES[pref.color];
    root.style.setProperty("--av-a", a);
    root.style.setProperty("--av-b", b);
    cur = "";
    const on3d = !!r3d && pref.mode === "3d";
    root.classList.toggle("is3d", on3d);
    if (on3d) {                                    // الألوان الفعلية (var() محسوبة) للمواد ثلاثية الأبعاد
      const cs = getComputedStyle(root);
      r3d.build(pref.char, cs.getPropertyValue("--av-a").trim() || "#2dd4a7", cs.getPropertyValue("--av-b").trim() || "#38bdf8");
    } else if (r3d) r3d.hide();
  }

  // الحجم: عجلة الماوس فوقه، أو سحب الزاوية، أو قرص بإصبعين (الموبايل). يُحفظ بكل جهاز
  function setSize(px, keep) {
    const def = root.classList.contains("m") ? 72 : 92;
    let max = SIZE_MAX;
    const box = root.classList.contains("m") ? null : root.parentElement;
    if (box && box.clientWidth) max = Math.min(max, Math.floor(box.clientWidth * 0.3));     // = 30cqi في avatar.css
    if (root.classList.contains("m")) max = Math.min(max, Math.floor(innerWidth * 0.42));
    pref.size = Math.round(Math.max(SIZE_MIN, Math.min(max, px || def)));
    document.documentElement.style.setProperty("--av-size", pref.size + "px");
    if (!keep) save("size", String(pref.size));
  }

  function sizing() {
    root.addEventListener("wheel", (e) => {
      if (root.classList.contains("off")) return;
      e.preventDefault();
      setSize(pref.size * (1 - Math.max(-0.25, Math.min(0.25, e.deltaY * 0.0012))));
    }, { passive: false });
    const grip = root.querySelector(".av-grip");
    grip.addEventListener("pointerdown", (e) => {
      e.preventDefault(); e.stopPropagation();
      grip.setPointerCapture(e.pointerId);
      const x0 = e.clientX, y0 = e.clientY, s0 = pref.size;
      const rtl = getComputedStyle(root).direction === "rtl";
      const move = (ev) => {
        // الزاوية في جهة نهاية السطر (يسار الأفاتار بالعربي): السحب للخارج يكبّر
        const dx = (ev.clientX - x0) * (rtl ? -1 : 1), dy = y0 - ev.clientY;
        setSize(s0 + Math.max(dx, dy));
      };
      const up = () => { grip.removeEventListener("pointermove", move); grip.removeEventListener("pointerup", up); justDragged = performance.now(); };
      grip.addEventListener("pointermove", move);
      grip.addEventListener("pointerup", up);
    });
    grip.addEventListener("click", (e) => e.stopPropagation());
    const pts = new Map();
    let d0 = 0, s0 = 0;
    root.addEventListener("pointerdown", (e) => { if (e.pointerType === "touch") pts.set(e.pointerId, e); });
    root.addEventListener("pointermove", (e) => {
      if (!pts.has(e.pointerId)) return;
      pts.set(e.pointerId, e);
      if (pts.size !== 2) return;
      const [a, b] = [...pts.values()];
      const d = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
      if (!d0) { d0 = d; s0 = pref.size; return; }
      setSize(s0 * d / d0);
      justDragged = performance.now();
    });
    const end = (e) => { pts.delete(e.pointerId); if (pts.size < 2) d0 = 0; };
    root.addEventListener("pointerup", end);
    root.addEventListener("pointercancel", end);
  }
  let justDragged = 0;

  function mount() {
    root = document.getElementById("assistantAvatar");
    if (!root) return;
    load();
    root.innerHTML = '<div class="av-stage"><div class="av-flat"></div><div class="av-3d"></div></div><div class="av-cap" aria-live="polite"></div>' +
      '<span class="av-grip" title="اسحب لتكبير الأفاتار أو تصغيره (أو عجلة الماوس فوقه)">⤡</span>' +
      '<button type="button" class="av-btn av-hide" title="إخفاء الأفاتار" aria-label="إخفاء الأفاتار">×</button>' +
      '<button type="button" class="av-btn av-gear" title="الشخصية واللون" aria-label="الشخصية واللون">🎨</button>' +
      '<div class="av-menu" hidden></div>';
    svgBox = root.querySelector(".av-flat");
    setSize(pref.size, true);
    sizing();
    cap = root.querySelector(".av-cap");
    render();
    buildMenu();
    root.querySelector(".av-hide").addEventListener("click", (e) => { e.stopPropagation(); setOff(true); });
    root.querySelector(".av-gear").addEventListener("click", (e) => { e.stopPropagation(); toggleMenu(); });
    root.addEventListener("click", () => {
      if (performance.now() - justDragged < 350) return;      // نهاية سحب/قرص، لا نقرة
      if (root.classList.contains("off")) setOff(false);
      else gesture("wave", 1600);
    });
    document.addEventListener("click", (e) => { if (!root.contains(e.target)) toggleMenu(false); });
    setOff(pref.off);
    document.addEventListener("pointermove", (e) => { px = e.clientX; py = e.clientY; }, { passive: true });
    document.addEventListener("pointerdown", () => { if (ctx && ctx.state === "suspended") ctx.resume().catch(() => {}); });
    requestAnimationFrame(loop);
    scheduleBlink();
  }

  function buildMenu() {
    const m = root.querySelector(".av-menu");
    m.innerHTML = '<div class="av-menu-h">الشخصية</div><div class="av-chars"></div><div class="av-menu-h">اللون</div><div class="av-pals"></div>' +
      '<div class="av-menu-h">الشكل</div><div class="av-modes"></div>' +
      '<div class="av-menu-h">الحجم</div><div class="av-sizes"><button type="button" data-d="-1">－ أصغر</button><button type="button" data-d="0">الافتراضي</button><button type="button" data-d="1">＋ أكبر</button></div>';
    [["3d", "ثلاثي الأبعاد"], ["2d", "مسطّح"]].forEach(([id, name]) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "av-mode" + (id === pref.mode ? " on" : "");
      b.textContent = name + (id === "3d" && !r3d ? " (غير متاح)" : "");
      b.disabled = id === "3d" && !r3d;
      b.addEventListener("click", () => { pref.mode = id; save("mode", id); render(); buildMenu(); toggleMenu(true); });
      m.querySelector(".av-modes").appendChild(b);
    });
    m.querySelectorAll(".av-sizes button").forEach((b) => b.addEventListener("click", () => {
      const d = +b.dataset.d;
      setSize(d ? pref.size * (d > 0 ? 1.2 : 1 / 1.2) : 0);
    }));
    m.addEventListener("click", (e) => e.stopPropagation());
    Object.entries(CHARS).forEach(([id, name]) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "av-char" + (id === pref.char ? " on" : "");
      b.innerHTML = svgFor(id) + `<span>${name}</span>`;
      b.addEventListener("click", () => { pref.char = id; save("char", id); render(); buildMenu(); toggleMenu(true); gesture("wave", 1400); });
      m.querySelector(".av-chars").appendChild(b);
    });
    Object.entries(PALETTES).forEach(([id, [a, b2]]) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "av-pal" + (id === pref.color ? " on" : "");
      b.title = PAL_LABEL[id];
      b.style.background = `linear-gradient(135deg, ${a}, ${b2})`;
      b.addEventListener("click", () => { pref.color = id; save("color", id); render(); buildMenu(); toggleMenu(true); });
      m.querySelector(".av-pals").appendChild(b);
    });
  }

  function toggleMenu(open) {
    const m = root && root.querySelector(".av-menu");
    if (!m) return;
    m.hidden = open === undefined ? !m.hidden : !open;
  }

  function setOff(off) {
    pref.off = off;
    root.classList.toggle("off", off);
    root.title = off ? "إظهار الأفاتار" : "";
    if (off) toggleMenu(false);
    save("off", off ? "1" : "0");
  }

  function state() {
    if (flashState) return flashState;
    if (task) return task;
    const h = hooks;
    if (h.isSpeaking && h.isSpeaking()) return "speaking";
    if (h.isListening && h.isListening()) return "listening";
    if (bg) return bg;
    if (h.isEnded && h.isEnded()) return "idle";
    if (h.isAwaiting && h.isAwaiting()) return performance.now() - typingAt < 1400 ? "typing" : "waiting";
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


  /* حلقة خفيفة (شكوى المستخدم 2026-11-28: صار التعرف على الصوت بطيئاً ولا يكتب في المربع أثناء الكلام):
     كانت تكتب 4 متغيّرات CSS وتقيس العنصر كل إطار، والعارض 3D يقرأها بـ getComputedStyle كل إطار ← إعادة حساب
     التنسيق والتخطيط باستمرار على نفس الخيط الذي يستقبل نتائج Google. الآن: القيم في live (يقرأها 3D مباشرة)،
     ومتغيّرات CSS للمسطّح فقط وعند التغيّر، والقياس كل 300 م.ث، و15 إطاراً بالثانية تكفي العينين والدوائر. */
  const live = { ex: 0, ey: 0, mouth: 0.15, mic: 0 };
  const last = {};
  let rect = null, rectAt = 0, lastT = 0;
  function setVar(k, v, unit = "") {
    if (last[k] === v) return;
    last[k] = v;
    root.style.setProperty(k, v + unit);
  }
  function loop(t) {
    requestAnimationFrame(loop);
    if (!root || root.classList.contains("off") || document.hidden) return;
    const st = state();
    const speaking = st === "speaking";
    if (!speaking && t - lastT < 66) return;               // ~15 إطاراً (الفم أثناء القراءة بكل الإطارات)
    lastT = t;
    if (st !== cur) {
      cur = st;
      root.dataset.state = st;
    }
    const want = (st === "waiting" || st === "typing") && mood && MOOD_LABEL[mood] ? MOOD_LABEL[mood] : (LABEL[st] || "");
    if (cap.textContent !== want) cap.textContent = want;
    const big = !!(hooks.isFresh && hooks.isFresh()) && st !== "idle";
    if (root.classList.contains("big") !== big) root.classList.toggle("big", big);
    // العينان
    if (!rect || t - rectAt > 300) { rect = root.getBoundingClientRect(); rectAt = t; }
    let d = null;
    if (st === "thinking") { eye.tx = -1.6; eye.ty = -2.4; }
    else if (st === "saving" || st === "printing" || st === "reading" || mood === "mourn") { eye.tx = 0; eye.ty = 2.6; }
    else if (st === "typing" && hooks.inputEl && hooks.inputEl()) d = lookAt(hooks.inputEl());
    else if (px != null) d = [px - (rect.left + rect.width / 2), py - (rect.top + rect.height * 0.4)];
    if (d) {
      const n = Math.hypot(d[0], d[1]) || 1, k = Math.min(1, n / 260);
      eye.tx = (d[0] / n) * 2.4 * k; eye.ty = (d[1] / n) * 2.4 * k;
    }
    eye.x += (eye.tx - eye.x) * 0.35; eye.y += (eye.ty - eye.y) * 0.35;
    // الفم: مستوى صوت القراءة الحقيقي (Piper)، وإلا حركة تقريبية (صوت المتصفح)
    let target = 0;
    if (speaking) target = analyser ? readLevel() : 0.35 + 0.35 * Math.abs(Math.sin(t / 95)) * Math.abs(Math.sin(t / 37));
    level += (target - level) * (target > level ? 0.55 : 0.25);
    if (performance.now() - micAt > 400) mic *= 0.8;
    live.ex = eye.x; live.ey = eye.y; live.mouth = 0.15 + level * 1.25; live.mic = mic;
    if (!root.classList.contains("is3d")) {                // المسطّح فقط يحتاج متغيّرات CSS
      setVar("--ex", eye.x.toFixed(1), "px");
      setVar("--ey", eye.y.toFixed(1), "px");
      setVar("--mouth", live.mouth.toFixed(2));
      setVar("--mic", mic.toFixed(2));
    }
  }

  function lookAt(el) {
    const t = el.getBoundingClientRect();
    return [t.left + t.width / 2 - (rect.left + rect.width / 2), t.top + t.height / 2 - (rect.top + rect.height * 0.4)];
  }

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
      if (ctx.state !== "running") { ctx.resume().catch(() => {}); return; }   // يُسمع مباشرة بلا تحريك الفم
      ctx.createMediaElementSource(audio).connect(analyser);
    } catch { /* الصوت يعمل بلا تحريك الفم */ }
  }

  function flash(s, ms = 2400) {
    flashState = s;
    clearTimeout(flashTimer);
    flashTimer = setTimeout(() => { flashState = null; }, ms);
  }

  function gesture(g, ms = 1000) {
    if (!root) return;
    root.dataset.gesture = "";
    void root.offsetWidth;                         // يعيد الحركة إذا تكررت
    root.dataset.gesture = g;
    clearTimeout(gestTimer);
    gestTimer = setTimeout(() => { root.dataset.gesture = ""; }, ms);
  }

  function setMood(m) {
    mood = m || null;
    if (root) root.dataset.mood = mood || "";
  }

  // نص رسالة المساعد ← إيماءة ومزاج (الحاسبة والموبايل بنفس القواعد)
  const CONFUSED = /^(ما فهمت|ما سمعت|قل[:،]? |قل نعم أو لا|اختر رقماً|الرقم من|الأرقام من|رقم غير|هذا التاريخ غير|السنة غير|أدخل اسم)/;
  function react(text) {
    text = String(text || "").trim();
    if (!text) return;
    if (CONFUSED.test(text)) { pendingNod = false; gesture("confused", 1800); return; }
    if (pendingNod) { pendingNod = false; gesture("nod", 900); }
    if (/صباح الخير|مساء الخير|أهلاً بك|اهلا بك/.test(text)) gesture("wave", 3400);
    if (/عظّم الله|عظم الله|ذكرى (استشهاد|وفاة|شهادة)/.test(text)) setMood("mourn");
    else if (/نبارك لكم|عيد .{0,12}مبارك|ذكرى (ولادة|مولد)/.test(text)) { setMood("joy"); }
    if (/أكثر من الرصيد|تتجاوز الرصيد|تجاوز الرصيد|بنصف راتب|تتجاوز سقوف/.test(text)) setMood("worried");
    else if (/العطلة الصيفية|بعيد عن اليوم/.test(text)) setMood("surprised");
    if (/جارٍ الطباعة|جار الطباعة/.test(text)) task = "printing";
    else if (/تمت الطباعة|انرسل للطابعة/.test(text)) { task = null; flash("happy"); }
    else if (/^تعذر|تعذرت/.test(text)) { task = null; flash("error"); }
  }

  window.Avatar = {
    bind(h) { hooks = h || {}; },
    task(s) { task = s || null; },
    bg(s) { bg = s || null; },
    flash, gesture, react, attachAudio,
    _svg: svgFor, _palettes: PALETTES,                 // للمعاينة والاختبار
    _root: () => root,
    _live: live,                                      // للعارض 3D: بلا قراءة CSS
    // avatar3d.js يسجّل نفسه هنا عند نجاح WebGL ← يصير الشكل الافتراضي ثلاثي الأبعاد
    _attach3d(api) { r3d = api; if (root) { render(); buildMenu(); } },
    setSize: (px) => root && setSize(px),
    mood: setMood,
    answered() { pendingNod = true; setMood(null); },
    typing() { typingAt = performance.now(); },
    micLevel(v) { mic = Math.max(mic * 0.6, Math.min(1, v)); micAt = performance.now(); },
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
  else mount();
})();
