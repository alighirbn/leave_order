# -*- coding: utf-8 -*-
"""أمر من صورة الكتاب (طلب المستخدم 2026-11-28): قيم القراءة تُجيب أسئلتها تلقائياً (OrdersMixin.photo_first)
ويُسأل فقط ما نقص أو احتاج تأكيداً. حوار مكتوب على tests/fixture_data.json في مجلد مؤقت (لا يمس data.json ولا orders/)."""
import json, sys, tempfile
import docx
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import core.assistant as AS
import core.dialog as D
from core import photos as PH
from core.assistant import Assistant

TMP = Path(tempfile.mkdtemp(prefix="leave_order_photo_"))
D.OUTPUT = AS.OUTPUT = TMP / "orders"
PH.ACCURACY_LOG = TMP / "photo_accuracy.csv"     # سجل دقة القراءة (لا يمس logs/)
FIXTURE = Path(__file__).with_name("fixture_data.json")
problems = []


def check(name, got, want):
    ok = got == want
    print(("✔ " if ok else "✘ ") + name + ("" if ok else f"\n     got:  {got!r}\n     want: {want!r}"))
    if not ok: problems.append(name)


def reading(**over):
    f = {"letter_number": "19/1/130", "letter_date": "15/11/2026", "subject": "انفكاك ومباشرة",
         "prev_order": {"number": "1286", "date": "12/11/2026", "content": "تغيير جهة تكليف موظف"},
         "people": [{"name": "باسل نبيل عبد الزهرة", "description": "موظف خدمة مكلف في شعبة محو الامية في قضاء الكوفة"}],
         "release": {"date": "12/11/2026", "from": "الشعبة"},
         "start": {"date": "12/11/2026", "place": "مدرسة (السمو للتعليم المسرع)"}}
    f.update(over)
    return {"id": "20261128_060644_309", "source": "gemini", "fields": f, "warnings": []}


class Scripted(Assistant):
    def __init__(self, said, photo):
        super().__init__(json.loads(FIXTURE.read_text(encoding="utf-8")))
        self.data_path = TMP / "data.json"
        self.script, self.log, self.photo, self.asked = said, [], photo, 0

    def say(self, t):
        self.log.append(t); print("🔊", t)

    def listen(self, hint, silence=1.0):
        self.asked += 1
        s = self.script.pop(0); print("🎤", s); return s

    def typed(self, prompt):
        raise AssertionError("لا كتابة في هذا الاختبار")

    def photo_reading(self):
        return self.photo

    def photo_done(self):
        self.photo = None


def run(said, photo):
    a = Scripted(said, photo)
    a._photo_used = set()
    kind, ids = a.choose_type()
    path = a.run_orders(ids)
    assert not a.script, f"بقي كلام غير مستهلك: {a.script}"
    return a, path


def body(path):
    return "\n".join(p.text for p in docx.Document(str(path)).paragraphs if p.text.strip())


# ---- answers(): الكتاب من نوع الأمر نفسه أم كتاب يُستند إليه ----
r = reading()
ans = PH.answers(r, ["release_start"], ["person", "prev_ref", "after"])
check("نفس النوع: المستند إليه = أمره السابق", ans.get("prev_ref"), "1286 في 12/11/2026")
check("نفس النوع: بعد ماذا = مضمون أمره السابق", ans.get("after"), "تغيير جهة تكليف موظف")
check("الجنس من الوصف (موظف)", ans.get("gender"), "ذكر")
check("المكان المبهم «الشعبة» ← من الوصف", ans.get("from_place"), "شعبة محو الامية في قضاء الكوفة")
check("مكان المباشرة بلا «مدرسة»", ans.get("to_place"), "السمو للتعليم المسرع")
ans = PH.answers(reading(subject="تغيير جهة تكليف"), ["release_start"], ["person", "prev_ref", "after"])
check("كتاب مستند إليه: رقمه هو الأمر السابق", ans.get("prev_ref"), "130 في 15/11/2026")
check("كتاب مستند إليه: مضمونه موضوعه", ans.get("after"), "تغيير جهة تكليف")
check("كتاب مستند إليه: لا تواريخ ولا أماكن", [k for k in ("rel_date", "start_date", "to_place") if k in ans], [])
ans = PH.answers(reading(subject="طلب تكليف"), ["complete_quota"], ["person", "letter_ref"])
check("letter_ref وحده يُسأل ← رقم الكتاب له", (ans.get("letter_ref"), "prev_ref" in ans), ("130 في 15/11/2026", False))
two = reading(people=[{"name": "أ ب ج", "description": ""}, {"name": "د هـ و", "description": ""}])
check("كتاب جماعي لأمر فردي: لا اسم تلقائي (الأزرار)", "person" in PH.answers(two, ["assign"], []), False)
check("كتاب جماعي لانفكاك ومباشرة: الأول صاحب الأمر", PH.answers(two, ["release_start"], []).get("person"), "أ ب ج")
check("الجنس من النموذج يغلب", PH.gender_of({"gender": "F", "description": "موظف"}), "f")
check("الجنس من «معلمة»", PH.gender_of({"description": "معلمة مكلفة في مدرسة (x)"}), "f")
check("الجنس مجهول", PH.gender_of({"description": "على ملاك القسم"}), "")
check("place_any مدرسة بأقواس", PH.place_any("مدرسة (الرحيق للتعليم المسرع)"), "الرحيق للتعليم المسرع")
check("place_any قسم", PH.place_any("قسم محو الامية"), "قسم محو الامية")
check("place_any مبهم بلا وصف", PH.place_any("الشعبة"), "")
check("place_any من وصف بمدرسة", PH.place_any("", "معلمة مكلفة في مدرسة (الامل) "), "الامل")

# ---- الأزرار الجديدة ----
lab = lambda k, rr=r: [o["value"] for o in PH.suggestions(k, rr)]
check("زر نوع الأمر", lab("type"), ["انفكاك ومباشرة"])
check("زر نوع غير مفهوم يُهمل", lab("type", reading(subject="xyz")), [])
check("زر الجنس", lab("gender"), ["ذكر"])
check("زر الوصف", lab("job_desc"), ["موظف خدمة مكلف في شعبة محو الامية في قضاء الكوفة"])
check("أزرار بعد ماذا", lab("after"), ["تغيير جهة تكليف موظف", "انفكاك ومباشرة"])
check("زر من مكان (شعبة)", lab("from_place"), ["شعبة محو الامية في قضاء الكوفة"])

# ---- الحوار ----
print("\n##### 1) انفكاك ومباشرة من صورة نموذج: شخص جديد")
# المستخدم يقول: النوع، «نعم» للإدخال الجديد، الملاك، بلا اختصاص، «لا» لقائمة الأماكن المتقاربة، ثم الاعتماد
a, p = run(["انفكاك ومباشرة", "نعم", "1", "0", "لا", "1"], reading())
t = body(p)
check("1: أسئلة المستخدم 6 فقط", a.asked, 6)
check("1: المضمون من الصورة", "المتضمن (تغيير جهة تكليف)" in t, True)
check("1: رقم الأمر السابق", "(1286 في 12/11/2026)" in t, True)
check("1: الوصف من الصورة", "موظف خدمة مكلف في شعبة محو الامية في قضاء الكوفة" in t, True)
check("1: الانفكاك من الشعبة (بلا «جهة»)", "من شعبة محو الامية في قضاء الكوفة يوم" in t, True)
check("1: المباشرة في المدرسة", "في مدرسة (السمو للتعليم المسرع)" in t, True)
check("1: قيم الصورة معلنة", sum(x.startswith("📷 من الكتاب") for x in a.log), 9)
check("1: الموظف الجديد بسؤال واحد واضح",
      "📷 موظف جديد من الكتاب: «باسل نبيل عبد الزهرة» — موظف خدمة مكلف في شعبة محو الامية في قضاء الكوفة. أعتمده؟ (نعم / لا)" in a.log, True)
acc = PH.accuracy(PH.ACCURACY_LOG)
check("1: سجل الدقة: كل قيم الصورة مسجّلة", sorted(acc), sorted(["person", "gender", "job_desc", "after", "prev_ref", "from_place",
                                                              "to_place", "rel_date", "start_date"]))
check("1: سجل الدقة: كلها قُبلت (و«لا» للأسماء المتقاربة = قراءة الصورة كإدخال جديد)", sum(s["ok"] for s in acc.values()), 9)

print("\n##### 2) الكتاب المصوَّر أمر تكليف يُستند إليه، والموظف موجود: مباشرة")
src = reading(subject="تكليف", letter_number="19/1/1286", letter_date="12/11/2026",
              prev_order={}, release={}, start={},
              people=[{"name": "كرار إبراهيم حطاب", "description": "معلم"}])
a, p = run(["19", "نعم", "1", "2", "20/11/2026", "1"], src)
t = body(p)
check("2: رقم الكتاب المصوَّر هو الأمر السابق (بالتسلسل)", "(1286 في 12/11/2026)" in t, True)
check("2: مضمونه موضوع الكتاب", "المتضمن تكليف" in t or "المتضمن (تكليف)" in t, True)
check("2: التاريخ لا يُؤخذ من كتاب مستند إليه", a.asked, 6)
check("2: موظف موجود: لا سؤال «موظف جديد»", any("موظف جديد" in x for x in a.log), False)


print("\n##### 3) «تعديل حقل» يُسأل فعلاً، والصورة لا تتكرر بعد الحفظ")
a = Scripted([], reading())
a._photo_used = set()
a._feed = (["release_start"], ["person"], None)
check("3: بلا حقل حالي (تعديل) لا قيمة", a.photo_first(), None)
a._feed = (["release_start"], ["person"], "person")
check("3: القيمة مرة واحدة", (a.photo_first(), a.photo_first()), ("باسل نبيل عبد الزهرة", None))
a.photo_done()
a._photo_used = set()
check("3: بعد الحفظ بلا صورة", a.photo_first(), None)

# ---- 4) أخطاء الأمر الحقيقي 2026-11-28 (تغيير جهة تكليف من صورة): الاستناد ثابت، والمكان مكرر بالوصف ----
import core.admin_orders as O
from core.dialog import parse_basis_by
from core.parsers import Parsed
print("\n##### 4) الاستناد يُختار، والمكان لا يتكرر بالوصف")
DESC = "موظف خدمة أقدم على ملاك الجهاز التنفيذي لمحو الامية / قسم محو الامية / شعبة محو الامية في قضاء الكوفة"
real = reading(subject="تغيير جهة تكليف موظف", letter_number="19/1/1286", letter_date="14/11/2026",
               prev_order={"number": "32917", "date": "18/9/2026", "content": ""}, release={}, start={},
               basis="بناءً على مذكرة مدير مدرسة (السمو للتعليم المسرع)",
               people=[{"name": "باسل نبيل عبد الزهرة", "description": DESC, "gender": "m"}])
# النوع، «نعم» للإدخال الجديد، «لا» لقائمة الأماكن المتقاربة (من مكان: من الوصف)، إلى مكان رقم 2، بلا أيام، بلا عبارة، اعتماد
a, p = run(["تغيير جهة تكليف موظف", "نعم", "لا", "2", "0", "0", "1"], real)
t = body(p)
check("4: الاستناد من الكتاب (مذكرة مدير المدرسة)", "وبناءً على مذكرة مدير مدرسة (السمو للتعليم المسرع) تقرر" in t, True)
check("4: لا «مذكرة المشرف» الثابتة", "مذكرة المشرف" in t, False)
body4 = next(x for x in t.split("\n") if x.startswith("تغيير جهة تكليف السيد"))
check("4: المكان مرة واحدة بنص الأمر", body4.count("شعبة محو الامية في قضاء الكوفة"), 1)
check("4: نسخة منه: المكان السابق ثم الجديد بسطرين لإجراء الانفكاك والمباشرة",
      "إدارة شعبة محو الامية في قضاء الكوفة لأجراء اللازم مع التقدير.\nإدارة مدرسة (السمو للتعليم المسرع) لأجراء اللازم مع التقدير." in t, True)
check("4: الوصف بلا المكان ثم «من …»",
      "موظف خدمة أقدم على ملاك الجهاز التنفيذي لمحو الامية / قسم محو الامية من شعبة محو الامية في قضاء الكوفة الى" in t, True)

per = {"name": "زينب علي", "gender": "f", "job_desc": "معلمة على ملاك مدرسة (الامل) ومكلفة في مدرسة (النور)"}
base = {"person": per, "job_desc": per["job_desc"], "from_place": {"name": "النور", "kind": "مدرسة"},
        "to_place": {"name": "السمو", "kind": "مدرسة"}}
want = {"request": "وبناءً على الطلب المقدم من قبل السيدة (زينب علي) معلمة على ملاك مدرسة (الامل) تقرر",
        "supervisor_note": "وبناءً على مذكرة المشرف المتابع تقرر",
        "manager_note": "وبناءً على مذكرة مديرة مركز (الحيرة) تقرر",
        "supervisor_request": "وبناءً على الطلب المقدم من قبل المشرف التربوي تقرر"}
for by, w in want.items():
    ans = {**base, "basis_by": by, "note_place": {"name": "الحيرة", "kind": "مركز"}, "note_mgr": "مديرة"}
    ctx = O.build_order(["change_place"], ans)
    txt = ctx["preamble"] + " " + " ".join(ctx["paras"]) if "paras" in ctx else str(ctx)
    check(f"4: الاستناد {by}", w in txt, True)
ctx = O.build_order(["change_place"], {**base, "basis_by": "request"})
txt = str(ctx)
check("4: بالطلب «الموما اليها اعلاه» ثم من/الى", "تغيير جهة تكليف الموما اليها اعلاه من مدرسة (النور) الى مدرسة (السمو)" in txt, True)
ctx = O.build_order(["change_place"], {**base, "basis_by": "supervisor_note"})
check("4: مكان التكليف يُشال وملاكه يبقى", "السيدة (زينب علي) معلمة على ملاك مدرسة (الامل) من مدرسة (النور) الى" in str(ctx), True)
check("4: «على ملاك مدرسة X» لا يُشال",
      O.drop_place("معلم على ملاك مدرسة اعلام الدين", {"name": "اعلام الدين", "kind": "مدرسة"}), "معلم على ملاك مدرسة اعلام الدين")
check("4: سؤال الاستناد في المقاطع المختارة فقط",
      ["basis_by" in O.needed_fields([c])[0] for c in ("change_place", "assign", "appoint", "sick_leave")], [True, True, False, False])
check("4: مذكرة المدير تسأل مكانها",
      "note_place" in O.needed_fields(["change_place"], ans={"basis_by": "manager_note"})[0], True)
for said, by in (("مذكرة المشرف", "supervisor_note"), ("طلبها", "request"), ("مذكرة مديرة المركز", "manager_note"),
                 ("طلب المشرف التربوي", "supervisor_request"), ("الطلب المقدم من قبل السيدة (س)", "request")):
    check(f"4: يُفهم «{said}»", parse_basis_by(said).value, by)
old = {"file": "x.docx", "kind": "orders", "ids": ["change_place"], "answers": {}}
s = Scripted([], None)
check("4: أمر مشابه قديم: استناده كما كان", s.prefill_from(old)[2]["basis_by"].value, "supervisor_note")
s.data["people"].append({"name": "س ص", "gender": "f", "position": "مديرة", "place": {"name": "الحيرة لمحو الامية", "kind": "مركز"}})
ans = {"note_place": {"name": "الحيرة لمحو الامية", "kind": "مركز"}}
s.note_mgr(ans)
check("4: جنس مدير المكان من القاعدة", ans.get("note_mgr"), "مديرة")
cp = lambda frm: O.build_order(["change_place"], {**base, "basis_by": "supervisor_note", "from_place": frm})["copies"]
check("4: نسخة منه: مدرستان بسطرين (السابقة أولاً)", [x for x in cp(base["from_place"]) if x.startswith("إدارة")],
      ["إدارة مدرسة (النور) لأجراء اللازم مع التقدير.", "إدارة مدرسة (السمو) لأجراء اللازم مع التقدير."])
check("4: نسخة منه: القسم نفسه لا يُكرر", [x for x in cp({"name": "قسم محو الامية", "kind": "قسم"}) if x.startswith("إدارة")],
      ["إدارة مدرسة (السمو) لأجراء اللازم مع التقدير."])
from datetime import date
rs = O.build_order(["release_start"], {**base, "after": "change_place", "prev_ref": "1 في 1/1/2026",
                                       "rel_date": date(2026, 11, 1), "start_date": date(2026, 11, 2)})["copies"]
check("4: الانفكاك والمباشرة نفسه: سطر واحد للعلم (كالنماذج)", "إدارة مدرسة (النور)/ مدرسة (السمو) للعلم مع التقدير." in rs, True)

print("\n##### 5) قياس الدقة: قيمة صورة لم تُفهم أو عُدّلت = «صُحّح»")
from core.dialog import guess_staff
check("5: «على ملاك الجهاز التنفيذي» ملاك محو الأمية", guess_staff(DESC), "literacy")
PH.ACCURACY_LOG = TMP / "acc5.csv"
a = Scripted(["20/11/2026"], reading(start={"date": "45/13/2026", "place": ""}))
a._photo_used, a._photo_trace, a._ids = set(), {}, ["release_start"]
A = {"person": Parsed("ok", {"name": "س ص", "gender": "m", "job_desc": "معلم", "place": {}}, "س ص")}
for k in ("start_date", "rel_date"):                  # كما في run_orders: الحقل الحالي ← الخطوة ← القيمة
    a._feed = (["release_start"], [k], k)
    A[k] = a.step_o(k, False, A)
    a.photo_got(k, A[k])
a._feed = None
A["rel_date"] = Parsed("ok", A["rel_date"].value.replace(day=11), "11/11/2026")     # «تعديل حقل» من المعاينة
a.log_photo(TMP / "x.docx", A)
acc = PH.accuracy(PH.ACCURACY_LOG)
check("5: تاريخ غير مفهوم ← سُئل ← صُحّح", (acc["start_date"]["ok"], acc["start_date"]["fixes"]), (0, [("45/13/2026", A["start_date"].display)]))
check("5: قُبل ثم عُدّل من المعاينة ← صُحّح", (acc["rel_date"]["ok"], acc["rel_date"]["fixes"][0][1]), (0, "11/11/2026"))
check("5: الكلام مستهلك", a.script, [])
a2 = Scripted([], reading())
a2._photo_used, a2._photo_trace, a2._ids = set(), {}, ["release_start"]
a2._feed = (["release_start"], ["rel_date"], "rel_date")
B = {"person": A["person"], "rel_date": a2.step_o("rel_date", False, A)}
a2.photo_got("rel_date", B["rel_date"]); a2._feed = None
PH.ACCURACY_LOG = TMP / "acc6.csv"
a2.log_photo(TMP / "y.docx", B)
check("5: قُبل كما هو", PH.accuracy(PH.ACCURACY_LOG)["rel_date"]["ok"], 1)
import importlib.util
spec = importlib.util.spec_from_file_location("pa", ROOT / "tools" / "photo_accuracy.py")
pa = importlib.util.module_from_spec(spec); spec.loader.exec_module(pa)
rep_ = pa.report(TMP / "acc5.csv")
check("5: الملخص يعرض الحقل والتصحيح", ("تاريخ المباشرة" in rep_ and "45/13/2026" in rep_ and "المجموع" in rep_), True)
check("5: بلا سجل", pa.report(TMP / "none.csv").startswith("لا توجد"), True)

print("\n##### 6) كتاب انفكاك ومباشرة باسمين ← أمر جماعي: الأول صاحب الأمر والثاني «موظف آخر» بوصفه من الكتاب")
two = reading(people=[{"name": "كرار إبراهيم حطاب", "description": "معلم مكلف في مدرسة (السمو للتعليم المسرع)"},
                      {"name": "سعاد كاظم جبار", "description": "معلمة مكلفة في مدرسة (السمو للتعليم المسرع)"}])
# النوع، تأكيد الوصف المحفوظ، الملاك، «نعم» لسعاد (جديدة)، ملاكها، لا اسم ثالث، بلا اختصاص، اعتماد
a, p = run(["انفكاك ومباشرة", "1", "1", "نعم", "2", "تخطي", "0", "1"], two)
t = body(p)
check("6: الاسمان بالديباجة", "السيد (كرار إبراهيم حطاب) معلم على ملاك مدرسة اعلام الدين والسيدة (سعاد كاظم جبار) معلمة مكلفة في مدرسة (السمو للتعليم المسرع) :-" in t, True)
check("6: المثنى", ("انفك الموما اليهما أعلاه" in t, "باشرا في" in t), (True, True))
check("6: أسئلة المستخدم 8", a.asked, 8)
check("6: الثاني معلن من الكتاب", "📷 من الكتاب — موظف آخر: سعاد كاظم جبار" in a.log, True)
check("6: الملف جماعي", p.name.endswith("_وآخرين.docx"), True)

# أمر حقيقي 2026-11-28: «للسيد (مهند) والسيدة (حوراء) الموظفين في قسمنا» قُرئ الوصف المشترك لكل واحد ← خرج «السيد (مهند) الموظفين في قسمنا»
check("وصف الجمع ← المفرد بجنسه", (PH.singular_desc("الموظفين في قسمنا", "m"), PH.singular_desc("الموظفين في قسمنا", "f"),
      PH.singular_desc("المعلمات المكلفات في مدرسة (س)", "f"), PH.singular_desc("معلمة في مركز (س)", "f")),
      ("موظف في قسمنا", "موظفة في قسمنا", "معلمة مكلفة في مدرسة (س)", "معلمة في مركز (س)"))
grp = reading(subject="انفكاك", people=[{"name": "أ ب ج", "description": "الموظفين في قسمنا", "gender": "m"},
                                         {"name": "د هـ و", "description": "الموظفين في قسمنا", "gender": "f"}])
check("كتاب جماعي: وصف الأول مفرداً", PH.answers(grp, ["release"], []).get("job_desc"), "موظف في قسمنا")
from datetime import date as _date
oth = [{"person": {"name": "د هـ و", "gender": "f"}, "job_desc": "موظفة في قسمنا", "staff": "general"}]
pre = D.O.build_order(["release"], {"person": {"name": "أ ب ج", "gender": "m"}, "job_desc": "موظف في قسمنا", "staff": "general",
                                    "prev_ref": "50041 في 11/11/2026", "prev_content": "ترشيح دورات الدفاع المدني",
                                    "rel_date": _date(2026, 11, 15), "others": oth}, issue_date=_date(2026, 11, 28))["preamble"]
check("الوصف المشترك مرة واحدة بالجمع، والمضمون بأقواس و«للسيد»",
      "المتضمن (ترشيح دورات الدفاع المدني) للسيد (أ ب ج) والسيدة (د هـ و) الموظفين في قسمنا :-" in pre, True)
check("وصفان مختلفان: كل واحد بوصفه", D.O.shared_desc(["موظف في قسمنا", "الموظفة على ملاك قسم محو الامية"], [False, True]), None)
check("صفة بجنس صاحبها لا تُجمع", D.O.shared_desc(["معلم مكلف في مدرسة (س)", "معلمة مكلفة في مدرسة (س)"], [False, True]), None)

if problems:
    print(f"\n{len(problems)} مشكلة")
    sys.exit(1)
print("\nكل فحوص أمر الصورة ناجحة.")
