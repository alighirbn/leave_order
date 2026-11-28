# -*- coding: utf-8 -*-
"""واجهة ويب محلية لنظام الأوامر والإجازات (بدون أي مكتبات إضافية).

التشغيل:
    python webapp.py
    python webapp.py --port 8080 --no-browser

الفكرة: نفس محرّك الحوار يعمل في خيط منفصل، وواجهة الويب تتواصل معه عبر
say / listen / typed فقط. لذلك كل قواعد الفهم والتحقق وتوليد ملف الوورد
تبقى كما هي، بلا تكرار.
"""
import argparse, base64, csv, hmac, io, json, mimetypes, os, queue, re, secrets, socket, sys, threading, time, traceback, webbrowser
from datetime import date, datetime
from http.cookies import SimpleCookie
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import quote, unquote, urlparse, parse_qs

from core.choices import pick_num
from core.leave import CATEGORIES, build_body, cat_label, duration_words, signer_for, at_place
from core.dialog import GROUP_MARK, STAFF_LABEL, preview_pick, read_answers, readback, readback_items
from core import people as PEOPLE
from core.assistant import Assistant, spoken_date
from core.data import load_data
from core.constants import BACK, CANCEL
from core.parsers import loose_command, parse_command, parse_yes_no
import core.admin_orders as O
from core import photos as PH
from core.paths import ROOT, WHISPER_DEFAULT, WEB, OUTPUT as ORDERS

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

_OPT_RE = re.compile(r"(\d+)\)\s*(.*?)(?=\s+\d+\)|\s*$)")
_NOISE_RE = re.compile(r"^\s*(سمعت:|←|الملف:|\(|⌨|🔊|🎤)")
_NAME_RE = re.compile(r"^(\d{8})_(\d{6})_(.+)$")


# ---- الموبايل (كاميرا الأوليات، طلب المستخدم 2026-11-27) ----
# الخادم يستمع على الشبكة المحلية، لكن من غير هذه الحاسبة لا يُقبل إلا: رمز الربط (من QR في الصفحة) + مسارات صفحة الموبايل.
# فلا يصل أحد على الواي فاي لصفحة الموظفين أو حذف الأرشيف.
PHONE_TOKEN_FILE = ROOT / "phone_token.txt"
LOCAL_IPS = {"127.0.0.1", "::1", "::ffff:127.0.0.1"}
PHONE_GET = {"/m", "/api/events", "/api/voice", "/api/ui", "/static/m.js", "/static/fx.js", "/static/optfilter.js", "/static/avatar.js", "/static/avatar.css", "/static/avatar3d.js",
             "/static/vendor/three.module.min.js", "/static/vendor/RoomEnvironment.js", "/static/eagle.jpg", "/api/m/person"}
PHONE_GET_PREFIX = ("/api/photo/",)
PHONE_POST = {"/api/input", "/api/photos", "/api/transcribe", "/api/session",   # session: «أمر جديد» فقط (بلا أمر مشابه)
              "/api/ui", "/api/m/person"}      # m/person: الموظف المعروض في المعاينة الحالية فقط

# زرّا الحاسبة «المايك التلقائي» و«قراءة النصوص» (طلب المستخدم 2026-11-27: يُتحكم بهما من الموبايل). الحالة في متصفح
# الحاسبة (localStorage)؛ الخادم يحفظ آخر حالة يعرفها، وكل تغيير (من الحاسبة أو الموبايل) يصير حدث «ui» تطبّقه الحاسبة.
PC_UI = {"tts": None, "automic": None}          # None = لم تبلّغ الحاسبة بعد (صفحتها غير مفتوحة)
PC_UI_LOCK = threading.Lock()


def phone_save_person(session, person, path=None):
    """«بيانات الموظف» من الموبايل: يُحفظ فقط الموظف المعروض في المعاينة المفتوحة الآن (لا صفحة الموظفين كاملة)،
    ثم يُبلَّغ الحوار (__person__) فيعيد تحميله ويعرض المعاينة محدَّثة. يرجع (json, status)."""
    card = session.card
    if not (card and session.awaiting):
        return {"ok": False, "error": "انتهت المعاينة. افتح بيانات الموظف من المعاينة الحالية."}, 409
    if not isinstance(person, dict):
        return {"ok": False, "error": "بيانات غير صالحة"}, 400
    original = card["name"] if card.get("indb") else ""
    ok, msg, saved = PEOPLE.save_person(original, person, path=path)
    if not ok:
        return {"ok": False, "error": msg}, 400
    if session.card is not card or not session.send("__person__:" + saved["name"]):
        return {"ok": True, "message": "حُفظ بالقاعدة، لكن المعاينة تغيّرت: افتحها من جديد.", "person": saved}, 200
    return {"ok": True, "message": msg, "person": saved}, 200


def set_pc_ui(changes, source, session=None, announce=True):
    """يحدّث الحالة بالمفاتيح المعروفة فقط. announce: حدث «ui» للحاسبة والموبايل (التبليغ عند فتح الصفحة بلا حدث)."""
    with PC_UI_LOCK:
        for k in PC_UI:
            if k in changes and isinstance(changes[k], bool):
                PC_UI[k] = changes[k]
        snap = dict(PC_UI)
    if announce and session is not None:
        session.push("ui", source=source, **snap)
    return snap
MAX_PHOTO_BYTES = 8 * 1024 * 1024
PHOTO_NO_SUGGEST = ("وجدت أكثر من اسم", "📷")     # أسئلة فرعية لا تُفهم فيها قيمة الصورة، ورسائل «📷 من الكتاب»
SERVER = {"host": "127.0.0.1", "port": 8000}


def phone_token():
    """رمز ربط ثابت (لا يتغير بإعادة التشغيل فلا يُعاد مسح QR). ملف phone_token.txt مستثنى من git."""
    try:
        t = PHONE_TOKEN_FILE.read_text(encoding="utf-8").strip()
        if len(t) >= 16:
            return t
    except OSError:
        pass
    t = secrets.token_urlsafe(18)
    PHONE_TOKEN_FILE.write_text(t, encoding="utf-8")
    return t


def lan_ip():
    """عنوان الحاسبة على الواي فاي (بلا إرسال أي شيء: connect لـ UDP يختار الواجهة فقط)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
            if not ip.startswith("127."):
                return ip
    except OSError:
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return ""


# ---- سجل الإدخال لمقارنة محرّكات التعرف على الصوت (طلب المستخدم 2026-11-27) ----
# via: typed (كتابة بالحاسبة) | google | local (مايك الحاسبة) | phone (زر/كتابة بالموبايل) | pgoogle | plocal (مايك الموبايل)
VOICE_LOG = ROOT / "logs" / "voice_inputs.csv"
VOICE_LOG_LOCK = threading.Lock()
ENGINE_LABEL = {"typed": "كتابة (الحاسبة)", "google": "Google (الحاسبة)", "local": "whisper (مايك الحاسبة)",
                "phone": "زر/كتابة (الموبايل)", "pgoogle": "Google (الموبايل)", "plocal": "whisper (مايك الموبايل)"}


def log_input(via, field, text, ms=None, path=None):
    """سطر بنافذة الخادم + سطر CSV (يُفتح بـ Excel): الوقت، المحرك، حقل السؤال، زمن التعرف، النص كما وصل.
    إشارات الواجهة (__person__) لا تُسجَّل."""
    if str(text).startswith("__"):
        return
    try:
        ms = max(0, min(int(ms), 600000)) if ms not in (None, "") else ""
    except (TypeError, ValueError):
        ms = ""
    sys.stderr.write(f"[input:{via}] {field or '-'}{f' {ms / 1000:.1f}s' if ms != '' else ''} «{text}»\n")
    path = path or VOICE_LOG
    try:
        with VOICE_LOG_LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            new = not path.exists()
            with open(path, "a", encoding="utf-8-sig" if new else "utf-8", newline="") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["الوقت", "المحرك", "الرمز", "الحقل", "زمن التعرف (ث)", "النص"])
                w.writerow([f"{datetime.now():%Y-%m-%d %H:%M:%S}", ENGINE_LABEL.get(via, via), via, field or "",
                            f"{ms / 1000:.1f}" if ms != "" else "", text])
    except OSError:
        pass          # السجل للمقارنة فقط: فشله لا يوقف الحوار


def start_photos(session, images, source):
    """يحفظ الدفعة ويقرأها بالخلفية. الحدث «photo» (reading ثم done/error) يظهر في الحاسبة والموبايل، وإذا كان
    السؤال الحالي يقبل قيمة من الصورة تظهر أزرار «📷 …» فوراً (وإلا عند وصول السؤال المناسب: WebAssistant.say)."""
    bid = PH.new_batch(images, source)
    n = len(PH.images_of(bid))
    session.photo_ids.append(bid)
    session.push("photo", id=bid, status="reading", count=n, source=source)

    def run():
        try:
            r = PH.read_batch(bid)
        except Exception as e:
            traceback.print_exc()
            session.push("photo", id=bid, status="error", count=n, error=str(e))
            return
        session.photo = r
        sys.stderr.write(f"[photo] {bid} {r['source'] or 'failed'} {r.get('model', '')} {r['error']}\n")
        if not r["source"]:
            session.push("photo", id=bid, status="error", count=n, error="تعذرت القراءة. الصور محفوظة في الأوليات.")
            return
        session.push("photo", id=bid, status="done", count=n, via=r["source"], rows=PH.summary(r),
                     warnings=[w["text"] for w in r["warnings"]],
                     note="" if r["source"] == "gemini" else "قراءة بلا إنترنت: المكتوب باليد (العدد والتاريخ) لا يُقرأ.")
        opts = PH.suggestions(session.asking, r)
        if session.awaiting and opts:
            session.push("say", text="📷 من صورة الكتاب — اضغط للاعتماد، أو أجب كالعادة:", options=opts)

    threading.Thread(target=run, name="photo-read", daemon=True).start()
    return bid


class SessionClosed(Exception):
    pass


class Transcriber:
    """تحويل الصوت لنص محلياً بـ faster-whisper (بدون إنترنت). المتصفح يسجّل ويرسل الملف إلى /api/transcribe."""

    def __init__(self, model_path):
        self.path, self.model, self.error = model_path, None, None
        self.ready = threading.Event()
        self.lock = threading.Lock()

    def load_async(self):
        def run():
            try:
                from faster_whisper import WhisperModel
                self.model = WhisperModel(self.path, device="cpu", compute_type="int8",
                                          cpu_threads=min(6, os.cpu_count() or 4))
                print("  [voice] local speech model ready", flush=True)     # الطرفية لا تعرض العربي (معكوس)
            except Exception as e:
                self.error = f"تعذر تحميل موديل الصوت ({self.path}): {e}"
                print(f"  [voice] could not load speech model ({self.path}): {e}", flush=True)
            finally:
                self.ready.set()
        threading.Thread(target=run, name="whisper-load", daemon=True).start()

    def status(self):
        return {"ready": self.model is not None, "loading": not self.ready.is_set(), "error": self.error}

    def transcribe(self, data, hint=""):
        self.ready.wait(180)
        if self.model is None:
            raise RuntimeError(self.error or "موديل الصوت غير جاهز")
        audio = decode_audio(data)
        if len(audio) < 16000 * 0.3:
            return ""
        with self.lock:                              # موديل واحد: طلب واحد في كل مرة
            for vad in (True, False):
                # beam_size=1 + بدون توقيتات: أسرع بنفس الدقة للإجابات القصيرة (قيس: الأسماء 1.8 ث بدل 3.1 ث)
                segs, _ = self.model.transcribe(audio, language="ar", initial_prompt=hint or None,
                                                beam_size=1, vad_filter=vad, without_timestamps=True,
                                                condition_on_previous_text=False)
                text = " ".join(s.text.strip() for s in segs).strip()
                if text:
                    return text
        return ""


def decode_audio(data, sr=16000):
    """webm/ogg/wav ← مصفوفة float32 أحادية 16kHz. (decode_audio في faster-whisper لا يتوافق مع av 19)"""
    import av, numpy as np
    out = []
    with av.open(io.BytesIO(data)) as c:
        res = av.AudioResampler(format="s16", layout="mono", rate=sr)
        for frame in c.decode(audio=0):
            for f in res.resample(frame):
                out.append(f.to_ndarray().ravel())
        for f in res.resample(None):
            out.append(f.to_ndarray().ravel())
    if not out:
        return np.zeros(0, np.float32)
    return np.concatenate(out).astype(np.float32) / 32768.0


TRANSCRIBER = None


# التقسيم بعد ؟ ! أو نقطة تنهي كلمة كاملة (حرفان فأكثر) — حتى «م.م.» ما تتقطع
_SENT_SPLIT = re.compile(r"(?<=[؟?!:])\s+|(?<=[^\s.]{2}\.)\s+")      # و«:» حتى «وصفها المحفوظ:» تُقرأ فوراً


def split_sentences(text):
    """جمل للقراءة جملة جملة (الأولى تبدأ فوراً والباقي يتولّد أثناءها). نفس التقسيم في web/app.js."""
    return [p.strip() for p in _SENT_SPLIT.split(text or "") if re.search(r"[^\W\d_]", p)]


class Narrator:
    """قراءة النص بصوت Piper العربي (محلي) مع تشكيل تلقائي؛ يرجع ملف WAV للمتصفح. نفس Speaker في voice.py."""

    def __init__(self):
        self.sp, self.error = None, None
        self.ready = threading.Event()
        self._first = threading.Event()        # الصوت جاهز للقراءة الفورية (بعد التسخين وأول سؤالين)

    def on_first_ready(self, fn):
        """ينفّذ fn لما يجهز الصوت للقراءة (أو يفشل) — لفتح المتصفح وتحميل whisper بعده."""
        def run():
            self._first.wait(90); fn()
        threading.Thread(target=run, daemon=True).start()

    def load_async(self, vid=None):
        """يحمّل صوت القراءة (vid من PIPER_VOICES، الافتراضي المختار بالإعدادات). عند التبديل يبقى القديم يقرأ حتى يجهز الجديد."""
        from core.voice import voice_id
        self.voice_id = vid or voice_id()
        self.switching = vid is not None

        def run():
            try:
                from core.voice import Speaker, FIXED_PROMPTS, voice_path
                sp = Speaker(True, piper_model=str(voice_path(self.voice_id)))
                if not sp.voice:
                    raise RuntimeError("Piper غير متاح: " + sp.name)
                # تسخين + أول ما يُقال عند فتح الصفحة، قبل أي شي ثاني (والصوت القديم يقرأ لحد ما يخلص)
                for t in FIXED_PROMPTS[:2]:
                    for x in split_sentences(t):
                        sp._synth(x)
                old, self.sp, self.error = self.sp, sp, None
                if old is not None: old.stopped = True
                self.switching = False
                print(f"  [tts] reading voice ready: {self.voice_id}" + ("" if sp.tashkeel else " (no tashkeel)"), flush=True)
                self._first.set()
                # الأسئلة الثابتة تُجهَّز مسبقاً جملةً جملة (المتصفح يطلب الصوت بالجمل) فتُقرأ فوراً
                lead = [f"{a}:" for a in ("وصفه المحفوظ", "وصفها المحفوظ", "اختصاصه المحفوظ", "اختصاصها المحفوظ",
                        "مكان دوامه المحفوظ", "مكان دوامها المحفوظ", "مدرسته المحفوظة", "مدرستها المحفوظة", "جهة الملاك",
                        "فئته حسب وصفه المحفوظ", "فئتها حسب وصفها المحفوظ", "المعاينة", "الملف")]   # بدايات الأسئلة المتغيرة
                sents = list(dict.fromkeys(lead + [x for t in FIXED_PROMPTS for x in split_sentences(t)]))
                sp.prewarm(sents, on_done=lambda n, dt: print(f"  [tts] {n} fixed sentences prepared ({dt:.0f}s)", flush=True))
            except Exception as e:
                self.switching = False
                if self.sp is None: self.error = str(e)       # التبديل الفاشل يبقي الصوت القديم
                print("  [tts] " + str(e), flush=True)
            finally:
                self.ready.set()
                self._first.set()
        threading.Thread(target=run, name="piper-load", daemon=True).start()

    def voices(self):
        from core.paths import PIPER_VOICES
        return {"current": getattr(self, "voice_id", "kareem"), "loading": bool(getattr(self, "switching", False)),
                "voices": [{"id": k, "label": lab} for k, (lab, path) in PIPER_VOICES.items() if path.exists()]}

    def switch(self, vid):
        from core.paths import PIPER_VOICES
        from core.voice import set_voice_id
        if vid not in PIPER_VOICES or not PIPER_VOICES[vid][1].exists():
            raise ValueError("صوت غير موجود")
        set_voice_id(vid)
        if vid != getattr(self, "voice_id", None):
            print(f"  [tts] switching voice -> {vid}", flush=True)
            self.load_async(vid)

    def wav(self, text):
        self.ready.wait(120)
        if self.sp is None:
            raise RuntimeError(self.error or "صوت القراءة غير جاهز")
        import wave
        self.sp.live += 1                       # يوقف التجهيز المسبق مؤقتاً
        try:
            data, sr = self.sp._synth(text)
        finally:
            self.sp.live -= 1
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes(data.astype("<i2").tobytes())
        return buf.getvalue()


NARRATOR = None


def parse_options(line):
    """«1) نعم    2) لا» ← [{'value': '1', 'label': 'نعم'}, …]"""
    out = []
    for num, label in _OPT_RE.findall(line or ""):
        label = re.sub(r"\s+", " ", label).strip()
        if label:
            out.append({"value": num, "label": label})
    return out


def _lk(v):
    """قائمة صفحة الجهات: parties (الجهات) أو purposes (أغراض التأييد) أو home_schools (المدارس الأصلية)."""
    return v if v in ("parties", "purposes", "home_schools") else "parties"


def pretty_file(name):
    """اسم ملف ← (عنوان مقروء، اسم الشخص، وقت الحفظ)."""
    stem = name[:-5] if name.lower().endswith(".docx") else name
    m = _NAME_RE.match(stem)
    when = ""
    if m:
        try:
            when = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S").strftime("%Y-%m-%d %H:%M")
        except ValueError:
            when = ""
        rest = m.group(3)
    else:
        rest = stem

    kind, person = "إجازة اعتيادية", rest
    # معرّفات الأوامر قد تحتوي شرطة سفلية (release_start، relieve_acting): الأطول أولاً حتى لا يُقرأ release_start كـ release
    legacy = {k: v for k, v in O.SPEC.get("legacy_ids", {}).items() if isinstance(v, dict)}   # ملفات مقاطع وُحّدت (start_principal)
    titles = {**{k: v["title"] for k, v in legacy.items()}, **{k: c["title"] for k, c in O.SPEC["clauses"].items()}}
    ids_alt = "|".join(re.escape(c) for c in sorted(titles, key=len, reverse=True))
    m2 = re.match(rf"^((?:{ids_alt})(?:\+(?:{ids_alt}))*)_(.+)$", rest)
    if m2:
        kind = " و".join(titles[i] for i in m2.group(1).split("+"))
        person = m2.group(2)
    person = (person or rest).replace("_", " ").strip() or rest
    return kind, person, when


class Session:
    """جلسة حوار واحدة: خيط المحادثة + طابور الأحداث + طابور الإدخال."""

    def __init__(self, similar=None):
        self.similar = similar              # سجل أمر سابق («أمر مشابه») يبدأ به الحوار
        self.cond = threading.Condition()
        self.events = []
        self.seq = 0
        self.trace_lines = []
        self.inbox = queue.Queue()
        self.awaiting = False
        self.closed = False
        self.hint = ""                      # تلميح السؤال الحالي (يُمرَّر لـ whisper)
        self.asking = ""                    # حقل السؤال الحالي (لاقتراحات صورة الكتاب)
        self.photo = None                   # آخر قراءة صورة كتاب في هذه المحادثة
        self.photo_ids = []                 # دفعات الصور في هذه المحادثة (تُربط بالأمر عند الحفظ)
        self.card = None                    # بيانات الموظف في المعاينة المعروضة الآن (يعدّلها الموبايل فقط ما دامت مفتوحة)
        self.started = time.time()
        self.thread = threading.Thread(target=self._run, name="assistant", daemon=True)
        self.thread.start()

    # ---- التواصل مع المتصفح ----
    def push(self, type_, **data):
        with self.cond:
            if self.closed and type_ != "end":
                return None
            self.seq += 1
            ev = {"seq": self.seq, "type": type_}
            ev.update(data)
            self.events.append(ev)
            self.cond.notify_all()
            return ev

    def wait_events(self, since, timeout=20.0):
        with self.cond:
            if since > self.seq:          # مؤشر من جلسة قديمة (أُعيد تشغيل الخادم)
                return [], self.awaiting, self.closed
            if self.seq <= since and not self.closed:
                self.cond.wait_for(lambda: self.seq > since or self.closed, timeout)
            start = max(0, since)
            return self.events[start:], self.awaiting, self.closed

    def send(self, text):
        with self.cond:
            if self.closed:
                return False
            self.awaiting = False
            self.cond.notify_all()
        if not str(text).startswith("__"):       # إشارات الواجهة (__person__: حُفظت بيانات الموظف) لا تُعرض كرسالة
            self.push("user", text=str(text))        # يُعاد عرضه إذا حُدّثت الصفحة (كانت إجابات المستخدم تختفي)
        self.inbox.put(str(text))
        return True

    def close(self):
        with self.cond:
            if self.closed:
                return
            self.closed = True
            self.cond.notify_all()
        self.inbox.put(None)

    # ---- تُستدعى من خيط الحوار ----
    def ask(self, prompt="", hint="", options=None, typed=False, speech=None):
        """speech: نص القراءة إذا اختلف عن المعروض (قراءة الإدخالات: الأرقام رقماً رقماً)."""
        options = options or []
        if prompt:
            extra = {"speech": speech} if speech else {}
            self.push("say", text=prompt, options=options, mode="typed" if typed else "normal", **extra)
        with self.cond:
            self.awaiting = True
            self.hint = hint or ""
            self.cond.notify_all()
        self.push("await", hint=hint, typed=typed)
        text = self.inbox.get()
        if text is None:
            raise SessionClosed()
        with self.cond:
            self.awaiting = False
        return text

    def trace(self, text):
        text = (text or "").rstrip()
        if not text.strip() or _NOISE_RE.match(text):
            return
        with self.cond:
            self.trace_lines.append(text)

    def take_trace(self):
        with self.cond:
            lines, self.trace_lines = self.trace_lines, []
        options, details, seen, group = [], [], set(), None
        for line in lines:
            if line.strip().startswith(GROUP_MARK):      # عنوان مجموعة (قائمة الأنواع): يُلصق بالأزرار بعده
                group = line.strip()[len(GROUP_MARK):].strip()
                continue
            found = parse_options(line)
            if found:
                for o in found:
                    if o["value"] not in seen:
                        seen.add(o["value"])
                        if group: o["group"] = group
                        options.append(o)
            elif line.strip():
                details.append(line.strip())
        return options, details

    def _run(self):
        try:
            WebAssistant(self).run(self.similar)
        except SessionClosed:
            pass
        except Exception:
            traceback.print_exc()
            self.push("error", text="حدث خطأ غير متوقع في المحادثة. راجع نافذة التشغيل.")
        finally:
            self.push("end")


def _opt(label, value):
    return {"label": label, "value": str(value)}


class WebAssistant(Assistant):
    """نسخة الويب: تُبدل الإدخال/الإخراج فقط، وكل منطق الحوار يبقى في Assistant."""

    def __init__(self, session):
        super().__init__(load_data())
        self.session = session

    # ---- إخراج ----
    def say(self, text):
        options, details = self.session.take_trace()
        if not text.startswith(PHOTO_NO_SUGGEST):        # قائمة «وجدت أكثر من اسم» تقبل رقماً أو «لا» فقط
            options = options + PH.suggestions(self.session.asking, self.session.photo)   # «📷 …» من صورة الكتاب
        self.session.push("say", text=text, options=options, details=details)

    def say_hold(self, text):
        """الترحيب طويل (أكثر من حد القراءة 420) والسؤال بعده كان يقطعه، وكذلك كلمة الشكر بعد الحفظ وسؤال الطباعة:
        hold = يُقرأ كاملاً والسؤال ينتظره."""
        options, details = self.session.take_trace()
        self.session.push("say", text=text, options=options, details=details, hold=True)

    # الحقل الحالي يُعرف من خطوة الحوار، فتظهر قيم الصورة على سؤالها فقط (منطق الحوار لا يتغير)
    def step(self, key, A):
        self.session.asking = key
        try:
            return super().step(key, A)
        finally:
            self.session.asking = ""

    def step_o(self, key, optional, A):
        self.session.asking = key
        try:
            return super().step_o(key, optional, A)
        finally:
            self.session.asking = ""

    def emit_trace(self, text=""):
        self.session.trace(text)

    # ---- صورة الكتاب: إجابات تلقائية (OrdersMixin.photo_first) ----
    def choose_type(self):
        self.session.asking = "type"          # زر «📷 مثل الكتاب: …» على سؤال النوع
        try:
            return super().choose_type()
        finally:
            self.session.asking = ""

    def photo_reading(self):
        r = self.session.photo
        return r if r and r.get("source") and r.get("fields") else None

    def photo_done(self):
        self.session.photo, self.session.photo_ids = None, []

    def drop_trace(self):
        self.session.take_trace()

    # ---- إدخال ----
    def listen(self, hint=None, silence=1.0):
        return self.session.ask(hint=hint or "")

    def typed(self, prompt):
        return self.session.ask(hint=prompt or "", typed=True)

    def open_file(self, path):
        return False          # الويب يعرض زر «فتح في Word» بدل الفتح التلقائي

    # ---- تأكيد نعم/لا ----
    def confirm(self, q, yes_extra=(), free=False):
        opts = [_opt("نعم", "نعم"), _opt("لا", "لا"), _opt("إلغاء", "إلغاء")]
        for _ in range(3):
            t = self.session.ask(q, "نعم أو لا", options=opts)
            k = pick_num(t or "", 2)
            if k:
                return "yes" if k == 1 else "no"
            cmd = parse_command(t or "", ["back", "cancel", "repeat"])
            if cmd == "repeat":
                continue
            if cmd:
                return cmd
            yn = parse_yes_no(t or "", yes_extra)
            if yn:
                return yn
            if free and (t or "").strip():
                return ("text", t)               # القيمة الصحيحة قيلت مباشرة بدل «لا»
            self.say("قل نعم أو لا.")
        return "no"

    # ---- المعاينة ----
    def _preview_choice(self, A=None):
        """A: تُقرأ الإدخالات قبل سؤال الاعتماد (برسالة واحدة حتى لا يقطع السؤالُ القراءة)، و«إعادة القراءة» تعيدها."""
        opts = [_opt("اعتماد وحفظ", 1), _opt("رجوع للتعديل", 2), _opt("إلغاء", 3), _opt("تعديل حقل", 4)]
        rb = readback(readback_items(A)) if A else None
        if rb: opts.append(_opt("إعادة القراءة", "إعادة القراءة"))
        read = bool(rb)
        for _ in range(8):
            q = "هل نعتمد هذا الأمر ونحفظه؟"
            if read:
                t = self.session.ask(rb[0] + "\n\n" + q, "اعتماد، رجوع، تعديل حقل، أو إلغاء", options=opts, speech=rb[1] + " " + q)
            else:
                t = self.session.ask(q, "اعتماد، رجوع، تعديل حقل، أو إلغاء", options=opts)
            read = False
            self.session.card = None                        # أُجيب سؤال المعاينة: الموبايل لا يعدّل بعده
            if (t or "").startswith("__person__:"):         # نافذة «بيانات الموظف» حفظت التعديل: الحوار يعيد تحميله
                return ("person", t.split(":", 1)[1].strip())
            r = preview_pick(t)
            if r:
                return r
            if rb and loose_command(t or "", ["repeat"]):
                read = True; continue
            self.say("اختر: اعتماد للحفظ، أو رجوع للتعديل، أو تعديل حقل، أو إلغاء.")
        return BACK

    def preview(self, A):
        try:
            kw = self.build_kwargs(A)
            body = build_body(**kw)
        except ValueError as e:
            self.say(f"لا يمكن إكمال الأمر: {e}")
            return BACK
        c = CATEGORIES[kw["category"]]
        meta = [f"الاسم: {kw['name']}", f"الصفة: {at_place(cat_label(kw['category'], kw['female']), kw.get('place_kind'))}"]
        if "place" in kw:
            meta.append(f"المكان: {kw.get('place_kind') or 'مدرسة'} {kw['place']}")
        meta += [f"الملاك: {STAFF_LABEL[kw['staff']]}", f"المدة: {duration_words(kw['days'])}",
                 f"تبدأ: {spoken_date(kw['start'])}", f"التوقيع: {signer_for(kw['days'], date.today())[1]}"]
        if "deputy_name" in kw:
            meta.append(f"المعاون: {kw['deputy_name']}")
        note = self.balance_note(A, kw)
        if note:
            meta.append(f"الرصيد: {note.replace('الرصيد ', '', 1) if note.startswith('الرصيد بعدها') else note}")
        card = self.session.card = self.person_card(A, "name")
        self.session.push("preview", title="معاينة أمر الإجازة الاعتيادية", body=body,
                          meta=meta, kind="leave", person=card)
        return self._preview_choice(A)

    def preview_o(self, ids, A):
        ans, sg = self.build_ans(A)
        try:
            ctx = O.build_order(ids, ans, signer=sg, issue_date=date.today())
        except (KeyError, ValueError) as e:
            self.say(f"لا يمكن إكمال الأمر: {e}")
            return BACK
        body = "\n\n".join(x for x in [ctx["preamble"], *ctx["paras"], ctx["exec"]] if x)
        if ctx["heading"] != "أمر إداري": body = ctx["heading"] + "\n\n" + body       # كتاب التأييد: «إلى/ الجهة»
        signer = f"{ctx['signer_name']}  {ctx['signer_title']}".strip()
        grp = O.others_of(ans) if O.group_ok(O._clauses(ids), ans) else []     # انفكاك/مباشرة لأكثر من موظف
        who = "، ".join([ans["person"]["name"]] + [o["person"]["name"] for o in grp])
        meta = [f"النوع: {ctx['subject']}", f"{'المعنيون' if grp else 'المعني'}: {who}", f"التوقيع: {signer}"]
        if ans.get("staff") in STAFF_LABEL:              # يُعتمد المحفوظ بلا سؤال، فيظهر هنا للمراجعة
            meta.insert(2, f"الملاك: {STAFF_LABEL[ans['staff']]}")
        note = self.sick_note(A) if "sick_leave" in ids else None
        if note:
            meta.append(note.replace("الإجازة المرضية: ", "الراتب: ", 1))
        card = self.session.card = self.person_card(A)
        self.session.push("preview", title="معاينة الأمر", body=body, meta=meta,
                          kind="orders", signer=signer, person=card)
        return self._preview_choice(A)

    # ---- الحفظ ----
    def save(self, A):
        path = super().save(A)
        kind, person, _ = pretty_file(path.name)
        self._announce(path, kind, person)
        return path

    def save_o(self, ids, A):
        path = super().save_o(ids, A)
        kind, person, _ = pretty_file(path.name)
        self._announce(path, kind, person)
        return path

    # ---- المسودة الحية: الكتاب بجانب المحادثة ----
    def show_draft(self, doc):
        self.session.push("draft", doc=doc)

    # ---- الطباعة بعد الحفظ ----
    def can_print(self):
        return True

    def print_file(self, path):
        res, _ = print_docx(path)
        if not res.get("ok"):
            return False, res.get("error") or "تعذرت الطباعة."
        return True, "تمت الطباعة" + (": نسختان على ورقة واحدة." if res.get("two_up") else ".")

    def _announce(self, path, kind, person):
        PH.link_order(self.session.photo_ids, path.name)      # أرشيف الأوليات: الصور ← الأمر الذي صدر بها
        self.session.push("file", name=path.name, url="/api/file/" + quote(path.name),
                          kind=kind, person=person,
                          size=path.stat().st_size if path.exists() else 0)


class Manager:
    def __init__(self):
        self.lock = threading.Lock()
        self.session = None

    def current(self):
        with self.lock:
            if self.session is None or self.session.closed:
                self.session = Session()
            return self.session

    def reset(self, similar=None):
        with self.lock:
            old, self.session = self.session, Session(similar)
            if old:
                old.close()
            return self.session


MANAGER = Manager()


PRINT_LOCK = threading.Lock()


def print_docx(target):
    """يطبع بـ Word على الطابعة الافتراضية؛ ملفات النسختين تُطبع «صفحتان لكل ورقة». يرجع (json, code)."""
    import subprocess
    from core.docx_tools import is_two_copies
    two = is_two_copies(target)
    script = Path(__file__).with_name("print_word.ps1")
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Path", str(target)]
    if two:
        cmd.append("-TwoUp")
    with PRINT_LOCK:                              # طباعة واحدة في كل مرة
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "انتهت مهلة الطباعة. تأكد أن Word غير معلّق برسالة."}, 500
    out = (r.stdout or b"").decode("utf-8", "ignore").strip().splitlines()
    last = out[-1] if out else ""
    if r.returncode != 0 or not last.startswith("OK|"):
        err = last[4:] if last.startswith("ERR|") else (r.stderr or b"").decode("utf-8", "ignore")[-300:]
        sys.stderr.write(f"[print] فشل: {err}\n")
        return {"ok": False, "error": "تعذرت الطباعة: " + (err or "خطأ غير معروف")}, 500
    _, pages, printer = (last.split("|", 2) + ["", ""])[:3]
    sys.stderr.write(f"[print] {target.name} ← {printer} ({'صفحتان لكل ورقة' if two else 'عادي'})\n")
    return {"ok": True, "two_up": two, "pages": pages, "printer": printer.split(" on ")[0]}, 200


def list_history(limit=40):
    if not ORDERS.exists():
        return []
    files = [p for p in ORDERS.glob("*.docx") if p.is_file()]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    out = []
    for p in files[:limit]:
        kind, person, when = pretty_file(p.name)
        stamp = when or datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        out.append({"name": p.name, "kind": kind, "person": person, "when": stamp,
                    "url": "/api/file/" + quote(p.name)})
    return out


def list_archive(q="", frm="", to="", limit=300):
    """كل الأوامر المحفوظة (الأحدث أولاً) مع بحث بالاسم/النوع وفترة تاريخ (YYYY-MM-DD).
    similar=True إذا كانت إجاباته محفوظة (archive.jsonl) فيمكن «أمر مشابه»."""
    from core.parsers import norm
    if not ORDERS.exists():
        return {"items": [], "total": 0}
    answers = read_answers(ORDERS)
    toks = norm(q or "").split()
    files = [p for p in ORDERS.glob("*.docx") if p.is_file() and not p.name.startswith("~$")]
    files.sort(key=lambda p: p.name if _NAME_RE.match(p.name) else "0", reverse=True)
    out = []
    for p in files:
        kind, person, when = pretty_file(p.name)
        when = when or datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        day = when[:10]
        if (frm and day < frm) or (to and day > to):
            continue
        hay = norm(person + " " + kind)
        if not all(t in hay for t in toks):
            continue
        rec = answers.get(p.name)
        ok_ids = rec is not None and all(i in O.SPEC["clauses"] for i in O.upgrade_ids(rec.get("ids"))[0])
        out.append({"name": p.name, "kind": kind, "person": person, "when": when,
                    "url": "/api/file/" + quote(p.name), "similar": bool(ok_ids)})
    return {"items": out[:limit], "total": len(out)}


class Handler(BaseHTTPRequestHandler):
    server_version = "LeaveOrderWeb/1.0"

    # ---- أدوات ----
    def _send(self, code, body=b"", ctype="application/json; charset=utf-8", headers=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if body:
            try:
                self.wfile.write(body)
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                pass          # المتصفح أغلق الاتصال (تحديث الصفحة أو إغلاقها)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 64 * 1024 * 1024:          # الصور: حتى 6 × 8 MB بعد base64
                return {}
            return json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except Exception:
            return {}

    def _static(self, rel):
        rel = rel.lstrip("/")
        target = (WEB / rel).resolve()
        if WEB not in target.parents and target != WEB:
            return self._send(404, b"not found", "text/plain; charset=utf-8")
        if not target.is_file():
            return self._send(404, b"not found", "text/plain; charset=utf-8")
        data = target.read_bytes()
        ctype = MIME.get(target.suffix.lower()) or mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        self._send(200, data, ctype)

    # ---- الموبايل: من خارج الحاسبة رمز الربط + مسارات صفحة الكاميرا فقط ----
    def _remote(self):
        return self.client_address[0] not in LOCAL_IPS

    def _phone_ok(self, u, path, post):
        """True إذا يُسمح بالطلب. الطلب المحلي مسموح دائماً."""
        if not self._remote():
            return True
        given = (parse_qs(u.query).get("k") or [""])[0]
        if not given:
            c = SimpleCookie()
            try:
                c.load(self.headers.get("Cookie") or "")
            except Exception:
                pass
            given = c["lo_k"].value if "lo_k" in c else ""
        if not given or not hmac.compare_digest(given, phone_token()):
            self._send(403, "امسح رمز QR من صفحة النظام على الحاسبة (زر «ربط الموبايل»).".encode("utf-8"),
                       "text/plain; charset=utf-8")
            return False
        allowed = path in PHONE_POST if post else (path in PHONE_GET or path.startswith(PHONE_GET_PREFIX))
        if not allowed:
            self._send(403, b"forbidden", "text/plain; charset=utf-8")
            return False
        return True

    def _phone_page(self, u):
        data = (WEB / "m.html").read_bytes()
        k = (parse_qs(u.query).get("k") or [""])[0]
        headers = {}
        if k:          # الرابط من QR يحمل الرمز: يُحفظ ككوكي فلا يظهر بعدها
            headers["Set-Cookie"] = f"lo_k={k}; Max-Age=31536000; Path=/; HttpOnly; SameSite=Strict"
        self._send(200, data, MIME[".html"], headers)

    # ---- GET ----
    def do_GET(self):
        u = urlparse(self.path)
        path = unquote(u.path)
        if not self._phone_ok(u, path, post=False):
            return
        if path in ("/", "/index.html"):
            return self._static("index.html")
        if path == "/m":
            return self._phone_page(u)
        if path == "/api/awliyat":                  # صفحة الأوليات: الكتب المصوّرة وقراءتها والأوامر التي صدرت بها
            q = parse_qs(u.query)
            g = lambda k: (q.get(k) or [""])[0]
            data = PH.list_batches(g("q"), g("from"), g("to"))
            for it in data["items"]:
                orders = []
                for name in it["orders"]:
                    kind, person, _ = pretty_file(name)
                    orders.append({"name": name, "kind": kind, "person": person, "exists": (ORDERS / name).is_file()})
                it["orders"] = orders
            return self._json(data)
        if path == "/api/ui":                       # حالة زرّي الحاسبة (المايك التلقائي، القراءة) لصفحة الموبايل
            with PC_UI_LOCK:
                return self._json(dict(PC_UI))
        if path == "/api/phone":                    # بيانات رمز QR لربط الموبايل (من الحاسبة فقط)
            ip = lan_ip()
            on_lan = SERVER["host"] in ("0.0.0.0", "")
            hp = SERVER.get("https_port")         # https: الكاميرا والمايك؛ بدونه http: الكاميرا فقط
            base = f"https://{ip}:{hp}" if hp else f"http://{ip}:{SERVER['port']}"
            url = f"{base}/m?k={phone_token()}" if ip and on_lan else ""
            return self._json({"ok": bool(url), "url": url, "ip": ip, "on_lan": on_lan, "https": bool(hp),
                               "error": "" if url else ("الخادم لا يستمع على الشبكة (شغّله بلا --host 127.0.0.1)."
                                                         if not on_lan else "الحاسبة غير متصلة بشبكة واي فاي.")})
        if path.startswith("/api/photo/"):          # /api/photo/<الدفعة>/<n>.jpg
            parts = path[len("/api/photo/"):].split("/")
            try:
                p = PH.image_path(parts[0], int(parts[1].split(".")[0])) if len(parts) == 2 else None
            except (ValueError, IndexError):
                p = None
            if not p:
                return self._send(404, b"not found", "text/plain; charset=utf-8")
            return self._send(200, p.read_bytes(), "image/jpeg")
        if path.startswith("/static/"):
            return self._static(path[len("/static/"):])
        if path == "/api/events":
            since = int((parse_qs(u.query).get("since") or ["0"])[0] or 0)
            session = MANAGER.current()
            events, awaiting, closed = session.wait_events(since)
            return self._json({"events": events, "next": since + len(events),
                               "awaiting": awaiting, "closed": closed,
                               "started": session.started,
                               "server_time": datetime.now().strftime("%H:%M")})
        if path == "/api/history":
            return self._json({"items": list_history()})
        qs = parse_qs(u.query)
        arg = lambda k: (qs.get(k) or [""])[0]
        if path == "/api/leave":                      # رصيد الإجازات الاعتيادية للموظف (core.balance)
            from core import balance as BAL
            from core.people import person_key
            name = arg("name")
            row = next((p for p in load_data().get("people", []) if person_key(p["name"]) == person_key(name)), None)
            s = BAL.summary(name, row)
            if not s["inside"]:                           # العطلة الصيفية: العام الدراسي القادم
                s = BAL.summary(name, row, on=date.fromisoformat(s["to"]).replace(month=12, day=31))
            s["line"] = BAL.line(s)
            s["all"] = [{"start": d.isoformat(), "days": n, "file": f} for d, n, f in BAL.leaves_of(name)]
            k = BAL.sick_assess(name, (row or {}).get("first_start"), row=row)
            s["sick"] = {"line": BAL.sick_line(k), "prior5": k["prior5"], "prior": k["prior"], "five_full": k["five_full"], "years": k["years"],
                         "entitled": k["entitled"], "total": k["total"],
                         "all": [{"start": d.isoformat(), "days": n, "file": f} for d, n, f in k["items"]]}
            return self._json(s)
        if path == "/api/people":
            from core.stats import FILTER_KEYS
            flt = {k: arg(k) for k in FILTER_KEYS if arg(k)}
            return self._json(PEOPLE.search(arg("q"), limit=int(arg("limit") or (1000 if flt else 100)), filters=flt))
        if path == "/api/m/person":                   # الموبايل: بيانات الموظف في المعاينة الحالية + الأماكن للاقتراح
            session = MANAGER.current()
            if not (session.card and session.awaiting):
                return self._json({"ok": False, "error": "لا توجد معاينة أمر مفتوحة الآن."}, 409)
            return self._json({"ok": True, "person": session.card, "places": PEOPLE.places(),
                               "home_schools": PEOPLE.home_schools()})
        if path == "/api/places":
            return self._json({"items": PEOPLE.places(), "home_schools": PEOPLE.home_schools()})
        if path == "/api/parties":                    # صفحة الجهات (التأييد)
            from core import parties
            return self._json({"items": parties.list_parties(key=_lk(arg("list")))})
        if path == "/api/places/list":                # صفحة الأماكن: مع عدد الموظفين لكل مكان
            from core import places
            return self._json({"items": places.list_places()})
        if path == "/api/stats":                      # صفحة الإحصائية
            from core import stats
            return self._json(stats.compute())
        if path == "/api/backup":                     # حالة النسخة الاحتياطية (Google Drive)
            from core import backup
            return self._json(backup.status())
        if path == "/api/refs":                       # صفحة المراجع والموقّعين
            from core import refs
            return self._json({"sections": refs.get_all()})
        if path == "/api/archive":
            return self._json(list_archive(arg("q"), arg("from"), arg("to")))
        if path == "/api/tts/voices":              # قائمة أصوات القراءة (كريم، Dii) والمختار
            return self._json(NARRATOR.voices() if NARRATOR else {"current": "", "loading": False, "voices": []})
        if path == "/api/voice":
            return self._json(TRANSCRIBER.status() if TRANSCRIBER else {"ready": False, "loading": False, "error": "معطّل"})
        if path.startswith("/api/file/"):
            name = path[len("/api/file/"):]
            if "/" in name or "\\" in name or not name.lower().endswith(".docx"):
                return self._send(400, b"bad name", "text/plain; charset=utf-8")
            target = ORDERS / name
            if not target.is_file():
                return self._send(404, b"not found", "text/plain; charset=utf-8")
            data = target.read_bytes()
            disp = "attachment; filename*=UTF-8''" + quote(name)
            return self._send(200, data, MIME[".docx"], {"Content-Disposition": disp})
        return self._send(404, b"not found", "text/plain; charset=utf-8")

    # ---- POST ----
    def do_POST(self):
        u = urlparse(self.path)
        path = unquote(u.path)
        if not self._phone_ok(u, path, post=True):
            return
        if path == "/api/transcribe":                # جسم الطلب ملف صوت (ليس JSON)
            return self._transcribe()
        data = self._body()
        if path == "/api/ui":                        # {tts?, automic?, report?}: الموبايل يأمر، والحاسبة تبلّغ حالتها
            source = "phone" if self._remote() else "pc"
            snap = set_pc_ui(data, source, MANAGER.current(), announce=not (data.get("report") and source == "pc"))
            return self._json({"ok": True, **snap})
        if path == "/api/backup/run":                # «نسخ الآن» (الحاسبة فقط)
            from core import backup
            st = backup.run()
            return self._json({**st, "ok": st["ok"]}, 200 if st["ok"] else 409)
        if path in ("/api/awliyat/delete", "/api/awliyat/reread", "/api/awliyat/use"):
            bid = str(data.get("id") or "")
            try:
                PH.batch_dir(bid)
            except ValueError:
                return self._json({"ok": False, "error": "رقم غير صالح"}, 400)
            if path == "/api/awliyat/delete":        # نقل إلى backups/awliyat_<وقت>/ لا حذف نهائي
                try:
                    dest = PH.remove_batch(bid)
                except FileNotFoundError:
                    return self._json({"ok": False, "error": "غير موجود"}, 404)
                except OSError as e:
                    return self._json({"ok": False, "error": f"تعذر النقل: {e}"}, 409)
                return self._json({"ok": True, "message": f"نُقل إلى المجلد الاحتياطي ({dest.parent.name})"})
            if not PH.images_of(bid):
                return self._json({"ok": False, "error": "غير موجود"}, 404)
            session = MANAGER.current()
            if path == "/api/awliyat/reread":        # مثلاً قُرئ بلا إنترنت، أو تعذرت قراءته
                r = PH.read_batch(bid)
                if session.photo and session.photo.get("id") == bid:
                    session.photo = r
                return self._json({"ok": bool(r["source"]), "via": r["source"], "rows": PH.summary(r),
                                   "warnings": [w["text"] for w in r["warnings"]],
                                   "error": "" if r["source"] else "تعذرت القراءة: " + r["error"]})
            r = PH.load_reading(bid)                  # «استعمل في الأمر الحالي»: قيمه أزرار «📷» على أسئلته
            if not r or not r.get("source"):
                return self._json({"ok": False, "error": "هذا الكتاب لم يُقرأ بعد. اضغط «إعادة القراءة» أولاً."}, 400)
            session.photo = r
            if bid not in session.photo_ids:
                session.photo_ids.append(bid)
            opts = PH.suggestions(session.asking, r)
            if session.awaiting and opts:
                session.push("say", text="📷 من الأوليات — اضغط للاعتماد، أو أجب كالعادة:", options=opts)
            return self._json({"ok": True, "now": bool(session.awaiting and opts)})
        if path == "/api/photos":                    # {images: [JPEG base64 أو data URL], source: phone|pc}
            images = []
            for s in (data.get("images") or [])[:PH.MAX_IMAGES]:
                try:
                    b = base64.b64decode(str(s).split(",", 1)[-1], validate=False)
                except (ValueError, TypeError):
                    b = b""
                if not b.startswith(b"\xff\xd8") or len(b) > MAX_PHOTO_BYTES:
                    return self._json({"ok": False, "error": "الصورة غير صالحة (JPEG فقط، حتى 8 MB)."}, 400)
                images.append(b)
            if not images:
                return self._json({"ok": False, "error": "لا توجد صور."}, 400)
            source = "phone" if self._remote() else (str(data.get("source") or "pc")[:10])
            bid = start_photos(MANAGER.current(), images, source)
            return self._json({"ok": True, "id": bid, "count": len(images)})
        if path == "/api/tts/voice":               # تبديل صوت القراءة (يُحفظ في settings.json، بلا إعادة تشغيل)
            if NARRATOR is None:
                return self._json({"ok": False, "error": "القراءة الصوتية معطّلة"}, 503)
            try:
                NARRATOR.switch(str(data.get("voice") or ""))
            except ValueError as e:
                return self._json({"ok": False, "error": str(e)}, 400)
            return self._json({"ok": True, **NARRATOR.voices()})
        if path == "/api/tts":
            text = str(data.get("text") or "").strip()[:600]
            if not text or NARRATOR is None:
                return self._json({"ok": False, "error": "القراءة الصوتية غير متاحة"}, 503)
            try:
                t0 = time.time(); cached = NARRATOR.sp is not None and text in NARRATOR.sp.cache
                wav = NARRATOR.wav(text)
                sys.stderr.write(f"[tts] {time.time() - t0:.2f}s {'(جاهز)' if cached else ''} «{text[:40]}»\n")
                return self._send(200, wav, "audio/wav")
            except Exception as e:
                return self._json({"ok": False, "error": str(e)}, 503)
        if path == "/api/session":
            similar = None
            name = str(data.get("similar") or "")
            if name and self._remote():               # الموبايل يبدأ أمراً جديداً فقط؛ «أمر مشابه» يقرأ الأرشيف فيبقى للحاسبة
                return self._json({"ok": False, "error": "«أمر مشابه» من الحاسبة فقط."}, 403)
            if name:
                similar = read_answers(ORDERS).get(name)
                if similar is None:
                    return self._json({"ok": False, "error": "هذا الأمر قديم: إجاباته غير محفوظة، فلا يمكن عمل أمر مشابه منه."}, 404)
                if not all(i in O.SPEC["clauses"] for i in O.upgrade_ids(similar.get("ids"))[0]):
                    return self._json({"ok": False, "error": "نوع هذا الأمر لم يعد موجوداً."}, 400)
            session = MANAGER.reset(similar)
            return self._json({"ok": True, "started": session.started})
        if path == "/api/people/save":
            ok, msg, person = PEOPLE.save_person(str(data.get("original") or ""), data.get("person") or {})
            return self._json({"ok": ok, "message" if ok else "error": msg, "person": person}, 200 if ok else 400)
        if path == "/api/people/delete":
            ok, msg = PEOPLE.delete_person(str(data.get("name") or ""))
            return self._json({"ok": ok, "message" if ok else "error": msg}, 200 if ok else 400)
        if path == "/api/places/save":
            from core import places
            ok, msg, _ = places.save_place(str(data.get("original") or ""), data.get("name"), data.get("kind"))
            return self._json({"ok": ok, "message" if ok else "error": msg}, 200 if ok else 400)
        if path == "/api/reconcile":                  # مطابقة الملاك مع قائمة ملصوقة
            from core import reconcile
            staff = str(data.get("staff") or "literacy")
            if staff not in ("literacy", "general", "contract"):
                return self._json({"ok": False, "error": "جهة الملاك غير صالحة."}, 400)
            lines = str(data.get("text") or "").splitlines()
            return self._json(dict(reconcile.match_lines(lines, staff), ok=True))
        if path == "/api/parties/save":
            from core import parties
            ok, msg = parties.save_party(str(data.get("original") or ""), data.get("name"), key=_lk(data.get("list")))
            return self._json({"ok": ok, "message" if ok else "error": msg}, 200 if ok else 400)
        if path == "/api/parties/delete":
            from core import parties
            ok, msg = parties.delete_party(str(data.get("name") or ""), key=_lk(data.get("list")))
            return self._json({"ok": ok, "message" if ok else "error": msg}, 200 if ok else 400)
        if path == "/api/places/delete":
            from core import places
            ok, msg = places.delete_place(str(data.get("name") or ""))
            return self._json({"ok": ok, "message" if ok else "error": msg}, 200 if ok else 400)
        if path == "/api/refs/save":
            from core import refs
            ok, msg = refs.save_section(str(data.get("key") or ""), data.get("items") or [])
            return self._json({"ok": ok, "message" if ok else "error": msg}, 200 if ok else 400)
        if path == "/api/m/person":
            return self._json(*phone_save_person(MANAGER.current(), data.get("person") or {}))
        if path == "/api/input":
            text = str(data.get("text") or "").strip()
            if not text:
                return self._json({"ok": False, "error": "النص فارغ"}, 400)
            via = str(data.get("via") or "typed")[:10]
            session = MANAGER.current()
            log_input(via, session.asking, text, data.get("ms"))   # النص كما وصل، بمحرّكه (لمقارنة التعرف على الصوت)
            ok = session.send(text)
            return self._json({"ok": ok})
        if path == "/api/archive/delete":            # {name} لكتاب واحد، أو {all: true} لكل الأرشيف ← مجلد احتياطي
            from core import archive
            if data.get("all"):
                names = None
            else:
                name = str(data.get("name") or "")
                if "/" in name or "\\" in name or not name.lower().endswith(".docx"):
                    return self._json({"ok": False, "error": "اسم غير صالح"}, 400)
                names = [name]
            n, dest, failed = archive.remove(names, folder=ORDERS)
            if failed and not n:
                return self._json({"ok": False, "error": "تعذر النقل: الملف مفتوح في Word؟ أغلقه وأعد المحاولة."}, 409)
            msg = f"نُقل {n} إلى المجلد الاحتياطي" + (f" (تعذر {len(failed)}: مفتوح في Word؟)" if failed else "")
            return self._json({"ok": True, "moved": n, "failed": failed, "folder": dest.name if dest else "", "message": msg})
        if path == "/api/print":
            name = str(data.get("name") or "")
            if "/" in name or "\\" in name or not name.lower().endswith(".docx"):
                return self._json({"ok": False, "error": "اسم غير صالح"}, 400)
            target = ORDERS / name
            if not target.is_file():
                return self._json({"ok": False, "error": "الملف غير موجود"}, 404)
            return self._json(*print_docx(target))
        if path == "/api/open":
            name = str(data.get("name") or "")
            if "/" in name or "\\" in name or not name.lower().endswith(".docx"):
                return self._json({"ok": False, "error": "اسم غير صالح"}, 400)
            target = ORDERS / name
            if not target.is_file():
                return self._json({"ok": False, "error": "الملف غير موجود"}, 404)
            try:
                os.startfile(str(target))
                return self._json({"ok": True})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)}, 500)
        return self._send(404, b"not found", "text/plain; charset=utf-8")

    def _transcribe(self):
        if TRANSCRIBER is None:
            return self._json({"ok": False, "error": "التعرف على الصوت معطّل في الخادم."}, 503)
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 < n <= 15 * 1024 * 1024:
            return self._json({"ok": False, "error": "ملف الصوت فارغ أو كبير جداً."}, 400)
        audio = self.rfile.read(n)
        t0 = time.time()
        try:
            text = TRANSCRIBER.transcribe(audio, MANAGER.current().hint)
        except Exception as e:
            traceback.print_exc()
            return self._json({"ok": False, "error": str(e)}, 500)
        sys.stderr.write(f"[voice] {time.time() - t0:.1f}s «{text}»\n")
        return self._json({"ok": True, "text": text})

    def log_message(self, fmt, *args):
        msg = fmt % args
        if "/api/events" in msg:      # لا نغرق الطرفية بطلبات المتابعة
            return
        sys.stderr.write("[web] %s\n" % msg)


class ExclusiveServer(ThreadingHTTPServer):
    """منفذ حصري: ويندوز مع SO_REUSEADDR كان يسمح بتشغيل نسختين على نفس المنفذ بلا خطأ (2026-11-27: نسخة قديمة
    بقيت تجيب بعض الطلبات فظهرت صيغة قديمة بالمتصفح). الآن النسخة الثانية تفشل في الربط فتفتح الأولى وتخرج."""
    allow_reuse_address = False

    def server_bind(self):
        import socket
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class TLSServer(ExclusiveServer):
    """نسخة https لصفحة الموبايل (مايك المتصفح يعمل على https فقط). التشفير في خيط الطلب لا في خيط القبول،
    فموبايل بطيء أو اتصال خاطئ لا يعطّل غيره."""

    def __init__(self, addr, handler, ctx):
        self.ctx = ctx
        super().__init__(addr, handler)

    def finish_request(self, request, client_address):
        request.settimeout(15)
        try:
            tls = self.ctx.wrap_socket(request, server_side=True)
        except (OSError, ValueError):       # الموبايل رفض الشهادة قبل «متابعة»، أو اتصال http على منفذ https
            return
        try:
            tls.settimeout(60)
            super().finish_request(tls, client_address)
        finally:
            try:
                tls.close()
            except OSError:
                pass


def start_https(host, port):
    """يشغّل نسخة https بالخلفية. يرجع المنفذ أو None (بلا مكتبة cryptography، أو المنفذ مشغول)."""
    from core import tls
    try:
        ctx = tls.context([lan_ip()])
    except Exception as e:
        print(f"  HTTPS disabled: {e}", flush=True)
        return None
    if ctx is None:
        print("  HTTPS disabled: install 'cryptography' for the phone microphone", flush=True)
        return None
    try:
        srv = TLSServer((host, port), Handler, ctx)
    except OSError:
        print(f"  HTTPS disabled: port {port} is busy", flush=True)
        return None
    threading.Thread(target=srv.serve_forever, name="https", daemon=True).start()
    return port


def main():
    ap = argparse.ArgumentParser(description="واجهة ويب محلية لنظام الأوامر والإجازات")
    ap.add_argument("--host", default=None,
                    help="الافتراضي 0.0.0.0 (لربط الموبايل) إلا إذا phone_link=false في settings.json؛ 127.0.0.1 = هذه الحاسبة فقط")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--https-port", type=int, default=8443, help="منفذ https لصفحة الموبايل (المايك)؛ 0 = بلا https")
    ap.add_argument("--no-browser", action="store_true", help="لا تفتح المتصفح تلقائياً")
    ap.add_argument("--model", default=str(WHISPER_DEFAULT), help="مسار موديل faster-whisper للتعرف على الصوت")
    ap.add_argument("--no-whisper", action="store_true", help="بدون تعرف محلي (يستعمل تعرف المتصفح)")
    ap.add_argument("--no-tts", action="store_true", help="بدون صوت Piper (يستعمل صوت المتصفح)")
    a = ap.parse_args()
    WebAssistant.DAILY_GREETING = True
    from core import backup
    backup.ENABLED = True
    backup.startup()
    if a.host is None:
        a.host = "0.0.0.0" if PH.settings().get("phone_link", True) else "127.0.0.1"
    SERVER.update(host=a.host, port=a.port)
    url = f"http://{'127.0.0.1' if a.host in ('0.0.0.0', '') else a.host}:{a.port}/"
    try:
        httpd = ExclusiveServer((a.host, a.port), Handler)      # قبل تحميل الصوت: لا داعي لتحميله إذا الخادم شغّال أصلاً
    except OSError:
        print("=" * 58)
        print(f"  The server is already running: {url}")
        print("  (only one copy can run). Opening it in the browser.")
        print("=" * 58, flush=True)
        if not a.no_browser: webbrowser.open(url)
        sys.exit(1)

    # الصوت أولاً (أول سؤال يحتاجه فوراً)، و whisper بعده حتى ما يتنافسون على المعالج
    global NARRATOR, TRANSCRIBER
    if not a.no_tts:
        NARRATOR = Narrator()
        NARRATOR.load_async()
    if not a.no_whisper:
        TRANSCRIBER = Transcriber(a.model)
        if NARRATOR:
            NARRATOR.on_first_ready(TRANSCRIBER.load_async)
        else:
            TRANSCRIBER.load_async()

    print("=" * 58)
    print("  Leave / Orders Web UI")
    print("  " + url)
    if a.host in ("0.0.0.0", ""):
        if a.https_port:
            SERVER["https_port"] = start_https(a.host, a.https_port)
        print("  Phone: press 'Link phone' in the page and scan the QR code"
              + (f" (https on port {SERVER['https_port']})" if SERVER.get("https_port") else ""))
    print("  Ctrl+C to stop")
    print("=" * 58, flush=True)
    if not a.no_browser:
        if NARRATOR:
            print("  Loading voice... the page opens when ready (~6s)", flush=True)
            NARRATOR.on_first_ready(lambda: webbrowser.open(url))
        else:
            threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
