# -*- coding: utf-8 -*-
"""المسودة الحية (الكتاب بجانب المحادثة في الويب): لكل نوع أمر ومتغيّر، تُبنى المسودة في كل خطوة بلا خطأ،
والناقص يظهر علامة ⟦حقل⟧، والسؤال الحالي الاختياري يظهر مكانه، واكتمال الإجابات = نفس نص الأمر الحقيقي بلا علامات."""
import io, re, sys
from contextlib import redirect_stderr
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import core.admin_orders as O
from core.assistant import Assistant
from core.dialog import OrdersMixin, ORDER
from core.parsers import Parsed
from test_all_clauses import ANS

MARK = re.compile(r"⟦~?(\w+)⟧")
bad = total = 0
def check(what, got, expect):
    global bad, total
    total += 1
    if got != expect:
        bad += 1; print(f"✘ {what}: {got!r} والمتوقع {expect!r}")


class Cap(OrdersMixin):
    def __init__(self): self.docs = []
    def show_draft(self, doc): self.docs.append(doc)


def text(doc):
    return " ".join([doc["heading"], doc["subject"], doc["preamble"], *doc["paras"], *doc["copies"]])


m = Cap()
key = lambda k: ORDER.index(k) if k in ORDER else 99
cases = []
for cid, c in O.SPEC["clauses"].items():
    for v in (list(c.get("variants", {})) or [None]):
        cases.append((cid, {c["variant_field"]: v} if v else {}))
steps = 0
for cid, extra in cases:
    ans = {**ANS, **extra}
    need, opt = O.needed_fields([cid], ans=ans)
    order = sorted(need, key=key) + sorted(opt, key=key)
    A = {}
    err = io.StringIO()
    with redirect_stderr(err):
        for k in order + [None]:                     # قبل كل سؤال (والأخير = قبل المعاينة)
            m.draft_o([cid], A, k)
            steps += 1
            if k is not None:
                A[k] = Parsed("ok", ans.get(k), str(ans.get(k)))
    check(f"{cid} {extra}: بلا أخطاء", err.getvalue(), "")
    first, last = m.docs[-len(order) - 1], m.docs[-1]
    check(f"{cid} {extra}: البداية فيها علامة الاسم", "person" in MARK.findall(text(first)), True)
    check(f"{cid} {extra}: الاكتمال بلا علامات", MARK.findall(text(last)), [])
    real = O.build_order([cid], {k: ans[k] for k in order if k in ans}, issue_date=date.today())   # نفس الأسئلة المجابة
    check(f"{cid} {extra}: الاكتمال = الأمر الحقيقي", (last["preamble"], last["paras"]), (real["preamble"], real["paras"]))

# السؤال الحالي الاختياري يظهر مكانه (مثل «مع بقاء نصابه في …» أثناء سؤاله) ثم يختفي إذا تُخطّي
A = {"person": Parsed("ok", ANS["person"], ""), "job_desc": Parsed("ok", ANS["job_desc"], ""), "to_place": Parsed("ok", ANS["to_place"], "")}
m.draft_o(["assign"], A, "keep_place")
check("الاختياري الحالي يظهر", "keep_place" in MARK.findall(text(m.docs[-1])), True)
m.draft_o(["assign"], A, "note")
check("الاختياري غير الحالي لا يظهر", "keep_place" in MARK.findall(text(m.docs[-1])), False)

# الإجازة الاعتيادية
class CapA(Assistant):
    def __init__(self):
        super().__init__({"people": [], "schools": ["س"]}); self.docs = []
    def show_draft(self, doc): self.docs.append(doc)
a = CapA()
err = io.StringIO()
with redirect_stderr(err):
    a.draft({}, "name")
    row = {"name": "زينب", "gender": "f"}
    a.draft({"name": Parsed("ok", row, "")}, "category")
    full = {"name": Parsed("ok", row, ""), "category": Parsed("ok", "principal", ""), "staff": Parsed("ok", "literacy", ""),
            "place": Parsed("ok", {"name": "س"}, ""), "days": Parsed("ok", 3, ""), "start": Parsed("ok", date(2026, 11, 22), ""),
            "deputy": Parsed("ok", {"name": "علي", "gender": "m"}, "")}
    a.draft(full, None)
check("الإجازة: بلا أخطاء", err.getvalue(), "")
check("الإجازة: البداية", set(MARK.findall(a.docs[0]["paras"][0])) >= {"name", "category", "days", "start"}, True)
check("الإجازة: مؤنث بعد الاسم", "السيدة (زينب)" in a.docs[1]["paras"][0], True)
check("الإجازة: الاكتمال بلا علامات وفيه المعاون", (MARK.findall(a.docs[-1]["paras"][0]), "علي" in a.docs[-1]["paras"][0]), ([], True))

print(f"المسودة الحية: {total} فحص ({steps} خطوة)، المشاكل: {bad}")
sys.exit(1 if bad else 0)
