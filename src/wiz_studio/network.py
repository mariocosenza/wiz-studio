# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""Pure asyncio non-blocking UDP client, discovery, telemetry, and adaptive ΔE rate limiter."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import socket
import statistics
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any, Callable

import psutil

from .color_engine import (
    WIZ_A60_MAX_KELVIN,
    WIZ_A60_MIN_DIMMING,
    WIZ_A60_MIN_KELVIN,
    delta_e_oklab,
    enforce_rgbcw_power_budget,
    scale_for_ultralow_dimming,
)
from .config import WIZ_PORT

WIZ_A60_SPEC_BADGE = "WiZ A60 E27 (929003601024) · 8.5W · 806 lm · 2200–6500K"
WIZ_A60_KNOWN_MODULES = ("ESP_01_SHRGB1C_31", "ESP03_SHRGB1W_01", "SHRGB", "RGBTW", "RGBW", "A60")


@dataclass
class DiscoveredBulb:
    ip: str
    mac: str = "—"
    module_name: str = "—"
    fw_version: str = "—"
    rssi: int | None = None
    state: bool | None = None
    dimming: int | None = None
    r: int | None = None
    g: int | None = None
    b: int | None = None
    temp: int | None = None
    scene_id: int | None = None
    latency_ms: float | None = None
    last_seen: float = field(default_factory=time.time)

    @property
    def is_rgbw(self) -> bool:
        mod = self.module_name.upper()
        return any(tok in mod for tok in WIZ_A60_KNOWN_MODULES)

    @property
    def state_label(self) -> str:
        if self.state is None:
            return "Unknown"
        if not self.state:
            return "OFF"
        parts = ["ON"]
        if self.dimming is not None:
            parts.append(f"{self.dimming}%")
        if self.r is not None and self.g is not None and self.b is not None:
            parts.append(f"RGB({self.r},{self.g},{self.b})")
        elif self.temp is not None:
            parts.append(f"{self.temp}K")
        return " ".join(parts)


@dataclass
class BulbTelemetry:
    ip: str
    online: bool = False
    latency_ms: float | None = None
    rssi: int | None = None
    state: bool | None = None
    dimming: int | None = None
    mac: str = "—"
    module_name: str = "—"
    fw_version: str = "—"
    last_update: float = 0.0
    error: str = ""


@dataclass
class _LastSent:
    rgb: tuple[int, int, int] = (0, 0, 0)
    dimming: int = 0
    cool_white: int = 0
    warm_white: int = 0
    temp_k: int | None = None
    power: bool = True
    timestamp: float = 0.0


@dataclass
class _QueuedState:
    ip: str
    rgb: tuple[int, int, int]
    dimming: int
    cool_white: int = 0
    warm_white: int = 0
    temp_k: int | None = None
    force: bool = False


def get_local_broadcast_targets() -> tuple[list[str], list[ipaddress.IPv4Network]]:
    """Detect local IPv4 subnet broadcast addresses and /24 networks for scanning."""
    broadcasts: list[str] = ["192.168.1.255", "255.255.255.255"]
    networks: list[ipaddress.IPv4Network] = []
    try:
        for addrs in psutil.net_if_addrs().values():
            for addr in addrs:
                if addr.family == socket.AF_INET and addr.address and addr.netmask:
                    ip = ipaddress.IPv4Address(addr.address)
                    if ip.is_loopback or ip.is_link_local:
                        continue
                    net = ipaddress.IPv4Network(f"{addr.address}/{addr.netmask}", strict=False)
                    bcast = str(net.broadcast_address)
                    if bcast not in broadcasts:
                        broadcasts.append(bcast)
                    # Cap unicast sweep to /24 so discovery stays fast
                    if net.prefixlen >= 24:
                        networks.append(net)
                    else:
                        networks.append(ipaddress.IPv4Network(f"{addr.address}/24", strict=False))
    except Exception:
        pass
    if not networks:
        networks.append(ipaddress.IPv4Network("192.168.1.0/24", strict=False))
    # Deduplicate networks
    unique_nets: list[ipaddress.IPv4Network] = []
    seen = set()
    for n in networks:
        if str(n) not in seen:
            seen.add(str(n))
            unique_nets.append(n)
    return broadcasts, unique_nets


class _WizDatagramProtocol(asyncio.DatagramProtocol):
    def __init__(self, on_packet: Callable[[dict[str, Any], str], None]) -> None:
        self._on_packet = on_packet
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]
        sock = self.transport.get_extra_info("socket")
        if sock is not None:
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            except OSError:
                pass

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        try:
            payload = json.loads(data.decode("utf-8", errors="ignore"))
            if isinstance(payload, dict) and "method" in payload:
                self._on_packet(payload, addr[0])
        except Exception:
            return

    def error_received(self, exc: Exception) -> None:
        # Windows raises ConnectionResetError (WSAECONNRESET) on unreachable UDP peers
        return


class WizUDPClient:
    """Non-blocking asyncio UDP controller with anti-flooding limiter & single-slot coalescer."""

    MIN_INTERVAL_MS = 75.0  # ~13.3 FPS max per bulb
    THROTTLED_INTERVAL_MS = 125.0  # ~8.0 FPS when RTT > 120ms
    STAGGER_OFFSET_S = 0.035  # 35ms stagger between Left & Right bulbs
    DEFAULT_DEADBAND_DE = 2.5  # Perceptual OKLab ΔE (0..100 scale) deadband
    HEARTBEAT_REFRESH_S = 2.5  # Periodic keepalive refresh (2.5s)

    def __init__(self, port: int = WIZ_PORT) -> None:
        self.port = port
        self._protocol: _WizDatagramProtocol | None = None
        self._transport: asyncio.DatagramTransport | None = None
        self._pending: dict[tuple[str, str], deque[asyncio.Future[dict[str, Any]]]] = defaultdict(deque)
        self._scan_collector: dict[str, DiscoveredBulb] | None = None
        self._scan_timestamps: dict[tuple[str, str], float] = {}
        self._last_sent: dict[str, _LastSent] = {}
        self._latest_queue: dict[str, _QueuedState] = {}
        self._packets_sent = 0
        self._packets_skipped = 0
        self._packets_recv = 0
        self._sent_times: deque[float] = deque(maxlen=120)
        self._running = False
        self._recent_rtts: deque[float] = deque(maxlen=6)
        self._bulb_rtts: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=15))
        self._bulb_manual_offset_ms: dict[str, float] = {}
        self._bulb_lead_ms: dict[str, float] = {}
        self._throttled = False

    @property
    def is_connected(self) -> bool:
        return self._running and self._transport is not None and not self._transport.is_closing()

    @property
    def is_throttled(self) -> bool:
        return self._throttled

    @property
    def effective_interval_ms(self) -> float:
        return self.THROTTLED_INTERVAL_MS if self._throttled else self.MIN_INTERVAL_MS

    @property
    def stats(self) -> dict[str, Any]:
        now = time.monotonic()
        recent = [ts for ts in self._sent_times if (now - ts) <= 2.0]
        pkt_rate = round(len(recent) / 2.0, 1)
        total = self._packets_sent + self._packets_skipped
        skip_pct = round((self._packets_skipped / total) * 100.0, 1) if total > 0 else 0.0
        avg_rtt = round(statistics.mean(self._recent_rtts), 1) if self._recent_rtts else None
        return {
            "sent": self._packets_sent,
            "skipped": self._packets_skipped,
            "recv": self._packets_recv,
            "throttled": int(self._throttled),
            "interval_ms": int(self.effective_interval_ms),
            "pkt_rate": pkt_rate,
            "skip_pct": skip_pct,
            "avg_rtt_ms": avg_rtt,
        }

    def _record_rtt(self, rtt_ms: float) -> None:
        self._recent_rtts.append(rtt_ms)
        avg = statistics.mean(self._recent_rtts)
        if avg > 120.0:
            self._throttled = True
        elif avg < 95.0:
            self._throttled = False

    def record_bulb_rtt(self, ip: str, rtt_ms: float) -> None:
        """Record per-bulb RTT (15-sample rolling median), ignoring outlier spikes > 150ms."""
        if not ip:
            return
        self._record_rtt(rtt_ms)
        if 0.0 <= rtt_ms <= 150.0:
            self._bulb_rtts[ip].append(float(rtt_ms))

    def get_bulb_rtt_ms(self, ip: str) -> float | None:
        samples = self._bulb_rtts.get(ip)
        if not samples:
            return None
        return round(float(statistics.median(samples)), 1)

    def set_manual_delay_offset(self, ip: str, offset_ms: float) -> None:
        if not ip:
            return
        self._bulb_manual_offset_ms[ip] = max(-50.0, min(50.0, float(offset_ms)))

    def get_manual_delay_offset(self, ip: str) -> float:
        return float(self._bulb_manual_offset_ms.get(ip, 0.0))

    def get_bulb_delay_ms(self, ip: str) -> float:
        """Estimated one-way processing delay (median RTT / 2 + manual offset trim)."""
        med = self.get_bulb_rtt_ms(ip)
        one_way = (med / 2.0) if med is not None else 0.0
        return max(0.0, one_way + self.get_manual_delay_offset(ip))

    def compute_dispatch_schedule(self, ips: list[str]) -> list[tuple[str, float]]:
        """Return [(ip, delay_seconds)] sorted slowest->fastest for phase-aligned arrival.

        Slowest bulb fires immediately (offset=0); faster bulbs wait (max_delay - bulb_delay)
        clamped to [0.0, 0.12]s with >= 4ms minimum spacing to avoid router packet collisions.
        """
        valid = [ip for ip in ips if ip]
        if not valid:
            return []
        delays = [(ip, self.get_bulb_delay_ms(ip)) for ip in valid]
        delays.sort(key=lambda item: item[1], reverse=True)
        max_d = delays[0][1]
        min_d = delays[-1][1]

        schedule: list[tuple[str, float]] = []
        last_offset_s = -0.01
        for ip, d_ms in delays:
            raw_s = max(0.0, min(0.12, (max_d - d_ms) / 1000.0))
            if schedule and (raw_s - last_offset_s) < 0.004:
                raw_s = min(0.12, last_offset_s + 0.004)
            schedule.append((ip, round(raw_s, 4)))
            last_offset_s = raw_s
            # Lead = how many ms earlier this bulb fires compared to the fastest bulb
            self._bulb_lead_ms[ip] = round(max(0.0, d_ms - min_d), 1)
        return schedule

    def get_bulb_lead_ms(self, ip: str) -> float:
        return float(self._bulb_lead_ms.get(ip, 0.0))

    def flush_latest_aligned(
        self,
        ips: list[str],
        *,
        delta_e_100: float = DEFAULT_DEADBAND_DE,
    ) -> list[tuple[str, float]]:
        """Phase-aligned dispatch via asyncio loop.call_later() (slowest bulb fires first)."""
        schedule = self.compute_dispatch_schedule(ips)
        if not schedule:
            return []
        loop = asyncio.get_running_loop()
        for ip, offset_s in schedule:
            if offset_s <= 0.0005:
                self.flush_latest(ip, delta_e_100=delta_e_100)
            else:
                loop.call_later(offset_s, lambda _ip=ip, _db=delta_e_100: self.flush_latest(_ip, delta_e_100=_db))
        return schedule

    def enqueue_latest(
        self,
        ip: str,
        rgb: tuple[int, int, int],
        dimming: int,
        *,
        cool_white: int = 0,
        warm_white: int = 0,
        temp_k: int | None = None,
        force: bool = False,
    ) -> None:
        """Overwrite the single-slot latest-state buffer for a bulb (never queues bursts)."""
        if not ip:
            return
        self._latest_queue[ip] = _QueuedState(
            ip=ip,
            rgb=rgb,
            dimming=dimming,
            cool_white=cool_white,
            warm_white=warm_white,
            temp_k=temp_k,
            force=force,
        )

    def flush_latest(
        self,
        ip: str,
        *,
        delta_e_100: float = DEFAULT_DEADBAND_DE,
    ) -> bool:
        """Transmit the coalesced latest state for a bulb if rate cap & ΔE deadband allow."""
        item = self._latest_queue.pop(ip, None)
        if item is None:
            return False
        return self.send_pilot_rgbw(
            item.ip,
            item.rgb,
            item.dimming,
            cool_white=item.cool_white,
            warm_white=item.warm_white,
            temp_k=item.temp_k,
            force=item.force,
            min_interval_ms=self.effective_interval_ms,
            delta_e_threshold=delta_e_100 / 100.0,
        )

    async def start(self) -> None:
        if self.is_connected:
            return
        loop = asyncio.get_running_loop()
        protocol = _WizDatagramProtocol(self._handle_packet)
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.setblocking(False)
        sock.bind(("0.0.0.0", 0))
        transport, _ = await loop.create_datagram_endpoint(lambda: protocol, sock=sock)
        self._transport = transport  # type: ignore[assignment]
        self._protocol = protocol
        self._running = True

    async def close(self) -> None:
        self._running = False
        self._latest_queue.clear()
        for q in self._pending.values():
            while q:
                fut = q.popleft()
                if not fut.done():
                    fut.cancel()
        self._pending.clear()
        self._scan_collector = None
        if self._transport is not None:
            try:
                self._transport.close()
            except Exception:
                pass
            self._transport = None
        self._protocol = None

    def _handle_packet(self, payload: dict[str, Any], sender_ip: str) -> None:
        self._packets_recv += 1
        method = str(payload.get("method", ""))
        result = payload.get("result") or {}
        if not isinstance(result, dict):
            result = {}

        # Update active scan collector if running
        if self._scan_collector is not None:
            entry = self._scan_collector.get(sender_ip)
            if entry is None:
                entry = DiscoveredBulb(ip=sender_ip)
                self._scan_collector[sender_ip] = entry
            entry.last_seen = time.time()
            t0 = self._scan_timestamps.get((sender_ip, method))
            if t0 is not None:
                entry.latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            if method == "getSystemConfig":
                if result.get("mac"):
                    entry.mac = str(result["mac"]).upper()
                if result.get("moduleName"):
                    entry.module_name = str(result["moduleName"])
                if result.get("fwVersion"):
                    entry.fw_version = str(result["fwVersion"])
                if "rssi" in result:
                    entry.rssi = int(result["rssi"])
            elif method == "getPilot":
                if result.get("mac"):
                    entry.mac = str(result["mac"]).upper()
                if "rssi" in result:
                    entry.rssi = int(result["rssi"])
                if "state" in result:
                    entry.state = bool(result["state"])
                if "dimming" in result:
                    entry.dimming = int(result["dimming"])
                for ch in ("r", "g", "b", "temp", "sceneId"):
                    if ch in result:
                        setattr(entry, "scene_id" if ch == "sceneId" else ch, int(result[ch]))

        # Fulfill pending RPC future
        q = self._pending.get((sender_ip, method))
        while q:
            fut = q.popleft()
            if not fut.done():
                fut.set_result(payload)
                break

    def _send_raw(self, ip: str, payload: dict[str, Any]) -> bool:
        if not self.is_connected or self._transport is None:
            return False
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        try:
            self._transport.sendto(raw, (ip, self.port))
            self._packets_sent += 1
            self._sent_times.append(time.monotonic())
            return True
        except OSError:
            return False

    async def request(
        self,
        ip: str,
        method: str,
        params: dict[str, Any] | None = None,
        timeout: float = 1.2,
    ) -> tuple[dict[str, Any] | None, float | None]:
        """Send UDP JSON request and await matching response with RTT (ms)."""
        if not self.is_connected:
            await self.start()
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[dict[str, Any]] = loop.create_future()
        key = (ip, method)
        self._pending[key].append(fut)
        t0 = time.perf_counter()
        if not self._send_raw(ip, {"method": method, "params": params or {}}):
            if fut in self._pending[key]:
                self._pending[key].remove(fut)
            return None, None
        try:
            resp = await asyncio.wait_for(fut, timeout=timeout)
            rtt = (time.perf_counter() - t0) * 1000.0
            if method == "getPilot":
                self._record_rtt(rtt)
            return resp, round(rtt, 1)
        except asyncio.TimeoutError:
            if fut in self._pending[key]:
                self._pending[key].remove(fut)
            return None, None
        except asyncio.CancelledError:
            if fut in self._pending[key]:
                self._pending[key].remove(fut)
            raise

    async def get_pilot(self, ip: str, timeout: float = 1.2) -> tuple[dict[str, Any] | None, float | None]:
        return await self.request(ip, "getPilot", {}, timeout=timeout)

    async def get_system_config(self, ip: str, timeout: float = 1.2) -> tuple[dict[str, Any] | None, float | None]:
        return await self.request(ip, "getSystemConfig", {}, timeout=timeout)

    def send_pilot_rgbw(
        self,
        ip: str,
        rgb: tuple[int, int, int],
        dimming: int,
        *,
        cool_white: int = 0,
        warm_white: int = 0,
        temp_k: int | None = None,
        force: bool = False,
        min_interval_ms: float = 75.0,
        delta_e_threshold: float = 0.025,
    ) -> bool:
        """Send RGBW or native-Kelvin setPilot packet with strict anti-flooding & ΔE deadband."""
        if not self.is_connected or not ip:
            return False

        r = max(0, min(255, int(rgb[0])))
        g = max(0, min(255, int(rgb[1])))
        b = max(0, min(255, int(rgb[2])))
        c_val = max(0, min(255, int(cool_white)))
        w_val = max(0, min(255, int(warm_white)))
        k_val = max(WIZ_A60_MIN_KELVIN, min(WIZ_A60_MAX_KELVIN, int(temp_k))) if temp_k is not None else None
        d = max(0, min(100, int(dimming)))
        now = time.perf_counter()

        prev = self._last_sent.get(ip)
        if not force and prev is not None:
            elapsed_ms = (now - prev.timestamp) * 1000.0
            if elapsed_ms < min_interval_ms:
                self._packets_skipped += 1
                return False
            if d == 0 and not prev.power and elapsed_ms < self.HEARTBEAT_REFRESH_S * 1000.0:
                self._packets_skipped += 1
                return False
            if d > 0 and prev.power and elapsed_ms < self.HEARTBEAT_REFRESH_S * 1000.0:
                dd = abs(d - prev.dimming)
                if k_val is not None and prev.temp_k is not None:
                    if abs(k_val - prev.temp_k) < 40 and dd < 2:
                        self._packets_skipped += 1
                        return False
                elif k_val is None and prev.temp_k is None:
                    de = delta_e_oklab((r, g, b), prev.rgb)
                    dc = abs(c_val - prev.cool_white)
                    dw = abs(w_val - prev.warm_white)
                    if de < delta_e_threshold and dd < 2 and dc < 4 and dw < 4:
                        self._packets_skipped += 1
                        return False

        if d <= 0:
            payload = {"method": "setState", "params": {"state": False}}
            ok = self._send_raw(ip, payload)
            if ok:
                self._last_sent[ip] = _LastSent(
                    rgb=(0, 0, 0), dimming=0, cool_white=0, warm_white=0, temp_k=None, power=False, timestamp=now
                )
            return ok

        if k_val is not None:
            d_wiz = max(WIZ_A60_MIN_DIMMING, min(100, d))
            payload = {
                "method": "setPilot",
                "params": {"temp": k_val, "dimming": d_wiz},
            }
            rr, gg, bb, cc, ww = r, g, b, c_val, w_val
        else:
            # 1) Enforce 8.5W / 806 lm 5-channel thermal/power budget
            rr, gg, bb, cc, ww = enforce_rgbcw_power_budget(r, g, b, c_val, w_val)
            # 2) Simulate 1%..9% ultra-low nightlights at hardware dimming=10
            rr, gg, bb, cc, ww, d_wiz = scale_for_ultralow_dimming(rr, gg, bb, cc, ww, d)
            payload = {
                "method": "setPilot",
                "params": {
                    "r": rr,
                    "g": gg,
                    "b": bb,
                    "w": ww,
                    "c": cc,
                    "dimming": d_wiz,
                },
            }
        ok = self._send_raw(ip, payload)
        if ok:
            self._last_sent[ip] = _LastSent(
                rgb=(rr, gg, bb), dimming=d_wiz, cool_white=cc, warm_white=ww, temp_k=k_val, power=True, timestamp=now
            )
        return ok

    def send_power(self, ip: str, on: bool) -> bool:
        if not self.is_connected or not ip:
            return False
        ok = self._send_raw(ip, {"method": "setState", "params": {"state": bool(on)}})
        if ok:
            prev = self._last_sent.get(ip, _LastSent())
            self._last_sent[ip] = _LastSent(
                rgb=prev.rgb, dimming=prev.dimming, power=bool(on), timestamp=time.perf_counter()
            )
        return ok

    def send_raw_pilot_params(self, ip: str, params: dict[str, Any]) -> bool:
        """Restore raw pilot state dict directly."""
        if not self.is_connected or not ip:
            return False
        allowed = {"state", "r", "g", "b", "w", "c", "dimming", "temp", "sceneId", "speed"}
        clean = {k: v for k, v in params.items() if k in allowed}
        if not clean:
            return False
        return self._send_raw(ip, {"method": "setPilot", "params": clean})

    async def ping_bulb(self, ip: str, fetch_config: bool = False) -> BulbTelemetry:
        telem = BulbTelemetry(ip=ip, last_update=time.time())
        resp, rtt = await self.get_pilot(ip, timeout=1.0)
        if resp is None:
            telem.online = False
            telem.error = "Timeout (check Wi-Fi & 'Allow Local Communication')"
            return telem
        res = resp.get("result") or {}
        telem.online = True
        telem.latency_ms = rtt
        if rtt is not None:
            self.record_bulb_rtt(ip, rtt)
        telem.rssi = int(res["rssi"]) if "rssi" in res else None
        telem.state = bool(res["state"]) if "state" in res else None
        telem.dimming = int(res["dimming"]) if "dimming" in res else None
        if res.get("mac"):
            telem.mac = str(res["mac"]).upper()

        if fetch_config:
            cfg_resp, _ = await self.get_system_config(ip, timeout=1.0)
            if cfg_resp and isinstance(cfg_resp.get("result"), dict):
                cres = cfg_resp["result"]
                telem.mac = str(cres.get("mac", telem.mac)).upper()
                telem.module_name = str(cres.get("moduleName", "—"))
                telem.fw_version = str(cres.get("fwVersion", "—"))
                if "rssi" in cres:
                    telem.rssi = int(cres["rssi"])
        return telem

    async def scan_network(
        self,
        log_cb: Callable[[str], None] | None = None,
        unicast_fallback: bool = True,
    ) -> list[DiscoveredBulb]:
        """Broadcast discovery probes + optional unicast sweep fallback."""
        if not self.is_connected:
            await self.start()

        found: dict[str, DiscoveredBulb] = {}
        self._scan_collector = found
        self._scan_timestamps.clear()

        def _log(msg: str) -> None:
            if log_cb:
                log_cb(msg)

        try:
            broadcasts, networks = get_local_broadcast_targets()
            _log(f"Broadcasting getSystemConfig & getPilot to: {', '.join(broadcasts)} (UDP {self.port})")
            now = time.perf_counter()
            for target in broadcasts:
                self._scan_timestamps[(target, "getSystemConfig")] = now
                self._scan_timestamps[(target, "getPilot")] = now
                self._send_raw(target, {"method": "getSystemConfig", "params": {}})
                self._send_raw(target, {"method": "getPilot", "params": {}})
            await asyncio.sleep(0.55)
            # Second broadcast pass for sleepy Wi-Fi bulbs
            for target in broadcasts:
                self._send_raw(target, {"method": "getSystemConfig", "params": {}})
                self._send_raw(target, {"method": "getPilot", "params": {}})
            await asyncio.sleep(0.65)

            if unicast_fallback:
                hosts: list[str] = []
                for net in networks:
                    for h in net.hosts():
                        hs = str(h)
                        if hs not in found:
                            hosts.append(hs)
                _log(f"Running unicast sweep fallback across {len(hosts)} addresses...")
                batch_size = 32
                for i in range(0, len(hosts), batch_size):
                    batch = hosts[i : i + batch_size]
                    t_now = time.perf_counter()
                    for ip in batch:
                        self._scan_timestamps[(ip, "getSystemConfig")] = t_now
                        self._scan_timestamps[(ip, "getPilot")] = t_now
                        self._send_raw(ip, {"method": "getSystemConfig", "params": {}})
                        self._send_raw(ip, {"method": "getPilot", "params": {}})
                    await asyncio.sleep(0.06)
                await asyncio.sleep(0.75)

            # Enrich any discovered bulb missing config or pilot
            for ip, bulb in list(found.items()):
                if bulb.module_name == "—":
                    resp, rtt = await self.get_system_config(ip, timeout=0.6)
                    if resp:
                        bulb.latency_ms = rtt
                if bulb.state is None:
                    await self.get_pilot(ip, timeout=0.6)

            result = sorted(found.values(), key=lambda b: tuple(int(x) for x in b.ip.split(".") if x.isdigit()))
            _log(f"Discovery complete: {len(result)} WiZ device(s) responded.")
            return result
        finally:
            self._scan_collector = None

    async def run_full_diagnostic(
        self,
        left_ip: str,
        right_ip: str,
        log_cb: Callable[[str], None],
        progress_cb: Callable[[int], None] | None = None,
    ) -> dict[str, BulbTelemetry]:
        """4-step comprehensive communication & Left/Right spatial orientation test."""
        if not self.is_connected:
            await self.start()

        def _prog(val: int) -> None:
            if progress_cb:
                progress_cb(val)

        results: dict[str, BulbTelemetry] = {
            "left": BulbTelemetry(ip=left_ip),
            "right": BulbTelemetry(ip=right_ip),
        }
        saved_pilots: dict[str, dict[str, Any]] = {}

        log_cb("━━━ Starting 4-Step Full Communication & Orientation Test ━━━")
        _prog(5)

        # Step 1: UDP Socket & getPilot Reachability Check
        log_cb(f"[Step 1/4] UDP Socket & getPilot Reachability (Left={left_ip}, Right={right_ip})...")
        l_resp, l_rtt = await self.get_pilot(left_ip, timeout=1.4)
        r_resp, r_rtt = await self.get_pilot(right_ip, timeout=1.4)

        for side, ip, resp, rtt in (("left", left_ip, l_resp, l_rtt), ("right", right_ip, r_resp, r_rtt)):
            if resp and isinstance(resp.get("result"), dict):
                saved_pilots[side] = resp["result"]
                results[side].online = True
                results[side].latency_ms = rtt
                results[side].rssi = int(resp["result"]["rssi"]) if "rssi" in resp["result"] else None
                results[side].state = bool(resp["result"].get("state", False))
                results[side].dimming = int(resp["result"]["dimming"]) if "dimming" in resp["result"] else None
                log_cb(
                    f"  PASS {side.upper()} ({ip}) responded in {rtt:.1f} ms | "
                    f"RSSI: {results[side].rssi} dBm | State: {'ON' if results[side].state else 'OFF'}"
                )
            else:
                log_cb(
                    f"  FAIL {side.upper()} ({ip}) timed out — verify bulb power, IP, and "
                    f"'Allow Local Communication' in the WiZ v2 app."
                )
        _prog(25)

        # Step 2: System Config Read
        log_cb("[Step 2/4] System Config Read (getSystemConfig) & RGBW Capability Check...")
        for side, ip in (("left", left_ip), ("right", right_ip)):
            if not results[side].online:
                log_cb(f"  SKIP {side.upper()} ({ip}) — unreachable in Step 1.")
                continue
            cfg_resp, _ = await self.get_system_config(ip, timeout=1.4)
            if cfg_resp and isinstance(cfg_resp.get("result"), dict):
                cres = cfg_resp["result"]
                mac = str(cres.get("mac", "—")).upper()
                mod = str(cres.get("moduleName", "—"))
                fw = str(cres.get("fwVersion", "—"))
                results[side].mac = mac
                results[side].module_name = mod
                results[side].fw_version = fw
                rgbw_ok = any(k in mod.upper() for k in ("RGB", "SHRGB", "TW", "A60"))
                log_cb(
                    f"  PASS {side.upper()} ({ip}) | MAC: {mac} | Model: {mod} | "
                    f"FW: {fw} | RGBW: {'YES' if rgbw_ok else 'CHECK'}"
                )
            else:
                log_cb(f"  WARN {side.upper()} ({ip}) did not return getSystemConfig.")
        _prog(45)

        # Step 3: Spatial Orientation Flash
        log_cb("[Step 3/4] Spatial Orientation Flash (Left=CYAN 1.2s → Right=MAGENTA 1.2s → Both=WHITE 1.0s)...")
        if results["left"].online:
            log_cb(f"  → Flashing LEFT ({left_ip}) bright CYAN...")
            self.send_pilot_rgbw(left_ip, (0, 255, 255), 100, force=True)
            if results["right"].online:
                self.send_pilot_rgbw(right_ip, (0, 0, 20), 10, force=True)
            await asyncio.sleep(1.2)
        _prog(60)

        if results["right"].online:
            log_cb(f"  → Flashing RIGHT ({right_ip}) bright MAGENTA...")
            if results["left"].online:
                self.send_pilot_rgbw(left_ip, (20, 0, 20), 10, force=True)
            self.send_pilot_rgbw(right_ip, (255, 0, 255), 100, force=True)
            await asyncio.sleep(1.2)
        _prog(72)

        if results["left"].online or results["right"].online:
            log_cb("  → Flashing BOTH Pure WHITE (1.0s)...")
            if results["left"].online:
                self.send_pilot_rgbw(left_ip, (255, 255, 255), 100, force=True)
            if results["right"].online:
                self.send_pilot_rgbw(right_ip, (255, 255, 255), 100, force=True)
            await asyncio.sleep(1.0)

            log_cb("  → Restoring previous bulb states...")
            for side, ip in (("left", left_ip), ("right", right_ip)):
                if side in saved_pilots:
                    self.send_raw_pilot_params(ip, saved_pilots[side])
        _prog(80)

        # Step 4: Packet Loss / Latency Burst Test (10 rapid probes)
        log_cb("[Step 4/4] Packet Loss / Latency Burst Test (10 probes per bulb)...")
        for side, ip in (("left", left_ip), ("right", right_ip)):
            if not results[side].online:
                log_cb(f"  SKIP {side.upper()} ({ip}) — unreachable.")
                continue
            rtts: list[float] = []
            for _ in range(10):
                resp, rtt = await self.get_pilot(ip, timeout=0.6)
                if resp is not None and rtt is not None:
                    rtts.append(rtt)
                await asyncio.sleep(0.03)
            pct = (len(rtts) / 10.0) * 100.0
            if rtts:
                avg_rtt = statistics.mean(rtts)
                jitter = (
                    statistics.mean(abs(rtts[i] - rtts[i - 1]) for i in range(1, len(rtts))) if len(rtts) > 1 else 0.0
                )
                results[side].latency_ms = round(avg_rtt, 1)
                status = "PASS" if pct >= 90 else "WARN"
                log_cb(
                    f"  {status} {side.upper()} ({ip}) | Delivery: {len(rtts)}/10 ({pct:.0f}%) | "
                    f"Avg: {avg_rtt:.1f} ms | Min/Max: {min(rtts):.1f}/{max(rtts):.1f} ms | Jitter: {jitter:.1f} ms"
                )
            else:
                log_cb(f"  FAIL {side.upper()} ({ip}) | Delivery: 0/10 (0%)")

        _prog(100)
        log_cb("━━━ Diagnostic Test Complete ━━━")
        return results
