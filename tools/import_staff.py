# -*- coding: utf-8 -*-
"""تحديث data.json (الأشخاص والمدارس والمراكز) من ملف بيانات المحافظة (xlsx).

التشغيل:
    python tools/import_staff.py "النجف جميع البيانات.xlsx"            # معاينة فقط (لا يكتب)
    python tools/import_staff.py "النجف جميع البيانات.xlsx" --write    # يحدّث البيانات (مع نسخة احتياطية)

الدمج مع البيانات الحالية (core.people.merge_import): التصحيحات اليدوية (حقول manual، من الحوار أو صفحة
الموظفين) تبقى، والأشخاص والأماكن المضافون يدوياً يبقون، والمحذوفون من صفحة الموظفين لا يرجعون،
وأرقام الأماكن الموجودة لا تتغير (الجديد في آخر القائمة).

الملف المتوقع:
  ورقة «المراكز»  : عمود A = اسم المركز/المدرسة (مع البادئة «مركز»/«مدرسة»).
  ورقة «المجمّع»  : A المكان، C الاسم الرباعي، E الاختصاص، G تاريخ التعيين (← first_start: المباشرة لأول مرة)، H نوع الملاك، J المنصب/الحالة.

قواعد جهة الملاك (staff):
  «ملاك محو الأمية» ← literacy ؛ «تكليف» / «تنسيب» / «نقل داخلي» ← general ؛ المنصب «عقود» ← contract.
«تنسيب» يُكتب «مكلف» (لا يوجد تنسيب حالياً، طلب المستخدم 2026-11-26): كلاهما مكلف من المديرية العامة للتربية.
الجنس يُخمَّن من الاسم الأول (قوائم أدناه)، والأسماء غير المحسومة تبقى فارغة فيسأل عنها الحوار أول مرة.
الوصف الوظيفي يُكتب بصيغة [مذكر/مؤنث] حتى يُحسم بالجنس عند الاستعمال.
"""
import json, os, re, shutil, sys, tempfile, zipfile
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DATA_FILE = ROOT / "data.json"
BACKUPS = ROOT / "backups"

FEMALE = set("""
آمال ابتسام اثمار احلام اخلاص ارتقاء ازهار اسراء اسماء اسيل اشواق افراح الاء التفات الهام امال امل اميرة انتصار
انتضار انتظار انتهاء انعام انغام انوار ايلاف ايمان ايناس بنان بنين تماره جنان حكيمة حلا حنان حوراء ختام خديجه
خديجة خلود خوله خولة دعاء دلفاء رؤى رباب رجاء رحاب رسل رشا رغد رفل رقيه رقية رنا روئ رواء ريم ريهام زبنب زهراء
زهور زينب زينه زينة سارة ساره سجى سحر سلوى سليمه سليمة سنابل سندس شهد شيماء صابرين صبيحه صبيحة صفا ضحى عبير
عذراء علياء غدير غسق غفران غيداء فاتن فاطمة فاطمه فتن فريال كحلاء لارا لبنى لقاء لمى لمياء مروة مروه مروى مريم
منار منهال مها مي ميسون ميناء نبأ نجلاء ندى نرجس نضائر نهايه نهاية نهلة نهى نورس هبه هبة هدى هديل هند هيفاء وداد وديان
وفاء وفاق
""".split())
MALE = set("""
أحمد احمد أسامة اسامة أمير امير أمين امين إحسان احسان ارشد اركان انور باسم بهاء جبار جعفر جمال جواد حازم حسام حسن
حسنين حسين حمزة حمزه حيدر خالد خضير خلدون ذوالفقار رائد رسول رشيد رعد زيد سجاد سرمد سعد ستار سليم سيف صلاح ضرغام
ضمير طالب ظافر عامر عباس عبد عبدالله عقيل علاء علي عمر غيث فارس فاضل فراس فلاح فهد قاسم قيس كرار كريم ليث مؤيد
مازن ماهر مجيد محسن محمد محمود مختار مرتضى مسلم مصطفى منتظر منصور منير مهند ميثاق ميثم ميسر نائل نذير نسيم نصيف
هاشم هيثم وليد ياسر يحيى
""".split())
FEMALE_COMPOUND = {"نور الهدى"}

STAFF_MAP = {"ملاك محو الأمية": "literacy", "ملاك محو الامية": "literacy",
             "تكليف": "general", "تنسيب": "general", "نقل داخلي": "general"}

# ---------- قراءة xlsx بدون مكتبات ----------
_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
       "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def read_xlsx(path):
    """{اسم الورقة: [{عمود: قيمة}]}"""
    z = zipfile.ZipFile(path)
    ss = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", _NS):
            ss.append("".join(t.text or "" for t in si.iter("{%s}t" % _NS["m"])))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    out = {}
    for sh in wb.find("m:sheets", _NS):
        tgt = rels[sh.get("{%s}id" % _NS["r"])].lstrip("/")
        tgt = tgt if tgt.startswith("xl/") else "xl/" + tgt
        rows = []
        for row in ET.fromstring(z.read(tgt)).iter("{%s}row" % _NS["m"]):
            cells = {}
            for c in row.findall("m:c", _NS):
                col = re.match(r"[A-Z]+", c.get("r")).group()
                v, t = c.find("m:v", _NS), c.get("t")
                if t == "s" and v is not None: val = ss[int(v.text)]
                elif t == "inlineStr": val = "".join(x.text or "" for x in c.iter("{%s}t" % _NS["m"]))
                else: val = v.text if v is not None else None
                cells[col] = (val or "").strip()
            rows.append(cells)
        out[sh.get("name")] = rows
    return out


# ---------- التحويل ----------
def split_place(full):
    """«مدرسة X» ← ("X", "مدرسة")، «مركز X» ← ("X", "مركز")."""
    full = re.sub(r"\s+", " ", full or "").strip()
    for kind in ("مدرسة", "مركز"):
        if full.startswith(kind + " "):
            return full[len(kind) + 1:], kind
    return full, ""


_TAGS = {"تنسيب": None, "عقد": "contract", "كليه مفتوحه": None, "كلية مفتوحة": None}


def clean_name(raw):
    """يحذف الملاحظات الملصقة بالاسم («... تنسيب»، «... عقد») ويرجع (الاسم، جهة ملاك إن دلّت عليها الملاحظة)."""
    n = re.sub(r"\s+", " ", re.sub(r"[.،,]", " ", raw)).strip()
    tag = None
    for t, st in _TAGS.items():
        if n.endswith(" " + t):
            n, tag = n[: -len(t) - 1].strip(), st or tag
    return n, tag


def guess_gender(name):
    toks = name.split()
    if not toks: return ""
    if " ".join(toks[:2]) in FEMALE_COMPOUND: return "f"
    if toks[0] in FEMALE: return "f"
    if toks[0] in MALE: return "m"
    return ""


def job_desc(staff, malak, position, place, kind):
    where = f"{kind} ({place})".strip() if kind else f"({place})"
    if position == "مدير": return f"[مدير/مديرة] {where}"
    if position == "معاون": return f"[معاون/معاونة] {where}"
    if staff == "contract": return f"[معلم/معلمة] بعقد [مكلف/مكلفة] في {where}"
    if malak in ("تكليف", "تنسيب"): return f"[معلم/معلمة] [مكلف/مكلفة] في {where}"   # لا تنسيب حالياً: مكلف من المديرية
    return f"[معلم/معلمة] {where}"


def excel_date(v):
    """رقم تاريخ Excel («41593.0») ← «2013-11-15»؛ فارغ أو غير صالح ← ""."""
    from datetime import date, timedelta
    try:
        n = float(v)
    except (TypeError, ValueError):
        return ""
    if not 3000 < n < 80000: return ""
    return (date(1899, 12, 30) + timedelta(days=int(n))).isoformat()


def build(xlsx):
    d = read_xlsx(xlsx)
    schools, centers = [], []
    for r in d["المراكز"][1:]:
        name, kind = split_place(r.get("A"))
        if not name: continue
        (schools if kind == "مدرسة" else centers).append(name)

    # الأسماء فقط (تُستبعد الملاحظات مثل «لا يوجد فيض في المركز»)
    rows = [r for r in d["المجمّع"][1:] if r.get("C") and not r["C"].startswith("لا يوجد") and len(r["C"].split()) >= 2]
    by_name = {}
    for r in rows:
        nm, tag = clean_name(r["C"])
        r["_tag"] = tag
        # المكان الأساسي: السجل الذي ليس «إكمال نصاب» (من يكمل نصابه في مكان ثانٍ يظهر مرتين)
        if nm in by_name and r.get("J", "").startswith("إكمال نصاب"):
            continue
        by_name[nm] = r

    people, unknown_g, unknown_s = [], [], Counter()
    for nm, r in sorted(by_name.items()):
        malak, position = r.get("H", ""), r.get("J", "")
        staff = "contract" if (position == "عقود" or r.get("_tag") == "contract") else STAFF_MAP.get(malak, "")
        if not staff: unknown_s[malak or "(فارغ)"] += 1
        place, kind = split_place(r.get("A"))
        g = guess_gender(nm)
        if not g: unknown_g.append(nm)
        row = {"name": nm, "gender": g, "staff": staff,
               "job_desc": job_desc(staff, malak, position, place, kind),
               "place": {"name": place, "kind": kind}}
        if r.get("E"): row["specialty"] = r["E"]
        fs = excel_date(r.get("G"))
        if fs: row["first_start"] = fs          # تاريخ التعيين = المباشرة لأول مرة (التأييد)
        if position in ("مدير", "معاون"): row["position"] = position
        people.append(row)
    data = {"people": people, "schools": schools, "centers": centers, "other_places": [], "other_places_rows": []}
    return data, unknown_g, unknown_s


def save(data):
    """نسخة مؤرخة من data.json ثم كتابة ذرية."""
    BACKUPS.mkdir(exist_ok=True)
    if DATA_FILE.exists():
        shutil.copy2(DATA_FILE, BACKUPS / f"data_{datetime.now():%Y%m%d_%H%M%S_%f}.json")
    fd, tmp = tempfile.mkstemp(prefix=".data.json.", suffix=".tmp", dir=ROOT)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            json.dump(data, f, ensure_ascii=False, indent=2); f.write("\n"); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, DATA_FILE)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    data, unknown_g, unknown_s = build(sys.argv[1])
    from core.people import merge_import
    old = json.loads(DATA_FILE.read_text(encoding="utf-8")) if DATA_FILE.exists() else {}
    data, st = merge_import(data, old)
    ppl = data["people"]
    print(f"الدمج مع البيانات الحالية: {st['kept_fields']} حقلاً مصحّحاً يدوياً محفوظ لـ {st['kept_people']} شخصاً، "
          f"{st['renamed']} اسماً معدّلاً، {st['added_people']} شخصاً مضافاً يدوياً باقٍ، "
          f"{st['skipped_deleted']} محذوفاً لا يرجع، {st['merged_dups']} شخصاً مكرراً (اكمال نصاب) دُمج في سطر واحد.")
    print(f"الأشخاص: {len(ppl)} | المدارس: {len(data['schools'])} | المراكز: {len(data['centers'])}")
    print("الجنس:", dict(Counter(p["gender"] or "غير محسوم" for p in ppl)))
    print("جهة الملاك:", dict(Counter(p["staff"] or "غير محسوم" for p in ppl)))
    if unknown_s: print("نوع ملاك غير معروف:", dict(unknown_s))
    if unknown_g:
        print(f"\nأسماء جنسها غير محسوم ({len(unknown_g)}) — تُسأل في الحوار أول مرة:")
        for n in unknown_g: print("  -", n)
    if "--write" in sys.argv:
        save(data); print(f"\nتم التحديث: {DATA_FILE}")
    else:
        print("\n(معاينة فقط. أضف --write للكتابة)")


if __name__ == "__main__":
    main()
