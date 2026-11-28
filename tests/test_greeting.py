# -*- coding: utf-8 -*-
"""ترحيب أول جلسة في اليوم (core/greeting.py) على مجلد مؤقت."""
import json, sys, tempfile
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.greeting import greeting, ITEMS_FILE

bad = []
def check(cond, msg):
    if not cond: bad.append(msg); print("✘", msg)

items = json.loads(ITEMS_FILE.read_text(encoding="utf-8"))["items"]
check(len(items) >= 20 and all(i.get("text") and i.get("source") for i in items), "كل عنصر له نص ومصدر")
with tempfile.TemporaryDirectory() as d:
    st = Path(d) / "logs" / "g.json"
    t1 = greeting(datetime(2026, 11, 27, 8, 30), state_file=st)      # جمعة صباحاً
    check("صلِّ على محمد وآل محمد" in t1 and "صباح الخير" in t1 and "جمعة مباركة" in t1, "أول جلسة: صلاة وتحية وجمعة")
    check(items[0]["text"] in t1 and items[0]["source"] in t1, "الفضيلة الأولى بمصدرها")
    t2 = greeting(datetime(2026, 11, 27, 13, 0), state_file=st)
    check(t2.startswith("أهلاً بك من جديد") and "صلِّ" not in t2, "الجلسة الثانية بنفس اليوم قصيرة")
    t3 = greeting(datetime(2026, 11, 28, 15, 0), state_file=st)
    check("مساء الخير" in t3 and "جمعة" not in t3 and items[1]["text"] in t3, "اليوم التالي: الفضيلة التالية ومساء الخير")
    json.dump({"date": "2026-01-01", "next": len(items)}, st.open("w", encoding="utf-8"))
    t4 = greeting(datetime(2026, 11, 29, 9, 0), state_file=st)
    check(items[0]["text"] in t4, "بعد آخر فضيلة يعود للأولى")
    t5 = greeting(datetime(2026, 11, 30, 9, 0), items_file=Path(d) / "none.json", state_file=st)
    check("صلِّ على محمد" in t5, "بلا ملف الفضائل يبقى الترحيب")
print(f"الترحيب: {6 - len(bad)}/6 فحوص ناجحة" if not bad else f"فشل {len(bad)}")
sys.exit(1 if bad else 0)
