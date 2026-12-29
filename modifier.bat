@echo off
chcp 65001 >nul
cd /d "%~dp0"
py compagnon.py || python compagnon.py
pause
