# -*- coding: utf-8 -*-
"""اختبار الحوار بالكتابة (بدون مايك): كل سطر في SCRIPT هو ما «يقوله» المستخدم بالترتيب.
يستعمل بيانات ثابتة (tests/fixture_data.json) ويكتب في مجلد مؤقت، فلا يمس data.json ولا orders/."""
import json, sys, tempfile
import docx
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import core.assistant as AS
import core.dialog as D
from core.assistant import Assistant
from core.router import route

TMP = Path(tempfile.mkdtemp(prefix="leave_order_test_"))
D.OUTPUT = AS.OUTPUT = TMP / "orders"
FIXTURE = Path(__file__).with_name("fixture_data.json")


def load_data():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class Scripted(Assistant):
    def __init__(self, data, said, typed):
        super().__init__(data)
        self.data_path = TMP / "data.json"
        self.script, self.typed_in, self.log = said, typed, []

    def say(self, t):
        self.log.append(t)
        print("🔊", t)

    def listen(self, hint, silence=1.0):
        s = self.script.pop(0)
        print("🎤", s)
        return s

    def typed(self, prompt):
        s = self.typed_in.pop(0)
        print("⌨ ", s)
        return s


def run(said, typed, ids=None):
    a = Scripted(load_data(), said, typed)
    kind, ids2 = a.choose_type()
    print("→", kind, ids2)
    path = a.run_orders(ids2) if kind == "orders" else None
    assert not a.script, f"بقي كلام غير مستهلك: {a.script}"
    return path


if __name__ == "__main__":
    print("\n##### 1) اكمال نصاب بالأرقام (نوع=5، مركز السدير، 3 أيام، تخطي بـ 0)")
    # الترتيب: الاسم، تأكيد إدخال جديد، الجنس، الوصف، الاختصاص، المكان، الأيام، أي الأيام، اعتماد (التوقيع الافتراضي بلا سؤال)
    p = run(["10", "عبد الله غافل محمد", "1", "1", "معلم", "مذكرة المشرف", "التربية الاسلامية", "7", "ثلاثة", "0", "1"], [])
    print("الملف:", p)
    print("\n##### 2) اعفاء وتغيير جهة بالدمج 12+9 بالكلام")
    # رقم البيان: العدد ثم «وما تاريخه؟» بالكلام (سؤالان)
    p = run(["اثنا عشر وتسعة", "خديجة تركي اعطية", "1", "2", "كتابة", "1", "كتابة", "1430", "احد عشر تشرين الأول 2026",
             "مركز بطلة كربلاء لمحو الامية", "مركز سفير الحسين لمحو الامية", "5", "كتابة", "1"],
            ["معلمة على ملاك مدرسة عبد الصاحب دخيل الابتدائية", "بيان تعليق مركز (بطلة كربلاء لمحو الامية)",
             "لحاجة المركز لخدماتها"])
    print("الملف:", p)
    print("\n##### 3) انفكاك ومباشرة بالأرقام 11+12 مع رجوع")
    # الترتيب: … الملاك، المضمون، من (مكان جديد + تأكيد)، إلى، الدوام الأصلي، تاريخ الانفكاك، تاريخ المباشرة (سنة خطأ ← تأكيد ← لا ← تصحيح)، اعتماد
    # رقم الأمر السابق مع تاريخه دفعة واحدة (لا يُسأل التاريخ)
    # المكلف من المديرية (ملاك 2) يُسأل عن مدرسته الأصلية: «44113…» تُرفض، ثم «مدرسة الامجاد الابتدائية» (البادئة تُشال)
    p = run(["18+19", "وليد عباس كاظم", "1", "1", "معلم مكلف في مدرسة جنة العسكريين الابتدائية", "2",
             "44113 في 20/10/2026", "مدرسة الامجاد الابتدائية", "44113 في 20/10/2026", "تغيير جهة تكليف",
             "مدرسة جنة العسكريين الابتدائية", "1", "18", "0",
             "20/10/2026", "20/10/2016", "لا", "20/10/2026", "1"],      # سنة خطأ ← «بعيد عن اليوم، صحيح؟» ← لا ← يُعاد السؤال
            [])
    txt = [x.text for x in docx.Document(str(p)).paragraphs if x.text.strip()]
    assert any("المتضمن (تغيير جهة تكليف) للسيد (وليد عباس كاظم) معلم على ملاك مدرسة (الامجاد الابتدائية) ومكلف في مدرسة جنة العسكريين الابتدائية" in t for t in txt), txt[:4]
    saved = json.loads((TMP / "data.json").read_text(encoding="utf-8"))
    w = next(x for x in saved["people"] if x["name"] == "وليد عباس كاظم")
    assert w.get("home_school") == "الامجاد الابتدائية" and "ملاك" not in w["job_desc"], w     # بحقلها لا داخل الوصف
    assert saved.get("home_schools") == ["الامجاد الابتدائية"], saved.get("home_schools")
    print("الملف:", p)
    print("\n##### 3ب) انفكاك ومباشرة (19) بعد النقل — جواب «بعد ماذا؟» بالكلام")
    p = run(["20", "وليد عباس كاظم", "1", "1", "معلم مكلف في مدرسة جنة العسكريين الابتدائية", "2", "0", "بعد النقل", "0",
             "44113 في 20/10/2026", "مدرسة جنة العسكريين الابتدائية", "1", "18", "20/10/2026", "21/10/2026", "1"], [])
    assert "release_start" in p.name, p
    print("الملف:", p)
    print("\n##### 3ج) تأييد استمرارية (20): «إلى/ الجهة» بالكتابة، المباشرة لأول مرة 2015 بلا «بعيد عن اليوم؟»، الرواتب تُتخطى")
    p = run(["22", "وليد عباس كاظم", "1", "1", "معلم مكلف في مدرسة جنة العسكريين الابتدائية", "ملاك المديرية", "0", "استمرارية", "كتابة",
             "الحصول على قطعة ارض سكنية", "28/12/2015", "0", "0", "0", "1"], ["نقابة المعلمين/ فرع النجف الاشرف"])
    import docx
    txt = [x.text for x in docx.Document(str(p)).paragraphs if x.text.strip()]
    assert txt[:3] == ["إلى/ نقابة المعلمين/ فرع النجف الاشرف", "م / تأييد استمرارية", "تحية طيبة ..."], txt[:3]
    assert "السيد (وليد عباس كاظم) معلم على ملاك المديرية العامة للتربية في النجف الاشرف ومكلف في مدرسة جنة العسكريين الابتدائية مستمر" in txt[3], txt[3]
    assert "بتاريخ (28/12/2015)" in txt[3] and not any("الراتب" in t for t in txt), txt
    print("الملف:", p)
    print("\n##### 3د) تأييد لغرض الكفالة: المكفول «السيد (…)»")
    p = run(["تأييد كفالة", "وليد عباس كاظم", "1", "1", "معلم في مركز (الرباب)", "3", "2", "كتابة", "السيد غيث واثق عبد زيد",
             "0", "600000", "0", "0", "1"], ["مصرف النهرين الإسلامي فرع السلام"])
    txt = [x.text for x in docx.Document(str(p)).paragraphs if x.text.strip()]
    assert txt[1] == "م / تأييد استمرارية" and "لغرض كفالة السيد (غيث واثق عبد زيد) مع التقدير." in txt[3], txt
    assert txt[4] == "الراتب الاسمي: (600000).", txt
    assert "السيد (وليد عباس كاظم) المعلم بصفة (عقد) في (مركز الرباب) مستمر بالدوام في الوقت الحالي وبناءً على طلبه زود" in txt[3], txt[3]
    assert "قسم محو الامية شعبة الشؤون الإدارية والمالية والقانونية ." in txt and "الحفظ مع الأوليات." in txt, txt
    from core.docx_tools import is_two_copies
    assert not is_two_copies(p), "التأييد نسخة واحدة A4"
    print("الملف:", p)
    print("\n##### 3هـ) جهة التأييد بالصوت بـ«ه» تُصحح وتُحفظ، والمرة الثانية تُختار برقمها")
    p = run(["22", "وليد عباس كاظم", "1", "1", "معلم", "1", "1", "قسم الموارد البشريه لجنه احتساب الشهادات الاوليه",
             "احتساب شهاده البكالوريوس", "0", "0", "0", "0", "1"], [])
    txt = [x.text for x in docx.Document(str(p)).paragraphs if x.text.strip()]
    assert txt[0] == "إلى/ قسم الموارد البشرية لجنة احتساب الشهادات الاولية", txt[0]
    assert "لغرض احتساب شهادة البكالوريوس" in txt[3], txt[3]
    saved = json.loads((TMP / "data.json").read_text(encoding="utf-8"))
    assert saved["parties"][0] == "قسم الموارد البشرية لجنة احتساب الشهادات الاولية", saved.get("parties")
    assert saved["purposes"][0] == "احتساب شهادة البكالوريوس", saved.get("purposes")
    # الغرض «الحصول على قطعة ارض» يشبه المحفوظ من سيناريو 3ج ← «تقصد «… سكنية»؟» ← نعم
    a2 = Scripted(saved, ["22", "وليد عباس كاظم", "1", "1", "1", "الحصول على قطعة ارض", "نعم", "0", "0", "0", "0", "1"], [])
    kind, ids2 = a2.choose_type(); p = a2.run_orders(ids2)
    assert not a2.script, a2.script
    txt = [x.text for x in docx.Document(str(p)).paragraphs if x.text.strip()]
    assert txt[0] == "إلى/ قسم الموارد البشرية لجنة احتساب الشهادات الاولية", txt[0]
    assert "لغرض الحصول على قطعة ارض سكنية مع" in txt[3], txt[3]
    # عُدّلت من صفحة «الجهات» (بشرطة وهمزة) أثناء أمر مفتوح، ثم قيلت بالصوت بدون «/» وبالهاء ← المحفوظة بلا سؤال
    a3 = Scripted(saved, ["22", "وليد عباس كاظم", "1", "1", "قسم الموارد البشريه لجنه احتساب الشهادات الاوليه",
                          "احتساب شهاده البكالوريوس", "0", "0", "0", "0", "1"], [])
    kind, ids2 = a3.choose_type()
    from core import parties as PA
    PA.save_party(saved["parties"][0], "قسم الموارد البشرية / لجنة احتساب الشهادات الأولية", TMP / "data.json")
    PA.save_party("احتساب شهادة البكالوريوس", "احتساب شهادة (البكالوريوس)", TMP / "data.json", key="purposes")
    p = a3.run_orders(ids2)
    assert not a3.script, a3.script
    txt = [x.text for x in docx.Document(str(p)).paragraphs if x.text.strip()]
    assert txt[0] == "إلى/ قسم الموارد البشرية / لجنة احتساب الشهادات الأولية", txt[0]
    assert "لغرض احتساب شهادة (البكالوريوس) مع التقدير" in txt[3], txt[3]      # الغرض المحفوظ بأقواسه
    print("الملف:", p)
    print("\n##### 3و) عدم تعارض: سنة بالكلام، «الكوفة» ← جامعة الكوفة، «مسائية»، والملف = الكتاب 3 نسخ + الطلب + التعهد")
    p = run(["عدم تعارض", "ميناء شهيد كاظم عبدالسادة", "لا", "نعم", "2", "معلمة في مركز (اسوان لمحو الأمية)", "1", "1",
             "معلم ثاني", "2022", "الفين وستة وعشرين", "الكوفة", "مسائية", "1", "198019666485", "30/1/2017", "1"],
            [])     # الجهة: رقم 1 = المحفوظة من 3هـ
    d = docx.Document(str(p))
    txt = [x.text for x in d.paragraphs if x.text.strip()]
    assert txt[:3] == ["إلى/ قسم الموارد البشرية / لجنة احتساب الشهادات الأولية", "م / عدم تعارض", "تحية طيبة ..."], txt[:3]
    assert ("بناءً على الطلب المقدم من قبل السيدة (ميناء شهيد كاظم عبدالسادة) الموظفة بعنوان (معلم ثاني) على ملاك الجهاز التنفيذي"
            " نؤيد لكم ان دوامها في الجامعة لم يتعارض مع دوامها الرسمي في الوظيفة للفترة من عام 2022 ولغاية عام 2026") in txt[3], txt[3]
    assert txt.count("م / عدم تعارض") == 4, "3 نسخ من الكتاب + الطلب"
    assert "م / تعهد خطي" in txt and "مقدم الطلب" in txt, txt
    pl = next(t for t in txt if t.startswith("أنا "))      # نص التعهد من المستخدم 2026-11-28
    assert "أنا الموقعة أدناه (ميناء شهيد كاظم عبدالسادة)، الموظفة على ملاك الجهاز التنفيذي / قسم محو الأمية، أتعهد" in pl, pl
    assert "دراستي الجامعية (الدراسة المسائية) في جامعة الكوفة، وحصلت على شهادة البكالوريوس،" in pl, pl
    assert "تصديق التوقيع" not in txt and "التوقيع:" in txt, txt
    assert any("(198019666485)" in t and "(10/10/2017)" not in t and "(30/1/2017)" in t and "المعرفة" in t and "وإقرارها بمضمونه" in t for t in txt), txt
    assert len(d.sections) == 2 and d.sections[1].header.paragraphs[0].text == "", "الطلب والتعهد بلا ترويسة"
    from core.docx_tools import is_two_copies
    assert not is_two_copies(p), "يُطبع عادياً (لا صفحتان لكل ورقة)"
    saved = json.loads((TMP / "data.json").read_text(encoding="utf-8"))
    assert saved.get("universities") == ["جامعة الكوفة"], saved.get("universities")
    assert next(x for x in saved["people"] if x["name"].startswith("ميناء"))["job_title"] == "معلم ثاني"
    print("الملف:", p)
    print("\n##### 3ز) المباشرة الموحّدة: «مباشرة مديرة مدرسة» بالاسم ← صيغة المدير بلا سؤال المضمون ولا جهة الملاك")
    def body(p): return [x.text for x in docx.Document(str(p)).paragraphs if x.text.strip()]
    p = run(["مباشرة مديرة مدرسة", "امال مكي كاظم", "مديرة مدرسة (الامل)", "5", "1/11/2026", "1", "20/10/2026", "1"], [])
    txt = body(p)
    assert "م / مباشرة مديرة مدرسة" in txt and "المتضمن (تكليف مدراء مدارس التعليم المسرع):" in txt[2], txt[:3]
    assert txt[3].startswith("باشرت السيدة (امال مكي كاظم) في إدارة مدرسة ("), txt[3]
    assert p.name.split("_")[2] == "start", p.name
    print("\n##### 3ح) مباشرة: مضمون حر «تكليف» ← الصيغة العامة؛ واختيار 1 من قائمة المضمون ← صيغة المدير")
    txt = body(run(["مباشرة", "امال مكي كاظم", "معلمة", "1", "77", "1/10/2026", "تكليف", "0", "20/10/2026", "1"], []))
    assert "م / مباشرة" in txt and "المتضمن تكليف السيدة (امال مكي كاظم) معلمة على ملاك قسم محو الامية :-" in txt[2] and txt[3].startswith("باشرت يوم"), txt[:4]
    txt = body(run(["مباشرة", "امال مكي كاظم", "معلمة", "1", "77", "1/10/2026", "1", "1", "20/10/2026", "1"], []))
    assert "م / مباشرة مديرة مدرسة" in txt and txt[3].startswith("باشرت السيدة"), txt[:4]
    print("\n##### 4)الإجازة تذهب لحوار الإجازة، ومباشرة بعد الاجازة لا تذهب له")
    print(route("اجازة").value, route("مباشرة بعد الاجازة").value)
    print("\n##### 5) قائمة الأنواع بمجموعات: كل مقطع مرة واحدة، والويب يلصق اسم المجموعة بأزرارها")
    import threading
    import core.web_server as W
    ids = [i for i, _ in D.TYPE_MENU]
    assert ids[0] == "leave" and len(ids) == len(set(ids)) == len(D.O.SPEC["clauses"]) + 1, ids
    s = W.Session.__new__(W.Session); s.cond = threading.Condition(); s.trace_lines = []
    a = Scripted(load_data(), [], []); a.emit_trace = s.trace; a.ask = lambda *x, **k: D.CANCEL
    a.choose_type()
    opts, _ = s.take_trace()
    assert [o["value"] for o in opts] == [str(i) for i in range(1, len(ids) + 1)], opts
    assert opts[0]["group"] == "الإجازات والإحالات" and opts[-1]["group"] == "الكتب", opts
    print("المجموعات:", [t for t, _ in D.TYPE_GROUPS])
    print("\n##### 6) التكليف: «من» اختياري (كنماذج «من مدرسة (…) الى مدرسة (…)»)، وتخطيه يبقي «الى» وحدها")
    p = run(["5", "زينب عبد الحسين ابراهيم", "معلمة", "1", "2", "6", "0", "0", "0", "1"], [])
    txt = [x.text for x in docx.Document(str(p)).paragraphs if x.text.strip()]
    assert "تكليف الموما اليها اعلاه من مدرسة (السمو للتعليم المسرع) الى مدرسة (هاجر للتعليم المسرع)." in txt, txt
    assert "إدارة مدرسة (السمو للتعليم المسرع) لأجراء اللازم مع التقدير." in txt, txt
    p = run(["5", "زينب عبد الحسين ابراهيم", "معلمة", "1", "0", "6", "0", "0", "0", "1"], [])
    txt = [x.text for x in docx.Document(str(p)).paragraphs if x.text.strip()]
    assert "تكليف الموما اليها اعلاه الى مدرسة (هاجر للتعليم المسرع)." in txt and not any("السمو" in t for t in txt), txt
    print("\n##### 7) انفكاك جماعي: «انفكاك جماعي» يسأل عن الآخرين، «رجوع» يحذف آخر اسم، والثالث جديد بملاك العقود")
    p = run(["انفكاك جماعي", "امال مكي كاظم", "معلمة في مركز الرباب", "1",
             "كرار إبراهيم حطاب", "1", "2", "رجوع", "كرار إبراهيم حطاب", "1", "2",
             "سعاد كاظم جبار", "1", "2", "معلمة في مدرسة السمو للتعليم المسرع", "3", "تخطي",
             "77 في 1/10/2026", "تكليف", "0", "20/10/2026", "1"], [])     # بلا «الدوام الأصلي بنصاب كامل» (للفرد فقط)
    assert p.name.endswith("_وآخرين.docx"), p
    txt = [x.text for x in docx.Document(str(p)).paragraphs if x.text.strip()]
    assert "تكليف السيدة (امال مكي كاظم) معلمة على ملاك قسم محو الامية في مركز الرباب والسيد (كرار إبراهيم حطاب) معلم على ملاك مدرسة اعلام الدين والسيدة (سعاد كاظم جبار) معلمة في مدرسة السمو للتعليم المسرع :-" in txt[2], txt[2]
    assert txt[3] == "انفك الموما اليهم أعلاه يوم الثلاثاء الموافق (20/10/2026).", txt[3]
    assert txt.count("قسم الموارد البشرية ... للعلم مع التقدير.") == 2 and txt.count("قسم التعليم العام والملاك / العقود .. للعلم مع التقدير.") == 2, txt
    saved = json.loads((TMP / "data.json").read_text(encoding="utf-8"))
    su = next(x for x in saved["people"] if x["name"] == "سعاد كاظم جبار")
    assert su["gender"] == "f" and su["staff"] == "contract" and "السمو" in su["job_desc"], su
    assert next(x for x in saved["people"] if x["name"] == "كرار إبراهيم حطاب").get("staff") == "general"
    rec = D.read_answers(D.OUTPUT)[p.name]
    assert [o["person"]["name"] for o in rec["answers"]["others"]["v"]] == ["كرار إبراهيم حطاب", "سعاد كاظم جبار"], rec["answers"]["others"]
    print("الملف:", p)
    print("\n##### 7ب) انفكاك عادي: بلا سؤال عن الآخرين، ويُضاف موظف من «تعديل حقل» ← «اليهما»")
    p = run(["18", "امال مكي كاظم", "معلمة في مركز الرباب", "1", "77 في 1/10/2026", "تكليف", "0", "0", "20/10/2026",
             "4", "4", "زهراء محسن هاشم", "معلمة في مركز الرباب", "1", "تخطي", "1"], [])
    txt = [x.text for x in docx.Document(str(p)).paragraphs if x.text.strip()]
    # الوصف نفسه للاثنتين ← مرة واحدة بالجمع (كالنماذج: «للسيد (أ) والسيدة (ب) الموظفين في قسمنا»)
    assert "تكليف السيدة (امال مكي كاظم) والسيدة (زهراء محسن هاشم) المعلمات على ملاك قسم محو الامية في مركز الرباب :-" in txt[2] and txt[3].startswith("انفكت الموما اليهما أعلاه"), txt[:4]
    print("\n##### 7ج) المحرك: مباشرة لموظفتين «باشرتا»، والانفكاك والمباشرة بعد التكليف «باشروا»، والإجازة المرضية فردية")
    from datetime import date as _d
    O = D.O
    m = {"name": "أ", "gender": "f", "job_desc": "معلمة", "staff": "literacy"}
    oth = [{"person": {"name": "ب", "gender": "f"}, "job_desc": "معلمة", "staff": "literacy"}]
    c = O.build_order(["start"], {"person": m, "staff": "literacy", "prev_ref": "1 في 1/1/2026", "prev_content": "تكليف",
                                  "start_date": _d(2026, 11, 1), "others": oth}, issue_date=_d(2026, 11, 2))
    assert c["paras"][0].startswith("باشرتا يوم"), c["paras"]
    base = {"person": {**m, "gender": "m"}, "staff": "literacy", "prev_ref": "1 في 1/1/2026", "rel_date": _d(2026, 11, 1),
            "start_date": _d(2026, 11, 2), "from_place": {"name": "س", "kind": "مركز"}, "to_place": {"name": "ص", "kind": "مركز"}}
    c = O.build_order(["release_start"], {**base, "after": "assign", "others": oth * 2}, issue_date=_d(2026, 11, 2))
    assert c["paras"] == ["انفك الموما اليهم أعلاه من مركز (س) يوم الاحد الموافق (1/11/2026).",
                          "باشروا في مركز (ص) يوم الاثنين الموافق (2/11/2026)."], c["paras"]
    c = O.build_order(["release_start"], {**base, "after": "sick", "others": oth}, issue_date=_d(2026, 11, 2))
    assert c["paras"][0].startswith("انفك الموما اليه أعلاه") and "(ب)" not in c["preamble"], c
    assert "others" not in O.needed_fields(["release_start"], ans={"after": "sick"})[1] and "others" in O.needed_fields(["release"])[1]
    print("كل فحوص الانفكاك الجماعي ناجحة.")
