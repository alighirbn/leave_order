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
  const state = { since: 0, started: null, awaiting: false, ended: false, pending: [], cards: {} };
  const MAX_SIDE = 2000;           // يكفي للقراءة، وأصغر بكثير من صورة الكاميرا (4–8 MB)

  function setStatus(text, cls) {
    $("#statusText").textContent = text;
    $("#dot").className = "dot " + (cls || "");
  }

  /* ---------------- السؤال الحالي ---------------- */
  function showQuestion(text, options) {
    const q = $("#question");
    q.textContent = text || "";
    q.classList.toggle("wait", !text);
    const box = $("#opts");
    box.innerHTML = "";
    (options || []).forEach((o) => {
      const b = el("button", String(o.label || "").startsWith("📷") ? "photo" : "", o.label || o.value);
      b.type = "button";
      b.addEventListener("click", () => send(String(o.value)));
      box.appendChild(b);
    });
    refresh();
  }

  function refresh() {
    const on = state.awaiting && !state.ended;
    $("#sendBtn").disabled = !on;
    document.querySelectorAll("#opts button").forEach((b) => { b.disabled = !on; });
  }

  async function send(text) {
    text = String(text || "").trim();
    if (!text || !state.awaiting) return;
    state.awaiting = false;
    refresh();
    try {
      const r = await fetch("/api/input", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, via: "phone" }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok || d.ok === false) throw new Error(d.error || "تعذر الإرسال");
      $("#input").value = "";
      $("#question").classList.add("wait");
    } catch (e) {
      state.awaiting = true;
      refresh();
      alert(e.message);
    }
  }

  $("#form").addEventListener("submit", (e) => { e.preventDefault(); send($("#input").value); });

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
      if (state.pending.length >= 6) { alert("حتى 6 صور للكتاب الواحد."); break; }
      try {
        state.pending.push(await shrink(f));
      } catch {
        alert("تعذر فتح الصورة.");
      }
    }
    drawPending();
  }

  function drawPending() {
    const t = $("#thumbs");
    t.innerHTML = "";
    state.pending.forEach((u) => { const i = el("img"); i.src = u; i.alt = "صورة"; t.appendChild(i); });
    const n = state.pending.length;
    $("#uploadBtn").hidden = !n;
    $("#clearBtn").hidden = !n;
    $("#uploadBtn").textContent = `إرسال للقراءة (${n} ${n === 1 ? "صورة" : n === 2 ? "صورتان" : "صور"})`;
    $("#camBtn").textContent = n ? "📷 صورة أخرى لنفس الكتاب" : "📷 صوّر الكتاب";
  }

  $("#camBtn").addEventListener("click", () => $("#camInput").click());
  $("#galleryBtn").addEventListener("click", () => $("#galleryInput").click());
  $("#camInput").addEventListener("change", (e) => { addFiles([...e.target.files]); e.target.value = ""; });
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
    } catch (e) {
      alert(e.message);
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
    const h = el("h3");
    if (ev.status === "reading") {
      h.append(el("span", "spin"), el("span", null, `جارٍ قراءة ${ev.count || ""} ${ev.count > 1 ? "صور" : "صورة"}…`));
      card.appendChild(h);
      return;
    }
    if (ev.status === "error") {
      card.append(el("h3", null, "📷 صورة الكتاب"), el("div", "err", ev.error || "تعذرت القراءة"));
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

  /* ---------------- الأحداث ---------------- */
  function handle(ev) {
    switch (ev.type) {
      case "say": showQuestion(ev.text, ev.options); break;
      case "await": state.awaiting = true; refresh(); break;
      case "user": state.awaiting = false; refresh(); break;
      case "preview": showQuestion("المعاينة معروضة على شاشة الحاسبة: " + (ev.title || ""), []); break;
      case "photo": photoCard(ev); break;
      case "file": showQuestion("✓ تم حفظ الكتاب: " + (ev.person || ev.name || ""), []); break;
      case "end": state.ended = true; showQuestion("انتهت المحادثة. ابدأ أمراً جديداً من الحاسبة.", []); break;
      default: break;
    }
  }

  async function poll() {
    for (;;) {
      try {
        const r = await fetch(`/api/events?since=${state.since}`, { cache: "no-store" });
        if (r.status === 403) { setStatus("غير مربوط: امسح رمز QR من الحاسبة", "off"); return; }
        const d = await r.json();
        if (state.started !== null && d.started !== state.started) {      // محادثة جديدة على الحاسبة
          state.since = 0; state.ended = false; state.cards = {};
          $("#readings").innerHTML = "";
          state.started = d.started;
          continue;
        }
        state.started = d.started;
        (d.events || []).forEach(handle);
        state.since = d.next;
        state.awaiting = !!d.awaiting && !d.closed;
        state.ended = !!d.closed;
        refresh();
        setStatus("متصل بالحاسبة", "on");
      } catch {
        setStatus("انقطع الاتصال… إعادة المحاولة", "off");
        await new Promise((ok) => setTimeout(ok, 2000));
      }
    }
  }
  poll();
})();
