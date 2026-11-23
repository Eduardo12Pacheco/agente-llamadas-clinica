# Install the clinic-voice onedir bundle from a GitHub release (T22, S54).
#
#   .\install.ps1 [-Version VERSION] [-BaseUrl URL] [-Check] [-Uninstall]
#
# The environment variables CLINIC_INSTALL_DIR and CLINIC_BIN_DIR exist for
# portable installs and for the local end-to-end test.
[CmdletBinding()]
param(
    [string]$Version = $(if ($env:CLINIC_VERSION) { $env:CLINIC_VERSION } else { "0.1.0" }),
    [string]$BaseUrl = "",
    [switch]$Check,
    [switch]$Uninstall,
    [switch]$Help
)

$ErrorActionPreference = "Stop"
$RepoSlug = "Eduardo12Pacheco/agente-llamadas-clinica"
$InstallDir = if ($env:CLINIC_INSTALL_DIR) {
    $env:CLINIC_INSTALL_DIR
} else {
    Join-Path $env:LOCALAPPDATA "agente-llamadas-clinica"
}
$BinDir = if ($env:CLINIC_BIN_DIR) {
    $env:CLINIC_BIN_DIR
} else {
    Join-Path $env:LOCALAPPDATA "Programs\clinic-voice\bin"
}
$Launcher = Join-Path $BinDir "clinic-voice.cmd"
$Current = Join-Path $InstallDir "current"

function Show-Usage {
    Write-Host @"
Usage: .\install.ps1 [options]

  -Version VERSION   release version to install (default: 0.1.0)
  -BaseUrl URL       release directory base URL (overrides GitHub releases)
  -Check             only verify prerequisites; install nothing
  -Uninstall         remove a previous installation
  -Help              show this help

Environment: CLINIC_INSTALL_DIR (data dir), CLINIC_BIN_DIR (launcher dir).
"@
}

function Get-Platform {
    if ($env:OS -ne "Windows_NT") {
        Write-Error "install: unsupported operating system; use install.sh on Linux/macOS"
        exit 2
    }
    if (-not [Environment]::Is64BitOperatingSystem) {
        Write-Error "install: unsupported architecture; only windows-x64 is published"
        exit 2
    }
    return "windows-x64"
}

function Test-Prerequisites {
    $ok = $true
    $platform = Get-Platform
    $asset = "clinic-voice-$Version-$platform.zip"
    foreach ($command in @("Invoke-WebRequest", "Expand-Archive", "Get-FileHash")) {
        if (-not (Get-Command $command -ErrorAction SilentlyContinue)) {
            Write-Host "install: missing prerequisite: $command" -ForegroundColor Red
            $ok = $false
        }
    }
    try {
        New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
    } catch {
        Write-Host "install: install directory is not writable: $InstallDir" -ForegroundColor Red
        $ok = $false
    }
    if (-not $ok) { exit 1 }
    Write-Host "install: prerequisites ok (platform $platform, asset $asset)"
    return $asset
}

if ($Help) {
    Show-Usage
    exit 0
}

$Asset = Test-Prerequisites

if ($Check) {
    exit 0
}

if ($Uninstall) {
    if (Test-Path $Launcher) { Remove-Item -Force $Launcher }
    if (Test-Path $InstallDir) { Remove-Item -Recurse -Force $InstallDir }
    Write-Host "install: clinic-voice removed from $InstallDir"
    exit 0
}

if (-not $BaseUrl) {
    $BaseUrl = "https://github.com/$RepoSlug/releases/download/v$Version"
}
$BaseUrl = $BaseUrl.TrimEnd("/")
$Target = Join-Path $InstallDir "versions\$Version"

if ((Test-Path (Join-Path $Target "clinic-voice.exe")) -and (Test-Path $Current)) {
    $resolved = (Get-Item $Current).Target
    if ($resolved -and ((Resolve-Path $resolved).Path -eq (Resolve-Path $Target).Path)) {
        Write-Host "install: clinic-voice $Version ya instalado en $InstallDir"
        exit 0
    }
}

$Work = Join-Path $env:TEMP ("clinic-voice-install-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $Work | Out-Null
try {
    $archive = Join-Path $Work $Asset
    $sums = Join-Path $Work "SHA256SUMS"
    Write-Host "install: downloading $Asset"
    Invoke-WebRequest -UseBasicParsing -Uri "$BaseUrl/$Asset" -OutFile $archive
    Invoke-WebRequest -UseBasicParsing -Uri "$BaseUrl/SHA256SUMS" -OutFile $sums

    $expected = $null
    foreach ($line in Get-Content $sums) {
        $parts = $line.Trim() -split '\s+', 2
        if ($parts.Count -eq 2 -and $parts[1].TrimStart("*") -eq $Asset) {
            $expected = $parts[0].ToLowerInvariant()
            break
        }
    }
    if (-not $expected) {
        throw "install: SHA256SUMS does not list $Asset"
    }
    $actual = (Get-FileHash -Algorithm SHA256 -Path $archive).Hash.ToLowerInvariant()
    if ($expected -ne $actual) {
        throw "install: checksum mismatch for $Asset (expected $expected, actual $actual)"
    }

    $staging = Join-Path $Work "extract"
    Expand-Archive -Path $archive -DestinationPath $staging -Force
    $payload = Join-Path $staging "clinic-voice"
    if (-not (Test-Path (Join-Path $payload "clinic-voice.exe"))) {
        if (Test-Path (Join-Path $staging "clinic-voice.exe")) {
            $payload = $staging
        } else {
            throw "install: the archive does not contain clinic-voice.exe"
        }
    }

    New-Item -ItemType Directory -Force -Path (Join-Path $InstallDir "versions") | Out-Null
    New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
    if (Test-Path $Target) { Remove-Item -Recurse -Force $Target }
    Move-Item -Path $payload -Destination $Target

    $temporary = "$Current.tmp"
    if (Test-Path $temporary) { Remove-Item -Recurse -Force $temporary }
    New-Item -ItemType Junction -Path $temporary -Target $Target | Out-Null
    if (Test-Path $Current) { Remove-Item -Recurse -Force $Current }
    Move-Item -Path $temporary -Destination $Current

    $launcherBody = "@echo off`r`n`"$Current\clinic-voice.exe`" %*`r`n"
    Set-Content -Path $Launcher -Value $launcherBody -Encoding ASCII

    Write-Host "install: clinic-voice $Version installed at $Target"
    Write-Host "install: launcher $Launcher"
    $pathEntries = $env:PATH -split ';'
    if ($pathEntries -notcontains $BinDir) {
        Write-Host "install: add $BinDir to PATH to run clinic-voice from any directory"
    }
} finally {
    Remove-Item -Recurse -Force $Work -ErrorAction SilentlyContinue
}
