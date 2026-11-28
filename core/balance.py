"""رصيد الإجازات الاعتيادية لكل موظف (طلب المستخدم 2026-11-28).

فئتان (ضوابط الوزارة كما بيّنها المستخدم):
- **الكادر التعليمي** (معلم، مدرس، معاون، مدير مدرسة/مركز): العام الدراسي من 1/9 لغاية 30/7، والرصيد 7 أيام.
  آب = العطلة الصيفية (خارج العام الدراسي).
- **الإداريون** (موظفو الأقسام والشعب والوحدات والديوان): السنة الميلادية، والرصيد 36 يوماً
  (قانون الخدمة المدنية 24 لسنة 1960 م43: يوم عن كل عشرة أيام خدمة).

المستعمل = مجموع أيام الإجازات الاعتيادية في orders/archive.csv التي تبدأ في الفترة (قراءة فقط).
لا يُحسب المدوَّر من السنوات السابقة (الإداري يتراكم رصيده حتى 180 يوماً): لا بيانات له في النظام.
الأرقام قابلة للتغيير من settings.json: "leave_quota": {"teaching": 7, "admin": 36}، و"academic_year_end": "07-30".
"""
import csv
from datetime import date

from core.paths import OUTPUT, SETTINGS_FILE
from core.parsers import norm

TEACHING, ADMIN = "teaching", "admin"
KIND_LABEL = {TEACHING: "كادر تعليمي", ADMIN: "موظف إداري"}
DEFAULT_QUOTA = {TEACHING: 7, ADMIN: 36}
ARCHIVE = OUTPUT / "archive.csv"


def _settings():
    import json
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def quota(kind):
    q = (_settings().get("leave_quota") or {}).get(kind)
    return int(q) if q else DEFAULT_QUOTA[kind]


def kind_of(row=None, category=None):
    """الفئة من فئة الإجازة إن عُرفت (employee ← إداري، والباقي تعليمي)، وإلا من بيانات الموظف."""
    if category:
        return ADMIN if category == "employee" else TEACHING
    row = row or {}
    job = norm(row.get("job_desc", ""))
    pkind = (row.get("place") or {}).get("kind", "")
    at_school = pkind in ("مدرسة", "مركز")
    if any(w in job for w in ("معلم", "مدرس", "معاون")):
        return TEACHING
    if (row.get("position") in ("مدير", "معاون") or job.lstrip("[").startswith("مدير")) and (at_school or "مدرس" in job or "مركز" in job):
        return TEACHING
    if "موظف" in job or pkind in ("قسم", "ديوان", "جهة", "شعبة"):
        return ADMIN
    return TEACHING if at_school else ADMIN


def period(kind, d):
    """(البداية، النهاية، الاسم، داخل الفترة؟) للفترة التي يقع فيها d.
    التعليمي: آب يُنسب للعام الدراسي المنتهي ويُعلَّم خارجه (العطلة الصيفية)."""
    if kind == ADMIN:
        return date(d.year, 1, 1), date(d.year, 12, 31), f"سنة {d.year}", True
    s = _settings()
    sm = int(s.get("academic_year_start_month", 9))
    em, ed = (int(x) for x in str(s.get("academic_year_end", "07-30")).split("-"))
    y = d.year if d.month >= sm else d.year - 1
    start, end = date(y, sm, 1), date(y + 1, em, ed)
    return start, end, f"العام الدراسي {y}-{y + 1}", start <= d <= end


def _key(name):
    return norm(name or "").replace(" ", "")


def leaves_of(name, path=None):
    """الإجازات الاعتيادية المحفوظة للموظف: [(تاريخ البداية، الأيام، الملف)] بالأقدم أولاً."""
    path = path or ARCHIVE
    out, k = [], _key(name)
    if not k or not path.exists():
        return out
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if _key(r.get("الاسم")) != k:
                continue
            try:
                out.append((date.fromisoformat(r["البداية"]), int(r["الأيام"]), r.get("الملف", "")))
            except (KeyError, ValueError):
                continue
    return sorted(out)


def prior_of(row):
    """الرصيد السابق المُدخل يدوياً (قبل النظام) من صف الموظف: {regular|carry|sick: (التاريخ، الأيام)}.
    regular: اعتيادية مستعملة في الفترة التي أُدخل فيها؛ carry: المدوَّر للإداري من السنوات السابقة (لسنة إدخاله، ثم يُدوَّر)؛
    sick: مرضية مستعملة في الخمس سنوات قبل تاريخ إدخاله."""
    out = {}
    for k, v in ((row or {}).get("leave_prior") or {}).items():
        try:
            if int(v["days"]) > 0:
                out[k] = (date.fromisoformat(v["date"]), int(v["days"]))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def admin_max():
    return int(_settings().get("leave_admin_max", 180))


def _used_in(name, start, end, path, exclude, prior):
    items = [(d, n, f) for d, n, f in leaves_of(name, path) if start <= d <= end and f != exclude]
    if "regular" in prior and start <= prior["regular"][0] <= end:
        items.append((prior["regular"][0], prior["regular"][1], PRIOR))
    return sorted(items)


PRIOR = "__prior__"            # «ملف» الرصيد السابق المُدخل يدوياً (لا يُفتح)


def summary(name, row=None, category=None, on=None, path=None, exclude=None):
    """الرصيد في الفترة التي يقع فيها on (اليوم افتراضياً).
    exclude: ملف لا يُحسب (الأمر نفسه عند إعادة حسابه). الإداري: المدوَّر المُدخل يُضاف ويُدوَّر سنة بسنة (حتى leave_admin_max)."""
    on = on or date.today()
    kind = kind_of(row, category)
    start, end, label, inside = period(kind, on)
    prior = prior_of(row)
    items = _used_in(name, start, end, path, exclude, prior)
    base = quota(kind)
    carry = 0
    if kind == ADMIN and "carry" in prior and prior["carry"][0].year <= on.year:
        cap = admin_max()
        carry = prior["carry"][1]
        for y in range(prior["carry"][0].year, on.year):       # يُدوَّر: المتبقي من كل سنة إلى التي بعدها
            used_y = sum(n for _, n, _ in _used_in(name, date(y, 1, 1), date(y, 12, 31), path, exclude, prior))
            carry = max(0, min(carry + base, cap) - used_y)
        carry = min(carry, max(cap - base, 0))
    used, q = sum(n for _, n, _ in items), base + carry
    return {"kind": kind, "kind_label": KIND_LABEL[kind], "quota": q, "base": base, "carry": carry,
            "used": used, "left": q - used, "prior": prior.get("regular", (None, 0))[1] if any(f == PRIOR for *_, f in items) else 0,
            "period": label, "from": start.isoformat(), "to": end.isoformat(), "inside": inside,
            "items": [{"start": d.isoformat(), "days": n, "file": f} for d, n, f in items if f != PRIOR]}


def days_word(n, nom=False):
    """nom: الرفع بعد «المتبقي» («يومان»)؛ وإلا «يومين» بعد حرف الجر."""
    from core.leave import duration_words
    if n <= 0: return "لا شيء"
    return "يومان" if (nom and n == 2) else duration_words(n)


def line(s):
    """سطر واحد للحوار: «رصيد الإجازات (كادر تعليمي، العام الدراسي 2026-2027): استُعمل يومان من 7، المتبقي خمسة أيام.»"""
    left = s["left"]
    tail = f"المتبقي {days_word(left, True)}" if left >= 0 else f"تجاوز الرصيد بـ {days_word(-left)}"
    of = f"{s['quota']}" + (f" ({s['base']} للسنة و{s['carry']} مدوَّر)" if s.get("carry") else "")
    pre = f" (منها {s['prior']} قبل النظام)" if s.get("prior") else ""
    return (f"رصيد الإجازات ({s['kind_label']}، {s['period']}): استُعمل {s['used']}{pre} من {of}، {tail}.")


def fmt_iso(s):
    """«2027-07-30» ← «30/7/2027»."""
    d = date.fromisoformat(s)
    return f"{d.day}/{d.month}/{d.year}"


# ================= الإجازة المرضية (منفصلة عن الاعتيادية) =================
# قانون الخدمة المدنية 24/1960 المعدل كما أرسله المستخدم 2026-11-28 (للكادر التعليمي والإداريين سواء):
# - الاستحقاق: 30 يوماً براتب تام عن كل سنة خدمة كاملة (من first_start).
# - المرة الواحدة (إجازات متصلة): حتى 120 يوماً براتب تام، ثم 90 بنصف راتب.
# - الخمس سنوات السابقة لانتهاء الإجازة: حتى 180 براتب تام و180 بنصف راتب.
# - تحت التجربة (أقل من سنة خدمة): 30 براتب تام و45 بنصف راتب.
# المستعمل من orders/archive.jsonl (أوامر sick_leave). لا يُعرف ما قبل النظام، ولا الأمراض الخاصة (تعليمات العجز الصحي).
SICK = {"year_full": 30, "once_full": 120, "once_half": 90, "five_full": 180, "five_half": 180,
        "prob_full": 30, "prob_half": 45}
ANSWERS = OUTPUT / "archive.jsonl"


def sick_rules():
    return {**SICK, **(_settings().get("sick_leave_rules") or {})}


def sick_leaves_of(name, path=None):
    """[(البداية، الأيام، الملف)] لأوامر الإجازة المرضية المحفوظة للموظف، بالأقدم أولاً."""
    import json
    path = path or ANSWERS
    out, k = [], _key(name)
    if not k or not path.exists():
        return out
    for ln in path.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(ln)
            if "sick_leave" not in (rec.get("ids") or []):
                continue
            a = rec.get("answers") or {}
            if _key(((a.get("person") or {}).get("v") or {}).get("name")) != k:
                continue
            st = (a.get("from_date") or {}).get("v") or {}
            out.append((date.fromisoformat(st["__date"]), int(a["leave_days"]["v"]), rec.get("file", "")))
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return sorted(out)


def _end(start, days):
    from datetime import timedelta
    return start + timedelta(days=days - 1)


def _years_back(d, n):
    try:
        return d.replace(year=d.year - n)
    except ValueError:                       # 29 شباط
        return d.replace(year=d.year - n, day=28)


def service_years(first_start, on):
    """سنوات الخدمة الكاملة من first_start (ISO أو date)، أو None إن لم يُعرف."""
    if not first_start:
        return None
    try:
        fs = first_start if isinstance(first_start, date) else date.fromisoformat(str(first_start)[:10])
    except ValueError:
        return None
    y = on.year - fs.year - ((on.month, on.day) < (fs.month, fs.day))
    return max(y, 0)


def sick_assess(name, first_start=None, start=None, days=0, path=None, exclude=None, row=None):
    """تقييم إجازة مرضية جديدة (start، days) على المحفوظ: كم براتب تام، وكم بنصف راتب، وكم تتجاوز، ولماذا.
    بلا days: الوضع الحالي فقط (للعرض)."""
    from datetime import timedelta
    R = sick_rules()
    start = start or date.today()
    items = [(d, n, f) for d, n, f in sick_leaves_of(name, path) if f != exclude]
    pr = prior_of(row).get("sick")
    if pr:                                   # مرضية قبل النظام: مجموعها بتاريخ إدخالها (تبقى في نافذة الخمس سنوات 5 سنوات منه)
        items.append((pr[0], pr[1], PRIOR))
    end = _end(start, days) if days else start
    w0 = _years_back(end, 5) + timedelta(days=1)
    prior5 = sum(n for d, n, f in items if w0 <= d <= end and (d < start or f == PRIOR))
    years = service_years(first_start, start)
    probation = years == 0
    # المرة الواحدة: الإجازات المتصلة قبلها (تنتهي في اليوم السابق أو تتداخل)
    chain, cur = 0, start
    for d, n, f in sorted(items, reverse=True):
        if f != PRIOR and d < cur and _end(d, n) >= cur - timedelta(days=1):
            chain += n; cur = d
    total = sum(n for d, n, f in items if d < start or f == PRIOR)
    out = {"prior5": prior5, "five_full": R["five_full"], "five_half": R["five_half"], "chain": chain,
           "years": years, "probation": probation, "total": total, "items": [x for x in items if x[2] != PRIOR],
           "prior": pr[1] if pr else 0,
           "entitled": None if years is None else R["year_full"] * years}
    if not days:
        return out
    full_caps = {"five": R["five_full"] - prior5, "once": R["once_full"] - chain}
    half_caps = {"five": R["five_half"] - max(prior5 - R["five_full"], 0),
                 "once": R["once_half"] - max(chain - R["once_full"], 0)}
    if probation:
        full_caps["prob"] = R["prob_full"] - total
        half_caps["prob"] = R["prob_half"] - max(total - R["prob_full"], 0)
    elif years is not None:
        full_caps["year"] = R["year_full"] * years - total
    full = max(0, min(days, *full_caps.values()))
    half = max(0, min(days - full, *half_caps.values()))
    why = {"five": f"سقف الخمس سنوات ({R['five_full']} يوماً براتب تام)",
           "once": f"سقف المرة الواحدة ({R['once_full']} يوماً براتب تام)",
           "prob": f"سقف الموظف تحت التجربة ({R['prob_full']} براتب تام و{R['prob_half']} بنصف راتب)",
           "year": f"استحقاق سنوات الخدمة ({R['year_full']} × {years} = {out['entitled']} يوماً)"}
    out.update(full=full, half=half, unpaid=days - full - half,
               reasons=[why[k] for k, v in full_caps.items() if v < days] if full < days else [])
    return out


def years_word(n):
    """1 سنة، سنتان، 3–10 سنوات، 11+ سنة."""
    return "سنة واحدة" if n == 1 else "سنتان" if n == 2 else f"{n} سنوات" if 3 <= n <= 10 else f"{n} سنة"


def sick_line(s):
    """قبل سؤال المدة: «الإجازات المرضية (آخر 5 سنوات): استُعمل 20 من 180 يوماً براتب تام.»"""
    t = f"الإجازات المرضية (آخر 5 سنوات): استُعمل {s['prior5']}" + (f" (منها {s['prior']} قبل النظام)" if s.get("prior") else "") + f" من {s['five_full']} يوماً براتب تام"
    if s["prior5"] > s["five_full"]:
        t += f"، و{s['prior5'] - s['five_full']} من {s['five_half']} بنصف راتب"
    if s["probation"]:
        t += f"، وهو تحت التجربة (أقل من سنة خدمة)"
    elif s["years"] is not None and s["years"] < 6:
        t += f"، وخدمته {years_word(s['years'])} (الاستحقاق {s['entitled']} يوماً)"
    if s["chain"]:
        t += f"، وقبلها مباشرة إجازة متصلة {s['chain']} يوماً"
    return t + "."


def sick_pay(s):
    """«كلها براتب تام» أو «10 براتب تام و5 بنصف راتب و2 تتجاوز السقوف»."""
    if not s["half"] and not s["unpaid"]:
        return "كلها براتب تام"
    parts = [f"{s['full']} براتب تام"] if s["full"] else []
    if s["half"]: parts.append(f"{s['half']} بنصف راتب")
    if s["unpaid"]: parts.append(f"{s['unpaid']} تتجاوز سقوف الإجازة المرضية")
    return " و".join(parts)
