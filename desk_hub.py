"""Per-user BioDesk service. Only a running local session can hand off private state."""
from __future__ import annotations

import contextlib
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser

VERSION = "2.1.1"
APP = Path(__file__).resolve().parent
LIMIT = 64 * 1024 * 1024
PARTS = frozenset(("model", "view", "geometry", "files", "turns", "operations", "tasks", "messages", "preferences"))
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def home():
    return Path(os.environ.get("BIODESK_HOME") or Path.home() / ".biodesk").expanduser().resolve()


def read(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def atomic(path, record):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


@contextlib.contextmanager
def exclusive(directory):
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(directory / "start.lock", "a+b") as lock:
        if os.name == "nt":
            import msvcrt
            if not lock.tell():
                lock.write(b"0")
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield


class Workspace:
    """Optimistic revisions prevent a stale browser tab overwriting a newer project."""
    def __init__(self):
        self.guard = threading.Condition()
        self.version = 0
        self.parts = {}
        self.updated = {}
        self.last = time.monotonic()
        self.members = {}
        self.instance = secrets.token_hex(16)
        self.secret = secrets.token_urlsafe(32)
        self.closed = False

    def exchange(self, data):
        with self.guard:
            op = data.get("op")
            if op == "probe":
                # The extension host checks liveness even after its panel is closed.
                # A health check alone must not retain an idle project forever.
                return {"instance": self.instance, "version": VERSION}
            if op == "exit":
                self.closed = True
                self.guard.notify_all()
                return {"closed": True}
            peer = data.get("peer")
            if op not in ("read", "write", "wait") or not isinstance(peer, str) or not UUID.fullmatch(peer):
                raise ValueError("Invalid workspace operation")
            base = data.get("revision")
            if type(base) is not int or base < -1:
                raise ValueError("Invalid revision")
            self.last = time.monotonic()
            self.members = {k:v for k,v in self.members.items() if self.last-v < 12}
            self.members[peer] = self.last
            if op == "wait":
                self.guard.wait_for(lambda: self.version != base or self.closed or
                                    data.get("instance") != self.instance, timeout=9)
                return dict(instance=self.instance, revision=self.version, closed=self.closed,
                            peers=len(self.members))
            if op == "write":
                changes = data.get("changes")
                if not isinstance(changes, dict) or not changes or not PARTS.issuperset(changes):
                    raise ValueError("Invalid state")
                if base != self.version or data.get("instance") != self.instance:
                    return {"conflict": True, "revision": self.version, "instance": self.instance}
                if not self.parts and not PARTS.issubset(changes):
                    raise ValueError("First snapshot must be complete")
                # Each section is encoded once. The service never interprets scene data
                # as commands, file paths or markup.
                if not all(isinstance(v, str) for v in changes.values()):
                    raise ValueError("Invalid section")
                merged = {**self.parts, **changes}
                if sum(len(v.encode("utf-8")) for v in merged.values()) > LIMIT:
                    raise OverflowError("Shared workspace exceeds 64 MiB")
                self.version += 1
                self.guard.notify_all()
                self.parts = merged
                for k in changes:
                    self.updated[k] = self.version
            result = {"instance": self.instance, "revision": self.version, "peers": len(self.members)}
            if op == "read":
                if data.get("instance") != self.instance:
                    base = -1
                result["changes"] = {k:v for k,v in self.parts.items() if self.updated[k] > base}
            return result


def workspace_request(handler, n):
    desk = getattr(handler.server, "desk", None)
    supplied = handler.headers.get("X-BioDesk-Key", "")
    if not desk or not supplied.isascii() or not hmac.compare_digest(supplied, desk.secret):
        return handler.send_error(403)
    if not 0 < n <= LIMIT + 12 * 1024 * 1024:
        return handler.send_error(413)
    try:
        obj = json.loads(handler.rfile.read(n))
        if not isinstance(obj, dict):
            raise ValueError()
        result = desk.exchange(obj)
    except OverflowError:
        return handler.send_error(413)
    except (ValueError, TypeError, RecursionError):
        return handler.send_error(400)
    payload = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    handler.send_response(200)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(payload)))
    handler.end_headers()
    with contextlib.suppress(OSError):
        handler.wfile.write(payload)


def ask(info, op="probe"):
    port = info.get("port")
    if not isinstance(port, int) or not 0 < port < 65536 or not info.get("key"):
        return False
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request("POST", "/shared", json.dumps({"op": op}),
                     {"Content-Type":"application/json", "Origin": f"http://127.0.0.1:{port}",
                      "X-BioDesk-Key": info["key"]})
        response = conn.getresponse()
        if response.status != 200:
            return False
        data = json.loads(response.read(1024))
        return data.get("closed") if op == "exit" else info.get("instance") == data.get("instance")
    except (OSError, ValueError, TypeError, http.client.HTTPException, AttributeError):
        return False
    finally:
        conn.close()


def ensure(*, use_installed=False):
    root = home()
    registry = root / "server.json"
    with exclusive(root):
        active = read(registry)
        if ask(active):
            if active.get("version") != VERSION:
                raise RuntimeError("另一个 BioDesk 版本正在运行，请先保存工作并退出旧版服务。")
            return active
        env = dict(os.environ, BIODESK_HOME=str(root), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        env.pop("PYTHONPATH", None)
        env.pop("PYTHONHOME", None)
        exe = sys.executable
        if use_installed and not env.get("BIODESK_SUITE_ROOT"):
            entry = read(root / "install.json")
            if (entry.get("application") == "biodesk" and entry.get("version") == VERSION
                    and isinstance(entry.get("root"), str)):
                from suite_env import interpreter
                install_root = Path(entry["root"])
                if install_root.is_absolute() and interpreter(install_root).is_file():
                    env["BIODESK_SUITE_ROOT"] = str(install_root)
                    exe = str(interpreter(install_root))
        opts = {"creationflags":0x00000008 | 0x00000200} if os.name == "nt" else {"start_new_session":True}
        with (root / "service.log").open("wb") as log:
            proc = subprocess.Popen([exe, "-B", "-u", str(APP/"desk_hub.py"), "--serve"],
                                    cwd=APP, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **opts)
        for _ in range(300):
            new = read(registry)
            if new.get("pid") == proc.pid and ask(new):
                return new
            if proc.poll() is not None:
                break
            time.sleep(.075)
        if proc.poll() is None:
            proc.terminate()
        raise RuntimeError("BioDesk 服务启动失败，请查阅 " + str(root/"service.log"))


def url(info):
    return "http://127.0.0.1:" + str(info["port"]) + "/#workspace=" + info["key"]


def serve():
    if os.environ.get("BIODESK_SUITE_ROOT"):
        from suite_env import configure
        configure(Path(os.environ["BIODESK_SUITE_ROOT"]))
    root = home()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    preferred = int(os.environ.get("BIODESK_PORT", "18762"))
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", preferred), BaseHTTPRequestHandler)
    except OSError:
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    httpd.timeout = 1
    port = httpd.server_address[1]
    desk = httpd.desk = Workspace()
    os.environ["BIODESK_PORT"] = str(port)
    os.environ["BIODESK_SIM_HOME"] = str(root / "simulations")
    os.environ["BIODESK_CHIMERAX_WORK"] = str(root / "chimerax")
    import server
    httpd.RequestHandlerClass = server.Handler
    registry = root / "server.json"
    record = dict(instance=desk.instance, version=VERSION, port=port, key=desk.secret,
                  pid=os.getpid(), python=sys.version.split()[0], suite=bool(os.getenv("BIODESK_SUITE_ROOT")))
    atomic(registry, record)
    try:
        with httpd:
            while not desk.closed:
                httpd.handle_request()
                busy = (server.simulations.queue.thread or server.workbench.chimerax_bridge.sessions
                        or server.pymol_bridge.sessions or server.adapters.desktop_vmd._sessions)
                if not busy and time.monotonic() - desk.last > 30 * 60:
                    break
    finally:
        if read(registry).get("instance") == desk.instance:
            registry.unlink(missing_ok=True)


if __name__ == "__main__":
    if "--serve" in sys.argv:
        serve()
    elif "--stop" in sys.argv:
        ask(read(home() / "server.json"), "exit")
    else:
        webbrowser.open(url(ensure(use_installed=True)))
