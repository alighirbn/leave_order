/* =====================================================================
   واجهة مساعد الأوامر — منطق الواجهة فقط
   ===================================================================== */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);

  const chat = $("#chat");
  const input = $("#input");
  const form = $("#composer");
  const sendBtn = $("#sendBtn");
  const optionBar = $("#optionBar");
  const statusText = $("#statusText");
  const statusDot = $("#statusDot");
  const toastEl = $("#toast");
  const historyEl = $("#history");
  const micBtn = $("#micBtn");
  const ttsBtn = $("#ttsBtn");
  const autoMicBtn = $("#autoMicBtn");
  const themeBtn = $("#themeBtn");
  const newChatBtn = $("#newChat");
  const backBtn = $("#backBtn");
  const menuBtn = $("#menuBtn");
  const scrim = $("#scrim");
  const app = $("#app");

  const store = {
    get(k, d) { try { return localStorage.getItem(k) ?? d; } catch { return d; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch {} },
  };

  const state = {
    cursor: 0,
    started: null,
    gen: 0,
    awaiting: false,
    busy: true,
    ended: false,
    tts: store.get("ui.tts", "0") === "1",
    autoMic: store.get("ui.automic", "0") === "1",
    theme: store.get("ui.theme", "") || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"),
    switching: false,
  };

  const ICON = {
    spark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.7 4.6L18.5 9l-4.8 1.4L12 15l-1.7-4.6L5.5 9l4.8-1.4z"/><path d="M18.5 15.5l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/></svg>',
    doc: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h4"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 11.1V12a8 8 0 1 1-4.7-7.3"/><path d="M9 11.5l3 3L21 5.5"/></svg>',
    download: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12"/><path d="M7 10l5 5 5-5"/><path d="M5 21h14"/></svg>',
    print: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M7 9V3h10v6"/><rect x="3" y="9" width="18" height="8" rx="2"/><path d="M7 14h10v7H7z"/></svg>',
    open: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/></svg>',
    copy: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h8"/></svg>',
  };

  /* ----------------------------- أدوات عامة ----------------------------- */

  let toastTimer = 0;
  function toast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2800);
  }

  function setStatus(text, kind = "") {
    statusText.textContent = text;
    statusDot.className = "status-dot" + (kind ? " " + kind : "");
  }

  function scrollDown() {
    requestAnimationFrame(() => { chat.scrollTop = chat.scrollHeight; });
  }

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  /* ----------------------------- الرسائل ----------------------------- */

  let typingEl = null;

  function addMessage(role, text, opts = {}) {
    const wrap = el("div", "msg " + role);
    if (role === "assistant") {
      const av = el("div", "avatar");
      av.innerHTML = ICON.spark;
      wrap.appendChild(av);
    }
    const bubble = el("div", "bubble");
    bubble.appendChild(el("div", "bubble-text", text));

    if (opts.details && opts.details.length) {
      const det = el("div", "bubble-details", opts.details.join("\n"));
      bubble.appendChild(det);
    }
    wrap.appendChild(bubble);
    chat.appendChild(wrap);
    scrollDown();
    return wrap;
  }

  function showTyping() {
    if (typingEl || state.ended) return;
    typingEl = el("div", "msg assistant typing");
    typingEl.innerHTML = '<div class="avatar">' + ICON.spark + '</div><div class="bubble"><i></i><i></i><i></i></div>';
    chat.appendChild(typingEl);
    scrollDown();
  }

  function hideTyping() {
    if (typingEl) { typingEl.remove(); typingEl = null; }
  }

  function addEnded() {
    const note = el("div", "ended-note");
    const span = el("span", null, "انتهت المحادثة. يمكنك بدء أمر جديد في أي وقت.");
    const btn = el("button", "btn primary", "أمر جديد");
    btn.type = "button";
    btn.addEventListener("click", startNewChat);
    note.append(span, btn);
    chat.appendChild(note);
    scrollDown();
  }

  /* ----------------------------- الردود السريعة ----------------------------- */

  function setOptions(list) {
    const options = Array.isArray(list) ? list : [];
    optionBar.innerHTML = "";
    if (!options.length) {
      optionBar.hidden = true;
      return;
    }
    let group = null;
    optionBar.classList.toggle("grouped", options.some((o) => o.group));
    options.forEach((opt, i) => {
      if (opt.group && opt.group !== group) {          // عنوان مجموعة (قائمة أنواع الأوامر)
        group = opt.group;
        optionBar.appendChild(el("div", "option-group", group));
      }
      const btn = el("button", "option");
      btn.type = "button";
      btn.style.animationDelay = `${Math.min(i, 24) * 18}ms`;     // تظهر الأزرار متتابعة كموجة
      const isNum = /^\d+$/.test(String(opt.value));
      if (isNum) btn.appendChild(el("span", "kbd", String(opt.value)));
      btn.appendChild(el("span", null, opt.label || String(opt.value)));
      if (/^(إلغاء|الغاء)$/.test(String(opt.label || "").trim())) btn.classList.add("danger");
      if (String(opt.label || "").startsWith("📷")) btn.classList.add("photo");   // قيمة من صورة الكتاب
      btn.disabled = !state.awaiting;
      if (window.OptFilter) OptFilter.tag(btn, opt.label || String(opt.value), opt.value);
      btn.addEventListener("click", () => send(String(opt.value)));
      optionBar.appendChild(btn);
    });
    optionBar.hidden = false;
    filterOptions();
  }

  // الكتابة في خانة الجواب تفلتر القوائم الطويلة (الأماكن، الأنواع): optfilter.js
  function filterOptions() {
    if (!window.OptFilter || optionBar.hidden) return;
    const r = OptFilter.apply(optionBar, input.value, "button.option", ".option-group");
    optionBar.classList.toggle("filtering", r.on);
  }

  function refreshEnabled() {
    const on = state.awaiting && !state.ended;
    sendBtn.disabled = !on;
    backBtn.disabled = !on;
    optionBar.querySelectorAll("button").forEach((b) => { b.disabled = !on; });
    document.querySelectorAll(".card [data-opt]").forEach((b) => { b.disabled = !on; });
  }

  function setAwaiting(on, hint = "") {
    const was = state.awaiting;
    state.awaiting = on;
    window.FX && FX.busy(!on && !state.ended);      // المساعد يفكر: الجزيئات تسرع قليلاً
    if (on && !was) state.qid = (state.qid || 0) + 1;   // رقم السؤال الحالي: نتيجة مايك لسؤال سابق تُهمل
    if (!on) cancelAutoMic();
    if (on && !was) scheduleAutoMic();   // سؤال جديد: شغّل المايك تلقائياً
    if (on) {
      state.busy = false;
      hideTyping();
      setStatus("ينتظر ردك");
      input.placeholder = hint || "اكتب ردك هنا…";
      setTimeout(() => { try { input.focus({ preventScroll: true }); } catch { input.focus(); } }, 30);
    }
    refreshEnabled();
  }

  /* ----------------------------- المعاينة ----------------------------- */

  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
      toast("تم نسخ النص");
    } catch {
      const ta = el("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); toast("تم نسخ النص"); }
      catch { toast("تعذر النسخ"); }
      ta.remove();
    }
  }

  function addPreview(ev) {
    const card = el("div", "card preview");

    const head = el("div", "card-head");
    const icon = el("span", "head-icon");
    icon.innerHTML = ICON.doc;
    head.appendChild(icon);
    head.appendChild(el("h3", null, ev.title || "معاينة الأمر"));
    head.appendChild(el("span", "badge", ev.kind === "orders" ? "أمر إداري" : "إجازة اعتيادية"));

    const copyBtn = el("button", "mini-btn");
    copyBtn.type = "button";
    copyBtn.title = "نسخ النص";
    copyBtn.innerHTML = ICON.copy;
    copyBtn.addEventListener("click", () => copyText(ev.body || ""));
    head.appendChild(copyBtn);
    card.appendChild(head);

    const body = el("div", "card-body");
    (ev.body || "").split(/\n{2,}/).forEach((part) => {
      const p = el("p", null, part.trim());
      if (p.textContent) body.appendChild(p);
    });
    card.appendChild(body);

    if (ev.meta && ev.meta.length) {
      const meta = el("div", "card-meta");
      ev.meta.forEach((m) => meta.appendChild(el("span", "chip", m)));
      card.appendChild(meta);
    }

    if (ev.signer) {
      const sign = el("div", "sign-line");
      sign.appendChild(el("span", null, ev.signer));
      card.appendChild(sign);
    }

    const actions = el("div", "card-actions");
    [
      ["اعتماد وحفظ", "1", "primary"],
      ["رجوع للتعديل", "2", "ghost"],
      ["تعديل حقل", "4", "ghost"],
      ["إلغاء", "3", "danger"],
    ].forEach(([label, value, cls]) => {
      const btn = el("button", "btn " + cls, label);
      btn.type = "button";
      btn.dataset.opt = value;
      btn.disabled = !state.awaiting;
      btn.addEventListener("click", () => send(value));
      actions.appendChild(btn);
    });
    if (ev.person && window.Manage && window.Manage.editFromOrder) {
      // كل بيانات الموظف بنافذة واحدة: تُحفظ بالقاعدة ويتحدث الأمر فوراً (الوصف الخطأ يُصحح هنا بدل «تعديل حقل» حقلاً حقلاً)
      const btn = el("button", "btn ghost", "بيانات الموظف");
      btn.type = "button";
      btn.dataset.opt = "person";
      btn.disabled = !state.awaiting;
      const myQ = (state.qid || 0) + 1;        // سؤال المعاينة القادم بعد هذا الحدث
      btn.addEventListener("click", () => {
        if (!state.awaiting) { toast("انتظر رد المساعد…"); return; }
        if (state.qid !== myQ) { toast("هذه معاينة سابقة. افتح بيانات الموظف من المعاينة الأخيرة."); return; }
        window.Manage.editFromOrder(ev.person);
      });
      actions.insertBefore(btn, actions.children[2] || null);
    }
    card.appendChild(actions);

    chat.appendChild(card);
    scrollDown();
  }

  /* ----------------------------- الملف المحفوظ ----------------------------- */

  function addFile(ev) {
    const card = el("div", "card file");

    const icon = el("div", "file-icon");
    icon.innerHTML = ICON.check;
    card.appendChild(icon);

    const text = el("div", "file-text");
    text.appendChild(el("b", null, "تم حفظ الأمر بنجاح"));
    text.appendChild(el("span", null, (ev.kind || "أمر") + " — " + (ev.person || "")));
    text.appendChild(el("small", null, ev.name || ""));
    card.appendChild(text);

    const actions = el("div", "file-actions");

    const openBtn = el("button", "btn primary");
    openBtn.type = "button";
    openBtn.innerHTML = ICON.open + "<span>فتح في Word</span>";
    openBtn.addEventListener("click", () => openInWord(ev.name));
    actions.appendChild(openBtn);

    const printBtn = el("button", "btn ghost");
    printBtn.type = "button";
    printBtn.innerHTML = ICON.print + "<span>طباعة</span>";
    printBtn.addEventListener("click", () => printFile(ev.name, printBtn));
    actions.appendChild(printBtn);

    const dl = el("a", "btn ghost");
    dl.href = ev.url;
    dl.download = ev.name || "";
    dl.innerHTML = ICON.download + "<span>تنزيل</span>";
    actions.appendChild(dl);

    card.appendChild(actions);
    chat.appendChild(card);
    scrollDown();
  }

  async function openInWord(name) {
    if (!name) return;
    try {
      const res = await fetch("/api/open", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name }),
      });
      const data = await res.json();
      if (!data.ok) throw new Error(data.error || "تعذر الفتح");
      toast("جارٍ فتح الملف في Word…");
    } catch (e) {
      toast(e.message || "تعذر فتح الملف");
    }
  }

  /* ----------------------------- الكتاب الحي ----------------------------- */
  // الخادم يرسل نص الأمر بعد كل جواب؛ الحقل الناقص علامة ⟦حقل⟧ (و⟦~حقل⟧ خافتة مثل اسم اليوم)

  const paperBody = $("#paperBody");
  const docScroll = $("#docScroll");
  const doc = { last: {}, maxMissing: 0, saved: null, active: false };

  const escHtml = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  function withMarks(text, labels, current) {
    return escHtml(text).replace(/⟦(~?)(\w+)⟧/g, (_, mute, k) => {
      if (mute) return `<span class="ph mute${k === current ? " now" : ""}" data-k="${k}">…</span>`;
      return `<span class="ph${k === current ? " now" : ""}" data-k="${k}">${escHtml(labels[k] || "…")}</span>`;
    });
  }

  function setDocState(kind, text) {
    const st = $("#docState");
    st.className = "doc-state" + (kind ? " " + kind : "");
    $("#docStateText").textContent = text;
  }

  function emptyPaper() {
    paperBody.innerHTML = `<p class="p-title">أمر إداري</p>
      <div class="doc-empty">اختر نوع الأمر، وسيُكتب الكتاب هنا أمامك ويكتمل مع كل جواب.</div>
      <div class="sk short"></div><div class="sk"></div><div class="sk"></div><div class="sk mid"></div>
      <div class="sk"></div><div class="sk mid"></div>`;
  }

  function renderDraft(d) {
    $("#paper").querySelector(".stamp")?.remove();
    $("#docActions").hidden = true;
    doc.saved = null;
    if (!d) {                                   // لا أمر جارٍ
      doc.last = {}; doc.maxMissing = 0; doc.active = false;
      emptyPaper();
      setDocState("", "بانتظار نوع الأمر");
      $("#docBar").style.width = "0";
      return;
    }
    const L = d.labels || {};
    const blocks = [];
    const add = (id, cls, text) => text && blocks.push({ id, cls, html: withMarks(text, L, d.current), raw: text });
    add("subject", "p-subject", "م / " + d.subject);
    add("pre", "p-text", d.preamble);
    (d.paras || []).forEach((t, i) => add("para" + i, "p-text", t));
    add("exec", "p-exec", d.exec);

    let html = `<p class="p-title">${withMarks(d.heading || "أمر إداري", L, d.current)}</p>`;
    const changed = [];
    for (const b of blocks) {
      if (doc.active && doc.last[b.id] !== undefined && doc.last[b.id] !== b.raw) changed.push(b.id);
      html += `<p class="${b.cls}" data-b="${b.id}">${b.html}</p>`;
    }
    if (d.signer_title || d.signer_name)
      html += `<div class="p-sign"><b>${escHtml(d.signer_name || "")}</b>${escHtml(d.signer_title || "")}</div>`;
    if ((d.copies || []).length)
      html += `<div class="p-copies"><b>نسخة منه إلى:</b><ol>${d.copies.map((c) => `<li>${escHtml(c)}</li>`).join("")}</ol></div>`;
    paperBody.innerHTML = html;
    changed.forEach((id) => paperBody.querySelector(`[data-b="${id}"]`)?.classList.add("flash"));
    doc.last = Object.fromEntries(blocks.map((b) => [b.id, b.raw]));
    doc.active = true;

    // التقدّم: كم بقي من الحقول (أكبر عدد ناقص شفناه بهذا الأمر = البداية)
    const missing = new Set([...paperBody.querySelectorAll(".ph:not(.mute)")].map((x) => x.dataset.k)).size;
    doc.maxMissing = Math.max(doc.maxMissing, missing);
    const pct = doc.maxMissing ? Math.round(100 * (1 - missing / doc.maxMissing)) : 100;
    $("#docBar").style.width = pct + "%";
    setDocState("live", missing ? `يُكتب الآن · باقي ${missing}` : "اكتمل · راجعه واعتمده");

    const now = paperBody.querySelector(".ph.now");          // الحقل الذي يُسأل الآن: نخليه بالنظر
    if (now) {
      const r = now.getBoundingClientRect(), box = docScroll.getBoundingClientRect();
      if (r.top < box.top + 40 || r.bottom > box.bottom - 40) now.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }

  function markSaved(name) {
    doc.saved = name;
    setDocState("done", "✓ تم الحفظ");
    $("#docBar").style.width = "100%";
    $("#docActions").hidden = false;
    const st = el("div", "stamp", "تم الحفظ");
    $("#paper").appendChild(st);
  }

  // تاريخ الترويسة: الشهر والسنة الحاليان (اليوم يُكتب باليد كما في الكتاب المطبوع)
  (() => {
    const d = new Date();
    $("#lhDate").innerHTML = `التاريخ :&nbsp;&nbsp;&nbsp;&nbsp;/&nbsp;${d.getMonth() + 1}&nbsp;/&nbsp;${d.getFullYear()}`;
  })();
  emptyPaper();

  /* ----------------------------- الأحداث ----------------------------- */

  function handleEvent(ev) {
    switch (ev.type) {
      case "say": {
        hideTyping();
        state.lastSay = ev.text || "";
        if (window.Avatar) Avatar.react(state.lastSay);     // إيماءة ومزاج من نص الرسالة (avatar.js)
        if (listening || rec || recognizer) abortListening();   // لا نسجّل صوت القراءة أبداً
        addMessage("assistant", ev.text || "", ev);
        setOptions(ev.options || []);
        speak(ev.speech || ev.text || "", !!ev.speech || !!ev.hold, !!ev.hold);   // speech: قراءة الإدخالات (طويلة، والأرقام رقماً رقماً)؛ hold: الترحيب يُقرأ كاملاً قبل السؤال
        break;
      }
      case "await": {
        if (window.Avatar) Avatar.task(null);            // انتهى التجهيز/الطباعة: سؤال جديد
        setAwaiting(true, ev.hint || "");
        break;
      }
      case "preview": {
        hideTyping();
        state.previewOpen = true;
        addPreview(ev);
        break;
      }
      case "draft": {
        renderDraft(ev.doc);
        break;
      }
      case "photo": {
        photoCard(ev);
        break;
      }
      case "ui": {
        applyUi(ev);
        break;
      }
      case "user": {
        // الجواب الذي أرسلته هذه الصفحة معروض أصلاً؛ غيره (بعد تحديث الصفحة) يُعرض من السجل
        if (state.echo > 0) state.echo--;
        else addMessage("user", ev.text || "");
        break;
      }
      case "file": {
        hideTyping();
        addFile(ev);
        markSaved(ev.name);
        if (window.Avatar) { Avatar.task(null); Avatar.flash("happy", 2600); }
        window.FX && FX.celebrate(chat.lastElementChild);
        loadHistory();
        break;
      }
      case "error": {
        hideTyping();
        if (window.Avatar) { Avatar.task(null); Avatar.flash("error"); }
        addMessage("assistant", ev.text || "حدث خطأ.");
        setStatus("حدث خطأ", "offline");
        break;
      }
      case "end": {
        state.ended = true;
        setAwaiting(false);
        setOptions([]);
        setStatus("انتهت الجلسة");
        addEnded();
        refreshEnabled();
        break;
      }
      default:
        break;
    }
  }

  /* ----------------------------- الإرسال ----------------------------- */

  async function send(value, via = "typed", hidden = false) {
    const text = String(value == null ? input.value : value).trim();
    if (state.ended) { toast("ابدأ أمراً جديداً أولاً"); return; }
    if (!state.awaiting) { toast("انتظر رد المساعد…"); return; }
    if (!text) return;

    // جاوب قبل ما تكمل القراءة (ضغط خيار أو كتب): نوقف الصوت ونسد المايك، وإلا يسجّل قراءة السؤال الجاي ويرسلها كجواب
    stopSpeaking();
    cancelAutoMic();
    if (listening || rec || recognizer) abortListening();

    if (window.Avatar && !hidden) {          // الأفاتار: الاعتماد ← يجهّز الملف، و«نعم» لسؤال الطباعة ← يطبع
      const yes = /^(1|١|نعم|اي|إي|ايه|اطبع|اطبعه|طبعا|طبعاً|اوكي|توكل|اعتماد|اعتمد|احفظ|موافق)/.test(text) && !/(^|\s)لا(\s|$)/.test(text);
      if (state.previewOpen && yes) Avatar.task("saving");
      else if (/طباعته؟/.test(state.lastSay || "") && yes) Avatar.task("printing");
    }
    state.previewOpen = false;
    if (window.Avatar && !hidden) Avatar.answered();     // الرد التالي: يومئ إذا فُهم، ويحتار إذا أُعيد السؤال
    if (!hidden) {                           // إشارة للحوار (بيانات الموظف حُفظت) لا رسالة من المستخدم
      addMessage("user", text);
      state.echo = (state.echo || 0) + 1;      // سيصل من الخادم كحدث «user»: لا نعرضه مرتين
      input.value = "";
    }
    setOptions([]);
    state.awaiting = false;
    state.busy = true;
    refreshEnabled();
    setStatus("يفكّر…", "busy");
    showTyping();

    try {
      const res = await fetch("/api/input", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, via }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data.ok === false) throw new Error(data.error || "فشل الإرسال");
    } catch (err) {
      if (!hidden) state.echo = Math.max(0, (state.echo || 0) - 1);   // لم يصل للخادم: لا حدث «user» قادم
      hideTyping();
      state.busy = false;
      setAwaiting(true);
      setStatus("تعذر الإرسال", "offline");
      toast(err.message || "تعذر إرسال الرد");
    }
  }

  /* ----------------------------- التحديث الدوري ----------------------------- */

  function hardReset(started) {
    chat.innerHTML = "";
    state.echo = 0;
    renderDraft(null);
    typingEl = null;
    cancelAutoMic();
    state.cursor = 0;
    state.started = started;
    state.awaiting = false;
    state.busy = true;
    state.ended = false;
    state.previewOpen = false;
    if (window.Avatar) Avatar.task(null);
    setOptions([]);
    input.value = "";
    input.placeholder = "اكتب ردك هنا…";
    refreshEnabled();
    setStatus("جارٍ البدء…", "busy");
  }

  function applyData(data) {
    if (state.started && data.started && data.started !== state.started) {
      hardReset(data.started);           // الخادم أُعيد تشغيله: جلسة جديدة
      return;
    }
    state.started = data.started ?? state.started;
    const evs = data.events || [];
    evs.forEach((ev, i) => {                // تحديث الصفحة وسط الأمر: الترحيب القديم لا يُعاد قراءته
      if (ev.hold && evs.slice(i + 1).filter((e) => e.type === "say").length > 1) ev.hold = false;
    });
    evs.forEach(handleEvent);
    state.cursor = data.next ?? state.cursor;
    if (data.awaiting) setAwaiting(true);
    else if (!state.busy && !state.ended) setAwaiting(false);
  }

  async function poll() {
    if (state.switching) { setTimeout(poll, 80); return; }
    const gen = state.gen;
    let delay = 180;
    try {
      const res = await fetch("/api/events?since=" + state.cursor, { cache: "no-store" });
      if (!res.ok) throw new Error("bad status");
      const data = await res.json();
      if (gen === state.gen) {
        applyData(data);
        delay = (data.events && data.events.length) ? 40 : 150;
      } else {
        delay = 40;
      }
    } catch {
      if (gen === state.gen) setStatus("تعذر الاتصال بالخادم", "offline");
      delay = 2000;
    }
    setTimeout(poll, delay);
  }

  /* ----------------------------- السجل ----------------------------- */

  async function loadHistory() {
    try {
      const res = await fetch("/api/history", { cache: "no-store" });
      const data = await res.json();
      renderHistory(data.items || []);
    } catch {
      /* تجاهل: الشريط الجانبي غير حرج */
    }
  }

  let printing = false;
  async function printFile(name, btn) {
    if (!name || printing) { if (printing) toast("في طباعة شغالة، انتظر شوية…"); return; }
    printing = true;
    if (btn) btn.disabled = true;
    toast("جارٍ الإرسال للطابعة…");
    if (window.Avatar) Avatar.task("printing");
    let okPrint = false;
    try {
      const res = await fetch("/api/print", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok) throw new Error(data.error || "تعذرت الطباعة");
      toast("انرسل للطابعة " + (data.printer || "") + (data.two_up ? " — نسختان على ورقة وحدة" : ""));
      okPrint = true;
    } catch (e) {
      toast(e.message || "تعذرت الطباعة");
    } finally {
      if (window.Avatar) { Avatar.task(null); Avatar.flash(okPrint ? "happy" : "error"); }
      printing = false;
      if (btn) btn.disabled = false;
    }
  }

  function renderHistory(items) {
    historyEl.innerHTML = "";
    if (!items.length) {
      historyEl.appendChild(el("div", "history-empty", "لا توجد أوامر محفوظة بعد. سيظهر هنا كل أمر تحفظه."));
      return;
    }
    items.forEach((item) => {
      const row = el("div", "history-item");
      row.tabIndex = 0;
      row.setAttribute("role", "button");
      row.title = "فتح " + (item.name || "");

      const icon = el("span", "h-icon");
      icon.innerHTML = ICON.doc;
      row.appendChild(icon);

      const main = el("span", "h-main");
      main.appendChild(el("b", null, item.person || item.kind || item.name));
      main.appendChild(el("span", null, (item.kind || "") + " · " + (item.when || "")));
      row.appendChild(main);

      const dl = el("a", "h-dl");
      dl.href = item.url;
      dl.download = item.name || "";
      dl.title = "تنزيل";
      dl.innerHTML = ICON.download;
      dl.addEventListener("click", (e) => e.stopPropagation());

      const pr = el("button", "h-dl");
      pr.type = "button";
      pr.title = "طباعة";
      pr.innerHTML = ICON.print;
      pr.addEventListener("click", (e) => { e.stopPropagation(); printFile(item.name, pr); });
      pr.addEventListener("keydown", (e) => e.stopPropagation());
      row.appendChild(pr);
      row.appendChild(dl);

      row.addEventListener("click", () => openInWord(item.name));
      row.addEventListener("keydown", (e) => { if (e.key === "Enter") openInWord(item.name); });
      historyEl.appendChild(row);
    });
  }

  /* ----------------------------- أمر جديد ----------------------------- */

  async function startNewChat(similar) {
    state.gen++;
    const myGen = state.gen;
    state.switching = true;
    closeSidebar();
    hardReset(null);        // نفرّغ المحادثة فوراً ونقفل الإدخال
    setStatus("جارٍ البدء…", "busy");
    try {
      const payload = typeof similar === "string" && similar ? { similar } : {};
      const res = await fetch("/api/session", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data.ok === false) throw new Error(data.error || "تعذر بدء جلسة جديدة");
      if (myGen !== state.gen) return;
      hardReset(data.started ?? null);
    } catch (e) {
      if (myGen !== state.gen) return;
      setStatus("تعذر الاتصال بالخادم", "offline");
      toast((e && e.message) || "تعذر بدء جلسة جديدة");
    } finally {
      if (myGen === state.gen) state.switching = false;
    }
  }

  /* ----------------------------- الصوت: نطق ----------------------------- */

  let voices = [];
  function loadVoices() {
    try { voices = window.speechSynthesis ? window.speechSynthesis.getVoices() : []; } catch { voices = []; }
  }
  if ("speechSynthesis" in window) {
    loadVoices();
    window.speechSynthesis.onvoiceschanged = loadVoices;
  }

  /* القراءة: صوت Piper العربي من الخادم (محلي مع تشكيل). صوت المتصفح احتياط فقط إذا فشل الخادم. */
  let ttsAudio = null;
  let ttsSeq = 0;
  let ttsBusy = false;
  let playBlocked = false;
  /* «انتهت القراءة» كإشعار لا كفحص متكرر: المايك التلقائي ينتظر whenQuiet() فيفتح لحظة سكوت المساعد.
     ttsHeard: آخر ما قُرئ ووقت آخر صوت فعلي (فلتر الصدى: isEcho). */
  const ttsHeard = { texts: [], lastSound: 0 };
  let quietWaiters = [];
  function noteSpoken(text) {
    const now = performance.now();
    ttsHeard.texts = ttsHeard.texts.filter((x) => now - x.t < 300000).slice(-5);
    ttsHeard.texts.push({ text: String(text || ""), t: now });
    ttsHeard.lastSound = now;
  }
  function notifyQuiet() {
    if (isSpeaking() || !quietWaiters.length) return;
    const ws = quietWaiters; quietWaiters = [];
    ws.forEach((w) => w());
  }
  // يتحقق عند كل نهاية قراءة؛ والفحص كل نصف ثانية احتياط فقط (صوت المتصفح أحياناً لا يرسل onend)
  function whenQuiet(maxMs) {
    if (!isSpeaking()) return Promise.resolve(true);
    return new Promise((resolve) => {
      const t0 = performance.now();
      let done = false;
      const finish = (ok) => { if (done) return; done = true; clearInterval(iv); quietWaiters = quietWaiters.filter((w) => w !== hook); resolve(ok); };
      const hook = () => finish(true);
      const iv = setInterval(() => {
        if (!isSpeaking()) finish(true);
        else if (performance.now() - t0 > maxMs) finish(false);
      }, 500);
      quietWaiters.push(hook);
    });
  }
  document.addEventListener("pointerdown", () => { playBlocked = false; }, { once: false });        // يجلب أو يقرأ الآن (حتى لا يشتغل المايك فوق الصوت)

  function stopSpeaking() {
    ttsSeq++;
    ttsBusy = false;
    if (ttsAudio) { try { ttsAudio.pause(); } catch {} ttsAudio = null; }
    if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    setTimeout(notifyQuiet, 0);
  }

  function isSpeaking() {
    return ttsBusy || ttsWaiting > 0 || ("speechSynthesis" in window &&
      (window.speechSynthesis.speaking || window.speechSynthesis.pending));
  }

  // نفس تقسيم الخادم (split_sentences): بعد ؟ ! أو نقطة تنهي كلمة كاملة، حتى «م.م.» ما تتقطع
  function splitSentences(text) {
    return String(text).split(/(?<=[؟?!:])\s+|(?<=[^\s.]{2}\.)\s+/).map((s) => s.trim())
      .filter((s) => /[\p{L}]/u.test(s));
  }

  function fetchVoice(sentence) {
    return fetch("/api/tts", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: sentence }),
    }).then((r) => { if (!r.ok) throw new Error("tts"); return r.blob(); });
  }

  function playBlob(blob, my) {
    return new Promise((resolve) => {
      if (my !== ttsSeq) return resolve();
      const url = URL.createObjectURL(blob);
      const a = new Audio(url);
      ttsAudio = a;
      if (window.Avatar) Avatar.attachAudio(a);          // الفم يتحرك بمستوى الصوت
      const done = () => { URL.revokeObjectURL(url); if (ttsAudio === a) ttsAudio = null; resolve(); };
      a.ontimeupdate = () => { ttsHeard.lastSound = performance.now(); };
      a.onended = () => { ttsHeard.lastSound = performance.now(); done(); };
      a.onerror = done;
      a.play().catch((err) => {
        // كروم يمنع تشغيل الصوت تلقائياً قبل أي نقرة بالصفحة: ننبّه مرة بدل السكوت
        if (err && err.name === "NotAllowedError" && !playBlocked) {
          playBlocked = true;
          toast("اضغط أي مكان بالصفحة مرة وحدة حتى يشتغل صوت القراءة.");
        }
        done();
      });
    });
  }

  /* القراءة جملةً جملة: الجملة الأولى تبدأ أول ما تجهز (~ثلث ثانية) والتالية تتولّد أثناء قراءتها،
     بدل انتظار توليد السؤال كله. */
  let ttsHold = null, ttsWaiting = 0;                    // الترحيب: السؤال التالي ينتظر انتهاءه بدل أن يقطعه
  function speak(text, long = false, hold = false) {
    if (!state.tts || !text || (text.length > 420 && !long)) return;
    if (hold) {
      const p = speakNow(text);
      ttsHold = p;
      p.finally(() => { if (ttsHold === p) ttsHold = null; });
      return;
    }
    if (ttsHold) {
      const seq = ttsSeq;
      ttsWaiting++;
      ttsHold.finally(() => {
        ttsWaiting--;
        if (seq === ttsSeq) speakNow(text);              // ما قطعه جواب المستخدم (stopSpeaking)
        else notifyQuiet();
      });
      return;
    }
    speakNow(text);
  }

  async function speakNow(text) {
    stopSpeaking();
    const my = ++ttsSeq;
    ttsBusy = true;
    const parts = splitSentences(text);
    noteSpoken(text);
    try {
      let next = parts.length ? fetchVoice(parts[0]) : null;
      for (let i = 0; i < parts.length; i++) {
        const blob = await next;
        if (my !== ttsSeq) return;                         // جاء سؤال أحدث
        next = i + 1 < parts.length ? fetchVoice(parts[i + 1]) : null;   // نجهّز الجملة الجاية أثناء القراءة
        await playBlob(blob, my);
        if (my !== ttsSeq) return;
      }
    } catch {
      if (my !== ttsSeq) return;
      ttsBusy = false;
      browserSpeak(text);
      notifyQuiet();
      return;
    }
    if (my === ttsSeq) ttsBusy = false;
    notifyQuiet();
  }

  function browserSpeak(text) {
    if (!("speechSynthesis" in window)) return;
    try {
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = "ar-SA";
      u.rate = 1.02;
      const v = voices.find((x) => /^ar/i.test(x.lang)) || voices.find((x) => /ar/i.test(x.name));
      if (v) u.voice = v;
      noteSpoken(text);
      u.onboundary = () => { ttsHeard.lastSound = performance.now(); };
      u.onend = u.onerror = () => { ttsHeard.lastSound = performance.now(); setTimeout(notifyQuiet, 0); };
      window.speechSynthesis.speak(u);
    } catch { /* لا صوت */ }
  }

  function updateTtsBtn() {
    if (!ttsBtn) return;
    ttsBtn.classList.toggle("active", state.tts);
    ttsBtn.setAttribute("aria-pressed", state.tts ? "true" : "false");
    ttsBtn.title = state.tts ? "إيقاف قراءة الأسئلة" : "قراءة الأسئلة صوتياً";
  }
  updateTtsBtn();
  function updateAutoMicBtn() {
    if (!autoMicBtn) return;
    autoMicBtn.classList.toggle("active", state.autoMic);
    autoMicBtn.setAttribute("aria-pressed", state.autoMic ? "true" : "false");
    autoMicBtn.title = state.autoMic ? "إيقاف تشغيل المايك تلقائياً بعد كل سؤال" : "تشغيل المايك تلقائياً بعد كل سؤال";
  }

  // قائمة صوت القراءة (كريم / Dii): تُحفظ في settings.json ويتبدل الصوت بلا إعادة تشغيل الخادم
  const voiceSel = $("#voiceSel");
  async function loadTtsVoices() {
    if (!voiceSel) return;
    try {
      const r = await (await fetch("/api/tts/voices", { cache: "no-store" })).json();
      const list = r.voices || [];
      voiceSel.innerHTML = "";
      list.forEach((v) => {
        const o = document.createElement("option");
        o.value = v.id; o.textContent = "🔊 " + v.label;
        voiceSel.appendChild(o);
      });
      voiceSel.value = r.current || "";
      voiceSel.hidden = list.length < 2;
    } catch { voiceSel.hidden = true; }
  }
  if (voiceSel) {
    voiceSel.addEventListener("change", async () => {
      const label = voiceSel.selectedOptions[0] ? voiceSel.selectedOptions[0].textContent.replace("🔊 ", "") : "";
      try {
        const res = await fetch("/api/tts/voice", {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ voice: voiceSel.value }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok || data.ok === false) throw new Error(data.error || "تعذر تغيير الصوت");
        stopSpeaking();
        toast(`صوت القراءة: ${label} (يجهز خلال ثوانٍ)`);
      } catch (err) { toast(err.message); loadTtsVoices(); }
    });
    loadTtsVoices();
  }

  // الزرّان يُشغَّلان من هنا أو من الموبايل (حدث «ui» من الخادم). from: "phone" يضيف «من الموبايل» للتنبيه
  function setTts(on, from = "") {
    state.tts = !!on;
    store.set("ui.tts", state.tts ? "1" : "0");
    updateTtsBtn();
    if (!state.tts) stopSpeaking();
    toast((state.tts ? "سيُقرأ نص المساعد صوتياً" : "تم إيقاف القراءة الصوتية") + (from === "phone" ? " (من الموبايل)" : ""));
  }

  function setAutoMic(on, from = "") {
    state.autoMic = !!on;
    store.set("ui.automic", state.autoMic ? "1" : "0");
    updateAutoMicBtn();
    toast((state.autoMic ? "سيتم تشغيل المايك تلقائياً بعد كل سؤال" : "إيقاف تشغيل المايك تلقائياً") + (from === "phone" ? " (من الموبايل)" : ""));
    if (state.autoMic) {
      if (!canListen()) toast("المتصفح لا يدعم الإدخال الصوتي.");
      else if (state.awaiting && !listening) scheduleAutoMic();
    } else {
      cancelAutoMic();
      if (listening) stopListening();
    }
  }

  // تبليغ الخادم بحالة الزرّين (يعرضها الموبايل). report: عند فتح الصفحة، بلا حدث
  function postUi(extra = {}) {
    fetch("/api/ui", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tts: state.tts, automic: state.autoMic, ...extra }) }).catch(() => {});
  }

  // حدث «ui»: نطبّق فقط ما يختلف (الأحداث القديمة تُعاد بعد تحديث الصفحة، وآخرها هو الحالة الحالية)
  function applyUi(ev) {
    if (typeof ev.tts === "boolean" && ev.tts !== state.tts) setTts(ev.tts, ev.source);
    if (typeof ev.automic === "boolean" && ev.automic !== state.autoMic) setAutoMic(ev.automic, ev.source);
  }

  if (ttsBtn) {
    ttsBtn.addEventListener("click", () => { setTts(!state.tts); postUi(); });
  }
  if (autoMicBtn) {
    autoMicBtn.addEventListener("click", () => { setAutoMic(!state.autoMic); postUi(); });
    updateAutoMicBtn();
  }

  /* ------------------------ تشغيل المايك تلقائياً ------------------------ */

  /* المايك التلقائي: حالة وحدة (AM.phase) بدل أعلام متفرقة وفحص متكرر.
     idle ← wait-tts (ينتظر سكوت المساعد: whenQuiet) ← wait-mic (جلسة سابقة تنسد) ← listening ← idle.
     كل تشغيل يحمل رمزاً (AM.token): سؤال جديد أو جواب أو إلغاء يغيّره فيتوقف التشغيل القديم بصمت.
     جلسة بلا كلام تُعاد مرتين (AM.tries) بلا رسائل «لم أسمع»، كالموبايل. */
  const AM = { phase: "idle", token: 0, q: 0, tries: 0, gaveUp: false };
  const AUTO_RETRIES = 2;
  const delay = (ms) => new Promise((r) => setTimeout(r, ms));
  function micBusy() { return listening || !!rec || !!recognizer; }
  let micIdleWaiters = [];
  function notifyMicIdle() {
    if (micBusy()) return;
    if (AM.phase === "listening") AM.phase = "idle";
    if (!micIdleWaiters.length) return;
    const ws = micIdleWaiters; micIdleWaiters = [];
    ws.forEach((w) => w());
  }
  function whenMicIdle(maxMs) {
    if (!micBusy()) return Promise.resolve(true);
    return new Promise((resolve) => {
      const t0 = performance.now();
      let done = false;
      const finish = (ok) => { if (done) return; done = true; clearInterval(iv); micIdleWaiters = micIdleWaiters.filter((w) => w !== hook); resolve(ok); };
      const hook = () => finish(true);
      const iv = setInterval(() => {
        if (!micBusy()) finish(true);
        else if (performance.now() - t0 > maxMs) finish(false);
      }, 250);
      micIdleWaiters.push(hook);
    });
  }

  function cancelAutoMic() {
    AM.token++;
    if (!micBusy()) AM.phase = "idle";
  }
  // fresh: سؤال جديد (تُصفَّر المحاولات)؛ وإلا إعادة محاولة لنفس السؤال
  function scheduleAutoMic(fresh = true, wait = 600) {
    AM.token++;
    if (!state.autoMic || !canListen()) { AM.phase = "idle"; return; }
    if (fresh || AM.q !== state.qid) { AM.q = state.qid; AM.tries = 0; AM.gaveUp = false; }
    runAutoMic(AM.token, wait);
  }
  async function runAutoMic(token, wait) {
    const stale = () => token !== AM.token || !state.autoMic || !state.awaiting || state.ended || state.qid !== AM.q;
    AM.phase = "wait-tts";
    await delay(wait);
    if (stale()) return;
    // الترحيب (hold) طويل: ننتظره حتى 5 دقائق؛ السؤال العادي دقيقة. بعدها نفتح، وفلتر الصدى يحمي
    if (state.tts && isSpeaking()) {
      await whenQuiet(ttsHold || ttsWaiting > 0 ? 300000 : 60000);
      await delay(250);                                          // ذيل الصوت وصداه بالغرفة
    }
    if (stale()) return;
    AM.phase = "wait-mic";
    // Google يسلّم النص قبل ما تنسد جلسته: ننتظرها (8 ث)، وإن علقت نسدها
    if (!(await whenMicIdle(8000))) { abortListening(); await whenMicIdle(1500); }
    if (stale()) return;
    if (document.hidden) { AM.phase = "hidden"; return; }      // يكمل عند الرجوع للصفحة (visibilitychange)
    if (input.value.trim()) { AM.phase = "idle"; return; }      // المستخدم يكتب يدوياً
    AM.phase = "listening";
    startListening(true);
  }
  // جلسة تلقائية انتهت بلا جواب (سكوت، لا شيء مفهوم، أو صدى القراءة): نعيد حتى مرتين
  function autoMicMissed(myQ, why = "") {
    if (AM.phase === "listening") AM.phase = "idle";
    if (!state.autoMic || !state.awaiting || state.ended || state.qid !== myQ) return false;
    if (AM.tries >= AUTO_RETRIES) {
      if (!AM.gaveUp) { AM.gaveUp = true; toast("ما سمعت جواباً. اضغط 🎤 وتكلم، أو اكتب الجواب."); }
      return false;
    }
    AM.tries++;
    console.debug("[automic] إعادة", AM.tries, why);
    scheduleAutoMic(false, 300);
    return true;
  }

  /* فلتر الصدى: إذا كان المساعد يقرأ أثناء جلسة المايك والنص المسموع جزء مما قرأه ← يُهمل.
     يُفحص فقط عند تداخل الصوت فعلاً، فقول الاسم المعروض بالسؤال بعد انتهاء القراءة لا يتأثر. */
  function normAr(t) {
    return String(t || "").replace(/[ً-ْٰـ]/g, "")   // التشكيل والتطويل
      .replace(/[أإآٱ]/g, "ا").replace(/ى/g, "ي").replace(/ة/g, "ه")
      .replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x660))
      .replace(/[^\p{L}\p{N}]+/gu, " ").trim();
  }
  // صوت القراءة سُمع بعد بدء الجلسة (timeupdate كل ~ربع ثانية أثناء التشغيل)
  function ttsOverlap(t0) {
    return isSpeaking() || ttsHeard.lastSound > t0 + 200;
  }
  function isEcho(text, t0) {
    if (!ttsOverlap(t0)) return false;
    const heard = normAr(text).split(" ").filter(Boolean);
    if (!heard.length) return false;
    const now = performance.now();
    return ttsHeard.texts.some((x) => {
      if (now - x.t > 300000) return false;
      const spoken = normAr(x.text);
      if ((" " + spoken + " ").includes(" " + heard.join(" ") + " ")) return true;     // مقطع متصل منه
      const words = new Set(spoken.split(" "));
      const hit = heard.filter((w) => words.has(w)).length;
      return heard.length >= 2 && hit / heard.length >= 0.75;
    });
  }
  // كل نتيجة مايك تمر من هنا قبل الإرسال
  function deliver(value, via, myQ, t0) {
    if (!state.awaiting || state.qid !== myQ || !value) return;
    if (isEcho(value, t0)) {
      console.debug("[automic] صدى القراءة أُهمل:", value);
      if (input.value.trim() === value.trim()) input.value = "";
      if (!autoMicMissed(myQ, "echo")) toast("تجاهلت ما التقطه المايك من صوت القراءة.");
      return;
    }
    if (AM.phase === "listening") AM.phase = "idle";
    send(value, via);
  }

  /* ----------------------------- الصوت: مايك ----------------------------- */

  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  let recognizer = null;
  let restartLocal = false;     // فشل Google أثناء الاستماع ← نكمل بالمحلي
  let listening = false;
  let micLang = "ar-IQ";

  /* التعرف المحلي (الأساسي): المتصفح يسجّل، والخادم يحوّل الصوت لنص بـ whisper بدون إنترنت.
     تعرّف المتصفح (Google) يبقى احتياطاً فقط إذا كان موديل الخادم غير متاح. */
  const canRecord = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder);
  const local = { ok: false, loading: true, error: "" };
  let rec = null;

  async function checkLocalVoice() {
    try {
      const r = await fetch("/api/voice", { cache: "no-store" });
      const d = await r.json();
      local.ok = !!d.ready; local.loading = !!d.loading; local.error = d.error || "";
      if (local.loading) setTimeout(checkLocalVoice, 2000);
    } catch { local.ok = false; local.loading = false; }
  }

  function canListen() { return (canRecord && (local.ok || local.loading)) || !!Recognition; }

  function stopListening() {
    if (rec) { try { rec.recorder.stop(); } catch {} return; }
    if (recognizer) { try { recognizer.stop(); } catch {} }
  }

  // يسد المايك ويهمل ما سُجّل (بدل stopListening التي ترسله كجواب)
  function abortListening() {
    restartLocal = false;
    if (rec) { rec.discard = true; try { rec.recorder.stop(); } catch {} }
    if (recognizer) { recognizer.discard = true; try { recognizer.abort(); } catch {} }
  }

  /* الاختيار: بوجود الإنترنت تعرّف Google عبر كروم (أدق للعربي ويكتب أثناء الكلام)،
     وبدونه أو إذا فشل Google ← whisper المحلي. فشل الشبكة مرة يحوّل للمحلي حتى يرجع الاتصال. */
  let googleDown = false;
  window.addEventListener("online", () => { googleDown = false; });
  window.addEventListener("offline", () => { googleDown = true; });

  function useGoogle() { return !!Recognition && navigator.onLine && !googleDown; }

  // auto: فتحه المايك التلقائي (بلا رسائل «لم أسمع»، والجلسة الفارغة تُعاد عبر autoMicMissed)
  function startListening(auto = false) {
    if (useGoogle()) return startRecognition(auto);
    if (canRecord && (local.ok || local.loading)) return startRecording(auto);
    if (Recognition) return startRecognition(auto);
    if (auto) AM.phase = "idle";
    toast(local.error || "المتصفح لا يدعم الإدخال الصوتي.");
  }

  function fallbackToLocal(reason) {
    googleDown = true;
    if (canRecord && (local.ok || local.loading)) {
      toast(reason + " — أكمل بالتعرف المحلي، تكلم مرة ثانية.");
      return true;
    }
    toast(reason + "، والتعرف المحلي غير متاح.");
    return false;
  }

  function micErrorText(e) {
    const n = (e && e.name) || "";
    if (n === "NotAllowedError" || n === "SecurityError")
      return "المايك ممنوع. اسمح له من أيقونة القفل بجانب العنوان، وتأكد من إعدادات خصوصية ويندوز للمايك.";
    if (n === "NotFoundError" || n === "OverconstrainedError") return "ما لگيت مايك موصول بالحاسبة.";
    if (n === "NotReadableError") return "المايك مستخدم من برنامج ثاني (زوم، سكايب…). سدّه وجرّب.";
    return "تعذر تشغيل المايك: " + ((e && e.message) || n);
  }

  async function startRecording(auto = false) {
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
    } catch (e) { if (auto) AM.phase = "idle"; toast(micErrorText(e)); notifyMicIdle(); return; }

    const chunks = [];
    const recorder = new MediaRecorder(stream);
    const AC = window.AudioContext || window.webkitAudioContext;
    const ctx = AC ? new AC() : null;
    let analyser = null;
    if (ctx) {
      // كروم يبدأ AudioContext «موقوفاً» إذا المايك اشتغل تلقائياً بدون ضغطة؛ عندها المقياس يقرأ صفراً
      if (ctx.state === "suspended") { try { await ctx.resume(); } catch {} }
      if (ctx.state === "running") {
        analyser = ctx.createAnalyser();
        analyser.fftSize = 1024;
        ctx.createMediaStreamSource(stream).connect(analyser);
      }
    }
    const buf = new Float32Array(1024);
    const myQ = state.qid;                 // السؤال الذي فُتح له المايك
    const me = { recorder, discard: false };
    const t0 = performance.now();
    let heard = false, lastLoud = t0, noise = 0, nNoise = 0, peak = 0;

    // يتوقف وحده: 1.2 ثانية سكوت بعد الكلام، أو 8 ثوانٍ بلا كلام، أو 20 ثانية كحد أقصى
    const timer = setInterval(() => {
      const now = performance.now();
      if (analyser) {
        analyser.getFloatTimeDomainData(buf);
        let sum = 0;
        for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
        const rms = Math.sqrt(sum / buf.length);
        peak = Math.max(peak, rms);
        if (window.Avatar) Avatar.micLevel(rms * 14);       // دوائر الاستماع تكبر مع صوتك
        if (now - t0 < 300) { noise += rms; nNoise++; }
        const thr = Math.max(0.012, (nNoise ? noise / nNoise : 0) * 3);
        if (now - t0 >= 300 && rms > thr) { heard = true; lastLoud = now; }
      } else if (!heard) {
        heard = true;                 // بدون مقياس: نسجّل 6 ثوانٍ (4.8 + 1.2) ونترك whisper يقرر
        lastLoud = t0 + 4800;
      }
      if ((heard && now - lastLoud > 1200) || (!heard && now - t0 > 8000) || now - t0 > 20000) {
        try { recorder.stop(); } catch {}
      }
    }, 50);

    recorder.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
    recorder.onstop = () => {
      clearInterval(timer);
      stream.getTracks().forEach((t) => t.stop());
      if (ctx) ctx.close().catch(() => {});
      if (rec === me) rec = null;
      listening = false;
      micBtn.classList.remove("recording");
      notifyMicIdle();
      if (me.discard || state.qid !== myQ) return;      // أُلغي (جاوب بغيره) أو تغيّر السؤال
      if (!heard) {
        if (auto && peak >= 0.003 && autoMicMissed(myQ, "silence")) return;   // سكوت: نعيد بهدوء
        toast(peak < 0.003
          ? "المايك ما يوصله أي صوت. تأكد من اختيار المايك الصحيح بإعدادات كروم وويندوز."
          : "لم أسمع كلاماً، جرّب مرة أخرى وتكلم أقرب للمايك.");
        if (!state.ended) setStatus(state.awaiting ? "ينتظر ردك" : "يفكّر…", state.awaiting ? "" : "busy");
        return;
      }
      upload(new Blob(chunks, { type: recorder.mimeType || "audio/webm" }), myQ, auto, t0);
    };

    rec = me;
    recorder.start(250);
    listening = true;
    micBtn.classList.add("recording");
    setStatus("أستمع… (محلي، يتوقف وحده لما تسكت)", "busy");
  }

  async function upload(blob, myQ, auto = false, t0 = 0) {
    setStatus(local.ok ? "أحوّل الصوت لنص…" : "أحمّل موديل الصوت أول مرة، لحظات…", "busy");
    try {
      const res = await fetch("/api/transcribe", {
        method: "POST", headers: { "Content-Type": blob.type || "audio/webm" }, body: blob,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok) { toast(data.error || "تعذر تحويل الصوت لنص."); return; }
      local.ok = true;
      if (state.qid !== myQ) return;                    // التحويل خلص بعد ما تغيّر السؤال: نهمله
      const text = (data.text || "").trim();
      if (!text) {
        if (auto && autoMicMissed(myQ, "empty")) return;
        toast("ما فهمت الكلام. أعد أو اكتب الجواب.");
        return;
      }
      input.value = text;
      deliver(text, "local", myQ, t0);
    } catch {
      toast("انقطع الاتصال بالخادم أثناء إرسال الصوت.");
    } finally {
      if (!state.ended) setStatus(state.awaiting ? "ينتظر ردك" : "يفكّر…", state.awaiting ? "" : "busy");
    }
  }

  function toggleMic() {
    if (!canListen()) {
      toast(local.error || "المتصفح لا يدعم الإدخال الصوتي.");
      return;
    }
    if (listening) { stopListening(); return; }
    if (!state.awaiting) {
      toast("انتظر السؤال ثم تحدث.");
      return;
    }
    // الضغط أثناء القراءة: نوقفها أولاً، وإلا يسجّل المايك صوت المساعد
    stopSpeaking();
    cancelAutoMic();
    startListening();
  }

  function startRecognition(auto = false) {
    const r = new Recognition();
    const t0 = performance.now();
    recognizer = r;
    const myQ = state.qid;          // السؤال الذي فُتح له المايك
    let finished = false;           // بعد النص النهائي نتجاهل أي نتيجة متأخرة (كانت ترجع النص للخانة وتوقف المايك التلقائي)
    let heard = "";                 // آخر نص مؤقت: يُرسل إذا انتهت الجلسة بلا نتيجة نهائية
    recognizer.lang = micLang;
    recognizer.interimResults = true;
    recognizer.continuous = false;
    recognizer.maxAlternatives = 1;

    recognizer.onstart = () => {
      listening = true;
      micBtn.classList.add("recording");
      setStatus("أستمع… (Google)", "busy");
    };

    recognizer.onresult = (e) => {
      if (finished || r.discard || state.qid !== myQ) return;   // أُلغي أو تغيّر السؤال

      let text = "";
      let final = false;
      for (let i = e.resultIndex; i < e.results.length; i++) {
        text += e.results[i][0].transcript;
        if (e.results[i].isFinal) final = true;
      }
      input.value = text.trim();
      heard = input.value;
      if (final) {
        finished = true;
        const value = input.value;
        try { recognizer && recognizer.stop(); } catch {}   // نسد الجلسة فوراً حتى يگدر المايك يشتغل للسؤال الجاي
        setTimeout(() => { if (state.awaiting && value && state.qid === myQ && !r.discard) deliver(value, "google", myQ, t0); }, 100);   // كان 350 مللي ثانية: تأخير بلا داعي
      }
    };

    recognizer.onerror = (e) => {
      if (e.error === "language-not-supported" && micLang !== "ar-SA") {
        micLang = "ar-SA";
        setTimeout(startRecognition, 50);
        return;
      }
      if (e.error === "network" || e.error === "service-not-allowed") {
        // ما وصل لـ Google (نت مقطوع/ضعيف أو الخدمة ممنوعة): نرجع للمحلي تلقائياً بعد ما ينتهي هذا التعرف
        if (fallbackToLocal(e.error === "network" ? "ما وصلت لـ Google" : "خدمة Google غير متاحة")) restartLocal = true;
        return;
      }
      if (e.error === "not-allowed" || e.error === "audio-capture") r.fatal = true;   // لا إعادة تلقائية
      if (e.error === "not-allowed") toast("لم يُسمح باستخدام المايك.");
      else if (e.error === "no-speech") { if (!auto) toast("لم أسمع صوتاً، جرّب مرة أخرى."); }
      else if (e.error === "audio-capture") toast("ما لگيت مايك يشتغل.");
      else if (e.error !== "aborted") toast("خطأ بالتعرف على الصوت: " + e.error);
    };

    recognizer.onend = () => {
      if (recognizer === r) recognizer = null;
      listening = false;
      // شكوى المستخدم 2026-11-28: «كتب نعم ووقف ما داس انتر» — Google أنهى الجلسة بالنص المؤقت بلا isFinal
      // (يحدث مع الكلمات القصيرة)، فبقي النص في الخانة بلا إرسال. نرسله إذا لم يُعدَّل باليد ولم يتغيّر السؤال.
      if (!finished && heard && !r.discard && !restartLocal && state.awaiting && state.qid === myQ && input.value.trim() === heard) {
        finished = true;
        const value = heard;
        setTimeout(() => { if (state.awaiting && state.qid === myQ && input.value.trim() === value) deliver(value, "google", myQ, t0); }, 60);
      }
      if (restartLocal) {                       // فشل Google: نبدأ التسجيل المحلي مباشرة
        restartLocal = false;
        micBtn.classList.remove("recording");
        if (state.awaiting && !state.ended) setTimeout(() => startRecording(auto), 150);
        return;
      }
      micBtn.classList.remove("recording");
      notifyMicIdle();
      // جلسة تلقائية انتهت بلا كلام (no-speech أو سكوت): نعيد بهدوء
      if (auto && !finished && !heard && !r.discard && !r.fatal && state.qid === myQ) autoMicMissed(myQ, "no-speech");
      if (!state.ended) setStatus(state.awaiting ? "ينتظر ردك" : "يفكّر…", state.awaiting ? "" : "busy");
    };

    try {
      recognizer.start();
    } catch {
      listening = false;
      if (recognizer === r) recognizer = null;
      micBtn.classList.remove("recording");
      notifyMicIdle();
      toast("تعذر تشغيل المايك.");
    }
  }

  /* ----------------------------- المظهر ----------------------------- */

  function applyTheme(theme) {
    state.theme = theme;
    document.documentElement.dataset.theme = theme;
    store.set("ui.theme", theme);
  }

  // تبديل المظهر بدائرة تتسع من الزر (View Transitions)، وبدونها تبديل عادي
  themeBtn.addEventListener("click", () => {
    const next = state.theme === "dark" ? "light" : "dark";
    const calm = false;
    if (!document.startViewTransition || calm) return applyTheme(next);
    const r = themeBtn.getBoundingClientRect();
    const x = r.left + r.width / 2, y = r.top + r.height / 2;
    const end = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
    const t = document.startViewTransition(() => applyTheme(next));
    t.ready.then(() => document.documentElement.animate(
      { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${end}px at ${x}px ${y}px)`] },
      { duration: 650, easing: "cubic-bezier(.2, .8, .2, 1)", pseudoElement: "::view-transition-new(root)" })).catch(() => {});
  });

  /* ----------------------------- الشريط الجانبي ----------------------------- */

  function openSidebar() { app.classList.add("sidebar-open"); }
  function closeSidebar() { app.classList.remove("sidebar-open"); }

  const wide = () => matchMedia("(min-width: 1025px)").matches;
  // الشاشة العريضة: الشريط يُطوى ويُفتح (ويتذكر)، والضيقة: يطلع فوق المحتوى
  if (store.get("ui.sidebar", "1") === "0") app.classList.add("sidebar-collapsed");
  menuBtn.addEventListener("click", () => {
    if (!wide()) return openSidebar();
    const off = app.classList.toggle("sidebar-collapsed");
    store.set("ui.sidebar", off ? "0" : "1");
  });

  // الكتاب: يُظهر ويُخفى (العريضة: نصف الشاشة، الضيقة: فوق المحادثة)
  const docToggle = $("#docToggle");
  function syncDocBtn() {
    const on = wide() ? !app.classList.contains("doc-hidden") : app.classList.contains("doc-open");
    docToggle.classList.toggle("active", on);
    docToggle.setAttribute("aria-pressed", on ? "true" : "false");
  }
  if (store.get("ui.doc", "1") === "0") app.classList.add("doc-hidden");
  docToggle.addEventListener("click", () => {
    if (wide()) store.set("ui.doc", app.classList.toggle("doc-hidden") ? "0" : "1");
    else app.classList.toggle("doc-open");
    syncDocBtn();
  });
  $("#docClose").addEventListener("click", () => { app.classList.remove("doc-open"); syncDocBtn(); });
  matchMedia("(min-width: 1025px)").addEventListener("change", syncDocBtn);
  syncDocBtn();
  $("#docOpen").addEventListener("click", () => doc.saved && openInWord(doc.saved));
  $("#docPrint").addEventListener("click", (e) => doc.saved && printFile(doc.saved, e.currentTarget));
  scrim.addEventListener("click", closeSidebar);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSidebar(); });

  /* ----------------------------- صور الأوليات ----------------------------- */
  // الصور من الموبايل (صفحة /m) أو من هنا (📎 أو سحب وإفلات) تُرسل إلى /api/photos، والقراءة تصل كحدث «photo»
  // (reading ثم done/error)، وقيمها تظهر أزراراً «📷 …» على السؤال المناسب (الخادم يضيفها لخيارات السؤال).

  function photoCard(ev) {
    let wrap = chat.querySelector(`[data-photo="${ev.id}"]`);
    if (!wrap) {
      wrap = addMessage("assistant", "");
      wrap.classList.add("photo-card");
      wrap.dataset.photo = ev.id;
    }
    const bubble = $(".bubble", wrap);
    bubble.innerHTML = "";
    const src = ev.source === "phone" ? " من الموبايل" : "";
    if (window.Avatar) {                       // قراءة صورة الكتاب: عدسة على الورقة، ثم فرح أو حزن
      Avatar.bg(ev.status === "reading" ? "reading" : null);
      if (ev.status === "done") Avatar.flash("happy", 1400);
      else if (ev.status === "error") Avatar.flash("error", 1800);
    }
    if (ev.status === "reading") {
      const t = el("div", "bubble-text");
      t.append(el("span", "photo-spin"), document.createTextNode(`جارٍ قراءة ${ev.count > 1 ? ev.count + " صور" : "صورة"} الكتاب${src}…`));
      bubble.appendChild(t);
    } else {
      bubble.appendChild(el("div", "bubble-text", ev.status === "error"
        ? "📷 تعذرت قراءة صورة الكتاب: " + (ev.error || "")
        : "📷 قراءة صورة الكتاب" + (ev.via === "windows" ? " (بلا إنترنت)" : "")));
    }
    const thumbs = el("div", "photo-thumbs");
    for (let i = 1; i <= (ev.count || 0); i++) {
      const a = el("a");
      a.href = `/api/photo/${ev.id}/${i}.jpg`;
      a.target = "_blank";
      a.rel = "noopener";
      const img = el("img");
      img.src = a.href;
      img.alt = `صورة ${i}`;
      img.loading = "lazy";
      a.appendChild(img);
      thumbs.appendChild(a);
    }
    bubble.appendChild(thumbs);
    if (ev.status === "done") {
      const dl = el("dl", "photo-rows");
      (ev.rows || []).forEach((r) => dl.append(el("dt", null, r.label), el("dd", null, r.value)));
      bubble.appendChild(dl);
      (ev.warnings || []).forEach((w) => bubble.appendChild(el("div", "photo-warn", "⚠ " + w)));
      if (ev.note) bubble.appendChild(el("p", "photo-note", ev.note));
      bubble.appendChild(el("p", "photo-note", "القيم تظهر كأزرار «📷» عند السؤال المناسب، وتُراجع قبل الاعتماد."));
    }
    scrollDown();
  }

  // تصغير الصورة قبل الإرسال (أطول ضلع 2000 بكسل JPEG): يكفي للقراءة وأخف بكثير
  async function shrinkImage(file) {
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
    const k = Math.min(1, 2000 / Math.max(src.width, src.height));
    const c = document.createElement("canvas");
    c.width = Math.round(src.width * k);
    c.height = Math.round(src.height * k);
    c.getContext("2d").drawImage(src, 0, 0, c.width, c.height);
    return c.toDataURL("image/jpeg", 0.85);
  }

  async function uploadPhotos(files) {
    files = [...files].filter((f) => f.type.startsWith("image/")).slice(0, 6);
    if (!files.length) { toast("اختر صوراً (JPG أو PNG)"); return; }
    toast(`جارٍ إرسال ${files.length > 1 ? files.length + " صور" : "الصورة"}…`);
    try {
      const images = [];
      for (const f of files) images.push(await shrinkImage(f));
      const res = await fetch("/api/photos", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ images, source: "pc" }) });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data.ok === false) throw new Error(data.error || "تعذر الإرسال");
    } catch (err) {
      toast(err.message || "تعذر إرسال الصور");
    }
  }

  const attachInput = $("#attachInput");
  $("#attachBtn").addEventListener("click", () => attachInput.click());
  attachInput.addEventListener("change", () => { uploadPhotos(attachInput.files); attachInput.value = ""; });
  chat.addEventListener("dragover", (e) => {
    if ([...(e.dataTransfer?.items || [])].some((i) => i.kind === "file")) { e.preventDefault(); chat.classList.add("drop-over"); }
  });
  chat.addEventListener("dragleave", () => chat.classList.remove("drop-over"));
  chat.addEventListener("drop", (e) => {
    chat.classList.remove("drop-over");
    if (!e.dataTransfer?.files?.length) return;
    e.preventDefault();
    uploadPhotos(e.dataTransfer.files);
  });

  // ربط الموبايل: رمز QR لرابط صفحة الكاميرا (فيه رمز الربط؛ الخادم يرفض غيره من الشبكة)
  const phonePanel = $("#phonePanel");
  async function openPhone() {
    closeSidebar();
    phonePanel.hidden = false;
    $("#phoneQr").innerHTML = "";
    $("#phoneUrl").textContent = "";
    $("#phoneErr").hidden = true;
    try {
      const data = await (await fetch("/api/phone")).json();
      if (!data.ok) throw new Error(data.error || "تعذر الربط");
      const qr = qrcode(0, "M");
      qr.addData(data.url);
      qr.make();
      $("#phoneQr").innerHTML = qr.createImgTag(6, 0);
      $("#phoneUrl").textContent = data.url.replace(/\?k=.*/, "");
      $("#phoneHttpsStep").hidden = !data.https;
    } catch (err) {
      $("#phoneQr").hidden = true;
      $("#phoneErr").textContent = err.message;
      $("#phoneErr").hidden = false;
      return;
    }
    $("#phoneQr").hidden = false;
  }
  const closePhone = () => { phonePanel.hidden = true; };
  $("#openPhone").addEventListener("click", openPhone);
  $("#phoneClose").addEventListener("click", closePhone);
  phonePanel.addEventListener("click", (e) => { if (e.target === phonePanel) closePhone(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !phonePanel.hidden) closePhone(); });

  /* ----------------------------- ربط الأحداث ----------------------------- */

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const pick = window.OptFilter && optionBar.classList.contains("filtering") ? OptFilter.picked(optionBar) : null;
    if (state.awaiting) send(pick || input.value);   // مطابق واحد (أو المحدد بالأسهم) من القائمة المفلترة: رقمه
    else if (input.value.trim()) toast("انتظر رد المساعد…");
  });

  // الكتابة باليد تسد المايك: كان المايك التلقائي (فُتح قبل أول حرف) يكتب ما يسمعه فوق النص ويقفز المؤشر للآخر
  input.addEventListener("input", filterOptions);
  input.addEventListener("input", () => { if (window.Avatar) Avatar.typing(); });     // ينظر لما تكتب
  input.addEventListener("keydown", (e) => {        // الأسهم بين الأماكن المطابقة
    if ((e.key === "ArrowDown" || e.key === "ArrowUp") && optionBar.classList.contains("filtering")
        && OptFilter.move(optionBar, e.key === "ArrowDown" ? 1 : -1)) e.preventDefault();
  });
  input.addEventListener("input", (e) => {
    if (!e.isTrusted) return;
    cancelAutoMic();
    if (listening || rec || recognizer) abortListening();
  });

  // المؤشر لا يضيع أثناء الكتابة: إذا خرج التركيز من الخانة إلى «لا شيء» (عنصر اختفى، زر تعطّل…)
  // بلا ضغطة من المستخدم ← يرجع لها. الضغط على مكان آخر أو تحديد نص أو نافذة ثانية لا يُمس.
  let lastPointer = 0;
  document.addEventListener("pointerdown", () => { lastPointer = performance.now(); }, true);
  input.addEventListener("blur", (e) => {
    if (e.relatedTarget || !state.awaiting || state.ended) return;
    setTimeout(() => {
      if (!document.hasFocus() || performance.now() - lastPointer < 400) return;
      const a = document.activeElement;
      if (a && a !== document.body && a !== document.documentElement) return;   // تركيز مقصود على عنصر آخر
      if (String(window.getSelection && window.getSelection()).trim()) return;   // يحدد نصاً
      if (document.querySelector(".panel:not([hidden])")) return;                // لوحة مفتوحة
      console.debug("[focus] رجع التركيز لخانة الكتابة");
      try { input.focus({ preventScroll: true }); } catch { input.focus(); }
    }, 0);
  });

  micBtn.addEventListener("click", toggleMic);
  newChatBtn.addEventListener("click", () => startNewChat());
  backBtn.addEventListener("click", () => send("رجوع"));     // نفس قول «رجوع»: الحوار يرجع للسؤال السابق
  // مسح رسائل المحادثة والبدء من جديد (الكتب المحفوظة لا تُمس). يسأل فقط إذا كتب المستخدم شيئاً
  $("#clearChatBtn").addEventListener("click", () => {
    if (chat.querySelector(".msg.user") && !confirm("مسح المحادثة والبدء من جديد؟\nالكتب المحفوظة لا تُمس، والأمر غير المحفوظ يضيع.")) return;
    startNewChat();
  });
  // لـ manage.js (صفحتا الموظفين والأرشيف)
  window.App = { toast, printFile, openInWord, startNewChat, closeSidebar, refreshHistory: loadHistory, ICON,
    sendHidden: (text) => send(text, "typed", true),
    _mic: { AM, isEcho, normAr, ttsHeard } };
  $("#refreshHistory").addEventListener("click", loadHistory);

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    loadHistory();
    // رجع للصفحة والسؤال ينتظر: المايك التلقائي يكمل (كان يتوقف بصمت إذا وصل السؤال والصفحة مخفية)
    if (state.autoMic && state.awaiting && !state.ended && !micBusy() && AM.phase !== "wait-tts" && AM.phase !== "wait-mic")
      scheduleAutoMic(AM.q !== state.qid, 300);
  });

  // الأفاتار (avatar.js): يقرأ الحالة كل إطار، والمهام (التجهيز/الطباعة) والنتائج تُبلَّغ عند حدوثها
  const AV = window.Avatar || { bind() {}, task() {}, flash() {}, attachAudio() {} };
  AV.bind({
    isSpeaking: () => state.tts && isSpeaking(),
    isListening: () => listening || !!rec || micBtn.classList.contains("recording"),
    isAwaiting: () => state.awaiting && !state.ended,
    isBusy: () => !!state.busy || !!typingEl,
    isEnded: () => !!state.ended,
    isFresh: () => !chat.querySelector(".msg.user") && !state.ended,      // قبل أول جواب: أكبر
    inputEl: () => input,
  });

  /* ----------------------------- البدء ----------------------------- */

  applyTheme(state.theme);
  updateTtsBtn();
  sendBtn.disabled = true;
  loadHistory();
  checkLocalVoice();
  poll();
  setTimeout(() => postUi({ report: true }), 1500);    // بعد إعادة أحداث «ui» القديمة: الحالة الفعلية للموبايل
})();
