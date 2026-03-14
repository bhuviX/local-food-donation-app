$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$logsDir = Join-Path $projectRoot ".logs"
$runDir = Join-Path $projectRoot ".dbrun"
$dbConfig = Join-Path $projectRoot ".dbdata\my.ini"
$dbClient = Join-Path $projectRoot ".mariadb\mariadb-11.4.7-winx64\bin\mariadb.exe"
$dbServer = Join-Path $projectRoot ".mariadb\mariadb-11.4.7-winx64\bin\mysqld.exe"
$pythonExe = Join-Path $projectRoot ".venv\Scripts\python.exe"
$serveScript = Join-Path $projectRoot "serve.py"
$dbPidFile = Join-Path $runDir "mysqld.pid"
$flaskPidFile = Join-Path $runDir "flask.pid"
$flaskOut = Join-Path $logsDir "flask.out"
$flaskErr = Join-Path $logsDir "flask.err"

New-Item -ItemType Directory -Force -Path $logsDir, $runDir | Out-Null

function Test-DatabaseReady {
    try {
        & $dbClient --protocol=TCP --ssl=0 -h 127.0.0.1 -P 3306 -u root -plocalfood123 -e "SELECT 1;" *> $null
        return $LASTEXITCODE -eq 0
    } catch {
        return $false
    }
}

function Test-FlaskReady {
    try {
        $response = Invoke-WebRequest -Uri "http://127.0.0.1:5000" -UseBasicParsing -TimeoutSec 3
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

function Get-PortPid {
    param(
        [int]$Port
    )

    try {
        $connection = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop | Select-Object -First 1
        if ($connection) {
            return $connection.OwningProcess
        }
    } catch {
    }

    try {
        $line = netstat -ano | Select-String ":$Port" | Select-Object -First 1
        if ($line) {
            $parts = ($line.ToString() -replace "\s+", " ").Trim().Split(" ")
            return [int]$parts[-1]
        }
    } catch {
        return $null
    }

    return $null
}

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
} else {
    $existingDbPid = Get-PortPid -Port 3306
    if ($existingDbPid) {
        Set-Content -Path $dbPidFile -Value $existingDbPid
    }
}

$env:MYSQL_HOST = "127.0.0.1"
$env:MYSQL_PORT = "3306"
$env:MYSQL_USER = "root"
$env:MYSQL_PASSWORD = "localfood123"
$env:MYSQL_DATABASE = "local_food_donation_app"
$env:SECRET_KEY = "local-food-donation-secret"
$env:FLASK_RUN_HOST = "127.0.0.1"
$env:FLASK_RUN_PORT = "5000"

if (-not (Test-FlaskReady)) {
    $flaskProcess = Start-Process -FilePath $pythonExe `
        -ArgumentList "serve.py" `
        -WorkingDirectory $projectRoot `
        -RedirectStandardOutput $flaskOut `
        -RedirectStandardError $flaskErr `
        -PassThru `
        -WindowStyle Hidden

    Set-Content -Path $flaskPidFile -Value $flaskProcess.Id

    $flaskReady = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        if (Test-FlaskReady) {
            $flaskReady = $true
            break
        }
    }

    if (-not $flaskReady) {
        throw "Flask app did not start successfully."
    }
} else {
    $existingFlaskPid = Get-PortPid -Port 5000
    if ($existingFlaskPid) {
        Set-Content -Path $flaskPidFile -Value $existingFlaskPid
    }
}

Write-Host "Local Food Donation App is running."
Write-Host "URL: http://127.0.0.1:5000"
Write-Host "Admin login: admin@localfood.app / demo123"
