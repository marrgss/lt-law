"""Questions in everyday words (D-101): the words' roots, the index files, the everyday words' list. The Worker's side of the
same files is checked by bin/check_mcp.mjs against a built site."""
import json
import math
import pathlib

from ltlaw import questions

SCOPE = pathlib.Path(__file__).parent.parent / "scope"


def test_forms_of_a_word_have_one_root():
    for forms in ("sutartis sutarties sutarčiai sutartimi", "mokestis mokesčio mokesčiams", "atlyginimas atlyginimo atlyginimui", "medis medžio medžiai",
                  "atostogos atostogų atostogoms", "nuoma nuomos nuomai", "darbuotojas darbuotojo darbuotojams"):
        assert len({questions.root(w) for w in questions.words(forms)}) == 1, forms
    assert questions.root("butas") != questions.root("bauda")
    assert all(len(questions.root(w)) >= min(3, len(w)) for w in ("oras", "ora", "kas", "namo", "yra"))


def test_counts_title_words_weigh_more():
    n = dict(zip((f := questions.counts("Kasmetinės atostogos", ["Atostogos ir atostogų trukmė. 5 d."]).split())[::2], map(int, f[1::2])))
    assert n[questions.root("atostogos")] == questions.TITLE + 2 and n[questions.root("trukme")] == 1
    assert questions.counts("", []) == ""


def read(d: pathlib.Path, word: str) -> dict[int, float]:
    blob = (d / f"api/v1/questions/{questions.fnv1a(word) % questions.FILES}.bin").read_bytes()
    head, _, data = blob.partition(b"\n")
    if word not in (h := json.loads(head)):
        return {}
    n, unit, at = h[word]
    ids, i = [], 0
    for _ in range(n):
        shift = d = 0
        while True:
            b = data[at]
            at += 1
            d |= (b & 127) << shift
            shift += 7
            if b < 128:
                break
        i += d
        ids.append(i)
    return {i: data[at + k] * unit for k, i in enumerate(ids)}


def test_index_weights_are_bm25(tmp_path):
    items = ["alga 1 darb 9", "alga 5 darb 5", "", "darb 1"] + ["kita 20"] * 300 + ["alga 5 darb 5"]
    alga, kita = questions.root("alga"), questions.root("kita")
    items = [x.replace("alga", alga).replace("kita", kita) for x in items]
    names = ["Kita"] * 304 + ["Algų įstatymas"]
    facts = questions.write(tmp_path, items, names)
    assert facts["roots"] == 4 and facts["files"] == len(list((tmp_path / "api/v1/questions").iterdir()))
    got = read(tmp_path, alga)
    assert list(got) == [0, 1, 304] and got[0] < got[1] < got[304]
    n, mean = len(items), (sum(sum(map(int, x.split()[1::2])) for x in items) + 303 + 2) / len(items)  # each with its act's name
    want = math.log(1 + (n - 3 + .5) / 3.5) * 5 * (questions.K1 + 1) / (5 + questions.K1 * (1 - questions.B + questions.B * 11 / mean))
    assert abs(got[1] - want) < want * 0.01
    assert got[1] < got[304] < got[1] * 1.2  # the word is in its act's name too
    assert read(tmp_path, "nera") == {}


def test_a_common_word_keeps_its_best_articles(tmp_path, monkeypatch):
    monkeypatch.setattr(questions, "BEST", 3)
    questions.write(tmp_path, [f"darb {k} kita 50" for k in (1, 9, 2, 8, 7, 1)], ["Kita"] * 6)
    assert list(read(tmp_path, "darb")) == [1, 3, 4]


def test_everyday_words():
    e = questions.everyday(SCOPE / "everyday.yaml")
    assert e["skip"] and e["endings"] and len(e["words"]) > 150
    for when, law in e["words"]:
        assert questions.words(law)
        for phrase in when:
            assert any(x[0] != "=" or x[1:] not in questions.SKIP for x in phrase), phrase  # not only a question's words
    by_phrase = {tuple(p): law for when, law in e["words"] for p in when}
    assert by_phrase[(questions.root("alga"),)] == "darbo užmokestis"
    assert ("=suns",) in by_phrase and (questions.root("sunus"),) not in by_phrase  # a dog, not a son
