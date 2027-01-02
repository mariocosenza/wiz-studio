# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""FastAPI + WebSocket local backend bridge (127.0.0.1 / optional LAN 0.0.0.0:8765).

Also serves the compiled React UI (`ui/dist/`) for phone/tablet web remote control
and exposes clean REST/Webhook trigger endpoints for Stream Deck & Home Assistant.
"""

from __future__ import annotations

import asyncio
import socket
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .engine import StudioEngine

_engine: StudioEngine | None = None
_UI_DIST = Path(__file__).resolve().parents[2] / "ui" / "dist"

_ALLOWED_METHODS = {
    "set_mode",
    "set_power",
    "set_demo_mode",
    "set_minimize_to_tray",
    "set_lan_remote",
    "toggle_release",
    "set_language",
    "set_fixture_mode",
    "set_preview_raw",
    "set_global_bounds",
    "set_normal_light",
    "set_screen_options",
    "refresh_webcams",
    "set_audio_options",
    "set_hide_media_title",
    "set_video_audio_balance",
    "activate_scene",
    "set_scene_options",
    "set_solid",
    "set_calibration_swatch",
    "update_glass_profile",
    "select_glass_profile",
    "update_a60_curve",
    "reset_a60_curve",
    "save_ips",
    "swap_ips",
    "set_advanced_net",
    "ping_now",
    "scan_network",
    "run_diagnostic",
    "geocode_city",
    "refresh_weather",
    "set_weather_interval",
    "set_coords",
    "set_astro_sim",
    "set_temp_sim",
    "set_radar_sim",
    "start_sleep_timer",
    "start_scene_timer",
    "cancel_timers",
    "save_schedule_rules",
    "set_presence_options",
    "scan_wifi_devices",
    "simulate_presence_motion",
    "calibrate_phone_room_baseline",
    "simulate_phone_key",
    "calibrate_latency_now",
    "set_latency_trim",
    "tap_tempo",
    "scale_bpm",
}


def get_lan_ip() -> str:
    """Detect the PC's primary local LAN IPv4 address without sending external packets."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.2)
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
        sock.close()
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    return "127.0.0.1"


def get_engine() -> StudioEngine:
    global _engine
    if _engine is None:
        _engine = StudioEngine()
    return _engine


@asynccontextmanager
async def lifespan(_app: FastAPI):
    get_engine()
    try:
        yield
    finally:
        global _engine
        if _engine is not None:
            _engine.shutdown()
            _engine = None


app = FastAPI(title="WiZ Studio Backend", version="3.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": "3.0.0"}


@app.get("/api/lan_info")
async def lan_info() -> dict[str, Any]:
    eng = get_engine()
    ip = get_lan_ip()
    return {
        "ip": ip,
        "port": 8765,
        "url": f"http://{ip}:8765",
        "enabled": bool(eng.cfg.lan_remote_enabled),
    }


@app.get("/api/bootstrap")
async def bootstrap() -> dict[str, Any]:
    return get_engine().get_bootstrap()


@app.get("/api/state")
@app.get("/api/status")
async def state() -> dict[str, Any]:
    return get_engine().get_live_state()


@app.post("/api/call/{method}")
async def call_method(method: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    if method not in _ALLOWED_METHODS:
        raise HTTPException(status_code=404, detail=f"Unknown API method: {method}")
    eng = get_engine()
    fn = getattr(eng, method, None)
    if not callable(fn):
        raise HTTPException(status_code=404, detail=f"Method unavailable: {method}")
    payload = body or {}
    args = payload.get("args", [])
    kwargs = payload.get("kwargs", {})
    try:
        result = fn(*args, **kwargs)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "result": result}


# ── Local HTTP / Webhook Automation Triggers (Stream Deck / Home Assistant) ──


@app.api_route("/api/trigger/power/{action}", methods=["GET", "POST"])
async def trigger_power(action: str) -> dict[str, Any]:
    eng = get_engine()
    if action == "on":
        eng.set_power(True)
        return {"ok": True, "power_on": True}
    if action == "off":
        eng.set_power(False)
        return {"ok": True, "power_on": False}
    if action == "toggle":
        nxt = not bool(eng.get_live_state()["power_on"])
        eng.set_power(nxt)
        return {"ok": True, "power_on": nxt}
    raise HTTPException(status_code=400, detail="Use on, off, or toggle")


@app.api_route("/api/trigger/mode/{mode}", methods=["GET", "POST"])
async def trigger_mode(mode: str) -> dict[str, Any]:
    eng = get_engine()
    if mode == "normal":
        eng.set_mode("normal")
    elif mode == "screen":
        eng.set_mode("screen")
    elif mode == "music":
        eng.set_mode("audio")
    elif mode == "video_audio":
        eng.set_mode("video_audio")
    elif mode == "weather":
        eng.activate_scene("live_weather")
    elif mode == "astro":
        eng.activate_scene("circadian")
    else:
        raise HTTPException(status_code=400, detail="Unknown mode trigger")
    return {"ok": True, "mode": mode}


@app.api_route("/api/trigger/scene/{scene_id}", methods=["GET", "POST"])
async def trigger_scene(scene_id: str) -> dict[str, Any]:
    eng = get_engine()
    eng.activate_scene(scene_id)
    return {"ok": True, "scene": scene_id}


@app.api_route("/api/trigger/backlight/{state_val}", methods=["GET", "POST"])
async def trigger_backlight(state_val: str) -> dict[str, Any]:
    if state_val not in ("on", "off"):
        raise HTTPException(status_code=400, detail="Use on or off")
    enabled = state_val == "on"
    eng = get_engine()
    eng.set_screen_options({"backlight_immersivo": enabled})
    if enabled:
        eng.set_mode("screen")
    return {"ok": True, "backlight_immersivo": enabled}


@app.api_route("/api/trigger/release", methods=["GET", "POST"])
async def trigger_release() -> dict[str, Any]:
    eng = get_engine()
    if not eng.get_live_state()["released"]:
        eng.toggle_release()
    return {"ok": True, "released": True}


@app.post("/api/phone_cam/frame")
async def phone_cam_frame(request: Request) -> dict[str, Any]:
    raw = await request.body()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty frame payload")
    ok = get_engine().ingest_phone_cam_jpeg(raw)
    return {"ok": ok}


@app.websocket("/ws/phone_cam")
async def ws_phone_cam(websocket: WebSocket) -> None:
    """Receive lightweight 160x90 JPEG frames (~15 FPS) from smartphone browser rear camera."""
    await websocket.accept()
    eng = get_engine()
    eng.set_screen_options({"video_source": "phone_cam"})
    try:
        while True:
            msg = await websocket.receive()
            if msg.get("bytes"):
                eng.ingest_phone_cam_jpeg(msg["bytes"])
            elif msg.get("text"):
                import base64

                txt = msg["text"]
                if "," in txt:
                    txt = txt.split(",", 1)[1]
                try:
                    eng.ingest_phone_cam_jpeg(base64.b64decode(txt))
                except Exception:
                    continue
    except WebSocketDisconnect:
        return
    except Exception:
        return


@app.websocket("/ws")
async def ws_live(websocket: WebSocket) -> None:
    await websocket.accept()
    eng = get_engine()
    try:
        while True:
            await websocket.send_json(eng.get_live_state())
            await asyncio.sleep(1.0 / 60.0)
    except WebSocketDisconnect:
        return
    except Exception:
        return


# Serve compiled production React UI (ui/dist/) for LAN smartphone/tablet remote control
if (_UI_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(_UI_DIST / "assets")), name="assets")


@app.get("/")
async def serve_root() -> FileResponse:
    index = _UI_DIST / "index.html"
    if index.exists():
        return FileResponse(str(index))
    raise HTTPException(status_code=404, detail="UI build missing. Run npm run build inside ui/.")


def run_server(host: str | None = None, port: int = 8765) -> None:
    import uvicorn

    bind_host = host
    if bind_host is None:
        from .config import AppConfig

        cfg = AppConfig.load()
        bind_host = "0.0.0.0" if cfg.lan_remote_enabled else "127.0.0.1"
    uvicorn.run(app, host=bind_host, port=port, log_level="warning")
