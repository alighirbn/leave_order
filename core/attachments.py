# -*- coding: utf-8 -*-
"""مرفقات الكتاب في نفس ملف الورد (عدم تعارض، طلب المستخدم 2026-11-24):
«عند الطباعة تطبع 3 نسخ من الأمر ونسخة طلب ونسخة تعهد خطي».

- الكتاب يتكرر print_copies مرات، كل نسخة بصفحة (فاصل صفحة w:br وليس pageBreakBefore،
  لأن docx_tools.is_two_copies يعتبر pageBreakBefore «نسختين على ورقة» فيطبع صفحتين لكل ورقة).
- بعده مقطع (section) جديد بلا ترويسة ولا إطار: طلب الموظف، ثم تعهده الخطي بصفحة ثانية.
  الطلب والتعهد يكتبهما الموظف لا القسم، فلا يحملان ترويسة المديرية.
الفقرات تُنسخ من فقرات الكتاب نفسه (العنوان، «م /»، النص، التوقيع) فتبقى الخطوط والاتجاه كما في القالب."""
import copy
from datetime import date

import docx
from docx.oxml.ns import qn
from docx.section import Section
from docx.shared import Cm

from core.admin_orders import g, ref_by_date

# الموظف في التعهد: «الموظفة على ملاك الجهاز التنفيذي / قسم محو الأمية»
PLEDGE_STAFF = {"literacy": "على ملاك الجهاز التنفيذي / قسم محو الأمية",
                "general": "على ملاك المديرية العامة للتربية في النجف الاشرف",
                "contract": "بصفة (عقد) في قسم محو الأمية"}
BLANK_ID = "(                    )"
BLANK_DATE = "    /     /         "


def spaced_date(d):
    """24/11/2026 متصلاً: بالمسافات («24 / 11 / 2026») يقطعه Word بين سطرين ويخلط ترتيبه داخل النص العربي."""
    if isinstance(d, date):
        return f"{d.day}/{d.month}/{d.year}"
    return str(d or BLANK_DATE)


def _text(p):
    return "".join(t.text or "" for t in p.iter(qn("w:t")))


def _set_text(p, text):
    """run جديد بتنسيق أول run فيه نص (لا يُنسخ أي رسم: فقرة العنوان بالقالب تحمل شعاراً مثبتاً)، ويحذف ما عداه."""
    runs = p.findall(qn("w:r"))
    src = next((r for r in runs if r.find(qn("w:t")) is not None and (r.find(qn("w:t")).text or "").strip()), None)
    rpr = src.find(qn("w:rPr")) if src is not None else None
    for el in list(p):
        if el.tag != qn("w:pPr"):                       # runs، رسوم، علامات تصحيح… كلها تُحذف
            p.remove(el)
    r = p.makeelement(qn("w:r"), {})
    if rpr is not None:
        r.append(copy.deepcopy(rpr))
    p.append(r)
    t = r.makeelement(qn("w:t"), {})
    t.text = text
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    r.append(t)
    return p


def _page_break_first(p):
    """فاصل صفحة قبل الفقرة (run فيه w:br type=page في أولها)."""
    r = p.makeelement(qn("w:r"), {})
    br = r.makeelement(qn("w:br"), {qn("w:type"): "page"})
    r.append(br)
    ppr = p.find(qn("w:pPr"))
    if ppr is not None:
        ppr.addnext(r)
    else:
        p.insert(0, r)


def _models(body):
    """فقرات الكتاب التي تُنسخ أشكالها: العنوان، «م /»، النص، سطر فارغ، التوقيع، سطر النسخ."""
    ps = [el for el in body if el.tag == qn("w:p")]
    texts = [_text(p).strip() for p in ps]
    heading, subject = ps[0], ps[1]
    body_p = next(p for p, t in zip(ps, texts) if len(t) > 80)                  # فقرة النص (طويلة)
    blank = next(p for p, t in zip(ps, texts) if not t and p.find(".//" + qn("w:sectPr")) is None)
    signer = next(p for p, t in zip(ps, texts) if t.startswith("مدير") or t.startswith("المدير"))
    copy_line = next((p for p, t in zip(ps, texts) if t.startswith("نسخة منه")), body_p)
    return heading, subject, body_p, blank, signer, copy_line


LEFT_INDENT = 4800      # twips (~8.5 سم من اليمين): كتلة «التوقيع/الاسم/التاريخ» في النصف الأيسر (توقيع الكتاب 5386)


LINE_15 = "360"         # تباعد 1.5 سطر (240 = مفرد)


def _clone(model, text, plain=False, indent=None, line=None):
    """نسخة من فقرة الكتاب بنص جديد (نفس الخط والحجم والاتجاه).
    plain: سطر بلا مسافة بداية ولا ضبط (يبدأ من اليمين كسطر عربي عادي) — أسطر «التوقيع :-» و«الاسم :-»."""
    p = _set_text(copy.deepcopy(model), text)
    ppr = p.find(qn("w:pPr"))
    if ppr is not None:
        drop = ("w:pageBreakBefore", "w:sectPr") + (("w:ind", "w:jc") if plain else ())
        for tag in drop:
            for el in ppr.findall(qn(tag)):
                ppr.remove(el)
    if line and ppr is not None:
        for el in ppr.findall(qn("w:spacing")):
            ppr.remove(el)
        sp = ppr.makeelement(qn("w:spacing"), {qn("w:after"): "0", qn("w:line"): line, qn("w:lineRule"): "auto"})
        st = ppr.find(qn("w:pStyle"))
        if st is not None: st.addnext(sp)
        else: ppr.insert(0, sp)
    if indent:          # مسافة من بداية السطر (اليمين): النص يبقى من اليمين لليسار والأسطر متحاذية
        ind = ppr.makeelement(qn("w:ind"), {qn("w:firstLine"): str(indent)})
        after = ppr.find(qn("w:spacing"))
        anchor = after if after is not None else ppr.find(qn("w:pStyle"))
        if anchor is not None: anchor.addnext(ind)
        else: ppr.insert(0, ind)
    return p


def request_page(ans, female):
    """طلب الموظف (كليشة المستخدم)."""
    name = ans["person"]["name"]
    return [
        ("heading", "السيد مدير قسم محو الأمية المحترم"),
        ("subject", "م / عدم تعارض"),
        ("blank", ""), ("blank", ""), ("blank", ""),
        ("body", f"أرجو التفضل بالموافقة على تزويدي بكتاب (عدم تعارض)، كونه يُعدّ من المتطلبات اللازمة لاحتساب شهادة "
                 f"{ans['degree']}، علماً أنني قد أكملت {ans['study_type']} في {ans['university']}، "
                 f"ولا يوجد أي تعارض بين الدوام الرسمي ودراستي."),
        ("body", "ولكم الأمر مع التقدير."),
        ("blank", ""), ("blank", ""), ("blank", ""), ("blank", ""), ("blank", ""), ("blank", ""),
        ("signer", "مقدم الطلب"),
        ("signer", name),
    ]


def pledge_page(ans, female, issue, certifier):
    """التعهد الخطي ومصادقة الحقوقي (كليشة المستخدم، بصيغة المذكر/المؤنث)."""
    name = ans["person"]["name"]
    staff = PLEDGE_STAFF.get(ans.get("staff") or "literacy", PLEDGE_STAFF["literacy"])
    nid = f"({ans['national_id']})" if ans.get("national_id") else BLANK_ID
    idd = spaced_date(ans.get("id_date")) if ans.get("id_date") else BLANK_DATE
    when = spaced_date(issue)
    G = lambda t: g(t, female)
    return [
        ("heading", "إلى / السيد مدير قسم محو الأمية المحترم"),
        ("subject", "م / تعهد خطي"),
        ("blank", ""),               # الأسطر الفارغة محسوبة: التعهد مع «تصديق التوقيع» صفحة واحدة (المجموع 5 صفحات)
        # نص المستخدم 2026-11-28 (بدل كليشة 2026-11-24)
        ("body", G(f"أنا [الموقع/الموقعة] أدناه ({name})، [الموظف/الموظفة] {staff}، أتعهد وأقرّ بكامل أهليتي القانونية، "
                   f"بأنني قد أكملت دراستي الجامعية ({ans['study_type']}) في {ans['university']}، وحصلت على شهادة {ans['degree']}، "
                   f"وأتعهد بأنه لم يحصل أي تعارض بين أوقات دوامي الرسمي وأوقات دراستي الجامعية المذكورة آنفاً، "
                   f"وفي حال ثبوت خلاف ذلك، أتحمل كافة التبعات القانونية والإدارية والمالية المترتبة على ذلك.")),
        ("blank", ""),
        ("left", "التوقيع:"),
        ("left", f"الاسم: {name}"),
        ("left", f"التاريخ: {when}"),
        ("blank", ""), ("blank", ""),        # بلا عنوان «تصديق التوقيع» (طلب المستخدم 2026-11-28)
        ("body", G(f"أصادق على صحة توقيع [السيد/السيدة] ({name})، [المعرف/المعرفة] بموجب البطاقة الوطنية الموحدة المرقمة {nid}، "
                   f"والصادرة بتاريخ ({idd})، وذلك بعد تلاوة مندرجات هذا التعهد [عليه/عليها]، [وإقراره/وإقرارها] بمضمونه، "
                   f"[وتوقيعه/وتوقيعها] عليه أمامي، وعليه جرى التصديق بتاريخ {when}.")),
        ("blank", ""), ("blank", ""),
        ("signer", certifier[0]),
        ("signer", certifier[1]),
        ("signer", when),
    ]


def add_attachments(path, clause, ans, issue):
    d = docx.Document(str(path))
    body = d.element.body
    sect = body.find(qn("w:sectPr"))
    letter = [el for el in body if el.tag != qn("w:sectPr")]
    heading, subject, body_p, _, signer, _ = _models(body)
    female = (ans["person"].get("gender") == "f")

    # 1) نسخ الكتاب (كل نسخة بصفحة)
    for _ in range(int(clause.get("print_copies", 1)) - 1):
        clones = [copy.deepcopy(el) for el in letter]
        first = next(c for c in clones if c.tag == qn("w:p"))
        _page_break_first(first)
        for c in clones:
            sect.addprevious(c)

    pages = []
    if "request" in clause.get("attachments", []):
        pages.append(request_page(ans, female))
    if "pledge" in clause.get("attachments", []):
        cert = ("الحقوقي", ref_by_date("legal_officers", issue) or "")
        pages.append(pledge_page(ans, female, issue, cert))
    if not pages:
        d.save(str(path)); return path

    # 2) مقطع جديد بلا ترويسة: آخر فقرة من الكتاب تحمل إعدادات مقطع الكتاب (بترويسته)
    last_p = [el for el in body if el.tag == qn("w:p")][-1]
    ppr = last_p.find(qn("w:pPr"))
    if ppr is None:
        ppr = last_p.makeelement(qn("w:pPr"), {}); last_p.insert(0, ppr)
    ppr.append(copy.deepcopy(sect))
    for ref in sect.findall(qn("w:headerReference")) + sect.findall(qn("w:footerReference")):
        sect.remove(ref)
    for b in sect.findall(qn("w:pgBorders")):
        sect.remove(b)
    new = Section(sect, d.part)
    for hf in (new.header, new.even_page_header, new.first_page_header,
               new.footer, new.even_page_footer, new.first_page_footer):
        hf.is_linked_to_previous = False                     # ترويسة فارغة بدل وراثة ترويسة المديرية
    new.top_margin = Cm(4)
    new.bottom_margin = Cm(2.5)
    new.header_distance = Cm(1.2)

    # السطر الفارغ من فقرة النص (بخطها 16): أسطر القالب الفارغة بخط 2 نقطة فلا تعطي مسافة
    model = {"heading": heading, "subject": subject, "body": body_p, "blank": body_p, "signer": signer, "start": body_p, "left": body_p}
    for i, page in enumerate(pages):
        first = True
        for kind, text in page:
            p = _clone(model[kind], text, plain=kind in ("start", "blank", "left"), indent=LEFT_INDENT if kind == "left" else None,
                       line=LINE_15 if kind in ("body", "left") else None)
            if first and i > 0:
                _page_break_first(p)
            first = False
            sect.addprevious(p)
    d.save(str(path))
    return path
