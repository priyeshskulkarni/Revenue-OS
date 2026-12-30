@echo off
title Revenue_OS — Local Web Server (127.0.0.1:8788)
cd /d "%~dp0"
python -m revenue_os.server
pause
