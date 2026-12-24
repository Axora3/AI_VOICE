@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\Start.ps1"
exit /b %errorlevel%
