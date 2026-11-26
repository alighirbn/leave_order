# -*- coding: utf-8 -*-
"""يولّد كل مقطع منفرداً وكل زوج مسموح ببيانات وهمية، ويتأكد أنه لا تبقى رموز قالب في النص."""
import itertools, re, sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.admin_orders import SPEC, build_order

ANS = dict(
    person={"name": "فلانة الفلانية", "gender": "f"}, job_desc="معلمة على ملاك مدرسة (س)", specialty="اللغة العربية",
    to_place={"name": "السدير لمحو الامية", "kind": "مركز"}, from_place={"name": "هاجر للتعليم المسرع", "kind": "مدرسة"},
    keep_place={"name": "هاجر للتعليم المسرع", "kind": "مدرسة"}, home_place={"name": "هاجر للتعليم المسرع", "kind": "مدرسة"},
    days=3, which_days="الجمعة والسبت", prev_ref="1 في 1/1/2026", prev_content="تكليف",
    letter_from="جهة", letter_ref="2 في 2/2/2026", letter_content="مضمون", st_text="بيان", st_ref="3 في 3/3/2026",
    free_basis="نظراً لحاجة المركز", requester="السيد (س) مدير مركز", role="مدير", note="ملاحظة",
    rel_date=date(2026, 10, 20), start_date=date(2026, 10, 21),
    hospital="مستشفى الحكيم العام", leave_days=28, from_date=date(2026, 10, 18), staff="contract",
    work_place={"name": "هاجر للتعليم المسرع", "kind": "مدرسة"}, leave_type="maternity",
    endorse_type="continuity", to_party="نقابة المعلمين", purpose="الحصول على قطعة ارض سكنية", guaranteed="السيد علي جاسم",
    first_start=date(2013, 10, 1), salary="441000", salary_net="827647", salary_total="773450",
    job_title="معلم ثاني", year_from=2022, year_to=2026, university="جامعة الكوفة", study_type="الدراسة المسائية",
    degree="البكالوريوس", national_id="198019666485", id_date=date(2017, 1, 30),
    grade="الخامسة", stage="الثالثة", decision_ref="342 في 19/5/2026", reward_days="180", summer_pay="نعم", retire_doc="retire")
RES = re.compile(r"[{}\[\]<>]|None")


def main():
    BAD = re.compile(r"[{}\[\]<>]|None|  |\s\.")
    ids = list(SPEC["clauses"])
    combos = [[i] for i in ids] + [[a, b] for a, b in itertools.permutations(ids, 2)
                                  if SPEC["clauses"][a]["kind"] == SPEC["clauses"][b]["kind"]
                                  and not (SPEC["clauses"][a].get("solo") or SPEC["clauses"][b].get("solo"))]
    # كل متغيّرات المقاطع (مثل أنواع قطع الإجازة) + نوع حر
    for cid, c in SPEC["clauses"].items():
        if c.get("variant_field"):
            for v in list(c["variants"]) + ["حج"]:
                combos.append(([cid], {c["variant_field"]: v}))
    combos = [x if isinstance(x, tuple) else (x, {}) for x in combos]
    bad = 0
    for c, extra in combos:
        try:
            o = build_order(c, {**ANS, **extra}, issue_date=date(2026, 10, 25))
        except Exception as e:
            print("✘", c, type(e).__name__, e)
            bad += 1
            continue
        for t in [o["subject"], o["preamble"], *o["paras"], *o["copies"]]:
            if (RES if t in o["copies"] else BAD).search(t.replace(" ...", "")):     # «تحية طيبة ...» كما في النماذج
                print("✘", c, "→", t)
                bad += 1
                break
    print(f"{len(combos)} تركيبة، المشاكل: {bad}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
