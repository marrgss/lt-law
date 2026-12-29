# Accuracy

What a page promises, how that is checked, and what the checks can't show. The current figures, with their dates, are on the site: [summary](https://atviri-teises-aktai.lt/apie/), [act by act](https://atviri-teises-aktai.lt/apie/patikrinimai/). The data behind them are in [`validation/`](../validation/) and in [`/status.json`](https://atviri-teises-aktai.lt/status.json). The rules (D-xxx) are in [DECISIONS.md](DECISIONS.md).

## What a page promises
1. The text is the Seimas Chancellery's consolidation (for EU acts, EUR-Lex's), unchanged.
2. The label says whether that text applies on the day printed on the page. What can't be established is "Neaišku, ar galioja", never "Galioja šiandien" (D-010).
3. The page says when its data were last checked.

An unnecessary warning on a text that does apply is accepted as the cost of the second promise; the aim is at most 5% of provisions.

## How it is checked
| Check | What it compares | When |
|---|---|---|
| Same version | our text of an act with e-tar.lt's text of the same version | until 2026-12-22 (D-092) |
| In force today | each "Galioja šiandien" with the text in force on e-tar.lt that day; a provision in force without a page counts as an error | until 2026-12-22 (D-092) |
| Past consolidations | the label rules, given only the laws published by each past day, with the official consolidations of 2023–2025 | last on 2026-10-23 |
| Past labels | the labels shown on earlier days with each new official consolidation, once it is published | every night |
| Completeness | every line of the source is shown on some page | every night |
| EU acts | every article, word for word, with EUR-Lex | whenever an act is fetched |
| Consistency | a page's HTML and JSON-LD give the same label and dates | every night |

If a nightly check fails, the site isn't updated; an act whose new text fails keeps its last good text, and `status.json` says so.

## Known limits
**The source**
- An act published after the open data's last update is not visible to the rules. Each page's footer gives the newest publication the data hold, and a page says so when the data lag. Laws already adopted by the Seimas are announced from the voting data (D-108); resolutions and orders are not.
- A new article or point has a page, but no text, until the open data have the text.
- In Lithuanian acts, tables come as plain lines, and formulas and images are missing. Annexes with such tables and acts with missing formulas say so and point to e-tar.lt.
- In rare cases the open data and e-tar.lt print the same version differently. The page shows the open data's text.

**The rules**
- Laws adopted before 2020 are dated by the register's entry date, not by their own text (D-011).
- A correction made to an amending act without a new act is not detected.
- An amending act whose title doesn't name the act it changes is found only through the consolidation's notes.
- Annexes are not checked for today; their label says so (D-043).
- An act that has been amended but has no consolidation in the open data is shown in its original text; the provisions its amendments may touch are marked as uncertain.

**The checks**
- No text or label has been compared with e-tar.lt automatically since 2026-12-22.
- The comparison with past consolidations gives an upper bound: part of the differences come from the format of older texts.
- Explanations and "Kada skaityti dar" lines are written and checked by language models; no lawyer has reviewed them (D-090, D-102).

## Reporting an error
Open an issue with the page's address and what e-tar.lt shows, or write to kontaktai@atviri-teises-aktai.lt.
