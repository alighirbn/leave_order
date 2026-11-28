# -*- coding: utf-8 -*-
"""صور الأوليات وربط الموبايل: استخراج الحقول من نص ويندوز، الفحص بالقواعد (الأخطاء التي فاتت Gemini بالتجربة)،
الاقتراحات بصيغة يفهمها محلّل كل سؤال، التخزين والربط بالأمر (مجلد مؤقت)، وحماية الخادم من بقية الشبكة."""
import json, sys, tempfile, threading, time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import photos as P
from core.parsers import parse_date, parse_ref

TODAY = date(2026, 11, 27)
problems, checks = [], 0


def check(name, got, want):
    global checks
    checks += 1
    if got != want:
        problems.append(f"{name}: got {got!r}, want {want!r}")


# ---------- التواريخ ----------
check("fix_date visual order", P.fix_date("٢٠٢٦/١١/١٢"), "12/11/2026")
check("fix_date normal", P.fix_date("01/11/2026"), "1/11/2026")
check("fix_date spaces", P.fix_date("12 / 11 / 2026"), "12/11/2026")
check("fix_date invalid", P.fix_date("31/2/2026"), "")
check("fix_date junk", P.fix_date("ه026/11/1 2"), "")

# ---------- نص ويندوز (أسطر الصورة الرابعة بعد تصحيح ترتيب الكلمات) ----------
LINES = [
    "المديرية العامة للتربية في محافظة", "م / انفكاك ومباشرة",
    "بناع على الامر الاداري المرقم (١٢٨٦ فى ٢٠٢٦/١١/١٢) المتضمن (تغير",
    "موظف) السيد (باسل نبيل عبد الزهرة) موظف خدمة مكلف في شعبة محو الاميه في قضاء",
    "انفكت الموما اليه أعلاه من الشعبة يوم الخميس الموافق ٢٠٢٦/١١/١٢.",
    "باشر في مدرسة (الرحيق للتعليم المسرع) يوم الخميس الموافق ١١/١٢/ ٢٠٢٦.",
]
f = P.clean_fields(P.extract_from_text(LINES))
check("win subject", f["subject"], "انفكاك ومباشرة")
check("win prev number", f["prev_order"].get("number"), "1286")
check("win prev date", f["prev_order"].get("date"), "12/11/2026")
check("win prev content across lines", f["prev_order"].get("content"), "تغير موظف")
check("win name keeps ة", [p["name"] for p in f["people"]], ["باسل نبيل عبد الزهرة"])
check("win release", f["release"].get("date"), "12/11/2026")
check("win start (day/month swapped back)", f["start"].get("date"), "12/11/2026")
check("win start place", f["start"].get("place"), "مدرسة (الرحيق للتعليم المسرع)")
check("win handwritten number empty", f["letter_number"], "")
two = P.extract_from_text(["للسيد (مهند حمد هادي)", "والسيدة (حوراء يوسف جميل/ الموظفين في قسمن :-", "• ف موما اليهما (ه026/11/1 2)"])
check("win names: unclosed paren not swallowed", [p["name"] for p in two.get("people", [])], ["مهند حمد هادي"])

# ---------- الفحص بالقواعد (خطآ Gemini في التجربة: 2020 بدل 2026، و130 بدل 1300) ----------
gem2 = P.clean_fields({"letter_number": "19/1/1286", "letter_date": "12/11/2020", "signature_date": "12/11/2026"})
w = P.validate(gem2, [], TODAY)
check("far year warned", any("بعيد عن اليوم" in x["text"] for x in w), True)
check("corner vs signature warned", any("التوقيع" in x["text"] for x in w), True)
gem4 = P.clean_fields({"letter_number": "19/1/130", "letter_date": "15/11/2026"})
hist = [("19/1", 1189, date(2026, 11, 1)), ("19/1", 1296, date(2026, 11, 15))]
w = P.validate(gem4, hist, TODAY)
check("serial out of sequence", [x["field"] for x in w], ["letter_number"])
ok = P.clean_fields({"letter_number": "19/1/1300", "letter_date": "15/11/2026", "signature_date": "15/11/2026"})
check("good reading no warnings", P.validate(ok, hist, TODAY), [])
check("other prefix not compared", P.validate(P.clean_fields({"letter_number": "ث/130", "letter_date": "15/11/2026"}), hist, TODAY), [])
check("future date", [x["field"] for x in P.validate(P.clean_fields({"letter_date": "20/12/2026"}), [], TODAY)], ["letter_date"])
check("uncertain from model", P.validate(P.clean_fields({"uncertain": ["prev_order.date"]}), [], TODAY)[0]["text"],
      "غير متأكد من قراءة: تاريخ الأمر السابق.")
check("serial from number", P.clean_fields({"letter_number": "19/1/1286"})["letter_serial"], "1286")

# ---------- صيغة رقم الكتاب ----------
check("own prefix → serial only", P.ref_text("19/1/1286", "12/11/2026", "19/1"), "1286 في 12/11/2026")
check("own prefix hindi digits", P.ref_text("١٩/١/١٢٨٦", "12/11/2026", "19/1"), "1286 في 12/11/2026")
check("external kept", P.ref_text("ث/11324", "1/10/2026", "19/1"), "ث/11324 في 1/10/2026")
check("plain number", P.ref_text("50041", "11/11/2026", "19/1"), "50041 في 11/11/2026")
check("no number", P.ref_text("", "11/11/2026", "19/1"), "")
check("place_text", P.place_text("مدرسة (الرحيق للتعليم المسرع)"), "الرحيق للتعليم المسرع")
check("place_text other", P.place_text("الشعبة"), "")

# ---------- الاقتراحات: القيمة يفهمها محلّل السؤال ----------
reading = {"fields": P.clean_fields({
    "letter_number": "19/1/1300", "letter_date": "15/11/2026", "subject": "انفكاك ومباشرة",
    "prev_order": {"number": "1286", "date": "12/11/2026", "content": "تغيير جهة تكليف موظف"},
    "people": [{"name": "باسل نبيل عبد الزهرة"}], "release": {"date": "12/11/2026", "from": "الشعبة"},
    "start": {"date": "12/11/2026", "place": "مدرسة (الرحيق للتعليم المسرع)"}}),
    "warnings": [{"field": "letter_number", "text": "…"}]}
refs = P.suggestions("prev_ref", reading, "19/1")
check("ref suggestions", [s["value"] for s in refs], ["1300 في 15/11/2026", "1286 في 12/11/2026"])
check("ref warned label", refs[0]["label"].endswith("⚠") and not refs[1]["label"].endswith("⚠"), True)
for s in refs:
    r = parse_ref(s["value"], TODAY)
    check(f"parse_ref {s['value']}", (r.status, r.value[0]), ("ok", s["value"].split(" في ")[0]))
for key in ("rel_date", "start_date"):
    s = P.suggestions(key, reading)
    check(f"{key} parses", parse_date(s[0]["value"], TODAY).status, "ok")
check("names", [s["value"] for s in P.suggestions("person", reading)], ["باسل نبيل عبد الزهرة"])
check("deputy names too", len(P.suggestions("deputy", reading)), 1)
check("prev_content", [s["value"] for s in P.suggestions("prev_content", reading)], ["تغيير جهة تكليف موظف", "انفكاك ومباشرة"])
check("to_place", [s["value"] for s in P.suggestions("to_place", reading)], ["الرحيق للتعليم المسرع"])
check("from_place not a school", P.suggestions("from_place", reading), [])
check("unrelated key", P.suggestions("days", reading), [])
check("no reading", P.suggestions("prev_ref", None), [])
check("labels start with camera", all(s["label"].startswith("📷") for s in refs), True)
check("summary rows", [r["label"] for r in P.summary(reading)],
      ["العدد والتاريخ", "الموضوع", "بناءً على", "الأسماء", "الانفكاك", "المباشرة"])

# ---------- التخزين والربط بالأمر (مجلد مؤقت) ----------
tmp = Path(tempfile.mkdtemp())
JPG = b"\xff\xd8\xff\xe0fake"
b1 = P.new_batch([JPG, JPG], root=tmp)
b2 = P.new_batch([JPG], root=tmp)
check("distinct ids", b1 != b2, True)
check("images saved", [p.name for p in P.images_of(b1, root=tmp)], ["p1.jpg", "p2.jpg"])
check("image_path", P.image_path(b1, 2, root=tmp).read_bytes(), JPG)
check("image_path missing", P.image_path(b1, 3, root=tmp), None)
for bad in ("../x", "20261127_120000_000/..", ""):
    try:
        P.batch_dir(bad, root=tmp)
        problems.append(f"batch_dir accepted {bad!r}")
    except ValueError:
        pass
    checks += 1
P.link_order([b1], "20261127_130000_start_احمد.docx", root=tmp)
P.link_order([b1], "20261127_130000_start_احمد.docx", root=tmp)
check("linked once", json.loads((tmp / b1 / "meta.json").read_text(encoding="utf-8"))["orders"], ["20261127_130000_start_احمد.docx"])
(tmp / b2 / "reading.json").write_text(json.dumps({"fields": {"letter_number": "19/1/1296", "letter_serial": "1296",
                                                               "letter_date": date.today().strftime("%d/%m/%Y")}}), encoding="utf-8")
check("history", [(p, s) for p, s, _ in P.history(exclude=b1, root=tmp)], [("19/1", 1296)])
check("history excludes self", P.history(exclude=b2, root=tmp), [])

# بلا مفتاح ولا قارئ ويندوز: القراءة تفشل بهدوء وتُحفظ
real_key, real_win = P.gemini_key, P.windows_lines
P.gemini_key = lambda: ""
P.windows_lines = lambda paths: (_ for _ in ()).throw(RuntimeError("no ocr"))
r = P.read_batch(b1, root=tmp, today=TODAY)
check("read fails gracefully", (r["source"], "Windows: no ocr" in r["error"]), ("", True))
check("reading saved", (tmp / b1 / "reading.json").exists(), True)
P.windows_lines = lambda paths: LINES
r = P.read_batch(b1, root=tmp, today=TODAY)
check("windows fallback", (r["source"], r["fields"]["subject"]), ("windows", "انفكاك ومباشرة"))
P.gemini_key = lambda: "k"
P.gemini_read = lambda paths, key: ({"letter_number": "19/1/130", "letter_date": "15/11/2026"}, "m")
r = P.read_batch(b1, root=tmp, today=TODAY)
check("gemini first + sequence check vs history", (r["source"], [w["field"] for w in r["warnings"]]), ("gemini", ["letter_number"]))
P.gemini_key, P.windows_lines = real_key, real_win

# ---------- الخادم: start_photos يدفع الأحداث والأزرار، والحماية من الشبكة ----------
import core.web_server as W

W.PH.PHOTOS = tmp


class FakeSession:
    def __init__(self):
        self.events, self.photo, self.photo_ids, self.awaiting, self.asking = [], None, [], True, "prev_ref"

    def push(self, type_, **data):
        self.events.append(dict(type=type_, **data))


s = FakeSession()
real_read, real_err = W.PH.read_batch, sys.stderr
W.PH.read_batch = lambda bid: dict(reading, id=bid, source="gemini", error="")
sys.stderr = open(Path(tempfile.mkdtemp()) / "log.txt", "w", encoding="utf-8")   # سطر [photo] لا يغطي نتيجة الاختبار
bid = W.start_photos(s, [JPG], "phone")
for _ in range(50):
    if any(e["type"] == "say" for e in s.events):
        break
    time.sleep(0.05)
time.sleep(0.05)
sys.stderr.close()
W.PH.read_batch, sys.stderr = real_read, real_err
check("events order", [e["type"] + ":" + e.get("status", "") for e in s.events], ["photo:reading", "photo:done", "say:"])
check("say has photo options", [o["value"] for o in s.events[-1]["options"]], ["1300 في 15/11/2026", "1286 في 12/11/2026"])
check("session remembers", (s.photo_ids, s.photo["id"]), ([bid], bid))


class FakeHeaders(dict):
    def get(self, k, d=None):
        return super().get(k, d)


def guard(ip, path, post=False, cookie="", query=""):
    h = W.Handler.__new__(W.Handler)
    h.client_address = (ip, 5555)
    h.headers = FakeHeaders({"Cookie": cookie} if cookie else {})
    sent = []
    h._send = lambda code, *a, **k: sent.append(code)
    from urllib.parse import urlparse
    ok = h._phone_ok(urlparse(path + query), path, post)
    return ok, sent


tok = W.phone_token()
check("local always ok", guard("127.0.0.1", "/api/people")[0], True)
check("remote no token", guard("192.168.100.30", "/api/events"), (False, [403]))
check("remote bad token", guard("192.168.100.30", "/api/events", cookie="lo_k=wrong"), (False, [403]))
check("remote token: events", guard("192.168.100.30", "/api/events", cookie=f"lo_k={tok}")[0], True)
check("remote token in QR link", guard("192.168.100.30", "/m", query=f"?k={tok}")[0], True)
check("remote token: photos", guard("192.168.100.30", "/api/photos", post=True, cookie=f"lo_k={tok}")[0], True)
check("remote token: photo image", guard("192.168.100.30", "/api/photo/x/1.jpg", cookie=f"lo_k={tok}")[0], True)
check("remote token: people blocked", guard("192.168.100.30", "/api/people", cookie=f"lo_k={tok}"), (False, [403]))
check("remote token: archive delete blocked", guard("192.168.100.30", "/api/archive/delete", post=True, cookie=f"lo_k={tok}"), (False, [403]))
check("remote token: phone QR info blocked", guard("192.168.100.30", "/api/phone", cookie=f"lo_k={tok}"), (False, [403]))
check("remote token: main page blocked", guard("192.168.100.30", "/", cookie=f"lo_k={tok}"), (False, [403]))

# ---------- https لمايك الموبايل: الشهادة والخادم ----------
import socket, ssl, urllib.request
from datetime import datetime, timedelta, timezone
from core import tls

check("cryptography installed", tls.available(), True)
cdir = Path(tempfile.mkdtemp())
check("needs cert at first", tls.needs_new(["192.168.100.20"], cdir), True)
tls.make_cert(["192.168.100.20"], cdir)
check("cert kept for same ip", tls.needs_new(["192.168.100.20"], cdir), False)
check("new cert when ip changes", tls.needs_new(["192.168.1.7"], cdir), True)
check("renew near expiry", tls.needs_new(["192.168.100.20"], cdir, now=datetime.now(timezone.utc) + timedelta(days=800)), True)
from cryptography import x509
cert = x509.load_pem_x509_certificate((cdir / "cert.pem").read_bytes())
ips = [str(i) for i in cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.IPAddress)]
check("SAN has lan ip + localhost", sorted(ips), ["127.0.0.1", "192.168.100.20"])
ctx = tls.context(["192.168.100.20"], cdir)
W.Handler.log_message = lambda self, *a: None      # سطر [web] لا يغطي نتيجة الاختبار
srv = W.TLSServer(("127.0.0.1", 0), W.Handler, ctx)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
bad = socket.create_connection(("127.0.0.1", port))          # اتصال http عادي على منفذ https: لا يعطّل الخادم
bad.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
unverified = ssl.create_default_context()
unverified.check_hostname = False
unverified.verify_mode = ssl.CERT_NONE
try:
    r = urllib.request.urlopen(f"https://127.0.0.1:{port}/static/m.js", context=unverified, timeout=10)
    check("https serves phone page script", (r.status, b"micStart" in r.read()), (200, True))
except Exception as e:
    problems.append(f"https request failed: {e}")
bad.close()
srv.shutdown()
srv.server_close()
for path in ("/api/voice", "/static/m.js"):
    check(f"phone may GET {path}", guard("192.168.100.30", path, cookie=f"lo_k={tok}")[0], True)
check("phone may start a new order", guard("192.168.100.30", "/api/session", post=True, cookie=f"lo_k={tok}")[0], True)

# زرّا الحاسبة من الموبايل: الحالة + حدث «ui»
check("phone may read PC buttons", guard("192.168.100.30", "/api/ui", cookie=f"lo_k={tok}")[0], True)
check("phone may set PC buttons", guard("192.168.100.30", "/api/ui", post=True, cookie=f"lo_k={tok}")[0], True)
W.PC_UI.update(tts=None, automic=None)
s2 = FakeSession()
snap = W.set_pc_ui({"automic": True, "evil": 1, "tts": "yes"}, "phone", s2)
check("only known bool keys", snap, {"tts": None, "automic": True})
check("ui event to PC", s2.events, [{"type": "ui", "source": "phone", "tts": None, "automic": True}])
W.set_pc_ui({"tts": False, "automic": False}, "pc", s2, announce=False)
check("PC report: no event", (len(s2.events), dict(W.PC_UI)), (1, {"tts": False, "automic": False}))
W.PC_UI.update(tts=None, automic=None)

# «أمر مشابه» من الموبايل مرفوض قبل أي تغيير للجلسة (لا يصل لـ MANAGER.reset)
import io
body = json.dumps({"similar": "x.docx"}).encode()
h = W.Handler.__new__(W.Handler)
h.client_address = ("192.168.100.30", 5555)
h.path = "/api/session"
h.headers = FakeHeaders({"Cookie": f"lo_k={tok}", "Content-Length": str(len(body))})
h.rfile = io.BytesIO(body)
sent = []
h._send = lambda code, *a, **k: sent.append(code)
real_reset = W.MANAGER.reset
W.MANAGER.reset = lambda *a, **k: problems.append("phone similar reached MANAGER.reset")
h.do_POST()
W.MANAGER.reset = real_reset
check("phone similar order refused", sent, [403])

# ---------- «بيانات الموظف» من الموبايل: الموظف المعروض في المعاينة فقط ----------
check("phone may read preview person", guard("192.168.100.30", "/api/m/person", cookie=f"lo_k={tok}")[0], True)
check("phone may save preview person", guard("192.168.100.30", "/api/m/person", post=True, cookie=f"lo_k={tok}")[0], True)
check("phone people save still blocked", guard("192.168.100.30", "/api/people/save", post=True, cookie=f"lo_k={tok}"), (False, [403]))
pdata = Path(tempfile.mkdtemp()) / "data.json"
pdata.write_text(json.dumps({"people": [
    {"name": "زينب علي حسين", "gender": "f", "staff": "general", "job_desc": "[معلم/معلمة] في مدرسة (النور)"},
    {"name": "احمد كريم جواد", "gender": "m", "staff": "literacy"}]}, ensure_ascii=False), encoding="utf-8")


class PrevSession:
    def __init__(self, card):
        self.card, self.awaiting, self.sent = card, True, []

    def send(self, text):
        self.sent.append(text); return True


ps = PrevSession(None)
check("no preview: refused", W.phone_save_person(ps, {"name": "احمد كريم جواد"}, path=pdata)[1], 409)
card = {"name": "زينب علي حسين", "indb": True}
ps = PrevSession(card)
form = {"name": "زينب علي حسين", "gender": "f", "staff": "literacy", "job_desc": "[معلم/معلمة] في مركز (الامل)",
        "place": {"name": "الامل", "kind": "مركز"}, "specialty": "", "position": "", "job_title": "معلم"}
res, code = W.phone_save_person(ps, form, path=pdata)
saved = next(p for p in json.loads(pdata.read_text(encoding="utf-8"))["people"] if p["name"] == "زينب علي حسين")
check("phone save ok", (code, res["ok"]), (200, True))
check("phone save wrote fields", (saved["staff"], saved["place"]["name"], saved.get("job_title")), ("literacy", "الامل", "معلم"))
check("phone save marks manual", "staff" in saved.get("manual", []), True)
check("dialog told to reload", ps.sent, ["__person__:زينب علي حسين"])
# الموبايل يعدّل الموظف المعروض فقط: لا يصل لموظف آخر حتى لو كتب اسمه
ps = PrevSession(card)
res, code = W.phone_save_person(ps, dict(form, name="احمد كريم جواد"), path=pdata)
check("cannot overwrite another person", (code, ps.sent), (400, []))
ps = PrevSession(card); ps.awaiting = False
check("preview answered: refused", W.phone_save_person(ps, form, path=pdata)[1], 409)
ps = PrevSession({"name": "سجاد حيدر عباس", "indb": False})
res, code = W.phone_save_person(ps, {"name": "سجاد حيدر عباس", "gender": "m", "staff": "contract"}, path=pdata)
names = [p["name"] for p in json.loads(pdata.read_text(encoding="utf-8"))["people"]]
check("new person from order added", (code, "سجاد حيدر عباس" in names, len(names)), (200, True, 3))

# ---------- صفحة الأوليات ----------
aw = Path(tempfile.mkdtemp())
a1 = P.new_batch([JPG], source="phone", root=aw)
time.sleep(0.01)
a2 = P.new_batch([JPG, JPG], source="pc", root=aw)
P._write(aw / a1 / "reading.json", dict(reading, id=a1, source="gemini", error="",
                                         warnings=[{"field": "letter_number", "text": "العدد بعيد"}]))
P.link_order([a1], "20261127_130000_start_باسل_نبيل_عبد_الزهرة.docx", root=aw)
lst = P.list_batches(root=aw)
check("newest first", [i["id"] for i in lst["items"]], [a2, a1])
i1 = lst["items"][1]
check("item fields", (i1["status"], i1["source"], i1["count"], i1["people"], i1["warnings"]),
      ("done", "phone", 1, ["باسل نبيل عبد الزهرة"], ["العدد بعيد"]))
check("title", i1["title"], "انفكاك ومباشرة — 19/1/1300 في 15/11/2026")
check("unread", lst["items"][0]["status"], "unread")
check("search by name (ة/ه)", [i["id"] for i in P.list_batches("الزهره", root=aw)["items"]], [a1])
check("search by number", [i["id"] for i in P.list_batches("1286", root=aw)["items"]], [a1])
check("search all words", P.list_batches("احمد نقل", root=aw)["total"], 0)
check("search by order file", P.list_batches("start", root=aw)["total"], 1)
today_s = date.today().isoformat()
check("date filter in", P.list_batches(frm=today_s, to=today_s, root=aw)["total"], 2)
check("date filter out", P.list_batches(to="2000-01-01", root=aw)["total"], 0)
check("limit keeps total", (len(P.list_batches(root=aw, limit=1)["items"]), P.list_batches(root=aw, limit=1)["total"]), (1, 2))
bk = Path(tempfile.mkdtemp())
moved = P.remove_batch(a2, root=aw, backups=bk)
check("delete moves to backups", (moved.exists(), (aw / a2).exists(), moved.name), (True, False, a2))
try:
    P.remove_batch(a2, root=aw, backups=bk)
    problems.append("remove missing did not raise")
except FileNotFoundError:
    pass
checks += 1
check("load_reading", P.load_reading(a1, root=aw)["source"], "gemini")
check("phone blocked from awliyat", guard("192.168.100.30", "/api/awliyat", cookie=f"lo_k={tok}"), (False, [403]))
check("phone blocked from awliyat use", guard("192.168.100.30", "/api/awliyat/use", post=True, cookie=f"lo_k={tok}"), (False, [403]))


def post_local(path, obj):
    body = json.dumps(obj).encode()
    h = W.Handler.__new__(W.Handler)
    h.client_address = ("127.0.0.1", 5555)
    h.path = path
    h.headers = FakeHeaders({"Content-Length": str(len(body))})
    h.rfile = io.BytesIO(body)
    out = []
    h._send = lambda code, b=b"", *a, **k: out.append((code, json.loads(b or b"{}")))
    h.do_POST()
    return out[0]


W.PH.PHOTOS = aw
s3 = FakeSession()
real_current = W.MANAGER.current
W.MANAGER.current = lambda: s3
code, res = post_local("/api/awliyat/use", {"id": a1})
check("use: ok and shown now", (code, res.get("now")), (200, True))
check("use: buttons on current question", [o["value"] for o in s3.events[-1]["options"]], ["1300 في 15/11/2026", "1286 في 12/11/2026"])
check("use: linked to order on save", (s3.photo["id"], s3.photo_ids), (a1, [a1]))
check("use: bad id", post_local("/api/awliyat/use", {"id": "../x"})[0], 400)
unread = P.new_batch([JPG], root=aw)
check("use: unread refused", post_local("/api/awliyat/use", {"id": unread})[0], 400)
W.MANAGER.current = real_current


def get_local(path):
    h = W.Handler.__new__(W.Handler)
    h.client_address = ("127.0.0.1", 5555)
    h.path = path
    h.headers = FakeHeaders({})
    out = []
    h._send = lambda code, b=b"", *a, **k: out.append((code, json.loads(b or b"{}")))
    h.do_GET()
    return out[0]


code, res = get_local("/api/awliyat?q=" + __import__("urllib.parse").parse.quote("الزهرة"))
check("GET /api/awliyat through do_GET", (code, [i["id"] for i in res["items"]]), (200, [a1]))
check("orders enriched", {k: res["items"][0]["orders"][0][k] for k in ("person", "exists")}, {"person": "باسل نبيل عبد الزهرة", "exists": False})
W.PH.PHOTOS = tmp

# ---------- سجل الإدخال لمقارنة محرّكات التعرف ----------
import csv
vlog = Path(tempfile.mkdtemp()) / "logs" / "voice_inputs.csv"
real_err = sys.stderr
sys.stderr = io.StringIO()
W.log_input("pgoogle", "prev_ref", "1286 في 12/11/2026", 2340, path=vlog)
W.log_input("plocal", "person", "باسل نبيل", "bad", path=vlog)
W.log_input("typed", "", "__person__:احمد", None, path=vlog)
console = sys.stderr.getvalue()
sys.stderr = real_err
rows = list(csv.reader(open(vlog, encoding="utf-8-sig")))
check("log header", rows[0], ["الوقت", "المحرك", "الرمز", "الحقل", "زمن التعرف (ث)", "النص"])
check("log google row", rows[1][1:], ["Google (الموبايل)", "pgoogle", "prev_ref", "2.3", "1286 في 12/11/2026"])
check("log bad ms kept empty", rows[2][1:], ["whisper (مايك الموبايل)", "plocal", "person", "", "باسل نبيل"])
check("hidden signal not logged", len(rows), 3)
check("console line", "[input:pgoogle] prev_ref 2.3s «1286 في 12/11/2026»" in console, True)

if problems:
    print("\n".join(problems))
    print(f"صور الأوليات: {checks} فحصاً، {len(problems)} مشكلة")
    sys.exit(1)
print(f"صور الأوليات: {checks} فحصاً، 0 مشاكل")
