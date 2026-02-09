# MoltBot/OpenClaw Self-Hosting Guide (No Authentication)

This guide helps you install MoltBot/OpenClaw on your own Linux machine **without Gmail authentication**.

## What's Included

The following files have been created for self-hosting without authentication:

| File | Description |
|------|-------------|
| `/app/backend/server_noauth.py` | Backend without Gmail auth |
| `/app/frontend/src/pages/SetupPageNoAuth.js` | Frontend setup page (no login) |
| `/app/frontend/src/App_noauth.js` | Simplified App.js (no routes to login) |

---

## Prerequisites

- **Linux machine** (Ubuntu 22.04+ / Debian 12+ recommended)
- **Node.js 22+** (required for clawdbot)
- **Python 3.11+**
- **MongoDB** running locally
- **Git**

---

## Quick Installation

### Step 1: Install Node.js 22

```bash
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo bash -
sudo apt-get install -y nodejs
node --version  # Must show v22.x.x or higher
```

### Step 2: Install Clawdbot (MoltBot Gateway)

```bash
sudo npm install -g clawdbot@latest
clawdbot --version
```

### Step 3: Install MongoDB

```bash
# Ubuntu/Debian
wget -qO - https://www.mongodb.org/static/pgp/server-7.0.asc | sudo apt-key add -
echo "deb [ arch=amd64,arm64 ] https://repo.mongodb.org/apt/ubuntu jammy/mongodb-org/7.0 multiverse" | sudo tee /etc/apt/sources.list.d/mongodb-org-7.0.list
sudo apt-get update
sudo apt-get install -y mongodb-org
sudo systemctl start mongod
sudo systemctl enable mongod
```

### Step 4: Clone/Copy the Application

```bash
# If you have the code in a repo
git clone <your-repo-url> /opt/moltbot
cd /opt/moltbot

# Or copy from your Emergent workspace
```

### Step 5: Install Dependencies

```bash
# Backend
cd /opt/moltbot/backend
pip install -r requirements.txt

# Frontend
cd /opt/moltbot/frontend
npm install
```

### Step 6: Configure Environment

**Backend** - Create `/opt/moltbot/backend/.env`:
```env
MONGO_URL="mongodb://localhost:27017"
DB_NAME="moltbot_app"
CORS_ORIGINS="*"
EMERGENT_API_KEY="your-emergent-llm-key-here"
EMERGENT_BASE_URL="https://integrations.emergentagent.com/llm"
```

**Frontend** - Create `/opt/moltbot/frontend/.env`:
```env
REACT_APP_BACKEND_URL="http://localhost:8001"
```

### Step 7: Apply No-Auth Changes

```bash
# Use the no-auth backend
cd /opt/moltbot/backend
cp server_noauth.py server.py

# Use the no-auth frontend
cd /opt/moltbot/frontend/src
cp App_noauth.js App.js

# Rebuild frontend
cd /opt/moltbot/frontend
npm run build
```

### Step 8: Start Services

```bash
# Terminal 1: Start Backend (uses no-auth version)
cd /opt/moltbot/backend
uvicorn server:app --host 0.0.0.0 --port 8001

# Terminal 2: Serve Frontend
cd /opt/moltbot/frontend
npx serve -s build -l 3000
```

### Step 9: Access the App

Open browser to: `http://your-server-ip:3000`

- **No login required** - goes straight to setup
- Click "Start OpenClaw" with Emergent provider
- Control UI opens automatically

---

## Production Setup with Systemd

### Backend Service

Create `/etc/systemd/system/moltbot-backend.service`:
```ini
[Unit]
Description=MoltBot Backend API
After=network.target mongod.service

[Service]
Type=simple
User=root
WorkingDirectory=/opt/moltbot/backend
ExecStart=/usr/bin/python3 -m uvicorn server:app --host 0.0.0.0 --port 8001
Restart=always
RestartSec=5
Environment=PATH=/usr/bin:/usr/local/bin

[Install]
WantedBy=multi-user.target
```

### Frontend Service

Create `/etc/systemd/system/moltbot-frontend.service`:
```ini
[Unit]
Description=MoltBot Frontend
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/moltbot/frontend
ExecStart=/usr/bin/npx serve -s build -l 3000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

### Gateway Service

Create `/etc/systemd/system/moltbot-gateway.service`:
```ini
[Unit]
Description=MoltBot Clawdbot Gateway
After=network.target mongod.service

[Service]
Type=simple
User=root
WorkingDirectory=/root
ExecStart=/usr/bin/clawdbot gateway --port 18789 --bind lan --allow-unconfigured
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

### Enable All Services

```bash
sudo systemctl daemon-reload
sudo systemctl enable moltbot-backend moltbot-frontend moltbot-gateway
sudo systemctl start moltbot-backend moltbot-frontend
# Gateway starts automatically when you click "Start OpenClaw" in the UI
```

---

## Nginx Reverse Proxy (Optional)

For production with a domain name:

```nginx
server {
    listen 80;
    server_name moltbot.yourdomain.com;

    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
    }

    location /api/ {
        proxy_pass http://127.0.0.1:8001;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
    }

    location /api/openclaw/ws {
        proxy_pass http://127.0.0.1:8001;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "Upgrade";
        proxy_set_header Host $host;
    }
}
```

---

## Troubleshooting

### Node.js Version Error
```
clawdbot requires Node >=22.0.0
```
**Solution:** Install Node.js 22+ as shown in Step 1.

### Gateway Won't Start
```bash
# Check logs
journalctl -u moltbot-gateway -f

# Or run manually to see errors
clawdbot gateway --port 18789 --bind lan --allow-unconfigured
```

### MongoDB Connection Issues
```bash
sudo systemctl status mongod
sudo systemctl start mongod
```

### Frontend Not Loading
```bash
# Check if build exists
ls /opt/moltbot/frontend/build

# Rebuild if needed
cd /opt/moltbot/frontend
npm run build
```

### Backend Errors
```bash
# Check logs
journalctl -u moltbot-backend -f

# Common issues:
# - Missing dependencies: pip install -r requirements.txt
# - MongoDB not running: sudo systemctl start mongod
```

---

## File Reference

| Original File | No-Auth Version | Purpose |
|--------------|-----------------|---------|
| `server.py` | `server_noauth.py` | Backend API without Gmail auth |
| `App.js` | `App_noauth.js` | Frontend routing without login |
| `SetupPage.js` | `SetupPageNoAuth.js` | Setup page without auth checks |
| `LoginPage.js` | *Not needed* | Removed - no login required |

---

## Getting Your Emergent LLM Key

To use the Emergent provider (recommended - includes Claude and GPT):

1. Sign up at https://emergent.sh
2. Go to Profile → Universal Key
3. Copy your key and add to `/opt/moltbot/backend/.env`

Or use your own Anthropic/OpenAI keys directly in the UI.
