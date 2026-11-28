# -*- coding: utf-8 -*-
"""النسخة الصوتية: مايك + faster-whisper + نطق (اختياري)."""
import argparse, collections, importlib.util, os, subprocess, sys, threading, time

from core.arabic_io import P, digits_to_words
from core.assistant import Assistant
from core.constants import SAMPLE_RATE, TYPE_Q
from core.data import load_data
from core.dialog import QUESTIONS, TYPED_Q
from core.admin_orders import g
from core.paths import WHISPER_DEFAULT, PIPER_DEFAULT, PIPER_VOICES, SETTINGS_FILE


def voice_id():
    """صوت القراءة المختار (settings.json «tts_voice»)؛ غير الموجود ← كريم."""
    import json
    try:
        v = json.loads(SETTINGS_FILE.read_text(encoding="utf-8")).get("tts_voice", "kareem")
    except Exception:
        v = "kareem"
    return v if v in PIPER_VOICES and PIPER_VOICES[v][1].exists() else "kareem"


def voice_path(vid=None):
    return PIPER_VOICES[vid or voice_id()][1]


def set_voice_id(vid):
    """يحفظ الصوت المختار في settings.json (كتابة ذرية) — من قائمة الصوت بالويب."""
    import json, os, tempfile
    s = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    s["tts_voice"] = vid
    fd, tmp = tempfile.mkstemp(prefix=".settings.", suffix=".tmp", dir=SETTINGS_FILE.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(json.dumps(s, ensure_ascii=False, indent=2) + "\n")
        os.replace(tmp, SETTINGS_FILE)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def _thanks_words():
    """كلمات الشكر بعد الحفظ (greetings.json) تُجهَّز مسبقاً مثل باقي الجمل الثابتة."""
    import json
    from core.paths import ROOT
    try:
        return json.loads((ROOT / "greetings.json").read_text(encoding="utf-8")).get("thanks", [])
    except (OSError, ValueError):
        return []


FIXED_PROMPTS = [
    "مرحباً. تستطيع أن تقول في أي وقت: رجوع، إعادة، أو إلغاء.",
    "بسم الله الرحمن الرحيم.", "اللهم صلِّ على محمد وآل محمد الطيبين الطاهرين.",
    "صباح الخير، أهلاً بك.", *_thanks_words(), "مساء الخير، أهلاً بك.", "أهلاً بك من جديد.",
    TYPE_Q,
    "📷 من صورة الكتاب: أملأ ما قرأته منه، وأسأل فقط عن الباقي. راجع الإدخالات قبل الاعتماد.",
    "ما اسم صاحب الأمر؟", "على ماذا يستند الأمر؟", "مذكرة مدير أي مدرسة أو مركز؟", "إلى أي مدرسة أو مركز؟", "من أي مدرسة أو مركز؟", "كم يوماً في الأسبوع؟",
    "هل هو ذكر أم أنثى؟", "هل تريد كتابة أمر جديد؟",
    "ما فئة صاحب الطلب؟ معلم، معلم مكلف، مدير مدرسة، أو موظف في المديرية.",
    "ما اسم صاحب الطلب؟", "هل هو ذكر أم أنثى؟", "ما اسم المدرسة أو المركز؟",
    "كم يوماً مدة الإجازة؟", "من أي تاريخ تبدأ الإجازة؟",
    "قبل الاعتماد، راجع الإدخالات مع الأوليات.", "هل نعتمد هذا الأمر ونحفظه؟",
    "ما اسم معاون المدرسة الذي سيدير المدرسة خلال الإجازة؟", "هل المعاون ذكر أم أنثى؟", "ما اسم معاون المركز الذي سيدير المركز خلال الإجازة؟",
    "قل اعتماد للحفظ، أو رجوع للتعديل، أو تعديل حقل، أو إلغاء.",
    "ما سمعت شيئاً، أعد من فضلك.", "هذا أول سؤال.",
    "تم الحفظ، وفتحت لك ملف الورد جاهزاً للطباعة.", "تم الإلغاء.", "في أمان الله.",
    # أسئلة وتنبيهات ثابتة أخرى (الويب والتأكيدات والقوائم) حتى تُقرأ فوراً
    "هل نعتمد هذا الأمر ونحفظه؟", "قل نعم أو لا.", "وجدت أكثر من اسم متقارب.", "اختر: اعتماد للحفظ، أو رجوع للتعديل، أو تعديل حقل، أو إلغاء.",
    "أي حقل تريد تعديله؟ اختر رقمه.", "أمر مشابه: راجع المعاينة، واختر «تعديل حقل» لتغيير ما تريد.",
    "اختر رقماً أو اكتب النوع.", "ما نوع الإجازة المقطوعة؟", "هل هو مدرسة أم مركز أم جهة أخرى؟",
    "ما جهة ملاكه؟", "ما جهة ملاكها؟", "من يوقّع الأمر؟", "تم الحفظ. الملف في مجلد أوردرز.",
    "ما فئة صاحبة الطلب؟ معلمة مدرسة، معلمة مكلفة في مدرسة، مديرة مدرسة، أو موظفة في المديرية.",
    "الصيغة: الرقم ثم كلمة في ثم التاريخ. مثال: 44113 في 20/10/2026.",
    "هل تريد طباعته؟", "جارٍ الطباعة…", "وما تاريخه؟", "ما رقم الأمر الوزاري (قطع الإجازة)؟", "لا يوجد سؤال قبل هذا.", "رجعنا لاختيار نوع الأمر.", "لتعديل أمر محفوظ افتح الأرشيف واختر «أمر مشابه».", "تمت الطباعة.", "تمت الطباعة: نسختان على ورقة واحدة.",
    "إلى أي مستشفى تُرسل الإحالة؟", "مثال: مستشفى الحكيم العام.", "كتاب أي مستشفى أو جهة صحية؟", "مثال: مستشفى مدينة الصدر الطبية.", "ما رقم كتاب المستشفى؟", "ما رقم أمر الإحالة الى التقاعد؟",
] + [g(q, f) for q in QUESTIONS.values() for f in (False, True)]   + list(TYPED_Q.values())                                         # أرقام الكتب (اكتب رقم الأمر السابق…)
FIXED_PROMPTS += [f"من يوقّع الأمر؟ (الافتراضي: {s})" for s in ("مدير القسم", "المدير العام", "بالوكالة")]


def _key_pressed():
    try:
        import msvcrt
        return msvcrt.kbhit()
    except ImportError:
        return False


class Speaker:
    """النطق: Piper (عربي بدون إنترنت) إن وُجد، وإلا صوت عربي من ويندوز (SAPI) عبر pyttsx3."""
    ARABIC_HINTS = ("arab", "ar-", "ar_", "hoda", "naayf", "shakir", "hamed", "salma", "zariyah", "laila")

    def __init__(self, enabled=True, piper_model=None):
        self.engine, self.piper, self.warned, self.name = None, None, False, "لا يوجد"
        self.tashkeel = None
        self.voice, self.cache, self.lock = None, {}, threading.Lock()
        self.live = 0                     # عدد طلبات القراءة الحية الجارية (لها أولوية على التجهيز المسبق)
        if not enabled:
            return
        from pathlib import Path
        pm = Path(piper_model) if piper_model else voice_path()
        if pm.exists():
            if importlib.util.find_spec("piper"):
                self.piper, self.name = str(pm), f"Piper ({pm.name})"
                self._load_tashkeel()
                self._load_voice(pm)
                return
            P("وجدت موديل Piper لكن المكتبة غير مثبتة:  pip install piper-tts")
        try:
            import pyttsx3
            e = pyttsx3.init()
            pick = None
            for v in e.getProperty("voices"):
                blob = f"{v.name} {v.id} {getattr(v, 'languages', '')}".lower()
                if any(h in blob for h in self.ARABIC_HINTS):
                    pick = v
                    break
            if pick:
                e.setProperty("voice", pick.id)
                e.setProperty("rate", 150)
                self.engine, self.name = e, f"ويندوز: {pick.name}"
        except ImportError:
            P("pyttsx3 غير مثبت:  pip install pyttsx3")
        except Exception as ex:
            P(f"تعذر تشغيل صوت ويندوز: {ex}")
        if not (self.engine or self.piper):
            P("⚠ لا يوجد صوت عربي للنطق، فالأسئلة ستظهر مكتوبة فقط (لا صوت).")
            P("   الحل: ثبّت Piper (انظر الشرح) ثم شغّل:  python main.py --test-voice")

    def _load_voice(self, pm):
        try:
            from piper import PiperVoice
            self.voice = PiperVoice.load(str(pm))
        except Exception as ex:
            P(f"⚠ تعذر تحميل Piper داخل البرنامج، سيعمل بالطريقة الأبطأ: {ex}")

    def speed(self):
        """سرعة القراءة من settings.json («tts_speed»: 1 عادي، 1.3 أسرع، 0.9 أبطأ).
        لكل صوت سرعته إن وُجدت: «tts_speed_dii» / «tts_speed_kareem» (Dii أبطأ بطلب المستخدم 2026-11-27)."""
        import json
        from core.paths import SETTINGS_FILE
        vid = next((k for k, (_, p) in PIPER_VOICES.items() if str(p) == str(self.piper)), "")
        try:
            s = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            v = float(s.get(f"tts_speed_{vid}", s.get("tts_speed", 1.0)))
        except Exception:
            v = 1.0
        return min(max(v, 0.5), 2.0)

    def syn_config(self):
        try:
            from piper import SynthesisConfig
        except ImportError:
            return None
        return SynthesisConfig(length_scale=1.0 / self.speed())

    def _synth(self, text):
        if text in self.cache:
            return self.cache[text]
        import numpy as np
        with self.lock:
            if text in self.cache:
                return self.cache[text]
            chunks = list(self.voice.synthesize(self.prepare(text), syn_config=self.syn_config()))
            data = np.concatenate([np.asarray(c.audio_int16_array).ravel() for c in chunks])
            self.cache[text] = (data, chunks[0].sample_rate)
        return self.cache[text]

    def prewarm(self, texts, on_done=None):
        """يجهّز أصوات النصوص الثابتة بالخلفية. يتوقف مؤقتاً ما دام اكو طلب حي (self.live) حتى ما يتأخر السؤال الحالي."""
        if not self.voice:
            return

        def run():
            t0 = time.time()
            for t in texts:
                if getattr(self, "stopped", False):   # تبدّل الصوت (قائمة الصوت بالويب): لا داعي لإكمال تجهيز القديم
                    return
                while self.live:              # السؤال اللي المستخدم ينتظره له الأولوية
                    time.sleep(0.05)
                try:
                    self._synth(t)
                except Exception:
                    pass
            if on_done:
                on_done(len(texts), time.time() - t0)
        threading.Thread(target=run, daemon=True).start()

    def _load_tashkeel(self):
        try:
            from text2tashkeel import Diacritizer
            self.tashkeel = Diacritizer(waqf=True)
        except ImportError:
            P("⚠ صوت Piper العربي يحتاج التشكيل التلقائي:  pip install --pre text2tashkeel")
        except Exception as ex:
            P(f"⚠ تعذر تشغيل التشكيل: {ex}")

    def prepare(self, text):
        text = digits_to_words(text)
        if self.piper and self.tashkeel:
            text = self.tashkeel.diacritize(text)
        return text

    def speak(self, text):
        if not (self.piper or self.engine):
            return
        try:
            if self.voice:
                import sounddevice as sd
                data, sr = self._synth(text)
                sd.play(data, sr)
                sd.wait()
                return
            text = self.prepare(text)
            if self.piper:
                self._speak_piper(text)
            else:
                self.engine.say(text)
                self.engine.runAndWait()
        except Exception as ex:
            if not self.warned:
                P(f"⚠ فشل النطق: {ex}")
                self.warned = True

    def _speak_piper(self, text):
        import tempfile, wave
        import numpy as np, sounddevice as sd
        with tempfile.TemporaryDirectory() as d:
            wav = os.path.join(d, "o.wav")
            r = subprocess.run(
                [sys.executable, "-m", "piper", "--model", self.piper, "--output_file", wav],
                input=text.encode("utf-8"), capture_output=True,
                env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
            )
            if r.returncode != 0:
                raise RuntimeError(r.stderr.decode("utf-8", "ignore")[-300:])
            with wave.open(wav) as w:
                sr = w.getframerate()
                data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        sd.play(data, sr)
        sd.wait()


class VoiceAssistant(Assistant):
    def __init__(self, data, model, device, tts, push, thr, piper=None):
        super().__init__(data)
        import numpy as np, sounddevice as sd
        from faster_whisper import WhisperModel
        self.np, self.sd, self.device, self.push = np, sd, device, push
        P(f"تحميل الموديل {model} (في الخلفية، تستطيع الكتابة أو الاختيار فوراً) ...")
        self._ready = threading.Event()

        def _load():
            self.model = WhisperModel(
                model, device="cpu", compute_type="int8",
                cpu_threads=min(6, os.cpu_count() or 4),
            )
            self._ready.set()
        threading.Thread(target=_load, daemon=True).start()
        self.speaker = Speaker(tts, piper)
        P(f"النطق: {self.speaker.name}")
        self.speaker.prewarm(FIXED_PROMPTS)
        self.thr = thr or self.calibrate()

    def calibrate(self):
        np, sd = self.np, self.sd
        P("معايرة ضجيج الغرفة (ثانية واحدة، لا تتكلم) ...")
        a = sd.rec(SAMPLE_RATE, samplerate=SAMPLE_RATE, channels=1, dtype="float32", device=self.device)
        sd.wait()
        noise = float(np.sqrt(np.mean(a ** 2)))
        thr = max(0.012, noise * 3.5)
        P(f"   ضجيج {noise:.4f} ← عتبة الكلام {thr:.4f}")
        return thr

    def say(self, text):
        P(f"🔊 {text}")
        self.speaker.speak(text)

    def _record_push(self):
        np, sd = self.np, self.sd
        frames = []

        def cb(indata, n, t, status):
            frames.append(indata.copy())
        input("   [Enter] للبدء ... ")
        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", device=self.device, callback=cb):
            input("   تسجيل ... [Enter] للإيقاف ")
        return np.concatenate(frames).flatten() if frames else None

    def _record_auto(self, silence, max_wait=45.0, max_len=15.0):
        np, sd = self.np, self.sd
        blk = int(SAMPLE_RATE * 0.05)
        pre = collections.deque(maxlen=8)
        frames, started, quiet, waited = [], False, 0.0, 0.0
        print("   🎤 تكلّم ... (أو اضغط أي مفتاح للكتابة)", flush=True)
        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", device=self.device, blocksize=blk) as st:
            while True:
                if not started and _key_pressed():
                    return "KEY"
                data, _ = st.read(blk)
                data = data.flatten()
                rms = float(np.sqrt(np.mean(data ** 2)))
                if not started:
                    pre.append(data)
                    waited += 0.05
                    if rms > self.thr:
                        started, frames = True, list(pre)
                    elif waited > max_wait:
                        return None
                else:
                    frames.append(data)
                    quiet = 0.0 if rms > self.thr else quiet + 0.05
                    if quiet >= silence or len(frames) * 0.05 > max_len:
                        break
        return np.concatenate(frames)

    def _typed_line(self):
        import msvcrt
        c = msvcrt.getwch()
        if c in ("\x00", "\xe0"):
            msvcrt.getwch()
            c = ""
        elif c in ("\r", "\n"):
            c = ""
        print("   ⌨ " + c, end="", flush=True)
        return (c + input()).strip()

    def listen(self, hint, silence=1.0):
        audio = self._record_push() if self.push else self._record_auto(silence)
        if isinstance(audio, str):
            return self._typed_line()
        self._ready.wait()
        if audio is None or len(audio) < SAMPLE_RATE * 0.4:
            return ""
        t0 = time.time()
        for vad in (True, False):
            segs, _ = self.model.transcribe(
                audio, language="ar", initial_prompt=hint,
                beam_size=5 if hint is None else 1, vad_filter=vad,
            )
            text = " ".join(s.text.strip() for s in segs).strip()
            if text:
                break
        print(f"   ({time.time() - t0:.1f} ث)")
        return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=str(WHISPER_DEFAULT))
    ap.add_argument("--device", type=int, default=None)
    ap.add_argument("--thr", type=float, default=None, help="عتبة الصوت يدوياً (الافتراضي: معايرة تلقائية)")
    ap.add_argument("--push", action="store_true", help="Enter للبدء والإيقاف")
    ap.add_argument("--speak", action="store_true", help="نطق الأسئلة (الافتراضي: نص مكتوب فقط)")
    ap.add_argument("--no-tts", action="store_true", help="(قديم) النطق متوقف أصلاً ما لم تستعمل --speak")
    ap.add_argument("--echo", action="store_true", help="يردد ما فهمه بالصوت بعد كل إجابة")
    ap.add_argument("--list-devices", action="store_true")
    ap.add_argument("--list-voices", action="store_true")
    ap.add_argument("--test-voice", action="store_true", help="اختبار النطق فقط")
    ap.add_argument("--piper", default=None, help="مسار موديل Piper (.onnx)")
    a = ap.parse_args()

    if a.list_devices:
        import sounddevice as sd
        print(sd.query_devices())
        return
    if a.list_voices:
        import pyttsx3
        for v in pyttsx3.init().getProperty("voices"):
            print(v.name, "|", v.id)
        return
    if a.test_voice:
        sp = Speaker(True, a.piper)
        P(f"المحرك: {sp.name}")
        t = "مرحباً. هذا اختبار الصوت. فهمت: الأربعاء 23 أيلول 2026. هل هذا صحيح؟"
        P("النص المنطوق: " + sp.prepare(t))
        sp.speak(t)
        return
    VoiceAssistant.DAILY_GREETING = True
    from core import backup
    backup.ENABLED = True
    backup.startup()
    va = VoiceAssistant(load_data(), a.model, a.device, a.speak and not a.no_tts, a.push, a.thr, a.piper)
    va.ECHO = a.echo
    va.run()
