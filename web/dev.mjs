// Local preview with canned answers: node dev.mjs, then open http://localhost:4173
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
const moves = [["buyer", "offer", 120000, "We're flight ready now. $120,000 and we sign this week."], ["seller", "offer", 281000, "That slot is in demand. I can do $281,000."], ["buyer", "offer", 214000, "Your March launch is close and the space is still empty. $214,000?"], ["seller", "offer", 252000, "A quick signature helps. $252,000."], ["buyer", "accept", 252000, "$252,000 it is. Thank you!"]].map(([who, kind, price, words]) => ({ who, kind, price, words }));
const deal = "# 🤝 Deal: $252,000\n**50 kg of launch capacity to 525 km orbit, March 2027** (LAUNC-4821). Asking price $300,000, so you saved **$48,000**.\n\n**How it went**\n\nhidden\n\n_Both agents signed. Deal seal `a1b2c3d4e5f6`. This is an agreed price, not a contract. Next, settle terms and payment with the seller._";
let polls = 0, action = "", launched = 0;
// A pretend room of 18 people for the stage page. The seat sells unless the code ends in 0.
const people = ["Comet Fox 12", "Nova Yak 7", "Lunar Owl 31", "Polar Lynx 4", "Frosty Moose 88", "Solar Panda 19", "Rocket Badger 5", "Orbit Penguin 63", "Meteor Otter 2", "Astro Walrus 47", "Cosmic Falcon 9", "Stellar Fox 70", "Nova Otter 15", "Comet Yak 33", "Lunar Moose 8", "Polar Owl 54", "Solar Lynx 21", "Orbit Panda 3"];
const limits = people.map((_, i) => 120000 + ((i * 47111) % 175000));
function stage(ref) {
  const step = launched ? Math.floor((Date.now() - launched) / 1500) : -1, sold = !ref.endsWith("0"), out = { moves: [], messages: [], rounds: [], crew: { names: people, count: people.length } };
  for (let t = 0; t <= Math.min(step, 4); t++) {
    const offers = people.map((n, i) => [n, Math.round(90000 + (limits[i] - 90000) * Math.min(1, (t / 5) ** 0.8))]).sort((a, b) => b[1] - a[1]);
    out.rounds.push({ turn: t + 1, offers, close: 3 });
    out.moves.push({ who: "buyer", kind: "offer", price: offers[0][1], words: `We can sign today at $${offers[0][1].toLocaleString("en-US")}.` }, { who: "seller", kind: "offer", price: 300000 - t * 14000, words: `That seat won't wait. $${(300000 - t * 14000).toLocaleString("en-US")}.` });
  }
  if (step > 4) out.messages.push(sold ? `# 🤝 Deal: $244,000\n**Winner: ${out.rounds[4].offers[0][0]}**, out of 18 agents` : "# 🚶 No deal on the last seat");
  return out;
}
createServer(async (req, res) => {
  const path = new URL(req.url, "http://x").pathname;
  if (path === "/api/haggle") {
    res.setHeader("content-type", "application/json");
    if (req.method === "POST") { let raw = ""; for await (const c of req) raw += c; const body = JSON.parse(raw); action = body.action; polls = 0; if (action === "launch") launched = Date.now(); return res.end(JSON.stringify({ ref: body.code && action !== "buy" ? body.code.replace("-", "").toLowerCase() : "x", name: "Nova Yak 7" })); }
    const ref = new URL(req.url, "http://x").searchParams.get("ref");
    if (/^[a-z]{3,5}\d{4}$/.test(ref)) return res.end(JSON.stringify(stage(ref)));
    polls++;
    if (action === "buy") return res.end(JSON.stringify({ moves: moves.slice(0, polls * 2), messages: polls > 2 ? [deal] : [] }));
    return res.end(JSON.stringify({ moves: [], messages: action === "sell" || action === "ride" ? ["# 🏷️ Listed: LAUNC-4821\n**50 kg of launch capacity to 525 km orbit**, asking $300,000.\n\nYour lowest price stays with me."] : ["**For sale now**\n- `GROUN-2214` 40 hours of ground station time, Alaska: $18,000\n- `CUBES-9031` 6U cubesat slot, polar orbit, June 2027: $410,000\n- `LAUNC-4821` 50 kg of launch capacity to 525 km orbit: $300,000"] }));
  }
  const file = { "/render.js": "render.js", "/rides.js": "rides.js", "/snow.js": "snow.js", "/theme.css": "theme.css", "/pad.jpg": "pad.jpg", ...Object.fromEntries(["pad", "plain", "liftoff", "climb", "orbit", "sunrise", "hero", "climb-right"].map((n) => [`/scenes/${n}.jpg`, `scenes/${n}.jpg`])), "/stage": "stage.html", "/join": "join.html" }[path] || "index.html";
  res.setHeader("content-type", { js: "text/javascript", css: "text/css", jpg: "image/jpeg" }[file.split(".").pop()] || "text/html");
  res.end(await readFile(new URL(file, import.meta.url)));
}).listen(4173);
