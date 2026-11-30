"""Fetch the Severin runtime so severinium works on a machine without it.

    python3 -m severinium fetch                  # download, extract, check
    python3 -m severinium fetch --install-deps   # also apt-get missing libraries
    python3 -m severinium which                  # print the binary severinium will use

The runtime is the release ZIP of the Severin build of Servo. It lands in
$SEVERINIUM_HOME, else $XDG_CACHE_HOME/severinium, else ~/.cache/severinium,
next to a small runtime.json recording where it came from and its sha256.
Fetching again is a no-op unless --force (or a different --url) is given.

After a fetch the binary is found automatically: when a harness is not given
an explicit binary, severinium uses $SEVERIN or $SEVERIN_EXECUTABLE (the
variable the Severin Python bridge reads) if set, else `severin` on PATH,
else the fetched copy (see `resolve`).

The build is linked against GStreamer libraries that slim images often lack.
`fetch` lists every library the dynamic loader cannot find, with the Debian
package that provides it, and installs those packages only when asked to
(--install-deps): it never changes the system on its own.

Standard library only, like the rest of severinium.
"""
import hashlib, json, os, shutil, stat, subprocess, sys, tempfile, time, urllib.request, zipfile

DEFAULT_URL = ("https://github.com/thesepeoplearenotyourfriends/servo/releases/download/"
               "latest-severin-debian12-linux-release/"
               "severin-debian12-linux-release-runtime-stripped.zip")
BINARY = "severin"
MARKER = "runtime.json"
ENV_VARS = ("SEVERIN", "SEVERIN_EXECUTABLE")  # explicit choices, in precedence order

# Shared libraries of the Debian 12 build -> the Debian package providing them.
DEB_PACKAGES = {
    "libgstreamer-1.0.so.0": "libgstreamer1.0-0",
    "libgstbase-1.0.so.0": "libgstreamer1.0-0",
    "libgstplay-1.0.so.0": "libgstreamer-plugins-bad1.0-0",
    "libgstwebrtc-1.0.so.0": "libgstreamer-plugins-bad1.0-0",
    "libgstgl-1.0.so.0": "libgstreamer-gl1.0-0",
    "libgstapp-1.0.so.0": "libgstreamer-plugins-base1.0-0",
    "libgstaudio-1.0.so.0": "libgstreamer-plugins-base1.0-0",
    "libgstvideo-1.0.so.0": "libgstreamer-plugins-base1.0-0",
    "libgstpbutils-1.0.so.0": "libgstreamer-plugins-base1.0-0",
    "libgsttag-1.0.so.0": "libgstreamer-plugins-base1.0-0",
    "libgstsdp-1.0.so.0": "libgstreamer-plugins-base1.0-0",
    "libgstrtp-1.0.so.0": "libgstreamer-plugins-base1.0-0",
}


class FetchError(RuntimeError):
    pass


def home():
    """Where fetched runtimes live."""
    if os.environ.get("SEVERINIUM_HOME"):
        return os.path.abspath(os.environ["SEVERINIUM_HOME"])
    cache = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(cache, "severinium")


def _marker(dest):
    try:
        with open(os.path.join(dest, MARKER)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _executable(path):
    return bool(path) and os.path.isfile(path) and os.access(path, os.X_OK)


def _explicit():
    """(variable, value) of the first binary chosen through the environment."""
    for var in ENV_VARS:
        if os.environ.get(var):
            return var, os.environ[var]
    return None, None


def installed(dest=None):
    """The fetched binary, if one is present and executable, else None."""
    info = _marker(dest or home())
    binary = (info or {}).get("binary")
    return binary if _executable(binary) else None


def resolve(name=BINARY):
    """The binary a harness should run, or None. An explicit name or path is
    used as given (looked up on PATH if bare); the default name means
    $SEVERIN / $SEVERIN_EXECUTABLE if set, else `severin` on PATH, else the
    fetched copy."""
    if name and name != BINARY:
        found = shutil.which(name)
        return found if found else (name if _executable(name) else None)
    _var, explicit = _explicit()
    if explicit:  # a deliberate choice: never silently replaced by another binary
        return resolve(explicit) if explicit != BINARY else shutil.which(BINARY)
    for candidate in (shutil.which(BINARY), installed()):
        if _executable(candidate):
            return candidate
    return None


def not_found_message(name=BINARY):
    """Why resolve(name) found nothing, and what to do about it."""
    if name and name != BINARY:
        return f"severin binary not found: {name!r}"
    var, value = _explicit()
    if var:
        return f"${var} is set to {value!r}, which is not an executable; fix or unset it"
    return ("severin binary not found ($SEVERIN unset, not on PATH, nothing fetched); "
            "run `python3 -m severinium fetch`")


def _safe_extract(archive, target):
    """Extract refusing absolute paths and `..` (zip-slip), keeping modes."""
    root = os.path.realpath(target)
    for info in archive.infolist():
        name = info.filename
        path = os.path.realpath(os.path.join(root, name))
        if os.path.isabs(name) or not (path == root or path.startswith(root + os.sep)):
            raise FetchError(f"refusing archive entry outside the target: {name!r}")
    for info in archive.infolist():
        path = archive.extract(info, root)
        mode = (info.external_attr >> 16) & 0o777
        if mode and not info.is_dir():
            os.chmod(path, mode)


def _find_binary(tree):
    for directory, _dirs, files in os.walk(tree):
        if BINARY in files:
            return os.path.join(directory, BINARY)
    raise FetchError(f"no {BINARY!r} executable in the archive")


def _download(url, path, log):
    request = urllib.request.Request(url, headers={"User-Agent": "severinium-fetch"})
    digest = hashlib.sha256()
    size = 0
    with urllib.request.urlopen(request, timeout=60) as response, open(path, "wb") as out:
        total = int(response.headers.get("Content-Length") or 0)
        step = max(total // 10, 1 << 20)
        reported = 0
        while True:
            block = response.read(1 << 16)
            if not block:
                break
            out.write(block)
            digest.update(block)
            size += len(block)
            if size - reported >= step:
                reported = size
                log(f"  {size / 1e6:.0f} MB" + (f" of {total / 1e6:.0f} MB" if total else ""))
    if total and size != total:
        raise FetchError(f"download ended early ({size} of {total} bytes)")
    return digest.hexdigest(), size


def missing_libraries(binary, ldd_output=None):
    """Shared libraries the dynamic loader cannot find for `binary` (via ldd)."""
    if ldd_output is None:
        if shutil.which("ldd") is None:
            return []
        try:
            ldd_output = subprocess.run(["ldd", binary], capture_output=True, text=True,
                                        timeout=30).stdout
        except (OSError, subprocess.TimeoutExpired):
            return []
    return sorted({line.split("=>")[0].strip() for line in ldd_output.splitlines()
                   if "=> not found" in line})


def packages_for(libraries):
    """(Debian packages, libraries with no known package)."""
    known = sorted({DEB_PACKAGES[lib] for lib in libraries if lib in DEB_PACKAGES})
    return known, [lib for lib in libraries if lib not in DEB_PACKAGES]


def runs(binary):
    """Does the binary start (prints its usage)?"""
    try:
        result = subprocess.run([binary, "--help"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and BINARY in (result.stdout + result.stderr)


def install_packages(packages, log=print):
    """apt-get install, as root or through sudo. Only on explicit request."""
    if not packages:
        return True
    if shutil.which("apt-get") is None:
        log("apt-get is not available; install these packages with your package manager: "
            + " ".join(packages))
        return False
    prefix = [] if os.geteuid() == 0 else (["sudo"] if shutil.which("sudo") else None)
    if prefix is None:
        log("not root and no sudo; run as root: apt-get install -y " + " ".join(packages))
        return False
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
    for argv in (prefix + ["apt-get", "update", "-qq"],
                 prefix + ["apt-get", "install", "-y", "-qq", *packages]):
        log("$ " + " ".join(argv))
        if subprocess.run(argv, env=env).returncode != 0:
            return False
    return True


def fetch(url=DEFAULT_URL, dest=None, force=False, sha256=None, log=print):
    """Download and unpack the runtime into `dest` (default: home()).
    Returns {binary, status: fetched|present, sha256, missing, runs}."""
    dest = os.path.abspath(dest or home())
    os.makedirs(dest, exist_ok=True)
    info = _marker(dest)
    if not force and info and info.get("url") == url and _executable(info.get("binary")) \
            and (sha256 is None or info.get("sha256") == sha256):
        binary = info["binary"]
        status = "present"
    else:
        log(f"downloading {url}")
        with tempfile.TemporaryDirectory(dir=dest) as work:
            archive_path = os.path.join(work, "runtime.zip")
            digest, size = _download(url, archive_path, log)
            if sha256 and digest != sha256.lower():
                raise FetchError(f"sha256 mismatch: expected {sha256}, got {digest}")
            if not zipfile.is_zipfile(archive_path):
                raise FetchError("the download is not a ZIP archive")
            unpacked = os.path.join(work, "runtime")
            with zipfile.ZipFile(archive_path) as archive:
                _safe_extract(archive, unpacked)
            found = _find_binary(unpacked)
            os.chmod(found, os.stat(found).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            target = os.path.join(dest, "runtime")
            if os.path.exists(target):
                shutil.rmtree(target)
            os.replace(unpacked, target)  # same filesystem: complete or absent
            binary = os.path.join(target, os.path.relpath(found, unpacked))
        previous = (info or {}).get("sha256")
        info = {"url": url, "sha256": digest, "size": size, "binary": binary,
                "fetched": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        if previous and previous != digest:
            info["replaced_sha256"] = previous
        temporary = os.path.join(dest, MARKER + ".tmp")
        with open(temporary, "w") as f:
            json.dump(info, f, indent=1)
        os.replace(temporary, os.path.join(dest, MARKER))
        status = "fetched"
        log(f"fetched {size / 1e6:.0f} MB, sha256 {digest}")
    missing = missing_libraries(binary)
    return {"binary": binary, "status": status, "sha256": info.get("sha256"),
            "missing": missing, "runs": not missing and runs(binary)}


def main(url=DEFAULT_URL, dest=None, force=False, sha256=None, install_deps=False):
    """CLI: 0 ready, 2 fetched but libraries missing, 1 failed."""
    try:
        result = fetch(url, dest, force=force, sha256=sha256)
    except (FetchError, OSError, zipfile.BadZipFile) as error:
        print(f"fetch failed: {error}", file=sys.stderr)
        return 1
    binary = result["binary"]
    print(f"severin: {binary} ({result['status']})")
    missing = result["missing"]
    if missing:
        packages, unknown = packages_for(missing)
        print("missing shared libraries: " + ", ".join(missing))
        if packages:
            print("provided by: " + " ".join(packages))
        if unknown:
            print("no known package for: " + ", ".join(unknown)
                  + " (try: apt-file search <name>)")
        if install_deps and packages and not unknown:
            if install_packages(packages):
                missing = missing_libraries(binary)
        if missing:
            if packages:
                print("install them with:  sudo apt-get install -y " + " ".join(packages)
                      + "\n(or rerun with --install-deps)")
            return 2
    if not runs(binary):
        print(f"{binary} does not start; run it by hand to see why", file=sys.stderr)
        return 1
    chosen = resolve()
    if chosen != binary:
        var, _value = _explicit()
        print(f"note: another severin takes precedence ({chosen}, from "
              f"{'$' + var if var else 'PATH'}); "
              f"pass --severin {binary} or set SEVERIN={binary} to use this one")
    print("ready: severinium will find it automatically")
    return 0
