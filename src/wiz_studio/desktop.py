# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""Desktop integration: global hotkeys, auto-scene process watcher, sleep fade timer, startup toggle."""

from __future__ import annotations

import sys
import threading
import time
from typing import Callable

import psutil

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes
    import winreg


class GlobalHotkeyManager:
    """Windows RegisterHotKey listener running in a lightweight daemon thread.

    Hotkeys:
      - Ctrl+Alt+S -> Screen Sync
      - Ctrl+Alt+M -> Music Sync
      - Ctrl+Alt+O -> Toggle Power
    """

    MOD_ALT = 0x0001
    MOD_CONTROL = 0x0002
    MOD_NOREPEAT = 0x4000
    WM_HOTKEY = 0x0312
    WM_QUIT = 0x0012

    ID_SCREEN = 101
    ID_MUSIC = 102
    ID_POWER = 103

    def __init__(self, on_action: Callable[[str], None]) -> None:
        self._on_action = on_action
        self._thread: threading.Thread | None = None
        self._thread_id: int = 0
        self._running = False
        self.registered: dict[str, bool] = {}

    def start(self) -> None:
        if sys.platform != "win32" or self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        if sys.platform == "win32" and self._thread_id:
            try:
                ctypes.windll.user32.PostThreadMessageW(self._thread_id, self.WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None

    def _loop(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = int(kernel32.GetCurrentThreadId())
        mods = self.MOD_CONTROL | self.MOD_ALT | self.MOD_NOREPEAT

        self.registered["Ctrl+Alt+S"] = bool(user32.RegisterHotKey(None, self.ID_SCREEN, mods, ord("S")))
        self.registered["Ctrl+Alt+M"] = bool(user32.RegisterHotKey(None, self.ID_MUSIC, mods, ord("M")))
        self.registered["Ctrl+Alt+O"] = bool(user32.RegisterHotKey(None, self.ID_POWER, mods, ord("O")))

        msg = wintypes.MSG()
        try:
            while self._running:
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0:
                    break
                if msg.message == self.WM_HOTKEY:
                    hid = int(msg.wParam)
                    if hid == self.ID_SCREEN:
                        self._on_action("screen")
                    elif hid == self.ID_MUSIC:
                        self._on_action("audio")
                    elif hid == self.ID_POWER:
                        self._on_action("power")
        finally:
            for hid in (self.ID_SCREEN, self.ID_MUSIC, self.ID_POWER):
                try:
                    user32.UnregisterHotKey(None, hid)
                except Exception:
                    pass


class AutoSceneWatcher:
    """Checks running processes for configured .exe triggers."""

    def __init__(self) -> None:
        self._active_trigger: str | None = None
        self._last_check = 0.0

    def poll(self, enabled: bool, process_list: list[str]) -> tuple[str | None, str | None]:
        """Returns (event, exe_name) where event is 'enter', 'exit', or None."""
        if not enabled:
            if self._active_trigger is not None:
                old = self._active_trigger
                self._active_trigger = None
                return ("exit", old)
            return (None, None)

        now = time.monotonic()
        if (now - self._last_check) < 2.0:
            return (None, None)
        self._last_check = now

        targets = {p.strip().lower() for p in process_list if p.strip()}
        if not targets:
            return (None, None)

        matched: str | None = None
        for proc in psutil.process_iter(["name"]):
            try:
                name = (proc.info.get("name") or "").lower()
                if name in targets:
                    matched = name
                    break
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        if matched is not None and self._active_trigger is None:
            self._active_trigger = matched
            return ("enter", matched)
        if matched is None and self._active_trigger is not None:
            old = self._active_trigger
            self._active_trigger = None
            return ("exit", old)
        return (None, None)


class SleepFadeTimer:
    """Gentle circadian fade-out timer dimming bulbs smoothly toward warm amber then OFF."""

    def __init__(self) -> None:
        self._start_t = 0.0
        self._duration_s = 0.0
        self.active = False

    def start(self, minutes: float) -> None:
        self._start_t = time.monotonic()
        self._duration_s = max(5.0, float(minutes) * 60.0)
        self.active = True

    def cancel(self) -> None:
        self.active = False

    def progress(self) -> tuple[float, float]:
        """Returns (fraction_done 0..1, remaining_seconds). Marks inactive when done."""
        if not self.active:
            return (0.0, 0.0)
        elapsed = time.monotonic() - self._start_t
        frac = max(0.0, min(1.0, elapsed / self._duration_s))
        rem = max(0.0, self._duration_s - elapsed)
        if frac >= 1.0:
            self.active = False
        return (frac, rem)


_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_APP_NAME = "WiZStudio"


def get_start_with_windows() -> bool:
    if sys.platform != "win32":
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, _APP_NAME)
            return True
    except OSError:
        return False


def set_start_with_windows(enabled: bool) -> bool:
    if sys.platform != "win32":
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                if getattr(sys, "frozen", False):
                    cmd = f'"{sys.executable}"'
                else:
                    cmd = f'"{sys.executable}" -m wiz_studio.app'
                winreg.SetValueEx(key, _APP_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, _APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
