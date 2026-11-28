# -*- coding: utf-8 -*-
"""قراءة data.json وحفظه، وأدوات مشتركة بين الحوار وصفحة الموظفين في الويب.

كل تعديل على الملف يمر على DATA_LOCK ويقرأ النسخة الحالية من القرص أولاً (update_data)،
فلا تضيع تعديلات صفحة الموظفين إذا حفظ الحوار أمراً في نفس الوقت، والعكس."""
import json, os, shutil, tempfile, threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from core.arabic_io import P
from core.paths import DATA_FILE

DATA_LOCK = threading.RLock()

# حقول الشخص التي يمكن تصحيحها يدوياً (في الحوار أو صفحة الموظفين)، وتُحفظ أسماؤها في person["manual"]
# فيحافظ عليها الاستيراد من ملف المحافظة. «added» = الشخص أُضيف يدوياً (غير موجود بالملف).
MANUAL_FIELDS = ("gender", "staff", "job_desc", "place", "specialty", "position", "job_title", "grade", "stage", "home_school", "first_start", "leave_prior")
ADDED = "added"


def load_data(path=None):
    path = Path(path or DATA_FILE)
    if not path.exists():
        if path != DATA_FILE:
            return {"people": [], "schools": [], "centers": []}
        sample = {
            "people": [
                {"name": "زينب عبد الحسين ابراهيم", "gender": "f"},
                {"name": "امال مكي كاظم", "gender": "f"},
                {"name": "كرار إبراهيم حطاب", "gender": "m"},
                {"name": "اقبال حاكم يوسف", "gender": "f"},
                {"name": "عامر علي هاني", "gender": "m"},
            ],
            "schools": ["اعلام الدين للتعليم المسرع", "الشهب الثاقبة للتعليم المسرع"],
        }
        path.write_text(json.dumps(sample, ensure_ascii=False, indent=2), encoding="utf-8")
        P("أنشأت data.json بأسماء تجريبية. عدّله بأسماء المعلمين والمدارس الفعلية.")
    return json.loads(path.read_text(encoding="utf-8"))


def save_data(data, path=None):
    """يحفظ ذرياً، مع نسخة مؤرخة من الملف السابق في backups/ بجانبه."""
    path = Path(path or DATA_FILE)
    with DATA_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            backup_dir = path.parent / "backups"
            backup_dir.mkdir(exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            shutil.copy2(path, backup_dir / f"{path.stem}_{stamp}{path.suffix}")
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="", suffix=".tmp",
                prefix=f".{path.name}.", dir=path.parent, delete=False,
            ) as temp:
                temp_path = Path(temp.name)
                json.dump(data, temp, ensure_ascii=False, indent=2)
                temp.write("\n")
                temp.flush()
                os.fsync(temp.fileno())
            os.replace(temp_path, path)
        finally:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink()


@contextmanager
def update_data(path=None, fallback=None):
    """with update_data() as d: ... — يقرأ أحدث نسخة من القرص (أو fallback إن لم يوجد الملف)،
    ويحفظها بعد الكتلة إذا رجعت الكتلة بدون استثناء ووضعت d["_changed"] = True."""
    path = Path(path or DATA_FILE)
    with DATA_LOCK:
        d = load_data(path) if path.exists() else (fallback if fallback is not None else load_data(path))
        yield d
        if d.pop("_changed", False):
            save_data(d, path)


def mark_manual(row, *fields):
    """يسجّل أن هذه الحقول صُحّحت يدوياً (يحافظ عليها الاستيراد)."""
    m = set(row.get("manual") or [])
    m.update(fields)
    row["manual"] = sorted(m)


# ---------------- الأماكن ----------------
def place_rows(data):
    """قائمة الأماكن المرقّمة بترتيب ثابت (place_order): المكان الجديد في الآخر فلا تتغير أرقام الموجود.
    بدون place_order يُهيّأ بالترتيب الافتراضي (مدارس، مراكز، أخرى) ويُحفظ مع أول حفظ للبيانات."""
    other_rows = data.get("other_places_rows", [])
    rows = [{"name": s, "kind": "مدرسة"} for s in data.get("schools", [])] + \
           [{"name": c, "kind": "مركز"} for c in data.get("centers", [])] + \
           [{"name": p["name"], "kind": p.get("kind") or "جهة"} for p in other_rows] + \
           [{"name": p, "kind": "جهة"} for p in data.get("other_places", []) if p not in [x.get("name") for x in other_rows]]
    if not isinstance(data.get("place_order"), list):
        data["place_order"] = list(dict.fromkeys(r["name"] for r in rows))
    pos = {n: i for i, n in enumerate(data["place_order"])}
    rows.sort(key=lambda r: pos.get(r["name"], len(pos)))     # sort ثابت: غير المرتب يبقى بترتيبه في الآخر
    return rows


def add_place(data, name, kind):
    """يضيف مكاناً جديداً لقائمته ولآخر place_order. يرجع True إذا تغيّر شيء."""
    kind = kind or "جهة"
    if kind == "مدرسة":
        lst = data.setdefault("schools", [])
    elif kind == "مركز":
        lst = data.setdefault("centers", [])
    else:
        lst = data.setdefault("other_places", [])
    if name in lst:
        return False
    order = data.get("place_order")
    if not isinstance(order, list):
        order = data["place_order"] = [r["name"] for r in place_rows(data)]
    lst.append(name)
    if name not in order:
        order.append(name)                     # آخر القائمة: لا يغيّر أرقام الموجود
    if kind not in ("مدرسة", "مركز"):
        rows = data.setdefault("other_places_rows", [])
        rowp = next((x for x in rows if x.get("name") == name), None)
        if rowp is None:
            rows.append({"name": name, "kind": kind})
        else:
            rowp["kind"] = kind
    return True
