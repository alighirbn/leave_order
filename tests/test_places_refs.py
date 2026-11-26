# -*- coding: utf-8 -*-
"""صفحتا «الأماكن» و«المراجع والموقّعون» على نسخ مؤقتة (لا تمس data.json ولا settings.json):
إضافة/تعديل/حذف مكان مع الموظفين المربوطين، ثبات الأرقام، والاستيراد لا يرجع المحذوف ولا الاسم القديم؛
وحفظ المراجع مع التحقق وتحديث الإعدادات المحمّلة في الذاكرة."""
import copy, json, shutil, sys, tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import places as PL, refs as RF, people as PE
import core.admin_orders as O
from core.data import load_data, save_data, place_rows

bad = total = 0
def check(what, got, expect):
    global bad, total
    total += 1
    if got != expect:
        bad += 1
        print(f"✘ {what}: {got!r} والمتوقع {expect!r}")

tmp = Path(tempfile.mkdtemp(prefix="leave_order_places_"))
saved_settings = copy.deepcopy(O.SETTINGS)
try:
    # ---------------- الأماكن ----------------
    path = tmp / "data.json"
    fixture = json.loads((ROOT / "tests" / "fixture_data.json").read_text(encoding="utf-8"))
    d = copy.deepcopy(fixture)
    d["people"].append({"name": "منى علي حسن", "gender": "f", "job_desc": "[معلم/معلمة] مدرسة (السمو للتعليم المسرع)",
                        "place": {"name": "السمو للتعليم المسرع", "kind": "مدرسة"}})
    save_data(d, path)
    names = lambda: [r["name"] for r in place_rows(load_data(path))]
    before = names()
    lst = PL.list_places(path)
    check("القائمة مرقّمة مع عدد الموظفين", (lst[1]["n"], lst[1]["name"], lst[1]["people"]), (2, "السمو للتعليم المسرع", 1))

    ok, msg, _ = PL.save_place("", "مدرسة النور للتعليم المسرع", "مدرسة", path)
    check("إضافة: في الآخر وبلا بادئة", (ok, names()[-1]), (True, "النور للتعليم المسرع"))
    check("إضافة مكرر مرفوضة", PL.save_place("", "النور للتعليم المسرع", "مدرسة", path)[0], False)
    check("نوع غير صالح مرفوض", PL.save_place("", "س", "مستشفى", path)[0], False)

    ok, msg, moved = PL.save_place("السمو للتعليم المسرع", "السمو الجديد", "مركز", path)
    now = names()
    check("تعديل: نجح وتحدّث موظف واحد", (ok, moved), (True, 1))
    check("تعديل: الرقم نفسه", now.index("السمو الجديد"), before.index("السمو للتعليم المسرع"))
    dd = load_data(path)
    mona = next(p for p in dd["people"] if p["name"] == "منى علي حسن")
    check("تعديل: مكان الموظف", mona["place"], {"name": "السمو الجديد", "kind": "مركز"})
    check("تعديل: وصف الموظف", mona["job_desc"], "[معلم/معلمة] مركز (السمو الجديد)")
    check("تعديل: صار في المراكز", ("السمو الجديد" in dd["centers"], "السمو للتعليم المسرع" in dd["schools"]), (True, False))
    check("تعديل: مسجّل يدوياً", set(mona["manual"]) >= {"place", "job_desc"}, True)

    ok, msg = PL.delete_place("السمو الجديد", path)
    dd = load_data(path)
    mona = next(p for p in dd["people"] if p["name"] == "منى علي حسن")
    check("حذف: اختفى وصار الموظف بلا مكان", (ok, "السمو الجديد" in names(), mona["place"]), (True, False, {}))
    check("حذف: غير الموجود", PL.delete_place("لا يوجد", path)[0], False)

    PL.save_place("الحيرة لمحو الامية", "الحيرة", "مركز", path)
    merged, _ = PE.merge_import(copy.deepcopy(fixture), load_data(path))       # «ملف المحافظة» فيه الأسماء القديمة
    mnames = [r["name"] for r in place_rows(merged)]
    check("الاستيراد: المحذوف/القديم لا يرجع", ("السمو للتعليم المسرع" in mnames, "السمو الجديد" in mnames,
                                               "الحيرة لمحو الامية" in mnames, "الحيرة" in mnames), (False, False, False, True))
    check("الاستيراد: الترتيب محفوظ", mnames.index("الحيرة"), names().index("الحيرة"))

    # ---------------- المراجع والموقّعون ----------------
    sf = tmp / "settings.json"
    shutil.copy(ROOT / "settings.json", sf)
    RF.SETTINGS_FILE, RF.BACKUPS = sf, tmp / "backups"
    secs = {s["key"]: s for s in RF.get_all()}
    check("المراجع: الأقسام الأربعة", sorted(secs), sorted(RF.SECTIONS))
    check("المراجع: تاريخ غير صالح مرفوض", RF.save_section("dept_heads", [{"from": "", "value": "س"}])[0], False)
    check("المراجع: قيمة فارغة مرفوضة", RF.save_section("dept_heads", [{"from": "2026-01-01", "value": ""}])[0], False)
    check("المراجع: قائمة فارغة مرفوضة", RF.save_section("dept_heads", [])[0], False)
    check("المراجع: تاريخ مكرر مرفوض", RF.save_section("dept_heads", [{"from": "2026-01-01", "value": "أ"},
                                                                         {"from": "2026-01-01", "value": "ب"}])[0], False)
    items = secs["dept_heads"]["items"] + [{"from": "2026-11-01", "value": "مدير جديد للاختبار"}]
    ok, msg = RF.save_section("dept_heads", items)
    saved = json.loads(sf.read_text(encoding="utf-8"))["dept_heads"]
    check("المراجع: حُفظ بالملف", (ok, saved[-1]), (True, {"from": "2026-11-01", "name": "مدير جديد للاختبار"}))
    check("المراجع: يُطبَّق فوراً على الأوامر", O.ref_by_date("dept_heads", date(2026, 11, 22)), "مدير جديد للاختبار")
    check("المراجع: الكتب القديمة تبقى بالقديم", O.ref_by_date("dept_heads", date(2026, 1, 1)), secs["dept_heads"]["items"][0]["value"])
    check("المراجع: نسخة احتياطية", len(list((tmp / "backups").glob("settings_*.json"))) >= 1, True)

    # ---------------- الجهات (التأييد) ----------------
    from core import parties as PA
    pl = lambda: [x["name"] for x in PA.list_parties(path)]
    check("الجهات: فارغة", pl(), [])
    check("الجهات: إضافة بدون «إلى/»", (PA.save_party("", "إلى/ نقابة المعلمين", path)[0], pl()), (True, ["نقابة المعلمين"]))
    PA.save_party("", "هيئة التقاعد الوطنية", path)
    check("الجهات: الجديدة في الأول", pl(), ["هيئة التقاعد الوطنية", "نقابة المعلمين"])
    check("الجهات: التكرار بإملاء آخر يُرفض", PA.save_party("", "هيئه  التقاعد الوطنيه", path)[0], False)
    check("الجهات: التعديل بمكانها", (PA.save_party("نقابة المعلمين", "نقابة المعلمين/ فرع النجف الاشرف", path)[0], pl()),
          (True, ["هيئة التقاعد الوطنية", "نقابة المعلمين/ فرع النجف الاشرف"]))
    check("الجهات: حذف", (PA.delete_party("هيئة التقاعد الوطنية", path)[0], pl()), (True, ["نقابة المعلمين/ فرع النجف الاشرف"]))
    check("الجهات: حذف غير الموجود", PA.delete_party("لا شيء", path)[0], False)
    pu = lambda: [x["name"] for x in PA.list_parties(path, key="purposes")]
    check("الأغراض: إضافة بدون «لغرض»", (PA.save_party("", "لغرض احتساب شهادة (البكالوريوس)", path, key="purposes")[0], pu()),
          (True, ["احتساب شهادة (البكالوريوس)"]))
    check("الأغراض: التكرار بلا أقواس وبالهاء يُرفض", PA.save_party("", "احتساب شهاده البكالوريوس", path, key="purposes")[0], False)
    check("الأغراض: منفصلة عن الجهات", pl(), ["نقابة المعلمين/ فرع النجف الاشرف"])

    # ---------------- المدارس الأصلية: مربوطة بالموظفين ----------------
    from core.data import update_data
    HS = "home_schools"
    with update_data(path) as d:              # موظفان مسجّل لهما «قباء» بلا أن تكون بالقائمة (من صفحة الموظفين قديماً)
        ppl = d["people"][:2]
        for p in ppl: p["home_school"] = "قباء"
        d["_changed"] = True
    names = [p["name"] for p in ppl]
    hs = lambda: {x["name"]: x["count"] for x in PA.list_parties(path, key=HS)}
    check("المدارس الأصلية: ما سُجّل للموظفين يظهر بعدده", hs(), {"قباء": 2})
    check("المدارس الأصلية: إضافة بلا «مدرسة» والأقواس", (PA.save_party("", "مدرسة (الامجاد الابتدائية)", path, key=HS)[0], hs()),
          (True, {"الامجاد الابتدائية": 0, "قباء": 2}))
    check("المدارس الأصلية: التكرار بإملاء آخر يُرفض", PA.save_party("", "مدرسه الامجاد الابتدائيه", path, key=HS)[0], False)
    ok, msg = PA.save_party("قباء", "قباء الابتدائية", path, key=HS)
    homes = lambda: [p.get("home_school") for p in load_data(path)["people"] if p["name"] in names]
    check("المدارس الأصلية: التعديل ينتقل للموظفين", (ok, "2 من الموظفين" in msg, homes()), (True, True, ["قباء الابتدائية"] * 2))
    check("المدارس الأصلية: مسجّل يدوياً (يبقى بعد الاستيراد)",
          all("home_school" in p.get("manual", []) for p in load_data(path)["people"] if p["name"] in names), True)
    ok, msg = PA.delete_party("قباء الابتدائية", path, key=HS)
    check("المدارس الأصلية: الحذف يزيلها عن الموظفين", (ok, homes(), hs()), (True, [None, None], {"الامجاد الابتدائية": 0}))
    old = load_data(path)
    merged, _ = PE.merge_import({"people": [], "schools": [], "centers": []}, old)
    check("الجهات: الاستيراد يبقيها", (merged.get("parties"), merged.get("purposes"), merged.get(HS)),
          (["نقابة المعلمين/ فرع النجف الاشرف"], ["احتساب شهادة (البكالوريوس)"], ["الامجاد الابتدائية"]))
finally:
    O.SETTINGS.clear(); O.SETTINGS.update(saved_settings)          # لا نترك إعدادات الاختبار في الذاكرة
    import core.leave as L
    L.SETTINGS.clear(); L.SETTINGS.update(saved_settings)
    shutil.rmtree(tmp, ignore_errors=True)

print(f"الأماكن والمراجع: {total} فحص، المشاكل: {bad}")
sys.exit(1 if bad else 0)
