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
  const panelStack = [];       // آخر لوحة مفتوحة فوق غيرها: Escape يسدها أولاً
  function openPanel(panel, focusSel) {
    lastFocus = document.activeElement;
    if (panelStack.includes(panel)) panelStack.splice(panelStack.indexOf(panel), 1);
    panelStack.push(panel);
    App.closeSidebar && App.closeSidebar();
    panel.hidden = false;
    const f = $(focusSel, panel);
    if (f) setTimeout(() => f.focus(), 30);
  }
  const onClose = {};          // id اللوحة ← دالة بعد إغلاقها
  function closePanel(panel) {
    if (panelStack.includes(panel)) panelStack.splice(panelStack.indexOf(panel), 1);
    panel.hidden = true;
    if (lastFocus && lastFocus.focus) lastFocus.focus();
    if (onClose[panel.id]) onClose[panel.id]();
  }
  document.querySelectorAll(".panel").forEach((panel) => {
    panel.addEventListener("click", (e) => {
      if (e.target === panel || e.target.closest("[data-close]")) closePanel(panel);
    });
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    const open = [...panelStack].reverse().find((p) => !p.hidden) || [...document.querySelectorAll(".panel")].find((p) => !p.hidden);
    if (open) { e.stopPropagation(); closePanel(open); }
  });

  /* ----------------------------- الموظفون ----------------------------- */
  const peoplePanel = $("#peoplePanel");
  const peopleList = $("#peopleList");
  const peopleSearch = $("#peopleSearch");
  const form = $("#personForm");
  const STAFF = { literacy: "ملاك محو الامية", general: "ملاك المديرية", contract: "عقد" };
  const FIELD = { gender: "الجنس", staff: "جهة الملاك", job_desc: "الوصف", place: "المكان", specialty: "الاختصاص", position: "المنصب", added: "مضاف يدوياً",
    home_school: "المدرسة الأصلية", first_start: "المباشرة لأول مرة", job_title: "العنوان الوظيفي", grade: "الدرجة", stage: "المرحلة" };
  const EXTRA = ["home_school", "first_start", "job_title", "grade", "stage"];
  let editing = null;          // الاسم الأصلي للشخص المفتوح (أو "" لشخص جديد)
  let fromOrder = null;        // فُتح من معاينة الأمر: بعد الحفظ يتحدث الأمر بالبيانات الجديدة ويُغلق النموذج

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
      const hs = $("#homeSchoolsList");
      hs.innerHTML = "";
      (data.home_schools || []).forEach((n) => { const o = document.createElement("option"); o.value = n; hs.appendChild(o); });
    } catch { /* القائمة اختيارية */ }
  }

  // فلتر من صفحة الإحصائية: {params: {staff, group, ...}, label}؛ null = بحث نصي عادي
  let peopleFilter = null;
  const filterBar = $("#peopleFilterBar");

  async function searchPeople() {
    const q = peopleSearch.value.trim();
    const qs = new URLSearchParams({ q, limit: peopleFilter ? 1000 : 150, ...(peopleFilter ? peopleFilter.params : {}) });
    try {
      const data = await api("/api/people?" + qs);
      $("#peopleCount").textContent = data.total > data.items.length ? `${data.items.length} من ${data.total}` : `${data.total}`;
      renderFilterBar(data.total);
      renderPeople(data.items || []);
    } catch (e) { toast(e.message); }
  }

  function renderFilterBar(total) {
    filterBar.hidden = !peopleFilter;
    filterBar.innerHTML = "";
    if (!peopleFilter) return;
    const t = el("span", "fb-text");
    t.append("عرض: ", el("b", null, peopleFilter.label), ` (${total})`);
    const clear = el("button", "btn ghost sm", "✕ إلغاء الفلتر"); clear.type = "button";
    clear.addEventListener("click", () => { peopleFilter = null; searchPeople(); });
    filterBar.append(t, clear, el("span", "form-note", "غيّر جهة الملاك من القائمة مباشرة، أو اضغط على الاسم لتعديل باقي البيانات."));
  }

  // تعديل سريع لحقل واحد من القائمة (جهة الملاك، الجنس) بدون فتح النموذج
  const STAFF_FULL = { "": "الملاك؟", literacy: "ملاك محو الامية", general: "ملاك المديرية العامة", contract: "عقد" };
  const GENDER_FULL = { "": "الجنس؟", m: "ذكر", f: "أنثى" };
  function quickSelect(p, field, labels, row) {
    const sel = document.createElement("select");
    sel.className = "quick-sel" + (p[field] ? "" : " warn");
    sel.title = field === "staff" ? "جهة الملاك (تُحفظ فوراً)" : "الجنس (يُحفظ فوراً)";
    Object.entries(labels).forEach(([v, t]) => { const o = document.createElement("option"); o.value = v; o.textContent = t; sel.appendChild(o); });
    sel.value = p[field] || "";
    ["click", "keydown"].forEach((ev) => sel.addEventListener(ev, (e) => e.stopPropagation()));
    sel.addEventListener("change", async () => {
      const old = p[field] || "";
      const person = { name: p.name, gender: p.gender, staff: p.staff, job_desc: p.job_desc, place: p.place,
        specialty: p.specialty, position: p.position, [field]: sel.value };
      try {
        const data = await api("/api/people/save", { original: p.name, person });
        Object.assign(p, data.person);
        sel.classList.toggle("warn", !sel.value);
        row.classList.add("changed");
        toast(`${p.name}: ${labels[sel.value]}`);
        if (editing === p.name) form[field].value = sel.value;
      } catch (err) { sel.value = old; toast(err.message); }
    });
    return sel;
  }

  function renderPeople(items) {
    peopleList.innerHTML = "";
    if (!items.length) { peopleList.appendChild(el("div", "list-empty", "لا توجد نتائج")); return; }
    const showGender = !!(peopleFilter && peopleFilter.params.gender);
    items.forEach((p) => {
      const row = el("div", "list-row");
      row.tabIndex = 0;
      row.setAttribute("role", "button");
      if (editing === p.name) row.classList.add("active");
      const main = el("span", "lr-main");
      main.appendChild(el("b", null, p.name));
      main.appendChild(el("span", null, p.job_text || (p.place.name ? `${p.place.kind} ${p.place.name}` : "—")));
      row.appendChild(main);
      const tags = el("span", "lr-tags");
      if ((p.manual || []).length) tags.appendChild(el("span", "tag accent", "مصحّح"));
      if (!p.gender || showGender) tags.appendChild(quickSelect(p, "gender", GENDER_FULL, row));
      tags.appendChild(quickSelect(p, "staff", STAFF_FULL, row));
      row.appendChild(tags);
      row.addEventListener("click", () => openPerson(p));
      row.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openPerson(p); } });
      peopleList.appendChild(row);
    });
  }

  // يفتح صفحة الموظفين بفلتر أو بحث (من الإحصائية تُفتح فوقها، وعند إغلاقها تُحدَّث الإحصائية)
  function openPeopleWith(filter, q) {
    peopleFilter = filter;
    peopleSearch.value = q || "";
    form.hidden = true; editing = null;
    peoplePanel.classList.toggle("over", [...document.querySelectorAll(".panel")].some((x) => x !== peoplePanel && !x.hidden));
    openPanel(peoplePanel, "#peopleSearch");
    searchPeople();
    loadPlaces();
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
    EXTRA.forEach((f) => { form[f].value = (p && p[f]) || ""; });
    fillPrior(p);
    const man = (p && p.manual) || [];
    $("#personManual").textContent = man.length
      ? "مصحّح يدوياً (يحافظ عليه الاستيراد): " + man.map((f) => FIELD[f] || f).join("، ")
      : (p ? "من ملف المحافظة. أي تعديل هنا يبقى بعد الاستيراد القادم." : "");
    $("#deletePerson").hidden = !p;
    showLeave(p ? p.name : "");
    peopleList.querySelectorAll(".list-row").forEach((r) => r.classList.toggle("active", r.querySelector("b").textContent === editing));
    form.name.focus();
  }

  // الرصيد السابق (قبل النظام، core/balance.prior_of): الأيام تُحفظ مع تاريخ إدخالها
  const PRIOR = ["regular", "carry", "sick"];
  function fillPrior(p) {
    form.dataset.prior = p && p.leave_prior ? "1" : "";      // لم يُحمَّل (نموذج قديم/جديد) ← لا يُرسل فلا يمسح المحفوظ
    const lp = (p && p.leave_prior) || {};
    const dates = [];
    PRIOR.forEach((k) => {
      const v = lp[k] || {};
      form["prior_" + k].value = v.days || "";
      if (v.days && v.date) { const [y, m, d] = v.date.split("-"); dates.push(`${+d}/${+m}/${y}`); }
    });
    const uniq = [...new Set(dates)];
    $("#priorNote").textContent = uniq.length
      ? "أُدخل بتاريخ " + uniq.join(" و") + ". الاعتيادية تُحسب في فترتها فقط، والمرضية تبقى 5 سنوات من تاريخ إدخالها."
      : "ما استعمله قبل أن تُسجَّل إجازاته بالنظام. يُحفظ مع تاريخ اليوم.";
  }

  // رصيد الإجازات الاعتيادية (core/balance.py): المستعمل في الفترة الحالية، والإجازات السابقة تفتح في Word
  async function showLeave(name) {
    const box = $("#personLeave");
    box.hidden = true;
    box.innerHTML = "";
    if (!name) return;
    try {
      const res = await fetch("/api/leave?name=" + encodeURIComponent(name));
      const s = await res.json();
      if (editing !== name) return;                     // فُتح موظف آخر أثناء الطلب
      const over = s.left < 0;
      const pct = Math.min(100, Math.round((s.used / Math.max(1, s.quota)) * 100));
      box.innerHTML = "";
      const head = document.createElement("div");
      head.className = "leave-head";
      head.innerHTML = `<b>الإجازات الاعتيادية</b><span>${s.kind_label} — ${s.period}</span>`;
      const bar = document.createElement("div");
      bar.className = "leave-bar" + (over ? " over" : "");
      bar.innerHTML = `<i style="width:${pct}%"></i>`;
      const nums = document.createElement("div");
      nums.className = "leave-nums";
      nums.textContent = `استُعمل ${s.used} من ${s.quota} — ` + (over ? `تجاوز بـ ${-s.left}` : `المتبقي ${s.left}`);
      box.append(head, bar, nums);
      if (s.all && s.all.length) {
        const list = document.createElement("div");
        list.className = "leave-list";
        s.all.slice().reverse().forEach((it) => {
          const b = document.createElement("button");
          b.type = "button";
          const inPeriod = it.start >= s.from && it.start <= s.to;
          b.className = "leave-item" + (inPeriod ? "" : " old");
          const [y, m, d] = it.start.split("-");
          b.textContent = `${+d}/${+m}/${y} — ${it.days} ${it.days > 10 || it.days < 3 ? "يوم" : "أيام"}`;
          b.title = "فتح الأمر في Word";
          b.addEventListener("click", () => fetch("/api/open", { method: "POST", headers: { "Content-Type": "application/json" },
                                                                   body: JSON.stringify({ name: it.file }) }));
          list.appendChild(b);
        });
        box.appendChild(list);
      }
      if (s.sick) {                                     // الإجازة المرضية: رصيد منفصل (آخر 5 سنوات، 180 براتب تام)
        const sk = s.sick;
        const h2 = document.createElement("div");
        h2.className = "leave-head sick";
        const yrs = sk.years == null ? "مدة الخدمة غير معروفة" : `الخدمة ${sk.years === 1 ? "سنة واحدة" : sk.years === 2 ? "سنتان" : sk.years >= 3 && sk.years <= 10 ? sk.years + " سنوات" : sk.years + " سنة"} — الاستحقاق ${sk.entitled} يوماً`;
        h2.innerHTML = `<b>الإجازات المرضية</b><span>${yrs}</span>`;
        const bar2 = document.createElement("div");
        bar2.className = "leave-bar sick" + (sk.prior5 > sk.five_full ? " over" : "");
        bar2.innerHTML = `<i style="width:${Math.min(100, Math.round(sk.prior5 / Math.max(1, sk.five_full) * 100))}%"></i>`;
        const n2 = document.createElement("div");
        n2.className = "leave-nums";
        n2.textContent = `آخر 5 سنوات: ${sk.prior5} من ${sk.five_full} براتب تام`;
        box.append(h2, bar2, n2);
        if (sk.all && sk.all.length) {
          const list = document.createElement("div");
          list.className = "leave-list";
          sk.all.slice().reverse().forEach((it) => {
            const b = document.createElement("button");
            b.type = "button";
            b.className = "leave-item";
            const [y, m, d] = it.start.split("-");
            b.textContent = `${+d}/${+m}/${y} — ${it.days} يوم`;
            b.title = "فتح الأمر في Word";
            b.addEventListener("click", () => fetch("/api/open", { method: "POST", headers: { "Content-Type": "application/json" },
                                                                     body: JSON.stringify({ name: it.file }) }));
            list.appendChild(b);
          });
          box.appendChild(list);
        }
      }
      box.hidden = false;
    } catch (e) { /* معلومة مساعدة: لا تمنع التعديل */ }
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
    EXTRA.forEach((f) => { person[f] = form[f].value; });
    if (form.dataset.prior || !editing) person.leave_prior = Object.fromEntries(PRIOR.map((k) => [k, form["prior_" + k].value.trim()]));
    try {
      const data = await api("/api/people/save", { original: editing, person });
      toast(data.message || "تم الحفظ");
      if (fromOrder) {                     // من معاينة الأمر: الحوار يعيد قراءة الموظف ويعرض الأمر محدَّثاً
        fromOrder = null;
        form.hidden = true; editing = null;
        closePanel(peoplePanel);
        if (window.App && window.App.sendHidden) window.App.sendHidden("__person__:" + data.person.name);
        return;
      }
      editing = data.person.name;
      openPerson(data.person);
      peopleSearch.value = peopleSearch.value || "";
      searchPeople();
      loadPlaces();
    } catch (err) { toast(err.message); }
  });

  $("#cancelPerson").addEventListener("click", () => {
    form.hidden = true; editing = null;
    if (fromOrder) { fromOrder = null; closePanel(peoplePanel); return; }
    searchPeople();
  });

  // زر «بيانات الموظف» في معاينة الأمر: نفس نموذج الموظف بقيم الأمر الحالية (indb: موجود بالقاعدة ← تعديل، وإلا إضافة)
  function editFromOrder(p) {
    fromOrder = true;
    peopleFilter = null;
    peoplePanel.classList.add("over");
    openPanel(peoplePanel);
    peopleSearch.value = p.name || "";
    searchPeople();
    loadPlaces();
    openPerson({ manual: [], ...p, place: p.place || { name: "", kind: "" } });
    editing = p.indb ? p.name : "";
    $("#personFormTitle").textContent = "بيانات الموظف في هذا الأمر: " + (p.name || "");
    $("#personManual").textContent = "عدّل ما تريد ثم «حفظ»: تُحفظ في قاعدة الموظفين ويتحدث الأمر فوراً، ثم اعتمده.";
    $("#deletePerson").hidden = true;
  }
  window.Manage = Object.assign(window.Manage || {}, { editFromOrder });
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
    peopleFilter = null;
    peoplePanel.classList.remove("over");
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
    home_schools: { one: "المدرسة", label: "اسم المدرسة الأصلية", ph: "مثل: قباء الابتدائية",
                    note: "تُكتب بالأوامر «على ملاك مدرسة (…)». تعديل الاسم يتحدث عند كل موظفيها.",
                    newNote: "تُضاف في أول القائمة. اكتبها بدون «مدرسة».",
                    empty: "لا توجد مدارس أصلية بعد. تُحفظ تلقائياً من الأوامر وصفحة الموظفين، أو أضفها من «+ إضافة»." },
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
      if (p.count !== undefined) {         // المدارس الأصلية: عدد الموظفين المسجّلة لهم
        const sub = el("small", null, p.count ? `${p.count} من الموظفين` : "لا موظفين مسجّلين");
        if (p.people && p.people.length) sub.title = p.people.join("، ");
        main.appendChild(sub);
      }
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
    $("#partyNote").textContent = !p ? L.newNote
      : listKey === "home_schools" ? `${L.note}${p.count ? " موظفوها: " + p.people.join("، ") + "." : ""}`
      : `${L.note} الرقم = رقمه في سؤال التأييد (المستعمل مؤخراً يطلع أولاً).`;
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
      const name = tform.name.value.trim().replace(/^(إلى|الى)\s*\/\s*/, "").replace(/^لغرض\s+/, "")
        .replace(/^(مدرسة|مدرسه)\s+/, "").replace(/^\(|\)$/g, "").trim();
      const now = allParties.find((p) => p.name === name);
      if (now) openParty(now); else { tform.hidden = true; editingParty = null; }
    } catch (err) { toast(err.message); }
  });
  $("#cancelParty").addEventListener("click", () => { tform.hidden = true; editingParty = null; renderParties(); });
  $("#deleteParty").addEventListener("click", async () => {
    const p = allParties.find((x) => x.name === editingParty);
    const linked = p && p.count ? `\nستُزال عن ${p.count} من الموظفين (يُسألون عنها بالأمر القادم).` : "";
    if (!p || !confirm(`حذف «${p.name}»؟${linked}`)) return;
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

  /* ----------------------------- الأوليات ----------------------------- */
  // الكتب المصوّرة (من الموبايل أو الحاسبة) بصورها وما قُرئ منها، والأوامر التي صدرت بها.
  // «استعمل في الأمر الحالي»: قيمه أزرار «📷» على أسئلة الأمر المفتوح. الحذف = نقل إلى backups.
  const awPanel = $("#awliyatPanel");
  const awList = $("#awliyatList");
  const awq = $("#awliyatSearch"), awfrom = $("#awliyatFrom"), awto = $("#awliyatTo");

  async function searchAwliyat() {
    const qs = new URLSearchParams({ q: awq.value.trim(), from: awfrom.value, to: awto.value });
    try {
      const data = await api("/api/awliyat?" + qs);
      $("#awliyatCount").textContent = data.total > data.items.length ? `${data.items.length} من ${data.total}` : `${data.total}`;
      renderAwliyat(data.items || []);
    } catch (e) { toast(e.message); }
  }

  function awCard(it) {
    const card = el("article", "aw-card");
    const thumbs = el("div", "aw-thumbs");
    for (let i = 1; i <= it.count; i++) {
      const a = el("a");
      a.href = `/api/photo/${it.id}/${i}.jpg`;
      a.target = "_blank";
      a.rel = "noopener";
      a.title = "فتح الصورة بالحجم الكامل";
      const img = el("img");
      img.src = a.href;
      img.alt = `صورة ${i}`;
      img.loading = "lazy";
      a.appendChild(img);
      thumbs.appendChild(a);
    }
    card.appendChild(thumbs);

    const info = el("div", "aw-info");
    const head = el("div", "aw-head");
    head.appendChild(el("b", null, it.title || (it.status === "done" ? "كتاب مصوّر" : "لم يُقرأ")));
    head.appendChild(el("span", "aw-meta",
      `${it.when.slice(11)} · ${it.source === "phone" ? "📱 الموبايل" : "💻 الحاسبة"}` +
      (it.via === "windows" ? " · قراءة بلا إنترنت" : "")));
    info.appendChild(head);
    if (it.status === "done") {
      const dl = el("dl", "photo-rows");
      it.rows.filter((r) => r.label !== "الموضوع" && r.label !== "العدد والتاريخ")
        .forEach((r) => dl.append(el("dt", null, r.label), el("dd", null, r.value)));
      info.appendChild(dl);
      it.warnings.forEach((w) => info.appendChild(el("div", "photo-warn", "⚠ " + w)));
    } else {
      info.appendChild(el("div", "photo-warn", it.status === "error" ? "تعذرت القراءة: " + (it.error || "") : "لم يُقرأ بعد."));
    }
    const ord = el("div", "aw-orders");
    if (it.orders.length) {
      ord.appendChild(el("span", "aw-label", "صدر بها:"));
      it.orders.forEach((o) => {
        const b = el("button", "btn ghost sm", `${o.kind} — ${o.person}`);
        b.type = "button";
        b.disabled = !o.exists;
        b.title = o.exists ? "فتح الأمر في Word" : "الأمر لم يعد في الأرشيف";
        b.addEventListener("click", () => App.openInWord && App.openInWord(o.name));
        ord.appendChild(b);
      });
    } else {
      ord.appendChild(el("span", "aw-label", "لم يصدر بها أمر بعد"));
    }
    info.appendChild(ord);
    card.appendChild(info);

    const acts = el("div", "aw-acts");
    const use = el("button", "btn primary sm", "استعمل في الأمر الحالي");
    use.type = "button";
    use.disabled = it.status !== "done";
    use.title = "قيم هذا الكتاب تظهر أزراراً «📷» على أسئلة الأمر المفتوح";
    use.addEventListener("click", async () => {
      try {
        const r = await api("/api/awliyat/use", { id: it.id });
        closePanel(awPanel);
        toast(r.now ? "قيم الكتاب ظاهرة على السؤال الحالي" : "قيم الكتاب ستظهر على الأسئلة المناسبة");
      } catch (e) { toast(e.message); }
    });
    const again = el("button", "btn ghost sm", "إعادة القراءة");
    again.type = "button";
    again.title = "مثلاً إذا قُرئ بلا إنترنت، أو تعذرت قراءته";
    again.addEventListener("click", async () => {
      again.disabled = true;
      again.textContent = "جارٍ القراءة…";
      try {
        const r = await api("/api/awliyat/reread", { id: it.id });
        toast(r.via === "windows" ? "قُرئ بلا إنترنت (المكتوب باليد لا يُقرأ)" : "تمت القراءة");
      } catch (e) { toast(e.message); }
      searchAwliyat();
    });
    acts.append(use, again, iconBtn("h-dl h-del", "حذف", TRASH, async () => {
      if (!confirm("حذف صور هذا الكتاب؟\nتُنقل إلى مجلد احتياطي (backups) وتختفي من الأوليات.")) return;
      try { toast((await api("/api/awliyat/delete", { id: it.id })).message || "تم الحذف"); } catch (e) { toast(e.message); }
      searchAwliyat();
    }));
    card.appendChild(acts);
    return card;
  }

  function renderAwliyat(items) {
    awList.innerHTML = "";
    if (!items.length) {
      awList.appendChild(el("div", "list-empty",
        awq.value || awfrom.value || awto.value ? "لا توجد أوليات مطابقة"
          : "لا توجد أوليات بعد. صوّر الكتاب من الموبايل («ربط الموبايل») أو أرفق صوره بزر 📎 في المحادثة."));
      return;
    }
    let lastDay = "";
    items.forEach((it) => {
      const day = it.when.slice(0, 10);
      if (day !== lastDay) { awList.appendChild(el("div", "day-head", day)); lastDay = day; }
      awList.appendChild(awCard(it));
    });
  }

  const refreshAwliyat = debounce(searchAwliyat, 200);
  [awq, awfrom, awto].forEach((x) => x.addEventListener("input", refreshAwliyat));
  $("#openAwliyat").addEventListener("click", () => { openPanel(awPanel, "#awliyatSearch"); searchAwliyat(); });

  /* ----------------------------- الإحصائية ----------------------------- */
  const statsPanel = $("#statsPanel");
  const statsBody = $("#statsBody");
  let stats = null, statsFilter = "all", statsQuery = "";
  const pct = (n, t) => (t ? Math.round((n / t) * 100) : 0) + "%";
  const g = (o, k) => (o && o[k]) || 0;

  async function loadStats(keep) {
    const top = statsBody.scrollTop;
    if (!keep) { statsBody.innerHTML = ""; statsBody.appendChild(el("div", "list-empty", "جارٍ الحساب…")); }
    try { stats = await api("/api/stats"); renderStats(); if (keep) statsBody.scrollTop = top; }
    catch (e) { toast(e.message); }
  }
  // رجوع من قائمة الأسماء (بعد التعديل) ← الإحصائية تتحدث بنفس مكان التمرير
  onClose.peoplePanel = () => {
    peoplePanel.classList.remove("over");
    if (!statsPanel.hidden) loadStats(true);
  };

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
      r.cells.forEach((c, j) => {
        const v = cv(c);
        const td = el("td", j === 0 ? "st-name" : "num", v === 0 ? "–" : String(v));
        if (c && typeof c === "object" && c.f && v) linkCell(td, c.f);
        row.appendChild(td);
      });
      if (r.nameFilter) linkCell(row.firstChild, r.nameFilter);
      if (r.onClick) { row.classList.add("st-click"); row.title = "عرض الموظفين"; row.addEventListener("click", r.onClick); }
      tb.appendChild(row);
    });
    t.appendChild(tb);
    wrap.appendChild(t);
    return wrap;
  }

  /* كل رقم في الإحصائية يفتح قائمة أصحابه في صفحة الموظفين (فوق الإحصائية) للمراجعة والتعديل،
     وعند إغلاقها تُحدَّث الإحصائية. الفلتر بنفس قواعد core/stats.py (matches). */
  const cv = (c) => (c && typeof c === "object" ? c.v : c);
  const F = (v, f) => ({ v, f });
  const GROUP_TITLE = { "مدرسة": "مدارس التعليم المسرع", "مركز": "مراكز محو الأمية", "أخرى": "الأقسام والجهات الأخرى", none: "بلا مكان دوام" };
  const GENDER_T = { m: "ذكور", f: "إناث", none: "جنس غير محدد" };
  const ROLE_T = { "مدير": "مدراء", "معاون": "معاونون", "معلم": "معلمون", "موظف": "موظفون" };
  const TIE_T = { "مكلف": "مكلفون", "منسب": "منسبون", "أصيل": "أصيلون" };
  function filterLabel(f) {
    const parts = [];
    if (f.staff) parts.push(f.staff === "none" ? "بلا جهة ملاك" : STAFF[f.staff] || f.staff);
    if (f.group) parts.push(GROUP_TITLE[f.group] || f.group);
    if (f.role) parts.push(ROLE_T[f.role] || f.role);
    if (f.tie) parts.push(TIE_T[f.tie] || f.tie);
    if (f.gender) parts.push(GENDER_T[f.gender] || f.gender);
    if (f.subject) parts.push(f.subject === "none" ? SUBJ_NONE : f.subject.includes("|") ? "اختصاصات أخرى" : f.subject);
    if (f.place) parts.push(f.place);
    if (f.home) parts.push("مكلف من المديرية بلا مدرسة أصلية");
    return parts.join(" · ") || "كل الموظفين";
  }
  function linkCell(node, f) {
    node.classList.add("st-link");
    node.title = (node.title ? node.title + "\n\n" : "") + "اضغط لعرض الأسماء وتعديلها";
    node.addEventListener("click", (e) => { e.stopPropagation(); showPeopleFilter(f); });
  }

  // يفتح صفحة الموظفين على بحث نصي (اسم مكان أو شخص)
  function showPeople(q) { openPeopleWith(null, q); }
  function showPeopleFilter(f) { openPeopleWith({ params: f, label: filterLabel(f) }, ""); }

  const GROUP_HEAD = ["", "الأماكن", "المجموع", "ملاك المديرية", "ملاك محو الأمية", "عقد", "ذكور", "إناث", "الجنس؟", "مدراء", "معاونون", "مكلف", "منسب"];
  const groupCells = (name, b, places, base = {}) => [name, places, F(b.total, { ...base }),
    F(g(b.staff, "general"), { ...base, staff: "general" }), F(g(b.staff, "literacy"), { ...base, staff: "literacy" }),
    F(g(b.staff, "contract"), { ...base, staff: "contract" }),
    F(g(b.gender, "m"), { ...base, gender: "m" }), F(g(b.gender, "f"), { ...base, gender: "f" }), F(g(b.gender, ""), { ...base, gender: "none" }),
    F(g(b.role, "مدير"), { ...base, role: "مدير" }), F(g(b.role, "معاون"), { ...base, role: "معاون" }),
    F(g(b.tie, "مكلف"), { ...base, tie: "مكلف" }), F(g(b.tie, "منسب"), { ...base, tie: "منسب" })];

  function renderStats() {
    const s = stats, a = s.all;
    statsBody.innerHTML = "";
    $("#statsCount").textContent = `${s.total} موظف`;
    const [sch, cen, oth] = s.groups;

    // البطاقات
    const tiles = el("div", "st-tiles");
    const T = (n, label, sub, f, cls) => { const t = tile(n, label, sub, cls); if (n) linkCell(t, f); return t; };
    tiles.append(
      T(s.total, "مجموع الموظفين", `${g(a.gender, "m")} ذكور · ${g(a.gender, "f")} إناث`, {}, "st-hero"),
      T(g(a.staff, "general"), "ملاك المديرية", pct(g(a.staff, "general"), s.total) + " من المجموع", { staff: "general" }),
      T(g(a.staff, "literacy"), "ملاك محو الأمية", pct(g(a.staff, "literacy"), s.total) + " من المجموع", { staff: "literacy" }),
      T(g(a.staff, "contract"), "عقود", pct(g(a.staff, "contract"), s.total) + " من المجموع", { staff: "contract" }),
      T(sch.total, "موظفو مدارس التعليم المسرع", `${sch.places} مدرسة · ${g(sch.role, "مدير")} مدير`, { group: "مدرسة" }),
      T(cen.total, "موظفو مراكز محو الأمية", `${cen.places} مركز · ${g(cen.role, "مدير")} مدير`, { group: "مركز" }),
    );
    if (oth.total) tiles.appendChild(T(oth.total, "في الأقسام والجهات الأخرى", `${oth.places} جهة`, { group: "أخرى" }));
    statsBody.appendChild(tiles);

    // جدول التوزيع
    const sec1 = section("التوزيع حسب نوع المكان وجهة الملاك", "اضغط على أي رقم لعرض الأسماء وتعديلها · مكلف/منسب من الوصف الوظيفي");
    const rows = s.groups.filter((x) => x.total || x.places).map((x) => ({ cells: groupCells(x.title, x, x.places, { group: x.key || "none" }) }));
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
      linkCell(r, { subject: name });
      bars.appendChild(r);
    });
    sec2.appendChild(bars);

    const sec3 = section("تنبيهات البيانات");
    const al = el("div", "st-alerts");
    const alert = (title, names, f) => {
      const d = el("details", "st-alert");
      const sm = el("summary");
      sm.appendChild(el("b", null, names.length ? String(names.length) : "✓"));
      sm.appendChild(el("span", null, title));
      if (names.length && f) {
        const fix = el("button", "btn ghost sm st-fix", "عرض وتعديل"); fix.type = "button";
        fix.addEventListener("click", (e) => { e.preventDefault(); showPeopleFilter(f); });
        sm.appendChild(fix);
      }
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
    alert("موظف جنسه غير محدد", s.missing.gender, { gender: "none" });
    alert("موظف بلا جهة ملاك", s.missing.staff, { staff: "none" });
    alert("معلم بلا اختصاص", s.missing.specialty, { subject: "none" });
    alert("موظف بلا مكان دوام", s.missing.place, { group: "none" });
    alert("مكلف من المديرية بلا مدرسة أصلية", s.missing.home_school || [], { home: "none" });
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
      const rows = list.map((p) => {
        const b = { place: p.name };
        return {
          cls: p.total ? "" : "st-dim",
          cells: [p.name, p.kind, F(p.total, b), F(g(p.staff, "general"), { ...b, staff: "general" }),
            F(g(p.staff, "literacy"), { ...b, staff: "literacy" }), F(g(p.staff, "contract"), { ...b, staff: "contract" }),
            F(g(p.gender, "m"), { ...b, gender: "m" }), F(g(p.gender, "f"), { ...b, gender: "f" }),
            p.directors.join("، ") || (p.group === "أخرى" || !p.total ? 0 : "⚠ لا يوجد")],
        };
      });
      const sum = (f) => list.reduce((n, p) => n + f(p), 0);
      const gb = statsFilter === "all" || toks.length ? null : { group: statsFilter };   // المجموع قابل للضغط إذا كان الفلتر نوعاً كاملاً
      const S = (n, extra) => (gb ? F(n, { ...gb, ...extra }) : n);
      rows.push({ cls: "st-total", cells: ["المجموع", `${list.length} مكان`, S(sum((p) => p.total), {}),
        S(sum((p) => g(p.staff, "general")), { staff: "general" }), S(sum((p) => g(p.staff, "literacy")), { staff: "literacy" }),
        S(sum((p) => g(p.staff, "contract")), { staff: "contract" }),
        S(sum((p) => g(p.gender, "m")), { gender: "m" }), S(sum((p) => g(p.gender, "f")), { gender: "f" }), 0] });
      list.forEach((p, i) => { if (p.total) rows[i].nameFilter = { place: p.name }; });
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
  const subjKey = (k, rare) => (k === "__other" ? rare.join("|") : k || "none");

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
        const tr = el("tr");
        const name = el("td", "st-name st-sticky", p.name);
        linkCell(name, { place: p.name });
        tr.appendChild(name);
        let rowSum = 0;
        cols.forEach((k, i) => {
          const { n, names } = cellOf(p, k, rare);
          rowSum += n; colSum[i] += n;
          const td = el("td", "num st-cell", n ? String(n) : (CORE.includes(k) ? "0" : "–"));
          if (n) {
            td.style.setProperty("--a", (0.12 + 0.55 * (n / max)).toFixed(2));
            td.title = `${colName(k)} — ${p.name}:\n` + names.join("\n");
            linkCell(td, { place: p.name, subject: subjKey(k, rare) });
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
      colSum.forEach((n, i) => {
        const td = el("td", "num", String(n));
        if (n) linkCell(td, { ...(matrixFilter === "all" ? {} : { group: matrixFilter }), subject: subjKey(cols[i], rare) });
        fr.appendChild(td);
      });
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
    const line = (cells) => out.push(cells.map((c) => '"' + String(cv(c)).replace(/"/g, '""') + '"').join(","));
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

  /* ------------------- النسخة الاحتياطية (Google Drive) ------------------- */
  const backupBtn = $("#openBackup");
  const fmtTime = (iso) => iso ? iso.replace("T", " ").slice(0, 16) : "";
  async function backupTitle() {
    try {
      const s = await api("/api/backup");
      backupBtn.title = s.target_error ? s.target_error
        : (s.time ? `آخر نسخة: ${fmtTime(s.time)}${s.ok ? "" : " (فشلت)"}
` : "") + "إلى: " + s.target;
      backupBtn.classList.toggle("warn", !!s.target_error || s.ok === false);
    } catch (e) { /* الخادم قديم */ }
  }
  backupBtn.addEventListener("click", async () => {
    App.closeSidebar && App.closeSidebar();
    toast("جارٍ النسخ إلى Google Drive…");
    backupBtn.disabled = true;
    try {
      const s = await api("/api/backup/run", {});
      toast(`تم النسخ: ${s.files} ملف جديد في Google Drive`);
    } catch (e) { toast(e.message); }
    backupBtn.disabled = false;
    backupTitle();
  });
  backupTitle();

  /* ------------------------- مطابقة الملاك مع قائمة رسمية -------------------------
     طريقتان: لصق الأسماء (POST /api/reconcile يطابقها مع كل الموظفين ويطلع الفرق)،
     أو تأشير الأسماء من القائمة الورقية على قائمة النظام (التأشير محفوظ بالمتصفح). بالطريقتين تُصحَّح جهة الملاك من نفس السطر. */
  const recPanel = $("#reconcilePanel");
  const recStaff = $("#recStaff");
  const recResult = $("#recResult");
  const recTickBox = $("#recTick");
  const STAFF_NAME = { literacy: "ملاك محو الامية", general: "ملاك المديرية العامة", contract: "العقود" };
  let rec = null;      // {staff, lines, ok, wrong, only, choose, none, repeat}

  function personRow(p, opts = {}) {
    const row = el("div", "list-row rec-row");
    const main = el("span", "lr-main");
    const title = el("b", null, opts.line || p.name);
    main.appendChild(title);
    const sub = [];
    if (opts.line && opts.line !== p.name) sub.push("بالنظام: " + p.name);
    sub.push(p.job_text || (p.place && p.place.name ? `${p.place.kind} ${p.place.name}` : "—"));
    main.appendChild(el("span", null, sub.join(" · ")));
    row.appendChild(main);
    const tags = el("span", "lr-tags");
    if (opts.score && opts.score < 100) tags.appendChild(el("span", "tag warn", `تشابه ${opts.score}%`));
    if (opts.extra) opts.extra.forEach((x) => tags.appendChild(x));
    if (p.name) tags.appendChild(quickSelect(p, "staff", STAFF_FULL, row));
    row.appendChild(tags);
    row.tabIndex = 0;
    row.title = "اضغط لفتح بيانات الموظف";
    row.addEventListener("click", () => openPeopleWith(null, p.name));
    return row;
  }

  function recSection(title, items, render, opts = {}) {
    const d = el("details", "st-alert rec-sec" + (opts.good ? " good" : ""));
    if (items.length && !opts.closed) d.open = true;
    const sm = el("summary");
    sm.appendChild(el("b", null, String(items.length)));
    sm.appendChild(el("span", null, title));
    d.appendChild(sm);
    if (!items.length) { d.classList.add("empty"); return d; }
    if (opts.note) d.appendChild(el("p", "form-note", opts.note));
    if (opts.bulk) d.appendChild(opts.bulk());
    const box = el("div", "rec-list");
    items.forEach((x) => box.appendChild(render(x)));
    d.appendChild(box);
    return d;
  }

  // تغيير جماعي لجهة الملاك (بعد تأكيد)
  function bulkBar(people, label, def) {
    const bar = el("div", "st-tools rec-bulk");
    const sel = document.createElement("select"); sel.className = "quick-sel";
    Object.entries(STAFF_FULL).filter(([v]) => v).forEach(([v, t]) => { const o = document.createElement("option"); o.value = v; o.textContent = t; sel.appendChild(o); });
    sel.value = def;
    const go = el("button", "btn ghost sm", "تطبيق على الكل"); go.type = "button";
    go.addEventListener("click", async () => {
      const todo = people.filter((p) => p.staff !== sel.value);
      if (!todo.length) { toast("كلهم على هذا الملاك"); return; }
      if (!confirm(`تغيير جهة الملاك لـ ${todo.length} موظف إلى «${STAFF_FULL[sel.value]}»؟`)) return;
      let done = 0;
      for (const p of todo) {
        try {
          const data = await api("/api/people/save", { original: p.name, person: { name: p.name, gender: p.gender, staff: sel.value,
            job_desc: p.job_desc, place: p.place, specialty: p.specialty, position: p.position } });
          Object.assign(p, data.person); done++;
        } catch (err) { toast(`${p.name}: ${err.message}`); }
      }
      toast(`تم تغيير ${done} موظف`);
      renderRec();
    });
    bar.append(el("span", "form-note", label), sel, go);
    return bar;
  }

  function classify(res) {
    const r = { staff: res.staff, lines: res.rows.length, systemTotal: res.system_total, ok: [], wrong: [], choose: [], none: [], repeat: [],
      only: res.system_only };
    res.rows.forEach((x) => {
      if (x.status === "repeat") r.repeat.push(x);
      else if (x.status === "none") r.none.push(x);
      else if (x.status === "choose") r.choose.push(x);
      else (x.person.staff === res.staff ? r.ok : r.wrong).push(x);
    });
    return r;
  }

  function renderRec() {
    recResult.innerHTML = "";
    if (!rec) return;
    const S = STAFF_NAME[rec.staff];
    const matched = rec.ok.length + rec.wrong.length;
    const sum = el("div", "st-tiles");
    sum.append(
      tile(rec.lines - rec.repeat.length, "اسم بالقائمة الرسمية", rec.repeat.length ? `${rec.repeat.length} مكرر أُهمل` : ""),
      tile(rec.systemTotal, "بالنظام على " + S, ""),
      tile(rec.ok.length, "مطابق وملاكه صحيح", "", "st-hero"),
      tile(rec.wrong.length, "بالقائمة وملاكه بالنظام غير ذلك", ""),
      tile(rec.only.length, "بالنظام وغير موجود بالقائمة", ""),
      tile(rec.choose.length + rec.none.length, "لم يُطابق", `${matched} طوبق من ${rec.lines - rec.repeat.length}`),
    );
    recResult.appendChild(sum);

    recResult.appendChild(recSection(`موجودون بالقائمة الرسمية لكن النظام يسجّلهم على ملاك آخر`, rec.wrong,
      (x) => personRow(x.person, { line: x.line, score: x.score }),
      { note: `غالباً يجب أن يكونوا على ${S}. غيّر كل واحد من قائمته، أو الكل مرة وحدة:`,
        bulk: () => bulkBar(rec.wrong.map((x) => x.person), "الكل إلى:", rec.staff) }));

    recResult.appendChild(recSection(`بالنظام على ${S} وغير موجودين بالقائمة الرسمية`, rec.only,
      (p) => personRow(p),
      { note: "تأكد من كل اسم: إذا ملاكه غير ذلك غيّره من قائمته. (قد يكون الاسم بالقائمة مكتوباً بشكل مختلف كثيراً فيظهر أيضاً تحت «لم يُطابق».)",
        bulk: () => bulkBar(rec.only, "أو الكل إلى:", rec.staff === "general" ? "literacy" : "general") }));

    recResult.appendChild(recSection("أسماء بالقائمة تشبه أكثر من موظف — اختر الصحيح", rec.choose, (x) => {
      const box = el("div", "rec-choose");
      box.appendChild(el("b", null, x.line));
      const opts = el("div", "st-names");
      x.candidates.forEach((c) => {
        const b = el("button", "tag", `${c.name} · ${c.place.name || "—"} · ${STAFF_FULL[c.staff || ""]} (${c.score}%)`); b.type = "button";
        b.addEventListener("click", () => {
          rec.choose = rec.choose.filter((y) => y !== x);
          const row = { line: x.line, status: "close", score: c.score, person: c };
          (c.staff === rec.staff ? rec.ok : rec.wrong).push(row);
          rec.only = rec.only.filter((p) => p.name !== c.name);
          renderRec();
        });
        opts.appendChild(b);
      });
      const no = el("button", "tag warn", "لا أحد منهم"); no.type = "button";
      no.addEventListener("click", () => { rec.choose = rec.choose.filter((y) => y !== x); rec.none.push({ line: x.line }); renderRec(); });
      opts.appendChild(no);
      box.appendChild(opts);
      return box;
    }));

    recResult.appendChild(recSection("أسماء بالقائمة غير موجودة بالنظام", rec.none, (x) => {
      const row = el("div", "list-row rec-row");
      const main = el("span", "lr-main");
      main.appendChild(el("b", null, x.line));
      main.appendChild(el("span", null, "ابحث عنه بجزء من الاسم، أو أضفه من صفحة الموظفين"));
      row.appendChild(main);
      const b = el("button", "btn ghost sm", "بحث"); b.type = "button";
      b.addEventListener("click", () => openPeopleWith(null, x.line.split(" ").slice(0, 2).join(" ")));
      row.appendChild(b);
      return row;
    }));

    recResult.appendChild(recSection("مطابق وملاكه صحيح", rec.ok, (x) => personRow(x.person, { line: x.line, score: x.score }),
      { good: true, closed: true, note: "الأسماء بعلامة «تشابه» طوبقت بدون تطابق حرفي: راجعها بنظرة." }));
    const dups = [...rec.ok, ...rec.wrong].filter((x) => x.dup_of);
    if (dups.length) recResult.appendChild(recSection("سطران بالقائمة طوبقا على نفس الموظف", dups,
      (x) => personRow(x.person, { line: `${x.line} = ${x.dup_of}` })));
  }

  async function runRec() {
    const text = $("#recText").value;
    if (!text.trim()) { toast("الصق أسماء القائمة أولاً"); return; }
    try {
      const res = await api("/api/reconcile", { text, staff: recStaff.value });
      rec = classify(res);
      renderRec();
    } catch (e) { toast(e.message); }
  }
  $("#recRun").addEventListener("click", runRec);
  $("#recText").addEventListener("input", debounce(() => {
    const n = $("#recText").value.split(/\n/).filter((l) => /[؀-ۿ]{2,}\s+[؀-ۿ]{2,}/.test(l)).length;
    $("#recLines").textContent = n ? `${n} اسم` : "";
  }, 200));

  /* تأشير من القائمة الورقية: قائمة النظام مرتبة أبجدياً، تؤشّر كل اسم تلقاه بالورقة.
     غير المؤشرين = بالنظام وليس بالقائمة. والأسماء التي بالورقة ولم تجدها هنا ابحث عنها بالأسفل (ملاكها بالنظام غير ذلك). */
  let tickPeople = [], tickShow = "all", tickQuery = "";
  const tickKey = () => "reconcile_ticks_" + recStaff.value;
  const getTicks = () => { try { return new Set(JSON.parse(localStorage.getItem(tickKey()) || "[]")); } catch { return new Set(); } };
  const setTicks = (s) => { try { localStorage.setItem(tickKey(), JSON.stringify([...s])); } catch { /* اختياري */ } };
  const getExpected = () => { try { return localStorage.getItem(tickKey() + "_n") || ""; } catch { return ""; } };

  async function loadTick() {
    try {
      tickPeople = (await api("/api/people?" + new URLSearchParams({ staff: recStaff.value, limit: 2000 }))).items || [];
      renderTick();
    } catch (e) { toast(e.message); }
  }

  function renderTick() {
    const ticks = getTicks();
    recTickBox.innerHTML = "";
    recTickBox.appendChild(el("p", "form-note",
      `هذه قائمة الموظفين المسجلين بالنظام على ${STAFF_NAME[recStaff.value]} مرتبة أبجدياً. امشِ على القائمة الورقية وأشّر كل اسم تلقاه هنا (البحث يساعدك). التأشير يبقى محفوظاً لو سديت الصفحة.`));
    const top = el("div", "st-tools");
    const exp = document.createElement("input"); exp.type = "number"; exp.min = "0"; exp.placeholder = "عدد القائمة الورقية"; exp.className = "rec-exp";
    exp.value = getExpected();
    const q = document.createElement("input"); q.type = "search"; q.placeholder = "ابحث بالاسم…"; q.value = tickQuery;
    const seg = el("div", "seg");
    [["all", "الكل"], ["no", "غير المؤشر"], ["yes", "المؤشر"]].forEach(([k, t]) => {
      const b = el("button", null, t); b.type = "button";
      b.setAttribute("aria-selected", String(tickShow === k));
      b.addEventListener("click", () => { tickShow = k; renderTick(); });
      seg.appendChild(b);
    });
    const clear = el("button", "btn ghost sm", "مسح التأشير"); clear.type = "button";
    clear.addEventListener("click", () => { if (confirm("مسح كل التأشير والبدء من جديد؟")) { setTicks(new Set()); renderTick(); } });
    top.append(q, seg, exp, clear);
    recTickBox.appendChild(top);

    const status = el("div", "filter-bar");
    recTickBox.appendChild(status);
    const list = el("div", "rec-list");
    recTickBox.appendChild(list);

    const draw = () => {
      const ticks = getTicks();
      const n = tickPeople.filter((p) => ticks.has(p.name)).length;
      const expected = parseInt(exp.value, 10);
      status.innerHTML = "";
      const t = el("span", "fb-text");
      t.append("مؤشر ", el("b", null, String(n)), ` من ${tickPeople.length} بالنظام`);
      if (expected) {
        t.append(` · القائمة الورقية ${expected}`);
        const notFound = expected - n, extra = tickPeople.length - n;
        if (n === tickPeople.length && notFound <= 0) t.append(" · ", el("b", null, "مطابق ✓"));
        else {
          if (notFound > 0) t.append(" · ", el("b", null, `${notFound} اسم بالورقة لم تؤشره`), " (ابحث عنهم بالأسفل: ملاكهم بالنظام غير ذلك أو غير مضافين)");
          if (extra > 0) t.append(" · ", el("b", null, `${extra} بالنظام غير مؤشر`));
        }
      }
      status.appendChild(t);
      const toks = norm2(tickQuery).split(" ").filter(Boolean);
      list.innerHTML = "";
      let i = 0;
      tickPeople.forEach((p) => {
        i++;
        const on = ticks.has(p.name);
        if ((tickShow === "yes" && !on) || (tickShow === "no" && on)) return;
        if (toks.length && !toks.every((x) => norm2(p.name + " " + (p.place.name || "")).includes(x))) return;
        const row = el("div", "list-row rec-row" + (on ? " ticked" : ""));
        const cb = document.createElement("input"); cb.type = "checkbox"; cb.checked = on; cb.className = "rec-cb";
        cb.setAttribute("aria-label", "موجود بالقائمة الورقية");
        const toggle = () => {
          const s = getTicks();
          if (s.has(p.name)) s.delete(p.name); else s.add(p.name);
          setTicks(s);
          draw();
          if (tickQuery) { q.focus(); q.select(); }        // بعد التأشير بالبحث: اكتب الاسم التالي مباشرة
        };
        cb.addEventListener("click", (e) => { e.stopPropagation(); toggle(); });
        row.appendChild(cb);
        row.appendChild(el("span", "place-n", String(i)));
        const main = el("span", "lr-main");
        main.appendChild(el("b", null, p.name));
        main.appendChild(el("span", null, p.job_text || "—"));
        row.appendChild(main);
        const tags = el("span", "lr-tags");
        tags.appendChild(quickSelect(p, "staff", STAFF_FULL, row));
        row.appendChild(tags);
        row.addEventListener("click", toggle);
        list.appendChild(row);
      });
      if (!list.children.length) list.appendChild(el("div", "list-empty", "لا توجد نتائج"));
    };
    q.addEventListener("input", debounce(() => { tickQuery = q.value; draw(); }, 120));
    q.addEventListener("keydown", (e) => {               // Enter = تأشير أول نتيجة
      if (e.key !== "Enter") return;
      e.preventDefault();
      const first = list.querySelector(".rec-row:not(.ticked) .rec-cb") || list.querySelector(".rec-cb");
      if (first) first.click();
    });
    exp.addEventListener("input", () => { try { localStorage.setItem(tickKey() + "_n", exp.value); } catch { /* اختياري */ } draw(); });
    draw();

    // البحث في كل الموظفين: اسم موجود بالورقة وما لقيته فوق ← ملاكه بالنظام غير ذلك
    const sec = section("اسم موجود بالورقة وما لقيته فوق؟", "ابحث عنه بكل الموظفين وغيّر ملاكه");
    const aq = document.createElement("input"); aq.type = "search"; aq.placeholder = "اكتب جزءاً من الاسم…";
    const res = el("div", "rec-list");
    aq.addEventListener("input", debounce(async () => {
      res.innerHTML = "";
      if (aq.value.trim().length < 3) return;
      try {
        const data = await api("/api/people?" + new URLSearchParams({ q: aq.value.trim(), limit: 20 }));
        (data.items || []).forEach((p) => res.appendChild(personRow(p)));
        if (!data.items.length) res.appendChild(el("div", "list-empty", "غير موجود بالنظام — أضفه من صفحة الموظفين"));
      } catch (e) { toast(e.message); }
    }, 250));
    sec.append(aq, res);
    recTickBox.appendChild(sec);
  }
  // توحيد بسيط للبحث بالمتصفح (همزات، ة/ه، ى/ي) مثل norm بالخادم
  const norm2 = (s) => String(s || "").replace(/[ً-ْـ]/g, "").replace(/[إأآ]/g, "ا").replace(/ى/g, "ي").replace(/ة/g, "ه").replace(/\s+/g, " ").trim();

  function recTab(tab) {
    $("#recTabs").querySelectorAll("button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === tab)));
    $("#recPaste").hidden = tab !== "paste";
    recTickBox.hidden = tab !== "tick";
    if (tab === "tick") loadTick();
  }
  $("#recTabs").addEventListener("click", (e) => { const b = e.target.closest("button[data-tab]"); if (b) recTab(b.dataset.tab); });
  recStaff.addEventListener("change", () => {
    rec = null; renderRec();
    if (!recTickBox.hidden) loadTick();
  });
  function openReconcile() {
    recPanel.classList.toggle("over", !statsPanel.hidden);
    openPanel(recPanel, "#recText");
  }
  $("#openReconcile").addEventListener("click", openReconcile);
  onClose.reconcilePanel = () => {
    recPanel.classList.remove("over");
    if (!statsPanel.hidden) loadStats(true);
  };
  // تعديل من صفحة الموظفين فوق المطابقة ← تحديث قائمة التأشير
  const prevPeopleClose = onClose.peoplePanel;
  onClose.peoplePanel = () => { prevPeopleClose(); if (!recPanel.hidden && !recTickBox.hidden) loadTick(); };

  // الرابط /#people أو /#archive يفتح اللوحة مباشرة (يمكن حفظه في المفضلة)
  const fromHash = () => {
    if (location.hash === "#people") $("#openPeople").click();
    else if (location.hash === "#archive") $("#openArchive").click();
    else if (location.hash === "#awliyat") $("#openAwliyat").click();
    else if (location.hash === "#places") $("#openPlaces").click();
    else if (location.hash === "#parties") $("#openParties").click();
    else if (location.hash === "#purposes") { $("#openParties").click(); switchList("purposes"); }
    else if (location.hash === "#home_schools") { $("#openParties").click(); switchList("home_schools"); }
    else if (location.hash === "#refs") $("#openRefs").click();
    else if (location.hash === "#stats") $("#openStats").click();
    else if (location.hash === "#reconcile") openReconcile();
  };
  window.addEventListener("hashchange", fromHash);
  fromHash();
})();
