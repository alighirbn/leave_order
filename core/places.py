# -*- coding: utf-8 -*-
"""صفحة الأماكن في الويب: عرض/إضافة/تعديل/حذف المدارس والمراكز والجهات الأخرى.

الترقيم ثابت (place_order): التعديل يبقي المكان برقمه، والجديد في الآخر.
تعديل الاسم أو النوع ينتقل لكل موظف مربوط بالمكان (place، والوصف الوظيفي إن ذُكر فيه).
الاستيراد التالي من ملف المحافظة لا يرجع المحذوف ولا الاسم القديم (deleted_places / place_renames في data.json)."""
import re

from core.data import update_data, load_data, place_rows, add_place, mark_manual
from core.parsers import norm

KINDS = ("مدرسة", "مركز", "قسم", "ديوان", "جهة")


def _clean(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return re.sub(r"^(مدرسة|مدرسه|مركز)\s+", "", s)            # يُحفظ بدون البادئة (النوع في kind)


def _place_text(name, kind):
    return f"{kind} ({name})" if kind in ("مدرسة", "مركز") else f"({name})"


def _users(d, name):
    return [p for p in d.get("people", []) if (p.get("place") or {}).get("name") == name]


def list_places(path=None):
    """الأماكن بترقيم الحوار، مع عدد الموظفين المربوطين بكل مكان."""
    d = load_data(path)
    count = {}
    for p in d.get("people", []):
        n = (p.get("place") or {}).get("name")
        if n: count[n] = count.get(n, 0) + 1
    return [{"n": i, "name": r["name"], "kind": r["kind"], "people": count.get(r["name"], 0)}
            for i, r in enumerate(place_rows(d), 1)]


def _remove(d, name):
    """يحذف المكان من قوائمه (لا من place_order). يرجع True إذا وُجد."""
    found = False
    for key in ("schools", "centers", "other_places"):
        lst = d.get(key, [])
        if name in lst:
            d[key] = [x for x in lst if x != name]; found = True
    rows = d.get("other_places_rows", [])
    if any(r.get("name") == name for r in rows):
        d["other_places_rows"] = [r for r in rows if r.get("name") != name]; found = True
    return found


def save_place(original, name, kind, path=None):
    """يضيف مكاناً (original فارغ) أو يعدّل اسمه/نوعه. يرجع (ok، رسالة، عدد الموظفين المحدَّثين)."""
    name, kind = _clean(name), (kind or "").strip()
    if not name:
        return False, "اكتب اسم المكان.", 0
    if kind not in KINDS:
        return False, "نوع المكان غير صالح.", 0
    with update_data(path) as d:
        rows = place_rows(d)
        if original and not any(r["name"] == original for r in rows):
            return False, "المكان غير موجود (ربما حُذف). حدّث القائمة.", 0
        if any(r["name"] != original and norm(r["name"]) == norm(name) for r in rows):
            return False, f"يوجد مكان بنفس الاسم: {name}", 0
        if not original:
            add_place(d, name, kind)
            d["_changed"] = True
            return True, "أُضيف المكان في آخر القائمة.", 0
        old_kind = next(r["kind"] for r in rows if r["name"] == original)
        if name == original and kind == old_kind:
            return True, "لا تغيير.", 0
        order = d["place_order"]
        idx = order.index(original) if original in order else None
        _remove(d, original)
        add_place(d, name, kind)
        order = d["place_order"]
        if idx is not None:                                         # يبقى برقمه
            order[:] = [n for n in order if n != original and n != name]
            order.insert(idx, name)
        if name != original:
            ren = d.setdefault("place_renames", {})
            for k, v in list(ren.items()):
                if v == original: ren[k] = name                      # سلسلة: أ←ب ثم ب←ج
            ren[original] = name
            d["deleted_places"] = [x for x in d.get("deleted_places", []) if x != name]
        old_pat = re.compile(r"(?:(?:مدرسة|مدرسه|مركز)\s*)?\(\s*" + re.escape(original) + r"\s*\)")
        moved = 0
        for p in _users(d, original):
            p["place"] = {"name": name, "kind": kind}
            fields = ["place"]
            job = p.get("job_desc") or ""
            if old_pat.search(job):
                p["job_desc"] = old_pat.sub(lambda m: _place_text(name, kind), job, count=1)
                fields.append("job_desc")
            mark_manual(p, *fields)
            moved += 1
        d["_changed"] = True
    return True, "تم الحفظ" + (f"، وتحدّث عند {moved} موظف." if moved else "."), moved


def delete_place(name, path=None):
    """يحذف المكان. الموظفون المربوطون به يصيرون بلا مكان محفوظ (يُسأل في الأمر). يرجع (ok، رسالة)."""
    with update_data(path) as d:
        if not _remove(d, name):
            return False, "المكان غير موجود (ربما حُذف). حدّث القائمة."
        d["place_order"] = [n for n in d.get("place_order", []) if n != name]
        dl = d.setdefault("deleted_places", [])
        if name not in dl: dl.append(name)
        users = _users(d, name)
        for p in users:
            p["place"] = {}
            mark_manual(p, "place")
        d["_changed"] = True
    return True, "تم الحذف" + (f"، و{len(users)} موظف صار بلا مكان محفوظ." if users else ".")


def apply_to_import(data, old):
    """للاستيراد (merge_import): المحذوف لا يرجع، والاسم القديم لمكان مُعاد تسميته يُزال (يبقى الجديد من البيانات الحالية)."""
    gone = set(old.get("deleted_places", [])) | set(old.get("place_renames", {}))
    if not gone:
        return
    for key in ("schools", "centers", "other_places"):
        data[key] = [n for n in data.get(key, []) if n not in gone]
    data["other_places_rows"] = [r for r in data.get("other_places_rows", []) if r.get("name") not in gone]
    ren = old.get("place_renames", {})
    for p in data.get("people", []):
        pl = p.get("place") or {}
        if pl.get("name") in ren:
            p["place"] = {**pl, "name": ren[pl["name"]]}
    for k in ("deleted_places", "place_renames"):
        if old.get(k): data[k] = old[k]
