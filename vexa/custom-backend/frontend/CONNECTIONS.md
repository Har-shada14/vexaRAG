# Connection Guide

## Architecture

```
┌─────────────────────────────────────────────────┐
│  Enterprise Brain Frontend                      │
│  http://localhost:5000                          │
│  (Landing page with Login button)               │
└────────────────────┬────────────────────────────┘
                     │
                     │ Click "Login to Terminal"
                     ▼
┌─────────────────────────────────────────────────┐
│  Vexa Terminal (Sign-in)                        │
│  http://localhost:13000/terminal                │
│  (Authentication & Workbench)                   │
└────────────────────┬────────────────────────────┘
                     │
                     │ Authenticated
                     ▼
┌─────────────────────────────────────────────────┐
│  Vexa Backend Services                          │
│  - Meeting Processing                           │
│  - Knowledge Graph                              │
│  - Transcription                                │
│  - AI Analysis                                  │
└─────────────────────────────────────────────────┘
```

## Running Both

### Terminal 1 - Frontend (port 5000)
```bash
cd custom-backend/frontend
npm install
npm start
```

### Terminal 2 - Vexa Terminal (port 13000)
```bash
cd clients/terminal
npm run dev
```

### Terminal 3 - Backend Services
```bash
# Run your backend services as needed
```

## Access

1. Open: `http://localhost:5000`
2. Click "Login to Terminal"
3. Sign in at: `http://localhost:13000/terminal`
4. Access Vexa workbench and backend

## Environment

- **Frontend Port**: 5000 (configurable via PORT env var)
- **Vexa Terminal Port**: 13000
- **Backend**: Connected through Vexa Terminal
