$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$runDir = Join-Path $projectRoot ".dbrun"
$dbConfig = Join-Path $projectRoot ".dbdata\my.ini"
$dbClient = Join-Path $projectRoot ".mariadb\mariadb-11.4.7-winx64\bin\mariadb.exe"
$dbServer = Join-Path $projectRoot ".mariadb\mariadb-11.4.7-winx64\bin\mysqld.exe"
$pythonExe = Join-Path $projectRoot ".venv\Scripts\python.exe"
$seedScript = Join-Path $projectRoot "seed_demo.py"
$dbPidFile = Join-Path $runDir "mysqld.pid"

New-Item -ItemType Directory -Force -Path $runDir | Out-Null

function Test-DatabaseReady {
    try {
        & $dbClient --protocol=TCP --ssl=0 -h 127.0.0.1 -P 3306 -u root -plocalfood123 -e "SELECT 1;" *> $null
        return $LASTEXITCODE -eq 0
    } catch {
        return $false
    }
}

if (-not $env:DB_PROVIDER -and -not $env:DATABASE_URL -and -not $env:SUPABASE_DB_URL -and -not $env:POSTGRES_HOST) {
    if (-not (Test-DatabaseReady)) {
        $dbProcess = Start-Process -FilePath $dbServer `
            -ArgumentList "--defaults-file=$dbConfig" `
            -WorkingDirectory $projectRoot `
            -PassThru `
            -WindowStyle Hidden

        Set-Content -Path $dbPidFile -Value $dbProcess.Id

        $dbReady = $false
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Seconds 1
            if (Test-DatabaseReady) {
                $dbReady = $true
                break
            }
        }

        if (-not $dbReady) {
            throw "MariaDB did not start successfully."
        }
    }

    $env:MYSQL_HOST = "127.0.0.1"
    $env:MYSQL_PORT = "3306"
    $env:MYSQL_USER = "root"
    $env:MYSQL_PASSWORD = "localfood123"
    $env:MYSQL_DATABASE = "local_food_donation_app"
}

& $pythonExe $seedScript
