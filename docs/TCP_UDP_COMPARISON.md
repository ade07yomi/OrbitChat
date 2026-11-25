# TCP versus UDP comparison experiment

The chat itself remains TCP. The separate `transport_benchmark.py` tool sends numbered request/reply messages using TCP or UDP.

## Run
Terminal 1 (TCP): `py experiments/transport_benchmark.py server --protocol tcp --host 127.0.0.1 --port 6000`
Terminal 2 (TCP): `py experiments/transport_benchmark.py client --protocol tcp --host 127.0.0.1 --port 6000 --count 100 --csv tcp_results.csv`

Stop the TCP receiver. Repeat with `--protocol udp`, saving `udp_results.csv`. Run baseline first, then a controlled-loss test on an isolated lab interface if appropriate. Do not impair a shared/public network.

Record sent, received, lost, order, average round-trip time, interface, OS, test conditions and repeat count. UDP does not provide delivery/order/retransmission guarantees; TCP provides reliable ordered byte-stream delivery but cannot guarantee an application-level message was processed if a connection fails at an ambiguous point. Results are observations for this setup, not universal protocol performance claims.
