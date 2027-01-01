# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""Live external Weather & Rain Radar sync via Open-Meteo (zero API key required)."""

from __future__ import annotations

import asyncio
import datetime
import math
import random
import threading
import time
from dataclasses import dataclass
from typing import Callable

import httpx

from .astro_sync import AstroSnapshot, sample_solar_frame
from .color_engine import lerp_rgb_oklab
from .scenes import BulbFrame


@dataclass
class WeatherSnapshot:
    city: str = ""
    lat: float = 41.9028
    lon: float = 12.4964
    temperature_c: float | None = None
    apparent_temp_c: float | None = None
    precipitation_mmh: float = 0.0
    rain_mmh: float = 0.0
    showers_mmh: float = 0.0
    snowfall_cmh: float = 0.0
    cloud_cover_pct: int = 0
    weather_code: int = 0
    wind_speed_kmh: float = 0.0
    updated_at: float = 0.0
    error: str = ""

    @property
    def is_thunderstorm(self) -> bool:
        return 95 <= self.weather_code <= 99

    @property
    def is_rainy(self) -> bool:
        return self.rain_intensity_mmh > 0.05 or self.weather_code in (
            51,
            53,
            55,
            56,
            57,
            61,
            63,
            65,
            66,
            67,
            80,
            81,
            82,
            95,
            96,
            99,
        )

    @property
    def is_snowy(self) -> bool:
        return self.snowfall_cmh > 0.05 or self.weather_code in (71, 73, 75, 77, 85, 86)

    @property
    def rain_intensity_mmh(self) -> float:
        return max(self.precipitation_mmh, self.rain_mmh + self.showers_mmh)

    @property
    def condition_key(self) -> str:
        c = self.weather_code
        if c == 0:
            return "wx_clear"
        if c in (1, 2):
            return "wx_partly_cloudy"
        if c == 3:
            return "wx_overcast"
        if c in (45, 48):
            return "wx_fog"
        if c in (51, 53, 55, 56, 57):
            return "wx_drizzle"
        if c in (61, 63, 65, 66, 67, 80, 81, 82):
            return "wx_rain"
        if c in (71, 73, 75, 77, 85, 86):
            return "wx_snow"
        if 95 <= c <= 99:
            return "wx_storm"
        return "wx_clear"


def _http_get_json(url: str, timeout: float = 8.0) -> dict:
    resp = httpx.get(url, headers={"User-Agent": "WiZStudio/2.0"}, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def geocode_city(city_name: str, lang: str = "it") -> tuple[str, float, float] | None:
    """Resolve city name -> (resolved_name, lat, lon) using Open-Meteo Geocoding API."""
    q = city_name.strip()
    if not q:
        return None
    import urllib.parse

    params = urllib.parse.urlencode({"name": q, "count": 1, "language": lang, "format": "json"})
    url = f"https://geocoding-api.open-meteo.com/v1/search?{params}"
    data = _http_get_json(url)
    results = data.get("results") or []
    if not results:
        return None
    hit = results[0]
    label_parts = [str(hit.get("name", q))]
    if hit.get("admin1"):
        label_parts.append(str(hit["admin1"]))
    if hit.get("country_code"):
        label_parts.append(str(hit["country_code"]))
    return (", ".join(label_parts), float(hit["latitude"]), float(hit["longitude"]))


def fetch_weather_radar(lat: float, lon: float, city: str = "") -> WeatherSnapshot:
    """Fetch current weather + short-range precipitation radar from Open-Meteo."""
    import urllib.parse

    params = urllib.parse.urlencode(
        {
            "latitude": f"{lat:.5f}",
            "longitude": f"{lon:.5f}",
            "current": "temperature_2m,apparent_temperature,precipitation,rain,showers,snowfall,cloud_cover,weather_code,wind_speed_10m",
            "minutely_15": "precipitation",
            "forecast_minutely_15": 4,
            "timezone": "auto",
        }
    )
    url = f"https://api.open-meteo.com/v1/forecast?{params}"
    data = _http_get_json(url)
    cur = data.get("current") or {}
    # Also inspect immediate minutely radar forecast peak so approaching rain registers
    m15 = (data.get("minutely_15") or {}).get("precipitation") or []
    radar_peak = max((float(x) for x in m15[:2] if x is not None), default=0.0)
    precip = max(float(cur.get("precipitation") or 0.0), radar_peak * 0.8)
    return WeatherSnapshot(
        city=city,
        lat=lat,
        lon=lon,
        temperature_c=float(cur["temperature_2m"]) if cur.get("temperature_2m") is not None else None,
        apparent_temp_c=float(cur["apparent_temperature"])
        if cur.get("apparent_temperature") is not None
        else (float(cur["temperature_2m"]) if cur.get("temperature_2m") is not None else None),
        precipitation_mmh=round(precip, 2),
        rain_mmh=float(cur.get("rain") or 0.0),
        showers_mmh=float(cur.get("showers") or 0.0),
        snowfall_cmh=float(cur.get("snowfall") or 0.0),
        cloud_cover_pct=int(cur.get("cloud_cover") or 0),
        weather_code=int(cur.get("weather_code") or 0),
        wind_speed_kmh=float(cur.get("wind_speed_10m") or 0.0),
        updated_at=time.time(),
    )


# Calibrated outdoor temperature color stops (°C -> sRGB): Blue -> Green -> Red, warm/red right above 25°C
_TEMP_COLOR_STOPS: list[tuple[float, tuple[int, int, int]]] = [
    (-5.0, (12, 52, 235)),  # Freddo / Gelo (≤5°C): Deep Royal Blue
    (5.0, (18, 78, 248)),  # Freddo / Gelo upper: Royal Blue
    (6.0, (14, 152, 245)),  # Fresco (6–13°C): Crisp Cyan-Blue
    (10.0, (16, 198, 224)),  # Fresco mid: Bright Cyan
    (13.0, (20, 212, 178)),  # Fresco upper: Teal
    (14.0, (22, 214, 108)),  # Mite / Ideale (14–21°C): Vibrant Emerald Green
    (18.0, (34, 222, 92)),  # Ideale peak: Pure Emerald Green
    (21.0, (78, 226, 78)),  # Mite upper: Lush Green
    (22.0, (168, 228, 46)),  # Tiepido (22–25°C): Warm Lime-Yellow
    (24.0, (238, 206, 38)),  # Tiepido: Golden Yellow
    (25.0, (255, 178, 32)),  # 25°C threshold: Warm Amber
    (26.0, (255, 106, 24)),  # Caldo (>25–30°C): Rich Orange-Red right above 25°C
    (30.0, (242, 58, 24)),  # Caldo upper: Fiery Red-Orange
    (31.0, (218, 24, 34)),  # Caldo Intenso (>30°C): Deep Crimson Red
    (40.0, (176, 12, 32)),  # Caldo Intenso max: Deep Crimson
]


def temp_c_to_rgb(temp_c: float) -> tuple[int, int, int]:
    """Smoothly map outdoor temperature (°C) to calibrated RGB in OKLab space."""
    tc = float(temp_c)
    if tc <= _TEMP_COLOR_STOPS[0][0]:
        return _TEMP_COLOR_STOPS[0][1]
    if tc >= _TEMP_COLOR_STOPS[-1][0]:
        return _TEMP_COLOR_STOPS[-1][1]
    for (t0, c0), (t1, c1) in zip(_TEMP_COLOR_STOPS, _TEMP_COLOR_STOPS[1:]):
        if t0 <= tc <= t1:
            frac = (tc - t0) / max(1e-6, (t1 - t0))
            return lerp_rgb_oklab(c0, c1, frac)
    return _TEMP_COLOR_STOPS[-1][1]


def sample_simulated_apparent_temp(real_temp_c: float) -> float:
    """Derive a realistic perceived (feels-like) offset when previewing simulated temperature."""
    if real_temp_c >= 27.0:
        return round(real_temp_c + 1.5, 1)
    if real_temp_c <= 12.0:
        return round(real_temp_c - 1.4, 1)
    return round(real_temp_c - 0.5, 1)


class WeatherSyncService:
    """Background polling service for Open-Meteo weather & precipitation radar."""

    POLL_INTERVAL_S = 600.0  # 10 minutes

    def __init__(self, on_update: Callable[[WeatherSnapshot], None]) -> None:
        self._on_update = on_update
        self.snapshot = WeatherSnapshot()
        self._lock = threading.Lock()
        self._rng = random.Random(909)
        self._next_bolt_t = 4.0
        self._bolt_start_t = -10.0
        self._bolt_side = 0
        self.last_refresh_mono = 0.0
        self.last_refresh_hhmm = ""

    def refresh_sync(self, lat: float, lon: float, city: str = "") -> WeatherSnapshot:
        """Fetch weather synchronously (safe to run via asyncio.to_thread)."""
        try:
            snap = fetch_weather_radar(lat, lon, city=city)
        except Exception as exc:
            snap = WeatherSnapshot(city=city, lat=lat, lon=lon, error=str(exc), updated_at=time.time())
        with self._lock:
            self.snapshot = snap
            self.last_refresh_mono = time.monotonic()
            if not snap.error:
                self.last_refresh_hhmm = datetime.datetime.now().strftime("%H:%M")
        self._on_update(snap)
        return snap

    def refresh_async(self, lat: float, lon: float, city: str = "") -> None:
        threading.Thread(target=self.refresh_sync, args=(lat, lon, city), daemon=True).start()

    async def run_periodic_loop(
        self,
        get_interval_min: Callable[[], int],
        get_params: Callable[[], tuple[float, float, str]],
        is_running: Callable[[], bool],
    ) -> None:
        """Resilient asyncio periodic weather & radar poller (runs even when minimized to tray)."""
        while is_running():
            try:
                mins = int(get_interval_min())
                if mins > 0:
                    elapsed = time.monotonic() - self.last_refresh_mono
                    if self.last_refresh_mono <= 0.0 or elapsed >= (mins * 60.0):
                        lat, lon, city = get_params()
                        await asyncio.to_thread(self.refresh_sync, lat, lon, city)
                await asyncio.sleep(2.0)
            except asyncio.CancelledError:
                return
            except Exception:
                await asyncio.sleep(10.0)

    def geocode_and_refresh_async(
        self,
        city_name: str,
        lang: str,
        on_geocoded: Callable[[str, float, float], None],
    ) -> None:
        def _job() -> None:
            try:
                res = geocode_city(city_name, lang=lang)
                if res is None:
                    snap = WeatherSnapshot(city=city_name, error="City not found", updated_at=time.time())
                    self._on_update(snap)
                    return
                label, lat, lon = res
                on_geocoded(label, lat, lon)
                snap = fetch_weather_radar(lat, lon, city=label)
                with self._lock:
                    self.snapshot = snap
                self._on_update(snap)
            except Exception as exc:
                snap = WeatherSnapshot(city=city_name, error=str(exc), updated_at=time.time())
                self._on_update(snap)

        threading.Thread(target=_job, daemon=True).start()

    def sample_weather_frame(self, t: float) -> BulbFrame:
        with self._lock:
            w = self.snapshot

        if w.is_thunderstorm:
            return self._sample_storm(t)
        if w.is_rainy:
            return self._sample_rain_radar(w, t)
        if w.is_snowy:
            l_p = 0.5 + 0.5 * math.sin(t * 0.45)
            r_p = 0.5 + 0.5 * math.sin(t * 0.45 + 2.1)
            return BulbFrame(
                lerp_rgb_oklab((165, 200, 255), (242, 248, 255), l_p),
                int(round(56 + 22 * l_p)),
                lerp_rgb_oklab((165, 200, 255), (242, 248, 255), r_p),
                int(round(56 + 22 * r_p)),
            )
        if w.cloud_cover_pct >= 65:
            # Overcast silver-blue clouds drifting gently between L & R
            l_c = 0.5 + 0.5 * math.sin(t * 0.25)
            r_c = 0.5 + 0.5 * math.sin(t * 0.25 + 1.9)
            return BulbFrame(
                lerp_rgb_oklab((135, 162, 198), (218, 226, 238), l_c),
                int(round(58 + 18 * l_c)),
                lerp_rgb_oklab((135, 162, 198), (218, 226, 238), r_c),
                int(round(58 + 18 * r_c)),
            )
        if w.cloud_cover_pct >= 25:
            # Partly cloudy sky-blue + sunlit silver
            l_c = 0.5 + 0.5 * math.sin(t * 0.22)
            r_c = 0.5 + 0.5 * math.sin(t * 0.22 + 2.4)
            return BulbFrame(
                lerp_rgb_oklab((115, 182, 255), (248, 246, 240), l_c * 0.65),
                int(round(74 + 16 * l_c)),
                lerp_rgb_oklab((115, 182, 255), (248, 246, 240), r_c * 0.65),
                int(round(74 + 16 * r_c)),
            )
        # Clear sky calibrated daylight
        return BulbFrame((200, 228, 255), 88, (218, 236, 255), 88)

    def sample_radar_frame(self, t: float) -> BulbFrame:
        with self._lock:
            w = self.snapshot
        return self._sample_rain_radar(w, t)

    def sample_temperature_frame(self, t: float, sim_temp_c: float | None = None) -> BulbFrame:
        """Left bulb = real temp (temperature_2m); Right bulb = apparent temp (apparent_temperature)."""
        with self._lock:
            w = self.snapshot
        if sim_temp_c is not None:
            real_t = float(sim_temp_c)
            apparent_t = sample_simulated_apparent_temp(real_t)
        elif w.temperature_c is not None:
            real_t = w.temperature_c
            apparent_t = w.apparent_temp_c if w.apparent_temp_c is not None else real_t
        else:
            real_t = 20.0
            apparent_t = 19.5

        base_l = temp_c_to_rgb(real_t)
        base_r = temp_c_to_rgb(apparent_t)
        # Gentle slow breathing wave slightly phase-shifted between Left and Right
        breath_l = 0.5 + 0.5 * math.sin(t * 0.55)
        breath_r = 0.5 + 0.5 * math.sin(t * 0.55 + 1.15)
        l_dim = int(round(62 + 28 * breath_l))
        r_dim = int(round(62 + 28 * breath_r))
        return BulbFrame(base_l, l_dim, base_r, r_dim)

    def sample_combined_frame(self, astro: AstroSnapshot, t: float) -> BulbFrame:
        with self._lock:
            w = self.snapshot
        sky = sample_solar_frame(astro, t)
        if w.is_thunderstorm:
            st = self._sample_storm(t)
            return BulbFrame(
                lerp_rgb_oklab(sky.left_rgb, st.left_rgb, 0.78),
                max(35, st.left_dimming),
                lerp_rgb_oklab(sky.right_rgb, st.right_rgb, 0.78),
                max(35, st.right_dimming),
            )
        if w.is_rainy:
            rain = self._sample_rain_radar(w, t)
            mix = min(0.85, 0.38 + 0.12 * w.rain_intensity_mmh)
            return BulbFrame(
                lerp_rgb_oklab(sky.left_rgb, rain.left_rgb, mix),
                int(round(sky.left_dimming * (1 - mix * 0.3) + rain.left_dimming * mix * 0.3)),
                lerp_rgb_oklab(sky.right_rgb, rain.right_rgb, mix),
                int(round(sky.right_dimming * (1 - mix * 0.3) + rain.right_dimming * mix * 0.3)),
            )
        if w.cloud_cover_pct >= 50:
            over = self.sample_weather_frame(t)
            c_mix = (w.cloud_cover_pct - 30.0) / 100.0
            return BulbFrame(
                lerp_rgb_oklab(sky.left_rgb, over.left_rgb, min(0.65, c_mix)),
                sky.left_dimming,
                lerp_rgb_oklab(sky.right_rgb, over.right_rgb, min(0.65, c_mix)),
                sky.right_dimming,
            )
        return sky

    def _sample_rain_radar(self, w: WeatherSnapshot, t: float) -> BulbFrame:
        mmh = w.rain_intensity_mmh
        # Light drizzle: slow gentle ripples; heavy radar rain: fast deep cyan pulses
        speed = 0.65 + min(3.2, mmh * 0.45)
        depth = min(1.0, 0.30 + mmh * 0.14)
        l_pulse = math.pow(0.5 + 0.5 * math.sin(t * speed), 2.2)
        r_pulse = math.pow(0.5 + 0.5 * math.sin(t * speed + 2.3), 2.2)
        base = (16, 46, 128)
        drop = (0, 212, 255)
        l_rgb = lerp_rgb_oklab(base, drop, l_pulse * depth)
        r_rgb = lerp_rgb_oklab(base, drop, r_pulse * depth)
        l_dim = int(round(35 + 62 * l_pulse * min(1.0, 0.45 + mmh * 0.12)))
        r_dim = int(round(35 + 62 * r_pulse * min(1.0, 0.45 + mmh * 0.12)))
        return BulbFrame(l_rgb, l_dim, r_rgb, r_dim)

    def _sample_storm(self, t: float) -> BulbFrame:
        if t >= self._next_bolt_t:
            self._bolt_start_t = t
            self._bolt_side = self._rng.choice([0, 1])
            self._next_bolt_t = t + self._rng.uniform(2.5, 6.8)
        l_rgb = (14, 30, 88)
        r_rgb = (18, 36, 98)
        l_dim, r_dim = 36, 36
        dt = t - self._bolt_start_t
        if 0.0 <= dt < 0.7:
            env = math.exp(-((dt - 0.04) ** 2) / 0.0024) + 0.7 * math.exp(-((dt - 0.20) ** 2) / 0.004)
            env = min(1.0, env)
            if self._bolt_side == 0:
                l_rgb = lerp_rgb_oklab(l_rgb, (212, 232, 255), env)
                l_dim = int(round(36 + 64 * env))
            else:
                r_rgb = lerp_rgb_oklab(r_rgb, (212, 232, 255), env)
                r_dim = int(round(36 + 64 * env))
        return BulbFrame(l_rgb, l_dim, r_rgb, r_dim)
