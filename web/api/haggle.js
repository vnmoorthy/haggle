// Connects the web app to the Haggle agents through BAND.
// POST starts something and returns a ref. GET ?ref= returns everything said about it so far.
import { RIDES } from "../rides.js";

const API = "https://app.band.ai/api/v1/agent/chats";
const recent = new Map(); // best effort, per server instance

async function band(room, path, options = {}) {
  const reply = await fetch(`${API}/${process.env[room]}${path}`, {
    ...options,
    headers: { "X-API-Key": process.env.BAND_WEB_DESK_KEY, "Content-Type": "application/json" },
  });
  if (!reply.ok) throw new Error(`BAND answered ${reply.status}`);
  return reply.json();
}

function tooMany(ip, now, limit) {
  const times = (recent.get(ip) || []).filter((t) => now - t < 60_000);
  recent.set(ip, [...times, now]);
  return times.length >= limit;
}

const CODE = /^[A-Z]{3,5}-\d{4}$/;
const FIRST = ["Comet", "Jolly", "Lunar", "Tinsel", "Cosmic", "Jingle", "Astro", "Merry", "Meteor", "Polar", "Frosty", "Cocoa"];
const SECOND = ["Fox", "Otter", "Panda", "Falcon", "Moose", "Penguin", "Badger", "Yak", "Lynx", "Walrus", "Reindeer", "Elf"];
const pick = (list) => list[crypto.getRandomValues(new Uint32Array(1))[0] % list.length];
const stageRef = (code) => code.replace("-", "").toLowerCase();

const dollars = (v) => { const n = String(v ?? "").replace(/[\s,$]/g, ""); return /^\d{1,9}$/.test(n) && Number(n) > 0 ? Number(n) : null; };

// Returns [side, message] or an error to show the visitor.
function request(body) {
  if (body.action === "listings") return ["SELLER", "listings"];
  if (body.action === "ride") {
    const ride = RIDES.find((r) => r.id === body.id);
    if (!ride) return "Choose a ride from the list.";
    const share = 70 + (crypto.getRandomValues(new Uint32Array(1))[0] % 13); // the hidden lowest price, 70% to 82% of asking
    return ["SELLER", `Sell ${ride.item}. Asking $${ride.asking}, lowest $${Math.round((ride.asking * share) / 100)}`];
  }
  if (body.action === "sell") {
    const item = String(body.item || "").replace(/[\s\[\]$]+/g, " ").trim();
    const asking = dollars(body.asking), lowest = dollars(body.lowest);
    if (item.length < 4 || item.length > 160) return "Describe what you're selling in 4 to 160 characters.";
    if (!asking || !lowest) return "Enter both prices in whole dollars.";
    if (lowest > asking) return "Your lowest price is above your asking price.";
    return ["SELLER", `Sell ${item}. Asking $${asking}, lowest $${lowest}`];
  }
  if (body.action === "buy") {
    const code = String(body.code || "").trim().toUpperCase(), most = dollars(body.most);
    if (!CODE.test(code)) return "Enter a listing code, such as LAUNC-4821.";
    if (!most) return "Enter the most you'd pay in whole dollars.";
    return ["BUYER", `Buy ${code}, most I'll pay $${most}`];
  }
  if (body.action === "join") {
    const code = String(body.code || "").trim().toUpperCase(), most = dollars(body.most);
    if (!CODE.test(code)) return "This launch link isn't complete. Scan the code on the big screen again.";
    if (!most) return "Enter the most your agent can pay in whole dollars.";
    // Call signs are given out, not typed, because they go on a big screen.
    const name = `${pick(FIRST)} ${pick(SECOND)} ${1 + (crypto.getRandomValues(new Uint32Array(1))[0] % 99)}`;
    return ["BUYER", `Join ${code} as ${name}, most I'll pay $${most}`, { name, ref: stageRef(code) }];
  }
  if (body.action === "launch") {
    const code = String(body.code || "").trim().toUpperCase();
    if (!process.env.STAGE_PIN || String(body.pin || "") !== process.env.STAGE_PIN) return "That PIN isn't right.";
    if (!CODE.test(code)) return "Enter the launch's listing code.";
    return ["BUYER", `Launch ${code}`, { ref: stageRef(code) }];
  }
  return "Choose sell or buy.";
}

export default async function handler(req, res) {
  // The storefront built in Shelled AI runs on another domain, so any site may call this.
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  res.setHeader("Cache-Control", "no-store");
  if (req.method === "OPTIONS") return res.status(204).end();
  try {
    if (req.method === "POST") {
      const wish = request(req.body || {});
      if (typeof wish === "string") return res.status(400).json({ error: wish });
      if (tooMany(String(req.headers["x-forwarded-for"] || "").split(",")[0], Date.now(), req.body.action === "join" ? 120 : 12)) { // a whole room can share one Wi-Fi address
        return res.status(429).json({ error: "That's a lot of requests. Please wait a minute." });
      }
      const [side, text, extra = {}] = wish;
      const ref = extra.ref || side[0].toLowerCase() + crypto.randomUUID().replaceAll("-", "").slice(0, 20);
      const message = { content: `${text} [ref:${ref}]`, mentions: [{ id: process.env[`BAND_${side}_ID`] }] };
      await band(`BAND_${side}_ROOM`, "/messages", { method: "POST", body: JSON.stringify({ message }) });
      return res.status(202).json({ ref, ...(extra.name && { name: extra.name }) });
    }
    if (req.method === "GET") {
      const ref = String(req.query?.ref || "");
      const onStage = /^[a-z]{3,5}\d{4}$/.test(ref);
      if (!onStage && !/^[sb][0-9a-f]{20}$/.test(ref)) return res.status(400).json({ error: "Unknown request." });
      const rooms = onStage ? ["BAND_MARKET_ROOM"] : ref[0] === "s" ? ["BAND_SELLER_ROOM"] : ["BAND_BUYER_ROOM", "BAND_MARKET_ROOM"];
      const pages = await Promise.all(rooms.map((room) => band(room, "/messages?status=all&sort_order=desc&limit=100")));
      const said = pages.flatMap((p) => p.data)
        .filter((m) => m.content.includes(`[ref:${ref}]`) && m.sender_type === "Agent" && m.sender_id !== process.env.BAND_WEB_DESK_ID)
        .sort((a, b) => String(a.inserted_at).localeCompare(String(b.inserted_at)))
        .map((m) => m.content.replace(`[ref:${ref}]`, "").replace(/@\[\[[^\]]*\]\]/g, "").trim());
      const moves = [], messages = [], rounds = [];
      let picture = null;
      let crew = { names: [], count: 0 };
      for (const text of said) {
        const move = text.match(/^\[(buyer|seller):(offer|accept|walk):(\d+)\]\s*([\s\S]*)$/);
        const round = text.match(/^\[round:(\{.*\})\]$/), joined = text.match(/^\[crew:(\[.*\]):(\d+)\]$/);
        const drawn = text.match(/^!\[[^\]]*\]\((https:\/\/[^)\s]+)\)$/);
        if (drawn) picture = drawn[1];
        else if (round) rounds.push(JSON.parse(round[1]));
        else if (joined) crew = { names: JSON.parse(joined[1]), count: Number(joined[2]) };
        else if (move) moves.push({ who: move[1], kind: move[2], price: Number(move[3]), words: move[4] });
        else messages.push(text);
      }
      return res.status(200).json(onStage ? { moves, messages, picture, rounds, crew } : { moves, messages, picture });
    }
    return res.status(405).json({ error: "Use GET or POST." });
  } catch (error) {
    console.error(error);
    return res.status(502).json({ error: "The agents can't be reached right now. Please try again in a minute." });
  }
}
