# Building and running the site

For someone who wants to build the site, run a copy of it, or add acts. How it works inside: [ARCHITECTURE.md](ARCHITECTURE.md).

## Build it on your computer
The commands are in the [README](../README.md#run-it-yourself). They need no account and no key.
- `uv run bin/nightly.py scope/v1.yaml --no-fetch` rebuilds from the data you already have, with every check, into `out/site`. With `--kept <folder>` the acts are kept there, and the next build uses those nothing has changed for (D-113). Pages are `noindex` unless you add `--indexable`.
- Instead of fetching every act, you can start from the data of the last nightly build: the file `state.tar.zst` of this repository's [`state` release](https://github.com/marrgss/lt-law/releases/tag/state), unpacked into `data/`.
- `node bin/check_mcp.mjs out/site` runs the MCP and REST code against the build; `node bin/check_search_ranking.mjs out/site` scores the search on a fixed set of questions; `uv run bin/check_layout.py --help` explains the layout check.

## The workflows
| Workflow | When | What |
|---|---|---|
| `nightly` | just after midnight Vilnius time, with backups later in the night; by day only when the source didn't answer at night (D-084); or by hand | plan, build and check, deploy. Input `accept`: acts whose big change is expected, e.g. `VKĮ` |
| `relay` | by hand, or when `worker/` changes | deploys the relay that reads data.gov.lt from Europe (D-019) |
| `mcp` | by hand | deploys the MCP/REST Worker without the site; refuses to run while the site is on the Worker (D-032) |

If a check fails, nothing is deployed and the previous site stays up. The log line `GATES FAILED` names the cause. An act that really was rewritten as a whole is let through by naming it in `accept`. `/status.json` on the site has the last good build's data dates, warnings and fallbacks.

## Settings for a copy of your own
In the repository's Settings → Secrets and variables → Actions. Without `DEPLOY` nothing is deployed; without the relay GitHub's runners get no data.

| Name | Kind | Purpose |
|---|---|---|
| `SITE_URL` | variable | the canonical address |
| `DEPLOY` | variable | `true`: deploy after a good build |
| `SITE_ON_WORKER` | variable | `true`: the site is the Worker's static assets (D-032) |
| `INDEXABLE` | variable | `true`: no `noindex`, open `robots.txt` (D-012) |
| `EVERY` | variable | build when the live site is this many days old (default 3; 1 here) |
| `RELEASE_REF` | variable | the branch the nightly builds |
| `BUILD_WORKERS` | variable | processes that render the pages (default 2) |
| `REUSE` | variable | `false`: every act is built anew each night, none kept from the last build (D-113) |
| `MCP` | variable | `true`: the `mcp` workflow may deploy |
| `RELAY` | variable | `true`: fetch through the relay (GitHub's runners are outside Europe) |
| `RELAY_URL`, `RELAY_KEY` | secrets | the relay's address (a secret, because a variable is printed in the log) and a random key shared with it |
| `CLOUDFLARE_ACCOUNT_ID` | secret | the account to deploy to |
| `CLOUDFLARE_MCP_TOKEN` | secret | deploys the site: Workers Scripts Edit, Account Settings Read, Workers Routes Edit on the zone, R2 Edit for dated answers |
| `CLOUDFLARE_RELAY_TOKEN` | secret | deploys the relay: Workers Scripts Write, Account Settings Read |
| `CLOUDFLARE_PAGES_TOKEN` | secret | only for deploying to Pages, which holds 20,000 files |
| `GH_DISPATCH_TOKEN` | secret | optional: lets the relay start the nightly on time (Actions read and write on this repository only) |
| `HEALTHCHECK_URL` | secret | optional: an address pinged after each run, so a schedule that stops is noticed |

The addresses in `worker-mcp/*.toml` and `worker/wrangler.toml` are this site's: change them for yours. **Past versions** live in an R2 bucket bound as `HISTORY`: `bin/export_history.py` writes them and `bin/upload_history.py` uploads them, with `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` and `R2_ENDPOINT` in your environment. A bucket in the EU jurisdiction needs `jurisdiction = "eu"` in the binding, or an empty bucket of the same name is created and used instead.

## Adding acts
1. **Candidates:** `uv run bin/rank_candidates.py laws|rules --seeds` lists acts in force that the site lacks and prints seed lines. Put them in a batch file, each with `area: <slug>` (`scope/areas.yaml`).
2. **The procedure:** `uv run bin/add_acts.py <batch.yaml>` resolves the seeds against the register, fetches the texts and their amending acts, checks names, documents and areas, checks each act against the register's own data (`bin/check_new_acts.py`, D-114) and runs the full build. An act that fails goes to `scope/queued_seed.yaml` with the reason. A rerun goes on where the last one stopped (`--from STEP`).
   - Amending orders of rules made of points are fetched first: without them an old text would read as current.
   - `--no-fetch` when the texts are here already. Amendments adopted since a text was fetched are looked for in the register's list of all acts (`--register`, by default the newest in `out/universe/raw`; `bin/fetch_meta.py` fetches one).
   - `bin/check_new_acts.py` makes no request. It prints why an act is held and which of the others to compare with e-tar.lt by hand. An act compared by hand and found right: move its line from `scope/queued_seed.yaml` to a new batch file and run that with `--opened ABBR`.
3. **Review** the report, then propose the batch file and the changed `scope/` files.
4. **After the release:** `uv run bin/cf_redirects.py --apply`, then `--check`, for the short addresses.

An EU act is a seed with `eu: <CELEX>`; `bin/snapshot_scope.py` reads it from EUR-Lex and stops if a single article's words differ.

## More than one Worker
A Worker version holds at most 100,000 static files and 2,000 redirect rules, so the site is split by address (D-051). Each `worker-mcp/wrangler.site<N>.toml` is a Worker with files only and more specific routes than the main one. `bin/split_site.py out/site --count` shows the split and the room left; the build fails over a limit. To add one, add a file with its own routes and `../out/site-<N>` directory. To go back, delete the routes and the file and deploy again, while the rest fits.

## Restoring the state
The nightly keeps its data (texts, metadata, the record of labels) in the release asset `state`, with weekly copies `state-YYYY-Www`, the newest 12. To go back to one:
```
gh release download state-2026-W43 --pattern state.tar.zst --dir /tmp
gh release upload state /tmp/state.tar.zst --clobber
```
Then run `nightly`. What was published since that copy is fetched again; only the daily snapshots in between are lost. Don't upload while a nightly runs: it saves its own state at the end.

## Validation
```
uv run bin/validate_scope.py scope/v1.yaml        # our text = e-tar's same version
uv run bin/validate_currency.py scope/v1.yaml     # "current" labels against e-tar's version in force: must be 0 silent
uv run bin/validate_today_text.py scope/v1.yaml   # texts recovered from older consolidations
uv run bin/check_new_acts.py scope/v1.yaml        # reading and labels against the register's own data
uv run bin/backtest_history.py                    # the label rules on past consolidations, without e-tar
```
The first three read only e-tar.lt pages fetched before 2026-12-22 and stop at the first one they lack (D-092). Results go to `validation/`, are committed, and are shown on the site.
