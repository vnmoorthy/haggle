"""Run one real deal and one real stage show through the published web app: python live_test.py https://the-site"""
import random
import sys
import time

import requests

from deploy import setting

SITE = sys.argv[1].rstrip("/")
API = SITE + "/api/haggle"


def post(**body):
    reply = requests.post(API, json=body, timeout=40)
    if reply.status_code != 202:
        sys.exit(f"{body.get('action')} failed: {reply.status_code} {reply.text[:200]}")
    return reply.json()


def follow(ref, done, seconds=150):
    start = time.time()
    while time.time() - start < seconds:
        reply = requests.get(API, params={"ref": ref}, timeout=40)
        if reply.ok and done(reply.json()):
            return reply.json(), round(time.time() - start, 1)
        time.sleep(1.5)
    sys.exit(f"Nothing after {seconds} seconds. Last answer: {reply.status_code} {reply.text[:400]}")


def sell(item, asking, lowest):
    listed, took = follow(post(action="sell", item=item, asking=asking, lowest=lowest)["ref"], lambda r: r["messages"])
    code = listed["messages"][0].split("Listed: ")[1].split()[0]
    print(f"Listed {code} in {took}s")
    return code


for page in ("/", "/stage", "/join", "/render.js"):
    print(page, requests.get(SITE + page, timeout=30).status_code)

print("\n--- One buyer, one seller ---")
code = sell("50 kg of launch capacity to 525 km orbit, March 2027", 300000, 220000)
deal = post(action="buy", code=code, most=262000)["ref"]
result, took = follow(deal, lambda r: any(m.startswith("# ") for m in r["messages"]))
for move in result["moves"]:
    print(f"{move['who']:>6} {move['kind']:<6} ${move['price']:,}  {move['words']}")
print(f"Finished in {took}s\n{result['messages'][-1].split("**How it went**")[0]}")
drawn, took = follow(deal, lambda r: r["picture"])
print(f"Picture {took}s later: {drawn['picture']} ({requests.get(drawn['picture'], timeout=40).status_code})")

print("\n--- Santa's last seat, with 12 agents ---")
code = sell("Last seat on Santa's rocket, North Pole Spaceport, Christmas Eve", 300000, 180000)
limits = {}
for _ in range(12):
    most = random.randrange(90000, 290000, 1000)
    limits[post(action="join", code=code, most=most)["name"]] = most
ref = code.replace("-", "").lower()
shown, took = follow(ref, lambda r: r["crew"]["count"] == len(limits))
print(f"All {len(limits)} agents on board after {took}s")
post(action="launch", code=code, pin=setting("STAGE_PIN"))
result, took = follow(ref, lambda r: any(m.startswith(("# 🤝", "# 🚶")) for m in r["messages"]))
for move in result["moves"]:
    print(f"{move['who']:>6} {move['kind']:<6} ${move['price']:,}  {move['words']}")
best = max(limits, key=limits.get)
print(f"Finished in {took}s, {len(result['rounds'])} rounds. Highest secret limit: {best}")
print(result["messages"][-1][:420])
assert all(offer <= limits[name] for r in result["rounds"] for name, offer in r["offers"]), "an offer went over a limit"
