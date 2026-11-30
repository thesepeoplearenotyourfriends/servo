"""bootstrap: download/verify/unpack/cache/launch, all offline (file:// ZIPs).
Run: python3 severinium/tests/test_bootstrap.py
"""
import hashlib, json, os, pathlib, shutil, subprocess, sys, tempfile, zipfile

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(here)))

from severinium import bootstrap

# A stand-in harness: `python3 -m severinium ARGS` prints where it ran from and ARGS.
MAIN = "import json, os, sys\nprint(json.dumps([os.path.abspath(__file__), sys.argv[1:]]))\n"


def make_zip(path, entries):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in entries:
            z.writestr(name, data)
    return pathlib.Path(path).as_uri(), hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def quiet(*_args):
    pass


def raises(call, text):
    try:
        call()
    except bootstrap.BootstrapError as error:
        assert text in str(error), error
        return
    raise AssertionError(f"expected BootstrapError containing {text!r}")


def main():
    tmp = tempfile.mkdtemp(prefix="severinium-bootstrap-")
    names = ("SEVERINIUM_HOME", "SEVERINIUM_URL", "SEVERINIUM_SHA256", "SEVERINIUM_REFRESH")
    saved = {k: os.environ.get(k) for k in names}
    try:
        for k in names:
            os.environ.pop(k, None)
        home = os.path.join(tmp, "home")
        os.environ["SEVERINIUM_HOME"] = home
        assert bootstrap.home() == home

        good = os.path.join(tmp, "good.zip")
        url, digest = make_zip(good, [("severinium/__init__.py", ""), ("severinium/__main__.py", MAIN)])

        # First use downloads, unpacks under harness/<sha256>/ and records URL + sha256.
        path = bootstrap.ensure(url, "", log=quiet)
        assert path == os.path.join(home, "harness", digest), path
        assert os.path.isfile(os.path.join(path, "severinium", "__main__.py"))
        info = json.load(open(os.path.join(home, "harness.json")))
        assert info["url"] == url and info["sha256"] == digest and info["path"] == path, info

        # Again: no download (the source can be gone).
        os.rename(good, good + ".away")
        assert bootstrap.ensure(url, "", log=quiet) == path
        assert bootstrap.ensure(url, digest.upper(), log=quiet) == path  # pin matches
        # A pinned harness already in the cache serves another URL offline too.
        assert bootstrap.ensure("file:///nowhere/severinium.zip", digest, log=quiet) == path
        os.rename(good + ".away", good)

        # A pin that the URL no longer serves, on a machine whose cache lacks
        # it: refuse, and leave nothing behind.
        other = os.path.join(tmp, "other.zip")
        url2, digest2 = make_zip(other, [("severinium/__init__.py", "#2"), ("severinium/__main__.py", MAIN)])
        os.environ["SEVERINIUM_HOME"] = fresh = os.path.join(tmp, "fresh")
        raises(lambda: bootstrap.ensure(url2, digest, log=quiet), "update the pin")
        assert os.listdir(os.path.join(fresh, "harness")) == [] and not os.path.exists(
            os.path.join(fresh, "harness.json"))
        os.environ["SEVERINIUM_HOME"] = home
        # Unpinned, the new URL is taken and the old one remembered.
        path2 = bootstrap.ensure(url2, "", log=quiet)
        assert path2 == os.path.join(home, "harness", digest2)
        info = json.load(open(os.path.join(home, "harness.json")))
        assert info["replaced_sha256"] == digest, info
        # refresh downloads again even when the marker matches.
        log = []
        bootstrap.ensure(url2, "", refresh=True, log=log.append)
        assert any("downloading" in line for line in log), log

        # Zips that would escape the harness directory, or hold no harness, are refused.
        for name, entries, text in (
                ("slip.zip", [("severinium/__main__.py", MAIN), ("severinium/../../x", "")], "unexpected entry"),
                ("abs.zip", [("severinium/__main__.py", MAIN), ("/etc/x", "")], "unexpected entry"),
                ("outside.zip", [("severinium/__main__.py", MAIN), ("other/x.py", "")], "unexpected entry"),
                ("empty.zip", [("severinium/README.md", "")], "no severinium package")):
            bad_url, _ = make_zip(os.path.join(tmp, name), entries)
            raises(lambda: bootstrap.ensure(bad_url, "", refresh=True, log=quiet), text)
        assert not [d for d in os.listdir(os.path.join(home, "harness"))
                    if d not in (digest, digest2)], "a refused zip left something behind"

        # The CLI runs `python3 -m severinium ARGS` from the cache, even from a
        # directory holding a non-package `severinium/` (a consumer's plans);
        # no ARGS means `fetch`.
        consumer = os.path.join(tmp, "consumer")
        os.makedirs(os.path.join(consumer, "severinium", "app-specific"))
        script = os.path.join(os.path.dirname(here), "bootstrap.py")
        env = dict(os.environ, SEVERINIUM_URL=url, SEVERINIUM_SHA256=digest)
        for args, expected in (([], ["fetch"]), (["run", "plan.json", "--out", "x"], ["run", "plan.json", "--out", "x"])):
            result = subprocess.run([sys.executable, "-I", script, *args], cwd=consumer, env=env,
                                    capture_output=True, text=True, timeout=60)
            assert result.returncode == 0, result.stderr
            ran, argv = json.loads(result.stdout)
            assert ran == os.path.join(path, "severinium", "__main__.py"), ran
            assert argv == expected, argv
        # A failed bootstrap exits 1 without running anything.
        env["SEVERINIUM_SHA256"] = "0" * 64
        env["SEVERINIUM_URL"] = url2
        result = subprocess.run([sys.executable, "-I", script, "which"], cwd=consumer, env=env,
                                capture_output=True, text=True, timeout=60)
        assert result.returncode == 1 and "sha256 mismatch" in result.stderr, result
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(tmp, ignore_errors=True)
    print("test_bootstrap: all ok")


if __name__ == "__main__":
    main()
