# Wireshark investigations — perform and record your own evidence

Capture only your own local lab traffic. Do not capture private conversations. Use display filter `tcp.port == 5000` for OrbitChat.

## 1. TCP connection establishment
1. Start the server: `py server/server.py --host 0.0.0.0 --port 5000`.
2. Start Wireshark on the loopback adapter (Windows Npcap Loopback Adapter) or active lab interface.
3. Start a new desktop/CLI client.
4. Identify SYN, SYN-ACK and ACK. Record both endpoint IPs/ports and sequence/acknowledgement values from your own capture.
5. Save `experiment1_handshake.pcapng`.

## 2. Packet loss and retransmission
On a Linux lab VM only, install `iproute2`, then apply controlled impairment to a test interface. Example for loopback (behaviour varies by setup):

```bash
sudo tc qdisc replace dev lo root netem loss 5%
tc qdisc show dev lo
```

Exchange messages or run the TCP benchmark. Filter with `tcp.analysis.retransmission`. Remove impairment afterwards: `sudo tc qdisc del dev lo root`.

## 3. Normal versus abrupt termination
Capture a normal `/quit` or Disconnect action and inspect FIN/ACK. Then terminate a test client process abruptly and inspect whether RST or another close pattern appears. Explain how the server's `finally` cleanup removes the client and updates presence. Exact packet patterns depend on OS/socket state.

## 4. Flow control and performance
Run repeated messages/benchmark under two documented conditions. Inspect TCP advertised receive-window fields and compare measured latency/throughput. Record test hardware, payload size, message count and conditions. Do not invent values.

## Useful filters

- `tcp.flags.syn == 1`
- `tcp.analysis.retransmission`
- `tcp.flags.fin == 1`
- `tcp.flags.reset == 1`
- `tcp.port == 5000`

Save original PCAPNG files and annotated screenshots with packet numbers. Record observations, not copied example sequence numbers.
