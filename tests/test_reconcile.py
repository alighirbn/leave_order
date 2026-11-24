# -*- coding: utf-8 -*-
"""مطابقة الملاك مع قائمة ملصوقة (core/reconcile.py) على tests/fixture_data.json (قراءة فقط)."""
import json, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.reconcile import clean_line, match_lines

bad = n = 0
def check(what, got, expect):
    global bad, n
    n += 1
    if got != expect:
        bad += 1
        print(f"✘ {what}: {got!r} والمتوقع {expect!r}")

check("ترقيم", clean_line("12. علي حسين كاظم"), "علي حسين كاظم")
check("ترقيم هندي", clean_line("١٢- علي حسين كاظم"), "علي حسين كاظم")
check("أعمدة Excel", clean_line("3\tعلي حسين كاظم\tمركز النور\t2010"), "علي حسين كاظم")
check("تشكيل", clean_line("عَلِيّ حُسين كاظـم"), "علي حسين كاظم")
check("سطر فارغ", clean_line("   "), "")
check("كلمة واحدة", clean_line("المجموع"), "")

# نسخة مؤقتة من fixture بجهة ملاك: أول 6 محو أمية والباقي مديرية
data = json.loads((ROOT / "tests" / "fixture_data.json").read_text(encoding="utf-8"))
for i, p in enumerate(data["people"]):
    p["staff"] = "literacy" if i < 6 else "general"
FX = Path(tempfile.mkdtemp(prefix="leave_order_rec_")) / "data.json"
FX.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
people = data["people"]
lit = [p for p in people if p.get("staff") == "literacy"]
other = [p for p in people if p.get("staff") and p.get("staff") != "literacy"]
check("الـ fixture فيه ملاك محو أمية وغيره", bool(lit) and bool(other), True)

lines = [p["name"] for p in lit[1:]]                       # الأول ناقص من القائمة
lines.append(lit[1]["name"].replace(" ", "  ", 1))         # مكرر بمسافة زائدة
if other:
    lines.append(other[0]["name"].replace("ة", "ه"))       # من ملاك آخر وبإملاء مختلف
lines.append("زيد عمرو بكر خالد")                           # غير موجود
r = match_lines(lines, "literacy", path=FX)
st = {x["line"]: x for x in r["rows"] if x["status"] != "repeat"}
check("مطابق حرفي", all(st[p["name"]]["status"] == "exact" for p in lit[1:]), True)
check("مكرر بالقائمة", sum(1 for x in r["rows"] if x["status"] == "repeat"), 1)
check("غير موجود", st["زيد عمرو بكر خالد"]["status"], "none")
check("بالنظام وليس بالقائمة", [p["name"] for p in r["system_only"]], [lit[0]["name"]])
check("مجموع النظام", r["system_total"], len(lit))
if other:
    x = [x for x in r["rows"] if x.get("person", {}).get("name") == other[0]["name"]]
    check("ملاك آخر طوبق", len(x), 1)
    check("ملاك آخر ملاكه", x[0]["person"]["staff"] if x else None, other[0]["staff"])

# اسم أقصر (ثلاثي) يطابق الأطول إذا كان وحيداً
long = next((p for p in people if len(p["name"].split()) >= 4), None)
x = match_lines(["امال مكي"], "literacy", path=FX)["rows"]
check("اسم ثنائي لا يُطابق بالبداية", x[0]["status"] in ("choose", "none", "close"), True)
if long:
    short = " ".join(long["name"].split()[:3])
    same = [p for p in people if p["name"].split()[:3] == short.split()]
    x = match_lines([short], "literacy", path=FX)["rows"][0]
    check("الاسم الثلاثي", x["status"], "close" if len(same) == 1 else "choose")

print(f"مطابقة الملاك: {n} فحص، {bad} مشاكل")
sys.exit(1 if bad else 0)
