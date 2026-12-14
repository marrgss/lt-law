#!/usr/bin/env node
// Score search_law on the situation benchmark (private/eval/situations.json + queries): for each situation, the rank of
// its gold article in the results of q1, and of q1 or q2 (the better of the two). Runs the Worker locally on a built site
// (as bin/check_mcp.mjs), no network.
//
// Usage: node bin/eval_situations.mjs out/site private/eval/situations.json private/eval/queries.json [--split tune|holdout] [--show N]
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const [root0, sitFile, qFile, ...rest] = process.argv.slice(2);
const root = path.resolve(root0 || "out/site");
const split = rest.includes("--split") ? rest[rest.indexOf("--split") + 1] : null;
const LIMIT = rest.includes("--limit") ? Number(rest[rest.indexOf("--limit") + 1]) : 10;
const show = rest.includes("--show") ? Number(rest[rest.indexOf("--show") + 1]) : 0;
const here = path.dirname(fileURLToPath(import.meta.url));
const worker = (await import(path.join(here, "..", "worker-mcp", "index.js"))).default;
globalThis.fetch = async (url) => {
  const f = path.join(root, decodeURIComponent(new URL(url).pathname));
  if (!f.startsWith(root) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) return new Response("not found", { status: 404 });
  return new Response(fs.readFileSync(f), { status: 200, headers: { "Content-Type": "application/json" } });
};
const env = { SITE_ORIGIN: "http://site.local" };
async function search(query) {
  const r = await worker.fetch(new Request("http://mcp.local/mcp", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "search_law", arguments: { query, limit: LIMIT } } }) }), env);
  return (await r.json()).result?.structuredContent?.results || [];
}
const sits = JSON.parse(fs.readFileSync(sitFile, "utf8")).filter((s) => !split || s.split === split);
const qs = new Map(JSON.parse(fs.readFileSync(qFile, "utf8")).map((q) => [q.id, q]));
const rank = (res, s) => { const i = res.findIndex((x) => x.act === s.act && x.label === s.gold); return i < 0 ? 99 : i + 1; };
const at = { q1: [0, 0, 0], best: [0, 0, 0] }, miss = [];
let n = 0;
for (const s of sits) {
  const q = qs.get(s.id); if (!q) continue; n++;
  const r1 = rank(await search(q.q1), s), r2 = q.q2 ? rank(await search(q.q2), s) : 99, rb = Math.min(r1, r2);
  [1, 3, LIMIT].forEach((k, i) => { if (r1 <= k) at.q1[i]++; if (rb <= k) at.best[i]++; });
  if (rb > 10) miss.push(`${s.act} ${s.gold} | ${q.q1} | ${q.q2}`);
}
const pct = (x) => (100 * x / n).toFixed(1);
console.log(`${n} situations${split ? " (" + split + ")" : ""}: q1 @1 ${pct(at.q1[0])}% @3 ${pct(at.q1[1])}% @10 ${pct(at.q1[2])}% | best of 2 @1 ${pct(at.best[0])}% @3 ${pct(at.best[1])}% @10 ${pct(at.best[2])}%`);
for (const m of miss.slice(0, show)) console.log("  miss", m);
