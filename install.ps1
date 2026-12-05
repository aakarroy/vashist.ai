param(
    [string]$InstallDir = ""
)

$ErrorActionPreference = "Stop"
$RepoUrl = "https://github.com/aakarroy/vashist.ai.git"

function Prompt-Recovery {
    param([string]$Message, [bool]$AllowChange = $true)
    Write-Host ""
    Write-Host "[ERROR] $Message" -ForegroundColor Red
    while ($true) {
        $opts = if ($AllowChange) { "[R]etry / [C]hange folder / [A]bort" } else { "[R]etry / [A]bort" }
        $ans = (Read-Host "Choose an action ($opts)").Trim().ToUpperInvariant()
        if ($ans -eq "R" -or $ans -eq "A") { return [string]$ans }
        if ($AllowChange -and $ans -eq "C") { return [string]"C" }
    }
}

function Prompt-InstallDir {
    $remoteUrl = $null
    if (Test-Path ".\pyproject.toml") {
        $remoteUrl = (git remote get-url origin 2>$null)
        $global:LASTEXITCODE = 0
    }
    $inRepo = (Test-Path ".\pyproject.toml") -and ($remoteUrl -match "vashist\.ai")
    $defaultDir = if ($inRepo) { (Get-Location).Path } elseif (Test-Path "D:\") { "D:\vashist.ai" } else { Join-Path $HOME "vashist.ai" }
    $entered = Read-Host "Install folder [$defaultDir]"
    if ([string]::IsNullOrWhiteSpace($entered)) { return [string]$defaultDir }
    return [string]$entered.Trim()
}

function Ensure-RepoReady {
    param([string]$TargetDir)
    while ($true) {
        try {
            $gitDir = Join-Path $TargetDir ".git"
            if (Test-Path $gitDir) {
                $remote = (git -C $TargetDir remote get-url origin 2>$null)
                $global:LASTEXITCODE = 0
                if ($remote -and ($remote -notmatch "vashist\.ai")) {
                    throw "Existing git repository at '$TargetDir' points to '$remote', not vashist.ai."
                }
                Write-Host "Updating existing repository in $TargetDir..."
                git -C $TargetDir pull --ff-only | Out-Host
                if ($LASTEXITCODE -ne 0) { throw "git pull exited with code $LASTEXITCODE." }
            } elseif (Test-Path $TargetDir) {
                $entries = @(Get-ChildItem -Force -Path $TargetDir)
                if ($entries.Count -eq 0) {
                    Write-Host "Cloning Vashist AI into empty folder $TargetDir..."
                    git clone $RepoUrl $TargetDir | Out-Host
                    if ($LASTEXITCODE -ne 0) { throw "git clone exited with code $LASTEXITCODE." }
                } elseif (Test-Path (Join-Path $TargetDir "pyproject.toml")) {
                    Write-Host "Using existing Vashist AI directory $TargetDir..."
                } else {
                    throw "Directory '$TargetDir' already exists and is non-empty."
                }
            } else {
                $parent = Split-Path -Parent $TargetDir
                if ($parent -and -not (Test-Path $parent)) {
                    $null = New-Item -ItemType Directory -Path $parent -Force
                }
                Write-Host "Cloning Vashist AI into $TargetDir..."
                git clone $RepoUrl $TargetDir | Out-Host
                if ($LASTEXITCODE -ne 0) { throw "git clone exited with code $LASTEXITCODE." }
            }

            if (-not (Test-Path $TargetDir)) {
                throw "Target folder '$TargetDir' still does not exist after clone."
            }
            return [string]$TargetDir
        } catch {
            $choice = Prompt-Recovery -Message $_.Exception.Message -AllowChange $true
            if ($choice -eq "A") { throw "Installation aborted by user." }
            if ($choice -eq "C") { $TargetDir = Prompt-InstallDir }
        }
    }
}

function Invoke-StepWithRetry {
    param([string]$Description, [scriptblock]$Action)
    while ($true) {
        try {
            Write-Host $Description -ForegroundColor Cyan
            $global:LASTEXITCODE = 0
            & $Action
            if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) {
                throw "Command exited with code $LASTEXITCODE."
            }
            return
        } catch {
            $choice = Prompt-Recovery -Message "$Description failed: $($_.Exception.Message)" -AllowChange $false
            if ($choice -eq "A") { throw "Installation aborted by user." }
        }
    }
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Error "git is required. Install Git and re-run."
}
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "Python 3.12+ is required. Install Python and re-run."
}

if ([string]::IsNullOrWhiteSpace($InstallDir)) {
    [string]$InstallDir = Prompt-InstallDir
}
[string]$InstallDir = Ensure-RepoReady -TargetDir $InstallDir

if (-not (Test-Path $InstallDir)) {
    throw "Cannot enter missing directory '$InstallDir'."
}
Set-Location $InstallDir

$VenvDir = Join-Path $InstallDir ".venv"
$VenvScripts = Join-Path $VenvDir "Scripts"
$VenvPython = Join-Path $VenvScripts "python.exe"

if (-not (Test-Path $VenvPython)) {
    Invoke-StepWithRetry -Description "Creating virtual environment in $VenvDir..." -Action {
        python -m venv $VenvDir
    }
}

Invoke-StepWithRetry -Description "Upgrading pip in $VenvDir..." -Action {
    & $VenvPython -m pip install --upgrade pip
}
Invoke-StepWithRetry -Description "Installing Python requirements into $VenvDir..." -Action {
    & $VenvPython -m pip install -r (Join-Path $InstallDir "requirements.txt")
}
Invoke-StepWithRetry -Description "Installing vashist-ai CLI in editable mode..." -Action {
    & $VenvPython -m pip install -e $InstallDir
}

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

Invoke-StepWithRetry -Description "Launching Vashist AI setup..." -Action {
    & (Join-Path $VenvScripts "vashist-ai.exe")
}
