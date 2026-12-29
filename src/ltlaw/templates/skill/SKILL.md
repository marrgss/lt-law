---
name: lithuanian-law-research
description: Research Lithuanian law (codes, laws, Government and ministers' rules, the energy regulator's decisions) and the EU law that applies in Lithuania (GDPR, NIS2, AI Act, Data Act and more, in Lithuanian) through the unofficial article-by-article mirror atviri-teises-aktai.lt, with a status label for every article. Use when a question needs what Lithuanian legal acts say, which article applies today, what a term means legally, or which rules and decisions apply an article of a law.
---

# Lithuanian law research (atviri-teises-aktai.lt)

The site mirrors the Seimas Chancellery's open data: the text of each article unchanged, and a label saying whether it applies today. It is unofficial: the official publication is e-tar.lt. Everything below works without a key, through the MCP server `{{BASE}}/mcp` or the REST API `{{BASE}}/api`.

**The short way.** For one question, one request: `search_law` with the question in Lithuanian, as people ask it, and `read: 3` (`{{BASE}}/api/search?q=…&read=3&limit=5`) returns the best articles with their texts and labels. If a text answers it, cite it and stop; if none does, go on with the recipe below.

## The tools

| Need | MCP tool | REST |
|---|---|---|
| Find articles by a question, words or a reference ("DK 52"), and read the first ones in the same answer | `search_law` (`read: 3`) | `/api/search?q=…[&read=3][&limit=5]` |
| Read one article, one part, or the text on a past date | `get_article` | `/api/article?act=…&n=…[&part=…][&date=…]` |
| Read many at once (up to 20) | `get_articles` | `/api/articles?ref=…&ref=…` |
| What an article cites, and what cites it (other acts, rules, regulator decisions) | `related` | `/api/related?act=…&article=…` |
| Where a term is legally defined, in every act | `find_definition` | `/api/definition?term=…[&act=…]` |
| What changed in an act (or one article) between two dates since 2020 | `what_changed` | `/api/what-changed?act=…&from=…[&to=…][&article=…]` |
| Is the text an article had on a past date still today's? If not, when did it change? | `check_still_valid` | `/api/still-valid?act=…&article=…&date=…[&part=…]` |
| How the Seimas voted since 2020: votes by a draft, law or words, one vote with every MP's choice, one MP's votes | `search_votes`, `get_vote`, `mp_votes` | – |
| The acts, an act's contents, coming changes | `list_acts`, `get_act_contents`, `upcoming_changes` | `/api/acts`, `/api/contents`, `/api/upcoming` |

## A research recipe

1. **Search in Lithuanian: first the question itself, then the law's own words.** A question, or a longer phrase that few articles hold whole, is ranked by relevance: rare words weigh more, and the law's words for some everyday ones are searched too (the `hint` names them; `lacks_words` says what a result lacks). It finds the right article far from always: if no text answers the question, reword it in the law's own terms. Two or three words are an exact search: each word of 4+ letters must occur; inflection is handled by word stems ("telefono numeris" also finds "telefono numerį"); if no article has them all, you get those with all but one (`lacks_word`): a sign to reword. A result marked `via_keywords` was found through search words for the situations it governs, not words of its text: read it to see whether it applies. A hint that the words "lie apart" (no title or part has them all) is the same sign: the law may use another term ("ankstyvasis perspėjimas", not "įspėjimas"). Try two or three wordings (synonyms, the formal term) rather than one long query; one call takes up to three, separated by "|" ("telefono numeris | kontaktiniai duomenys"). Name the act when you know it ("EEĮ vartotojas"). The first results show the part where the words are (`part`, `snippet`): read only what looks relevant.
2. **Pin down the terms.** `find_definition` returns every act that defines a word; the meanings differ between acts. Pass `act` to get the one that governs your case; an act that borrows another act's definitions says so (`by_reference`).
3. **Read in batches.** `search_law` with `read: 3` returns the top articles' texts in the same answer (each up to 12,000 characters; `next_offset` says where a longer one goes on). Otherwise collect the article references from the searches and read them with one `get_articles` call. Ask for one part (`"EEĮ 2 str. 15 d."`) when a long article (definitions!) is not needed whole.
4. **Follow the references both ways.** `related` on the key articles: the acts adopted under them (`implementing_acts`: Government and ministers' rules whose preamble names the article as legal basis, often where the practical answer is), the law articles they rely on (`cites`), and the rules, other laws and energy regulator (VERT) decisions that apply them (`cited_by_*`). The lists hold references written with the act's name; one worded otherwise is not listed, so a search is still worth it. On an article's web page the same list is under "Kur šis straipsnis minimas" (other acts first).
5. **Read around the article.** Most of what an expert adds is not linked from the text at all: the definitions article, and the articles next to it in the same chapter (on the tax laws' official commentaries, links reach under a third of the provisions the commentary cites). `get_act_contents` shows the chapter; read the neighbours whose titles fit the question.
6. **Check every label before relying on a text.** "Galioja šiandien" = applies today; "Įsigalios D" = adopted, applies from D; "Gali būti pasenęs" = an amendment in force is not in this text yet; "Neaišku, ar galioja" = could not be established; "Neteko galios" = repealed. Anything but the first: say so and point to e-tar.lt. `label_valid_until` and `future` tell when the text changes.
7. **Past situations:** `get_article(date=YYYY-MM-DD)` gives the official consolidation in force that day (since 2020). `check_still_valid` says whether the text a contract, decision or older answer relied on still reads the same today (`same`, `changed` with the days it changed, or `not_in_history`); `what_changed` lists every article of an act whose text differs between two dates. Both use only the Chancellery's consolidations: days the open data have none for are said so (`between`, `not_in_history`), never guessed.
8. **Cite** as the site gives it (`cite`), with the article URL, and say the official text is on e-tar.lt.

## Good to know

- Acts are named by abbreviation ("DK", "CK", "EEĮ", "KET", "BDAR"), key, TAR code, CELEX number ("32016R0679") or name ("darbo kodeksas").
- EU law is here too, in Lithuanian from EUR-Lex: GDPR (BDAR), NIS2 and its implementing regulation, the AI Act, the Data Act, the Cyber Resilience Act, eIDAS, the electricity market regulation and directive, the electricity cyber security network code and the metering-data regulation. "Taikomas nuo D" on an EU article: the act is in force, that article applies from D. A directive binds the Member States: read the Lithuanian act that transposes it (its page lists them; `related` shows the Lithuanian articles citing an EU article).
- Rules approved by the Government, a minister or the regulator are made of points: "KET 3.2" is point 3, sub-point 3.2.
- Every answer carries `status_day` and `data_checked`: the labels are recomputed every night; `status_day` is the day they are for.
- The regulator's price tables are annexes on e-tar.lt only; the decisions here link to them.
- For official statistics and other Lithuanian open data, use the Lithuanian Data Portal's own MCP server (https://api.dataportal.gov.lt/mcp, no key). Its legal-register documents are the texts as published (an amending order, a code as adopted), not the consolidated text in force: for that, use this site.
