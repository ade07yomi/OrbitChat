import argparse
import csv
import socket
import time
from datetime import datetime

def run_server(host, port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((host, port))

    print(f"UDP receiver listening on {host}:{port}")
    print("Waiting for messages... Press Ctrl+C to stop.")

    try:
        while True:
            data, address = sock.recvfrom(1024)
            message = data.decode()
            print(f"Received: {message} from {address}")

            # Echo the message back to the sender
            sock.sendto(data, address)
    except KeyboardInterrupt:
        print("\nUDP receiver stopped.")
    finally:
        sock.close()


def run_client(host, port, count, csv_file):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(0.5)

    sent_times = {}
    received = {}
    send_order = []

    print(f"Sending {count} UDP messages to {host}:{port}")

    for number in range(1, count + 1):
        message = f"MSG:{number:03d}"
        sent_times[number] = time.perf_counter()
        send_order.append(number)

        sock.sendto(message.encode(), (host, port))
        print(f"Sent: {message}")
        time.sleep(0.01)

    print("\nCollecting replies...")

    end_time = time.time() + 3

    while time.time() < end_time:
        try:
            data, _ = sock.recvfrom(1024)
            message = data.decode()

            if message.startswith("MSG:"):
                number = int(message.split(":")[1])

                if number in sent_times and number not in received:
                    received[number] = (
                        time.perf_counter() - sent_times[number]
                    ) * 1000

        except socket.timeout:
            continue

    sock.close()

    missing = sorted(set(sent_times) - set(received))
    received_order = list(received.keys())
    in_order = received_order == sorted(received_order)

    with open(csv_file, "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["Message Number", "Status", "Latency (ms)"])

        for number in range(1, count + 1):
            if number in received:
                writer.writerow([
                    number, "Received", round(received[number], 3)
                ])
            else:
                writer.writerow([number, "Lost", ""])

    print("\n========== UDP TEST RESULTS ==========")
    print(f"Messages sent:       {count}")
    print(f"Messages received:   {len(received)}")
    print(f"Messages missing:    {len(missing)}")
    print(f"Received in order:   {in_order}")

    if received:
        average = sum(received.values()) / len(received)
        print(f"Average RTT:         {average:.3f} ms")

    print(f"Missing message IDs: {missing}")
    print(f"Results saved to:    {csv_file}")
    print("======================================")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="mode", required=True)

    server = subparsers.add_parser("server")
    server.add_argument("--host", default="0.0.0.0")
    server.add_argument("--port", type=int, default=6001)

    client = subparsers.add_parser("client")
    client.add_argument("--host", default="127.0.0.1")
    client.add_argument("--port", type=int, default=6001)
    client.add_argument("--count", type=int, default=100)
    client.add_argument("--csv", default="udp_100_baseline.csv")

    args = parser.parse_args()

    if args.mode == "server":
        run_server(args.host, args.port)
    else:
        run_client(args.host, args.port, args.count, args.csv)