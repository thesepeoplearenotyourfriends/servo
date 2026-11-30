"""Live smoke test: the full see -> act -> verify loop against the demo page.

Skipped (with a note) when no severin is found ($SEVERIN, PATH, or
`python3 -m severinium fetch`).
Run: python3 severinium/tests/test_live.py
"""
import os, sys, time

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(here)))

from severinium import Harness, fetch, pngstat

DEMO = os.path.join(os.path.dirname(here), "examples", "demo")


def main():
    severin = fetch.resolve()  # $SEVERIN, PATH, then `python3 -m severinium fetch`
    if severin is None:
        print("test_live: severin not installed (python3 -m severinium fetch) — skipping")
        return
    out = "/tmp/severinium-test-live"
    h = Harness(entry="index.html", base_dir=DEMO, outdir=out, verbose=False, severin=severin)
    h.start()
    try:
        h.goto()
        h.wait_for("return document.readyState === 'complete'")
        h.click("#load")
        h.wait_for("return document.querySelectorAll('#items li').length === 5")

        # 1. see: numbered labels drawn onto the page, readable in the PNG
        labeled = h.labels()
        assert len(labeled) >= 3, labeled
        p1 = h.shot_path("1-labeled")
        h.session.screenshot(p1)
        pal = pngstat.palette(p1, 16)
        assert any(c == "#ff00ff" for c, _ in pal), "badges not visible in shot"

        # 2. act by number: the same indices the labels drew
        i = next(e["i"] for e in labeled if e["id"] == "modal-btn")
        assert "clicked" in h.click_nth(i)
        h.wait_for("return document.getElementById('modal').classList.contains('open')")

        # 3. verify the change landed, and where
        p2 = h.shot_path("2-modal")
        h.session.screenshot(p2)
        d = pngstat.diff(p1, p2)
        assert d["changed"] > 1000, d
        assert d["bbox"] is not None

        # 4. fill by number, then leave no trace
        q = next(e["i"] for e in labeled if e["id"] == "q")
        assert "filled" in h.fill_nth(q, "aur")
        time.sleep(0.3)
        assert h.js("return document.querySelectorAll('#items li:not(.hidden)').length") == 1
        assert "reset" in h.reset()
        assert h.js("return document.querySelectorAll('[data-sev-i]').length"
                    "+ document.querySelectorAll('[data-sev-hidden]').length"
                    "+ document.querySelectorAll('style[data-sev]').length") == 0
        assert len(h.tree().splitlines()) > 3

        # 5. cheap asking: text answers instead of more screenshots
        els = h.elements()
        assert all("center" in e for e in els), els[:2]
        btn = next(e for e in els if e["id"] == "load")
        # the modal is still open: at() must see the backdrop covering the
        # button — pixel truth the DOM alone wouldn't tell you
        covered = h.at(*btn["center"])
        assert covered["id"] == "modal" and not covered["interactive"], covered
        h.js("return document.getElementById('modal').classList.remove('open')")
        hit = h.at(*btn["center"])
        assert hit["hit"] and hit["id"] == "load" and hit["interactive"], hit
        assert hit["via"] is None, hit
        assert hit["sel"] == "#load", hit
        assert "Severinium demo" in h.text("h1")
        assert "Aurora" in h.text("#items")
        assert h.scroll(0, 0) == [0, 0]

        # 6. crop: a smaller, more legible question answered from the PNG
        #    already on disk — no browser round trip
        p3 = h.shot_path("3-crop-src")
        h.session.screenshot(p3)
        cr = pngstat.crop(p3, *btn["rect"], scale=2,
                          out=h.shot_path("3-crop-btn"))
        assert cr["width"] == btn["rect"][2] * 2, cr
        sw, _sh, sch, sdata = pngstat.load(p3)
        _cw, _chh, cch, cdata = pngstat.load(cr["path"])
        off = (btn["rect"][1] * sw + btn["rect"][0]) * sch
        assert list(cdata[0:cch]) == list(sdata[off:off + cch])

        # 7. real input: the browser's own pointer and keyboard path, which
        #    el.click() never takes (no :hover, no pointer events, no focus)
        h.hover("#load")
        assert h.js("return document.getElementById('load').matches(':hover')")
        h.press("#modal-btn")
        h.wait_for("return document.getElementById('modal').classList.contains('open')")
        h.press("#modal-close")
        h.wait_for("return !document.getElementById('modal').classList.contains('open')")
        h.js("var q = document.getElementById('q'); q.value = '';"
             "q.dispatchEvent(new Event('input')); q.blur();")
        h.press("#q")  # a real click focuses the field
        assert h.js("return document.activeElement.id") == "q"
        h.keys("a u r")
        time.sleep(0.3)
        assert h.js("return document.getElementById('q').value") == "aur"
        assert h.js("return document.querySelectorAll('#items li:not(.hidden)').length") == 1
        h.keys("Backspace Backspace Backspace")
        time.sleep(0.3)
        assert h.js("return document.querySelectorAll('#items li:not(.hidden)').length") == 5
        # press on one button, release on another: a real drag clicks neither
        h.drag("#load", "#modal-btn")
        assert not h.js("return document.getElementById('modal').classList.contains('open')")
    finally:
        h.close()
    print("test_live: all ok")


if __name__ == "__main__":
    main()
