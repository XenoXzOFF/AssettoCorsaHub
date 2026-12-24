# Lance le panel sous Windows. Option : -Simulation
param([switch]$Simulation)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    throw 'Installez d''abord le panel : powershell -ExecutionPolicy Bypass -File scripts\install.ps1'
}
$previous = $env:ASM_SIMULATION
Push-Location $root
try {
    if ($Simulation) {
        $env:ASM_SIMULATION = '1'
        & $python -m app set-password --if-missing
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    & $python -m app
    exit $LASTEXITCODE
} finally {
    $env:ASM_SIMULATION = $previous
    Pop-Location
}
