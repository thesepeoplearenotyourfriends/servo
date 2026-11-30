"""A long-running agent session: severin stays up; every step is one call.

An agent that wants to *see* the UI works in a tight loop — mutate the DOM,
screenshot, look, mutate again. Relaunching the browser per step makes that
loop slow and stateless. `serve` keeps one headless severin (and its live
DOM) alive and exposes it on 127.0.0.1 as a tiny JSON API; `ctl` is the
one-shot client an agent calls from the shell:

    python3 -m severinium serve my-plan.json &      # once
    python3 -m severinium ctl labels                # number everything
    python3 -m severinium ctl shot 01-labeled
    python3 -m severinium ctl diff                  # last two shots
    python3 -m severinium ctl click_nth 3
    python3 -m severinium ctl batch "labels" "click_nth 3" "sleep 0.3" \
            "shot after" "diff"                     # the whole loop, one call
    python3 -m severinium ctl stop

The session file (default ./severinium-session.json, override with
--session or $SEVERINIUM_SESSION) records the port and pid so ctl can find
a server started by an earlier shell.
"""
import json, os, re, shlex, signal, subprocess, sys, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__, pngstat
from .runner import build_harness
from . import wd

DEFAULT_SESSION_FILE = "severinium-session.json"


def session_path(path=None):
    return os.path.abspath(path or os.environ.get("SEVERINIUM_SESSION")
                           or DEFAULT_SESSION_FILE)


def _shot(h, args):
    path = h.shot_path(args.get("name", "shot"))
    h.session.screenshot(path)
    st = pngstat.stats(path)
    h._last_shots.append(path)
    ok = True
    if args.get("min_colors") is not None and st["distinct_colors"] < args["min_colors"]:
        ok = False
    if args.get("max_top_ratio") is not None and st["top_ratio"] > args["max_top_ratio"]:
        ok = False
    return {"path": path, "stats": st, "ok": ok}


# ops: name -> (positional arg names, handler(harness, args) -> dict)
# (kept as data so `ctl` can map CLI positionals onto them)
OPS = {}


def op(*positional):
    def deco(fn):
        OPS[fn.__name__] = (positional, fn)
        return fn
    return deco


@op()
def ping(h, args):
    url = h.url_for(h.entry) if h.entry else None
    return {"version": __version__, "entry": h.entry, "package_id": h.package_id,
            "viewport": [h.width, h.height], "outdir": h.outdir,
            "url": url,
            "shots": h._last_shots[-3:]}


@op("target")
def goto(h, args):
    return {"url": h.goto(args.get("target"))}


@op("script")
def js(h, args):
    return {"value": h.js(args["script"])}


@op("script")
def wait(h, args):
    value = h.wait_for(args["script"], timeout=args.get("timeout", 20.0))
    return {"value": value}


@op("name", "script")
def check(h, args):
    ok = h.check(args["name"], args["script"], timeout=args.get("timeout"))
    return {"ok": ok}


@op("selector")
def click(h, args):
    return {"result": h.click(args["selector"])}


@op("selector")
def hover(h, args):
    return {"at": h.hover(args["selector"])}


@op("x", "y")
def move(h, args):
    return {"at": h.move(args["x"], args["y"])}


@op("selector")
def press(h, args):
    if args.get("selector") is not None:
        return {"at": h.press(args["selector"])}
    return {"at": h.press(x=args["x"], y=args["y"])}


@op("source", "target")
def drag(h, args):
    return {"path": h.drag(args["source"], args["target"])}


@op("spec")
def keys(h, args):
    return {"keys": h.keys(args["spec"])}


@op("selector", "value")
def fill(h, args):
    return {"result": h.fill(args["selector"], args.get("value", ""),
                             event=args.get("event", "input"))}


@op("seconds")
def sleep(h, args):
    h.sleep(float(args.get("seconds", 0.5)))
    return {}


@op("name")
def shot(h, args):
    return _shot(h, args)


@op("path")
def preview(h, args):
    path = args.get("path") or (h._last_shots[-1] if h._last_shots else None)
    if not path:
        raise ValueError("no shot taken yet; pass path=NAME.png")
    path = _resolve(h, path)
    return {"path": path, "text": pngstat.ascii_preview(path, cols=args.get("cols", 72))}


@op("path")
def stats(h, args):
    path = _resolve(h, args.get("path") or (h._last_shots[-1] if h._last_shots else None))
    return {"path": path, "stats": pngstat.stats(path)}


@op("path")
def colormap(h, args):
    path = _resolve(h, args.get("path") or (h._last_shots[-1] if h._last_shots else None))
    return {"path": path, "text": pngstat.color_map(path, cols=args.get("cols", 16))}


@op("path")
def palette(h, args):
    path = _resolve(h, args.get("path") or (h._last_shots[-1] if h._last_shots else None))
    return {"path": path, "palette": pngstat.palette(path, n=args.get("n", 8))}


@op("a", "b")
def diff(h, args):
    shots = h._last_shots
    a = args.get("a") or (shots[-2] if len(shots) >= 2 else None)
    b = args.get("b") or (shots[-1] if shots else None)
    if not a or not b:
        raise ValueError("need two shots: diff a=... b=... (or take two shots first)")
    d = pngstat.diff(_resolve(h, a), _resolve(h, b), tol=args.get("tol", 0),
                     cols=args.get("cols", 48))
    d["a"], d["b"] = a, b
    return d


@op("selector")
def elements(h, args):
    return {"elements": h.elements(args.get("selector"),
                                   visible_only=args.get("visible_only", False))}


@op("selector")
def labels(h, args):
    return {"elements": h.labels(args.get("selector"), color=args.get("color", "#ff00ff"))}


@op("i")
def click_nth(h, args):
    return {"result": h.click_nth(args["i"])}


@op("i", "value")
def fill_nth(h, args):
    return {"result": h.fill_nth(args["i"], args.get("value", ""),
                                 event=args.get("event", "input"))}


@op("x", "y")
def at(h, args):
    return h.at(int(args.get("x", 0)), int(args.get("y", 0)))


@op("selector")
def text(h, args):
    return {"text": h.text(args["selector"], limit=args.get("limit", 4000))}


@op("x", "y")
def scroll(h, args):
    return {"scroll": h.scroll(args.get("x", 0), args.get("y", 0))}


@op("path", "x", "y", "w", "h", "out", "scale")
def crop(h, args):
    src = _resolve(h, args.get("path") or (h._last_shots[-1] if h._last_shots else None))
    x, y, w, hh = (int(args.get(k, 0)) for k in ("x", "y", "w", "h"))
    if args.get("sel"):                  # crop to an element's box (+pad)
        s = json.dumps(args["sel"])
        r = json.loads(h.js(
            "var el = document.querySelector(" + s + ");"
            "if (!el) throw new Error('no element matching ' + " + s + ");"
            "var r = el.getBoundingClientRect();"
            "return JSON.stringify([r.left, r.top, r.width, r.height])"))
        pad = int(args.get("pad", 12))
        x, y = max(0, int(r[0]) - pad), max(0, int(r[1]) - pad)
        w, hh = int(r[2]) + 2 * pad, int(r[3]) + 2 * pad
    out = args.get("out") or h.shot_path(
        os.path.basename(src).removesuffix(".png") + ".crop")
    return {"crop": pngstat.crop(src, x, y, w, hh,
                                 scale=int(args.get("scale", 1)), out=out)}


@op()
def survey(h, args):
    """One-call re-orientation: everything textual the page can say about
    itself, so re-orienting after an action costs one turn, not four."""
    st = json.loads(h.js(
        "return JSON.stringify({url: location.href, title: document.title,"
        " scroll: [window.scrollX, window.scrollY],"
        " page: [document.documentElement.scrollWidth,"
        "         document.documentElement.scrollHeight],"
        " labeled: document.querySelectorAll('[data-sev-i]').length})"))
    st["labeled"] = bool(st.get("labeled"))
    st["viewport"] = [h.width, h.height]
    st["elements"] = h.elements(visible_only=bool(args.get("visible_only", True)))
    st["shots"] = h._last_shots[-3:]
    return st


@op("*ops")
def batch(h, args):
    """Run several ops in one call — the see->act->verify loop in one turn.

    Entries are op strings with positional args (`"click_nth 3"`,
    `"shot after"`) or {op, args} dicts for anything fancier. Stops at the
    first failure unless keep_going; `stop` and nested `batch` are refused.
    """
    seq = args.get("ops") or []
    if isinstance(seq, str):
        seq = [seq]
    keep_going = bool(args.get("keep_going", False))
    results = []
    for entry in seq:
        if isinstance(entry, dict):
            name = str(entry.get("op", ""))
            pargs, op_args = [], dict(entry.get("args") or {})
        else:
            parts = shlex.split(str(entry))
            if not parts:
                continue
            name, pargs, op_args = parts[0], parts[1:], {}
            kv = [t for t in pargs if _KWARG_RE.match(t)]
            if kv:
                warn = (
                    "batch string entries are positional-only; "
                    f"{', '.join(kv)} look(s) like key=value options — "
                    "use a dict entry {\"op\": ..., \"args\": {...}} instead")
            else:
                warn = None
        out = {"op": name}
        try:
            if name == "batch":
                raise ValueError("no nested batch")
            if name == "stop":
                raise ValueError("use `ctl stop` directly, not inside batch")
            if name not in OPS:
                raise ValueError(f"unknown op {name!r}; have: "
                                 f"{', '.join(sorted(OPS))}")
            names, fn = OPS[name]
            fixed = [n for n in names if not str(n).startswith("*")]
            for nm, val in zip(fixed, pargs):
                op_args.setdefault(nm, _parse_value(val))
            res = fn(h, op_args)
            if isinstance(res, dict):
                out.update(res)
                out["ok"] = bool(res.get("ok", True))
            else:
                out["ok"] = True
        except Exception as e:
            out["ok"] = False
            out["error"] = f"{type(e).__name__}: {e}"
        if warn:
            out["warning"] = warn
        results.append(out)
        if not out["ok"] and not keep_going:
            break
    return {"ok": all(r["ok"] for r in results) if results else True,
            "ran": len(results), "results": results}


@op("selector")
def hide(h, args):
    return {"result": h.hide(args["selector"])}


@op("selector")
def show(h, args):
    return {"result": h.show(args.get("selector"))}


@op("text")
def css(h, args):
    return {"result": h.css(args["text"])}


@op("text")
def annotate(h, args):
    h.annotate(args.get("text", ""), x=args.get("x", 12), y=args.get("y", 12),
               size=args.get("size", 28), color=args.get("color", "#000000"),
               bg=args.get("bg", "#ff00ff"))
    return {}


@op()
def tree(h, args):
    return {"text": h.tree(max_depth=args.get("max_depth", 8),
                           max_lines=args.get("max_lines", 120))}


@op()
def reset(h, args):
    return {"result": h.reset()}


@op("path")
def report(h, args):
    path = args.get("path") or os.path.join(h.outdir, "report.json")
    return h.report(path)


@op()
def stop(h, args):
    return {"stopping": True}


def _resolve(h, path):
    if not path:
        raise ValueError("no screenshot path given and none taken yet")
    if os.path.exists(path):
        return path
    cand = os.path.join(h.outdir, os.path.basename(path))
    if not cand.endswith(".png"):
        cand += ".png"
    return cand


class _Handler(BaseHTTPRequestHandler):
    server_version = "severinium/" + __version__

    def log_message(self, *a):      # keep the agent's console quiet
        pass

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            req = json.loads(self.rfile.read(n).decode() or "{}")
            op_name = req.get("op", "")
            if op_name not in OPS:
                raise ValueError(f"unknown op {op_name!r}; have: {', '.join(sorted(OPS))}")
            positional, fn = OPS[op_name]
            args = req.get("args") or {}
            with self.server.lock:
                out = fn(self.server.harness, args)
            self._send({"ok": True, **out})
            if op_name == "stop":
                threading.Thread(target=self.server.shutdown, daemon=True).start()
        except Exception as e:
            self._send({"ok": False, "error": f"{type(e).__name__}: {e}"})

    def _send(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class AgentServer:
    """Owns a Harness and serves OPS over HTTP until stopped."""

    def __init__(self, harness, session_file=None):
        self.harness = harness
        self.session_file = session_path(session_file)
        self.httpd = None
        self._t0 = time.time()

    def start(self, goto_entry=True, ready_timeout=10.0):
        self.harness.start()
        self.harness._last_shots = []
        if goto_entry and self.harness.entry:
            try:
                self.harness.goto()
                self.harness.wait_for(
                    "return document.readyState === 'complete'", timeout=ready_timeout)
            except Exception as e:
                print(f"warning: initial goto/wait failed: {e}", file=sys.stderr)
        port = self.harness.port
        api_port = wd.free_port()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", api_port), _Handler)
        self.httpd.daemon_threads = True
        self.httpd.lock = threading.Lock()
        self.httpd.harness = self.harness
        self.httpd.agent_server = self
        with open(self.session_file, "w") as f:
            json.dump({"port": api_port, "webdriver": port, "pid": os.getpid(),
                       "version": __version__, "outdir": self.harness.outdir,
                       "entry": self.harness.entry,
                       "package_id": self.harness.package_id,
                       "started": self._t0}, f, indent=2)
        print(f"severinium serve: api on 127.0.0.1:{api_port}, "
              f"webdriver on {port}, session file {self.session_file}")
        print(f"stop with: python3 -m severinium ctl stop")
        signal.signal(signal.SIGTERM, self._on_term)
        return self

    def _on_term(self, signum, frame):
        # shutdown() must not run on the serve_forever thread (deadlock)
        threading.Thread(target=self.httpd.shutdown, daemon=True).start()

    def serve_forever(self):
        try:
            self.httpd.serve_forever()
        finally:
            self.close()

    def close(self):
        if self.httpd is not None:
            self.httpd.server_close()
            self.httpd = None
        try:
            os.remove(self.session_file)
        except OSError:
            pass
        if self.harness is not None:
            self.harness.close()
            self.harness = None


def serve(plan=None, session_file=None, goto_entry=True, **kw):
    """Build a Harness from a plan file (or kwargs) and serve it."""
    plan_dir = os.getcwd()
    if isinstance(plan, (str, bytes, os.PathLike)):
        plan = os.path.abspath(plan)
        plan_dir = os.path.dirname(plan)
        with open(plan) as f:
            plan = json.load(f)
    plan = dict(plan or {})
    for cmd in plan.get("setup", []):
        print(f"$ {cmd}")
        subprocess.run(cmd, shell=True, cwd=plan_dir, check=True)
    h = build_harness(plan, plan_dir, **kw)
    srv = AgentServer(h, session_file=session_file)
    srv.start(goto_entry=goto_entry)
    return srv


# -- one-shot client ---------------------------------------------------------

class Ctl:
    def __init__(self, session_file=None):
        path = session_path(session_file)
        if not os.path.exists(path):
            raise RuntimeError(
                f"no session file at {path} — start a server first: "
                f"python3 -m severinium serve PLAN.json")
        with open(path) as f:
            self.info = json.load(f)
        self.url = f"http://127.0.0.1:{self.info['port']}/"

    def call(self, op_name, **args):
        body = json.dumps({"op": op_name, "args": args}).encode()
        req = urllib.request.Request(self.url, data=body, method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            raise RuntimeError(f"ctl {op_name}: server at {self.url} unreachable "
                               f"({e.__class__.__name__}) — is `serve` still running?") from None


def _parse_value(v):
    try:
        return json.loads(v)
    except (ValueError, TypeError):
        return v


_KWARG_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def ctl_main(op_name, positional, kwargs, session_file=None):
    """CLI entry: `ctl OP ARG1 ARG2 key=value ...` -> printed result."""
    c = Ctl(session_file)
    if op_name not in OPS:
        print(f"unknown op {op_name!r}; have: {', '.join(sorted(OPS))}",
              file=sys.stderr)
        return 2
    positional_names, fn = OPS[op_name]
    args = dict(kwargs)
    star = next((i for i, n in enumerate(positional_names)
                 if str(n).startswith("*")), None)
    if star is None:
        for name, value in zip(positional_names, positional):
            args.setdefault(name, _parse_value(value))
    else:
        for name, value in zip(positional_names[:star], positional[:star]):
            args.setdefault(name, _parse_value(value))
        rest = positional[star:]
        if rest:
            args[str(positional_names[star]).lstrip("*")] = [
                _parse_value(v) for v in rest]
    res = c.call(op_name, **args)
    if not res.get("ok"):
        err = res.get("error")
        if err is None and isinstance(res.get("results"), list):
            bad = [r for r in res["results"] if not r.get("ok")]
            err = "; ".join(f"{r.get('op')}: {r.get('error')}" for r in bad) \
                or "batch had failures"
        print(f"error: {err}", file=sys.stderr)
        if isinstance(res.get("results"), list):
            # batch: the per-op results are the useful part even on failure
            print(json.dumps({k: v for k, v in res.items() if k != "ok"},
                             indent=2))
        return 1
    out = {k: v for k, v in res.items() if k != "ok"}
    if set(out) == {"text"} or set(out) == {"text", "path"}:
        if "path" in out:
            print(out["path"])
        print(out["text"])
    else:
        print(json.dumps(out, indent=2))
    return 0
