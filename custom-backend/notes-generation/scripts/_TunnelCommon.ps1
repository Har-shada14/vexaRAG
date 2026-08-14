<#
Shared config/helpers for the notes-generation quick-tunnel scripts (Start-NotesTunnel.ps1,
Test-NotesTunnel.ps1, Watch-NotesTunnel.ps1). Dot-sourced by all three, never run directly.

Why a quick tunnel at all, and why these scripts exist: cloudflared's free "quick tunnel" has no
fixed hostname (a new random one every restart) AND, as confirmed by hand on 2026-08-06, can go
dead in real DNS even while the process keeps running and keeps reporting the old hostname as
healthy on its own local metrics endpoint (127.0.0.1:20241/quicktunnel) — that endpoint is NOT
trustworthy evidence of liveness by itself. A real fixed hostname needs a domain added to a
Cloudflare account as a DNS zone, which this setup deliberately does not have (dev/testing stage,
decided against pointing any domain at this yet) — so instead: automate the two things that were
previously manual and error-prone (restarting + re-registering), and verify liveness the same way
that actually caught the failure: an external DNS lookup AND a real HTTPS round-trip through the
public URL, never just the local process or its own self-report.
#>

$Script:CloudflaredExe   = "C:\Users\Harshada.Pohane\cloudflared.exe"
$Script:NotesPort        = 9104
$Script:AdminApiBase     = "http://localhost:18057"
# api_tokens row id=19, name="webhook-script", user_id=1 — scoped {bot,tx,browser}, sufficient
# for PUT/GET /user/webhook. Deliberately NOT a terminal-login token: those get silently revoked
# whenever a sign-in pushes the per-user terminal-login count over VEXA_TERMINAL_LOGIN_TOKEN_CAP
# (default 3, see adminApi.ts pruneLoginTokens) — that pruning caused the repeated 403s this token
# replaced. Rotate by minting a fresh named token via admin-api and updating this line if revoked.
$Script:ApiToken         = "vxa_bot_2Lc9iWrGnq6nmDrqFwLEXnyBHVbEkDXn"
$Script:LogDir           = Join-Path $PSScriptRoot "logs"
$Script:CloudflaredLog   = Join-Path $Script:LogDir "cloudflared.log"
$Script:WatchdogLog      = Join-Path $Script:LogDir "watchdog.log"

if (-not (Test-Path $Script:LogDir)) { New-Item -ItemType Directory -Path $Script:LogDir -Force | Out-Null }

function Write-TunnelLog([string]$Message, [string]$LogFile = $Script:WatchdogLog) {
    $line = "[{0:yyyy-MM-dd HH:mm:ss}] {1}" -f (Get-Date), $Message
    Write-Host $line
    Add-Content -Path $LogFile -Value $line
}

# The current webhook_url registered with Vexa, or $null if the call itself fails (network,
# auth, admin-api down) — callers must treat that as "unknown", not "no hostname registered".
function Get-RegisteredWebhookUrl {
    try {
        $resp = Invoke-RestMethod -Uri "$Script:AdminApiBase/user/webhook" -Headers @{ "X-API-Key" = $Script:ApiToken } -TimeoutSec 10
        return $resp.webhook_url
    } catch {
        return $null
    }
}

function Set-RegisteredWebhookUrl([string]$Url) {
    $body = @{ webhook_url = $Url } | ConvertTo-Json
    Invoke-RestMethod -Uri "$Script:AdminApiBase/user/webhook" -Method Put -Headers @{ "X-API-Key" = $Script:ApiToken; "Content-Type" = "application/json" } -Body $body -TimeoutSec 10 | Out-Null
}

# Real liveness check for a tunnel hostname — NOT the local metrics endpoint, which we've proven
# can report a hostname as healthy after Cloudflare's edge has already invalidated it. Two
# independent checks, both against the outside world:
#   1. Public DNS resolution (via 1.1.1.1, bypassing any local resolver cache)
#   2. An actual HTTPS round-trip to /health through the tunnel end-to-end
# Returns a hashtable: @{ Healthy = [bool]; DnsOk = [bool]; HttpOk = [bool]; Detail = [string] }
function Test-TunnelHostname([string]$Hostname) {
    $dnsOk = $false
    $httpOk = $false
    $detail = @()

    try {
        Resolve-DnsName -Name $Hostname -Server 1.1.1.1 -ErrorAction Stop | Out-Null
        $dnsOk = $true
    } catch {
        $detail += "DNS resolution failed against 1.1.1.1: $($_.Exception.Message)"
    }

    if ($dnsOk) {
        try {
            $r = Invoke-WebRequest -Uri "https://$Hostname/health" -UseBasicParsing -TimeoutSec 15
            if ($r.StatusCode -eq 200) {
                $httpOk = $true
            } else {
                $detail += "HTTPS round-trip returned status $($r.StatusCode)"
            }
        } catch {
            $detail += "HTTPS round-trip failed: $($_.Exception.Message)"
        }
    } else {
        $detail += "Skipped HTTPS round-trip (DNS already failed)"
    }

    return @{
        Healthy = ($dnsOk -and $httpOk)
        DnsOk   = $dnsOk
        HttpOk  = $httpOk
        Detail  = ($detail -join "; ")
    }
}

function Get-HostnameFromUrl([string]$Url) {
    if ($Url -match "https?://([^/]+)") { return $Matches[1] }
    return $null
}

function Get-RunningCloudflaredProcess {
    Get-CimInstance Win32_Process -Filter "Name='cloudflared.exe'" |
        Where-Object { $_.CommandLine -and $_.CommandLine.Contains(":$Script:NotesPort") }
}

# Retries Test-TunnelHostname for up to $TimeoutSec — a just-created quick tunnel's DNS record
# can take several seconds to propagate publicly even once cloudflared itself reports the
# hostname, so a single immediate check can see a false negative right after creation.
function Wait-TunnelHostnameHealthy([string]$Hostname, [int]$TimeoutSec = 30) {
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    do {
        $check = Test-TunnelHostname -Hostname $Hostname
        if ($check.Healthy) { return $check }
        Start-Sleep -Seconds 3
    } while ((Get-Date) -lt $deadline)
    return $check
}

# The actual "start (or restart) the tunnel, verify it for real, register it" logic — a plain
# function, not a script, specifically so it can be called IN-PROCESS from Watch-NotesTunnel.ps1
# without the two hazards a nested `powershell/pwsh -File` invocation ran into by hand:
# (1) a script that ends in `exit`, called via `&`, kills the CALLING process too, not just itself;
# (2) `Start-Process -Wait` on a wrapper whose child (cloudflared.exe) never exits appeared to hang
# indefinitely rather than returning once the wrapper script itself finished.
# Returns $true/$false; never calls `exit` itself.
function Start-TunnelAndRegister {
    $existing = Get-RunningCloudflaredProcess
    if ($existing) {
        Write-TunnelLog "Stopping existing cloudflared process(es) for port ${NotesPort}: $($existing.ProcessId -join ', ')"
        $existing | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        Start-Sleep -Seconds 1
    }

    if (Test-Path $Script:CloudflaredLog) { Remove-Item $Script:CloudflaredLog -Force }

    Write-TunnelLog "Starting cloudflared tunnel -> http://localhost:$NotesPort"
    Start-Process -FilePath $Script:CloudflaredExe `
        -ArgumentList @("tunnel", "--url", "http://localhost:$NotesPort") `
        -RedirectStandardOutput $Script:CloudflaredLog -RedirectStandardError "$Script:CloudflaredLog.err" `
        -WindowStyle Hidden

    $hostname = $null
    $deadline = (Get-Date).AddSeconds(30)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 500
        foreach ($f in @($Script:CloudflaredLog, "$Script:CloudflaredLog.err")) {
            if (Test-Path $f) {
                $content = Get-Content $f -Raw -ErrorAction SilentlyContinue
                if ($content -match "https://([a-z0-9-]+\.trycloudflare\.com)") {
                    $hostname = $Matches[1]
                    break
                }
            }
        }
        if ($hostname) { break }
    }

    if (-not $hostname) {
        Write-TunnelLog "FAILED: cloudflared did not report a hostname within 30s - check $Script:CloudflaredLog"
        return $false
    }
    Write-TunnelLog "cloudflared reported hostname: $hostname"

    $check = Wait-TunnelHostnameHealthy -Hostname $hostname -TimeoutSec 30
    if (-not $check.Healthy) {
        Write-TunnelLog "FAILED: new hostname did not pass liveness checks within 30s ($($check.Detail)) - NOT registering it."
        return $false
    }
    Write-TunnelLog "Liveness check passed (DNS + HTTPS round-trip through the tunnel both OK)."

    $webhookUrl = "https://$hostname/webhooks/meeting-completed"
    try {
        Set-RegisteredWebhookUrl -Url $webhookUrl
        Write-TunnelLog "Registered webhook_url with Vexa: $webhookUrl"
    } catch {
        Write-TunnelLog "FAILED to register webhook with admin-api: $($_.Exception.Message)"
        return $false
    }

    Write-TunnelLog "Done. Tunnel is live and the webhook is registered against it."
    return $true
}
