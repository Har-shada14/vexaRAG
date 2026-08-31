# Start Knowledge-Graph Service Locally
# This runs the knowledge-graph service with proper environment variables

Write-Host "════════════════════════════════════════════════════════════" -ForegroundColor Cyan
Write-Host "Knowledge-Graph Service - Local Development Mode" -ForegroundColor Cyan
Write-Host "════════════════════════════════════════════════════════════" -ForegroundColor Cyan

cd C:\Users\Harshada.Pohane\custom-backend\knowledge-graph

# Set environment variables
$env:DATABASE_URL = "postgresql+psycopg://vexa_custom:vexa_custom@localhost:5463/knowledge_graph"
$env:NOTES_DATABASE_URL = "postgresql+psycopg://vexa_custom:vexa_custom@localhost:5460/notes"
$env:JWT_SECRET_KEY = "dev-secret-key-change-in-production"

Write-Host "`n✅ Environment variables set:" -ForegroundColor Green
Write-Host "   DATABASE_URL: $env:DATABASE_URL" -ForegroundColor Gray
Write-Host "   NOTES_DATABASE_URL: $env:NOTES_DATABASE_URL" -ForegroundColor Gray

Write-Host "`n🚀 Starting service on http://localhost:9108" -ForegroundColor Yellow
Write-Host "   Press Ctrl+C to stop the server" -ForegroundColor Gray
Write-Host ""

# Start uvicorn
uvicorn app.main:app --port 9108 --reload
