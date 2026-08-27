# Consent service startup script - runs forever
# This script starts the FastAPI app and keeps it running

$appPath = 'C:\Users\Harshada.Pohane\vexa\custom-backend\projects\app.py'
$logPath = 'C:\Users\Harshada.Pohane\vexa\custom-backend\projects\service.log'

Write-Host "Consent Service Startup" -ForegroundColor Cyan
Write-Host "App: $appPath"
Write-Host "Log: $logPath"

# Kill any existing process on port 9102
$existing = Get-NetTCPConnection -LocalPort 9102 -State Listen -ErrorAction SilentlyContinue
if ($existing) {
    $proc = Get-Process -Id $existing.OwningProcess -ErrorAction SilentlyContinue
    if ($proc) {
        Write-Host "Stopping existing process..."
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 1
    }
}

# Start service
Write-Host "Starting service..."
& python $appPath 2>&1 | Tee-Object -FilePath $logPath
