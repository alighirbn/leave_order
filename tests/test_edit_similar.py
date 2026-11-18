# -*- coding: utf-8 -*-
"""«تعديل حقل» من المعاينة و«أمر مشابه» من الأرشيف (archive.jsonl)، بحوار مكتوب على بيانات ثابتة.
يكتب في مجلد مؤقت فلا يمس orders/ ولا data.json."""
import json, sys, tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import core.assistant as AS
import core.dialog as D
from core.assistant import Assistant
from core.dialog import read_answers, preview_pick, EDIT
from core.constants import BACK, CANCEL
from core.parsers import Parsed

TMP = Path(tempfile.mkdtemp(prefix="leave_order_edit_"))
D.OUTPUT = AS.OUTPUT = TMP / "orders"
FIXTURE = Path(__file__).with_name("fixture_data.json")

bad = total = 0
def check(what, got, expect):
    global bad, total
    total += 1
    if got != expect:
        bad += 1
        print(f"✘ {what}: {got!r} والمتوقع {expect!r}")


class Scripted(Assistant):
    """كل عنصر في script نص يُقال، أو دالة تأخذ أسطر العرض الأخيرة وترجع النص (لاختيار رقم حقل بالاسم)."""
    def __init__(self, said):
        super().__init__(json.loads(FIXTURE.read_text(encoding="utf-8")))
        self.data_path = TMP / "data.json"
        self.script, self.lines = said, []

    def say(self, t): pass
    def emit_trace(self, t=""): self.lines.append(t)

    def listen(self, hint, silence=1.0):
        s = self.script.pop(0)
        if callable(s): s = s(self.lines)
        self.lines = []
        return s

    def typed(self, prompt): return self.listen(None)


def pick(label):
    """يرجع رقم السطر «N) label: …» من قائمة تعديل الحقول."""
    def f(lines):
        for ln in lines:
            ln = ln.strip()
            if ") " in ln and ln.split(") ", 1)[1].startswith(label + ":"):
                return ln.split(")")[0].strip()
        raise AssertionError(f"لا يوجد حقل «{label}» في: {lines}")
    return f


def last_record():
    recs = read_answers(D.OUTPUT)
    return max(recs.values(), key=lambda r: r["file"]) if recs else None


# ---- قراءة جواب المعاينة ----
for t, e in [("1", "approve"), ("اعتماد", "approve"), ("2", BACK), ("رجوع للتعديل", BACK), ("3", CANCEL),
             ("الغاء", CANCEL), ("4", EDIT), ("تعديل حقل", EDIT), ("عدل", EDIT), ("كلام", None)]:
    check(f"preview_pick «{t}»", preview_pick(t), e)

# ---- 1) أمر: تعديل عدد الأيام من المعاينة ----
# اكمال نصاب: الاسم (جديد)، تأكيد، الجنس، الوصف، الاختصاص، المكان، الأيام، أي الأيام، التوقيع ← معاينة
a = Scripted(["5", "عبد الله غافل محمد", "1", "1", "معلم", "التربية الاسلامية", "7", "ثلاثة", "0", "0",
              "4", pick("عدد الأيام"), "اثنين", "1"])
kind, ids = a.choose_type()
p1 = a.run_orders(ids)
check("أمر: الملف محفوظ", bool(p1 and p1.exists()), True)
check("أمر: كل الكلام مستهلك", a.script, [])
rec = last_record()
check("أمر: الإجابات محفوظة", rec and rec["file"], p1.name if p1 else None)
check("أمر: الأيام بعد التعديل", rec and rec["answers"]["days"]["v"], 2)

# ---- 2) أمر مشابه: نفس الإجابات ← المعاينة مباشرة ← اعتماد ----
b = Scripted(["1"])
k2, ids2, pre = b.prefill_from(rec)
check("مشابه: النوع", (k2, ids2), ("orders", ids))
p2 = b.run_orders(ids2, pre)
rec2 = last_record()
check("مشابه: ملف جديد", bool(p2 and p2.exists() and p2 != p1), True)
check("مشابه: نفس الإجابات", {k: v["v"] for k, v in rec2["answers"].items()},
      {k: v["v"] for k, v in rec["answers"].items()})

# ---- 3) أمر مشابه مع تغيير الاسم: الحقول التابعة للشخص تُسأل من جديد ----
c = Scripted(["4", pick("الاسم"), "زيد محمد عدنان", "معلم في مركز", "الرياضيات", "1"])
_, _, pre = c.prefill_from(rec)
p3 = c.run_orders(ids, pre)
rec3 = last_record()
check("تغيير الاسم: كل الكلام مستهلك", c.script, [])
check("تغيير الاسم: الشخص الجديد", rec3["answers"]["person"]["v"]["name"], "زيد محمد عدنان")
check("تغيير الاسم: الوصف سُئل من جديد", rec3["answers"]["job_desc"]["v"], "معلم في مركز")
check("تغيير الاسم: باقي الإجابات كما هي", rec3["answers"]["days"]["v"], 2)

# ---- 4) رجوع أثناء تعديل حقل ← المعاينة بدون تغيير ----
d = Scripted(["4", pick("عدد الأيام"), "رجوع", "1"])
_, _, pre = d.prefill_from(rec)
d.run_orders(ids, pre)
check("رجوع أثناء التعديل: القيمة كما هي", last_record()["answers"]["days"]["v"], 2)
check("رجوع أثناء التعديل: كل الكلام مستهلك", d.script, [])

# ---- 5) إجازة اعتيادية: تعديل المدة من المعاينة، ثم أمر مشابه ----
e = Scripted(["4", pick("عدد الأيام"), "خمسة", "1"])
row = e.people.match("زينب عبد الحسين ابراهيم").value
school = json.loads(FIXTURE.read_text(encoding="utf-8"))["schools"][0]
A = {"name": Parsed("ok", row, row["name"]), "category": Parsed("ok", "teacher", "معلمة مدرسة"),
     "staff": Parsed("ok", "literacy", "ملاك قسم محو الامية"), "place": Parsed("ok", {"name": school, "gender": ""}, school),
     "days": Parsed("ok", 3, "3"), "start": Parsed("ok", date(2026, 11, 22), "الاحد 22/11/2026")}
p5 = e.run_one(A)
rec5 = last_record()
check("إجازة: كل الكلام مستهلك", e.script, [])
check("إجازة: المدة بعد التعديل", (rec5["kind"], rec5["answers"]["days"]["v"]), ("leave", 5))
check("إجازة: التاريخ محفوظ ومقروء", rec5["answers"]["start"]["v"], {"__date": "2026-11-22"})
f = Scripted(["1"])
k6, _, pre = f.prefill_from(rec5)
p6 = f.run_one(pre)
check("إجازة مشابهة: النوع والتاريخ", (k6, last_record()["answers"]["start"]["v"]), ("leave", {"__date": "2026-11-22"}))

print(f"تعديل حقل وأمر مشابه: {total} فحص، المشاكل: {bad}")
sys.exit(1 if bad else 0)
