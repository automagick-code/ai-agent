@echo off
rem Starts the app with a window that shows errors.
cd /d "%~dp0.."
set "PY=python"
if exist "python3152\python.exe" set "PY=python3152\python.exe"
"%PY%" main.py
echo.
echo The app has exited. Details are in logs\app.log
pause
