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

  // الرابط /#people أو /#archive يفتح اللوحة مباشرة (يمكن حفظه في المفضلة)
  const fromHash = () => {
    if (location.hash === "#people") $("#openPeople").click();
    else if (location.hash === "#archive") $("#openArchive").click();
  };
  window.addEventListener("hashchange", fromHash);
  fromHash();
})();
