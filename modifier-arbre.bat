@echo off
chcp 65001 >nul
cd /d "%~dp0"
py atelier.py %* || python atelier.py %*
pause
