"""fetch: download/extract/marker/resolve, all offline (a file:// ZIP).
Run: python3 severinium/tests/test_fetch.py
"""
import contextlib, io, json, os, pathlib, sys, tempfile, zipfile

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(here)))

from severinium import fetch
from severinium.__main__ import main as cli

FAKE = "#!/bin/sh\necho 'severin [OPTIONS] URL'\n"


def make_zip(path, entries):
    with zipfile.ZipFile(path, "w") as z:
        for name, data, mode in entries:
            info = zipfile.ZipInfo(name)
            info.external_attr = mode << 16
            z.writestr(info, data)
    return pathlib.Path(path).as_uri()


def quiet(*_args):
    pass


def main():
    tmp = tempfile.mkdtemp(prefix="severinium-fetch-")
    saved = {k: os.environ.get(k) for k in ("PATH", "SEVERIN", "SEVERIN_EXECUTABLE", "SEVERINIUM_HOME")}
    try:
        os.environ["PATH"] = "/usr/bin:/bin"  # no severin here
        os.environ.pop("SEVERIN", None)
        os.environ.pop("SEVERIN_EXECUTABLE", None)
        home = os.path.join(tmp, "home")
        os.environ["SEVERINIUM_HOME"] = home
        assert fetch.home() == home
        assert fetch.resolve() is None, "nothing installed yet"

        # The binary is stored without an exec bit: fetch must add it.
        url = make_zip(os.path.join(tmp, "rt.zip"), [
            ("servo/", b"", 0o755),
            ("servo/severin", FAKE, 0o644),
            ("servo/resources/prefs.json", "{}", 0o644)])
        result = fetch.fetch(url, log=quiet)
        binary = os.path.join(home, "runtime", "servo", "severin")
        assert result["status"] == "fetched" and result["binary"] == binary, result
        assert os.access(binary, os.X_OK), "exec bit set"
        assert os.path.isfile(os.path.join(home, "runtime", "servo", "resources", "prefs.json"))
        marker = json.load(open(os.path.join(home, "runtime.json")))
        assert marker["url"] == url and marker["binary"] == binary and len(marker["sha256"]) == 64
        assert result["missing"] == [] and result["runs"] is True, result
        assert not [n for n in os.listdir(home) if n.startswith("tmp")], "work dir cleaned up"

        # Resolution order: $SEVERIN, then PATH, then the fetched copy.
        assert fetch.resolve() == binary
        bindir = os.path.join(tmp, "bin")
        os.makedirs(bindir)
        on_path = os.path.join(bindir, "severin")
        open(on_path, "w").write(FAKE)
        os.chmod(on_path, 0o755)
        os.environ["PATH"] = bindir + ":/usr/bin:/bin"
        assert fetch.resolve() == on_path, "PATH beats the fetched copy"
        os.environ["SEVERIN"] = binary
        assert fetch.resolve() == binary, "$SEVERIN beats PATH"
        os.environ["SEVERIN_EXECUTABLE"] = on_path
        assert fetch.resolve() == binary, "$SEVERIN beats $SEVERIN_EXECUTABLE"
        os.environ.pop("SEVERIN")
        os.environ["PATH"] = "/usr/bin:/bin"
        assert fetch.resolve() == on_path, "the bridge's $SEVERIN_EXECUTABLE is honoured"
        os.environ["PATH"] = bindir + ":/usr/bin:/bin"
        os.environ["SEVERIN_EXECUTABLE"] = os.path.join(tmp, "nope")
        assert fetch.resolve() is None, "a wrong choice is not silently replaced"
        assert "$SEVERIN_EXECUTABLE" in fetch.not_found_message()
        os.environ.pop("SEVERIN_EXECUTABLE")
        assert fetch.resolve(on_path) == on_path and fetch.resolve("/no/such") is None
        os.environ["PATH"] = "/usr/bin:/bin"

        # Idempotent: the same URL is not downloaded again (the source is gone).
        os.remove(os.path.join(tmp, "rt.zip"))
        assert fetch.fetch(url, log=quiet)["status"] == "present"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert cli(["which"]) == 0
            assert cli(["fetch", "--url", url]) == 0
        assert binary in out.getvalue() and "(present)" in out.getvalue(), out.getvalue()

        # A forced refetch of a broken source fails and keeps the working install.
        try:
            fetch.fetch(url, force=True, log=quiet)
            raise AssertionError("missing source should fail")
        except OSError:
            pass
        assert os.access(binary, os.X_OK)

        # sha256 is checked before anything is unpacked.
        url2 = make_zip(os.path.join(tmp, "rt2.zip"), [("servo/severin", FAKE + "#2\n", 0o755)])
        try:
            fetch.fetch(url2, sha256="0" * 64, log=quiet)
            raise AssertionError("bad sha256 should fail")
        except fetch.FetchError as e:
            assert "sha256" in str(e)
        assert marker["sha256"] == json.load(open(os.path.join(home, "runtime.json")))["sha256"]
        assert fetch.fetch(url2, log=quiet)["status"] == "fetched"  # a new URL replaces
        assert json.load(open(os.path.join(home, "runtime.json")))["replaced_sha256"] == marker["sha256"]

        # Zip-slip: refused before anything is written.
        evil = make_zip(os.path.join(tmp, "evil.zip"), [
            ("servo/severin", FAKE, 0o755), ("../escaped", "x", 0o644)])
        try:
            fetch.fetch(evil, dest=os.path.join(tmp, "evil-home"), log=quiet)
            raise AssertionError("zip-slip should fail")
        except fetch.FetchError as e:
            assert "outside" in str(e)
        assert not os.path.exists(os.path.join(tmp, "escaped"))
        assert not os.path.exists(os.path.join(tmp, "evil-home", "runtime"))
        absolute = make_zip(os.path.join(tmp, "abs.zip"), [("/etc/severinium-x", "x", 0o644)])
        try:
            fetch.fetch(absolute, dest=os.path.join(tmp, "abs-home"), log=quiet)
        except fetch.FetchError:
            pass  # refused, or zipfile already stripped the leading slash
        assert not os.path.exists("/etc/severinium-x")

        # Not a ZIP / no binary in it.
        junk = os.path.join(tmp, "junk.zip")
        open(junk, "w").write("<html>rate limited</html>")
        empty = make_zip(os.path.join(tmp, "empty.zip"), [("servo/readme", "x", 0o644)])
        for bad, words in ((pathlib.Path(junk).as_uri(), "not a ZIP"), (empty, "no 'severin'")):
            try:
                fetch.fetch(bad, dest=os.path.join(tmp, "bad-home"), log=quiet)
                raise AssertionError(f"{bad} should fail")
            except fetch.FetchError as e:
                assert words in str(e), e
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            assert cli(["fetch", "--url", empty, "--dest", os.path.join(tmp, "bad-home")]) == 1
        assert "fetch failed" in err.getvalue()

        # Missing libraries: ldd parsing and the Debian package mapping.
        ldd = ("\tlinux-vdso.so.1 (0x00007ffd)\n"
               "\tlibgstplay-1.0.so.0 => not found\n"
               "\tlibgstwebrtc-1.0.so.0 => not found\n"
               "\tlibgstgl-1.0.so.0 => not found\n"
               "\tlibweird.so.3 => not found\n"
               "\tlibc.so.6 => /lib/x86_64-linux-gnu/libc.so.6 (0x00007f)\n")
        missing = fetch.missing_libraries("x", ldd_output=ldd)
        assert missing == ["libgstgl-1.0.so.0", "libgstplay-1.0.so.0",
                           "libgstwebrtc-1.0.so.0", "libweird.so.3"], missing
        packages, unknown = fetch.packages_for(missing)
        assert packages == ["libgstreamer-gl1.0-0", "libgstreamer-plugins-bad1.0-0"], packages
        assert unknown == ["libweird.so.3"]

        # The CLI exits 2 and names the packages when libraries are missing.
        real = fetch.missing_libraries
        fetch.missing_libraries = lambda binary, ldd_output=None: real(binary, ldd)
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                assert cli(["fetch", "--url", url2]) == 2
        finally:
            fetch.missing_libraries = real
        text = out.getvalue()
        assert "apt-get install -y libgstreamer-gl1.0-0 libgstreamer-plugins-bad1.0-0" in text, text
        assert "libweird.so.3" in text
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    print("test_fetch: all ok")


if __name__ == "__main__":
    main()
