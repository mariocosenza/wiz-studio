# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""GPU-accelerated screen capture (dxcam / mss fallback) with vectorized OKLab L/R extraction."""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass

import mss
import numpy as np
import psutil

from .color_engine import linear_rgb_to_oklab, oklab_to_srgb255, soft_knee_dimming, srgb_to_linear
from .scenes import BulbFrame, apply_fixture_mode

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes
# dxcam is lazy-imported inside ScreenSyncEngine._ensure_dxcam() so Windows
# COM/DPI APIs are never initialized before QApplication sets DPI awareness.
dxcam = None


@dataclass
class MonitorInfo:
    index: int
    label: str
    width: int
    height: int
    left: int
    top: int


def list_monitors() -> list[MonitorInfo]:
    """Enumerate monitors using mss (consistent cross-platform indexing)."""
    monitors: list[MonitorInfo] = []
    try:
        with mss.mss() as sct:
            for idx, m in enumerate(sct.monitors[1:]):
                monitors.append(
                    MonitorInfo(
                        index=idx,
                        label=f"Display {idx + 1} ({m['width']}×{m['height']})",
                        width=int(m["width"]),
                        height=int(m["height"]),
                        left=int(m["left"]),
                        top=int(m["top"]),
                    )
                )
    except Exception:
        pass
    if not monitors:
        monitors.append(MonitorInfo(0, "Primary Display", 1920, 1080, 0, 0))
    return monitors


def list_running_processes() -> list[str]:
    """Return sorted unique executable names for target-window/auto-watcher dropdowns."""
    names: set[str] = set()
    for proc in psutil.process_iter(["name"]):
        try:
            name = proc.info.get("name")
            if name and name.lower().endswith(".exe"):
                names.add(name)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return sorted(names, key=str.lower)


def find_window_rect_for_process(process_name: str) -> tuple[int, int, int, int] | None:
    """Return (left, top, right, bottom) of largest visible window owned by process_name."""
    if sys.platform != "win32" or not process_name:
        return None
    target = process_name.strip().lower()
    pids: set[int] = set()
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            if (proc.info.get("name") or "").lower() == target:
                pids.add(int(proc.info["pid"]))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if not pids:
        return None

    user32 = ctypes.windll.user32
    best_rect: tuple[int, int, int, int] | None = None
    best_area = 0

    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def _callback(hwnd: int, _lparam: int) -> bool:
        nonlocal best_rect, best_area
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value not in pids:
            return True
        rect = wintypes.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            w = rect.right - rect.left
            h = rect.bottom - rect.top
            area = w * h
            if w > 120 and h > 80 and area > best_area:
                best_area = area
                best_rect = (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
        return True

    user32.EnumWindows(EnumWindowsProc(_callback), 0)
    return best_rect


def detect_and_crop_black_bars(img: np.ndarray, luma_threshold: float = 16.0) -> np.ndarray:
    """Vectorized detection and cropping of letterbox / pillarbox black bars."""
    if img.ndim != 3 or img.shape[0] < 16 or img.shape[1] < 16:
        return img
    # Fast approximate luminance (0..255)
    luma = (
        0.2126 * img[..., 0].astype(np.float32)
        + 0.7152 * img[..., 1].astype(np.float32)
        + 0.0722 * img[..., 2].astype(np.float32)
    )
    row_p90 = np.percentile(luma, 90, axis=1)
    col_p90 = np.percentile(luma, 90, axis=0)

    active_rows = np.flatnonzero(row_p90 > luma_threshold)
    active_cols = np.flatnonzero(col_p90 > luma_threshold)

    if active_rows.size < max(8, img.shape[0] // 5) or active_cols.size < max(8, img.shape[1] // 5):
        return img

    r0, r1 = int(active_rows[0]), int(active_rows[-1]) + 1
    c0, c1 = int(active_cols[0]), int(active_cols[-1]) + 1
    return img[r0:r1, c0:c1]


def build_ignore_mask(height: int, width: int, mask_mode: str = "cinema_subs") -> np.ndarray:
    """Return boolean keep-mask (True = sample pixel, False = ignore subtitle/HUD region)."""
    mask = np.ones((height, width), dtype=bool)
    if mask_mode == "none" or height < 4 or width < 4:
        return mask

    def _clear(x0: float, x1: float, y0: float, y1: float) -> None:
        ix0, ix1 = int(round(x0 * width)), int(round(x1 * width))
        iy0, iy1 = int(round(y0 * height)), int(round(y1 * height))
        mask[max(0, iy0) : min(height, iy1), max(0, ix0) : min(width, ix1)] = False

    if mask_mode == "cinema_subs":
        # Bottom-center movie subtitle band (x: 20%-80%, y: 78%-95%)
        _clear(0.20, 0.80, 0.78, 0.95)
    elif mask_mode == "gaming_hud":
        # Bottom-center action bar + top/bottom corner minimaps & health/ammo clusters
        _clear(0.22, 0.78, 0.80, 0.98)
        _clear(0.00, 0.18, 0.00, 0.24)
        _clear(0.82, 1.00, 0.00, 0.24)
        _clear(0.00, 0.20, 0.78, 1.00)
        _clear(0.80, 1.00, 0.78, 1.00)
    return mask


def _rgb01_to_hsv_vec(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vectorized RGB (0..1, shape N×3) -> (hue_deg 0..360, sat 0..1, val 0..1)."""
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin

    h = np.zeros_like(cmax)
    nz = delta > 1e-6
    mr = nz & (cmax == r)
    mg = nz & (cmax == g) & ~mr
    mb = nz & (cmax == b) & ~mr & ~mg
    h[mr] = (60.0 * ((g[mr] - b[mr]) / delta[mr])) % 360.0
    h[mg] = (60.0 * ((b[mg] - r[mg]) / delta[mg]) + 120.0) % 360.0
    h[mb] = (60.0 * ((r[mb] - g[mb]) / delta[mb]) + 240.0) % 360.0

    s = np.where(cmax > 1e-6, delta / np.maximum(cmax, 1e-6), 0.0)
    return h, s, cmax


def _rgb_to_hue_deg(rgb: tuple[int, int, int]) -> float:
    import colorsys

    h, _s, _v = colorsys.rgb_to_hsv(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
    return (h * 360.0) % 360.0


def _circular_hue_diff_deg(h1: float, h2: float) -> float:
    d = abs(h1 - h2) % 360.0
    return 360.0 - d if d > 180.0 else d


def extract_vibrant_color_oklab(
    region_rgb: np.ndarray,
    saturation_bias: float = 1.25,
    *,
    anti_white: bool = False,
    anti_white_strength: float = 0.80,
    keep_mask: np.ndarray | None = None,
) -> tuple[tuple[int, int, int], int]:
    """Extract cinema accent color with 12-Bin Dominant Hue Voting (zero white/gray washout).

    When ``anti_white=True``:
      1. Filters colorful pixels with HSV ``S >= 0.25 + strength * 0.40``.
      2. If ``< 2%`` survive (blank white/snow/fog frame), returns a dim deep sapphire-indigo
         (HSV 228°, 78%, 22%) or warm burnt-amber (HSV 28°, 82%, 24%) mood glow.
      3. Sorts surviving pixels into **12 Hue Bins (30° wedges)** weighted by ``S ** 3``,
         picks the **single winning Hue Bin**, and computes the color strictly inside that
         family — preventing complementary colors (pink + cyan) from canceling into gray/white.
      4. Locks final HSV saturation ``S >= 0.65`` and value ``V <= 0.72``.
    """
    if region_rgb.size == 0:
        return (0, 0, 0), 0

    h, w, _ = region_rgb.shape
    step_y = max(1, h // 36)
    step_x = max(1, w // 52)
    small = region_rgb[::step_y, ::step_x, :3].reshape(-1, 3).astype(np.float64) / 255.0
    if small.shape[0] == 0:
        return (0, 0, 0), 0

    active_mask = np.ones(small.shape[0], dtype=bool)
    if keep_mask is not None and keep_mask.shape[:2] == (h, w):
        km_flat = keep_mask[::step_y, ::step_x].reshape(-1)
        if np.any(km_flat):
            active_mask = km_flat

    aw_strength = max(0.0, min(1.0, float(anti_white_strength)))

    if anti_white:
        import colorsys

        hue_deg, sat, val = _rgb01_to_hsv_vec(small)
        lin_all = srgb_to_linear(small)
        lab_all = linear_rgb_to_oklab(lin_all)
        L_all = np.clip(lab_all[:, 0], 0.0, 1.0)
        chroma_all = np.hypot(lab_all[:, 1], lab_all[:, 2])

        # Lower true-color hue detection gate to HSV S >= 0.14:
        # Only true neutral white/gray/black (S < 0.14) are treated as colorless.
        # Bright pastels (e.g. pastel yellow RGB(252,249,175), S≈0.31) keep their real hue!
        valid_mask = active_mask & (L_all >= 0.04) & (val >= 0.04) & (sat >= 0.14)

        n_active = max(1, int(np.sum(active_mask)))
        frac_pass = float(np.sum(valid_mask)) / float(n_active)

        if frac_pass < 0.02:
            # Strictly reserved for truly colorless frames (e.g. pure #FFFFFF document)
            mean_rgb = np.mean(small[active_mask], axis=0)
            is_warm = float(mean_rgb[0]) > float(mean_rgb[2]) + 0.02
            fb_h, fb_s, fb_v = (28.0 / 360.0, 0.82, 0.24) if is_warm else (228.0 / 360.0, 0.78, 0.22)
            rr, gg, bb = colorsys.hsv_to_rgb(fb_h, fb_s, fb_v)
            return (int(round(rr * 255)), int(round(gg * 255)), int(round(bb * 255))), 22

        h_v = hue_deg[valid_mask]
        s_v = sat[valid_mask]
        v_v = val[valid_mask]
        bins = np.clip((h_v // 30.0).astype(int), 0, 11)
        weights = np.power(s_v, 3.0) * np.clip(v_v, 0.12, 1.0)
        bin_totals = np.bincount(bins, weights=weights, minlength=12)
        win_bin = int(np.argmax(bin_totals))

        in_win = bins == win_bin
        ww = weights[in_win]
        ww_sum = max(1e-9, float(np.sum(ww)))
        rad = np.radians(h_v[in_win])
        sin_m = float(np.sum(np.sin(rad) * ww) / ww_sum)
        cos_m = float(np.sum(np.cos(rad) * ww) / ww_sum)
        win_hue = (math.degrees(math.atan2(sin_m, cos_m)) + 360.0) % 360.0
        win_sat_raw = float(np.sum(s_v[in_win] * ww) / ww_sum)
        win_val_raw = float(np.sum(v_v[in_win] * ww) / ww_sum)

        # Deepen bright pastel hues (0.14 <= S <= 0.55, V > 0.75) instead of rejecting them!
        if 0.14 <= win_sat_raw <= 0.55 and win_val_raw > 0.75:
            final_s = min(1.0, max(win_sat_raw * 1.65, 0.62))
        else:
            boosted = win_sat_raw * max(0.85, min(1.35, saturation_bias / 1.15))
            final_s = max(0.65, min(1.0, boosted))
        final_v = max(0.18, min(0.72, win_val_raw))

        # Dynamic Glare-Adaptive Brightness Curve:
        # - Bright / high-luminance pastel (V > 0.78, S < 0.55): pull dimming down into 32%-48%
        # - Deep, richly saturated (S >= 0.65): boost dimming smoothly into 75%-95%
        if win_val_raw > 0.78 and win_sat_raw < 0.55:
            paleness = max(0.0, min(1.0, (0.55 - win_sat_raw) / (0.55 - 0.14)))
            dim = int(round(48.0 - 16.0 * paleness))
        elif win_sat_raw >= 0.65:
            richness = max(0.0, min(1.0, (win_sat_raw - 0.65) / 0.35))
            dim = int(round(75.0 + 20.0 * richness))
        else:
            dim = int(round(max(24.0, min(75.0, 35.0 + win_sat_raw * 60.0))))

        rr, gg, bb = colorsys.hsv_to_rgb(win_hue / 360.0, final_s, final_v)
        rgb = (int(round(rr * 255)), int(round(gg * 255)), int(round(bb * 255)))
        return rgb, dim

    # Standard (anti_white=False) OKLab chroma-weighted midtone sampling
    lin = srgb_to_linear(small)
    lab = linear_rgb_to_oklab(lin)
    L = np.clip(lab[:, 0], 0.0, 1.0)
    a = lab[:, 1]
    b = lab[:, 2]
    chroma = np.hypot(a, b)

    exp_val = 3.2 * max(0.55, min(1.35, saturation_bias / 1.25))
    weights = np.power(np.maximum(chroma, 0.008), exp_val) * np.sin(math.pi * L)
    # Lower shadow cutoff to L >= 0.04 so moody dark amber/candlelight scenes stay vivid
    weights = np.where((L < 0.04) | (~active_mask), 0.0, weights)
    glare_mask = (L > 0.85) & (chroma < 0.12)
    weights = np.where(glare_mask, weights * 0.06, weights)

    w_sum = float(np.sum(weights))
    if w_sum < 1e-9:
        avg_lab = np.mean(lab[active_mask], axis=0)
        avg_L = float(np.clip(avg_lab[0], 0.0, 1.0))
    else:
        weights /= w_sum
        avg_lab = np.sum(lab * weights[:, None], axis=0)
        active_L = L[L >= 0.04]
        avg_L = (
            float(np.clip(np.percentile(active_L, 72) * 0.55 + float(avg_lab[0]) * 0.45, 0.0, 1.0))
            if active_L.size > 0
            else float(np.clip(float(avg_lab[0]), 0.0, 1.0))
        )

    avg_c = math.hypot(float(avg_lab[1]), float(avg_lab[2]))
    hue = math.atan2(float(avg_lab[2]), float(avg_lab[1])) if avg_c > 0.012 else math.radians(262.0)
    boosted_c = min(0.34, avg_c * (0.98 + 0.25 * saturation_bias))
    out_lab = np.array([avg_L, boosted_c * math.cos(hue), boosted_c * math.sin(hue)], dtype=np.float64)
    rgb = oklab_to_srgb255(out_lab)
    scene_energy = float(np.percentile(L, 75))
    dim = 0 if scene_energy < 0.03 else int(round(max(12.0, min(100.0, 100.0 * math.pow(scene_energy, 0.82)))))
    return rgb, dim


_WEBCAM_CACHE: list[dict[str, int | str]] | None = None


def _import_cv2_silent():
    """Lazy-import OpenCV with silent logging and DirectShow priority disabled."""
    os.environ.setdefault("OPENCV_LOG_LEVEL", "SILENT")
    os.environ.setdefault("OPENCV_VIDEOIO_DEBUG", "0")
    os.environ.setdefault("OPENCV_VIDEOIO_PRIORITY_DSHOW", "0")
    import cv2  # type: ignore[import-untyped]

    try:
        cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_SILENT)
    except Exception:
        pass
    return cv2


def _enumerate_windows_cameras_pnp() -> list[dict[str, int | str]]:
    """Lightweight Windows Camera enumeration via Get-PnpDevice (never triggers DirectShow/VCAMDS)."""
    cams: list[dict[str, int | str]] = []
    if sys.platform != "win32":
        return cams
    ps_cmd = (
        "Get-PnpDevice -Class Camera -Status OK -ErrorAction SilentlyContinue | "
        "Select-Object -ExpandProperty FriendlyName | ConvertTo-Json -Compress"
    )
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=3.5,
            creationflags=creationflags,
            check=False,
        )
        out = (proc.stdout or "").strip()
        if not out:
            return cams
        parsed = json.loads(out)
        names = [parsed] if isinstance(parsed, str) else list(parsed) if isinstance(parsed, list) else []
        for idx, raw_name in enumerate(names):
            name = str(raw_name).strip()
            if name:
                cams.append({"index": idx, "label": name})
    except Exception:
        pass
    return cams


def get_cached_webcams() -> list[dict[str, int | str]]:
    """Return cached camera list without triggering any device probing."""
    return list(_WEBCAM_CACHE) if _WEBCAM_CACHE is not None else []


def list_webcams(max_probe: int = 4, *, force_refresh: bool = False) -> list[dict[str, int | str]]:
    """Enumerate local webcams safely with in-memory caching & zero DirectShow/VCAMDS spam."""
    global _WEBCAM_CACHE
    if _WEBCAM_CACHE is not None and not force_refresh:
        return list(_WEBCAM_CACHE)

    cams: list[dict[str, int | str]] = []
    if sys.platform == "win32":
        # Non-intrusive PnP/WMI lookup avoids initializing NVIDIA Broadcast / DirectShow drivers
        cams = _enumerate_windows_cameras_pnp()
    else:
        try:
            cv2 = _import_cv2_silent()
            for idx in range(max_probe):
                cap = None
                try:
                    cap = cv2.VideoCapture(idx, cv2.CAP_ANY)
                    if cap is not None and cap.isOpened():
                        cams.append({"index": idx, "label": f"Camera {idx}"})
                except Exception:
                    pass
                finally:
                    if cap is not None:
                        try:
                            cap.release()
                        except Exception:
                            pass
        except Exception:
            pass

    _WEBCAM_CACHE = cams
    return list(cams)


def apply_cam_margin_crop(img: np.ndarray, crop_pct: int) -> tuple[np.ndarray, float, float]:
    """Crop symmetric margins (0..35%) to frame a TV / projector from across the room."""
    pct = max(0.0, min(35.0, float(crop_pct))) / 100.0
    if pct <= 0.005 or img.ndim != 3 or img.shape[0] < 12 or img.shape[1] < 12:
        return img, 0.0, 0.0
    h, w = img.shape[:2]
    dy = int(round(h * pct))
    dx = int(round(w * pct))
    y0, y1 = min(dy, h // 2 - 2), max(h - dy, h // 2 + 2)
    x0, x1 = min(dx, w // 2 - 2), max(w - dx, w // 2 + 2)
    return img[y0:y1, x0:x1], float(y0) / float(h), float(x0) / float(w)


def apply_soft_knee_headroom(
    frame: BulbFrame,
    target_cap: int,
    *,
    headroom_pct: int = 18,
    impact_boost: float = 0.0,
) -> BulbFrame:
    """Shape screen-sync frame dimming with soft-knee dynamic headroom above target_cap.

    Preserves deep 10% valleys while allowing heavy bass/DROP impacts to swell up to
    min(100, target_cap + headroom_pct) smoothly rather than hitting a rigid wall.
    """
    boost = max(0.0, float(impact_boost))
    l_dim = int(round(soft_knee_dimming(frame.left_dimming + boost, float(target_cap), float(headroom_pct))))
    r_dim = int(round(soft_knee_dimming(frame.right_dimming + boost, float(target_cap), float(headroom_pct))))
    return BulbFrame(frame.left_rgb, l_dim, frame.right_rgb, r_dim)


class ScreenSyncEngine:
    """High-speed screen, webcam & smartphone camera Ambilight sampler."""

    def __init__(self) -> None:
        self._dx_cam = None
        self._dx_idx = -1
        self._mss: mss.mss | None = None
        self._cv_cap = None
        self._cv_idx = -1
        self._phone_lock = threading.Lock()
        self._phone_frame: np.ndarray | None = None
        self._phone_frame_t: float = 0.0
        self._backend = "mss"
        self.last_capture_ms = 0.0
        self.last_crop_box: tuple[float, float, float, float] = (0.0, 1.0, 0.0, 1.0)
        self.last_mood_state: str = "glide"  # "glide" | "snap"
        self._snap_hold_until: float = 0.0
        self._prev_left = (0, 0, 0)
        self._prev_right = (0, 0, 0)
        self._prev_hue_l: float = 0.0
        self._prev_hue_r: float = 0.0
        self._prev_ldim = 0
        self._prev_rdim = 0
        self._init_failed_dx = False

    @property
    def phone_cam_active(self) -> bool:
        with self._phone_lock:
            return self._phone_frame is not None and (time.monotonic() - self._phone_frame_t) < 2.5

    def push_phone_frame_rgb(self, rgb: np.ndarray) -> None:
        with self._phone_lock:
            self._phone_frame = rgb
            self._phone_frame_t = time.monotonic()

    def push_phone_frame_jpeg(self, jpeg_bytes: bytes) -> bool:
        """Decode lightweight JPEG bytes from smartphone browser camera into RGB frame."""
        if not jpeg_bytes:
            return False
        try:
            cv2 = _import_cv2_silent()

            arr = np.frombuffer(jpeg_bytes, dtype=np.uint8)
            bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if bgr is None or bgr.size == 0:
                return False
            rgb = bgr[..., ::-1].copy()
            self.push_phone_frame_rgb(rgb)
            return True
        except Exception:
            return False

    def release_webcam(self) -> None:
        if self._cv_cap is not None:
            try:
                self._cv_cap.release()
            except Exception:
                pass
            self._cv_cap = None
            self._cv_idx = -1

    def grab_webcam_frame(self, cam_index: int = 0) -> np.ndarray | None:
        t0 = time.perf_counter()
        try:
            cv2 = _import_cv2_silent()
        except Exception:
            self._backend = "opencv missing"
            return None
        if self._cv_cap is None or self._cv_idx != cam_index:
            self.release_webcam()
            try:
                # Prefer Windows Media Foundation (CAP_MSMF) over CAP_DSHOW to avoid VCAMDS spam
                backend = cv2.CAP_MSMF if sys.platform == "win32" else cv2.CAP_ANY
                cap = cv2.VideoCapture(cam_index, backend)
                if cap is None or not cap.isOpened():
                    self._backend = f"webcam {cam_index} unavailable"
                    return None
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 320)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 180)
                self._cv_cap = cap
                self._cv_idx = cam_index
            except Exception:
                return None
        try:
            ok, bgr = self._cv_cap.read()
            if not ok or bgr is None or bgr.size == 0:
                return None
            self._backend = f"webcam (Camera {cam_index})"
            self.last_capture_ms = (time.perf_counter() - t0) * 1000.0
            return bgr[..., ::-1]
        except Exception:
            return None

    def grab_phone_frame(self) -> np.ndarray | None:
        with self._phone_lock:
            if self._phone_frame is None or (time.monotonic() - self._phone_frame_t) >= 2.5:
                return None
            self._backend = "phone camera"
            self.last_capture_ms = 0.2
            return self._phone_frame

    @property
    def backend_name(self) -> str:
        return self._backend

    def _ensure_dxcam(self, monitor_index: int) -> bool:
        global dxcam
        if sys.platform != "win32" or self._init_failed_dx:
            return False
        if dxcam is None:
            try:
                import dxcam as _dxcam  # type: ignore[import-untyped]

                dxcam = _dxcam
            except Exception:
                self._init_failed_dx = True
                return False
        if self._dx_cam is not None and self._dx_idx == monitor_index:
            return True
        self.release_dxcam()
        try:
            cam = dxcam.create(output_idx=monitor_index, output_color="RGB")
            if cam is not None:
                self._dx_cam = cam
                self._dx_idx = monitor_index
                self._backend = "dxcam (DXGI)"
                return True
        except Exception:
            self._init_failed_dx = True
        return False

    def release_dxcam(self) -> None:
        if self._dx_cam is not None:
            try:
                self._dx_cam.release()
            except Exception:
                pass
            self._dx_cam = None
            self._dx_idx = -1

    def close(self) -> None:
        self.release_dxcam()
        self.release_webcam()
        if self._mss is not None:
            try:
                self._mss.close()
            except Exception:
                pass
            self._mss = None

    def grab_frame(
        self,
        monitor_index: int = 0,
        target_process: str = "",
    ) -> np.ndarray | None:
        """Capture RGB uint8 numpy frame from target process window or full monitor."""
        t0 = time.perf_counter()
        region = find_window_rect_for_process(target_process) if target_process else None

        frame: np.ndarray | None = None
        if region is None and self._ensure_dxcam(monitor_index):
            try:
                arr = self._dx_cam.grab()
                if arr is not None and arr.size > 0:
                    frame = arr
            except Exception:
                frame = None

        if frame is None:
            if self._mss is None:
                self._mss = mss.mss()
                self._backend = "mss"
            try:
                if region is not None:
                    left, top, right, bottom = region
                    bbox = {"left": left, "top": top, "width": max(1, right - left), "height": max(1, bottom - top)}
                else:
                    mons = self._mss.monitors
                    idx = max(1, min(len(mons) - 1, monitor_index + 1))
                    bbox = mons[idx]
                raw = self._mss.grab(bbox)
                bgra = np.asarray(raw, dtype=np.uint8)
                frame = bgra[..., 2::-1]  # BGRA -> RGB view
                if region is not None:
                    self._backend = f"mss (window: {target_process})"
                elif not self._dx_cam:
                    self._backend = "mss"
            except Exception:
                return None

        self.last_capture_ms = (time.perf_counter() - t0) * 1000.0
        return frame

    def sample_frame(
        self,
        *,
        monitor_index: int = 0,
        video_source: str = "monitor",
        webcam_index: int = 0,
        cam_crop_pct: int = 0,
        center_overlap: float = 0.0,
        auto_crop: bool = True,
        saturation_bias: float = 1.25,
        target_process: str = "",
        fixture_mode: str = "stereo",
        smoothing: float = 0.65,
        intensity_mode: str = "bright",
        bg_priority: float = 0.0,
        backlight_mode: bool = False,
        anti_white: bool = False,
        anti_white_strength: float = 0.80,
        regia_mode: bool = True,
        ignore_mask: str = "cinema_subs",
    ) -> BulbFrame | None:
        if video_source == "webcam":
            img = self.grab_webcam_frame(webcam_index)
        elif video_source == "phone_cam":
            self.release_webcam()
            img = self.grab_phone_frame()
        else:
            self.release_webcam()
            img = self.grab_frame(monitor_index=monitor_index, target_process=target_process)
        if img is None:
            return None

        # Pre-downsample aggressively for vectorized sub-3ms cropping + color math
        h, w, _ = img.shape
        ds_y = max(1, h // 135)
        ds_x = max(1, w // 240)
        small = img[::ds_y, ::ds_x, :3]

        if video_source in ("webcam", "phone_cam") and cam_crop_pct > 0:
            cropped, dy_c, dx_c = apply_cam_margin_crop(small, cam_crop_pct)
            self.last_crop_box = (round(dy_c, 3), round(1.0 - dy_c, 3), round(dx_c, 3), round(1.0 - dx_c, 3))
            small = cropped
        elif auto_crop:
            oh, ow = small.shape[:2]
            cropped = detect_and_crop_black_bars(small)
            ch, cw = cropped.shape[:2]
            # Track symmetric normalized letterbox/pillarbox crop ratios for live preview
            dy = max(0.0, (oh - ch) / max(1.0, oh * 2.0))
            dx = max(0.0, (ow - cw) / max(1.0, ow * 2.0))
            self.last_crop_box = (round(dy, 3), round(1.0 - dy, 3), round(dx, 3), round(1.0 - dx, 3))
            small = cropped
        else:
            self.last_crop_box = (0.0, 1.0, 0.0, 1.0)

        sh, sw, _ = small.shape
        if sw < 4 or sh < 4:
            return None

        # Build Subtitle / Gaming HUD ignore mask (enabled by default in Backlight Immersivo)
        eff_mask_mode = "cinema_subs" if (backlight_mode and ignore_mask == "none") else ignore_mask
        full_mask = build_ignore_mask(sh, sw, eff_mask_mode)

        # Strict 50/50 Left/Right isolation — zero cross-bleed or center overlap
        mid = sw // 2
        left_slice = small[:, : max(1, mid)]
        right_slice = small[:, min(sw - 1, mid) :]
        left_mask = full_mask[:, : max(1, mid)]
        right_mask = full_mask[:, min(sw - 1, mid) :]

        # Outer-border background priority (Backlight Immersivo forces >= 85% edge sampling)
        eff_bg = max(0.85, float(bg_priority)) if backlight_mode else max(0.0, min(1.0, float(bg_priority)))
        if eff_bg > 0.05 and left_slice.shape[1] >= 6 and right_slice.shape[1] >= 6:
            keep_frac = max(0.16, 1.0 - eff_bg * 0.88)
            lw = max(2, int(round(left_slice.shape[1] * keep_frac)))
            rw = max(2, int(round(right_slice.shape[1] * keep_frac)))
            # Keep strictly outer-left strip of Left half & outer-right strip of Right half
            left_slice = left_slice[:, :lw]
            right_slice = right_slice[:, -rw:]
            left_mask = left_mask[:, :lw]
            right_mask = right_mask[:, -rw:]

        l_rgb, l_dim = extract_vibrant_color_oklab(
            left_slice,
            saturation_bias=saturation_bias,
            anti_white=anti_white,
            anti_white_strength=anti_white_strength,
            keep_mask=left_mask,
        )
        r_rgb, r_dim = extract_vibrant_color_oklab(
            right_slice,
            saturation_bias=saturation_bias,
            anti_white=anti_white,
            anti_white_strength=anti_white_strength,
            keep_mask=right_mask,
        )

        # Modalità Regia (Cinema Adattivo): circular Hue-Family mood tracking!
        # Same color family (ΔHue < 38°): snappy yet smooth ~350ms glide (alpha=0.095)
        # Drastic mood/scene cut (ΔHue >= 38°): instant ~85ms edit snap (alpha=0.45)
        from .color_engine import delta_e_oklab

        now_mono = time.monotonic()
        use_regia = bool(regia_mode or backlight_mode)
        hue_l = _rgb_to_hue_deg(l_rgb)
        hue_r = _rgb_to_hue_deg(r_rgb)
        snapped = False

        if self._prev_ldim == 0:
            alpha_l = 1.0
        elif use_regia:
            dh_l = _circular_hue_diff_deg(self._prev_hue_l, hue_l)
            if dh_l >= 38.0:
                alpha_l = 0.45
                snapped = True
            else:
                alpha_l = 0.095
        else:
            de_l = delta_e_oklab(self._prev_left, l_rgb) * 100.0
            base_slow = max(0.05, min(0.75, 1.0 - smoothing))
            if de_l > 18.0:
                alpha_l = 0.45
                snapped = True
            else:
                alpha_l = 1.0 if smoothing <= 0.01 else base_slow

        if self._prev_rdim == 0:
            alpha_r = 1.0
        elif use_regia:
            dh_r = _circular_hue_diff_deg(self._prev_hue_r, hue_r)
            if dh_r >= 38.0:
                alpha_r = 0.45
                snapped = True
            else:
                alpha_r = 0.095
        else:
            de_r = delta_e_oklab(self._prev_right, r_rgb) * 100.0
            base_slow = max(0.05, min(0.75, 1.0 - smoothing))
            if de_r > 18.0:
                alpha_r = 0.45
                snapped = True
            else:
                alpha_r = 1.0 if smoothing <= 0.01 else base_slow

        if snapped:
            self._snap_hold_until = now_mono + 1.2
        self.last_mood_state = "snap" if now_mono < self._snap_hold_until else "glide"

        sl = tuple(int(round(self._prev_left[i] * (1 - alpha_l) + l_rgb[i] * alpha_l)) for i in range(3))
        sr = tuple(int(round(self._prev_right[i] * (1 - alpha_r) + r_rgb[i] * alpha_r)) for i in range(3))
        sld = int(round(self._prev_ldim * (1 - alpha_l) + l_dim * alpha_l))
        srd = int(round(self._prev_rdim * (1 - alpha_r) + r_dim * alpha_r))
        self._prev_left, self._prev_right = sl, sr  # type: ignore[assignment]
        self._prev_hue_l = _rgb_to_hue_deg(sl)  # type: ignore[arg-type]
        self._prev_hue_r = _rgb_to_hue_deg(sr)  # type: ignore[arg-type]
        self._prev_ldim, self._prev_rdim = sld, srd

        if backlight_mode:
            # Eye-comfort cinema envelope: raised dark floor -> gentle 12%-38% glow
            lo, hi = 12, 38
            el = max(0.18, sld / 100.0)
            er = max(0.18, srd / 100.0)
            mapped_l = int(round(lo + el * (hi - lo)))
            mapped_r = int(round(lo + er * (hi - lo)))
        else:
            # 3-Mode Intensity Mapping: bright (45-100%), mid (25-75%), dim (15-40%)
            lo, hi = {"bright": (45, 100), "mid": (25, 75), "dim": (15, 40)}.get(intensity_mode, (45, 100))
            mapped_l = int(round(lo + (sld / 100.0) * (hi - lo)))
            mapped_r = int(round(lo + (srd / 100.0) * (hi - lo)))

        frame = BulbFrame(sl, mapped_l, sr, mapped_r)  # type: ignore[arg-type]
        return apply_fixture_mode(frame, fixture_mode, time.monotonic())
