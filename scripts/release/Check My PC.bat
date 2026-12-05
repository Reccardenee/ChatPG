@echo off
setlocal
title ChatPG - Check My PC
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\check-specs.ps1"
if errorlevel 1 pause
exit /b 0
