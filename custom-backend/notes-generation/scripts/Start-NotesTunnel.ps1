<#
Starts (or restarts) the notes-generation quick tunnel and registers its fresh hostname with
Vexa — the "one script instead of a manual command to remember" replacement for typing
`cloudflared tunnel --url http://localhost:9104` yourself every session.

Usage:  powershell -File .\Start-NotesTunnel.ps1
(No -ExecutionPolicy Bypass needed — LocalMachine policy here is RemoteSigned, which only
restricts scripts downloaded from the internet, not ones created locally.)

What it does, in order (see Start-TunnelAndRegister in _TunnelCommon.ps1 for the real logic —
this file is just a thin exit-code wrapper around it):
  1. Stops any cloudflared already tunnelling port 9104 (avoids a duplicate/orphaned tunnel).
  2. Starts a fresh one, capturing its own startup log (the ONLY reliable source for the
     hostname it was just assigned — not the /quicktunnel metrics endpoint, which can lag).
  3. Verifies the new hostname for real: public DNS resolution + an actual HTTPS round-trip
     to /health through it (retried for up to 30s — a fresh quick tunnel's DNS record can take
     a few seconds to propagate). Refuses to register anything that fails.
  4. Registers it with Vexa via PUT /user/webhook.
#>
. (Join-Path $PSScriptRoot "_TunnelCommon.ps1")

if (Start-TunnelAndRegister) {
    exit 0
} else {
    exit 1
}
