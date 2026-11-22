@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
rem python.exe at its real location first (a fresh Windows has a fake "python" that opens the Microsoft Store)
set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
if not exist "%PY%" set "PY=%ProgramFiles%\Python314\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" webapp.py
pause
