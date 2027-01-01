# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""Single-command entry point for WiZ Studio v3 (`uv run main.py`).

Delegates to `app.py` to launch the FastAPI/WebSocket backend and Tauri v2 desktop UI.
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
