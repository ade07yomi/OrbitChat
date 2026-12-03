
"""
ORBITCHAT UDP - Terminal Chat and TCP/UDP Benchmark

CHAT:
  py udp_chat.py server --host 0.0.0.0 --port 5001
  py udp_chat.py client --host 127.0.0.1 --port 5001 --name Alice

BENCHMARK:
  py udp_chat.py bench-server --udp-port 6001 --tcp-port 6002
  py udp_chat.py bench-client --protocol udp --port 6001 --count 100
  py udp_chat.py bench-client --protocol tcp --port 6002 --count 100

CONTROLLED APPLICATION-LEVEL DISCARD:
  Add --drop-every 10 to the benchmark client command.

This benchmark uses application-level ACK messages for measurement.
These are NOT built-in UDP acknowledgements.
"""

import argparse
import json
import socket
import threading
import time


def encode(data):
    return json.dumps(data).encode("utf-8")


def decode(data):
    try:
        return json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


# ---------------- UDP CHAT ----------------

class UDPChatServer:
    def __init__(self, host, port):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((host, port))
        self.clients = {}
        print(f"[UDP SERVER] Listening on {host}:{port}")

    def send(self, endpoint, data):
        self.sock.sendto(encode(data), endpoint)

    def broadcast(self, data):
        for endpoint in list(self.clients):
            try:
                self.send(endpoint, data)
            except OSError:
                pass

    def run(self):
        try:
            while True:
                raw, endpoint = self.sock.recvfrom(65535)
                msg = decode(raw)

                if not isinstance(msg, dict):
                    continue

                kind = msg.get("type")

                if kind == "join":
                    name = str(msg.get("name", "Guest"))[:24]
                    self.clients[endpoint] = name

                    self.send(endpoint, {
                        "type": "system",
                        "text": f"Welcome, {name}!"
                    })

                    self.broadcast({
                        "type": "system",
                        "text": f"{name} joined the chat."
                    })

                    self.broadcast({
                        "type": "users",
                        "users": list(self.clients.values())
                    })

                elif kind == "chat" and endpoint in self.clients:
                    self.broadcast({
                        "type": "chat",
                        "name": self.clients[endpoint],
                        "text": str(msg.get("text", ""))[:2000],
                        "time": time.time()
                    })

                elif kind == "users" and endpoint in self.clients:
                    self.send(endpoint, {
                        "type": "users",
                        "users": list(self.clients.values())
                    })

                elif kind == "leave":
                    name = self.clients.pop(endpoint, None)
                    if name:
                        self.broadcast({
                            "type": "system",
                            "text": f"{name} left the chat."
                        })

        except KeyboardInterrupt:
            print("\n[UDP SERVER] Stopped.")
        finally:
            self.sock.close()


class UDPChatClient:
    def __init__(self, host, port, name):
        self.server = (host, port)
        self.name = name
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(0.5)
        self.running = True

        self.sock.sendto(encode({
            "type": "join",
            "name": name
        }), self.server)

        threading.Thread(
            target=self.receive,
            daemon=True
        ).start()

        print(f"Connected to UDP server {host}:{port}")
        print("Commands: /users and /quit")

    def receive(self):
        while self.running:
            try:
                raw, _ = self.sock.recvfrom(65535)
                msg = decode(raw)

                if not isinstance(msg, dict):
                    continue

                if msg.get("type") == "chat":
                    print(
                        f"\n{msg.get('name')}: "
                        f"{msg.get('text')}"
                    )

                elif msg.get("type") == "system":
                    print(f"\n[*] {msg.get('text')}")

                elif msg.get("type") == "users":
                    print(
                        "\nOnline: "
                        + ", ".join(msg.get("users", []))
                    )

                print("> ", end="", flush=True)

            except socket.timeout:
                continue
            except OSError:
                break

    def run(self):
        try:
            while True:
                message = input("> ").strip()

                if not message:
                    continue

                if message == "/quit":
                    break

                kind = "users" if message == "/users" else "chat"

                payload = {"type": kind}

                if kind == "chat":
                    payload["text"] = message

                self.sock.sendto(encode(payload), self.server)

        except (KeyboardInterrupt, EOFError):
            pass
        finally:
            self.running = False

            try:
                self.sock.sendto(
                    encode({"type": "leave"}),
                    self.server
                )
            except OSError:
                pass

            self.sock.close()
            print("\nDisconnected.")


# ---------------- BENCHMARK SERVER ----------------

class BenchmarkServer:
    def __init__(self, host, udp_port, tcp_port, drop_every=0):
        self.host = host
        self.drop_every = max(0, drop_every)
        self.counter = 0

        self.udp = socket.socket(
            socket.AF_INET,
            socket.SOCK_DGRAM
        )
        self.udp.bind((host, udp_port))

        self.tcp = socket.socket(
            socket.AF_INET,
            socket.SOCK_STREAM
        )
        self.tcp.setsockopt(
            socket.SOL_SOCKET,
            socket.SO_REUSEADDR,
            1
        )
        self.tcp.bind((host, tcp_port))
        self.tcp.listen()

        print(f"[BENCHMARK] UDP receiver: {host}:{udp_port}")
        print(f"[BENCHMARK] TCP receiver: {host}:{tcp_port}")
        print(f"[BENCHMARK] Drop every: {self.drop_every or 'none'}")

    def should_drop(self):
        self.counter += 1
        return (
            self.drop_every > 0
            and self.counter % self.drop_every == 0
        )

    def udp_loop(self):
        while True:
            raw, address = self.udp.recvfrom(65535)
            msg = decode(raw)

            if not isinstance(msg, dict):
                continue

            if msg.get("type") != "probe":
                continue

            if self.should_drop():
                print(f"[UDP] Application discarded #{msg['seq']}")
                continue

            self.udp.sendto(
                encode({
                    "type": "ack",
                    "seq": msg["seq"]
                }),
                address
            )

    def handle_tcp(self, connection):
        buffer = b""

        try:
            while True:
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

                    if self.should_drop():
                        print(
                            f"[TCP] Application discarded "
                            f"#{msg['seq']}"
                        )
                        continue

                    response = encode({
                        "type": "ack",
                        "seq": msg["seq"]
                    }) + b"\n"

                    connection.sendall(response)

        except OSError:
            pass
        finally:
            connection.close()

    def tcp_loop(self):
        while True:
            connection, _ = self.tcp.accept()

            threading.Thread(
                target=self.handle_tcp,
                args=(connection,),
                daemon=True
            ).start()

    def run(self):
        threading.Thread(
            target=self.udp_loop,
            daemon=True
        ).start()

        threading.Thread(
            target=self.tcp_loop,
            daemon=True
        ).start()

        print("[BENCHMARK] Both receivers are running.")

        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\nBenchmark server stopped.")
            self.udp.close()
            self.tcp.close()


# ---------------- BENCHMARK CLIENT ----------------

def benchmark_client(protocol, host, port, count, interval, timeout):
    count = max(100, count)

    sent_at = {}
    acknowledged = {}
    ack_order = []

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

    print(
        f"\n[{protocol.upper()} TEST] "
        f"Sending {count} numbered messages..."
    )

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

        time.sleep(max(0, interval))

    deadline = time.monotonic() + timeout
    buffer = b""

    while time.monotonic() < deadline:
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
        except OSError:
            break

        for raw in messages:
            msg = decode(raw)

            if not isinstance(msg, dict):
                continue

            sequence = msg.get("seq")

            if (
                msg.get("type") == "ack"
                and sequence in sent_at
                and sequence not in acknowledged
            ):
                latency = (
                    time.perf_counter_ns() - sent_at[sequence]
                ) / 1_000_000

                acknowledged[sequence] = latency
                ack_order.append(sequence)

    sock.close()

    expected = set(range(1, count + 1))
    received = set(acknowledged)
    missing = sorted(expected - received)

    out_of_order = sum(
        1 for previous, current
        in zip(ack_order, ack_order[1:])
        if current < previous
    )

    latencies = list(acknowledged.values())

    print("\n========== BENCHMARK RESULTS ==========")
    print(f"Protocol:                  {protocol.upper()}")
    print(f"Messages sent:             {count}")
    print(f"ACKs received:             {len(received)}")
    print(f"Missing ACKs:              {len(missing)}")
    print(f"Out-of-order ACKs:         {out_of_order}")
    print(f"Missing sequence numbers: {missing[:40]}")

    if latencies:
        print(f"Average RTT:               {sum(latencies)/len(latencies):.3f} ms")
        print(f"Minimum RTT:               {min(latencies):.3f} ms")
        print(f"Maximum RTT:               {max(latencies):.3f} ms")
    else:
        print("No ACKs received.")

    print("\nInterpretation:")
    print("- ACKs are application-level measurement responses.")
    print("- Missing ACKs do not identify whether the probe or ACK was lost.")
    print("- This receiver-discard test does not simulate network-layer loss.")
    print("- TCP's reliable delivery cannot be assessed by discarding data")
    print("  deliberately at the receiving application.")
    print("=======================================\n")


# ---------------- COMMAND LINE ----------------

def main():
    parser = argparse.ArgumentParser(
        description="OrbitChat UDP and TCP comparison"
    )

    sub = parser.add_subparsers(
        dest="mode",
        required=True
    )

    p = sub.add_parser("server")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=5001)

    p = sub.add_parser("client")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=5001)
    p.add_argument("--name", default="Guest")

    p = sub.add_parser("bench-server")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--udp-port", type=int, default=6001)
    p.add_argument("--tcp-port", type=int, default=6002)
    p.add_argument("--drop-every", type=int, default=0)

    p = sub.add_parser("bench-client")
    p.add_argument("--protocol", choices=["udp", "tcp"], required=True)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--count", type=int, default=100)
    p.add_argument("--interval", type=float, default=0.02)
    p.add_argument("--timeout", type=float, default=3.0)

    args = parser.parse_args()

    if args.mode == "server":
        UDPChatServer(args.host, args.port).run()

    elif args.mode == "client":
        UDPChatClient(
            args.host,
            args.port,
            args.name
        ).run()

    elif args.mode == "bench-server":
        BenchmarkServer(
            args.host,
            args.udp_port,
            args.tcp_port,
            args.drop_every
        ).run()

    elif args.mode == "bench-client":
        benchmark_client(
            args.protocol,
            args.host,
            args.port,
            args.count,
            args.interval,
            args.timeout
        )


if __name__ == "__main__":
    main()
