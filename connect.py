"""Connect each running agent's mailbox to Agentverse, using the key in .env instead of the Inspector: python connect.py"""
import sys

import requests

from deploy import PROFILES, setting
from run_local import PORTS


def connect() -> bool:
    worked = True
    for name, port in PORTS.items():
        reply = requests.post(f"http://127.0.0.1:{port}/connect", json={"user_token": setting("AGENTVERSE_API_KEY"), "agent_type": "mailbox"}, timeout=60)
        ok = reply.ok and reply.json().get("success")
        worked = worked and bool(ok)
        print(f"{PROFILES[name][0]}: {'connected' if ok else f'not connected ({reply.status_code}) {reply.text[:200]}'}")
    return worked


if __name__ == "__main__":
    sys.exit(not connect())
