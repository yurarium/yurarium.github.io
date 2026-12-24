#!/usr/bin/env python3
"""Display-time transforms must not reach the markup they are carried in.

COVERS = ['kari/src/10-names.js', 'kari/src/20-app.js']

THE FAULT THIS IS FOR. `T()` runs `curly()` and `respell()` over whatever it is handed, because it
exists to set the interface's own prose. `publisherPartsHtml` handed it a publisher CHIP, which is
an anchor, so `class="wplink pub"` came back `class=“wplink pub”` and
`href="/kari/publisher/h00004/"` came back wrapped in curly quotes. Every distributor link on the
site resolved to a path that does not exist, and 208 records carry a distributor. The same call
printed the name twice in 併記, because `T` joins its two arguments.

WHY A RENDERED-OUTPUT TEST AND NOT A READING OF THE SOURCE. The bug is invisible in the source: the
line looked like every other bilingual label. It is only visible in what node produces, which is
what this asks for.

OFFLINE. node is handed a file path and a request on stdin. Where node is not installed nothing
here asserts, and the runner reports that as vacuous rather than as a pass.
"""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rules                                                    # noqa: E402
rules.on_path()                    # the pipeline's harness, and this repository as the site
import interface                                                        # noqa: E402
import testkit                                                          # noqa: E402

#: A publisher record shaped like the ones that broke: a house, a distributor, and an imprint.
#: 一迅社 is published by itself and distributed by 講談社, which is the real arrangement.
WITH_DISTRIBUTOR = {"publisher": "一迅社", "distributor": "講談社", "imprint": "百合姫コミックス"}

#: Names keyed as the build keys them, so the chips carry ids and render as anchors. An anchor is
#: the point: a chip with no `href` has no attribute for `curly` to break.
NAMES = {
    "titles": {"citrus": {"en": "citrus", "basis": "official-jp",
                          "en_forms": {"official-jp": "citrus"}}},
    "publishers": {
        "一迅社": {"en": "Ichijinsha", "basis": "romaji", "id": "h00012"},
        "講談社": {"en": "Kodansha", "basis": "romaji", "id": "h00004"},
        "百合姫コミックス": {"en": "Comic Yuri Hime", "basis": "romaji", "id": "h00090"},
    },
}

CURLY = "“”‘’"


def attributes_of(html):
    """Every `name="value"` the markup declares, as raw text, for inspection."""
    return re.findall(r'(\w[\w-]*)="([^"]*)"', html)


def withdrawn(s):
    """A source the platform withdrew reads in the owner's words, with the day it was last seen."""
    src = {"platform": "裏サンデー", "standing": "withdrawn", "standing_since": "2026-12-02",
           "retrieved": "2026-11-30"}
    names = {"titles": {}, "platforms": {"裏サンデー": "Ura Sunday"}}
    got = [interface.render([("withdrawnLabel", src)], names=names, prefs={"LANG": lang})[0]["text"]
           for lang in ("en", "ja")]
    s.check(got[0].startswith("No longer on Ura Sunday") and "last seen 2026-11-30" in got[0],
            f"English says no longer on the platform and when it was last seen: {got[0]!r}")
    s.check("掲載は終了" in got[1] and "2026-11-30" in got[1], f"and the Japanese says it too: {got[1]!r}")


def main(s):
    try:
        interface.render([("publisherPartsHtml", WITH_DISTRIBUTOR)], names=NAMES,
                         prefs={"LANG": "en"})
    except interface.Unavailable as e:
        s.check(None, f"node is needed to run the shipped interface and is not available: {e}")
        return
    withdrawn(s)

    def parts(lang):
        got = interface.render([("publisherPartsHtml", WITH_DISTRIBUTOR)], names=NAMES,
                               prefs={"LANG": lang})
        return got[0]["html"], got[0]["text"]

    # ── the markup survives the transform ──────────────────────────────────────────────────────
    for lang in ("en", "ja", "both"):
        html, _ = parts(lang)
        s.check(not any(c in html for c in CURLY),
                f"in {lang}, no typographic quote reaches the markup a chip is built from")
        hrefs = [v for k, v in attributes_of(html) if k == "href"]
        s.check(hrefs, f"in {lang}, the distributor is a link at all")
        s.check(all(h.startswith("/") or h.startswith("http") for h in hrefs),
                f"in {lang}, every href is an address and not a quoted copy of one: {hrefs}")

    # THE DISTRIBUTOR'S OWN LINK, which is the one that was broken while its neighbour was intact.
    html, _ = parts("en")
    s.check("/kari/publisher/h00004/" in html,
            "the distributor's link points at the publisher page it names")

    # ── the name is not printed twice in 併記 ───────────────────────────────────────────────────
    _, text = parts("both")
    s.eq(text.count("講談社"), 1,
         "a distributor is named once in 併記, not once per language")
    s.check("（発売）" in text, "and is still marked as the distributor")

    # ── a separator is punctuation ─────────────────────────────────────────────────────────────
    # `T('・', ' · ')` renders `・ / ·` in 併記, which is why the two lists that still used it were
    # showing the separator itself in two languages. `SEP` is the mark; nothing may translate it.
    app = pathlib.Path(interface.APP_JS).read_text(encoding="utf-8")
    # THE CALL AND NOT THE MENTION. The comments that record this fault quote it verbatim, so a
    # bare substring count reads its own documentation as two more instances of the bug.
    s.eq(len(re.findall(r"join\(\s*T\('・'", app)), 0,
         "no list in the shipped interface joins its items on a translated separator")
    s.check("const SEP" in app, "and the separator every list uses is defined once")

    # ── two identical lines are one line ───────────────────────────────────────────────────────
    # 127 works are titled in Latin alone, so 併記 stacked `citrus` over `citrus`. `recWorkRows` is
    # a real list renderer that wraps its rows in `bilingual`, which is the function under test;
    # `workLabel` answers in ONE language by design and would prove nothing about stacking.
    series = {"series": [{"id": "w1", "work": "citrus"}, {"id": "w2", "work": "雨夜の月"}]}
    names = {"titles": dict(NAMES["titles"],
                            **{"雨夜の月": {"en": "the moon on a rainy night", "basis": "official-jp",
                                          "en_forms": {"official-jp": "the moon on a rainy night"}}})}
    got = interface.render([("recWorkRows", ["w1"], {}, {}), ("recWorkRows", ["w2"], {}, {})],
                           names=names, prefs={"LANG": "both", "SERIES": series})
    s.eq(got[0]["text"].strip().count("citrus"), 1,
         "a title that is the same in both languages is shown once in 併記")

    # AND A TITLE THAT DIFFERS IS STILL STACKED, or the rule above is just suppression.
    s.check("雨夜の月" in got[1]["text"] and "moon" in got[1]["text"],
            "a title whose two languages differ still shows both")
    # A JOB NOBODY HAS TRANSLATED CARRIES THE SAME MARK THERE AS A NAME DOES, and not a bare `[?]`.
    html = interface.render([("recWorkRows", ["w1"], {"w1": "<b>Shokunin[?]"}, {})], names=names,
                            prefs={"LANG": "en", "SERIES": series})[0]["html"]
    s.check('class="unc floor"' in html and "&lt;b&gt;Shokunin<sup" in html,
            "a guessed job on a credit page is marked as a guess")
    # AND ON A BYLINE, and where the word for the people not named is the one the table has lost.
    import tempfile
    field = "雨夜花子(校閲者)/月野太郎(漫画)ほか"
    parts = {"credit_parts": {field: {"p": [{"n": "雨夜花子", "r": "新職"}, {"n": "月野太郎", "r": "漫画"}, {"etc": 1}],
                                      "j": " / "}}}
    people = {"雨夜花子": {"en": "Amayo Hanako", "basis": "official-jp", "id": "c00001"}}
    js = (pathlib.Path(__file__).resolve().parents[1] / "kari" / "app.js").read_text(encoding="utf-8")
    lost, n = re.subn(r"'ほか': '[^']*',?", "", js, count=1)
    s.eq(n, 1, "the table has a word for ほか to lose")
    with tempfile.TemporaryDirectory() as d:
        app = pathlib.Path(d) / "app.js"
        app.write_text(lost, encoding="utf-8")
        drawn = [x["html"] for x in interface.render(
            [("creditLine", {"author": field}), ("creditNames", field), ("credit", field)],
            names=dict(names, authors=people, **parts), prefs={"LANG": "en"}, app_js=str(app))]
    s.eq([len(re.findall(r"(?<!>)\[\?\]", x)) for x in drawn], [0, 0, 0], "every guess in a byline is marked")
    one = dict(names, authors=people, credit_parts={"雨夜花子": {"p": [{"n": "雨夜花子", "r": "漫画"}], "j": ", "}})
    s.eq([re.sub("<[^>]*>", "", x["html"]) for x in interface.render(
              [("creditLine", {"author": "雨夜花子"}), ("creditNames", "雨夜花子")], names=one, prefs={"LANG": "en"})],
         ["Amayo Hanako (manga)", "Amayo Hanako"], "a byline of one person says the job once, and a list of people never")
    two = dict(one, credit_parts={"雨夜花子&月野太郎": {"p": [{"n": "雨夜花子"}, {"n": "月野太郎", "r": "漫画"}], "j": ", "}})
    s.check("(manga)" in interface.render([("authorLabel", {"author": "雨夜花子&月野太郎", "name": True})], names=two,
                                          prefs={"LANG": "en"})[0]["html"], "a credit holding two people is composed")
    unread = interface.render([("creditNames", "雨夜花子")], names=dict(one, authors={}, phrases={"雨夜花子": "Amayo Hanako"}),
                              prefs={"LANG": "en"})[0]["html"]
    s.check("(manga)" not in unread and "unc floor" in unread,
            "nor where nothing is on record for the name, which is marked as a guess")
    # EVERY PLACE THAT DRAWS A CREDIT'S OWN NAME ASKS FOR THE NAME. The tab title and the note of another
    # spelling are drawn by a function that paints a page, which nothing here can call.
    asked = re.findall(r"authorLabel\(\{ author: (?:fact\.credit|w\.as)([^}]*)\}", js)
    s.eq((len(asked), set(asked)), (5, {", name: true "}), "a credit page never states a job as part of the name")
    s.check(all("<sup" in x for x in drawn) and "wplink credit" in drawn[0],
            "and there were guesses in each to mark, the first a byline that links its people")
    volume_names(s)
    quotes(s)


def volume_names(s):
    """A volume with a name of its own is named through the titles map, not romanised as a phrase.

    考幻学入門 is the first of 鈴木りつ短編集's two books. As a designation it reached `phraseOf`
    and an English reader got Kangae Maboroshigaku Nyūmon, the analyser's misreading, while the
    name store held An Introduction to Phantasmology."""
    names = {"titles": {"考幻学入門": {"en": "An Introduction to Phantasmology", "basis": "translated",
                                     "en_forms": {"translated": "An Introduction to Phantasmology"}}},
             "phrases": {"考幻学入門": "Kangae Maboroshigaku Nyūmon", "民宿かがや": "Minshuku Kagaya"}}
    first = {"designation": "考幻学入門", "subtitle": "考幻学入門"}
    placed = {"designation": "(2) -民宿かがや", "subtitle": "民宿かがや", "number_n": 2}

    def label(row, lang):
        return interface.render([("volLabel", row)], names=names, prefs={"LANG": lang})[0]["text"]

    s.eq(label(first, "en"), "An Introduction to Phantasmology",
         "a volume's own name is the English the name store holds for it")
    s.eq(label(first, "ja"), "考幻学入門", "and in Japanese it is what the record calls it")
    s.eq(label(first, "both"), "考幻学入門 / An Introduction to Phantasmology",
         "併記 pairs the two the way a numbered volume's label does")
    s.eq(label(placed, "en"), "vol. 2: Minshuku Kagaya",
         "a name nobody has translated falls back to its romanisation, after the place the "
         "build gave the book, so two books sharing a name are still two rows")
    s.eq(label(placed, "ja"), "(2) -民宿かがや", "and the Japanese keeps the position as written")


def quotes(s):
    """A quoted title that holds an apostrophe is still one pair.

    The pair rule could not span a straight quote, so 'I'll Be Watching the Whole Time' opened on a
    straight quote and closed on a curly one, on nine titles of one anthology."""
    def en(t):
        return interface.render([("curly", t)], prefs={"LANG": "en"})[0]["text"]

    s.eq(en("An SM Yuri Erotic Anthology: 'I'll Be Watching the Whole Time'"),
         "An SM Yuri Erotic Anthology: \u2018I\u2019ll Be Watching the Whole Time\u2019",
         "an apostrophe inside a quoted title no longer breaks the pair around it")
    s.eq(en("'How to Train a Girlfriend Who Can't Wait'"),
         "\u2018How to Train a Girlfriend Who Can\u2019t Wait\u2019",
         "and the same holds where the apostrophe comes late")
    s.eq(en("The Blade 'Manslayer'"), "The Blade \u2018Manslayer\u2019",
         "a plain pair is still a pair, not an apostrophe at its end")
    s.eq(en("The Eguchis' House"), "The Eguchis\u2019 House",
         "and a trailing apostrophe with no partner is still an apostrophe")


if __name__ == "__main__":
    sys.exit(testkit.run(main, "display-transforms"))
