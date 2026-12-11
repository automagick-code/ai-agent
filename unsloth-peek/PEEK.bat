@echo off
setlocal
cd /d "%~dp0"
set "PY="
for %%P in ("..\python3152" "..\..\python3152" "..\..\..\python3152") do if not defined PY if exist "%%~fP\python.exe" set "PY=%%~fP\python.exe"
if not defined PY set "PY=python"
"%PY%" peek.py
pause
