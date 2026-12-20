# ltlaw findings (third-party data)

`findings.json`: possible drafting errors in Lithuanian laws published by the open project
[ltlaw](https://github.com/MykolasMi/ltlaw) (authors and method in its README and PROTOCOL.md), for the acts on this
site, read at the commit named in the file's `source`. Data licence: **CC BY 4.0**
(https://creativecommons.org/licenses/by/4.0/); the project's code is MIT. Changes made here: rows joined to TAR
document ids and article labels, superscripts written as characters, rejected findings ("atmesta") left out; the
explanations are the project's own words, unchanged.

How it is shown (D-081): the project's top tier only on article pages ("Kitų projektų radiniai"), every imported
tier in the article JSON and `get_article`, each with the project's tier, our check and a link to the project.
Refresh: `uv run bin/import_ltlaw.py --commit <sha>`.
