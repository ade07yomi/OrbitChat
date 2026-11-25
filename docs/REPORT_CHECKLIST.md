# Technical report checklist

1. Title page, course, department and project title.
2. Introduction, problem statement, objectives and transport-layer learning outcomes.
3. Functional/non-functional requirements.
4. Labeled architecture diagram and explanation of sockets, IP addresses, ports and concurrent threads.
5. TCP implementation and NDJSON message protocol, including fragmented/coalesced read handling.
6. Validation, malformed frame handling, disconnect and reconnect behaviour.
7. TCP versus UDP analysis: all seven assignment questions, including the additional framing, UDP loss/order and TCP failure caveats.
8. Four Wireshark investigations with original PCAPNG evidence and annotated screenshots.
9. TCP/UDP 100-message comparison with raw measurements, test conditions and limitations.
10. Cloud architecture, provisioning, security-group rules, TLS limitation, cost estimate and cleanup.
11. Testing table: at least three simultaneous clients, join/reconnect, malformed input, split/combined frames, normal/abrupt close and cloud test.
12. Challenges, limitations, conclusion and references.

Only include results actually measured by you. Do not fabricate packet numbers, latency, throughput, cloud hostnames or screenshots.
