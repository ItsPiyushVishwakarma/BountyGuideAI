"""One-command launcher.

  python run.py            open locally (http://127.0.0.1:8765)
  python run.py --lan      also reachable from your phone on the same Wi-Fi
                           (set BOUNTY_PIN first to protect it)

In a cloud environment (GitHub Codespaces, or any host that sets PORT) it binds
to 0.0.0.0 automatically and does not try to open a browser.
"""
import os
import socket
import sys
import threading
import webbrowser

import uvicorn

PORT = int(os.environ.get("PORT", 8765))
# GitHub Codespaces sets CODESPACES=true; most PaaS hosts set PORT themselves.
CLOUD = bool(os.environ.get("CODESPACES") or os.environ.get("PORT"))
LAN = "--lan" in sys.argv or CLOUD

if __name__ == "__main__":
    host = "0.0.0.0" if LAN else "127.0.0.1"
    if LAN and not CLOUD:
        if not os.environ.get("BOUNTY_PIN"):
            print("!! LAN mode without BOUNTY_PIN - anyone on your Wi-Fi can open your data.")
            print("   Set one first, e.g. PowerShell:  $env:BOUNTY_PIN='4821'; python run.py --lan")
        try:
            ip = socket.gethostbyname(socket.gethostname())
            print(f"Phone URL: http://{ip}:{PORT}/" + (f"?pin={os.environ['BOUNTY_PIN']}" if os.environ.get("BOUNTY_PIN") else ""))
        except OSError:
            pass
    if CLOUD:
        print(f"BountyGuideAI running on port {PORT}. Open the forwarded port to use it.")
        if not os.environ.get("BOUNTY_PIN"):
            print("Tip: set BOUNTY_PIN to add a passcode if you make the forwarded port public.")
    else:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}/")).start()
    uvicorn.run("app.main:app", host=host, port=PORT)
