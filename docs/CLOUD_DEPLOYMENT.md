# Cloud deployment runbook (AWS example)

**Deployment is a required next step and is not performed by this source ZIP.** Do not claim a public hostname/IP until you have provisioned and tested it.

## Suggested architecture

```text
Desktop clients (different networks)
        │ TCP :5000
        ▼
AWS security group (inbound TCP 5000 from test client IPs only)
        │
        ▼
Ubuntu EC2 instance — Python server process
        │
        └── server.log / systemd service
```

## Steps
1. Check current AWS Free Tier eligibility, region pricing and EC2/EBS/network charges before creating resources. Set a billing budget/alert. Free-tier terms change and eligibility is account-specific.
2. Launch a small Ubuntu EC2 instance. Create an SSH key pair and restrict SSH (TCP 22) to your own public IP only.
3. In the security group, allow TCP 5000 only from the public IPs needed for the demonstration. Do not expose administrative ports to `0.0.0.0/0`.
4. Connect by SSH, install Python 3, copy the `server/` folder, and run `python3 server.py --host 0.0.0.0 --port 5000` for initial testing.
5. For persistence, configure a systemd service with a dedicated unprivileged account, restart policy and logs. Keep secrets in environment/configuration outside Git.
6. Add the instance public IPv4/DNS and port 5000 to each desktop client. Test from at least two separate clients and capture evidence.
7. Document region, instance type, security group rules, server IP/DNS, port, startup/restart/shutdown commands and actual estimated cost.
8. Stop or terminate the instance and delete unused EBS volumes, snapshots, elastic IPs and security resources when finished.

## Security limitation
This prototype's raw TCP channel is not encrypted with TLS. Restrict inbound access to known test IPs and use non-sensitive demonstration messages. For production/public use, add TLS with certificate validation (or a secure gateway/VPN) before exposing chat traffic broadly. Do not describe the current prototype as end-to-end encrypted.

## Evidence checklist
- [ ] Cloud architecture diagram annotated with clients, TCP path, compute and port.
- [ ] Redacted server hostname/IP and TCP port.
- [ ] Security-group screenshot with restricted inbound rules.
- [ ] Two clients exchanging messages over the deployed server.
- [ ] Restart/reconnect evidence and server logs.
- [ ] Pricing estimate and resource cleanup evidence.
