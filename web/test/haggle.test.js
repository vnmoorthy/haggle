import assert from "node:assert/strict";
import { test, beforeEach } from "node:test";
import handler from "../api/haggle.js";
import { render } from "../render.js";

Object.assign(process.env, { BAND_SELLER_ROOM: "sr", BAND_BUYER_ROOM: "br", BAND_MARKET_ROOM: "mr", BAND_SELLER_ID: "sid", BAND_BUYER_ID: "bid", BAND_WEB_DESK_ID: "web", BAND_WEB_DESK_KEY: "key", STAGE_PIN: "2468" });
let sent, rooms;
beforeEach(() => {
  sent = []; rooms = {};
  globalThis.fetch = async (url, options = {}) => {
    const room = url.split("/chats/")[1].split("/")[0];
    if (options.method === "POST") sent.push([room, JSON.parse(options.body).message]);
    return { ok: true, status: 200, json: async () => ({ data: rooms[room] || [] }) };
  };
});
async function call(method, data) {
  const res = { setHeader() {}, status(c) { this.code = c; return this; }, json(b) { this.body = b; return this; }, end() { return this; } };
  await handler({ method, headers: {}, query: method === "GET" ? data : {}, body: data }, res);
  return res;
}

test("each secret limit goes only to that person's private room", async () => {
  await call("POST", { action: "sell", item: "50 kg of launch capacity", asking: "300,000", lowest: "$220,000" });
  await call("POST", { action: "buy", code: "snow-4821", most: "260" });
  assert.deepEqual(sent.map(([room, m]) => [room, m.mentions[0].id, m.content.split(" [")[0]]), [
    ["sr", "sid", "Sell 50 kg of launch capacity. Asking $300000, lowest $220000"],
    ["br", "bid", "Buy SNOW-4821, most I'll pay $260"],
  ]);
});

test("the live bargaining comes back in order, with other people's talks left out", async () => {
  const { body: { ref } } = await call("POST", { action: "buy", code: "SNOW-4821", most: "260" });
  const say = (at, content, sender_id = "bid", r = ref) => ({ inserted_at: at, sender_id, sender_type: "Agent", content: `${content} [ref:${r}]` });
  rooms.mr = [say("3", "[seller:accept:240] Deal.", "sid"), say("2", "[buyer:offer:240] How about $240?"), say("1", "[buyer:offer:999] not yours", "bid", "b" + "0".repeat(20))];
  rooms.br = [say("4", "# 🤝 Deal: $240"), say("0", "Buy SNOW-4821, most I'll pay $260", "web")];
  const { body } = await call("GET", { ref });
  assert.deepEqual(body.moves.map((m) => [m.who, m.kind, m.price]), [["buyer", "offer", 240], ["seller", "accept", 240]]);
  assert.deepEqual(body.messages, ["# 🤝 Deal: $240"], "the visitor's own request, with their limit, is never sent back");
});

test("bad input is refused with a clear reason", async () => {
  for (const body of [{}, { action: "sell", item: "x", asking: 5, lowest: 1 }, { action: "sell", item: "Snowboard", asking: 100, lowest: 200 }, { action: "buy", code: "nope", most: 5 }, { action: "buy", code: "SNOW-4821", most: "-5" }]) {
    const res = await call("POST", body);
    assert.equal(res.code, 400); assert.ok(res.body.error.length > 10);
  }
  assert.equal((await call("GET", { ref: "../x" })).code, 400);
  assert.equal(sent.length, 0);
});

test("messages can't inject HTML", () => {
  const html = render("# Deal\n<img src=x onerror=alert(1)> [x](javascript:alert(1))");
  assert.ok(!html.includes("<img") && !html.includes('href="javascript'));
});

test("a phone joins with a given call sign, and only the presenter can launch", async () => {
  const joined = (await call("POST", { action: "join", code: "seat-4821", most: "90,000", name: "Rude Name" })).body;
  assert.match(joined.name, /^[A-Z][a-z]+ [A-Z][a-z]+ \d{1,2}$/);
  assert.equal(joined.ref, "seat4821");
  assert.equal(sent[0][1].content, `Join SEAT-4821 as ${joined.name}, most I'll pay $90000 [ref:seat4821]`);
  assert.equal((await call("POST", { action: "launch", code: "SEAT-4821", pin: "0000" })).code, 400);
  assert.equal((await call("POST", { action: "launch", code: "SEAT-4821", pin: "2468" })).code, 202);
  const say = (at, content) => ({ inserted_at: at, sender_id: "bid", sender_type: "Agent", content: `${content} [ref:seat4821]` });
  rooms.mr = [say("1", '[crew:["Nova Yak 2"]:1]'), say("2", '[round:{"turn":1,"offers":[["Nova Yak 2",120000]],"close":1}]'), say("3", "# 🤝 Deal: $250,000")];
  const { body } = await call("GET", { ref: "seat4821" });
  assert.deepEqual(body.crew, { names: ["Nova Yak 2"], count: 1 });
  assert.deepEqual(body.rounds[0].offers, [["Nova Yak 2", 120000]]);
  assert.equal(body.messages.length, 1);
});

test("a test ride is listed with a hidden lowest price chosen on the server", async () => {
  const { code, body } = await call("POST", { action: "ride", id: "orbit", lowest: 1 });
  assert.equal(code, 202); assert.deepEqual(Object.keys(body), ["ref"]);
  const [, asking, lowest] = sent[0][1].content.match(/^Sell 50 kg to 525 km orbit, March 2027\. Asking \$(\d+), lowest \$(\d+) /).map(Number);
  assert.equal(sent[0][0], "sr"); assert.ok(lowest >= 210000 && lowest <= 246000, `${lowest} of ${asking}`);
  assert.equal((await call("POST", { action: "ride", id: "nope" })).code, 400);
});
