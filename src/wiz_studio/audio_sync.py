# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""Zero-config WASAPI loopback audio DSP engine with AGC, spectral flux beat detection, and bold palettes."""

from __future__ import annotations

import math
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass

import numpy as np
from scipy.fft import rfft, rfftfreq

from .audio_classifier import (
    PANNS_MIN_FILL_SAMPLES,
    PANNS_WINDOW_SAMPLES,
    SILERO_CHUNK_SAMPLES,
    MediaSessionReader,
    PannsMusicClassifier,
    PannsResult,
    SileroVadDetector,
    YamnetClassifier,
    YamnetResult,
    resample_to_16k,
    resample_to_32k,
)
from .color_engine import lerp_rgb_oklab, oklch_to_srgb255
from .scenes import BulbFrame, apply_fixture_mode

if sys.platform == "win32":
    try:
        import pyaudiowpatch as pyaudio  # type: ignore[import-untyped]
    except Exception:
        pyaudio = None
else:
    pyaudio = None

try:
    import sounddevice as sd
except Exception:
    sd = None


# High-contrast vivid music palettes (ID -> list of vibrant RGB stops)
MUSIC_PALETTES: dict[str, list[tuple[int, int, int]]] = {
    "neon_club": [
        (0, 238, 255),  # Electric Cyan
        (255, 0, 170),  # Hot Magenta
        (132, 0, 255),  # Ultraviolet
        (255, 210, 0),  # Laser Gold
    ],
    "bass_inferno": [
        (255, 16, 16),  # Crimson
        (255, 108, 0),  # Molten Orange
        (255, 224, 24),  # Amber Flash
        (190, 0, 82),  # Deep Ember
    ],
    "cyberpunk_stereo": [
        (255, 0, 196),  # Neon Pink
        (0, 250, 255),  # Ice Cyan
        (98, 28, 255),  # Indigo Pulse
        (0, 255, 168),  # Matrix Mint
    ],
    "deep_house": [
        (0, 108, 255),  # Cobalt
        (158, 42, 255),  # Velvet Violet
        (255, 48, 128),  # Sunset Rose
        (0, 220, 200),  # Lagoon Teal
    ],
    "rainbow_reactive": [
        (255, 24, 68),
        (255, 168, 0),
        (0, 240, 120),
        (0, 180, 255),
        (184, 32, 255),
    ],
}

MUSIC_PALETTE_LABELS: dict[str, dict[str, str]] = {
    "it": {
        "neon_club": "Neon Club",
        "bass_inferno": "Bass Inferno",
        "cyberpunk_stereo": "Cyberpunk Stereo",
        "deep_house": "Deep House",
        "rainbow_reactive": "Arcobaleno Reattivo",
    },
    "en": {
        "neon_club": "Neon Club",
        "bass_inferno": "Bass Inferno",
        "cyberpunk_stereo": "Cyberpunk Stereo",
        "deep_house": "Deep House",
        "rainbow_reactive": "Reactive Rainbow",
    },
}


@dataclass
class AudioSnapshot:
    frame: BulbFrame
    left_bands: np.ndarray  # shape (32,) in 0..1
    right_bands: np.ndarray  # shape (32,) in 0..1
    beat_active: bool
    snare_active: bool
    rms_left: float
    rms_right: float
    device_name: str
    agc_gain: float = 1.0
    bpm: float = 120.0
    bpm_confidence: float = 0.0
    beat_phase: float = 0.0
    bar_beat: int = 1
    song_state: str = "groove"  # breakdown | buildup | drop | rhythm_shift | groove
    drop_impact: bool = False
    left_energy: float = 0.0
    right_energy: float = 0.0
    bass_energy: float = 0.0
    snare_energy: float = 0.0
    beat_hold: float = 0.0
    # Instrument separation, speech detector & genre classifier
    kick_energy: float = 0.0
    sub_sustain: float = 0.0
    hihat_density: float = 0.0
    melody_energy: float = 0.0
    harmonic_ratio: float = 0.0
    harmonic_sustain: float = 0.0
    speech_confidence: float = 0.0
    stereo_width: float = 0.0
    genre_tag: str = "pop"  # edm | hiphop | rock | pop | lofi | classical | dialogue | cinema_3axis
    is_silent: bool = False
    media_title: str = ""
    media_artist: str = ""
    media_album: str = ""
    media_status: str = ""
    classifier_source: str = "fallback"  # silero_vad | panns | yamnet | fallback
    yamnet_confidence: float = 0.0
    silero_vad_prob: float = 0.0
    dialogue_protected: bool = False
    axis_percussive: float = 0.0
    axis_harmonic: float = 0.0
    axis_subbass: float = 0.0
    panns_confidence: float = 0.0


def list_audio_devices() -> list[str]:
    """List available WASAPI loopback or input devices."""
    devices: list[str] = ["Auto (Default System Loopback)"]
    if pyaudio is not None:
        try:
            pa = pyaudio.PyAudio()
            try:
                for i in range(pa.get_device_count()):
                    info = pa.get_device_info_by_index(i)
                    if info.get("isLoopbackDevice", False):
                        name = str(info.get("name", f"Loopback {i}"))
                        if name not in devices:
                            devices.append(name)
            finally:
                pa.terminate()
        except Exception:
            pass
    elif sd is not None:
        try:
            for d in sd.query_devices():
                if d.get("max_input_channels", 0) > 0:
                    name = str(d.get("name", ""))
                    if name and name not in devices:
                        devices.append(name)
        except Exception:
            pass
    return devices


# Per-genre lighting parameter profiles (smoothly cross-faded over 750ms on confirmed transitions)
_GENRE_PROFILES: dict[str, dict[str, float]] = {
    "edm": {"react_gain": 1.15, "decay_speed": 1.25, "hue_jump_scale": 1.25, "blend_rate": 0.68, "vocal_mode": 0.0},
    "hiphop": {"react_gain": 1.10, "decay_speed": 0.95, "hue_jump_scale": 1.05, "blend_rate": 0.56, "vocal_mode": 0.0},
    "rock": {"react_gain": 1.08, "decay_speed": 1.10, "hue_jump_scale": 1.10, "blend_rate": 0.64, "vocal_mode": 0.0},
    "pop": {"react_gain": 1.00, "decay_speed": 1.00, "hue_jump_scale": 1.00, "blend_rate": 0.45, "vocal_mode": 0.0},
    "lofi": {"react_gain": 0.60, "decay_speed": 0.50, "hue_jump_scale": 0.45, "blend_rate": 0.12, "vocal_mode": 0.0},
    "classical": {
        "react_gain": 0.55,
        "decay_speed": 0.45,
        "hue_jump_scale": 0.40,
        "blend_rate": 0.10,
        "vocal_mode": 0.0,
    },
    "cinema_3axis": {
        "react_gain": 1.00,
        "decay_speed": 0.85,
        "hue_jump_scale": 0.80,
        "blend_rate": 0.35,
        "vocal_mode": 0.0,
    },
    "dialogue": {
        "react_gain": 0.35,
        "decay_speed": 0.40,
        "hue_jump_scale": 0.15,
        "blend_rate": 0.08,
        "vocal_mode": 1.0,
    },
}


class AudioSyncEngine:
    """Real-time stereo FFT analyzer with rolling 3s AGC and spectral-flux beat detection."""

    NUM_BANDS = 32
    FFT_SIZE = 2048
    AGC_WINDOW_S = 3.0
    SILENCE_CLOSE_RMS = 0.003  # ≈ -50.5 dB (hard pre-AGC noise gate closes)
    SILENCE_OPEN_RMS = 0.004  # ≈ -48.0 dB (gate re-opens on real audio)
    SILENCE_RELEASE_S = 0.250  # 250ms release hysteresis before settling to silence

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running = False
        self._thread: threading.Thread | None = None
        self.mode: str = "music"  # "music" | "video_audio"
        self._device_name = "Stopped"
        self._sample_rate = 48000
        self._ring_l = np.zeros(self.FFT_SIZE, dtype=np.float32)
        self._ring_r = np.zeros(self.FFT_SIZE, dtype=np.float32)
        self._window = np.hanning(self.FFT_SIZE).astype(np.float32)
        self._band_edges = np.geomspace(25.0, 16000.0, 17)  # 16 Mel/log bands/side (25 Hz - 16 kHz)
        self._spec_peak_window: deque[tuple[float, float]] = deque()

        # Mode-specialized neural audio engines:
        # - video_audio: Silero VAD ONNX (~2.1 MB, 512-sample @ 16 kHz) + Continuous 3-Axis DSP
        # - music: PANNs MobileNetV2 ONNX (~19.8 MB, 527 AudioSet @ 32 kHz)
        self.media_reader = MediaSessionReader()
        self.silero_vad = SileroVadDetector()
        self.panns = PannsMusicClassifier()
        self.yamnet = YamnetClassifier()  # kept for backwards compatibility
        self._wav16_ring = np.zeros(16000 * 2, dtype=np.float32)
        self._wav16_filled = 0
        self._vad_pending = np.zeros(0, dtype=np.float32)
        self._silero_vad_prob = 0.0
        self._dialogue_protected = False
        self._wav32_ring = np.zeros(PANNS_WINDOW_SAMPLES, dtype=np.float32)
        self._wav32_filled = 0
        self._last_panns_t = 0.0
        self._panns_res = PannsResult()
        self._last_yamnet_t = 0.0
        self._yamnet_res = YamnetResult()
        self._axis_percussive = 0.0
        self._axis_harmonic = 0.0
        self._axis_subbass = 0.0
        self._classifier_source = "fallback"

        # Rolling 3-second AGC peak/RMS tracker
        self._rms_window: deque[tuple[float, float]] = deque()
        self._peak_window: deque[tuple[float, float]] = deque()
        self._agc_gain = 4.0

        # Spectral flux beat & snare/drop detectors
        self._prev_mag_bass: np.ndarray | None = None
        self._prev_mag_snare: np.ndarray | None = None
        self._bass_flux_hist: deque[float] = deque(maxlen=40)
        self._snare_flux_hist: deque[float] = deque(maxlen=40)
        self._last_beat_t = 0.0
        self._last_snare_t = 0.0
        self._beat_hold = 0.0
        self._snare_hold = 0.0

        # Dynamic bold color state
        self._palette_idx_l = 0
        self._palette_idx_r = 1
        self._swap_flip = False
        self._flow_hue = 200.0
        self._flow_hue_r = 320.0
        self._cur_l_rgb: tuple[int, int, int] = (0, 238, 255)
        self._cur_r_rgb: tuple[int, int, int] = (255, 0, 170)
        self._target_l_rgb: tuple[int, int, int] = (0, 238, 255)
        self._target_r_rgb: tuple[int, int, int] = (255, 0, 170)

        self._smooth_l_bands = np.zeros(self.NUM_BANDS, dtype=np.float32)
        self._smooth_r_bands = np.zeros(self.NUM_BANDS, dtype=np.float32)
        self._prev_l_dim = 15.0
        self._prev_r_dim = 15.0
        self.error_message = ""

        # Real-Time Harmonic Comb-Filter BPM Detector (8s / 800-frame onset envelope @ 100 Hz)
        self._onset_env: deque[tuple[float, float]] = deque(maxlen=800)
        self._onset_local_win: deque[tuple[float, float]] = deque(maxlen=120)
        self._bpm_hist: deque[float] = deque(maxlen=5)
        self._prev_log_kick_bpm: np.ndarray | None = None
        self._prev_log_snare_bpm: np.ndarray | None = None
        self._bpm: float = 120.0
        self._bpm_confidence: float = 0.0
        self._last_bpm_est_t: float = 0.0
        self._fast_relock_until: float = 0.0
        self._tap_times: deque[float] = deque(maxlen=6)

        # Predictive Beat Clock & 4/4 Bar Counter (latency-compensated look-ahead firing)
        self._last_analyze_t: float = 0.0
        self._beat_phase: float = 0.0
        self._bar_beat: int = 1
        self._last_pred_beat_t: float = 0.0

        # Song Section & Rhythm-Change State Machine
        self._bass_hist_t: deque[tuple[float, float]] = deque(maxlen=600)
        self._high_hist_t: deque[tuple[float, float]] = deque(maxlen=600)
        self._onset_times: deque[float] = deque(maxlen=120)
        self._prev_density: float = 0.0
        self._song_state: str = "groove"  # breakdown | buildup | drop | rhythm_shift | groove
        self._drop_until: float = 0.0
        self._shift_until: float = 0.0
        self._last_drop_t: float = 0.0

        # Harmonic-percussive, instrument band & spoken dialogue separation state
        self._prev_mag_kick: np.ndarray | None = None
        self._prev_mag_hihat: np.ndarray | None = None
        self._prev_mag_mid: np.ndarray | None = None
        self._prev_mag_sustain: np.ndarray | None = None
        self._prev_sustain_peaks: np.ndarray | None = None
        self._sustain_buf: deque[tuple[float, np.ndarray, np.ndarray]] = deque(maxlen=40)
        self._harmonic_sustain: float = 0.0
        self._stereo_width: float = 0.0
        self._kick_flux_hist: deque[float] = deque(maxlen=40)
        self._hihat_times: deque[float] = deque(maxlen=80)
        self._sub_sustain: float = 0.0
        self._harmonic_ema: float = 0.0
        self._speech_env_hist: deque[tuple[float, float]] = deque(maxlen=180)
        self._speech_conf: float = 0.0
        self._speech_energy_ema: float = 0.0
        self._genre_tag: str = "pop"
        self._last_genre_t: float = 0.0
        self._perc_hist: deque[float] = deque(maxlen=60)
        self._centroid_hist: deque[float] = deque(maxlen=60)
        self._bt_ratio_hist: deque[float] = deque(maxlen=60)
        self._rms_hist_5s: deque[tuple[float, float]] = deque(maxlen=400)
        # Sticky genre hysteresis (~4s exp accumulator + dwell timer) & 750ms cross-fade
        self._genre_scores: dict[str, float] = {k: (1.0 if k == "pop" else 0.0) for k in _GENRE_PROFILES}
        self._candidate_genre: str = "pop"
        self._candidate_since: float = 0.0
        self._prev_genre_profile: dict[str, float] = dict(_GENRE_PROFILES["pop"])
        self._target_genre_profile: dict[str, float] = dict(_GENRE_PROFILES["pop"])
        self._genre_fade_start_t: float = -10.0
        self._genre_fade_s: float = 0.750
        # Pre-AGC silence noise gate state (starts silent so idle noise never triggers)
        self._is_silent: bool = True
        self._below_gate_since: float = 0.0

    def tap_tempo(self, now: float | None = None) -> float:
        """Record a manual Tap-Tempo beat and lock BPM cleanly within 60..190 BPM."""
        t = time.monotonic() if now is None else now
        if self._tap_times and (t - self._tap_times[-1]) > 2.5:
            self._tap_times.clear()
        self._tap_times.append(t)
        if len(self._tap_times) >= 2:
            diffs = [
                self._tap_times[i] - self._tap_times[i - 1]
                for i in range(1, len(self._tap_times))
                if 0.28 <= (self._tap_times[i] - self._tap_times[i - 1]) <= 1.2
            ]
            if diffs:
                bpm = max(60.0, min(190.0, 60.0 / (sum(diffs) / len(diffs))))
                self._bpm = round(bpm, 1)
                self._bpm_confidence = 0.96
                self._beat_phase = 0.0
                self._bar_beat = 1
        return self._bpm

    def scale_bpm(self, factor: float) -> float:
        """Apply octave multiplier (0.5x or 2.0x) clamped cleanly to 60..190 BPM."""
        nxt = max(60.0, min(190.0, self._bpm * float(factor)))
        self._bpm = round(nxt, 1)
        self._bpm_confidence = max(self._bpm_confidence, 0.75)
        return self._bpm

    def _estimate_bpm_autocorr(self, now: float) -> tuple[float, float]:
        """Harmonic comb-filter tempogram (65..185 BPM @ 0.5 BPM) with Gaussian prior & parabolic peak."""
        cutoff = now - 8.0
        while self._onset_env and self._onset_env[0][0] < cutoff:
            self._onset_env.popleft()
        if len(self._onset_env) < 28:
            return self._bpm, self._bpm_confidence

        ts = np.array([p[0] for p in self._onset_env], dtype=np.float64)
        vs = np.array([p[1] for p in self._onset_env], dtype=np.float64)
        span = float(ts[-1] - ts[0])
        if span < 2.2:
            return self._bpm, self._bpm_confidence

        # Resample onto uniform 100 Hz (10ms) grid (max 800 frames = 8.0s)
        n_grid = min(800, max(220, int(round(span * 100.0))))
        grid_t = np.linspace(ts[0], ts[-1], n_grid)
        env_raw = np.interp(grid_t, ts, vs)

        # Local adaptive mean subtraction (0.35s = 35 frames) + soft peak-picking
        k_win = 35
        if n_grid > k_win:
            pad = k_win // 2
            padded = np.pad(env_raw, pad, mode="edge")
            csum = np.cumsum(np.insert(padded, 0, 0.0))
            local_mean = (csum[k_win:] - csum[:-k_win])[:n_grid] / float(k_win)
            env_hp = np.maximum(0.0, env_raw - local_mean)
        else:
            env_hp = np.maximum(0.0, env_raw - float(np.mean(env_raw)))

        # Emphasize rhythmic transient peaks while suppressing flat inter-beat leakage
        e_std = float(np.std(env_hp))
        if e_std > 1e-6:
            thresh = float(np.mean(env_hp)) + 0.35 * e_std
            peaks = np.zeros_like(env_hp)
            if n_grid >= 3:
                is_local_max = (env_hp[1:-1] >= env_hp[:-2]) & (env_hp[1:-1] >= env_hp[2:])
                peaks[1:-1] = np.where(is_local_max & (env_hp[1:-1] >= thresh), env_hp[1:-1], 0.0)
            env = np.where(peaks > 0.0, peaks, env_hp * 0.15)
            # Gentle 3-frame kernel (~30ms) handles drummer micro-timing & fractional lag alignment
            if n_grid >= 3:
                env = np.convolve(env, np.array([0.25, 0.5, 0.25], dtype=np.float64), mode="same")
        else:
            env = env_hp

        env = env - float(np.mean(env))
        energy = float(np.dot(env, env))
        if energy < 1e-6:
            return self._bpm, self._bpm_confidence

        acf = np.correlate(env, env, mode="full")[n_grid - 1 :] / energy

        def _acf_interp(lag_f: float) -> float:
            if lag_f < 1.0 or lag_f >= n_grid - 1.0:
                return 0.0
            i0 = int(lag_f)
            frac = lag_f - i0
            return float(acf[i0] * (1.0 - frac) + acf[i0 + 1] * frac)

        # Evaluate 65.0 .. 185.0 BPM at 0.5 BPM resolution (241 candidates)
        bpms = np.arange(65.0, 185.01, 0.5, dtype=np.float64)
        scores = np.zeros(bpms.size, dtype=np.float64)
        for idx, bpm_c in enumerate(bpms):
            t_lag = 6000.0 / float(bpm_c)
            if t_lag <= 1.0 or t_lag >= n_grid - 2.0:
                continue
            # Harmonic comb autocorrelation: sum T, 2T, and 3T
            comb = 0.55 * _acf_interp(t_lag)
            w_sum = 0.55
            if 2.0 * t_lag < n_grid - 1.0:
                comb += 0.30 * _acf_interp(2.0 * t_lag)
                w_sum += 0.30
            if 3.0 * t_lag < n_grid - 1.0:
                comb += 0.15 * _acf_interp(3.0 * t_lag)
                w_sum += 0.15
            s = comb / w_sum
            if 0.5 * t_lag >= 2.0:
                s += 0.06 * _acf_interp(0.5 * t_lag)
            # Gentle Gaussian perceptual tempo prior centered at 118 BPM (sigma = 36 BPM)
            prior = math.exp(-0.5 * ((float(bpm_c) - 118.0) / 36.0) ** 2)
            scores[idx] = s * (0.72 + 0.28 * prior)

        best_idx = int(np.argmax(scores))
        best_score = float(scores[best_idx])
        best_bpm = float(bpms[best_idx])

        # Parabolic interpolation around peak for sub-0.2 BPM fractional precision
        if 0 < best_idx < bpms.size - 1:
            y0, y1, y2 = float(scores[best_idx - 1]), best_score, float(scores[best_idx + 1])
            denom = y0 - 2.0 * y1 + y2
            if abs(denom) > 1e-8:
                delta = max(-0.5, min(0.5, 0.5 * (y0 - y2) / denom))
                best_bpm = best_bpm + delta * 0.5

        cur_mask = np.abs(bpms - self._bpm) <= 2.5
        cur_score = float(np.max(scores[cur_mask])) if np.any(cur_mask) else 0.0

        conf = max(0.0, min(1.0, best_score * 1.45))
        if conf < 0.12:
            return self._bpm, round(max(0.0, self._bpm_confidence * 0.96), 2)

        # Octave disambiguation: only jump half/double when 2x/0.5x score is > 1.45x stronger
        ratio = best_bpm / max(1.0, self._bpm)
        is_octave = abs(ratio - 2.0) < 0.09 or abs(ratio - 0.5) < 0.05
        if is_octave and self._bpm_confidence > 0.35 and best_score <= max(cur_score, 0.18) * 1.45:
            return self._bpm, round(self._bpm_confidence, 2)

        if self._bpm_confidence > 0.30 and abs(best_bpm - self._bpm) / max(1.0, self._bpm) > 0.08 and not is_octave:
            self._fast_relock_until = now + 1.2
            self._shift_until = now + 2.0

        # Adaptive median + EMA filter with ±1.5 BPM jitter deadband once locked
        self._bpm_hist.append(best_bpm)
        med_bpm = float(np.median(self._bpm_hist))
        in_fast = now < self._fast_relock_until
        if self._bpm_confidence >= 0.45 and not in_fast and abs(med_bpm - self._bpm) <= 1.5:
            new_bpm = self._bpm
        else:
            alpha = 0.55 if in_fast else (0.20 + 0.22 * conf)
            new_bpm = self._bpm * (1.0 - alpha) + med_bpm * alpha
        new_conf = self._bpm_confidence * 0.65 + conf * 0.35
        return round(max(65.0, min(185.0, new_bpm)), 1), round(max(0.0, min(1.0, new_conf)), 2)

    @staticmethod
    def _classify_genre(
        *,
        bpm: float,
        centroid_hz: float,
        bt_ratio: float,
        perc_ratio: float,
        harmonic_ratio: float,
        sub_sustain: float,
        hihat_density: float,
        melody_energy: float,
        speech_conf: float,
        kick_energy: float = 0.0,
        snare_energy: float = 0.0,
        bpm_confidence: float = 0.0,
        sub_bass_ratio: float = 0.0,
        pause_ratio: float = 0.0,
        hihat_energy: float = 0.0,
        harmonic_sustain: float = 0.0,
        air_ratio: float = 0.0,
        stereo_width: float = 0.0,
        allow_dialogue: bool = True,
    ) -> str:
        """Classify live audio stream into lighting-actionable genre / content tag."""
        # First-class Classical / Orchestral / Piano detection (works in BOTH Music & Video+Audio)
        low_drums = (kick_energy < 0.25) and (snare_energy < 0.25)
        is_classical_audio = low_drums and (stereo_width > 0.12 or harmonic_sustain >= 0.28)
        if is_classical_audio and sub_sustain < 0.28:
            return "classical"

        # Dialogue / Speech strictly for narrow-band mono, non-sustained speech in video_audio mode
        if allow_dialogue and speech_conf >= 0.48 and stereo_width <= 0.12 and harmonic_sustain < 0.28:
            if (
                kick_energy < 0.15
                and snare_energy < 0.15
                and sub_sustain < 0.22
                and sub_bass_ratio < 0.22
                and hihat_density < 0.20
                and melody_energy > 0.12
            ):
                return "dialogue"
            if bpm_confidence < 0.48 and sub_bass_ratio < 0.25:
                return "dialogue"

        # Prioritize Rap / Hip-Hop / Trap (70-105 BPM or 135-175 BPM half-time)
        is_hh_tempo = (70.0 <= bpm <= 105.0) or (135.0 <= bpm <= 175.0)
        has_808_or_kick = (sub_sustain >= 0.28) or (kick_energy >= 0.35)
        has_rap_texture = (melody_energy >= 0.18) or (hihat_density >= 0.18)
        if is_hh_tempo and has_808_or_kick and has_rap_texture:
            return "hiphop"

        # Soft vocal tracks / held notes route cleanly to Lo-Fi / Ambient or Pop / Indie
        if perc_ratio < 0.20 and (harmonic_ratio >= 0.48 or harmonic_sustain >= 0.45):
            return "lofi"
        if 116.0 <= bpm <= 148.0 and (bt_ratio >= 1.15 or sub_sustain >= 0.26) and perc_ratio >= 0.24:
            return "edm"
        if 92.0 <= bpm <= 170.0 and perc_ratio >= 0.26 and melody_energy >= 0.26 and centroid_hz >= 900.0:
            return "rock"
        return "pop"

    def _update_genre_hysteresis(self, candidate: str, now: float, dt: float, *, fast_ai: bool = False) -> str:
        """Sticky confidence accumulator + dwell timer & 750ms cross-fade."""
        tau = 0.7 if fast_ai else (0.9 if candidate == "dialogue" else 4.0)
        alpha = 1.0 - math.exp(-dt / tau)
        for k in _GENRE_PROFILES:
            target = 1.0 if k == candidate else 0.0
            self._genre_scores[k] = self._genre_scores.get(k, 0.0) * (1.0 - alpha) + target * alpha

        top_genre = max(self._genre_scores, key=lambda k: self._genre_scores[k])
        if top_genre != self._candidate_genre:
            self._candidate_genre = top_genre
            self._candidate_since = now

        if top_genre != self._genre_tag:
            required_dwell = 1.0 if fast_ai else (1.5 if top_genre == "dialogue" else 3.5)
            if (now - self._candidate_since) >= required_dwell:
                self._prev_genre_profile = self._current_genre_profile(now)
                self._target_genre_profile = dict(_GENRE_PROFILES[top_genre])
                self._genre_fade_start_t = now
                self._genre_tag = top_genre
        return self._genre_tag

    def _current_genre_profile(self, now: float) -> dict[str, float]:
        """Linearly cross-fade all genre lighting parameters over 750ms."""
        elapsed = now - self._genre_fade_start_t
        if elapsed >= self._genre_fade_s:
            return dict(self._target_genre_profile)
        t = max(0.0, min(1.0, elapsed / self._genre_fade_s))
        return {
            k: self._prev_genre_profile.get(k, v) * (1.0 - t) + v * t for k, v in self._target_genre_profile.items()
        }

    @staticmethod
    def _compute_raw_speech_confidence(
        *,
        syllable_mod: float,
        vocal_to_sub_ratio: float = 0.0,
        bpm_confidence: float = 0.0,
        harmonic_sustain: float = 0.0,
        rms_avg: float = 0.0,
        allow_dialogue: bool = True,
        kick_energy: float = 0.0,
        snare_energy: float = 0.0,
        vocal_energy: float = 0.0,
        # Kept optional for backwards-compatible keyword callers
        speech_focus: float = 0.0,
        sub_bass_ratio: float = 0.0,
        hihat_energy: float = 0.0,
        hihat_density: float = 0.0,
        pause_ratio: float = 0.0,
        air_ratio: float = 0.0,
    ) -> float:
        """Weighted continuous speech-cadence score (0.0..1.0) for movie/YouTube/podcast dialogue.

        - Zero-drum vocal rule (video_audio only): kick < 0.12 & snare < 0.12 & vocal > 0.20
          ignores fake syllable-rate bpm_confidence and boosts score >= 0.75 directly.
        - +0.45: syllable modulation (3-6 Hz in 300 Hz - 3.2 kHz)
        - +0.30: vocal band dominance (> 2.8x sub-bass energy)
        - +0.25: lack of strong drum grid (bpm_confidence < 0.48)
        - -0.35: penalty when strong sustained singing pitch (harmonic_sustain > 0.58)
        Strictly 0.0 when allow_dialogue=False (Sync Musica mode).
        """
        if not allow_dialogue or rms_avg < 0.0008:
            return 0.0

        # If caller supplied legacy sub_bass_ratio without vocal_to_sub_ratio, derive rough ratio
        v2s = vocal_to_sub_ratio
        if v2s <= 0.0 and sub_bass_ratio > 0.0:
            v2s = max(0.0, (speech_focus / max(0.05, sub_bass_ratio)) * 0.5)

        zero_drum_vocal = (
            (kick_energy < 0.12) and (snare_energy < 0.12) and (vocal_energy > 0.20) and (harmonic_sustain <= 0.58)
        )
        syl_term = 0.45 * max(0.0, min(1.0, float(syllable_mod)))
        dom_term = 0.30 if v2s > 2.8 else 0.30 * max(0.0, (v2s - 1.0) / 1.8)
        grid_term = 0.25 if (zero_drum_vocal or bpm_confidence < 0.48) else 0.0
        sustain_penalty = -0.35 if (harmonic_sustain > 0.58 and not zero_drum_vocal) else 0.0
        score = max(0.0, min(1.0, syl_term + dom_term + grid_term + sustain_penalty))
        if zero_drum_vocal:
            return max(0.75, score)
        return score

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def device_name(self) -> str:
        return self._device_name

    def set_mode(self, mode: str) -> None:
        """Explicitly set DSP context mode ('music' or 'video_audio')."""
        norm = "video_audio" if mode == "video_audio" else "music"
        self.mode = norm
        if norm != "video_audio" and self._genre_tag == "dialogue":
            self._genre_tag = "pop"
            self._genre_scores["dialogue"] = 0.0
            self._genre_scores["pop"] = max(self._genre_scores.get("pop", 0.0), 0.7)
            self._speech_conf = 0.0

    def start(self, preferred_device: str = "", *, mode: str | None = None) -> None:
        if mode is not None:
            self.set_mode(mode)
        if self._running:
            return
        self.error_message = ""
        self._running = True
        self.media_reader.start()
        self.silero_vad.ensure_loaded_async()
        self.panns.ensure_loaded_async()
        self._thread = threading.Thread(target=self._capture_loop, args=(preferred_device,), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        self.media_reader.stop()
        self.silero_vad.reset_state()
        if self._thread is not None:
            self._thread.join(timeout=1.2)
            self._thread = None
        self._smooth_l_bands.fill(0.0)
        self._smooth_r_bands.fill(0.0)

    def _push_stereo(self, left: np.ndarray, right: np.ndarray) -> None:
        n = min(len(left), self.FFT_SIZE)
        if n <= 0:
            return
        mono_chunk = 0.5 * (left[:n].astype(np.float32, copy=False) + right[:n].astype(np.float32, copy=False))
        wav16 = resample_to_16k(mono_chunk, self._sample_rate)
        wav32 = resample_to_32k(mono_chunk, self._sample_rate)
        with self._lock:
            self._ring_l = np.roll(self._ring_l, -n)
            self._ring_r = np.roll(self._ring_r, -n)
            self._ring_l[-n:] = left[-n:]
            self._ring_r[-n:] = right[-n:]
            if wav16.size > 0:
                m = min(wav16.size, self._wav16_ring.size)
                self._wav16_ring = np.roll(self._wav16_ring, -m)
                self._wav16_ring[-m:] = wav16[-m:]
                self._wav16_filled = min(self._wav16_ring.size, self._wav16_filled + m)
                # Queue 16 kHz chunks for exact 512-sample Silero VAD frames (cap backlog at 4 chunks)
                self._vad_pending = np.concatenate((self._vad_pending, wav16))
                if self._vad_pending.size > SILERO_CHUNK_SAMPLES * 4:
                    self._vad_pending = self._vad_pending[-(SILERO_CHUNK_SAMPLES * 4) :]
            if wav32.size > 0:
                m32 = min(wav32.size, self._wav32_ring.size)
                self._wav32_ring = np.roll(self._wav32_ring, -m32)
                self._wav32_ring[-m32:] = wav32[-m32:]
                self._wav32_filled = min(self._wav32_ring.size, self._wav32_filled + m32)

    def _capture_loop(self, preferred_device: str) -> None:
        if pyaudio is not None and self._run_pyaudiowpatch(preferred_device):
            return
        if sd is not None and self._run_sounddevice(preferred_device):
            return
        self.error_message = "No audio loopback device available."
        self._device_name = "Unavailable"
        self._running = False

    def _run_pyaudiowpatch(self, preferred_device: str) -> bool:
        pa = None
        stream = None
        try:
            pa = pyaudio.PyAudio()
            target_info = None
            want = preferred_device.strip()
            if want and not want.startswith("Auto"):
                for i in range(pa.get_device_count()):
                    info = pa.get_device_info_by_index(i)
                    if info.get("isLoopbackDevice", False) and info.get("name") == want:
                        target_info = info
                        break

            if target_info is None:
                wasapi_info = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
                default_speakers = pa.get_device_info_by_index(wasapi_info["defaultOutputDevice"])
                if not default_speakers.get("isLoopbackDevice", False):
                    for loopback in pa.get_loopback_device_info_generator():
                        if default_speakers["name"] in loopback["name"]:
                            target_info = loopback
                            break
                else:
                    target_info = default_speakers
                if target_info is None:
                    for loopback in pa.get_loopback_device_info_generator():
                        target_info = loopback
                        break

            if target_info is None:
                return False

            channels = max(1, int(target_info["maxInputChannels"]))
            rate = int(target_info["defaultSampleRate"])
            self._sample_rate = rate
            self._device_name = str(target_info.get("name", "WASAPI Loopback"))

            def _cb(in_data: bytes, _frame_count: int, _time_info: dict, _status: int):
                if not self._running:
                    return (None, pyaudio.paComplete)
                arr = np.frombuffer(in_data, dtype=np.float32)
                if channels >= 2 and arr.size >= channels:
                    reshaped = arr.reshape(-1, channels)
                    self._push_stereo(reshaped[:, 0], reshaped[:, 1])
                elif arr.size > 0:
                    self._push_stereo(arr, arr)
                return (None, pyaudio.paContinue)

            stream = pa.open(
                format=pyaudio.paFloat32,
                channels=channels,
                rate=rate,
                frames_per_buffer=512,
                input=True,
                input_device_index=int(target_info["index"]),
                stream_callback=_cb,
            )
            stream.start_stream()
            while self._running and stream.is_active():
                time.sleep(0.05)
            return True
        except Exception as exc:
            self.error_message = f"WASAPI loopback error: {exc}"
            return False
        finally:
            try:
                if stream is not None:
                    stream.stop_stream()
                    stream.close()
            except Exception:
                pass
            try:
                if pa is not None:
                    pa.terminate()
            except Exception:
                pass

    def _run_sounddevice(self, preferred_device: str) -> bool:
        try:
            dev_idx = None
            if preferred_device and not preferred_device.startswith("Auto"):
                for idx, d in enumerate(sd.query_devices()):
                    if d.get("name") == preferred_device:
                        dev_idx = idx
                        break
            info = sd.query_devices(dev_idx, kind="input")
            channels = min(2, max(1, int(info.get("max_input_channels", 2))))
            rate = int(info.get("default_samplerate", 48000))
            self._sample_rate = rate
            self._device_name = str(info.get("name", "sounddevice input"))

            def _cb(indata: np.ndarray, _frames: int, _t: object, _status: object) -> None:
                if indata.shape[1] >= 2:
                    self._push_stereo(indata[:, 0], indata[:, 1])
                else:
                    self._push_stereo(indata[:, 0], indata[:, 0])

            with sd.InputStream(
                device=dev_idx,
                channels=channels,
                samplerate=rate,
                blocksize=512,
                dtype="float32",
                callback=_cb,
            ):
                while self._running:
                    time.sleep(0.05)
            return True
        except Exception as exc:
            self.error_message = f"Audio input error: {exc}"
            return False

    def _update_agc(self, now: float, rms: float, peak: float) -> float:
        """Rolling 3-second Automatic Gain Control so quiet & loud tracks hit full dynamic range."""
        self._rms_window.append((now, rms))
        self._peak_window.append((now, peak))
        cutoff = now - self.AGC_WINDOW_S
        while self._rms_window and self._rms_window[0][0] < cutoff:
            self._rms_window.popleft()
        while self._peak_window and self._peak_window[0][0] < cutoff:
            self._peak_window.popleft()

        rolling_peak = max((v for _, v in self._peak_window), default=0.05)
        rolling_rms = max((v for _, v in self._rms_window), default=0.02)
        ref = max(rolling_peak * 0.72, rolling_rms * 2.1, 0.015)
        desired_gain = max(0.8, min(32.0, 0.92 / ref))
        # Fast attenuation on sudden loud drops, smooth rise on quiet intros
        if desired_gain < self._agc_gain:
            self._agc_gain = self._agc_gain * 0.55 + desired_gain * 0.45
        else:
            self._agc_gain = self._agc_gain * 0.94 + desired_gain * 0.06
        return self._agc_gain

    @staticmethod
    def _punch_dimming(energy: float, punchiness: float, beat_boost: float, hold: float) -> float:
        """Wide contrast expansion: 15% floor on quiet passages -> 100% punch on hits."""
        e = max(0.0, min(1.0, energy * (0.78 + 0.35 * punchiness)))
        # Exponential contrast curve (energy ** 1.8) makes drops hit dramatically
        shaped = math.pow(e, 1.8)
        hit_lift = hold * min(0.85, beat_boost * 1.15)
        val = 0.15 + 0.85 * min(1.0, shaped + hit_lift)
        return max(15.0, min(100.0, val * 100.0))

    def analyze(
        self,
        *,
        mode: str = "stereo_pan",
        palette: str = "neon_club",
        punchiness: float = 1.35,
        crossover_hz: int = 140,
        treble_hz: int = 2200,
        sensitivity: float = 1.35,
        beat_boost: float = 0.55,
        fixture_mode: str = "stereo",
        drop_sensitivity: float = 0.70,
        lead_delay_ms: float = 0.0,
        auto_genre: bool = True,
        allow_dialogue: bool | None = None,
        now: float | None = None,
    ) -> AudioSnapshot:
        eff_allow_dialogue = (self.mode == "video_audio") if allow_dialogue is None else bool(allow_dialogue)
        now = time.monotonic() if now is None else now
        dt = max(0.005, min(0.25, now - self._last_analyze_t)) if self._last_analyze_t > 0 else 0.03
        self._last_analyze_t = now
        with self._lock:
            sig_l = self._ring_l.copy()
            sig_r = self._ring_r.copy()
            sr = self._sample_rate

        rms_l = float(np.sqrt(np.mean(sig_l * sig_l)) + 1e-9)
        rms_r = float(np.sqrt(np.mean(sig_r * sig_r)) + 1e-9)
        raw_rms = 0.5 * (rms_l + rms_r)
        peak_now = max(float(np.max(np.abs(sig_l))), float(np.max(np.abs(sig_r))))

        # ── Pre-AGC Hard Silence Noise Gate (rms < 0.003 / -50 dB, 250ms hysteresis) ──
        if raw_rms >= self.SILENCE_OPEN_RMS:
            self._is_silent = False
            self._below_gate_since = 0.0
        elif raw_rms < self.SILENCE_CLOSE_RMS:
            if not self._is_silent:
                if self._below_gate_since <= 0.0:
                    self._below_gate_since = now
                elif (now - self._below_gate_since) >= self.SILENCE_RELEASE_S:
                    self._is_silent = True
        else:
            # Hysteresis band (-50 .. -48 dB): don't arm release prematurely
            if not self._is_silent:
                self._below_gate_since = 0.0

        media_snap = self.media_reader.get_snapshot()

        if self._is_silent:
            # Freeze AGC peak tracking completely so silence never shrinks divisor!
            self._smooth_l_bands *= 0.65
            self._smooth_r_bands *= 0.65
            self._beat_hold = 0.0
            self._snare_hold = 0.0
            self._speech_conf = 0.0
            self._speech_energy_ema = 0.0
            self._sub_sustain = 0.0
            self._harmonic_sustain = 0.0
            self._song_state = "silence"
            # Calm steady low-glow resting color (12% dimming) with zero movement
            rest_frame = apply_fixture_mode(
                BulbFrame(self._cur_l_rgb, 12, self._cur_r_rgb, 12),
                fixture_mode,
                now,
            )
            return AudioSnapshot(
                frame=rest_frame,
                left_bands=self._smooth_l_bands.copy(),
                right_bands=self._smooth_r_bands.copy(),
                beat_active=False,
                snare_active=False,
                rms_left=rms_l,
                rms_right=rms_r,
                device_name=self._device_name,
                agc_gain=self._agc_gain,
                bpm=self._bpm,
                bpm_confidence=self._bpm_confidence,
                beat_phase=round(self._beat_phase, 3),
                bar_beat=self._bar_beat,
                song_state="silence",
                drop_impact=False,
                left_energy=0.0,
                right_energy=0.0,
                bass_energy=0.0,
                snare_energy=0.0,
                beat_hold=0.0,
                kick_energy=0.0,
                sub_sustain=0.0,
                hihat_density=0.0,
                melody_energy=0.0,
                harmonic_ratio=0.0,
                harmonic_sustain=0.0,
                speech_confidence=0.0,
                genre_tag=self._genre_tag,
                is_silent=True,
                media_title=media_snap.title,
                media_artist=media_snap.artist,
                media_album=media_snap.album,
                media_status=media_snap.status,
                classifier_source=self._classifier_source,
                yamnet_confidence=0.0,
                silero_vad_prob=0.0,
                dialogue_protected=False,
                axis_percussive=0.0,
                axis_harmonic=0.0,
                axis_subbass=0.0,
                panns_confidence=0.0,
            )

        rms_avg = raw_rms
        agc = self._update_agc(now, rms_avg, peak_now)
        eff_gain = agc * max(0.35, float(sensitivity)) * 0.65

        spec_l = np.abs(rfft(sig_l * self._window)) / (self.FFT_SIZE * 0.25)
        spec_r = np.abs(rfft(sig_r * self._window)) / (self.FFT_SIZE * 0.25)
        freqs = rfftfreq(self.FFT_SIZE, 1.0 / max(8000, sr))

        # 16 Mel/log bands per side (25 Hz -> 16 kHz) dynamically normalized to rolling 3s peak RMS (val ** 0.55)
        raw_l = np.zeros(self.NUM_BANDS, dtype=np.float32)
        raw_r = np.zeros(self.NUM_BANDS, dtype=np.float32)
        n_vis = 16
        mags_l = np.zeros(n_vis, dtype=np.float32)
        mags_r = np.zeros(n_vis, dtype=np.float32)
        for i in range(n_vis):
            f_lo = float(self._band_edges[i])
            f_hi = float(self._band_edges[i + 1])
            f_c = math.sqrt(f_lo * f_hi)
            mask = (freqs >= f_lo) & (freqs < f_hi)
            if np.any(mask):
                bl = spec_l[mask]
                br = spec_r[mask]
                ml = 0.5 * float(np.sqrt(np.mean(bl * bl))) + 0.5 * float(np.max(bl))
                mr = 0.5 * float(np.sqrt(np.mean(br * br))) + 0.5 * float(np.max(br))
            else:
                nearest = int(np.argmin(np.abs(freqs - f_c)))
                ml = float(spec_l[nearest])
                mr = float(spec_r[nearest])
            # Gentle high-frequency pink-noise tilt so treble bars stay lively alongside bass
            tilt = 1.0 + 0.14 * max(0.0, math.log2(max(25.0, f_c) / 100.0))
            mags_l[i] = ml * tilt
            mags_r[i] = mr * tilt

        band_peak_now = max(float(np.max(mags_l)), float(np.max(mags_r)), 1e-6)
        self._spec_peak_window.append((now, band_peak_now))
        spec_cutoff = now - 3.0
        while self._spec_peak_window and self._spec_peak_window[0][0] < spec_cutoff:
            self._spec_peak_window.popleft()
        rolling_spec_peak = max((v for _, v in self._spec_peak_window), default=band_peak_now)
        spec_ref = max(min(rolling_spec_peak * 0.85, band_peak_now * 2.2), 1e-4)

        for i in range(n_vis):
            nl = max(0.0, min(1.0, float(mags_l[i]) / spec_ref))
            nr = max(0.0, min(1.0, float(mags_r[i]) / spec_ref))
            val_l = math.pow(nl, 0.55)
            val_r = math.pow(nr, 0.55)
            raw_l[2 * i] = raw_l[2 * i + 1] = val_l
            raw_r[2 * i] = raw_r[2 * i + 1] = val_r

        self._smooth_l_bands = np.where(
            raw_l > self._smooth_l_bands,
            self._smooth_l_bands * 0.25 + raw_l * 0.75,
            self._smooth_l_bands * 0.78 + raw_l * 0.22,
        )
        self._smooth_r_bands = np.where(
            raw_r > self._smooth_r_bands,
            self._smooth_r_bands * 0.25 + raw_r * 0.75,
            self._smooth_r_bands * 0.78 + raw_r * 0.22,
        )

        # Normalized stereo width: centered mono podcast ≈ 0.0..0.10, wide orchestral/piano > 0.18
        sw_raw = float(np.mean(np.abs(sig_l - sig_r)) / (np.mean(np.abs(sig_l) + np.abs(sig_r)) + 1e-6))
        self._stereo_width = self._stereo_width * 0.80 + max(0.0, min(1.0, sw_raw)) * 0.20

        # ── Harmonic-Percussive & Instrument Band Separation ──────────────────
        mono = 0.5 * (spec_l + spec_r)
        # 1) Kick Drum & Sub-Bass (28 - 115 Hz) + 808 sustain (30 - 85 Hz)
        kick_mask = (freqs >= 28.0) & (freqs <= 115.0)
        sub808_mask = (freqs >= 30.0) & (freqs <= 85.0)
        bass_hi = max(80.0, float(crossover_hz))
        bass_mask = (freqs >= 30.0) & (freqs <= bass_hi)
        # 2) Snare, Clap (1.8 - 4.5 kHz) & Hi-Hat Transients (5 - 10 kHz)
        snare_mask = (freqs >= 1800.0) & (freqs <= 9000.0)
        clap_mask = (freqs >= 1800.0) & (freqs <= 4500.0)
        hihat_mask = (freqs >= 5000.0) & (freqs <= 10000.0)
        # 3) Lead Vocals & Melodic Instruments (250 Hz - 2.2 kHz)
        mid_mask = (freqs >= 250.0) & (freqs <= 2200.0)
        # 4) Spoken Dialogue Band (300 Hz - 3.2 kHz)
        speech_mask = (freqs >= 300.0) & (freqs <= 3200.0)

        mag_kick = mono[kick_mask] * eff_gain
        mag_sub808 = mono[sub808_mask] * eff_gain
        mag_bass = mono[bass_mask] * eff_gain
        mag_snare = mono[snare_mask] * eff_gain
        mag_clap = mono[clap_mask] * eff_gain
        mag_hihat = mono[hihat_mask] * eff_gain
        mag_mid = mono[mid_mask] * eff_gain

        def _pos_flux(cur_m: np.ndarray, prev_m: np.ndarray | None) -> float:
            if prev_m is not None and prev_m.shape == cur_m.shape:
                return float(np.sum(np.maximum(0.0, cur_m - prev_m)))
            return 0.0

        kick_flux = _pos_flux(mag_kick, self._prev_mag_kick)
        bass_flux = _pos_flux(mag_bass, self._prev_mag_bass)
        snare_flux = _pos_flux(mag_snare, self._prev_mag_snare)
        hihat_flux = _pos_flux(mag_hihat, self._prev_mag_hihat)
        mid_flux = _pos_flux(mag_mid, self._prev_mag_mid)

        self._prev_mag_kick = mag_kick.copy()
        self._prev_mag_bass = mag_bass.copy()
        self._prev_mag_snare = mag_snare.copy()
        self._prev_mag_hihat = mag_hihat.copy()
        self._prev_mag_mid = mag_mid.copy()

        self._kick_flux_hist.append(kick_flux)
        self._bass_flux_hist.append(bass_flux)
        self._snare_flux_hist.append(snare_flux)

        kick_mean = sum(self._kick_flux_hist) / max(1, len(self._kick_flux_hist))
        bass_mean = sum(self._bass_flux_hist) / max(1, len(self._bass_flux_hist))
        snare_mean = sum(self._snare_flux_hist) / max(1, len(self._snare_flux_hist))
        thresh_scale = max(1.18, 1.55 - 0.18 * punchiness)

        kick_onset = (
            len(self._kick_flux_hist) > 6
            and kick_flux > 0.08
            and kick_flux > kick_mean * thresh_scale
            and (now - self._last_beat_t) > 0.17
        )
        beat_active = kick_onset or (
            len(self._bass_flux_hist) > 8
            and bass_flux > 0.08
            and bass_flux > bass_mean * thresh_scale
            and (now - self._last_beat_t) > 0.17
        )
        snare_active = (
            len(self._snare_flux_hist) > 8
            and snare_flux > 0.12
            and snare_flux > snare_mean * (thresh_scale + 0.08)
            and (now - self._last_snare_t) > 0.16
        )
        if hihat_flux > 0.14:
            self._hihat_times.append(now)
        while self._hihat_times and self._hihat_times[0] < now - 2.0:
            self._hihat_times.popleft()
        hihat_density = min(1.0, (len(self._hihat_times) / 2.0) / 10.0)

        # Normalized band energies (voice/mid sensitivity reduced by 35% so rap/vocals don't drown drums)
        kick_e = min(1.0, float(np.mean(mag_kick)) * 1.25) if mag_kick.size else 0.0
        sub808_e = min(1.0, float(np.mean(mag_sub808)) * 1.35) if mag_sub808.size else kick_e
        bass_e = min(1.0, max(kick_e, float(np.mean(mag_bass)) * 1.15)) if mag_bass.size else kick_e
        clap_e = min(1.0, float(np.mean(mag_clap)) * 1.65) if mag_clap.size else 0.0
        snare_e = min(1.0, max(clap_e, float(np.mean(mag_snare)) * 1.75)) if mag_snare.size else 0.0
        hihat_e = min(1.0, float(np.mean(mag_hihat)) * 1.55) if mag_hihat.size else 0.0
        melody_e = min(1.0, float(np.mean(mag_mid)) * (1.45 * 0.65)) if mag_mid.size else 0.0
        high_mask = (freqs >= 1500.0) & (freqs <= 8000.0)
        high_e = min(1.0, float(np.mean(mono[high_mask] * eff_gain)) * 1.85) if np.any(high_mask) else snare_e
        left_e = min(1.0, rms_l * eff_gain * 1.35)
        right_e = min(1.0, rms_r * eff_gain * 1.35)

        # Sustained 808 sub-bass rumble (~350ms EMA on 30-85 Hz) for Hip-Hop / Rap / Trap
        sub_alpha = 1.0 - math.exp(-dt / 0.35)
        self._sub_sustain = self._sub_sustain * (1.0 - sub_alpha) + sub808_e * sub_alpha

        # Harmonic tonal stability vs percussive transient energy
        mid_sum = float(np.sum(mag_mid)) + 1e-6
        perc_ratio = max(0.0, min(1.0, (kick_flux + snare_flux) / (mid_sum * 0.25 + kick_flux + snare_flux + 1e-4)))
        if mag_mid.size:
            eps_m = np.maximum(mag_mid, 1e-5)
            flatness = float(np.exp(np.mean(np.log(eps_m))) / (np.mean(eps_m) + 1e-6))
            raw_harm = max(0.0, min(1.0, (1.0 - flatness) * 0.65 + (1.0 - min(1.0, mid_flux / mid_sum)) * 0.35))
        else:
            raw_harm = 0.0
        self._harmonic_ema = self._harmonic_ema * 0.85 + raw_harm * 0.15

        # Harmonic note-sustain check (180 Hz - 2.5 kHz compared across ~120ms to separate held chords from choppy speech)
        sustain_mask = (freqs >= 180.0) & (freqs <= 2500.0)
        mag_sustain = mono[sustain_mask] * eff_gain
        raw_sustain = 0.0
        if mag_sustain.size >= 4 and rms_avg >= 0.0008:
            top_k = min(3, mag_sustain.size)
            cur_peaks = np.argpartition(mag_sustain, -top_k)[-top_k:]
            # Find a prior frame >= 120ms old so overlapping FFT windows don't fake sustain on speech
            ref_frame = None
            for ts_f, m_f, p_f in self._sustain_buf:
                if (now - ts_f) >= 0.12:
                    ref_frame = (m_f, p_f)
            if ref_frame is not None and ref_frame[0].shape == mag_sustain.shape:
                prev_m, prev_p = ref_frame
                denom = float(np.linalg.norm(mag_sustain) * np.linalg.norm(prev_m)) + 1e-8
                cos_sim = max(0.0, min(1.0, float(np.dot(mag_sustain, prev_m) / denom)))
                matched = sum(1 for cp in cur_peaks if any(abs(int(cp) - int(pp)) <= 1 for pp in prev_p))
                peak_match = matched / float(top_k)
                raw_sustain = 0.55 * cos_sim + 0.45 * peak_match
            self._sustain_buf.append((now, mag_sustain.copy(), cur_peaks.copy()))
            while self._sustain_buf and (now - self._sustain_buf[0][0]) > 1.0:
                self._sustain_buf.popleft()
        self._harmonic_sustain = self._harmonic_sustain * 0.78 + raw_sustain * 0.22

        # Track 5s rolling RMS window to measure genuine silent pauses (< -38 dB)
        self._rms_hist_5s.append((now, rms_avg))
        while self._rms_hist_5s and self._rms_hist_5s[0][0] < now - 5.0:
            self._rms_hist_5s.popleft()
        peak_5s = max((v for _, v in self._rms_hist_5s), default=0.01)
        gap_thresh = max(0.0126, peak_5s * 0.0126) if peak_5s >= 0.04 else 0.0020
        quiet_cnt = sum(1 for _, v in self._rms_hist_5s if v < gap_thresh)
        pause_ratio = quiet_cnt / max(1, len(self._rms_hist_5s))

        # Sub-bass (28-115 Hz) & upper air/treble (> 4 kHz) shares of total spectral energy
        total_spec_e = float(np.sum(mono * eff_gain)) + 1e-6
        sub_bass_ratio = float(np.sum(mag_kick)) / total_spec_e
        air_mask = freqs > 4000.0
        air_ratio = float(np.sum(mono[air_mask] * eff_gain)) / total_spec_e if np.any(air_mask) else 0.0

        # Spoken Dialogue Detector (ONLY enabled in video_audio mode; weighted speech-cadence score)
        speech_e = float(np.mean(mono[speech_mask] * eff_gain)) if np.any(speech_mask) else 0.0
        kick_mean_e = float(np.mean(mag_kick)) if mag_kick.size else 0.0
        vocal_to_sub_ratio = speech_e / max(1e-5, kick_mean_e)
        full_e = float(np.mean(mono * eff_gain)) + 1e-6
        speech_focus = max(0.0, min(1.0, (speech_e / full_e) / 2.2))
        self._speech_energy_ema = self._speech_energy_ema * 0.78 + min(1.0, speech_e * (2.2 * 0.65)) * 0.22
        self._speech_env_hist.append((now, self._speech_energy_ema))
        while self._speech_env_hist and self._speech_env_hist[0][0] < now - 2.5:
            self._speech_env_hist.popleft()

        syllable_mod = 0.0
        if len(self._speech_env_hist) >= 16 and rms_avg >= 0.0008:
            sts = np.array([p[0] for p in self._speech_env_hist], dtype=np.float64)
            svs = np.array([p[1] for p in self._speech_env_hist], dtype=np.float64)
            sspan = float(sts[-1] - sts[0])
            if sspan >= 1.2:
                n_s = max(24, min(100, int(round(sspan * 20.0))))
                sgrid = np.interp(np.linspace(sts[0], sts[-1], n_s), sts, svs)
                sgrid -= float(np.mean(sgrid))
                sspec = np.abs(rfft(sgrid))
                sfreqs = rfftfreq(n_s, sspan / max(1, n_s - 1))
                syl_mask = (sfreqs >= 3.0) & (sfreqs <= 6.0)
                if np.any(syl_mask):
                    syl_p = float(np.mean(sspec[syl_mask]))
                    tot_p = float(np.mean(sspec)) + 1e-6
                    syllable_mod = max(0.0, min(1.0, (syl_p / tot_p) * 0.68))

        raw_speech = self._compute_raw_speech_confidence(
            syllable_mod=syllable_mod,
            vocal_to_sub_ratio=vocal_to_sub_ratio,
            bpm_confidence=self._bpm_confidence,
            harmonic_sustain=self._harmonic_sustain,
            rms_avg=rms_avg,
            allow_dialogue=eff_allow_dialogue,
            kick_energy=kick_e,
            snare_energy=snare_e,
            vocal_energy=melody_e,
        )
        zero_drum_now = eff_allow_dialogue and (kick_e < 0.12) and (snare_e < 0.12) and (melody_e > 0.20)
        if zero_drum_now:
            self._speech_conf = self._speech_conf * 0.55 + raw_speech * 0.45
        else:
            self._speech_conf = self._speech_conf * 0.80 + raw_speech * 0.20

        # Half-wave rectified log-spectral flux onset envelope (strictly percussive bands):
        # - Kick transient band (35-110 Hz, weight 0.65) ignores long 808 sub-bass sustain
        # - Snare / Hi-Hat band (1.8-7.5 kHz, weight 0.35) captures beats 2 & 4 + subdivisions
        bpm_kick_mask = (freqs >= 35.0) & (freqs <= 110.0)
        bpm_snare_mask = (freqs >= 1800.0) & (freqs <= 7500.0)
        log_k = np.log1p(12.0 * (mono[bpm_kick_mask] * eff_gain)) if np.any(bpm_kick_mask) else np.zeros(0)
        log_s = np.log1p(12.0 * (mono[bpm_snare_mask] * eff_gain)) if np.any(bpm_snare_mask) else np.zeros(0)
        k_log_flux = _pos_flux(log_k, self._prev_log_kick_bpm) if log_k.size else 0.0
        s_log_flux = _pos_flux(log_s, self._prev_log_snare_bpm) if log_s.size else 0.0
        if log_k.size:
            self._prev_log_kick_bpm = log_k.copy()
        if log_s.size:
            self._prev_log_snare_bpm = log_s.copy()

        raw_onset = 0.65 * k_log_flux + 0.35 * s_log_flux
        self._onset_local_win.append((now, raw_onset))
        loc_cutoff = now - 0.35
        while self._onset_local_win and self._onset_local_win[0][0] < loc_cutoff:
            self._onset_local_win.popleft()
        loc_mean = sum(v for _, v in self._onset_local_win) / max(1, len(self._onset_local_win))
        onset_strength = max(0.0, raw_onset - loc_mean)
        self._onset_env.append((now, onset_strength))
        if beat_active or snare_active:
            self._onset_times.append(now)

        # Spectral centroid & bass/treble ratio for real-time genre classifier
        spec_sum = float(np.sum(mono)) + 1e-6
        centroid_hz = float(np.sum(freqs * mono) / spec_sum)
        bt_ratio = float(np.mean(mag_bass) / (np.mean(mag_snare) + 1e-4)) if mag_bass.size and mag_snare.size else 1.0
        self._perc_hist.append(perc_ratio)
        self._centroid_hist.append(centroid_hz)
        self._bt_ratio_hist.append(bt_ratio)

        est_interval = 0.4 if now < self._fast_relock_until else 1.0
        if rms_avg >= 0.0005 and (now - self._last_bpm_est_t) >= est_interval:
            self._last_bpm_est_t = now
            self._bpm, self._bpm_confidence = self._estimate_bpm_autocorr(now)

        if rms_avg >= 0.0005:
            # Continuous 3-Axis Physical DSP Blending (computed every frame for cinema & adaptive blend)
            axis_perc = max(0.0, min(1.0, 0.58 * kick_e + 0.42 * snare_e))
            axis_harm = max(0.0, min(1.0, 0.55 * self._harmonic_sustain + 0.45 * self._harmonic_ema))
            axis_sub = max(0.0, min(1.0, self._sub_sustain * 1.15))
            self._axis_percussive = self._axis_percussive * 0.45 + axis_perc * 0.55
            self._axis_harmonic = self._axis_harmonic * 0.72 + axis_harm * 0.28
            self._axis_subbass = self._axis_subbass * 0.65 + axis_sub * 0.35

            # Measure vocal energy without letting mean() across 85 FFT bins dilute speech formants
            vocal_peak_e = min(1.0, float(np.max(mag_mid)) * 0.95) if mag_mid.size else 0.0
            eff_vocal_e = max(melody_e, vocal_peak_e * 0.65, min(1.0, 0.5 * (left_e + right_e)))
            low_drums = (kick_e < 0.25) and (snare_e < 0.25)
            is_classical_like = low_drums and (self._stereo_width > 0.12 or self._harmonic_sustain >= 0.28)
            drum_transient = max(kick_e, snare_e)
            fast_ai = False
            self._dialogue_protected = False

            if eff_allow_dialogue:
                # ── Engine A: video_audio -> Silero VAD (512-sample @ 16 kHz) + Continuous 3-Axis DSP ──
                vad_chunks: list[np.ndarray] = []
                if self.silero_vad.is_ready or self._running:
                    with self._lock:
                        while self._vad_pending.size >= SILERO_CHUNK_SAMPLES:
                            vad_chunks.append(self._vad_pending[:SILERO_CHUNK_SAMPLES].copy())
                            self._vad_pending = self._vad_pending[SILERO_CHUNK_SAMPLES:]
                for ch in vad_chunks:
                    self._silero_vad_prob = self.silero_vad.process_chunk(ch)

                if self.silero_vad.is_ready:
                    self._classifier_source = "silero_vad"
                    # Protect dialogue when Silero >= 0.55 AND drum transients < 0.25 (rap stays punchy!)
                    if self._silero_vad_prob >= 0.55 and drum_transient < 0.25:
                        self._dialogue_protected = True
                        self._speech_conf = max(self._speech_conf, self._silero_vad_prob)
                        if drum_transient < 0.15:
                            self._bpm_confidence = 0.0
                        self._genre_tag = "dialogue"
                        self._candidate_genre = "dialogue"
                        self._target_genre_profile = dict(_GENRE_PROFILES["dialogue"])
                        self._genre_fade_start_t = now - self._genre_fade_s
                    else:
                        self._speech_conf = self._speech_conf * 0.72 + self._silero_vad_prob * 0.28
                        # Zero brittle discrete genre-label jumping in video_audio!
                        self._genre_tag = "cinema_3axis"
                        self._candidate_genre = "cinema_3axis"
                        self._target_genre_profile = {
                            "react_gain": 0.55 + 0.65 * self._axis_percussive + 0.15 * self._axis_subbass,
                            "decay_speed": 0.45 + 0.75 * self._axis_percussive,
                            "hue_jump_scale": 0.30 + 0.90 * self._axis_percussive,
                            "blend_rate": 0.10 + 0.55 * self._axis_percussive * (1.0 - 0.35 * self._axis_harmonic),
                            "vocal_mode": 0.0,
                        }
                        self._genre_fade_start_t = now - self._genre_fade_s
                elif self._yamnet_res.source == "yamnet" and self._yamnet_res.genre is not None:
                    # Backwards-compatible neural fallback if tests/callers inject YAMNet result
                    yam_res = self._yamnet_res
                    self._classifier_source = "yamnet"
                    if yam_res.genre == "dialogue":
                        self._dialogue_protected = True
                        self._speech_conf = max(self._speech_conf, yam_res.speech_prob)
                        if yam_res.drum_prob < 0.15:
                            self._bpm_confidence = 0.0
                        raw_genre = "dialogue"
                        fast_ai = yam_res.confidence >= 0.40
                    else:
                        raw_genre = yam_res.genre
                        fast_ai = yam_res.confidence >= 0.45
                    self._genre_tag = self._update_genre_hysteresis(raw_genre, now, dt, fast_ai=fast_ai)
                else:
                    # Pure DSP fallback when Silero VAD is still loading or offline
                    self._classifier_source = "fallback"
                    if is_classical_like and self._sub_sustain < 0.28:
                        self._speech_conf = self._speech_conf * 0.60
                        raw_genre = "classical"
                    elif (
                        eff_vocal_e > 0.12
                        and kick_e < 0.15
                        and snare_e < 0.15
                        and self._stereo_width <= 0.12
                        and self._harmonic_sustain < 0.28
                    ):
                        self._dialogue_protected = True
                        self._speech_conf = max(self._speech_conf, 0.85)
                        self._bpm_confidence = 0.0
                        raw_genre = "dialogue"
                    else:
                        raw_genre = self._classify_genre(
                            bpm=self._bpm,
                            centroid_hz=sum(self._centroid_hist) / max(1, len(self._centroid_hist)),
                            bt_ratio=sum(self._bt_ratio_hist) / max(1, len(self._bt_ratio_hist)),
                            perc_ratio=sum(self._perc_hist) / max(1, len(self._perc_hist)),
                            harmonic_ratio=self._harmonic_ema,
                            sub_sustain=self._sub_sustain,
                            hihat_density=hihat_density,
                            melody_energy=melody_e,
                            speech_conf=self._speech_conf,
                            kick_energy=kick_e,
                            snare_energy=snare_e,
                            bpm_confidence=self._bpm_confidence,
                            sub_bass_ratio=sub_bass_ratio,
                            pause_ratio=pause_ratio,
                            hihat_energy=hihat_e,
                            harmonic_sustain=self._harmonic_sustain,
                            air_ratio=air_ratio,
                            stereo_width=self._stereo_width,
                            allow_dialogue=True,
                        )
                    self._genre_tag = self._update_genre_hysteresis(raw_genre, now, dt, fast_ai=False)
            else:
                # ── Engine B: music -> PANNs MobileNetV2 ONNX (527 AudioSet @ 32 kHz, 1.0s hop) ──
                if (self.panns.is_ready or self._running) and (
                    self._last_panns_t <= 0.0 or (now - self._last_panns_t) >= 1.0
                ):
                    with self._lock:
                        enough_32 = self._wav32_filled >= PANNS_MIN_FILL_SAMPLES
                        wav32_copy = self._wav32_ring[-self._wav32_filled :].copy() if enough_32 else None
                    if wav32_copy is not None:
                        self._last_panns_t = now
                        self._panns_res = self.panns.classify_waveform(wav32_copy)

                p_res = self._panns_res
                p_active = p_res.source == "panns"
                self._classifier_source = "panns" if p_active else "fallback"

                if p_active and p_res.genre in ("edm", "hiphop", "rock", "classical", "pop"):
                    raw_genre = p_res.genre
                elif is_classical_like and self._sub_sustain < 0.28 and not p_active:
                    raw_genre = "classical"
                else:
                    raw_genre = self._classify_genre(
                        bpm=self._bpm,
                        centroid_hz=sum(self._centroid_hist) / max(1, len(self._centroid_hist)),
                        bt_ratio=sum(self._bt_ratio_hist) / max(1, len(self._bt_ratio_hist)),
                        perc_ratio=sum(self._perc_hist) / max(1, len(self._perc_hist)),
                        harmonic_ratio=self._harmonic_ema,
                        sub_sustain=self._sub_sustain,
                        hihat_density=hihat_density,
                        melody_energy=melody_e,
                        speech_conf=0.0,
                        kick_energy=kick_e,
                        snare_energy=snare_e,
                        bpm_confidence=self._bpm_confidence,
                        sub_bass_ratio=sub_bass_ratio,
                        pause_ratio=pause_ratio,
                        hihat_energy=hihat_e,
                        harmonic_sustain=self._harmonic_sustain,
                        air_ratio=air_ratio,
                        stereo_width=self._stereo_width,
                        allow_dialogue=False,
                    )
                # 3.5s sticky hysteresis + 750ms smooth profile cross-fade
                self._genre_tag = self._update_genre_hysteresis(raw_genre, now, dt, fast_ai=False)

        gprof = self._current_genre_profile(now)

        # Song section & rhythm-change state machine (0.5s short vs 6.0s medium baselines)
        self._bass_hist_t.append((now, bass_e))
        self._high_hist_t.append((now, high_e))
        while self._bass_hist_t and self._bass_hist_t[0][0] < now - 6.0:
            self._bass_hist_t.popleft()
        while self._high_hist_t and self._high_hist_t[0][0] < now - 6.0:
            self._high_hist_t.popleft()
        while self._onset_times and self._onset_times[0] < now - 3.0:
            self._onset_times.popleft()

        bass_05 = [v for t, v in self._bass_hist_t if t >= now - 0.5]
        bass_60 = [v for _, v in self._bass_hist_t]
        high_05 = [v for t, v in self._high_hist_t if t >= now - 0.5]
        high_60 = [v for _, v in self._high_hist_t]
        b_short = sum(bass_05) / max(1, len(bass_05))
        b_med = sum(bass_60) / max(1, len(bass_60))
        h_short = sum(high_05) / max(1, len(high_05))
        h_med = sum(high_60) / max(1, len(high_60))
        bass_ratio = b_short / max(0.04, b_med)
        high_ratio = h_short / max(0.04, h_med)

        # Rhythm density shift (> 35%) -> fast re-lock & fresh palette pair
        density = len(self._onset_times) / 3.0
        if self._prev_density > 0.8 and abs(density - self._prev_density) / self._prev_density > 0.35:
            self._fast_relock_until = now + 1.2
            self._shift_until = now + 1.6
        self._prev_density = self._prev_density * 0.85 + density * 0.15

        # DROP impact threshold scaled by Sensibilità Drop (0..100%, default 70% -> 1.77x)
        ds = max(0.0, min(1.0, float(drop_sensitivity)))
        drop_mult = 2.4 - ds * 0.9
        drop_impact = (
            len(self._bass_hist_t) >= 8
            and bass_e > 0.38
            and bass_ratio > drop_mult
            and (beat_active or bass_flux > 0.12)
            and (now - self._last_drop_t) > 1.8
        )
        if drop_impact:
            self._last_drop_t = now
            self._drop_until = now + 3.2

        if now < self._drop_until:
            self._song_state = "drop"
        elif now < self._shift_until:
            self._song_state = "rhythm_shift"
        elif high_ratio > 1.32 and bass_ratio < 0.85 and h_short > 0.16:
            self._song_state = "buildup"
        elif bass_ratio < 0.55 and rms_avg >= 0.0005:
            self._song_state = "breakdown"
        else:
            self._song_state = "groove"

        # Phase-Locked Loop (PLL) Beat Clock & Wi-Fi latency look-ahead (4/4 bar counter)
        beat_period_s = 60.0 / max(60.0, min(190.0, self._bpm))
        lead_phase = max(0.0, min(0.35, (max(0.0, float(lead_delay_ms)) / 1000.0) / beat_period_s))
        prev_phase = self._beat_phase
        self._beat_phase = (self._beat_phase + dt / beat_period_s) % 1.0
        if (kick_onset or snare_active) and self._bpm_confidence > 0.30:
            # Gentle PLL correction (phase_error * 0.18) locks oscillator to real kick/snare hits
            phase_error = (self._beat_phase - 1.0) if self._beat_phase > 0.5 else self._beat_phase
            self._beat_phase = (self._beat_phase - phase_error * 0.18) % 1.0

        eff_prev = (prev_phase + lead_phase) % 1.0
        eff_now = (self._beat_phase + lead_phase) % 1.0
        pred_hit = (eff_now < eff_prev) and (now - self._last_pred_beat_t) > beat_period_s * 0.55
        if pred_hit and (self._bpm_confidence > 0.30 or beat_active):
            self._last_pred_beat_t = now
            self._bar_beat = (self._bar_beat % 4) + 1
        elif beat_active and (now - self._last_pred_beat_t) > beat_period_s * 0.65:
            self._last_pred_beat_t = now
            self._bar_beat = (self._bar_beat % 4) + 1

        effective_hit = bool(beat_active or pred_hit)
        is_downbeat = effective_hit and self._bar_beat == 1

        colors = MUSIC_PALETTES.get(palette, MUSIC_PALETTES["neon_club"])
        n_col = len(colors)

        # Bold hue jumps (+90°..+140° on Beat 1 / Drop 180° flip; crisp L/R accents on Beats 2-4)
        if drop_impact:
            self._beat_hold = 1.0
            self._swap_flip = not self._swap_flip
            self._flow_hue = (self._flow_hue + 180.0) % 360.0
            self._flow_hue_r = (self._flow_hue + 180.0) % 360.0
            self._palette_idx_l = (self._palette_idx_l + max(1, n_col // 2)) % n_col
            self._palette_idx_r = (self._palette_idx_l + max(1, n_col // 2)) % n_col
        elif effective_hit:
            self._last_beat_t = now
            self._beat_hold = 1.0 if is_downbeat else 0.78
            self._swap_flip = not self._swap_flip
            jump = ((92.0 + 48.0 * min(1.0, bass_e)) if is_downbeat else (45.0 + 35.0 * min(1.0, bass_e))) * gprof[
                "hue_jump_scale"
            ]
            self._flow_hue = (self._flow_hue + jump) % 360.0
            self._flow_hue_r = (self._flow_hue + 140.0) % 360.0
            self._palette_idx_l = (self._palette_idx_l + 1) % n_col
            self._palette_idx_r = (self._palette_idx_l + max(1, n_col // 2)) % n_col
        else:
            # Tempo-aware decay proportional to 60000 / bpm
            decay_factor = math.pow(0.28, dt / max(0.25, beat_period_s))
            self._beat_hold *= decay_factor

        if snare_active:
            self._last_snare_t = now
            self._snare_hold = 1.0
            self._flow_hue_r = (self._flow_hue_r + 88.0) % 360.0
            self._palette_idx_r = (self._palette_idx_r + 1) % n_col
        else:
            self._snare_hold *= 0.68

        # Quiet passage fallback (no audio -> dim standby glow)
        if rms_avg < 0.0005:
            self._beat_hold = 0.0
            self._snare_hold = 0.0
            left_e = 0.0
            right_e = 0.0
            bass_e = 0.0
            snare_e = 0.0

        # Mode mapping with instrument-aware Drums & Melody split + Auto-Genre styling
        if auto_genre and self._genre_tag == "dialogue" and self._speech_conf >= 0.48:
            # Calm flicker-free warm syllable-synced vocal breath (±12%)
            syl_mod = (self._speech_energy_ema - 0.35) * 24.0
            warm_l = lerp_rgb_oklab((255, 196, 128), (255, 224, 178), max(0.0, min(1.0, self._speech_energy_ema)))
            warm_r = lerp_rgb_oklab((245, 186, 120), (255, 214, 168), max(0.0, min(1.0, self._speech_energy_ema)))
            self._target_l_rgb, self._target_r_rgb = warm_l, warm_r
            raw_l_dim = max(36.0, min(60.0, 48.0 + max(-12.0, min(12.0, syl_mod))))
            raw_r_dim = raw_l_dim
        elif auto_genre and self._genre_tag in ("lofi", "classical"):
            # Smooth expressive harmonic waves (warm gold / amber / emerald / twilight)
            w = 0.5 + 0.5 * math.sin(now * 0.55)
            self._target_l_rgb = lerp_rgb_oklab((255, 192, 96), (72, 186, 168), w)
            self._target_r_rgb = lerp_rgb_oklab((124, 96, 214), (255, 174, 88), w)
            raw_l_dim = 32.0 + 42.0 * max(melody_e, w * 0.65)
            raw_r_dim = 32.0 + 42.0 * max(melody_e, (1.0 - w) * 0.65)
        elif mode == "bass_treble":
            # Drums & Melody Split: Left = Kick + Sub-Bass, Right = Snare / Hi-Hat / Lead Melody
            base_l = colors[self._palette_idx_l % n_col]
            base_r = colors[(self._palette_idx_r + 1) % n_col]
            self._target_l_rgb = lerp_rgb_oklab(base_l, (255, 245, 225), 0.35 * self._beat_hold)
            self._target_r_rgb = lerp_rgb_oklab(
                base_r, (220, 250, 255), 0.40 * max(self._snare_hold, hihat_density * 0.5)
            )
            raw_l_dim = self._punch_dimming(
                max(kick_e, self._sub_sustain * 0.85), punchiness, beat_boost, self._beat_hold
            )
            raw_r_dim = self._punch_dimming(
                max(snare_e, melody_e * 0.85, hihat_density * 0.7), punchiness, beat_boost, self._snare_hold
            )
        elif mode == "spectral_flow":
            # Bold OKLab hue jumps driven by flux beats + continuous energy drift
            self._flow_hue = (self._flow_hue + 0.6 + 5.5 * bass_e * punchiness) % 360.0
            self._flow_hue_r = (self._flow_hue_r + 0.6 + 5.0 * snare_e * punchiness) % 360.0
            self._target_l_rgb = oklch_to_srgb255(0.68 + 0.22 * self._beat_hold, 0.29, math.radians(self._flow_hue))
            self._target_r_rgb = oklch_to_srgb255(0.68 + 0.22 * self._snare_hold, 0.29, math.radians(self._flow_hue_r))
            raw_l_dim = self._punch_dimming(max(left_e, bass_e), punchiness, beat_boost, self._beat_hold)
            raw_r_dim = self._punch_dimming(max(right_e, snare_e), punchiness, beat_boost, self._snare_hold)
        else:
            # True Stereo Channel Panning with dramatic L/R palette flips on beats
            idx_a = self._palette_idx_l % n_col
            idx_b = self._palette_idx_r % n_col
            if self._swap_flip:
                self._target_l_rgb, self._target_r_rgb = colors[idx_b], colors[idx_a]
            else:
                self._target_l_rgb, self._target_r_rgb = colors[idx_a], colors[idx_b]
            if beat_active:
                self._target_l_rgb = lerp_rgb_oklab(self._target_l_rgb, (255, 255, 255), 0.26)
            if snare_active:
                self._target_r_rgb = lerp_rgb_oklab(self._target_r_rgb, (255, 255, 255), 0.30)
            raw_l_dim = self._punch_dimming(max(left_e, bass_e * 0.85), punchiness, beat_boost, self._beat_hold)
            raw_r_dim = self._punch_dimming(max(right_e, snare_e * 0.85), punchiness, beat_boost, self._snare_hold)

        # Song-state & Auto-Genre 750ms cross-faded dimming & transition overrides
        if auto_genre and gprof["vocal_mode"] > 0.05:
            vm = gprof["vocal_mode"]
            blend = gprof["blend_rate"]
            if vm >= 0.99:
                raw_l_dim = max(36.0, min(60.0, 48.0 + max(-12.0, min(12.0, (self._speech_energy_ema - 0.35) * 24.0))))
                raw_r_dim = raw_l_dim
        elif auto_genre and self._genre_tag in ("lofi", "classical"):
            blend = gprof["blend_rate"]
        elif self._song_state == "breakdown":
            raw_l_dim = max(25.0, min(52.0, raw_l_dim * 0.65))
            raw_r_dim = max(25.0, min(52.0, raw_r_dim * 0.65))
            blend = 0.10
        elif self._song_state == "buildup":
            climb = 35.0 + 55.0 * min(1.0, high_e * 1.4)
            pulse = 12.0 if int(now * 8) % 2 == 0 else -12.0
            raw_l_dim = max(22.0, min(95.0, climb + pulse))
            raw_r_dim = max(22.0, min(95.0, climb - pulse))
            blend = 0.42
        elif drop_impact:
            raw_l_dim = 100.0
            raw_r_dim = 100.0
            blend = 0.92
        elif auto_genre and self._genre_tag == "rock" and snare_active:
            self._target_r_rgb = lerp_rgb_oklab(self._target_r_rgb, (255, 168, 48), 0.45)
            blend = max(gprof["blend_rate"], 0.68)
        elif auto_genre and self._genre_tag == "hiphop":
            # Deep 808 sub-bass swells (30-90 Hz) on L/R, sharp clap/snare flashes on beats 2 & 4, crisp hi-hat shimmer
            sub_swell = 22.0 + 78.0 * min(1.0, max(self._sub_sustain, sub808_e) * gprof["react_gain"])
            raw_l_dim = max(raw_l_dim, sub_swell)
            if snare_active or (self._bar_beat in (2, 4) and clap_e >= 0.35):
                self._target_r_rgb = lerp_rgb_oklab(self._target_r_rgb, (255, 248, 255), 0.48)
                raw_r_dim = max(raw_r_dim, 92.0)
            elif hihat_density >= 0.25:
                self._target_r_rgb = lerp_rgb_oklab(self._target_r_rgb, (190, 245, 255), 0.22 * hihat_density)
            blend = gprof["blend_rate"] if effective_hit else 0.28
        else:
            blend = (
                gprof["blend_rate"]
                if (effective_hit or snare_active)
                else max(0.18, min(0.35, gprof["blend_rate"] * 0.5))
            )

        self._cur_l_rgb = lerp_rgb_oklab(self._cur_l_rgb, self._target_l_rgb, blend)
        self._cur_r_rgb = lerp_rgb_oklab(self._cur_r_rgb, self._target_r_rgb, blend)

        # Fast attack on hits, tempo-aware + genre cross-faded decay speed
        decay_base = max(0.12, min(0.55, 0.22 / max(0.4, gprof["decay_speed"])))
        decay_dim = math.pow(decay_base, dt / max(0.28, beat_period_s))
        self._prev_l_dim = (
            raw_l_dim if raw_l_dim > self._prev_l_dim else self._prev_l_dim * decay_dim + raw_l_dim * (1.0 - decay_dim)
        )
        self._prev_r_dim = (
            raw_r_dim if raw_r_dim > self._prev_r_dim else self._prev_r_dim * decay_dim + raw_r_dim * (1.0 - decay_dim)
        )

        # Keep unified group locked together even during DROPs (never force pingpong when user chose unified)
        eff_fixture_mode = "pingpong" if (self._song_state == "drop" and fixture_mode != "unified") else fixture_mode
        frame = apply_fixture_mode(
            BulbFrame(
                self._cur_l_rgb,
                int(round(max(15.0, min(100.0, self._prev_l_dim)))),
                self._cur_r_rgb,
                int(round(max(15.0, min(100.0, self._prev_r_dim)))),
            ),
            eff_fixture_mode,
            now,
        )
        # Normalized stereo energies for video_audio fast-attack dimming envelope
        if rms_avg < 0.0005:
            va_left_e = 0.0
            va_right_e = 0.0
        elif drop_impact:
            va_left_e = 1.0
            va_right_e = 1.0
        else:
            va_left_e = min(1.0, max(left_e, bass_e * 1.15, self._beat_hold * 0.95))
            va_right_e = min(
                1.0, max(right_e, snare_e * 1.05, bass_e * 0.90, max(self._beat_hold, self._snare_hold) * 0.90)
            )
        return AudioSnapshot(
            frame=frame,
            left_bands=self._smooth_l_bands.copy(),
            right_bands=self._smooth_r_bands.copy(),
            beat_active=effective_hit,
            snare_active=snare_active,
            rms_left=rms_l,
            rms_right=rms_r,
            device_name=self._device_name,
            agc_gain=agc,
            bpm=self._bpm,
            bpm_confidence=self._bpm_confidence,
            beat_phase=round(self._beat_phase, 3),
            bar_beat=self._bar_beat,
            song_state=self._song_state,
            drop_impact=drop_impact,
            left_energy=round(va_left_e, 4),
            right_energy=round(va_right_e, 4),
            bass_energy=round(bass_e, 4),
            snare_energy=round(snare_e, 4),
            beat_hold=round(self._beat_hold, 4),
            kick_energy=round(kick_e if rms_avg >= 0.0005 else 0.0, 4),
            sub_sustain=round(self._sub_sustain if rms_avg >= 0.0005 else 0.0, 4),
            hihat_density=round(hihat_density if rms_avg >= 0.0005 else 0.0, 4),
            melody_energy=round(melody_e if rms_avg >= 0.0005 else 0.0, 4),
            harmonic_ratio=round(self._harmonic_ema if rms_avg >= 0.0005 else 0.0, 4),
            harmonic_sustain=round(self._harmonic_sustain if rms_avg >= 0.0005 else 0.0, 4),
            speech_confidence=round(self._speech_conf if rms_avg >= 0.0005 else 0.0, 4),
            stereo_width=round(self._stereo_width if rms_avg >= 0.0005 else 0.0, 4),
            genre_tag=self._genre_tag,
            media_title=media_snap.title,
            media_artist=media_snap.artist,
            media_album=media_snap.album,
            media_status=media_snap.status,
            classifier_source=self._classifier_source,
            yamnet_confidence=(
                round(self._panns_res.confidence, 3)
                if self._panns_res.source == "panns" and not eff_allow_dialogue
                else (round(self._yamnet_res.confidence, 3) if self._yamnet_res.source == "yamnet" else 0.0)
            ),
            silero_vad_prob=round(self._silero_vad_prob, 3),
            dialogue_protected=bool(self._dialogue_protected),
            axis_percussive=round(self._axis_percussive, 3),
            axis_harmonic=round(self._axis_harmonic, 3),
            axis_subbass=round(self._axis_subbass, 3),
            panns_confidence=(round(self._panns_res.confidence, 3) if self._panns_res.source == "panns" else 0.0),
        )
