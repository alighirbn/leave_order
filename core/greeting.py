"""ترحيب المساعد عند بدء الجلسة.

أول جلسة في اليوم: البسملة والصلاة على محمد وآل محمد، تحية الوقت (و«جمعة مباركة» يوم الجمعة)،
وفضيلة واحدة من greetings.json بالتسلسل (لا تتكرر حتى تمر كلها)، ودعاء بالتوفيق.
الجلسات التالية في نفس اليوم: تحية قصيرة فقط.
المناسبات (occasions في greetings.json) بالتاريخ الهجري المحسوب بلا إنترنت (التقويم الجدولي، قد يختلف يوماً
عن الرؤية: settings.json hijri_offset يصحّحه): اليوم نفسه بعبارته، والقريبة خلال occasion_days (7) «بعد N أيام».
الحالة (آخر يوم وموضع التسلسل) في logs/greeting.json (مستثنى من git ومن الحزمة).
"""
import json
from datetime import datetime, timedelta

from core.paths import ROOT

ITEMS_FILE = ROOT / "greetings.json"
STATE_FILE = ROOT / "logs" / "greeting.json"
HELP = "تستطيع أن تقول في أي وقت: رجوع، إعادة، أو إلغاء."


def _load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


HIJRI_MONTHS = ["محرم", "صفر", "ربيع الأول", "ربيع الآخر", "جمادى الأولى", "جمادى الآخرة",
                "رجب", "شعبان", "رمضان", "شوال", "ذو القعدة", "ذو الحجة"]
_EPOCH = 227015                      # 16 تموز 622 (يولياني) بترقيم date.toordinal


def _fixed(y, m, d):
    return d + 29 * (m - 1) + (6 * m - 1) // 11 + (y - 1) * 354 + (3 + 11 * y) // 30 + _EPOCH - 1


def to_hijri(day, offset=0):
    """(سنة، شهر، يوم) هجري جدولي؛ offset أيام تصحيح حسب الرؤية."""
    r = day.toordinal() + int(offset or 0)
    y = (30 * (r - _EPOCH) + 10646) // 10631
    m = min(12, (11 * (r - _fixed(y, 1, 1)) + 330) // 325)
    return y, m, r - _fixed(y, m, 1) + 1


def hijri_text(day, offset=0):
    y, m, d = to_hijri(day, offset)
    return f"{d} {HIJRI_MONTHS[m - 1]} {y} هـ"


TODAY_PHRASE = {"sad": "عظّم الله أجورنا وأجوركم.", "joy": "نبارك لكم هذه المناسبة.",
                "eid": "أعاده الله علينا وعليكم بالخير والبركة.", "new": "جعله الله شهر خير وبركة."}
_DAYS = {1: "غداً", 2: "بعد يومين"}
WEEKDAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


def occasion_lines(day, occasions, offset=0, ahead=7):
    """اليوم: «اليوم … عبارته»، والقريبة: «بعد 3 أيام (الأحد): …» (الأقرب أولاً)."""
    out = []
    for k in range(ahead + 1):
        dt = day + timedelta(days=k)
        _, m, d = to_hijri(dt, offset)
        for o in occasions:
            if o.get("m") == m and o.get("d") == d and o.get("text"):
                if k == 0:
                    out.append(f"اليوم {o['text']}. " + TODAY_PHRASE.get(o.get("kind"), ""))
                else:
                    when = _DAYS.get(k) or f"بعد {k} أيام"
                    out.append(f"تذكير: {when} ({WEEKDAYS[dt.weekday()]}) {o['text']}.")
    return [l.strip() for l in out]


def time_greeting(now):
    return "صباح الخير" if now.hour < 12 else "مساء الخير"


def greeting(now=None, items_file=None, state_file=None, settings=None):
    """نص الترحيب، ويحدّث الحالة إذا كانت أول جلسة اليوم."""
    now = now or datetime.now()
    items_file = items_file or ITEMS_FILE
    state_file = state_file or STATE_FILE
    state = _load(state_file, {})
    today = now.date().isoformat()
    content = _load(items_file, {})
    if settings is None:
        from core.admin_orders import SETTINGS as settings
    offset = settings.get("hijri_offset", 0)
    if state.get("date") == today:      # الجلسات التالية: قصيرة، ومناسبة اليوم نفسه فقط
        lines = ["أهلاً بك من جديد."] + occasion_lines(now.date(), content.get("occasions", []), offset, 0)
        return " ".join(lines + [HELP])
    items = [i for i in content.get("items", []) if i.get("text")]
    lines = ["بسم الله الرحمن الرحيم.",
             content.get("salawat") or "اللهم صلِّ على محمد وآل محمد الطيبين الطاهرين."]
    hello = f"{time_greeting(now)}، أهلاً بك."
    if now.weekday() == 4:              # الجمعة
        hello += " جمعة مباركة."
    hello += f" اليوم {WEEKDAYS[now.weekday()]} {hijri_text(now.date(), offset)}."
    lines.append(hello)
    lines += occasion_lines(now.date(), content.get("occasions", []), offset, int(settings.get("occasion_days", 7)))
    n = int(state.get("next", 0) or 0)
    if items:
        it = items[n % len(items)]
        src = it.get("source")
        lines.append(it["text"] + (f" ({src})" if src else ""))
        n = (n % len(items)) + 1
    lines.append("وفقك الله في عملك اليوم. " + HELP)
    try:
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text(json.dumps({"date": today, "next": n}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return "\n".join(lines)
