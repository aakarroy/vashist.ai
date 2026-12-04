param(
    [string]$InstallDir = ""
)

$ErrorActionPreference = "Stop"
$RepoUrl = "https://github.com/aakarroy/vashist.ai.git"
$DefaultDir = if (Test-Path "D:\") { "D:\vashist.ai" } else { Join-Path $HOME "vashist.ai" }

if ([string]::IsNullOrWhiteSpace($InstallDir)) {
    $entered = Read-Host "Install folder [$DefaultDir]"
    $InstallDir = if ([string]::IsNullOrWhiteSpace($entered)) { $DefaultDir } else { $entered.Trim() }
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Error "git is required. Install Git and re-run."
}
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "Python 3.12+ is required. Install Python and re-run."
}

if (Test-Path (Join-Path $InstallDir ".git")) {
    Write-Host "Updating existing repository in $InstallDir..."
    git -C $InstallDir pull --ff-only
} elseif (Test-Path $InstallDir) {
    Write-Host "Using existing directory $InstallDir..."
} else {
    $parent = Split-Path -Parent $InstallDir
    if ($parent -and -not (Test-Path $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    Write-Host "Cloning Vashist AI into $InstallDir..."
    git clone $RepoUrl $InstallDir
}

Set-Location $InstallDir
$VenvDir = Join-Path $InstallDir ".venv"
$VenvScripts = Join-Path $VenvDir "Scripts"
$VenvPython = Join-Path $VenvScripts "python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating virtual environment in $VenvDir..."
    python -m venv $VenvDir
}

Write-Host "Installing Python dependencies into $VenvDir..."
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r (Join-Path $InstallDir "requirements.txt")
& $VenvPython -m pip install -e $InstallDir

$UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ([string]::IsNullOrEmpty($UserPath)) { $UserPath = "" }
$PathEntries = $UserPath -split ";" | Where-Object { $_ -ne "" }
if ($PathEntries -notcontains $VenvScripts) {
    $NewUserPath = ($PathEntries + $VenvScripts) -join ";"
    [Environment]::SetEnvironmentVariable("Path", $NewUserPath, "User")
    Write-Host "Added $VenvScripts to your User PATH so 'vashist-ai' works from any PowerShell window."
}
if (($env:PATH -split ";") -notcontains $VenvScripts) {
    $env:PATH = "$VenvScripts;$env:PATH"
}

Write-Host "Launching Vashist AI setup..."
& (Join-Path $VenvScripts "vashist-ai.exe")
