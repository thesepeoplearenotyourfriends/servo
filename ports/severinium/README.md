# Severinium 🔭

**A stdlib-only visual test harness for Severin apps.** Launch your app
headlessly, drive it over WebDriver, assert on the live DOM, and capture
screenshots that verify themselves — no human eyes required.

Python 3 standard library only: no pip, no selenium, no build step.

## Getting severinium

Severinium is published as one file, `severinium.zip`, on the Severin
release, beside the runtime it drives:

```text
https://github.com/thesepeoplearenotyourfriends/servo/releases/download/latest-severin-debian12-linux-release/severinium.zip
```

A project that uses it keeps exactly one file of it,
[`bootstrap.py`](bootstrap.py), and nothing else: no copy of the harness.
Copy `bootstrap.py` into your repository (optionally set its `SHA256` pin
beside the `URL`), then:

```bash
python3 bootstrap.py                         # get the harness, then `severinium fetch`
python3 bootstrap.py run my-plan.json        # = python3 -m severinium run my-plan.json
```

The bootstrap downloads the zip, unpacks it into the same cache `fetch`
uses (`<cache>/harness/<sha256>/`, with `harness.json` recording the URL
and sha256) and runs `python3 -m severinium` from there with your
arguments; with none it runs `fetch`, which pulls the runtime from the same
release. It downloads again only when the URL or pin changes or
`SEVERINIUM_REFRESH=1` is set; `$SEVERINIUM_URL` and `$SEVERINIUM_SHA256`
override both. The release URL is rolling: when a new harness is published, a
pinned sha256 no longer matches on a machine that hasn't cached it, and
the bootstrap stops and says so. Update the pin to take the new harness.

The zip is reproducible: the same harness source always gives the same
bytes (sorted entries, stored uncompressed, fixed timestamps), so a pinned
sha256 changes only when the harness does. Everything in this README below
applies unchanged; where it says `python3 -m severinium`, a consumer can
equally say `python3 bootstrap.py`.

Your plans, fixtures and stub bridges belong to your project and live in its
repository, never in the harness.

## Getting Severin

No `severin` yet? One command downloads the Debian 12 runtime from the
Severin release, unpacks it and checks it:

```bash
python3 -m severinium fetch
```

It lands in `$SEVERINIUM_HOME`, else `$XDG_CACHE_HOME/severinium`, else
`~/.cache/severinium`, beside a `runtime.json` that records the URL and
sha256. Running it again is a no-op; `--force` refetches, `--url` (or
`$SEVERINIUM_SEVERIN_URL`) picks another build, `--sha256` pins one. The
download goes through the standard proxy and CA variables.

The build links against GStreamer, which slim images lack. `fetch` lists
every library the loader cannot find and the Debian packages providing
them, and exits `2` until they are installed:

```text
missing shared libraries: libgstgl-1.0.so.0, libgstplay-1.0.so.0, libgstwebrtc-1.0.so.0
install them with:  sudo apt-get install -y libgstreamer-gl1.0-0 libgstreamer-plugins-bad1.0-0
```

It never touches the system unless you pass `--install-deps` (root or sudo).
Exit codes: `0` ready, `2` libraries missing, `1` the fetch failed.

After that nothing needs configuring. Without an explicit `--severin` (or a
plan's `"severin"`), severinium runs, in order: `$SEVERIN`,
`$SEVERIN_EXECUTABLE` (what the Severin Python bridge reads), `severin` on
`PATH`, the fetched copy. A variable that is set but wrong is an error, not
a reason to quietly run something else. `python3 -m severinium which`
prints the binary it would run.

## Why this exists

The obvious one-liner doesn't do what you hope:

```bash
severin --headless --window-size=1280x800 --output=/tmp/page.png --exit file:///…/index.html
```

That writes a valid PNG — of your app's **cold start**. The screenshot fires
before the page's async cache fetches paint, so you capture the empty shell.
(Proven on movies-ui: the `file://` run and the package-mode run produced
byte-identical PNGs.)

Severinium fixes all three gaps:

1. **Package mode.** Severin's `--severin-package-id/-root/-entry` flags make
   `asset://<package-id>/…` URLs resolve, so your page loads its cache the
   same way it does in production — no Python host required.
2. **WebDriver.** `--webdriver=<port>` starts a WebDriver server. Instead of
   one racy screenshot, you navigate, wait for *real* conditions (elements
   present, images decoded), click through states, and shoot on demand.
3. **Verification without eyes.** Every screenshot is decoded in pure Python
   and checked against thresholds — distinct colors, dominant-color share —
   so "the modal actually rendered" is a pass/fail assertion, not a vibe.

## Quickstart A — declarative plan (no Python)

Write a JSON plan next to your app:

```json
{
  "entry": "index.html",
  "package_id": "com.example.app",
  "package_root": "build/app",
  "viewport": [1280, 800],
  "outdir": "shots",
  "steps": [
    {"goto": "index.html"},
    {"wait": "return document.querySelectorAll('#list li').length > 0", "timeout": 20},
    {"check": "library renders", "js": "return document.querySelectorAll('#list li').length > 0"},
    {"shot": "01-library", "min_colors": 500},
    {"click": "#settings-btn"},
    {"wait": "return document.getElementById('settings').classList.contains('open')"},
    {"shot": "02-settings"},
    {"fill": {"selector": "#search", "value": "aurora"}},
    {"sleep": 0.3},
    {"check": "search filters", "js": "return document.querySelectorAll('#list li:not(.hidden)').length === 1"},
    {"shot": "03-search"}
  ]
}
```

Run it:

```bash
python3 -m severinium run my-plan.json
```

Exit code 0 = every check passed. Artifacts land in `outdir/`: one PNG per
`shot` step, `report.json` (machine-readable results), and `severin.log`
(the browser's own stdout/stderr, for debugging).

A runnable example ships with the tool — use it to smoke-test your severin
install, then copy it as a template. It sits inside the harness: in the
cache that is `<path>/severinium/examples/demo-plan.json`, with `<path>`
from `harness.json`:

```bash
python3 -m severinium run severinium/examples/demo-plan.json   # beside the severinium/ directory
```

## Quickstart B — Python API

```python
from severinium import Harness

with Harness(entry="index.html", package_id="com.example.app",
             package_root="build/app", outdir="shots") as h:
    h.goto()
    h.wait_for("return document.readyState === 'complete'")
    h.check("hero rendered", "return !!document.querySelector('.hero')")
    h.shot("01-home", min_colors=500)
    h.click("#about")
    h.wait_for("return document.getElementById('about').classList.contains('in')")
    h.shot("02-about")
    h.report("shots/report.json")
```

`Harness` is a context manager: it spawns `severin --headless --webdriver=…`,
waits for the server, opens a session, and tears everything down on exit —
browser process included. No stray processes, no pkill footguns.

## Package mode, briefly

Severin apps load their cache through `asset://<package-id>/…` URLs, which
only resolve when the browser is launched with the package mounted:

```bash
severin --headless --webdriver=7000 \
  --severin-package-id=com.example.app \
  --severin-package-root=/path/to/dir-with-index.html-and-.cache \
  --severin-entry=index.html
```

`Harness` does this for you when you pass `package_id` + `package_root`. If
your app's cache is produced by its Python host, seed a fixture instead:
generate (or copy) a `.cache/` tree in the exact shape your host writes,
point `package_root` at a directory containing your real `index.html` +
assets + that `.cache/`, and the UI renders bridgelessly. Bridge-dependent
features (RPC back to the host) will be absent — pages should degrade
gracefully, and asserting *that* graceful degradation is itself a useful
check. See `tests/fixture.py` in the movies-ui repo for a fixture example.

## Plan schema

Top level:

| key | meaning |
|---|---|
| `entry` | page to load; relative paths resolve against the plan file's directory (or the package root in package mode) |
| `package_id` / `package_root` | enable package mode (`asset://` resolution) |
| `viewport` | `[width, height]`, default `[1280, 800]` |
| `outdir` | where screenshots/report land (relative to the plan file) |
| `setup` | shell commands run before launch (e.g. build a fixture), relative to the plan file |
| `severin` | severin binary; default: `$SEVERIN`, `$SEVERIN_EXECUTABLE`, PATH, then the fetched copy |
| `steps` | the sequence, below |

Steps — one action key each; extra keys are that step's options:

| step | options | meaning |
|---|---|---|
| `{"goto": url}` | | navigate; relative → `file://` (or `asset://` in package mode) |
| `{"wait": js}` | `timeout` (s, default 20) | poll until the JS returns truthy |
| `{"check": name, "js": js}` | `timeout` | named assertion; with `timeout` it waits, without it must pass immediately |
| `{"js": code}` | | run JS, record its return value |
| `{"click": selector}` | | `querySelector(sel).click()` — a DOM shortcut: no pointer, no `:hover`, no focus |
| `{"press": selector}` or `{"press": [x, y]}` | | a **real** click: pointer moves there, presses, releases (WebDriver Actions) |
| `{"hover": selector}` / `{"move": [x, y]}` | | move the real pointer: `:hover`, `pointerover`/`out` and friends follow |
| `{"drag": [from, to]}` | | press on `from`, move, release on `to`; `to` is located after the press, so it may be something the press opened (a menu item) |
| `{"keys": spec}` | | real key presses, space-separated chords: `"F10"`, `"Alt+v ArrowDown Enter"`, `"Ctrl+="`, `"a u r"` |
| `{"fill": {"selector", "value", "event"?}}` | | set input value + dispatch event (default `input`) |
| `{"sleep": seconds}` | | settle time before a shot |
| `{"shot": name}` | `min_colors`, `max_top_ratio` | screenshot + verify it isn't blank |
| `{"comment": text}` | | no-op; documents the plan's intent in reports |
| `{"labels": selector?}` | `color` | stamp 0..n-1 badges on visible elements and draw matching outline boxes (see *Seeing the UI as an agent*) |
| `{"click_nth": i}` | | click the element labeled `i` by a previous `labels` step |
| `{"fill_nth": {"i", "value", "event"?}}` | | fill the input labeled `i` |
| `{"hide": selector}` / `{"show": selector?}` | | reversible `display:none` — strip clutter so a shot shows one thing |
| `{"css": text}` | | inject a `<style>` (reversible) |
| `{"annotate": text}` | `x`, `y`, `size` | paint big text onto the page so the shot is self-describing |
| `{"reset": true}` | | remove every severinium injection (badges, styles, hidden elements) |
| `{"diff": [a, b]}` | `min_changed`, `max_changed`, `min_changed_ratio`, `max_changed_ratio`, `tol` | assert on what changed between two shots (names resolve to `outdir/<name>.png`) |

## Real input

`click`/`fill` are DOM shortcuts (`el.click()`, setting `.value`). They are
fast and fine for most checks, but they move no pointer, set no `:hover`,
fire no `pointerdown`/`pointerover`, move no focus and press no keys — so a
menu that opens on hover, a drag, a focus ring or a keyboard shortcut cannot
be tested with them. `press`, `hover`, `move`, `drag` and `keys` go through
the browser's own input path instead (W3C WebDriver Actions, which Severin
implements):

```python
h.press("#menubar .dropdown-toggle")        # real click
h.hover("#menubar .dropdown:nth-child(2) .dropdown-toggle")
h.drag("#view-title", "#sort")              # press, drag, release on a menu item
h.keys("F10 ArrowDown Escape")              # real keystrokes, modifiers too
h.move(450, 450)                            # pointer out of everything
```

The same five exist as plan steps and `ctl` ops (`ctl hover "#btn"`,
`ctl keys "Alt+v ArrowDown"`).

## Reading screenshots without eyes

`severinium.pngstat` decodes PNGs in pure Python:

```python
from severinium import pngstat
pngstat.stats("shots/01-home.png")
# {'width': 1280, 'height': 800, 'distinct_colors': 3947,
#  'top_color': '#2e2e2e', 'top_ratio': 0.52, 'mean_luma': 61.3}
print(pngstat.ascii_preview("shots/01-home.png"))   # coarse luminance art
```

The `shot` step's `min_colors` fails when a capture is suspiciously flat (a
blank shell is ~95% one color); `max_top_ratio` fails when a single color
dominates the frame. Tune per app — start from a known-good run's
`report.json`. Note that dark-themed apps legitimately have a dominant
background color, so keep `max_top_ratio` generous (~0.95) and lean on
`min_colors` as the primary blank-check.

## Seeing the UI as an agent

The checks above say whether something rendered. An agent driving the app
needs more: to *look* at a state, decide what to do, act, and confirm the
action did what it expected. The trick that makes PNGs legible without
eyes: **the agent can't read the UI's own 12px text, but it can read big
badges it drew itself.** So the loop is:

1. `labels()` — stamp `0..n-1` on every visible interactive element and draw
   matching outline boxes as a pointer-transparent overlay.
2. Screenshot. The numbers are readable in the PNG.
3. `labels()` *returns* the same numbering as a list — tag, id, text, rect —
   so number 7 in the image maps to a selector.
4. `click_nth(7)` / `fill_nth(7, "...")` act by number.
5. `diff(before, after)` says what actually changed: how many pixels, in
   which bounding box, as which color transitions. A dead click shows zero
   changed pixels; a full-screen modal shows a huge ratio (its backdrop dims
   every pixel — don't assert a tight `max_changed_ratio` there).
6. `reset()` strips every injection; the page is exactly as it was.

Everything is one WebDriver `execute` call, so it works on any page — no app
changes, no test ids required.

```python
from severinium import Harness, pngstat

with Harness(entry="index.html", outdir="shots") as h:
    h.goto(); h.wait_for("return document.readyState === 'complete'")
    els = h.labels()                       # badges drawn, numbering returned
    h.shot("01-labeled")
    i = next(e["i"] for e in els if "Settings" in e["text"])
    h.click_nth(i)
    h.shot("02-after")
    d = pngstat.diff("shots/01-labeled.png", "shots/02-after.png")
    assert d["changed"] > 0 and d["bbox"]  # the click visibly did something
    h.reset()
```

Other perception primitives in `severinium.pngstat`:

```python
pngstat.palette("shots/01.png", 8)     # [('#1d222b', 0.7), ...] dominant colors
pngstat.color_map("shots/01.png")      # spatial grid of each cell's dominant color
pngstat.diff("a.png", "b.png")         # changed px, bbox, density map, color pairs
pngstat.ascii_preview("shots/01.png")  # coarse luminance art (shape)
```

`Harness.tree()` is the textual counterpart to a screenshot: an indented DOM
outline with ids, classes, own text, visibility, and each element's position
and size. Between `tree()` (what/where), `labels()` (what's clickable), and
`diff()` (what my action changed), an agent can build and update a mental
model of the UI without ever seeing a pixel.

Severinium offers several complementary ways to inspect a GUI without a graphical desktop. Screenshots show what the page actually looks like; DOM and JavaScript queries reveal structure, state, and behavior; coordinate inspection connects visible pixels to actionable elements. Each answers different questions.

Text queries are often faster and more precise for specific facts, while screenshots reveal visual relationships, layout, styling, and problems that aren't apparent from the DOM alone. Cropping and re-rendering help inspect details. Use whichever combination gives you the information you need — the toolkit provides the instruments, not a hierarchy for choosing them.

```python
h.at(640, 400)      # what is at this PNG pixel? -> text: tag/id/text/rect,
                    # colors, a verified selector, the interactive ancestor
                    # to act on (`via`). Sees what the DOM won't admit to:
                    # a modal backdrop covering a button shows up as the
                    # backdrop, not the button.
h.text("#items")    # what does this element say? (innerText, one line
                    # per block) — no screenshot involved
h.scroll(0, 600)    # move the viewport; -> [scrollX, scrollY]
pngstat.crop("shots/01.png", 326, 233, 371, 173, out="card.png")
                    # cut a region out of a PNG already on disk: no browser
                    # round trip, and the region fills the consumer's image
                    # budget instead of a sliver of it. scale= duplicates
                    # pixels (no new detail) — to really gain detail,
                    # re-render: h.css("#modal .card{font-size:200%}") and
                    # screenshot again
```

### The agent session: `serve` + `ctl`

Relaunching the browser per step makes the loop slow and stateless. `serve`
keeps one headless severin alive and exposes it as a tiny JSON API on
localhost; `ctl` is a one-shot client an agent can call from any shell:

```bash
python3 -m severinium serve my-plan.json &        # once; writes severinium-session.json
python3 -m severinium ctl ping                    # what/where am I looking at
python3 -m severinium ctl labels                  # number the clickable things
python3 -m severinium ctl shot 01-labeled         # -> path + pngstat stats
python3 -m severinium ctl click_nth 3
python3 -m severinium ctl shot 02-after
python3 -m severinium ctl diff                    # last two shots, no args needed
python3 -m severinium ctl preview cols=48         # ascii art of the last shot
python3 -m severinium ctl tree max_lines=40
python3 -m severinium ctl at 640 400              # what is at this pixel? (text)
python3 -m severinium ctl text "#items"           # read an element's text
python3 -m severinium ctl crop 01-labeled.png sel="#modal"
python3 -m severinium ctl survey                  # one-call re-orientation
python3 -m severinium ctl batch "labels" "click_nth 3" "sleep 0.3" \
        "shot after" "diff"                       # the whole loop, one call
python3 -m severinium ctl js "return document.title"
python3 -m severinium ctl stop                    # kills the browser it started
```

Ops mirror the harness API: `goto js wait check click press hover move
drag keys fill sleep shot
preview stats colormap palette diff elements labels click_nth fill_nth at
text scroll crop survey hide show css annotate tree reset report stop`.
Positional args map onto each op's primary parameter (`ctl click "#btn"`,
`ctl fill_nth 2 "hello"`), and `key=value` pairs pass options (`ctl shot s1
min_colors=500`). `batch` takes any number of op strings (`"click_nth 3"`,
`"shot after"` — positional args only; use the JSON API for exotic
options), runs them in order, and stops at the first failure. The session
file records the API port and pid, so `ctl` works from any later shell; set
`$SEVERINIUM_SESSION` or pass `--session` to run several sessions at once.
`serve` accepts the same plan + overrides as `run` (including package mode)
and runs the plan's `setup` commands first.

## CI notes

- Exit code: `0` all passed, `1` any failed — wire it straight into CI.
- `report.json` records every step with pass/fail, detail, and screenshot paths.
- The harness picks a free port automatically and kills the browser it
  spawned; parallel runs are safe. (Never `pkill -f severin` on a shared
  box — the pattern matches the invoking shell's own command line.)
- `XDG_RUNTIME_DIR` is set to a temp dir for the child if unset, silencing
  severin's cosmetic startup warning.
- CI without a preinstalled browser: `python3 -m severinium fetch
  --install-deps` first (cache `~/.cache/severinium` between runs). To skip
  instead, guard on `severinium.fetch.resolve()` returning `None`.
- `tests/test_pngstat.py`, `tests/test_fetch.py` and
  `tests/test_bootstrap.py` need no severin; `tests/test_live.py` exercises
  the full see→act→verify loop against the demo page and skips itself when
  the binary is missing.

## Troubleshooting

| symptom | cause / fix |
|---|---|
| screenshots are all the empty shell | you're racing the paint. Add `wait` steps for real conditions (elements present, `img.complete && naturalWidth > 0`) and a small `sleep` before `shot`. |
| `no WebDriver server on …` | severin failed to start — read `outdir/severin.log`. |
| checks fail on bridge-dependent UI | package mode has no Python host; assert the graceful degradation instead, or run against the real host. |
| `min_colors` fails but the shot looks fine | threshold too high for a sparse view; lower it or drop it for that shot. |
| `click_nth` says "no element labeled N" | `labels()` wasn't run (or `reset()` cleared the stamps). Re-run `labels` — the numbering is deterministic for a given DOM. |
| `diff` reports ~100% changed after opening a modal | full-screen backdrops dim every pixel. Assert `min_changed` only, or raise `tol`. |
| hover UI works in Chromium but not in Severin | Servo does not fire `pointerenter`/`mouseenter` on the pointer's first entry into the page (it does fire `pointerover`/`out` and the leave events). Track hover with the bubbling `pointerover`/`pointerout` and check with `hover`/`move`, not `click`. |
| `severin binary not found` / `test_live.py` skips | nothing on `PATH`, no `$SEVERIN`, nothing fetched: `python3 -m severinium fetch`. `python3 -m severinium which` shows what would run. |
| `$SEVERIN is set to …, which is not an executable` | the variable points at a missing or non-executable file; fix or unset it (it is never silently bypassed). |
| `fetch` exits 2 | GStreamer libraries missing: run the printed `apt-get` line or `fetch --install-deps`. |
| port already in use | the harness auto-picks free ports; if you pass `--port`, make sure nothing else owns it. |

## Adapting to your app

1. Copy `bootstrap.py` into your repository (see *Getting severinium*).
2. Decide your fixture story: real cache from your host, or a seeded one
   (deterministic generators keep runs reproducible).
3. Write a plan that visits each meaningful UI state: main view, menus,
   modals, empty states, error states, search/filter.
4. Put a `wait` before every `shot` — the wait *is* the test that the state
   was reached.
5. Run it in CI. Screenshots are artifacts; the assertions are the test.

## Working on severinium

The one source of the harness is `ports/severinium/` in the
[Severin fork of Servo](https://github.com/thesepeoplearenotyourfriends/servo).
Run it and its tests from `ports/`:

```bash
cd ports
python3 -m severinium run severinium/examples/demo-plan.json
for t in severinium/tests/test_*.py; do python3 "$t" || break; done
```

Publishing a change never rebuilds Servo. Commit it and build the zip:

```bash
python3 ci/local-runtime/build-severinium-zip.py --out severinium.zip
```

Then, in a browser, open the release page, choose Edit, delete the old
`severinium.zip`, drop the new one in and save. No GitHub CLI needed. (The
manual **Publish severinium** workflow does the same build and upload in one
click, if you ever prefer that.)

The builder packages what git has committed under `ports/severinium` (not
the working tree) and prints the sha256. The Servo build workflow replaces
only its own assets on the release and fails if any other asset, this one
included, goes missing.

---

Betrothed by popular demand. 🔭
