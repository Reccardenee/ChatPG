@echo off
setlocal
title ChatPG Setup
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup.ps1"
if errorlevel 1 goto failed
echo.
echo Setup finished. Double-click "Start ChatPG.bat" to play.
pause
exit /b 0
:failed
echo.
echo Setup did not finish. Read the message above, fix the problem and try again.
pause
exit /b 1
