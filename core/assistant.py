# -*- coding: utf-8 -*-
"""محرّك الحوار النصي (مستقل عن المايك والنطق حتى يمكن اختباره بالكتابة)."""
import csv, os, re, subprocess, sys
from datetime import date, datetime

from core.arabic_io import P
from core.choices import pick_num, menu_parser
from core.constants import BACK, CANCEL, HINT_CAT, HINT_DAYS, HINT_DATE, HINT_G, HINT_YN
from core.dialog import OrdersMixin, EDIT, PERSON_DEPENDENTS, STAFF_LABEL, log_answers
from core.leave import CATEGORIES, STAFF_DEFAULT, cat_label, render, build_body, duration_words, day_name, signer_for, at_place
from core.admin_orders import SPEC, default_basis_by, place_text, upgrade_ids
from core.parsers import (
    NameIndex, Parsed, norm, parse_category, parse_command, parse_date,
    parse_days, parse_gender, parse_choice, loose_command, parse_yes_no, MONTHS,
)
from core.paths import DATA_FILE, OUTPUT
from core import balance as BAL

# «نعم» لسؤال الطباعة: اطبع، اطبعه، اطبعها، اطبعلي، طباعة…
PRINT_YES = ("اطبع", "اطبعه", "اطبعها", "اطبعلي", "اطبعه لي", "طباعه", "اطبعو", "يطبع")




def guess_category(row):
    """فئة الإجازة من بيانات الشخص المحفوظة (المنصب والوصف الوظيفي)، أو None إذا غير واضحة."""
    if (row or {}).get("position") == "مدير":
        return "principal"
    # كلمات كاملة («مدرسه» ليست «مدرس»)، و«[معلم/معلمة]» تُفصل إلى كلمتين
    words = set(norm(row.get("job_desc") or "").replace("/", " ").split()) if row else set()
    if not words:
        return None
    if words & {"موظف", "موظفه"}:
        return "employee"
    if words & {"معاون", "معاونه"}:
        return None                       # معاون: ليست من فئات الإجازة، تُسأل
    if words & {"مدير", "مديره"}:
        return "principal"
    if words & {"مكلف", "مكلفه", "منسب", "منسبه"}:     # المنسب (ملاك المديرية) مثل المكلف
        return "assigned"
    if words & {"معلم", "معلمه", "مدرس"}:
        return "teacher"
    return None


def open_file(path):
    """يفتح ملف الورد (جاهز للمراجعة والطباعة). يرجع True إذا نجح."""
    try:
        if hasattr(os, "startfile"):
            os.startfile(str(path))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except Exception as ex:
        P(f"⚠ تعذر فتح الملف تلقائياً: {ex}")
        return False


def spoken_date(d):
    return f"{day_name(d)} {d.day} {MONTHS[d.month][0]} {d.year}"


class Assistant(OrdersMixin):
    ECHO = False

    def __init__(self, data):
        self.init_orders(data, DATA_FILE)

    def init_orders(self, data, data_path):
        super().init_orders(data, data_path)
        self.schools = NameIndex([{"name": s, "gender": ""} for s in data.get("schools", [])])
        self.hint_schools = "المدارس: " + "، ".join(self.schools.names()[:20])

    def say(self, text):
        P(f"🔊 {text}")

    def listen(self, hint, silence=1.0):
        return input("> ")

    def emit_trace(self, text=""):
        P(text)

    def open_file(self, path):
        return open_file(path)

    def confirm(self, q, yes_extra=(), free=False):
        """yes_extra: كلمات موافقة خاصة بالسؤال (مثل «اطبع»).
        free: جواب ليس نعم/لا (مثل قول القيمة الصحيحة مباشرة بدل «لا») يرجع ("text", الجواب) بدل «قل نعم أو لا»."""
        for _ in range(3):
            self.say(q)
            self.emit_trace("   1) نعم    2) لا")
            text = self.listen(HINT_YN, silence=0.8)
            k = pick_num(text or "", 2)
            if k:
                return "yes" if k == 1 else "no"
            cmd = parse_command(text or "", ["back", "cancel", "repeat"])
            if cmd == "repeat":
                continue
            if cmd:
                return cmd
            yn = parse_yes_no(text or "", yes_extra)
            if yn:
                return yn
            if free and (text or "").strip():
                return ("text", text)
            self.say("قل نعم أو لا.")
        return "no"

    def ask(self, question, parser, hint, fmt=None, first=None):
        """يرجع Parsed بعد التأكيد، أو BACK، أو CANCEL.
        first: جواب قيل مسبقاً (مثلاً بدل «نعم/لا» على قيمة محفوظة) يُفهم دون إعادة السؤال."""
        silent = 0
        fed = None                            # الحقل الذي أُجيب من صورة الكتاب في هذا السؤال (لقياس دقة القراءة)
        if first is None:
            first = self.photo_first()       # قيمة من صورة الكتاب لهذا الحقل ← تُفهم كأنها قيلت (مرة واحدة)
            if first is not None: fed = self._feed[2]
        while True:
            if first is not None:
                text, first = first, None
            else:
                if fed: self.photo_redo(fed)  # قيمة الصورة لم تُفهم أو رُفضت ← سُئل المستخدم
                self.say(question)
                text = self.listen(hint, silence=1.0 if hint is None else 0.7)
            if not text:
                silent += 1
                self.say("ما سمعت شيئاً، أعد من فضلك." if silent < 3
                         else "ما أسمع شيئاً. تحقق من المايك، أو قل إلغاء.")
                continue
            self.emit_trace(f"   سمعت: «{text}»")
            cmd = parse_command(text, ["back", "cancel", "repeat"])
            if cmd == "repeat":
                continue
            if cmd == "back":
                return BACK
            if cmd == "cancel":
                return CANCEL

            res = parser(text)
            if res.status == "retry":
                self.say(res.message)
                continue

            if res.status == "choose":
                ords = ["الأول", "الثاني", "الثالث"]
                listing = "، ".join(f"{ords[i]}: {c[0]}" for i, c in enumerate(res.candidates))
                for i, c in enumerate(res.candidates, 1):
                    self.emit_trace(f"   {i}) {c[0]}")
                self.say(f"وجدت أكثر من اسم متقارب. {listing}. اكتب رقم الاسم، أو قل «لا» لاعتماد ما كتبته كإدخال جديد.")
                t2 = self.listen(HINT_YN, silence=0.8)
                c2 = parse_command(t2 or "", ["no", "back", "cancel"])
                if c2 == "back":
                    return BACK
                if c2 == "cancel":
                    return CANCEL
                idx = parse_choice(t2 or "", len(res.candidates))
                if fed and idx is not None: self.photo_redo(fed)   # اختار اسماً آخر غير قراءة الصورة («لا» = قراءتها كإدخال جديد)
                if idx is None:
                    if c2 == "no" and getattr(res, "fallback", None):
                        return res.fallback
                    continue
                return Parsed("ok", res.candidates[idx][1], res.candidates[idx][0])

            if res.status == "confirm":
                c = self.confirm(res.message or f"تقصد «{res.display}»؟")
                if c == "yes":
                    res = Parsed("ok", res.value, res.display)
                elif c == "no" and getattr(res, "fallback", None):
                    fb = res.fallback
                    if self.confirm(f"هل أعتمد «{fb.display}» كإدخال جديد؟ (نعم / لا)") == "yes":
                        res = fb
                    else:
                        continue
                elif c == "back":
                    return BACK
                elif c == "cancel":
                    return CANCEL
                else:
                    continue

            shown = fmt(res) if fmt else res.display
            if self.ECHO:
                self.say(shown)
            else:
                self.emit_trace(f"   ← {shown}")
            return res

    @staticmethod
    def active(A):
        cat = A.get("category")
        keys = ["name"]                       # الاسم أولاً: إذا محفوظ نعرف فئته من وصفه الوظيفي
        if "name" in A and not A["name"].value["gender"]:
            keys.append("gender")
        keys += ["category", "staff"]
        if cat is None or CATEGORIES[cat.value]["place"]:
            keys.append("place")
        st = A.get("staff")
        if "home_school" in A or (cat is not None and cat.value == "assigned" and st is not None and st.value == "general"
                                  and "name" in A and not A["name"].value.get("home_school")):
            keys.append("home_school")         # المكلف من المديرية: مدرسته الأصلية (تُذكر بالنص وتُحفظ معه)
        keys += ["days", "start"]
        if cat is not None and CATEGORIES[cat.value]["deputy"]:
            keys.append("deputy")
            if "deputy" in A and not A["deputy"].value["gender"]:
                keys.append("deputy_gender")
        return keys

    def step(self, key, A):
        if key == "category":
            f = self.female_of(A["name"].value, A, "gender") if "name" in A else False
            kind = ((A["name"].value.get("place") or {}).get("kind")) if "name" in A else None
            label = lambda c: at_place(cat_label(c, f), kind)          # «مديرة مركز» لمن مكانها المحفوظ مركز
            guess = guess_category(A["name"].value) if "name" in A else None
            first = None
            if guess:
                q = "فئتها حسب وصفها المحفوظ" if f else "فئته حسب وصفه المحفوظ"
                c = self.confirm(f"{q}: {label(guess)}. هل هذا صحيح؟", free=True)
                if c == "yes": return Parsed("ok", guess, label(guess))
                if c in (BACK, CANCEL): return c
                if isinstance(c, tuple): first = c[1]               # قال الفئة الصحيحة مباشرة
            opts = [(label(k), k) for k in ("teacher", "assigned", "principal", "employee")]
            for i, (lab, _) in enumerate(opts, 1): self.emit_trace(f"   {i}) {lab}")
            def parse(t):                         # الرقم أو الكلام، والعرض بجنس صاحب الطلب
                r = menu_parser(opts, parse_category)(t)
                if r.status == "ok": r.display = label(r.value)
                return r
            return self.ask("ما فئة صاحبة الطلب؟ " + "، ".join(lab for lab, _ in opts[:3]) + "، أو " + opts[3][0] + "."
                            if f else "ما فئة صاحب الطلب؟ معلم، معلم مكلف، مدير مدرسة، أو موظف في المديرية.",
                            parse, HINT_CAT, first=first)
        if key == "home_school":
            return self.ask_party(A, "home_school", optional=True)
        if key == "name":
            return self.ask("ما اسم صاحب الطلب؟", self.people.match, None)     # بحث في القاعدة، أو إدخال جديد
        if key == "gender":
            return self.ask("هل هو ذكر أم أنثى؟", parse_gender, HINT_G)
        if key == "staff":
            saved = self.saved_staff(A["name"].value["name"])
            if saved in STAFF_LABEL and not self._editing:       # المحفوظ يُعتمد بلا سؤال (يُغيَّر من «تعديل حقل»)
                return self.auto_answer("جهة الملاك", saved, STAFF_LABEL[saved])
            return self.ask_staff(saved or STAFF_DEFAULT[A["category"].value],
                                  self.female_of(A["name"].value, A, "gender"))
        if key == "place":
            # المدرسة أو المركز: المحفوظ يُقترح، وإلا القائمة المرقّمة نفسها في الأوامر (رقم أو اسم)
            saved = A["name"].value.get("place") or {}
            first = None
            if saved.get("name") and saved.get("kind") in ("مدرسة", "مركز", "", None):
                fem = self.female_of(A["name"].value, A, "gender")
                c = self.confirm(f"{'مكان دوامها' if fem else 'مكان دوامه'} المحفوظ: {place_text(saved)}. هل هو المقصود؟", free=True)
                if c == "yes": return Parsed("ok", {"name": saved["name"], "kind": saved.get("kind") or "مدرسة"}, saved["name"])
                if c in (BACK, CANCEL): return c
                if isinstance(c, tuple): first = c[1]
            return self.ask_place("ما اسم المدرسة أو المركز؟", first=first)
        if key == "days":
            bal = self.leave_balance(A)
            if bal:
                self.emit_trace("📊 " + BAL.line(bal))
            return self.ask("كم يوماً مدة الإجازة؟", parse_days, HINT_DAYS,
                            fmt=lambda r: duration_words(r.value))
        if key == "start":
            r = self.ask("من أي تاريخ تبدأ الإجازة؟",
                         lambda t: parse_date(t, date.today()), HINT_DATE,
                         fmt=lambda r: spoken_date(r.value))
            return self.check_balance(A, r)
        if key == "deputy":
            kind = (A["place"].value or {}).get("kind") if "place" in A else None
            return self.ask(at_place("ما اسم معاون المدرسة الذي سيدير المدرسة خلال الإجازة؟", kind),
                            self.people.match, None)
        if key == "deputy_gender":
            return self.ask("هل المعاون ذكر أم أنثى؟", parse_gender, HINT_G)

    def leave_balance(self, A, on=None):
        """رصيد صاحب الطلب (core.balance) في فترة on، وبلا on الفترة الحالية (في آب: العام الدراسي القادم)."""
        if not isinstance(A.get("name"), Parsed) or not isinstance(A.get("category"), Parsed):
            return None
        row, cat = A["name"].value, A["category"].value
        row = {**row, "leave_prior": self.leave_prior_of(row["name"])}     # الرصيد السابق (صفحة الموظفين)
        try:
            arc = OUTPUT / "archive.csv"                      # OUTPUT هنا (الاختبارات تحوّله لمجلد مؤقت)
            s = BAL.summary(row["name"], row, cat, on=on, path=arc)
            if on is None and not s["inside"]:              # العطلة الصيفية: الرصيد للعام الدراسي القادم
                s = BAL.summary(row["name"], row, cat, on=date.fromisoformat(s["to"]).replace(month=12, day=31), path=arc)
            return s
        except Exception as e:                              # الرصيد معلومة مساعدة: لا يوقف الأمر
            sys.stderr.write(f"[balance] {type(e).__name__}: {e}\n")
            return None

    def balance_note(self, A, kw):
        """للمعاينة: «الرصيد بعدها يومان من 7 (العام الدراسي …)» أو «تتجاوز الرصيد بـ …»."""
        bal = self.leave_balance(A, on=kw["start"])
        if not bal:
            return None
        left = bal["left"] - kw["days"]
        if left >= 0:
            return f"الرصيد بعدها {BAL.days_word(left, True)} من {bal['quota']} ({bal['period']})"
        return f"تتجاوز الرصيد بـ {BAL.days_word(-left)} ({bal['period']})"

    def check_balance(self, A, r):
        """بعد تاريخ البداية: إجازة الكادر التعليمي في العطلة الصيفية، أو مدة أكثر من المتبقي ← تأكيد (لا ← سؤال المدة من جديد)."""
        if not isinstance(r, Parsed) or r.status != "ok" or not isinstance(A.get("days"), Parsed):
            return r
        s = self.leave_balance(A, on=r.value)
        if not s:
            return r
        f = self.female_of(A["name"].value, A, "gender")
        if s["kind"] == BAL.TEACHING and not s["inside"]:
            c = self.confirm(f"تاريخ البداية يقع في العطلة الصيفية (خارج العام الدراسي الذي ينتهي {BAL.fmt_iso(s['to'])}). هل هو صحيح؟")
            if c in (BACK, CANCEL): return c
            if c != "yes": return self.step("start", A)
            return r
        days = A["days"].value
        if days > s["left"]:
            left = f"المتبقي من {'رصيدها' if f else 'رصيده'} {BAL.days_word(max(s['left'], 0), True)} من {s['quota']} ({s['period']})"
            c = self.confirm(f"المدة ({duration_words(days)}) أكثر من الرصيد: {left}. هل تستمر؟")
            if c in (BACK, CANCEL): return c
            if c != "yes":                                   # يرجع لسؤال المدة (يُمسح فيُسأل حتى في «أمر مشابه»)
                A.pop("days", None)
                return BACK
        return r

    def prefill_from(self, rec):
        """سجل الأرشيف ← (النوع، المقاطع، إجابات). الشخص والمعاون يُحدَّثان من القاعدة الحالية إن وُجدا."""
        from core.dialog import answers_from
        A = answers_from(rec)
        ids, extra = upgrade_ids(rec.get("ids") or [])        # مقطع قديم وُحّد (مباشرة مدير مدرسة ← مباشرة)
        for k, v in extra.items():
            if k not in A: A[k] = Parsed("ok", v, v)
        by = default_basis_by(ids[0]) if ids else None
        if by and "basis_by" not in A:                        # أمر محفوظ قبل سؤال الاستناد: استناده كما كان
            A["basis_by"] = Parsed("ok", by, SPEC["basis_choice"][by])
        for k in ("person", "name", "deputy"):
            if k in A and isinstance(A[k].value, dict):
                r = self.people.match(A[k].value.get("name", ""))
                if r.status == "ok":
                    A[k].value = r.value
        kind = "leave" if rec.get("kind") == "leave" else "orders"
        self._preset = {}
        return kind, (ids or None), A

    def saved_staff(self, name):
        row = next((p for p in self.data.get("people", []) if p["name"] == name), None)
        return (row or {}).get("staff", "")

    @staticmethod
    def female_of(row, A, gkey):
        g = row["gender"]
        return (g == "f") if g else bool(A[gkey].value)

    def build_kwargs(self, A):
        cat = A["category"].value
        row = A["name"].value
        kw = dict(name=row["name"], female=self.female_of(row, A, "gender"),
                  category=cat, start=A["start"].value, days=A["days"].value, staff=A["staff"].value)
        if CATEGORIES[cat]["place"]:
            kw["place"] = A["place"].value["name"]
            kw["place_kind"] = A["place"].value.get("kind") or "مدرسة"      # سجلات قديمة بلا نوع = مدرسة
        if CATEGORIES[cat]["deputy"]:
            d = A["deputy"].value
            kw.update(deputy_name=d["name"], deputy_female=self.female_of(d, A, "deputy_gender"))
        home = A["home_school"].value if isinstance(A.get("home_school"), Parsed) else row.get("home_school")
        if home and cat == "assigned": kw["home"] = home
        return kw

    def draft(self, A, current):
        """المسودة الحية للإجازة الاعتيادية (انظر OrdersMixin.draft_o)."""
        try:
            from core.dialog import ph_mark, FIELD_LABELS
            from core.leave import copies_for
            val = lambda k: A[k].value if isinstance(A.get(k), Parsed) else None
            row, cat, dep = val("name"), val("category"), val("deputy")
            female = bool(row and (row.get("gender") or "gender" in A) and self.female_of(row, A, "gender"))
            days, place = val("days"), val("place")
            body = build_body(name=(row or {}).get("name"), female=female, category=cat, start=val("start"), days=days,
                              place=(place or {}).get("name", ""), deputy_name=(dep or {}).get("name", ""),
                              deputy_female=bool(dep and (dep.get("gender") or "deputy_gender" in A)
                                                 and self.female_of(dep, A, "deputy_gender")),
                              ph=lambda k: ph_mark(k.lstrip("~"), k.startswith("~")),
                              place_kind=(place or {}).get("kind") or "مدرسة",
                              home=(val("home_school") or (row or {}).get("home_school") or "") if cat == "assigned" else "",
                              staff=val("staff") or "")
            sname, stitle = signer_for(days, date.today()) if days else ("", "")
            self.show_draft({"kind": "leave", "subject": "إجازة اعتيادية", "preamble": "", "paras": [body], "exec": "",
                             "signer_name": sname, "signer_title": stitle,
                             "copies": copies_for(cat, val("staff"), (place or {}).get("kind") or "مدرسة", (place or {}).get("name") or "") if cat else [],
                             "current": current, "labels": FIELD_LABELS})
        except Exception as e:                 # المسودة للعرض فقط
            sys.stderr.write(f"[draft] {type(e).__name__}: {e}\n")

    def preview(self, A):
        try:
            kw = self.build_kwargs(A)
            body = build_body(**kw)
        except ValueError as e:
            self.say(f"لا يمكن إكمال الأمر: {e}")
            return BACK
        self.emit_trace("\n" + "=" * 60 + "\n" + body + "\n" + "=" * 60)
        c = CATEGORIES[kw["category"]]
        parts = [f"الاسم {kw['name']}", at_place(cat_label(kw["category"], kw["female"]), kw.get("place_kind"))]
        if "place" in kw:
            parts.append(f"في {kw['place']}")
        parts += [f"المدة {duration_words(kw['days'])}", f"ابتداءً من {spoken_date(kw['start'])}",
                  f"والتوقيع {signer_for(kw['days'], date.today())[1]}"]
        note = self.balance_note(A, kw)
        if note:
            parts.append("و" + note)
            self.emit_trace("📊 " + note)
        if "deputy_name" in kw:
            parts.append(f"والمعاون {kw['deputy_name']}")
        return self.preview_menu("المعاينة: " + "، ".join(parts) + ".", A)

    def save(self, A):
        kw = self.build_kwargs(A)
        OUTPUT.mkdir(exist_ok=True)
        safe = re.sub(r"[^\w]+", "_", kw["name"]).strip("_")
        path = OUTPUT / f"{datetime.now():%Y%m%d_%H%M%S}_{safe}.docx"
        render(path, issue_date=date.today(), **kw)
        self.log_photo(path, A)
        log = OUTPUT / "archive.csv"
        new = not log.exists()
        with open(log, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["الوقت", "الفئة", "الاسم", "المدرسة", "الأيام", "البداية", "الملف"])
            w.writerow([f"{datetime.now():%Y-%m-%d %H:%M}", kw["category"], kw["name"], kw.get("place", ""),
                        kw["days"], kw["start"].isoformat(), path.name])
        log_answers(path, "leave", None, A)
        place, kind = kw.get("place"), kw.get("place_kind") or "مدرسة"
        self.remember({
            "person": {"name": kw["name"], "gender": "f" if kw["female"] else "m"},
            "staff": kw["staff"],
            "home_school": A["home_school"].value if isinstance(A.get("home_school"), Parsed) else None,
            "place": {"name": place, "kind": kind} if place else None,
            "work_place": {"name": place, "kind": kind} if place else None,   # مكان الإجازة يصير مكانه المحفوظ
        })
        return path

    def run_one(self, prefill=None):
        """prefill: إجابات جاهزة («أمر مشابه») ← المعاينة مباشرة. «تعديل حقل» يسأل حقلاً واحداً ثم يرجع للمعاينة."""
        A, i = dict(prefill or {}), 0
        jump, edit, back = bool(prefill), False, False
        while True:
            keys = self.active(A)
            if jump:
                i = next((j for j, k in enumerate(keys) if k not in A), len(keys))
            if i >= len(keys):
                jump = False
                self.draft(A, None)
                r = self.preview(A)
                if r == "approve":
                    return self.save(A)
                if r == CANCEL:
                    return None
                if isinstance(r, tuple) and r[0] == "person":     # «بيانات الموظف» حُفظت من نافذة المعاينة
                    self.reload_person(A, r[1], key="name")
                    continue
                if r == EDIT:
                    k = self.choose_edit(keys, A)
                    if k in keys:
                        i, edit = keys.index(k), True
                    continue
                i, back = len(keys) - 1, True
                continue
            self._editing = edit
            self.draft(A, keys[i])
            self._feed = (["leave"], keys, None if edit else keys[i])
            try:
                r = self.step(keys[i], A)
                self.photo_got(keys[i], r)
            finally:
                self._editing = False
                self._feed = None
            if r == CANCEL:
                return None
            if r == BACK:
                if edit or jump:
                    edit, jump = False, True          # أثناء التعديل: رجوع = العودة للمعاينة
                elif i == 0:
                    return BACK                       # رجوع من أول سؤال ← قائمة أنواع الأوامر
                else:
                    i, back = i - 1, True
                continue
            k = keys[i]
            if back and r.auto and i > 0:
                A[k] = r; i -= 1                      # لم يُسأل، فالرجوع يكمل للسؤال الذي قبله
                continue
            back = False
            if (edit or jump) and k in PERSON_DEPENDENTS and k in A and A[k].value != r.value:
                for dep in PERSON_DEPENDENTS[k]:
                    A.pop(dep, None)
            A[k] = r
            i += 1
            if edit:
                edit, jump = False, True

    PRINT_Q = "هل تريد طباعته؟"

    def can_print(self):
        """الواجهة تطبع مباشرة؟ (الويب: نعم. الطرفية/الصوت تفتح الملف في Word للطباعة منه)."""
        return False

    def print_file(self, path):
        """يطبع الملف؛ يرجع (نجح؟، رسالة)."""
        return False, "الطباعة غير متاحة هنا."

    def after_save(self, path):
        """بعد الحفظ: يعلن الملف، ثم يسأل عن الطباعة إن كانت الواجهة تطبع."""
        self.emit_trace(f"الملف: {path}")
        from core import backup
        backup.schedule()                  # نسخة إلى Google Drive بالخلفية (يُفعَّل من main فقط)
        opened = self.open_file(path)
        msg = ("تم الحفظ، وفتحت لك ملف الورد جاهزاً للطباعة." if opened
               else "تم الحفظ. الملف في مجلد أوردرز.")
        from core.greeting import thanks
        word = thanks()
        self.say_hold(f"{msg} {word}" if word else msg)     # كلمة الشكر تُقرأ كاملة قبل سؤال الطباعة
        if self.can_print() and self.confirm_saved(self.PRINT_Q, PRINT_YES) == "yes":
            self.say("جارٍ الطباعة…")
            ok, msg = self.print_file(path)
            self.say(msg)

    SAVED_BACK = "لا يوجد سؤال قبل هذا. لتعديل أمر محفوظ افتح الأرشيف واختر «أمر مشابه»."

    def confirm_saved(self, q, yes_extra=()):
        """سؤال نعم/لا بعد انتهاء الأمر (حفظ أو إلغاء): «رجوع» لا معنى له هنا، فيُشرح ويُعاد السؤال (كان «رجوع» ينهي الجلسة)."""
        for _ in range(3):
            c = self.confirm(q, yes_extra)
            if c != BACK:
                return c
            self.say(self.SAVED_BACK)
        return "no"

    DAILY_GREETING = False                # يُفعَّل من main() بالويب والصوت (الاختبارات لا تكتب حالة الترحيب)

    def welcome(self):
        """أول جلسة في اليوم: الصلاة على محمد وآل محمد وفضيلة من greetings.json (core/greeting.py)."""
        from core.admin_orders import SETTINGS
        if self.DAILY_GREETING and SETTINGS.get("daily_greeting", True):
            from core.greeting import greeting
            return greeting(settings=SETTINGS)
        return "مرحباً. تستطيع أن تقول في أي وقت: رجوع، إعادة، أو إلغاء."

    def say_hold(self, text):
        """رسالة تُقرأ كاملة قبل السؤال التالي (الترحيب، والحفظ مع كلمة الشكر)؛ الويب يستبدلها."""
        self.say(text)

    def run(self, similar=None):
        """similar: سجل أمر سابق من الأرشيف ← يبدأ بإجاباته (أمر مشابه)."""
        self.say_hold(self.welcome())
        while True:
            self.refresh_data()               # تعديلات صفحة الموظفين تظهر من الأمر التالي
            prefill = None
            self._photo_used = set()          # قيم صورة الكتاب المستعملة في هذا الأمر
            self._photo_trace = {}            # وما حصل لكل قيمة (photo_accuracy.csv عند الحفظ)
            if similar:
                kind, ids, prefill = self.prefill_from(similar)
                similar = None
                self.say("أمر مشابه: راجع المعاينة، واختر «تعديل حقل» لتغيير ما تريد.")
            else:
                kind, ids = self.choose_type()
                if kind and self.photo_reading():
                    self.say("📷 من صورة الكتاب: أملأ ما قرأته منه، وأسأل فقط عن الباقي. راجع الإدخالات قبل الاعتماد.")
            if kind == "leave":
                path = self.run_one(prefill)
            elif kind == "orders":
                path = self.run_orders(ids, prefill)
            else:
                path = None
            if path == BACK:                  # «رجوع» من أول سؤال: اختيار النوع من جديد (اختار نوعاً خطأ)
                self.say("رجعنا لاختيار نوع الأمر.")
                continue
            if path:
                self.after_save(path)
                self.photo_done()             # الأمر التالي لا يأخذ قيم هذا الكتاب
            else:
                self.say("تم الإلغاء.")
            ans = self.confirm_saved("هل تريد كتابة أمر جديد؟")
            if ans != "yes":
                self.say("في أمان الله.")
                return
