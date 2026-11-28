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
    """آخر سطر كُتب في archive.jsonl (الترتيب بالاسم يخطئ إذا حُفظ أمران في نفس الثانية)."""
    p = D.OUTPUT / D.ANSWERS_LOG
    lines = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
    return json.loads(lines[-1]) if lines else None


# ---- قراءة جواب المعاينة ----
for t, e in [("1", "approve"), ("اعتماد", "approve"), ("2", BACK), ("رجوع للتعديل", BACK), ("3", CANCEL),
             ("الغاء", CANCEL), ("4", EDIT), ("تعديل حقل", EDIT), ("عدل", EDIT), ("كلام", None)]:
    check(f"preview_pick «{t}»", preview_pick(t), e)

# ---- 1) أمر: تعديل عدد الأيام من المعاينة ----
# اكمال نصاب: الاسم (جديد)، تأكيد، الجنس، الوصف، الاختصاص، المكان، الأيام، أي الأيام ← معاينة (التوقيع الافتراضي بلا سؤال)
a = Scripted(["10", "عبد الله غافل محمد", "1", "1", "معلم", "2", "التربية الاسلامية", "7", "ثلاثة", "0",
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

saved = json.loads((TMP / "data.json").read_text(encoding="utf-8"))
zr = next(x for x in saved["people"] if x["name"] == "زينب عبد الحسين ابراهيم")
check("إجازة: مدرستها صارت مكانها المحفوظ", (zr.get("place") or {}).get("name"), school)

# ---- 6) التوقيع الافتراضي بلا سؤال: «رجوع» من المعاينة يتخطاه إلى السؤال الذي قبله ----
g = Scripted(["2", "0", "1"])                 # رجوع ← «أي الأيام؟» (تخطي) ← المعاينة ← اعتماد
_, _, pre = g.prefill_from(rec)
pre.pop("signer", None)
g.run_orders(ids, pre)
check("رجوع يتخطى التوقيع التلقائي: كل الكلام مستهلك", g.script, [])

# ---- 7) تغيير التوقيع من «تعديل حقل» يسأله فعلاً ----
h = Scripted(["4", pick("الموقّع"), "2", "1"])
_, _, pre = h.prefill_from(rec)
h.run_orders(ids, pre)
check("تعديل التوقيع: كل الكلام مستهلك", h.script, [])
check("تعديل التوقيع: المدير العام", last_record()["answers"]["signer"]["v"], "dg")

# ---- 8) جهة الملاك المحفوظة تُعتمد بلا سؤال، وفي «تعديل حقل» تُسأل ----
s = Scripted([])
P_ = {"name": "س", "gender": "m", "staff": "general"}
r = s._staff({"person": Parsed("ok", P_, "س")})
check("الملاك المحفوظ تلقائي", (r.value, r.auto), ("general", True))
s = Scripted(["2", "3"])                       # لا (ليس المديرية) ← 3 عقد
s._editing = True
r = s._staff({"person": Parsed("ok", P_, "س")})
check("الملاك في التعديل يُسأل", (r.value, r.auto, s.script), ("contract", False, []))

# ---- 9) تغيير الاسم يمسح «من مكان» المقترح من الشخص السابق ----
t = Scripted([])
rows = t.place_rows
old = {"name": "كرار إبراهيم حطاب", "gender": "m", "job_desc": "معلم", "staff": "", "specialty": "",
       "place": {"name": rows[0]["name"], "kind": rows[0]["kind"]}, "position": ""}
pl = lambda r_: Parsed("ok", {"name": r_["name"], "kind": r_["kind"]}, r_["name"])
A = {"person": Parsed("ok", old, old["name"]), "job_desc": Parsed("ok", "معلم", "معلم"),
     "from_place": pl(rows[0]), "to_place": pl(rows[1]),
     "days": Parsed("ok", None, "تخطي"), "note": Parsed("ok", None, "تخطي"),
     "basis_by": Parsed("ok", "supervisor_note", "مذكرة المشرف المتابع")}
t.script = ["4", pick("الاسم"), "زيد محمد عدنان", "معلم", "3", "1"]
t.run_orders(["change_place"], A)
check("تغيير الاسم: كل الكلام مستهلك", t.script, [])
check("تغيير الاسم: من مكان سُئل من جديد", last_record()["answers"]["from_place"]["v"]["name"], rows[2]["name"])

# ---- 10) المنسب يُخمَّن «مكلف» في الإجازة ----
check("فئة المنسب", AS.guess_category({"job_desc": "[معلم/معلمة] [منسب/منسبة] في مدرسة (النور)"}), "assigned")

# ---- 11) بعد الحفظ: سؤال الطباعة (بطابعة وهمية، لا طباعة فعلية) ----
class Printer(Scripted):
    printed = None
    def can_print(self): return True
    def open_file(self, path): return False
    def print_file(self, path):
        self.printed = path; return True, "تمت الطباعة."
for said, expect in ((["1"], True), (["2"], False), (["اي اطبعه"], True), (["توكل على الله"], True), (["لا تطبع"], False)):
    pr = Printer(list(said))
    pr.after_save(p1)
    check(f"سؤال الطباعة «{said[0]}»", (pr.printed == p1, pr.script), (expect, []))
pr = Printer(["رجوع", "1"])                         # «رجوع» بعد الحفظ: يُشرح ويُعاد السؤال (كان ينهي الجلسة)
pr.after_save(p1)
check("رجوع عند سؤال الطباعة يعيد السؤال", (pr.printed == p1, pr.script), (True, []))
pr = Scripted([])                                   # واجهة لا تطبع (الطرفية): لا يُسأل
pr.open_file = lambda path: False
pr.after_save(p1)
check("بدون طباعة: لا سؤال", pr.script, [])

# ---- 12) «رجوع» من أول سؤال ← قائمة أنواع الأوامر (اختار نوعاً خطأ) ----
class Said(Scripted):
    def say(self, t): self.said.append(t)
q = Said(["10", "رجوع", "إلغاء", "2"])          # اكمال نصاب ← رجوع ← (القائمة) إلغاء ← أمر جديد؟ لا
q.said = []
q.run()
check("رجوع من أول سؤال: كل الكلام مستهلك", q.script, [])
check("رجوع من أول سؤال: رجع لقائمة الأنواع", ("رجعنا لاختيار نوع الأمر." in q.said, q.said.count("أي نوع أمر تريد؟")), (True, 2))
q = Scripted(["رجوع"])
check("الإجازة: رجوع من أول سؤال", q.run_one(), BACK)

# ---- 13) إجازة اعتيادية: المكان من القائمة المرقّمة (رقم)، ومن دوامه في مركز يُكتب «مركز» ----
v = Scripted([])
n_sadeer = next(i for i, r in enumerate(v.place_rows, 1) if r["name"] == "السدير لمحو الامية")   # رقمه في القائمة المرقّمة
v.script = ["1", "زينب عبد الحسين ابراهيم", "1", "نعم", str(n_sadeer), "3", "اليوم", "نعم", "1"]   # «نعم»: تتجاوز الرصيد (10 أيام من الإجازتين أعلاه) — core/balance.py
kind, _ = v.choose_type()
pv = v.run_one()
rec = last_record()
check("إجازة بمكان مرقّم: كل الكلام مستهلك", v.script, [])
check("إجازة بمكان مرقّم: المكان ونوعه", rec["answers"]["place"]["v"], {"name": "السدير لمحو الامية", "kind": "مركز"})
import docx as _docx
txt = "\n".join(p.text for p in _docx.Document(pv).paragraphs)
check("إجازة في مركز: «معلمة على ملاك قسم محو الامية في مركز» و«إدارة مركز (…)» باسمه صراحة",
      ("معلمة على ملاك قسم محو الامية في مركز (السدير لمحو الامية)" in txt, "إدارة مركز (السدير لمحو الامية) للعلم مع التقدير." in txt),
      (True, True))

# ---- 14) قول القيمة الصحيحة مباشرة بدل «لا» على المحفوظ ----
row = {"name": "س ص", "gender": "f", "job_desc": "معلمة", "specialty": "الرياضيات", "staff": "general", "place": {}}
A = {"person": Parsed("ok", row, "س ص")}
w = Scripted(["اللغة العربية"]); r = w._specialty(A, True)
check("الاختصاص يُقال مباشرة", (r.value, w.script), ("اللغة العربية", []))
w = Scripted(["معلمة مكلفة في مركز (س)"]); r = w._job_desc(A)
check("الوصف يُقال مباشرة", (r.value, w.script), ("معلمة مكلفة في مركز (س)", []))
w = Scripted(["عقد"]); r = w.ask_staff("general", True)
check("الملاك يُقال مباشرة", (r.value, w.script), ("contract", []))
w = Scripted(["نعم"]); r = w._specialty(A, True)
check("«نعم» تبقى تعتمد المحفوظ", r.value, "الرياضيات")

print(f"تعديل حقل وأمر مشابه: {total} فحص، المشاكل: {bad}")
sys.exit(1 if bad else 0)
