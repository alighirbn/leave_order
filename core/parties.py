# -*- coding: utf-8 -*-
"""صفحة الجهات في الويب: الجهات التي تُرسل إليها كتب التأييد («إلى/ …») في data.json `parties`،
وأغراض التأييد («لغرض …») في `purposes`، والمدارس الأصلية للمكلفين من المديرية في `home_schools` — نفس المنطق لكل قائمة (key).
المدارس الأصلية مربوطة بالموظفين (`home_school`): العرض يضم ما سُجّل للموظفين مع عددهم، والتعديل والحذف ينتقلان لهم.

الترتيب = ترتيب العرض المرقّم في سؤال «إلى أي جهة يُرسل التأييد؟» (الأحدث استعمالاً أولاً؛ الحوار يقدّم المستعملة بعد كل تأييد).
الجهة الجديدة من الصفحة تُضاف في الأول، والتعديل يبقيها بمكانها. التكرار يُمنع بـ norm (ة/ه، الهمزات، المسافات)."""
import re

from core.data import update_data, load_data, mark_manual
from core.parsers import norm


def _clean(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip(" .،")
    s = re.sub(r"^(إلى|الى|الي)\s*/\s*", "", s)              # «إلى/ » تُضاف في الكتاب نفسه
    return re.sub(r"^لغرض\s+", "", s).strip()                 # و«لغرض» كذلك


def _clean_school(s):
    """المدرسة الأصلية تُحفظ بلا البادئة «مدرسة» وبلا أقواس (النص يكتب «على ملاك مدرسة (X)»)."""
    s = re.sub(r"\s+", " ", str(s or "")).strip(" .،")
    return re.sub(r"^(?:مدرسة|مدرسه)\s+", "", s).strip("() ").strip()


def _key(s):
    """نفس مفتاح الحوار (dialog.party_key): بلا ترقيم ولا مسافات، وة/ه والهمزات سواء."""
    return re.sub(r"[^\w]|_", "", norm(s))


LISTS = {"parties": "الجهة", "purposes": "الغرض", "home_schools": "المدرسة"}      # مفتاح data.json ← اسمه بالرسائل
LINKED = {"home_schools": "home_school"}       # قائمة مربوطة بحقل الموظف: التعديل والحذف ينتقلان للموظفين


def _list_key(key):
    if key not in LISTS: raise ValueError("قائمة غير معروفة")
    return key


def _items(d, key):
    """القائمة المحفوظة، والمربوطة تضم أيضاً ما سُجّل للموظفين ولم يُضف لها (في الآخر)."""
    lst = list(d.get(key, []))
    f = LINKED.get(key)
    if f:
        for p in d.get("people", []):
            v = p.get(f)
            if v and v not in lst: lst.append(v)
    return lst


def list_parties(path=None, key="parties"):
    d = load_data(path)
    lst = _items(d, _list_key(key))
    f = LINKED.get(key)
    out = [{"n": i, "name": n} for i, n in enumerate(lst, 1)]
    if f:                                       # عدد الموظفين وأسماؤهم لكل مدرسة أصلية
        for it in out:
            names = [p["name"] for p in d.get("people", []) if p.get(f) == it["name"]]
            it["count"], it["people"] = len(names), names
    return out


def save_party(original, name, path=None, key="parties"):
    """يضيف جهة (original فارغ) أو يعدّل اسمها. يرجع (ok، رسالة)."""
    name = _clean_school(name) if _list_key(key) == "home_schools" else _clean(name)
    if not name:
        return False, f"اكتب {LISTS[key]}."
    f = LINKED.get(key)
    with update_data(path) as d:
        lst = _items(d, key)
        same = [x for x in lst if _key(x) == _key(name) and x != original]
        if same:
            return False, (f"{LISTS[key]} موجود: «{same[0]}»." if key == "purposes"
                           else f"{LISTS[key]} موجودة: «{same[0]}».")
        if original:
            if original not in lst:
                return False, "غير موجود (ربما حُذف). حدّث الصفحة."
            lst[lst.index(original)] = name
            msg = "تم التعديل."
            if f and name != original:          # المدرسة الأصلية: الاسم الجديد عند كل موظفيها
                n = 0
                for p in d.get("people", []):
                    if p.get(f) == original:
                        p[f] = name; mark_manual(p, f); n += 1
                if n: msg = f"تم التعديل، وتحدّث عند {n} من الموظفين."
                d["_changed"] = True
        else:
            lst.insert(0, name)
            msg = "تمت الإضافة (في أول القائمة)."
        if lst != d.get(key, []):
            d[key] = lst; d["_changed"] = True
    return True, msg


def delete_party(name, path=None, key="parties"):
    f = LINKED.get(_list_key(key))
    with update_data(path) as d:
        if name not in _items(d, key):
            return False, "غير موجود."
        d[key] = [x for x in d.get(key, []) if x != name]; d["_changed"] = True
        n = 0
        if f:                                   # موظفوها يصيرون بلا مدرسة أصلية (يُسألون عنها بالأمر القادم)
            for p in d.get("people", []):
                if p.get(f) == name:
                    p.pop(f, None); mark_manual(p, f); n += 1
    return True, f"تم الحذف، وأُزيلت عن {n} من الموظفين." if n else "تم الحذف."
