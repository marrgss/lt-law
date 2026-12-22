# The problem

Measured in October 2026 unless a date is given. The notes behind the numbers are in [`research/`](../research/).

## What a person sees
You ask an assistant "Ką sako Darbo kodekso 52 straipsnis?" or "What does Article 21 of the Lithuanian Electricity Law say today?" One of three things happens:
1. It answers from memory: text months or years old, perhaps paraphrased, with no date and no source. The Electricity Law alone had 8 amending laws published between May 2025 and October 2026.
2. It searches and lands on the wrong page: a draft amendment, a PDF, a news story, or an old copy.
3. It tries the official source and gets nothing it can use.

This is not a fault of the models. The current text of Lithuanian law is not published in a form these tools can read.

**How often.** In a test of ten questions on 2026-10-18 ([questions and answer key](../research/ai_panel/queries.md), [results](../research/ai_panel/baseline_2026-10-18.md)), a search-based assistant gave 4 correct answers, 1 outdated, 3 wrong and 2 none, and never reached e-tar.lt. Widely reported changes were answered from commentary. What needed the article's own text failed, even for an article unchanged since 2023. Nobody notices a wrong answer of this kind: it looks like a right one.

## Why
**The official site is current, but hard for machines.** On e-tar.lt an act's page is a 1.3 MB shell and the law's text loads inside an iframe, another 2 MB. Assistants' fetchers run no scripts and follow no iframes, so they see a table of contents. There is no address for a single article. e-tar.lt itself now points programs to the open data (its `llms.txt`, 2026-12-22).

**The official open data are made for machines, but don't say what applies today.** Since mid-2025 the Seimas Chancellery has published the register on [data.gov.lt](https://data.gov.lt/datasets/2613/), a big step forward. Two tables matter:
- `Dokumentas` has every act, and for an amended act the newest consolidation prepared. It is fresh within days, but holds one version per act, often one that starts in the future: in October 2026 the Labour Code's was the version from 2027-01-01 ([note](../research/2026-10-18_dokumentas_holds_consolidations.md)).
- `Suvestine` has older consolidations with their dates. It was loaded once and holds nothing prepared after May 2025 ([note](../research/freshness_by_model_2026-10-18.md)). Access to current consolidations through an API [needs a signed contract](https://data.gov.lt/requests/14363/).

So whoever builds on the open data and asks "what applies today" gets a confident wrong answer, unless they work out each article's status from the amending laws. That is what this project does.

## What "solved" looks like
Anyone, or any assistant, asking about a provision of Lithuanian law gets, within one search and one fetch:
1. its exact text as of a given date;
2. the official link, and the date the text was last checked;
3. the amendments published but not in the text yet, flagged on the article;
4. all of it with no sign-up, no installation and no scripts.

If the state publishes this itself, the project has succeeded and can retire ([D-061](DECISIONS.md#d-061)).

## What this project is not
- Not legal advice, and no machine-written text presented as law ([D-080](DECISIONS.md#d-080)).
- Not a consolidation of our own: we never apply amendments ([D-002](DECISIONS.md#d-002)). The Chancellery's consolidations are not the official publication either; only publication in the register is (Teisėkūros pagrindų įstatymas, Art. 2(5) and 19(3)).
- Not a home for individual acts that name people (citizenship, pardons, awards, appointments).
- Not affiliated with any institution or company.
