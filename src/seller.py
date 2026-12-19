"""Haggle Seller: lists launch capacity and other space deals, guards the lowest price, and bargains with buyers' agents."""
import random

HELP = """🚀 **I sell space on rockets, and anything else in the space business. I never reveal your lowest price.**

Tell me what you're selling, your asking price and the lowest you'd take:

`Sell 50 kg of launch capacity to 525 km orbit, March 2027. Asking $300,000, lowest $220,000`

It can also be launch pad time, satellite images, ground station time or hardware.

You get a code to share. When someone's agent wants it, I do the bargaining and tell you how it went. Say `listings` to see what's for sale."""

agent = Agent()
crew = Protocol(name="HaggleTalks", version="1.0.0")
chat_proto = Protocol(spec=chat_protocol_spec)


def parse_sale(text: str) -> dict:
    floor, rest = find_price(text, r"lowest|minimum|min|floor|at least|no less than|not below|won't go below|down to")
    asking, left = find_price(rest, r"asking(?: price)?|list(?:ed)? (?:at|for)|price")
    asking, rest = (asking, left) if asking else find_price(rest, "for")
    item = re.sub(r"^\W*(?:please\s+)?(?:i(?:'m| am| want to)?\s+)?(?:sell(?:ing)?|list)\s+(?:my\s+|a\s+|an\s+|the\s+)?", "", rest.strip(), flags=re.I)
    return {"item": " ".join(item.split()).strip(" .,;")[:200], "asking": asking, "floor": floor}


async def handle(ctx: Context, to: dict, text: str) -> None:
    listings = ctx.storage.get("listings") or {}
    if re.search(r"\b(listings|for sale|shelf)\b", text, re.I) and not re.search(r"\basking\b", text, re.I):
        shelf = [f"- `{code}` {x['item']}: ${x['asking']:,}" for code, x in listings.items() if x["status"] == "open"][-15:]
        await answer(ctx, to, "**For sale now**\n" + "\n".join(shelf) if shelf else "Nothing is for sale right now. Tell me what you'd like to sell.")
        return
    sale = parse_sale(text)
    if not sale["item"] or not sale["asking"] or not sale["floor"]:
        await answer(ctx, to, HELP)
        return
    if sale["floor"] > sale["asking"]:
        await answer(ctx, to, "Your lowest price is above your asking price. Swap them and send that again.")
        return
    word = next(iter(re.findall(r"[A-Za-z]{4,}", sale["item"])), "ORBIT")
    letters = word.upper()[:5]
    code = next(c for c in iter(lambda: f"{letters}-{random.randint(1000, 9999)}", None) if c not in listings)
    listings[code] = {**sale, "to": to, "status": "open"}
    ctx.storage.set("listings", dict(list(listings.items())[-200:]))
    await answer(ctx, to, f"# 🏷️ Listed: {code}\n**{sale['item']}**, asking ${sale['asking']:,}.\n\nYour lowest price stays with me. I won't tell buyers, or the language model I use.\n\n"
                          f"**Share this:** ask Haggle Buyer to `buy {code}, most I'll pay $...`")


@crew.on_message(Opening)
async def on_opening(ctx: Context, sender: str, msg: Opening):
    listing = (ctx.storage.get("listings") or {}).get(msg.code)
    if not listing or listing["status"] != "open":
        note = "It's already sold." if listing else "I can't find that code. Check it and try again."
        await ctx.send(sender, Listing(deal_id=msg.deal_id, item="", asking=0, note=note))
        return
    put_item(ctx, "talks", msg.deal_id, {
        "id": msg.deal_id, "code": msg.code, "buyer": sender, "item": listing["item"], "asking": listing["asking"], "last": listing["asking"],
        "turn": 0, "log": [], "at": time.time(), "show": {"user": msg.watcher, "room": msg.room, "ref": msg.ref} if msg.room else None})
    await ctx.send(sender, Listing(deal_id=msg.deal_id, item=listing["item"], asking=listing["asking"], note=""))


@crew.on_message(Move)
async def on_move(ctx: Context, sender: str, msg: Move):
    talk = (ctx.storage.get("talks") or {}).get(msg.deal_id)
    if not talk or talk["buyer"] != sender:
        return
    listing = (ctx.storage.get("listings") or {}).get(talk["code"])
    talk["at"] = time.time()
    talk["log"].append(f"Buyer ${msg.price:,}: {msg.words}" if msg.kind != "walk" else f"Buyer left: {msg.words}")
    if listing["status"] != "open":
        pop_item(ctx, "talks", talk["id"])
        await ctx.send(sender, Move(deal_id=talk["id"], kind="walk", price=0, words="Sorry, it just sold to someone else."))
        return
    if msg.kind == "walk":
        pop_item(ctx, "talks", talk["id"])
        await answer(ctx, listing["to"], f"A buyer looked at **{talk['item']}** ({talk['code']}), but we couldn't agree on a price. It's still for sale.")
        return
    if msg.kind == "accept":
        if msg.price != talk["last"]:  # they can only accept the price we actually offered
            await ctx.send(sender, Move(deal_id=talk["id"], kind="walk", price=0, words="That isn't the price I offered."))
            pop_item(ctx, "talks", talk["id"])
            return
        await close_sale(ctx, talk, msg.price)
        return

    bound = bound_for(listing["asking"], listing["floor"], talk["turn"])
    if msg.price >= bound:
        kind, price, words = "accept", msg.price, f"${msg.price:,} works. You've got a deal."
    elif talk["turn"] >= ROUNDS - 1:
        kind, price, words = "walk", 0, "We're too far apart this time. Thanks for trying."
    else:
        low, high = max(bound, msg.price + 1), talk["last"]
        price, words = await choose_move("seller", talk, min(low, high), high, min(low, high))
        kind = "offer"
    talk["log"].append(f"Seller ${price:,}: {words}")
    talk.update(last=price, turn=talk["turn"] + 1)
    put_item(ctx, "talks", talk["id"], talk)
    await show(ctx, talk, kind, price, words)
    await ctx.send(sender, Move(deal_id=talk["id"], kind=kind, price=price, words=words))
    if kind == "accept":
        await close_sale(ctx, talk, price)
    elif kind == "walk":
        pop_item(ctx, "talks", talk["id"])
        await answer(ctx, listing["to"], f"A buyer bargained for **{talk['item']}** ({talk['code']}), but we couldn't agree on a price. It's still for sale.")


async def show(ctx: Context, talk: dict, kind: str, price: int, words: str) -> None:
    """Say the line in the BAND room too, so people can watch."""
    if talk["show"] and SETTINGS.get("BAND_KEY"):
        try:
            await band_say(talk["show"]["room"], f"[seller:{kind}:{price}] {words} {talk['show']['ref']}", talk["show"]["user"])
        except Exception:
            ctx.logger.exception("could not post to BAND")


async def close_sale(ctx: Context, talk: dict, price: int) -> None:
    listings = ctx.storage.get("listings") or {}
    listings[talk["code"]].update(status="sold", deal_id=talk["id"])
    ctx.storage.set("listings", listings)
    await ctx.send(DESK_ADDRESS, Signature(deal_id=talk["id"], item=talk["item"], price=price))


@crew.on_message(DealSheet)
async def on_sheet(ctx: Context, sender: str, msg: DealSheet):
    talk = pop_item(ctx, "talks", msg.deal_id) if sender == DESK_ADDRESS else None
    if talk:
        listing = ctx.storage.get("listings")[talk["code"]]
        await answer(ctx, listing["to"], f"# 🤝 Sold for ${msg.price:,}\n**{talk['item']}** ({talk['code']}), asking ${talk['asking']:,}.\n\n"
                                         f"Both agents signed. Deal seal `{msg.seal}`. This is an agreed price, not a contract. Next, settle terms and payment with the buyer.")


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
        if time.time() - talk["at"] > 300:
            pop_item(ctx, "talks", talk["id"])
    try:
        for note in await band_inbox(ctx):
            await handle(ctx, *band_request(note))
    except Exception:
        ctx.logger.exception("BAND check failed")


agent.include(crew, publish_manifest=True)
agent.include(chat_proto, publish_manifest=True)

if __name__ == "__main__":
    agent.run()
