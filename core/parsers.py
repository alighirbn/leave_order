# -*- coding: utf-8 -*-
"""محلّلات الإجابات (قواعد وقوائم مغلقة، بدون ذكاء صناعي).
كل محلّل يرجع Parsed بحالة: ok (قبول) | choose (اختر من قائمة) | confirm (تأكيد) | retry (أعد)."""
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
import calendar
from rapidfuzz import fuzz

from core.leave import CATEGORIES, DAYS, day_name, fmt_date

_DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

def norm(s: str) -> str:
    s = s.translate(_DIG)
    s = re.sub(r"[\u064B-\u065F\u0640]", "", s)
    s = re.sub("[إأآٱ]", "ا", s)
    s = s.replace("ى", "ي").replace("ة", "ه")
    s = re.sub(r"[^\w\s/]", " ", s)
    return re.sub(r"\s+", " ", s).strip()

@dataclass
class Parsed:
    status: str
    value: object = None
    display: str = ""
    message: str = ""
    candidates: list = field(default_factory=list)   # [(display, value)]
    fallback: object = None                          # إدخال جديد يُعتمد إذا رفض المستخدم المطابقة
    auto: bool = False                               # اعتُمد بلا سؤال (محفوظ/افتراضي)؛ الرجوع يتخطاه

def retry(msg): return Parsed("retry", message=msg)

# ---------------- أوامر التحكم ----------------
COMMANDS = {
    "yes":     ["نعم", "نام", "ايوه", "اي", "صح", "صحيح", "تمام", "اكيد"],
    "no":      ["لا", "كلا", "لاء", "غلط"],
    "repeat":  ["اعاده", "اعاد", "كرر", "عيد", "اعد"],
    "back":    ["رجوع", "ارجع", "الرجوع", "رجعه", "للخلف"],
    "skip":    ["تخطي", "تجاوز", "اهمل"],
    "approve": ["اعتماد", "اعتمد", "اعتمده"],
    "cancel":  ["الغاء", "الغا", "الغي", "الغ"],
}

def parse_command(text, allowed):
    """يتعرف على أمر تحكم فقط من المسموح في هذه الخطوة (حتى لا يتحول اسم مثل «نعيم» إلى «نعم»)."""
    n = norm(text)
    if not n or len(n.split()) > 2:
        return None
    for cmd in allowed:
        if n in COMMANDS[cmd]:
            return cmd
    best, best_cmd = 0, None
    for cmd in allowed:
        for v in COMMANDS[cmd]:
            if len(v) <= 2:      # الكلمات القصيرة جداً: مطابقة تامة فقط
                continue
            r = fuzz.ratio(n, v)
            if r > best: best, best_cmd = r, cmd
    # 90 لا 85: الكلمات القصيرة بفرق حرف واحد كانت تُفهم أوامر («الاء» ← إلغاء، «كرار»/«سعيد» ← إعادة)
    return best_cmd if best >= 90 else None

# جواب نعم/لا بجملة قصيرة («اي اطبعه»، «توكل على الله»، «لا هسه لا»). بعد norm.
YES_WORDS = {"نعم", "نام", "ايوه", "ايو", "اي", "ايه", "اه", "صح", "صحيح", "تمام", "اكيد", "طبعا", "توكل", "توكلنا",
             "يلا", "يالله", "اوكي", "اوك", "ok", "okay", "موافق", "ماشي", "زين", "حاضر", "بلي", "بلى", "اكيدا", "اجل"}
NO_WORDS = {"لا", "كلا", "لاء", "غلط", "مو", "ماكو", "ما", "بعدين", "لاحقا", "مابي", "ماريد", "كافي", "اتركه", "اتركها"}
YES_PHRASES = ("على الله", "توكل على الله", "خلي يطبع")
# فيها كلمة نفي لكنها موافقة: تُفحص قبل «لا»
YES_DESPITE_NO = ("مو مشكله", "ما مشكله", "ماكو مشكله", "لا مشكله", "ما عندي مانع", "ماكو مانع", "لا مانع", "لا باس", "ما يخالف", "مايخالف")


def parse_yes_no(text, yes_extra=()):
    """'yes' | 'no' | None من جواب قصير (حتى 6 كلمات). «لا» بأي مكان تغلب (‏«لا تطبع»‏).
    yes_extra: كلمات «نعم» خاصة بالسؤال (مثل «اطبع» لسؤال الطباعة)."""
    n = norm(text)
    if not n or len(n.split()) > 6:
        return None
    toks = [t[1:] if t.startswith("و") and t[1:] in YES_WORDS | NO_WORDS else t for t in n.split()]
    if any(norm(p) in n for p in YES_DESPITE_NO):
        return "yes"
    if any(t in NO_WORDS for t in toks):
        return "no"
    extra = {norm(w) for w in yes_extra}
    if any(t in YES_WORDS or t in extra for t in toks) or any(norm(p) in n for p in YES_PHRASES):
        return "yes"
    cmd = parse_command(n, ["yes", "no"])               # أخطاء نطق بسيطة لكلمة واحدة («نعمم»)
    return cmd


# تخطي سؤال اختياري: «0»، «تخطي/تخطى/تجاوز»، «من غير اختصاص»، «بدون»، «ماكو»، «لا يوجد»…
_SKIP_HEAD = r"(?:بدون|بلا|من غير|من دون|ماكو|ما كو|مافي|ما في|لا يوجد|لايوجد|ما عنده|ما عندها|ماعنده|ماعندها|ما اكو|مااكو)"
_SKIP_WHAT = r"(?: (?:اي )?(?:اختصاص|تخصص|شي|شيء|عباره|اضافه|ملاحظه|مكان|ايام|يوم|جواب))?"
_SKIP_RE = re.compile(rf"^(?:{_SKIP_HEAD}{_SKIP_WHAT}|(?:خليه|اتركه|اتركها|خليها) (?:فارغ|فاضي|فارغه|فاضيه)|لا شي|لا شيء|ولا شي|التالي|عدي|عديه|سكيب|skip|next)$")


def is_skip(text):
    """هل الجواب «تخطَّ هذا السؤال الاختياري»؟ (عبارات مغلقة فقط، حتى لا تُفهم «بدون راتب» في الملاحظة تخطياً)."""
    n = norm(text)
    if not n:
        return False
    if n in ("0", "صفر") or parse_command(n, ["skip"]):
        return True
    return bool(_SKIP_RE.match(n))


def loose_command(text, allowed):
    """يلتقط أمر التحكم من داخل جملة (مثل «اعتماد للحفظ») ويتسامح مع أخطاء النطق البسيطة."""
    best, best_cmd = 0, None
    for tok in norm(text).split():
        for cmd in allowed:
            for v in COMMANDS[cmd]:
                r = (100 if tok == v else 0) if len(v) <= 2 else fuzz.ratio(tok, v)
                if r > best: best, best_cmd = r, cmd
    return best_cmd if best >= 75 else None

# ---------------- الأرقام ----------------
UNITS = {"صفر": 0, "واحد": 1, "واحده": 1, "احد": 1, "اثنين": 2, "اثنان": 2, "اثنتين": 2, "اثنا": 2, "اثني": 2,
         "ثلاثه": 3, "ثلاث": 3, "اربعه": 4, "اربع": 4, "خمسه": 5, "خمس": 5, "سته": 6, "ست": 6,
         "سبعه": 7, "سبع": 7, "ثمانيه": 8, "ثماني": 8, "ثمان": 8, "تسعه": 9, "تسع": 9, "عشره": 10, "عشر": 10}
TENS = {"عشرون": 20, "عشرين": 20, "ثلاثون": 30, "ثلاثين": 30, "اربعون": 40, "اربعين": 40, "خمسون": 50,
        "خمسين": 50, "ستون": 60, "ستين": 60, "سبعون": 70, "سبعين": 70, "ثمانون": 80, "ثمانين": 80,
        "تسعون": 90, "تسعين": 90}
HUNDREDS = {"مئه": 100, "مائه": 100, "ميه": 100, "مئتين": 200, "مائتين": 200, "مئتان": 200}
for _p, _v in {"ثلاث": 3, "اربع": 4, "خمس": 5, "ست": 6, "سبع": 7, "ثماني": 8, "ثمان": 8, "تسع": 9}.items():
    HUNDREDS[_p + "مئه"] = HUNDREDS[_p + "مائه"] = _v * 100
ALLNUM = {**UNITS, **TENS, **HUNDREDS}
ORDINALS = {"اول": 1, "الاول": 1, "ثاني": 2, "الثاني": 2, "ثالث": 3, "الثالث": 3, "رابع": 4, "الرابع": 4,
            "خامس": 5, "الخامس": 5, "سادس": 6, "السادس": 6, "سابع": 7, "السابع": 7, "ثامن": 8, "الثامن": 8,
            "تاسع": 9, "التاسع": 9, "عاشر": 10, "العاشر": 10}

def words_to_int(text):
    """'خمسة وعشرين' ← 25 ، 'ثمانية عشر' ← 18 ، '٢٣' ← 23. يرجع None إذا فيه كلمة غير مفهومة."""
    n = norm(text)
    if not n: return None
    if re.fullmatch(r"\d+", n): return int(n)
    toks, i, total = n.split(), 0, 0
    while i < len(toks):
        t = toks[i]
        cands = [t] + ([t[1:]] if t.startswith("و") and len(t) > 2 else [])
        c = next((c for c in cands if c in ALLNUM), None)
        if c is None: return None
        nxt = toks[i + 1] if i + 1 < len(toks) else None
        if c in UNITS and UNITS[c] < 10 and nxt in ("عشر", "عشره"):      # 11..19
            total += 10 + UNITS[c]; i += 2
        elif c in ("احد", "اثنا", "اثني") and nxt in ("عشر", "عشره"):
            total += 10 + UNITS[c]; i += 2
        else:
            total += ALLNUM[c]; i += 1
    return total

# ---------------- أرقام الكتب (العدد والتاريخ) ----------------
HUNDREDS = {"ميه": 100, "مئه": 100, "مايه": 100, "ماءه": 100, "ميتين": 200, "مئتين": 200, "مئتان": 200, "مائتين": 200,
            **{f"{w}{h}": v * 100 for w, v in (("ثلاث", 3), ("اربع", 4), ("خمس", 5), ("ست", 6), ("سبع", 7), ("ثمان", 8), ("تسع", 9))
               for h in ("ميه", "مئه", "مايه")}}
THOUSANDS = {"الف": 1000, "الاف": 1000, "الفين": 2000, "الفان": 2000}


def spoken_int(text):
    """عدد بالكلام حتى عشرات الآلاف: «ثلاثة عشر ألف وخمسمية» ← 13500، «44113» ← 44113. None إذا غير مفهوم."""
    n = norm(text)
    if not n: return None
    if re.fullmatch(r"\d+", n): return int(n)
    toks = n.split()
    total = cur = 0
    i = 0
    while i < len(toks):
        t = toks[i]
        t = t[1:] if t.startswith("و") and len(t) > 2 and (t[1:] in ALLNUM or t[1:] in HUNDREDS or t[1:] in THOUSANDS
                                                             or t[1:].isdigit()) else t
        nxt = toks[i + 1] if i + 1 < len(toks) else None
        if t.isdigit():
            cur += int(t)
        elif t in THOUSANDS:
            total += (cur or 1) * 1000 if t in ("الف", "الاف") else THOUSANDS[t]
            cur = 0
        elif t in HUNDREDS:
            cur += HUNDREDS[t]
        elif t in UNITS and nxt in ("ميه", "مئه", "مايه"):                 # «ثلاث مية»
            cur += UNITS[t] * 100; i += 1
        elif t in UNITS and UNITS[t] < 10 and nxt in ("عشر", "عشره"):     # 11..19
            cur += 10 + UNITS[t]; i += 1
        elif t in ("احد", "اثنا", "اثني") and nxt in ("عشر", "عشره"):
            cur += 10 + UNITS[t]; i += 1
        elif t in ALLNUM:
            cur += ALLNUM[t]
        else:
            return None
        i += 1
    return total + cur or None


REF_FILLER = {"رقم", "الرقم", "العدد", "عدد", "المرقم", "بالرقم", "الكتاب", "كتاب", "الامر", "امر", "البيان", "هو", "ذي", "مال"}


def _ref_num(toks):
    if not toks: return None
    if len(toks) == 1 and re.fullmatch(r"\w+(?:/\w+)*", toks[0]) and re.search(r"\d", toks[0]):
        return toks[0]                                              # 44113 أو 1/19/344 أو ث/11324
    # إملاء رقماً رقماً: «واحد ثلاثة اربعة صفر ثمانية» أو «1 3 4 0 8» ← 13408 (أضمن طريقة للأرقام الطويلة بالصوت)
    digits = []
    for t in toks:
        t2 = t[1:] if t.startswith("و") and len(t) > 1 else t
        if len(t2) == 1 and t2.isdigit(): digits.append(t2)
        elif t2 == "صفر" or (t2 in UNITS and UNITS[t2] < 10): digits.append(str(UNITS.get(t2, 0)))
        else: break
    if len(toks) >= 3 and len(digits) == len(toks):
        return "".join(digits)
    if sum(t.isdigit() for t in toks) > 1:                         # «13000 4 7 2026»: عدد ثم تاريخ، لا عدد واحد
        return None
    v = spoken_int(" ".join(toks))
    return str(v) if v else None


def parse_ref(text, today):
    """عدد الكتاب (وتاريخه إن قيل معه) ← Parsed((العدد، التاريخ أو None)).
    يقبل: «44113»، «ثلاثة عشر ألف»، «44113 في 20/10/2026»، «13000 4 7 2026» (بلا «في»).
    إذا التاريخ غير مفهوم يبقى العدد ويُسأل التاريخ وحده (بدل رفض الجواب كله)."""
    n = re.sub(r"\s*/\s*", "/", norm(text))
    toks = [t for t in n.split() if t not in REF_FILLER]
    if not toks:
        return retry("ما سمعت الرقم. قل الرقم فقط، مثل: 44113، أو اكتبه.")
    if "في" in toks:
        i = toks.index("في")
        num_t, date_t = toks[:i], toks[i + 1:]
    else:
        num_t, date_t = toks, []
    num = _ref_num(num_t)
    if num is None and not date_t and len(toks) > 1:              # «13000 4 7 2026»: أول كلمة العدد والباقي التاريخ
        num, date_t = _ref_num(toks[:1]), toks[1:]
    if num is None:
        return retry("ما فهمت الرقم. قل الرقم فقط، مثل: 44113، أو اكتبه.")
    d, r = None, None
    if date_t:
        r = parse_date(" ".join(date_t), today)
        d = r.value if r.status in ("ok", "confirm") else None
    shown = num + (f" في {d.day}/{d.month}/{d.year}" if d else "")
    if d and r.status == "confirm":                 # تاريخ بعيد عن اليوم: يُؤكَّد (وعند «لا» يُعاد السؤال)
        return Parsed("confirm", (num, d), shown, f"«{shown}»: التاريخ بعيد عن اليوم. هل هو صحيح؟")
    return Parsed("ok", (num, d), shown)


YEAR_FILLER = {"عام", "العام", "سنه", "السنه", "من", "لغايه", "ولغايه", "الى", "حتى", "في"}


def parse_year(text, today=None):
    """سنة: «2022»، «عام ٢٠٢٢»، «الفين واثنين وعشرين»، «22» ← 2022. بين 1970 والسنة القادمة."""
    today = today or date.today()
    toks = [t for t in norm(text).replace("/", " ").split() if t not in YEAR_FILLER]
    if not toks:
        return retry("ما سمعت السنة. قل السنة مثل: 2022.")
    j = "".join(toks)
    y = int(j) if j.isdigit() else spoken_int(" ".join(toks))
    if y is not None and j.isdigit() and len(j) == 2:          # «22» مكتوبة ← 2022 (لا «ثلاثة» بالكلام)
        y += 2000
    if y is None or not (1970 <= y <= today.year + 1):
        return retry(f"السنة غير مفهومة. قل السنة بأربعة أرقام، مثل: {today.year}.")
    return Parsed("ok", y, str(y))


def parse_national_id(text):
    """رقم البطاقة الوطنية الموحدة (12 رقماً عادةً): يُكتب أو يُملى رقماً رقماً. يُقبل 8 إلى 16 رقماً."""
    toks = [t for t in norm(text).split() if t not in ("رقم", "الرقم", "البطاقه", "الوطنيه", "الموحده", "هو")]
    d = re.sub(r"[\s\-/.]", "", " ".join(toks))
    if not d.isdigit():
        d = _ref_num(toks) or ""
    if not (d.isdigit() and 8 <= len(d) <= 16):
        return retry("رقم البطاقة غير مفهوم. اكتبه أو قله رقماً رقماً.")
    return Parsed("ok", d, d)


# ---------------- المدة ----------------
def parse_days(text):
    n = norm(text)
    if n in ("يومين", "يومان"): v = 2
    else:
        toks = [t for t in n.split() if t not in ("ايام", "يوم", "يوما", "لمده", "مده")]
        if not toks and "يوم" in n: v = 1
        else: v = words_to_int(" ".join(toks))
    if v is None or not 1 <= v <= 90:
        return retry("ما فهمت المدة. قل مثلاً: يومين، ثلاثة أيام، خمسة أيام.")
    return Parsed("ok", v, f"{v}")

# ---------------- التاريخ ----------------
MONTHS = {1: ["كانون الثاني", "يناير"], 2: ["شباط", "فبراير"], 3: ["اذار", "مارس"], 4: ["نيسان", "ابريل"],
          5: ["ايار", "مايو"], 6: ["حزيران", "يونيو"], 7: ["تموز", "يوليو"], 8: ["اب", "اغسطس"],
          9: ["ايلول", "سبتمبر"], 10: ["تشرين الاول", "اكتوبر"], 11: ["تشرين الثاني", "نوفمبر"],
          12: ["كانون الاول", "ديسمبر"]}
_ALIASES = [(num, norm(a)) for num, al in MONTHS.items() for a in al]

def find_month(toks):
    best = (0, None, None)
    for size in (2, 1):
        for i in range(len(toks) - size + 1):
            w = " ".join(toks[i:i + size])
            for num, alias in _ALIASES:
                if (size == 2) != (" " in alias): continue
                score = (100 if w == alias else 0) if len(alias) <= 2 else fuzz.ratio(w, alias)
                if score > best[0]: best = (score, num, (i, i + size))
    return best if best[0] >= 78 else None

# أيام نسبية (بعد norm): الفصحى والعراقية. «امس الاول»/«اول امس» = قبل يومين
REL_DAYS = {
    **dict.fromkeys(["اليوم", "هذا اليوم", "هسه", "الان"], 0),
    **dict.fromkeys(["امس", "البارحه", "بارحه", "البارح", "امس الماضي"], -1),
    **dict.fromkeys(["قبل البارحه", "قبل امس", "اول امس", "امس الاول", "اول البارحه", "قبل يومين"], -2),
    **dict.fromkeys(["غدا", "غد", "بكره", "باجر", "الغد"], 1),
    **dict.fromkeys(["بعد غد", "بعد غدا", "بعد بكره", "بعد باجر", "عقب باجر"], 2),
}


# أيام الأسبوع (بعد norm وبلا «ء»): رقمها في date.weekday() (الاثنين = 0). بـ«ال» أو بعد «يوم» فقط:
# «اثنين» وحدها تبقى العدد 2 («اثنين الشهر»)
WEEKDAYS = {"الاحد": 6, "الاثنين": 0, "الاتنين": 0, "الثنين": 0, "الثلاثا": 1, "الثلثا": 1, "الاربعا": 2,
            "الخميس": 3, "الجمعه": 4, "السبت": 5}
_WD_BARE = {k[2:]: v for k, v in WEEKDAYS.items()}            # بعد «يوم»: «يوم احد»
WEEK_NEXT = {"القادم", "القادمه", "الجاي", "الجايه", "الياي", "اليايه", "المقبل", "المقبله", "التالي", "الجاييه"}
WEEK_PAST = {"الماضي", "الماضيه", "الفايت", "الفات", "الفاتت", "السابق", "السابقه", "المنصرم", "الفايته"}
_WD_FILLER = {"يوم", "في", "هذا", "هذه", "هاذ", "هاي", "اللي", "الي", "ال", "اسبوع", "الاسبوع", "من"}


def parse_weekday(n, today):
    """«الأحد القادم/الجاي»، «الاثنين الماضي/الفايت»، «الأحد» وحدها (الأقرب: اليوم نفسه، أو خلال 3 أيام قادمة، وإلا الماضي).
    «الأسبوع الجاي/الماضي» يدفع أسبوعاً كاملاً عن الأقرب في الاتجاه. يرجع date أو None (ليس يوماً من الأسبوع)."""
    toks = n.replace("ء", "").split()
    wd, rest, after_yom = None, [], False
    for t in toks:
        if wd is None and (t in WEEKDAYS or (after_yom and t in _WD_BARE)):
            wd = WEEKDAYS.get(t, _WD_BARE.get(t))
        else:
            rest.append(t)
        after_yom = t == "يوم"
    if wd is None:
        return None
    joined = " ".join(rest)
    week = "اسبوع" in joined
    direction = None
    if any(t in WEEK_NEXT or t in ("جاي", "ياي") for t in rest):
        direction = "next"
    elif any(t in WEEK_PAST or t == "فات" for t in rest):
        direction = "past"
    if any(t not in _WD_FILLER | WEEK_NEXT | WEEK_PAST | {"جاي", "ياي", "فات"} for t in rest):
        return None                                      # كلام آخر مع اليوم (تاريخ بالأرقام…): لا نخمّن
    fwd = (wd - today.weekday()) % 7                     # كم يوماً للقادم (0 = اليوم نفسه)
    if week and direction:                               # «الأحد الأسبوع الجاي»: الأسبوع يبدأ السبت (كالعراق)
        start = today - timedelta(days=(today.weekday() - 5) % 7) + timedelta(days=7 if direction == "next" else -7)
        return start + timedelta(days=(wd - 5) % 7)
    if direction == "next":
        delta = fwd or 7
    elif direction == "past":
        delta = -((today.weekday() - wd) % 7 or 7)
    else:
        delta = fwd if fwd <= 3 else fwd - 7
    return today + timedelta(days=delta)


def parse_date(text, today):
    n = norm(text)
    if not n: return retry("ما سمعت التاريخ.")
    rel = REL_DAYS.get(re.sub(r"^(يوم|في) ", "", n))          # «يوم امس»، «في البارحه»
    d = today + timedelta(days=rel) if rel is not None else None
    said_wd = None
    if d is None and not re.search(r"\d", n):
        d = parse_weekday(n, today)                           # «الاحد الجاي»، «الاثنين الماضي»، «الخميس»
    if d is None:
        # تاريخ مع اسم يومه («الاثنين 23/11/2026» كما يعرضه النظام): يُشال الاسم ويُقارن بيوم التاريخ بعد قراءته
        toks = n.split()
        for i, t in enumerate(toks):
            if t.replace("ء", "") in WEEKDAYS:
                said_wd = WEEKDAYS[t.replace("ء", "")]
                n = " ".join(toks[:i] + toks[i + 1:])
                n = re.sub(r"^يوم\s+", "", n.strip())
                break
    if d is None:
        # أي خليط من الفواصل: «18/10 2016»، «18 10/2026»، «18-10-2026» (التعرف على الصوت يخلطها)
        m = re.fullmatch(r"(\d{1,2})\s*[/ .\-]\s*(\d{1,2})(?:\s*[/ .\-]\s*(\d{2,4}))?", n)
        last = False
        if m:
            day, mon, yr = int(m[1]), int(m[2]), m[3]
            year = (int(yr) + (2000 if len(yr) == 2 else 0)) if yr else None
        else:
            toks = n.split()
            yr = next((t for t in toks if re.fullmatch(r"20\d\d", t)), None)
            if yr: toks.remove(yr)
            fm = find_month(toks)
            mon = None
            if fm:
                _, mon, (a, b) = fm
                toks = toks[:a] + toks[b:]
            toks = [t for t in toks if t not in ("من", "شهر", "الشهر", "يوم", "في")]
            has_month_word = "الشهر" in n.split() or "شهر" in n.split()
            if mon is None and (has_month_word or toks):
                mon = today.month
            year = int(yr) if yr else None
            if toks == ["اخر"]:
                day = 31          # آخر الشهر: يُحسب بعد اختيار السنة (شباط الكبيسة)
            elif len(toks) == 1 and toks[0] in ORDINALS:
                day = ORDINALS[toks[0]]
            else:
                day = words_to_int(" ".join(toks)) if toks else None
            last = toks == ["اخر"]
        if day is None or mon is None or not 1 <= day <= 31 or not 1 <= mon <= 12:
            return retry("ما فهمت التاريخ. قل مثلاً: اليوم، أمس، الأحد القادم، الاثنين الماضي، ثلاثة وعشرين أيلول، أو أول الشهر.")
        if year is None:
            # السنة تُختار أولاً (الأقرب ±6 أشهر) ثم يُتحقق من اليوم، حتى يُقبل 29 شباط للسنة الكبيسة القادمة
            year = today.year
            probe = date(year, mon, min(day, calendar.monthrange(year, mon)[1]))
            if probe < today - timedelta(days=180): year += 1
            elif probe > today + timedelta(days=185): year -= 1
        if last:
            day = calendar.monthrange(year, mon)[1]
        try:
            d = date(year, mon, day)
        except ValueError:
            return retry("هذا التاريخ غير صحيح (اليوم غير موجود في الشهر). أعد التاريخ.")
    shown = f"{day_name(d)} {fmt_date(d)}"
    if said_wd is not None and d.weekday() != said_wd:      # قال «الأحد 23/11» و23/11 يوم الاثنين: أحدهما خطأ
        wrong = DAYS[said_wd]
        return Parsed("confirm", d, shown, f"{fmt_date(d)} يوم {day_name(d)} وليس {wrong}. هل التاريخ صحيح؟")
    if abs(d.year - today.year) >= FAR_YEARS:       # سنة خطأ من التعرف على الصوت غالباً (قال 2026 فكُتبت 2016)
        return Parsed("confirm", d, shown, f"التاريخ {fmt_date(d)} بعيد عن اليوم. هل هو صحيح؟")
    return Parsed("ok", d, shown)

FAR_YEARS = 2       # سنة تبعد سنتين فأكثر عن السنة الحالية تُؤكَّد مرة (أمر سابق من السنة الماضية طبيعي)

# ---------------- القوائم المغلقة: الفئة والجنس ----------------
_STEMS = [("employee", "موظف"), ("principal", "مدير"), ("assigned", "مكلف"), ("teacher", "معلم"), ("teacher", "مدرس")]
_PRIORITY = ["employee", "principal", "assigned", "teacher"]

def parse_category(text):
    found = set()
    for t in norm(text).split():
        if len(t) < 3: continue
        # الجذر الموجود حرفياً في الكلمة أولاً، والتشابه فقط إن لم يوجد (كانت «مدرس» ← مدير لأن تشابهما 75)
        exact = {cat for cat, stem in _STEMS if stem in t}
        found |= exact or {cat for cat, stem in _STEMS if fuzz.ratio(t, stem) >= 75}
    for cat in _PRIORITY:
        if cat in found:
            return Parsed("ok", cat, CATEGORIES[cat]["label"])
    return retry("ما فهمت الفئة. قل: معلم، معلم مكلف، مدير مدرسة، أو موظف في المديرية.")

_GENDER = {False: ["ذكر", "رجل", "مذكر", "ولد"], True: ["انثي", "امراه", "مؤنث", "بنت", "سيده"]}

def parse_gender(text):
    n, best, val = norm(text), 0, None
    for female, al in _GENDER.items():
        for a in al:
            r = 100 if n == a else fuzz.ratio(n, a)
            if r > best: best, val = r, female
    if best < 75: return retry("ما فهمت. قل: ذكر أو أنثى.")
    return Parsed("ok", val, "أنثى" if val else "ذكر")

# ---------------- الأسماء (مطابقة مع القاعدة) ----------------
class NameIndex:
    def __init__(self, rows):
        self.rows = rows                       # [{"name":..., "gender": "m"/"f"/""}]
        self.norms = [norm(r["name"]) for r in rows]

    def names(self): return [r["name"] for r in self.rows]

    def new_entry(self, raw):
        """صف جديد بالاسم المكتوب، مع بقاء الحقول الأخرى فارغة ليُسأل عنها لاحقاً."""
        keys = list(self.rows[0].keys()) if self.rows else ["name"]
        row = {k: "" for k in keys}
        row["name"] = raw
        row.setdefault("gender", "")
        return row

    def match(self, text):
        raw = text.strip()
        n = norm(raw)
        if not n: return retry("ما سمعت الاسم.")
        scores = sorted(((fuzz.WRatio(n, nm), i) for i, nm in enumerate(self.norms)), reverse=True)
        if not scores or scores[0][0] < 60:
            row = self.new_entry(raw)
            row["kind"] = ""
            return Parsed("confirm", row, raw,
                          f"«{raw}» غير موجود في القاعدة. أعتمده كإدخال جديد؟ (نعم / لا)")
        best = scores[0][0]
        near = [(s, i) for s, i in scores[:3] if s >= best - 12 and s >= 60]
        # المطابقة الحرفية فقط تُقبل بصمت. أي تشابه آخر يُعرض على المستخدم
        # حتى يستطيع اعتماد اسم جديد يشبه اسماً محفوظاً (مثل اسمين لنفس العائلة).
        if n == self.norms[scores[0][1]]:
            r = self.rows[scores[0][1]]
            return Parsed("ok", r, r["name"])
        # عند الرفض (لا) نعرض على المستخدم اعتماد ما كتبه كإدخال جديد
        fallback = Parsed("ok", self.new_entry(raw), raw)
        if isinstance(fallback.value, dict):
            fallback.value["kind"] = ""
        if len(near) == 1:
            r = self.rows[near[0][1]]
            return Parsed("confirm", r, r["name"], f"تقصد «{r['name']}»؟ (نعم / لا)",
                          fallback=fallback)
        return Parsed("choose", candidates=[(self.rows[i]["name"], self.rows[i]) for _, i in near],
                      fallback=fallback)

def parse_choice(text, n):
    """'الثاني' ← 1 (فهرس)، يرجع None إذا ما فهم."""
    t = norm(text).replace("ال", "", 1) if norm(text).startswith("ال") else norm(text)
    v = ORDINALS.get(t) or ORDINALS.get(norm(text)) or words_to_int(text)
    return v - 1 if v and 1 <= v <= n else None
