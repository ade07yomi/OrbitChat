"""Browser-based OrbitChat: authenticated chat over WebSockets."""
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Dict

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DB_PATH = Path(os.getenv("ORBITCHAT_DB_PATH", str(BASE_DIR.parent / "data" / "orbitchat.db")))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

SESSION_SECRET = os.getenv("ORBITCHAT_SESSION_SECRET", "local-development-secret-change-before-deploy")
COOKIE_SECURE = os.getenv("ORBITCHAT_COOKIE_SECURE", "false").lower() == "true"
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
PBKDF2_ITERATIONS = 310_000
MAX_MESSAGE_LENGTH = 2000

app = FastAPI(title="OrbitChat Browser")
app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    session_cookie="orbitchat_session",
    max_age=60 * 60 * 24 * 7,
    same_site="lax",
    https_only=COOKIE_SECURE,
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# One active browser socket per account in this single-process classroom deployment.
active: Dict[str, WebSocket] = {}


@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_salt BLOB NOT NULL,
                password_hash BLOB NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)


def password_hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)


def public_user(row):
    return {"id": row["id"], "username": row["username"]}


def get_user_by_username(username):
    with db() as conn:
        return conn.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username,)).fetchone()


def get_user_by_id(user_id):
    with db() as conn:
        return conn.execute("SELECT id, username FROM users WHERE id = ?", (user_id,)).fetchone()


def require_same_origin(request: Request):
    origin = request.headers.get("origin")

    allowed_origins = {
        "https://web-production-f4c1c579.up.railway.app",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    }

    if origin and origin.rstrip("/") not in allowed_origins:
        raise HTTPException(
            status_code=403,
            detail="Request origin was not accepted."
        )
        
@app.on_event("startup")
async def startup():
    init_db()


@app.get("/")
async def home():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/me")
async def me(request: Request):
    user_id = request.session.get("user_id")
    if not user_id:
        return {"authenticated": False}
    user = get_user_by_id(user_id)
    if not user:
        request.session.clear()
        return {"authenticated": False}
    return {"authenticated": True, "username": user["username"]}


@app.post("/api/register")
async def register(request: Request):
    require_same_origin(request)
    body = await request.json()
    username = str(body.get("username", "")).strip()
    password = body.get("password", "")
    if not USERNAME_RE.fullmatch(username):
        raise HTTPException(400, "Username must be 3–20 characters: letters, numbers or underscores.")
    if not isinstance(password, str) or len(password) < 8 or len(password) > 128:
        raise HTTPException(400, "Password must be between 8 and 128 characters.")
    salt = secrets.token_bytes(16)
    digest = password_hash(password, salt)
    try:
        with db() as conn:
            cur = conn.execute(
                "INSERT INTO users (username, password_salt, password_hash) VALUES (?, ?, ?)",
                (username, salt, digest),
            )
            user_id = cur.lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(409, "That username is already registered.")
    request.session.clear()
    request.session["user_id"] = user_id
    return {"ok": True, "username": username}


@app.post("/api/login")
async def login(request: Request):
    require_same_origin(request)
    body = await request.json()
    username = str(body.get("username", "")).strip()
    password = body.get("password", "")
    row = get_user_by_username(username)
    if not row or not isinstance(password, str):
        raise HTTPException(401, "Incorrect username or password.")
    candidate = password_hash(password, row["password_salt"])
    if not hmac.compare_digest(candidate, row["password_hash"]):
        raise HTTPException(401, "Incorrect username or password.")
    request.session.clear()
    request.session["user_id"] = row["id"]
    return {"ok": True, "username": row["username"]}


@app.post("/api/logout")
async def logout(request: Request):
    require_same_origin(request)
    request.session.clear()
    return {"ok": True}


async def send_json(ws: WebSocket, payload):
    await ws.send_json(payload)


async def broadcast(payload, exclude=None):
    stale = []
    for username, socket in list(active.items()):
        if socket is exclude:
            continue
        try:
            await send_json(socket, payload)
        except Exception:
            stale.append((username, socket))
    for username, socket in stale:
        if active.get(username) is socket:
            active.pop(username, None)


async def send_users():
    await broadcast({"type": "users", "users": sorted(active.keys())})


@app.websocket("/ws")
async def websocket_chat(ws: WebSocket):
    session = ws.scope.get("session", {})
    user_id = session.get("user_id")
    user = get_user_by_id(user_id) if user_id else None
    if not user:
        await ws.close(code=4401, reason="Please log in first.")
        return

    username = user["username"]
    if username in active:
        await ws.close(code=4409, reason="This account is already connected.")
        return

    await ws.accept()
    active[username] = ws
    await send_json(ws, {"type": "welcome", "username": username, "message": f"Welcome, {username}!"})
    await broadcast({"type": "system", "message": f"{username} joined the room"}, exclude=ws)
    await send_users()

    try:
        while True:
            payload = await ws.receive_json()
            if payload.get("type") != "chat":
                await send_json(ws, {"type": "error", "message": "Unsupported message type."})
                continue
            message = payload.get("message")
            if not isinstance(message, str) or not message.strip():
                await send_json(ws, {"type": "error", "message": "Message cannot be empty."})
                continue
            message = message.strip()
            if len(message) > MAX_MESSAGE_LENGTH:
                await send_json(ws, {"type": "error", "message": "Message exceeds 2000 characters."})
                continue
            await broadcast({
                "type": "chat",
                "username": username,
                "message": message,
            })
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        if active.get(username) is ws:
            active.pop(username, None)
            await broadcast({"type": "system", "message": f"{username} left the room"})
            await send_users()

