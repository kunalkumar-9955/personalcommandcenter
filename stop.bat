@echo off
setlocal
title Stopping Project Command Center
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop-servers.ps1"
if errorlevel 1 (
    echo [ERROR] Failed to stop servers cleanly.
    pause
)
endlocal
