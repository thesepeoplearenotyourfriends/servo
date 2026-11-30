#!/usr/bin/env python3
"""Get severinium from its release, then run it.

    python3 bootstrap.py                 # get the harness, then `severinium fetch`
    python3 bootstrap.py ARGS...         # get it if needed, then `python3 -m severinium ARGS...`

This file is the one piece of severinium a consuming repository keeps: copy
it in, and set URL (and, if you want a fixed harness, SHA256) below. The
harness itself is never copied; it comes from one URL, `severinium.zip` on
the Severin release, and its own `fetch` pulls the runtime from that same
release.

The zip is unpacked into <cache>/harness/<sha256>/, where <cache> is the
directory `fetch` uses for the runtime: $SEVERINIUM_HOME, else
$XDG_CACHE_HOME/severinium, else ~/.cache/severinium. <cache>/harness.json
records the URL and sha256. Nothing is downloaded again until the URL or the
pin changes, or SEVERINIUM_REFRESH=1 is set. A pinned harness already in the
cache needs no network at all.

$SEVERINIUM_URL and $SEVERINIUM_SHA256 override URL and SHA256 ("" unpins).
Exit codes are severinium's; 1 if the harness itself could not be had.

The release URL is rolling: publishing a new harness replaces the asset, so
a pinned sha256 then stops matching on a machine whose cache lacks it, and
the bootstrap says so instead of running something else. Update the pin to
take the new harness.

Standard library only, like the rest of severinium.
"""
import hashlib, json, os, shutil, sys, tempfile, time, urllib.request, zipfile

URL = ("https://github.com/thesepeoplearenotyourfriends/servo/releases/download/"
       "latest-severin-debian12-linux-release/severinium.zip")
SHA256 = ""  # optional pin: sha256 of severinium.zip; empty takes whatever URL serves

PACKAGE = "severinium"
MARKER = "harness.json"


class BootstrapError(RuntimeError):
    pass


def home():
    """The cache `severinium fetch` uses (same rules as severinium.fetch.home)."""
    if os.environ.get("SEVERINIUM_HOME"):
        return os.path.abspath(os.environ["SEVERINIUM_HOME"])
    cache = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(cache, "severinium")


def _complete(root):
    return bool(root) and os.path.isfile(os.path.join(root, PACKAGE, "__main__.py"))


def _read_marker(cache):
    try:
        with open(os.path.join(cache, MARKER)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write_marker(cache, info):
    temporary = os.path.join(cache, MARKER + ".tmp")
    with open(temporary, "w") as f:
        json.dump(info, f, indent=1)
    os.replace(temporary, os.path.join(cache, MARKER))


def _download(url, path):
    request = urllib.request.Request(url, headers={"User-Agent": "severinium-bootstrap"})
    digest = hashlib.sha256()
    size = 0
    with urllib.request.urlopen(request, timeout=60) as response, open(path, "wb") as out:
        total = int(response.headers.get("Content-Length") or 0)
        while True:
            block = response.read(1 << 16)
            if not block:
                break
            out.write(block)
            digest.update(block)
            size += len(block)
    if total and size != total:
        raise BootstrapError(f"download ended early ({size} of {total} bytes)")
    return digest.hexdigest(), size


def _unpack(archive_path, target):
    """Extract the harness: every entry must sit under severinium/, no escapes."""
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        for name in names:
            parts = name.split("/")
            if name.startswith("/") or "\\" in name or ".." in parts or parts[0] != PACKAGE:
                raise BootstrapError(f"unexpected entry in the harness zip: {name!r}")
        if PACKAGE + "/__main__.py" not in names:
            raise BootstrapError("the zip holds no severinium package")
        archive.extractall(target)


def ensure(url=None, sha256=None, refresh=None, log=None):
    """Directory to put on PYTHONPATH so `import severinium` finds the harness."""
    url = URL if url is None else url
    pin = (SHA256 if sha256 is None else sha256).strip().lower()
    refresh = bool(os.environ.get("SEVERINIUM_REFRESH")) if refresh is None else refresh
    log = log or (lambda message: print("severinium bootstrap: " + message, file=sys.stderr))
    cache = home()
    store = os.path.join(cache, "harness")
    info = _read_marker(cache) or {}
    if not refresh:
        if info.get("url") == url and (not pin or info.get("sha256") == pin) \
                and _complete(info.get("path")):
            return info["path"]
        if pin and _complete(os.path.join(store, pin)):  # pinned content already here
            path = os.path.join(store, pin)
            _write_marker(cache, dict(info, url=url, sha256=pin, path=path))
            return path
    os.makedirs(store, exist_ok=True)
    log(f"downloading {url}")
    with tempfile.TemporaryDirectory(dir=store) as work:
        archive_path = os.path.join(work, "severinium.zip")
        digest, size = _download(url, archive_path)
        if pin and digest != pin:
            raise BootstrapError(
                f"sha256 mismatch: pinned {pin}, {url} serves {digest}. The release asset was "
                f"replaced; update the pin (or unpin) to take the new harness")
        if not zipfile.is_zipfile(archive_path):
            raise BootstrapError("the download is not a ZIP archive")
        path = os.path.join(store, digest)
        if not _complete(path):
            unpacked = os.path.join(work, "unpacked")
            _unpack(archive_path, unpacked)
            if os.path.exists(path):
                shutil.rmtree(path)
            os.replace(unpacked, path)  # same filesystem: complete or absent
    previous = info.get("sha256")
    info = {"url": url, "sha256": digest, "size": size, "path": path,
            "fetched": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if previous and previous != digest:
        info["replaced_sha256"] = previous
    _write_marker(cache, info)
    log(f"harness sha256 {digest} -> {path}")
    return path


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv) or ["fetch"]
    try:
        path = ensure(os.environ.get("SEVERINIUM_URL") or None,
                      os.environ.get("SEVERINIUM_SHA256"))
    except (BootstrapError, OSError, zipfile.BadZipFile) as error:
        print(f"severinium bootstrap failed: {error}", file=sys.stderr)
        return 1
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(p for p in (path, env.get("PYTHONPATH")) if p)
    argv = [sys.executable, "-m", PACKAGE, *args]
    if os.name == "posix":  # become severinium: `serve` records its own pid, signals go straight to it
        sys.stdout.flush()
        sys.stderr.flush()
        os.execve(sys.executable, argv, env)
    import subprocess
    return subprocess.run(argv, env=env).returncode


if __name__ == "__main__":
    sys.exit(main())
