@echo off
rem Same as run.bat but keeps a console open so errors are visible.
cd /d "%~dp0"
set "PY="
for %%P in ("..\python3152" "python3152") do if not defined PY if exist "%%~P\python.exe" set "PY=%%~P\python.exe"
if not defined PY set "PY=python"
"%PY%" main.py
echo.
echo The app has exited. Details are in logs\app.log
pause
