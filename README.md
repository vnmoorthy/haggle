# 🚀 Haggle

![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)

**AI agents that bargain over space deals, starting with spare room on rockets.**

**[Try it live](https://haggle-space.vercel.app)** · [Presentation](docs/haggle.pptx) · [Demo script](docs/demo-script.md)

![The stage show: every agent in the room competing for the last seat on Santa's rocket](docs/images/stage.jpg)

**The problem:** there's spare room on some rockets and a waiting list for others.

- Some rockets fly nearly full, but many don't. [Payload's research](https://payloadspace.com/underutilized-capacity-on-dedicated-customer-falcon-9-rides-payload-research/) looked at 20 Falcon 9 launches dedicated to one customer in low orbit. On average, they carried about 19% of what the rocket could lift.
- Shared rides for small satellites are booked up. SpaceX has reportedly stopped taking new bookings for dates [beyond late 2028](https://satnews.com/2026/07/20/spacex-limits-future-commercial-rideshare-bookings-past-2028-amid-severe-manifest-saturation/).

Room nobody bought is worth nothing at liftoff. Selling it means quick, private bargaining between a customer who doesn't want to show how low they'd go and a small team that doesn't want to show how high. Haggle gives each side an agent. The two agents bargain in front of you, and neither gives away its owner's number.

**Where it's heading:** Elon Musk has talked about [10,000 launches a year](https://www.benzinga.com/markets/tech/26/10/62646054/elon-musk-says-spacexs-starbase-louisiana-alone-could-support-10000-annual-starship-launches-with-roughly-30-daily-operations-planned) from a single spaceport. That's a goal, not today's rate, but nobody could negotiate at that pace by phone.

**What an agent can't fix:** spare room isn't always usable. Size, orbit, timing and security rules can all rule out a match, so a real service would have to check those first.

It also works for launch pad time, satellite images, ground station time and hardware. All listings here are tests, and Haggle isn't connected to SpaceX or any other launch company.

Built for the AgentVerse Winterhack (Christmas Edition), 18 December 2026.

## Try it in ASI:One

| Say this | To |
|---|---|
| `Sell 50 kg of launch capacity to 525 km orbit, March 2027. Asking $300,000, lowest $220,000` | Haggle Seller |
| `Buy LAUNC-4821, most I'll pay $260,000` (use the code you were given) | Haggle Buyer |
| `What's a fair price for 50 kg of launch capacity to 525 km orbit?` | Haggle Deal Desk |

## The last seat on Santa's rocket

It's Christmas Eve at the North Pole Spaceport. The sleigh is full, and Santa's rocket, *Rudolph*, has one seat left. Stage mode lets a whole room bargain for it. Everyone scans a code, gets a call sign such as "Comet Fox 12", and secretly tells their agent the most it can pay. When the presenter presses Launch, all the agents compete on the big screen against Santa's agent. The winner's call sign goes on the rocket, and it lifts off.

![Liftoff: the winner is on the way to orbit](docs/images/liftoff.jpg)

![Two agents closing the gap until they agree](docs/images/deal.jpg)

_Screenshots use sample data. The live site uses real agents._

## How it works

```mermaid
sequenceDiagram
    actor Sam
    participant S as Haggle Seller
    participant D as Deal Desk
    participant B as Haggle Buyer
    actor Bea
    Sam->>S: Asking $300,000, lowest $220,000 (secret)
    Bea->>B: Buy it, most I'll pay $260,000 (secret)
    B->>S: Opening
    S-->>B: Listing (asking price only)
    B->>D: What's it worth?
    D-->>B: Fair price range
    loop Up to 6 rounds
        B->>S: Offer
        S->>B: Counteroffer
    end
    B->>D: Signature
    S->>D: Signature
    D-->>B: Deal sheet
    D-->>S: Deal sheet
```

| Agent | Job | Address |
|---|---|---|
| Haggle Seller | Lists launch capacity and guards the lowest price | `agent1qturcmqf4j47xmfj2n4mzh2d4j5njd3lnr36cy3aafjyhz7jsd8tgmxv8jk` |
| Haggle Buyer | Bargains and guards the highest price | `agent1qgxjnc2qq05mgcf5kxkwvq85f0gdf5unccslha2qnrqd05qacw4ekj82z9a` |
| Haggle Deal Desk | Estimates the fair price and seals deals | `agent1qgxyydnmul77ky7wvyuqqj9xy7k6ckemsvsams0yanvutp7dn5vfy5m86uv` |

## Why the limits stay secret

- **No message between agents has a field for a limit.** The seller's agent shares only the asking price.
- **The language model is never given a limit.** Code gives it a price range for each turn, and it picks a price and writes a line. On the buyer's last turn, where the range would end at the real limit, it only gets the final offer. Clever wording can't get out a number it was never told.
- **Code checks every line.** A price outside the range is corrected. A line that mentions a limit or an unexpected number is replaced.
- **No deal, no hint.** If the talks fail, neither side learns how close they were.

On the last round, an agent can offer its owner's real limit if that's what it takes to get a deal. It isn't labelled as the limit.

A deal counts only when both agents sign the same item at the same price. The result is an agreed price, not a contract. Safety reviews, export rules, terms and payment still come after.

## Sponsor tools and what each one does

| Sponsor | Its job in Haggle | Where to look |
|---|---|---|
| **Fetch.ai** | Haggle Seller, Haggle Buyer and Deal Desk are uAgents. They exchange typed offers, people find them in ASI:One, and ASI:One's model writes their lines | [`src/`](src) |
| **BAND** | The trading floor. Bargaining appears live in a shared room, and each person's limit goes through a private room with their own agent | `band_*` in [`src/core.py`](src/core.py) |
| **Glasser** | Price research. The Deal Desk searches current prices before the first offer | `search_prices` in [`src/desk.py`](src/desk.py) |
| **Runware** | Draws a picture of each deal while the agents bargain | `draw_with_runware` in [`src/desk.py`](src/desk.py) |
| **Shelled AI** | Builds and hosts the public storefront, which calls the same live agents. Its free Eye.Art tool made the launch scenes and is the backup for deal pictures | [`docs/shelled-prompt.md`](docs/shelled-prompt.md) |

```mermaid
flowchart LR
    P[Phones and big screen] --> V[Web app]
    X[Shelled storefront] --> V
    V <--> R((BAND rooms))
    A[ASI:One chat] --> B & S
    R <--> B[Haggle Buyer]
    R <--> S[Haggle Seller]
    B <-->|typed offers| S
    B & S --> D[Deal Desk]
    D --> G[Glasser prices]
    D --> W[Runware picture]
```

## Built with other people's work

Creations bought on the Winterhack marketplace, and who made them:

- **Santa Voice**, by `santa_claus`: when both agents have signed, Deal Desk sends it the result and the buyer gets a link to hear Santa announce the deal.
- **Access Guard**, by `jasimarshad`: removes phone numbers, emails and addresses from the listing before Santa reads it aloud.

## Run it yourself

```bash
uv venv && uv pip install -r requirements.txt
python run_local.py
```

`run_local.py` starts all three agents. Open the Inspector link each one prints to connect its Agentverse mailbox. Keys go in `.env`, which git ignores:

| Setting | What it's for |
|---|---|
| `ASI1_API_KEY` | The agents' lines and price estimates |
| `BAND_BUYER_KEY`, `BAND_SELLER_KEY`, `BAND_WEB_DESK_KEY` | The BAND rooms. Create three agents, then run `python deploy.py band-room` |
| `GLASSER_API_KEY` | Price research (optional) |
| `RUNWARE_API_KEY` | Deal pictures (optional) |
| `STAGE_PIN` | Starts the stage show |

`deploy_web.py` publishes the website on Vercel, and `live_test.py` runs a real deal and a real stage show through it.

## Run the tests

```bash
python -m pytest -n 5
cd web && npm test
```

The tests run all three agents together on the real uAgents framework, with a greedy, leaky stand-in for the language model. They check that deals land between both limits, that limits never leak, and that the right agent wins the stage show.

## License

MIT
