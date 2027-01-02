# Rules the site follows

Each rule as it is in force today (2026-12-29), and the reason you need to judge it. Code comments cite rules by number (`D-010`), so the entries are in number order; the table below finds them by topic. A replaced rule keeps its number and names what replaced it. D-063 and D-082 are not in use.

| Topic | Rules |
|---|---|
| **What the site promises its readers** | [D-002](#d-002) the text is never changed · [D-005](#d-005) no keys, no registration · [D-007](#d-007), [D-080](#d-080), [D-102](#d-102) machine-written text · [D-010](#d-010) uncertain means flagged · [D-024](#d-024) the quality bar · [D-031](#d-031) no tracking · [D-061](#d-061) nothing between the reader and the text · [D-086](#d-086) support · [D-090](#d-090) when an explanation counts as checked · [D-092](#d-092) e-tar · [D-093](#d-093), [D-099](#d-099) links in the law's own words |
| Which text applies today | [D-009](#d-009), [D-010](#d-010), [D-011](#d-011), [D-016](#d-016), [D-020](#d-020), [D-023](#d-023), [D-026](#d-026), [D-057](#d-057), [D-058](#d-058), [D-067](#d-067), [D-074](#d-074), [D-097](#d-097), [D-108](#d-108) |
| Which acts are here | [D-003](#d-003), [D-008](#d-008), [D-013](#d-013), [D-015](#d-015), [D-033](#d-033), [D-034](#d-034), [D-038](#d-038), [D-042](#d-042), [D-046](#d-046), [D-048](#d-048), [D-060](#d-060), [D-071](#d-071), [D-072](#d-072), [D-073](#d-073), [D-074](#d-074), [D-076](#d-076) |
| Rules made of points, annexes | [D-025](#d-025), [D-027](#d-027), [D-033](#d-033), [D-043](#d-043), [D-052](#d-052), [D-053](#d-053), [D-069](#d-069), [D-103](#d-103), [D-104](#d-104) |
| EU law | [D-014](#d-014), [D-037](#d-037), [D-047](#d-047), [D-096](#d-096) |
| Past and coming versions | [D-029](#d-029), [D-030](#d-030), [D-040](#d-040), [D-078](#d-078), [D-085](#d-085), [D-105](#d-105), [D-110](#d-110) |
| Search, links, assistants | [D-001](#d-001), [D-028](#d-028), [D-035](#d-035), [D-036](#d-036), [D-044](#d-044), [D-049](#d-049), [D-067](#d-067), [D-068](#d-068), [D-075](#d-075), [D-093](#d-093), [D-098](#d-098), [D-101](#d-101), [D-102](#d-102), [D-106](#d-106), [D-107](#d-107), [D-109](#d-109), [D-115](#d-115) |
| Explanations | [D-007](#d-007), [D-080](#d-080), [D-083](#d-083), [D-087](#d-087), [D-089](#d-089), [D-090](#d-090) |
| Votes, other projects' findings | [D-054](#d-054), [D-059](#d-059), [D-077](#d-077), [D-081](#d-081) |
| Sources and how they are used | [D-004](#d-004), [D-019](#d-019), [D-039](#d-039), [D-041](#d-041), [D-056](#d-056), [D-084](#d-084), [D-092](#d-092) |
| Building, serving, publishing | [D-006](#d-006), [D-012](#d-012), [D-017](#d-017), [D-021](#d-021), [D-022](#d-022), [D-032](#d-032), [D-045](#d-045), [D-050](#d-050), [D-051](#d-051), [D-055](#d-055), [D-064](#d-064) to [D-066](#d-066), [D-070](#d-070), [D-079](#d-079), [D-094](#d-094), [D-095](#d-095), [D-112](#d-112), [D-113](#d-113), [D-116](#d-116) |
| Replaced | [D-018](#d-018), [D-062](#d-062), [D-091](#d-091) |

## Rules

### D-001
**One static, server-rendered HTML page per article is the product; MCP and REST come second.** The whole text is in the HTML, because many programs that read pages don't run scripts.

### D-002
**We never consolidate texts ourselves.** Pages show the consolidations prepared by the Seimas Chancellery, unchanged, and flag the amendments they don't include yet. Consolidating is specialist work, and its errors carry liability.

### D-003
**Only normative acts; no individual acts that name people** (citizenship, pardons, awards, appointments).

### D-004
**Nothing on the site is copied from e-tar.lt.** Its pages are not covered by the open data's CC BY 4.0 licence. When our data are old, the page says so. See also D-092.

### D-005
**No API keys and no registration.** Abuse is handled with rate limits at the network edge.

### D-006
**Production never depends on a personal computer.** The nightly work runs in GitHub Actions.

### D-007
**No text written by a language model on the pages, except in the labelled blocks of D-080 (explanations) and D-102 (signposts).** Sentences filled in from computed facts, with fixed wording, are not model-written.

### D-008
**Examples use the Labour Code (DK) and the Civil Code (CK).** The project is independent.

### D-009
**The main text source is the newest consolidation in the open data (`Dokumentas.tekstas_lt`).** It holds one version per act, often one that starts in the future: its header gives the period, a version already in force is shown as current and a future one as "Įsigalios". Every changed text is archived. When this table lags, D-058 applies.

### D-010
**Uncertain means flagged, never shown as current.** An article is "Galioja šiandien" only if both hold:
- every amendment in its notes, and in its headings' notes, is in force for it by today, with staged dates read from the amending law's own text;
- no law already in force is missing from the stored text.

Anything else is "Įsigalios …", "Gali būti pasenęs", "Neaišku, ar galioja" or "Neteko galios …", with a link to e-tar.lt. The requirement is 0 silent errors; the price is some unnecessary flags.

### D-011
**Amending laws adopted before 2020 are dated by the register's entry date**; their texts are not fetched, to keep the load on data.gov.lt low. That none of their parts starts later than today is an assumption.

### D-012
**Every build is `noindex` unless made with `--indexable`**, so a test deploy can't be indexed. Contents pages are split to at most 300 articles each.

### D-013
**The energy laws are in scope** like any other act.

### D-014
**Which EU acts a law implements is taken from the law's own annex** and from EU acts named in an article's text, linked by CELEX number. Nothing is inferred or matched by topic. An entry without a standard CELEX number is shown without a link; repealed entries are skipped.

### D-015
**The scope is generated from a seed list** (`scope/v1_seed.yaml` → `scope/v1.yaml`) by exact match against the register's metadata. Nothing is guessed: an ambiguous seed fails.

### D-016
**Today's text may come from an older official consolidation, never from our own edits.** When the stored text of an article isn't today's, an earlier official version is used only if the rules call the article current in it, and every law that the newer text lists and this one lacks takes effect after today. Today's text comes first, the future text stands word for word in its own section, and the word diff is collapsed.

### D-017
**JavaScript only adds behaviour.** Every word of law and every link is in the server-rendered HTML, because crawlers and assistants' fetchers don't run scripts. One shared `/app.js`, no framework.

### D-018
Replaced by D-019.

### D-019
**data.gov.lt is read through a small relay in the EU** (`worker/fetch-relay.js`), because it answers only European addresses and GitHub's runners are elsewhere. The relay forwards only read requests for the Chancellery's two datasets, only with a shared key, names itself, and passes the answer through unchanged.

### D-020
**The page, `data.json` and JSON-LD describe the same text.**
- A repealed article or act says "Neteko galios".
- Every page gives the day its labels are for and when the data were last checked, with a banner when the data are more than 2 days old.
- The list of new laws must reach back to the newest one already known, so an outage can't leave a gap.
- An act whose new text fails the checks keeps its last good text.
- Version dates that no known law explains are reported in `status.json`, not turned into labels.
- Validation results are published with their dates.

### D-021
**Pipeline security.** Actions are pinned by commit, no job keeps credentials in `.git`, and workflows have no permissions by default.

### D-022
**The code is MIT.** Data and legal texts come from the Chancellery's open data under CC BY 4.0, attributed on every page; legal acts themselves are not objects of copyright in Lithuania. How the code is published: D-055.

### D-023
**The register's notes inside an article are read, and conditions are not guessed.**
- A part with a later date gives "Įsigalios D" with a box; a conditional start, or two wordings side by side, gives "Neaišku, ar galioja".
- A date followed by a condition ("jeigu", "arba praėjus") is conditional. A law marked "neįsigaliojęs" with no date is not in force.
- Every article in force today has a page, if only one saying that its text isn't in the open data yet.
- Labels don't drift with the calendar: the search for amending laws starts from the day the stored version was first seen.
- A page says until when its label holds.

### D-024
**Quality policy: fail safe, measure, review on change.** Rules can't cover every drafting form, so a form they don't understand gives "Neaišku, ar galioja", never "Galioja šiandien". Past labels are compared with each new official consolidation (`src/ltlaw/ledger.py`). What is checked and how: [ACCURACY.md](ACCURACY.md).

The bar:
- a confidently wrong label is corrected as soon as it is found;
- all source text is shown;
- at most 5% unnecessary flags;
- data at most 2 days old, or a banner.

### D-025
**In rules made of points, the point is the unit**: a page per top-level point (`/ta/<TAR>/p/52/`), sub-points as anchors. Resolution numbers repeat every year, so amending acts are identified by number and date. A dated part that can't be placed makes the amendment unresolved. Images missing from the open data are said to be missing, with a link to e-tar.

### D-026
**Abbreviations are never coined.** An act is cited by an abbreviation only if one is in real use, otherwise by name; assistants would repeat an invented one. Also:
- a law adopted but not yet in force can be here, every article marked "Įsigalios D";
- a Constitutional Court ruling that a provision conflicts with the Constitution flags the article until the consolidation notes it, and the text is not changed;
- an act is not left out because the source lags: it is shown as the open data hold it, honestly labelled.

### D-027
**Each document approved by one resolution is its own act here**, with its own pages and point numbers. An amendment that names only another document of the resolution is ignored for this one; one that names none counts for all, which at worst costs an unnecessary flag.

### D-028
**Assistants get the same data through MCP and REST** (`/mcp`, `/api/…`), served from static files by a read-only Worker with no database. Every answer carries the status day, the unofficial-text notice and a link to e-tar.lt. Each build is checked by running the Worker's code against it.

### D-029
**A past date is answered only from the Chancellery's own consolidations**, since 2020. Days for which the open data hold none are said to be gaps, with the nearest versions and the e-tar link; for many acts mid-2025 to October 2026 is such a gap.

### D-030
**People get the same past versions at `/kaip-buvo/`**, under D-029's rules. These pages are not indexed: one address per date would be near-duplicates.

### D-031
**No cookies and no visitor tracking.** Usage is read only from the host's aggregate request counts, with no analytics script.

### D-032
**The site is served as a Cloudflare Worker's static assets.** The Worker's own code runs only for its paths (MCP, REST, dated pages) and for addresses that match no file.

### D-033
**Rules approved by ministers' orders are read like Government resolutions** (D-025, D-027), with the issuer taken from the register. Joint orders of several ministries are not supported.

### D-034
**The energy regulator's (VERT) decisions are included even when they address one company**, because the distribution grid is a monopoly and its prices bind every consumer. The register keeps old price decisions "in force", so `/vert/` labels them by the period in the title and by later decisions of the same series, and says when a status is only the register's. The price tables are annexes the open data lack: we link to them on e-tar.lt and don't copy them.

### D-035
**Definitions can be looked up directly** (`find_definition`, `/api/v1/definitions.json`): the term, its definition, act, article and label. Definitions borrowed by reference and the concept graph (`concepts.json`) are found by name matching and marked as candidates.

### D-036
**Assistants can read many articles in one call and follow references both ways** (`get_articles`, `related`). Only references written with the act's name are found, so the lists state what is cited and never guess; the answer says so. When no article has every word of a search, the closest ones come back with the missing word named.

### D-037
**EU acts come from EUR-Lex, in Lithuanian, article by article**: the newest consolidation that applies today, else the text in the Official Journal. The words are unchanged; consolidation markers are left out. Every article is compared word for word with EUR-Lex's, and any difference stops the update: the act keeps its previous text. An article that applies later is "Taikomas nuo D"; a later date that can't be tied to an article is a notice on the act. A directive's page says that it binds the Member States and lists the Lithuanian acts that name it.

### D-038
**Rules approved by heads of agencies are read like ministers' orders.** An act waits in `scope/queued_seed.yaml` until its text is fetched and checked.

### D-039
**Only texts whose revision changed at the source are fetched**, to keep the load low. How the rest are re-checked: D-056.

### D-040
**The change feeds say why a text changed**: a new official consolidation, another version now shown, or our own correction ("teisės akto tekstas nepasikeitė"). When the cause isn't known, none is claimed. Each area has its own feed.

### D-041
**Versions about to take effect are fetched in the 45 days before**, a few a night, because data.gov.lt limits the request rate and many versions start on the same day.

### D-042
**New acts are chosen by how often the acts already here cite them** (later also by D-060). Each goes through the same checks, and one that fails is held in `scope/queued_seed.yaml` with the reason. When an act's newest consolidation starts later than today, its page says so.

### D-043
**Annexes have pages and are searchable, but are labelled as not checked for today.** An annex names the consolidation it comes from: the one valid today when the open data have it.

### D-044
**Among equally good matches, search puts first the act the question is most likely about**: by the share of the question's words in the act's name and by how often other acts cite it. Changes are measured on a fixed set of questions (`bin/search_questions.json`). No synonym guessing, except the reviewed list of D-049.

### D-045
**Every build renders the whole site.** Labels change with the date and pages depend on each other, so one stale cached page could be a confidently wrong label. The day printed on each page is what a reader checks a label against.

### D-046
**Hygiene norms, building regulations and the EU acts our texts cite most are in scope.** Structural design rules whose formulas the open data lack are shown with each such line marked.

### D-047
**The EU converter shows footnotes and reads older EU texts.** Only footnotes that merely cite a source are left out at articles. An act that exists only in the older format is taken as adopted, and only when EUR-Lex lists no later consolidation: an older wording never stands in for today's.

### D-048
**Held acts are retried after a fix and join only when the checks pass.** Those that fail again stay queued with the reason.

### D-049
**Everyday words lead to the article through a reviewed list** (`scope/topics.yaml`), and such a result is marked `suggested`. Common names such as "GDPR" work too (`scope/names.yaml`). Plain lists, not embeddings, so an answer can be explained. `/pakeitimai/` shows what changed in the last 14 days.

### D-050
**A night on which a label changes always builds.** How often otherwise: D-079.

### D-051
**The site's files are split between several Workers by address**, because one version holds at most 100,000 files. Addresses don't change; `bin/split_site.py` makes the split and the build checks each part against the limits.

### D-052
**Rules approved by a resolution may be written in articles.** Then the unit is the article, not the point (`unit: straipsnis` in the seed).

### D-053
**In older rule sets a line such as "II. SĄVOKOS" is a chapter**, and one numbered from I again inside it is a section. Only headings are affected; point addresses and words are not.

### D-054
**Seimas votes are available to assistants** (`search_votes`, `get_vote`, `mp_votes`), from the Chancellery's open data, since the 2020 term. They are shown as they are: no scores, rankings or measures of loyalty, and each vote links to its lrs.lt record when the data have one. Every answer says what the data lack: factions, presence, and individual votes for consensus decisions and secret ballots.

### D-055
**The code is published as snapshots, one commit per publication.** Every snapshot is scanned first for local paths, mail addresses, credentials and private names, and a hit stops it. The working repository, with its history, stays private.

### D-056
**A night fetches what changed, amended Lithuanian acts first.** As a backstop, some unchanged texts are fetched in full every night, the longest unfetched first, and a text that differs under an unchanged revision is reported. The built site is not kept as an artifact once deployed.

### D-057
**An amending act named in a text but missing from our records is looked up by number and date.** It is kept only when exactly one record answers. Until then the article stays "Neaišku, ar galioja".

### D-058
**When the main table holds a version that has already ended, the act is built from the official consolidation valid today**, if the open data's other table has it. The usual rules (D-010) then label it.

### D-059
**An amending law shows the Seimas vote that adopted it, only when exactly one vote matches** its title and adoption day. A vote under the wrong law would be worse than none, so anything else shows nothing.

### D-060
**The site covers every sector.** Rule sets are chosen by how often they are amended: a set that changes often is one people and businesses work with. One-off, internal and closed-programme rules are left out.

### D-061
**The site is the product, for people and the assistants they use.** Free, with no account, sign-up, consent screen or pop-up, in plain HTML with open machine access. Nothing is put between a reader, or an assistant, and the text. The code is public so that every label can be checked and the rules reused.

### D-062
Replaced by D-079.

### D-064
**A third Worker serves part of the files** (D-051). More can be added the same way.

### D-065
**Every fetching step has a time limit**, so a slow source can't cancel a build. What is left undone is fetched the next night.

### D-066
**The build job may run 180 minutes**; it uses only the time it needs.

### D-067
**What cites an article is in its page's HTML, up to a limit**, because assistants don't run the script that loads the longer list. An older wording of a part, printed next to the newer one, is dropped once the change has taken effect.

### D-068
**Search words written by a language model are used only in the search index** (`scope/keywords/`). They are never shown as text, and a result found only through them says `via_keywords`: the article doesn't literally say it.

### D-069
**A long annex's chapters get pages of their own**, listed at its top; the annex's own page keeps the whole text.

### D-070
**Pages are rendered in parallel processes**, with the same result as in one.

### D-071
**The tax authority's (VMI) rules are in scope**, among them the filling rules of tax returns. An order that approves a form and its rules is shown as the rules.

### D-072
**Rules of Sodra, the fire and rescue department and the labour inspectorate are in scope**; their internal rules are not.

### D-073
**The business accounting standards (VAS) are in scope**, one act per standard. One that has been amended but never consolidated is shown in its original text, its points marked "Neaišku, ar galioja".

### D-074
**An act whose text today couldn't be compared with e-tar's may still join**, if the parser check passed. The gap is in our checking, not in the act. Its labels come from the rules alone, so without a consolidation every point is "Neaišku, ar galioja".

### D-075
**A reference carries what it is for** (exception, procedure, deadline, definition and so on), read from the words around it. Programs get these roles in `related`, with sanctions marked as low confidence. Observations about the texts ("Pastebėjimai") come only from written rules with fixed wording and links to the evidence.

### D-076
**Customs' and the transport agencies' rules are in scope**; their internal administration is not.

### D-077
**Two provisions that may contradict each other are given to programs only, as candidates**, with both quotes unchanged and the label "candidate, machine-found, not reviewed by a lawyer". None are shown on pages.

### D-078
**`what_changed` and `check_still_valid` compare official consolidations only.** A change on days the open data don't cover is given as a range, and dates outside the history are said to be outside it, never guessed.

### D-079
**The site is built every night, in the public repository**, from its `main`. The run logs are public, and every published change passes D-055's scan.

### D-080
**Machine-written explanations are allowed in one place: a separate, labelled block below the official text** (amends D-007; signposts have their own block, D-102). An explanation written once from everything the page holds, and checked, serves many readers better than one improvised for each.
- The official text is never changed or mixed with anything.
- "DI / AI – sugeneruota" is visible at the top of the block, not only on hover. A line says how and when it was written, which version of the article it explains and its review status; the JSON and MCP answers carry the same flags.
- It is written only from what the page holds, and every sentence links to its basis. Links and rulings are chosen by the computed layer, not by the model.
- Accuracy is measured claim by claim, by an auditor who did not see the writing. A block says that its accuracy is not established until the bar is met (98%: 149 claims with no error, or 313 with at most 2; what is measured: D-090).
- Never for articles that are flagged, repealed or not yet in force. No individual advice, no party names, no judgement that a ruling is outdated.
- A rewritten block gets a new date and stays labelled; it is never replaced silently.
- The method and the audit numbers are on the about page, and anyone can report an error without an account.

### D-081
**Other open projects' findings of drafting errors are shown with attribution and our own check.** The project must have an open licence, public code and data, a stated method and limits, and results we can check. Each finding shows the project's confidence tier, the date we read it, and whether our data confirm it. Projects without a licence are linked, not copied, and none of their code is run.

### D-083
**An explanation lives as long as the text it explains.** When the article changes or is repealed, the block disappears until it is rewritten and audited. An update keeps the audited sentences that the change doesn't touch, and every claim is audited again. The most-read acts come first.

### D-084
**When data.gov.lt didn't answer a night, the build runs again by day once it does**, checked every 2 hours. A daytime run can't hide a night that failed.

### D-085
**Coming changes have a page, `/pakeitimai/numatomi/`**, made from the same records as the labels. It says when the register's data were last checked; what was published later isn't in it. An article whose text stays the same in a new consolidation is said to stay the same.

### D-086
**Support is a voluntary donation through one plain link**: a line in the footer and a paragraph on the about page. No banner, widget, script or perks, and nothing in the API, MCP or `llms.txt`. It has no effect on texts or labels.

### D-087
**Each writing model has its own accuracy record, over every act.** Checked drafts that were not published count too. Two independent audits come before publication, and every finding is corrected and counted.

### D-088
**The results of the checks, act by act, are at `/apie/patikrinimai/`**, those with a finding first. The column "Neatitikimai" counts two things: a provision in force that had no page here, and a difference in presentation.

### D-089
**Provisions over 9,000 characters get a guide by part**: one or two sentences on the whole, then the parts in order, at most 30 sentences. A sentence gives a rule with all its conditions, or only names what the part is about. The same audits, record and label as the short explanations.

### D-090
**An explanation counts as checked only by its second, blind audit.** Its batch must have been audited in full, corrected and audited again by an auditor who has only the corrected text and the law. The second audits of its writer's texts together must support, with 95% confidence, that at least 98% of claims are right; until then the block says so. Each writing model is judged separately.
- The writer and the auditors are models of one maker, for part of the texts the same model, so they can miss the same thing. No lawyer has read the explanations.

### D-091
Replaced by D-092.

### D-092
**No program of ours requests a page from e-tar.lt.** Its `llms.txt` asks programs to use the open data instead. The validators read only pages fetched before 2026-12-22 and stop otherwise (`etar.FETCH`). Our pages keep linking to e-tar.lt. A change to the label rules is checked against the open data's own consolidations. `validation/` holds counts and provision numbers, no text from e-tar.

### D-093
**A link says why it matters, in the law's own sentence.** Under "Kur šis straipsnis minimas" each citing provision carries the sentence that names this one, word for word, at most about 320 characters, with cuts marked "…". Sentences that limit or forbid ("išskyrus", "netaikoma", "draudžiama") come first, and a citing provision that is not in force says so. We make no claim about what the sentence means: the order is by words.

### D-094
**These documents say what holds.** Each rule is stated as in force, with the reason needed to judge it. Known limits are public ([ACCURACY.md](ACCURACY.md)).

### D-095
**An article's page carries what belongs to that article.** Menus, long lists and repeated notices are kept to one link each. The label and its reason, the source and its dates, the link to the official text, the notice that ours is unofficial, and the error contact always stay.

### D-096
**A directive's deadline and the acts Lithuania reported are shown as the EU's own open data give them** (EUR-Lex's CELLAR), with the day they were read. Every deadline is shown when a directive has several; one from before Lithuania joined the EU (2004-05-01) says so. An act is linked by the register's code or document id, or, for a law, by its own Seimas number. An article whose newest change, or addition, was made by an act that also put directives into the annex names those directives and their deadlines; that is a fact about the amending act, not a claim that the article transposes them. We draw no conclusion about whether a directive has been transposed, in time or fully: where the source lists nothing, the page says only that this source has no reported acts.

### D-097
**A change is read from its own instructions, and a doubt covers only what the change can reach.** An act that a later act plainly repeals as a whole is shown as no longer in force from the stated day, even if the register has not been read since. An order that rewrites one chapter, or dates its items one by one, affects only those points. An act that starts on a day its own text states is shown as in force from that day, with a line saying how far the register's data reach, until those data pass the day (at most 14 days). Where the text leaves a doubt, the warning stays.

### D-098
**A search takes from the index only what it needs.** When data can't be read, the API answers 503 with `Retry-After` and says to try again.

### D-099
**A provision's page should answer by itself.** It says from when the act itself applies, if the register's day and the act's own text don't disagree; quotes, word for word, the short provisions of the same act that the text points to for an exception, a case or a condition; and quotes a term from the article that defines it. When a provision has no place in a coming new wording, the page names the provision there with the same or the nearest words, or says that none was found. Where a rule can't be sure, the page says nothing more than before.

### D-100
**A page's date in the sitemap is the day its words or status changed.** A change of design no longer marks every page as changed, and search engines are told only about pages where the law, its status or an explanation is new.

### D-101
**A whole question can be typed into the search.** Questions and long phrases are ranked by relevance: rare words weigh more, and long texts don't win by length. For some everyday words the law's own are searched too ("alga": "darbo užmokestis"), from a list kept by hand ([scope/everyday.yaml](../scope/everyday.yaml)); the answer names them. References ("DK 52") and short terms are searched exactly. People and programs get the same order. The search ranks, it doesn't judge: check that a text answers the question, and try the law's own words if none does. One request can bring the first results' texts as well (`read`).

### D-102
**A signpost says who should read on, and why.** On some pages a labelled block, "Kada skaityti dar", has up to three lines that name the reader's situation and the provision to open next; where the answer is short, such as a deadline, the line gives it. A language model wrote the lines from the texts of both provisions, and every claim was checked twice. A line is a pointer, not an answer. It is shown only while every provision it rests on has the same text and is in force. The API and MCP answers don't carry signposts.

### D-103
**A point that lost its raised digit and its dot in the source is a point of its own again**, when the numbers around it, or the amendment note after its text, prove it. Otherwise it stays where the source has it.

### D-104
**A reference shows its raised digit when only one reading exists.** The source prints point 66⁹ as "669"; the page prints 66⁹ if the act has that point and no point 669. The digits are characters, not markup, so copied text keeps them. The words themselves don't change (D-002).

### D-105
**A coming text is printed once.** Whole, when it is short or mostly new; otherwise only the paragraphs that change, with the words that go in brackets ("per [buvo: 5] 10 darbo dienų"), and a line saying that everything else stays as it is above. The JSON has the whole coming text.

### D-106
**An act's front page says what the act is about, in the act's own words.** The words come from its first provision ("Aprašas nustato …", "Šio įstatymo tikslas – …"), are quoted and linked, and are the page's description for search engines. When the first provision doesn't say, or isn't in force, nothing is shown. In rules made of points, which have no titles, the list shows the first words of each point.

### D-107
**A short provision's page carries what stands beside it.** Up to 400 characters of its own text: the provisions right before and after it, in the same chapter, are printed whole when they are as short. An abbreviation explained elsewhere in the act is spelled out with a link, only when the words' first letters match it and the act gives it one meaning.

### D-108
**A law the Seimas has adopted is announced before the register's data hold it.** The register's open data can be days behind; the Seimas's votes are published separately, and the title of an adopted law names the act and usually its articles. Those articles say that a law changing them has been adopted and that its text is not here yet, with a link to the vote; the act's front page and the page of coming changes list them. While the data keep up, the label stays. When they lag and a week has passed since the vote, "Galioja šiandien" becomes "Neaišku, ar galioja" on the articles the title names, or on the whole act when it names none. The notice goes away when the law arrives, or 20 days later if it doesn't.

### D-109
**An area's page and its page of changes name some of its provisions that are opened often.** Up to 25 an area, only those labelled "Galioja šiandien" on the day. It is a selection (`scope/picked.json`), not a ranking, and says nothing about a provision's importance.

### D-110
**An article carries the amending law's own rules on how its change applies.** An amending law's last article often says that a new wording doesn't apply to contracts already made or cases already begun, or that a right can be used only from a later day. The official consolidations leave those rules out. They are quoted word for word, with the law and its paragraph, on the articles they name; a rule about the whole amending law stands on every article it changes. Only laws, and only amendments of the last three years. Left out: a rule that can't be tied to an article or is longer than 1,500 characters, and the rules of a law that was itself amended after our copy was made.

### D-111
**A law that amends an amending law is read as such, whatever its title's form.** "… įstatymo Nr. XIII-3203 … 3 straipsnio pakeitimo įstatymas" changes article 3 of law XIII-3203, not article 3 of the act. Such a law stands on the articles that the amended law changes, and on none when it changes only that law's final provisions.

### D-112
**Public texts say what a reader needs to use the site or to judge it**: the source, what a label means, how it is established and checked, current results and known limits. Figures are given with their date, or computed when the site is built.

### D-113
**An act's pages from an earlier night are used again only when building them anew would give the same bytes.** With each act's pages the build keeps the list of everything they were made from: the act's texts, the amending acts, the labels of the provisions they link to, the dates the day was compared with. Every night the whole list is checked. If nothing on it has changed, the pages are published with the new day in them; otherwise the act is built anew. Every night some of the acts are also built both ways and compared; one difference, and every act is built anew.

### D-114
**An act is added only after it has been checked against the register's own open data.** Every line of its source text must be read, its numbering must go on without unexplained gaps, and its labels must agree with the register's list of amendments and its consolidations. An act that fails waits until a person has compared it with e-tar.lt; a sample of those that pass is compared by hand too.

### D-115
**The search page finds provisions without the search service too.** It then reads the service's own small files, a few for each query, so no file has to hold every provision. A number needs its act beside it ("DK 52").

### D-116
**One redirect rule serves every act.** An act's list of provisions (`/ta/<code>/str/`, `/ta/<code>/p/`) has no page of its own; its address leads to the act's page.

### D-118
**The two cautious labels say different things.** "Gali būti pasenęs": a change that already applies was not found in the text, and the page names it. "Neaišku, ar galioja": it can't be established whether the text applies, and the page says why. The page of changes lists what changed in the law by day and area; corrections of the site's own reading of a text are listed apart, because the law did not change.

### D-119
**Every act's text is read twice each night, by two separate programs.** The source has no marks for articles, points or chapters, so an unusual form could be taken for the text of the provision before it. The second reading checks that the numbering goes on, that no line is lost and that no heading or provision stands inside another. What the two readings don't agree on is listed in `status.json`.

### D-120
**An act replaced by newer rules that nobody repealed is "Neaišku, ar galioja".** The register can say "galioja" for an act whose issuer has long approved new rules on the same matter under the same name. Its page says since when the newer rules apply and that no repeal was found. "Neteko galios" is used only when a text states the repeal.
