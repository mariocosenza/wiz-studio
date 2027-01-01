# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""Single-command launcher for WiZ Studio v3 (Tauri v2 + React + FastAPI).

Run:
    uv run app.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
UI_DIR = ROOT / "ui"
UI_DIST = UI_DIR / "dist" / "index.html"
RELEASE_BIN = (
    UI_DIR / "src-tauri" / "target" / "release" / ("wiz-studio.exe" if sys.platform == "win32" else "wiz-studio")
)

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _wait_backend(url: str = "http://127.0.0.1:8765/api/health", timeout: float = 12.0) -> bool:
    t0 = time.monotonic()
    while (time.monotonic() - t0) < timeout:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.15)
    return False


def _ensure_ui_build() -> None:
    """Auto-install node_modules and build ui/dist/ on first run for cloned repos."""
    npm = shutil.which("npm")
    if not npm:
        return
    if not (UI_DIR / "node_modules").exists():
        print("[WiZ Studio] First run: installing frontend dependencies (npm install)...")
        subprocess.check_call([npm, "install", "--legacy-peer-deps"], cwd=str(UI_DIR))
    if not UI_DIST.exists():
        print("[WiZ Studio] Building frontend static bundle for mobile web remote (npm run build)...")
        subprocess.check_call([npm, "run", "build"], cwd=str(UI_DIR))


def _start_uvicorn() -> tuple[threading.Thread, object]:
    import uvicorn

    from wiz_studio.config import AppConfig
    from wiz_studio.server import app

    cfg = AppConfig.load()
    bind_host = "0.0.0.0" if cfg.lan_remote_enabled else "127.0.0.1"
    config = uvicorn.Config(app, host=bind_host, port=8765, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    return thread, server


def main() -> int:
    _ensure_ui_build()
    print("[WiZ Studio] Starting FastAPI + WebSocket backend on port 8765 ...")
    server_thread, server = _start_uvicorn()
    if not _wait_backend():
        print("[WiZ Studio] ERROR: Backend failed to respond on port 8765.", file=sys.stderr)
        return 1

    exit_code = 0
    try:
        if RELEASE_BIN.exists():
            print(f"[WiZ Studio] Launching compiled Tauri binary: {RELEASE_BIN}")
            exit_code = subprocess.call([str(RELEASE_BIN)], cwd=str(UI_DIR))
        else:
            npm = shutil.which("npm")
            if not npm:
                print("[WiZ Studio] ERROR: npm not found on PATH. Install Node.js to launch Tauri UI.", file=sys.stderr)
                return 1
            print("[WiZ Studio] Launching Tauri v2 desktop window...")
            exit_code = subprocess.call([npm, "run", "tauri", "dev"], cwd=str(UI_DIR))
    except KeyboardInterrupt:
        exit_code = 0
    finally:
        print("[WiZ Studio] Shutting down backend cleanly...")
        server.should_exit = True  # type: ignore[attr-defined]
        server_thread.join(timeout=3.0)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
