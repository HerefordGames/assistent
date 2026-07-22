@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Starting Voice Assistant...
echo Voice: Ctrl+Alt+Space  ^|  Self-evolve: Ctrl+Alt+E
echo.
set OLLAMA_NUM_GPU=0
".venv\Scripts\python.exe" main.py
if errorlevel 1 (
    echo.
    echo Assistant stopped with an error or is already running.
    echo Use stop.bat to stop existing instance, or run as Administrator if hotkey fails.
)
pause
