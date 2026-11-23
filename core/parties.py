# -*- coding: utf-8 -*-
"""صفحة الجهات في الويب: الجهات التي تُرسل إليها كتب التأييد («إلى/ …») في data.json `parties`،
وأغراض التأييد («لغرض …») في `purposes` — نفس المنطق لكل قائمة (key).

الترتيب = ترتيب العرض المرقّم في سؤال «إلى أي جهة يُرسل التأييد؟» (الأحدث استعمالاً أولاً؛ الحوار يقدّم المستعملة بعد كل تأييد).
الجهة الجديدة من الصفحة تُضاف في الأول، والتعديل يبقيها بمكانها. التكرار يُمنع بـ norm (ة/ه، الهمزات، المسافات)."""
import re

from core.data import update_data, load_data
from core.parsers import norm


def _clean(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip(" .،")
    s = re.sub(r"^(إلى|الى|الي)\s*/\s*", "", s)              # «إلى/ » تُضاف في الكتاب نفسه
    return re.sub(r"^لغرض\s+", "", s).strip()                 # و«لغرض» كذلك


def _key(s):
    """نفس مفتاح الحوار (dialog.party_key): بلا ترقيم ولا مسافات، وة/ه والهمزات سواء."""
    return re.sub(r"[^\w]|_", "", norm(s))


LISTS = {"parties": "الجهة", "purposes": "الغرض"}      # مفتاح data.json ← اسمه بالرسائل


def _list_key(key):
    if key not in LISTS: raise ValueError("قائمة غير معروفة")
    return key


def list_parties(path=None, key="parties"):
    return [{"n": i, "name": n} for i, n in enumerate(load_data(path).get(_list_key(key), []), 1)]


def save_party(original, name, path=None, key="parties"):
    """يضيف جهة (original فارغ) أو يعدّل اسمها. يرجع (ok، رسالة)."""
    name = _clean(name)
    if not name:
        return False, f"اكتب {LISTS[_list_key(key)]}."
    with update_data(path) as d:
        lst = list(d.get(key, []))
        same = [x for x in lst if _key(x) == _key(name) and x != original]
        if same:
            return False, f"{LISTS[key]} موجود: «{same[0]}»." if key == "purposes" else f"الجهة موجودة: «{same[0]}»."
        if original:
            if original not in lst:
                return False, "غير موجود (ربما حُذف). حدّث الصفحة."
            lst[lst.index(original)] = name
            msg = "تم التعديل."
        else:
            lst.insert(0, name)
            msg = "تمت الإضافة (في أول القائمة)."
        if lst != d.get(key, []):
            d[key] = lst; d["_changed"] = True
    return True, msg


def delete_party(name, path=None, key="parties"):
    with update_data(path) as d:
        lst = d.get(key, [])
        if name not in lst:
            return False, "غير موجود."
        d[key] = [x for x in lst if x != name]; d["_changed"] = True
    return True, "تم الحذف."
