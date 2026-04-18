"""FastAPI + WebSocket server for the AI Podcast."""

import asyncio
import json
import os
import signal
import sys
from contextlib import asynccontextmanager
from typing import Set

import edge_tts
import ollama
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from tts_engine import TTSEngine
from orchestrator import Orchestrator
from settings_manager import settings
from config import HOST, PORT


# ---------------------------------------------------------------------------
# Connection manager
# ---------------------------------------------------------------------------

_SHUTDOWN_GRACE = 5   # seconds to wait after last client before killing server

class ConnectionManager:
    def __init__(self):
        self._clients: Set[WebSocket] = set()
        self._lock = asyncio.Lock()
        self._shutdown_task: asyncio.Task | None = None

    async def connect(self, ws: WebSocket):
        await ws.accept()
        async with self._lock:
            self._clients.add(ws)
            # Cancel any pending shutdown
            if self._shutdown_task and not self._shutdown_task.done():
                self._shutdown_task.cancel()
                self._shutdown_task = None

    async def disconnect(self, ws: WebSocket):
        async with self._lock:
            self._clients.discard(ws)
            if not self._clients:
                # No clients left — schedule shutdown after grace period
                self._shutdown_task = asyncio.create_task(self._delayed_shutdown())

    async def _delayed_shutdown(self):
        await asyncio.sleep(_SHUTDOWN_GRACE)
        async with self._lock:
            if not self._clients:
                print("[Server] All clients disconnected — shutting down.")
                os.kill(os.getpid(), signal.SIGTERM)

    async def broadcast(self, data: dict):
        msg = json.dumps(data)
        async with self._lock:
            dead = set()
            for client in self._clients:
                try:
                    await client.send_text(msg)
                except Exception:
                    dead.add(client)
            self._clients -= dead


# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------

manager = ConnectionManager()
tts: TTSEngine | None = None
orchestrator: Orchestrator | None = None
podcast_task: asyncio.Task | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global tts, orchestrator, podcast_task

    tts = TTSEngine()
    tts.start()

    orchestrator = Orchestrator(tts, manager.broadcast)
    podcast_task = asyncio.create_task(orchestrator.run())
    print("[Server] Podcast started.")

    yield

    if orchestrator:
        await orchestrator.stop()
    if podcast_task:
        podcast_task.cancel()
    if tts:
        await tts.stop()
    print("[Server] Podcast stopped.")


app = FastAPI(lifespan=lifespan)

static_dir = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=static_dir), name="static")


# ---------------------------------------------------------------------------
# Main routes
# ---------------------------------------------------------------------------

import time as _time
_CACHE_BUST = str(int(_time.time()))


def _inject_bust(html: str) -> str:
    """Append ?v=<timestamp> to all local .js and .css src/href attributes."""
    import re
    return re.sub(
        r'((?:src|href)="(?:/static/[^"]+\.(?:js|css)))(")',
        lambda m: f'{m.group(1)}?v={_CACHE_BUST}{m.group(2)}',
        html,
    )


@app.get("/")
async def root():
    with open(os.path.join(static_dir, "index.html"), "r") as f:
        return HTMLResponse(_inject_bust(f.read()),
                            headers={"Cache-Control": "no-store"})


@app.get("/admin")
async def admin():
    with open(os.path.join(static_dir, "admin.html"), "r") as f:
        return HTMLResponse(_inject_bust(f.read()),
                            headers={"Cache-Control": "no-store"})


# ---------------------------------------------------------------------------
# Admin API
# ---------------------------------------------------------------------------

@app.get("/api/config")
async def get_config():
    return JSONResponse(settings.to_dict())


@app.get("/api/voices")
async def get_voices(lang: str | None = None):
    try:
        voices = await edge_tts.list_voices()
        locale_prefix = (lang or settings.podcast_language).split("-")[0] + "-"
        filtered = [
            {"id": v["ShortName"], "name": v["FriendlyName"], "gender": v["Gender"]}
            for v in voices if v["Locale"].lower().startswith(locale_prefix.lower())
        ]
        return JSONResponse(sorted(filtered, key=lambda x: x["id"]))
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/api/models")
async def get_models():
    try:
        client = ollama.AsyncClient(host=settings.llm_host)
        resp = await client.list()
        models = [m["model"] for m in resp.get("models", [])]
        return JSONResponse({"models": models})
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


class ConfigPayload(BaseModel):
    llm_model:          str | None = None
    llm_host:           str | None = None
    male_voice:         str | None = None
    female_voice:       str | None = None
    alex_name:          str | None = None
    sara_name:          str | None = None
    alex_system_prompt: str | None = None
    sara_system_prompt: str | None = None
    initial_topic:      str | None = None
    bubble_max_chars:   int | None = None
    podcast_language:   str | None = None


class TopicPayload(BaseModel):
    message: str


@app.post("/api/topic")
async def set_topic(payload: TopicPayload):
    msg = payload.message.strip()
    if not msg:
        return JSONResponse({"error": "message is required"}, status_code=400)
    if not orchestrator:
        return JSONResponse({"error": "orchestrator not ready"}, status_code=503)
    orchestrator.interrupt(msg)
    return JSONResponse({"status": "ok", "message": msg})


class PreviewPayload(BaseModel):
    voice: str
    text: str = "Hey there! Welcome to Neural Waves, your AI-powered tech podcast."


@app.post("/api/preview_voice")
async def preview_voice(payload: PreviewPayload):
    import tempfile, os
    tmp = tempfile.mktemp(suffix=".mp3")
    try:
        communicate = edge_tts.Communicate(payload.text, payload.voice)
        await communicate.save(tmp)
        with open(tmp, "rb") as f:
            audio = f.read()
        return Response(content=audio, media_type="audio/mpeg")
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


@app.post("/api/config/reset")
async def reset_config():
    import os as _os
    settings_file = os.path.join(os.path.dirname(__file__), "settings.json")
    if _os.path.exists(settings_file):
        _os.unlink(settings_file)
    settings._data = {}
    if orchestrator:
        orchestrator.apply_settings()
    await manager.broadcast({"type": "settings_updated"})
    return JSONResponse({"status": "ok"})


@app.post("/api/config")
async def save_config(payload: ConfigPayload):
    new_data = {k: v for k, v in payload.model_dump().items() if v is not None}
    settings.save(new_data)

    # Apply live — agents pick up new settings on next turn
    if orchestrator:
        orchestrator.apply_settings()

    await manager.broadcast({"type": "settings_updated"})
    return JSONResponse({"status": "ok", "applied": list(new_data.keys())})


# ---------------------------------------------------------------------------
# WebSocket
# ---------------------------------------------------------------------------

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue

            msg_type = data.get("type")

            if msg_type == "interrupt" and orchestrator:
                message = data.get("message", "").strip()
                if message:
                    orchestrator.interrupt(message)

            elif msg_type == "pause" and orchestrator:
                orchestrator.pause()
                if tts:
                    await tts.abort()
                await manager.broadcast({"type": "paused"})

            elif msg_type == "resume" and orchestrator:
                orchestrator.resume()
                await manager.broadcast({"type": "resumed"})

            elif msg_type == "restart":
                await manager.broadcast({"type": "restarted"})
                await asyncio.sleep(0.2)  # let broadcast flush
                os.execv(sys.executable, [sys.executable] + sys.argv)

    except WebSocketDisconnect:
        await manager.disconnect(ws)
