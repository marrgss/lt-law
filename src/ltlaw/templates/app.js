// Progressive enhancement only: every word of law and every link is in the HTML without this file.
(function () {
  "use strict";
  var wide = window.matchMedia("(min-width: 1100px)");
  var nav = document.getElementById("nav");

  // 1. Remember a hidden sidebar on wide screens (on phones the menu starts closed anyway).
  try {
    if (nav && wide.matches && localStorage.getItem("navHidden") === "1") nav.checked = true;
    if (nav) nav.addEventListener("change", function () {
      if (wide.matches) localStorage.setItem("navHidden", nav.checked ? "1" : "0");
    });
  } catch (e) { /* storage unavailable: just don't remember */ }
  // 1a. The left nav (from 1100 px) scrolls by itself: show the current page's entry in it, not its top.
  var side = document.querySelector(".side"), cur = side && side.querySelector("ul [aria-current]");
  if (cur && wide.matches && side.scrollHeight > side.clientHeight) side.scrollTop = Math.max(0, cur.offsetTop - side.clientHeight / 3);

  // 2. "Kopijuoti nuorodą" (the address alone, with the part or point the reader is at: #d2, #d2-p3) and
  //    "Kopijuoti citatą" (the citation line and the address) on article pages.
  var main = document.querySelector("main[data-cite]");
  if (main && navigator.clipboard) {
    var h1 = main.querySelector("h1"), row = document.createElement("div");
    row.className = "copyrow";
    var button = function (label, text) {
      var b = document.createElement("button");
      b.type = "button"; b.className = "cite"; b.textContent = label;
      b.addEventListener("click", function () {
        navigator.clipboard.writeText(text()).then(function () {
          b.textContent = "Nukopijuota ✓"; setTimeout(function () { b.textContent = label; }, 1800);
        });
      });
      row.appendChild(b);
    };
    button("Kopijuoti nuorodą", function () { return location.href; });
    button("Kopijuoti citatą", function () { return main.getAttribute("data-cite") + " " + location.href.split("#")[0]; });
    // article pages have a place for them: the context panel from 960 px, under the text (before prev/next) below it
    var slot = document.getElementById("kopijuoti"), pn = main.querySelector("nav.pn");
    if (slot) {
      if (pn && !window.matchMedia("(min-width: 960px)").matches) pn.parentNode.insertBefore(slot, pn);
      while (row.firstChild) slot.appendChild(row.firstChild);
    } else if (h1) h1.insertAdjacentElement("afterend", row);
  }

  // 3. A page copied, cached or left behind by a stopped build: say so when its status day is old (builds come at least every
  //    third day, D-050/D-062, so more than 3 days means something stopped).
  try {
    var day = document.body.getAttribute("data-day");
    var today = new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Vilnius" });
    if (day && (Date.parse(today) - Date.parse(day)) / 864e5 > 3 && !document.querySelector(".box-stale")) {
      var w = document.createElement("div"); w.className = "box box-stale"; w.setAttribute("role", "alert");
      w.innerHTML = "<strong>Šio puslapio žymos nustatytos " + day + ".</strong> Nuo tada tekstas galėjo pasikeisti – tikrinkite <a href=\"https://www.e-tar.lt\">e-tar.lt</a>.";
      var m = document.querySelector("main"); if (m) m.insertBefore(w, m.firstChild);
    }
  } catch (e) { /* no Intl time zones: skip */ }

  // 4. The label's own end date has come (labels are computed at night, a build is due that night (D-050) but comes hours
  //    after midnight, when laws change).
  try {
    var mm = document.querySelector("main[data-changes-on]");
    var now = new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Vilnius" });
    if (mm && now >= mm.getAttribute("data-changes-on")) {
      var on = mm.getAttribute("data-changes-on"), st = mm.getAttribute("data-state");
      var msg = st === "pending" ? "Nuo " + on + " žemiau pateiktas tekstas jau taikomas."
              : st === "current" ? "Nuo " + on + " taikomas naujas tekstas – žr. skyrių „Nuo " + on + " bus taip“."
              : "Nuo " + on + " šio puslapio žyma nebegalioja.";
      var n = document.createElement("div"); n.className = "box box-unknown"; n.setAttribute("role", "status");
      n.innerHTML = "<strong>" + msg + "</strong> Šio puslapio žymos dar neatnaujintos; tikrinkite <a href=\"https://www.e-tar.lt\">e-tar.lt</a>.";
      var badge = mm.querySelector("[data-law-status]"); if (badge) { badge.className = "badge b-unknown"; badge.textContent = "Keitėsi " + on; }
      var warn = mm.querySelector(".art-warn");  // above the text, with the other warnings (not in the side panel)
      if (warn) warn.insertBefore(n, warn.firstChild);
      else mm.insertBefore(n, mm.querySelector(".strip") ? mm.querySelector(".strip").nextSibling : mm.firstChild);
    }
  } catch (e) { /* no Intl time zones: skip */ }

  // 4a. An article's references both ways, read when opened (none in the HTML: 80,000 pages stay light; D-049).
  var rel = document.querySelector("details.rel");
  if (rel) {
    rel.hidden = !rel.dataset.relN;
    rel.addEventListener("toggle", function () {
      if (!rel.open || rel.dataset.done) return;
      rel.dataset.done = "1";
      var div = rel.querySelector("div"), say = function (t) { var p = document.createElement("p"); p.className = "aka"; p.textContent = t; div.appendChild(p); };
      // the page's own (cut) list stays until the longer one arrives, and comes back if it doesn't (D-067)
      var had = div.cloneNode(true);
      if (!div.children.length) say("Ieškoma…");
      fetch("/api/related?limit=40&act=" + encodeURIComponent(rel.dataset.relAct) + "&n=" + encodeURIComponent(rel.dataset.relN)).then(function (r) {
        if (!r.ok) throw new Error("status " + r.status);
        return r.json();
      }).then(function (d) {
        var said = {}, bare = function (u) { return u.split("#")[0]; };  // the sentences the page came with (D-093): kept, and first
        had.querySelectorAll("li").forEach(function (li) { var q = li.querySelector(".rq"), a = li.querySelector("a"); if (q && a) said[bare(a.href)] = [q, a.href]; });
        div.textContent = "";
        var c = d.counts || {}, group = function (title, list, total) {
          if (!list || !list.length) return;
          var h = document.createElement("p"), ul = document.createElement("ul");
          h.innerHTML = "<strong></strong>"; h.firstChild.textContent = title + " (" + total + ")";
          list.filter(function (x) { return said[bare(x.url)]; }).concat(list.filter(function (x) { return !said[bare(x.url)]; })).forEach(function (x) {
            var li = document.createElement("li"), a = document.createElement("a"), s = title.indexOf("Mini") === 0 && said[bare(x.url)];
            a.href = s ? s[1] : x.url; a.textContent = x.title && (x.kind === "decision" || x.basis) ? x.title : (x.cite || "") + " " + (x.number || x.label || "") + (x.title ? ". " + x.title : "");
            li.appendChild(a);
            if (s) li.appendChild(s[0].cloneNode(true));
            ul.appendChild(li);
          });
          div.appendChild(h); div.appendChild(ul);
          if (total > list.length) say("Rodoma " + list.length + " iš " + total + ".");
        };
        group("Priimti vadovaujantis šiuo straipsniu", d.implementing_acts, c.implementing_acts);
        group("Mini kiti teisės aktai", d.cited_by_other_acts, c.cited_by_other_acts);
        group("Mini reguliuotojo sprendimai", d.cited_by_regulator_decisions, c.cited_by_regulator_decisions);
        group("Mini kiti šio akto straipsniai", d.cited_by_same_act, c.cited_by_same_act);
        group("Šis tekstas mini", d.cites, c.cites);
        if (!div.children.length) say("Nuorodų neradome.");
        say("Pagal teisės aktų tekstuose esančias nuorodas į šiame puslapyje esančius aktus; kitaip suformuluotų nuorodų sąraše nėra.");
      }).catch(function () {
        if (had.children.length) { div.replaceWith(had); div = had; say("Ilgesnio sąrašo įkelti nepavyko; rodomas šio puslapio sąrašas."); }
        else { div.textContent = ""; say("Nepavyko įkelti. Bandykite vėliau."); }
      });
    });
  }

  // 4b. A page that isn't there: what its address may have meant. "/DK/52/", "/darbo-kodeksas/52" go straight to the
  // article; otherwise up to three suggestions from the site's search.
  var nf = document.getElementById("nf-suggest");
  if (nf) {
    var said = decodeURIComponent(location.pathname).split("/").filter(function (x) { return x && !/^(ta|es|str|p|priedas)$/.test(x); }).join(" ").replace(/-/g, " ");
    if (said) fetch("/api/search?limit=3&q=" + encodeURIComponent(said)).then(function (r) { return r.ok ? r.json() : {}; }).then(function (d) {
      var rs = (d.results || []).filter(function (x) { return x.url && new URL(x.url).origin === location.origin; });
      if (!rs.length) return;
      var n = said.match(/ (\d[\d.-]*)$/);
      if (n && rs[0].label === n[1]) { location.replace(rs[0].url); return; }
      var ul = nf.querySelector("ul");
      rs.forEach(function (x) {
        var li = document.createElement("li"), a = document.createElement("a");
        a.href = x.url; a.textContent = (x.cite || x.act_name || "") + " " + (x.number || "") + (x.title ? ". " + x.title : "");
        li.appendChild(a); ul.appendChild(li);
      });
      nf.hidden = false;
    }).catch(function () {});
  }

  // 5. Search page.
  var box = document.getElementById("search-results");
  if (!box) return;
  var fold = function (s) {
    return s.toLowerCase().replace(/[ąčęėįšųūž]/g, function (c) { return "aceeisuuz"["ąčęėįšųūž".indexOf(c)]; });
  };
  var q = new URLSearchParams(location.search).get("q") || "";
  document.querySelectorAll("input[name=q]").forEach(function (i) { i.value = q; });  // the page's box and the sidebar's
  if (!q.trim()) return;
  box.textContent = "Ieškoma…";
  // first the site's search service (/api/search: ranked by titles and act names, the same as for AI assistants);
  // if it isn't there (a copy of the site, an outage), slow, or finds nothing: the search in this page below
  var ctl = window.AbortController ? new AbortController() : null;
  var timer = setTimeout(function () { if (ctl) ctl.abort(); }, 4000);
  fetch("/api/search?limit=30&q=" + encodeURIComponent(q), ctl ? { signal: ctl.signal } : {}).then(function (r) {
    clearTimeout(timer);
    if (!r.ok) throw new Error("status " + r.status);
    return r.json();
  }).then(function (d) {
    if (!d || !d.results || !d.results.length) throw new Error("nothing");
    showApi(d);
  }).catch(function () { clearTimeout(timer); localSearch(); });
  // one result: the number (the link), its title, the act on its own line (the text read aloud stays "… – act")
  function hit(link, title, act) {
    var li = document.createElement("li"), t = document.createElement("span"), a = document.createElement("span");
    li.className = "hit"; t.className = "tt"; a.className = "act-n";
    var dash = document.createElement("span"); dash.className = "sr"; dash.textContent = " – ";
    t.textContent = " " + (title || ""); a.textContent = act || "";
    li.appendChild(link); li.appendChild(t); li.appendChild(dash); li.appendChild(a);
    return li;
  }
  function showApi(d) {
    box.textContent = "";
    var p = document.createElement("p"); p.className = "aka";
    p.textContent = "Rasta: " + d.results.length + (d.more ? " (yra daugiau – patikslinkite, pvz. pridėkite akto santrumpą)" : "");
    if (/^Read as a question/.test(d.hint || "")) p.textContent += ". Tinkamiausi viršuje; ne kiekviename yra visi klausimo žodžiai, todėl pasitikrinkite tekstą.";
    box.appendChild(p);
    var ul = document.createElement("ul"); ul.className = "toc hits";
    d.results.forEach(function (r) {
      var link = document.createElement("a");
      link.href = r.url; link.textContent = (r.cite || "") + " " + r.number + " " + (/\/p\//.test(r.url) ? "p." : "str.");
      var li = hit(link, r.title, r.act_name);
      if (r.status_label && r.status_label !== "Galioja šiandien") {  // never show a result without its status
        var st = document.createElement("span"); st.className = "badge b-unknown"; st.textContent = r.status_label;
        li.appendChild(document.createTextNode(" ")); li.appendChild(st);
      }
      ul.appendChild(li);
    });
    box.appendChild(ul);
  }
  // The search in this page, without the service: it reads the same small files, a few for a query however many acts
  // there are: the acts (/paieska/aktai.json), a word's provisions (/paieska/t/, titles: /api/v1/titles/) and the
  // provisions themselves in blocks (/api/v1/items/).
  function localSearch() {
  var root = box.getAttribute("data-root"), SHOWN = 30, BLOCKS = 12;
  var get = function (path, none) {
    return fetch(root + path).then(function (r) {
      if (r.ok) return r.json();
      if (none && r.status === 404) return none;  // no word begins with these letters
      throw new Error("status " + r.status);
    });
  };
  get("/paieska/aktai.json").then(function (idx) {
    q = q.replace(/(\d)([⁰¹²³⁴⁵⁶⁷⁸⁹]+)/g, function (m, d, s) {  // "52¹" -> "52-1"
      return d + "-" + s.split("").map(function (c) { return "⁰¹²³⁴⁵⁶⁷⁸⁹".indexOf(c); }).join("");
    });
    var words = fold(q).replace(/\bstr\.?(?=\s|$)|\bstraipsni\w*|\bp\.(?=\s|$)|\bpunkt\w*/g, " ").split(/\s+/)
      .map(function (w) { return w.replace(/^[^a-z0-9]+|[^a-z0-9]+$/g, ""); }).filter(Boolean);
    var acts = idx.acts;  // [abbreviation, name, unit, cited as, its first provision's place, its last one's]
    // the build's stem (fulltext.stem): 6 letters, or a short word without its ending; common stems are in no file
    var stemOf = function (w) { return w.slice(0, Math.min(idx.stem, Math.max(4, w.length - 2))); };
    var only = {}, scoped = false, numbers = [], named = [], plain = [];
    words.forEach(function (w) {
      if (/^\d/.test(w)) return numbers.push(w);          // "52", "6.228-1": that provision (and 52-1, 52-2 …)
      var of = acts.filter(function (a) { return a[0] && fold(a[0]) === w; });
      if (of.length) { scoped = true; of.forEach(function (a) { only[a[4]] = 1; }); return; }  // "dk": in that act alone
      var stem = /^[a-z]{4,}$/.test(w) ? stemOf(w) : "";
      (stem && idx.common.indexOf(stem) < 0 ? plain : named).push({ w: w, stem: stem });
    });
    var names = acts.map(function (a) { return fold(a[0] + " " + a[1]); });
    var inName = function (x, k) { return names[k].indexOf(x.w) >= 0; };
    // a short or common word finds an act by its name; beside other words it is not asked for
    var within = acts.map(function (a, k) {
      return a[4] <= a[5] && (!scoped || only[a[4]]) && (scoped || plain.length || (named.length > 0 && named.every(function (x) { return inName(x, k); })));
    });
    if (!scoped && !plain.length && !named.length) {
      return show([], 0, numbers.length ? "Prie numerio pridėkite akto santrumpą, pvz. „DK " + numbers[0] + "“." : "");
    }
    var shard = function (dir, x) {
      return get(dir + x.stem.slice(0, 2) + ".json", {}).then(function (files) {
        var ids = [];
        Object.keys(files).forEach(function (k) {
          if (k === x.stem || (x.stem.length < idx.stem && k.indexOf(x.stem) === 0)) ids = ids.concat(files[k]);
        });
        return ids;
      });
    };
    return Promise.all(plain.map(function (x) { return Promise.all([shard("/paieska/t/", x), shard("/api/v1/titles/", x)]); })).then(function (found) {
      // every word in the act's name, the provision's title or its text; first those with most words in name or title
      var has = new Uint8Array(idx.items), score = new Uint8Array(idx.items);
      found.forEach(function (f, n) {
        var seen = new Uint8Array(idx.items), top = new Uint8Array(idx.items);
        f[0].forEach(function (i) { seen[i] = 1; });
        f[1].forEach(function (i) { seen[i] = top[i] = 1; });
        acts.forEach(function (a, k) { if (within[k] && inName(plain[n], k)) for (var i = a[4]; i <= a[5]; i++) seen[i] = top[i] = 1; });
        for (var i = 0; i < idx.items; i++) { has[i] += seen[i]; score[i] += top[i]; }
      });
      var hits = [];
      acts.forEach(function (a, k) {
        if (within[k]) for (var i = a[4]; i <= a[5]; i++) if (has[i] === plain.length) hits.push([score[i], i, a]);
      });
      hits.sort(function (x, y) { return y[0] - x[0] || x[1] - y[1]; });
      var blocks = {}, count = 0;
      var load = function (list, most) {  // the provisions' numbers, titles and labels
        list.forEach(function (h) {
          var b = Math.floor(h[1] / idx.per_file);
          if (!(b in blocks) && count < most) { count++; blocks[b] = get("/api/v1/items/" + b + ".json"); }
        });
        var keys = Object.keys(blocks);
        return Promise.all(keys.map(function (b) { return blocks[b]; })).then(function (got) {
          var at = {}; keys.forEach(function (b, n) { at[b] = got[n]; });
          return list.map(function (h) {
            var b = Math.floor(h[1] / idx.per_file);
            return at[b] ? [h[0], at[b][h[1] - b * idx.per_file], h[2]] : null;
          }).filter(Boolean);
        });
      };
      if (!numbers.length) return load(hits.slice(0, SHOWN), SHOWN).then(function (list) { show(list, hits.length); });
      return load(hits, BLOCKS).then(function (list) {
        list = list.filter(function (h) {
          return numbers.every(function (n) {
            if (n === h[1][1] || n === h[1][1].replace("-", "")) { h[0] += 10; return true; }
            return h[1][1].indexOf(n + "-") === 0;
          });
        }).sort(function (x, y) { return y[0] - x[0]; });
        show(list.slice(0, SHOWN), list.length);
      });
    });
  }).catch(function () { box.textContent = "Paieška nepasiekiama. Pabandykite vėliau arba atsiverskite teisės aktų sąrašą."; });
  }
  function show(hits, n, advice) {
    box.textContent = "";
    var p = document.createElement("p"); p.className = "aka";
    p.textContent = (n ? "Rasta: " + n + (n > hits.length ? "; rodomi " + hits.length : "") + "." : "Nieko nerasta.") + (advice ? " " + advice : "");
    box.appendChild(p);
    var ul = document.createElement("ul"); ul.className = "toc hits";
    hits.forEach(function (h) {
      var link = document.createElement("a");
      link.href = h[1][3].replace(/^https?:\/\/[^\/]+/, "");  // on this copy of the site
      link.textContent = (h[2][3] || h[2][0]) + " " + h[1][4] + (h[1][1].indexOf("priedas") === 0 ? "" : " " + (h[2][2] || "str."));  // "6 priedas"
      var li = hit(link, h[1][2], h[2][1]);
      if (h[1][5] && h[1][5] !== "Galioja šiandien") {  // never show a result without its status
        var st = document.createElement("span"); st.className = "badge b-unknown"; st.textContent = h[1][5];
        li.appendChild(document.createTextNode(" ")); li.appendChild(st);
      }
      ul.appendChild(li);
    });
    box.appendChild(ul);
  }
})();
