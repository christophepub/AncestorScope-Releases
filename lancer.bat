@echo off
chcp 65001 >nul
cd /d "%~dp0"
py disque.py || python disque.py
pause
