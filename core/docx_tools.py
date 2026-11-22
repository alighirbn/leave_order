# -*- coding: utf-8 -*-
"""أدوات على ملف الورد الناتج."""
import copy

import docx
from docx.oxml.ns import qn


def duplicate_as_second_page(path):
    """يكرر محتوى الأمر كاملاً في صفحة ثانية (نسختان من نفس الأمر).
    عند الطباعة بخيار Word «صفحتان لكل ورقة» (2 pages per sheet) تطلع النسختان على ورقة A4 واحدة،
    وكل نسخة بترويستها لأن الترويسة في رأس الصفحة."""
    d = docx.Document(str(path))
    body = d.element.body
    items = [el for el in body if el.tag != qn("w:sectPr")]          # sectPr (إعدادات الصفحة) يبقى في آخر الملف
    if not items:
        return path
    clones = [copy.deepcopy(el) for el in items]
    first_p = next((c for c in clones if c.tag == qn("w:p")), None)
    if first_p is not None:                                         # النسخة الثانية تبدأ بصفحة جديدة
        ppr = first_p.find(qn("w:pPr"))
        if ppr is None:
            ppr = first_p.makeelement(qn("w:pPr"), {})
            first_p.insert(0, ppr)
        if ppr.find(qn("w:pageBreakBefore")) is None:
            ppr.insert(0, ppr.makeelement(qn("w:pageBreakBefore"), {}))
    sect = body.find(qn("w:sectPr"))
    for c in clones:
        if sect is not None:
            sect.addprevious(c)
        else:
            body.append(c)
    d.save(str(path))
    return path


def is_two_copies(path):
    """هل الملف بنسختين (صفحتين) من duplicate_as_second_page؟ — للطباعة «صفحتان لكل ورقة»."""
    d = docx.Document(str(path))
    for p in d.element.body.iter(qn("w:p")):
        ppr = p.find(qn("w:pPr"))
        if ppr is not None and ppr.find(qn("w:pageBreakBefore")) is not None:
            return True
    return False


def _is_blank(p):
    """فقرة فارغة فعلاً: بلا نص ولا صورة/رسم ولا فاصل صفحة ولا إعدادات قسم."""
    if "".join(t.text or "" for t in p.iter(qn("w:t"))).strip():
        return False
    for tag in ("w:drawing", "w:pict", "w:object", "w:sectPr", "w:br"):
        if p.find(".//" + qn(tag)) is not None:
            return False
    ppr = p.find(qn("w:pPr"))
    return not (ppr is not None and ppr.find(qn("w:pageBreakBefore")) is not None)


def compact_blank_lines(path, keep=3, keeps=None):
    """يقلّص كل مجموعة أسطر فارغة متتالية إلى keep أسطر (تبقى مساحة للتوقيع)،
    حتى لا ينزل الأمر لصفحة ثانية — القالب موروث من الإجازة وفيه 6–7 أسطر فارغة قبل التوقيع وقبل «نسخة منه»."""
    d = docx.Document(str(path))
    runs, run = [], []
    for el in list(d.element.body):
        if el.tag == qn("w:p") and _is_blank(el):
            run.append(el); continue
        if run: runs.append(run)
        run = []
    if run: runs.append(run)
    removed, big = 0, 0
    for r in runs:
        k = keep
        if keeps is not None and len(r) > 3:          # المجموعتان الكبيرتان: قبل التوقيع ثم قبل «نسخة منه»
            k = keeps[big % len(keeps)]; big += 1
        for extra in r[k:]:
            extra.getparent().remove(extra); removed += 1
    if removed:
        d.save(str(path))
    return removed


def drop_footer_line(doc):
    """يحذف السطر الأخير الموروث من ملف الورد الأصلي: خط «ـــ…» واسم الطابع «علاء المظفر» (طلب المستخدم 2026-11-22).
    إذا كانت الفقرة تحمل فاصل مقطع (sectPr) تُفرَّغ بدل الحذف حتى لا يتغير إعداد الصفحة. يرجع عدد الفقرات المعالجة."""
    import re
    from docx.oxml.ns import qn
    n = 0
    for p in list(doc.paragraphs):
        t = p.text.strip()
        if t and ("علاء المظفر" in t or re.fullmatch(r"[ـ_\-\s]{20,}", t)):
            if p._p.find(qn("w:pPr")) is not None and p._p.find(qn("w:pPr")).find(qn("w:sectPr")) is not None:
                for r in list(p.runs): r._r.getparent().remove(r._r)
            else:
                p._p.getparent().remove(p._p)
            n += 1
    return n
