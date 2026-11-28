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
check("كتاب جماعي: لا اسم تلقائي", "person" in PH.answers(two, ["release_start"], []), False)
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

print("\n##### 2) الكتاب المصوَّر أمر تكليف يُستند إليه، والموظف موجود: مباشرة")
src = reading(subject="تكليف", letter_number="19/1/1286", letter_date="12/11/2026",
              prev_order={}, release={}, start={},
              people=[{"name": "كرار إبراهيم حطاب", "description": "معلم"}])
a, p = run(["19", "نعم", "1", "2", "20/11/2026", "1"], src)
t = body(p)
check("2: رقم الكتاب المصوَّر هو الأمر السابق (بالتسلسل)", "(1286 في 12/11/2026)" in t, True)
check("2: مضمونه موضوع الكتاب", "المتضمن تكليف" in t or "المتضمن (تكليف)" in t, True)
check("2: التاريخ لا يُؤخذ من كتاب مستند إليه", a.asked, 6)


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

if problems:
    print(f"\n{len(problems)} مشكلة")
    sys.exit(1)
print("\nكل فحوص أمر الصورة ناجحة.")
