#!/usr/bin/env python3
"""Which store this site serves, whether a build is waiting, and whether readers have the last one.

WHY THIS EXISTS. Three things could each leave the site standing still with nothing said. The
pipeline tells this repository when it publishes, and where that did not arrive the next look was a
schedule once a day. GitHub Pages publishes what is pushed in a job of its own, which failed on
2026-11-09 and 2026-11-10 with this repository's builds green. And a pipeline that stops publishing
looks from here like a quiet week.

`kari/served.json` SAYS WHAT THE COMMITTED FILES WERE BUILT FROM: `store`, the release; `code`, a
digest of the build that read it, so a change to the build is built without waiting for a store; and
`latest`, the newest release there was, which differs from `store` where a person asked for an
older one. It is served beside the files, so what a reader is given can be compared with it.

    serving.py due --latest TAG                due=yes|no, to $GITHUB_OUTPUT too
    serving.py choose --latest TAG             the store a tick builds
    serving.py stamp TAG --latest TAG          record what was built, before the commit
    serving.py live [--minutes 6]              0 once the site serves what is recorded
    serving.py age WHEN [--hours 40]           old=yes|no, to $GITHUB_OUTPUT too
"""
import argparse
import datetime
import hashlib
import http.client
import json
import os
import pathlib
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVED = ROOT / "kari" / "served.json"
URL = "https://yurarium.github.io/kari/served.json"
#: HOURS WITHOUT A STORE BEFORE IT IS TROUBLE. The pipeline publishes twice a day, its schedule runs
#: up to some hours late, and one planned run may fail and be made up by the next.
OLD = 40


def served(path=SERVED):
    """What the files here were built from, or {} where nothing says."""
    try:
        got = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def code(root=ROOT):
    """A digest of what decides what is built: `build/` without its tests, and the interface files,
    whose versions the build writes into the pages that load them."""
    h, root = hashlib.sha256(), pathlib.Path(root)
    files = [f for f in (root / "build").iterdir()
             if f.suffix in (".py", ".yaml") and not f.name.startswith("test_")]
    files += [f for f in (root / "kari").glob("app*") if f.suffix in (".js", ".css")]
    for f in sorted(files):
        h.update(f.name.encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()[:16]


def due(latest, now, digest):
    """Whether a tick has anything to build: a release that was not there last time, or a build that
    has changed. An older release a person asked for stays until the next is published."""
    return latest != now.get("latest") or digest != now.get("code")


def choose(latest, now):
    """The store a tick builds: the latest, or the older one the site is held at where no newer has
    been published since, so a change to the build does not end the hold."""
    return now["store"] if now.get("store") and now.get("latest") == latest else latest


def hours_since(when, now):
    """Hours since an ISO time. One that cannot be read is raised, so an alarm cannot be silenced by
    a change in what it reads."""
    then = datetime.datetime.fromisoformat(when.replace("Z", "+00:00"))
    return (now - then).total_seconds() / 3600


def _asked(url):
    # PAST THE CACHE, which holds each address for ten minutes.
    req = urllib.request.Request(f"{url}?at={int(time.time())}",
                                 headers={"User-Agent": "yurarium-site-build", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def live(want, minutes, ask=_asked, url=URL, sleep=time.sleep, clock=time.monotonic):
    """Whether `url` answers `want` within `minutes`. An answer that fails is asked for again. A site
    that has recorded nothing has nothing to be compared with, and passes."""
    if not want:
        return True
    end = clock() + minutes * 60
    while True:
        try:
            last = ask(url)
        except (OSError, ValueError, http.client.HTTPException) as e:
            last = f"no answer ({type(e).__name__})"
        if last == want:
            return True
        if clock() >= end:
            print(f"the site serves {last}, and {want} is what was built")
            return False
        sleep(15)


def _say(name, yes):
    line = f"{name}={'yes' if yes else 'no'}"
    print(line)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(line + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("due").add_argument("--latest", required=True)
    sub.add_parser("choose").add_argument("--latest", required=True)
    t = sub.add_parser("stamp")
    t.add_argument("tag")
    t.add_argument("--latest", required=True)
    sub.add_parser("live").add_argument("--minutes", type=float, default=6)
    g = sub.add_parser("age")
    g.add_argument("when")
    g.add_argument("--hours", type=float, default=OLD)
    a = ap.parse_args(argv)
    if a.cmd == "due":
        print(f"serving {served() or 'nothing recorded'}; the latest is {a.latest}")
        _say("due", due(a.latest, served(), code()))
    elif a.cmd == "choose":
        print(choose(a.latest, served()))
    elif a.cmd == "stamp":
        SERVED.write_text(json.dumps({"store": a.tag, "latest": a.latest, "code": code()}) + "\n",
                          encoding="utf-8")
    elif a.cmd == "live":
        return 0 if live(served(), a.minutes) else 1
    else:
        hours = hours_since(a.when, datetime.datetime.now(datetime.timezone.utc))
        print(f"the latest store was published {hours:.1f} hours ago")
        _say("old", hours > a.hours)
    return 0


if __name__ == "__main__":
    sys.exit(main())
