# Atviri teisės aktai

**[atviri-teises-aktai.lt](https://atviri-teises-aktai.lt)** · for programs: [MCP and REST](https://atviri-teises-aktai.lt/llms.txt) (`lt.atviri-teises-aktai/lithuanian-law` in the [MCP registry](https://registry.modelcontextprotocol.io))

**Lithuanian codes, laws and rules, one page per article or point, each marked whether its text is in force today.** Free, without registration. The acts are listed at [/visi/](https://atviri-teises-aktai.lt/visi/): the Constitution, codes, laws, rules approved by the Government, ministers and agencies, and EU acts that apply in Lithuania.

> **Unofficial text, not legal advice.** Lithuanian legal acts are officially published only in the Register of Legal Acts, [e-tar.lt](https://www.e-tar.lt). Every page links to the official text; check it there before relying on it.

## What it does
The register's open data hold one consolidated text per act, which may be a past or a future version. This project shows that text unchanged, article by article, and works out from the amending laws whether each article applies today. What can't be established is marked so.

| Label | Meaning |
|---|---|
| **Galioja šiandien** | the text applies today |
| **Įsigalios D** | adopted, applies from D |
| **Gali būti pasenęs** | an amendment in force is not in the text yet |
| **Neaišku, ar galioja** | could not be established |
| **Neteko galios D** | no longer in force |

## Addresses
- `/ta/<TAR code>/str/<article>/`: an article (superscripts as `-n`: `21-1`, `6.228-1`), with anchors `#d2` (part) and `#d2-p3` (point). `/ta/<TAR code>/p/<point>/`: a point of a set of rules. Short forms such as `/dk/52/` redirect there.
- `/es/<CELEX>/str/<article>/`: an EU act, in Lithuanian, from EUR-Lex.
- `/kaip-buvo/`: an article as it was on a chosen day since 2020, from the official consolidations.
- `/pakeitimai/` and `/pakeitimai/numatomi/`: what changed, and what will.
- `/sritis/<area>/`: acts by area. `/vert/`: the energy regulator's price decisions.
- For programs: `/ta/<TAR code>/data.json`, `/index.json`, `/api/…`, `/mcp`. All are described in [`/llms.txt`](https://atviri-teises-aktai.lt/llms.txt) and give the same text and label as the page.

## Accuracy
Texts are never edited or consolidated by this project. How the labels are checked, the results and the known limits: [docs/ACCURACY.md](docs/ACCURACY.md) and [the site's own page](https://atviri-teises-aktai.lt/apie/).

## Data and licences
- **Lithuanian acts and Seimas votes:** Lietuvos Respublikos Seimo kanceliarija, open data on [data.gov.lt](https://data.gov.lt/datasets/2613/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Legal acts themselves are not objects of copyright in Lithuania (Autorių teisių ir gretutinių teisių įstatymas, Art. 5).
- **EU acts:** EUR-Lex, © European Union, reuse under Commission Decision 2011/833/EU.
- **Possible drafting errors:** the open project ltlaw, CC BY 4.0 ([external/ltlaw](external/ltlaw/README.md)).
- **Code:** [MIT](LICENSE).
- Acts that name individuals (citizenship, pardons, awards, appointments) are not included.

## Run it yourself
Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).
```bash
uv sync
uv run pytest -q    # data-dependent tests skip until data/ exists
uv run bin/fetch_meta.py Dokumentas data/raw/dokumentas.jsonl \
  --fields dokumento_id,tar_kodas,atv_dok_nr,rusis,galioj_busena,priemusi_inst,priimtas,paskelbta_tar,isigalioja,negalioja,pavadinimas
uv run bin/compact_state.py         # the list of laws that the label rules need
uv run bin/nightly.py               # fetch the acts and amending laws, build out/site (noindex)
```
data.gov.lt answers only European addresses. The first download pages through the metadata of about 480,000 acts, so it takes a while; [docs/OPERATIONS.md](docs/OPERATIONS.md) describes a shorter way. Every script in `bin/` has `--help`.

## Documentation
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): how it works.
- [docs/DECISIONS.md](docs/DECISIONS.md): the rules the site follows, by number (D-001…).
- [docs/ACCURACY.md](docs/ACCURACY.md): checks, results, known limits.
- [docs/OPERATIONS.md](docs/OPERATIONS.md): building it, running a copy, adding acts.

## Contact
A wrong text or label: open an issue with the page's address and what e-tar.lt shows, or write to kontaktai@atviri-teises-aktai.lt. See [CONTRIBUTING.md](CONTRIBUTING.md) and, for security, [SECURITY.md](SECURITY.md).

An independent project, not affiliated with the Seimas, its Chancellery or any other institution.
