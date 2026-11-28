# -*- coding: utf-8 -*-
"""رصيد الإجازات (core/balance.py): الفئة (تعليمي/إداري)، الفترة (العام الدراسي 1/9–30/7 أو السنة الميلادية)،
المستعمل من archive.csv، وتنبيهات الحوار (تجاوز الرصيد ← تأكيد، «لا» ← سؤال المدة؛ العطلة الصيفية؛ سطر المعاينة).
مجلد مؤقت: لا يمس orders/."""
import csv, json, sys, tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import core.assistant as AS
import core.dialog as D
from core import balance as B
from core.assistant import Assistant
from core.constants import CANCEL
from core.parsers import Parsed

TMP = Path(tempfile.mkdtemp(prefix="leave_balance_test_"))
D.OUTPUT = AS.OUTPUT = TMP / "orders"
AS.OUTPUT.mkdir(parents=True)
ARC = AS.OUTPUT / "archive.csv"
FIXTURE = Path(__file__).with_name("fixture_data.json")

bad = total = 0
def check(what, got, expect):
    global bad, total
    total += 1
    if got != expect:
        bad += 1
        print(f"✘ {what}: {got!r} والمتوقع {expect!r}")


# ---------- الفئة ----------
T = lambda job, kind="", pos="": {"job_desc": job, "place": {"name": "x", "kind": kind}, "position": pos}
check("معلم", B.kind_of(T("[معلم/معلمة] [مكلف/مكلفة] في مدرسة (X)", "مدرسة")), B.TEACHING)
check("معلمة بمركز", B.kind_of(T("معلمة على ملاك قسم محو الامية", "مركز")), B.TEACHING)
check("مدير مدرسة", B.kind_of(T("[مدير/مديرة] مدرسة (X)", "مدرسة", "مدير")), B.TEACHING)
check("معاون", B.kind_of(T("[معاون/معاونة] مدرسة (X)", "مدرسة", "معاون")), B.TEACHING)
check("موظف بالقسم", B.kind_of(T("الموظفة في قسمنا", "قسم")), B.ADMIN)
check("موظف بالديوان", B.kind_of(T("موظف", "ديوان")), B.ADMIN)
check("مدير شعبة = إداري", B.kind_of(T("مدير شعبة الشؤون الادارية", "قسم")), B.ADMIN)
check("بلا بيانات", B.kind_of({}), B.ADMIN)
check("فئة الإجازة employee", B.kind_of(T("معلم", "مدرسة"), "employee"), B.ADMIN)
check("فئة الإجازة assigned", B.kind_of({}, "assigned"), B.TEACHING)

# ---------- الفترة ----------
check("1/9 بداية العام", B.period(B.TEACHING, date(2026, 9, 1))[:2], (date(2026, 9, 1), date(2027, 7, 30)))
check("30/7 داخل", B.period(B.TEACHING, date(2027, 7, 30))[3], True)
check("31/7 خارج", B.period(B.TEACHING, date(2027, 7, 31))[3], False)
check("آب خارج", B.period(B.TEACHING, date(2027, 8, 15))[3], False)
check("كانون الثاني = العام الذي بدأ", B.period(B.TEACHING, date(2027, 1, 10))[2], "العام الدراسي 2026-2027")
check("الإداري: السنة الميلادية", B.period(B.ADMIN, date(2026, 11, 28))[:3], (date(2026, 1, 1), date(2026, 12, 31), "سنة 2026"))

# ---------- المستعمل ----------
def write_arc(rows):
    with open(ARC, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["الوقت", "الفئة", "الاسم", "المدرسة", "الأيام", "البداية", "الملف"])
        for name, days, start, fn in rows:
            w.writerow(["2026-11-01 10:00", "teacher", name, "", days, start, fn])

NAME = "كرار إبراهيم حطاب"
write_arc([(NAME, 3, "2026-10-05", "a.docx"),
           ("كرار ابراهيم  حطاب", 2, "2026-11-02", "b.docx"),        # إملاء/مسافة مختلفة = نفس الشخص
           (NAME, 4, "2026-06-10", "c.docx"),                         # العام الدراسي السابق
           ("غيره", 5, "2026-10-05", "d.docx")])
s = B.summary(NAME, None, "teacher", on=date(2026, 11, 28), path=ARC)
check("المستعمل في العام الدراسي", (s["used"], s["quota"], s["left"]), (5, 7, 2))
check("السطر", B.line(s), "رصيد الإجازات (كادر تعليمي، العام الدراسي 2026-2027): استُعمل 5 من 7، المتبقي يومان.")
s = B.summary(NAME, None, "employee", on=date(2026, 11, 28), path=ARC)
check("الإداري يحسب السنة الميلادية (حزيران داخلها)", (s["used"], s["quota"], s["left"]), (9, 36, 27))
check("exclude", B.summary(NAME, None, "teacher", on=date(2026, 11, 28), path=ARC, exclude="a.docx")["used"], 2)
check("بلا أرشيف", B.summary(NAME, None, "teacher", path=TMP / "none.csv")["used"], 0)
check("تجاوز", B.line({**B.summary(NAME, None, "teacher", on=date(2026, 11, 28), path=ARC), "left": -3}).endswith("تجاوز الرصيد بـ ثلاثة أيام."), True)


# ---------- الحوار ----------
class Scripted(Assistant):
    def __init__(self, said):
        super().__init__(json.loads(FIXTURE.read_text(encoding="utf-8")))
        self.data_path = TMP / "data.json"
        self.script, self.lines, self.asked = said, [], []

    def say(self, t): self.asked.append(t)
    def emit_trace(self, t=""): self.lines.append(t)
    def listen(self, hint, silence=1.0): return self.script.pop(0)
    def typed(self, prompt): return self.listen(None)


def prefill(a, days=None):
    row = next(p for p in a.data["people"] if p["name"] == NAME)
    A = {"name": Parsed("ok", row, NAME), "category": Parsed("ok", "teacher", "معلم مدرسة"),
         "staff": Parsed("ok", "literacy", "ملاك محو الامية"), "place": Parsed("ok", {"name": "النور", "kind": "مدرسة"}, "النور")}
    if days: A["days"] = Parsed("ok", days, str(days))
    return A

# بداية بعد 3 أيام (داخل العام الدراسي الحالي مهما كان اليوم إلا في آب)
today = date.today()
if today.month not in (7, 8):
    write_arc([(NAME, 5, today.replace(day=1).isoformat(), "a.docx")])
    st = f"{today.day}/{today.month}/{today.year}"

    # 4 أيام والمتبقي يومان ← «هل تستمر؟» ← لا ← سؤال المدة ← 2 ← التاريخ ← المعاينة ← إلغاء
    a = Scripted([st, "لا", "2", st, "3"])
    r = a.run_one(prefill(a, days=4))
    check("الإلغاء من المعاينة", r, None)
    check("سُئل التأكيد", any("أكثر من الرصيد" in q and "يومان" in q for q in a.asked), True)
    check("أُعيد سؤال المدة", sum("كم يوماً" in q for q in a.asked), 1)
    check("سطر الرصيد قبل المدة", any(l.startswith("📊 رصيد الإجازات (كادر تعليمي") for l in a.lines), True)
    check("المعاينة: الرصيد بعدها لا شيء", any("الرصيد بعدها لا شيء من 7" in l for l in a.lines), True)

    # «نعم» يكمل بلا سؤال المدة، والمعاينة تذكر التجاوز
    a = Scripted([st, "نعم", "3"])
    a.run_one(prefill(a, days=4))
    check("نعم: لا يعاد سؤال المدة", sum("كم يوماً" in q for q in a.asked), 0)
    check("المعاينة: التجاوز", any("تتجاوز الرصيد بـ يومين" in l for l in a.lines), True)

    # ضمن الرصيد: بلا سؤال تأكيد
    a = Scripted([st, "3"])
    a.run_one(prefill(a, days=2))
    check("ضمن الرصيد: لا تأكيد", any("أكثر من الرصيد" in q for q in a.asked), False)

# العطلة الصيفية: تاريخ في آب ← تأكيد، «لا» ← يُسأل التاريخ من جديد
y = today.year if today.month < 8 else today.year + 1
write_arc([])
a = Scripted([f"10/8/{y}", "لا", f"10/8/{y}", "نعم", "3"])
a.run_one(prefill(a, days=1))
check("آب: سؤال العطلة الصيفية مرتين («لا» يعيد التاريخ)", sum("العطلة الصيفية" in q for q in a.asked), 2)
check("آب: كل الكلام استُهلك", a.script, [])

# ================= الإجازة المرضية (منفصلة عن الاعتيادية) =================
JL = AS.OUTPUT / "archive.jsonl"
def write_sick(rows, extra_leave=True):
    with open(JL, "w", encoding="utf-8") as f:
        for name, days, start, fn in rows:
            f.write(json.dumps({"time": "", "file": fn, "kind": "orders", "ids": ["sick_leave"], "answers": {
                "person": {"v": {"name": name}}, "leave_days": {"v": days}, "from_date": {"v": {"__date": start}}}},
                ensure_ascii=False) + "\n")
        if extra_leave:                 # إجازة اعتيادية/أمر آخر: لا يُحسب مرضية
            f.write(json.dumps({"file": "x.docx", "ids": ["leave"], "answers": {"name": {"v": {"name": NAME}}, "days": {"v": 5}}}, ensure_ascii=False) + "\n")

write_sick([(NAME, 60, "2025-01-10", "s1.docx"), (NAME, 100, "2023-03-01", "s2.docx"),
            (NAME, 30, "2020-01-01", "s3.docx"),              # أقدم من 5 سنوات
            ("غيره", 50, "2025-01-10", "s4.docx")])
write_arc([])
check("المرضية لا تدخل رصيد الاعتيادية", B.summary(NAME, None, "teacher", on=date(2026, 11, 28), path=ARC)["used"], 0)
check("قراءة المرضية فقط", [n for _, n, _ in B.sick_leaves_of(NAME, JL)], [30, 100, 60])
k = B.sick_assess(NAME, "2010-01-01", date(2026, 11, 28), 10, path=JL)
check("آخر 5 سنوات", k["prior5"], 160)
check("10 أيام: كلها براتب تام (160+10 ≤ 180)", (k["full"], k["half"], k["unpaid"]), (10, 0, 0))
k = B.sick_assess(NAME, "2010-01-01", date(2026, 11, 28), 30, path=JL)
check("30 يوماً: 20 تام و10 نصف (سقف الخمس سنوات)", (k["full"], k["half"], k["unpaid"]), (20, 10, 0))
check("السبب", k["reasons"], ["سقف الخمس سنوات (180 يوماً براتب تام)"])
check("الدفع بالكلام", B.sick_pay(k), "20 براتب تام و10 بنصف راتب")
check("بعد 5 سنوات تسقط القديمة", B.sick_assess(NAME, "2010-01-01", date(2031, 6, 1), 30, path=JL)["prior5"], 0)

# المرة الواحدة: إجازات متصلة 100 + 30 ← سقف 120
write_sick([(NAME, 100, "2026-01-01", "a1.docx")])
k = B.sick_assess(NAME, "2010-01-01", date(2026, 4, 11), 30, path=JL)          # 1/1 + 100 يوم = تنتهي 10/4
check("متصلة: السلسلة", k["chain"], 100)
check("متصلة: 20 تام و10 نصف", (k["full"], k["half"]), (20, 10))
check("غير متصلة: لا سلسلة", B.sick_assess(NAME, "2010-01-01", date(2026, 4, 20), 30, path=JL)["chain"], 0)

# تحت التجربة: 30 تام و45 نصف
write_sick([(NAME, 25, "2026-10-01", "p1.docx")])
k = B.sick_assess(NAME, "2026-06-01", date(2026, 11, 28), 60, path=JL)
check("تحت التجربة", (k["probation"], k["full"], k["half"], k["unpaid"]), (True, 5, 45, 10))
# الاستحقاق بسنوات الخدمة: سنة واحدة = 30
k = B.sick_assess(NAME, "2025-06-01", date(2026, 11, 28), 10, path=JL)
check("الاستحقاق بسنوات الخدمة", (k["years"], k["entitled"], k["full"], k["half"]), (1, 30, 5, 5))
check("بلا مباشرة أولى: لا استحقاق محسوب", B.sick_assess(NAME, None, date(2026, 11, 28), 10, path=JL)["full"], 10)
check("سطر العرض", B.sick_line(B.sick_assess(NAME, "2025-06-01", date(2026, 11, 28), path=JL)),
      "الإجازات المرضية (آخر 5 سنوات): استُعمل 25 من 180 يوماً براتب تام، وخدمته سنة واحدة (الاستحقاق 30 يوماً).")

# الحوار: أمر إجازة مرضية يتجاوز الاستحقاق ← «هل تستمر؟»؛ لا ← سؤال المدة؛ والمعاينة تذكر الراتب
def sick_prefill(a, days):
    row = dict(next(p for p in a.data["people"] if p["name"] == NAME), first_start="2025-06-01")
    return {"person": Parsed("ok", row, NAME), "job_desc": Parsed("ok", "معلم", "معلم"),
            "letter_ref": Parsed("ok", "123 في 1/11/2026", "123"), "staff": Parsed("ok", "literacy", "ملاك"),
            "hospital": Parsed("ok", "مستشفى الحكيم", "مستشفى الحكيم"), "leave_days": Parsed("ok", days, str(days)),
            "work_place": Parsed("ok", None, "تخطي"), "signer": Parsed("ok", None, "الافتراضي")}
write_sick([(NAME, 25, (today.replace(day=1) if today.day > 1 else today).isoformat(), "p1.docx")])
st = f"{today.day}/{today.month}/{today.year}"
a = Scripted([st, "لا", "3", st, "3"])
r = a.run_orders(["sick_leave"], sick_prefill(a, 20))
check("مرضية: الإلغاء من المعاينة", r, None)
check("مرضية: سُئل التأكيد (تجاوز الاستحقاق)", any("بهذه الإجازة (20 يوماً)" in q and "بنصف راتب" in q for q in a.asked), True)
check("مرضية: أُعيد سؤال المدة", sum(q.startswith("كم يوماً مدة الإجازة") for q in a.asked), 1)
check("مرضية: سطر الرصيد قبل المدة", any(l.startswith("📊 الإجازات المرضية (آخر 5 سنوات)") for l in a.lines), True)
check("مرضية: المعاينة كلها براتب تام", any("الإجازة المرضية: كلها براتب تام" in l for l in a.lines), True)
check("مرضية: كل الكلام استُهلك", a.script, [])


print(f"\nرصيد الإجازات: {total} فحص، {bad} مشاكل")
sys.exit(1 if bad else 0)
