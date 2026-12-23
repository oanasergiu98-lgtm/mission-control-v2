# Silent, idempotent auto-start for Mission Control v2, ComfyUI Headless, and Antigravity
$ErrorActionPreference = 'SilentlyContinue'

$root = 'C:\Users\Sergiu98\.gemini\antigravity\scratch\mission-control-v2'
$pythonExe = Join-Path $root '.venv\Scripts\python.exe'
$logDir = Join-Path $root 'data'
$logFile = Join-Path $logDir 'autostart.log'
$comfyBat = 'C:\AI_Studio\ComfyUI\Start_ComfyUI_Headless.bat'
$agLink = 'C:\Users\Sergiu98\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Antigravity.lnk'

if (-not (Test-Path $logDir)) {
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null
}

function Write-Log([string]$Message) {
    $ts = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    Add-Content -Path $logFile -Value "[$ts] $Message" -Encoding UTF8
}

function Test-PortListening([int]$Port) {
    $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    return [bool]$conn
}

Write-Log '--- AutoStart check started ---'

# 1. Mission Control gRPC Orchestrator (:50051)
if (-not (Test-PortListening 50051)) {
    if (Test-Path $pythonExe) {
        Start-Process -FilePath $pythonExe `
            -ArgumentList '-m orchestrator.server' `
            -WorkingDirectory $root `
            -WindowStyle Hidden
        Write-Log 'Started gRPC server (:50051).'
    } else {
        Write-Log "ERROR: missing venv python at $pythonExe"
    }
} else {
    Write-Log 'gRPC server (:50051) already running.'
}

# 2. Mission Control Web AI API (:8080)
if (-not (Test-PortListening 8080)) {
    if (Test-Path $pythonExe) {
        Start-Process -FilePath $pythonExe `
            -ArgumentList '-m uvicorn web_api.app:app --host 0.0.0.0 --port 8080' `
            -WorkingDirectory $root `
            -WindowStyle Hidden
        Write-Log 'Started Web AI API (:8080).'
    } else {
        Write-Log "ERROR: missing venv python at $pythonExe"
    }
} else {
    Write-Log 'Web AI API (:8080) already running.'
}

# 3. ComfyUI Headless (:8188)
if (-not (Test-PortListening 8188)) {
    if (Test-Path $comfyBat) {
        Start-Process -FilePath $comfyBat `
            -WorkingDirectory 'C:\AI_Studio\ComfyUI' `
            -WindowStyle Hidden
        Write-Log 'Started ComfyUI Headless (:8188).'
    } else {
        Write-Log "SKIP: $comfyBat not found."
    }
} else {
    Write-Log 'ComfyUI (:8188) already running.'
}

# 4. Antigravity Desktop App
$agRunning = Get-Process -Name '*Antigravity*' -ErrorAction SilentlyContinue
if (-not $agRunning) {
    if (Test-Path $agLink) {
        Start-Process -FilePath $agLink
        Write-Log 'Started Antigravity desktop app.'
    } else {
        Write-Log "SKIP: $agLink not found."
    }
} else {
    Write-Log 'Antigravity already running.'
}

Write-Log '--- AutoStart check finished ---'
