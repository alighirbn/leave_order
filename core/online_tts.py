# -*- coding: utf-8 -*-
"""القراءة الصوتية أونلاين بصوت مايكروسوفت العراقي (edge-tts) — تجربة بطلب المستخدم 2026-11-27.

بوجود الإنترنت يُقرأ بصوت ar-IQ (باسل أو رنا)، وبدونه أو عند أي خطأ يرجع لصوت «كريم» المحلي (Piper) تلقائياً،
ويبقى على المحلي دقيقة (`DOWN_FOR`) قبل المحاولة من جديد. الصوت يُخزَّن بالذاكرة (الجمل تتكرر كثيراً)،
والأسئلة الثابتة تُجهَّز بالخلفية فتُقرأ فوراً.

edge-tts غير رسمي (خدمة القراءة في متصفح Edge): قد يتوقف بلا إنذار، فيعمل المحلي وحده.
الإعدادات في settings.json:
  "tts_online": "edge" | "off"          (off = المحلي فقط، كما كان)
  "tts_online_voice": "ar-IQ-BasselNeural" | "ar-IQ-RanaNeural"
  "tts_online_rate": "+15%"             (سرعة القراءة)
للإزالة الكاملة: احذف هذا الملف واستدعاءه في web_server.py (Narrator.audio)."""
import asyncio, json, sys, threading, time

from core.paths import SETTINGS_FILE

DOWN_FOR = 60          # ثوانٍ على المحلي بعد فشل الاتصال
TIMEOUT = 6            # أقصى انتظار لجملة واحدة


def _settings():
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


class OnlineVoice:
    def __init__(self):
        s = _settings()
        self.enabled = s.get("tts_online", "edge") == "edge"
        self.voice = s.get("tts_online_voice", "ar-IQ-BasselNeural")
        self.rate = s.get("tts_online_rate", "+15%")
        self.cache = {}
        self.down_until = 0.0
        self.lock = threading.Lock()
        try:
            import edge_tts  # noqa: F401
        except ImportError:
            self.enabled = False
            print("  [tts] edge-tts not installed: local voice only", flush=True)

    def available(self):
        return self.enabled and time.time() >= self.down_until

    async def _fetch(self, text):
        import edge_tts
        buf = bytearray()
        async for ch in edge_tts.Communicate(text, self.voice, rate=self.rate).stream():
            if ch["type"] == "audio":
                buf += ch["data"]
        return bytes(buf)

    def mp3(self, text):
        """صوت الجملة (MP3) أو None (لا إنترنت/خطأ ← المحلي)."""
        if text in self.cache:
            return self.cache[text]
        if not self.available():
            return None
        try:
            data = asyncio.run(asyncio.wait_for(self._fetch(text), TIMEOUT))
            if not data:
                raise RuntimeError("empty audio")
            with self.lock:
                self.cache[text] = data
            return data
        except Exception as e:
            self.down_until = time.time() + DOWN_FOR
            sys.stderr.write(f"[tts] online failed ({type(e).__name__}: {e}) - local voice for {DOWN_FOR}s\n")
            return None

    def prewarm_async(self, sentences, busy=lambda: False):
        """يجهّز الجمل الثابتة بالخلفية (واحدة واحدة، ويتوقف ما دام اكو طلب حي أو انقطع النت)."""
        if not self.enabled:
            return

        def run():
            t0, n = time.time(), 0
            for s in sentences:
                while busy():
                    time.sleep(0.3)
                if not self.available():
                    break
                if s not in self.cache and self.mp3(s):
                    n += 1
            print(f"  [tts] online voice {self.voice}: {n} sentences prepared ({time.time() - t0:.0f}s)", flush=True)
        threading.Thread(target=run, name="edge-prewarm", daemon=True).start()
