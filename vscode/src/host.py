"""Connect a VS Code extension host to the user's loopback BioDesk service."""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import threading
import time


def main():
    if sys.version_info < (3, 10):
        raise SystemExit("BioDesk requires Python 3.10+")
    bundle = Path(__file__).resolve().parents[1] / "runtime"
    if not (bundle / "server.py").is_file():
        raise SystemExit("Missing BioDesk runtime. Install the packaged VSIX.")
    sys.path.insert(0, str(bundle))
    if os.environ.get("BIODESK_INSTALL_PROBE") != "1":
        import desk_hub
        if os.environ.get("BIODESK_SUITE_ROOT"):
            from suite_env import configure
            configure(Path(os.environ["BIODESK_SUITE_ROOT"]))
        info = desk_hub.ensure()
        print("BIODESK_READY " + json.dumps(info), flush=True)

        def watch_server():
            while True:
                time.sleep(12)
                if not desk_hub.ask(info):
                    os._exit(1)

        threading.Thread(target=watch_server, daemon=True).start()
        sys.stdin.buffer.read()
        return
    # Installer self-checks are isolated from any active workbench.
    # Reserve the actual socket before the web server snapshots BIODESK_PORT.
    # Do not reuse a different copy of BioDesk or race for its default port.
    with ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler) as httpd:
        port = httpd.server_address[1]
        os.environ["BIODESK_PORT"] = str(port)
        import server
        httpd.RequestHandlerClass = server.Handler

        def stop_when_editor_exits():
            # stdin belongs exclusively to the extension host. On a normal
            # shutdown or a crash the pipe closes, including on Windows.
            sys.stdin.buffer.read()
            httpd.shutdown()

        threading.Thread(target=stop_when_editor_exits, daemon=True).start()
        print("BIODESK_READY " + json.dumps({
            "port": port,
            "python": sys.version.split()[0],
        }), flush=True)
        httpd.serve_forever(poll_interval=0.2)


if __name__ == "__main__":
    main()
