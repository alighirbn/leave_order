"""ترحيب المساعد عند بدء الجلسة.

أول جلسة في اليوم: البسملة والصلاة على محمد وآل محمد، تحية الوقت (و«جمعة مباركة» يوم الجمعة)،
وفضيلة واحدة من greetings.json بالتسلسل (لا تتكرر حتى تمر كلها)، ودعاء بالتوفيق.
الجلسات التالية في نفس اليوم: تحية قصيرة فقط.
المناسبات (occasions في greetings.json) بالتاريخ الهجري المحسوب بلا إنترنت (التقويم الجدولي، قد يختلف يوماً
عن الرؤية: settings.json hijri_offset يصحّحه): اليوم نفسه بعبارته، والقريبة خلال occasion_days (7) «بعد N أيام».
التاريخ الهجري يُحدَّث من موقع العتبة العباسية (HIJRI_URL) أول جلسة باليوم بوجود الإنترنت: الفرق عن الحساب
يُحفظ في الحالة (hijri) ويُستعمل حتى التحديث التالي؛ بلا تحديث سابق ← hijri_offset من settings.json.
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


HIJRI_URL = "https://alkafeel.net/main_bg/data/date_main.json"
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_MONTH_ALIASES = {"ربيع الثاني": 4, "جمادى الثانية": 6, "جمادى الاولى": 5, "جمادى الثاني": 6, "جمادى الأول": 5,
                  "ذي القعدة": 11, "ذي الحجة": 12, "شعبان المعظم": 8, "رمضان المبارك": 9}


def parse_site_date(payload, today):
    """(سنة، شهر، يوم) من date_main.json، أو None إذا لم يكن تاريخ اليوم أو تعذر فهمه."""
    try:
        pr = str(payload.get("prayer") or "").split("/")
        if len(pr) == 2 and pr[0].isdigit() and pr[1].isdigit() and (int(pr[0]), int(pr[1])) != (today.day, today.month):
            return None                                   # ملف قديم (لم يتحدث اليوم)
        h = payload["langs"]["ar"]["H"].translate(_AR_DIGITS).strip()
    except (AttributeError, KeyError, TypeError):
        return None
    parts = h.split()
    if len(parts) < 3 or not parts[0].isdigit() or not parts[-1].isdigit():
        return None
    name = " ".join(parts[1:-1])
    alef = lambda t: t.replace("أ", "ا").replace("إ", "ا").replace("ة", "ه")
    names = {alef(n): i + 1 for i, n in enumerate(HIJRI_MONTHS)}
    names.update({alef(k): v for k, v in _MONTH_ALIASES.items()})
    m = names.get(alef(name))
    d, y = int(parts[0]), int(parts[-1])
    if not m or not 1 <= d <= 30:
        return None
    return y, m, d


def fetch_offset(today, timeout=3):
    """الفرق بين تاريخ الموقع والحساب الجدولي اليوم، أو None (بلا إنترنت أو جواب غير مفهوم)."""
    import urllib.request
    try:
        req = urllib.request.Request(HIJRI_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload = json.loads(r.read().decode("utf-8"))
    except Exception:
        return None
    ymd = parse_site_date(payload, today)
    if not ymd:
        return None
    off = _fixed(*ymd) - today.toordinal()
    return off if abs(off) <= 3 else None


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


def greeting(now=None, items_file=None, state_file=None, settings=None, fetch=None):
    """نص الترحيب، ويحدّث الحالة إذا كانت أول جلسة اليوم."""
    now = now or datetime.now()
    items_file = items_file or ITEMS_FILE
    state_file = state_file or STATE_FILE
    state = _load(state_file, {})
    today = now.date().isoformat()
    content = _load(items_file, {})
    if settings is None:
        from core.admin_orders import SETTINGS as settings
    hij = state.get("hijri") or {}
    if state.get("date") != today and settings.get("hijri_sync", True) and hij.get("date") != today:
        off = (fetch or fetch_offset)(now.date())
        if off is not None:
            hij = {"date": today, "offset": off}
    offset = hij["offset"] if "offset" in hij else settings.get("hijri_offset", 0)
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
        state_file.write_text(json.dumps({"date": today, "next": n, "hijri": hij}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return "\n".join(lines)


_last_thanks = [None]


def thanks(items_file=None, rnd=None):
    """كلمة شكر بعد حفظ الأمر من thanks في greetings.json (عشوائية، لا تتكرر التي قبلها مباشرة)."""
    import random
    lst = [t for t in _load(items_file or ITEMS_FILE, {}).get("thanks", []) if t]
    if not lst:
        return ""
    pool = [t for t in lst if t != _last_thanks[0]] or lst
    t = (rnd or random).choice(pool)
    _last_thanks[0] = t
    return t
