"""Ask-the-agent web server: free-text questions, the agent's steps streamed live.

Run locally (from the project folder):
    pip install -r requirements.txt
    uvicorn app.server:app --port 8000
then open http://localhost:8000

Endpoints (for Person E's front end):
    GET  /api/status            -> {live_available, provider, reason, tools}
    GET  /api/examples          -> example questions
    GET  /api/replays           -> recorded runs that can be replayed
    POST /api/ask               {"question": "...", "guardrails": true, "mode": "live"|"replay",
                                 "replay_id": "..."}  -> text/event-stream, one JSON event per message
    GET  /api/results           -> the published index (Part 4's dashboard_data.json)

Event types in the stream: replay_meta, status, start, model_text, tool_call, tool_result, model_error,
finish, error, done. tool_call/tool_result carry "tool" and a plain-English "label".
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import threading
from pathlib import Path

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.routing import Route

from app import agent_bridge as B

STATIC = Path(__file__).resolve().parent / "static"


def _label(ev: dict) -> dict:
    if ev.get("tool"):
        ev = {**ev, "label": B.TOOL_LABELS.get(ev["tool"], ev["tool"])}
    return ev


def _sse(ev: dict) -> str:
    return f"data: {json.dumps(_label(ev), default=str)}\n\n"


async def status(_: Request) -> JSONResponse:
    return JSONResponse({**B.live_status(), "tools": B.TOOL_LABELS})


async def examples(_: Request) -> JSONResponse:
    return JSONResponse({"examples": B.EXAMPLES})


async def replays(_: Request) -> JSONResponse:
    return JSONResponse({"replays": B.list_replays()})


async def results(_: Request):
    f = B.PART4_OUT / "dashboard_data.json"
    if not f.exists():
        return JSONResponse({"error": "no published results"}, status_code=404)
    return FileResponse(f, media_type="application/json")


async def ask(request: Request):
    try:
        body = await request.json()
    except json.JSONDecodeError:
        return JSONResponse({"error": "send JSON"}, status_code=400)
    mode = body.get("mode", "replay")
    guardrails = bool(body.get("guardrails", True))

    if mode == "replay":
        rid = str(body.get("replay_id") or "")
        try:
            gen = B.replay_events(rid, speed=float(body.get("speed", 1.0)))
            first = next(gen)                       # raises FileNotFoundError before streaming starts
        except (FileNotFoundError, StopIteration):
            return JSONResponse({"error": "replay not found"}, status_code=404)

        async def replay_stream():
            yield _sse(first)
            loop = asyncio.get_running_loop()
            while True:
                ev = await loop.run_in_executor(None, next, gen, None)   # pacing sleeps off the event loop
                if ev is None:
                    break
                yield _sse(ev)
            yield _sse({"type": "done"})
        return StreamingResponse(replay_stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    if mode != "live":
        return JSONResponse({"error": "mode must be live or replay"}, status_code=400)
    try:
        question = B.clean_question(body.get("question", ""))
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    st = B.live_status()
    if not st["live_available"]:
        return JSONResponse({"error": f"Live runs are off on this server: {st['reason']}."}, status_code=503)

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def push(ev):
        loop.call_soon_threadsafe(queue.put_nowait, ev)

    def worker():
        try:
            B.run_question(question, guardrails, on_event=push)
        except Exception as e:  # noqa: BLE001 - busy, bad input: tell the browser
            push({"type": "error", "error": str(e)})
        finally:
            push(None)

    async def live_stream():
        threading.Thread(target=worker, daemon=True).start()
        while True:
            ev = await queue.get()
            if ev is None:
                break
            yield _sse(ev)
        yield _sse({"type": "done"})
    return StreamingResponse(live_stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def index(_: Request):
    return FileResponse(STATIC / "index.html")


@contextlib.asynccontextmanager
async def lifespan(_app):
    restored = B.recover_backups()          # a run stopped with Ctrl+C could not restore its files
    if restored:
        print(f"Restored official files left by a stopped run: {', '.join(restored)}")
    yield


# Person E's dashboard on another address (e.g. Vercel) may call this API: list its address(es) in
# ALLOWED_ORIGINS, comma-separated, e.g. ALLOWED_ORIGINS=https://our-dashboard.vercel.app
_origins = [o.strip().rstrip("/") for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip()]
_middleware = [Middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["GET", "POST"],
                          allow_headers=["Content-Type"])] if _origins else []

app = Starlette(lifespan=lifespan, middleware=_middleware, routes=[
    Route("/", index),
    Route("/api/status", status),
    Route("/api/examples", examples),
    Route("/api/replays", replays),
    Route("/api/results", results),
    Route("/api/ask", ask, methods=["POST"]),
])
