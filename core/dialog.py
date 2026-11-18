# -*- coding: utf-8 -*-
"""حوار الأوامر الجديدة (تكليف، نقل، نصاب، انفكاك…). يعتمد على say/listen/ask/confirm الموجودة في Assistant،
فيعمل بالصوت وبالكتابة بنفس الكود."""
import csv, json, os, re, shutil, tempfile
from datetime import date, datetime
from pathlib import Path

from core.parsers import Parsed, NameIndex, parse_command, parse_date, parse_days, parse_gender, norm, retry, loose_command, _DIG
import core.admin_orders as O
from core.router import route
from core.choices import nums, pick_num, menu_parser
from core.arabic_io import P
from core.constants import (
    BACK, CANCEL, HINT_YN, HINT_DAYS, HINT_DATE, HINT_G, HINT_KIND, HINT_SIGN, HINT_TYPE, TYPE_Q,
)
from core.paths import OUTPUT

QUESTIONS = {
    "person": "ما اسم صاحب الأمر؟",
    "job_desc": "ما [وصفه/وصفها] الوظيفي؟ مثال: [معلم/معلمة] على ملاك مدرسة كذا. أو قل كتابة لتكتبه.",
    "specialty": "ما [اختصاصه/اختصاصها]؟",
    "to_place": "إلى أي مدرسة أو مركز؟",
    "from_place": "من أي مدرسة أو مركز؟",
    "keep_place": "في أي مدرسة يبقى [نصابه/نصابها]؟",
    "home_place": "أين [دوامه/دوامها] الأصلي بنصاب كامل؟",
    "days": "كم يوماً في الأسبوع؟",
    "which_days": "أي الأيام؟ مثال: الجمعة والسبت.",
    "prev_content": "ماذا تضمن الأمر السابق؟ مثال: تكليف، أو إجازة اعتيادية.",
    "letter_from": "من أي جهة الكتاب؟",
    "letter_content": "ماذا تضمن الكتاب؟",
    "role": "ما المهمة؟ مثال: مدير، أو معاون.",
    "requester": "من مقدم الطلب؟ الاسم والوصف. أو قل كتابة.",
    "st_text": "ما نص البيان؟ مثال: بيان تعليق مركز كذا. أو قل كتابة.",
    "free_basis": "ما سبب أو أساس الأمر؟ مثال: نظراً لإحالة السيدة فلانة إلى التقاعد. أو قل كتابة.",
    "note": "هل تضيف عبارة في نهاية الفقرة؟",
    "rel_date": "في أي تاريخ [انفك/انفكت]؟",
    "hospital": "ما اسم المستشفى أو الجهة الصحية؟ مثال: مستشفى الحكيم العام.",
    "work_place": "في أي مدرسة أو مركز [يداوم/تداوم]؟ (لنسخة الإدارة)",
    "leave_days": "كم يوماً مدة الإجازة؟",
    "leave_type": "ما نوع الإجازة المقطوعة؟",
    "after": "الانفكاك والمباشرة بعد ماذا؟",
    "from_date": "من أي تاريخ تبدأ الإجازة؟",
    "start_date": "في أي تاريخ [باشر/باشرت]؟",
}
TYPED_Q = {  # أرقام وتواريخ الكتب: بالكتابة لأن الصوت غير موثوق مع الأرقام الطويلة
    "prev_ref": "اكتب رقم الأمر السابق وتاريخه على لوحة المفاتيح.",
    "letter_ref": "اكتب رقم الكتاب وتاريخه على لوحة المفاتيح.",
    "st_ref": "اكتب رقم البيان وتاريخه على لوحة المفاتيح.",
}
ORDER = ["person", "job_desc", "staff", "leave_type", "after", "specialty", "prev_ref", "prev_content", "hospital", "letter_from", "letter_ref",
         "letter_content", "st_text", "st_ref", "free_basis", "requester", "role", "from_place", "to_place", "keep_place",
         "home_place", "days", "which_days", "leave_days", "from_date", "work_place", "rel_date", "start_date", "note"]
PLACE_KEYS = {"to_place", "from_place", "keep_place", "home_place", "work_place"}
SUGGEST_PLACE = {"work_place", "from_place"}     # يُقترح فيها مكان الدوام المحفوظ مع الشخص
DATE_KEYS = {"rel_date", "start_date", "from_date"}
STAFF = [("ملاك قسم محو الامية", "literacy"), ("ملاك المديرية العامة (مكلف في القسم أو المدارس أو المراكز)", "general"),
         ("موظف عقد", "contract")]
STAFF_LABEL = {"literacy": "ملاك قسم محو الامية", "general": "ملاك المديرية العامة", "contract": "عقد"}
TYPE_MENU = [("leave", "اجازة اعتيادية")] + [(cid, c["title"]) for cid, c in O.SPEC["clauses"].items()]
SIGNERS = {"dept": "مدير القسم", "dg": "المدير العام", "dg_acting": "بالوكالة"}


def parse_kind(text):
    n = norm(text)
    if "مركز" in n: return Parsed("ok", "مركز", "مركز")
    if "مدرس" in n: return Parsed("ok", "مدرسة", "مدرسة")
    if "ديوان" in n or "مديري" in n: return Parsed("ok", "ديوان", "ديوان/مديرية")
    if "قسم" in n or "شعبه" in n or "وحده" in n: return Parsed("ok", "قسم", "قسم")
    if "جهه" in n or "اخري" in n: return Parsed("ok", "جهة", "جهة أخرى")
    return retry("قل: مدرسة، مركز، قسم، ديوان، أو جهة أخرى.")


def female_in(A):
    """جنس صاحب الأمر من الإجابات الحالية: True/False، أو None إذا بعد ما معروف."""
    row = A["person"].value if "person" in A else A["name"].value if "name" in A else None
    g = (row or {}).get("gender") if isinstance(row, dict) else None
    if g in ("m", "f"): return g == "f"
    if "gender" in A and isinstance(A["gender"], Parsed): return bool(A["gender"].value)
    return None


def gq(text, A):
    """سؤال بصيغة [مذكر/مؤنث] ← بجنس صاحب الأمر (المذكر إذا بعد ما معروف)."""
    return O.g(text, bool(female_in(A)))


_PLACE_IN_TEXT = re.compile(r"(?:مدرسة|مدرسه|مركز)\s*\([^)]*\)")


def moved_job_desc(job, old, new):
    """الوصف الوظيفي بعد الانتقال: يستبدل المكان القديم بمكان المباشرة.
    أولاً المكان القديم نفسه (من انفك منه)، وإلا آخر «مدرسة/مركز (…)» في الوصف؛ وإن لم يوجد مكان يبقى كما هو."""
    if not job or not new or not new.get("name"):
        return job
    new_t = O.place_text(new)
    if old and old.get("name"):
        nm = re.escape(old["name"])
        for pat in (r"(?:(?:مدرسة|مدرسه|مركز)\s*)?\(\s*" + nm + r"\s*\)",       # «مدرسة (X)»
                    r"(?:(?:مدرسة|مدرسه|مركز)\s+)?" + nm):                          # «مدرسة X» بدون أقواس
            if re.search(pat, job):
                return re.sub(pat, lambda m: new_t, job, count=1)
    found = list(_PLACE_IN_TEXT.finditer(job))
    if found:
        m = found[-1]
        return job[:m.start()] + new_t + job[m.end():]
    return job


def parse_staff(text):
    n = norm(text)
    if "عقد" in n or "عقود" in n: return Parsed("ok", "contract", STAFF_LABEL["contract"])
    if "مديري" in n or "عامه" in n or "موارد" in n: return Parsed("ok", "general", STAFF_LABEL["general"])
    if "محو" in n or "قسم" in n: return Parsed("ok", "literacy", STAFF_LABEL["literacy"])
    return retry("قل: ملاك قسم محو الامية، ملاك المديرية العامة، أو عقد.")


def guess_staff(job_desc):
    """تخمين جهة الملاك من الوصف الوظيفي (للاقتراح فقط، والمستخدم يؤكد)."""
    n = norm(job_desc or "")
    if "عقد" in n or "عقود" in n: return "contract"
    if "مديريت" in n or "مديريه" in n: return "general"
    if "ملاك قسم" in n or "ملاك محو" in n or "قسمنا" in n: return "literacy"
    return None


def parse_signer(text):
    n = norm(text)
    if "وكاله" in n or n.startswith("ء"): return Parsed("ok", "dg_acting", "بالوكالة")
    if "عام" in n or "مدير عام" in n: return Parsed("ok", "dg", "المدير العام")
    if "قسم" in n: return Parsed("ok", "dept", "مدير القسم")
    return retry("قل: مدير القسم، المدير العام، أو بالوكالة. أو تخطي.")


class OrdersMixin:
    # ---------- التجهيز ----------
    def init_orders(self, data, data_path):
        self.data, self.data_path = data, Path(data_path)
        self.people = NameIndex([{"name": p["name"], "gender": p.get("gender", ""), "job_desc": p.get("job_desc", ""),
                                  "staff": p.get("staff", ""), "place": p.get("place") or {},
                                  "specialty": p.get("specialty", "")}
                                 for p in data.get("people", [])])
        rows = [{"name": s, "kind": "مدرسة"} for s in data.get("schools", [])] + \
               [{"name": c, "kind": "مركز"} for c in data.get("centers", [])] + \
               [{"name": p["name"], "kind": p.get("kind") or "جهة"} for p in data.get("other_places_rows", [])] + \
               [{"name": p, "kind": "جهة"} for p in data.get("other_places", []) if p not in [x.get("name") for x in data.get("other_places_rows", [])]]
        # ترتيب ثابت: الأماكن الجديدة تُضاف في آخر القائمة فلا تتغير أرقام الأماكن الموجودة.
        # place_order يُهيّأ بالترتيب الحالي (مدارس، مراكز، أخرى) ويُحفظ مع أول حفظ للبيانات؛ الاستيراد يعيد تهيئته.
        if not isinstance(data.get("place_order"), list):
            data["place_order"] = list(dict.fromkeys(r["name"] for r in rows))
        pos = {n: i for i, n in enumerate(data["place_order"])}
        rows.sort(key=lambda r: pos.get(r["name"], len(pos)))     # sort ثابت: غير المرتب يبقى بترتيبه في الآخر
        self.place_rows = rows
        self.places = NameIndex([{**r, "gender": ""} for r in rows])
        self.hint_places = "الأماكن: " + "، ".join(self.places.names()[:20]) if self.places.names() else ""

    def typed(self, prompt):
        """إدخال بلوحة المفاتيح (تُستبدل في الاختبار)."""
        P("   ⌨ " + prompt)
        return input("   > ").strip()

    # ---------- اختيار النوع ----------
    def _type_parser(self, text):
        """رقم أو أكثر (الأول هو الأساسي)، وإلا نص حر عبر الموجّه."""
        v = nums(text)
        if v:
            if not all(1 <= x <= len(TYPE_MENU) for x in v):
                return retry(f"الأرقام من 1 إلى {len(TYPE_MENU)}.")
            ids = list(dict.fromkeys(TYPE_MENU[x - 1][0] for x in v))
            if "leave" in ids:
                if len(ids) > 1: return retry("الإجازة تُختار وحدها.")
                return Parsed("ok", ("leave", None), "اجازة اعتيادية")
            if len({O.SPEC["clauses"][i]["kind"] for i in ids}) > 1:
                return retry("لا يمكن دمج أمر إصدار مع انفكاك/مباشرة.")
            if len(ids) > 1 and any(O.SPEC["clauses"][i].get("solo") for i in ids):
                return retry("الإجازة المرضية تُختار وحدها.")
            return Parsed("ok", ("orders", ids), " و".join(O.SPEC["clauses"][i]["title"] for i in ids))
        return route(text)

    def choose_type(self):
        """يرجع ('leave', None) أو ('orders', ids) أو (None, None) عند الإلغاء."""
        while True:
            self.emit_trace("   اكتب رقماً، أو أكثر للدمج مثل 7+6 (الأول هو الأساسي)، أو قل الاسم:")
            for i, (_, lab) in enumerate(TYPE_MENU, 1): self.emit_trace(f"   {i:>2}) {lab}")
            r = self.ask(TYPE_Q, self._type_parser, HINT_TYPE)
            if r == CANCEL: return None, None
            if r == BACK: continue
            if r.status == "confirm":
                if self.confirm(r.message) == "yes": return r.value
                continue
            return r.value

    # ---------- المحلّلات ----------
    def parse_place(self, text):
        v = nums(text)
        if v and len(v) == 1:
            if 1 <= v[0] <= len(self.place_rows):
                r = self.place_rows[v[0] - 1]
                return Parsed("ok", {"name": r["name"], "kind": r["kind"]}, r["name"])
            return retry(f"الرقم من 1 إلى {len(self.place_rows)}.")
        t, kind = (text or "").strip(), None
        m = re.match(r"^(مركز|مدرسة|مدرسه)\s+(.*)$", t)
        if m:
            kind = "مركز" if m[1] == "مركز" else "مدرسة"
            t = m[2].strip()
        if not t:
            return retry("أدخل اسم المكان أو اختر رقماً من القائمة.")
        res = self.places.match(t)
        if not isinstance(res, Parsed):
            return retry("ما فهمت اسم المكان.")
        if res.status in ("ok", "confirm", "choose"):
            v = res.value
            fb = getattr(res, "fallback", None)
            if kind and fb is not None and isinstance(fb.value, dict):
                fb.value["kind"] = kind
            if res.status == "choose":
                return Parsed("choose", candidates=res.candidates, fallback=fb)
            if isinstance(v, dict):
                if kind and not v.get("kind"):
                    v = {**v, "kind": kind}
                if not v.get("kind"):
                    return Parsed(res.status, {"name": v.get("name") or res.display, "kind": None},
                                  v.get("name") or res.display, res.message, fallback=fb)
                return Parsed(res.status, {"name": v["name"], "kind": v.get("kind") or kind},
                              v["name"], res.message, fallback=fb)
            return res
        return res

    def _free(self, text):
        if norm(text) in ("كتابه", "اكتب"):
            text = self.typed("اكتب النص ثم Enter:")
        s = re.sub(r"\s+", " ", text).strip(" .،")
        return Parsed("ok", s, s) if s else retry("ما سمعت. أعد من فضلك.")

    def _days7(self, text):
        r = parse_days(text)
        if r.status == "ok" and r.value > 7:
            return retry("الأيام في الأسبوع من واحد إلى سبعة.")
        return r

    def ask_typed(self, question, hint):
        while True:
            self.say(question)
            v = self.typed(hint)
            cmd = parse_command(v, ["back", "cancel"])
            if cmd: return BACK if cmd == "back" else CANCEL
            v = re.sub(r"\s+", " ", v.translate(_DIG)).strip()
            if re.fullmatch(r"\S+ في \d{1,2}/\d{1,2}/\d{4}", v): return Parsed("ok", v, v)
            self.say("الصيغة: الرقم ثم كلمة في ثم التاريخ. مثال: 44113 في 20/10/2026.")

    # ---------- خطوة واحدة ----------
    def step_o(self, key, optional, A):
        vr = O.variant(O.SPEC["clauses"][self._ids[0]], {k: r.value for k, r in A.items() if isinstance(r, Parsed)})
        if key in TYPED_Q:
            return self.ask_typed(vr.get("questions", {}).get(key) or TYPED_Q[key], "مثال: 44113 في 20/10/2026")
        if key == "specialty":
            return self._specialty(A, optional)
        if key == "gender":
            self.emit_trace("   1) ذكر    2) أنثى")
            return self.ask("هل هو ذكر أم أنثى؟", menu_parser([("ذكر", False), ("أنثى", True)], parse_gender), HINT_G)
        if key == "signer":
            d = O.default_signer(self._ids, {k: r.value for k, r in A.items() if isinstance(r, Parsed)})
            self.emit_trace("   1) مدير القسم    2) المدير العام    3) بالوكالة    0) كما هو")
            fb = lambda t: Parsed("ok", None, "كما هو") if parse_command(t, ["skip"]) else parse_signer(t)
            return self.ask(f"من يوقّع الأمر؟ (الافتراضي: {SIGNERS[d]})",
                            menu_parser([("مدير القسم", "dept"), ("المدير العام", "dg"), ("بالوكالة", "dg_acting")],
                                        fb, skip=True, skip_label="كما هو"),
                            HINT_SIGN)
        if key == "person":
            return self.ask(QUESTIONS[key], self.people.match, None)
        if key == "job_desc":
            return self._job_desc(A)
        if key == "staff":
            return self._staff(A)
        if key == O.SPEC["clauses"][self._ids[0]].get("variant_field"):     # نوع الإجازة، بعد ماذا…
            vs = [(v["label"], k) for k, v in O.SPEC["clauses"][self._ids[0]]["variants"].items()]
            for i, (lab, _) in enumerate(vs, 1): self.emit_trace(f"   {i}) {lab}")
            by_label = {norm(lab): (lab, k) for lab, k in vs}
            strip_al = lambda w: w[2:] if w.startswith("ال") and len(w) > 4 else w
            def fb(t):
                n = norm(t).replace("اجازه", "").strip()
                if n in by_label: return Parsed("ok", by_label[n][1], by_label[n][0])
                said = {strip_al(w) for w in n.split()}
                # الخيار الأكثر كلمات مشتركة («تغيير جهه تكليف» ← بعد تغيير جهة التكليف وليس بعد التكليف)؛ التعادل للأول
                best, hit = 0, None
                for lab, k in vs:
                    common = len(({strip_al(w) for w in norm(lab).split()} - {"بعد", "اجازه"}) & said)
                    if common > best: best, hit = common, (lab, k)
                if hit: return Parsed("ok", hit[1], hit[0])
                if key == "after":
                    return retry("اختر رقماً: " + "، ".join(f"{i} {lab}" for i, (lab, _) in enumerate(vs, 1)) + ".")
                return self._free(t)            # نوع إجازة آخر يُكتب كما هو
            return self.ask(QUESTIONS[key] + " اختر رقماً أو اكتب النوع.", menu_parser(vs, fb), None)

        if key in SUGGEST_PLACE:
            saved = (A["person"].value.get("place") or {}) if "person" in A else {}
            if saved.get("name"):
                c = self.confirm(gq(f"مكان [دوامه/دوامها] المحفوظ: {O.place_text(saved)}. هل هو المقصود؟", A))
                if c == "yes":
                    return Parsed("ok", {"name": saved["name"], "kind": saved.get("kind") or None}, saved["name"])
                if c in (BACK, CANCEL): return c
        q = gq(QUESTIONS[key], A) + (" (0 للتخطي)" if optional else "")
        if key in PLACE_KEYS:
            if self.place_rows:
                for i, r in enumerate(self.place_rows, 1): self.emit_trace(f"   {i:>2}) {r['kind']} {r['name']}")
            parser, hint = self.parse_place, self.hint_places
        elif key == "days": parser, hint = self._days7, HINT_DAYS
        elif key == "leave_days": parser, hint = parse_days, HINT_DAYS
        elif key in DATE_KEYS:
            parser, hint = (lambda t: parse_date(t, date.today())), HINT_DATE
        else: parser, hint = self._free, None
        if optional:
            base = parser
            parser = lambda t: Parsed("ok", None, "تخطي") if (nums(t) == [0] or parse_command(t, ["skip"])) else base(t)
        r = self.ask(q, parser, hint)
        if isinstance(r, Parsed) and key in PLACE_KEYS and r.value and not r.value.get("kind"):
            self.emit_trace("   1) مدرسة    2) مركز    3) قسم    4) ديوان/مديرية    5) أخرى    0) بدون تحديد")
            k = self.ask("هل هو مدرسة أم مركز أم جهة أخرى؟", menu_parser([("مدرسة", "مدرسة"), ("مركز", "مركز"), ("قسم", "قسم"), ("ديوان", "ديوان"), ("أخرى", "جهة")], parse_kind, skip=True, skip_label="بدون تحديد"), HINT_KIND)
            if not isinstance(k, Parsed): return k
            if k.value is None:
                return r
            r.value = {**r.value, "kind": k.value}
        return r

    def _specialty(self, A, optional):
        job = A["job_desc"].value if isinstance(A.get("job_desc"), Parsed) else ""
        if "اختصاص" in norm(job or ""):
            return Parsed("ok", None, "مذكور بالوصف")        # لا نكرر «اختصاص (…)» مرتين
        saved = A["person"].value.get("specialty", "") if "person" in A else ""
        if saved:
            c = self.confirm(gq(f"[اختصاصه/اختصاصها] المحفوظ: {saved}. هل هو صحيح؟", A))
            if c == "yes": return Parsed("ok", saved, saved)
            if c in (BACK, CANCEL): return c
        q = gq(QUESTIONS["specialty"], A) + (" (0 للتخطي)" if optional else "")
        p = lambda t: Parsed("ok", None, "تخطي") if (optional and (nums(t) == [0] or parse_command(t, ["skip"]))) else self._free(t)
        return self.ask(q, p, None)

    def _job_desc(self, A):
        known = A["person"].value.get("job_desc", "") if "person" in A else ""
        g = A["person"].value.get("gender") if "person" in A else ""
        female = (g == "f") if g else bool(A["gender"].value) if "gender" in A else None
        if known and "[" in known and female is not None:   # وصف مستورد بصيغة [مذكر/مؤنث]: يُحسم بالجنس قبل العرض
            known = O.g(known, female)
        if known:
            c = self.confirm(f"{'وصفها' if female else 'وصفه'} المحفوظ: {known}. هل هو صحيح؟")
            if c == "yes": return Parsed("ok", known, known)
            if c in (BACK, CANCEL): return c
        return self.ask(gq(QUESTIONS["job_desc"], A), self._free, None)

    def _staff(self, A):
        """جهة الملاك: تحدد «نسخة منه إلى» (العقود / الموارد البشرية / لا شيء إضافي)."""
        known = A["person"].value.get("staff", "") if "person" in A else ""
        if not known and "job_desc" in A:
            known = guess_staff(A["job_desc"].value)
        return self.ask_staff(known, female_in(A))

    def ask_staff(self, known, female=False):
        """يقترح القيمة المعروفة/المخمّنة للتأكيد، وإلا يعرض القائمة."""
        if known in STAFF_LABEL:
            c = self.confirm(f"جهة الملاك: {STAFF_LABEL[known]}. هل هذا صحيح؟")
            if c == "yes": return Parsed("ok", known, STAFF_LABEL[known])
            if c in (BACK, CANCEL): return c
        for i, (lab, _) in enumerate(STAFF, 1): self.emit_trace(f"   {i}) {lab}")
        return self.ask("ما جهة ملاكها؟" if female else "ما جهة ملاكه؟", menu_parser(STAFF, parse_staff), None)

    # ---------- الحوار ----------
    def active_o(self, A, need, opt):
        """تسلسل الأسئلة: الاسم ← (الجنس) ← الوصف، ثم كل الأسئلة (مطلوبة واختيارية) بترتيب ORDER الطبيعي
        (من ← إلى، المكان ← التاريخ…)، ثم التوقيع."""
        keys = [("person", False)]
        if "person" in A and not A["person"].value.get("gender"):
            keys.append(("gender", False))
        keys.append(("job_desc", False))
        rest = [(k, False) for k in need if k not in ("person", "job_desc")] + [(k, True) for k in opt]
        key = lambda kv: ORDER.index(kv[0]) if kv[0] in ORDER else 99
        for k, o in sorted(rest, key=key):
            if k == "which_days" and not (isinstance(A.get("days"), Parsed) and A["days"].value):
                continue                      # «أي الأيام؟» بلا معنى إذا ما انذكر عدد الأيام
            keys.append((k, o))
        return keys + [("signer", True)]

    def build_ans(self, A):
        p = dict(A["person"].value)
        if not p.get("gender"): p["gender"] = "f" if A["gender"].value else "m"
        ans = {"person": p}
        for k, r in A.items():
            if k not in ("person", "gender", "signer") and r.value not in (None, ""):
                ans[k] = r.value
        if "prev_content" in ans and norm(ans["prev_content"]).startswith("اجازه"):
            ans["prev_for"] = True            # «إجازة … للسيد» وليس «تغيير طبيعة عمل السيد»
        sg = A["signer"].value if "signer" in A else None
        return ans, sg

    def preview_o(self, ids, A):
        ans, sg = self.build_ans(A)
        try:
            ctx = O.build_order(ids, ans, signer=sg, issue_date=date.today())
        except (KeyError, ValueError) as e:
            self.say(f"لا يمكن إكمال الأمر: {e}"); return BACK
        self.emit_trace("\n" + "=" * 60)
        self.emit_trace(f"م / {ctx['subject']}"); self.emit_trace(ctx["preamble"])
        for p in ctx["paras"]: self.emit_trace(p)
        if ctx["exec"]: self.emit_trace(ctx["exec"])
        self.emit_trace(f"{ctx['signer_name']}  {ctx['signer_title']}".strip()); self.emit_trace("=" * 60)
        who = ans["person"]["name"]
        tries = 0
        while True:
            self.say(f"المعاينة: {ctx['subject']}، {'للمعنية' if ans['person'].get('gender') == 'f' else 'للمعني'} {who}، والتوقيع {ctx['signer_title']}. قل اعتماد للحفظ، أو رجوع للتعديل، أو إلغاء."
                     if tries == 0 else "قل اعتماد للحفظ، أو رجوع للتعديل، أو إلغاء.")
            self.emit_trace("   1) اعتماد وحفظ    2) رجوع للتعديل    3) إلغاء")
            t = self.listen(HINT_YN, silence=0.8)
            if t: self.emit_trace(f"   سمعت: «{t}»")
            k = pick_num(t or "", 3)
            if k: return {1: "approve", 2: BACK, 3: CANCEL}[k]
            cmd = loose_command(t or "", ["approve", "yes", "back", "cancel", "repeat"])
            if cmd in ("approve", "yes"): return "approve"
            if cmd in (BACK, CANCEL): return cmd
            tries += 1

    def save_o(self, ids, A):
        ans, sg = self.build_ans(A)
        OUTPUT.mkdir(exist_ok=True)
        safe = re.sub(r"[^\w]+", "_", ans["person"]["name"]).strip("_")
        path = OUTPUT / f"{datetime.now():%Y%m%d_%H%M%S}_{'+'.join(ids)}_{safe}.docx"
        O.render(path, ids, ans, signer=sg, issue_date=date.today())
        log = OUTPUT / "archive_orders.csv"
        new = not log.exists()
        with open(log, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if new: w.writerow(["الوقت", "النوع", "الاسم", "الملف"])
            w.writerow([f"{datetime.now():%Y-%m-%d %H:%M}", "+".join(ids), ans["person"]["name"], path.name])
        mv = O.variant(O.SPEC["clauses"][ids[0]], ans).get("moves_to")   # «بعد التكليف»: مكانه الجديد = مكان المباشرة
        if mv and ans.get(mv):
            ans["work_place"] = ans[mv]
            old = ans.get("from_place") or ans["person"].get("place")
            job = moved_job_desc(ans.get("job_desc") or "", old, ans[mv])
            if job and job != ans.get("job_desc"):
                ans["job_desc"] = job
                fem = ans["person"].get("gender") == "f"
                self.emit_trace(f"   ✎ تحدّث {'وصفها' if fem else 'وصفه'} المحفوظ: {O.g(job, fem)}")
        self.remember(ans)
        return path

    def remember(self, ans):
        """يحفظ الشخص ووصفه والأماكن الجديدة في data.json فلا تُسأل مرة ثانية."""
        d, changed = self.data, False
        p = ans["person"]
        row = next((x for x in d.setdefault("people", []) if x["name"] == p["name"]), None)
        if row is None:
            row = {"name": p["name"], "gender": p["gender"]}; d["people"].append(row); changed = True
        if ans.get("job_desc") and row.get("job_desc") != ans["job_desc"]:
            row["job_desc"] = ans["job_desc"]; changed = True
        if ans.get("staff") and row.get("staff") != ans["staff"]:
            row["staff"] = ans["staff"]; changed = True
        wp = ans.get("work_place")
        if wp and wp.get("name") and row.get("place", {}).get("name") != wp["name"]:
            row["place"] = {"name": wp["name"], "kind": wp.get("kind") or ""}; changed = True
        for k in PLACE_KEYS | {"place"}:
            pl = ans.get(k)
            if pl and pl.get("name"):
                kind = pl.get("kind") or "جهة"
                if kind == "مدرسة":
                    lst = d.setdefault("schools", [])
                elif kind == "مركز":
                    lst = d.setdefault("centers", [])
                else:
                    lst = d.setdefault("other_places", [])
                if pl["name"] not in lst:
                    lst.append(pl["name"]); changed = True
                    order = d.setdefault("place_order", [r["name"] for r in self.place_rows])
                    if pl["name"] not in order:
                        order.append(pl["name"])           # آخر القائمة: لا يغيّر أرقام الموجود
                    if kind != "مدرسة" and kind != "مركز":
                        # نضمن حفظ النوع إن تبين لاحقاً
                        rowp = next((x for x in d.get("other_places_rows", []) if x.get("name")==pl["name"]), None)
                        if rowp is None:
                            d.setdefault("other_places_rows", []).append({"name": pl["name"], "kind": kind}); changed=True
                        else:
                            rowp["kind"] = kind; changed=True
        if changed:
            self._save_data_safely(d)
            self.init_orders(d, self.data_path)

    def _save_data_safely(self, data):
        """يحفظ البيانات ذرياً، مع نسخة مؤرخة من الملف السابق قبل استبداله."""
        path = self.data_path
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            backup_dir = path.parent / "backups"
            backup_dir.mkdir(exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            shutil.copy2(path, backup_dir / f"{path.stem}_{stamp}{path.suffix}")

        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="", suffix=".tmp",
                prefix=f".{path.name}.", dir=path.parent, delete=False,
            ) as temp:
                temp_path = Path(temp.name)
                json.dump(data, temp, ensure_ascii=False, indent=2)
                temp.write("\n")
                temp.flush()
                os.fsync(temp.fileno())
            os.replace(temp_path, path)
        finally:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink()

    def run_orders(self, ids):
        self._ids = ids
        need, opt = O.needed_fields(ids)
        key = lambda k: ORDER.index(k) if k in ORDER else 99
        need, opt = sorted(need, key=key), sorted(opt, key=key)
        A, i = {}, 0
        while True:
            if O.SPEC["clauses"][ids[0]].get("variant_field"):     # الأسئلة تتغير حسب المتغيّر المختار
                need, opt = O.needed_fields(ids, ans={k: r.value for k, r in A.items() if isinstance(r, Parsed)})
                need, opt = sorted(need, key=key), sorted(opt, key=key)
            keys = self.active_o(A, need, opt)
            if i >= len(keys):
                r = self.preview_o(ids, A)
                if r == "approve": return self.save_o(ids, A)
                if r == CANCEL: return None
                i = len(keys) - 1
                continue
            k, optional = keys[i]
            r = self.step_o(k, optional, A)
            if r == CANCEL: return None
            if r == BACK:
                if i == 0: self.say("هذا أول سؤال.")
                else: i -= 1
                continue
            A[k] = r
            i += 1
