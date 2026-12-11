@echo off
setlocal
cd /d "%~dp0"
if not defined HIVE_UV for /f "delims=" %%U in ('where uv 2^>nul') do if not defined HIVE_UV set "HIVE_UV=%%U"
if not defined HIVE_UV if exist "%USERPROFILE%\.local\bin\uv.exe" set "HIVE_UV=%USERPROFILE%\.local\bin\uv.exe"
if not defined HIVE_UV for /d %%P in ("%LOCALAPPDATA%\Programs\Python\Python*") do if exist "%%~fP\Scripts\uv.exe" set "HIVE_UV=%%~fP\Scripts\uv.exe"
if not defined HIVE_UV (echo Install uv and put it on PATH. & exit /b 1)
where npm >nul 2>&1 || (echo Install Node.js and put npm on PATH. & exit /b 1)
set "UV_CACHE_DIR=%CD%\.uv-cache"
set "UV_LINK_MODE=copy"
"%HIVE_UV%" sync --python 3.12 || exit /b 1
pushd web
if exist package-lock.json (
  call npm ci --cache ..\.npm-cache --no-audit --no-fund
) else (
  call npm install --cache ..\.npm-cache --no-audit --no-fund
)
if errorlevel 1 (popd & exit /b 1)
call npm run build
if errorlevel 1 (popd & exit /b 1)
popd
echo Installation complete. Run START-HIVE.cmd.
