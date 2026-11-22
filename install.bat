@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ==== تثبيت نظام الأوامر والإجازات ====
where python >nul 2>nul || (echo لم اجد بايثون. ثبت Python 3.14 64-bit مع خيار "Add python.exe to PATH" ثم شغل هذا الملف مرة ثانية. & pause & exit /b 1)
python --version
python -m pip install --upgrade pip
python -m pip install -r requirements.txt || (echo فشل تثبيت المكتبات. تأكد من الانترنت واعد المحاولة. & pause & exit /b 1)
if not exist "models\whisper-small\model.bin" if not exist "C:\whisper-small\model.bin" echo تنبيه: موديل الصوت المحلي غير موجود. انسخ مجلد whisper-small الى models\ (الصوت عبر Google بكروم يعمل بدونه).
if not exist "data.json" echo تنبيه: data.json غير موجود. انسخه من الحاسبة القديمة (بيانات الموظفين).
echo ---- فحص النظام ----
python tests\run_all.py
echo.
echo تم التثبيت. للتشغيل: اضغط مرتين على start.bat
pause
