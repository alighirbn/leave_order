# -*- coding: utf-8 -*-
"""اختصار «نظام الأوامر والإجازات» على سطح المكتب (يستدعيه install.bat).
بايثون بدل PowerShell/‏.lnk جاهز: يدعم الاسم العربي، ومجلد سطح المكتب المنقول إلى OneDrive، وأي مكان تثبيت."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "نظام الأوامر والإجازات"


def main():
    try:
        import win32com.client                      # pywin32 (يأتي مع pyttsx3)
    except ImportError:
        print("shortcut: pywin32 missing, skipped")
        return 1
    shell = win32com.client.Dispatch("WScript.Shell")
    desktop = Path(shell.SpecialFolders("Desktop"))
    lnk = shell.CreateShortcut(str(desktop / f"{NAME}.lnk"))
    lnk.TargetPath = str(ROOT / "start.bat")
    lnk.WorkingDirectory = str(ROOT)
    lnk.IconLocation = str(ROOT / "web" / "app.ico")
    lnk.Description = NAME
    lnk.Save()
    print("Desktop shortcut: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
