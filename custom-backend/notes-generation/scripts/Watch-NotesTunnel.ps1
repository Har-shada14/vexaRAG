<#
Watchdog: runs the same real (DNS + HTTPS round-trip) health check as Test-NotesTunnel.ps1, and
if it's unhealthy, self-heals by restarting the tunnel and re-registering it — with zero human
action. Meant to run on a schedule (see the Scheduled Task registered alongside this), not to be
run manually (though it's harmless to do so).

Calls Start-TunnelAndRegister (_TunnelCommon.ps1) directly, in-process — NOT via a nested
`powershell -File` call. Two hazards ruled that out by hand: a called script that ends in `exit`
terminates the CALLER too when invoked via `&`; and `Start-Process -Wait` on a wrapper whose
child (cloudflared.exe) never exits hung indefinitely instead of returning once the wrapper
itself finished.

Logs every check + any healing action, with timestamps, to logs\watchdog.log — so if the tunnel
ever does die, there's a record of exactly when and what was done about it, instead of only
finding out when a meeting's notes silently don't show up.
#>
. (Join-Path $PSScriptRoot "_TunnelCommon.ps1")

$proc = Get-RunningCloudflaredProcess
$registeredUrl = Get-RegisteredWebhookUrl
$hostname = if ($registeredUrl) { Get-HostnameFromUrl $registeredUrl } else { $null }
$check = if ($hostname) { Test-TunnelHostname -Hostname $hostname } else { @{ Healthy = $false; Detail = "no webhook_url registered / admin-api unreachable" } }

$healthy = ($proc -ne $null) -and $check.Healthy

if ($healthy) {
    Write-TunnelLog "OK - process running, hostname $hostname healthy ($registeredUrl)"
    exit 0
}

$reason = if (-not $proc) { "cloudflared process not running" } else { "hostname unhealthy: $($check.Detail)" }
Write-TunnelLog "UNHEALTHY ($reason) - self-healing: restarting tunnel and re-registering..."

if (Start-TunnelAndRegister) {
    Write-TunnelLog "Self-heal succeeded."
    exit 0
} else {
    Write-TunnelLog "Self-heal FAILED - manual intervention needed. See $CloudflaredLog and $WatchdogLog."
    exit 1
}
