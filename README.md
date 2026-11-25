# OrbitChat — CSC 423 Multi-User TCP Chat Application

OrbitChat is a desktop-style group messaging application with a polished Electron interface and a native Python TCP multi-client server. The desktop client uses a TCP stream socket and newline-delimited JSON (NDJSON) framing. A separate Python command-line client is included for independent testing.

## What's included

- `desktop/` — Electron Windows desktop application (React is intentionally not required; the renderer is lightweight HTML/CSS/JS).
- `server/server.py` — Python threaded TCP server; supports multiple simultaneous users, unique usernames, broadcast chat, online-user updates, join/leave notifications, validation and logs.
- `client/client.py` — independent Python TCP CLI client.
- `experiments/transport_benchmark.py` — separate TCP/UDP 100-message comparison tool.
- `docs/` — architecture, protocol, Wireshark lab, cloud deployment and report checklist.
- `scripts/` — server launch helpers.

## Requirements

- Windows 10/11 64-bit (desktop packaging), Python 3.10+, Node.js 20+ and npm.
- Internet is required once to install Electron build dependencies. The desktop application itself loads local files and does not require a web server.

## Start the TCP server (Windows)

1. Install Python 3.10+ and ensure the `py` command works.
2. Open this folder in File Explorer.
3. Double-click `scripts/start_server_windows.bat`, or run:

   ```powershell
   py server/server.py --host 0.0.0.0 --port 5000
   ```

Keep this terminal open. The server listens on TCP port 5000. For a second computer on the same LAN, use the server computer's LAN IPv4 address in the desktop app and allow inbound TCP 5000 in Windows Firewall for a trusted private network only.

## Run the desktop app in development

```powershell
cd desktop
npm install
npm start
```

In the app, enter a username (3–20 letters, numbers or underscores), server address `127.0.0.1`, and port `5000`. Start another app instance or use the CLI client with a different username to test multi-user messaging.

## Build the Windows installer (.exe)

On a Windows machine:

```powershell
cd desktop
npm install
npm run dist
```

The installer is written to `desktop/release/OrbitChat Setup 1.0.0.exe` (exact filename may include version/architecture). Electron packaging is performed on the target operating system. The ZIP includes the complete source and packaging configuration; the compiled Windows installer is not pre-generated in this source bundle.

## Test with the Python client

With the server running, open another terminal:

```powershell
py client/client.py --host 127.0.0.1 --port 5000 --username Tester02
```

Run multiple clients with distinct usernames. Chat messages are broadcast to every connected client.

## Message protocol (NDJSON)

Each application message is one UTF-8 JSON object followed by a newline (`\n`). TCP is a byte stream, so receivers buffer bytes until newline delimiters; one `recv()` may contain part of a frame or several frames. The server and desktop client both implement buffering.

Join: `{"type":"join","username":"Busayo"}`  
Chat: `{"type":"chat","message":"Hello everyone"}`  
Leave: `{"type":"leave"}`

Server events include `welcome`, `system`, `users`, `chat`, and `error`.

## Important assignment boundaries

- The group chat uses TCP sockets; UDP is only a separate comparison experiment and does not replace the chat transport.
- The local application is not yet deployed to AWS/Azure/GCP. Follow `docs/CLOUD_DEPLOYMENT.md` before claiming cloud deployment. A real cloud hostname, security group, cost estimate and two-user evidence must be added after deployment.
- TLS is not implemented in this teaching prototype. Do not send sensitive/private content over an untrusted network. The cloud deployment guide explains the limitation and safe restricted testing.
- Packet captures and screenshots must be generated from your own tests; no fabricated evidence is included.

## Logs and safety

The server writes `server.log` in its current working directory. Never expose real private conversations in screenshots or captures. Only perform packet-loss/network impairment experiments on your own lab machine or an authorized network.

## Browser version (additional)

A browser-accessible version with self-registration, login and a shared WebSocket chat room is included in `webapp/`. It is separate from the original TCP/Electron implementation. See `WEB_DEPLOYMENT.md` for local testing and cloud deployment. The original TCP server, desktop client, CLI client and TCP/UDP benchmark remain in place.
