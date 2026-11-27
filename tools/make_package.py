# -*- coding: utf-8 -*-
"""يبني dist/LeaveOrder.zip: النظام كاملاً للتثبيت على حاسبة أخرى بدون إنترنت
(البرنامج + wheels + مثبّت بايثون + موديلات الصوت + data.json وsettings.json).
بديل setup.exe: ويندوز 11 بـ Smart App Control يمنع أي exe غير موقّع، والـ zip + install.bat يعمل لأن بايثون موقّع.
الاستعمال: python tools/make_package.py"""
import sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "dist" / "LeaveOrder.zip"
SKIP_DIRS = {".git", "samples", "backups", "orders", "dist", "installer", "__pycache__", "certs", "logs"}
SKIP_FILES = {"install_log.txt", "CLAUDE.md", ".gitignore", "phone_token.txt", "gemini_key.txt"}
STORE = {".bin", ".onnx", ".whl", ".exe", ".jpg", ".docx", ".zip"}      # مضغوطة أصلاً: تُخزَّن بلا ضغط (أسرع)


def wanted(p):
    rel = p.relative_to(ROOT)
    if any(part in SKIP_DIRS for part in rel.parts[:-1]) or rel.parts[0] in SKIP_DIRS:
        return False
    n = p.name
    return not (n in SKIP_FILES or n.endswith((".pyc", ".xlsx", ".tmp")) or n.startswith("~$"))


def main():
    OUT.parent.mkdir(exist_ok=True)
    files = sorted(p for p in ROOT.rglob("*") if p.is_file() and wanted(p))
    total = 0
    with zipfile.ZipFile(OUT, "w", allowZip64=True) as z:
        for p in files:
            method = zipfile.ZIP_STORED if p.suffix.lower() in STORE else zipfile.ZIP_DEFLATED
            z.write(p, Path("leave_order") / p.relative_to(ROOT), compress_type=method)
            total += p.stat().st_size
    print(f"{len(files)} files, {total / 1e6:.0f} MB -> {OUT} ({OUT.stat().st_size / 1e6:.0f} MB)")
    for must in ("data.json", "settings.json", "install.bat", "start.bat", "models/whisper-small/model.bin",
                 "wheels/python-3.14.10-amd64.exe", "tools/make_shortcut.py"):
        if not (ROOT / must).exists():
            print("WARNING missing:", must)
    return 0


if __name__ == "__main__":
    sys.exit(main())
