/* =====================================================================
   لوحتا «الموظفون» و«الأرشيف» — تعتمد على window.App من app.js
   ===================================================================== */
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const App = window.App || {};
  const toast = App.toast || ((m) => alert(m));

  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  };
  const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
  async function api(url, body) {
    const opt = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : { cache: "no-store" };
    const res = await fetch(url, opt);
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.ok === false) throw new Error(data.error || "تعذر الاتصال بالخادم");
    return data;
  }

  /* ----------------------------- اللوحات ----------------------------- */
  let lastFocus = null;
  function openPanel(panel, focusSel) {
    lastFocus = document.activeElement;
    App.closeSidebar && App.closeSidebar();
    panel.hidden = false;
    const f = $(focusSel, panel);
    if (f) setTimeout(() => f.focus(), 30);
  }
  function closePanel(panel) {
    panel.hidden = true;
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }
  document.querySelectorAll(".panel").forEach((panel) => {
    panel.addEventListener("click", (e) => {
      if (e.target === panel || e.target.closest("[data-close]")) closePanel(panel);
    });
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    const open = [...document.querySelectorAll(".panel")].find((p) => !p.hidden);
    if (open) { e.stopPropagation(); closePanel(open); }
  });

  /* ----------------------------- الموظفون ----------------------------- */
  const peoplePanel = $("#peoplePanel");
  const peopleList = $("#peopleList");
  const peopleSearch = $("#peopleSearch");
  const form = $("#personForm");
  const STAFF = { literacy: "ملاك محو الامية", general: "ملاك المديرية", contract: "عقد" };
  const FIELD = { gender: "الجنس", staff: "جهة الملاك", job_desc: "الوصف", place: "المكان", specialty: "الاختصاص", position: "المنصب", added: "مضاف يدوياً" };
  let editing = null;          // الاسم الأصلي للشخص المفتوح (أو "" لشخص جديد)

  async function loadPlaces() {
    try {
      const data = await api("/api/places");
      const dl = $("#placesList");
      dl.innerHTML = "";
      (data.items || []).forEach((p) => {
        const o = document.createElement("option");
        o.value = p.name;
        o.label = `${p.n}) ${p.kind}`;
        o.dataset.kind = p.kind;
        dl.appendChild(o);
      });
    } catch { /* القائمة اختيارية */ }
  }

  async function searchPeople() {
    const q = peopleSearch.value.trim();
    try {
      const data = await api("/api/people?q=" + encodeURIComponent(q) + "&limit=150");
      $("#peopleCount").textContent = data.total > data.items.length ? `${data.items.length} من ${data.total}` : `${data.total}`;
      renderPeople(data.items || []);
    } catch (e) { toast(e.message); }
  }

  function renderPeople(items) {
    peopleList.innerHTML = "";
    if (!items.length) { peopleList.appendChild(el("div", "list-empty", "لا توجد نتائج")); return; }
    items.forEach((p) => {
      const row = el("button", "list-row");
      row.type = "button";
      if (editing === p.name) row.classList.add("active");
      const main = el("span", "lr-main");
      main.appendChild(el("b", null, p.name));
      main.appendChild(el("span", null, p.job_text || (p.place.name ? `${p.place.kind} ${p.place.name}` : "—")));
      row.appendChild(main);
      const tags = el("span", "lr-tags");
      if (!p.gender) tags.appendChild(el("span", "tag warn", "الجنس؟"));
      if (p.staff) tags.appendChild(el("span", "tag", STAFF[p.staff]));
      else tags.appendChild(el("span", "tag warn", "الملاك؟"));
      if ((p.manual || []).length) tags.appendChild(el("span", "tag accent", "مصحّح"));
      row.appendChild(tags);
      row.addEventListener("click", () => openPerson(p));
      peopleList.appendChild(row);
    });
  }

  function openPerson(p) {
    editing = p ? p.name : "";
    form.hidden = false;
    $("#personFormTitle").textContent = p ? "تعديل: " + p.name : "إضافة شخص جديد";
    form.name.value = p ? p.name : "";
    form.gender.value = p ? p.gender : "";
    form.staff.value = p ? p.staff : "";
    form.job_desc.value = p ? p.job_desc : "";
    form.place_name.value = p ? p.place.name : "";
    form.place_kind.value = (p && p.place.kind) || "مدرسة";
    form.specialty.value = p ? p.specialty : "";
    form.position.value = p ? p.position : "";
    const man = (p && p.manual) || [];
    $("#personManual").textContent = man.length
      ? "مصحّح يدوياً (يحافظ عليه الاستيراد): " + man.map((f) => FIELD[f] || f).join("، ")
      : (p ? "من ملف المحافظة. أي تعديل هنا يبقى بعد الاستيراد القادم." : "");
    $("#deletePerson").hidden = !p;
    peopleList.querySelectorAll(".list-row").forEach((r) => r.classList.toggle("active", r.querySelector("b").textContent === editing));
    form.name.focus();
  }

  form.place_name.addEventListener("change", () => {       // اختيار مكان موجود يضبط نوعه
    const o = [...$("#placesList").options].find((x) => x.value === form.place_name.value);
    if (o && o.dataset.kind) form.place_kind.value = o.dataset.kind;
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const person = {
      name: form.name.value, gender: form.gender.value, staff: form.staff.value, job_desc: form.job_desc.value,
      place: { name: form.place_name.value, kind: form.place_kind.value },
      specialty: form.specialty.value, position: form.position.value,
    };
    try {
      const data = await api("/api/people/save", { original: editing, person });
      toast(data.message || "تم الحفظ");
      editing = data.person.name;
      openPerson(data.person);
      peopleSearch.value = peopleSearch.value || "";
      searchPeople();
      loadPlaces();
    } catch (err) { toast(err.message); }
  });

  $("#cancelPerson").addEventListener("click", () => { form.hidden = true; editing = null; searchPeople(); });
  $("#deletePerson").addEventListener("click", async () => {
    if (!editing || !confirm(`حذف «${editing}» من القاعدة؟\nإذا كان من ملف المحافظة فلن يرجع مع الاستيراد القادم.`)) return;
    try {
      const data = await api("/api/people/delete", { name: editing });
      toast(data.message || "تم الحذف");
      form.hidden = true; editing = null;
      searchPeople();
    } catch (err) { toast(err.message); }
  });
  $("#addPerson").addEventListener("click", () => openPerson(null));
  peopleSearch.addEventListener("input", debounce(searchPeople, 200));
  $("#openPeople").addEventListener("click", () => {
    openPanel(peoplePanel, "#peopleSearch");
    searchPeople();
    loadPlaces();
  });

  /* ----------------------------- الأماكن ----------------------------- */
  const placesPanel = $("#placesPanel");
  const placesBox = $("#placesListBox");
  const placesSearch = $("#placesSearch");
  const pform = $("#placeForm");
  let allPlaces = [];
  let editingPlace = null;        // الاسم الأصلي (أو "" لمكان جديد)

  async function loadPlacesList() {
    try {
      allPlaces = (await api("/api/places/list")).items || [];
      renderPlaces();
    } catch (e) { toast(e.message); }
  }

  function renderPlaces() {
    const toks = placesSearch.value.trim().split(/\s+/).filter(Boolean);
    const items = allPlaces.filter((p) => toks.every((t) => (p.kind + " " + p.name).includes(t)));
    $("#placesCount").textContent = items.length === allPlaces.length ? `${allPlaces.length}` : `${items.length} من ${allPlaces.length}`;
    placesBox.innerHTML = "";
    if (!items.length) { placesBox.appendChild(el("div", "list-empty", "لا توجد نتائج")); return; }
    items.forEach((p) => {
      const row = el("button", "list-row" + (editingPlace === p.name ? " active" : ""));
      row.type = "button";
      row.appendChild(el("span", "place-n", String(p.n)));
      const main = el("span", "lr-main");
      main.appendChild(el("b", null, p.name));
      main.appendChild(el("span", null, p.people ? `${p.people} موظف مربوط به` : "لا موظفين مربوطين"));
      row.appendChild(main);
      const tags = el("span", "lr-tags");
      tags.appendChild(el("span", "tag" + (p.kind === "مدرسة" || p.kind === "مركز" ? " accent" : ""), p.kind));
      row.appendChild(tags);
      row.addEventListener("click", () => openPlace(p));
      placesBox.appendChild(row);
    });
  }

  function openPlace(p) {
    editingPlace = p ? p.name : "";
    pform.hidden = false;
    $("#placeFormTitle").textContent = p ? `تعديل المكان رقم ${p.n}` : "إضافة مكان جديد";
    pform.name.value = p ? p.name : "";
    pform.kind.value = p ? p.kind : "مدرسة";
    $("#placeNote").textContent = p
      ? (p.people ? `مربوط بـ ${p.people} موظف: تعديل الاسم أو النوع يتحدث عندهم أيضاً (في مكانهم ووصفهم). الرقم ${p.n} يبقى كما هو.`
                  : `الرقم ${p.n} يبقى كما هو بعد التعديل.`)
      : "يُضاف في آخر القائمة فلا تتغير أرقام الأماكن الموجودة.";
    $("#deletePlace").hidden = !p;
    renderPlaces();
    pform.name.focus();
  }

  pform.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const data = await api("/api/places/save", { original: editingPlace, name: pform.name.value, kind: pform.kind.value });
      toast(data.message || "تم الحفظ");
      await loadPlacesList();
      const name = pform.name.value.trim().replace(/^(مدرسة|مدرسه|مركز)\s+/, "");
      const now = allPlaces.find((p) => p.name === name);
      if (now) openPlace(now); else { pform.hidden = true; editingPlace = null; }
    } catch (err) { toast(err.message); }
  });
  $("#cancelPlace").addEventListener("click", () => { pform.hidden = true; editingPlace = null; renderPlaces(); });
  $("#deletePlace").addEventListener("click", async () => {
    const p = allPlaces.find((x) => x.name === editingPlace);
    if (!p) return;
    const warn = p.people ? `\n${p.people} موظف مربوط به سيصير بلا مكان محفوظ (يُسأل عنه في الأمر).` : "";
    if (!confirm(`حذف «${p.kind} ${p.name}» (رقم ${p.n})؟${warn}\nالأماكن بعده تتقدم رقماً واحداً، ولن يرجع مع الاستيراد القادم.`)) return;
    try {
      const data = await api("/api/places/delete", { name: p.name });
      toast(data.message || "تم الحذف");
      pform.hidden = true; editingPlace = null;
      loadPlacesList();
    } catch (err) { toast(err.message); }
  });
  $("#addPlace").addEventListener("click", () => openPlace(null));
  placesSearch.addEventListener("input", debounce(renderPlaces, 120));
  $("#openPlaces").addEventListener("click", () => { openPanel(placesPanel, "#placesSearch"); loadPlacesList(); });

  /* ------------------- الجهات وأغراض التأييد (قائمتان محفوظتان) ------------------- */
  const partiesPanel = $("#partiesPanel");
  const partiesBox = $("#partiesListBox");
  const partiesSearch = $("#partiesSearch");
  const tform = $("#partyForm");
  const LISTS = {
    parties: { one: "الجهة", label: "اسم الجهة", ph: "مثل: نقابة المعلمين/ فرع النجف الاشرف",
               note: "تُكتب في التأييد بعد «إلى/» كما هي هنا.", newNote: "تُضاف في أول القائمة. اكتبها بدون «إلى/».",
               empty: "لا توجد جهات بعد. تُحفظ تلقائياً بعد كل تأييد، أو أضفها من «+ إضافة»." },
    purposes: { one: "الغرض", label: "الغرض", ph: "مثل: احتساب شهادة (البكالوريوس)",
                note: "يُكتب في التأييد بعد «لغرض» كما هو هنا.", newNote: "يُضاف في أول القائمة. اكتبه بدون «لغرض».",
                empty: "لا توجد أغراض بعد. تُحفظ تلقائياً بعد كل تأييد، أو أضفها من «+ إضافة»." },
  };
  let listKey = "parties";
  let allParties = [];
  let editingParty = null;        // القيمة الأصلية (أو "" لجديدة)

  async function loadParties() {
    try {
      allParties = (await api("/api/parties?list=" + listKey)).items || [];
      renderParties();
    } catch (e) { toast(e.message); }
  }

  function renderParties() {
    const L = LISTS[listKey];
    const toks = partiesSearch.value.trim().split(/\s+/).filter(Boolean);
    const items = allParties.filter((p) => toks.every((t) => p.name.includes(t)));
    $("#partiesCount").textContent = items.length === allParties.length ? `${allParties.length}` : `${items.length} من ${allParties.length}`;
    partiesBox.innerHTML = "";
    if (!items.length) { partiesBox.appendChild(el("div", "list-empty", allParties.length ? "لا توجد نتائج" : L.empty)); return; }
    items.forEach((p) => {
      const row = el("button", "list-row" + (editingParty === p.name ? " active" : ""));
      row.type = "button";
      row.appendChild(el("span", "place-n", String(p.n)));
      const main = el("span", "lr-main");
      main.appendChild(el("b", null, p.name));
      row.appendChild(main);
      row.addEventListener("click", () => openParty(p));
      partiesBox.appendChild(row);
    });
  }

  function openParty(p) {
    const L = LISTS[listKey];
    editingParty = p ? p.name : "";
    tform.hidden = false;
    $("#partyFormTitle").textContent = p ? `تعديل ${L.one} رقم ${p.n}` : `إضافة ${L.one}`;
    $("#partyLabel").textContent = L.label;
    tform.name.placeholder = L.ph;
    tform.name.value = p ? p.name : "";
    $("#partyNote").textContent = p ? `${L.note} الرقم = رقمه في سؤال التأييد (المستعمل مؤخراً يطلع أولاً).` : L.newNote;
    $("#deleteParty").hidden = !p;
    renderParties();
    tform.name.focus();
  }

  function switchList(key) {
    listKey = key;
    $("#partiesTabs").querySelectorAll("button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.list === key)));
    tform.hidden = true; editingParty = null; partiesSearch.value = "";
    loadParties();
  }
  $("#partiesTabs").querySelectorAll("button").forEach((b) => b.addEventListener("click", () => switchList(b.dataset.list)));

  tform.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const data = await api("/api/parties/save", { list: listKey, original: editingParty, name: tform.name.value });
      toast(data.message || "تم الحفظ");
      await loadParties();
      const name = tform.name.value.trim().replace(/^(إلى|الى)\s*\/\s*/, "").replace(/^لغرض\s+/, "");
      const now = allParties.find((p) => p.name === name);
      if (now) openParty(now); else { tform.hidden = true; editingParty = null; }
    } catch (err) { toast(err.message); }
  });
  $("#cancelParty").addEventListener("click", () => { tform.hidden = true; editingParty = null; renderParties(); });
  $("#deleteParty").addEventListener("click", async () => {
    const p = allParties.find((x) => x.name === editingParty);
    if (!p || !confirm(`حذف «${p.name}»؟`)) return;
    try {
      const data = await api("/api/parties/delete", { list: listKey, name: p.name });
      toast(data.message || "تم الحذف");
      tform.hidden = true; editingParty = null;
      loadParties();
    } catch (err) { toast(err.message); }
  });
  $("#addParty").addEventListener("click", () => openParty(null));
  partiesSearch.addEventListener("input", debounce(renderParties, 120));
  $("#openParties").addEventListener("click", () => { openPanel(partiesPanel, "#partiesSearch"); switchList("parties"); });

  /* ------------------------- المراجع والموقّعون ------------------------- */
  const refsPanel = $("#refsPanel");
  const refsBody = $("#refsBody");
  const todayIso = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

  async function loadRefs() {
    try {
      const data = await api("/api/refs");
      refsBody.innerHTML = "";
      (data.sections || []).forEach(renderRefSection);
    } catch (e) { toast(e.message); }
  }

  function refRow(item, field) {
    const r = el("div", "ref-row");
    const d = document.createElement("input"); d.type = "date"; d.value = item.from || ""; d.dir = "ltr";
    const v = document.createElement("input"); v.value = item.value || "";
    v.placeholder = field === "name" ? "الاسم كما يُكتب في التوقيع" : "الرقم والتاريخ، مثل: 4/1/4124 في 3/9/2026";
    const del = el("button", "icon-btn ref-del"); del.type = "button"; del.title = "حذف السطر"; del.textContent = "✕";
    del.addEventListener("click", () => r.remove());
    r.append(d, v, del);
    return r;
  }

  function renderRefSection(sec) {
    const box = el("section", "ref-sec");
    const head = el("div", "ref-head");
    head.appendChild(el("h3", null, sec.title));
    head.appendChild(el("span", "tag accent", sec.current ? "الساري اليوم: " + sec.current : "لا يوجد سطر ساري اليوم"));
    box.appendChild(head);
    box.appendChild(el("p", "form-note", sec.hint));
    const rows = el("div", "ref-rows");
    sec.items.forEach((it) => rows.appendChild(refRow(it, sec.field)));
    box.appendChild(rows);
    const acts = el("div", "ref-acts");
    const add = el("button", "btn ghost sm", "+ سطر جديد"); add.type = "button";
    add.addEventListener("click", () => { const r = refRow({ from: todayIso(), value: "" }, sec.field); rows.appendChild(r); r.querySelectorAll("input")[1].focus(); });
    const save = el("button", "btn primary sm", "حفظ"); save.type = "button";
    save.addEventListener("click", async () => {
      const items = [...rows.querySelectorAll(".ref-row")].map((r) => {
        const [d, v] = r.querySelectorAll("input");
        return { from: d.value, value: v.value };
      });
      try {
        const data = await api("/api/refs/save", { key: sec.key, items });
        toast(data.message || "تم الحفظ");
        loadRefs();
      } catch (err) { toast(err.message); }
    });
    acts.append(add, save);
    box.appendChild(acts);
    refsBody.appendChild(box);
  }
  $("#openRefs").addEventListener("click", () => { openPanel(refsPanel); loadRefs(); });

  /* ----------------------------- الأرشيف ----------------------------- */
  const archivePanel = $("#archivePanel");
  const archiveList = $("#archiveList");
  const aq = $("#archiveSearch"), afrom = $("#archiveFrom"), ato = $("#archiveTo");

  async function searchArchive() {
    const qs = new URLSearchParams({ q: aq.value.trim(), from: afrom.value, to: ato.value });
    try {
      const data = await api("/api/archive?" + qs);
      $("#archiveCount").textContent = data.total > data.items.length ? `${data.items.length} من ${data.total}` : `${data.total}`;
      renderArchive(data.items || []);
    } catch (e) { toast(e.message); }
  }

  function iconBtn(cls, title, svg, onClick) {
    const b = el("button", cls);
    b.type = "button"; b.title = title; b.setAttribute("aria-label", title);
    b.innerHTML = svg;
    b.addEventListener("click", (e) => { e.stopPropagation(); onClick(b); });
    return b;
  }

  function renderArchive(items) {
    archiveList.innerHTML = "";
    if (!items.length) { archiveList.appendChild(el("div", "list-empty", "لا توجد أوامر مطابقة")); return; }
    let lastDay = "";
    items.forEach((it) => {
      const day = (it.when || "").slice(0, 10);
      if (day !== lastDay) { archiveList.appendChild(el("div", "day-head", day)); lastDay = day; }
      const row = el("div", "list-row");
      const main = el("span", "lr-main");
      main.appendChild(el("b", null, it.person));
      main.appendChild(el("span", null, `${it.kind} · ${(it.when || "").slice(11)}`));
      row.appendChild(main);
      const acts = el("span", "lr-acts");
      const sim = el("button", "btn ghost sm", "أمر مشابه");
      sim.type = "button";
      sim.disabled = !it.similar;
      sim.title = it.similar ? "يبدأ أمراً جديداً بنفس الإجابات، تراجعها وتعدّل ما تريد" : "أمر قديم: إجاباته غير محفوظة";
      sim.addEventListener("click", () => { closePanel(archivePanel); App.startNewChat && App.startNewChat(it.name); });
      acts.appendChild(sim);
      if (App.ICON) {
        acts.appendChild(iconBtn("h-dl", "فتح في Word", App.ICON.open, () => App.openInWord(it.name)));
        acts.appendChild(iconBtn("h-dl", "طباعة", App.ICON.print, (b) => App.printFile(it.name, b)));
        const dl = el("a", "h-dl"); dl.href = it.url; dl.download = it.name; dl.title = "تنزيل"; dl.innerHTML = App.ICON.download;
        acts.appendChild(dl);
      }
      acts.appendChild(iconBtn("h-dl h-del", "حذف", TRASH, () => deleteArchive({ name: it.name },
        `حذف «${it.kind}» لـ ${it.person}؟\nيُنقل الكتاب إلى مجلد احتياطي (backups) ويختفي من الأرشيف.`)));
      row.appendChild(acts);
      archiveList.appendChild(row);
    });
  }

  const TRASH = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16"/><path d="M10 11v6M14 11v6"/><path d="M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12"/><path d="M9 7V4h6v3"/></svg>';

  /* الحذف = نقل إلى مجلد احتياطي في backups (يمكن استرجاعه يدوياً) */
  async function deleteArchive(body, question) {
    if (!confirm(question)) return;
    try {
      const data = await api("/api/archive/delete", body);
      toast(data.message || "تم الحذف");
    } catch (e) {
      toast(e.message || "تعذر الحذف");
    }
    searchArchive();
    App.refreshHistory && App.refreshHistory();
  }
  $("#archiveDeleteAll").addEventListener("click", async () => {
    let total = 0;
    try { total = (await api("/api/archive")).total || 0; } catch (e) { /* يكمل بالسؤال العام */ }
    if (!total) { toast("الأرشيف فارغ"); return; }
    deleteArchive({ all: true }, `حذف كل الأرشيف (${total} كتاب)؟\nتُنقل كلها إلى مجلد احتياطي في backups ويصير الأرشيف فارغاً.`);
  });

  const refreshArchive = debounce(searchArchive, 200);
  [aq, afrom, ato].forEach((x) => x.addEventListener("input", refreshArchive));
  $("#openArchive").addEventListener("click", () => { openPanel(archivePanel, "#archiveSearch"); searchArchive(); });

  /* ----------------------------- الإحصائية ----------------------------- */
  const statsPanel = $("#statsPanel");
  const statsBody = $("#statsBody");
  let stats = null, statsFilter = "all", statsQuery = "";
  const pct = (n, t) => (t ? Math.round((n / t) * 100) : 0) + "%";
  const g = (o, k) => (o && o[k]) || 0;

  async function loadStats() {
    statsBody.innerHTML = "";
    statsBody.appendChild(el("div", "list-empty", "جارٍ الحساب…"));
    try { stats = await api("/api/stats"); renderStats(); }
    catch (e) { toast(e.message); }
  }

  function tile(num, label, sub, cls) {
    const t = el("div", "st-tile" + (cls ? " " + cls : ""));
    t.appendChild(el("b", null, String(num)));
    t.appendChild(el("span", null, label));
    if (sub) t.appendChild(el("small", null, sub));
    return t;
  }

  function section(title, note) {
    const box = el("section", "st-sec");
    const h = el("div", "st-sec-head");
    h.appendChild(el("h3", null, title));
    if (note) h.appendChild(el("span", "form-note", note));
    box.appendChild(h);
    return box;
  }

  function table(head, rows) {
    const wrap = el("div", "st-table-wrap");
    const t = el("table", "st-table");
    const tr = el("tr");
    head.forEach((h) => tr.appendChild(el("th", null, h)));
    t.appendChild(el("thead")).appendChild(tr);
    const tb = el("tbody");
    rows.forEach((r) => {
      const row = el("tr", r.cls || "");
      r.cells.forEach((c, j) => row.appendChild(el("td", j === 0 ? "st-name" : "num", c === 0 ? "–" : String(c))));
      if (r.onClick) { row.classList.add("st-click"); row.title = "عرض الموظفين"; row.addEventListener("click", r.onClick); }
      tb.appendChild(row);
    });
    t.appendChild(tb);
    wrap.appendChild(t);
    return wrap;
  }

  // يفتح صفحة الموظفين على بحث (اسم مكان أو شخص)
  function showPeople(q) {
    closePanel(statsPanel);
    peopleSearch.value = q;
    $("#openPeople").click();
  }

  const GROUP_HEAD = ["", "الأماكن", "المجموع", "ملاك المديرية", "ملاك محو الأمية", "عقد", "ذكور", "إناث", "الجنس؟", "مدراء", "معاونون", "مكلف", "منسب"];
  const groupCells = (name, b, places) => [name, places, b.total, g(b.staff, "general"), g(b.staff, "literacy"), g(b.staff, "contract"),
    g(b.gender, "m"), g(b.gender, "f"), g(b.gender, ""), g(b.role, "مدير"), g(b.role, "معاون"), g(b.tie, "مكلف"), g(b.tie, "منسب")];

  function renderStats() {
    const s = stats, a = s.all;
    statsBody.innerHTML = "";
    $("#statsCount").textContent = `${s.total} موظف`;
    const [sch, cen, oth] = s.groups;

    // البطاقات
    const tiles = el("div", "st-tiles");
    tiles.append(
      tile(s.total, "مجموع الموظفين", `${g(a.gender, "m")} ذكور · ${g(a.gender, "f")} إناث`, "st-hero"),
      tile(g(a.staff, "general"), "ملاك المديرية", pct(g(a.staff, "general"), s.total) + " من المجموع"),
      tile(g(a.staff, "literacy"), "ملاك محو الأمية", pct(g(a.staff, "literacy"), s.total) + " من المجموع"),
      tile(g(a.staff, "contract"), "عقود", pct(g(a.staff, "contract"), s.total) + " من المجموع"),
      tile(sch.total, "موظفو مدارس التعليم المسرع", `${sch.places} مدرسة · ${g(sch.role, "مدير")} مدير`),
      tile(cen.total, "موظفو مراكز محو الأمية", `${cen.places} مركز · ${g(cen.role, "مدير")} مدير`),
    );
    if (oth.total) tiles.appendChild(tile(oth.total, "في الأقسام والجهات الأخرى", `${oth.places} جهة`));
    statsBody.appendChild(tiles);

    // جدول التوزيع
    const sec1 = section("التوزيع حسب نوع المكان وجهة الملاك", "مكلف/منسب من الوصف الوظيفي");
    const rows = s.groups.filter((x) => x.total || x.places).map((x) => ({ cells: groupCells(x.title, x, x.places) }));
    rows.push({ cls: "st-total", cells: groupCells("المجموع", a, s.places.length) });
    sec1.appendChild(table(GROUP_HEAD, rows));
    statsBody.appendChild(sec1);

    // الاختصاصات + التنبيهات
    const two = el("div", "st-two");
    const sec2 = section("الاختصاصات", "الإملاءات المختلفة مجموعة تحت اسم واحد");
    const bars = el("div", "st-bars");
    const max = Math.max(1, ...s.subjects.map((x) => x[1]));
    s.subjects.forEach(([name, n]) => {
      const r = el("div", "st-bar");
      r.title = `${name}: ${n} (${pct(n, s.total)})`;
      r.appendChild(el("span", "st-bar-l", name));
      const track = el("span", "st-bar-t");
      const fill = el("i"); fill.style.width = (n / max) * 100 + "%";
      track.appendChild(fill);
      r.appendChild(track);
      r.appendChild(el("b", null, String(n)));
      bars.appendChild(r);
    });
    sec2.appendChild(bars);

    const sec3 = section("تنبيهات البيانات");
    const al = el("div", "st-alerts");
    const alert = (title, names) => {
      const d = el("details", "st-alert");
      const sm = el("summary");
      sm.appendChild(el("b", null, names.length ? String(names.length) : "✓"));
      sm.appendChild(el("span", null, title));
      d.appendChild(sm);
      if (names.length) {
        const box = el("div", "st-names");
        names.forEach((n) => {
          const b = el("button", "tag", n); b.type = "button";
          b.addEventListener("click", () => showPeople(n));
          box.appendChild(b);
        });
        d.appendChild(box);
      } else d.classList.add("empty");
      al.appendChild(d);
    };
    alert("مدرسة/مركز بلا مدير مسجّل", s.alerts.no_director);
    alert("مكان بأكثر من مدير", s.alerts.many_directors);
    alert("مكان بلا موظفين", s.alerts.empty);
    alert("موظف جنسه غير محدد", s.missing.gender);
    alert("موظف بلا جهة ملاك", s.missing.staff);
    alert("معلم بلا اختصاص", s.missing.specialty);
    alert("موظف بلا مكان دوام", s.missing.place);
    sec3.appendChild(al);
    sec3.appendChild(el("p", "form-note", "افتح التنبيه واضغط على أي اسم لفتحه في صفحة الموظفين."));
    two.append(sec2, sec3);
    statsBody.appendChild(two);

    // حسب المكان
    const sec4 = section("حسب المكان", "اضغط على المكان لعرض موظفيه");
    const tools = el("div", "st-tools");
    const seg = el("div", "seg");
    const holder = el("div");
    [["all", "الكل"], ["مدرسة", "المدارس"], ["مركز", "المراكز"], ["أخرى", "أخرى"]].forEach(([k, t]) => {
      const b = el("button", null, t); b.type = "button";
      b.setAttribute("aria-selected", String(statsFilter === k));
      b.addEventListener("click", () => {
        statsFilter = k;
        seg.querySelectorAll("button").forEach((x) => x.setAttribute("aria-selected", String(x === b)));
        drawPlaces();
      });
      seg.appendChild(b);
    });
    const q = document.createElement("input"); q.type = "search"; q.placeholder = "ابحث باسم المكان…"; q.value = statsQuery;
    tools.append(seg, q);
    sec4.appendChild(tools);
    const drawPlaces = () => {
      const toks = statsQuery.trim().split(/\s+/).filter(Boolean);
      const list = s.places
        .filter((p) => (statsFilter === "all" || p.group === statsFilter) && toks.every((t) => p.name.includes(t)))
        .sort((x, y) => y.total - x.total || x.name.localeCompare(y.name, "ar"));
      holder.innerHTML = "";
      if (!list.length) { holder.appendChild(el("div", "list-empty", "لا توجد نتائج")); return; }
      const rows = list.map((p) => ({
        cls: p.total ? "" : "st-dim",
        onClick: p.total ? () => showPeople(p.name) : null,
        cells: [p.name, p.kind, p.total, g(p.staff, "general"), g(p.staff, "literacy"), g(p.staff, "contract"),
          g(p.gender, "m"), g(p.gender, "f"), p.directors.join("، ") || (p.group === "أخرى" || !p.total ? 0 : "⚠ لا يوجد")],
      }));
      const sum = (f) => list.reduce((n, p) => n + f(p), 0);
      rows.push({ cls: "st-total", cells: ["المجموع", `${list.length} مكان`, sum((p) => p.total),
        sum((p) => g(p.staff, "general")), sum((p) => g(p.staff, "literacy")), sum((p) => g(p.staff, "contract")),
        sum((p) => g(p.gender, "m")), sum((p) => g(p.gender, "f")), 0] });
      holder.appendChild(table(["المكان", "النوع", "المجموع", "المديرية", "محو الأمية", "عقد", "ذكور", "إناث", "المدير"], rows));
    };
    q.addEventListener("input", debounce(() => { statsQuery = q.value; drawPlaces(); }, 150));
    drawPlaces();
    sec4.appendChild(holder);
    statsBody.appendChild(sec4);
    statsBody.appendChild(subjectMatrix(s));
  }

  /* الاختصاصات لكل مكان: صف لكل مدرسة/مركز، عمود لكل اختصاص (الأكثر أولاً)، والخانة أغمق كلما زاد العدد.
     المواد الأساسية الفارغة في مكان فيه معلمون تظهر «0» بلون التنبيه (نقص محتمل). المرور على الخانة يعرض الأسماء. */
  const CORE = ["اللغة العربية", "الرياضيات", "اللغة الانكليزية", "التربية الإسلامية"];
  const SUBJ_NONE = "بلا اختصاص";
  let matrixFilter = "مدرسة";
  const subjLabel = (k) => k || SUBJ_NONE;

  function matrixData(s, filter) {
    const list = s.places.filter((p) => p.total && (filter === "all" || p.group === filter))
      .sort((x, y) => x.name.localeCompare(y.name, "ar"));
    const tot = {};
    list.forEach((p) => Object.entries(p.subject || {}).forEach(([k, n]) => { tot[k] = (tot[k] || 0) + n; }));
    // النادر (≤ 2 بالمجموع) يُجمع بعمود «أخرى» حتى لا يطول الجدول؛ المواد الأساسية تبقى دائماً
    let cols = Object.keys(tot).filter((k) => k && (tot[k] > 2 || CORE.includes(k))).sort((a, b) => tot[b] - tot[a]);
    CORE.forEach((k) => { if (!cols.includes(k)) cols.push(k); });
    const rare = Object.keys(tot).filter((k) => k && !cols.includes(k));
    const extra = [];
    if (rare.length) extra.push("__other");
    if (tot[""]) extra.push("");
    return { list, cols: cols.concat(extra), rare, tot };
  }
  const cellOf = (p, k, rare) => {
    if (k === "__other") {
      const names = rare.flatMap((r) => (p.by_subject[r] || []).map((n) => `${n} (${r})`));
      return { n: names.length, names };
    }
    const names = p.by_subject[k] || [];
    return { n: names.length, names };
  };
  const colName = (k) => (k === "__other" ? "أخرى" : subjLabel(k));

  function subjectMatrix(s) {
    const sec = section("الاختصاصات لكل مكان", "مرّر على الرقم لرؤية الأسماء · «0» بلون التنبيه = مادة أساسية بلا معلم");
    const tools = el("div", "st-tools");
    const seg = el("div", "seg");
    const holder = el("div");
    [["مدرسة", "المدارس"], ["مركز", "المراكز"], ["all", "الكل"]].forEach(([k, t]) => {
      const b = el("button", null, t); b.type = "button";
      b.setAttribute("aria-selected", String(matrixFilter === k));
      b.addEventListener("click", () => {
        matrixFilter = k;
        seg.querySelectorAll("button").forEach((x) => x.setAttribute("aria-selected", String(x === b)));
        draw();
      });
      seg.appendChild(b);
    });
    tools.appendChild(seg);
    sec.appendChild(tools);
    sec.appendChild(holder);

    function draw() {
      const { list, cols, rare } = matrixData(s, matrixFilter);
      holder.innerHTML = "";
      if (!list.length) { holder.appendChild(el("div", "list-empty", "لا توجد أماكن")); return; }
      let max = 1;
      list.forEach((p) => cols.forEach((k) => { max = Math.max(max, cellOf(p, k, rare).n); }));
      const wrap = el("div", "st-table-wrap");
      const t = el("table", "st-table st-matrix");
      const hr = el("tr");
      hr.appendChild(el("th", "st-sticky", "المكان"));
      cols.forEach((k) => {
        const th = el("th", null, colName(k));
        if (k === "__other") th.title = rare.join("، ");
        hr.appendChild(th);
      });
      hr.appendChild(el("th", null, "المجموع"));
      t.appendChild(el("thead")).appendChild(hr);
      const tb = el("tbody");
      const colSum = cols.map(() => 0);
      list.forEach((p) => {
        const tr = el("tr", "st-click");
        const name = el("td", "st-name st-sticky", p.name);
        name.title = "عرض موظفي المكان";
        name.addEventListener("click", () => showPeople(p.name));
        tr.appendChild(name);
        let rowSum = 0;
        cols.forEach((k, i) => {
          const { n, names } = cellOf(p, k, rare);
          rowSum += n; colSum[i] += n;
          const td = el("td", "num st-cell", n ? String(n) : (CORE.includes(k) ? "0" : "–"));
          if (n) {
            td.style.setProperty("--a", (0.12 + 0.55 * (n / max)).toFixed(2));
            td.title = `${colName(k)} — ${p.name}:\n` + names.join("\n");
          } else if (CORE.includes(k)) {
            td.classList.add("st-gap");
            td.title = `لا يوجد معلم ${colName(k)} في ${p.name}`;
          } else td.classList.add("st-zero");
          tr.appendChild(td);
        });
        tr.appendChild(el("td", "num st-rowsum", String(rowSum)));
        tb.appendChild(tr);
      });
      const fr = el("tr", "st-total");
      fr.appendChild(el("td", "st-name st-sticky", `المجموع (${list.length})`));
      colSum.forEach((n) => fr.appendChild(el("td", "num", String(n))));
      fr.appendChild(el("td", "num", String(colSum.reduce((a, b) => a + b, 0))));
      tb.appendChild(fr);
      t.appendChild(tb);
      wrap.appendChild(t);
      holder.appendChild(wrap);
      const gaps = list.filter((p) => CORE.some((k) => !(p.by_subject[k] || []).length)).length;
      if (gaps) holder.appendChild(el("p", "form-note", `${gaps} من ${list.length} مكان ينقصه معلم مادة أساسية واحدة على الأقل (${CORE.join("، ")}).`));
    }
    draw();
    return sec;
  }

  // تصدير CSV يفتح في Excel (BOM حتى يظهر العربي صحيحاً)
  $("#statsExport").addEventListener("click", () => {
    if (!stats) return;
    const s = stats, out = [];
    const line = (cells) => out.push(cells.map((c) => '"' + String(c).replace(/"/g, '""') + '"').join(","));
    line(["إحصائية الموظفين", todayIso()]);
    out.push("");
    line(GROUP_HEAD.map((h, i) => (i ? h : "نوع المكان")));
    s.groups.forEach((x) => line(groupCells(x.title, x, x.places)));
    line(groupCells("المجموع", s.all, s.places.length));
    out.push("");
    line(["المكان", "النوع", "المجموع", "ملاك المديرية", "ملاك محو الأمية", "عقد", "ذكور", "إناث", "الجنس؟", "المدير", "المعاون"]);
    [...s.places].sort((x, y) => x.kind.localeCompare(y.kind, "ar") || y.total - x.total).forEach((p) =>
      line([p.name, p.kind, p.total, g(p.staff, "general"), g(p.staff, "literacy"), g(p.staff, "contract"),
        g(p.gender, "m"), g(p.gender, "f"), g(p.gender, ""), p.directors.join("، "), p.assistants.join("، ")]));
    out.push("");
    line(["الاختصاص", "العدد"]);
    s.subjects.forEach((x) => line(x));
    // الاختصاصات لكل مكان (المدارس ثم المراكز)
    [["مدرسة", "المدرسة"], ["مركز", "المركز"]].forEach(([k, t]) => {
      const { list, cols, rare } = matrixData(s, k);
      if (!list.length) return;
      out.push("");
      line([t].concat(cols.map(colName), ["المجموع"]));
      list.forEach((p) => {
        const ns = cols.map((c) => cellOf(p, c, rare).n);
        line([p.name].concat(ns, [ns.reduce((a, b) => a + b, 0)]));
      });
    });
    const blob = new Blob(["﻿" + out.join("\r\n")], { type: "text/csv;charset=utf-8" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `احصائية_الموظفين_${todayIso()}.csv`;
    document.body.appendChild(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 2000);
  });
  $("#openStats").addEventListener("click", () => { openPanel(statsPanel); loadStats(); });

  // الرابط /#people أو /#archive يفتح اللوحة مباشرة (يمكن حفظه في المفضلة)
  const fromHash = () => {
    if (location.hash === "#people") $("#openPeople").click();
    else if (location.hash === "#archive") $("#openArchive").click();
    else if (location.hash === "#places") $("#openPlaces").click();
    else if (location.hash === "#parties") $("#openParties").click();
    else if (location.hash === "#purposes") { $("#openParties").click(); switchList("purposes"); }
    else if (location.hash === "#refs") $("#openRefs").click();
    else if (location.hash === "#stats") $("#openStats").click();
  };
  window.addEventListener("hashchange", fromHash);
  fromHash();
})();
