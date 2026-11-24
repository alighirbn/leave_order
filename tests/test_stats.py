# -*- coding: utf-8 -*-
"""صفحة الإحصائية (core/stats.py): المجاميع متطابقة بين الملاك ونوع المكان والجنس والأماكن،
وتوحيد إملاءات الاختصاص. على tests/fixture_data.json (قراءة فقط)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.stats import compute, subject_of, MULTI

bad = n = 0
def check(what, got, expect):
    global bad, n
    n += 1
    if got != expect:
        bad += 1
        print(f"✘ {what}: {got!r} والمتوقع {expect!r}")

for spec, exp in [("عربي", "اللغة العربية"), ("اللغه العربيه", "اللغة العربية"), ("اللغة العربية(عقد)", "اللغة العربية"),
                  ("انكليزي", "اللغة الانكليزية"), ("اللغة الإنجليزية", "اللغة الانكليزية"),
                  ("اسلاميه", "التربية الإسلامية"), ("التربية السلامية", "التربية الإسلامية"),
                  ("علوم قران", "علوم القرآن"), ("علوم قرآن", "علوم القرآن"), ("علوم", "العلوم"),
                  ("الرياضيات", "الرياضيات"), ("رياضه", "التربية الرياضية"), ("التربيه الرياضيه", "التربية الرياضية"),
                  ("رياضيات وعلوم", MULTI), ("اللغة العربية + اجتماعيات", MULTI), ("رياض اطفال", "رياض اطفال"),
                  ("", ""), ("كيمياء", "كيمياء")]:
    check(f"اختصاص {spec!r}", subject_of(spec), exp)

r = compute(ROOT / "tests" / "fixture_data.json")
T = r["total"]
check("المجموع > 0", T > 0, True)
check("الملاك يساوي المجموع", sum(r["all"]["staff"].values()), T)
check("الجنس يساوي المجموع", sum(r["all"]["gender"].values()), T)
check("المجموعات تساوي المجموع", sum(g["total"] for g in r["groups"]), T)
check("الأماكن + بلا مكان = المجموع", sum(p["total"] for p in r["places"]) + len(r["missing"]["place"]), T)
for g in r["groups"]:
    check(f"ملاك {g['title']}", sum(g["staff"].values()), g["total"])
    if g["key"]:
        check(f"أماكن {g['title']}", sum(p["total"] for p in r["places"] if p["group"] == g["key"]), g["total"])
    else:
        check("بلا مكان", g["total"], len(r["missing"]["place"]))
check("بلا جنس", len(r["missing"]["gender"]), r["all"]["gender"].get("", 0))
for p in r["places"]:
    check(f"اختصاصات {p['name']}", sum(p["subject"].values()), sum(len(v) for v in p["by_subject"].values()))
    check(f"اختصاصات ≤ موظفين {p['name']}", sum(p["subject"].values()) <= p["total"], True)
check("اختصاصات المجموعات = الأماكن", sum(sum(g["subject"].values()) for g in r["groups"] if g["key"]),
      sum(sum(p["subject"].values()) for p in r["places"]))
check("المدراء بالأماكن", sum(len(p["directors"]) for p in r["places"]), r["all"]["role"].get("مدير", 0))

# الضغط على رقم بالإحصائية = قائمة بنفس العدد (people.search بفلتر stats.matches)
from core import people as PEOPLE
FX = ROOT / "tests" / "fixture_data.json"
cnt = lambda f: PEOPLE.search("", limit=5000, path=FX, filters=f)["total"]
check("فلتر: الكل", cnt({}), T)
for k, v in r["all"]["staff"].items():
    check(f"فلتر ملاك {k}", cnt({"staff": k or "none"}), v)
for gr in r["groups"]:
    key = gr["key"] or "none"
    check(f"فلتر {gr['title']}", cnt({"group": key}), gr["total"])
    for k, v in gr["staff"].items():
        check(f"فلتر {gr['title']} × {k}", cnt({"group": key, "staff": k or "none"}), v)
    for k, v in gr["gender"].items():
        check(f"فلتر {gr['title']} × جنس {k}", cnt({"group": key, "gender": k or "none"}), v)
    for k, v in gr["role"].items():
        check(f"فلتر {gr['title']} × {k}", cnt({"group": key, "role": k}), v)
for pl in r["places"][:8]:
    check(f"فلتر مكان {pl['name']}", cnt({"place": pl["name"]}), pl["total"])
    for k, names in pl["by_subject"].items():
        check(f"فلتر {pl['name']} × {k or 'بلا'}", cnt({"place": pl["name"], "subject": k or "none"}), len(names))
check("فلتر بلا اختصاص", cnt({"subject": "none"}), len(r["missing"]["specialty"]))
two = [k for k, _ in r["subjects"][:2]]
if two:
    check("فلتر اختصاصين بـ|", cnt({"subject": "|".join(two)}), sum(v for k, v in r["subjects"] if k in two))

print(f"{n} فحص، {bad} مشاكل")
sys.exit(1 if bad else 0)
