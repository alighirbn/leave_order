# -*- coding: utf-8 -*-
"""محرك الأوامر الإدارية العام: كل نوع أمر = مقطع (clause) في orders_spec.json، والمحرك واحد."""
import copy, json, re
from datetime import date, datetime

from docxtpl import DocxTemplate
import docx

from core.leave import day_name, fmt_date
from core.parsers import norm
from core.paths import ORDERS_TEMPLATE, LEAVE_TEMPLATE, SPEC_FILE, SETTINGS_FILE

SPEC = json.loads(SPEC_FILE.read_text(encoding="utf-8"))
SETTINGS = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))

_GEN = re.compile(r"\[([^/\]]*)/([^\]]+)\]")
_OPT = re.compile(r"<<(.*?)>>", re.S)
_KEY = re.compile(r"\{(\w+)\}")
# مفاتيح يحسبها المحرك بنفسه (لا تُسأل من المستخدم)
DERIVED = {"who", "who_named", "who_nisab", "who_prev", "who_for", "who_staff", "who_perm", "who_name", "who_ret", "who_ret_for", "note_mgr", "summer_line", "staff_title", "days_text", "leave_days_text", "variant_title", "variant_phrase", "person", "admin_ref", "min_ref"}
PLACES = ("to_place", "from_place", "keep_place", "home_place", "work_place", "note_place")


def g(text, female):
    """[السيد/السيدة] ← حسب الجنس."""
    return _GEN.sub(lambda m: m[2] if female else m[1], text)


# ---------- مراجع الأوامر حسب التاريخ (نفس فكرة ministerial_ref) ----------
def ref_by_date(key, d):
    ref = None
    for o in sorted(SETTINGS[key], key=lambda o: o["from"]):
        if datetime.strptime(o["from"], "%Y-%m-%d").date() <= d:
            ref = o.get("ref") or o.get("name")
    if ref is None:
        raise ValueError(f"لا يوجد مدخل في settings.json/{key} قبل {fmt_date(d)}")
    return ref


# ---------- قوالب نصية ----------
def keys_of(text):
    """(مطلوبة, اختيارية) من نص قالب."""
    opt = {k for blk in _OPT.findall(text) for k in _KEY.findall(blk)}
    req = set(_KEY.findall(_OPT.sub("", text)))
    return req, opt


def fill(text, a, draft=None):
    """draft (للمسودة الحية في الويب): {"ph": key→نص علامة, "show": key→هل يُظهر مقطعاً اختيارياً ناقصاً}.
    بدونه: الحقل المطلوب الناقص خطأ. معه: يصير علامة ⟦حقل⟧ بدل الخطأ."""
    val = (lambda k: str(a[k]) if a.get(k) else draft["ph"](k)) if draft else (lambda k: str(a[k]))

    def opt(m):
        ks = _KEY.findall(m[1])
        miss = [k for k in ks if not a.get(k)]
        if miss and not (draft and all(draft["show"](k) for k in miss)):
            return ""
        return _KEY.sub(lambda mm: val(mm[1]), m[1])
    text = _OPT.sub(opt, text)
    miss = [k for k in _KEY.findall(text) if not a.get(k)]
    if miss and not draft:
        raise KeyError("حقول ناقصة: " + "، ".join(sorted(set(miss))))
    return _KEY.sub(lambda m: val(m[1]), text)


_NAMED_KIND = {"شعبه", "قسم", "ديوان", "مديريه"}      # اسم يبدأ بنوعه: «شعبة محو الامية في قضاء الكوفة» يُكتب كما هو


def place_text(p):
    if isinstance(p, dict):
        if p.get("kind") not in ("مدرسة", "مركز"):
            w = (norm(p["name"]).split() or [""])[0]
            if (w[2:] if w.startswith("ال") else w) in _NAMED_KIND:
                return p["name"]
        return f"{p['kind']} ({p['name']})" if p.get("kind") else f"({p['name']})"
    return str(p)


# ---------- المقاطع ----------
def _clauses(ids):
    cl = [SPEC["clauses"][i] for i in ids]
    if len({c["kind"] for c in cl}) > 1:
        raise ValueError("لا يمكن دمج أمر إصدار مع أمر انفكاك/مباشرة")
    if len(cl) > 1 and any(c.get("solo") for c in cl):
        raise ValueError("«" + "، ".join(c["title"] for c in cl if c.get("solo")) + "» يُكتب وحده ولا يُدمج")
    return cl


def detect(text):
    """يلتقط المقاطع المذكورة في الكلام: «اعفاء وتغيير جهة تكليف» ← [relieve_acting, change_place]."""
    from core.parsers import norm
    n = " " + re.sub(r"(?<= )و(?=\S{3,})", "", norm(text)) + " "   # «وتغيير» ← «تغيير»
    found, used = [], []
    # الأطول أولاً حتى لا يبتلع «تكليف» عبارة «تغيير جهة تكليف»
    cands = [(len(norm(a)), cid, norm(a)) for cid, c in SPEC["clauses"].items() for a in c["aliases"]]
    for _, cid, a in sorted(cands, reverse=True):
        if cid in found: continue
        if f" {a} " in n and not any(a in u for u in used):
            found.append(cid); used.append(a)
    return sorted(found, key=lambda c: n.find(" " + next(norm(a) for a in SPEC["clauses"][c]["aliases"] if f" {norm(a)} " in n)))


def variant(c, ans):
    """متغيّر المقطع حسب حقل (مثل نوع الإجازة في «قطع إجازة»). القيمة الحرة تصبح متغيّراً عاماً."""
    f = c.get("variant_field")
    if not f or not ans or not ans.get(f):
        return {}
    v = ans[f]
    if v in c["variants"]: return c["variants"][v]
    if c.get("variant_free"): return {}        # مضمون حر (المباشرة): الصيغة العامة
    return {"title": f"إجازة {v}", "phrase": f"الاجازة {v}"}


def alias_preset(text, ids):
    """إجابات تُفهم من عبارة النوع نفسها: «مباشرة مدير مدرسة» ← مضمون الأمر السابق (تكليف مدراء…) بلا سؤال."""
    from core.parsers import norm
    if len(ids) != 1: return {}
    n = " " + " ".join(norm(text).split()) + " "
    hits = [(len(norm(a)), v) for a, v in SPEC["clauses"][ids[0]].get("alias_presets", {}).items() if f" {norm(a)} " in n]
    return dict(max(hits, key=lambda h: h[0])[1]) if hits else {}


def upgrade_ids(ids):
    """معرّفات سجلات/ملفات قديمة لمقاطع وُحّدت (start_principal ← start) ← (المعرّفات الحالية، إجابات تُكمَّل)."""
    legacy = SPEC.get("legacy_ids", {})
    out, extra = [], {}
    for i in ids or []:
        if isinstance(legacy.get(i), dict):
            out.append(legacy[i]["id"]); extra.update(legacy[i].get("answers", {}))
        else:
            out.append(i)
    return out, extra


def resolve_basis(ids, override=None, ans=None):
    if override is not None:
        want = list(override)
    else:
        c = _clauses(ids)[0]
        want = list(variant(c, ans).get("basis") or c.get("basis", []))   # استناد المقطع الأول (الأساسي)
        by = (ans or {}).get("basis_by")
        if c.get("basis_by") and by in SPEC["basis_choice"]:   # «على ماذا يستند الأمر؟» يستبدل الطلب/المذكرة الافتراضية
            want = [b for b in want if b not in SPEC["basis_choice"]] + [by]
    return sorted(want, key=SPEC["basis_order"].index)


def text_of(c, ans):
    """نص المقطع (أو نص المتغيّر). قد يكون قائمة = عدة فقرات (مثل انفك… / باشر…)."""
    t = variant(c, ans).get("text") or c["text"]
    return t if isinstance(t, list) else [t]


def preamble_of(c, ans):
    """ديباجة بدل الاستناد: الانفكاك/المباشرة (followup_preamble أو المتغيّر)، والكتاب (letter) «تحية طيبة ...»."""
    vr = variant(c, ans)
    if "preamble" in vr: return vr["preamble"]
    if "preamble" in c: return c["preamble"]          # "" = بلا ديباجة (الإحالة إلى مستشفى)
    return SPEC["followup_preamble"]


def heading_of(c, ans=None):
    """السطر الأول: «أمر إداري»، أو «إلى/ {الجهة}» للكتاب (تأييد)، أو من المتغيّر (حقوق تقاعدية: «الى /هيئة التقاعد…»)."""
    return variant(c, ans).get("heading") or c.get("heading") or "أمر إداري"


DESC_KEYS = {"job_desc", "who", "who_named", "who_nisab", "who_prev", "who_for", "who_staff", "who_perm", "who_ret", "who_ret_for"}


def uses_desc(ids, ans=None):
    """هل نص الأمر يذكر الوصف الوظيفي؟ (لا: عدم تعارض «الموظفة بعنوان…»، مباشرة مدير مدرسة «السيدة (…)» فقط)
    — عندها لا معنى لسؤال المدرسة الأصلية."""
    cl = _clauses(ids)
    texts = [t for c in cl for t in text_of(c, ans)] + [heading_of(cl[0], ans)]
    if cl[0]["kind"] in ("followup", "letter"): texts.append(preamble_of(cl[0], ans))
    else: texts += [SPEC["basis"][b] for b in resolve_basis(ids, None, ans)]
    return any(DESC_KEYS & (r | o) for r, o in map(keys_of, texts))


def needed_fields(ids, basis=None, ans=None):
    """الحقول التي يجب سؤالها (بالترتيب) والاختيارية — يستخدمها الحوار الصوتي.
    ans: الإجابات الحالية، حتى يتغير السؤال حسب المتغيّر (مثل نوع الإجازة المقطوعة)."""
    cl = _clauses(ids)
    vr = variant(cl[0], ans)
    texts = [t for c in cl for t in text_of(c, ans)]
    texts.append(heading_of(cl[0], ans))
    if cl[0]["kind"] in ("followup", "letter"):
        texts.append(preamble_of(cl[0], ans))
    else:
        texts += [SPEC["basis"][b] for b in resolve_basis(ids, basis, ans)]
    req, opt = set(), set()
    for t in texts:
        r, o = keys_of(t); req |= r; opt |= o
    defaults = {k for c in cl for k in c.get("defaults", {})} | set(vr.get("defaults", {}))   # قيم معروفة لا تُسأل
    req = {k for k in req if not k.endswith("_day")}
    ask = {k for c in cl for k in (vr["ask"] if c is cl[0] and "ask" in vr else c.get("ask", []))}   # المتغيّر قد يغيّر الأسئلة
    req = (req - DERIVED - defaults) | {"person", "job_desc"} | ask
    if cl[0].get("basis_by"): req.add("basis_by")
    allowed_opt = {k for c in cl for k in c.get("ask_opt", [])}      # الاختياري الذي نسأل عنه فعلاً
    if "ask_opt" in vr: allowed_opt = set(vr["ask_opt"])
    if group_ok(cl, ans): allowed_opt.add("others")                  # انفكاك/مباشرة لأكثر من موظف
    order = list(SPEC["fields"])
    key = lambda k: order.index(k) if k in order else 99
    need = ["person", "job_desc"] + sorted(req - {"person", "job_desc"}, key=key)
    return need, sorted(allowed_opt - req, key=key)


# ---------- التوليد ----------
def _prep(ids, ans, basis, issue):
    a = {k: v for k, v in ans.items()}
    p = a["person"]
    a["person"] = p["name"]
    female = p.get("gender") == "f"
    job = a.get("job_desc") or p.get("job_desc") or ""
    if a.get("specialty"): job += f" اختصاص ({a['specialty']})"
    raw = job.strip()                         # الكفالة والتقاعد لها صياغة ملاك خاصة (perm_desc/ret_desc): من الوصف كما هو
    a["job_desc"] = raw
    if (ans.get("staff") or p.get("staff")) == "literacy":    # ملاك محو الأمية يُذكر بكل الأوامر (كالنماذج، قرار المستخدم 2026-11-26)
        a["job_desc"] = staff_desc(raw, "literacy")          # «معلمة على ملاك قسم محو الامية في مدرسة (X)»
    for k in PLACES:
        if k in a and a[k]: a[k] = place_text(a[k])
    for k, v in list(a.items()):
        if isinstance(v, date):
            a[k] = fmt_date(v); a[k + "_day"] = day_name(v)
    if a.get("days"):
        n = int(a["days"]); a["days_text"] = {1: "يوم واحد", 2: "يومين"}.get(n, f"({n} أيام)")
    if a.get("leave_days"):
        a["leave_days_text"] = leave_days_text(int(a["leave_days"]))
    if a.get("guaranteed"): a["guaranteed"] = guaranteed_text(a["guaranteed"])
    if a.get("free_basis"): a["free_basis"] = a["free_basis"].lstrip("و")
    for c in _clauses(ids):
        for k, v in c.get("defaults", {}).items(): a.setdefault(k, v)
    for k, v in variant(_clauses(ids)[0], ans).get("defaults", {}).items(): a.setdefault(k, v)   # مثل «بعد التكليف» ← (تكليف)
    vr = variant(_clauses(ids)[0], ans)
    if vr: a["variant_title"], a["variant_phrase"] = vr.get("title", ""), vr.get("phrase", "")
    a["who_named"] = f"[السيد/السيدة] ({a['person']}) {a['job_desc']}".strip()
    a["who_name"] = f"[السيد/السيدة] ({a['person']})"        # بلا وصف (مباشرة مدير مدرسة: الأمر الأصلي جماعي)
    a["note_mgr"] = ans.get("note_mgr") or "مدير"               # مذكرة مدير/مديرة المكان (يحسمه الحوار من القاعدة)
    in_pre = "request" in basis
    a["who"] = "الموما [اليه/اليها] اعلاه" if in_pre else a["who_named"]
    a["who_nisab"] = "نصاب[ه/ها]" if in_pre else "نصاب " + a["who_named"]
    a["who_staff"] = f"[السيد/السيدة] ({a['person']}) {staff_desc(a['job_desc'], ans.get('staff'))}".strip()
    a["who_perm"] = f"[السيد/السيدة] ({a['person']}) {perm_desc(raw, ans.get('staff'))}".strip()
    if ans.get("staff") in STAFF_TITLE: a["staff_title"] = STAFF_TITLE[ans["staff"]]   # عدم تعارض: «على ملاك الجهاز التنفيذي»
    a["who_ret"] = f"[السيد/السيدة] ({a['person']}) {ret_desc(raw, ans.get('staff'), a.get('job_title'), a.get('grade'), a.get('stage'))}".strip()
    a["who_ret_for"] = a["who_ret"].replace("[السيد/السيدة]", "[للسيد/للسيدة]", 1)
    if a.get("reward_days"):                                   # «180» ← «180 يوم»
        r = str(a["reward_days"]).strip()
        a["reward_days"] = r + " يوم" if r.isdigit() else r
    if a.get("summer_pay") == "نعم": a["summer_line"] = "صرف رواتب العطلة الصيفية."
    a["who_for"] = a["who_named"].replace("[السيد/السيدة]", "[للسيد/للسيدة]")
    a["who_prev"] = a["who_named"].replace("[السيد/السيدة]", "[للسيد/للسيدة]") if a.get("prev_for") else a["who_named"]
    for k, src, b in (("admin_ref", "admin_orders", "admin_order"), ("min_ref", "ministerial_orders", "ministerial")):
        if b in basis: a[k] = ref_by_date(src, issue)     # فقط إذا كان الاستناد مستعملاً
    return a, female


# ---------- أمر لأكثر من موظف (الانفكاك والمباشرة، طلب المستخدم 2026-11-28) ----------
def group_ok(cl, ans=None):
    """المقطع يقبل موظفين آخرين بنفس الأمر (group في spec، والمتغيّر قد يمنعه: الإجازة المرضية بمدتها، مباشرة مدير مدرسة)."""
    c = cl[0]
    return bool(c.get("group")) and all(x.get("group") for x in cl) and variant(c, ans).get("group", True)


def others_of(ans):
    """الموظفون الآخرون بالأمر: [{"person": صف القاعدة بجنسه، "job_desc": الوصف، "staff": الملاك}…]."""
    return [o for o in (ans or {}).get("others") or [] if isinstance(o, dict) and (o.get("person") or {}).get("name")]


def group_text(t, n, female):
    """نص الفرد ← نص الجماعة (n = العدد كله): «انفك الموما اليه» ← «انفك الموما اليهما/اليهم/اليهن»،
    «باشر» ← «باشرا/باشرتا/باشروا/باشرن» (كنموذج «حملة العودة»: «انفك الموما اليهما اعلاه … باشرا»).
    مقطع اختياري بضمير الفرد («علماً ان دوامه بنصاب كامل…») يسقط. female = كلهم إناث."""
    dual = n == 2
    t = re.sub(r"<<[^<>]*\[ه/ها\][^<>]*>>", "", t)
    t = t.replace("الموما [اليه/اليها]", "الموما " + ("اليهما" if dual else "اليهن" if female else "اليهم"))
    t = t.replace("باشر[/ت]", "باشر" + (("تا" if female else "ا") if dual else ("ن" if female else "وا")))
    return t


def _desc_one(o):
    """وصف موظف آخر محسوماً بجنسه (وملاك محو الأمية يُذكر كالفرد)."""
    p = o["person"]
    job = (o.get("job_desc") or p.get("job_desc") or "").strip()
    if (o.get("staff") or p.get("staff")) == "literacy":
        job = staff_desc(job, "literacy")
    return g(job, p.get("gender") == "f")


def _named_one(o):
    """«السيدة (س) معلمة على ملاك قسم محو الامية في مركز (X)» لموظف آخر (محسوم بجنسه)."""
    p = o["person"]
    return g(f"[السيد/السيدة] ({p['name']}) {_desc_one(o)}".strip(), p.get("gender") == "f")


_ROLES = {"موظف", "معلم", "مدرس", "معاون", "مرشد"}
_GENDERED = {"مكلف", "منسب", "ومكلف", "ومنسب"}


def shared_desc(descs, fems):
    """كلهم بنفس الوصف («موظف في قسمنا» / «موظفة في قسمنا») ← الجمع مرة واحدة كالنماذج: «الموظفين في قسمنا»
    («الموظفات» إذا كلهن إناث). وصف فيه صفة بجنس صاحبها («مكلفة في …») أو مختلف ← None (كل واحد بوصفه)."""
    heads, rests = set(), set()
    for d in descs:
        ws = (d or "").split()
        if not ws:
            return None
        h = norm(ws[0]); h = h[2:] if h.startswith("ال") else h
        heads.add(h[:-1] if h.endswith("ه") else h)
        rests.add(norm(" ".join(ws[1:])))
        if any((lambda n: n[:-1] if n.endswith("ه") else n)(norm(w).strip("()[]")) in _GENDERED for w in ws[1:]):
            return None
    if len(heads) != 1 or len(rests) != 1 or next(iter(heads)) not in _ROLES:
        return None
    return " ".join(["ال" + next(iter(heads)) + ("ات" if all(fems) else "ين")] + descs[0].split()[1:])


def default_basis_by(cid):
    """استناد المقطع الافتراضي من basis_choice (لسجلات الأرشيف قبل سؤال «على ماذا يستند الأمر؟»)، وإلا None."""
    c = SPEC["clauses"].get(cid) or {}
    if not c.get("basis_by"):
        return None
    return next((b for b in c.get("basis", []) if b in SPEC["basis_choice"]), "supervisor_note")


def drop_place(desc, place):
    """الوصف بلا مكانه حين يُذكر المكان بعده بالنص («تغيير جهة تكليف … من {from_place}»، طلب المستخدم 2026-11-28):
    «موظف خدمة … / قسم محو الامية / شعبة محو الامية في قضاء الكوفة» ← «موظف خدمة … / قسم محو الامية»،
    «معلم على ملاك مدرسة (أ) ومكلف في مدرسة (ب)» ← «معلم على ملاك مدرسة (أ)». لم يوجد أو لم يبق شيء ← كما هو."""
    name = place.get("name") if isinstance(place, dict) else str(place or "")
    if not name or not desc:
        return desc
    kind = place.get("kind") if isinstance(place, dict) else ""
    nm = r"\s*".join(map(re.escape, name.split()))
    kinds = "مدرس[ةه]|مركز" + ("|" + re.escape(kind) if kind else "")
    role = r"(?:\[(?:و?مكلف|و?منسب)[^\]]*\]|و?(?:ال)?(?:مكلف|منسب)[ةه]?)"
    pat = (r"\s*(?:[/،]\s*)?(?:" + role + r"\s+)?(?:في\s+)?(?:(?:" + kinds + r")\s*)?\(?\s*" + nm + r"\s*\)?")
    m = next((m for m in re.finditer(pat, desc) if not desc[:m.start()].rstrip().endswith("ملاك")), None)
    if not m:                                  # «على ملاك مدرسة (X)» مكان ملاكه لا مكان تكليفه: لا يُحذف
        return desc
    out = desc[:m.start()] + desc[m.end():]
    out = re.sub(r"(?:\s+(?:في|و|" + role + r"))+\s*$", "", out).strip(" /،")
    return out if out and out != desc.strip() else desc


_PLACE_RE = re.compile(r"(?:مدرسة|مدرسه|مركز)\s*\([^)]*\)")
_ROLE_TAIL = {"في", "مكلف", "مكلفة", "مكلفه", "منسب", "منسبة", "منسبه", "بعقد", "عقد", "و"}
STAFF_PHRASE = {"literacy": "على ملاك قسم محو الامية",
                "general": "على ملاك المديرية العامة للتربية في النجف الاشرف",
                "contract": "بصفة (عقد)"}


# جهة الملاك بعد «الموظفة بعنوان (معلم ثاني)» في كتاب عدم التعارض (كليشة المستخدم 2026-11-24)
STAFF_TITLE = {"literacy": "على ملاك الجهاز التنفيذي",
               "general": "على ملاك المديرية العامة للتربية في النجف الاشرف",
               "contract": "بصفة (عقد)"}


def staff_desc(job, staff):
    """الوصف مع جهة الملاك (التأييد يخرج لجهات خارج القسم فيُذكر الملاك صراحة):
    «معلمة مكلفة في مدرسة (X)» + general ← «معلمة على ملاك المديرية العامة للتربية في النجف الاشرف [ومكلف/ومكلفة] في مدرسة (X)»؛
    literacy ← «معلمة على ملاك قسم محو الامية في مركز (X)»؛ contract ← «معلمة بصفة (عقد) [ومكلف/ومكلفة] في مدرسة (X)».
    المدير: «مديرة مدرسة (X) على ملاك …». وصف فيه «ملاك» مكتوب صراحة، أو بلا جهة ملاك، يبقى كما هو."""
    from core.parsers import norm
    job = (job or "").strip()
    if staff not in STAFF_PHRASE or not job or "ملاك" in norm(job) or "صفه (عقد)" in norm(job):
        return job
    ph = STAFF_PHRASE[staff]
    found = list(_PLACE_RE.finditer(job)) or list(re.finditer(r"(?:مدرسة|مدرسه|مركز)\s+.+$", job))   # «في مدرسة X» بلا أقواس
    if not found:
        return f"{job} {ph}"
    m = found[-1]
    words = job[:m.start()].split()
    while words and words[-1] in _ROLE_TAIL: words.pop()
    rest = job[m.end():].strip()            # مثل «اختصاص (…)»
    if not words:
        return f"{job} {ph}"
    role = " ".join(words)
    if norm(words[-1].strip("[]").split("/")[0]) in ("مدير", "مديره", "معاون", "معاونه"):   # «[مدير/مديرة]» بصيغة القالب أيضاً
        out = f"{role} {m[0]} {ph}"
    elif staff == "literacy":
        out = f"{role} {ph} في {m[0]}"
    else:
        out = f"{role} {ph} [ومكلف/ومكلفة] في {m[0]}"
    return f"{out} {rest}".strip()


# التقاعد (نماذج samples/احالة الى التقاعد): «مديرة مدرسة (X) بعنوان (معلم ثاني) على ملاك مديريتنا / قسم محو الامية في الدرجة (الخامسة) المرحلة (الثالثة)»
STAFF_RET = {"general": "على ملاك مديريتنا / قسم محو الامية",
             "literacy": "على ملاك الجهاز التنفيذي لمحو الامية",
             "contract": "بصفة (عقد)"}


def ret_desc(job, staff, job_title=None, grade=None, stage=None):
    """وصف معاملة التقاعد: الوصف + بعنوان (…) + جهة الملاك (إلا إذا ذُكر «ملاك» بالوصف) + الدرجة والمرحلة."""
    from core.parsers import norm
    out = (job or "").strip()
    if job_title: out += f" بعنوان ({job_title})"
    if staff in STAFF_RET and "ملاك" not in norm(job or ""): out += " " + STAFF_RET[staff]
    if grade: out += f" في الدرجة ({grade})"
    if stage: out += f" المرحلة ({stage})"
    return out.strip()


# المدرسة الأصلية للمكلف من المديرية (السامبلز: «معلمة على ملاك مدرسة (الاندلس الابتدائية) ومكلفة في مدرسة (هاجر للتعليم المسرع)»)
_HOME_RE = re.compile(r"\s*(?:على|ضمن|من)\s+ملاك\s+(?:مدرسة|مدرسه)\s*\(([^)]*)\)")


def split_home(job):
    """«معلمة على ملاك مدرسة (X) ومكلفة في مدرسة (Y)» ← («معلمة مكلفة في مدرسة (Y)»، «X»). بلا مدرسة أصلية ← (الوصف، "")."""
    job = job or ""
    m = _HOME_RE.search(job)
    if not m: return job, ""
    rest = job[:m.start()] + " " + job[m.end():]
    rest = rest.replace("[ومكلف/ومكلفة]", "[مكلف/مكلفة]")
    rest = re.sub(r"(?<!\S)و(مكلف(?:ة|ه)?)(?!\S)", lambda m: m[1], rest)
    return " ".join(rest.split()), m[1].strip()


def set_home(job, home):
    """يضع المدرسة الأصلية في الوصف (أو يستبدلها): «[معلم/معلمة] [مكلف/مكلفة] في مدرسة (Y)» + X ←
    «[معلم/معلمة] على ملاك مدرسة (X) [ومكلف/ومكلفة] في مدرسة (Y)». بلا X ← الوصف بلا مدرسة أصلية."""
    base, _ = split_home(job)
    home = re.sub(r"^(?:مدرسة|مدرسه)\s+", "", (home or "").strip()).strip("() ")
    if not home: return base
    seg = f"على ملاك مدرسة ({home})"
    found = list(_PLACE_RE.finditer(base)) or list(re.finditer(r"(?:مدرسة|مدرسه|مركز)\s+.+$", base))
    if not found: return f"{base} {seg}".strip()
    m = found[-1]
    words = base[:m.start()].split()
    while words and (words[-1] in _ROLE_TAIL or words[-1] in ("[مكلف/مكلفة]", "[منسب/منسبة]")): words.pop()
    role = " ".join(words) or "[معلم/معلمة]"
    return f"{role} {seg} [ومكلف/ومكلفة] في {m[0]} {base[m.end():].strip()}".strip()


def is_teaching(job, position=""):
    """كادر تعليمي (معلم/مدرس) لا إداري (مدير/معاون): هو من يُذكر معه ملاك مدرسته الأصلية."""
    from core.parsers import norm
    n = norm(job or "")
    return position not in ("مدير", "معاون") and not n.startswith(("مدير", "معاون")) and ("معلم" in n or "مدرس" in n)


def perm_desc(job, staff):
    """وصف تأييد الكفالة (كليشة المستخدم): «معلمة مكلفة في مدرسة (X)» ←
    «المعلمة على الملاك الدائم في المديرية العامة لتربية محافظة النجف الاشرف (مدرسة X)»؛
    ملاك محو الامية: «المعلمة على ملاك الجهاز التنفيذي لمحو الامية (مركز X)»؛ العقد: «المعلمة بصفة (عقد) في (مدرسة X)»؛ المدير: «مديرة (مدرسة X) على الملاك الدائم …».
    وصف فيه «ملاك» صراحة يبقى كما هو."""
    from core.parsers import norm
    job = (job or "").strip()
    if not job or "ملاك" in norm(job) or "صفه (عقد)" in norm(job):
        return job
    ph = {"contract": "بصفة (عقد)", "literacy": "على ملاك الجهاز التنفيذي لمحو الامية"}.get(
        staff, "على الملاك الدائم في المديرية العامة لتربية محافظة النجف الاشرف")   # literacy: طلب المستخدم 2026-11-24
    found = list(_PLACE_RE.finditer(job)) or list(re.finditer(r"(?:مدرسة|مدرسه|مركز)\s+.+$", job))
    m = found[-1] if found else None
    words = (job[:m.start()] if m else job).split()
    while m and words and words[-1] in _ROLE_TAIL: words.pop()
    rest = job[m.end():].strip() if m else ""
    if not words:
        return f"{job} {ph}"
    place = ""
    if m:
        kind, name = m[0].split(None, 1) if " " in m[0] else (m[0], "")
        place = f"({kind} {name.strip().strip('()').strip()})"
    if norm(words[-1].strip("[]").split("/")[0]) in ("مدير", "مديره", "معاون", "معاونه"):   # «[مدير/مديرة]» بصيغة القالب أيضاً
        out = f"{' '.join(words)} {place} {ph}"
    else:
        words[0] = words[0] if words[0].startswith("ال") else "ال" + words[0]
        out = f"{' '.join(words)} {ph}" + (f" في {place}" if place and staff == "contract" else f" {place}")
    return re.sub(r"\s+", " ", f"{out} {rest}").strip()


def guaranteed_text(v):
    """المكفول كما في النماذج: «السيد علي جاسم» ← «السيد (علي جاسم)»؛ الاسم وحده ← «(علي جاسم)»."""
    v = re.sub(r"\s+", " ", str(v).replace("(", " ").replace(")", " ")).strip()
    m = re.match(r"^((?:ال)?(?:سيد|سيدة|سيده|طالب|طالبة|طالبه|موقوف|موقوفة|موقوفه|مواطن|مواطنة|موظف|موظفة))\s+(.+)$", v)
    return f"{m[1]} ({m[2]})" if m else f"({v})"


def leave_days_text(n):
    """مدة الإجازة كما في النماذج: (يوم واحد) (يومين) (5 ايام) (14 يوم)."""
    return "(" + ({1: "يوم واحد", 2: "يومين"}.get(n) or (f"{n} ايام" if n <= 10 else f"{n} يوم")) + ")"


def _admins(places):
    """سطر الإدارة باسم المكان صراحة (طلب المستخدم 2026-11-26، كنماذج «إدارة مدرسة (الانجم الزاهرة…)»):
    «إدارة مدرسة (X) للعلم مع التقدير.»، ومكانان «إدارة مركز (X)/ مدرسة (Y) …» (كنموذج الحيرة/ضياء العلم).
    المكان السابق ثم الجديد، ومكان باسم نوعه يُذكر أيضاً (طلب المستخدم 2026-11-28: «إدارة شعبة محو الامية في قضاء الكوفة/ مدرسة (الرحيق…)»)،
    إلا القسم نفسه (له سطره). None إذا لا مكان (موظف في القسم): لا نسخة لإدارة."""
    seen = admin_places(places)
    if not seen: return None
    return "إدارة " + "/ ".join(seen) + " للعلم مع التقدير."


RELEASE_ADMIN = "إدارة {} لأجراء اللازم مع التقدير."   # أمر يُنفذ بالانفكاك والمباشرة: سطر لكل مكان (طلب المستخدم 2026-11-28، صيغة النماذج)


def admin_places(places):
    """«مدرسة (X)» / «شعبة …» لكل مكان يُرسل له سطر الإدارة، بالترتيب وبلا تكرار."""
    seen = []
    for p in places:
        if not isinstance(p, dict) or not p.get("name"):
            continue
        if p.get("kind") in ("مدرسة", "مركز"):
            t = f"{p['kind']} ({p['name']})"
        elif place_text(p) == p["name"] and not norm(p["name"]).startswith(("قسم محو", "محو الاميه")):
            t = p["name"]                       # شعبة/قسم/ديوان … (kind_by_name / _NAMED_KIND)
        else:
            continue
        if t not in seen: seen.append(t)
    return seen


def default_signer(ids, ans):
    """الموقّع الافتراضي. signer_by_days: صلاحية مدير القسم حتى max يوماً، وما فوقها للمدير العام."""
    c = SPEC["clauses"][ids[0]]
    if variant(c, ans).get("signer"): return variant(c, ans)["signer"]
    r = c.get("signer_by_days")
    if r and ans.get(r["field"]):
        return r["upto"] if int(ans[r["field"]]) <= r["max"] else r["above"]
    return c["signer"]


def build_order(ids, ans, *, basis=None, signer=None, exec_=None, issue_date=None, draft=None):
    """draft: مسودة من إجابات ناقصة (انظر fill) — للعرض الحي فقط، لا للحفظ."""
    issue = issue_date or date.today()
    cl = _clauses(ids)
    follow = cl[0]["kind"] in ("followup", "letter")      # ديباجة ثابتة بدل الاستناد
    bs = [] if follow else resolve_basis(ids, basis, ans)
    pc = str(ans.get("prev_content") or "").strip()
    if follow and preamble_of(cl[0], ans) == SPEC["followup_preamble"] and len(pc.split()) > 1 and not pc.startswith("("):
        ans = {**ans, "prev_content": f"({pc})", "prev_for": True}    # «المتضمن (ترشيح دورات الدفاع المدني) للسيد (…)» كالنماذج؛
                                                                       # كلمة واحدة تبقى إضافة: «المتضمن تكليف السيد (…)»
    if isinstance(ans.get("from_place"), dict) and any("{from_place}" in t and DESC_KEYS & (lambda r, o: r | o)(*keys_of(t))
                                                       for c in cl for t in text_of(c, ans)):
        job = ans.get("job_desc") or ans["person"].get("job_desc") or ""
        short = drop_place(job, ans["from_place"])     # «… شعبة X من شعبة X»: المكان مرة واحدة بعد «من» (كالنماذج)،
        if short != job:                                 # والوصف بلا مكانه في الاستناد أيضاً («الطلب المقدم من قبل…»)
            ans = {**ans, "job_desc": short}
    a, female = _prep(ids, ans, bs, issue)
    others = others_of(ans) if group_ok(cl, ans) else []
    if others:                                   # «السيد (أ) … والسيدة (ب) …» بالديباجة، والفعل بالمثنى/الجمع
        fems = [female] + [o["person"].get("gender") == "f" for o in others]
        common = shared_desc([g(a["job_desc"], female)] + [_desc_one(o) for o in others], fems)
        if common:                               # «للسيد (أ) والسيدة (ب) الموظفين في قسمنا» (الوصف المشترك مرة واحدة)
            names = [g(f"[السيد/السيدة] ({n})", f) for n, f in zip([a["person"]] + [o["person"]["name"] for o in others], fems)]
            a["who_named"] = a["who"] = " و".join(names) + " " + common
            a["who_for"] = g("[للسيد/للسيدة] ", female) + names[0].split(" ", 1)[1] + "".join(" و" + n for n in names[1:]) + " " + common
        else:
            rest = [_named_one(o) for o in others]
            named, for_ = g(a["who_named"], female), g(a["who_for"], female)
            a["who_named"] = a["who"] = " و".join([named] + rest)
            a["who_for"] = for_ + "".join(" و" + r for r in rest)
        a["who_prev"] = a["who_for"] if a.get("prev_for") else a["who_named"]
        female = female and all(o["person"].get("gender") == "f" for o in others)
    tx = (lambda t: group_text(t, len(others) + 1, female)) if others else (lambda t: t)

    if follow:
        preamble = fill(preamble_of(cl[0], ans), g_all(a, female), draft)
    else:
        parts = [fill(SPEC["basis"][b], g_all(a, female), draft) for b in bs]
        preamble = " و".join(parts) + " تقرر: -"
    last = len(cl) - 1      # «note» عبارة ختامية تُضاف على آخر فقرة فقط
    paras = [fill(g(tx(t), female), g_all(a if i == last else {k: v for k, v in a.items() if k != "note"}, female), draft)
             for i, c in enumerate(cl) for t in text_of(c, ans)]
    paras = [re.sub(r"\s+\.", ".", re.sub(r"\s+", " ", p)).strip() for p in paras]
    paras = [p for p in paras if p]                       # فقرة اختيارية كلها (مثل «الراتب الاسمي») سقطت
    preamble = re.sub(r"\s+", " ", g(preamble, female)).strip()

    ex = exec_ or max((c["exec"] for c in cl), key=SPEC["exec_rank"].index)
    sg = SPEC["signers"][signer or default_signer(ids, ans)]
    name = sg["name"]
    if name == "DG_BY_DATE": name = ref_by_date("directors_general", issue)
    elif name == "DEPT_BY_DATE": name = ref_by_date("dept_heads", issue)

    vr = variant(cl[0], ans)
    keys = list(vr.get("copies_extra", []))
    for c in cl:
        for k in (vr.get("copies") if c is cl[0] and vr.get("copies") else c["copies"]):
            if k not in keys: keys.append(k)
    places = [ans[k] for k in ("from_place", "to_place", "keep_place", "work_place", "note_place") if ans.get(k)]   # السابق ثم الجديد
    if others and not ans.get("from_place"):     # بلا مكان مشترك: إدارة مكان كل واحد منهم
        places = [x.get("place") for x in [ans["person"]] + [o["person"] for o in others]] + places
    copies = []
    for k in sorted(keys, key=SPEC["copies_order"].index):
        v = SPEC["copies"][k]
        if v == "AUTO_ADMINS" and ex == "from_release" and not (vr.get("admins_start") or vr.get("admins_tail")):
            copies += [RELEASE_ADMIN.format(t) for t in admin_places(places)]   # كل إدارة تنفّذ انفكاكه أو مباشرته
            continue
        if v == "AUTO_ADMINS":
            v = _admins(places)
            if v and vr.get("admins_start"): v = v.replace("للعلم مع التقدير.", "اعلامنا بالمباشرة ... مع التقدير.")
            if v and vr.get("admins_tail"): v = v.replace("للعلم مع التقدير.", vr["admins_tail"])   # التقاعد: «لأجراء اللازم واعلامنا بالانفكاك…»
        elif v == "AUTO_STAFF":                  # الجماعي: سطر لكل جهة ملاك بينهم (العقود، الموارد البشرية)
            sc = {**SPEC["staff_copies"], **vr.get("staff_copies", {})}
            for s in dict.fromkeys([ans.get("staff") or "literacy"] + [o.get("staff") or o["person"].get("staff") or "literacy" for o in others]):
                if sc.get(s) and sc[s] not in copies: copies.append(sc[s])
            continue
        if v: copies.append(v)
    heading = re.sub(r"\s+", " ", fill(g(heading_of(cl[0], ans), female), g_all(a, female), draft)).strip()
    return dict(heading=heading, subject=" و".join(g(fill((vr.get("subject") if c is cl[0] else None) or c.get("subject", c["title"]), a, draft), female) for c in cl), preamble=preamble, paras=paras,
                exec=SPEC["exec"][ex], signer_title=sg["title"], signer_name=name or "",
                sign_month=str(issue.month), sign_year=str(issue.year), copies=copies)


def g_all(a, female):
    """تطبيق [م/ث] على قيم الإجابات النصية (مثل who) قبل الحشو."""
    return {k: (g(v, female) if isinstance(v, str) else v) for k, v in a.items()}


# ---------- القالب العام (يُبنى مرة واحدة من template_leave.docx) ----------
def build_template(src=LEAVE_TEMPLATE, out=ORDERS_TEMPLATE):
    from docx.text.paragraph import Paragraph
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    d = docx.Document(str(src))
    P = d.paragraphs
    P[0].runs[0].text = "{{ heading }}"          # «أمر إداري» أو «إلى/ الجهة» (التأييد)
    for r in P[0].runs[1:]: r._r.getparent().remove(r._r)
    P[1].runs[0].text = "م / {{ subject }}"
    for r in P[1].runs[1:]: r._r.getparent().remove(r._r)
    pre = P[3]; pre.runs[0].text = "{{ preamble }}"

    def clone_after(par, text, align=None):
        el = copy.deepcopy(par._p); par._p.addnext(el)
        np_ = Paragraph(el, par._parent); np_.runs[0].text = text
        if align is not None: np_.alignment = align
        return np_
    # حلقة الفقرات: وسم بداية، فقرة، وسم نهاية
    start = clone_after(pre, "{%p for p in paras %}")
    item = clone_after(start, "{{ p }}")
    end = clone_after(item, "{%p endfor %}")
    clone_after(end, "{{ exec }}", WD_ALIGN_PARAGRAPH.CENTER)
    # الموقّع
    P[10].runs[0].text = "{{ signer_name }}"
    P[11].runs[0].text = "{{ signer_title }}"
    d.save(str(out)); return out


def blank_lines_for(ctx):
    """كم سطر فارغ يبقى (قبل التوقيع، قبل «نسخة منه») حتى يملأ الأمر الصفحة باتزان بدون ما ينزل لصفحة ثانية.
    معايَر بالوورد على قالب الأوامر (A4، هامش علوي 6 سم): سطر الجسم ≈ 0.7 سم (~78 حرف)، سطر النسخ ≈ 0.5 سم (~140 حرف)،
    السطر الفارغ ≈ 1 سم؛ الفراغ تحت الأمر بـ 3+3 أسطر فارغة ≈ 12.4 − 0.7×أسطر الجسم − 0.5×أسطر النسخ."""
    import math
    body = [ctx["preamble"], *ctx["paras"], ctx["exec"]]
    lines = sum(math.ceil(len(t) / 78) for t in body if t)
    copy_lines = sum(math.ceil(len(t) / 140) for t in ctx["copies"])
    gap = 12.4 - 0.7 * lines - 0.5 * copy_lines           # الفراغ المتوقع تحت الأمر مع 3+3
    extra = max(0, int(gap - 0.6 - 2.5))                    # نترك ~2.5 سم تحت + هامش أمان 0.6
    before_sig = 3 + min(4, math.ceil(extra * 0.6))         # الأكثر قبل التوقيع (مساحة للتوقيع)، بحد الأصل 7
    before_copies = 3 + min(3, extra - (before_sig - 3))    # والباقي قبل «نسخة منه»، بحد الأصل 6
    return before_sig, before_copies


def one_copy(ids, ans):
    """كتاب يخرج لجهة خارج القسم يُطبع نسخة واحدة A4 (التأييد، الإحالة إلى اللجان الطبية) — من المقطع أو متغيّره."""
    c = SPEC["clauses"][ids[0]]
    vr = variant(c, ans)
    return bool(vr["one_copy"] if "one_copy" in vr else c.get("one_copy"))


def render(out_path, ids, ans, **kw):
    ctx = build_order(ids, ans, **kw)
    tpl = DocxTemplate(str(ORDERS_TEMPLATE))
    tpl.render(ctx); tpl.save(str(out_path))
    from core.docx_tools import compact_blank_lines
    compact_blank_lines(out_path, keeps=list(blank_lines_for(ctx)))   # صفحة وحدة ومتزنة
    # أوامر مدير القسم (إلا one_copy مثل التأييد: يخرج لجهة خارج القسم فيُطبع A4 كاملة): نسختان (صفحتان) تُطبعان على ورقة واحدة بخيار «2 pages per sheet»
    if SETTINGS.get("dept_two_copies", True) and not one_copy(ids, ans) and ctx["signer_title"] == SPEC["signers"]["dept"]["title"]:
        from core.docx_tools import duplicate_as_second_page
        duplicate_as_second_page(out_path)
        ctx["two_copies"] = True
    c = SPEC["clauses"][ids[0]]
    if c.get("attachments") or c.get("print_copies", 1) > 1:    # عدم تعارض: الكتاب 3 نسخ + الطلب والتعهد الخطي
        from core.attachments import add_attachments
        add_attachments(out_path, c, ans, kw.get("issue_date") or date.today())
    return ctx


if __name__ == "__main__":
    build_template(); print("template_orders.docx built")
