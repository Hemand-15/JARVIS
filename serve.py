"""JARVIS without a window: for a phone (Termux) or a hosted install.

    python serve.py            phone: open http://localhost:8765 in Chrome, then "Add to Home screen"
    JARVIS_MODE=cloud JARVIS_HOST=0.0.0.0 JARVIS_ACCESS_CODE=... python serve.py     hosted
"""
from __future__ import annotations

import argparse
import logging
import shutil
import subprocess
import sys
import threading

if sys.version_info < (3, 10):
    sys.exit("JARVIS needs Python 3.10 or newer (in Termux: pkg install python).")

from jarvis.app import App
from jarvis.notifier import PhoneNotifier
from jarvis.scheduler import Scheduler
from jarvis.server import make_server


def main() -> int:
    parser = argparse.ArgumentParser(description="Start JARVIS without a window")
    parser.add_argument("--port", type=int)
    parser.add_argument("--no-open", action="store_true", help="don't open the page on this device")
    options = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(name)s: %(message)s")

    app = App()
    mode = app.settings.mode
    scheduler = Scheduler(app)
    try:
        server = make_server(app, scheduler, options.port)
    except OSError:
        print("That port is busy. Is JARVIS already running? Try: python serve.py --port 8766")
        return 1
    except ValueError as error:
        print(error)
        return 1
    url = f"http://localhost:{server.server_address[1]}"
    scheduler.start()
    notifier = None
    if mode == "phone":
        notifier = PhoneNotifier(app)
        notifier.start()
        if shutil.which("termux-wake-lock"):          # stops Android from putting JARVIS to sleep
            subprocess.run(["termux-wake-lock"], check=False)
    if not app.brain.available:
        print("No Gemini key yet. Open JARVIS, go to the last tab, and paste the free key from aistudio.google.com/apikey")
    print(f"\nJARVIS ({mode} mode) is running at {url}. Press Ctrl+C to stop.\n")
    if mode == "phone" and not options.no_open and shutil.which("termux-open-url"):
        threading.Timer(1.5, lambda: subprocess.run(["termux-open-url", url], check=False)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nGoodbye, boss.")
    finally:
        scheduler.stop()
        if notifier:
            notifier.stop()
        app.mcp.close()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
