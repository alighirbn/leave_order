@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
echo ==== Installing: Orders and Leave System ====
rem python.exe at its real location first (a fresh Windows has a fake "python" that opens the Microsoft Store)
set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
if not exist "%PY%" set "PY=%ProgramFiles%\Python314\python.exe"
if not exist "%PY%" set "PY=python"
if /i not "%PY%"=="python" goto :have_python
where python >nul 2>nul && "%PY%" --version >nul 2>nul && goto :have_python
if exist "wheels\python-3.14.10-amd64.exe" (
  echo Python is not installed. Installing it from the wheels folder...
  "wheels\python-3.14.10-amd64.exe" /passive PrependPath=1 Include_test=0
  echo.
  echo Python installed. CLOSE this window and run install.bat again.
  pause
  exit /b 0
)
echo Python not found. Install Python 3.14 64-bit with "Add python.exe to PATH", then run this file again.
pause
exit /b 1

:have_python
"%PY%" --version
if exist "wheels\*.whl" (
  echo Installing libraries from the wheels folder - no internet needed...
  "%PY%" -m pip install --no-index --find-links wheels -r requirements.txt -q || goto :fail
) else (
  echo Installing libraries from the internet...
  "%PY%" -m pip install -r requirements.txt -q || goto :fail
)
echo Libraries: OK
if not exist "models\whisper-small\model.bin" if not exist "C:\whisper-small\model.bin" echo WARNING: local speech model missing. Copy the whisper-small folder into models\ (Google voice in Chrome works without it).
if not exist "data.json" echo WARNING: data.json missing. Copy it from the old computer (staff data).
echo Checking the system...
"%PY%" tests\run_all.py > install_log.txt 2>&1
if errorlevel 1 (
  echo System check: FAILED - open install_log.txt and send it.
  pause
  exit /b 1
)
echo System check: OK - all tests passed.
"%PY%" tools\make_shortcut.py
echo.
echo DONE. To start: double-click the desktop shortcut (or start.bat)
pause
exit /b 0

:fail
echo Installing libraries FAILED. If the wheels folder is missing, check the internet connection.
pause
exit /b 1
