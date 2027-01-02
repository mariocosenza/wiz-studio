# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""Two-layer local audio recognition: Windows GSMTC Media Session + YAMNet ONNX (521 AudioSet classes)."""

from __future__ import annotations

import base64
import csv
import json
import math
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

MODEL_DIR = Path(__file__).resolve().parent / "models"
YAMNET_MODEL_PATH = MODEL_DIR / "yamnet.onnx"
YAMNET_CSV_PATH = MODEL_DIR / "yamnet_class_map.csv"
YAMNET_MODEL_URL = "https://huggingface.co/audiomagic/yamnet-onnx/resolve/main/yamnet.onnx"
YAMNET_CSV_URL = (
    "https://raw.githubusercontent.com/tensorflow/models/master/research/audioset/yamnet/yamnet_class_map.csv"
)
YAMNET_SAMPLE_RATE = 16000
YAMNET_WINDOW_SAMPLES = 15600  # 0.975s @ 16 kHz

YAMNET_MIN_BYTES = 10 * 1024 * 1024  # 10 MB sanity threshold for a valid YAMNet ONNX model

# Silero VAD ONNX (~2.1 MB, official snakers4/silero-vad)
SILERO_VAD_PATH = MODEL_DIR / "silero_vad.onnx"
SILERO_VAD_URL = "https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx"
SILERO_VAD_MIN_BYTES = 1 * 1024 * 1024
SILERO_CHUNK_SAMPLES = 512  # 32ms @ 16 kHz

# PANNs MobileNetV2 ONNX (~19.75 MB, 527 AudioSet classes @ 32 kHz)
PANNS_MODEL_PATH = MODEL_DIR / "panns_music.onnx"
PANNS_CSV_PATH = MODEL_DIR / "audioset_527_labels.csv"
PANNS_MODEL_URL = "https://huggingface.co/minhducjp/webdonhac-models/resolve/main/panns_mnv2.onnx"
PANNS_CSV_URL = (
    "https://raw.githubusercontent.com/qiuqiangkong/audioset_tagging_cnn/master/metadata/class_labels_indices.csv"
)
PANNS_SAMPLE_RATE = 32000
PANNS_WINDOW_SAMPLES = 160000  # fixed [1, 160000] @ 32 kHz (5.0s window)
PANNS_MIN_FILL_SAMPLES = 32000  # run once >= 1.0s audio is buffered
PANNS_MIN_BYTES = 10 * 1024 * 1024

# Verified 527-class AudioSet indices from src/wiz_studio/models/audioset_527_labels.csv
# (Offset +5 vs YAMNet 521-class CSV; Piano is grouped under Pop/Indie/Vocals to prevent Classical bias.)
AUDIOSET_527_MUSIC_IDX = 137
AUDIOSET_527_GROUPS: dict[str, tuple[int, ...]] = {
    "hiphop": (217, 36, 218),  # Hip hop music, Rapping, Beatboxing
    "edm": (239, 245, 241, 240, 247, 242, 158, 243),  # Electronic, EDM, Techno, House, Trance, Dubstep, Synth, DnB
    "rock": (219, 220, 221, 222, 141, 142, 162, 164),  # Rock, Metal, Punk, Grunge, E-Guitar, Bass, Drum kit, Drum
    "classical": (237, 184, 238, 191, 193),  # Classical music, Orchestra, Opera, Violin/fiddle, Cello
    "pop": (216, 27, 254, 227, 232, 236, 143, 153),  # Pop, Singing, Vocal, Soul, Funk, Disco, Acoustic guitar, Piano
}

# Verified AudioSet class indices from src/wiz_studio/models/yamnet_class_map.csv
# (Note: Piano is grouped under Pop/Indie/Vocals so piano pop/ballads never bias Classical.)
AUDIOSET_GROUPS: dict[str, tuple[int, ...]] = {
    "hiphop": (212, 31, 213),  # Hip hop music, Rapping, Beatboxing
    "edm": (234, 240, 236, 235, 242, 237, 153, 238),  # Electronic, EDM, Techno, House, Trance, Dubstep, Synth, DnB
    "rock": (214, 215, 216, 217, 136, 137, 157, 159),  # Rock, Metal, Punk, Grunge, E-Guitar, Bass, Drum kit, Drum
    "classical": (232, 179, 233, 186, 188),  # Classical music, Orchestra, Opera, Violin/fiddle, Cello
    "pop": (211, 24, 249, 222, 227, 231, 138, 148),  # Pop, Singing, Vocal, Soul, Funk, Disco, Acoustic guitar, Piano
    "dialogue": (0, 2, 3),  # Speech, Conversation, Narration/monologue
}
AUDIOSET_MUSIC_IDX = 132
AUDIOSET_VOCAL_MUSIC_IDXS: tuple[int, ...] = (24, 31, 212, 249, 25)  # Singing, Rapping, Hip hop, Vocal music, Choir
AUDIOSET_DRUM_IDXS: tuple[int, ...] = (157, 160, 163, 240)  # Drum kit, Snare drum, Bass drum, EDM

_CLASSICAL_KEYWORDS = (
    "mozart",
    "beethoven",
    "bach",
    "chopin",
    "vivaldi",
    "brahms",
    "debussy",
    "tchaikovsky",
    "schubert",
    "haydn",
    "rachmaninoff",
    "mahler",
    "handel",
    "liszt",
    "hans zimmer",
    "ludovico einaudi",
    "einaudi",
    "max richter",
    "philip glass",
    "yiruma",
    "symphony",
    "sinfonia",
    "concerto",
    "sonata",
    "orchestra",
    "orchestral",
    "philharmonic",
    "nocturne",
    "notturno",
    "requiem",
    "prelude",
    "preludio",
    "piano",
    "pianoforte",
    "cello",
    "violoncello",
    "violin",
    "violino",
    "quartet",
    "adagio",
    "allegro",
    "andante",
    "op. ",
    "bwv ",
    "k. ",
)

_PODCAST_KEYWORDS = (
    "podcast",
    "episode",
    "episodio",
    "ep.",
    "interview",
    "intervista",
    "talk show",
    "monologue",
    "monologo",
    "audiobook",
    "audiolibro",
    "ted talk",
    "rassegna",
    "commentary",
    "recensione",
    "q&a",
    "news",
    "notizie",
    "conferenza",
    "lezione",
)

_GSMTC_PS_SCRIPT = """
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq "AsTask" -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq "IAsyncOperation`1" })[0]
function Await($WinRtTask, $ResultType) {
  $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
  $netTask = $asTask.Invoke($null, @($WinRtTask))
  $netTask.Wait(1800) | Out-Null
  $netTask.Result
}
[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime] | Out-Null
$mgr = Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
$s = $mgr.GetCurrentSession()
if ($null -ne $s) {
  $p = Await ($s.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
  $pb = $s.GetPlaybackInfo()
  @{ title = [string]$p.Title; artist = [string]$p.Artist; album = [string]$p.AlbumTitle; status = [string]$pb.PlaybackStatus } | ConvertTo-Json -Compress
} else { "{}" }
"""
_GSMTC_ENCODED = base64.b64encode(_GSMTC_PS_SCRIPT.encode("utf-16-le")).decode("ascii")


@dataclass
class MediaSessionSnapshot:
    title: str = ""
    artist: str = ""
    album: str = ""
    status: str = ""  # "Playing" | "Paused" | "Stopped" | ""
    hint_genre: str | None = None  # "classical" | "dialogue" | None
    updated_at: float = 0.0


def classify_from_metadata(
    title: str, artist: str = "", album: str = "", *, allow_dialogue: bool = False
) -> str | None:
    """Instant smart hint from Windows GSMTC track metadata."""
    blob = f"{title} {artist} {album}".lower().strip()
    if not blob:
        return None
    if any(kw in blob for kw in _CLASSICAL_KEYWORDS):
        return "classical"
    if allow_dialogue and any(kw in blob for kw in _PODCAST_KEYWORDS):
        return "dialogue"
    return None


def poll_windows_media_session() -> MediaSessionSnapshot:
    """Query Windows GlobalSystemMediaTransportControlsSessionManager (Spotify, YouTube, VLC, etc.)."""
    if sys.platform != "win32":
        return MediaSessionSnapshot()
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", _GSMTC_ENCODED],
            capture_output=True,
            text=True,
            timeout=4.0,
            creationflags=creationflags,
            check=False,
        )
        out = (proc.stdout or "").strip()
        if not out:
            return MediaSessionSnapshot()
        data = json.loads(out)
        if not isinstance(data, dict):
            return MediaSessionSnapshot()
        title = str(data.get("title") or "").strip()
        artist = str(data.get("artist") or "").strip()
        album = str(data.get("album") or "").strip()
        status = str(data.get("status") or "").strip()
        return MediaSessionSnapshot(
            title=title,
            artist=artist,
            album=album,
            status=status,
            hint_genre=classify_from_metadata(title, artist, album, allow_dialogue=True),
            updated_at=time.time(),
        )
    except Exception:
        return MediaSessionSnapshot()


class MediaSessionReader:
    """Non-blocking background reader polling Windows GSMTC every 1.5 seconds."""

    POLL_INTERVAL_S = 1.5

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._snapshot = MediaSessionSnapshot()
        self._running = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._running or sys.platform != "win32":
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None

    def get_snapshot(self) -> MediaSessionSnapshot:
        with self._lock:
            return self._snapshot

    def _loop(self) -> None:
        while self._running:
            snap = poll_windows_media_session()
            with self._lock:
                self._snapshot = snap
            for _ in range(15):
                if not self._running:
                    return
                time.sleep(0.1)


@dataclass
class YamnetResult:
    genre: str | None = None
    confidence: float = 0.0
    speech_prob: float = 0.0
    music_prob: float = 0.0
    vocal_music_prob: float = 0.0
    drum_prob: float = 0.0
    source: str = "fallback"  # "yamnet" | "fallback"
    probs: dict[str, float] | None = None


def resample_to_16k(mono: np.ndarray, src_rate: int) -> np.ndarray:
    """Anti-aliased polyphase resampling from stereo/mono WASAPI rate (e.g. 44.1/48 kHz) to 16 kHz float32."""
    return _resample_to_rate(mono, src_rate, YAMNET_SAMPLE_RATE)


def resample_to_32k(mono: np.ndarray, src_rate: int) -> np.ndarray:
    """Anti-aliased polyphase resampling to 32 kHz mono float32 for PANNs music tagging."""
    return _resample_to_rate(mono, src_rate, PANNS_SAMPLE_RATE)


def _resample_to_rate(mono: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
    if src_rate <= 0 or mono.size == 0:
        return np.zeros(0, dtype=np.float32)
    sig = np.asarray(mono, dtype=np.float32)
    src_i = int(round(src_rate))
    if src_i == dst_rate:
        return sig
    g = math.gcd(src_i, dst_rate)
    out = resample_poly(sig, dst_rate // g, src_i // g)
    return np.asarray(out, dtype=np.float32)


def _download_file(url: str, dest: Path, min_bytes: int, label: str, timeout: float = 90.0) -> bool:
    try:
        import httpx

        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        print(f"[WiZ Studio] Downloading {label}...", flush=True)
        r = httpx.get(url, follow_redirects=True, timeout=timeout)
        r.raise_for_status()
        if len(r.content) < min_bytes:
            print(f"[WiZ Studio] Downloaded {label} too small ({len(r.content)} bytes); aborting.", flush=True)
            return False
        tmp = dest.with_suffix(dest.suffix + ".tmp")
        tmp.write_bytes(r.content)
        tmp.replace(dest)
        return True
    except Exception as exc:
        print(f"[WiZ Studio] {label} download failed (using fallback): {exc}", flush=True)
        return False


class SileroVadDetector:
    """Ultra-fast Silero VAD ONNX detector (~2.1 MB, 512-sample / 32ms chunks @ 16 kHz, < 1 ms CPU)."""

    def __init__(self, *, auto_download: bool = True) -> None:
        self._lock = threading.Lock()
        self._session = None
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._sr = np.array(YAMNET_SAMPLE_RATE, dtype=np.int64)
        self._loading = False
        self._load_failed = False
        self._auto_download = auto_download
        self._last_prob = 0.0

    @property
    def is_ready(self) -> bool:
        return self._session is not None

    @property
    def last_prob(self) -> float:
        return self._last_prob

    def reset_state(self) -> None:
        with self._lock:
            self._state = np.zeros((2, 1, 128), dtype=np.float32)
            self._last_prob = 0.0

    def ensure_loaded_async(self) -> None:
        with self._lock:
            if self._session is not None or self._loading or self._load_failed:
                return
            self._loading = True
        threading.Thread(target=self._load_sync, daemon=True).start()

    def _load_sync(self) -> bool:
        try:
            if not (SILERO_VAD_PATH.exists() and SILERO_VAD_PATH.stat().st_size >= SILERO_VAD_MIN_BYTES):
                if not self._auto_download or not _download_file(
                    SILERO_VAD_URL, SILERO_VAD_PATH, SILERO_VAD_MIN_BYTES, "Silero VAD ONNX (~2.1 MB)", 60.0
                ):
                    with self._lock:
                        self._loading = False
                        self._load_failed = True
                    return False
            import onnxruntime as ort  # type: ignore[import-untyped]

            sess = ort.InferenceSession(str(SILERO_VAD_PATH), providers=["CPUExecutionProvider"])
            size_mb = SILERO_VAD_PATH.stat().st_size / (1024.0 * 1024.0)
            with self._lock:
                self._session = sess
                self._state = np.zeros((2, 1, 128), dtype=np.float32)
                self._loading = False
            print(f"[WiZ Studio] Silero VAD ONNX loaded and active ({size_mb:.2f} MB)", flush=True)
            return True
        except Exception as exc:
            print(f"[WiZ Studio] Silero VAD ONNX failed to load: {exc}", flush=True)
            with self._lock:
                self._loading = False
                self._load_failed = True
            return False

    def process_chunk(self, chunk_512: np.ndarray) -> float:
        """Run one 512-sample (32ms @ 16 kHz) chunk through Silero VAD; returns speech prob 0..1."""
        if self._session is None:
            self.ensure_loaded_async()
            return self._last_prob
        if chunk_512.size != SILERO_CHUNK_SAMPLES:
            return self._last_prob
        buf = np.asarray(chunk_512, dtype=np.float32)
        rms = float(np.sqrt(np.mean(buf * buf)))
        peak = float(np.max(np.abs(buf)))
        # Gently lift quiet 20-50% Windows speech without amplifying silence
        if rms >= 0.003 and 1e-4 < peak < 0.25:
            buf = np.clip(buf * min(8.0, 0.45 / peak), -1.0, 1.0)
        x = buf.reshape(1, SILERO_CHUNK_SAMPLES)
        try:
            with self._lock:
                sess = self._session
                st = self._state
                if sess is None:
                    return self._last_prob
                out, new_st = sess.run(None, {"input": x, "state": st, "sr": self._sr})
                prob = float(out[0, 0])
                self._state = new_st
                self._last_prob = self._last_prob * 0.55 + max(0.0, min(1.0, prob)) * 0.45
                return self._last_prob
        except Exception:
            return self._last_prob


@dataclass
class PannsResult:
    genre: str | None = None
    confidence: float = 0.0
    music_prob: float = 0.0
    source: str = "fallback"  # "panns" | "fallback"
    probs: dict[str, float] | None = None


class PannsMusicClassifier:
    """PANNs MobileNetV2 ONNX music tagger (~19.75 MB, 527 AudioSet classes @ 32 kHz, ~9 ms CPU)."""

    def __init__(self, *, auto_download: bool = True) -> None:
        self._lock = threading.Lock()
        self._session = None
        self._input_name = "wave"
        self._output_name = "probs"
        self._loading = False
        self._load_failed = False
        self._auto_download = auto_download
        self.last_result = PannsResult()

    @property
    def is_ready(self) -> bool:
        return self._session is not None

    def ensure_loaded_async(self) -> None:
        with self._lock:
            if self._session is not None or self._loading or self._load_failed:
                return
            self._loading = True
        threading.Thread(target=self._load_sync, daemon=True).start()

    def _load_sync(self) -> bool:
        try:
            if not (PANNS_CSV_PATH.exists() and PANNS_CSV_PATH.stat().st_size > 1000):
                _download_file(PANNS_CSV_URL, PANNS_CSV_PATH, 1000, "AudioSet 527 label map", 20.0)
            if not (PANNS_MODEL_PATH.exists() and PANNS_MODEL_PATH.stat().st_size >= PANNS_MIN_BYTES):
                if not self._auto_download or not _download_file(
                    PANNS_MODEL_URL, PANNS_MODEL_PATH, PANNS_MIN_BYTES, "PANNs MobileNetV2 ONNX (~19.8 MB)", 120.0
                ):
                    with self._lock:
                        self._loading = False
                        self._load_failed = True
                    return False
            import onnxruntime as ort  # type: ignore[import-untyped]

            sess = ort.InferenceSession(str(PANNS_MODEL_PATH), providers=["CPUExecutionProvider"])
            inp_name = sess.get_inputs()[0].name
            out_name = sess.get_outputs()[0].name
            size_mb = PANNS_MODEL_PATH.stat().st_size / (1024.0 * 1024.0)
            with self._lock:
                self._session = sess
                self._input_name = inp_name
                self._output_name = out_name
                self._loading = False
            print(
                f"[WiZ Studio] PANNs MobileNetV2 ONNX loaded and active "
                f"({size_mb:.2f} MB, input={inp_name}, output={out_name})",
                flush=True,
            )
            return True
        except Exception as exc:
            print(f"[WiZ Studio] PANNs ONNX failed to load: {exc}", flush=True)
            with self._lock:
                self._loading = False
                self._load_failed = True
            return False

    def classify_waveform(self, wav_32k: np.ndarray) -> PannsResult:
        """Classify mono 32 kHz float32 audio (tiles cleanly if 1s..4.9s; trims to 160,000 samples)."""
        if self._session is None:
            self.ensure_loaded_async()
            return PannsResult(source="fallback")
        if wav_32k.size < PANNS_MIN_FILL_SAMPLES:
            return self.last_result

        if wav_32k.size >= PANNS_WINDOW_SAMPLES:
            buf = np.asarray(wav_32k[-PANNS_WINDOW_SAMPLES:], dtype=np.float32)
        else:
            reps = int(math.ceil(PANNS_WINDOW_SAMPLES / float(wav_32k.size)))
            buf = np.tile(np.asarray(wav_32k, dtype=np.float32), reps)[:PANNS_WINDOW_SAMPLES]

        buf = buf - float(np.mean(buf))
        peak = float(np.max(np.abs(buf)))
        if peak < 1e-4:
            return PannsResult(source="panns")
        buf = np.clip((buf / max(peak, 1e-4)) * 0.75, -1.0, 1.0).astype(np.float32).reshape(1, PANNS_WINDOW_SAMPLES)

        try:
            with self._lock:
                sess = self._session
                inp_name = self._input_name
                out_name = self._output_name
            if sess is None:
                return PannsResult(source="fallback")
            out = sess.run([out_name], {inp_name: buf})[0]
            scores = np.mean(out, axis=0) if out.ndim == 2 else np.asarray(out, dtype=np.float32).reshape(-1)
        except Exception:
            return PannsResult(source="fallback")

        music_p = float(scores[AUDIOSET_527_MUSIC_IDX])
        genre_sums = {g: float(sum(scores[i] for i in idxs)) for g, idxs in AUDIOSET_527_GROUPS.items()}
        genre_probs = {g: round(min(0.99, s), 3) for g, s in genre_sums.items()}
        top_g = max(genre_sums, key=lambda k: genre_sums[k])
        top_sum = genre_sums[top_g]
        res = PannsResult(
            genre=top_g if top_sum >= 0.08 else None,
            confidence=round(min(0.99, top_sum), 3),
            music_prob=round(min(1.0, max(music_p, sum(genre_sums.values()))), 3),
            source="panns",
            probs=genre_probs,
        )
        self.last_result = res
        return res


def _is_valid_yamnet_file(path: Path) -> bool:
    return path.exists() and path.stat().st_size > YAMNET_MIN_BYTES


def _load_class_names(path: Path) -> list[str]:
    try:
        with path.open("r", encoding="utf-8") as fh:
            return [r["display_name"] for r in csv.DictReader(fh)]
    except Exception:
        return []


def _download_yamnet_assets() -> bool:
    """Best-effort auto-download of YAMNet ONNX (~15.4 MB) & AudioSet CSV if missing or invalid."""
    try:
        import httpx

        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        if not YAMNET_CSV_PATH.exists() or YAMNET_CSV_PATH.stat().st_size < 1000:
            print("[WiZ Studio] Downloading YAMNet AudioSet class map...", flush=True)
            r_csv = httpx.get(YAMNET_CSV_URL, follow_redirects=True, timeout=15.0)
            r_csv.raise_for_status()
            YAMNET_CSV_PATH.write_bytes(r_csv.content)
        if not _is_valid_yamnet_file(YAMNET_MODEL_PATH):
            print("[WiZ Studio] Downloading YAMNet ONNX model (~15.4 MB)...", flush=True)
            r_m = httpx.get(YAMNET_MODEL_URL, follow_redirects=True, timeout=90.0)
            r_m.raise_for_status()
            if len(r_m.content) <= YAMNET_MIN_BYTES:
                print("[WiZ Studio] Downloaded YAMNet model is unexpectedly small; aborting.", flush=True)
                return False
            tmp = YAMNET_MODEL_PATH.with_suffix(".onnx.tmp")
            tmp.write_bytes(r_m.content)
            tmp.replace(YAMNET_MODEL_PATH)
        return _is_valid_yamnet_file(YAMNET_MODEL_PATH)
    except Exception as exc:
        print(f"[WiZ Studio] YAMNet auto-download failed (falling back to DSP): {exc}", flush=True)
        return False


class YamnetClassifier:
    """CPU-light ONNX YAMNet classifier (521 AudioSet classes, ~2-5ms per 0.975s window)."""

    def __init__(self, *, auto_download: bool = True) -> None:
        self._lock = threading.Lock()
        self._session = None
        self._input_name = "waveform"
        self._output_name = "output_0"
        self._class_names = _load_class_names(YAMNET_CSV_PATH)
        self._loading = False
        self._load_failed = False
        self._auto_download = auto_download
        self.last_result = YamnetResult()

    @property
    def is_ready(self) -> bool:
        return self._session is not None

    def ensure_loaded_async(self) -> None:
        with self._lock:
            if self._session is not None or self._loading or self._load_failed:
                return
            self._loading = True
        threading.Thread(target=self._load_sync, daemon=True).start()

    def _load_sync(self) -> bool:
        try:
            if not _is_valid_yamnet_file(YAMNET_MODEL_PATH):
                if not self._auto_download or not _download_yamnet_assets():
                    with self._lock:
                        self._loading = False
                        self._load_failed = True
                    return False
            import onnxruntime as ort  # type: ignore[import-untyped]

            sess = ort.InferenceSession(str(YAMNET_MODEL_PATH), providers=["CPUExecutionProvider"])
            inp_name = sess.get_inputs()[0].name
            out_name = sess.get_outputs()[0].name
            size_mb = YAMNET_MODEL_PATH.stat().st_size / (1024.0 * 1024.0)
            with self._lock:
                self._session = sess
                self._input_name = inp_name
                self._output_name = out_name
                self._class_names = _load_class_names(YAMNET_CSV_PATH)
                self._loading = False
            print(
                f"[WiZ Studio] YAMNet ONNX loaded and active ({size_mb:.2f} MB, input={inp_name}, output={out_name})",
                flush=True,
            )
            return True
        except Exception as exc:
            print(f"[WiZ Studio] YAMNet ONNX failed to load: {exc}", flush=True)
            with self._lock:
                self._loading = False
                self._load_failed = True
            return False

    def classify_waveform(self, wav_16k: np.ndarray, *, allow_dialogue: bool = False) -> YamnetResult:
        """Run YAMNet inference on >= 15600 samples of 16 kHz mono float32 audio."""
        if self._session is None:
            self.ensure_loaded_async()
            return YamnetResult(source="fallback")
        if wav_16k.size < YAMNET_WINDOW_SAMPLES:
            return self.last_result

        # Extract exact 0.975s (15,600 samples) window and peak-normalize cleanly to ±0.75
        buf = np.asarray(wav_16k[-YAMNET_WINDOW_SAMPLES:], dtype=np.float32)
        buf = buf - float(np.mean(buf))  # remove any tiny DC offset
        peak = float(np.max(np.abs(buf)))
        if peak < 1e-4:
            return YamnetResult(source="yamnet")
        buf = np.clip((buf / max(peak, 1e-4)) * 0.75, -1.0, 1.0).astype(np.float32)

        try:
            with self._lock:
                sess = self._session
                inp_name = self._input_name
                out_name = self._output_name
            if sess is None:
                return YamnetResult(source="fallback")
            out = sess.run([out_name], {inp_name: buf})[0]
            # Average per-frame sigmoid probabilities (already in [0, 1])
            scores = np.mean(out, axis=0) if out.ndim == 2 else np.asarray(out, dtype=np.float32).reshape(-1)
        except Exception:
            return YamnetResult(source="fallback")

        raw_music_p = float(scores[AUDIOSET_MUSIC_IDX])
        p_speech = float(sum(scores[i] for i in AUDIOSET_GROUPS["dialogue"]))
        speech_p = min(1.0, p_speech)
        p_vocal_music = float(sum(scores[i] for i in AUDIOSET_VOCAL_MUSIC_IDXS))
        p_drums = float(sum(scores[i] for i in AUDIOSET_DRUM_IDXS))
        genre_sums = {g: float(sum(scores[i] for i in idxs)) for g, idxs in AUDIOSET_GROUPS.items() if g != "dialogue"}
        genre_probs = {g: min(0.99, s) for g, s in genre_sums.items()}
        combined_music_p = min(1.0, max(raw_music_p, sum(genre_sums.values())))

        # Movie-underscore-aware neural Dialogue detection (video_audio mode ONLY):
        # Allows soft background score, while singing, rap, choir & percussive drums stay music!
        if allow_dialogue and p_speech >= 0.32 and p_speech > (p_vocal_music * 1.4) and p_drums < 0.25:
            res = YamnetResult(
                genre="dialogue",
                confidence=round(min(0.99, speech_p), 3),
                speech_prob=round(speech_p, 3),
                music_prob=round(combined_music_p, 3),
                vocal_music_prob=round(min(1.0, p_vocal_music), 3),
                drum_prob=round(min(1.0, p_drums), 3),
                source="yamnet",
                probs={**genre_probs, "dialogue": speech_p},
            )
            self.last_result = res
            return res

        top_g = max(genre_sums, key=lambda k: genre_sums[k])
        top_sum = genre_sums[top_g]
        res = YamnetResult(
            genre=top_g if top_sum >= 0.14 else None,
            confidence=round(min(0.99, top_sum), 3),
            speech_prob=round(speech_p, 3),
            music_prob=round(combined_music_p, 3),
            vocal_music_prob=round(min(1.0, p_vocal_music), 3),
            drum_prob=round(min(1.0, p_drums), 3),
            source="yamnet",
            probs={**genre_probs, "dialogue": speech_p},
        )
        self.last_result = res
        return res
