#!/usr/bin/env node
// Run the agents' MCP/REST Worker (worker-mcp/index.js) locally against a built site, no network.
//
// Usage: node bin/check_mcp.mjs [out/site]            the checks below (exit 1 if one fails)
//        node bin/check_mcp.mjs out/site '<json-rpc>'  one MCP message, its answer printed
//
// fetch() is replaced by reads from the site directory, so this checks the Worker and the /api/v1 files
// together, exactly as deployed (D-028).
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(process.argv[2] || "out/site");
const here = path.dirname(fileURLToPath(import.meta.url));
const W = await import(path.join(here, "..", "worker-mcp", "index.js")), worker = W.default;
const ORIGIN = "http://site.local";

globalThis.fetch = async (url) => {
  const p = new URL(url).pathname;
  const f = path.join(root, decodeURIComponent(p));
  if (!f.startsWith(root) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) return new Response("not found", { status: 404 });
  return new Response(fs.readFileSync(f), { status: 200, headers: { "Content-Type": "application/json" } });
};
const hist = process.env.HISTORY_DIR;  // optional: an export_history.py tree, served as the R2 bucket
const env = { SITE_ORIGIN: ORIGIN, HISTORY: hist ? { get: async (k) => {
  const f = path.join(hist, k);
  return fs.existsSync(f) ? { json: async () => JSON.parse(fs.readFileSync(f, "utf8")) } : null;
} } : undefined };

async function mcp(msg) {
  const r = await worker.fetch(new Request("http://mcp.local/mcp", { method: "POST", body: JSON.stringify(msg),
                                                                     headers: { "Content-Type": "application/json" } }), env);
  return r.status === 202 ? null : r.json();
}
async function call(name, args) {
  const r = await mcp({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name, arguments: args } });
  return r.result.structuredContent;
}
async function html(q) {  // a dated page for people (D-030)
  const r = await worker.fetch(new Request("http://mcp.local" + q), env);
  return { status: r.status, text: r.status === 302 ? "" : await r.text(), location: r.headers.get("Location") };
}
async function findVote(args, pred) {  // an example vote for a check, searched back from the newest: new votes push
  let to;                                 // an old example out of the first 100 (the 2026-12-10 build stopped on that)
  for (let i = 0; i < 80; i++) {
    const r = await call("search_votes", { ...args, limit: 100, ...(to ? { to } : {}) });
    const hit = (r.results || []).find(pred);
    if (hit || !r.results || r.results.length < 100) return hit;
    const d = new Date(r.results[r.results.length - 1].at.slice(0, 10));
    d.setUTCDate(d.getUTCDate() - 1);
    to = d.toISOString().slice(0, 10);
  }
}
async function rest(q) {
  return (await worker.fetch(new Request("http://mcp.local" + q), env)).json();
}

if (process.argv[3]) {
  // write, then exit once flushed: process.exit() right after console.log cut a piped answer at 64 KB (GPMĮ 17)
  const out = JSON.stringify(await mcp(JSON.parse(process.argv[3])), null, 1) + "\n";
  await new Promise((done) => process.stdout.write(out, done));
  process.exit(0);
}

let failed = 0;
const check = (what, ok, got) => {
  console.log(`${ok ? "OK  " : "FAIL"} ${what}${ok ? "" : "  → " + String(JSON.stringify(got)).slice(0, 300)}`);
  if (!ok) failed++;
};
const t0 = Date.now();
const init = await mcp({ jsonrpc: "2.0", id: 0, method: "initialize", params: { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "check" } } });
check("initialize", init.result && init.result.protocolVersion === "2025-06-18" && init.result.capabilities.tools, init);
check("notification gets no answer", (await mcp({ jsonrpc: "2.0", method: "notifications/initialized" })) === null);
const list = await mcp({ jsonrpc: "2.0", id: 2, method: "tools/list" });
check("tools/list: 13 tools (10 for the acts, 3 for the Seimas votes)", list.result.tools.length === 13, list);

// twelve acts with a slash in their short name could be found but not read (2026-12-23): every act listed has its texts
{
  const acts = JSON.parse(fs.readFileSync(path.join(root, "api/v1/acts.json"), "utf8")).acts;
  const none = acts.filter((a) => a.n && !fs.existsSync(path.join(root, "api/v1/text", a.key, "0.json"))).map((a) => a.key);
  check("every act listed has its texts under its key", !none.length, none.slice(0, 12));
}
// the large files read in place, not parsed whole (a search ran over the Worker's CPU limit, 2026-12-23): each reader finds
// what parsing the whole file finds, in the files of this build
{
  const read = (p) => fs.readFileSync(path.join(root, p), "utf8"), same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const shard = read("paieska/t/pa.json"), whole = JSON.parse(shard);
  check("postingsOf: a stem's list, and the lists of every stem that starts so",
    Object.keys(whole).slice(0, 300).every((k) => same(W.postingsOf(shard, k, false), whole[k])) &&
    ["pare", "parei", "past"].every((s) => same(W.postingsOf(shard, s, true), [...new Set(Object.entries(whole).flatMap(([k, v]) => (k.startsWith(s) ? v : [])))])) &&
    W.postingsOf(shard, "paqqqq", false).length === 0 && same(W.postingsOf('{"pare": [1, 2], "parei": [2, 3]}', "pare", true), [1, 2, 3]));
  const block = read("api/v1/items/0.json"), all = JSON.parse(block), at = [0, 1, 7, all.length - 1];
  check("itemsAt: some items of a block", same(W.itemsAt(block, all.length, at), at.map((i) => all[i])) && same(W.itemsAt('[[0, "1"], [0, "2"]]', 2, [1]), [[0, "2"]]));
  const quoted = [[0, "1", 'a "],[5,"b" c'], [0, "2", "],[7,"], [1, "3", "x"], [1, "4", "y"]];
  check("itemsAt: a title that looks like the structure", same(W.itemsAt(JSON.stringify(quoted), 4, [1]), [quoted[1]]));
  const dk = fs.readdirSync(path.join(root, "api/v1/text/dk")).map((f) => read("api/v1/text/dk/" + f));
  check("articleIn: every article of a text file", dk.every((t) => Object.entries(JSON.parse(t)).every(([l, x]) => same(W.articleIn(t, l), x)) && W.articleIn(t, "9999") === null));
  const fold = (s) => s.toLowerCase().replace(/[ąčęėįšųūž]/g, (c) => "aceeisuuz"["ąčęėįšųūž".indexOf(c)]);
  const stems = ["darbo", "salyg", "teis", "uzmoke", "2017"], texts = [...Object.values(JSON.parse(dk[0])).flatMap((x) => x.text.map((b) => b.text)),
    "", "TEISĖ", "neteisė", "a2017", "İ teisė", "10 K darbo", "„Sąlygos“, ne-teisė", "teis", "tei"];
  check("stemsIn: the words of a text that start with a stem", texts.every((t) => W.stemsIn(stems)(t) ===
    stems.reduce((n, s, k) => (new RegExp("(^|[^a-z])" + s).test(fold(t)) ? n | (1 << k) : n), 0)));
  if (fs.existsSync(path.join(root, "api/v1/acts.txt"))) {  // (a site built before 2026-12-23 has none)
    const acts = JSON.parse(read("api/v1/acts.json")).acts, table = read("api/v1/acts.txt"), a = W.tableRegister(table), b = W.madeRegister(acts);
    const [, names, words] = table.split("\n\n").map((x) => x.split("\n").map((l) => l.split("\t")[0]));
    const plain = names.map((x) => x.replace(/%([0-9a-f]{4})%/g, (_, h) => String.fromCharCode(parseInt(h, 16))));
    const sorted = (l) => [...new Set(l.flat())].sort((x, y) => x - y);
    const wrong = plain.filter((x) => a.place(x) !== b.place(x));
    check(`acts.txt: ${names.length} names lead to the acts they lead to in acts.json`, !wrong.length && a.place("nera tokio") === Infinity && b.size === names.length, wrong.slice(0, 5));
    check("acts.txt: every act's row, the names' words and the common stems", acts.every((x, i) => same(a.at(i), x) && same(a.byKey(x.key), x)) &&
      words.filter((_, i) => i % 10 === 0).every((w) => same(sorted(a.holding(w.slice(0, 6))), sorted(b.holding(w.slice(0, 6))))) && same([...a.generic].sort(), [...b.generic].sort()));
    check("acts.txt: an act by how its name starts", ["darbo kode", "lietuvos banko v", "nera tokio"].every((x) => same(a.startingWith(x), b.startingWith(x))));
    // the longest questions agents ask must stay far from the CPU limit: what is parsed, counted, not timed (before: 16 MB)
    const parse = JSON.parse;
    let parsed = 0;
    JSON.parse = (t, ...r) => { parsed += t.length; return parse(t, ...r); };
    await call("search_law", { query: "mėlynoji kortelė panaikinimas vaiko priežiūros atostogos darbo užmokestis" });
    JSON.parse = parse;
    check("a long question parses under 4 MB of the index", parsed > 0 && parsed < 4e6, parsed);
  }
  const broken = await worker.fetch(new Request("http://mcp.local/api/search?q=nuotolinis+darbas"), { SITE_ORIGIN: ORIGIN, ASSETS: { fetch: async () => { throw new Error("test"); } } });
  check("files that can't be read: 503, try again", broken.status === 503 && broken.headers.get("Retry-After") === "5" && /Try again in a few seconds/.test((await broken.json()).error));
}

// comparing a past text with today's (D-078): the pages' display is not a change; a flattened superscript is found
check("plainLine: the pages' superscript and formula mark are not a change",
  W.plainLine("3¹. Darbdavys  apskaičiuoja pagal šią formulę: [formulė šaltinio tekste pateikta paveikslėliu – žr. e-tar.lt]") ===
  W.plainLine("31. Darbdavys apskaičiuoja pagal šią formulę:") && W.plainLine("22¹. a") === W.plainLine("22-1. a"));
{
  const L = ["3. Sąvokos:", "3.1. a", "3.2. b", "3.21. b sup", "3.3. c", "3.20. t", "3.21. real", "3.21.1. sub", "3.22. y"].map(W.plainLine);
  const P = ["1. a", "2. b", "1) x", "2) y", "3. c", "31. sup", "4. d"].map(W.plainLine);
  check("partLines: a part with its points, a superscript part, a sub-point (3.2¹ vs 3.21), none",
    JSON.stringify(W.partLines(P, "2")) === '["2. b","1) x","2) y"]' && W.partLines(P, "3¹")[0] === "31. sup" && W.partLines(P, "d3-1")[0] === "31. sup"
    && W.partLines(L, "p3.2-1").join("|") === "3.21. b sup" && W.partLines(L, "3.21").join("|") === "3.21. real|3.21.1. sub"
    && W.partLines(P, "5") === null);
  const c = { gaps: [{ from: "2025-05-21", to: "2026-06-06" }] };
  const ps = [["2020-01-01", "2022-10-31", "a"], ["2022-11-01", "2025-05-20", "b", 1], ["2026-06-07", "2026-10-31", "b"], ["2026-11-01", "2026-12-31", "c"]];
  check("changeDays: a day, across a gap the same text is no change", JSON.stringify(W.changeDays(ps, "2021-01-01", "2026-12-16", c)) ===
    '[{"on":"2022-11-01"},{"on":"2026-11-01"}]', W.changeDays(ps, "2021-01-01", "2026-12-16", c));
  const ps2 = [["2020-01-01", "2025-05-20", "a", 1], ["2026-06-07", "2026-12-31", "b"]];
  check("changeDays: a change across a gap is a range", JSON.stringify(W.changeDays(ps2, "2021-01-01", "2026-12-16", c)) ===
    '[{"between":["2025-05-21","2026-06-07"]}]', W.changeDays(ps2, "2021-01-01", "2026-12-16", c));
}

let r = await call("get_article", { act: "DK", article: "52" });
check("get_article DK 52: text and label", r.number === "52" && r.text.length > 0 && r.status.label && r.cite && r.url.includes("/str/52/"), r);
r = await call("get_article", { act: "DK", n: "52", part: "2" });  // feedback S4, S6
check("get_article one part (n, part)", r.part === "d2" && r.text.length >= 1 && r.text.every((b) => b.anchor.startsWith("d2")), r);
r = await call("get_article", { act: "2016-23709", article: "52" });
check("act by TAR code", r.number === "52", r);
r = await call("get_article", { act: "DK" });
check("missing article: named in the error", /missing parameter `article`/.test(r.error || ""), r);
r = await call("find_definition", { term: "darbuotojas" });  // feedback S2
check("find_definition: a defined term, with its act and anchor", (r.results || []).length > 0 && r.results.every((x) => x.url && x.cite), r);
r = await call("find_definition", { term: "vartotojo objektas", act: "2020-14529" });  // feedback P10: rules → EEĮ
check("find_definition: an act's terms defined in another act (by reference)",
  (r.results || []).some((x) => x.act === "eei") && (r.by_reference || []).some((x) => x.acts.includes("eei")), r);
r = await call("get_article", { act: "darbo kodeksas", article: "52 str." });
check("act by name, article with 'str.'", r.number === "52", r);
r = await call("get_article", { act: "CK", article: "6.228¹" });
check("CK 6.228¹ (superscript)", r.label === "6.228-1", r);
r = await call("get_article", { act: "KET", article: "52.1" });
check("KET 52.1 → point 52, anchor", r.label === "52" && r.url.endsWith("#p52.1"), r);
r = await call("get_article", { act: "vidutinis-darbo-uzmokestis", article: "5" });
check("a resolution's document (average pay 5)", r.label === "5" && /Vidutinio darbo/.test(r.cite), r);
r = await call("get_article", { act: "XYZ", article: "1" });
check("unknown act: an error, not a crash", Boolean(r.error), r);

r = await call("get_act_contents", { act: "DK", limit: 1 });  // the EU source may never have answered: then nothing is said
check("get_act_contents: the EU directives' deadlines, when known, with the source's day and the caution",
  !r.eu_directives || (r.eu_directives.checked && /not that the directive has not been transposed/.test(r.eu_note)
    && r.eu_directives.list.every((x) => /^3\d{4}L\d{4}$/.test(x.celex) && "reported_total" in x)), r.eu_directives);
r = await call("search_law", { query: "DK 52" });
check("search 'DK 52' → that article", r.results.length === 1 && r.results[0].label === "52" && r.results[0].cite === "DK", r);
r = await call("search_law", { query: "kasmetinės atostogos", act: "DK" });
check("search words within DK", r.results.length > 0 && r.results.every((x) => x.act === "dk") && /atostog/i.test(r.results[0].title), r);
r = await call("search_law", { query: "darbo kodeksas nuotolinis darbas" });
check("act named in words + full text", r.results.length > 0 && r.results.every((x) => x.act === "dk"), r);
r = await call("search_law", { query: "vidutinis darbo užmokestis" });
check("words across acts", r.results.length > 0, r);
r = await call("search_law", { query: "pranešimas apie incidentą" });
check("an act guessed from the words but empty there: every act ('apie' names none)", r.results.some((x) => x.cite === "KSĮ" || /incident/i.test(x.title)), r);
r = await call("search_law", { query: "viešieji pirkimai skirstomųjų tinklų operatorius" });
check("four words or more that few articles have together: by relevance, saying what each lacks", r.results.length === 10
  && r.results.some((x) => x.lacks_words) && r.results.every((x) => !x.lacks_word) && /^Read as a question/.test(r.hint), r);
// questions in everyday words (D-101)
{
  const read = (p) => fs.readFileSync(path.join(root, p)), M = JSON.parse(read("api/v1/meta.json")), e = JSON.parse(read("api/v1/everyday.json"));
  const file = (w) => new Uint8Array(read(`api/v1/questions/${W.fnv1a(w) % M.questions.files}.bin`));
  const [from, to] = M.item_ranges.dk, per = M.items_per_file, plain = (s) => s.toLowerCase().replace(/[ąčęėįšųūž]/g, (c) => "aceeisuuz"["ąčęėįšųūž".indexOf(c)]);
  const missing = [];
  for (let i = from; i <= to; i += 7) {
    const it = JSON.parse(read(`api/v1/items/${Math.floor(i / per)}.json`))[i % per];
    for (const w of plain(it[2] || "").match(/[a-z]{3,}/g) || []) {
      let there = false, last = -1, rising = true;
      const n = W.weightsIn(file(W.rootOf(e, w)), W.rootOf(e, w), (id, x) => { if (id === i && x > 0) there = true; if (id <= last || id >= M.items) rising = false; last = id; });
      if (!rising || !n || (!there && n < M.questions.best)) missing.push(it[1] + " " + w);
    }
  }
  check("questions/: the Worker cuts words as the build does, and finds every word of a title at its article", !missing.length, missing.slice(0, 8));
  check("a word that isn't there has no weights", W.weightsIn(file("qqqq"), "qqqq", () => { throw new Error(); }) === 0);
}
for (const [q, asks] of [["Ar darbdavys gali sumažinti man algą?", true], ["kiek dienų atostogų priklauso", true], ["DK 52", false], ["kasmetinės atostogos", false],
  ["darbo sutarties nutraukimas šalių susitarimu", false], ["kas yra vartotojas", false], ["apsauga nuo triukšmo", false], ["elektros ar dujų tiekimas", false]]) check(`asks a question: "${q}" ${asks}`, W.asksQuestion(q) === asks);
r = await call("search_law", { query: "Kas gresia už vairavimą neturint teisių?" });
check("a question: ANK 424 among the first three, the law's words named", r.results.slice(0, 3).some((x) => x.act === "ank" && x.label === "424") && /teisė vairuoti transporto priemones/.test(r.hint) && r.results[0].snippet, r.results.map((x) => x.cite + " " + x.label));
{
  const ten = r.results.map((x) => x.url), more = await call("search_law", { query: "Kas gresia už vairavimą neturint teisių?", limit: 30 });
  check("a question: people (30 results) and programs (10) get one order", JSON.stringify(more.results.slice(0, 10).map((x) => x.url)) === JSON.stringify(ten));
}
r = await call("search_law", { query: "Ar pagal darbo kodeksą vaikas gali dirbti nuo 16 metų?" });
check("a question: an age is no article number", r.results.length === 10 && r.results.every((x) => x.act === "dk" || x.suggested), r.results.length);
r = await call("search_law", { query: "Ką sako darbo kodekso 52 straipsnis?" });
check("a question naming an article: that article", r.results.length === 1 && r.results[0].label === "52", r.results.length);
r = await call("search_law", { query: "How many vacation days does an employee get?" });
check("a question in English: told to ask in Lithuanian", /ask in Lithuanian/.test(r.hint), r.hint);
r = await call("search_law", { query: "Kiek dienų atostogų man priklauso?", act: "DK", limit: 5 });
check("a question within one act", r.results.length === 5 && r.results.every((x) => x.act === "dk"), r.results);
r = await call("search_law", { query: "Kokia bauda gresia už vairavimą išgėrus?", read: 3, limit: 5 });
check("a question with `read`: three texts in the same answer, each a piece at most", r.texts.length === 3 && r.texts[0].label === r.results[0].label && r.texts[0].status
  && r.texts.every((x) => x.text.length === 1 || x.text.reduce((n, b) => n + b.text.length, 0) <= 12000), r.texts.map((x) => x.label));
r = await call("search_law", { query: "energijos bendrija" });
// (since 2026-11-03 the query names an act, the renewable-energy community status rules: their points come first)
check("closer title words first: bendrijų before bendrieji (RfG)", (/bendrij/i.test(r.results[0].title || "") || /bendrij/i.test(r.results[0].act_name || ""))
  && r.results[0].act !== "rfg", r.results[0]);
r = await call("search_law", { query: "ankstyvasis įspėjimas" });
check("words together first: NIS2 11 'ankstyvuosius perspėjimus, įspėjimus', not ANK's apart", r.results[0].act !== "ank" && r.results[0].words_in_part === "2/2", r.results[0]);
r = await call("search_law", { query: "ankstyvas įspėjimas tėvams" });
check("words apart in every result: a hint", /lie apart/.test(r.hint || ""), r);
check("answers carry the notice and status day", r.unofficial === true && r.status_day && /e-tar/.test(r.notice), r);

r = await call("list_acts", {});
check("list_acts: a page, the total and how to go on", r.acts.length === 50 && r.total > 100 && /offset 50/.test(r.more), r.total);
r = await call("list_acts", { query: "darbo kodeksas" });
check("list_acts: by words of the name", r.acts.some((a) => a.key === "dk"), r.acts && r.acts.length);
r = await call("list_acts", { query: "gdpr" });
check("list_acts: by a common name", r.total === 1 && r.acts[0].cite === "BDAR", r.acts);
// the forms people cite an act in
for (const [q, key, label] of [["GDPR 17", "bdar", "17"], ["gdpr article 6", "bdar", "6"], ["NIS2 21", "tis2-direktyva", "21"], ["AI Act 5", "dirbtinio-intelekto-aktas", "5"], ["dk52", "dk", "52"],
  ["Reglamento (ES) 2016/679 6 straipsnis", "bdar", "6"], ["2019/944 15", "elektros-rinkos-direktyva", "15"], ["Energetikos įstatymo 15 straipsnis", "ei", "15"]]) {
  r = await call("search_law", { query: q });
  check(`search "${q}": ${key} ${label}`, r.results && r.results[0] && r.results[0].act === key && r.results[0].label === label, r.results && r.results[0]);
}
// a long annex in pieces, and a look-up inside it (CLP VI: 1.4 million characters)
r = await call("get_article", { act: "clp", article: "VI priedas" });
check("a very long annex comes in pieces", r.next_offset > 0 && r.blocks_total > r.text.length && JSON.stringify(r.text).length < 90000, r.note);
const firstPiece = r.next_offset;
r = await call("get_article", { act: "clp", article: "VI priedas", offset: firstPiece });
check("the next piece goes on from there", r.offset === firstPiece && r.text.length > 0, r.note);
r = await call("get_article", { act: "clp", article: "VI priedas", find: "50-00-0" });
check("find inside an annex: formaldehyde by its CAS number", r.found >= 1 && /50-00-0/.test(JSON.stringify(r.text)), r.found);
r = await call("get_article", { act: "dk", article: "52" });
check("a normal article is untouched", r.next_offset === undefined && r.blocks_total === undefined, r.label);
r = await call("search_law", { query: "alimentai" });
check("search: everyday words find the law's article first", r.results[0].suggested && r.results[0].label === "3.192", r.results[0]);
r = await call("search_law", { query: "šmeižtas" });
check("search: another ending of the word", r.results.some((x) => x.label === "154"), r.results[0]);
r = await call("search_law", { query: "vairavimas išgėrus" });
check("search: never nothing for a two-word question", r.results.length > 0, r);
r = await call("search_law", { query: "uždarosios akcinės bendrovės įstatinis kapitalas turi būti ne mažesnis" });
check("search: a word that is also a short name (\"turi\", TurĮ) names no act", r.results[0] && r.results[0].cite === "ABĮ" && r.results[0].label === "2", r.results[0]);
r = await call("search_law", { query: "TurĮ 7" });
check("search: the same short name written as one", r.results.length === 1 && r.results[0].cite === "TurĮ" && r.results[0].label === "7", r.results[0]);
r = await call("get_act_contents", { act: "CK", offset: 0, limit: 5 });
check("get_act_contents CK, paged", r.items.length === 5 && r.total > 1000, r);
r = await call("upcoming_changes", { days: 30 });
check("upcoming_changes", Array.isArray(r.changes), r);

check("REST /api/article", (await rest("/api/article?act=BK&n=1")).number === "1");
check("REST /api/search", (await rest("/api/search?q=CK%201.1")).results.length === 1);
r = await call("get_article", { act: "DK", article: "52", date: "2020-01-01" });
if (hist) {
  r = await call("get_article", { act: "DK", article: "52", date: "2024-08-01" });
  check("dated: DK 52 on 2024-08-01", r.status && r.status.state === "as_of_date" && r.version.from <= "2024-08-01" && r.text.length > 0, r);
  r = await call("get_article", { act: "DK", article: "52", date: "2025-09-01" });
  check("dated: a gap is said so, with the nearest versions", Boolean(r.error) && r.nearest, r);
  r = await call("get_article", { act: "KET", article: "52.1", date: "2025-06-01" });
  check("dated: a point of KET", r.label === "52" && r.status.state === "as_of_date", r);
  const dk52 = "/kaip-buvo/?u=%2Fta%2F2016-23709%2Fstr%2F52%2F";
  let h = await html(dk52);
  check("dated page: DK 52's periods, the site's look", h.status === 200 && /Šio straipsnio redakcijos/.test(h.text)
        && (h.text.match(/data=20\d\d-\d\d-\d\d/g) || []).length >= 3 && /<footer>/.test(h.text) && !/%%/.test(h.text)
        && /noindex/.test(h.text), h.text.slice(0, 300));
  h = await html(dk52 + "&data=2024-03-01");
  check("dated page: DK 52 on 2024-03-01, its text", h.status === 200 && /Redakcija, galiojusi 2024-03-01/.test(h.text)
        && /<div class="law"><p>/.test(h.text) && /<link rel="stylesheet" href="[^"]*\/css\/site\.css\?v=[0-9a-f]+">/.test(h.text)
        && /<nav class="side" id="narsymas"/.test(h.text), h.text.slice(0, 300));  // the site's look: its stylesheet and nav (was aria-current, found only in the inline CSS)
  check("dated page: what changed against the period before", /Kas pakeista nuo 2022-09-01 \(palyginti su redakcija, galiojusia 2022-08-01 – 2022-08-31\)/.test(h.text)
        && /<(ins|del)>/.test(h.text) && /pakeitimų: \d/.test(h.text), h.text.slice(0, 300));
  h = await html(dk52 + "&data=2025-09-01");
  check("dated page: the gap said so", /nėra šio straipsnio redakcijos, galiojusios 2025-09-01/.test(h.text), h.text.slice(0, 300));
  h = await html(dk52 + "&data=2999-01-01");
  check("dated page: today or later goes to the article", h.status === 302 && /\/ta\/2016-23709\/str\/52\/$/.test(h.location), h);
  h = await html("/kaip-buvo/?u=%2Fta%2F1021100NUTA00001950%2Fp%2F52%2F&data=2025-06-01");
  check("dated page: a KET point", h.status === 200 && /52 punktas/.test(h.text) && /<div class="law"><p>/.test(h.text), h.text.slice(0, 300));
  // what changed between two dates, and is a past text still today's (D-078)
  r = await call("what_changed", { act: "DK", from: "2022-01-01", to: "2024-12-31" });
  const dk58 = (r.articles || []).find((x) => x.label === "58");
  check("what_changed DK 2022-01-01 → 2024-12-31: DK 58 changed on 2022-11-01, with both dated pages and today's",
    r.counts && r.counts.changed > 10 && dk58 && dk58.change === "changed" && JSON.stringify(dk58.changed_on) === '[{"on":"2022-11-01"}]'
    && /kaip-buvo\/\?u=%2Fta%2F2016-23709%2Fstr%2F58%2F&data=2022-01-01$/.test(dk58.from_page) && /data=2024-12-31$/.test(dk58.to_page)
    && /\/str\/58\/$/.test(dk58.url) && r.articles.every((x) => x.change && x.on_from && x.on_to), dk58 || r);
  r = await call("what_changed", { act: "DK", from: "2022-01-01", to: "2024-12-31", article: "58" });
  check("what_changed one article: the words changed", r.changed === true && r.changed_on[0].on === "2022-11-01"
    && /<ins>smurtas ar priekabiavimas/.test(JSON.stringify(r.changed_on[0].changes)), r);
  r = await call("what_changed", { act: "DK", from: "2023-01-01", to: "2023-03-01", article: "1" });
  check("what_changed one article, unchanged", r.changed === false && !r.changed_on, r);
  r = await call("what_changed", { act: "DK", from: "2025-09-01" });
  check("what_changed: a date without a consolidation is said so, with the coverage",
    /no official consolidation of DK for 2025-09-01/.test(r.error || "") && r.covered && r.covered.gaps, r);
  check("what_changed: from after to, a future date, a bad date: errors",
    /before/.test((await call("what_changed", { act: "DK", from: "2024-01-01", to: "2023-01-01" })).error || "")
    && /after today/.test((await call("what_changed", { act: "DK", from: "2024-01-01", to: "2999-01-01" })).error || "")
    && /not a date/.test((await call("what_changed", { act: "DK", from: "2024-13-01" })).error || ""));
  r = await call("check_still_valid", { act: "DK", article: "58", date: "2022-01-01" });
  check("check_still_valid DK 58 on 2022-01-01: changed, first on 2022-11-01, links",
    r.answer === "changed" && r.changed_on[0].on === "2022-11-01" && r.then.from === "2020-01-01" && /data=2022-01-01$/.test(r.then.page)
    && r.today.status && /\/str\/58\/$/.test(r.today.url), r);
  r = await call("check_still_valid", { act: "DK", article: "58", part: "3", date: "2022-01-01" });
  check("check_still_valid one part (DK 58 d. 3: its point 4 changed)", r.answer === "changed" && r.part === "3" && /#d3$/.test(r.today.url), r);
  r = await call("check_still_valid", { act: "DK", article: "58", date: "2025-09-01" });
  check("check_still_valid: no consolidation for the date: not_in_history, said why",
    r.answer === "not_in_history" && /2025-05-21/.test(r.reason) && r.today.url, r);
  r = await call("check_still_valid", { act: "KET", article: "3.2¹", date: "2023-01-01" });
  check("check_still_valid: a rule's superscript sub-point", ["same", "changed"].includes(r.answer) && r.label === "3" && r.part === "3.2-1", r);
  r = await rest("/api/still-valid?act=DK&article=58&date=2022-01-01");
  check("REST /api/still-valid", r.answer === "changed", r);
  r = await rest("/api/what-changed?act=DK&from=2022-01-01&to=2024-12-31&limit=5");
  check("REST /api/what-changed, paged", r.articles && r.articles.length === 5 && r.next_offset === 5, r);
  h = await html("/kaip-buvo/?u=%3Cscript%3E");
  check("dated page: a bad path is 404, nothing echoed", h.status === 404 && !/<script>/.test(h.text.split("</header>")[1] || ""), h.status);
} else {
  check("dated without the bucket: said so", Boolean(r.error) && /not enabled/.test(r.error), r);
  check("what_changed and check_still_valid without the bucket: said so",
    /not enabled/.test((await call("what_changed", { act: "DK", from: "2022-01-01" })).error || "")
    && /not enabled/.test((await call("check_still_valid", { act: "DK", article: "58", date: "2022-01-01" })).error || ""));
  const h = await html("/kaip-buvo/?u=%2Fta%2F2016-23709%2Fstr%2F52%2F");
  check("dated page without the bucket: said so", h.status === 200 && /Ankstesnių šio straipsnio redakcijų/.test(h.text), h.text.slice(0, 300));
}

r = await call("get_article", { act: "DK", article: "52", date: "9999-99-99" });
check("not a calendar day: an error", Boolean(r.error) && /not a date/.test(r.error), r);
// several at once and references both ways (D-036)
r = await call("get_articles", { refs: ["DK 52", "DK 52 str. 2 d.", { act: "KET", article: "3" }, "nėra 1"] });
check("get_articles: four answers in order", r.articles.length === 4 && r.articles[0].number === "52" && r.articles[1].part === "d2" &&
      r.articles[2].url && r.articles[3].error && !r.articles[0].notice && r.notice, r);
r = await rest("/api/articles?ref=DK+52&ref=CK+6.228-1");
check("REST /api/articles", r.articles && r.articles.length === 2 && r.articles.every((x) => x.url), r);
r = await call("get_articles", { refs: Array.from({ length: 25 }, () => "DK 1") });
check("get_articles: at most 20", r.articles.length === 20 && r.more, { n: r.articles.length });
r = await call("related", { act: "EEĮ", article: "9" });
check("related EEĮ 9: cited by regulator decisions", r.counts.cited_by_regulator_decisions > 0 && r.cited_by_regulator_decisions[0].number, r);
r = await call("related", { act: "EĮ", article: "23" });
check("related EĮ 23: cited by other acts (bare name)", r.counts.cited_by_other_acts > 0 && r.cited_by_other_acts.every((x) => x.act !== "ei" && x.url), r);
r = await call("related", { act: "DK", article: "52" });
check("related DK 52: cites and cited within the act", r.cites !== undefined && r.counts.cited_by_same_act >= 0 && !r.error, r);
r = await rest("/api/related?act=nera&article=1");
check("related: unknown act", r.error && r.error.includes("unknown act"), r);

r = await call("search_law", { query: "kasmetinės atostogos" });
check("search: snippet and part of the first results", r.results[0].snippet && r.results[0].words_in_part, r.results[0]);
r = await call("search_law", { query: "kasmetinės atostogos | nėštumo atostogos", limit: 6 });
check("search: alternative wordings merged", r.results.length === 6 && r.wordings.length === 2 && r.results.some((x) => x.found_by.startsWith("nėšt")), r);
// EU law from EUR-Lex (D-037)
r = await call("get_article", { act: "BDAR", article: "6", part: "1" });
check("EU act: BDAR 6 part 1, official text on EUR-Lex", r.part === "d1" && r.url.includes("/es/32016R0679/str/6/") && r.act.official_url.includes("eur-lex"), r);
r = await call("get_article", { act: "32024R2847", article: "10" });
check("EU act by CELEX; an article applying later is labelled so", r.status && /^(Taikomas nuo|Galioja)/.test(r.status.label), r);
r = await call("related", { act: "BDAR", article: "28" });
check("related: Lithuanian acts citing a GDPR article", r.counts.cited_by_other_acts > 0, r.counts);
// annexes: searched and read like articles, labelled as not checked for today (2026-11-03)
r = await call("search_law", { query: "elektros energijos skaitikliai periodinė patikra atrankos būdu" });
check("search: an annex's list (MPTMRT 6: meters verified by sampling)", r.results.some((x) => x.label === "priedas-6" && x.url.includes("/priedas/6/")), r.results.map((x) => x.cite + " " + x.label));
r = await call("get_articles", { refs: ["MPTMRT 6 priedas", "Direktyvos 2014/32/ES V priedas"] });
check("get_articles: annexes by reference (numbered, Roman), status not checked",
  r.articles.every((x) => x.label && x.label.startsWith("priedas-") && x.text.length && /netikrinama/.test(x.status.label)), r.articles.map((x) => x.error || x.label));
r = await call("get_articles", { refs: ["TAKSKDR I priedo A priedėlis", "TAKSKDR II-A priedėlis", "TAKSKDR II priedas"] });
check("references: an appendix keeps its annex and letter (2021/2139: I-A and II-A)",
  r.articles.map((x) => x.label).join() === "priedas-I-A,priedas-II-A,priedas-II" && /I priedo A priedėlis/.test(r.articles[0].cite), r.articles.map((x) => x.error || x.label));
r = await call("search_law", { query: "TAKSKDR I priedo A priedėlis" });
check("search: a reference to an appendix is that appendix", r.results.length === 1 && r.results[0].label === "priedas-I-A", r.results);
r = await call("search_law", { query: "MPTMRT 6 priedas" });
check("search: a reference to an annex is that annex, not point 6", r.results.length === 1 && r.results[0].label === "priedas-6", r.results);
r = await call("get_act_contents", { act: "MPTMRT" });
check("contents: the annexes listed", (r.annexes || []).some((x) => x.label === "priedas-6"), r.annexes);
r = await call("get_article", { act: "MPTMRT", article: "6 priedas", date: "2025-01-01" });
check("an annex with a date: says past annexes are not kept", /annexes are not kept/.test(r.error || ""), r);
let pr = await mcp({ jsonrpc: "2.0", id: 3, method: "prompts/list" });
check("prompts/list: the research recipe", pr.result.prompts.length === 1 && pr.result.prompts[0].name === "research_lithuanian_law", pr);
pr = await mcp({ jsonrpc: "2.0", id: 4, method: "prompts/get", params: { name: "research_lithuanian_law", arguments: { question: "Kas yra vartotojas?" } } });
const ptext = pr.result && pr.result.messages[0].content.text;
check("prompts/get: the skill without its header, and the question", ptext && ptext.includes("get_articles") && !ptext.startsWith("---") && ptext.includes("Kas yra vartotojas?"), pr);

const bad = await mcp({ jsonrpc: "2.0", id: 9, method: "nope" });
check("unknown method: JSON-RPC error", bad.error && bad.error.code === -32601, bad);

// Seimas votes (D-054, proof of concept): only when the build has them (bin/build_votes.py)
if (fs.existsSync(path.join(root, "api/v1/seimas/meta.json"))) {
  let t1 = Date.now();
  r = await call("search_votes", { query: "GPMĮ", limit: 5 });
  check(`votes: an act's votes by its law number (${Date.now() - t1} ms cold)`, r.total > 0 && r.results.every((x) => x.act && x.act.key === "gpmi" && x.record !== undefined) && r.data_lacks, r);
  r = await call("search_votes", { query: "darbo kodeksas", limit: 50 });
  check("votes: a code's votes by its name (no number in the agenda item)", r.total > 0 && r.results.every((x) => x.act && x.act.key === "dk"), r.results && r.results.slice(0, 2));
  const d = r.results.find((x) => x.draft);
  const byDraft = await call("search_votes", { query: d.draft });
  check("votes: a draft's votes by its number", byDraft.total > 0 && byDraft.results.every((x) => x.draft === d.draft), byDraft);
  r = await call("search_votes", { query: "pridėtinės vertės mokesčio tarifas" });
  check("votes: words, all but one when none has all (the word named)", r.total > 0 && /left out/.test(r.matched_by), r.matched_by);
  const withInd = await findVote({ query: "dėl šio įstatymo priėmimo" }, (x) => /get_vote/.test(x.individual));
  r = await call("get_vote", { id: withInd.id });
  check("votes: one vote, every MP's choice adding up to the totals",
    r.for.length === r.vote.for && r.against.length === r.vote.against && r.abstain.length === r.vote.abstain && r.not_listed, r.vote);
  const cons = await findVote({ query: "po pateikimo" }, (x) => /consensus/.test(x.individual));
  r = await call("get_vote", { id: cons.id });
  check("votes: a consensus decision says it has no individual votes", !r.for && /consensus/.test(r.vote.individual), r.vote);
  const mp = r.vote && (await call("get_vote", { id: withInd.id })).for[0];
  r = await call("mp_votes", { mp: mp.split(" ").slice(-1)[0], limit: 3 });
  check("votes: an MP's votes by surname, with counts", (r.mp === mp || r.candidates) && (r.candidates || r.total === r.counts.for + r.counts.against + r.counts.abstain), r);
  r = await call("mp_votes", { mp: "Nėramtokio Pavardės" });
  check("votes: an unknown MP is an error", /no MP/.test(r.error || ""), r);
  r = await call("search_votes", { query: "DK 138" });
  check("votes: an act and an article number", r.total > 0 && r.results.every((x) => x.act.key === "dk" && /(^|\D)138(\D|$)/.test(x.item)), r.results && r.results.slice(0, 2));
  r = await call("search_votes", { query: "EEĮ 72¹" });
  check("votes: a superscript article number is the agenda items' 72-1", r.total > 0 && r.results.every((x) => /72-1/.test(x.item)), r.matched_by);
  r = await call("search_votes", { query: "PVM", limit: 1 });
  check("votes: a short name (PVM) is the act", /PVMĮ/.test(r.matched_by || ""), r);
  r = await call("search_votes", { query: "nepasitikėjimas" });
  check("votes: word stems not too short (nepasitikėjimas is not nepasiturintiems)", r.results.every((x) => !/nepasiturinti/i.test(x.item)), r.results.map((x) => x.item));
  r = await call("search_votes", { query: "12345" });
  check("votes: a number is matched whole", r.total === 0, r.matched_by);
  check("votes: a bad day and a reversed range are errors",
    /YYYY-MM-DD/.test((await call("search_votes", { query: "biudžetas", from: "2026-13-40" })).error || "") &&
    /after/.test((await call("search_votes", { query: "biudžetas", from: "2026-06-01", to: "2026-01-01" })).error || ""));
  r = await call("search_votes", { query: "biudžetas", term: 3 });
  check("votes: a term not loaded says which are", /not loaded.*term 10/.test(r.error || ""), r);
  // several terms (term 9: 2020–2024): a tool without `term` takes the term of its dates; an MP of an earlier term only
  // is answered from it, said so; a vote id of an earlier term is found
  const terms = JSON.parse(fs.readFileSync(path.join(root, "api/v1/seimas/meta.json"), "utf8")).terms;
  if (terms.length > 1) {
    const [old, cur] = [terms[terms.length - 2], terms[terms.length - 1]];
    const y = old.first.slice(0, 4) * 1 + 1;
    r = await call("search_votes", { query: "biudžetas", from: `${y}-01-01`, to: `${y}-12-31`, limit: 100 });
    check(`votes: dates in term ${old.term} take that term`, r.term === old.term && r.total > 0 && r.results.every((x) => x.at.startsWith(String(y))) && !r.term_note, { term: r.term, total: r.total, note: r.term_note });
    r = await call("search_votes", { query: "biudžetas", from: old.last.slice(0, 10), to: cur.first.slice(0, 10) });
    check("votes: dates across two terms say so", r.term === old.term && new RegExp(`term ${cur.term}`).test(r.term_note || ""), { term: r.term, note: r.term_note });
    const mpsOf = (t) => JSON.parse(fs.readFileSync(path.join(root, `api/v1/seimas/${t}/mps.json`), "utf8"));
    const now = new Set(mpsOf(cur.term).map((x) => x.person));  // (an MP's id is the term's own; the person's isn't)
    const gone = mpsOf(old.term).find((x) => !now.has(x.person) && x.votes > 100);
    const both = mpsOf(old.term).find((x) => now.has(x.person) && x.votes > 100);
    r = await call("mp_votes", { mp: both.name, limit: 1 });
    check(`votes: an MP of both terms: the current one, the other named`, r.term === cur.term && (r.also_in_terms || []).includes(old.term), { mp: both.name, term: r.term, also: r.also_in_terms });
    r = await call("mp_votes", { mp: gone.name, limit: 1 });
    check(`votes: an MP of term ${old.term} only is answered from it, said so`, r.term === old.term && r.mp === gone.name && /not an MP in term/.test(r.term_note || ""), { mp: gone.name, term: r.term, note: r.term_note, error: r.error });
    const oldId = JSON.parse(fs.readFileSync(path.join(root, `api/v1/seimas/${old.term}/index.json`), "utf8")).votes.find((x) => typeof x.ind === "number").id;
    r = await call("get_vote", { id: oldId });
    check(`votes: a vote id of term ${old.term} without \`term\``, r.term === old.term && r.vote && r.for, { id: oldId, term: r.term, error: r.error });
  }
  r = await call("get_vote", {});
  check("votes: get_vote without an id", /missing parameter/.test(r.error || ""), r);
  const lowTurnout = await findVote({ query: "dėl šio įstatymo priėmimo" }, (x) => x.verdict === "nepritarta" && x.for > x.against + x.abstain);
  check("votes: 'nepritarta' with most votes for explains the MPs present", lowTurnout && /present/.test(lowTurnout.reading), lowTurnout);
  const pv = await findVote({ query: "dėl pasiūlymo" }, (x) => x.verdict === "P" && x.for !== null && x.type === "Atviras");
  check("votes: a \"P\" result is said to be unexplained, with the arithmetic", pv && /not explained.*votes cast/.test(pv.reading), pv);
  const bareDay = (await findVote({ query: "" }, (x) => x.note && /no agenda item/.test(x.note))).at.slice(0, 10);
  r = await call("search_votes", { query: "įstatymo", from: bareDay, to: bareDay });
  check("votes: a word search says how many votes in its dates no words can find", /no agenda item/.test(r.not_findable || ""), r.not_findable);
  r = await call("mp_votes", { mp: "Mažylis", limit: 1 });
  check("votes: an MP's first and last vote", r.voted_from && r.voted_to && r.voted_to < "2025-01-01", r);
  check("tools/list has the vote tools", (await mcp({ jsonrpc: "2.0", id: 3, method: "tools/list" })).result.tools.some((x) => x.name === "mp_votes"));
}

{  // a label whose day has passed while the site is still the old one (2027-01-01: no build passed that night)
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b), real = Date.now, day = (await call("list_acts", { limit: 1 })).status_day;
  const u = JSON.parse(fs.readFileSync(path.join(root, "api/v1/upcoming.json"), "utf8")).label_changes_next_30_days;
  const at = (d) => { Date.now = () => Date.parse(d + "T10:00:00Z"); }, nr = (v) => v.url.match(/\/([^/]+)\/$/)[1];
  const ask = (v) => call("get_article", { act: v.act, article: nr(v) });
  at(day);
  let x, own;
  for (const v of u.filter((w) => w.on > day && w.state_now === "current" && /\/str\/[^/]+\/$/.test(w.url)).slice(0, 20)) {
    own = await ask(v);
    if (own.status && own.status.label === "Galioja šiandien") { x = v; break; }  // (one may be doubted for another reason)
  }
  if (x) {
    const n = nr(x);
    check("a label is given as worked out on its own day", own.status.label === "Galioja šiandien" && !own.status.note, own.status);
    at(x.on);
    const late = await ask(x), byRest = await rest(`/api/article?act=${encodeURIComponent(x.act)}&n=${n}`);
    const list = (await call("get_act_contents", { act: x.act, limit: 300 })).items, item = list.find((v) => v.url === x.url);
    check(`a label that ended before today (${x.act} ${n}) is no longer given`, late.status.state === "unknown" && late.status.label === "Neaišku, ar galioja" &&
          late.status.note.includes(x.on) && same(late.text, own.text) && same(byRest.status, late.status), late.status);
    check("…nor in the act's list, where the other labels stay", (!item || item.status_label === "Neaišku, ar galioja") &&
          list.some((v) => v.status_label === "Galioja šiandien" && !v.status_note), item);
    at(day);
    check("…and the files kept between requests are not changed by it", same((await ask(x)).status, own.status));
  }
  Date.now = real;
}

console.log(`${failed ? "FAILED " + failed : "all OK"} in ${Date.now() - t0} ms`);
process.exit(failed ? 1 : 0);
