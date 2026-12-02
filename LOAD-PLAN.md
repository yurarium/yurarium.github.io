# Making the first screen load faster

Measured on 2026-12-01 against the live `kari/`, on a fast desktop connection.

**A returning reader** has every data file back as "not modified" by 106 ms and sees the first paint
at 1,196 ms. The second in between is the page building lists:

| step at startup | time | what it draws |
|---|---|---|
| `renderFeed` | 35 ms | Updates, the tab on screen |
| `renderCat` | 59 ms | the catalogue, hidden, about 21,000 elements |
| `renderSeries` | 286 ms | Works, hidden |
| `applyLang` | 375 ms | calls `repaintAll()`, which draws every list a second time |

Parsing the JSON costs about 50 ms for every file together, so it is not the problem on a desktop.
The page ends with about 34,700 elements, of which about 31,000 sit in tabs nobody has opened.

**A first visit** waits for six files before anything is drawn: 2.85 MB on the wire and 17 MB
decompressed. `series.json` (1.33 MB on the wire, 10.1 MB decompressed) and `feed/names.json`
(1.20 MB, 5.7 MB) are most of it. `works.json` (0.50 MB, 7.1 MB) follows at once, only to fill in
the Releases count. On a phone the download is two to three seconds and the list building is
several times slower than on a desktop.

## The steps

Each step is a commit of its own, reviewed under STANDING-INSTRUCTIONS §8a in the pipeline
repository, and pushed once the tests, the reader checks and the pipeline gate pass. Each records
its measured effect here.

**1. Draw the lists once.** Startup draws the three lists and then `applyLang(LANG)` repaints all of
them. The language is set before the first draw, and the startup call stops repainting what was
just painted.

**2. Draw only the tab on screen.** Works, the catalogue and Releases are drawn the first time each
is opened. A tab's badge counts the rows that tab would list (rubric R16), so the count comes from
the function that selects those rows, run without building any elements.

**3. Take `series.json` off the first screen.** It feeds the Works tab and the platform menu, and
the app already treats it as optional. It is fetched after the first paint, and what needs it is
filled in when it arrives.

**4. Build Releases' markup when it is opened.** Planned as a count written by the build, which
would have been a second producer of the rule for which volumes the tab lists (rubric R6). The app
keeps building the rows, which the badge counts, and leaves each row's markup until the tab is
opened. `works.json` is still fetched after the first paint, off the path the first screen waits on.

**5. Ship the names the first screen needs.** `feed/names.json` is read on every surface in English
and in the default bilingual view, so it cannot simply wait. The step finds what the first screen
reads from it and ships that first, with the rest fetched after the first paint. A string the first
screen draws must never fall back for want of a name that was on its way; the reader checks prove
that the first part covers it.

**6. Shrink `series.json`.** Done first: each row carried its own copy of the work's and the
author's name records, and 6,174 of them were the record `names.json` already keeps under that
name, which the interface finds anyway when a row has none (`build/namejoin.py`). Considered next:
much of each row is evidence and provenance (`sourced_from`, `evidence`, `admitted_by`, the state
bases) that only a work page shows, and could move to a file fetched with the work page. The
pipeline's interface check names `series.json`'s fields, so that part is a change to both
repositories.

**7. Hold the gain.** Planned as a byte budget on the files the first screen waits on. Those files
grow with the corpus every night, so a size ratchet would either stop the nightly build or be
loosened daily, which is what the reader checks' romanisation budget already shows. What is held
instead is the structure: a reader check fails if a `series.json` row carries a name record
`names.json` holds, and the app's own tests fail if startup draws a list that is not on screen.

## Not doing

**Steps 3 and 5, as planned.** Both would let part of the data arrive after the first paint:
`series.json` in step 3, and in step 5 all of `names.json` but the entries the first screen reads
(about 52 KB of its 1.13 MB on the wire, found by recording the renderer's own lookups). Every view
that reads the late file then has to wait for it, say so, and retry, and two rounds of review on
exactly that gating for `names.json` found fifteen faults: a credit page left blank, a deep link
dropped, a badge never written, a fetch on every preference click. The gain is real, about 1.7 MB
off a first visit, and it is left for a decision about whether it is worth that shape of code.
`names.json` is instead required at startup, asked for twice, and the page says it could not load
rather than drawing a name it does not have.

**Compact JSON, and caching.** Dropping the indentation would cut `series.json` by about a quarter
decompressed, but the wire size barely moves because whitespace compresses well, and every data
commit to this repository would become a one-line diff. GitHub Pages fixes `max-age=600`, and
revalidation already turns a return visit into conditional requests.

## Results

Measured in a local copy of the site. The browser pane used for this was hidden, so it reported no
paint timings and its function timings varied by a factor of three between runs; the results are
counted rather than timed where that is the honest measure.

Steps 1 and 2 landed together, because both are the same change to how a repaint reaches the
lists. Startup drew seven lists (three, then all four again for the language) and now draws the one
on screen and starts Releases. The page builds 11,278 elements at startup instead of 35,297. The
tab badges read the same counts as before: 278 updates, 3,358 works and 6,615 volumes at the
default visibility.

In step 4, Releases had drawn all 6,639 volume rows into a hidden tab at startup. It now builds
their markup when opened, and then only for the rows on screen: 980 for the default twelve months.
The page builds 9,416 elements at startup, down from 11,278, with the badges unchanged.

Step 6's first part, the name records: `series.json` is 6.87 MB instead of 10.1 MB, and 0.61 MB on the wire
instead of 1.25 MB, both measured as `gzip -6` of the file. (The 1.33 MB above is what the
browser reported transferring, headers and the server's own compression included.) The English Works list renders identically from the old file and the new one
(all 3,358 works, compared as text), every pre-rendered work page is byte-for-byte the same, and the
reader checks report what they reported before.
