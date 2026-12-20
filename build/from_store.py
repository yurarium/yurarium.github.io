#!/usr/bin/env python3
"""Turn the published store into what this site serves. STORE-PLAN §11.

WHAT CROSSES THE LINE IS A FILE WITH A VERSION ON IT. `yurison` compiles the corpus and publishes
`corpus.sqlite`; everything about how a reader is served it is decided here. The pipeline repository
has no path that names this one, and this repository has no opinion about how the corpus is
gathered.

NO GUARANTEE OF FORMAT IS OFFERED, which is the project owner's ruling and is why this checks the
stamp rather than trusting it. A store whose schema digest this build does not know is refused
outright: reading a column that has moved would produce a site that is wrong rather than a build
that failed, and a build that failed is the better of the two.

WHAT THIS WRITES. The ten files under `kari/data/`, the pre-rendered entry page for every work,
credit and publisher, and the cache-busting version on the script and the stylesheet. That is the
whole of what a deploy used to be, and it used to live in the pipeline.

    ./build/from_store.py --store corpus.sqlite          write everything
    ./build/from_store.py --store corpus.sqlite --check  say what would change and write nothing

NAMED FOR WHAT IT READS, and not `site.py`, which is a module the standard library already has: an
`import site` anywhere on this path would get whichever came first.
"""
import argparse
import hashlib
import json
import os
import pathlib
import re
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
KARI = ROOT / "kari"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rules                                                            # noqa: E402
import titlecase                                                        # noqa: E402
import namejoin                                                         # noqa: E402

#: CORRECTIONS TO PUBLISHED ROWS THE STORE NO LONGER BUILDS, one row at a time with the reason
#: written down. The carry below keeps every such row as it was published, because an update that
#: happened does not stop having happened, and nothing else can reach it. `withdrawn` names a row
#: that never was an update: a pager control, a reader's comment. `reclassified` names one that
#: happened and was called the wrong thing, and states what it was. `--regenerate` would do either
#: only by dropping every legitimate carried row of the month.
CORRECTIONS = pathlib.Path(__file__).resolve().parent / "archive-corrections.yaml"
#: THE PUBLISHED ROWS MERGED INTO ANOTHER, kept by this site because the store does not remember
#: them. Relative to `kari/data`; written by `main` and read back on the next build. See
#: `superseded`.
MERGED = "feed/merged.json"
#: What a reclassification may set. A row's dates and address are what it is a record of, and are
#: not corrected here.
RECLASSIFIABLE = ("kind", "kind_basis", "type")


def _day(r):
    return str(r.get("feed_date") or r.get("pub") or "")[:10]


def placed(rows, carried, published):
    """`rows` with each carried row back where the published file had it within its day.

    A CARRIED ROW WENT TO THE FOOT OF ITS DAY. From 2026-12-20 the store orders a day by the
    minute each row was first seen, latest first, and a month file holds only the day: so a row the
    store stopped producing, appended and re-sorted by day, fell below every row of its day, rows
    with no minute included, though the file a reader had seen put it at the top.

    It goes after the nearest row of its day that preceded it in the published file and is still
    listed, which comes first: what a reader saw above it stays above it, whatever the store has
    put between them since. Where none did, before the nearest row of its day that followed it, so a row the store
    added to that day since, which is newer, stays above it. Where no row of its day in the store's
    month was beside it in the published file, it goes last, as does a row the published file never
    held (a merge kept by this site), and the sort by day that follows puts each at the foot of its
    day: below any row the store added to that day since, which is newer. `published` is the
    file's ids in its own order. Where a carried row was in the published file, its place does not
    depend on the order `carried` arrives in; the rest keep the order they arrive in.
    """
    out = list(rows)
    at = {r.get("id"): r for r in out}
    order = {i: n for n, i in enumerate(published)}

    def index(i):
        return next(n for n, r in enumerate(out) if r is at[i])

    for c in (r for r in carried if r.get("id") in order):
        day, pos = _day(c), order[c["id"]]
        before = [i for i in published[:pos] if i in at and _day(at[i]) == day]
        after = [i for i in published[pos + 1:] if i in at and _day(at[i]) == day]
        if before:
            k = index(before[-1]) + 1
        elif after:
            k = index(after[0])
        else:
            k = len(out)
        out.insert(k, c)
        at[c.get("id")] = c
    return out + [r for r in carried if r.get("id") not in order]


def superseded(gone, rows):
    """`(kept, merged)`: the published rows still to carry, and `(row, the row it merged into)`.

    A CHAPTER THE STORE STILL LISTS IS NOT GONE. The pipeline shows one copy of a chapter carried
    on several platforms, and which copy can change after a month is published: 今日はカノジョが
    いないから's 第41話 was published in November from コミックDAYS, in two parts, and from
    3 December the store lists it from 一迅プラス. Carrying the two published rows beside the new
    one showed one chapter three times on 18 November. Ruled by the project owner on 2026-12-04: a
    published row merges into the row that now lists its chapter, so the update stays in the
    archive once.

    THE DROPPED PLATFORM STAYS NAMED, ON EVERY BUILD. The store's `also_on` is recomputed each
    build from the platforms it still holds, so it is no record. `main` keeps the merged rows in
    `MERGED`, considers them again on every build, puts each one's platform back under the
    receiving row's `also_on`, and carries a row again where the store no longer lists its chapter.
    This function only decides the pairs.

    ONLY THE SAME EPISODE, OR THE WHOLE CHAPTER. The folded episode is the same, or the store's row
    is the chapter number alone (第41話) and the published row is that chapter or a part of it, by
    `crossplatform.episode_key`. One part never merges into another, however the part is spelled,
    because neither of them is the whole chapter.

    WITHIN ONE MONTH, from another capture route, within the merge's window of days
    (`crossplatform.merge_releases`). A route is `plat`, so a chapter read through two routes on one
    platform merges too: サンデーうぇぶり's chapters were published once by each, a day apart.
    A row with no episode, which is a work-level row, is never merged: its folded episode is empty,
    which no listed row's is, and it is no chapter's number.
    """
    import unicodedata
    import crossplatform as _cp

    def whole(ep):
        return bool(_cp._NUMBERED.fullmatch(unicodedata.normalize("NFKC", ep or "").strip()))

    def same(r, n):
        """Whether store row `n` is `r`'s chapter: the same episode, or the whole chapter."""
        if _cp.norm(n.get("ep")) == _cp.norm(r.get("ep")):
            return True
        return whole(n.get("ep")) and (_cp.episode_key(r.get("ep")) + "p").startswith(
            _cp.episode_key(n.get("ep")) + "p")

    held = {}
    for n in rows:
        if str(n.get("ep") or "").strip():
            held.setdefault(_cp.norm(n.get("work")), []).append(n)
    kept, merged = [], []
    for r in gone:
        d = _cp._d(r.get("pub"))
        into = next((n for n in held.get(_cp.norm(r.get("work")), ())
                     if d and n.get("plat") != r.get("plat") and _cp._d(n.get("pub"))
                     and abs((_cp._d(n.get("pub")) - d).days) <= _cp.MERGE_WINDOW_DAYS
                     and same(r, n)), None)
        if into is None:
            kept.append(r)
        else:
            merged.append((r, into))
    return kept, merged


def corrections(path=None):
    """`(withdrawn, reclassified)`: `{row id: reason}` and `{row id: (fields, reason)}`."""
    p = pathlib.Path(path or CORRECTIONS)
    if not p.exists():
        return {}, {}
    import yaml
    doc = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    out = {str(e["id"]): str(e.get("why") or "").strip() for e in doc.get("withdrawn") or []}
    re_ = {str(e["id"]): ({k: e[k] for k in RECLASSIFIABLE if k in e},
                          str(e.get("why") or "").strip())
           for e in doc.get("reclassified") or []}
    return out, re_

#: WHERE THE CORPUS'S OWN RULES LIVE, and the dependency runs one way. How a name folds, what a
#: citation may show a reader, where a personal name parts: those are facts about the corpus and
#: they have one home, in the pipeline. This build reads them; the pipeline knows nothing about this
#: repository and has no path that names it. Both are public, so the clone needs no credential.
#:
#: `build/rules.py` IS WHERE FINDING THEM LIVES NOW. It was spelled here and nowhere else, so the
#: four suites in this directory could not import the pipeline's harness and none of them ran.

#: The schema digests this build knows how to read. A store stamped with anything else is refused.
#: More than one is listed while a schema change is in flight, so the two repositories can be
#: updated in either order rather than in lockstep.
#:
#: `5eaea5c57b33455d` adds `work_relation.kind`, `series` for two titles of one series such as
#: 加瀬さん's あさがおと加瀬さん。 and おべんとうと加瀬さん。, which the work page draws as the
#: previous and next in the series rather than as two versions of one story.
#: `514800d93712ae3f` adds `source_health` and `check_result.measure`, and stays listed so a store
#: published before the change is still readable.
#: `488027d7634c5c45` came out with this change, being two schemas old.
#: `2c8a7964d8528cb5` adds `work_carried`: a work no source answers for any more, kept as the last
#: published store held it (the pipeline's PERSISTENCE-PLAN step 6). Nothing here reads it yet; a
#: store carrying it is otherwise the same shape.
#: `db7a3abe349a0f24` adds `offer.standing` and `offer.standing_since` (PERSISTENCE-PLAN steps 4
#: and 5): a source the platform withdrew is drawn on the work page as "No longer on …", and the
#: platforms refusing us are listed on the status page. A store without them draws neither.
#: `b51e53f539a8198e` adds `release.first_seen_at`, the minute a chapter was first seen, which the
#: pipeline's feed emitter sorts each day on so a day's latest additions come first. Nothing here
#: reads it; a store carrying it is otherwise the same shape.
KNOWN_SCHEMAS = ("5eaea5c57b33455d", "0bf35cb71a9c480c", "e695e91aab5e9372", "d38fd8cce4898a71",
                 "2c8a7964d8528cb5", "db7a3abe349a0f24", "b51e53f539a8198e")


def open_store(path):
    """The store, with its stamp checked. Raises where the shape is one this build does not know."""
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.execute("PRAGMA foreign_keys = ON")
    try:
        stamp = dict(db.execute("SELECT key, value FROM store_stamp"))
    except sqlite3.OperationalError:
        raise SystemExit(f"{path} carries no stamp; it is older than STORE-PLAN §11 or not a store")
    if stamp.get("schema") not in KNOWN_SCHEMAS:
        raise SystemExit(
            f"{path} is stamped {stamp.get('schema')!r} and this build knows {KNOWN_SCHEMAS}. "
            "The schema has moved; update `build/from_store.py` rather than reading it anyway.")
    return db, stamp


def files(db, generated):
    """Every file this site is served, as `{path: text}`.

    THE EMITTERS ARE THE CORPUS'S OWN SERIALISATION AND ARE IMPORTED RATHER THAN FORKED. Copying
    them here would make two producers of one fact, which is the fault the pipeline names most
    often; what this repository decides is WHICH files it wants, where they go, and what else a
    reader needs beside them. A site that wanted a different shape would write its own emitter
    against the same tables, and nothing in the pipeline would have to know.
    """
    rules.on_path()
    import emit
    out = {}
    out["credits.json"] = emit.as_text(emit.credits(db, generated))
    out["publishers.json"] = emit.as_text(emit.publishers(db, generated))
    out["feed/credit-keys.json"] = emit.as_compact(emit.credit_keys(db))
    out["index.json"] = emit.as_compact(emit.index(db))
    out["works.json"] = emit.as_text(emit.works(db))
    # TITLES IN TITLE CASE, ruled 2026-11-11. The store keeps the capitals each source printed and
    # a reader is shown title case; see titlecase.py, which is the one place that decides it.
    names = emit.names(db, generated)
    for rec in (names.get("titles") or {}).values():
        titlecase.present(rec)
    out["feed/names.json"] = emit.as_text(names)
    # A ROW'S NAME RECORD SHIPS ONLY WHERE IT DIFFERS from the names entry the interface would find
    # anyway: 3.2 MB of this file repeated names.json, which the first screen already loads.
    series = titlecase.present_rows(emit.series(db, generated))
    namejoin.drop(series, names)
    out["series.json"] = emit.as_text(series)
    for name, text in emit.feed_files(db).items():
        out[name] = (emit.as_text(titlecase.present_rows(json.loads(text)))
                     if name.endswith(".json") else text)

    # ── THE RUN'S REPORT ON ITSELF, §13 ──────────────────────────────────────────────────────
    #
    # THESE THREE ARE NOT THE CORPUS AND THE SITE SERVES THEM ANYWAY. `app.js` reads `run.json`
    # for the date this pipeline began watching, and the status page is built from `status.json`
    # entire. They used to be copied across by `deploy.sh`; §11 removed that step and nothing
    # replaced it, so all three froze on 2026-08-13 while the corpus beside them moved on. A page
    # reporting on a run that is not the run that produced the data around it is worse than a
    # missing page, because it answers.
    #
    # `status.py` STAYS THE ONE PRODUCER OF THE STATUS DOCUMENT and only its inputs moved. A
    # second assembler here would be a second answer to what the run did.
    import status
    out["run.json"] = emit.as_text(emit.run(db))
    out["checks.json"] = emit.as_text(emit.checks(db))
    # THE PREVIOUS DOCUMENT IS THE ONE THING THE STORE CANNOT HOLD, being the file about to be
    # replaced and the only record of the run before this one. `since_last` is computed from it.
    was = KARI / "data" / "status.json"
    previous = json.loads(was.read_text(encoding="utf-8")) if was.exists() else None
    out["status.json"] = emit.as_text(status.from_store(db, previous))
    return out


#: Each page that loads a script, and the assets it loads. The status page was left out, so a
#: returning reader could run a cached `app-status.js` against a freshly built `status.json`.
PAGE_ASSETS = {"index.html": ("app.js", "app.css"), "status.html": ("app-status.js", "app.css")}


def cache_bust():
    """The scripts and the stylesheet, versioned from their own content, on every page.

    `index.html` ASKED FOR A NUMBER NOBODY COMPUTED. It was written by hand and last moved on
    2026-08-07 while `app.js` changed a dozen times the same day, so every returning reader kept
    running the script they first loaded. A whole day of interface fixes reached nobody.
    """
    done = []
    for page, assets in PAGE_ASSETS.items():
        path = KARI / page
        if not path.exists():
            continue
        html = path.read_text(encoding="utf-8")
        for asset in assets:
            f = KARI / asset
            if not f.exists():
                continue
            v = hashlib.sha256(f.read_bytes()).hexdigest()[:8]
            html = re.sub(rf'(?<=["\'/]){re.escape(asset)}(\?v=[0-9a-f]+)?', f"{asset}?v={v}", html)
            done.append(f"{page}: {asset}?v={v}")
        path.write_text(html, encoding="utf-8")
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--store", required=True, help="the published corpus.sqlite")
    ap.add_argument("--check", action="store_true",
                    help="say what would change and write nothing")
    ap.add_argument("--adapters", help="the pipeline's adapters/, where the corpus's rules live")
    ap.add_argument("--regenerate", metavar="YYYY-MM", action="append", default=[],
                    help="a month whose published row set may change, said deliberately")
    ap.add_argument("--prune", action="store_true",
                    help="delete data files the store no longer produces, which is never automatic")
    a = ap.parse_args(argv)
    rules.on_path(a.adapters)
    if not rules.present():
        raise SystemExit(rules.missing())

    db, stamp = open_store(a.store)
    generated = stamp.get("generated") or ""
    written = json.loads(json.dumps(files(db, generated)))

    # A STORE THAT CANNOT SAY WHAT THE FEED IS IS A STORE THIS MAY NOT BUILD FROM. The window's
    # width, the first archived month and the run's date live in `run_report`, and a store compiled
    # without them emits no feed at all. That is a broken artefact rather than a corpus with no
    # releases, and the difference is worth refusing over: the day it happened, the site lost its
    # feed and rendered nothing.
    if "feed/current.json" not in written:
        raise SystemExit(f"{a.store} yields no feed window; its `run_report` is empty or its "
                         "releases carry no dates. Refusing to build from it.")

    data = KARI / "data"
    # ── A PUBLISHED MONTH DOES NOT LOSE ROWS, §11 ────────────────────────────────────────────
    #
    # THE ARCHIVE IS RE-DERIVED EVERY BUILD AND WHAT IS LOCKED IS THE ROW SET. A name the store has
    # since corrected reaches a month published before the correction, which is right; an update
    # that HAPPENED does not stop having happened, and a row the store no longer produces is
    # carried forward as it was published rather than dropped.
    #
    # THE ROW SET GROWS AND NEVER SHRINKS, except where a month is named for regeneration, or
    # where a published row's chapter is now listed from another platform and merges into that
    # row (`superseded`, ruled 2026-12-04). What this is not is a freeze: every row the store
    # still produces is rewritten from the store, so a corrected name or a re-read access state
    # reaches the archive on the next build, which is the half that has to keep moving.
    rules.on_path()
    import emit as _emit
    carried, dropped, corrected, merged = [], [], [], []
    _withdrawn, _reclassified = corrections()
    # WHAT HAS BEEN MERGED, KEPT BY THIS SITE. `superseded` drops a published row into the row the
    # store now lists for its chapter, and nothing the store emits remembers that the row existed:
    # its `also_on` is recomputed every build from whatever platforms the store still holds. So the
    # merged rows are kept here, month by month, and every build considers them again with the
    # month's own: the platform each came from goes back under `also_on`, and a row whose chapter
    # the store no longer lists is carried again as it was published.
    _merge_path = data / MERGED
    _merge_was = (json.loads(_merge_path.read_text(encoding="utf-8")).get("months") or {}
                  if _merge_path.exists() else {})
    _merge_now, _merge_seen = {}, set()
    for name, text in list(written.items()):
        if not re.fullmatch(r"feed/[0-9]{4}-[0-9]{2}\.json", name):
            continue
        # A MONTH NAMED FOR REGENERATION IS REBUILT AND KEEPS NOTHING, which is how a row leaves an
        # archive on purpose: 28 preview instalments were removed that way. Everything below is the
        # accident.
        if name[len("feed/"):-len(".json")] in a.regenerate:
            _merge_seen.add(name[len("feed/"):-len(".json")])
            continue
        was = data / name
        if not was.exists():
            continue
        _merge_seen.add(name[len("feed/"):-len(".json")])
        held = {r.get("id"): r for r in (json.loads(was.read_text(encoding="utf-8"))
                                         .get("releases") or [])}
        doc = json.loads(text)
        now = {r.get("id") for r in doc.get("releases") or []}
        gone = [held[i] for i in held if i not in now]
        dropped += [(name, r.get("id")) for r in gone if r.get("id") in _withdrawn]
        gone = [r for r in gone if r.get("id") not in _withdrawn]
        _month = name[len("feed/"):-len(".json")]
        _prior = [r for r in _merge_was.get(_month) or ()
                  if r.get("id") not in now and r.get("id") not in held
                  and r.get("id") not in _withdrawn]
        gone, _into = superseded(
            gone + [{k: v for k, v in r.items() if k != "merged_into"} for r in _prior],
            doc.get("releases") or [])
        # A MERGE ALSO HOLDS WHILE THE ROW IT MERGED INTO IS CARRIED, which is that row's own
        # published copy once the store stops listing it. Only a merge already kept: two carried
        # rows are never paired here, or each would take the other away.
        _was_into = {r.get("id"): r.get("merged_into") for r in _prior}
        _carried = {r.get("id"): r for r in gone}
        _held_on = [(r, _carried[_was_into[r.get("id")]]) for r in gone
                    if _was_into.get(r.get("id")) in _carried]
        gone = [r for r in gone if not any(r is x for x, _n in _held_on)]
        _into += _held_on
        merged += [(name, r.get("id"), n.get("id")) for r, n in _into]
        # EVERY PLATFORM THE MERGED ROW NAMED goes onto the row it merged into: its own, and the
        # ones under its `also_on`, which were the archive's record of where else it ran.
        for r, n in _into:
            names = ({r.get("plat_name") or r.get("plat")} | set(r.get("also_on") or ())) - {
                n.get("plat_name") or n.get("plat"), None, ""}
            if not names <= set(n.get("also_on") or ()):
                n["also_on"] = sorted(set(n.get("also_on") or ()) | names)
        if _into:
            _merge_now[_month] = [dict(r, merged_into=n.get("id")) for r, n in _into]
        for r in gone:
            if r.get("id") in _reclassified:
                fields, _why = _reclassified[r["id"]]
                if any(r.get(k) != v for k, v in fields.items()):
                    corrected.append((name, r["id"], {k: (r.get(k), v) for k, v in fields.items()
                                                     if r.get(k) != v}))
                r.update(fields)
        if not gone and not _into:
            continue
        # THE ROWS THE STORE NO LONGER PRODUCES, KEPT AS PUBLISHED. An update that HAPPENED does
        # not stop having happened, and the store is a snapshot of what the platforms say TODAY:
        # ニコニコ漫画 states one date per work and nothing per chapter, so `nicovideo:56012:<date>`
        # is re-minted the moment that work updates again and its July row ceases to exist; 26 more
        # July rows are one update away from the same. マンガよもんが expires chapters off the site
        # outright. Neither is a correction and both erased a row a reader had seen.
        #
        # THIS USED TO REFUSE THE BUILD AND ASK FOR `--regenerate`, which answers a different
        # question: it accepts the loss rather than preventing it, and the archive eroded a little
        # on every platform that moves an address or retires a chapter. Keeping the row is what the
        # rule always meant.
        # ON THE DATE EACH ROW IS FILED UNDER, which is `feed_date` and not `pub`. The two differ
        # for a row found late, which the pipeline files under the day it was found, and the
        # interface draws each day where that day's first row falls (`byDate` in kari/src). Sorting
        # on `pub` put every such row among the rows of its publication date while it stayed filed
        # under its discovery date, and the day went with it: on 2026-10-03 the September archive
        # held five rows above a newer day and August six, and neither file was out of order by
        # `pub`, which is why reading the dates in the file never showed it.
        doc["releases"] = sorted(placed(doc.get("releases") or [], gone, list(held)),
                                 key=_day, reverse=True)
        # A row carried from a file published before titles were cased is cased with the rest.
        written[name] = _emit.as_text(titlecase.present_rows(doc))
        if gone:
            carried.append((name, len(gone), gone))
    # A MONTH THIS RUN DID NOT REACH KEEPS ITS RECORDS. The store emits only months holding a dated
    # row, so a month can be missing for a night and come back; its merges come back with it. Only
    # a month named for regeneration, which keeps nothing, loses them.
    for _m, _rows in _merge_was.items():
        if _m not in _merge_seen:
            _merge_now[_m] = _rows
    if _merge_now or _merge_path.exists():
        written[MERGED] = _emit.as_text({"months": dict(sorted(_merge_now.items()))})

    # SAID OUT LOUD, EVERY TIME. A carry that printed nothing would be an archive quietly diverging
    # from the store with no way to see it, which is the shape the refusal was protecting against.
    for name, i in dropped:
        print(f"withdrawn: {name}: {i}: {_withdrawn[i]}")
    for name, i, into in merged:
        print(f"merged: {name}: {i} -> {into}: the store lists this chapter from another platform")
    for name, i, changed in corrected:
        print(f"reclassified: {name}: {i}: "
              + ", ".join(f"{k} {a!r} -> {b!r}" for k, (a, b) in changed.items())
              + f": {_reclassified[i][1]}")
    for name, n, gone in carried:
        print(f"carried forward: {name}: {n} published row(s) the store no longer builds")
        for r in gone[:12]:
            print(f"    {r.get('id')}")
        if n > 12:
            print(f"    ... and {n - 12} more")

    changed, same = [], 0
    for name, text in written.items():
        path = data / name
        if path.exists() and path.read_text(encoding="utf-8") == text:
            same += 1
            continue
        changed.append(name)
        if not a.check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    # A FILE THE STORE NO LONGER PRODUCES IS REPORTED, AND DELETED ONLY WHEN ASKED. It used to be
    # deleted outright, on the reasoning that a file the pipeline stopped emitting would otherwise be
    # served for ever. That reasoning holds and the ACTION was still wrong: an emitter that produces
    # NOTHING is indistinguishable here from a pipeline that meant to stop, and one that produced
    # nothing took the feed off the live site. A store with an empty `run_report` is all it took.
    #
    # SO A REMOVAL IS A DELIBERATE ACT NOW, `--prune`, and everything else about this build stays
    # automatic. The cost of leaving a stale file for a day is a file nobody fetches; the cost of
    # deleting a live one is the site.
    # THE THREE REPORT FILES USED TO BE EXEMPT HERE, because nothing built them and the sweep
    # would have deleted what `deploy.sh` had copied. §13 builds them, so they are in `written`
    # like everything else and the exemption would only hide a run that stopped producing one.
    stale = [p for p in sorted(data.rglob("*.json"))
             if str(p.relative_to(data)) not in written]
    for p in stale:
        changed.append(f"{'-' if a.prune else '?'}{p.relative_to(data)}")
        if a.prune and not a.check:
            p.unlink()

    print(f"store  : schema {stamp.get('schema')}, generated {generated or 'unstated'}")
    # THE RUN'S OWN DATE, WHERE A WORKFLOW CAN READ IT. `site.yml` labelled its commit with
    # `date -u +%F`, which is the runner's clock: a run at 09:00 in Japan is still yesterday in
    # UTC, so the commit that published today's corpus was stamped with yesterday's date. The same
    # two clocks were the fault `adapters/facts/dating.today` fixed in the pipeline, and a second
    # clock in the publisher is the same fault a second time. The store states when it was
    # compiled and this is that answer, written where a shell step can pick it up.
    if os.environ.get("GITHUB_OUTPUT") and generated:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            fh.write(f"generated={generated}\n")
    print(f"data   : {len(changed)} file(s) {'would change' if a.check else 'written'}, "
          f"{same} unchanged")
    for name in changed:
        print(f"       : {name}")
    if a.check:
        return 1 if changed else 0

    import pages
    import stubs
    stubs.main(["--series", str(data / "series.json"), "--site", str(KARI),
                "--names", str(data / "feed" / "names.json")])
    pages.main(["--build", str(data), "--site", str(KARI)])
    got = cache_bust()
    if got:
        print("assets :", " ".join(got))
    return 0


if __name__ == "__main__":
    sys.exit(main())
