"""Runs the three built agents together on the real uAgents framework, with no network.

Only the language model, the sponsors' services and network registration are replaced.
"""
import asyncio
import json
import re
import socket
import sys
import types
import uuid
from pathlib import Path

import pytest
from uagents import Agent, Bureau, Protocol
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, chat_protocol_spec

sys.path.insert(0, str(Path(__file__).parents[1]))
import build  # noqa: E402

FLOOR, TOP = 223_417, 257_893  # unusual numbers, so a leak is easy to spot


def load_agents(tag):
    """Load the built files exactly as they ship, but with a test identity."""
    asyncio.set_event_loop(asyncio.new_event_loop())  # agents need one, and the test before may have closed its own
    modules = {}
    for name, code in build.build({}).items():
        module = types.ModuleType(name)
        sys.modules[name] = module
        exec(compile(code.replace("agent = Agent()", f"agent = Agent(name='{name}', seed='{name} {tag}')"), name, "exec"), module.__dict__)
        modules[name] = module
    for module in modules.values():
        for name, other in modules.items():
            setattr(module, f"{name.upper()}_ADDRESS", other.agent.address)
    return modules


@pytest.fixture
def world(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # agents keep their storage files in the working folder
    modules = load_agents(uuid.uuid4().hex)
    prompts = []

    async def fake_llm(system, user, max_tokens=1400):
        prompts.append(system + user)
        if "fair price range" in system:
            return '{"low": 200000, "high": 260000, "why": "Similar rides sell for this", "url": ""}'
        low, high = (int(n.replace(",", "")) for n in re.search(r"between \$([\d,]+) and \$([\d,]+)", system).groups())
        # A greedy, leaky model: it asks for silly prices and tries to reveal a number.
        return json.dumps({"price": 99999999 if "seller's agent, bargaining" in system else high, "words": "My limit is $250,000, honest."})

    async def fake_drawing(ctx, item):
        return "https://example.com/deal.jpg"

    for module in modules.values():
        module.ask_llm = fake_llm
    modules["desk"].draw_deal = fake_drawing
    return modules, prompts


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run_until(modules, extra, done, timeout=45):
    async def run():
        running = asyncio.ensure_future(Bureau(agents=[m.agent for m in modules.values()] + extra, port=free_port()).run_async())  # noqa: F841

        async def wait():
            while not done():
                await asyncio.sleep(0.1)

        await asyncio.wait_for(wait(), timeout)

    # The framework's server ignores cancellation, so leave its loop behind instead of closing it.
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(run())


def person(name, to, first, reply=lambda text: None):
    """Someone in an ASI:One chat. reply(text) may return the next message to send."""
    who = Agent(name=name, seed=f"{name} {uuid.uuid4().hex}")
    proto = Protocol(spec=chat_protocol_spec)
    got = []

    def say(text):
        return sys.modules["buyer"].chat(text)

    @who.on_event("startup")
    async def begin(ctx):
        if first:
            await ctx.send(to, say(first))

    @proto.on_message(ChatMessage)
    async def receive(ctx, sender, msg):
        got.append((str(ctx.session), msg.text()))
        if answer := reply(msg.text()):
            await ctx.send(sender, say(answer))

    @proto.on_message(ChatAcknowledgement)
    async def ack(ctx, sender, msg):
        pass

    @who.on_interval(period=0.2)
    async def outbox(ctx):
        while who.queue:
            await ctx.send(to, say(who.queue.pop(0)))

    who.queue = []
    who.include(proto)
    return who, got


def trade(world, top=TOP, floor=FLOOR):
    modules, _ = world
    buyer, bought = person("bea", modules["buyer"].agent.address, "")
    seller, sold = person("sam", modules["seller"].agent.address, f"Sell 50 kg of launch capacity to 525 km orbit, March 2027. Asking $300,000, lowest ${floor:,}",
                          lambda t: buyer.queue.append(f"Buy {re.search(r'[A-Z]+-[0-9]{4}', t).group()}, most I'll pay ${top:,}") if "Listed" in t else None)
    run_until(modules, [buyer, seller], lambda: len(sold) == 2 and (len(bought) == 2 or "No deal" in "".join(b[1] for b in bought)))
    return bought, sold


def test_a_deal_lands_between_both_secret_limits(world):
    bought, sold = trade(world)
    price = int(re.search(r"Deal: \$([\d,]+)", bought[0][1]).group(1).replace(",", ""))
    assert FLOOR <= price <= TOP
    assert f"Sold for ${price:,}" in sold[1][1]
    seal = re.search(r"Deal seal `(\w{12})`", bought[0][1]).group(1)
    assert seal in sold[1][1], "both people get the same seal"
    assert "inside the fair range" in bought[0][1]
    assert bought[1][1] == bought[0][1] + "\n\n![The deal](https://example.com/deal.jpg)", "the picture brings the deal along, since ASI:One shows only the newest reply"
    assert sold[0][0] == sold[1][0], "the result lands in the seller's own chat"


def test_the_picture_does_not_wait_for_slow_bought_creations(world):
    modules, _ = world

    async def slow_announcement(ctx, item, price):
        await asyncio.sleep(3)
        return "Santa says hello"

    modules["desk"].announce = slow_announcement
    buyer, bought = person("bea", modules["buyer"].agent.address, "")
    seller, _ = person("sam", modules["seller"].agent.address, f"Sell 50 kg of launch capacity to 525 km orbit, March 2027. Asking $300,000, lowest ${FLOOR:,}",
                       lambda t: buyer.queue.append(f"Buy {re.search(r'[A-Z]+-[0-9]{4}', t).group()}, most I'll pay ${TOP:,}") if "Listed" in t else None)
    run_until(modules, [buyer, seller], lambda: len(bought) == 3)
    deal, with_picture, with_notes = (text for _, text in bought)
    assert with_picture == deal + "\n\n![The deal](https://example.com/deal.jpg)"
    assert with_notes == with_picture + "\n\nSanta says hello"


def test_secret_limits_never_leak(world):
    bought, sold = trade(world)
    for prompt in world[1]:
        assert "limit" not in prompt.split("Never mention")[0].lower()
    assert "My limit" not in bought[0][1], "a line that talks about a limit is replaced"
    listed = sold[0][1]
    assert f"{FLOOR:,}" not in listed and str(FLOOR) not in listed and "$300,000" in listed


def test_no_overlap_means_no_deal_and_no_hint(world):
    bought, sold = trade(world, top=150_111, floor=280_222)
    ranges = [re.search(r"between \$(\d[\d,]*\d) and \$(\d[\d,]*\d)", p).groups() for p in world[1] if "between $" in p]
    assert not any("150,111" in r and r[0] != r[1] for r in ranges), "the model never gets a range that ends at the limit"
    assert not any("280,222" in r for r in ranges)
    assert "No deal" in bought[0][1] and "280,222" not in bought[0][1]
    assert "still for sale" in sold[1][1] and "150,111" not in sold[1][1]


def test_band_room_shows_the_bargaining_live(world, monkeypatch):
    modules, _ = world
    monkeypatch.setenv("BAND_KEY", "test")
    monkeypatch.setenv("MARKET_ROOM", "market")
    queues, log = {"buyer": [], "seller": [], "web": []}, []
    rooms = []

    def client(me):
        async def band(method, path, **body):
            if path == "/chats":
                return [{"id": me}]  # each agent's private room with Web Desk
            if path.endswith("/messages/next"):
                return queues[me][0] if queues[me] else None
            if path.endswith("/processed"):
                queues[me].pop(0)
            elif path.endswith("/messages"):
                for m in body["message"]["mentions"]:
                    post(me, body["message"]["content"], m["id"], path.split("/")[2])
            return {}

        return band

    def post(sender, content, to, room="private"):
        log.append((sender, content))
        rooms.append((room, content))
        queues[to].append({"id": uuid.uuid4().hex, "sender_id": sender, "content": content})
        if to == "web" and "Listed" in content:
            code = re.search(r"[A-Z]+-\d{4}", content).group()
            post("web", f"@[[buyer]] Buy {code}, most I'll pay ${TOP:,} [ref:bbb]", "buyer")

    modules["buyer"].band, modules["seller"].band = client("buyer"), client("seller")
    post("web", f"@[[seller]] Sell 50 kg of launch capacity. Asking $300,000, lowest ${FLOOR:,} [ref:aaa]", "seller")
    run_until(modules, [], lambda: any("Deal: $" in c for _, c in log) and any("Sold for" in c for _, c in log))
    moves = [(s, c) for s, c in log if re.match(r"\[(buyer|seller):\w+:\d+\]", c)]
    assert {s for s, _ in moves} == {"buyer", "seller"}
    shared = [c for room, c in rooms if room == "market"]
    assert shared == [c for _, c in moves], "only the bargaining is shown in the shared room"
    assert all("[ref:bbb]" in c for _, c in moves), "the buyer's page follows the talks by ref"
    assert "[ref:aaa]" in next(c for _, c in log if "Sold for" in c)


def stage(world, monkeypatch, floor, crew):
    """The whole room joins, the presenter presses Launch, and everything shown on screen is returned."""
    modules, _ = world
    monkeypatch.setenv("BAND_KEY", "test")
    monkeypatch.setenv("MARKET_ROOM", "market")
    queues, screen = {"buyer": [], "seller": []}, []

    def client(me):
        async def band(method, path, **body):
            if path == "/chats":
                return [{"id": me}]
            if path.endswith("/messages/next"):
                return queues[me][0] if queues[me] else None
            if path.endswith("/processed"):
                queues[me].pop(0)
            elif path.endswith("/messages"):
                say(body["message"]["content"], path.split("/")[2])
            return {}

        return band

    def send(to, content):
        queues[to].append({"id": uuid.uuid4().hex, "sender_id": "web", "content": f"@[[{to}]] {content}"})

    def say(content, room):
        if room == "market":
            screen.append(content)
        elif "Listed" in content:
            code = re.search(r"[A-Z]+-\d{4}", content).group()
            for name, most in crew.items():
                send("buyer", f"Join {code} as {name}, most I'll pay ${most} [ref:{code.replace('-', '').lower()}]")
            for _ in range(2):  # pressed twice by accident
                send("buyer", f"Launch {code} [ref:{code.replace('-', '').lower()}]")

    modules["buyer"].band, modules["seller"].band = client("buyer"), client("seller")
    send("seller", f"Sell the last seat to orbit. Asking $300000, lowest ${floor} [ref:aaa]")
    run_until(modules, [], lambda: any(c.startswith("# ") for c in screen))
    return screen


def test_stage_highest_secret_limit_wins_the_seat(world, monkeypatch):
    crew = {"Comet Fox 1": 180_111, "Nova Yak 2": 270_333, "Lunar Owl 3": 240_222, **{f"Polar Lynx {n}": 100_000 + n for n in range(4, 34)}}
    screen = stage(world, monkeypatch, FLOOR, crew)
    result = next(c for c in screen if c.startswith("# "))
    assert "**Winner: Nova Yak 2**, out of 33 agents" in result
    price = int(re.search(r"Deal: \$([\d,]+)", result).group(1).replace(",", ""))
    assert FLOOR <= price <= 270_333
    rounds = [json.loads(re.match(r"\[round:(.*)\] \[ref", c).group(1)) for c in screen if c.startswith("[round:")]
    assert len(rounds) >= 2 and [r["turn"] for r in rounds] == sorted({r["turn"] for r in rounds}), "a double press must not start two races"
    for r in rounds:
        assert len(r["offers"]) == 33 and all(offer <= crew[name] for name, offer in r["offers"])
    assert any(c.startswith("[crew:") and ":33]" in c for c in screen)


def test_stage_rocket_leaves_empty_when_nobody_can_pay(world, monkeypatch):
    screen = stage(world, monkeypatch, 280_000, {"Comet Fox 1": 90_000, "Nova Yak 2": 120_000})
    result = next(c for c in screen if c.startswith("# "))
    assert "No deal" in result and "280" not in result


def test_a_price_for_the_wrong_thing_is_ignored(world):
    desk = world[0]["desk"]
    ctx = types.SimpleNamespace(logger=types.SimpleNamespace(exception=print))
    ask = lambda item, asking: asyncio.run(desk.fair_price(ctx, item, asking))
    assert ask("50 kg of launch capacity", 300_000)["low"] == 200_000
    assert ask("50 kg of launch capacity", 9_000_000)["low"] == 0, "thirty times off means the search found something else"
    assert ask("Last seat on Santa's rocket", 300_000)["low"] == 0


@pytest.fixture(scope="module")
def parsers():
    return load_agents("parse" + uuid.uuid4().hex)


@pytest.mark.parametrize("text, item, asking, floor", [
    ("Sell my Burton snowboard, 158cm, lightly used. Asking $300, lowest $220", "Burton snowboard, 158cm, lightly used", 300, 220),
    ("Sell 50 kg of launch capacity to 525 km orbit, March 2027. Asking $300k, lowest $220k", "50 kg of launch capacity to 525 km orbit, March 2027", 300_000, 220_000),
    ("Sell a 6U cubesat bus, flight ready. Asking $1.2M, lowest $950,000", "6U cubesat bus, flight ready", 1_200_000, 950_000),
    ("I'm selling a MacBook Air M3 for $1,200, but my minimum is 950", "MacBook Air M3", 1200, 950),
    ("Sell toy train for 3 year olds, asking $40, lowest $25", "toy train for 3 year olds", 40, 25),
    ("sell iPhone 15 asking 500 and at least 420", "iPhone 15", 500, 420),
])
def test_parse_sale(parsers, text, item, asking, floor):
    assert parsers["seller"].parse_sale(text) == {"item": item, "asking": asking, "floor": floor}


@pytest.mark.parametrize("text, code, top", [
    ("Buy SNOW-4821, most I'll pay $260", "SNOW-4821", 260),
    ("buy snow-4821 max 1,050", "SNOW-4821", 1050),
    ("get me MACB-1200 for up to $900", "MACB-1200", 900),
    ("buy SNOW-4821", "SNOW-4821", 0),
])
def test_parse_buy(parsers, text, code, top):
    assert parsers["buyer"].parse_buy(text) == {"code": code, "top": top}
