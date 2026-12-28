@echo off
chcp 65001 >nul
cd /d "%~dp0"
setlocal
py -3 -c "import sys; assert sys.version_info >= (3,9)" >nul 2>nul
if not errorlevel 1 (
    py -3 bot.py %*
) else (
    python bot.py %*
)
pause
