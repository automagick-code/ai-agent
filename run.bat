@echo off
setlocal
cd /d "%~dp0"

if not exist "%~dp0python3152\pythonw.exe" (
    echo ERROR: Bundled Python was not found at python3152\pythonw.exe
    pause
    exit /b 1
)

start "" /b "%~dp0python3152\pythonw.exe" "%~dp0gui.py"
exit /b 0
