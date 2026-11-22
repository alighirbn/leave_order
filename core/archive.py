# -*- coding: utf-8 -*-
"""حذف كتب من الأرشيف = نقلها إلى مجلد احتياطي (لا حذف نهائي).

الكتاب يُنقل من orders/ إلى backups/orders_YYYYMMDD_HHMMSS/، وسطوره في سجلات الأرشيف
(archive.csv و archive_orders.csv و archive.jsonl) تُنقل معه، فلا يبقى اسمه في الأرشيف.
للاسترجاع: انقل الملفات من المجلد الاحتياطي إلى orders/ وألصق سطور السجلات في آخر سجلات orders/."""
import shutil, threading
from datetime import datetime
from pathlib import Path

from core.paths import BACKUPS, OUTPUT

LOGS = ("archive.csv", "archive_orders.csv", "archive.jsonl")
LOCK = threading.Lock()


def _docs(folder):
    return sorted(p.name for p in folder.glob("*.docx") if p.is_file() and not p.name.startswith("~$"))


def remove(names=None, folder=None, backups=None):
    """names: أسماء الملفات، أو None = كل الأرشيف. يرجع (عدد المنقول، المجلد الاحتياطي، [أسماء تعذر نقلها])."""
    folder, backups = Path(folder or OUTPUT), Path(backups or BACKUPS)
    if not folder.exists():
        return 0, None, []
    with LOCK:
        all_docs = _docs(folder)
        wanted = all_docs if names is None else [n for n in names if n in set(all_docs)]
        if not wanted:
            return 0, None, []
        dest = backups / f"orders_{datetime.now():%Y%m%d_%H%M%S_%f}"
        dest.mkdir(parents=True, exist_ok=True)
        moved, failed = [], []
        for n in wanted:
            try:
                shutil.move(str(folder / n), str(dest / n))
                moved.append(n)
            except OSError:                       # مفتوح في Word غالباً
                failed.append(n)
        gone = set(moved)
        for log in LOGS:
            src = folder / log
            if not src.exists() or not gone:
                continue
            enc = "utf-8-sig" if log.endswith(".csv") else "utf-8"
            lines = src.read_text(encoding=enc).splitlines(keepends=True)
            head = lines[:1] if log.endswith(".csv") else []
            body = lines[len(head):]
            out = [ln for ln in body if any(n in ln for n in gone)]
            if not out:
                continue
            keep = [ln for ln in body if ln not in out]
            (dest / log).write_text("".join(head + out), encoding=enc)
            src.write_text("".join(head + keep), encoding=enc)
        if not moved:
            shutil.rmtree(dest, ignore_errors=True)
            dest = None
        return len(moved), dest, failed
