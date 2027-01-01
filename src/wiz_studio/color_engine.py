# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""Perceptual color science (OKLab / Linear sRGB) and Glass Shade Correction Engine."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from .config import CURVE_PATH, GlassProfile

# Hardware specification constants for WiZ Smart LED A60 E27 RGBW (929003601024)
WIZ_A60_MIN_KELVIN = 2200
WIZ_A60_MAX_KELVIN = 6500
WIZ_A60_MIN_DIMMING = 10
WIZ_A60_MAX_DIMMING = 100
WIZ_A60_POWER_W = 8.5
WIZ_A60_LUMENS = 806


def enforce_rgbcw_power_budget(r: int, g: int, b: int, c: int, w: int) -> tuple[int, int, int, int, int]:
    """Normalize 5-channel RGBCW output to stay within WiZ A60 8.5W / 806 lm headroom.

    Prevents thermal/power throttling and chromaticity shifts when RGB and CW/WW
    emitters would otherwise all drive toward max simultaneously.
    """
    rf, gf, bf, cf, wf = (max(0.0, min(255.0, float(v))) for v in (r, g, b, c, w))
    rgb_load = ((rf + gf + bf) / 765.0) * 0.78
    cw_load = ((cf + wf) / 510.0) * 0.92
    total_load = rgb_load + cw_load
    if total_load > 1.0:
        scale = 1.0 / total_load
        rf *= scale
        gf *= scale
        bf *= scale
        cf *= scale
        wf *= scale
    return (
        int(round(rf)),
        int(round(gf)),
        int(round(bf)),
        int(round(cf)),
        int(round(wf)),
    )


def scale_for_ultralow_dimming(
    r: int, g: int, b: int, c: int, w: int, visual_dim: int
) -> tuple[int, int, int, int, int, int]:
    """Map visual dimming 1..100 onto WiZ A60 UDP dimming 10..100.

    For ultra-low nightlights (1%..9%), sends hardware dimming=10 and scales
    RGBCW channels proportionally so there is no firmware clamp or rejection.
    """
    vd = max(0, min(100, int(visual_dim)))
    if vd == 0:
        return (0, 0, 0, 0, 0, 0)
    if vd >= WIZ_A60_MIN_DIMMING:
        return (r, g, b, c, w, vd)
    scale = max(0.08, vd / float(WIZ_A60_MIN_DIMMING))

    def _sc(v: int) -> int:
        if v <= 0:
            return 0
        return max(1, int(round(v * scale)))

    return (_sc(r), _sc(g), _sc(b), _sc(c), _sc(w), WIZ_A60_MIN_DIMMING)


# Preset glass shade tint hex colors
GLASS_PRESETS: dict[str, tuple[str, float, float]] = {
    # name: (tint_hex, default_tint_strength, default_opacity)
    "Vetro Satinato Giallo": ("#E0B836", 0.85, 0.78),
    "Vetro Ambra": ("#D99F45", 0.72, 0.45),
    "Bianco Opaco": ("#F5F2EC", 0.25, 0.55),
    "Nessuno": ("#FFFFFF", 0.0, 0.0),
    "Warm Amber": ("#D99F45", 0.72, 0.45),
    "Vintage Yellow": ("#E8C65B", 0.65, 0.40),
    "Frosted White": ("#F5F2EC", 0.25, 0.55),
    "Smoked Gray": ("#7A7D82", 0.30, 0.68),
    "Custom": ("#E0B836", 0.85, 0.78),
}

# Calibration reference swatches: (label, r, g, b, description)
CALIBRATION_SWATCHES: list[tuple[str, int, int, int, str]] = [
    ("6500K Daylight White", 255, 255, 255, "Should look crisp neutral white on the wall (no yellow cast)."),
    ("Pure Cyan", 0, 255, 255, "Should look electric cyan, not muted sea-green."),
    ("Royal Blue", 25, 85, 255, "Should look deep vivid blue, not teal or murky gray."),
    ("Magenta", 255, 0, 255, "Should look bright magenta, not warm pink-orange."),
]

# Bradford chromatic adaptation matrices (Linear sRGB <-> LMS cone space)
_RGB_TO_LMS = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ],
    dtype=np.float64,
)
_LMS_TO_RGB = np.linalg.inv(_RGB_TO_LMS)

_OKLAB_M1 = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ],
    dtype=np.float64,
)
_OKLAB_M2 = np.array(
    [
        [0.2104542553, 0.7936177850, -0.0040720468],
        [1.9779984951, -2.4285922050, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.8086757660],
    ],
    dtype=np.float64,
)
_OKLAB_M2_INV = np.linalg.inv(_OKLAB_M2)
_OKLAB_M1_INV = np.linalg.inv(_OKLAB_M1)


def hex_to_rgb01(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return (1.0, 1.0, 1.0)
    try:
        r = int(h[0:2], 16) / 255.0
        g = int(h[2:4], 16) / 255.0
        b = int(h[4:6], 16) / 255.0
        return (r, g, b)
    except ValueError:
        return (1.0, 1.0, 1.0)


def rgb255_to_hex(rgb: tuple[int, int, int]) -> str:
    r, g, b = (max(0, min(255, int(c))) for c in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"


def srgb_to_linear(rgb: np.ndarray) -> np.ndarray:
    """Convert sRGB array in [0, 1] to linear RGB."""
    x = np.clip(rgb, 0.0, 1.0)
    return np.where(x <= 0.04045, x / 12.92, np.power((x + 0.055) / 1.055, 2.4))


def linear_to_srgb(rgb: np.ndarray) -> np.ndarray:
    """Convert linear RGB array in [0, 1] to sRGB."""
    x = np.clip(rgb, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1.0 / 2.4) - 0.055)


def linear_rgb_to_oklab(lin: np.ndarray) -> np.ndarray:
    """Vectorized linear RGB (..., 3) -> OKLab (..., 3)."""
    lms = np.tensordot(lin, _OKLAB_M1.T, axes=([-1], [0]))
    lms_c = np.cbrt(np.maximum(lms, 0.0))
    return np.tensordot(lms_c, _OKLAB_M2.T, axes=([-1], [0]))


def oklab_to_linear_rgb(lab: np.ndarray) -> np.ndarray:
    """Vectorized OKLab (..., 3) -> linear RGB (..., 3)."""
    lms_c = np.tensordot(lab, _OKLAB_M2_INV.T, axes=([-1], [0]))
    lms = lms_c * lms_c * lms_c
    return np.tensordot(lms, _OKLAB_M1_INV.T, axes=([-1], [0]))


def srgb255_to_oklab(rgb: tuple[int, int, int]) -> np.ndarray:
    arr = np.array(rgb, dtype=np.float64) / 255.0
    return linear_rgb_to_oklab(srgb_to_linear(arr))


def oklab_to_srgb255(lab: np.ndarray) -> tuple[int, int, int]:
    lin = np.clip(oklab_to_linear_rgb(lab), 0.0, 1.0)
    srgb = np.clip(linear_to_srgb(lin), 0.0, 1.0)
    return (int(round(srgb[0] * 255)), int(round(srgb[1] * 255)), int(round(srgb[2] * 255)))


def oklch_to_srgb255(L: float, C: float, h_rad: float) -> tuple[int, int, int]:
    """Convert OKLCH (L in 0..1, C ~0..0.37, h in radians) to sRGB 0..255 with soft gamut clip."""
    lab = np.array([L, C * math.cos(h_rad), C * math.sin(h_rad)], dtype=np.float64)
    lin = oklab_to_linear_rgb(lab)
    # Softly reduce chroma if out of gamut while preserving lightness and hue
    if np.any(lin < 0.0) or np.any(lin > 1.0):
        lo, hi = 0.0, C
        for _ in range(8):
            mid = 0.5 * (lo + hi)
            test = oklab_to_linear_rgb(np.array([L, mid * math.cos(h_rad), mid * math.sin(h_rad)], dtype=np.float64))
            if np.all(test >= -1e-4) and np.all(test <= 1.0001):
                lo = mid
            else:
                hi = mid
        lin = oklab_to_linear_rgb(np.array([L, lo * math.cos(h_rad), lo * math.sin(h_rad)], dtype=np.float64))
    srgb = np.clip(linear_to_srgb(np.clip(lin, 0.0, 1.0)), 0.0, 1.0)
    return (int(round(srgb[0] * 255)), int(round(srgb[1] * 255)), int(round(srgb[2] * 255)))


def delta_e_oklab(
    rgb1: tuple[int, int, int],
    rgb2: tuple[int, int, int],
) -> float:
    """Perceptual color difference (Euclidean ΔE in OKLab)."""
    diff = srgb255_to_oklab(rgb1) - srgb255_to_oklab(rgb2)
    return float(np.linalg.norm(diff))


def lerp_rgb_oklab(
    rgb_a: tuple[int, int, int],
    rgb_b: tuple[int, int, int],
    t: float,
) -> tuple[int, int, int]:
    """Perceptually uniform interpolation between two sRGB colors in OKLab."""
    t = max(0.0, min(1.0, float(t)))
    la = srgb255_to_oklab(rgb_a)
    lb = srgb255_to_oklab(rgb_b)
    return oklab_to_srgb255(la * (1.0 - t) + lb * t)


def blend_higher_chroma_rgb(
    rgb_a: tuple[int, int, int],
    rgb_b: tuple[int, int, int],
) -> tuple[int, int, int]:
    """Merge two colors for Unified mode without letting opposing hues cancel into gray/white.

    - Opposing hues (> 100 deg apart in OKLab): strictly pick the higher-chroma winner.
    - Similar hues: chroma-weighted OKLab blend biased strongly toward the richer color.
    """
    la = srgb255_to_oklab(rgb_a)
    lb = srgb255_to_oklab(rgb_b)
    ca = math.hypot(float(la[1]), float(la[2]))
    cb = math.hypot(float(lb[1]), float(lb[2]))
    if ca < 1e-4 and cb < 1e-4:
        return oklab_to_srgb255(0.5 * (la + lb))

    ha = math.atan2(float(la[2]), float(la[1]))
    hb = math.atan2(float(lb[2]), float(lb[1]))
    dh = abs(math.degrees(ha - hb)) % 360.0
    if dh > 180.0:
        dh = 360.0 - dh

    if dh > 100.0:
        return rgb_a if ca >= cb else rgb_b

    # Strongly weight toward higher chroma (cubic ratio) so vivid colors aren't washed out
    wa = ca**3
    wb = cb**3
    denom = wa + wb
    if denom <= 1e-12:
        return rgb_a if ca >= cb else rgb_b
    t_b = wb / denom
    return oklab_to_srgb255(la * (1.0 - t_b) + lb * t_b)


def soft_knee_dimming(val: float, target_cap: float, max_boost: float = 18.0) -> float:
    """Apply soft-knee dynamic headroom above target_cap, clamped safely to [10, 100].

    - Values in [10, target_cap] pass through linearly (allowing deep 10% valleys).
    - Values above target_cap compress smoothly via tanh up to min(100, target_cap + max_boost)
      so heavy bass/DROP hits swell dynamically without a rigid hard wall or blinding glare.
    """
    cap = max(float(WIZ_A60_MIN_DIMMING), min(100.0, float(target_cap)))
    v = max(float(WIZ_A60_MIN_DIMMING), float(val))
    if v <= cap:
        return v
    headroom = min(100.0 - cap, max(0.0, float(max_boost)))
    if headroom <= 0.0:
        return cap
    overshoot = v - cap
    return min(100.0, cap + headroom * math.tanh(overshoot / max(1.0, float(max_boost))))


def boost_oklab_vibrancy(
    rgb: tuple[int, int, int],
    chroma_boost: float = 0.22,
    lightness_lift: float = 0.05,
) -> tuple[int, int, int]:
    """Apply a slight OKLab chroma + lightness punch (e.g. for bass beat flashes)."""
    lab = srgb255_to_oklab(rgb)
    L = max(0.0, min(1.0, float(lab[0]) + float(lightness_lift)))
    c = math.hypot(float(lab[1]), float(lab[2]))
    if c < 1e-5:
        return oklch_to_srgb255(L, 0.0, 0.0)
    h = math.atan2(float(lab[2]), float(lab[1]))
    new_c = min(0.36, c * (1.0 + max(0.0, float(chroma_boost))))
    return oklch_to_srgb255(L, new_c, h)


def kelvin_to_rgb255(kelvin: float) -> tuple[int, int, int]:
    """Approximate blackbody color temperature (1800K..10000K) to sRGB 0..255."""
    temp = max(1000.0, min(40000.0, float(kelvin))) / 100.0
    if temp <= 66:
        r = 255.0
        g = 99.4708025861 * math.log(max(temp, 1.0)) - 161.1195681661
        if temp <= 19:
            b = 0.0
        else:
            b = 138.5177312231 * math.log(temp - 10.0) - 305.0447927307
    else:
        r = 329.698727446 * ((temp - 60.0) ** -0.1332047592)
        g = 288.1221695283 * ((temp - 60.0) ** -0.0755148492)
        b = 255.0
    return (
        int(round(max(0.0, min(255.0, r)))),
        int(round(max(0.0, min(255.0, g)))),
        int(round(max(0.0, min(255.0, b)))),
    )


DEFAULT_SATIN_YELLOW_TRANSMISSION: tuple[float, float, float] = (0.96, 0.78, 0.34)


def compute_transmission_gains(
    transmission: tuple[float, float, float] = DEFAULT_SATIN_YELLOW_TRANSMISSION,
) -> np.ndarray:
    """Compute linear-light inverse white-balance gain G_i = min(T) / T_i.

    For Vetro Satinato Giallo (0.96, 0.78, 0.34), Blue reaches 1.0 headroom while
    Red (~0.354) and Green (~0.436) are attenuated proportionally to avoid magenta.
    """
    t = np.clip(np.array(transmission, dtype=np.float64), 0.12, 1.0)
    return float(np.min(t)) / t


def compute_glass_matrix(tint_hex: str, strength: float) -> np.ndarray:
    """Compute a 3x3 inverse chromatic adaptation matrix in linear light space.

    Models the ceiling glass shade as a multiplicative spectral filter in LMS cone
    space and computes its regularized inverse so white/cyan/blue pass cleanly.
    """
    strength = max(0.0, min(1.0, float(strength)))
    if strength <= 1e-4:
        return np.eye(3, dtype=np.float64)

    tint_srgb = np.array(hex_to_rgb01(tint_hex), dtype=np.float64)
    tint_lin = srgb_to_linear(tint_srgb)

    # Effective transmission relative to pure white
    trans = 1.0 - strength * (1.0 - tint_lin)
    # Prevent extreme amplification that would crush dynamic range
    trans = np.clip(trans, 0.22, 1.0)

    # Transform transmission filter into LMS cone space
    lms_trans = _RGB_TO_LMS @ trans
    lms_trans = np.clip(lms_trans, 0.22, 1.0)

    # Normalized inverse scaling so the strongest inverse channel stays bounded at 1.0
    # (relative white balance correction without clipping highlights immediately)
    inv_diag = 1.0 / lms_trans
    inv_diag /= float(np.max(inv_diag))

    mat = _LMS_TO_RGB @ np.diag(inv_diag) @ _RGB_TO_LMS
    return mat


@dataclass
class WizA60Curve:
    """Hardware-specific spectral response curve & white-point LUT for WiZ A60 E27 RGBW.

    Default curve nullifies magenta cast on neutral/bright whites (since Green LEDs
    interact differently with yellow glass compensation than Red + Blue emitters).
    """

    # 3 editable perceptual gain checkpoints (plus 0% and 100% anchors -> 5-point curve)
    shadow_15: list[float] = field(default_factory=lambda: [1.00, 1.08, 0.96])
    midtone_50: list[float] = field(default_factory=lambda: [0.92, 1.12, 0.92])
    bright_100: list[float] = field(default_factory=lambda: [0.84, 1.18, 0.88])
    # Per-channel non-linear emitter gamma calibrated for WiZ A60 E27
    gamma_r: float = 1.08
    gamma_g: float = 0.92
    gamma_b: float = 1.05
    # Magenta (-1.0) <-> Green (+1.0) white-balance tint trim; positive cancels magenta
    magenta_green_trim: float = 0.28
    # "hybrid_rgbw" (native c/w + green-balanced RGB) | "native_kelvin" (pure WiZ "temp")
    white_output_mode: str = "hybrid_rgbw"

    def build_luts(self) -> np.ndarray:
        """Build 3x256 float64 LUT mapping normalized channel input -> calibrated output."""
        x_in = np.linspace(0.0, 1.0, 256, dtype=np.float64)
        anchors = np.array([0.0, 0.15, 0.50, 0.80, 1.00], dtype=np.float64)
        gammas = (self.gamma_r, self.gamma_g, self.gamma_b)
        luts = np.zeros((3, 256), dtype=np.float64)
        for ch in range(3):
            s15 = max(0.2, min(1.8, float(self.shadow_15[ch])))
            m50 = max(0.2, min(1.8, float(self.midtone_50[ch])))
            b100 = max(0.2, min(1.8, float(self.bright_100[ch])))
            m80 = 0.45 * m50 + 0.55 * b100
            gains = np.array([1.0, s15, m50, m80, b100], dtype=np.float64)
            curve_gain = np.interp(x_in, anchors, gains)
            luts[ch] = np.clip(np.power(x_in, max(0.4, min(2.4, gammas[ch]))) * curve_gain, 0.0, 1.35)
        return luts

    def save(self, path: Path | None = None) -> None:
        target = path or CURVE_PATH
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as fh:
            json.dump(asdict(self), fh, indent=2)

    @classmethod
    def load(cls, path: Path | None = None) -> WizA60Curve:
        target = path or CURVE_PATH
        if not target.exists():
            c = cls()
            c.save(target)
            return c
        try:
            with target.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            return cls(
                shadow_15=[float(x) for x in data.get("shadow_15", [1.0, 1.08, 0.96])[:3]],
                midtone_50=[float(x) for x in data.get("midtone_50", [0.92, 1.12, 0.92])[:3]],
                bright_100=[float(x) for x in data.get("bright_100", [0.84, 1.18, 0.88])[:3]],
                gamma_r=float(data.get("gamma_r", 1.08)),
                gamma_g=float(data.get("gamma_g", 0.92)),
                gamma_b=float(data.get("gamma_b", 1.05)),
                magenta_green_trim=float(data.get("magenta_green_trim", 0.28)),
                white_output_mode=str(data.get("white_output_mode", "hybrid_rgbw")),
            )
        except Exception:
            return cls()


@dataclass
class CorrectedColor:
    raw_rgb: tuple[int, int, int]
    raw_dimming: int
    corrected_rgb: tuple[int, int, int]
    corrected_dimming: int
    cool_white: int = 0
    warm_white: int = 0
    temp_k: int | None = None


class GlassColorEngine:
    """Applies WiZ A60 spectral LUT, magenta-nullifying white balance, glass neutralization, and CW/WW helper."""

    def __init__(
        self,
        profile: GlassProfile | None = None,
        curve: WizA60Curve | None = None,
    ) -> None:
        self._profile = profile or GlassProfile()
        self._curve = curve if curve is not None else WizA60Curve.load()
        self._matrix = np.eye(3, dtype=np.float64)
        self._luts = self._curve.build_luts()
        self._rebuild_matrix()

    @property
    def profile(self) -> GlassProfile:
        return self._profile

    @property
    def curve(self) -> WizA60Curve:
        return self._curve

    @property
    def matrix(self) -> np.ndarray:
        return self._matrix.copy()

    def set_profile(self, profile: GlassProfile) -> None:
        self._profile = profile
        self._rebuild_matrix()

    def set_curve(self, curve: WizA60Curve) -> None:
        self._curve = curve
        self._luts = curve.build_luts()

    def _rebuild_matrix(self) -> None:
        self._matrix = compute_glass_matrix(self._profile.tint_hex, self._profile.tint_strength)

    def _apply_a60_lut(self, lin: np.ndarray, is_neutral: bool) -> np.ndarray:
        idx = np.clip(np.round(lin * 255.0).astype(int), 0, 255)
        out = np.array(
            [self._luts[0, idx[0]], self._luts[1, idx[1]], self._luts[2, idx[2]]],
            dtype=np.float64,
        )
        # Magenta <-> Green Tint Trim (positive boosts Green & trims Red/Blue to cancel magenta)
        trim = max(-1.0, min(1.0, float(self._curve.magenta_green_trim)))
        if abs(trim) > 1e-3:
            g_scale = 1.0 + 0.45 * trim
            rb_scale = 1.0 - 0.22 * trim
            out[0] *= max(0.35, rb_scale)
            out[1] *= max(0.35, g_scale)
            out[2] *= max(0.35, rb_scale)
        # Hard anti-magenta guardrail for whites: prevent R+B from crushing G into pink/magenta
        if is_neutral:
            rb_avg = 0.5 * (out[0] + out[2])
            if out[1] < rb_avg * 0.94:
                out[1] = rb_avg * 0.94 + max(0.0, trim) * 0.08
        return np.clip(out, 0.0, None)

    def apply(
        self,
        rgb: tuple[int, int, int],
        dimming: int,
        *,
        side: str = "left",
        is_normal_light: bool = False,
        target_kelvin: int | None = None,
        max_brightness_cap: int = 100,
        min_visibility_floor: int | None = None,
        force_no_white_leds: bool = False,
        preserve_dynamic_range: bool = False,
        soft_knee_headroom: int = 0,
    ) -> CorrectedColor:
        """Transform raw (R, G, B, dimming) into calibrated WiZ A60 RGBW / native-Kelvin output."""
        r0, g0, b0 = (max(0, min(255, int(c))) for c in rgb)
        d0 = max(0, min(100, int(dimming)))
        cap = max(10, min(100, int(max_brightness_cap)))
        p = self._profile

        if d0 == 0:
            return CorrectedColor((r0, g0, b0), 0, (0, 0, 0), 0, 0, 0, None)

        # Preserve ultra-low visual nightlights (1%..9%) cleanly without clamping up to floor
        is_ultralow = d0 < WIZ_A60_MIN_DIMMING
        if is_ultralow:
            corr_dim = max(1, min(cap, d0))
        else:
            env_floor = min_visibility_floor if min_visibility_floor is not None else p.min_dimming
            base_floor = (
                35 if (p.enabled and p.full_satin_cover and min_visibility_floor is None) else WIZ_A60_MIN_DIMMING
            )
            floor = max(base_floor, min(60, int(env_floor))) if p.enabled else WIZ_A60_MIN_DIMMING
            if p.enabled and preserve_dynamic_range and soft_knee_headroom > 0:
                # Soft-knee headroom mode (video_audio): allow deep 10% valleys & smooth overshoot above cap
                corr_dim = int(round(soft_knee_dimming(float(d0), float(cap), float(soft_knee_headroom))))
            elif p.enabled and preserve_dynamic_range:
                # Preserve wide audio-driven dynamic range (linear map from 15..100 -> floor..cap)
                d_norm = max(0.0, min(1.0, (d0 - 15.0) / 85.0))
                eff_cap = max(floor, cap)
                corr_dim = max(floor, min(eff_cap, int(round(floor + (eff_cap - floor) * d_norm))))
            elif p.enabled:
                opacity_lift = 1.0 + 0.25 * float(p.opacity)
                d_norm = (d0 / 100.0) ** max(0.5, 1.0 - 0.35 * float(p.opacity))
                corr_dim = max(floor, min(100, int(round(floor + (100 - floor) * min(1.0, d_norm * opacity_lift)))))
            else:
                corr_dim = max(WIZ_A60_MIN_DIMMING, d0)
            hard_cap = min(100, cap + max(0, int(soft_knee_headroom))) if soft_knee_headroom > 0 else cap
            corr_dim = max(WIZ_A60_MIN_DIMMING, min(hard_cap, corr_dim))

        # Pure Native Kelvin Mode when requested and tint trim is near neutral (strictly 2200..6500K)
        if (
            is_normal_light
            and target_kelvin is not None
            and self._curve.white_output_mode == "native_kelvin"
            and abs(self._curve.magenta_green_trim) < 0.12
        ):
            k_wiz = max(WIZ_A60_MIN_KELVIN, min(WIZ_A60_MAX_KELVIN, int(target_kelvin)))
            return CorrectedColor(
                raw_rgb=(r0, g0, b0),
                raw_dimming=d0,
                corrected_rgb=(r0, g0, b0),
                corrected_dimming=max(WIZ_A60_MIN_DIMMING, corr_dim),
                cool_white=0,
                warm_white=0,
                temp_k=k_wiz,
            )

        if not p.enabled:
            return CorrectedColor(
                raw_rgb=(r0, g0, b0),
                raw_dimming=d0,
                corrected_rgb=(r0, g0, b0),
                corrected_dimming=corr_dim,
                cool_white=0,
                warm_white=0,
                temp_k=None,
            )

        srgb = np.array([r0, g0, b0], dtype=np.float64) / 255.0
        lin = srgb_to_linear(srgb)

        raw_lab = linear_rgb_to_oklab(lin)
        raw_L = float(raw_lab[0])
        raw_chroma = math.hypot(float(raw_lab[1]), float(raw_lab[2]))
        is_neutral = (not force_no_white_leds) and (is_normal_light or (raw_chroma < 0.085 and raw_L > 0.25))

        # 1. Apply 3x3 glass chromatic adaptation matrix
        if is_normal_light:
            # For whites, blend matrix gently so yellow compensation doesn't starve Green into magenta
            lin = 0.55 * (self._matrix @ lin) + 0.45 * lin
        else:
            lin = self._matrix @ lin
        lin = np.maximum(lin, 0.0)

        # 2. Apply linear-light subtractive filter & per-channel RGB gain/offset
        gain = np.array(p.rgb_gain[:3], dtype=np.float64)
        offset = np.array(p.rgb_offset[:3], dtype=np.float64)
        if p.full_satin_cover and is_neutral:
            # Exact linear-light inverse transmission (T_r=0.96, T_g=0.78, T_b=0.34 -> G≈0.35,0.44,1.0)
            # blended gently so neutral white cancels yellow without Red+Blue magenta bleed
            t_gains = compute_transmission_gains()
            lin = (
                0.55 * (lin * t_gains)
                + 0.45 * (lin * np.array([gain[0], max(gain[1], 0.5 * (gain[0] + gain[2]) * 1.05, 0.85), gain[2]]))
            ) + offset
        elif is_neutral:
            safe_g = max(gain[1], 0.5 * (gain[0] + gain[2]) * 1.05, 0.90)
            eff_gain = np.array([gain[0], safe_g, gain[2]], dtype=np.float64)
            lin = lin * eff_gain + offset
        else:
            lin = lin * gain + offset
        lin = np.clip(lin, 0.0, None)

        # 2a. Wall Paint & Furniture Reflection Compensation (per-side Left/Right)
        refl = max(0.0, min(1.0, float(p.reflection_comp)))
        if refl > 0.01:
            wall_hex = p.wall_left_hex if side == "left" else p.wall_right_hex
            furn_hex = p.furniture_left_hex if side == "left" else p.furniture_right_hex
            wall_lin = srgb_to_linear(np.array(hex_to_rgb01(wall_hex), dtype=np.float64))
            furn_lin = srgb_to_linear(np.array(hex_to_rgb01(furn_hex), dtype=np.float64))
            env_reflect = np.clip(0.68 * wall_lin + 0.32 * furn_lin, 0.35, 1.0)
            env_mat = compute_glass_matrix(
                rgb255_to_hex(tuple(int(round(c * 255)) for c in linear_to_srgb(env_reflect))),
                refl * 0.45,
            )
            lin = np.maximum(env_mat @ lin, 0.0)

        # 2b. Deep-Blue Compensation (ONLY on saturated blue/violet/cyan, never on whites!)
        if p.deep_blue_comp and not is_neutral and b0 >= 75:
            b_dom = (b0 - r0) / max(1.0, float(b0))
            if b_dom > 0.22:
                blue_strength = max(0.0, min(1.0, (b_dom - 0.22) / 0.52))
                lin[0] *= 1.0 - 0.85 * blue_strength
                pure_blue_ratio = max(0.0, min(1.0, (b0 - g0 * 1.15) / max(1.0, float(b0))))
                g_crush = 0.75 * blue_strength * (0.20 + 0.80 * pure_blue_ratio)
                lin[1] *= 1.0 - g_crush

        # Normalize peak cleanly before LUT
        peak = float(np.max(lin))
        if peak > 1.0:
            lin = lin / peak

        # 3. Apply hardware WiZ A60 E27 Spectral Response Curve & Magenta-Nullifying LUT
        lin = self._apply_a60_lut(lin, is_neutral=is_neutral)
        peak = float(np.max(lin))
        if peak > 1.0:
            lin = lin / peak

        # 4. Opacity gamma expansion
        effective_gamma = max(0.35, float(p.gamma) * (1.0 - 0.25 * float(p.opacity)))
        lin = np.power(np.clip(lin, 0.0, 1.0), effective_gamma)

        # 5. Perceptual OKLab chroma boost (saturated colors only)
        if not is_neutral:
            lab = linear_rgb_to_oklab(lin)
            L, a, b = float(lab[0]), float(lab[1]), float(lab[2])
            chroma = math.hypot(a, b)
            boost = float(p.chroma_boost) * (1.0 + 0.35 * float(p.opacity))
            if chroma > 1e-5 and abs(boost - 1.0) > 1e-3:
                target_c = min(0.38, chroma * boost)
                hue = math.atan2(b, a)
                test_lin = oklab_to_linear_rgb(np.array([L, target_c * math.cos(hue), target_c * math.sin(hue)]))
                if np.any(test_lin < -1e-4) or np.any(test_lin > 1.0001):
                    lo, hi = 0.0, target_c
                    for _ in range(7):
                        mid = 0.5 * (lo + hi)
                        tl = oklab_to_linear_rgb(np.array([L, mid * math.cos(hue), mid * math.sin(hue)]))
                        if np.all(tl >= -1e-4) and np.all(tl <= 1.0001):
                            lo = mid
                        else:
                            hi = mid
                    target_c = lo
                lab[1] = target_c * math.cos(hue)
                lab[2] = target_c * math.sin(hue)
                lin = np.clip(oklab_to_linear_rgb(lab), 0.0, 1.0)

        out_srgb = np.clip(linear_to_srgb(lin), 0.0, 1.0)
        corr_rgb = (
            int(round(out_srgb[0] * 255)),
            int(round(out_srgb[1] * 255)),
            int(round(out_srgb[2] * 255)),
        )

        # 6. Native Cool White ("c") & Warm White ("w") LED helper for whites/pastels.
        # Saturated colors AND force_no_white_leds (Anti-White Guard) strictly keep c=0, w=0!
        cool_white = 0
        warm_white = 0
        if force_no_white_leds and not is_normal_light:
            # Hard HSV saturation floor (S >= 0.65) and value cap (V <= 0.72)
            import colorsys

            h_f, s_f, v_f = colorsys.rgb_to_hsv(corr_rgb[0] / 255.0, corr_rgb[1] / 255.0, corr_rgb[2] / 255.0)
            s_f = max(0.65, s_f)
            v_f = min(0.72, max(0.18, v_f))
            rr_f, gg_f, bb_f = colorsys.hsv_to_rgb(h_f, s_f, v_f)
            corr_rgb = (int(round(rr_f * 255)), int(round(gg_f * 255)), int(round(bb_f * 255)))
        elif p.cool_white_helper:
            if is_normal_light:
                coolness = max(0.0, min(1.0, (b0 / max(1.0, float(r0)) - 0.30) / 0.65))
                if coolness >= 0.25:
                    cool_white = int(round(180 + 75 * min(1.0, (coolness - 0.25) / 0.75)))
                elif coolness > 0.05:
                    warm_white = int(round(120 + 80 * (1.0 - coolness / 0.25)))
                    cool_white = int(round(50 + 110 * (coolness / 0.25)))
                else:
                    warm_white = 190
            elif raw_chroma < 0.085 and raw_L > 0.28:
                whiteness = max(0.0, min(1.0, 1.0 - (raw_chroma / 0.085)))
                cool_white = int(round(180 + 75 * whiteness))

        # Normalize 5-channel RGBCW energy to stay within WiZ A60 8.5W / 806 lm power budget
        rr, gg, bb, cc, ww = enforce_rgbcw_power_budget(corr_rgb[0], corr_rgb[1], corr_rgb[2], cool_white, warm_white)

        return CorrectedColor(
            raw_rgb=(r0, g0, b0),
            raw_dimming=d0,
            corrected_rgb=(rr, gg, bb),
            corrected_dimming=corr_dim,
            cool_white=cc,
            warm_white=ww,
            temp_k=None,
        )

    def simulate_through_glass(self, rgb: tuple[int, int, int]) -> tuple[int, int, int]:
        """Forward simulation: preview how raw light looks behind the glass shade."""
        if not self._profile.enabled and self._profile.tint_strength <= 1e-4:
            return rgb
        strength = max(0.0, min(1.0, self._profile.tint_strength))
        if strength <= 1e-4:
            return rgb
        tint_lin = srgb_to_linear(np.array(hex_to_rgb01(self._profile.tint_hex), dtype=np.float64))
        trans = 1.0 - strength * (1.0 - tint_lin)
        lin = srgb_to_linear(np.array(rgb, dtype=np.float64) / 255.0)
        filtered = np.clip(lin * trans, 0.0, 1.0)
        # Opacity slight desaturation/diffusion
        op = max(0.0, min(1.0, self._profile.opacity))
        lum = float(np.dot(filtered, [0.2126, 0.7152, 0.0722]))
        filtered = filtered * (1.0 - 0.18 * op) + lum * (0.18 * op)
        out = np.clip(linear_to_srgb(filtered), 0.0, 1.0)
        return (int(round(out[0] * 255)), int(round(out[1] * 255)), int(round(out[2] * 255)))
