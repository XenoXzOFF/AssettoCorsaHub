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
    }
    & $python -m app --supervise
    exit $LASTEXITCODE
} finally {
    $env:ASM_SIMULATION = $previous
    Pop-Location
}
