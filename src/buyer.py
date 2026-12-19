"""Haggle Buyer: gets your payload a better price, and guards the most you'd pay."""

HELP = """🛰️ **I get your payload a better price, and I never reveal the most you'd pay.**

Give me a listing code and your top price:

`Buy LAUNC-4821, most I'll pay $260,000`

I'll check what it's worth, bargain with the seller's agent, and bring back a signed deal or walk away. Ask Haggle Seller for `listings` to see what's for sale."""

agent = Agent()
crew = Protocol(name="HaggleTalks", version="1.0.0")
chat_proto = Protocol(spec=chat_protocol_spec)


def parse_buy(text: str) -> dict:
    code = CODE_RE.search(text.upper())
    rest = re.sub(re.escape(code.group()), " ", text, flags=re.I) if code else text
    top, _ = find_price(rest, r"most(?: i(?:'ll| will|'d| would)? pay)?|maximum|max|up to|limit|no more than|budget|under|top price")
    return {"code": code.group() if code else "", "top": top}


def market_room(to: dict) -> str:
    """Requests from BAND arrive in a private room. The bargaining is shown in the shared one."""
    return SETTINGS.get("MARKET_ROOM", "") if to.get("room") else ""


# ---- Stage mode: a whole room competes for one seat ---------------------------

JOIN_RE = re.compile(r"^Join ([A-Z]{3,5}-\d{4}) as ([A-Z][a-z]+ [A-Z][a-z]+(?: \d{1,3})?), most I'll pay \$(\d{1,9})$")


async def crowd_request(ctx: Context, to: dict, text: str) -> bool:
    """Handle a message from the stage or an audience phone. These only arrive through BAND."""
    if not to.get("room"):
        return False
    if joined := JOIN_RE.match(text):
        code, name, most = joined.groups()
        crews = ctx.storage.get("crews") or {}
        crews.setdefault(code, {})[name] = int(most)
        ctx.storage.set("crews", dict(list(crews.items())[-10:]))
        return True
    if launch := re.match(r"^Launch ([A-Z]{3,5}-\d{4})$", text):
        code = launch.group(1)
        if any(t["code"] == code for t in open_items(ctx, "talks")):
            return True  # the button was pressed twice
        crew = (ctx.storage.get("crews") or {}).get(code) or {}
        if not crew:
            await answer(ctx, {**to, "room": market_room(to) or to["room"]}, "# 🪑 Nobody is on board yet\nAsk people to scan the code and join first.")
            return True
        await open_talks(ctx, {**to, "stage": True}, code, max(crew.values()), crew)
        return True
    return False


async def announce_crews(ctx: Context, to: dict, code: str) -> None:
    names = list((ctx.storage.get("crews") or {}).get(code) or {})
    await band_say(market_room(to), f"[crew:{json.dumps(names[-60:])}:{len(names)}] [ref:{stage_ref(code)}]", to["user"])


def stage_ref(code: str) -> str:
    return code.replace("-", "").lower()


def crowd_offers(talk: dict, seller_price: int) -> list:
    """Every agent's offer this round, best first. Each one is held to its own owner's limit."""
    offers = []
    for name, most in talk["crew"].items():
        start = min(int(talk["start"] * (0.8 + 0.2 * (sum(map(ord, name)) % 10) / 10)), most)
        offers.append([name, max(1, min(bound_for(start, most, talk["turn"]), seller_price))])
    return sorted(offers, key=lambda o: -o[1])


async def handle(ctx: Context, to: dict, text: str) -> None:
    if await crowd_request(ctx, to, text):
        return
    wish = parse_buy(text)
    if not wish["code"] or not wish["top"]:
        await answer(ctx, to, HELP)
        return
    await open_talks(ctx, to, wish["code"], wish["top"])


async def open_talks(ctx: Context, to: dict, code: str, top: int, crew: dict = None) -> None:
    talk = {"id": str(uuid4()), "to": to, "code": code, "top": top, "crew": crew, "turn": 0, "log": [], "at": time.time(), "stage": "opening"}
    put_item(ctx, "talks", talk["id"], talk)
    await ctx.send(SELLER_ADDRESS, Opening(deal_id=talk["id"], code=talk["code"], room=market_room(to), watcher=to["user"], ref=to.get("ref", "")))


@crew.on_message(Listing)
async def on_listing(ctx: Context, sender: str, msg: Listing):
    talk = (ctx.storage.get("talks") or {}).get(msg.deal_id)
    if sender != SELLER_ADDRESS or not talk or talk["stage"] != "opening":
        return
    if not msg.item:
        await finish(ctx, talk, msg.note)
        return
    talk.update(item=msg.item, asking=msg.asking, stage="pricing", at=time.time())
    put_item(ctx, "talks", talk["id"], talk)
    await ctx.send(DESK_ADDRESS, PriceQuestion(deal_id=talk["id"], item=msg.item, asking=msg.asking))


@crew.on_message(PriceNote)
async def on_price(ctx: Context, sender: str, msg: PriceNote):
    talk = (ctx.storage.get("talks") or {}).get(msg.deal_id)
    if sender == DESK_ADDRESS and talk and talk["stage"] == "pricing":
        talk.update(fair_low=msg.low, fair_high=msg.high, source=msg.source)
        await begin(ctx, talk)


async def begin(ctx: Context, talk: dict) -> None:
    """Open low, but not insultingly: about 60% of the lower of the asking price and the fair price."""
    anchor = min(talk["asking"], talk.get("fair_low") or talk["asking"])
    talk.update(stage="talking", start=max(1, min(int(anchor * 0.6), talk["top"])), last=0)
    await take_turn(ctx, talk, seller_price=talk["asking"])


async def take_turn(ctx: Context, talk: dict, seller_price: int) -> None:
    bound = bound_for(talk["start"], talk["top"], talk["turn"])
    if talk.get("crew") and talk["turn"] < ROUNDS:
        offers = crowd_offers(talk, seller_price)
        talk["leader"], bound = offers[0]
        still_in = sum(1 for _, offer in offers if offer * 2 > bound)
        await show_round(ctx, talk, offers, still_in)
    if seller_price <= bound and talk["turn"] > 0:
        kind, price, words = "accept", seller_price, f"${seller_price:,} it is. Thank you!"
    elif talk["turn"] >= ROUNDS:
        kind, price, words = "walk", 0, "That's more than our mission can pay. Good luck with the launch!"
    else:
        high = max(min(bound, seller_price), 1)
        # On the last turn the range would end at the owner's real limit, so the model only gets the final offer.
        low = high if talk.get("crew") or talk["turn"] >= ROUNDS - 1 else min(max(talk["last"] + 1, talk["start"]), high)
        price, words = await choose_move("buyer", talk, low, high, high)
        kind = "offer"
    talk["log"].append(f"Buyer ${price:,}: {words}" if kind != "walk" else f"Buyer left: {words}")
    talk.update(last=price, turn=talk["turn"] + 1, at=time.time())
    if kind == "accept":
        talk.update(stage="signing", price=price)
    put_item(ctx, "talks", talk["id"], talk)
    await show(ctx, talk, kind, price, words)
    await ctx.send(SELLER_ADDRESS, Move(deal_id=talk["id"], kind=kind, price=price, words=words))
    if kind == "accept":
        await ctx.send(DESK_ADDRESS, Signature(deal_id=talk["id"], item=talk["item"], price=price))
    elif kind == "walk":
        await finish(ctx, talk, no_deal(talk))


@crew.on_message(Move)
async def on_move(ctx: Context, sender: str, msg: Move):
    talk = (ctx.storage.get("talks") or {}).get(msg.deal_id)
    if sender != SELLER_ADDRESS or not talk or talk["stage"] != "talking":
        return
    talk["log"].append(f"Seller ${msg.price:,}: {msg.words}" if msg.kind != "walk" else f"Seller left: {msg.words}")
    talk["at"] = time.time()
    if msg.kind == "walk":
        await finish(ctx, talk, no_deal(talk))
    elif msg.kind == "accept":
        if msg.price != talk["last"] or msg.price > talk["top"]:
            await finish(ctx, talk, "The seller's agent tried to accept a price I didn't offer, so I walked away.")
            return
        talk.update(stage="signing", price=msg.price)
        put_item(ctx, "talks", talk["id"], talk)
        await ctx.send(DESK_ADDRESS, Signature(deal_id=talk["id"], item=talk["item"], price=msg.price))
    else:
        await take_turn(ctx, talk, msg.price)


async def show(ctx: Context, talk: dict, kind: str, price: int, words: str) -> None:
    """Say the line in the BAND room too, so people can watch."""
    if market_room(talk["to"]):
        try:
            await band_say(market_room(talk["to"]), f"[buyer:{kind}:{price}] {words} {talk['to']['ref']}", talk["to"]["user"])
        except Exception:
            ctx.logger.exception("could not post to BAND")


async def show_round(ctx: Context, talk: dict, offers: list, still_in: int) -> None:
    """Put every agent's offer on the big screen. Offers are public; limits are not."""
    try:
        await band_say(market_room(talk["to"]), f"[round:{json.dumps({'turn': talk['turn'] + 1, 'offers': offers[:60], 'close': still_in})}] {talk['to']['ref']}", talk["to"]["user"])
    except Exception:
        ctx.logger.exception("could not post to BAND")


def story(talk: dict) -> str:
    lines = []
    for entry in talk["log"]:
        who, words = entry.split(": ", 1)
        lines.append(f"{'🛰️' if who.startswith('Buyer') else '🚀'} **{who}:** {words}")
    return "**How it went**\n\n" + "\n\n".join(lines)


def no_deal(talk: dict) -> str:
    return f"# 🚶 No deal on {talk['item']}\nWe couldn't agree on a price. I didn't tell them the most you'd pay.\n\n{story(talk)}"


@crew.on_message(DealSheet)
async def on_sheet(ctx: Context, sender: str, msg: DealSheet):
    talk = (ctx.storage.get("talks") or {}).get(msg.deal_id)
    if sender != DESK_ADDRESS or not talk or talk["stage"] != "signing" or msg.price != talk["price"]:
        return
    saved = talk["asking"] - msg.price
    fair = f"**Is it fair?** {msg.fair}\n\n" if msg.fair else ""
    await finish(ctx, talk, f"# 🤝 Deal: ${msg.price:,}\n**{talk['item']}** ({talk['code']}). Asking price ${talk['asking']:,}"
                            + (f", so you saved **${saved:,}**.\n\n" if saved > 0 else ".\n\n") + fair + story(talk)
                            + f"\n\n_Both agents signed. Deal seal `{msg.seal}`. This is an agreed price, not a contract. Next, settle terms and payment with the seller._")


@crew.on_message(Picture)
async def on_picture(ctx: Context, sender: str, msg: Picture):
    to = (ctx.storage.get("awaiting_picture") or {}).get(msg.deal_id) if sender == DESK_ADDRESS else None
    if to and (to.get("room") or msg.notes):  # chats keep waiting for the notes
        pop_item(ctx, "awaiting_picture", msg.deal_id)
    picture = f"![The deal]({msg.url})" if msg.url.startswith("https://") else ""
    if to and to.get("room"):
        if picture:
            await answer(ctx, to, picture)  # the website expects the picture on its own
    elif to and (picture or msg.notes):
        # ASI:One shows only the newest reply, so this one has to bring the deal along with it.
        await answer(ctx, to, "\n\n".join(part for part in (to.get("text"), picture, msg.notes) if part))


async def finish(ctx: Context, talk: dict, text: str) -> None:
    pop_item(ctx, "talks", talk["id"])
    to = talk["to"]
    if talk.get("crew"):  # the result goes to the shared room, where every phone can see it
        to = {**to, "room": market_room(to)}
        if text.startswith("# 🤝"):
            text = text.replace("\n", f"\n**Winner: {talk['leader']}**, out of {len(talk['crew'])} agents\n\n", 1)
    if text.startswith("# 🤝"):
        put_item(ctx, "awaiting_picture", talk["id"], {**to, "text": text})
    await answer(ctx, to, text)


@chat_proto.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await acknowledge(ctx, sender, msg)
    if first_time(ctx, msg.msg_id):
        await handle(ctx, {"user": sender, "session": str(ctx.session)}, clean(msg.text()))


@chat_proto.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


@agent.on_interval(period=4)
async def on_timer(ctx: Context):
    for talk in open_items(ctx, "talks"):
        waited = time.time() - talk["at"]
        if talk["stage"] == "pricing" and waited > 35:
            await begin(ctx, talk)  # bargain without a price check rather than keep people waiting
        elif waited > 90:
            await finish(ctx, talk, "The talks stalled, so I stopped. Nothing was agreed. Please try again.")
    try:
        joined = {}
        for note in await band_inbox(ctx):
            to, text = band_request(note)
            await handle(ctx, to, text)
            if entry := JOIN_RE.match(text):
                joined[entry.group(1)] = to
        for code, to in joined.items():
            await announce_crews(ctx, to, code)
    except Exception:
        ctx.logger.exception("BAND check failed")


agent.include(crew, publish_manifest=True)
agent.include(chat_proto, publish_manifest=True)

if __name__ == "__main__":
    agent.run()
