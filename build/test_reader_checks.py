#!/usr/bin/env python3
"""reader_checks.py: the checks over what a reader is shown, and the shape of the suite itself.

COVERS = ['build/reader_checks.py']

WHAT IS ASKED HERE AND WHAT IS ASKED THERE. `reader_checks.py --store …` plants four canaries in a
real context every run, so the checks that need the corpus are proved against it where the corpus
is. What that cannot reach is the SUITE: whether a budget has a ceiling to exceed, whether a canary
names a check anybody runs, whether a check that cannot read its subject says so. Every one of
those is a way for the whole report to come out green while asking nothing, and none of them needs
a compiled store to answer.

THE ONE THAT ALREADY HAPPENED. `every renderer is ruled` derives its renderer set from the shipped
`app.js`, found through `YURARIUM_SITE`, which no workflow set: the read raised, the check caught
every exception and returned no violations, and it printed `ok` on every published build while
`workLabelText` sat unruled. STANDING-INSTRUCTIONS §4 is what that broke, and the check now names
what it could not read. This is what holds it to that.
"""
import inspect
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rules                                                    # noqa: E402
rules.on_path()                    # the pipeline's harness, and this repository as the site
import reader_checks as rc                                      # noqa: E402
import testkit                                                  # noqa: E402

COVERS = ["build/reader_checks.py"]


def unattended(s):
    """The flag is what lets a few by: without it one violation refuses, as a person's run should."""
    import contextlib
    import io
    import tempfile
    q, b = "no name is spelled with question marks", "full-width forms in English renderings"
    was = rc.INVARIANTS, rc.BUDGETS, rc.context, rc.canaries
    try:
        rc.context, rc.canaries = (lambda store: {}), (lambda ctx: True)
        with tempfile.TemporaryDirectory() as d:
            found = pathlib.Path(d, "f.md")

            def go(rows, count, *flag):
                rc.INVARIANTS = [(q, lambda ctx: [f"name {i}" for i in range(rows)])]
                rc.BUDGETS = [(b, lambda ctx: rc.RECORDED[b] + count, "why")]
                found.unlink(missing_ok=True)
                with contextlib.redirect_stdout(io.StringIO()):
                    rc_ = rc.main(["--store", "x", *flag])
                return rc_, found.read_text(encoding="utf-8") if found.exists() else None
            by = ("--unattended", str(found))
            s.eq([go(1, 0)[0], go(0, 1)[0]], [1, 1], "with a person there, one of either refuses")
            s.eq([go(1, 0, *by)[0], go(0, 1, *by)[0], go(26, 0, *by)[0], go(0, 26, *by)[0]],
                 [0, 0, 1, 1], "with nobody, a few are let by and many are not")
            s.check("name 0" in go(1, 0, *by)[1] and b in go(0, 1, *by)[1],
                    "and what was let by is written down")
            s.eq(go(0, 0, *by), (0, ""), "with nothing written where nothing was")
    finally:
        rc.INVARIANTS, rc.BUDGETS, rc.context, rc.canaries = was


def main(s):
    # A MARKED NAME IS ONE GUESS HOWEVER MANY ROWS DRAW IT, so the count does not climb as its
    # works publish. 989 marks were 225 names on 2026-11-08.
    mark = '<sup class="unc floor" title="t">[?]</sup>'
    byline = f"Ikeda Shiori{mark}"
    s.eq(rc.floor_marks([byline] * 40), 1, "a byline drawn on forty rows is one mark")
    s.eq(rc.floor_marks([byline, f"Mori Natsu{mark} / Ikeda Shiori{mark}"]), 3,
         "two renderings are counted each, with every mark each one carries")
    s.eq(rc.floor_marks([["a row"], "no mark", byline]), 1,
         "a call answering with rows holds no mark, and a rendering without one adds none")

    # ── WHAT A BUILD WITH NOBODY WATCHING MAY PUBLISH ─────────────────────────────────────────
    q = "no name is spelled with question marks"
    s.check(rc.passes_unattended(q, ["series[].author:x renders as EXVS.??"]),
            "one badly spelled name does not hold back everything else")
    s.check(not rc.passes_unattended(q, [f"name {i}" for i in range(rc.FEW + 1)]),
            "a store that spells them all badly is refused")
    # THE CHECK ITSELF, over a stand-in for the interface that has lost some words.
    g = "every credit role has an English gloss"

    def lost(words, credits, series=(), releases=(), shown="x" + rc.FLOOR_TOKEN):
        was = rc._role_vocabulary, rc._interface
        rc._role_vocabulary = lambda ctx: ["著", "作画", "新職", rc.AND_OTHERS]
        rc._interface = lambda ctx: type("I", (), {"values": staticmethod(
            lambda calls: [shown if r in words else "author" for _, r in calls])})
        try:
            return rc.inv_every_credit_role_has_an_english_gloss(
                {"credits": credits, "series": series, "index": [], "works": [], "releases": releases})
        finally:
            rc._role_vocabulary, rc._interface = was
    people = ([{"credit": f"p{n}", "works": [{"id": f"w{n}", "roles": ["著"]}]} for n in range(rc.FEW + 1)]
              + [{"credit": "q", "works": [{"id": "w1", "roles": ["作画", "新職"]}, {"id": "w2", "roles": []}]}])
    got = {w: lost(w, people) for w in ("新職", "著", "")}
    s.eq([(len(x), rc.passes_unattended(g, x)) for x in got.values()], [(1, True), (rc.FEW + 1, False), (0, True)],
         "a new job on one book is published as a marked guess; a common word lost from the table is not")
    s.check("q on w1" in got["新職"][0], "and the credit is named")
    drawn = [{"id": f"w{n}", "author": "[作画]山田花子"} for n in range(rc.FEW)]
    s.eq([rc.passes_unattended(g, lost(("作画",), c, drawn)) for c in ([], people)], [True, False],
         "the bylines stating it are counted with the credits")
    feed = [{"id": f"r{n}", "work": "長い連載", "author": "[作画]山田花子"} for n in range(rc.FEW * 4)]
    s.eq(lost(("作画",), [], releases=feed), ["作画 has no English gloss in kari/app.js, stated by releases 長い連載"],
         "one book is one place, however many chapters it has")
    s.eq(lost((rc.AND_OTHERS,), [], [{"id": "w1", "author": "山田花子 他"}, {"id": "w2", "author": "山田花子"}]),
         ["ほか has no English gloss in kari/app.js, stated by series w1"],
         "the words for people not named are asked for too, however the field writes them")
    s.eq(lost(("作画",), [], [{"id": "w1", "author": "[作画]山田花子 他"}]),
         ["作画 has no English gloss in kari/app.js, stated by series w1"],
         "and a job beside those words is still counted")
    s.check(rc.AND_OTHERS in rc._role_vocabulary({k: [] for k in ("index", "works", "series", "releases", "credits")}),
            "and they are in the vocabulary, though no field states them as a role")
    s.eq([w for w, _f in rc._bylines({"index": [{"id": "C1", "c": "a"}], "works": [{"work_id": "W1", "creator": "b"}],
                                      "series": [{"id": "w1", "author": "c"}, {"id": "w2", "author": ""}],
                                      "releases": [{"work": "x", "author": "d"}]})],
         ["index C1", "works W1", "series w1", "releases x"], "every list a byline is shown in is read")
    s.eq([rc.passes_unattended(g, lost(("新職",), people, shown=x)) for x in ("新職", "新職" + rc.FLOOR_TOKEN)],
         [False, False], "a job left in Japanese is refused at one, marked or not")
    s.eq(lost("新職", people[:1]), ["新職 has no English gloss in kari/app.js"],
         "a job no credit states yet is still reported")
    s.check(not rc.passes_unattended("every renderer is ruled", ["x is in neither list"]),
            "a fault in this repository's own code is refused, however few")
    unasked = [x for n, fn in rc.INVARIANTS if n in rc.OF_ROWS
               for x in re.findall(r'"([^"]*(?:nothing|cannot|could|KIND)[^"]*)"\]', inspect.getsource(fn))]
    s.check(len(unasked) >= 5, "the checks over rows say so where they could not read their subject")
    s.eq([x for x in unasked if rc.passes_unattended(q, [x])], [],
         "and a build is refused on any of those, since the check found nothing by asking nothing")
    s.eq(sorted(rc.OF_ROWS - {n for n, _ in rc.INVARIANTS}), [], "each check let by is one that runs")
    f = "full-width forms in English renderings"
    s.eq([rc.within_reach(f, 45, 44), rc.within_reach(f, 971, 44),
          rc.within_reach("publisher keys the interface misses", 1, 0)], [True, False, False],
         "a budget the data moves may be a little over; far over, or one the code moves, is refused")
    s.check(not rc.passes_unattended("every update kind has a badge", ["new-chapter"])
            and not rc.passes_unattended("a link goes where its label says", ["w1"]),
            "nor is one finding let by that stands for every update, or sends a reader elsewhere")
    unattended(s)

    import tempfile

    # ── THE SUITE'S OWN SHAPE ─────────────────────────────────────────────────────────────────
    #
    # A BUDGET WITH NO CEILING IS NEVER EXCEEDED. `main` compares against `RECORDED[name]` and
    # skips the comparison where there is none, so a budget added without a number reports its
    # count every run and blocks nothing, which reads exactly like a budget that is being kept.
    budgets = [name for name, _fn, _why in rc.BUDGETS]
    s.eq([b for b in budgets if b not in rc.RECORDED], [],
         "every budget has a recorded ceiling, or it enforces nothing")
    s.eq(sorted(set(rc.RECORDED) - set(budgets)), [],
         "and every recorded ceiling belongs to a budget that is still measured")

    # ONE NAME PER CHECK, because the report is read by name and the store the pipeline keeps is
    # keyed on it. Two checks sharing one would report as each other.
    names = [n for n, _ in rc.INVARIANTS] + budgets
    s.eq(sorted(n for n in set(names) if names.count(n) > 1), [],
         "no two checks answer to the same name")

    # A CANARY FOR A CHECK NOBODY RUNS PROVES NOTHING, and it would sit there looking like proof.
    # `canaries` plants each fault as it really arrived and fails the run when a check does not
    # notice; this asks the question one level up, whether the check it names is in the list.
    planted = {line.split('("')[1].split('"')[0]
               for line in inspect.getsource(rc.canaries).splitlines()
               if line.strip().startswith('("')}
    s.check(planted, "the self-test plants canaries at all")
    s.eq(sorted(planted - {n for n, _ in rc.INVARIANTS}), [],
         "and every one of them names an invariant this suite actually runs")

    # ── A CHECK THAT CANNOT READ ITS SUBJECT SAYS SO, §4 ──────────────────────────────────────
    sys.path.insert(0, str(rc.ADAPTERS))
    import interface
    was = interface.APP_JS
    try:
        interface.APP_JS = pathlib.Path("/nonexistent/kari/app.js")
        got = rc.inv_every_renderer_is_ruled({})
        s.eq(len(got), 1, "with no interface to read, the check reports rather than passing")
        s.check("could not be read" in got[0] and "FileNotFoundError" in got[0],
                "and says what stopped it, which is how §4 was broken here in the first place")
    finally:
        interface.APP_JS = was
    s.eq(rc.inv_every_renderer_is_ruled({}), [],
         "and with the shipped interface in front of it, every renderer is ruled")

    # ── THE SHIPPED SCRIPT IS THE DERIVATION OF ITS SOURCE ────────────────────────────────────
    #
    # The checks run the real `app.js` in a Node vm, so what they verify is what ships. That holds
    # only while the shipped file is exactly the sources, which is what this asks.
    s.eq(rc.inv_the_interface_is_the_derivation_of_its_source({}), [],
         "the interface this repository serves is what its sources concatenate to")
    kari = rc.KARI
    try:
        with tempfile.TemporaryDirectory() as d:
            rc.KARI = pathlib.Path(d)
            (rc.KARI / "src").mkdir()
            (rc.KARI / "src" / "10-a.js").write_text("a\n", encoding="utf-8")
            (rc.KARI / "app.js").write_text("a\n", encoding="utf-8")
            s.eq(rc.inv_the_interface_is_the_derivation_of_its_source({}), [],
                 "a tree whose script matches its source passes")
            (rc.KARI / "src" / "10-a.js").write_text("a2\n", encoding="utf-8")
            got = rc.inv_the_interface_is_the_derivation_of_its_source({})
            s.eq(len(got), 1, "an edited source with no rebuild is caught")
            s.check("build-app.py" in got[0], "and the reader is told what to run")
    finally:
        rc.KARI = kari

    # ── THE PROSE A READER MEETS ──────────────────────────────────────────────────────────────
    #
    # The documentation ships so a third party can pick the project up, which makes it part of the
    # deliverable. This runs the pipeline's lint over the pages a reader opens, and it parses the
    # lint's own markers: an earlier version split on an em dash, so a change to the lint's output
    # separator would have made the check silently vacuous.
    s.eq(rc.inv_no_stock_phrasing_in_public_text({}), [],
         "the pages this site serves carry none of it")
    text = rc.READER_TEXT
    try:
        with tempfile.TemporaryDirectory() as d:
            clean = pathlib.Path(d) / "clean.md"
            clean.write_text("The corpus holds 3,038 works. Each carries the source it came "
                             "from.\n", encoding="utf-8")
            rc.READER_TEXT = [clean]
            s.eq(rc.inv_no_stock_phrasing_in_public_text({}), [],
                 "prose that says things is left alone")
            bad = pathlib.Path(d) / "bad.md"
            bad.write_text("This project is a testament to what a small database can do. Let us "
                           "delve into the rich tapestry of yuri publishing.\n", encoding="utf-8")
            rc.READER_TEXT = [bad]
            s.check(len(rc.inv_no_stock_phrasing_in_public_text({})) >= 2,
                    "and prose that performs is reported, one finding per phrase")
    finally:
        rc.READER_TEXT = text

    # ── THE FEED IS NEWEST FIRST ──────────────────────────────────────────────────────────────
    #
    # A row filed under a late discovery date carries `feed_date` and an older `pub`, and the order
    # that matters is the first: that is the date the interface draws its day under. The second
    # list is 2026-10-03's `feed/current.json` in miniature, a 27 Sep row standing among 3 Oct.
    ordered = [{"work": "a", "pub": "2026-09-19", "feed_date": "2026-10-03"},
               {"work": "b", "pub": "2026-10-03", "feed_date": "2026-10-03"},
               {"work": "c", "pub": "2026-10-02", "feed_date": "2026-10-02"}]
    s.eq(rc.inv_the_feed_is_newest_first({"feeds": {"feed/current.json": ordered}}), [],
         "a feed ordered by the date each row is filed under passes, whatever its `pub`")
    lifted = [ordered[0], {"work": "lifted", "pub": "2026-09-27", "feed_date": "2026-09-27"},
              ordered[1], ordered[2]]
    got = rc.inv_the_feed_is_newest_first({"feeds": {"feed/current.json": lifted}})
    s.eq(len(got), 1, "one row out of place is one finding")
    s.check(got and "lifted" in got[0], "and it names the row that moved, not its neighbour")

    # ── A SERIES ROW REPEATS NO NAME RECORD (LOAD-PLAN step 6) ───────────────────────────────
    sys.path.insert(0, str(pathlib.Path(rc.__file__).resolve().parent))
    import namejoin
    fold = namejoin._fold()
    names = {"titles": {fold("やがて君になる"): {"en": "Bloom Into You"}}, "authors": {}}
    clean = [{"id": "w1", "work": "やがて君になる"},
             {"id": "w2", "work": "やがて君になる", "work_en": {"en": "A Composed Rendering"}}]
    s.eq(rc.inv_a_series_row_repeats_no_name_record({"series": clean, "names_shipped": names}), [],
         "rows resting on names.json, or carrying a record of their own, pass")
    got = rc.inv_a_series_row_repeats_no_name_record(
        {"series": clean + [{"id": "w3", "work": "やがて君になる", "work_en": {"en": "Bloom Into You"}}],
         "names_shipped": names})
    s.eq(got, ["w3: work_en"], "a row carrying the record names.json holds is named, with its field")

    # ── A BUDGET THAT REPORTS AND DOES NOT GATE ───────────────────────────────────────────────
    #
    # `REPORTED` exists because one budget's population is a rolling window under a floor, so it
    # blocked two deploys over a name that was correctly rendered. Taking a number off the gate is
    # exactly the change that can quietly take it out of the run altogether, so what is asserted
    # here is both halves: an overrun does not fail, AND it still says so where somebody sees it.
    for name in rc.REPORTED:
        s.check(any(b[0] == name for b in rc.BUDGETS),
                f"{name} is a budget that exists, so REPORTED names no ghost")
        s.check(name in rc.RECORDED,
                f"{name} keeps a recorded value, which is what an overrun is measured against")

    # RUN THE REAL LOOP over a stub context, because the decision lives in `main` and a test that
    # reimplemented the branch would agree with itself. The store is stubbed out to the point where
    # the budget functions are replaced, which is what lets this run offline.
    import io, contextlib
    reported = sorted(rc.REPORTED)[0]
    budgets, recorded, canaries, ctxfn = rc.BUDGETS, rc.RECORDED, rc.canaries, rc.context
    try:
        rc.BUDGETS = [(reported, lambda _c: 500, "the window moved")]
        rc.RECORDED = {reported: 1}
        rc.INVARIANTS_SAVED = rc.INVARIANTS
        rc.INVARIANTS = []
        rc.canaries = lambda _c: True
        rc.context = lambda _s: {}
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = rc.main(["--store", "unread"])
        out = buf.getvalue()
        s.eq(code, 0, "a reported budget over its recorded value does not fail the build")
        s.check("::warning" in out, "and the run is told, which is the whole of its audience now")
        s.check("500" in out and "note" in out, "and the number itself is printed")

        # THE OTHER HALF, because not gating on a VALUE must not become not noticing a MEASUREMENT
        # that did not happen. A reported budget that cannot be measured is still a broken measure.
        rc.BUDGETS = [(reported, lambda _c: rc.UNMEASURED, "the window moved")]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = rc.main(["--store", "unread"])
        s.eq(code, 1, "a reported budget that could not be measured still fails")
    finally:
        rc.BUDGETS, rc.RECORDED, rc.canaries, rc.context = budgets, recorded, canaries, ctxfn
        rc.INVARIANTS = rc.INVARIANTS_SAVED


if __name__ == "__main__":
    sys.exit(testkit.run(main, __file__))
