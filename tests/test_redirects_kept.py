"""bin/cf_redirects.py: an address once published goes on working while its target is on the site."""
import importlib.util
import pathlib
import sys

BIN = pathlib.Path(__file__).resolve().parents[1] / "bin"


def test_an_old_alias_stays_while_its_target_does():
    sys.path.insert(0, str(BIN))
    spec = importlib.util.spec_from_file_location("cf_redirects", BIN / "cf_redirects.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)

    def item(src, target, **more):
        return {"redirect": {"source_url": src, "target_url": target, "status_code": 301, "subpath_matching": True} | more}
    want = [item("x.lt/tvarka/", "https://x.lt/ta/1/p/")]
    have = [item("x.lt/tvarka/", "https://x.lt/ta/1/p/"), item("x.lt/tvarka-ir-taisykles/", "https://x.lt/ta/1/p/", include_subdomains=True),
            item("x.lt/ended/", "https://x.lt/ta/9/p/")]
    assert [x["redirect"]["source_url"] for x in m.still_good(have, want)] == ["x.lt/tvarka-ir-taisykles/"]
