"""severinium command line.

    python3 -m severinium run PLAN.json [--out DIR] [--port N] ...
    python3 -m severinium fetch [--install-deps]     # get the Severin runtime
    python3 -m severinium which                      # binary that will be used
"""
import argparse, json, os, sys

from . import __version__
from .runner import run_plan
from . import fetch as fetch_mod
from . import session as session_mod


def _plan_names_binary(plan):
    """A plan may name its own binary ("severin": ...); the harness checks that one."""
    if not plan:
        return False
    try:
        with open(plan) as f:
            return bool(json.load(f).get("severin"))
    except (OSError, ValueError, AttributeError):
        return False


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="severinium",
        description="Visual test runs for Severin apps (headless + WebDriver).")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="run a JSON plan of visual checks")
    run.add_argument("plan", help="path to a plan JSON file")
    run.add_argument("--out", help="override the plan's outdir")
    run.add_argument("--port", type=int, help="fixed WebDriver port (default: auto)")
    run.add_argument("--severin", help="severin binary (default: $SEVERIN, PATH, then the fetched copy)")
    run.add_argument("--entry", help="override the plan's entry")
    run.add_argument("--package-id", help="override the plan's package_id")
    run.add_argument("--package-root", help="override the plan's package_root")
    run.add_argument("--viewport", metavar="WxH", help="override the plan's viewport")
    serve = sub.add_parser("serve", help="keep a session alive for step-by-step agent use")
    serve.add_argument("plan", nargs="?", help="path to a plan JSON file (optional)")
    serve.add_argument("--session", help="session file (default: ./severinium-session.json)")
    serve.add_argument("--no-goto", action="store_true", help="don't auto-navigate to the entry")
    serve.add_argument("--out", help="override the plan's outdir")
    serve.add_argument("--port", type=int, help="fixed WebDriver port (default: auto)")
    serve.add_argument("--severin", help="severin binary (default: $SEVERIN, PATH, then the fetched copy)")
    serve.add_argument("--entry", help="override the plan's entry")
    serve.add_argument("--package-id", help="override the plan's package_id")
    serve.add_argument("--package-root", help="override the plan's package_root")
    serve.add_argument("--viewport", metavar="WxH", help="override the plan's viewport")
    ctl = sub.add_parser("ctl", help="send one command to a running `serve`")
    ctl.add_argument("op", help="op name (js, shot, labels, diff, click_nth, ...)")
    ctl.add_argument("args", nargs="*", help="positional args and/or key=value options")
    ctl.add_argument("--session", help="session file (default: ./severinium-session.json)")
    fetch = sub.add_parser("fetch", help="download the Severin runtime and check its libraries")
    fetch.add_argument("--url", default=os.environ.get("SEVERINIUM_SEVERIN_URL", fetch_mod.DEFAULT_URL),
                       help="runtime ZIP (default: $SEVERINIUM_SEVERIN_URL or the latest release)")
    fetch.add_argument("--dest", help="install directory (default: $SEVERINIUM_HOME, "
                                      "$XDG_CACHE_HOME/severinium or ~/.cache/severinium)")
    fetch.add_argument("--force", action="store_true", help="download again even if present")
    fetch.add_argument("--sha256", help="expected sha256 of the ZIP")
    fetch.add_argument("--install-deps", action="store_true",
                       help="apt-get install missing shared libraries (root or sudo)")
    sub.add_parser("which", help="print the severin binary severinium will run")
    a = p.parse_args(argv)
    if a.cmd in ("run", "serve"):
        binary = fetch_mod.resolve(a.severin or fetch_mod.BINARY)
        if binary is None and not (a.severin is None and _plan_names_binary(a.plan)):
            print(f"error: {fetch_mod.not_found_message(a.severin or fetch_mod.BINARY)}",
                  file=sys.stderr)
            return 1
    if a.cmd == "fetch":
        return fetch_mod.main(a.url, a.dest, force=a.force, sha256=a.sha256,
                              install_deps=a.install_deps)
    if a.cmd == "which":
        binary = fetch_mod.resolve()
        if binary is None:
            print(fetch_mod.not_found_message(), file=sys.stderr)
            return 1
        print(binary)
        return 0
    if a.cmd == "run":
        viewport = None
        if a.viewport:
            w, h = a.viewport.lower().split("x")
            viewport = [int(w), int(h)]
        report = run_plan(a.plan, outdir=a.out, port=a.port, severin=a.severin,
                          entry=a.entry, package_id=a.package_id,
                          package_root=a.package_root, viewport=viewport)
        return 0 if report["failed"] == 0 else 1
    if a.cmd == "serve":
        viewport = None
        if a.viewport:
            w, h = a.viewport.lower().split("x")
            viewport = [int(w), int(h)]
        srv = session_mod.serve(
            a.plan, session_file=a.session, goto_entry=not a.no_goto,
            outdir=a.out, port=a.port, severin=a.severin, entry=a.entry,
            package_id=a.package_id, package_root=a.package_root,
            viewport=viewport)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            srv.close()
        return 0
    if a.cmd == "ctl":
        kwargs = {}
        positional = []
        import re
        for raw in a.args:
            if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", raw):
                k, v = raw.split("=", 1)
                kwargs[k] = session_mod._parse_value(v)
            else:
                positional.append(raw)
        try:
            return session_mod.ctl_main(a.op, positional, kwargs,
                                        session_file=a.session)
        except RuntimeError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1


if __name__ == "__main__":
    sys.exit(main())
