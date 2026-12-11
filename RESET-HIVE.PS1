$ErrorActionPreference = "Stop"
$Python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
& $Python (Join-Path $PSScriptRoot "recovery.py") @args
exit $LASTEXITCODE
