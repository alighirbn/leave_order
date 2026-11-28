/* فلترة أزرار الخيارات بالكتابة (الحاسبة والموبايل).
   القوائم الطويلة (الأماكن، أنواع الأوامر): كل حرف يُكتب في خانة الجواب يُبقي الأزرار التي فيها كل الكلمات
   (بداية كل كلمة، بلا «ال» وبلا فرق أ/ا، ة/ه، ى/ي، والتشكيل). الرقم لا يفلتر (هو جواب بالرقم)، و«تخطي» وقيم 📷 والإلغاء تبقى دائماً.
   مطابق واحد ← Enter يختاره؛ أكثر ← الأسهم تتنقل بينها. */
(function () {
  const MIN = 12;                     // أقل من هذا لا حاجة للفلترة

  function loose(s) {
    return String(s || "")
      .replace(/[ً-ْٰـ]/g, "")
      .replace(/[أإآٱ]/g, "ا").replace(/ى/g, "ي").replace(/ة/g, "ه").replace(/ؤ/g, "و").replace(/ئ/g, "ي")
      .replace(/[()«»"'\[\]،.\-_/]/g, " ")
      .replace(/\s+/g, " ").trim();
  }

  // زر يبقى ظاهراً مهما كُتب: تخطي (0)، قيمة من الصورة، الإلغاء، أو قيمة غير رقمية
  function kept(b) {
    const v = b.dataset.value || "";
    return v === "0" || !/^\d+$/.test(v) || b.classList.contains("photo") || b.classList.contains("danger");
  }

  // كلمات بلا «ال» في أولها: «الامل» و«امل» سواء، وكل كلمة تُطابق بداية كلمة (لا «العامل» لـ«امل»)
  function words(q) {
    return loose(q).split(" ").filter(Boolean).map((w) => (w.length > 3 ? w.replace(/^ال/, "") : w));
  }
  function matches(key, ws) {
    const kw = words(key);
    return ws.every((w) => kw.some((k) => k.startsWith(w)));
  }

  /* box: حاوية الأزرار. btnSel/groupSel: محدّدا الزر وعنوان المجموعة. يرجع {on, total, hits, pick}. */
  function apply(box, query, btnSel, groupSel) {
    const btns = [...box.querySelectorAll(btnSel)];
    const items = btns.filter((b) => !kept(b));
    const q = loose(query);
    const on = items.length >= MIN && !!q && !/^[\d٠-٩]/.test(q);
    const ws = on ? words(q) : [];
    const hits = [];
    btns.forEach((b) => {
      const ok = !on || kept(b) || matches(b.dataset.key || "", ws);
      b.hidden = !ok;
      b.classList.remove("pick");
      if (on && ok && !kept(b)) hits.push(b);
    });
    box.querySelectorAll(groupSel).forEach((g) => {     // عنوان مجموعة بلا أزرار ظاهرة يختفي
      let n = g.nextElementSibling, any = false;
      while (n && !n.matches(groupSel)) { if (n.matches(btnSel) && !n.hidden && !kept(n)) any = true; n = n.nextElementSibling; }
      g.hidden = on && !any;
    });
    let count = box.querySelector(".opt-count");
    if (!count) { count = document.createElement("div"); count.className = "opt-count"; box.prepend(count); }
    count.hidden = !on;
    let pick = null;
    if (on) {
      if (hits.length === 1) {
        pick = hits[0];
        count.textContent = `مطابق واحد — اضغط Enter لاختياره`;
      } else if (hits.length) {
        count.textContent = `${hits.length} من ${items.length} — الأسهم للتنقل، Enter للاختيار`;
      } else {
        count.textContent = `لا يوجد بهذا الاسم — Enter يرسله كما كتبته`;
      }
      if (pick) pick.classList.add("pick");
    }
    box._hits = hits;
    box._idx = pick ? 0 : -1;
    return { on, total: items.length, hits: hits.length, pick: pick ? pick.dataset.value : null };
  }

  /* الأسهم: تنقل التحديد بين الأزرار المطابقة. يرجع true إذا تعامل مع المفتاح. */
  function move(box, dir) {
    const hits = box._hits || [];
    if (hits.length < 2) return false;
    box._idx = ((box._idx < 0 ? (dir > 0 ? -1 : 0) : box._idx) + dir + hits.length) % hits.length;
    hits.forEach((b, i) => b.classList.toggle("pick", i === box._idx));
    hits[box._idx].scrollIntoView({ block: "nearest" });
    return true;
  }

  /* قيمة الزر المحدد (مطابق واحد، أو المختار بالأسهم)، وإلا null. */
  function picked(box) {
    const hits = box._hits || [];
    if (box._idx >= 0 && hits[box._idx] && !hits[box._idx].hidden) return hits[box._idx].dataset.value;
    return null;
  }

  /* يجهّز الزر للفلترة: مفتاح البحث من نصه، وقيمته. */
  function tag(b, label, value) {
    b.dataset.key = loose(label);
    b.dataset.value = String(value);
  }

  window.OptFilter = { apply, move, picked, tag, loose };
})();
