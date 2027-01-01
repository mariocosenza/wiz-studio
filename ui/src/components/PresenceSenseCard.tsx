// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2027 WiZ Studio Contributors

import React, { useMemo, useState } from "react";
import { Activity, KeyRound, MonitorCheck, Radio, Radar, ShieldCheck, Smartphone, Wifi, Zap } from "lucide-react";
import { callApi } from "../api";
import { ToggleSwitch } from "./ToggleSwitch";
import type { Lang, LiveState, RssiHistoryPoint } from "../types";

interface Props {
  live: LiveState | null;
  lang: Lang;
  enabled: boolean;
  phoneIp: string;
  phoneMac: string;
  idleMin: number;
  wifiSens: number; // 0..100
  welcomeAct: string;
  awayAct: string;
  nightMotion: boolean;
  roomKeyMode: boolean;
  roomRadius: number; // 0..100
  roomBaselineMs: number;
  onChange: (patch: {
    enabled?: boolean;
    phoneIp?: string;
    phoneMac?: string;
    idleMin?: number;
    wifiSens?: number;
    welcomeAct?: string;
    awayAct?: string;
    nightMotion?: boolean;
    roomKeyMode?: boolean;
    roomRadius?: number;
    roomBaselineMs?: number;
  }) => void;
}

const STATE_BADGE: Record<string, { it: string; en: string; cls: string }> = {
  disabled: { it: "Disattivato", en: "Disabled", cls: "bg-slate-700/60 text-slate-300" },
  home_active: { it: "In Casa • PC Attivo", en: "Home • PC Active", cls: "bg-emerald-500/25 text-emerald-200 ring-1 ring-emerald-400/50" },
  media_locked: { it: "Blocco Media Attivo", en: "Media Lock Active", cls: "bg-sky-500/25 text-sky-200 ring-1 ring-sky-400/50" },
  home_idle: { it: "In Casa • Inattivo", en: "Home • Idle", cls: "bg-amber-500/25 text-amber-200 ring-1 ring-amber-400/50" },
  away: { it: "Fuori Casa / Assente", en: "Away", cls: "bg-rose-500/25 text-rose-200 ring-1 ring-rose-400/50" },
  motion_night: { it: "Movimento Notturno", en: "Night Motion", cls: "bg-indigo-500/30 text-indigo-100 ring-1 ring-indigo-400/60" },
};

/** Live 30s multi-node RSSI & Motion Energy SVG waveform plot. */
const LiveRssiPlot: React.FC<{
  history: RssiHistoryPoint[];
  thresholdDb: number;
  anyMotion: boolean;
  lang: Lang;
}> = ({ history, thresholdDb, anyMotion, lang }) => {
  const W = 560;
  const H = 104;
  const padY = 10;
  const rssiMin = -90;
  const rssiMax = -30;
  const energyMax = Math.max(8, thresholdDb * 2.2);

  const { pcPath, lPath, rPath, energyBars, threshY } = useMemo(() => {
    const n = history.length;
    const xAt = (i: number) => (n <= 1 ? W : (i / Math.max(1, n - 1)) * W);
    const yRssi = (v: number) => padY + (1 - Math.max(0, Math.min(1, (v - rssiMin) / (rssiMax - rssiMin)))) * (H - padY * 2);
    const buildLine = (key: "pc" | "left" | "right") => {
      const pts: string[] = [];
      let penDown = false;
      history.forEach((pt, i) => {
        const val = pt[key];
        if (val === null || val === undefined) {
          penDown = false;
          return;
        }
        pts.push(`${penDown ? "L" : "M"} ${xAt(i).toFixed(1)} ${yRssi(val).toFixed(1)}`);
        penDown = true;
      });
      return pts.join(" ");
    };
    const eY = (e: number) => H - 4 - Math.min(1, e / energyMax) * (H - 18);
    return {
      pcPath: buildLine("pc"),
      lPath: buildLine("left"),
      rPath: buildLine("right"),
      energyBars: history.map((pt, i) => ({
        x: xAt(i),
        y: eY(pt.energy),
        h: Math.max(0, H - 4 - eY(pt.energy)),
        spike: pt.spike,
      })),
      threshY: eY(thresholdDb),
    };
  }, [history, thresholdDb, energyMax]);

  const isIt = lang === "it";
  return (
    <div
      className={`rounded-2xl bg-slate-950/65 p-2.5 ring-1 transition ${
        anyMotion ? "ring-amber-400/75 shadow-[0_0_20px_rgba(251,191,36,0.25)]" : "ring-white/10"
      }`}
    >
      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-[10px] font-semibold">
        <span className="text-slate-300">
          {isIt ? "Grafico RSSI Live (ultimi 30s) & Energia Movimento" : "Live RSSI Plot (last 30s) & Motion Energy"}
        </span>
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1 text-emerald-300"><span className="h-1.5 w-3 rounded-full bg-emerald-400" />PC Wi-Fi</span>
          <span className="inline-flex items-center gap-1 text-cyan-300"><span className="h-1.5 w-3 rounded-full bg-cyan-400" />{isIt ? "Lamp. SX" : "Bulb L"}</span>
          <span className="inline-flex items-center gap-1 text-violet-300"><span className="h-1.5 w-3 rounded-full bg-violet-400" />{isIt ? "Lamp. DX" : "Bulb R"}</span>
          <span className="inline-flex items-center gap-1 text-amber-300"><span className="h-0.5 w-3 border-t border-dashed border-amber-400" />{thresholdDb.toFixed(1)} dB</span>
        </div>
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} className="h-24 w-full overflow-visible">
        {[0.25, 0.5, 0.75].map((f) => (
          <line key={f} x1={0} y1={f * H} x2={W} y2={f * H} stroke="rgba(148,163,184,0.12)" strokeWidth={1} />
        ))}
        {/* Motion energy bars */}
        {energyBars.map((b, i) => (
          <rect
            key={i}
            x={b.x - 2}
            y={b.y}
            width={4}
            height={b.h}
            rx={1.5}
            fill={b.spike ? "rgba(251,191,36,0.75)" : "rgba(52,211,153,0.16)"}
          />
        ))}
        {/* Sensitivity threshold dashed line */}
        <line
          x1={0}
          y1={threshY}
          x2={W}
          y2={threshY}
          stroke={anyMotion ? "#FBBF24" : "rgba(251,191,36,0.55)"}
          strokeWidth={anyMotion ? 1.8 : 1.2}
          strokeDasharray="5 4"
        />
        {/* 3-node RSSI waveforms */}
        {pcPath && <path d={pcPath} fill="none" stroke="#34D399" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />}
        {lPath && <path d={lPath} fill="none" stroke="#22D3EE" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />}
        {rPath && <path d={rPath} fill="none" stroke="#A78BFA" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />}
        {history.length === 0 && (
          <text x={W / 2} y={H / 2 + 4} textAnchor="middle" fill="rgba(148,163,184,0.65)" fontSize={12}>
            {isIt ? "Attiva Presenza Spaziale per avviare il campionamento live a 2.5 Hz..." : "Enable Spatial Presence to stream live 2.5 Hz telemetry..."}
          </text>
        )}
      </svg>
    </div>
  );
};

export const PresenceSenseCard: React.FC<Props> = ({
  live,
  lang,
  enabled,
  phoneIp,
  phoneMac,
  idleMin,
  wifiSens,
  welcomeAct,
  awayAct,
  nightMotion,
  roomKeyMode,
  roomRadius,
  roomBaselineMs,
  onChange,
}) => {
  const [showList, setShowList] = useState(false);
  const [calBusy, setCalBusy] = useState(false);
  const p = live?.presence;
  const devices = live?.presence_devices ?? [];
  const badge = STATE_BADGE[p?.state ?? (enabled ? "home_active" : "disabled")] ?? STATE_BADGE.disabled;
  const isIt = lang === "it";
  const is2Node = p?.node_mode === "2node_ethernet";
  const keyState = p?.phone_key_state ?? "unconfigured";
  const keyLabel =
    keyState === "in_room"
      ? isIt
        ? "Chiave Stanza: Nella Stanza (Attiva)"
        : "Room Key: In Room (Active)"
      : keyState === "in_house"
        ? isIt
          ? "In Casa (Fuori Stanza)"
          : "In House (Out of Room)"
        : keyState === "away"
          ? isIt
            ? "Assente"
            : "Away"
          : isIt
            ? "Non configurato"
            : "Not configured";
  const keyColor =
    keyState === "in_room"
      ? "text-emerald-300"
      : keyState === "in_house"
        ? "text-amber-300"
        : keyState === "away"
          ? "text-rose-300"
          : "text-slate-400";

  const motionLabel =
    p?.motion_left && p?.motion_right
      ? isIt
        ? "Movimento Rilevato: Centro / Entrambi"
        : "Motion Detected: Center / Both"
      : p?.motion_left
        ? isIt
          ? "Movimento Rilevato: Lato Sinistro"
          : "Motion Detected: Left Side"
        : p?.motion_right
          ? isIt
            ? "Movimento Rilevato: Lato Destro"
            : "Motion Detected: Right Side"
          : isIt
            ? "Nessun movimento recente"
            : "No recent motion";

  const anyMotion = Boolean(p?.motion_left || p?.motion_right);
  const thresholdDb = p?.motion_threshold_db ?? (wifiSens >= 60 ? 2.2 - ((wifiSens - 60) / 40) * 1.0 : wifiSens >= 20 ? 4.5 - ((wifiSens - 20) / 40) * 2.3 : 5.8 - (wifiSens / 20) * 1.3);

  const fmtIdle = (s: number | undefined) => {
    const sec = Math.max(0, Math.round(s ?? 0));
    if (sec < 60) return `${sec}s`;
    return `${Math.floor(sec / 60)}m ${sec % 60}s`;
  };

  return (
    <div className="glass-card flex flex-col gap-3 p-3.5">
      {/* Header Row */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Radar className="h-4 w-4 text-sky-400" />
          <h2 className="text-sm font-bold text-slate-100">
            {isIt ? "Rilevamento Presenza Spaziale (PC + Wi-Fi)" : "Spatial Presence Sense (PC + Wi-Fi)"}
          </h2>
          <span className="rounded-full bg-white/10 px-2 py-0.5 text-[10px] font-semibold text-slate-200">
            {is2Node ? (isIt ? "2-Nodi (Ethernet)" : "2-Node (Ethernet)") : isIt ? "3-Nodi (Wi-Fi)" : "3-Node (Wi-Fi)"}
          </span>
          <span className={`rounded-full px-2.5 py-0.5 text-[10.5px] font-bold ${badge.cls}`}>
            {isIt ? badge.it : badge.en}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            data-tip="pres_sim"
            onClick={() => callApi("simulate_presence_motion", "left")}
            className="studio-btn !px-2.5 !py-1 !text-[10.5px]"
          >
            <Zap className="h-3 w-3 text-cyan-300" />
            {isIt ? "Simula SX" : "Sim L"}
          </button>
          <button
            type="button"
            data-tip="pres_sim"
            onClick={() => callApi("simulate_presence_motion", "right")}
            className="studio-btn !px-2.5 !py-1 !text-[10.5px]"
          >
            <Zap className="h-3 w-3 text-violet-300" />
            {isIt ? "Simula DX" : "Sim R"}
          </button>
          <button
            type="button"
            data-tip="pres_toggle"
            onClick={() => {
              const next = !enabled;
              onChange({ enabled: next });
              callApi("set_presence_options", { enabled: next });
            }}
            className={
              enabled
                ? "inline-flex items-center gap-2 rounded-full bg-gradient-to-r from-rose-500 to-red-600 px-3.5 py-1.5 text-[11px] font-bold text-white shadow-[0_6px_18px_rgba(244,63,94,0.38)] transition hover:brightness-110"
                : "studio-btn-primary !px-3.5 !py-1.5 !text-[11px]"
            }
          >
            {enabled && <span className="h-2 w-2 animate-pulse rounded-full bg-white" />}
            {enabled
              ? isIt
                ? "Disattiva Presenza Spaziale"
                : "Disable Spatial Presence"
              : isIt
                ? "Attiva Presenza Spaziale"
                : "Enable Spatial Presence"}
          </button>
        </div>
      </div>

      {/* Live 3-Node Triangle + Motion Pulse + Media Lock */}
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <div data-tip="pres_media_lock" className="glass-tile flex items-center gap-2 px-3 py-2 text-xs">
          {p?.media_locked ? (
            <ShieldCheck className="h-4 w-4 shrink-0 text-sky-300" />
          ) : (
            <MonitorCheck className="h-4 w-4 shrink-0 text-emerald-300" />
          )}
          <div className="min-w-0">
            <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
              {isIt ? "Attività PC / Media" : "PC / Media Lock"}
            </div>
            <div className="truncate font-bold text-slate-100">
              {p?.media_locked
                ? p.fullscreen_active
                  ? isIt
                    ? "Schermo Intero"
                    : "Fullscreen Lock"
                  : isIt
                    ? "Audio Attivo"
                    : "Audio Lock"
                : `${isIt ? "Inattivo" : "Idle"}: ${fmtIdle(p?.pc_idle_s)}`}
            </div>
          </div>
        </div>

        <div data-tip="pres_nodes" className="glass-tile flex items-center gap-2 px-3 py-2 text-xs">
          <Wifi className="h-4 w-4 shrink-0 text-indigo-300" />
          <div className="min-w-0">
            <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
              {is2Node ? (isIt ? "Differenziale RSSI (2 Nodi)" : "Differential RSSI (2 Nodes)") : isIt ? "Triangolo RSSI (3 Nodi)" : "RSSI Triangle (3 Nodes)"}
            </div>
            <div className="truncate font-mono text-[11px] font-bold text-slate-100">
              PC {p?.pc_wifi_rssi !== null && p?.pc_wifi_rssi !== undefined ? `${p.pc_wifi_rssi}` : "LAN"} • SX {p?.left_bulb_rssi ?? "—"} • DX {p?.right_bulb_rssi ?? "—"}
            </div>
          </div>
        </div>

        <div data-tip="pres_phone_radar" className={`glass-tile flex items-center gap-2 px-3 py-2 text-xs ${keyState === "in_room" ? "ring-1 ring-emerald-400/50" : keyState === "in_house" ? "ring-1 ring-amber-400/40" : ""}`}>
          <Smartphone className={`h-4 w-4 shrink-0 ${keyColor}`} />
          <div className="min-w-0">
            <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
              {isIt ? "Radar Smartphone" : "Phone Wi-Fi Radar"}
            </div>
            <div className={`truncate font-bold ${keyColor}`}>
              {keyLabel}
            </div>
          </div>
        </div>

        <div
          data-tip="pres_motion_badge"
          className={`glass-tile flex items-center gap-2 px-3 py-2 text-xs transition ${
            anyMotion ? "ring-1 ring-amber-400/70 !bg-amber-500/20" : ""
          }`}
        >
          <Activity className={`h-4 w-4 shrink-0 ${anyMotion ? "animate-pulse text-amber-300" : "text-slate-400"}`} />
          <div className="min-w-0">
            <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
              {isIt ? "Movimento Wi-Fi" : "Wi-Fi Motion"}
            </div>
            <div className="truncate font-bold text-slate-100">{motionLabel}</div>
          </div>
        </div>
      </div>

      {/* Live Multi-Node RSSI & Motion Energy Graph Plot */}
      <LiveRssiPlot history={p?.rssi_history ?? []} thresholdDb={thresholdDb} anyMotion={anyMotion} lang={lang} />

      {/* Smartphone IP/MAC + Scan Button */}
      <div className="grid grid-cols-1 gap-2 md:grid-cols-[1fr_1fr_auto]">
        <input
          data-tip="pres_phone_ip"
          className="studio-input !py-1.5 text-xs font-mono"
          placeholder={isIt ? "IP Smartphone (es. 192.168.1.50)" : "Phone IP (e.g. 192.168.1.50)"}
          value={phoneIp}
          onChange={(e) => {
            const v = e.target.value;
            onChange({ phoneIp: v });
            callApi("set_presence_options", { phone_ip: v });
          }}
        />
        <input
          data-tip="pres_phone_mac"
          className="studio-input !py-1.5 text-xs font-mono"
          placeholder={isIt ? "MAC Smartphone (opzionale)" : "Phone MAC (optional)"}
          value={phoneMac}
          onChange={(e) => {
            const v = e.target.value.toUpperCase();
            onChange({ phoneMac: v });
            callApi("set_presence_options", { phone_mac: v });
          }}
        />
        <button
          type="button"
          data-tip="pres_scan"
          onClick={() => {
            setShowList(true);
            callApi("scan_wifi_devices");
          }}
          className="studio-btn !py-1.5 text-xs"
        >
          <Radio className="h-3.5 w-3.5" />
          {p?.scan_busy
            ? isIt
              ? "Scansione..."
              : "Scanning..."
            : isIt
              ? "Scansiona Dispositivi Wi-Fi"
              : "Scan Wi-Fi Devices"}
        </button>
      </div>

      {showList && devices.length > 0 && (
        <div className="flex max-h-28 flex-wrap gap-1.5 overflow-y-auto rounded-xl bg-slate-950/55 p-2 ring-1 ring-white/10">
          {devices.map((d) => (
            <button
              key={`${d.ip}-${d.mac}`}
              type="button"
              onClick={() => {
                onChange({ phoneIp: d.ip, phoneMac: d.mac });
                callApi("set_presence_options", { phone_ip: d.ip, phone_mac: d.mac });
                setShowList(false);
              }}
              className="rounded-full bg-white/[0.08] px-2.5 py-1 font-mono text-[10.5px] text-slate-200 transition hover:bg-blue-500/40 hover:text-white"
            >
              {d.ip} • {d.mac}
            </button>
          ))}
        </div>
      )}

      {/* Sliders & Actions */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div data-tip="pres_sens" className="flex flex-col gap-1">
          <div className="flex justify-between text-[11px]">
            <span className="text-slate-300">{isIt ? "Sensibilità Movimento Wi-Fi" : "Wi-Fi Motion Sensitivity"}</span>
            <strong>{wifiSens}% ({thresholdDb.toFixed(1)} dB)</strong>
          </div>
          <input
            type="range"
            min={0}
            max={100}
            value={wifiSens}
            onChange={(e) => {
              const v = +e.target.value;
              onChange({ wifiSens: v });
              callApi("set_presence_options", { wifi_sensitivity: Number((v / 100).toFixed(2)) });
            }}
          />
        </div>

        <div data-tip="pres_idle" className="flex flex-col gap-1">
          <div className="flex justify-between text-[11px]">
            <span className="text-slate-300">{isIt ? "Timeout Inattività PC" : "PC Idle Timeout"}</span>
            <strong>{idleMin} min</strong>
          </div>
          <input
            type="range"
            min={5}
            max={60}
            step={1}
            value={idleMin}
            onChange={(e) => {
              const v = +e.target.value;
              onChange({ idleMin: v });
              callApi("set_presence_options", { idle_minutes: v });
            }}
          />
        </div>

        <label data-tip="pres_welcome" className="flex flex-col gap-1 text-[11px] text-slate-300">
          {isIt ? "Azione Arrivo" : "Arrival Action"}
          <select
            className="studio-input !py-1 text-xs"
            value={welcomeAct}
            onChange={(e) => {
              const v = e.target.value;
              onChange({ welcomeAct: v });
              callApi("set_presence_options", { welcome_action: v });
            }}
          >
            <option value="normal">{isIt ? "Luce Normale (4500K)" : "Normal Light (4500K)"}</option>
            <option value="relax_2200">{isIt ? "Relax Morbida (2200K)" : "Cozy Relax (2200K)"}</option>
            <option value="scene:aurora">{isIt ? "Scena Aurora" : "Aurora Scene"}</option>
            <option value="scene:tramonto_golfo">{isIt ? "Scena Tramonto" : "Sunset Scene"}</option>
          </select>
        </label>

        <label data-tip="pres_away" className="flex flex-col gap-1 text-[11px] text-slate-300">
          {isIt ? "Azione Assenza" : "Away Action"}
          <select
            className="studio-input !py-1 text-xs"
            value={awayAct}
            onChange={(e) => {
              const v = e.target.value;
              onChange({ awayAct: v });
              callApi("set_presence_options", { away_action: v });
            }}
          >
            <option value="off">{isIt ? "Spegni Luci" : "Turn Off Lights"}</option>
            <option value="night_1">{isIt ? "Luce Notturna (1%)" : "Nightlight (1%)"}</option>
            <option value="release">{isIt ? "Rilascia a WiZ" : "Release to WiZ"}</option>
          </select>
        </label>
      </div>

      {/* Digital Room Key Proximity Row */}
      <div className="glass-tile flex flex-col gap-2.5 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <ToggleSwitch
            dataTip="pres_room_key"
            checked={roomKeyMode}
            accent="emerald"
            onChange={(v) => {
              onChange({ roomKeyMode: v });
              callApi("set_presence_options", { room_key_mode: v });
            }}
            label={
              <span className="inline-flex items-center gap-1.5 font-semibold text-slate-100">
                <KeyRound className="h-3.5 w-3.5 text-emerald-300" />
                {isIt ? "Modalità Chiave Stanza (Prossimità)" : "Digital Room Key Mode (Proximity)"}
              </span>
            }
          />
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              data-tip="pres_calibrate_room"
              disabled={calBusy}
              onClick={async () => {
                setCalBusy(true);
                try {
                  const ms = await callApi("calibrate_phone_room_baseline");
                  if (typeof ms === "number") onChange({ roomBaselineMs: ms, roomKeyMode: true });
                } finally {
                  setCalBusy(false);
                }
              }}
              className="studio-btn !px-3 !py-1 !text-[10.5px]"
            >
              {calBusy
                ? isIt
                  ? "Calibrazione..."
                  : "Calibrating..."
                : isIt
                  ? `Calibra Questa Stanza${roomBaselineMs > 0 ? ` (${roomBaselineMs}ms)` : ""}`
                  : `Calibrate This Room${roomBaselineMs > 0 ? ` (${roomBaselineMs}ms)` : ""}`}
            </button>
            <button
              type="button"
              data-tip="pres_sim_key"
              onClick={() => callApi("simulate_phone_key")}
              className="studio-btn !px-3 !py-1 !text-[10.5px]"
            >
              <Smartphone className="h-3 w-3 text-emerald-300" />
              {isIt ? "Simula Arrivo / Uscita Chiave" : "Sim Key Arrival / Away"}
            </button>
          </div>
        </div>

        <div data-tip="pres_room_radius" className="flex flex-col gap-1">
          <div className="flex justify-between text-[11px]">
            <span className="text-slate-300">{isIt ? "Raggio Stanza" : "Room Proximity Radius"}</span>
            <strong className="text-emerald-200">
              {roomRadius <= 30
                ? isIt
                  ? "Stanza Stretta"
                  : "Tight Room"
                : roomRadius >= 75
                  ? isIt
                    ? "Tutta la Casa"
                    : "Whole House"
                  : `${roomRadius}%`}
            </strong>
          </div>
          <input
            type="range"
            min={0}
            max={100}
            value={roomRadius}
            onChange={(e) => {
              const v = +e.target.value;
              onChange({ roomRadius: v });
              callApi("set_presence_options", { room_radius: v });
            }}
          />
          <div className="flex justify-between text-[9.5px] text-slate-400">
            <span>{isIt ? "Stanza Stretta" : "Tight Room"}</span>
            <span>{isIt ? "Tutta la Casa" : "Whole House"}</span>
          </div>
        </div>
      </div>

      <ToggleSwitch
        dataTip="pres_night_motion"
        checked={nightMotion}
        accent="emerald"
        onChange={(v) => {
          onChange({ nightMotion: v });
          callApi("set_presence_options", { night_motion_light: v });
        }}
        label={
          isIt
            ? "Accendi delicatamente Luce Notturna quando rileva movimento al buio"
            : "Gently illuminate Nightlight on dark-room Wi-Fi motion"
        }
      />
    </div>
  );
};
