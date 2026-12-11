@echo off
cd /d "%~dp0"
set "PY="
for %%P in ("..\python3152" "..\ai-base\python3152") do if not defined PY if exist "%%~P\python.exe" set "PY=%%~P\python.exe"
if not defined PY set "PY=python"
"%PY%" apply.py
echo.
pause
