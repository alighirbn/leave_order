# -*- coding: utf-8 -*-
"""إدارة الموظفين من صفحة الويب (بحث، تعديل، إضافة، حذف) ودمج الاستيراد مع التصحيحات اليدوية.

كل تعديل يمر على core.data.update_data (قفل + قراءة أحدث نسخة من القرص + نسخة احتياطية)،
فيتعايش مع حوار يحفظ أمراً في نفس الوقت. الحقل المعدّل يُسجَّل في person["manual"]
فيحافظ عليه الاستيراد التالي من ملف المحافظة (merge_import)."""
import re
from datetime import date

from core.data import load_data, update_data, mark_manual, place_rows, add_place, ADDED, MANUAL_FIELDS
from core.parsers import norm

GENDERS = {"", "m", "f"}
STAFFS = {"", "literacy", "general", "contract"}
POSITIONS = {"", "مدير", "معاون"}
KINDS = {"مدرسة", "مركز", "قسم", "ديوان", "جهة"}


def _g(text, female):
    """«[معلم/معلمة]» ← بالجنس (للعرض فقط)."""
    return re.sub(r"\[([^/\]]*)/([^\]]*)\]", lambda m: m[2] if female else m[1], text or "")


def public(p):
    place = p.get("place") or {}
    return {"name": p["name"], "gender": p.get("gender", ""), "staff": p.get("staff", ""),
            "job_desc": p.get("job_desc", ""), "job_text": _g(p.get("job_desc", ""), p.get("gender") == "f"),
            "place": {"name": place.get("name", ""), "kind": place.get("kind", "")},
            "specialty": p.get("specialty", ""), "position": p.get("position", ""),
            "home_school": p.get("home_school", ""), "first_start": p.get("first_start", ""),
            "job_title": p.get("job_title", ""), "grade": p.get("grade", ""), "stage": p.get("stage", ""),
            "leave_prior": p.get("leave_prior") or {}, "manual": p.get("manual", [])}


def search(q="", limit=100, path=None, filters=None):
    """الأشخاص الذين تحتوي بياناتهم (الاسم، الوصف، المكان، الاختصاص) كل كلمات q. الاسم المطابق من بدايته أولاً.
    filters: فلاتر صفحة الإحصائية (staff/group/gender/role/tie/subject/place، انظر core.stats.matches)."""
    d = load_data(path)
    toks = norm(q).split()
    hits = []
    if filters:
        from core.stats import matches
        kind_of = {r["name"]: r["kind"] for r in place_rows(d)}
    for p in d.get("people", []):
        if filters and not matches(p, filters, kind_of):
            continue
        nm = norm(p["name"])
        hay = " ".join([nm, norm(p.get("job_desc", "")), norm((p.get("place") or {}).get("name", "")),
                        norm(p.get("specialty", ""))])
        if all(t in hay for t in toks):
            hits.append((0 if toks and nm.startswith(toks[0]) else 1, nm, p))
    hits.sort(key=lambda h: (h[0], h[1]))
    return {"items": [public(p) for _, _, p in hits[:limit]], "total": len(hits)}


def places(path=None):
    """الأماكن بنفس ترقيم الحوار."""
    return [{"n": i, "name": r["name"], "kind": r["kind"]} for i, r in enumerate(place_rows(load_data(path)), 1)]


def home_schools(path=None):
    """المدارس الأصلية المعروفة (قائمة الحوار المحفوظة + ما سُجّل للموظفين) لاقتراحها في النموذج."""
    d = load_data(path)
    out = list(d.get("home_schools", []))
    for p in d.get("people", []):
        h = p.get("home_school")
        if h and h not in out: out.append(h)
    return out


def _clean(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


EXTRA_FIELDS = ("home_school", "first_start", "job_title", "grade", "stage")
# الرصيد السابق (قبل النظام): الحد الأعلى لكل خانة، وأسماؤها في رسائل الخطأ
PRIOR_LIMITS = {"regular": 36, "carry": 180, "sick": 360}
PRIOR_LABELS = {"regular": "الاعتيادية المستعملة قبل النظام", "carry": "المدوَّر من السنوات السابقة", "sick": "المرضية في آخر 5 سنوات"}


def save_person(original, fields, path=None):
    """يعدّل شخصاً (original = اسمه الحالي) أو يضيف جديداً (original فارغ). يرجع (ok, رسالة, الشخص)."""
    name = _clean(fields.get("name"))
    if not name or len(name.split()) < 2:
        return False, "اكتب الاسم الثنائي على الأقل.", None
    gender, staff = fields.get("gender", ""), fields.get("staff", "")
    position = _clean(fields.get("position"))
    if gender not in GENDERS: return False, "الجنس غير صالح.", None
    if staff not in STAFFS: return False, "جهة الملاك غير صالحة.", None
    if position not in POSITIONS: return False, "المنصب غير صالح.", None
    pl = fields.get("place") or {}
    pl_name, pl_kind = _clean(pl.get("name")), _clean(pl.get("kind")) or "مدرسة"
    if pl_name and pl_kind not in KINDS: return False, "نوع المكان غير صالح.", None
    if pl_name:
        pl_name = re.sub(r"^(مدرسة|مدرسه|مركز)\s+", "", pl_name)     # يُحفظ بدون البادئة (النوع في kind)

    with update_data(path) as d:
        people = d.setdefault("people", [])
        row = None
        if original:
            row = next((p for p in people if p["name"] == original), None)
            if row is None:
                return False, "الشخص غير موجود (ربما حُذف أو تغيّر اسمه). حدّث القائمة.", None
        if any(p is not row and norm(p["name"]) == norm(name) for p in people):
            return False, f"يوجد شخص آخر بنفس الاسم: {name}", None
        if row is None:
            row = {"name": name}
            people.append(row)
            mark_manual(row, ADDED)
        elif row["name"] != name:
            if ADDED not in row.get("manual", []):
                row.setdefault("import_name", row["name"])     # ليطابقه الاستيراد التالي بالاسم القديم
            row["name"] = name
        new = {"gender": gender, "staff": staff, "job_desc": _clean(fields.get("job_desc")),
               "specialty": _clean(fields.get("specialty")), "position": position,
               "place": {"name": pl_name, "kind": pl_kind} if pl_name else {}}
        for f in EXTRA_FIELDS:                     # حقول تُرسل فقط من النموذج الكامل (لا تُمسح إذا لم تُرسل)
            if f in fields:
                v = _clean(fields.get(f))
                if f == "home_school": v = re.sub(r"^(?:مدرسة|مدرسه)\s+", "", v).strip("() ")
                new[f] = v
        if new.get("first_start") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", new["first_start"]):
            return False, "تاريخ المباشرة لأول مرة غير صالح.", None
        if "leave_prior" in fields:                # الرصيد السابق (core.balance.prior_of): الأيام، وتاريخ الإدخال يُسجَّل عند تغيّرها
            lp, old_lp = {}, row.get("leave_prior") or {}
            for k, top in PRIOR_LIMITS.items():
                raw = str((fields.get("leave_prior") or {}).get(k, "") or "").strip().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
                if not raw or raw == "0": continue
                if not raw.isdigit() or int(raw) > top:
                    return False, f"{PRIOR_LABELS[k]}: اكتب عدد أيام من 0 إلى {top}.", None
                n = int(raw)
                o = old_lp.get(k) or {}
                lp[k] = o if o.get("days") == n else {"days": n, "date": date.today().isoformat()}
            new["leave_prior"] = lp
        if new.get("home_school"):                 # المدرسة الأصلية: قائمة محفوظة (يقترحها الحوار ونموذج الموظف)
            hs = d.setdefault("home_schools", [])
            if new["home_school"] not in hs: hs.insert(0, new["home_school"])
        for f, v in new.items():
            old = row.get(f) or ({} if f in ("place", "leave_prior") else "")
            if v != old:
                if v in ("", {}): row.pop(f, None)
                else: row[f] = v
                mark_manual(row, f)
        if pl_name:
            add_place(d, pl_name, pl_kind)
        d["_changed"] = True
        return True, "تم الحفظ.", public(row)


def delete_person(name, path=None):
    """يحذف شخصاً. المستورد يُسجَّل في deleted_people فلا يرجعه الاستيراد التالي."""
    with update_data(path) as d:
        people = d.get("people", [])
        row = next((p for p in people if p["name"] == name), None)
        if row is None:
            return False, "الشخص غير موجود."
        people.remove(row)
        if ADDED not in row.get("manual", []):
            dl = d.setdefault("deleted_people", [])
            src = row.get("import_name") or row["name"]
            if src not in dl: dl.append(src)
        d["_changed"] = True
        return True, "تم الحذف."


# ---------------- التكرار ----------------
def person_key(name):
    """مفتاح الشخص: الاسم بعد norm وبدون مسافات («نعمة»=«نعمه»، «عبد الله»=«عبدالله»)."""
    return norm(name or "").replace(" ", "")


def _primary_rank(p):
    """أيّ السطور المكررة هو الأساسي: من له منصب (مدير/معاون)، ثم المركز (الدوام الأصلي) قبل المدرسة (اكمال نصاب).
    قرار المستخدم 2026-11-22: المكرر = معلم باكمال نصاب في مكانين."""
    return (0 if p.get("position") else 1, 0 if (p.get("place") or {}).get("kind") == "مركز" else 1)


def dedupe_people(people):
    """يدمج الأشخاص المكررين (نفس person_key) في سطر واحد: الأساسي بقيمه، والحقول الفارغة فيه تُكمَّل من الباقي.
    يرجع (القائمة بترتيبها الأصلي، [(الاسم الباقي، [الأسماء المدموجة])])."""
    groups = {}
    for i, p in enumerate(people):
        groups.setdefault(person_key(p["name"]), []).append((i, p))
    out, merged = [], []
    for k, rows in groups.items():
        if len(rows) == 1:
            out.append(rows[0]); continue
        ranked = sorted(rows, key=lambda r: (_primary_rank(r[1]), r[0]))
        keep = dict(ranked[0][1])
        for _, o in ranked[1:]:
            for f, v in o.items():
                if f == "manual":
                    keep["manual"] = sorted(set(keep.get("manual", [])) | set(v))
                elif keep.get(f) in (None, "", {}) and v not in (None, "", {}):
                    keep[f] = v
        out.append((min(i for i, _ in rows), keep))
        merged.append((keep["name"], [o["name"] for _, o in ranked[1:]]))
    return [p for _, p in sorted(out, key=lambda r: r[0])], merged


# ---------------- الاستيراد ----------------
def merge_import(new, old):
    """يدمج بيانات ملف المحافظة (new) مع الحالية (old) دون فقدان التصحيحات اليدوية:
    - الحقول المسجلة في manual تُؤخذ من old (والاسم المعدّل كذلك).
    - الأشخاص المضافون يدوياً (added) يبقون، والمحذوفون (deleted_people) لا يرجعون.
    - ترتيب الأماكن: القديم الموجود كما هو، والجديد في الآخر (الأرقام المعروفة لا تتغير).
    - الأماكن غير الموجودة بالملف (أُضيفت في الحوار) تبقى.
    يرجع (data, stats)."""
    stats = {"kept_fields": 0, "kept_people": 0, "added_people": 0, "skipped_deleted": 0, "renamed": 0, "merged_dups": 0}
    old = old or {}
    old_people = old.get("people", [])
    by_src = {person_key(p.get("import_name") or p["name"]): p for p in old_people}
    deleted = {person_key(n) for n in old.get("deleted_people", [])}
    new_people, dups = dedupe_people(new.get("people", []))      # الملف نفسه فيه المكرر بسطرين
    stats["merged_dups"] = len(dups)
    matched, people = set(), []
    for p in new_people:
        key = person_key(p["name"])
        if key in deleted:
            stats["skipped_deleted"] += 1
            continue
        o = by_src.get(key)
        if o is not None:
            matched.add(id(o))
            man = [f for f in o.get("manual", []) if f in MANUAL_FIELDS]
            if man or o.get("import_name"):
                stats["kept_people"] += 1
            for f in man:
                if o.get(f) in (None, "", {}): p.pop(f, None)
                else: p[f] = o[f]
                stats["kept_fields"] += 1
            if o.get("import_name"):
                p["import_name"], p["name"] = o["import_name"], o["name"]
                stats["renamed"] += 1
            if o.get("manual"):
                p["manual"] = list(o["manual"])
        people.append(p)
    for o in old_people:
        if id(o) not in matched and ADDED in o.get("manual", []):
            people.append(o)
            stats["added_people"] += 1
    data = dict(new)
    data["people"] = people
    for k in ("parties", "purposes", "universities", "home_schools"):   # القوائم المحفوظة بالحوار (ليست في ملف المحافظة)
        if old.get(k): data[k] = list(old[k])
    if old.get("deleted_people"):
        data["deleted_people"] = list(old["deleted_people"])
    from core.places import apply_to_import
    apply_to_import(data, old)        # صفحة الأماكن: المحذوف لا يرجع، والاسم القديم لمعاد التسمية يُزال
    # أماكن أُضيفت يدوياً (غير موجودة بالملف) تبقى
    for key in ("schools", "centers", "other_places"):
        for n in old.get(key, []):
            if n not in data.setdefault(key, []):
                data[key].append(n)
    rows_names = {x.get("name") for x in data.setdefault("other_places_rows", [])}
    for r in old.get("other_places_rows", []):
        if r.get("name") not in rows_names:
            data["other_places_rows"].append(r)
    if isinstance(old.get("place_order"), list):
        data["place_order"] = list(old["place_order"])
    else:
        data.pop("place_order", None)
    order = [r["name"] for r in place_rows(data)]          # القديم بترتيبه، والجديد في الآخر
    data["place_order"] = [n for n in data["place_order"] if n in set(order)] + \
                          [n for n in order if n not in set(data["place_order"])]
    return data, stats
