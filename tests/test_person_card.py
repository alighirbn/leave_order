# -*- coding: utf-8 -*-
"""بيانات الموظف (2026-11-26): المدرسة الأصلية للمكلف من المديرية، المباشرة لأول مرة المحفوظة،
ونافذة «بيانات الموظف» من المعاينة (تُحفظ بالقاعدة ويتحدث الأمر). حوار مكتوب على نسخة مؤقتة من fixture."""
import json, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import docx
import core.assistant as AS
import core.dialog as D
import core.admin_orders as O
from core.assistant import Assistant
from core.leave import build_body
from core.people import save_person, public

TMP = Path(tempfile.mkdtemp(prefix="leave_order_card_"))
D.OUTPUT = AS.OUTPUT = TMP / "orders"
FIXTURE = Path(__file__).with_name("fixture_data.json")
DATA = TMP / "data.json"

bad = total = 0
def check(what, got, expect):
    global bad, total
    total += 1
    if got != expect:
        bad += 1
        print(f"✘ {what}: {got!r} والمتوقع {expect!r}")


HAJAR = {"name": "هاجر للتعليم المسرع", "kind": "مدرسة"}
d = json.loads(FIXTURE.read_text(encoding="utf-8"))
d["people"] += [
    {"name": "سعاد كريم جواد", "gender": "f", "staff": "general", "place": HAJAR, "home_school": "قباء الابتدائية",
     "job_desc": "[معلم/معلمة] [مكلف/مكلفة] في مدرسة (هاجر للتعليم المسرع)", "first_start": "2013-11-15"},
    {"name": "نجلاء حسن علي", "gender": "f", "staff": "general", "place": HAJAR,
     "job_desc": "[معلم/معلمة] [مكلف/مكلفة] في مدرسة (هاجر للتعليم المسرع)"},
    {"name": "رحاب عباس كاظم", "gender": "f", "staff": "general", "place": HAJAR, "position": "مدير",
     "job_desc": "[مدير/مديرة] مدرسة (هاجر للتعليم المسرع)"},
]
DATA.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


class Scripted(Assistant):
    def __init__(self, said):
        super().__init__(json.loads(DATA.read_text(encoding="utf-8")))
        self.data_path = DATA
        self.script, self.said, self.before = said, [], {}

    def say(self, t): self.said.append(t)
    def emit_trace(self, t=""): pass

    def listen(self, hint, silence=1.0):
        s = self.script.pop(0)
        if callable(s): s = s(self)
        return s

    def typed(self, prompt): return self.listen(None)


def run(said, leave=False):
    a = Scripted(said)
    kind, ids = a.choose_type()
    p = a.run_one() if leave else a.run_orders(ids)
    check(f"كل الكلام استُهلك {said[:2]}", a.script, [])
    return a, p


def body(p): return [x.text for x in docx.Document(str(p)).paragraphs if x.text.strip()]
def person(name): return next(x for x in json.loads(DATA.read_text(encoding="utf-8"))["people"] if x["name"] == name)


# ---------- الصياغة ----------
check("set_home", O.g(O.set_home("[معلم/معلمة] [مكلف/مكلفة] في مدرسة (هاجر)", "مدرسة قباء الابتدائية"), True),
      "معلمة على ملاك مدرسة (قباء الابتدائية) ومكلفة في مدرسة (هاجر)")
check("split_home", O.split_home("معلم ضمن ملاك مدرسة (قباء الابتدائية) ومكلف في مركز (الوتر)"), ("معلم مكلف في مركز (الوتر)", "قباء الابتدائية"))
check("set_home يستبدل", O.split_home(O.set_home("معلمة على ملاك مدرسة (س) ومكلفة في مدرسة (ص)", "ع"))[1], "ع")
check("الإداري لا", O.is_teaching("[مدير/مديرة] مدرسة (هاجر)"), False)

# ---------- سطر الإدارة باسم المكان صراحة ----------
check("الإدارة: مكان واحد", O._admins([HAJAR, HAJAR]), "إدارة مدرسة (هاجر للتعليم المسرع) للعلم مع التقدير.")
check("الإدارة: مكانان", O._admins([{"name": "الحيرة لمحو الامية", "kind": "مركز"}, HAJAR]),
      "إدارة مركز (الحيرة لمحو الامية)/ مدرسة (هاجر للتعليم المسرع) للعلم مع التقدير.")
check("الإدارة: قسم بلا إدارة", O._admins([{"name": "الشؤون", "kind": "قسم"}]), None)

# ---------- ملاك محو الأمية يُذكر بكل الأوامر ----------
def who(job, cid="assign", **kw):
    a = {"person": {"name": "س ص", "gender": "f"}, "job_desc": job, "staff": "literacy", "to_place": HAJAR, **kw}
    o = O.build_order([cid], a)
    return " ".join([o["preamble"], *o["paras"]])
check("محو الأمية: معلمة", "السيدة (س ص) معلمة على ملاك قسم محو الامية في مركز (الوتر)" in who("[معلم/معلمة] مركز (الوتر)"), True)
check("محو الأمية: المديرة (صيغة القالب)", "(س ص) مديرة مركز (الوتر) على ملاك قسم محو الامية" in who("[مدير/مديرة] مركز (الوتر)"), True)
check("محو الأمية: وصف فيه الملاك لا يتكرر", who("معلمة على ملاك قسمنا في مركز (الوتر)").count("ملاك"), 1)
check("الكفالة تبقى بكليشتها", "المعلمة على ملاك الجهاز التنفيذي لمحو الامية (مركز الوتر)" in
      who("[معلم/معلمة] مركز (الوتر)", "endorse", endorse_type="guarantee", to_party="x", guaranteed="علي"), True)
for cat, job in [("teacher", "معلمة على ملاك قسم محو الامية في مدرسة (هاجر)"), ("principal", "مديرة مدرسة (هاجر) على ملاك قسم محو الامية"),
                 ("employee", "موظفة على ملاك قسمنا")]:
    check(f"الإجازة الاعتيادية محو الأمية: {cat}", job in build_body(name="س", female=True, category=cat, start=None, days=3,
          place="هاجر", deputy_name="ع", ph=lambda k: "x", staff="literacy"), True)
check("النص بلا وصف: عدم تعارض، مباشرة مدير مدرسة",
      (O.uses_desc(["no_conflict"]), O.uses_desc(["start"], {"prev_content": "تكليف مدراء مدارس التعليم المسرع"})), (False, False))
check("النص بالوصف: مباشرة عامة، تكليف، إحالة",
      (O.uses_desc(["start"], {"prev_content": "تكليف"}), O.uses_desc(["assign"]), O.uses_desc(["referral"], {"referral_type": "hospital"})), (True, True, True))
check("الإجازة: المكلف بمدرسته الأصلية",
      "معلمة على ملاك مدرسة (قباء الابتدائية) ومكلفة في مدرسة (هاجر للتعليم المسرع)" in
      build_body(name="س", female=True, category="assigned", start=None, days=3, place="هاجر للتعليم المسرع",
                 ph=lambda k: "x", home="قباء الابتدائية"), True)
check("الإجازة: مركز", "ومكلف في مركز (الوتر)" in build_body(name="س", female=False, category="assigned", start=None, days=3,
      place="الوتر", place_kind="مركز", ph=lambda k: "x", home="قباء الابتدائية"), True)

# ---------- 1) المحفوظة: تظهر بالوصف المحفوظ للتأكيد ولا تُسأل ----------
a, p = run(["مباشرة", "سعاد كريم جواد", "نعم", "77", "1/10/2026", "تكليف", "0", "20/10/2026", "1"])
check("الوصف المحفوظ يعرض المدرسة الأصلية",
      any("المحفوظ: معلمة على ملاك مدرسة (قباء الابتدائية) ومكلفة في مدرسة (هاجر للتعليم المسرع)" in s for s in a.said), True)
check("لا تُسأل المحفوظة", any("المدرسة الأصلية التي" in s for s in a.said), False)
check("بنص الأمر", any("السيدة (سعاد كريم جواد) معلمة على ملاك مدرسة (قباء الابتدائية) ومكلفة في مدرسة (هاجر" in t for t in body(p)), True)
check("الوصف المحفوظ بلا مدرسة أصلية", person("سعاد كريم جواد")["job_desc"], "[معلم/معلمة] [مكلف/مكلفة] في مدرسة (هاجر للتعليم المسرع)")

# ---------- 2) غير المحفوظة: تُسأل وتُحفظ بحقلها ----------
a, p = run(["مباشرة", "نجلاء حسن علي", "نعم", "قباء الابتدائية", "77", "1/10/2026", "تكليف", "0", "20/10/2026", "1"])
check("تُسأل", any("المدرسة الأصلية التي كُلّفت منها" in s for s in a.said), True)
check("تُحفظ", (person("نجلاء حسن علي").get("home_school"), "ملاك" in person("نجلاء حسن علي")["job_desc"]), ("قباء الابتدائية", False))
check("القائمة المحفوظة", json.loads(DATA.read_text(encoding="utf-8")).get("home_schools"), ["قباء الابتدائية"])

# ---------- 3) الإداري (مدير) لا يُسأل ----------
a, p = run(["مباشرة", "رحاب عباس كاظم", "نعم", "77", "1/10/2026", "تكليف", "0", "20/10/2026", "1"])
check("المدير لا يُسأل", any("المدرسة الأصلية التي" in s for s in a.said), False)

# ---------- 4) المباشرة لأول مرة من ملف المحافظة تُقترح بالتأييد ----------
a, p = run(["تأييد", "سعاد كريم جواد", "نعم", "1", "نقابة المعلمين", "الحصول على قطعة ارض", "نعم", "0", "0", "0", "1"])
check("المباشرة المحفوظة تُعرض", any("المباشرة لأول مرة المحفوظ: 15/11/2013" in s for s in a.said), True)
check("بنص التأييد", any("لأول مرة بتاريخ (15/11/2013)" in t for t in body(p)), True)

# ---------- 5) نافذة «بيانات الموظف» من المعاينة: حفظ ← الأمر يتحدث ----------
def fix_desc(a):
    """ما تفعله النافذة: تحفظ بالقاعدة ثم ترسل الإشارة للحوار."""
    row = public(person("نجلاء حسن علي"))
    row.update(job_desc="[معلم/معلمة] اقدم [مكلف/مكلفة] في مدرسة (هاجر للتعليم المسرع)", home_school="الامجاد الابتدائية")
    ok, msg, _ = save_person("نجلاء حسن علي", row, path=DATA)
    check("حفظ النافذة", (ok, msg), (True, "تم الحفظ."))
    return "__person__:نجلاء حسن علي"

a, p = run(["مباشرة", "نجلاء حسن علي", "نعم", "77", "1/10/2026", "تكليف", "0", "20/10/2026", fix_desc, "1"])
check("الأمر بالبيانات الجديدة", any("السيدة (نجلاء حسن علي) معلمة اقدم على ملاك مدرسة (الامجاد الابتدائية) ومكلفة في مدرسة (هاجر" in t
                                       for t in body(p)), True)
check("رسالة التحديث", any("حدّثت بيانات الموظف" in s for s in a.said), True)
check("القاعدة بعد الاعتماد", (person("نجلاء حسن علي")["home_school"], person("نجلاء حسن علي")["job_desc"]),
      ("الامجاد الابتدائية", "[معلم/معلمة] اقدم [مكلف/مكلفة] في مدرسة (هاجر للتعليم المسرع)"))
card = a.person_card({"person": D.Parsed("ok", a.people.match("نجلاء حسن علي").value, "")})
check("بطاقة النافذة", (card["home_school"], card["indb"], card["first_start"]), ("الامجاد الابتدائية", True, ""))

# ---------- 6) الإجازة الاعتيادية: المكلف من المديرية يُسأل وتظهر بالنص ----------
a, p = run(["1", "سعاد كريم جواد", "نعم", "نعم", "3", "1/12/2026", "1"], leave=True)
check("الإجازة بالمدرسة الأصلية المحفوظة", any("معلمة على ملاك مدرسة (قباء الابتدائية) ومكلفة في مدرسة (هاجر للتعليم المسرع)" in t
                                              for t in body(p)), True)

print(f"بيانات الموظف: {total} فحص، المشاكل: {bad}")
sys.exit(1 if bad else 0)
