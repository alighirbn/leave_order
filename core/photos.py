# -*- coding: utf-8 -*-
"""صور الأوليات (طلب المستخدم 2026-11-27): الكتاب الوارد يُصوَّر بكاميرا الموبايل (أو يُرفع من الحاسبة)، فيُحفظ في
أرشيف الأوليات (orders/awliyat/<الدفعة>/) ويُقرأ: Gemini (مفتاح gemini_key.txt، الأدق ويقرأ خط اليد) وإلا قارئ ويندوز
المدمج بلا إنترنت (المطبوع فقط). القراءة تُفحص بقواعد (تسلسل العدد، بُعد التاريخ، تاريخ الزاوية مقابل التوقيع)
لأن النموذج لا يؤشّر كل أخطائه، ثم تصير «اقتراحات» بصيغة يفهمها محلّل كل سؤال (suggestions)، فمنطق الحوار لا يتغير.
تجربة 2026-11-27 على 4 صور: Gemini خط اليد 6/8 (الخطآن يكشفهما validate)، وويندوز 0/8 والمطبوع جيد."""
import base64, json, re, subprocess, tempfile, threading, urllib.error, urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

from core.paths import OUTPUT, ROOT, SETTINGS_FILE
from core.parsers import FAR_YEARS

PHOTOS = OUTPUT / "awliyat"
KEY_FILE = ROOT / "gemini_key.txt"
OCR_PS = Path(__file__).with_name("ocr_windows.ps1")
ID_RE = re.compile(r"^\d{8}_\d{6}_\d{3}$")
MAX_IMAGES = 6
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
DEFAULT_MODELS = ["gemini-flash-lite-latest", "gemini-3.8-flash"]   # الأخف أولاً: 4–6 ث (الأقوى كان مزدحماً: 143 ث و503)
REF_KEYS = ("prev_ref", "letter_ref", "st_ref", "decision_ref")
ACCURACY_LOG = ROOT / "logs" / "photo_accuracy.csv"   # لكل حقل أُجيب من الصورة: قُبل أم صُحّح (tools/photo_accuracy.py يلخّصه)
WARN_FIELDS = {"prev_ref": ("prev_order", "prev_order.date", "prev_order.number", "letter_number", "letter_serial", "letter_date"),
               "letter_ref": ("letter_number", "letter_serial", "letter_date"),
               "rel_date": ("release.date",), "start_date": ("start.date",)}
NAME_KEYS = ("person", "name", "deputy")
LABELS = {"letter_number": "العدد", "letter_serial": "العدد", "letter_date": "تاريخ الكتاب", "subject": "الموضوع",
          "prev_order": "الأمر السابق", "prev_order.date": "تاريخ الأمر السابق", "prev_order.number": "رقم الأمر السابق",
          "people": "الأسماء", "release.date": "تاريخ الانفكاك", "start.date": "تاريخ المباشرة",
          "signature_date": "تاريخ التوقيع"}
_LOCK = threading.Lock()

PROMPT = """الصور التالية لكتاب رسمي عراقي واحد (أمر إداري أو كتاب) — قد تكون صفحاته أو أجزاء منه.
بعض الأجزاء مطبوعة وبعضها بخط اليد (خصوصاً تسلسل العدد والتاريخ في الزاوية العليا، والهوامش).
استخرج الحقول التالية واكتب الأرقام بالأرقام الغربية. أرجع JSON فقط:
{
 "letter_number": "العدد كاملاً كما في الزاوية مثل 19/1/1286",
 "letter_serial": "التسلسل المكتوب باليد فقط",
 "letter_date": "DD/MM/YYYY تاريخ الزاوية العليا",
 "signature_date": "DD/MM/YYYY التاريخ تحت التوقيع",
 "subject": "الموضوع بعد م/",
 "signer_title": "صفة الموقّع",
 "basis": "عبارة الاستناد «بناءً على …» كما هي (الطلب المقدم من قبل… / مذكرة المشرف المتابع / مذكرة مدير مدرسة أو مركز …) بلا الصلاحيات والأمر الإداري",
 "prev_order": {"number": "", "date": "DD/MM/YYYY", "content": "المضمون بين القوسين"},
 "people": [{"name": "", "description": "الوصف الوظيفي كما في الكتاب", "gender": "m أو f (من السيد/السيدة وصيغة الأفعال)"}],
 "release": {"date": "DD/MM/YYYY", "from": ""},
 "start": {"date": "DD/MM/YYYY", "place": ""},
 "handwritten_notes": "أي نص آخر بخط اليد غير التوقيع",
 "uncertain": ["الحقول التي لست متأكداً منها"]
}
اترك الحقل فارغاً "" إذا لم يوجد. لا تخمّن ما لا تراه."""


# ---------------- الإعدادات والتخزين ----------------
def settings():
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def gemini_key():
    try:
        return KEY_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def batch_dir(bid, root=None):
    if not ID_RE.match(str(bid or "")):
        raise ValueError("رقم دفعة غير صالح")
    return (root or PHOTOS) / bid


def new_batch(images, source="", root=None):
    """images: قائمة bytes (JPEG). يرجع رقم الدفعة."""
    images = [b for b in images if b][:MAX_IMAGES]
    if not images:
        raise ValueError("لا توجد صور")
    with _LOCK:
        now = datetime.now()
        bid = f"{now:%Y%m%d_%H%M%S}_{now.microsecond // 1000:03d}"
        d = batch_dir(bid, root)
        while d.exists():                                  # دفعتان بنفس الجزء من الثانية
            now += timedelta(milliseconds=1)
            bid = f"{now:%Y%m%d_%H%M%S}_{now.microsecond // 1000:03d}"
            d = batch_dir(bid, root)
        d.mkdir(parents=True)
    for i, b in enumerate(images, 1):
        (d / f"p{i}.jpg").write_bytes(b)
    _write(d / "meta.json", {"id": bid, "created": f"{now:%Y-%m-%d %H:%M}", "count": len(images),
                             "source": source, "orders": []})
    return bid


def image_path(bid, n, root=None):
    p = batch_dir(bid, root) / f"p{int(n)}.jpg"
    return p if p.is_file() else None


def images_of(bid, root=None):
    d = batch_dir(bid, root)
    return sorted(d.glob("p*.jpg"), key=lambda p: int(p.stem[1:]))


def link_order(bids, order_file, root=None):
    """يسجّل في كل دفعة اسم الأمر الذي صدر بناءً عليها (أرشيف الأوليات ← الأمر)."""
    for bid in bids or []:
        try:
            m = batch_dir(bid, root) / "meta.json"
            meta = json.loads(m.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        if order_file not in meta.setdefault("orders", []):
            meta["orders"].append(order_file)
            _write(m, meta)


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def list_batches(q="", frm="", to="", root=None, limit=300):
    """صفحة «الأوليات»: الدفعات الأحدث أولاً. q: كل الكلمات في نص القراءة أو أسماء الأوامر؛ frm/to: YYYY-MM-DD."""
    base = root or PHOTOS
    words = [w for w in re.split(r"\s+", digits(q).strip()) if w]
    items, total = [], 0
    for d in sorted(base.iterdir(), reverse=True) if base.exists() else []:
        if not (d.is_dir() and ID_RE.match(d.name)):
            continue
        day = f"{d.name[:4]}-{d.name[4:6]}-{d.name[6:8]}"
        if (frm and day < frm) or (to and day > to):
            continue
        meta, reading = _read_json(d / "meta.json"), _read_json(d / "reading.json")
        f = reading.get("fields") or {}
        rows = summary(reading) if reading else []
        hay = " ".join([*(r["value"] for r in rows), *(p.get("name", "") for p in f.get("people") or []),
                        f.get("letter_number", ""), *(meta.get("orders") or [])])
        hay_n = _loose(hay)
        if words and not all(_loose(w) in hay_n for w in words):
            continue
        total += 1
        if len(items) >= limit:
            continue
        items.append({
            "id": d.name, "when": f"{day} {d.name[9:11]}:{d.name[11:13]}",
            "count": len(images_of(d.name, root)), "source": meta.get("source", ""),
            "status": "done" if reading.get("source") else ("error" if reading else "unread"),
            "via": reading.get("source", ""), "error": reading.get("error", "") if not reading.get("source") else "",
            "title": " — ".join(x for x in (f.get("subject", ""), " في ".join(y for y in (f.get("letter_number") or f.get("letter_serial"), f.get("letter_date")) if y)) if x),
            "people": [p["name"] for p in f.get("people") or []],
            "rows": rows, "warnings": [w["text"] for w in reading.get("warnings") or []],
            "orders": list(meta.get("orders") or []),
        })
    return {"items": items, "total": total}


def _loose(s):
    """للبحث: بلا فرق ة/ه وأ/ا وى/ي، وبلا تشكيل."""
    s = digits(s)
    s = re.sub(r"[ً-ْـ]", "", s)
    return s.translate(str.maketrans("ةأإآى", "هاااي"))


def remove_batch(bid, root=None, backups=None):
    """حذف من صفحة الأوليات = نقل المجلد إلى backups/awliyat_<وقت>/ (يمكن استرجاعه يدوياً)."""
    import shutil
    from core.paths import BACKUPS
    src = batch_dir(bid, root)
    if not src.is_dir():
        raise FileNotFoundError(bid)
    dest = (backups or BACKUPS) / f"awliyat_{datetime.now():%Y%m%d_%H%M%S_%f}"
    dest.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dest / bid))
    return dest / bid


def load_reading(bid, root=None):
    return _read_json(batch_dir(bid, root) / "reading.json") or None


def _write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------------- القراءة ----------------
def read_batch(bid, root=None, today=None):
    """يقرأ الدفعة (Gemini ثم ويندوز) ويفحصها، ويحفظ reading.json. يرجع القراءة."""
    paths = images_of(bid, root)
    out = {"id": bid, "source": "", "fields": {}, "error": ""}
    key = gemini_key()
    if key:
        try:
            out["fields"], out["model"] = gemini_read(paths, key)
            out["source"] = "gemini"
        except Exception as e:                       # بلا إنترنت، أو مزدحم، أو المفتاح مرفوض
            out["error"] = f"Gemini: {e}"
    if not out["source"]:
        try:
            out["fields"] = extract_from_text(windows_lines(paths))
            out["source"] = "windows"
        except Exception as e:
            out["error"] = (out["error"] + " | " if out["error"] else "") + f"Windows: {e}"
    out["fields"] = clean_fields(out["fields"])
    out["warnings"] = validate(out["fields"], history(exclude=bid, root=root), today or date.today())
    _write(batch_dir(bid, root) / "reading.json", out)
    return out


def gemini_read(paths, key, models=None, timeout=60):
    parts = [{"text": PROMPT}]
    for p in paths:
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(p.read_bytes()).decode()}})
    body = json.dumps({"contents": [{"parts": parts}],
                       "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}).encode()
    last = None
    for model in models or settings().get("gemini_models") or DEFAULT_MODELS:
        req = urllib.request.Request(GEMINI_URL.format(model), data=body,
                                     headers={"x-goog-api-key": key, "Content-Type": "application/json"})
        try:
            d = json.load(urllib.request.urlopen(req, timeout=timeout))
            text = d["candidates"][0]["content"]["parts"][-1]["text"]
            return json.loads(text), model
        except urllib.error.HTTPError as e:
            last = f"{model} HTTP {e.code}"
        except Exception as e:
            last = f"{model} {type(e).__name__}"
    raise RuntimeError(last or "لا نموذج")


def windows_lines(paths):
    """قارئ ويندوز المدمج (بلا إنترنت). يرجع الأسطر بترتيب كلمات صحيح."""
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "ocr.json"
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(OCR_PS),
                            "-Out", str(out), *[str(Path(p).resolve()) for p in paths]],   # WinRT يحتاج مساراً كاملاً
                           capture_output=True, timeout=120,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0 or not out.exists():
            err = (r.stderr or b"").decode("utf-8", "replace").strip().splitlines()
            raise RuntimeError(err[0] if err else f"exit {r.returncode}")
        items = json.loads(out.read_text(encoding="utf-8-sig") or "[]")
    lines = []
    for it in items if isinstance(items, list) else [items]:
        for l in it.get("lines") or []:
            lines.append(" ".join(reversed(str(l).split())))     # ويندوز يرجع كلمات السطر العربي معكوسة
    return lines


# ---------------- استخراج الحقول من نص ويندوز ----------------
_D = r"\d{1,4}\s*/\s*\d{1,2}\s*/\s*\d{1,4}"
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def digits(s):
    """الأرقام الهندية ← العربية فقط، بلا مسّ الإملاء (norm يحوّل «ة» إلى «ه» فيغيّر الأسماء المعروضة)."""
    return str(s or "").translate(_DIGITS)


def fix_date(s):
    """«2026/11/12» (ترتيب العرض من اليمين) أو «12/11/2026» ← «12/11/2026». غير الصالح ← ""."""
    nums = re.findall(r"\d+", digits(s))
    if len(nums) != 3:
        return ""
    if len(nums[0]) == 4:
        nums.reverse()
    d, m, y = (int(x) for x in nums)
    if y < 100:
        y += 2000
    try:
        date(y, m, d)
    except ValueError:
        return ""
    return f"{d}/{m}/{y}"


def extract_from_text(lines):
    text = "\n".join(digits(l) for l in lines)
    f = {}
    m = re.search(r"(?:^|\n)\s*م\s*/\s*([^\n]+)", text)
    if m:
        f["subject"] = m.group(1).strip(" .:-")
    m = re.search(r"المرقم\s*\(?\s*([\d/]+)\s*(?:في|فى)\s*(" + _D + ")", text)
    if m:
        f["prev_order"] = {"number": m.group(1).strip("/"), "date": fix_date(m.group(2))}
        c = re.search(r"المتضمن\s*\(([^)]+)\)", text[m.end():])
        if c:
            f["prev_order"]["content"] = c.group(1).strip()
    names = re.findall(r"(?:لل|ال)سيد[ةه]?\s*\(([^()\n]{5,40})\)", text)
    if names:
        f["people"] = [{"name": n.strip()} for n in dict.fromkeys(names)]
    for key, word in (("release", r"انفك"), ("start", r"باشر")):
        m = re.search(word + r"[^\n]*?(" + _D + ")", text)
        if m:
            f[key] = {"date": fix_date(m.group(1))}
    m = re.search(r"باشر[^\n]*?في\s+((?:مدرس[ةه]|مركز)\s*\([^)]+\))", text)
    if m:
        f.setdefault("start", {})["place"] = m.group(1)
    # ويندوز يعطي التاريخ بترتيب العرض، فاليوم والشهر ينقلبان إذا كلاهما ≤ 12: نختار الأقرب لتاريخ الأمر السابق واليوم
    # (لا نقارن الانفكاك بالمباشرة: كلاهما قد يكون مقلوباً)
    anchors = [a for a in (_as_date((f.get("prev_order") or {}).get("date", "")), date.today()) if a]
    for k in ("release", "start"):
        v = f.get(k) or {}
        d = _as_date(v.get("date", ""))
        if d and d.day <= 12 and d.day != d.month:
            try:
                swapped = date(d.year, d.day, d.month)
            except ValueError:
                continue
            if min(abs((swapped - a).days) for a in anchors) < min(abs((d - a).days) for a in anchors):
                v["date"] = f"{swapped.day}/{swapped.month}/{swapped.year}"
    for v in f.values():
        if isinstance(v, dict) and v.get("content"):
            v["content"] = " ".join(v["content"].split())
    return f


def clean_fields(f):
    """توحيد قراءة أي مصدر: التواريخ d/m/yyyy، والحقول الناقصة فارغة."""
    f = dict(f or {})
    for k in ("letter_date", "signature_date"):
        f[k] = fix_date(f.get(k, ""))
    for k in ("prev_order", "release", "start"):
        v = f.get(k) if isinstance(f.get(k), dict) else {}
        if v.get("date"):
            v["date"] = fix_date(v["date"])
        f[k] = v
    f["people"] = [p for p in (f.get("people") or []) if isinstance(p, dict) and (p.get("name") or "").strip()]
    for k in ("letter_number", "letter_serial", "subject", "signer_title", "handwritten_notes"):
        f[k] = str(f.get(k) or "").strip()
    if not f["letter_serial"] and f["letter_number"]:
        f["letter_serial"] = f["letter_number"].rstrip("/").split("/")[-1]
    f["uncertain"] = [str(u) for u in (f.get("uncertain") or [])]
    return f


# ---------------- الفحص بالقواعد ----------------
def _as_date(s):
    try:
        d, m, y = (int(x) for x in s.split("/"))
        return date(y, m, d)
    except (ValueError, AttributeError):
        return None


def prefix_of(number):
    parts = [p for p in re.split(r"\s*/\s*", digits(number)) if p]
    return "/".join(parts[:-1])


def history(exclude="", root=None, days=120):
    """[(البادئة, التسلسل, التاريخ)] من قراءات الدفعات السابقة (لفحص تسلسل العدد)."""
    out, base = [], root or PHOTOS
    cut = date.today() - timedelta(days=days)
    for r in sorted(base.glob("*/reading.json")) if base.exists() else []:
        if r.parent.name == exclude:
            continue
        try:
            f = json.loads(r.read_text(encoding="utf-8")).get("fields") or {}
        except (ValueError, OSError):
            continue
        d = _as_date(f.get("letter_date", ""))
        s = re.sub(r"\D", "", digits(f.get("letter_serial", "")))
        if s and (d is None or d >= cut):
            out.append((prefix_of(f.get("letter_number", "")), int(s), d))
    return out


def validate(f, hist, today):
    """تحذيرات بالعربي: [{field, text}]. النموذج لم يؤشّر خطأيه في التجربة (2020 بدل 2026، و130 بدل 1300)."""
    w = []
    add = lambda field, text: w.append({"field": field, "text": text})
    d = _as_date(f.get("letter_date", ""))
    if d:
        if abs(d.year - today.year) >= FAR_YEARS:
            add("letter_date", f"تاريخ الكتاب {f['letter_date']} بعيد عن اليوم.")
        elif d > today + timedelta(days=3):
            add("letter_date", f"تاريخ الكتاب {f['letter_date']} بعد اليوم.")
    sd = _as_date(f.get("signature_date", ""))
    if d and sd and d != sd:
        add("letter_date", f"تاريخ الزاوية ({f['letter_date']}) يختلف عن تاريخ التوقيع ({f['signature_date']}).")
    serial = re.sub(r"\D", "", digits(f.get("letter_serial", "")))
    if serial:
        pre = prefix_of(f.get("letter_number", ""))
        same = [s for p, s, _ in hist if p == pre]
        if same:
            last = max(same)
            if int(serial) < last - 300 or int(serial) > last + 1000:
                add("letter_number", f"العدد {serial} بعيد عن تسلسل الأعداد السابقة (آخرها {last}).")
    for u in f.get("uncertain") or []:
        add(u, f"غير متأكد من قراءة: {LABELS.get(u, u)}.")
    return w


# ---------------- الاقتراحات لكل سؤال ----------------
def ref_text(number, d, own_prefix=None):
    """«1286 في 12/11/2026» بصيغة يفهمها parse_ref. كتب القسم نفسه (19/1/…) تُذكر بالتسلسل فقط، كما في النماذج."""
    number = digits(number).strip(" /")
    if not number:
        return ""
    own = own_prefix if own_prefix is not None else settings().get("own_ref_prefix", "19/1")
    pre = prefix_of(number)
    if own and pre and re.sub(r"\s", "", pre) == re.sub(r"\s", "", digits(own)):
        number = number.rstrip("/").split("/")[-1].strip()
    return f"{number} في {d}" if d else number


def place_text(s):
    """«مدرسة (الرحيق للتعليم المسرع)» ← «الرحيق للتعليم المسرع» (اسم المكان كما يُحفظ). غير المدرسة/المركز ← ""."""
    s = digits(s or "")
    m = re.match(r"^\s*(?:مدرس[ةه]|مركز)\s*\(?([^()]+)\)?\s*$", s)
    return m.group(1).strip() if m else ""


_OTHER_PLACE = r"(?:ال)?(?:شعب[ةه]|قسم|مديري[ةه]|ديوان)"


def place_any(s, desc=""):
    """مكان الانفكاك/المباشرة بأي نوع: مدرسة/مركز بالاسم، أو «شعبة محو الامية في قضاء الكوفة» كما هي.
    المكان المبهم («الشعبة») يُؤخذ من الوصف الوظيفي («مكلف في شعبة … »). لا شيء ← ""."""
    p = place_text(s)
    if p:
        return p
    s = re.sub(r"\s+", " ", digits(s or "")).strip(" .،")
    if re.match(_OTHER_PLACE + r"\s", s) and len(s.split()) >= 2:
        return s
    ms = list(re.finditer(r"(?:(?<=\s)في|(?<=\s)من|/)\s*((?:مدرس[ةه]|مركز)\s*\([^()]+\)|(?:مدرس[ةه]|مركز)\s+[^،.()/]+|"
                          + _OTHER_PLACE + r"\s+[^،.()/]+)", digits(desc or "")))
    if ms:                                     # آخر مكان بالوصف (مكان التكليف، لا الملاك): «… / قسم محو الامية / شعبة X»
        return place_text(ms[-1][1]) or ms[-1][1].strip(" .،")
    return ""


_FEM = {"السيده", "الست", "معلمه", "موظفه", "مديره", "معاونه", "مدرسه", "مرشده", "المعلمه", "الموظفه", "المديره"}
_MASC = {"السيد", "الاستاذ", "معلم", "موظف", "مدير", "معاون", "مدرس", "مرشد", "المعلم", "الموظف", "المدير"}


_PLURAL = {"موظفين": "موظف", "موظفون": "موظف", "موظفات": "موظف", "معلمين": "معلم", "معلمون": "معلم", "معلمات": "معلم",
           "مدرسين": "مدرس", "مدرسات": "مدرس", "معاونين": "معاون", "معاونات": "معاون", "مرشدين": "مرشد", "مرشدات": "مرشد"}
_PLURAL_ADJ = {"مكلفين": "مكلف", "مكلفات": "مكلف", "منسبين": "منسب", "منسبات": "منسب"}


def singular_desc(desc, gender):
    """وصف مشترك بالجمع من كتاب جماعي («للسيد (أ) والسيدة (ب) الموظفين في قسمنا») ← وصف كل واحد بجنسه:
    «الموظفين في قسمنا» + f ← «موظفة في قسمنا»؛ «المعلمين المكلفين في مدرسة (X)» + m ← «معلم مكلف في مدرسة (X)». غير الجمع كما هو."""
    from core.parsers import norm
    words = (desc or "").split()
    if not words:
        return desc
    bare = lambda w: (lambda n: n[2:] if n.startswith("ال") else n)(norm(w))
    if bare(words[0]) not in _PLURAL:
        return desc
    fem = "ة" if gender == "f" else ""
    out = [_PLURAL[bare(words[0])] + fem]
    for w in words[1:]:
        out.append(_PLURAL_ADJ[bare(w)] + fem if bare(w) in _PLURAL_ADJ else w)
    return " ".join(out)


def gender_of(p):
    """'m' | 'f' | '': من جواب النموذج، وإلا من أول كلمة في الوصف (معلمة، موظف…)."""
    from core.parsers import norm
    g = str(p.get("gender") or "").strip().lower()
    if g in ("m", "f"):
        return g
    words = norm(p.get("description") or "").split()
    if words and words[0] in _FEM: return "f"
    if words and words[0] in _MASC: return "m"
    return ""


def same_kind(reading, ids):
    """الكتاب المصوَّر من نوع الأمر الذي يُكتب (نموذج له) أم كتاب يُستند إليه؟ (من موضوعه عبر الموجّه)"""
    subj = ((reading or {}).get("fields") or {}).get("subject", "")
    if not subj or not ids:
        return False
    from core.router import route
    r = route(subj)
    if r.status != "ok":
        return False
    kind, got = r.value
    if kind == "leave":
        return list(ids) == ["leave"]
    return bool(set(got or []) & set(ids))


def people_of(reading):
    """الأشخاص المقروؤون من الكتاب (بأسماء غير فارغة)."""
    return [p for p in ((reading or {}).get("fields") or {}).get("people") or [] if (p.get("name") or "").strip()]


def group_ids(ids):
    """الأمر يقبل أكثر من موظف (الانفكاك والمباشرة: group في spec)؟ — كتاب جماعي يملؤه كله."""
    try:
        import core.admin_orders as O
        return bool(ids) and "leave" not in ids and O.group_ok(O._clauses(list(ids)))
    except (KeyError, ValueError):
        return False


def answers(reading, ids=None, keys=(), own_prefix=None):
    """{حقل: نص} جواب تلقائي لكل سؤال من قراءة الكتاب، بصيغة يفهمها محلّل السؤال كأنه قيل.
    الكتاب من نوع الأمر نفسه (same_kind) ← قيمه كما هي (المستند إليه = أمره السابق، والتواريخ والأماكن)؛
    وإلا فهو الكتاب المستند إليه ← رقمه وتاريخه ومضمونه (موضوعه) والشخص فقط."""
    f = (reading or {}).get("fields") or {}
    if not f:
        return {}
    same, out = same_kind(reading, ids), {}
    po = f.get("prev_order") or {}
    if same:
        prev, content = ref_text(po.get("number"), po.get("date"), own_prefix), po.get("content", "")
        if prev: out["prev_ref"] = prev
    else:
        own = ref_text(f.get("letter_number") or f.get("letter_serial"), f.get("letter_date"), own_prefix)
        content = f.get("subject", "")
        if own:
            if "prev_ref" in keys or "letter_ref" not in keys: out["prev_ref"] = own
            else: out["letter_ref"] = own
    if content:
        out["prev_content"] = out["after"] = content.strip()
    people = [p for p in f.get("people") or [] if (p.get("name") or "").strip()]
    group = len(people) > 1 and group_ids(ids)
    if len(people) == 1 or group:            # كتاب جماعي: الأول صاحب الأمر والباقون «موظفون آخرون» (dialog._others)؛
        p = people[0]                        # لأمر فردي الاسم يُختار من الأزرار
        out["person"] = out["name"] = p["name"].strip()
        g = gender_of(p)
        if g: out["gender"] = "أنثى" if g == "f" else "ذكر"
        if (p.get("description") or "").strip(): out["job_desc"] = singular_desc(p["description"].strip(), g)
    if same:
        basis = re.sub(r"\s+", " ", f.get("basis") or "").strip()
        if basis:                              # «على ماذا يستند الأمر؟» (parse_basis_by يفهم العبارة)
            out["basis_by"] = basis
            mp = place_any(re.sub(r"^.*?مذكر[ةه]\s+(?:ال)?مدير[ةه]?\s+", "", basis)) if re.search(r"مذكر[ةه]\s+(?:ال)?مدير", basis) else ""
            if mp: out["note_place"] = mp
        desc = people[0].get("description", "") if len(people) == 1 or group else ""
        rel, st = f.get("release") or {}, f.get("start") or {}
        if rel.get("date"): out["rel_date"] = rel["date"]
        if st.get("date"): out["start_date"] = st["date"]
        frm = place_any(rel.get("from"), desc)
        if frm: out["from_place"] = frm
        to = place_any(st.get("place"))
        if to: out["to_place"] = out["work_place"] = to
    return out


def suggestions(key, reading, own_prefix=None):
    """[{label, value}] لسؤال الحقل key من قراءة الصورة. value نص يفهمه محلّل السؤال كأنه قيل."""
    if not reading or not key:
        return []
    f = reading.get("fields") or {}
    warned = {x.get("field") for x in reading.get("warnings") or []}
    mark = lambda fields: " ⚠" if warned & set(fields) else ""
    out = []
    def add(label, value):
        if value and value not in [o["value"] for o in out]:
            out.append({"label": "📷 " + label, "value": value})
    people = [p for p in f.get("people") or [] if (p.get("name") or "").strip()]
    po = f.get("prev_order") or {}
    if key == "type":                          # نوع الأمر: مثل الكتاب المصوَّر
        subj = (f.get("subject") or "").strip()
        if subj:
            from core.router import route
            if route(subj).status in ("ok", "confirm"):
                add(f"مثل الكتاب: {subj}", subj)
    elif key in REF_KEYS:
        own = ref_text(f.get("letter_number") or f.get("letter_serial"), f.get("letter_date"), own_prefix)
        add(f"الكتاب المصوَّر: {own}" + mark(("letter_number", "letter_serial", "letter_date")), own)
        prev = ref_text(po.get("number"), po.get("date"), own_prefix)
        add(f"المستند إليه: {prev}" + mark(("prev_order", "prev_order.date", "prev_order.number")), prev)
    elif key in NAME_KEYS:
        for p in people:
            add(p["name"].strip(), p["name"].strip())
    elif key == "gender":
        gs = {gender_of(p) for p in people} - {""}
        if len(gs) == 1:
            add("أنثى" if gs == {"f"} else "ذكر", "أنثى" if gs == {"f"} else "ذكر")
    elif key == "job_desc":
        for p in people:
            d = singular_desc((p.get("description") or "").strip(), gender_of(p))
            add(d, d)
    elif key == "basis_by":
        b = re.sub(r"\s+", " ", f.get("basis") or "").strip()
        add(b, b)
    elif key in ("prev_content", "after"):
        add(po.get("content", ""), po.get("content", ""))
        add(f.get("subject", ""), f.get("subject", ""))
    elif key == "rel_date":
        d = (f.get("release") or {}).get("date")
        add(f"تاريخ الانفكاك: {d}" + mark(("release.date",)), d)
    elif key == "start_date":
        d = (f.get("start") or {}).get("date")
        add(f"تاريخ المباشرة: {d}" + mark(("start.date",)), d)
    elif key in ("to_place", "work_place"):
        p = place_any((f.get("start") or {}).get("place"))
        add(p, p)
    elif key == "from_place":
        p = place_any((f.get("release") or {}).get("from"), people[0].get("description", "") if people else "")
        add(p, p)
    return out


def log_accuracy(reading, order_file, rows):
    """أسطر CSV (يُفتح بـ Excel): الوقت، الدفعة، المصدر/النموذج، الأمر، الحقل، قيمة الصورة، ⚠، النتيجة، القيمة النهائية."""
    import csv
    warned = {x.get("field") for x in (reading or {}).get("warnings") or []}
    try:
        ACCURACY_LOG.parent.mkdir(parents=True, exist_ok=True)
        new = not ACCURACY_LOG.exists()
        with open(ACCURACY_LOG, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["الوقت", "الدفعة", "القراءة", "الأمر", "الرمز", "الحقل", "قيمة الصورة", "تحذير", "النتيجة", "القيمة النهائية"])
            for r in rows:
                warn = "⚠" if warned & set(WARN_FIELDS.get(r["field"], ())) else ""
                w.writerow([f"{datetime.now():%Y-%m-%d %H:%M}", reading.get("id", ""),
                            " ".join(x for x in (reading.get("source"), reading.get("model")) if x), order_file,
                            r["field"], r["label"], r["photo"], warn, "قُبل" if r["ok"] else "صُحّح",
                            "" if r["ok"] else r["final"]])
    except OSError:
        pass          # السجل للقياس فقط: فشله لا يوقف الحفظ


def accuracy(path=None):
    """{الرمز: {"label", "n", "ok", "fixes": [(قيمة الصورة، النهائية)]}} من سجل الدقة."""
    import csv
    p = Path(path or ACCURACY_LOG)
    out = {}
    if not p.exists():
        return out
    with open(p, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            s = out.setdefault(row["الرمز"], {"label": row["الحقل"], "n": 0, "ok": 0, "fixes": []})
            s["n"] += 1
            if row["النتيجة"] == "قُبل": s["ok"] += 1
            else: s["fixes"].append((row["قيمة الصورة"], row["القيمة النهائية"]))
    return out


def summary(reading):
    """أسطر قصيرة لبطاقة الصورة في المحادثة."""
    f = reading.get("fields") or {}
    rows = []
    num = f.get("letter_number") or f.get("letter_serial")
    if num or f.get("letter_date"):
        rows.append(("العدد والتاريخ", " في ".join(x for x in (num, f.get("letter_date")) if x)))
    if f.get("subject"):
        rows.append(("الموضوع", f["subject"]))
    po = f.get("prev_order") or {}
    if po.get("number"):
        rows.append(("بناءً على", " في ".join(x for x in (po["number"], po.get("date")) if x)
                     + (f" ({po['content']})" if po.get("content") else "")))
    if f.get("people"):
        rows.append(("الأسماء", "، ".join(p["name"] for p in f["people"])))
    for k, lab in (("release", "الانفكاك"), ("start", "المباشرة")):
        v = f.get(k) or {}
        if v.get("date") or v.get("place"):
            rows.append((lab, " ".join(x for x in (v.get("date"), v.get("place") or v.get("from")) if x)))
    if f.get("handwritten_notes"):
        rows.append(("بخط اليد", f["handwritten_notes"]))
    return [{"label": a, "value": b} for a, b in rows]
