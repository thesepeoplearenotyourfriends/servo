"""Launch a Severin app headlessly and run visual checks against it."""
import json, os, shutil, subprocess, tempfile, time

from . import __version__, fetch, pngstat, wd


class Harness:
    """Headless severin + WebDriver session + check/screenshot recorder.

    Context manager: start() on enter, close() (browser killed) on exit.

        with Harness(entry="index.html", package_id="com.example.app",
                     package_root="build/app", outdir="shots") as h:
            h.goto()
            h.wait_for("return document.readyState === 'complete'")
            h.check("hero rendered", "return !!document.querySelector('.hero')")
            h.shot("01-home", min_colors=500)
        h.report("shots/report.json")
    """

    def __init__(self, entry=None, package_id=None, package_root=None,
                 width=1280, height=800, port=None, severin="severin",
                 outdir="shots", base_dir=None, extra_args=(), env=None,
                 start_timeout=30.0, verbose=True):
        self.entry = entry
        self.package_id = package_id
        self.package_root = os.path.abspath(package_root) if package_root else None
        self.width, self.height = width, height
        self.port = port
        self.severin = severin
        self.outdir = os.path.abspath(outdir)
        self.base_dir = os.path.abspath(base_dir) if base_dir else os.getcwd()
        self.extra_args = list(extra_args)
        self.env = env
        self.start_timeout = start_timeout
        self.verbose = verbose
        self.results = []
        self.session = None
        self._proc = None
        self._log = None
        self._tmp = None
        self.t0 = None

    # -- lifecycle -------------------------------------------------------
    def start(self):
        binary = fetch.resolve(self.severin)
        if binary is None:
            raise RuntimeError(fetch.not_found_message(self.severin))
        os.makedirs(self.outdir, exist_ok=True)
        if self.port is None:
            self.port = wd.free_port()
        self._tmp = tempfile.mkdtemp(prefix="severinium-")
        env = dict(os.environ if self.env is None else self.env)
        env.setdefault("XDG_RUNTIME_DIR", self._tmp)  # silences a cosmetic warning
        argv = [binary, "--headless",
                f"--window-size={self.width}x{self.height}",
                f"--webdriver={self.port}"]
        if self.package_id:
            argv += [f"--severin-package-id={self.package_id}",
                     f"--severin-package-root={self.package_root}",
                     f"--severin-entry={self.entry or 'index.html'}"]
        elif self.entry:
            argv.append(self.url_for(self.entry))
        argv += self.extra_args
        self._log = open(os.path.join(self.outdir, "severin.log"), "ab")
        self._proc = subprocess.Popen(argv, stdout=self._log,
                                      stderr=subprocess.STDOUT, env=env)
        try:
            wd.wait_until_up(self.port, timeout=self.start_timeout)
        except Exception:
            self._proc.terminate()
            raise RuntimeError(
                f"severin did not open a WebDriver server on port {self.port}; "
                f"see {self._log.name}") from None
        self.session = wd.Session(self.port, width=self.width, height=self.height)
        self.t0 = time.time()
        if self.verbose:
            print(f"severin up: webdriver:{self.port} pid={self._proc.pid}")
        return self

    def close(self):
        if self.session is not None:
            self.session.close()
            self.session = None
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None
        if self._log is not None:
            self._log.close()
            self._log = None
        if self._tmp is not None:
            shutil.rmtree(self._tmp, ignore_errors=True)
            self._tmp = None

    def __enter__(self):
        if self.session is None:
            self.start()
        return self

    def __exit__(self, *exc):
        self.close()

    # -- navigation --------------------------------------------------------
    def url_for(self, target):
        """Resolve a target to a navigable URL for this harness."""
        if target is None:
            raise ValueError("no entry/target given")
        if "://" in target:  # already absolute: file:, asset:, http:, data:
            return target
        if self.package_id:
            return f"asset://{self.package_id}/{target}"
        return "file://" + os.path.abspath(os.path.join(self.base_dir, target))

    def goto(self, target=None):
        url = self.url_for(target or self.entry)
        self.session.navigate(url)
        self.record({"step": "goto", "ok": True, "detail": url})
        return url

    # -- scripting -----------------------------------------------------------
    def js(self, script):
        return self.session.execute(script)

    def wait_for(self, script, timeout=20.0, poll=0.15):
        return self.session.wait_for(script, timeout=timeout, poll=poll)

    def sleep(self, seconds):
        time.sleep(seconds)

    def check(self, name, script, timeout=None):
        """Named assertion. With `timeout`: must become true within it.
        Without: must be true right now."""
        t0 = time.time()
        try:
            if timeout is None:
                value = self.session.execute(script)
                ok = bool(value)
                detail = f"value={value!r}"
            else:
                value = self.session.wait_for(script, timeout=timeout)
                ok = True
                detail = f"value={value!r} after {time.time() - t0:.2f}s"
        except Exception as e:
            ok, detail = False, f"{type(e).__name__}: {e}"
        self.record({"step": "check", "name": name, "ok": ok, "detail": detail})
        return ok

    def click(self, selector):
        s = json.dumps(selector)
        return self.js(
            f'var el = document.querySelector({s});'
            f'if (!el) throw new Error("no element matching " + {s});'
            f'el.click(); return "clicked"')

    # -- real input (WebDriver Actions) ---------------------------------
    # click()/fill() above are DOM shortcuts: el.click() moves no pointer,
    # sets no :hover, fires no pointerover/pointerdown and moves no focus.
    # These go through the browser's own input path instead, so menus that
    # open on hover, press-drag-release, focus and keyboard handling are
    # exercised for real. Coordinates are viewport CSS pixels.

    _KEYS = {"enter": "\ue007", "return": "\ue006", "escape": "\ue00c", "esc": "\ue00c",
             "tab": "\ue004", "backspace": "\ue003", "delete": "\ue017", "space": " ",
             "arrowup": "\ue013", "arrowdown": "\ue015", "arrowleft": "\ue012",
             "arrowright": "\ue014", "home": "\ue011", "end": "\ue010",
             "pageup": "\ue00e", "pagedown": "\ue00f", "shift": "\ue008",
             "ctrl": "\ue009", "control": "\ue009", "alt": "\ue00a", "meta": "\ue03d",
             **{f"f{n}": chr(0xe031 + n - 1) for n in range(1, 13)}}

    def _pointer(self, *steps):
        self.session.actions([{"type": "pointer", "id": "mouse",
                               "parameters": {"pointerType": "mouse"},
                               "actions": list(steps)}])

    def center(self, selector):
        """Viewport coordinates of an element's centre."""
        s = json.dumps(selector)
        x, y = self.js(f'var el = document.querySelector({s});'
                       f'if (!el) throw new Error("no element matching " + {s});'
                       f'var r = el.getBoundingClientRect();'
                       f'return [r.left + r.width / 2, r.top + r.height / 2];')
        return round(x), round(y)

    def move(self, x, y, duration=80):
        """Move the real pointer (hover state and over/out events follow)."""
        self._pointer({"type": "pointerMove", "x": int(x), "y": int(y), "duration": int(duration)})
        return [int(x), int(y)]

    def hover(self, selector, duration=80):
        return self.move(*self.center(selector), duration=duration)

    def press(self, selector=None, x=None, y=None, button=0):
        """A real click: move there, press, release."""
        if selector is not None:
            x, y = self.center(selector)
        self._pointer({"type": "pointerMove", "x": int(x), "y": int(y), "duration": 50},
                      {"type": "pointerDown", "button": button},
                      {"type": "pointerUp", "button": button})
        return [int(x), int(y)]

    def drag(self, source, target, button=0, settle=0.15):
        """Press on one element, move to another, release there. The target
        is located after the press, so it may be something the press opens
        (a menu item); the button stays held between the two calls."""
        x1, y1 = self.center(source)
        self._pointer({"type": "pointerMove", "x": x1, "y": y1, "duration": 50},
                      {"type": "pointerDown", "button": button})
        try:
            time.sleep(settle)
            x2, y2 = self.center(target)
            self._pointer({"type": "pointerMove", "x": x2, "y": y2, "duration": 150},
                          {"type": "pointerUp", "button": button})
        except Exception:
            self.session.release_actions()
            raise
        return [[x1, y1], [x2, y2]]

    def keys(self, spec):
        """Press keys: space-separated chords, e.g. "Alt+v ArrowDown Enter",
        "Ctrl+=", "F10", "Escape". A chord holds its modifiers while the
        last key is pressed; a single character types itself."""
        actions = []
        for chord in str(spec).split():
            parts = [p for p in chord.split("+") if p] or ["+"]
            if chord.endswith("++"):
                parts = chord[:-2].split("+") + ["+"]
            codes = [self._KEYS.get(p.lower(), p) for p in parts]
            for code in codes:
                actions.append({"type": "keyDown", "value": code})
            for code in reversed(codes):
                actions.append({"type": "keyUp", "value": code})
        self.session.actions([{"type": "key", "id": "keyboard", "actions": actions}])
        return spec

    def fill(self, selector, value, event="input"):
        s, v, ev = json.dumps(selector), json.dumps(value), json.dumps(event)
        return self.js(
            f'var el = document.querySelector({s});'
            f'if (!el) throw new Error("no element matching " + {s});'
            f'el.value = {v};'
            f'el.dispatchEvent(new Event({ev}, {{bubbles: true}})); return "filled"')

    # -- asking the page: text answers to visual questions ----------------
    # A screenshot costs a full-frame look; a DOM query costs nothing. These
    # move questions down that ladder: point at a pixel you already saw and
    # ask what it is; read what something says; move the viewport.

    def at(self, x, y):
        """What is at PNG pixel (x, y)? Answered in text, no second look.

        Coordinates are viewport coordinates — the same space as the
        screenshot. Returns tag/id/class, text, viewport + document rect,
        colors, font size, visibility, interactivity, a verified CSS
        selector, and — when the topmost element itself isn't the thing to
        act on — the nearest interactive ancestor (`via`).
        """
        return json.loads(self.js(_sub(_AT_JS,
            X=json.dumps(int(x)), Y=json.dumps(int(y)),
            INTER=json.dumps(self.INTERACTIVE))))

    def text(self, selector, limit=4000):
        """An element's rendered text (innerText), trimmed per line — the
        cheap way to read what something says without a screenshot."""
        return self.js(_sub(_TEXT_JS, SEL=json.dumps(selector),
                            LIMIT=json.dumps(int(limit))))

    def scroll(self, x=0, y=0):
        """Scroll to an absolute document position; -> [scrollX, scrollY]."""
        return json.loads(self.js(
            f"window.scrollTo({int(x)}, {int(y)}); "
            f"return JSON.stringify([window.scrollX, window.scrollY])"))

    # -- seeing the UI: DOM mutations that make the PNG legible ------------
    # Everything here is additive and reversible: overlays, badges, injected
    # <style> tags and hidden elements all carry data-sev* markers, so
    # reset() strips every trace and the page is exactly as it was.

    def elements(self, selector=None, visible_only=False):
        """List elements as JSON-friendly dicts (index, tag, id, text, rect).

        The agent's map of the page: what exists, what it says, where it is.
        Pair with labels() to see the same numbering in a screenshot.
        """
        return json.loads(self.js(_sub(_ELEMENTS_JS,
            SEL=json.dumps(selector or self.INTERACTIVE),
            VIS=json.dumps(bool(visible_only)), ENTRY=_ELEMENT_ENTRY_JS)))

    def labels(self, selector=None, color="#ff00ff"):
        """Stamp 0..n-1 on visible elements and draw matching badges+boxes
        as a pointer-transparent overlay — then take a screenshot and read
        the numbers off the PNG. Returns the same list as elements(), so
        number N in the image is entry N here, clickable via click_nth(N).
        """
        return json.loads(self.js(_sub(_LABELS_JS,
            SEL=json.dumps(selector or self.INTERACTIVE),
            COLOR=json.dumps(color), ENTRY=_ELEMENT_ENTRY_JS)))

    def click_nth(self, i):
        """Click the element labeled i by labels()."""
        return self.js(_sub(_CLICK_NTH_JS, I=str(int(i))))

    def fill_nth(self, i, value, event="input"):
        """Fill the input labeled i by labels()."""
        return self.js(_sub(_FILL_NTH_JS, I=str(int(i)),
                            VAL=json.dumps(value), EV=json.dumps(event)))

    def hide(self, selector):
        """display:none a selector (reversible; original style is kept in
        data-sev-hidden). Use it to strip clutter so a screenshot shows one
        thing clearly."""
        return self.js(_sub(_HIDE_JS, SEL=json.dumps(selector)))

    def show(self, selector=None):
        """Undo hide() — everything hidden, or just those matching selector."""
        return self.js(_sub(_SHOW_JS,
                            SEL=json.dumps(selector or "[data-sev-hidden]")))

    def css(self, text):
        """Inject a <style data-sev> with arbitrary CSS. Change colors, blow
        up font sizes, force layouts — then screenshot the effect."""
        return self.js(_sub(_CSS_JS, TEXT=json.dumps(text)))

    def annotate(self, text, x=12, y=12, size=28, color="#000000",
                 bg="#ff00ff"):
        """Paint big text onto the page (fixed position). Marks a state in
        the PNG so shots are self-describing later."""
        return self.js(_sub(_ANNOTATE_JS, TEXT=json.dumps(text),
                            X=json.dumps(int(x)), Y=json.dumps(int(y)),
                            SIZE=json.dumps(int(size)),
                            COLOR=json.dumps(color), BG=json.dumps(bg)))

    def tree(self, max_depth=8, max_lines=120):
        """Indented outline of the live DOM with geometry — the textual
        counterpart to a screenshot."""
        return self.js(_sub(_TREE_JS, MAXD=json.dumps(int(max_depth)),
                            MAXL=json.dumps(int(max_lines))))

    def reset(self):
        """Remove every severinium injection: overlays, badges, styles,
        annotations; unhide everything; strip data-sev-* attributes."""
        return self.js(_RESET_JS)

    INTERACTIVE = ("a, button, input, select, textarea, summary, label, "
                   "[onclick], [role='button'], [role='link'], "
                   "[role='checkbox'], [role='tab'], [role='menuitem'], "
                   "[tabindex]")

    def shot(self, name, min_colors=None, max_top_ratio=None):
        """Screenshot + verify it is not a blank shell (no eyes needed)."""
        path = self.shot_path(name)
        self.session.screenshot(path)
        w, h = pngstat.size(path)
        ok, detail = True, f"{w}x{h}"
        if min_colors is not None or max_top_ratio is not None:
            try:
                st = pngstat.stats(path)
            except Exception as e:
                self.record({"step": "shot", "name": name, "ok": False,
                             "detail": f"PNG unreadable: {e}", "path": path})
                return False
            detail = (f"{st['width']}x{st['height']}, "
                      f"{st['distinct_colors']} distinct colors, "
                      f"top {st['top_color']} {st['top_ratio']:.0%}")
            if min_colors is not None and st["distinct_colors"] < min_colors:
                ok = False
                detail += f" — suspiciously blank (< {min_colors} colors)"
            if max_top_ratio is not None and st["top_ratio"] > max_top_ratio:
                ok = False
                detail += f" — one color covers {st['top_ratio']:.0%} of the frame"
        self.record({"step": "shot", "name": name, "ok": ok,
                     "detail": detail, "path": path})
        return ok

    def shot_path(self, name):
        """Where shot `name` lands: outdir/<name>.png (name is flattened)."""
        return os.path.join(self.outdir,
                            os.path.basename(name).removesuffix(".png") + ".png")

    # -- reporting -------------------------------------------------------------
    def record(self, entry):
        """Append a result entry (and print it when verbose)."""
        self.results.append(entry)
        if self.verbose:
            mark = "PASS" if entry.get("ok") else "FAIL"
            label = entry.get("name") or entry.get("step")
            extra = entry.get("detail", "")
            print(f"  [{mark}] {label}" + (f" — {extra}" if extra else ""))

    @property
    def passed(self):
        return sum(1 for r in self.results if r.get("ok"))

    @property
    def failed(self):
        return sum(1 for r in self.results if not r.get("ok"))

    def report(self, path=None):
        """Machine-readable summary; optionally written as JSON."""
        data = {
            "tool": "severinium", "version": __version__,
            "entry": self.entry, "package_id": self.package_id,
            "viewport": [self.width, self.height],
            "elapsed_s": round(time.time() - self.t0, 2) if self.t0 else None,
            "passed": self.passed, "failed": self.failed,
            "results": self.results,
        }
        if path:
            path = os.path.abspath(path)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                json.dump(data, f, indent=2)
        return data


# -- injected JavaScript -----------------------------------------------------
# Templates use @TOKEN@ substitution (not %-formatting) so CSS percentages and
# JS operators don't need escaping. Every snippet is one execute/sync call and
# leaves data-sev* markers behind for reset() to find.

def _sub(tpl, **kw):
    for k, v in kw.items():
        tpl = tpl.replace("@%s@" % k, v)
    return tpl


_ELEMENT_ENTRY_JS = """{i: i, tag: el.tagName.toLowerCase(), id: el.id || '',
    cls: (el.getAttribute('class') || '').trim().split(/\\s+/).filter(Boolean).join('.'),
    text: String(t).replace(/\\s+/g, ' ').trim().slice(0, 60),
    rect: [Math.round(r.left + vx), Math.round(r.top + vy),
           Math.round(r.width), Math.round(r.height)],
    center: [Math.round(r.left + vx + r.width / 2),
             Math.round(r.top + vy + r.height / 2)],
    visible: vis}"""

_AT_JS = """var X = @X@, Y = @Y@, INTER = @INTER@;
var el = document.elementFromPoint(X, Y);
if (!el) return JSON.stringify({hit: false, x: X, y: Y});
function ownText(e) {
  var t = '';
  for (var c = e.firstChild; c; c = c.nextSibling)
    if (c.nodeType === 3) t += c.nodeValue;
  return t.replace(/\\s+/g, ' ').trim();
}
function selFor(target) {
  function uniq(s) {
    try {
      var m = document.querySelectorAll(s);
      return m.length === 1 && m[0] === target;
    } catch (err) { return false; }
  }
  var sel = null, node = target, depth = 0;
  while (node && node.nodeType === 1 && depth < 6) {
    var tag = node.tagName.toLowerCase();
    var opts = [];
    if (node.id && /^[A-Za-z][-\\w.]*$/.test(node.id)) opts.push('#' + node.id);
    var cls = (node.getAttribute('class') || '').trim().split(/\\s+/)
      .filter(Boolean).slice(0, 2)
      .map(function (c) { return c.replace(/[^\\w-]/g, ''); })
      .filter(Boolean);
    var base = tag + (cls.length ? '.' + cls.join('.') : '');
    var idx = 1, sib = node;
    while ((sib = sib.previousElementSibling)) idx++;
    opts.push(base + ':nth-of-type(' + idx + ')');
    opts.push(base);
    for (var k = 0; k < opts.length; k++) {
      var full = sel ? opts[k] + ' ' + sel : opts[k];
      if (uniq(full)) return full;
    }
    sel = sel ? base + ':nth-of-type(' + idx + ') ' + sel
              : base + ':nth-of-type(' + idx + ')';
    node = node.parentElement; depth++;
  }
  return sel;
}
var r = el.getBoundingClientRect(), cs = window.getComputedStyle(el);
var t = (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') ? el.value : ownText(el);
var anc = el.closest('a,button,input,select,textarea,label,summary,'
  + '[role],[onclick],[tabindex]');
return JSON.stringify({hit: true, x: X, y: Y,
  tag: el.tagName.toLowerCase(), id: el.id || '',
  cls: (el.getAttribute('class') || '').trim().split(/\\s+/).filter(Boolean).join('.'),
  text: String(t).replace(/\\s+/g, ' ').trim().slice(0, 80),
  rect: [Math.round(r.left), Math.round(r.top),
         Math.round(r.width), Math.round(r.height)],
  page: [Math.round(r.left + window.scrollX), Math.round(r.top + window.scrollY)],
  bg: cs.backgroundColor, fg: cs.color, font: cs.fontSize,
  visible: cs.display !== 'none' && cs.visibility !== 'hidden'
           && r.width >= 1 && r.height >= 1,
  interactive: el.matches(INTER),
  sel: selFor(el),
  via: (anc && anc !== el) ? {tag: anc.tagName.toLowerCase(), id: anc.id || '',
       sel: selFor(anc)} : null});"""

_TEXT_JS = """var el = document.querySelector(@SEL@);
if (!el) throw new Error('no element matching ' + @SEL@);
var BLOCK = /^(ADDRESS|ARTICLE|ASIDE|BLOCKQUOTE|BR|DD|DIV|DL|DT|FIELDSET|FIGCAPTION|FIGURE|FOOTER|FORM|H[1-6]|HEADER|HR|LI|MAIN|NAV|OL|P|PRE|SECTION|TABLE|TR|UL)$/;
function hidden(e) {
  var cs = window.getComputedStyle(e);
  return cs.display === 'none' || cs.visibility === 'hidden';
}
function collect(e, out) {
  for (var c = e.firstChild; c; c = c.nextSibling) {
    if (c.nodeType === 3) out.push(c.nodeValue);
    else if (c.nodeType === 1 && !hidden(c)) {
      var b = BLOCK.test(c.tagName);
      if (b && out.length && out[out.length - 1] !== '\\n') out.push('\\n');
      collect(c, out);
      if (b) out.push('\\n');
    }
  }
}
var out = [];
collect(el, out);
return out.join('').split('\\n').map(function (s) { return s.trim(); })
        .filter(Boolean).join('\\n').slice(0, @LIMIT@);"""

_ELEMENTS_JS = """var sel = @SEL@, visOnly = @VIS@;
var els = Array.prototype.slice.call(document.querySelectorAll(sel));
var vx = window.scrollX, vy = window.scrollY, out = [];
for (var i = 0; i < els.length; i++) {
  var el = els[i], r = el.getBoundingClientRect();
  var cs = window.getComputedStyle(el);
  var vis = cs.display !== 'none' && cs.visibility !== 'hidden'
            && r.width >= 1 && r.height >= 1;
  if (!vis && visOnly) continue;
  var t = (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')
          ? el.value : (el.textContent || '');
  out.push(@ENTRY@);
}
return JSON.stringify(out);"""

_LABELS_JS = """var sel = @SEL@, color = @COLOR@;
var els = Array.prototype.slice.call(document.querySelectorAll(sel));
var old = document.getElementById('sev-overlay'); if (old) old.remove();
var ov = document.createElement('div'); ov.id = 'sev-overlay';
ov.setAttribute('data-sev', 'overlay');
ov.style.cssText = 'position:absolute;left:0;top:0;margin:0;padding:0;border:0;'
  + 'width:' + document.documentElement.scrollWidth + 'px;'
  + 'height:' + document.documentElement.scrollHeight + 'px;'
  + 'pointer-events:none;z-index:2147483647;';
(document.body || document.documentElement).appendChild(ov);
var vx = window.scrollX, vy = window.scrollY, out = [];
for (var i = 0; i < els.length; i++) {
  var el = els[i], r = el.getBoundingClientRect();
  var cs = window.getComputedStyle(el);
  var vis = cs.display !== 'none' && cs.visibility !== 'hidden'
            && r.width >= 1 && r.height >= 1;
  el.setAttribute('data-sev-i', String(i));
  if (vis) {
    var box = document.createElement('div');
    box.style.cssText = 'position:absolute;pointer-events:none;margin:0;padding:0;'
      + 'border:2px solid ' + color + ';background:transparent;';
    box.style.left = (r.left + vx) + 'px'; box.style.top = (r.top + vy) + 'px';
    box.style.width = r.width + 'px'; box.style.height = r.height + 'px';
    ov.appendChild(box);
    var b = document.createElement('div');
    b.textContent = String(i);
    b.style.cssText = 'position:absolute;pointer-events:none;margin:0;'
      + 'background:' + color + ';color:#000;'
      + 'font:bold 12px/16px monospace;padding:0 3px;border-radius:3px;'
      + 'white-space:nowrap;';
    b.style.left = (r.left + vx) + 'px';
    b.style.top = Math.max(0, r.top + vy - 16) + 'px';
    ov.appendChild(b);
  }
  var t = (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')
          ? el.value : (el.textContent || '');
  out.push(@ENTRY@);
}
return JSON.stringify(out);"""

_CLICK_NTH_JS = """var el = document.querySelector('[data-sev-i="@I@"]');
if (!el) throw new Error('no element labeled @I@ — call labels() first');
el.click();
return 'clicked ' + el.tagName.toLowerCase() + (el.id ? '#' + el.id : '');"""

_FILL_NTH_JS = """var el = document.querySelector('[data-sev-i="@I@"]');
if (!el) throw new Error('no element labeled @I@ — call labels() first');
if (!('value' in el)) throw new Error('element @I@ is not fillable ('
  + el.tagName.toLowerCase() + ')');
el.value = @VAL@;
el.dispatchEvent(new Event(@EV@, {bubbles: true}));
return 'filled ' + el.tagName.toLowerCase() + (el.id ? '#' + el.id : '');"""

_HIDE_JS = """var els = document.querySelectorAll(@SEL@), n = 0;
for (var i = 0; i < els.length; i++) {
  var el = els[i];
  if (el.getAttribute('data-sev-hidden') !== null) continue;
  el.setAttribute('data-sev-hidden', el.style.display || '');
  el.style.display = 'none'; n++;
}
return 'hid ' + n + ' element(s)';"""

_SHOW_JS = """var els = document.querySelectorAll(@SEL@), n = 0;
for (var i = 0; i < els.length; i++) {
  var el = els[i];
  if (el.getAttribute('data-sev-hidden') === null) continue;
  el.style.display = el.getAttribute('data-sev-hidden');
  el.removeAttribute('data-sev-hidden'); n++;
}
return 'showed ' + n + ' element(s)';"""

_CSS_JS = """var s = document.createElement('style');
s.setAttribute('data-sev', 'style');
s.textContent = @TEXT@;
(document.head || document.documentElement).appendChild(s);
return 'style injected';"""

_ANNOTATE_JS = """var d = document.createElement('div');
d.setAttribute('data-sev', 'annotate');
d.textContent = @TEXT@;
d.style.cssText = 'position:fixed;z-index:2147483647;margin:0;'
  + 'pointer-events:none;left:@X@px;top:@Y@px;font:bold @SIZE@px monospace;'
  + 'color:@COLOR@;background:@BG@;padding:2px 8px;border-radius:4px;';
(document.body || document.documentElement).appendChild(d);
return 'annotated';"""

_RESET_JS = """var n = 0;
Array.prototype.forEach.call(
  document.querySelectorAll('style[data-sev], [data-sev="annotate"]'),
  function (el) { el.remove(); n++; });
var ov = document.getElementById('sev-overlay');
if (ov) { ov.remove(); n++; }
Array.prototype.forEach.call(document.querySelectorAll('[data-sev-i]'),
  function (el) { el.removeAttribute('data-sev-i'); });
Array.prototype.forEach.call(document.querySelectorAll('[data-sev-hidden]'),
  function (el) {
    el.style.display = el.getAttribute('data-sev-hidden');
    el.removeAttribute('data-sev-hidden'); n++;
  });
return 'reset ' + n + ' injection(s)';"""

_TREE_JS = """var MAXD = @MAXD@, MAXL = @MAXL@, out = [], nodes = 0;
function ownText(el) {
  var t = '';
  for (var c = el.firstChild; c; c = c.nextSibling)
    if (c.nodeType === 3) t += c.nodeValue;
  return t.replace(/\\s+/g, ' ').trim();
}
function walk(el, depth) {
  if (out.length >= MAXL || nodes++ > 4000) return;
  var r = el.getBoundingClientRect();
  var cs = window.getComputedStyle(el);
  var hidden = cs.display === 'none' || cs.visibility === 'hidden';
  var label = el.tagName.toLowerCase();
  if (el.id) label += '#' + el.id;
  var cls = (el.getAttribute('class') || '').trim();
  if (cls) label += '.' + cls.split(/\\s+/).join('.');
  var own = ownText(el).slice(0, 40);
  out.push('  '.repeat(depth) + label
    + (hidden ? ' [hidden]' : '')
    + (own ? ' "' + own + '"' : '')
    + '  @' + Math.round(r.left + window.scrollX) + ','
    + Math.round(r.top + window.scrollY)
    + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
  if (depth < MAXD)
    for (var i = 0; i < el.children.length; i++) walk(el.children[i], depth + 1);
}
walk(document.body || document.documentElement, 0);
return out.join('\\n');"""
