"""One-command launcher:  python run.py   (add --lan to open it from your phone on the same Wi-Fi)."""
import os
import socket
import sys
import threading
import webbrowser

import uvicorn

PORT = int(os.environ.get("PORT", 8765))
LAN = "--lan" in sys.argv

if __name__ == "__main__":
    host = "0.0.0.0" if LAN else "127.0.0.1"
    if LAN:
        if not os.environ.get("BOUNTY_PIN"):
            print("!! LAN mode without BOUNTY_PIN — anyone on your Wi-Fi can open your data.")
            print("   Set one first, e.g. PowerShell:  $env:BOUNTY_PIN='4821'; python run.py --lan")
        try:
            ip = socket.gethostbyname(socket.gethostname())
            print(f"Phone URL: http://{ip}:{PORT}/" + (f"?pin={os.environ['BOUNTY_PIN']}" if os.environ.get("BOUNTY_PIN") else ""))
        except OSError:
            pass
    threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}/")).start()
    uvicorn.run("app.main:app", host=host, port=PORT)
