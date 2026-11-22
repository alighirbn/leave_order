# -*- coding: utf-8 -*-
"""اختبار المحلّلات بجمل ثابتة (بدون حوار وبدون ملفات): التاريخ، المدة، الأرقام، أرقام الاختيار،
أوامر التحكم، الفئة، الجنس، جهة الملاك، مطابقة الأسماء، والموجّه.
عند إضافة قاعدة فهم جديدة أو تصليح خطأ: أضف هنا الجملة التي كشفته."""
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.parsers import (norm, parse_command, loose_command, words_to_int, parse_days, parse_date,
                          parse_category, parse_gender, parse_choice, NameIndex)
from core.choices import nums, pick_num, menu_parser
from core.dialog import parse_staff, guess_staff
from core.router import route

total = bad = 0


def check(group, text, got, expect):
    global total, bad
    total += 1
    if got != expect:
        bad += 1
        print(f"✘ [{group}] «{text}» ← {got!r} والمتوقع {expect!r}")


def val(p):
    """قيمة Parsed المقبول، أو اسم الحالة إن لم يُقبل (retry/confirm/choose)."""
    return p.value if p.status == "ok" else p.status


# ---------------- norm ----------------
for t, e in [("إجازة", "اجازه"), ("أحمد", "احمد"), ("آمنة", "امنه"), ("مصطفى", "مصطفي"),
             ("٢٣/١٠/٢٠٢٦", "23/10/2026"), ("غداً", "غدا"), ("مـــحـــو", "محو"), ("  نعم ، ", "نعم")]:
    check("norm", t, norm(t), e)

# ---------------- التاريخ ----------------
T = date(2026, 11, 18)          # الأربعاء
for t, e in [
    ("اليوم", date(2026, 11, 18)), ("غداً", date(2026, 11, 19)), ("باجر", date(2026, 11, 19)),
    ("بعد غد", date(2026, 11, 20)), ("بعد باجر", date(2026, 11, 20)),
    ("أمس", date(2026, 11, 17)), ("البارحة", date(2026, 11, 17)), ("يوم أمس", date(2026, 11, 17)),
    ("قبل البارحة", date(2026, 11, 16)), ("قبل أمس", date(2026, 11, 16)), ("أول أمس", date(2026, 11, 16)),
    ("أمس الأول", date(2026, 11, 16)), ("بعد غداً", date(2026, 11, 20)), ("البارحة.", date(2026, 11, 17)),
    ("20/10/2026", date(2026, 10, 20)), ("٢٠/١٠/٢٠٢٦", date(2026, 10, 20)), ("20/10/26", date(2026, 10, 20)),
    ("20-10-2026", date(2026, 10, 20)), ("5/1", date(2027, 1, 5)),
    ("ثلاثة وعشرين أيلول", date(2026, 9, 23)), ("15 تشرين الاول 2025", date(2025, 10, 15)),
    ("واحد كانون الثاني", date(2027, 1, 1)), ("31 كانون الثاني", date(2027, 1, 31)),
    ("5 حزيران", date(2026, 6, 5)), ("10 اب", date(2026, 8, 10)),
    ("أول الشهر", date(2026, 11, 1)), ("آخر الشهر", date(2026, 11, 30)), ("عشرين الشهر", date(2026, 11, 20)),
    ("31 نيسان", "retry"), ("29 شباط", "retry"), ("40/10/2026", "retry"), ("كلام", "retry"), ("", "retry"),
]:
    check("التاريخ", t, val(parse_date(t, T)), e)
# شباط في السنة الكبيسة القادمة (2028): تُختار السنة قبل التحقق من اليوم
T2 = date(2027, 11, 18)
check("التاريخ", "29 شباط (2027-11)", val(parse_date("29 شباط", T2)), date(2028, 2, 29))
check("التاريخ", "آخر شباط (2027-11)", val(parse_date("آخر شباط", T2)), date(2028, 2, 29))
check("التاريخ", "عرض اليوم", parse_date("اليوم", T).display, "الاربعاء 18/11/2026")

# ---------------- الأعداد بالكلام ----------------
for t, e in [("خمسة", 5), ("ثمانية عشر", 18), ("احد عشر", 11), ("اثنا عشر", 12), ("خمسة وعشرين", 25),
             ("واحد وثلاثين", 31), ("مئة", 100), ("مئتين وخمسين", 250), ("٢٣", 23), ("خمسة كتب", None)]:
    check("words_to_int", t, words_to_int(t), e)

# ---------------- المدة ----------------
for t, e in [("يوم", 1), ("يوم واحد", 1), ("يومين", 2), ("ثلاثة أيام", 3), ("لمدة خمسة ايام", 5),
             ("10", 10), ("خمسة عشر يوما", 15), ("تسعين", 90), ("صفر", "retry"), ("100", "retry"), ("كثير", "retry")]:
    check("المدة", t, val(parse_days(t)), e)

# ---------------- أرقام الاختيار (nums) ----------------
for t, e in [("1", [1]), ("١", [1]), ("واحد", [1]), ("الثاني", [2]), ("رقم 3", [3]), ("الخيار الخامس", [5]),
             ("ستة عشر", [16]), ("عشرين", [20]), ("خمسة وعشرين", [25]), ("اثنين وثلاثين", [32]),
             ("الخامس والعشرين", [25]), ("ثلاثة و ستين", [63]),
             # الدمج: أرقام منفصلة
             ("7+6", [7, 6]), ("7 و 6", [7, 6]), ("سبعة وستة", [7, 6]), ("عشرة وعشرين", [10, 20]), ("5 وعشرين", [5, 20]),
             ("صفر", [0]), ("0", [0]), ("تخطي", None), ("مدرسة النور", None), ("", None)]:
    check("nums", t, nums(t), e)
for t, n, e in [("3", 5, 3), ("6", 5, None), ("0", 5, None), ("1+2", 5, None), ("الثاني", 2, 2)]:
    check("pick_num", f"{t} من {n}", pick_num(t, n), e)

mp = menu_parser([("ذكر", False), ("أنثى", True)], parse_gender)
for t, e in [("1", False), ("2", True), ("أنثى", True), ("3", "retry")]:
    check("menu_parser", t, val(mp(t)), e)
mp = menu_parser([("أ", "a")], skip=True)
check("menu_parser", "0 (تخطي)", (mp("0").status, mp("0").value), ("ok", None))

for t, n, e in [("الثاني", 3, 1), ("ثالث", 3, 2), ("1", 3, 0), ("4", 3, None), ("خمسة", 9, 4)]:
    check("parse_choice", t, parse_choice(t, n), e)

# ---------------- أوامر التحكم ----------------
ALL = ["yes", "no", "repeat", "back", "skip", "approve", "cancel"]
for t, e in [("نعم", "yes"), ("اي", "yes"), ("صحيح", "yes"), ("لا", "no"), ("كلا", "no"), ("رجوع", "back"),
             ("ارجع", "back"), ("الغاء", "cancel"), ("إلغاء", "cancel"), ("اعتماد", "approve"), ("تخطي", "skip"),
             ("كرر", "repeat"), ("اعاد", "repeat"), ("الغا", "cancel"),
             ("لؤي", None), ("علي", None), ("احمد محمد علي", None), ("", None)]:
    check("parse_command", t, parse_command(t, ALL), e)
# أسماء مفردة تشبه الأوامر: لا تُعتبر أوامر في الأسئلة العادية (المسموح فيها رجوع/إلغاء/إعادة)
for t in ["الاء", "الغزي", "سعيد", "عايد", "عبيد", "عويد", "كرار", "نعيم", "رجاء", "رجب", "الغالي"]:
    check("parse_command", t, parse_command(t, ["back", "cancel", "repeat"]), None)
check("parse_command", "نعم (غير مسموح)", parse_command("نعم", ["back", "cancel"]), None)
for t, e in [("اعتماد للحفظ", "approve"), ("لا ارجع", "back"), ("خليه الغاء", "cancel"), ("محمد جاسم", None)]:
    check("loose_command", t, loose_command(t, ["approve", "back", "cancel"]), e)

# ---------------- الفئة والجنس وجهة الملاك ----------------
for t, e in [("معلم", "teacher"), ("معلمة مدرسة", "teacher"), ("مدرس", "teacher"), ("معلم مكلف", "assigned"),
             ("مدير مدرسة", "principal"), ("مديرة", "principal"), ("موظف في المديرية", "employee"),
             ("موظفة", "employee"), ("المدرس", "teacher"), ("مديره", "principal"), ("معلمه مكلفه", "assigned"),
             ("معلن", "teacher"), ("طالب", "retry")]:
    check("الفئة", t, val(parse_category(t)), e)
for t, e in [("ذكر", False), ("رجل", False), ("أنثى", True), ("انثى", True), ("امرأة", True), ("بنت", True),
             ("سيارة", "retry")]:
    check("الجنس", t, val(parse_gender(t)), e)
for t, e in [("عقد", "contract"), ("موظف عقود", "contract"), ("ملاك المديرية العامة", "general"),
             ("الموارد البشرية", "general"), ("ملاك قسم محو الامية", "literacy"), ("محو الأمية", "literacy"),
             ("ما ادري", "retry")]:
    check("جهة الملاك", t, val(parse_staff(t)), e)
for t, e in [("معلمة بعقد مكلفة في مدرسة (النور)", "contract"),
             ("موظف على ملاك مديريتنا ومكلف في قسمنا", "general"),
             ("معلم على ملاك قسم محو الامية", "literacy"), ("معلم", None), ("", None)]:
    check("guess_staff", t, guess_staff(t), e)

# ---------------- نعم/لا بجملة (سؤال الطباعة وكل التأكيدات) ----------------
from core.parsers import parse_yes_no
from core.assistant import PRINT_YES
for t, e in [("نعم", "yes"), ("اي", "yes"), ("إي", "yes"), ("تمام", "yes"), ("توكل", "yes"), ("توكل على الله", "yes"),
             ("على الله", "yes"), ("اوكي", "yes"), ("يلا", "yes"), ("طبعاً", "yes"), ("ماكو مشكلة", "yes"), ("لا مانع", "yes"),
             ("اي اكيد", "yes"), ("لا", "no"), ("لا هسه لا", "no"), ("كلا", "no"), ("مو هسه", "no"),
             ("بعدين", "no"), ("ما اريد", "no"), ("وين", None), ("علي حسين جاسم", None), ("", None)]:
    check("نعم/لا", t, parse_yes_no(t), e)
for t, e in [("اطبع", "yes"), ("اطبعه", "yes"), ("اي اطبعها", "yes"), ("طباعة", "yes"), ("لا تطبع", "no"), ("لا تطبعه", "no")]:
    check("نعم/لا للطباعة", t, parse_yes_no(t, PRINT_YES), e)
check("نعم/لا", "«اطبع» خاصة بسؤال الطباعة", parse_yes_no("اطبع"), None)

# ---------------- مطابقة الأسماء ----------------
idx = NameIndex([{"name": "أحمد محمد علي", "gender": "m"}, {"name": "أحمد محمد عباس", "gender": "m"},
                 {"name": "زينب حسن كاظم", "gender": "f"}, {"name": "علي حسين جاسم", "gender": "m"}])
r = idx.match("احمد محمد علي")                       # مطابقة حرفية (بعد norm) ← قبول بصمت
check("الأسماء", "احمد محمد علي", (r.status, r.display), ("ok", "أحمد محمد علي"))
r = idx.match("زينب حسن كاضم")                       # تشابه واحد ← تأكيد مع خيار إدخال جديد
check("الأسماء", "زينب حسن كاضم", (r.status, r.display, r.fallback is not None), ("confirm", "زينب حسن كاظم", True))
r = idx.match("احمد محمد")                           # اسمان متقاربان ← قائمة
check("الأسماء", "احمد محمد", (r.status, len(r.candidates) >= 2), ("choose", True))
r = idx.match("مصطفى كريم ناصر")                     # غير موجود ← اقتراح إدخال جديد
check("الأسماء", "مصطفى كريم ناصر", (r.status, r.value["name"], r.value["gender"]), ("confirm", "مصطفى كريم ناصر", ""))
check("الأسماء", "(فارغ)", idx.match("  ").status, "retry")

# ---------------- الموجّه ----------------
for t, e in [("اجازة اعتيادية", ("leave", None)), ("اجازة", ("leave", None)),
             ("اجازة مرضية", ("orders", ["sick_leave"])), ("تكليف", ("orders", ["assign"])),
             ("تكليف ونقل", ("orders", ["assign", "transfer"])), ("اكمال نصاب", ("orders", ["complete_quota"])),
             ("انفكاك ومباشرة", ("orders", ["release_start"])), ("مباشرة بعد قطع الاجازة", ("orders", ["start"])),
             ("قطع اجازة امومة", ("orders", ["cut_leave"])), ("كلام فارغ", "retry")]:
    check("الموجّه", t, val(route(t)), e)

print(f"{total} حالة، المشاكل: {bad}")
sys.exit(1 if bad else 0)
