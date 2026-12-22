"""/pakeitimai/numatomi/: what changes on the coming dates, for people. From the same records as the labels
(render.py's `upcoming`): each says what happens to a provision on its next date, as far as the open data tells."""
import datetime as dt

DAYS = 60  # the page's horizon, from the labels' day
MONTHS = ["sausio", "vasario", "kovo", "balandžio", "gegužės", "birželio", "liepos", "rugpjūčio", "rugsėjo", "spalio",
          "lapkričio", "gruodžio"]
# a record's `change` -> its words on the page. The keys are the API's too (/api/v1/upcoming.json, MCP upcoming_changes)
WORDS = {"new_text": "keičiasi tekstas (naujas jau paskelbtas)", "amended": "keičiasi, bet naujos redakcijos čia dar nėra",
         "may_change": "gali keistis", "part_takes_effect": "įsigalioja dalis nuostatų", "takes_effect": "įsigalioja",
         "added": "naujas, jo teksto šioje svetainėje dar nėra",
         "same_text": "nauja redakcija, tekstas toks pat", "repealed": "netenka galios", "act_ends": "netenka galios visas aktas"}


def kind(on: str, state: str, *, expires: str | None = None, repeal_on: str | None = None, future: dict | None = None,
         future_change: tuple | None = None) -> str:
    """What happens on `on`, the first date a provision's label stops being true. An act's end wins over the rest."""
    if expires == on:
        return "act_ends"
    if state == "pending":
        return "repealed" if repeal_on == on else "takes_effect"
    if future and on in (future["applies_from"], future["changes_on"]):
        return "repealed" if future.get("repealed") and on == future["applies_from"] else "same_text" if future.get("same_text") else "new_text"
    if future_change and future_change[0] == on:
        return "amended" if future_change[2] else "may_change"
    return "part_takes_effect"


def lt_date(iso: str) -> str:
    d = dt.date.fromisoformat(iso)
    return f"{d.year} m. {MONTHS[d.month - 1]} {d.day} d."


def by_day(rows: list[dict], acts: list[dict], areas: list[dict], day: str, days: int = DAYS) -> list[dict]:
    """The page's data: per date the acts that begin, the acts that end, and the provisions that change, by area (an
    act in several areas once, in its first). An already repealed provision of an ending act isn't a change, nor is one
    whose words stay the same in the coming consolidation: those are only counted (`same`)."""
    until = (dt.date.fromisoformat(day) + dt.timedelta(days=days)).isoformat()
    info = {a["abbr"]: a for a in acts}
    area_of: dict[str, str] = {}
    for g in areas:
        for a in g["acts"]:
            area_of.setdefault(a["abbr"], g["name"])
    dates: dict[str, dict[str, list[dict]]] = {}
    same: dict[str, int] = {}
    for r in rows:
        if day < r["on"] <= until and r["act"] in info and r["state_now"] != "repealed":
            if r["change"] == "same_text":
                same[r["on"]] = same.get(r["on"], 0) + 1
                continue
            dates.setdefault(r["on"], {}).setdefault(r["act"], []).append(r)
    out = []
    for on in sorted(dates):
        begins, ends, groups, n = [], [], {}, 0
        for abbr, items in dates[on].items():
            a = info[abbr]
            row = {"name": f"{a['tag']} – {a['name']}" if a.get("tag") else a["name"], "url": a["url"], "n": len(items), "entries": items,
                   "short": "p." if a["unit"] == "punktas" else "str."}
            if any(i["change"] == "act_ends" for i in items):
                ends.append(row)
            elif all(i["change"] == "takes_effect" for i in items) and len(items) == a["n"] - a["counts"].get("repealed", 0):
                begins.append(row)
            else:
                n += len(items)
                groups.setdefault(area_of.get(abbr, "Kiti teisės aktai"), []).append(row)
        order = [g["name"] for g in areas] + ["Kiti teisės aktai"]
        out.append({"on": on, "date": lt_date(on), "begins": sorted(begins, key=lambda r: r["name"]), "ends": sorted(ends, key=lambda r: r["name"]),
                    "groups": [{"name": g, "acts": sorted(groups[g], key=lambda r: r["name"])} for g in dict.fromkeys(order) if g in groups],
                    "n": n, "same": same.get(on, 0), "n_acts": sum(len(x) for x in groups.values())})
    return out


def main_date(dates: list[dict]) -> dict | None:
    """The date with the most changes: it names the page (1 January, 1 July)."""
    return max(dates, key=lambda d: d["n"] + 20 * (len(d["begins"]) + len(d["ends"])), default=None)
