# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""3-Node PC + Wi-Fi Spatial Presence & Motion Engine (replaces native WiZ SpaceSense).

Combines three complementary signals inside a single local-only engine:
1. PC Activity & Media Lock (Windows idle input, active audio playback, fullscreen apps).
2. Smartphone Wi-Fi Arrival / Departure Radar (fast ARP + ICMP probe, zero external calls).
3. 3-Node Wi-Fi RSSI Spatial Motion Sensing (PC Wi-Fi + Bulb Left + Bulb Right variance
   and EMA-delta spikes at 2.5 Hz / 400ms), with automatic 2-Node Differential RSSI fallback
   when the PC is on wired Ethernet.
"""

from __future__ import annotations

import ipaddress
import math
import re
import subprocess
import sys
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _CREATE_NO_WINDOW = 0x08000000
else:
    _CREATE_NO_WINDOW = 0


_IGNORED_WINDOW_CLASSES = frozenset({"progman", "workerw", "shell_traywnd", "shell_secondarytraywnd"})


@dataclass
class DiscoveredNetDevice:
    ip: str
    mac: str
    label: str = ""

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class PresenceSnapshot:
    enabled: bool = False
    state: str = "disabled"  # disabled | home_active | media_locked | home_idle | away | motion_night
    node_mode: str = "3node_wifi"  # 3node_wifi | 2node_ethernet
    pc_idle_s: float = 0.0
    pc_active: bool = True
    media_locked: bool = False
    fullscreen_active: bool = False
    audio_active: bool = False
    phone_ip: str = ""
    phone_mac: str = ""
    phone_online: bool | None = None
    phone_key_state: str = "unconfigured"  # unconfigured | in_room | in_house | away
    phone_rtt_ms: float | None = None
    phone_miss_count: int = 0
    phone_baseline_rtt_ms: float = 0.0
    phone_last_seen_s: float | None = None
    pc_wifi_signal_pct: int | None = None
    pc_wifi_rssi: int | None = None
    left_bulb_rssi: int | None = None
    right_bulb_rssi: int | None = None
    motion_left: bool = False
    motion_right: bool = False
    motion_score_left: float = 0.0
    motion_score_right: float = 0.0
    motion_energy_db: float = 0.0
    motion_threshold_db: float = 2.0
    motion_last_side: str = ""  # "" | "left" | "right" | "both"
    motion_last_age_s: float | None = None
    scan_busy: bool = False
    last_event: str = ""
    rssi_history: list[dict[str, float | bool | None]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def signal_pct_to_dbm(pct: int | float) -> int:
    """Approximate RSSI (dBm) from Windows wlanapi percentage (0..100%)."""
    clamped = max(0.0, min(100.0, float(pct)))
    return max(-100, min(-20, int(round((clamped / 2.0) - 100.0))))


def parse_netsh_wlan_signal(output: str) -> tuple[int | None, int | None]:
    """Parse Signal / Segnale percentage (and direct Rssi if present) from `netsh wlan show interfaces`."""
    pct: int | None = None
    dbm: int | None = None
    m_sig = re.search(r"(?:Signal|Segnale|Señal|Signalstärke)\s*:\s*(\d{1,3})\s*%", output, re.IGNORECASE)
    if m_sig:
        pct = max(0, min(100, int(m_sig.group(1))))
        dbm = signal_pct_to_dbm(pct)
    m_rssi = re.search(r"\bRssi\s*:\s*(-\d{1,3})", output, re.IGNORECASE)
    if m_rssi:
        dbm = max(-100, min(-20, int(m_rssi.group(1))))
        if pct is None:
            pct = max(0, min(100, int(round((dbm + 100.0) * 2.0))))
    return pct, dbm


def _normalize_mac(raw: str) -> str:
    clean = raw.strip().replace("-", ":").upper()
    parts = clean.split(":")
    if len(parts) != 6 or any(len(p) not in (1, 2) for p in parts):
        return ""
    try:
        return ":".join(f"{int(p, 16):02X}" for p in parts)
    except ValueError:
        return ""


def parse_arp_table(output: str) -> list[DiscoveredNetDevice]:
    """Extract unicast LAN IPv4 + MAC entries from Windows or POSIX `arp -a` output."""
    seen: dict[str, DiscoveredNetDevice] = {}
    pat = re.compile(r"(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9a-fA-F]{2}(?:[-:][0-9a-fA-F]{2}){5})")
    for line in output.splitlines():
        m = pat.search(line)
        if not m:
            continue
        ip_str, raw_mac = m.group(1), m.group(2)
        mac = _normalize_mac(raw_mac)
        if not mac or mac in ("FF:FF:FF:FF:FF:FF", "00:00:00:00:00:00"):
            continue
        if mac.startswith(("01:00:5E:", "33:33:")):
            continue
        try:
            ip = ipaddress.IPv4Address(ip_str)
        except ipaddress.AddressValueError:
            continue
        if ip.is_multicast or ip.is_loopback or ip.is_unspecified or ip_str.endswith(".255"):
            continue
        seen[ip_str] = DiscoveredNetDevice(ip=ip_str, mac=mac, label=f"{ip_str} ({mac})")
    return sorted(seen.values(), key=lambda d: tuple(int(o) for o in d.ip.split(".")))


def _run_quiet(args: list[str], timeout_s: float = 2.0) -> str:
    kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "ignore",
        "timeout": timeout_s,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = _CREATE_NO_WINDOW
    try:
        proc = subprocess.run(args, check=False, **kwargs)
        return proc.stdout or ""
    except Exception:
        return ""


def probe_pc_wifi_rssi() -> tuple[int | None, int | None]:
    """Read PC Wi-Fi signal strength via `netsh wlan show interfaces` (gracefully None on Ethernet)."""
    if sys.platform == "win32":
        out = _run_quiet(["netsh", "wlan", "show", "interfaces"], timeout_s=1.5)
        return parse_netsh_wlan_signal(out)
    try:
        with open("/proc/net/wireless", encoding="utf-8", errors="ignore") as fh:
            lines = fh.read().splitlines()
        for line in lines[2:]:
            parts = line.split()
            if len(parts) >= 4:
                dbm = int(round(float(parts[3].rstrip("."))))
                pct = max(0, min(100, int(round((dbm + 100) * 2))))
                return pct, max(-100, min(-20, dbm))
    except Exception:
        pass
    return None, None


def scan_wifi_devices() -> list[DiscoveredNetDevice]:
    """Return discovered local LAN devices from the OS ARP table."""
    out = _run_quiet(["arp", "-a"], timeout_s=2.0)
    return parse_arp_table(out)


def send_mdns_wake_nudge(ip: str) -> None:
    """Send lightweight UDP mDNS/Bonjour & lockdownd wake nudges to briefly wake sleeping phones."""
    import socket

    # Minimal DNS PTR query payload for _services._dns-sd._udp.local
    query = (
        b"\x00\x00\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00\x09_services\x07_dns-sd\x04_udp\x05local\x00\x00\x0c\x00\x01"
    )
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.05)
        try:
            sock.sendto(query, ("224.0.0.251", 5353))
        except Exception:
            pass
        if ip.strip():
            for port in (5353, 62078):
                try:
                    sock.sendto(query, (ip.strip(), port))
                except Exception:
                    pass
        sock.close()
    except Exception:
        pass


def parse_ping_rtt_ms(output: str) -> float | None:
    """Extract ping RTT in ms from English/Italian ping output."""
    m = re.search(r"(?:time|durata|tempo)\s*[=<]\s*(\d+(?:[.,]\d+)?)\s*ms", output, re.IGNORECASE)
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", "."))
    except ValueError:
        return None


def ping_host_rtt(ip: str) -> tuple[bool, float | None]:
    """Fast single-packet ICMP check returning (reachable, rtt_ms)."""
    ip = ip.strip()
    if not ip:
        return False, None
    try:
        ipaddress.IPv4Address(ip)
    except ipaddress.AddressValueError:
        return False, None
    cmd = ["ping", "-n", "1", "-w", "380", ip] if sys.platform == "win32" else ["ping", "-c", "1", "-W", "1", ip]
    kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "ignore",
        "timeout": 1.2,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = _CREATE_NO_WINDOW
    try:
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, check=False, **kwargs)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        if proc.returncode == 0:
            parsed = parse_ping_rtt_ms(proc.stdout or "")
            return True, parsed if parsed is not None else min(elapsed_ms, 250.0)
        return False, None
    except Exception:
        return False, None


def ping_host(ip: str) -> bool:
    """Fast non-intrusive single-packet ICMP check for smartphone presence."""
    ok, _rtt = ping_host_rtt(ip)
    return ok


def tcp_syn_nudge(ip: str, ports: tuple[int, ...] = (62078, 5353, 80)) -> tuple[bool, float | None]:
    """Lightweight TCP connect attempt (RST or open confirms host is awake & measures RTT)."""
    import socket

    target = ip.strip()
    if not target:
        return False, None
    for port in ports:
        t0 = time.perf_counter()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(0.22)
        try:
            err = sock.connect_ex((target, port))
            rtt = round((time.perf_counter() - t0) * 1000.0, 1)
            # 0 = open, 10061 (Win WSAECONNREFUSED) / 111 (POSIX ECONNREFUSED) = active host RST
            if err in (0, 10061, 111, 61):
                return True, rtt
        except Exception:
            pass
        finally:
            try:
                sock.close()
            except Exception:
                pass
    return False, None


def probe_phone_multi_protocol(ip: str, mac: str) -> tuple[bool, float | None]:
    """Anti-sleep wake probe: UDP mDNS/lockdownd nudge -> ARP -> TCP SYN -> ICMP RTT."""
    ip_clean = ip.strip()
    mac_clean = _normalize_mac(mac) if mac.strip() else ""
    if not ip_clean and not mac_clean:
        return False, None

    send_mdns_wake_nudge(ip_clean)
    target_ip = ip_clean

    # Check ARP table (also resolves dynamic IP if only MAC was configured)
    arp_hit = False
    if mac_clean or not target_ip:
        for dev in scan_wifi_devices():
            if (mac_clean and dev.mac == mac_clean) or (target_ip and dev.ip == target_ip):
                arp_hit = True
                if not target_ip:
                    target_ip = dev.ip
                break

    if target_ip:
        icmp_ok, icmp_rtt = ping_host_rtt(target_ip)
        if icmp_ok:
            return True, icmp_rtt
        tcp_ok, tcp_rtt = tcp_syn_nudge(target_ip)
        if tcp_ok:
            return True, tcp_rtt
        if not arp_hit:
            for dev in scan_wifi_devices():
                if dev.ip == target_ip or (mac_clean and dev.mac == mac_clean):
                    return True, None
    return arp_hit, None


def get_windows_idle_seconds() -> float:
    """Seconds since last keyboard/mouse input via Win32 `GetLastInputInfo`."""
    if sys.platform != "win32":
        return 0.0

    class _LastInputInfo(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    info = _LastInputInfo()
    info.cbSize = ctypes.sizeof(_LastInputInfo)
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    now_ms = int(kernel32.GetTickCount()) & 0xFFFFFFFF
    delta_ms = (now_ms - (int(info.dwTime) & 0xFFFFFFFF)) & 0xFFFFFFFF
    return float(delta_ms) / 1000.0


def is_windows_fullscreen() -> bool:
    """Return True if the active foreground window covers its entire monitor (movie/game)."""
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        cls_buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, cls_buf, 128)
        if cls_buf.value.strip().lower() in _IGNORED_WINDOW_CLASSES:
            return False

        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return False

        class _MonitorInfo(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD),
            ]

        hmon = user32.MonitorFromWindow(hwnd, 2)
        mi = _MonitorInfo()
        mi.cbSize = ctypes.sizeof(_MonitorInfo)
        if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return False
        mr = mi.rcMonitor
        tol = 4
        return (
            rect.left <= mr.left + tol
            and rect.top <= mr.top + tol
            and rect.right >= mr.right - tol
            and rect.bottom >= mr.bottom - tol
        )
    except Exception:
        return False


def sensitivity_to_threshold_db(sensitivity: float) -> float:
    """Map Wi-Fi sensitivity (0.0..1.0) to RSSI spike threshold in dBm.

    Exact curve anchors:
      - 1.0 (100%) -> 1.2 dBm
      - 0.6 (60%)  -> 2.2 dBm
      - 0.2 (20%)  -> 4.5 dBm
      - 0.0 (0%)   -> 5.8 dBm
    """
    s = max(0.0, min(1.0, float(sensitivity)))
    if s >= 0.6:
        return 2.2 - ((s - 0.6) / 0.4) * (2.2 - 1.2)
    if s >= 0.2:
        return 4.5 - ((s - 0.2) / 0.4) * (4.5 - 2.2)
    return 5.8 - (s / 0.2) * (5.8 - 4.5)


class SpatialMotionDetector:
    """High-sensitivity 12s (30-sample @ 2.5 Hz) sliding-window RSSI variance + EMA delta detector."""

    def __init__(self, window_size: int = 30, history_size: int = 75, hold_s: float = 3.8) -> None:
        self._pc: deque[float] = deque(maxlen=window_size)
        self._left: deque[float] = deque(maxlen=window_size)
        self._right: deque[float] = deque(maxlen=window_size)
        self._ema: dict[str, float | None] = {"pc": None, "left": None, "right": None}
        self._history: deque[dict[str, float | bool | None]] = deque(maxlen=history_size)
        self._hold_s = hold_s
        self._last_left_t = 0.0
        self._last_right_t = 0.0
        self._last_side = ""
        self._last_energy = 0.0

    @property
    def history(self) -> list[dict[str, float | bool | None]]:
        return list(self._history)

    @staticmethod
    def _stddev(vals: deque[float]) -> float:
        if len(vals) < 3:
            return 0.0
        mean = sum(vals) / len(vals)
        var = sum((v - mean) ** 2 for v in vals) / len(vals)
        return math.sqrt(var)

    def _node_energy(self, key: str, hist: deque[float], val: int | None) -> float:
        if val is None:
            return 0.0
        fv = float(val)
        ema = self._ema[key]
        if ema is None or len(hist) < 3:
            self._ema[key] = fv if ema is None else (ema * 0.72 + fv * 0.28)
            hist.append(fv)
            return 0.0
        delta = abs(fv - ema)
        # Blend instantaneous delta vs EMA baseline with short-term vs baseline σ growth
        base_std = self._stddev(hist)
        recent = list(hist)[-5:] + [fv]
        r_mean = sum(recent) / len(recent)
        short_std = math.sqrt(sum((v - r_mean) ** 2 for v in recent) / len(recent))
        std_boost = max(0.0, short_std - base_std * 0.75)
        energy = delta * 0.85 + std_boost * 0.65

        # Slow EMA adaptation so motion ripples stay visible against baseline
        self._ema[key] = ema * 0.88 + fv * 0.12
        hist.append(fv)
        return energy

    def push(
        self,
        *,
        left_rssi: int | None,
        right_rssi: int | None,
        pc_rssi: int | None,
        sensitivity: float = 0.65,
        now: float | None = None,
    ) -> tuple[bool, bool, float, float, float, float, str, float | None, str]:
        """Update baselines & 30s graph history; return motion flags, energies, threshold, side, age, node_mode."""
        t = time.monotonic() if now is None else now
        thresh = sensitivity_to_threshold_db(sensitivity)
        node_mode = "3node_wifi" if pc_rssi is not None else "2node_ethernet"

        pc_e = self._node_energy("pc", self._pc, pc_rssi)
        l_e = self._node_energy("left", self._left, left_rssi)
        r_e = self._node_energy("right", self._right, right_rssi)

        # Automatic 2-Node Differential RSSI mode when PC is wired Ethernet (no pc_rssi)
        if pc_rssi is not None:
            l_eff = l_e + 0.45 * pc_e
            r_eff = r_e + 0.45 * pc_e
        else:
            diff_boost = 0.0
            if (
                left_rssi is not None
                and right_rssi is not None
                and self._ema["left"] is not None
                and self._ema["right"] is not None
            ):
                diff_now = left_rssi - right_rssi
                diff_base = self._ema["left"] - self._ema["right"]
                diff_boost = abs(diff_now - diff_base) * 0.35
            l_eff = l_e + diff_boost
            r_eff = r_e + diff_boost

        peak_energy = max(l_eff, r_eff, pc_e if (left_rssi is None and right_rssi is None) else 0.0)
        self._last_energy = round(peak_energy, 2)

        trig_l = (left_rssi is not None and l_eff >= thresh) or (
            left_rssi is None and right_rssi is None and pc_rssi is not None and pc_e >= thresh
        )
        trig_r = (right_rssi is not None and r_eff >= thresh) or (
            left_rssi is None and right_rssi is None and pc_rssi is not None and pc_e >= thresh
        )

        # Pick dominant side when variance clearly favors Left or Right
        if trig_l and trig_r:
            if l_eff > r_eff * 1.25:
                trig_r = False
            elif r_eff > l_eff * 1.25:
                trig_l = False

        if trig_l:
            self._last_left_t = t
        if trig_r:
            self._last_right_t = t

        if trig_l and trig_r:
            self._last_side = "both"
        elif trig_l:
            self._last_side = "left"
        elif trig_r:
            self._last_side = "right"

        score_l = round(min(1.0, l_eff / max(0.8, thresh * 1.35)), 3)
        score_r = round(min(1.0, r_eff / max(0.8, thresh * 1.35)), 3)
        active_l = (t - self._last_left_t) <= self._hold_s if self._last_left_t > 0 else False
        active_r = (t - self._last_right_t) <= self._hold_s if self._last_right_t > 0 else False
        latest_t = max(self._last_left_t, self._last_right_t)
        age = round(t - latest_t, 1) if latest_t > 0 else None

        self._history.append(
            {
                "t": round(t, 2),
                "pc": float(pc_rssi) if pc_rssi is not None else None,
                "left": float(left_rssi) if left_rssi is not None else None,
                "right": float(right_rssi) if right_rssi is not None else None,
                "energy": round(peak_energy, 2),
                "threshold": round(thresh, 2),
                "spike": bool(trig_l or trig_r),
            }
        )
        return (
            active_l,
            active_r,
            score_l,
            score_r,
            round(peak_energy, 2),
            round(thresh, 2),
            self._last_side,
            age,
            node_mode,
        )


def room_radius_to_max_drift_ms(radius: int) -> float:
    """Map room radius slider (0=Stanza Stretta .. 100=Tutta la Casa) to max allowed RTT drift (ms)."""
    r = max(0, min(100, int(radius)))
    if r <= 55:
        return 6.0 + (r / 55.0) * 18.0
    return 24.0 + ((r - 55.0) / 45.0) * 56.0


class PresenceSenseEngine:
    """Evaluates 3-layer hybrid presence state, anti-flap phone radar & Room-Key proximity."""

    PHONE_MISS_THRESHOLD = 3  # 3 consecutive missed 5s wake cycles (~15-20s hysteresis)

    def __init__(self) -> None:
        self.motion = SpatialMotionDetector()
        self._phone_online: bool | None = None
        self._phone_last_seen_t: float | None = None
        self._phone_miss_count: int = 0
        self._phone_rtt_ms: float | None = None
        self._phone_key_state: str = "unconfigured"
        self._was_phone_in_room: bool | None = None
        self._away_triggered = False
        self._last_night_motion_t = 0.0
        self._last_event = ""
        self._scan_busy = False
        self._discovered_devices: list[DiscoveredNetDevice] = []
        self._sim_pulse_side = ""
        self._sim_pulse_until = 0.0
        self._sim_key_override: str | None = None
        self.snapshot = PresenceSnapshot()

    @property
    def discovered_devices(self) -> list[dict[str, str]]:
        return [d.to_dict() for d in self._discovered_devices]

    def set_scan_results(self, devices: list[DiscoveredNetDevice]) -> None:
        self._discovered_devices = devices
        self._scan_busy = False

    def set_scan_busy(self, busy: bool) -> None:
        self._scan_busy = bool(busy)

    def trigger_simulated_motion(self, side: str = "left", duration_s: float = 2.6) -> None:
        """Inject a realistic RSSI ripple waveform for testing Left/Right/Both detection."""
        self._sim_pulse_side = side if side in ("left", "right", "both") else "left"
        self._sim_pulse_until = time.monotonic() + max(0.8, duration_s)

    def cycle_simulated_key_state(self, explicit: str | None = None) -> str:
        """Cycle or force simulated Smartphone Key state ('in_room' | 'in_house' | 'away')."""
        if explicit in ("in_room", "in_house", "away"):
            self._sim_key_override = explicit
        else:
            order = ("in_room", "in_house", "away")
            cur = self._sim_key_override or self._phone_key_state
            idx = order.index(cur) if cur in order else -1
            self._sim_key_override = order[(idx + 1) % len(order)]
        self._phone_key_state = self._sim_key_override
        self._phone_online = self._sim_key_override != "away"
        self._phone_miss_count = 0 if self._phone_online else self.PHONE_MISS_THRESHOLD
        self._phone_rtt_ms = (
            12.0 if self._sim_key_override == "in_room" else (48.0 if self._sim_key_override == "in_house" else None)
        )
        return self._sim_key_override

    def consume_sim_offsets(self, now: float | None = None) -> tuple[int, int, int]:
        t = time.monotonic() if now is None else now
        if t > self._sim_pulse_until or not self._sim_pulse_side:
            return 0, 0, 0
        wave = int(round(-6.0 * abs(math.sin((self._sim_pulse_until - t) * 3.8)) - 1.0))
        if self._sim_pulse_side == "left":
            return wave, 0, wave // 3
        if self._sim_pulse_side == "right":
            return 0, wave, wave // 3
        return wave, wave - 1, wave // 2

    def update_phone_probe(
        self,
        *,
        ip: str,
        mac: str,
        reachable: bool,
        rtt_ms: float | None = None,
        now: float | None = None,
    ) -> None:
        t = time.monotonic() if now is None else now
        if self._sim_key_override is not None:
            return
        if not ip.strip() and not mac.strip():
            self._phone_online = None
            self._phone_last_seen_t = None
            self._phone_miss_count = 0
            self._phone_rtt_ms = None
            self._phone_key_state = "unconfigured"
            return
        if reachable:
            self._phone_online = True
            self._phone_last_seen_t = t
            self._phone_miss_count = 0
            if rtt_ms is not None:
                self._phone_rtt_ms = round(float(rtt_ms), 1)
        else:
            self._phone_miss_count += 1
            # Anti-flap hysteresis: require 3 consecutive missed 5s wake cycles before Away!
            if self._phone_miss_count >= self.PHONE_MISS_THRESHOLD:
                self._phone_online = False
                self._phone_rtt_ms = None

    def evaluate(
        self,
        *,
        enabled: bool,
        phone_ip: str,
        phone_mac: str,
        idle_minutes: int,
        wifi_sensitivity: float,
        night_motion_light: bool,
        is_night: bool,
        pc_idle_s: float,
        fullscreen_active: bool,
        audio_active: bool,
        pc_wifi_pct: int | None,
        pc_wifi_rssi: int | None,
        left_bulb_rssi: int | None,
        right_bulb_rssi: int | None,
        room_key_mode: bool = False,
        room_baseline_rtt_ms: float = 0.0,
        room_radius: int = 55,
        now: float | None = None,
    ) -> str | None:
        """Update snapshot & rolling graph and return optional event: 'arrive' | 'away' | 'night_motion'."""
        t = time.monotonic() if now is None else now
        event: str | None = None

        idle_limit_s = max(5, min(60, int(idle_minutes))) * 60.0
        media_locked = bool(fullscreen_active or audio_active)
        pc_active = pc_idle_s < idle_limit_s or media_locked

        has_phone = bool(phone_ip.strip() or phone_mac.strip() or self._sim_key_override is not None)
        if not has_phone:
            key_state = "unconfigured"
        elif self._sim_key_override is not None:
            key_state = self._sim_key_override
        elif self._phone_online is False:
            key_state = "away"
        elif self._phone_online is True:
            if room_key_mode and room_baseline_rtt_ms > 0.0 and self._phone_rtt_ms is not None:
                allowed = room_baseline_rtt_ms + room_radius_to_max_drift_ms(room_radius)
                key_state = "in_room" if self._phone_rtt_ms <= allowed else "in_house"
            else:
                key_state = "in_room"
        else:
            key_state = "unconfigured"
        self._phone_key_state = key_state

        if not enabled:
            self.snapshot = PresenceSnapshot(
                enabled=False,
                state="disabled",
                node_mode="3node_wifi" if pc_wifi_rssi is not None else "2node_ethernet",
                pc_idle_s=round(pc_idle_s, 1),
                pc_active=pc_active,
                media_locked=media_locked,
                fullscreen_active=fullscreen_active,
                audio_active=audio_active,
                phone_ip=phone_ip,
                phone_mac=phone_mac,
                phone_online=self._phone_online,
                phone_key_state=key_state,
                phone_rtt_ms=self._phone_rtt_ms,
                phone_miss_count=self._phone_miss_count,
                phone_baseline_rtt_ms=round(room_baseline_rtt_ms, 1),
                phone_last_seen_s=round(t - self._phone_last_seen_t, 1) if self._phone_last_seen_t else None,
                pc_wifi_signal_pct=pc_wifi_pct,
                pc_wifi_rssi=pc_wifi_rssi,
                left_bulb_rssi=left_bulb_rssi,
                right_bulb_rssi=right_bulb_rssi,
                motion_threshold_db=round(sensitivity_to_threshold_db(wifi_sensitivity), 2),
                scan_busy=self._scan_busy,
                last_event=self._last_event,
                rssi_history=self.motion.history,
            )
            return None

        mot_l, mot_r, sc_l, sc_r, energy_db, thresh_db, last_side, mot_age, node_mode = self.motion.push(
            left_rssi=left_bulb_rssi,
            right_rssi=right_bulb_rssi,
            pc_rssi=pc_wifi_rssi,
            sensitivity=wifi_sensitivity,
            now=t,
        )

        # Arrival detection when Digital Room Key enters 'in_room'
        phone_in_room = key_state == "in_room"
        if has_phone and key_state != "unconfigured":
            if self._was_phone_in_room is False and phone_in_room:
                event = "arrive"
                self._away_triggered = False
                self._last_event = "arrive"
            self._was_phone_in_room = phone_in_room

        phone_allows_away = (not has_phone) or (
            key_state in ("away", "in_house") if room_key_mode else key_state == "away"
        )
        if media_locked:
            state = "media_locked"
            self._away_triggered = False
        elif not pc_active and phone_allows_away:
            state = "away"
            if not self._away_triggered:
                event = "away"
                self._away_triggered = True
                self._last_event = "away"
        elif pc_active or phone_in_room:
            state = "home_active"
            self._away_triggered = False
        else:
            state = "home_idle"

        if night_motion_light and is_night and (mot_l or mot_r) and state in ("away", "home_idle"):
            state = "motion_night"
            if (t - self._last_night_motion_t) >= 45.0:
                self._last_night_motion_t = t
                if event is None:
                    event = "night_motion"
                    self._last_event = "night_motion"

        self.snapshot = PresenceSnapshot(
            enabled=True,
            state=state,
            node_mode=node_mode,
            pc_idle_s=round(pc_idle_s, 1),
            pc_active=pc_active,
            media_locked=media_locked,
            fullscreen_active=fullscreen_active,
            audio_active=audio_active,
            phone_ip=phone_ip,
            phone_mac=phone_mac,
            phone_online=self._phone_online,
            phone_key_state=key_state,
            phone_rtt_ms=self._phone_rtt_ms,
            phone_miss_count=self._phone_miss_count,
            phone_baseline_rtt_ms=round(room_baseline_rtt_ms, 1),
            phone_last_seen_s=round(t - self._phone_last_seen_t, 1) if self._phone_last_seen_t else None,
            pc_wifi_signal_pct=pc_wifi_pct,
            pc_wifi_rssi=pc_wifi_rssi,
            left_bulb_rssi=left_bulb_rssi,
            right_bulb_rssi=right_bulb_rssi,
            motion_left=mot_l,
            motion_right=mot_r,
            motion_score_left=sc_l,
            motion_score_right=sc_r,
            motion_energy_db=energy_db,
            motion_threshold_db=thresh_db,
            motion_last_side=last_side,
            motion_last_age_s=mot_age,
            scan_busy=self._scan_busy,
            last_event=self._last_event,
            rssi_history=self.motion.history,
        )
        return event
