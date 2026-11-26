# -*- coding: utf-8 -*-
"""توليد أمر الإجازة الاعتيادية من القالب."""
import copy, json
from datetime import date, datetime
import docx
from docxtpl import DocxTemplate

from core.paths import BASE_DOCX, LEAVE_TEMPLATE, SETTINGS_FILE

SETTINGS = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))

DAYS = ["الاثنين", "الثلاثاء", "الاربعاء", "الخميس", "الجمعة", "السبت", "الاحد"]  # weekday(): Mon=0

# ---------- الفئات ----------
# job: (مذكر, مؤنث) | has_year | deputy | copies | ref_extra
COPY_DEPT = "قسم محــو الأميــة/ شعبة الشؤون الادارية والمالية والقانونية لاتخاذ ما يلزم مع التقدير."
COPY_HR = "قسم الموارد البشرية / للعلم مع التقدير."
COPY_SCHOOL = "إدارة المدرسة في الأعلى للعلم مع التقدير ."
COPY_CENTER = "إدارة المركز في الأعلى للعلم مع التقدير"
COPY_FILE = "الملفة الشخصية/ الحفظ."
COPY_CONTRACT = "قسم التعليم العام والملاك / العقود .. للعلم مع التقدير."
# نسخة «جهة الملاك»: عقد ← العقود، ملاك المديرية العامة ← الموارد البشرية، ملاك قسم محو الامية ← لا شيء
STAFF_COPY = {"contract": COPY_CONTRACT, "general": COPY_HR, "literacy": None}
# الافتراضي المقترح لكل فئة (يُؤكَّد في الحوار)
STAFF_DEFAULT = {"teacher": "literacy", "principal": "literacy", "assigned": "general", "employee": "general"}
DEPT_MAX_DAYS = 5   # صلاحية مدير القسم: 5 أيام فما دون، والأكثر للمدير العام

CATEGORIES = {
    "teacher":   dict(label="معلم/ة مدرسة", job=("معلم مدرسة", "معلمة مدرسة"), place=True,
                      has_year=True, deputy=False, copies=[COPY_DEPT, COPY_SCHOOL, COPY_FILE], ref_extra=""),
    "assigned":  dict(label="معلم/ة مكلف/ة في مدرسة", job=("معلم مكلف في مدرسة", "معلمة مكلفة في مدرسة"), place=True,
                      has_year=True, deputy=False, copies=[COPY_HR, COPY_DEPT, COPY_CENTER, COPY_FILE],
                      ref_extra=" اقسام محو الامية"),
    "principal": dict(label="مدير/ة مدرسة", job=("مدير مدرسة", "مديرة مدرسة"), place=True,
                      has_year=True, deputy=True, copies=[COPY_DEPT, COPY_SCHOOL, COPY_FILE], ref_extra=""),
    "employee":  dict(label="موظف/ة في المديرية", job=("موظف على ملاك مديريتنا ومكلف في قسمنا",
                                                        "موظفة على ملاك مديريتنا ومكلفة في قسمنا"), place=False,
                      has_year=False, deputy=False, copies=[COPY_HR, COPY_DEPT, COPY_FILE], ref_extra=""),
}

# اسم الفئة كما يُعرض في الحوار (مذكر، مؤنث)
CAT_LABEL = {"teacher": ("معلم مدرسة", "معلمة مدرسة"), "assigned": ("معلم مكلف في مدرسة", "معلمة مكلفة في مدرسة"),
             "principal": ("مدير مدرسة", "مديرة مدرسة"), "employee": ("موظف في المديرية", "موظفة في المديرية")}


def cat_label(category, female=False):
    return CAT_LABEL[category][1 if female else 0]


# ---------- قواعد (بدون ذكاء صناعي) ----------
def duration_words(n: int) -> str:
    if n == 1: return "يوم واحد"
    if n == 2: return "يومين"
    names = {3: "ثلاثة", 4: "أربعة", 5: "خمسة", 6: "ستة", 7: "سبعة", 8: "ثمانية", 9: "تسعة", 10: "عشرة"}
    if n in names: return f"{names[n]} أيام"
    return f"{n} يوماً"

def day_name(d: date) -> str:
    return DAYS[d.weekday()]

def fmt_date(d: date) -> str:
    return f"{d.day}/{d.month}/{d.year}"

def academic_year(d: date) -> str:
    s = SETTINGS["academic_year_start_month"]
    y = d.year if d.month >= s else d.year - 1
    return f"{y}-{y + 1}"

def copies_for(category, staff, place_kind="مدرسة", place=""):
    """place: اسم المكان ← «إدارة مدرسة (X) للعلم مع التقدير.» صراحة (طلب المستخدم 2026-11-26)؛ بلا اسم ← «في الأعلى»."""
    c = CATEGORIES[category]
    kind = "مركز" if place_kind == "مركز" else "مدرسة"
    if c["place"] and place:
        admin = f"إدارة {kind} ({place}) للعلم مع التقدير."
    else:
        admin = (COPY_CENTER if place_kind == "مركز" else COPY_SCHOOL) if c["place"] else None
    out = [STAFF_COPY.get(staff or STAFF_DEFAULT[category]), COPY_DEPT, admin, COPY_FILE]
    return [x for x in out if x]

def director_general(d: date, key="directors_general") -> str:
    """اسم المدير العام (أو مدير القسم بـ key="dept_heads") حسب التاريخ من settings.json."""
    name = None
    for o in sorted(SETTINGS.get(key, []), key=lambda o: o["from"]):
        if datetime.strptime(o["from"], "%Y-%m-%d").date() <= d:
            name = o["name"]
    return name or ""

def signer_for(days: int, d: date):
    """(الاسم، العنوان) حسب المدة."""
    if days <= DEPT_MAX_DAYS:
        return director_general(d, "dept_heads"), "مدير القسم"
    return director_general(d), "المدير العام"

def ministerial_ref(d: date) -> str:
    ref = None
    for o in sorted(SETTINGS["ministerial_orders"], key=lambda o: o["from"]):
        if datetime.strptime(o["from"], "%Y-%m-%d").date() <= d:
            ref = o["ref"]
    if ref is None:
        raise ValueError("لا يوجد أمر وزاري مسجّل قبل هذا التاريخ: أضفه في settings.json")
    return ref

# ---------- توليد النص ----------
def at_place(text, place_kind):
    """«معلم مدرسة»/«مدير مدرسة»/«المدرسة» ← «مركز» لمن دوامه في مركز محو أمية."""
    return text.replace("مدرسة", "مركز").replace("المدرسة", "المركز") if place_kind == "مركز" else text


def build_body(*, name, female, category, start, days, place="", deputy_name="", deputy_female=False, ph=None,
               place_kind="مدرسة", home="", staff=""):
    """ph (مسودة حية في الويب): key → علامة للحقل الناقص بدل الخطأ. بدونه كل الحقول مطلوبة.
    home: المدرسة الأصلية للمكلف من المديرية ← «معلمة على ملاك مدرسة (X) ومكلفة في مدرسة (Y)» (كالنماذج).
    staff=literacy: ملاك محو الأمية يُذكر ← «معلمة على ملاك قسم محو الامية في مدرسة (X)»، «مديرة مدرسة (X) على ملاك…»، «موظفة على ملاك قسمنا»."""
    if ph is not None and category not in CATEGORIES:       # الفئة بعد ما اختيرت: الصيغة العامة
        c = dict(job=(ph("category"), ph("category")), place=True, has_year=True, deputy=False, ref_extra="")
    else:
        c = CATEGORIES[category]
    ref_day = start or date.today()
    if ph is not None:
        name = name or ph("name")
    sir = "السيدة" if female else "السيد"
    mnh = "منحها" if female else "منحه"
    rsd = "رصيدها" if female else "رصيده"
    job = at_place(c["job"][1 if female else 0], place_kind)
    if home and category == "assigned":       # بعد at_place: «مدرسة» في اسم المدرسة الأصلية تبقى كما هي
        role, tie = ("معلمة", "ومكلفة") if female else ("معلم", "ومكلف")
        job = f"{role} على ملاك مدرسة ({home}) {tie} في {'مركز' if place_kind == 'مركز' else 'مدرسة'}"
    lit = staff == "literacy" and category in CATEGORIES
    if lit and category == "teacher":
        job = f"{'معلمة' if female else 'معلم'} على ملاك قسم محو الامية في {'مركز' if place_kind == 'مركز' else 'مدرسة'}"
    elif lit and category == "employee":
        job = "موظفة على ملاك قسمنا" if female else "موظف على ملاك قسمنا"
    if c["place"]:
        if not place:
            if ph is None: raise ValueError("اسم المدرسة/المركز مطلوب لهذه الفئة")
            place = ph("place")
        job += f" ({place})"
    if lit and category == "principal":
        job += " على ملاك قسم محو الامية"
    dur = duration_words(days) if days else ph("days")
    s = (f"استناداً للصلاحيات المخولين بها بموجب قانون محو الامية رقم (23) لسنة 2011 "
         f"والامر الوزاري المرقم ({ministerial_ref(ref_day)}) المتضمن صلاحيات{c['ref_extra']} "
         f"وبناءً على الطلب المقدم من قبل {sir} ({name}) {job} "
         f"تقرر {mnh} اجازة اعتيادية لمدة ({dur})")
    if c["has_year"]:
        s += f" من {rsd} السنوي للعام الدراسي ({academic_year(ref_day)})"
    s += (f" ابتداءً من يوم {day_name(start)} الموافق ({fmt_date(start)})" if start
          else f" ابتداءً من يوم {ph('~start')} الموافق ({ph('start')})")
    if c["deputy"]:
        if not deputy_name:
            if ph is None: raise ValueError("اسم المعاون مطلوب لمدير المدرسة")
            deputy_name = ph("deputy")
        d_sir = "السيدة" if deputy_female else "السيد"
        d_job = "معاونة" if deputy_female else "معاون"
        s += at_place(f" وتخويل {d_sir} ({deputy_name}) {d_job} المدرسة بإدارة شؤون المدرسة خلال مدة الاجازة", place_kind)
    return s + " ."

# ---------- بناء القالب من ملف الورد القديم (مرة واحدة) ----------
def build_template(src=BASE_DOCX, out=LEAVE_TEMPLATE):
    d = docx.Document(str(src))
    P = d.paragraphs
    body = d._body._element
    # 1) حذف النسخة المكررة (الفقرات 24..آخر فقرة قبل sectPr)
    for p in P[24:]:
        body.remove(p._p)
    P = d.paragraphs

    def set_single_run(par, text, run_idx=1):
        keep = par.runs[run_idx]
        for r in list(par.runs):
            if r is not keep._r and r._r is not keep._r:
                par._p.remove(r._r)
        keep.text = text

    # 2) فقرة النص الرئيسية: run واحد يحتفظ بخط وتنسيق الأصل (يحل مشكلة تقطّع النص العربي)
    set_single_run(P[3], "{{ body }}")
    # 3) تاريخ التوقيع: الشهر والسنة فقط (اليوم يُترك فارغاً)
    # الموقّع حسب المدة (مدير القسم أو المدير العام)
    P[10].runs[0].text = "{{ signer_name }}"
    P[11].runs[0].text = "{{ signer_title }}"
    # الفقرة 10 في الملف الأصلي سطر فارغ بخط 1 نقطة: نعطي الاسم نفس تنسيق سطر العنوان حتى يبيّن
    from docx.oxml.ns import qn
    name_r, title_r = P[10].runs[0]._r, P[11].runs[0]._r
    if name_r.find(qn("w:rPr")) is not None:
        name_r.remove(name_r.find(qn("w:rPr")))
    name_r.insert(0, copy.deepcopy(title_r.find(qn("w:rPr"))))
    p12 = P[12]
    runs = p12.runs
    runs[3].text = "{{ sign_month }}"
    runs[5].text = "{{ sign_year }}"
    # 4) قائمة "نسخة منه إلى": فقرة نموذجية واحدة داخل حلقة
    item = P[20]
    set_single_run(item, "{{ c }}", run_idx=0)
    for p in (P[21], P[22]):
        body.remove(p._p)
    start_tag = copy.deepcopy(item._p); end_tag = copy.deepcopy(item._p)
    item._p.addprevious(start_tag); item._p.addnext(end_tag)
    from docx.text.paragraph import Paragraph
    Paragraph(start_tag, item._parent).runs[0].text = "{%p for c in copies %}"
    Paragraph(end_tag, item._parent).runs[0].text = "{%p endfor %}"
    # 5) حرفا "aa" الزائدان في تذييل الملف الأصلي
    for sec in d.sections:
        for ft in (sec.footer, sec.even_page_footer, sec.first_page_footer):
            for p in ft.paragraphs:
                for r in p.runs:
                    if r.text.strip() == "aa":
                        r.text = ""
    # 6) السطر الأخير: خط «ـــ…» واسم الطابع (يُلغى من كل الكتب)
    from core.docx_tools import drop_footer_line
    drop_footer_line(d)
    d.save(str(out))
    return out

# ---------- التعبئة ----------
def render(out_path, **kw):
    tpl = DocxTemplate(str(LEAVE_TEMPLATE))
    issue = kw.get("issue_date") or date.today()
    sname, stitle = signer_for(kw["days"], issue)
    tpl.render({
        "body": build_body(**{k: v for k, v in kw.items() if k != "issue_date"}),
        "sign_month": str(issue.month), "sign_year": str(issue.year),
        "signer_name": sname, "signer_title": stitle,
        "copies": copies_for(kw["category"], kw.get("staff"), kw.get("place_kind") or "مدرسة", kw.get("place") or ""),
    })
    tpl.save(str(out_path))
    # إجازة يوقّعها مدير القسم: نسختان (صفحتان) تُطبعان على ورقة واحدة بخيار «2 pages per sheet»
    if SETTINGS.get("dept_two_copies", True) and kw["days"] <= DEPT_MAX_DAYS:
        from core.docx_tools import duplicate_as_second_page
        duplicate_as_second_page(out_path)
    return out_path

if __name__ == "__main__":
    build_template()
    print("template built")
