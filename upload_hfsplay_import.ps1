#!/usr/bin/env pwsh
<#
.SYNOPSIS
    Upload HFSPlay CSV to romsrepository and monitor import progress

.DESCRIPTION
    Activates the fetchimagers environment and runs upload_and_monitor_hfsplay_import.py
    to upload the generated CSV file and monitor the async import job.

.PARAMETER CsvFile
    Path to CSV file (default: info_from_hfsplay.csv)

.PARAMETER Server
    Server URL (default: https://emuladores.pythonanywhere.com)

.PARAMETER DryRun
    Don't update database, just preview

.PARAMETER Limit
    Max rows to process

.PARAMETER PollInterval
    Seconds between status polls (default: 5)

.PARAMETER MaxWait
    Max seconds to wait for completion (default: 28800 = 8 hours)

.EXAMPLE
    ./upload_hfsplay_import.ps1
    # Uploads info_from_hfsplay.csv and monitors

    ./upload_hfsplay_import.ps1 -DryRun -Limit 100
    # Test import with first 100 rows

    ./upload_hfsplay_import.ps1 -PollInterval 10 -MaxWait 3600
    # Custom polling: check every 10 seconds, timeout after 1 hour
#>

param(
    [string]$CsvFile = "info_from_hfsplay.csv",
    [string]$Server = "https://emuladores.pythonanywhere.com",
    [switch]$DryRun,
    [int]$Limit,
    [int]$PollInterval = 5,
    [int]$MaxWait = 28800
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

# Construct Python arguments
$pyArgs = @($CsvFile, "--server", $Server)

if ($DryRun) {
    $pyArgs += "--dry-run"
}

if ($Limit -gt 0) {
    $pyArgs += "--limit", $Limit.ToString()
}

if ($PollInterval -gt 0) {
    $pyArgs += "--poll-interval", $PollInterval.ToString()
}

if ($MaxWait -gt 0) {
    $pyArgs += "--max-wait", $MaxWait.ToString()
}

# Check if venv exists
$venvPath = Join-Path $ScriptDir ".venv"
$activateScript = Join-Path $venvPath "Scripts\Activate.ps1"

if (-not (Test-Path $activateScript)) {
    Write-Host "[ERROR] Virtual environment not found at $venvPath"
    Write-Host "Please ensure .venv is set up in $ScriptDir"
    exit 1
}

Write-Host "[INFO] Activating virtual environment..."
& $activateScript

Write-Host "[INFO] Running upload and monitor script..."
Write-Host ""

$scriptPath = Join-Path $ScriptDir "upload_and_monitor_hfsplay_import.py"
& python $scriptPath @pyArgs

$exitCode = $LASTEXITCODE
exit $exitCode
