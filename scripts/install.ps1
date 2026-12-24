# Installe AssettoServer Manager sous Windows, sans droits administrateur.
# Texte sans accents : Windows PowerShell 5.1 lirait mal ce fichier en UTF-8.
# Utilisation : powershell -ExecutionPolicy Bypass -File scripts\install.ps1 [-StartAtLogon] [-SkipPassword]
param(
    [switch]$StartAtLogon,
    [switch]$SkipPassword
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $root '.venv\Scripts\python.exe'

function Invoke-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Echec de la commande : $Program $Arguments" }
}

function Find-Python {
    $candidates = @(@('py', '-3'), @('python'), @('python3'))
    foreach ($candidate in $candidates) {
        $name = $candidate[0]
        if (-not (Get-Command $name -ErrorAction SilentlyContinue)) { continue }
        $extra = @($candidate | Select-Object -Skip 1)
        try {
            $path = & $name @extra -c 'import sys; print(sys.executable if sys.version_info >= (3, 11) else str())' 2>$null
            if ($LASTEXITCODE -eq 0 -and $path) { return [string]$path }
        } catch { continue }
    }
    return $null
}

function Install-Python {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw 'Python 3.11 ou plus est introuvable, et winget aussi. Installez Python depuis https://www.python.org/downloads/'
    }
    Write-Host 'Python 3.11 ou plus : absent, installation avec winget'
    Invoke-Checked 'winget' @('install', '--id', 'Python.Python.3.12', '--exact', '--scope', 'user', '--silent', '--accept-package-agreements', '--accept-source-agreements') | Out-Host
    # Le PATH de cette fenetre ne connait pas encore le nouveau Python.
    $installed = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
    if (Test-Path $installed) { return $installed }
    throw 'Python est installe. Rouvrez PowerShell, puis relancez ce script.'
}

$identity = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if ($identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Warning 'Ce script n''a pas besoin des droits administrateur.'
}

Push-Location $root
try {
    if (-not (Test-Path $venvPython)) {
        $python = Find-Python
        if (-not $python) { $python = Install-Python }
        Write-Host "Python : $python"
        Invoke-Checked $python @('-m', 'venv', '.venv')
    }
    Invoke-Checked $venvPython @('-m', 'pip', 'install', '--disable-pip-version-check', '-q', '-r', 'requirements.txt')
    if (-not $SkipPassword) {
        Invoke-Checked $venvPython @('-m', 'app', 'set-password', '--if-missing')
    }
    if ($StartAtLogon) {
        $user = "$env:USERDOMAIN\$env:USERNAME"
        $action = New-ScheduledTaskAction -Execute $venvPython -Argument '-m app' -WorkingDirectory $root
        $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
        $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero)
        Register-ScheduledTask -TaskName 'AssettoServer Manager' -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
        Write-Host 'Le panel demarrera a l''ouverture de votre session.'
    }
    Write-Host 'Installation terminee. Lancez le panel avec :'
    Write-Host '  powershell -ExecutionPolicy Bypass -File scripts\start.ps1'
} finally {
    Pop-Location
}
