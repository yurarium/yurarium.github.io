#!/usr/bin/env python3
"""One producer per fact in the interface: today, the stored preferences, the Works badge.

COVERS = ['kari/src/00-head.js', 'kari/src/10-names.js', 'kari/src/20-app.js']

THE FAULTS THIS IS FOR. Each was a fact the interface derived twice, with the copies disagreeing.

`predictedRows` kept its own today from `toISOString()`, which is UTC, while the work page used the
reader's local date. Between midnight and 09:00 in Japan an announced chapter date was past on the
work page and not yet overdue on the coming-soon tab. Both then asked the reader's own date, which
is still the wrong day for a Japanese one: a reader in Europe on Sunday evening, when it was Monday
in Japan, saw Sunday's announced chapters as still to come.

'Clear preferences' removed a hand-typed list of keys that left out the name order and the date
format, and the '…' button lit from a second hand-typed list with the same gap.

The Works badge was written once at boot from every row, while the visibility-aware count went to a
hidden span, so the badge counted works the list holds out and never moved.

The releases window opened on a full date and compared it against volumes dated to the month, so a
volume dated '2025-12' fell outside a window opening on '2025-12-01'.

A work deep link with series.json unavailable threw inside the boot, and an unknown work id left
the lists on screen under the work's address with nothing said.

OFFLINE. node is handed the shipped `kari/app.js` and a request on stdin. Where node is not
installed nothing here asserts, and the runner reports that as vacuous rather than as a pass.
"""
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rules                                                    # noqa: E402
rules.on_path()                    # the pipeline's harness, and this repository as the site
import interface                                                        # noqa: E402
import testkit                                                          # noqa: E402

COVERS = ["kari/src/00-head.js", "kari/src/10-names.js", "kari/src/20-app.js"]

# 02:30 on 2 December in Japan, which is still 1 December in UTC.
JST_EARLY = "2026-12-01T17:30:00Z"


def values(calls, **prefs):
    """What each call returned. A scalar comes back as the string the harness made of it, so a
    boolean is `'true'` and a count is `'2'`; a structure comes back as itself."""
    return [r.get("value", r["html"]) for r in interface.render(calls, prefs=prefs)]


def main(s):
    # node inherits this, and Date in the vm reads it. Asia/Tokyo is the reader the fault was about.
    os.environ["TZ"] = "Asia/Tokyo"
    try:
        values([("todayISO", None)])
    except interface.Unavailable as e:
        s.check(None, f"node is needed to run the shipped interface and is not available: {e}")
        return
    app = pathlib.Path(interface.APP_JS).read_text(encoding="utf-8")
    today(s)
    japan_time(s)
    reading_mark(s)
    every_date_noted(s, app)
    withdrawn_sources(s, app)
    releases_window(s)
    preferences(s, app)
    badge(s, app)
    works_fetch(s, app)
    work_page(s)
    tab_bar(s, app)
    lazy_lists(s, app)


def lazy_lists(s, app):
    """A repaint draws the list on screen and the badges of the rest, not every list.

    Startup drew all three lists and then repainted them for the language, which cost the first
    paint about 700 ms on a desktop for tabs nobody had opened."""
    series = {"series": [{"id": "a", "work": "A", "chapters": 3, "sources": [{"platform": "P"}]},
                         {"id": "b", "work": "B", "chapters": 1, "visibility": "rebutted"}]}
    feed = {"releases": [{"work": "A", "ep": "第1話", "date": "2026-12-01", "plat": "P",
                          "type": "chapter"}], "window_days": 14}
    got = values([("repaintAll", None), ("el", "feed"), ("el", "serlist"), ("el", "n-ser"),
                  ("el", "n-feed")], SERIES=series, FEED=feed, INDEX=[])
    s.check("A" in got[1]["innerHTML"], "the list on screen is drawn")
    s.eq(got[2]["innerHTML"], "", "while the Works list, on a tab not shown, is not")
    s.eq(str(got[3]["textContent"]), "1", "yet its badge counts what it would list")
    s.eq(str(got[4]["textContent"]), "1", "and so does the badge of the list on screen")
    body = re.search(r"^function showSelectedTab\(.*?^}", app, re.S | re.M).group(0)
    s.check("paintShownList()" in body, "and showing a tab draws it if it is stale")
    # EVERY REFERENCE, NOT EVERY CALL. `addEventListener('input', renderFeed)` draws it too, and a
    # count of calls alone passed with that listener put back.
    code = re.sub(r"(?<!:)//.*", "", app)                    # a comment naming it is not a call
    s.eq(len(re.findall(r"(?<!function )\brenderFeed\b", code)), 1,
         "and the Updates list is drawn only through LIST_TABS, so no control draws it while hidden")
    rows = [{"d": "2026-11-01", "m": "2026-11", "key": "", "pub": "", "html": "<div>巻</div>"},
            {"d": "2026-11-02", "m": "2026-11", "key": "", "pub": "", "html": "<div>巻</div>",
             "visibility": "rebutted"}]
    got = values([("paintReleases", None), ("el", "rel-list"), ("el", "n-rel")], REL_ROWS=rows)
    s.eq(got[1]["innerHTML"], "", "Releases, hidden, is not drawn")
    s.eq(str(got[2]["textContent"]), "1", "but its badge counts the volumes it would list")
    body = re.search(r"^function paintReleases\(.*?^}", app, re.S | re.M).group(0)
    s.check("r.make()" in body, "and a row's markup is built when it is first drawn")
    # A LIST'S MARK IS CLEARED BEFORE ITS LOAD, so a load that fails has to put it back, or the
    # next visit to the tab finds nothing to do and the failure stays on screen for the visit.
    rel = re.search(r"^async function renderReleases\(.*?^}", app, re.S | re.M).group(0)
    failed = rel[rel.index("catch (e)"):rel.index("return;")]
    s.check("STALE_TABS.add('rel')" in failed,
            "a failed works.json leaves Releases marked, so reopening it tries again")
    # THE NAMES ARE REQUIRED AT BOOT. Fetched with a catch, a failure left NAMES null and every
    # view drew its names as marked romanisations; a series row no longer carries its own.
    boot = app[app.index("Promise.all(["):]
    s.check("REQUIRED('feed/names.json')" in boot and "DATA('feed/names.json').catch" not in app,
            "the boot does not go on without feed/names.json")
    s.check(re.search(r"if \(!names \|\| !names\.titles\) throw", boot),
            "nor with a names file that carries no titles")
    month = re.search(r"^function loadMonth\(.*?^}", app, re.S | re.M).group(0)
    failed = month[month.index(".catch("):]
    s.check("STALE_TABS.add('feed')" in failed,
            "and so does an archived month that fails, for the Updates tab")
    s.check(re.search(r"if \(el\('fmonth'\)\.value === m\)\s*el\('fcount'\)", failed),
            "whose failure is written only while it is the month on screen")
    repaint = re.search(r"^function repaintAll\(.*?^}", app, re.S | re.M).group(0)
    s.check(re.search(r"if \(STALE_TABS\.has\('rel'\)\) renderReleases\(\)", repaint),
            "and a preference change rebuilds the rows of a hidden Releases, for its badge")
    badge = re.search(r"^function feedBadgeCount\(.*?^}", app, re.S | re.M).group(0)
    s.check("activeRows(false)" in badge,
            "the Updates badge asks for the period's rows without starting a load")
    boot = app[app.index("Promise.all(["):]
    s.check(not re.search(r"\brender(Feed|Cat|Series)\(\)", boot),
            "the boot draws no list itself; applyLang's repaint draws the one on screen")


def tab_bar(s, app):
    """The tab bar is shown and hidden from one place, which copes with a page that has none."""
    code = "\n".join(l for l in app.splitlines() if not l.lstrip().startswith(("//", "*", "/*")))
    s.eq(code.count("querySelector('nav')"), 1,
         "one place asks for the tab bar, where there were six and five did not check it exists")
    try:
        values([("setNavHidden", True)])
        s.check(True, "and hiding it on a page with no tab bar does not throw")
    except Exception as e:                                              # noqa: BLE001
        s.check(False, f"and hiding it on a page with no tab bar does not throw: {e}")


def today(s):
    """The reader's today is their own date; whether a Japanese date has come is Japan's."""
    s.eq(values([("todayISO", JST_EARLY)])[0], "2026-12-02",
         "today is the reader's local date, not the UTC one")
    s.eq(values([("daysAheadISO", 31, JST_EARLY)])[0], "2027-01-02",
         "and the coming-soon horizon is counted from it")

    series = {"series": [
        {"id": "w1", "work": "昨日", "state": "ongoing",
         "sources": [{"platform": "P"}], "stated_next": {"next_update": "2026-12-01"}},
        {"id": "w2", "work": "今日", "state": "ongoing",
         "sources": [{"platform": "P"}], "stated_next": {"next_update": "2026-12-02"}},
    ]}
    rows = values([("predictedRows", JST_EARLY)], SERIES=series)[0]
    by = {r["wid"]: r for r in rows}
    s.eq(by.get("w1", {}).get("overdue"), True,
         "an announced date before Japan's today is overdue on the coming-soon tab")
    s.eq(by.get("w2", {}).get("overdue"), False,
         "and Japan's today is still announced, not overdue")
    # THE READER'S CLOCK ON EITHER SIDE OF JAPAN'S. 01:30 on 2 December in Tokyo is still
    # 1 December in London, where 1 December has ended in Japan. 22:30 on 1 December in Tokyo is
    # already 2 December in Auckland, where 1 December has not ended in Japan.
    for tz, at, want, why in (
            ("Europe/London", "2026-12-01T16:30:00Z", [True, False],
             "a reader behind Japan sees a day that has ended in Japan as overdue"),
            ("Pacific/Auckland", "2026-12-01T13:30:00Z", [False, False],
             "and a reader ahead of Japan does not see Japan's today as overdue")):
        os.environ["TZ"] = tz
        try:
            by = {r["wid"]: r for r in values([("predictedRows", at)], SERIES=series)[0]}
            s.eq([by.get("w1", {}).get("overdue"), by.get("w2", {}).get("overdue")], want, why)
        finally:
            os.environ["TZ"] = "Asia/Tokyo"
    # NO SECOND PRODUCER. Any `toISOString()` deciding what today is would be the fault again.
    body = re.search(r"^function predictedRows\(.*?^}", pathlib.Path(interface.APP_JS)
                     .read_text(encoding="utf-8"), re.S | re.M).group(0)
    s.check("japanDayISO(" in body and "new Date()" not in body,
            "predictedRows asks japanDayISO whether a date has passed rather than reading the clock")
    # THE READER'S DATE ONLY WHERE THE READER'S DAY IS MEANT: whether a Japanese day is ahead of
    # theirs, and the date button's tooltip naming their today (painted in applyRomajiVisibility). Whether a Japanese date has come,
    # on the work page's next chapter or a shop's on-sale date, is Japan's day.
    # NOR THE READER'S DATE BY ANOTHER ROUTE: `localDayISO` of a fresh clock is todayISO unnamed.
    s.eq(len(re.findall(r"localDayISO\(\s*new Date\(\s*\)\s*\)", "\n".join(
            pathlib.Path(interface.APP_JS).read_text(encoding="utf-8").splitlines()))), 0,
         "nothing reads the reader's date except through todayISO")
    # Each call is named by the top-level function it sits in.
    lines = pathlib.Path(interface.APP_JS).read_text(encoding="utf-8").splitlines()
    callers, inside = set(), None
    for line in lines:
        m = re.match(r"(?:async )?function (\w+)\(", line)
        inside = m.group(1) if m else inside
        if "todayISO(" in line and not line.startswith("function todayISO("):
            callers.add(inside)
    callers = sorted(callers)
    s.eq(callers, ["aheadOfReader", "applyRomajiVisibility"],
         "the reader's date is asked only whether a day is ahead of theirs and to name their today")


def japan_time(s):
    """A day heading says it is Japan's day only where that day has not yet come for the reader."""
    os.environ["TZ"] = "America/New_York"
    try:
        # 12:30 on 2 December in Tokyo is 22:30 on 1 December in New York.
        at = "2026-12-02T03:30:00Z"
        got = values([("japanTimeNote", "2026-12-02", at), ("japanTimeNote", "2026-12-01", at),
                      ("japanTimeNote", "2026-12-03", at), ("japanTimeNote", "2026-12", at)],
                     LANG="en")
        s.eq(got, ["(Japan time)", "", "", ""],
             "Japan's today is marked in New York while it is still yesterday there; the reader's "
             "own today, a day still to come in Japan, and a month are not")
        heads = values([("dayHeading", "2026-12-02", at), ("dayHeading", "2026-12-01", at)],
                       LANG="en")
        s.check("(Japan time)" in heads[0] and "(Japan time)" not in heads[1],
                "and the heading carries the note, and the reader's own today's heading does not")
        s.eq(values([("jstSpan", "2026-12-02", at), ("jstSpan", "2026-12-01", at)], LANG="en"),
             [' <span class="jst">(Japan time)</span>', ""],
             "a date in a line carries the same note on the same rule")
        s.eq(values([("jstSpan", ["2026-11-20", "2026-12-02"], at)], LANG="en")[0],
             ' <span class="jst">(Japan time)</span>', "and a span says it once when its end is ahead")
    finally:
        os.environ["TZ"] = "Asia/Tokyo"
    os.environ["TZ"] = "Pacific/Auckland"
    try:
        # 12:30 on 2 December in Tokyo is 16:30 on 2 December in Auckland, which is ahead of Japan.
        s.eq(values([("japanTimeNote", "2026-12-02", "2026-12-02T03:30:00Z")], LANG="en")[0], "",
             "a reader ahead of Japan never sees it")
    finally:
        os.environ["TZ"] = "Asia/Tokyo"
    s.eq(values([("japanTimeNote", "2026-12-02", JST_EARLY)], LANG="en")[0], "",
         "a reader in Japan never sees it")


def withdrawn_sources(s, app):
    """A source the platform withdrew is never offered as a place to read the work."""
    series = {"series": [
        {"id": "w3", "work": "移った", "state": "ongoing",
         "sources": [{"platform": "P", "url": "https://p.example/w3", "standing": "withdrawn",
                      "retrieved": "2026-11-30"},
                     {"platform": "Q", "url": "https://q.example/w3"}],
         "stated_next": {"next_update": "2026-12-09", "platform": "P"}},
        {"id": "w3b", "work": "移った後", "state": "ongoing", "url": "https://p.example/w3b",
         "first": "2026-09-01", "latest": "2026-11-25", "chapters": 13,
         "sources": [{"platform": "P", "url": "https://p.example/w3b", "standing": "withdrawn"},
                     {"platform": "Q", "url": "https://q.example/w3b"}],
         "stated_next": {"next_update": "2026-12-09", "platform": "P"}},
        {"id": "w3c", "work": "住所のない", "state": "ongoing", "url": "https://p.example/w3c",
         "first": "2026-09-01", "latest": "2026-11-25", "chapters": 13,
         "sources": [{"platform": "P", "url": "https://p.example/w3c", "standing": "withdrawn"},
                     {"platform": "Q"}]},
        {"id": "w4", "work": "消えた", "state": "ongoing",
         "sources": [{"platform": "P", "url": "https://p.example/w4", "standing": "withdrawn"}],
         "stated_next": {"next_update": "2026-12-09"}},
        {"id": "w5", "work": "断られた", "state": "ongoing",
         "sources": [{"platform": "R", "url": "https://r.example/w5", "standing": "refused"}],
         "stated_next": {"next_update": "2026-12-09"}},
    ]}
    by = {r["wid"]: r for r in values([("predictedRows", JST_EARLY)], SERIES=series)[0]}
    s.check("w3" not in by,
            "a date only the platform that withdrew the work announced is not announced, and with "
            "no rhythm of its own to predict from the work has no row")
    s.eq((by.get("w3b", {}).get("plat"), by.get("w3b", {}).get("url")),
         ("Q", "https://q.example/w3b"),
         "the work is predicted on the platform still carrying it, at that platform's address")
    s.eq((by.get("w3c", {}).get("plat"), by.get("w3c", {}).get("url")), ("Q", None),
         "and where that platform gives no address the row links nothing, never the headline "
         "address chosen before the withdrawn source was set aside")
    s.eq(by.get("w3b", {}).get("also_on"), [], "and the withdrawn platform is not named as also on")
    s.check("w4" not in by, "a work every platform withdrew has no predicted chapter")
    held = {"series": [
        {"id": "h1", "work": "見えない", "state": "slow", "first": "2026-01-01",
         "latest": "2026-06-01", "chapters": 12, "held_since": "2026-08-02",
         "sources": [{"platform": "P", "url": "https://p.example/h1", "retrieved": "2026-08-02"}]},
        {"id": "h2", "work": "見える", "state": "slow", "first": "2026-01-01",
         "latest": "2026-06-01", "chapters": 12,
         "sources": [{"platform": "P", "url": "https://p.example/h2", "retrieved": "2026-08-02"},
                     {"platform": "Q", "url": "https://q.example/h2", "retrieved": "2026-12-01"}]},
        {"id": "h3", "work": "終わった", "state": "completed", "latest": "2026-06-01",
         "sources": [{"platform": "P", "url": "https://p.example/h3", "retrieved": "2026-08-02"}]}]}
    got = {r["wid"] for r in values([("predictedRows", JST_EARLY)], SERIES=held)[0]}
    s.check("h1" not in got and "h2" in got,
            "a work the build holds has no predicted chapter, while one it does not keeps its "
            "prediction")
    whys = values([("stateWhy", w) for w in held["series"]], SERIES=held, LANG="en")
    s.check("as of 2026-08-02; not checked since" in whys[0]
            and not any("not checked" in w for w in whys[1:]),
            "a held work's badge says its state is as of the held day; one in sight, and an ending, "
            "which the build never holds, do not")
    ja = values([("stateWhy", held["series"][0])], SERIES=held, LANG="ja")[0]
    s.check("未確認" in ja and not any(c.isascii() and c.isalpha() for c in ja),
            "and in Japanese it is Japanese throughout")
    for fn in ("renderSeries", "renderWorkPage"):
        body = re.search(rf"^function {fn}\(.*?^}}", app, re.S | re.M).group(0)
        s.check("stateWhy(r)" in body, f"{fn} titles its state badge through stateWhy")
    s.eq(by.get("w5", {}).get("url"), "https://r.example/w5",
         "a refusal is a fact about us, so the work is predicted on that platform as before")
    chip = values([("goneChip", {"platform": "P", "standing": "withdrawn", "chapters": 7,
                                 "retrieved": "2026-11-30"})], LANG="en")[0]
    s.check("No longer on P" in chip and "<a " not in chip and "title=" not in chip,
            "a withdrawn chip names the platform in the owner's words, links nowhere and claims "
            "nothing in a tooltip")
    # EVERY PLACE A SOURCE IS DRAWN ASKS. The catalogue row, the work page's chip and its platform
    # table each draw sources on their own, and one of them forgetting is the fault.
    for fn, mark in (("renderSeries", "goneChip(s)"), ("renderWorkPage", "goneChip(s)"),
                     ("renderWorkPage", "withdrawnLabel(s)"),
                     ("renderWorkPage", "withdrawnFrom(r, (r.stated_next || {}).platform)"),
                     ("predictedRows", "withdrawnFrom(r, (r.stated_next || {}).platform)")):
        body = re.search(rf"^function {fn}\(.*?^}}", app, re.S | re.M).group(0)
        s.check(mark in body, f"{fn} draws a withdrawn source through {mark}")


def releases_window(s):
    """The default twelve months open on a month, and a month-dated volume in it is kept."""
    s.eq(values([("relWindow", "2026-12-01T03:00:00Z")])[0], "2025-12",
         "the window opens on a month, on the reader's clock")
    got = values([("inRelWindow", "2025-12", "2025-12"), ("inRelWindow", "2025-12-01", "2025-12"),
                  ("inRelWindow", "2025-11", "2025-12"), ("inRelWindow", "2025-11-30", "2025-12")])
    s.eq(got[0], "true", "a volume dated to the window's first month is inside it")
    s.eq(got[1], "true", "and so is one dated to a day of that month")
    s.eq(got[2:], ["false", "false"], "while the month before stays out, at either precision")


def preferences(s, app):
    """Every stored key is cleared, and the '…' button lights for everything behind it."""
    stored = set(re.findall(r"'(yurarium\.pref\.[a-z]+)'", app))
    cleared = set(values([("clearablePrefs", None)])[0])
    s.check(stored, "the interface stores preferences under prefixed keys at all")
    s.eq(sorted(stored - cleared), [], "every key the interface stores is one 'clear' removes")
    s.check("lang" in cleared, "and the language, stored unprefixed, is among them")
    s.eq(len(re.findall(r"localStorage\.removeItem\(", app)), 1,
         "and there is one place that removes them")
    s.eq(len(re.findall(r"prefSet\('", app)), 0,
         "no preference is written under a key typed at the call, outside the registry")

    s.eq(values([("morePrefsSet", None)])[0], "false", "the '…' button is dark at the defaults")
    for name, value in (("NAME_ORDER", "given"), ("DATEFMT", "local"), ("ROMAJI_STYLE", "plain"),
                        ("FURIGANA", True), ("DIALECT", "us"),
                        ("EN_ORDER", ["romaji", "licensed", "official-jp", "translated"])):
        s.eq(values([("morePrefsSet", None)], **{name: value})[0], "true",
             f"and lights when {name} is moved off its default")


def badge(s, app):
    """The Works badge counts what the tab lists, with the visibility setting as it stands."""
    series = {"series": [
        {"id": "a", "work": "A", "chapters": 3},
        {"id": "b", "work": "B", "print": [{"madb": "x"}]},
        {"id": "c", "work": "C", "chapters": 1, "visibility": "rebutted"},
        {"id": "d", "work": "D"},
    ]}
    s.eq(values([("serBadgeCount", None)], SERIES=series)[0], "2",
         "a held-out work is not in the badge by default, and a row the tab never lists is not")
    s.eq(values([("serBadgeCount", None)], SERIES=series, VIS_SHOW=True)[0], "3",
         "and it is counted once the reader opts the held-out works in")
    s.eq(len(re.findall(r"el\('n-ser'\)\.textContent\s*=", app)), 1,
         "the badge has one producer")
    s.eq(len(re.findall(r"el\('n-feed'\)\.textContent\s*=", app)), 1,
         "and so does the Updates badge")


def works_fetch(s, app):
    """works.json is fetched in one place, against the app's directory, and a failure is not kept."""
    fetches = re.findall(r"fetch\(([^,]*works\.json[^,]*),", app)
    s.eq(fetches, ["BASE + 'data/works.json'"],
         "works.json is fetched once in the source, against BASE rather than the address bar")
    body = re.search(r"^function worksData\(.*?^}", app, re.S | re.M)
    s.check(body and "DETAIL = null" in body.group(0),
            "and a failed fetch clears the cached promise so the next caller tries again")


def work_page(s):
    """A work address with no series.json, or naming no work, says so instead of throwing."""
    def page(**prefs):
        try:
            got = values([("renderWorkPage", None), ("el", "workpage")], LANG="en", **prefs)
        except interface.Unavailable as e:
            return f"THREW: {e}"
        return (got[1] or {}).get("innerHTML", "")

    s.check("could not be loaded" in page(PAGE_WORK="w00001"),
            "with series.json unavailable a work page says the list could not be loaded")
    s.check("No work answers" in page(PAGE_WORK="w00009",
                                      SERIES={"series": [{"id": "w00001", "work": "A"}]}),
            "and an id no work answers to says so")


def reading_mark(s):
    """An unconfirmed reading is said once, by the [?], and in a short sentence."""
    guess = {"en": "Taiyo Marii", "basis": "romaji", "unverified": True}
    wiki = dict(guess, reading_basis="community-printed")
    html = values([("enHtml", guess, "", True), ("enHtml", wiki, "", True)], LANG="en")
    s.eq(html[0].count("title="), 1, "the name and its [?] do not both say the reading is unconfirmed")
    s.check('title="This reading is unconfirmed."' in html[0], "the [?] says it in one sentence")
    s.check('title="This reading is unconfirmed. It comes from a community-edited database."'
            in html[1], "and names the community database where that is the source")
    body = pathlib.Path(interface.APP_JS).read_text(encoding="utf-8").split("function pubMark(")[1]
    code = "\n".join(l for l in body.split("\n}\n")[0].splitlines()
                     if not l.lstrip().startswith(("//", "*", "/*")))
    s.check("esc('This reading is unconfirmed.')" in code,
            "and a publisher's [?] says the same sentence")


# A date shown with no Japan-time note, and why that is right for it.
UNNOTED = {
    "fmtDate(todayISO()": "the reader's own today, as a tooltip on the date-format button",
    "fmtDate(m)": "a month, which is never ahead of the reader",
    "fmtDate(lead.pub": "a publication date before a later find, so at least a day before Japan's today",
    "fmtDate(r.pub": "the same, on the full list",
    "fmtDate(r.feed_date": "the same row's tooltip, beside that earlier date",
    "fmtDate(r.first, { year: true }) : ''": "the work's span, noted below it through shownDays",
    "fmtDate(r.latest_any": "the same span",
    ".map(d => fmtDate(d": "a related work's span, noted where it is shown with jstSpan([rel.first, rel.latest])",
}


def every_date_noted(s, app):
    """Every Japanese day the interface shows carries the note, or is named here with a reason.

    The footer stopped warning that a date may be a day ahead of the reader, on the strength of each
    such date saying so itself. Two reviews in a row found dates that did not, so a new one has to
    take the note or be argued into UNNOTED."""
    src = pathlib.Path(interface.APP_JS).parent / "src" / "20-app.js"
    lines = src.read_text(encoding="utf-8").splitlines()
    bare = []
    for i, l in enumerate(lines):
        if "fmtDate(" not in l or l.lstrip().startswith(("//", "*", "/*")):
            continue
        if any(k in l for k in UNNOTED):
            continue
        # THE NOTE MUST NAME THE SAME DATE. A window that took any note in it let a date pass on
        # its neighbour's: the print run's first date passed on its delivery date's note below it.
        for arg in re.findall(r"fmtDate\(([\w.]+)", l):
            near = "\n".join(lines[i:i + 8])
            if not re.search(r"(?:jstSpan|aheadOfReader)\(\[?[^)]*?(?<![\w.])" + re.escape(arg) + r"\b",
                             near):
                bare.append(f"{i + 1}: {arg}")
    s.eq(bare, [], "every date shown carries the Japan-time note or a stated reason it needs none")
    # AND NONE IS PRINTED RAW, past fmtDate and so past the scan above. The Works list printed a
    # print-only row's first date as the bare string and was found by review, not by this.
    raw = [f"{i + 1}" for i, l in enumerate(lines)
           if re.search(r"\$\{esc\([\w.]*\.(?:first|latest\w*|pub|published|delivered\w*|read|reviewed"
                        r"|held_since|feed_date|next_\w+)\)\}", l)
           and "datetime=" not in l and "title=" not in l]
    s.eq(raw, [], "no date is printed raw, where the scan for the note cannot see it")


if __name__ == "__main__":
    sys.exit(testkit.run(main, __file__))
