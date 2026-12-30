@echo off
title Revenue_OS — Automated Multi-Agent AI Office
cd /d "%~dp0"
if exist "%~dp0Revenue_OS.exe" (
    start "" "%~dp0Revenue_OS.exe"
) else (
    python -m revenue_os.desktop
)
