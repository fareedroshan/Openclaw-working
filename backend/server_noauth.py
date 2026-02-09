"""
MoltBot/OpenClaw Backend - NO AUTHENTICATION VERSION
For self-hosting on your own Linux machine without Gmail/Google auth

Usage:
    uvicorn server_noauth:app --host 0.0.0.0 --port 8001
"""

from fastapi import FastAPI, APIRouter, HTTPException, WebSocket, WebSocketDisconnect, Request, Response
from fastapi.responses import HTMLResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from starlette.websockets import WebSocketState
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
import json
import secrets
import subprocess
import asyncio
import httpx
import websockets
from websockets.exceptions import ConnectionClosed
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import uuid
from datetime import datetime, timezone

# WhatsApp monitoring (optional - comment out if not needed)
try:
    from whatsapp_monitor import get_whatsapp_status, fix_registered_flag
    WHATSAPP_ENABLED = True
except ImportError:
    WHATSAPP_ENABLED = False

from gateway_config import write_gateway_env, clear_gateway_env
from supervisor_client import SupervisorClient

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ.get('DB_NAME', 'moltbot_app')]

app = FastAPI(title="MoltBot - No Auth Version")
api_router = APIRouter(prefix="/api")

# Gateway config
MOLTBOT_PORT = 18789
CONFIG_DIR = os.path.expanduser("~/.clawdbot")
CONFIG_FILE = os.path.join(CONFIG_DIR, "clawdbot.json")
WORKSPACE_DIR = os.path.expanduser("~/clawd")

# Global state
gateway_state = {
    "token": None,
    "provider": None,
    "started_at": None,
    "owner_user_id": "local_user"  # Fixed user for no-auth
}

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


# ============== Models ==============

class OpenClawStartRequest(BaseModel):
    provider: str = "emergent"
    apiKey: Optional[str] = None

class OpenClawStartResponse(BaseModel):
    ok: bool
    controlUrl: str
    token: str
    message: str

class OpenClawStatusResponse(BaseModel):
    running: bool
    pid: Optional[int] = None
    provider: Optional[str] = None
    started_at: Optional[str] = None
    controlUrl: Optional[str] = None


# ============== No Auth - Always Returns Local User ==============

def get_local_user():
    """Return a fixed local user - no authentication required"""
    return {
        "user_id": "local_user",
        "email": "local@localhost",
        "name": "Local User",
        "picture": None
    }


# ============== Gateway Helpers ==============

def get_clawdbot_command():
    """Get path to clawdbot executable"""
    import shutil
    
    # Check common locations
    paths = [
        "/root/run_clawdbot.sh",
        "/root/.clawdbot-bin/clawdbot",
        "/root/nodejs/bin/clawdbot",
        "/usr/bin/clawdbot",
        "/usr/local/bin/clawdbot"
    ]
    
    for p in paths:
        if os.path.exists(p):
            return p
    
    return shutil.which("clawdbot")


def generate_token():
    return secrets.token_hex(32)


def create_moltbot_config(token: str = None, api_key: str = None, provider: str = "emergent"):
    """Create clawdbot configuration"""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    os.makedirs(WORKSPACE_DIR, exist_ok=True)

    existing_config = {}
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                existing_config = json.load(f)
        except:
            pass

    # Reuse existing token if available
    existing_token = existing_config.get("gateway", {}).get("auth", {}).get("token")
    final_token = existing_token or token or generate_token()

    gateway_config = {
        "mode": "local",
        "port": MOLTBOT_PORT,
        "bind": "lan",
        "auth": {
            "mode": "token",
            "token": final_token
        },
        "controlUi": {
            "enabled": True,
            "allowInsecureAuth": True
        }
    }

    existing_config["gateway"] = gateway_config

    if "models" not in existing_config:
        existing_config["models"] = {"mode": "merge", "providers": {}}
    existing_config["models"]["mode"] = "merge"
    
    if "agents" not in existing_config:
        existing_config["agents"] = {"defaults": {}}
    existing_config["agents"]["defaults"]["workspace"] = WORKSPACE_DIR

    # Configure provider
    if provider == "emergent":
        emergent_key = api_key or os.environ.get('EMERGENT_API_KEY', '')
        emergent_base_url = os.environ.get('EMERGENT_BASE_URL', 'https://integrations.emergentagent.com/llm')

        existing_config["models"]["providers"]["emergent-claude"] = {
            "baseUrl": emergent_base_url,
            "apiKey": emergent_key,
            "api": "anthropic-messages",
            "authHeader": True,
            "models": [
                {
                    "id": "claude-sonnet-4-5",
                    "name": "Claude Sonnet 4.5",
                    "input": ["text"],
                    "contextWindow": 200000,
                    "maxTokens": 64000
                }
            ]
        }
        
        existing_config["agents"]["defaults"]["model"] = {
            "primary": "emergent-claude/claude-sonnet-4-5"
        }

    elif provider == "anthropic":
        existing_config["models"]["providers"]["anthropic"] = {
            "baseUrl": "https://api.anthropic.com",
            "apiKey": api_key,
            "api": "anthropic-messages",
            "models": [
                {
                    "id": "claude-opus-4-5-20251101",
                    "name": "Claude Opus 4.5",
                    "input": ["text", "image"],
                    "contextWindow": 200000,
                    "maxTokens": 64000
                }
            ]
        }
        existing_config["agents"]["defaults"]["model"] = {
            "primary": "anthropic/claude-opus-4-5-20251101"
        }

    elif provider == "openai":
        existing_config["models"]["providers"]["openai"] = {
            "baseUrl": "https://api.openai.com/v1/",
            "apiKey": api_key,
            "api": "openai-completions",
            "models": [
                {
                    "id": "gpt-4o",
                    "name": "GPT-4o",
                    "input": ["text", "image"],
                    "contextWindow": 128000,
                    "maxTokens": 16384
                }
            ]
        }
        existing_config["agents"]["defaults"]["model"] = {
            "primary": "openai/gpt-4o"
        }

    with open(CONFIG_FILE, "w") as f:
        json.dump(existing_config, f, indent=2)

    logger.info(f"Config saved to {CONFIG_FILE}")
    return final_token


async def start_gateway_process(api_key: str, provider: str):
    """Start gateway via supervisor"""
    global gateway_state

    if SupervisorClient.status():
        logger.info("Gateway already running")
        token = None
        try:
            with open(CONFIG_FILE, 'r') as f:
                config = json.load(f)
            token = config.get("gateway", {}).get("auth", {}).get("token")
        except:
            pass
        
        if not token:
            token = generate_token()
            create_moltbot_config(token=token, api_key=api_key, provider=provider)
        
        gateway_state["token"] = token
        gateway_state["provider"] = provider
        gateway_state["started_at"] = datetime.now(timezone.utc).isoformat()
        return token

    clawdbot_cmd = get_clawdbot_command()
    if not clawdbot_cmd:
        raise HTTPException(status_code=500, detail="Clawdbot not installed. Run: npm install -g clawdbot")

    token = create_moltbot_config(api_key=api_key, provider=provider)
    write_gateway_env(token=token, api_key=api_key, provider=provider)

    logger.info(f"Starting gateway on port {MOLTBOT_PORT}...")

    if not SupervisorClient.start():
        raise HTTPException(status_code=500, detail="Failed to start gateway")

    gateway_state["token"] = token
    gateway_state["provider"] = provider
    gateway_state["started_at"] = datetime.now(timezone.utc).isoformat()

    # Wait for ready
    async with httpx.AsyncClient() as http_client:
        for _ in range(30):
            try:
                response = await http_client.get(f"http://127.0.0.1:{MOLTBOT_PORT}/", timeout=2.0)
                if response.status_code == 200:
                    logger.info("Gateway ready!")
                    return token
            except:
                pass
            await asyncio.sleep(1)

    raise HTTPException(status_code=500, detail="Gateway did not become ready")


def check_gateway_running():
    return SupervisorClient.status()


# ============== API Endpoints (NO AUTH) ==============

@api_router.get("/")
async def root():
    return {"message": "MoltBot API - No Auth Version"}


@api_router.get("/auth/instance")
async def get_instance_status():
    """Always return unlocked for no-auth version"""
    return {"locked": False}


@api_router.post("/auth/session")
async def create_session(response: Response):
    """No-auth: Always return local user"""
    user = get_local_user()
    response.set_cookie(
        key="session_token",
        value="local_session",
        httponly=True,
        path="/",
        max_age=365 * 24 * 60 * 60
    )
    return {"ok": True, "user": user}


@api_router.get("/auth/me")
async def get_me():
    """No-auth: Always return local user"""
    return get_local_user()


@api_router.post("/auth/logout")
async def logout(response: Response):
    response.delete_cookie(key="session_token", path="/")
    return {"ok": True, "message": "Logged out"}


@api_router.post("/openclaw/start", response_model=OpenClawStartResponse)
async def start_moltbot(request: OpenClawStartRequest):
    """Start gateway - no auth required"""
    if request.provider not in ["emergent", "anthropic", "openai"]:
        raise HTTPException(status_code=400, detail="Invalid provider")

    if request.provider in ["anthropic", "openai"] and not request.apiKey:
        raise HTTPException(status_code=400, detail="API key required")

    try:
        token = await start_gateway_process(request.apiKey, request.provider)
        return OpenClawStartResponse(
            ok=True,
            controlUrl="/api/openclaw/ui/",
            token=token,
            message="OpenClaw started"
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Start failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/openclaw/status", response_model=OpenClawStatusResponse)
async def get_moltbot_status():
    """Get gateway status - no auth required"""
    running = check_gateway_running()
    if running:
        return OpenClawStatusResponse(
            running=True,
            pid=SupervisorClient.get_pid(),
            provider=gateway_state["provider"],
            started_at=gateway_state["started_at"],
            controlUrl="/api/openclaw/ui/"
        )
    return OpenClawStatusResponse(running=False)


@api_router.post("/openclaw/stop")
async def stop_moltbot():
    """Stop gateway - no auth required"""
    global gateway_state

    if not check_gateway_running():
        return {"ok": True, "message": "Not running"}

    SupervisorClient.stop()
    clear_gateway_env()

    gateway_state["token"] = None
    gateway_state["provider"] = None
    gateway_state["started_at"] = None

    return {"ok": True, "message": "Stopped"}


@api_router.get("/openclaw/token")
async def get_moltbot_token():
    """Get token - no auth required"""
    if not check_gateway_running():
        raise HTTPException(status_code=404, detail="Not running")
    return {"token": gateway_state.get("token")}


if WHATSAPP_ENABLED:
    @api_router.get("/openclaw/whatsapp/status")
    async def get_whatsapp_connection_status():
        return get_whatsapp_status()


# ============== Proxy Endpoints ==============

@api_router.api_route("/openclaw/ui/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "HEAD"])
async def proxy_moltbot_ui(request: Request, path: str = ""):
    """Proxy to Control UI - no auth required"""
    if not check_gateway_running():
        return HTMLResponse("<h1>OpenClaw not running</h1><a href='/'>Start</a>", status_code=503)

    target_url = f"http://127.0.0.1:{MOLTBOT_PORT}/{path}"
    if request.query_params:
        target_url += f"?{request.query_params}"

    async with httpx.AsyncClient() as client:
        try:
            headers = dict(request.headers)
            headers.pop("host", None)
            headers.pop("content-length", None)

            response = await client.request(
                method=request.method,
                url=target_url,
                headers=headers,
                content=await request.body(),
                timeout=30.0
            )

            exclude_headers = {"content-encoding", "content-length", "transfer-encoding", "connection"}
            response_headers = {k: v for k, v in response.headers.items() if k.lower() not in exclude_headers}

            content = response.content
            content_type = response.headers.get("content-type", "")
            current_token = gateway_state.get("token", "")

            if "text/html" in content_type:
                content_str = content.decode('utf-8', errors='ignore')
                ws_override = f'''
<script>
window.__MOLTBOT_PROXY_TOKEN__ = "{current_token}";
window.__MOLTBOT_PROXY_WS_URL__ = (window.location.protocol === 'https:' ? 'wss:' : 'ws:') + '//' + window.location.host + '/api/openclaw/ws';
(function() {{
    const originalWS = window.WebSocket;
    window.WebSocket = function(url, protocols) {{
        let finalUrl = url;
        if (url.includes(':18789')) finalUrl = window.__MOLTBOT_PROXY_WS_URL__;
        return new originalWS(finalUrl, protocols);
    }};
    window.WebSocket.prototype = originalWS.prototype;
    window.WebSocket.CONNECTING = originalWS.CONNECTING;
    window.WebSocket.OPEN = originalWS.OPEN;
    window.WebSocket.CLOSING = originalWS.CLOSING;
    window.WebSocket.CLOSED = originalWS.CLOSED;
}})();
</script>
'''
                if '</head>' in content_str:
                    content_str = content_str.replace('</head>', ws_override + '</head>')
                else:
                    content_str = ws_override + content_str
                content = content_str.encode('utf-8')

            return Response(
                content=content,
                status_code=response.status_code,
                headers=response_headers,
                media_type=response.headers.get("content-type")
            )
        except httpx.RequestError as e:
            logger.error(f"Proxy error: {e}")
            raise HTTPException(status_code=502, detail="Connection failed")


@api_router.get("/openclaw/ui")
async def proxy_moltbot_ui_root():
    return Response(status_code=307, headers={"Location": "/api/openclaw/ui/"})


@api_router.websocket("/openclaw/ws")
async def websocket_proxy(websocket: WebSocket):
    """WebSocket proxy - no auth required"""
    await websocket.accept()

    if not check_gateway_running():
        await websocket.close(code=1013, reason="Not running")
        return

    token = gateway_state.get("token")
    moltbot_ws_url = f"ws://127.0.0.1:{MOLTBOT_PORT}/"

    try:
        extra_headers = {"X-Auth-Token": token} if token else {}
        
        async with websockets.connect(
            moltbot_ws_url,
            ping_interval=20,
            ping_timeout=20,
            additional_headers=extra_headers or None
        ) as moltbot_ws:

            async def client_to_moltbot():
                try:
                    while True:
                        data = await websocket.receive()
                        if data["type"] == "websocket.receive":
                            if "text" in data:
                                await moltbot_ws.send(data["text"])
                            elif "bytes" in data:
                                await moltbot_ws.send(data["bytes"])
                        elif data["type"] == "websocket.disconnect":
                            break
                except WebSocketDisconnect:
                    pass

            async def moltbot_to_client():
                try:
                    async for message in moltbot_ws:
                        if websocket.client_state == WebSocketState.CONNECTED:
                            if isinstance(message, str):
                                await websocket.send_text(message)
                            else:
                                await websocket.send_bytes(message)
                except ConnectionClosed:
                    pass

            done, pending = await asyncio.wait(
                [asyncio.create_task(client_to_moltbot()), asyncio.create_task(moltbot_to_client())],
                return_when=asyncio.FIRST_COMPLETED
            )
            for task in pending:
                task.cancel()

    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        try:
            if websocket.client_state == WebSocketState.CONNECTED:
                await websocket.close()
        except:
            pass


# Include router
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup_event():
    global gateway_state
    logger.info("No-Auth MoltBot starting...")
    
    SupervisorClient.reload_config()
    
    if SupervisorClient.status():
        logger.info("Gateway already running")
        try:
            with open(CONFIG_FILE, 'r') as f:
                config = json.load(f)
            gateway_state["token"] = config.get("gateway", {}).get("auth", {}).get("token")
        except:
            pass


@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Shutting down - gateway continues via supervisor")
    client.close()
