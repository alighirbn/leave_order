# -*- coding: utf-8 -*-
"""النسخة الاحتياطية الخارجية (core/backup.py) على مجلدات مؤقتة: zip البيانات، مرآة orders المتزايدة، والتنظيف."""
import os, sys, tempfile, time, zipfile
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import backup as B

bad = []
def check(ok, msg):
    if not ok: bad.append(msg); print("✘", msg)

with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    B.STATUS_FILE = t / "status.json"
    data = t / "data.json"; data.write_text('{"people": []}', encoding="utf-8")
    orders = t / "orders"; (orders / "awliyat" / "b1").mkdir(parents=True)
    (orders / "a.docx").write_bytes(b"x" * 10)
    (orders / "awliyat" / "b1" / "p1.jpg").write_bytes(b"j")
    (orders / "~$a.docx").write_bytes(b"tmp")
    dest = t / "drive" / B.FOLDER
    st = B.run(dest, data, orders)
    check(st["ok"] and st["files"] == 2, f"أول نسخة: {st}")
    zips = list((dest / "data").glob("*.zip"))
    check(len(zips) == 1 and "data.json" in zipfile.ZipFile(zips[0]).namelist(), "zip البيانات")
    check((dest / "orders" / "awliyat" / "b1" / "p1.jpg").is_file(), "الأوليات منسوخة")
    check(not (dest / "orders" / "~$a.docx").exists(), "ملف Word المؤقت لا يُنسخ")
    check(not list((dest / "data").glob("*.part")), "لا بقايا .part")
    st = B.run(dest, data, orders, now=datetime.now() + timedelta(seconds=1))
    check(st["files"] == 0, f"النسخة الثانية بلا تغيير: {st['files']}")
    (orders / "b.docx").write_bytes(b"y")
    (orders / "a.docx").unlink()
    st = B.run(dest, data, orders, now=datetime.now() + timedelta(seconds=2))
    check(st["files"] == 1 and (dest / "orders" / "a.docx").exists(), "المتزايد: الجديد فقط، والمحذوف يبقى بالنسخة")
    check(B.status().get("ok") is True, "الحالة محفوظة")
    # التنظيف: آخر 30 + واحد لكل شهر
    pd = t / "prune"; pd.mkdir()
    base = datetime(2026, 1, 1)
    for i in range(120):
        (pd / f"{base + timedelta(days=i * 2):%Y%m%d_%H%M%S}.zip").write_bytes(b"")
    B._prune(pd)
    left = sorted(p.name for p in pd.glob("*.zip"))
    months = {n[:6] for n in left[:-30]}
    check(len(left) == 30 + len(months) and len(months) == len(set(n[:6] for n in left[:-30])), f"التنظيف: {len(left)}")
    # بلا Drive ولا إعداد ← فشل برسالة
    old = B.find_drive; B.find_drive = lambda: None
    st = B.run(None, data, orders) if B.target({})[0] is None else {"ok": False}
    B.find_drive = old
    check(not st["ok"], "بلا Google Drive: فشل برسالة")
    check(B.ENABLED is False, "معطّل بالاختبارات")

print(f"النسخة الاحتياطية: المشاكل: {len(bad)}")
sys.exit(1 if bad else 0)
