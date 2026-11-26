# -*- coding: utf-8 -*-
"""صفحة الإحصائية: أعداد الموظفين حسب جهة الملاك ونوع المكان والجنس والمنصب والاختصاص،
وجدول لكل مكان، وتنبيهات البيانات الناقصة. قراءة فقط من data.json."""
import re
from collections import Counter

from core.data import load_data, place_rows
from core.parsers import norm

STAFF_LABELS = {"general": "ملاك المديرية", "literacy": "ملاك محو الأمية", "contract": "عقد", "": "غير محدد"}
GROUPS = (("مدرسة", "مدارس التعليم المسرع"), ("مركز", "مراكز محو الأمية"), ("أخرى", "الأقسام والجهات الأخرى"), ("", "بلا مكان دوام"))

# الاختصاص يُكتب بإملاءات كثيرة («عربي»، «اللغه العربيه»…) فيُجمع تحت اسم واحد. الترتيب مهم: «علوم قران» قبل «علوم».
SUBJECTS = (
    (r"قران|قرآن", "علوم القرآن"),
    (r"عربي", "اللغة العربية"),
    (r"انكليز|انجليز", "اللغة الانكليزية"),
    (r"اسلام|السلاميه|فقه", "التربية الإسلامية"),
    (r"رياضيات", "الرياضيات"),
    (r"رياضه|رياضيه", "التربية الرياضية"),
    (r"حاسوب|حاسب", "الحاسوب"),
    (r"علوم", "العلوم"),
    (r"تاريخ", "التاريخ"),
    (r"جغراف", "الجغرافية"),
    (r"اجتماع", "الاجتماعيات"),
    (r"فني", "التربية الفنية"),
    (r"فلسف", "الفلسفة"),
    (r"شريع", "التربية الإسلامية"),
    (r"ادار[هة] تربوي", "الإدارة التربوية"),
    (r"صفوف ?(الا|ا)ول", "الصفوف الأولى"),
)
MULTI = "أكثر من اختصاص"


def subject_of(spec):
    """اسم موحَّد للاختصاص (أو MULTI إذا ذُكر أكثر من مادة، أو النص نفسه إذا لم يُعرف)."""
    s = re.sub(r"\(.*?\)", "", str(spec or "")).strip()
    if not s:
        return ""
    t = norm(s)
    found = []
    for pat, name in SUBJECTS:
        if re.search(pat, t):
            found.append(name)
            t = re.sub(pat, " ", t)             # «علوم قران» لا تُحسب «العلوم» أيضاً
            if name == "علوم القرآن":
                t = t.replace("علوم", " ")
    if len(found) > 1:
        return MULTI
    return found[0] if found else s


def _group(kind, has_place=True):
    if not has_place:
        return ""
    return kind if kind in ("مدرسة", "مركز") else "أخرى"


def _role(p):
    """مدير / معاون / معلم / موظف — من المنصب ثم الوصف."""
    pos = p.get("position") or ""
    if pos in ("مدير", "معاون"):
        return pos
    desc = norm(p.get("job_desc") or "")
    if "معلم" in desc or "مدرس" in desc:
        return "معلم"
    return "موظف"


def _tie(desc):
    """طبيعة الارتباط بالمكان كما في الوصف: مكلف / منسب / أصيل."""
    t = norm(desc or "")
    if "منسب" in t:
        return "منسب"
    if "مكلف" in t:
        return "مكلف"
    return "أصيل"


FILTER_KEYS = ("staff", "group", "gender", "role", "tie", "subject", "place", "home")


def matches(p, filters, kind_of=None):
    """هل الشخص ضمن فلتر الإحصائية؟ القيمة «none» = فارغ، و«|» = أي واحدة منها (عمود «أخرى» بالاختصاصات).
    نفس قواعد compute() فالقائمة تطابق الرقم المضغوط عليه."""
    pl = p.get("place") or {}
    pname = pl.get("name") or ""
    kind = pl.get("kind") or (kind_of or {}).get(pname, "")
    for key, val in (filters or {}).items():
        if key not in FILTER_KEYS or val in (None, ""):
            continue
        if key == "staff": got = p.get("staff") or ""
        elif key == "gender": got = p.get("gender") or ""
        elif key == "group": got = _group(kind, bool(pname))
        elif key == "role": got = _role(p)
        elif key == "tie": got = _tie(p.get("job_desc"))
        elif key == "place": got = pname
        elif key == "home": got = "" if _needs_home(p) else "ok"        # «none» = مكلف من المديرية بلا مدرسة أصلية
        else:                                   # subject: للمعلمين والإدارات فقط مثل compute
            if _role(p) == "موظف": return False
            got = subject_of(p.get("specialty"))
        if (got or "none") not in str(val).split("|"):
            return False
    return True


def _needs_home(p):
    """كادر تعليمي على ملاك المديرية العامة بلا مدرسة أصلية مسجّلة (تُذكر بالأوامر: «على ملاك مدرسة (…) ومكلفة في …»)."""
    from core.admin_orders import is_teaching
    return p.get("staff") == "general" and not p.get("home_school") and is_teaching(p.get("job_desc"), p.get("position", ""))


def _blank():
    return {"total": 0, "staff": Counter(), "gender": Counter(), "role": Counter(), "tie": Counter(), "subject": Counter()}


def _add(b, p):
    b["total"] += 1
    b["staff"][p.get("staff") or ""] += 1
    b["gender"][p.get("gender") or ""] += 1
    b["role"][_role(p)] += 1
    b["tie"][_tie(p.get("job_desc"))] += 1
    if _role(p) != "موظف":                      # الاختصاص للمعلمين والإدارات فقط ("" = بلا اختصاص)
        b["subject"][subject_of(p.get("specialty"))] += 1


def _out(b):
    return {"total": b["total"], "staff": dict(b["staff"]), "gender": dict(b["gender"]),
            "role": dict(b["role"]), "tie": dict(b["tie"]), "subject": dict(b["subject"])}


def compute(path=None):
    d = load_data(path)
    people = d.get("people", [])
    rows = place_rows(d)
    kind_of = {r["name"]: r["kind"] for r in rows}

    allb = _blank()
    groups = {g: _blank() for g, _ in GROUPS}
    places = {r["name"]: dict(_blank(), name=r["name"], kind=r["kind"], directors=[], assistants=[], by_subject={}) for r in rows}
    subjects = Counter()
    missing = {"gender": [], "staff": [], "specialty": [], "place": [], "home_school": []}

    for p in people:
        pl = p.get("place") or {}
        pname = pl.get("name") or ""
        kind = pl.get("kind") or kind_of.get(pname, "")
        _add(allb, p)
        _add(groups[_group(kind, bool(pname))], p)
        if pname:
            if pname not in places:
                places[pname] = dict(_blank(), name=pname, kind=kind, directors=[], assistants=[], by_subject={})
            b = places[pname]
            _add(b, p)
            role = _role(p)
            if role == "مدير": b["directors"].append(p["name"])
            elif role == "معاون": b["assistants"].append(p["name"])
            if role != "موظف":                  # أسماء كل اختصاص في المكان (تظهر عند المرور على الخانة)
                b["by_subject"].setdefault(subject_of(p.get("specialty")), []).append(p["name"])
        else:
            missing["place"].append(p["name"])
        if not p.get("gender"): missing["gender"].append(p["name"])
        if not p.get("staff"): missing["staff"].append(p["name"])
        if _needs_home(p): missing["home_school"].append(p["name"])
        sub = subject_of(p.get("specialty"))
        if sub: subjects[sub] += 1
        elif _role(p) in ("معلم", "مدير", "معاون"): missing["specialty"].append(p["name"])

    place_list = []
    for b in places.values():
        x = _out(b)
        x.update(name=b["name"], kind=b["kind"], group=_group(b["kind"]),
                 directors=b["directors"], assistants=b["assistants"], by_subject=b["by_subject"])
        place_list.append(x)

    # تنبيهات: مدرسة/مركز بلا مدير، أو بأكثر من مدير، أو بلا موظفين
    teach = [x for x in place_list if x["group"] in ("مدرسة", "مركز")]
    alerts = {
        "no_director": [x["name"] for x in teach if x["total"] and not x["directors"]],
        "many_directors": [x["name"] for x in teach if len(x["directors"]) > 1],
        "empty": [x["name"] for x in place_list if not x["total"]],
    }

    return {
        "total": allb["total"],
        "all": _out(allb),
        "groups": [dict(_out(groups[g]), key=g, title=t,
                        places=sum(1 for x in place_list if x["group"] == g)) for g, t in GROUPS],
        "places": place_list,
        "subjects": subjects.most_common(),
        "missing": missing,
        "alerts": alerts,
        "labels": {"staff": STAFF_LABELS},
    }


if __name__ == "__main__":
    import json
    r = compute()
    print(json.dumps({k: r[k] for k in ("total", "all", "groups", "subjects", "alerts")}, ensure_ascii=False, indent=1))
    print({k: len(v) for k, v in r["missing"].items()})
