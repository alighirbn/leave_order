/* صفحة الموبايل: كاميرا الأوليات + الإجابة على سؤال الحاسبة الحالي. نفس جلسة الحوار المفتوحة على الحاسبة
   (أحداث /api/events)، والصور تُرسل إلى /api/photos فتُقرأ في الحاسبة وتظهر قيمها كأزرار «📷 …» على السؤال المناسب. */
(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  };
  const state = { since: 0, started: null, awaiting: false, ended: false, pending: [], cards: {}, qid: 0 };
  const MAX_SIDE = 2000;           // يكفي للقراءة، وأصغر بكثير من صورة الكاميرا (4–8 MB)

  function setStatus(text, cls) {
    $("#statusText").textContent = text;
    $("#dot").className = "dot " + (cls || "");
  }

  let toastTimer = 0;
  function toast(text) {
    const t = $("#toast");
    t.textContent = text;
    t.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove("show"), 3200);
  }

  const buzz = (ms) => { try { navigator.vibrate && navigator.vibrate(ms); } catch {} };

  // الشاشة تبقى مضاءة ما دامت الصفحة ظاهرة (الموبايل بيدك أثناء الأمر)
  let wake = null;
  async function keepAwake() {
    try { if ("wakeLock" in navigator && !document.hidden) wake = await navigator.wakeLock.request("screen"); } catch {}
  }
  document.addEventListener("visibilitychange", () => { if (!document.hidden) keepAwake(); });
  keepAwake();

  // الشريط السفلي ثابت وارتفاعه يتغير (سطر حالة المايك، الكيبورد، حجم الخط): مسافة أسفل الصفحة بقدره
  // حتى لا يغطي آخر الأزرار (كان «بيانات الموظف» يظهر نصفه بمسافة ثابتة 185px)
  function fitDock() {
    const d = document.querySelector(".dock");
    if (d) document.body.style.paddingBottom = (d.getBoundingClientRect().height + 16) + "px";
  }
  if (window.ResizeObserver) new ResizeObserver(fitDock).observe(document.querySelector(".dock"));
  window.addEventListener("resize", fitDock);
  fitDock();

  /* ---------------- السؤال الحالي ---------------- */
  // الخيارات: قيم «📷» من صورة الكتاب أولاً وبعرض كامل، والمرقّمة بشارة رقمها، وعمودان إذا كانت قصيرة
  function showQuestion(text, options) {
    const q = $("#question");
    if (q.textContent !== (text || "بانتظار سؤال من الحاسبة…")) {   // سؤال جديد: يدخل بحركة ناعمة
      q.classList.remove("swap"); void q.offsetWidth; q.classList.add("swap");
    }
    q.textContent = text || "بانتظار سؤال من الحاسبة…";
    q.classList.toggle("wait", !text);
    const box = $("#opts");
    box.innerHTML = "";
    const list = [...(options || [])].sort((a, b) =>
      (String(b.label || "").startsWith("📷") ? 1 : 0) - (String(a.label || "").startsWith("📷") ? 1 : 0));
    const longest = Math.max(0, ...list.map((o) => String(o.label || o.value).length));
    box.classList.toggle("one", list.length <= 3 || longest > 24);
    let group = null;
    list.forEach((o) => {
      if (o.group && o.group !== group) {              // عنوان مجموعة (قائمة أنواع الأوامر)
        group = o.group;
        box.appendChild(el("div", "opt-group", group));
      }
      const label = String(o.label || o.value);
      const b = el("button", "opt");
      b.type = "button";
      b.style.animationDelay = `${Math.min(box.querySelectorAll(".opt").length, 12) * 20}ms`;   // موجة متتابعة
      if (label.startsWith("📷")) b.classList.add("photo", "wide");
      else if (label.length > 26) b.classList.add("wide");
      if (/^(إلغاء|الغاء)$/.test(label)) b.classList.add("danger");
      if (/^\d+$/.test(String(o.value)) && String(o.value) !== label) b.appendChild(el("span", "n", String(o.value)));
      b.appendChild(el("span", null, label));
      if (window.OptFilter) OptFilter.tag(b, label, o.value);
      b.addEventListener("click", () => { buzz(15); send(String(o.value)); });
      box.appendChild(b);
    });
    if (state.inPreview) {               // معاينة الأمر: تعديل بيانات الموظف قبل الاعتماد
      const b = el("button", "opt person-btn", "✎ بيانات الموظف");
      b.type = "button";
      b.addEventListener("click", () => { buzz(15); openPerson(); });
      box.appendChild(b);
    }
    filterOpts();
    refresh();
  }

  // الكتابة في الخانة تفلتر القوائم الطويلة (الأماكن، الأنواع): optfilter.js
  function filterOpts() {
    if (window.OptFilter) OptFilter.apply($("#opts"), $("#input").value, ".opt:not(.person-btn)", ".opt-group");
  }
  $("#input").addEventListener("input", filterOpts);
  $("#input").addEventListener("input", () => { if (window.Avatar) Avatar.typing(); });
  if (window.Avatar) Avatar.bind({                   // الأفاتار: نفس حالات الحاسبة (بلا قراءة صوتية هنا)
    isListening: () => $("#micBtn").classList.contains("rec"),
    isAwaiting: () => state.awaiting && !state.ended,
    isBusy: () => !state.awaiting && !state.ended && !!state.answered,
    isEnded: () => !!state.ended,
    inputEl: () => $("#input"),
  });

  function showAnswer(text) {
    const a = $("#lastAnswer");
    a.hidden = !text;
    a.innerHTML = "";
    if (text) a.append(document.createTextNode("جوابك: "), el("b", null, text));
  }

  function setAwaiting(on) {
    const fresh = on && !state.awaiting;
    if (fresh) { state.qid++; autoTries = 0; }      // سؤال جديد: تسجيل لسؤال سابق يُهمل
    if (!on) micAbort();
    state.awaiting = on;
    window.FX && FX.busy(!on);
    refresh();
    if (fresh) autoListen();
  }

  function refresh() {
    const on = state.awaiting && !state.ended;
    $("#sendBtn").disabled = !on;
    document.querySelectorAll("#opts button:not(.end-new)").forEach((b) => { b.disabled = !on; });
    $("#micBtn").disabled = !on && !mic;
  }

  // ms: زمن التعرف على الصوت (من ضغط المايك حتى النص)، يُسجَّل بالخادم لمقارنة المحرّكين
  async function send(text, via = "phone", ms = null) {
    text = String(text || "").trim();
    if (!text || !state.awaiting) return;
    micAbort();
    state.awaiting = false;
    refresh();
    try {
      const r = await fetch("/api/input", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, via, ms }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok || d.ok === false) throw new Error(d.error || "تعذر الإرسال");
      $("#input").value = "";
      $("#input").blur();                  // يسد الكيبورد فيظهر السؤال الجاي
      $("#question").classList.add("wait");
    } catch (e) {
      state.awaiting = true;
      refresh();
      toast(e.message);
    }
  }

  $("#form").addEventListener("submit", (e) => {
    e.preventDefault();
    const pick = window.OptFilter ? OptFilter.picked($("#opts")) : null;   // مطابق واحد من القائمة المفلترة: رقمه
    send(pick || $("#input").value);
  });

  /* ---------------- المايك (يحتاج https) ----------------
     مثل الحاسبة: بوجود الإنترنت تعرّف Google عبر كروم (ar-IQ)، وبدونه أو عند فشله تسجيل يُرسل لـ whisper
     في الحاسبة (/api/transcribe). يتوقف وحده لما تسكت، والضغط أثناء الاستماع يوقفه ويرسل ما قيل. */
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const canRecord = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder);
  let mic = null;                  // {stop, abort}
  let googleDown = !navigator.onLine;
  let lang = "ar-IQ";
  window.addEventListener("online", () => { googleDown = false; });
  window.addEventListener("offline", () => { googleDown = true; });

  // محرك التعرف يختاره المستخدم (طلب 2026-11-27: Google بالموبايل أضعف من الحاسبة لأن أندرويد يستعمل نموذج الجهاز):
  // google = خدمة أندرويد/Google، pc = تسجيل يحوّله whisper في الحاسبة مع تلميح السؤال الحالي
  const store = {
    get(k, d) { try { return localStorage.getItem(k) || d; } catch { return d; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch {} },
  };
  let engine = store.get("m.engine", "google") === "pc" ? "pc" : "google";

  function drawEngine() {
    document.querySelectorAll(".engine [data-engine]").forEach((b) => {
      b.setAttribute("aria-checked", b.dataset.engine === engine ? "true" : "false");
    });
  }
  document.querySelectorAll(".engine [data-engine]").forEach((b) => b.addEventListener("click", () => {
    engine = b.dataset.engine;
    store.set("m.engine", engine);
    micAbort();
    drawEngine();
    toast(engine === "pc" ? "التعرف في الحاسبة (whisper)" : "التعرف بـ Google");
  }));
  drawEngine();

  // سطر الحالة فوق زر المايك: ماذا يحدث الآن، أو سبب عدم سماع الكلام
  function micNote(text) {
    const n = $("#micState");
    n.textContent = text || "";
    n.className = "mic-state" + (text ? " err" : "");
  }

  function micUi(on, label) {
    const b = $("#micBtn");
    const busy = on && /⏳/.test(label || "");
    b.classList.toggle("rec", on && !busy);
    b.classList.toggle("busy", busy);
    b.textContent = busy ? "⏳" : on ? "■" : "🎤";
    b.setAttribute("aria-label", on ? "إيقاف الاستماع" : "اضغط وتكلّم");
    const s = $("#micState");
    if (on) { s.textContent = (label || "أستمع…").replace(/^[🔴⏳]\s*/u, ""); s.className = "mic-state rec"; buzz(25); }
    else if (s.classList.contains("rec")) { s.textContent = ""; s.className = "mic-state"; }
    refresh();
  }

  function micAbort() {
    if (mic) { const m = mic; mic = null; m.abort(); micUi(false); }
  }

  function micStart() {
    if (!window.isSecureContext) {
      micNote("المايك يحتاج الرابط الآمن (https). امسح رمز QR من الحاسبة من جديد.");
      return;
    }
    micNote("");
    if (engine === "pc" && canRecord) return record();
    if (Recognition && navigator.onLine && !googleDown) return google();
    if (canRecord) return record();
    micNote("المتصفح لا يدعم المايك. استعمل كروم.");
  }

  $("#micBtn").addEventListener("click", () => {
    if (mic) { mic.stop(); return; }
    if (state.awaiting) micStart();
  });

  /* المايك التلقائي بالموبايل: يفتح وحده مع كل سؤال جديد (مثل زر الحاسبة)، ويعيد المحاولة مرتين
     إذا لم يسمع كلاماً. الكتابة في الخانة تسد المايك. يُطفئ تلقائي الحاسبة حتى لا يسمع المايكان معاً. */
  let auto = store.get("m.auto", "0") === "1";
  let autoTries = 0;
  const AUTO_RETRIES = 2;

  function drawAuto() { $("#autoBtn").setAttribute("aria-pressed", auto ? "true" : "false"); }

  function autoListen(delay = 500) {
    if (!auto) return;
    const q = state.qid;
    setTimeout(() => {
      if (auto && state.awaiting && !state.ended && !mic && state.qid === q && !document.hidden
          && document.activeElement !== $("#input")) micStart();
    }, delay);
  }

  // لم يُسمع كلام لنفس السؤال: يعيد الاستماع بحد AUTO_RETRIES ثم ينتظر ضغط الزر
  function autoRetry(q) {
    if (!auto || state.qid !== q || !state.awaiting) return;
    if (autoTries >= AUTO_RETRIES) { micNote("لم أسمع جواباً. اضغط 🎤 وتكلّم."); return; }
    autoTries++;
    autoListen(300);
  }

  function setAuto(on, quiet) {
    auto = on;
    store.set("m.auto", on ? "1" : "0");
    drawAuto();
    if (!on) { micAbort(); if (!quiet) toast("المايك التلقائي متوقف"); return; }
    autoTries = 0;
    if (pcUi.automic) togglePc("automic");          // مايكان معاً يسمعان نفس الكلام
    toast(pcUi.tts ? "المايك التلقائي يعمل. قراءة النصوص بالحاسبة شغّالة: قد يسمعها مايك الموبايل."
                   : "المايك التلقائي يعمل: تكلّم بعد كل سؤال");
    if (state.awaiting && !mic && !state.ended) micStart();     // ضغطة المستخدم: يبدأ فوراً
  }

  $("#autoBtn").addEventListener("click", () => { buzz(15); setAuto(!auto); });
  $("#input").addEventListener("focus", () => { if (mic) micAbort(); });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) micAbort(); else autoListen(300);
  });
  drawAuto();

  function micErrorText(e) {
    const n = (e && (e.name || e.error)) || "";
    if (/NotAllowed|SecurityError|not-allowed|service-not-allowed/.test(n))
      return "المايك ممنوع. اسمح له من أيقونة القفل بجانب العنوان (الأذونات ← الميكروفون).";
    if (/NotFound|audio-capture/.test(n)) return "ما لگيت مايك يشتغل.";
    if (/NotReadable/.test(n)) return "المايك مستخدم من تطبيق ثاني. سدّه وجرّب.";
    return "تعذر تشغيل المايك: " + ((e && e.message) || n);
  }

  function google() {
    const r = new Recognition();
    const myQ = state.qid;
    const t0 = performance.now();
    let done = false, toLocal = false, silent = false, heard = "";
    r.lang = lang;
    r.interimResults = true;
    r.continuous = false;
    r.maxAlternatives = 1;
    mic = { stop: () => { try { r.stop(); } catch {} }, abort: () => { done = true; try { r.abort(); } catch {} } };
    micUi(true, "أستمع… تكلّم الآن (Google)");
    r.onresult = (e) => {
      if (done || state.qid !== myQ) return;
      let text = "", final = false;
      for (let i = e.resultIndex; i < e.results.length; i++) {
        text += e.results[i][0].transcript;
        if (e.results[i].isFinal) final = true;
      }
      $("#input").value = text.trim();
      heard = text.trim();
      if (text.trim()) $("#micState").textContent = "«" + text.trim() + "»";
      if (final) {
        done = true;
        try { r.stop(); } catch {}
        const v = $("#input").value;
        if (v && state.awaiting && state.qid === myQ) send(v, "pgoogle", Math.round(performance.now() - t0));
      }
    };
    r.onerror = (e) => {
      if (e.error === "language-not-supported" && lang !== "ar-SA") { lang = "ar-SA"; toLocal = "retry"; return; }
      if (e.error === "network") { googleDown = true; toLocal = true; return; }
      if (e.error === "no-speech") { silent = true; micNote("لم أسمع صوتاً، جرّب مرة أخرى."); }
      else if (e.error !== "aborted") micNote(micErrorText(e));
    };
    r.onend = () => {
      mic = null;
      micUi(false);
      if (toLocal === "retry" && state.awaiting && state.qid === myQ) return google();
      if (toLocal && state.awaiting && state.qid === myQ && canRecord) {
        micNote("ما وصلت لـ Google: أكمل بالتعرف في الحاسبة. تكلم مرة ثانية.");
        return record();
      }
      // انتهت الجلسة بالنص المؤقت بلا نتيجة نهائية (الكلمات القصيرة): يُرسل إذا لم يُعدَّل ولم يتغيّر السؤال
      if (!done && heard && state.awaiting && state.qid === myQ && $("#input").value.trim() === heard) {
        done = true;
        return send(heard, "pgoogle", Math.round(performance.now() - t0));
      }
      if (silent || (!done && !$("#input").value.trim())) autoRetry(myQ);
    };
    try { r.start(); } catch (e) { mic = null; micUi(false); micNote(micErrorText(e)); }
  }

  async function record() {
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
    } catch (e) { micNote(micErrorText(e)); return; }
    const recorder = new MediaRecorder(stream);
    const chunks = [];
    const myQ = state.qid;
    const AC = window.AudioContext || window.webkitAudioContext;
    const ctx = AC ? new AC() : null;
    let analyser = null;
    if (ctx) {
      if (ctx.state === "suspended") { try { await ctx.resume(); } catch {} }
      if (ctx.state === "running") {
        analyser = ctx.createAnalyser();
        analyser.fftSize = 1024;
        ctx.createMediaStreamSource(stream).connect(analyser);
      }
    }
    const buf = new Float32Array(1024);
    const t0 = performance.now();
    let heard = false, lastLoud = t0, noise = 0, nNoise = 0, discard = false;
    // يتوقف وحده: 1.2 ث سكوت بعد الكلام، أو 8 ث بلا كلام، أو 20 ث كحد أقصى (نفس الحاسبة)
    const timer = setInterval(() => {
      const now = performance.now();
      if (analyser) {
        analyser.getFloatTimeDomainData(buf);
        let sum = 0;
        for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
        const rms = Math.sqrt(sum / buf.length);
        if (now - t0 < 300) { noise += rms; nNoise++; }
        const thr = Math.max(0.012, (nNoise ? noise / nNoise : 0) * 3);
        if (now - t0 >= 300 && rms > thr) { heard = true; lastLoud = now; }
      } else if (!heard) { heard = true; lastLoud = t0 + 4800; }
      if ((heard && now - lastLoud > 1200) || (!heard && now - t0 > 8000) || now - t0 > 20000) {
        try { recorder.stop(); } catch {}
      }
    }, 50);
    recorder.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
    recorder.onstop = async () => {
      clearInterval(timer);
      stream.getTracks().forEach((t) => t.stop());
      if (ctx) ctx.close().catch(() => {});
      if (mic === me) mic = null;
      micUi(false);
      if (discard || state.qid !== myQ) return;
      if (!heard) { micNote("لم أسمع كلاماً، جرّب مرة أخرى."); autoRetry(myQ); return; }
      micUi(true, "⏳ أحوّل الصوت لنص…");
      try {
        const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
        const res = await fetch("/api/transcribe", { method: "POST", headers: { "Content-Type": blob.type }, body: blob });
        const d = await res.json().catch(() => ({}));
        if (!res.ok || !d.ok) throw new Error(d.error || "تعذر تحويل الصوت لنص.");
        const text = (d.text || "").trim();
        if (!text) micNote("ما فهمت الكلام. أعد أو اكتب الجواب.");
        else if (state.awaiting && state.qid === myQ) {
          $("#input").value = text;
          send(text, "plocal", Math.round(performance.now() - t0));      // التسجيل + التحويل في الحاسبة
        }
      } catch (e) {
        micNote(e.message || "انقطع الاتصال بالحاسبة.");
      } finally {
        micUi(false);
      }
    };
    const me = { stop: () => { try { recorder.stop(); } catch {} },
                 abort: () => { discard = true; try { recorder.stop(); } catch {} } };
    mic = me;
    recorder.start(250);
    micUi(true, "أستمع (الحاسبة)… يتوقف وحده لما تسكت");
  }

  /* ---------------- الكاميرا ---------------- */
  async function shrink(file) {
    let src;
    try {
      src = await createImageBitmap(file, { imageOrientation: "from-image" });
    } catch {
      src = await new Promise((ok, bad) => {
        const img = new Image();
        img.onload = () => ok(img);
        img.onerror = bad;
        img.src = URL.createObjectURL(file);
      });
    }
    const w = src.width, h = src.height;
    const k = Math.min(1, MAX_SIDE / Math.max(w, h));
    const c = document.createElement("canvas");
    c.width = Math.round(w * k);
    c.height = Math.round(h * k);
    c.getContext("2d").drawImage(src, 0, 0, c.width, c.height);
    return c.toDataURL("image/jpeg", 0.85);
  }

  async function addFiles(files) {
    for (const f of files) {
      if (!f.type.startsWith("image/")) continue;
      if (state.pending.length >= 6) { toast("حتى 6 صور للكتاب الواحد."); break; }
      try {
        state.pending.push(await shrink(f));
      } catch {
        toast("تعذر فتح الصورة.");
      }
    }
    drawPending();
    if (state.pending.length) $("#tray").scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  // صور الكتاب قبل الإرسال: كل صورة بزر حذف، و«＋ صورة» لصفحة أخرى من نفس الكتاب
  function drawPending() {
    const t = $("#thumbs");
    t.innerHTML = "";
    state.pending.forEach((u, i) => {
      const box = el("div", "thumb");
      const img = el("img");
      img.src = u;
      img.alt = `صورة ${i + 1}`;
      const x = el("button", null, "✕");
      x.type = "button";
      x.setAttribute("aria-label", `حذف الصورة ${i + 1}`);
      x.addEventListener("click", () => { state.pending.splice(i, 1); drawPending(); });
      box.append(img, x);
      t.appendChild(box);
    });
    const n = state.pending.length;
    $("#tray").hidden = !n;
    $("#uploadBtn").textContent = `إرسال للقراءة (${n === 1 ? "صورة" : n === 2 ? "صورتان" : n + " صور"})`;
  }

  $("#camBtn").addEventListener("click", () => $("#camInput").click());
  $("#addPhotoBtn").addEventListener("click", () => $("#camInput").click());
  $("#galleryBtn").addEventListener("click", () => $("#galleryInput").click());
  $("#camInput").addEventListener("change", (e) => {
    if (e.target.files.length && window.Avatar) Avatar.gesture("snap", 600);    // فلاش الكاميرا
    addFiles([...e.target.files]); e.target.value = "";
  });
  $("#galleryInput").addEventListener("change", (e) => { addFiles([...e.target.files]); e.target.value = ""; });
  $("#clearBtn").addEventListener("click", () => { state.pending = []; drawPending(); });

  $("#uploadBtn").addEventListener("click", async () => {
    const btn = $("#uploadBtn");
    btn.disabled = true;
    btn.textContent = "جارٍ الإرسال…";
    try {
      const r = await fetch("/api/photos", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ images: state.pending, source: "phone" }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok || d.ok === false) throw new Error(d.error || "تعذر الإرسال");
      state.pending = [];
      buzz(20);
    } catch (e) {
      toast(e.message);
    }
    btn.disabled = false;
    drawPending();
  });

  /* ---------------- قراءة الصور ---------------- */
  function photoCard(ev) {
    let card = state.cards[ev.id];
    if (!card) {
      card = el("section", "card reading");
      state.cards[ev.id] = card;
      $("#readings").prepend(card);
    }
    card.innerHTML = "";
    const h = el("h2");
    if (ev.status === "reading") {
      h.append(el("span", "spin"), el("span", null, `جارٍ قراءة ${ev.count > 1 ? ev.count + " صور" : "الصورة"}…`));
      card.appendChild(h);
      return;
    }
    if (ev.status === "error") {
      card.append(el("h2", null, "📷 صورة الكتاب"), el("div", "err", ev.error || "تعذرت القراءة"));
      return;
    }
    h.textContent = "📷 قراءة الكتاب" + (ev.via === "windows" ? " (بلا إنترنت)" : "");
    card.appendChild(h);
    const dl = el("dl");
    (ev.rows || []).forEach((r) => dl.append(el("dt", null, r.label), el("dd", null, r.value)));
    card.appendChild(dl);
    (ev.warnings || []).forEach((w) => card.appendChild(el("div", "warn", "⚠ " + w)));
    if (ev.note) card.appendChild(el("p", "muted", ev.note));
    card.appendChild(el("p", "muted", "القيم تظهر كأزرار «📷» عند السؤال المناسب."));
  }

  /* ---------------- بيانات الموظف (من المعاينة) ----------------
     نفس نموذج صفحة الموظفين بالحاسبة، لكن الخادم يقبل فقط الموظف المعروض في المعاينة المفتوحة (/api/m/person).
     بعد الحفظ يعيد الحوار تحميله ويعرض المعاينة محدَّثة على الحاسبة والموبايل. */
  const pf = $("#personForm");
  const PF_FIELDS = ["name", "gender", "staff", "position", "job_desc", "specialty", "home_school", "job_title", "grade", "stage", "first_start"];
  let pfKinds = {};

  function fillList(id, items) {
    const dl = $(id);
    dl.innerHTML = "";
    items.forEach((v) => { const o = document.createElement("option"); o.value = v; dl.appendChild(o); });
  }

  function closePerson() { $("#personSheet").hidden = true; }

  async function openPerson() {
    if (!state.awaiting) { toast("انتظر رد المساعد…"); return; }
    micAbort();
    let d;
    try {
      const r = await fetch("/api/m/person", { cache: "no-store" });
      d = await r.json().catch(() => ({}));
      if (!r.ok || !d.ok) throw new Error(d.error || "تعذر جلب بيانات الموظف");
    } catch (e) { toast(e.message); return; }
    const p = d.person || {};
    PF_FIELDS.forEach((f) => { pf[f].value = p[f] || ""; });
    pf.place_name.value = (p.place && p.place.name) || "";
    pf.place_kind.value = (p.place && p.place.kind) || "مدرسة";
    pfKinds = {};
    (d.places || []).forEach((x) => { pfKinds[x.name] = x.kind; });
    fillList("#mPlaces", (d.places || []).map((x) => x.name));
    fillList("#mHomes", d.home_schools || []);
    $("#pfTitle").textContent = p.indb ? "بيانات الموظف: " + (p.name || "") : "موظف جديد: " + (p.name || "");
    $("#personSheet").hidden = false;
    $("#personSheet").scrollTop = 0;
  }

  pf.place_name.addEventListener("change", () => {     // اختيار مكان موجود يضبط نوعه
    const k = pfKinds[pf.place_name.value];
    if (k) pf.place_kind.value = k;
  });
  $("#pfCancel").addEventListener("click", closePerson);

  pf.addEventListener("submit", async (e) => {
    e.preventDefault();
    const person = { place: { name: pf.place_name.value, kind: pf.place_kind.value } };
    PF_FIELDS.forEach((f) => { person[f] = pf[f].value; });
    $("#pfSave").disabled = true;
    try {
      const r = await fetch("/api/m/person", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ person }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok || !d.ok) throw new Error(d.error || "تعذر الحفظ");
      closePerson();
      buzz(30);
      toast(d.message || "تم الحفظ");
    } catch (err) {
      toast(err.message);
    } finally {
      $("#pfSave").disabled = false;
    }
  });

  /* ---------------- الأحداث ---------------- */
  function handle(ev) {
    switch (ev.type) {
      case "say": micAbort(); showQuestion(ev.text, ev.options); if (window.Avatar) Avatar.react(ev.text); break;
      case "await": setAwaiting(true); break;
      case "user":
        if (window.Avatar && !String(ev.text || "").startsWith("__")) Avatar.answered();
        state.answered = true;
        state.inPreview = false;
        if (!String(ev.text || "").startsWith("__")) closePerson();
        if (!String(ev.text || "").startsWith("__")) showAnswer(ev.text);
        setAwaiting(false);
        break;
      case "preview": state.inPreview = true; showQuestion("المعاينة معروضة على شاشة الحاسبة: " + (ev.title || ""), []); break;
      case "photo":
        photoCard(ev);
        if (window.Avatar) {                       // قراءة صورة الكتاب بالحاسبة: عدسة، ثم فرح أو حزن
          Avatar.bg(ev.status === "reading" ? "reading" : null);
          if (ev.status === "done") Avatar.flash("happy", 1400);
          else if (ev.status === "error") Avatar.flash("error", 1800);
        }
        break;
      case "ui": applyPcUi(ev); break;
      case "file": state.inPreview = false; showQuestion("✓ تم حفظ الكتاب: " + (ev.person || ev.name || ""), []);
        window.FX && FX.celebrate($("#question"));
        if (window.Avatar) Avatar.flash("happy", 2600);
        break;
      case "end": {
        state.ended = true;
        showQuestion("انتهت المحادثة.", []);
        showAnswer("");
        const b = el("button", "end-new", "＋ أمر جديد");
        b.type = "button";
        b.addEventListener("click", newOrder);
        $("#opts").appendChild(b);
        break;
      }
      default: break;
    }
  }

  /* زرّا الحاسبة: المايك التلقائي وقراءة النصوص. الأمر يُرسل للخادم فيصير حدث «ui» تطبّقه صفحة الحاسبة،
     والحالة تُعرض من آخر ما بلّغته الحاسبة (null = صفحتها غير مفتوحة بعد) */
  const pcUi = { tts: null, automic: null };

  function drawPcUi() {
    [["#pcMic", pcUi.automic], ["#pcTts", pcUi.tts]].forEach(([sel, v]) => {
      $(sel).setAttribute("aria-pressed", v ? "true" : "false");
    });
    $("#pcNote").hidden = !(pcUi.tts === null && pcUi.automic === null);
  }

  function applyPcUi(d) {
    if (typeof d.tts === "boolean") pcUi.tts = d.tts;
    if (typeof d.automic === "boolean") pcUi.automic = d.automic;
    drawPcUi();
  }

  async function loadPcUi() {
    try { applyPcUi(await (await fetch("/api/ui", { cache: "no-store" })).json()); } catch {}
  }

  async function togglePc(key) {
    const want = !pcUi[key];
    try {
      const r = await fetch("/api/ui", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ [key]: want }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok || d.ok === false) throw new Error(d.error || "تعذر الإرسال");
      applyPcUi(d);
    } catch (e) {
      toast(e.message);
    }
  }

  $("#pcMic").addEventListener("click", () => {
    if (!pcUi.automic && auto) setAuto(false, true);     // مايك واحد يسمع: الحاسبة بدل الموبايل
    togglePc("automic");
  });
  $("#pcTts").addEventListener("click", () => togglePc("tts"));
  loadPcUi();

  /* «أمر جديد» من الموبايل: نفس زر الحاسبة (محادثة جديدة لكل الشاشات). يسأل فقط إذا الأمر الحالي بدأ ولم ينتهِ */
  async function newOrder() {
    if (state.answered && !state.ended && !confirm("بدء أمر جديد؟ الأمر الحالي غير المحفوظ يضيع.")) return;
    micAbort();
    try {
      const r = await fetch("/api/session", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      const d = await r.json().catch(() => ({}));
      if (!r.ok || d.ok === false) throw new Error(d.error || "تعذر بدء أمر جديد");
      showQuestion("", []);
    } catch (e) {
      toast(e.message);
    }
  }
  $("#newBtn").addEventListener("click", newOrder);

  async function poll() {
    for (;;) {
      try {
        const r = await fetch(`/api/events?since=${state.since}`, { cache: "no-store" });
        if (r.status === 403) { setStatus("غير مربوط: امسح رمز QR من الحاسبة", "off"); return; }
        const d = await r.json();
        if (state.started !== null && d.started !== state.started) {      // محادثة جديدة على الحاسبة
          state.since = 0; state.ended = false; state.cards = {}; state.answered = false; state.inPreview = false;
          closePerson();
          showQuestion("", []); showAnswer("");
          loadPcUi();                    // المحادثة الجديدة بلا أحداث «ui»: الحالة من الخادم
          $("#readings").innerHTML = "";
          state.started = d.started;
          continue;
        }
        state.started = d.started;
        (d.events || []).forEach(handle);
        state.since = d.next;
        state.ended = !!d.closed;
        setAwaiting(!!d.awaiting && !d.closed);
        setStatus("متصل بالحاسبة", "on");
      } catch {
        setStatus("انقطع الاتصال… إعادة المحاولة", "off");
        await new Promise((ok) => setTimeout(ok, 2000));
      }
    }
  }
  poll();
})();
