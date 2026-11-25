#!/usr/bin/env bash
cd "$(dirname "$0")/.."
python3 server/server.py --host 0.0.0.0 --port 5000
