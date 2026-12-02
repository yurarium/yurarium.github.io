#!/usr/bin/env python3
"""The status page says whether status.json failed to load or failed to draw.

COVERS = ['kari/app-status.js']

THE FAULT THIS IS FOR. One catch covered the fetch and the render, so a cached `app-status.js`
meeting a shape it did not know threw while drawing and the page said status.json could not be
loaded, when the file had loaded and the script was the stale part. `cache_bust` now versions the
script (`build/test_from_store.py` holds that), and the page tells the two failures apart.

HOW. The shipped `kari/app-status.js` is evaluated in a node vm with a stub document and a `fetch`
that answers from this file, then the text of `#st` is read back. Nothing is fetched: the stub is
the only `fetch` in the context. Where node is not installed nothing here asserts, and the runner
reports that as vacuous rather than as a pass.
"""
import json
import pathlib
import shutil
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import rules                                                    # noqa: E402
rules.on_path()
import testkit                                                          # noqa: E402

COVERS = ["kari/app-status.js"]

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "kari" / "app-status.js"

HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const req = JSON.parse(fs.readFileSync(0, 'utf8'));
const st = { textContent: '', innerHTML: '' };
const stub = () => ({ setAttribute() {}, removeAttribute() {}, dataset: {}, lang: '' });
const ctx = {
  console: { error() {}, log() {} },
  localStorage: { getItem() { return null; }, setItem() {} },
  document: {
    documentElement: stub(),
    getElementById(id) { return id === 'st' ? st : stub(); },
    querySelectorAll() { return []; },
  },
  fetch() {
    if (req.mode === 'reject') return Promise.reject(new Error('offline'));
    return Promise.resolve({ ok: req.mode !== 'status', status: 500,
                             json: () => Promise.resolve(req.doc) });
  },
};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), ctx);
setTimeout(() => process.stdout.write(JSON.stringify({ text: st.textContent, html: st.innerHTML })), 50);
"""


def page(mode, doc=None):
    got = subprocess.run([shutil.which("node"), "-e", HARNESS, "x", str(SCRIPT)],
                         input=json.dumps({"mode": mode, "doc": doc}), capture_output=True,
                         text=True, timeout=60)
    if got.returncode:
        raise RuntimeError(got.stderr[:400])
    return json.loads(got.stdout)


def main(s):
    if not shutil.which("node"):
        s.check(None, "node is needed to run the status page script and is not available")
        return
    LOADFAIL = "could not be loaded"

    s.check(LOADFAIL in page("reject")["text"], "a fetch that fails says the file could not be loaded")
    s.check(LOADFAIL in page("status")["text"], "and so does a response that is not a success")

    # A DOCUMENT THE RENDERER CANNOT DRAW. `null` has none of the fields `render` reads, which is
    # the shape of a stale script meeting a new document.
    drawn = page("ok", None)["text"]
    s.check(LOADFAIL not in drawn, "a document that loaded and would not draw is not called unloaded")
    s.check("could not display" in drawn, "it is called what it is")

    # AN UNKNOWN KIND OF QUEUE IS SHOWN BY ITS NAME rather than thrown on.
    doc = {"generated": "2026-12-01",
           "outstanding": [{"kind": "brand-new-kind", "count": 1, "what": "things"}]}
    html = page("ok", doc)["html"]
    s.check("brand-new-kind" in html, "a queue of a kind this script does not know is still listed")


    # WHO IS REFUSING US is listed by platform, and a document without the section draws none.
    doc = {"generated": "2026-12-02", "standing": {
        "refused": [{"platform": "コミックX", "works": 3, "since": "2026-10-22",
                     "last_confirmed": "2026-10-21"}], "withdrawn": 4}}
    html = page("ok", doc)["html"]
    s.check("コミックX" in html and "2026-10-22" in html and "refusing" in html.lower(),
            "a platform refusing us is listed with the day it began")
    s.check("One platform is refusing us. Its 3 works keep what was last read from it." in html,
            "and the English says one platform and its works in the singular and plural each needs")
    doc2 = {"generated": "2026-12-02", "standing": {"refused": [
        {"platform": "A", "works": 1, "since": "2026-10-22"},
        {"platform": "B", "works": 2, "since": "2026-10-23"}], "withdrawn": 1}}
    html2 = page("ok", doc2)["html"]
    s.check("2 platforms are refusing us. Their 3 works keep what was last read from them." in html2
            and "One source was withdrawn" in html2,
            "two platforms read in the plural, and one withdrawal in the singular")
    s.check("4 sources were withdrawn" in html or "4 件の掲載" in html,
            "and the withdrawals are counted, each shown on its work's page")
    html = page("ok", {"generated": "2026-12-02"})["html"]
    s.check("refusing us" not in html and "取得を拒否" not in html,
            "a document written before sources carried a standing has no such section")


if __name__ == "__main__":
    sys.exit(testkit.run(main, __file__))
