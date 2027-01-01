// Atviri teisės aktai: MCP server and REST API for agents (D-028).
//
// Read-only. Every answer comes from the site's static files under /api/v1/ (src/ltlaw/api.py), fetched from
// SITE_ORIGIN and cached; no database, no state, no secrets except an optional Access service token while the
// site is private. A request may use 50 ms of CPU (wrangler.site.toml): the large files are not parsed whole.
//
//   POST /mcp                  MCP (Streamable HTTP, JSON responses): tools search_law, get_article, get_articles,
//                              related, find_definition, list_acts, get_act_contents, upcoming_changes,
//                              what_changed, check_still_valid (and the Seimas votes' tools)
//   GET  /api/search?q=…[&act=…][&limit=…]
//   GET  /api/article?act=…&n=…
//   GET  /api/articles?ref=…&ref=…   GET /api/related?act=…[&article=…][&part=…]
//   GET  /api/acts             GET /api/upcoming[?days=…][&act=…]
//   GET  /api/what-changed?act=…&from=…[&to=…][&article=…]   GET /api/still-valid?act=…&article=…&date=…[&part=…]
//
// Every answer carries the status day, the official-source notice and links to e-tar.lt: the text is unofficial.

import { datedPage } from "./dated.js";

const SERVER = { name: "atviri-teises-aktai", version: "1.0.0" };
const PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"];
const LT = "ąčęėįšųūž", ASCII = "aceeisuuz";
const SUP = "⁰¹²³⁴⁵⁶⁷⁸⁹";

const PLAIN = [];  // char code -> its plain letter
[...LT].forEach((c, i) => { PLAIN[c.charCodeAt(0)] = ASCII[i]; });
// (a loop, not a replace() with a callback: half the CPU, and a search folds a lot of text)
const fold = (s) => {
  s = (s || "").toLowerCase();
  let out = "", from = 0;
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    if (c > 0x104 && c < 0x17f && PLAIN[c]) { out += s.slice(from, i) + PLAIN[c]; from = i + 1; }
  }
  return from ? out + s.slice(from) : s;
};
const stemOf = (w) => w.slice(0, Math.min(6, Math.max(4, w.length - 2)));  // as fulltext.stem

const bits = (x) => { let n = 0; for (; x; x &= x - 1) n++; return n; };

export function fnv1a(s) {  // as api.fnv1a
  let h = 0x811c9dc5;
  for (const b of new TextEncoder().encode(s)) {
    h ^= b;
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h >>> 0;
}

// "21¹" -> "21-1", "6.228¹ str." -> "6.228-1", "52 straipsnis" -> "52"
export function articleLabel(s) {
  let t = String(s || "").trim().replace(/(\d)([⁰¹²³⁴⁵⁶⁷⁸⁹]+)/g, (m, d, x) => d + "-" + [...x].map((c) => SUP.indexOf(c)).join(""));
  if (/pried|annex/i.test(t)) {  // an annex: "6 priedas", "V priedas" (EU), "priedas-6"; no number: the act's only one
    // (lettered: "A priedas" (2015/848); an appendix numbered by its annex: "priedas-I-A", "II-B priedėlis" (2021/2139))
    const app = t.match(/(?:^|\s)([IVXLC]+|\d+)\s+priedo\s+([A-Z])\s+priedėl/i);  // "I priedo A priedėlis" (the site's label)
    if (app) return "priedas-" + app[1].toUpperCase() + "-" + app[2].toUpperCase();
    const n = t.match(/(?:^|[\s-])((?:\d+(?:-\d+)?|[IVXLC]+[a-z]?)(?:-[A-Z])?|[A-Z])(?=$|[\s.-])/);
    return "priedas-" + (n ? n[1] : "1");
  }
  const m = t.match(/\d+(?:\.\d+)*(?:-\d+)?(?:[a-z]{1,2}(?![a-ząčęėįšųūž]))?/);  // "4a": an EU act's inserted article
  return m ? m[0] : null;
}

// --- data --------------------------------------------------------------------------------------------
const memo = new Map();  // per isolate: small, frequently used files

async function getJSON(env, path, opts = {}) {
  // one request's own cache (`env._files`, set by the calls that read many files: alternative wordings, batches): a file
  // read once however many searches or articles need it
  if (!env._files) return loadJSON(env, path, opts);
  if (!env._files.has(path)) env._files.set(path, loadJSON(env, path, opts));
  return env._files.get(path);
}

// a request's own file cache, once (nested calls keep the outer one); the bindings (ASSETS, HISTORY) stay reachable
const ownFiles = (env) => (env._files ? env : Object.assign(Object.create(env), { _files: new Map() }));

async function loadJSON(env, path, { keep = false, text = false, bytes = false } = {}) {
  const hit = memo.get(path);
  // (the static assets belong to the Worker's version: a new build is a new isolate, so nothing here grows old; parsing
  // them again every 10 minutes cost a search 20 ms)
  if (hit && (env.ASSETS || Date.now() - hit.t < 10 * 60 * 1000)) return hit.v;
  const headers = { "User-Agent": "atviri-teises-aktai-mcp" };
  if (env.ACCESS_CLIENT_ID) {  // while the site is behind Cloudflare Access (private staging)
    headers["CF-Access-Client-Id"] = env.ACCESS_CLIENT_ID;
    headers["CF-Access-Client-Secret"] = env.ACCESS_CLIENT_SECRET || "";
  }
  const r = env.ASSETS ? await asset(env, path)  // the site deployed with this Worker (D-032): no subrequest
    : await fetch(env.SITE_ORIGIN.replace(/\/$/, "") + path, { headers, cf: { cacheTtl: 3600, cacheEverything: true } });
  if (!r.ok) {
    if (r.status === 404) return null;
    throw new Error(`site answered ${r.status} for ${path}`);
  }
  const v = bytes ? new Uint8Array(await r.arrayBuffer()) : text ? await r.text() : await r.json();
  if (keep) memo.set(path, { t: Date.now(), v });
  return v;
}

// A site file from the static assets; their redirects (".html" dropped, trailing slashes) followed, as fetch() would.
async function asset(env, path) {
  let r;
  for (let i = 0, u = new URL(path, "https://assets.invalid"); i < 3; i++) {
    r = await env.ASSETS.fetch(new Request(u));
    if (r.status < 300 || r.status >= 400 || !r.headers.get("Location")) break;
    u = new URL(r.headers.get("Location"), u);
  }
  return r;
}

// --- reading a large file without parsing it whole ------------------------------------------------------
// A search reads megabytes of index and needs a few entries of each file: JSON.parse of whole files was most of its CPU
// (2026-12-23: searches of 4-12 words went over the Worker's 50 ms and were cut off with Cloudflare's error 1102). These
// find the entries in the file's text and parse only those. They rest on one property of JSON: inside a string a quote is
// always written \", so `"stem":[` or `],[12,"` in the text is always the structure, never someone's words. The files
// are as api.py and fulltext.py write them (compact); each reader takes any other shape by parsing it whole.
const getText = (env, path) => getJSON(env, path, { text: true });

// the postings of a stem in a full-text shard ({"stem":[ids],…}), as an array of ids, each once: of the stem itself, or of
// every stem that starts with it (`prefix`)
export function postingsOf(text, stem, prefix) {
  const lists = [], mark = '"' + stem + (prefix ? "" : '"');
  for (let at = text.indexOf(mark); at >= 0; at = text.indexOf(mark, at + 1)) {
    const q = text.indexOf('"', at + 1);
    if (text.slice(q, q + 3) !== '":[')  // another shape
      return [...new Set(Object.entries(JSON.parse(text)).flatMap(([k, v]) => (k === stem || (prefix && k.startsWith(stem)) ? v : [])))];
    lists.push(JSON.parse(text.slice(q + 2, text.indexOf("]", q) + 1)));
    if (!prefix) break;
  }
  return lists.length === 1 ? lists[0] : [...new Set(lists.flat())];
}

// the search items at the positions `want` (ascending) of a block ([[act, "label", …],…], `n` of them)
export function itemsAt(text, n, want) {
  const starts = [1];
  for (let at = text.indexOf("],["); at >= 0; at = text.indexOf("],[", at + 1)) {
    let i = at + 3, c = text.charCodeAt(i);
    while (c >= 48 && c <= 57) c = text.charCodeAt(++i);
    if (i > at + 3 && c === 44 && text.charCodeAt(i + 1) === 34) starts.push(at + 2);  // `],[12,"`
  }
  if (starts.length !== n || want.length * 2 > n) { const all = JSON.parse(text); return want.map((i) => all[i]); }
  return want.map((i) => (i < n ? JSON.parse(text.slice(starts[i], i + 1 < n ? starts[i + 1] - 1 : text.lastIndexOf("]"))) : undefined));
}

// one article of a text file ({"52":{"label":"52",…},…}), or null
export function articleIn(text, label) {
  const key = JSON.stringify(label), at = text.indexOf(`${key}:{"label":${key},`);
  if (at >= 0) {
    const from = at + key.length + 1, next = text.indexOf('":{"label":"', from);
    const to = next < 0 ? text.lastIndexOf("}") : text.lastIndexOf('},"', next) + 1;
    try { return JSON.parse(text.slice(from, to)); } catch { /* another shape: whole, below */ }
  } else if (!text.includes(key)) return null;
  return JSON.parse(text)[label] || null;
}
const readArticle = async (env, a, label) => {
  const text = await getText(env, `/api/v1/text/${a.key}/${fnv1a(label) % a.chunks}.json`);
  return text ? articleIn(text, label) : null;
};

const meta = (env) => getJSON(env, "/api/v1/meta.json", { keep: true });
const acts = async (env) => (await getJSON(env, "/api/v1/acts.json", { keep: true })).acts;

async function findAct(env, name) {
  if (!name) return null;
  const reg = await register(env);
  const f = fold(String(name)).replace(/\s+/g, " ").trim();
  // a short name, or the TAR code (CELEX for EU acts) as in the URLs ("110203NISAK14/3-742": its pages are at
  // /ta/110203NISAK14-3-742/); of two acts, the first in the list
  const first = Math.min(reg.place("!" + f), reg.place("/" + f.replace(/\//g, "-")));
  if (first < Infinity) return reg.at(first);
  return reg.get(f) || reg.get("=" + f) || euNumbered(reg, f) || (f.length >= 6 && reg.startingWith(f)) || null;
}

function envelope(m) {
  return {
    unofficial: true,
    notice: "Neoficialus tekstas. Oficialus skelbimas – tik Teisės aktų registre (e-tar.lt), ES teisės – Europos Sąjungos oficialiajame leidinyje " +
      "(EUR-Lex). Unofficial text; the official publication is e-tar.lt (Lithuanian law) or the EU Official Journal (EUR-Lex).",
    status_day: m && m.status_day, data_checked: m && m.data_checked,
    open_data_newest_publication: m && m.register_newest_publication,
  };
}

// --- a label whose day has passed -------------------------------------------------------------------------------
// Labels are worked out at night for that day. From midnight until the new build is up, and all day when a build fails (2027-01-01),
// a provision that changed since must not be given as "Galioja šiandien": its label becomes "Neaišku, ar galioja" with the reason
// (the pages say it to people in app.js). The build's own list of coming label changes says which provisions: one place for every tool.
const PASSED = "Neaišku, ar galioja";
export const vilniusDay = (ms) => new Date(ms).toLocaleDateString("sv-SE", { timeZone: "Europe/Vilnius" });

export async function onlyTodaysLabels(env, out) {
  const m = await meta(env), today = vilniusDay(Date.now());
  if (!out || !m || !m.status_day || today <= m.status_day) return out;
  const page = (u) => u.split("#")[0], passed = new Map();
  for (const x of ((await getJSON(env, "/api/v1/upcoming.json", { keep: true })) || {}).label_changes_next_30_days || [])
    if (x.on <= today && !(passed.get(page(x.url)) <= x.on)) passed.set(page(x.url), x.on);
  if (!passed.size) return out;
  const walk = (v) => {  // a copy: the files read are kept between requests
    if (Array.isArray(v)) return v.map(walk);
    if (!v || typeof v !== "object") return v;
    const o = Object.fromEntries(Object.entries(v).map(([k, x]) => [k, walk(x)]));
    const on = typeof o.url === "string" && passed.get(page(o.url));
    const s = o.status, was = s && typeof s === "object" ? s.label : s || o.status_label;
    if (!on || !was || (s && s.state === "as_of_date")) return o;
    const note = `Žyma „${was}“ nustatyta ${m.status_day}; nuo ${on} ši nuostata keičiasi, o svetainė dar neperskaičiuota – tikrinkite e-tar.lt. ` +
      `(The label was worked out on ${m.status_day}; this provision changes from ${on} and the site has not been rebuilt yet: check e-tar.lt.)`;
    if (s && typeof s === "object") o.status = { ...s, state: "unknown", label: PASSED, note };
    else { if (s) o.status = PASSED; else o.status_label = PASSED; if (o.state) o.state = "unknown"; o.status_note = note; }
    return o;
  };
  return walk(out);
}

// --- dated answers (D-029): the official consolidations since 2020, in the R2 bucket HISTORY ---------------
async function r2json(env, key) {
  const o = await env.HISTORY.get(key);
  return o ? o.json() : null;
}

export function isoDate(s) {
  const m = String(s || "").trim().match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!m) return null;
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));  // a real calendar day ("9999-99-99" is not one)
  return d.getUTCFullYear() === +m[1] && d.getUTCMonth() === +m[2] - 1 && d.getUTCDate() === +m[3] ? `${m[1]}-${m[2]}-${m[3]}` : null;
}

async function articleOn(env, a, label, date, m) {
  if (!env.HISTORY) return { error: "dated answers are not enabled on this server yet; without `date` you get today's text" };
  const vs = await r2json(env, `v1/${a.key}/versions.json`);
  const v = vs && vs.versions.filter((x) => x.from <= date && date <= x.to).pop();
  if (!v) {
    const before = vs && vs.versions.filter((x) => x.to < date).pop(), after = vs && vs.versions.find((x) => x.from > date);
    return { ...envelope(m), act: { key: a.key, cite: a.cite, name: a.name, official_url: a.official_url }, date,
             error: `the open data hold no official consolidation of ${a.cite} for ${date}` +
                    ` (covered: ${vs ? vs.covered_from + " – " + vs.covered_to + (vs.gaps.length ? ", with gaps" : "") : "nothing"}); ` +
                    "see the version list on e-tar.lt",
             nearest: { before: before && { from: before.from, to: before.to }, after: after && { from: after.from, to: after.to } } };
  }
  const man = await r2json(env, `v1/${a.key}/m/${v.manifest}`);
  let l = label, entry = man && man.articles[l], anchor = null;
  if (!entry && label.includes(".") && a.unit === "punktas") { l = label.split(".")[0]; entry = man && man.articles[l]; anchor = "p" + label; }
  if (!entry) return { ...envelope(m), error: `${a.cite} had no ${a.unit} ${label} on ${date} (consolidation ${v.from} – ${v.to})` };
  const art = await r2json(env, `v1/a/${entry[0]}.json`);
  const variant = (art.variants || []).find((x) => (!x.from || x.from <= date) && (!x.to || date <= x.to));
  return {
    ...envelope(m), act: { key: a.key, cite: a.cite, name: a.name, official_url: a.official_url },
    label: l, number: l.replace(/-(\d+)/, (x, d) => [...d].map((c) => SUP[+c]).join("")), date, title: art.title,
    status: { label: `Seimo kanceliarijos suvestinė redakcija, galiojusi ${v.from} – ${v.to}`, state: "as_of_date",
              note: v.open_end ? `the open data's last consolidation (the table stopped updating on ${v.to}); later changes are not shown`
                               : "the Chancellery's official consolidation in force on that date" },
    text: (variant ? variant.text : art.text).map((t) => ({ text: t })), amended_by: art.amended_by,
    version: { from: v.from, to: v.to, source: v.source, id: v.id, prepared: v.prepared },
    url: anchor ? `#${anchor}` : undefined,
    cite: `${a.cite} ${l} (redakcija, galiojusi ${date}; Seimo kanceliarijos suvestinė redakcija ${v.from} – ${v.to})`,
  };
}

// --- what changed between two dates; is a past text still today's (D-078) ----------------------------------------
// From the same history: v1/<act>/changes.json (bin/export_history.py) holds every article's periods with an id of
// their words (title, text, dated variants: equal ids = the same text), so a whole act is compared in one read; one
// article adds its timeline (h/<label>.json: what changed, word by word) and its texts (a/<hash>.json).
const FORMULA_MARK = " [formulė šaltinio tekste pateikta paveikslėliu – žr. e-tar.lt]";  // as render.FORMULA_MARK
const dayShift = (d, n) => new Date(Date.parse(d + "T00:00:00Z") + n * 86400000).toISOString().slice(0, 10);
const prettyLabel = (l) => l.replace(/-(\d+)/, (x, d) => [...d].map((c) => SUP[+c]).join(""));

// A line as both the history and the pages have it: the pages show a flattened superscript as such ("31." → "3¹.",
// "22-1." → "22¹.") and mark a formula given as a picture; neither is a change of the text.
export function plainLine(t) {
  return String(t || "").replace(FORMULA_MARK, "").replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹]/g, (c) => String(SUP.indexOf(c)))
    .replace(/^(\d+(?:\.\d+)*)-(\d+)(?=[.)])/, "$1$2").replace(/\s+/g, " ").trim();
}

// One part's lines ("2", "d2", "3¹", "3-1"; a rule's sub-point "52.1", "3.2¹"): from the line numbered so up to the next
// numbered line that is not under it; null if the text has no such part. A flattened superscript reads like another
// number ("3.2¹." is "3.21." in the source texts, and KET 3 has a 3.21 too): the line right after its base's ("3.2.")
// is 3.2¹, the one after "3.20." is 3.21.
export function partLines(lines, part) {
  const p = String(part).replace(/^#?[dp](?=\d)/, "").replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹]+/g, (x) => "-" + [...x].map((c) => SUP.indexOf(c)).join(""));
  const flat = p.replace(/-(\d+)/g, "$1");
  const head = new RegExp("^" + flat.replace(/\./g, "\\.") + "\\.(\\s|$)"), num = /^(\d+(?:\.\d+)*)\.(?:\s|$)/;
  const hits = lines.map((l, k) => (head.test(l) ? k : -1)).filter((k) => k >= 0);
  if (!hits.length) return null;
  const sup = p.match(/^(.*?)-(\d+)$/), last = p.match(/^(.*?)(\d+)$/);
  const before = sup ? sup[1] : last && +last[2] > 1 ? last[1] + (+last[2] - 1) : null;  // the line it follows
  const b = before ? lines.findIndex((l) => l.startsWith(before + ".") && num.test(l) && l.match(num)[1] === before) : -1;
  const i = hits.find((k) => k > b) ?? hits[0];
  let j = i + 1;
  while (j < lines.length) {
    const k = lines[j].match(num);
    if (k && !k[1].startsWith(flat + ".")) break;
    j++;
  }
  return lines.slice(i, j);
}

// the Register's notes in a text ("TAR pastaba. …", e.g. of a Constitutional Court ruling): not the law's words, so not
// compared (as the change index's words in bin/export_history.py); a new one is listed
const isNote = (l) => /^TAR pastaba\b/.test(l);
const linesOf = (texts) => texts.map(plainLine);
const textOn = (art, day) => {  // an article's lines on a day (its dated variant if it has one), as plainLine
  const v = (art.variants || []).find((x) => (!x.from || x.from <= day) && (!x.to || day <= x.to));
  return linesOf(v ? v.text : art.text);
};
const sameLines = (x, y) => Boolean(x && y) && x.length === y.length && x.every((l, i) => l === y[i]);
const periodAt = (ps, d) => (ps || []).filter((p) => p[0] <= d && d <= p[1]).pop() || null;  // (the later start, as articleOn)
// a period of one text; `to` null: it still applies today (later consolidations already published don't make its end certain)
const periodOut = (p, today) => p && { from: p[0], to: p[1] >= today ? null : p[1], open_end: p[3] ? true : undefined };

// why the history can't answer day d for the act (null: it can)
function uncovered(c, d) {
  const g = (c.gaps || []).find((x) => x.from <= d && d <= x.to);
  if (g) return `no consolidation of the act in the open data for ${g.from} – ${g.to}`;
  if (!c.covered_from || d < c.covered_from || d > c.covered_to) return `the history covers ${c.covered_from || "nothing"} – ${c.covered_to || ""}`;
  return null;
}
const coverage = (c) => ({ from: c.covered_from, to: c.covered_to, gaps: c.gaps && c.gaps.length ? c.gaps : undefined });

// When an article's text changed between two covered days: {on: D} (the new text applies from D) or, across days the
// open data hold no consolidation for, {between: [D1, D2]} (on one of those days); also when it was added or removed.
export function changeDays(ps, from, to, c) {
  const at = (lastKnown, firstNew) => (dayShift(lastKnown, 1) === firstNew ? { on: firstNew } : { between: [dayShift(lastKnown, 1), firstNew] });
  const gapAt = (d) => (c.gaps || []).find((x) => x.from <= d && d <= x.to);
  const knownBefore = (d) => { const g = gapAt(dayShift(d, -1)); return g ? dayShift(g.from, -1) : dayShift(d, -1); };
  const knownFrom = (d) => { const g = gapAt(d); return g ? dayShift(g.to, 1) : d; };
  const within = ps.filter((p) => p[1] >= from && p[0] <= to), out = [];
  if (!within.length) return out;
  if (within[0][0] > from) out.push({ ...at(knownBefore(within[0][0]), within[0][0]), added: true });
  for (let i = 1; i < within.length; i++) {
    const [p, q] = [within[i - 1], within[i]];
    if (knownFrom(dayShift(p[1], 1)) !== q[0]) {  // not there for a while, then back
      out.push({ ...at(p[1], knownFrom(dayShift(p[1], 1))), removed: true }, { ...at(knownBefore(q[0]), q[0]), added: true });
    } else if (p[2] !== q[2]) out.push(at(p[1], q[0]));
  }
  const last = within[within.length - 1];
  if (last[1] < to) out.push({ ...at(last[1], knownFrom(dayShift(last[1], 1))), removed: true });
  return out;
}

// the article's page today and its dated page (/kaip-buvo/, D-030)
const pageOf = (a, l) => a.url + (a.unit === "punktas" ? "p/" : "str/") + l + "/";
const datedOf = (a, url, d) => `${new URL(a.url).origin}/kaip-buvo/?u=${encodeURIComponent(new URL(url).pathname)}&data=${d}`;

async function changeIndex(env, a) {  // the act's change index, or why there is none
  const c = await r2json(env, `v1/${a.key}/changes.json`);
  if (c) return { c };
  const vs = await r2json(env, `v1/${a.key}/versions.json`);
  return { error: vs ? `the change index of ${a.cite} is not in the history yet; get_article with \`date\` reads one article on a past date`
                     : `the open data hold no official consolidation of ${a.cite} since 2020 (the history has none of this act); see the version list on e-tar.lt` };
}

const CHANGED_NOTE = "From the Seimas Chancellery's official consolidations in the open data (since 2020), never ours; title and text " +
  "compared line by line. changed_on: the day the new text applies; `between`: the open data hold no consolidation for some of " +
  "those days, the change applied on one of them. to: null: the text still applies today. open_end: the old table's last version, known to apply at least until `to`. " +
  "Read the texts on the dated pages (from_page, to_page) or with get_article and `date`.";

export async function whatChanged(env, { act, from, to, article, n, limit, offset }) {
  article = article ?? n;
  if (!act) return { error: "missing parameter `act` (key, abbreviation, TAR code or name; see list_acts)" };
  const a = await findAct(env, act);
  if (!a) return { error: `unknown act "${act}"; see list_acts` };
  const m = await meta(env), today = m.status_day;
  if (!from) return { error: "missing parameter `from`: the earlier date, YYYY-MM-DD (2020-01-01 or later)" };
  const f = isoDate(from), t = to === undefined || to === null || to === "" ? today : isoDate(to);
  if (!f) return { error: `"${from}" is not a date (YYYY-MM-DD)` };
  if (!t) return { error: `"${to}" is not a date (YYYY-MM-DD)` };
  if (f >= t) return { error: "`from` must be before `to`" };
  if (t > today) return { error: `${t} is after today (${today}): the history holds texts in force up to today; adopted future wordings: get_article (future) and upcoming_changes` };
  const label = article === undefined || article === null || article === "" ? null : articleLabel(article);
  if (article && !label) return { error: `"${article}" is not an article or point number` };
  if (label && label.startsWith("priedas-")) return { error: "past wordings of annexes are not kept (articles and points only)" };
  if (!env.HISTORY) return { error: "dated answers are not enabled on this server yet" };
  const [{ c, error }, idx] = await Promise.all([changeIndex(env, a), label ? null : getJSON(env, new URL(a.url).pathname + "articles.json")]);
  if (error) return { error };
  for (const d of [f, t]) {
    const why = uncovered(c, d);
    if (why) return { ...envelope(m), act: { key: a.key, cite: a.cite, name: a.name, official_url: a.official_url }, covered: coverage(c),
                      error: `the open data hold no official consolidation of ${a.cite} for ${d} (${why}); see the version list on e-tar.lt` +
                             (d === today && label ? "; to compare a past text with today's, use check_still_valid" : "") };
  }
  const actOut = { key: a.key, cite: a.cite, name: a.name, official_url: a.official_url };
  const item = (l, ps, page, title, always = false) => {
    const pf = periodAt(ps, f), pt = periodAt(ps, t);
    if (!pf && !pt) return null;
    const change = !pf ? "added" : !pt ? "removed" : pf[2] !== pt[2] ? "changed" : null;
    return { label: l, number: prettyLabel(l) !== l ? prettyLabel(l) : undefined, title: title || undefined, change,
             on_from: periodOut(pf, today), on_to: periodOut(pt, today),
             changed_on: change || always ? changeDays(ps, f, t, c) : undefined,
             from_page: pf ? datedOf(a, page, f) : undefined, to_page: pt && t !== today ? datedOf(a, page, t) : undefined, url: page };
  };
  if (label) {  // one article (a rule's sub-point: its point), with what changed word by word
    let l = label, entry = c.articles.find((x) => x[0] === l);
    if (!entry && l.includes(".") && a.unit === "punktas") { l = l.split(".")[0]; entry = c.articles.find((x) => x[0] === l); }
    if (!entry) return { ...envelope(m), act: actOut, error: `${a.cite} has no ${a.unit} ${label} in the history (consolidations ${c.covered_from} – ${c.covered_to})` };
    const h = (await r2json(env, `v1/${a.key}/h/${l}.json`)) || { periods: [] };
    const x = item(l, entry[1], pageOf(a, l), (h.periods[h.periods.length - 1] || {}).title, true);
    if (!x) return { ...envelope(m), act: actOut, error: `${a.cite} had no ${a.unit} ${label} on ${f} nor on ${t}` };
    const words = (d) => { const p = h.periods.find((y) => y.from === d); return p && p.changes && p.changes.length ? p.changes : undefined; };
    return { ...envelope(m), act: actOut, from: f, to: t, ...x, changed: Boolean(x.change),
             changed_on: x.changed_on.length ? x.changed_on.map((w) => ({ ...w, changes: words(w.on || w.between[1]) })) : undefined,
             note: CHANGED_NOTE + " changes: the words changed on that day (<del>, <ins>), as on the dated pages." };
  }
  const byLabel = new Map(((idx && idx.articles) || []).map((x) => [x.label, x]));
  const all = c.articles.map(([l, ps]) => item(l, ps, (byLabel.get(l) || {}).url || pageOf(a, l), (byLabel.get(l) || {}).title)).filter((x) => x && x.change);
  const off = Math.max(0, Number(offset) || 0), lim = Math.max(1, Math.min(Number(limit) || 100, 300));
  const counts = { changed: 0, added: 0, removed: 0 };
  for (const x of all) counts[x.change]++;
  return { ...envelope(m), act: actOut, from: f, to: t, compared: c.articles.length, counts, total: all.length, offset: off,
           next_offset: off + lim < all.length ? off + lim : undefined, articles: all.slice(off, off + lim),
           note: CHANGED_NOTE + " An article whose text changed and changed back between the two dates is not listed." };
}

export async function checkStillValid(env, { act, article, n, part, date }) {
  article = article ?? n;
  if (!act) return { error: "missing parameter `act` (key, abbreviation, TAR code or name; see list_acts)" };
  if (article === undefined || article === null || article === "") return { error: "missing parameter `article` (or `n`): an article or point number, e.g. \"52\"" };
  const a = await findAct(env, act);
  if (!a) return { error: `unknown act "${act}"; see list_acts` };
  const label = articleLabel(article);
  if (!label) return { error: `"${article}" is not an article or point number` };
  if (label.startsWith("priedas-")) return { error: "past wordings of annexes are not kept (articles and points only)" };
  const m = await meta(env), today = m.status_day;
  if (!date) return { error: "missing parameter `date`: the day whose text to check, YYYY-MM-DD (2020-01-01 or later)" };
  const d = isoDate(date);
  if (!d) return { error: `"${date}" is not a date (YYYY-MM-DD)` };
  if (d >= today) return { error: `${d} is not before today (${today}): today's text is get_article without \`date\`` };
  if (!env.HISTORY) return { error: "dated answers are not enabled on this server yet" };
  // a rule's sub-point ("52.1"): its point's history, compared on that sub-point
  const sub = label.includes(".") && a.unit === "punktas" ? label.split(".")[0] : null;
  const [{ c, error }, h1, h2, cur] = await Promise.all([changeIndex(env, a), r2json(env, `v1/${a.key}/h/${label}.json`),
    sub ? r2json(env, `v1/${a.key}/h/${sub}.json`) : null, siteArticle(env, a, label).then((x) => x.art)]);
  if (error) return { error };
  const l = h1 || !sub ? label : sub, h = h1 || h2, want = part || (l !== label ? label : null);
  const ps = (c.articles.find((x) => x[0] === l) || [])[1] || [];
  const actOut = { key: a.key, cite: a.cite, name: a.name, official_url: a.official_url };
  const page = cur ? cur.url : pageOf(a, l);
  const anchor = want ? "#" + (a.unit === "punktas" ? "p" : "d") + String(want).replace(/^#?[dp](?=\d)/, "")
    .replace(/(\d)([⁰¹²³⁴⁵⁶⁷⁸⁹]+)/g, (x, k, s) => k + "-" + [...s].map((ch) => SUP.indexOf(ch)).join("")) : "";
  const todayOut = cur ? { status: cur.status && cur.status.label, state: cur.status && cur.status.state, url: page + anchor }
    : { in_text: false };
  const base = { ...envelope(m), act: actOut, article: prettyLabel(l), label: l, part: want || undefined, date: d };
  const why = uncovered(c, d), pd = periodAt(ps, d);
  if (why || !pd || !h) return { ...base, answer: "not_in_history", today: todayOut, covered: coverage(c),
    reason: why ? `the open data hold no official consolidation of ${a.cite} for ${d} (${why})`
                : `${a.cite} had no ${a.unit} ${label} in the consolidation in force on ${d}`,
    note: "Only the Seimas Chancellery's official consolidations since 2020 answer a past date; see the version list on e-tar.lt." };
  const last = ps[ps.length - 1];
  const hashOf = (p) => (h.periods.find((x) => x.from === p[0]) || {}).hash;
  const [artD, artL] = await Promise.all([r2json(env, `v1/a/${hashOf(pd)}.json`),
    last[2] !== pd[2] && c.covered_to < today && last[1] >= c.covered_to ? r2json(env, `v1/a/${hashOf(last)}.json`) : null]);
  if (!artD) throw new Error(`history object for ${a.key} ${l} ${pd[0]} is missing`);
  const pick = (lines) => { const law = lines && lines.filter((l) => !isNote(l)); return law && want ? partLines(law, want) : law; };
  const thenAll = textOn(artD, d), nowAll = cur ? linesOf(cur.text.map((b) => b.text)) : [];
  const thenLines = pick(thenAll), nowLines = cur ? pick(nowAll) : null;
  const newNotes = nowAll.filter((l) => isNote(l) && !thenAll.includes(l));
  if (want && !thenLines && !nowLines) return { error: `${a.cite} ${prettyLabel(l)} has no part "${want}" on ${d} nor today` };
  const titleNow = cur ? plainLine(cur.title) : null;
  const sameTitle = want || plainLine(artD.title) === titleNow;
  const same = sameLines(thenLines, nowLines) && sameTitle;
  // when it changed: the history's days, and after the history's last day, today's text against its last one
  const changed_on = changeDays(ps, d, today < c.covered_to ? today : c.covered_to, c);
  let mismatch = false;
  if (c.covered_to < today && last[1] >= c.covered_to) {  // the history ends before today: its last text against today's
    const lastLines = last[2] === pd[2] ? thenLines : pick(textOn(artL, last[1]));
    const lastTitle = want || plainLine((last[2] === pd[2] ? artD : artL).title) === titleNow;
    if (!(sameLines(lastLines, nowLines) && lastTitle)) changed_on.push({ between: [dayShift(last[1], 1), today], after_history: true });
  } else if (last[1] >= today && last[2] === pd[2] && !same) mismatch = true;  // the history's text for today is the text of `date`
  return { ...base, answer: same ? "same" : "changed",
           then: { ...periodOut(pd, today), in_text: thenLines ? undefined : false, page: datedOf(a, page, d) },
           today: { ...todayOut, in_text: nowLines ? undefined : false, new_notes: newNotes.length ? newNotes : undefined },
           changed_on: changed_on.length ? changed_on : undefined,
           history_until: c.covered_to < today ? c.covered_to : undefined,
           caution: mismatch ? "the official consolidation in force today (in the history) has the text of `date`, this site's text today differs: check e-tar.lt"
             : todayOut.state && todayOut.state !== "current"
             ? `today's label is "${todayOut.status}", not "Galioja šiandien": the text compared as today's may not be the one in force; check e-tar.lt` : undefined,
           note: "The text in force on `date` (the Seimas Chancellery's official consolidation then) compared line by line with today's " +
                 "text on this site" + (want ? " (this part only)" : ", title included") + "; the pages' display of superscripts and formulas " +
                 "ignored, and the Register's notes (\"TAR pastaba\": today.new_notes lists those added since). changed_on: when the article's text changed" + (want ? " (any part of it)" : "") + ": `on` the day the new text " +
                 "applies; `between` a range of days without a consolidation in the open data (after_history: after the history's last " +
                 "day, found by comparing with today's text)." };
}

// --- tools -------------------------------------------------------------------------------------------
export async function getArticle(env, { act, article, n, part, date, find, offset }, max, near) {
  article = article ?? n;  // REST used `n`, MCP `article`: both everywhere
  if (!act) return { error: "missing parameter `act` (key, abbreviation, TAR code or name; see list_acts)" };
  if (article === undefined || article === null || article === "") return { error: "missing parameter `article` (or `n`): an article or point number, e.g. \"52\"" };
  const a = await findAct(env, act);
  if (!a) return { error: `unknown act "${act}"; see list_acts` };
  const label = articleLabel(article);
  if (!label) return { error: `"${article}" is not an article or point number` };
  const isAnnex = label.startsWith("priedas-");
  if (date && isAnnex) return { error: "past wordings of annexes are not kept (articles and points only): without `date` you get the annex of the stored consolidation" };
  if (date) {
    const m = await meta(env), d = isoDate(date);
    if (!d) return { error: `"${date}" is not a date (YYYY-MM-DD)` };
    if (d < m.status_day) return articleOn(env, a, label, d, m);
    // today or later: today's text, whose answer says what changes when (status, future)
  }
  const { art, anchor } = await siteArticle(env, a, label);
  if (!art) return { error: isAnnex ? `${a.cite} has no annex ${label.slice(8)} on this site (see get_act_contents: annexes)`
                                    : `${a.cite} has no ${a.unit} ${label} in the current text`, act: a.key, url: a.url };
  const out = { act: { key: a.key, cite: a.cite, name: a.name, official_url: a.official_url }, ...art,
                url: anchor ? art.url + "#" + anchor : art.url };
  return part ? onePart(out, String(part)) : pageOfText(out, find, offset, max, near);
}

// An article (or point) as the site has it today, whole; a sub-point ("52.1"): its point, with the anchor p52.1
async function siteArticle(env, a, label) {
  const tryLabel = (l) => readArticle(env, a, l);
  const art = await tryLabel(label);
  if (art || !label.includes(".") || a.unit !== "punktas") return { art, anchor: null };
  const point = await tryLabel(label.split(".")[0]);
  return { art: point, anchor: point ? "p" + label : null };
}

// A long annex in pieces: CLP's annex VI is 1.4 million characters, too much for an agent's context in one answer. `find`:
// the blocks (table rows, paragraphs) holding these words, e.g. a substance's name or CAS number; otherwise from `offset`,
// up to MAX_TEXT characters, saying how to go on. Shorter texts are untouched.
const MAX_TEXT = 60000;
const READ_TEXT = 12000;  // of each text that comes with a search (`read`): three laws' articles, not one annex of 60,000 (D-101)
const blockText = (b) => (typeof b === "string" ? b : (b && b.text) || "");
function pageOfText(out, find, offset, max = MAX_TEXT, near) {
  const blocks = Array.isArray(out.text) ? out.text : [];
  if (find) {
    const words = fold(String(find)).split(/\s+/).filter(Boolean);
    const hits = blocks.filter((b) => { const t = fold(blockText(b)); return words.every((w) => t.includes(w)); });
    return { ...out, text: hits.slice(0, 50), find: String(find), found: hits.length, blocks_total: blocks.length,
             note: hits.length > 50 ? `the first 50 of ${hits.length}: use more words` : hits.length ? undefined : `no block of this ${out.annex ? "annex" : "text"} holds all these words` };
  }
  let from = Math.max(0, Math.floor(Number(offset) || 0)), to, size;
  const fill = () => { to = from; size = 0;
    while (to < blocks.length && (to === from || size + blockText(blocks[to]).length <= max)) size += blockText(blocks[to++]).length; };
  fill();
  // a long text read for one of its parts: from that part, when the first piece doesn't reach it
  const at = near && to < blocks.length ? blocks.findIndex((b) => b && b.anchor === near) : -1;
  if (at >= to) { from = at; fill(); }
  if (from === 0 && to >= blocks.length) return out;
  return { ...out, text: blocks.slice(from, to), blocks_total: blocks.length, offset: from,
           next_offset: to < blocks.length ? to : undefined,
           note: to < blocks.length ? `blocks ${from}–${to - 1} of ${blocks.length}: next with offset=${to}${out.chapters ? ", a chapter's own offset (chapters)" : ""}, or look something up with \`find\`` : `the last blocks, ${from}–${to - 1} of ${blocks.length}` };
}

// One part of an article ("d107" or "107"; a rule's sub-point "p8.12" or "8.12"): its block and those under it, and the
// future wording of that part when there is one, so an agent needn't load a 100-part definitions article (feedback P5)
function onePart(out, part) {
  const p = part.replace(/^#/, "").replace(/(\d)([⁰¹²³⁴⁵⁶⁷⁸⁹]+)/g, (x, d, s) => d + "-" + [...s].map((c) => SUP.indexOf(c)).join(""));
  const want = /^[dp]/.test(p) ? [p] : ["d" + p, "p" + p, "p" + out.label + "." + p];
  const mine = (b) => want.some((w) => b.anchor === w || (b.anchor || "").startsWith(w + "-") || (b.anchor || "").startsWith(w + "."));
  const blocks = (out.text || []).filter(mine);
  if (!blocks.length) return { error: `${out.cite ? out.cite.split(" (")[0] : out.label} has no part "${part}"; parts: ` +
    (out.text || []).map((b) => b.anchor).filter(Boolean).slice(0, 40).join(", "), url: out.url };
  const num = want[0].replace(/^[dp]/, "").replace(/-(\d+)$/, (x, d) => [...d].map((c) => SUP[+c]).join(""));
  const futureText = out.future && Array.isArray(out.future.text)
    ? out.future.text.filter((t) => t.startsWith(num + ".") || t.startsWith(num.replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹]+/, (s) => [...s].map((c) => SUP.indexOf(c)).join("")) + ".")) : null;
  return { ...out, text: blocks, part: blocks[0].anchor, url: out.url.split("#")[0] + "#" + blocks[0].anchor,
           future: out.future ? { ...out.future, text: futureText } : out.future };
}

// --- definitions (feedback S2): where a term is defined, in every act -------------------------------------------
const defWords = (t) => (fold(String(t || "")).match(/[a-z]{4,}/g) || []).map((w) => (w.startsWith("asmen") ? "asmuo" : w));
const sameWord = (a, b) => {  // as definitions.same: one word, inflected (a shared start of all but the last 3 letters, ≥ 4)
  let n = 0;
  while (n < a.length && n < b.length && a[n] === b[n]) n++;
  return (n === a.length && n === b.length) || n >= Math.max(4, Math.max(a.length, b.length) - 3);
};
const seqMatch = (q, t) => q.length === t.length && q.every((w, i) => sameWord(w, t[i]));
const endsWith = (q, t) => q.length < t.length && q.every((w, i) => sameWord(w, t[t.length - q.length + i]));

const termWords = (query) => {  // the words of a query short enough to be a defined term, or null
  const q = defWords(String(query).slice(0, 120));
  return q.length && q.length <= 5 ? q : null;
};
// the files that hold the definitions a term can match: by the first 4 letters of its last word (every match shares them,
// sameWord; definitions.tail_keys), or, on a site built before 2026-12-23, by the first 2 of its first and last words
const defFiles = (m, q) => (m.defs ? [`${m.defs.path}${q[q.length - 1].slice(0, 4)}.json`]
  : [...new Set([q[0].slice(0, 2), q[q.length - 1].slice(0, 2)])].map((k) => `/api/v1/defs/${k}.json`));
async function defRows(env, m, q) {
  const rows = (await Promise.all(defFiles(m, q).map((f) => getJSON(env, f)))).flat().filter(Boolean);
  if (!m.defs || q.length < 2) return rows;
  // first the terms that have a word like the query's first one, then the others (the order of the older files)
  const near = (r) => { const t = defWords(r.term); return [t[0], t[t.length - 1], defWords(r.alias)[0]].some((w) => w && w.startsWith(q[0].slice(0, 2))); };
  return rows.filter(near).concat(rows.filter((r) => !near(r)));
}

const defKey = (d) => fold(String(d || "")).replace(/[^a-z0-9]+/g, " ").trim();

export async function findDefinition(env, { term, act, limit }) {
  const m = await meta(env);
  const q = defWords(term).slice(0, 8);
  if (!q.length) return { error: "missing or too short parameter `term`: a word or phrase of 4+ letters, e.g. \"vartotojo objektas\"" };
  limit = Math.max(1, Math.min(Number(limit) || 20, 50));
  let only = null;
  if (act) {
    only = await findAct(env, act);
    if (!only) return { error: `unknown act "${act}"; see list_acts` };
  }
  const rows = await defRows(env, m, q);
  // an act whose terms are "suprantamos taip, kaip jos apibrėžtos … įstatyme" (feedback P10): those acts' definitions too
  let via = [], from = new Set();
  if (only) {
    const refs = m.defs ? (await getJSON(env, `${m.defs.by_reference}${only.key}.json`)) || []
      : ((await getJSON(env, "/api/v1/definitions_by_reference.json")) || {}).references || [];
    via = refs.filter((r) => r.act === only.key && (!r.terms || r.terms.some((t) => seqMatch(q, defWords(t)))));
    for (const r of via) for (const a of r.acts) from.add(a.act);
  }
  const seen = new Set(), exact = [], narrower = [];
  for (const r of rows) {
    if (only && r.act !== only.key && !from.has(r.act)) continue;
    const id = r.url;
    if (seen.has(id)) continue;
    const tw = defWords(r.term), aw = defWords(r.alias);
    if (seqMatch(q, tw) || (aw.length && seqMatch(q, aw))) { seen.add(id); exact.push(r); }
    else if (endsWith(q, tw)) { seen.add(id); narrower.push(r); }  // "vartotojas" → "Elektros energijos vartotojas"
  }
  const out = (x) => ({ term: x.term, alias: x.alias || undefined, definition: x.definition, act: x.act, cite: x.cite,
                        act_name: x.act_name, number: x.number, anchor: x.anchor, url: x.url, status: x.status,
                        kind: x.kind === "title" ? "concept named by the article's title (candidate)" : "definition" });
  // the act's own definition first; one it takes from another act only if it has none of its own
  const own = only ? exact.filter((x) => x.act === only.key) : exact;
  const used = only && !own.length ? exact : own;
  const acts = new Set(used.map((x) => x.act));
  const by_reference = via.length ? via.map((r) => ({ text: r.text, url: r.url, terms: r.terms, acts: r.acts.map((a) => a.act),
                                                     not_on_site: r.not_on_site.length ? r.not_on_site : undefined })) : undefined;
  // one entry per wording: acts that define the term in the same words (CK 6.228¹ = VTAĮ 2 = …) are listed under it,
  // and narrower terms are names and links only (a follow-up call gives the text): "vartotojas" went 47 → ~15 KB (12-16)
  const grouped = [];
  for (const x of used.slice(0, limit)) {
    const same = grouped.find((g) => g._key === defKey(x.definition));
    if (same) (same.same_wording_in ||= []).push({ cite: x.cite, number: x.number, url: x.url, status: x.status });
    else grouped.push({ _key: defKey(x.definition), ...out(x) });
  }
  grouped.forEach((g) => delete g._key);
  return { ...envelope(m), term: String(term), results: grouped,
           narrower_terms: narrower.filter((x) => !only || x.act === only.key || !own.length).slice(0, limit)
             .map((x) => ({ term: x.term, cite: x.cite, number: x.number, url: x.url })),
           by_reference,
           note: only && !own.length && used.length ? `${only.name || only.key} does not define this term itself; it says its terms are understood as defined in the acts in by_reference.`
             : acts.size > 1 ? `Defined in ${acts.size} acts: the meanings can differ; use the act that governs your case.` : undefined };
}

// Alternative wordings in one call ("telefono numeris | ryšio duomenys", at most 3): each searched, the results merged in
// turn (first of each, then second …), each found once; every result says which wording found it (D-036)
export async function searchLaw(env, args) {
  env = ownFiles(env);
  // the small files every search needs, read together rather than one after another (each read is a round trip on the
  // host: a search took 9-15 of them, 1.2-2.7 s, 2026-11-09)
  // and the index files the query's words fall in (text, titles, definitions), in the same round: a file read the first
  // time at a Cloudflare location takes 250-430 ms whatever its size, 60 ms after (2026-11-11), so a search costs its
  // rounds of reads, not its bytes. A word that turns out to name an act ("darbo kodeksas") reads one in vain.
  const alts = String(args.query || "").split("|").map((x) => x.trim()).filter(Boolean).slice(0, 3);
  // (a question reads other files, below: asksQuestion)
  const pre = [...new Set(fold(alts.filter((x) => !asksQuestion(x)).join(" ").slice(0, 300)).split(/[^a-z]+/).filter((w) => w.length >= 4).slice(0, 12)
    .map((w) => w.slice(0, 2)))];
  for (const p of [meta(env), register(env), getJSON(env, "/api/v1/cited.json", { keep: true }), getJSON(env, "/api/v1/topics.json", { keep: true }),
    ...(alts.some(asksQuestion) ? [everyday(env)] : []),
    ...pre.flatMap((k) => ["/paieska/t/", "/paieska/k/", "/api/v1/titles/"].map((d) => getText(env, `${d}${k}.json`))),
    // (the definitions' files only for a term of at most 5 words: definedIn)
    meta(env).then((m) => Promise.all((alts.length < 2 ? [String(args.query || "")] : alts).map(termWords).filter(Boolean)
      .flatMap((q) => defFiles(m, q)).map((f) => getJSON(env, f))))])
    p.catch(() => {});  // their own callers handle a failure
  if (alts.length < 2) {
    const [base, topic] = await Promise.all([searchOne(env, args), topicFirst(env, args)]);  // the topic's articles meanwhile
    return withTopic(args, base, topic);
  }
  const limit = Math.max(1, Math.min(Number(args.limit) || 10, 30));
  const runs = await Promise.all(alts.map((q) => searchOne(env, { ...args, query: q, limit }, false)));
  const err = runs.find((r) => r.error);
  if (err) return err;
  const seen = new Set(), results = [];
  for (let i = 0; results.length < limit && runs.some((r) => i < r.results.length); i++)
    runs.forEach((r, k) => { const x = r.results[i]; if (x && !seen.has(x.url) && results.length < limit) { seen.add(x.url); results.push({ ...x, found_by: alts[k] }); } });
  const { results: _r, more: _m, hint: _h, defined_in: _d, ...env0 } = runs[0];
  const reg = await register(env);
  const snips = await snippets(env, results.slice(0, 10).map((x) => [reg.byKey(x.act), x.label, x._words || []]));
  results.forEach((x, j) => { Object.assign(x, snips[j] || {}); delete x._words; });
  return { ...env0, results, wordings: alts.map((q, k) => ({ query: q, results: runs[k].results.length, more: runs[k].more, hint: runs[k].hint })),
           defined_in: runs.map((r) => r.defined_in).filter(Boolean).flat().slice(0, 5) };
}

// Everyday words → the article people look for (scope/topics.yaml): first, the ordinary results after them, each once.
// The longest match wins: "bandomasis laikotarpis" and the like, where the law's own words differ.
async function topicFirst(env, args) {
  if (args.act) return [];
  const words = fold(String(args.query || "")).split(/[^a-z0-9]+/).filter(Boolean);
  if (!words.length || words.length > 24) return [];
  try {
    const { topics } = (await getJSON(env, "/api/v1/topics.json", { keep: true }).catch(() => null)) || {};
    let best = null, size = 0;
    for (const t of topics || []) for (const w of t.when)
      // a stem under 3 letters is a whole word ("be draud": "be draudimo"), else "bendrijos" was "be" (2026-12-14)
      if (w.length > size && w.every((st) => words.some((x) => (st.length < 3 ? x === st : x.startsWith(st))))) { best = t; size = w.length; }
    if (!best) return [];
    const refs = best.refs.slice(0, 3);
    const got = await Promise.all(refs.map(([act, n]) => getArticle(env, { act, article: n })));
    const found = got.map((r, j) => [r, refs[j][2]]).filter(([r]) => !r.error);
    const reg = await register(env);
    const snips = await snippets(env, found.map(([r, part]) => [reg.byKey(r.act.key), r.label, words.filter((w) => w.length >= 4), part]));
    return found.map(([r], j) => ({ ...summary(r), suggested: true, ...(snips[j] || {}) }));
  } catch { return []; }  // the ordinary results still come (a failed read fails searchOne itself, as before)
}

// search_law with `read`: the first n results' texts in the same answer (search, then get_articles, in one call): an
// agent that reads the top hits anyway saves a round trip (12-16)
export async function searchAndRead(env, args) {
  env = ownFiles(env);
  const res = await searchLaw(env, args);
  const n = Math.max(0, Math.min(Number(args.read) || 0, 5));
  if (!n || res.error || !(res.results || []).length) return res;
  const texts = await Promise.all(res.results.slice(0, n).map(async (x) => {
    const r = await getArticle(env, { act: x.act, article: x.label }, READ_TEXT, x.part);
    const { unofficial, notice, status_day, data_checked, open_data_newest_publication, ...rest } = r;  // said once, above
    return rest;
  }));
  return { ...res, texts };
}

function withTopic(args, base, first) {
  if (args.act || base.error || !first.length) return base;
  const limit = Math.max(1, Math.min(Number(args.limit) || 10, 30));
  const seen = new Set(first.map((x) => x.url));
  return { ...base, results: first.concat((base.results || []).filter((x) => !seen.has(x.url))).slice(0, limit) };
}

// words of a question that name no act ("pranešimas apie incidentą" is not the VDAI order "Pranešimo apie asmens
// duomenų saugumo pažeidimą … tvarkos aprašas")
const NAME_STOP = new Set(["apie", "pagal", "arba", "taip", "kaip", "prie", "tarp", "kuris", "kuri", "kurie", "kurios", "kurio",
  "kuriu", "kada", "kodel", "kiek", "koks", "kokia", "kokie", "kokios", "kokius", "kokiu", "turi", "gali", "reikia", "privalo"]);
// everyday words that are also an act's short name once folded: "turi" (TurĮ), "kai" (KAĮ), "tai", "ši" (ŠĮ), "ant",
// "pat" ("taip pat": PatĮ), "abi" (ABĮ), "keli", "pati". In a query they name the act only written as one ("TurĮ 7",
// "KAĮ", "ABĮ 2": a capital after the first letter); "uždarosios akcinės bendrovės įstatinis kapitalas turi būti ne
// mažesnis" was searched in the Tourism Law alone (2026-11-25). Found by comparing the acts' folded keys with the
// words of the texts (`bin/check_mcp.mjs` checks one).
const WORD_LIKE = new Set(["turi", "kai", "tai", "si", "sis", "ant", "pat", "abi", "keli", "kelis", "pati", "pats", "pan", "kas",
  "ka", "ar", "yra", "tas", "jie", "per", "nuo", "iki", "del", "kad", "jei", "nes", "bet", "dar", "jau", "gal", "gali", "kur",
  "kam", "kuo", "visi", "ten"]);
const asAbbr = (tok) => /\p{Lu}/u.test(String(tok).slice(1));  // "TurĮ", "KAĮ", "ŠĮ", "ABI"; not "Kai" opening a sentence
// the words of a question that no article holds for its meaning ("ką daryti, kai darbdavis nemoka atlyginimo", "ar galima
// dirbti dviejuose darbuose"): left out of the search when other words remain (2026-11-25: "daryti" made every result
// "all but one word")
const FILLER = new Set(["daryti", "padaryti", "galima", "galiu", "galime", "reikia", "noriu", "norime", "turiu", "turime",
  "kokia", "kokie", "kokios", "koks", "kokiu", "kada", "kaip", "kodel", "kiek", "budu", "reiketi", "privalau", "galeciau"]);

// --- questions in everyday words (D-101) ---------------------------------------------------------------
// "Ar darbdavys gali sumažinti man algą?": no article has all the words, and each word is in thousands. Such a query is
// answered by relevance (BM25: how rare a word is, how often an article says it for its length, its title and its
// act's name too), from weights computed at the build (questions.py), with the law's words for the everyday ones next to it.
// The rule: (1) a query that asks (a question mark, a question word) and has two or more words of its own; (2) one of four
// or more words when fewer than ten articles have them all, or of three when none has (searchOne: a fixed number, not
// `limit`, so that people and programs get one order). The rest ("DK 52", "kasmetinės atostogos", a term) as before.
// (the words that ask wherever they stand; those that do so at the start only: "elektros ar dujų" is "or", "asmuo, kuris" no question)
const ASKS = new Set(["kiek", "kada", "kodel", "koks", "kokia", "kokie", "kokios", "kokio", "kokiu", "kokius", "kokiam", "kokiai", "kokias"]);
const ASKS_FIRST = new Set(["ar", "kaip", "kur", "kas", "ka", "kam", "kuo", "kuris", "kuri", "kurie", "kurios", "kuria", "kuriuo"]);
const QUESTION = 800;  // characters: people tell their situation first and ask at the end, so a question isn't cut at 300
const everyday = (env) => getJSON(env, "/api/v1/everyday.json", { keep: true });
export function asksQuestion(query) {
  const all = fold(String(query || "").slice(0, QUESTION)).match(/[a-z]+/g) || [];
  return (/\?\s*$/.test(query) || all.some((w, i) => ASKS.has(w) || (i < (w === "ar" ? 1 : 2) && ASKS_FIRST.has(w))))
    && all.filter((w) => w.length >= 4 && !FILLER.has(w) && !NAME_STOP.has(w) && !WORD_LIKE.has(w)).length >= 2;
}

export function rootOf(e, w) {  // as questions.root, by the build's own list of endings
  const ends = e._ends ||= new Set(e.endings), longest = e._longest ||= Math.max(...e.endings.map((x) => x.length));
  for (let n = Math.min(longest, w.length - 3); n > 0; n--) if (ends.has(w.slice(-n))) { w = w.slice(0, -n); break; }
  w = w.slice(0, 6);
  return (w.length >= 5 && /[tc]$/.test(w)) || w.endsWith("dz") ? w.slice(0, -1) : w;
}

// what a question is searched by: its own words' roots (weight 1), the law's words for them (half), and those as written
export function questionWords(e, words) {
  const skip = e._skip ||= new Set(e.skip);
  const own = new Map(), law = new Map(), said = [];
  for (const w of words) if (w.length >= 3 && !skip.has(w) && own.size < 32 && !own.has(rootOf(e, w))) own.set(rootOf(e, w), w);
  const all = new Set(words.flatMap((w) => (skip.has(w) ? ["=" + w] : ["=" + w, rootOf(e, w)])));
  for (const [when, words_] of e.words) {
    if (!when.some((p) => p.every((x) => all.has(x)))) continue;
    let more = false;
    for (const w of fold(words_).match(/[a-z]{4,}/g) || []) {
      const x = rootOf(e, w);
      if (!skip.has(w) && !own.has(x) && !law.has(x) && law.size < 16) { law.set(x, w); more = true; }
    }
    if (more) said.push(words_);
  }
  return { own, law, said };
}

// a word's articles and weights in its file (questions.py: a line of JSON, then the bytes), each given to `each`
export function weightsIn(file, word, each) {
  const end = file.indexOf(10), h = file._head ||= JSON.parse(new TextDecoder().decode(file.subarray(0, end)));
  if (!Object.hasOwn(h, word)) return 0;
  const [n, unit, from] = h[word];
  const start = end + 1 + from;
  let at = start, id = 0, w = start;
  for (let k = 0; k < n; w++) if (file[w] < 128) k++;  // the weights follow the last distance
  for (let k = 0; k < n; k++) {
    let b = file[at++], d = b & 127;
    for (let shift = 7; b > 127; shift += 7) { b = file[at++]; d |= (b & 127) << shift; }
    id += d;
    each(id, file[w + k] * unit);
  }
  return n;
}

async function answerQuestion(env, { m, reg, query, words, only, limit, snip }) {
  const e = await everyday(env);
  const { own, law, said } = questionWords(e, words);
  if (!own.size) return null;
  const used = [...own.keys(), ...law.keys()];
  const [files, defined] = await Promise.all([Promise.all(used.map((x) => getJSON(env, `${m.questions.path}${fnv1a(x) % m.questions.files}.bin`, { bytes: true }))),
    definedIn(env, query, only)]);
  const score = new Float32Array(m.items), has = new Uint32Array(m.items), known = [];
  used.forEach((x, k) => {
    if (!files[k]) return;
    const bit = k < own.size ? 1 << k : 0, by = bit ? 1 : 0.5;
    const n = weightsIn(files[k], x, (i, w) => { score[i] += w * by; has[i] |= bit; });
    if (bit && n < m.questions.best) known.push([bit, own.get(x)]);  // (a common word's list is cut: who lacks it isn't known)
  });
  const [from, to] = only ? m.item_ranges[only.key] || [0, -1] : [0, m.items - 1];
  const top = [];  // the best `limit`, best first
  for (let i = from; i <= to; i++) {
    const s = score[i];
    if (!s || (top.length === limit && s <= score[top[limit - 1]])) continue;
    let k = top.length === limit ? limit - 1 : top.length;
    for (; k > 0 && score[top[k - 1]] < s; k--) top[k] = top[k - 1];
    top[k] = i;
  }
  if (!top.length) return null;
  const per = m.items_per_file, blocks = [...new Set(top.map((i) => Math.floor(i / per)))], items = new Map();
  await Promise.all(blocks.map(async (b) => {
    const text = await getText(env, `/api/v1/items/${b}.json`), want = top.filter((i) => Math.floor(i / per) === b).sort((x, y) => x - y);
    if (text) itemsAt(text, Math.min(per, m.items - b * per), want.map((i) => i - b * per)).forEach((it, k) => { if (it) items.set(want[k], it); });
  }));
  const ids = top.filter((i) => items.has(i)), actOf = (i) => m.item_acts[items.get(i)[0]];
  const show = [...own.values(), ...law.values()].filter((w) => w.length >= 4).slice(0, 20);
  const snips = snip ? await snippets(env, ids.slice(0, 10).map((i) => [reg.byKey(actOf(i)), items.get(i)[1], show])) : [];
  return {
    ...envelope(m),
    results: ids.map((i, j) => {
      const it = items.get(i), a = reg.byKey(actOf(i)) || {}, lacks = known.filter(([bit]) => !(has[i] & bit)).map(([, w]) => w);
      const inTitle = new Set((fold(it[2] || "").match(/[a-z]{3,}/g) || []).map((w) => rootOf(e, w)));
      return { act: a.key, cite: a.cite, act_name: a.name, number: it[4], label: it[1], title: it[2], url: it[3], status_label: it[5],
               title_match: [...own.keys()].filter((x) => inTitle.has(x)).length, ...(lacks.length ? { lacks_words: lacks } : {}),
               ...(snip ? snips[j] || {} : { _words: show }) };
    }),
    hint: "Read as a question: ranked by relevance, not every result has all the words (lacks_words)."
      + (/\b(the|what|how|which|when|does|who|where|can|law)\b/i.test(query) ? " The texts are in Lithuanian: ask in Lithuanian, or these results mean little." : "")
      + (said.length ? ` Also searched in the law's words: ${said.slice(0, 8).join("; ")}.` : "")
      + " Check the text; for an exact search use a few of the law's own words, or name the act.",
    defined_in: defined,
  };
}

async function searchOne(env, { query, act, limit }, snip = true, guess = true) {
  const m = await meta(env);
  const reg = await register(env);
  limit = Math.max(1, Math.min(Number(limit) || 10, 30));
  // a long query costs CPU (10 ms a request on the free plan) and means nothing: the first 300 characters
  const asks = Boolean(m.questions) && asksQuestion(query);
  let q = String(query || "").slice(0, asks ? QUESTION : 300).replace(/(\d)([⁰¹²³⁴⁵⁶⁷⁸⁹]+)/g, (x, d, s) => d + "-" + [...s].map((c) => SUP.indexOf(c)).join(""));
  let words = fold(q).replace(/\bstr\.?(?=\s|$)|\bstraipsni\w*|\bp\.(?=\s|$)|\bpunkt\w*|\barticles?\b|\bart\.?(?=\s|$)/g, " ").split(/[\s,;]+/).filter(Boolean)
    .slice(0, asks ? 100 : 12);  // the act-name matching below is quadratic in the words
  // "dk52", "ck6.228": an act's short name run into the number
  words = words.flatMap((w) => { const g = /^([a-z]{2,10})(\d[\d.-]*)$/.exec(w); return g && reg.get(g[1]) ? [g[1], g[2]] : [w]; });
  // an act named in the query ("DK 52", "darbo kodeksas atostogos") or given as `act`
  let only = act ? await findAct(env, act) : null, after = -1;  // after: where the act's name stood among the words
  if (act && !only) return { error: `unknown act "${act}"; see list_acts` };
  // an EU act by its number, in any form: "Reglamento (ES) 2016/679 6 straipsnis", "2019/944 15", "direktyvos 2003/88 7"
  if (!only && (only = euNumbered(reg, words.join(" ")))) words = words.filter((w) => !EU_NUMBER.test(w) && !EU_WORDS.test(w));
  if (!only) {
    const written = new Set(String(q).split(/[\s,;]+/).filter(asAbbr).map(fold));  // the words written as short names
    for (let n = Math.min(words.length, 8); n >= 1 && !only; n--) {
      for (let i = 0; i + n <= words.length && !only; i++) {
        if (n === 1 && WORD_LIKE.has(words[i]) && !written.has(words[i])) continue;
        // (in a question the name stands in any case: "pagal darbo kodeksą", "darbo kodekse")
        const name = words.slice(i, i + n).join(" ");
        const a = findActQuiet(reg, asks ? name.replace(/\b(kodeks|istatym)(?:a|e|ui|u)$/, "$1as") : name);
        if (a) { only = a; after = i; words = words.slice(0, i).concat(words.slice(i + n)); }
      }
    }
  }
  // an act named in plain words ("pridėtinės vertės mokesčio tarifas", "asmens duomenų tvarkymas"): its name carries
  // at least two of the query's words and half of them, and no other act's name as many; the rest is searched in it,
  // and in every act if that finds nothing (a guess, not the user's choice: "viešieji pirkimai skirstomųjų tinklų
  // operatorius" is not ESO's network-access order, whose name has three of the words)
  const { generic } = reg;  // "įstatymas", "taisyklės": in most acts' names, they name none
  // how often other acts cite each act (api.write_refs): the law a question is most likely about, among equals
  const cited = (await getJSON(env, "/api/v1/cited.json", { keep: true }).catch(() => null)) || {};
  let guessed = false;
  // the words of an act's name that name it: of 4+ letters, neither in most acts' names nor a question's
  const own = (a) => fold(a.name || "").split(/[^a-z]+/).filter((x) => x.length >= 4 && !generic.has(stemOf(x)) && !NAME_STOP.has(x));
  if (!only && guess && !asks) {
    const qs = words.filter((w) => /^[a-z]{4,}$/.test(w) && !NAME_STOP.has(w)).map(stemOf).filter((s) => !generic.has(s));
    const hits = new Map();  // act -> the query's stems its name holds (the acts holding none can't be the guess)
    for (const s of qs) for (const i of nameActs(reg, s)) hits.has(i) ? hits.get(i).push(s) : hits.set(i, [s]);
    // names as good in words: the one whose name is nothing but the query's words ("Pridėtinės vertės mokesčio
    // įstatymas", not the rules on "… importo pridėtinės vertės mokesčiu ir akcizais", 2026-11-03), or the act the law
    // relies on when one clearly is (cited by other acts 10+ times and 5 times more than the next)
    const ranked = [...hits].sort((x, y) => x[0] - y[0]).map(([i, h]) => [h, reg.at(i)])
      .sort((x, y) => y[0].length - x[0].length || (cited[y[1].key] || 0) - (cited[x[1].key] || 0));
    const whole = (h, a) => own(a).every((x) => h.some((st) => x.startsWith(st)));
    // a narrow act whose long name happens to hold the words is no guess (the clauses of data processing contracts for
    // "asmens duomenų tvarkymas", the producers' reporting rules for "gaminantis vartotojas"): only a name that is the
    // query, or an act other acts cite
    const wholeName = (h, a) => own(a).filter((x) => !h.some((st) => x.startsWith(st))).length <= 1;
    const phrase = (h, a) => { const nw = fold(a.name || "").split(/[^a-z]+/).filter(Boolean);
      return nw.some((x, i) => h.every((st, k) => (nw[i + k] || "").startsWith(st))); };
    let [best, second] = ranked;
    if (best && second && second[0].length === best[0].length) {
      const c1 = cited[best[1].key] || 0, c2 = cited[second[1].key] || 0;
      // a directive binds the State, not people: between it and the Lithuanian law of the same name, the law ("viešųjų
      // pirkimų būdai": VPĮ, not Directive 2014/24/EU, 2026-12-14)
      const directive = (a) => /^direktyva\b/.test(fold(a.name || ""));
      if ((c1 >= 10 && c1 >= 5 * c2) || (whole(...best) && !whole(...second))) second = null;
      else if (whole(...second) && !whole(...best)) [best, second] = [second, null];
      else if (whole(...best) && whole(...second) && directive(second[1]) !== directive(best[1]))
        [best, second] = [directive(best[1]) ? second : best, null];
      // then a name that is almost only the query's words, side by side as in the query, over a long one that holds
      // them too: "dirbtinio intelekto sistemos" is the AI Act, not the rules on "dirbtinių vandens telkinių … sistemų";
      // "skundas administraciniam teismui" is not the courts administration's ("teismų administracijos") (2026-12-14)
      else if (wholeName(...best) && phrase(...best) && !wholeName(...second)) second = null;
      else if (wholeName(...second) && phrase(...second) && !wholeName(...best)) [best, second] = [second, null];
    }
    // then an act whose whole name is in the query, if there is one: a rule set naming "pridėtinės vertės mokesčio tarifą"
    // among much else must not end the guess at the VAT law (2026-11-04)
    if (best && !wholeName(...best) && (cited[best[1].key] || 0) < 3) {
      best = ranked.find(([h, a]) => h.length >= 2 && whole(h, a)) || null;
      second = null;
    }
    if (best && best[0].length >= 2 && best[0].length * 2 >= qs.length && (!second || second[0].length < best[0].length)) {
      only = best[1];
      guessed = true;
      const used = new Set(best[0]);
      words = words.filter((w) => !(/^[a-z]{4,}$/.test(w) && used.has(stemOf(w))) && !NAME_STOP.has(w));
      if (!words.length) {  // nothing left but the act's name: the act's first articles
        const c = await getActContents(env, { act: only.key, limit });
        if (!c.error) return { ...envelope(m), act: c.act, results: c.items.map((x) => ({ act: only.key, cite: only.cite, act_name: only.name,
          number: x.number, label: x.label, title: x.title, url: x.url, status_label: x.status_label })), hint: `the act's contents: ${c.total} articles` };
      }
    }
  }
  if (only && !words.length) {  // an act named and nothing else: its contents
    const c = await getActContents(env, { act: only.key, limit });
    if (!c.error) return { ...envelope(m), act: c.act, results: c.items.map((x) => ({ act: only.key, cite: only.cite, act_name: only.name,
      number: x.number, label: x.label, title: x.title, url: x.url, status_label: x.status_label })), hint: `the act's contents: ${c.total} articles` };
  }
  const appx = words.findIndex((w) => /^priedel/.test(w));  // an appendix: "TAKSKDR I priedo A priedėlis", "II-A priedėlis", "1 priedėlis"
  if (only && appx > 0) {
    const before = words.slice(0, appx).join(" ");
    const g = /(?:^|\s)([ivxlc]+|\d+)(?:\s+priedo\s+|-)([a-z])$/.exec(before) || /(?:^|\s)(\d+)()$/.exec(before);
    if (g) {
      const r = await getArticle(env, { act: only.key, article: g[2] ? `${g[1].toUpperCase()}-${g[2].toUpperCase()} priedėlis` : `${g[1]} priedėlis` });
      if (!r.error) return { ...envelope(m), results: [summary(r)] };
    }
  }
  const annexAsked = words.some((w) => /^pried/.test(w));  // "MPTMRT 6 priedas", "MID V priedas": that annex
  const num = words.find((w) => /^\d/.test(w)) || (annexAsked ? (words.find((w) => /^[ivxlc]+$/.test(w)) || "").toUpperCase() || undefined : undefined);
  // in a question a number is a reference only next to the act's name or with "straipsnis", "punktas": "ar pagal darbo
  // kodeksą vaikas gali dirbti nuo 16 metų" doesn't ask for DK 16
  const refers = !asks || annexAsked || words[after] === num || /\d\S*\s*(?:str\b|straipsn|p\.|punkt|art)/.test(fold(q));
  if (only && num && refers) {  // a reference: that article
    const r = await getArticle(env, { act: only.key, article: annexAsked ? num + " priedas" : num });
    if (!r.error) return { ...envelope(m), results: [summary(r)] };
  }
  if (asks) {
    const r = await answerQuestion(env, { m, reg, query, words: words.join(" ").match(/[a-z]+/g) || [], only, limit, snip });
    if (r) return r;
  }
  const common = new Set((m.fulltext && m.fulltext.common) || []);
  if (words.some((w) => /^[a-z]{4,}$/.test(w) && !FILLER.has(w))) words = words.filter((w) => !FILLER.has(w));
  const longw = words.filter((w) => /^[a-z]{4,}$/.test(w));
  const terms = longw.filter((w) => !common.has(stemOf(w)));
  // the titles index has its own (shorter) common list: "darbas" is too common for the text index, not for titles
  const tcommon = new Set((m.titles && m.titles.common) || []);
  const tterms = m.titles ? longw.filter((w) => !tcommon.has(stemOf(w))) : [];
  if (!terms.length && !tterms.length) return { ...envelope(m), results: [], hint: "Name an act and an article (\"DK 52\"), or use words of 4+ letters." };
  const lookup = async (path, w) => {
    const stem = stemOf(w);
    const text = (await getText(env, `${path}${stem.slice(0, 2)}.json`)) || "";
    const ids = postingsOf(text, stem, stem.length < m.fulltext.stem);
    // no article has that form: one letter shorter ("šmeižtas" and the law's "šmeižimas" share "šmeiž", not "šmeižt")
    return ids.length || stem.length < 5 ? ids : postingsOf(text, stem.slice(0, -1), true);
  };
  // which of the words each article has, a bit a word: a common word is in tens of thousands of articles, and a Set of
  // them for every word was a third of a search's CPU (2026-12-23)
  const maskOf = (lists) => { const a = new Uint16Array(m.items); lists.forEach((l, k) => { for (const i of l) a[i] |= 1 << k; }); return a; };
  const inAll = (lists, mask) => (lists.length ? lists[0].filter((i) => mask[i] === (1 << lists.length) - 1) : []);
  // the text index: every word somewhere in the article; the titles index: words in its title (ranked first)
  // (both read together, and the definitions meanwhile)
  const defsP = definedIn(env, query, only);
  const titlesP = Promise.all(tterms.map((w) => lookup(m.titles.path, w)));
  titlesP.catch(() => {});
  const inText = await Promise.all(terms.map((w) => lookup(m.fulltext.path, w)));
  // search words written for the situations an article governs (D-068), often not in its text ("dienpinigiai" for
  // GPMĮ 17): counted like the text's words; a result that needed them says which (via_keywords)
  const inKw = terms.length && m.keywords ? await Promise.all(terms.map((w) => lookup(m.keywords.path, w).catch(() => []))) : [];
  const viaKw = (id) => terms.filter((_, k) => inKw[k] && inKw[k].includes(id) && !inText[k].includes(id));
  const has = maskOf(inText);
  const lists = inText.map((l, k) => (inKw[k] && inKw[k].length ? l.concat(inKw[k].filter((i) => !(has[i] & (1 << k)))) : l));
  inKw.forEach((l, k) => { for (const i of l) has[i] |= 1 << k; });
  const ALL = (1 << terms.length) - 1;
  const lacksN = (i) => bits(ALL & ~has[i]);  // how many of the words it lacks
  let titleIds = [], titleAll = [];
  if (tterms.length) {
    const tl = await titlesP;
    titleIds = titleAll = inAll(tl, maskOf(tl));
    if (terms.length) titleIds = titleIds.filter((i) => has[i] === ALL);
  }
  let ids = terms.length ? inAll(lists, has) : titleIds;
  const range = only && m.item_ranges && m.item_ranges[only.key];
  const inRange = (i) => !range || (i >= range[0] && i <= range[1]);
  // no article has every word (a question in many words: "viešieji pirkimai skirstomųjų tinklų operatorius"): those
  // with all but one, each saying which it lacks, rather than nothing (which word matters can't be told from how common
  // it is: "pirkimai" is in thousands of articles). Not for a guessed act: every act is tried first.
  // Fewer than 3 with every word (one article of a fee methodology happens to have all five, far apart): those first,
  // then the ones with all but one, rather than the one alone.
  const full = ids.filter(inRange);
  if (!guessed && m.questions && (terms.length >= 4 ? full.length < 10 : terms.length === 3 && !full.length)) {
    const r = await answerQuestion(env, { m, reg, query, words: words.join(" ").match(/[a-z]+/g) || [], only, limit, snip });
    if (r) return r;
  }
  const wider = !guessed && ((terms.length >= 3 && full.length < limit) || (terms.length === 2 && !full.length));
  if (wider) {
    // inside one named act, also those lacking up to half the words (after the closer ones): a situation described in
    // four words often shares only two with the article that governs it (2026-12-14 situation benchmark: the gold was
    // missing from the first 30 in every miss)
    const maxMiss = (range && terms.length >= 3) || terms.length >= 4 ? Math.floor(terms.length / 2) : 1;
    const lacking = new Uint8Array(m.items);
    ids = full.slice();
    for (const l of lists) for (const i of l) {
      if (lacking[i] || has[i] === ALL || !inRange(i) || lacksN(i) > maxMiss) continue;
      lacking[i] = 1;
      ids.push(i);
    }
    titleIds = titleIds.filter(inRange).concat(titleAll.filter((i) => lacking[i]));
  }
  const missN = (i) => (wider ? lacksN(i) : 0);
  const size = new Map(terms.map((w, k) => [w, lists[k].length]));  // lacking a common word ranks first
  // candidates: title matches first, then the rest of the text matches, item blocks of the act if one is named
  const wanted = new Uint8Array(m.items);
  const ordered = titleIds.concat(ids).filter((i) => inRange(i) && !wanted[i] && (wanted[i] = 1));  // (each once; only that act's items)
  // load the items' blocks (500 each); at most 8 blocks, the act's if one is named
  // at most 8 item blocks: those holding the most matches (a title match counts 5), where the words cluster
  // an act whose own name has the query's words ("valstybinė pensija" → Valstybinių pensijų įstatymas) ranks its
  // articles higher, and its blocks are read first
  const qstems = longw.map(stemOf);
  const nstems = qstems.filter((s) => !generic.has(s));  // "pagal įstatymą" must not favour every law's articles
  // (a long name that merely holds a word says nothing: "… pailgintas atostogas, sąrašo ir šių atostogų trukmės aprašas" is
  // not the act about "atostoginiai"; at least a third of the name's own words must be the query's)
  const nameScore = (a) => {
    const nw = own(a);
    const hit = nstems.filter((s) => nw.some((x) => x.startsWith(s))).length;
    return hit && nw.filter((x) => nstems.some((s) => x.startsWith(s))).length * 3 >= nw.length ? hit : 0;
  };
  const nameOf = new Map(), scoreAt = [];  // by the act's key; by the first item of its range (only acts holding a word of the query's)
  for (const j of new Set(nstems.flatMap((s) => nameActs(reg, s)))) {
    const a = reg.at(j), r = (m.item_ranges || {})[a.key], n = r ? nameScore(a) : 0;
    if (n) { nameOf.set(a.key, n); scoreAt.push([r[0], r[1], n]); }
  }
  const actScore = new Uint8Array(m.items);
  for (const [from, to, n] of scoreAt) actScore.fill(n, from, to + 1);
  // the blocks holding an article with every word first (a widened search must not push them out), then by weight
  const weight = new Map(), inTitle = new Set(titleIds), fullBlocks = new Set(), perMiss = [];
  for (const i of ordered) {
    const k = Math.floor(i / m.items_per_file);
    // an article with every word outweighs many lacking some: their blocks must be read first (2026-12-14)
    const mn = missN(i);
    if (!mn) fullBlocks.add(k);
    weight.set(k, (weight.get(k) || 0) + ((inTitle.has(i) ? 5 : 1) + 3 * actScore[i]) * (mn === 0 ? 20 : mn === 1 ? 4 : 1));
  }
  const files = [...weight.entries()].sort((x, y) => fullBlocks.has(y[0]) - fullBlocks.has(x[0]) || y[1] - x[1]).slice(0, 8).map(([k]) => k);
  // an article lacking fewer words always comes first (the sort below): once `limit` articles lack at most n, those
  // lacking more can't be among the results, and aren't parsed
  const chosen = files.map((k) => { const l = []; for (let i = k * m.items_per_file; i < (k + 1) * m.items_per_file; i++) if (wanted[i]) l.push(i); return l; });
  let found = 0, most = 0;
  for (const l of chosen) for (const i of l) { found++; perMiss[missN(i)] = (perMiss[missN(i)] || 0) + 1; }
  if (!only || range) for (let n = perMiss[0] || 0; n < limit && most < terms.length; n += perMiss[most] || 0) most++;
  else most = terms.length;
  const blocks = await Promise.all(files.map((k) => getText(env, `/api/v1/items/${k}.json`)));
  const items = [], idOf = new Map();
  files.forEach((k, j) => {
    const at = chosen[j].filter((i) => missN(i) <= most), first = k * m.items_per_file;
    if (!blocks[j]) { found -= chosen[j].length; return; }
    itemsAt(blocks[j], Math.min(m.items_per_file, m.items - first), at.map((i) => i - first)).forEach((it, n) => {
      if (it && (!only || m.item_acts[it[0]] === only.key)) { items.push(it); idOf.set(it, at[n]); } else found--;
    });
  });
  const lackWord = (i) => terms.find((_, k) => !(has[i] & (1 << k)));
  const lacks = (it) => (wider && missN(idOf.get(it)) ? lackWord(idOf.get(it)) : undefined);
  const isAnnex = (it) => it[1].startsWith("priedas-");
  // a rule set's points have no headings: their "title" is the point's first words, so the words there say less than
  // in an article's heading ("šilumos kaina": ŠŪĮ 32 "Šilumos kainodara" before a contract clause opening with them;
  // benchmark 73 -> 75 of 80 top-1, 2026-11-09); an annex's first line neither
  const heading = (it) => (reg.byKey(m.item_acts[it[0]])?.unit !== "punktas" && !isAnnex(it) ? 1 : 0);  // a long annex has many words: after articles as good in title words
  // how closely the title's words match beyond the stem: "bendrijų" shares "bendrij" with "bendrija", "bendrieji" (RfG's
  // "Bendrieji reikalavimai") only "bendri"
  const lcp = (a, b) => { let n = 0; while (n < a.length && a[n] === b[n]) n++; return n; };
  // (the words that go at least one letter past the stem: an ending is no closer than another, "kasmetinių" as near as
  // "kasmetinės", so DK 126 isn't behind a special law's "Kasmetinės atostogos"; "bendrijų" still before "bendrieji")
  const closeness = (tw) => longw.filter((w) => tw.some((x) => x.startsWith(stemOf(w)) && lcp(w, x) >= Math.min(w.length, stemOf(w).length + 1))).length;
  let scored = items.map((it) => {
    const tw = fold(it[2] || "").split(/[^a-z]+/);
    // then, among equals, the act's name (the share of the query's words in it) and how much the law relies on it
    // (citations, logarithmic): DK before the extra-leave rules, the State Pensions Law before the judges' pension rules
    const ak = m.item_acts[it[0]];
    return [qstems.filter((s) => tw.some((x) => x.startsWith(s))).length,
            3 * (nameOf.get(ak) || 0) / Math.max(1, nstems.length) + Math.log10(1 + (cited[ak] || 0)), it, closeness(tw),
            longw.filter((w) => tw.includes(w)).length];  // the very word: DK 130 "Atostoginiai" before 125 "Atostogų rūšys"
  }).sort((x, y) => missN(idOf.get(x[2])) - missN(idOf.get(y[2])) || y[0] - x[0] || (y[0] > 0 && heading(y[2]) - heading(x[2])) || isAnnex(x[2]) - isAnnex(y[2]) || y[3] - x[3] || (size.get(lacks(y[2])) || 0) - (size.get(lacks(x[2])) || 0) || y[1] - x[1] || y[4] - x[4]
                    || (reg.byKey(m.item_acts[y[2][0]])?.n || 0) - (reg.byKey(m.item_acts[x[2][0]])?.n || 0))
    .map(([s, , it, c]) => [s, it, c]).slice(0, limit);  // last: the general act (more articles) before a special one
  if (!scored.length && guessed) return searchOne(env, { query, act, limit }, snip, false);
  const snipWords = terms.length ? terms : longw;  // a word an article lacks finds no part there: harmless
  let snips = snip ? await snippets(env, scored.slice(0, 10).map(([, it]) => [reg.byKey(m.item_acts[it[0]]), it[1], snipWords])) : [];
  // the words together: in the title, or all in one part of the text (the snippets' parts, read anyway). Among the first
  // ten, equal in title words, those first; when none has them, the words lie apart: "ankstyvasis įspėjimas" finds ANK
  // articles with "ankstyvas" in one part and "įspėjimą" (a penalty) in another, the law's term is "ankstyvasis perspėjimas"
  const together = (j) => scored[j][0] >= qstems.length || (snips[j] && /^(\d+)\/\1$/.test(snips[j].words_in_part || ""));
  // (with all-but-one results after them: among those with every word only)
  const hasAll = (j) => !lacks(scored[j][1]);
  let apart = false;
  if (snips.length && snips.some(Boolean) && terms.length >= 2 && (!wider || full.length)) {
    const order = snips.map((_, j) => j).sort((a, b) => hasAll(b) - hasAll(a) || scored[b][0] - scored[a][0]
                                                       || (scored[b][0] > 0 && heading(scored[b][1]) - heading(scored[a][1])) || scored[b][2] - scored[a][2]
                                                       || together(b) - together(a) || a - b);
    apart = !order.some((j) => hasAll(j) && together(j));
    scored = order.map((j) => scored[j]).concat(scored.slice(order.length));
    snips = order.map((j) => snips[j]);
  }
  const res = {
    ...envelope(m),
    results: scored.map(([s, it], j) => {
      const a = reg.byKey(m.item_acts[it[0]]) || {};
      return { act: a.key, cite: a.cite, act_name: a.name, number: it[4], label: it[1], title: it[2], url: it[3],
               status_label: it[5], title_match: s, ...(wider ? { lacks_word: lacks(it) } : {}),
               ...(missN(idOf.get(it)) > 1 ? { lacks_words: terms.filter((_, k) => !(has[idOf.get(it)] & (1 << k))) } : {}),
               ...(viaKw(idOf.get(it)).length ? { via_keywords: viaKw(idOf.get(it)) } : {}),
               ...(snip ? snips[j] || {} : { _words: snipWords }) };
    }),
    more: ordered.length > found ? `${ordered.length} articles contain ${wider ? "all the words or most of them" : "all the words"}; name an act to narrow` : undefined,
    hint: wider && full.length ? `Only ${full.length} article${full.length > 1 ? "s have" : " has"} all the words (first)${apart ? ", and they lie apart there (the law may use another term)" : ""}; then those lacking one word (lacks_word), then two or more (lacks_words). Try other wordings ("a | b").`
      : wider && scored.length ? "No article has all the words: these lack one (lacks_word), then more (lacks_words). Try other wordings (\"a | b\")."
      : wider ? "No article has all the words or all but one: search with fewer words, the law's own terms (\"skaitiklių patikra | matavimo priemonių patikra\"), not the whole question."
      : apart ? "The words lie apart in these articles (no title or part has them all): the law may use another term. Try other wordings (\"a | b\")."
      : undefined,
    defined_in: await defsP,  // the query is a defined term: where it is defined (feedback S8)
  };
  // a guessed act with fewer articles than asked for: the rest from all acts, after its own ("nekilnojamojo turto
  // mokesčio deklaracija": NTMĮ 12 and 2, then the tax authority's KIT711/KIT715 filling rules; 2026-12-16)
  if (guessed && res.results.length < limit) {
    const wide = await searchOne(env, { query, act, limit }, snip, false);
    const have = new Set(res.results.map((x) => x.url));
    res.results = res.results.concat((wide.results || []).filter((x) => !have.has(x.url))).slice(0, limit);
  }
  return res;
}

// --- several articles at once and references both ways (D-036): fewer round trips for an agent's research ------------
// "EEĮ 2 str. 15 d.", "KET 3.2", "CK 6.228¹", "darbo kodeksas 52 str. 2 dalis" -> { act, article, part }
export async function parseRef(env, ref) {
  if (ref && typeof ref === "object") return { act: ref.act, article: ref.article ?? ref.n, part: ref.part, date: ref.date };
  const words = String(ref || "").trim().split(/\s+/).slice(0, 16);
  for (let i = words.length - 1; i >= 1; i--) {  // the longest start that names an act ("Statybos techninio reglamento STR 1.07.03:2017")
    const annex = /^pried/i.test(words[i + 1] || "");  // "MPTMRT 6 priedas", "Direktyvos 2014/32/ES V priedas"
    if (!/^\d/.test(words[i]) && !(annex && /^[IVXLC]+[a-z]?(?:-[A-Z])?$/.test(words[i]))) continue;
    const a = await findAct(env, words.slice(0, i).join(" "));
    if (!a) continue;
    // the rest, so that an appendix keeps its letter: "I priedo A priedėlis", "II-A priedėlis" (2021/2139)
    if (annex) return { act: a.key, article: /^priedo$/i.test(words[i + 1]) ? words.slice(i).join(" ") : words[i] + " priedas" };
    const rest = words.slice(i).join(" ");
    const part = rest.match(/^\S+\s*(?:str\.?|straipsn\w*|p\.?|punkt\w*)?\s*(\d+(?:-\d+)?)\s*(?:d\.|dal\w*)/i);
    return { act: a.key, article: words[i], part: part ? part[1] : undefined };
  }
  return { error: `"${ref}": name an act and an article, e.g. "DK 52", "EEĮ 2 str. 15 d.", "KET 3.2"` };
}

export async function getArticles(env, { refs, date }) {
  env = ownFiles(env);
  const m = await meta(env);
  const list = (Array.isArray(refs) ? refs : String(refs || "").split(/[;\n]+/)).filter((x) => x && String(x).trim()).slice(0, 20);
  if (!list.length) return { error: "missing parameter `refs`: up to 20 references, e.g. [\"DK 52\", \"EEĮ 2 str. 15 d.\", \"KET 3.2\"]" };
  const one = async (ref) => {
    const r = await parseRef(env, ref);
    if (r.error) return { ref, error: r.error };
    const x = await getArticle(env, { act: r.act, article: r.article, part: r.part, date: r.date ?? date });
    const { unofficial, notice, status_day, data_checked, open_data_newest_publication, ...rest } = x;  // said once, above
    return { ref, ...rest };
  };
  return { ...envelope(m), articles: await Promise.all(list.map(one)),
           more: (Array.isArray(refs) ? refs.length : list.length) > 20 ? "at most 20 references a call: the rest were not read" : undefined };
}

export async function related(env, { act, article, n, part, limit }) {
  article = article ?? n;
  const m = await meta(env);
  if (!act) return { error: "missing parameter `act` (key, abbreviation, TAR code or name; see list_acts)" };
  const a = await findAct(env, act);
  if (!a) return { error: `unknown act "${act}"; see list_acts` };
  const label = article === undefined || article === null || article === "" ? "" : articleLabel(article);
  if (label === null) return { error: `"${article}" is not an article or point number` };
  limit = Math.max(1, Math.min(Number(limit) || 50, 200));
  const all = (await getJSON(env, `/api/v1/refs/${a.key}.json`)) || {};
  let mine = all[label] || { cites: [], cited_by: [] };
  if (!all[label] && label.includes(".") && a.unit === "punktas") mine = all[label.split(".")[0]] || mine;  // a sub-point: its point
  if (part) {
    const p = String(part).replace(/^#/, "");
    const at = (anc) => anc && [p, "d" + p, "p" + p].some((w) => anc === w || anc.startsWith(w + "-") || anc.startsWith(w + "."));
    mine = { cites: mine.cites.filter((x) => at(x.from_part)), cited_by: mine.cited_by.filter((x) => at(x.to_part)) };
  }
  const decisions = mine.cited_by.filter((x) => x.kind === "decision").sort((x, y) => (y.adopted || "").localeCompare(x.adopted || ""));
  // acts adopted under this article: their preamble names it as their legal basis ("Vadovaudamasi … 17 straipsnio 1 dalies
  // 5 punktu"): the implementing rules an expert reads next (2026-12-14)
  const basis = mine.cited_by.filter((x) => x.basis);
  const byActs = mine.cited_by.filter((x) => x.kind !== "decision" && !x.basis);
  const other = byActs.filter((x) => x.act !== a.key), same = byActs.filter((x) => x.act === a.key);
  const cut = (xs) => xs.slice(0, limit);
  // what to read next for reasoning (D-075): the references whose clause says what they are for (citerole, from the words
  // around each link: "išskyrus …" exception, "… nustatyta tvarka" procedure, "terminas" deadline …), the closest to a
  // rule's limits first; `dir` says who cites whom
  const ORDER = ["exception", "applies", "sanction", "procedure", "deadline", "requirements", "definition", "cases", "basis"];
  const tagged = [...mine.cites.map((x) => ({ x, dir: "this cites it" })), ...byActs.map((x) => ({ x, dir: "cites this" }))]
    .filter(({ x }) => ORDER.includes(x.role))
    .sort((p, q) => ORDER.indexOf(p.x.role) - ORDER.indexOf(q.x.role));
  const check_next = tagged.slice(0, Math.min(limit, 15)).map(({ x, dir }) => ({
    role: x.role, dir, cite: x.cite, label: x.label || undefined, title: x.title || undefined, status: x.status, url: x.url,
    // fresh hand check 12-17 (50 each): deadline 100%, procedure/definition/cases 90%, requirements/sanction 78%,
    // exception 72%, applies 68%, basis 66%
    confidence: ["sanction", "applies", "basis", "exception", "requirements"].includes(x.role) ? "low" : undefined }));
  const roleCounts = {};
  for (const { x } of tagged) roleCounts[x.role] = (roleCounts[x.role] || 0) + 1;
  const obs = ((await getJSON(env, "/api/v1/observations.json", { keep: true })) || {})[a.key];
  const eu = label ? {} : euFacts(await getJSON(env, new URL(a.url).pathname + "articles.json"));  // the act as a whole
  return {
    ...envelope(m), act: { key: a.key, cite: a.cite, name: a.name }, article: label || undefined, part: part || undefined,
    observations: obs && obs.length ? obs : undefined, ...eu,
    check_next: check_next.length ? check_next : undefined, roles: Object.keys(roleCounts).length ? roleCounts : undefined,
    implementing_acts: cut(basis), cites: cut(mine.cites), cited_by_other_acts: cut(other), cited_by_same_act: cut(same),
    cited_by_regulator_decisions: cut(decisions),
    counts: { implementing_acts: basis.length, cites: mine.cites.length, cited_by_other_acts: other.length, cited_by_same_act: same.length,
              cited_by_regulator_decisions: decisions.length },
    note: "From the references the texts make with the act's name (\"Lietuvos Respublikos … įstatymo 9 straipsnio\", \"šio kodekso 52 " +
          "straipsnio\", \"Taisyklių 66 punkto\"): what is listed is cited; a reference worded otherwise (\"Įstatymo\" alone, an act not on " +
          "this site) is not listed. Use search_law for those. implementing_acts: acts adopted under this article (their " +
          "preamble names it as legal basis), the rules that say how it is applied. check_next/role: what a reference is for, read " +
          "by rule from the words around it (exception: \"išskyrus …\"; applies: \"taikomos … nuostatos\"; procedure: \"… nustatyta " +
          "tvarka\"; deadline; requirements; definition; cases; basis: \"pagal\", \"vadovaujantis\"; sanction, applies and " +
          "basis are often wrong: confidence low). Machine-read, weaker roles marked with low confidence; the texts decide. observations: what our written rules found about the act " +
          "(R2: the legal basis it names is repealed), facts with evidence, not legal conclusions.",
  };
}

// Which of the stems (at most 12, as they are folded) start a word of the text: a bit a stem. The same as folding the text and
// looking for each, in one pass and without copying it: an annex can be a million characters (2026-12-23).
const LETTER = new Uint8Array(0x180);  // char code -> its folded letter's code; 0: not a letter; 1: lowercased otherwise
for (let c = 0; c < 0x180; c++) { const f = fold(String.fromCharCode(c)); LETTER[c] = f.length > 1 ? 1 : /[a-z0-9]/.test(f) ? f.charCodeAt(0) : 0; }
export function stemsIn(stems) {  // -> the reader of a text (prepared once: an annex has thousands of parts)
  const byFirst = new Array(128).fill(null);
  stems.forEach((s, k) => { (byFirst[s.charCodeAt(0)] ||= []).push(k); });
  return (text) => {
    let found = 0, before = 0;
    for (let i = 0; i < text.length; i++) {
      const code = text.charCodeAt(i), c = code < 0x180 ? LETTER[code] : 0;
      if (c === 1 || code === 0x212a) {  // "İ", the Kelvin sign: the long way
        const f = fold(text);
        return stems.reduce((n, s, k) => (wordAt(f, s) >= 0 ? n | (1 << k) : n), 0);
      }
      if (before < 97 && byFirst[c] !== null) for (const k of byFirst[c]) if (!(found & (1 << k))) {
        const s = stems[k];
        let n = 1;
        while (n < s.length && LETTER[text.charCodeAt(i + n)] === s.charCodeAt(n)) n++;
        if (n === s.length) found |= 1 << k;
      }
      before = c;
    }
    return found;
  };
}

// where a word of the folded text starts with the stem, or -1
function wordAt(text, stem) {
  for (let at = text.indexOf(stem); at >= 0; at = text.indexOf(stem, at + 1)) {
    const before = at ? text.charCodeAt(at - 1) : 0;
    if (before < 97 || before > 122) return at;
  }
  return -1;
}

// For search (D-036): where in the article the words are, so an agent can pick what to read: the first part holding
// all of them (else the most), its anchor and the words around the first one. The first 10 results; never fails a search.
async function snippets(env, hits) {
  try {
    env = ownFiles(env);  // a text file holds several articles: read once
    return await Promise.all(hits.map(async ([a, label, words, anchor]) => {
      const stems = [...new Set((words || []).map(stemOf))];
      if (!a || !a.chunks || (!stems.length && !anchor)) return null;
      const art = await readArticle(env, a, label);
      if (!art) return null;
      // a topic names the part that answers it (GPMĮ 17 1 d. 5 p. for per diems: the word itself is not in it)
      const named = anchor && (art.text || []).find((b) => b.anchor === anchor);
      if (named) return { part: anchor, snippet: named.text.slice(0, 300).trim() + (named.text.length > 300 ? "…" : "") };
      if (!stems.length) return null;
      // the part with the most of the words; between equals, the one with the word rarest in the article ("kontaktiniai
      // duomenys": the part with "kontaktiniai", not the first of many with "duomenys")
      const read = stemsIn(stems), has = (art.text || []).map((b) => read(b.text));
      const freq = stems.map((_, i) => has.reduce((n, h) => n + ((h >> i) & 1), 0));
      let best = null, bestN = 0, bestR = 0;
      has.forEach((h, k) => {
        if (!h) return;
        const n = bits(h), r = Math.max(...freq.map((f, i) => (h & (1 << i) ? 1 / f : 0)));
        if (n > bestN || (n === bestN && n && r > bestR)) { best = art.text[k]; bestN = n; bestR = r; }
      });
      if (!best) return null;
      const f = fold(best.text);
      const at = Math.min(...stems.map((s) => { const i = wordAt(f, s); return i < 0 ? Infinity : Math.max(0, i - 1); }));
      const from = Math.max(0, at - 80), to = Math.min(best.text.length, at + 220);
      return { part: best.anchor || undefined, words_in_part: `${bestN}/${stems.length}`,
               snippet: (from ? "…" : "") + best.text.slice(from, to).trim() + (to < best.text.length ? "…" : "") };
    }));
  } catch { return []; }
}

// For search: the query's exact definitions (at most 5), or undefined; never fails the search
async function definedIn(env, query, only) {
  try {
    const q = String(query || "").slice(0, 120);
    if (!termWords(q)) return undefined;
    const r = await findDefinition(env, { term: q, act: only ? only.key : undefined, limit: 5 });
    return r.results && r.results.length ? r.results.map((x) => ({ term: x.term, cite: x.cite, number: x.number, url: x.url })) : undefined;
  } catch { return undefined; }
}

// the words that say what kind of act it is name none: once 3,000 acts were in, "įstatymas" was in 18% of the names and
// counted as a word of the query's, so the VAT law lost to a rule on the 0% VAT rate (2026-12-14)
const KIND_STEMS = ["istaty", "kodeks", "taisyk", "apras", "tvark", "nuosta", "reglam", "direkt", "metodi", "lietuv", "respub", "statut"];
// The register: the acts by their names. What it holds, by a folded text (each the first act in the list that has it):
//   "x" any short or other name ("dk", "gdpr")   "!x" a short name   "~x" a short name without its "Į" ("pvm" for PVMĮ)
//   "=x" the whole name, or as texts cite it ("energetikos istatymo")   "/x" the TAR code   "#x" an EU act's number
// place(x): the act's place in the list, or Infinity; get(x): the act; at(place); byKey(key); startingWith(x): the first
// whose name starts so; holding(stem): for each word of the names that starts with it, the places of the acts whose names
// hold the word; generic: KIND_STEMS and the stems found in more than a quarter of the names.
let made = { from: null, reg: null };  // per isolate
async function register(env) {
  const table = await getJSON(env, "/api/v1/acts.txt", { keep: true, text: true }).catch(() => null);
  const from = table || await acts(env);
  if (made.from !== from) made = { from, reg: table ? tableRegister(table) : madeRegister(from) };
  return made.reg;
}

// The register as the build prepares it (api.acts_table), read in place, a line at a time: parsing acts.json and making
// the maps of madeRegister took a new isolate 60 ms, more than the whole CPU limit of a request (2026-12-23).
// Five parts, an empty line between: the generic stems; "<x>\t<place>" and "<word>\t<place>,<place>…", both sorted; where
// each act's row starts (8 digits each); the rows (as in acts.json). All ASCII, which V8 reads many times faster: another
// letter of <x> is %<hex>%.
const ascii = (s) => s.replace(/[^ -~]|%/g, (c) => `%${c.charCodeAt(0).toString(16).padStart(4, "0")}%`);
export function tableRegister(table) {
  const [head, names, words, starts, rows] = table.split("\n\n");
  const from = (list, x) => {  // where the first line not before `x` starts in a sorted list
    let lo = 0, hi = list.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1, at = mid ? list.lastIndexOf("\n", mid - 1) + 1 : 0, end = list.indexOf("\n", at) + 1 || list.length;
      if (list.slice(at, end) < x) lo = end; else hi = at;
    }
    return lo;
  };
  const lines = (list, x) => {  // the lines that start with `x`: what follows the tab
    const out = [];
    for (let at = from(list, x); at < list.length && list.startsWith(x, at);) {
      const end = list.indexOf("\n", at) < 0 ? list.length : list.indexOf("\n", at);
      out.push(list.slice(list.indexOf("\t", at) + 1, end));
      at = end + 1;
    }
    return out;
  };
  const seen = new Map();
  const at = (i) => {
    if (!seen.has(i)) {
      const start = i * 8 < starts.length ? +starts.slice(i * 8, i * 8 + 8) : -1, end = rows.indexOf("\n", start);
      seen.set(i, start < 0 ? undefined : JSON.parse(rows.slice(start, end < 0 ? rows.length : end)));
    }
    return seen.get(i);
  };
  const place = (x) => { const [i] = lines(names, ascii(x) + "\t"); return i === undefined ? Infinity : +i; };
  const keys = new Map();
  const byKey = (key) => { if (!keys.has(key)) keys.set(key, at(place("@" + key))); return keys.get(key); };
  return {
    at, place, byKey, get: (x) => at(place(x)),
    generic: new Set([...KIND_STEMS, ...head.split(" ")]),
    holding: (stem) => lines(words, stem).map((l) => l.split(",").map(Number)),
    startingWith: (x) => at(Math.min(...lines(names, "=" + ascii(x)).map(Number).filter((i) => fold(at(i).name).startsWith(x)))),
  };
}

// The same made here, for a site built before acts.txt
export function madeRegister(all) {
  const names = all.map((a) => fold(a.name || "")), byWord = new Map(), n = new Map(), places = new Map();
  const put = (x, i) => { if (!places.has(x)) places.set(x, i); };
  all.forEach((a, i) => {
    put("@" + a.key, i);
    for (const x of [a.key, a.abbr, a.abbreviation, a.cite]) if (x) { put(fold(x), i); put("!" + fold(x), i); }
    if (a.abbreviation && /į$/i.test(a.abbreviation) && a.abbreviation.length >= 4) put("~" + fold(a.abbreviation).slice(0, -1), i);  // "PVM" for PVMĮ, "GPM" for GPMĮ
    put("=" + names[i], i);
    for (const x of a.names || []) put(fold(x), i);  // "gdpr", "ai act" (scope/names.yaml)
    // how texts cite it: "Energetikos įstatymo 15 straipsnis", "Lietuvos Respublikos energetikos įstatymo"
    if (a.genitive) { const g = fold(a.genitive); put("=" + g, i); put("=" + g.replace(/^lietuvos respublikos /, ""), i); }
    const tar = (a.url || "").split(/\/(?:ta|es)\//)[1]?.split("/")[0];
    if (tar) put("/" + fold(tar), i);
    // its number: "2016/679", "1907/2006", "92/43" from the CELEX in its URL, year and number in either order
    const c = /\/es\/3(\d{4})[A-Z](\d{4})\//.exec(a.url || "");
    if (c) for (const y of +c[1] < 2000 ? [+c[1], +c[1] % 100] : [+c[1]]) { put(`#${y}/${+c[2]}`, i); put(`#${+c[2]}/${y}`, i); }
    const stems = new Set();
    for (const w of new Set(names[i].split(/[^a-z]+/))) if (w.length >= 4) {
      stems.add(stemOf(w));
      if (byWord.has(w)) byWord.get(w).push(i); else byWord.set(w, [i]);
    }
    for (const st of stems) n.set(st, (n.get(st) || 0) + 1);
  });
  const place = (x) => places.get(x) ?? Infinity, at = (i) => all[i];
  return {
    at, place, size: places.size, get: (x) => at(place(x)), byKey: (key) => at(place("@" + key)),
    generic: new Set([...KIND_STEMS, ...[...n].filter(([, c]) => c * 4 > all.length).map(([st]) => st)]),
    holding: (stem) => [...byWord].filter(([w]) => w.startsWith(stem)).map((x) => x[1]),
    startingWith: (x) => at(names.findIndex((name) => name.startsWith(x))),
  };
}
// the places of the acts, each once, whose name has a word that starts with the stem
const nameActs = (reg, stem) => [...new Set(reg.holding(stem).flat())];

// "2016/679", "(ES) 2016/679", "2003/88/EB": the EU act with that number
const EU_NUMBER = /^\(?(\d{1,4}\/\d{1,4})(?:\/[a-z]+)?\)?[.,;]?$/;
function euNumbered(reg, phrase) {
  for (const w of String(phrase).split(/\s+/)) {
    const m = EU_NUMBER.exec(w);
    const a = m && reg.get("#" + m[1]);
    if (a) return a;
  }
  return null;
}
// the words around such a number that name no more than it does: "Reglamento (ES) Nr. 2016/679"
const EU_WORDS = /^\(?(?:reglament\w*|direktyv\w*|sprendim\w*|es|eb|eeb|nr\.?|igyvendinimo|deleguot\w*|komisijos|tarybos|europos|parlamento|ir|regulation|directive|eu|ec)\)?$/;

function findActQuiet(reg, phrase) {
  const f = phrase.trim();
  if (!f || /^\d/.test(f)) return null;
  return reg.get(f) || reg.get("~" + f) || reg.get("=" + f) || null;
}

function summary(r) {
  return { act: r.act.key, cite: r.act.cite, act_name: r.act.name, number: r.number, label: r.label, title: r.title,
           url: r.url, status_label: r.status && r.status.label };
}

// `query`: acts whose name, abbreviation or other name holds these words. All acts run to half a megabyte, too much for
// an agent's context in one call: MCP asks for a page (limit), the REST API for everything unless it says otherwise.
export async function listActs(env, { query, limit, offset } = {}) {
  const m = await meta(env);
  const words = fold(String(query || "")).split(/[^a-z0-9/]+/).filter(Boolean);
  const all = (await acts(env)).filter((a) => { const h = fold([a.cite, a.abbr, a.name, ...(a.names || [])].join(" ")); return words.every((w) => h.includes(w)); });
  const off = Math.max(0, Number(offset) || 0), lim = limit === undefined ? all.length : Math.max(1, Math.min(Number(limit) || 50, 200));
  const brief = limit !== undefined;  // a page for an agent: what it needs to name an act; the rest from get_act_contents
  return { ...envelope(m), total: all.length, offset: off,
    more: off + lim < all.length ? `${all.length} acts${words.length ? " match" : ""}; next page: offset ${off + lim}, or narrow with \`query\`` : undefined,
    acts: all.slice(off, off + lim).map((a) => (brief ? { key: a.key, cite: a.cite, name: a.name, unit: a.unit, articles: a.n, url: a.url }
      : { key: a.key, cite: a.cite, name: a.name, unit: a.unit, articles: a.n, url: a.url, official_url: a.official_url, counts: a.counts })) };
}

// EU directives (src/ltlaw/transposition.py): by when one had to be transposed and what Lithuania reported to the Commission;
// for a Lithuanian act, the directives of its annex. In the act's articles.json, additive; nothing for the other acts.
const EU_NOTE = "From EUR-Lex. deadlines: the directive's transposition deadlines (all of them when it has several; which provisions each covers is in the " +
  "directive); Lithuania has been a member since 2004-05-01, an earlier deadline was not one for it. reported: the acts Lithuania reported to the " +
  "Commission as transposing it (in_force_from: when it entered into force; other_dates: some of its provisions). An empty list says only that " +
  "this source has none on the day it was checked, not that the directive has not been transposed.";
const euFacts = (idx) => (idx && (idx.transposition || idx.eu_directives)
  ? { transposition: idx.transposition, eu_directives: idx.eu_directives, eu_note: EU_NOTE } : {});

export async function getActContents(env, { act, offset, limit }) {
  const a = await findAct(env, act);
  if (!a) return { error: `unknown act "${act}"; see list_acts` };
  const idx = await getJSON(env, new URL(a.url).pathname + "articles.json");
  const off = Math.max(0, Number(offset) || 0), lim = Math.max(1, Math.min(Number(limit) || 100, 300));
  const arts = (idx && idx.articles) || [];
  const obs = ((await getJSON(env, "/api/v1/observations.json", { keep: true })) || {})[a.key];
  return { ...envelope(await meta(env)), act: { key: a.key, cite: a.cite, name: a.name, url: a.url, official_url: a.official_url },
           observations: obs && obs.length ? obs : undefined,
           ...(off ? {} : euFacts(idx)),
           total: arts.length, offset: off, next_offset: off + lim < arts.length ? off + lim : undefined,
           // `label` (what get_article takes) only where it differs from the number, `label_valid_until` only when set: a
           // 300-article act's list was a third repeats (12-16)
           items: arts.slice(off, off + lim).map((x) => ({ number: x.pretty, label: x.label !== x.pretty ? x.label : undefined, title: x.title,
                                                            place: x.path, status_label: x.status_label,
                                                            label_valid_until: x.label_valid_until || undefined, url: x.url })),
           annexes: ((idx && idx.annexes) || []).map((x) => ({ number: x.pretty, label: x.label, title: x.title, status_label: x.status_label, url: x.url })) };
}

export async function upcomingChanges(env, { days, act }) {
  const m = await meta(env);
  const u = (await getJSON(env, "/api/v1/upcoming.json", { keep: true })).label_changes_next_30_days || [];
  const until = new Date(Date.parse(m.status_day) + (Math.min(Number(days) || 30, 30)) * 86400000).toISOString().slice(0, 10);
  const a = act ? await findAct(env, act) : null;
  return { ...envelope(m), until,
           changes: u.filter((x) => x.on <= until && (!a || x.act === a.abbr)).slice(0, 200) };
}

// --- Seimas votes (D-054, proof of concept: the branch seimas-votes, not released) ---------------------------------
// From the Chancellery's open data (datasets/gov/lrsk/balsavimai), built by src/ltlaw/seimas.py into /api/v1/seimas/.
// Shown as it is: who voted how, on what, with the lrs.lt record; nothing scored or ranked.
const SEIMAS = "/api/v1/seimas";
const CHOICE_LT = { 1: "už", 2: "prieš", 3: "susilaikė" };
const CHOICE_EN = { 1: "for", 2: "against", 3: "abstain" };
const NO_IND = { consensus: "decided by consensus (\"Pritarta bendru sutarimu\"): no individual votes exist",
                 secret: "a secret ballot: no individual votes exist",
                 "not published yet": "the individual votes are not in the open data yet (they come a few days after the totals)",
                 "none in the data": "the open data have no individual votes for it" };

// the term asked for; without one, the term of the day asked about (`from`, else `to`), else the current one
async function seimasTerm(env, term, day) {
  const m = await getJSON(env, `${SEIMAS}/meta.json`, { keep: true });
  if (!m || !m.terms || !m.terms.length) return { error: "Seimas votes are not available on this server" };
  const loaded = () => m.terms.map((x) => `term ${x.term} (votes ${x.first.slice(0, 10)} – ${x.last.slice(0, 10)})`).join(", ");
  let t;
  if (term) t = m.terms.find((x) => String(x.term) === String(term));
  else if (day) {
    // the term whose votes span the day, or the next one (a day between two terms: the new Seimas)
    t = m.terms.find((x) => day <= x.last.slice(0, 10)) || m.terms[m.terms.length - 1];
    if (day < m.terms[0].first.slice(0, 10)) return { error: `${day} is before the loaded votes: ${loaded()}` };
  } else t = m.terms[m.terms.length - 1];
  if (!t) return { error: `term ${term} is not loaded: ${loaded()}` };
  const ix = await getJSON(env, `${SEIMAS}/${t.term}/index.json`, { keep: true });
  return { meta: m, term: t, ix };
}

// a date range past the term's votes: one term a call, the rest said
function spanNote(s, from, to) {
  const later = to && s.meta.terms.find((x) => x.term > s.term.term && to >= x.first.slice(0, 10));
  const earlier = from && s.meta.terms.find((x) => x.term < s.term.term && from <= x.last.slice(0, 10));
  return later || earlier ? `only term ${s.term.term}'s votes: the dates reach into term ${(later || earlier).term} (ask again with \`term\`)` : undefined;
}

function seimasEnvelope(s) {
  return { unofficial: true, source: s.meta.source, term: s.term.term, votes_from: s.term.first, votes_to: s.term.last,
           individual_votes_until: s.term.individual_until, data_lacks: s.meta.lacks };
}

function voteOut(s, v, all) {
  const it = s.ix.items[v.it] || {};
  const a = it.act ? all.find((x) => x.key === it.act) : null;
  return { id: v.id, at: v.at, sitting: v.s, item: it.t || null, draft: it.draft, amends_law_no: it.law,
           act: a ? { key: a.key, name: a.name, url: a.url } : undefined,
           question: v.q || null, alternative: v.qa, type: v.ty, for: v.f ?? null, against: v.a ?? null, abstain: v.ab ?? null,
           verdict: v.v || null, record: v.r ? s.ix.record + v.r : null,
           individual: typeof v.ind === "number" ? "get_vote lists every MP's choice" : NO_IND[v.ind] || v.ind,
           // two alternatives: one votes "for the first" or "for the second" (Seimo statutas 118 str. 1 d.); the data put them
           // in the for and against columns
           reading: v.v === "nepritarta" && (v.f || 0) > (v.a || 0) + (v.ab || 0) ? "not passed although most votes cast were " +
             "for: a decision needs the votes of a majority of the MPs present (registered), who are not in the data " +
             "(Konstitucijos 69 str., Seimo statuto 113 str.); constitutional laws more" :
             v.ty === "Alternatyvus balsavimas" && v.qa ? `an alternative vote (Seimo statuto 118 str. 1 d.): "for" counts ` +
             `those who chose "${v.q}", "against" those who chose "${v.qa}"` :
             // "P": not explained by the source; in terms 9-10 "for" was at most half the votes cast in 2,261 of 2,566
             // (not adopted, it seems) but more in 305: only the arithmetic is said
             v.v === "P" && v.f != null ? `the result "P" is not explained by the source; "for" was ${v.f} of ` +
             `${v.f + (v.a || 0) + (v.ab || 0)} votes cast (${2 * v.f > v.f + (v.a || 0) + (v.ab || 0) ? "more" : "not more"} than half)` : undefined,
           note: v.bare ? `The open data have no agenda item or record link for this vote${v.bare === 3 ? "" : " and no totals"}` +
             (v.bare === 2 ? "; the totals are counted from the individual votes" : "") +
             ": the sitting's transcript on lrs.lt for that day says what was voted on." : undefined };
}

// the votes of the term in the dates that no query but dates can find (no agenda item in the open data): said, so that
// "not found" isn't read as "not voted on" (the partnership bill's first vote, 2021-05-25, is one)
function unfindable(s, f, from, to) {
  if (f.how === "all") return undefined;
  const n = s.ix.votes.filter((v) => v.bare && inDates(v, from, to)).length;
  return n ? `${n} votes of term ${s.term.term}${from || to ? " in these dates" : ""} have no agenda item in the open data: ` +
    "no words, draft or act find them; list them by date (query \"\" with from/to)" : undefined;
}

// A query: a draft number ("XVP-1885"), a law number ("XIV-1381"), an act on the site ("DK", "darbo kodeksas"),
// or words that must all be in the agenda item or the question (stems, as search_law)
async function voteFilter(env, s, query) {
  // "72¹" is "72-1" in the agenda items, as in search_law
  const q = String(query || "").trim().slice(0, 200).replace(/(\d)([⁰¹²³⁴⁵⁶⁷⁸⁹]+)/g, (x, d, sup) => d + "-" + [...sup].map((c) => SUP.indexOf(c)).join(""));
  if (!q) return { test: () => true, how: "all" };
  const dr = /\b([IVXL]*P-\d+)(\([^)]*\))?/i.exec(q);
  if (dr) {
    const want = dr[1].toUpperCase() + (dr[2] || "");
    const ok = new Set(s.ix.items.map((x, i) => [x, i]).filter(([x]) => x.draft && (dr[2] ? x.draft === want : x.draft.split("(")[0] === want)).map(([, i]) => i));
    return { test: (v) => ok.has(v.it), how: `draft ${want}` };
  }
  const ln = /\b([IVXL]+-\d+)\b/i.exec(q);
  if (ln) {
    const ok = new Set(s.ix.items.map((x, i) => [x, i]).filter(([x]) => x.law === ln[1].toUpperCase()).map(([, i]) => i));
    return { test: (v) => ok.has(v.it), how: `law No. ${ln[1].toUpperCase()}` };
  }
  const a = (await findAct(env, q)) || findActQuiet(await register(env), fold(q));  // "PVM": PVMĮ
  if (a) {
    const ok = new Set(s.ix.items.map((x, i) => [x, i]).filter(([x]) => x.act === a.key).map(([, i]) => i));
    if (ok.size) return { test: (v) => ok.has(v.it), how: `act ${a.cite || a.key} (by its number or name in the agenda item)` };
  }
  // an act and article numbers ("DK 138", "darbo kodekso 138 straipsnis", "PVMĮ 19"): the act's votes whose agenda item
  // names every number ("Darbo kodekso 127 ir 138 straipsnių pakeitimo …"; 12-1 for 12¹)
  const toks = fold(q).split(/[^a-z0-9-]+/).filter(Boolean);
  const nums = toks.filter((w) => /^\d+(-\d+)?$/.test(w));
  if (nums.length) {
    const rest = toks.filter((w) => !nums.includes(w) && !/^(str|straipsn\w*|p|punkt\w*|dal\w*|d)$/.test(w));
    const reg = await register(env);
    let act = rest.length ? (await findAct(env, rest.join(" "))) || findActQuiet(reg, rest.join(" ")) : null;
    for (let n = rest.length; n >= 1 && !act; n--)
      for (let i = 0; i + n <= rest.length && !act; i++) act = findActQuiet(reg, rest.slice(i, i + n).join(" "));
    if (act) {
      const has = (t) => nums.every((n) => new RegExp(`(^|[^0-9-])${n}($|[^0-9-])`).test(t));
      const ok = new Set(s.ix.items.map((x, i) => [x, i]).filter(([x]) => x.act === act.key && has(x.t || "")).map(([, i]) => i));
      return { test: (v) => ok.has(v.it), how: `act ${act.cite || act.key}, agenda items naming ${nums.join(", ")} (the articles a draft changes; the votes on one article inside a draft are not told apart)` };
    }
  }
  // stems a little longer than search_law's: "nepasitikėjimas" must not find "nepasiturintiems" (both "nepasi")
  // (a number is matched whole: "2026", not "202…")
  const stems = [...new Set(fold(q).split(/[^a-z0-9]+/).filter((w) => w.length >= 4 || /^\d+$/.test(w))
    .map((w) => /^\d+$/.test(w) ? w + " " : w.slice(0, Math.max(4, w.length - (w.length >= 8 ? 3 : 2)))))].slice(0, 12);
  const short = [...new Set(fold(q).split(/[^a-z0-9]+/).filter((w) => w && w.length < 4 && !/^\d+$/.test(w)))];
  const ign = short.length ? ` (ignored, under 4 letters: ${short.join(", ")})` : "";
  if (!stems.length) return { error: "Name a draft (\"XVP-1885\"), a law number (\"XIV-1381\"), an act (\"DK\") or words of 4+ letters" };
  const hay = s.ix.items.map((x) => " " + fold(x.t || "").replace(/[^a-z0-9]+/g, " "));
  const missing = (v) => { const h = hay[v.it] + " " + fold(v.q || "").replace(/[^a-z0-9]+/g, " ") + " ";
                           return stems.filter((st) => !h.includes(" " + st)); };
  if (stems.length < 3 || s.ix.votes.some((v) => !missing(v).length))
    return { test: (v) => !missing(v).length, how: `words: ${stems.map((x) => x.trim()).join(", ")}${ign}` };
  // no vote has every word ("pridėtinės vertės mokesčio tarifas": no agenda item says "tarifas"): those lacking one, the
  // word named, rather than nothing
  const lacks = new Map(stems.map((st) => [st, 0]));
  for (const v of s.ix.votes) { const m = missing(v); if (m.length === 1) lacks.set(m[0], lacks.get(m[0]) + 1); }
  const drop = [...lacks].filter(([, n]) => n).sort((x, y) => y[1] - x[1])[0];
  if (!drop) return { test: () => false, how: `words: ${stems.map((x) => x.trim()).join(", ")}` };
  return { test: (v) => { const m = missing(v); return m.length === 1 && m[0] === drop[0]; },
           how: `words: ${stems.filter((st) => st !== drop[0]).map((x) => x.trim()).join(", ")} (no vote's agenda item or question has all; "${drop[0].trim()}…" left out)${ign}` };
}

function badDates(from, to) {
  for (const [k, d] of [["from", from], ["to", to]])
    if (d && !(/^\d{4}-\d{2}-\d{2}$/.test(String(d)) && !isNaN(Date.parse(String(d))) && new Date(String(d)).toISOString().slice(0, 10) === String(d)))
      return { error: `${k}: a day as YYYY-MM-DD, e.g. 2026-06-30` };
  if (from && to && String(from) > String(to)) return { error: "from is after to" };
  return null;
}

function inDates(v, from, to) {
  return (!from || v.at >= String(from)) && (!to || v.at.slice(0, 10) <= String(to));
}

export async function searchVotes(env, { query, term, from, to, limit } = {}) {
  const bd = badDates(from, to);
  if (bd) return bd;
  const s = await seimasTerm(env, term, from || to);
  if (s.error) return s;
  const f = await voteFilter(env, s, query);
  if (f.error) return f;
  limit = Math.max(1, Math.min(Number(limit) || 20, 100));
  const all = await acts(env);
  const hits = s.ix.votes.filter((v) => f.test(v) && inDates(v, from, to)).reverse();
  return { ...seimasEnvelope(s), term_note: spanNote(s, from, to), matched_by: f.how, total: hits.length, not_findable: unfindable(s, f, from, to), results: hits.slice(0, limit).map((v) => voteOut(s, v, all)),
           hint: hits.length > limit ? `newest first; ${hits.length - limit} more (narrow with from/to or more words)` : undefined };
}

export async function getVote(env, { id, term } = {}) {
  if (id === undefined || id === null || id === "") return { error: "missing parameter `id`: a vote id from search_votes or mp_votes, e.g. \"-60610\"" };
  let s = await seimasTerm(env, term);
  if (s.error) return s;
  let v = s.ix.votes.find((x) => x.id === String(id));
  if (!v && !term) {  // an id from an earlier term (ids are the Chancellery's, one series)
    for (const t of s.meta.terms.slice(0, -1).reverse()) {
      const o = await seimasTerm(env, t.term);
      const w = !o.error && o.ix.votes.find((x) => x.id === String(id));
      if (w) { s = o; v = w; break; }
    }
  }
  if (!v) return { error: `no vote ${id} in ${term ? `term ${s.term.term}` : "the loaded terms"} (ids come from search_votes)` };
  const out = { ...seimasEnvelope(s), vote: voteOut(s, v, await acts(env)) };
  if (typeof v.ind !== "number") return out;
  const [block, mps] = await Promise.all([getJSON(env, `${SEIMAS}/${s.term.term}/v/${v.ind}.json`), getJSON(env, `${SEIMAS}/${s.term.term}/mps.json`, { keep: true })]);
  const c = (block || {})[v.id];
  if (!c) return { ...out, error: "the individual votes could not be read" };
  const names = (l) => l.map((i) => mps[i].name).sort();
  return { ...out, for: names(c.for), against: names(c.against), abstain: names(c.abstain),
           not_listed: "MPs not listed did not vote (absent, present without voting, or not an MP that day: the data don't tell)" };
}

export async function mpVotes(env, { mp, query, term, choice, from, to, limit } = {}) {
  const bd = badDates(from, to);
  if (bd) return bd;
  let s = await seimasTerm(env, term, from || to);
  if (s.error) return s;
  mp = String(mp ?? "").slice(0, 80);  // a name, not a text
  const words = fold(mp).split(/[^a-z]+/).filter((w) => w.length >= 2).slice(0, 5);
  if (!words.length) return { error: "missing parameter `mp`: an MP's name or surname, e.g. \"Kubilius\"" };
  const match = (list) => list.filter((x) => { const n = fold(x.name).split(/[^a-z]+/); return words.every((w) => n.some((p) => p.startsWith(w))); });
  let mps = await getJSON(env, `${SEIMAS}/${s.term.term}/mps.json`, { keep: true });
  let found = match(mps), elsewhere;
  if (!found.length && !term && !from && !to) {  // not in the current term: the newest earlier term they voted in, said so
    for (const t of s.meta.terms.slice(0, -1).reverse()) {
      const l = await getJSON(env, `${SEIMAS}/${t.term}/mps.json`, { keep: true });
      if (l && match(l).length) { elsewhere = s.term.term; s = await seimasTerm(env, t.term); mps = l; found = match(l); break; }
    }
  }
  if (!found.length) return { error: `no MP "${mp}" voted in ${term || from || to ? `term ${s.term.term}` : "the loaded terms"}`, ...seimasEnvelope(s) };
  if (found.length > 1) return { error: `"${mp}" matches ${found.length} MPs: give the full name`, candidates: found.map((x) => x.name) };
  const who = found[0];
  // the same person in the other loaded terms (an MP's id is the term's own; `person`, the asmens_id, is not)
  const also = [];
  for (const t of s.meta.terms) if (t.term !== s.term.term) {
    const l = await getJSON(env, `${SEIMAS}/${t.term}/mps.json`, { keep: true });
    if (l && l.some((x) => (who.person ? x.person === who.person : x.name === who.name))) also.push(t.term);
  }
  const f = await voteFilter(env, s, query);
  if (f.error) return f;
  const want = choice ? Object.entries(CHOICE_EN).find(([, n]) => n === String(choice).toLowerCase())?.[0] ||
    Object.entries(CHOICE_LT).find(([, n]) => fold(n) === fold(String(choice)))?.[0] : null;
  if (choice && !want) return { error: "choice: for, against or abstain" };
  limit = Math.max(1, Math.min(Number(limit) || 30, 200));
  const rows = (await getJSON(env, `${SEIMAS}/${s.term.term}/mp/${who.i}.json`)) || [];
  const all = await acts(env);
  const hits = rows.filter(([pos, r]) => (!want || String(r) === want) && f.test(s.ix.votes[pos]) && inDates(s.ix.votes[pos], from, to)).reverse();
  // the matching votes with no individual record: say how many, so "not listed" isn't read as "didn't vote"
  // (within the MP's own time in this term: before their first vote or after their last they were no MP)
  const without = s.ix.votes.filter((v) => typeof v.ind !== "number" && f.test(v) && inDates(v, from, to) &&
                                           (!who.first || (v.at >= who.first && v.at <= who.last))).length;
  const counts = { for: 0, against: 0, abstain: 0 };
  for (const [, r] of hits) counts[CHOICE_EN[r]]++;
  return { ...seimasEnvelope(s), mp: who.name, voted_from: who.first, voted_to: who.last, also_in_terms: also.length ? also : undefined,
           term_note: elsewhere ? `not an MP in term ${elsewhere}: term ${s.term.term}'s votes (pass \`term\` for another)` : spanNote(s, from, to),
           matched_by: f.how, total: hits.length, counts,
           matching_votes_without_individual_record: without, not_findable: unfindable(s, f, from, to),
           results: hits.slice(0, limit).map(([pos, r]) => ({ choice: CHOICE_EN[r], choice_lt: CHOICE_LT[r], ...voteOut(s, s.ix.votes[pos], all) })),
           note: "Only the MP's recorded votes are listed: a vote of the same item without the MP means absent or not voting." };
}

// GET /api: what an agent can call (feedback P1: the API was only described inside llms.txt)
const API_INDEX = {
  name: "Atviri teisės aktai API", unofficial: true, docs: "https://atviri-teises-aktai.lt/llms.txt",
  mcp: { url: "/mcp", transport: "Streamable HTTP, JSON-RPC 2.0, no key",
         tools: ["search_law", "get_article", "get_articles", "related", "find_definition", "list_acts", "get_act_contents", "upcoming_changes",
                 "what_changed", "check_still_valid", "search_votes", "get_vote", "mp_votes"] },
  start: "Have a question? One request: /api/search?q=<the question in Lithuanian, as people ask it>&read=3&limit=5 returns the best articles with their texts and labels.",
  rest: {
    "/api/search": "q (required: a whole question, a reference \"DK 52\", or words; in Lithuanian), act, limit (≤30), read (0-5: the first results' texts in the same answer, each up to 12,000 characters)",
    "/api/article": "act (key, abbreviation, TAR code or name), article (or n), part (optional: \"107\" or \"d107\"), date (optional YYYY-MM-DD), find (optional: only the paragraphs and table rows with these words), offset (a long text comes in pieces)",
    "/api/definition": "term (required), act (optional): where a term is defined, in every act",
    "/api/articles": "ref (repeatable, up to 20: \"DK 52\", \"EEĮ 2 str. 15 d.\") or refs (separated by ;), date (optional)",
    "/api/related": "act (required), article, part, limit: what the article cites and what cites it (acts, regulator decisions)",
    "/api/acts": "q (words of a name or common name), limit, offset; without them every act",
    "/api/contents": "act, offset, limit",
    "/api/upcoming": "days, act",
    "/api/what-changed": "act (required), from (required, YYYY-MM-DD, 2020-01-01 or later), to (optional, default today), article (optional: one article, with the words changed), limit (≤300), offset: the articles whose text differs between the two dates, from the official consolidations",
    "/api/still-valid": "act, article (or n), date (YYYY-MM-DD, before today), part (optional): is the text in force on that date the same as today's; if not, when it changed",
  },
  errors: "{ error } with HTTP 404 (no such act or article) or 400 (a bad request)",
  skill: "/skills/lithuanian-law-research/SKILL.md",
  static: { acts: "/api/v1/acts.json", meta: "/api/v1/meta.json", definitions: "/api/v1/definitions.json", regulator_decisions: "/api/v1/vert.json",
            act: "/ta/<tar_kodas>/data.json", act_index: "/ta/<tar_kodas>/articles.json" },
  notice: "Unofficial text. Official publication only in the Register of Legal Acts (e-tar.lt).",
};

const TOOLS = [
  { name: "search_law", run: searchAndRead,
    description: "Find articles of Lithuanian codes, laws and Government-approved rules (unofficial mirror of e-tar.lt). " +
      "Use a whole question in Lithuanian (\"Kas gresia už vairavimą neturint teisių?\": ranked by relevance), a reference (\"DK 52\", " +
      "\"CK 6.228¹\", \"KET 52\", \"GDPR 17\", \"2019/944 15\", \"Energetikos įstatymo 15 straipsnis\") or a few of the law's words " +
      "(\"kasmetinės atostogos\"). With `read`: 3 the first results' texts come in the same answer. Returns articles with their URL, whether their text applies " +
      "today, and for the first 10 the part where the words are (`part`, `snippet`); `suggested`: chosen for these everyday words, not from the text. " +
      "Annexes are searched too (label \"priedas-6\"): lists, forms and tables that the articles refer to.",
    inputSchema: { type: "object", properties: {
      query: { type: "string", description: "In Lithuanian: a question as people ask it, a reference, or words. Two or three words must " +
        "all occur (or all but one: `lacks_word`); a question, or a longer phrase that few articles hold whole, is ranked by relevance: " +
        "rare words weigh more, the law's words for everyday ones are searched too, `lacks_words` says what a result lacks. Up to 3 " +
        "alternative wordings separated by \"|\" are searched together: \"telefono numeris | ryšio duomenys\"" },
      act: { type: "string", description: "Optional: limit to one act (key, abbreviation or name, e.g. \"DK\")" },
      limit: { type: "integer", minimum: 1, maximum: 30, default: 10, description: "How many results, 1 to 30 (default 10)" },
      read: { type: "integer", minimum: 0, maximum: 5, default: 0, description: "Recommended for a question, 3: also return the " +
        "texts of the first 1-5 results (`texts`, each as get_article gives it, up to 12,000 characters; `next_offset` says where a longer one goes on), " +
        "instead of a second call to read them" } },
      required: ["query"] } },
  { name: "get_article", run: getArticle,
    description: "The text of one article (or point) as published by the Seimas Chancellery, unchanged, with its status today " +
      "(Galioja šiandien / Įsigalios D / Gali būti pasenęs / Neaišku, ar galioja / Neteko galios), until when that label is " +
      "certain, amending acts, the future wording if adopted, defined terms used (each with its definition as the act words it), a citation line and the official e-tar.lt link.",
    inputSchema: { type: "object", properties: {
      act: { type: "string", description: "Act key, abbreviation, TAR code or name: \"DK\", \"CK\", \"KET\", \"2016-23709\", \"darbo kodeksas\"" },
      article: { type: "string", description: "Article or point number: \"52\", \"21¹\" or \"21-1\", \"6.228-1\", \"3.2\" (also accepted as `n`); an annex: \"6 priedas\", \"V priedas\" (whether an annex is in force today is not checked: its status says so)" },
      part: { type: "string", description: "Optional: one part of the article, by number or anchor (\"107\" or \"d107\"; a rule's sub-point \"8.12\" or \"p8.12\"): only that part's text (and its future wording) instead of the whole article" },
      date: { type: "string", description: "Optional YYYY-MM-DD: the text in force on that date (the Chancellery's official consolidation " +
        "for it, since 2020, where the open data hold one); without it, today's text" },
      find: { type: "string", description: "Optional: only the paragraphs and table rows holding these words, e.g. a substance's name or CAS number in a long annex (\"formaldehidas\", \"50-00-0\")" },
      offset: { type: "number", description: "Optional: a very long text comes in pieces of about 60,000 characters; the answer's next_offset says where the next begins" } },
      required: ["act", "article"] } },
  { name: "find_definition", run: findDefinition,
    description: "Where a term is legally defined, in every act on the site: the term, its alias (\"toliau – …\"), the definition " +
      "text, the act and article/part with a link, and the article's status today. Inflection-tolerant (\"vartotojo objektas\" = " +
      "\"vartotojo objektą\"). The same word often means different things in different acts (\"vartotojas\" in EĮ, EEĮ, GDĮ, VTAĮ): " +
      "all are returned; acts using the same wording are listed under one result (same_wording_in). Narrower terms ending " +
      "in it (\"elektros energijos vartotojas\") come as names and links: call again with one for its text.",
    inputSchema: { type: "object", properties: {
      term: { type: "string", description: "A word or phrase: \"vartotojo objektas\", \"bešeimininkis daiktas\"" },
      act: { type: "string", description: "Optional: the meaning in this act (key, abbreviation, TAR code or name). If the act " +
        "does not define the term itself but says its terms are understood as defined in other acts (\"sąvokos suprantamos " +
        "taip, kaip jos apibrėžtos … įstatyme\"), those acts' definitions are returned, with the sentence in by_reference" },
      limit: { type: "integer", default: 20, maximum: 50, description: "How many definitions, at most 50 (default 20)" } },
      required: ["term"] } },
  { name: "get_articles", run: getArticles,
    description: "Several articles (or points, or parts) in one call, up to 20: each as get_article returns it. Use it to read " +
      "everything a search or `related` found, instead of one call per article.",
    inputSchema: { type: "object", properties: {
      refs: { type: "array", maxItems: 20, items: { anyOf: [{ type: "string" }, { type: "object", properties: {
        act: { type: "string" }, article: { type: "string" }, part: { type: "string" } }, required: ["act", "article"] }] },
        description: "References: \"DK 52\", \"EEĮ 2 str. 15 d.\" (one part), \"KET 3.2\", \"CK 6.228¹\", or {act, article, part}" },
      date: { type: "string", description: "Optional YYYY-MM-DD for all of them (as get_article's `date`)" } },
      required: ["refs"] } },
  { name: "related", run: related,
    description: "What to check next for an article (check_next: its exceptions, the provisions applied with it, procedures, " +
      "deadlines, requirements, definitions, each with its role and direction) and its references both ways (or a point's, " +
      "a part's, a whole act's): the acts adopted under it (implementing_acts: " +
      "their preamble names it as legal basis), the articles it cites, and the articles of other acts, of the same act and the " +
      "energy regulator's (VERT) decisions that cite it. E.g. which rules and decisions apply an article of a law. Each item has " +
      "its status and URL; read them with get_articles. Without `article`, also the EU directives: transposition deadlines, acts reported to the Commission.",
    inputSchema: { type: "object", properties: {
      act: { type: "string", description: "Act key, abbreviation, TAR code or name" },
      article: { type: "string", description: "Article or point number; omit for references to the act as a whole" },
      part: { type: "string", description: "Optional: one part (\"2\" or \"d2\"; a sub-point \"p8.12\")" },
      limit: { type: "integer", default: 50, maximum: 200, description: "Per list" } },
      required: ["act"] } },
  { name: "list_acts", run: (env, a) => listActs(env, { limit: 50, ...a }),
    description: "The acts on the site, 50 at a time: key, citation form, name, number of articles. Over 3,000 acts: give `query` (words of the name or a common name: \"energetikos\", \"GDPR\"). You rarely need this: search_law and get_article take an act's name, abbreviation, common name or EU number directly.",
    inputSchema: { type: "object", properties: {
      query: { type: "string", description: "Words of the act's name, abbreviation or common name" },
      limit: { type: "number", description: "Acts per page, at most 200 (default 50)" },
      offset: { type: "number", description: "Skip this many (from `more`)" } } } },
  { name: "get_act_contents", run: getActContents,
    description: "The articles of one act in order (number, title, chapter, status), paged, and its annexes (read one with get_article: \"6 priedas\"). " +
      "For an EU directive also its transposition deadlines and the acts Lithuania reported as transposing it; for a Lithuanian act, the same for the directives it implements.",
    inputSchema: { type: "object", properties: {
      act: { type: "string", description: "Act key, abbreviation, TAR code or name: \"DK\", \"CK\", \"2016-23709\", \"darbo kodeksas\"" },
      offset: { type: "integer", default: 0, description: "Skip this many entries of the contents (from the answer's next_offset)" },
      limit: { type: "integer", default: 100, maximum: 300, description: "Entries per page, at most 300 (default 100)" } },
      required: ["act"] } },
  { name: "search_votes", run: searchVotes,
    description: "Seimas votes (the Lithuanian parliament): find votes by a draft number ('XVP-1885'), the number of the law a " +
      "draft amends ('XIV-1381'), an act on this site ('DK', 'darbo kodeksas') or Lithuanian words of the agenda item. Newest " +
      "first: when, what was voted on, for/against/abstain, the result, the lrs.lt record. Says what the data lack (factions, " +
      "consensus decisions and secret ballots have no individual votes).",
    inputSchema: { type: "object", properties: {
      query: { type: "string", description: "A draft number, a law number, an act (with article numbers: 'DK 138'), or words (all must occur); empty: the newest votes" },
      term: { type: "integer", description: "Seimas term (kadencija) id (10: 2024–2028, 9: 2020–2024); default the term of `from`/`to`, else the current one" },
      from: { type: "string", description: "Optional: from this day (YYYY-MM-DD)" },
      to: { type: "string", description: "Optional: to this day (YYYY-MM-DD)" },
      limit: { type: "integer", default: 20, maximum: 100 } }, required: ["query"] } },
  { name: "get_vote", run: getVote,
    description: "One Seimas vote (an id from search_votes or mp_votes): what was voted on, the totals and every MP's choice " +
      "(for, against, abstain), or why there are no individual votes.",
    inputSchema: { type: "object", properties: { id: { type: "string" }, term: { type: "integer" } }, required: ["id"] } },
  { name: "mp_votes", run: mpVotes,
    description: "How one MP voted: their recorded votes, optionally only on votes matching a query (draft, law number, act or " +
      "words, as search_votes) and one choice; newest first, with counts.",
    inputSchema: { type: "object", properties: {
      mp: { type: "string", description: "The MP's name or surname ('Kubilius', 'Andrius Kubilius')" },
      query: { type: "string", description: "Optional: only votes matching this (as search_votes)" },
      choice: { type: "string", description: "Optional: for, against or abstain" },
      term: { type: "integer" }, from: { type: "string" }, to: { type: "string" },
      limit: { type: "integer", default: 30, maximum: 200 } }, required: ["mp"] } },
  { name: "what_changed", run: whatChanged,
    description: "Which articles (or points) of an act have a different text on one date than on another, since 2020, from the " +
      "Seimas Chancellery's official consolidations: each with its period on both dates, the day it changed (or the days it " +
      "changed between, where the open data hold no consolidation), whether it was added or removed, and links to its text on " +
      "each date and today. With `article`: that one article, with the words changed. Dates the open data hold no consolidation " +
      "for are said so, never guessed.",
    inputSchema: { type: "object", properties: {
      act: { type: "string", description: "Act key, abbreviation, TAR code or name: \"DK\", \"PVMĮ\", \"KET\"" },
      from: { type: "string", description: "The earlier date, YYYY-MM-DD (2020-01-01 or later)" },
      to: { type: "string", description: "Optional: the later date, YYYY-MM-DD, at most today (default today)" },
      article: { type: "string", description: "Optional: one article or point (\"58\", \"6.228¹\"): its periods and the words changed" },
      limit: { type: "integer", default: 100, maximum: 300, description: "Articles per page, at most 300 (default 100)" },
      offset: { type: "integer", default: 0, description: "Skip this many (from the answer's next_offset)" } },
      required: ["act", "from"] } },
  { name: "check_still_valid", run: checkStillValid,
    description: "Is the text of an article (or one part) that applied on a past date the same as today's? Answers \"same\", " +
      "\"changed\" (with when it changed) or \"not_in_history\" (the open data hold no official consolidation for that date: " +
      "said so, never guessed), with the period of that text, today's status label and links to both texts. E.g. whether the " +
      "rule a contract or decision relied on still reads the same.",
    inputSchema: { type: "object", properties: {
      act: { type: "string", description: "Act key, abbreviation, TAR code or name" },
      article: { type: "string", description: "Article or point number: \"58\", \"21¹\", \"52.1\" (also accepted as `n`)" },
      date: { type: "string", description: "The past date, YYYY-MM-DD (2020-01-01 or later, before today)" },
      part: { type: "string", description: "Optional: only this part (\"2\" or \"d2\"; a rule's sub-point \"8.12\")" } },
      required: ["act", "article", "date"] } },
  { name: "upcoming_changes", run: upcomingChanges,
    description: "Articles whose text or status changes in the next days (adopted amendments with a date). `change` says what happens: new_text (the new wording is on the article's page and in get_article's future), amended (an adopted act changes it, its new text isn't in the open data yet), may_change, part_takes_effect, takes_effect, added (an adopted act adds this article; its text is not on the site yet, the url is the act's page), same_text (a new consolidation, this provision's words stay the same), repealed, act_ends (the whole act ends).",
    inputSchema: { type: "object", properties: {
      days: { type: "integer", default: 30, maximum: 30, description: "How many days ahead from the labels' day, at most 30 (default 30)" },
      act: { type: "string", description: "Optional: only this act (key, abbreviation, TAR code or name)" } } } },
];

// --- MCP (JSON-RPC 2.0 over HTTP POST) -----------------------------------------------------------------
// The research recipe (D-036): the site's Agent Skill file, also offered as an MCP prompt
const SKILL_PATH = "/skills/lithuanian-law-research/SKILL.md";
const PROMPT = { name: "research_lithuanian_law",
  description: "How to research a question of Lithuanian law with this server's tools: wordings, definitions, batches, references both ways, status labels.",
  arguments: [{ name: "question", description: "The question to research (any language)", required: false }] };

function asText(result) {
  if (result.error) return result.error;
  return JSON.stringify(result);  // compact: indentation was ~10–15% of every answer's tokens
}

async function rpc(env, msg) {
  const { id, method, params } = msg || {};
  const reply = (result) => ({ jsonrpc: "2.0", id, result });
  const fail = (code, message) => ({ jsonrpc: "2.0", id: id ?? null, error: { code, message } });
  if (!msg || msg.jsonrpc !== "2.0" || typeof method !== "string") return fail(-32600, "invalid request");
  if (id === undefined) return null;  // a notification (notifications/initialized …): no reply
  switch (method) {
    case "initialize": {
      const asked = params && params.protocolVersion;
      return reply({ protocolVersion: PROTOCOLS.includes(asked) ? asked : PROTOCOLS[0],
                     capabilities: { tools: { listChanged: false }, prompts: { listChanged: false } },
                     serverInfo: SERVER,
                     instructions: "Unofficial article-by-article text of Lithuanian law with a status label per article. Always pass on the " +
                       "label and the e-tar.lt link; a label other than \"Galioja šiandien\" means: check the official text. " +
                       "Start with one call: search_law with the question in Lithuanian and read: 3 (the articles found, with their texts); if a text answers it, that is enough. " +
                       "To research further: search_law with two or three wordings in the law's own words; find_definition for the key terms " +
                       "(meanings differ between acts); read the hits with one get_articles call; related on the key articles for the " +
                       "acts adopted under them (implementing_acts) and the rules, laws and regulator decisions that apply or rely on them; get_act_contents for the neighbouring articles of the " +
                       "same chapter, which an answer often needs though the text does not cite them. The prompt research_lithuanian_law has the full recipe. " +
                       "For official statistics and other Lithuanian open data, use the Lithuanian Data Portal's own MCP server " +
                       "(https://api.dataportal.gov.lt/mcp); its legal-register documents are as published, not consolidated." });
    }
    case "ping": return reply({});
    case "prompts/list":
      return reply({ prompts: [{ name: PROMPT.name, description: PROMPT.description, arguments: PROMPT.arguments }] });
    case "prompts/get": {
      if (!params || params.name !== PROMPT.name) return fail(-32602, `unknown prompt ${params && params.name}`);
      const q = String((params.arguments && params.arguments.question) || "").slice(0, 2000);
      const skill = String((await getJSON(env, SKILL_PATH, { keep: true, text: true })) || "").replace(/^---[\s\S]*?---\s*/, "");
      return reply({ description: PROMPT.description, messages: [{ role: "user", content: { type: "text",
        text: skill + (q ? `\n\n## The question\n\n${q}\n\nAnswer it with the tools of this server, following the recipe above.` : "") } }] });
    }
    case "tools/list":
      return reply({ tools: TOOLS.map(({ name, description, inputSchema }) => ({ name, description, inputSchema, annotations: { readOnlyHint: true } })) });
    case "tools/call": {
      const tool = TOOLS.find((t) => t.name === (params && params.name));
      if (!tool) return fail(-32602, `unknown tool ${params && params.name}`);
      try {
        const result = await onlyTodaysLabels(env, await tool.run(env, (params && params.arguments) || {}));
        return reply({ content: [{ type: "text", text: asText(result) }], structuredContent: result, isError: Boolean(result.error) });
      } catch (e) {
        return reply({ content: [{ type: "text", text: busy(e) }], isError: true });
      }
    }
    default: return fail(-32601, `method ${method} not found`);
  }
}

const CORS = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
               "Access-Control-Allow-Headers": "Content-Type, Mcp-Session-Id, Mcp-Protocol-Version, Accept" };
// the REST API's answers: an error has its HTTP status too (404: no such act or article; 400: a bad request)
const rest = (v) => json(v, !v.error ? 200 : /unknown act|has no|had no|no official consolidation/.test(v.error) ? 404 : 400);
// a file that could not be read, said so that a program knows what to do. (A request over the CPU limit can't say anything:
// Cloudflare ends it with its own error 1102, and a Worker can't see how much CPU it has used.)
const busy = (e) => `The service is busy: its data could not be read just now (${e.message}). Try again in a few seconds.`;
const json = (v, status = 200) => new Response(JSON.stringify(v), { status, headers: { "Content-Type": "application/json; charset=utf-8", ...CORS } });

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
    try {
      if (url.pathname === "/mcp") {
        if (request.method !== "POST") return json({ error: "POST JSON-RPC messages here (MCP Streamable HTTP)" }, 405);
        let body;
        try { body = await request.json(); } catch { return json({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "parse error" } }, 400); }
        if (Array.isArray(body)) {
          if (!body.length) return json({ jsonrpc: "2.0", id: null, error: { code: -32600, message: "invalid request: empty batch" } }, 400);
          const out = (await Promise.all(body.map((m) => rpc(env, m)))).filter(Boolean);
          return out.length ? json(out) : new Response(null, { status: 202, headers: CORS });
        }
        const out = await rpc(env, body);
        return out ? json(out) : new Response(null, { status: 202, headers: CORS });
      }
      if (url.pathname === "/kaip-buvo" || url.pathname === "/kaip-buvo/")  // the dated pages for people (D-030)
        return await datedPage(env, url, { acts: () => acts(env), meta: () => meta(env),
                                           shell: () => getJSON(env, "/api/v1/dated.html", { keep: true, text: true }) });
      const p = Object.fromEntries(url.searchParams);
      const answer = async (found) => rest(await onlyTodaysLabels(env, await found));
      if (url.pathname === "/api/search") return await answer(searchAndRead(env, { query: p.q, act: p.act, limit: p.limit, read: p.read }));
      if (url.pathname === "/api/article") return await answer(getArticle(env, { act: p.act, article: p.article ?? p.n, part: p.part, date: p.date, find: p.find, offset: p.offset }));
      if (url.pathname === "/api" || url.pathname === "/api/") return json(API_INDEX);
      if (url.pathname === "/api/definition") return await answer(findDefinition(env, { term: p.term ?? p.q, act: p.act, limit: p.limit }));
      if (url.pathname === "/api/articles") return await answer(getArticles(env, { refs: url.searchParams.getAll("ref").length ? url.searchParams.getAll("ref") : p.refs, date: p.date }));
      if (url.pathname === "/api/related") return await answer(related(env, { act: p.act, article: p.article ?? p.n, part: p.part, limit: p.limit }));
      if (url.pathname === "/api/acts") return await answer(listActs(env, { query: p.q ?? p.query, limit: p.limit, offset: p.offset }));
      if (url.pathname === "/api/contents") return await answer(getActContents(env, { act: p.act, offset: p.offset, limit: p.limit }));
      if (url.pathname === "/api/upcoming") return await answer(upcomingChanges(env, { days: p.days, act: p.act }));
      if (url.pathname === "/api/what-changed") return await answer(whatChanged(env, { act: p.act, from: p.from, to: p.to, article: p.article ?? p.n, limit: p.limit, offset: p.offset }));
      if (url.pathname === "/api/still-valid") return await answer(checkStillValid(env, { act: p.act, article: p.article ?? p.n, part: p.part, date: p.date }));
      if (env.ASSETS) return env.ASSETS.fetch(request);  // any other path: the site's own answer (its 404 page)
      return json({ ...SERVER, mcp: "/mcp", rest: ["/api/search?q=", "/api/article?act=&n=", "/api/acts", "/api/contents?act=", "/api/upcoming",
                                                    "/api/what-changed?act=&from=", "/api/still-valid?act=&article=&date="],
                    tools: TOOLS.map((t) => t.name), site: env.SITE_ORIGIN, unofficial: true });
    } catch (e) {
      const r = json({ error: busy(e) }, 503);
      r.headers.set("Retry-After", "5");
      return r;
    }
  },
};
