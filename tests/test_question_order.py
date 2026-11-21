# -*- coding: utf-8 -*-
"""يتأكد أن كل الأوامر (وكل متغيّراتها) تسأل الاسم أولاً، ثم الجنس إن لم يكن محفوظاً، ثم الوصف الوظيفي."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import core.admin_orders as O
from core.assistant import Assistant
from core.dialog import ORDER, OrdersMixin
from core.parsers import Parsed

key = lambda k: ORDER.index(k) if k in ORDER else 99
m = OrdersMixin()
cases = []
for cid, c in O.SPEC["clauses"].items():
    cases.append((cid, None))                                   # قبل اختيار المتغيّر
    for v in c.get("variants", {}):
        cases.append((cid, {c["variant_field"]: v}))

bad = 0
for cid, ans in cases:
    need, opt = O.needed_fields([cid], ans=ans)
    need, opt = sorted(need, key=key), sorted(opt, key=key)
    for gender, expect in (("", ["person", "gender", "job_desc"]), ("f", ["person", "job_desc"])):
        A = {"person": Parsed("ok", {"name": "س", "gender": gender}, "س")}
        keys = [k for k, _ in m.active_o(A, need, opt)]
        if keys[:len(expect)] != expect:
            print("✘", cid, ans, "→", keys[:5]); bad += 1

# الإجازة الاعتيادية: الاسم أولاً ثم الفئة
leave = Assistant.active({})
if leave[0] != "name":
    print("✘ الإجازة الاعتيادية تبدأ بـ", leave[0]); bad += 1

# keep_place بعد الأيام (كنص الأمر)، و work_place (سطر نسخة الإدارة) بعد كل التواريخ
for a, b in (("which_days", "keep_place"), ("start_date", "work_place"), ("rel_date", "work_place"), ("from_date", "work_place")):
    if ORDER.index(a) > ORDER.index(b):
        print("✘ الترتيب:", a, "يجب أن يسبق", b); bad += 1

print(f"{len(cases)} حالة، المشاكل: {bad}")
sys.exit(1 if bad else 0)
