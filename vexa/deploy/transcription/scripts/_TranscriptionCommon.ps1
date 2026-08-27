<#
Shared config/helpers for the transcription-service watchdog (Watch-TranscriptionService.ps1).
Dot-sourced by it, never run directly.

Mirrors the pattern proven out for the notes-generation tunnel watchdog
(custom-backend/notes-generation/scripts/_TunnelCommon.ps1 + Watch-NotesTunnel.ps1): verify
liveness with a REAL external check (an HTTP round-trip through the actual port meeting-api
talks to), not by trusting `docker ps` state alone — a container can be "Up" while its app
inside has wedged. Self-heal by re-running `docker compose up -d` against the exact compose
file + working directory that were used to originally stand the stack up, so restart uses the
same image/env/volumes, then re-verify before declaring success.

Why this exists at all: the transcription-worker + transcription-api containers both exited
cleanly (code 0) on 2026-08-14 and nobody noticed for 3 days — they carry `restart:
unless-stopped`, which does NOT bring a stack back after `docker compose down` or a Docker
Desktop restart that tears the project down; only a fresh `up -d` does. This closes that gap.
#>

$Script:ComposeDir      = "C:\Users\Harshada.Pohane\vexa\deploy\transcription"
$Script:ComposeFile     = "docker-compose.cpu.yml"
$Script:HealthUrl       = "http://localhost:8083/health"
$Script:ApiContainer    = "transcription-transcription-api-1"
$Script:WorkerContainer = "transcription-transcription-worker-1-1"
$Script:LogDir          = Join-Path $PSScriptRoot "logs"
$Script:WatchdogLog     = Join-Path $Script:LogDir "watchdog.log"

if (-not (Test-Path $Script:LogDir)) { New-Item -ItemType Directory -Path $Script:LogDir -Force | Out-Null }

function Write-TranscriptionLog([string]$Message) {
    $line = "[{0:yyyy-MM-dd HH:mm:ss}] {1}" -f (Get-Date), $Message
    Write-Host $line
    Add-Content -Path $Script:WatchdogLog -Value $line
}

# Real liveness check — an actual HTTP round-trip to the SAME URL meeting-api's
# TRANSCRIPTION_SERVICE_URL points at (host.docker.internal:8083 from inside containers,
# localhost:8083 from the host), through nginx and into a worker. Never just `docker ps`:
# a container can show "Up" while its process inside is hung or the model failed to load.
# Returns @{ Healthy = [bool]; Detail = [string] }
function Test-TranscriptionHealth {
    try {
        $r = Invoke-WebRequest -Uri $Script:HealthUrl -UseBasicParsing -TimeoutSec 10
        if ($r.StatusCode -eq 200) {
            return @{ Healthy = $true; Detail = "HTTP 200 from $Script:HealthUrl" }
        }
        return @{ Healthy = $false; Detail = "HTTP $($r.StatusCode) from $Script:HealthUrl" }
    } catch {
        return @{ Healthy = $false; Detail = "Round-trip to $Script:HealthUrl failed: $($_.Exception.Message)" }
    }
}

# Retries Test-TranscriptionHealth for up to $TimeoutSec — right after `up -d` the worker
# still has to load the whisper model before /health responds, so an immediate single check
# can false-negative on a restart that is actually succeeding.
function Wait-TranscriptionHealthy([int]$TimeoutSec = 60) {
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    do {
        $check = Test-TranscriptionHealth
        if ($check.Healthy) { return $check }
        Start-Sleep -Seconds 5
    } while ((Get-Date) -lt $deadline)
    return $check
}

# `docker compose up -d` against the exact file+dir the stack was originally deployed with.
# Never calls `exit` — plain function, safe to call in-process from the watchdog script.
function Start-TranscriptionStack {
    Write-TranscriptionLog "Running: docker compose -f $Script:ComposeFile up -d (cwd=$Script:ComposeDir)"
    Push-Location $Script:ComposeDir
    try {
        $output = & docker compose -f $Script:ComposeFile up -d 2>&1
        $exitCode = $LASTEXITCODE
        $output | ForEach-Object { Write-TranscriptionLog "  compose: $_" }
        if ($exitCode -ne 0) {
            Write-TranscriptionLog "FAILED: docker compose up -d exited $exitCode"
            return $false
        }
    } finally {
        Pop-Location
    }

    Write-TranscriptionLog "Waiting for /health to come up (up to 60s — model load takes a moment)..."
    $check = Wait-TranscriptionHealthy -TimeoutSec 60
    if (-not $check.Healthy) {
        Write-TranscriptionLog "FAILED: still unhealthy 60s after up -d ($($check.Detail))"
        return $false
    }
    Write-TranscriptionLog "Liveness check passed: $($check.Detail)"
    return $true
}

# Native Windows toast, no extra module required (works from an Interactive-logon scheduled
# task, same as this one). Best-effort: swallow any failure rather than let an alerting bug
# take down the watchdog itself.
function Send-ToastAlert([string]$Title, [string]$Message) {
    try {
        [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
        [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null

        $template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
        $textNodes = $template.GetElementsByTagName("text")
        $textNodes.Item(0).AppendChild($template.CreateTextNode($Title)) | Out-Null
        $textNodes.Item(1).AppendChild($template.CreateTextNode($Message)) | Out-Null

        $toast = [Windows.UI.Notifications.ToastNotification]::new($template)
        [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("Transcription Watchdog").Show($toast)
    } catch {
        Write-TranscriptionLog "Toast alert failed (non-fatal): $($_.Exception.Message)"
    }
}
