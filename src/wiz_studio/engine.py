# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""Pure-Python backend coordinator for WiZ Studio v3 (FastAPI + WebSocket + Tauri v2)."""

from __future__ import annotations

import asyncio
import datetime
import math
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from .astro_sync import AstroSnapshot, compute_astro_snapshot
from .audio_sync import MUSIC_PALETTE_LABELS, MUSIC_PALETTES, AudioSyncEngine, list_audio_devices
from .color_engine import (
    GLASS_PRESETS,
    GlassColorEngine,
    WizA60Curve,
    blend_higher_chroma_rgb,
    boost_oklab_vibrancy,
    hex_to_rgb01,
    kelvin_to_rgb255,
    lerp_rgb_oklab,
    rgb255_to_hex,
    soft_knee_dimming,
)
from .config import AppConfig, GlassProfile
from .i18n import NORMAL_LIGHT_PRESETS
from .network import WIZ_A60_SPEC_BADGE, BulbTelemetry, DiscoveredBulb, WizUDPClient
from .presence_sense import (
    PresenceSenseEngine,
    get_windows_idle_seconds,
    is_windows_fullscreen,
    probe_pc_wifi_rssi,
    probe_phone_multi_protocol,
    scan_wifi_devices,
)
from .scenes import SCENE_CATALOG, BulbFrame, SceneEngine, apply_fixture_mode, make_normal_light_frame
from .screen_sync import ScreenSyncEngine, get_cached_webcams, list_monitors, list_webcams
from .timer_scheduler import (
    ACTION_OPTIONS,
    SCHEDULE_ACTION_OPTIONS,
    DailyScheduler,
    SceneDurationTimer,
    ScheduleRule,
    SleepFadeTimer,
    SunriseWakeRamp,
    default_schedule_rules,
    format_mmss,
)
from .weather_sync import WeatherSnapshot, WeatherSyncService

# Gradient swatch pairs for all 36 scene cards (left_hex, right_hex)
SCENE_GRADIENTS: dict[str, tuple[str, str]] = {
    "aurora": ("#10B981", "#8B5CF6"),
    "campfire": ("#DC2626", "#F59E0B"),
    "thunderstorm": ("#1E3A8A", "#93C5FD"),
    "tramonto_golfo": ("#FB923C", "#3730A3"),
    "marea_oceanica": ("#0D9488", "#0284C7"),
    "vento_pini": ("#16A34A", "#CA8A04"),
    "alba_alpina": ("#FDBA74", "#60A5FA"),
    "deserto_stellato": ("#1E1B4B", "#EA580C"),
    "cyberpunk": ("#EC4899", "#06B6D4"),
    "synthwave_outrun": ("#7C3AED", "#F43F5E"),
    "matrix_rain": ("#065F46", "#22C55E"),
    "warp_reactor": ("#1D4ED8", "#38BDF8"),
    "solar_flare": ("#B91C1C", "#FBBF24"),
    "portal_duo": ("#0EA5E9", "#F97316"),
    "deep_nebula": ("#7E22CE", "#06B6D4"),
    "antique_candle": ("#B45309", "#F59E0B"),
    "midnight_lofi": ("#6366F1", "#EC4899"),
    "rain_tokyo": ("#334155", "#F59E0B"),
    "focus_studio": ("#E2E8F0", "#93C5FD"),
    "salt_lamp": ("#EA580C", "#FB7185"),
    "spa_breathing": ("#0284C7", "#5EEAD4"),
    "nordic_dusk": ("#6366F1", "#93C5FD"),
    "neon_pingpong": ("#06B6D4", "#EC4899"),
    "oklab_rainbow": ("#F43F5E", "#22C55E"),
    "disco_stereo": ("#D946EF", "#FACC15"),
    "lava_lamp": ("#EC4899", "#F97316"),
    "laser_sweep": ("#10B981", "#0EA5E9"),
    "fireworks": ("#1E293B", "#F43F5E"),
    "synth_wave": ("#3B82F6", "#A855F7"),
    "live_weather": ("#60A5FA", "#E2E8F0"),
    "live_radar": ("#1D4ED8", "#06B6D4"),
    "circadian": ("#F59E0B", "#93C5FD"),
    "lunar_cycle": ("#312E81", "#CBD5E1"),
    "twilight_sky": ("#F97316", "#4338CA"),
    "combined_env": ("#0284C7", "#F59E0B"),
    "live_temperature": ("#38BDF8", "#F97316"),
    "static_white_4500": ("#FFF4E6", "#F8FAFC"),
    "static_cobalt": ("#0038FF", "#1D4ED8"),
    "static_cyan": ("#00E5FF", "#06B6D4"),
    "static_emerald": ("#00D858", "#10B981"),
    "static_amber": ("#FFB000", "#F59E0B"),
    "static_sunset_red": ("#FF3B1F", "#EF4444"),
    "static_magenta": ("#FF00A8", "#EC4899"),
    "static_amethyst": ("#8A2BFF", "#7C3AED"),
    "static_duo_contrast": ("#FF00A8", "#00E5FF"),
    "static_duo_sunset": ("#FFB000", "#7C2AE8"),
}


class VideoAudioFusion:
    """Soft-knee headroom, deep 10% beat valleys, and musical breathing for video_audio mode.

    Video controls Hue & Saturation (via Regia Adattiva); Audio directly drives Dimming:
    - Beats / Drops / Groove: locks onto the BPM beat envelope (10% valley -> target_cap,
      with soft-knee dynamic boost up to +18% above target_cap on heavy bass/DROP hits,
      clamped safely at 100), decaying smoothly along 60000 / bpm.
    - Breakdown / Quiet Vocals: smooth ~0.35 Hz organic musical breath + vocal RMS
      oscillating gently between 12% and 75% of target_cap.
    """

    ATTACK_TAU_S = 0.040
    DEFAULT_HEADROOM_PCT = 18.0
    BREATH_HZ = 0.35

    def __init__(self) -> None:
        self._env_l = 0.0
        self._env_r = 0.0
        self._flash_env = 0.0
        self._last_t = 0.0

    def reset(self) -> None:
        self._env_l = 0.0
        self._env_r = 0.0
        self._flash_env = 0.0
        self._last_t = 0.0

    @staticmethod
    def _step_envelope(
        current: float,
        target: float,
        dt: float,
        *,
        release_tau_s: float = 0.180,
        snap_up: bool = False,
    ) -> float:
        t = max(0.0, min(1.0, target))
        if t >= current:
            if snap_up:
                return t
            alpha = 1.0 - math.exp(-dt / VideoAudioFusion.ATTACK_TAU_S)
            return current + (t - current) * alpha
        tau = max(0.08, min(0.60, float(release_tau_s)))
        alpha = 1.0 - math.exp(-dt / tau)
        return current + (t - current) * alpha

    @staticmethod
    def _map_beat_dim(
        energy: float,
        video_dim: float,
        balance: float,
        target_cap: float,
    ) -> float:
        """Map beat-envelope energy to 10% deep valley -> target_cap (blended with video if bal < 0.5)."""
        bal = max(0.0, min(1.0, float(balance)))
        e = max(0.0, min(1.0, float(energy)))
        cap = max(10.0, min(100.0, float(target_cap)))
        floor_d = 10.0
        # Slight power curve gives deep valleys between kicks while snapping crisp on hits
        audio_dim = floor_d + (cap - floor_d) * math.pow(e, 1.12)
        if bal < 0.5:
            t_mix = bal / 0.5
            v_clamped = max(floor_d, min(cap, float(video_dim)))
            return v_clamped * (1.0 - t_mix) + audio_dim * t_mix
        return audio_dim

    def fuse(
        self,
        screen_frame: BulbFrame,
        *,
        left_audio_energy: float,
        right_audio_energy: float,
        beat_active: bool,
        drop_impact: bool,
        balance: float,
        beat_boost: float,
        backlight_mode: bool,
        fixture_mode: str,
        target_cap: int = 85,
        bpm: float = 120.0,
        song_state: str = "groove",
        snare_active: bool = False,
        bass_energy: float = 0.0,
        soft_knee_boost_pct: float = DEFAULT_HEADROOM_PCT,
        genre_tag: str = "pop",
        speech_confidence: float = 0.0,
        dialogue_protected: bool = False,
        axis_percussive: float = 0.0,
        axis_harmonic: float = 0.0,
        axis_subbass: float = 0.0,
        auto_genre: bool = True,
        is_silent: bool = False,
        now: float | None = None,
    ) -> BulbFrame:
        now = time.monotonic() if now is None else now
        dt = max(0.005, min(0.25, now - self._last_t)) if self._last_t > 0.0 else 0.030
        self._last_t = now

        # Silence fallback: pure steady Video Screen Sync with zero audio breathing or beat flicker
        if is_silent:
            self._env_l = 0.0
            self._env_r = 0.0
            self._flash_env = 0.0
            if fixture_mode == "unified":
                merged_rgb = blend_higher_chroma_rgb(screen_frame.left_rgb, screen_frame.right_rgb)
                peak_d = max(screen_frame.left_dimming, screen_frame.right_dimming)
                return BulbFrame(merged_rgb, peak_d, merged_rgb, peak_d)
            return screen_frame

        # Nominal ceiling: Backlight Immersivo sits at 38% (or lower if user cap < 38)
        nom_cap = (
            float(min(38, max(10, int(target_cap)))) if backlight_mode else float(max(10, min(100, int(target_cap))))
        )
        knee_pct = max(0.0, float(soft_knee_boost_pct))

        # Tempo-locked decay along 60000 / bpm
        beat_period_s = 60.0 / max(65.0, min(185.0, float(bpm)))
        release_tau_s = max(0.11, min(0.45, beat_period_s * 0.34))

        hit = bool(beat_active or drop_impact or snare_active)
        heavy_hit = bool(drop_impact or (beat_active and float(bass_energy) >= 0.65))
        e_l_raw = 1.0 if (drop_impact or beat_active) else max(0.0, min(1.0, float(left_audio_energy)))
        e_r_raw = 1.0 if (drop_impact or snare_active) else max(0.0, min(1.0, float(right_audio_energy)))

        if fixture_mode == "unified":
            peak_e = max(e_l_raw, e_r_raw)
            self._env_l = self._step_envelope(self._env_l, peak_e, dt, release_tau_s=release_tau_s, snap_up=hit)
            self._env_r = self._env_l
            base_l_rgb = blend_higher_chroma_rgb(screen_frame.left_rgb, screen_frame.right_rgb)
            base_r_rgb = base_l_rgb
            base_l_dim = float(max(screen_frame.left_dimming, screen_frame.right_dimming))
            base_r_dim = base_l_dim
        else:
            self._env_l = self._step_envelope(self._env_l, e_l_raw, dt, release_tau_s=release_tau_s, snap_up=hit)
            self._env_r = self._step_envelope(self._env_r, e_r_raw, dt, release_tau_s=release_tau_s, snap_up=hit)
            base_l_rgb = screen_frame.left_rgb
            base_r_rgb = screen_frame.right_rgb
            base_l_dim = float(screen_frame.left_dimming)
            base_r_dim = float(screen_frame.right_dimming)

        # Boost / heavy impact flash envelope (decays smoothly along 60000 / bpm)
        boost_scale = min(1.0, max(0.0, float(beat_boost)) / 0.50) if float(beat_boost) > 0.05 else 0.0
        if heavy_hit:
            self._flash_env = 1.0
        elif hit and boost_scale > 0.0:
            self._flash_env = max(self._flash_env, 0.85 * boost_scale)
        else:
            flash_tau = max(0.11, min(0.32, beat_period_s * 0.28))
            self._flash_env *= math.exp(-dt / flash_tau)
            if self._flash_env < 0.01:
                self._flash_env = 0.0

        # Cinema Dialogue Protection (Silero VAD) OR fallback spoken dialogue -> calm flicker-free vocal breath
        if auto_genre and (dialogue_protected or (genre_tag == "dialogue" and speech_confidence >= 0.48)):
            # Warm syllable-synced vocal breath (±12% around calm midtone — zero nightclub strobing!)
            mid_base = max(24.0, min(62.0, nom_cap * 0.58))
            syl_delta = ((0.5 * (self._env_l + self._env_r)) - 0.35) * (0.24 * mid_base)
            vocal_dim = max(12.0, min(nom_cap, mid_base + max(-mid_base * 0.12, min(mid_base * 0.12, syl_delta))))
            l_dim_raw = vocal_dim
            r_dim_raw = vocal_dim
        elif song_state == "breakdown" and not hit:
            breath_wave = 0.5 + 0.5 * math.sin(2.0 * math.pi * self.BREATH_HZ * now)
            l_mod = 0.65 * breath_wave + 0.35 * self._env_l
            r_mod = 0.65 * breath_wave + 0.35 * self._env_r
            l_dim_raw = max(10.0, nom_cap * (0.12 + 0.63 * l_mod))
            r_dim_raw = max(10.0, nom_cap * (0.12 + 0.63 * r_mod))
            # Respect bal < 0.5 gently if user leans toward pure video
            bal = max(0.0, min(1.0, float(balance)))
            if bal < 0.5:
                t_mix = bal / 0.5
                l_dim_raw = max(10.0, min(nom_cap, base_l_dim)) * (1.0 - t_mix) + l_dim_raw * t_mix
                r_dim_raw = max(10.0, min(nom_cap, base_r_dim)) * (1.0 - t_mix) + r_dim_raw * t_mix
        else:
            # Beat / Drop / Groove envelope: 10% deep valleys -> nom_cap, +18% soft-knee on drops/heavy hits
            surge = knee_pct * self._flash_env
            l_dim_raw = self._map_beat_dim(self._env_l, base_l_dim, balance, nom_cap) + surge
            r_dim_raw = self._map_beat_dim(self._env_r, base_r_dim, balance, nom_cap) + surge

        # Apply soft-knee compression above nom_cap (clamped safely to [10, 100])
        l_dim = int(round(soft_knee_dimming(l_dim_raw, nom_cap, max_boost=knee_pct)))
        r_dim = int(round(soft_knee_dimming(r_dim_raw, nom_cap, max_boost=knee_pct)))

        if self._flash_env > 0.02 and boost_scale > 0.0 and not dialogue_protected:
            vib = (0.22 * boost_scale * self._flash_env) + (0.14 * max(0.0, min(1.0, axis_subbass)))
            lift = 0.05 * boost_scale * self._flash_env
            if fixture_mode == "unified":
                boosted = boost_oklab_vibrancy(base_l_rgb, chroma_boost=vib, lightness_lift=lift)
                l_rgb, r_rgb = boosted, boosted
            else:
                l_rgb = boost_oklab_vibrancy(base_l_rgb, chroma_boost=vib, lightness_lift=lift)
                r_rgb = boost_oklab_vibrancy(base_r_rgb, chroma_boost=vib, lightness_lift=lift)
        elif not dialogue_protected and axis_subbass >= 0.25:
            # Deep warm saturation swell during cinema sub-bass rumble (28-90 Hz)
            sub_vib = 0.16 * min(1.0, axis_subbass)
            if fixture_mode == "unified":
                boosted = boost_oklab_vibrancy(base_l_rgb, chroma_boost=sub_vib, lightness_lift=0.0)
                l_rgb, r_rgb = boosted, boosted
            else:
                l_rgb = boost_oklab_vibrancy(base_l_rgb, chroma_boost=sub_vib, lightness_lift=0.0)
                r_rgb = boost_oklab_vibrancy(base_r_rgb, chroma_boost=sub_vib, lightness_lift=0.0)
        else:
            l_rgb, r_rgb = base_l_rgb, base_r_rgb

        out = BulbFrame(l_rgb, l_dim, r_rgb, r_dim)
        if fixture_mode == "pingpong":
            return apply_fixture_mode(out, "pingpong", now)
        if fixture_mode == "unified":
            return BulbFrame(l_rgb, l_dim, l_rgb, l_dim)
        return out


class StudioEngine:
    """Thread-safe controller owning asyncio UDP networking, DSP, screen, weather & timers."""

    def __init__(self) -> None:
        self.cfg = AppConfig.load()
        if not self.cfg.schedule_rules:
            self.cfg.schedule_rules = default_schedule_rules()
            self.cfg.save()

        self._lock = threading.RLock()
        self.color_engine = GlassColorEngine(self.cfg.get_active_profile(), WizA60Curve.load())
        self.screen_engine = ScreenSyncEngine()
        self.audio_engine = AudioSyncEngine()
        self.va_fusion = VideoAudioFusion()
        self.scene_engine = SceneEngine(self.cfg.circadian_lat, self.cfg.circadian_lon)
        self.sleep_timer = SleepFadeTimer()
        self.scene_timer = SceneDurationTimer()
        self.sunrise_ramp = SunriseWakeRamp()
        self.daily_scheduler = DailyScheduler()
        self.presence_engine = PresenceSenseEngine()
        self._rules: list[ScheduleRule] = [ScheduleRule.from_dict(r) for r in self.cfg.schedule_rules]

        self._weather = WeatherSnapshot(
            city=self.cfg.weather_city, lat=self.cfg.circadian_lat, lon=self.cfg.circadian_lon
        )
        self.weather_service = WeatherSyncService(self._on_weather_update)

        # Runtime state
        self._mode = "normal"  # normal | screen | audio | scene | solid | calibrate | idle
        self._active_scene = "aurora"
        self._power_on = True
        self._released = False
        self._preview_raw = False
        self._solid_left = (0, 210, 255)
        self._solid_right = (255, 80, 185)
        self._solid_dim = 85
        self._cal_rgb = (255, 255, 255)
        self._raw_frame = make_normal_light_frame(
            self.cfg.normal_kelvin, self.cfg.normal_brightness, self.cfg.normal_balance
        )
        self._show_l_rgb = self._raw_frame.left_rgb
        self._show_r_rgb = self._raw_frame.right_rgb
        self._show_l_dim = self._raw_frame.left_dimming
        self._show_r_dim = self._raw_frame.right_dimming
        self._corr_l_rgb = self._raw_frame.left_rgb
        self._corr_r_rgb = self._raw_frame.right_rgb
        self._corr_l_dim = self._raw_frame.left_dimming
        self._corr_r_dim = self._raw_frame.right_dimming
        self._left_bands = [0.0] * 32
        self._right_bands = [0.0] * 32
        self._beat = False
        self._snare = False
        self._agc_gain = 1.0
        self._bpm = 120.0
        self._bpm_conf = 0.0
        self._beat_phase = 0.0
        self._bar_beat = 1
        self._song_state = "groove"
        self._drop_impact = False
        self._genre_tag = "pop"
        self._kick_energy = 0.0
        self._snare_energy = 0.0
        self._melody_energy = 0.0
        self._speech_conf = 0.0
        self._hihat_density = 0.0
        self._sub_sustain = 0.0
        self._harmonic_ratio = 0.0
        self._audio_silent = True
        self._audio_err = ""
        self._audio_dev = "Standby"
        self._media_title = ""
        self._media_artist = ""
        self._media_album = ""
        self._media_status = ""
        self._classifier_source = "fallback"
        self._yamnet_conf = 0.0
        self._silero_vad_prob = 0.0
        self._dialogue_protected = False
        self._axis_percussive = 0.0
        self._axis_harmonic = 0.0
        self._axis_subbass = 0.0
        self._panns_conf = 0.0
        self._screen_ms = 0.0
        self._screen_backend = "standby"
        self._astro_sim_running = False
        self._astro_sim_start_t = 0.0
        self._astro_sim_hour: float | None = None
        self._sim_temp_c: float | None = None
        self._sim_radar_mmh: float | None = None
        self._last_weather_poll = 0.0
        self._deadband_de_100 = WizUDPClient.DEFAULT_DEADBAND_DE
        self._max_fps_cap = 13

        # Network & diagnostics state
        self.udp = WizUDPClient(port=self.cfg.port)
        self.udp.set_manual_delay_offset(self.cfg.left_ip, self.cfg.manual_delay_offset_left_ms)
        self.udp.set_manual_delay_offset(self.cfg.right_ip, self.cfg.manual_delay_offset_right_ms)
        self._lat_cal_busy = False
        self._telem: dict[str, BulbTelemetry] = {
            "left": BulbTelemetry(ip=self.cfg.left_ip),
            "right": BulbTelemetry(ip=self.cfg.right_ip),
        }
        self._discovered: list[dict[str, Any]] = []
        self._diag_logs: list[str] = []
        self._diag_progress = 0
        self._diag_busy = False
        self._scan_busy = False
        self._scan_status = "Idle"

        # Background threads
        self._running = True
        self._start_t = time.monotonic()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._net_thread = threading.Thread(target=self._run_net_loop, daemon=True)
        self._render_thread = threading.Thread(target=self._run_engine_loop, daemon=True)
        self._net_thread.start()
        self._render_thread.start()

        # Non-blocking initial weather fetch
        self.weather_service.refresh_async(self.cfg.circadian_lat, self.cfg.circadian_lon, self.cfg.weather_city)
        self._last_weather_poll = time.monotonic()

    # ── BACKGROUND LOOPS ─────────────────────────────────────────────────

    def _run_net_loop(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self.udp.start())
            self._loop.create_task(self._dispatch_loop())
            self._loop.create_task(self._heartbeat_loop())
            self._loop.create_task(self._presence_loop())
            self._loop.create_task(
                self.weather_service.run_periodic_loop(
                    lambda: self.cfg.weather_refresh_minutes,
                    lambda: (self.cfg.circadian_lat, self.cfg.circadian_lon, self.cfg.weather_city),
                    lambda: self._running,
                )
            )
            self._loop.create_task(self._ping_both(fetch_config=True))
            self._loop.run_forever()
        finally:
            pending = asyncio.all_tasks(self._loop)
            for t in pending:
                t.cancel()
            if pending:
                self._loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            self._loop.run_until_complete(self.udp.close())
            self._loop.close()

    async def _dispatch_loop(self) -> None:
        while self._running:
            try:
                if self._released or self.cfg.demo_mode or not self.udp.is_connected:
                    await asyncio.sleep(0.06)
                    continue
                with self._lock:
                    lip, rip = self.cfg.left_ip, self.cfg.right_ip
                    db = self._deadband_de_100
                ips = [ip for ip in (lip, rip) if ip]
                if ips:
                    # Phase-aligned reverse-delay dispatch: slowest bulb fires first!
                    self.udp.flush_latest_aligned(ips, delta_e_100=db)
                target_ms = max(self.udp.effective_interval_ms, 1000.0 / max(6, min(13, self._max_fps_cap)))
                await asyncio.sleep(max(0.030, target_ms / 1000.0))
            except asyncio.CancelledError:
                return

    async def _heartbeat_loop(self) -> None:
        while self._running:
            try:
                await asyncio.sleep(5.0)
                if self._released or self.cfg.demo_mode or not self.udp.is_connected:
                    continue
                if self._mode in ("idle", "normal", "solid"):
                    await self._ping_both(fetch_config=False)
            except asyncio.CancelledError:
                return

    async def _presence_loop(self) -> None:
        last_phone_probe = 0.0
        last_pc_probe = 0.0
        pc_pct: int | None = None
        pc_rssi: int | None = None
        while self._running:
            try:
                with self._lock:
                    enabled = bool(self.cfg.presence_enabled)
                    phone_ip = self.cfg.presence_phone_ip.strip()
                    phone_mac = self.cfg.presence_phone_mac.strip().upper()
                    idle_min = int(self.cfg.presence_idle_minutes)
                    sens = float(self.cfg.presence_wifi_sensitivity)
                    night_light = bool(self.cfg.presence_night_motion_light)
                    demo = bool(self.cfg.demo_mode)
                    released = bool(self._released)
                    welcome_act = str(self.cfg.presence_welcome_action)
                    away_act = str(self.cfg.presence_away_action)
                    room_key_mode = bool(self.cfg.presence_room_key_mode)
                    room_base_rtt = float(self.cfg.presence_room_baseline_rtt_ms)
                    room_radius = int(self.cfg.presence_room_radius)

                now = time.monotonic()

                # Poll Bulb Left & Right RSSI at 2.5 Hz (400ms) while Presence Sense is active
                if enabled and not released and not demo and self.udp.is_connected:
                    await self._ping_both(fetch_config=False)

                # Probe PC Wi-Fi RSSI every 1.2s (gracefully None on wired Ethernet -> 2-Node fallback)
                if (now - last_pc_probe) >= 1.2:
                    last_pc_probe = now
                    pc_pct, pc_rssi = await asyncio.to_thread(probe_pc_wifi_rssi)

                pc_idle_s = get_windows_idle_seconds()
                fs_active = is_windows_fullscreen()
                audio_active = self._mode in ("audio", "video_audio")

                # Anti-sleep multi-protocol Smartphone Wi-Fi radar probe every 5s
                if enabled and (phone_ip or phone_mac) and not demo and (now - last_phone_probe) >= 5.0:
                    last_phone_probe = now
                    reachable, rtt_ms = await asyncio.to_thread(probe_phone_multi_protocol, phone_ip, phone_mac)
                    self.presence_engine.update_phone_probe(
                        ip=phone_ip, mac=phone_mac, reachable=reachable, rtt_ms=rtt_ms, now=now
                    )

                sim_l, sim_r, sim_pc = self.presence_engine.consume_sim_offsets(now)

                with self._lock:
                    if demo:
                        import math as _m

                        jitter_l = int(round(0.4 * _m.sin(now * 2.1)))
                        jitter_r = int(round(0.4 * _m.cos(now * 1.7)))
                        l_rssi: int | None = -52 + jitter_l + sim_l
                        r_rssi: int | None = -54 + jitter_r + sim_r
                        eff_pc_rssi = (pc_rssi if pc_rssi is not None else -59) + sim_pc
                        eff_pc_pct = pc_pct if pc_pct is not None else 82
                    else:
                        l_raw = self._telem["left"].rssi
                        r_raw = self._telem["right"].rssi
                        l_rssi = (l_raw + sim_l) if l_raw is not None else (None if sim_l == 0 else -52 + sim_l)
                        r_rssi = (r_raw + sim_r) if r_raw is not None else (None if sim_r == 0 else -54 + sim_r)
                        eff_pc_rssi = (pc_rssi + sim_pc) if pc_rssi is not None else None
                        eff_pc_pct = pc_pct
                    astro = self._current_astro()
                    is_night = astro.solar_elevation_deg < -2.0

                ev = self.presence_engine.evaluate(
                    enabled=enabled,
                    phone_ip=phone_ip,
                    phone_mac=phone_mac,
                    idle_minutes=idle_min,
                    wifi_sensitivity=sens,
                    night_motion_light=night_light,
                    is_night=is_night,
                    pc_idle_s=pc_idle_s,
                    fullscreen_active=fs_active,
                    audio_active=audio_active,
                    pc_wifi_pct=eff_pc_pct,
                    pc_wifi_rssi=eff_pc_rssi,
                    left_bulb_rssi=l_rssi,
                    right_bulb_rssi=r_rssi,
                    room_key_mode=room_key_mode,
                    room_baseline_rtt_ms=room_base_rtt,
                    room_radius=room_radius,
                    now=now,
                )
                if ev == "arrive":
                    self._execute_action(welcome_act)
                elif ev == "away":
                    self._execute_action(away_act)
                elif ev == "night_motion":
                    self._execute_action("night_1")

                await asyncio.sleep(0.4 if enabled else 2.5)
            except asyncio.CancelledError:
                return
            except Exception:
                await asyncio.sleep(1.5)

    async def _ping_both(self, fetch_config: bool = False) -> None:
        if self._released or self.cfg.demo_mode or not self.udp.is_connected:
            return
        for side, ip in (("left", self.cfg.left_ip), ("right", self.cfg.right_ip)):
            if ip:
                t = await self.udp.ping_bulb(ip, fetch_config=fetch_config)
                with self._lock:
                    self._telem[side] = t

    def _submit_coro(self, coro: Any) -> None:
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(coro, self._loop)

    def _on_weather_update(self, snap: WeatherSnapshot) -> None:
        with self._lock:
            self._weather = snap

    def _current_astro(self) -> AstroSnapshot:
        if self._astro_sim_hour is not None:
            now_local = datetime.datetime.now().astimezone()
            hh = int(self._astro_sim_hour) % 24
            mm = int((self._astro_sim_hour - int(self._astro_sim_hour)) * 60) % 60
            dt = now_local.replace(hour=hh, minute=mm, second=0, microsecond=0)
            return compute_astro_snapshot(self.cfg.circadian_lat, self.cfg.circadian_lon, dt)
        return compute_astro_snapshot(self.cfg.circadian_lat, self.cfg.circadian_lon)

    def _run_engine_loop(self) -> None:
        last_sched = 0.0
        while self._running:
            t0 = time.monotonic()
            t = t0 - self._start_t

            # Daily schedule evaluation every 1.5s
            if (t0 - last_sched) >= 1.5:
                last_sched = t0
                with self._lock:
                    rules_copy = list(self._rules)
                for rule in self.daily_scheduler.poll(rules_copy):
                    self._execute_action(rule.action, fade_minutes=rule.fade_minutes)

            # Weather auto-refresh is handled by asyncio task weather_service.run_periodic_loop()

            with self._lock:
                mode = self._mode
                cfg = self.cfg
                if self._astro_sim_running:
                    frac = ((t0 - self._astro_sim_start_t) / 30.0) % 1.0
                    self._astro_sim_hour = frac * 24.0

            # Compute raw frame for active mode
            raw = self._raw_frame
            if mode == "normal":
                raw = make_normal_light_frame(cfg.normal_kelvin, cfg.normal_brightness, cfg.normal_balance)
            elif mode == "screen":
                f = self.screen_engine.sample_frame(
                    monitor_index=cfg.screen_monitor_index,
                    video_source=cfg.screen_video_source,
                    webcam_index=cfg.screen_webcam_index,
                    cam_crop_pct=cfg.screen_cam_crop_pct,
                    center_overlap=0.0,
                    auto_crop=cfg.screen_auto_crop,
                    saturation_bias=cfg.screen_saturation_bias,
                    target_process=cfg.screen_target_process,
                    fixture_mode=cfg.fixture_mode,
                    smoothing=cfg.screen_smoothing,
                    intensity_mode=cfg.screen_intensity_mode,
                    bg_priority=cfg.screen_bg_priority,
                    backlight_mode=cfg.backlight_immersivo,
                    anti_white=cfg.screen_anti_white or cfg.backlight_immersivo,
                    anti_white_strength=cfg.screen_anti_white_strength / 100.0,
                    regia_mode=cfg.screen_regia_mode or cfg.backlight_immersivo,
                    ignore_mask=cfg.screen_ignore_mask,
                )
                if f is not None:
                    raw = f
                self._screen_ms = round(self.screen_engine.last_capture_ms, 2)
                self._screen_backend = self.screen_engine.backend_name
            elif mode == "audio":
                lead_ms = max(self.udp.get_bulb_delay_ms(cfg.left_ip), self.udp.get_bulb_delay_ms(cfg.right_ip))
                snap = self.audio_engine.analyze(
                    mode=cfg.audio_mode,
                    palette=cfg.audio_palette,
                    punchiness=cfg.audio_punchiness,
                    crossover_hz=cfg.audio_crossover_hz,
                    treble_hz=cfg.audio_treble_hz,
                    sensitivity=cfg.audio_sensitivity,
                    beat_boost=0.0 if cfg.backlight_immersivo else cfg.audio_beat_boost,
                    fixture_mode=cfg.fixture_mode,
                    drop_sensitivity=cfg.audio_drop_sensitivity / 100.0,
                    lead_delay_ms=0.0 if cfg.demo_mode else lead_ms,
                    auto_genre=cfg.audio_auto_genre,
                    allow_dialogue=False,
                )
                if cfg.backlight_immersivo:
                    # Gentle cinema breathing envelope (12%-38%, ±8% swell max)
                    prev = self._raw_frame
                    alpha = 0.09
                    bl = tuple(
                        int(round(prev.left_rgb[i] * (1 - alpha) + snap.frame.left_rgb[i] * alpha)) for i in range(3)
                    )
                    br = tuple(
                        int(round(prev.right_rgb[i] * (1 - alpha) + snap.frame.right_rgb[i] * alpha)) for i in range(3)
                    )
                    l_e = (snap.frame.left_dimming - 50.0) / 50.0
                    r_e = (snap.frame.right_dimming - 50.0) / 50.0
                    raw = BulbFrame(
                        bl,  # type: ignore[arg-type]
                        max(12, min(38, int(round(25 + l_e * 8.0)))),
                        br,  # type: ignore[arg-type]
                        max(12, min(38, int(round(25 + r_e * 8.0)))),
                    )
                else:
                    raw = snap.frame
                self._left_bands = np.round(snap.left_bands, 3).tolist()
                self._right_bands = np.round(snap.right_bands, 3).tolist()
                self._beat = bool(snap.beat_active)
                self._snare = bool(snap.snare_active)
                self._agc_gain = round(snap.agc_gain, 2)
                self._bpm = snap.bpm
                self._bpm_conf = snap.bpm_confidence
                self._beat_phase = snap.beat_phase
                self._bar_beat = snap.bar_beat
                self._song_state = snap.song_state
                self._drop_impact = snap.drop_impact
                self._genre_tag = snap.genre_tag
                self._kick_energy = snap.kick_energy
                self._snare_energy = snap.snare_energy
                self._melody_energy = snap.melody_energy
                self._speech_conf = snap.speech_confidence
                self._hihat_density = snap.hihat_density
                self._sub_sustain = snap.sub_sustain
                self._harmonic_ratio = snap.harmonic_ratio
                self._audio_silent = bool(snap.is_silent)
                self._audio_dev = snap.device_name
                self._audio_err = self.audio_engine.error_message
                self._media_title = snap.media_title
                self._media_artist = snap.media_artist
                self._media_album = snap.media_album
                self._media_status = snap.media_status
                self._classifier_source = snap.classifier_source
                self._yamnet_conf = snap.yamnet_confidence
                self._silero_vad_prob = snap.silero_vad_prob
                self._dialogue_protected = snap.dialogue_protected
                self._axis_percussive = snap.axis_percussive
                self._axis_harmonic = snap.axis_harmonic
                self._axis_subbass = snap.axis_subbass
                self._panns_conf = snap.panns_confidence
            elif mode == "video_audio":
                # Hybrid mode: Video drives Hue/Saturation (Regia Adattiva);
                # Audio directly drives Dimming with a fast-attack 40ms / 180ms envelope.
                # Always sample screen as stereo here so unified merging happens via
                # chroma-winner + peak stereo audio energy inside va_fusion.fuse().
                sf = self.screen_engine.sample_frame(
                    monitor_index=cfg.screen_monitor_index,
                    video_source=cfg.screen_video_source,
                    webcam_index=cfg.screen_webcam_index,
                    cam_crop_pct=cfg.screen_cam_crop_pct,
                    center_overlap=0.0,
                    auto_crop=cfg.screen_auto_crop,
                    saturation_bias=cfg.screen_saturation_bias,
                    target_process=cfg.screen_target_process,
                    fixture_mode="stereo",
                    smoothing=cfg.screen_smoothing,
                    intensity_mode=cfg.screen_intensity_mode,
                    bg_priority=cfg.screen_bg_priority,
                    backlight_mode=cfg.backlight_immersivo,
                    anti_white=True if cfg.backlight_immersivo else cfg.screen_anti_white,
                    anti_white_strength=cfg.screen_anti_white_strength / 100.0,
                    regia_mode=True,
                    ignore_mask=cfg.screen_ignore_mask,
                )
                lead_ms = max(self.udp.get_bulb_delay_ms(cfg.left_ip), self.udp.get_bulb_delay_ms(cfg.right_ip))
                asnap = self.audio_engine.analyze(
                    mode=cfg.audio_mode,
                    palette=cfg.audio_palette,
                    punchiness=cfg.audio_punchiness,
                    crossover_hz=cfg.audio_crossover_hz,
                    treble_hz=cfg.audio_treble_hz,
                    sensitivity=cfg.audio_sensitivity,
                    beat_boost=cfg.audio_beat_boost,
                    fixture_mode=cfg.fixture_mode,
                    drop_sensitivity=cfg.audio_drop_sensitivity / 100.0,
                    lead_delay_ms=0.0 if cfg.demo_mode else lead_ms,
                    auto_genre=cfg.audio_auto_genre,
                    allow_dialogue=(self.audio_engine.mode == "video_audio"),
                )
                self._left_bands = np.round(asnap.left_bands, 3).tolist()
                self._right_bands = np.round(asnap.right_bands, 3).tolist()
                self._beat = bool(asnap.beat_active)
                self._snare = bool(asnap.snare_active)
                self._agc_gain = round(asnap.agc_gain, 2)
                self._bpm = asnap.bpm
                self._bpm_conf = asnap.bpm_confidence
                self._beat_phase = asnap.beat_phase
                self._bar_beat = asnap.bar_beat
                self._song_state = asnap.song_state
                self._drop_impact = asnap.drop_impact
                self._genre_tag = asnap.genre_tag
                self._kick_energy = asnap.kick_energy
                self._snare_energy = asnap.snare_energy
                self._melody_energy = asnap.melody_energy
                self._speech_conf = asnap.speech_confidence
                self._hihat_density = asnap.hihat_density
                self._sub_sustain = asnap.sub_sustain
                self._harmonic_ratio = asnap.harmonic_ratio
                self._audio_silent = bool(asnap.is_silent)
                self._audio_dev = asnap.device_name
                self._audio_err = self.audio_engine.error_message
                self._media_title = asnap.media_title
                self._media_artist = asnap.media_artist
                self._media_album = asnap.media_album
                self._media_status = asnap.media_status
                self._classifier_source = asnap.classifier_source
                self._yamnet_conf = asnap.yamnet_confidence
                self._silero_vad_prob = asnap.silero_vad_prob
                self._dialogue_protected = asnap.dialogue_protected
                self._axis_percussive = asnap.axis_percussive
                self._axis_harmonic = asnap.axis_harmonic
                self._axis_subbass = asnap.axis_subbass
                self._panns_conf = asnap.panns_confidence
                if sf is not None:
                    self._screen_ms = round(self.screen_engine.last_capture_ms, 2)
                    self._screen_backend = self.screen_engine.backend_name
                    raw = self.va_fusion.fuse(
                        sf,
                        left_audio_energy=asnap.left_energy,
                        right_audio_energy=asnap.right_energy,
                        beat_active=asnap.beat_active,
                        drop_impact=asnap.drop_impact,
                        balance=cfg.video_audio_balance,
                        beat_boost=cfg.audio_beat_boost,
                        backlight_mode=cfg.backlight_immersivo,
                        fixture_mode=cfg.fixture_mode,
                        target_cap=cfg.max_brightness_cap,
                        bpm=asnap.bpm,
                        song_state=asnap.song_state,
                        snare_active=asnap.snare_active,
                        bass_energy=asnap.bass_energy,
                        soft_knee_boost_pct=18.0,
                        genre_tag=asnap.genre_tag,
                        speech_confidence=asnap.speech_confidence,
                        dialogue_protected=asnap.dialogue_protected,
                        axis_percussive=asnap.axis_percussive,
                        axis_harmonic=asnap.axis_harmonic,
                        axis_subbass=asnap.axis_subbass,
                        auto_genre=cfg.audio_auto_genre,
                        is_silent=asnap.is_silent,
                        now=t,
                    )
                else:
                    raw = asnap.frame
            elif mode == "scene":
                raw = self.scene_engine.sample(
                    self._active_scene,
                    t,
                    cfg.fixture_mode,
                    speed=cfg.scene_speed,
                    phase_lr=cfg.scene_phase_lr,
                    brightness=cfg.scene_brightness,
                    astro_snap=self._current_astro(),
                    weather_service=self.weather_service,
                    sim_temp_c=self._sim_temp_c,
                    sim_radar_mmh=self._sim_radar_mmh,
                )
            elif mode == "solid":
                raw = BulbFrame(self._solid_left, self._solid_dim, self._solid_right, self._solid_dim)
            elif mode == "calibrate":
                raw = BulbFrame(self._cal_rgb, 100, self._cal_rgb, 100)

            # Sunrise wake-up override
            if self.sunrise_ramp.active:
                sr_rgb, sr_dim, sr_k, _sr_rem = self.sunrise_ramp.sample()
                raw = BulbFrame(sr_rgb, sr_dim, sr_rgb, sr_dim)
                cfg.normal_kelvin = sr_k

            # Sleep fade-out & scene duration timers
            fade_scale = 1.0
            warm_blend = 0.0
            if self.sleep_timer.active:
                sf = self.sleep_timer.step()
                fade_scale = sf.dim_scale
                warm_blend = sf.warm_blend
                if sf.finished:
                    self._power_on = False
                    self._submit_coro(self._send_power_coro(False))
            elif self.scene_timer.active:
                fired, _rem, act = self.scene_timer.poll()
                if fired:
                    self._execute_action(act)

            # Apply calibration + global brightness bounds
            raw_l = (
                lerp_rgb_oklab(raw.left_rgb, kelvin_to_rgb255(2200), warm_blend) if warm_blend > 0.01 else raw.left_rgb
            )
            raw_r = (
                lerp_rgb_oklab(raw.right_rgb, kelvin_to_rgb255(2200), warm_blend)
                if warm_blend > 0.01
                else raw.right_rgb
            )
            dl_in = max(1, int(round(raw.left_dimming * fade_scale))) if fade_scale > 0 else 0
            dr_in = max(1, int(round(raw.right_dimming * fade_scale))) if fade_scale > 0 else 0
            is_nl = mode == "normal"
            tk = cfg.normal_kelvin if is_nl else None
            no_white_leds = mode in ("screen", "video_audio") and (cfg.screen_anti_white or cfg.backlight_immersivo)
            is_va = mode == "video_audio"
            is_unified_va = is_va and cfg.fixture_mode == "unified"
            va_cap = min(38, cfg.max_brightness_cap) if (is_va and cfg.backlight_immersivo) else cfg.max_brightness_cap
            va_knee = 18 if is_va else 0

            cl = self.color_engine.apply(
                raw_l,
                dl_in,
                side="left",
                is_normal_light=is_nl,
                target_kelvin=tk,
                max_brightness_cap=va_cap,
                min_visibility_floor=cfg.min_visibility_floor if cfg.min_visibility_floor > 10 else None,
                force_no_white_leds=no_white_leds,
                preserve_dynamic_range=is_va,
                soft_knee_headroom=va_knee,
            )
            cr = (
                cl
                if is_unified_va
                else self.color_engine.apply(
                    raw_r,
                    dr_in,
                    side="right",
                    is_normal_light=is_nl,
                    target_kelvin=tk,
                    max_brightness_cap=va_cap,
                    min_visibility_floor=cfg.min_visibility_floor if cfg.min_visibility_floor > 10 else None,
                    force_no_white_leds=no_white_leds,
                    preserve_dynamic_range=is_va,
                    soft_knee_headroom=va_knee,
                )
            )

            with self._lock:
                self._raw_frame = raw
                self._corr_l_rgb = cl.corrected_rgb
                self._corr_r_rgb = cr.corrected_rgb
                self._corr_l_dim = cl.corrected_dimming
                self._corr_r_dim = cr.corrected_dimming
                if self._preview_raw:
                    self._show_l_rgb, self._show_l_dim = raw_l, dl_in
                    self._show_r_rgb, self._show_r_dim = raw_r, dr_in
                else:
                    self._show_l_rgb, self._show_l_dim = cl.corrected_rgb, cl.corrected_dimming
                    self._show_r_rgb, self._show_r_dim = cr.corrected_rgb, cr.corrected_dimming

            if self._power_on and not self._released and not cfg.demo_mode and mode != "idle" and self.udp.is_connected:
                self.udp.enqueue_latest(
                    cfg.left_ip,
                    cl.corrected_rgb,
                    cl.corrected_dimming,
                    cool_white=cl.cool_white,
                    warm_white=cl.warm_white,
                    temp_k=cl.temp_k,
                    force=(mode == "calibrate"),
                )
                self.udp.enqueue_latest(
                    cfg.right_ip,
                    cr.corrected_rgb,
                    cr.corrected_dimming,
                    cool_white=cr.cool_white,
                    warm_white=cr.warm_white,
                    temp_k=cr.temp_k,
                    force=(mode == "calibrate"),
                )

            elapsed = time.monotonic() - t0
            time.sleep(max(0.008, (1.0 / 35.0) - elapsed))

    async def _send_power_coro(self, on: bool) -> None:
        if self.cfg.demo_mode:
            return
        self.udp.send_power(self.cfg.left_ip, on)
        await asyncio.sleep(0.03)
        self.udp.send_power(self.cfg.right_ip, on)

    def _execute_action(self, action_id: str, fade_minutes: int = 15) -> None:
        if action_id == "sunrise_alarm":
            self._power_on = True
            self.set_mode("normal")
            self.sunrise_ramp.start(fade_minutes)
        elif action_id.startswith("scene:"):
            self._power_on = True
            self.activate_scene(action_id.split(":", 1)[1])
        elif action_id == "normal" or action_id == "bright_4500":
            self._power_on = True
            self.set_normal_light(4500, 90, self.cfg.normal_balance)
        elif action_id == "relax_2200":
            self._power_on = True
            self.set_normal_light(2200, 45, self.cfg.normal_balance)
        elif action_id == "night_1":
            self._power_on = True
            self.set_normal_light(2200, 1, self.cfg.normal_balance)
        elif action_id == "off":
            self._power_on = False
            self._submit_coro(self._send_power_coro(False))
        elif action_id == "release":
            if not self._released:
                self.toggle_release()

    # ── PUBLIC API BRIDGE METHODS (FastAPI / WebSocket) ──────────────────

    def get_bootstrap(self) -> dict[str, Any]:
        with self._lock:
            return {
                "config": asdict(self.cfg),
                "profile": asdict(self.color_engine.profile),
                "curve": asdict(self.color_engine.curve),
                "glass_presets": {
                    k: {"hex": v[0], "strength": v[1], "opacity": v[2]} for k, v in GLASS_PRESETS.items()
                },
                "normal_presets": [
                    {"id": pid, "kelvin": k, "brightness": b, "hex": rgb255_to_hex(kelvin_to_rgb255(k))}
                    for pid, k, b in NORMAL_LIGHT_PRESETS
                ],
                "scenes": [
                    {
                        "id": m.scene_id,
                        "category": m.category,
                        "title_it": m.title_it,
                        "desc_it": m.desc_it,
                        "title_en": m.title_en,
                        "desc_en": m.desc_en,
                        "grad": list(SCENE_GRADIENTS.get(m.scene_id, ("#3B82F6", "#8B5CF6"))),
                    }
                    for m in SCENE_CATALOG
                ],
                "monitors": [asdict(m) for m in list_monitors()],
                "webcams": (list_webcams() if self.cfg.screen_video_source == "webcam" else get_cached_webcams()),
                "audio_devices": list_audio_devices(),
                "audio_palettes": {
                    pid: {
                        "stops": [rgb255_to_hex(c) for c in stops],
                        "label_it": MUSIC_PALETTE_LABELS["it"].get(pid, pid),
                        "label_en": MUSIC_PALETTE_LABELS["en"].get(pid, pid),
                    }
                    for pid, stops in MUSIC_PALETTES.items()
                },
                "actions": [{"id": a[0], "it": a[1], "en": a[2]} for a in ACTION_OPTIONS],
                "schedule_actions": [{"id": a[0], "it": a[1], "en": a[2]} for a in SCHEDULE_ACTION_OPTIONS],
                "rules": [r.to_dict() for r in self._rules],
                "spec_badge": WIZ_A60_SPEC_BADGE,
            }

    def get_live_state(self) -> dict[str, Any]:
        with self._lock:
            astro = self._current_astro()
            w = self._weather
            timer_info: dict[str, Any] | None = None
            if self.sleep_timer.active:
                timer_info = {
                    "kind": "sleep",
                    "text": format_mmss(self.sleep_timer.remaining_seconds()),
                    "target_it": "Spegni Luci",
                    "target_en": "Sleep Off",
                }
            elif self.scene_timer.active:
                _f, rem, act = self.scene_timer.poll()
                lbl_it = next((a[1] for a in ACTION_OPTIONS if a[0] == act), act)
                lbl_en = next((a[2] for a in ACTION_OPTIONS if a[0] == act), act)
                timer_info = {"kind": "scene", "text": format_mmss(rem), "target_it": lbl_it, "target_en": lbl_en}
            elif self.sunrise_ramp.active:
                _rgb, _d, k, rem = self.sunrise_ramp.sample()
                timer_info = {
                    "kind": "sunrise",
                    "text": format_mmss(rem),
                    "target_it": f"Alba {k}K",
                    "target_en": f"Sunrise {k}K",
                }

            return {
                "mode": self._mode,
                "active_scene": self._active_scene,
                "power_on": self._power_on,
                "released": self._released,
                "demo_mode": self.cfg.demo_mode,
                "minimize_to_tray": self.cfg.minimize_to_tray,
                "preview_raw": self._preview_raw,
                "backlight_immersivo": self.cfg.backlight_immersivo,
                "left_ip": self.cfg.left_ip,
                "right_ip": self.cfg.right_ip,
                "left_rgb": list(self._show_l_rgb),
                "right_rgb": list(self._show_r_rgb),
                "left_dim": self._show_l_dim,
                "right_dim": self._show_r_dim,
                "shade_hex": self.color_engine.profile.tint_hex,
                "shade_opacity": self.color_engine.profile.opacity,
                "ceiling_hex": self.color_engine.profile.ceiling_hex,
                "front_wall_hex": self.color_engine.profile.front_wall_hex,
                "wall_left_hex": self.color_engine.profile.wall_left_hex,
                "wall_right_hex": self.color_engine.profile.wall_right_hex,
                "furniture_hex": self.color_engine.profile.furniture_hex,
                "furniture_left_hex": self.color_engine.profile.furniture_left_hex,
                "furniture_right_hex": self.color_engine.profile.furniture_right_hex,
                "left_bands": self._left_bands,
                "right_bands": self._right_bands,
                "beat": self._beat,
                "snare": self._snare,
                "agc_gain": self._agc_gain,
                "bpm": self._bpm,
                "bpm_conf": self._bpm_conf,
                "beat_phase": self._beat_phase,
                "bar_beat": self._bar_beat,
                "song_state": self._song_state,
                "drop_impact": self._drop_impact,
                "genre_tag": self._genre_tag,
                "kick_energy": round(self._kick_energy, 3),
                "snare_energy": round(self._snare_energy, 3),
                "melody_energy": round(self._melody_energy, 3),
                "speech_confidence": round(self._speech_conf, 3),
                "hihat_density": round(self._hihat_density, 3),
                "sub_sustain": round(self._sub_sustain, 3),
                "harmonic_ratio": round(self._harmonic_ratio, 3),
                "audio_auto_genre": self.cfg.audio_auto_genre,
                "audio_silent": self._audio_silent,
                "audio_sync_mode": self.audio_engine.mode,
                "audio_dev": self._audio_dev,
                "audio_err": self._audio_err,
                "media_title": self._media_title,
                "media_artist": self._media_artist,
                "media_album": self._media_album,
                "media_status": self._media_status,
                "classifier_source": self._classifier_source,
                "yamnet_confidence": round(self._yamnet_conf, 3),
                "silero_vad_prob": round(self._silero_vad_prob, 3),
                "dialogue_protected": bool(self._dialogue_protected),
                "axis_percussive": round(self._axis_percussive, 3),
                "axis_harmonic": round(self._axis_harmonic, 3),
                "axis_subbass": round(self._axis_subbass, 3),
                "panns_confidence": round(self._panns_conf, 3),
                "hide_media_title": self.cfg.hide_media_title,
                "screen_ms": self._screen_ms,
                "screen_backend": self._screen_backend,
                "screen_crop_box": list(self.screen_engine.last_crop_box),
                "screen_ignore_mask": self.cfg.screen_ignore_mask,
                "screen_mood_state": self.screen_engine.last_mood_state,
                "screen_regia_mode": self.cfg.screen_regia_mode,
                "screen_video_source": self.cfg.screen_video_source,
                "screen_cam_crop_pct": self.cfg.screen_cam_crop_pct,
                "phone_cam_active": self.screen_engine.phone_cam_active,
                "lan_remote_enabled": self.cfg.lan_remote_enabled,
                "telem": {
                    "left": {
                        "ip": self.cfg.left_ip,
                        "online": True,
                        "latency_ms": 14.0,
                        "rssi": -52,
                        "state": self._power_on,
                        "dimming": self._corr_l_dim,
                        "mac": "A8:BB:50:DE:M0:01",
                        "module_name": "ESP03_SHRGB1W_01 (DEMO)",
                        "fw_version": "1.32.0",
                        "last_update": time.time(),
                        "error": "",
                    }
                    if self.cfg.demo_mode
                    else asdict(self._telem["left"]),
                    "right": {
                        "ip": self.cfg.right_ip,
                        "online": True,
                        "latency_ms": 14.0,
                        "rssi": -52,
                        "state": self._power_on,
                        "dimming": self._corr_r_dim,
                        "mac": "A8:BB:50:DE:M0:02",
                        "module_name": "ESP03_SHRGB1W_01 (DEMO)",
                        "fw_version": "1.32.0",
                        "last_update": time.time(),
                        "error": "",
                    }
                    if self.cfg.demo_mode
                    else asdict(self._telem["right"]),
                },
                "stats": {
                    "sent": self.udp.stats["sent"],
                    "skipped": self.udp.stats["skipped"],
                    "recv": self.udp.stats["recv"],
                    "throttled": 0,
                    "interval_ms": 75,
                    "pkt_rate": 13.0 if self._power_on else 0.0,
                    "skip_pct": 12.0,
                    "avg_rtt_ms": 14.0,
                }
                if self.cfg.demo_mode
                else self.udp.stats,
                "weather": {
                    "city": w.city or self.cfg.weather_city,
                    "temp": w.temperature_c,
                    "apparent_temp": w.apparent_temp_c,
                    "sim_temp_c": self._sim_temp_c,
                    "sim_radar_mmh": self._sim_radar_mmh,
                    "rain": w.rain_intensity_mmh,
                    "cloud": w.cloud_cover_pct,
                    "wind": w.wind_speed_kmh,
                    "is_day": w.is_day if w.is_day is not None else (1 if astro.solar_elevation_deg > -2.0 else 0),
                    "weather_code": w.weather_code,
                    "radar_band": w.radar_band,
                    "radar_source": w.radar_source,
                    "radar_west_mmh": w.radar_west_mmh,
                    "radar_east_mmh": w.radar_east_mmh,
                    "cond_key": w.condition_key,
                    "updated": w.updated_at > 0,
                    "updated_hhmm": self.weather_service.last_refresh_hhmm,
                    "refresh_minutes": self.cfg.weather_refresh_minutes,
                    "next_refresh_s": (
                        max(
                            0,
                            int(
                                round(
                                    (self.cfg.weather_refresh_minutes * 60.0)
                                    - (time.monotonic() - self.weather_service.last_refresh_mono)
                                )
                            ),
                        )
                        if self.cfg.weather_refresh_minutes > 0 and self.weather_service.last_refresh_mono > 0
                        else None
                    ),
                    "error": w.error,
                },
                "astro": {
                    "sunrise": astro.sunrise_str,
                    "sunset": astro.sunset_str,
                    "solar_elev": astro.solar_elevation_deg,
                    "solar_az": astro.solar_azimuth_deg,
                    "lunar_pct": astro.lunar_illumination_pct,
                    "lunar_key": astro.lunar_phase_key,
                    "sim_running": self._astro_sim_running,
                    "sim_hour": self._astro_sim_hour,
                },
                "timer": timer_info,
                "diag": {
                    "busy": self._diag_busy,
                    "progress": self._diag_progress,
                    "logs": self._diag_logs[-40:],
                    "scan_busy": self._scan_busy,
                    "scan_status": self._scan_status,
                    "discovered": self._discovered,
                },
                "presence": self.presence_engine.snapshot.to_dict(),
                "presence_devices": self.presence_engine.discovered_devices,
                "latency_sync": {
                    "left_rtt_ms": 14.0 if self.cfg.demo_mode else self.udp.get_bulb_rtt_ms(self.cfg.left_ip),
                    "right_rtt_ms": 26.0 if self.cfg.demo_mode else self.udp.get_bulb_rtt_ms(self.cfg.right_ip),
                    "left_delay_ms": round(
                        (7.0 + self.cfg.manual_delay_offset_left_ms)
                        if self.cfg.demo_mode
                        else self.udp.get_bulb_delay_ms(self.cfg.left_ip),
                        1,
                    ),
                    "right_delay_ms": round(
                        (13.0 + self.cfg.manual_delay_offset_right_ms)
                        if self.cfg.demo_mode
                        else self.udp.get_bulb_delay_ms(self.cfg.right_ip),
                        1,
                    ),
                    "left_lead_ms": round(
                        max(
                            0.0,
                            (7.0 + self.cfg.manual_delay_offset_left_ms)
                            - (13.0 + self.cfg.manual_delay_offset_right_ms),
                        ),
                        1,
                    )
                    if self.cfg.demo_mode
                    else self.udp.get_bulb_lead_ms(self.cfg.left_ip),
                    "right_lead_ms": round(
                        max(
                            0.0,
                            (13.0 + self.cfg.manual_delay_offset_right_ms)
                            - (7.0 + self.cfg.manual_delay_offset_left_ms),
                        ),
                        1,
                    )
                    if self.cfg.demo_mode
                    else self.udp.get_bulb_lead_ms(self.cfg.right_ip),
                    "manual_left_ms": self.cfg.manual_delay_offset_left_ms,
                    "manual_right_ms": self.cfg.manual_delay_offset_right_ms,
                    "cal_busy": self._lat_cal_busy,
                },
            }

    def set_mode(self, mode: str) -> bool:
        with self._lock:
            if self._released and mode != "idle":
                self.toggle_release()
            needs_audio = mode in ("audio", "video_audio")
            had_audio = self._mode in ("audio", "video_audio")
            if had_audio and not needs_audio:
                self.audio_engine.stop()
                self._left_bands = [0.0] * 32
                self._right_bands = [0.0] * 32
                self._beat = False
                self._snare = False
            self._mode = mode
            # Explicitly sync audio_engine.mode ('video_audio' vs 'music') before starting/continuing
            if mode == "video_audio":
                self.audio_engine.set_mode("video_audio")
                self.va_fusion.reset()
            elif mode == "audio":
                self.audio_engine.set_mode("music")
            # Parallel startup: video_audio starts WASAPI audio WITHOUT canceling screen_engine
            if needs_audio and not self.audio_engine.is_running:
                self.audio_engine.start(
                    self.cfg.audio_device_name,
                    mode=("video_audio" if mode == "video_audio" else "music"),
                )
            if mode in ("screen", "video_audio"):
                # Pre-warm capture backend label right away so UI reflects active dual-capture
                if self._screen_backend == "standby":
                    self._screen_backend = self.screen_engine.backend_name
            elif mode not in ("screen", "video_audio"):
                self._screen_backend = "standby"
                self.screen_engine.release_webcam()
        return True

    def set_demo_mode(self, enabled: bool) -> bool:
        with self._lock:
            self.cfg.demo_mode = bool(enabled)
            self.cfg.save()
            demo = self.cfg.demo_mode
        if not demo and not self._released:
            self._submit_coro(self._ping_both(fetch_config=True))
        return demo

    def set_lan_remote(self, enabled: bool) -> bool:
        with self._lock:
            self.cfg.lan_remote_enabled = bool(enabled)
            self.cfg.save()
            return self.cfg.lan_remote_enabled

    def set_minimize_to_tray(self, enabled: bool) -> bool:
        with self._lock:
            self.cfg.minimize_to_tray = bool(enabled)
            self.cfg.save()
            return self.cfg.minimize_to_tray

    def set_power(self, on: bool) -> bool:
        with self._lock:
            self._power_on = bool(on)
        self._submit_coro(self._send_power_coro(bool(on)))
        return True

    def toggle_release(self) -> bool:
        with self._lock:
            self._released = not self._released
            rel = self._released
        if rel:
            self.audio_engine.stop()
            with self._lock:
                self._mode = "idle"
            self._submit_coro(self.udp.close())
        else:
            self._submit_coro(self.udp.start())
            self._submit_coro(self._ping_both(fetch_config=True))
        return rel

    def set_language(self, lang: str) -> str:
        with self._lock:
            self.cfg.language = "en" if lang == "en" else "it"
            self.cfg.save()
            return self.cfg.language

    def set_fixture_mode(self, mode: str) -> bool:
        with self._lock:
            if mode in ("stereo", "unified", "pingpong"):
                self.cfg.fixture_mode = mode
                self.cfg.save()
        return True

    def set_preview_raw(self, raw: bool) -> bool:
        with self._lock:
            self._preview_raw = bool(raw)
        return True

    def set_global_bounds(self, max_cap: int, min_floor: int) -> bool:
        with self._lock:
            self.cfg.max_brightness_cap = max(10, min(100, int(max_cap)))
            self.cfg.min_visibility_floor = max(10, min(60, int(min_floor)))
            self.cfg.save()
        return True

    def set_normal_light(self, kelvin: int, brightness: int, balance: int) -> bool:
        with self._lock:
            self.cfg.normal_kelvin = max(2200, min(6500, int(kelvin)))
            self.cfg.normal_brightness = max(1, min(100, int(brightness)))
            self.cfg.normal_balance = max(-100, min(100, int(balance)))
            self.cfg.save()
        if not self._power_on:
            self.set_power(True)
        self.set_mode("normal")
        return True

    def set_screen_options(self, opts: dict[str, Any]) -> bool:
        switched_to_webcam = False
        with self._lock:
            if "monitor_index" in opts:
                self.cfg.screen_monitor_index = int(opts["monitor_index"])
            if "video_source" in opts and opts["video_source"] in ("monitor", "webcam", "phone_cam"):
                new_src = str(opts["video_source"])
                if new_src != "webcam":
                    self.screen_engine.release_webcam()
                else:
                    switched_to_webcam = True
                self.cfg.screen_video_source = new_src
            if "webcam_index" in opts:
                new_idx = max(0, int(opts["webcam_index"]))
                if new_idx != self.cfg.screen_webcam_index:
                    self.screen_engine.release_webcam()
                self.cfg.screen_webcam_index = new_idx
            if "cam_crop_pct" in opts:
                self.cfg.screen_cam_crop_pct = max(0, min(35, int(opts["cam_crop_pct"])))
            if "intensity_mode" in opts and opts["intensity_mode"] in ("bright", "mid", "dim"):
                self.cfg.screen_intensity_mode = str(opts["intensity_mode"])
            if "smoothing" in opts:
                self.cfg.screen_smoothing = max(0.0, min(0.85, float(opts["smoothing"])))
            if "saturation_bias" in opts:
                self.cfg.screen_saturation_bias = max(0.5, min(2.2, float(opts["saturation_bias"])))
            if "bg_priority" in opts:
                self.cfg.screen_bg_priority = max(0.0, min(1.0, float(opts["bg_priority"])))
            if "auto_crop" in opts:
                self.cfg.screen_auto_crop = bool(opts["auto_crop"])
            if "backlight_immersivo" in opts:
                self.cfg.backlight_immersivo = bool(opts["backlight_immersivo"])
            if "screen_anti_white" in opts:
                self.cfg.screen_anti_white = bool(opts["screen_anti_white"])
            if "screen_anti_white_strength" in opts:
                self.cfg.screen_anti_white_strength = max(0, min(100, int(opts["screen_anti_white_strength"])))
            if "screen_regia_mode" in opts:
                self.cfg.screen_regia_mode = bool(opts["screen_regia_mode"])
            if "screen_ignore_mask" in opts and opts["screen_ignore_mask"] in ("none", "cinema_subs", "gaming_hud"):
                self.cfg.screen_ignore_mask = str(opts["screen_ignore_mask"])
            self.cfg.save()
        if switched_to_webcam:
            # Lazily enumerate webcams outside the lock only when user explicitly selects webcam mode
            list_webcams()
        return True

    def refresh_webcams(self) -> list[dict[str, int | str]]:
        """Explicitly refresh cached webcam list on user request (never runs at startup)."""
        return list_webcams(force_refresh=True)

    def set_video_audio_balance(self, balance: float) -> bool:
        with self._lock:
            self.cfg.video_audio_balance = max(0.0, min(1.0, float(balance)))
            self.cfg.save()
        return True

    def ingest_phone_cam_jpeg(self, jpeg_bytes: bytes) -> bool:
        return self.screen_engine.push_phone_frame_jpeg(jpeg_bytes)

    def set_audio_options(self, opts: dict[str, Any]) -> bool:
        restart_dev = False
        with self._lock:
            if "device_name" in opts and opts["device_name"] != self.cfg.audio_device_name:
                self.cfg.audio_device_name = str(opts["device_name"])
                restart_dev = self._mode == "audio"
            if "mode" in opts:
                self.cfg.audio_mode = str(opts["mode"])
            if "palette" in opts:
                self.cfg.audio_palette = str(opts["palette"])
            if "punchiness" in opts:
                self.cfg.audio_punchiness = max(0.5, min(2.2, float(opts["punchiness"])))
            if "crossover_hz" in opts:
                self.cfg.audio_crossover_hz = max(60, min(260, int(opts["crossover_hz"])))
            if "treble_hz" in opts:
                self.cfg.audio_treble_hz = max(1500, min(5500, int(opts["treble_hz"])))
            if "sensitivity" in opts:
                self.cfg.audio_sensitivity = max(0.4, min(3.0, float(opts["sensitivity"])))
            if "beat_boost" in opts:
                self.cfg.audio_beat_boost = max(0.0, min(1.0, float(opts["beat_boost"])))
            if "drop_sensitivity" in opts:
                self.cfg.audio_drop_sensitivity = max(0, min(100, int(opts["drop_sensitivity"])))
            if "auto_genre" in opts:
                self.cfg.audio_auto_genre = bool(opts["auto_genre"])
            self.cfg.save()
        if restart_dev:
            self.audio_engine.stop()
            self.audio_engine.start(self.cfg.audio_device_name)
        return True

    def set_hide_media_title(self, hidden: bool) -> bool:
        with self._lock:
            self.cfg.hide_media_title = bool(hidden)
            self.cfg.save()
            return self.cfg.hide_media_title

    def tap_tempo(self) -> float:
        bpm = self.audio_engine.tap_tempo()
        with self._lock:
            self._bpm = bpm
            self._bpm_conf = 0.96
            self._bar_beat = 1
        return bpm

    def scale_bpm(self, factor: float) -> float:
        bpm = self.audio_engine.scale_bpm(factor)
        with self._lock:
            self._bpm = bpm
        return bpm

    def activate_scene(self, scene_id: str) -> bool:
        with self._lock:
            self._active_scene = scene_id
        self.set_mode("scene")
        return True

    def set_scene_options(self, speed: float, phase_lr: float, brightness: int) -> bool:
        with self._lock:
            self.cfg.scene_speed = max(0.2, min(3.0, float(speed)))
            self.cfg.scene_phase_lr = max(0.0, min(6.28, float(phase_lr)))
            self.cfg.scene_brightness = max(10, min(100, int(brightness)))
            self.cfg.save()
        return True

    def set_solid(self, left_hex: str, right_hex: str, dim: int) -> bool:
        lr = tuple(int(round(x * 255)) for x in hex_to_rgb01(left_hex))
        rr = tuple(int(round(x * 255)) for x in hex_to_rgb01(right_hex))
        with self._lock:
            self._solid_left = lr  # type: ignore[assignment]
            self._solid_right = rr  # type: ignore[assignment]
            self._solid_dim = max(1, min(100, int(dim)))
        self.set_mode("solid")
        return True

    def set_calibration_swatch(self, hex_color: str) -> bool:
        rgb = tuple(int(round(x * 255)) for x in hex_to_rgb01(hex_color))
        with self._lock:
            self._cal_rgb = rgb  # type: ignore[assignment]
        self.set_mode("calibrate")
        return True

    def update_glass_profile(self, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            cur = asdict(self.color_engine.profile)
            cur.update(patch)
            prof = GlassProfile.from_dict(cur)
            self.color_engine.set_profile(prof)
            self.cfg.set_profile(prof)
            self.cfg.save()
            return asdict(prof)

    def select_glass_profile(self, name: str) -> dict[str, Any]:
        with self._lock:
            if name in self.cfg.profiles:
                self.cfg.active_profile = name
                self.cfg.save()
                self.color_engine.set_profile(self.cfg.get_active_profile())
            return asdict(self.color_engine.profile)

    def update_a60_curve(self, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            cur = asdict(self.color_engine.curve)
            cur.update(patch)
            curve = WizA60Curve(
                shadow_15=[float(x) for x in cur["shadow_15"][:3]],
                midtone_50=[float(x) for x in cur["midtone_50"][:3]],
                bright_100=[float(x) for x in cur["bright_100"][:3]],
                gamma_r=float(cur["gamma_r"]),
                gamma_g=float(cur["gamma_g"]),
                gamma_b=float(cur["gamma_b"]),
                magenta_green_trim=float(cur["magenta_green_trim"]),
                white_output_mode=str(cur["white_output_mode"]),
            )
            self.color_engine.set_curve(curve)
            curve.save()
            return asdict(curve)

    def reset_a60_curve(self) -> dict[str, Any]:
        with self._lock:
            curve = WizA60Curve()
            curve.save()
            self.color_engine.set_curve(curve)
            return asdict(curve)

    def save_ips(self, left_ip: str, right_ip: str) -> bool:
        with self._lock:
            self.cfg.left_ip = left_ip.strip()
            self.cfg.right_ip = right_ip.strip()
            self.cfg.save()
        self._submit_coro(self._ping_both(fetch_config=True))
        return True

    def swap_ips(self) -> dict[str, str]:
        with self._lock:
            self.cfg.left_ip, self.cfg.right_ip = self.cfg.right_ip, self.cfg.left_ip
            self.cfg.save()
            res = {"left_ip": self.cfg.left_ip, "right_ip": self.cfg.right_ip}
        self._submit_coro(self._ping_both(fetch_config=True))
        return res

    def set_advanced_net(self, max_fps: int, deadband_de: float) -> bool:
        with self._lock:
            self._max_fps_cap = max(6, min(13, int(max_fps)))
            self._deadband_de_100 = max(0.0, min(10.0, float(deadband_de)))
        return True

    def ping_now(self) -> bool:
        self._submit_coro(self._ping_both(fetch_config=True))
        return True

    def set_latency_trim(self, left_ms: float, right_ms: float) -> bool:
        lm = max(-50.0, min(50.0, float(left_ms)))
        rm = max(-50.0, min(50.0, float(right_ms)))
        with self._lock:
            self.cfg.manual_delay_offset_left_ms = round(lm, 1)
            self.cfg.manual_delay_offset_right_ms = round(rm, 1)
            self.cfg.save()
            lip, rip = self.cfg.left_ip, self.cfg.right_ip
        self.udp.set_manual_delay_offset(lip, lm)
        self.udp.set_manual_delay_offset(rip, rm)
        return True

    def calibrate_latency_now(self) -> bool:
        """Burst-ping both bulbs (5 samples each) to refresh per-bulb median RTT profile."""
        if self._lat_cal_busy or self._released:
            return False
        self._lat_cal_busy = True

        async def _burst() -> None:
            try:
                if self.cfg.demo_mode:
                    await asyncio.sleep(0.35)
                    return
                for _ in range(5):
                    await self._ping_both(fetch_config=False)
                    await asyncio.sleep(0.08)
                with self._lock:
                    lip, rip = self.cfg.left_ip, self.cfg.right_ip
                self.udp.compute_dispatch_schedule([lip, rip])
            finally:
                self._lat_cal_busy = False

        self._submit_coro(_burst())
        return True

    def scan_network(self) -> bool:
        if self._scan_busy or self._released:
            return False
        self._scan_busy = True
        self._discovered = []
        self._scan_status = "Scanning..."

        async def _job() -> None:
            try:
                bulbs: list[DiscoveredBulb] = await self.udp.scan_network(
                    log_cb=lambda m: self._set_scan_status(m),
                    unicast_fallback=True,
                )
                with self._lock:
                    self._discovered = [
                        {
                            "ip": b.ip,
                            "mac": b.mac,
                            "module_name": b.module_name,
                            "fw_version": b.fw_version,
                            "rssi": b.rssi,
                            "state": b.state_label,
                        }
                        for b in bulbs
                    ]
            finally:
                self._scan_busy = False

        self._submit_coro(_job())
        return True

    def _set_scan_status(self, msg: str) -> None:
        with self._lock:
            self._scan_status = msg

    def run_diagnostic(self) -> bool:
        if self._diag_busy or self._released:
            return False
        self._diag_busy = True
        self._diag_progress = 0
        self._diag_logs = []

        async def _job() -> None:
            try:
                res = await self.udp.run_full_diagnostic(
                    self.cfg.left_ip,
                    self.cfg.right_ip,
                    log_cb=lambda m: self._append_diag(m),
                    progress_cb=lambda v: self._set_diag_prog(v),
                )
                with self._lock:
                    for side in ("left", "right"):
                        if side in res:
                            self._telem[side] = res[side]
            finally:
                self._diag_busy = False

        self._submit_coro(_job())
        return True

    def _append_diag(self, msg: str) -> None:
        with self._lock:
            self._diag_logs.append(msg)

    def _set_diag_prog(self, val: int) -> None:
        with self._lock:
            self._diag_progress = val

    def geocode_city(self, city: str) -> bool:
        def _on_geo(label: str, lat: float, lon: float) -> None:
            with self._lock:
                self.cfg.weather_city = label
                self.cfg.circadian_lat = lat
                self.cfg.circadian_lon = lon
                self.cfg.save()
                self.scene_engine.lat = lat
                self.scene_engine.lon = lon

        self.weather_service.geocode_and_refresh_async(city, self.cfg.language, _on_geo)
        return True

    def refresh_weather(self) -> bool:
        self._last_weather_poll = time.monotonic()
        self.weather_service.refresh_async(self.cfg.circadian_lat, self.cfg.circadian_lon, self.cfg.weather_city)
        return True

    def set_weather_interval(self, minutes: int) -> int:
        allowed = {0, 5, 10, 15, 30}
        val = int(minutes) if int(minutes) in allowed else 10
        with self._lock:
            self.cfg.weather_refresh_minutes = val
            self.cfg.save()
        return val

    def set_coords(self, lat: float, lon: float) -> bool:
        with self._lock:
            self.cfg.circadian_lat = float(lat)
            self.cfg.circadian_lon = float(lon)
            self.scene_engine.lat = float(lat)
            self.scene_engine.lon = float(lon)
            self.cfg.save()
        return True

    def set_astro_sim(self, running: bool, minutes: int | None = None) -> bool:
        with self._lock:
            self._astro_sim_running = bool(running)
            if running:
                self._astro_sim_start_t = time.monotonic()
                if self._mode != "scene":
                    self._mode = "scene"
                    self._active_scene = "circadian"
            elif minutes is not None:
                self._astro_sim_hour = max(0, min(1439, int(minutes))) / 60.0
            else:
                self._astro_sim_hour = None
        return True

    def set_temp_sim(self, temp_c: float | None = None) -> float | None:
        with self._lock:
            if temp_c is None:
                self._sim_temp_c = None
                return None
            val = max(-5.0, min(40.0, float(temp_c)))
            self._sim_temp_c = round(val, 1)
            self._active_scene = "live_temperature"
            if self._mode != "scene":
                self._mode = "scene"
            return self._sim_temp_c

    def set_radar_sim(self, mmh: float | None = None) -> float | None:
        with self._lock:
            if mmh is None:
                self._sim_radar_mmh = None
                return None
            val = max(0.0, min(20.0, float(mmh)))
            self._sim_radar_mmh = round(val, 1)
            self._active_scene = "live_radar"
            if self._mode != "scene":
                self._mode = "scene"
            return self._sim_radar_mmh

    def start_sleep_timer(self, minutes: int) -> bool:
        self.sleep_timer.start(max(1, int(minutes)))
        return True

    def start_scene_timer(self, minutes: int, action: str) -> bool:
        self.scene_timer.start(max(1, int(minutes)), action)
        return True

    def cancel_timers(self) -> bool:
        self.sleep_timer.cancel()
        self.scene_timer.cancel()
        self.sunrise_ramp.cancel()
        return True

    def save_schedule_rules(self, rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
        with self._lock:
            parsed = [ScheduleRule.from_dict(r) for r in rules]
            self._rules = parsed
            self.cfg.schedule_rules = [r.to_dict() for r in parsed]
            self.cfg.save()
            return self.cfg.schedule_rules

    def set_presence_options(self, opts: dict[str, Any]) -> bool:
        with self._lock:
            if "enabled" in opts:
                self.cfg.presence_enabled = bool(opts["enabled"])
            if "phone_ip" in opts:
                self.cfg.presence_phone_ip = str(opts["phone_ip"]).strip()
            if "phone_mac" in opts:
                self.cfg.presence_phone_mac = str(opts["phone_mac"]).strip().upper()
            if "idle_minutes" in opts:
                self.cfg.presence_idle_minutes = max(5, min(60, int(opts["idle_minutes"])))
            if "wifi_sensitivity" in opts:
                self.cfg.presence_wifi_sensitivity = max(0.0, min(1.0, float(opts["wifi_sensitivity"])))
            if "welcome_action" in opts:
                self.cfg.presence_welcome_action = str(opts["welcome_action"])
            if "away_action" in opts:
                self.cfg.presence_away_action = str(opts["away_action"])
            if "night_motion_light" in opts:
                self.cfg.presence_night_motion_light = bool(opts["night_motion_light"])
            if "room_key_mode" in opts:
                self.cfg.presence_room_key_mode = bool(opts["room_key_mode"])
            if "room_radius" in opts:
                self.cfg.presence_room_radius = max(0, min(100, int(opts["room_radius"])))
            if "room_baseline_rtt_ms" in opts:
                self.cfg.presence_room_baseline_rtt_ms = max(0.0, float(opts["room_baseline_rtt_ms"]))
            self.cfg.save()
        return True

    def calibrate_phone_room_baseline(self) -> float:
        """Record baseline in-room RTT for the Smartphone Digital Room Key."""
        if self.cfg.demo_mode:
            baseline = 12.0
        else:
            samples: list[float] = []
            for _ in range(3):
                ok, rtt = probe_phone_multi_protocol(self.cfg.presence_phone_ip, self.cfg.presence_phone_mac)
                if ok and rtt is not None:
                    samples.append(rtt)
                time.sleep(0.15)
            baseline = round(sum(samples) / len(samples), 1) if samples else 18.0
        with self._lock:
            self.cfg.presence_room_baseline_rtt_ms = baseline
            self.cfg.presence_room_key_mode = True
            self.cfg.save()
        return baseline

    def simulate_phone_key(self, state: str | None = None) -> str:
        return self.presence_engine.cycle_simulated_key_state(state)

    def simulate_presence_motion(self, side: str = "left") -> bool:
        self.presence_engine.trigger_simulated_motion(side)
        return True

    def scan_wifi_devices(self) -> bool:
        self.presence_engine.set_scan_busy(True)

        async def _job() -> None:
            devices = await asyncio.to_thread(scan_wifi_devices)
            self.presence_engine.set_scan_results(devices)

        self._submit_coro(_job())
        return True

    def shutdown(self) -> None:
        self._running = False
        self.audio_engine.stop()
        self.screen_engine.close()
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)
        self._net_thread.join(timeout=1.5)
        self._render_thread.join(timeout=1.5)


def get_asset_path(name: str) -> Path:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        return base / "assets" / name
    return Path(__file__).resolve().parents[2] / "assets" / name
