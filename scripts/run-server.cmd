@echo off
cd /d "%~dp0.."
for /f "usebackq delims=" %%i in (`powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0find-python.ps1"`) do set "PY=%%i"
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
"%PY%" -m server.app
