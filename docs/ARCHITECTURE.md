# OrbitChat architecture

```text
┌─────────────────────────┐       TCP / IPv4 :5000       ┌────────────────────────┐
│ Electron desktop client │ ◄──────────────────────────► │ Python TCP chat server │
│ HTML + CSS + JS         │  NDJSON frames over socket   │ threaded client handler│
└─────────────────────────┘                              └───────────┬────────────┘
                                                                    │
                                               ┌────────────────────┴───────────┐
                                               │ shared connected-client table │
                                               │ broadcast + presence + logs   │
                                               └────────────────────────────────┘

Python CLI client ───────────────── TCP / IPv4 :5000 ────────────────┘
```

The server creates one handler thread per accepted TCP connection. Each connection has its own send lock to prevent concurrent broadcast writes from interleaving. A shared lock protects the active-client dictionary. The UI is presentation only; the chat payloads are sent over a TCP stream socket.

## Transport-layer mapping

- IP address identifies the host.
- TCP port 5000 identifies the server process/service.
- A TCP connection is identified by the endpoint pair (source IP/port and destination IP/port).
- TCP provides ordered, reliable byte-stream delivery while the connection remains viable.
- NDJSON is the application-level framing mechanism; TCP itself does not preserve JSON message boundaries.
