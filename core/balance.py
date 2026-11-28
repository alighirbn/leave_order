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


def summary(name, row=None, category=None, on=None, path=None, exclude=None):
    """الرصيد في الفترة التي يقع فيها on (اليوم افتراضياً).
    exclude: ملف لا يُحسب (الأمر نفسه عند إعادة حسابه)."""
    on = on or date.today()
    kind = kind_of(row, category)
    start, end, label, inside = period(kind, on)
    items = [(d, n, f) for d, n, f in leaves_of(name, path) if start <= d <= end and f != exclude]
    used, q = sum(n for _, n, _ in items), quota(kind)
    return {"kind": kind, "kind_label": KIND_LABEL[kind], "quota": q, "used": used, "left": q - used,
            "period": label, "from": start.isoformat(), "to": end.isoformat(), "inside": inside,
            "items": [{"start": d.isoformat(), "days": n, "file": f} for d, n, f in items]}


def days_word(n, nom=False):
    """nom: الرفع بعد «المتبقي» («يومان»)؛ وإلا «يومين» بعد حرف الجر."""
    from core.leave import duration_words
    if n <= 0: return "لا شيء"
    return "يومان" if (nom and n == 2) else duration_words(n)


def line(s):
    """سطر واحد للحوار: «رصيد الإجازات (كادر تعليمي، العام الدراسي 2026-2027): استُعمل يومان من 7، المتبقي خمسة أيام.»"""
    left = s["left"]
    tail = f"المتبقي {days_word(left, True)}" if left >= 0 else f"تجاوز الرصيد بـ {days_word(-left)}"
    return (f"رصيد الإجازات ({s['kind_label']}، {s['period']}): استُعمل {s['used']} من {s['quota']}، {tail}.")


def fmt_iso(s):
    """«2027-07-30» ← «30/7/2027»."""
    d = date.fromisoformat(s)
    return f"{d.day}/{d.month}/{d.year}"
