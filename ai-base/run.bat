@echo off
rem Double-click to start the app (no console window). Use run_debug.bat if nothing appears.
cd /d "%~dp0"
set "PYW="
for %%P in ("..\python3152" "python3152") do if not defined PYW if exist "%%~P\pythonw.exe" set "PYW=%%~P\pythonw.exe"
if defined PYW (
  start "" "%PYW%" main.py
  exit /b
)
where pythonw >nul 2>nul && (
  start "" pythonw main.py
  exit /b
)
echo Python was not found. Edit run.bat and point it at your python folder.
pause
