"""Open the live BioDesk project using the private runtime found next to this file."""
import argparse
import os
from pathlib import Path
import sys
import webbrowser

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "app"))
import desk_hub


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Inspect the service without starting it")
    parser.add_argument("--no-open", action="store_true", help="Start the service without opening a browser")
    args = parser.parse_args()
    if args.check:
        live = desk_hub.read(desk_hub.home() / "server.json")
        if not desk_hub.ask(live):
            print("BioDesk is idle.")
            return
    else:
        # Only the service needs the scientific tools on its search path.
        # Leave the desktop browser, the shell, and the parent editor untouched.
        os.environ["BIODESK_SUITE_ROOT"] = str(ROOT)
        live = desk_hub.ensure()
    print("BioDesk", live["version"], "· 127.0.0.1", live["port"], "· Python", live["python"], flush=True)
    if not args.check and not args.no_open:
        if not webbrowser.open(desk_hub.url(live)):
            raise SystemExit("No browser available. Run BioDesk from the desktop or use the VS Code command.")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    main()
