"""Minimal WebDriver client for Severin's built-in --webdriver server.

Stdlib only — no selenium. Speaks just enough of the WebDriver wire
protocol to open a session, navigate, execute JavaScript, wait on
conditions, and capture PNG screenshots.
"""
import base64, json, os, socket, time, urllib.error, urllib.request

HOST = "127.0.0.1"


class Error(RuntimeError):
    """A WebDriver request or wait condition failed."""


def free_port(host=HOST):
    """Ask the OS for a free TCP port (tiny race window; fine for tests)."""
    s = socket.socket()
    s.bind((host, 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_until_up(port, timeout=30.0, host=HOST):
    """Block until something accepts TCP connections on host:port."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return
        except OSError:
            time.sleep(0.1)
    raise Error(f"no WebDriver server on {host}:{port} within {timeout:.0f}s")


class Session:
    """One WebDriver session against a `severin --webdriver` server."""

    def __init__(self, port, width=1280, height=800, host=HOST):
        self.host = host
        self.port = port
        self.id = self._new_session(width, height)

    # -- wire ----------------------------------------------------------
    def _req(self, method, path, body=None, timeout=30):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"http://{self.host}:{self.port}{path}", data=data, method=method,
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read().decode() or "{}")
            except Exception:
                return e.code, {}

    def _new_session(self, width, height):
        status, resp = self._req("POST", "/session",
                                 {"capabilities": {"alwaysMatch": {}}})
        if status != 200:
            raise Error(f"new session failed: {status} {resp}")
        sid = (resp.get("value") or {}).get("sessionId") or resp.get("sessionId")
        if not sid:
            raise Error(f"no sessionId in response: {resp}")
        # best-effort window size across WebDriver dialects
        for path in (f"/session/{sid}/window/rect",
                     f"/session/{sid}/window/current/size"):
            s, _ = self._req("POST", path, {"width": width, "height": height})
            if s == 200:
                break
        return sid

    # -- commands --------------------------------------------------------
    def navigate(self, url, timeout=30):
        status, resp = self._req("POST", f"/session/{self.id}/url",
                                 {"url": url}, timeout=timeout)
        if status != 200:
            raise Error(f"navigate failed: {status} {resp}")
        return url

    def execute(self, script, args=None, timeout=30):
        status, resp = self._req("POST", f"/session/{self.id}/execute/sync",
                                 {"script": script, "args": args or []},
                                 timeout=timeout)
        if status != 200:
            raise Error(f"execute failed: {status} {resp}")
        return resp.get("value")

    def wait_for(self, script, timeout=20.0, poll=0.15):
        """Poll an execute/sync predicate until truthy; return its value."""
        deadline = time.time() + timeout
        last = None
        while True:
            try:
                last = self.execute(script, timeout=10)
                if last:
                    return last
            except Error as e:
                last = str(e)
            if time.time() >= deadline:
                raise Error(f"condition not met in {timeout:g}s (last={last!r})")
            time.sleep(poll)

    def actions(self, sources, timeout=30):
        """W3C WebDriver Actions: real pointer and key input, dispatched by
        the browser itself - hover states, pointerover/out, focus changes,
        and press/release pairs that a script's el.click() never produces."""
        status, resp = self._req("POST", f"/session/{self.id}/actions",
                                 {"actions": sources}, timeout=timeout)
        if status != 200:
            raise Error(f"actions failed: {status} {resp}")

    def release_actions(self):
        """Release every pressed key and button."""
        self._req("DELETE", f"/session/{self.id}/actions")

    def screenshot(self, path, timeout=60):
        status, resp = self._req("GET", f"/session/{self.id}/screenshot",
                                 timeout=timeout)
        if status != 200 or "value" not in resp:
            raise Error(f"screenshot failed: {status} {resp}")
        path = os.path.abspath(path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(base64.b64decode(resp["value"]))
        return path

    def close(self):
        try:
            self._req("DELETE", f"/session/{self.id}")
        except Exception:
            pass
