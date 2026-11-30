"""Declarative JSON plans for visual test runs. See README.md for the schema."""
import json, os, subprocess

from .harness import Harness
from . import pngstat

ACTIONS = ("goto", "wait", "check", "js", "click", "fill", "sleep", "shot",
           "labels", "click_nth", "fill_nth", "hide", "show", "css",
           "annotate", "reset", "diff", "comment",
           "hover", "move", "press", "drag", "keys")


def run_plan(plan, plan_dir=None, outdir=None, port=None, severin=None,
             entry=None, package_id=None, package_root=None, viewport=None,
             verbose=True):
    """Run a plan (dict, or path to a JSON file). Returns the report dict."""
    if isinstance(plan, (str, bytes, os.PathLike)):
        path = os.path.abspath(plan)
        plan_dir = os.path.dirname(path)
        with open(path) as f:
            plan = json.load(f)
    plan_dir = os.path.abspath(plan_dir or os.getcwd())

    def r(p):
        return p if os.path.isabs(p) else os.path.join(plan_dir, p)

    for cmd in plan.get("setup", []):
        print(f"$ {cmd}")
        subprocess.run(cmd, shell=True, cwd=plan_dir, check=True)

    h = build_harness(plan, plan_dir, outdir=outdir, port=port,
                      severin=severin, entry=entry, package_id=package_id,
                      package_root=package_root, viewport=viewport,
                      verbose=verbose)
    with h:
        for i, step in enumerate(plan.get("steps", [])):
            try:
                _run_step(h, i, step)
            except Exception as e:
                h.record({"step": "error", "ok": False,
                          "detail": f"step {i} {type(e).__name__}: {e}"})
    report_path = os.path.join(h.outdir, "report.json")
    report = h.report(report_path)
    if verbose:
        print(f"\n{report['passed']} passed, {report['failed']} failed"
              f" -> {report_path}")
    return report


def build_harness(plan, plan_dir=None, outdir=None, port=None, severin=None,
                  entry=None, package_id=None, package_root=None,
                  viewport=None, verbose=True):
    """Plan dict (+ overrides) -> unstarted Harness. Shared by run/serve."""
    plan_dir = os.path.abspath(plan_dir or os.getcwd())

    def r(p):
        return p if os.path.isabs(p) else os.path.join(plan_dir, p)

    vp = viewport or plan.get("viewport", [1280, 800])
    pkg_root = package_root or plan.get("package_root")
    return Harness(
        entry=entry or plan.get("entry"),
        package_id=package_id or plan.get("package_id"),
        package_root=r(pkg_root) if pkg_root else None,
        width=vp[0], height=vp[1],
        port=port,
        severin=severin or plan.get("severin", "severin"),
        outdir=r(outdir) if outdir else r(plan.get("outdir", "shots")),
        base_dir=plan_dir,
        verbose=verbose,
    )


def _run_step(h, i, step):
    if not isinstance(step, dict):
        raise ValueError(f"step {i} must be an object, got {step!r}")
    kind = next((k for k in step if k in ACTIONS), None)
    if kind is None:
        raise ValueError(f"step {i} has no action key "
                         f"({', '.join(ACTIONS)}): {step!r}")
    arg = step[kind]
    if kind == "comment":
        h.record({"step": "comment", "ok": True, "detail": str(arg)})
        return
    if kind == "goto":
        h.goto(arg)
    elif kind == "wait":
        h.wait_for(arg, timeout=step.get("timeout", 20.0))
        h.record({"step": "wait", "ok": True, "detail": arg.strip()[:80]})
    elif kind == "check":
        h.check(arg, step["js"], timeout=step.get("timeout"))
    elif kind == "js":
        try:
            value = h.js(arg)
            h.record({"step": "js", "ok": True, "detail": f"value={value!r}"})
        except Exception as e:
            h.record({"step": "js", "ok": False,
                      "detail": f"{type(e).__name__}: {e}"})
    elif kind == "click":
        h.click(arg)
    elif kind in ("hover", "move", "press", "drag", "keys"):
        try:
            if kind == "hover":
                h.hover(arg)
            elif kind == "move":
                h.move(arg[0], arg[1])
            elif kind == "press":
                h.press(arg) if isinstance(arg, str) else h.press(x=arg[0], y=arg[1])
            elif kind == "drag":
                h.drag(arg[0], arg[1])
            else:
                h.keys(arg)
            h.record({"step": kind, "ok": True, "detail": json.dumps(arg)})
        except Exception as e:
            h.record({"step": kind, "ok": False, "detail": f"{type(e).__name__}: {e}"})
    elif kind == "fill":
        h.fill(arg["selector"], arg["value"], event=arg.get("event", "input"))
    elif kind == "sleep":
        h.sleep(float(arg))
    elif kind == "shot":
        h.shot(arg, min_colors=step.get("min_colors"),
               max_top_ratio=step.get("max_top_ratio"))
    elif kind == "labels":
        h.labels(arg if isinstance(arg, str) else None,
                 color=step.get("color", "#ff00ff"))
        h.record({"step": "labels", "ok": True, "detail": str(arg or "interactive")})
    elif kind == "click_nth":
        h.click_nth(arg)
        h.record({"step": "click_nth", "ok": True, "detail": str(arg)})
    elif kind == "fill_nth":
        h.fill_nth(arg["i"], arg["value"], event=arg.get("event", "input"))
        h.record({"step": "fill_nth", "ok": True, "detail": str(arg)})
    elif kind == "hide":
        h.hide(arg)
        h.record({"step": "hide", "ok": True, "detail": arg})
    elif kind == "show":
        h.show(arg if isinstance(arg, str) else None)
        h.record({"step": "show", "ok": True})
    elif kind == "css":
        h.css(arg)
        h.record({"step": "css", "ok": True, "detail": arg.strip()[:60]})
    elif kind == "annotate":
        if isinstance(arg, str):
            h.annotate(arg)
        else:
            h.annotate(arg.get("text", ""), x=arg.get("x", 12), y=arg.get("y", 12),
                       size=arg.get("size", 28))
        h.record({"step": "annotate", "ok": True})
    elif kind == "reset":
        h.reset()
        h.record({"step": "reset", "ok": True})
    elif kind == "diff":
        a, b = arg if isinstance(arg, (list, tuple)) else (arg, step.get("b"))
        _diff_step(h, a, b, step)


def _shot_path(h, name):
    """A shot name (or path) -> PNG path under the harness outdir."""
    if os.path.exists(name):
        return name
    return os.path.join(h.outdir, os.path.basename(name).removesuffix(".png") + ".png")


def _diff_step(h, a, b, step):
    pa, pb = _shot_path(h, a), _shot_path(h, b)
    try:
        d = pngstat.diff(pa, pb, tol=step.get("tol", 0))
    except Exception as e:
        h.record({"step": "diff", "ok": False,
                  "detail": f"{type(e).__name__}: {e}"})
        return
    ok, why = True, []
    if "min_changed" in step and d["changed"] < step["min_changed"]:
        ok = False
        why.append(f"changed {d['changed']} < min {step['min_changed']}")
    if "max_changed" in step and d["changed"] > step["max_changed"]:
        ok = False
        why.append(f"changed {d['changed']} > max {step['max_changed']}")
    if "max_changed_ratio" in step and d["ratio"] > step["max_changed_ratio"]:
        ok = False
        why.append(f"ratio {d['ratio']} > max {step['max_changed_ratio']}")
    if "min_changed_ratio" in step and d["ratio"] < step["min_changed_ratio"]:
        ok = False
        why.append(f"ratio {d['ratio']} < min {step['min_changed_ratio']}")
    detail = (f"{d['changed']} px ({d['ratio']:.1%}) in bbox {d['bbox']}"
              + ("; " + "; ".join(why) if why else ""))
    h.record({"step": "diff", "ok": ok, "detail": detail,
              "a": pa, "b": pb, "pairs": d["pairs"]})
