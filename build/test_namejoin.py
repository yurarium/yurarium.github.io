#!/usr/bin/env python3
"""namejoin: a row keeps its own name record only where names.json would answer differently.

COVERS = ['build/namejoin.py']

THE FAULT THIS GUARDS. Dropping a record the interface then fails to find would show a reader a
mechanical romanisation, or the Japanese, where the build had a translation. That happens if the
build's fold and the interface's `foldKey` disagree on a name, or if a record that differs from
the names entry is dropped as though it were the same.
"""
import copy
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import namejoin                                                         # noqa: E402
import rules                                                            # noqa: E402
rules.on_path()
import interface                                                        # noqa: E402
import testkit                                                          # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main(s):
    fold = namejoin._fold()
    same = {"en": "Bloom Into You", "basis": "licensed"}
    own = {"en": "A Byline Composed For This Row", "basis": "composed"}
    names = {"titles": {fold("やがて君になる"): same},
             "authors": {fold("仲谷鳰"): {"en": "Nakatani Nio"}}}
    doc = {"series": [
        {"work": "やがて君になる", "work_en": dict(same),
         "author": " 仲谷鳰 ", "author_en": {"en": "Nakatani Nio"}},
        {"work": "やがて君になる", "work_en": dict(own)},
        {"work": "ほかの作品", "work_en": {"en": "Another"}},
    ]}
    shipped = copy.deepcopy(doc)
    s.eq(namejoin.drop(shipped, names), 2, "the two records names.json repeats are dropped")
    rows = shipped["series"]
    s.check("work_en" not in rows[0] and "author_en" not in rows[0],
            "a title, and a byline found under its trimmed spelling, rest on names.json")
    s.eq(rows[1]["work_en"], own, "a record that differs from the names entry stays on its row")
    s.eq(rows[2]["work_en"], {"en": "Another"}, "and so does one names.json has no entry for")
    s.eq([namejoin.rejoin(r, names) for r in rows], doc["series"],
         "and every row read back is the row the build began with")
    s.eq([namejoin.repeated(r, names) for r in doc["series"]], [["work_en", "author_en"], [], []],
         "what a shipped file should no longer hold is named field by field")
    s.eq([namejoin.repeated(r, names) for r in rows], [[], [], []],
         "and a file the build wrote holds none of it")

    # THE INTERFACE FINDS WHAT WAS DROPPED. Asked through the shipped app.js, as a reader's page
    # asks, with the row carrying no record of its own.
    try:
        got = interface.render([("nameFor", "titles", "やがて君になる", None),
                                ("nameFor", "authors", "仲谷鳰", None)], names=names)
    except interface.Unavailable as e:
        s.check(None, f"node is needed to run the shipped interface and is not available: {e}")
        return
    s.eq([g.get("value") for g in got], [same, {"en": "Nakatani Nio"}],
         "the interface's own lookup returns the record that was dropped")

    # AND IT FOLDS AS THE BUILD DOES, on every name the shipped Works list carries.
    series = ROOT / "kari" / "data" / "series.json"
    if not series.exists():
        s.check(None, "kari/data/series.json is needed to compare the folds and is absent")
        return
    rows = json.loads(series.read_text(encoding="utf-8")).get("series") or []
    raws = sorted({raw_of(r) for r in rows for _f, _k, raw_of in namejoin.FIELDS} - {""})
    got = interface.render([("foldKey", x) for x in raws],
                           names={"titles": {}, "authors": {}, "phrases": {}})
    bad = [x for x, g in zip(raws, got) if g.get("value", g.get("html")) != fold(x)]
    s.check(len(raws) > 1000, "the shipped Works list has names to compare")
    s.eq(bad[:5], [], "foldKey and the build's fold agree on every title and byline")


if __name__ == "__main__":
    sys.exit(testkit.run(main, __file__))
