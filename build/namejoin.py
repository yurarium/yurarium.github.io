#!/usr/bin/env python3
"""A series row's English name records, shipped on the row only where they say something
`feed/names.json` does not. LOAD-PLAN step 6.

THE ROW'S RECORD IS CHOSEN, NOT LOOKED UP. `names/attach` weighs two candidates for a title and
composes a byline naming several people, so a row's `work_en` or `author_en` can differ from the
entry `names.json` keeps under the same name. Where it does, it stays on the row. Where it is the
same record, it was 3.2 MB of `series.json` repeating what the first screen had already loaded.

THE INTERFACE ALREADY FALLS BACK. `nameFor(kind, raw, existing)` returns the row's record when
there is one and `NAMES[kind][foldKey(raw)]` when there is not, so a dropped record is found
again by the lookup the interface makes for every other string. `foldKey` and the pipeline's
`namekey.fold` agree on every title and byline in the corpus, which `test_namejoin.py` holds.

ONE RULE, BOTH WAYS. `drop` is what the build ships and `rejoin` is what a reader of the shipped
file gets back, and the stub pages, written in Python from the shipped file, use `rejoin` so they
show what the interface shows.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rules                                                            # noqa: E402

#: The row field, the `names.json` population it is keyed in, and the spelling the interface
#: looks it up by. The byline is trimmed because `nameFor('authors', (r.author || '').trim(), …)`
#: trims it; the title is not, because `nameFor('titles', r.work, …)` does not.
FIELDS = (
    ("work_en", "titles", lambda row: row.get("work") or ""),
    ("author_en", "authors", lambda row: (row.get("author") or "").strip()),
)


def _fold():
    rules.on_path()
    from facts import namekey
    return namekey.fold


def _shared(row, names, fold):
    """The fields of `row` whose record is the one `names` keeps under the row's own spelling."""
    out = []
    for field, kind, raw_of in FIELDS:
        rec, raw = row.get(field), raw_of(row)
        if rec is not None and raw and ((names or {}).get(kind) or {}).get(fold(raw)) == rec:
            out.append(field)
    return out


def repeated(row, names):
    """The name fields of `row` that repeat the record `names` keeps under the row's own spelling:
    what `drop` removes, and what a shipped file should no longer hold."""
    return _shared(row, names, _fold())


def drop(series, names):
    """Remove from every row of `series` the name records `names` already carries. In place;
    returns how many were removed."""
    fold, n = _fold(), 0
    for row in series.get("series") or []:
        for field in _shared(row, names, fold):
            del row[field]
            n += 1
    return n


def rejoin(row, names):
    """`row` with every name record it does not carry looked up in `names`, as the interface does."""
    fold, out = _fold(), dict(row)
    for field, kind, raw_of in FIELDS:
        raw = raw_of(row)
        if out.get(field) is None and raw:
            rec = ((names or {}).get(kind) or {}).get(fold(raw))
            if rec is not None:
                out[field] = rec
    return out
