# -*- coding: utf-8 -*-
"""مطابقة الملاك مع قائمة رسمية (صفحة «مطابقة الملاك» في الويب).

المستخدم يلصق أسماء القائمة (من Excel أو Word، سطر لكل اسم؛ الترقيم والأعمدة الأخرى تُهمل)،
وكل سطر يُطابق مع كل موظفي القاعدة: حرفياً (بلا مسافات/همزات/ة-ه)، ثم الاسم الأقصر بداية للأطول
(القائمة رباعية والقاعدة خماسية أو العكس)، ثم تشابه. الناتج يقسم الفرق إلى:
مطابق وملاكه صحيح، في القائمة وملاكه بالنظام غير ذلك، بالنظام على الملاك وليس في القائمة، وغير موجود."""
import re

from rapidfuzz import fuzz

from core.data import load_data
from core.parsers import norm
from core.people import public, person_key

SURE = 90        # تشابه يُعتمد (مع عرض النسبة للمراجعة)
MAYBE = 72       # أقل منه: غير موجود؛ بينهما: مرشحون للاختيار
_AR = re.compile(r"[؀-ۿ]")


def clean_line(line):
    """اسم الموظف من سطر ملصوق: يختار من أعمدة Excel (Tab) الخانة التي تشبه اسماً، ويحذف الترقيم والرموز."""
    cells = [c for c in re.split(r"\t|\s{3,}|\|", str(line or "")) if c.strip()]
    best = ""
    for c in cells:
        c = re.sub(r"[0-9٠-٩]+[\.\-\)\(/]*", " ", c)               # ترقيم «12.» «١٢-»
        c = re.sub(r"[^؀-ۿ\s]", " ", c)
        c = re.sub(r"[ً-ْـ]", "", c)                 # تشكيل وتطويل
        c = re.sub(r"\s+", " ", c).strip()
        if len(c.split()) >= 2 and len(c) > len(best):
            best = c
    return best


def _toks(name):
    return norm(name).split()


def _prefix(a, b):
    """الأقصر بداية للأطول بثلاث كلمات على الأقل («علي حسين كاظم» ⊂ «علي حسين كاظم جبر»)."""
    s, l = (a, b) if len(a) <= len(b) else (b, a)
    return len(s) >= 3 and l[:len(s)] == s


def match_lines(lines, staff="literacy", path=None):
    d = load_data(path)
    people = d.get("people", [])
    keys = [person_key(p["name"]) for p in people]
    toks = [_toks(p["name"]) for p in people]
    norms = [" ".join(t) for t in toks]

    rows, used = [], {}
    seen = set()
    for raw in lines:
        name = clean_line(raw)
        if not name:
            continue
        k = person_key(name)
        if k in seen:                                   # مكرر في القائمة نفسها
            rows.append({"line": name, "status": "repeat"})
            continue
        seen.add(k)
        t = _toks(name)
        n = " ".join(t)
        hit, score, status = None, 0, "none"
        if k in keys:
            hit, score, status = keys.index(k), 100, "exact"
        else:
            pre = [i for i, pt in enumerate(toks) if _prefix(t, pt)]
            if len(pre) == 1:
                hit, score, status = pre[0], 96, "close"
            else:
                sc = sorted(((max(fuzz.ratio(n, nm), fuzz.token_sort_ratio(n, nm)), i) for i, nm in enumerate(norms)), reverse=True)
                if pre:                                  # أكثر من شخص يبدأ بنفس الاسم: مرشحون
                    sc = sorted(((96, i) for i in pre), reverse=True) + [x for x in sc if x[1] not in pre]
                    status = "choose"
                elif sc and sc[0][0] >= SURE and (len(sc) < 2 or sc[0][0] - sc[1][0] >= 4):
                    hit, score, status = sc[0][1], round(sc[0][0]), "close"
                elif sc and sc[0][0] >= MAYBE:
                    status = "choose"
                if status == "choose":
                    rows.append({"line": name, "status": "choose",
                                 "candidates": [dict(public(people[i]), score=round(s)) for s, i in sc[:4] if s >= MAYBE]})
                    continue
        if hit is None:
            rows.append({"line": name, "status": "none"})
            continue
        row = {"line": name, "status": status, "score": score, "person": public(people[hit])}
        if hit in used:
            row["dup_of"] = used[hit]                    # سطران في القائمة لنفس الشخص
        used.setdefault(hit, name)
        rows.append(row)

    only = [public(p) for i, p in enumerate(people) if (p.get("staff") or "") == staff and i not in used]
    only.sort(key=lambda p: norm(p["name"]))
    return {"rows": rows, "system_only": only, "staff": staff,
            "system_total": sum(1 for p in people if (p.get("staff") or "") == staff)}
