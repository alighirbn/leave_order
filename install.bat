@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ==== تثبيت نظام الأوامر والإجازات ====
where python >nul 2>nul && goto :have_python
if exist "wheels\python-3.14.10-amd64.exe" (
  echo بايثون غير مثبت. جارٍ تثبيته من مجلد wheels ...
  "wheels\python-3.14.10-amd64.exe" /passive PrependPath=1 Include_test=0
  echo.
  echo تم تثبيت بايثون. اغلق هذه النافذة وشغل install.bat مرة ثانية.
  pause
  exit /b 0
)
echo لم اجد بايثون. ثبت Python 3.14 64-bit مع خيار "Add python.exe to PATH" ثم شغل هذا الملف مرة ثانية.
pause
exit /b 1

:have_python
python --version
if exist "wheels\*.whl" (
  echo تثبيت المكتبات من مجلد wheels - بدون انترنت ...
  python -m pip install --no-index --find-links wheels -r requirements.txt || goto :fail
) else (
  echo تثبيت المكتبات من الانترنت ...
  python -m pip install -r requirements.txt || goto :fail
)
if not exist "models\whisper-small\model.bin" if not exist "C:\whisper-small\model.bin" echo تنبيه: موديل الصوت المحلي غير موجود. انسخ مجلد whisper-small الى models\ (الصوت عبر Google بكروم يعمل بدونه).
if not exist "data.json" echo تنبيه: data.json غير موجود. انسخه من الحاسبة القديمة (بيانات الموظفين).
echo ---- فحص النظام ----
python tests\run_all.py
echo.
echo تم التثبيت. للتشغيل: اضغط مرتين على start.bat
pause
exit /b 0

:fail
echo فشل تثبيت المكتبات. اذا كان مجلد wheels غير موجود تأكد من الانترنت.
pause
exit /b 1
