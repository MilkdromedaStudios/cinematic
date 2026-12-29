@echo off
rem Double-click to install.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
set rc=%errorlevel%
if not "%rc%"=="0" echo Installation failed.
if not defined CI pause
exit /b %rc%
