"""ترحيب المساعد عند بدء الجلسة.

أول جلسة في اليوم: البسملة والصلاة على محمد وآل محمد، تحية الوقت (و«جمعة مباركة» يوم الجمعة)،
وفضيلة واحدة من greetings.json بالتسلسل (لا تتكرر حتى تمر كلها)، ودعاء بالتوفيق.
الجلسات التالية في نفس اليوم: تحية قصيرة فقط.
الحالة (آخر يوم وموضع التسلسل) في logs/greeting.json (مستثنى من git ومن الحزمة).
"""
import json
from datetime import datetime

from core.paths import ROOT

ITEMS_FILE = ROOT / "greetings.json"
STATE_FILE = ROOT / "logs" / "greeting.json"
HELP = "تستطيع أن تقول في أي وقت: رجوع، إعادة، أو إلغاء."


def _load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def time_greeting(now):
    return "صباح الخير" if now.hour < 12 else "مساء الخير"


def greeting(now=None, items_file=None, state_file=None):
    """نص الترحيب، ويحدّث الحالة إذا كانت أول جلسة اليوم."""
    now = now or datetime.now()
    items_file = items_file or ITEMS_FILE
    state_file = state_file or STATE_FILE
    state = _load(state_file, {})
    today = now.date().isoformat()
    if state.get("date") == today:
        return f"أهلاً بك من جديد. {HELP}"
    content = _load(items_file, {})
    items = [i for i in content.get("items", []) if i.get("text")]
    lines = ["بسم الله الرحمن الرحيم.",
             content.get("salawat") or "اللهم صلِّ على محمد وآل محمد الطيبين الطاهرين."]
    hello = f"{time_greeting(now)}، أهلاً بك."
    if now.weekday() == 4:              # الجمعة
        hello += " جمعة مباركة."
    lines.append(hello)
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
