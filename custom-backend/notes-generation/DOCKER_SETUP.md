# Docker Setup — Permanent, Auto-Restart Solution

This guide sets up notes-generation with **automatic restart on crash** — no manual intervention needed.

## Prerequisites

- **Docker Desktop** installed and running on Windows
- **Ollama** running locally (`ollama serve` — default port 11434)
- **Vexa API token** (for webhook registration)

## Step 1: Create `.env` file

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

Edit `.env`:
```
OLLAMA_URL=http://host.docker.internal:11434
OLLAMA_MODEL=llama3.1
MEETING_API_URL=http://host.docker.internal:18080
PROJECTS_SERVICE_URL=http://host.docker.internal:9102
EMAIL_SENDER_URL=http://host.docker.internal:9105
WEBHOOK_SECRET=your-webhook-secret-here
```

## Step 2: Start Docker Services

```bash
cd custom-backend/notes-generation
docker compose up -d
```

**What this does:**
- ✅ Builds the notes-generation service (Dockerfile)
- ✅ Starts PostgreSQL database (port 5460)
- ✅ Starts notes-generation service (port 9104)
- ✅ Starts cloudflared tunnel (auto-reconnects)
- ✅ Enables auto-restart for ALL services

## Step 3: Verify Services Are Running

```bash
# Check all containers
docker compose ps

# Expected output:
# NAME                          STATUS
# custom-backend-notes-db       Up (healthy)
# custom-backend-notes          Up (healthy)
# custom-backend-cloudflared    Up
```

## Step 4: Check cloudflared Tunnel Hostname

```bash
docker compose logs cloudflared | grep trycloudflare.com
```

You'll see output like:
```
https://combines-acre-undefined-orders.trycloudflare.com
```

Copy this URL.

## Step 5: Register Webhook with Vexa

Use the cloudflared URL to register the webhook:

```bash
curl -X PUT http://localhost:18057/user/webhook \
  -H "Authorization: Bearer <YOUR_VEXA_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{
    "webhook_url": "https://combines-acre-undefined-orders.trycloudflare.com/webhooks/meeting-completed",
    "webhook_secret": "your-webhook-secret-here"
  }'
```

Replace:
- `<YOUR_VEXA_API_KEY>` — your Vexa API token
- `combines-acre-undefined-orders.trycloudflare.com` — the URL from Step 4
- `your-webhook-secret-here` — same value as `WEBHOOK_SECRET` in `.env`

## Step 6: Verify Everything Works

```bash
# Test notes service
curl http://localhost:9104/health

# Expected: {"status":"ok","service":"notes-generation"}

# View logs
docker compose logs notes-generation --follow

# View cloudflared logs
docker compose logs cloudflared --follow
```

## Auto-Restart Guarantees

Services have **automatic restart** enabled:

| Event | Result |
|-------|--------|
| Service crashes | ✅ Restarts automatically (< 5 sec) |
| Docker daemon restarts | ✅ Containers restart automatically |
| System reboots | ✅ Containers restart automatically |
| Network fails | ✅ Cloudflared reconnects automatically |

## Managing the Services

```bash
# Stop all services
docker compose down

# Restart all services
docker compose restart

# View logs of notes service
docker compose logs notes-generation -f

# Rebuild (after code changes)
docker compose up -d --build

# Clean everything (careful!)
docker compose down -v
```

## Monitoring

Check health status:

```bash
# See container health
docker compose ps

# Check service availability
curl http://localhost:9104/health
curl http://localhost:5460  # PostgreSQL (psql to connect)
```

## Troubleshooting

**Services won't start?**
```bash
docker compose logs
```

**Cloudflared tunnel keeps changing?**
- This is normal for quick tunnels
- Update webhook registration with new URL if needed
- For production: use named tunnels (see Cloudflare docs)

**Notes still not generating?**
```bash
# Check if webhook is registered
curl -s http://localhost:9104/notes/<meeting_id>

# Check if transcript exists
curl -s http://localhost:18080/transcripts/teams/<meeting_id>

# View service logs
docker compose logs notes-generation | grep -i error
```

## Next Steps

Once verified:
1. **Delete the old cloudflared tunnel script** — no longer needed
2. **Remove manual watchdog.ps1** — Docker handles everything
3. **Add to startup** (optional) — Docker Desktop auto-starts on system boot

You're done! The service now runs permanently with auto-restart. 🎉
