# HIVE Factory Reset v1.0
# Reversible reset with database verification

$ErrorActionPreference = "Stop"

$Root = "C:\Users\jason\Desktop\FEED THE HIVE\HIVE"
$Data = Join-Path $Root "data"
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Recovery = Join-Path (Split-Path $Root) "HIVE-RECOVERY"
$Stamp = Get-Date -Format "yyyyMMdd-HHmmss-fff"
$Backup = Join-Path $Recovery "data-$Stamp"

Clear-Host

Write-Host "========================================" -ForegroundColor Yellow
Write-Host "         HIVE FACTORY RESET"
Write-Host "========================================" -ForegroundColor Yellow

if (!(Test-Path "$Root\storage.py") -or !(Test-Path $Python)) {
    throw "HIVE installation could not be verified."
}

if (!(Test-Path -LiteralPath $Data -PathType Container)) {
    throw "HIVE data directory does not exist."
}

foreach ($Path in @($Root, $Data, $Recovery)) {
    if (Test-Path -LiteralPath $Path) {
        if ((Get-Item -LiteralPath $Path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "Unsafe junction or symbolic link: $Path"
        }
    }
}

$Listener = Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue

if ($Listener) {
    Write-Host "HIVE is still running." -ForegroundColor Red
    Write-Host "Stop HIVE with Ctrl+C and run this script again."
    exit 1
}

$LockPath = Join-Path $Data "worker.lock"

if (Test-Path -LiteralPath $LockPath) {
    try {
        $Lock = [System.IO.File]::Open(
            $LockPath,
            [System.IO.FileMode]::Open,
            [System.IO.FileAccess]::ReadWrite,
            [System.IO.FileShare]::None
        )
        $Lock.Dispose()
    }
    catch {
        throw "HIVE worker lock is still active. Stop HIVE first."
    }
}

$Size = (Get-ChildItem -LiteralPath $Data -File -Recurse |
    Measure-Object -Property Length -Sum).Sum

Write-Host ""
Write-Host "Data size: $([math]::Round($Size / 1GB, 2)) GB"
Write-Host "Source:    $Data"
Write-Host "Recovery:  $Backup"
Write-Host ""
Write-Host "Original external resources will NOT be deleted." -ForegroundColor Green
Write-Host "Keep HIVE stopped until the reset finishes."

$Confirm = Read-Host "Type RESET HIVE to continue"

if ($Confirm -cne "RESET HIVE") {
    Write-Host "Reset cancelled."
    exit 0
}

New-Item -ItemType Directory -Path $Recovery -Force | Out-Null

$Archived = $false

try {
    Write-Host "[1/4] Archiving existing data..." -ForegroundColor Cyan

    Move-Item -LiteralPath $Data -Destination $Backup
    $Archived = $true

    Write-Host "[2/4] Creating fresh data directory..." -ForegroundColor Cyan

    New-Item -ItemType Directory -Path $Data | Out-Null

    Write-Host "[3/4] Initializing database..." -ForegroundColor Cyan

    Push-Location $Root

    try {
        & $Python -c "from pathlib import Path; from storage import Library; Library(Path('data').resolve()).initialize()"

        if ($LASTEXITCODE -ne 0) {
            throw "Database initialization failed."
        }

        Write-Host "[4/4] Verifying database..." -ForegroundColor Cyan

        & $Python -c "import sqlite3; c=sqlite3.connect('data/hive.sqlite3'); integrity=c.execute('PRAGMA integrity_check').fetchone()[0]; counts={t:c.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('resources','events','search')}; print('Integrity:',integrity); print('Counts:',counts); c.close(); raise SystemExit(0 if integrity=='ok' and not any(counts.values()) else 1)"

        if ($LASTEXITCODE -ne 0) {
            throw "Fresh database verification failed."
        }
    }
    finally {
        Pop-Location
    }

    Write-Host ""
    Write-Host "RESET SUCCESSFUL" -ForegroundColor Green
    Write-Host "Fresh database initialized and verified."
    Write-Host "Previous data preserved at:"
    Write-Host $Backup -ForegroundColor Yellow
    Write-Host ""
    Write-Host "Start HIVE using START-HIVE.cmd"
}
catch {
    Write-Host "RESET FAILED: $_" -ForegroundColor Red

    if ($Archived) {
        if (Test-Path -LiteralPath $Data) {
            Move-Item -LiteralPath $Data -Destination (Join-Path $Recovery "failed-reset-$Stamp")
        }

        Move-Item -LiteralPath $Backup -Destination $Data

        Write-Host "Previous data directory restored." -ForegroundColor Yellow
    }

    exit 1
}
