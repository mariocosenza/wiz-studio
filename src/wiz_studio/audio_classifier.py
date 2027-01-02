# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""Two-layer local audio recognition: Windows GSMTC Media Session + YAMNet ONNX (521 AudioSet classes)."""

from __future__ import annotations

import base64
import json
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MODEL_DIR = Path(__file__).resolve().parent / "models"
YAMNET_MODEL_PATH = MODEL_DIR / "yamnet.onnx"
YAMNET_CSV_PATH = MODEL_DIR / "yamnet_class_map.csv"
YAMNET_MODEL_URL = "https://huggingface.co/audiomagic/yamnet-onnx/resolve/main/yamnet.onnx"
YAMNET_CSV_URL = (
    "https://raw.githubusercontent.com/tensorflow/models/master/research/audioset/yamnet/yamnet_class_map.csv"
)
YAMNET_SAMPLE_RATE = 16000
YAMNET_WINDOW_SAMPLES = 15600  # 0.975s @ 16 kHz

# Verified AudioSet class indices from yamnet_class_map.csv
AUDIOSET_GROUPS: dict[str, tuple[int, ...]] = {
    "classical": (232, 179, 148, 186, 188, 184),  # Classical, Orchestra, Piano, Violin, Cello, Bowed string
    "hiphop": (212, 31, 213),  # Hip hop music, Rapping, Beatboxing
    "edm": (234, 240, 236, 235, 237, 242),  # Electronic, EDM, Techno, House, Dubstep, Trance
    "rock": (214, 215, 136, 157),  # Rock, Heavy metal, Electric guitar, Drum kit
    "pop": (211, 24, 249),  # Pop music, Singing, Vocal music
    "dialogue": (0, 2, 3),  # Speech, Conversation, Narration/monologue
}
AUDIOSET_MUSIC_IDX = 132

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
    source: str = "fallback"  # "yamnet" | "fallback"
    probs: dict[str, float] | None = None


def resample_to_16k(mono: np.ndarray, src_rate: int) -> np.ndarray:
    """Lightweight vectorized linear resampling to 16 kHz mono float32."""
    if src_rate <= 0 or mono.size == 0:
        return np.zeros(0, dtype=np.float32)
    if src_rate == YAMNET_SAMPLE_RATE:
        return mono.astype(np.float32, copy=False)
    dst_len = max(1, int(round(mono.size * (float(YAMNET_SAMPLE_RATE) / float(src_rate)))))
    x_old = np.linspace(0.0, 1.0, mono.size, dtype=np.float64)
    x_new = np.linspace(0.0, 1.0, dst_len, dtype=np.float64)
    return np.interp(x_new, x_old, mono).astype(np.float32)


def _download_yamnet_assets() -> bool:
    """Best-effort auto-download of YAMNet ONNX (~16 MB) & AudioSet CSV if missing."""
    try:
        import httpx

        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        if not YAMNET_CSV_PATH.exists():
            r_csv = httpx.get(YAMNET_CSV_URL, follow_redirects=True, timeout=15.0)
            r_csv.raise_for_status()
            YAMNET_CSV_PATH.write_bytes(r_csv.content)
        if not YAMNET_MODEL_PATH.exists():
            r_m = httpx.get(YAMNET_MODEL_URL, follow_redirects=True, timeout=60.0)
            r_m.raise_for_status()
            tmp = YAMNET_MODEL_PATH.with_suffix(".onnx.tmp")
            tmp.write_bytes(r_m.content)
            tmp.replace(YAMNET_MODEL_PATH)
        return YAMNET_MODEL_PATH.exists()
    except Exception:
        return False


class YamnetClassifier:
    """CPU-light ONNX YAMNet classifier (521 AudioSet classes, ~2-5ms per 0.96s hop)."""

    def __init__(self, *, auto_download: bool = True) -> None:
        self._lock = threading.Lock()
        self._session = None
        self._input_name = "waveform"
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
            if not YAMNET_MODEL_PATH.exists():
                if not self._auto_download or not _download_yamnet_assets():
                    with self._lock:
                        self._loading = False
                        self._load_failed = True
                    return False
            import onnxruntime as ort  # type: ignore[import-untyped]

            sess = ort.InferenceSession(str(YAMNET_MODEL_PATH), providers=["CPUExecutionProvider"])
            inp_name = sess.get_inputs()[0].name
            with self._lock:
                self._session = sess
                self._input_name = inp_name
                self._loading = False
            return True
        except Exception:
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

        buf = wav_16k[-YAMNET_WINDOW_SAMPLES:].astype(np.float32, copy=False)
        # Normalize waveform gently so quiet WASAPI streams classify accurately
        peak = float(np.max(np.abs(buf)))
        if peak < 1e-4:
            return YamnetResult(source="yamnet")
        if peak < 0.35:
            buf = np.clip(buf * min(8.0, 0.5 / peak), -1.0, 1.0)

        try:
            with self._lock:
                sess = self._session
                inp_name = self._input_name
            if sess is None:
                return YamnetResult(source="fallback")
            out = sess.run(["output_0"], {inp_name: buf})[0]
            scores = np.mean(out, axis=0)  # (521,)
        except Exception:
            return YamnetResult(source="fallback")

        music_p = float(scores[AUDIOSET_MUSIC_IDX])
        speech_p = float(max(scores[i] for i in AUDIOSET_GROUPS["dialogue"]))
        genre_probs = {g: float(max(scores[i] for i in idxs)) for g, idxs in AUDIOSET_GROUPS.items() if g != "dialogue"}

        # Dialogue allowed ONLY in video_audio mode AND when music probability < 0.35
        if allow_dialogue and speech_p >= 0.32 and music_p < 0.35:
            res = YamnetResult(
                genre="dialogue",
                confidence=round(speech_p, 3),
                speech_prob=round(speech_p, 3),
                music_prob=round(music_p, 3),
                source="yamnet",
                probs={**genre_probs, "dialogue": speech_p},
            )
            self.last_result = res
            return res

        top_g = max(genre_probs, key=lambda k: genre_probs[k])
        top_p = genre_probs[top_g]
        res = YamnetResult(
            genre=top_g if top_p >= 0.14 else None,
            confidence=round(top_p, 3),
            speech_prob=round(speech_p, 3),
            music_prob=round(music_p, 3),
            source="yamnet",
            probs={**genre_probs, "dialogue": speech_p},
        )
        self.last_result = res
        return res
