@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\uvicorn.exe" (echo Run INSTALL.cmd first. & exit /b 1)
if not exist "web\dist\index.html" (echo Run INSTALL.cmd first. & exit /b 1)
echo HIVE is starting at http://127.0.0.1:8765
".venv\Scripts\python.exe" -m uvicorn hive:app --host 127.0.0.1 --port 8765 --timeout-graceful-shutdown 10
