# -*- coding: utf-8 -*-
"""نسخة احتياطية خارج هذه الحاسبة (طلب المستخدم 2026-11-28): إلى مجلد Google Drive المتزامن.

لا اتصال مباشر بـ Google: برنامج «Google Drive للكمبيوتر» يرفع ما يُكتب في مجلده (G:\\My Drive).
المجلد: settings.json «backup_dir» إن وُجد، وإلا يُبحث عن Google Drive تلقائياً، ويُكتب في <المجلد>/LeaveOrder_backup/:
  data/<وقت>.zip   data.json + settings.json + سجلات logs (صغير؛ يبقى آخر KEEP_RECENT وواحد لكل شهر قبلها)
  orders/          مرآة متزايدة لمجلد orders (الكتب + الأرشيف + الأوليات): يُنسخ الجديد والمتغيّر فقط، ولا يُحذف شيء منها.
الأسرار (gemini_key.txt، phone_token.txt، certs) لا تُنسخ.
"""
import json
import os
import shutil
import string
import threading
import zipfile
from datetime import datetime
from pathlib import Path

from core.paths import ROOT, DATA_FILE, SETTINGS_FILE, OUTPUT

FOLDER = "LeaveOrder_backup"
STATUS_FILE = ROOT / "logs" / "backup.json"
KEEP_RECENT = 30
DRIVE_NAMES = ("My Drive", "ملفاتي", "drive الخاص بي", "Mon Drive", "Meine Ablage")
ENABLED = False              # يُفعَّل من main() (الويب والصوت) فلا تنسخ الاختبارات
_LOCK = threading.Lock()
_timer = None


def _settings():
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def find_drive():
    """مجلد Google Drive المتزامن أو None."""
    cands = []
    for letter in string.ascii_uppercase:
        root = Path(f"{letter}:\\")
        cands += [root / n for n in DRIVE_NAMES]
    home = Path(os.path.expanduser("~"))
    cands += [home / "Google Drive" / n for n in DRIVE_NAMES] + [home / "Google Drive"]
    for c in cands:
        try:
            if c.is_dir():
                return c
        except OSError:
            continue
    return None


def target(settings=None):
    """(مجلد النسخ، مصدره) أو (None، سبب)."""
    s = _settings() if settings is None else settings
    if s.get("backup_dir"):
        p = Path(s["backup_dir"])
        return (p / FOLDER, "settings") if p.is_dir() else (None, f"المجلد غير موجود: {p}")
    d = find_drive()
    if d:
        return d / FOLDER, "google_drive"
    return None, "Google Drive غير مثبّت على هذه الحاسبة (ثبّت «Google Drive للكمبيوتر» وسجّل الدخول)."


def _mirror(src, dst):
    """ينسخ الملفات الجديدة أو المتغيّرة فقط؛ يرجع (عدد المنسوخ، الحجم)."""
    n = size = 0
    for f in src.rglob("*"):
        if not f.is_file() or f.name.startswith("~$"):
            continue
        out = dst / f.relative_to(src)
        st = f.stat()
        try:
            o = out.stat()
            if o.st_size == st.st_size and o.st_mtime >= st.st_mtime - 2:
                continue
        except OSError:
            pass
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(f, out)
        except PermissionError:       # ملف مفتوح في Word: يُنسخ في المرة القادمة
            continue
        n += 1
        size += st.st_size
    return n, size


def _prune(folder, keep=KEEP_RECENT):
    zips = sorted(folder.glob("*.zip"), reverse=True)
    months = set()
    for i, z in enumerate(zips):
        m = z.name[:6]
        if i < keep or m not in months:
            months.add(m)
            continue
        try:
            z.unlink()
        except OSError:
            pass


def run(dest=None, data_file=DATA_FILE, orders=OUTPUT, now=None):
    """ينسخ الآن؛ يرجع حالة {ok, time, dest, files, bytes, error}."""
    now = now or datetime.now()
    with _LOCK:
        if dest is None:
            dest, why = target()
            if dest is None:
                return _save_status({"ok": False, "time": now.isoformat(timespec="seconds"), "error": why})
        dest = Path(dest)
        try:
            ddir = dest / "data"
            ddir.mkdir(parents=True, exist_ok=True)
            tmp = ddir / f"{now:%Y%m%d_%H%M%S}.zip.part"
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                for f in (Path(data_file), SETTINGS_FILE):
                    if f.is_file():
                        z.write(f, f.name)
                logs = ROOT / "logs"
                if logs.is_dir():
                    for f in logs.glob("*.*"):
                        if f.is_file() and f != STATUS_FILE:
                            z.write(f, "logs/" + f.name)
            tmp.replace(ddir / tmp.name[:-5])
            _prune(ddir)
            n, size = _mirror(Path(orders), dest / "orders") if Path(orders).is_dir() else (0, 0)
            st = {"ok": True, "time": now.isoformat(timespec="seconds"), "dest": str(dest),
                  "files": n, "bytes": size, "error": ""}
        except OSError as e:
            st = {"ok": False, "time": now.isoformat(timespec="seconds"), "dest": str(dest),
                  "error": f"تعذر النسخ: {e}"}
        return _save_status(st)


def _save_status(st):
    try:
        STATUS_FILE.parent.mkdir(exist_ok=True)
        STATUS_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    return st


def status():
    try:
        st = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    dest, why = target()
    st["target"] = str(dest) if dest else ""
    st["target_error"] = "" if dest else why
    return st


def schedule(delay=20):
    """نسخ بالخلفية بعد مهلة (بعد حفظ أمر: عدة أوامر متتالية = نسخة واحدة)."""
    global _timer
    if not ENABLED or _settings().get("backup", True) is False:
        return
    if _timer:
        _timer.cancel()
    _timer = threading.Timer(delay, _bg)
    _timer.daemon = True
    _timer.start()


def _bg():
    st = run()
    print(f"[backup] {'OK ' + str(st.get('files', 0)) + ' files' if st['ok'] else 'FAILED'}"
          f" -> {st.get('dest', '')}", flush=True)


def startup():
    """عند تشغيل الخادم: نسخة إذا لم تُعمل اليوم."""
    st = status()
    if (st.get("time") or "")[:10] != datetime.now().strftime("%Y-%m-%d") or not st.get("ok"):
        schedule(30)
