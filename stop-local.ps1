$ErrorActionPreference = "SilentlyContinue"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$runDir = Join-Path $projectRoot ".dbrun"
$dbPidFile = Join-Path $runDir "mysqld.pid"
$flaskPidFile = Join-Path $runDir "flask.pid"

function Stop-TrackedProcess {
    param(
        [string]$PidFile
    )

    if (Test-Path $PidFile) {
        $pidValue = Get-Content $PidFile | Select-Object -First 1
        if ($pidValue) {
            $process = Get-Process -Id ([int]$pidValue)
            if ($process) {
                Stop-Process -Id $process.Id -Force
            }
        }
        Remove-Item $PidFile -Force
    }
}

Stop-TrackedProcess -PidFile $flaskPidFile
Stop-TrackedProcess -PidFile $dbPidFile

Write-Host "Local Food Donation App processes stopped."
