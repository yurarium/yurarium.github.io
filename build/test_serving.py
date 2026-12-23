#!/usr/bin/env python3
"""serving.py: a store waiting is built, one served is not built twice, and a stale site is seen.

COVERS = ['build/serving.py', 'build/retry.sh', '.github/workflows/site.yml']
"""
import contextlib
import datetime
import http.client
import io
import os
import pathlib
import re
import subprocess
import sys
import tempfile

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rules                                                    # noqa: E402
rules.on_path()
import serving                                                  # noqa: E402
import testkit                                                  # noqa: E402

COVERS = ["build/serving.py"]
A, B = "store-20261223-0647", "store-20261223-1748"


def workflow():
    return yaml.safe_load((serving.ROOT / ".github/workflows/site.yml").read_text(encoding="utf-8"))


def main(s):
    now = {"store": A, "latest": A, "code": "c"}
    s.eq([serving.due(B, now, "c"), serving.due(A, now, "c"), serving.due(A, now, "d"), serving.due(B, {}, "c")],
         [True, False, True, True],
         "a tick builds a new store or a changed build, and nothing where neither is")
    s.eq([serving.due(B, {"store": A, "latest": B, "code": "c"}, "c"),
          serving.due("C", {"store": A, "latest": B, "code": "c"}, "c")], [False, True],
         "an older store a person asked for stays until the next is published")
    at = datetime.datetime(2026, 12, 24, 17, 48, tzinfo=datetime.timezone.utc)
    s.eq(serving.hours_since("2026-12-23T17:48:00Z", at), 24.0, "a store's age is read from its release")
    try:
        serving.hours_since("yesterday", at)
        s.check(False, "a time that cannot be read is not called recent")
    except ValueError:
        s.check(True, "a time that cannot be read is not called recent")

    def ask(*answers):
        got, t = list(answers), [0]

        def one(url):
            x = got.pop(0) if len(got) > 1 else got[0]
            if isinstance(x, Exception):
                raise x
            return x

        def sleep(n):
            t[0] += n
        with contextlib.redirect_stdout(io.StringIO()):
            return serving.live({"store": B}, 6, ask=one, sleep=sleep, clock=lambda: t[0]), t[0]
    b, a = {"store": B}, {"store": A}
    s.eq(ask(b), (True, 0), "a site serving what was built is live at once")
    s.eq(ask(a, OSError("reset"), ValueError("half"), http.client.IncompleteRead(b""), b), (True, 60),
         "one that catches up is waited for, whatever the answers on the way")
    s.eq(ask(a), (False, 360), "and one that does not is reported when the time is up")
    s.check(serving.live({}, 6, ask=None), "a site that has recorded nothing yet is not called stale")

    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        f = d / "served.json"
        s.eq(serving.served(f), {}, "a site that has recorded nothing serves nothing by name")
        f.write_text('{"store": "%s"}' % A)
        s.eq(serving.served(f), {"store": A}, "and one that has is read back")
        (d / "build").mkdir()
        (d / "build" / "x.py").write_text("1")
        one = serving.code(d)
        (d / "build" / "test_x.py").write_text("1")
        s.eq(serving.code(d), one, "a test is no part of what is built")
        (d / "build" / "x.py").write_text("2")
        two = serving.code(d)
        s.ne(two, one, "and the build is")
        (d / "kari").mkdir()
        (d / "kari" / "app.js").write_text("1")
        s.ne(serving.code(d), two, "and so is the interface, whose version is written into the pages")

        n = d / "n"

        def again(fails):
            n.write_text("0")
            c = (f"import pathlib,sys; p=pathlib.Path({str(n)!r}); c=int(p.read_text())+1; "
                 f"p.write_text(str(c)); sys.exit(7 if c <= {fails} else 0)")
            return subprocess.run([str(serving.ROOT / "build/retry.sh"), sys.executable, "-c", c],
                                  env=dict(os.environ, RETRY_WAITS="0"), capture_output=True).returncode, n.read_text()
        s.eq([again(1), again(9)], [(0, "2"), (7, "2")],
             "a command that fails once is run again, and one that goes on failing fails")

    # WHICH STORE A RUN BUILDS, by running the step's own lines with a release list that answers.
    step = next(x["run"] for x in workflow()["jobs"]["build"]["steps"] if x.get("id") == "store")
    lines = step[:step.index("build/retry.sh gh release download")]

    def picks(latest, named="latest", hold="false", event="workflow_dispatch", serves=A):
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d, "out")
            script = (lines.replace("${{ inputs.release }}", named).replace("${{ inputs.hold }}", hold)
                      .replace("${{ github.event_name }}", event)
                      .replace("python3 build/serving.py choose --latest \"$LATEST\"", f"echo {serves}")
                      .replace("build/retry.sh gh release view --repo yurarium/yurison "
                               "--json tagName --jq .tagName", f"echo {latest}"))
            r = subprocess.run(["bash", "-e", "-c", script], capture_output=True,
                               env=dict(os.environ, GITHUB_OUTPUT=str(out)))
            if r.returncode:
                return None
            return dict(l.split("=") for l in out.read_text().splitlines())
    s.eq([serving.choose(B, {}), serving.choose(B, {"store": A, "latest": A}),
          serving.choose(B, {"store": A, "latest": B})], [B, B, A],
         "a tick builds the latest, or the one held at until a newer is published")
    s.eq(picks(B), {"tag": B, "latest": B}, "a run asked for builds the latest, and so ends a hold")
    s.eq(picks(B, event="schedule"), {"tag": A, "latest": B}, "and a tick builds what it chose")
    s.eq(picks(B, hold="true"), None, "a hold that names no release is refused")
    s.eq(picks(B, named=A), {"tag": B, "latest": B},
         "a dispatch that arrives after a newer store does not put the site back")
    s.eq(picks(A, named=B), {"tag": B, "latest": B}, "one that arrives before the list has its store builds it")
    s.eq(picks(B, named=A, hold="true"), {"tag": A, "latest": B}, "and a person may hold an older one")

    # THE WORKFLOW'S SHAPE, which only the runner can execute.
    doc = workflow()
    jobs = doc["jobs"]
    run = {j: {x.get("name"): x.get("run") or "" for x in jobs[j]["steps"]} for j in jobs}
    s.check(len(doc[True]["schedule"]) >= 5, "a store nobody was told of waits hours and not a day")
    for j, job in jobs.items():
        s.check(sum(x.get("timeout-minutes") or 5 for x in job["steps"]) <= job["timeout-minutes"],
                f"{j}: its steps fit in it")
        s.eq([x["with"]["ref"] for x in job["steps"] if "checkout" in str(x.get("uses"))], ["main"],
             f"{j}: reads main as it stands, not as it was when the run was asked for")
    s.eq([k for j in run for k, r in run[j].items()
          if re.search(r"^\s*(gh release|git clone|git -C|pip install)", r, re.M)
          and not re.search(r"^\s*git -C \S+ checkout", r, re.M)], [], "nothing is asked of the network once only")
    s.check("concurrency" not in doc and jobs["build"]["concurrency"]["group"] == "site-build",
            "a tick with nothing to build cannot take the place of a build that is waiting")
    s.eq(jobs["build"]["if"], "needs.look.outputs.due == 'yes'", "and builds nothing")
    names = [x.get("name") for x in jobs["build"]["steps"]]
    s.check(names.index("What a reader is shown") < names.index("Tests") < names.index("Publish"),
            "what is built is checked and tested, then published")
    pub = run["build"]["Publish"]
    s.check("--unattended" in run["build"]["What a reader is shown"], "with nobody there")
    s.check(pub.index("serving.py stamp") < pub.index("git add") < pub.index("git push origin HEAD:main")
            < pub.index("git rebase"), "it records what it built, and rebases a push somebody was ahead of")
    s.eq((jobs["watch"]["if"], sorted(jobs["watch"]["needs"])), ("always()", ["build", "look"]),
         "whether readers have it is asked whatever became of the build")
    said = run["watch"]["Say so where readers are not well served"]
    s.eq(len(re.findall(r'^\s*say "', said, re.M)), 4, "and each trouble is said")
    s.check("|| unsaid=1" in said and said.rstrip().endswith('exit "$unsaid"'),
            "one that could not be said does not silence the others, nor pass")


if __name__ == "__main__":
    sys.exit(testkit.run(main, "serving"))
