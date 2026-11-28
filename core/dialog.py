# -*- coding: utf-8 -*-
"""حوار الأوامر الجديدة (تكليف، نقل، نصاب، انفكاك…). يعتمد على say/listen/ask/confirm الموجودة في Assistant،
فيعمل بالصوت وبالكتابة بنفس الكود."""
import csv, json, re, sys
from datetime import date, datetime
from pathlib import Path

from core.parsers import Parsed, NameIndex, parse_command, parse_date, parse_ref, is_skip, parse_days, parse_gender, norm, retry, loose_command, _DIG, parse_year, parse_national_id
import core.admin_orders as O
from core import balance as BAL
from core.router import route
from core.choices import nums, pick_num, menu_parser
from core.spelling import fix_taa, build_vocab
from core.arabic_io import P
from core.constants import (
    BACK, CANCEL, HINT_YN, HINT_DAYS, HINT_DATE, HINT_G, HINT_KIND, HINT_SIGN, HINT_TYPE, TYPE_Q,
)
from core.paths import OUTPUT
from core.data import place_rows, add_place, update_data, save_data, load_data, mark_manual, ADDED

EDIT = "__edit__"           # خيار «تعديل حقل» في المعاينة
PREVIEW_MENU = "   1) اعتماد وحفظ    2) رجوع للتعديل    3) إلغاء    4) تعديل حقل"
PREVIEW_SAY = "قل اعتماد للحفظ، أو رجوع للتعديل، أو تعديل حقل، أو إلغاء."
# أسماء مختصرة للحقول في قائمة «تعديل حقل» (أوامر + إجازة اعتيادية)
FIELD_LABELS = {
    "person": "الاسم", "name": "الاسم", "gender": "الجنس", "job_desc": "الوصف الوظيفي", "staff": "جهة الملاك",
    "leave_type": "نوع الإجازة", "after": "بعد ماذا", "specialty": "الاختصاص", "prev_ref": "رقم الأمر السابق",
    "prev_content": "مضمون الأمر السابق", "hospital": "المستشفى", "letter_from": "جهة الكتاب", "letter_ref": "رقم الكتاب",
    "letter_content": "مضمون الكتاب", "st_text": "نص البيان", "st_ref": "رقم البيان", "free_basis": "سبب الأمر",
    "requester": "مقدم الطلب", "role": "المهمة", "from_place": "من مكان", "to_place": "إلى مكان",
    "keep_place": "مكان بقاء النصاب", "home_place": "الدوام الأصلي", "days": "عدد الأيام", "which_days": "الأيام",
    "leave_days": "مدة الإجازة", "from_date": "تاريخ بداية الإجازة", "work_place": "مكان الدوام", "rel_date": "تاريخ الانفكاك",
    "start_date": "تاريخ المباشرة", "note": "عبارة إضافية", "signer": "الموقّع",
    "endorse_type": "نوع التأييد", "referral_type": "نوع الإحالة", "retire_doc": "كتاب التقاعد", "grade": "الدرجة", "stage": "المرحلة", "decision_ref": "رقم قرار اللجنة", "reward_days": "المكافأة التقاعدية", "summer_pay": "رواتب العطلة الصيفية", "to_party": "الجهة المرسل إليها", "purpose": "الغرض", "guaranteed": "المكفول",
    "first_start": "المباشرة لأول مرة", "salary": "الراتب الاسمي", "salary_net": "الراتب الصافي", "salary_total": "الراتب الكلي",
    "job_title": "العنوان الوظيفي", "home_school": "المدرسة الأصلية", "year_from": "من عام", "year_to": "لغاية عام", "university": "الجامعة", "study_type": "نوع الدراسة",
    "degree": "الشهادة", "national_id": "رقم البطاقة الوطنية", "id_date": "تاريخ إصدار البطاقة",
    "basis_by": "الاستناد", "note_place": "مكان المذكرة", "others": "موظفون آخرون بنفس الأمر",
    "category": "الفئة", "place": "المدرسة", "start": "تاريخ البداية", "deputy": "المعاون", "deputy_gender": "جنس المعاون",
}
# عند تغيير الاسم من المعاينة: الحقول التابعة للشخص تُسأل من جديد
# (from_place/work_place يُقترح فيهما مكان الشخص المحفوظ، فلا يبقى مكان الشخص السابق)
PERSON_DEPENDENTS = {"person": ("gender", "job_desc", "staff", "specialty", "from_place", "work_place", "note_place", "job_title", "grade", "stage", "national_id", "id_date", "home_school", "first_start"),
                     "name": ("gender", "category", "staff", "place", "home_school"),
                     "deputy": ("deputy_gender",)}


# ---------------- قراءة الإدخالات قبل الاعتماد (يراجعها المستخدم مع الأوليات) ----------------
READBACK_INTRO = "قبل الاعتماد، راجع الإدخالات مع الأوليات."
READBACK_SKIP = {"gender", "deputy_gender", "job_desc", "specialty", "signer"}   # من بيانات الشخص لا من الأوليات
_DIGIT_WORDS = ["صفر", "واحد", "اثنان", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة"]
_DATE_RE = re.compile(r"(?<!\d)(\d{1,2})/(\d{1,2})/(\d{4})(?!\d)")


def spoken_dates(s):
    """«20/10/2026» ← «20 تشرين الأول 2026» (الصوت يقرأ الشارحات أرقاماً متلاصقة)."""
    from core.parsers import MONTHS
    return _DATE_RE.sub(lambda m: f"{int(m[1])} {MONTHS[int(m[2])][0]} {m[3]}" if 1 <= int(m[2]) <= 12 else m[0], s)


def spell_digits(s):
    """«52608» ← «خمسة اثنان ستة صفر ثمانية»: الرقم الطويل يُسمع رقماً رقماً فيظهر الناقص (2608)."""
    s = re.sub(r"\d+", lambda m: " ".join(_DIGIT_WORDS[int(c)] for c in m.group()), s)
    return re.sub(r"\s*/\s*", " شارحة ", s).strip()


def readback(items):
    """[(حقل، القيمة المعروضة)] ← (نص للعرض، نص للقراءة). أرقام الكتب والبطاقة رقماً رقماً، والتواريخ بأسماء الأشهر."""
    shown, spoken = [READBACK_INTRO], [READBACK_INTRO]
    for k, v in items:
        lab = FIELD_LABELS.get(k, k)
        shown.append(f"• {lab}: {v}")
        if k in TYPED_Q or k == "national_id":
            num, sep, rest = v.partition(" في ")
            sv = spell_digits(num) + (f"، بتاريخ {spoken_dates(rest)}" if sep else "")
        else:
            sv = spoken_dates(v)
        spoken.append(f"{lab}، {sv}.")
    return "\n".join(shown), " ".join(spoken)


def readback_items(A):
    """الإجابات التي أدخلها المستخدم (لا المعتمدة تلقائياً ولا المتخطاة) بترتيب إدخالها."""
    return [(k, r.display) for k, r in A.items()
            if isinstance(r, Parsed) and not r.auto and k not in READBACK_SKIP
            and r.value not in (None, "") and (r.display or "").strip()]


def preview_pick(t):
    """جواب المعاينة ← "approve" | BACK | CANCEL | EDIT | None (غير مفهوم)."""
    k = pick_num(t or "", 4)
    if k:
        return {1: "approve", 2: BACK, 3: CANCEL, 4: EDIT}[k]
    n = norm(t or "")
    if n.startswith("تعديل") or n.startswith("عدل") or "حقل" in n.split():
        return EDIT
    cmd = loose_command(t or "", ["approve", "yes", "back", "cancel", "repeat"])
    if cmd in ("approve", "yes"):
        return "approve"
    if cmd in (BACK, CANCEL):
        return cmd
    return None


# ---------------- حفظ الإجابات (لـ «أمر مشابه» من الأرشيف) ----------------
ANSWERS_LOG = "archive.jsonl"


def _enc(v):
    if isinstance(v, date): return {"__date": v.isoformat()}
    if isinstance(v, dict): return {k: _enc(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)): return [_enc(x) for x in v]
    if v is None or isinstance(v, (str, int, float, bool)): return v
    return str(v)


def _dec(v):
    if isinstance(v, dict):
        if set(v) == {"__date"}: return date.fromisoformat(v["__date"])
        return {k: _dec(x) for k, x in v.items()}
    if isinstance(v, list): return [_dec(x) for x in v]
    return v


def log_answers(path, kind, ids, A):
    """سطر JSON لكل أمر محفوظ: الملف والنوع والإجابات (القيمة + النص المعروض)."""
    rec = {"time": f"{datetime.now():%Y-%m-%d %H:%M}", "file": path.name, "kind": kind, "ids": ids or [],
           "answers": {k: {"v": _enc(r.value), "d": r.display} for k, r in A.items() if isinstance(r, Parsed)}}
    with open(path.parent / ANSWERS_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def read_answers(folder):
    """{اسم الملف: السجل} من archive.jsonl."""
    out, p = {}, folder / ANSWERS_LOG
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
                out[rec["file"]] = rec
            except (ValueError, KeyError):
                continue
    return out


def answers_from(rec):
    """السجل ← إجابات Parsed جاهزة للحوار."""
    return {k: Parsed("ok", _dec(x.get("v")), x.get("d", "")) for k, x in (rec.get("answers") or {}).items()}

QUESTIONS = {
    "person": "ما اسم صاحب الأمر؟",
    "job_desc": "ما [وصفه/وصفها] الوظيفي؟ مثال: [معلم/معلمة] على ملاك مدرسة كذا. أو قل كتابة لتكتبه.",
    "specialty": "ما [اختصاصه/اختصاصها]؟",
    "to_place": "إلى أي مدرسة أو مركز؟",
    "from_place": "من أي مدرسة أو مركز؟",
    "keep_place": "في أي مدرسة يبقى [نصابه/نصابها]؟",
    "home_place": "أين [دوامه/دوامها] الأصلي بنصاب كامل؟",
    "days": "كم يوماً في الأسبوع؟",
    "which_days": "أي الأيام؟ مثال: الجمعة والسبت.",
    "prev_content": "ماذا تضمن الأمر السابق؟ مثال: تكليف، أو إجازة اعتيادية.",
    "letter_from": "من أي جهة الكتاب؟",
    "letter_content": "ماذا تضمن الكتاب؟",
    "role": "ما المهمة؟ مثال: مدير، أو معاون.",
    "requester": "من مقدم الطلب؟ الاسم والوصف. أو قل كتابة.",
    "st_text": "ما نص البيان؟ مثال: بيان تعليق مركز كذا. أو قل كتابة.",
    "free_basis": "ما سبب أو أساس الأمر؟ مثال: نظراً لإحالة السيدة فلانة إلى التقاعد. أو قل كتابة.",
    "note": "هل تضيف عبارة في نهاية الفقرة؟",
    "rel_date": "في أي تاريخ [انفك/انفكت]؟",
    "hospital": "ما اسم المستشفى أو الجهة الصحية؟ مثال: مستشفى الحكيم العام.",
    "work_place": "في أي مدرسة أو مركز [يداوم/تداوم]؟ (لنسخة الإدارة)",
    "leave_days": "كم يوماً مدة الإجازة؟",
    "leave_type": "ما نوع الإجازة المقطوعة؟",
    "after": "الانفكاك والمباشرة بعد ماذا؟",
    "from_date": "من أي تاريخ تبدأ الإجازة؟",
    "start_date": "في أي تاريخ [باشر/باشرت]؟",
    "endorse_type": "ما نوع التأييد؟",
    "referral_type": "إلى أين الإحالة؟",
    "retire_doc": "أي كتاب من معاملة التقاعد؟",
    "grade": "في أي درجة وظيفية؟ مثال: الخامسة.",
    "stage": "وأي مرحلة؟ مثال: الثالثة.",
    "reward_days": "كم المكافأة التقاعدية بالأيام؟ مثال: 180.",
    "summer_pay": "هل تُصرف رواتب العطلة الصيفية؟",
    "to_party": "إلى أي جهة يُرسل التأييد؟",
    "purpose": "ما الغرض من التأييد؟",
    "guaranteed": "ما اسم المكفول؟",
    "first_start": "متى [باشر/باشرت] بالوظيفة لأول مرة؟",
    "salary": "كم الراتب الاسمي؟",
    "salary_net": "كم الراتب الصافي؟",
    "salary_total": "كم الراتب الكلي؟",
    # عدم تعارض
    "job_title": "ما [عنوانه/عنوانها] الوظيفي؟ مثال: معلم ثاني.",
    "year_from": "[دوامه/دوامها] في الجامعة للفترة من أي عام؟ مثال: 2022.",
    "year_to": "ولغاية أي عام؟",
    "university": "في أي جامعة [درس/درست]؟",
    "study_type": "ما نوع الدراسة؟",
    "degree": "ما الشهادة التي [حصل/حصلت] عليها؟",
    "national_id": "ما رقم البطاقة الوطنية الموحدة؟ (للتعهد الخطي)",
    "id_date": "ما تاريخ إصدار البطاقة الوطنية؟",
    "basis_by": "على ماذا يستند الأمر؟",
    "note_place": "مذكرة مدير أي مدرسة أو مركز؟",
    "home_school": "ما المدرسة الأصلية التي [كُلّف/كُلّفت] منها؟ (تُذكر بالوصف ولسجلاتها ورصيد الإجازات)",
}
TYPED_Q = {  # أرقام الكتب: سؤالان قصيران (العدد ثم «وما تاريخه؟») بالصوت أو الكتابة؛ «44113 في 20/10/2026» دفعة واحدة مقبولة
    "prev_ref": "ما رقم الأمر السابق؟",
    "letter_ref": "ما رقم الكتاب؟",
    "st_ref": "ما رقم البيان؟",
    "decision_ref": "ما رقم قرار اللجنة الاستئنافية؟",
}
REF_DATE_Q = "وما تاريخه؟"
SKIP_TIP = " (أو قل: تخطي)"     # السؤال الاختياري: «تخطي»، «0»، «بدون»، «ماكو»… (parsers.is_skip)
HINT_REF = "44113 في 20/10/2026"
SAVED_LISTS = {"to_party": "parties", "purpose": "purposes", "university": "universities", "home_school": "home_schools"}   # حقل ← قائمة محفوظة في data.json
SAVED_WHAT = {"to_party": "الجهة", "purpose": "الغرض", "university": "الجامعة", "home_school": "المدرسة"}
PERSON_SAVED = {"job_title", "grade", "stage", "first_start"}     # يُحفظ مع الشخص ويُقترح للتأكيد في الأمر التالي (مثل الاختصاص)
# قوائم اختيار: (العنوان، جذور الكلمة بعد norm). غير ذلك يُكتب حراً
CHOICES = {
    "study_type": [("الدراسة المسائية", ("مسائ",)), ("الدراسة الصباحية", ("صباح",))],
    "summer_pay": [("نعم", ("نعم", "صرف", "تصرف")), ("لا", ("كلا", "بدون", "ماكو"))],
    "degree": [("البكالوريوس", ("بكالوري", "بكلوري", "بكالري")), ("الدبلوم", ("دبلوم",)),
               ("الماجستير", ("ماجست",)), ("الدكتوراه", ("دكتورا", "دكتوره"))],
}
ORDINALS = ["الأولى", "الثانية", "الثالثة", "الرابعة", "الخامسة", "السادسة", "السابعة", "الثامنة", "التاسعة", "العاشرة"]


def parse_ordinal(text):
    """الدرجة/المرحلة: «5» أو «خمسة» أو «الخامسه» أو «خامسة» ← «الخامسة» (1..10)؛ غير ذلك كما قيل."""
    from core.parsers import spoken_int
    s = re.sub(r"\s+", " ", text).strip(" .،()")
    if not s: return retry("ما سمعت. أعد من فضلك.")
    n = norm(s)
    for w in ("الدرجه", "درجه", "المرحله", "مرحله"):
        n = n.replace(w, " ")
    n = " ".join(n.split())
    for i, o in enumerate(ORDINALS):
        k = norm(o)
        if n in (k, k[2:]): return Parsed("ok", o, o)       # «الخامسه» أو «خامسة» (norm يوحّد ة/ه)
    v = spoken_int(n) if n else None
    if v and 1 <= v <= 10: return Parsed("ok", ORDINALS[v - 1], ORDINALS[v - 1])
    return Parsed("ok", s, s)


def needs_home(person, staff=None, job=None):
    """المكلف من المديرية العامة (كادر تعليمي لا إداري): يُذكر ملاك مدرسته الأصلية بالوصف، فتُسأل إن لم تكن معروفة."""
    staff = staff if staff is not None else (person or {}).get("staff")
    job = job if job is not None else (person or {}).get("job_desc", "")
    return staff == "general" and O.is_teaching(job, (person or {}).get("position", ""))


CLEAR = "__clear__"
GROUP_WORDS = {"جماعي", "جماعيه", "موظفين", "لموظفين", "معلمين", "لمعلمين", "اكثر", "لاكثر"}   # «انفكاك جماعي»، «لأكثر من موظف»
PARTIES_SHOWN = 15            # كم جهة محفوظة تُعرض مرقّمة في سؤال «إلى أي جهة؟» (الباقي يُطابق بالكلام)
ORDER = ["person", "job_desc", "staff", "others", "basis_by", "note_place", "leave_type", "after", "endorse_type", "referral_type", "retire_doc", "to_party", "purpose", "guaranteed", "first_start",
         "salary", "salary_net", "salary_total", "job_title", "grade", "stage", "decision_ref", "year_from", "year_to", "university", "study_type", "degree",
         "national_id", "id_date", "specialty", "prev_ref", "prev_content", "hospital", "letter_from", "letter_ref",
         "letter_content", "st_text", "st_ref", "free_basis", "requester", "role", "from_place", "to_place",
         "home_place", "days", "which_days", "keep_place", "leave_days", "from_date", "rel_date", "reward_days", "summer_pay", "start_date",
         "work_place", "note"]
# keep_place بعد الأيام (كنص الأمر: «بواقع يومين (…) مع بقاء نصابه في …»)، و work_place بعد التواريخ (لسطر نسخة الإدارة فقط)
PLACE_KEYS = {"to_place", "from_place", "keep_place", "home_place", "work_place", "note_place"}
SUGGEST_PLACE = {"work_place", "from_place", "note_place"}     # يُقترح فيها مكان الدوام المحفوظ مع الشخص
DATE_KEYS = {"rel_date", "start_date", "from_date", "first_start", "id_date"}
OLD_DATE_KEYS = {"first_start", "id_date"}       # تاريخ قديم طبيعي (مباشرة 2013): لا يُسأل «بعيد عن اليوم؟»
STAFF = [("ملاك قسم محو الامية", "literacy"), ("ملاك المديرية العامة (مكلف في القسم أو المدارس أو المراكز)", "general"),
         ("موظف عقد", "contract")]
STAFF_LABEL = {"literacy": "ملاك قسم محو الامية", "general": "ملاك المديرية العامة", "contract": "عقد"}
def _type_menu():
    """قائمة الأنواع بمجموعات spec «menu» (الإجازات، التكليف…): [(عنوان المجموعة, [(id, عنوان)…])…].
    مقطع جديد غير مذكور في «menu» يظهر في مجموعة «أخرى» بالآخر (فإضافة نوع = spec فقط)."""
    titles = {"leave": "اجازة اعتيادية", **{cid: c["title"] for cid, c in O.SPEC["clauses"].items()}}
    groups, seen = [], set()
    for g in O.SPEC.get("menu", []):
        items = [(i, titles[i]) for i in g["ids"] if i in titles and i not in seen]
        seen.update(i for i, _ in items)
        if items: groups.append((g["title"], items))
    rest = [(i, t) for i, t in titles.items() if i not in seen]
    if rest: groups.append(("أخرى", rest))
    return groups


TYPE_GROUPS = _type_menu()
TYPE_MENU = [it for _, items in TYPE_GROUPS for it in items]
GROUP_MARK = "▪"           # سطر عنوان مجموعة في قائمة الأنواع (الويب يجعله عنواناً فوق أزرارها)
SIGNERS = {"dept": "مدير القسم", "dg": "المدير العام", "dg_acting": "بالوكالة"}


def parse_kind(text):
    n = norm(text)
    if "مركز" in n: return Parsed("ok", "مركز", "مركز")
    if "مدرس" in n: return Parsed("ok", "مدرسة", "مدرسة")
    if "ديوان" in n or "مديري" in n: return Parsed("ok", "ديوان", "ديوان/مديرية")
    if "قسم" in n or "شعبه" in n or "وحده" in n: return Parsed("ok", "قسم", "قسم")
    if "جهه" in n or "اخري" in n: return Parsed("ok", "جهة", "جهة أخرى")
    return retry("قل: مدرسة، مركز، قسم، ديوان، أو جهة أخرى.")


def female_in(A):
    """جنس صاحب الأمر من الإجابات الحالية: True/False، أو None إذا بعد ما معروف."""
    row = A["person"].value if "person" in A else A["name"].value if "name" in A else None
    g = (row or {}).get("gender") if isinstance(row, dict) else None
    if g in ("m", "f"): return g == "f"
    if "gender" in A and isinstance(A["gender"], Parsed): return bool(A["gender"].value)
    return None


def gq(text, A):
    """سؤال بصيغة [مذكر/مؤنث] ← بجنس صاحب الأمر (المذكر إذا بعد ما معروف)."""
    return O.g(text, bool(female_in(A)))


_PLACE_IN_TEXT = re.compile(r"(?:مدرسة|مدرسه|مركز)\s*\([^)]*\)")


def moved_job_desc(job, old, new):
    """الوصف الوظيفي بعد الانتقال: يستبدل المكان القديم بمكان المباشرة.
    أولاً المكان القديم نفسه (من انفك منه)، وإلا آخر «مدرسة/مركز (…)» في الوصف؛ وإن لم يوجد مكان يبقى كما هو."""
    if not job or not new or not new.get("name"):
        return job
    new_t = O.place_text(new)
    if old and old.get("name"):
        nm = re.escape(old["name"])
        for pat in (r"(?:(?:مدرسة|مدرسه|مركز)\s*)?\(\s*" + nm + r"\s*\)",       # «مدرسة (X)»
                    r"(?:(?:مدرسة|مدرسه|مركز)\s+)?" + nm):                          # «مدرسة X» بدون أقواس
            if re.search(pat, job):
                return re.sub(pat, lambda m: new_t, job, count=1)
    found = list(_PLACE_IN_TEXT.finditer(job))
    if found:
        m = found[-1]
        return job[:m.start()] + new_t + job[m.end():]
    return job


def parse_basis_by(text):
    """«على ماذا يستند الأمر؟» ← request | supervisor_note | manager_note | supervisor_request (عبارات النماذج)."""
    n = norm(text or "")
    w = set(n.split())
    mgr = any(x.startswith(("مدير", "المدير")) for x in w)
    sup = any("مشرف" in x for x in w)
    ask = any(x.startswith(("طلب", "الطلب")) for x in w)
    if mgr and not sup: return Parsed("ok", "manager_note", O.SPEC["basis_choice"]["manager_note"])
    if sup and ask and "مذكره" not in w: return Parsed("ok", "supervisor_request", O.SPEC["basis_choice"]["supervisor_request"])
    if sup: return Parsed("ok", "supervisor_note", O.SPEC["basis_choice"]["supervisor_note"])
    if ask or w & {"الموظف", "الموظفه", "نفسه", "نفسها", "المعلم", "المعلمه"}:
        return Parsed("ok", "request", O.SPEC["basis_choice"]["request"])
    return retry("اختر رقماً: " + "، ".join(f"{i} {lab}" for i, lab in enumerate(O.SPEC["basis_choice"].values(), 1)) + ".")


def kind_by_name(name):
    """نوع المكان الجديد من أول كلمة في اسمه (شعبة ← جهة، قسم ← قسم، ديوان/مديرية ← ديوان)، وإلا ""."""
    w = (norm(name or "").split() or [""])[0]
    w = w[2:] if w.startswith("ال") else w
    return {"شعبه": "جهة", "قسم": "قسم", "ديوان": "ديوان", "مديريه": "ديوان"}.get(w, "")


def parse_staff(text):
    n = norm(text)
    if "عقد" in n or "عقود" in n: return Parsed("ok", "contract", STAFF_LABEL["contract"])
    if "مديري" in n or "عامه" in n or "موارد" in n: return Parsed("ok", "general", STAFF_LABEL["general"])
    if "محو" in n or "قسم" in n: return Parsed("ok", "literacy", STAFF_LABEL["literacy"])
    return retry("قل: ملاك قسم محو الامية، ملاك المديرية العامة، أو عقد.")


def guess_staff(job_desc):
    """تخمين جهة الملاك من الوصف الوظيفي (للاقتراح فقط، والمستخدم يؤكد)."""
    n = norm(job_desc or "")
    if "عقد" in n or "عقود" in n: return "contract"
    if "مديريت" in n or "مديريه" in n: return "general"
    if "ملاك قسم" in n or "ملاك محو" in n or "قسمنا" in n or "الجهاز التنفيذي" in n: return "literacy"
    return None


def parse_signer(text):
    n = norm(text)
    if "وكاله" in n or n.startswith("ء"): return Parsed("ok", "dg_acting", "بالوكالة")
    if "عام" in n or "مدير عام" in n: return Parsed("ok", "dg", "المدير العام")
    if "قسم" in n: return Parsed("ok", "dept", "مدير القسم")
    return retry("قل: مدير القسم، المدير العام، أو بالوكالة. أو تخطي.")


def party_key(s):
    """مفتاح مقارنة الجهات: بلا ترقيم ولا مسافات (الصوت لا يقول «/»)، وnorm يساوي ة/ه والهمزات."""
    return re.sub(r"[^\w]|_", "", norm(s))


def ph_mark(key, mute=False):
    """علامة حقل ناقص في المسودة الحية: ⟦حقل⟧ (و⟦~حقل⟧ لحقل مشتق يُعرض خافتاً، مثل اسم اليوم)."""
    return f"⟦{'~' if mute else ''}{key}⟧"


class OrdersMixin:
    _editing = False          # يُسأل حقل اختير من «تعديل حقل»: لا اعتماد تلقائي للمحفوظ/الافتراضي

    # ---------- المسودة الحية (الويب يعرض الكتاب بجانب المحادثة) ----------
    def show_draft(self, doc):
        """doc: نص الكتاب الحالي بعلامات ⟦حقل⟧ للناقص، أو None = لا أمر جارٍ. الطرفية/الصوت لا تعرضه."""

    def draft_o(self, ids, A, current):
        """يبني الأمر من الإجابات الحالية (الناقص علامات) ويرسله لـ show_draft. لا يوقف الحوار أبداً."""
        try:
            vf = O.SPEC["clauses"][ids[0]].get("variant_field")
            derived = {"days_text": "days", "leave_days_text": "leave_days", "staff_title": "staff", "variant_title": vf, "variant_phrase": vf}

            def src(k):
                mute = k.endswith("_day")
                k = k[:-4] if mute else k
                return derived.get(k, k), mute
            ans = {k: r.value for k, r in A.items()
                   if isinstance(r, Parsed) and r.value not in (None, "") and k not in ("gender", "signer")}
            female = bool(female_in(A))
            person = dict(A["person"].value) if "person" in A else {}
            person["gender"] = "f" if female else "m"
            person.setdefault("name", "")
            if not person["name"]: person["name"] = ph_mark("person")
            ans["person"] = person
            if "job_desc" not in ans:
                known = person.get("job_desc") or ""
                ans["job_desc"] = O.g(known, female) if known else ph_mark("job_desc")
            if "prev_content" in ans and norm(ans["prev_content"]).startswith("اجازه"):
                ans["prev_for"] = True
            self.note_mgr(ans)
            if ans.get("home_school") and "⟦" not in str(ans["job_desc"]):
                ans["job_desc"] = O.set_home(ans["job_desc"], ans["home_school"])
            sg = A["signer"].value if "signer" in A else None
            ctx = O.build_order(ids, ans, signer=sg, issue_date=date.today(),
                                draft={"ph": lambda k: ph_mark(*src(k)), "show": lambda k: src(k)[0] == current})
            self.show_draft({"kind": "orders", "heading": ctx["heading"], "subject": ctx["subject"], "preamble": ctx["preamble"],
                             "paras": ctx["paras"], "exec": ctx["exec"], "signer_name": ctx["signer_name"],
                             "signer_title": ctx["signer_title"], "copies": ctx["copies"],
                             "current": current, "labels": FIELD_LABELS})
        except Exception as e:                 # المسودة للعرض فقط
            import sys
            sys.stderr.write(f"[draft] {type(e).__name__}: {e}\n")

    # ---------- التجهيز ----------
    def init_orders(self, data, data_path):
        self.data, self.data_path = data, Path(data_path)
        self.people = NameIndex([{"name": p["name"], "gender": p.get("gender", ""), "job_desc": p.get("job_desc", ""),
                                  "staff": p.get("staff", ""), "place": p.get("place") or {},
                                  "specialty": p.get("specialty", ""), "position": p.get("position", ""),
                                  "job_title": p.get("job_title", ""), "grade": p.get("grade", ""), "stage": p.get("stage", ""),
                                  "home_school": p.get("home_school", ""), "first_start": p.get("first_start", "")}
                                 for p in data.get("people", [])])
        rows = place_rows(data)          # ترتيب ثابت (place_order): الجديد في الآخر
        self.place_rows = rows
        self.places = NameIndex([{**r, "gender": ""} for r in rows])
        self.hint_places = "الأماكن: " + "، ".join(self.places.names()[:20]) if self.places.names() else ""
        self.parties = list(data.get("parties", []))      # جهات التأييد المحفوظة (الأحدث أولاً)
        self.taa_vocab = build_vocab(*self.parties, *data.get("purposes", []), *(r["name"] for r in rows))   # تصحيح «ه» ← «ة» بإملاء البيانات

    def typed(self, prompt):
        """إدخال بلوحة المفاتيح (تُستبدل في الاختبار)."""
        P("   ⌨ " + prompt)
        return input("   > ").strip()

    # ---------- صورة الكتاب: إجابات تلقائية ----------
    # الواجهة تعطي آخر قراءة (photo_reading)، و run_orders/run_one يضعان الحقل الحالي في self._feed، و ask() يأخذ
    # قيمته (photos.answers) كأنها قيلت: المحلّل والتأكيدات («تقصد…؟»، مكان جديد) كما هي، وما لم يُفهم يُسأل عادياً.
    PHOTO_SAID = "📷 من الكتاب"

    def photo_reading(self):
        """آخر قراءة صورة كتاب لهذا الأمر (الويب)، وإلا None."""
        return None

    def photo_done(self):
        """بعد الحفظ: الأمر التالي بلا صورة."""

    def drop_trace(self):
        """تُهمل أسطر الخيارات المطبوعة للسؤال الذي أُجيب من الصورة (الويب: لا تصير أزراراً للسؤال التالي)."""

    def photo_value(self, key):
        r, feed = self.photo_reading(), getattr(self, "_feed", None)
        if not r or not feed or not key or feed[2] != key or (r.get("id"), key) in getattr(self, "_photo_used", set()):
            return None
        from core import photos as PH
        return PH.answers(r, feed[0], feed[1]).get(key) or None

    def photo_first(self):
        feed = getattr(self, "_feed", None)
        v = self.photo_value(feed[2]) if feed else None
        if not v:
            return None
        if not hasattr(self, "_photo_used"): self._photo_used = set()
        self._photo_used.add((self.photo_reading().get("id"), feed[2]))
        if not hasattr(self, "_photo_trace"): self._photo_trace = {}
        self._photo_trace[feed[2]] = {"photo": v, "redo": False, "value": None}
        self.drop_trace()
        self.say(f"{self.PHOTO_SAID} — {FIELD_LABELS.get(feed[2], feed[2])}: {v}")
        return v

    def photo_redo(self, key):
        """قيمة الصورة لهذا الحقل لم تُعتمد كما هي (أُعيد السؤال، أو رُفض التأكيد، أو اختيار من أسماء متقاربة)."""
        t = getattr(self, "_photo_trace", {}).get(key)
        if t: t["redo"] = True

    def photo_got(self, key, res):
        t = getattr(self, "_photo_trace", {}).get(key)
        if t and t["value"] is None and isinstance(res, Parsed): t["value"] = res.value

    def log_photo(self, path, A):
        """بعد الحفظ: سطر لكل حقل أُجيب من الصورة ← logs/photo_accuracy.csv: «قُبل» إذا بقيت قيمته حتى الحفظ بلا سؤال
        ولا تصحيح، وإلا «صُحّح» مع القيمة النهائية (تعديل حقل، رفض، إعادة سؤال). لمعرفة أي حقل تخطئ قراءته."""
        tr, r = getattr(self, "_photo_trace", None), self.photo_reading()
        if not tr or not r:
            return
        from core import photos as PH
        rows = []
        for k, t in tr.items():
            fin = A.get(k)
            ok = not t["redo"] and isinstance(fin, Parsed) and t["value"] is not None and fin.value == t["value"]
            rows.append({"field": k, "label": FIELD_LABELS.get(k, k), "photo": t["photo"], "ok": ok,
                         "final": fin.display if isinstance(fin, Parsed) else ""})
        PH.log_accuracy(r, path.name, rows)
        self._photo_trace = {}

    def _person_photo(self, t):
        """الاسم من صورة الكتاب وغير موجود بالقاعدة: سؤال واحد واضح (الجنس والوصف يأتيان من الكتاب بعده)."""
        res = self.people.match(t)
        if res.status == "confirm" and getattr(res, "fallback", None) is None and isinstance(res.value, dict) \
                and not res.value.get("job_desc") and not res.value.get("gender"):
            r = self.photo_reading() or {}
            p = next((x for x in (r.get("fields") or {}).get("people") or [] if (x.get("name") or "").strip() == t.strip()), {})
            desc = (p.get("description") or "").strip()
            res.message = f"📷 موظف جديد من الكتاب: «{res.display}»" + (f" — {desc}" if desc else "") + \
                          ". أعتمده؟ (نعم / لا)"
        return res

    # ---------- اختيار النوع ----------
    def _type_parser(self, text):
        """رقم أو أكثر (الأول هو الأساسي)، وإلا نص حر عبر الموجّه."""
        v = nums(text)
        if v:
            if not all(1 <= x <= len(TYPE_MENU) for x in v):
                return retry(f"الأرقام من 1 إلى {len(TYPE_MENU)}.")
            ids = list(dict.fromkeys(TYPE_MENU[x - 1][0] for x in v))
            if "leave" in ids:
                if len(ids) > 1: return retry("الإجازة تُختار وحدها.")
                return Parsed("ok", ("leave", None), "اجازة اعتيادية")
            if len({O.SPEC["clauses"][i]["kind"] for i in ids}) > 1:
                return retry("لا يمكن دمج أمر إصدار مع انفكاك/مباشرة.")
            if len(ids) > 1 and any(O.SPEC["clauses"][i].get("solo") for i in ids):
                return retry("الإجازة المرضية تُختار وحدها.")
            return Parsed("ok", ("orders", ids), " و".join(O.SPEC["clauses"][i]["title"] for i in ids))
        r = route(text)
        if r.status in ("ok", "confirm") and r.value[0] == "orders":
            self._preset = O.alias_preset(text, r.value[1])      # «مباشرة مدير مدرسة» ← صيغة المدير بلا سؤال
            self._group_wanted = bool(GROUP_WORDS & set(norm(text).split()))   # «انفكاك جماعي» ← يُسأل عن الآخرين
        return r

    def choose_type(self):
        """يرجع ('leave', None) أو ('orders', ids) أو (None, None) عند الإلغاء."""
        self.show_draft(None)
        self._preset = {}
        while True:
            self._preset, self._group_wanted = {}, False
            self.emit_trace("   اكتب رقماً، أو أكثر للدمج مثل 7+6 (الأول هو الأساسي)، أو قل الاسم:")
            i = 0
            for title, items in TYPE_GROUPS:
                self.emit_trace(f"   {GROUP_MARK} {title}")
                for _, lab in items:
                    i += 1
                    self.emit_trace(f"   {i:>2}) {lab}")
            r = self.ask(TYPE_Q, self._type_parser, HINT_TYPE)
            if r == CANCEL: return None, None
            if r == BACK: continue
            if r.status == "confirm":
                if self.confirm(r.message) == "yes": return r.value
                continue
            return r.value

    # ---------- المحلّلات ----------
    def parse_place(self, text):
        v = nums(text)
        if v and len(v) == 1:
            if 1 <= v[0] <= len(self.place_rows):
                r = self.place_rows[v[0] - 1]
                return Parsed("ok", {"name": r["name"], "kind": r["kind"]}, r["name"])
            return retry(f"الرقم من 1 إلى {len(self.place_rows)}.")
        t, kind = (text or "").strip(), None
        m = re.match(r"^(مركز|مدرسة|مدرسه)\s+(.*)$", t)
        if m:
            kind = "مركز" if m[1] == "مركز" else "مدرسة"
            t = m[2].strip()
        if not t:
            return retry("أدخل اسم المكان أو اختر رقماً من القائمة.")
        res = self.places.match(t)
        if not isinstance(res, Parsed):
            return retry("ما فهمت اسم المكان.")
        if res.status in ("ok", "confirm", "choose"):
            v = res.value
            fb = getattr(res, "fallback", None)
            if kind and fb is not None and isinstance(fb.value, dict):
                fb.value["kind"] = kind
            if res.status == "choose":
                return Parsed("choose", candidates=res.candidates, fallback=fb)
            if isinstance(v, dict):
                if kind and not v.get("kind"):
                    v = {**v, "kind": kind}
                if not v.get("kind"):
                    return Parsed(res.status, {"name": v.get("name") or res.display, "kind": None},
                                  v.get("name") or res.display, res.message, fallback=fb)
                return Parsed(res.status, {"name": v["name"], "kind": v.get("kind") or kind},
                              v["name"], res.message, fallback=fb)
            return res
        return res

    def _free(self, text):
        if norm(text) in ("كتابه", "اكتب"):
            text = self.typed("اكتب النص ثم Enter:")
        s = fix_taa(re.sub(r"\s+", " ", text).strip(" .،"), getattr(self, "taa_vocab", None))   # «البشريه» ← «البشرية»
        return Parsed("ok", s, s) if s else retry("ما سمعت. أعد من فضلك.")

    def ask_party(self, A, field="to_party", optional=False):
        """الجهة المرسل إليها أو الغرض (التأييد): القائمة المحفوظة مرقّمة (الأحدث أولاً)، أو قيمة تُقال فتُطابق بالمحفوظ
        (فتُكتب بإملائه الصحيح)، وإلا تُعتمد جديدة بعد تصحيح التاء المربوطة. تُحفظ بعد اعتماد الأمر (remember)."""
        lk = SAVED_LISTS[field]
        try:                                   # أحدث نسخة: قد تكون أُضيفت من صفحة «الجهات» والأمر مفتوح
            items = list(load_data(self.data_path).get(lk, []))
        except Exception:
            items = list(self.data.get(lk, []))
        if lk == "parties": self.parties = items
        shown = items[:PARTIES_SHOWN]
        for i, n in enumerate(shown, 1): self.emit_trace(f"   {i:>2}) {n}")
        if optional: self.emit_trace("    0) تخطي")
        keys = [party_key(n) for n in items]
        what = SAVED_WHAT.get(field, "الجهة")

        def parser(t):
            if optional and is_skip(t): return Parsed("ok", None, "تخطي")
            v = nums(t)
            if v and len(v) == 1 and len(norm(t).split()) <= 2:        # «3» أو «خمسة عشر» (لا «قسم 817»)
                if 1 <= v[0] <= len(shown): return Parsed("ok", shown[v[0] - 1], shown[v[0] - 1])
                if shown: return retry(f"الرقم من 1 إلى {len(shown)}، أو قل {what}.")
            r = self._free(t)
            if r.status != "ok": return r
            if field == "home_school":         # «مدرسة قباء الابتدائية» ← «قباء الابتدائية» (البادئة بالنص)
                s = re.sub(r"^(?:مدرسة|مدرسه)\s+", "", r.value).strip("() ")
                if re.search(r"\d", s) and len(re.findall(r"[ء-ي]{2,}", s)) < 2:   # «44113 في 20/10/2026» ليس مدرسة
                    return retry("قل اسم المدرسة الأصلية، مثل: قباء الابتدائية. أو قل: تخطي.")
                r = Parsed("ok", s, s) if s else retry("ما سمعت اسم المدرسة.")
                if r.status != "ok": return r
            if field == "university" and not re.match(r"(ال)?(جامع|كلي|معهد)", norm(r.value)):
                r = Parsed("ok", "جامعة " + r.value, "جامعة " + r.value)          # «الكوفة» ← «جامعة الكوفة»
            k = party_key(r.value)
            if k in keys:                      # نفس الجهة (الصوت لا يقول «/» ولا يميّز ة/ه): بإملاء المحفوظ بلا سؤال
                s = items[keys.index(k)]; return Parsed("ok", s, s)
            if items:
                from rapidfuzz import fuzz
                said = norm(r.value)
                sc, i = max((max(fuzz.ratio(k, x), fuzz.token_set_ratio(said, norm(items[j]))), j)
                            for j, x in enumerate(keys))
                if sc >= 88:                   # قريبة (كلمة ناقصة أو خطأ تعرّف): تُعرض للتأكيد
                    s = items[i]
                    return Parsed("confirm", s, s, f"تقصد «{s}»؟ (نعم / لا)", fallback=r)
            return r
        q = gq(self.question_for(field, A), A) + (SKIP_TIP if optional else "")
        return self.ask(q, parser, None)

    def question_for(self, key, A):
        """نص السؤال: من المتغيّر (questions) ثم من المقطع ثم العام QUESTIONS (مثل «إلى أي مستشفى؟» في الإحالة)."""
        if "person" not in A or not getattr(self, "_ids", None):   # الإجازة الاعتيادية: الأسئلة العامة
            return QUESTIONS[key]
        c = O.SPEC["clauses"][self._ids[0]]
        vr = O.variant(c, {k: r.value for k, r in A.items() if isinstance(r, Parsed)})
        return (vr.get("questions") or {}).get(key) or (c.get("questions") or {}).get(key) or QUESTIONS[key]

    def _days7(self, text):
        r = parse_days(text)
        if r.status == "ok" and r.value > 7:
            return retry("الأيام في الأسبوع من واحد إلى سبعة.")
        return r

    def ask_ref(self, question):
        """عدد الكتاب ثم تاريخه (سؤالان قصيران يسهل قولهما). إذا قيل التاريخ مع العدد لا يُسأل ثانية.
        «رجوع» من سؤال التاريخ يعيد سؤال العدد. يرجع Parsed بقيمة «العدد في ي/ش/سنة»."""
        while True:
            r = self.ask(question, lambda t: parse_ref(t, date.today()), HINT_REF)
            if not isinstance(r, Parsed):
                return r
            num, d = r.value
            if d is None:
                r2 = self.ask(REF_DATE_Q, lambda t: parse_date(t, date.today()), HINT_DATE)
                if r2 == BACK:
                    continue
                if not isinstance(r2, Parsed):
                    return r2
                d = r2.value
            v = f"{num} في {d.day}/{d.month}/{d.year}"
            return Parsed("ok", v, v)

    # ---------- خطوة واحدة ----------
    def step_o(self, key, optional, A):
        if key in ("leave_days", "from_date") and "sick_leave" in (getattr(self, "_ids", None) or []) and not getattr(self, "_in_sick", False):
            self._in_sick = True                  # الإجازة المرضية: رصيدها قبل المدة، وتقييمها بعد التاريخ (core.balance)
            try:
                if key == "leave_days":
                    s = self.sick_status(A)
                    if s: self.emit_trace("📊 " + BAL.sick_line(s))
                r = self.step_o(key, optional, A)
                return self.check_sick(A, r) if key == "from_date" else r
            finally:
                self._in_sick = False
        vr = O.variant(O.SPEC["clauses"][self._ids[0]], {k: r.value for k, r in A.items() if isinstance(r, Parsed)})
        if key in TYPED_Q:
            return self.ask_ref(vr.get("questions", {}).get(key) or TYPED_Q[key])
        if key == "specialty":
            return self._specialty(A, optional)
        if key == "gender":
            self.emit_trace("   1) ذكر    2) أنثى")
            return self.ask("هل هو ذكر أم أنثى؟", menu_parser([("ذكر", False), ("أنثى", True)], parse_gender), HINT_G)
        if key == "signer":
            d = O.default_signer(self._ids, {k: r.value for k, r in A.items() if isinstance(r, Parsed)})
            if not self._editing:          # الافتراضي بلا سؤال؛ يُغيَّر من «تعديل حقل»
                return self.auto_answer("الموقّع", None, "الافتراضي", SIGNERS[d])
            self.emit_trace("   1) مدير القسم    2) المدير العام    3) بالوكالة    0) كما هو")
            fb = lambda t: Parsed("ok", None, "كما هو") if is_skip(t) else parse_signer(t)
            return self.ask(f"من يوقّع الأمر؟ (الافتراضي: {SIGNERS[d]})",
                            menu_parser([("مدير القسم", "dept"), ("المدير العام", "dg"), ("بالوكالة", "dg_acting")],
                                        fb, skip=True, skip_label="كما هو"),
                            HINT_SIGN)
        if key == "others":
            return self._others(A)
        if key == "person":
            return self.ask(QUESTIONS[key], self._person_photo if self.photo_value(key) else self.people.match, None)
        if key == "basis_by":                  # الطلب المقدم / مذكرة المشرف / مذكرة مدير المكان / طلب المشرف التربوي
            opts = list(O.SPEC["basis_choice"].items())
            for i, (_, lab) in enumerate(opts, 1): self.emit_trace(f"   {i}) {lab}")
            return self.ask(QUESTIONS[key], menu_parser([(lab, k) for k, lab in opts], parse_basis_by), None)
        if key == "job_desc":
            return self._job_desc(A)
        if key == "staff":
            return self._staff(A)
        if key in SAVED_LISTS:                 # الجهة والغرض (التأييد) والجامعة والمدرسة الأصلية: قوائم محفوظة
            return self.ask_party(A, key, optional=optional)
        if key in CHOICES:
            return self._choice(key, A)
        if key in ("year_from", "year_to"):
            start = A["year_from"].value if key == "year_to" and isinstance(A.get("year_from"), Parsed) else None
            def py(t):
                r = parse_year(t)
                if r.status == "ok" and start and r.value < start:
                    return retry(f"سنة النهاية قبل سنة البداية ({start}). أعد من فضلك.")
                return r
            return self.ask(gq(QUESTIONS[key], A), py, None)
        if key == "national_id":
            q = gq(QUESTIONS[key], A) + (SKIP_TIP if optional else "")
            if optional: self.emit_trace("    0) تخطي")
            return self.ask(q, lambda t: Parsed("ok", None, "تخطي") if optional and is_skip(t) else parse_national_id(t), None)
        if key == O.SPEC["clauses"][self._ids[0]].get("variant_field"):     # نوع الإجازة، بعد ماذا…
            cl0 = O.SPEC["clauses"][self._ids[0]]
            pre = getattr(self, "_preset", {}) or {}
            if key in pre and not self._editing:            # فُهم من عبارة النوع («مباشرة مدير مدرسة»)
                return self.auto_answer(FIELD_LABELS.get(key, key), pre[key], pre[key])
            vs = [(v["label"], k) for k, v in cl0["variants"].items()]
            if cl0.get("variant_free"):                     # مضمون الأمر السابق: خيار الصيغة الخاصة أو نص حر
                for i, (lab, _) in enumerate(vs, 1): self.emit_trace(f"   {i}) {lab}")
                def ff(t):
                    n = norm(t)
                    for lab, k in vs:
                        roots = [norm(x) for x in cl0["variants"][k].get("match", [])]
                        if n == norm(lab) or any(r in n.split() or (" " in r and r in n) for r in roots):
                            return Parsed("ok", k, lab)
                    return self._free(t)
                return self.ask(gq(self.question_for(key, A), A) + " اختر رقماً أو اكتب المضمون.", menu_parser(vs, ff), None)
            for i, (lab, _) in enumerate(vs, 1): self.emit_trace(f"   {i}) {lab}")
            by_label = {norm(lab): (lab, k) for lab, k in vs}
            strip_al = lambda w: w[2:] if w.startswith("ال") and len(w) > 4 else w
            def fb(t):
                n = norm(t).replace("اجازه", "").strip()
                if n in by_label: return Parsed("ok", by_label[n][1], by_label[n][0])
                said = {strip_al(w) for w in n.split()}
                # الخيار الأكثر كلمات مشتركة («تغيير جهه تكليف» ← بعد تغيير جهة التكليف وليس بعد التكليف)؛ التعادل للأول
                best, hit = 0, None
                for lab, k in vs:
                    common = len(({strip_al(w) for w in norm(lab).split()} - {"بعد", "اجازه"}) & said)
                    if common > best: best, hit = common, (lab, k)
                if hit: return Parsed("ok", hit[1], hit[0])
                if key != "leave_type":         # نوع إجازة آخر فقط يُكتب حراً
                    return retry("اختر رقماً: " + "، ".join(f"{i} {lab}" for i, (lab, _) in enumerate(vs, 1)) + ".")
                return self._free(t)            # نوع إجازة آخر يُكتب كما هو
            return self.ask(QUESTIONS[key] + " اختر رقماً أو اكتب النوع.", menu_parser(vs, fb), None)

        first = None                       # جواب قيل بدل «نعم/لا» على المحفوظ (مثل اسم مكان آخر) يُعتمد كجواب للسؤال
        if key in PERSON_SAVED and "person" in A:      # العنوان الوظيفي المحفوظ مع الشخص
            saved = A["person"].value.get(key, "")
            if saved and key in DATE_KEYS:               # المباشرة لأول مرة (من ملف المحافظة): «2013-11-15» ← تاريخ
                try: saved = date.fromisoformat(saved)
                except ValueError: saved = ""
            if saved:
                shown = f"{saved.day}/{saved.month}/{saved.year}" if isinstance(saved, date) else saved
                c = self.confirm(gq(f"{FIELD_LABELS[key]} المحفوظ: {shown}. هل هو صحيح؟", A), free=True)
                if c == "yes": return Parsed("ok", saved, shown)
                if c in (BACK, CANCEL): return c
                if isinstance(c, tuple): first = c[1]
        if key in SUGGEST_PLACE:
            saved = (A["person"].value.get("place") or {}) if "person" in A else {}
            if saved.get("name") and not self.photo_value(key):      # مكان الكتاب المصوَّر يغلب المحفوظ
                sq = (f"من مكان [دوامه/دوامها] المحفوظ: {O.place_text(saved)}؟" if key == "from_place"
                      else f"مذكرة مدير مكان [دوامه/دوامها] المحفوظ: {O.place_text(saved)}؟" if key == "note_place"
                      else f"مكان [دوامه/دوامها] المحفوظ: {O.place_text(saved)}. هل هو المقصود؟")
                c = self.confirm(gq(sq, A), free=True)
                if c == "yes":
                    return Parsed("ok", {"name": saved["name"], "kind": saved.get("kind") or None}, saved["name"])
                if c in (BACK, CANCEL): return c
                if isinstance(c, tuple): first = c[1]
        q = gq(self.question_for(key, A), A) + (SKIP_TIP if optional else "")
        if key in PLACE_KEYS:
            return self.ask_place(q, optional, first)
        if key == "days": parser, hint = self._days7, HINT_DAYS
        elif key == "leave_days": parser, hint = parse_days, HINT_DAYS
        elif key in DATE_KEYS:
            parser, hint = (lambda t: parse_date(t, date.today())), HINT_DATE
            if key in OLD_DATE_KEYS:
                parser = lambda t, _p=parser: (lambda r: Parsed("ok", r.value, r.display) if r.status == "confirm" else r)(_p(t))
        elif key in ("grade", "stage"): parser, hint = parse_ordinal, None
        else: parser, hint = self._free, None
        if optional:
            base = parser
            parser = lambda t: Parsed("ok", None, "تخطي") if is_skip(t) else base(t)
            self.emit_trace("    0) تخطي")
        return self.ask(q, parser, hint, first=first)

    def _others(self, A):
        """موظفون آخرون بنفس الأمر (الانفكاك والمباشرة): اسم بعد اسم حتى «تخطي». لا يُسأل إلا إذا طُلب
        («انفكاك جماعي»، أو من «تعديل حقل»)؛ غير ذلك «لا يوجد» بلا سؤال. «رجوع» يحذف آخر اسم أُضيف."""
        cur = list(A["others"].value or []) if isinstance(A.get("others"), Parsed) else []
        main = norm(A["person"].value["name"]) if "person" in A else ""
        queue = self._photo_others(main)      # كتاب مصوَّر بأكثر من اسم: الباقون يُضافون تلقائياً
        if not self._editing and not getattr(self, "_group_wanted", False) and not cur and not queue:
            return self.auto_answer(FIELD_LABELS["others"], None, "لا يوجد")
        if cur:
            self.emit_trace("   بالأمر الآن: " + "، ".join(o["person"]["name"] for o in cur) + " (قل «مسح» لحذفهم)")

        def parser(t):
            if is_skip(t) or norm(t) in ("انتهيت", "بس", "كفي", "لا"): return Parsed("ok", None, "تخطي")
            if norm(t) in ("مسح", "امسح", "حذف", "احذف"): return Parsed("ok", CLEAR, "مسح")
            return self.people.match(t)
        while True:
            q = (f"أضفت {len(cur)}. ما اسم الموظف التالي؟" if cur else "ما اسم الموظف الآخر بنفس الأمر؟") + " (أو قل: تخطي إذا انتهيت)"
            ph = queue.pop(0) if queue else None
            if ph:                                # من الكتاب: كأنه قيل (التأكيدات كما هي: موظف جديد، اسم متقارب)
                self.say(f"{self.PHOTO_SAID} — موظف آخر: {ph['name'].strip()}")
                r = self.ask(q, lambda t: self._person_photo(t) if norm(t) == norm(ph["name"]) else parser(t), None, first=ph["name"].strip())
            else:
                self.emit_trace("    0) تخطي")
                r = self.ask(q, parser, None)
            if r == CANCEL: return r
            if r == BACK:
                if not cur: return BACK
                self.say(f"حذفت «{cur.pop()['person']['name']}».")
                continue
            if r.value is None: break
            if r.value == CLEAR:
                cur = []; continue
            row = dict(r.value)
            if norm(row["name"]) == main or any(norm(o["person"]["name"]) == norm(row["name"]) for o in cur):
                self.say(f"«{row['name']}» مذكور في الأمر."); continue
            o = self._other_one(row, ph)
            if o == CANCEL: return o
            if isinstance(o, dict):
                cur.append(o)
                self.emit_trace(f"   + {O._named_one(o)}")
        return Parsed("ok", cur or None, "، ".join(o["person"]["name"] for o in cur) or "لا يوجد")

    def _photo_others(self, main):
        """أسماء الكتاب المصوَّر بعد صاحب الأمر (مرة واحدة لكل قراءة)، إذا كان الأمر يقبل أكثر من موظف."""
        r, feed = self.photo_reading(), getattr(self, "_feed", None)
        if not r or not feed or (feed[2] != "others" and not self._editing) \
                or (r.get("id"), "others") in getattr(self, "_photo_used", set()):
            return []                         # «تعديل حقل» أيضاً: صورة وصلت بعد ما مرّ السؤال
        from core import photos as PH
        people = PH.people_of(r)
        if len(people) < 2 or not PH.group_ids(feed[0]):
            return []
        if not hasattr(self, "_photo_used"): self._photo_used = set()
        self._photo_used.add((r.get("id"), "others"))
        return [p for p in people if norm(p["name"]) != main]

    def _other_one(self, row, ph=None):
        """جنس الموظف الآخر (إن لم يُعرف) ووصفه (المحفوظ للتأكيد) وملاكه (المحفوظ بلا سؤال) ← عنصر others، أو BACK/CANCEL.
        ph: قراءته من الكتاب المصوَّر (الجنس والوصف منها كأنهما قيلا)."""
        nm = row["name"]
        if row.get("gender") not in ("m", "f") and ph:
            from core import photos as PH
            if PH.gender_of(ph): row["gender"] = PH.gender_of(ph)
        if row.get("gender") not in ("m", "f"):
            self.emit_trace("   1) ذكر    2) أنثى")
            gr = self.ask(f"«{nm}»: ذكر أم أنثى؟", menu_parser([("ذكر", False), ("أنثى", True)], parse_gender), HINT_G)
            if not isinstance(gr, Parsed): return gr
            row["gender"] = "f" if gr.value else "m"
        fem = row["gender"] == "f"
        known = row.get("job_desc", "")
        if known and row.get("home_school") and needs_home(row):
            known = O.set_home(known, row["home_school"])
        known, first = (O.g(known, fem) if known else ""), None
        job = None
        if known:
            c = self.confirm(f"وصف «{nm}» المحفوظ: {known}. هل هو صحيح؟", free=True)
            if c in (BACK, CANCEL): return c
            if c == "yes": job = known
            elif isinstance(c, tuple): first = c[1]
        if job is None and first is None and ph and (ph.get("description") or "").strip():
            from core import photos as PH
            first = PH.singular_desc(ph["description"].strip(), row["gender"])     # «الموظفين في قسمنا» ← «موظفة في قسمنا»
            self.say(f"{self.PHOTO_SAID} — وصف «{nm}»: {first}")
        if job is None:
            jr = self.ask(f"ما الوصف الوظيفي لـ«{nm}»؟ مثال: {'معلمة' if fem else 'معلم'} في مركز كذا.", self._free, None, first=first)
            if not isinstance(jr, Parsed): return jr
            job = jr.value
        staff = row.get("staff") if row.get("staff") in STAFF_LABEL else None
        if not staff:
            sr = self.ask_staff(guess_staff(job), fem)
            if not isinstance(sr, Parsed): return sr
            staff = sr.value
        return {"person": row, "job_desc": job, "staff": staff}

    def _choice(self, key, A):
        """قائمة مرقّمة (نوع الدراسة، الشهادة): رقم، أو كلمة منها («مسائي»، «بكلوريوس»)، أو نص حر."""
        opts = CHOICES[key]
        for i, (lab, _) in enumerate(opts, 1): self.emit_trace(f"   {i}) {lab}")
        def fb(t):
            n = norm(t)
            for lab, roots in opts:
                if any(r in n for r in roots): return Parsed("ok", lab, lab)
            r = self._free(t)
            if r.status == "ok" and key == "study_type" and not norm(r.value).startswith(("الدراس", "دراس")):
                return Parsed("ok", "الدراسة " + r.value, "الدراسة " + r.value)
            return r
        return self.ask(gq(QUESTIONS[key], A), menu_parser([(lab, lab) for lab, _ in opts], fb), None)

    def ask_place(self, q, optional=False, first=None):
        """سؤال مكان: القائمة المرقّمة (رقم أو اسم)، ومكان جديد يُسأل عن نوعه. مشترك بين الأوامر والإجازة الاعتيادية."""
        if self.place_rows:
            for i, r in enumerate(self.place_rows, 1): self.emit_trace(f"   {i:>2}) {r['kind']} {r['name']}")
        parser = self.parse_place
        if optional:
            parser = lambda t: Parsed("ok", None, "تخطي") if is_skip(t) else self.parse_place(t)
            self.emit_trace("    0) تخطي")
        r = self.ask(q, parser, self.hint_places, first=first)
        if isinstance(r, Parsed) and r.value and not r.value.get("kind") and kind_by_name(r.value.get("name")):
            r.value = {**r.value, "kind": kind_by_name(r.value["name"])}     # «شعبة/قسم/ديوان …»: النوع من الاسم
        if isinstance(r, Parsed) and r.value and not r.value.get("kind"):
            self.emit_trace("   1) مدرسة    2) مركز    3) قسم    4) ديوان/مديرية    5) أخرى    0) بدون تحديد")
            k = self.ask("هل هو مدرسة أم مركز أم جهة أخرى؟", menu_parser([("مدرسة", "مدرسة"), ("مركز", "مركز"), ("قسم", "قسم"), ("ديوان", "ديوان"), ("أخرى", "جهة")], parse_kind, skip=True, skip_label="بدون تحديد"), HINT_KIND)
            if not isinstance(k, Parsed): return k
            if k.value is None:
                return r
            r.value = {**r.value, "kind": k.value}
        return r

    def _specialty(self, A, optional):
        job = A["job_desc"].value if isinstance(A.get("job_desc"), Parsed) else ""
        if "اختصاص" in norm(job or ""):
            return Parsed("ok", None, "مذكور بالوصف")        # لا نكرر «اختصاص (…)» مرتين
        saved = A["person"].value.get("specialty", "") if "person" in A else ""
        first = None
        if saved:
            c = self.confirm(gq(f"[اختصاصه/اختصاصها] المحفوظ: {saved}. هل هو صحيح؟", A), free=True)
            if c == "yes": return Parsed("ok", saved, saved)
            if c in (BACK, CANCEL): return c
            if isinstance(c, tuple): first = c[1]          # قال الاختصاص الصحيح مباشرة
        q = gq(QUESTIONS["specialty"], A) + (" (أو قل: بدون اختصاص)" if optional else "")
        p = lambda t: Parsed("ok", None, "تخطي") if (optional and is_skip(t)) else self._free(t)
        if optional:
            self.emit_trace("    0) بدون اختصاص")
        return self.ask(q, p, None, first=first)

    def _job_desc(self, A):
        known = A["person"].value.get("job_desc", "") if "person" in A else ""
        if known and "person" in A and A["person"].value.get("home_school") and needs_home(A["person"].value):
            known = O.set_home(known, A["person"].value["home_school"])   # «معلمة على ملاك مدرسة (X) ومكلفة في …»
        g = A["person"].value.get("gender") if "person" in A else ""
        female = (g == "f") if g else bool(A["gender"].value) if "gender" in A else None
        if known and "[" in known and female is not None:   # وصف مستورد بصيغة [مذكر/مؤنث]: يُحسم بالجنس قبل العرض
            known = O.g(known, female)
        first = None
        if known:
            c = self.confirm(f"{'وصفها' if female else 'وصفه'} المحفوظ: {known}. هل هو صحيح؟", free=True)
            if c == "yes": return Parsed("ok", known, known)
            if c in (BACK, CANCEL): return c
            if isinstance(c, tuple): first = c[1]          # قال الوصف الصحيح مباشرة
        return self.ask(gq(QUESTIONS["job_desc"], A), self._free, None, first=first)

    def _staff(self, A):
        """جهة الملاك: تحدد «نسخة منه إلى» (العقود / الموارد البشرية / لا شيء إضافي)."""
        known = A["person"].value.get("staff", "") if "person" in A else ""
        if known in STAFF_LABEL and not self._editing:      # المحفوظ مع الشخص يُعتمد بلا سؤال
            return self.auto_answer("جهة الملاك", known, STAFF_LABEL[known])
        if not known and "job_desc" in A:
            known = guess_staff(A["job_desc"].value)
        return self.ask_staff(known, female_in(A))

    def auto_answer(self, label, value, display, shown=None):
        """جواب بلا سؤال (محفوظ أو افتراضي): يظهر بالسجل، ويُغيَّر من «تعديل حقل»، والرجوع يتخطاه."""
        self.emit_trace(f"   ← {label}: {shown or display} (للتغيير: تعديل حقل)")
        return Parsed("ok", value, display, auto=True)

    def ask_staff(self, known, female=False):
        """يقترح القيمة المعروفة/المخمّنة للتأكيد، وإلا يعرض القائمة."""
        first = None
        if known in STAFF_LABEL:
            c = self.confirm(f"جهة الملاك: {STAFF_LABEL[known]}. هل هذا صحيح؟", free=True)
            if c == "yes": return Parsed("ok", known, STAFF_LABEL[known])
            if c in (BACK, CANCEL): return c
            if isinstance(c, tuple): first = c[1]          # قال الجهة الصحيحة مباشرة («عقد»)
        for i, (lab, _) in enumerate(STAFF, 1): self.emit_trace(f"   {i}) {lab}")
        return self.ask("ما جهة ملاكها؟" if female else "ما جهة ملاكه؟", menu_parser(STAFF, parse_staff), None, first=first)

    # ---------- الحوار ----------
    def active_o(self, A, need, opt):
        """تسلسل الأسئلة: الاسم ← (الجنس) ← الوصف، ثم كل الأسئلة (مطلوبة واختيارية) بترتيب ORDER الطبيعي
        (من ← إلى، المكان ← التاريخ…)، ثم التوقيع."""
        keys = [("person", False)]
        if "person" in A and not A["person"].value.get("gender"):
            keys.append(("gender", False))
        keys.append(("job_desc", False))
        rest = [(k, False) for k in need if k not in ("person", "job_desc")] + [(k, True) for k in opt]
        key = lambda kv: ORDER.index(kv[0]) if kv[0] in ORDER else 99
        for k, o in sorted(rest, key=key):
            if k == "which_days" and not (isinstance(A.get("days"), Parsed) and A["days"].value):
                continue                      # «أي الأيام؟» بلا معنى إذا ما انذكر عدد الأيام
            if k == "home_place" and isinstance(A.get("others"), Parsed) and A["others"].value:
                continue                      # «علماً ان دوامه بنصاب كامل…» للفرد فقط (يسقط من نص الجماعة)
            keys.append((k, o))
        if self._home_needed(A):              # المكلف من المديرية: مدرسته الأصلية بعد جهة الملاك (أو بعد الوصف)
            names = [k for k, _ in keys]
            at = names.index("staff") + 1 if "staff" in names else names.index("job_desc") + 1
            keys.insert(at, ("home_school", True))
        return keys + [("signer", True)]

    def _home_needed(self, A):
        """تُسأل المدرسة الأصلية: كادر تعليمي على ملاك المديرية العامة، ووصفه لا يذكر ملاك مدرسته (ولا محفوظة)."""
        if "home_school" in A: return True        # أُجيب (أو تُخطّي): يبقى بمكانه فلا تتزحزح الأسئلة
        if "person" not in A or not isinstance(A.get("job_desc"), Parsed): return False
        if not O.uses_desc(self._ids, {k: r.value for k, r in A.items() if isinstance(r, Parsed)}):
            return False                          # النص لا يذكر الوصف (عدم تعارض، مباشرة مدير مدرسة)
        p = A["person"].value
        staff = A["staff"].value if isinstance(A.get("staff"), Parsed) else p.get("staff")
        job = A["job_desc"].value or ""
        return needs_home(p, staff, job) and not O.split_home(job)[1]

    def note_mgr(self, ans):
        """«مذكرة مديرة مركز (X)»: جنس مدير المكان من القاعدة (المنصب مدير)، وإلا «مدير»."""
        pl = ans.get("note_place")
        if not isinstance(pl, dict) or not pl.get("name"):
            return
        key = norm(pl["name"]).replace(" ", "")
        for r in self.data.get("people", []):
            rp = r.get("place") or {}
            if (r.get("position") or "").startswith("مدير") and isinstance(rp, dict) \
                    and norm(rp.get("name") or "").replace(" ", "") == key:
                ans["note_mgr"] = "مديرة" if r.get("gender") == "f" else "مدير"
                return

    def build_ans(self, A):
        p = dict(A["person"].value)
        if not p.get("gender"): p["gender"] = "f" if A["gender"].value else "m"
        ans = {"person": p}
        for k, r in A.items():
            if k not in ("person", "gender", "signer") and r.value not in (None, ""):
                ans[k] = r.value
        if "prev_content" in ans and norm(ans["prev_content"]).startswith("اجازه"):
            ans["prev_for"] = True            # «إجازة … للسيد» وليس «تغيير طبيعة عمل السيد»
        if ans.get("home_school") and ans.get("job_desc"):     # «معلمة على ملاك مدرسة (X) ومكلفة في مدرسة (Y)»
            ans["job_desc"] = O.set_home(ans["job_desc"], ans["home_school"])
        self.note_mgr(ans)
        sg = A["signer"].value if "signer" in A else None
        return ans, sg

    def leave_prior_of(self, name):
        """الرصيد السابق المحفوظ للموظف (فهرس الأسماء لا يحمله): من البيانات المحمّلة، بلا فرق الإملاء."""
        k = norm(name or "").replace(" ", "")
        row = next((p for p in self.data.get("people", []) if norm(p["name"]).replace(" ", "") == k), None)
        return (row or {}).get("leave_prior") or {}

    def sick_status(self, A, start=None, days=0):
        """رصيد/تقييم الإجازة المرضية لصاحب الأمر (core.balance.sick_assess)، أو None."""
        if not isinstance(A.get("person"), Parsed):
            return None
        row = A["person"].value
        try:
            return BAL.sick_assess(row["name"], row.get("first_start"), start, days, path=OUTPUT / ANSWERS_LOG,
                                   row={"leave_prior": self.leave_prior_of(row["name"])})
        except Exception as e:                    # معلومة مساعدة: لا توقف الأمر
            sys.stderr.write(f"[sick balance] {type(e).__name__}: {e}\n")
            return None

    def sick_note(self, A):
        """للمعاينة: «الإجازة المرضية: كلها براتب تام (آخر 5 سنوات بعدها 25 من 180)»."""
        d, st = (A[k].value if isinstance(A.get(k), Parsed) else None for k in ("leave_days", "from_date"))
        s = self.sick_status(A, st, d) if d and st else None
        if not s:
            return None
        return f"الإجازة المرضية: {BAL.sick_pay(s)} (آخر 5 سنوات بعدها {s['prior5'] + d} من {s['five_full']} براتب تام)"

    def check_sick(self, A, r):
        """بعد تاريخ البداية: إذا تجاوزت المدة سقوف الراتب التام ← «هل تستمر؟» (لا ← تُمسح المدة وتُسأل)."""
        if not isinstance(r, Parsed) or r.status != "ok" or not isinstance(A.get("leave_days"), Parsed):
            return r
        d = A["leave_days"].value
        s = self.sick_status(A, r.value, d)
        if not s or (not s["half"] and not s["unpaid"]):
            return r
        c = self.confirm(f"بهذه الإجازة ({d} يوماً): {BAL.sick_pay(s)}، بسبب {' و'.join(s['reasons'])}. هل تستمر؟")
        if c in (BACK, CANCEL): return c
        if c != "yes":
            A.pop("leave_days", None)
            return BACK
        return r

    def preview_o(self, ids, A):
        ans, sg = self.build_ans(A)
        try:
            ctx = O.build_order(ids, ans, signer=sg, issue_date=date.today())
        except (KeyError, ValueError) as e:
            self.say(f"لا يمكن إكمال الأمر: {e}"); return BACK
        self.emit_trace("\n" + "=" * 60)
        self.emit_trace(ctx["heading"]); self.emit_trace(f"م / {ctx['subject']}"); self.emit_trace(ctx["preamble"])
        for p in ctx["paras"]: self.emit_trace(p)
        if ctx["exec"]: self.emit_trace(ctx["exec"])
        self.emit_trace(f"{ctx['signer_name']}  {ctx['signer_title']}".strip()); self.emit_trace("=" * 60)
        who = ans["person"]["name"]
        n = len(O.others_of(ans)) if O.group_ok(O._clauses(ids), ans) else 0
        whom = (f"لـ{n + 1} موظفين: {who} و{'آخر' if n == 1 else 'آخرين'}" if n
                else f"{'للمعنية' if ans['person'].get('gender') == 'f' else 'للمعني'} {who}")
        note = self.sick_note(A) if "sick_leave" in ids else None
        if note: self.emit_trace("📊 " + note)
        return self.preview_menu(f"المعاينة: {ctx['subject']}، {whom}، والتوقيع {ctx['signer_title']}." + (f" {note}." if note else ""), A)

    def preview_menu(self, intro, A=None):
        """قائمة المعاينة (الطرفية والصوت): يرجع approve | BACK | CANCEL | EDIT.
        A: تُقرأ الإدخالات أولاً للمراجعة مع الأوليات، و«إعادة» تعيد قراءتها."""
        tries, rb = 0, readback(readback_items(A)) if A else None
        while True:
            if tries == 0 and rb:
                self.emit_trace(rb[0])
                self.say(rb[1] + " " + PREVIEW_SAY)
            else:
                self.say((intro + " " + PREVIEW_SAY) if tries == 0 else PREVIEW_SAY)
            self.emit_trace(PREVIEW_MENU)
            t = self.listen(HINT_YN, silence=0.8)
            if (t or "").startswith("__person__:"):          # حُفظت بيانات الموظف (نافذة الويب): يُعاد تحميله
                return ("person", t.split(":", 1)[1].strip())
            if t: self.emit_trace(f"   سمعت: «{t}»")
            r = preview_pick(t)
            if r: return r
            if loose_command(t or "", ["repeat"]):
                tries = 0; continue
            tries += 1

    def choose_edit(self, keys, A):
        """«تعديل حقل»: قائمة الحقول المجابة ← المفتاح المختار، أو None للرجوع للمعاينة."""
        def shown(k):
            if k == "signer" and A[k].value is None and getattr(self, "_ids", None):   # الافتراضي يتبع الإجابات الحالية
                return SIGNERS[O.default_signer(self._ids, {x: r.value for x, r in A.items() if isinstance(r, Parsed)})] + " (الافتراضي)"
            return A[k].display or "—"
        items = [(f"{FIELD_LABELS.get(k, k)}: {shown(k)}", k) for k in keys if k in A]
        for i, (lab, _) in enumerate(items, 1): self.emit_trace(f"   {i}) {lab}")
        r = self.ask("أي حقل تريد تعديله؟ اختر رقمه.", menu_parser(items), None)
        return r.value if isinstance(r, Parsed) else None

    def save_o(self, ids, A):
        ans, sg = self.build_ans(A)
        OUTPUT.mkdir(exist_ok=True)
        others = O.others_of(ans) if O.group_ok(O._clauses(ids), ans) else []
        if not others: ans.pop("others", None)
        safe = re.sub(r"[^\w]+", "_", ans["person"]["name"]).strip("_") + ("_وآخرين" if others else "")
        path = OUTPUT / f"{datetime.now():%Y%m%d_%H%M%S}_{'+'.join(ids)}_{safe}.docx"
        O.render(path, ids, ans, signer=sg, issue_date=date.today())
        log = OUTPUT / "archive_orders.csv"
        new = not log.exists()
        with open(log, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if new: w.writerow(["الوقت", "النوع", "الاسم", "الملف"])
            w.writerow([f"{datetime.now():%Y-%m-%d %H:%M}", "+".join(ids), "، ".join([ans["person"]["name"]] + [o["person"]["name"] for o in others]), path.name])
        log_answers(path, "orders", ids, A)
        self.log_photo(path, A)
        c0 = O.SPEC["clauses"][ids[0]]
        if c0.get("attachments"):
            parts = [f"الكتاب ({c0.get('print_copies', 1)} نسخ)"] + [{"request": "طلب الموظف", "pledge": "التعهد الخطي"}[x] for x in c0["attachments"]]
            self.emit_trace("   📎 الملف جاهز للطباعة كما هو: " + " + ".join(parts) + ".")
        mv = O.variant(O.SPEC["clauses"][ids[0]], ans).get("moves_to")   # «بعد التكليف»: مكانه الجديد = مكان المباشرة
        if mv and ans.get(mv):
            ans["work_place"] = ans[mv]
            old = ans.get("from_place") or ans["person"].get("place")
            job = moved_job_desc(ans.get("job_desc") or "", old, ans[mv])
            if job and job != ans.get("job_desc"):
                ans["job_desc"] = job
                fem = ans["person"].get("gender") == "f"
                self.emit_trace(f"   ✎ تحدّث {'وصفها' if fem else 'وصفه'} المحفوظ: {O.g(job, fem)}")
        self.remember(ans)
        for o in others:                         # كل موظف آخر يُحفظ (وينتقل مكانه ووصفه بعد التكليف) مثل صاحب الأمر
            oa = {"person": o["person"], "job_desc": o.get("job_desc"), "staff": o.get("staff")}
            if mv and ans.get(mv):
                oa["work_place"] = ans[mv]
                oa["job_desc"] = moved_job_desc(oa["job_desc"] or "", ans.get("from_place") or o["person"].get("place"), ans[mv])
            self.remember(oa)
        return path

    def remember(self, ans):
        """يحفظ الشخص ووصفه والأماكن الجديدة في data.json فلا تُسأل مرة ثانية.
        يقرأ أحدث نسخة من القرص أولاً (قد تكون صفحة الموظفين عدّلتها)، ويسجّل الحقول المصحّحة في manual."""
        with update_data(self.data_path, fallback=self.data) as d:
            changed = False
            p = ans["person"]
            row = next((x for x in d.setdefault("people", []) if x["name"] == p["name"]), None)
            if row is None:
                row = {"name": p["name"], "gender": p.get("gender", "")}; d["people"].append(row); changed = True
                mark_manual(row, ADDED)

            fem = p.get("gender") == "f"

            def loaded(field, value):
                """نفس القيمة التي حُمّلت مع الشخص عند بدء الأمر (أكّدها المستخدم ولم يغيّرها)؟
                عندها لا تُكتب، حتى لا تمسح تعديلاً أحدث من صفحة الموظفين أو الأماكن (كان الأمر يرجع الوصف القديم)."""
                snap = p.get(field)
                if field == "place":
                    return isinstance(snap, dict) and snap.get("name") == (value or {}).get("name")
                return bool(snap) and value in (snap, O.g(snap, fem))

            def put(field, value):
                nonlocal changed
                if value not in (None, "", {}) and row.get(field) != value and (field == "gender" or not loaded(field, value)):
                    row[field] = value; mark_manual(row, field); changed = True
            if row.get("gender") not in ("m", "f"):
                put("gender", p.get("gender"))          # الجنس الذي سُئل عنه يُحفظ فلا يُسأل مرة ثانية
            job, home = O.split_home(ans.get("job_desc") or "")     # المدرسة الأصلية تُحفظ بحقلها لا داخل الوصف
            if home: job = O.g(job, fem)          # split_home يرجع «[مكلف/مكلفة]»: يُحسم فيطابق المحمّل ولا يُكتب بلا داعٍ
            put("job_desc", job)
            put("home_school", ans.get("home_school") or home)
            put("staff", ans.get("staff"))
            put("specialty", ans.get("specialty") if isinstance(ans.get("specialty"), str) else None)
            for f in PERSON_SAVED:
                v = ans.get(f)
                if isinstance(v, date): v = v.isoformat()          # المباشرة لأول مرة
                put(f, v if isinstance(v, str) else None)
            wp = ans.get("work_place")
            if wp and wp.get("name") and (row.get("place") or {}).get("name") != wp["name"]:
                put("place", {"name": wp["name"], "kind": wp.get("kind") or ""})
            for field, lk in SAVED_LISTS.items():      # جهات التأييد وأغراضه: الأحدث أولاً بلا تكرار
                val = ans.get(field)
                if isinstance(val, str) and val:
                    old = d.get(lk, [])
                    new = [val] + [x for x in old if party_key(x) != party_key(val)]
                    if new != old: d[lk] = new; changed = True
            for k in PLACE_KEYS | {"place"}:
                pl = ans.get(k)
                if pl and pl.get("name"):
                    changed |= add_place(d, pl["name"], pl.get("kind") or "جهة")
            d["_changed"] = changed
        self.data = d
        self.init_orders(d, self.data_path)

    def _save_data_safely(self, data):
        """يحفظ البيانات ذرياً، مع نسخة مؤرخة من الملف السابق قبل استبداله."""
        save_data(data, self.data_path)

    def refresh_data(self):
        """يعيد قراءة data.json من القرص (تعديلات صفحة الموظفين) قبل أمر جديد."""
        if self.data_path.exists():
            self.init_orders(load_data(self.data_path), self.data_path)

    def person_card(self, A, key="person"):
        """بيانات الموظف كما في الأمر الحالي (لنافذة «بيانات الموظف» في معاينة الويب): القيم المجابة فوق المحفوظة."""
        if not isinstance(A.get(key), Parsed): return None
        p = dict(A[key].value)
        val = lambda k: A[k].value if isinstance(A.get(k), Parsed) and A[k].value not in (None, "") else None
        female = bool(female_in(A)) if key == "person" else (p.get("gender") == "f" or bool(val("gender")))
        job = val("job_desc") if key == "person" else None
        job = job or p.get("job_desc", "")
        job, home = O.split_home(job)
        raw = p.get("job_desc", "")
        if raw and O.g(job, female) == O.g(raw, female): job = raw     # لم يتغير: صيغة [مذكر/مؤنث] المحفوظة كما هي
        out = {"name": p.get("name", ""), "gender": p.get("gender") or ("f" if female else "m"),
               "staff": val("staff") or p.get("staff", ""), "job_desc": job,
               "place": p.get("place") or {"name": "", "kind": ""}, "specialty": val("specialty") or p.get("specialty", ""),
               "position": p.get("position", ""), "home_school": val("home_school") or home or p.get("home_school", "")}
        for f in ("job_title", "grade", "stage", "first_start"):
            v = val(f) or p.get(f, "")
            out[f] = v.isoformat() if isinstance(v, date) else (v or "")
        out["leave_prior"] = self.leave_prior_of(out["name"])      # الرصيد السابق: يظهر في النموذج ولا يُمسح بالحفظ
        try:
            out["indb"] = any(x["name"] == out["name"] for x in load_data(self.data_path).get("people", []))
        except Exception:
            out["indb"] = False
        return out

    def reload_person(self, A, name, key="person"):
        """حُفظت بيانات الموظف من نافذة المعاينة: يُعاد تحميله من القاعدة وتُستبدل حقوله في الأمر (فيتحدث فوراً)."""
        self.refresh_data()
        r = self.people.match(name)
        if r.status != "ok" or not isinstance(r.value, dict):
            self.say("لم أجد الموظف بعد الحفظ. راجع صفحة الموظفين.")
            return
        row = r.value
        A[key] = Parsed("ok", row, row["name"])
        A.pop("gender", None) if key == "person" and row.get("gender") else None
        if key != "person":                          # الإجازة الاعتيادية: الاسم + الملاك + المكان
            if row.get("staff"): A["staff"] = Parsed("ok", row["staff"], STAFF_LABEL.get(row["staff"], row["staff"]))
            if row.get("home_school"): A["home_school"] = Parsed("ok", row["home_school"], row["home_school"])
            return
        fem = row.get("gender") == "f"
        if row.get("job_desc"):
            job = O.g(row["job_desc"], fem)
            A["job_desc"] = Parsed("ok", job, job)
        if row.get("staff"): A["staff"] = Parsed("ok", row["staff"], STAFF_LABEL.get(row["staff"], row["staff"]))
        if "home_school" in A or row.get("home_school"):
            h = row.get("home_school") or None
            A["home_school"] = Parsed("ok", h, h or "تخطي")
        for f in ("specialty", "job_title", "grade", "stage", "first_start"):
            if f in A and row.get(f):
                v = row[f]
                if f == "first_start":
                    try: v = date.fromisoformat(v)
                    except ValueError: continue
                A[f] = Parsed("ok", v, str(row[f]))
        self.say("حدّثت بيانات الموظف في الأمر. راجع المعاينة ثم اعتمد.")

    def run_orders(self, ids, prefill=None):
        """prefill: إجابات جاهزة («أمر مشابه») ← يذهب مباشرة للمعاينة، ويُسأل فقط ما نقص."""
        self._ids = ids
        need, opt = O.needed_fields(ids)
        key = lambda k: ORDER.index(k) if k in ORDER else 99
        need, opt = sorted(need, key=key), sorted(opt, key=key)
        A, i = dict(prefill or {}), 0
        if not prefill:                # «مباشرة مدير مدرسة»: المتغيّر معروف من البداية فلا تُسأل أسئلة الصيغة العامة (جهة الملاك)
            for k, v in (getattr(self, "_preset", {}) or {}).items(): A[k] = Parsed("ok", v, v, auto=True)
        jump = bool(prefill)       # بعد كل جواب: إلى أول سؤال بلا جواب (أو المعاينة)
        edit = False               # يُسأل حقل واحد اختير من «تعديل حقل»
        back = False               # آخر حركة رجوع ← الجواب التلقائي يُتخطى للسؤال الذي قبله
        while True:
            if O.SPEC["clauses"][ids[0]].get("variant_field") or O.SPEC["clauses"][ids[0]].get("basis_by"):   # الأسئلة تتغير حسب المتغيّر/الاستناد
                need, opt = O.needed_fields(ids, ans={k: r.value for k, r in A.items() if isinstance(r, Parsed)})
                need, opt = sorted(need, key=key), sorted(opt, key=key)
            old = names if "names" in locals() else None
            keys = self.active_o(A, need, opt)
            names = [k for k, _ in keys]
            if old and old != names and not jump:      # تغيّرت القائمة (المتغيّر، الجنس…): الموضع بعد السؤال السابق بالاسم لا بالرقم
                if 0 < i <= len(old) and old[i - 1] in names: i = names.index(old[i - 1]) + 1
                elif i < len(old) and old[i] in names: i = names.index(old[i])
            if jump:
                i = next((j for j, k in enumerate(names) if k not in A), len(keys))
            if i >= len(keys):
                jump = False
                self.draft_o(ids, A, None)
                r = self.preview_o(ids, A)
                if r == "approve": return self.save_o(ids, A)
                if r == CANCEL: return None
                if isinstance(r, tuple) and r[0] == "person":     # «بيانات الموظف» حُفظت من نافذة المعاينة
                    self.reload_person(A, r[1])
                    continue
                if r == EDIT:
                    k = self.choose_edit(names, A)
                    if k in names: i, edit = names.index(k), True
                    continue
                i, back = len(keys) - 1, True
                continue
            k, optional = keys[i]
            self._editing = edit
            self.draft_o(ids, A, k)
            self._feed = (ids, names, None if edit else k)      # «تعديل حقل» يُسأل فعلاً (لا قيمة من الصورة)
            try:
                r = self.step_o(k, optional, A)
                self.photo_got(k, r)          # القيمة كما خرجت من الخطوة (رقم الكتاب بتاريخه، المكان بنوعه)
            finally:
                self._editing = False
                self._feed = None
            if r == CANCEL: return None
            if r == BACK:
                if edit or jump: edit, jump = False, True        # أثناء التعديل: رجوع = العودة للمعاينة
                elif i == 0: return BACK                         # رجوع من أول سؤال ← قائمة أنواع الأوامر
                else: i, back = i - 1, True
                continue
            if back and r.auto and i > 0:
                A[k] = r; i -= 1                  # لم يُسأل، فالرجوع يكمل للسؤال الذي قبله
                continue
            back = False
            if (edit or jump) and k in PERSON_DEPENDENTS and k in A and A[k].value != r.value:
                for dep in PERSON_DEPENDENTS[k]: A.pop(dep, None)
            A[k] = r
            i += 1
            if edit: edit, jump = False, True
