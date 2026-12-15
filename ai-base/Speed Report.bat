@echo off
cd /d "%~dp0"
if exist "..\python3152\python.exe" ("..\python3152\python.exe" tools\report.py) else (python tools\report.py)
