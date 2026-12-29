@echo off
rem Run the engine. Double-click to paste scene code, or drop a .cine file on this icon.
if exist "%~dp0.venv\Scripts\python.exe" goto run
echo Run install.bat first.
if not defined CI pause
exit /b 1
:run
set "PYTHONPATH=%~dp0;%PYTHONPATH%"
"%~dp0.venv\Scripts\python.exe" -m cine %*
set "rc=%errorlevel%"
if defined CI exit /b %rc%
rem keep the window open after a double-click or a dropped file
if "%~1"=="" pause
if "%~2"=="" if not "%~1"=="" if exist "%~1" if "%~1"=="%~f1" pause
exit /b %rc%
