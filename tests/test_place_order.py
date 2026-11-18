# -*- coding: utf-8 -*-
"""يتأكد أن أرقام الأماكن في القائمة ثابتة: المكان الجديد (مدرسة أو مركز أو جهة) يُضاف في الآخر،
والترتيب يبقى بعد إعادة التحميل من الملف. يعمل على نسخة مؤقتة من tests/fixture_data.json."""
import json, shutil, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.dialog import OrdersMixin

bad = 0
def check(what, got, expect):
    global bad
    if got != expect:
        bad += 1
        print(f"✘ {what}: {got!r} والمتوقع {expect!r}")

tmp = Path(tempfile.mkdtemp(prefix="leave_order_places_"))
try:
    path = tmp / "data.json"
    shutil.copy(ROOT / "tests" / "fixture_data.json", path)
    load = lambda: json.loads(path.read_text(encoding="utf-8"))

    m = OrdersMixin()
    m.init_orders(load(), path)
    before = [r["name"] for r in m.place_rows]
    first_center = next(r["name"] for r in m.place_rows if r["kind"] == "مركز")

    # إضافة مدرسة ثم جهة ثم مركز: كلها في الآخر بترتيب الإضافة
    new = [("مدرسة اختبار جديدة", "مدرسة"), ("قسم اختبار", "قسم"), ("مركز اختبار جديد", "مركز")]
    for name, kind in new:
        m.remember({"person": {"name": "شخص اختبار", "gender": "m"}, "work_place": {"name": name, "kind": kind}})
    after = [r["name"] for r in m.place_rows]
    check("الأماكن الموجودة لم تتغير أرقامها", after[:len(before)], before)
    check("الجديدة في الآخر بترتيب الإضافة", after[len(before):], [n for n, _ in new])
    check("رقم أول مركز ثابت", after.index(first_center), before.index(first_center))

    # إعادة التحميل من الملف تعطي نفس الترتيب ونفس الأنواع
    m2 = OrdersMixin()
    m2.init_orders(load(), path)
    check("نفس الترتيب بعد إعادة التحميل", [r["name"] for r in m2.place_rows], after)
    check("نوع المدرسة الجديدة", next(r["kind"] for r in m2.place_rows if r["name"] == new[0][0]), "مدرسة")
    check("الرقم يختار المكان الصحيح", m2.parse_place(str(len(before) + 1)).value["name"], new[0][0])

    # بيانات قديمة فيها مكان غير موجود في place_order (مثلاً أُضيف يدوياً): يذهب للآخر
    d = load(); d["schools"].append("مدرسة مضافة يدوياً")
    m3 = OrdersMixin(); m3.init_orders(d, path)
    check("مكان خارج place_order يذهب للآخر", m3.place_rows[-1]["name"], "مدرسة مضافة يدوياً")
    check("وباقي الترتيب كما هو", [r["name"] for r in m3.place_rows][:-1], after)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"ترتيب الأماكن: المشاكل: {bad}")
sys.exit(1 if bad else 0)
