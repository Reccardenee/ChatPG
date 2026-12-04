@echo off
setlocal
title ChatPG
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1"
echo.
echo ChatPG has stopped.
pause
