@echo off
setlocal
if not exist "%~dp0.venv\Scripts\python.exe" (
  echo Run INSTALL.cmd first.
  exit /b 1
)
"%~dp0.venv\Scripts\python.exe" "%~dp0recovery.py" %*
exit /b %ERRORLEVEL%
