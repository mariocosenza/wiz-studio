# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""36 spatial dual-bulb shader scenes, normal light generator, and directional fixture modes."""

from __future__ import annotations

import datetime
import math
import random
from dataclasses import dataclass

from .color_engine import blend_higher_chroma_rgb, kelvin_to_rgb255, lerp_rgb_oklab, oklch_to_srgb255


@dataclass
class BulbFrame:
    left_rgb: tuple[int, int, int]
    left_dimming: int
    right_rgb: tuple[int, int, int]
    right_dimming: int


@dataclass(frozen=True)
class SceneMeta:
    scene_id: str
    category: str  # "nature" | "scifi" | "relax" | "party" | "weather" | "astro"
    title_it: str
    desc_it: str
    title_en: str
    desc_en: str


# Exact 36 spatial Left/Right scenes
SCENE_CATALOG: list[SceneMeta] = [
    # ── Natura & Paesaggi (8) ────────────────────────────────────────────
    SceneMeta(
        "aurora",
        "nature",
        "Onda Aurora Boreale",
        "Onde Perlin verdi e viola che scorrono da sinistra a destra",
        "Boreal Aurora Wave",
        "Perlin green and violet waves drifting left to right",
    ),
    SceneMeta(
        "campfire",
        "nature",
        "Camino Asimmetrico",
        "Sfarfallio organico indipendente di braci su SX e DX",
        "Asymmetric Campfire",
        "Independent organic Perlin ember flicker on Left and Right",
    ),
    SceneMeta(
        "thunderstorm",
        "nature",
        "Temporale in Movimento",
        "Blu tempesta con fulmini che saltano tra SX e DX",
        "Rolling Thunderstorm",
        "Storm-blue ambient with lightning jumping between sides",
    ),
    SceneMeta(
        "tramonto_golfo",
        "nature",
        "Tramonto sul Golfo",
        "Oro corallo caldo a sinistra, indaco serale profondo a destra",
        "Gulf Sunset",
        "Warm coral-gold Left fading to twilight indigo Right",
    ),
    SceneMeta(
        "marea_oceanica",
        "nature",
        "Marea Oceanica",
        "Onde turchesi bioluminescenti e blu mare alternate SX/DX",
        "Ocean Tide",
        "Slow bioluminescent teal and deep sea swells alternating sides",
    ),
    SceneMeta(
        "vento_pini",
        "nature",
        "Vento tra i Pini",
        "Verde smeraldo bosco e raggi dorati che oscillano nella stanza",
        "Wind in the Pines",
        "Dappled forest emerald and sunlit gold drifting softly",
    ),
    SceneMeta(
        "alba_alpina",
        "nature",
        "Alba Alpina",
        "Blu glaciale a destra che si scalda in oro-rosa a sinistra",
        "Alpine Dawn",
        "Crisp glacial blue Right warming into rose-gold horizon Left",
    ),
    SceneMeta(
        "deserto_stellato",
        "nature",
        "Deserto Stellato",
        "Cielo notturno blu profondo opposto a canyon terracotta caldo",
        "Starry Desert",
        "Deep midnight sky Left with warm terracotta canyon glow Right",
    ),
    # ── Cyberpunk, Sci-Fi & Gaming (7) ───────────────────────────────────
    SceneMeta(
        "cyberpunk",
        "scifi",
        "Cyberpunk Dual-Split",
        "Magenta neon a sinistra e ciano elettrico a destra sfalsati",
        "Cyberpunk Dual-Split",
        "Neon magenta Left / electric cyan Right breathing split",
    ),
    SceneMeta(
        "synthwave_outrun",
        "scifi",
        "Synthwave Outrun",
        "Viola tramonto retrò a sinistra e magenta elettrico a destra",
        "Synthwave Outrun",
        "Retro sunset violet Left / electric magenta Right",
    ),
    SceneMeta(
        "matrix_rain",
        "scifi",
        "Pioggia Digitale Matrix",
        "Cascate digitali verde smeraldo asincrone su SX e DX",
        "Matrix Digital Rain",
        "Async emerald digital cascades offset across Left and Right",
    ),
    SceneMeta(
        "warp_reactor",
        "scifi",
        "Reattore Warp",
        "Impulsi armonici blu antimateria in corsa da SX a DX",
        "Warp Reactor",
        "Harmonic antimatter blue pulses surging Left to Right",
    ),
    SceneMeta(
        "solar_flare",
        "scifi",
        "Brillamento Solare",
        "Archi di plasma ambra e cremisi alternati sui due lati",
        "Solar Flare",
        "Fiery amber and crimson plasma arcs alternating sides",
    ),
    SceneMeta(
        "portal_duo",
        "scifi",
        "Duo Portale (Blu & Arancio)",
        "Blu portale nitido a sinistra, arancio vivo a destra",
        "Portal Duo (Blue & Orange)",
        "Crisp portal blue Left, warm portal orange Right",
    ),
    SceneMeta(
        "deep_nebula",
        "scifi",
        "Nebulosa Profonda",
        "Viola cosmico, ciano e polvere d'oro in lenta evoluzione",
        "Deep Nebula",
        "Slowly shifting cosmic violet, cyan, and stardust gold",
    ),
    # ── Relax, Lettura & Atmosfera (7) ───────────────────────────────────
    SceneMeta(
        "antique_candle",
        "relax",
        "Lume di Candela Antico",
        "Fiamma calda ultra-dolce con oscillazione lieve",
        "Antique Candlelight",
        "Ultra-gentle warm flicker with low variance",
    ),
    SceneMeta(
        "midnight_lofi",
        "relax",
        "Mezzanotte Lo-Fi",
        "Lavanda morbida, indaco e rosa tenue in dissolvenza",
        "Midnight Lo-Fi",
        "Muted lavender, indigo, and soft rose cross-fades",
    ),
    SceneMeta(
        "rain_tokyo",
        "relax",
        "Pioggia a Tokyo",
        "Base blu ardesia con riflessi ambra neon lontani",
        "Rain in Tokyo",
        "Cool slate-blue rain base with distant neon amber glints",
    ),
    SceneMeta(
        "focus_studio",
        "relax",
        "Focus Studio Calibrato",
        "Bianco neutro anti-magenta bilanciato sulla curva A60",
        "Calibrated Studio Focus",
        "Anti-magenta daylight balanced via the WiZ A60 curve",
    ),
    SceneMeta(
        "salt_lamp",
        "relax",
        "Lampada di Sale",
        "Luce terracotta e corallo costante con respiro lieve",
        "Salt Lamp",
        "Steady warm terracotta glow with subtle L/R warmth",
    ),
    SceneMeta(
        "spa_breathing",
        "relax",
        "Spa & Respiro 4-7-8",
        "Guida respiratoria: 4s inspira, 7s trattieni, 8s espira",
        "Spa & 4-7-8 Breathing",
        "Guided breath wave: 4s inhale, 7s hold, 8s exhale",
    ),
    SceneMeta(
        "nordic_dusk",
        "relax",
        "Crepuscolo Nordico",
        "Toni pervinca sereni e luce artica soffusa",
        "Nordic Dusk",
        "Serene periwinkle and soft Arctic twilight tones",
    ),
    # ── Party & Dinamiche Spaziali (7) ───────────────────────────────────
    SceneMeta(
        "neon_pingpong",
        "party",
        "Ping-Pong Neon",
        "Impulso luminoso vivido che rimbalza tra SX e DX",
        "Neon Ping-Pong",
        "Vivid light pulse bouncing cleanly from Left to Right",
    ),
    SceneMeta(
        "oklab_rainbow",
        "party",
        "Deriva Arcobaleno OKLab",
        "Spettro continuo sfasato di 120° tra sinistra e destra",
        "OKLab Rainbow Drift",
        "Continuous spectrum wheel phase-shifted 120° L/R",
    ),
    SceneMeta(
        "disco_stereo",
        "party",
        "Febbre Disco Stereo",
        "Cambi colore netti e ritmici su entrambe le metà",
        "Stereo Disco Fever",
        "Snappy rhythmic color-block transitions across both halves",
    ),
    SceneMeta(
        "lava_lamp",
        "party",
        "Lampada Lava",
        "Bolle psichedeliche magenta, ambra e viola indipendenti",
        "Lava Lamp",
        "Slow magenta, amber, and violet blobs morphing independently",
    ),
    SceneMeta(
        "laser_sweep",
        "party",
        "Sweep Laser Club",
        "Scansioni taglienti smeraldo, ciano e blu elettrico",
        "Club Laser Sweep",
        "Sharp emerald, cyan, and electric blue sweeps across L/R",
    ),
    SceneMeta(
        "fireworks",
        "party",
        "Fuochi d'Artificio",
        "Notte scura con esplosioni colorate casuali su SX o DX",
        "Fireworks",
        "Dark night base with colorful bursts on Left or Right",
    ),
    SceneMeta(
        "synth_wave",
        "party",
        "Onda Sonora Sintetica",
        "Pulsazione ritmica stile bassline senza microfono",
        "Synthetic Sound Wave",
        "Smooth rhythmic bass-like pulse wave without audio input",
    ),
    # ── Live Environmental Sync (6) ──────────────────────────────────────
    SceneMeta(
        "live_weather",
        "weather",
        "Meteo Live Locale",
        "Condizioni meteo reali da Open-Meteo (zero API key)",
        "Live Local Weather",
        "Real-time local weather conditions from Open-Meteo",
    ),
    SceneMeta(
        "live_radar",
        "weather",
        "Radar Precipitazioni Live",
        "Intensità pioggia e temporali in mm/h dal radar",
        "Live Rain Radar",
        "Real-time rain and storm intensity pulses in mm/h",
    ),
    SceneMeta(
        "circadian",
        "astro",
        "Ciclo Solare Naturale",
        "Elevazione e azimut solare reale con bias SX/DX",
        "Natural Solar Cycle",
        "Real sun elevation & azimuth with Left/Right bias",
    ),
    SceneMeta(
        "lunar_cycle",
        "astro",
        "Ciclo Lunare & Fasi",
        "Luminosità notturna proporzionale alla fase lunare reale",
        "Lunar Phase Cycle",
        "Night brightness scaled by real lunar illumination %",
    ),
    SceneMeta(
        "twilight_sky",
        "astro",
        "Cielo Crepuscolare",
        "Golden Hour e Blue Hour sincronizzate col luogo",
        "Twilight Sky",
        "Tracks local civil & nautical golden/blue hours",
    ),
    SceneMeta(
        "combined_env",
        "weather",
        "Meteo + Ciclo Giorno/Notte",
        "Unisce temperatura cielo reale con pioggia e nuvole live",
        "Weather + Day/Night Mix",
        "Blends live sky cycle with rain/cloud/storm overlay",
    ),
    SceneMeta(
        "live_temperature",
        "weather",
        "Temperatura Esterna Live",
        "Temperatura reale a sinistra e percepita a destra (Open-Meteo)",
        "Live Outdoor Temperature",
        "Real temp Left and apparent feels-like temp Right (Open-Meteo)",
    ),
    # ── Colori Statici (10) ──────────────────────────────────────────────
    SceneMeta(
        "static_white_4500",
        "static",
        "Bianco Puro Calibrato (4500K)",
        "Luce bianca neutra anti-magenta costante",
        "Pure Calibrated White (4500K)",
        "Steady anti-magenta neutral white",
    ),
    SceneMeta(
        "static_cobalt",
        "static",
        "Blu Cobalto Profondo",
        "Blu intenso compensato per vetro giallo",
        "Deep Cobalt Blue",
        "Rich blue compensated for yellow cover",
    ),
    SceneMeta(
        "static_cyan",
        "static",
        "Ciano Elettrico",
        "Ciano saturo costante su entrambe le metà",
        "Electric Cyan",
        "Steady vivid cyan across both sides",
    ),
    SceneMeta(
        "static_emerald",
        "static",
        "Verde Smeraldo",
        "Verde puro bilanciato senza dominanti gialle",
        "Emerald Green",
        "Pure balanced green without yellow cast",
    ),
    SceneMeta(
        "static_amber",
        "static",
        "Ambra Dorata",
        "Luce ambra calda ed elegante fissa",
        "Golden Amber",
        "Steady warm golden amber glow",
    ),
    SceneMeta(
        "static_sunset_red",
        "static",
        "Rosso Tramonto",
        "Rosso corallo intenso costante nella stanza",
        "Sunset Red",
        "Steady rich coral-red illumination",
    ),
    SceneMeta(
        "static_magenta",
        "static",
        "Magenta Neon",
        "Magenta saturo uniforme ad alto contrasto",
        "Neon Magenta",
        "Steady high-contrast saturated magenta",
    ),
    SceneMeta(
        "static_amethyst",
        "static",
        "Viola Ametista",
        "Viola profondo calibrato senza sfumature rosate",
        "Amethyst Violet",
        "Deep calibrated violet glow",
    ),
    SceneMeta(
        "static_duo_contrast",
        "static",
        "Duo Contrasto (Magenta / Ciano)",
        "Magenta fisso a sinistra e ciano fisso a destra",
        "Contrast Duo (Magenta / Cyan)",
        "Solid magenta Left and solid cyan Right",
    ),
    SceneMeta(
        "static_duo_sunset",
        "static",
        "Duo Tramonto (Oro / Viola)",
        "Oro caldo fisso a sinistra e viola fisso a destra",
        "Sunset Duo (Gold / Violet)",
        "Solid warm gold Left and solid violet Right",
    ),
]

STATIC_COLOR_FRAMES: dict[str, tuple[tuple[int, int, int], tuple[int, int, int]]] = {
    "static_white_4500": ((255, 244, 230), (255, 244, 230)),
    "static_cobalt": ((0, 56, 255), (0, 56, 255)),
    "static_cyan": ((0, 229, 255), (0, 229, 255)),
    "static_emerald": ((0, 216, 88), (0, 216, 88)),
    "static_amber": ((255, 176, 0), (255, 176, 0)),
    "static_sunset_red": ((255, 59, 31), (255, 59, 31)),
    "static_magenta": ((255, 0, 168), (255, 0, 168)),
    "static_amethyst": ((138, 43, 255), (138, 43, 255)),
    "static_duo_contrast": ((255, 0, 168), (0, 229, 255)),
    "static_duo_sunset": ((255, 176, 0), (124, 42, 232)),
}

SCENE_NAMES: list[tuple[str, str]] = [(m.scene_id, m.title_it) for m in SCENE_CATALOG]
SCENE_META_MAP: dict[str, SceneMeta] = {m.scene_id: m for m in SCENE_CATALOG}


class Perlin1D:
    """Fast deterministic 1D Perlin/gradient noise generator."""

    def __init__(self, seed: int = 42) -> None:
        rng = random.Random(seed)
        perm = list(range(256))
        rng.shuffle(perm)
        self._p = perm + perm
        self._g = [rng.uniform(-1.0, 1.0) for _ in range(256)]

    @staticmethod
    def _fade(t: float) -> float:
        return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)

    def noise(self, x: float) -> float:
        xi = math.floor(x) & 255
        xf = x - math.floor(x)
        u = self._fade(xf)
        g0 = self._g[self._p[xi]]
        g1 = self._g[self._p[xi + 1]]
        return (g0 * xf) * (1.0 - u) + (g1 * (xf - 1.0)) * u

    def fbm(self, x: float, octaves: int = 3) -> float:
        total = 0.0
        amp = 0.5
        freq = 1.0
        norm = 0.0
        for _ in range(octaves):
            total += amp * self.noise(x * freq)
            norm += amp
            amp *= 0.5
            freq *= 2.02
        return total / norm if norm > 0 else 0.0


def solar_elevation_deg(lat: float, lon: float, dt: datetime.datetime | None = None) -> float:
    from .astro_sync import solar_elevation_deg as _se

    return _se(lat, lon, dt)


def make_normal_light_frame(kelvin: int, brightness: int, balance: int = 0) -> BulbFrame:
    """Create a clean everyday white BulbFrame clamped to WiZ A60 native 2200K..6500K."""
    rgb = kelvin_to_rgb255(max(2200, min(6500, int(kelvin))))
    base_dim = max(1, min(100, int(brightness)))
    bal = max(-100, min(100, int(balance)))
    l_scale = 1.0 - max(0.0, bal / 100.0) * 0.85
    r_scale = 1.0 - max(0.0, -bal / 100.0) * 0.85
    return BulbFrame(
        rgb,
        max(1, min(100, int(round(base_dim * l_scale)))),
        rgb,
        max(1, min(100, int(round(base_dim * r_scale)))),
    )


def apply_fixture_mode(frame: BulbFrame, mode: str, t: float) -> BulbFrame:
    """Apply Directional Fixture Mode with strict L/R color isolation in stereo/pingpong."""
    if mode == "unified":
        merged_rgb = blend_higher_chroma_rgb(frame.left_rgb, frame.right_rgb)
        peak_dim = max(frame.left_dimming, frame.right_dimming)
        return BulbFrame(merged_rgb, peak_dim, merged_rgb, peak_dim)
    if mode == "pingpong":
        pan = 0.5 + 0.5 * math.sin(t * 1.15)
        l_dim = int(round(frame.left_dimming * (0.28 + 0.72 * (1.0 - pan))))
        r_dim = int(round(frame.right_dimming * (0.28 + 0.72 * pan)))
        return BulbFrame(frame.left_rgb, max(10, l_dim), frame.right_rgb, max(10, r_dim))
    return frame


class SceneEngine:
    """Generates all 36 isolated dual-bulb shader scenes."""

    def __init__(self, lat: float = 41.9028, lon: float = 12.4964) -> None:
        self._p1 = Perlin1D(13)
        self._p2 = Perlin1D(79)
        self._p3 = Perlin1D(191)
        self._rng = random.Random(2027)
        self.lat = lat
        self.lon = lon
        # Thunderstorm state
        self._next_strike_t = 3.0
        self._strike_start_t = -10.0
        self._strike_side = 0
        self._strike_intensity = 0.0
        # Fireworks state
        self._next_fw_t = 1.0
        self._fw_start_t = -10.0
        self._fw_side = 0
        self._fw_color = (255, 80, 180)
        # Disco state
        self._last_disco_step = -1
        self._disco_l = (255, 0, 180)
        self._disco_r = (0, 230, 255)

    def sample(
        self,
        scene_id: str,
        t: float,
        fixture_mode: str = "stereo",
        *,
        speed: float = 1.0,
        phase_lr: float = 0.0,
        brightness: int = 100,
        astro_snap: object | None = None,
        weather_service: object | None = None,
        sim_temp_c: float | None = None,
        sim_radar_mmh: float | None = None,
    ) -> BulbFrame:
        from .astro_sync import (
            compute_astro_snapshot,
            sample_lunar_frame,
            sample_solar_frame,
            sample_twilight_frame,
        )

        ts = t * max(0.15, min(3.0, float(speed)))
        sid = scene_id
        # Environmental live scenes
        if sid in ("circadian", "lunar_cycle", "twilight_sky", "combined_env"):
            snap = astro_snap if astro_snap is not None else compute_astro_snapshot(self.lat, self.lon)
            if sid == "circadian":
                frame = sample_solar_frame(snap, ts)  # type: ignore[arg-type]
            elif sid == "lunar_cycle":
                frame = sample_lunar_frame(snap, ts)  # type: ignore[arg-type]
            elif sid == "twilight_sky":
                frame = sample_twilight_frame(snap, ts)  # type: ignore[arg-type]
            else:
                if weather_service is not None:
                    frame = weather_service.sample_combined_frame(snap, ts)  # type: ignore[attr-defined]
                else:
                    frame = sample_solar_frame(snap, ts)  # type: ignore[arg-type]
        elif sid == "live_weather":
            if weather_service is not None:
                frame = weather_service.sample_weather_frame(ts, astro=astro_snap)  # type: ignore[attr-defined]
            else:
                frame = BulbFrame((180, 218, 255), 82, (200, 228, 255), 82)
        elif sid == "live_radar":
            if weather_service is not None:
                frame = weather_service.sample_radar_frame(ts, astro=astro_snap, sim_radar_mmh=sim_radar_mmh)  # type: ignore[attr-defined]
            else:
                frame = BulbFrame((72, 98, 152), 48, (80, 108, 162), 48)
        elif sid in STATIC_COLOR_FRAMES:
            l_rgb, r_rgb = STATIC_COLOR_FRAMES[sid]
            frame = BulbFrame(l_rgb, 100, r_rgb, 100)
        elif sid == "live_temperature":
            if weather_service is not None:
                frame = weather_service.sample_temperature_frame(ts, sim_temp_c=sim_temp_c)  # type: ignore[attr-defined]
            else:
                from .weather_sync import temp_c_to_rgb

                t_val = 20.0 if sim_temp_c is None else float(sim_temp_c)
                frame = BulbFrame(temp_c_to_rgb(t_val), 78, temp_c_to_rgb(t_val - 0.5), 74)
        else:
            fn = getattr(self, f"_{sid}", None)
            if callable(fn):
                base_l = fn(ts)
                if abs(phase_lr) > 0.02:
                    base_r = fn(ts + float(phase_lr))
                    frame = BulbFrame(base_l.left_rgb, base_l.left_dimming, base_r.right_rgb, base_r.right_dimming)
                else:
                    frame = base_l
            else:
                frame = self._aurora(ts)

        scale = max(0.10, min(1.0, float(brightness) / 100.0))
        if scale < 0.999:
            frame = BulbFrame(
                frame.left_rgb,
                max(1, int(round(frame.left_dimming * scale))),
                frame.right_rgb,
                max(1, int(round(frame.right_dimming * scale))),
            )
        return apply_fixture_mode(frame, fixture_mode, ts)

    # ── Natura & Paesaggi ────────────────────────────────────────────────

    def _aurora(self, t: float) -> BulbFrame:
        def eval_pos(offset: float) -> tuple[tuple[int, int, int], int]:
            n1 = self._p1.fbm(t * 0.22 + offset, octaves=3)
            n2 = self._p2.fbm(t * 0.14 + offset * 1.6 + 10.0, octaves=2)
            hue_deg = 148.0 + n1 * 95.0 + 42.0 * math.sin(t * 0.28 + offset * 2.2)
            dim = int(round(max(25, min(95, 62 + 30 * math.sin(t * 0.35 + offset) + 18 * n1))))
            return oklch_to_srgb255(0.68 + 0.12 * n2, 0.16 + 0.07 * abs(n2), math.radians(hue_deg)), dim

        l_rgb, l_dim = eval_pos(0.0)
        r_rgb, r_dim = eval_pos(1.35)
        return BulbFrame(l_rgb, l_dim, r_rgb, r_dim)

    def _campfire(self, t: float) -> BulbFrame:
        def ember(p: Perlin1D, offset: float) -> tuple[tuple[int, int, int], int]:
            heat = max(0.0, min(1.0, 0.55 + 0.45 * p.fbm(t * 1.4 + offset, 3) + 0.28 * p.noise(t * 6.8 + offset * 3.1)))
            return lerp_rgb_oklab((210, 32, 6), (255, 148, 28), heat), int(round(max(22, min(98, 34 + 62 * heat))))

        l_rgb, l_dim = ember(self._p1, 0.0)
        r_rgb, r_dim = ember(self._p3, 17.3)
        return BulbFrame(l_rgb, l_dim, r_rgb, r_dim)

    def _thunderstorm(self, t: float) -> BulbFrame:
        if t >= self._next_strike_t:
            self._strike_start_t = t
            self._strike_side = self._rng.choice([0, 1])
            self._strike_intensity = self._rng.uniform(0.75, 1.0)
            self._next_strike_t = t + self._rng.uniform(2.6, 7.2)

        bl = 0.5 + 0.5 * self._p1.fbm(t * 0.35, 2)
        br = 0.5 + 0.5 * self._p2.fbm(t * 0.35 + 5.0, 2)
        base_l = lerp_rgb_oklab((10, 26, 78), (22, 58, 128), bl)
        base_r = lerp_rgb_oklab((10, 26, 78), (22, 58, 128), br)
        dim_l, dim_r = int(round(20 + 22 * bl)), int(round(20 + 22 * br))

        dt = t - self._strike_start_t
        if 0.0 <= dt < 0.85:

            def bolt(ldt: float) -> float:
                if ldt < 0.0:
                    return 0.0
                return min(
                    1.0,
                    (math.exp(-((ldt - 0.03) ** 2) / 0.0022) + 0.72 * math.exp(-((ldt - 0.21) ** 2) / 0.0045))
                    * self._strike_intensity,
                )

            ef, es = bolt(dt), bolt(dt - 0.13)
            el, er = (ef, es) if self._strike_side == 0 else (es, ef)
            base_l = lerp_rgb_oklab(base_l, (210, 232, 255), el)
            base_r = lerp_rgb_oklab(base_r, (210, 232, 255), er)
            dim_l, dim_r = max(dim_l, int(25 + 75 * el)), max(dim_r, int(25 + 75 * er))
        return BulbFrame(base_l, dim_l, base_r, dim_r)

    def _tramonto_golfo(self, t: float) -> BulbFrame:
        w = 0.5 + 0.5 * math.sin(t * 0.18)
        return BulbFrame(
            lerp_rgb_oklab((255, 118, 48), (255, 186, 78), w),
            int(round(68 + 18 * w)),
            lerp_rgb_oklab((36, 46, 138), (118, 52, 132), 1.0 - w * 0.5),
            int(round(46 + 16 * (1.0 - w))),
        )

    def _marea_oceanica(self, t: float) -> BulbFrame:
        sl = 0.5 + 0.5 * math.sin(t * 0.42)
        sr = 0.5 + 0.5 * math.sin(t * 0.42 + math.pi)
        return BulbFrame(
            lerp_rgb_oklab((8, 62, 118), (0, 218, 198), sl),
            int(round(36 + 52 * sl)),
            lerp_rgb_oklab((8, 62, 118), (0, 218, 198), sr),
            int(round(36 + 52 * sr)),
        )

    def _vento_pini(self, t: float) -> BulbFrame:
        nl = 0.5 + 0.5 * self._p1.fbm(t * 0.35, 3)
        nr = 0.5 + 0.5 * self._p2.fbm(t * 0.35 + 8.0, 3)
        return BulbFrame(
            lerp_rgb_oklab((18, 118, 58), (196, 188, 72), nl * 0.65),
            int(round(48 + 38 * nl)),
            lerp_rgb_oklab((18, 118, 58), (196, 188, 72), nr * 0.65),
            int(round(48 + 38 * nr)),
        )

    def _alba_alpina(self, t: float) -> BulbFrame:
        w = 0.5 + 0.5 * math.sin(t * 0.2)
        return BulbFrame(
            lerp_rgb_oklab((255, 162, 116), (255, 218, 178), w),
            int(round(62 + 22 * w)),
            lerp_rgb_oklab((72, 148, 255), (156, 206, 255), 1.0 - w * 0.4),
            int(round(56 + 18 * (1.0 - w))),
        )

    def _deserto_stellato(self, t: float) -> BulbFrame:
        tw = 0.5 + 0.5 * self._p1.noise(t * 1.1)
        return BulbFrame(
            lerp_rgb_oklab((14, 24, 78), (44, 62, 138), tw),
            int(round(32 + 20 * tw)),
            lerp_rgb_oklab((198, 78, 36), (255, 142, 68), 0.5 + 0.5 * math.sin(t * 0.28)),
            int(round(48 + 20 * (0.5 + 0.5 * math.sin(t * 0.28)))),
        )

    # ── Cyberpunk, Sci-Fi & Gaming ───────────────────────────────────────

    def _cyberpunk(self, t: float) -> BulbFrame:
        bl = 0.5 + 0.5 * math.sin(t * 1.05)
        br = 0.5 + 0.5 * math.sin(t * 1.05 + math.pi * 0.85)
        return BulbFrame(
            lerp_rgb_oklab((255, 18, 175), (130, 30, 255), 0.25 * math.sin(t * 0.45) ** 2),
            int(round(48 + 50 * bl)),
            lerp_rgb_oklab((0, 232, 255), (130, 30, 255), 0.20 * math.cos(t * 0.38) ** 2),
            int(round(48 + 50 * br)),
        )

    def _synthwave_outrun(self, t: float) -> BulbFrame:
        p = 0.5 + 0.5 * math.sin(t * 0.65)
        return BulbFrame(
            lerp_rgb_oklab((128, 18, 255), (255, 62, 132), p),
            int(round(58 + 38 * p)),
            lerp_rgb_oklab((255, 0, 178), (88, 28, 240), 1.0 - p),
            int(round(58 + 38 * (1.0 - p))),
        )

    def _matrix_rain(self, t: float) -> BulbFrame:
        dl = math.pow(0.5 + 0.5 * self._p1.noise(t * 3.4), 1.8)
        dr = math.pow(0.5 + 0.5 * self._p2.noise(t * 3.7 + 9.0), 1.8)
        return BulbFrame(
            lerp_rgb_oklab((0, 58, 24), (24, 255, 118), dl),
            int(round(26 + 70 * dl)),
            lerp_rgb_oklab((0, 58, 24), (24, 255, 118), dr),
            int(round(26 + 70 * dr)),
        )

    def _warp_reactor(self, t: float) -> BulbFrame:
        pl = math.pow(0.5 + 0.5 * math.sin(t * 2.1), 2.4)
        pr = math.pow(0.5 + 0.5 * math.sin(t * 2.1 - 1.15), 2.4)
        return BulbFrame(
            lerp_rgb_oklab((12, 42, 198), (112, 224, 255), pl),
            int(round(32 + 68 * pl)),
            lerp_rgb_oklab((12, 42, 198), (112, 224, 255), pr),
            int(round(32 + 68 * pr)),
        )

    def _solar_flare(self, t: float) -> BulbFrame:
        fl = math.pow(0.5 + 0.5 * self._p1.fbm(t * 1.8, 3), 1.5)
        fr = math.pow(0.5 + 0.5 * self._p3.fbm(t * 1.8 + 4.5, 3), 1.5)
        return BulbFrame(
            lerp_rgb_oklab((218, 22, 12), (255, 178, 22), fl),
            int(round(42 + 58 * fl)),
            lerp_rgb_oklab((218, 22, 12), (255, 178, 22), fr),
            int(round(42 + 58 * fr)),
        )

    def _portal_duo(self, t: float) -> BulbFrame:
        b = 0.5 + 0.5 * math.sin(t * 0.9)
        return BulbFrame((0, 168, 255), int(round(72 + 24 * b)), (255, 118, 0), int(round(72 + 24 * (1 - b))))

    def _deep_nebula(self, t: float) -> BulbFrame:
        nl = 0.5 + 0.5 * self._p1.fbm(t * 0.16, 3)
        nr = 0.5 + 0.5 * self._p2.fbm(t * 0.16 + 12.0, 3)
        return BulbFrame(
            lerp_rgb_oklab((118, 28, 212), (0, 212, 228), nl),
            int(round(44 + 34 * nl)),
            lerp_rgb_oklab((255, 186, 62), (118, 28, 212), nr),
            int(round(44 + 34 * nr)),
        )

    # ── Relax, Lettura & Atmosfera ───────────────────────────────────────

    def _antique_candle(self, t: float) -> BulbFrame:
        nl = 0.5 + 0.5 * self._p1.fbm(t * 1.2, 2)
        nr = 0.5 + 0.5 * self._p2.fbm(t * 1.15 + 3.0, 2)
        return BulbFrame(
            lerp_rgb_oklab((255, 126, 28), (255, 176, 72), nl * 0.6),
            int(round(36 + 18 * nl)),
            lerp_rgb_oklab((255, 126, 28), (255, 176, 72), nr * 0.6),
            int(round(36 + 18 * nr)),
        )

    def _midnight_lofi(self, t: float) -> BulbFrame:
        w = 0.5 + 0.5 * math.sin(t * 0.25)
        return BulbFrame(
            lerp_rgb_oklab((132, 108, 224), (72, 62, 168), w),
            int(round(42 + 18 * w)),
            lerp_rgb_oklab((218, 122, 168), (118, 92, 198), 1.0 - w),
            int(round(42 + 18 * (1.0 - w))),
        )

    def _rain_tokyo(self, t: float) -> BulbFrame:
        g = 0.5 + 0.5 * self._p1.fbm(t * 0.55, 2)
        return BulbFrame(
            lerp_rgb_oklab((52, 92, 152), (82, 132, 198), g),
            int(round(42 + 20 * g)),
            lerp_rgb_oklab((52, 92, 152), (255, 158, 56), math.pow(0.5 + 0.5 * math.sin(t * 0.7), 3.0) * 0.75),
            int(round(44 + 28 * math.pow(0.5 + 0.5 * math.sin(t * 0.7), 3.0))),
        )

    def _focus_studio(self, t: float) -> BulbFrame:
        # Pure neutral 5200K daylight balanced through the WiZ A60 anti-magenta curve
        rgb = kelvin_to_rgb255(5200)
        return BulbFrame(rgb, 96, rgb, 96)

    def _salt_lamp(self, t: float) -> BulbFrame:
        w = 0.5 + 0.5 * math.sin(t * 0.3)
        return BulbFrame(
            lerp_rgb_oklab((255, 106, 62), (255, 146, 86), w),
            int(round(50 + 10 * w)),
            lerp_rgb_oklab((255, 118, 68), (255, 156, 96), 1.0 - w),
            int(round(50 + 10 * (1.0 - w))),
        )

    def _spa_breathing(self, t: float) -> BulbFrame:
        # 4s inhale rise, 7s hold, 8s slow exhale (19s total cycle)
        c = t % 19.0
        if c < 4.0:
            env = c / 4.0
        elif c < 11.0:
            env = 1.0
        else:
            env = 1.0 - ((c - 11.0) / 8.0)
        env = max(0.0, min(1.0, env))
        rgb = lerp_rgb_oklab((42, 118, 168), (168, 232, 224), env)
        dim = int(round(30 + 60 * env))
        return BulbFrame(rgb, dim, rgb, dim)

    def _nordic_dusk(self, t: float) -> BulbFrame:
        w = 0.5 + 0.5 * math.sin(t * 0.2)
        return BulbFrame(
            lerp_rgb_oklab((108, 128, 212), (168, 184, 240), w),
            int(round(46 + 16 * w)),
            lerp_rgb_oklab((148, 138, 218), (92, 118, 198), w),
            int(round(46 + 16 * (1.0 - w))),
        )

    # ── Party & Dinamiche Spaziali ───────────────────────────────────────

    def _neon_pingpong(self, t: float) -> BulbFrame:
        s = math.sin(t * 2.6)
        el = max(0.0, s)
        er = max(0.0, -s)
        return BulbFrame((0, 238, 255), int(round(20 + 80 * el)), (255, 0, 182), int(round(20 + 80 * er)))

    def _oklab_rainbow(self, t: float) -> BulbFrame:
        hl = (t * 28.0) % 360.0
        hr = (hl + 120.0) % 360.0
        return BulbFrame(
            oklch_to_srgb255(0.70, 0.28, math.radians(hl)),
            88,
            oklch_to_srgb255(0.70, 0.28, math.radians(hr)),
            88,
        )

    def _disco_stereo(self, t: float) -> BulbFrame:
        palette = [(255, 0, 148), (0, 232, 255), (255, 206, 0), (132, 0, 255), (0, 255, 136), (255, 48, 48)]
        step = int(t * 2.2)
        if step != self._last_disco_step:
            self._last_disco_step = step
            self._disco_l = self._rng.choice(palette)
            self._disco_r = self._rng.choice([c for c in palette if c != self._disco_l])
        pulse = math.pow(1.0 - ((t * 2.2) % 1.0), 0.7)
        dim = int(round(42 + 58 * pulse))
        return BulbFrame(self._disco_l, dim, self._disco_r, dim)

    def _lava_lamp(self, t: float) -> BulbFrame:
        nl = 0.5 + 0.5 * self._p1.fbm(t * 0.24, 3)
        nr = 0.5 + 0.5 * self._p3.fbm(t * 0.22 + 11.0, 3)
        return BulbFrame(
            lerp_rgb_oklab((255, 0, 142), (255, 152, 0), nl),
            int(round(48 + 42 * nl)),
            lerp_rgb_oklab((138, 12, 255), (255, 78, 32), nr),
            int(round(48 + 42 * nr)),
        )

    def _laser_sweep(self, t: float) -> BulbFrame:
        phase = (t * 1.9) % 2.0
        if phase < 1.0:
            env = math.sin(phase * math.pi)
            return BulbFrame((0, 255, 138), int(round(20 + 80 * env)), (0, 68, 180), 26)
        env = math.sin((phase - 1.0) * math.pi)
        return BulbFrame((0, 68, 180), 26, (0, 232, 255), int(round(20 + 80 * env)))

    def _fireworks(self, t: float) -> BulbFrame:
        if t >= self._next_fw_t:
            self._fw_start_t = t
            self._fw_side = self._rng.choice([0, 1])
            self._fw_color = self._rng.choice(
                [(255, 42, 128), (255, 200, 32), (0, 232, 255), (156, 56, 255), (32, 255, 128)]
            )
            self._next_fw_t = t + self._rng.uniform(0.9, 2.6)
        l_rgb, r_rgb = (12, 16, 48), (12, 16, 48)
        l_dim, r_dim = 20, 20
        dt = t - self._fw_start_t
        if 0.0 <= dt < 0.75:
            env = math.exp(-dt * 4.2)
            if self._fw_side == 0:
                l_rgb = lerp_rgb_oklab(l_rgb, self._fw_color, env)
                l_dim = int(round(20 + 80 * env))
            else:
                r_rgb = lerp_rgb_oklab(r_rgb, self._fw_color, env)
                r_dim = int(round(20 + 80 * env))
        return BulbFrame(l_rgb, l_dim, r_rgb, r_dim)

    def _synth_wave(self, t: float) -> BulbFrame:
        beat = math.pow(max(0.0, math.sin(t * math.pi * 2.0)), 2.2)
        hl = (200.0 + 110.0 * math.sin(t * 0.4)) % 360.0
        hr = (hl + 140.0) % 360.0
        dim = int(round(28 + 72 * beat))
        return BulbFrame(
            oklch_to_srgb255(0.68 + 0.16 * beat, 0.27, math.radians(hl)),
            dim,
            oklch_to_srgb255(0.68 + 0.16 * beat, 0.27, math.radians(hr)),
            dim,
        )
