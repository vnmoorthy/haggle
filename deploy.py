"""Create, update and start the agents on Agentverse.

    python deploy.py             deploy all three agents
    python deploy.py status      show which agents are running
    python deploy.py band-room   create the BAND rooms and bring the agents into them

Needs AGENTVERSE_API_KEY in .env, which git ignores.
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from build import AGENTS, build

ROOT = Path(__file__).parent
API = "https://agentverse.ai/v1/hosting/agents"
BAND = "https://app.band.ai/api/v1/agent"
ADDRESS_FILE = ROOT / "addresses.json"
PROFILES = {
    "seller": ("Haggle Seller", "Sells launch capacity and other space deals. Bargains with buyers' agents and never reveals your lowest price."),
    "buyer": ("Haggle Buyer", "Gets your satellite a cheaper ride to orbit. Bargains with the seller's agent and never reveals the most you'd pay."),
    "desk": ("Haggle Deal Desk", "Estimates the fair price of launch capacity and other space deals, and seals them when both agents sign."),
}
# Which .env keys each agent receives as a hosted secret, and the name it sees them under.
SECRETS = {
    "seller": {"BAND_SELLER_KEY": "BAND_KEY"},
    "buyer": {"BAND_BUYER_KEY": "BAND_KEY", "BAND_MARKET_ROOM": "MARKET_ROOM"},
    "desk": {"GLASSER_API_KEY": "GLASSER_API_KEY", "RUNWARE_API_KEY": "RUNWARE_API_KEY", "CREATIONS": "CREATIONS"},
}


def setting(wanted: str) -> str:
    env = ROOT / ".env"
    for line in env.read_text().splitlines() if env.exists() else []:
        name, _, value = line.partition("=")
        if name.strip() == wanted and value.strip():
            return value.strip().strip("\"'")
    return os.environ.get(wanted, "")


def call(method: str, path: str = "", base: str = API, **body):
    key = setting("AGENTVERSE_API_KEY")
    if not key:
        sys.exit("No key found. Put your Agentverse key after AGENTVERSE_API_KEY= in .env")
    reply = requests.request(method, base + path, json=body or None, headers={"Authorization": f"Bearer {key}"}, timeout=60)
    if not reply.ok:
        sys.exit(f"Agentverse refused {method} {path or '/'}: {reply.status_code} {reply.text[:300]}")
    return reply.json() if reply.content else {}


def create(name: str) -> str:
    title, description = PROFILES[name]
    return call("POST", name=title, short_description=description)["address"]


def upload(name: str, address: str, code: str) -> str:
    title, description = PROFILES[name]
    call("PUT", f"/{address}", name=title, readme=(ROOT / f"profiles/{name}.md").read_text(), short_description=description)
    call("PUT", f"/{address}/code", code=json.dumps([{"language": "python", "name": "agent.py", "value": code}]))
    skipped = []
    for source, secret in SECRETS[name].items():
        if setting(source):
            call("POST", base="https://agentverse.ai/v1/hosting/secrets", address=address, name=secret, secret=setting(source))
        else:
            skipped.append(source)
    started = call("POST", f"/{address}/start")
    note = f"  (off until you add {', '.join(skipped)})" if skipped else ""
    return f"{title}: {'running' if started.get('running') else 'NOT running'}  {address}{note}"


def make_band_room() -> None:
    """Each BAND key tells us which agent it belongs to, so only the keys are needed."""
    def band(key, method, path, **body):
        return requests.request(method, BAND + path, json=body or None, headers={"X-API-Key": setting(key)}, timeout=30)

    ids = {}
    for who in ("BUYER", "SELLER", "WEB_DESK"):
        me = band(f"BAND_{who}_KEY", "GET", "/me")
        if not me.ok:
            sys.exit(f"BAND didn't accept BAND_{who}_KEY ({me.status_code})")
        ids[who] = me.json()["data"]["id"]
        print(f"BAND_{who}_KEY belongs to", me.json()["data"]["name"])
    if len(set(ids.values())) < 3:
        sys.exit("Two of the BAND keys belong to the same agent. Each agent needs its own.")
    # A person's secret limit only passes through the private room they share with their own agent.
    plan = {"BAND_SELLER_ROOM": ("Haggle: seller's desk (private)", "SELLER", ["WEB_DESK"]),
            "BAND_BUYER_ROOM": ("Haggle: buyer's desk (private)", "BUYER", ["WEB_DESK"]),
            "BAND_MARKET_ROOM": ("Haggle: live market", "BUYER", ["SELLER", "WEB_DESK"])}
    rooms = {}
    for name, (title, owner, guests) in plan.items():
        rooms[name] = setting(name)
        if not rooms[name]:
            made = band(f"BAND_{owner}_KEY", "POST", "/chats", chat={"title": title})
            made.raise_for_status()
            rooms[name] = made.json()["data"]["id"]
        for guest in guests:
            added = band(f"BAND_{owner}_KEY", "POST", f"/chats/{rooms[name]}/participants", participant={"participant_id": ids[guest], "role": "member"})
            print(f"{title}: {guest}", "is in" if added.ok or added.status_code == 409 else f"was not added: {added.status_code} {added.text[:200]}")
    saved = {**{f"BAND_{who}_ID": i for who, i in ids.items()}, **rooms}
    lines = [l for l in (ROOT / ".env").read_text().splitlines() if l.partition("=")[0] not in saved]
    (ROOT / ".env").write_text("\n".join(lines + [f"{k}={v}" for k, v in saved.items()]) + "\n")


def main(command: str) -> None:
    addresses = json.loads(ADDRESS_FILE.read_text())
    if command == "band-room":
        make_band_room()
    elif command == "status":
        for address in filter(None, addresses.values()):
            info = call("GET", f"/{address}")
            print(f"{info['name']}: {'running' if info['running'] else 'NOT running'}, compiled: {info.get('compiled')}  {address}")
    elif command == "all":
        # One at a time, saving as we go, so a failure never leaves an agent we've lost track of.
        for name in AGENTS:
            if not addresses.get(name):
                addresses[name] = create(name)
                ADDRESS_FILE.write_text(json.dumps(addresses, indent=2) + "\n")
        code = build(addresses)
        with ThreadPoolExecutor(len(AGENTS)) as pool:
            print(*pool.map(lambda n: upload(n, addresses[n], code[n]), AGENTS), sep="\n")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "all")
