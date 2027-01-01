# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""Timer & Scheduled Scenes engine with WiZ A60 E27 (929003601024) smooth fading."""

from __future__ import annotations

import datetime
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from .color_engine import kelvin_to_rgb255, lerp_rgb_oklab

DAY_LABELS_IT = ["Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom"]
DAY_LABELS_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Follow-up actions supported by Scene Duration Timer & Daily Schedule
ACTION_OPTIONS: list[tuple[str, str, str]] = [
    ("relax_2200", "Luce Normale Relax (2200K, 45%)", "Normal Light Relax (2200K, 45%)"),
    ("night_1", "Luce Notturna (1% visivo, 2200K)", "Nightlight (1% visual, 2200K)"),
    ("off", "Spegni Luci", "Turn Lights Off"),
    ("release", "Rilascia Controllo a WiZ", "Release Control to WiZ"),
]

SCHEDULE_ACTION_OPTIONS: list[tuple[str, str, str]] = [
    ("sunrise_alarm", "Alba Graduale (Alba Alpina, 15m)", "Sunrise Wake-Up (Alpine Dawn, 15m)"),
    ("scene:tramonto_golfo", "Scena: Tramonto sul Golfo", "Scene: Gulf Sunset"),
    ("scene:aurora", "Scena: Onda Aurora Boreale", "Scene: Boreal Aurora Wave"),
    ("scene:circadian", "Scena: Ciclo Solare Naturale", "Scene: Natural Solar Cycle"),
    ("relax_2200", "Luce Normale Relax (2200K, 45%)", "Normal Light Relax (2200K, 45%)"),
    ("night_1", "Luce Notturna (1% visivo, 2200K)", "Nightlight (1% visual, 2200K)"),
    ("off", "Spegni Luci", "Turn Lights Off"),
    ("release", "Rilascia Controllo a WiZ", "Release Control to WiZ"),
]


def format_mmss(seconds: float) -> str:
    s = max(0, int(round(seconds)))
    return f"{s // 60:02d}:{s % 60:02d}"


@dataclass
class SleepFadeState:
    active: bool
    remaining_s: float
    progress_frac: float  # 0.0 -> 1.0 over total timer
    dim_scale: float  # 1.0 -> 0.01 (smooth 1% nightlight emulation)
    warm_blend: float  # 0.0 -> 1.0 (warms toward 2200K in final 5 min)
    finished: bool


class SleepFadeTimer:
    """Sleep Fade-Out Timer warming and dimming smoothly down to 2200K / 1% visual before OFF."""

    FINAL_FADE_S = 300.0  # Final 5 minutes

    def __init__(self) -> None:
        self._start_t = 0.0
        self._duration_s = 0.0
        self.active = False
        self.duration_minutes = 15

    def start(self, minutes: float) -> None:
        self.duration_minutes = max(1, int(round(minutes)))
        self._start_t = time.monotonic()
        self._duration_s = max(5.0, float(minutes) * 60.0)
        self.active = True

    def cancel(self) -> None:
        self.active = False

    def remaining_seconds(self) -> float:
        if not self.active:
            return 0.0
        return max(0.0, self._duration_s - (time.monotonic() - self._start_t))

    def step(self) -> SleepFadeState:
        if not self.active:
            return SleepFadeState(False, 0.0, 0.0, 1.0, 0.0, False)

        elapsed = time.monotonic() - self._start_t
        rem = max(0.0, self._duration_s - elapsed)
        frac = max(0.0, min(1.0, elapsed / self._duration_s))

        if rem <= 0.0:
            self.active = False
            return SleepFadeState(False, 0.0, 1.0, 0.0, 1.0, True)

        # Warm and dim smoothly over final 5 min (or full duration if < 5 min)
        fade_win = min(self.FINAL_FADE_S, self._duration_s)
        if rem <= fade_win:
            u = 1.0 - (rem / fade_win)  # 0.0 -> 1.0 during final fade window
            # Smoothstep ease-out down to 1% visual floor (0.01)
            smooth = u * u * (3.0 - 2.0 * u)
            dim_scale = max(0.01, 1.0 - 0.99 * smooth)
            warm_blend = smooth
        else:
            dim_scale = 1.0
            warm_blend = 0.0

        return SleepFadeState(True, rem, frac, dim_scale, warm_blend, False)


class SceneDurationTimer:
    """Runs active mode/scene for a set duration, then triggers a chosen follow-up action."""

    def __init__(self) -> None:
        self._start_t = 0.0
        self._duration_s = 0.0
        self.active = False
        self.action = "relax_2200"

    def start(self, minutes: float, action: str) -> None:
        self._start_t = time.monotonic()
        self._duration_s = max(5.0, float(minutes) * 60.0)
        self.action = action
        self.active = True

    def cancel(self) -> None:
        self.active = False

    def poll(self) -> tuple[bool, float, str]:
        """Return (triggered_now, remaining_seconds, action_id)."""
        if not self.active:
            return (False, 0.0, self.action)
        rem = max(0.0, self._duration_s - (time.monotonic() - self._start_t))
        if rem <= 0.0:
            self.active = False
            return (True, 0.0, self.action)
        return (False, rem, self.action)


class SunriseWakeRamp:
    """Gradual wake-up ramp from 2200K / dimming 10 up to calibrated daylight."""

    def __init__(self) -> None:
        self._start_t = 0.0
        self._duration_s = 900.0
        self.active = False

    def start(self, fade_minutes: float = 15.0) -> None:
        self._start_t = time.monotonic()
        self._duration_s = max(10.0, float(fade_minutes) * 60.0)
        self.active = True

    def cancel(self) -> None:
        self.active = False

    def sample(self) -> tuple[tuple[int, int, int], int, int, float]:
        """Return (rgb, visual_dim_10_to_100, target_kelvin_2200_to_5600, remaining_s)."""
        if not self.active:
            rgb = kelvin_to_rgb255(5600)
            return rgb, 100, 5600, 0.0
        elapsed = time.monotonic() - self._start_t
        rem = max(0.0, self._duration_s - elapsed)
        u = max(0.0, min(1.0, elapsed / self._duration_s))
        smooth = u * u * (3.0 - 2.0 * u)
        kelvin = int(round(2200 + smooth * (5600 - 2200)))
        dim = int(round(10 + smooth * 90))
        rgb = lerp_rgb_oklab(kelvin_to_rgb255(2200), kelvin_to_rgb255(5600), smooth)
        if rem <= 0.0:
            self.active = False
        return rgb, max(10, min(100, dim)), max(2200, min(6500, kelvin)), rem


@dataclass
class ScheduleRule:
    rule_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    name: str = "Nuova Regola"
    time_hhmm: str = "07:30"
    days: list[int] = field(default_factory=lambda: [0, 1, 2, 3, 4, 5, 6])  # 0=Mon..6=Sun
    action: str = "sunrise_alarm"
    fade_minutes: int = 15
    enabled: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ScheduleRule:
        days_raw = data.get("days", [0, 1, 2, 3, 4, 5, 6])
        days = sorted({int(d) for d in days_raw if 0 <= int(d) <= 6})
        return cls(
            rule_id=str(data.get("rule_id") or uuid.uuid4().hex[:8]),
            name=str(data.get("name", "Regola")),
            time_hhmm=str(data.get("time_hhmm", "07:30")),
            days=days,
            action=str(data.get("action", "relax_2200")),
            fade_minutes=max(1, min(60, int(data.get("fade_minutes", 15)))),
            enabled=bool(data.get("enabled", False)),
        )


def default_schedule_rules() -> list[dict[str, Any]]:
    return [
        ScheduleRule(
            rule_id="default_wake",
            name="Alba Alpina Sveglia",
            time_hhmm="07:30",
            days=[0, 1, 2, 3, 4],
            action="sunrise_alarm",
            fade_minutes=15,
            enabled=False,
        ).to_dict(),
        ScheduleRule(
            rule_id="default_evening",
            name="Tramonto Serale",
            time_hhmm="19:00",
            days=[0, 1, 2, 3, 4, 5, 6],
            action="scene:tramonto_golfo",
            fade_minutes=5,
            enabled=False,
        ).to_dict(),
        ScheduleRule(
            rule_id="default_night",
            name="Luce Notturna",
            time_hhmm="23:30",
            days=[0, 1, 2, 3, 4, 5, 6],
            action="night_1",
            fade_minutes=5,
            enabled=False,
        ).to_dict(),
    ]


class DailyScheduler:
    """Evaluates saved time-of-day rules once per matching minute."""

    def __init__(self) -> None:
        self._fired_keys: set[tuple[str, str, str]] = set()

    def poll(
        self,
        rules: list[ScheduleRule],
        now: datetime.datetime | None = None,
    ) -> list[ScheduleRule]:
        dt = now or datetime.datetime.now().astimezone()
        day_idx = dt.weekday()  # 0=Mon..6=Sun
        hhmm = dt.strftime("%H:%M")
        date_iso = dt.strftime("%Y-%m-%d")

        # Prune stale keys from previous days
        if len(self._fired_keys) > 64:
            self._fired_keys = {k for k in self._fired_keys if k[1] == date_iso}

        due: list[ScheduleRule] = []
        for rule in rules:
            if not rule.enabled:
                continue
            if day_idx not in rule.days:
                continue
            if rule.time_hhmm.strip() != hhmm:
                continue
            key = (rule.rule_id, date_iso, hhmm)
            if key in self._fired_keys:
                continue
            self._fired_keys.add(key)
            due.append(rule)
        return due
