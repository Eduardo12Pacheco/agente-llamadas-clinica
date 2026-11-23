# Smoke-test a PyInstaller onedir bundle on Windows (T22, S53).
# Usage: packaging/smoke.ps1 -BundleDir dist\clinic-voice
param(
    [string]$BundleDir = "dist\clinic-voice",
    [int]$Port = 22005
)

$ErrorActionPreference = "Stop"
$bin = Join-Path $BundleDir "clinic-voice.exe"
if (-not (Test-Path $bin)) {
    Write-Error "smoke: no executable at $bin"
    exit 2
}

$work = Join-Path $env:TEMP ("clinic-voice-smoke-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $work | Out-Null
$env:CLINIC_HOME = Join-Path $work "home"
New-Item -ItemType Directory -Force -Path $env:CLINIC_HOME | Out-Null

$process = $null
try {
    Write-Host "smoke: version"
    & $bin version
    if ($LASTEXITCODE -ne 0) { throw "version failed" }

    Write-Host "smoke: doctor --offline"
    & $bin doctor --offline
    if ($LASTEXITCODE -ne 0) { throw "doctor failed" }

    Write-Host "smoke: chat --demo"
    $chatLog = Join-Path $work "chat.log"
    & $bin chat --demo *> $chatLog
    if ($LASTEXITCODE -ne 0) { throw "chat --demo failed" }
    if (-not (Select-String -Path $chatLog -SimpleMatch "Listo. Su cita quedó agendada" -Quiet)) {
        throw "chat --demo did not book the appointment"
    }

    Write-Host "smoke: serve --demo"
    $serveLog = Join-Path $work "serve.log"
    $process = Start-Process -FilePath $bin `
        -ArgumentList @("serve", "--demo", "--port", "$Port", "--no-open") `
        -PassThru -RedirectStandardOutput $serveLog -RedirectStandardError "$serveLog.err" `
        -NoNewWindow
    $healthy = $false
    for ($i = 0; $i -lt 120; $i++) {
        try {
            $response = Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 `
                -Uri "http://127.0.0.1:$Port/api/v1/health"
            if ($response.StatusCode -eq 200) { $healthy = $true; break }
        } catch {
            if ($process.HasExited) { throw "serve exited before becoming healthy" }
            Start-Sleep -Milliseconds 500
        }
    }
    if (-not $healthy) { throw "serve did not become healthy" }
    $index = Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 -Uri "http://127.0.0.1:$Port/"
    if ($index.Content -notmatch "Ceibo Console") { throw "UI index not served" }

    Write-Host "smoke: ok"
} finally {
    if ($process -and -not $process.HasExited) {
        Stop-Process -Id $process.Id -Force
    }
    Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
}
