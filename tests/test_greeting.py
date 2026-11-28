# -*- coding: utf-8 -*-
"""ترحيب أول جلسة في اليوم (core/greeting.py) على مجلد مؤقت."""
import json, sys, tempfile
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.greeting import greeting, ITEMS_FILE, to_hijri, occasion_lines, hijri_text
from datetime import date
import core.greeting as G
G.fetch_offset = lambda *a, **k: None          # الاختبارات لا تتصل بالإنترنت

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
# التاريخ الهجري (الجدولي) على تواريخ معروفة: 1 رمضان 1447 = 18/2/2026، عيد الأضحى 1447 = 27/5/2026
check(to_hijri(date(2026, 2, 18)) == (1447, 9, 1), "1 رمضان 1447")
check(to_hijri(date(2026, 5, 27)) == (1447, 12, 10), "عيد الأضحى 1447")
check(to_hijri(date(2026, 2, 18), -1) == (1447, 8, 29), "تصحيح الرؤية hijri_offset")
check(hijri_text(date(2026, 11, 28)) == "17 جمادى الآخرة 1448 هـ", "نص التاريخ الهجري")
occ = json.loads(ITEMS_FILE.read_text(encoding="utf-8"))["occasions"]
l = occasion_lines(date(2026, 11, 28), occ)
check(len(l) == 1 and "بعد 3 أيام (الثلاثاء)" in l[0] and "فاطمة الزهراء" in l[0], "مناسبة قريبة بعد 3 أيام")
check(occasion_lines(date(2026, 11, 28), occ, ahead=2) == [], "خارج المدة لا تُذكر")
l = occasion_lines(date(2026, 12, 1), occ)
check(l and l[0].startswith("اليوم ذكرى مولد السيدة فاطمة") and "نبارك" in l[0], "مناسبة اليوم بعبارتها")
with tempfile.TemporaryDirectory() as d:
    st = Path(d) / "g.json"
    t = greeting(datetime(2026, 11, 28, 9), state_file=st, settings={})
    check("17 جمادى الآخرة 1448" in t and "فاطمة الزهراء" in t, "الترحيب فيه الهجري والتذكير")
    t = greeting(datetime(2026, 12, 1, 9), state_file=st, settings={})
    t2 = greeting(datetime(2026, 12, 1, 11), state_file=st, settings={})
    check(t2.startswith("أهلاً بك من جديد") and "اليوم ذكرى مولد السيدة فاطمة" in t2, "الجلسة الثانية بيوم المناسبة تذكرها")
    t = greeting(datetime(2026, 11, 20, 9), state_file=st, settings={"occasion_days": 0})
    check("تذكير" not in t, "occasion_days=0 بلا تذكير")
# التحديث من موقع العتبة العباسية (date_main.json)
site = {"prayer": "28/11", "langs": {"ar": {"D": "السبت", "H": "١٨ جمادى الآخرة ١٤٤٨", "M": "٢٨ تشرين الثاني ٢٠٢٦"}}}
check(G.parse_site_date(site, date(2026, 11, 28)) == (1448, 6, 18), "فهم تاريخ الموقع (أرقام هندية)")
check(G.parse_site_date(site, date(2026, 11, 29)) is None, "ملف الموقع القديم يُهمل")
check(G.parse_site_date({"langs": {"ar": {"H": "3 ربيع الثاني 1448"}}}, date(2026, 9, 1)) == (1448, 4, 3), "ربيع الثاني")
check(G.parse_site_date({"langs": {}}, date(2026, 9, 1)) is None, "جواب ناقص")
with tempfile.TemporaryDirectory() as d:
    st = Path(d) / "g.json"
    t = greeting(datetime(2026, 11, 28, 9), state_file=st, settings={}, fetch=lambda day: 1)
    check("18 جمادى الآخرة 1448" in t and "بعد يومين" in t, "فرق الموقع يغيّر التاريخ والتذكير")
    t = greeting(datetime(2026, 11, 29, 9), state_file=st, settings={"hijri_offset": -1}, fetch=lambda day: None)
    check("19 جمادى الآخرة 1448" in t, "بلا إنترنت: آخر فرق محفوظ يغلب hijri_offset")
    t = greeting(datetime(2026, 11, 30, 9), state_file=Path(d) / "new.json", settings={"hijri_sync": False, "hijri_offset": 1}, fetch=lambda day: 5 / 0)
    check("20 جمادى الآخرة 1448" in t, "hijri_sync=false: لا اتصال ويُستعمل hijri_offset")
# كلمة الشكر بعد الحفظ
import random
seq = [G.thanks(rnd=random.Random(i)) for i in range(30)]
allw = json.loads(ITEMS_FILE.read_text(encoding="utf-8"))["thanks"]
check(len(allw) >= 5 and all(w in allw for w in seq), "كلمة الشكر من القائمة")
check(all(a != b for a, b in zip(seq, seq[1:])), "لا تتكرر الكلمة مرتين متتاليتين")
check(G.thanks(items_file=Path(tempfile.gettempdir()) / "no_such_greetings.json") == "", "بلا قائمة: بلا كلمة")
TOTAL = 26
print(f"الترحيب: {TOTAL - len(bad)}/{TOTAL} فحوص ناجحة" if not bad else f"فشل {len(bad)}")
sys.exit(1 if bad else 0)
