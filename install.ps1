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
python -m pip install --quiet rich pydantic-settings python-dotenv
python (Join-Path $InstallDir "src\cli.py")
