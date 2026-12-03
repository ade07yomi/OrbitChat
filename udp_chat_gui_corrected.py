"""

ORBITCHAT UDP - Tkinter Desktop Application



Features:

- Modern dark OrbitChat-inspired interface

- UDP multi-user chat

- Live sent/received datagram counters

- Source/destination endpoint and payload-size log

- Separate 100+ message TCP/UDP benchmark

- Baseline and controlled application-discard tests



Run:

    py udp_chat_gui.py



Default chat port: 5001

Default benchmark ports: UDP 6001, TCP 6002

"""



import json

import socket

import threading

import time

import tkinter as tk

from tkinter import ttk, messagebox





BG = "#0B1220"

PANEL = "#111C2E"

PANEL2 = "#19283E"

ACCENT = "#43D9C3"

TEXT = "#E8EEF7"
FG = TEXT

MUTED = "#91A0B7"

WARNING = "#F4B860"





def encode(data):

    return json.dumps(data).encode("utf-8")





def decode(data):

    try:

        return json.loads(data.decode("utf-8"))

    except (ValueError, UnicodeDecodeError):

        return None





class OrbitUDPApp:



    def __init__(self, root):

        self.root = root

        self.root.title("OrbitChat UDP | Datagram Lab")

        self.root.geometry("1120x760")

        self.root.minsize(900, 650)

        self.root.configure(bg=BG)



        self.chat_server = None

        self.chat_server_running = False

        self.chat_clients = {}



        self.client_sock = None

        self.client_running = False

        self.connected = False

        self.username = "Guest"

        self.server_endpoint = None



        self.sent_count = 0

        self.received_count = 0



        self.bench_udp = None

        self.bench_tcp = None

        self.bench_running = False

        self.bench_counts = {"udp": 0, "tcp": 0}

        self.bench_lock = threading.Lock()



        self._build()

        self.root.protocol("WM_DELETE_WINDOW", self.close)



    # ---------------- UI HELPERS ----------------
    def ui(self, callback, *args):

        try:

            self.root.after(0, lambda: callback(*args))

        except tk.TclError:

            pass



    def label(self, parent, text, size=10, color=TEXT, bold=False):

        return tk.Label(

            parent,

            text=text,

            bg=parent.cget("bg"),

            fg=color,

            font=("Segoe UI", size, "bold" if bold else "normal")

        )



    def entry(self, parent, variable, width=16):

        return tk.Entry(

            parent,

            textvariable=variable,

            width=width,

            bg=PANEL2,

            fg=TEXT,

            insertbackground=TEXT,

            relief="flat",

            font=("Segoe UI", 10)

        )



    def button(self, parent, text, command, primary=False):

        return tk.Button(

            parent,

            text=text,

            command=command,

            bg=ACCENT if primary else PANEL2,

            fg=BG if primary else TEXT,

            activebackground="#70E7D5",

            activeforeground=BG,

            relief="flat",

            bd=0,

            padx=13,

            pady=8,

            cursor="hand2",

            font=("Segoe UI", 9, "bold")

        )



    def _build(self):

        header = tk.Frame(self.root, bg=BG)

        header.pack(fill="x", padx=22, pady=(17, 12))



        tk.Label(

            header,

            text="ORBIT",

            bg=BG,

            fg=TEXT,

            font=("Segoe UI", 21, "bold")

        ).pack(side="left")



        tk.Label(

            header,

            text="CHAT  /  UDP LAB",

            bg=BG,

            fg=ACCENT,

            font=("Segoe UI", 10, "bold")

        ).pack(side="left", padx=10, pady=(8, 0))



        tk.Label(

            header,

            text="CONNECTIONLESS DATAGRAM COMMUNICATION",

            bg=BG,

            fg=MUTED,

            font=("Segoe UI", 8)

        ).pack(side="right", pady=(9, 0))



        self._build_connection_panel()

        self._build_statistics()



        notebook = ttk.Notebook(self.root)

        notebook.pack(

            fill="both",

            expand=True,

            padx=22,

            pady=(0, 18)

        )



        self.chat_tab = tk.Frame(notebook, bg=BG)

        self.bench_tab = tk.Frame(notebook, bg=BG)



        notebook.add(self.chat_tab, text="   UDP CHAT   ")

        notebook.add(self.bench_tab, text="   TCP / UDP TEST LAB   ")
        notebook.select(self.chat_tab)



        self._build_chat_tab()

        self._build_benchmark_tab()



    def _build_connection_panel(self):

        panel = tk.Frame(self.root, bg=PANEL, padx=14, pady=11)

        panel.pack(fill="x", padx=22, pady=(0, 12))



        self.host_var = tk.StringVar(value="127.0.0.1")

        self.port_var = tk.StringVar(value="5001")

        self.name_var = tk.StringVar(value="Alice")

        self.status_var = tk.StringVar(value="OFFLINE")



        fields = [

            ("SERVER IP", self.host_var, 19),

            ("UDP PORT", self.port_var, 8),

            ("DISPLAY NAME", self.name_var, 14)

        ]



        for col, (title, variable, width) in enumerate(fields):

            self.label(panel, title, 8, MUTED, True).grid(

                row=0, column=col, sticky="w",

                padx=(0, 12)

            )

            self.entry(panel, variable, width).grid(

                row=1, column=col, sticky="w",

                padx=(0, 12), pady=(5, 0)

            )



        self.button(

            panel, "Start server", self.start_chat_server

        ).grid(row=1, column=3, padx=5, pady=(5, 0))



        self.button(

            panel, "Connect", self.connect, True

        ).grid(row=1, column=4, padx=5, pady=(5, 0))



        self.button(

            panel, "Disconnect", self.disconnect

        ).grid(row=1, column=5, padx=5, pady=(5, 0))



        tk.Label(

            panel,

            textvariable=self.status_var,

            bg=PANEL,

            fg=WARNING,

            font=("Segoe UI", 9, "bold")

        ).grid(row=1, column=6, padx=10)



    def _build_statistics(self):

        panel = tk.Frame(self.root, bg=BG)

        panel.pack(fill="x", padx=22, pady=(0, 12))



        self.sent_var = tk.StringVar(value="0")

        self.received_var = tk.StringVar(value="0")

        self.payload_var = tk.StringVar(value="—")



        items = [

            ("CHAT DATAGRAMS SENT", self.sent_var),

            ("CHAT DATAGRAMS RECEIVED", self.received_var),

            ("LAST PAYLOAD SIZE", self.payload_var)

        ]



        for title, variable in items:

            card = tk.Frame(panel, bg=PANEL, padx=14, pady=9)

            card.pack(side="left", fill="x", expand=True, padx=(0, 8))



            self.label(card, title, 8, MUTED, True).pack(anchor="w")



            tk.Label(

                card,

                textvariable=variable,

                bg=PANEL,

                fg=ACCENT,

                font=("Segoe UI", 18, "bold")

            ).pack(anchor="w")



    def _build_chat_tab(self):

        body = tk.Frame(self.chat_tab, bg=BG)

        body.pack(fill="both", expand=True, padx=10, pady=10)



    # Main conversation panel
        left = tk.Frame(body, bg=BG)

        left.pack(side="left", fill="both", expand=True, padx=(0, 10))



    # Datagram activity panel
        right = tk.Frame(body, bg=BG)

        right.pack(side="right", fill="both", expand=True)



    # Conversation heading
        tk.Label(

            left,

            text="UDP CHAT ROOM",

            bg=BG,

            fg=FG,

            font=("Segoe UI", 12, "bold")

        ).pack(anchor="w", pady=(0, 8))



    # Conversation display
        self.chat = tk.Text(

            left,

            height=20,

            bg=PANEL,

            fg=FG,

            insertbackground=FG,

            wrap="word",

            font=("Consolas", 10),

            state="disabled"

        )

        self.chat.pack(fill="both", expand=True)



    # Message input section
        compose = tk.Frame(left, bg=BG)

        compose.pack(fill="x", pady=(10, 0))



        self.message_var = tk.StringVar()



        self.message_entry = tk.Entry(

            compose,

            textvariable=self.message_var,

            bg=PANEL,

            fg=FG,

            insertbackground=FG,

            font=("Segoe UI", 11),

            relief="flat"

        )

        self.message_entry.pack(

            side="left",

            fill="x",

            expand=True,

            ipady=10,

            padx=(0, 8)

        )



        self.message_entry.bind(

            "<Return>",

            lambda event: self.send_message()

        )



        self.button(

            compose,

            "Send",

            self.send_message,

            True

        ).pack(side="right")



    # Datagram monitor heading
        tk.Label(

            right,

            text="DATAGRAM ACTIVITY MONITOR",

            bg=BG,

            fg=FG,

            font=("Segoe UI", 12, "bold")

        ).pack(anchor="w", pady=(0, 8))



        self.activity = tk.Text(

            right,

            height=20,

            bg=PANEL,

            fg=FG,

            insertbackground=FG,

            wrap="word",

            font=("Consolas", 9),

            state="disabled"

        )

        self.activity.pack(fill="both", expand=True)





    def _build_benchmark_tab(self):

        panel = tk.Frame(

            self.bench_tab,

            bg=PANEL,

            padx=18,

            pady=17

        )

        panel.pack(fill="both", expand=True, padx=10, pady=10)



        self.label(

            panel,

            "Protocol Comparison Laboratory",

            15,

            TEXT,

            True

        ).pack(anchor="w")



        self.label(

            panel,

            "Compare numbered messages over TCP and UDP under the same "

            "application-level test settings.",

            9,

            MUTED

        ).pack(anchor="w", pady=(3, 14))



        controls = tk.Frame(panel, bg=PANEL)

        controls.pack(fill="x")



        self.count_var = tk.StringVar(value="100")

        self.drop_var = tk.StringVar(value="0")



        self.label(controls, "MESSAGE COUNT", 8, MUTED, True).grid(

            row=0, column=0, sticky="w"

        )

        self.label(controls, "DISCARD EVERY Nth MESSAGE", 8, MUTED, True).grid(

            row=0, column=1, sticky="w", padx=(18, 0)

        )



        self.entry(controls, self.count_var, 10).grid(

            row=1, column=0, sticky="w", pady=(5, 0)

        )

        self.entry(controls, self.drop_var, 10).grid(

            row=1, column=1, sticky="w", padx=(18, 0), pady=(5, 0)

        )



        self.button(

            controls,

            "Start test receivers",

            self.start_benchmark_server

        ).grid(row=1, column=2, padx=(20, 5), pady=(5, 0))



        self.button(

            controls,

            "Run UDP test",

            lambda: self.run_benchmark("udp"),

            True

        ).grid(row=1, column=3, padx=5, pady=(5, 0))



        self.button(

            controls,

            "Run TCP test",

            lambda: self.run_benchmark("tcp")

        ).grid(row=1, column=4, padx=5, pady=(5, 0))



        self.bench_status = tk.StringVar(

            value="Benchmark receivers are not running."

        )



        tk.Label(

            panel,

            textvariable=self.bench_status,

            bg=PANEL,

            fg=WARNING,

            font=("Segoe UI", 9, "bold")

        ).pack(anchor="w", pady=(14, 8))



        self.results = tk.Text(

            panel,

            bg="#0D1727",

            fg=TEXT,

            relief="flat",

            wrap="word",

            font=("Consolas", 9),

            padx=12,

            pady=12,

            state="disabled"

        )

        self.results.pack(fill="both", expand=True)



        self.label(

            panel,

            "Experimental note: receiver-side discard is an application-level "

            "simulation, not actual network-layer packet loss. The test ACKs "

            "are application-level measurement responses.",

            8,

            MUTED

        ).pack(anchor="w", pady=(10, 0))



    # ---------------- CHAT LOGGING ----------------
    def append_chat(self, text, tag="other"):

        self.chat.configure(state="normal")

        self.chat.insert("end", text + "\n", tag)

        self.chat.see("end")

        self.chat.configure(state="disabled")



    def log_activity(self, direction, endpoint, size, kind):

        stamp = time.strftime("%H:%M:%S")

        line = (

            f"{stamp} {direction} "

            f"{endpoint[0]}:{endpoint[1]} "

            f"{size}B {kind}"

        )



        self.activity.configure(state="normal")

        self.activity.insert("end", line + "\n")

        self.activity.see("end")



        lines = int(self.activity.index("end-1c").split(".")[0])

        if lines > 180:

            self.activity.delete("1.0", "40.0")



        self.activity.configure(state="disabled")



    def update_counts(self):

        self.sent_var.set(str(self.sent_count))

        self.received_var.set(str(self.received_count))



    # ---------------- CHAT SERVER ----------------
    def start_chat_server(self):

        if self.chat_server_running:

            messagebox.showinfo(

                "UDP server",

                "The chat server is already running."

            )

            return



        try:

            host = self.host_var.get().strip() or "0.0.0.0"

            port = int(self.port_var.get())



            self.chat_server = socket.socket(

                socket.AF_INET,

                socket.SOCK_DGRAM

            )

            self.chat_server.bind((host, port))

            self.chat_server.settimeout(0.5)



            self.chat_server_running = True



            threading.Thread(

                target=self.chat_server_loop,

                daemon=True

            ).start()



            self.append_chat(

                f"UDP server listening on {host}:{port}",

                "system"

            )



            self.status_var.set("SERVER RUNNING")



        except Exception as error:

            messagebox.showerror(

                "Server error",

                str(error)

            )



    def server_send(self, payload, endpoint):

        raw = encode(payload)



        try:

            self.chat_server.sendto(raw, endpoint)

            self.sent_count += 1



            self.ui(self.update_counts)

            self.ui(

                self.log_activity,

                "OUT",

                endpoint,

                len(raw),

                payload.get("type", "reply")

            )



        except OSError:

            pass



    def server_broadcast(self, payload):

        for endpoint in list(self.chat_clients):

            self.server_send(payload, endpoint)



    def chat_server_loop(self):

        while self.chat_server_running:

            try:

                raw, endpoint = self.chat_server.recvfrom(65535)



            except socket.timeout:

                continue



            except OSError:

                break



            self.received_count += 1

            self.ui(self.update_counts)

            self.ui(

                self.log_activity,

                "IN",

                endpoint,

                len(raw),

                "client datagram"

            )



            msg = decode(raw)



            if not isinstance(msg, dict):

                continue



            kind = msg.get("type")

            print(

                f"[SERVER] Sender={endpoint}, "

                f"Registered={endpoint in self.chat_clients}, "

                f"Type={kind}, Message={msg}"

                )



            if kind == "join":

                name = str(msg.get("name", "Guest"))[:24]

                self.chat_clients[endpoint] = name



                self.server_send(

                    {

                        "type": "system",

                        "text": f"Welcome, {name}!"

                    },

                    endpoint

                )



                self.server_broadcast({

                    "type": "system",

                    "text": f"{name} joined the chat."

                })



                self.server_broadcast({

                    "type": "users",

                    "users": list(self.chat_clients.values())

                })



            elif kind == "chat" and endpoint in self.chat_clients:

                print("[SERVER] Broadcasting:", msg.get("text"))

                self.server_broadcast({

                    "type": "chat",

                    "name": self.chat_clients[endpoint],

                    "text": str(msg.get("text", ""))[:2000],

                    "time": time.time()

                })



            elif kind == "users" and endpoint in self.chat_clients:

                self.server_send({

                    "type": "users",

                    "users": list(self.chat_clients.values())

                }, endpoint)



            elif kind == "leave":

                name = self.chat_clients.pop(endpoint, None)



                if name:

                    self.server_broadcast({

                        "type": "system",

                        "text": f"{name} left the chat."

                    })



    # ---------------- CHAT CLIENT ----------------
    def connect(self):

        if self.connected:

            messagebox.showinfo(

                "UDP client",

                "You are already connected."

            )

            return



        try:

            host = self.host_var.get().strip()

            port = int(self.port_var.get())



            self.username = (

                self.name_var.get().strip() or "Guest"

            )



            self.server_endpoint = (host, port)



            self.client_sock = socket.socket(

                socket.AF_INET,

                socket.SOCK_DGRAM

            )

            self.client_sock.settimeout(0.5)



            payload = {

                "type": "join",

                "name": self.username

            }

            raw = encode(payload)



            self.client_sock.sendto(

                raw,

                self.server_endpoint

            )



            self.sent_count += 1

            self.update_counts()



            self.log_activity(

                "OUT",

                self.server_endpoint,

                len(raw),

                "join"

            )



            self.connected = True

            self.client_running = True



            threading.Thread(

                target=self.client_receive_loop,

                daemon=True

            ).start()



            self.status_var.set("CLIENT CONNECTED")



            self.append_chat(

                f"Connecting as {self.username} to {host}:{port}",

                "system"

            )



        except Exception as error:

            messagebox.showerror(

                "Connection error",

                str(error)

            )



    def client_receive_loop(self):

        while self.client_running:

            try:

                raw, endpoint = self.client_sock.recvfrom(65535)



            except socket.timeout:

                continue



            except OSError:

                break



            self.received_count += 1

            self.ui(self.update_counts)



            self.ui(

                self.log_activity,

                "IN",

                endpoint,

                len(raw),

                "server datagram"

            )



            msg = decode(raw)



            if not isinstance(msg, dict):

                continue



            kind = msg.get("type")

            print(

                f"[CLIENT RECEIVED] Type={kind}, "

                f"Payload={msg}"

                )



            if kind == "chat":

                stamp = time.strftime(

                    "%H:%M:%S",

                    time.localtime(msg.get("time", time.time()))

                )



                tag = (

                    "mine"

                    if msg.get("name") == self.username

                    else "other"

                )



                self.ui(

                    self.append_chat,

                    f"[{stamp}] {msg.get('name')}: {msg.get('text')}",

                    tag

                )



            elif kind == "system":

                self.ui(

                    self.append_chat,

                    "• " + msg.get("text", ""),

                    "system"

                )



            elif kind == "users":

                users = ", ".join(msg.get("users", [])) or "none"



                self.ui(

                    self.append_chat,

                    "Online users: " + users,

                    "system"

                )



    def send_message(self):

        message = self.message_var.get().strip()



        if not message:

            return



        if not self.connected:

            messagebox.showwarning(

                "Not connected",

                "Connect to a UDP server first."

            )

            return



        payload = {

            "type": "chat",

            "text": message

        }



        raw = encode(payload)



        try:

            self.client_sock.sendto(

                raw,

                self.server_endpoint

            )



            self.sent_count += 1

            self.update_counts()



            self.payload_var.set(f"{len(raw)} bytes")



            self.log_activity(

                "OUT",

                self.server_endpoint,

                len(raw),

                "chat"

            )



            self.message_var.set("")



        except OSError as error:

            messagebox.showerror(

                "Send error",

                str(error)

            )



    def disconnect(self):

        if self.connected and self.client_sock:

            try:

                raw = encode({"type": "leave"})



                self.client_sock.sendto(

                    raw,

                    self.server_endpoint

                )



                self.sent_count += 1

                self.update_counts()



            except OSError:

                pass



        self.client_running = False

        self.connected = False



        if self.client_sock:

            self.client_sock.close()

            self.client_sock = None



        if not self.chat_server_running:

            self.status_var.set("OFFLINE")



        self.append_chat("Client disconnected.", "system")



    # ---------------- BENCHMARK RECEIVERS ----------------
    def start_benchmark_server(self):

        if self.bench_running:

            messagebox.showinfo(

                "Benchmark",

                "Benchmark receivers are already running."

            )

            return



        try:

            self.bench_udp = socket.socket(

                socket.AF_INET,

                socket.SOCK_DGRAM

            )

            self.bench_udp.bind(("0.0.0.0", 6001))

            self.bench_udp.settimeout(0.5)



            self.bench_tcp = socket.socket(

                socket.AF_INET,

                socket.SOCK_STREAM

            )

            self.bench_tcp.setsockopt(

                socket.SOL_SOCKET,

                socket.SO_REUSEADDR,

                1

            )

            self.bench_tcp.bind(("0.0.0.0", 6002))

            self.bench_tcp.listen()

            self.bench_tcp.settimeout(0.5)



            self.bench_running = True



            threading.Thread(

                target=self.benchmark_udp_loop,

                daemon=True

            ).start()



            threading.Thread(

                target=self.benchmark_tcp_loop,

                daemon=True

            ).start()



            self.bench_status.set(

                "UDP receiver: 6001 | TCP receiver: 6002 | Running"

            )



        except Exception as error:

            self.stop_benchmark_server()

            messagebox.showerror(

                "Benchmark server error",

                str(error)

            )



    def should_discard(self, protocol):

        try:

            every = max(0, int(self.drop_var.get()))

        except ValueError:

            every = 0



        with self.bench_lock:

            self.bench_counts[protocol] += 1

            count = self.bench_counts[protocol]



        return every > 0 and count % every == 0



    def benchmark_udp_loop(self):

        while self.bench_running:

            try:

                raw, address = self.bench_udp.recvfrom(65535)



            except socket.timeout:

                continue



            except OSError:

                break



            msg = decode(raw)



            if not isinstance(msg, dict):

                continue



            if msg.get("type") != "probe":

                continue



            if self.should_discard("udp"):

                continue



            self.bench_udp.sendto(

                encode({

                    "type": "ack",

                    "seq": msg["seq"]

                }),

                address

            )



    def benchmark_tcp_loop(self):

        while self.bench_running:

            try:

                connection, address = self.bench_tcp.accept()



            except socket.timeout:

                continue



            except OSError:

                break



            threading.Thread(

                target=self.handle_benchmark_tcp,

                args=(connection,),

                daemon=True

            ).start()



    def handle_benchmark_tcp(self, connection):

        buffer = b""



        try:

            while self.bench_running:

                chunk = connection.recv(4096)



                if not chunk:

                    break



                buffer += chunk



                while b"\n" in buffer:

                    line, buffer = buffer.split(b"\n", 1)

                    msg = decode(line)



                    if not isinstance(msg, dict):

                        continue



                    if msg.get("type") != "probe":

                        continue



                    if self.should_discard("tcp"):

                        continue



                    connection.sendall(

                        encode({

                            "type": "ack",

                            "seq": msg["seq"]

                        }) + b"\n"

                    )



        except OSError:

            pass



        finally:

            connection.close()



    def stop_benchmark_server(self):

        self.bench_running = False



        for sock in (self.bench_udp, self.bench_tcp):

            if sock:

                try:

                    sock.close()

                except OSError:

                    pass



        self.bench_udp = None

        self.bench_tcp = None



    # ---------------- BENCHMARK CLIENT ----------------
    def run_benchmark(self, protocol):

        if not self.bench_running:

            messagebox.showwarning(

                "Benchmark not started",

                "Click Start test receivers first."

            )

            return



        try:

            count = max(100, int(self.count_var.get()))

            drop = max(0, int(self.drop_var.get()))



        except ValueError:

            messagebox.showerror(

                "Invalid settings",

                "Enter valid whole numbers for message count and discard interval."

            )

            return



        self.bench_status.set(

            f"Running {protocol.upper()} test..."

        )



        threading.Thread(

            target=self.benchmark_client,

            args=(protocol, count, drop),

            daemon=True

        ).start()



    def benchmark_client(self, protocol, count, drop):

        host = "127.0.0.1"

        port = 6001 if protocol == "udp" else 6002



        sent_at = {}

        acknowledgements = {}

        ack_order = []



        try:

            if protocol == "udp":

                sock = socket.socket(

                    socket.AF_INET,

                    socket.SOCK_DGRAM

                )

                sock.settimeout(0.05)



            else:

                sock = socket.socket(

                    socket.AF_INET,

                    socket.SOCK_STREAM

                )

                sock.connect((host, port))

                sock.settimeout(0.05)



            for sequence in range(1, count + 1):

                payload = encode({

                    "type": "probe",

                    "seq": sequence

                })



                sent_at[sequence] = time.perf_counter_ns()



                if protocol == "udp":

                    sock.sendto(payload, (host, port))

                else:

                    sock.sendall(payload + b"\n")



                time.sleep(0.02)



            deadline = time.monotonic() + 4

            buffer = b""



            while (

                time.monotonic() < deadline

                and len(acknowledgements) < count

            ):

                try:

                    if protocol == "udp":

                        raw, _ = sock.recvfrom(65535)

                        messages = [raw]



                    else:

                        chunk = sock.recv(4096)



                        if not chunk:

                            break



                        buffer += chunk

                        messages = []



                        while b"\n" in buffer:

                            line, buffer = buffer.split(b"\n", 1)

                            messages.append(line)



                except socket.timeout:

                    continue



                for raw in messages:

                    msg = decode(raw)



                    if not isinstance(msg, dict):

                        continue



                    sequence = msg.get("seq")



                    if (

                        msg.get("type") == "ack"

                        and sequence in sent_at

                        and sequence not in acknowledgements

                    ):

                        latency = (

                            time.perf_counter_ns()

                            - sent_at[sequence]

                        ) / 1_000_000



                        acknowledgements[sequence] = latency

                        ack_order.append(sequence)



            sock.close()



            received = set(acknowledgements)

            missing = sorted(set(range(1, count + 1)) - received)

            latencies = list(acknowledgements.values())



            out_of_order = sum(

                1

                for previous, current in zip(

                    ack_order,

                    ack_order[1:]

                )

                if current < previous

            )



            result = (

                f"\n========== {protocol.upper()} RESULTS ==========\n"

                f"Messages sent: {count}\n"

                f"ACKs received: {len(received)}\n"

                f"Missing ACKs: {len(missing)}\n"

                f"Out-of-order ACK observations: {out_of_order}\n"

                f"Discard setting: every {drop} message(s)\n"

                f"Missing sequence numbers: {missing[:35]}\n"

            )



            if latencies:

                result += (

                    f"Average application RTT: "

                    f"{sum(latencies)/len(latencies):.3f} ms\n"

                    f"Minimum RTT: {min(latencies):.3f} ms\n"

                    f"Maximum RTT: {max(latencies):.3f} ms\n"

                )

            else:

                result += "No ACK responses received.\n"



            result += (

                "\nInterpretation:\n"

                "- ACKs are application-level measurement responses.\n"

                "- Missing ACKs do not identify which direction lost data.\n"

                "- Receiver discard is not actual network packet loss.\n"

                "- TCP transport retransmission is not measured by this test.\n"

                "==========================================\n"

            )



            self.ui(self.show_benchmark_result, result)



        except Exception as error:

            self.ui(

                self.show_benchmark_result,

                f"Benchmark error: {error}"

            )



    def show_benchmark_result(self, result):

        self.results.configure(state="normal")

        self.results.insert("end", result)

        self.results.see("end")

        self.results.configure(state="disabled")



        self.bench_status.set("Benchmark completed.")



    # ---------------- SHUTDOWN ----------------
    def close(self):

        self.disconnect()



        self.chat_server_running = False



        if self.chat_server:

            try:

                self.chat_server.close()

            except OSError:

                pass



        self.stop_benchmark_server()

        self.root.destroy()





if __name__ == "__main__":

    root = tk.Tk()

    app = OrbitUDPApp(root)

    root.mainloop()
