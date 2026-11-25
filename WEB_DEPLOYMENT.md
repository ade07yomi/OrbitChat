# OrbitChat browser version — deployment notes

This is an additional browser application. The original TCP server, Electron desktop client, Python CLI client and transport benchmark are preserved in their existing folders.

## Local test (Windows PowerShell)

From the `OrbitChat` project root:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
$env:ORBITCHAT_SESSION_SECRET = "replace-this-with-a-long-random-secret-for-local-testing"
$env:ORBITCHAT_DB_PATH = "$PWD\data\orbitchat.db"
$env:ORBITCHAT_COOKIE_SECURE = "false"
py -m uvicorn webapp.app:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000` in two separate browser sessions. Create two different accounts, then exchange messages.

## Railway deployment

1. Push this project folder to a private or public GitHub repository.
2. Create a Railway project and deploy the repository as a service.
3. Set the start command to:
   `uvicorn webapp.app:app --host 0.0.0.0 --port $PORT`
4. Add environment variables:
   - `ORBITCHAT_SESSION_SECRET`: a long, random secret; do not commit it.
   - `ORBITCHAT_COOKIE_SECURE`: `true`
   - `ORBITCHAT_DB_PATH`: `/data/orbitchat.db`
5. Add a Railway persistent volume mounted at `/data`. This keeps registered accounts when the service restarts or is redeployed.
6. Generate a public HTTPS domain in Railway.
7. Open the HTTPS domain and test registration, login, two-browser chat, logout and login again.

Do not share the public link until the above tests pass. The browser chat uses HTTPS/WSS on the same public service; it does not use the raw TCP port 5000.

## Important scope and security notes

- The existing TCP server and Electron client have not been converted or removed.
- The browser app uses a separate WebSocket transport because browser JavaScript cannot open arbitrary raw TCP sockets.
- Passwords are stored as salted PBKDF2-HMAC-SHA256 hashes, not plaintext.
- The session cookie is HTTP-only and signed. Set `ORBITCHAT_COOKIE_SECURE=true` behind HTTPS.
- SQLite is appropriate for a small classroom demonstration. The provided in-memory online-user list is for a single application process; do not scale this service horizontally without shared presence/pub-sub infrastructure.
- This is a student demonstration prototype, not a production messaging service. Add rate limiting, account recovery, monitoring and a managed database before public production use.
