
"""Browser-based OrbitChat: authenticated chat and WebRTC call signalling."""

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Dict

from fastapi import (
    FastAPI,
    HTTPException,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

DB_PATH = Path(
    os.getenv(
        "ORBITCHAT_DB_PATH",
        str(BASE_DIR.parent / "data" / "orbitchat.db"),
    )
)

DB_PATH.parent.mkdir(parents=True, exist_ok=True)

SESSION_SECRET = os.getenv(
    "ORBITCHAT_SESSION_SECRET",
    "local-development-secret-change-before-deploy",
)

COOKIE_SECURE = (
    os.getenv("ORBITCHAT_COOKIE_SECURE", "false").lower() == "true"
)

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")

PBKDF2_ITERATIONS = 310_000
MAX_MESSAGE_LENGTH = 2000


# --------------------------------------------------
# FASTAPI APPLICATION
# --------------------------------------------------

app = FastAPI(title="OrbitChat Browser")

app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    session_cookie="orbitchat_session",
    max_age=60 * 60 * 24 * 7,
    same_site="lax",
    https_only=COOKIE_SECURE,
)

app.mount(
    "/static",
    StaticFiles(directory=str(STATIC_DIR)),
    name="static",
)


# --------------------------------------------------
# LIVE CONNECTION AND CALL REGISTRIES
# --------------------------------------------------

# One active browser socket per account in this
# single-process classroom deployment.
active: Dict[str, WebSocket] = {}

# Each participant points to the other participant.
# Example: calls["Alice"] = "Bob"
#          calls["Bob"] = "Alice"
calls: Dict[str, str] = {}


# --------------------------------------------------
# DATABASE
# --------------------------------------------------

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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_salt BLOB NOT NULL,
                password_hash BLOB NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def password_hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )


def public_user(row):
    return {
        "id": row["id"],
        "username": row["username"],
    }


def get_user_by_username(username):
    with db() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE username = ? COLLATE NOCASE",
            (username,),
        ).fetchone()


def get_user_by_id(user_id):
    with db() as conn:
        return conn.execute(
            "SELECT id, username FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()


# --------------------------------------------------
# REQUEST SECURITY
# --------------------------------------------------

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
            detail="Request origin was not accepted.",
        )


# --------------------------------------------------
# STARTUP AND HTTP ROUTES
# --------------------------------------------------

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

    return {
        "authenticated": True,
        "username": user["username"],
    }


@app.post("/api/register")
async def register(request: Request):
    require_same_origin(request)

    body = await request.json()

    username = str(body.get("username", "")).strip()
    password = body.get("password", "")

    if not USERNAME_RE.fullmatch(username):
        raise HTTPException(
            400,
            "Username must be 3-20 characters: letters, numbers or underscores.",
        )

    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise HTTPException(
            400,
            "Password must be between 8 and 128 characters.",
        )

    salt = secrets.token_bytes(16)
    digest = password_hash(password, salt)

    try:
        with db() as conn:
            cur = conn.execute(
                """
                INSERT INTO users
                (username, password_salt, password_hash)
                VALUES (?, ?, ?)
                """,
                (username, salt, digest),
            )

            user_id = cur.lastrowid

    except sqlite3.IntegrityError:
        raise HTTPException(
            409,
            "That username is already registered.",
        )

    request.session.clear()
    request.session["user_id"] = user_id

    return {
        "ok": True,
        "username": username,
    }


@app.post("/api/login")
async def login(request: Request):
    require_same_origin(request)

    body = await request.json()

    username = str(body.get("username", "")).strip()
    password = body.get("password", "")

    row = get_user_by_username(username)

    if not row or not isinstance(password, str):
        raise HTTPException(
            401,
            "Incorrect username or password.",
        )

    candidate = password_hash(
        password,
        row["password_salt"],
    )

    if not hmac.compare_digest(
        candidate,
        row["password_hash"],
    ):
        raise HTTPException(
            401,
            "Incorrect username or password.",
        )

    request.session.clear()
    request.session["user_id"] = row["id"]

    return {
        "ok": True,
        "username": row["username"],
    }


@app.post("/api/logout")
async def logout(request: Request):
    require_same_origin(request)

    request.session.clear()

    return {"ok": True}


# --------------------------------------------------
# WEBSOCKET HELPERS
# --------------------------------------------------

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
    await broadcast(
        {
            "type": "users",
            "users": sorted(active.keys()),
        }
    )


async def send_call_error(ws: WebSocket, message: str):
    await send_json(
        ws,
        {
            "type": "call_error",
            "message": message,
        },
    )


async def send_call_signal(
    target_name: str,
    sender_name: str,
    signal: str,
    data=None,
):
    """Send a WebRTC signalling message to one participant."""

    target_socket = active.get(target_name)

    if not target_socket:
        return False

    try:
        await send_json(
            target_socket,
            {
                "type": "call_signal",
                "from": sender_name,
                "signal": signal,
                "data": data if isinstance(data, dict) else {},
            },
        )

        return True

    except Exception:
        return False


def clear_call(username: str):
    """Remove both sides of a participant's active call."""

    partner = calls.pop(username, None)

    if partner:
        if calls.get(partner) == username:
            calls.pop(partner, None)

    return partner


# --------------------------------------------------
# WEBSOCKET CHAT AND VOICE CALLS
# --------------------------------------------------

@app.websocket("/ws")
async def websocket_chat(ws: WebSocket):

    await ws.accept()
    session = ws.scope.get("session", {})
    user_id = session.get("user_id")

    user = get_user_by_id(user_id) if user_id else None

    if not user:
        await ws.close(
            code=4401,
            reason="Please log in first.",
        )
        return

    username = user["username"]

    if username in active:
        await ws.close(
            code=4409,
            reason="This account is already connected.",
        )
        return

    active[username] = ws

    await send_json(
        ws,
        {
            "type": "welcome",
            "username": username,
            "message": f"Welcome, {username}!",
        },
    )

    await broadcast(
        {
            "type": "system",
            "message": f"{username} joined the room",
        },
        exclude=ws,
    )

    await send_users()

    try:
        while True:

            payload = await ws.receive_json()

            if not isinstance(payload, dict):
                await send_json(
                    ws,
                    {
                        "type": "error",
                        "message": "Invalid message format.",
                    },
                )
                continue

            message_type = payload.get("type")

            # --------------------------------------
            # EXISTING TEXT CHAT
            # --------------------------------------

            if message_type == "chat":

                message = payload.get("message")

                if not isinstance(message, str) or not message.strip():
                    await send_json(
                        ws,
                        {
                            "type": "error",
                            "message": "Message cannot be empty.",
                        },
                    )
                    continue

                message = message.strip()

                if len(message) > MAX_MESSAGE_LENGTH:
                    await send_json(
                        ws,
                        {
                            "type": "error",
                            "message": "Message exceeds 2000 characters.",
                        },
                    )
                    continue

                await broadcast(
                    {
                        "type": "chat",
                        "username": username,
                        "message": message,
                    }
                )

                continue

            # --------------------------------------
            # VOICE CALL SIGNALLING
            # --------------------------------------

            if message_type == "call_signal":

                target_name = payload.get("to")
                signal = payload.get("signal")
                signal_data = payload.get("data", {})

                allowed_signals = {
                    "offer",
                    "answer",
                    "ice",
                    "reject",
                    "cancel",
                    "end",
                    "state",
                }

                if signal not in allowed_signals:
                    await send_call_error(
                        ws,
                        "Invalid call signal.",
                    )
                    continue

                if (
                    not isinstance(target_name, str)
                    or target_name not in active
                    or target_name == username
                ):
                    await send_call_error(
                        ws,
                        "That user is not available.",
                    )
                    continue

                if not isinstance(signal_data, dict):
                    await send_call_error(
                        ws,
                        "Invalid call data.",
                    )
                    continue

                # ----------------------------------
                # OUTGOING CALL
                # ----------------------------------

                if signal == "offer":

                    if username in calls:
                        await send_call_error(
                            ws,
                            "You are already in a call.",
                        )
                        continue

                    if target_name in calls:
                        await send_call_error(
                            ws,
                            "That user is already in another call.",
                        )
                        continue

                    # Reserve both participants before
                    # forwarding the offer.
                    calls[username] = target_name
                    calls[target_name] = username

                    delivered = await send_call_signal(
                        target_name,
                        username,
                        "offer",
                        signal_data,
                    )

                    if not delivered:
                        clear_call(username)

                        await send_call_error(
                            ws,
                            "The other user could not receive your call.",
                        )
                        continue

                    # Tell the caller that the other
                    # participant is being notified.
                    await send_call_signal(
                        username,
                        target_name,
                        "state",
                        {"state": "ringing"},
                    )

                    continue

                # ----------------------------------
                # VALIDATE EXISTING CALL
                # ----------------------------------

                if (
                    calls.get(username) != target_name
                    or calls.get(target_name) != username
                ):
                    await send_call_error(
                        ws,
                        "There is no active call with that user.",
                    )
                    continue

                # ----------------------------------
                # ANSWER
                # ----------------------------------

                if signal == "answer":

                    delivered = await send_call_signal(
                        target_name,
                        username,
                        "answer",
                        signal_data,
                    )

                    if not delivered:
                        clear_call(username)

                        await send_call_error(
                            ws,
                            "The other participant is no longer available.",
                        )
                        continue

                    # Synchronize both call screens.
                    await send_call_signal(
                        username,
                        target_name,
                        "state",
                        {"state": "connecting"},
                    )

                    await send_call_signal(
                        target_name,
                        username,
                        "state",
                        {"state": "connecting"},
                    )

                    continue

                # ----------------------------------
                # ICE CANDIDATES
                # ----------------------------------

                if signal == "ice":

                    delivered = await send_call_signal(
                        target_name,
                        username,
                        "ice",
                        signal_data,
                    )

                    if not delivered:
                        await send_call_error(
                            ws,
                            "Could not deliver the connection information.",
                        )

                    continue

                # ----------------------------------
                # CALL STATE UPDATES
                # ----------------------------------

                if signal == "state":

                    state = signal_data.get("state")

                    if state not in {
                        "connecting",
                        "connected",
                    }:
                        await send_call_error(
                            ws,
                            "Invalid call state.",
                        )
                        continue

                    await send_call_signal(
                        target_name,
                        username,
                        "state",
                        {"state": state},
                    )

                    continue

                # ----------------------------------
                # REJECT, CANCEL OR END CALL
                # ----------------------------------

                if signal in {
                    "reject",
                    "cancel",
                    "end",
                }:

                    await send_call_signal(
                        target_name,
                        username,
                        signal,
                        {},
                    )

                    clear_call(username)

                    # Notify the person who initiated
                    # the action that the call has ended.
                    await send_call_signal(
                        username,
                        target_name,
                        "state",
                        {"state": "ended"},
                    )

                    continue

            # --------------------------------------
            # UNKNOWN MESSAGE
            # --------------------------------------

            await send_json(
                ws,
                {
                    "type": "error",
                    "message": "Unsupported message type.",
                },
            )

    except WebSocketDisconnect:
        pass

    except Exception as error:
        print(f"WebSocket error for {username}: {error}")

    finally:

        # Only clean up if this is still the user's
        # currently registered socket.
        if active.get(username) is ws:

            active.pop(username, None)

            # If the user was in a call, notify the
            # other participant and release both sides.
            partner = clear_call(username)

            if partner:
                await send_call_signal(
                    partner,
                    username,
                    "end",
                    {},
                )

            # Notify everyone about the disconnection.
            await broadcast(
                {
                    "type": "system",
                    "message": f"{username} left the room",
                }
            )

            await send_users()
