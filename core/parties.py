# -*- coding: utf-8 -*-
"""صفحة الجهات في الويب: الجهات التي تُرسل إليها كتب التأييد («إلى/ …»)، محفوظة في data.json `parties`.

الترتيب = ترتيب العرض المرقّم في سؤال «إلى أي جهة يُرسل التأييد؟» (الأحدث استعمالاً أولاً؛ الحوار يقدّم المستعملة بعد كل تأييد).
الجهة الجديدة من الصفحة تُضاف في الأول، والتعديل يبقيها بمكانها. التكرار يُمنع بـ norm (ة/ه، الهمزات، المسافات)."""
import re

from core.data import update_data, load_data
from core.parsers import norm


def _clean(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip(" .،")
    return re.sub(r"^(إلى|الى|الي)\s*/\s*", "", s).strip()        # «إلى/ » تُضاف في الكتاب نفسه


def _key(s):
    return norm(s).replace(" ", "")


def list_parties(path=None):
    return [{"n": i, "name": n} for i, n in enumerate(load_data(path).get("parties", []), 1)]


def save_party(original, name, path=None):
    """يضيف جهة (original فارغ) أو يعدّل اسمها. يرجع (ok، رسالة)."""
    name = _clean(name)
    if not name:
        return False, "اكتب اسم الجهة."
    with update_data(path) as d:
        lst = list(d.get("parties", []))
        same = [x for x in lst if _key(x) == _key(name) and x != original]
        if same:
            return False, f"الجهة موجودة: «{same[0]}»."
        if original:
            if original not in lst:
                return False, "الجهة غير موجودة (ربما حُذفت). حدّث الصفحة."
            lst[lst.index(original)] = name
            msg = "تم تعديل الجهة."
        else:
            lst.insert(0, name)
            msg = "تمت إضافة الجهة (في أول القائمة)."
        if lst != d.get("parties", []):
            d["parties"] = lst; d["_changed"] = True
    return True, msg


def delete_party(name, path=None):
    with update_data(path) as d:
        lst = d.get("parties", [])
        if name not in lst:
            return False, "الجهة غير موجودة."
        d["parties"] = [x for x in lst if x != name]; d["_changed"] = True
    return True, "تم حذف الجهة."
