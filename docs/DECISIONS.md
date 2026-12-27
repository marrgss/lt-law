# Rules the site follows

Each rule as it is in force today (2026-12-24), and the reason you need to judge it. Code comments cite rules by number (`D-010`), so the entries are in number order; the table below finds them by topic. A replaced rule keeps its number and names what replaced it. Two numbers are not in use here: D-063 (an experiment that is not part of the site) and D-082 (never used).

| Topic | Rules |
|---|---|
| **What the site promises its readers** | [D-002](#d-002) the text is never changed · [D-005](#d-005) no keys, no registration · [D-007](#d-007), [D-080](#d-080), [D-102](#d-102) machine-written text · [D-010](#d-010) uncertain means flagged · [D-024](#d-024) the quality bar · [D-031](#d-031) no tracking · [D-061](#d-061) nothing between the reader and the text · [D-086](#d-086) support · [D-088](#d-088) what "no known errors" covers · [D-090](#d-090) when an explanation counts as checked · [D-092](#d-092) e-tar · [D-093](#d-093), [D-099](#d-099) links in the law's own words |
| Which text applies today | [D-009](#d-009), [D-010](#d-010), [D-011](#d-011), [D-016](#d-016), [D-020](#d-020), [D-023](#d-023), [D-026](#d-026), [D-057](#d-057), [D-058](#d-058), [D-067](#d-067), [D-074](#d-074), [D-097](#d-097), [D-108](#d-108) |
| Which acts are here | [D-003](#d-003), [D-008](#d-008), [D-013](#d-013), [D-015](#d-015), [D-033](#d-033), [D-034](#d-034), [D-038](#d-038), [D-042](#d-042), [D-046](#d-046), [D-048](#d-048), [D-060](#d-060), [D-071](#d-071), [D-072](#d-072), [D-073](#d-073), [D-074](#d-074), [D-076](#d-076) |
| Rules made of points, annexes | [D-025](#d-025), [D-027](#d-027), [D-033](#d-033), [D-043](#d-043), [D-052](#d-052), [D-053](#d-053), [D-069](#d-069), [D-103](#d-103), [D-104](#d-104) |
| EU law | [D-014](#d-014), [D-037](#d-037), [D-047](#d-047), [D-096](#d-096) |
| Past and coming versions | [D-029](#d-029), [D-030](#d-030), [D-040](#d-040), [D-078](#d-078), [D-085](#d-085), [D-105](#d-105), [D-110](#d-110) |
| Search, links, assistants | [D-001](#d-001), [D-028](#d-028), [D-035](#d-035), [D-036](#d-036), [D-044](#d-044), [D-049](#d-049), [D-067](#d-067), [D-068](#d-068), [D-075](#d-075), [D-093](#d-093), [D-098](#d-098), [D-101](#d-101), [D-102](#d-102), [D-106](#d-106), [D-107](#d-107) |
| Explanations | [D-007](#d-007), [D-080](#d-080), [D-083](#d-083), [D-087](#d-087), [D-089](#d-089), [D-090](#d-090) |
| Votes, other projects' findings | [D-054](#d-054), [D-059](#d-059), [D-077](#d-077), [D-081](#d-081) |
| Sources and how they are used | [D-004](#d-004), [D-019](#d-019), [D-039](#d-039), [D-041](#d-041), [D-056](#d-056), [D-084](#d-084), [D-092](#d-092) |
| Building, serving, publishing | [D-006](#d-006), [D-012](#d-012), [D-017](#d-017), [D-021](#d-021), [D-022](#d-022), [D-032](#d-032), [D-045](#d-045), [D-050](#d-050), [D-051](#d-051), [D-055](#d-055), [D-064](#d-064) to [D-066](#d-066), [D-070](#d-070), [D-079](#d-079), [D-094](#d-094), [D-095](#d-095) |
| Replaced | [D-018](#d-018), [D-062](#d-062), [D-091](#d-091) |

## Rules

### D-001
**One static, server-rendered HTML page per article is the product; MCP and REST come second.** Assistants reach the web by searching and then fetching a page, and their fetchers don't run scripts. An MCP server helps only those who install it.

### D-002
**We never consolidate texts ourselves.** Pages show the consolidations prepared by the Seimas Chancellery, unchanged, and flag the amendments they don't include yet. Consolidating is slow, specialist work (the UK needed a decade and paid editors to clear its backlog), and errors carry liability.

### D-003
**Only normative acts; no individual acts that name people** (citizenship, pardons, awards, appointments). The first version had about 30 codes and laws, so that every parse could be checked; that size limit was replaced by D-042 and D-060.

### D-004
**Nothing on the site is copied from e-tar.lt.** Its pages are not covered by the open data's CC BY 4.0 licence, and a database right is separate from copyright. When our data are old, the page says so instead. The original also allowed polite fetching of a few acts; D-092 ended that.

### D-005
**No API keys and no registration, ever.** Keys would contradict the project's purpose. Abuse is handled with rate limits at the network edge and with bulk files (one file per act today; a single dump of everything is not built yet).

### D-006
**Production never depends on a personal computer.** The nightly work runs in GitHub Actions. A personal computer is used only for one-off preparation and experiments.

### D-007
**No text written by a language model on the pages, except in the labelled blocks of D-080 (explanations) and D-102 (signposts).** The reasons were liability and the quality of model output in Lithuanian legal language. Models may help offline (D-068). Sentences filled in from computed facts, with fixed wording, are not model-written.

### D-008
**Examples use the Labour Code (DK) and the Civil Code (CK)**, the codes people ask about most. The project is independent and personal.

### D-009
**The main text source is the newest consolidation in the open data (`Dokumentas.tekstas_lt`).** It holds one version per act, often one that starts in the future: its header gives the period, a version already in force is shown as current and a future one as "Įsigalios". Every changed text is archived, which builds our own version history. When this table lags, D-058 applies. Evidence: [research note](../research/2026-10-18_dokumentas_holds_consolidations.md).

### D-010
**Uncertain means flagged, never shown as current.** An article is "Galioja šiandien" only if both hold:
- every amendment in its notes, and in its headings' notes, is in force for it by today, with staged dates read from the amending law's own text;
- no law already in force is missing from the stored text.

Anything else is "Įsigalios …", "Gali būti pasenęs", "Nepatikrinta" (shown as "Neaišku, ar galioja") or "Neteko galios …", with a link to e-tar.lt. The requirement is 0 silent errors; the price is some unnecessary flags.

### D-011
**Amending laws adopted before 2020 are dated by the register's entry date**; their texts are not fetched, to keep the load on data.gov.lt low. That none of their parts starts later than today is an assumption. The checks against e-tar found no error from it; it is revisited if one appears.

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
Replaced by D-019: data.gov.lt turned out to refuse requests from outside Europe, not GitHub as such.

### D-019
**data.gov.lt is read through a small relay** (`worker/fetch-relay.js`, pinned to Stockholm), because it refuses non-European traffic and GitHub's runners are in the US. The relay forwards only read requests for the Chancellery's two datasets, only with a shared key, names itself, and passes the answer through unchanged. If data.gov.lt's operators object, we stop and ask them for access.

### D-020
**The page, `data.json` and JSON-LD describe the same text.**
- A repealed article or act says "Neteko galios".
- Every page gives the day its labels are for and when the data were last checked, with a banner when the data are more than 2 days old.
- The list of new laws must reach back to the newest one already known, so an outage can't leave a gap.
- An act whose new text fails the checks keeps its last good text.
- Version dates that no known law explains are reported in `status.json`, not turned into labels.
- Validation results are published with their dates.

### D-021
**Pipeline security.** Actions are pinned by commit SHA, no job keeps credentials in `.git`, and workflows have no permissions by default. npm code runs only from a lockfile, in jobs with read-only repository access. A keepalive job stops GitHub from switching the schedule off.

### D-022
**The code is MIT.** Data and legal texts come from the Chancellery's open data under CC BY 4.0, attributed on every page; legal acts themselves are not objects of copyright in Lithuania. The working history, working notes and correspondence stay unpublished. How the code is published: D-055.

### D-023
**Accuracy is improved in recorded rounds**, listed in [ACCURACY.md](ACCURACY.md). Rules adopted in the first:
- The register's notes inside an article are read: a part with a later date gives "Įsigalios D" with a box; a conditional start, or two wordings side by side, gives "Nepatikrinta".
- A date followed by a condition ("jeigu", "arba praėjus") is conditional. A law marked "neįsigaliojęs" with no date is not in force.
- Every article in force today has a page, if only one saying that its text isn't in the open data yet.
- Labels don't drift with the calendar: the search for amending laws starts from the day the stored version was first seen.
- A page says until when its label holds.

### D-024
**Quality policy: fail safe, measure, review on change.** Rules can't cover every drafting form, so a form they don't understand gives "Nepatikrinta", never "Galioja šiandien". Labels are measured against an answer key: past labels are compared with each new official consolidation (`src/ltlaw/ledger.py`), and until 2026-12-22 today's were compared with e-tar (D-092). Every build checks that every source line is shown, every article in force has a page, and HTML and JSON-LD agree.

The bar, also on the site's about page:
- no known confidently wrong label, and each one found is fixed within days (for missing texts, see D-088);
- all source text shown;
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
**A past date is answered only from the Chancellery's own consolidations**, since 2020. Days for which the open data hold none are said to be gaps, with the nearest versions and the e-tar link; mid-2025 to October 2026 is such a gap for many acts.

### D-030
**People get the same past versions at `/kaip-buvo/`**, under D-029's rules. These pages are not indexed, since one address per date would flood search engines with near-duplicates.

### D-031
**The site is public for everyone, since 2026-10-23.** No cookies and no visitor tracking: usage is read only from the host's aggregate request counts, with no analytics script.

### D-032
**The site is served as a Cloudflare Worker's static assets**, because the earlier host allowed 20,000 files. The Worker's own code runs only for its paths (MCP, REST, dated pages) and for addresses that match no file.

### D-033
**Rules approved by ministers' orders are read like Government resolutions** (D-025, D-027), with the issuer taken from the register. Joint orders of several ministries are not supported. Energy was covered first; only public law from the register is used.

### D-034
**The energy regulator's (VERT) decisions are included even when they address one company**, because the distribution grid is a monopoly and its prices bind every consumer. The register keeps old price decisions "in force", so `/vert/` labels them by the period in the title and by later decisions of the same series, and says when a status is only the register's. The price tables are annexes the open data lack: we link to them on e-tar.lt and don't copy them.

### D-035
**Definitions can be looked up directly** (`find_definition`, `/api/v1/definitions.json`): the term, its definition, act, article and label. Definitions borrowed by reference and the concept graph (`concepts.json`) are found by name matching and marked as candidates.

### D-036
**Assistants can read many articles in one call and follow references both ways** (`get_articles`, `related`). Only references written with the act's name are found, so the lists state what is cited and never guess; the answer says so. When no article has every word of a search, the closest ones come back with the missing word named.

### D-037
**EU acts come from EUR-Lex, in Lithuanian, article by article**: the newest consolidation that applies today, else the text in the Official Journal. The words are unchanged; consolidation markers are left out. Every article is compared word for word with EUR-Lex's, and any difference stops the update: the act keeps its previous text. An article that applies later is "Taikomas nuo D"; a later date that can't be tied to an article is a notice on the act. A directive's page says that it binds the Member States and lists the Lithuanian acts that name it.

### D-038
**Rules approved by heads of agencies are read like ministers' orders.** The first were for construction, cyber security, data protection and electricity networks. An act waits in `scope/queued_seed.yaml` until its text is fetched and checked.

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
**Hygiene norms, building regulations and the EU acts our texts cite most were added.** Structural design rules whose formulas the open data lack are shown with each such line marked, not held back.

### D-047
**The EU converter shows footnotes and reads older EU texts.** Only footnotes that merely cite a source are left out at articles. An act that exists only in the older format is taken as adopted, and only when EUR-Lex lists no later consolidation: an older wording never stands in for today's.

### D-048
**Held acts are retried after a fix and join only when the checks pass.** Those that fail again stay queued with the reason.

### D-049
**Everyday words lead to the article through a reviewed list** (`scope/topics.yaml`), and such a result is marked `suggested`. Common names such as "GDPR" work too (`scope/names.yaml`). Plain lists, not embeddings, so an answer can be explained. `/pakeitimai/` shows what changed in the last 14 days.

### D-050
**A night on which a label changes always builds.** The "every second day" pace that came with it was replaced by D-062, then D-079.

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
**The site is the product, for people and the assistants they use.** Free, with no account, sign-up, consent screen or pop-up, in plain HTML with open machine access. Anything that would put a step between a reader, or an assistant, and the text is out, including any way to support the project. The code is public so that every label can be checked and the rules reused; it is not a kit for an institution to install. If the official sources offer the same, the site will point there and retire.

### D-062
Replaced by D-079: a build at least every third day, now every night. The site's own texts still promise only the third day.

### D-064
**A third Worker serves part of the files** (D-051). More can be added the same way.

### D-065
**Every fetching step has a time limit**, so a slow source can't cancel a build. What is left undone is fetched the next night.

### D-066
**The build job may run 120 minutes**; it uses only the time it needs.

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
**The business accounting standards (VAS) are in scope**, one act per standard. One that was never consolidated is shown in its original text, its points marked "Neaišku, ar galioja".

### D-074
**An act whose text today couldn't be compared with e-tar's may still join**, if the parser check passed. The gap is in our checking, not in the act. Its labels come from the rules alone, so without a consolidation every point is "Neaišku, ar galioja".

### D-075
**A reference carries what it is for** (exception, procedure, deadline, definition and so on), read from the words around it. Assistants get these roles in `related`, with sanctions marked as low confidence; pages only after a hand check of the role reaches 95%. Observations about the texts ("Pastebėjimai") come only from written rules with fixed wording and links to the evidence.

### D-076
**Customs' and the transport agencies' rules are in scope**; their internal administration is not.

### D-077
**A model may propose that two provisions contradict each other only as a candidate.** Candidates are for assistants only, with both quotes unchanged and the label "candidate, machine-found, not reviewed by a lawyer"; none go on pages unless a hand check of at least 50 finds 95% of them right.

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
**Support is by donation, not by grant, through one plain link**: a line in the footer and a paragraph on the about page. No banner, widget, script or perks. Nothing in the API, MCP or `llms.txt`: assistants are not asked to pass on requests for money. Grants pay for milestones promised in advance; this project follows what its readers turn out to need.

### D-087
**Each writing model has its own accuracy record, over every act.** Checked drafts that were not published count too (`explanations/unpublished/`), so dropping a bad batch can't improve a figure. Two independent audits come before publication, and every finding is corrected and counted.

### D-088
**The results of the checks, act by act, are at `/apie/patikrinimai/`**, those with a finding first. The column "Neatitikimai" counts two things: a provision in force that had no page here, and a difference in presentation. The quality bar does not claim that no missing text is known, because a new provision shows only once the open data have it.

### D-089
**Provisions over 9,000 characters get a guide by part**: one or two sentences on the whole, then the parts in order, at most 30 sentences. A sentence gives a rule with all its conditions, or only names what the part is about. The same audits, record and label as the short explanations.

### D-090
**An explanation counts as checked only by its second, blind audit.** Its batch must have been audited in full, corrected and audited again by an auditor who has only the corrected text and the law. The second audits of its writer's texts together must support, with 95% confidence, that at least 98% of claims are right. Each writing model is judged separately.
- This relaxed D-080's bar, which judged drafts before correction, after the numbers were seen. The about page says so and still prints the drafts' errors.
- On 2026-12-22 one writer met it (1,033 claims, 7 errors, bound 98.7%) and one did not (770 and 10, bound 97.8%); the second one's texts keep saying so.
- The writer and the auditors are models of one maker, for part of the texts the same model, so they can miss the same thing. No lawyer has read the explanations.

### D-091
Replaced by D-092 on the day it was written. It allowed slow, hand-started reading of e-tar pages for checking.

### D-092
**No program of ours requests a page from e-tar.lt.** Its `llms.txt` asks programs not to browse the portal and to use the open data instead. The validators read only pages fetched before 2026-12-22 and stop otherwise (`etar.FETCH`). People can open e-tar as before, and our pages keep linking to it.
- The cost: e-tar was our answer key. The last full comparison is of 2026-12-22, with every Lithuanian act checked at least once since 12-13. Until there is another key, a change to the label rules is checked against the open data's own consolidations and by opening single pages by hand.
- Nothing read from e-tar was published: `validation/` holds counts and provision numbers.

### D-093
**A link says why it matters, in the law's own sentence.** Under "Kur šis straipsnis minimas" each citing provision carries the sentence that names this one, word for word, at most about 320 characters, with cuts marked "…". Sentences that limit or forbid ("išskyrus", "netaikoma", "draudžiama") come first, and a citing provision that is not in force says so. We make no claim about what the sentence means: the order is by words.

### D-094
**These documents say what holds, not how we got there.** Each rule is stated as in force, with the reason you need to judge it; plans and working notes are kept apart. Known errors and limits stay public in full ([ACCURACY.md](ACCURACY.md)).

### D-095
**An article's page carries what belongs to that article.** Assistants read pages as text and pay for every word, so menus, long lists and repeated notices are kept to one link each. The label and its reason, the source and its dates, the link to the official text, the notice that ours is unofficial, and the error contact always stay.

### D-096
**A directive's deadline and the acts Lithuania reported are shown as the EU's own open data give them** (EUR-Lex's CELLAR), with the day they were read. Every deadline is shown when a directive has several; one from before Lithuania joined the EU (2004-05-01) says so. An act is linked by the register's code or document id, or, for a law, by its own Seimas number. An article whose newest change, or addition, was made by an act that also put directives into the annex names those directives and their deadlines; that is a fact about the amending act, not a claim that the article transposes them. We draw no conclusion about whether a directive has been transposed, in time or fully: where the source lists nothing, the page says only that this source has no reported acts.

### D-097
**A change is read from its own instructions, and a doubt covers only what the change can reach.** An act that a later act plainly repeals as a whole is shown as no longer in force from the stated day, even if the register has not been read since. An order that rewrites one chapter, or dates its items one by one, affects only those points. An act that starts on a day its own text states is shown as in force from that day, with a line saying how far the register's data reach, until those data pass the day (at most 14 days). Where the text leaves a doubt, the warning stays.

### D-098
**A search takes from the index only what it needs.** Long questions used to parse megabytes of index and could end in an error. The build now also writes the acts' names and the definitions in forms the search can read a line at a time. The results are the same. When data can't be read, the API answers 503 with `Retry-After` and says to try again.

### D-099
**A provision's page should answer by itself.** It says from when the act itself applies, if the register's day and the act's own text don't disagree; quotes, word for word, the short provisions of the same act that the text points to for an exception, a case or a condition; and quotes a term from the article that defines it. When a provision has no place in a coming new wording, the page names the provision there with the same or the nearest words, or says that none was found. Where a rule can't be sure, the page says nothing more than before.

### D-100
**A page's date in the sitemap is the day its words or status changed.** A change of design no longer marks every page as changed, and search engines are told only about pages where the law, its status or an explanation is new.

### D-101
**A whole question can be typed into the search.** "Kas gresia už vairavimą neturint teisių?" has words that no single article holds together, so questions and long phrases are ranked by relevance: rare words weigh more, and long texts don't win by length. For some everyday words the law's own are searched too ("alga": "darbo užmokestis"), from a list we keep by hand ([scope/everyday.yaml](../scope/everyday.yaml)); the answer names them. References ("DK 52") and short terms are searched as before. People and programs get the same order. The search ranks, it doesn't judge: for many questions the right article is not among the first, so check that a text answers the question, and try the law's own words if none does. One request can bring the first results' texts as well (`read`).

### D-102
**A signpost says who should read on, and why.** A bare link shows a path, not a reason to take it. On some of the most-read pages a labelled block, "Kada skaityti dar", has up to three lines that name the reader's situation and the provision to open next; where the answer is short, such as a deadline, the line gives it. A language model wrote the lines from the texts of both provisions. Every claim was checked twice, the second time by a checker who saw only the corrected lines, and what was found was corrected; the numbers are on the about page. They fall just short of D-090's bar, so a line is a pointer, not an answer. It is shown only while every provision it rests on has the same text and is in force. The API and MCP answers don't carry signposts. Whether they help is being tested: on pairs of pages drawn by lot, one page of each pair doesn't show its lines ([signposts/](../signposts)).

### D-103
**A point that lost its raised digit and its dot in the source is a point of its own again**, when the numbers around it, or the amendment note after its text, prove it. Otherwise it stays where the source has it.

### D-104
**A reference shows its raised digit when only one reading exists.** The source prints point 66⁹ as "669"; the page prints 66⁹ if the act has that point and no point 669. The digits are characters, not markup, so copied text keeps them. The words themselves don't change (D-002).

### D-105
**A coming text is printed once.** Whole, when it is short or mostly new; otherwise only the paragraphs that change, with the words that go in brackets ("per [buvo: 5] 10 darbo dienų"), and a line saying that everything else stays as it is above. The JSON has the whole coming text.

### D-106
**An act's front page says what the act is about, in the act's own words.** The words come from its first provision ("Aprašas nustato …", "Šio įstatymo tikslas – …"), are quoted and linked, and are given to search engines as the page's description. When the first provision doesn't say, or isn't in force, nothing is shown. In rules made of points, which have no titles, the list shows up to 140 characters of each point, 88 when the list is very long. Assistants entering an act this way choose from it what to open; most of their reads go straight to a provision's own page.

### D-107
**A short provision's page carries what stands beside it.** Up to 400 characters of its own text: the provisions right before and after it, in the same chapter, are printed whole when they are as short. An abbreviation explained elsewhere in the act is spelled out with a link, only when the words' first letters match it and the act gives it one meaning.

### D-108
**A law the Seimas has adopted is announced before the register's data hold it.** The register's open data can be days behind, and laws that change on 1 January are adopted shortly before it. The Seimas's votes are published separately, and the title of an adopted law names the act and usually its articles. So those articles say that a law changing them has been adopted and that its text is not here yet, with a link to the vote; the act's front page and the page of coming changes list them. While the data keep up, the label stays: a law not in them is not published, so it is not in force. When they lag and a week has passed since the vote, "Galioja šiandien" becomes "Neaišku, ar galioja" on the articles the title names, or on the whole act when it names none. The notice goes away when the law arrives, or 20 days later if it never does (a veto). Measured on 3,000 past votes: for 1.6% of the days and acts a law never came; one law in ten was in force within a week of the vote; of those adopted on 10–31 December, 59% were in force on 1 January.

### D-110
**An article carries the amending law's own rules on how its change applies.** An amending law's last article often says that a new wording doesn't apply to contracts already made, cases already begun or goods already bought, or that a right can be used only from a later day. The official consolidations leave those rules out, so the article's text alone can lead to a wrong answer: from 2027-01-01 Labour Code article 148 lets a worker ask for pay figures, and only article 23(9) of law XV-969 says that employers start giving them once the social insurance fund has sent them. The rules are quoted word for word, with the law and its paragraph, on the articles they name; a rule about the whole amending law stands on every article it changes. Only amendments of the last three years, and only laws. Left out: a rule that can't be tied to an article or is longer than 1,500 characters, and the rules of a law that was itself amended after our copy was made. The missing raised digits of article numbers are restored when the act leaves one reading.

### D-111
**A law that amends an amending law is read as such, whatever its title's form.** "… 23 ir 54 straipsnių pakeitimo įstatymo Nr. XIII-3203 … 3 straipsnio pakeitimo įstatymas" changes article 3 of law XIII-3203, not article 3 of the act. Titles with longer lists or a repeal were read as the act's own articles, which announced a change on 1 January 2027 that isn't coming and marked another article as possibly out of date. Such a law now stands on the articles that the amended law changes; on none when it changes only that law's final provisions, or repeals a change that our copy no longer holds.
