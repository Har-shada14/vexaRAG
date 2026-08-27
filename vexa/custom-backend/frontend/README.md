# Enterprise Brain Frontend

Simple landing page for Enterprise Brain with login button.

## Setup

1. Run the server:
```bash
npm install
npm start
```

2. Open in browser:
```
http://localhost:5000
```

3. Click "Login to Terminal" button → navigates to Vexa login page at `http://localhost:13000/terminal`

## Connection Flow

- **Landing Page**: `http://localhost:5000` (this frontend)
- **Login Button**: Routes to `http://localhost:13000/terminal` (Vexa sign-in)
- **Backend**: Connected through Vexa terminal at port 13000

## Environment Variables

- `PORT`: Server port (default: 5000)

## Files

- `index.html` - Landing page with login button
- `server.js` - Simple Node.js HTTP server
- `package.json` - Project dependencies
