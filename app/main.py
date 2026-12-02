"""BountyGuideAI — FastAPI entry point.

Run:  python run.py          (or: uvicorn app.main:app)
"""
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .db import engine, init_db
from .payloads import sync_builtins
from .routers import ai_routes, checklist, dashboard, findings, library, programs
from .seed import seed_if_empty

STATIC = Path(__file__).resolve().parent.parent / "static"
PIN = os.environ.get("BOUNTY_PIN", "")  # optional: protects the app when opened from your phone over LAN

app = FastAPI(title="BountyGuideAI", version="0.1.0", docs_url="/api/docs")


@app.on_event("startup")
def _startup():
    init_db()
    sync_builtins(engine)
    seed_if_empty()


@app.middleware("http")
async def pin_guard(request: Request, call_next):
    """If BOUNTY_PIN is set, require it once (?pin=XXXX) and remember it in a cookie."""
    if PIN:
        if request.query_params.get("pin") == PIN:
            resp = RedirectResponse(request.url.path)
            resp.set_cookie("bg_pin", PIN, httponly=True, samesite="strict", max_age=60 * 60 * 24 * 30)
            return resp
        if request.cookies.get("bg_pin") != PIN:
            return JSONResponse({"detail": "Locked. Open /?pin=YOUR_PIN"}, status_code=401)
    return await call_next(request)


for r in (programs.router, checklist.router, findings.router, dashboard.router, ai_routes.router, library.router):
    app.include_router(r)

app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")
