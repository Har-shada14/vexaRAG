<#
On-demand health check: "is the webhook path from Vexa to notes-generation actually working
right now?" — run this any time you want a fast answer instead of waiting to notice a meeting's
notes silently didn't show up.

Usage:  powershell -File .\Test-NotesTunnel.ps1

Checks (all independent, all reported):
  1. Is a cloudflared process actually running for port 9104?
  2. What hostname is currently registered with Vexa (GET /user/webhook)?
  3. Does that registered hostname actually resolve in real public DNS, AND does an HTTPS
     round-trip to /health through it actually succeed? (The check that catches the failure
     mode we found by hand: the process can be "running" and even self-report as healthy on its
     own local metrics while the hostname is already dead in the outside world.)
  4. Is notes-generation itself reachable locally on port 9104?

Exit code 0 = healthy, 1 = unhealthy (so Watch-NotesTunnel.ps1, or you, can script off it).
#>
. (Join-Path $PSScriptRoot "_TunnelCommon.ps1")

$overallHealthy = $true

Write-Host "== notes-generation tunnel health check ==" -ForegroundColor Cyan

# 1. Local process check
$proc = Get-RunningCloudflaredProcess
if ($proc) {
    Write-Host "[OK]   cloudflared process running (pid $($proc.ProcessId -join ', '))" -ForegroundColor Green
} else {
    Write-Host "[FAIL] no cloudflared process found tunnelling port $NotesPort" -ForegroundColor Red
    $overallHealthy = $false
}

# 2. What's actually registered
$registeredUrl = Get-RegisteredWebhookUrl
if (-not $registeredUrl) {
    Write-Host "[FAIL] could not read the registered webhook_url from admin-api (is it running on :18057?)" -ForegroundColor Red
    $overallHealthy = $false
} else {
    Write-Host "[INFO] currently registered webhook_url: $registeredUrl"
    $hostname = Get-HostnameFromUrl $registeredUrl

    # 3. Real external liveness of that exact registered hostname
    $check = Test-TunnelHostname -Hostname $hostname
    if ($check.Healthy) {
        Write-Host "[OK]   registered hostname resolves AND responds over HTTPS through the tunnel" -ForegroundColor Green
    } else {
        Write-Host "[FAIL] registered hostname is NOT actually reachable ($($check.Detail))" -ForegroundColor Red
        $overallHealthy = $false
    }

    # Informational cross-check against cloudflared's own local self-report, since a mismatch
    # here is itself a useful early warning even before the hostname fully dies.
    try {
        $local = Invoke-RestMethod -Uri "http://127.0.0.1:20241/quicktunnel" -TimeoutSec 5
        if ($local.hostname -and $local.hostname -ne $hostname) {
            Write-Host "[WARN] cloudflared's local self-reported hostname ($($local.hostname)) differs from what's registered ($hostname)" -ForegroundColor Yellow
        }
    } catch {
        Write-Host "[INFO] could not reach cloudflared's local metrics endpoint (127.0.0.1:20241) for the cross-check" -ForegroundColor DarkGray
    }
}

# 4. Local reachability of notes-generation itself (separate from the tunnel — if THIS is down,
#    the tunnel being perfect doesn't matter either).
try {
    $r = Invoke-WebRequest -Uri "http://127.0.0.1:$NotesPort/health" -UseBasicParsing -TimeoutSec 5
    if ($r.StatusCode -eq 200) {
        Write-Host "[OK]   notes-generation itself is reachable locally on :$NotesPort" -ForegroundColor Green
    } else {
        Write-Host "[FAIL] notes-generation returned status $($r.StatusCode) on :$NotesPort" -ForegroundColor Red
        $overallHealthy = $false
    }
} catch {
    Write-Host "[FAIL] notes-generation is not reachable locally on :$NotesPort — $($_.Exception.Message)" -ForegroundColor Red
    $overallHealthy = $false
}

Write-Host ""
if ($overallHealthy) {
    Write-Host "OVERALL: HEALTHY - the webhook path is working end to end." -ForegroundColor Green
    exit 0
} else {
    Write-Host "OVERALL: UNHEALTHY - run Start-NotesTunnel.ps1 to fix it." -ForegroundColor Red
    exit 1
}
