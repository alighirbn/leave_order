# -*- coding: utf-8 -*-
"""صفحة «المراجع والموقّعون» في الويب: قوائم settings.json التي تتغير بالتاريخ.

كل عنصر {"from": "YYYY-MM-DD", "ref"|"name": "..."}؛ الكتاب يأخذ آخر مدخل تاريخه ≤ تاريخ الإصدار.
لذلك عند تغيّر المدير أو الأمر يُضاف سطر جديد بتاريخ بدايته ولا يُحذف القديم.
الحفظ يحدّث settings.json (مع نسخة في backups/) والإعدادات المحمّلة في الذاكرة، فلا حاجة لإعادة تشغيل الخادم."""
import json, os, shutil, tempfile
from datetime import date, datetime

from core.paths import SETTINGS_FILE, BACKUPS
from core.data import DATA_LOCK

SECTIONS = {   # المفتاح ← (العنوان، حقل القيمة، شرح)
    "directors_general": ("المدير العام", "name", "يُكتب في توقيع أوامر المدير العام."),
    "dept_heads": ("مدير القسم", "name", "يُكتب في توقيع أوامر مدير القسم."),
    "legal_officers": ("الحقوقي", "name", "يُكتب في مصادقة التعهد الخطي (كتاب عدم تعارض)."),
    "ministerial_orders": ("الأمر الوزاري (الصلاحيات)", "ref", "رقمه وتاريخه كما يُكتب في الاستناد، مثل: 4/1/4124 في 3/9/2026"),
    "admin_orders": ("الأمر الإداري (الصلاحيات)", "ref", "رقمه وتاريخه كما يُكتب في الاستناد، مثل: 32917 في 18/9/2026"),
}


def _read():
    return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))


def current(items, field, today=None):
    """المدخل الساري اليوم (آخر from ≤ اليوم)."""
    today = today or date.today()
    best = None
    for o in sorted(items, key=lambda o: o["from"]):
        if o["from"] <= today.isoformat():
            best = o
    return best.get(field) if best else None


def get_all():
    s = _read()
    out = []
    for key, (title, field, hint) in SECTIONS.items():
        items = sorted(s.get(key, []), key=lambda o: o["from"])
        out.append({"key": key, "title": title, "field": field, "hint": hint,
                    "items": [{"from": o["from"], "value": o.get(field, "")} for o in items],
                    "current": current(items, field)})
    return out


def save_section(key, items):
    """يستبدل قائمة واحدة. يرجع (ok، رسالة)."""
    if key not in SECTIONS:
        return False, "قسم غير معروف."
    field = SECTIONS[key][1]
    clean, seen = [], set()
    for it in items or []:
        frm = str(it.get("from") or "").strip()
        val = " ".join(str(it.get("value") or "").split())
        if not frm and not val:
            continue                                   # سطر فارغ يُهمل
        try:
            datetime.strptime(frm, "%Y-%m-%d")
        except ValueError:
            return False, f"تاريخ غير صالح: «{frm or 'فارغ'}». اختر التاريخ من الحقل."
        if not val:
            return False, f"اكتب القيمة لسطر التاريخ {frm}."
        if frm in seen:
            return False, f"تاريخ مكرر: {frm}. لكل تاريخ سطر واحد."
        seen.add(frm)
        clean.append({"from": frm, field: val})
    if not clean:
        return False, "لا بد من سطر واحد على الأقل (الكتب تحتاجه)."
    clean.sort(key=lambda o: o["from"])
    with DATA_LOCK:
        s = _read()
        s[key] = clean
        _write(s)
        _reload(s)
    return True, "تم الحفظ، ويُطبَّق من الكتاب التالي."


def _write(s):
    BACKUPS.mkdir(exist_ok=True)
    shutil.copy2(SETTINGS_FILE, BACKUPS / f"settings_{datetime.now():%Y%m%d_%H%M%S_%f}.json")
    fd, tmp = tempfile.mkstemp(prefix=".settings.", suffix=".tmp", dir=SETTINGS_FILE.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False, indent=2); f.write("\n")
        os.replace(tmp, SETTINGS_FILE)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def _reload(s):
    """leave وadmin_orders قرأا settings.json عند الاستيراد: نحدّث نسختهما في الذاكرة."""
    import core.leave as L, core.admin_orders as O
    for mod in (L, O):
        mod.SETTINGS.clear(); mod.SETTINGS.update(s)
