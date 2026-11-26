# -*- coding: utf-8 -*-
"""الموجّه: من أول جملة يحدد هل هي إجازة (leave_order) أم أوامر أخرى (orders.py)، ولا يسأل إلا عند الشك."""
import re
from rapidfuzz import fuzz
from core.parsers import norm, Parsed, retry
from core.admin_orders import SPEC, detect

LEAVE_ALIASES = ["اجازه", "اجازه اعتياديه", "اجازه اعتيادي", "رخصه"]
FOLLOWUPS = {cid for cid, c in SPEC["clauses"].items() if c["kind"] == "followup"}


def _label(cid): return "اجازة اعتيادية" if cid == "leave" else SPEC["clauses"][cid]["title"]


def _words(text):
    return re.sub(r"(?<= )و(?=\S{3,})", "", " " + norm(text)).split()


def route(text):
    """يرجع Parsed:
       ok      value=("leave", None) أو ("orders", [clause ids])
       confirm value=نفس الشكل، مع message للتأكيد (نعم/لا)
       retry   لم يُفهم"""
    ids = detect(text)
    n = " " + " ".join(_words(text)) + " "
    for cid in ids:                           # «اجازة مرضية» مقطع مستقل: لا تُحسب «اجازة» فيها اعتيادية
        for a in SPEC["clauses"][cid]["aliases"]:
            n = n.replace(f" {norm(a)} ", " ")
    is_leave = any(f" {a} " in n for a in LEAVE_ALIASES)

    if "retire" in ids:                       # «انفكاك وصرف مكافأة تقاعدية»: كتاب من معاملة التقاعد لا انفكاك عادي
        return Parsed("ok", ("orders", ["retire"]), _label("retire"))
    if ids and FOLLOWUPS & set(ids):          # «مباشرة بعد الاجازة» ← مباشرة وليست إجازة
        ids = [i for i in ids if i in FOLLOWUPS]   # «مباشرة بعد قطع الاجازة»: القطع هو مضمون الأمر السابق
        return Parsed("ok", ("orders", ids), " و".join(_label(i) for i in ids))
    if is_leave and not ids:
        return Parsed("ok", ("leave", None), "اجازة اعتيادية")
    if is_leave and ids:                      # اجازة + نوع آخر في نفس الجملة: نسأل
        return Parsed("confirm", ("leave", None), "اجازة اعتيادية",
                      "سمعت «إجازة» وأمراً آخر معها. تقصد إجازة اعتيادية؟ (نعم / لا)")
    if ids:
        return Parsed("ok", ("orders", ids), " و".join(_label(i) for i in ids))

    # لا تطابق تام: أقرب كلمة مفتاحية
    toks = _words(text)
    grams = toks + [" ".join(toks[i:i + 2]) for i in range(len(toks) - 1)]
    best, cand = 0, None
    pool = [("leave", a) for a in LEAVE_ALIASES] + [(cid, norm(a)) for cid, c in SPEC["clauses"].items() for a in c["aliases"]]
    for cid, a in pool:
        for gm in grams:
            s = fuzz.ratio(gm, a) if len(a) > 3 else (100 if gm == a else 0)
            if s > best: best, cand = s, cid
    if best >= 88:
        v = ("leave", None) if cand == "leave" else ("orders", [cand])
        return Parsed("ok", v, _label(cand))
    if best >= 78:
        v = ("leave", None) if cand == "leave" else ("orders", [cand])
        return Parsed("confirm", v, _label(cand), f"تقصد «{_label(cand)}»؟ (نعم / لا)")
    return retry("ما فهمت نوع الأمر. قل مثلاً: اجازة، تكليف، نقل، اكمال نصاب، انفكاك، مباشرة.")


if __name__ == "__main__":
    tests = ["اجازة اعتيادية", "أريد إجازة", "اكمال نصاب", "اعفاء وتغيير جهة تكليف", "انفكاك ومباشرة",
             "مباشرة بعد الاجازة", "تكليف مدير بالوكالة", "نقل", "الغاء تكليف", "اجازه ونقل",
             "اكمل نصاب", "تكليق", "كيف الحال", "اجازة مرضية", "مرضية"]
    for t in tests:
        r = route(t)
        print(f"{t:28} → {r.status:8} {r.value} {r.message}")
