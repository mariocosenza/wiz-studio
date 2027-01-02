# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""Persistent configuration and glass profile management for WiZ Studio."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_LEFT_IP = "192.168.1.101"
DEFAULT_RIGHT_IP = "192.168.1.102"
WIZ_PORT = 38899


def get_app_data_dir() -> Path:
    """Return directory where config.json and profiles are persisted."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


CONFIG_PATH = get_app_data_dir() / "config.json"
CURVE_PATH = get_app_data_dir() / "wiz_a60_curve.json"


@dataclass
class GlassProfile:
    name: str = "Vetro Satinato Giallo (Copertura Totale)"
    preset: str = "Vetro Satinato Giallo"
    enabled: bool = True
    tint_hex: str = "#E0B836"
    tint_strength: float = 0.85
    opacity: float = 0.75
    min_dimming: int = 32
    gamma: float = 0.84
    chroma_boost: float = 1.42
    rgb_gain: list[float] = field(default_factory=lambda: [0.42, 0.62, 1.00])
    rgb_offset: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    ceiling_hex: str = "#EAECEF"
    front_wall_hex: str = "#E6E8EC"
    wall_left_hex: str = "#E6E8EC"
    wall_right_hex: str = "#E6E8EC"
    furniture_hex: str = "#8C7B6B"
    furniture_left_hex: str = "#8C7B6B"
    furniture_right_hex: str = "#8C7B6B"
    reflection_comp: float = 0.25
    deep_blue_comp: bool = True
    cool_white_helper: bool = True
    full_satin_cover: bool = True

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GlassProfile:
        gain = data.get("rgb_gain", [0.42, 0.62, 1.00])
        offset = data.get("rgb_offset", [0.0, 0.0, 0.0])
        return cls(
            name=str(data.get("name", "Custom")),
            preset=str(data.get("preset", "Custom")),
            enabled=bool(data.get("enabled", True)),
            tint_hex=str(data.get("tint_hex", "#E0B836")),
            tint_strength=float(data.get("tint_strength", 0.85)),
            opacity=float(data.get("opacity", 0.78)),
            min_dimming=int(data.get("min_dimming", 35)),
            gamma=float(data.get("gamma", 0.84)),
            chroma_boost=float(data.get("chroma_boost", 1.42)),
            rgb_gain=[float(x) for x in gain[:3]] if len(gain) >= 3 else [0.42, 0.62, 1.00],
            rgb_offset=[float(x) for x in offset[:3]] if len(offset) >= 3 else [0.0, 0.0, 0.0],
            ceiling_hex=str(data.get("ceiling_hex", "#EAECEF")),
            front_wall_hex=str(data.get("front_wall_hex", "#E6E8EC")),
            wall_left_hex=str(data.get("wall_left_hex", "#E6E8EC")),
            wall_right_hex=str(data.get("wall_right_hex", "#E6E8EC")),
            furniture_hex=str(data.get("furniture_hex", "#8C7B6B")),
            furniture_left_hex=str(data.get("furniture_left_hex", data.get("furniture_hex", "#8C7B6B"))),
            furniture_right_hex=str(data.get("furniture_right_hex", data.get("furniture_hex", "#8C7B6B"))),
            reflection_comp=float(data.get("reflection_comp", 0.25)),
            deep_blue_comp=bool(data.get("deep_blue_comp", False)),
            cool_white_helper=bool(data.get("cool_white_helper", False)),
            full_satin_cover=bool(data.get("full_satin_cover", False)),
        )


DEFAULT_PROFILES: dict[str, GlassProfile] = {
    "Vetro Satinato Giallo (Copertura Totale)": GlassProfile(
        name="Vetro Satinato Giallo (Copertura Totale)",
        preset="Vetro Satinato Giallo",
        enabled=True,
        tint_hex="#E0B836",
        tint_strength=0.85,
        opacity=0.75,
        min_dimming=32,
        gamma=0.84,
        chroma_boost=1.42,
        rgb_gain=[0.42, 0.62, 1.00],
        rgb_offset=[0.0, 0.0, 0.0],
        deep_blue_comp=True,
        cool_white_helper=True,
        full_satin_cover=True,
    ),
    "Movie Night Corrected": GlassProfile(
        name="Movie Night Corrected",
        preset="Warm Amber",
        enabled=True,
        tint_hex="#D99F45",
        tint_strength=0.72,
        opacity=0.48,
        min_dimming=20,
        gamma=0.86,
        chroma_boost=1.35,
        rgb_gain=[0.92, 1.00, 1.42],
        rgb_offset=[0.0, 0.0, 0.01],
        deep_blue_comp=False,
        cool_white_helper=False,
        full_satin_cover=False,
    ),
    "Daytime High-Output": GlassProfile(
        name="Daytime High-Output",
        preset="Vintage Yellow",
        enabled=True,
        tint_hex="#E6C260",
        tint_strength=0.58,
        opacity=0.62,
        min_dimming=35,
        gamma=0.78,
        chroma_boost=1.18,
        rgb_gain=[0.98, 1.02, 1.28],
        rgb_offset=[0.0, 0.0, 0.0],
        deep_blue_comp=False,
        cool_white_helper=True,
        full_satin_cover=True,
    ),
    "Raw Uncorrected": GlassProfile(
        name="Raw Uncorrected",
        preset="Frosted White",
        enabled=False,
        tint_hex="#FFFFFF",
        tint_strength=0.0,
        opacity=0.0,
        min_dimming=10,
        gamma=1.0,
        chroma_boost=1.0,
        rgb_gain=[1.0, 1.0, 1.0],
        rgb_offset=[0.0, 0.0, 0.0],
        deep_blue_comp=False,
        cool_white_helper=False,
        full_satin_cover=False,
    ),
}


@dataclass
class AppConfig:
    left_ip: str = DEFAULT_LEFT_IP
    right_ip: str = DEFAULT_RIGHT_IP
    port: int = WIZ_PORT
    language: str = "it"  # "it" | "en"
    show_first_run_tip: bool = True
    fixture_mode: str = "stereo"  # "stereo" | "unified" | "pingpong"
    target_fps: int = 20
    delta_e_threshold: float = 0.012
    manual_delay_offset_left_ms: float = 0.0  # -50..+50ms manual latency sync trim
    manual_delay_offset_right_ms: float = 0.0
    # Normal light defaults
    normal_kelvin: int = 4500  # Clamped strictly to WiZ A60 native 2200K..6500K
    normal_brightness: int = 90
    normal_balance: int = 0  # -100 (left only) .. 0 (even) .. +100 (right only)
    # Global brightness bounds
    max_brightness_cap: int = 85
    min_visibility_floor: int = 32
    # Screen sync
    screen_video_source: str = "monitor"  # "monitor" | "webcam" | "phone_cam"
    screen_webcam_index: int = 0
    screen_cam_crop_pct: int = 0  # 0..35% TV framing margin crop for camera sources
    screen_monitor_index: int = 0
    screen_center_overlap: float = 0.0  # Strict 50/50 split — zero beam overlap
    screen_intensity_mode: str = "mid"  # "bright" (45-100) | "mid" (25-75) | "dim" (15-40)
    screen_smoothing: float = 0.65
    screen_bg_priority: float = 0.85  # Edge-weighting: 0 = full half, 1 = outer background borders
    screen_auto_crop: bool = True
    screen_saturation_bias: float = 1.25
    screen_target_process: str = ""
    backlight_immersivo: bool = True  # Low-glare 12-38% cinema bias-lighting mode
    screen_anti_white: bool = True  # 12-bin hue voting & zero white LEDs guard
    screen_anti_white_strength: int = 80  # 0..100% saturation threshold strength
    screen_regia_mode: bool = True  # Adaptive Cinema Regia (same-hue glide / cut snap)
    screen_ignore_mask: str = "cinema_subs"  # "none" | "cinema_subs" | "gaming_hud"
    lan_remote_enabled: bool = False  # Bind FastAPI on 0.0.0.0:8765 for phone remote (off by default)
    demo_mode: bool = False  # Virtual dual WiZ A60 demo mode (zero UDP traffic)
    minimize_to_tray: bool = True  # Hide to native System Tray on close
    # Hybrid Video + Audio mode
    video_audio_balance: float = 0.45  # 0 = pure Video, 1 = pure Audio
    # Scene playback controls
    scene_speed: float = 1.0
    scene_phase_lr: float = 0.0
    scene_brightness: int = 90
    auto_watcher_enabled: bool = False
    auto_watcher_processes: list[str] = field(default_factory=lambda: ["vlc.exe", "mpv.exe"])
    # Audio DSP
    audio_mode: str = "stereo_pan"  # "stereo_pan" | "bass_treble" | "spectral_flow"
    audio_palette: str = "cyberpunk_stereo"
    audio_punchiness: float = 0.72
    audio_crossover_hz: int = 140
    audio_treble_hz: int = 2200
    audio_sensitivity: float = 1.35
    audio_beat_boost: float = 0.55
    audio_drop_sensitivity: int = 70  # 0..100% DROP surge detector sensitivity
    audio_auto_genre: bool = True  # Auto-adapt lighting style to detected genre/dialogue
    hide_media_title: bool = False  # Privacy toggle to mask Windows Media Session track title
    audio_device_name: str = ""
    active_profile: str = "Vetro Satinato Giallo (Copertura Totale)"
    profiles: dict[str, dict[str, Any]] = field(
        default_factory=lambda: {k: asdict(v) for k, v in DEFAULT_PROFILES.items()}
    )
    circadian_lat: float = 41.9028
    circadian_lon: float = 12.4964
    weather_city: str = "Rome, IT"
    weather_refresh_minutes: int = 10  # 0=manual, 5, 10 (default), 15, 30
    start_with_windows: bool = False
    hotkeys_enabled: bool = True
    sleep_fade_minutes: int = 15
    schedule_rules: list[dict[str, Any]] = field(default_factory=list)
    # 3-Node PC + Wi-Fi Spatial Presence & Motion Sense (IPs/MACs stay local in config.json)
    presence_enabled: bool = False
    presence_phone_ip: str = ""
    presence_phone_mac: str = ""
    presence_idle_minutes: int = 20  # 5..60 min
    presence_wifi_sensitivity: float = 0.65  # 0.0..1.0
    presence_welcome_action: str = "normal"  # normal | relax_2200 | bright_4500 | scene:aurora
    presence_away_action: str = "off"  # off | night_1 | release
    presence_night_motion_light: bool = True
    presence_room_key_mode: bool = False  # Digital Room Key proximity threshold
    presence_room_baseline_rtt_ms: float = 0.0
    presence_room_radius: int = 55  # 0=Stanza Stretta .. 100=Tutta la Casa

    def get_active_profile(self) -> GlassProfile:
        raw = self.profiles.get(self.active_profile)
        if isinstance(raw, dict):
            return GlassProfile.from_dict(raw)
        fallback = DEFAULT_PROFILES["Vetro Satinato Giallo (Copertura Totale)"]
        return GlassProfile.from_dict(asdict(fallback))

    def set_profile(self, profile: GlassProfile) -> None:
        self.profiles[profile.name] = asdict(profile)
        self.active_profile = profile.name

    def delete_profile(self, name: str) -> None:
        if name in self.profiles and len(self.profiles) > 1:
            del self.profiles[name]
            if self.active_profile == name:
                self.active_profile = next(iter(self.profiles.keys()))

    def save(self, path: Path | None = None) -> None:
        target = path or CONFIG_PATH
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as fh:
            json.dump(asdict(self), fh, indent=2)

    @classmethod
    def load(cls, path: Path | None = None) -> AppConfig:
        target = path or CONFIG_PATH
        if not target.exists():
            cfg = cls()
            cfg.save(target)
            return cfg
        try:
            with target.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            cfg = cls()
            return cfg

        defaults = asdict(cls())
        merged = {**defaults, **{k: v for k, v in data.items() if k in defaults}}
        if not merged.get("profiles"):
            merged["profiles"] = {k: asdict(v) for k, v in DEFAULT_PROFILES.items()}
        elif "Vetro Satinato Giallo (Copertura Totale)" not in merged["profiles"]:
            merged["profiles"] = {
                "Vetro Satinato Giallo (Copertura Totale)": asdict(
                    DEFAULT_PROFILES["Vetro Satinato Giallo (Copertura Totale)"]
                ),
                **merged["profiles"],
            }
        if merged["active_profile"] not in merged["profiles"]:
            merged["active_profile"] = next(iter(merged["profiles"].keys()))
        if not merged.get("schedule_rules"):
            from .timer_scheduler import default_schedule_rules

            merged["schedule_rules"] = default_schedule_rules()
        return cls(**merged)
