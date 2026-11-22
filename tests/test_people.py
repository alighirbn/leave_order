# -*- coding: utf-8 -*-
"""صفحة الموظفين ودمج الاستيراد (core.people) على نسخة مؤقتة من tests/fixture_data.json:
تعديل/إضافة/حذف، تسجيل الحقول المصحّحة (manual)، الاستيراد يحافظ عليها، وحفظ الحوار لا يمسح تعديل الويب."""
import copy, json, shutil, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import people as PE
from core.data import load_data
from core.dialog import OrdersMixin

bad = total = 0
def check(what, got, expect):
    global bad, total
    total += 1
    if got != expect:
        bad += 1
        print(f"✘ {what}: {got!r} والمتوقع {expect!r}")

tmp = Path(tempfile.mkdtemp(prefix="leave_order_people_"))
try:
    path = tmp / "data.json"
    shutil.copy(ROOT / "tests" / "fixture_data.json", path)
    fixture = load_data(path)
    first = fixture["people"][0]
    find = lambda name: next((p for p in load_data(path)["people"] if p["name"] == name), None)

    # ---- البحث ----
    r = PE.search(first["name"].split()[0], path=path)
    check("البحث بالاسم الأول يجد الشخص", any(p["name"] == first["name"] for p in r["items"]), True)
    check("بحث بلا نتائج", PE.search("لا يوجد اسم كهذا", path=path)["total"], 0)
    check("الأماكن مرقمة من 1", PE.places(path=path)[0]["n"], 1)

    # ---- تعديل ----
    ok, msg, p = PE.save_person(first["name"], {**PE.public(first), "staff": "contract", "gender": "f",
                                                "place": {"name": "مدرسة مكان جديد للاختبار", "kind": "مدرسة"}}, path=path)
    check("تعديل: نجح", (ok, msg), (True, "تم الحفظ."))
    row = find(first["name"])
    check("تعديل: القيم", (row["staff"], row["gender"], row["place"]), ("contract", "f", {"name": "مكان جديد للاختبار", "kind": "مدرسة"}))
    check("تعديل: manual (المتغيّر فقط)", set(row["manual"]), {"staff", "place"} | ({"gender"} if first.get("gender") != "f" else set()))
    check("تعديل: المكان الجديد أُضيف في آخر القائمة", PE.places(path=path)[-1]["name"], "مكان جديد للاختبار")

    # ---- تحقق ----
    check("اسم ناقص يُرفض", PE.save_person("", {"name": "علي"}, path=path)[0], False)
    check("جهة ملاك غير صالحة تُرفض", PE.save_person(first["name"], {"name": first["name"], "staff": "x"}, path=path)[0], False)
    second = fixture["people"][1]["name"]
    check("اسم مكرر يُرفض", PE.save_person("", {"name": second}, path=path)[0], False)

    # ---- إضافة وإعادة تسمية وحذف ----
    ok, _, p = PE.save_person("", {"name": "شخص مضاف للاختبار", "gender": "m"}, path=path)
    check("إضافة: manual=added", (ok, "added" in find("شخص مضاف للاختبار")["manual"]), (True, True))
    ok, _, _ = PE.save_person(second, {**PE.public(find(second)), "name": second + " الجديد"}, path=path)
    check("إعادة تسمية تحفظ الاسم الأصلي للاستيراد", find(second + " الجديد").get("import_name"), second)
    third = fixture["people"][2]["name"]
    check("حذف", PE.delete_person(third, path=path)[0], True)
    check("المحذوف المستورد في deleted_people", third in load_data(path).get("deleted_people", []), True)

    # ---- الحوار يحفظ بعد تعديل الويب: لا يضيع شيء ----
    m = OrdersMixin()
    m.init_orders(copy.deepcopy(fixture), path)          # بيانات قديمة في الذاكرة (قبل تعديلات الويب)
    PE.save_person("", {"name": "شخص بلا جنس للاختبار"}, path=path)
    nog = "شخص بلا جنس للاختبار"
    m.remember({"person": {"name": "شخص من الحوار", "gender": "f"}, "job_desc": "معلمة", "staff": "literacy"})
    check("حفظ الحوار لم يمسح تعديل الويب", find(first["name"])["staff"], "contract")
    check("حفظ الحوار لم يرجع المحذوف", find(third), None)
    check("الشخص الجديد من الحوار محفوظ ومعلَّم added", "added" in find("شخص من الحوار")["manual"], True)
    m.remember({"person": {"name": nog, "gender": "m"}})
    check("الجنس الذي سُئل عنه في الحوار يُحفظ", find(nog)["gender"], "m")

    # ---- أمر بدأ قبل تعديل الصفحة وأكّد القيمة القديمة كما هي: لا يرجعها (كان يرجع «المديرية العربية») ----
    snap = {"name": nog, "gender": "m", "job_desc": "موظف قديم", "staff": "general", "place": {}}
    PE.save_person(nog, {"name": nog, "gender": "m", "job_desc": "موظف مصحّح", "staff": "literacy"}, path=path)
    m.remember({"person": dict(snap), "job_desc": "موظف قديم", "staff": "general"})
    check("القيمة المؤكَّدة القديمة لا تمسح التصحيح", (find(nog)["job_desc"], find(nog)["staff"]), ("موظف مصحّح", "literacy"))
    m.remember({"person": dict(snap), "job_desc": "موظف بوصف جديد من الحوار"})
    check("ما غيّره المستخدم في الحوار يُحفظ", find(nog)["job_desc"], "موظف بوصف جديد من الحوار")
    snap2 = {"name": nog, "gender": "m", "job_desc": "[معلم/معلمة] مدرسة (س)"}
    PE.save_person(nog, {"name": nog, "gender": "m", "job_desc": "معلم مدرسة (ص)"}, path=path)
    m.remember({"person": snap2, "job_desc": "معلم مدرسة (س)"})       # المؤكَّد = القالب المحسوم بالجنس
    check("القالب المحسوم بالجنس يُعدّ نفس القيمة", find(nog)["job_desc"], "معلم مدرسة (ص)")

    # ---- الاستيراد ----
    xlsx = copy.deepcopy(fixture)                 # «ملف المحافظة» = البيانات الأصلية (بدون التعديلات)
    xlsx["schools"].append("مدرسة جديدة من الملف")
    old_places = [p["name"] for p in PE.places(path=path)]
    merged, st = PE.merge_import(xlsx, load_data(path))
    by = {p["name"]: p for p in merged["people"]}
    check("الاستيراد: الحقول المصحّحة باقية", (by[first["name"]]["staff"], by[first["name"]]["gender"]), ("contract", "f"))
    check("الاستيراد: الاسم المعدّل باقٍ", second + " الجديد" in by and second not in by, True)
    check("الاستيراد: المحذوف لا يرجع", third in by, False)
    check("الاستيراد: المضاف يدوياً باقٍ", ("شخص مضاف للاختبار" in by, "شخص من الحوار" in by, by[nog]["gender"]), (True, True, "m"))
    from core.data import place_rows
    new_places = [r["name"] for r in place_rows(merged)]
    check("الاستيراد: أرقام الأماكن الموجودة لم تتغير", new_places[:len(old_places)], old_places)
    check("الاستيراد: المكان الجديد في الآخر", new_places[-1], "مدرسة جديدة من الملف")
    check("الاستيراد: إحصاء", (st["renamed"], st["skipped_deleted"], st["added_people"]), (1, 1, 3))
    check("الاستيراد: شخص بلا تعديل يأخذ قيم الملف", by[fixture["people"][3]["name"]].get("manual"), None)
    # ---- المكرر (اكمال نصاب: سطران بإملاء مختلف قليلاً) يُدمج ----
    dup = {"people": [
        {"name": "زينب منذر نعمه خضير", "gender": "f", "staff": "general", "place": {"name": "س", "kind": "مدرسة"}, "specialty": "انكليزي"},
        {"name": "ميناء شهيد كاظم عبد الساده", "gender": "f", "staff": "general", "place": {"name": "هاجر", "kind": "مدرسة"}},
        {"name": "زينب منذر نعمة خضير", "gender": "f", "staff": "general", "place": {"name": "السلام", "kind": "مركز"}, "position": "مدير"},
        {"name": "ميناء شهيد كاظم عبدالسادة", "gender": "f", "staff": "literacy", "place": {"name": "اسوان", "kind": "مركز"}, "specialty": "عربي"},
        {"name": "علي حسن", "gender": "m"}]}
    out, pairs = PE.dedupe_people(dup["people"])
    byn = {p["name"]: p for p in out}
    check("المكرر: بقي سطر واحد لكل شخص", len(out), 3)
    check("المكرر: صاحب المنصب أساسي", (byn["زينب منذر نعمة خضير"]["position"], byn["زينب منذر نعمة خضير"]["place"]["name"]), ("مدير", "السلام"))
    check("المكرر: الحقل الفارغ يُكمَّل من الآخر", byn["زينب منذر نعمة خضير"].get("specialty"), "انكليزي")
    check("المكرر: المركز قبل المدرسة", (byn["ميناء شهيد كاظم عبدالسادة"]["staff"], byn["ميناء شهيد كاظم عبدالسادة"]["place"]["name"]), ("literacy", "اسوان"))
    check("المكرر: الترتيب يبقى", [p["name"] for p in out], ["زينب منذر نعمة خضير", "ميناء شهيد كاظم عبدالسادة", "علي حسن"])
    m2, st2 = PE.merge_import(copy.deepcopy(dup), {"people": out, "deleted_people": []})
    check("المكرر: الاستيراد يدمجه أيضاً", (len(m2["people"]), st2["merged_dups"]), (3, 2))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"الموظفون والاستيراد: {total} فحص، المشاكل: {bad}")
sys.exit(1 if bad else 0)
