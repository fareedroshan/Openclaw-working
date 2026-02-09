# MoltBot/OpenClaw Self-Hosting Guide (No Authentication)

This guide helps you install MoltBot/OpenClaw on your own Linux machine without Gmail authentication.

## Prerequisites

- Linux machine (Ubuntu/Debian recommended)
- Node.js 22+ (`node --version` should show v22.x.x)
- Python 3.11+
- MongoDB running locally
- Git

## Quick Start

### 1. Install Node.js 22

```bash
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo bash -
sudo apt-get install -y nodejs
node --version  # Should show v22.x.x
```

### 2. Install Clawdbot (MoltBot gateway)

```bash
sudo npm install -g clawdbot@latest
clawdbot --version
```

### 3. Install Python Dependencies

```bash
cd /path/to/your/app/backend
pip install -r requirements.txt
```

### 4. Configure Environment

Create `/app/backend/.env`:
```env
MONGO_URL="mongodb://localhost:27017"
DB_NAME="moltbot_app"
CORS_ORIGINS="*"
EMERGENT_API_KEY="your-emergent-key-here"
EMERGENT_BASE_URL="https://integrations.emergentagent.com/llm"
```

Create `/app/frontend/.env`:
```env
REACT_APP_BACKEND_URL="http://localhost:8001"
```

### 5. Start Services

```bash
# Start MongoDB
sudo systemctl start mongod

# Start Backend
cd /app/backend
uvicorn server:app --host 0.0.0.0 --port 8001 &

# Build and serve Frontend
cd /app/frontend
npm install
npm run build
npx serve -s build -l 3000 &
```

### 6. Start Clawdbot Gateway Directly

```bash
# Create config directory
mkdir -p ~/.clawdbot

# Start gateway (no auth required)
clawdbot gateway --port 18789 --bind lan --allow-unconfigured
```

## Files Modified for No-Auth Self-Hosting

Below are the key changes to remove authentication.

---

## Modified Backend (server_noauth.py)

Save this as `/app/backend/server_noauth.py` for no-auth version:

```python
# See the generated file at /app/backend/server_noauth.py
```

---

## Access the App

1. Open browser to `http://localhost:3000`
2. The app will start without requiring Google login
3. OpenClaw Control UI available at `http://localhost:18789`

## Systemd Service (Optional)

Create `/etc/systemd/system/moltbot.service`:

```ini
[Unit]
Description=MoltBot Gateway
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

Enable and start:
```bash
sudo systemctl daemon-reload
sudo systemctl enable moltbot
sudo systemctl start moltbot
```

## Troubleshooting

### Node.js Version Error
```
clawdbot requires Node >=22.0.0
```
Solution: Install Node.js 22+ as shown above.

### Gateway Won't Start
Check logs:
```bash
journalctl -u moltbot -f
```

### MongoDB Connection Issues
```bash
sudo systemctl status mongod
sudo systemctl start mongod
```
