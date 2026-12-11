@echo off
powershell.exe -NoProfile -File "%~dp0RESET-HIVE.PS1" %*
exit /b %ERRORLEVEL%
