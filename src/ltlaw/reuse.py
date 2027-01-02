"""An act's pages used again on another night, when nothing they were made from has changed (D-113).

Rendering an act is most of the build, and on most nights nothing about most acts changes but the days printed on their
pages. So each act's build is kept, with a list of everything it read; the next build reads the list again, and if every
answer is the same, the kept pages are written with the new days in them. The rule is one: a page may be used again only
when building it anew would give the same bytes. What the list holds:

- every file opened while the act was built (an audit hook sees them all), and the ones looked for and not there;
- every row taken from what the acts share: the amending laws' metadata, votes, directives, others' articles (`Watched`,
  `saw`); a value memoised by an earlier act brings the list of what it was made from (`reading`, `saw_all`);
- how the days compared. The build day, the day the act was last checked and the register's newest day move every night.
  While an act is recorded they are `Moving`: printed, each leaves a mark that is replaced by the day itself; compared with
  a date, it answers as the day and notes the date. The pages hold until one of those dates is reached. Anything else
  done with such a day (arithmetic, slicing) fails loudly: a day used unseen would be a label that never changes;
- the code, the scope files and every act's name and address, in one key: any change there builds every act anew.

An act that needed the network, or that waits for a text it should have, is never kept: it must try again each night.
A share of the kept acts is built anew every night all the same and compared with what was kept (`due`); one difference
and none of the kept pages is used that night (ltlaw.pool).
"""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import os
import pathlib
import pickle
import re
import sys
import zlib
from typing import Any, Callable, Iterable

from markupsafe import Markup

ROOT = pathlib.Path(__file__).resolve().parents[2]
IN_KEY = ("src", "scope", "signposts", "bin", "uv.lock")  # files whose content is in Store.key
MARKS = {"day": "9998-88-81", "fetched": "9998-88-82", "watermark": "9998-88-83"}  # no such month: never in a text;
#   as long as a date and of its form, so what is cut or matched by length or form is cut and matched the same way
MARK = b"9998-88-8"  # what all marks begin with: none may be left in a page (Site.put)
BOX = {k: Markup(f"<!--9998-88-8{k}-->") for k in ("stale", "lag", "end")}  # a kept page holds the warnings of a late source, shown on such nights only
_BOXES = re.compile("|".join(f"{re.escape(BOX[k])}(?P<{k}>.*?){re.escape(BOX['end'])}" for k in ("stale", "lag")).encode(), re.S)
AUDIT_NIGHTS = 30  # every kept act is built anew and compared at least once in so many nights

READ: dict[str, Callable] = {}      # kind -> (site, scope act, *key) -> today's answer
_SHARED: dict[tuple, str] = {}      # digests of answers that are the same for every act of a run
_STACK: list[set] = []              # what is being read now: one set per nested `reading`
_PAUSED = [0]


# --- what was read ---------------------------------------------------------------------------------------------
def saw(kind: str, *key) -> None:
    """The act being built read READ[kind](site, act, *key)."""
    if _STACK and not _PAUSED[0]:
        _STACK[-1].add((kind, *key))


def saw_all(reads: Iterable[tuple]) -> None:
    if _STACK and not _PAUSED[0]:
        _STACK[-1].update(reads)


def waits(why: str) -> None:
    """This act has to be built again next night, whatever is the same (a text to fetch, an answer still awaited)."""
    saw("waits", why)


@contextlib.contextmanager
def reading():
    """What is read inside, as a set; it also counts for whoever is reading around it. For values kept between acts."""
    _listen()
    mine: set = set()
    paused, _PAUSED[0] = _PAUSED[0], 0  # kept with the value: the list must be whole even when this first reader is `unseen`
    _STACK.append(mine)
    try:
        yield mine
    finally:
        _STACK.pop()
        _PAUSED[0] = paused
        saw_all(mine)


@contextlib.contextmanager
def unseen():
    """Reads inside are not noted: the caller notes their answer itself (`saw`), or it is a `Moving` day."""
    _PAUSED[0] += 1
    try:
        yield
    finally:
        _PAUSED[0] -= 1


def absent(path: pathlib.Path) -> bool:
    """Whether a file is not there, noted: its coming changes the answer (an opened file is noted by itself)."""
    if path.exists():
        return False
    saw("file", _name(path))
    return True


class Watched(dict):
    """A table the acts share, each looked-up row noted. Going through all of it while an act is built is refused:
    the act would depend on every row, and nobody would see it."""

    def __init__(self, kind: str, *a):
        super().__init__(*a)
        self.kind = kind
        READ[kind] = lambda site, act, k: dict.get(self, k)

    def get(self, k, default=None):
        saw(self.kind, k)
        return dict.get(self, k, default)

    def __getitem__(self, k):
        saw(self.kind, k)
        return dict.__getitem__(self, k)

    def __contains__(self, k):
        saw(self.kind, k)
        return dict.__contains__(self, k)

    def _all(self):
        if _STACK and not _PAUSED[0]:
            raise RuntimeError(f"all of `{self.kind}` read while one act is built: note what the act needs of it (ltlaw.reuse)")

    def __iter__(self):
        self._all()
        return dict.__iter__(self)

    def __len__(self):  # also `if table:`
        self._all()
        return dict.__len__(self)

    def items(self):
        self._all()
        return dict.items(self)

    def values(self):
        self._all()
        return dict.values(self)

    def keys(self):
        self._all()
        return dict.keys(self)


def _data() -> str:
    from . import source  # it notes its own reads here: imported when first needed
    return os.path.abspath(source.DATA)


def _name(path) -> str:
    """A file's name in the list: from the data's folder or the project's, so that it means the same in another checkout."""
    p, data = os.path.abspath(os.fspath(path)), _data()
    if p == data or p.startswith(data + os.sep):
        return os.path.join("data", os.path.relpath(p, data))
    return os.path.relpath(p, ROOT) if p.startswith(str(ROOT) + os.sep) else p


def _path(name: str) -> pathlib.Path:
    top, _, rest = name.partition(os.sep)
    return pathlib.Path(_data(), rest) if top == "data" else ROOT / name  # an absolute name stays itself


def _ours(path) -> bool:
    """Whether a path is the data's or another folder's of the project that Store.key does not cover."""
    name = _name(path)
    return not os.path.isabs(name) and name.split(os.sep)[0] not in (*IN_KEY, ".venv")


def _hook(event: str, args: tuple) -> None:
    if event not in ("open", "pathlib.Path.glob", "pathlib.Path.rglob") or not _STACK or _PAUSED[0]:
        return
    if event != "open":
        if _ours(args[0]):
            saw("folder" if event.endswith(".glob") else "tree", _name(args[0]), args[1])
        return
    path, mode, flags = args
    if not isinstance(path, (str, os.PathLike)):
        return
    name = _name(path)
    writes = any(c in mode for c in "wax+") if isinstance(mode, str) else bool((flags or 0) & (os.O_WRONLY | os.O_RDWR))
    if writes:
        waits(f"wrote {name}")  # Site.put writes the pages unseen; anything else written is a fetched text
        return
    if _ours(path):
        saw("file", name)


_HOOKED: list[bool] = []


def _listen() -> None:
    if not _HOOKED:  # a hook cannot be taken off; it does nothing while no act is being recorded
        sys.addaudithook(_hook)
        _HOOKED.append(True)


# --- the days that move ----------------------------------------------------------------------------------------
class Moving(str):
    """A day that is another one tomorrow: its text is a mark, its comparisons are the real day's and are noted. `ago`: this
    many days before it (`back`): for comparing only, printed it stops the build (Site.put)."""
    real: str
    name: str
    ago: int

    def __new__(cls, name: str, day: str, ago: int = 0):
        self = super().__new__(cls, "9998-88-80" if ago else MARKS[name])
        self.name, self.real, self.ago = name, day, ago
        return self

    def _to(self, other) -> int:
        if isinstance(other, Moving):
            if other.name != self.name:
                saw("order", self.name, self.ago, other.name, other.ago)
            other = other.real
        elif not self.ago:
            saw("than", self.name, str(other))
        elif re.fullmatch(r"[12]\d{3}-\d\d-\d\d", other):  # day - ago < other: day < other + ago. Anything else ("", "0000-…") is far off for good
            saw("than", self.name, (dt.date.fromisoformat(other) + dt.timedelta(days=self.ago)).isoformat())
        return _sign(self.real, other)

    def __eq__(self, other):
        return self._to(other) == 0 if isinstance(other, str) else NotImplemented

    def __ne__(self, other):
        return self._to(other) != 0 if isinstance(other, str) else NotImplemented

    def __lt__(self, other):
        return self._to(other) < 0 if isinstance(other, str) else NotImplemented

    def __le__(self, other):
        return self._to(other) <= 0 if isinstance(other, str) else NotImplemented

    def __gt__(self, other):
        return self._to(other) > 0 if isinstance(other, str) else NotImplemented

    def __ge__(self, other):
        return self._to(other) >= 0 if isinstance(other, str) else NotImplemented

    def __reduce__(self):
        return str, (str.__str__(self),)

    def __deepcopy__(self, memo):
        return self


def _refused(name: str):
    def f(self, *a, **k):
        raise TypeError(f"{name} of a day that moves every night: compare it, print it, or note the answer (ltlaw.reuse)")
    return f


for _n in ("__hash__", "__getitem__", "__contains__", "__iter__", "split", "rsplit", "partition", "rpartition", "startswith", "endswith",
           "replace", "find", "index", "count", "translate", "strip", "lstrip", "rstrip", "zfill", "ljust", "rjust", "center",
           "lower", "upper", "removeprefix", "removesuffix"):
    setattr(Moving, _n, _refused(_n))


def real(day):
    """The day itself, unnoted: for what notes its answer in another way."""
    return day.real if isinstance(day, Moving) else day


def back(day: str, days: int) -> str:
    """The day `days` earlier, to compare with; of a day that moves, one that moves with it."""
    then = (dt.date.fromisoformat(real(day)) - dt.timedelta(days=days)).isoformat()
    return Moving(day.name, then, days) if isinstance(day, Moving) else then


def _sign(a: str, b: str) -> int:
    return (a > b) - (a < b)


# --- answers ---------------------------------------------------------------------------------------------------
def digest(value: Any) -> str:
    def plain(x):
        if isinstance(x, (set, frozenset)):
            return sorted(x, key=repr)
        if hasattr(x, "__dict__"):
            return vars(x)
        return repr(x)
    return hashlib.blake2b(json.dumps(value, sort_keys=True, ensure_ascii=False, default=plain).encode(), digest_size=8).hexdigest()


_FILES: dict[tuple, str] = {}


def _file(name: str) -> str | None:
    p = _path(name)
    try:
        s = p.stat()
    except FileNotFoundError:
        return None
    k = (str(p), s.st_mtime_ns, s.st_size)
    if k not in _FILES:
        _FILES[k] = hashlib.blake2b(p.read_bytes(), digest_size=16).hexdigest()
    return _FILES[k]


READ["file"] = lambda site, act, name: _file(name)
READ["folder"] = lambda site, act, name, pattern: sorted(p.name for p in _path(name).glob(pattern))
READ["tree"] = lambda site, act, name, pattern: sorted(str(p.relative_to(_path(name))) for p in _path(name).rglob(pattern))
READ["waits"] = READ["unknown"] = lambda site, act, what: what


def _answer(site, act: dict, days: dict[str, str], read: tuple) -> str:
    kind, *key = read
    if kind == "between":  # no date the build compared the day with has been reached since (or lies ahead again)
        name, lo, hi = key
        return str((lo is None or lo < days[name]) and (hi is None or days[name] < hi))
    if kind == "is":
        return str(days[key[0]] == key[1])
    if kind == "order":
        a, b = ((dt.date.fromisoformat(days[n]) - dt.timedelta(days=ago)).isoformat() for n, ago in (key[:2], key[2:]))
        return str(_sign(a, b))
    if kind in ("file", "folder", "tree", "waits") or kind.startswith("act:"):  # may change within a run, or is this act's own
        return digest(READ[kind](site, act, *key))
    if read not in _SHARED:
        _SHARED[read] = digest(READ[kind](site, act, *key))
    return _SHARED[read]


def _limits(reads: set[tuple], days: dict[str, str]) -> set[tuple]:
    """The dates a day was compared with, as the nearest one on each side: between them every comparison stays as it was."""
    out = {r for r in reads if r[0] != "than"}
    for name, day in days.items():
        than = {r[2] for r in reads if r[0] == "than" and r[1] == name}
        if day in than:
            out.add(("is", name, day))
        elif than:
            out.add(("between", name, max((x for x in than if x < day), default=None), min((x for x in than if x > day), default=None)))
    return out


# --- one act's build, recorded ---------------------------------------------------------------------------------
class Recording:
    """While on (`with`), the site builds one act with moving days and keeps what it writes. `plain`: only what it writes."""
    now: "Recording | None" = None

    def __init__(self, site, act: dict, moving: bool = True):
        self.site, self.moving = site, moving
        self.days = days_of(site, act) if moving else {}
        self.shown = shown(site, self.days) if moving else set()
        self.files: list[tuple[str, bytes]] = []  # path in the site, content with the marks
        self.pages: list[tuple] = []              # what Site.page noted of each page (Site.said)
        self.reads: set[tuple] = set()

    def __enter__(self):
        _forget()
        Recording.now = self
        if self.moving:
            _listen()
            self._was = self.site.day, self.site.watermark
            self.site.day = Moving("day", self.site.day)
            if self.site.watermark:
                self.site.watermark = Moving("watermark", self.site.watermark)
            _STACK.append(self.reads)
        return self

    def __exit__(self, *exc):
        Recording.now = None
        if self.moving:
            _STACK.pop()
            self.site.day, self.site.watermark = self._was
        _forget()
        return False

    def printed(self, data):
        return boxed(printed(data, self.days), self.shown) if isinstance(data, bytes) else printed(data, self.days)


def _forget() -> None:
    """One act's memos hold its days: another build of it starts without them."""
    from . import today
    today._CANDS.clear()
    today._LATER.clear()


def printed(data, days: dict[str, str]):
    """Text or bytes with each mark replaced by its day."""
    for name, day in days.items():
        data = data.replace(MARKS[name].encode(), day.encode()) if isinstance(data, bytes) else data.replace(MARKS[name], day)
    return data


def shown(site, days: dict[str, str]) -> set[str]:
    """The warnings an act's pages carry tonight: its data were last checked days ago, or else the register's are late."""
    from .render import stale_for
    return {"stale"} if stale_for(days["day"], days["fetched"]) else {"lag"} if site.lagging else set()


def boxed(page: bytes, shown: set[str]) -> bytes:
    """A kept page with tonight's warnings, without the others."""
    if MARK not in page:
        return page
    return _BOXES.sub(lambda m: m[m.lastgroup] if m.lastgroup in shown else b"", page)


def as_printed(data):
    """What the act being recorded will have in its files (the text itself outside a recording)."""
    return Recording.now.printed(data) if Recording.now else data


def moving(name: str, day: str) -> str:
    """A day that moves, while an act is recorded; else the day."""
    return Moving(name, day) if Recording.now and Recording.now.moving else day


def days_of(site, act: dict) -> dict[str, str]:
    from .render import fetched_of
    with unseen():
        return {"day": real(site.day), "fetched": fetched_of(act["dokumento_id"]),
                **({"watermark": real(site.watermark)} if site.watermark else {})}


def marked(doc: str) -> bool:
    """Whether an act's own text holds one of the marks (none does): it is then built without them."""
    from . import source
    text = source.latest_snapshot(doc)["row"].get("tekstas_lt") or ""
    return any(m in text for m in MARKS.values())


def _opened(body: bytes, days: dict[str, str], shown: set[str]) -> dict:
    """A kept build as tonight's would be."""
    kept = pickle.loads(printed(body, days))  # a day is as long as its mark: the lengths a pickle holds stay true
    return {**kept, "files": [(name, boxed(data, shown)) for name, data in kept["files"]], "days": days}


# --- the kept acts ---------------------------------------------------------------------------------------------
class Store:
    """The kept acts, a file each, in `folder`. `key`: what every act depends on; `accept(act, result)`: whether tonight's
    checks pass a kept result (they compare with the last build, which is not the one it was kept from)."""

    def __init__(self, folder: pathlib.Path, site, scope: list[dict], accept: Callable[[dict, dict], bool] = lambda act, result: True):
        self.folder, self.accept, self.off = folder, accept, False
        self.said: list[dict] = []  # per group of acts: how many were used as kept, why the others were built (status.json)
        folder.mkdir(parents=True, exist_ok=True)
        self.key = key(site, scope)
        self.turn = {a["abbr"]: k for k, a in enumerate(scope)}
        self.night = dt.date.fromisoformat(site.day).toordinal()
        ours = {self.path(a) for a in scope}
        assert len(ours) == len(scope), "two acts under one name"
        for p in (*folder.glob("*.z"), *folder.glob("*.tmp")):  # acts no longer in the scope, a file left half written
            if p not in ours:
                p.unlink()

    def path(self, act: dict) -> pathlib.Path:
        """By the act's own name: one document can hold several acts (rules approved by the same order)."""
        return self.folder / f"{act['dokumento_id']}-{digest(act['abbr'])}.z"

    def due(self, act: dict) -> bool:
        """Whether tonight this act is built anew and compared with what was kept."""
        return (self.turn[act["abbr"]] + self.night) % AUDIT_NIGHTS == 0

    def load(self, site, act: dict) -> tuple[dict | None, str]:
        """The kept build with tonight's days, or None and what has changed (a kind of read)."""
        with unseen():
            try:
                raw = self.path(act).read_bytes()
                n = int.from_bytes(raw[:4], "big")
                head = pickle.loads(raw[4:4 + n])
                head["act"], head["key"], head["days"], head["reads"]
            except (OSError, ValueError, EOFError, pickle.UnpicklingError, TypeError, AttributeError, LookupError):
                return None, "new"
            if head["act"] != act:
                return None, "new"
            if head["key"] != self.key:
                return None, "code or scope"
            days = days_of(site, act)
            if days.keys() != head["days"].keys():
                return None, "watermark"
            for read, was in head["reads"]:
                try:
                    same = _answer(site, act, days, read) == was
                except Exception:  # noqa: BLE001  an answer that cannot be had is not the same
                    same = False
                if not same:
                    return None, "day" if read[0] in ("between", "is", "order") else read[0]
            try:
                kept = _opened(zlib.decompress(raw[4 + n:]), days, shown(site, days))
            except (zlib.error, pickle.UnpicklingError, EOFError):  # a file cut short
                return None, "new"
            if not self.accept(act, kept["result"]):
                return None, "checks"
            return kept, ""

    def keep(self, site, act: dict, rec: Recording, record: dict, result: dict, offline: bool) -> dict:
        """The act just built, with its days printed as `load` gives it, and kept for the next nights if it may be: no
        request was made for it (`offline`) and it waits for nothing."""
        body = pickle.dumps({"record": record, "result": result, "files": rec.files, "pages": rec.pages}, protocol=pickle.HIGHEST_PROTOCOL)
        reads = _limits(rec.reads, rec.days)
        waits = sorted(r[1] for r in reads if r[0] == "waits") + ([] if offline else ["asked the network"])
        got = {**_opened(body, rec.days, rec.shown), "waits": waits}
        if not waits:
            with unseen():
                answers = sorted(((r, _answer(site, act, rec.days, r)) for r in reads), key=repr)
            head = pickle.dumps({"act": act, "key": self.key, "days": rec.days, "reads": answers}, protocol=pickle.HIGHEST_PROTOCOL)
            tmp = self.path(act).with_suffix(".tmp")
            try:
                tmp.write_bytes(len(head).to_bytes(4, "big") + head + zlib.compress(body, 3))
                tmp.replace(self.path(act))
                return got
            except OSError as e:  # a full disk: the act is built all the same, and again next time
                waits.append(f"not written: {e}")
        with contextlib.suppress(OSError):  # (what stays is still checked by its own list)
            self.path(act).unlink(missing_ok=True)
        return got

    def drop(self) -> None:
        """Nothing kept, and nothing used or kept for the rest of the run."""
        self.off = True
        for p in self.folder.glob("*.z"):
            p.unlink()


def key(site, scope: list[dict]) -> str:
    """What the pages of every act depend on: the code and its libraries, the scope's files, the site's settings, and each
    act's name and address (the sidebar, links between acts)."""
    import importlib.metadata as md
    h = hashlib.blake2b(digest_size=16)
    for name in IN_KEY:
        p = ROOT / name
        for f in sorted(p.rglob("*")) if p.is_dir() else [p]:
            if f.is_file() and "__pycache__" not in f.parts:
                h.update(f"{f.relative_to(ROOT)}\0".encode() + f.read_bytes() + b"\0")
    settings = [sys.version, [md.version(x) for x in ("jinja2", "markupsafe", "pyyaml")], site.base, site.indexable, bool(site.watermark),
                site.nav_acts, site.nav_areas, site.eu_on_site, site.by_tar, site.acts_meta, site.third_source, scope]
    h.update(digest(settings).encode())
    return h.hexdigest()
