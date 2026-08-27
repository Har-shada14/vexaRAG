<#
Watchdog for the transcription service (WhisperX worker + its nginx front door on :8083) —
the same self-healing pattern as the notes-generation tunnel watchdog
(custom-backend/notes-generation/scripts/Watch-NotesTunnel.ps1): check real liveness, and if
unhealthy, self-heal by restarting the stack, with zero human action required for the common
case. Meant to run on a schedule (see the Scheduled Task registered alongside this), not to be
run manually (though it's harmless to do so).

Escalates to a Windows toast notification ONLY when self-healing itself fails — e.g. Docker
Desktop isn't running, or the worker container is crash-looping — since that's the case that
actually needs a human, as opposed to every routine blip this script already fixes on its own.

Logs every check + any healing action, with timestamps, to logs\watchdog.log — so there's a
record of exactly when the service went down and what was done about it, instead of only
finding out mid-meeting when "Waiting for transcript..." never resolves.
#>
. (Join-Path $PSScriptRoot "_TranscriptionCommon.ps1")

$check = Test-TranscriptionHealth

if ($check.Healthy) {
    Write-TranscriptionLog "OK - $($check.Detail)"
    exit 0
}

Write-TranscriptionLog "UNHEALTHY ($($check.Detail)) - self-healing: docker compose up -d..."

if (Start-TranscriptionStack) {
    Write-TranscriptionLog "Self-heal succeeded."
    exit 0
} else {
    Write-TranscriptionLog "Self-heal FAILED - manual intervention needed. See $Script:WatchdogLog."
    Send-ToastAlert -Title "Transcription service is down" `
        -Message "Auto-restart failed. Bots will show 'Waiting for transcript...' until this is fixed manually. See $Script:WatchdogLog."
    exit 1
}
